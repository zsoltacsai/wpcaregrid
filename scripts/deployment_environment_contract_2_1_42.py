#!/usr/bin/env python3
"""Immutable, fail-closed production identity contract for helper 2.1.42 (GO-13, GO-20 PHP 8.5).

Successor of ``deployment_environment_contract.py``. That module stays
byte-identical because earlier helper manifests pin its hash. This module is
used only by production helper 2.1.42 and only resolves the ``production``
profile.

Successor of ``deployment_environment_contract_2_1_27.py`` (unchanged and
still installed, byte-identical). Helper 2.1.42 keeps the fresh post-upgrade
1.0.2 admission consumer and every 2.1.27 runtime fix and security gate. It
binds the generation root beneath releases and updates versioned install paths.
The admission, confinement and host pins remain unchanged. It binds the exact security profiles of composite
package **1.0.31**
(``deploy/php-fpm-confinement/1.0.31``) together with the four required prior
service files from **1.0.30**: 1.0.31 ships only AppArmor profiles, the pinned
seccomp filter and the disposable-VM harness, and deliberately no service unit,
FPM config or Nginx drop-in. The same production
identity model and three transient classes are retained, including ``production-phase2b-cli``,
whose exact execute-only profile can reach only the isolated restore socket. Production
still runs ``wpcaregrid-production-php8.5-fpm.service`` on
``/run/php/wpcaregrid-production-php8.5-fpm.sock`` (``php_version`` ``8.5``,
``/usr/sbin/php-fpm8.5``), and every transient production CLI class runs
``/usr/bin/php8.5``. Production FPM and Nginx remain the only required service roles. The
stock ``php8.5-fpm.service`` cgroup is inventoried as a forbidden sentinel, not as a role.

Differences from the original contract:

* No new users, groups or FPM UID. Production PHP-FPM keeps the shared
  ``www-data`` identity (33/33). That identity is accepted **only** together
  with an exact PHP-FPM confinement binding (``php_fpm_confinement``) whose
  package/file pin is compiled here, and only while a root-collected
  observation of the host passes ``verify_confinement_observation``.
* The existing ``deploy`` account is the production *transfer* identity only:
  it may own the incoming transfer directory and nothing else. Privileged
  production operations are run directly by the Owner-controlled root
  console (``privileged_invocation = "root-console-direct"``), never through
  sudo.

The confinement pin (``CONFINEMENT_PIN``) binds the immutable side-by-side
Workstream B security package **1.0.31** and, explicitly, the four prior
service files from **1.0.30**: both Git tree objects, both ``SHA256SUMS``
digests, the exact ten installed files, the two service roles and the three
transient production CLI classes. 1.0.31 contributes the six AppArmor profiles
and the pinned AF_NETLINK seccomp filter; 1.0.30 contributes the production FPM
unit/master/pool and the Nginx confinement drop-in. Service and transient role
bindings are unchanged from 1.0.30. There is no unset/placeholder pin. A pin
that does not exactly match this module still refuses with
``confinement_package_pin_invalid``.

The pinned AF_NETLINK filter is installed at
``/usr/lib/wpcaregrid/seccomp/netlink-deny-x86_64.bpf`` and loaded by
``setpriv --seccomp-filter ... --no-new-privs``; the same ``setpriv`` call then
drops to ``www-data`` with ``--reuid``/``--regid``/``--init-groups`` and clears
every capability set with ``--bounding-set=-all``/``--inh-caps=-all``/
``--ambient-caps=-all`` before ``aa-exec`` for all three production CLI classes.
The exact command is pinned to util-linux 2.41.3 from the VM's apt snapshot.
PAM (``runuser``) is
deliberately absent: libpam opens an ``AF_NETLINK`` audit socket for its
``setcred`` record, which the pinned filter refuses with EPERM, so a PAM
credential drop cannot run under this filter without losing the audit record
or the login. Its bytes, path, x86_64 architecture, credential drop, tool
support and loaded order are part of the binding.

Deployment consumption is **not** a boolean. Helper 2.1.21 compiled a fixed
false refusal constant and refused every enabled policy. 2.1.27 removed that
constant entirely and 2.1.42 keeps it removed. An enabled policy is refused unless the
helper's root-owned entrypoint binds the exact, hash-verified
``confinement_admission`` module and its pinned sibling ``PINS.json``,
and ``pinned_admit_record`` re-verifies the installed admission record,
the reviewed evidence digest, the 1.0.31 package/service/seccomp/DB pins, the
measured host identity, the bounded activation window and the exact
authorization digest at consumption time.

The admission record is a consumption decision under the recorded general Owner
activation authority. It is not a fabricated human exact-digest approval, it is
not a route or database authorization, and it does not rewrite the measured
evidence (which keeps ``deployment_consumption_enabled: false``,
``owner_acceptance: null`` and ``live_acceptance: NOT_RUN``).

Apart from that consumer binding this module is pure policy: it never loads a
profile or starts a service. Observation data is collected as root by the
helper backend. The admission consumer performs the explicitly required host
and record checks through the pinned 1.0.31 implementations.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Mapping


class EnvironmentRefused(ValueError):
    """A stable, non-sensitive reason an environment contract was rejected."""


CONTRACT_VERSION = "2.1.42"
POLICY_SCHEMA = 2
# The confinement binding gained a package tree id, the split build CLI profile and
# explicit transient-class bindings in GO-14; the previous shape is not accepted.
CONFINEMENT_SCHEMA = 3
OBSERVATION_SCHEMA = 3
PRIVILEGED_INVOCATION = "root-console-direct"
TRANSFER_USER = "deploy"
WWW_DATA_UID = 33
WWW_DATA_GID = 33
# Production database access from the deploy CLI is Unix-socket only (Owner decision:
# the deploy-CLI profile has no network). Source default from the repository's
# production MySQL instance contract (scripts/production_g1_mysql_contract.py,
# instance "wpcaregrid-production"); NOT yet verified on any host. The root policy
# must name exactly this path; the helper verifies on the host that this path is the
# one listening socket of that instance's mysqld, and refuses otherwise. No TCP fallback.
PRODUCTION_DATABASE_SOCKET = "/run/mysqld/wpcaregrid-production.sock"
# The isolated restore instance's socket. Only the new production-phase2b-cli transient profile may
# reach it; the deploy and build profiles explicitly deny it. The Phase 2B rehearsal runner embeds
# this path literally and has no host/port or TCP fallback.
ISOLATED_DATABASE_SOCKET = "/run/mysqld/wpcaregrid-production-restore.sock"
PRODUCTION_DATABASE_UNIT = "mysql@wpcaregrid-production.service"
PRODUCTION_DATABASE_EXECUTABLE = "/usr/sbin/mysqld"
# The isolated restore instance is the same pinned G1 mysqld binary under its own unit.
# The helper verifies the restore socket (type, mysql ownership, single listening inode)
# and this unit's active MainPID/executable/fd before any admin query through it.
ISOLATED_DATABASE_UNIT = "mysql@wpcaregrid-production-restore.service"
ISOLATED_DATABASE_EXECUTABLE = "/usr/sbin/mysqld"
# Other instances' sockets on the same host (shared distribution instance, restore instance).
FOREIGN_DATABASE_SOCKETS = frozenset({"/run/mysqld/mysqld.sock", "/run/mysqld/wpcaregrid-production-restore.sock"})
# Identities that already exist on the shared host and must never be reused as
# the production transfer identity.
STAGING_NEXT_DEPLOY_UID = 996

# Installed paths, units and profile names follow the merged Workstream B
# security package 1.0.31 profiles plus the required 1.0.30 service files
# (deploy/php-fpm-confinement/1.0.31 and 1.0.30): the original structure, the
# split production CLI profiles
# wpcaregrid-php-cli-production-deploy (runtime probe only) and
# wpcaregrid-php-cli-production-build (offline package:discover/config:cache),
# and the pinned AF_NETLINK seccomp filter.
PRODUCTION_VENDOR_GENERATIONS_ROOT = "/var/www/wpcaregrid-production/releases/.vendor-generations"
_APPARMOR = "/etc/apparmor.d"
_SYSTEMD = "/etc/systemd/system"
_P_PROFILE = f"{_APPARMOR}/wpcaregrid-php-fpm-production"
_COMMON = f"{_APPARMOR}/abstractions/wpcaregrid-php-fpm-common"
_X_PROFILE = f"{_APPARMOR}/wpcaregrid-nginx"
_P_PROFILE = f"{_APPARMOR}/wpcaregrid-php-fpm-production"
_P_UNIT = f"{_SYSTEMD}/wpcaregrid-production-php8.5-fpm.service"
_X_DROPIN = f"{_SYSTEMD}/nginx.service.d/90-wpcaregrid-confinement.conf"
_D_PROFILE = f"{_APPARMOR}/wpcaregrid-php-cli-production-deploy"
_B_PROFILE = f"{_APPARMOR}/wpcaregrid-php-cli-production-build"
_Q_PROFILE = f"{_APPARMOR}/wpcaregrid-php-cli-production-phase2b"
_P_MASTER = "/etc/php/8.5/fpm-wpcaregrid-production/php-fpm.conf"
_P_POOL = "/etc/php/8.5/fpm-wpcaregrid-production/pool.d/wpcaregrid-production.conf"

CONFINEMENT_FILES: tuple[str, ...] = (
    _COMMON, _X_PROFILE, _B_PROFILE, _D_PROFILE, _Q_PROFILE, _P_PROFILE, _P_MASTER, _P_POOL, _X_DROPIN, _P_UNIT,
)

# 1.0.31 is the security-profile package: it carries the six AppArmor profiles,
# the pinned seccomp filter and the disposable-VM harness, but no service unit,
# FPM master/pool or Nginx drop-in. Those four installed service files stay
# bound byte-for-byte to the immutable prior 1.0.30 package.
SERVICE_SOURCE_PACKAGE_VERSION = "1.0.30"
SERVICE_SOURCE_SHA256SUMS_SHA256 = "2585b44ff45142f83486e3c7f1c74d12ef69c50a3a7aa4792eee682776aa2371"
SERVICE_SOURCE_PACKAGE_TREE = "9ea566b67376f75da68ff389cb258f7c5ff6fc24"
SERVICE_SOURCE_FILES: tuple[str, ...] = (_P_MASTER, _P_POOL, _X_DROPIN, _P_UNIT)

# Pinned AF_NETLINK denial, loaded before the credential drop and aa-exec by one
# setpriv invocation. The same filter is installed by the root helper installer
# and verified here by path and bytes. Credential drop uses setpriv directly (no
# PAM): libpam's setcred audit record opens an AF_NETLINK socket, which this
# filter refuses with EPERM (measured VM blocker, PR #500).
SECCOMP_ARCH = "x86_64"
SECCOMP_FILTER_PATH = "/usr/lib/wpcaregrid/seccomp/netlink-deny-x86_64.bpf"
SECCOMP_FILTER_SHA256 = "226723913d4478b42e35c55f7928517eceb8f02cbcdd248e5c4ff03f63d7c78d"
SECCOMP_FILTER_BYTES = 88
SECCOMP_FILTER_INSTRUCTIONS = 11
SECCOMP_SETPRIV = "/usr/bin/setpriv"
SECCOMP_AA_EXEC = "/usr/bin/aa-exec"
SECCOMP_RUN_AS_USER = "www-data"
SECCOMP_RUN_AS_GROUP = "www-data"
SECCOMP_RUN_AS_UID = 33
SECCOMP_RUN_AS_GID = 33
SECCOMP_SUPPLEMENTARY_GROUPS: tuple[int, ...] = (33,)
SECCOMP_CAPABILITY_SETS: tuple[str, ...] = (
    "CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb",
)
# Every capability set is cleared by the same setpriv invocation. Without the
# bounding-set drop the exec'd CLI keeps the root default CapBnd, unlike the
# collector's zeroed DAC witness.
SECCOMP_CAPABILITY_DROP: tuple[str, ...] = (
    "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all",
)
SECCOMP_UTIL_LINUX_VERSION = "2.41.3-3ubuntu2"
SECCOMP_UTIL_LINUX_APT_SNAPSHOT = "20261115T000000Z"
SECCOMP_SETPRIV_OPTIONS: tuple[str, ...] = (
    "--seccomp-filter", "--no-new-privs", "--bounding-set", "--inh-caps",
    "--ambient-caps", "--reuid", "--regid", "--init-groups",
)
SECCOMP_CLI_PROFILES: tuple[str, ...] = (
    "wpcaregrid-php-cli-production-build",
    "wpcaregrid-php-cli-production-deploy",
    "wpcaregrid-php-cli-production-phase2b",
)
SECCOMP_SYSCALL = "socket"
SECCOMP_FAMILY = "AF_NETLINK"
SECCOMP_ACTION = "create"
SECCOMP_ERRNO = "EPERM"
# Deployment consumption is the exact pinned admission consumer, never a
# boolean. These constants are copies of the reviewed 1.0.2 admission record
# pins (deploy/php-fpm-confinement/production-admission/1.0.2) and are
# re-checked against the installed record, the pins file and the admission
# module by bind_admission_consumer() and pinned_admit_record(). 1.0.2 hashes
# the raw /etc/machine-id bytes (trailing newline included) and binds the fresh
# post-upgrade evidence; 1.0.1 and 1.0.0 are never accepted as alternates.
CONFINEMENT_ADMISSION_PATH = "/etc/wpcaregrid-deploy/production-confinement-admission-1.0.2.json"
CONFINEMENT_ADMISSION_FILE_SHA256 = "f44af3c244a7e83f16c37b143a11c90f355b50f51027ec72065a276a02fc8f58"
CONFINEMENT_ADMISSION_RECORD_SHA256 = "9ad4b965f9e650647d8aef69f8da5ebaed356d517c99f931d4f89588a29010d0"
CONFINEMENT_ADMISSION_EVIDENCE_SHA256 = "232455c28db44b8bc5b00b617f312f9834e9397ee8e1b15ed3bf3d29ece6d6df"
CONFINEMENT_ADMISSION_AUTHORIZATION_SHA256 = "7442a7e4f9f99e76cb1b8b89cd68563ec75aa46f02ae0bbeca2aa3446b957933"
CONFINEMENT_ADMISSION_MODULE_SHA256 = "c74c20a7ee5650b3bac4cfa695ed34a5966133a67b28d6ec2d2e5845c0aec936"
CONFINEMENT_ADMISSION_PINS_SHA256 = "447841db022916e91f74d46bd4b7a3506be2eeb86a948b491197c60125153181"
CONFINEMENT_ADMISSION_PACKAGE_SOURCE_SHA256 = "92b2e2a780796c4eb1a01f7a6857155f6abc5d73392bc58c13dd18fbbde976fa"
CONFINEMENT_ADMISSION_DATABASE_POLICY_SHA256 = "a2e22746ea84ad44f3ad2d20efa623331691c6721fee92a4dae902f65c23728f"
CONFINEMENT_ADMISSION_HOST_MACHINE_ID_SHA256 = "23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310"
CONFINEMENT_ADMISSION_MACHINE_ID_ALGORITHM = "sha256-raw-bytes"
CONFINEMENT_ADMISSION_KERNEL = "7.0.0-44-generic"
CONFINEMENT_ADMISSION_SOURCE_GIT_SHA = "a54589b3fb11396fe997d7b3a7ff1dda66ca6030"
CONFINEMENT_ADMISSION_HOST_IDENTITY_FILE_SHA256 = (
    "1ec306649cbd7b3e0f61c283a69335453863bd38db9125e997fd4802308a3ccf")
CONFINEMENT_ADMISSION_HOST_IDENTITY_RECEIPT_SHA256 = (
    "ba77a087757614810519a494fdbe076218b8f86416662b71c1fdcab1c43fcf36")
CONFINEMENT_ADMISSION_BOOT_ID = "f72704ef-837d-4882-ba1e-3099e32988a2"
CONFINEMENT_ADMISSION_WINDOW = {"not_before_utc": "2026-12-03T16:17:18Z",
                                 "not_after_utc": "2027-01-31T23:59:59Z"}
# The installed consumer module and its default sibling ``PINS.json``. The
# reviewed module loads that file itself from ``Path(__file__).parent``; the
# helper installs the byte-pinned PINS.json at exactly this path, so the
# consumer never accepts a caller-supplied pins mapping.
CONFINEMENT_ADMISSION_MODULE_PATH = (
    "/usr/local/libexec/wpcaregrid-deploy/production/2.1.42/confinement_admission.py")
CONFINEMENT_ADMISSION_PINS_PATH = (
    "/usr/local/libexec/wpcaregrid-deploy/production/2.1.42/PINS.json")
CONFINEMENT_ADMISSION_PACKAGE_DIR = "/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31"
CONFINEMENT_SERVICE_PACKAGE_DIR = "/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.30"
CONFINEMENT_CONSUMPTION_STATE = "PINNED_ADMISSION_CONSUMER"
# Bound exactly once by the entrypoint from hash-verified bytes. A caller
# cannot inject a module after the first successful binding, and no environment
# variable, policy field or constant can replace the consumer.
_ADMISSION_MODULE = None


@dataclass(frozen=True)
class SeccompPin:
    """The pinned x86_64 AF_NETLINK seccomp boundary for the CLI chain."""
    arch: str
    filter_path: str
    filter_sha256: str
    filter_bytes: int
    filter_instructions: int
    setpriv: str
    aa_exec: str
    run_as_user: str
    run_as_group: str
    run_as_uid: int
    run_as_gid: int
    supplementary_groups: tuple[int, ...]
    capability_sets: tuple[str, ...]
    capability_drop: tuple[str, ...]
    util_linux_version: str
    util_linux_apt_snapshot: str
    setpriv_options: tuple[str, ...]
    profiles: tuple[str, ...]
    syscall: str
    family: str
    action: str
    errno: str


SECCOMP_PIN = SeccompPin(
    arch=SECCOMP_ARCH,
    filter_path=SECCOMP_FILTER_PATH,
    filter_sha256=SECCOMP_FILTER_SHA256,
    filter_bytes=SECCOMP_FILTER_BYTES,
    filter_instructions=SECCOMP_FILTER_INSTRUCTIONS,
    setpriv=SECCOMP_SETPRIV,
    aa_exec=SECCOMP_AA_EXEC,
    run_as_user=SECCOMP_RUN_AS_USER,
    run_as_group=SECCOMP_RUN_AS_GROUP,
    run_as_uid=SECCOMP_RUN_AS_UID,
    run_as_gid=SECCOMP_RUN_AS_GID,
    supplementary_groups=SECCOMP_SUPPLEMENTARY_GROUPS,
    capability_sets=SECCOMP_CAPABILITY_SETS,
    capability_drop=SECCOMP_CAPABILITY_DROP,
    util_linux_version=SECCOMP_UTIL_LINUX_VERSION,
    util_linux_apt_snapshot=SECCOMP_UTIL_LINUX_APT_SNAPSHOT,
    setpriv_options=SECCOMP_SETPRIV_OPTIONS,
    profiles=SECCOMP_CLI_PROFILES,
    syscall=SECCOMP_SYSCALL,
    family=SECCOMP_FAMILY,
    action=SECCOMP_ACTION,
    errno=SECCOMP_ERRNO,
)


@dataclass(frozen=True)
class ConfinementPin:
    """The single approved confinement package identity (security profiles 1.0.31 + services 1.0.30)."""
    package_version: str
    sha256sums_sha256: str
    package_tree: str
    file_sha256: Mapping[str, str]
    service_source_package_version: str
    service_source_sha256sums_sha256: str
    service_source_package_tree: str


# Side-by-side immutable security package 1.0.31 with the explicit 1.0.30 service
# source. Both tree ids are immutable Git tree objects; both SHA256SUMS and every
# per-file hash are re-derived from the package bytes. No intermediate/unset pin exists.
CONFINEMENT_PIN: ConfinementPin | None = ConfinementPin(
    package_version="1.0.31",
    sha256sums_sha256="1d4839bf860e5786f9a9a3dc5f4a54868547837695d5e8f1c83a5183ccc3bff3",
    package_tree="399c1f480b6f1bf5320801b2cb30834bc0218406",
    service_source_package_version=SERVICE_SOURCE_PACKAGE_VERSION,
    service_source_sha256sums_sha256=SERVICE_SOURCE_SHA256SUMS_SHA256,
    service_source_package_tree=SERVICE_SOURCE_PACKAGE_TREE,
    file_sha256=MappingProxyType({
        # 1.0.31 security profiles.
        '/etc/apparmor.d/abstractions/wpcaregrid-php-fpm-common':
            'bb20c8ab0118e6a0b0cf4d1ee9df1fde58720434c601bfdbaac794da188423f6',
        '/etc/apparmor.d/wpcaregrid-nginx':
            '01767c8ea7426d79f107fccd4a2a6581c59861b6b2d4491b462e481948a646ac',
        '/etc/apparmor.d/wpcaregrid-php-cli-production-build':
            '3127e31184588e3efe1fb7ef390d2783dca22332555f5a981af550e66f19b214',
        '/etc/apparmor.d/wpcaregrid-php-cli-production-deploy':
            '07f2703c3d782b6ae82c5e4058c00d6383e8ed563048992fcb24e174d4a05251',
        '/etc/apparmor.d/wpcaregrid-php-cli-production-phase2b':
            'ab205e6c4b38db9096c8447daec7e6c7820ffacf330fe9c635588e96342642cf',
        '/etc/apparmor.d/wpcaregrid-php-fpm-production':
            '7c4a53b11ded3e5313a918fa1ef7c0fd6e304f047388b60444318232b03f3f34',
        # Required prior 1.0.30 service files (1.0.31 ships no service units).
        '/etc/php/8.5/fpm-wpcaregrid-production/php-fpm.conf':
            'ea60818bdb5f20b7030596100c2d1f3fc582dc5145bb7b506d58e27d5de94d2a',
        '/etc/php/8.5/fpm-wpcaregrid-production/pool.d/wpcaregrid-production.conf':
            'bb3d595b00efba81c317b3e855b1158bade325b4cb1e00523db13dd94b85e64c',
        '/etc/systemd/system/nginx.service.d/90-wpcaregrid-confinement.conf':
            'e78e529cdbc49ab58875e0bac0be59a204d39ebbd9cbc6e23c5e4771f2528816',
        '/etc/systemd/system/wpcaregrid-production-php8.5-fpm.service':
            'c638125ca47c1bf6461606ed82443f11c928d8ac7a8e84aa76366269354304dc',
    }),
)

@dataclass(frozen=True)
class ServiceBinding:
    """One FPM service that must be attached to one exact AppArmor profile."""
    role: str
    unit: str
    apparmor_profile: str
    profile_path: str
    attachment_path: str
    files: tuple[str, ...]


CONFINEMENT_SERVICES: Mapping[str, ServiceBinding] = MappingProxyType({
    "production": ServiceBinding(
        "production", "wpcaregrid-production-php8.5-fpm.service", "wpcaregrid-php-fpm-production",
        _P_PROFILE, _P_UNIT, (_P_PROFILE, _COMMON, _P_UNIT, _P_MASTER, _P_POOL)),
    "nginx": ServiceBinding(
        "nginx", "nginx.service", "wpcaregrid-nginx", _X_PROFILE, _X_DROPIN, (_X_PROFILE, _X_DROPIN)),
})
REQUIRED_ROLES: tuple[str, ...] = ("production", "nginx")
# Scan the stock FPM unit as a forbidden cgroup sentinel; it is never an install role.
INVENTORY_SERVICE_UNITS: tuple[str, ...] = (
    "wpcaregrid-production-php8.5-fpm.service", "nginx.service", "php8.5-fpm.service")

# Production application PHP run by the root helper, never by the FPM profile.
DEPLOY_CLI_PROFILE = "wpcaregrid-php-cli-production-deploy"
DEPLOY_CLI_PROFILE_PATH = _D_PROFILE
DEPLOY_CLI_EXECUTABLE = "/usr/bin/php8.5"
BUILD_CLI_PROFILE = "wpcaregrid-php-cli-production-build"
BUILD_CLI_PROFILE_PATH = _B_PROFILE
BUILD_CLI_EXECUTABLE = "/usr/bin/php8.5"
PHASE2B_CLI_PROFILE = "wpcaregrid-php-cli-production-phase2b"
PHASE2B_CLI_PROFILE_PATH = _Q_PROFILE
PHASE2B_CLI_EXECUTABLE = "/usr/bin/php8.5"


@dataclass(frozen=True)
class TransientClass:
    """One short-lived production www-data class started by the root helper console."""
    name: str
    apparmor_profile: str
    profile_path: str
    files: tuple[str, ...]
    executable: str


# Both production application-PHP classes are transient, run only inside the
# root helper's own console session and never as a service. Since 1.0.6 the package splits the
# read-only runtime probe (deploy) from the offline cache builders (build). 1.0.31 adds the
# isolated Phase 2B rehearsal class, whose profile can reach only the restore instance socket.
TRANSIENT_CLASSES: Mapping[str, TransientClass] = MappingProxyType({
    "production-deploy-cli": TransientClass(
        "production-deploy-cli", DEPLOY_CLI_PROFILE, DEPLOY_CLI_PROFILE_PATH,
        (_COMMON, DEPLOY_CLI_PROFILE_PATH), DEPLOY_CLI_EXECUTABLE),
    "production-build-cli": TransientClass(
        "production-build-cli", BUILD_CLI_PROFILE, BUILD_CLI_PROFILE_PATH,
        (_COMMON, BUILD_CLI_PROFILE_PATH), BUILD_CLI_EXECUTABLE),
    "production-phase2b-cli": TransientClass(
        "production-phase2b-cli", PHASE2B_CLI_PROFILE, PHASE2B_CLI_PROFILE_PATH,
        (_COMMON, PHASE2B_CLI_PROFILE_PATH), PHASE2B_CLI_EXECUTABLE),
})
TRANSIENT_ROLES: tuple[str, ...] = tuple(TRANSIENT_CLASSES)
# Long-running roles that must be active with at least one www-data worker.
SERVING_ROLES: tuple[str, ...] = ("production", "nginx")
# Job roles may be idle (oneshot scheduler, stopped programs) but stay attached and enforced.
JOB_ROLES: tuple[str, ...] = ()
JOBS_PROFILE = None
# Shim-free model (Owner decision): no www-data crontab, /etc/crontab or
# /etc/cron.d entry, and no www-data at job may exist; there is no unconfined class.
WWW_DATA_CRONTAB_PATH = "/var/spool/cron/crontabs/www-data"
AT_SPOOL_PATH = "/var/spool/cron/atjobs"
# The root helper console: a root login session scope, never a service unit.
_HELPER_SESSION_CGROUP = re.compile(r"/user\.slice/user-0\.slice/session-[1-9][0-9]{0,9}\.scope")
_JOB_EXECUTABLES = frozenset({"/usr/bin/php8.5", "/usr/bin/dash", "/usr/bin/bash",
                              "/usr/bin/flock", "/usr/bin/logger"})
# Exact executables each www-data class may run (from the exec rules of B's profiles).
CLASS_EXECUTABLES: Mapping[str, frozenset] = MappingProxyType({
    "production": frozenset({"/usr/sbin/php-fpm8.5", "/usr/bin/kill"}),
    "nginx": frozenset({"/usr/sbin/nginx"}),
    "production-deploy-cli": frozenset({DEPLOY_CLI_EXECUTABLE}),
    "production-build-cli": frozenset({BUILD_CLI_EXECUTABLE}),
    "production-phase2b-cli": frozenset({PHASE2B_CLI_EXECUTABLE}),
})

# Descriptor targets a peer of each side may never hold (other environment's secrets/state).
_PRODUCTION_RELEASES = "/var/www/wpcaregrid-production/releases/"
_PRODUCTION_PRIVATE = ("/var/lib/wpcaregrid-deploy/production/",
                       "/var/www/wpcaregrid-production/shared/",
                       _PRODUCTION_RELEASES,
                       "/var/log/wpcaregrid-production/")
_STAGING_PRIVATE = ("/var/lib/wpcaregrid-deploy/staging-next/", "/var/www/wpcaregrid-staging-new/",
                    "/var/www/wpcaregrid/")


@dataclass(frozen=True)
class PhpFpmConfinement:
    """Compiled expectation bound into a resolved production contract."""
    package_version: str
    sha256sums_sha256: str
    package_tree: str
    file_sha256: Mapping[str, str]
    roles: tuple[str, ...]
    transients: tuple[str, ...]


@dataclass(frozen=True)
class EnvironmentContract:
    name: str
    enabled: bool
    app_root: str | None
    application_link: str | None
    release_root: str | None
    incoming_root: str | None
    inbox_root: str | None
    state_root: str | None
    backup_root: str | None
    shared_env_file: str | None
    shared_storage_root: str | None
    shared_vendor_root: str | None
    database: str | None
    database_host: str | None
    database_port: int | None
    database_server_uuid_sha256: str | None
    isolated_database: str | None
    isolated_database_host: str | None
    isolated_database_port: int | None
    isolated_database_uuid_sha256: str | None
    host: str | None
    mysql_version: str | None
    deploy_user: str | None
    deploy_uid: int | None
    php_version: str | None
    php_fpm_socket: str | None
    php_fpm_unit: str | None
    php_fpm_uid: int | None
    php_fpm_gid: int | None
    worker_programs: tuple[str, ...] | None
    scheduler_unit: str | None
    maintenance_marker: str | None
    worker_fence_marker: str | None
    scheduler_fence_marker: str | None
    privileged_invocation: str | None = None
    php_fpm_confinement: PhpFpmConfinement | None = None
    database_socket: str | None = None


PRODUCTION_TEMPLATE = EnvironmentContract(
    name="production", enabled=False,
    app_root=None, application_link=None, release_root=None, incoming_root=None, inbox_root=None,
    state_root=None, backup_root=None, shared_env_file=None, shared_storage_root=None, shared_vendor_root=None,
    database=None, database_host=None, database_port=None,
    database_server_uuid_sha256=None, isolated_database=None,
    isolated_database_host=None, isolated_database_port=None,
    isolated_database_uuid_sha256=None, host=None, mysql_version=None, deploy_user=None, deploy_uid=None,
    php_version=None, php_fpm_socket=None, php_fpm_unit=None, php_fpm_uid=None, php_fpm_gid=None,
    worker_programs=None, scheduler_unit=None, maintenance_marker=None,
    worker_fence_marker=None, scheduler_fence_marker=None,
)

PROFILES: Mapping[str, EnvironmentContract] = MappingProxyType({"production": PRODUCTION_TEMPLATE})

_ENVIRONMENT_FIELDS = (
    "app_root", "application_link", "release_root", "incoming_root",
    "inbox_root", "state_root", "backup_root", "shared_env_file", "shared_storage_root", "shared_vendor_root",
    "database", "database_host", "database_port", "database_socket", "database_server_uuid_sha256",
    "isolated_database", "isolated_database_host", "isolated_database_port",
    "isolated_database_uuid_sha256", "host", "mysql_version", "deploy_user", "deploy_uid", "php_version",
    "php_fpm_socket", "php_fpm_unit", "php_fpm_uid", "php_fpm_gid", "worker_programs",
    "scheduler_unit", "maintenance_marker", "worker_fence_marker", "scheduler_fence_marker",
    "privileged_invocation", "php_fpm_confinement",
)
_PRODUCTION_KEYS = frozenset({"schema", "profile", "enabled", *_ENVIRONMENT_FIELDS})
_CONFINEMENT_KEYS = frozenset({"schema", "package_version", "package_sha256sums_sha256", "package_tree", "files",
                               "services", "transients", "service_source", "seccomp"})
_SERVICE_SOURCE_KEYS = frozenset({"package_version", "package_sha256sums_sha256", "package_tree", "files"})
_SECCOMP_KEYS = frozenset({"arch", "filter_path", "filter_sha256", "filter_bytes", "filter_instructions",
                           "mechanism", "syscall", "family", "action", "errno", "chain", "profiles",
                           "credential_identity", "util_linux"})
_SERVICE_KEYS = frozenset({"unit", "apparmor_profile", "profile_path", "attachment_path"})
_TRANSIENT_KEYS = frozenset({"apparmor_profile", "profile_path", "executable"})
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_TREE = re.compile(r"[0-9a-f]{40}\Z")
_VERSION = re.compile(r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\Z")
_IDENTIFIER = re.compile(r"[a-z][a-z0-9_]{0,62}\Z")
_PROFILE_NAME = re.compile(r"[a-z][a-z0-9-]{1,31}\Z")


def environment_fields() -> tuple[str, ...]:
    """Environment keys of a production policy (all null in a disabled policy)."""
    return _ENVIRONMENT_FIELDS


def production_required_fields() -> frozenset[str]:
    """Exact production policy keys owned by this contract."""
    return _PRODUCTION_KEYS


def _sha(value: object) -> bool:
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def confinement_pin() -> ConfinementPin:
    """Return the approved, well-formed confinement pin or refuse."""
    pin = CONFINEMENT_PIN
    if pin is None:
        raise EnvironmentRefused("confinement_package_not_approved")
    if (not isinstance(pin, ConfinementPin) or not isinstance(pin.package_version, str)
            or _VERSION.fullmatch(pin.package_version) is None or not _sha(pin.sha256sums_sha256)
            or not isinstance(pin.package_tree, str) or _TREE.fullmatch(pin.package_tree) is None
            or not isinstance(pin.file_sha256, Mapping)
            or set(pin.file_sha256) != set(CONFINEMENT_FILES)
            or any(not _sha(value) for value in pin.file_sha256.values())
            or pin.service_source_package_version != SERVICE_SOURCE_PACKAGE_VERSION
            or pin.service_source_sha256sums_sha256 != SERVICE_SOURCE_SHA256SUMS_SHA256
            or pin.service_source_package_tree != SERVICE_SOURCE_PACKAGE_TREE
            or any(not _sha(pin.file_sha256[path]) for path in SERVICE_SOURCE_FILES)):
        raise EnvironmentRefused("confinement_package_pin_invalid")
    _seccomp_pin()
    return pin


def _seccomp_pin() -> SeccompPin:
    """Return the pinned seccomp boundary or refuse a malformed pin."""
    pin = SECCOMP_PIN
    if (not isinstance(pin, SeccompPin) or pin.arch != SECCOMP_ARCH
            or pin.filter_path != SECCOMP_FILTER_PATH or not _sha(pin.filter_sha256)
            or pin.filter_sha256 != SECCOMP_FILTER_SHA256 or pin.filter_bytes != SECCOMP_FILTER_BYTES
            or pin.filter_instructions != SECCOMP_FILTER_INSTRUCTIONS
            or pin.setpriv != SECCOMP_SETPRIV or pin.aa_exec != SECCOMP_AA_EXEC
            or pin.run_as_user != SECCOMP_RUN_AS_USER or pin.run_as_group != SECCOMP_RUN_AS_GROUP
            or pin.run_as_uid != SECCOMP_RUN_AS_UID or pin.run_as_gid != SECCOMP_RUN_AS_GID
            or tuple(pin.supplementary_groups) != SECCOMP_SUPPLEMENTARY_GROUPS
            or tuple(pin.capability_sets) != SECCOMP_CAPABILITY_SETS
            or tuple(pin.capability_drop) != SECCOMP_CAPABILITY_DROP
            or pin.util_linux_version != SECCOMP_UTIL_LINUX_VERSION
            or pin.util_linux_apt_snapshot != SECCOMP_UTIL_LINUX_APT_SNAPSHOT
            or tuple(pin.setpriv_options) != SECCOMP_SETPRIV_OPTIONS
            or tuple(pin.profiles) != SECCOMP_CLI_PROFILES
            or pin.syscall != SECCOMP_SYSCALL or pin.family != SECCOMP_FAMILY
            or pin.action != SECCOMP_ACTION or pin.errno != SECCOMP_ERRNO):
        raise EnvironmentRefused("seccomp_pin_invalid")
    return pin


def seccomp_binding() -> Mapping[str, object]:
    """Canonical pinned AF_NETLINK boundary carried by manifest, installer and controller."""
    pin = _seccomp_pin()
    return {
        "arch": pin.arch,
        "filter_path": pin.filter_path,
        "filter_sha256": pin.filter_sha256,
        "filter_bytes": pin.filter_bytes,
        "filter_instructions": pin.filter_instructions,
        "mechanism": "seccomp",
        "syscall": pin.syscall,
        "family": pin.family,
        "action": pin.action,
        "errno": pin.errno,
        "chain": [f"{pin.setpriv} --seccomp-filter <filter> --no-new-privs "
                  f"{' '.join(pin.capability_drop)} --reuid {pin.run_as_user} "
                  f"--regid {pin.run_as_group} --init-groups --",
                  f"{pin.aa_exec} -p <profile> --"],
        "credential_identity": {
            "user": pin.run_as_user,
            "group": pin.run_as_group,
            "uid": pin.run_as_uid,
            "gid": pin.run_as_gid,
            "uid_gid_fields": ["real", "effective", "saved", "fs"],
            "supplementary_groups": list(pin.supplementary_groups),
            "capability_sets": list(pin.capability_sets),
            "zero_capabilities": True,
            "no_new_privs": 1,
        },
        "util_linux": {
            "package": "util-linux",
            "pinned_snapshot_version": pin.util_linux_version,
            "apt_snapshot": pin.util_linux_apt_snapshot,
            "setpriv_options": list(pin.setpriv_options),
        },
        "profiles": list(pin.profiles),
    }


def confinement_binding() -> Mapping[str, object]:
    """Canonical schema-3 binding: both packages, every file hash, roles and seccomp."""
    pin = confinement_pin()
    return {
        "schema": CONFINEMENT_SCHEMA,
        "package_version": pin.package_version,
        "package_sha256sums_sha256": pin.sha256sums_sha256,
        "package_tree": pin.package_tree,
        "service_source": {
            "package_version": pin.service_source_package_version,
            "package_sha256sums_sha256": pin.service_source_sha256sums_sha256,
            "package_tree": pin.service_source_package_tree,
            "files": list(SERVICE_SOURCE_FILES),
        },
        "seccomp": seccomp_binding(),
        "files": dict(pin.file_sha256),
        "services": {role: {"unit": binding.unit, "apparmor_profile": binding.apparmor_profile,
                            "profile_path": binding.profile_path,
                            "attachment_path": binding.attachment_path}
                     for role, binding in CONFINEMENT_SERVICES.items()},
        "transients": {role: {"apparmor_profile": transient.apparmor_profile,
                              "profile_path": transient.profile_path,
                              "executable": transient.executable}
                       for role, transient in TRANSIENT_CLASSES.items()},
    }


def confinement_binding_sha256() -> str:
    """Digest of the canonical binding, carried verbatim by manifest, controller and installer."""
    raw = json.dumps(confinement_binding(), sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _fixed_path(value: object, *, label: str, root: str | None = None) -> str:
    if not isinstance(value, str):
        raise EnvironmentRefused(f"{label}_invalid")
    path = PurePosixPath(value)
    if (not path.is_absolute() or str(path) != value or ".." in path.parts
            or any(part in {"", "."} for part in path.parts)):
        raise EnvironmentRefused(f"{label}_invalid")
    if root is not None and not _is_within(path, PurePosixPath(root)):
        raise EnvironmentRefused(f"{label}_outside_profile_root")
    return value


def _is_within(path: PurePosixPath, root: PurePosixPath) -> bool:
    return path == root or root in path.parents


def _disjoint(left: str, right: str) -> bool:
    a, b = PurePosixPath(left), PurePosixPath(right)
    return not _is_within(a, b) and not _is_within(b, a)


def _positive_int(value: object, label: str, *, maximum: int = 2**31 - 1) -> int:
    if type(value) is not int or not 0 < value <= maximum:
        raise EnvironmentRefused(f"{label}_invalid")
    return value


def bind_admission_consumer(admission_module) -> None:
    """Bind the entrypoint-verified admission module once and force its own pins load.

    The root entrypoint reads ``confinement_admission.py`` and ``PINS.json``
    through its own root-owned ``O_NOFOLLOW`` reader, verifies both SHA-256
    values against the installed policy manifest, registers the module bytes
    and passes the module here. This function never imports a module from a
    caller-supplied path, never accepts an externally supplied pins mapping and
    never accepts a weaker digest. It then calls the module's own
    ``load_pins()`` from the exact installed ``PINS.json`` path, so the
    reviewed structural validation (schema, identity, run id, row count, class
    partition, PRODUCTION scope, authorization digest) always runs. A second
    binding is refused.
    """
    global _ADMISSION_MODULE
    if _ADMISSION_MODULE is not None:
        raise EnvironmentRefused("confinement_admission_already_bound")
    if (not callable(getattr(admission_module, "pinned_admit_record", None))
            or not callable(getattr(admission_module, "verify_package", None))
            or not callable(getattr(admission_module, "load_pins", None))
            or not isinstance(getattr(admission_module, "AdmissionRefused", None), type)):
        raise EnvironmentRefused("confinement_admission_module_invalid")
    try:
        module_path = Path(admission_module.__file__).resolve()
        pins_path = Path(admission_module.PINS_PATH).resolve()
    except (AttributeError, OSError, TypeError):
        raise EnvironmentRefused("confinement_admission_path_invalid") from None
    if (str(module_path) != CONFINEMENT_ADMISSION_MODULE_PATH
            or str(pins_path) != CONFINEMENT_ADMISSION_PINS_PATH):
        raise EnvironmentRefused("confinement_admission_path_invalid")
    pin = confinement_pin()
    # Force the reviewed internal loader; no caller-supplied mapping is used.
    try:
        pins = admission_module.load_pins()
    except admission_module.AdmissionRefused as error:
        code = getattr(error, "code", "admission_refused")
        raise EnvironmentRefused("confinement_admission_pins_refused:" + str(code)) from None
    except Exception:
        raise EnvironmentRefused("confinement_admission_pins_failed") from None
    evidence = pins.get("evidence") if isinstance(pins, Mapping) else None
    package = evidence.get("package") if isinstance(evidence, Mapping) else None
    service = evidence.get("service_source") if isinstance(evidence, Mapping) else None
    seccomp = evidence.get("seccomp") if isinstance(evidence, Mapping) else None
    database = evidence.get("database_policy") if isinstance(evidence, Mapping) else None
    authorization = pins.get("authorization") if isinstance(pins, Mapping) else None
    host = pins.get("host") if isinstance(pins, Mapping) else None
    window = pins.get("window") if isinstance(pins, Mapping) else None
    if (not isinstance(evidence, Mapping) or not isinstance(package, Mapping)
            or not isinstance(service, Mapping) or not isinstance(seccomp, Mapping)
            or not isinstance(database, Mapping) or not isinstance(authorization, Mapping)
            or not isinstance(host, Mapping) or not isinstance(window, Mapping)
            or pins.get("version") != "1.0.2"
            or pins.get("admission_path") != CONFINEMENT_ADMISSION_PATH
            or pins.get("admission_file_sha256") != CONFINEMENT_ADMISSION_FILE_SHA256
            or pins.get("admission_record_sha256") != CONFINEMENT_ADMISSION_RECORD_SHA256
            or evidence.get("canonical_sha256") != CONFINEMENT_ADMISSION_EVIDENCE_SHA256
            or evidence.get("source_sha256") != CONFINEMENT_ADMISSION_PACKAGE_SOURCE_SHA256
            or package.get("sha256sums_sha256") != pin.sha256sums_sha256
            or package.get("tree") != pin.package_tree
            or package.get("version") != pin.package_version
            or service.get("sha256sums_sha256") != SERVICE_SOURCE_SHA256SUMS_SHA256
            or service.get("tree") != SERVICE_SOURCE_PACKAGE_TREE
            or service.get("version") != SERVICE_SOURCE_PACKAGE_VERSION
            or seccomp.get("sha256") != SECCOMP_FILTER_SHA256
            or seccomp.get("bytes") != SECCOMP_FILTER_BYTES
            or seccomp.get("instructions") != SECCOMP_FILTER_INSTRUCTIONS
            or database.get("sha256") != CONFINEMENT_ADMISSION_DATABASE_POLICY_SHA256
            or database.get("scope") != "PRODUCTION"
            or authorization.get("authorization_sha256") != CONFINEMENT_ADMISSION_AUTHORIZATION_SHA256
            or authorization.get("kind") != "general_activation_authority"
            or authorization.get("owner_acceptance") is not True
            or authorization.get("exact_digest_approval") is not False
            or host.get("machine_id_sha256") != CONFINEMENT_ADMISSION_HOST_MACHINE_ID_SHA256
            or host.get("machine_id_hash_algorithm") != CONFINEMENT_ADMISSION_MACHINE_ID_ALGORITHM
            or host.get("arch") != SECCOMP_ARCH
            or host.get("kernel") != CONFINEMENT_ADMISSION_KERNEL
            or evidence.get("kernel") != CONFINEMENT_ADMISSION_KERNEL
            or evidence.get("source_git_sha") != CONFINEMENT_ADMISSION_SOURCE_GIT_SHA
            or evidence.get("host_identity_file_sha256")
            != CONFINEMENT_ADMISSION_HOST_IDENTITY_FILE_SHA256
            or evidence.get("host_identity_receipt_sha256")
            != CONFINEMENT_ADMISSION_HOST_IDENTITY_RECEIPT_SHA256
            or evidence.get("boot_id") != CONFINEMENT_ADMISSION_BOOT_ID
            or window.get("not_before_utc") != CONFINEMENT_ADMISSION_WINDOW["not_before_utc"]
            or window.get("not_after_utc") != CONFINEMENT_ADMISSION_WINDOW["not_after_utc"]):
        raise EnvironmentRefused("confinement_admission_pin_mismatch")
    _ADMISSION_MODULE = admission_module


def _admission_consumption() -> Mapping[str, object]:
    """Verify package bytes, then call the exact pinned consumer, or refuse."""
    if _ADMISSION_MODULE is None:
        raise EnvironmentRefused("confinement_admission_not_bound")
    try:
        # Always verify the package source and the service source bytes before
        # any path that can execute composite.py (host_check inside
        # pinned_admit_record). The pins are loaded by the reviewed module
        # itself, never supplied by a caller.
        pins = _ADMISSION_MODULE.load_pins()
        _ADMISSION_MODULE.verify_package(
            Path(CONFINEMENT_ADMISSION_PACKAGE_DIR),
            Path(CONFINEMENT_SERVICE_PACKAGE_DIR), pins)
        # pins=None forces the module's own load_pins() inside admit_record()
        # and pinned_admit_record(); a caller cannot supply a weaker mapping.
        consumption = _ADMISSION_MODULE.pinned_admit_record(
            CONFINEMENT_ADMISSION_PATH,
            expected_file_sha256=CONFINEMENT_ADMISSION_FILE_SHA256,
            expected_record_sha256=CONFINEMENT_ADMISSION_RECORD_SHA256,
            expected_evidence_sha256=CONFINEMENT_ADMISSION_EVIDENCE_SHA256,
            package_dir=CONFINEMENT_ADMISSION_PACKAGE_DIR,
        )
    except _ADMISSION_MODULE.AdmissionRefused as error:
        code = getattr(error, "code", "admission_refused")
        if not isinstance(code, str) or re.fullmatch(r"[a-z0-9_:]{1,120}", code) is None:
            code = "admission_refused"
        raise EnvironmentRefused("confinement_admission_refused:" + code) from None
    except EnvironmentRefused:
        raise
    except Exception:
        raise EnvironmentRefused("confinement_admission_failed") from None
    # The record cannot be relabelled, replayed or weakened: every field below
    # is the exact reviewed consumption object, not a caller assertion.
    if (not isinstance(consumption, Mapping)
            or consumption.get("admission_schema") != 1
            or consumption.get("deployment_consumption_enabled") is not True
            or consumption.get("evidence_sha256") != CONFINEMENT_ADMISSION_EVIDENCE_SHA256
            or consumption.get("owner_acceptance") != CONFINEMENT_ADMISSION_AUTHORIZATION_SHA256
            or consumption.get("database_anchor_scope") != "PRODUCTION"
            or consumption.get("package_version") != confinement_pin().package_version):
        raise EnvironmentRefused("confinement_admission_consumption_invalid")
    return consumption


def _confinement_config(data: object) -> PhpFpmConfinement:
    """Require the root policy to echo the exact compiled confinement binding."""
    # Consumption is admitted only by the exact pinned admission record
    # consumer. There is no boolean constant, environment variable or policy
    # field that can replace this call.
    _admission_consumption()
    pin = confinement_pin()
    if not isinstance(data, Mapping) or set(data) != _CONFINEMENT_KEYS \
            or type(data["schema"]) is not int or data["schema"] != CONFINEMENT_SCHEMA:
        raise EnvironmentRefused("production_confinement_schema_invalid")
    if data["package_version"] != pin.package_version \
            or data["package_sha256sums_sha256"] != pin.sha256sums_sha256 \
            or data["package_tree"] != pin.package_tree:
        raise EnvironmentRefused("production_confinement_package_mismatch")
    service_source = data["service_source"]
    if (not isinstance(service_source, Mapping) or set(service_source) != _SERVICE_SOURCE_KEYS
            or service_source["package_version"] != pin.service_source_package_version
            or service_source["package_sha256sums_sha256"] != pin.service_source_sha256sums_sha256
            or service_source["package_tree"] != pin.service_source_package_tree
            or service_source["files"] != list(SERVICE_SOURCE_FILES)):
        raise EnvironmentRefused("production_confinement_service_source_mismatch")
    if not isinstance(data["seccomp"], Mapping) or set(data["seccomp"]) != _SECCOMP_KEYS \
            or dict(data["seccomp"]) != dict(seccomp_binding()):
        raise EnvironmentRefused("production_confinement_seccomp_mismatch")
    files = data["files"]
    if not isinstance(files, Mapping) or set(files) != set(CONFINEMENT_FILES) \
            or any(not _sha(value) for value in files.values()):
        raise EnvironmentRefused("production_confinement_file_set_invalid")
    if any(files[path] != pin.file_sha256[path] for path in CONFINEMENT_FILES):
        raise EnvironmentRefused("production_confinement_hash_mismatch")
    services = data["services"]
    if not isinstance(services, Mapping) or set(services) != set(CONFINEMENT_SERVICES):
        raise EnvironmentRefused("production_confinement_service_binding_invalid")
    for role, binding in CONFINEMENT_SERVICES.items():
        entry = services[role]
        if not isinstance(entry, Mapping) or set(entry) != _SERVICE_KEYS or dict(entry) != {
                "unit": binding.unit, "apparmor_profile": binding.apparmor_profile,
                "profile_path": binding.profile_path, "attachment_path": binding.attachment_path}:
            raise EnvironmentRefused("production_confinement_service_binding_invalid")
    transients = data["transients"]
    if not isinstance(transients, Mapping) or set(transients) != set(TRANSIENT_CLASSES):
        raise EnvironmentRefused("production_confinement_transient_binding_invalid")
    for role, transient in TRANSIENT_CLASSES.items():
        entry = transients[role]
        if not isinstance(entry, Mapping) or set(entry) != _TRANSIENT_KEYS or dict(entry) != {
                "apparmor_profile": transient.apparmor_profile, "profile_path": transient.profile_path,
                "executable": transient.executable}:
            raise EnvironmentRefused("production_confinement_transient_binding_invalid")
    return PhpFpmConfinement(pin.package_version, pin.sha256sums_sha256, pin.package_tree,
                             MappingProxyType(dict(pin.file_sha256)), REQUIRED_ROLES, TRANSIENT_ROLES)


def _production_config(data: object) -> EnvironmentContract:
    if not isinstance(data, Mapping):
        raise EnvironmentRefused("production_profile_schema_invalid")
    if type(data.get("schema")) is not int or data["schema"] != POLICY_SCHEMA:
        # Schema 1 (dedicated FPM UID, sudo caller) is never accepted by this contract.
        raise EnvironmentRefused("production_profile_schema_invalid")
    if set(data) == _PRODUCTION_KEYS - {"php_fpm_confinement"}:
        raise EnvironmentRefused("production_confinement_missing")
    if set(data) != _PRODUCTION_KEYS:
        raise EnvironmentRefused("production_profile_schema_invalid")
    if data["profile"] != "production" or data["enabled"] is not True:
        raise EnvironmentRefused("production_profile_not_enabled")
    if data["privileged_invocation"] != PRIVILEGED_INVOCATION:
        raise EnvironmentRefused("production_privileged_invocation_invalid")

    paths = {}
    for key in ("app_root", "application_link", "release_root", "incoming_root", "inbox_root", "state_root",
                "backup_root", "shared_env_file", "shared_storage_root", "shared_vendor_root",
                "maintenance_marker", "worker_fence_marker", "scheduler_fence_marker"):
        root = "/var/www/wpcaregrid-production" if key in {"app_root", "application_link", "release_root"} else \
            "/var/lib/wpcaregrid-deploy/production"
        paths[key] = _fixed_path(data[key], label=key, root=root)
    if (paths["app_root"] != "/var/www/wpcaregrid-production"
            or paths["application_link"] != "/var/www/wpcaregrid-production/current"
            or paths["release_root"] != "/var/www/wpcaregrid-production/releases"
            or Path(PRODUCTION_VENDOR_GENERATIONS_ROOT).parent != Path(paths["release_root"])):
        raise EnvironmentRefused("production_application_paths_mismatch")
    expected_data_paths = {
        "incoming_root": "/var/lib/wpcaregrid-deploy/production/incoming",
        "inbox_root": "/var/lib/wpcaregrid-deploy/production/inbox",
        "state_root": "/var/lib/wpcaregrid-deploy/production/state",
        "backup_root": "/var/lib/wpcaregrid-deploy/production/database-backups",
        "shared_env_file": "/var/lib/wpcaregrid-deploy/production/shared/.env",
        "shared_storage_root": "/var/lib/wpcaregrid-deploy/production/shared/storage",
        "shared_vendor_root": "/var/lib/wpcaregrid-deploy/production/shared/vendor",
        "maintenance_marker": "/var/lib/wpcaregrid-deploy/production/state/maintenance",
        "worker_fence_marker": "/var/lib/wpcaregrid-deploy/production/state/workers-disabled",
        "scheduler_fence_marker": "/var/lib/wpcaregrid-deploy/production/state/scheduler-paused",
    }
    if any(paths[key] != expected for key, expected in expected_data_paths.items()):
        raise EnvironmentRefused("production_path_layout_invalid")
    roots = tuple(expected_data_paths[key] for key in (
        "incoming_root", "inbox_root", "state_root", "backup_root",
        "shared_env_file", "shared_storage_root", "shared_vendor_root",
    ))
    if any(not _disjoint(left, right) for index, left in enumerate(roots) for right in roots[index + 1:]):
        raise EnvironmentRefused("production_path_roles_overlap")
    if any(not _disjoint(value, "/var/lib/wpcaregrid-deploy/staging-next") for value in roots):
        raise EnvironmentRefused("production_staging_path_overlap")

    database = data["database"]
    isolated_database = data["isolated_database"]
    if (not isinstance(database, str) or _IDENTIFIER.fullmatch(database) is None
            or not database.startswith("wpcg_prod_") or not isinstance(isolated_database, str)
            or _IDENTIFIER.fullmatch(isolated_database) is None or isolated_database == database
            or not isolated_database.startswith("wpcg_prod_restore_")):
        raise EnvironmentRefused("production_database_identity_invalid")
    host = data["host"]
    if not isinstance(host, str) or host not in {"wpcaregrid.com", "www.wpcaregrid.com"}:
        raise EnvironmentRefused("production_host_identity_invalid")
    if data["database_host"] != "127.0.0.1" or data["isolated_database_host"] != "127.0.0.1":
        raise EnvironmentRefused("production_database_host_invalid")
    socket_path = data["database_socket"]
    if not isinstance(socket_path, str) or re.fullmatch(r"/run/mysqld/[a-z0-9][a-z0-9._-]{0,62}\.sock", socket_path) is None:
        raise EnvironmentRefused("production_database_socket_invalid")
    if socket_path in FOREIGN_DATABASE_SOCKETS or socket_path != PRODUCTION_DATABASE_SOCKET:
        raise EnvironmentRefused("production_database_socket_mismatch")
    db_port = _positive_int(data["database_port"], "database_port", maximum=65535)
    isolated_port = _positive_int(data["isolated_database_port"], "isolated_database_port", maximum=65535)
    if db_port == isolated_port:
        raise EnvironmentRefused("production_restore_endpoint_not_isolated")
    for field in ("database_server_uuid_sha256", "isolated_database_uuid_sha256"):
        if not _sha(data[field]):
            raise EnvironmentRefused(f"{field}_invalid")
    if data["database_server_uuid_sha256"] == data["isolated_database_uuid_sha256"]:
        raise EnvironmentRefused("production_restore_instance_not_isolated")

    if data["php_version"] != "8.5":
        # The confinement package binds the PHP 8.5 executable, socket and unit names.
        raise EnvironmentRefused("production_php_version_invalid")
    if data["mysql_version"] != "8.4":
        raise EnvironmentRefused("production_mysql_version_invalid")
    if data["deploy_user"] != TRANSFER_USER:
        # deploy is the untrusted transfer identity only; no new account is created.
        raise EnvironmentRefused("production_deploy_identity_invalid")
    socket = _fixed_path(data["php_fpm_socket"], label="php_fpm_socket", root="/run/php")
    expected_socket = "/run/php/wpcaregrid-production-php8.5-fpm.sock"
    expected_unit = CONFINEMENT_SERVICES["production"].unit
    if socket != expected_socket or data["php_fpm_unit"] != expected_unit:
        raise EnvironmentRefused("production_php_fpm_socket_invalid")
    uid = _positive_int(data["php_fpm_uid"], "php_fpm_uid")
    gid = _positive_int(data["php_fpm_gid"], "php_fpm_gid")
    deploy_uid = _positive_int(data["deploy_uid"], "deploy_uid")
    # Validate the confinement binding before admitting the shared identity: the
    # shared www-data UID/GID is acceptable only with the exact approved binding.
    confinement = _confinement_config(data["php_fpm_confinement"])
    if uid != WWW_DATA_UID or gid != WWW_DATA_GID:
        raise EnvironmentRefused("production_php_fpm_identity_must_be_shared_www_data")
    if deploy_uid in {STAGING_NEXT_DEPLOY_UID, WWW_DATA_UID, WWW_DATA_GID}:
        raise EnvironmentRefused("production_unix_identity_not_isolated")
    workers = data["worker_programs"]
    if (not isinstance(workers, list) or len(workers) != 2
            or any(not isinstance(item, str) for item in workers)
            or len(set(workers)) != 2
            or any(not item.startswith("wpcaregrid-production-")
                   or _PROFILE_NAME.fullmatch(item) is None for item in workers)):
        raise EnvironmentRefused("production_worker_scope_invalid")
    scheduler = data["scheduler_unit"]
    if not isinstance(scheduler, str) or not scheduler.startswith("wpcaregrid-production-") \
            or not scheduler.endswith(".timer") \
            or _PROFILE_NAME.fullmatch(scheduler.removesuffix(".timer")) is None:
        raise EnvironmentRefused("production_scheduler_scope_invalid")

    return EnvironmentContract(
        name="production", enabled=True, app_root=paths["app_root"], application_link=paths["application_link"],
        release_root=paths["release_root"], incoming_root=paths["incoming_root"], inbox_root=paths["inbox_root"],
        state_root=paths["state_root"], backup_root=paths["backup_root"], shared_env_file=paths["shared_env_file"],
        shared_storage_root=paths["shared_storage_root"], shared_vendor_root=paths["shared_vendor_root"],
        database=database, database_host="127.0.0.1", database_port=db_port,
        database_server_uuid_sha256=data["database_server_uuid_sha256"],
        isolated_database=isolated_database, isolated_database_host="127.0.0.1",
        isolated_database_port=isolated_port, isolated_database_uuid_sha256=data["isolated_database_uuid_sha256"],
        host=host, mysql_version="8.4", deploy_user=TRANSFER_USER, deploy_uid=deploy_uid,
        php_version="8.5", php_fpm_socket=socket, php_fpm_unit=expected_unit,
        php_fpm_uid=uid, php_fpm_gid=gid, worker_programs=tuple(workers), scheduler_unit=scheduler,
        maintenance_marker=paths["maintenance_marker"], worker_fence_marker=paths["worker_fence_marker"],
        scheduler_fence_marker=paths["scheduler_fence_marker"],
        privileged_invocation=PRIVILEGED_INVOCATION, php_fpm_confinement=confinement,
        database_socket=socket_path,
    )


def resolve_environment(name: str, *, production_config: Mapping[str, object] | None = None) -> EnvironmentContract:
    """Validate a complete production policy. Staging is not served by this contract."""
    confinement_pin()
    if not isinstance(name, str) or name not in PROFILES:
        raise EnvironmentRefused("environment_unknown")
    if production_config is None:
        raise EnvironmentRefused("production_profile_configuration_missing")
    return _production_config(production_config)


# --------------------------------------------------------------------------
# Schema-3 observation (collected as root by the helper backend).
# --------------------------------------------------------------------------

_OBSERVATION_KEYS = frozenset({"schema", "apparmor_enabled", "production_jobs_fence", "files", "services",
                               "www_data_scheduled_jobs", "helper", "same_uid_peers", "service_members"})
_SCHEDULED_JOB_KEYS = frozenset({"complete", "crontab_present", "system_cron_entries", "at_jobs"})
_HELPER_KEYS = frozenset({"pid", "starttime", "cgroup", "deploy_cli_profile_mode", "deploy_cli_cmdline_sha256",
                          "build_cli_profile_mode", "build_cli_cmdline_sha256",
                          "phase2b_cli_profile_mode", "phase2b_cli_cmdline_sha256"})
_FENCE_KEYS = frozenset({"units", "supervisor", "markers"})
_FENCE_UNIT_KEYS = frozenset({"load_state", "active_state", "unit_file_state"})
_FENCE_SUPERVISOR_KEYS = frozenset({"unit_state", "config_complete", "runtime_available", "programs"})
_FENCE_PROGRAM_KEYS = frozenset({"name", "state", "autostart"})
_FENCE_MARKER_KEYS = frozenset({"type", "uid", "gid", "mode", "nlink", "sha256"})
# Program states the collector may report. Only STOPPED (runtime) or SUPERVISOR_INACTIVE
# (supervisor.service observed inactive) can be fenced; NOT_LOADED and every other state refuse.
_FENCE_PROGRAM_STATES = frozenset({"STOPPED", "STARTING", "RUNNING", "BACKOFF", "STOPPING", "EXITED", "FATAL",
                                   "UNKNOWN", "NOT_LOADED", "SUPERVISOR_INACTIVE"})
PRODUCTION_PRIVATE_ROOTS = ("/var/www/wpcaregrid-production", "/var/lib/wpcaregrid-deploy/production")


def fence_marker_bytes(kind: str) -> bytes:
    """Exact Phase B fence marker content (deployment_transaction_v2.verify_background_fences)."""
    if kind == "worker_fence_marker":
        return b"schema=1;profile=production;workers=disabled\n"
    if kind == "scheduler_fence_marker":
        return b"schema=1;profile=production;scheduler=paused\n"
    raise EnvironmentRefused("confinement_observation_invalid")


def production_job_fence_scope(contract: EnvironmentContract) -> Mapping[str, object]:
    """The exact units, Supervisor program scope and marker paths the production fence covers."""
    timer = contract.scheduler_unit
    if not isinstance(timer, str) or not timer.endswith(".timer") or not contract.worker_programs \
            or not contract.worker_fence_marker or not contract.scheduler_fence_marker:
        raise EnvironmentRefused("confinement_not_bound")
    return MappingProxyType({
        "units": (timer, timer.removesuffix(".timer") + ".service"),
        "worker_programs": tuple(contract.worker_programs),
        "program_prefix": "wpcaregrid-production-",
        "markers": MappingProxyType({"worker_fence_marker": contract.worker_fence_marker,
                                     "scheduler_fence_marker": contract.scheduler_fence_marker}),
    })


def production_program_scoped(name: str, scope: Mapping[str, object]) -> bool:
    base = name.split(":", 1)[-1]
    stem = re.sub(r"_[0-9]+\Z", "", base)  # numprocs instances: <name>_00, <name>_01, ...
    return any(item in scope["worker_programs"] or item.startswith(scope["program_prefix"])
               for item in (base, stem))
_OBSERVED_FILE_KEYS = frozenset({"sha256", "uid", "gid", "mode", "type", "nlink", "parents_trusted"})
_OBSERVED_SERVICE_KEYS = frozenset({"unit", "load_state", "active_state", "main_pid", "main_label",
                                    "apparmor_profile_property", "loaded_profile_mode"})
_PEERS_KEYS = frozenset({"complete", "incomplete_reasons", "processes"})
_PEER_KEYS = frozenset({"pid", "starttime", "uids", "gids", "groups", "ppid", "state", "comm", "exe", "argv0",
                        "cmdline_sha256", "cgroup", "unit", "label", "fds"})
_REASON = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")
_ACTIVE_SERVICE_STATES = frozenset({"active"})
_JOB_SERVICE_STATES = frozenset({"active", "inactive", "activating", "deactivating"})


def _pid(value: object) -> bool:
    return type(value) is int and 1 < value < 2**22 + 1


def _enforce(profile: str) -> str:
    return f"{profile} (enforce)"


def _enforced_labels(profile: str) -> tuple[str, str]:
    """Return the only enforce labels confinement package 1.0.31 pins.

    The package accepts the direct profile label and the single observed
    ``unconfined//&<profile>`` stack. Any other stack, wildcard, probe suffix or
    profile is not equivalent and must be refused by the helper as well.
    """
    return (_enforce(profile), f"unconfined//&{profile} (enforce)")


def _label_enforced(profile: str, label: object) -> bool:
    return label in _enforced_labels(profile)


def _verify_files(pin: ConfinementPin, files: object) -> None:
    if not isinstance(files, Mapping):
        raise EnvironmentRefused("confinement_observation_invalid")
    if set(CONFINEMENT_FILES) - set(files):
        raise EnvironmentRefused("confinement_file_missing")
    if set(files) != set(CONFINEMENT_FILES):
        raise EnvironmentRefused("confinement_observation_extra_file")
    for path in CONFINEMENT_FILES:
        observed = files[path]
        if not isinstance(observed, Mapping) or set(observed) != _OBSERVED_FILE_KEYS \
                or not all(type(observed[key]) is int for key in ("uid", "gid", "mode", "nlink")) \
                or type(observed["parents_trusted"]) is not bool or not isinstance(observed["type"], str):
            raise EnvironmentRefused("confinement_observation_invalid")
        if observed["type"] != "regular":
            raise EnvironmentRefused("confinement_file_not_regular")
        if observed["uid"] != 0 or observed["gid"] != 0:
            raise EnvironmentRefused("confinement_file_not_root_owned")
        if observed["mode"] != 0o644 or observed["nlink"] != 1:
            raise EnvironmentRefused("confinement_file_mode_invalid")
        if observed["parents_trusted"] is not True:
            raise EnvironmentRefused("confinement_file_parent_untrusted")
        if not _sha(observed["sha256"]) or observed["sha256"] != pin.file_sha256[path]:
            raise EnvironmentRefused("confinement_file_hash_mismatch")


def _verify_services(services: object) -> None:
    if not isinstance(services, Mapping):
        raise EnvironmentRefused("confinement_observation_invalid")
    if set(REQUIRED_ROLES) - set(services):
        raise EnvironmentRefused("confinement_service_unobserved")
    if set(services) != set(REQUIRED_ROLES):
        raise EnvironmentRefused("confinement_observation_extra_service")
    for role in REQUIRED_ROLES:
        binding = CONFINEMENT_SERVICES[role]
        entry = services[role]
        if not isinstance(entry, Mapping) or set(entry) != _OBSERVED_SERVICE_KEYS \
                or not all(isinstance(entry[key], str) for key in (
                    "unit", "load_state", "active_state", "apparmor_profile_property", "loaded_profile_mode",
                    "main_label")) or type(entry["main_pid"]) is not int:
            raise EnvironmentRefused("confinement_observation_invalid")
        if entry["unit"] != binding.unit:
            raise EnvironmentRefused("confinement_service_unit_mismatch")
        allowed = _ACTIVE_SERVICE_STATES if role in SERVING_ROLES else _JOB_SERVICE_STATES
        if entry["load_state"] != "loaded" or entry["active_state"] not in allowed:
            raise EnvironmentRefused("confinement_service_not_active")
        attachment = entry["apparmor_profile_property"]
        if attachment == "":
            raise EnvironmentRefused("confinement_service_unattached")
        if attachment.startswith("-"):
            raise EnvironmentRefused("confinement_service_attachment_fail_open")
        if attachment != binding.apparmor_profile:
            raise EnvironmentRefused("confinement_service_profile_mismatch")
        if entry["loaded_profile_mode"] != "enforce":
            raise EnvironmentRefused("confinement_profile_not_enforced")
        if entry["active_state"] == "active":
            # The (often root) master/main process is attached too, not only its www-data workers.
            if not _pid(entry["main_pid"]):
                raise EnvironmentRefused("confinement_service_not_active")
            if not _label_enforced(binding.apparmor_profile, entry["main_label"]):
                raise EnvironmentRefused("confinement_master_not_confined")
        elif entry["main_label"] != "":
            # Not active: no main label is read; its www-data processes are still in the peer inventory.
            raise EnvironmentRefused("confinement_observation_invalid")


def _verify_no_www_data_scheduled_jobs(jobs: object) -> None:
    """Shim-free model: www-data may own no crontab, system cron line or at job."""
    if not isinstance(jobs, Mapping) or set(jobs) != _SCHEDULED_JOB_KEYS or type(jobs["complete"]) is not bool \
            or type(jobs["crontab_present"]) is not bool \
            or type(jobs["system_cron_entries"]) is not int or type(jobs["at_jobs"]) is not int \
            or jobs["system_cron_entries"] < 0 or jobs["at_jobs"] < 0:
        raise EnvironmentRefused("confinement_observation_invalid")
    if jobs["complete"] is not True:
        raise EnvironmentRefused("confinement_www_data_jobs_unverifiable")
    if jobs["crontab_present"] or jobs["system_cron_entries"] or jobs["at_jobs"]:
        raise EnvironmentRefused("confinement_www_data_scheduled_job_present")


def _verify_helper(helper: object) -> Mapping:
    """The root helper console that may own transient production CLI peers.

    Both split profiles (deploy runtime probe, build cache commands) must be
    loaded in enforce mode and the helper must declare the exact command-line
    digests allowed for each class.
    """
    if not isinstance(helper, Mapping) or set(helper) != _HELPER_KEYS or not _pid(helper["pid"]) \
            or type(helper["starttime"]) is not int or helper["starttime"] < 0 \
            or not isinstance(helper["cgroup"], str) \
            or not isinstance(helper["deploy_cli_profile_mode"], str) \
            or not isinstance(helper["build_cli_profile_mode"], str) \
            or not isinstance(helper["phase2b_cli_profile_mode"], str):
        raise EnvironmentRefused("confinement_observation_invalid")
    for key in ("deploy_cli_cmdline_sha256", "build_cli_cmdline_sha256", "phase2b_cli_cmdline_sha256"):
        digests = helper[key]
        if not isinstance(digests, (list, tuple)) or not 1 <= len(digests) <= 8 \
                or len(set(digests)) != len(digests) or not all(_sha(item) for item in digests):
            raise EnvironmentRefused("confinement_observation_invalid")
    if _HELPER_SESSION_CGROUP.fullmatch(helper["cgroup"]) is None:
        raise EnvironmentRefused("confinement_helper_not_root_console_session")
    if helper["deploy_cli_profile_mode"] != "enforce":
        raise EnvironmentRefused("confinement_deploy_cli_profile_not_enforced")
    if helper["build_cli_profile_mode"] != "enforce":
        raise EnvironmentRefused("confinement_build_cli_profile_not_enforced")
    if helper["phase2b_cli_profile_mode"] != "enforce":
        raise EnvironmentRefused("confinement_phase2b_cli_profile_not_enforced")
    return helper


def _peer_valid(peer: object) -> bool:
    return (isinstance(peer, Mapping) and set(peer) == _PEER_KEYS and _pid(peer["pid"])
            and type(peer["starttime"]) is int and peer["starttime"] >= 0
            and type(peer["ppid"]) is int and peer["ppid"] >= 0
            and isinstance(peer["uids"], (list, tuple)) and len(peer["uids"]) == 4
            and isinstance(peer["gids"], (list, tuple)) and len(peer["gids"]) == 4
            and isinstance(peer["groups"], (list, tuple))
            and all(type(v) is int and v >= 0 for v in (*peer["uids"], *peer["gids"], *peer["groups"]))
            and all(isinstance(peer[k], str) for k in ("state", "comm", "exe", "argv0", "cgroup", "unit", "label"))
            and _sha(peer["cmdline_sha256"])
            and isinstance(peer["fds"], (list, tuple)) and all(isinstance(fd, str) for fd in peer["fds"]))


def _forbidden_descriptor(peer: Mapping, production_side: bool, role: str | None = None) -> None:
    forbidden = _STAGING_PRIVATE if production_side else _PRODUCTION_PRIVATE
    for target in peer["fds"]:
        path = target.removesuffix(" (deleted)")
        if not production_side and role == "nginx" and path.startswith(_PRODUCTION_RELEASES):
            # Nginx may hold descriptors only to the public assets of a pinned release.
            # Resolved /proc fd links use the real releases/<sha>/public path, not current/.
            tail = path[len(_PRODUCTION_RELEASES):]
            release, separator, public_path = tail.partition("/")
            if separator and re.fullmatch(r"[0-9a-f]{40}", release) and public_path.startswith("public/") \
                    and public_path != "public/storage" and not public_path.startswith("public/storage/"):
                continue
        if path.startswith(forbidden) or path + "/" in forbidden:
            raise EnvironmentRefused("confinement_peer_foreign_descriptor")


def _classify_peer(peer: Mapping, helper: Mapping) -> str:
    """Map one www-data process to exactly one permitted class or refuse. No class is unconfined."""
    unit, label, exe = peer["unit"], peer["label"], peer["exe"]
    if unit and peer["cgroup"] != f"/system.slice/{unit}":
        raise EnvironmentRefused("confinement_peer_cgroup_unexpected")
    if label == "unconfined":
        raise EnvironmentRefused("confinement_same_uid_peer_unconfined")
    if not label.endswith(" (enforce)"):
        raise EnvironmentRefused("confinement_process_not_confined")  # complain, kill, unknown modes
    transient = next((item for item in TRANSIENT_CLASSES.values()
                      if _label_enforced(item.apparmor_profile, label)), None)
    if transient is not None:
        # Transient application PHP started by this root helper console, nowhere else.
        # Since 1.0.6 the package splits the read-only runtime probe (deploy) from the offline cache
        # builders (build); 1.0.31 adds the isolated Phase 2B rehearsal class. Each class has its
        # own helper-declared command digests.
        prefix = {"production-deploy-cli": "deploy", "production-build-cli": "build",
                  "production-phase2b-cli": "phase2b"}[transient.name]
        if unit or peer["cgroup"] != helper["cgroup"]:
            raise EnvironmentRefused(f"confinement_{prefix}_cli_outside_helper_session")
        if exe != transient.executable or peer["argv0"] != transient.executable:
            raise EnvironmentRefused("confinement_peer_executable_unexpected")
        if any(v != WWW_DATA_UID for v in peer["uids"]) or any(v != WWW_DATA_GID for v in peer["gids"]) \
                or any(v != WWW_DATA_GID for v in peer["groups"]):
            raise EnvironmentRefused(f"confinement_{prefix}_cli_identity_invalid")
        if peer["starttime"] < helper["starttime"]:
            # Only children of this helper run: nothing left over from an earlier run.
            raise EnvironmentRefused(f"confinement_{prefix}_cli_stale")
        if peer["cmdline_sha256"] not in helper[f"{prefix}_cli_cmdline_sha256"]:
            raise EnvironmentRefused(f"confinement_{prefix}_cli_command_unexpected")
        _forbidden_descriptor(peer, production_side=True)
        return transient.name
    candidates = [role for role in REQUIRED_ROLES if CONFINEMENT_SERVICES[role].unit == unit]
    if not candidates:
        if any(_label_enforced(b.apparmor_profile, label) for b in CONFINEMENT_SERVICES.values()):
            raise EnvironmentRefused("confinement_peer_label_outside_unit")
        raise EnvironmentRefused("confinement_same_uid_peer_unknown")
    role = candidates[0]
    if not _label_enforced(CONFINEMENT_SERVICES[role].apparmor_profile, label):
        raise EnvironmentRefused("confinement_peer_label_outside_unit")
    if exe not in CLASS_EXECUTABLES[role]:
        raise EnvironmentRefused("confinement_peer_executable_unexpected")
    _forbidden_descriptor(peer, production_side=role == "production", role=role)
    return role


def _verify_peers(peers: object, services: Mapping, helper: Mapping, *, allow_transients: bool) -> None:
    if not isinstance(peers, Mapping) or set(peers) != _PEERS_KEYS or type(peers["complete"]) is not bool \
            or not isinstance(peers["processes"], (list, tuple)) \
            or not isinstance(peers["incomplete_reasons"], (list, tuple)) \
            or any(not isinstance(r, str) or _REASON.fullmatch(r) is None for r in peers["incomplete_reasons"]):
        raise EnvironmentRefused("confinement_observation_invalid")
    if peers["complete"] is not True or peers["incomplete_reasons"]:
        raise EnvironmentRefused("confinement_peer_inventory_incomplete")
    seen: set[int] = set()
    roles_seen: set[str] = set()
    roles_by_pid: dict[int, str] = {}
    for peer in peers["processes"]:
        if not _peer_valid(peer) or peer["pid"] in seen:
            raise EnvironmentRefused("confinement_observation_invalid")
        seen.add(peer["pid"])
        if WWW_DATA_UID not in peer["uids"] and WWW_DATA_GID not in peer["gids"] \
                and WWW_DATA_GID not in peer["groups"]:
            raise EnvironmentRefused("confinement_observation_invalid")  # collector must list only www-data peers
        classified = _classify_peer(peer, helper)
        if not allow_transients and classified in TRANSIENT_ROLES:
            raise EnvironmentRefused("confinement_cli_process_survived")
        roles_seen.add(classified)
        roles_by_pid[peer["pid"]] = classified
    for role in SERVING_ROLES:
        if role not in roles_seen:
            raise EnvironmentRefused("confinement_worker_labels_missing")
        main_pid = services[role]["main_pid"]
        if role == "production":
            # The immutable production unit deliberately runs its FPM master as www-data.
            # It must be in the complete peer inventory and classify as production.
            if main_pid not in seen or roles_by_pid.get(main_pid) != "production":
                raise EnvironmentRefused("confinement_worker_labels_missing")
        elif main_pid in seen:
            raise EnvironmentRefused("confinement_observation_invalid")


def _verify_service_members(members: object, services: Mapping, peers: object) -> None:
    """Verify descriptors and labels for every member of each bound service cgroup."""
    if not isinstance(members, Mapping) or set(members) != _PEERS_KEYS \
            or type(members["complete"]) is not bool or not isinstance(members["processes"], (list, tuple)) \
            or not isinstance(members["incomplete_reasons"], (list, tuple)) \
            or any(not isinstance(r, str) or _REASON.fullmatch(r) is None for r in members["incomplete_reasons"]):
        raise EnvironmentRefused("confinement_observation_invalid")
    if members["complete"] is not True or members["incomplete_reasons"]:
        raise EnvironmentRefused("confinement_peer_inventory_incomplete")
    by_pid: dict[int, Mapping] = {}
    roles_by_unit = {binding.unit: role for role, binding in CONFINEMENT_SERVICES.items()}
    found_by_unit: dict[str, set[int]] = {unit: set() for unit in roles_by_unit}
    for process in members["processes"]:
        if not _peer_valid(process) or process["pid"] in by_pid:
            raise EnvironmentRefused("confinement_observation_invalid")
        role = roles_by_unit.get(process["unit"])
        if role is None:
            raise EnvironmentRefused("confinement_peer_cgroup_unexpected")
        expected_cgroup = f"/system.slice/{process['unit']}"
        if process["cgroup"] != expected_cgroup and not process["cgroup"].startswith(expected_cgroup + "/"):
            raise EnvironmentRefused("confinement_peer_cgroup_unexpected")
        if not _label_enforced(CONFINEMENT_SERVICES[role].apparmor_profile, process["label"]):
            raise EnvironmentRefused("confinement_master_not_confined")
        _forbidden_descriptor(process, production_side=role == "production", role=role)
        by_pid[process["pid"]] = process
        found_by_unit[process["unit"]].add(process["pid"])
    for role, binding in CONFINEMENT_SERVICES.items():
        main_pid = services[role]["main_pid"]
        if services[role]["active_state"] == "active":
            process = by_pid.get(main_pid)
            if process is None or process["unit"] != binding.unit \
                    or process["label"] != services[role]["main_label"]:
                raise EnvironmentRefused("confinement_service_member_missing")
        elif found_by_unit[binding.unit]:
            raise EnvironmentRefused("confinement_service_member_unexpected")
    for peer in peers["processes"]:
        if peer["unit"] in roles_by_unit:
            member = by_pid.get(peer["pid"])
            if member is None or any(member[key] != peer[key] for key in (
                    "starttime", "uids", "gids", "groups", "cgroup", "label", "exe")):
                raise EnvironmentRefused("confinement_service_member_missing")


def _verify_production_jobs_fenced(contract: EnvironmentContract, fence: object, services: object) -> None:
    """Production queue workers and scheduler must be provably unable to run."""
    scope = production_job_fence_scope(contract)
    if not isinstance(fence, Mapping) or set(fence) != _FENCE_KEYS or not isinstance(fence["units"], Mapping) \
            or not isinstance(fence["supervisor"], Mapping) or not isinstance(fence["markers"], Mapping) \
            or not isinstance(services, Mapping):
        raise EnvironmentRefused("confinement_observation_invalid")
    units = fence["units"]
    if set(units) != set(scope["units"]):
        raise EnvironmentRefused("confinement_production_jobs_unverifiable")
    for unit in scope["units"]:
        state = units[unit]
        if not isinstance(state, Mapping) or set(state) != _FENCE_UNIT_KEYS \
                or not all(isinstance(state[key], str) for key in _FENCE_UNIT_KEYS):
            raise EnvironmentRefused("confinement_observation_invalid")
        # masked = linked to /dev/null: nothing (timer, dependency, systemctl start) can start it.
        if state["load_state"] != "masked" or state["unit_file_state"] != "masked" \
                or state["active_state"] != "inactive":
            raise EnvironmentRefused("confinement_production_jobs_not_fenced")
    supervisor = fence["supervisor"]
    if set(supervisor) != _FENCE_SUPERVISOR_KEYS or type(supervisor["config_complete"]) is not bool \
            or type(supervisor["runtime_available"]) is not bool \
            or not isinstance(supervisor["programs"], (list, tuple)):
        raise EnvironmentRefused("confinement_observation_invalid")
    supervisor_unit = supervisor["unit_state"]
    if not isinstance(supervisor_unit, Mapping) or set(supervisor_unit) != _FENCE_UNIT_KEYS \
            or not all(isinstance(supervisor_unit[key], str) for key in _FENCE_UNIT_KEYS):
        raise EnvironmentRefused("confinement_observation_invalid")
    if supervisor["config_complete"] is not True:
        raise EnvironmentRefused("confinement_production_jobs_unverifiable")
    absent = (supervisor_unit["load_state"] == "not-found"
              and supervisor_unit["active_state"] == "inactive"
              and supervisor_unit["unit_file_state"] == "not-found")
    active = (supervisor_unit["load_state"] == "loaded"
              and supervisor_unit["active_state"] == "active"
              and supervisor_unit["unit_file_state"] not in {"", "not-found", "masked"})
    if absent:
        if supervisor["runtime_available"] is not False or supervisor["programs"]:
            raise EnvironmentRefused("confinement_production_jobs_unverifiable")
    elif active:
        if supervisor["runtime_available"] is not True:
            raise EnvironmentRefused("confinement_production_jobs_unverifiable")
    else:
        # Transitional, failed, malformed and loaded-inactive states never mean "no jobs".
        raise EnvironmentRefused("confinement_production_jobs_unverifiable")
    names = set()
    for program in supervisor["programs"]:
        if not isinstance(program, Mapping) or set(program) != _FENCE_PROGRAM_KEYS \
                or not isinstance(program["name"], str) or program["state"] not in _FENCE_PROGRAM_STATES \
                or type(program["autostart"]) is not bool or program["name"] in names:
            raise EnvironmentRefused("confinement_observation_invalid")
        names.add(program["name"])
        stopped = active and program["state"] == "STOPPED"
        # Absent is preferred; a defined production program must be exactly stopped and never autostart.
        if not stopped or program["autostart"] is not False:
            raise EnvironmentRefused("confinement_production_jobs_not_fenced")
    markers = fence["markers"]
    if set(markers) != set(scope["markers"]):
        raise EnvironmentRefused("confinement_observation_invalid")
    for kind in scope["markers"]:
        marker = markers[kind]
        if marker is None:
            raise EnvironmentRefused("confinement_production_jobs_not_fenced")
        if not isinstance(marker, Mapping) or set(marker) != _FENCE_MARKER_KEYS \
                or not all(type(marker[key]) is int for key in ("uid", "gid", "mode", "nlink")):
            raise EnvironmentRefused("confinement_observation_invalid")
        if marker["type"] != "regular" or marker["uid"] != 0 or marker["gid"] != 0 or marker["mode"] != 0o600 \
                or marker["nlink"] != 1 \
                or marker["sha256"] != hashlib.sha256(fence_marker_bytes(kind)).hexdigest():
            raise EnvironmentRefused("confinement_production_fence_marker_invalid")


def verify_confinement_observation(contract: EnvironmentContract, observation: object, *,
                                   allow_transients: bool = True) -> None:
    """Refuse unless a root-collected schema-3 observation matches the binding exactly.

    ``observation``::

        {"schema": 3, "apparmor_enabled": bool,
         "production_jobs_fence": {
             "units": {<scheduler .timer>, <twin .service>: {load_state, active_state, unit_file_state}},
             "supervisor": {config_complete, runtime_available,
                            programs: [{name, state, autostart}]},   # production-scoped only
             "markers": {worker_fence_marker, scheduler_fence_marker:
                         {type, uid, gid, mode, nlink, sha256} | None}},
         "files": {installed_path: {sha256, uid, gid, mode, type, nlink, parents_trusted}},
         "services": {role: {unit, load_state, active_state, main_pid, main_label,
                             apparmor_profile_property, loaded_profile_mode}},
         "www_data_scheduled_jobs": {complete, crontab_present, system_cron_entries, at_jobs},
         "helper": {pid, starttime, cgroup,
                    deploy_cli_profile_mode, deploy_cli_cmdline_sha256: [hex],
                    build_cli_profile_mode, build_cli_cmdline_sha256: [hex]},
         "same_uid_peers": {complete, incomplete_reasons,
                            processes: [{pid, starttime, uids, gids, groups, ppid, state, comm, exe, argv0,
                                         cmdline_sha256, cgroup, unit, label, fds}]}}

    ``same_uid_peers`` lists every live process whose real, effective, saved or
    filesystem UID or GID, or any supplementary group, is www-data, independent
    of its command name. Each
    must map to exactly one class: its systemd unit (from the kernel cgroup),
    one of the exact 1.0.31 enforce labels bound to that unit
    (``<profile> (enforce)`` or ``unconfined//&<profile> (enforce)``), an
    executable allowed for that class and no descriptor into the other
    environment's private trees. There is no unconfined class. The production
    deploy-CLI class (``wpcaregrid-php-cli-production-deploy``) is only
    ``/usr/bin/php8.5``
    (exe and argv0) as 33/33 with no other supplementary group, started after the
    current helper process, running one of the helper's exact command lines inside
    the helper's own root console session cgroup, never a service unit. The
    production build-CLI class (``wpcaregrid-php-cli-production-build``) has the
    same identity, lifetime and cgroup rules and must run one of the helper's
    build command lines; both profiles must be loaded in enforce mode. No www-data
    crontab, system cron line or at job may exist. Unknown, unconfined, complain-mode,
    mislabelled or incomplete evidence refuses.

    The production jobs fence is checked first: both scheduler units masked and
    inactive, every production-scoped Supervisor program (by name or by a
    command/directory under a production tree) exactly STOPPED with
    ``autostart`` false (or supervisor itself observed inactive), and both
    root-owned ``0600`` Phase B fence markers with their exact content.
    Passing means the recorded state matches; kernel enforcement is a separate
    live gate.
    """
    pin = confinement_pin()
    confinement = getattr(contract, "php_fpm_confinement", None)
    if (getattr(contract, "name", None) != "production" or not isinstance(confinement, PhpFpmConfinement)
            or confinement.package_version != pin.package_version
            or confinement.sha256sums_sha256 != pin.sha256sums_sha256
            or confinement.package_tree != pin.package_tree
            or dict(confinement.file_sha256) != dict(pin.file_sha256)
            or tuple(confinement.roles) != REQUIRED_ROLES
            or tuple(confinement.transients) != TRANSIENT_ROLES):
        raise EnvironmentRefused("confinement_not_bound")
    if not isinstance(observation, Mapping) or set(observation) != _OBSERVATION_KEYS \
            or type(observation["schema"]) is not int or observation["schema"] != OBSERVATION_SCHEMA \
            or type(observation["apparmor_enabled"]) is not bool:
        raise EnvironmentRefused("confinement_observation_invalid")
    # GO-13 keeps background SaaS processing disabled: the production jobs fence is
    # checked before any confinement evidence and refuses on any missing element.
    _verify_production_jobs_fenced(contract, observation["production_jobs_fence"], observation["services"])
    if observation["apparmor_enabled"] is not True:
        raise EnvironmentRefused("confinement_apparmor_disabled")
    _verify_files(pin, observation["files"])
    _verify_services(observation["services"])
    _verify_no_www_data_scheduled_jobs(observation["www_data_scheduled_jobs"])
    helper = _verify_helper(observation["helper"])
    _verify_peers(observation["same_uid_peers"], observation["services"], helper,
                  allow_transients=allow_transients)
    _verify_service_members(observation["service_members"], observation["services"], observation["same_uid_peers"])
