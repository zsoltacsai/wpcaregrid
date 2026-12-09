#!/usr/bin/env python3
"""Durable fail-closed journal for a fixed WP CareGrid environment release.

The journal is deliberately only a transaction coordinator: it does not run SQL,
create backups, open a maintenance gate, or select a database. Callers must pass
independently verified receipts and schema/ledger fingerprints. An interrupted
migration can be resumed only when observed ledger and schema evidence proves
either completion or that no database change occurred.

Version 2.1.41 keeps the Phase B backup-SQL guard required for ordinary MySQL
dumps, the durable Phase 2B DBA handoff for the pinned trigger pair and the
measured 2.1.23 policy-loader key-set fix. It adds one separate socket
transport for the first-install empty-target observation: the production
metadata verifier talks to the exact production socket, while every
trigger-bearing restore keeps the exact isolated restore socket and the
reviewed isolated rehearsal administrator as a separate import identity. The
restore-socket pin is not relaxed; each transport accepts only its own literal
socket and credential scope.
"""

from __future__ import annotations

import fcntl
import gzip
import hashlib
import json
import os
import re
import select
import secrets
import stat
import subprocess
import time
from bisect import bisect_left
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator, Mapping


PROFILE = "staging-next"
DATABASE = "wpcg_staging_next"
SCHEMA = 4
SHA_RE = re.compile(r"[0-9a-f]{64}\Z")
PHASE_B_POLICY_PATH = Path("/etc/wpcaregrid-deploy/profiles/staging-next-phase-b-2.0.0.json")
PHASE_B_CREDENTIALS_PATH = Path("/etc/wpcaregrid-deploy/credentials/staging-next-database-2.0.0.json")
PHASE_B_BACKUP_PATH = Path("/var/lib/wpcaregrid-deploy/staging-next/database-backups")
PHASE_B_TARGET_HOST = "127.0.0.1"
PHASE_B_TARGET_PORT = 3306
PHASE_B_RESTORE_HOST = "127.0.0.1"
PHASE_B_RESTORE_PORT = 3307
# The isolated restore instance socket. The production rehearsal runner is socket-only and
# embeds this path literally. Optional in the shared policy; required for a production Phase 2B run.
PHASE2B_RESTORE_SOCKET = "/run/mysqld/wpcaregrid-production-restore.sock"
# The first-install empty-target observation uses the production instance socket.
# This is a distinct transport scope from PHASE2B_RESTORE_SOCKET and neither
# helper accepts the other's path.
PRODUCTION_DATABASE_SOCKET = "/run/mysqld/wpcaregrid-production.sock"
PHASE2B_TRIGGER_TABLES = ("transition_v2_requests", "transition_history_events")
PHASE_B_WORKERS = ("wpcaregrid-staging-next-default", "wpcaregrid-staging-next-backups")
PHASE_B_SCHEDULER = "wpcaregrid-staging-next-scheduler.timer"
PHASE_B_WORKER_DISABLED_MARKER = Path(
    "/var/lib/wpcaregrid-deploy/staging-next/state/workers-disabled"
)
PHASE_B_SCHEDULER_PAUSED_MARKER = Path(
    "/var/lib/wpcaregrid-deploy/staging-next/state/scheduler-paused"
)


def bind_environment_contract(contract) -> None:
    """Bind this process to one validated immutable deployment contract."""
    global PROFILE, DATABASE, PHASE_B_POLICY_PATH, PHASE_B_CREDENTIALS_PATH
    global PHASE_B_BACKUP_PATH, PHASE_B_TARGET_HOST, PHASE_B_TARGET_PORT
    global PHASE_B_RESTORE_HOST, PHASE_B_RESTORE_PORT, PHASE_B_WORKERS
    global PHASE_B_SCHEDULER, PHASE_B_WORKER_DISABLED_MARKER, PHASE_B_SCHEDULER_PAUSED_MARKER
    name = getattr(contract, "name", None)
    if name not in {"staging-next", "production"} or getattr(contract, "enabled", None) is not True:
        raise TransactionRefused("environment_contract_invalid")
    database = getattr(contract, "database", None)
    if (not isinstance(database, str) or re.fullmatch(r"[a-z][a-z0-9_]{0,62}", database) is None
            or (name == "staging-next" and database != "wpcg_staging_next")
            or (name == "production" and not database.startswith("wpcg_prod_"))):
        raise TransactionRefused("environment_database_identity_invalid")
    state_root = getattr(contract, "state_root", None)
    backup_root = getattr(contract, "backup_root", None)
    workers = getattr(contract, "worker_programs", None)
    scheduler = getattr(contract, "scheduler_unit", None)
    target_host = getattr(contract, "database_host", None)
    target_port = getattr(contract, "database_port", None)
    isolated_database = getattr(contract, "isolated_database", None)
    target_uuid = getattr(contract, "database_server_uuid_sha256", None)
    restore_uuid = getattr(contract, "isolated_database_uuid_sha256", None)
    restore_host = getattr(contract, "isolated_database_host", None)
    restore_port = getattr(contract, "isolated_database_port", None)
    worker_marker = getattr(contract, "worker_fence_marker", None)
    scheduler_marker = getattr(contract, "scheduler_fence_marker", None)
    if (not all(isinstance(item, str) and item.startswith(f"/var/lib/wpcaregrid-deploy/{name}/")
                for item in (state_root, backup_root, worker_marker, scheduler_marker))
            or not isinstance(workers, tuple) or len(workers) != 2
            or any(not isinstance(item, str) or not item.startswith(f"wpcaregrid-{name}-") for item in workers)
            or not isinstance(scheduler, str) or not scheduler.startswith(f"wpcaregrid-{name}-")
            or target_host != "127.0.0.1" or restore_host != "127.0.0.1"
            or type(target_port) is not int or not 1 <= target_port <= 65535
            or type(restore_port) is not int or not 1 <= restore_port <= 65535
            or target_port == restore_port):
        raise TransactionRefused("environment_transaction_scope_invalid")
    if name == "production" and (not isinstance(isolated_database, str)
            or not isolated_database.startswith("wpcg_prod_restore_")
            or not isinstance(target_uuid, str) or re.fullmatch(r"[0-9a-f]{64}", target_uuid) is None
            or not isinstance(restore_uuid, str) or re.fullmatch(r"[0-9a-f]{64}", restore_uuid) is None
            or target_uuid == restore_uuid):
        raise TransactionRefused("environment_database_identity_invalid")
    if name == "staging-next":
        phase_policy = Path("/etc/wpcaregrid-deploy/profiles/staging-next-phase-b-2.0.0.json")
        credentials = Path("/etc/wpcaregrid-deploy/credentials/staging-next-database-2.0.0.json")
    else:
        phase_policy = Path("/etc/wpcaregrid-deploy/profiles/production-phase-b-2.0.0.json")
        credentials = Path("/etc/wpcaregrid-deploy/credentials/production-database-2.0.0.json")
    PROFILE, DATABASE = name, database
    PHASE_B_POLICY_PATH, PHASE_B_CREDENTIALS_PATH = phase_policy, credentials
    PHASE_B_BACKUP_PATH = Path(backup_root)
    PHASE_B_TARGET_HOST, PHASE_B_TARGET_PORT = target_host, target_port
    PHASE_B_RESTORE_HOST, PHASE_B_RESTORE_PORT = restore_host, restore_port
    PHASE_B_WORKERS, PHASE_B_SCHEDULER = workers, scheduler
    PHASE_B_WORKER_DISABLED_MARKER = Path(worker_marker)
    PHASE_B_SCHEDULER_PAUSED_MARKER = Path(scheduler_marker)
MIGRATION_RE = re.compile(r"[0-9]{4}_[0-9]{2}_[0-9]{2}_[0-9]{6}_[a-z0-9_]+\Z")
PHASE2B_MIGRATIONS = (
    ("2026_11_02_000002_create_transition_v2_requests_table",
     "f616d65af26cce1677582b48d3165b8e5811169f1a8735d221b8e5d82ae494da"),
    ("2026_11_02_000003_create_transition_history_events_table",
     "fec0ae70fcd373bce7f21ec5dc274c9f53d9961d5c0833b92ab437912741e5c1"),
)
STATES = (
    "PREPARED",
    "BACKUP_VERIFIED",
    "RESTORE_REHEARSAL_VERIFIED",
    "MIGRATION_REHEARSAL_VERIFIED",
    "FENCES_CLOSED",
    "DBA_HANDOFF_REQUIRED",
    "MIGRATING",
    "MIGRATIONS_VERIFIED",
    "RELEASE_ACTIVATED",
    "ACCEPTANCE_VERIFIED",
    "COMPLETE",
    "RECOVERY_REQUIRED",
)
EVIDENCE_KEYS = {
    "BACKUP_VERIFIED": "backup_sha256",
    "RESTORE_REHEARSAL_VERIFIED": "restore_receipt_sha256",
    "MIGRATION_REHEARSAL_VERIFIED": "migration_rehearsal_receipt_sha256",
    "FENCES_CLOSED": "fence_receipt_sha256",
    "MIGRATIONS_VERIFIED": "migration_receipt_sha256",
    "RELEASE_ACTIVATED": "activation_receipt_sha256",
    "ACCEPTANCE_VERIFIED": "acceptance_receipt_sha256",
    "COMPLETE": "release_receipt_sha256",
}
RESTORE_CHECKPOINT_KEYS = {
    "backup_sha256", "target_schema_sha256", "target_ledger_sha256",
    "target_data_sha256", "restored_schema_sha256", "restored_ledger_sha256",
    "restored_data_sha256", "restore_mysql_uuid_sha256",
    "restore_receipt_sha256",
}
JOURNAL_KEYS = {
    "schema", "profile", "database", "transaction_id", "application_sha",
    "previous_sha", "artifact_sha256", "backup_sha256", "backup_filename", "mysql_uuid_sha256",
    "migrations", "state", "evidence", "migration_cursor", "migration_before",
    "migration_started_at", "updated_at",
}


class TransactionRefused(Exception):
    """Fixed-code refusal suitable for structured operator output."""


@dataclass(frozen=True)
class DatabaseExecutionPolicy:
    """Fully pinned root-owned runtime prerequisites for DB-changing releases."""

    target_uuid_sha256: str
    isolated_uuid_sha256: str
    backup_directory: Path
    credentials_file: Path
    credentials_sha256: str
    target_host: str
    target_port: int
    restore_host: str
    restore_port: int
    maintenance_file: Path
    worker_programs: tuple[str, ...]
    scheduler_unit: str
    worker_disabled_marker: Path
    scheduler_paused_marker: Path
    restore_socket: str | None = None
    credentials: Mapping[str, object] = field(default_factory=dict, repr=False)


def _read_root_file(path: Path, *, mode: int, max_bytes: int) -> bytes:
    try:
        before = os.lstat(path)
        _require(stat.S_ISREG(before.st_mode) and not stat.S_ISLNK(before.st_mode)
                 and before.st_uid == 0 and stat.S_IMODE(before.st_mode) == mode
                 and before.st_size <= max_bytes, "phase_b_file_metadata_invalid")
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0))
        try:
            after = os.fstat(fd)
            _require(stat.S_ISREG(after.st_mode) and after.st_uid == 0
                     and stat.S_IMODE(after.st_mode) == mode and after.st_ino == before.st_ino
                     and after.st_dev == before.st_dev and after.st_size == before.st_size,
                     "phase_b_file_changed")
            with os.fdopen(fd, "rb", closefd=False) as stream:
                raw = stream.read(max_bytes + 1)
        finally:
            os.close(fd)
        _require(len(raw) == before.st_size, "phase_b_file_read_incomplete")
        return raw
    except TransactionRefused:
        raise
    except OSError:
        raise TransactionRefused("phase_b_file_unavailable") from None


_PHASE_B_POLICY_KEYS = frozenset({
    "schema", "profile", "enabled", "target_database", "target_uuid_sha256",
    "isolated_uuid_sha256", "backup_directory", "credentials_file", "credentials_sha256",
    "target_host", "target_port", "restore_host", "restore_port",
    "maintenance_file", "worker_programs", "scheduler_unit",
    "worker_disabled_marker", "scheduler_paused_marker",
})


def _phase_b_policy_keys_accepted(policy: object) -> bool:
    """Exactly one of the two reviewed key sets, and nothing else.

    ``restore_socket`` is the optional production Phase 2B addition. Comparing
    frozensets keeps the outer container hashable; 2.1.23 built a ``set`` and
    embedded it in another set, which raised ``TypeError`` before any read.
    """
    return isinstance(policy, dict) and frozenset(policy) in (
        _PHASE_B_POLICY_KEYS,
        _PHASE_B_POLICY_KEYS | {"restore_socket"},
    )


def load_execution_policy(policy_path: Path, pinned_sha256: str | None, *,
                          expected_target_uuid_sha256: str,
                          maintenance_file: Path,
                          test_only_paths: Mapping[str, Path] | None = None) -> DatabaseExecutionPolicy:
    """Read a digest-pinned DBA policy; absent, unknown, or altered policy is HOLD."""
    paths = test_only_paths or {}
    expected_policy = paths.get("policy", PHASE_B_POLICY_PATH)
    expected_credentials = paths.get("credentials", PHASE_B_CREDENTIALS_PATH)
    expected_backup = paths.get("backup", PHASE_B_BACKUP_PATH)
    expected_target_host = paths.get("target_host", PHASE_B_TARGET_HOST)
    expected_target_port = paths.get("target_port", PHASE_B_TARGET_PORT)
    expected_restore_host = paths.get("restore_host", PHASE_B_RESTORE_HOST)
    expected_restore_port = paths.get("restore_port", PHASE_B_RESTORE_PORT)
    expected_worker_marker = paths.get("worker_disabled_marker", PHASE_B_WORKER_DISABLED_MARKER)
    expected_scheduler_marker = paths.get("scheduler_paused_marker", PHASE_B_SCHEDULER_PAUSED_MARKER)
    _require(policy_path == expected_policy and _hash(pinned_sha256), "phase_b_policy_unpinned")
    _require(_hash(expected_target_uuid_sha256), "phase_b_target_identity_unavailable")
    policy_raw = _read_root_file(policy_path, mode=0o644, max_bytes=32_768)
    _require(hashlib.sha256(policy_raw).hexdigest() == pinned_sha256, "phase_b_policy_hash_mismatch")
    try:
        policy = json.loads(policy_raw.decode("utf-8"), object_pairs_hook=_unique_json)
    except (UnicodeError, ValueError, json.JSONDecodeError):
        raise TransactionRefused("phase_b_policy_invalid") from None
    _require(_phase_b_policy_keys_accepted(policy)
             and type(policy.get("schema")) is int and policy["schema"] == 1
             and policy.get("profile") == PROFILE and policy.get("enabled") is True
             and policy.get("target_database") == DATABASE
             and policy.get("target_uuid_sha256") == expected_target_uuid_sha256
             and _hash(policy.get("isolated_uuid_sha256"))
             and policy["isolated_uuid_sha256"] != expected_target_uuid_sha256
             and policy.get("backup_directory") == str(expected_backup)
             and policy.get("credentials_file") == str(expected_credentials)
             and _hash(policy.get("credentials_sha256"))
             and policy.get("target_host") == expected_target_host
             and type(policy.get("target_port")) is int and policy["target_port"] == expected_target_port
             and policy.get("restore_host") == expected_restore_host
             and type(policy.get("restore_port")) is int and policy["restore_port"] == expected_restore_port
             and policy.get("maintenance_file") == str(maintenance_file)
             and policy.get("worker_programs") == list(PHASE_B_WORKERS)
             and policy.get("scheduler_unit") == PHASE_B_SCHEDULER
             and policy.get("worker_disabled_marker") == str(expected_worker_marker)
             and policy.get("scheduler_paused_marker") == str(expected_scheduler_marker)
             and ("restore_socket" not in policy
                  or (policy.get("restore_socket") == PHASE2B_RESTORE_SOCKET
                      and policy.get("profile") == "production")),
             "phase_b_policy_contract_invalid")
    backup_directory = Path(policy["backup_directory"])
    credentials_file = Path(policy["credentials_file"])
    try:
        backup_info = os.lstat(backup_directory)
        _require(stat.S_ISDIR(backup_info.st_mode) and not stat.S_ISLNK(backup_info.st_mode)
                 and backup_info.st_uid == 0 and stat.S_IMODE(backup_info.st_mode) == 0o700,
                 "phase_b_backup_directory_invalid")
    except OSError:
        raise TransactionRefused("phase_b_resource_unavailable") from None
    credential_raw = _read_root_file(credentials_file, mode=0o600, max_bytes=16_384)
    _require(hashlib.sha256(credential_raw).hexdigest() == policy["credentials_sha256"],
             "phase_b_credentials_identity_mismatch")
    try:
        credentials = json.loads(credential_raw.decode("utf-8"), object_pairs_hook=_unique_json)
    except (UnicodeError, ValueError, json.JSONDecodeError):
        raise TransactionRefused("phase_b_credentials_invalid") from None
    _require(isinstance(credentials, dict)
             and set(credentials) in ({"schema", "target", "isolated"},
                                      {"schema", "target", "isolated", "rehearsal_admin"},
                                      {"schema", "target", "isolated", "bootstrap_verifier"},
                                      {"schema", "target", "isolated", "rehearsal_admin", "bootstrap_verifier"})
             and type(credentials.get("schema")) is int and credentials["schema"] == 1,
             "phase_b_credentials_invalid")
    for name, endpoint in credentials.items():
        if name == "schema":
            continue
        _require(isinstance(endpoint, dict) and set(endpoint) == {"username", "password"}
                 and all(isinstance(endpoint.get(field), str) and endpoint[field]
                         and "\x00" not in endpoint[field] and "\n" not in endpoint[field]
                         and "\r" not in endpoint[field] for field in ("username", "password")),
                 "phase_b_credentials_invalid")
    # The isolated administrator that imports trigger-bearing dumps must be its
    # own identity: never the production target account and never the ordinary
    # isolated credential. A shared name would let one role act as another.
    role_usernames = {name: endpoint["username"]
                      for name, endpoint in credentials.items() if name != "schema"}
    _require(len(set(role_usernames.values())) == len(role_usernames),
             "phase_b_credentials_identity_reused")
    return DatabaseExecutionPolicy(
        target_uuid_sha256=policy["target_uuid_sha256"], isolated_uuid_sha256=policy["isolated_uuid_sha256"],
        backup_directory=backup_directory, credentials_file=credentials_file,
        credentials_sha256=policy["credentials_sha256"],
        target_host=policy["target_host"], target_port=policy["target_port"],
        restore_host=policy["restore_host"], restore_port=policy["restore_port"],
        maintenance_file=maintenance_file, worker_programs=tuple(policy["worker_programs"]),
        scheduler_unit=policy["scheduler_unit"],
        worker_disabled_marker=Path(policy["worker_disabled_marker"]),
        scheduler_paused_marker=Path(policy["scheduler_paused_marker"]),
        restore_socket=policy.get("restore_socket"), credentials=credentials,
    )


def _fixed_status(argv: list[str], *, expected_code: int, expected_output: str,
                  maximum: int = 4096, runner=subprocess.run) -> bool:
    try:
        result = runner(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL, timeout=5, check=False,
                        env={"PATH": "/usr/bin:/bin", "LANG": "C"})
    except (OSError, subprocess.TimeoutExpired):
        return False
    return (result.returncode == expected_code and len(result.stdout) <= maximum
            and result.stdout.decode("ascii", "replace").strip() == expected_output)


def _supervisor_worker_stopped(program: str, *, runner=subprocess.run) -> bool:
    if program not in PHASE_B_WORKERS:
        return False
    try:
        result = runner(["/usr/bin/supervisorctl", "status", program], stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5,
                        check=False, env={"PATH": "/usr/bin:/bin", "LANG": "C"})
    except (OSError, subprocess.TimeoutExpired):
        return False
    if result.returncode not in (0, 3) or len(result.stdout) > 4096:
        return False
    fields = result.stdout.decode("ascii", "replace").strip().split()
    return len(fields) >= 2 and fields[0] == program and fields[1] == "STOPPED"


def verify_background_fences(policy: DatabaseExecutionPolicy, *,
                              runner=subprocess.run) -> str:
    """Require durable worker/scheduler fences and independently inactive services."""
    for path, expected in (
        (policy.worker_disabled_marker, f"schema=1;profile={PROFILE};workers=disabled\n".encode("ascii")),
        (policy.scheduler_paused_marker, f"schema=1;profile={PROFILE};scheduler=paused\n".encode("ascii")),
    ):
        _require(_read_root_file(path, mode=0o600, max_bytes=256) == expected,
                 "phase_b_background_fence_marker_invalid")
    _require(all(_supervisor_worker_stopped(item, runner=runner) for item in policy.worker_programs),
             "phase_b_worker_not_stopped")
    _require(_fixed_status(["/bin/systemctl", "show", "--property=ActiveState", "--value",
                            policy.scheduler_unit], expected_code=0, expected_output="inactive",
                           runner=runner),
             "phase_b_scheduler_not_inactive")
    try:
        result = runner(["/usr/bin/systemctl", "show", "--property=UnitFileState", "--value",
                         policy.scheduler_unit], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL, timeout=5, check=False,
                        env={"PATH": "/usr/bin:/bin", "LANG": "C"})
    except (OSError, subprocess.TimeoutExpired):
        raise TransactionRefused("phase_b_scheduler_state_unavailable") from None
    _require(result.returncode == 0 and len(result.stdout) <= 4096
             and result.stdout.decode("ascii", "replace").strip() in {"disabled", "masked"},
             "phase_b_scheduler_not_persistently_paused")
    try:
        census = runner(["/usr/bin/ps", "-eo", "args="], stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5,
                        check=False, env={"PATH": "/usr/bin:/bin", "LANG": "C"})
    except (OSError, subprocess.TimeoutExpired):
        raise TransactionRefused("phase_b_consumer_census_unavailable") from None
    _require(census.returncode == 0 and len(census.stdout) <= 1_000_000,
             "phase_b_consumer_census_unavailable")
    consumers = re.compile(
        rb"(?:^|\s)artisan"
        rb"(?:(?:\s+--env(?:=[^\s]+|\s+[^\s]+)?|\s+--[a-z][a-z0-9-]*(?:=[^\s]+)?|\s+-[a-zA-Z]+))*"
        rb"\s+(?:queue:(?:work|listen)|schedule:(?:run|work)|horizon(?::work)?)(?:\s|$)"
    )
    _require(consumers.search(census.stdout) is None, "phase_b_background_consumer_active")
    digest = hashlib.sha256(
        b"workers=stopped;scheduler=inactive-disabled;consumer_census=empty;markers=verified"
    ).hexdigest()
    return digest


def _mysql_defaults(credentials: Mapping[str, object], host: str, port: int) -> tuple[int, str]:
    _require(set(credentials) == {"username", "password"}, "phase_b_credentials_invalid")
    username, password = credentials.get("username"), credentials.get("password")
    _require(isinstance(username, str) and username and isinstance(password, str) and password
             and all(character not in username + password for character in "\x00\r\n"),
             "phase_b_credentials_invalid")
    _require(isinstance(host, str) and host and "\x00" not in host and isinstance(port, int)
             and 1 <= port <= 65535, "phase_b_endpoint_invalid")
    if not hasattr(os, "memfd_create"):
        raise TransactionRefused("phase_b_secret_memfd_unavailable")
    def quote(value: str) -> str:
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    endpoint = ("user=" + quote(username) + "\npassword=" + quote(password)
                + "\nhost=" + quote(host) + f"\nport={port}\nprotocol=tcp\n")
    # mysqldump reads both [client] and [mysqldump]; explicitly duplicate
    # credentials in its own group for client builds that don't apply the
    # shared group consistently. The option file remains an inherited memfd.
    raw = ("[client]\n" + endpoint + "[mysqldump]\n" + endpoint).encode("utf-8")
    fd = os.memfd_create("wpcg-phase-b-mysql-options", flags=0)
    try:
        # MySQL ignores option files with permissions accessible to other
        # users. memfd defaults are not guaranteed to be private, so enforce
        # the same mode as a protected credential file before writing secrets.
        os.fchmod(fd, 0o600)
        os.write(fd, raw)
        os.lseek(fd, 0, os.SEEK_SET)
    except OSError:
        os.close(fd)
        raise TransactionRefused("phase_b_secret_memfd_unavailable") from None
    return fd, f"/proc/self/fd/{fd}"


def _mysql_query(policy: DatabaseExecutionPolicy, *, isolated: bool, sql: str,
                 database: str | None = None, timeout: float = 15.0, maximum: int = 1_000_000) -> bytes:
    _require(isinstance(sql, str) and 1 <= len(sql) <= 64_000 and "\x00" not in sql,
             "phase_b_query_invalid")
    isolated_credentials = policy.credentials["isolated"]
    if isolated:
        return _mysql_socket_query(
            isolated_credentials, policy.restore_socket, sql, database=database,
            timeout=timeout, maximum=maximum)
    endpoint_credentials = policy.credentials["target"]
    host = policy.restore_host if isolated else policy.target_host
    port = policy.restore_port if isolated else policy.target_port
    fd, defaults_path = _mysql_defaults(endpoint_credentials, host, port)
    argv = ["/usr/bin/mysql", f"--defaults-file={defaults_path}", "--batch", "--skip-column-names",
            "--raw", "--default-character-set=utf8mb4"]
    if database is not None:
        _require(re.fullmatch(r"[a-z][a-z0-9_]{0,63}", database) is not None,
                 "phase_b_database_name_invalid")
        argv.extend(["--database", database])
    try:
        result = subprocess.run(argv, input=sql.encode("utf-8"), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=timeout, check=False,
                                pass_fds=(fd,), close_fds=True)
    except subprocess.TimeoutExpired:
        raise TransactionRefused("phase_b_mysql_timeout") from None
    except OSError:
        raise TransactionRefused("phase_b_mysql_unavailable") from None
    finally:
        os.close(fd)
    if result.returncode != 0:
        raise TransactionRefused(_mysql_query_failure_code(result.stderr + b"\n" + result.stdout[:16_384]))
    _require(len(result.stdout) <= maximum and len(result.stderr) <= 16_384,
             "phase_b_mysql_query_output_invalid")
    return result.stdout


def _mysql_socket_defaults_scoped(credentials: Mapping[str, object], socket_path: str, *,
                                  expected_socket: str, memfd_name: str) -> tuple[int, str]:
    """A private memfd defaults file bound to one exact, caller-named socket scope."""
    _require(set(credentials) == {"username", "password"}, "phase_b_credentials_invalid")
    username, password = credentials.get("username"), credentials.get("password")
    _require(isinstance(username, str) and username and isinstance(password, str) and password
             and all(character not in username + password for character in "\x00\r\n"),
             "phase_b_credentials_invalid")
    _require(socket_path == expected_socket, "phase_b_socket_scope_invalid")
    if not hasattr(os, "memfd_create"):
        raise TransactionRefused("phase_b_secret_memfd_unavailable")
    def quote(value: str) -> str:
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    endpoint = ("user=" + quote(username) + "\npassword=" + quote(password)
                + "\nsocket=" + quote(socket_path) + "\nprotocol=socket\n")
    raw = ("[client]\n" + endpoint + "[mysql]\n" + endpoint
           + "[mysqldump]\n" + endpoint).encode("utf-8")
    fd = os.memfd_create(memfd_name, flags=0)
    try:
        os.fchmod(fd, 0o600)
        os.write(fd, raw)
        os.lseek(fd, 0, os.SEEK_SET)
    except OSError:
        os.close(fd)
        raise TransactionRefused("phase_b_secret_memfd_unavailable") from None
    return fd, f"/proc/self/fd/{fd}"


def _mysql_socket_defaults(credentials: Mapping[str, object], socket_path: str) -> tuple[int, str]:
    """The isolated-restore scope: this helper accepts only the restore socket."""
    _require(socket_path == PHASE2B_RESTORE_SOCKET, "phase2b_restore_socket_invalid")
    return _mysql_socket_defaults_scoped(
        credentials, socket_path, expected_socket=PHASE2B_RESTORE_SOCKET,
        memfd_name="wpcg-phase2b-socket-options")


def _mysql_production_socket_defaults(credentials: Mapping[str, object],
                                      socket_path: str) -> tuple[int, str]:
    """The production bootstrap-observation scope: only the production socket."""
    _require(socket_path == PRODUCTION_DATABASE_SOCKET,
             "bootstrap_production_socket_invalid")
    return _mysql_socket_defaults_scoped(
        credentials, socket_path, expected_socket=PRODUCTION_DATABASE_SOCKET,
        memfd_name="wpcg-bootstrap-production-socket-options")


def _mysql_socket_query_scoped(credentials: Mapping[str, object], socket_path: str, sql: str, *,
                               defaults, database: str | None = None,
                               timeout: float = 15.0, maximum: int = 1_000_000) -> bytes:
    _require(isinstance(sql, str) and 1 <= len(sql) <= 64_000 and "\x00" not in sql,
             "phase_b_query_invalid")
    fd, defaults_path = defaults(credentials, socket_path)
    argv = ["/usr/bin/mysql", f"--defaults-file={defaults_path}", "--batch", "--skip-column-names",
            "--raw", "--default-character-set=utf8mb4"]
    if database is not None:
        _require(re.fullmatch(r"[a-z][a-z0-9_]{0,63}", database) is not None,
                 "phase_b_database_name_invalid")
        argv.extend(["--database", database])
    try:
        result = subprocess.run(argv, input=sql.encode("utf-8"), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=timeout, check=False,
                                pass_fds=(fd,), close_fds=True)
    except subprocess.TimeoutExpired:
        raise TransactionRefused("phase_b_mysql_timeout") from None
    except OSError:
        raise TransactionRefused("phase_b_mysql_unavailable") from None
    finally:
        os.close(fd)
    if result.returncode != 0:
        raise TransactionRefused(_mysql_query_failure_code(result.stderr + b"\n" + result.stdout[:16_384]))
    _require(len(result.stdout) <= maximum and len(result.stderr) <= 16_384,
             "phase_b_mysql_query_output_invalid")
    return result.stdout


def _mysql_socket_query(credentials: Mapping[str, object], socket_path: str, sql: str, *,
                        database: str | None = None,
                        timeout: float = 15.0, maximum: int = 1_000_000) -> bytes:
    """Run one root-side query over the exact isolated restore socket only (no TCP fallback)."""
    return _mysql_socket_query_scoped(
        credentials, socket_path, sql, defaults=_mysql_socket_defaults, database=database,
        timeout=timeout, maximum=maximum)


def _mysql_production_socket_query(credentials: Mapping[str, object], socket_path: str,
                                   sql: str, *, database: str | None = None,
                                   timeout: float = 15.0, maximum: int = 1_000_000) -> bytes:
    """Run one root-side query over the exact production socket only (no TCP fallback)."""
    return _mysql_socket_query_scoped(
        credentials, socket_path, sql, defaults=_mysql_production_socket_defaults,
        database=database, timeout=timeout, maximum=maximum)


def _mysql_query_failure_code(stderr_sample: bytes) -> str:
    """Reduce transient mysql-client stderr to numeric server codes only."""
    diagnostic = stderr_sample[:16_384].lower()
    match = re.search(rb"\berror\s+([0-9]{1,5})\s+\(([a-z0-9]{3,8})\)", diagnostic)
    if match is None:
        match = re.search(rb"\berror\s*:\s*([0-9]{1,5})\b", diagnostic)
    if match is not None:
        number = match.group(1).decode("ascii")
        state = match.group(2).decode("ascii") if match.lastindex and match.lastindex > 1 else "UNKNOWN"
        return f"phase_b_mysql_errno_{number}_sqlstate_{state}"
    if b"access denied" in diagnostic:
        return "phase_b_mysql_authorization_failed"
    return "phase_b_mysql_query_failed"


def _database_data_fingerprint(policy: DatabaseExecutionPolicy, *, database: str,
                               isolated: bool, table_names: list[str],
                               maximum_bytes: int = 20 * 1024 * 1024 * 1024,
                               timeout: float = 300.0) -> tuple[str, int]:
    """Hash a canonical, ordered SQL data stream in memory without retaining rows."""
    _require(re.fullmatch(re.escape(DATABASE) + r"(?:_(?:restore|rehearsal)_[0-9a-f]{32})?", database)
             is not None and 0 <= len(table_names) <= 256
             and all(re.fullmatch(r"[A-Za-z0-9_$]{1,64}", name) for name in table_names),
             "phase_b_data_fingerprint_input_invalid")
    if not table_names:
        return hashlib.sha256(b"").hexdigest(), 0
    credentials = policy.credentials["isolated" if isolated else "target"]
    host = policy.restore_host if isolated else policy.target_host
    port = policy.restore_port if isolated else policy.target_port
    if isolated:
        option_fd, defaults_path = _mysql_socket_defaults(credentials, policy.restore_socket)
        connection_args = ["--protocol=socket", f"--socket={policy.restore_socket}"]
    else:
        option_fd, defaults_path = _mysql_defaults(credentials, host, port)
        connection_args = ["--protocol=tcp", f"--host={host}", f"--port={port}"]
    argv = [
        "/usr/bin/mysqldump", f"--defaults-file={defaults_path}", *connection_args,
        f"--user={credentials['username']}",
        "--single-transaction", "--skip-lock-tables", "--quick", "--no-tablespaces",
        "--set-gtid-purged=OFF",
        "--hex-blob", "--skip-comments", "--default-character-set=utf8mb4", "--tz-utc",
        "--no-create-info", "--skip-triggers", "--skip-add-locks", "--skip-disable-keys",
        "--skip-set-charset", "--skip-extended-insert", "--complete-insert", "--order-by-primary",
        database, *table_names,
    ]
    process = None
    stderr_sample = bytearray()
    stderr_truncated = False
    digest = hashlib.sha256()
    total = 0
    try:
        process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, close_fds=True, pass_fds=(option_fd,))
        os.close(option_fd)
        option_fd = -1
        deadline = time.monotonic() + timeout
        streams = {process.stdout.fileno(): "stdout", process.stderr.fileno(): "stderr"}
        while streams:
            remaining = deadline - time.monotonic()
            _require(remaining > 0, "phase_b_data_fingerprint_timeout")
            ready, _, _ = select.select(list(streams), [], [], min(0.5, remaining))
            if not ready:
                continue
            for source_fd in ready:
                kind = streams[source_fd]
                block = os.read(source_fd, 1024 * 1024 if kind == "stdout" else 4096)
                if not block:
                    del streams[source_fd]
                    continue
                if kind == "stdout":
                    total += len(block)
                    _require(total <= maximum_bytes, "phase_b_data_fingerprint_size_limit")
                    digest.update(block)
                elif len(stderr_sample) < 16_384:
                    remaining_sample = 16_384 - len(stderr_sample)
                    stderr_sample.extend(block[:remaining_sample])
                    stderr_truncated = stderr_truncated or len(block) > remaining_sample
                else:
                    stderr_truncated = True
        return_code = process.wait(timeout=max(0.1, deadline - time.monotonic()))
        _require(return_code == 0 and not stderr_truncated,
                 _mysql_query_failure_code(bytes(stderr_sample)) if return_code != 0
                 else "phase_b_data_fingerprint_diagnostic_overflow")
        return digest.hexdigest(), total
    except TransactionRefused:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
        raise
    except subprocess.TimeoutExpired:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
        raise TransactionRefused("phase_b_data_fingerprint_timeout") from None
    except OSError:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
        raise TransactionRefused("phase_b_data_fingerprint_unavailable") from None
    finally:
        if option_fd >= 0:
            os.close(option_fd)


def database_fingerprint(policy: DatabaseExecutionPolicy, *, database: str,
                          isolated: bool, bootstrap: bool = False) -> dict[str, object]:
    """Return a content-free MySQL identity and canonical schema/ledger digests."""
    _require(re.fullmatch(re.escape(DATABASE) + r"(?:_(?:restore|rehearsal)_[0-9a-f]{32})?", database)
             is not None, "phase_b_database_name_invalid")
    identity = _mysql_query(
        policy, isolated=isolated,
        sql="SELECT VERSION(),@@server_uuid,DATABASE()", database=database, maximum=4096,
    ).decode("utf-8", "strict").rstrip("\n").split("\t")
    _require(len(identity) == 3 and identity[2] == database
             and re.fullmatch(r"8\.4\.[0-9]+(?:[-+][A-Za-z0-9._-]+)?", identity[0]) is not None,
             "phase_b_database_identity_mismatch")
    uuid_digest = hashlib.sha256(identity[1].encode("ascii", "strict")).hexdigest()
    expected_uuid = policy.isolated_uuid_sha256 if isolated else policy.target_uuid_sha256
    _require(uuid_digest == expected_uuid, "phase_b_database_instance_mismatch")

    # Each fixed metadata query is sorted and contains schema definitions only;
    # application rows and credentials never enter the evidence digest.
    schema_queries = (
        "SELECT TABLE_NAME,ENGINE,TABLE_COLLATION FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_NAME",
        "SELECT TABLE_NAME,ORDINAL_POSITION,COLUMN_NAME,COLUMN_TYPE,IS_NULLABLE,"
        "COALESCE(COLUMN_DEFAULT,''),EXTRA,GENERATION_EXPRESSION FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_NAME,ORDINAL_POSITION",
        "SELECT TABLE_NAME,INDEX_NAME,NON_UNIQUE,SEQ_IN_INDEX,COLUMN_NAME,"
        "COALESCE(SUB_PART,0),INDEX_TYPE FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_NAME,INDEX_NAME,SEQ_IN_INDEX",
        "SELECT TABLE_NAME,CONSTRAINT_NAME,COLUMN_NAME,ORDINAL_POSITION,"
        "CASE WHEN REFERENCED_TABLE_SCHEMA=DATABASE() THEN '<self>' "
        "ELSE COALESCE(REFERENCED_TABLE_SCHEMA,'') END,COALESCE(REFERENCED_TABLE_NAME,''),"
        "COALESCE(REFERENCED_COLUMN_NAME,'') FROM information_schema.KEY_COLUMN_USAGE "
        "WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_NAME,CONSTRAINT_NAME,ORDINAL_POSITION",
        "SELECT TRIGGER_NAME,EVENT_MANIPULATION,EVENT_OBJECT_TABLE,ACTION_TIMING,ACTION_STATEMENT "
        "FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=DATABASE() ORDER BY TRIGGER_NAME",
    )
    schema_hash = hashlib.sha256()
    schema_components: dict[str, str] = {}
    for component, query in zip(("tables", "columns", "indexes", "foreign_keys", "triggers"),
                               schema_queries, strict=True):
        component_hash = hashlib.sha256()
        component_hash.update(query.encode("ascii"))
        component_hash.update(b"\0")
        query_result = _mysql_query(policy, isolated=isolated, sql=query, database=database,
                                    timeout=30.0, maximum=8_000_000)
        component_hash.update(query_result)
        schema_components[component] = component_hash.hexdigest()
        schema_hash.update(query.encode("ascii"))
        schema_hash.update(b"\0")
        schema_hash.update(query_result)
        schema_hash.update(b"\0")
    # Bootstrap observes ledger ABSENCE explicitly. Never query a missing table
    # or pretend that absence is an empty, already-created migrations ledger.
    absent_ledger = False
    if bootstrap:
        count = _mysql_query(policy, isolated=isolated, database=database,
            sql="SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='migrations'",
            maximum=16)
        _require(count in {b"0\n", b"1\n"}, "bootstrap_ledger_visibility_invalid")
        absent_ledger = count == b"0\n"
        if absent_ledger:
            objects = _mysql_query(policy, isolated=isolated, database=database,
                sql="SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE()", maximum=16)
            _require(objects == b"0\n", "bootstrap_nonempty_schema_without_ledger")
    ledger_raw = (b"" if absent_ledger else _mysql_query(policy, isolated=isolated,
        sql="SELECT migration FROM migrations ORDER BY migration",
        database=database, timeout=30.0, maximum=1_000_000))
    try:
        migrations = tuple(line for line in ledger_raw.decode("ascii", "strict").splitlines() if line)
    except UnicodeError:
        raise TransactionRefused("phase_b_migration_ledger_invalid") from None
    _require(len(migrations) == len(set(migrations))
             and all(MIGRATION_RE.fullmatch(item) for item in migrations),
             "phase_b_migration_ledger_invalid")
    table_rows = _mysql_query(
        policy, isolated=isolated,
        sql="SELECT t.TABLE_NAME,COALESCE(t.ENGINE,''),CASE WHEN EXISTS ("
            "SELECT 1 FROM information_schema.STATISTICS s WHERE s.TABLE_SCHEMA=t.TABLE_SCHEMA "
            "AND s.TABLE_NAME=t.TABLE_NAME AND s.INDEX_NAME='PRIMARY') THEN 1 ELSE 0 END "
            "FROM information_schema.TABLES t WHERE t.TABLE_SCHEMA=DATABASE() "
            "AND t.TABLE_TYPE='BASE TABLE' ORDER BY t.TABLE_NAME",
        database=database, timeout=30.0, maximum=1_000_000,
    ).decode("ascii", "strict").splitlines()
    _require((0 if bootstrap and absent_ledger else 1) <= len(table_rows) <= 256, "phase_b_table_set_unbounded")
    table_names = []
    for row in table_rows:
        fields = row.split("\t")
        _require(len(fields) == 3 and re.fullmatch(r"[A-Za-z0-9_$]{1,64}", fields[0]) is not None,
                 "phase_b_table_metadata_invalid")
        _require(fields[1].lower() == "innodb", "phase_b_nontransactional_table_unsupported")
        _require(fields[2] == "1", "phase_b_table_without_primary_key_unsupported")
        table_names.append(fields[0])
    count_selects = []
    for name in table_names:
        # Restrictive identifier validation above makes this fixed quoting safe.
        count_selects.append(
            "SELECT '" + name + "',COUNT(*) FROM `" + name + "`"
        )
    counts_raw = (_mysql_query(
        policy, isolated=isolated, sql=" UNION ALL ".join(count_selects) + " ORDER BY 1",
        database=database, timeout=180.0, maximum=2_000_000,
    ) if count_selects else b"")
    try:
        counts = []
        for row in counts_raw.decode("ascii", "strict").splitlines():
            fields = row.split("\t")
            _require(len(fields) == 2 and fields[0] in table_names
                     and re.fullmatch(r"0|[1-9][0-9]{0,19}", fields[1]) is not None,
                     "phase_b_table_count_invalid")
            counts.append((fields[0], int(fields[1])))
    except UnicodeError:
        raise TransactionRefused("phase_b_table_count_invalid") from None
    _require(len(counts) == len(table_names)
             and len({name for name, _count in counts}) == len(table_names),
             "phase_b_table_count_incomplete")
    dump_sha256, dump_bytes = _database_data_fingerprint(
        policy, database=database, isolated=isolated, table_names=table_names)
    data_sha256 = hashlib.sha256(json.dumps({
        "counts": counts, "dump_sha256": dump_sha256, "dump_bytes": dump_bytes,
    }, separators=(",", ":"), ensure_ascii=True).encode("ascii")).hexdigest()
    return {
        "database": database,
        "mysql_version": identity[0],
        "mysql_uuid_sha256": uuid_digest,
        "schema_sha256": schema_hash.hexdigest(),
        "schema_components": schema_components,
        "ledger_sha256": hashlib.sha256(b"BOOTSTRAP_ABSENT_LEDGER_V1\0" if absent_ledger else ledger_raw).hexdigest(),
        "data_sha256": data_sha256,
        "migrations": migrations,
        **({"ledger_presence": "ABSENT" if absent_ledger else "PRESENT"} if bootstrap else {}),
    }


def database_trigger_inventory(policy: DatabaseExecutionPolicy, *, database: str,
                               isolated: bool = False) -> list[dict[str, str]]:
    """Return the ordered trigger names and definers observed on the selected DB instance."""
    _require(re.fullmatch(re.escape(DATABASE) + r"(?:_(?:restore|rehearsal)_[0-9a-f]{32})?", database)
             is not None, "phase_b_database_name_invalid")
    raw = _mysql_query(
        policy, isolated=isolated,
        sql="SELECT TRIGGER_NAME,DEFINER FROM information_schema.TRIGGERS "
            "WHERE TRIGGER_SCHEMA=DATABASE() ORDER BY TRIGGER_NAME",
        database=database, timeout=30.0, maximum=64_000,
    )
    try:
        result = []
        for row in raw.decode("utf-8", "strict").splitlines():
            fields = row.split("\t")
            _require(len(fields) == 2 and re.fullmatch(r"[A-Za-z0-9_$]{1,64}", fields[0]) is not None
                     and re.fullmatch(r"[^@\s]{1,64}@[^@\s]{1,255}", fields[1]) is not None,
                     "phase_b_trigger_inventory_invalid")
            result.append({"name": fields[0], "definer": fields[1]})
        return result
    except UnicodeError:
        raise TransactionRefused("phase_b_trigger_inventory_invalid") from None


_BACKUP_SQL_IDENTIFIER = rb"(?:`[^`]*`|[A-Za-z0-9_$]+)"
_BACKUP_SQL_CHAIN = re.compile(
    _BACKUP_SQL_IDENTIFIER + rb"[ \t]*\.[ \t]*" + _BACKUP_SQL_IDENTIFIER
    + rb"(?:[ \t]*\.[ \t]*" + _BACKUP_SQL_IDENTIFIER + rb")*"
)
_BACKUP_SQL_TOKEN = re.compile(rb"`[^`]*`|[A-Za-z0-9_$]+|[,();]")
_BACKUP_SQL_SYSTEM_SCHEMAS = frozenset(
    {b"mysql", b"information_schema", b"performance_schema", b"sys"})
_BACKUP_SQL_MANAGED_SCHEMA = re.compile(rb"wpcg_[a-z0-9_]{1,64}")
_BACKUP_SQL_TABLE_INTRODUCERS = frozenset({
    b"from", b"join", b"straight_join", b"into", b"insert", b"update", b"replace", b"table",
    b"tables", b"references", b"truncate", b"to", b"view", b"trigger", b"delete",
    b"procedure", b"function", b"event", b"index",
})
_BACKUP_SQL_TABLE_MODIFIERS = frozenset({
    b"if", b"not", b"exists", b"ignore", b"low_priority", b"high_priority", b"delayed", b"quick",
    b"temporary",
})
_BACKUP_SQL_TABLE_LIST_CLAUSES = frozenset({
    b"from", b"join", b"straight_join", b"into", b"update", b"table", b"tables",
    b"references", b"truncate", b"delete",
})
_BACKUP_SQL_CLAUSE_WORDS = frozenset({
    b"select", b"from", b"where", b"group", b"having", b"order", b"limit", b"offset",
    b"set", b"values", b"value", b"on", b"using", b"union", b"into", b"update", b"delete",
    b"insert", b"replace", b"create", b"alter", b"drop", b"lock", b"unlock", b"truncate",
    b"table", b"tables", b"join", b"straight_join", b"references", b"returning",
    b"begin", b"end", b"declare", b"if", b"then", b"else", b"elseif", b"while", b"do",
    b"case", b"when", b"by",
})
_BACKUP_SQL_CREATE_TABLE = re.compile(
    rb"(?i)\bcreate\s+table\s+(?:if\s+not\s+exists\s+)?(`[^`]*`|[A-Za-z0-9_$]+)")
_BACKUP_SQL_CARRY_BYTES = 4096
_BACKUP_SQL_FORBIDDEN = re.compile(
    rb"(?is)(?:^|;)\s*(?:CREATE\s+DATABASE\b|DROP\s+DATABASE\b|USE\b|"
    rb"SET\s+(?:@@(?:GLOBAL|PERSIST(?:_ONLY)?|LOCAL|SESSION)\b|"
    rb"GLOBAL\b|PERSIST(?:_ONLY)?\b|LOCAL\b|SESSION\b)|"
    rb"SET\s+(?:(?:@@(?:SESSION\.|LOCAL\.)?)|SESSION\s+|LOCAL\s+)?"
    rb"(?:SQL_LOG_BIN|GTID_PURGED)\b)"
)
_BACKUP_SQL_UNSUPPORTED_MODE = re.compile(
    rb"(?is)\bSQL_MODE\b(?:(?!;).){0,4096}\b(?:ANSI_QUOTES|NO_BACKSLASH_ESCAPES|"
    rb"ANSI|DB2|MAXDB|MSSQL|ORACLE|POSTGRESQL)\b"
)
_BACKUP_SQL_MODE_ASSIGNMENT = re.compile(
    rb"(?is)(?<![A-Za-z0-9_$@])SQL_MODE\s*=\s*(?:'([^']*(?:''[^']*)*)'|\"([^\"]*(?:\"\"[^\"]*)*)\"|"
    rb"(@[A-Za-z0-9_$]+)|([^,;]+))"
)
_BACKUP_SQL_MODE_SAVE = re.compile(
    rb"(?is)(@[A-Za-z0-9_$]+)\s*=\s*@@(?:SESSION\.)?SQL_MODE\b"
)
_BACKUP_SQL_MODE_RESTORE = re.compile(
    rb"(?is)(?:^|;)\s*SET\s+(?:@@(?:SESSION\.)?)?SQL_MODE\s*=\s*(@[A-Za-z0-9_$]+)\b"
)
_BACKUP_SQL_MAX_LINE_BYTES = 64 * 1024 * 1024


class _BackupSQLMasker:
    """Strip string literals and comments, keeping executable backticked names.

    ``mysqldump`` wraps executable DDL/DML bodies in ``/*!NNNNN ... */`` version
    comments, so those markers are dropped while their inner text keeps being
    scanned as SQL. Masking state persists across lines: stored trigger and
    routine bodies may contain literal newlines inside string literals.
    """

    __slots__ = ("_quote", "_escaped", "_comment")

    def __init__(self) -> None:
        self._quote = b""
        self._escaped = False
        self._comment = False

    def feed(self, line: bytes) -> bytes:
        out = bytearray()
        index, length = 0, len(line)
        while index < length:
            byte = line[index]
            if self._quote:
                if self._escaped:
                    self._escaped = False
                    index += 1
                    continue
                if byte == 0x5C:  # backslash escape
                    self._escaped = True
                    index += 1
                    continue
                if byte == self._quote[0]:
                    if index + 1 < length and line[index + 1] == byte:
                        index += 2  # doubled quote
                        continue
                    self._quote = b""
                    index += 1
                    continue
                index += 1
                continue
            if self._comment:
                end = line.find(b"*/", index)
                if end < 0:
                    break
                self._comment = False
                index = end + 2
                continue
            if byte in (0x27, 0x22):  # ' or "
                self._quote = bytes((byte,))
                self._escaped = False
                out.append(0x20)
                index += 1
                continue
            if byte == 0x60:  # backticked identifier, dots included, kept verbatim
                cursor = index + 1
                out.append(byte)
                while cursor < length:
                    if line[cursor] == 0x60:
                        if cursor + 1 < length and line[cursor + 1] == 0x60:
                            out.extend(b"``")
                            cursor += 2
                            continue
                        out.append(byte)
                        cursor += 1
                        break
                    out.append(line[cursor])
                    cursor += 1
                index = cursor
                continue
            if (byte == 0x2D and index + 1 < length and line[index + 1] == 0x2D
                    and (index + 2 >= length or line[index + 2] in b" \t\r\n")):
                break  # "-- " comment
            if byte == 0x23:  # "#" comment
                break
            if byte == 0x2F and index + 1 < length and line[index + 1] == 0x2A:  # /*
                if index + 2 < length and line[index + 2] == 0x21:  # /*! version comment
                    cursor = index + 3
                    while cursor < length and 0x30 <= line[cursor] <= 0x39:
                        cursor += 1
                    out.append(0x20)
                    index = cursor
                    continue
                self._comment = True
                out.append(0x20)
                index += 2
                continue
            if byte == 0x2A and index + 1 < length and line[index + 1] == 0x2F:  # stray */
                out.append(0x20)
                index += 2
                continue
            out.append(byte)
            index += 1
        return bytes(out)


class _BackupSQLGuard:
    """Refuse only genuinely schema-qualified references in a Phase B backup.

    A single-database ``mysqldump`` legitimately contains numeric decimals
    (``1.5``, ``1.2.3.4``), fractional timestamps and domain-like values inside
    string literals, and ``NEW.``/``OLD.`` field references in trigger bodies.
    Dotted identifier chains are therefore classified instead of blanket-refused:

    * numeric, ``NEW``/``OLD`` and ``@``-variable chains are accepted;
    * a chain of three or more parts is refused unless its first part is one of
      those (``schema.table.column`` is cross-database);
    * a backticked pair is refused in a table position (``FROM``, ``JOIN``,
      ``INTO``, ``UPDATE``, ``TABLE``, ``REFERENCES``, ...), when it is a
      system/managed schema name or the bound database, when its right part is
      a table created by the same dump, or when it is called as a function;
      elsewhere it is treated as ``alias.column``;
    * an unquoted pair is refused unless its first part is an explicit AS
      alias of an unqualified local table already created in this dump.
      Alias qualification never permits table targets, calls or schema names.

    Masking state and the previous line's tail persist, so multi-line trigger
    and routine bodies and a dot continued on the next line are classified with
    the correct context. ``mysqldump`` emits all ``CREATE TABLE`` statements
    before views and routines, so the collected table-name set also catches a
    two-part ``schema.table`` in a select list when the table belongs to the
    dumped database. A two-part quoted pair whose right part is neither a table
    nor otherwise identifiable remains indistinguishable from ``alias.column``
    without a SQL parser; that residual ambiguity is accepted and documented,
    not a whitelist of dots.
    """

    __slots__ = ("_masker", "_tail", "_raw_tail", "_clause", "_last", "_database", "_tables",
                 "_sql_mode_saved_vars", "_sql_mode_safe", "_statement_verb", "_statement_index",
                 "_statement_trigger_header", "_statement_create_table", "_local_aliases")

    def __init__(self) -> None:
        self._masker = _BackupSQLMasker()
        self._tail = b""
        self._raw_tail = b""
        self._clause = b""
        self._last = b""
        self._database = DATABASE.lower().encode("ascii")
        self._tables: set[bytes] = set()
        self._local_aliases: set[bytes] = set()
        self._sql_mode_saved_vars: set[bytes] = set()
        self._sql_mode_safe = False
        self._statement_verb = b""
        self._statement_index = False
        self._statement_trigger_header = False
        self._statement_create_table = False

    @staticmethod
    def _parts(chain: bytes) -> list[bytes]:
        return [part.strip() for part in re.split(rb"[ \t]*\.[ \t]*", chain)]

    @staticmethod
    def _identifier(token: bytes) -> tuple[bytes, bool]:
        if len(token) >= 2 and token[:1] == b"`" and token[-1:] == b"`":
            return token[1:-1], True
        return token, False

    def _unsafe(self, parts: list[bytes], *, table_position: bool, call: bool) -> bool:
        name, quoted = self._identifier(parts[0])
        lowered = name.lower()
        right, _right_quoted = self._identifier(parts[1])
        if not quoted and re.fullmatch(rb"[0-9]+", name) is not None:
            return False
        if not quoted and name.upper() in (b"NEW", b"OLD"):
            return False
        if (lowered in _BACKUP_SQL_SYSTEM_SCHEMAS or lowered == self._database
                or _BACKUP_SQL_MANAGED_SCHEMA.fullmatch(lowered) is not None):
            return True
        if len(parts) >= 3:
            return True
        if lowered in self._local_aliases:
            return table_position or call or right.lower() in self._tables
        if quoted:
            return table_position or call or right.lower() in self._tables
        return True

    def _table_position(self, tokens: list[re.Match[bytes]], starts: list[int],
                        previous_significant: list[int], position: int) -> bool:
        token_index = bisect_left(starts, position) - 1
        if token_index < 0:
            return True
        last = tokens[token_index].group(0)
        if last[:1] == b"`":
            return False
        lowered = last.lower()
        while lowered in _BACKUP_SQL_TABLE_MODIFIERS:
            token_index -= 1
            if token_index < 0:
                return True
            last = tokens[token_index].group(0)
            if last[:1] == b"`":
                return False
            lowered = last.lower()
        if lowered in _BACKUP_SQL_TABLE_INTRODUCERS:
            if lowered == b"update" and token_index > 0 and tokens[token_index - 1].group(0).lower() == b"key":
                return False  # ON DUPLICATE KEY UPDATE <column refs>
            return True
        if lowered == b"on":
            # ON is a target-table introducer only in CREATE/DROP INDEX or
            # the header of CREATE TRIGGER. JOIN predicates stay alias.column.
            return self._statement_index or self._statement_trigger_header
        if lowered == b"like":
            return self._statement_create_table
        if lowered in (b"(", b","):
            previous_index = previous_significant[token_index]
            previous = tokens[previous_index].group(0).lower() if previous_index >= 0 else b""
            if previous in _BACKUP_SQL_TABLE_INTRODUCERS:
                return True
            return self._clause in _BACKUP_SQL_TABLE_LIST_CLAUSES
        return False

    def _advance(self, masked: bytes, start: int, end: int) -> None:
        for token in _BACKUP_SQL_TOKEN.finditer(masked, start, end):
            raw = token.group(0)
            if raw == b";":
                self._statement_verb = b""
                self._statement_index = False
                self._statement_trigger_header = False
                self._statement_create_table = False
                self._last = b";"
                continue
            if raw[:1] == b"`":
                continue
            lowered = raw.lower()
            if lowered in (b"create", b"drop") and not self._statement_verb:
                self._statement_verb = lowered
            elif lowered == b"table" and self._statement_verb == b"create":
                self._statement_create_table = True
            elif lowered == b"index" and self._statement_verb in (b"create", b"drop"):
                self._statement_index = True
            elif lowered == b"trigger" and self._statement_verb == b"create":
                self._statement_trigger_header = True
            elif lowered == b"for" and self._statement_trigger_header:
                self._statement_trigger_header = False
            elif lowered in (b"as", b"select") and self._statement_create_table:
                self._statement_create_table = False
            elif raw == b"(" and self._statement_create_table:
                self._statement_create_table = False
            if lowered in _BACKUP_SQL_CLAUSE_WORDS:
                self._clause = b"set" if lowered == b"update" and self._last == b"key" else lowered
            self._last = lowered

    def unsafe(self, line: bytes) -> bool:
        raw_base = len(self._raw_tail)
        raw_combined = self._raw_tail + line
        if _BACKUP_SQL_UNSUPPORTED_MODE.search(raw_combined):
            return True  # quote semantics differ; fail closed before the mode can desynchronize masking
        masked = self._masker.feed(line)
        forbidden_window = self._tail + b" " + masked if self._tail else masked
        if _BACKUP_SQL_FORBIDDEN.search(forbidden_window):
            return True
        restore_match = _BACKUP_SQL_MODE_RESTORE.search(masked)
        for saved in self._sql_mode_saved_vars:
            clobber = re.compile(re.escape(saved) + rb"\s*(?::=|=)\s*(?!\s*@@(?:SESSION\.)?SQL_MODE\b)",
                                 re.IGNORECASE)
            into_user_var = re.compile(rb"(?i)\bINTO\b[^;]*" + re.escape(saved) + rb"\b")
            current_sql = raw_combined[raw_base:]
            if clobber.search(current_sql) or into_user_var.search(forbidden_window):
                return True
        for assignment in _BACKUP_SQL_MODE_ASSIGNMENT.finditer(raw_combined):
            if assignment.end() <= raw_base:
                continue
            groups = assignment.groups()
            if groups[0] is not None or groups[1] is not None:
                continue  # direct quoted value; unsafe flags/aliases were checked above
            self._sql_mode_safe = False
            value = next((group for group in groups[2:] if group is not None), b"").strip()
            if value.startswith(b"@"):
                if value.lower() not in self._sql_mode_saved_vars or not restore_match:
                    return True
                self._sql_mode_safe = True
            else:
                return True
        else:
            # A direct quoted SQL_MODE value is safe unless the pre-scan above
            # found an unsupported mode flag/alias.
            if _BACKUP_SQL_MODE_ASSIGNMENT.search(raw_combined[raw_base:]):
                assignment = _BACKUP_SQL_MODE_ASSIGNMENT.search(raw_combined[raw_base:])
                if assignment and (assignment.group(1) is not None or assignment.group(2) is not None):
                    self._sql_mode_safe = True
        for save in _BACKUP_SQL_MODE_SAVE.finditer(raw_combined):
            if save.end() > raw_base and self._sql_mode_safe:
                self._sql_mode_saved_vars.add(save.group(1).lower())
        if restore_match:
            if restore_match.group(1).lower() not in self._sql_mode_saved_vars or not self._sql_mode_safe:
                return True
        self._raw_tail = raw_combined[-_BACKUP_SQL_CARRY_BYTES:]
        if not masked.strip():
            return False
        for created in _BACKUP_SQL_CREATE_TABLE.finditer(masked):
            name, _quoted = self._identifier(created.group(1))
            self._tables.add(name.lower())
        boundary = len(self._tail) + 1
        combined = (self._tail + b" " + masked) if self._tail else masked
        base = boundary if self._tail else 0
        context_tokens = list(_BACKUP_SQL_TOKEN.finditer(combined))
        context_starts = [token.start() for token in context_tokens]
        previous_significant = []
        last_significant = -1
        for index, token in enumerate(context_tokens):
            previous_significant.append(last_significant)
            if token.group(0) not in (b"(", b")", b",", b";"):
                last_significant = index
        # Only explicit AS aliases of unqualified, dump-created tables can
        # qualify columns. Process declarations/terminators in lexical order,
        # so aliases cannot leak across statements or apply before declaration.
        alias_events = [(match.start(), None) for match in re.finditer(rb";", combined)]
        for alias_match in re.finditer(
                rb"(?i)\b(?:FROM|JOIN)\s+(`[^`]+`|[A-Za-z_][A-Za-z0-9_$]*)\s+AS\s+(`[^`]+`|[A-Za-z_][A-Za-z0-9_$]*)(?=\s|[),;]|$)",
                combined):
            table, _ = self._identifier(alias_match.group(1))
            alias, _ = self._identifier(alias_match.group(2))
            if table.lower() in self._tables:
                alias_events.append((alias_match.end() - 1, alias.lower()))
        alias_events.sort(key=lambda event: event[0])
        alias_cursor = 0
        def advance_aliases(position):
            nonlocal alias_cursor
            while alias_cursor < len(alias_events) and alias_events[alias_cursor][0] <= position:
                alias = alias_events[alias_cursor][1]
                if alias is None:
                    self._local_aliases.clear()
                else:
                    self._local_aliases.add(alias)
                alias_cursor += 1
        cursor = 0
        unsafe = False
        for chain in _BACKUP_SQL_CHAIN.finditer(combined):
            start, end = chain.span()
            if start > 0 and combined[start - 1:start] == b"@":
                continue  # @@SESSION.x / @@GLOBAL.x / @user.var
            if end <= base:
                continue  # wholly inside the carried previous-line tail
            if start < base:
                cursor = max(cursor, end - base)
            else:
                self._advance(masked, cursor, start - base)
                cursor = end - base
            follows = combined[end:end + 8].lstrip(b" \t")
            parts = self._parts(chain.group(0))
            first, quoted = self._identifier(parts[0])
            simple_value = (not quoted and
                            (re.fullmatch(rb"[0-9]+", first) is not None
                             or first.upper() in (b"NEW", b"OLD")))
            advance_aliases(start)
            if self._unsafe(parts,
                            table_position=(False if simple_value else self._table_position(
                                context_tokens, context_starts, previous_significant, start)),
                            call=follows[:1] == b"("):
                unsafe = True
        self._advance(masked, cursor, len(masked))
        advance_aliases(len(combined))
        self._tail = combined[-_BACKUP_SQL_CARRY_BYTES:].rstrip(b"\r\n")
        if b";" in masked:
            self._tail = self._tail.rsplit(b";", 1)[-1]
        return unsafe


def _verify_backup_sql(path: Path, *, expected_uid: int | None = None,
                       expected_mode: int | None = None) -> tuple[str, int]:
    digest = hashlib.sha256()
    compressed_size = 0
    guard = _BackupSQLGuard()
    try:
        before = os.lstat(path)
        _require(stat.S_ISREG(before.st_mode) and not stat.S_ISLNK(before.st_mode)
                 and (expected_uid is None or before.st_uid == expected_uid)
                 and (expected_mode is None or stat.S_IMODE(before.st_mode) == expected_mode),
                 "phase_b_backup_file_metadata_invalid")
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0))
        try:
            opened = os.fstat(fd)
            _require(stat.S_ISREG(opened.st_mode) and opened.st_ino == before.st_ino
                     and opened.st_dev == before.st_dev and opened.st_size == before.st_size
                     and (expected_uid is None or opened.st_uid == expected_uid)
                     and (expected_mode is None or stat.S_IMODE(opened.st_mode) == expected_mode),
                     "phase_b_backup_file_changed")
            with os.fdopen(fd, "rb", closefd=False) as raw:
                while True:
                    block = raw.read(1024 * 1024)
                    if not block:
                        break
                    digest.update(block)
                    compressed_size += len(block)
                # mysqldump interleaves each table with its triggers. A trigger
                # may reference a local table CREATEd later in the same dump.
                # Inventory only masked CREATE TABLE declarations first, from
                # this same descriptor; never infer locality from an alias alone.
                raw.seek(0)
                inventory_masker = _BackupSQLMasker()
                with gzip.GzipFile(fileobj=raw, mode="rb") as inventory:
                    while True:
                        line = inventory.readline(_BACKUP_SQL_MAX_LINE_BYTES + 1)
                        if not line:
                            break
                        _require(len(line) <= _BACKUP_SQL_MAX_LINE_BYTES,
                                 "phase_b_backup_line_too_large")
                        masked = inventory_masker.feed(line)
                        for created in _BACKUP_SQL_CREATE_TABLE.finditer(masked):
                            table, _ = guard._identifier(created.group(1))
                            guard._tables.add(table.lower())
                            _require(len(guard._tables) <= 256,
                                     "phase_b_backup_table_inventory_unbounded")
                raw.seek(0)
                with gzip.GzipFile(fileobj=raw, mode="rb") as stream:
                    while True:
                        line = stream.readline(_BACKUP_SQL_MAX_LINE_BYTES + 1)
                        if not line:
                            break
                        _require(len(line) <= _BACKUP_SQL_MAX_LINE_BYTES,
                                 "phase_b_backup_line_too_large")
                        _require(not guard.unsafe(line), "phase_b_backup_sql_unsafe")
        finally:
            os.close(fd)
    except TransactionRefused:
        raise
    except (OSError, EOFError, gzip.BadGzipFile):
        raise TransactionRefused("phase_b_backup_integrity_failed") from None
    _require(compressed_size > 0, "phase_b_backup_empty")
    return digest.hexdigest(), compressed_size

def _backup_failure_code(stderr_sample: bytes) -> str:
    """Map bounded, transient mysqldump stderr to a fixed public code."""
    diagnostic = stderr_sample[:16_384].lower()
    errno = re.search(rb"\b(?:error\s*:\s*|error\s+|errno\s*[=:]?\s*)([0-9]{1,5})\b", diagnostic)
    if errno is None:
        # MySQL clients commonly append the server errno as the final
        # parenthesized token, e.g. "Couldn't execute ... (1142)".
        # Keep only the numeric code; never return the surrounding text.
        errno = re.search(rb"\(([1-9][0-9]{3})\)(?:\s|$)", diagnostic)
    if errno is not None:
        number = errno.group(1).decode("ascii")
        if number == "2002" and b"through socket" in diagnostic:
            return "phase_b_backup_mysql_errno_2002_local_socket_route"
        if number in {"2002", "2003"} and b"can't connect" in diagnostic:
            return f"phase_b_backup_mysql_errno_{number}_network_route"
        return f"phase_b_backup_mysql_errno_{number}"
    if b"access denied" in diagnostic or b"command denied" in diagnostic or b" denied" in diagnostic:
        return "phase_b_backup_authorization_failed"
    if b"unknown option" in diagnostic or b"unknown variable" in diagnostic:
        return "phase_b_backup_client_contract_failed"
    if b"privilege" in diagnostic and (b"doesn't have" in diagnostic or b"does not have" in diagnostic
                                        or b"requires" in diagnostic or b"lacks" in diagnostic
                                        or b"you need" in diagnostic):
        return "phase_b_backup_privilege_missing"
    if b"couldn't execute" in diagnostic or b"could not execute" in diagnostic:
        return "phase_b_backup_metadata_query_failed"
    if diagnostic:
        return "phase_b_backup_server_rejected"
    return "phase_b_backup_command_failed"


def create_database_backup(policy: DatabaseExecutionPolicy, *, application_sha: str,
                           maximum_bytes: int = 20 * 1024 * 1024 * 1024,
                           timeout: float = 300.0) -> tuple[Path, str]:
    """Create a private, non-overwriting, SQL-safety-checked profile backup."""
    _require(re.fullmatch(r"[0-9a-f]{40}", application_sha) is not None,
             "phase_b_release_identity_invalid")
    name = f"{PROFILE}-{application_sha}-{time.time_ns()}-{secrets.token_hex(4)}.sql.gz"
    destination = policy.backup_directory / name
    try:
        fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except OSError:
        raise TransactionRefused("phase_b_backup_create_failed") from None
    option_fd, defaults_path = _mysql_defaults(policy.credentials["target"],
                                                policy.target_host, policy.target_port)
    # Pin the validated endpoint on the command line as well as in the
    # private option file. Some mysqldump builds can otherwise fall back to
    # their local socket defaults even while the mysql client honors [client].
    target_credentials = policy.credentials["target"]
    argv = ["/usr/bin/mysqldump", f"--defaults-file={defaults_path}",
            "--protocol=tcp", f"--host={policy.target_host}", f"--port={policy.target_port}",
            f"--user={target_credentials['username']}", "--single-transaction", "--quick",
            "--routines", "--triggers", "--events", "--no-tablespaces", "--set-gtid-purged=OFF",
            "--hex-blob", "--skip-comments", "--default-character-set=utf8mb4", DATABASE]
    process = None
    stderr_sample = bytearray()
    stderr_truncated = False
    try:
        process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, close_fds=True, pass_fds=(option_fd,))
        os.close(option_fd)
        option_fd = -1
        deadline = time.monotonic() + timeout
        total = 0
        with os.fdopen(fd, "wb", closefd=True) as output:
            with gzip.GzipFile(fileobj=output, mode="wb", compresslevel=6, mtime=0) as compressed:
                streams = {process.stdout.fileno(): "stdout", process.stderr.fileno(): "stderr"}
                while streams:
                    remaining = deadline - time.monotonic()
                    _require(remaining > 0, "phase_b_backup_timeout")
                    ready, _, _ = select.select(list(streams), [], [], min(0.5, remaining))
                    if not ready:
                        continue
                    for source_fd in ready:
                        stream_kind = streams[source_fd]
                        block = os.read(source_fd, 1024 * 1024 if stream_kind == "stdout" else 4096)
                        if not block:
                            del streams[source_fd]
                            continue
                        if stream_kind == "stdout":
                            total += len(block)
                            _require(total <= maximum_bytes, "phase_b_backup_size_limit")
                            compressed.write(block)
                        elif len(stderr_sample) < 16_384:
                            remaining_sample = 16_384 - len(stderr_sample)
                            stderr_sample.extend(block[:remaining_sample])
                            stderr_truncated = stderr_truncated or len(block) > remaining_sample
                        else:
                            stderr_truncated = True
                compressed.flush()
            output.flush()
            os.fsync(output.fileno())
        return_code = process.wait(timeout=max(0.1, deadline - time.monotonic()))
        if return_code != 0:
            raise TransactionRefused(_backup_failure_code(bytes(stderr_sample)))
        _require(total > 0 and not stderr_truncated, "phase_b_backup_output_invalid")
        digest, _size = _verify_backup_sql(destination, expected_uid=0, expected_mode=0o600)
        return destination, digest
    except TransactionRefused:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
        try:
            destination.unlink()
        except OSError:
            pass
        raise
    except (OSError, subprocess.TimeoutExpired):
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
        try:
            destination.unlink()
        except OSError:
            pass
        raise TransactionRefused("phase_b_backup_command_failed") from None
    finally:
        if option_fd >= 0:
            os.close(option_fd)


def _database_name(prefix: str, tx_id: str) -> str:
    return f"{DATABASE}_{prefix}_{tx_id}"


def restore_backup_to_isolated(policy: DatabaseExecutionPolicy, backup: Path, tx_id: str,
                               *, maximum_bytes: int = 20 * 1024 * 1024 * 1024,
                               timeout: float = 600.0, import_credential=None) -> tuple[str, str]:
    """Restore one validated dump into two unique schemas on the isolated MySQL instance."""
    _require(re.fullmatch(r"[0-9a-f]{32}", tx_id) is not None, "transaction_id_invalid")
    if import_credential is not None:
        # Identity before I/O: a trigger-bearing restore is only ever allowed
        # through the reviewed isolated administrator on the exact socket, and
        # never through the production target account.
        admin = policy.credentials.get("rehearsal_admin")
        target = policy.credentials.get("target")
        _require(isinstance(admin, Mapping) and isinstance(target, Mapping)
                 and import_credential == admin
                 and admin != target
                 and admin.get("username") != target.get("username")
                 and policy.restore_socket == PHASE2B_RESTORE_SOCKET,
                 "bootstrap_restore_admin_scope_invalid")
    backup_hash, _size = _verify_backup_sql(backup)
    names = (_database_name("restore", tx_id), _database_name("rehearsal", tx_id))
    credential = import_credential or policy.credentials["isolated"]
    def query(sql):
        if import_credential is None:
            return _mysql_query(policy, isolated=True, sql=sql)
        return _mysql_socket_query(credential, policy.restore_socket, sql)
    for database in names:
        existing = query("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name='"
                                + database + "'")
        _require(existing == b"0\n", "phase_b_restore_schema_already_exists")
        query(f"CREATE DATABASE `{database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")
        defaults_fd, defaults_path = _mysql_socket_defaults(credential,
                                                             policy.restore_socket)
        argv = ["/usr/bin/mysql", f"--defaults-file={defaults_path}", "--batch", "--database", database]
        gzip_process = None
        mysql_process = None
        try:
            gzip_process = subprocess.Popen(["/usr/bin/gzip", "-dc", str(backup)],
                                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                            stdin=subprocess.DEVNULL, close_fds=True)
            mysql_process = subprocess.Popen(argv, stdin=gzip_process.stdout,
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                             close_fds=True, pass_fds=(defaults_fd,))
            gzip_process.stdout.close()
            mysql_status = mysql_process.wait(timeout=timeout)
            gzip_status = gzip_process.wait(timeout=timeout)
            _require(mysql_status == 0 and gzip_status == 0, "phase_b_restore_import_failed")
        except (OSError, subprocess.TimeoutExpired):
            for child in (mysql_process, gzip_process):
                if child is not None and child.poll() is None:
                    child.kill()
                    child.wait()
            raise TransactionRefused("phase_b_restore_import_failed") from None
        finally:
            os.close(defaults_fd)
    return names


def cleanup_isolated_databases(policy: DatabaseExecutionPolicy, tx_id: str) -> None:
    """Remove only this transaction's two generated schemas on the pinned isolated instance."""
    _require(re.fullmatch(r"[0-9a-f]{32}", tx_id) is not None, "transaction_id_invalid")
    names = (_database_name("restore", tx_id), _database_name("rehearsal", tx_id))
    identity = _mysql_query(policy, isolated=True,
                            sql="SELECT @@server_uuid", maximum=4096).decode("ascii", "strict").strip()
    _require(hashlib.sha256(identity.encode("ascii")).hexdigest() == policy.isolated_uuid_sha256,
             "phase_b_database_instance_mismatch")
    for database in names:
        exists = _mysql_query(policy, isolated=True,
                              sql="SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name='"
                              + database + "'", maximum=16).decode("ascii", "strict").strip()
        _require(exists in {"0", "1"}, "phase_b_restore_schema_state_invalid")
        if exists == "1":
            _mysql_query(policy, isolated=True, sql=f"DROP DATABASE `{database}`", timeout=30.0)
        remaining = _mysql_query(policy, isolated=True,
                                 sql="SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name='"
                                 + database + "'", maximum=16).decode("ascii", "strict").strip()
        _require(remaining == "0", "phase_b_restore_cleanup_failed")


def _require(ok: bool, code: str) -> None:
    if not ok:
        raise TransactionRefused(code)


def _unique_json(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_key")
        result[key] = value
    return result


def _hash(value: object) -> bool:
    return isinstance(value, str) and SHA_RE.fullmatch(value) is not None


def _valid_fingerprint(value: Mapping[str, object]) -> bool:
    return (all(_hash(value.get(key)) for key in ("schema_sha256", "ledger_sha256", "data_sha256"))
            and isinstance(value.get("migrations"), (tuple, list))
            and all(isinstance(name, str) for name in value["migrations"]))


def _dba_receipt_hash(receipt: Mapping[str, object]) -> str:
    body = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"),
                                         ensure_ascii=True).encode("ascii")).hexdigest()


def _validate_dba_receipt(receipt: object, *, identity, transaction_id: str,
                          source_sha256: str, expected_before: Mapping[str, object],
                          expected_after: Mapping[str, object], expected_checkpoints: list[Mapping[str, str]],
                          expected_definer: str, expected_target_username: str) -> str:
    if not isinstance(receipt, dict):
        raise TransactionRefused("phase2b_dba_receipt_missing")
    required = {
        "schema", "transaction_id", "application_sha", "artifact_sha256", "source_sha256",
        "target_uuid_sha256", "database", "mysql", "migration_files", "migration_checkpoints",
        "before", "after", "dba", "trigger_inventory", "receipt_sha256",
    }
    _require(set(receipt) == required, "phase2b_dba_receipt_shape_invalid")
    _require(type(receipt["schema"]) is int and receipt["schema"] == 1,
             "phase2b_dba_receipt_schema_invalid")
    _require(receipt["transaction_id"] == transaction_id, "phase2b_dba_transaction_mismatch")
    _require(receipt["application_sha"] == identity.application_sha,
             "phase2b_dba_release_sha_mismatch")
    _require(receipt["artifact_sha256"] == identity.artifact_sha256,
             "phase2b_dba_artifact_sha256_mismatch")
    _require(receipt["source_sha256"] == source_sha256,
             "phase2b_dba_source_sha256_mismatch")
    _require(receipt["target_uuid_sha256"] == identity.mysql_uuid_sha256,
             "phase2b_dba_target_uuid_sha256_mismatch")
    _require(receipt["database"] == DATABASE, "phase2b_dba_database_mismatch")
    _require(receipt["mysql"] == {"log_bin": True, "binlog_format": "ROW",
                                  "trust_function_creators": "OFF"},
             "phase2b_dba_mysql_contract_mismatch")
    expected_files = [{"name": name + ".php", "sha256": digest}
                      for name, digest in PHASE2B_MIGRATIONS]
    _require(receipt["migration_files"] == expected_files,
             "phase2b_dba_migration_hash_mismatch")
    checkpoints = receipt["migration_checkpoints"]
    _require(isinstance(checkpoints, list) and len(checkpoints) == 2,
             "phase2b_dba_migration_checkpoints_invalid")
    for index, ((name, digest), checkpoint) in enumerate(zip(PHASE2B_MIGRATIONS, checkpoints)):
        expected_names = list(expected_before["migrations"]) + [
            item[0] for item in PHASE2B_MIGRATIONS[:index + 1]]
        _require(isinstance(checkpoint, dict) and set(checkpoint) == {
            "name", "sha256", "schema_sha256", "ledger_sha256", "data_sha256", "migrations",
        } and checkpoint.get("name") == name and checkpoint.get("sha256") == digest
                 and checkpoint.get("migrations") == expected_names
                 and all(_hash(checkpoint.get(key)) for key in (
                     "schema_sha256", "ledger_sha256", "data_sha256")),
                 "phase2b_dba_migration_checkpoints_invalid")
        _require(index < len(expected_checkpoints)
                 and all(checkpoint.get(key) == expected_checkpoints[index].get(key)
                         for key in ("schema_sha256", "ledger_sha256", "data_sha256")),
                 "phase2b_dba_migration_checkpoint_mismatch")
    for label in ("before", "after"):
        expected = expected_before if label == "before" else expected_after
        actual = receipt[label]
        _require(isinstance(actual, dict) and set(actual) == {
            "schema_sha256", "ledger_sha256", "data_sha256", "migrations",
        } and all(actual.get(key) == expected.get(key) for key in (
            "schema_sha256", "ledger_sha256", "data_sha256", "migrations")),
                 f"phase2b_dba_{label}_fingerprint_mismatch")
    last = checkpoints[-1]
    _require(all(last.get(key) == receipt["after"].get(key) for key in (
        "schema_sha256", "ledger_sha256", "data_sha256", "migrations")),
        "phase2b_dba_final_migration_checkpoint_mismatch")
    _require(_phase2b_expected_definer(expected_definer),
             "phase2b_dba_definer_contract_invalid")
    _require(isinstance(expected_target_username, str)
             and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", expected_target_username) is not None
             and expected_definer.split("@", 1)[0].casefold() != expected_target_username.casefold(),
             "phase2b_definer_matches_target_account")
    expected_dba = {"approved_definer": expected_definer, "temporary_super_revoked": True,
        "elevated_sessions_terminated": True, "global_privileges_only_usage": True,
        "account_locked": True, "definer_durable": True, "schema_grants_minimized": True}
    _require(receipt["dba"] == expected_dba, "phase2b_dba_cleanup_unverified")
    inventory = receipt["trigger_inventory"]
    _require(isinstance(inventory, list) and len(inventory) == 6
             and all(isinstance(item, dict) and item.get("definer") == expected_definer
                     and item.get("valid") is True for item in inventory)
             and len({item.get("name") for item in inventory if isinstance(item, dict)}) == 6,
             "phase2b_dba_trigger_inventory_mismatch")
    digest = _dba_receipt_hash(receipt)
    _require(receipt["receipt_sha256"] == digest, "phase2b_dba_receipt_hash_mismatch")
    return digest


def _phase2b_expected_definer(value: object) -> bool:
    """Accept only one exact, non-system MySQL account identity."""
    if not isinstance(value, str) or value.count("@") != 1:
        return False
    user, host = value.split("@", 1)
    if (re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", user) is None
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,254}", host) is None):
        return False
    reserved = {"root", "mysql", "mariadb", "mariadb.sys", "sys", "system", "public",
                "health_check", "debian-sys-maint", "mysql.session", "mysql.sys", "mysql.infoschema"}
    return user.casefold() not in reserved


def _json_bytes(value: Mapping[str, object]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n"


def restore_receipt_sha256(evidence: Mapping[str, str]) -> str:
    """Hash immutable pre-migration and isolated-restore observations."""
    fields = RESTORE_CHECKPOINT_KEYS - {"restore_receipt_sha256"}
    _require(set(evidence) == fields and all(_hash(evidence.get(key)) for key in fields),
             "restore_checkpoint_invalid")
    return hashlib.sha256(json.dumps({
        "backup_sha256": evidence["backup_sha256"],
        "target_schema_sha256": evidence["target_schema_sha256"],
        "target_ledger_sha256": evidence["target_ledger_sha256"],
        "target_data_sha256": evidence["target_data_sha256"],
        "restored_schema_sha256": evidence["restored_schema_sha256"],
        "restored_ledger_sha256": evidence["restored_ledger_sha256"],
        "restored_data_sha256": evidence["restored_data_sha256"],
        "restore_mysql_uuid_sha256": evidence["restore_mysql_uuid_sha256"],
    }, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class TransactionIdentity:
    application_sha: str
    previous_sha: str
    artifact_sha256: str
    backup_sha256: str
    backup_filename: str
    mysql_uuid_sha256: str
    migrations: tuple[str, ...]


class DatabaseReleaseTransaction:
    """One locked, root-owned, durable database release transaction."""

    def __init__(self, state_dir: Path, identity: TransactionIdentity):
        self.state_dir = state_dir
        self.identity = identity
        self.transaction_id = self._identity_id(identity)
        self.journal = state_dir / f"db-release-{self.transaction_id}.json"
        # One database-wide lock prevents two different release identities from
        # running migration transactions concurrently against the same schema.
        self.lock_path = state_dir / "database-release.lock"
        self._lock_fd: int | None = None
        self._state: dict[str, object] | None = None

    @staticmethod
    def _identity_id(identity: TransactionIdentity) -> str:
        values = (identity.application_sha, identity.previous_sha, identity.artifact_sha256,
                  identity.backup_sha256, identity.mysql_uuid_sha256)
        _require(all(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value)
                     for value in values[:2]), "release_sha_invalid")
        _require(all(_hash(value) for value in values[2:]), "release_hash_invalid")
        _require(isinstance(identity.backup_filename, str)
                 and re.fullmatch(
                     rf"{re.escape(PROFILE)}-{identity.application_sha}-[0-9]{{1,30}}-[0-9a-f]{{8}}\.sql\.gz",
                     identity.backup_filename,
                 ) is not None,
                 "backup_filename_invalid")
        _require(isinstance(identity.migrations, tuple) and len(identity.migrations) <= 1000
                 and len(set(identity.migrations)) == len(identity.migrations)
                 and all(MIGRATION_RE.fullmatch(item) for item in identity.migrations),
                 "migration_list_invalid")
        material = json.dumps({
            "profile": PROFILE, "database": DATABASE, "application_sha": identity.application_sha,
            "previous_sha": identity.previous_sha, "artifact_sha256": identity.artifact_sha256,
            "backup_sha256": identity.backup_sha256, "backup_filename": identity.backup_filename,
            "mysql_uuid_sha256": identity.mysql_uuid_sha256,
            "migrations": identity.migrations,
        }, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(material).hexdigest()[:32]

    def __enter__(self) -> "DatabaseReleaseTransaction":
        self._verify_directory()
        try:
            self._lock_fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            info = os.fstat(self._lock_fd)
            _require(stat.S_ISREG(info.st_mode) and info.st_uid == 0
                     and stat.S_IMODE(info.st_mode) == 0o600, "transaction_lock_metadata_invalid")
            fcntl.flock(self._lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self._close_lock()
            raise TransactionRefused("transaction_lock_busy") from None
        except TransactionRefused:
            self._close_lock()
            raise
        except OSError:
            self._close_lock()
            raise TransactionRefused("transaction_lock_unavailable") from None
        try:
            self._reject_other_unfinished_journals()
            self._state = self._load_or_create()
            return self
        except BaseException:
            self._close_lock()
            raise

    def __exit__(self, _kind, _value, _traceback) -> None:
        self._close_lock()

    def _close_lock(self) -> None:
        if self._lock_fd is not None:
            try:
                fcntl.flock(self._lock_fd, fcntl.LOCK_UN)
            finally:
                os.close(self._lock_fd)
                self._lock_fd = None

    def _verify_directory(self) -> None:
        try:
            info = os.lstat(self.state_dir)
        except OSError:
            raise TransactionRefused("transaction_state_directory_unavailable") from None
        _require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                 and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700,
                 "transaction_state_directory_metadata_invalid")

    def _new_state(self) -> dict[str, object]:
        i = self.identity
        return {
            "schema": SCHEMA, "profile": PROFILE, "database": DATABASE,
            "transaction_id": self.transaction_id, "application_sha": i.application_sha,
            "previous_sha": i.previous_sha, "artifact_sha256": i.artifact_sha256,
            "backup_sha256": i.backup_sha256, "backup_filename": i.backup_filename,
            "mysql_uuid_sha256": i.mysql_uuid_sha256,
            "migrations": list(i.migrations), "state": "PREPARED", "evidence": {"MIGRATION_EXECUTION_CONTEXT": {"schema": 1, "epoch_ns": time.time_ns(), "seed": self.transaction_id}},
            "migration_cursor": 0, "migration_before": None, "migration_started_at": None,
            "updated_at": time.time_ns(),
        }

    def _load_or_create(self) -> dict[str, object]:
        try:
            info = os.lstat(self.journal)
        except FileNotFoundError:
            state = self._new_state()
            self._persist(state, create=True)
            return state
        except OSError:
            raise TransactionRefused("transaction_journal_unavailable") from None
        _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                 and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o600
                 and info.st_size <= 256 * 1024, "transaction_journal_metadata_invalid")
        try:
            fd = os.open(self.journal, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                opened = os.fstat(fd)
                _require(opened.st_ino == info.st_ino and opened.st_dev == info.st_dev
                         and opened.st_uid == 0 and stat.S_IMODE(opened.st_mode) == 0o600,
                         "transaction_journal_changed_during_open")
                with os.fdopen(fd, "rb", closefd=False) as stream:
                    raw = stream.read(256 * 1024 + 1)
            finally:
                os.close(fd)
            value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json)
        except TransactionRefused:
            raise
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError):
            raise TransactionRefused("transaction_journal_invalid") from None
        self._validate_state(value)
        return value

    def _reject_other_unfinished_journals(self) -> None:
        try:
            journals = sorted(self.state_dir.glob("db-release-*.json"))
        except OSError:
            raise TransactionRefused("transaction_journal_enumeration_failed") from None
        for path in journals:
            if path == self.journal:
                continue
            try:
                info = os.lstat(path)
                _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                         and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o600
                         and info.st_size <= 256 * 1024, "prior_transaction_journal_metadata_invalid")
                fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
                try:
                    opened = os.fstat(fd)
                    _require(opened.st_ino == info.st_ino and opened.st_dev == info.st_dev,
                             "prior_transaction_journal_changed")
                    with os.fdopen(fd, "rb", closefd=False) as stream:
                        raw = stream.read(256 * 1024 + 1)
                finally:
                    os.close(fd)
                value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json)
            except TransactionRefused:
                raise
            except (OSError, UnicodeError, ValueError, json.JSONDecodeError):
                raise TransactionRefused("prior_transaction_journal_invalid") from None
            _require(isinstance(value, dict) and set(value) == JOURNAL_KEYS
                     and value.get("profile") == PROFILE and value.get("database") == DATABASE
                     and value.get("state") in STATES
                     and path.name == f"db-release-{value.get('transaction_id')}.json",
                     "prior_transaction_journal_identity_invalid")
            if value["state"] != "COMPLETE":
                raise TransactionRefused("unfinished_database_transaction")

    @classmethod
    def load_existing_by_transaction_id(
        cls, state_dir: Path, transaction_id: str,
    ) -> tuple[TransactionIdentity, Mapping[str, object]]:
        """Load one pinned journal by receipt-bound transaction ID, without creating state."""
        _require(re.fullmatch(r"[0-9a-f]{32}", transaction_id) is not None,
                 "transaction_id_invalid")
        try:
            directory = os.lstat(state_dir)
            _require(stat.S_ISDIR(directory.st_mode) and not stat.S_ISLNK(directory.st_mode)
                     and directory.st_uid == 0 and stat.S_IMODE(directory.st_mode) == 0o700,
                     "transaction_state_directory_metadata_invalid")
            path = state_dir / f"db-release-{transaction_id}.json"
            before = os.lstat(path)
            _require(stat.S_ISREG(before.st_mode) and not stat.S_ISLNK(before.st_mode)
                     and before.st_uid == 0 and stat.S_IMODE(before.st_mode) == 0o600
                     and before.st_size <= 256 * 1024, "transaction_journal_metadata_invalid")
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                opened = os.fstat(fd)
                _require(stat.S_ISREG(opened.st_mode) and opened.st_uid == 0
                         and stat.S_IMODE(opened.st_mode) == 0o600
                         and opened.st_ino == before.st_ino and opened.st_dev == before.st_dev
                         and opened.st_size == before.st_size,
                         "transaction_journal_changed_during_open")
                with os.fdopen(fd, "rb", closefd=False) as stream:
                    raw = stream.read(256 * 1024 + 1)
            finally:
                os.close(fd)
            value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json)
        except TransactionRefused:
            raise
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError):
            raise TransactionRefused("transaction_journal_unavailable") from None
        _require(isinstance(value, dict) and set(value) == JOURNAL_KEYS
                 and value.get("schema") == SCHEMA and value.get("profile") == PROFILE
                 and value.get("database") == DATABASE and value.get("transaction_id") == transaction_id
                 and isinstance(value.get("migrations"), list)
                 and all(isinstance(item, str) for item in value["migrations"]),
                 "transaction_journal_schema_invalid")
        identity = TransactionIdentity(
            application_sha=value.get("application_sha"),
            previous_sha=value.get("previous_sha"),
            artifact_sha256=value.get("artifact_sha256"),
            backup_sha256=value.get("backup_sha256"),
            backup_filename=value.get("backup_filename"),
            mysql_uuid_sha256=value.get("mysql_uuid_sha256"),
            migrations=tuple(value["migrations"]),
        )
        transaction = cls(state_dir, identity)
        _require(transaction.transaction_id == transaction_id,
                 "transaction_journal_identity_invalid")
        transaction._validate_state(value)
        return identity, value

    @classmethod
    def find_unfinished_for_release(
        cls,
        state_dir: Path,
        *,
        application_sha: str,
        previous_sha: str,
        artifact_sha256: str,
        mysql_uuid_sha256: str,
        migrations: tuple[str, ...],
    ) -> tuple[TransactionIdentity, Mapping[str, object]] | None:
        """Locate one exact-release journal for safe backend restart reconciliation.

        The caller must already hold the environment deployment lock. Unknown,
        malformed, or different-release unfinished journals block this release.
        """
        try:
            directory = os.lstat(state_dir)
            _require(stat.S_ISDIR(directory.st_mode) and not stat.S_ISLNK(directory.st_mode)
                     and directory.st_uid == 0 and stat.S_IMODE(directory.st_mode) == 0o700,
                     "transaction_state_directory_metadata_invalid")
            paths = sorted(state_dir.glob("db-release-*.json"))
        except TransactionRefused:
            raise
        except OSError:
            raise TransactionRefused("transaction_journal_enumeration_failed") from None

        expected_release = (application_sha, previous_sha, artifact_sha256, mysql_uuid_sha256, migrations)
        pending: tuple[TransactionIdentity, Mapping[str, object]] | None = None
        for path in paths:
            try:
                before = os.lstat(path)
                _require(stat.S_ISREG(before.st_mode) and not stat.S_ISLNK(before.st_mode)
                         and before.st_uid == 0 and stat.S_IMODE(before.st_mode) == 0o600
                         and before.st_size <= 256 * 1024, "transaction_journal_metadata_invalid")
                fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
                try:
                    opened = os.fstat(fd)
                    _require(opened.st_ino == before.st_ino and opened.st_dev == before.st_dev
                             and opened.st_uid == 0 and stat.S_IMODE(opened.st_mode) == 0o600
                             and opened.st_size == before.st_size,
                             "transaction_journal_changed_during_open")
                    with os.fdopen(fd, "rb", closefd=False) as stream:
                        raw = stream.read(256 * 1024 + 1)
                finally:
                    os.close(fd)
                value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json)
            except TransactionRefused:
                raise
            except (OSError, UnicodeError, ValueError, json.JSONDecodeError):
                raise TransactionRefused("transaction_journal_invalid") from None

            _require(isinstance(value, dict) and set(value) == JOURNAL_KEYS
                     and value.get("schema") == SCHEMA and value.get("profile") == PROFILE
                     and value.get("database") == DATABASE
                     and isinstance(value.get("migrations"), list)
                     and all(isinstance(item, str) for item in value["migrations"]),
                     "transaction_journal_schema_invalid")
            identity = TransactionIdentity(
                application_sha=value.get("application_sha"),
                previous_sha=value.get("previous_sha"),
                artifact_sha256=value.get("artifact_sha256"),
                backup_sha256=value.get("backup_sha256"),
                backup_filename=value.get("backup_filename"),
                mysql_uuid_sha256=value.get("mysql_uuid_sha256"),
                migrations=tuple(value["migrations"]),
            )
            transaction = cls(state_dir, identity)
            _require(value.get("transaction_id") == transaction.transaction_id
                     and path.name == f"db-release-{transaction.transaction_id}.json",
                     "transaction_journal_identity_invalid")
            transaction._validate_state(value)
            if value["state"] == "COMPLETE":
                continue
            observed_release = (
                identity.application_sha, identity.previous_sha, identity.artifact_sha256,
                identity.mysql_uuid_sha256, identity.migrations,
            )
            _require(observed_release == expected_release, "unfinished_database_transaction")
            _require(pending is None, "multiple_unfinished_database_transactions")
            pending = (identity, value)
        return pending

    def _validate_state(self, value: object) -> None:
        _require(isinstance(value, dict) and set(value) == JOURNAL_KEYS,
                 "transaction_journal_schema_invalid")
        expected = self._new_state()
        for key in ("schema", "profile", "database", "transaction_id", "application_sha", "previous_sha",
                    "artifact_sha256", "backup_sha256", "backup_filename", "mysql_uuid_sha256", "migrations"):
            _require(value.get(key) == expected[key], "transaction_identity_mismatch")
        _require(value.get("state") in STATES and type(value.get("migration_cursor")) is int
                 and 0 <= value["migration_cursor"] <= len(self.identity.migrations),
                 "transaction_state_invalid")
        _require(isinstance(value.get("evidence"), dict), "transaction_evidence_invalid")
        context = value["evidence"].get("MIGRATION_EXECUTION_CONTEXT")
        _require(isinstance(context, dict) and set(context) == {"schema", "epoch_ns", "seed"}
                 and context["schema"] == 1 and type(context["epoch_ns"]) is int
                 and 0 < context["epoch_ns"] < 10**20 and context["seed"] == self.transaction_id,
                 "migration_execution_context_invalid")
        if value["state"] == "DBA_HANDOFF_REQUIRED":
            cursor = value["migration_cursor"]
            handoff = value["evidence"].get("DBA_HANDOFF_REQUIRED")
            _require(cursor + 2 <= len(self.identity.migrations)
                     and self.identity.migrations[cursor:cursor + 2]
                     == tuple(item[0] for item in PHASE2B_MIGRATIONS)
                     and isinstance(handoff, dict) and set(handoff) == {
                         "migration_cursor", "before", "expected_after", "migration_expected_after",
                         "ledger_before",
                     } and handoff.get("migration_cursor") == cursor
                     and isinstance(handoff.get("before"), dict)
                     and set(handoff["before"]) == {"schema_sha256", "ledger_sha256", "data_sha256"}
                     and all(_hash(handoff["before"].get(key)) for key in handoff["before"])
                     and isinstance(handoff.get("expected_after"), dict)
                     and set(handoff["expected_after"]) == {"schema_sha256", "ledger_sha256", "data_sha256"}
                     and all(_hash(handoff["expected_after"].get(key)) for key in handoff["expected_after"])
                     and isinstance(handoff.get("migration_expected_after"), list)
                     and len(handoff["migration_expected_after"]) == 2
                     and all(isinstance(item, dict) and set(item) == {
                         "schema_sha256", "ledger_sha256", "data_sha256",
                     } and all(_hash(item.get(key)) for key in item)
                             for item in handoff["migration_expected_after"])
                     and isinstance(handoff.get("ledger_before"), list)
                     and all(isinstance(name, str) for name in handoff["ledger_before"])
                     and not any(name in handoff["ledger_before"]
                                 for name, _digest in PHASE2B_MIGRATIONS),
                     "phase2b_dba_pause_journal_invalid")
        if "DBA_HANDOFF_VERIFIED" in value["evidence"]:
            verified = value["evidence"]["DBA_HANDOFF_VERIFIED"]
            trigger_names = tuple(item[0] for item in PHASE2B_MIGRATIONS)
            trigger_positions = [self.identity.migrations.index(name) for name in trigger_names
                                 if name in self.identity.migrations]
            _require(isinstance(verified, dict) and set(verified) == {"receipt_sha256"}
                     and _hash(verified.get("receipt_sha256")) and len(trigger_positions) == 2
                     and trigger_positions[1] == trigger_positions[0] + 1
                     and value["migration_cursor"] >= trigger_positions[0] + 2
                     and all(f"migration:{name}" in value["evidence"] for name in trigger_names)
                     and value["state"] != "DBA_HANDOFF_REQUIRED",
                     "phase2b_dba_resume_journal_invalid")
            for name, pinned_digest in PHASE2B_MIGRATIONS:
                checkpoint = value["evidence"].get(f"migration:{name}")
                _require(isinstance(checkpoint, dict) and set(checkpoint) == {
                    "schema_sha256", "ledger_sha256", "data_sha256", "receipt_sha256", "migration_sha256",
                } and all(_hash(checkpoint.get(key)) for key in (
                    "schema_sha256", "ledger_sha256", "data_sha256", "receipt_sha256"))
                         and checkpoint.get("receipt_sha256") == verified["receipt_sha256"]
                         and checkpoint.get("migration_sha256") == pinned_digest,
                         "phase2b_dba_resume_journal_invalid")
        restore_evidence = value["evidence"].get("RESTORE_REHEARSAL_VERIFIED")
        if restore_evidence is not None:
            _require(isinstance(restore_evidence, dict)
                     and set(restore_evidence) == RESTORE_CHECKPOINT_KEYS
                     and all(_hash(restore_evidence.get(key)) for key in RESTORE_CHECKPOINT_KEYS)
                     and restore_evidence.get("backup_sha256") == self.identity.backup_sha256
                     and restore_receipt_sha256({key: restore_evidence[key]
                                                 for key in RESTORE_CHECKPOINT_KEYS
                                                 if key != "restore_receipt_sha256"})
                     == restore_evidence.get("restore_receipt_sha256"),
                     "transaction_restore_checkpoint_invalid")
        _require(type(value.get("updated_at")) is int and value["updated_at"] > 0,
                 "transaction_timestamp_invalid")
        cursor = value["migration_cursor"]
        before = value.get("migration_before")
        started = value.get("migration_started_at")
        if value["state"] == "MIGRATING" and cursor < len(self.identity.migrations):
            _require(isinstance(before, dict) and set(before) == {
                "schema_sha256", "ledger_sha256", "data_sha256",
                "expected_schema_sha256", "expected_ledger_sha256", "expected_data_sha256",
            } and all(_hash(before.get(key)) for key in before)
                     and type(started) is int and started > 0, "migration_checkpoint_invalid")
        else:
            _require(before is None and started is None, "migration_checkpoint_stale")

    def _persist(self, value: dict[str, object], *, create: bool = False) -> None:
        value["updated_at"] = time.time_ns()
        self._validate_state(value)
        temporary = self.state_dir / f".db-release-{self.transaction_id}-{os.getpid()}-{time.monotonic_ns()}"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        try:
            fd = os.open(temporary, flags, 0o600)
            try:
                with os.fdopen(fd, "wb", closefd=False) as stream:
                    stream.write(_json_bytes(value))
                    stream.flush()
                    os.fsync(fd)
            finally:
                os.close(fd)
            if create:
                os.link(temporary, self.journal, follow_symlinks=False)
                temporary.unlink()
            else:
                info = os.lstat(self.journal)
                _require(stat.S_ISREG(info.st_mode) and info.st_uid == 0
                         and stat.S_IMODE(info.st_mode) == 0o600, "transaction_journal_metadata_invalid")
                os.replace(temporary, self.journal)
            dir_fd = os.open(self.state_dir, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except FileExistsError:
            raise TransactionRefused("transaction_journal_already_exists") from None
        except TransactionRefused:
            raise
        except OSError:
            raise TransactionRefused("transaction_journal_write_failed") from None
        finally:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass
        self._state = value

    @property
    def state(self) -> Mapping[str, object]:
        self._ensure_open()
        return json.loads(json.dumps(self._state))

    def _ensure_open(self) -> dict[str, object]:
        _require(self._lock_fd is not None and self._state is not None, "transaction_lock_required")
        return self._state

    def advance(self, target: str, evidence: Mapping[str, object]) -> None:
        state = self._ensure_open()
        _require(target in STATES and target not in {"PREPARED", "MIGRATING", "RECOVERY_REQUIRED"},
                 "transaction_transition_invalid")
        current_index = STATES.index(state["state"])
        target_index = STATES.index(target)
        _require(target_index == current_index + 1, "transaction_transition_out_of_order")
        required = EVIDENCE_KEYS.get(target)
        _require(required is not None, "transaction_evidence_missing_or_invalid")
        if target == "RESTORE_REHEARSAL_VERIFIED":
            _require(set(evidence) == RESTORE_CHECKPOINT_KEYS
                     and all(_hash(evidence.get(key)) for key in RESTORE_CHECKPOINT_KEYS),
                     "transaction_evidence_missing_or_invalid")
            _require(evidence["backup_sha256"] == self.identity.backup_sha256
                     and restore_receipt_sha256({key: evidence[key]
                                                 for key in RESTORE_CHECKPOINT_KEYS
                                                 if key != "restore_receipt_sha256"}) == evidence[required],
                     "restore_checkpoint_identity_mismatch")
        else:
            _require(set(evidence) == {required} and _hash(evidence.get(required)),
                     "transaction_evidence_missing_or_invalid")
        if target == "BACKUP_VERIFIED":
            _require(evidence[required] == self.identity.backup_sha256, "backup_identity_mismatch")
        if target == "MIGRATIONS_VERIFIED":
            _require(state.get("migration_cursor") == len(self.identity.migrations),
                     "migration_list_incomplete")
        updated = dict(state)
        updated["state"] = target
        updated["evidence"] = {**state["evidence"], target: dict(evidence)}
        self._persist(updated)

    def resume_verified_postmigration_backup_recovery(self, proof: Mapping[str, object]) -> None:
        """Resume only a complete migration sequence after actual dump restore proof.

        The backend constructs this proof from fixed isolated restore operations;
        it is not an input exposed by the privileged command-line interface.
        Preserve the original recovery evidence and exact transaction identity.
        """
        state = self.state
        _require(state["state"] == "RECOVERY_REQUIRED"
                 and state["migration_cursor"] == len(state["migrations"])
                 and bool(state["migrations"]) and state["migration_before"] is None
                 and state["migration_started_at"] is None
                 and state["evidence"].get("recovery_required") == {
                     "reason": "phase_b_backup_sql_unsafe"}
                 and "MIGRATIONS_VERIFIED" in state["evidence"],
                 "postmigration_recovery_state_invalid")
        last = state["evidence"].get("migration:" + state["migrations"][-1], {})
        keys = ("schema_sha256", "ledger_sha256", "data_sha256")
        _require(isinstance(proof, dict) and proof.get("schema") == 1
                 and proof.get("transaction_id") == self.transaction_id
                 and proof.get("target") == {key: last.get(key) for key in keys}
                 and proof.get("restored") == [proof.get("target"), proof.get("target")]
                 and proof.get("cleanup_verified") is True
                 and all(re.fullmatch(r"[0-9a-f]{64}", str(proof.get(key, "")))
                         for key in ("backup_sha256", "receipt_sha256"))
                 and all(re.fullmatch(r"[0-9a-f]{64}", str(last.get(key, ""))) for key in keys),
                 "postmigration_recovery_proof_invalid")
        updated = dict(state)
        updated["state"] = "MIGRATIONS_VERIFIED"
        updated["evidence"] = {**state["evidence"], "POSTMIGRATION_BACKUP_RECOVERY": dict(proof)}
        self._persist(updated)

    def mark_recovery_required(self, reason_code: str) -> None:
        """Persist a sanitized stop state after any uncertain post-mutation outcome."""
        state = self._ensure_open()
        _require(state["state"] not in {"COMPLETE", "RECOVERY_REQUIRED"}
                 and isinstance(reason_code, str)
                 and re.fullmatch(r"[a-z][a-z0-9_]{2,95}", reason_code) is not None,
                 "recovery_state_transition_invalid")
        updated = dict(state)
        updated["state"] = "RECOVERY_REQUIRED"
        updated["migration_before"] = None
        updated["migration_started_at"] = None
        updated["evidence"] = {**state["evidence"], "recovery_required": {"reason": reason_code}}
        self._persist(updated)

    def begin_migration(self, name: str, *, observed_schema_sha256: str,
                        observed_ledger_sha256: str, observed_data_sha256: str,
                        expected_schema_sha256: str, expected_ledger_sha256: str,
                        expected_data_sha256: str) -> None:
        state = self._ensure_open()
        _require(state["state"] in {"FENCES_CLOSED", "MIGRATING"}, "migration_state_invalid")
        cursor = state["migration_cursor"]
        _require(cursor < len(self.identity.migrations) and name == self.identity.migrations[cursor],
                 "migration_order_mismatch")
        _require(all(_hash(value) for value in (observed_schema_sha256, observed_ledger_sha256,
                                                 observed_data_sha256, expected_schema_sha256,
                                                 expected_ledger_sha256, expected_data_sha256)),
                 "migration_observation_invalid")
        updated = dict(state)
        updated.update({"state": "MIGRATING", "migration_before": {
            "schema_sha256": observed_schema_sha256, "ledger_sha256": observed_ledger_sha256,
            "data_sha256": observed_data_sha256,
            "expected_schema_sha256": expected_schema_sha256,
            "expected_ledger_sha256": expected_ledger_sha256,
            "expected_data_sha256": expected_data_sha256,
        }, "migration_started_at": time.time_ns()})
        self._persist(updated)

    def complete_migration(self, name: str, *, observed_schema_sha256: str,
                           observed_ledger_sha256: str, observed_data_sha256: str,
                           migration_receipt_sha256: str) -> None:
        state = self._ensure_open()
        cursor = state["migration_cursor"]
        _require(state["state"] == "MIGRATING" and cursor < len(self.identity.migrations)
                 and name == self.identity.migrations[cursor], "migration_completion_order_mismatch")
        _require(_hash(observed_schema_sha256) and _hash(observed_ledger_sha256)
                 and _hash(observed_data_sha256)
                 and _hash(migration_receipt_sha256), "migration_completion_evidence_invalid")
        expected = state["migration_before"]
        _require(observed_schema_sha256 == expected["expected_schema_sha256"]
                 and observed_ledger_sha256 == expected["expected_ledger_sha256"]
                 and observed_data_sha256 == expected["expected_data_sha256"],
                 "migration_postcondition_mismatch")
        updated = dict(state)
        updated["migration_cursor"] = cursor + 1
        if updated["migration_cursor"] < len(self.identity.migrations):
            updated["state"] = "FENCES_CLOSED"
        updated["evidence"] = {**state["evidence"], f"migration:{name}": {
            "schema_sha256": observed_schema_sha256,
            "ledger_sha256": observed_ledger_sha256,
            "data_sha256": observed_data_sha256,
            "receipt_sha256": migration_receipt_sha256,
        }}
        updated["migration_before"] = None
        updated["migration_started_at"] = None
        if updated["migration_cursor"] == len(self.identity.migrations):
            updated["state"] = "MIGRATIONS_VERIFIED"
            updated["evidence"]["MIGRATIONS_VERIFIED"] = {
                "migration_receipt_sha256": migration_receipt_sha256,
            }
        self._persist(updated)

    def reconcile_interrupted_migration(self, *, ledger_contains_started_migration: bool,
                                        observed_schema_sha256: str,
                                        observed_ledger_sha256: str,
                                        observed_data_sha256: str,
                                        migration_receipt_sha256: str | None = None) -> str:
        state = self._ensure_open()
        _require(state["state"] == "MIGRATING" and state["migration_cursor"] < len(self.identity.migrations),
                 "no_interrupted_migration")
        _require(_hash(observed_schema_sha256) and _hash(observed_ledger_sha256)
                 and _hash(observed_data_sha256),
                 "migration_observation_invalid")
        before = state["migration_before"]
        name = self.identity.migrations[state["migration_cursor"]]
        if (ledger_contains_started_migration and _hash(migration_receipt_sha256)
                and observed_schema_sha256 == before["expected_schema_sha256"]
                and observed_ledger_sha256 == before["expected_ledger_sha256"]
                and observed_data_sha256 == before["expected_data_sha256"]):
            self.complete_migration(name, observed_schema_sha256=observed_schema_sha256,
                                    observed_ledger_sha256=observed_ledger_sha256,
                                    observed_data_sha256=observed_data_sha256,
                                    migration_receipt_sha256=migration_receipt_sha256)
            return "COMPLETED_FROM_VERIFIED_LEDGER"
        if (not ledger_contains_started_migration
                and observed_schema_sha256 == before["schema_sha256"]
                and observed_ledger_sha256 == before["ledger_sha256"]
                and observed_data_sha256 == before["data_sha256"]):
            updated = dict(state)
            updated["state"] = "FENCES_CLOSED"
            updated["migration_before"] = None
            updated["migration_started_at"] = None
            self._persist(updated)
            return "SAFE_TO_RETRY_UNCHANGED_DATABASE"
        updated = dict(state)
        updated["state"] = "RECOVERY_REQUIRED"
        updated["evidence"] = {**state["evidence"], "recovery_required": {
            "reason": "partial_or_ambiguous_migration_state",
            "observed_schema_sha256": observed_schema_sha256,
            "observed_ledger_sha256": observed_ledger_sha256,
        }}
        updated["migration_before"] = None
        updated["migration_started_at"] = None
        self._persist(updated)
        return "MANUAL_RECOVERY_REQUIRED"

    def apply_rehearsed_migrations(self, *, expected_after: Mapping[str, Mapping[str, str]],
                                   observe: Callable[[], Mapping[str, object]],
                                   apply_one: Callable[[str], bool]) -> None:
        """Execute only the pinned migration list against a rehearsed schema sequence.

        ``observe`` must query the selected MySQL instance and return the schema
        hash, migration-ledger hash, and migration names. ``apply_one`` must run
        exactly the named reviewed migration through Laravel. These injected
        callbacks are the narrow integration seam; this coordinator enforces
        the durable, restart-safe ordering and never supplies SQL or DB targets.
        """
        state = self._ensure_open()
        _require(state["state"] in {"FENCES_CLOSED", "DBA_HANDOFF_REQUIRED", "MIGRATING", "MIGRATIONS_VERIFIED"},
                 "migration_state_invalid")
        trigger_names = tuple(item[0] for item in PHASE2B_MIGRATIONS)
        trigger_positions = [self.identity.migrations.index(name) for name in trigger_names
                             if name in self.identity.migrations]
        _require(not trigger_positions or (len(trigger_positions) == 2
                 and trigger_positions[1] == trigger_positions[0] + 1
                 and self.identity.migrations[trigger_positions[0]:trigger_positions[0] + 2] == trigger_names),
                 "phase2b_trigger_migration_pair_invalid")
        _require(set(expected_after) == set(self.identity.migrations),
                 "migration_rehearsal_set_mismatch")
        for name in self.identity.migrations:
            expected = expected_after[name]
            _require(isinstance(expected, Mapping)
                     and set(expected) == {"schema_sha256", "ledger_sha256", "data_sha256"}
                     and all(_hash(expected.get(key)) for key in expected),
                     "migration_rehearsal_evidence_invalid")
        if state["state"] == "MIGRATIONS_VERIFIED":
            _require(state["migration_cursor"] == len(self.identity.migrations),
                     "migration_cursor_invalid")
            if not self.identity.migrations:
                expected = state["evidence"]["MIGRATIONS_VERIFIED"].get("unchanged_database", {})
                current = observe()
                _require(isinstance(current, Mapping) and all(
                    _hash(expected.get(key)) and current.get(key) == expected[key]
                    for key in ("schema_sha256", "ledger_sha256", "data_sha256")),
                    "empty_migration_database_changed")
            return

        if not self.identity.migrations:
            _require(state["state"] == "FENCES_CLOSED", "empty_migration_state_invalid")
            checkpoint = state["evidence"].get("RESTORE_REHEARSAL_VERIFIED", {})
            current = observe()
            keys = ("schema_sha256", "ledger_sha256", "data_sha256")
            _require(isinstance(current, Mapping)
                     and all(_hash(current.get(key))
                             and current[key] == checkpoint.get("target_" + key)
                             and current[key] == checkpoint.get("restored_" + key)
                             for key in keys), "empty_migration_database_changed")
            # No apply_one call, no fabricated migration row. Bind the durable
            # checkpoint to the real restore receipt and unchanged target.
            updated = dict(state)
            updated["state"] = "MIGRATIONS_VERIFIED"
            proof = hashlib.sha256(json.dumps({
                "restore_receipt_sha256": checkpoint.get("restore_receipt_sha256"),
                "unchanged": {key: current[key] for key in keys},
            }, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()
            updated["evidence"] = {**state["evidence"], "MIGRATIONS_VERIFIED": {
                "migration_receipt_sha256": proof,
                "unchanged_database": {key: current[key] for key in keys}}}
            self._persist(updated)
            return

        while state["migration_cursor"] < len(self.identity.migrations):
            cursor = state["migration_cursor"]
            name = self.identity.migrations[cursor]
            if self.identity.migrations[cursor:cursor + len(trigger_names)] == trigger_names:
                self.pause_for_dba_handoff(expected_after=expected_after, observe=observe)
                raise TransactionRefused("phase2b_dba_handoff_required")
            after_expected = expected_after[name]
            if state["state"] == "MIGRATING":
                current = observe()
                _require(isinstance(current, Mapping) and _hash(current.get("schema_sha256"))
                         and _hash(current.get("ledger_sha256"))
                         and _hash(current.get("data_sha256"))
                         and isinstance(current.get("migrations"), (tuple, list)),
                         "migration_observation_invalid")
                recovery = self.reconcile_interrupted_migration(
                    ledger_contains_started_migration=name in current["migrations"],
                    observed_schema_sha256=current["schema_sha256"],
                    observed_ledger_sha256=current["ledger_sha256"],
                    observed_data_sha256=current["data_sha256"],
                    migration_receipt_sha256=self._migration_receipt_hash(
                        name, state["migration_before"], current) if name in current["migrations"] else None,
                )
                if recovery == "MANUAL_RECOVERY_REQUIRED":
                    raise TransactionRefused("manual_migration_recovery_required")
                state = self._ensure_open()
                if recovery == "COMPLETED_FROM_VERIFIED_LEDGER":
                    continue
                # A verified unchanged database permits this one retry on a
                # later explicit invocation; no in-process automatic retry.

            before = observe()
            _require(isinstance(before, Mapping) and _hash(before.get("schema_sha256"))
                     and _hash(before.get("ledger_sha256"))
                     and _hash(before.get("data_sha256"))
                     and isinstance(before.get("migrations"), (tuple, list)),
                     "migration_observation_invalid")
            cursor = state["migration_cursor"]
            if cursor == 0:
                checkpoint = state["evidence"].get("RESTORE_REHEARSAL_VERIFIED")
                _require(isinstance(checkpoint, Mapping), "restore_checkpoint_missing")
                expected_before = {
                    "schema_sha256": checkpoint.get("target_schema_sha256"),
                    "ledger_sha256": checkpoint.get("target_ledger_sha256"),
                    "data_sha256": checkpoint.get("target_data_sha256"),
                }
            else:
                previous_name = self.identity.migrations[cursor - 1]
                expected_before = state["evidence"].get(f"migration:{previous_name}")
                _require(isinstance(expected_before, Mapping), "prior_migration_checkpoint_missing")
            _require(all(before.get(key) == expected_before.get(key)
                         for key in ("schema_sha256", "ledger_sha256", "data_sha256")),
                     "target_changed_since_migration_rehearsal")
            _require(name not in before["migrations"], "migration_already_applied_without_checkpoint")
            self.begin_migration(
                name, observed_schema_sha256=before["schema_sha256"],
                observed_ledger_sha256=before["ledger_sha256"],
                observed_data_sha256=before["data_sha256"],
                expected_schema_sha256=after_expected["schema_sha256"],
                expected_ledger_sha256=after_expected["ledger_sha256"],
                expected_data_sha256=after_expected["data_sha256"],
            )
            try:
                command_passed = apply_one(name) is True
            except Exception:
                command_passed = False
            after = observe()
            _require(isinstance(after, Mapping) and _hash(after.get("schema_sha256"))
                     and _hash(after.get("ledger_sha256"))
                     and _hash(after.get("data_sha256"))
                     and isinstance(after.get("migrations"), (tuple, list)),
                     "migration_observation_invalid")
            if (not command_passed or name not in after["migrations"]
                    or after["schema_sha256"] != after_expected["schema_sha256"]
                    or after["ledger_sha256"] != after_expected["ledger_sha256"]
                    or after["data_sha256"] != after_expected["data_sha256"]):
                recovery = self.reconcile_interrupted_migration(
                    ledger_contains_started_migration=name in after["migrations"],
                    observed_schema_sha256=after["schema_sha256"],
                    observed_ledger_sha256=after["ledger_sha256"],
                    observed_data_sha256=after["data_sha256"],
                    migration_receipt_sha256=self._migration_receipt_hash(name, before, after)
                    if name in after["migrations"] else None,
                )
                if recovery == "MANUAL_RECOVERY_REQUIRED":
                    raise TransactionRefused("manual_migration_recovery_required")
                if recovery == "COMPLETED_FROM_VERIFIED_LEDGER":
                    state = self._ensure_open()
                    continue
                raise TransactionRefused("migration_execution_not_verified")
            self.complete_migration(
                name, observed_schema_sha256=after["schema_sha256"],
                observed_ledger_sha256=after["ledger_sha256"],
                observed_data_sha256=after["data_sha256"],
                migration_receipt_sha256=self._migration_receipt_hash(name, before, after),
            )
            state = self._ensure_open()
        _require(state["state"] == "MIGRATIONS_VERIFIED", "migration_sequence_incomplete")

    def pause_for_dba_handoff(self, *, expected_after: Mapping[str, Mapping[str, str]],
                              observe: Callable[[], Mapping[str, object]]) -> None:
        """Persist a durable pause exactly at the two pinned trigger migrations."""
        state = self._ensure_open()
        pair = tuple(item[0] for item in PHASE2B_MIGRATIONS)
        cursor = state["migration_cursor"]
        _require(state["state"] in {"FENCES_CLOSED", "DBA_HANDOFF_REQUIRED"}
                 and self.identity.migrations[cursor:cursor + 2] == pair,
                 "phase2b_dba_pause_not_at_trigger_boundary")
        if state["state"] == "DBA_HANDOFF_REQUIRED":
            _require(state["evidence"].get("DBA_HANDOFF_REQUIRED", {}).get("migration_cursor") == cursor,
                     "phase2b_dba_pause_journal_mismatch")
            return
        before = observe()
        _require(isinstance(before, Mapping) and _valid_fingerprint(before),
                 "phase2b_dba_pause_observation_invalid")
        if cursor == 0:
            restore = state["evidence"].get("RESTORE_REHEARSAL_VERIFIED", {})
            expected_before = {key: restore.get("target_" + key.removesuffix("_sha256") + "_sha256")
                               for key in ("schema_sha256", "ledger_sha256", "data_sha256")}
        else:
            previous = self.identity.migrations[cursor - 1]
            expected_before = state["evidence"].get(f"migration:{previous}", {})
        _require(all(before.get(key) == expected_before.get(key)
                     for key in ("schema_sha256", "ledger_sha256", "data_sha256"))
                 and all(name not in before["migrations"] for name in pair),
                 "phase2b_dba_pause_target_mismatch")
        final_expected = expected_after.get(pair[-1])
        _require(isinstance(final_expected, Mapping) and set(final_expected) == {
            "schema_sha256", "ledger_sha256", "data_sha256",
        } and all(_hash(final_expected.get(key)) for key in final_expected),
                 "phase2b_dba_rehearsal_checkpoint_missing")
        updated = dict(state)
        updated["state"] = "DBA_HANDOFF_REQUIRED"
        updated["evidence"] = {**state["evidence"], "DBA_HANDOFF_REQUIRED": {
            "migration_cursor": cursor,
            "before": {key: before[key] for key in ("schema_sha256", "ledger_sha256", "data_sha256")},
            "expected_after": dict(final_expected),
            "migration_expected_after": [dict(expected_after[name]) for name, _digest in PHASE2B_MIGRATIONS],
            "ledger_before": list(before["migrations"]),
        }}
        self._persist(updated)

    def resume_dba_handoff(self, *, receipt: object,
                           observed: Mapping[str, object], trigger_inventory: object,
                           source_sha256: str, expected_definer: str,
                           expected_target_username: str) -> str:
        """Consume one root-authenticated receipt and journal the external migration pair."""
        state = self._ensure_open()
        if state["state"] != "DBA_HANDOFF_REQUIRED":
            verified = state["evidence"].get("DBA_HANDOFF_VERIFIED")
            if isinstance(receipt, dict) and isinstance(verified, dict):
                digest = _dba_receipt_hash(receipt)
                if verified.get("receipt_sha256") == digest:
                    return digest
            raise TransactionRefused("phase2b_dba_pause_missing")
        checkpoint = state["evidence"].get("DBA_HANDOFF_REQUIRED")
        _require(isinstance(checkpoint, Mapping), "phase2b_dba_pause_journal_invalid")
        if not isinstance(receipt, dict):
            raise TransactionRefused("phase2b_dba_receipt_missing")
        # The receipt is authenticated by its root-owned, mode-0400 protected
        # handoff file at the backend boundary; a self-hash is only integrity.
        digest = _validate_dba_receipt(
            receipt, identity=self.identity, transaction_id=self.transaction_id,
            source_sha256=source_sha256,
            expected_before={**checkpoint["before"], "migrations": checkpoint["ledger_before"]},
            expected_after={**checkpoint["expected_after"],
                            "migrations": checkpoint["ledger_before"] + [item[0] for item in PHASE2B_MIGRATIONS]},
            expected_checkpoints=checkpoint["migration_expected_after"],
            expected_definer=expected_definer,
            expected_target_username=expected_target_username,
        )
        _require(isinstance(observed, Mapping) and _valid_fingerprint(observed)
                 and all(observed.get(key) == checkpoint["expected_after"].get(key)
                         for key in ("schema_sha256", "ledger_sha256", "data_sha256"))
                 and list(observed["migrations"]) == checkpoint["ledger_before"]
                     + [item[0] for item in PHASE2B_MIGRATIONS],
                 "phase2b_dba_observed_target_mismatch")
        observed_after = {key: observed[key] for key in (
            "schema_sha256", "ledger_sha256", "data_sha256")}
        observed_after["migrations"] = list(observed["migrations"])
        _require(receipt.get("after") == observed_after,
                 "phase2b_dba_receipt_observation_mismatch")
        _require(trigger_inventory == receipt.get("trigger_inventory"),
                 "phase2b_dba_trigger_inventory_observation_mismatch")
        updated = dict(state)
        cursor = state["migration_cursor"]
        for offset, (name, digest_sha) in enumerate(PHASE2B_MIGRATIONS):
            _require(self.identity.migrations[cursor + offset] == name,
                     "phase2b_dba_migration_order_mismatch")
            migration_checkpoint = receipt["migration_checkpoints"][offset]
            updated["evidence"][f"migration:{name}"] = {
                "schema_sha256": migration_checkpoint["schema_sha256"],
                "ledger_sha256": migration_checkpoint["ledger_sha256"],
                "data_sha256": migration_checkpoint["data_sha256"],
                "receipt_sha256": digest,
                "migration_sha256": digest_sha,
            }
        updated["migration_cursor"] = cursor + 2
        updated["state"] = ("MIGRATIONS_VERIFIED"
                             if updated["migration_cursor"] == len(self.identity.migrations)
                             else "FENCES_CLOSED")
        updated["evidence"]["DBA_HANDOFF_VERIFIED"] = {"receipt_sha256": digest}
        if updated["state"] == "MIGRATIONS_VERIFIED":
            updated["evidence"]["MIGRATIONS_VERIFIED"] = {"migration_receipt_sha256": digest}
        updated["evidence"].pop("DBA_HANDOFF_REQUIRED", None)
        self._persist(updated)
        return digest

    def _migration_receipt_hash(self, name: str, before: Mapping[str, object],
                                after: Mapping[str, object]) -> str:
        payload = {
            "transaction_id": self.transaction_id,
            "application_sha": self.identity.application_sha,
            "artifact_sha256": self.identity.artifact_sha256,
            "backup_sha256": self.identity.backup_sha256,
            "mysql_uuid_sha256": self.identity.mysql_uuid_sha256,
            "migration": name,
            "before_schema_sha256": before.get("schema_sha256"),
            "before_ledger_sha256": before.get("ledger_sha256"),
            "after_schema_sha256": after.get("schema_sha256"),
            "after_ledger_sha256": after.get("ledger_sha256"),
            "before_data_sha256": before.get("data_sha256"),
            "after_data_sha256": after.get("data_sha256"),
        }
        return hashlib.sha256(_json_bytes(payload)).hexdigest()


# First-install planning deliberately has its own baseline domain. No migrations
# table, synthetic ledger, application data dump or active release is invented.
BOOTSTRAP_EMPTY_QUERIES = (
    "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE()",
    "SELECT COUNT(*) FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=DATABASE()",
    "SELECT COUNT(*) FROM information_schema.EVENTS WHERE EVENT_SCHEMA=DATABASE()",
    "SELECT COUNT(*) FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA=DATABASE()",
)


def bootstrap_empty_fingerprint(policy: DatabaseExecutionPolicy, *, socket_path: str) -> dict:
    """Independently observe an empty target through the pinned production socket.

    Global metadata visibility is mandatory for the separate verifier. An app
    account seeing no objects is insufficient. This function never mutates SQL.
    Caller must verify socket ownership before and after the observation.
    """
    _require(PROFILE == "production" and DATABASE == "wpcg_prod_main"
             and policy.target_host == "127.0.0.1" and policy.target_port == 3308,
             "bootstrap_target_scope_invalid")
    _require(socket_path == PRODUCTION_DATABASE_SOCKET,
             "bootstrap_target_socket_invalid")
    verifier = policy.credentials.get("bootstrap_verifier")
    target = policy.credentials.get("target")
    _require(isinstance(verifier, dict) and isinstance(target, dict)
             and verifier.get("username") != target.get("username"),
             "bootstrap_independent_verifier_required")
    def query(credential, sql):
        # The empty-target observation is a production-instance operation. It
        # never uses the isolated restore transport, and the restore transport
        # never accepts this socket.
        return _mysql_production_socket_query(credential, socket_path, sql, database=DATABASE,
                                              timeout=15.0, maximum=16384)
    grants = query(verifier, "SHOW GRANTS").decode("ascii", "strict").splitlines()
    _require(not any(grant.startswith("REVOKE ") for grant in grants),
             "bootstrap_verifier_partial_revokes_unsupported")
    privileges = set()
    for grant in grants:
        match = re.fullmatch(r"GRANT ([A-Z_, ]+) ON \*\.\* TO .+", grant)
        if match:
            privileges.update(match[1].split(", "))
    _require({"SELECT", "SHOW_ROUTINE", "TRIGGER", "EVENT"} <= privileges,
             "bootstrap_verifier_metadata_visibility_unproven")
    identities = []
    for credential in (verifier, target):
        raw = query(credential, "SELECT VERSION(),@@server_uuid,DATABASE(),CURRENT_USER(),@@port")
        fields = raw.decode("ascii", "strict").rstrip("\n").split("\t")
        _require(len(fields) == 5 and fields[4] == "3308" and fields[2] == DATABASE
                 and re.fullmatch(r"8\.4\.[0-9]+(?:[-+][A-Za-z0-9._-]+)?", fields[0]) is not None
                 and fields[3] == credential["username"] + "@localhost"
                 and hashlib.sha256(fields[1].encode("ascii")).hexdigest() == policy.target_uuid_sha256,
                 "bootstrap_database_identity_mismatch")
        identities.append(fields[:3])
        for sql in BOOTSTRAP_EMPTY_QUERIES:
            _require(query(credential, sql) == b"0\n", "bootstrap_target_not_empty")
    _require(identities[0] == identities[1], "bootstrap_database_identity_mismatch")
    material = {"kind": "BOOTSTRAP_EMPTY_V1", "database": DATABASE,
                "mysql_uuid_sha256": policy.target_uuid_sha256,
                "objects": {"tables_and_views": 0, "triggers": 0, "events": 0, "routines": 0},
                "prior_ledger": "ABSENT"}
    return {**material, "baseline_sha256": hashlib.sha256(json.dumps(
        material, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()}


def bootstrap_inventory(tree, read_blob=None):
    """Canonical sorted Git inventory used by planning, packaging and verification.

    read_blob(path, git_blob_sha) must return exact Git or candidate bytes. A
    metadata-only result is for callers inspecting paths, never a policy digest.
    """
    result = []
    for path, blob in sorted(tree.items()):
        if not path.startswith("database/migrations/") or path == "database/migrations/.gitignore":
            continue
        _require(re.fullmatch(r"database/migrations/[0-9]{4}_[0-9]{2}_[0-9]{2}_[0-9]{6}_[a-z0-9_]+\.php", path)
                 is not None and re.fullmatch(r"[0-9a-f]{40}", blob) is not None,
                 "bootstrap_migration_inventory_invalid")
        item = {"name": Path(path).stem, "path": path, "git_blob_sha": blob}
        if read_blob is not None:
            raw = read_blob(path, blob)
            _require(isinstance(raw, bytes) and len(raw) <= 4_000_000,
                     "bootstrap_migration_blob_invalid")
            actual = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
            _require(actual == blob, "bootstrap_migration_blob_mismatch")
            item["sha256"] = hashlib.sha256(raw).hexdigest()
        result.append(item)
    _require(0 < len(result) <= 512, "bootstrap_migration_inventory_unbounded")
    return result


def bootstrap_inventory_digest(inventory):
    _require(isinstance(inventory, list) and 0 < len(inventory) <= 512
             and all(set(item) == {"name", "path", "git_blob_sha", "sha256"} for item in inventory),
             "bootstrap_inventory_digest_requires_content")
    return hashlib.sha256(json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()
