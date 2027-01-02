#!/usr/bin/env python3
"""Production-only fail-closed immutable release backend (Phase A/B), helper 2.1.44.

Successor of backend 2.1.43 (which stays byte-identical and unedited); it
keeps the 1.0.31 security profiles, the explicit 1.0.30 service files, the
pinned AF_NETLINK seccomp filter, the V3.2 release-review policy, the measured
Phase 2B runtime fixes, the exact-approval 1.0.4 admission consumer and
the 2.1.25 CI/fence fixes through
``deployment_environment_contract_2_1_44``.

Ordinary candidates use exact, immutable vendor generations. Existing v1
bridges retain the receipt-bound 2.1.41 rule. First-install bootstrap keeps
its v1 bridge and independent shared-tree pin.
It inherits owner runtime and completed-receipt checks from 2.1.34.
The inherited first-install protections include:

* the bootstrap state-fence verifier now binds the ``state/maintenance``
  sentinel independently of the Phase B Laravel maintenance path
  (``shared/storage/framework/down``); both are pinned, and neither substitutes
  for the other;
* each release gets a managed Composer autoload bridge so the project's own
  namespaces resolve inside that release while the shared vendor bytes stay
  exact and unmodified;
* the empty-target observation uses its own production-socket transport; the
  restore-socket pin is not relaxed.

Every V3.2 review gate, admission pin, security gate, disabled-first default,
shared-BPF coexistence rule and credential-preservation rule is unchanged.

The PHP 8.5 production model, the shared ``www-data`` identity and the
production-only roles are unchanged from 2.1.17.
Release
review admission (V3.2 records, exact-head report artifacts, the exact
six-comment artifact-correction allowlist, exact latest protected-primary SHA
and CI) is unchanged except for the V3.2 policy pin described above. GO-13 changes only the production privilege and isolation model:

* Caller: privileged operations are invoked directly by the Owner-controlled
  root console (invoking UID 0). There is no production sudo rule; the
  entrypoint refuses sudo-originated invocations.
* Transfer: the existing ``deploy`` account is untrusted and transfer-only. It
  may own the incoming directory; every byte it supplies is opened with
  ``O_NOFOLLOW``/``O_NONBLOCK`` through a verified directory descriptor,
  checked by lstat/fstat (device, inode, owner, mode, size, link count,
  unchanged mtime/ctime), hashed as read and copied into the root-owned
  private inbox. Nothing deploy-owned is executed as root.
* PHP-FPM: production keeps the shared ``www-data`` 33/33 identity only with
  the exact confinement binding of ``deployment_environment_contract_2_1_44``
  and a passing root-collected schema-3 observation before every operation,
  after every application-PHP command and after release activation.
  Application PHP launched by this helper is limited to exact command lines and
  runs as ``www-data`` through one literal
  ``setpriv --seccomp-filter <pinned> --no-new-privs --bounding-set=-all
  --inh-caps=-all --ambient-caps=-all --reuid www-data --regid www-data
  --init-groups`` -> ``aa-exec -p <profile>`` chain, never the FPM profile. PAM
  is deliberately not in the chain: libpam's setcred audit record opens an
  AF_NETLINK socket that the pinned filter refuses with EPERM. The three
  capability options zero every set, including the bounding set the collector's
  DAC witness also zeroes.
  An unsupported architecture, missing/foreign filter or setpriv without the
  required flags refuses before any argv.

See docs/PRODUCTION_HELPER_INSTALL_2_1_44.md.
"""

from __future__ import annotations

import configparser
import fcntl
import base64
import fnmatch
import grp
import hashlib
import importlib.util
import io
import json
import os
import platform
import pwd
import re
import secrets
import shutil
import signal
import stat
import subprocess
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Mapping


_TRANSACTION_PATH = Path(__file__).with_name("deployment_transaction_v2_1_44.py")
import sys as _transaction_sys
_TRANSACTION_MODULE_NAME = "_wpcg_deployment_transaction_v2_1_44"
_TRANSACTION_MODULE = _transaction_sys.modules.get(_TRANSACTION_MODULE_NAME)
if _TRANSACTION_MODULE is None:
    _TRANSACTION_SPEC = importlib.util.spec_from_file_location(
        _TRANSACTION_MODULE_NAME, _TRANSACTION_PATH)
    if _TRANSACTION_SPEC is None or _TRANSACTION_SPEC.loader is None:
        raise RuntimeError("database_transaction_module_unavailable")
    _TRANSACTION_MODULE = importlib.util.module_from_spec(_TRANSACTION_SPEC)
    _transaction_sys.modules[_TRANSACTION_MODULE_NAME] = _TRANSACTION_MODULE
    _TRANSACTION_SPEC.loader.exec_module(_TRANSACTION_MODULE)
DatabaseReleaseTransaction = _TRANSACTION_MODULE.DatabaseReleaseTransaction
TransactionIdentity = _TRANSACTION_MODULE.TransactionIdentity
TransactionRefused = _TRANSACTION_MODULE.TransactionRefused
load_execution_policy = _TRANSACTION_MODULE.load_execution_policy
database_fingerprint = _TRANSACTION_MODULE.database_fingerprint
restore_receipt_sha256 = _TRANSACTION_MODULE.restore_receipt_sha256
create_database_backup = _TRANSACTION_MODULE.create_database_backup
restore_backup_to_isolated = _TRANSACTION_MODULE.restore_backup_to_isolated
cleanup_isolated_databases = _TRANSACTION_MODULE.cleanup_isolated_databases
verify_background_fences = _TRANSACTION_MODULE.verify_background_fences
bind_transaction_environment = _TRANSACTION_MODULE.bind_environment_contract
_verify_backup_sql = _TRANSACTION_MODULE._verify_backup_sql

# The V3 review policy is privileged admission logic. The entrypoint registers
# the exact bytes it hash-verified under this module name before loading this
# backend; the file fallback exists only for unprivileged synthetic tests.
_REVIEW_POLICY_PATH = Path(__file__).with_name("release_review_policy_v3_2.py")
_REVIEW_POLICY_MODULE_NAME = "_wpcg_release_review_policy_v3_2"
_REVIEW_POLICY_MODULE = _transaction_sys.modules.get(_REVIEW_POLICY_MODULE_NAME)
if _REVIEW_POLICY_MODULE is None:
    _REVIEW_POLICY_SPEC = importlib.util.spec_from_file_location(
        _REVIEW_POLICY_MODULE_NAME, _REVIEW_POLICY_PATH)
    if _REVIEW_POLICY_SPEC is None or _REVIEW_POLICY_SPEC.loader is None:
        raise RuntimeError("release_review_policy_module_unavailable")
    _REVIEW_POLICY_MODULE = importlib.util.module_from_spec(_REVIEW_POLICY_SPEC)
    _transaction_sys.modules[_REVIEW_POLICY_MODULE_NAME] = _REVIEW_POLICY_MODULE
    _REVIEW_POLICY_SPEC.loader.exec_module(_REVIEW_POLICY_MODULE)
ReviewRefused = _REVIEW_POLICY_MODULE.ReviewRefused
verify_agent_release_reviews = _REVIEW_POLICY_MODULE.verify_agent_release_reviews

# The 2.1.44 environment contract owns the confinement pin and the schema-3
# observation check. The entrypoint registers the exact hash-verified bytes
# under this name before loading the backend; the file fallback exists only
# for unprivileged synthetic tests.
_ENVIRONMENT_PATH = Path(__file__).with_name("deployment_environment_contract_2_1_44.py")
_ENVIRONMENT_MODULE_NAME = "_wpcg_deployment_environment_contract_2_1_44"
_ENVIRONMENT_MODULE = _transaction_sys.modules.get(_ENVIRONMENT_MODULE_NAME)
if _ENVIRONMENT_MODULE is None:
    _ENVIRONMENT_SPEC = importlib.util.spec_from_file_location(
        _ENVIRONMENT_MODULE_NAME, _ENVIRONMENT_PATH)
    if _ENVIRONMENT_SPEC is None or _ENVIRONMENT_SPEC.loader is None:
        raise RuntimeError("environment_contract_module_unavailable")
    _ENVIRONMENT_MODULE = importlib.util.module_from_spec(_ENVIRONMENT_SPEC)
    _transaction_sys.modules[_ENVIRONMENT_MODULE_NAME] = _ENVIRONMENT_MODULE
    _ENVIRONMENT_SPEC.loader.exec_module(_ENVIRONMENT_MODULE)
EnvironmentRefused = _ENVIRONMENT_MODULE.EnvironmentRefused


HELPER_VERSION = "2.1.44"
HELPER_CONTRACT = "wpcaregrid-deployment-profile-v2.2"
ROOT_CONSOLE_UID = 0
ROOT_CONSOLE_GID = 0
MAX_TRANSFER_DIRECTORY_ENTRIES = 64
# Pinned AF_NETLINK seccomp boundary installed by one root setpriv invocation
# that then drops credentials without PAM and execs aa-exec for every production
# CLI command. Contract bytes own the pin; nothing here is configurable.
SECCOMP_FILTER_PATH = Path(_ENVIRONMENT_MODULE.SECCOMP_FILTER_PATH)
SECCOMP_FILTER_SHA256 = _ENVIRONMENT_MODULE.SECCOMP_FILTER_SHA256
SECCOMP_FILTER_BYTES = _ENVIRONMENT_MODULE.SECCOMP_FILTER_BYTES
SECCOMP_ARCH = _ENVIRONMENT_MODULE.SECCOMP_ARCH
SECCOMP_SETPRIV = _ENVIRONMENT_MODULE.SECCOMP_SETPRIV
SECCOMP_AA_EXEC = _ENVIRONMENT_MODULE.SECCOMP_AA_EXEC
# Host interfaces read by the root-only confinement collector (patched only by synthetic tests).
CONFINEMENT_PROC_ROOT = Path("/proc")
CONFINEMENT_CGROUP_ROOT = Path("/sys/fs/cgroup")
CONFINEMENT_APPARMOR_PROFILES = Path("/sys/kernel/security/apparmor/profiles")
CONFINEMENT_APPARMOR_ENABLED = Path("/sys/module/apparmor/parameters/enabled")
MAX_CONFINEMENT_FILE_BYTES = 1_000_000
CONFINEMENT_CRONTAB = Path("/var/spool/cron/crontabs/www-data")
CONFINEMENT_SYSTEM_CRONTAB = Path("/etc/crontab")
CONFINEMENT_CRON_D = Path("/etc/cron.d")
CONFINEMENT_AT_SPOOL = Path("/var/spool/cron/atjobs")
SUPERVISOR_CONFIG = Path("/etc/supervisor/supervisord.conf")
SUPERVISOR_CONF_D = Path("/etc/supervisor/conf.d")
# Prefix for fence marker paths (patched only by synthetic tests).
FENCE_MARKER_ROOT = Path("/")
PHASE_B_POLICY_PATH = Path("/etc/wpcaregrid-deploy/profiles/staging-next-phase-b-2.0.0.json")
PROFILE = "staging-next"
DATABASE = "wpcg_staging_next"
APPLICATION_HOST = "staging-next.wpcaregrid.com"
EXPECTED_FPM_SOCKET = "/run/php/php8.5-fpm.sock"
PHP_VERSION = "8.5"
PHP_BINARY = "/usr/bin/php8.5"
PHP_FPM_UNIT = "php8.5-fpm"
MYSQL_VERSION = "8.4"
BOUND_ENVIRONMENT = None
RELEASE_REVIEW_LEDGER_ISSUE = 174
# An incomplete ledger is never accepted as evidence. A GitHub comment body is
# at most 65,536 characters, so a full 100-comment page fits the response bound
# below even when every comment is a large report artifact. Full pages keep the
# request count (unauthenticated GitHub API quota) as low as possible.
RELEASE_REVIEW_LEDGER_PAGE_SIZE = 100
RELEASE_REVIEW_LEDGER_MAX_COMMENTS = 5000
RELEASE_REVIEW_LEDGER_MAX_PAGE_BYTES = 8_000_000
RELEASE_REVIEW_REFUSAL_CODES = frozenset({
    "review_subject_invalid", "review_evidence_invalid", "review_evidence_ambiguous",
    "review_correction_invalid", "review_correction_target_invalid",
    "review_correction_not_append_only", "review_correction_subject_mismatch",
    "review_correction_ambiguous", "review_record_invalid", "review_evidence_missing",
    "review_not_pass", "review_roles_not_separate",
    "review_artifact_invalid", "review_artifact_size_invalid",
    "review_artifact_hash_mismatch", "review_artifact_encoding_invalid",
    "review_artifact_missing", "review_artifact_record_mismatch",
    "artifact_correction_invalid", "artifact_correction_target_invalid",
    "artifact_correction_not_append_only", "artifact_correction_subject_mismatch",
    "artifact_correction_ambiguous", "artifact_correction_report_invalid",
})
REVIEW_ARTIFACT_PREFIX = "WPCG_RELEASE_REVIEW_ARTIFACT_V3"
REVIEW_ARTIFACT_RE = re.compile(
    r"WPCG_RELEASE_REVIEW_ARTIFACT_V3\n"
    r"role=(integration_qa|appsec)\n"
    r"pr=([1-9][0-9]{0,8})\n"
    r"head_sha=([0-9a-f]{40})\n"
    r"base_sha=([0-9a-f]{40})\n"
    r"agent=([a-z0-9][a-z0-9._-]{2,63})\n"
    r"report_sha256=([0-9a-f]{64})\n"
    r"report_base64=([A-Za-z0-9+/]+={0,2})\n?\Z"
)
ARTIFACT_CORRECTION_PREFIX = "WPCG_RELEASE_ARTIFACT_CORRECTION_V3"
ARTIFACT_CORRECTION_RE = re.compile(
    r"WPCG_RELEASE_ARTIFACT_CORRECTION_V3\n"
    r"target_comment_id=([1-9][0-9]{0,19})\n"
    r"target_body_sha256=([0-9a-f]{64})\n"
    r"target_pr=([1-9][0-9]{0,8})\n"
    r"target_head_sha=([0-9a-f]{40})\n"
    r"target_base_sha=([0-9a-f]{40})\n"
    r"target_role=(integration_qa|appsec)\n"
    r"disposition=INVALIDATED\n"
    r"reason_code=(legacy_artifact_schema_invalid|owner_authorized_exact_artifact_invalidation)\n?\Z"
)
AGENT_RE = re.compile(r"[a-z0-9][a-z0-9._-]{2,63}\Z")
LEGACY_ARTIFACT_ALLOWLIST = {
    6901547471: {"body_sha256": "60f4e44dc88d587f669d56c76ed2bc4aa4f9d0f0b133782a8b34107d37560821", "pr": 408, "head_sha": "a3776603e8ea8135811b739dd6194a6ddbd73ac1", "base_sha": "88e1518da9abcee611afb66202fd7b613eaec99f", "role": "integration_qa", "agent": "/root/qa_pr407_409", "report_sha256": "4102b53aacc23f1426338c76b71699898499228ce81b6f00a854009fbbb9f078", "report_encoding": "valid"},
    6901849333: {"body_sha256": "3d8323ea12903264bd1508021c198f2b9f06922465d8c240dd4009ff5f5c7c94", "pr": 408, "head_sha": "5f0a818c0eac04f618fff3d9977cd378b2cc6dda", "base_sha": "5b94fe9920875e6c5693850799646c7751ec4f41", "role": "integration_qa", "agent": "/root/qa_pr407_409", "report_sha256": "53b2c627ad64a272bc67babea128e18eb2825d9aac1edb797f541dba72f091a6", "report_encoding": "valid"},
    6901985822: {"body_sha256": "db4987243fe4f17cab4f5c321d03f7f351d7685f7ff7e21d5f08a59642cc55fa", "pr": 409, "head_sha": "19c951f94082b03a8f0880039e59410cede60cf0", "base_sha": "8bb4d458513ac8c70f52250685a7bbf46cbc1e11", "role": "integration_qa", "agent": "/root/qa_pr409_rebase", "report_sha256": "edf04bbf830e8c92bedb7df8f90ddb9c03b8537f98477a796087a83ac10bccdd", "report_encoding": "invalid_base64"},
    6901986071: {"body_sha256": "4d5aab5035320bbf80b54d31ad0b270295c14dc813718ca1e6896a8440038dd2", "pr": 409, "head_sha": "19c951f94082b03a8f0880039e59410cede60cf0", "base_sha": "8bb4d458513ac8c70f52250685a7bbf46cbc1e11", "role": "appsec", "agent": "/root/appsec_pr409_rebase", "report_sha256": "7fd9eba9ca0bfd462737bfb081dd715716a943b2b7eabf989e405205decaf7fd", "report_encoding": "invalid_base64"},
    6902000274: {"body_sha256": "51fe41506d94fbb103eca975c8dc9472b9774378b47fd4b0c2d1b3b08d86d9f3", "pr": 409, "head_sha": "19c951f94082b03a8f0880039e59410cede60cf0", "base_sha": "8bb4d458513ac8c70f52250685a7bbf46cbc1e11", "role": "integration_qa", "agent": "/root/qa_pr409_rebase", "report_sha256": "2471561f859d41a02e6a964bd81c76fc88cecaccd86346aef1730c18390fc19f", "report_encoding": "valid"},
    6902000507: {"body_sha256": "6cf263f97df033a4a3b02efe4959998fc82e86c4127cae4452b96d987646c921", "pr": 409, "head_sha": "19c951f94082b03a8f0880039e59410cede60cf0", "base_sha": "8bb4d458513ac8c70f52250685a7bbf46cbc1e11", "role": "appsec", "agent": "/root/appsec_pr409_rebase", "report_sha256": "88918ea3972522f5fefa6335368e420f7a1c4b11ffb8198c0e89d2e684a302f0", "report_encoding": "valid"},
}
EXACT_OWNER_ARTIFACT_INVALIDATION_ALLOWLIST = {
    6945646697: {"body_sha256": "f21e60bcc35288d3b2501a5afb99f19f996e82e1bac22bfa7c6e264834af8b27",
                 "pr": 417, "head_sha": "3f0f84ad26a5fe7b6fd01ce4be711a416ddb230f",
                 "base_sha": "822f284575306c8a5474c37ac87672df24a70ae6",
                 "role": "integration_qa"},
    6945647897: {"body_sha256": "4c6d2f0c7490fdcf26b2cdfe9e66c812b1b4af490fcb8bddd30849d71addeeaa",
                 "pr": 417, "head_sha": "3f0f84ad26a5fe7b6fd01ce4be711a416ddb230f",
                 "base_sha": "822f284575306c8a5474c37ac87672df24a70ae6",
                 "role": "appsec"},
}
MAX_REVIEW_REPORT_BYTES = 45 * 1024
PRIMARY_BRANCH = "claude/ecstatic-wozniak-oemyuf"
GITHUB_API = "https://api.github.com"
GITHUB_REPOSITORY = "zsoltacsai/wpcaregrid"
REQUIRED_CI_JOBS = (
    "Quality (lint, style, dependencies, build, secrets)",
    "Connector tests in WordPress (PHP 8.4, sqlite)",
    "Connector tests in WordPress (PHP 8.4, mysql)",
    "Connector tests in WordPress (PHP 8.4, mariadb)",
    "Server tests (PHP 8.5, mysql)",
    "Server SQLite regression gate (PHP 8.5)",
)
APPLICATION_SHA_RE = re.compile(r"[0-9a-f]{40}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
MAX_ARCHIVE_BYTES = 512 * 1024 * 1024
MAX_UNPACKED_BYTES = 2 * 1024 * 1024 * 1024
MAX_ARCHIVE_FILES = 100_000
MAX_HTTP_BODY_BYTES = 1024 * 1024
REQUIRED_RUNTIME_FILES = frozenset({
    "artisan", "composer.json", "composer.lock", "bootstrap/app.php", "public/index.php",
    "routes/web.php",
})

# Composer's shared vendor is generated with the shared directory as its base
# path, so its project namespace prefixes point at ``shared/app`` rather than at
# the release. Each release therefore carries a tiny managed bridge that loads
# the exact shared loader and re-binds only the project's own namespaces to that
# release. The shared vendor bytes are never modified and the dependency tree is
# still bound by composer.lock/installed.json.
_ROOT_AUTOLOAD_PREFIXES = (
    ("App\\", "app"),
    ("Database\\Factories\\", "database/factories"),
    ("Database\\Seeders\\", "database/seeders"),
)
_VENDOR_BRIDGE_NAME = "autoload.php"
# Top-level shared vendor entries that every bridge must link, whatever the release lock says.
_VENDOR_REQUIRED_TOP_LEVEL = frozenset({"composer", "bin"})

# Phase A deliberately permits only non-runtime marketing files. Any other
# changed, added, or deleted path is treated as requiring the Phase B DB/recovery
# contract. This is a positive allowlist, not a manifest boolean.
PHASE_A_PATH_PREFIXES = (
    "lang/",
    "public/build/",
    "public/images/",
    "resources/css/",
    "resources/js/",
    "resources/views/marketing/",
)
PHASE_A_PATHS = frozenset({"resources/views/pages/home.blade.php",
                           "resources/views/pages/pricing.blade.php"})
GIT_ARCHIVE_EXCLUDED_PATHS = frozenset({".github/", "CHANGELOG.md", ".styleci.yml"})


def _git_archive_excludes(name: str) -> bool:
    return any(name.startswith(path) if path.endswith("/") else name == path
               for path in GIT_ARCHIVE_EXCLUDED_PATHS)


@dataclass(frozen=True)
class StagingProfile:
    name: str
    application_link: Path
    releases_dir: Path
    incoming_dir: Path
    inbox_dir: Path
    state_dir: Path
    receipts_dir: Path
    shared_env_file: Path
    shared_storage_dir: Path
    shared_vendor_dir: Path
    basic_auth_file: Path | None
    mysql_server_uuid_sha256: str | None
    helper_artifact_sha256: str | None
    php_fpm_uid: int
    php_fpm_gid: int
    test_git_repo: Path | None
    allowed_uid: int
    expected_owner_uid: int
    acceptance_urls: tuple[tuple[str, int], ...]
    vendor_generations_dir: Path | None = None
    build_application_bootstrap: bool = False
    verify_test_database: bool = False
    test_only: bool = False
    protected_acceptance_urls: tuple[str, ...] = ()
    phase_b_policy_file: Path | None = None
    phase_b_policy_sha256: str | None = None
    phase_b_test_only_paths: Mapping[str, object] | None = None
    environment_contract: object | None = None
    # Owner of the untrusted incoming transfer directory (never the caller).
    transfer_uid: int = -1
    bootstrap_policy_sha256: str | None = None


STAGING_NEXT_PROFILE = StagingProfile(
    name=PROFILE,
    application_link=Path("/var/www/wpcaregrid-staging-new"),
    releases_dir=Path("/var/lib/wpcaregrid-deploy/staging-next/releases"),
    incoming_dir=Path("/var/lib/wpcaregrid-deploy/staging-next/incoming"),
    inbox_dir=Path("/var/lib/wpcaregrid-deploy/staging-next/inbox"),
    state_dir=Path("/var/lib/wpcaregrid-deploy/staging-next/state"),
    receipts_dir=Path("/var/lib/wpcaregrid-deploy/staging-next/receipts"),
    shared_env_file=Path("/var/lib/wpcaregrid-deploy/staging-next/shared/.env"),
    shared_storage_dir=Path("/var/lib/wpcaregrid-deploy/staging-next/shared/storage"),
    shared_vendor_dir=Path("/var/lib/wpcaregrid-deploy/staging-next/shared/vendor"),
    basic_auth_file=Path("/etc/wpcaregrid-deploy/staging-next-basic-auth.json"),
    mysql_server_uuid_sha256=None,  # Bound in the root-owned environment policy at installation.
    helper_artifact_sha256=None,  # Installed from the exact versioned helper artifact manifest.
    php_fpm_uid=-1,  # Bound by the root-owned staging-next profile policy.
    php_fpm_gid=-1,  # Bound by the root-owned staging-next profile policy.
    build_application_bootstrap=True,
    test_git_repo=None,
    allowed_uid=-1,  # Loaded from the exact root-owned profile policy.
    expected_owner_uid=0,
    acceptance_urls=(
        ("https://staging-next.wpcaregrid.com/up", 200),
        ("https://staging-next.wpcaregrid.com/hu", 200),
        ("https://staging-next.wpcaregrid.com/en", 200),
        ("https://staging-next.wpcaregrid.com/register", 404),
        ("https://staging-next.wpcaregrid.com/checkout", 404),
        ("https://staging-next.wpcaregrid.com/api", 404),
    ),
    protected_acceptance_urls=(
        "https://staging-next.wpcaregrid.com/hu",
        "https://staging-next.wpcaregrid.com/en",
    ),
    phase_b_policy_file=PHASE_B_POLICY_PATH,
    phase_b_policy_sha256=None,
)

def bind_environment_contract(contract) -> None:
    """Bind module-level database/runtime checks to one immutable profile."""
    global PROFILE, DATABASE, APPLICATION_HOST, EXPECTED_FPM_SOCKET
    global PHP_VERSION, PHP_BINARY, PHP_FPM_UNIT, MYSQL_VERSION, PHASE_B_POLICY_PATH, BOUND_ENVIRONMENT
    if getattr(contract, "name", None) not in {"staging-next", "production"} \
            or getattr(contract, "enabled", None) is not True:
        raise DeployRefused("environment_contract_invalid")
    required = ("database", "host", "php_version", "php_fpm_socket", "php_fpm_unit",
                "mysql_version", "deploy_user",
                "application_link", "release_root", "incoming_root", "inbox_root", "state_root",
                "backup_root", "shared_env_file", "shared_storage_root", "shared_vendor_root",
                "php_fpm_uid", "php_fpm_gid", "deploy_uid",
                "maintenance_marker", "worker_fence_marker", "scheduler_fence_marker")
    if any(getattr(contract, key, None) is None for key in required):
        raise DeployRefused("environment_contract_incomplete")
    if contract.mysql_version != "8.4" or contract.php_version not in {"8.4", "8.5"}:
        raise DeployRefused("environment_runtime_contract_invalid")
    if contract.name == "production" and not _sha(contract.database_server_uuid_sha256, SHA256_RE):
        raise DeployRefused("environment_database_identity_unavailable")
    if contract.name != "production":
        raise DeployRefused("environment_contract_invalid")
    if contract.deploy_user != "deploy":
        raise DeployRefused("environment_deploy_identity_invalid")
    if getattr(contract, "privileged_invocation", None) != "root-console-direct":
        raise DeployRefused("environment_privileged_invocation_invalid")
    if getattr(contract, "php_fpm_confinement", None) is None:
        raise DeployRefused("environment_confinement_unbound")
    bind_transaction_environment(contract)
    PROFILE = contract.name
    DATABASE = contract.database
    APPLICATION_HOST = contract.host
    EXPECTED_FPM_SOCKET = contract.php_fpm_socket
    PHP_VERSION = contract.php_version
    PHP_BINARY = f"/usr/bin/php{PHP_VERSION}"
    PHP_FPM_UNIT = contract.php_fpm_unit
    MYSQL_VERSION = contract.mysql_version
    PHASE_B_POLICY_PATH = _TRANSACTION_MODULE.PHASE_B_POLICY_PATH
    BOUND_ENVIRONMENT = contract


def profile_for_environment(contract, *, helper_artifact_sha256: str,
                            phase_b_policy_sha256: str | None = None,
                            expected_owner_uid: int = 0) -> StagingProfile:
    """Construct the one immutable backend profile authorized by a contract."""
    bind_environment_contract(contract)
    _require(_sha(helper_artifact_sha256, SHA256_RE), "helper_artifact_identity_invalid")
    _require(_sha(phase_b_policy_sha256, SHA256_RE), "phase_b_policy_pin_invalid")
    basic_auth = None
    protected_urls = ()
    denied_routes = (
        ("/register", 404), ("/checkout", 404), ("/login", 404),
        ("/account", 404), ("/owner", 404), ("/operator", 404),
        ("/api", 404), ("/api/v1/connector/pair", 404),
        ("/stripe/webhook", 404), ("/staff/activate/synthetic-token", 404),
    )
    return StagingProfile(
        name=contract.name, application_link=Path(contract.application_link),
        releases_dir=Path(contract.release_root), incoming_dir=Path(contract.incoming_root),
        inbox_dir=Path(contract.inbox_root), state_dir=Path(contract.state_root),
        receipts_dir=Path(contract.state_root).parent / "receipts",
        shared_env_file=Path(contract.shared_env_file), shared_storage_dir=Path(contract.shared_storage_root),
        vendor_generations_dir=Path(_ENVIRONMENT_MODULE.PRODUCTION_VENDOR_GENERATIONS_ROOT),
        shared_vendor_dir=Path(contract.shared_vendor_root), basic_auth_file=basic_auth,
        mysql_server_uuid_sha256=contract.database_server_uuid_sha256,
        helper_artifact_sha256=helper_artifact_sha256, php_fpm_uid=contract.php_fpm_uid,
        php_fpm_gid=contract.php_fpm_gid, test_git_repo=None, allowed_uid=ROOT_CONSOLE_UID,
        expected_owner_uid=expected_owner_uid, transfer_uid=contract.deploy_uid,
        acceptance_urls=tuple((f"https://{contract.host}{path}", status) for path, status in (
            ("/up", 200), ("/hu", 200), ("/en", 200), *denied_routes,
        )),
        build_application_bootstrap=True, verify_test_database=False, test_only=False,
        protected_acceptance_urls=protected_urls,
        phase_b_policy_file=_TRANSACTION_MODULE.PHASE_B_POLICY_PATH,
        phase_b_policy_sha256=phase_b_policy_sha256, environment_contract=contract,
    )


@dataclass(frozen=True)
class DeploymentResult:
    status: str
    reason: str
    application_sha: str | None = None
    previous_sha: str | None = None
    artifact_sha256: str | None = None
    receipt_path: str | None = None
    receipt_sha256: str | None = None
    failure_cause: str | None = None
    recovery_details: Mapping[str, object] | None = None


class DeployRefused(Exception):
    """Sanitized fail-closed result. Message must be a fixed code."""


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise DeployRefused(reason)


def _sha(value: object, pattern: re.Pattern[str]) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _verify_marketing_environment(profile: StagingProfile, observed: object) -> None:
    """Require the production release gate's exact, secret-free runtime identity."""
    if profile.name != "production":
        return
    expected_fields = {
        "application_environment", "deployment_environment", "application_url",
        "debug", "marketing_profile", "marketing_enforcement", "staging_admin_qa_enabled",
        "owner_identity_valid", "owner_database_uuid_sha256",
    }
    expected_fields.update({"database", "version", "uuid_sha256", "server_socket", "connection_status"})
    _require(isinstance(observed, Mapping) and set(observed) == expected_fields,
             "production_marketing_environment_unavailable")
    _require(observed["application_environment"] == "production"
             and observed["deployment_environment"] == "production"
             and observed["application_url"] == f"https://{APPLICATION_HOST}"
             and observed["debug"] is False
             and observed["marketing_profile"] in {"marketing_only", "production_owner"}
             and observed["marketing_enforcement"] == "enforced"
             and observed["staging_admin_qa_enabled"] is False,
             "production_marketing_profile_invalid")
    if observed["marketing_profile"] == "production_owner":
        _require(observed["owner_identity_valid"] is True
                 and _sha(observed["owner_database_uuid_sha256"], SHA256_RE)
                 and observed["owner_database_uuid_sha256"] == observed["uuid_sha256"],
                 "production_owner_identity_invalid")


def _strict_json(raw: bytes) -> Mapping[str, object]:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate_key")
            result[key] = value
        return result

    value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    _require(isinstance(value, dict), "manifest_schema_invalid")
    return value


def _safe_profile(profile: StagingProfile) -> None:
    _require(profile.name == PROFILE, "profile_not_enabled")
    if not profile.test_only:
        _require(BOUND_ENVIRONMENT is not None and profile.environment_contract == BOUND_ENVIRONMENT,
                 "environment_contract_not_bound")
        _require(str(profile.application_link) == BOUND_ENVIRONMENT.application_link
                 and str(profile.releases_dir) == BOUND_ENVIRONMENT.release_root
                 and str(profile.incoming_dir) == BOUND_ENVIRONMENT.incoming_root
                 and str(profile.inbox_dir) == BOUND_ENVIRONMENT.inbox_root
                 and str(profile.state_dir) == BOUND_ENVIRONMENT.state_root
                 and str(profile.receipts_dir).startswith(BOUND_ENVIRONMENT.state_root.rsplit("/", 1)[0] + "/")
                 and str(profile.shared_env_file) == BOUND_ENVIRONMENT.shared_env_file
                 and str(profile.shared_storage_dir) == BOUND_ENVIRONMENT.shared_storage_root
                 and str(profile.shared_vendor_dir) == BOUND_ENVIRONMENT.shared_vendor_root
                 and str(profile.vendor_generations_dir) == _ENVIRONMENT_MODULE.PRODUCTION_VENDOR_GENERATIONS_ROOT
                 and profile.vendor_generations_dir == profile.releases_dir / ".vendor-generations",
                 "environment_path_identity_mismatch")
        expected_host = BOUND_ENVIRONMENT.host
        _require(all(url.startswith(f"https://{expected_host}/") and "@" not in url
                     for url, _status in profile.acceptance_urls), "acceptance_environment_mismatch")
        _require(profile.name != "production" or profile.basic_auth_file is None,
                 "production_auth_profile_invalid")
        _require(profile.name != "production" or DATABASE.startswith("wpcg_prod_"),
                 "production_database_scope_invalid")
    _require(bool(profile.acceptance_urls), "acceptance_contract_missing")
    _require(all(type(status) is int and 100 <= status <= 599 for _, status in profile.acceptance_urls),
             "acceptance_contract_invalid")
    paths = (profile.application_link, profile.releases_dir, profile.incoming_dir, profile.inbox_dir,
             profile.state_dir, profile.receipts_dir, profile.shared_env_file,
             profile.shared_storage_dir, profile.shared_vendor_dir)
    if profile.vendor_generations_dir is not None:
        paths += (profile.vendor_generations_dir,)
    if profile.basic_auth_file is not None:
        paths += (profile.basic_auth_file,)
    for path in paths:
        _require(path.is_absolute() and ".." not in path.parts, "profile_path_invalid")
    _require(profile.helper_artifact_sha256 is None or _sha(profile.helper_artifact_sha256, SHA256_RE),
             "helper_artifact_identity_invalid")
    if not profile.test_only:
        _require(profile.phase_b_policy_file == PHASE_B_POLICY_PATH,
            "phase_b_policy_path_invalid")
        _require(_sha(profile.phase_b_policy_sha256, SHA256_RE), "phase_b_policy_pin_invalid")
    _require(type(profile.php_fpm_gid) is int and profile.php_fpm_gid >= 0,
             "php_fpm_group_policy_invalid")
    _require(type(profile.php_fpm_uid) is int and profile.php_fpm_uid >= 0,
             "php_fpm_user_policy_invalid")
    if not profile.test_only:
        _require(profile.php_fpm_uid > 0 and profile.php_fpm_gid > 0,
                 "php_fpm_identity_policy_invalid")
        _require(profile.allowed_uid == ROOT_CONSOLE_UID and profile.expected_owner_uid == 0,
                 "root_console_profile_invalid")
        _require(type(profile.transfer_uid) is int and profile.transfer_uid > 0
                 and profile.transfer_uid == BOUND_ENVIRONMENT.deploy_uid
                 and profile.transfer_uid not in {profile.php_fpm_uid, profile.php_fpm_gid},
                 "transfer_identity_invalid")
    else:
        _require(type(profile.transfer_uid) is int and profile.transfer_uid >= 0,
                 "transfer_identity_invalid")


def _lstat(path: Path, reason: str):
    try:
        return path.lstat()
    except OSError:
        raise DeployRefused(reason) from None


def _verify_directory_chain(path: Path, *, owner_uid: int, exact_mode: int | None = None) -> None:
    _require(path.is_absolute(), "directory_path_invalid")
    parts = path.parts
    cursor = Path(parts[0])
    for component in parts[1:]:
        cursor = cursor / component
        info = _lstat(cursor, "directory_unavailable")
        _require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode), "directory_metadata_invalid")
        _require(info.st_uid == owner_uid, "directory_owner_invalid")
        if cursor == path and exact_mode is not None:
            _require(stat.S_IMODE(info.st_mode) == exact_mode, "directory_mode_invalid")
        else:
            _require(stat.S_IMODE(info.st_mode) & 0o022 == 0, "directory_writable_by_group_or_other")


def _read_regular_nofollow(path: Path, *, max_bytes: int, expected_uid: int | None = None,
                           expected_mode: int | None = None) -> bytes:
    info = _lstat(path, "file_unavailable")
    _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode), "file_metadata_invalid")
    _require(info.st_size <= max_bytes, "file_size_invalid")
    if expected_uid is not None:
        _require(info.st_uid == expected_uid, "file_owner_invalid")
    if expected_mode is not None:
        _require(stat.S_IMODE(info.st_mode) == expected_mode, "file_mode_invalid")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(path, flags)
        try:
            opened = os.fstat(fd)
            _require(stat.S_ISREG(opened.st_mode) and opened.st_ino == info.st_ino
                     and opened.st_dev == info.st_dev and opened.st_size == info.st_size,
                     "file_changed_during_open")
            if expected_uid is not None:
                _require(opened.st_uid == expected_uid, "file_owner_invalid")
            if expected_mode is not None:
                _require(stat.S_IMODE(opened.st_mode) == expected_mode, "file_mode_invalid")
            with os.fdopen(fd, "rb", closefd=False) as stream:
                raw = stream.read(max_bytes + 1)
            _require(len(raw) == opened.st_size, "file_read_incomplete")
            return raw
        finally:
            os.close(fd)
    except DeployRefused:
        raise
    except OSError:
        raise DeployRefused("file_read_failed") from None


def _canonical_files_hash(entries: Mapping[str, str]) -> str:
    raw = "".join(f"{name}\0{digest}\n" for name, digest in sorted(entries.items())).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _safe_member_name(name: str, *, allow_manifest: bool = False) -> str:
    _require(isinstance(name, str) and "\\" not in name and "\x00" not in name, "archive_path_invalid")
    path = PurePosixPath(name)
    _require(not path.is_absolute() and bool(path.parts), "archive_path_invalid")
    _require(all(part not in {"", ".", ".."} for part in path.parts), "archive_path_invalid")
    normalized = path.as_posix()
    _require(normalized == name.rstrip("/"), "archive_path_invalid")
    _require(not any(part in {".git", "node_modules", "storage", "vendor"} for part in path.parts),
             "archive_forbidden_path")
    _require(normalized not in {".env", "bootstrap/cache/config.php"}
             and (allow_manifest or normalized != "release-manifest.json"),
             "archive_forbidden_path")
    if normalized.startswith("bootstrap/cache/"):
        _require(normalized == "bootstrap/cache/.gitignore", "archive_forbidden_path")
    return normalized


# One exact, already-paused predecessor bootstrap can resume without changing
# its archive, embedded manifest, transaction identity or execution context.
# This grants no new app authorization: normal CI/reviews/crypto/file inventory,
# policy pins, journal and runtime checks still execute unchanged.
_RESUME_2130_APP = "ed4159dde1106ba725d90eb6a4887c77ccbf7a2b"
_RESUME_2130_ARTIFACT = "4eea9a717b8030660286e873b52c24cfe58914b5cdd9f47785e09abb5603353b"
_RESUME_2130_HELPER = "40d7118829e873cd017851486bbe91c4f0bff736559c3119e523a28322434e2f"
# The production release activated by helper 2.1.35 (measured on the host, immutable).
_PRED_2135_APP = "e905ce681c5382a831e02edcba0bf023b5b49de6"
_PRED_2135_ARTIFACT = "6039ef40c0e48c45298215a4d2fc233fe89f73ee5960b09e24c1d54370bad666"
_PRED_2135_HELPER = "622fcbabf9f39ecdd8729a462332c1129acc6c237f34b3241b54f2ef06a9ed37"
_PRED_2135_RECEIPT = "ca8b2c1387ab353a01332a45347284f8a42bbe5a6c99266b2dc5418f6c4c8b0f"


_PRED_2138_APP = "61ee57f58b7cc0ffb937b7d2887059659b7f0acf"
_PRED_2138_ARTIFACT = "53863b24c74c88f563964ff4fba94d250a78ce95145bc2861d1c34e5af142aa2"
_PRED_2138_HELPER = "27e2f25651d573610d1964adedf35b2aad04b2f4a4e9b67fae287e7c12f41df7"
_PRED_2138_RECEIPT = "6c94d09d68dceb60b2856a329709a458d3dd2509877bed84b945f554a770f357"
# The production release built and activated by helper 2.1.39 (measured on the host, read-only, immutable).
_PRED_2139_APP = "8b63f36aa404113b756633a081d87cb2c91c44d1"
_PRED_2139_ARTIFACT = "17d6436d85ce13e6f431f45afe32a62e88f1fbb76a05faba36bb3a9eef2dade4"
_PRED_2139_HELPER = "5174ab784242ed527b4584bf48860437413693c78e6d517dc4e0ab479b0a627a"
_PRED_2139_RECEIPT = "be8bb38bc9d4deb6786d77ca061e0e5f6ca7b9dc30328cdc42ea88cafdf517d6"
# The production release built and activated by helper 2.1.40 (measured on the host, read-only, immutable).
_PRED_2140_APP = "4b4e9ba88899c157184d63951cee6d7f70c6f992"
_PRED_2140_ARTIFACT = "d4469f75ad3331b261e4f0f14b8fd741fd949c6b19a6095efba74c5c1b7f1a90"
_PRED_2140_HELPER = "e9e518087f5a6a81e250fbc252bc9a0239c36bf85a07c2c284a53bfde0ef8d5b"
_PRED_2140_RECEIPT = "cd43621217c7e797915d8239b7427c9d467f3102851ace279983df2d7d7c0269"

# Measured read-only on the host by N0 (2026-12-11 23:24-23:26 UTC): the live
# release manifest and the PASS receipt carry the same application artifact.
# All four pins must match; a missing or different value authorizes nothing.
_PRED_2141_APP = "4f70acf9c017d75468756d5c53302a6511069a88"
_PRED_2141_HELPER = "de468d12ec17b5028d350adf329d3f4a40241982fbd2bdf9d9f6c20690e1c8b9"
_PRED_2141_RECEIPT = "f017faf468056fc6f83f526fa753f0aafed786eabbe46e2684376e27f80d90a6"
_PRED_2141_ARTIFACT = "6cac34f396e42ae9a1d9168a8cc2bc2739b06a41af4442777f48c5b3b80f691c"

# The release built by helper 2.1.42 that was live when 2.1.43 took over (PR #647 merge).
_PRED_2142_APP = "80f3059de36c154af69ec90950b6a362700e5d55"
_PRED_2142_HELPER = "fb2919392086784e42f00e5f91fb1b510d9079882e6474df1ee18d38c944c5c7"
_PRED_2142_RECEIPT = "37414a9e618f6d38eb83cb60445173896548ea79347abb255be0d5f3a723cd4f"
_PRED_2142_ARTIFACT = "aa65e190216f8f22719ef2dd19cac64261573e5e33ca17f6ae8481c018d6ef41"

# The live release built and activated by helper 2.1.43 (PR #684 merge, measured
# on the host 2026-12-30). If 2.1.43 releases again before 2.1.44 is enabled,
# these four pins must be measured and reviewed again.
_PRED_2143_APP = "06e2525810dbae271c2b4f3a8bb5dc26f68dd1fd"
_PRED_2143_HELPER = "374a8348cee61f5bcd18ff97c5e42dffe094d76db7c1013bf868974e2584e08e"
_PRED_2143_RECEIPT = "724f14ff116330e9b56c6865c0846a11c65168e4c1cf35464b44f2eb6ed65cce"
_PRED_2143_ARTIFACT = "bbf714268d81f253d1c3164023f5feb51b3dd0fa42f9a6281b5d37643b587c5e"


def _release_helper_identity(manifest, *, application_sha, artifact_sha256,
                             helper_artifact_sha256):
    if (manifest.get("helper_version") == HELPER_VERSION
            and manifest.get("helper_sha256") == helper_artifact_sha256):
        return True
    # Exact reviewed normal release built for 2.1.33; no general version fallback.
    if (application_sha == "5ede15f49a5db70f3230561227ddfff5910548bd"
            and manifest.get("application_sha") == application_sha
            and artifact_sha256 == "287384b52db490157880faefe411567d99d722d5d6db7b02c33ead6afdde4a2f"
            and manifest.get("helper_version") == "2.1.33"
            and manifest.get("helper_sha256") == "dce7cd9fe88ad9ae4c757b42deda0e3d5107be64b2335189111e1bed54c17b3d"
            and "installation_mode" not in manifest):
        return True
    # Exact active release built and activated by helper 2.1.35 (PR #509 merge); one release only.
    if (application_sha == _PRED_2135_APP
            and manifest.get("application_sha") == _PRED_2135_APP
            and artifact_sha256 == _PRED_2135_ARTIFACT
            and manifest.get("helper_version") == "2.1.35"
            and manifest.get("helper_sha256") == _PRED_2135_HELPER
            and "installation_mode" not in manifest):
        return True
    if (application_sha == _PRED_2138_APP
            and manifest.get("application_sha") == _PRED_2138_APP
            and artifact_sha256 == _PRED_2138_ARTIFACT
            and manifest.get("helper_version") == "2.1.38"
            and manifest.get("helper_sha256") == _PRED_2138_HELPER
            and "installation_mode" not in manifest):
        return True
    # Exact active release built and activated by helper 2.1.39; one release only.
    if (application_sha == _PRED_2139_APP
            and manifest.get("application_sha") == _PRED_2139_APP
            and artifact_sha256 == _PRED_2139_ARTIFACT
            and manifest.get("helper_version") == "2.1.39"
            and manifest.get("helper_sha256") == _PRED_2139_HELPER
            and "installation_mode" not in manifest):
        return True
    # Exact active release built and activated by helper 2.1.40; one release only.
    if (application_sha == _PRED_2140_APP
            and manifest.get("application_sha") == _PRED_2140_APP
            and artifact_sha256 == _PRED_2140_ARTIFACT
            and manifest.get("helper_version") == "2.1.40"
            and manifest.get("helper_sha256") == _PRED_2140_HELPER
            and "installation_mode" not in manifest):
        return True
    if (_sha(_PRED_2141_ARTIFACT, SHA256_RE)
            and application_sha == _PRED_2141_APP
            and manifest.get("application_sha") == _PRED_2141_APP
            and artifact_sha256 == _PRED_2141_ARTIFACT
            and manifest.get("helper_version") == "2.1.41"
            and manifest.get("helper_sha256") == _PRED_2141_HELPER
            and "installation_mode" not in manifest):
        return True
    # Exact active release built and activated by helper 2.1.42; one release only.
    if (application_sha == _PRED_2142_APP
            and manifest.get("application_sha") == _PRED_2142_APP
            and artifact_sha256 == _PRED_2142_ARTIFACT
            and manifest.get("helper_version") == "2.1.42"
            and manifest.get("helper_sha256") == _PRED_2142_HELPER
            and "installation_mode" not in manifest):
        return True
    # Exact active release built and activated by helper 2.1.43; one release only.
    if (application_sha == _PRED_2143_APP
            and manifest.get("application_sha") == _PRED_2143_APP
            and artifact_sha256 == _PRED_2143_ARTIFACT
            and manifest.get("helper_version") == "2.1.43"
            and manifest.get("helper_sha256") == _PRED_2143_HELPER
            and "installation_mode" not in manifest):
        return True
    return (manifest.get("installation_mode") == "BOOTSTRAP_EMPTY_V1"
            and application_sha == _RESUME_2130_APP
            and manifest.get("application_sha") == _RESUME_2130_APP
            and artifact_sha256 == _RESUME_2130_ARTIFACT
            and manifest.get("helper_version") == "2.1.30"
            and manifest.get("helper_sha256") == _RESUME_2130_HELPER)


def _extract_archive(archive_bytes: bytes, destination: Path, *, app_sha: str, base_sha: str,
                     artifact_sha: str, helper_artifact_sha256: str) -> tuple[Mapping[str, str], Mapping[str, object]]:
    _require(len(archive_bytes) <= MAX_ARCHIVE_BYTES, "artifact_size_invalid")
    _require(hashlib.sha256(archive_bytes).hexdigest() == artifact_sha, "artifact_hash_mismatch")
    try:
        import io
        tar = tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:")
    except (tarfile.TarError, OSError):
        raise DeployRefused("artifact_archive_invalid") from None

    file_hashes: dict[str, str] = {}
    manifest = None
    seen: set[str] = set()
    unpacked_bytes = 0
    members = tar.getmembers()
    _require(0 < len(members) <= MAX_ARCHIVE_FILES, "artifact_file_count_invalid")
    try:
        for member in members:
            _require(not (member.issym() or member.islnk() or member.isdev() or member.isfifo()),
                     "archive_link_or_special_file_rejected")
            if member.isdir():
                name = member.name.rstrip("/")
                if name:
                    _safe_member_name(name)
                    (destination / name).mkdir(parents=True, exist_ok=True, mode=0o755)
                continue
            _require(member.isfile(), "archive_member_type_invalid")
            name = _safe_member_name(member.name, allow_manifest=True)
            _require(name not in seen, "archive_duplicate_path")
            seen.add(name)
            unpacked_bytes += member.size
            _require(member.size >= 0 and unpacked_bytes <= MAX_UNPACKED_BYTES, "artifact_unpacked_size_invalid")
            source = tar.extractfile(member)
            _require(source is not None, "archive_member_unreadable")
            raw = source.read(member.size + 1)
            _require(len(raw) == member.size, "archive_member_size_mismatch")
            if name == "release-manifest.json":
                manifest = _strict_json(raw)
                continue
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
            try:
                with os.fdopen(fd, "wb", closefd=True) as stream:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
            except OSError:
                raise DeployRefused("artifact_extract_failed") from None
            file_hashes[name] = hashlib.sha256(raw).hexdigest()
        _require(manifest is not None, "release_manifest_missing")
        expected_manifest_keys = {"schema", "profile", "application_sha", "base_application_sha",
                                  "php_minimum", "database_scope", "database_migrations",
                                  "files_sha256", "helper_version",
                                  "helper_sha256", "helper_contract", "frontend_build"}
        if manifest.get("installation_mode") == "BOOTSTRAP_EMPTY_V1":
            expected_manifest_keys.update({"installation_mode", "migration_inventory_sha256"})
        _require(set(manifest) == expected_manifest_keys, "release_manifest_schema_invalid")
        _require(type(manifest["schema"]) is int and manifest["schema"] == 1
                 and manifest["profile"] == PROFILE and manifest["application_sha"] == app_sha
                and manifest["base_application_sha"] == base_sha
                and manifest["php_minimum"] in {"8.4", "8.5"}
                and tuple(map(int, manifest["php_minimum"].split("."))) <= tuple(map(int, PHP_VERSION.split(".")))
                 and manifest["database_scope"] in {"unchanged", "migrations"}
                 and _release_helper_identity(manifest, application_sha=app_sha,
                     artifact_sha256=artifact_sha, helper_artifact_sha256=helper_artifact_sha256)
                 and manifest["helper_contract"] == HELPER_CONTRACT
                 and _sha(manifest["helper_sha256"], SHA256_RE)
                 ,
                 "release_manifest_identity_mismatch")
        database_migrations = manifest["database_migrations"]
        _require(isinstance(database_migrations, list) and len(database_migrations) <= 1000
                 and all(isinstance(item, dict) and set(item) == {"name", "sha256"}
                         and isinstance(item.get("name"), str)
                         and re.fullmatch(r"[0-9]{4}_[0-9]{2}_[0-9]{2}_[0-9]{6}_[a-z0-9_]+",
                                          item["name"]) is not None
                         and _sha(item.get("sha256"), SHA256_RE) for item in database_migrations)
                 and len({item["name"] for item in database_migrations}) == len(database_migrations)
                 and database_migrations == sorted(database_migrations, key=lambda item: item["name"])
                 and ((manifest["database_scope"] == "unchanged" and not database_migrations)
                      or (manifest["database_scope"] == "migrations" and bool(database_migrations))),
                 "release_migration_manifest_invalid")
        for migration in database_migrations:
            rel = "database/migrations/" + migration["name"] + ".php"
            raw_migration = _read_regular_nofollow(
                destination / rel, max_bytes=MAX_UNPACKED_BYTES,
                expected_uid=os.geteuid(), expected_mode=0o644)
            _require(hashlib.sha256(raw_migration).hexdigest() == migration["sha256"],
                     "release_migration_identity_mismatch")
        _require(_sha(manifest["files_sha256"], SHA256_RE)
                 and manifest["files_sha256"] == _canonical_files_hash(file_hashes),
                 "release_file_manifest_mismatch")
        _verify_frontend_build(manifest["frontend_build"], destination, file_hashes)
        return file_hashes, manifest
    finally:
        tar.close()


def _release_manifest(profile: StagingProfile, release_dir: Path, *, expected_uid: int,
                      max_bytes: int = 262_144) -> Mapping[str, object]:
    raw = _read_regular_nofollow(release_dir / "release-manifest.json", max_bytes=max_bytes,
                                 expected_uid=expected_uid, expected_mode=0o644)
    manifest = _strict_json(raw)
    expected = {"schema", "profile", "application_sha", "base_application_sha", "php_minimum",
                "database_scope", "database_migrations", "files_sha256", "artifact_sha256", "helper_version",
                "helper_sha256", "helper_contract", "frontend_build"}
    if manifest.get("installation_mode") == "BOOTSTRAP_EMPTY_V1":
        expected.update({"installation_mode", "migration_inventory_sha256"})
    if "database_rehearsal_required" in manifest:
        _require(manifest["database_rehearsal_required"] is True,
                 "release_database_rehearsal_marker_invalid")
        expected.add("database_rehearsal_required")
    _require(set(manifest) == expected and type(manifest.get("schema")) is int and manifest["schema"] == 1
             and manifest.get("profile") == profile.name
             and _release_helper_identity(manifest, application_sha=release_dir.name,
                 artifact_sha256=manifest.get("artifact_sha256"),
                 helper_artifact_sha256=profile.helper_artifact_sha256)
             and manifest.get("helper_contract") == HELPER_CONTRACT
             and _sha(manifest.get("helper_sha256"), SHA256_RE)
             and manifest.get("application_sha") == release_dir.name
             and _sha(manifest.get("base_application_sha"), APPLICATION_SHA_RE)
             and manifest.get("php_minimum") in {"8.4", "8.5"}
             and tuple(map(int, manifest["php_minimum"].split("."))) <= tuple(map(int, PHP_VERSION.split(".")))
             and manifest.get("database_scope") in {"unchanged", "migrations"}
             and isinstance(manifest.get("database_migrations"), list)
             and _sha(manifest.get("files_sha256"), SHA256_RE)
             and _sha(manifest.get("artifact_sha256"), SHA256_RE),
             "release_manifest_identity_invalid")
    return manifest


def _verify_frontend_build(build: object, release_dir: Path,
                           files: Mapping[str, str]) -> None:
    """Validate generated assets, their lockfile binding, and Vite references."""
    _require(isinstance(build, dict) and set(build) == {
        "node_version", "npm_version", "package_lock_sha256", "files_sha256",
    }, "frontend_build_manifest_invalid")
    node_version = build.get("node_version")
    npm_version = build.get("npm_version")
    _require(isinstance(node_version, str) and re.fullmatch(r"v22\.\d+\.\d+", node_version)
             and isinstance(npm_version, str) and re.fullmatch(r"10\.\d+\.\d+", npm_version),
             "frontend_builder_version_unsupported")
    lock_raw = _read_regular_nofollow(release_dir / "package-lock.json", max_bytes=MAX_UNPACKED_BYTES,
                                      expected_uid=os.geteuid(), expected_mode=0o644)
    _require(_sha(build.get("package_lock_sha256"), SHA256_RE)
             and hashlib.sha256(lock_raw).hexdigest() == build["package_lock_sha256"],
             "frontend_lock_identity_mismatch")
    generated = {name: digest for name, digest in files.items() if name.startswith("public/build/")}
    _require("public/build/manifest.json" in generated, "frontend_manifest_missing")
    canonical = "".join(f"{name}\0{digest}\n" for name, digest in sorted(generated.items())).encode()
    _require(_sha(build.get("files_sha256"), SHA256_RE)
             and hashlib.sha256(canonical).hexdigest() == build["files_sha256"],
             "frontend_asset_manifest_mismatch")
    raw = _read_regular_nofollow(release_dir / "public/build/manifest.json", max_bytes=2_000_000,
                                 expected_uid=os.geteuid(), expected_mode=0o644)
    vite = _strict_json(raw)
    _require(isinstance(vite, dict) and bool(vite), "vite_manifest_invalid")
    references = set()
    for record in vite.values():
        _require(isinstance(record, dict), "vite_manifest_invalid")
        for key in ("file",):
            value = record.get(key)
            _require(isinstance(value, str), "vite_manifest_invalid")
            references.add("public/build/" + _safe_vite_asset(value))
        for key in ("css", "assets"):
            values = record.get(key, [])
            _require(isinstance(values, list), "vite_manifest_invalid")
            for value in values:
                _require(isinstance(value, str), "vite_manifest_invalid")
                references.add("public/build/" + _safe_vite_asset(value))
        for key in ("imports", "dynamicImports"):
            values = record.get(key, [])
            _require(isinstance(values, list) and all(isinstance(value, str) and value in vite
                                                     for value in values),
                     "vite_manifest_invalid")
    _require(references == (set(generated) - {"public/build/manifest.json"}) and bool(references),
             "vite_manifest_asset_missing_or_unreferenced")


def _safe_vite_asset(value: str) -> str:
    path = PurePosixPath(value)
    _require(not path.is_absolute() and "\\" not in value
             and all(part not in {"", ".", ".."} for part in path.parts),
             "vite_asset_path_invalid")
    _require(path.as_posix() == value, "vite_asset_path_invalid")
    return path.as_posix()


def _valid_interrupted_cache_file(info, profile: StagingProfile) -> bool:
    ownership = {(profile.expected_owner_uid, 0),
                 (profile.expected_owner_uid, profile.php_fpm_gid),
                 (profile.php_fpm_uid, profile.php_fpm_gid)}
    return (stat.S_ISREG(info.st_mode) and (info.st_uid, info.st_gid) in ownership
            and stat.S_IMODE(info.st_mode) in {0o600, 0o640, 0o644, 0o755}
            and info.st_nlink == 1 and info.st_size <= 16 * 1024 * 1024)


def _bridge_owner_valid(info, profile: StagingProfile) -> bool:
    """The bridge is root-owned in production; synthetic tests stay exact on UID."""
    return (info.st_uid == profile.expected_owner_uid
            and (profile.expected_owner_uid != 0 or info.st_gid == 0))


def _php_single_quoted(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _verify_release_root_autoload(release_dir: Path, expected_uid: int) -> None:
    """Bind the release's own root namespaces to the reviewed Composer mapping."""
    raw = _read_regular_nofollow(release_dir / "composer.json", max_bytes=1_000_000,
                                 expected_uid=expected_uid, expected_mode=0o644)
    try:
        composer = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise DeployRefused("release_root_autoload_invalid") from None
    expected = {prefix: rel + "/" for prefix, rel in _ROOT_AUTOLOAD_PREFIXES}
    autoload = composer.get("autoload") if isinstance(composer, dict) else None
    psr4 = autoload.get("psr-4") if isinstance(autoload, dict) else None
    _require(isinstance(psr4, dict) and psr4 == expected, "release_root_autoload_invalid")
    for _prefix, rel in _ROOT_AUTOLOAD_PREFIXES:
        info = _lstat(release_dir / rel, "release_root_autoload_path_invalid")
        _require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                 and info.st_uid == expected_uid
                 and stat.S_IMODE(info.st_mode) & 0o022 == 0,
                 "release_root_autoload_path_invalid")


def _vendor_bridge_bytes(profile: StagingProfile) -> bytes:
    lines = [
        "<?php",
        "// WP CareGrid per-release Composer root-namespace bridge (helper 2.1.33).",
        "// Shared dependency bytes and the shared vendor tree are never modified.",
        "$loader = require " + _php_single_quoted(str(profile.shared_vendor_dir / "autoload.php")) + ";",
        "$base = dirname(__DIR__);",
    ]
    for prefix, rel in _ROOT_AUTOLOAD_PREFIXES:
        lines.append("$loader->setPsr4(" + _php_single_quoted(prefix)
                     + ", [$base . " + _php_single_quoted("/" + rel) + "]);")
    lines.extend(["return $loader;", ""])
    return "\n".join(lines).encode("utf-8")


def package_map(packages: list[object]) -> dict[str, tuple[str, str]]:
    result = {}
    for package in packages:
        _require(isinstance(package, dict), "composer_provenance_invalid")
        name, version = package.get("name"), package.get("version")
        _require(isinstance(name, str) and re.fullmatch(r"[a-z0-9_.-]+/[a-z0-9_.-]+", name)
                 and isinstance(version, str) and re.fullmatch(r"[A-Za-z0-9.+~-]{1,128}", version),
                 "composer_provenance_invalid")
        dist = package.get("dist")
        source = package.get("source")
        dist_ref = dist.get("reference") if isinstance(dist, dict) else None
        source_ref = source.get("reference") if isinstance(source, dict) else None
        reference = dist_ref or source_ref
        _require(isinstance(reference, str) and re.fullmatch(r"[A-Za-z0-9._/-]{1,256}", reference),
                 "composer_provenance_invalid")
        _require(name not in result, "composer_provenance_duplicate_package")
        result[name] = (version, reference)
    return result


_GENERATION_DIGEST_RE = re.compile(r"[0-9a-f]{64}")
_GENERATION_KEYS = frozenset({"schema", "packages_sha256", "tree_sha256", "archive_sha256",
                              "build_lock_sha256", "package_count"})


def _generation_path(profile, digest):
    root = profile.vendor_generations_dir
    _require(root is not None and root == profile.releases_dir / ".vendor-generations"
             and root.is_absolute() and ".." not in root.parts, "vendor_generation_root_invalid")
    _require(isinstance(digest, str) and _GENERATION_DIGEST_RE.fullmatch(digest),
             "vendor_generation_digest_invalid")
    return root / digest


def _vendor_bridge_bytes_v2(profile, digest):
    # Frozen format: live 2.1.42 releases carry these exact bytes, so the label stays.
    loader = _generation_path(profile, digest) / "vendor" / "autoload.php"
    lines = [
        "<?php",
        "// WP CareGrid per-release Composer root-namespace bridge (helper 2.1.42, vendor generation).",
        f"// Generation {digest}; generation bytes are never modified.",
        "$loader = require " + _php_single_quoted(str(loader)) + ";",
        "$base = dirname(__DIR__);",
    ]
    for prefix, rel in _ROOT_AUTOLOAD_PREFIXES:
        lines.append("$loader->setPsr4(" + _php_single_quoted(prefix)
                     + ", [$base . " + _php_single_quoted("/" + rel) + "]);")
    lines.extend(["return $loader;", ""])
    return "\n".join(lines).encode("utf-8")


def _generation_directory(profile, path):
    info = _lstat(path, "vendor_generation_missing")
    _require(stat.S_ISDIR(info.st_mode) and _bridge_owner_valid(info, profile)
             and stat.S_IMODE(info.st_mode) == 0o755, "vendor_generation_directory_invalid")


def _generation_file(profile, path, limit):
    info = _lstat(path, "vendor_generation_incomplete")
    _require(_bridge_owner_valid(info, profile) and info.st_nlink == 1, "vendor_generation_file_invalid")
    return _read_regular_nofollow(path, max_bytes=limit, expected_uid=profile.expected_owner_uid,
                                  expected_mode=0o644)


def _generation_tree_hash(profile, vendor):
    entries = {}
    pending = [vendor]
    total = 0
    while pending:
        with os.scandir(pending.pop()) as scan:
            for entry in scan:
                path = Path(entry.path)
                name = path.relative_to(vendor).as_posix()
                info = _lstat(path, "vendor_generation_incomplete")
                total += info.st_size
                _require(len(entries) < MAX_ARCHIVE_FILES and total <= MAX_UNPACKED_BYTES,
                         "vendor_generation_unbounded")
                if stat.S_ISDIR(info.st_mode):
                    _generation_directory(profile, path)
                    entries[name + "/"] = "directory"
                    pending.append(path)
                else:
                    raw = _generation_file(profile, path, min(info.st_size, MAX_ARCHIVE_BYTES))
                    entries[name] = hashlib.sha256(raw).hexdigest()
    return _bootstrap_json_hash(entries)


def _generation_json(raw):
    try:
        return _strict_json(raw)
    except (ValueError, RecursionError):
        raise DeployRefused("vendor_generation_json_invalid") from None


def _generation_packages(document):
    packages = document.get("packages")
    _require(isinstance(packages, list) and 1 <= len(packages) <= 512, "composer_provenance_invalid")
    return _bootstrap_json_hash(package_map(packages))


def _verify_vendor_generation(profile, digest, *, full_tree):
    directory = _generation_path(profile, digest)
    vendor = directory / "vendor"
    for path in (directory.parent, directory, vendor, vendor / "composer", vendor / "bin"):
        _generation_directory(profile, path)
    with os.scandir(directory) as scan:
        _require(all(entry.name in {"generation.json", "vendor"} for entry in scan),
                 "vendor_generation_inventory_invalid")
    raw = _generation_file(profile, directory / "generation.json", 4096)
    doc = _generation_json(raw)
    _require(set(doc) == _GENERATION_KEYS and type(doc["schema"]) is int and doc["schema"] == 1
             and type(doc["package_count"]) is int and 1 <= doc["package_count"] <= 512
             and doc["packages_sha256"] == digest
             and all(_sha(doc[key], SHA256_RE) for key in ("tree_sha256", "archive_sha256", "build_lock_sha256"))
             and raw == json.dumps(doc, sort_keys=True, separators=(",", ":")).encode() + b"\n",
             "vendor_generation_manifest_invalid")
    installed = _generation_json(_generation_file(profile, vendor / "composer/installed.json", 8_000_000))
    _require(installed.get("dev") is False and installed.get("dev-package-names") == []
             and _generation_packages(installed) == digest
             and len(installed["packages"]) == doc["package_count"], "composer_vendor_lock_mismatch")
    _generation_file(profile, vendor / "autoload.php", 16_000_000)
    _verify_shared_root_classmap_absent(profile, vendor)
    real = _generation_file(profile, vendor / "composer/autoload_real.php", 16_000_000)
    _require(b"setClassMapAuthoritative(true)" not in real and b"setApcuPrefix(" not in real,
             "vendor_generation_loader_invalid")
    if full_tree:
        _require(_generation_tree_hash(profile, vendor) == doc["tree_sha256"], "vendor_generation_tree_mismatch")
    return doc


def _generation_for_lock(profile, release_dir):
    raw = _read_regular_nofollow(release_dir / "composer.lock", max_bytes=16_000_000,
                                 expected_uid=profile.expected_owner_uid, expected_mode=0o644)
    lock = _generation_json(raw)
    _require(isinstance(lock.get("packages-dev"), list), "composer_provenance_invalid")
    return _generation_packages(lock), hashlib.sha256(raw).hexdigest()


def _verify_generation_for_lock(profile, release_dir, *, full_tree):
    digest, lock_sha = _generation_for_lock(profile, release_dir)
    doc = _verify_vendor_generation(profile, digest, full_tree=full_tree)
    # Regeneration from the lock binds both digest occurrences and the entire
    # absolute loader path without ever resolving a path supplied by the bridge.
    _verify_vendor_bridge(profile, release_dir, generation=digest)
    return {"lock_sha256": lock_sha, "build_lock_sha256": doc["build_lock_sha256"],
            "vendor_generation": {"packages_sha256": digest, "tree_sha256": doc["tree_sha256"]}}


def _verify_release_vendor(profile, release_dir, *, released=False):
    bridge = release_dir / "vendor"
    info = _lstat(bridge, "release_vendor_bridge_invalid")
    _require(stat.S_ISDIR(info.st_mode) and _bridge_owner_valid(info, profile)
             and stat.S_IMODE(info.st_mode) == 0o755, "release_vendor_bridge_invalid")
    raw = _read_regular_nofollow(bridge / _VENDOR_BRIDGE_NAME, max_bytes=65_536,
                                 expected_uid=profile.expected_owner_uid, expected_mode=0o644)
    if raw == _vendor_bridge_bytes(profile):
        _verify_shared_vendor_for_lock(profile, release_dir, released=released)
        return {}
    return _verify_generation_for_lock(profile, release_dir, full_tree=True)


def _create_candidate_bridge(profile, release_dir, *, bootstrap):
    if bootstrap:
        _create_vendor_bridge(profile, release_dir, generation=None)
        _verify_shared_vendor_for_lock(profile, release_dir)
    else:
        digest, _ = _generation_for_lock(profile, release_dir)
        _verify_vendor_generation(profile, digest, full_tree=True)
        _create_vendor_bridge(profile, release_dir, generation=digest)


def _create_vendor_bridge(profile: StagingProfile, release_dir: Path, *, generation: str | None) -> None:
    """Create the per-release vendor bridge without writing shared vendor bytes."""
    _verify_release_root_autoload(release_dir, profile.expected_owner_uid)
    source = profile.shared_vendor_dir if generation is None else _generation_path(profile, generation) / "vendor"
    vendor = release_dir / "vendor"
    _require(not os.path.lexists(vendor), "release_vendor_bridge_collision")
    try:
        os.mkdir(vendor, 0o755)
        if os.geteuid() == 0:
            os.chown(vendor, profile.expected_owner_uid, 0)
        os.chmod(vendor, 0o755)
        for entry in sorted(source.iterdir(), key=lambda item: item.name):
            if entry.name == _VENDOR_BRIDGE_NAME:
                continue
            os.symlink(str(entry), vendor / entry.name)
        raw = _vendor_bridge_bytes(profile) if generation is None else _vendor_bridge_bytes_v2(profile, generation)
        path = vendor / _VENDOR_BRIDGE_NAME
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                     | getattr(os, "O_NOFOLLOW", 0), 0o644)
        try:
            if os.geteuid() == 0:
                os.fchown(fd, profile.expected_owner_uid, 0)
            os.fchmod(fd, 0o644)
            with os.fdopen(fd, "wb", closefd=False) as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(fd)
        finally:
            os.close(fd)
        _verify_vendor_bridge(profile, release_dir, generation=generation)
    except BaseException:
        _remove_vendor_bridge(release_dir)
        raise


def _verify_vendor_bridge(profile: StagingProfile, release_dir: Path, *,
                          generation: str | None = None, optional_names: frozenset[str] = frozenset()) -> None:
    """Verify the exact per-release bridge.

    ``optional_names`` is empty except for an already released release whose lock is a strict
    subset of the shared vendor: then only the top-level vendor names that belong solely to
    packages outside that lock may be absent from the (older) bridge. Every present entry is
    still an exact symlink to the same shared entry, and nothing outside the shared tree is
    accepted.
    """
    _require(_VENDOR_BRIDGE_NAME not in optional_names
             and not optional_names & _VENDOR_REQUIRED_TOP_LEVEL, "release_vendor_bridge_inventory_invalid")
    _verify_release_root_autoload(release_dir, profile.expected_owner_uid)
    vendor = release_dir / "vendor"
    info = _lstat(vendor, "release_vendor_bridge_invalid")
    _require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
             and _bridge_owner_valid(info, profile) and stat.S_IMODE(info.st_mode) == 0o755,
             "release_vendor_bridge_invalid")
    if generation is None:
        root = profile.shared_vendor_dir
        expected = _vendor_bridge_bytes(profile)
    else:
        _require(not optional_names, "release_vendor_bridge_inventory_invalid")
        root = _generation_path(profile, generation) / "vendor"
        expected = _vendor_bridge_bytes_v2(profile, generation)
    shared = {entry.name: entry for entry in root.iterdir()}
    with os.scandir(vendor) as scan:
        entries = {entry.name: entry.path for entry in scan}
    _require((generation is None or _VENDOR_BRIDGE_NAME in entries) and set(entries) <= set(shared)
             and set(shared) - set(entries) <= optional_names,
             "release_vendor_bridge_inventory_invalid")
    for name, source in shared.items():
        if name not in entries:
            continue
        path = vendor / name
        item = _lstat(path, "release_vendor_bridge_invalid")
        if name == _VENDOR_BRIDGE_NAME:
            _require(stat.S_ISREG(item.st_mode) and not stat.S_ISLNK(item.st_mode)
                     and _bridge_owner_valid(item, profile) and item.st_nlink == 1
                     and stat.S_IMODE(item.st_mode) == 0o644 and item.st_size <= 65_536,
                     "release_vendor_bridge_invalid")
            raw = _read_regular_nofollow(path, max_bytes=65_536,
                                         expected_uid=profile.expected_owner_uid,
                                         expected_mode=0o644)
            _require(raw == expected,
                     "release_vendor_bridge_content_invalid")
        else:
            _require(stat.S_ISLNK(item.st_mode) and _bridge_owner_valid(item, profile),
                     "release_vendor_bridge_inventory_invalid")
            try:
                observed = os.readlink(path)
            except OSError:
                raise DeployRefused("release_vendor_bridge_inventory_invalid") from None
            _require(observed == str(source), "release_vendor_bridge_inventory_invalid")


def _remove_vendor_bridge(release_dir: Path) -> None:
    vendor = release_dir / "vendor"
    try:
        info = os.lstat(vendor)
    except FileNotFoundError:
        return
    if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
        return
    try:
        with os.scandir(vendor) as scan:
            entries = [entry.path for entry in scan]
        for path in entries:
            try:
                entry_info = os.lstat(path)
            except FileNotFoundError:
                continue
            if stat.S_ISDIR(entry_info.st_mode) and not stat.S_ISLNK(entry_info.st_mode):
                shutil.rmtree(path, ignore_errors=True)
            else:
                try:
                    os.unlink(path)
                except FileNotFoundError:
                    pass
        os.rmdir(vendor)
    except OSError:
        pass


def _verify_shared_root_classmap_absent(profile: StagingProfile, vendor: Path | None = None) -> None:
    """The shared loader must not classmap-shadow the per-release root namespaces."""
    path = (vendor or profile.shared_vendor_dir) / "composer" / "autoload_classmap.php"
    try:
        raw = _read_regular_nofollow(path, max_bytes=16_000_000,
                                     expected_uid=profile.expected_owner_uid,
                                     expected_mode=0o644)
    except DeployRefused:
        raise DeployRefused("shared_vendor_incomplete") from None
    for prefix, _rel in _ROOT_AUTOLOAD_PREFIXES:
        literal = ("'" + prefix.replace("\\", "\\\\")).encode("ascii")
        _require(literal not in raw, "shared_vendor_root_classmap_shadow")


def _hash_release_tree(release_dir: Path, *, expected_uid: int,
                      shared_env_file: Path, shared_storage_dir: Path,
                      shared_vendor_dir: Path, allow_interrupted_cache: bool = False,
                      php_fpm_uid: int | None = None,
                      php_fpm_gid: int | None = None) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in sorted(release_dir.rglob("*")):
        info = _lstat(path, "release_tree_unavailable")
        if stat.S_ISDIR(info.st_mode):
            continue
        rel = path.relative_to(release_dir).as_posix()
        if rel == "vendor":
            # The vendor directory is a release-local bridge; its exact contents
            # are verified separately by _verify_vendor_bridge().
            _require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode),
                     "release_vendor_bridge_invalid")
            continue
        if rel.startswith("vendor/"):
            continue
        if rel in {".env", "storage"}:
            expected = {".env": shared_env_file, "storage": shared_storage_dir}[rel]
            _require(stat.S_ISLNK(info.st_mode) and os.readlink(path) == str(expected),
                     "release_shared_link_invalid")
            continue
        if rel in {"bootstrap/cache/config.php", "bootstrap/cache/packages.php", "bootstrap/cache/services.php"}:
            allowed_owners = {expected_uid}
            if allow_interrupted_cache and php_fpm_uid is not None:
                allowed_owners.add(php_fpm_uid)
            _require(stat.S_ISREG(info.st_mode) and info.st_uid in allowed_owners
                     and (not allow_interrupted_cache or info.st_gid in {0, php_fpm_gid})
                     and stat.S_IMODE(info.st_mode) in {0o600, 0o640, 0o644}
                     and info.st_nlink == 1 and info.st_size <= 16 * 1024 * 1024,
                     "release_bootstrap_cache_metadata_invalid")
            continue
        if rel.startswith("bootstrap/cache/") and rel != "bootstrap/cache/.gitignore":
            raise DeployRefused("release_bootstrap_cache_unexpected")
        _require(not stat.S_ISLNK(info.st_mode), "release_symlink_rejected")
        _require(stat.S_ISREG(info.st_mode) and info.st_uid == expected_uid
                 and stat.S_IMODE(info.st_mode) == 0o644, "release_file_metadata_invalid")
        if rel == "release-manifest.json":
            continue
        raw = _read_regular_nofollow(path, max_bytes=MAX_UNPACKED_BYTES,
                                     expected_uid=expected_uid, expected_mode=0o644)
        result[rel] = hashlib.sha256(raw).hexdigest()
    return result


def _current_release(profile: StagingProfile, *,
                     released: bool = False) -> tuple[str, Path, Mapping[str, str]]:
    """The verified active release.

    ``released=True`` only where the active release is an already released one (preflight's live
    release, the previous release at the start of ``deploy``, a rollback target or a receipt-backed
    release); it may then sit on a superset shared vendor (see ``_verify_shared_vendor_for_lock``).
    The default, and every path that checks the release being installed, stays exact.
    """
    info = _lstat(profile.application_link, "active_release_missing")
    _require(stat.S_ISLNK(info.st_mode), "active_release_not_symlink")
    try:
        target_text = os.readlink(profile.application_link)
    except OSError:
        raise DeployRefused("active_release_unreadable") from None
    target = Path(target_text)
    if not target.is_absolute():
        target = profile.application_link.parent / target
    _require(target.parent == profile.releases_dir and APPLICATION_SHA_RE.fullmatch(target.name) is not None,
             "active_release_target_invalid")
    release_info = _lstat(target, "active_release_missing")
    _require(stat.S_ISDIR(release_info.st_mode) and release_info.st_uid == profile.expected_owner_uid
             and stat.S_IMODE(release_info.st_mode) == 0o755, "active_release_metadata_invalid")
    manifest = _release_manifest(profile, target, expected_uid=profile.expected_owner_uid)
    _require(manifest.get("application_sha") == target.name and manifest.get("profile") == profile.name,
             "active_release_manifest_invalid")
    files = _hash_release_tree(target, expected_uid=profile.expected_owner_uid,
                               shared_env_file=profile.shared_env_file,
                               shared_storage_dir=profile.shared_storage_dir,
                               shared_vendor_dir=profile.shared_vendor_dir)
    _require(manifest.get("files_sha256") == _canonical_files_hash(files),
             "active_release_content_mismatch")
    _verify_frontend_build(manifest.get("frontend_build"), target, files)
    _require(REQUIRED_RUNTIME_FILES.issubset(files), "active_release_runtime_incomplete")
    _verify_generated_bootstrap_caches(profile, target)
    _verify_shared_inputs(profile)
    _verify_release_vendor(profile, target, released=released)
    return target.name, target, files


def _verify_inactive_release_candidate(profile: StagingProfile, release_dir: Path, *,
                                       application_sha: str, base_sha: str,
                                       artifact_sha256: str) -> Mapping[str, object]:
    """Revalidate an inactive, previously published candidate after process interruption."""
    info = _lstat(release_dir, "release_destination_invalid")
    _require(stat.S_ISDIR(info.st_mode) and info.st_uid == profile.expected_owner_uid
             and stat.S_IMODE(info.st_mode) == 0o755, "release_destination_invalid")
    manifest = _release_manifest(profile, release_dir, expected_uid=profile.expected_owner_uid)
    _require(manifest.get("application_sha") == application_sha
             and manifest.get("base_application_sha") == base_sha
             and manifest.get("artifact_sha256") == artifact_sha256,
             "published_candidate_identity_mismatch")
    # A fully built cache has its own exact metadata contract. Keep it intact;
    # an interrupted package-discovery cache can be scrubbed only when it has
    # no config.php and therefore contains no secret-bearing Laravel settings.
    if profile.build_application_bootstrap:
        try:
            _verify_generated_bootstrap_caches(profile, release_dir)
        except DeployRefused:
            _repair_interrupted_bootstrap_cache(profile, release_dir, manifest)
    files = _hash_release_tree(release_dir, expected_uid=profile.expected_owner_uid,
                               shared_env_file=profile.shared_env_file,
                               shared_storage_dir=profile.shared_storage_dir,
                               shared_vendor_dir=profile.shared_vendor_dir,
                               allow_interrupted_cache=False)
    _require(manifest.get("files_sha256") == _canonical_files_hash(files),
             "published_candidate_content_mismatch")
    _verify_frontend_build(manifest.get("frontend_build"), release_dir, files)
    _verify_artifact_matches_primary(profile, application_sha, release_dir, files, manifest)
    _verify_shared_inputs(profile)
    return manifest


def _repair_interrupted_bootstrap_cache(profile: StagingProfile, release_path: Path,
                                        manifest: Mapping[str, object]) -> None:
    """Reclaim only validated Laravel-generated cache files in an exact inactive release."""
    if not profile.build_application_bootstrap:
        return
    active_info = _lstat(profile.application_link, "active_release_missing")
    _require(stat.S_ISLNK(active_info.st_mode), "active_release_not_symlink")
    try:
        active_text = os.readlink(profile.application_link)
    except OSError:
        raise DeployRefused("active_release_unreadable") from None
    active_path = Path(active_text)
    if not active_path.is_absolute():
        active_path = profile.application_link.parent / active_path
    _require(active_path != release_path, "cache_repair_candidate_is_active")
    cache = release_path / "bootstrap/cache"
    info = _lstat(cache, "bootstrap_cache_unavailable")
    cache_mode = stat.S_IMODE(info.st_mode)
    valid_directory_owner = ((info.st_uid, info.st_gid) in {
        (profile.expected_owner_uid, 0), (profile.php_fpm_uid, profile.php_fpm_gid),
    })
    _require(stat.S_ISDIR(info.st_mode) and valid_directory_owner,
             "interrupted_bootstrap_cache_directory_invalid")
    allowed = {".gitignore", "config.php", "packages.php", "services.php"}
    try:
        entries = {entry.name for entry in os.scandir(cache)}
    except OSError:
        raise DeployRefused("interrupted_bootstrap_cache_unavailable") from None
    _require(entries.issubset(allowed) and ".gitignore" in entries,
             "interrupted_bootstrap_cache_unexpected_entry")
    sealed_directory = (
        (info.st_uid == profile.expected_owner_uid and info.st_gid == 0 and cache_mode == 0o700)
        or (info.st_uid == profile.php_fpm_uid and info.st_gid == profile.php_fpm_gid
            and cache_mode in {0o700, 0o2750})
    )
    # Package discovery may finish, restore root ownership/mode, and then be
    # interrupted before config:cache starts. A root-owned 0755 cache is safe
    # to reclaim only while config.php is absent; never expose an existing
    # configuration cache through a publicly traversable directory.
    package_only_public_directory = (
        info.st_uid == profile.expected_owner_uid and info.st_gid == 0
        and cache_mode == 0o755 and "config.php" not in entries
    )
    _require(sealed_directory or package_only_public_directory,
             "interrupted_bootstrap_cache_directory_invalid")
    gitignore = _lstat(cache / ".gitignore", "release_bootstrap_cache_metadata_invalid")
    _require(stat.S_ISREG(gitignore.st_mode) and gitignore.st_uid == profile.expected_owner_uid
             and gitignore.st_gid == 0 and stat.S_IMODE(gitignore.st_mode) == 0o644
             and gitignore.st_nlink == 1, "release_bootstrap_cache_metadata_invalid")
    generated_names = ("config.php", "packages.php", "services.php")
    for name in generated_names:
        path = cache / name
        try:
            generated = os.lstat(path)
        except FileNotFoundError:
            continue
        _require(_valid_interrupted_cache_file(generated, profile),
                 "interrupted_bootstrap_cache_file_invalid")
    # Seal the directory before touching secret-bearing cache files. In particular,
    # never make an FPM-owned 02750 cache traversable as 0755 while config.php may
    # still be world-readable. A failed cleanup leaves the inactive release sealed.
    try:
        os.chmod(cache, 0o700)
        os.chown(cache, profile.expected_owner_uid, 0)
        for name in generated_names:
            path = cache / name
            try:
                generated = os.lstat(path)
            except FileNotFoundError:
                continue
            _require(_valid_interrupted_cache_file(generated, profile),
                     "interrupted_bootstrap_cache_file_invalid")
            try:
                os.chmod(path, 0o600, follow_symlinks=False)
            except OSError:
                raise DeployRefused("interrupted_bootstrap_cache_restrict_failed") from None
            path.unlink()
        directory_fd = os.open(cache, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        rebuilt_files = _hash_release_tree(
            release_path, expected_uid=profile.expected_owner_uid,
            shared_env_file=profile.shared_env_file, shared_storage_dir=profile.shared_storage_dir,
            shared_vendor_dir=profile.shared_vendor_dir,
        )
        _require(manifest.get("files_sha256") == _canonical_files_hash(rebuilt_files),
                 "published_candidate_content_mismatch")
        os.chmod(cache, 0o755)
    except DeployRefused:
        raise
    except OSError:
        raise DeployRefused("interrupted_bootstrap_cache_repair_failed") from None


def _verify_shared_inputs(profile: StagingProfile) -> None:
    env_info = _lstat(profile.shared_env_file, "shared_environment_unavailable")
    _require(stat.S_ISREG(env_info.st_mode) and env_info.st_uid == profile.expected_owner_uid
             and env_info.st_gid == profile.php_fpm_gid
             and stat.S_IMODE(env_info.st_mode) == 0o640, "shared_environment_metadata_invalid")
    storage_info = _lstat(profile.shared_storage_dir, "shared_storage_unavailable")
    _require(stat.S_ISDIR(storage_info.st_mode) and storage_info.st_uid == profile.php_fpm_uid
             and storage_info.st_gid == profile.php_fpm_gid
             and stat.S_IMODE(storage_info.st_mode) == 0o2770, "shared_storage_metadata_invalid")
    if profile.vendor_generations_dir is not None and os.path.lexists(profile.vendor_generations_dir):
        _generation_directory(profile, profile.vendor_generations_dir)
    vendor_info = _lstat(profile.shared_vendor_dir, "shared_vendor_unavailable")
    _require(stat.S_ISDIR(vendor_info.st_mode) and vendor_info.st_uid == profile.expected_owner_uid
             and stat.S_IMODE(vendor_info.st_mode) == 0o755, "shared_vendor_metadata_invalid")
    autoload_info = _lstat(profile.shared_vendor_dir / "autoload.php", "shared_vendor_incomplete")
    _require(stat.S_ISREG(autoload_info.st_mode) and autoload_info.st_uid == profile.expected_owner_uid
             and stat.S_IMODE(autoload_info.st_mode) == 0o644, "shared_vendor_incomplete")


def _release_has_durable_pass(profile: StagingProfile, release_dir: Path) -> bool:
    """True only when this exact release (directory name, manifest SHA and artifact) has a
    durable, identity-checked PASS receipt. An invalid receipt still refuses (fail-closed)."""
    manifest = _release_manifest(profile, release_dir, expected_uid=profile.expected_owner_uid)
    application_sha, artifact_sha256 = manifest.get("application_sha"), manifest.get("artifact_sha256")
    if not (application_sha == release_dir.name and _sha(application_sha, APPLICATION_SHA_RE)
            and _sha(artifact_sha256, SHA256_RE)):
        return False
    return _successful_receipt(profile, application_sha, artifact_sha256) is not None


def _verify_shared_vendor_for_lock(profile: StagingProfile, release_dir: Path, *,
                                   require_bridge: bool = True, released: bool = False) -> None:
    """Bind legacy or bootstrap shared Composer code to the locked production packages.

    Default (v1 exact rule): the installed production package map equals the
    release lock exactly, as in 2.1.40.

    ``released=True`` (only an already released live/previous/rollback-target release, and only
    when that exact release has a durable PASS receipt; without one the exact rule applies): every
    locked package is installed with the same name, version and reference, and the shared vendor
    may additionally carry packages that are not in this lock, only when each is a non-dev package
    (not listed in ``dev-package-names`` and not in this lock's ``packages-dev``). The bridge then
    needs links only for the locked top-level names. ``dev=false``, the provenance grammar, the
    root ownership and modes, and the classmap-shadow check are unchanged in both modes.
    """
    if released and not _release_has_durable_pass(profile, release_dir):
        # A never-accepted (interrupted) activation is not a released release.
        released = False
    lock_raw = _read_regular_nofollow(release_dir / "composer.lock", max_bytes=16_000_000,
                                      expected_uid=profile.expected_owner_uid, expected_mode=0o644)
    installed_path = profile.shared_vendor_dir / "composer" / "installed.json"
    installed_raw = _read_regular_nofollow(installed_path, max_bytes=8_000_000,
                                           expected_uid=profile.expected_owner_uid,
                                           expected_mode=0o644)
    try:
        lock = json.loads(lock_raw.decode("utf-8"))
        installed = json.loads(installed_raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise DeployRefused("composer_provenance_invalid") from None
    _require(isinstance(lock, dict) and isinstance(lock.get("packages"), list)
             and isinstance(lock.get("packages-dev"), list)
             and isinstance(installed, dict) and installed.get("dev") is False
             and isinstance(installed.get("packages"), list), "composer_provenance_invalid")

    locked = package_map(lock["packages"])
    observed = package_map(installed["packages"])
    _require(len(locked) <= 512 and len(observed) <= 512, "composer_vendor_lock_mismatch")
    optional_names: frozenset[str] = frozenset()
    if not released:
        _require(observed == locked, "composer_vendor_lock_mismatch")
    else:
        _require(all(observed.get(name) == identity for name, identity in locked.items()),
                 "composer_vendor_lock_mismatch")
        extra = set(observed) - set(locked)
        dev_names = installed.get("dev-package-names")
        _require(isinstance(dev_names, list) and all(isinstance(name, str) for name in dev_names),
                 "composer_provenance_invalid")
        locked_dev = package_map(lock["packages-dev"])
        _require(not extra & (set(dev_names) | set(locked_dev)), "composer_vendor_dev_package_present")
        locked_top = {name.split("/", 1)[0] for name in locked}
        optional_names = frozenset({name.split("/", 1)[0] for name in extra} - locked_top
                                   - _VENDOR_REQUIRED_TOP_LEVEL - {_VENDOR_BRIDGE_NAME})
    _verify_shared_root_classmap_absent(profile)
    if require_bridge:
        _verify_vendor_bridge(profile, release_dir, optional_names=optional_names)


def _attach_candidate_shared_links(profile: StagingProfile, candidate: Path, *, bootstrap: bool) -> tuple[Path, ...]:
    """Temporarily attach only pinned shared inputs while rehearsing the candidate."""
    _verify_shared_inputs(profile)
    links = ((candidate / ".env", profile.shared_env_file),
             (candidate / "storage", profile.shared_storage_dir))
    created: list[Path] = []
    try:
        for link, target in links:
            if os.path.lexists(link):
                raise DeployRefused("phase_b_candidate_shared_link_collision")
            os.symlink(str(target), link)
            created.append(link)
        if os.path.lexists(candidate / "vendor"):
            raise DeployRefused("phase_b_candidate_shared_link_collision")
        _create_candidate_bridge(profile, candidate, bootstrap=bootstrap)
        created.append(candidate / "vendor")
    except BaseException:
        _remove_candidate_shared_links(tuple(created))
        raise
    return tuple(created)


def _verify_candidate_shared_links(profile: StagingProfile, candidate: Path, *, bootstrap: bool) -> None:
    """Verify the exact shared-input links on an already published candidate.

    Published candidates can be resumed after a process interruption. Their
    links are part of the immutable release identity, so this path must verify
    them without trying to recreate or replace them.
    """
    _verify_shared_inputs(profile)
    if bootstrap:
        _verify_shared_vendor_for_lock(profile, candidate)
    else:
        _verify_generation_for_lock(profile, candidate, full_tree=True)
    for link, target in ((candidate / ".env", profile.shared_env_file),
                         (candidate / "storage", profile.shared_storage_dir)):
        info = _lstat(link, "release_shared_link_invalid")
        _require(stat.S_ISLNK(info.st_mode), "release_shared_link_invalid")
        try:
            observed = os.readlink(link)
        except OSError:
            raise DeployRefused("release_shared_link_invalid") from None
        _require(observed == str(target), "release_shared_link_invalid")


def _remove_candidate_shared_links(links: tuple[Path, ...]) -> None:
    for link in reversed(links):
        try:
            info = os.lstat(link)
        except FileNotFoundError:
            continue
        except OSError:
            raise DeployRefused("phase_b_candidate_shared_link_cleanup_failed") from None
        if stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode):
            _remove_vendor_bridge(link.parent)
            continue
        if not stat.S_ISLNK(info.st_mode):
            raise DeployRefused("phase_b_candidate_shared_link_changed")
        try:
            os.unlink(link)
        except OSError:
            raise DeployRefused("phase_b_candidate_shared_link_cleanup_failed") from None



# Offline evidence transport is covered by this backend's entrypoint hash.
# The signing private key is never deployed. No online fallback is allowed.
_OFFLINE_BUNDLE_NAMESPACE = {}
exec(compile('#!/usr/bin/env python3\n"""Signed, expiring transport for release evidence; not deployment authority.\n\nThe caller must still execute the versioned helper\'s semantic admission checks.\nThe verification key is supplied by the trusted consumer, never by the bundle.\n"""\nimport base64\nimport hashlib\nimport json\nimport re\nimport subprocess\nimport tempfile\nimport time\nfrom pathlib import Path\n\nMAX_BYTES = 16_000_000\nMAX_LIFETIME = 3600\nREPOSITORY = \'zsoltacsai/wpcaregrid\'\n\n\nclass BundleRefused(ValueError):\n    pass\n\n\ndef canonical(value):\n    return json.dumps(value, sort_keys=True, separators=(\',\', \':\'), ensure_ascii=True).encode(\'ascii\')\n\n\ndef _require(ok, reason):\n    if not ok:\n        raise BundleRefused(reason)\n\n\ndef _unique(pairs):\n    result = {}\n    for key, value in pairs:\n        _require(key not in result, \'bundle_duplicate_key\')\n        result[key] = value\n    return result\n\n\ndef _crypto(args, data, signature=None):\n    with tempfile.TemporaryDirectory(prefix=\'wpcg-evidence-\') as directory:\n        payload = Path(directory) / \'payload\'\n        payload.write_bytes(data)\n        argv = [\'/usr/bin/openssl\', \'pkeyutl\', *args, \'-rawin\', \'-in\', str(payload)]\n        if signature is not None:\n            path = Path(directory) / \'signature\'\n            path.write_bytes(signature)\n            argv += [\'-sigfile\', str(path)]\n        result = subprocess.run(argv, capture_output=True, timeout=15, check=False)\n        _require(result.returncode == 0, \'bundle_signature_invalid\')\n        return result.stdout\n\n\ndef seal(*, application_sha, responses, private_key, now=None, lifetime=1800):\n    now = int(time.time()) if now is None else now\n    _require(type(now) is int and type(lifetime) is int and 0 < lifetime <= MAX_LIFETIME,\n             \'bundle_window_invalid\')\n    document = {\'schema\': 1, \'repository\': REPOSITORY, \'application_sha\': application_sha,\n                \'issued_at\': now, \'expires_at\': now + lifetime, \'responses\': responses}\n    _validate(document, application_sha, now)\n    payload = canonical(document)\n    signature = _crypto([\'-sign\', \'-inkey\', str(private_key)], payload)\n    return canonical({\'payload\': document, \'signature\': base64.b64encode(signature).decode(\'ascii\')}) + b\'\\n\'\n\n\ndef _validate(document, application_sha, now):\n    _require(isinstance(document, dict) and set(document) == {\n        \'schema\', \'repository\', \'application_sha\', \'issued_at\', \'expires_at\', \'responses\'},\n        \'bundle_contract_invalid\')\n    _require(document[\'schema\'] == 1 and document[\'repository\'] == REPOSITORY\n             and re.fullmatch(\'[0-9a-f]{40}\', application_sha) is not None\n             and document[\'application_sha\'] == application_sha, \'bundle_subject_invalid\')\n    issued, expiry = document[\'issued_at\'], document[\'expires_at\']\n    _require(type(issued) is int and type(expiry) is int and issued <= now < expiry\n             and 0 < expiry - issued <= MAX_LIFETIME, \'bundle_window_invalid\')\n    responses = document[\'responses\']\n    _require(isinstance(responses, dict) and 0 < len(responses) <= 1024, \'bundle_responses_invalid\')\n    for path, response in responses.items():\n        _require(isinstance(path, str) and (path == \'/repos/\' + REPOSITORY\n                 or path.startswith(\'/repos/\' + REPOSITORY + \'/\'))\n                 and not any(c in path for c in (\'\\r\', \'\\n\', \'#\', \'\\\\\'))\n                 and isinstance(response, (dict, list)), \'bundle_response_invalid\')\n\n\ndef verify(raw, *, application_sha, public_key, public_key_sha256, now=None):\n    _require(isinstance(raw, bytes) and len(raw) <= MAX_BYTES, \'bundle_size_invalid\')\n    key = public_key if isinstance(public_key, bytes) else Path(public_key).read_bytes()\n    _require(hashlib.sha256(key).hexdigest() == public_key_sha256, \'bundle_key_pin_invalid\')\n    try:\n        envelope = json.loads(raw, object_pairs_hook=_unique)\n        _require(isinstance(envelope, dict) and set(envelope) == {\'payload\', \'signature\'},\n                 \'bundle_envelope_invalid\')\n        signature = base64.b64decode(envelope[\'signature\'], validate=True)\n    except (ValueError, TypeError, KeyError):\n        raise BundleRefused(\'bundle_envelope_invalid\') from None\n    _require(len(signature) == 64, \'bundle_signature_invalid\')\n    # Verify against the exact bytes whose digest was pinned, avoiding a key-path re-read.\n    with tempfile.TemporaryDirectory(prefix=\'wpcg-key-\') as directory:\n        pinned = Path(directory) / \'public.pem\'\n        pinned.write_bytes(key)\n        _crypto([\'-verify\', \'-pubin\', \'-inkey\', str(pinned)], canonical(envelope[\'payload\']), signature)\n    _validate(envelope[\'payload\'], application_sha, int(time.time()) if now is None else now)\n    return envelope[\'payload\']\n\n\ndef response(document, path):\n    _require(path in document[\'responses\'], \'bundle_response_missing\')\n    # Return detached values: consumers cannot mutate the verified snapshot.\n    return json.loads(canonical(document[\'responses\'][path]))\n', "<pinned-offline-evidence>", "exec"), _OFFLINE_BUNDLE_NAMESPACE)
_OFFLINE_PUBLIC_KEY = b'-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEA1bij35l+4SXnLnn/7Gd5BnOKiv1nf0VCiK0Pfy2vc4k=\n-----END PUBLIC KEY-----\n'
_OFFLINE_PUBLIC_KEY_SHA256 = '343ca9447b7dfee9d11eb6e709ba027492a16ff98149e48e47b606794580a70c'
_OFFLINE_APPLICATION_SHA = None
_OFFLINE_VERIFIED = None

def _offline_bind_subject(application_sha):
    global _OFFLINE_APPLICATION_SHA
    _require(_OFFLINE_APPLICATION_SHA in (None, application_sha), "offline_subject_changed")
    _OFFLINE_APPLICATION_SHA = application_sha

def _offline_github_json(path):
    global _OFFLINE_VERIFIED
    _require(_OFFLINE_APPLICATION_SHA is not None, "offline_subject_missing")
    raw = _read_regular_nofollow(
        Path("/etc/wpcaregrid-deploy/release-evidence.json"), max_bytes=16_000_000,
        expected_uid=0, expected_mode=0o600)
    try:
        digest = hashlib.sha256(raw).hexdigest()
        if _OFFLINE_VERIFIED is None or _OFFLINE_VERIFIED[0] != digest:
            document = _OFFLINE_BUNDLE_NAMESPACE["verify"](
                raw, application_sha=_OFFLINE_APPLICATION_SHA, public_key=_OFFLINE_PUBLIC_KEY,
                public_key_sha256=_OFFLINE_PUBLIC_KEY_SHA256)
            _OFFLINE_VERIFIED = (digest, document)
        else:
            document = _OFFLINE_VERIFIED[1]
            _OFFLINE_BUNDLE_NAMESPACE["_validate"](document, _OFFLINE_APPLICATION_SHA, int(time.time()))
        return _OFFLINE_BUNDLE_NAMESPACE["response"](document, path)
    except (ValueError, OSError, TypeError, KeyError):
        raise DeployRefused("offline_release_evidence_invalid") from None

def _github_json(path: str, *, timeout: float = 6.0, max_bytes: int = 4_000_000):
    value = _offline_github_json(path)
    _require(len(json.dumps(value).encode()) <= max_bytes, "github_evidence_too_large")
    return value


def _github_list(path: str, *, maximum_pages: int = 20) -> list[object]:
    """Read a complete bounded GitHub list; truncation is never accepted as evidence."""
    result = []
    for page in range(1, maximum_pages + 1):
        separator = "&" if "?" in path else "?"
        value = _github_json(f"{path}{separator}per_page=100&page={page}")
        _require(isinstance(value, list) and len(value) <= 100, "github_evidence_invalid")
        result.extend(value)
        if len(value) < 100:
            return result
    raise DeployRefused("github_evidence_incomplete")


def _github_release_review_ledger() -> list[object]:
    """Read the complete release ledger (issue comments) or refuse.

    The comment count is read before and after the paged read and must equal
    the number of comments received, so a comment posted (or removed) while
    reading cannot silently hide a newer non-PASS record.
    """
    issue_path = f"/repos/{GITHUB_REPOSITORY}/issues/{RELEASE_REVIEW_LEDGER_ISSUE}"

    def comment_count() -> int:
        issue = _github_json(issue_path)
        count = issue.get("comments") if isinstance(issue, dict) else None
        _require(type(count) is int and 0 <= count <= RELEASE_REVIEW_LEDGER_MAX_COMMENTS,
                 "release_review_ledger_unavailable")
        return count

    expected = comment_count()
    comments: list[object] = []
    pages = RELEASE_REVIEW_LEDGER_MAX_COMMENTS // RELEASE_REVIEW_LEDGER_PAGE_SIZE + 1
    for page in range(1, pages + 1):
        batch = _github_json(
            f"{issue_path}/comments?per_page={RELEASE_REVIEW_LEDGER_PAGE_SIZE}&page={page}",
            max_bytes=RELEASE_REVIEW_LEDGER_MAX_PAGE_BYTES)
        _require(isinstance(batch, list) and len(batch) <= RELEASE_REVIEW_LEDGER_PAGE_SIZE,
                 "release_review_ledger_invalid")
        comments.extend(batch)
        _require(len(comments) <= expected, "release_review_ledger_changed")
        if len(batch) < RELEASE_REVIEW_LEDGER_PAGE_SIZE:
            break
    else:
        raise DeployRefused("release_review_ledger_incomplete")
    _require(len(comments) == expected and comment_count() == expected,
             "release_review_ledger_changed")
    return comments


def _verify_agent_release_reviews_v3(comments: list[object], *, pr_number: int,
                                     head_sha: str, repository_owner: str) -> Mapping[str, object]:
    """Admit a release only on V3 agent QA/AppSec PASS records for this exact PR head."""
    try:
        records = verify_agent_release_reviews(
            comments, pr_number=pr_number, head_sha=head_sha,
            repository_owner=repository_owner)
    except ReviewRefused as error:
        code = str(error)
        raise DeployRefused(code if code in RELEASE_REVIEW_REFUSAL_CODES
                            else "review_evidence_invalid") from None
    except Exception:
        raise DeployRefused("review_evidence_invalid") from None
    # Defence in depth: never trust the policy result shape blindly.
    _require(isinstance(records, dict) and set(records) == {"integration_qa", "appsec"}
             and all(isinstance(record, dict) and record.get("decision") == "PASS"
                     and record.get("pr") == pr_number and record.get("head_sha") == head_sha
                     and record.get("reviewer_kind") == "ai_agent"
                     and isinstance(record.get("agent"), str) and record["agent"]
                     for record in records.values())
             and records["integration_qa"]["agent"] != records["appsec"]["agent"],
             "review_evidence_invalid")
    return records


def _artifact_owner_comment(comment: object, owner: str) -> bool:
    if not isinstance(comment, Mapping):
        return False
    user = comment.get("user")
    return (isinstance(user, Mapping) and user.get("login") == owner
            and comment.get("author_association") == "OWNER"
            and isinstance(comment.get("created_at"), str)
            and type(comment.get("id")) is int and comment["id"] > 0)


def _artifact_body_fields(body: object) -> dict[str, str] | None:
    if not isinstance(body, str):
        return None
    lines = body.splitlines()
    if not lines or lines[0] != REVIEW_ARTIFACT_PREFIX or len(lines) != 8:
        return None
    fields: dict[str, str] = {}
    for line in lines[1:]:
        if "=" not in line:
            return None
        key, value = line.split("=", 1)
        if key in fields:
            return None
        fields[key] = value
    if set(fields) != {"role", "pr", "head_sha", "base_sha", "agent",
                       "report_sha256", "report_base64"}:
        return None
    return fields


def render_exact_artifact_invalidation(target_comment_id: int) -> str:
    """Render only one of the two Owner-authorized exact artifact invalidations."""
    allowed = EXACT_OWNER_ARTIFACT_INVALIDATION_ALLOWLIST.get(target_comment_id)
    _require(allowed is not None, "artifact_correction_target_invalid")
    body = (f"{ARTIFACT_CORRECTION_PREFIX}\n"
            f"target_comment_id={target_comment_id}\n"
            f"target_body_sha256={allowed['body_sha256']}\n"
            f"target_pr={allowed['pr']}\n"
            f"target_head_sha={allowed['head_sha']}\n"
            f"target_base_sha={allowed['base_sha']}\n"
            f"target_role={allowed['role']}\n"
            "disposition=INVALIDATED\n"
            "reason_code=owner_authorized_exact_artifact_invalidation\n")
    _require(ARTIFACT_CORRECTION_RE.fullmatch(body) is not None,
             "artifact_correction_invalid")
    return body


def _authorized_artifact_corrections(comments: list[object], *, owner: str
                                     ) -> dict[int, dict[str, object]]:
    by_id: dict[int, object] = {}
    for comment in comments:
        if not isinstance(comment, Mapping) or type(comment.get("id")) is not int:
            continue
        comment_id = comment["id"]
        _require(comment_id not in by_id, "artifact_correction_ambiguous")
        by_id[comment_id] = comment

    corrections: dict[int, dict[str, object]] = {}
    for comment in comments:
        if not isinstance(comment, Mapping):
            continue
        body = comment.get("body")
        if not isinstance(body, str) or not body.startswith(ARTIFACT_CORRECTION_PREFIX):
            continue
        _require(_artifact_owner_comment(comment, owner), "artifact_correction_invalid")
        match = ARTIFACT_CORRECTION_RE.fullmatch(body)
        _require(match is not None, "artifact_correction_invalid")
        raw_id, digest, raw_pr, head_sha, base_sha, role, reason_code = match.groups()
        target_id, target_pr = int(raw_id), int(raw_pr)
        target = by_id.get(target_id)
        allowed = LEGACY_ARTIFACT_ALLOWLIST.get(target_id)
        exact_allowed = EXACT_OWNER_ARTIFACT_INVALIDATION_ALLOWLIST.get(target_id)
        target_allowlist = allowed or exact_allowed
        _require(target_allowlist is not None and isinstance(target, Mapping)
                 and _artifact_owner_comment(target, owner)
                 and isinstance(target.get("body"), str),
                 "artifact_correction_target_invalid")
        target_digest = hashlib.sha256(target["body"].encode("utf-8")).hexdigest()
        _require(target_digest == target_allowlist["body_sha256"] == digest,
                 "artifact_correction_target_invalid")
        _require(comment["id"] > target_id
                 and comment["created_at"] > target["created_at"],
                 "artifact_correction_not_append_only")
        if exact_allowed is not None:
            _require(reason_code == "owner_authorized_exact_artifact_invalidation"
                     and (target_pr, head_sha, base_sha, role)
                     == (exact_allowed["pr"], exact_allowed["head_sha"],
                         exact_allowed["base_sha"], exact_allowed["role"]),
                     "artifact_correction_subject_mismatch")
        else:
            _require(reason_code == "legacy_artifact_schema_invalid",
                     "artifact_correction_subject_mismatch")
            fields = _artifact_body_fields(target["body"])
            _require(fields is not None and AGENT_RE.fullmatch(fields["agent"]) is None
                     and (int(fields["pr"]), fields["head_sha"], fields["base_sha"],
                          fields["role"], fields["agent"], fields["report_sha256"])
                     == (allowed["pr"], allowed["head_sha"], allowed["base_sha"],
                         allowed["role"], allowed["agent"], allowed["report_sha256"])
                     and (target_pr, head_sha, base_sha, role)
                     == (allowed["pr"], allowed["head_sha"], allowed["base_sha"],
                         allowed["role"]),
                     "artifact_correction_subject_mismatch")
            try:
                report_bytes = base64.b64decode(fields["report_base64"], validate=True)
            except (ValueError, base64.binascii.Error):
                _require(allowed["report_encoding"] == "invalid_base64",
                         "artifact_correction_report_invalid")
            else:
                _require(allowed["report_encoding"] == "valid"
                         and hashlib.sha256(report_bytes).hexdigest() == allowed["report_sha256"],
                         "artifact_correction_report_invalid")
        _require(target_id not in corrections, "artifact_correction_ambiguous")
        corrections[target_id] = {
            "id": comment["id"], "created_at": comment["created_at"],
            "body_sha256": digest, "pr": target_pr, "head_sha": head_sha,
            "base_sha": base_sha, "role": role,
        }
    return corrections


def _verify_review_report_artifacts(comments: list[object], *, records: Mapping[str, object],
                                    pr_number: int, head_sha: str, base_sha: str,
                                    repository_owner: str) -> None:
    """Bind Owner-posted report bytes to each accepted V3 record digest."""
    corrections = _authorized_artifact_corrections(comments, owner=repository_owner)
    latest: dict[str, dict[str, object]] = {}
    for comment in comments:
        if not isinstance(comment, dict):
            continue
        body = comment.get("body")
        if not isinstance(body, str) or not body.startswith(REVIEW_ARTIFACT_PREFIX):
            continue
        user = comment.get("user")
        if not (isinstance(user, dict) and user.get("login") == repository_owner
                and comment.get("author_association") == "OWNER"):
            continue
        match = REVIEW_ARTIFACT_RE.fullmatch(body)
        if match is None:
            if comment.get("id") in corrections:
                continue
            raise DeployRefused("review_artifact_invalid")
        role, raw_pr, report_head, report_base, agent, digest, encoded = match.groups()
        if int(raw_pr) != pr_number or report_head != head_sha or report_base != base_sha:
            continue
        try:
            report_bytes = base64.b64decode(encoded, validate=True)
        except (ValueError, base64.binascii.Error):
            raise DeployRefused("review_artifact_invalid") from None
        _require(0 < len(report_bytes) <= MAX_REVIEW_REPORT_BYTES,
                 "review_artifact_size_invalid")
        _require(hashlib.sha256(report_bytes).hexdigest() == digest,
                 "review_artifact_hash_mismatch")
        try:
            report_text = report_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raise DeployRefused("review_artifact_encoding_invalid") from None
        _require("\x00" not in report_text, "review_artifact_encoding_invalid")
        created_at, comment_id = comment.get("created_at"), comment.get("id")
        _require(isinstance(created_at, str) and type(comment_id) is int and comment_id > 0,
                 "review_artifact_invalid")
        old = latest.get(role)
        if old is None or (created_at, comment_id) > (old["created_at"], old["id"]):
            latest[role] = {"agent": agent, "report_sha256": digest,
                            "created_at": created_at, "id": comment_id}
    _require(set(latest) == {"integration_qa", "appsec"}, "review_artifact_missing")
    for role, record in records.items():
        artifact = latest.get(role)
        _require(isinstance(record, dict) and isinstance(artifact, dict)
                 and artifact.get("agent") == record.get("agent")
                 and artifact.get("report_sha256") == record.get("evidence_sha256"),
                 "review_artifact_record_mismatch")


def _local_git_tree(profile: StagingProfile, application_sha: str) -> Mapping[str, str]:
    repo = profile.test_git_repo
    _require(profile.test_only and repo is not None, "local_source_verifier_unavailable")
    try:
        current = subprocess.run(["git", "-C", str(repo), "rev-parse", f"refs/heads/{PRIMARY_BRANCH}"],
                                 check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 timeout=5, text=True).stdout.strip()
        _require(current == application_sha, "primary_sha_is_not_latest")
        raw = subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", "-z", "--full-tree", application_sha],
                             check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             timeout=5).stdout
    except DeployRefused:
        raise
    except (subprocess.SubprocessError, OSError):
        raise DeployRefused("source_tree_unavailable") from None
    result: dict[str, str] = {}
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        try:
            metadata, name_bytes = entry.split(b"\t", 1)
            mode, kind, blob_sha = metadata.decode("ascii").split(" ")
            name = name_bytes.decode("utf-8")
        except (ValueError, UnicodeError):
            raise DeployRefused("source_tree_invalid") from None
        _require(kind == "blob" and mode in {"100644", "100755"}, "source_tree_special_file_rejected")
        if name == ".env" or name.startswith(("storage/", "vendor/")):
            continue
        if _git_archive_excludes(name):
            continue
        _require(not name.startswith("database/migrations/") or mode == "100644",
                 "bootstrap_migration_mode_invalid")
        result[name] = blob_sha
    return result


def _github_primary_tree(profile: StagingProfile, application_sha: str) -> Mapping[str, str]:
    if not profile.test_only:
        _offline_bind_subject(application_sha)
    branch = quote(PRIMARY_BRANCH, safe="")
    ref = _github_json(f"/repos/{GITHUB_REPOSITORY}/branches/{branch}")
    commit = ref.get("commit")
    _require(isinstance(commit, dict) and commit.get("sha") == application_sha,
             "primary_sha_is_not_latest")
    commit_data = _github_json(f"/repos/{GITHUB_REPOSITORY}/git/commits/{application_sha}")
    tree_data = commit_data.get("tree")
    tree_sha = tree_data.get("sha") if isinstance(tree_data, dict) else None
    _require(isinstance(tree_sha, str) and re.fullmatch(r"[0-9a-f]{40}", tree_sha) is not None,
             "source_tree_invalid")
    query = urlencode({"recursive": "1"})
    tree = _github_json(f"/repos/{GITHUB_REPOSITORY}/git/trees/{tree_sha}?{query}")
    entries = tree.get("tree")
    _require(tree.get("truncated") is False and isinstance(entries, list), "source_tree_incomplete")
    result = {}
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("type") != "blob":
            continue
        name, mode, blob_sha = entry.get("path"), entry.get("mode"), entry.get("sha")
        _require(isinstance(name, str) and isinstance(blob_sha, str)
                 and mode in {"100644", "100755"}, "source_tree_special_file_rejected")
        if name == ".env" or name.startswith(("storage/", "vendor/")):
            continue
        if _git_archive_excludes(name):
            continue
        _require(not name.startswith("database/migrations/") or mode == "100644",
                 "bootstrap_migration_mode_invalid")
        result[name] = blob_sha
    return result


def _github_full_name(value):
    """Return a GitHub repository full_name from a nested repository object."""
    return value.get("full_name") if isinstance(value, dict) and isinstance(value.get("full_name"), str) else None


def _github_pr_record(pr, *, application_sha=None):
    """Validate one PR relation object from the commit->pulls or PR endpoint.

    Every field used for association is read from GitHub, never from the
    caller. Any missing or malformed immutable identity is refused.
    """
    _require(isinstance(pr, dict) and type(pr.get("number")) is int and pr["number"] > 0,
             "merged_pr_evidence_invalid")
    base = pr.get("base")
    head = pr.get("head")
    _require(isinstance(base, dict) and base.get("ref") == PRIMARY_BRANCH
             and _github_full_name(base.get("repo")) == GITHUB_REPOSITORY,
             "merged_pr_base_invalid")
    _require(isinstance(head, dict) and isinstance(head.get("sha"), str)
             and re.fullmatch(r"[0-9a-f]{40}", head["sha"]) is not None
             and isinstance(head.get("ref"), str) and head["ref"]
             and _github_full_name(head.get("repo")) == GITHUB_REPOSITORY,
             "merged_pr_evidence_invalid")
    if application_sha is not None:
        _require(pr.get("merged_at") is None or isinstance(pr.get("merged_at"), str),
                 "merged_pr_evidence_invalid")
    base_sha = base.get("sha")
    _require(isinstance(base_sha, str) and re.fullmatch(r"[0-9a-f]{40}", base_sha) is not None,
             "merged_pr_base_invalid")
    return {"number": pr["number"], "head_sha": head["sha"], "head_ref": head["ref"],
            "base_sha": base_sha}


def _verify_ci_check_suite(run_id, *, commit_sha, event, branch, pr_number=None):
    """Bind a run to the immutable check suite for the same commit and branch."""
    detail = _github_json(f"/repos/{GITHUB_REPOSITORY}/actions/runs/{run_id}")
    _require(isinstance(detail, dict) and detail.get("id") == run_id
             and detail.get("head_sha") == commit_sha
             and detail.get("event") == event
             and detail.get("head_branch") == branch
             and detail.get("path") == ".github/workflows/ci.yml"
             and _github_full_name(detail.get("repository")) == GITHUB_REPOSITORY
             and _github_full_name(detail.get("head_repository")) == GITHUB_REPOSITORY
             and detail.get("status") == "completed"
             and detail.get("conclusion") == "success",
             "ci_suite_binding_invalid")
    suite_id = detail.get("check_suite_id")
    _require(type(suite_id) is int and suite_id > 0, "ci_suite_binding_invalid")
    suite = _github_json(f"/repos/{GITHUB_REPOSITORY}/check-suites/{suite_id}")
    _require(isinstance(suite, dict) and suite.get("head_sha") == commit_sha
             and suite.get("head_branch") == branch
             and _github_full_name(suite.get("repository")) == GITHUB_REPOSITORY
             and suite.get("status") == "completed"
             and suite.get("conclusion") == "success",
             "ci_suite_binding_invalid")
    app = suite.get("app")
    _require(isinstance(app, dict) and app.get("slug") == "github-actions",
             "ci_suite_binding_invalid")
    suite_prs = suite.get("pull_requests")
    _require(isinstance(suite_prs, list), "ci_suite_binding_invalid")
    if pr_number is not None and suite_prs:
        _require(any(isinstance(item, dict) and item.get("number") == pr_number
                     and isinstance(item.get("base"), dict)
                     and item["base"].get("ref") == PRIMARY_BRANCH
                     and _github_full_name(item["base"].get("repo")) == GITHUB_REPOSITORY
                     for item in suite_prs), "ci_suite_pr_binding_invalid")


def _verify_ci_run(commit_sha, *, event, branch, pr_number=None, pr_head_sha=None):
    """Require exact immutable CI evidence for one commit event.

    The stable branch/SHA/repository/check-suite binding is authoritative. The
    run's ``pull_requests`` list is used when GitHub supplies it, but an empty
    list is accepted only for a pull_request run whose head SHA, head branch,
    repository and check suite all equal the independently fetched merged PR
    head. The caller never supplies a PR number, SHA or branch.
    """
    query_values = {"head_sha": commit_sha, "event": event, "branch": branch, "per_page": 100}
    runs_response = _github_json(
        f"/repos/{GITHUB_REPOSITORY}/actions/runs?{urlencode(query_values)}")
    runs = runs_response.get("workflow_runs") if isinstance(runs_response, dict) else None
    total = runs_response.get("total_count") if isinstance(runs_response, dict) else None
    _require(isinstance(runs, list) and type(total) is int and total <= len(runs),
             "ci_evidence_incomplete")
    matches = []
    for item in runs:
        if not isinstance(item, dict) or item.get("head_sha") != commit_sha \
                or item.get("event") != event or item.get("path") != ".github/workflows/ci.yml" \
                or item.get("head_branch") != branch \
                or _github_full_name(item.get("repository")) != GITHUB_REPOSITORY \
                or _github_full_name(item.get("head_repository")) != GITHUB_REPOSITORY:
            continue
        prs = item.get("pull_requests")
        _require(isinstance(prs, list), "ci_evidence_invalid")
        if event == "pull_request" and pr_number is not None:
            _require(pr_head_sha == commit_sha, "ci_evidence_pr_head_mismatch")
            if prs:
                _require(len(prs) == 1, "ci_evidence_pr_binding_invalid")
                candidate = prs[0]
                _require(isinstance(candidate, dict)
                         and candidate.get("number") == pr_number
                         and isinstance(candidate.get("base"), dict)
                         and candidate["base"].get("ref") == PRIMARY_BRANCH
                         and _github_full_name(candidate["base"].get("repo")) == GITHUB_REPOSITORY
                         and isinstance(candidate.get("head"), dict)
                         and candidate["head"].get("sha") == pr_head_sha
                         and _github_full_name(candidate["head"].get("repo")) == GITHUB_REPOSITORY,
                         "ci_evidence_pr_binding_invalid")
            else:
                # GitHub can omit pull_requests[] for a PR-head run. Accept only
                # when the run's immutable head SHA, head branch and repository
                # already equal the independently fetched merged PR head.
                _require(pr_head_sha is not None, "ci_evidence_pr_binding_invalid")
        matches.append(item)
    _require(bool(matches), "ci_evidence_missing")
    latest = max(matches, key=lambda item: (str(item.get("created_at", "")),
                                            int(item.get("run_attempt") or 0),
                                            int(item.get("id") or 0)))
    _require(latest.get("status") == "completed" and latest.get("conclusion") == "success",
             "ci_evidence_failed")
    run_id = latest.get("id")
    _require(type(run_id) is int and run_id > 0, "ci_evidence_invalid")
    _verify_ci_check_suite(run_id, commit_sha=commit_sha, event=event, branch=branch,
                           pr_number=pr_number if event == "pull_request" else None)
    jobs_response = _github_json(
        f"/repos/{GITHUB_REPOSITORY}/actions/runs/{run_id}/jobs?per_page=100")
    jobs = jobs_response.get("jobs") if isinstance(jobs_response, dict) else None
    total_jobs = jobs_response.get("total_count") if isinstance(jobs_response, dict) else None
    _require(isinstance(jobs, list) and type(total_jobs) is int and total_jobs <= len(jobs),
             "ci_jobs_incomplete")
    grouped = {}
    for job in jobs:
        if isinstance(job, dict) and isinstance(job.get("name"), str):
            grouped.setdefault(job["name"], []).append(job)
    for name in REQUIRED_CI_JOBS:
        instances = grouped.get(name, [])
        _require(len(instances) == 1 and instances[0].get("status") == "completed"
                 and instances[0].get("conclusion") == "success", "required_ci_check_failed")


def _verify_primary_ci_and_reviews(profile: StagingProfile, application_sha: str) -> None:
    if not profile.test_only:
        _offline_bind_subject(application_sha)
    if profile.test_only:
        return
    pulls = _github_json(f"/repos/{GITHUB_REPOSITORY}/commits/{application_sha}/pulls?per_page=100")
    _require(isinstance(pulls, list), "merged_pr_evidence_invalid")
    merged = []
    for pr in pulls:
        if not isinstance(pr, dict) or pr.get("merge_commit_sha") != application_sha:
            continue
        record = _github_pr_record(pr, application_sha=application_sha)
        _require(isinstance(pr.get("merged_at"), str), "merged_pr_evidence_invalid")
        merged.append((record, pr))
    _require(len(merged) == 1, "merged_pr_evidence_missing_or_ambiguous")
    record, _ = merged[0]
    pr_number = record["number"]
    pr_head_sha = record["head_sha"]
    pr_head_ref = record["head_ref"]
    pr_base_sha = record["base_sha"]
    pr_detail = _github_json(f"/repos/{GITHUB_REPOSITORY}/pulls/{pr_number}")
    _require(isinstance(pr_detail, dict) and pr_detail.get("number") == pr_number
             and pr_detail.get("merged") is True
             and pr_detail.get("state") == "closed"
             and isinstance(pr_detail.get("merged_at"), str)
             and pr_detail.get("merge_commit_sha") == application_sha,
             "merged_pr_evidence_invalid")
    detail_record = _github_pr_record(pr_detail, application_sha=application_sha)
    _require(detail_record == record, "merged_pr_evidence_invalid")
    merge_commit = _github_json(f"/repos/{GITHUB_REPOSITORY}/commits/{application_sha}")
    parents = merge_commit.get("parents") if isinstance(merge_commit, dict) else None
    _require(isinstance(parents, list) and len(parents) == 2
             and isinstance(parents[0], dict) and isinstance(parents[1], dict),
             "merged_pr_base_invalid")
    base_sha = parents[0].get("sha")
    _require(isinstance(base_sha, str) and re.fullmatch(r"[0-9a-f]{40}", base_sha) is not None
             and base_sha == pr_base_sha and parents[1].get("sha") == pr_head_sha,
             "merged_pr_base_invalid")
    _verify_ci_run(pr_head_sha, event="pull_request", branch=pr_head_ref,
                   pr_number=pr_number, pr_head_sha=pr_head_sha)
    _verify_ci_run(application_sha, event="push", branch=PRIMARY_BRANCH)
    repository = _github_json(f"/repos/{GITHUB_REPOSITORY}")
    repository_owner_obj = repository.get("owner") if isinstance(repository, dict) else None
    repository_owner = repository_owner_obj.get("login") if isinstance(repository_owner_obj, dict) else None
    _require(isinstance(repository_owner, str) and repository_owner,
             "release_review_authority_unavailable")
    comments = _github_release_review_ledger()
    records = _verify_agent_release_reviews_v3(
        comments, pr_number=pr_number, head_sha=pr_head_sha,
        repository_owner=repository_owner)
    _verify_review_report_artifacts(comments, records=records, pr_number=pr_number,
                                    head_sha=pr_head_sha, base_sha=base_sha,
                                    repository_owner=repository_owner)


def authorize_release(profile: StagingProfile, *, invoking_uid: int,
                      application_sha: str) -> Mapping[str, object]:
    """Authorize one exact merged primary SHA before any frontend build script runs."""
    try:
        _safe_profile(profile)
        _require(invoking_uid == profile.allowed_uid, "caller_identity_invalid")
        _require(_sha(application_sha, APPLICATION_SHA_RE), "release_identity_invalid")
        (_local_git_tree(profile, application_sha) if profile.test_only
         else _github_primary_tree(profile, application_sha))
        _verify_primary_ci_and_reviews(profile, application_sha)
        return {"result": "PASS", "reason": "exact_primary_release_authorized",
                "application_sha": application_sha, "profile": profile.name,
                "helper_version": HELPER_VERSION, "helper_contract": HELPER_CONTRACT,
                "helper_artifact_sha256": profile.helper_artifact_sha256}
    except DeployRefused as error:
        return {"result": "HOLD", "reason": str(error), "application_sha": application_sha,
                "profile": profile.name, "helper_version": HELPER_VERSION,
                "helper_contract": HELPER_CONTRACT,
                "helper_artifact_sha256": profile.helper_artifact_sha256}
    except Exception:
        return {"result": "FAIL", "reason": "release_authorization_failed",
                "application_sha": application_sha, "profile": profile.name,
                "helper_version": HELPER_VERSION, "helper_contract": HELPER_CONTRACT,
                "helper_artifact_sha256": profile.helper_artifact_sha256}


def _verify_artifact_matches_primary(profile: StagingProfile, app_sha: str, extracted: Path,
                                     candidate_files: Mapping[str, str],
                                     manifest: Mapping[str, object]) -> None:
    tree = (_local_git_tree(profile, app_sha) if profile.test_only
            else _github_primary_tree(profile, app_sha))
    source_files = dict(candidate_files)
    _require(set(tree) == set(source_files), "artifact_source_file_set_mismatch")
    for name, expected_blob_sha in tree.items():
        raw = _read_regular_nofollow(extracted / name, max_bytes=MAX_UNPACKED_BYTES,
                                     expected_uid=profile.expected_owner_uid, expected_mode=0o644)
        actual_blob_sha = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
        _require(actual_blob_sha == expected_blob_sha, "artifact_source_content_mismatch")
    _verify_frontend_build(manifest.get("frontend_build"), extracted, candidate_files)
    _verify_primary_ci_and_reviews(profile, app_sha)


def _phase_a_paths_only(previous: Mapping[str, str], candidate: Mapping[str, str]) -> bool:
    for name in set(previous) | set(candidate):
        if previous.get(name) == candidate.get(name):
            continue
        if name not in PHASE_A_PATHS and not any(name.startswith(prefix) for prefix in PHASE_A_PATH_PREFIXES):
            return False
    return True


def _atomic_symlink(target: Path, link_path: Path, *, expected_owner_uid: int) -> None:
    parent_info = _lstat(link_path.parent, "application_parent_unavailable")
    _require(stat.S_ISDIR(parent_info.st_mode) and parent_info.st_uid == expected_owner_uid
             and stat.S_IMODE(parent_info.st_mode) & 0o022 == 0, "application_parent_metadata_invalid")
    temporary = link_path.parent / f".{link_path.name}.next-{os.getpid()}-{time.monotonic_ns()}"
    try:
        os.symlink(str(target), temporary)
        if link_path.exists() or link_path.is_symlink():
            existing = _lstat(link_path, "active_release_unavailable")
            _require(stat.S_ISLNK(existing.st_mode) and existing.st_uid == expected_owner_uid,
                     "active_release_metadata_invalid")
        os.replace(temporary, link_path)
        dir_fd = os.open(link_path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except DeployRefused:
        raise
    except OSError:
        raise DeployRefused("active_release_switch_failed") from None
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def _write_receipt(profile: StagingProfile, receipt: Mapping[str, object]) -> tuple[str, str]:
    _verify_directory_chain(profile.receipts_dir, owner_uid=profile.expected_owner_uid, exact_mode=0o700)
    raw = json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n"
    app_sha = receipt.get("application_sha")
    artifact_sha = receipt.get("artifact_sha256")
    result = receipt.get("result")
    completed_at = receipt.get("completed_at")
    _require(isinstance(completed_at, str) and len(completed_at) <= 64,
             "receipt_timestamp_invalid")
    safe_id = hashlib.sha256(f"{app_sha}:{artifact_sha}:{result}".encode()).hexdigest()[:20]
    observation_id = hashlib.sha256(completed_at.encode("utf-8")).hexdigest()[:12]
    path = profile.receipts_dir / f"deploy-{safe_id}-{observation_id}.json"
    temp = profile.receipts_dir / f".receipt-{os.getpid()}-{time.monotonic_ns()}"
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=True) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temp, path, follow_symlinks=False)
        dir_fd = os.open(profile.receipts_dir, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except FileExistsError:
        raise DeployRefused("receipt_already_exists") from None
    except OSError:
        raise DeployRefused("receipt_write_failed") from None
    finally:
        try:
            temp.unlink()
        except FileNotFoundError:
            pass
    return str(path), hashlib.sha256(raw).hexdigest()


def _receipt_helper_identity(receipt, raw):
    if receipt.get("helper_version") == HELPER_VERSION:
        return True
    # One immutable, already sealed production launch receipt. No arbitrary
    # predecessor receipt or caller-provided digest can enter the new runtime.
    digest = hashlib.sha256(raw).hexdigest()
    return ((receipt.get("helper_version") == "2.1.33"
             and receipt.get("application_sha") == _RESUME_2130_APP
             and receipt.get("artifact_sha256") == _RESUME_2130_ARTIFACT
             and digest == "dc15cfe7071e6abfa1382f6e26054b412a2119dfc21f8bb6ec158a63085d0393")
            or (receipt.get("helper_version") == "2.1.35"
                and receipt.get("application_sha") == _PRED_2135_APP
                and receipt.get("artifact_sha256") == _PRED_2135_ARTIFACT
                and digest == _PRED_2135_RECEIPT)
            or (receipt.get("helper_version") == "2.1.38"
                and receipt.get("application_sha") == _PRED_2138_APP
                and receipt.get("artifact_sha256") == _PRED_2138_ARTIFACT
                and digest == _PRED_2138_RECEIPT)
            or (receipt.get("helper_version") == "2.1.39"
                and receipt.get("application_sha") == _PRED_2139_APP
                and receipt.get("artifact_sha256") == _PRED_2139_ARTIFACT
                and digest == _PRED_2139_RECEIPT)
            or (receipt.get("helper_version") == "2.1.40"
                and receipt.get("application_sha") == _PRED_2140_APP
                and receipt.get("artifact_sha256") == _PRED_2140_ARTIFACT
                and digest == _PRED_2140_RECEIPT)
            or (_sha(_PRED_2141_ARTIFACT, SHA256_RE)
                and receipt.get("helper_version") == "2.1.41"
                and receipt.get("application_sha") == _PRED_2141_APP
                and receipt.get("artifact_sha256") == _PRED_2141_ARTIFACT
                and digest == _PRED_2141_RECEIPT)
            or (receipt.get("helper_version") == "2.1.42"
                and receipt.get("application_sha") == _PRED_2142_APP
                and receipt.get("artifact_sha256") == _PRED_2142_ARTIFACT
                and digest == _PRED_2142_RECEIPT)
            or (receipt.get("helper_version") == "2.1.43"
                and receipt.get("application_sha") == _PRED_2143_APP
                and receipt.get("artifact_sha256") == _PRED_2143_ARTIFACT
                and digest == _PRED_2143_RECEIPT))


def _receipt_database_identity_matches(current, final_migration, identity, migrations, *, state):
    # Before sealing, the restored/migrated data must still equal rehearsal.
    # COMPLETE is historical proof, not a prohibition on subsequent normal DML
    # (including public HTTP sessions/cache). UUID, schema and migration ledger
    # remain invariant; fresh deployments measure their own current baseline.
    return (state in {"COMPLETE", "ACCEPTANCE_VERIFIED"}
            and current.get("mysql_uuid_sha256") == identity.mysql_uuid_sha256
            and current.get("schema_sha256") == final_migration.get("schema_sha256")
            and current.get("ledger_sha256") == final_migration.get("ledger_sha256")
            and (state == "COMPLETE"
                 or current.get("data_sha256") == final_migration.get("data_sha256"))
            and all(name in current.get("migrations", ()) for name in migrations))


def _successful_receipt(profile: StagingProfile, application_sha: str,
                        artifact_sha256: str) -> tuple[Mapping[str, object], str] | None:
    identity = hashlib.sha256(
        f"{application_sha}:{artifact_sha256}:PASS".encode("utf-8")
    ).hexdigest()[:20]
    prefix = f"deploy-{identity}-"
    matches = sorted(profile.receipts_dir.glob(prefix + "*.json"))
    _require(len(matches) <= 32, "release_receipt_count_exceeded")
    for path in matches:
        raw = _read_regular_nofollow(path, max_bytes=16_384,
                                     expected_uid=profile.expected_owner_uid, expected_mode=0o600)
        receipt = _strict_json(raw)
        _require(receipt.get("profile") == profile.name
                 and receipt.get("application_sha") == application_sha
                 and receipt.get("artifact_sha256") == artifact_sha256
                 and receipt.get("result") == "PASS"
                 and _receipt_helper_identity(receipt, raw)
                 and receipt.get("helper_contract") == HELPER_CONTRACT,
                 "release_receipt_identity_invalid")
        return receipt, hashlib.sha256(raw).hexdigest()
    return None


def _successful_receipt_exists(profile: StagingProfile, application_sha: str,
                               artifact_sha256: str) -> bool:
    return _successful_receipt(profile, application_sha, artifact_sha256) is not None


def _reconcile_database_success_receipt(profile: StagingProfile, *, receipt: Mapping[str, object],
                                        receipt_sha256: str, application_sha: str,
                                        active_path: Path, active_manifest: Mapping[str, object], bootstrap_policy=None,
                                        accept_http: bool = True) -> None:
    """Finish only a receipt-backed transaction after independently rechecking its live DB state.

    ``accept_http=False`` is used only by the preflight retry offer, where a closed maintenance
    gate makes live HTTP acceptance impossible: every database identity, backup and fingerprint
    check still runs, the transaction is never advanced, and the fence check is left to ``deploy``.
    """
    migration_scope = active_manifest.get("database_scope") == "migrations"
    _require(receipt.get("database_changed") is migration_scope,
             "phase_b_release_receipt_scope_mismatch")
    if not migration_scope and active_manifest.get("database_rehearsal_required") is not True:
        return
    # Receipt-backed, already released; the deploy path re-checks a same-SHA release exactly first.
    observed_sha, observed_path, _observed_files = _current_release(profile, released=True)
    _require(observed_sha == application_sha and observed_path == active_path,
             "phase_b_receipt_active_release_mismatch")
    if not accept_http:
        _verify_runtime(profile, active_path)
    elif bootstrap_policy is None:
        _verify_runtime(profile, active_path)
        healthy, _statuses, _unauthenticated = _bounded_acceptance(profile)
        _require(healthy, "phase_b_receipt_acceptance_reverification_failed")
    else:
        _verify_runtime(profile, active_path, bootstrap_policy=bootstrap_policy)
        _bootstrap_http_acceptance(profile, active_path, bootstrap_policy)
    transaction_id = receipt.get("database_transaction_id")
    _require(isinstance(transaction_id, str) and re.fullmatch(r"[0-9a-f]{32}", transaction_id),
             "phase_b_release_receipt_transaction_invalid")
    migration_items = active_manifest.get("database_migrations")
    _require(isinstance(migration_items, list)
             and all(isinstance(item, Mapping) and isinstance(item.get("name"), str)
                     for item in migration_items), "phase_b_release_migration_manifest_invalid")
    migrations = tuple(item["name"] for item in migration_items)
    identity, _observed_journal = DatabaseReleaseTransaction.load_existing_by_transaction_id(
        profile.state_dir, transaction_id)
    _require(identity.application_sha == application_sha
             and identity.previous_sha == active_manifest.get("base_application_sha")
             and identity.artifact_sha256 == active_manifest.get("artifact_sha256")
             and identity.migrations == migrations
             and identity.backup_sha256 == receipt.get("database_backup_sha256")
             and receipt.get("restore_receipt_sha256")
             and receipt.get("migration_rehearsal_receipt_sha256")
             and receipt.get("migration_receipt_sha256")
             and receipt.get("active_sha_after_deploy") == application_sha
             and receipt.get("files_sha256") == active_manifest.get("files_sha256"),
             "phase_b_release_receipt_journal_mismatch")
    policy = _load_phase_b_policy(profile)
    _require(identity.mysql_uuid_sha256 == profile.mysql_server_uuid_sha256
             and identity.mysql_uuid_sha256 == policy.target_uuid_sha256,
             "phase_b_database_identity_mismatch")
    backup_path = policy.backup_directory / identity.backup_filename
    backup_sha, _backup_size = _verify_backup_sql(backup_path, expected_uid=0, expected_mode=0o600)
    _require(backup_sha == identity.backup_sha256, "phase_b_pinned_backup_identity_mismatch")
    transaction = DatabaseReleaseTransaction(profile.state_dir, identity)
    try:
        transaction.__enter__()
        state = transaction.state
        _require(state.get("state") in {"ACCEPTANCE_VERIFIED", "COMPLETE"}
                 and state.get("migration_cursor") == len(migrations),
                 "phase_b_receipt_transaction_not_accepted")
        evidence = state["evidence"]
        restore = evidence.get("RESTORE_REHEARSAL_VERIFIED", {})
        rehearsal = evidence.get("MIGRATION_REHEARSAL_VERIFIED", {})
        migrated = evidence.get("MIGRATIONS_VERIFIED", {})
        final_migration = (evidence.get(f"migration:{migrations[-1]}", {}) if migrations
                           else migrated.get("unchanged_database", {}))
        _require(restore.get("backup_sha256") == identity.backup_sha256
                 and restore.get("restore_receipt_sha256") == receipt.get("restore_receipt_sha256")
                 and rehearsal.get("migration_rehearsal_receipt_sha256")
                 == receipt.get("migration_rehearsal_receipt_sha256")
                 and migrated.get("migration_receipt_sha256") == receipt.get("migration_receipt_sha256")
                 and all(isinstance(final_migration.get(key), str) for key in (
                     "schema_sha256", "ledger_sha256", "data_sha256")),
                 "phase_b_receipt_evidence_mismatch")
        current = database_fingerprint(policy, database=DATABASE, isolated=False)
        _require(_receipt_database_identity_matches(
                     current, final_migration, identity, migrations, state=state.get("state")),
                 "phase_b_receipt_database_state_mismatch")
        if not accept_http:
            return
        _verify_phase_b_fences(profile, policy)
        if state.get("state") == "ACCEPTANCE_VERIFIED":
            transaction.advance("COMPLETE", {"release_receipt_sha256": receipt_sha256})
        else:
            _require(state.get("evidence", {}).get("COMPLETE", {}).get("release_receipt_sha256")
                     == receipt_sha256, "phase_b_release_receipt_hash_mismatch")
    except TransactionRefused as error:
        raise DeployRefused(str(error)) from None
    finally:
        if transaction._lock_fd is not None:
            transaction.__exit__(None, None, None)


def _verify_release_directory(profile: StagingProfile, release_path: Path, application_sha: str):
    info = _lstat(release_path, "rollback_release_unavailable")
    _require(stat.S_ISDIR(info.st_mode) and info.st_uid == profile.expected_owner_uid
             and stat.S_IMODE(info.st_mode) == 0o755 and release_path.name == application_sha,
             "rollback_release_identity_invalid")
    manifest = _release_manifest(profile, release_path, expected_uid=profile.expected_owner_uid)
    files = _hash_release_tree(release_path, expected_uid=profile.expected_owner_uid,
                               shared_env_file=profile.shared_env_file,
                               shared_storage_dir=profile.shared_storage_dir,
                               shared_vendor_dir=profile.shared_vendor_dir)
    _require(manifest.get("files_sha256") == _canonical_files_hash(files),
             "rollback_release_content_invalid")
    _verify_frontend_build(manifest.get("frontend_build"), release_path, files)
    _verify_shared_inputs(profile)
    # Only the previously verified base (rollback target) of an interrupted activation reaches here.
    _verify_release_vendor(profile, release_path, released=True)
    return manifest


def _reconcile_unreceipted_active_release(profile: StagingProfile, *, application_sha: str,
                                          active_path: Path, active_manifest: Mapping[str, object],
                                          artifact_sha256: str, vendor_evidence: Mapping[str, object]) -> DeploymentResult:
    """Reconcile a pointer switch that occurred before a durable success receipt."""
    if (active_manifest.get("database_scope") == "migrations"
            or active_manifest.get("database_rehearsal_required") is True):
        try:
            _create_maintenance_gate(profile)
        except DeployRefused as error:
            if str(error) != "phase_b_maintenance_gate_preexisting":
                return DeploymentResult("HOLD", "phase_b_recovery_gate_unverified", application_sha,
                                        artifact_sha256=artifact_sha256)
            try:
                _verify_maintenance_gate_closed(profile)
            except DeployRefused:
                return DeploymentResult("HOLD", "phase_b_recovery_gate_unverified", application_sha,
                                        artifact_sha256=artifact_sha256)
        return DeploymentResult("HOLD", "phase_b_unreceipted_activation_requires_recovery",
                                application_sha, artifact_sha256=artifact_sha256)
    base_sha = active_manifest.get("base_application_sha")
    _require(_sha(base_sha, APPLICATION_SHA_RE) and base_sha != application_sha,
             "interrupted_release_base_identity_invalid")
    base_path = profile.releases_dir / base_sha
    _verify_release_directory(profile, base_path, base_sha)
    active_statuses: tuple[int, ...] = ()
    active_unauthenticated: tuple[int, ...] = ()
    healthy = False
    try:
        _reload_php_fpm(profile)
        _verify_runtime(profile, active_path)
        healthy, active_statuses, active_unauthenticated = _bounded_acceptance(profile)
    except Exception:
        healthy = False
    if healthy:
        receipt = {
            **vendor_evidence,
            "schema": 1, "profile": profile.name, "result": "PASS",
            "reason": "interrupted_activation_reconciled", "application_sha": application_sha,
            "previous_sha": base_sha, "artifact_sha256": artifact_sha256,
            "files_sha256": active_manifest.get("files_sha256"), "helper_version": HELPER_VERSION,
            "helper_contract": HELPER_CONTRACT, "database_changed": False,
            "acceptance": [
                {"url_id": index, "expected_status": expected, "observed_status": observed}
                for index, ((_, expected), observed) in enumerate(
                    zip(_acceptance_table(profile), active_statuses), 1)
            ],
            "unauthenticated_protected_acceptance": [
                {"url_id": index, "expected_status": 401, "observed_status": observed}
                for index, observed in enumerate(active_unauthenticated, 1)
            ],
            "active_sha_after_deploy": application_sha,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
        path, digest = _write_receipt(profile, receipt)
        return DeploymentResult("PASS", "interrupted_activation_reconciled", application_sha,
                                base_sha, artifact_sha256, path, digest)

    # Never leave an unaccepted candidate active after a restart. Restore the
    # previously verified immutable release, then verify its runtime and gate.
    _atomic_symlink(base_path, profile.application_link, expected_owner_uid=profile.expected_owner_uid)
    _reload_php_fpm(profile)
    recovered_sha, recovered_path, _ = _current_release(profile, released=True)
    _require(recovered_sha == base_sha and recovered_path == base_path,
             "interrupted_release_rollback_identity_invalid")
    _verify_runtime(profile, recovered_path)
    base_healthy, base_statuses, base_unauthenticated = _bounded_acceptance(profile)
    _require(base_healthy, "interrupted_release_rollback_acceptance_failed")
    receipt = {
        **vendor_evidence,
        "schema": 1, "profile": profile.name, "result": "FAIL",
        "reason": "interrupted_activation_acceptance_failed_rolled_back",
        "application_sha": application_sha, "previous_sha": base_sha,
        "artifact_sha256": artifact_sha256, "helper_version": HELPER_VERSION,
        "helper_contract": HELPER_CONTRACT, "database_changed": False,
        "acceptance": [
            {"url_id": index, "expected_status": expected, "observed_status": observed}
            for index, ((_, expected), observed) in enumerate(
                zip(_acceptance_table(profile), active_statuses), 1)
        ],
        "unauthenticated_protected_acceptance": [
            {"url_id": index, "expected_status": 401, "observed_status": observed}
            for index, observed in enumerate(active_unauthenticated, 1)
        ],
        "recovery_acceptance": [
            {"url_id": index, "expected_status": expected, "observed_status": observed}
            for index, ((_, expected), observed) in enumerate(zip(_acceptance_table(profile), base_statuses), 1)
        ],
        "recovery_unauthenticated_protected_acceptance": [
            {"url_id": index, "expected_status": 401, "observed_status": observed}
            for index, observed in enumerate(base_unauthenticated, 1)
        ],
        "active_sha_after_recovery": base_sha,
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }
    path, digest = _write_receipt(profile, receipt)
    return DeploymentResult("FAIL", "interrupted_activation_acceptance_failed_rolled_back",
                            application_sha, base_sha, artifact_sha256, path, digest)


def _bounded_acceptance(profile: StagingProfile, *, timeout: float = 8.0,
                        opener=None) -> tuple[bool, tuple[int, ...], tuple[int, ...]]:
    """Probe only fixed profile URLs with bounded responses; never accepts caller-selected targets."""
    if profile.test_only:
        _require(all(url.startswith(("http://127.0.0.1:", "http://localhost:"))
                     for url, _status in profile.acceptance_urls),
                 "health_target_invalid")
        _require(all(url.startswith(("http://127.0.0.1:", "http://localhost:"))
                     for url in profile.protected_acceptance_urls),
                 "auth_probe_target_invalid")
    else:
        expected_origin = f"https://{APPLICATION_HOST}/"
        _require(all(url.startswith(expected_origin) for url, _status in profile.acceptance_urls),
                 "health_target_invalid")
        if profile.name == "production":
            _require(profile.basic_auth_file is None and not profile.protected_acceptance_urls,
                     "production_auth_probe_contract_invalid")
        else:
            _require(bool(profile.protected_acceptance_urls)
                     and all(url.startswith(expected_origin)
                             for url in profile.protected_acceptance_urls),
                     "auth_probe_target_invalid")
    observed: list[int] = []
    authorization = _basic_auth_header(profile)

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, request, response, code, message, headers, new_url):
            return None

    client = opener or urllib.request.build_opener(NoRedirect)
    passed = True
    unauthenticated_statuses: list[int] = []
    unauthenticated_client = urllib.request.build_opener(NoRedirect)
    _require(not profile.protected_acceptance_urls or bool(authorization),
             "http_probe_credentials_unconfigured")
    for url in profile.protected_acceptance_urls:
        request = urllib.request.Request(url, headers={"User-Agent": f"WP-CareGrid-{PROFILE}-deploy/{HELPER_VERSION}"})
        try:
            with unauthenticated_client.open(request, timeout=timeout) as response:
                body = response.read(MAX_HTTP_BODY_BYTES + 1)
                code = response.status
                passed = passed and code == 401 and len(body) <= MAX_HTTP_BODY_BYTES
        except urllib.error.HTTPError as response:
            code = response.code
            body = response.read(MAX_HTTP_BODY_BYTES + 1)
            passed = passed and code == 401 and len(body) <= MAX_HTTP_BODY_BYTES
        except (urllib.error.URLError, TimeoutError, OSError):
            code = 0
            passed = False
        unauthenticated_statuses.append(code)

    owner_surface = _owner_surface_enabled(profile)
    operator_surface = _operator_surface_enabled(profile)
    for url, expected_status in _acceptance_table(profile):
        headers = {"User-Agent": f"WP-CareGrid-{PROFILE}-deploy/{HELPER_VERSION}"}
        if authorization:
            headers["Authorization"] = authorization
        request = urllib.request.Request(url, headers=headers)
        owner_probe = owner_surface and url == f"https://{APPLICATION_HOST}/owner"
        account_probe = _pilot_surface_enabled(profile) and url == f"https://{APPLICATION_HOST}/account"
        operator_probe = operator_surface and url == f"https://{APPLICATION_HOST}/operator"
        try:
            with (client.urlopen(request, timeout=timeout) if hasattr(client, "urlopen")
                  else client.open(request, timeout=timeout)) as response:
                body = response.read(MAX_HTTP_BODY_BYTES + 1)
                code = response.status
                passed = passed and code == expected_status and len(body) <= MAX_HTTP_BODY_BYTES
                passed = passed and not (owner_probe or account_probe or operator_probe)
        except urllib.error.HTTPError as response:
            code = response.code
            body = response.read(MAX_HTTP_BODY_BYTES + 1)
            passed = passed and code == expected_status and len(body) <= MAX_HTTP_BODY_BYTES
            if owner_probe or account_probe or operator_probe:
                locations = response.headers.get_all("Location") or []
                passed = passed and len(locations) == 1 and locations[0] in (
                    {f"https://{APPLICATION_HOST}/owner/login", "/owner/login"} if owner_probe
                    else {f"https://{APPLICATION_HOST}/operator/login"} if operator_probe
                    else {f"https://{APPLICATION_HOST}/login"})
        except (urllib.error.URLError, TimeoutError, OSError):
            code = 0
            passed = False
        observed.append(code)
    return passed, tuple(observed), tuple(unauthenticated_statuses)


def _acceptance_table(profile: StagingProfile) -> tuple[tuple[str, int], ...]:
    """The fixed acceptance table; ``/owner`` answers the anonymous login redirect (302) only while
    the pinned production_owner profile is active, ``/login``/``/account`` change only under the
    pinned pilot, and ``/operator`` answers 302 only under the pinned operator console with its
    dashboard surface. Every other route keeps its marketing-only status; the rows never change."""
    table = profile.acceptance_urls
    if not _owner_surface_enabled(profile):
        return table
    owner_url = f"https://{APPLICATION_HOST}/owner"
    _require(sum(url == owner_url for url, _ in table) == 1, "acceptance_owner_route_ambiguous")
    pilot = _pilot_surface_enabled(profile)
    overrides = {owner_url: 302}
    if pilot:
        overrides.update({f"https://{APPLICATION_HOST}/login": 200,
                          f"https://{APPLICATION_HOST}/account": 302})
    if _operator_surface_enabled(profile):
        operator_url = f"https://{APPLICATION_HOST}/operator"
        _require(sum(url == operator_url for url, _ in table) == 1, "acceptance_operator_route_ambiguous")
        overrides[operator_url] = 302
    return tuple((url, overrides.get(url, status)) for url, status in table)


# One physical line, no control bytes (so no stray CR/NUL), and a value that is either entirely
# unquoted without quote or backslash characters, or wholly wrapped in one pair of quotes with no
# inner delimiter, backslash or control byte. Everything else is "ambiguous" and fails closed.
_ENV_LINE_RE = re.compile(
    r"[A-Za-z_][A-Za-z0-9_]*="
    r"(?:\"[^\"\\\x00-\x1f\x7f]*\"|'[^'\\\x00-\x1f\x7f]*'|[^\"'\\ \x00-\x1f\x7f]*)")


def _env_surface_values(profile: StagingProfile, key: str) -> tuple[str, ...] | None:
    """The raw values assigned to ``key`` in the protected shared env, or None when unreadable/ambiguous.

    Any duplicated, unreadable or malformed state must keep the strict marketing-only table, so
    callers compare the result exactly and a drifted file fails acceptance rather than widening it.
    The live runtime identity is still verified separately by ``_verify_marketing_environment``.
    """
    if profile.test_only or profile.name != "production":
        return None
    try:
        raw = _read_regular_nofollow(profile.shared_env_file, max_bytes=1_000_000,
                                     expected_uid=profile.expected_owner_uid, expected_mode=0o640)
        text = raw.decode("utf-8")
    except (DeployRefused, UnicodeError):
        return None
    # Deliberately canonical grammar: anything the Laravel dotenv parser could read differently
    # (BOM, export/indented assignments, unbalanced quotes that may hide a multi-line value,
    # continuation lines) selects the strict marketing-only table instead.
    # CRLF is the only accepted CR use; any other control byte anywhere, comments included, is ambiguous.
    text = text.replace("\r\n", "\n")
    if re.search(r"[\x00-\x09\x0b-\x1f\x7f]", text):
        return None
    assignments = []
    pilot_quote = None
    for line in text.split("\n"):
        # Invalid pilot syntax cannot enable pilot acceptance, but does not erase a
        # separately pinned owner profile. Never parse assignments inside its value.
        if key == "MARKETING_RELEASE_PROFILE":
            if pilot_quote is not None:
                if line.endswith(pilot_quote):
                    pilot_quote = None
                continue
            if re.match(r"(?:\ufeff)?(?:export )?PRODUCTION_PILOT_ENABLED=", line):
                value = line.partition("=")[2]
                if value.startswith(("'", '"')) and not (len(value) >= 2 and value.endswith(value[0])):
                    pilot_quote = value[0]
                continue
        if not line or line.startswith("#"):
            continue
        if _ENV_LINE_RE.fullmatch(line) is None:
            return None
        assignments.append(line)
    return tuple(line.partition("=")[2] for line in assignments if line.partition("=")[0] == key)


def _env_surface_pin(profile: StagingProfile, key: str, expected: str) -> bool:
    """True only when the protected shared env pins exactly one canonical ``key=expected`` line."""
    return _env_surface_values(profile, key) == (expected,)


def _owner_surface_enabled(profile: StagingProfile) -> bool:
    return _env_surface_pin(profile, "MARKETING_RELEASE_PROFILE", "production_owner")


def _pilot_surface_enabled(profile: StagingProfile) -> bool:
    return (_owner_surface_enabled(profile)
            and _env_surface_pin(profile, "PRODUCTION_PILOT_ENABLED", "true"))


# Operator console contract (application side: ``App\Release\ProductionOperatorConsole``, planned).
# The application opens the console only under the production_owner profile with
# PRODUCTION_OPERATOR_CONSOLE_ENABLED true; anonymous ``/operator`` (the dashboard) then reaches the
# router only while the ``websites_read`` surface is listed in PRODUCTION_OPERATOR_SURFACES, and
# answers the guest redirect to ``/operator/login``. The sign-in pages are not in the acceptance
# table. The application must keep these names; a contract test checks them once the class exists.
OPERATOR_CONSOLE_ENV_KEY = "PRODUCTION_OPERATOR_CONSOLE_ENABLED"
OPERATOR_SURFACES_ENV_KEY = "PRODUCTION_OPERATOR_SURFACES"
OPERATOR_DASHBOARD_SURFACE = "websites_read"
# Canonical surface list only: lowercase names, single commas, no blanks, quotes or empty items.
_OPERATOR_SURFACES_RE = re.compile(r"[a-z][a-z0-9_]*(?:,[a-z][a-z0-9_]*)*")


def _operator_surface_enabled(profile: StagingProfile) -> bool:
    """True only when the shared env pins, each exactly once and canonically, the owner profile,
    ``PRODUCTION_OPERATOR_CONSOLE_ENABLED=true`` and a surface list naming ``websites_read`` once.

    Anything else (absent, duplicated, mixed-case, quoted, ``1``/``on``, blank list items, repeated
    names or an unreadable/ambiguous file) keeps ``/operator`` at the strict 404. The pilot pin is
    independent: the application does not tie the operator console to the pilot.
    """
    if not (_owner_surface_enabled(profile)
            and _env_surface_pin(profile, OPERATOR_CONSOLE_ENV_KEY, "true")):
        return False
    values = _env_surface_values(profile, OPERATOR_SURFACES_ENV_KEY)
    if values is None or len(values) != 1 or _OPERATOR_SURFACES_RE.fullmatch(values[0]) is None:
        return False
    names = values[0].split(",")
    return len(names) == len(set(names)) and OPERATOR_DASHBOARD_SURFACE in names


def _basic_auth_header(profile: StagingProfile) -> str | None:
    if profile.basic_auth_file is None and (profile.test_only or profile.name == "production"):
        return None
    _require(profile.basic_auth_file is not None, "http_probe_credentials_unconfigured")
    raw = _read_regular_nofollow(profile.basic_auth_file, max_bytes=4096,
                                 expected_uid=profile.expected_owner_uid, expected_mode=0o600)
    try:
        import json
        credentials = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise DeployRefused("http_probe_credentials_invalid") from None
    _require(isinstance(credentials, dict) and set(credentials) == {"username", "password"}
             and all(isinstance(value, str) and 1 <= len(value) <= 1024
                     and "\r" not in value and "\n" not in value
                     for value in credentials.values()), "http_probe_credentials_invalid")
    token = base64.b64encode(f"{credentials['username']}:{credentials['password']}".encode()).decode("ascii")
    return f"Basic {token}"


def _nginx_lex(source: str) -> list[str]:
    tokens = []
    index = 0
    while index < len(source):
        char = source[index]
        if char.isspace():
            index += 1
            continue
        if char == "#":
            newline = source.find("\n", index)
            index = len(source) if newline < 0 else newline + 1
            continue
        if char in "{};":
            tokens.append(char)
            index += 1
            continue
        if char in "'\"":
            quote_char = char
            index += 1
            value = []
            while index < len(source) and source[index] != quote_char:
                if source[index] == "\\" and index + 1 < len(source):
                    index += 1
                value.append(source[index])
                index += 1
            _require(index < len(source), "nginx_config_parse_failed")
            index += 1
            tokens.append("".join(value))
            continue
        start = index
        while index < len(source) and not source[index].isspace() and source[index] != ";":
            index += 1
        _require(index > start, "nginx_config_parse_failed")
        tokens.append(source[start:index])
    return tokens


def _nginx_parse(source: str):
    tokens = _nginx_lex(source)
    position = 0

    def parse_block(nested: bool):
        nonlocal position
        nodes = []
        while position < len(tokens):
            if tokens[position] == "}":
                _require(nested, "nginx_config_parse_failed")
                position += 1
                return nodes
            head = []
            while position < len(tokens) and tokens[position] not in {"{", ";", "}"}:
                head.append(tokens[position])
                position += 1
            _require(bool(head) and position < len(tokens), "nginx_config_parse_failed")
            marker = tokens[position]
            position += 1
            if marker == ";":
                nodes.append((head, None))
            elif marker == "{":
                nodes.append((head, parse_block(True)))
            else:
                raise DeployRefused("nginx_config_parse_failed")
        _require(not nested, "nginx_config_parse_failed")
        return nodes

    result = parse_block(False)
    _require(position == len(tokens), "nginx_config_parse_failed")
    return result


NGINX_SOURCE_HEADER_RE = re.compile(r"^# configuration file (/[^:\n]+):\r?$", re.MULTILINE)


def _nginx_dump_sources(dump: bytes) -> dict[str, str]:
    try:
        text = dump.decode("utf-8")
    except UnicodeError:
        raise DeployRefused("nginx_config_dump_invalid") from None
    headers = list(NGINX_SOURCE_HEADER_RE.finditer(text))
    _require(bool(headers), "nginx_config_dump_invalid")
    sources = {}
    for index, header in enumerate(headers):
        path = header.group(1)
        _require(path.startswith("/etc/nginx/") and path not in sources,
                 "nginx_config_source_identity_invalid")
        start = header.end() + 1
        end = headers[index + 1].start() if index + 1 < len(headers) else len(text)
        sources[path] = text[start:end]
    return sources


def _nginx_expand(nodes, *, source_path: str, sources: Mapping[str, str], stack=()):
    expanded = []
    for head, children in nodes:
        if children is None and head[0] == "include":
            _require(len(head) == 2 and "$" not in head[1], "nginx_include_unresolved")
            pattern = head[1]
            absolute_pattern = pattern if pattern.startswith("/") else "/etc/nginx/" + pattern
            matches = sorted(path for path in sources if fnmatch.fnmatchcase(path, absolute_pattern))
            # Nginx permits an empty wildcard include. The -T source map is the
            # authority for present files; unmatched non-wildcard includes fail closed.
            if not matches:
                if any(char in absolute_pattern for char in "*?["):
                    continue
                raise DeployRefused("nginx_include_unresolved")
            for included in matches:
                _require(included not in stack and included != source_path and included in sources,
                         "nginx_include_cycle_or_source_missing")
                expanded.extend(_nginx_expand(_nginx_parse(sources[included]), source_path=included,
                                              sources=sources, stack=(*stack, source_path)))
        elif children is not None:
            expanded.append((head, _nginx_expand(children, source_path=source_path,
                                                  sources=sources, stack=stack)))
        else:
            expanded.append((head, None))
    return expanded


def _nginx_walk(nodes):
    for head, children in nodes:
        yield head, children
        if children is not None:
            yield from _nginx_walk(children)


def _verify_environment_nginx_route(dump: bytes, *, hostname: str = APPLICATION_HOST,
                                     socket_path: str = EXPECTED_FPM_SOCKET) -> None:
    sources = _nginx_dump_sources(dump)
    servers = []
    for path, source in sources.items():
        parsed = _nginx_parse(source)
        expanded = _nginx_expand(parsed, source_path=path, sources=sources, stack=())
        for head, children in expanded:
            if head == ["server"] and children is not None:
                directives = list(_nginx_walk(children))
                names = [arg for command, _ in directives if command and command[0] == "server_name"
                         for arg in command[1:]]
                listens = [command[1:] for command, _ in directives
                           if command and command[0] == "listen"]
                if hostname in names and any(any(re.search(r"(?:^|:)443$", item) for item in listen)
                                             and "ssl" in listen for listen in listens):
                    servers.append(directives)
    _require(len(servers) == 1, "nginx_https_vhost_ambiguous")
    fastcgi = [command[1] for command, _ in servers[0]
               if command and command[0] == "fastcgi_pass" and len(command) == 2]
    php_locations = []
    for command, children in servers[0]:
        if command and command[0] == "location" and children is not None:
            location_fastcgi = [nested[1] for nested, _ in _nginx_walk(children)
                                if nested and nested[0] == "fastcgi_pass" and len(nested) == 2]
            if location_fastcgi:
                php_locations.extend(location_fastcgi)
    _require(bool(php_locations) and all(value == f"unix:{socket_path}" for value in php_locations)
             and all(value == f"unix:{socket_path}" for value in fastcgi),
             "nginx_fpm_route_mismatch")


def _run_fixed(argv: list[str], *, cwd: Path | None = None, timeout: float = 15.0,
               maximum: int = 4096, extra_env: Mapping[str, str] | None = None,
               home: Path | None = None, classify_failure: bool = False) -> bytes:
    environment = {"PATH": "/usr/bin:/bin", "HOME": "/root", "LANG": "C"}
    if home is not None:
        _require(home.is_absolute() and ".." not in home.parts, "runtime_probe_environment_invalid")
        environment["HOME"] = str(home)
    if extra_env is not None:
        _require(all(key in {"WPCG_MYSQL_HOST", "WPCG_MYSQL_PORT", "WPCG_MYSQL_DATABASE",
                             "WPCG_MYSQL_USER", "WPCG_MYSQL_PASSWORD", "WPCG_MIGRATION_PATH", "WPCG_BOOTSTRAP_LOCKED",
                             "WPCG_RELEASE_PATH", "WPCG_MIGRATION_CLOCK", "WPCG_MIGRATION_SEED"}
                     and isinstance(value, str) and len(value) <= 1024
                     and "\x00" not in value for key, value in extra_env.items()), "runtime_probe_environment_invalid")
        environment.update(extra_env)
    try:
        # A timed-out setpriv/aa-exec command may have grandchildren. Put the
        # whole command tree in its own session so timeout cleanup cannot leave
        # PHP descendants holding cache or storage descriptors.
        process = subprocess.Popen(argv, cwd=cwd, env=environment,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, start_new_session=True)
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            # A child that escaped the process group must not keep communicate()
            # blocked on inherited pipes. The subsequent peer inventory refuses
            # any such process that remains alive under a bound profile.
            if process.stdout is not None:
                process.stdout.close()
            if process.stderr is not None:
                process.stderr.close()
            raise DeployRefused("runtime_probe_timeout") from None
        result = subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)
    except OSError:
        raise DeployRefused("runtime_probe_unavailable") from None
    _require(len(result.stdout) <= maximum and len(result.stderr) <= maximum, "runtime_probe_output_invalid")
    if result.returncode != 0:
        reason = (_runtime_failure_code(result.stdout, result.stderr, result.returncode)
                  if classify_failure else f"runtime_probe_failed_{result.returncode}")
        raise DeployRefused(reason)
    return result.stdout


def _runtime_failure_code(stdout: bytes, stderr: bytes, returncode: int) -> str:
    """Reduce transient PHP command output to fixed failure classes and DB codes."""
    raw = stderr[:16_384] + b"\n" + stdout[:16_384]
    diagnostic = raw.lower()
    sqlstate = re.search(rb"sqlstate\s*\[([a-z0-9]{3,8})\]", diagnostic)
    mysql_errno = re.search(rb"(?:error\s+code\s*: ?\s*|errno\s*[=:]?\s*|error\s*:\s*)([0-9]{1,5})\b",
                            diagnostic)
    if mysql_errno is not None:
        number = mysql_errno.group(1).decode("ascii")
        state = sqlstate.group(1).decode("ascii") if sqlstate is not None else "unknown"
        return f"runtime_probe_mysql_errno_{number}_sqlstate_{state}"
    if b"permission denied" in diagnostic or b"failed to open stream" in diagnostic:
        if b"database/migrations" in diagnostic:
            return "runtime_probe_migration_file_permission_denied"
        if b"bootstrap/cache" in diagnostic:
            return "runtime_probe_bootstrap_cache_permission_denied"
        if b"storage/framework/cache" in diagnostic or b"storage/framework/sessions" in diagnostic:
            return "runtime_probe_storage_cache_permission_denied"
        if b".env" in diagnostic:
            return "runtime_probe_env_file_permission_denied"
        if b"vendor/autoload.php" in diagnostic:
            return "runtime_probe_vendor_permission_denied"
        return "runtime_probe_permission_denied"
    if b"could not find driver" in diagnostic:
        return "runtime_probe_database_driver_missing"
    if b"allowed memory size" in diagnostic:
        return "runtime_probe_php_fatal_memory_limit"
    if b"maximum execution time" in diagnostic:
        return "runtime_probe_php_fatal_execution_timeout"
    if b"fatal error" in diagnostic or b"uncaught" in diagnostic:
        kind = next((code for marker, code in (
            (b"undefined function", "undefined_function"),
            (b"class ", "class_error"),
            (b"undefined method", "undefined_method"),
            (b"undefined array key", "undefined_array_key"),
            (b"trying to access array offset", "array_offset_access"),
            (b"array offset on value", "array_offset_access"),
            (b"typeerror", "type_error"),
            (b"parse error", "parse_error"),
            (b"failed opening required", "required_file_missing"),
            (b"no such file or directory", "file_missing"),
            (b"cache", "cache_error"),
            (b"permission denied", "permission_denied"),
        ) if marker in diagnostic), "unknown")
        exception_match = re.search(rb"uncaught\s+([A-Za-z_\\][A-Za-z0-9_\\]*)", raw, re.I)
        exception_name = "unknown"
        if exception_match:
            short_name = exception_match.group(1).rsplit(b"\\", 1)[-1].lower()
            if re.fullmatch(rb"[a-z][a-z0-9_]{0,63}", short_name):
                exception_name = short_name.decode("ascii")
        file_match = re.search(rb"(?:\s+in\s+|\s+at\s+)([^\s:]{1,512}\.php):[0-9]+", raw, re.I)
        file_name = "unknown"
        if file_match:
            basename = re.split(rb"[/\\]", file_match.group(1))[-1][:-4].lower()
            if re.fullmatch(rb"[a-z][a-z0-9_.-]{0,95}", basename):
                file_name = re.sub(r"[^a-z0-9]+", "_", basename.decode("ascii")).strip("_") or "unknown"
        safe_words = {b"trying", b"access", b"array", b"offset", b"value", b"type", b"null",
                       b"undefined", b"key", b"variable", b"function", b"method", b"class",
                       b"file", b"open", b"stream", b"permission", b"denied", b"cache",
                       b"directory", b"missing", b"failed", b"exists", b"headers", b"sent",
                       b"already", b"string", b"conversion", b"foreach", b"argument", b"must",
                       b"deprecated", b"memory", b"limit", b"timeout", b"resource", b"invalid"}
        tokens = sorted(set(re.findall(rb"[a-z]+", diagnostic)) & safe_words)[:8]
        token_code = "_".join(token.decode("ascii") for token in tokens) or "none"
        return f"runtime_probe_php_fatal_{kind}_{exception_name}_in_{file_name}_tokens_{token_code}"
    if b"exception" in diagnostic:
        return "runtime_probe_php_exception"
    return f"runtime_probe_failed_{returncode}"


# Fixed application-PHP programs the root helper runs (hoisted unchanged from the
# 2.1.2 function bodies so the deploy-CLI peer class can bind their exact command lines).
_ACTIVE_MIGRATION_CONTEXT = None

_MIGRATION_RUNNER_SCRIPT = r'''$wpcgOutputLevel=ob_get_level(); ob_start();
try {
$releasePath=getenv("WPCG_RELEASE_PATH");
if (!is_string($releasePath) || $releasePath === "") { throw new \RuntimeException("release_path_unavailable"); }
$wpcgDatabase=getenv("WPCG_MYSQL_DATABASE");
if (!is_string($wpcgDatabase) || preg_match('/^__WPCG_DATABASE_GUARD__$/',$wpcgDatabase) !== 1) { throw new \RuntimeException("database_target_refused"); }
require $releasePath."/vendor/autoload.php";
$app=require $releasePath."/bootstrap/app.php";
$kernel=$app->make(Illuminate\Contracts\Console\Kernel::class);
$kernel->bootstrap();
$config=$app["config"];
$config->set("database.default","mysql");
// A stale DB_URL would override the explicit socket connection and could silently
// reintroduce TCP or a different endpoint. The fixed socket is the only allowed path.
$config->set("database.connections.mysql.url",null);
$config->set("database.connections.mysql.unix_socket","__WPCG_SOCKET__");
$config->set("database.connections.mysql.host","localhost");
$config->set("database.connections.mysql.port",null);
foreach (["database"=>"WPCG_MYSQL_DATABASE","username"=>"WPCG_MYSQL_USER",
          "password"=>"WPCG_MYSQL_PASSWORD"] as $key=>$env) {
  $config->set("database.connections.mysql.".$key,getenv($env));
}
$app["db"]->purge("mysql");
// Only the hash-pinned migration process receives this durable transaction context.
$wpcgClock=getenv("WPCG_MIGRATION_CLOCK");
$wpcgSeed=getenv("WPCG_MIGRATION_SEED");
if (!is_string($wpcgClock) || preg_match('/^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}\+00:00$/D',$wpcgClock)!==1 || !is_string($wpcgSeed) || preg_match('/^[0-9a-f]{64}$/D',$wpcgSeed)!==1) {
 throw new \RuntimeException("migration_execution_context_invalid");
}
\Carbon\Carbon::setTestNow($wpcgClock);
\Carbon\CarbonImmutable::setTestNow($wpcgClock);
\Illuminate\Support\Facades\Date::setTestNow($wpcgClock);
$wpcgUuidCounter=0;
\Illuminate\Support\Str::createUuidsUsing(static function () use ($wpcgSeed, &$wpcgUuidCounter) {
 return \Ramsey\Uuid\Uuid::uuid5(\Ramsey\Uuid\Uuid::NAMESPACE_URL, $wpcgSeed.':'.($wpcgUuidCounter++));
});
$status=Illuminate\Support\Facades\Artisan::call("migrate",[
  "--path"=>getenv("WPCG_MIGRATION_PATH"),"--realpath"=>true,"--force"=>true,
  // The root deploy lock supplies process isolation for bootstrap. DB cache_locks
  // does not exist until the committed migrations create it; never hand-create it.
  "--isolated"=>getenv("WPCG_BOOTSTRAP_LOCKED") !== "1","--no-interaction"=>true,"--no-ansi"=>true,
],new \Symfony\Component\Console\Output\NullOutput());
  $response=["exit_code"=>$status];
} catch (\Throwable $error) {
  $sqlstate=null; $mysqlCode=null;
  if ($error instanceof \Illuminate\Database\QueryException && is_array($error->errorInfo)) {
    $sqlstate=is_string($error->errorInfo[0] ?? null) ? $error->errorInfo[0] : null;
    $mysqlCode=is_numeric($error->errorInfo[1] ?? null) ? (string)$error->errorInfo[1] : null;
  }
  $class=get_class($error); $message=strtolower($error->getMessage());
  $failureClass=match ($class) {
    "Illuminate\\Database\\QueryException" => "query_exception",
    "ErrorException" => "php_error_exception",
    "ParseError" => "php_parse_error",
    "Error" => "php_engine_error",
    default => "php_exception",
  };
  $phpCode=match (true) {
    str_contains($message,"failed to open stream") || str_contains($message,"failed opening required") => "file_open_failed",
    str_contains($message,"permission denied") => "permission_denied",
    str_contains($message,"could not find driver") => "database_driver_missing",
    str_contains($message,"undefined function") => "function_missing",
    str_contains($message,"undefined method") => "method_missing",
    (str_contains($message,"class ") && str_contains($message," not found")) => "class_missing",
    str_contains($message,"undefined constant") => "constant_missing",
    str_contains($message,"undefined variable") => "variable_missing",
    str_contains($message,"undefined array key") => "undefined_array_key",
    str_contains($message,"call to a member function") => "invalid_object_state",
    str_contains($message,"syntax error") => "syntax_error",
    str_contains($message,"sqlstate") => "database_exception",
    str_contains($message,"cache") && str_contains($message,"lock") => "cache_lock_failed",
    str_contains($message,"connection") && str_contains($message,"refused") => "database_connection_refused",
    str_contains($message,"no application encryption key") => "application_key_missing",
    str_contains($message,"not configured") => "configuration_missing",
    str_contains($message,"does not exist") => "resource_missing",
    str_contains($message,"could not be found") => "dependency_missing",
    str_contains($message,"could not be resolved") => "dependency_resolution_failed",
    str_contains($message,"connection") || str_contains($message,"database") => "database_related",
    str_contains($message,"container") || str_contains($message,"binding") => "container_related",
    str_contains($message,"cache") => "cache_related",
    str_contains($message,"filesystem") || str_contains($message,"file ") => "filesystem_related",
    default => "unclassified",
  };
  $shortClass=substr($class,strrpos("\\".$class,"\\")+1);
  $classCode=match ($shortClass) {
    "QueryException" => "query_exception",
    "BindingResolutionException" => "container_resolution_exception",
    "LockTimeoutException" => "cache_lock_timeout",
    "PDOException" => "pdo_exception",
    "InvalidArgumentException" => "invalid_argument_exception",
    "RuntimeException" => "runtime_exception",
    "LogicException" => "logic_exception",
    "UnexpectedValueException" => "unexpected_value_exception",
    "Exception" => "generic_exception",
    "TypeError" => "type_error",
    "FileNotFoundException" => "file_not_found_exception",
    "ErrorException" => "php_error_exception",
    "BadMethodCallException" => "bad_method_call_exception",
    "ReflectionException" => "reflection_exception",
    "OutOfBoundsException" => "out_of_bounds_exception",
    "DomainException" => "domain_exception",
    default => "framework_exception",
  };
  if ($error instanceof \PDOException) { $failureClass="pdo_exception"; }
  elseif ($error instanceof \InvalidArgumentException) { $failureClass="invalid_argument_exception"; }
  elseif ($error instanceof \RuntimeException) { $failureClass="runtime_exception"; }
  elseif ($error instanceof \LogicException) { $failureClass="logic_exception"; }
  $errorFile=$error->getFile();
  $errorFileBase=basename($errorFile);
  $phpFileComponent=match ($errorFileBase) {
    "FileStore.php" => "cache_file_store",
    "FileLock.php" => "cache_file_lock",
    "CacheLock.php" => "cache_lock",
    "LockTimeoutException.php" => "cache_lock_timeout",
    "CacheManager.php" => "cache_manager",
    "DatabaseStore.php" => "cache_database_store",
    "ArrayStore.php" => "cache_array_store",
    "Repository.php" => "cache_repository",
    "Migrator.php" => "database_migrator",
    "Command.php" => "console_command",
    "HandleExceptions.php" => "foundation_handle_exceptions",
    "Handler.php" => "foundation_exception_handler",
    "Kernel.php" => "foundation_console_kernel",
    "Application.php" => "foundation_application",
    "LoadConfiguration.php" => "foundation_load_configuration",
    "RegisterProviders.php" => "foundation_register_providers",
    "BootProviders.php" => "foundation_boot_providers",
    default => "other",
  };
  $phpFileClass=str_contains($errorFile,"/database/migrations/") ? "migration" :
    (str_contains($errorFile,"/Illuminate/Database/") ? "database_vendor" :
    (str_contains($errorFile,"/Illuminate/Console/") ? "console_vendor" :
    (str_contains($errorFile,"/Illuminate/Cache/") ? "cache_vendor" :
    (str_contains($errorFile,"/Illuminate/Foundation/") ? "foundation_vendor" :
    (str_contains($errorFile,"/Symfony/") ? "symfony_vendor" :
    (str_contains($errorFile,"/vendor/") ? "vendor" :
    (str_contains($errorFile,"/bootstrap/") ? "bootstrap" : "application")))))));
  $exceptionType=preg_match('/^[A-Za-z][A-Za-z0-9]{0,63}$/',$shortClass) === 1 ? strtolower(preg_replace('/(?<!^)[A-Z]/','_$0',$shortClass)) : "unknown";
  $errorFileName=preg_match('/^[A-Za-z][A-Za-z0-9_.-]{0,95}$/',$errorFileBase) === 1 ? strtolower(str_replace('.php','',$errorFileBase)) : "unknown";
  $response=["exit_code"=>255,"failure_class"=>$failureClass,"exception_class"=>$classCode,
    "exception_type"=>$exceptionType,"php_file_name"=>$errorFileName,"php_code"=>$phpCode,
    "php_file_class"=>$phpFileClass,"php_file_component"=>$phpFileComponent,"php_line"=>is_int($error->getLine()) ? $error->getLine() : null,
    "php_severity"=>$error instanceof \ErrorException ? $error->getSeverity() : null,
    "sqlstate"=>$sqlstate,"mysql_code"=>$mysqlCode];
} finally {
  while (ob_get_level() > $wpcgOutputLevel) { ob_end_clean(); }
}
echo json_encode($response,JSON_UNESCAPED_SLASHES);'''
# Runtime identity probe. The database socket comes only from the root policy and is
# embedded literally (so it is bound into the deploy-CLI command-line hash); the probe
# never reads a socket, host or port from .env or the process environment, forces the
# Unix socket on the default mysql connection, and reports what the server and the
# driver actually used. There is no TCP fallback: the deploy-CLI profile has no network.
_RUNTIME_PROBE_TEMPLATE = (
    "require 'vendor/autoload.php'; $app=require 'bootstrap/app.php'; "
    "$kernel=$app->make('Illuminate\\\\Contracts\\\\Console\\\\Kernel'); $kernel->bootstrap(); "
    "$wpcgSocket='__WPCG_DATABASE_SOCKET__'; $wpcgName=config('database.default'); "
    "$wpcgOwnerValid=class_exists('App\\Release\\ProductionOwnerProfile') "
    "&& app('App\\Release\\ProductionOwnerProfile')->identityValid(); "
    "if (!is_string($wpcgName) || config(\"database.connections.$wpcgName.driver\")!=='mysql') "
    "{ fwrite(STDERR, 'wpcg_database_driver_invalid'); exit(3); } "
    "config([\"database.connections.$wpcgName.unix_socket\"=>$wpcgSocket,"
    "\"database.connections.$wpcgName.url\"=>null,\"database.connections.$wpcgName.host\"=>'localhost',"
    "\"database.connections.$wpcgName.port\"=>null]); $app['db']->purge($wpcgName); "
    "$c=$app['db']->connection($wpcgName); "
    "$r=$c->selectOne('SELECT DATABASE() AS db, VERSION() AS version, @@server_uuid AS uuid, @@socket AS server_socket'); "
    "echo json_encode(['database'=>$r->db,'version'=>$r->version,'uuid_sha256'=>hash('sha256',$r->uuid),"
    "'server_socket'=>$r->server_socket,"
    "'connection_status'=>$c->getPdo()->getAttribute(PDO::ATTR_CONNECTION_STATUS),"
    "'application_environment'=>config('app.env'),'deployment_environment'=>config('app.deployment_environment'),"
    "'application_url'=>config('app.url'),'debug'=>config('app.debug'),"
    "'marketing_profile'=>config('marketing_release.profile'),"
    "'marketing_enforcement'=>config('marketing_release.enforcement_mode'),"
    "'owner_identity_valid'=>$wpcgOwnerValid,"
    "'owner_database_uuid_sha256'=>config('marketing_release.production_owner_db_uuid_sha256'),"
    "'staging_admin_qa_enabled'=>config('marketing_release.staging_admin_qa_enabled')]);"
)
_DATABASE_SOCKET_RE = re.compile(r"/run/mysqld/[a-z0-9][a-z0-9._-]{0,62}\.sock")
UNIX_SOCKET_CONNECTION_STATUS = "Localhost via UNIX socket"
# Prefix for the database socket path (patched only by synthetic tests).
DATABASE_SOCKET_ROOT = Path("/")


def _policy_database_socket(socket_path: str | None = None) -> str:
    """The exact socket named by the bound root policy; never derived from the environment."""
    if socket_path is None:
        socket_path = getattr(BOUND_ENVIRONMENT, "database_socket", None)
    _require(isinstance(socket_path, str) and _DATABASE_SOCKET_RE.fullmatch(socket_path) is not None
             and socket_path == _ENVIRONMENT_MODULE.PRODUCTION_DATABASE_SOCKET, "database_socket_policy_invalid")
    return socket_path


def _runtime_probe_script(socket_path: str | None = None) -> str:
    return _RUNTIME_PROBE_TEMPLATE.replace("__WPCG_DATABASE_SOCKET__", _policy_database_socket(socket_path))


def _migration_runner_script(socket_path: str, database_guard: str) -> str:
    """Bind one exact socket path and one exact database-name guard into the PHP runner bytes."""
    return (_MIGRATION_RUNNER_SCRIPT
            .replace("__WPCG_SOCKET__", socket_path)
            .replace("__WPCG_DATABASE_GUARD__", database_guard))


def _target_migration_cli_commands() -> tuple[tuple[str, ...], ...]:
    """The exact target migration argv: production socket only, exact target database only."""
    php = _ENVIRONMENT_MODULE.DEPLOY_CLI_EXECUTABLE
    return ((php, "-r", _migration_runner_script(
        _ENVIRONMENT_MODULE.PRODUCTION_DATABASE_SOCKET, re.escape(DATABASE))),)


def _phase2b_cli_commands() -> tuple[tuple[str, ...], ...]:
    """The exact isolated rehearsal argv: restore socket only, one generated isolated schema only."""
    php = _ENVIRONMENT_MODULE.PHASE2B_CLI_EXECUTABLE
    guard = re.escape(DATABASE) + r"_(?:restore|rehearsal)_[0-9a-f]{32}"
    return ((php, "-r", _migration_runner_script(
        _ENVIRONMENT_MODULE.ISOLATED_DATABASE_SOCKET, guard)),)


def _deploy_cli_commands(socket_path: str | None = None) -> tuple[tuple[str, ...], ...]:
    """Every exact argv the helper may run as www-data under the deploy-CLI profile.

    1.0.6 splits the read-only runtime identity probe from the offline cache
    builders. The deploy profile supports the read-only probe and the exact
    target migration runner. The target runner is production-socket only; the
    pinned Phase 2B trigger pair is refused on the target before any argv is
    built, so it can never cross the DBA handoff. The isolated rehearsal uses
    the separate production-phase2b-cli class.
    """
    php = _ENVIRONMENT_MODULE.DEPLOY_CLI_EXECUTABLE
    return ((php, "-r", _runtime_probe_script(socket_path)), *_target_migration_cli_commands())


def _build_cli_commands() -> tuple[tuple[str, ...], ...]:
    """Every exact argv the helper may run as www-data under the build-CLI profile."""
    php = _ENVIRONMENT_MODULE.BUILD_CLI_EXECUTABLE
    return (
        (php, "artisan", "package:discover", "--ansi", "--no-interaction"),
        (php, "artisan", "config:cache", "--no-interaction"),
    )


def _cmdline_sha256(commands: tuple[tuple[str, ...], ...]) -> list[str]:
    return [hashlib.sha256(b"".join(arg.encode("utf-8") + b"\0" for arg in argv)).hexdigest()
            for argv in commands]


def deploy_cli_cmdline_sha256(socket_path: str | None = None) -> list[str]:
    """SHA-256 of each /proc/<pid>/cmdline the deploy-CLI commands produce."""
    return _cmdline_sha256(_deploy_cli_commands(socket_path))


def build_cli_cmdline_sha256() -> list[str]:
    """SHA-256 of each /proc/<pid>/cmdline the build-CLI commands produce."""
    return _cmdline_sha256(_build_cli_commands())


def phase2b_cli_cmdline_sha256() -> list[str]:
    """SHA-256 of each /proc/<pid>/cmdline the isolated Phase 2B CLI produces."""
    return _cmdline_sha256(_phase2b_cli_commands())


def _verify_mysql_socket(socket_path: str, *, unit: str, executable: str, prefix: str) -> None:
    """Root-side proof that ``socket_path`` is the one listening socket of ``unit``'s mysqld."""
    try:
        mysql_uid = pwd.getpwnam("mysql").pw_uid
    except KeyError:
        raise DeployRefused(f"{prefix}_owner_unavailable") from None
    cursor = DATABASE_SOCKET_ROOT
    for component in PurePosixPath(socket_path).parts[1:-1]:
        cursor = cursor / component
        info = _lstat(cursor, f"{prefix}_unavailable")
        _require(stat.S_ISDIR(info.st_mode) and info.st_uid in {0, mysql_uid}
                 and not stat.S_IMODE(info.st_mode) & 0o022, f"{prefix}_parent_untrusted")
    info = _lstat(DATABASE_SOCKET_ROOT / socket_path.lstrip("/"), f"{prefix}_unavailable")
    _require(stat.S_ISSOCK(info.st_mode) and info.st_uid == mysql_uid, f"{prefix}_invalid")
    listening = []
    table = _read_host_text(CONFINEMENT_PROC_ROOT / "net" / "unix", maximum=16_000_000,
                            reason=f"{prefix}_listener_unavailable")
    for line in table.splitlines()[1:]:
        fields = line.split()
        if len(fields) < 8 or fields[7] != socket_path:
            continue
        try:
            flags, state, inode = int(fields[3], 16), fields[5], int(fields[6])
        except ValueError:
            raise DeployRefused(f"{prefix}_listener_unavailable") from None
        if flags & 0x10000 and state == "01":  # __SO_ACCEPTCON, unconnected: a listener
            listening.append(inode)
    _require(len(listening) == 1, f"{prefix}_listener_invalid")
    properties = _systemd_properties(unit)
    _require(properties["ActiveState"] == "active" and properties["MainPID"].isdigit()
             and int(properties["MainPID"]) > 1, f"{prefix}_owner_mismatch")
    base = CONFINEMENT_PROC_ROOT / properties["MainPID"]
    try:
        _require(os.readlink(base / "exe") == executable, f"{prefix}_owner_mismatch")
        targets = {os.readlink(base / "fd" / name) for name in os.listdir(base / "fd")}
    except OSError:
        raise DeployRefused(f"{prefix}_owner_mismatch") from None
    _require(f"socket:[{listening[0]}]" in targets, f"{prefix}_owner_mismatch")


def _verify_database_socket(profile: StagingProfile) -> None:
    """Root-side proof that the policy socket is the one listening socket of the production mysqld."""
    module = _ENVIRONMENT_MODULE
    _verify_mysql_socket(_policy_database_socket(), unit=module.PRODUCTION_DATABASE_UNIT,
                         executable=module.PRODUCTION_DATABASE_EXECUTABLE, prefix="database_socket")


def _verify_isolated_database_socket() -> None:
    """Root-side proof of the restore instance socket before any admin/rehearsal query."""
    module = _ENVIRONMENT_MODULE
    _verify_mysql_socket(module.ISOLATED_DATABASE_SOCKET, unit=module.ISOLATED_DATABASE_UNIT,
                         executable=module.ISOLATED_DATABASE_EXECUTABLE,
                         prefix="isolated_database_socket")


def _cleanup_isolated_databases_verified(profile: StagingProfile, policy, transaction_id: str) -> None:
    """Re-prove restore socket and credential identity immediately before schema drops."""
    if not profile.test_only:
        _verify_isolated_database_socket()
        _phase2b_isolated_identity(policy)
    cleanup_isolated_databases(policy, transaction_id)


def _execute_target_migration_verified(profile: StagingProfile, release_path: Path, *,
                                       migration: Mapping[str, str], policy, bootstrap: bool = False) -> bool:
    """Verify the production database socket immediately before target migration DDL."""
    if not profile.test_only:
        _verify_database_socket(profile)
    return _execute_exact_migration(profile, release_path, migration=migration, database=DATABASE,
                                    isolated=False, operation="target", policy=policy, **({"bootstrap": True} if bootstrap else {}))


def _verify_seccomp_launcher() -> None:
    """Fail closed unless the pinned x86_64 filter and the exact tools are usable.

    AppArmor on the pinned kernel does not mediate AF_NETLINK creation, so the
    seccomp filter is the enforcement boundary for every production CLI command.
    An unsupported architecture, a missing/foreign/changed filter, or a setpriv
    that lacks ``--seccomp-filter``/``--no-new-privs``/``--bounding-set``/
    ``--inh-caps``/``--ambient-caps``/``--reuid``/``--regid``/``--init-groups``
    refuses before any argv. PAM is not used: libpam's setcred audit record needs
    an AF_NETLINK socket, which the pinned filter refuses. The three capability
    options are what make the exec'd CLI's CapBnd zero like the collector's DAC
    witness instead of retaining the root default bounding set.
    """
    _require(platform.machine() == SECCOMP_ARCH, "seccomp_arch_unsupported")
    # The contract module owns the pin; the module-level constants are exact
    # copies of it, so re-comparing them here would be tautological.
    try:
        info = SECCOMP_FILTER_PATH.lstat()
    except OSError:
        raise DeployRefused("seccomp_filter_unavailable") from None
    _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
             and info.st_uid == ROOT_CONSOLE_UID and info.st_gid == ROOT_CONSOLE_GID
             and stat.S_IMODE(info.st_mode) == 0o644 and info.st_nlink == 1,
             "seccomp_filter_metadata_invalid")
    _require(info.st_size == SECCOMP_FILTER_BYTES, "seccomp_filter_size_invalid")
    _verify_directory_chain(SECCOMP_FILTER_PATH.parent, owner_uid=ROOT_CONSOLE_UID)
    raw = _read_regular_nofollow(SECCOMP_FILTER_PATH, max_bytes=SECCOMP_FILTER_BYTES,
                                 expected_uid=ROOT_CONSOLE_UID, expected_mode=0o644)
    _require(hashlib.sha256(raw).hexdigest() == SECCOMP_FILTER_SHA256,
             "seccomp_filter_hash_mismatch")
    for tool in (SECCOMP_SETPRIV, SECCOMP_AA_EXEC):
        path = Path(tool)
        try:
            tool_info = path.lstat()
        except OSError:
            raise DeployRefused("seccomp_tool_unavailable") from None
        _require(stat.S_ISREG(tool_info.st_mode) and not stat.S_ISLNK(tool_info.st_mode)
                 and tool_info.st_uid == ROOT_CONSOLE_UID
                 and stat.S_IMODE(tool_info.st_mode) & 0o022 == 0
                 and stat.S_IMODE(tool_info.st_mode) & 0o111,
                 "seccomp_tool_metadata_invalid")
    environment = {"PATH": "/usr/bin:/bin", "HOME": "/root", "LANG": "C"}
    try:
        result = subprocess.run([SECCOMP_SETPRIV, "--help"], env=environment,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        raise DeployRefused("seccomp_tool_unavailable") from None
    usage = result.stdout + b"\n" + result.stderr
    _require(len(usage) <= 64_000, "seccomp_tool_output_invalid")
    _require(all(token in usage for token in (
        b"--seccomp-filter", b"--no-new-privs", b"--bounding-set", b"--inh-caps",
        b"--ambient-caps", b"--reuid", b"--regid", b"--init-groups")),
        "seccomp_tool_unsupported")


def _production_cli_prefix(fpm_user: str, fpm_group: str) -> list[str]:
    """The literal production CLI chain: setpriv filter + credential/capability drop -> aa-exec.

    One root setpriv invocation installs the pinned filter with ``--no-new-privs``
    (its internal order is NNP, filter, then uid/gid/groups, then the bounding,
    inheritable and ambient capability lists), drops to the FPM identity with
    ``--reuid``/``--regid``/``--init-groups``, clears every capability set with
    ``--bounding-set=-all``/``--inh-caps=-all``/``--ambient-caps=-all`` and execs
    ``aa-exec``. No PAM/``runuser`` stage exists, so no PAM audit socket is opened
    under the filter, and the exec'd CLI cannot retain the root bounding set.
    """
    return [
        SECCOMP_SETPRIV, "--seccomp-filter", str(SECCOMP_FILTER_PATH), "--no-new-privs",
        "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all",
        "--reuid", fpm_user, "--regid", fpm_group, "--init-groups", "--",
    ]


def _run_as_php_fpm(profile: StagingProfile, argv: list[str], *, cwd: Path,
                    timeout: float, maximum: int = 4096,
                    extra_env: Mapping[str, str] | None = None,
                    classify_failure: bool = False) -> bytes:
    """Run application-controlled PHP only as the fixed, unprivileged FPM identity."""
    _require(type(profile.php_fpm_uid) is int and profile.php_fpm_uid >= 0
             and type(profile.php_fpm_gid) is int and profile.php_fpm_gid >= 0,
             "php_fpm_identity_policy_invalid")
    home = profile.shared_storage_dir
    if os.geteuid() == 0:
        try:
            fpm_user = pwd.getpwuid(profile.php_fpm_uid).pw_name
            fpm_group = grp.getgrgid(profile.php_fpm_gid).gr_name
        except KeyError:
            raise DeployRefused("php_fpm_identity_unavailable") from None
        _require(bool(fpm_user) and bool(fpm_group), "php_fpm_identity_unavailable")
        if profile.test_only:
            # Synthetic tests only: no seccomp boundary exists outside production.
            prefix = ["/usr/sbin/runuser", "--user", fpm_user,
                      "--group", fpm_group, "--"]
            return _run_fixed([*prefix, *argv], cwd=cwd, timeout=timeout, maximum=maximum,
                              extra_env=extra_env, home=home, classify_failure=classify_failure)
        _verify_seccomp_launcher()
        prefix = _production_cli_prefix(fpm_user, fpm_group)
        # Shared www-data identity: application PHP started by root runs only as one
        # of the exact transient commands under the matching production CLI profile
        # (deploy: read-only runtime probe; build: offline cache builders). Never the
        # FPM profile and never unconfined.
        confinement = getattr(BOUND_ENVIRONMENT, "php_fpm_confinement", None)
        _require(profile.name == "production" and confinement is not None, "php_fpm_confinement_unbound")
        command = tuple(argv)
        if command in _deploy_cli_commands():
            cli_profile = _ENVIRONMENT_MODULE.DEPLOY_CLI_PROFILE
        elif command in _build_cli_commands():
            cli_profile = _ENVIRONMENT_MODULE.BUILD_CLI_PROFILE
        elif command in _phase2b_cli_commands():
            cli_profile = _ENVIRONMENT_MODULE.PHASE2B_CLI_PROFILE
        else:
            raise DeployRefused("deploy_cli_command_not_allowed")
        prefix += [SECCOMP_AA_EXEC, "-p", cli_profile, "--"]
        try:
            output = _run_fixed([*prefix, *argv], cwd=cwd, timeout=timeout, maximum=maximum,
                                extra_env=extra_env, home=home, classify_failure=classify_failure)
        except DeployRefused:
            _verify_php_fpm_confinement(profile, allow_transients=False)  # a confinement refusal takes precedence
            raise
        # No PHP/CLI descendant may survive any exact application command.
        _verify_php_fpm_confinement(profile, allow_transients=False)
        return output
    _require(os.geteuid() == profile.php_fpm_uid, "runtime_probe_identity_mismatch")
    return _run_fixed(argv, cwd=cwd, timeout=timeout, maximum=maximum,
                      extra_env=extra_env, home=home, classify_failure=classify_failure)


def _execute_exact_migration(profile: StagingProfile, release_path: Path, *,
                             migration: Mapping[str, str], database: str,
                             isolated: bool, operation: str, policy,
                             credential: Mapping[str, str] | None = None, bootstrap: bool = False) -> str:
    """Run one hash-pinned Laravel migration against one fixed-profile database.

    Isolated rehearsals use the dedicated production-phase2b-cli profile whose
    only database peer is the restore instance socket. Target migrations use the
    deploy-CLI profile's production-socket contract. The pinned trigger pair is
    refused on the target before any argv exists; it can only run on the
    isolated rehearsal schema under the transaction-scoped rehearsal account.
    """
    name = migration.get("name")
    digest = migration.get("sha256")
    _require(isinstance(name, str) and _TRANSACTION_MODULE.MIGRATION_RE.fullmatch(name) is not None
             and _sha(digest, SHA256_RE), "release_migration_identity_invalid")
    _require(operation in {"rehearsal", "target"}, "phase_b_migration_operation_invalid")
    _require(re.fullmatch(re.escape(DATABASE) + r"(?:_(?:restore|rehearsal)_[0-9a-f]{32})?", database)
             is not None, "phase_b_database_name_invalid")
    pinned_pair_names = {item[0] for item in _TRANSACTION_MODULE.PHASE2B_MIGRATIONS}
    if not isolated:
        _require(name not in pinned_pair_names, "phase2b_trigger_pair_target_refused")
        _require(credential is None, "phase2b_target_credential_override_refused")
    else:
        _require(operation == "rehearsal", "phase_b_migration_operation_invalid")
    migration_path = release_path / "database" / "migrations" / f"{name}.php"
    raw = _read_regular_nofollow(migration_path, max_bytes=4_000_000,
                                 expected_uid=profile.expected_owner_uid, expected_mode=0o644)
    _require(hashlib.sha256(raw).hexdigest() == digest, "release_migration_identity_mismatch")
    if isolated:
        database_policy = credential if credential is not None else policy.credentials["isolated"]
        script = _migration_runner_script(
            _ENVIRONMENT_MODULE.ISOLATED_DATABASE_SOCKET,
            re.escape(DATABASE) + r"_(?:restore|rehearsal)_[0-9a-f]{32}")
    else:
        database_policy = policy.credentials["target"]
        script = _migration_runner_script(
            _ENVIRONMENT_MODULE.PRODUCTION_DATABASE_SOCKET, re.escape(DATABASE))
    _require(set(database_policy) == {"username", "password"}, "phase_b_credentials_invalid")
    context = _ACTIVE_MIGRATION_CONTEXT
    _require(isinstance(context, dict) and type(context.get("epoch_ns")) is int
             and re.fullmatch(r"[0-9a-f]{32}", context.get("seed", "")) is not None,
             "migration_execution_context_unbound")
    import datetime
    seconds, nanos = divmod(context["epoch_ns"], 1_000_000_000)
    clock = datetime.datetime.fromtimestamp(seconds, datetime.timezone.utc).replace(
        microsecond=nanos // 1000).isoformat(timespec="microseconds")
    seed = hashlib.sha256((context["seed"] + ":" + name + ":" + digest).encode("ascii")).hexdigest()
    env = {
        "WPCG_MIGRATION_CLOCK": clock,
        "WPCG_MIGRATION_SEED": seed,
        "WPCG_MYSQL_DATABASE": database,
        "WPCG_MYSQL_USER": database_policy["username"],
        "WPCG_MYSQL_PASSWORD": database_policy["password"],
        "WPCG_MIGRATION_PATH": str(migration_path),
        "WPCG_RELEASE_PATH": str(release_path),
        **({"WPCG_BOOTSTRAP_LOCKED": "1"} if bootstrap else {}),
    }
    try:
        runner = "/usr/local/bin/php" if profile.test_only else PHP_BINARY
        output = _run_as_php_fpm(profile, [runner, "-r", script],
                                 cwd=release_path, timeout=900, maximum=16_384,
                                 extra_env=env, classify_failure=True)
        response = _strict_json(output.strip())
    except DeployRefused as error:
        failure = str(error)
        safe_failure = failure if re.fullmatch(r"[a-z0-9_]{1,96}", failure) else "command_failed"
        raise DeployRefused(f"phase_b_migration_{operation}_{name}_{safe_failure}") from None
    except ValueError:
        raise DeployRefused(f"phase_b_migration_{operation}_{name}_response_invalid") from None
    if response.get("exit_code") != 0:
        sqlstate = response.get("sqlstate")
        mysql_code = response.get("mysql_code")
        if (isinstance(sqlstate, str) and re.fullmatch(r"[A-Z0-9]{3,8}", sqlstate)
                and isinstance(mysql_code, str) and re.fullmatch(r"[0-9]{1,5}", mysql_code)):
            failure = f"mysql_errno_{mysql_code}_sqlstate_{sqlstate.lower()}"
        else:
            failure_class = response.get("failure_class")
            failure = failure_class if failure_class in {
                "query_exception", "php_error_exception", "php_parse_error", "php_engine_error",
                "pdo_exception", "invalid_argument_exception", "runtime_exception", "logic_exception",
                "php_exception"} else "migration_failed"
            exception_class = response.get("exception_class")
            if exception_class in {"query_exception", "container_resolution_exception", "cache_lock_timeout",
                                  "pdo_exception", "invalid_argument_exception", "runtime_exception",
                                  "logic_exception", "unexpected_value_exception", "generic_exception",
                                  "type_error", "file_not_found_exception", "php_error_exception",
                                  "bad_method_call_exception", "reflection_exception",
                                  "out_of_bounds_exception", "domain_exception", "framework_exception"}:
                failure = f"{failure}_{exception_class}"
            php_code = response.get("php_code")
            if php_code in {"file_open_failed", "permission_denied", "database_driver_missing",
                            "function_missing", "method_missing", "class_missing", "constant_missing",
                            "variable_missing", "undefined_array_key", "invalid_object_state",
                            "syntax_error", "database_exception", "cache_lock_failed",
                            "database_connection_refused", "application_key_missing",
                            "configuration_missing", "resource_missing", "dependency_missing",
                            "dependency_resolution_failed", "database_related", "container_related",
                            "cache_related", "filesystem_related", "unclassified"}:
                failure = f"{failure}_{php_code}"
            severity = response.get("php_severity")
            if failure_class == "php_error_exception" and type(severity) is int and 1 <= severity <= 8:
                failure = f"{failure}_severity_{severity}"
            php_file_class = response.get("php_file_class")
            if php_file_class in {"migration", "database_vendor", "console_vendor", "cache_vendor",
                                  "foundation_vendor", "symfony_vendor", "vendor", "bootstrap", "application"}:
                failure = f"{failure}_at_{php_file_class}"
            php_file_component = response.get("php_file_component")
            if php_file_component in {"cache_file_store", "cache_file_lock", "cache_lock",
                                      "cache_lock_timeout", "cache_manager", "cache_database_store",
                                      "cache_array_store", "cache_repository", "database_migrator",
                                      "console_command", "foundation_handle_exceptions",
                                      "foundation_exception_handler", "foundation_console_kernel",
                                      "foundation_application", "foundation_load_configuration",
                                      "foundation_register_providers", "foundation_boot_providers", "other"}:
                failure = f"{failure}_in_{php_file_component}"
            exception_type = response.get("exception_type")
            if isinstance(exception_type, str) and re.fullmatch(r"[a-z0-9_]{1,64}", exception_type):
                failure = f"{failure}_type_{exception_type}"
            php_file_name = response.get("php_file_name")
            if isinstance(php_file_name, str) and re.fullmatch(r"[a-z0-9_.-]{1,96}", php_file_name):
                failure = f"{failure}_file_{php_file_name}"
            php_line = response.get("php_line")
            if type(php_line) is int and 1 <= php_line <= 1_000_000:
                failure = f"{failure}_line_{php_line}"
        raise DeployRefused(f"phase_b_migration_{operation}_{name}_{failure}")
    receipt_material = json.dumps({
        "migration": name, "migration_sha256": digest, "database": database,
        "isolated": isolated, "exit_code": 0,
    }, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(receipt_material).hexdigest()


def _load_phase_b_policy(profile: StagingProfile):
    _require(profile.phase_b_policy_file is not None and profile.phase_b_policy_sha256 is not None,
             "phase_b_policy_unavailable")
    test_paths = profile.phase_b_test_only_paths if profile.test_only else None
    try:
        return load_execution_policy(
            profile.phase_b_policy_file, profile.phase_b_policy_sha256,
            expected_target_uuid_sha256=profile.mysql_server_uuid_sha256 or "",
            maintenance_file=profile.shared_storage_dir / "framework" / "down",
            test_only_paths=test_paths,
        )
    except TransactionRefused as error:
        raise DeployRefused(str(error)) from None


def _verify_phase_b_fences(profile: StagingProfile, policy) -> str:
    runner = None
    if profile.test_only and profile.phase_b_test_only_paths is not None:
        candidate = profile.phase_b_test_only_paths.get("command_runner")
        if candidate is not None:
            _require(callable(candidate), "phase_b_test_probe_invalid")
            runner = candidate
    try:
        return verify_background_fences(policy, **({"runner": runner} if runner else {}))
    except TransactionRefused as error:
        raise DeployRefused(str(error)) from None


def _create_maintenance_gate(profile: StagingProfile) -> tuple[Path, int, str]:
    path = profile.shared_storage_dir / "framework" / "down"
    parent = path.parent
    info = _lstat(parent, "phase_b_maintenance_directory_unavailable")
    _require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode),
             "phase_b_maintenance_directory_invalid")
    payload = json.dumps({
        "except": [], "redirect": None, "retry": None, "refresh": None,
        "status": 503, "template": None, "secret": None,
    }, sort_keys=True, separators=(",", ":")).encode("utf-8")
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o640)
    except FileExistsError:
        raise DeployRefused("phase_b_maintenance_gate_preexisting") from None
    except OSError:
        raise DeployRefused("phase_b_maintenance_gate_create_failed") from None
    try:
        os.fchown(fd, profile.expected_owner_uid, profile.php_fpm_gid)
        os.fchmod(fd, 0o640)
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(fd)
        file_info = os.fstat(fd)
        _require(stat.S_ISREG(file_info.st_mode) and file_info.st_uid == profile.expected_owner_uid
                 and file_info.st_gid == profile.php_fpm_gid
                 and stat.S_IMODE(file_info.st_mode) == 0o640,
                 "phase_b_maintenance_gate_metadata_invalid")
    except BaseException:
        os.close(fd)
        try:
            path.unlink()
        except OSError:
            pass
        raise
    os.close(fd)
    parent_fd = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)
    return path, file_info.st_ino, hashlib.sha256(payload).hexdigest()


def _ensure_maintenance_gate_closed(profile: StagingProfile) -> tuple[Path, int, str]:
    """Return an identity token for a verified closed gate, creating it if absent."""
    try:
        return _create_maintenance_gate(profile)
    except DeployRefused as error:
        if str(error) != "phase_b_maintenance_gate_preexisting":
            raise
    _verify_maintenance_gate_closed(profile)
    path = profile.shared_storage_dir / "framework" / "down"
    info = _lstat(path, "phase_b_maintenance_gate_missing")
    raw = _read_regular_nofollow(path, max_bytes=4096, expected_uid=profile.expected_owner_uid,
                                 expected_mode=0o640)
    return path, info.st_ino, hashlib.sha256(raw).hexdigest()


def _remove_maintenance_gate(profile: StagingProfile, token: tuple[Path, int, str]) -> None:
    path, inode, digest = token
    _require(path == profile.shared_storage_dir / "framework" / "down",
             "phase_b_maintenance_gate_identity_invalid")
    info = _lstat(path, "phase_b_maintenance_gate_missing")
    _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
             and info.st_uid == profile.expected_owner_uid and info.st_gid == profile.php_fpm_gid
             and stat.S_IMODE(info.st_mode) == 0o640 and info.st_ino == inode,
             "phase_b_maintenance_gate_metadata_invalid")
    raw = _read_regular_nofollow(path, max_bytes=4096, expected_uid=profile.expected_owner_uid,
                                 expected_mode=0o640)
    _require(hashlib.sha256(raw).hexdigest() == digest, "phase_b_maintenance_gate_content_mismatch")
    path.unlink()
    parent_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)


def _verify_maintenance_gate_closed(profile: StagingProfile) -> None:
    path = profile.shared_storage_dir / "framework" / "down"
    info = _lstat(path, "phase_b_maintenance_gate_missing")
    _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
             and info.st_uid == profile.expected_owner_uid and info.st_gid == profile.php_fpm_gid
             and stat.S_IMODE(info.st_mode) == 0o640,
             "phase_b_maintenance_gate_metadata_invalid")
    raw = _read_regular_nofollow(path, max_bytes=4096, expected_uid=profile.expected_owner_uid,
                                 expected_mode=0o640)
    try:
        value = _strict_json(raw)
    except ValueError:
        raise DeployRefused("phase_b_maintenance_gate_invalid") from None
    expected = json.dumps({
        "except": [], "redirect": None, "retry": None, "refresh": None,
        "status": 503, "template": None, "secret": None,
    }, sort_keys=True, separators=(",", ":")).encode("utf-8")
    _require(raw == expected and value.get("status") == 503 and value.get("except") == [],
             "phase_b_maintenance_gate_invalid")


def _phase2b_expected_definer(profile: StagingProfile) -> str:
    """Read the exact locked guard definer from the protected shared Laravel env."""
    raw = _read_regular_nofollow(profile.shared_env_file, max_bytes=1_000_000,
                                 expected_uid=profile.expected_owner_uid, expected_mode=0o640)
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeError:
        raise DeployRefused("phase2b_dba_definer_configuration_invalid") from None
    values = [line.split("=", 1)[1].strip().strip("\"'") for line in lines
              if line.startswith("DB_PHASE2B_TRIGGER_DEFINER=")]
    _require(len(values) == 1 and _TRANSACTION_MODULE._phase2b_expected_definer(values[0]),
             "phase2b_dba_definer_configuration_missing")
    return values[0]


def _require_phase2b_definer_distinct_from_target(expected_definer: str, target_username: object) -> None:
    """Prevent the runtime/migration account from being its own privileged trigger definer."""
    _require(isinstance(target_username, str) and target_username
             and "@" not in target_username and "\x00" not in target_username,
             "phase2b_target_identity_invalid")
    definer_user = expected_definer.split("@", 1)[0].casefold()
    _require(definer_user != target_username.casefold(), "phase2b_definer_matches_target_account")


_PHASE2B_JOURNAL_SCHEMA = 2
PHASE2B_DEFINER_VERIFIER_MIGRATION = "2026_11_15_000001_verify_phase2b_trigger_definers"
_PHASE2B_JOURNAL_STATES = ("PREPARED", "ACCOUNT_CREATED", "DEFINER_CREATED", "PAIR_APPLIED",
                           "VERIFIED", "CLEANED", "FAILED")
# Schema 2 records the single transaction-scoped account that is also the trigger definer.
# The old separate temporary-executor/definer pair was wrong: an implicit MySQL trigger
# definer is the account executing CREATE TRIGGER, so both must be one exact identity.
_PHASE2B_JOURNAL_KEYS = {
    "schema", "transaction_id", "state", "schema_name", "definer", "definer_user", "definer_host",
    "definer_created", "pair_applied", "cleanup_verified", "updated_at",
}
_PHASE2B_DEFINER_TABLES = ("deployment_transition_fences", "transition_v2_requests",
                           "transition_history_events")
_PHASE2B_TRIGGER_TABLES = ("transition_v2_requests", "transition_history_events")
_PHASE2B_TRIGGER_EVENTS = ("INSERT", "UPDATE", "DELETE")


@dataclass(frozen=True)
class Phase2BRehearsal:
    """The transaction-bound isolated rehearsal identity; the password is never persisted."""
    transaction_id: str
    schema_name: str
    definer: str
    definer_user: str
    definer_host: str
    password: str = field(repr=False)

    @property
    def credential(self) -> dict[str, str]:
        return {"username": self.definer_user, "password": self.password}


def _phase2b_journal_path(profile: StagingProfile, transaction_id: str) -> Path:
    _require(re.fullmatch(r"[0-9a-f]{32}", transaction_id) is not None, "transaction_id_invalid")
    return profile.state_dir / f"phase2b-rehearsal-{transaction_id}.json"


def _phase2b_rehearsal_account(transaction_id: str, expected_definer: str) -> tuple[str, str]:
    """The one exact account the helper creates and then runs the pair as."""
    _require(re.fullmatch(r"[0-9a-f]{32}", transaction_id) is not None, "transaction_id_invalid")
    user, host = expected_definer.split("@", 1)
    _require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", user) is not None,
             "phase2b_rehearsal_account_invalid")
    _require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,254}", host) is not None,
             "phase2b_rehearsal_account_invalid")
    return user, host


def _phase2b_admin_credential(policy) -> Mapping[str, str]:
    """The explicit, pre-provisioned isolated rehearsal administrator; never PHP-FPM's."""
    credential = policy.credentials.get("rehearsal_admin")
    _require(isinstance(credential, Mapping) and set(credential) == {"username", "password"}
             and all(isinstance(credential.get(key), str) and credential[key] for key in credential),
             "phase2b_rehearsal_admin_unavailable")
    _require(policy.restore_socket == _TRANSACTION_MODULE.PHASE2B_RESTORE_SOCKET,
             "phase2b_rehearsal_socket_unavailable")
    return credential


def _phase2b_isolated_credential(policy) -> Mapping[str, str]:
    """The existing isolated instance credential; it must authenticate over the socket."""
    credential = policy.credentials.get("isolated")
    _require(isinstance(credential, Mapping) and set(credential) == {"username", "password"}
             and all(isinstance(credential.get(key), str) and credential[key] for key in credential),
             "phase2b_isolated_credential_unavailable")
    _require(policy.restore_socket == _TRANSACTION_MODULE.PHASE2B_RESTORE_SOCKET,
             "phase2b_rehearsal_socket_unavailable")
    return credential


def _phase2b_sql_account(user: str, host: str) -> str:
    _require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", user) is not None,
             "phase2b_rehearsal_account_invalid")
    _require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,254}", host) is not None,
             "phase2b_rehearsal_account_invalid")
    return f"'{user}'@'{host}'"


def _phase2b_socket_query(policy, credential: Mapping[str, str], sql: str, *,
                          timeout: float = 30.0, maximum: int = 64_000) -> bytes:
    try:
        return _TRANSACTION_MODULE._mysql_socket_query(
            credential, policy.restore_socket, sql, timeout=timeout, maximum=maximum)
    except _TRANSACTION_MODULE.TransactionRefused as error:
        raise DeployRefused(str(error)) from None


def _phase2b_observed_identity(policy, credential: Mapping[str, str], *,
                               invalid: str) -> tuple[str, str, str]:
    raw = _phase2b_socket_query(
        policy, credential, "SELECT @@server_uuid, @@socket, CURRENT_USER();", maximum=4096)
    try:
        fields = raw.decode("utf-8", "strict").strip().split("\t")
    except UnicodeError:
        raise DeployRefused(invalid) from None
    _require(len(fields) == 3, invalid)
    return fields[0], fields[1], fields[2]


def _phase2b_check_identity(policy, credential: Mapping[str, str], *, expected_identity: str,
                            invalid: str, uuid_mismatch: str, socket_mismatch: str,
                            identity_mismatch: str) -> None:
    server_uuid, socket_path, current_user = _phase2b_observed_identity(
        policy, credential, invalid=invalid)
    _require(hashlib.sha256(server_uuid.encode("utf-8")).hexdigest() == policy.isolated_uuid_sha256,
             uuid_mismatch)
    _require(socket_path == policy.restore_socket, socket_mismatch)
    _require(current_user.casefold() == expected_identity.casefold(), identity_mismatch)


def _phase2b_socket_identity(policy) -> None:
    """Prove the exact socket, server UUID and admin ``user@localhost`` identity before any account."""
    admin = _phase2b_admin_credential(policy)
    _phase2b_check_identity(
        policy, admin, expected_identity=f"{admin['username']}@localhost",
        invalid="phase2b_rehearsal_identity_invalid",
        uuid_mismatch="phase2b_rehearsal_uuid_mismatch",
        socket_mismatch="phase2b_rehearsal_socket_mismatch",
        identity_mismatch="phase2b_rehearsal_identity_mismatch")


def _phase2b_isolated_identity(policy) -> None:
    """Prove the existing isolated credential is socket-authenticated as ``username@localhost``."""
    credential = _phase2b_isolated_credential(policy)
    _phase2b_check_identity(
        policy, credential, expected_identity=f"{credential['username']}@localhost",
        invalid="phase2b_isolated_identity_invalid",
        uuid_mismatch="phase2b_isolated_uuid_mismatch",
        socket_mismatch="phase2b_isolated_socket_mismatch",
        identity_mismatch="phase2b_isolated_identity_mismatch")


def _phase2b_journal_validate(journal: object, *, transaction_id: str, schema_name: str,
                              expected_definer: str) -> Mapping[str, object]:
    _require(isinstance(journal, Mapping) and set(journal) == _PHASE2B_JOURNAL_KEYS,
             "phase2b_rehearsal_journal_invalid")
    _require(journal.get("schema") == _PHASE2B_JOURNAL_SCHEMA
             and journal.get("transaction_id") == transaction_id
             and journal.get("schema_name") == schema_name
             and journal.get("state") in _PHASE2B_JOURNAL_STATES
             and journal.get("definer") == expected_definer
             and isinstance(journal.get("pair_applied"), int) and 0 <= journal["pair_applied"] <= 2
             and isinstance(journal.get("cleanup_verified"), bool)
             and isinstance(journal.get("definer_created"), bool)
             and isinstance(journal.get("definer_user"), str)
             and isinstance(journal.get("definer_host"), str),
             "phase2b_rehearsal_journal_invalid")
    expected_user, expected_host = _phase2b_rehearsal_account(transaction_id, expected_definer)
    _require(journal["definer_user"] == expected_user
             and journal["definer_host"] == expected_host,
             "phase2b_rehearsal_journal_identity_mismatch")
    return journal


def _read_phase2b_journal(profile: StagingProfile, transaction_id: str) -> Mapping[str, object] | None:
    path = _phase2b_journal_path(profile, transaction_id)
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError:
        raise DeployRefused("phase2b_rehearsal_journal_unavailable") from None
    _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
             and info.st_uid == profile.expected_owner_uid
             and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1,
             "phase2b_rehearsal_journal_metadata_invalid")
    raw = _read_regular_nofollow(path, max_bytes=16_384,
                                 expected_uid=profile.expected_owner_uid, expected_mode=0o600)
    try:
        journal = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise DeployRefused("phase2b_rehearsal_journal_invalid") from None
    return journal


def _write_phase2b_journal(profile: StagingProfile, transaction_id: str, *,
                           state: str, schema_name: str, expected_definer: str,
                           pair_applied: int, cleanup_verified: bool,
                           definer_created: bool) -> None:
    user, host = _phase2b_rehearsal_account(transaction_id, expected_definer)
    payload = {
        "schema": _PHASE2B_JOURNAL_SCHEMA, "transaction_id": transaction_id, "state": state,
        "schema_name": schema_name, "definer": expected_definer, "definer_user": user,
        "definer_host": host, "definer_created": definer_created,
        "pair_applied": pair_applied, "cleanup_verified": cleanup_verified,
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    path = _phase2b_journal_path(profile, transaction_id)
    raw = (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                     | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0), 0o600)
    except FileExistsError:
        info = os.lstat(path)
        _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                 and info.st_uid == profile.expected_owner_uid
                 and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1,
                 "phase2b_rehearsal_journal_metadata_invalid")
        fd = os.open(path, os.O_WRONLY | os.O_TRUNC
                     | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0))
    try:
        os.fchmod(fd, 0o600)
        os.write(fd, raw)
        os.fsync(fd)
    finally:
        os.close(fd)
    info = os.lstat(path)
    _require(stat.S_ISREG(info.st_mode) and info.st_uid == profile.expected_owner_uid
             and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1,
             "phase2b_rehearsal_journal_metadata_invalid")


def _phase2b_account_present(policy, user: str, host: str) -> bool:
    """Existence proof. The rehearsal_admin grant contract includes SELECT on mysql.user."""
    _require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", user) is not None,
             "phase2b_rehearsal_account_invalid")
    _require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,254}", host) is not None,
             "phase2b_rehearsal_account_invalid")
    raw = _phase2b_socket_query(
        policy, _phase2b_admin_credential(policy),
        "SELECT COUNT(*) FROM mysql.user WHERE User='" + user + "' AND Host='" + host + "';",
        maximum=64)
    try:
        value = raw.decode("ascii", "strict").strip()
        _require(value in {"0", "1"}, "phase2b_rehearsal_identity_invalid")
        return value == "1"
    except UnicodeError:
        raise DeployRefused("phase2b_rehearsal_identity_invalid") from None


_PHASE2B_RESTORE_DEFINER_SCHEMA = 1
# The locked stand-in created only so a trigger-bearing dump can be imported by
# the reviewed isolated administrator. Separate from the transaction journal:
# it can exist without any pair migration in the release.
_PHASE2B_RESTORE_DEFINER_KEYS = {
    "schema", "transaction_id", "definer", "schemas", "created", "cleanup_verified",
}


def _phase2b_restore_definer_path(profile: StagingProfile, transaction_id: str) -> Path:
    _require(re.fullmatch(r"[0-9a-f]{32}", transaction_id) is not None, "transaction_id_invalid")
    return profile.state_dir / f"phase2b-restore-definer-{transaction_id}.json"


def _write_phase2b_restore_definer(profile: StagingProfile, transaction_id: str, *,
                                   definer: str, schemas: tuple[str, ...], created: bool,
                                   cleanup_verified: bool) -> None:
    payload = {
        "schema": _PHASE2B_RESTORE_DEFINER_SCHEMA, "transaction_id": transaction_id,
        "definer": definer, "schemas": list(schemas), "created": created,
        "cleanup_verified": cleanup_verified,
    }
    path = _phase2b_restore_definer_path(profile, transaction_id)
    raw = (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                     | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0), 0o600)
    except FileExistsError:
        info = os.lstat(path)
        _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                 and info.st_uid == profile.expected_owner_uid
                 and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1,
                 "phase2b_restore_definer_metadata_invalid")
        fd = os.open(path, os.O_WRONLY | os.O_TRUNC
                     | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0))
    try:
        os.fchmod(fd, 0o600)
        os.write(fd, raw)
        os.fsync(fd)
    finally:
        os.close(fd)
    info = os.lstat(path)
    _require(stat.S_ISREG(info.st_mode) and info.st_uid == profile.expected_owner_uid
             and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1,
             "phase2b_restore_definer_metadata_invalid")


def _read_phase2b_restore_definer(profile: StagingProfile,
                                  transaction_id: str) -> Mapping[str, object] | None:
    path = _phase2b_restore_definer_path(profile, transaction_id)
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError:
        raise DeployRefused("phase2b_restore_definer_unavailable") from None
    _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
             and info.st_uid == profile.expected_owner_uid
             and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1,
             "phase2b_restore_definer_metadata_invalid")
    raw = _read_regular_nofollow(path, max_bytes=16_384,
                                 expected_uid=profile.expected_owner_uid, expected_mode=0o600)
    try:
        journal = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise DeployRefused("phase2b_restore_definer_journal_invalid") from None
    return journal


def _phase2b_restore_definer_validate(journal: object, *, transaction_id: str) -> Mapping[str, object]:
    _require(isinstance(journal, Mapping) and set(journal) == _PHASE2B_RESTORE_DEFINER_KEYS
             and journal.get("schema") == _PHASE2B_RESTORE_DEFINER_SCHEMA
             and journal.get("transaction_id") == transaction_id
             and isinstance(journal.get("definer"), str)
             and isinstance(journal.get("created"), bool)
             and isinstance(journal.get("cleanup_verified"), bool)
             and isinstance(journal.get("schemas"), list) and len(journal["schemas"]) == 2
             and all(isinstance(item, str)
                     and re.fullmatch(re.escape(DATABASE)
                                      + r"_(?:restore|rehearsal)_[0-9a-f]{32}", item) is not None
                     for item in journal["schemas"]),
             "phase2b_restore_definer_journal_invalid")
    user, host = _phase2b_rehearsal_account(transaction_id, journal["definer"])
    _require(journal["definer"] == f"{user}@{host}",
             "phase2b_restore_definer_journal_invalid")
    return journal


def _phase2b_journal_cleanup_view(journal: object, *, transaction_id: str) -> Mapping[str, object]:
    """Shape/identity validation for a journal read only during cleanup."""
    _require(isinstance(journal, Mapping) and set(journal) == _PHASE2B_JOURNAL_KEYS
             and journal.get("schema") == _PHASE2B_JOURNAL_SCHEMA
             and journal.get("transaction_id") == transaction_id
             and isinstance(journal.get("schema_name"), str)
             and re.fullmatch(re.escape(DATABASE) + r"_(?:restore|rehearsal)_[0-9a-f]{32}",
                              journal["schema_name"]) is not None
             and journal.get("state") in _PHASE2B_JOURNAL_STATES
             and isinstance(journal.get("definer"), str)
             and isinstance(journal.get("pair_applied"), int) and 0 <= journal["pair_applied"] <= 2
             and isinstance(journal.get("cleanup_verified"), bool)
             and isinstance(journal.get("definer_created"), bool),
             "phase2b_rehearsal_journal_invalid")
    user, host = _phase2b_rehearsal_account(transaction_id, journal["definer"])
    _require(journal.get("definer_user") == user and journal.get("definer_host") == host,
             "phase2b_rehearsal_journal_identity_mismatch")
    return journal


def _phase2b_definer_references(policy, definer: str) -> int:
    """Every object on the isolated instance that binds this account as definer."""
    _require(re.fullmatch(r"[^@\s]{1,64}@[^@\s]{1,255}", definer) is not None,
             "phase2b_rehearsal_account_invalid")
    escaped = definer.replace("'", "''")
    raw = _phase2b_socket_query(
        policy, _phase2b_admin_credential(policy),
        "SELECT (SELECT COUNT(*) FROM information_schema.TRIGGERS WHERE DEFINER='" + escaped + "')"
        " + (SELECT COUNT(*) FROM information_schema.ROUTINES WHERE DEFINER='" + escaped + "')"
        " + (SELECT COUNT(*) FROM information_schema.VIEWS WHERE DEFINER='" + escaped + "')"
        " + (SELECT COUNT(*) FROM information_schema.EVENTS WHERE DEFINER='" + escaped + "');",
        maximum=64)
    try:
        value = raw.decode("ascii", "strict").strip()
        _require(re.fullmatch(r"[0-9]{1,10}", value) is not None,
                 "phase2b_rehearsal_identity_invalid")
        return int(value)
    except UnicodeError:
        raise DeployRefused("phase2b_rehearsal_identity_invalid") from None


def _phase2b_drop_definer_account(policy, *, user: str, host: str, definer: str) -> None:
    """Drop exactly one verified account, after no object can still reference it.

    MySQL 8.4 refuses ``DROP USER`` with error 4006 while a trigger names the
    account as its definer. The caller removes the disposable schemas first;
    this function re-proves that no trigger, routine, view or event still does.
    """
    admin = _phase2b_admin_credential(policy)
    _require(_phase2b_definer_references(policy, definer) == 0,
             "phase2b_rehearsal_definer_still_referenced")
    wanted = "'" + user.replace("'", "") + "'"
    raw = _phase2b_socket_query(
        policy, admin,
        "SELECT ID FROM information_schema.PROCESSLIST WHERE USER = " + wanted
        + " AND ID <> CONNECTION_ID();")
    for line in raw.decode("utf-8", "strict").splitlines():
        _require(re.fullmatch(r"[1-9][0-9]{0,9}", line) is not None,
                 "phase2b_rehearsal_session_invalid")
        _phase2b_socket_query(policy, admin, f"KILL {line};", maximum=4096)
    _phase2b_socket_query(
        policy, admin,
        "DROP USER IF EXISTS " + _phase2b_sql_account(user, host) + ";", maximum=4096)
    _require(not _phase2b_account_present(policy, user, host),
             "phase2b_rehearsal_cleanup_unverified")


def _phase2b_revoke_definer(policy, *, user: str, host: str) -> None:
    """Remove SUPER and every schema grant after the guarded pair, then lock login."""
    admin = _phase2b_admin_credential(policy)
    account = _phase2b_sql_account(user, host)
    _phase2b_socket_query(
        policy, admin, "REVOKE ALL PRIVILEGES, GRANT OPTION FROM " + account + ";",
        maximum=4096)
    _phase2b_socket_query(policy, admin, "ALTER USER " + account + " ACCOUNT LOCK;",
                          maximum=4096)
    raw = _phase2b_socket_query(policy, admin, "SHOW GRANTS FOR " + account + ";", maximum=16_384)
    try:
        lines = [line.strip() for line in raw.decode("utf-8", "strict").splitlines()
                 if line.strip()]
    except UnicodeError:
        raise DeployRefused("phase2b_rehearsal_privileges_unrevoked") from None
    _require(len(lines) == 1
             and re.fullmatch(r"GRANT USAGE ON \*\.\* TO `[^`]+`@`[^`]+`", lines[0]) is not None,
             "phase2b_rehearsal_privileges_unrevoked")


def _phase2b_release_definer_accounts(profile: StagingProfile, policy, transaction_id: str, *,
                                      schemas: tuple[str, ...]) -> None:
    """After the schemas are gone, drop every account this transaction recorded."""
    if not profile.test_only:
        _verify_isolated_database_socket()
    _phase2b_socket_identity(policy)
    journal = _read_phase2b_journal(profile, transaction_id)
    if journal is not None:
        validated = _phase2b_journal_cleanup_view(journal, transaction_id=transaction_id)
        if validated["definer_created"]:
            user, host = _phase2b_rehearsal_account(transaction_id, validated["definer"])
            if validated["cleanup_verified"]:
                _require(not _phase2b_account_present(policy, user, host),
                         "phase2b_rehearsal_cleanup_unverified")
            else:
                _phase2b_drop_definer_account(
                    policy, user=user, host=host, definer=validated["definer"])
                _write_phase2b_journal(
                    profile, transaction_id, state="CLEANED",
                    schema_name=validated["schema_name"],
                    expected_definer=validated["definer"],
                    pair_applied=int(validated["pair_applied"]), cleanup_verified=True,
                    definer_created=True)
        else:
            user, host = _phase2b_rehearsal_account(transaction_id, validated["definer"])
            _require(not _phase2b_account_present(policy, user, host),
                     "phase2b_rehearsal_account_preexisting")
    restore = _read_phase2b_restore_definer(profile, transaction_id)
    if restore is not None:
        validated = _phase2b_restore_definer_validate(
            restore, transaction_id=transaction_id)
        _require(tuple(validated["schemas"]) == tuple(schemas),
                 "phase2b_restore_definer_journal_invalid")
        user, host = _phase2b_rehearsal_account(transaction_id, validated["definer"])
        if validated["created"]:
            if not validated["cleanup_verified"]:
                _phase2b_drop_definer_account(
                    policy, user=user, host=host, definer=validated["definer"])
            _require(not _phase2b_account_present(policy, user, host),
                     "phase2b_restore_definer_cleanup_unverified")
        else:
            _require(not _phase2b_account_present(policy, user, host),
                     "phase2b_restore_definer_preexisting")
        _phase2b_restore_definer_path(profile, transaction_id).unlink(missing_ok=True)


def _phase2b_close_isolated_environment(profile: StagingProfile, policy,
                                        transaction_id: str) -> None:
    """Drop the two disposable schemas first, then release recorded definers.

    This is the only correct order on MySQL 8.4: the imported and rehearsed
    triggers name the transaction definer, so ``DROP USER`` before the schema
    (or its triggers) returns 4006 and leaves a transaction-scoped SUPER
    account behind. If the schema drop fails the accounts are deliberately
    left untouched, the durable journal stays unverified, and the next run
    retries from this same pre-restore point.
    """
    schemas = tuple(_TRANSACTION_MODULE._database_name(role, transaction_id)
                    for role in ("restore", "rehearsal"))
    journal = _read_phase2b_journal(profile, transaction_id)
    restore = _read_phase2b_restore_definer(profile, transaction_id)
    _cleanup_isolated_databases_verified(profile, policy, transaction_id)
    if journal is not None or restore is not None:
        _phase2b_release_definer_accounts(profile, policy, transaction_id, schemas=schemas)


def _phase2b_require_admin_privileges(policy) -> None:
    """Prove the isolated administrator itself can define the dump's triggers.

    The same explicit capability check the reviewed bootstrap path uses: no
    temporary elevation of the isolated or target credential.
    """
    raw = _phase2b_socket_query(
        policy, _phase2b_admin_credential(policy),
        "SHOW GRANTS FOR CURRENT_USER();", maximum=16_384)
    try:
        text = raw.decode("ascii", "strict")
    except UnicodeError:
        raise DeployRefused("phase2b_restore_admin_privileges_unproven") from None
    privileges = set()
    for line in text.splitlines():
        match = re.match(r"^GRANT (.+) ON \*\.\* TO ", line)
        if match:
            privileges.update(part.strip() for part in match[1].split(","))
    _require(("ALL PRIVILEGES" in privileges or "SUPER" in privileges)
             and "SET_ANY_DEFINER" in privileges,
             "phase2b_restore_admin_privileges_unproven")


def _phase2b_target_has_triggers(policy) -> bool:
    try:
        return bool(_TRANSACTION_MODULE.database_trigger_inventory(
            policy, database=DATABASE))
    except _TRANSACTION_MODULE.TransactionRefused as error:
        raise DeployRefused(str(error)) from None


def _phase2b_restore_with_definer(profile: StagingProfile, policy, backup_path: Path,
                                  transaction_id: str, *, bootstrap: bool) -> tuple[str, str]:
    """Restore the dump; a trigger-bearing dump goes through the reviewed admin.

    The ordinary isolated credential never receives SUPER and
    ``log_bin_trust_function_creators`` stays OFF. As in the reviewed bootstrap
    path, a locked stand-in with the production definer's exact ``user@host`` is
    created for the import only, and it is dropped after the disposable schemas
    (and therefore the triggers) are gone.
    """
    if bootstrap or not _phase2b_target_has_triggers(policy):
        return restore_backup_to_isolated(policy, backup_path, transaction_id)
    admin = _phase2b_admin_credential(policy)
    definer = _phase2b_expected_definer(profile)
    user, host = _phase2b_rehearsal_account(transaction_id, definer)
    account = _phase2b_sql_account(user, host)
    role_users = {str(endpoint["username"]).casefold()
                  for name, endpoint in policy.credentials.items()
                  if name != "schema" and isinstance(endpoint, Mapping)}
    _require(user.casefold() not in role_users, "phase2b_restore_definer_identity_invalid")
    if not profile.test_only:
        _verify_isolated_database_socket()
    _phase2b_socket_identity(policy)
    _phase2b_require_admin_privileges(policy)
    schemas = tuple(_TRANSACTION_MODULE._database_name(role, transaction_id)
                    for role in ("restore", "rehearsal"))
    journal = _read_phase2b_restore_definer(profile, transaction_id)
    if journal is not None:
        validated = _phase2b_restore_definer_validate(journal, transaction_id=transaction_id)
        _require(tuple(validated["schemas"]) == schemas,
                 "phase2b_restore_definer_journal_invalid")
        # The pre-restore cleanup already removed the disposable schemas.
        _phase2b_release_definer_accounts(profile, policy, transaction_id, schemas=schemas)
    _require(not _phase2b_account_present(policy, user, host),
             "phase2b_restore_definer_preexisting")
    _write_phase2b_restore_definer(profile, transaction_id, definer=definer,
                                   schemas=schemas, created=False, cleanup_verified=False)
    _phase2b_socket_query(policy, admin, "CREATE USER " + account + " ACCOUNT LOCK;",
                          maximum=4096)
    _write_phase2b_restore_definer(profile, transaction_id, definer=definer,
                                   schemas=schemas, created=True, cleanup_verified=False)
    try:
        for database in schemas:
            _phase2b_socket_query(
                policy, admin,
                "GRANT SELECT, TRIGGER ON `" + database.replace("_", "\\_") + "`.* TO "
                + account + ";", maximum=4096)
        return restore_backup_to_isolated(
            policy, backup_path, transaction_id, import_credential=admin)
    except (DeployRefused, TransactionRefused):
        # The import may have created partial schemas; remove them before the
        # account, so a failed attempt cannot strand the stand-in.
        try:
            _phase2b_close_isolated_environment(profile, policy, transaction_id)
        except (DeployRefused, TransactionRefused):
            pass
        raise


def _phase2b_execution_identity(policy, rehearsal: Phase2BRehearsal) -> None:
    """Prove the generated credential authenticates as exactly the approved definer account."""
    _phase2b_check_identity(
        policy, rehearsal.credential, expected_identity=rehearsal.definer,
        invalid="phase2b_rehearsal_identity_invalid",
        uuid_mismatch="phase2b_rehearsal_uuid_mismatch",
        socket_mismatch="phase2b_rehearsal_socket_mismatch",
        identity_mismatch="phase2b_rehearsal_definer_identity_mismatch")


def _begin_phase2b_rehearsal(profile: StagingProfile, policy, *,
                             transaction_id: str, schema_name: str,
                             expected_definer: str) -> Phase2BRehearsal:
    """Create the one transaction-scoped definer account or recover/clean a stale run."""
    admin = _phase2b_admin_credential(policy)
    if not getattr(profile, "test_only", False):
        _verify_isolated_database_socket()
    _phase2b_socket_identity(policy)
    _phase2b_isolated_identity(policy)
    user, host = _phase2b_rehearsal_account(transaction_id, expected_definer)
    journal = _read_phase2b_journal(profile, transaction_id)
    pair_applied = 0
    if journal is not None:
        validated = _phase2b_journal_validate(
            journal, transaction_id=transaction_id, schema_name=schema_name,
            expected_definer=expected_definer)
        pair_applied = int(validated["pair_applied"])
        # The pre-restore cleanup (schemas first, then accounts) must already have
        # released exactly the account the dead run recorded as created. It is
        # never resumed in place and never dropped again here.
        _require(validated["cleanup_verified"] or not validated["definer_created"],
                 "phase2b_rehearsal_cleanup_unverified")
        _require(not _phase2b_account_present(policy, user, host),
                 "phase2b_rehearsal_account_unrecovered")
        pair_applied = 0  # the regenerated rehearsal schema starts from the restored base
    _require(not _phase2b_account_present(policy, user, host),
             "phase2b_rehearsal_account_preexisting")
    password = secrets.token_hex(24)
    schema_identifier = "`" + schema_name.replace("`", "") + "`"
    _require(re.fullmatch(re.escape(DATABASE) + r"_(?:restore|rehearsal)_[0-9a-f]{32}", schema_name)
             is not None, "phase2b_rehearsal_schema_invalid")
    # Journal intent before creating anything. A crash between this write and the
    # ACCOUNT_CREATED write leaves definer_created=false; if the account exists then,
    # recovery refuses it (`phase2b_rehearsal_account_preexisting`) instead of dropping
    # an account it cannot prove it created. That window is fail-closed manual recovery.
    _write_phase2b_journal(profile, transaction_id, state="PREPARED", schema_name=schema_name,
                           expected_definer=expected_definer, pair_applied=pair_applied,
                           cleanup_verified=False, definer_created=False)
    _phase2b_socket_query(
        policy, admin,
        "CREATE USER " + _phase2b_sql_account(user, host)
        + " IDENTIFIED BY '" + password + "';", maximum=4096)
    _write_phase2b_journal(profile, transaction_id, state="ACCOUNT_CREATED", schema_name=schema_name,
                           expected_definer=expected_definer, pair_applied=pair_applied,
                           cleanup_verified=False, definer_created=True)
    try:
        _phase2b_socket_query(
            policy, admin,
            "GRANT ALL PRIVILEGES ON " + schema_identifier + ".* TO "
            + _phase2b_sql_account(user, host) + ";", maximum=4096)
        # MySQL 8.4 with log_bin=ON and log_bin_trust_function_creators=OFF still returns
        # error 1419 for CREATE TRIGGER without SUPER. SUPER is granted on the dedicated
        # isolated instance only, for exactly this pair; immediately after the pair the
        # account is locked and every privilege revoked, and the account is dropped only
        # after both disposable schemas (and their triggers) are removed.
        _phase2b_socket_query(
            policy, admin,
            "GRANT SUPER ON *.* TO " + _phase2b_sql_account(user, host) + ";",
            maximum=4096)
        _write_phase2b_journal(profile, transaction_id, state="DEFINER_CREATED",
                               schema_name=schema_name, expected_definer=expected_definer,
                               pair_applied=pair_applied, cleanup_verified=False,
                               definer_created=True)
        rehearsal = Phase2BRehearsal(
            transaction_id=transaction_id, schema_name=schema_name, definer=expected_definer,
            definer_user=user, definer_host=host, password=password)
        # The pair must run as exactly this account; verify the generated credential
        # authenticates as DB_PHASE2B_TRIGGER_DEFINER before any migration starts.
        _phase2b_execution_identity(policy, rehearsal)
    except DeployRefused:
        try:
            _phase2b_close_isolated_environment(profile, policy, transaction_id)
        except DeployRefused:
            pass
        raise
    return rehearsal


def _finish_phase2b_rehearsal(profile: StagingProfile, policy, rehearsal: Phase2BRehearsal, *,
                              pair_applied: int, verified: bool) -> None:
    """Revoke elevation after the pair or fully release a failed rehearsal.

    After a successful pair the account keeps only USAGE and is locked, so the
    later migrations never run with SUPER; it is dropped after the disposable
    schemas are removed at the end of the run. A failed rehearsal rebuilds
    those schemas anyway, so it closes them first and then drops the account.
    """
    if verified:
        _write_phase2b_journal(profile, rehearsal.transaction_id, state="VERIFIED",
                               schema_name=rehearsal.schema_name,
                               expected_definer=rehearsal.definer,
                               pair_applied=pair_applied, cleanup_verified=False,
                               definer_created=True)
        _phase2b_revoke_definer(
            policy, user=rehearsal.definer_user, host=rehearsal.definer_host)
        return
    _write_phase2b_journal(profile, rehearsal.transaction_id, state="FAILED",
                           schema_name=rehearsal.schema_name,
                           expected_definer=rehearsal.definer,
                           pair_applied=pair_applied, cleanup_verified=False,
                           definer_created=True)
    try:
        _phase2b_close_isolated_environment(profile, policy, rehearsal.transaction_id)
    except DeployRefused:
        # The durable journal keeps cleanup_verified=false; the next run retries
        # from the pre-restore cleanup and refuses to continue before that.
        pass


def _verify_phase2b_rehearsal(policy, rehearsal: Phase2BRehearsal) -> list[dict[str, str]]:
    """The following definer verifier, reachable only against the isolated rehearsal schema."""
    raw = _phase2b_socket_query(
        policy, rehearsal.credential,
        "SELECT TRIGGER_NAME, EVENT_OBJECT_TABLE, EVENT_MANIPULATION, ACTION_TIMING, DEFINER "
        "FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA='"
        + rehearsal.schema_name.replace("'", "") + "' ORDER BY TRIGGER_NAME;")
    try:
        rows = [line.split("\t") for line in raw.decode("utf-8", "strict").splitlines()]
    except UnicodeError:
        raise DeployRefused("phase2b_rehearsal_verifier_invalid") from None
    expected = {
        f"{table}_immutable_{event.lower()}": (table, event)
        for table in _PHASE2B_TRIGGER_TABLES for event in _PHASE2B_TRIGGER_EVENTS
    }
    _require(len(rows) == len(expected), "phase2b_rehearsal_trigger_inventory_mismatch")
    inventory: list[dict[str, str]] = []
    seen: set[str] = set()
    for fields in rows:
        _require(len(fields) == 5, "phase2b_rehearsal_verifier_invalid")
        name, table, event, timing, definer = fields
        _require(name in expected and name not in seen, "phase2b_rehearsal_trigger_inventory_mismatch")
        _require(expected[name] == (table, event) and timing == "BEFORE",
                 "phase2b_rehearsal_trigger_inventory_mismatch")
        _require(definer.casefold() == rehearsal.definer.casefold(),
                 "phase2b_rehearsal_definer_mismatch")
        seen.add(name)
        inventory.append({"name": name, "definer": definer})
    _require(seen == set(expected), "phase2b_rehearsal_trigger_inventory_mismatch")
    return sorted(inventory, key=lambda item: item["name"])



def _consume_phase2b_dba_handoff(profile: StagingProfile, transaction, policy, *, bootstrap: bool = False) -> bool:
    """Read and consume the transaction-bound, root-owned DBA receipt if paused."""
    if transaction.state.get("state") != "DBA_HANDOFF_REQUIRED":
        return False
    receipt_path = profile.state_dir / f"phase2b-dba-receipt-{transaction.transaction_id}.json"
    try:
        receipt_info = _lstat(receipt_path, "phase2b_dba_receipt_missing_or_unprotected")
        _require(stat.S_ISREG(receipt_info.st_mode) and not stat.S_ISLNK(receipt_info.st_mode)
                 and receipt_info.st_uid == 0 and stat.S_IMODE(receipt_info.st_mode) == 0o400
                 and receipt_info.st_nlink == 1,
                 "phase2b_dba_receipt_missing_or_unprotected")
        receipt_raw = _read_regular_nofollow(
            receipt_path, max_bytes=64_000, expected_uid=0, expected_mode=0o400)
    except DeployRefused:
        raise DeployRefused("phase2b_dba_receipt_missing_or_unprotected") from None
    try:
        receipt = _strict_json(receipt_raw)
    except (UnicodeError, ValueError):
        raise DeployRefused("phase2b_dba_receipt_invalid") from None
    observed_snapshot = database_fingerprint(policy, database=DATABASE, isolated=False, **({"bootstrap": True} if bootstrap else {}))
    observed_target = {key: observed_snapshot[key] for key in (
        "schema_sha256", "ledger_sha256", "data_sha256", "migrations")}
    observed_triggers = _TRANSACTION_MODULE.database_trigger_inventory(policy, database=DATABASE)
    receipt_inventory = receipt.get("trigger_inventory") if isinstance(receipt, Mapping) else None
    normalized_receipt_inventory = ([{"name": item.get("name"), "definer": item.get("definer")}
        for item in receipt_inventory if isinstance(item, Mapping)]
        if isinstance(receipt_inventory, list) else None)
    _require(observed_triggers == normalized_receipt_inventory,
             "phase2b_dba_trigger_inventory_observation_mismatch")
    expected_definer = _phase2b_expected_definer(profile)
    _require_phase2b_definer_distinct_from_target(
        expected_definer, policy.credentials["target"].get("username"))
    try:
        transaction.resume_dba_handoff(
            receipt=receipt, observed=observed_target, trigger_inventory=receipt_inventory,
            source_sha256=(transaction.identity.application_sha if bootstrap else transaction.identity.previous_sha), expected_definer=expected_definer,
            expected_target_username=policy.credentials["target"]["username"],
        )
    except TransactionRefused as error:
        raise DeployRefused(str(error)) from None
    return True


def _prepare_phase_b_database(profile: StagingProfile, release_path: Path, *,
                              previous_sha: str, application_sha: str,
                              artifact_sha256: str, migrations: list[dict[str, str]], bootstrap: bool = False):
    """Back up, restore and rehearse, resuming only one exact durable transaction."""
    _require(isinstance(migrations, list) and migrations == sorted(migrations, key=lambda item: item["name"]),
             "release_migration_manifest_invalid")
    pinned_pair = tuple(_TRANSACTION_MODULE.PHASE2B_MIGRATIONS)
    by_name = {item["name"]: item["sha256"] for item in migrations}
    present = [name for name, _digest in pinned_pair if name in by_name]
    definer_verifier_pending = PHASE2B_DEFINER_VERIFIER_MIGRATION in by_name
    if present:
        names = [item["name"] for item in migrations]
        first_index = names.index(pinned_pair[0][0]) if pinned_pair[0][0] in names else -1
        _require(len(present) == 2 and first_index >= 0
                 and names[first_index:first_index + 2] == [item[0] for item in pinned_pair]
                 and all(by_name[name] == digest for name, digest in pinned_pair),
                 "phase2b_trigger_migration_pin_mismatch")
    policy = _load_phase_b_policy(profile)
    if present or definer_verifier_pending:
        # Validate before any earlier target DDL whenever the pair itself or its
        # forward verifier is in this release. The verifier-only case occurs
        # when the trigger pair was applied by a prior authorized DBA handoff.
        _require_phase2b_definer_distinct_from_target(
            _phase2b_expected_definer(profile), policy.credentials["target"].get("username"))
    _verify_phase_b_fences(profile, policy)
    if bootstrap:
        _require(policy.credentials.get("rehearsal_admin") is not None,
                 "phase2b_rehearsal_admin_unavailable")
        _require(policy.restore_socket == _TRANSACTION_MODULE.PHASE2B_RESTORE_SOCKET,
                 "phase2b_rehearsal_socket_unavailable")
        _verify_isolated_database_socket()
        _phase2b_isolated_identity(policy)
        _phase2b_socket_identity(policy)
    transaction = None
    owned_early_gate = None
    pending = None
    try:
        target_before = database_fingerprint(policy, database=DATABASE, isolated=False, **({"bootstrap": True} if bootstrap else {}))
        _require(target_before["mysql_uuid_sha256"] == profile.mysql_server_uuid_sha256,
                 "phase_b_target_identity_mismatch")
        migration_names = tuple(item["name"] for item in migrations)
        pending = DatabaseReleaseTransaction.find_unfinished_for_release(
            profile.state_dir, application_sha=application_sha, previous_sha=previous_sha,
            artifact_sha256=artifact_sha256, mysql_uuid_sha256=target_before["mysql_uuid_sha256"],
            migrations=migration_names,
        )
        if not migrations:
            # Own only a gate created in this attempt; pre-existing recovery
            # gates are never opened on a preparation error.
            try:
                owned_early_gate = _create_maintenance_gate(profile)
            except DeployRefused as error:
                if str(error) != "phase_b_maintenance_gate_preexisting":
                    raise
                _verify_maintenance_gate_closed(profile)
            target_before = database_fingerprint(policy, database=DATABASE, isolated=False, **({"bootstrap": True} if bootstrap else {}))
            _require(target_before["mysql_uuid_sha256"] == profile.mysql_server_uuid_sha256,
                     "phase_b_target_identity_mismatch")
        if pending is None:
            backup_path, backup_sha = create_database_backup(policy, application_sha=application_sha)
            identity = TransactionIdentity(
                application_sha=application_sha, previous_sha=previous_sha,
                artifact_sha256=artifact_sha256, backup_sha256=backup_sha,
                backup_filename=backup_path.name,
                mysql_uuid_sha256=target_before["mysql_uuid_sha256"], migrations=migration_names,
            )
            previous_state = None
        else:
            identity, previous_state = pending
            _require(previous_state.get("state") != "RECOVERY_REQUIRED",
                     "phase_b_manual_recovery_required")
            backup_path = policy.backup_directory / identity.backup_filename
            backup_sha, _backup_size = _verify_backup_sql(
                backup_path, expected_uid=0, expected_mode=0o600)
            _require(backup_sha == identity.backup_sha256,
                     "phase_b_pinned_backup_identity_mismatch")
        transaction = DatabaseReleaseTransaction(profile.state_dir, identity)
        transaction.__enter__()
        state = transaction.state
        global _ACTIVE_MIGRATION_CONTEXT
        _ACTIVE_MIGRATION_CONTEXT = dict(state["evidence"]["MIGRATION_EXECUTION_CONTEXT"])
        _require(state.get("state") != "RECOVERY_REQUIRED", "phase_b_manual_recovery_required")
        _require(state.get("state") in {
            "PREPARED", "BACKUP_VERIFIED", "RESTORE_REHEARSAL_VERIFIED",
            "MIGRATION_REHEARSAL_VERIFIED", "FENCES_CLOSED", "DBA_HANDOFF_REQUIRED", "MIGRATING",
            "MIGRATIONS_VERIFIED",
        }, "phase_b_transaction_state_requires_recovery")
        # Rebuild only the two transaction-named schemas on the pinned isolated
        # MySQL instance. This recovers process death during restore or rehearsal.
        # Schema drop precedes any recorded definer drop: a trigger still bound
        # to the definer makes MySQL refuse DROP USER with 4006.
        _phase2b_close_isolated_environment(profile, policy, transaction.transaction_id)
        # Revalidate immediately before mysqldump import creates schemas and data.
        if not profile.test_only:
            _verify_isolated_database_socket()
            _phase2b_isolated_identity(policy)
        restore_name, rehearsal_name = _phase2b_restore_with_definer(
            profile, policy, backup_path, transaction.transaction_id, bootstrap=bootstrap)
        restored = database_fingerprint(policy, database=restore_name, isolated=True, **({"bootstrap": True} if bootstrap else {}))
        rehearsal_base = database_fingerprint(policy, database=rehearsal_name, isolated=True, **({"bootstrap": True} if bootstrap else {}))
        target_may_have_changed = transaction.state["state"] in {
            "FENCES_CLOSED", "DBA_HANDOFF_REQUIRED", "MIGRATING", "MIGRATIONS_VERIFIED",
        }
        if not target_may_have_changed and target_before["schema_sha256"] != restored["schema_sha256"]:
            components = target_before.get("schema_components", {})
            restored_components = restored.get("schema_components", {})
            differing = [name for name in ("tables", "columns", "indexes", "foreign_keys", "triggers")
                         if components.get(name) != restored_components.get(name)]
            suffix = "_".join(differing) if differing else "unknown_component"
            raise DeployRefused(f"phase_b_restore_target_schema_mismatch_{suffix}")
        if not target_may_have_changed:
            _require(target_before["ledger_sha256"] == restored["ledger_sha256"],
                     "phase_b_restore_target_ledger_mismatch")
            _require(target_before["data_sha256"] == restored["data_sha256"],
                     "phase_b_restore_target_data_mismatch")
        _require(restored["schema_sha256"] == rehearsal_base["schema_sha256"],
                 "phase_b_restore_rehearsal_schema_mismatch")
        _require(restored["ledger_sha256"] == rehearsal_base["ledger_sha256"],
                 "phase_b_restore_rehearsal_ledger_mismatch")
        _require(restored["data_sha256"] == rehearsal_base["data_sha256"],
                 "phase_b_restore_rehearsal_data_mismatch")
        if "BACKUP_VERIFIED" in state["evidence"]:
            _require(state["evidence"]["BACKUP_VERIFIED"].get("backup_sha256") == backup_sha,
                     "phase_b_backup_journal_mismatch")
        elif state["state"] == "PREPARED":
            transaction.advance("BACKUP_VERIFIED", {"backup_sha256": backup_sha})
        state = transaction.state
        if "RESTORE_REHEARSAL_VERIFIED" in state["evidence"]:
            checkpoint = state["evidence"]["RESTORE_REHEARSAL_VERIFIED"]
            _require(checkpoint.get("backup_sha256") == backup_sha
                     and checkpoint.get("restored_schema_sha256") == restored["schema_sha256"]
                     and checkpoint.get("restored_ledger_sha256") == restored["ledger_sha256"]
                     and checkpoint.get("restored_data_sha256") == restored["data_sha256"]
                     and checkpoint.get("restore_mysql_uuid_sha256") == restored["mysql_uuid_sha256"]
                     and (target_may_have_changed
                          or (checkpoint.get("target_schema_sha256") == target_before["schema_sha256"]
                              and checkpoint.get("target_ledger_sha256") == target_before["ledger_sha256"]
                              and checkpoint.get("target_data_sha256") == target_before["data_sha256"]))
                     and restore_receipt_sha256({key: checkpoint[key] for key in checkpoint
                                                 if key != "restore_receipt_sha256"})
                     == checkpoint.get("restore_receipt_sha256"),
                     "phase_b_restore_journal_mismatch")
            restore_receipt = checkpoint["restore_receipt_sha256"]
        elif state["state"] == "BACKUP_VERIFIED":
            checkpoint = {
                "backup_sha256": backup_sha,
                "target_schema_sha256": target_before["schema_sha256"],
                "target_ledger_sha256": target_before["ledger_sha256"],
                "target_data_sha256": target_before["data_sha256"],
                "restored_schema_sha256": restored["schema_sha256"],
                "restored_ledger_sha256": restored["ledger_sha256"],
                "restored_data_sha256": restored["data_sha256"],
                "restore_mysql_uuid_sha256": restored["mysql_uuid_sha256"],
            }
            restore_receipt = restore_receipt_sha256(checkpoint)
            checkpoint["restore_receipt_sha256"] = restore_receipt
            transaction.advance("RESTORE_REHEARSAL_VERIFIED", checkpoint)
        else:
            raise DeployRefused("phase_b_restore_checkpoint_missing")
        expected_after: dict[str, dict[str, str]] = {}
        rehearsal_parts = []
        current = rehearsal_base
        pinned_pair_names = {item[0] for item in pinned_pair}
        rehearsal = None
        pair_applied = 0
        if present:
            _require(policy.credentials.get("rehearsal_admin") is not None,
                     "phase2b_rehearsal_admin_unavailable")
            _require(policy.restore_socket == _TRANSACTION_MODULE.PHASE2B_RESTORE_SOCKET,
                     "phase2b_rehearsal_socket_unavailable")
            rehearsal = _begin_phase2b_rehearsal(
                profile, policy, transaction_id=transaction.transaction_id,
                schema_name=rehearsal_name, expected_definer=_phase2b_expected_definer(profile))
        try:
            for migration in migrations:
                name = migration["name"]
                _require(name not in current["migrations"],
                         "phase_b_migration_already_applied_in_baseline")
                credential = (rehearsal.credential
                              if rehearsal is not None and name in pinned_pair_names else None)
                command_receipt = _execute_exact_migration(
                    profile, release_path, migration=migration, database=rehearsal_name,
                    isolated=True, operation="rehearsal", policy=policy, credential=credential, **({"bootstrap": True} if bootstrap else {}),
                )
                after = database_fingerprint(policy, database=rehearsal_name, isolated=True, **({"bootstrap": True} if bootstrap else {}))
                _require(name in after["migrations"]
                         and len(after["migrations"]) == len(current["migrations"]) + 1,
                         "phase_b_migration_rehearsal_postcondition_failed")
                expected_after[name] = {
                    "schema_sha256": after["schema_sha256"],
                    "ledger_sha256": after["ledger_sha256"],
                    "data_sha256": after["data_sha256"],
                }
                rehearsal_parts.append({"migration": name, "migration_sha256": migration["sha256"],
                                        "command_receipt_sha256": command_receipt,
                                        "schema_sha256": after["schema_sha256"],
                                        "ledger_sha256": after["ledger_sha256"],
                                        "data_sha256": after["data_sha256"]})
                current = after
                if rehearsal is not None and name in pinned_pair_names:
                    pair_applied += 1
                    _write_phase2b_journal(
                        profile, transaction.transaction_id, state="PAIR_APPLIED",
                        schema_name=rehearsal_name, expected_definer=rehearsal.definer,
                        pair_applied=pair_applied, cleanup_verified=False,
                        definer_created=True)
                    if pair_applied == len(pinned_pair):
                        # The following definer verifier runs only after the exact pair,
                        # only against the isolated rehearsal schema, before cleanup.
                        if not profile.test_only:
                            _verify_isolated_database_socket()
                            _phase2b_execution_identity(policy, rehearsal)
                        _verify_phase2b_rehearsal(policy, rehearsal)
                        _finish_phase2b_rehearsal(
                            profile, policy, rehearsal, pair_applied=pair_applied, verified=True)
                        rehearsal = None
        finally:
            if rehearsal is not None:
                # Fail-closed: a failed cleanup leaves the durable journal and refuses
                # the release; it is never silently skipped or reported as verified.
                _finish_phase2b_rehearsal(
                    profile, policy, rehearsal, pair_applied=pair_applied, verified=False)
        _require(not present or pair_applied == len(pinned_pair),
                 "phase2b_rehearsal_pair_incomplete")
        rehearsal_receipt = hashlib.sha256(json.dumps({
            "transaction_id": transaction.transaction_id,
            "backup_sha256": backup_sha, "migrations": rehearsal_parts,
        }, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        state = transaction.state
        if "MIGRATION_REHEARSAL_VERIFIED" in state["evidence"]:
            _require(state["evidence"]["MIGRATION_REHEARSAL_VERIFIED"].get(
                "migration_rehearsal_receipt_sha256") == rehearsal_receipt,
                "phase_b_migration_rehearsal_journal_mismatch")
        elif state["state"] == "RESTORE_REHEARSAL_VERIFIED":
            transaction.advance("MIGRATION_REHEARSAL_VERIFIED", {
                "migration_rehearsal_receipt_sha256": rehearsal_receipt,
            })
        state = transaction.state
        if state["state"] == "MIGRATION_REHEARSAL_VERIFIED":
            gate = _ensure_maintenance_gate_closed(profile)
            fences_sha256 = _verify_phase_b_fences(profile, policy)
            current_fence_receipt = hashlib.sha256((fences_sha256 + gate[2]).encode("ascii")).hexdigest()
            transaction.advance("FENCES_CLOSED", {"fence_receipt_sha256": current_fence_receipt})
        elif state["state"] in {"FENCES_CLOSED", "DBA_HANDOFF_REQUIRED", "MIGRATING", "MIGRATIONS_VERIFIED"}:
            gate = _ensure_maintenance_gate_closed(profile)
            fences_sha256 = _verify_phase_b_fences(profile, policy)
            current_fence_receipt = hashlib.sha256((fences_sha256 + gate[2]).encode("ascii")).hexdigest()
            recorded = state["evidence"].get("FENCES_CLOSED", {}).get("fence_receipt_sha256")
            _require(recorded == current_fence_receipt, "phase_b_fence_journal_mismatch")
        else:
            gate = None
        return {
            "transaction": transaction, "policy": policy, "backup_path": backup_path,
            "backup_sha256": backup_sha, "restore_name": restore_name,
            "rehearsal_name": rehearsal_name, "expected_after": expected_after,
            "restore_receipt_sha256": restore_receipt,
            "migration_rehearsal_receipt_sha256": rehearsal_receipt,
            "target_before": target_before, "maintenance_gate": gate,
        }
    except DeployRefused:
        if transaction is not None:
            transaction.__exit__(None, None, None)
        raise
    except TransactionRefused as error:
        if transaction is not None:
            transaction.__exit__(None, None, None)
        raise DeployRefused(str(error)) from None
    except Exception:
        if transaction is not None:
            transaction.__exit__(None, None, None)
        raise DeployRefused("phase_b_preparation_failed") from None
    finally:
        # Before creating a journal no target operation has run. Restore only
        # our exact gate token; a journal or previous transaction keeps it shut.
        if transaction is None and pending is None and owned_early_gate is not None:
            _remove_maintenance_gate(profile, owned_early_gate)


# A drifted or invalidated target can never become retryable by retrying: recovery is required.
_NO_DDL_NON_RETRYABLE = re.compile(
    r"empty_migration_database_changed|phase_b_restore_target_(?:schema|ledger|data)_mismatch(?:_[a-z_]+)?")


def _phase_b_requires_stop(phase_b, database_mutation_started: bool) -> bool:
    """A migration-bearing journal that has not mutated the target stays resumable (as in 2.1.35);
    only a started mutation or a no-DDL journal is handled by the stop path."""
    if database_mutation_started:
        return True
    return phase_b is not None and not phase_b["transaction"].identity.migrations


def _stop_after_database_mutation(profile: StagingProfile, *, phase_b,
                                  application_sha: str, previous_sha: str | None,
                                  artifact_sha256: str, reason_code: str,
                                  activated: bool = False) -> DeploymentResult:
    """Keep the release fenced after any uncertain target-database mutation."""
    try:
        _ensure_maintenance_gate_closed(profile)
    except Exception:
        return DeploymentResult("FAIL", "phase_b_fence_reassertion_failed", application_sha,
                                previous_sha, artifact_sha256)
    retryable_no_ddl = False
    try:
        if phase_b is not None:
            transaction = phase_b["transaction"]
            state = transaction.state["state"]
            if state == "ACCEPTANCE_VERIFIED":
                durable = _successful_receipt(profile, application_sha, artifact_sha256)
                receipt_backed = (durable is not None
                                  and durable[0].get("database_changed") is bool(transaction.identity.migrations)
                                  and durable[0].get("database_transaction_id") == transaction.transaction_id)
            else:
                receipt_backed = False
            retryable_no_ddl = (not transaction.identity.migrations and not activated
                                and state in {"FENCES_CLOSED", "MIGRATIONS_VERIFIED"}
                                and _NO_DDL_NON_RETRYABLE.fullmatch(reason_code) is None)
            if (state not in {"COMPLETE", "RECOVERY_REQUIRED"}
                    and not receipt_backed and not retryable_no_ddl):
                transaction.mark_recovery_required(reason_code)
    except Exception:
        return DeploymentResult("FAIL", "phase_b_journal_recovery_mark_failed", application_sha,
                                previous_sha, artifact_sha256)
    if retryable_no_ddl:
        return DeploymentResult("HOLD", "phase_b_retryable", application_sha,
                                previous_sha, artifact_sha256)
    return DeploymentResult("HOLD", "phase_b_recovery_required", application_sha,
                            previous_sha, artifact_sha256)


_CACHE_ENTRIES = frozenset({".gitignore", "config.php", "packages.php", "services.php"})


def _cache_directory_fd(cache: Path) -> int:
    try:
        fd = os.open(cache, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
                     | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        raise DeployRefused("bootstrap_cache_unavailable") from None
    return fd


def _seal_cache_directory(profile: StagingProfile, cache: Path, *, mode: int) -> None:
    """Make the cache directory root-owned through a no-follow descriptor; 0700 forbids further changes."""
    fd = _cache_directory_fd(cache)
    try:
        _require(stat.S_ISDIR(os.fstat(fd).st_mode), "bootstrap_cache_metadata_invalid")
        os.fchmod(fd, 0o700)  # first: no www-data write or traversal from here on
        os.fchown(fd, profile.expected_owner_uid, 0)
        os.fchmod(fd, mode)
        os.fsync(fd)
    except DeployRefused:
        raise
    except OSError:
        raise DeployRefused("bootstrap_cache_publish_failed") from None
    finally:
        os.close(fd)


def _verify_cache_entries(profile: StagingProfile, cache: Path, *, required: frozenset) -> None:
    """Exactly the expected regular, single-link entries; never a symlink, device or extra file."""
    try:
        entries = set(os.listdir(cache))
    except OSError:
        raise DeployRefused("bootstrap_cache_unavailable") from None
    _require(required <= entries <= _CACHE_ENTRIES, "bootstrap_cache_unexpected_entry")
    for name in entries:
        info = _lstat(cache / name, "bootstrap_cache_unexpected_entry")
        _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "bootstrap_cache_unexpected_entry")
    gitignore = _lstat(cache / ".gitignore", "bootstrap_cache_unexpected_entry")
    _require(gitignore.st_uid == profile.expected_owner_uid and gitignore.st_gid == 0
             and stat.S_IMODE(gitignore.st_mode) == 0o644, "release_bootstrap_cache_metadata_invalid")


def _seal_generated_cache_file(path: Path, *, generated_uids: set, owner_uid: int, owner_gid: int,
                               mode: int, reason: str) -> None:
    """Re-own one generated file through an O_NOFOLLOW descriptor (never a path-following chown)."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
                     | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        raise DeployRefused(reason) from None
    try:
        info = os.fstat(fd)
        _require(stat.S_ISREG(info.st_mode) and info.st_uid in generated_uids and info.st_nlink == 1
                 and info.st_size > 0, reason)
        os.fchown(fd, owner_uid, owner_gid)
        os.fchmod(fd, mode)
        os.fsync(fd)
    except DeployRefused:
        raise
    except OSError:
        raise DeployRefused(reason) from None
    finally:
        os.close(fd)


def _verify_generated_bootstrap_caches(profile: StagingProfile, release_path: Path) -> None:
    if not profile.build_application_bootstrap:
        return
    cache = release_path / "bootstrap/cache"
    cache_info = _lstat(cache, "bootstrap_cache_unavailable")
    _require(stat.S_ISDIR(cache_info.st_mode) and cache_info.st_uid == profile.expected_owner_uid
             and cache_info.st_gid == 0 and stat.S_IMODE(cache_info.st_mode) == 0o755,
             "bootstrap_cache_metadata_invalid")
    _verify_cache_entries(profile, cache, required=_CACHE_ENTRIES)
    for name in ("packages.php", "services.php"):
        info = _lstat(cache / name, "bootstrap_package_cache_missing")
        _require(stat.S_ISREG(info.st_mode) and info.st_uid == profile.expected_owner_uid
                 and info.st_gid == 0 and stat.S_IMODE(info.st_mode) == 0o644,
                 "bootstrap_package_cache_metadata_invalid")
    config_info = _lstat(cache / "config.php", "bootstrap_config_cache_missing")
    _require(stat.S_ISREG(config_info.st_mode) and config_info.st_uid == profile.expected_owner_uid
             and config_info.st_gid == profile.php_fpm_gid and stat.S_IMODE(config_info.st_mode) == 0o640,
             "bootstrap_config_cache_metadata_invalid")


def _prepare_package_discovery_cache(profile: StagingProfile, release_path: Path) -> None:
    """Build Laravel package manifests before rehearsal, then restore immutable cache metadata."""
    if not profile.build_application_bootstrap:
        return
    php = "/usr/local/bin/php" if profile.test_only else PHP_BINARY
    cache = release_path / "bootstrap/cache"
    cache_info = _lstat(cache, "bootstrap_cache_unavailable")
    _require(stat.S_ISDIR(cache_info.st_mode) and cache_info.st_uid == profile.expected_owner_uid
             and stat.S_IMODE(cache_info.st_mode) == 0o755, "bootstrap_cache_metadata_invalid")
    try:
        os.chown(cache, profile.php_fpm_uid, profile.php_fpm_gid, follow_symlinks=False)
        os.chmod(cache, 0o2750)
        _run_as_php_fpm(profile, [php, "artisan", "package:discover", "--ansi", "--no-interaction"],
                        cwd=release_path, timeout=60, maximum=8192)
    except OSError:
        raise DeployRefused("bootstrap_package_cache_publish_failed") from None
    finally:
        # Seal before inspecting anything www-data could have written.
        _seal_cache_directory(profile, cache, mode=0o700)
    _verify_cache_entries(profile, cache, required=frozenset({".gitignore", "packages.php", "services.php"}))
    for name in ("packages.php", "services.php"):
        _seal_generated_cache_file(cache / name, generated_uids={profile.php_fpm_uid},
                                   owner_uid=profile.expected_owner_uid, owner_gid=0, mode=0o644,
                                   reason="bootstrap_package_cache_metadata_invalid")
    _seal_cache_directory(profile, cache, mode=0o755)
    for name in ("packages.php", "services.php"):
        info = _lstat(cache / name, "bootstrap_package_cache_missing")
        _require(stat.S_ISREG(info.st_mode) and info.st_uid == profile.expected_owner_uid
                 and info.st_gid == 0 and stat.S_IMODE(info.st_mode) == 0o644,
                 "bootstrap_package_cache_metadata_invalid")


def _prepare_application_bootstrap(profile: StagingProfile, release_path: Path) -> None:
    if not profile.build_application_bootstrap:
        return
    php = "/usr/local/bin/php" if profile.test_only else PHP_BINARY
    cache = release_path / "bootstrap/cache"
    cache_info = _lstat(cache, "bootstrap_cache_unavailable")
    _require(stat.S_ISDIR(cache_info.st_mode) and cache_info.st_uid == profile.expected_owner_uid
             and stat.S_IMODE(cache_info.st_mode) == 0o755, "bootstrap_cache_metadata_invalid")
    try:
        os.chown(cache, profile.php_fpm_uid, profile.php_fpm_gid, follow_symlinks=False)
        os.chmod(cache, 0o2750)
    except OSError:
        raise DeployRefused("bootstrap_cache_publish_failed") from None
    try:
        _run_as_php_fpm(profile, [php, "artisan", "package:discover", "--ansi", "--no-interaction"],
                        cwd=release_path, timeout=60, maximum=8192)
        _run_as_php_fpm(profile, [php, "artisan", "config:cache", "--no-interaction"],
                        cwd=release_path, timeout=60, maximum=8192)
    finally:
        # Seal before inspecting anything www-data could have written (symlinks, extra files).
        _seal_cache_directory(profile, cache, mode=0o700)
    _verify_cache_entries(profile, cache, required=_CACHE_ENTRIES)
    for name in ("packages.php", "services.php"):
        _seal_generated_cache_file(cache / name, generated_uids={profile.php_fpm_uid, profile.expected_owner_uid},
                                   owner_uid=profile.expected_owner_uid, owner_gid=0, mode=0o644,
                                   reason="bootstrap_package_cache_metadata_invalid")
    _seal_generated_cache_file(cache / "config.php", generated_uids={profile.php_fpm_uid},
                               owner_uid=profile.expected_owner_uid, owner_gid=profile.php_fpm_gid, mode=0o640,
                               reason="bootstrap_config_cache_metadata_invalid")
    _seal_cache_directory(profile, cache, mode=0o755)
    _verify_generated_bootstrap_caches(profile, release_path)


def _verify_runtime(profile: StagingProfile, active_path: Path, *, bootstrap_policy=None) -> Mapping[str, object]:
    if profile.test_only:
        if profile.verify_test_database and os.environ.get("WPCG_PHP_MYSQL_E2E") == "1":
            expected_uuid_hash = profile.mysql_server_uuid_sha256
            _require(_sha(expected_uuid_hash, SHA256_RE), "database_identity_policy_missing")
            probe = (
                "$pdo=new PDO(sprintf('mysql:host=%s;port=3306;dbname=%s;charset=utf8mb4',"
                "getenv('WPCG_MYSQL_HOST'),getenv('WPCG_MYSQL_DATABASE')),getenv('WPCG_MYSQL_USER'),"
                "getenv('WPCG_MYSQL_PASSWORD'),[PDO::ATTR_ERRMODE=>PDO::ERRMODE_EXCEPTION,PDO::ATTR_TIMEOUT=>3]);"
                "$r=$pdo->query('SELECT DATABASE() AS db,VERSION() AS version,@@server_uuid AS uuid')->fetch(PDO::FETCH_ASSOC);"
                "echo json_encode(['db'=>$r['db'],'version'=>$r['version'],'uuid_sha256'=>hash('sha256',$r['uuid'])]);"
            )
            env = {key: os.environ.get(key, "") for key in
                   ("WPCG_MYSQL_HOST", "WPCG_MYSQL_DATABASE", "WPCG_MYSQL_USER", "WPCG_MYSQL_PASSWORD")}
            raw = _run_fixed(["/usr/local/bin/php", "-r", probe], cwd=active_path,
                             timeout=10, maximum=2048, extra_env=env)
            try:
                observed = json.loads(raw.decode("utf-8"))
            except (UnicodeError, ValueError):
                raise DeployRefused("database_identity_probe_invalid") from None
            _require(isinstance(observed, dict) and observed.get("db") == DATABASE
                     and isinstance(observed.get("version"), str)
                     and observed["version"].startswith(f"{MYSQL_VERSION}.")
                     and observed.get("uuid_sha256") == expected_uuid_hash,
                     "database_identity_mismatch")
            return {"php": f"{PHP_VERSION}-test", "mysql": MYSQL_VERSION, "database": DATABASE}
        return {"php": f"{PHP_VERSION}-test", "mysql": f"{MYSQL_VERSION}-test", "database": DATABASE}
    php_version = _run_fixed([PHP_BINARY, "-r", "echo PHP_VERSION;"], maximum=128).decode("ascii")
    _require(php_version.startswith(f"{PHP_VERSION}."), "php_runtime_version_mismatch")
    _run_fixed(["/bin/systemctl", "is-active", "--quiet", PHP_FPM_UNIT])
    _run_fixed(["/usr/sbin/nginx", "-t"], timeout=15)
    nginx_dump = _run_fixed(["/usr/sbin/nginx", "-T"], timeout=15, maximum=2_000_000)
    if bootstrap_policy is None:
        _verify_environment_nginx_route(nginx_dump, hostname=APPLICATION_HOST, socket_path=EXPECTED_FPM_SOCKET)
    else:
        _bootstrap_verify_nginx(profile, active_path, bootstrap_policy, nginx_dump)
    socket_path = _policy_database_socket()
    _verify_database_socket(profile)
    php_probe = _runtime_probe_script(socket_path)
    raw = _run_as_php_fpm(profile, [PHP_BINARY, "-r", php_probe],
                          cwd=active_path, timeout=20, maximum=4096)
    try:
        result = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise DeployRefused("database_identity_probe_invalid") from None
    _verify_marketing_environment(profile, result)
    version = result.get("version") if isinstance(result, dict) else None
    _require(isinstance(result, dict) and result.get("database") == DATABASE
             and isinstance(version, str) and version.startswith(f"{MYSQL_VERSION}.")
             and _sha(profile.mysql_server_uuid_sha256, SHA256_RE)
             and result.get("uuid_sha256") == profile.mysql_server_uuid_sha256,
             "database_identity_mismatch")
    # Unix socket only: the exact policy socket, never TCP and never another instance.
    _require(result.get("connection_status") == UNIX_SOCKET_CONNECTION_STATUS,
             "database_connection_not_unix_socket")
    _require(result.get("server_socket") == socket_path, "database_socket_mismatch")
    return {"php": PHP_VERSION, "mysql": ".".join(version.split(".")[:2]), "database": DATABASE}


def _reload_php_fpm(profile: StagingProfile) -> None:
    if not profile.test_only:
        _run_fixed(["/bin/systemctl", "reload", PHP_FPM_UNIT], timeout=20)


def _open_transfer_directory(profile: StagingProfile) -> int:
    """Open the deploy-owned incoming directory once and pin its identity."""
    _verify_directory_chain(profile.incoming_dir.parent, owner_uid=profile.expected_owner_uid, exact_mode=0o755)
    before = _lstat(profile.incoming_dir, "incoming_directory_unavailable")
    _require(stat.S_ISDIR(before.st_mode) and not stat.S_ISLNK(before.st_mode)
             and before.st_uid == profile.transfer_uid and stat.S_IMODE(before.st_mode) == 0o700,
             "incoming_directory_metadata_invalid")
    try:
        fd = os.open(profile.incoming_dir, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
                     | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        raise DeployRefused("incoming_directory_unavailable") from None
    opened = os.fstat(fd)
    if (opened.st_dev != before.st_dev or opened.st_ino != before.st_ino or opened.st_uid != profile.transfer_uid
            or stat.S_IMODE(opened.st_mode) != 0o700 or not stat.S_ISDIR(opened.st_mode)):
        os.close(fd)
        raise DeployRefused("incoming_directory_changed_during_open")
    return fd


def _copy_transfer_input(profile: StagingProfile, name: str, destination: Path, *,
                         expected_sha256: str, application_sha: str) -> None:
    """Copy one untrusted deploy-owned transfer file into the root-owned inbox.

    The transfer identity can write its own files at any time, so the bytes
    used are exactly the bytes hashed while streaming them into a root-owned
    private file; any metadata change during the read refuses. The source is
    never executed, imported, linked or renamed.
    """
    _require(re.fullmatch(r"[0-9a-f]{40}\.tar", name) is not None, "transfer_input_name_invalid")
    _verify_directory_chain(profile.inbox_dir, owner_uid=profile.expected_owner_uid, exact_mode=0o755)
    dir_fd = _open_transfer_directory(profile)
    source_fd = None
    temporary = profile.inbox_dir / f".stage-{application_sha}-{os.getpid()}-{time.monotonic_ns()}"
    created = False
    try:
        _require(len(os.listdir(dir_fd)) <= MAX_TRANSFER_DIRECTORY_ENTRIES, "incoming_directory_crowded")
        try:
            before = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
        except FileNotFoundError:
            raise DeployRefused("transfer_input_missing") from None
        except OSError:
            raise DeployRefused("transfer_input_unavailable") from None
        _require(stat.S_ISREG(before.st_mode), "transfer_input_not_regular")
        _require(before.st_uid == profile.transfer_uid, "transfer_input_owner_invalid")
        _require(stat.S_IMODE(before.st_mode) == 0o600, "transfer_input_mode_invalid")
        _require(before.st_nlink == 1, "transfer_input_link_count_invalid")
        _require(0 < before.st_size <= MAX_ARCHIVE_BYTES, "transfer_input_size_invalid")
        try:
            source_fd = os.open(name, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
                                | getattr(os, "O_CLOEXEC", 0), dir_fd=dir_fd)
        except OSError:
            raise DeployRefused("transfer_input_changed_during_open") from None
        opened = os.fstat(source_fd)
        _require(stat.S_ISREG(opened.st_mode) and opened.st_dev == before.st_dev
                 and opened.st_ino == before.st_ino and opened.st_uid == before.st_uid
                 and opened.st_mode == before.st_mode and opened.st_size == before.st_size
                 and opened.st_nlink == 1, "transfer_input_changed_during_open")
        target_fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
                            | getattr(os, "O_CLOEXEC", 0), 0o600)
        created = True
        digest = hashlib.sha256()
        copied = 0
        with os.fdopen(target_fd, "wb", closefd=True) as output:
            while True:
                chunk = os.read(source_fd, 1024 * 1024)
                if not chunk:
                    break
                copied += len(chunk)
                _require(copied <= opened.st_size, "transfer_input_changed_during_read")
                digest.update(chunk)
                output.write(chunk)
            output.flush()
            os.fsync(output.fileno())
        after = os.fstat(source_fd)
        _require(copied == opened.st_size and after.st_size == opened.st_size
                 and after.st_mtime_ns == opened.st_mtime_ns and after.st_ctime_ns == opened.st_ctime_ns
                 and after.st_ino == opened.st_ino and after.st_nlink == 1,
                 "transfer_input_changed_during_read")
        _require(digest.hexdigest() == expected_sha256, "artifact_hash_mismatch")
        _require(hashlib.sha256(_read_regular_nofollow(
            temporary, max_bytes=MAX_ARCHIVE_BYTES, expected_uid=profile.expected_owner_uid,
            expected_mode=0o600)).hexdigest() == expected_sha256, "artifact_copy_verification_failed")
        try:
            os.link(temporary, destination, follow_symlinks=False)
        except FileExistsError:
            raise DeployRefused("staged_artifact_already_exists") from None
        inbox_fd = os.open(profile.inbox_dir, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(inbox_fd)
        finally:
            os.close(inbox_fd)
    finally:
        if source_fd is not None:
            os.close(source_fd)
        os.close(dir_fd)
        if created:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass


def _read_host_text(path: Path, *, maximum: int, reason: str) -> str:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
                     | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        raise DeployRefused(reason) from None
    try:
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(maximum + 1)
    except OSError:
        raise DeployRefused(reason) from None
    finally:
        os.close(fd)
    _require(len(raw) <= maximum, reason)
    try:
        return raw.decode("utf-8")
    except UnicodeError:
        raise DeployRefused(reason) from None


def _observe_confinement_file(path: Path) -> Mapping[str, object] | None:
    try:
        before = os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError:
        raise DeployRefused("confinement_file_unavailable") from None
    parents_trusted = True
    cursor = Path("/")
    for component in path.parts[1:-1]:
        cursor /= component
        try:
            info = os.lstat(cursor)
        except OSError:
            parents_trusted = False
            break
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0
                or stat.S_IMODE(info.st_mode) & 0o022):
            parents_trusted = False
    record = {"sha256": "", "uid": before.st_uid, "gid": before.st_gid,
              "mode": stat.S_IMODE(before.st_mode), "type": "regular" if stat.S_ISREG(before.st_mode) else "other",
              "nlink": before.st_nlink, "parents_trusted": parents_trusted}
    if not stat.S_ISREG(before.st_mode):
        return record
    _require(before.st_size <= MAX_CONFINEMENT_FILE_BYTES, "confinement_file_size_invalid")
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
                     | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        raise DeployRefused("confinement_file_unavailable") from None
    try:
        opened = os.fstat(fd)
        _require(stat.S_ISREG(opened.st_mode) and opened.st_dev == before.st_dev
                 and opened.st_ino == before.st_ino and opened.st_size == before.st_size,
                 "confinement_file_changed_during_read")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(MAX_CONFINEMENT_FILE_BYTES + 1)
        _require(len(raw) == opened.st_size, "confinement_file_changed_during_read")
        record.update(uid=opened.st_uid, gid=opened.st_gid, mode=stat.S_IMODE(opened.st_mode),
                      nlink=opened.st_nlink, sha256=hashlib.sha256(raw).hexdigest())
        return record
    finally:
        os.close(fd)


def _systemd_properties(unit: str) -> Mapping[str, str]:
    raw = _run_fixed(["/bin/systemctl", "show", "--no-pager",
                      "--property=Id,LoadState,ActiveState,MainPID,AppArmorProfile", "--", unit],
                     timeout=10, maximum=8192)
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeError:
        raise DeployRefused("confinement_service_properties_invalid") from None
    properties: dict[str, str] = {}
    for line in lines:
        if not line:
            continue
        _require("=" in line, "confinement_service_properties_invalid")
        key, value = line.split("=", 1)
        _require(key not in properties, "confinement_service_properties_invalid")
        properties[key] = value
    _require(set(properties) == {"Id", "LoadState", "ActiveState", "MainPID", "AppArmorProfile"}
             and properties["Id"] == unit, "confinement_service_properties_invalid")
    return properties


class _PeerGone(Exception):
    """The PID was proven absent from /proc: the process exited during the scan."""


class _PeerUnreadable(Exception):
    """A live PID could not be read or parsed; carries a fixed reason code."""


_PEER_UNIT_RE = re.compile(r"/system\.slice/([A-Za-z0-9@._:-]+\.service)(?:/.*)?\Z")
_STAT_RE = re.compile(rb"\A([0-9]+) \((.{0,64})\) ([A-Za-z]) (.*)\Z", re.S)


def _read_proc_bytes(path: Path, *, maximum: int) -> bytes:
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0))
    try:
        chunks = []
        total = 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            if total > maximum:
                raise _PeerUnreadable("peer_record_too_large")
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def _proc_stat(pid: int) -> tuple[str, int, int]:
    """Return (state, ppid, starttime) from /proc/<pid>/stat."""
    raw = _read_proc_bytes(CONFINEMENT_PROC_ROOT / str(pid) / "stat", maximum=4096)
    match = _STAT_RE.fullmatch(raw.rstrip(b"\n"))
    if match is None or int(match.group(1)) != pid:
        raise _PeerUnreadable("peer_stat_unparsable")
    # Field 3 is state; the remainder starts at field 4 (ppid); starttime is field 22.
    rest = match.group(4).split()
    if len(rest) < 19 or not rest[0].isdigit() or not rest[18].isdigit():
        raise _PeerUnreadable("peer_stat_unparsable")
    return match.group(3).decode("ascii"), int(rest[0]), int(rest[18])


def _settle_failure(pid: int, starttime: int | None, reason: str) -> None:
    """Raise _PeerGone only when /proc/<pid> is really gone; a live or reused PID never is."""
    try:
        os.lstat(CONFINEMENT_PROC_ROOT / str(pid))
    except FileNotFoundError:
        raise _PeerGone() from None
    except OSError:
        raise _PeerUnreadable("peer_unreadable") from None
    if starttime is not None:
        try:
            _state, _ppid, current = _proc_stat(pid)
        except FileNotFoundError:
            raise _PeerGone() from None
        except (OSError, _PeerUnreadable):
            raise _PeerUnreadable(reason) from None
        if current != starttime:
            raise _PeerUnreadable("peer_pid_reused")
    raise _PeerUnreadable(reason)


def _id_line(status: str, key: str) -> list[int]:
    for line in status.splitlines():
        if line.startswith(f"{key}:"):
            values = line.split(":", 1)[1].split()
            if len(values) != 4 or not all(value.isdigit() for value in values):
                raise _PeerUnreadable("peer_status_unparsable")
            return [int(value) for value in values]
    raise _PeerUnreadable("peer_status_unparsable")


def _groups_line(status: str) -> list[int]:
    for line in status.splitlines():
        if line.startswith("Groups:"):
            values = line.split(":", 1)[1].split()
            if not all(value.isdigit() for value in values):
                raise _PeerUnreadable("peer_status_unparsable")
            return [int(value) for value in values]
    raise _PeerUnreadable("peer_status_unparsable")


def _status_int(status: str, key: str, reason: str) -> int:
    for line in status.splitlines():
        if line.startswith(f"{key}:"):
            value = line.split(":", 1)[1].strip()
            if value.isdigit():
                return int(value)
            break
    raise _PeerUnreadable(reason)


def _zombie_leader_has_live_threads(pid: int, status: str) -> bool:
    """A zombie thread-group leader may still have live worker threads and descriptors."""
    base = CONFINEMENT_PROC_ROOT / str(pid)
    task_root = base / "task"
    try:
        tids = sorted(int(name) for name in os.listdir(task_root) if name.isdigit())
    except OSError:
        raise _PeerUnreadable("peer_thread_group_unreadable") from None
    if not tids or _status_int(status, "Threads", "peer_status_unparsable") != len(tids):
        raise _PeerUnreadable("peer_thread_set_unstable")
    for tid in tids:
        try:
            raw = _read_proc_bytes(task_root / str(tid) / "stat", maximum=4096)
        except (OSError, _PeerUnreadable):
            raise _PeerUnreadable("peer_thread_group_unreadable") from None
        match = _STAT_RE.fullmatch(raw.rstrip(b"\n"))
        if match is None or int(match.group(1)) != tid:
            raise _PeerUnreadable("peer_thread_group_unreadable")
        if match.group(3) not in {b"Z", b"X"}:
            return True
    try:
        final_tids = sorted(int(name) for name in os.listdir(task_root) if name.isdigit())
        final_status = _read_proc_bytes(base / "status", maximum=65536).decode("utf-8")
    except (OSError, UnicodeError):
        raise _PeerUnreadable("peer_thread_group_unreadable") from None
    if final_tids != tids or _status_int(final_status, "Threads", "peer_status_unparsable") != len(tids):
        raise _PeerUnreadable("peer_thread_set_unstable")
    return False


def _peer_label(pid: int) -> str:
    base = CONFINEMENT_PROC_ROOT / str(pid) / "attr"
    try:
        raw = _read_proc_bytes(base / "apparmor" / "current", maximum=4096)
    except FileNotFoundError:
        if not os.path.lexists(CONFINEMENT_PROC_ROOT / str(pid)):
            raise
        raw = _read_proc_bytes(base / "current", maximum=4096)
    return raw.decode("utf-8").strip("\x00\n ")


def _inventory_pid(pid: int, service_units: frozenset[str] = frozenset()) -> Mapping[str, object] | None:
    """Read one PID. Include every shared-UID peer and each bound service-cgroup member."""
    starttime = None
    try:
        state, ppid, starttime = _proc_stat(pid)
        status = _read_proc_bytes(CONFINEMENT_PROC_ROOT / str(pid) / "status", maximum=65536).decode("utf-8")
        uids, gids = _id_line(status, "Uid"), _id_line(status, "Gid")
        groups = _groups_line(status)
        base = CONFINEMENT_PROC_ROOT / str(pid)
        cgroup_text = _read_proc_bytes(base / "cgroup", maximum=65536).decode("utf-8")
        unified = [line[3:] for line in cgroup_text.splitlines() if line.startswith("0::")]
        if len(unified) != 1:
            raise _PeerUnreadable("peer_cgroup_unparsable")
        unit_match = _PEER_UNIT_RE.fullmatch(unified[0])
        unit = unit_match.group(1) if unit_match else ""
        shared_uid = 33 in uids or 33 in gids or 33 in groups
        service_member = unit in service_units
        if not shared_uid and not service_member:
            return None
        if state in {"Z", "X"}:
            if _zombie_leader_has_live_threads(pid, status):
                raise _PeerUnreadable("peer_zombie_leader_has_live_threads")
            return None  # all threads are dead; no code can run or hold descriptors
        comm = _read_proc_bytes(base / "comm", maximum=256).decode("utf-8", "replace").rstrip("\n")
        cmdline = _read_proc_bytes(base / "cmdline", maximum=1_000_000)
        exe = os.readlink(base / "exe")
        label = _peer_label(pid)
        fds = []
        names = os.listdir(base / "fd")
        if len(names) > 4096:
            raise _PeerUnreadable("peer_descriptor_table_too_large")
        for name in names:
            try:
                fds.append(os.readlink(base / "fd" / name))
            except FileNotFoundError:
                if not os.path.lexists(base):
                    raise
                continue  # that descriptor was closed meanwhile; the process is still checked below
        _end_state, _end_ppid, end_starttime = _proc_stat(pid)
    except _PeerUnreadable as error:
        _settle_failure(pid, starttime, str(error))
        raise AssertionError("unreachable")  # pragma: no cover
    except (OSError, UnicodeError, ValueError):
        _settle_failure(pid, starttime, "peer_unreadable")
        raise AssertionError("unreachable")  # pragma: no cover
    if end_starttime != starttime:
        raise _PeerUnreadable("peer_pid_reused")
    argv = cmdline.split(b"\x00")
    return {"pid": pid, "starttime": starttime, "uids": uids, "gids": gids, "groups": groups, "ppid": ppid, "state": state,
            "comm": comm, "exe": exe, "argv0": argv[0].decode("utf-8", "replace")[:256] if argv else "",
            "cmdline_sha256": hashlib.sha256(cmdline).hexdigest(), "cgroup": unified[0],
            "unit": unit_match.group(1) if unit_match else "", "label": label, "fds": sorted(fds)}


def _service_cgroup_pids(services: Mapping) -> tuple[dict[str, set[int]], list[str]]:
    """Read every process list under each bound service cgroup, including child cgroups."""
    result: dict[str, set[int]] = {}
    reasons: list[str] = []
    service_roles_by_unit = {binding.unit: role for role, binding in _ENVIRONMENT_MODULE.CONFINEMENT_SERVICES.items()}
    for unit in _ENVIRONMENT_MODULE.INVENTORY_SERVICE_UNITS:
        role = service_roles_by_unit.get(unit)
        base = CONFINEMENT_CGROUP_ROOT / "system.slice" / unit
        if role is None:
            # Negative sentinel: absence is allowed, but if the unit is active its
            # cgroup must be readable and every member will be rejected as unmapped.
            sentinel_state = _systemd_unit_state(unit)
            active = sentinel_state["load_state"] == "loaded" and sentinel_state["active_state"] == "active"
        else:
            active = services[role]["active_state"] == "active"
        if not base.is_dir():
            result[unit] = set()
            if active:
                reasons.append("service_cgroup_unavailable")
            continue
        members: set[int] = set()
        try:
            paths = [base / "cgroup.procs"]
            for current, dirs, _files in os.walk(base, followlinks=False):
                dirs[:] = [name for name in dirs if not (Path(current) / name).is_symlink()]
                child = Path(current) / "cgroup.procs"
                if child not in paths:
                    paths.append(child)
            for path in paths:
                try:
                    info = os.lstat(path)
                except FileNotFoundError:
                    continue
                if not stat.S_ISREG(info.st_mode):
                    reasons.append("service_cgroup_file_invalid")
                    continue
                raw = _read_proc_bytes(path, maximum=1_000_000).decode("ascii")
                for value in raw.split():
                    if not value.isdigit() or int(value) <= 1:
                        reasons.append("service_cgroup_pid_invalid")
                    else:
                        members.add(int(value))
        except (OSError, UnicodeError, _PeerUnreadable):
            reasons.append("service_cgroup_unreadable")
        result[unit] = members
    return result, reasons


def _inventory_identity(processes: Mapping[int, Mapping[str, object]]) -> tuple:
    return tuple((pid, record["starttime"], tuple(record["uids"]), tuple(record["gids"]),
                  tuple(record["groups"]), record["cgroup"], record["unit"], record["label"], record["exe"])
                 for pid, record in sorted(processes.items()))


def _inventory_confinement_processes(services: Mapping) -> tuple[Mapping[str, object], Mapping[str, object]]:
    """Two consecutive full, stable scans of all UID/GID-33 peers and bound service cgroups."""
    service_units = frozenset(_ENVIRONMENT_MODULE.INVENTORY_SERVICE_UNITS)
    last_records: dict[int, Mapping[str, object]] = {}
    last_cgroups: dict[str, set[int]] = {}
    previous_identity = None
    previous_cgroups = None
    previous_pid_set = None
    reasons: list[str] = []
    sticky_reasons: set[str] = set()
    stable = False
    for _pass in range(3):
        current: dict[int, Mapping[str, object]] = {}
        pass_reasons: list[str] = []
        try:
            listing = sorted(int(entry) for entry in os.listdir(CONFINEMENT_PROC_ROOT) if entry.isdigit())
        except OSError:
            raise DeployRefused("confinement_process_table_unavailable") from None
        cgroups, cgroup_reasons = _service_cgroup_pids(services)
        pass_reasons.extend(cgroup_reasons)
        pid_set = set(listing) | set().union(*cgroups.values())
        for pid in sorted(pid_set):
            try:
                record = _inventory_pid(pid, service_units)
            except _PeerGone:
                if any(pid in members for members in cgroups.values()):
                    pass_reasons.append("service_cgroup_member_missing")
                continue
            except _PeerUnreadable as error:
                pass_reasons.append(str(error))
                if str(error) == "peer_pid_reused":
                    sticky_reasons.add("peer_pid_reused")
                continue
            if record is not None:
                current[pid] = record
        for unit, pids in cgroups.items():
            for pid in pids:
                record = current.get(pid)
                if record is None or record["unit"] != unit:
                    pass_reasons.append("service_cgroup_membership_mismatch")
        for pid, record in current.items():
            if record["unit"] in service_units and pid not in cgroups.get(record["unit"], set()):
                pass_reasons.append("service_cgroup_membership_mismatch")
        identity = _inventory_identity(current)
        cgroup_identity = tuple((unit, tuple(sorted(pids))) for unit, pids in sorted(cgroups.items()))
        if (not pass_reasons and identity == previous_identity and cgroup_identity == previous_cgroups
                and pid_set == previous_pid_set):
            last_records, last_cgroups, stable, reasons = current, cgroups, True, []
            break
        last_records, last_cgroups = current, cgroups
        previous_identity, previous_cgroups, previous_pid_set = identity, cgroup_identity, pid_set
        reasons = pass_reasons or ["peer_set_unstable"]
    reasons = sorted(set(reasons) | sticky_reasons)
    if not stable and not reasons:
        reasons.append("peer_set_unstable")
    uid_peers = [record for record in last_records.values()
                 if 33 in record["uids"] or 33 in record["gids"] or 33 in record["groups"]]
    service_members = [record for record in last_records.values() if record["unit"] in service_units]
    report = lambda processes: {"complete": stable and not reasons,
                                "incomplete_reasons": sorted(set(reasons)),
                                "processes": sorted(processes, key=lambda item: item["pid"])}
    return report(uid_peers), report(service_members)


def _cron_entries_for_www_data(text: str) -> int:
    count = 0
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or re.match(r"[A-Za-z_][A-Za-z0-9_]*\s*=", line):
            continue
        fields = line.split()
        user = fields[1] if fields[0].startswith("@") and len(fields) > 2 else fields[5] if len(fields) > 6 else None
        if user is None or user in {"www-data", "33"}:
            count += 1  # unparseable lines are counted, so they can never be pinned
    return count


def _observe_www_data_scheduled_jobs() -> Mapping[str, object]:
    """Shim-free model evidence: www-data crontab, system cron lines and at jobs (all must be absent)."""
    complete = True
    try:
        os.lstat(CONFINEMENT_CRONTAB)
        crontab_present = True
    except FileNotFoundError:
        crontab_present = False
    except OSError:
        crontab_present, complete = False, False
    entries = 0
    try:
        sources = [CONFINEMENT_SYSTEM_CRONTAB] + sorted(
            CONFINEMENT_CRON_D / name for name in os.listdir(CONFINEMENT_CRON_D))
    except FileNotFoundError:
        sources = [CONFINEMENT_SYSTEM_CRONTAB]
    except OSError:
        sources, complete = [], False
    for source in sources:
        try:
            entries += _cron_entries_for_www_data(_read_proc_bytes(source, maximum=1_000_000).decode("utf-8"))
        except FileNotFoundError:
            continue
        except (OSError, UnicodeError, _PeerUnreadable):
            complete = False
    at_jobs = 0
    try:
        names = os.listdir(CONFINEMENT_AT_SPOOL)
    except FileNotFoundError:
        names = []
    except OSError:
        names, complete = [], False
    for name in names:
        if name == ".SEQ":
            continue  # at's sequence counter, owned by daemon
        try:
            info = os.lstat(CONFINEMENT_AT_SPOOL / name)
        except FileNotFoundError:
            continue
        except OSError:
            complete = False
            continue
        if info.st_uid == 33 or info.st_gid == 33:
            at_jobs += 1
    return {"complete": complete, "crontab_present": crontab_present, "system_cron_entries": entries,
            "at_jobs": at_jobs}


def _observe_helper(loaded: Mapping[str, str]) -> Mapping[str, object]:
    """This root helper process: its session cgroup bounds both production CLI peer classes."""
    pid = os.getpid()
    try:
        text = _read_proc_bytes(CONFINEMENT_PROC_ROOT / str(pid) / "cgroup", maximum=65536).decode("utf-8")
    except (OSError, UnicodeError, _PeerUnreadable):
        raise DeployRefused("confinement_helper_cgroup_unavailable") from None
    unified = [line[3:] for line in text.splitlines() if line.startswith("0::")]
    _require(len(unified) == 1, "confinement_helper_cgroup_unavailable")
    module = _ENVIRONMENT_MODULE
    try:
        _state, _ppid, starttime = _proc_stat(pid)
    except (OSError, _PeerUnreadable):
        raise DeployRefused("confinement_helper_cgroup_unavailable") from None
    return {"pid": pid, "starttime": starttime, "cgroup": unified[0],
            "deploy_cli_profile_mode": loaded.get(module.DEPLOY_CLI_PROFILE, "unloaded"),
            "deploy_cli_cmdline_sha256": deploy_cli_cmdline_sha256(),
            "build_cli_profile_mode": loaded.get(module.BUILD_CLI_PROFILE, "unloaded"),
            "build_cli_cmdline_sha256": build_cli_cmdline_sha256(),
            "phase2b_cli_profile_mode": loaded.get(module.PHASE2B_CLI_PROFILE, "unloaded"),
            "phase2b_cli_cmdline_sha256": phase2b_cli_cmdline_sha256()}


def _systemd_unit_state(unit: str) -> Mapping[str, str]:
    raw = _run_fixed(["/bin/systemctl", "show", "--no-pager",
                      "--property=Id,LoadState,ActiveState,UnitFileState", "--", unit], timeout=10, maximum=4096)
    properties: dict[str, str] = {}
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeError:
        raise DeployRefused("confinement_production_jobs_unverifiable") from None
    for line in lines:
        if not line:
            continue
        _require("=" in line, "confinement_production_jobs_unverifiable")
        key, value = line.split("=", 1)
        _require(key not in properties, "confinement_production_jobs_unverifiable")
        properties[key] = value
    _require(set(properties) == {"Id", "LoadState", "ActiveState", "UnitFileState"} and properties["Id"] == unit,
             "confinement_production_jobs_unverifiable")
    return {"load_state": properties["LoadState"], "active_state": properties["ActiveState"],
            "unit_file_state": properties["UnitFileState"]}


def _run_status(argv: list[str], *, maximum: int = 65536) -> tuple[int, bytes] | None:
    """Fixed read-only status command whose non-zero exit is meaningful; None if unavailable."""
    try:
        result = subprocess.run(argv, env={"PATH": "/usr/bin:/bin", "LANG": "C"}, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if len(result.stdout) > maximum:
        return None
    return result.returncode, result.stdout


def _supervisor_autostart(value: str | None) -> bool:
    if value is None:
        return True  # Supervisor's default
    normalized = value.strip().lower()
    if normalized in {"false", "no", "off", "0"}:
        return False
    return True  # true or anything unrecognised: never treated as fenced


def _observe_supervisor_programs(scope: Mapping[str, object], unit_state: Mapping[str, str]) -> Mapping[str, object]:
    module = _ENVIRONMENT_MODULE
    config_complete = True
    configured: dict[str, bool] = {}
    try:
        sources = [SUPERVISOR_CONFIG] + sorted(SUPERVISOR_CONF_D / name for name in os.listdir(SUPERVISOR_CONF_D))
    except FileNotFoundError:
        sources = [SUPERVISOR_CONFIG]
    except OSError:
        sources, config_complete = [], False
    for source in sources:
        try:
            text = _read_proc_bytes(source, maximum=1_000_000).decode("utf-8")
        except FileNotFoundError:
            continue
        except (OSError, UnicodeError, _PeerUnreadable):
            config_complete = False
            continue
        parser = configparser.RawConfigParser(strict=True, interpolation=None, inline_comment_prefixes=(";",))
        try:
            parser.read_string(text, source=str(source))
            sections = [(section, dict(parser.items(section))) for section in parser.sections()]
        except configparser.Error:
            config_complete = False
            continue
        for section, values in sections:
            kind, _, name = section.partition(":")
            if kind not in {"program", "fcgi-program", "eventlistener"} or not name:
                continue
            scoped = module.production_program_scoped(name, scope) or any(
                root in value for value in values.values() for root in module.PRODUCTION_PRIVATE_ROOTS)
            if not scoped:
                continue
            if name in configured:
                config_complete = False  # ambiguous duplicate definition
            configured[name] = _supervisor_autostart(values.get("autostart"))
    runtime: dict[str, str] = {}
    runtime_available = False
    supervisor_active = (unit_state.get("load_state") == "loaded"
                         and unit_state.get("active_state") == "active")
    supervisor_absent = (unit_state.get("load_state") == "not-found"
                         and unit_state.get("active_state") == "inactive"
                         and unit_state.get("unit_file_state") == "not-found")
    if supervisor_active:
        status = _run_status(["/usr/bin/supervisorctl", "status"])
        if status is not None and status[0] in {0, 3}:
            runtime_available = True
            try:
                for line in status[1].decode("utf-8").splitlines():
                    fields = line.split()
                    if not fields:
                        continue
                    if len(fields) < 2 or fields[0] in runtime:
                        runtime_available = False
                        break
                    runtime[fields[0]] = fields[1] if fields[1] in module._FENCE_PROGRAM_STATES else "UNKNOWN"
            except UnicodeError:
                runtime_available = False
    programs = []
    covered: set[str] = set()
    for name, autostart in sorted(configured.items()):
        if not supervisor_active:
            programs.append({"name": name, "state": "SUPERVISOR_INACTIVE", "autostart": autostart})
            continue
        matches = [(rname, state) for rname, state in sorted(runtime.items())
                   if re.fullmatch(re.escape(name) + r"(_[0-9]+)?", rname.split(":", 1)[-1])]
        if not matches:
            programs.append({"name": name, "state": "NOT_LOADED", "autostart": autostart})
        for rname, state in matches:
            covered.add(rname)
            programs.append({"name": rname, "state": state, "autostart": autostart})
    for rname, state in sorted(runtime.items()):
        if rname not in covered and module.production_program_scoped(rname, scope):
            # Running without a readable definition: autostart cannot be proven false.
            programs.append({"name": rname, "state": state, "autostart": True})
    return {"unit_state": dict(unit_state), "config_complete": config_complete,
            "runtime_available": runtime_available, "programs": programs}


def _observe_fence_marker(raw_path: str) -> Mapping[str, object] | None:
    path = FENCE_MARKER_ROOT / raw_path.lstrip("/")
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError:
        raise DeployRefused("confinement_production_jobs_unverifiable") from None
    record = {"type": "regular" if stat.S_ISREG(info.st_mode) else "other", "uid": info.st_uid,
              "gid": info.st_gid, "mode": stat.S_IMODE(info.st_mode), "nlink": info.st_nlink, "sha256": ""}
    if stat.S_ISREG(info.st_mode):
        try:
            record["sha256"] = hashlib.sha256(_read_proc_bytes(path, maximum=256)).hexdigest()
        except (OSError, _PeerUnreadable):
            raise DeployRefused("confinement_production_jobs_unverifiable") from None
    return record


def _observe_production_jobs_fence(contract, supervisor_state: Mapping[str, str]) -> Mapping[str, object]:
    module = _ENVIRONMENT_MODULE
    try:
        scope = module.production_job_fence_scope(contract)
    except EnvironmentRefused:
        raise DeployRefused("confinement_production_jobs_unverifiable") from None
    return {"units": {unit: _systemd_unit_state(unit) for unit in scope["units"]},
            "supervisor": _observe_supervisor_programs(scope, supervisor_state),
            "markers": {kind: _observe_fence_marker(path) for kind, path in scope["markers"].items()}}


def _collect_php_fpm_confinement_observation(contract) -> Mapping[str, object]:
    """Collect, as root, the schema-3 evidence verified by the 2.1.44 contract.

    Reads only fixed host interfaces: the production jobs fence (scheduler unit
    states, Supervisor configuration and ``supervisorctl status``, fence
    markers), the compiled confinement file paths, fixed
    ``systemctl show`` properties of the bound units, every ``/proc/<pid>``
    whose UID or GID is www-data, the loaded AppArmor profile list, this
    helper's own session cgroup and the www-data crontab/system cron/at state. It never loads a profile or changes a unit.
    """
    module = _ENVIRONMENT_MODULE
    module.confinement_pin()
    enabled = _read_host_text(CONFINEMENT_APPARMOR_ENABLED, maximum=16,
                              reason="confinement_apparmor_state_unavailable").strip() == "Y"
    loaded: dict[str, str] = {}
    for line in _read_host_text(CONFINEMENT_APPARMOR_PROFILES, maximum=4_000_000,
                                reason="confinement_apparmor_state_unavailable").splitlines():
        match = re.fullmatch(r"(.+) \(([a-z]+)\)", line)
        _require(match is not None, "confinement_apparmor_state_unavailable")
        loaded[match.group(1)] = match.group(2)
    files = {}
    for raw_path in module.CONFINEMENT_FILES:
        observed = _observe_confinement_file(Path(raw_path))
        if observed is not None:
            files[raw_path] = observed
    services = {}
    for role in module.REQUIRED_ROLES:
        binding = module.CONFINEMENT_SERVICES[role]
        properties = _systemd_properties(binding.unit)
        main_pid = int(properties["MainPID"]) if properties["MainPID"].isdigit() else -1
        main_label = ""
        if properties["ActiveState"] == "active" and main_pid > 0:
            try:
                main_label = _peer_label(main_pid)
            except (OSError, UnicodeError):
                raise DeployRefused("confinement_master_label_unavailable") from None
        services[role] = {
            "unit": properties["Id"], "load_state": properties["LoadState"],
            "active_state": properties["ActiveState"], "main_pid": main_pid, "main_label": main_label,
            "apparmor_profile_property": properties["AppArmorProfile"],
            "loaded_profile_mode": loaded.get(binding.apparmor_profile, "unloaded"),
        }
    supervisor_state = _systemd_unit_state("supervisor.service")
    same_uid_peers, service_members = _inventory_confinement_processes(services)
    return {"schema": 3, "apparmor_enabled": enabled,
            "production_jobs_fence": _observe_production_jobs_fence(contract, supervisor_state),
            "files": files, "services": services,
            "www_data_scheduled_jobs": _observe_www_data_scheduled_jobs(), "helper": _observe_helper(loaded),
            "same_uid_peers": same_uid_peers, "service_members": service_members}


def _verify_php_fpm_confinement(profile: StagingProfile, *, allow_transients: bool = True) -> None:
    """Shared www-data is admitted only while the exact confinement is observed."""
    if profile.test_only:
        return
    contract = BOUND_ENVIRONMENT
    _require(contract is not None and profile.environment_contract == contract
             and getattr(contract, "php_fpm_confinement", None) is not None, "php_fpm_confinement_unbound")
    try:
        observation = _collect_php_fpm_confinement_observation(contract)
        _ENVIRONMENT_MODULE.verify_confinement_observation(
            contract, observation, allow_transients=allow_transients)
    except EnvironmentRefused as error:
        raise DeployRefused(str(error)) from None


def _pending_no_ddl_retry(profile: StagingProfile, active_sha: str | None = None) -> Mapping[str, str] | None:
    """Identify the one unfinished, retryable no-DDL journal; anything else returns None.

    Only a journal that is the sole unfinished one, has no migrations and sits in
    FENCES_CLOSED/MIGRATIONS_VERIFIED qualifies. Any unreadable, foreign, ambiguous or
    migration-bearing journal yields None so the strict preflight path fails closed.
    """
    try:
        journals = sorted(profile.state_dir.glob("db-release-*.json"))
    except OSError:
        return None
    unfinished = []
    for path in journals:
        try:
            value = _strict_json(_read_regular_nofollow(
                path, max_bytes=256 * 1024, expected_uid=profile.expected_owner_uid, expected_mode=0o600))
        except (DeployRefused, ValueError, OSError):
            return None
        if not isinstance(value, Mapping) or path.name != f"db-release-{value.get('transaction_id')}.json":
            return None
        if value.get("state") != "COMPLETE":
            unfinished.append(value)
    if len(unfinished) != 1:
        return None
    journal = unfinished[0]
    sha, artifact = journal.get("application_sha"), journal.get("artifact_sha256")
    if (journal.get("state") not in {"FENCES_CLOSED", "MIGRATIONS_VERIFIED"}
            or journal.get("migrations") != []
            or (active_sha is not None and journal.get("previous_sha") != active_sha)
            or not isinstance(sha, str) or APPLICATION_SHA_RE.fullmatch(sha) is None
            or not isinstance(artifact, str) or SHA256_RE.fullmatch(artifact) is None
            or not isinstance(journal.get("transaction_id"), str)
            or re.fullmatch(r"[0-9a-f]{32}", journal["transaction_id"]) is None):
        return None
    return {"application_sha": sha, "artifact_sha256": artifact,
            "transaction_id": journal["transaction_id"], "state": journal["state"]}


def preflight(profile: StagingProfile, *, invoking_uid: int) -> Mapping[str, object]:
    _safe_profile(profile)
    _require(invoking_uid == profile.allowed_uid, "caller_identity_invalid")
    _verify_php_fpm_confinement(profile)
    _verify_directory_chain(profile.incoming_dir.parent, owner_uid=profile.expected_owner_uid, exact_mode=0o755)
    incoming = _lstat(profile.incoming_dir, "incoming_directory_unavailable")
    _require(stat.S_ISDIR(incoming.st_mode) and incoming.st_uid == profile.transfer_uid
             and stat.S_IMODE(incoming.st_mode) == 0o700, "incoming_directory_metadata_invalid")
    for directory in (profile.releases_dir, profile.inbox_dir, profile.state_dir, profile.receipts_dir):
        _verify_directory_chain(directory, owner_uid=profile.expected_owner_uid,
                                exact_mode=0o700 if directory in {profile.state_dir, profile.receipts_dir} else 0o755)
    lock_fd = None
    try:
        lock_path = profile.state_dir / "deploy.lock"
        try:
            lock_fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
        except OSError:
            raise DeployRefused("deployment_lock_unavailable") from None
        lock_info = os.fstat(lock_fd)
        _require(stat.S_ISREG(lock_info.st_mode) and lock_info.st_uid == profile.expected_owner_uid
                 and stat.S_IMODE(lock_info.st_mode) == 0o600, "deployment_lock_metadata_invalid")
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"result": "HOLD", "reason": "deployment_lock_busy",
                    "helper_version": HELPER_VERSION, "helper_contract": HELPER_CONTRACT}
        active_sha, active_path, _tree = _current_release(profile, released=True)
        active_manifest = _release_manifest(profile, active_path, expected_uid=profile.expected_owner_uid)
        _basic_auth_header(profile)
        artifact_sha = active_manifest.get("artifact_sha256")
        prior_receipt = _successful_receipt(profile, active_sha, artifact_sha)
        if prior_receipt is None:
            # Without a durable PASS receipt the active release is an interrupted activation, not a
            # released one: it keeps the exact vendor rule before any reconciliation.
            vendor_evidence = _verify_release_vendor(profile, active_path)
        # A retryable no-DDL journal keeps its own maintenance gate closed, so the live HTTP
        # acceptance of the active release cannot succeed. Only with a durable receipt for the
        # active release, a verified closed gate and exactly one such journal is the retry offered;
        # the resumed deploy re-restores the pinned backup and refuses on any target drift.
        pending_retry = (_pending_no_ddl_retry(profile, active_sha)
                         if prior_receipt is not None else None)
        if pending_retry is not None:
            try:
                _require(pending_retry["application_sha"] != active_sha, "retry_journal_targets_active_release")
                _verify_maintenance_gate_closed(profile)
            except DeployRefused:
                # An unverifiable gate (for example reopened by the application user) must not
                # strand the journal: take the strict path, which checks the live site.
                pending_retry = None
        if prior_receipt is None:
            reconciled = _reconcile_unreceipted_active_release(
                profile, application_sha=active_sha, active_path=active_path,
                active_manifest=active_manifest, artifact_sha256=artifact_sha, vendor_evidence=vendor_evidence,
            )
            if reconciled.status != "PASS":
                return {"result": "HOLD", "reason": reconciled.reason,
                        "application_sha": active_sha, "helper_version": HELPER_VERSION,
                        "helper_contract": HELPER_CONTRACT}
            # Recovery just published a PASS. Reopen it under the same deploy
            # lock before reporting success, otherwise preflight falls through.
            prior_receipt = _successful_receipt(profile, active_sha, artifact_sha)
            _require(prior_receipt is not None and prior_receipt[1] == reconciled.receipt_sha256,
                     "interrupted_release_receipt_mismatch")
        runtime = _verify_runtime(profile, active_path)
        if pending_retry is not None:
            # Only the live HTTP acceptance is impossible behind the retry's closed gate; the
            # active release's database identity, pinned backup and fingerprint still must match.
            _reconcile_database_success_receipt(
                profile, receipt=prior_receipt[0], receipt_sha256=prior_receipt[1],
                application_sha=active_sha, active_path=active_path, active_manifest=active_manifest,
                accept_http=False,
            )
            return {"result": "PASS", "profile": profile.name, "helper_version": HELPER_VERSION,
                "helper_contract": HELPER_CONTRACT, "helper_artifact_sha256": profile.helper_artifact_sha256,
                "application_sha": active_sha,
                "artifact_sha256": active_manifest.get("artifact_sha256"),
                "runtime": runtime, "pending_retry": pending_retry}
        _reconcile_database_success_receipt(
            profile, receipt=prior_receipt[0], receipt_sha256=prior_receipt[1],
            application_sha=active_sha, active_path=active_path, active_manifest=active_manifest,
        )
        return {"result": "PASS", "profile": profile.name, "helper_version": HELPER_VERSION,
            "helper_contract": HELPER_CONTRACT, "helper_artifact_sha256": profile.helper_artifact_sha256,
            "application_sha": active_sha,
            "artifact_sha256": active_manifest.get("artifact_sha256"),
            "runtime": runtime}
    finally:
        if lock_fd is not None:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
            finally:
                os.close(lock_fd)


def verify_helper_installation(profile: StagingProfile, *, invoking_uid: int) -> Mapping[str, object]:
    """Read-only helper identity check; unlike preflight, never reconciles or creates state."""
    _safe_profile(profile)
    _require(invoking_uid == profile.allowed_uid, "caller_identity_invalid")
    return {"result": "PASS", "profile": profile.name, "helper_version": HELPER_VERSION,
            "helper_contract": HELPER_CONTRACT, "helper_artifact_sha256": profile.helper_artifact_sha256}


def stage_artifact(profile: StagingProfile, *, invoking_uid: int, application_sha: str,
                   artifact_sha256: str) -> DeploymentResult:
    """Copy one deploy-owned archive into the root-owned immutable inbox, without overwrite."""
    if invoking_uid != profile.allowed_uid:
        return DeploymentResult("HOLD", "caller_identity_invalid", application_sha,
                                artifact_sha256=artifact_sha256)
    if not _sha(application_sha, APPLICATION_SHA_RE) or not _sha(artifact_sha256, SHA256_RE):
        return DeploymentResult("HOLD", "release_identity_invalid", artifact_sha256=artifact_sha256)
    try:
        _safe_profile(profile)
        _verify_directory_chain(profile.inbox_dir, owner_uid=profile.expected_owner_uid, exact_mode=0o755)
        _verify_directory_chain(profile.incoming_dir.parent, owner_uid=profile.expected_owner_uid, exact_mode=0o755)
        incoming_info = _lstat(profile.incoming_dir, "incoming_directory_unavailable")
        _require(stat.S_ISDIR(incoming_info.st_mode) and incoming_info.st_uid == profile.transfer_uid
                 and stat.S_IMODE(incoming_info.st_mode) == 0o700, "incoming_directory_metadata_invalid")
        _verify_php_fpm_confinement(profile)
        destination = profile.inbox_dir / f"{application_sha}.tar"
        if destination.exists() or destination.is_symlink():
            existing = _read_regular_nofollow(destination, max_bytes=MAX_ARCHIVE_BYTES,
                                               expected_uid=profile.expected_owner_uid, expected_mode=0o600)
            _require(hashlib.sha256(existing).hexdigest() == artifact_sha256,
                     "staged_artifact_identity_mismatch")
            return DeploymentResult("PASS", "artifact_already_staged", application_sha,
                                    artifact_sha256=artifact_sha256)
        _copy_transfer_input(profile, f"{application_sha}.tar", destination,
                             expected_sha256=artifact_sha256, application_sha=application_sha)
        return DeploymentResult("PASS", "artifact_staged", application_sha,
                                artifact_sha256=artifact_sha256)
    except DeployRefused as error:
        return DeploymentResult("HOLD", str(error), application_sha,
                                artifact_sha256=artifact_sha256)
    except Exception:
        return DeploymentResult("FAIL", "artifact_staging_failed", application_sha,
                                artifact_sha256=artifact_sha256)


def deploy_release(profile: StagingProfile, *, invoking_uid: int, application_sha: str,
                   artifact_sha256: str, bootstrap: bool = False) -> DeploymentResult:
    """Stage and activate one verified, non-DB release under an exclusive lock."""
    if invoking_uid != profile.allowed_uid:
        return DeploymentResult("HOLD", "caller_identity_invalid", application_sha,
                                artifact_sha256=artifact_sha256)
    if not _sha(application_sha, APPLICATION_SHA_RE) or not _sha(artifact_sha256, SHA256_RE):
        return DeploymentResult("HOLD", "release_identity_invalid", artifact_sha256=artifact_sha256)

    bootstrap_state = None
    bootstrap_policy = None
    previous_sha = None
    activated = False
    phase_b = None
    maintenance_gate = None
    database_mutation_started = False
    lock_fd = None
    migration_failure_code = None
    observed_statuses: tuple[int, ...] = ()
    unauthenticated_statuses: tuple[int, ...] = ()
    try:
        _safe_profile(profile)
        _verify_directory_chain(profile.incoming_dir.parent, owner_uid=profile.expected_owner_uid, exact_mode=0o755)
        incoming_info = _lstat(profile.incoming_dir, "incoming_directory_unavailable")
        _require(stat.S_ISDIR(incoming_info.st_mode) and incoming_info.st_uid == profile.transfer_uid
                 and stat.S_IMODE(incoming_info.st_mode) == 0o700, "incoming_directory_metadata_invalid")
        for directory in (profile.releases_dir, profile.inbox_dir, profile.state_dir, profile.receipts_dir):
            _verify_directory_chain(directory, owner_uid=profile.expected_owner_uid,
                                    exact_mode=0o700 if directory in {profile.state_dir, profile.receipts_dir} else 0o755)
        _verify_php_fpm_confinement(profile)
        lock_path = profile.state_dir / "deploy.lock"
        lock_fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
        lock_info = os.fstat(lock_fd)
        _require(stat.S_ISREG(lock_info.st_mode) and lock_info.st_uid == profile.expected_owner_uid
                 and stat.S_IMODE(lock_info.st_mode) == 0o600, "deployment_lock_metadata_invalid")
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return DeploymentResult("HOLD", "deployment_lock_busy", application_sha,
                                    artifact_sha256=artifact_sha256)

        if bootstrap:
            bootstrap_policy, bootstrap_state = _bootstrap_admit(
                profile, application_sha=application_sha, artifact_sha256=artifact_sha256)
            # This SHA is the source anchor for the initial full inventory and DBA
            # receipt, never an assertion that an application previously existed.
            previous_sha, previous_path, previous_files = application_sha, None, {}
            if bootstrap_state["state"] == "COMPLETE":
                active_sha, final, _files = _current_release(profile)
                _require(active_sha == application_sha, "bootstrap_completed_pointer_mismatch")
                manifest = _release_manifest(profile, final, expected_uid=profile.expected_owner_uid)
                _bootstrap_verify_inventory(profile, final, manifest)
                durable = _successful_receipt(profile, application_sha, artifact_sha256)
                _require(durable is not None and durable[1] == bootstrap_state.get("release_receipt_sha256")
                         and durable[0].get("operation") == "bootstrap-deploy"
                         and durable[0].get("previous_sha") is None,
                         "bootstrap_completed_receipt_mismatch")
                _reconcile_database_success_receipt(profile, receipt=durable[0], receipt_sha256=durable[1],
                    application_sha=application_sha, active_path=final, active_manifest=manifest,
                    bootstrap_policy=bootstrap_policy)
                return DeploymentResult("NO_OP", "bootstrap_already_complete", application_sha,
                                        artifact_sha256=artifact_sha256)
        else:
            previous_sha, previous_path, previous_files = _current_release(profile, released=True)
            if previous_sha == application_sha:
                # The release being (re)installed is never admitted by the released-release rule.
                vendor_evidence = _verify_release_vendor(profile, previous_path)
        _basic_auth_header(profile)
        if not bootstrap and previous_sha != application_sha:
            _verify_runtime(profile, previous_path)
        if not bootstrap and previous_sha == application_sha:
            existing = _release_manifest(profile, previous_path, expected_uid=profile.expected_owner_uid)
            if existing.get("artifact_sha256") == artifact_sha256:
                prior_receipt = _successful_receipt(profile, application_sha, artifact_sha256)
                if prior_receipt is None:
                    return _reconcile_unreceipted_active_release(
                        profile, application_sha=application_sha, active_path=previous_path,
                        active_manifest=existing, artifact_sha256=artifact_sha256, vendor_evidence=vendor_evidence,
                    )
                _verify_runtime(profile, previous_path)
                healthy, observed_statuses, unauthenticated_statuses = _bounded_acceptance(profile)
                if not healthy:
                    return DeploymentResult("HOLD", "active_release_acceptance_failed", application_sha,
                                            None if bootstrap else previous_sha, artifact_sha256)
                _reconcile_database_success_receipt(
                    profile, receipt=prior_receipt[0], receipt_sha256=prior_receipt[1],
                    application_sha=application_sha, active_path=previous_path, active_manifest=existing,
                )
                has_prior_acceptance = True
                receipt_result = "NO_OP" if has_prior_acceptance else "PASS"
                receipt_reason = ("exact_release_already_active" if has_prior_acceptance
                                  else "interrupted_activation_reconciled")
                receipt = {
                    **vendor_evidence,
                    "schema": 1, "profile": profile.name, "result": receipt_result, "reason": receipt_reason,
                    "application_sha": application_sha, "previous_sha": previous_sha,
                    "artifact_sha256": artifact_sha256, "helper_version": HELPER_VERSION,
                    "helper_contract": HELPER_CONTRACT, "database_changed": False,
                    "acceptance": [
                        {"url_id": index, "expected_status": expected, "observed_status": observed}
                        for index, ((_, expected), observed) in enumerate(
                            zip(_acceptance_table(profile), observed_statuses), 1)
                    ],
                    "unauthenticated_protected_acceptance": [
                        {"url_id": index, "expected_status": 401, "observed_status": observed}
                        for index, observed in enumerate(unauthenticated_statuses, 1)
                    ],
                    "active_sha_after_deploy": previous_sha,
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                }
                path, digest = _write_receipt(profile, receipt)
                return DeploymentResult(receipt_result, receipt_reason, application_sha,
                                        None if bootstrap else previous_sha, artifact_sha256, path, digest)
            return DeploymentResult("HOLD", "active_sha_artifact_mismatch", application_sha,
                                    None if bootstrap else previous_sha, artifact_sha256)

        inbox_path = profile.inbox_dir / f"{application_sha}.tar"
        archive_bytes = _read_regular_nofollow(inbox_path, max_bytes=MAX_ARCHIVE_BYTES,
                                               expected_uid=profile.expected_owner_uid, expected_mode=0o600)
        _require(hashlib.sha256(archive_bytes).hexdigest() == artifact_sha256, "artifact_hash_mismatch")

        final = profile.releases_dir / application_sha
        if final.exists() or final.is_symlink():
            # A previous process may have published the immutable candidate and
            # died while preparing Laravel caches. Resume only after proving that
            # the existing directory is the exact archive for this base and SHA.
            manifest = _verify_inactive_release_candidate(
                profile, final, application_sha=application_sha, base_sha=previous_sha,
                artifact_sha256=artifact_sha256,
            )
            if bootstrap:
                _bootstrap_verify_inventory(profile, final, manifest)
            else:
                _require("installation_mode" not in manifest, "bootstrap_requires_explicit_operation")
            _verify_candidate_shared_links(profile, final, bootstrap=bootstrap)
            _prepare_application_bootstrap(profile, final)
            if manifest.get("database_scope") == "migrations" or manifest.get("database_rehearsal_required") is True:
                migrations = manifest.get("database_migrations")
                _require(isinstance(migrations, list),
                         "release_migration_manifest_invalid")
                _require(profile.phase_b_policy_file is not None and profile.phase_b_policy_sha256 is not None,
                         "phase_b_policy_unavailable")
                candidate_links = ()
                try:
                    # _prepare_application_bootstrap above already rebuilt and
                    # verified package discovery caches for this published
                    # release. Re-running the rehearsal-only builder would
                    # require PHP-FPM ownership on files that are deliberately
                    # restored to immutable root ownership after publication.
                    phase_b = _prepare_phase_b_database(
                        profile, final, previous_sha=previous_sha,
                        application_sha=application_sha, artifact_sha256=artifact_sha256,
                        migrations=migrations, bootstrap=bootstrap,
                    )
                except DeployRefused as error:
                    return DeploymentResult("HOLD", str(error), application_sha,
                                            None if bootstrap else previous_sha, artifact_sha256)
                finally:
                    if candidate_links:
                        _remove_candidate_shared_links(candidate_links)
        else:
            staging_dir = Path(tempfile.mkdtemp(prefix=f".stage-{application_sha}-", dir=profile.releases_dir))
            os.chmod(staging_dir, 0o700)
            try:
                candidate_files, manifest = _extract_archive(
                    archive_bytes, staging_dir, app_sha=application_sha, base_sha=previous_sha,
                    artifact_sha=artifact_sha256, helper_artifact_sha256=profile.helper_artifact_sha256,
                )
                _verify_artifact_matches_primary(profile, application_sha, staging_dir, candidate_files, manifest)
                if bootstrap:
                    _bootstrap_verify_inventory(profile, staging_dir, manifest)
                else:
                    _require("installation_mode" not in manifest, "bootstrap_requires_explicit_operation")
                _require(REQUIRED_RUNTIME_FILES.issubset(candidate_files), "release_runtime_incomplete")
                # Once the archive and primary tree are verified, make the
                # root-owned candidate traversable (never writable) by PHP-FPM
                # so isolated Laravel migration rehearsal can bootstrap it.
                os.chmod(staging_dir, 0o755)
                if not bootstrap and not _phase_a_paths_only(previous_files, candidate_files):
                    manifest = {**manifest, "database_rehearsal_required": True}
                    migrations = manifest.get("database_migrations")
                    if not isinstance(migrations, list):
                        return DeploymentResult("HOLD", "database_scope_not_rehearsed", application_sha,
                                                None if bootstrap else previous_sha, artifact_sha256)
                    if not migrations:
                        _require({k: v for k, v in previous_files.items() if k.startswith("database/migrations/")}
                                 == {k: v for k, v in candidate_files.items() if k.startswith("database/migrations/")},
                                 "empty_migration_manifest_source_delta")
                    if profile.phase_b_policy_file is None or profile.phase_b_policy_sha256 is None:
                        return DeploymentResult("HOLD", "phase_b_policy_unavailable", application_sha,
                                                None if bootstrap else previous_sha, artifact_sha256)
                    candidate_links = ()
                    try:
                        candidate_links = _attach_candidate_shared_links(profile, staging_dir, bootstrap=bootstrap)
                        _prepare_package_discovery_cache(profile, staging_dir)
                        phase_b = _prepare_phase_b_database(
                            profile, staging_dir, previous_sha=previous_sha,
                            application_sha=application_sha, artifact_sha256=artifact_sha256,
                            migrations=migrations,
                        )
                    except DeployRefused as error:
                        return DeploymentResult("HOLD", str(error), application_sha,
                                                None if bootstrap else previous_sha, artifact_sha256)
                    finally:
                        if candidate_links:
                            _remove_candidate_shared_links(candidate_links)
                _verify_shared_inputs(profile)
                release_manifest = dict(manifest)
                release_manifest["artifact_sha256"] = artifact_sha256
                manifest_path = staging_dir / "release-manifest.json"
                fd = os.open(manifest_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                             | getattr(os, "O_NOFOLLOW", 0), 0o644)
                raw_manifest = json.dumps(release_manifest, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n"
                try:
                    with os.fdopen(fd, "wb", closefd=True) as stream:
                        stream.write(raw_manifest)
                        stream.flush()
                        os.fsync(stream.fileno())
                except OSError:
                    raise DeployRefused("release_manifest_write_failed") from None
                for path in sorted(staging_dir.rglob("*"), reverse=True):
                    if path.is_dir():
                        os.chmod(path, 0o755)
                    else:
                        os.chmod(path, 0o644)
                # Create only these fixed shared-data symlinks after chmod so
                # chmod never follows a link and changes secret/storage metadata.
                # The vendor directory is a release-local bridge, not a shared
                # symlink: Composer's shared baseDir cannot address this release.
                os.symlink(str(profile.shared_env_file), staging_dir / ".env")
                os.symlink(str(profile.shared_storage_dir), staging_dir / "storage")
                _create_candidate_bridge(profile, staging_dir, bootstrap=bootstrap)
                os.chmod(staging_dir, 0o755)
                os.rename(staging_dir, final)
                try:
                    parent_fd = os.open(profile.releases_dir, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                    try:
                        os.fsync(parent_fd)
                    finally:
                        os.close(parent_fd)
                    # Laravel caches contain absolute paths. Build them after the
                    # candidate has its immutable final pathname.
                    _prepare_application_bootstrap(profile, final)
                except Exception:
                    candidate_info = os.lstat(final)
                    _require(stat.S_ISDIR(candidate_info.st_mode)
                             and candidate_info.st_uid == profile.expected_owner_uid
                             and not final.is_symlink(), "failed_candidate_metadata_invalid")
                    shutil.rmtree(final)
                    parent_fd = os.open(profile.releases_dir, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                    try:
                        os.fsync(parent_fd)
                    finally:
                        os.close(parent_fd)
                    raise
            finally:
                if staging_dir.exists():
                    shutil.rmtree(staging_dir, ignore_errors=True)

        if bootstrap and phase_b is None:
            phase_b = _prepare_phase_b_database(
                profile, final, previous_sha=application_sha, application_sha=application_sha,
                artifact_sha256=artifact_sha256, migrations=manifest["database_migrations"], bootstrap=True)

        if phase_b is not None:
            tx = phase_b["transaction"]
            policy = phase_b["policy"]
            maintenance_gate = phase_b.get("maintenance_gate")
            if maintenance_gate is None:
                maintenance_gate = _ensure_maintenance_gate_closed(profile)
            fences_sha256 = _verify_phase_b_fences(profile, policy)
            gate_evidence = hashlib.sha256((fences_sha256 + maintenance_gate[2]).encode("ascii")).hexdigest()
            if tx.state["state"] == "MIGRATION_REHEARSAL_VERIFIED":
                tx.advance("FENCES_CLOSED", {"fence_receipt_sha256": gate_evidence})
            else:
                _require(tx.state["evidence"].get("FENCES_CLOSED", {}).get(
                    "fence_receipt_sha256") == gate_evidence, "phase_b_fence_journal_mismatch")

            def observe_target_database():
                snapshot = database_fingerprint(policy, database=DATABASE, isolated=False, **({"bootstrap": True} if bootstrap else {}))
                return {key: snapshot[key] for key in (
                    "schema_sha256", "ledger_sha256", "data_sha256", "migrations")}

            def apply_target_migration(name: str) -> bool:
                nonlocal database_mutation_started, migration_failure_code
                migration = next((item for item in manifest["database_migrations"]
                                  if item["name"] == name), None)
                _require(migration is not None, "phase_b_migration_not_in_manifest")
                database_mutation_started = True
                try:
                    return _execute_target_migration_verified(
                        profile, final, migration=migration, policy=policy, **({"bootstrap": True} if bootstrap else {}))
                except DeployRefused as error:
                    failure_code = str(error)
                    mysql_failure = re.search(
                        r"mysql_errno_([0-9]{1,5})_sqlstate_([a-z0-9]{3,8})", failure_code)
                    migration_failure_code = (
                        f"mysql_errno_{mysql_failure.group(1)}_sqlstate_{mysql_failure.group(2)}"
                        if mysql_failure else "phase_b_migration_command_failed")
                    return False

            _consume_phase2b_dba_handoff(profile, tx, policy, **({"bootstrap": True} if bootstrap else {}))

            try:
                tx.apply_rehearsed_migrations(
                    expected_after=phase_b["expected_after"], observe=observe_target_database,
                    apply_one=apply_target_migration,
                )
            except TransactionRefused as error:
                # The transaction coordinator resets MIGRATING to FENCES_CLOSED
                # only after independently observing the exact pre-migration
                # schema and ledger hashes. Preserve that explicit retryable
                # checkpoint; never mark it ambiguous or retry in this process.
                tx_state = tx.state
                if (str(error) == "phase2b_dba_handoff_required"
                        and tx_state.get("state") == "DBA_HANDOFF_REQUIRED"):
                    _verify_maintenance_gate_closed(profile)
                    _verify_phase_b_fences(profile, policy)
                    return DeploymentResult("HOLD", str(error), application_sha,
                                            None if bootstrap else previous_sha, artifact_sha256)
                if (str(error) == "migration_execution_not_verified"
                        and tx_state.get("state") == "FENCES_CLOSED"):
                    _verify_maintenance_gate_closed(profile)
                    observed_fences = _verify_phase_b_fences(profile, policy)
                    gate_info = _lstat(profile.shared_storage_dir / "framework" / "down",
                                       "phase_b_maintenance_gate_missing")
                    gate_raw = _read_regular_nofollow(
                        profile.shared_storage_dir / "framework" / "down", max_bytes=4096,
                        expected_uid=profile.expected_owner_uid, expected_mode=0o640)
                    gate_digest = hashlib.sha256(gate_raw).hexdigest()
                    observed_gate_evidence = hashlib.sha256(
                        (observed_fences + gate_digest).encode("ascii")).hexdigest()
                    recorded_gate_evidence = tx_state["evidence"].get("FENCES_CLOSED", {}).get(
                        "fence_receipt_sha256")
                    _require(recorded_gate_evidence == observed_gate_evidence and gate_info.st_ino > 0,
                             "phase_b_safe_retry_fence_mismatch")
                    reason_code = migration_failure_code or "phase_b_migration_retry_safe"
                    if not re.fullmatch(r"[a-z0-9_]{1,95}", reason_code):
                        reason_code = "phase_b_migration_retry_safe"
                    return DeploymentResult("HOLD", reason_code, application_sha,
                                            None if bootstrap else previous_sha, artifact_sha256)
                raise DeployRefused(str(error)) from None
            database_mutation_started = bool(tx.identity.migrations)
            final_database_state = observe_target_database()
            _require(tx.state["state"] == "MIGRATIONS_VERIFIED"
                     and all(name in final_database_state["migrations"]
                             for name in tx.identity.migrations),
                     "phase_b_target_migration_state_invalid")
            final_expected = (phase_b["expected_after"][tx.identity.migrations[-1]]
                              if tx.identity.migrations else tx.state["evidence"]["MIGRATIONS_VERIFIED"]["unchanged_database"])
            _require(final_database_state["schema_sha256"] == final_expected["schema_sha256"]
                     and final_database_state["ledger_sha256"] == final_expected["ledger_sha256"]
                     and final_database_state["data_sha256"] == final_expected["data_sha256"],
                     "phase_b_target_final_fingerprint_mismatch")
            _phase2b_close_isolated_environment(profile, policy, tx.transaction_id)

        # The atomic exchange may replace the pointer successfully and then
        # fail while fsyncing its parent directory. Treat the operation as
        # potentially activated before entering it so every such failure
        # attempts and verifies restoration of the previous release.
        # The candidate cache was www-data-writable while PHP ran: re-verify its exact
        # sealed state (owner, mode, entry set, no symlinks) immediately before switching.
        _verify_generated_bootstrap_caches(profile, final)
        if bootstrap:
            vendor_evidence = {}
            _verify_shared_vendor_for_lock(profile, final)
            _bootstrap_gate_before_publication(profile, final, bootstrap_policy, bootstrap_state, phase_b)
            maintenance_gate = phase_b["maintenance_gate"]
            _bootstrap_checkpoint(profile, bootstrap_state, "PUBLICATION_STARTED")
        else:
            vendor_evidence = _verify_generation_for_lock(profile, final, full_tree=True)
        activated = True
        _atomic_symlink(final, profile.application_link, expected_owner_uid=profile.expected_owner_uid)
        active = Path(os.readlink(profile.application_link))
        _require(active == final, "active_release_readback_mismatch")
        _reload_php_fpm(profile)
        _verify_runtime(profile, final, **({"bootstrap_policy": bootstrap_policy} if bootstrap else {}))
        if phase_b is not None:
            tx = phase_b["transaction"]
            activation_sha = hashlib.sha256(json.dumps({
                "active_sha": application_sha, "release_path": str(final),
                "runtime": _verify_runtime(profile, final, **({"bootstrap_policy": bootstrap_policy} if bootstrap else {})),
            }, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
            tx.advance("RELEASE_ACTIVATED", {"activation_receipt_sha256": activation_sha})
            _remove_maintenance_gate(profile, maintenance_gate)
            maintenance_gate = None
        if bootstrap:
            observed_statuses = _bootstrap_http_acceptance(profile, final, bootstrap_policy)
            healthy, unauthenticated_statuses = True, ()
        else:
            healthy, observed_statuses, unauthenticated_statuses = _bounded_acceptance(profile)
        if not healthy:
            raise DeployRefused("post_deploy_acceptance_failed")
        # Post-activation peer gate: a refusal here rolls the release back.
        _verify_php_fpm_confinement(profile)
        if phase_b is not None:
            fences_sha256 = _verify_phase_b_fences(profile, phase_b["policy"])
            acceptance_sha = hashlib.sha256(json.dumps({
                "statuses": observed_statuses,
                "unauthenticated_statuses": unauthenticated_statuses,
                "fences_sha256": fences_sha256,
            }, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
            phase_b["transaction"].advance("ACCEPTANCE_VERIFIED", {
                "acceptance_receipt_sha256": acceptance_sha,
            })

        receipt = {
            **vendor_evidence,
            "schema": 1, "profile": profile.name, "result": "PASS", "reason": "release_accepted",
            "application_sha": application_sha, "previous_sha": previous_sha,
            "artifact_sha256": artifact_sha256, "files_sha256": manifest["files_sha256"],
            "helper_version": HELPER_VERSION, "helper_contract": HELPER_CONTRACT,
            "database_changed": bool(phase_b and phase_b["transaction"].identity.migrations), "acceptance": [
                {"url_id": index, "expected_status": expected, "observed_status": observed}
                for index, ((_, expected), observed) in enumerate(zip(_acceptance_table(profile), observed_statuses), 1)
            ], "unauthenticated_protected_acceptance": [
                {"url_id": index, "expected_status": 401, "observed_status": observed}
                for index, observed in enumerate(unauthenticated_statuses, 1)
            ], "active_sha_after_deploy": application_sha,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
        if phase_b is not None:
            receipt.update({
                "database_backup_sha256": phase_b["backup_sha256"],
                "database_transaction_id": phase_b["transaction"].transaction_id,
                "restore_receipt_sha256": phase_b["restore_receipt_sha256"],
                "migration_rehearsal_receipt_sha256": phase_b["migration_rehearsal_receipt_sha256"],
                "migration_receipt_sha256": phase_b["transaction"].state["evidence"]["MIGRATIONS_VERIFIED"][
                    "migration_receipt_sha256"],
            })
        if bootstrap:
            receipt.update(operation="bootstrap-deploy", previous_sha=None,
                           bootstrap_baseline=bootstrap_state["baseline"],
                           recovery_artifacts=bootstrap_state["recovery_artifacts"],
                           public_route="ORIGIN_LOOPBACK_443_CLOSED", source_anchor_sha=application_sha)
        path, digest = _write_receipt(profile, receipt)
        if phase_b is not None:
            phase_b["transaction"].advance("COMPLETE", {
                "release_receipt_sha256": digest,
            })
        if bootstrap:
            _bootstrap_checkpoint(profile, bootstrap_state, "COMPLETE", release_receipt_sha256=digest)
        return DeploymentResult("PASS", "release_accepted", application_sha,
                                None if bootstrap else previous_sha, artifact_sha256, path, digest)
    except (DeployRefused, TransactionRefused) as error:
        if bootstrap and bootstrap_state is not None:
            cause = str(error) if re.fullmatch(r"[a-z][a-z0-9_]{2,95}", str(error)) else "deployment_refused"
            details = _bootstrap_fail_closed(profile, bootstrap_state, activated=activated,
                mutated=database_mutation_started, phase_b=phase_b, failure_cause=cause)
            if activated or database_mutation_started:
                return DeploymentResult("HOLD", "bootstrap_recovery_required", application_sha,
                    None, artifact_sha256, failure_cause=cause, recovery_details=details)
        if _phase_b_requires_stop(phase_b, database_mutation_started):
            reason_code = str(error) if re.fullmatch(r"[a-z][a-z0-9_]{2,95}", str(error)) else "deployment_refused"
            return _stop_after_database_mutation(
                profile, phase_b=phase_b, application_sha=application_sha,
                previous_sha=None if bootstrap else previous_sha, artifact_sha256=artifact_sha256,
                reason_code=reason_code, activated=activated,
            )
        if activated and not bootstrap and previous_sha is not None:
            try:
                _atomic_symlink(profile.releases_dir / previous_sha, profile.application_link,
                                expected_owner_uid=profile.expected_owner_uid)
                _reload_php_fpm(profile)
                active_sha, _active_path, _active_files = _current_release(profile, released=True)
                _require(active_sha == previous_sha, "rollback_verification_failed")
            except Exception:
                return DeploymentResult("FAIL", "rollback_verification_failed", application_sha,
                                        None if bootstrap else previous_sha, artifact_sha256)
            receipt = {
                **vendor_evidence,
                "schema": 1, "profile": profile.name, "result": "FAIL", "reason": str(error),
                "application_sha": application_sha, "previous_sha": previous_sha,
                "artifact_sha256": artifact_sha256, "helper_version": HELPER_VERSION,
                "helper_contract": HELPER_CONTRACT, "database_changed": False,
                "acceptance": [
                    {"url_id": index, "expected_status": expected, "observed_status": observed}
                    for index, ((_, expected), observed) in enumerate(
                        zip(_acceptance_table(profile), observed_statuses), 1)
                ],
                "unauthenticated_protected_acceptance": [
                    {"url_id": index, "expected_status": 401, "observed_status": observed}
                    for index, observed in enumerate(unauthenticated_statuses, 1)
                ],
                "active_sha_after_recovery": previous_sha,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            }
            try:
                path, digest = _write_receipt(profile, receipt)
            except Exception:
                return DeploymentResult("FAIL", "receipt_write_failed_after_rollback", application_sha,
                                        None if bootstrap else previous_sha, artifact_sha256)
            return DeploymentResult("FAIL", str(error), application_sha,
                                    None if bootstrap else previous_sha, artifact_sha256, path, digest)
        return DeploymentResult("HOLD", str(error), application_sha, None if bootstrap else previous_sha,
                                artifact_sha256)
    except Exception:
        if bootstrap and bootstrap_state is not None:
            details = _bootstrap_fail_closed(profile, bootstrap_state, activated=activated,
                mutated=database_mutation_started, phase_b=phase_b, failure_cause="backend_internal_error")
            if activated or database_mutation_started:
                return DeploymentResult("FAIL", "bootstrap_recovery_required", application_sha,
                    None, artifact_sha256, failure_cause="backend_internal_error", recovery_details=details)
        if _phase_b_requires_stop(phase_b, database_mutation_started):
            return _stop_after_database_mutation(
                profile, phase_b=phase_b, application_sha=application_sha,
                previous_sha=None if bootstrap else previous_sha, artifact_sha256=artifact_sha256,
                reason_code="backend_internal_error", activated=activated,
            )
        if activated and not bootstrap and previous_sha is not None:
            try:
                _atomic_symlink(profile.releases_dir / previous_sha, profile.application_link,
                                expected_owner_uid=profile.expected_owner_uid)
                _reload_php_fpm(profile)
                active_sha, _active_path, _active_files = _current_release(profile, released=True)
                _require(active_sha == previous_sha, "rollback_verification_failed")
            except Exception:
                return DeploymentResult("FAIL", "rollback_verification_failed", application_sha,
                                        None if bootstrap else previous_sha, artifact_sha256)
            receipt = {
                **vendor_evidence,
                "schema": 1, "profile": profile.name, "result": "FAIL", "reason": "backend_internal_error",
                "application_sha": application_sha, "previous_sha": previous_sha,
                "artifact_sha256": artifact_sha256, "helper_version": HELPER_VERSION,
                "helper_contract": HELPER_CONTRACT, "database_changed": False,
                "acceptance": [
                    {"url_id": index, "expected_status": expected, "observed_status": observed}
                    for index, ((_, expected), observed) in enumerate(
                        zip(_acceptance_table(profile), observed_statuses), 1)
                ],
                "unauthenticated_protected_acceptance": [
                    {"url_id": index, "expected_status": 401, "observed_status": observed}
                    for index, observed in enumerate(unauthenticated_statuses, 1)
                ],
                "active_sha_after_recovery": previous_sha,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            }
            try:
                path, digest = _write_receipt(profile, receipt)
            except Exception:
                return DeploymentResult("FAIL", "receipt_write_failed_after_rollback", application_sha,
                                        None if bootstrap else previous_sha, artifact_sha256)
            return DeploymentResult("FAIL", "backend_internal_error", application_sha,
                                    None if bootstrap else previous_sha, artifact_sha256, path, digest)
        return DeploymentResult("FAIL", "backend_internal_error", application_sha, None if bootstrap else previous_sha,
                                artifact_sha256)
    finally:
        if phase_b is not None:
            try:
                phase_b["transaction"].__exit__(None, None, None)
            except Exception:
                pass
        if lock_fd is not None:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
            finally:
                os.close(lock_fd)



def _bootstrap_full_inventory(tree, read_blob=None):
    try:
        return _TRANSACTION_MODULE.bootstrap_inventory(tree, read_blob)
    except TransactionRefused as error:
        raise DeployRefused(str(error)) from None


def _bootstrap_git_blob(profile, blob):
    if profile.test_only:
        return _run_fixed(["git", "-C", str(profile.test_git_repo), "cat-file", "blob", blob], maximum=4_000_000)
    value = _github_json(f"/repos/{GITHUB_REPOSITORY}/git/blobs/{blob}")
    _require(isinstance(value, dict) and value.get("encoding") == "base64"
             and isinstance(value.get("content"), str), "bootstrap_git_blob_invalid")
    try:
        raw = base64.b64decode(value["content"].replace("\n", ""), validate=True)
    except ValueError:
        raise DeployRefused("bootstrap_git_blob_invalid") from None
    _require(len(raw) <= 4_000_000, "bootstrap_git_blob_invalid")
    return raw


_BOOTSTRAP_MAINTENANCE_KEYS = frozenset({
    "except", "redirect", "refresh", "retry", "secret", "status", "template",
})
_BOOTSTRAP_MAINTENANCE_CANARY = b"WPCG-FIXTURE-CANARY-v1\n"
# The first-install sentinel is a state-directory marker, not Laravel's
# shared-storage ``framework/down`` gate. The Phase B policy pins the latter;
# this name pins the former. They are separate contracts and never alias.
_BOOTSTRAP_MAINTENANCE_NAME = "maintenance"


def _bootstrap_maintenance_content_valid(raw: bytes) -> bool:
    """Only an existing closed-maintenance payload or the measured inert canary.

    The marker is never created, rewritten or removed by bootstrap. This check
    rejects arbitrary bytes that merely happen to sit at the marker path while
    accepting the two reviewed shapes already present on the measured host.
    """
    if raw == _BOOTSTRAP_MAINTENANCE_CANARY:
        return True
    if not 0 < len(raw) <= 4096:
        return False
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        return False
    return (isinstance(value, dict) and set(value) == _BOOTSTRAP_MAINTENANCE_KEYS
            and value.get("status") == 503
            and isinstance(value.get("except"), list)
            and all(item is None or isinstance(item, str) for item in value["except"]))


def _bootstrap_state_fence_specs(profile: StagingProfile, policy) -> tuple[tuple[str, Path, int, int, bytes | None], ...]:
    """The exact existing state-directory entries bootstrap may tolerate.

    Fence markers are existing operator state, not bootstrap-created files. The
    helper neither deletes nor rewrites them; it only proves they are the exact
    trusted, closed markers (and, for the maintenance sentinel, the exact
    reviewed closed payload). Any extra entry, symlink, hardlink, foreign
    owner/mode or wrong bytes refuse before mutation.

    The Phase B policy's ``maintenance_file`` is Laravel's shared-storage
    ``framework/down`` gate and is loaded under a separate contract. The
    bootstrap sentinel is ``<state_dir>/maintenance``; the two path domains are
    deliberately distinct and neither can satisfy the other's check.
    """
    profile_name = _TRANSACTION_MODULE.PROFILE
    _require(profile_name == "production", "bootstrap_production_only")
    marker_gid = 0 if profile.expected_owner_uid == 0 else profile.expected_owner_uid
    specs = (
        ("workers-disabled", Path(policy.worker_disabled_marker), 0o600, marker_gid,
         f"schema=1;profile={profile_name};workers=disabled\n".encode("ascii")),
        ("scheduler-paused", Path(policy.scheduler_paused_marker), 0o600, marker_gid,
         f"schema=1;profile={profile_name};scheduler=paused\n".encode("ascii")),
        (_BOOTSTRAP_MAINTENANCE_NAME, profile.state_dir / _BOOTSTRAP_MAINTENANCE_NAME,
         0o640, profile.php_fpm_gid, None),
    )
    for name, path, _mode, _gid, _expected in specs:
        _require(path.parent == profile.state_dir and path.name == name,
                 "bootstrap_fence_path_invalid")
    return specs


def _bootstrap_absent_baseline(profile: StagingProfile, policy) -> None:
    # No fixture is implicitly trusted by its filename. Fixture pinning is a
    # separate future policy; this foundation accepts genuine absence only.
    _verify_directory_chain(profile.application_link.parent, owner_uid=profile.expected_owner_uid)
    _bootstrap_fixture(profile)
    _verify_directory_chain(profile.state_dir, owner_uid=profile.expected_owner_uid, exact_mode=0o700)
    specs = _bootstrap_state_fence_specs(profile, policy)
    allowed = {"deploy.lock"} | {name for name, _path, _mode, _gid, _expected in specs}
    with os.scandir(profile.state_dir) as scan:
        entries = {entry.name: entry for entry in scan}
    _require(set(entries) <= allowed, "bootstrap_prior_transaction_evidence_present")
    lock = entries.get("deploy.lock")
    if lock is not None:
        lock_info = os.lstat(lock.path)
        _require(stat.S_ISREG(lock_info.st_mode) and not stat.S_ISLNK(lock_info.st_mode)
                 and lock_info.st_uid == profile.expected_owner_uid
                 and stat.S_IMODE(lock_info.st_mode) == 0o600 and lock_info.st_nlink == 1,
                 "bootstrap_deploy_lock_metadata_invalid")
    for name, path, mode, gid, expected in specs:
        _require(name in entries, "bootstrap_fence_marker_missing")
        info = os.lstat(path)
        _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                 and info.st_uid == profile.expected_owner_uid and info.st_gid == gid
                 and stat.S_IMODE(info.st_mode) == mode and info.st_nlink == 1,
                 "bootstrap_fence_marker_metadata_invalid")
        raw = _read_regular_nofollow(path, max_bytes=4096,
                                     expected_uid=profile.expected_owner_uid, expected_mode=mode)
        if expected is not None:
            _require(raw == expected, "bootstrap_fence_marker_bytes_invalid")
        else:
            _require(_bootstrap_maintenance_content_valid(raw),
                     "bootstrap_fence_marker_bytes_invalid")
    _verify_directory_chain(profile.receipts_dir, owner_uid=profile.expected_owner_uid, exact_mode=0o700)
    for path in profile.receipts_dir.iterdir():
        raw = _read_regular_nofollow(path, max_bytes=1_000_000,
                                     expected_uid=profile.expected_owner_uid, expected_mode=0o600)
        receipt = _strict_json(raw)
        _require(receipt.get("operation") == "bootstrap-plan"
                 and receipt.get("result") == "HOLD"
                 and receipt.get("mutation_authorized") is False,
                 "bootstrap_prior_release_evidence_present")


def bootstrap_plan(profile: StagingProfile, *, invoking_uid: int,
                   application_sha: str) -> Mapping[str, object]:
    """Explicit, read-only first-install planning; never authorizes activation.

    This is a complete admission foundation, not a deployment transaction. It
    does not create shared inputs, run PHP/composer/migrations, seed a journal,
    fabricate backup evidence, switch current or open the route.
    """
    identity = {"helper_version": HELPER_VERSION, "helper_contract": HELPER_CONTRACT,
                "helper_artifact_sha256": profile.helper_artifact_sha256}
    lock_fd = None
    try:
        _safe_profile(profile)
        _require(profile.name == "production", "bootstrap_production_only")
        _require(invoking_uid == profile.allowed_uid, "caller_identity_invalid")
        _require(_sha(application_sha, APPLICATION_SHA_RE), "release_identity_invalid")
        _verify_php_fpm_confinement(profile)
        tree = (_local_git_tree(profile, application_sha) if profile.test_only
                else _github_primary_tree(profile, application_sha))
        _verify_primary_ci_and_reviews(profile, application_sha)
        inventory = _bootstrap_full_inventory(tree, lambda path, blob: _bootstrap_git_blob(profile, blob))
        policy = _load_phase_b_policy(profile)
        _bootstrap_absent_baseline(profile, policy)
        lock_fd = os.open(profile.state_dir / "deploy.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        info = os.fstat(lock_fd)
        _require(stat.S_ISREG(info.st_mode) and info.st_uid == profile.expected_owner_uid
                 and stat.S_IMODE(info.st_mode) == 0o600, "deployment_lock_metadata_invalid")
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise DeployRefused("deployment_lock_busy") from None
        _bootstrap_absent_baseline(profile, policy)
        fences = _verify_phase_b_fences(profile, policy)
        _verify_database_socket(profile)
        baseline = _TRANSACTION_MODULE.bootstrap_empty_fingerprint(
            policy, socket_path=_policy_database_socket())
        _verify_database_socket(profile)
        _bootstrap_absent_baseline(profile, policy)
        receipt = {
            "schema": 1, "operation": "bootstrap-plan", "mode": "BOOTSTRAP_ABSENT_READ_ONLY",
            "result": "HOLD", "reason": "bootstrap_mutation_not_implemented",
            "admission": "PASS", "mutation_authorized": False,
            "profile": profile.name, "application_sha": application_sha,
            "helper_version": HELPER_VERSION, "helper_artifact_sha256": profile.helper_artifact_sha256,
            "baseline": baseline, "migration_inventory": inventory,
            "migration_inventory_sha256": _TRANSACTION_MODULE.bootstrap_inventory_digest(inventory),
            "background_fences_sha256": fences,
            "preexisting_backup": {"result": "PASS", "reason": "INDEPENDENTLY_CONFIRMED_EMPTY_TARGET",
                                   "artifact": None},
            "recovery_artifacts": [], "active_release": None,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
        path, digest = _write_receipt(profile, receipt)
        return {**identity, **{key: value for key, value in receipt.items() if key != "migration_inventory"},
                "migration_count": len(inventory), "receipt_path": path, "receipt_sha256": digest}
    except (DeployRefused, TransactionRefused) as error:
        return {**identity, "result": "HOLD", "operation": "bootstrap-plan", "reason": str(error),
                "mutation_authorized": False, "application_sha": application_sha}
    except Exception:
        return {**identity, "result": "HOLD", "operation": "bootstrap-plan", "reason": "bootstrap_observation_failed",
                "mutation_authorized": False, "application_sha": application_sha}
    finally:
        if lock_fd is not None:
            os.close(lock_fd)


# Explicit opt-in bootstrap lifecycle. All mutations remain inside deploy.lock;
# the independent DB transaction keeps per-migration crash/recovery semantics.
_BOOTSTRAP_MODE = "BOOTSTRAP_EMPTY_V1"
_BOOTSTRAP_STATES = {"ADMITTED", "TARGET_READY", "RECOVERY_ARTIFACT_VERIFIED",
                     "LOCAL_ACCEPTANCE_VERIFIED", "PUBLICATION_STARTED", "COMPLETE", "RECOVERY_REQUIRED"}


def _bootstrap_json_hash(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _bootstrap_checkpoint(profile, state, target, **evidence):
    _require(target in _BOOTSTRAP_STATES, "bootstrap_state_invalid")
    _verify_directory_chain(profile.state_dir, owner_uid=profile.expected_owner_uid, exact_mode=0o700)
    updated = {**state, **evidence, "state": target}
    raw = json.dumps(updated, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    temporary = profile.state_dir / f".bootstrap-{os.getpid()}-{time.monotonic_ns()}"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, profile.state_dir / "bootstrap-install.json")
        fd = os.open(profile.state_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        if temporary.exists():
            temporary.unlink()
    state.clear()
    state.update(updated)


def _bootstrap_fixture(profile):
    """Strict Gate 2 cleanup removes both current and the fixture root."""
    _verify_directory_chain(profile.application_link.parent, owner_uid=profile.expected_owner_uid)
    _require(not os.path.lexists(profile.application_link), "bootstrap_current_not_absent")
    _require(not os.path.lexists(profile.releases_dir / "wpcg-fixture"), "bootstrap_fixture_leftover")
    return {"kind": "ABSENT", "target": None}


def _bootstrap_load_policy(profile, application_sha, artifact_sha256):
    _require(profile.phase_b_policy_file is not None and _sha(profile.bootstrap_policy_sha256, SHA256_RE),
             "bootstrap_disabled_or_unpinned")
    path = profile.phase_b_policy_file.with_name("bootstrap-policy.json")
    _verify_directory_chain(path.parent, owner_uid=profile.expected_owner_uid)
    raw = _read_regular_nofollow(path, max_bytes=65536,
                                 expected_uid=profile.expected_owner_uid, expected_mode=0o600)
    _require(hashlib.sha256(raw).hexdigest() == profile.bootstrap_policy_sha256, "bootstrap_policy_hash_mismatch")
    policy = _strict_json(raw)
    _require(set(policy) == {"schema", "enabled", "mode", "application_sha", "artifact_sha256",
                             "migration_inventory_sha256", "shared_env_sha256", "shared_vendor_sha256",
                             "nginx_dump_sha256", "local_port"}
             and policy["schema"] == 1 and policy["enabled"] is True and policy["mode"] == _BOOTSTRAP_MODE
             and policy["application_sha"] == application_sha and policy["artifact_sha256"] == artifact_sha256
             and type(policy["local_port"]) is int and policy["local_port"] == 8443
             and all(_sha(policy[key], SHA256_RE) for key in (
                 "migration_inventory_sha256", "shared_env_sha256", "shared_vendor_sha256", "nginx_dump_sha256")),
             "bootstrap_policy_invalid")
    return policy


def _bootstrap_shared_inputs(profile, policy):
    # Inputs are separately provisioned by root, never composer/npm as root or
    # deploy-owned code. Their exact bytes and lock provenance are both required.
    _verify_shared_inputs(profile)
    raw = _read_regular_nofollow(profile.shared_env_file, max_bytes=65536,
                                 expected_uid=profile.expected_owner_uid, expected_mode=0o640)
    _require(hashlib.sha256(raw).hexdigest() == policy["shared_env_sha256"], "bootstrap_env_identity_mismatch")
    entries = {}
    total_bytes = 0
    for path in sorted(profile.shared_vendor_dir.rglob("*")):
        _require(len(entries) < MAX_ARCHIVE_FILES, "bootstrap_vendor_unbounded")
        info = os.lstat(path)
        _require(info.st_uid == profile.expected_owner_uid and info.st_gid == 0,
                 "bootstrap_vendor_metadata_invalid")
        name = path.relative_to(profile.shared_vendor_dir).as_posix()
        total_bytes += info.st_size
        _require(total_bytes <= MAX_UNPACKED_BYTES, "bootstrap_vendor_unbounded")
        if stat.S_ISDIR(info.st_mode):
            _require(stat.S_IMODE(info.st_mode) == 0o755, "bootstrap_vendor_metadata_invalid")
            entries[name + "/"] = "directory"
        else:
            raw = _read_regular_nofollow(path, max_bytes=MAX_ARCHIVE_BYTES,
                                         expected_uid=profile.expected_owner_uid, expected_mode=0o644)
            _require(info.st_nlink == 1, "bootstrap_vendor_metadata_invalid")
            entries[name] = hashlib.sha256(raw).hexdigest()
    _require(_bootstrap_json_hash(entries) == policy["shared_vendor_sha256"], "bootstrap_vendor_identity_mismatch")
    for name in ("framework", "framework/cache", "framework/cache/data", "framework/sessions", "framework/views", "logs"):
        directory = profile.shared_storage_dir / name
        item = _lstat(directory, "bootstrap_storage_missing")
        _require(stat.S_ISDIR(item.st_mode) and item.st_uid == profile.php_fpm_uid
                 and item.st_gid == profile.php_fpm_gid and stat.S_IMODE(item.st_mode) == 0o2770,
                 "bootstrap_storage_metadata_invalid")


def _bootstrap_verify_inventory(profile, candidate, manifest):
    _require(manifest.get("installation_mode") == _BOOTSTRAP_MODE
             and manifest.get("base_application_sha") == manifest.get("application_sha"),
             "bootstrap_full_inventory_required")
    tree = (_local_git_tree(profile, manifest["application_sha"]) if profile.test_only
            else _github_primary_tree(profile, manifest["application_sha"]))
    inventory = _bootstrap_full_inventory(tree, lambda path, blob: _read_regular_nofollow(
        candidate / path, max_bytes=4_000_000,
        expected_uid=profile.expected_owner_uid, expected_mode=0o644))
    expected = [{"name": item["name"], "sha256": item["sha256"]} for item in inventory]
    _require(manifest.get("database_migrations") == expected, "bootstrap_migration_inventory_mismatch")
    policy = _bootstrap_load_policy(profile, manifest["application_sha"], manifest["artifact_sha256"]
                                    if "artifact_sha256" in manifest else _strict_json(
                                        _read_regular_nofollow(profile.state_dir / "bootstrap-install.json", max_bytes=65536,
                                                              expected_uid=profile.expected_owner_uid, expected_mode=0o600))["artifact_sha256"])
    inventory_digest = _TRANSACTION_MODULE.bootstrap_inventory_digest(inventory)
    _require(inventory_digest == policy["migration_inventory_sha256"], "bootstrap_inventory_policy_mismatch")
    _require(manifest.get("migration_inventory_sha256") == inventory_digest,
             "bootstrap_inventory_manifest_digest_mismatch")
    _bootstrap_shared_inputs(profile, policy)
    # A freshly extracted staging tree has no shared links yet; a resumed
    # published candidate does. Verify the bridge whenever it is attached.
    _verify_shared_vendor_for_lock(
        profile, candidate, require_bridge=os.path.lexists(candidate / "vendor"))
    return inventory


def _bootstrap_recover_postmigration_backup(profile, state, db_policy):
    """Fixed recovery for the measured post-migration SQL-guard false positive.

    Never rerun target DDL, change a cursor, discard an original backup, or
    accept a caller-supplied proof. Both real isolated restores must equal the
    last durable migration checkpoint before either recovery state can advance.
    Caller already holds deploy.lock and has verified CI/reviews/shared inputs.
    """
    _require(state.get("state") == "RECOVERY_REQUIRED"
             and state.get("failure_cause") == "phase_b_backup_sql_unsafe"
             and state.get("application_sha") == _RESUME_2130_APP
             and state.get("artifact_sha256") == _RESUME_2130_ARTIFACT
             and not state.get("recovery_artifacts"), "postmigration_recovery_state_invalid")
    txid = state.get("database_transaction_id")
    _require(isinstance(txid, str) and re.fullmatch(r"[0-9a-f]{32}", txid) is not None,
             "postmigration_recovery_identity_invalid")
    transaction = None
    try:
        raw = _read_regular_nofollow(profile.state_dir / ("db-release-" + txid + ".json"),
                                    max_bytes=262144, expected_uid=0, expected_mode=0o600)
        journal = _strict_json(raw)
        _require(journal.get("application_sha") == state["application_sha"]
                 and journal.get("artifact_sha256") == state["artifact_sha256"]
                 and journal.get("transaction_id") == txid, "postmigration_recovery_identity_invalid")
        identity = _TRANSACTION_MODULE.TransactionIdentity(**{key: journal[key] for key in (
            "application_sha", "previous_sha", "artifact_sha256", "backup_sha256",
            "backup_filename", "mysql_uuid_sha256", "migrations")})
        identity = _TRANSACTION_MODULE.TransactionIdentity(
            application_sha=identity.application_sha, previous_sha=identity.previous_sha,
            artifact_sha256=identity.artifact_sha256, backup_sha256=identity.backup_sha256,
            backup_filename=identity.backup_filename, mysql_uuid_sha256=identity.mysql_uuid_sha256,
            migrations=tuple(identity.migrations))
        transaction = DatabaseReleaseTransaction(profile.state_dir, identity)
        transaction.__enter__()
        _require(transaction.transaction_id == txid, "postmigration_recovery_identity_invalid")
        transaction._validate_state(journal)
        _require(transaction.state == journal, "postmigration_recovery_journal_changed")
        _require(journal["state"] == "RECOVERY_REQUIRED"
                 and journal["migration_cursor"] == len(journal["migrations"])
                 and journal["evidence"].get("recovery_required") == {
                     "reason": "phase_b_backup_sql_unsafe"}
                 and journal["migration_before"] is None and journal["migration_started_at"] is None
                 and "MIGRATIONS_VERIFIED" in journal["evidence"],
                 "postmigration_recovery_state_invalid")
        last = journal["evidence"]["migration:" + journal["migrations"][-1]]
        keys = ("schema_sha256", "ledger_sha256", "data_sha256")
        expected = {key: last[key] for key in keys}
        _verify_phase_b_fences(profile, db_policy)
        _verify_database_socket(profile)
        target = database_fingerprint(db_policy, database=DATABASE, isolated=False)
        _require({key: target[key] for key in keys} == expected
                 and list(target["migrations"]) == journal["migrations"],
                 "postmigration_recovery_target_drift")
        history_path, history_sha = _write_receipt(profile, {
            "operation": "postmigration-recovery-original-journals", "bootstrap": dict(state),
            "application_sha": state["application_sha"], "artifact_sha256": state["artifact_sha256"],
            "result": "HISTORY_PRESERVED", "completed_at": datetime.now(timezone.utc).isoformat(),
            "database": journal, "database_journal_sha256": hashlib.sha256(raw).hexdigest()})
        backup, backup_sha = create_database_backup(db_policy, application_sha=state["application_sha"])
        _cleanup_isolated_databases_verified(profile, db_policy, txid)
        _verify_isolated_database_socket()
        names = _bootstrap_restore_recovery(profile, db_policy, backup, txid, state)
        restored = []
        for name in names:
            observed = database_fingerprint(db_policy, database=name, isolated=True)
            item = {key: observed[key] for key in keys}
            _require(item == expected and list(observed["migrations"]) == journal["migrations"],
                     "postmigration_recovery_restore_mismatch")
            restored.append(item)
        _require(len(restored) == 2, "postmigration_recovery_restore_mismatch")
        _bootstrap_cleanup_restore_definer(profile, db_policy, txid, state)
        _verify_phase_b_fences(profile, db_policy)
        _verify_database_socket(profile)
        after = database_fingerprint(db_policy, database=DATABASE, isolated=False)
        _require({key: after[key] for key in keys} == expected
                 and list(after["migrations"]) == journal["migrations"],
                 "postmigration_recovery_target_drift")
        proof = {"schema": 1, "transaction_id": txid, "target": expected,
                 "restored": restored, "cleanup_verified": True, "backup_sha256": backup_sha,
                 "original_journals_receipt": history_path, "original_journals_sha256": history_sha}
        proof_path, proof_sha = _write_receipt(profile, {
            "operation": "postmigration-backup-recovery", "result": "RECOVERY_VERIFIED", **proof,
            "application_sha": state["application_sha"], "artifact_sha256": state["artifact_sha256"],
            "completed_at": datetime.now(timezone.utc).isoformat()})
        proof["receipt_sha256"] = proof_sha
        transaction.resume_verified_postmigration_backup_recovery(proof)
        _bootstrap_checkpoint(profile, state, "ADMITTED", failure_cause=None,
            reason="verified_postmigration_backup_recovery", database_journal="MIGRATIONS_VERIFIED",
            postmigration_recovery_receipt=proof_path, postmigration_recovery_sha256=proof_sha,
            recovery_artifacts=[{"path": str(backup), "sha256": backup_sha, "restore_verified": True}])
    finally:
        if transaction is not None:
            transaction.__exit__(None, None, None)


def _bootstrap_admit(profile, *, application_sha, artifact_sha256):
    _require(profile.name == "production", "bootstrap_production_only")
    policy = _bootstrap_load_policy(profile, application_sha, artifact_sha256)
    _verify_primary_ci_and_reviews(profile, application_sha)
    _bootstrap_shared_inputs(profile, policy)
    db_policy = _load_phase_b_policy(profile)
    _require(db_policy.credentials.get("rehearsal_admin") is not None,
             "phase2b_rehearsal_admin_unavailable")
    _require(db_policy.restore_socket == _TRANSACTION_MODULE.PHASE2B_RESTORE_SOCKET,
             "phase2b_rehearsal_socket_unavailable")
    _verify_isolated_database_socket()
    _phase2b_isolated_identity(db_policy)
    _phase2b_socket_identity(db_policy)
    _verify_phase_b_fences(profile, db_policy)
    dump = _run_fixed(["/usr/sbin/nginx", "-T"], timeout=15, maximum=2_000_000)
    _bootstrap_verify_nginx(profile, profile.releases_dir / application_sha, policy, dump)
    _bootstrap_public_closed(profile)
    _require(not list(profile.state_dir.glob(".bootstrap-*")), "bootstrap_journal_write_interrupted")
    path = profile.state_dir / "bootstrap-install.json"
    if os.path.lexists(path):
        state = _strict_json(_read_regular_nofollow(path, max_bytes=65536,
                                                   expected_uid=profile.expected_owner_uid, expected_mode=0o600))
        _require(state.get("schema") == 1 and state.get("mode") == _BOOTSTRAP_MODE
                 and state.get("application_sha") == application_sha
                 and state.get("artifact_sha256") == artifact_sha256
                 and state.get("policy_sha256") == profile.bootstrap_policy_sha256
                 and state.get("state") in _BOOTSTRAP_STATES, "bootstrap_journal_identity_mismatch")
        if state["state"] == "RECOVERY_REQUIRED":
            _bootstrap_recover_postmigration_backup(profile, state, db_policy)
        _require(state["state"] != "RECOVERY_REQUIRED", "bootstrap_manual_recovery_required")
        if state["state"] == "PUBLICATION_STARTED":
            _bootstrap_fail_closed(profile, state, activated=True, mutated=True,
                                   failure_cause="publication_interrupted")
            raise DeployRefused("bootstrap_manual_recovery_required")
        if state["state"] != "COMPLETE":
            if not list(profile.state_dir.glob("db-release-*.json")):
                _verify_database_socket(profile)
                baseline = _TRANSACTION_MODULE.bootstrap_empty_fingerprint(db_policy, socket_path=_policy_database_socket())
                _verify_database_socket(profile)
                _require(baseline == state["baseline"], "bootstrap_empty_baseline_changed")
            _require(_bootstrap_fixture(profile) == state["fixture"], "bootstrap_fixture_changed")
        return policy, state
    _bootstrap_absent_baseline(profile, db_policy)
    fixture = _bootstrap_fixture(profile)
    _verify_database_socket(profile)
    baseline = _TRANSACTION_MODULE.bootstrap_empty_fingerprint(db_policy, socket_path=_policy_database_socket())
    _verify_database_socket(profile)
    state = {"schema": 1, "mode": _BOOTSTRAP_MODE, "application_sha": application_sha,
             "artifact_sha256": artifact_sha256, "policy_sha256": profile.bootstrap_policy_sha256,
             "baseline": baseline, "fixture": fixture, "preexisting_backup": None, "recovery_artifacts": []}
    _bootstrap_checkpoint(profile, state, "ADMITTED")
    return policy, state


def _bootstrap_listen(head):
    _require(len(head) >= 2 and head[0] == "listen", "bootstrap_nginx_listen_invalid")
    endpoint, flags = head[1], head[2:]
    _require(all(flag in {"ssl", "default_server", "http2", "reuseport", "ipv6only=on", "ipv6only=off"}
                 or re.fullmatch(r"backlog=[0-9]+", flag) for flag in flags),
             "bootstrap_nginx_listen_invalid")
    if endpoint.isdigit():
        address, port = "*", int(endpoint)
    else:
        match = re.fullmatch(r"(\[[0-9a-fA-F:]+\]|[0-9.]+|\*):([0-9]+)", endpoint)
        _require(match is not None, "bootstrap_nginx_listen_invalid")
        address, port = match[1], int(match[2])
    _require(0 < port <= 65535, "bootstrap_nginx_listen_invalid")
    return address, port, "ssl" in flags


def _bootstrap_verify_nginx(profile, candidate, policy, dump):
    _require(hashlib.sha256(dump).hexdigest() == policy["nginx_dump_sha256"], "bootstrap_nginx_pin_mismatch")
    sources = _nginx_dump_sources(dump)
    matched, public = [], []
    for path, source in sources.items():
        parsed = _nginx_expand(_nginx_parse(source), source_path=path, sources=sources, stack=())
        for head, children in parsed:
            if head != ["server"] or children is None:
                continue
            direct = [head for head, _ in children]
            names = [h[1:] for h in direct if h and h[0] == "server_name"]
            listens = [_bootstrap_listen(h) for h in direct if h and h[0] == "listen"]
            local = ("127.0.0.1", 8443, True)
            if local in listens:
                _require(names == [[APPLICATION_HOST]] and ["root", str(candidate / "public")] in direct,
                         "bootstrap_local_vhost_identity_invalid")
                _require(listens == [local], "bootstrap_local_vhost_not_loopback")
                fastcgi = [h for h, _ in _nginx_walk(children) if h and h[0] == "fastcgi_pass"]
                _require(fastcgi and all(h == ["fastcgi_pass", "unix:" + EXPECTED_FPM_SOCKET] for h in fastcgi),
                         "bootstrap_local_fpm_mismatch")
                matched.append(children)
            elif any(APPLICATION_HOST in group for group in names):
                # Refuse HTTP/alternate public listeners for this production host.
                _require(names == [[APPLICATION_HOST]] and listens
                         and all(port == 443 and ssl for address, port, ssl in listens)
                         and ["return", "404"] in direct, "bootstrap_public_route_not_closed")
                public.append(children)
    _require(len(matched) == 1 and len(public) == 1, "bootstrap_local_vhost_missing_or_ambiguous")


def _bootstrap_http_acceptance(profile, candidate, policy):
    # --connect-to pins TCP peer while the canonical URL supplies Host and SNI. Normal
    # certificate verification remains enabled; proxy environment is disabled.
    dump = _run_fixed(["/usr/sbin/nginx", "-T"], timeout=15, maximum=2_000_000)
    _bootstrap_verify_nginx(profile, candidate, policy, dump)
    statuses = []
    for url, expected in profile.acceptance_urls:
        suffix = url.removeprefix("https://" + APPLICATION_HOST)
        _require(suffix.startswith("/") and "@" not in url, "bootstrap_acceptance_url_invalid")
        for local in (False, True):
            probe_url = "https://" + APPLICATION_HOST + suffix
            argv = ["/usr/bin/curl", "--silent", "--show-error", "--noproxy", "*", "--proto", "=https",
                    "--connect-timeout", "3", "--max-time", "10", "--max-filesize", str(MAX_HTTP_BODY_BYTES),
                    "--output", "/dev/null", "--write-out", "%{http_code}"]
            # Both route-closure and local acceptance target the same host's
            # loopback listener. No DNS drift or external proxy can supply PASS.
            argv += ["--connect-to", f"{APPLICATION_HOST}:443:127.0.0.1:{8443 if local else 443}", probe_url]
            raw = _bootstrap_curl(argv)
            _require(raw == str(expected if local else 404).encode(),
                     "bootstrap_local_acceptance_failed" if local else "bootstrap_public_route_not_closed")
            if local:
                statuses.append(expected)
    return tuple(statuses)


def _bootstrap_gate_before_publication(profile, final, policy, state, phase_b):
    _require(phase_b is not None and phase_b["transaction"].state["state"] == "MIGRATIONS_VERIFIED",
             "bootstrap_target_migrations_unverified")
    _bootstrap_checkpoint(profile, state, "TARGET_READY", database_transaction_id=phase_b["transaction"].transaction_id)
    db_policy = phase_b["policy"]
    _verify_database_socket(profile)
    artifacts = state.get("recovery_artifacts", [])
    if artifacts:
        _require(len(artifacts) == 1, "bootstrap_recovery_artifact_ambiguous")
        backup_path = Path(artifacts[0]["path"])
        _require(backup_path.parent == db_policy.backup_directory,
                 "bootstrap_recovery_artifact_path_invalid")
        backup_sha = artifacts[0]["sha256"]
    else:
        # Intent is durable before invoking the dump writer. A crash in this window
        # cannot safely identify a complete artifact: refuse automatic recapture.
        _require(not state.get("recovery_capture_started"), "bootstrap_recovery_capture_interrupted")
        _bootstrap_checkpoint(profile, state, "TARGET_READY", recovery_capture_started=True)
        backup_path, backup_sha = create_database_backup(db_policy, application_sha=state["application_sha"])
        _bootstrap_checkpoint(profile, state, "TARGET_READY", recovery_artifacts=[{
            "path": str(backup_path), "sha256": backup_sha, "restore_verified": False}])
    checked_sha, _size = _verify_backup_sql(backup_path, expected_uid=profile.expected_owner_uid, expected_mode=0o600)
    _require(checked_sha == backup_sha, "bootstrap_postmutation_backup_mismatch")
    # Restore the actual post-mutation dump and compare schema/ledger/data; this
    # is recovery evidence, separate from the pre-mutation empty observation.
    txid = phase_b["transaction"].transaction_id
    _cleanup_isolated_databases_verified(profile, db_policy, txid)
    _verify_isolated_database_socket()
    _phase2b_isolated_identity(db_policy)
    restored_name, _ = _bootstrap_restore_recovery(profile, db_policy, backup_path, txid, state)
    target = database_fingerprint(db_policy, database=DATABASE, isolated=False)
    restored = database_fingerprint(db_policy, database=restored_name, isolated=True)
    _require(all(target[key] == restored[key] for key in ("schema_sha256", "ledger_sha256", "data_sha256")),
             "bootstrap_postmutation_restore_mismatch")
    recovery = {"path": str(backup_path), "sha256": backup_sha,
                "restore_verified": True, "restore_fingerprint_sha256": _bootstrap_json_hash({key: restored[key] for key in (
                    "schema_sha256", "ledger_sha256", "data_sha256")})}
    _bootstrap_checkpoint(profile, state, "RECOVERY_ARTIFACT_VERIFIED", recovery_artifacts=[recovery])
    _bootstrap_cleanup_restore_definer(profile, db_policy, txid, state)
    recovery["definer_lifecycle"] = {
        "account": state.get("restore_definer_verified_account"),
        "import_role": state.get("restore_import_role"),
        "cleanup_verified": state.get("restore_definer_cleanup_verified", False)}
    _bootstrap_checkpoint(profile, state, "RECOVERY_ARTIFACT_VERIFIED", recovery_artifacts=[recovery])
    _verify_runtime(profile, final, bootstrap_policy=policy)
    # The public Nginx route remains 404. Removing Laravel's maintenance file
    # enables only the reviewed loopback vhost; it does not open a public route.
    gate = phase_b["maintenance_gate"]
    _remove_maintenance_gate(profile, gate)
    try:
        statuses = _bootstrap_http_acceptance(profile, final, policy)
        _verify_php_fpm_confinement(profile)
        _verify_phase_b_fences(profile, db_policy)
        _bootstrap_checkpoint(profile, state, "LOCAL_ACCEPTANCE_VERIFIED", local_statuses=list(statuses))
    finally:
        # Main activation consumes this new exact gate token later.
        phase_b["maintenance_gate"] = _ensure_maintenance_gate_closed(profile)


def _bootstrap_fail_closed(profile, state, *, activated, mutated=False, phase_b=None, failure_cause="backend_internal_error"):
    # Never invent an old SHA or claim a database rollback. Preserve actual
    # post-mutation evidence even when its restore could not be verified.
    if activated or mutated:
        evidence = {"reason": "publication_interrupted" if activated else "target_recovery_required",
                    "failure_cause": failure_cause}
        try:
            _ensure_maintenance_gate_closed(profile)
            evidence["maintenance_close"] = "VERIFIED"
        except Exception:
            evidence["maintenance_close"] = "FAILED"
        if not state.get("recovery_artifacts") and not state.get("recovery_capture_started") and phase_b is not None:
            try:
                _bootstrap_checkpoint(profile, state, "RECOVERY_REQUIRED", recovery_capture_started=True,
                                      failure_cause=failure_cause)
                _verify_database_socket(profile)
                path, sha = create_database_backup(phase_b["policy"], application_sha=state["application_sha"])
                verified, _ = _verify_backup_sql(path, expected_uid=profile.expected_owner_uid, expected_mode=0o600)
                _require(sha == verified, "bootstrap_recovery_capture_hash_mismatch")
                evidence["recovery_artifacts"] = [{"path": str(path), "sha256": sha, "restore_verified": False}]
                evidence["recovery_capture"] = "CAPTURED_NOT_RESTORED"
            except Exception:
                evidence["recovery_capture"] = "FAILED"
        if phase_b is not None:
            try:
                tx = phase_b["transaction"]
                if tx.state["state"] not in {"COMPLETE", "RECOVERY_REQUIRED"}:
                    tx.mark_recovery_required(failure_cause)
                evidence["database_journal"] = "MARKED"
            except Exception:
                evidence["database_journal"] = "FAILED"
        if state.get("restore_definer_created") and phase_b is not None:
            try:
                _bootstrap_cleanup_restore_definer(profile, phase_b["policy"],
                    phase_b["transaction"].transaction_id, state)
                evidence["restore_definer_cleanup"] = "VERIFIED"
            except Exception:
                evidence["restore_definer_cleanup"] = "FAILED"
        try:
            _bootstrap_checkpoint(profile, state, "RECOVERY_REQUIRED", **evidence)
            evidence["bootstrap_journal"] = "MARKED"
        except Exception:
            # Keep structured failure available even when durable storage itself fails.
            evidence["bootstrap_journal"] = "FAILED"
            state.update(evidence, state="RECOVERY_REQUIRED", recovery_journal="FAILED")
        return {"cause": "bootstrap_recovery_required", **evidence}


def _bootstrap_public_closed(profile):
    for url, _ in profile.acceptance_urls:
        _require(url.startswith("https://" + APPLICATION_HOST + "/"), "bootstrap_acceptance_url_invalid")
        raw = _bootstrap_curl(["/usr/bin/curl", "--silent", "--show-error", "--noproxy", "*", "--proto", "=https",
            "--connect-timeout", "3", "--max-time", "10", "--max-filesize", str(MAX_HTTP_BODY_BYTES),
            "--output", "/dev/null", "--write-out", "%{http_code}",
            "--resolve", f"{APPLICATION_HOST}:443:127.0.0.1", url])
        _require(raw == b"404", "bootstrap_public_route_not_closed")


def _bootstrap_curl(argv):
    # curl diagnostics can exceed the three-byte status output. Never expose them.
    try:
        raw = _run_fixed(argv, timeout=12, maximum=16384)
    except DeployRefused:
        raise DeployRefused("bootstrap_https_probe_failed") from None
    _require(re.fullmatch(rb"[0-9]{3}", raw) is not None, "bootstrap_https_status_invalid")
    return raw


def _bootstrap_restore_recovery(profile, policy, backup, txid, state):
    """Restore foreign-definer triggers using only the pinned isolated administrator.

    Never grant privileges to the application or relax binary logging. A durable
    intent and exclusive deployment lock bound account creation to this dump.
    Ambiguous interrupted account creation requires operator recovery.
    """
    _verify_isolated_database_socket()
    _phase2b_socket_identity(policy)
    admin = _phase2b_admin_credential(policy)
    definer = _phase2b_expected_definer(profile)
    user, host = definer.split("@", 1)
    account = _phase2b_sql_account(user, host)
    _require(user.casefold() not in {policy.credentials[role]["username"].casefold()
        for role in ("target", "isolated", "rehearsal_admin")}, "bootstrap_restore_definer_identity_invalid")
    _require(not state.get("restore_definer_intent"), "bootstrap_restore_definer_recovery_required")
    _require(not _phase2b_account_present(policy, user, host), "bootstrap_restore_definer_preexisting")
    grants = _phase2b_socket_query(policy, admin, "SHOW GRANTS FOR CURRENT_USER();").decode("ascii", "strict")
    # Explicit admin capability; no temporary elevation of a persistent app user.
    privileges = set()
    for line in grants.splitlines():
        match = re.match(r"^GRANT (.+) ON \*\.\* TO ", line)
        if match:
            privileges.update(part.strip() for part in match[1].split(","))
    _require(("ALL PRIVILEGES" in privileges or "SUPER" in privileges)
             and "SET_ANY_DEFINER" in privileges,
             "bootstrap_restore_admin_privileges_unproven")
    _bootstrap_checkpoint(profile, state, state["state"], restore_definer_intent=definer,
                          restore_definer_verified_account=definer,
                          restore_import_role="ISOLATED_REHEARSAL_ADMIN",
                          restore_definer_cleanup_verified=False)
    _phase2b_socket_query(policy, admin, "CREATE USER " + account + " ACCOUNT LOCK;")
    _bootstrap_checkpoint(profile, state, state["state"], restore_definer_created=True)
    names = tuple(_TRANSACTION_MODULE._database_name(role, txid) for role in ("restore", "rehearsal"))
    for database in names:
        _phase2b_socket_query(policy, admin,
            "GRANT SELECT, TRIGGER ON `" + database.replace("_", "\\_") + "`.* TO " + account + ";")
    return restore_backup_to_isolated(policy, backup, txid, import_credential=admin)


def _bootstrap_cleanup_restore_definer(profile, policy, txid, state):
    _cleanup_isolated_databases_verified(profile, policy, txid)
    if state.get("restore_definer_created"):
        _verify_isolated_database_socket()
        _phase2b_socket_identity(policy)
        user, host = state["restore_definer_intent"].split("@", 1)
        _phase2b_socket_query(policy, _phase2b_admin_credential(policy),
                            "DROP USER " + _phase2b_sql_account(user, host) + ";")
        _require(not _phase2b_account_present(policy, user, host), "bootstrap_restore_definer_cleanup_failed")
        _bootstrap_checkpoint(profile, state, state["state"], restore_definer_cleanup_verified=True,
                              restore_definer_created=False, restore_definer_intent=None)
