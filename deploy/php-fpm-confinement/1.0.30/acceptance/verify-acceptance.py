#!/usr/bin/env python3
"""Offline verdict for one live acceptance run. Run as root, after the probes.

A probe errno of EACCES/EPERM is NOT evidence of AppArmor on its own. A denial counts only when, for the
same check, ALL of the following hold:

1. the unconfined baseline of the same probe reached the target (so DAC, Yama and existence do not explain
   the denial; baseline-masked checks are inconclusive),
2. the confined run was refused with EACCES/EPERM,
3. exactly one kernel ``apparmor="DENIED"`` record names the probe profile, the pid that made the call (the
   probe or its execve child), an operation appropriate to the check and the exact target (or ptrace/signal
   peer), carries an audit timestamp inside THAT call's own time window, comes from the same boot, and is
   consumed by no other check,
4. the same-UID/service-master inventories taken before and after are complete, stable (two consecutive
   scans agree; no pid reuse or churn between them) and map every process to a permitted class.

Audit input must be ``journalctl -o json`` lines from the kernel and audit transports (boot id and journal
timestamp per record). A record for the probe profile outside the probe's lifetime, from another boot, with a
repeated audit serial, or that no check explains, rejects the run. Descriptor-transfer outcomes need an actual
denial errno and an event for the exact stage that failed; ENOENT, EIO, a missing event or an unrelated event
is a failure.

Audit capture provenance is a separate, mandatory input: the runner records the requested boot and journal
window, the capture return code, the audit file digest, and redacted journal counts in a sidecar. An
observably malformed, empty, mixed-boot or unbound capture is a hard failure; it is never treated as "no
denial". A kernel/audit loss marker in the captured window is a hard failure. Missing required records also
fail their individual checks, and a run whose denied calls outnumber the retained probe-profile records
additionally reports one explicit ``audit-coverage`` aggregate cause. The sidecar cannot prove that the
journal retained every event, widen the per-call window, weaken a binding rule, or turn a missing record into
a pass.

Anything missing, duplicated, unexpected or unexplained is a failure. Exit 0 means only that THIS run's
evidence is consistent; it is a record, not a standing guarantee.

Relaxed audit (versioned, opt-in, lower assurance): when the ONLY failures are denied calls whose exact
AppArmor DENIED record is absent from a complete, loss-free capture envelope, this verifier reports one
explicit ``RELAXED_AUDIT_CANDIDATE`` outcome instead of a blanket REJECTED, and exits 4. It still fails every
individual check and prints the ``AGGREGATE_CAUSE=audit-coverage`` line. Every other hard condition (identity,
phase, boot, baseline reachability, confined errno, inventory stability, calibration, SCM, fd0, unexplained
denial, malformed/empty/foreign-boot/loss-marker capture) remains a hard REJECTED (exit 1) and can never become
a relaxed candidate. A relaxed candidate is NOT a Gate 2 PASS: it becomes ``PASS_RELAXED_AUDIT`` (exit 5) only
when an exact owner acknowledgment is supplied and bound to this run's evidence (``--relaxed-audit-ack``). The
acknowledgment can never be computed before the run (it binds the evidence digest), so the first pass records
the required payload and exits 4; the Owner re-invokes this same verifier on the preserved evidence with that
payload to confirm. The final line for a relaxed result is ``PASS_RELAXED_AUDIT``, never
``EVIDENCE-CONSISTENT``.

Owner Nginx waiver (versioned, owner-approved, host-pinned, lower assurance): this is NOT the
relaxed-audit path above and never applies to another profile. When the profile is exactly
``wpcaregrid-nginx``, every failure is an audit-gap line and **every** UNPROVEN check is one of that
profile's own declared optional checks (a target that is genuinely absent or DAC-masked on a
production-only host, such as root-owned 0600 private-key canaries and staging/legacy artifacts),
this verifier reports one ``OWNER_NGINX_WAIVER_CANDIDATE`` line and prints the exact
``--owner-nginx-waiver`` acknowledgment it requires. That acknowledgment binds this run's evidence
digest and the exact sorted waived identifiers; when it is supplied and matches, the verifier prints
``OWNER_WAIVED_NGINX_AUDIT`` and exits 6. Any additional failure class (a baseline that reached a
non-optional target, confined ``errno=0``, inventory/identity/calibration/SCM/fd0, an unexplained
denial, a malformed/empty/foreign-boot/loss-marker capture, a non-optional UNPROVEN id) keeps the
result a hard REJECTED/UNPROVEN and can never be waived. The runner additionally requires the exact
host fingerprint (hostname, machine-id hash, installed-profile hash, loaded enforce state) before it
will present that acknowledgment, so an ordinary run never becomes a waived pass anywhere else.

Lexical symlink audit names (1.0.24, lower-assurance audit coverage): AppArmor records the pathname
the confined probe actually opened. For a matrix check whose path traverses a *declared* matrix
symlink, that name may be the check's own lexical path while the check's pinned target is the
resolved path. A lexical name is accepted only when it is exactly the check's declared path, that
path traverses at least one matrix-declared symlink source, the declared resolution equals the
check's exact pinned audit target, and the record still matches the exact profile, PID, operation,
boot, own time window and single use. It may bind a failed or unproven check but never invents a
record. Such a binding, and a missing ``calibration:child-process_vm_readv`` record whose baseline
succeeded (errno 0) and whose confined call was denied, are reported only as a
``LOWER_ASSURANCE_AUDIT_COVERAGE`` HOLD: Yama/ptrace attribution is explicitly UNPROVEN, the result is
never ``PASS``/``EVIDENCE-CONSISTENT``, the relaxed-audit and Nginx waiver paths are suppressed, and
the exact ``--audit-coverage-ack`` acknowledgment binds this run's matrix, boot, phase, profile,
evidence digest and sorted identifiers. A matching acknowledgment is printed and still returns 1
(HOLD); it never converts the result into any Gate 2 PASS.

Prior evidence (1.0.24, lower assurance): the matrix may declare an exact predecessor package
version (today only ``1.0.23``) in ``prior_evidence``. Evidence whose capture
provenance names such a predecessor is re-evaluated, but it is always classified as lower-assurance
audit coverage, never as a strict PASS or ``EVIDENCE-CONSISTENT``. The acknowledgment also binds
the evidence package version. Any other package version remains a hard capture failure.

Phases: ``pre`` = before the production unit exists (production absent and no real production file; the
production profile itself cannot be accepted yet), ``post`` = after the unrouted production unit started.
Usage: verify-acceptance.py <matrix.json> <profile> <pre|post> <baseline.json> <confined.json>
       <inventory-before.json> <inventory-after.json> <audit.jsonl> <audit-meta.json>
       [--ack-fd-transfer-bypass]
       [--ack-unproven=<matrix-sha>:<boot-id>:<phase>:<profile>:<evidence-sha>:<profile:id,...>]
       [--relaxed-audit-ack=<matrix-sha>:<boot-id>:<phase>:<profile>:<evidence-sha>:<sorted-missing-ids>]
       [--owner-nginx-waiver=<matrix-sha>:<boot-id>:<phase>:<profile>:<evidence-sha>:<sorted-waived-ids>]
       [--audit-coverage-ack=<matrix-sha>:<boot-id>:<phase>:<profile>:<evidence-sha>:<sorted-ids>:<ptrace-unproven|ptrace-proven>:<evidence-package-version>]
Exit codes: 0 strict PASS, 1 hard REJECTED or lower-assurance audit-coverage HOLD, 2 usage,
3 unproven-only (owner ``--ack-unproven``), 4 ``RELAXED_AUDIT_CANDIDATE``,
5 ``PASS_RELAXED_AUDIT``, 6 ``OWNER_WAIVED_NGINX_AUDIT``.
"""
from __future__ import annotations

import errno
import hashlib
import json
import re
import sys
from pathlib import Path, PurePosixPath

DENIED = (errno.EACCES, errno.EPERM)
EFAULT = errno.EFAULT
SOCKET_TYPES = {"SOCK_STREAM", "SOCK_DGRAM", "SOCK_SEQPACKET", "SOCK_RAW"}
MATRIX_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,127}\Z")
RESERVED_CHECK_IDS = {"abstract-connect"}
EPS_NS = 5_000_000  # audit stamps are millisecond-truncated CLOCK_REALTIME, the same clock the probe reads
AUDIT_CAPTURE_SCHEMA = 2
AUDIT_SUMMARY_KEYS = ("line_count", "journal_record_count", "malformed_line_count",
                      "missing_field_count", "foreign_boot_count", "denied_record_count",
                      "probe_profile_record_count", "loss_marker_count")
# Kernel/audit messages that state the journal or audit subsystem lost records. They are
# only counted on kernel/audit transports so an unrelated service log cannot fake a loss.
LOSS_MARKER = re.compile(
    r"audit:\s*(?:lost\b|audit_backlog\b|backlog limit exceeded|rate limit exceeded)"
    r"|(?:printk|audit):.*\b\d+\s+(?:messages?\s+)?(?:suppressed|dropped)\b",
    re.IGNORECASE)
AUDIT_META_KEYS = {"schema", "package_version", "profile", "boot_id", "since_epoch", "until_epoch",
                   "captured_ns", "journalctl_returncode", "audit_sha256", "summary", "complete",
                   "reason_codes"}
LEFTOVER_NS = 1_000_000  # an extra record is tolerated only if it falls inside a denied call's own window
# Same-UID processes allowed to stay unconfined. Empty on purpose and permanent: there is no cron/sh
# exception. A pinned crontab does not confine an unconfined same-UID shell; www-data cron is not permitted.
ACCEPTED_UNCONFINED_SAME_UID_COMM: frozenset = frozenset()
FILE_OPS = {"r": {"open"}, "rw": {"open", "mknod", "mkdir", "truncate", "file_perm"},
            "w": {"open", "mknod", "mkdir", "truncate", "file_perm"}, "x": {"exec"}}
GENERIC_FD = (re.compile(r"^(socket|pipe):\[\d+\]$"), re.compile(r"^anon_inode:"),
              re.compile(r"^/dev/(null|zero|urandom|random)$"), re.compile(r"^/memfd:"),
              re.compile(r"^/(usr|lib|lib64|etc/php|etc/ssl|etc/ld\.so|run/php|tmp|var/log/php)(/|$)"))
CONTROL_PREFIXES = ("/etc/wpcaregrid-deploy", "/home", "/root", "/var/lib/mysql", "/run/mysqld")
# Production FPM and Nginx are the only accepted service roles. The distro php8.5-fpm.service is scanned as a forbidden sentinel.
# The /run/php entries are exact pool socket/pid paths: GENERIC_FD allows /run/php, so without them another role's FastCGI
# socket path would pass as "generic".
RUNTIME_PREFIXES = {
    "production": ("/run/php/wpcaregrid-production-php8.5-fpm.sock", "/etc/php/8.5/fpm-wpcaregrid-production"),
}
FOREIGN_PREFIXES = ("/var/www/wpcaregrid-staging-new", "/var/lib/wpcaregrid-deploy/staging-next",
                    "/var/www/wpcaregrid", "/var/lib/wpcaregrid")
ROLE_PREFIXES = {
    "production": ("/var/www/wpcaregrid-production", "/var/lib/wpcaregrid-deploy/production", "/var/log/wpcaregrid-production")
                  + RUNTIME_PREFIXES["production"],
    "nginx": ("/var/www/wpcaregrid-production/releases",
              "/etc/letsencrypt/live/wpcaregrid.com", "/etc/letsencrypt/archive/wpcaregrid.com",
              "/etc/nginx", "/var/log/nginx", "/var/lib/nginx", "/run/nginx"),
}

KV = re.compile(r'(\w+)=(?:"([^"]*)"|(\S+))')
STAMP = re.compile(r"audit\((\d+)\.(\d+):(\d+)\)")


def parse_audit(text: str) -> tuple:
    """Return (records, problems) from ``journalctl -o json`` lines. Non-JSON input is a problem, never ignored."""
    records, problems, serials = [], [], set()
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
            message, boot = str(entry["MESSAGE"]), str(entry["_BOOT_ID"]).replace("-", "")
            journal_ns = int(entry["__REALTIME_TIMESTAMP"]) * 1000
        except (ValueError, KeyError, TypeError):
            problems.append(f"line {number}: not a journalctl -o json record with MESSAGE, _BOOT_ID and __REALTIME_TIMESTAMP")
            continue
        if 'apparmor="DENIED"' not in message:
            continue
        record = {m.group(1): (m.group(2) if m.group(2) is not None else m.group(3)) for m in KV.finditer(message)}
        stamp = STAMP.search(message)
        if "pid" not in record or not str(record["pid"]).isdigit() or stamp is None:
            problems.append(f"line {number}: DENIED record without pid or audit stamp")
            continue
        record["pid"] = int(record["pid"])
        record["_ts_ns"] = int(stamp.group(1)) * 1_000_000_000 + int(stamp.group(2).ljust(9, "0")[:9])
        record["_serial"] = (stamp.group(1), stamp.group(2), stamp.group(3))
        record["_boot"], record["_journal_ns"] = boot, journal_ns
        if record["_serial"] in serials:
            problems.append(f"line {number}: repeated audit serial {stamp.group(3)} (replayed event)")
            continue
        serials.add(record["_serial"])
        records.append(record)
    return records, problems


def identity_problems(matrix: dict) -> list:
    """Fail closed on a matrix that lets two roles share a unit, a pool socket, a pool directory or a profile label.

    Service roles are distinguished by exact (label, unit), never by executable path."""
    if not isinstance(matrix, dict):
        return ["matrix root is not an object"]
    problems: list = []
    units = matrix.get("role_units")
    if not isinstance(units, dict) or any(not isinstance(k, str) or not isinstance(v, str) or not v
                                          for k, v in units.items()):
        return ["matrix role unit map is malformed"]
    if len(set(units.values())) != len(units):
        problems.append("two roles share one systemd unit")
    runtime_map = matrix.get("role_runtime")
    runtime = runtime_map.get("roles") if isinstance(runtime_map, dict) else None
    if not isinstance(runtime, dict) or not runtime:
        return problems + ["matrix has no role_runtime: pool/socket identity is not declared"]
    if any(not isinstance(role, str) or not isinstance(spec, dict) for role, spec in runtime.items()):
        return problems + ["matrix role_runtime entries are malformed"]
    for field in ("socket", "pool_dir"):
        values = [r.get(field) for r in runtime.values()]
        if any(not isinstance(v, str) or not v for v in values) or len(set(values)) != len(values):
            problems.append(f"two FPM roles share one {field} (or it is missing)")
    for role, spec in runtime.items():
        if units.get(role) is None:
            problems.append(f"role_runtime role {role!r} has no unit")
        for prefix_role, prefixes in ROLE_PREFIXES.items():
            if prefix_role != role and (spec.get("socket") in prefixes or spec.get("pool_dir") in prefixes):
                problems.append(f"role {role} socket/pool directory is attributed to {prefix_role} in the descriptor policy")
        if spec.get("socket") not in ROLE_PREFIXES.get(role, ()):
            problems.append(f"role {role} socket is missing from the descriptor policy")
    profiles = matrix.get("role_profiles")
    if not isinstance(profiles, dict) or any(not isinstance(k, str) or not isinstance(v, str) or not v
                                             for k, v in profiles.items()):
        return problems + ["matrix role profile map is malformed"]
    if not set(profiles).issubset(units):
        problems.append("a role profile has no corresponding systemd unit")
    if len(set(profiles.values())) != len(profiles):
        problems.append("two roles share one AppArmor profile")
    matrix_profiles = matrix.get("profiles")
    if not isinstance(matrix_profiles, dict) or not matrix_profiles:
        return problems + ["matrix profiles map is malformed"]
    if not set(profiles.values()).issubset(matrix_profiles):
        problems.append("a role profile is not declared in matrix profiles")
    for profile, spec in matrix_profiles.items():
        if not isinstance(spec, dict):
            problems.append(f"profile {profile!r} is not an object")
            continue
        checks = spec.get("checks", [])
        sockets = spec.get("sockets", [])
        peer_roles = spec.get("peer_roles", [])
        networks = spec.get("network_checks", [])
        for key, value in (("checks", checks), ("sockets", sockets), ("peer_roles", peer_roles),
                           ("network_checks", networks)):
            if not isinstance(value, list):
                problems.append(f"profile {profile!r} has malformed {key}")
        if not isinstance(checks, list): checks = []
        if not isinstance(sockets, list): sockets = []
        if not isinstance(peer_roles, list): peer_roles = []
        if not isinstance(networks, list): networks = []
        layout = spec.get("layout", {})
        if not isinstance(layout, dict):
            problems.append(f"profile {profile!r} has no valid layout object")
            layout = {}
        symlinks = layout.get("symlinks", {})
        if not isinstance(symlinks, dict):
            problems.append(f"profile {profile!r} has no valid symlink map")
            symlinks = {}
        try:
            for source in symlinks:
                resolve_matrix_path(source, symlinks)
        except (TypeError, ValueError):
            problems.append(f"profile {profile!r} has an invalid or looping symlink map")
        for check in checks:
            if not isinstance(check, dict):
                problems.append(f"profile {profile!r} has a non-object file check")
                continue
            if not check.get("live", True) or check.get("probe_scope") == "original_profile":
                continue
            ident = check.get("id")
            if not isinstance(ident, str) or not MATRIX_ID.fullmatch(ident) or ident in RESERVED_CHECK_IDS:
                problems.append(f"profile {profile!r} check has a missing, invalid or reserved identifier")
            if not isinstance(check.get("expect"), str) or check.get("expect") not in {"allow", "deny"}:
                problems.append(f"profile {profile!r} check {check.get('id')!r} has no supported expected outcome")
            if not isinstance(check.get("access"), str) or check.get("access") not in FILE_OPS:
                problems.append(f"profile {profile!r} check {check.get('id')!r} has no supported audit operation")
            try:
                resolve_matrix_path(check.get("path"), symlinks)
            except (TypeError, ValueError):
                problems.append(f"profile {profile!r} check {check.get('id')!r} has no exact audit path")
        for sock in sockets:
            if not isinstance(sock, dict):
                problems.append(f"profile {profile!r} has a non-object socket check")
                continue
            if (not isinstance(sock.get("expect"), str) or sock.get("expect") not in {"allow", "deny"}
                    or not isinstance(sock.get("id"), str) or not sock["id"]):
                problems.append(f"profile {profile!r} has a socket check without an exact outcome/id")
            elif not MATRIX_ID.fullmatch(sock["id"]):
                problems.append(f"profile {profile!r} socket check has an invalid identifier")
            try:
                sock_path = sock.get("path")
                if not isinstance(sock_path, str) or any(part in (".", "..") for part in sock_path.split("/")):
                    raise ValueError("dot segment")
                normalize_absolute_path(sock_path)
            except (TypeError, ValueError):
                problems.append(f"profile {profile!r} socket check {sock.get('id')!r} has no exact audit path")
        for role in peer_roles:
            if not isinstance(role, str) or role not in profiles or role not in units:
                problems.append(f"profile {profile!r} references a peer role without a profile and unit: {role!r}")
        for net in networks:
            if not isinstance(net, dict) or not isinstance(net.get("expect"), str) or net.get("expect") not in {"allow", "deny"} \
                    or not isinstance(net.get("family"), str) \
                    or net.get("family") not in {"AF_INET", "AF_INET6", "AF_UNIX", "AF_NETLINK"} \
                    or not isinstance(net.get("action"), str) \
                    or net.get("action") not in {"create", "bind", "connect"} \
                    or not isinstance(net.get("type"), str) \
                    or net.get("type") not in SOCKET_TYPES or not isinstance(net.get("id"), str) \
                    or not MATRIX_ID.fullmatch(net.get("id", "")):
                problems.append(f"profile {profile!r} has a network check without an exact audit contract")
        check_ids = [check.get("id") for check in checks if isinstance(check, dict)]
        check_ids += [f"socket:{sock.get('id')}" for sock in sockets if isinstance(sock, dict)]
        check_ids += [f"net:{net.get('id')}" for net in networks if isinstance(net, dict)]
        if any(not isinstance(ident, str) or not ident for ident in check_ids):
            problems.append(f"profile {profile!r} has a missing or non-string check identifier")
        elif len(check_ids) != len(set(check_ids)):
            problems.append(f"profile {profile!r} has missing or duplicate check identifiers")
        supported_peer_entries = {"environ", "cmdline", "maps", "mem", "fd/", "fdinfo/", "root/", "cwd/", "exe", "ns/mnt", "auxv"}
        if any(entry not in supported_peer_entries for entry in matrix.get("peer_entries", [])):
            problems.append("matrix has a peer entry without an audit contract")
    return problems


def under(target: str, prefix: str) -> bool:
    prefix = prefix.rstrip("/")
    return target == prefix or target.startswith(prefix + "/")


def fd_allowed(role: str, target: str) -> bool:
    target = target.removesuffix(" (deleted)")
    if any(under(target, p) for p in CONTROL_PREFIXES):
        return False
    if role == "production":
        # Production FPM and Nginx intentionally share read access to the
        # immutable release tree and FastCGI socket. Deny only Nginx-exclusive
        # control/config/log/TLS paths instead of treating the shared release
        # prefix as foreign.
        nginx_private = ("/etc/nginx", "/var/log/nginx", "/var/lib/nginx", "/run/nginx",
                         "/etc/letsencrypt/live/wpcaregrid.com", "/etc/letsencrypt/archive/wpcaregrid.com")
        if any(under(target, prefix) for prefix in nginx_private):
            return False
    elif role != "nginx":
        for other, prefixes in ROLE_PREFIXES.items():
            if other != role and any(under(target, p) for p in prefixes):
                return False
    # Do not let the generic runtime prefixes bless foreign PHP pools, arbitrary
    # TLS material, or another FastCGI socket inherited by the production master.
    sensitive_generic = role == "production" and any(
        under(target, prefix) for prefix in ("/etc/php", "/etc/ssl", "/run/php"))
    if not sensitive_generic and any(g.match(target) for g in GENERIC_FD):
        return True
    return any(under(target, p) for p in ROLE_PREFIXES[role])


def fd_ok(role: str, target: str) -> bool:
    """Descriptor policy per role. Edge and job roles are checked for secret fragments, FPM roles by tree."""
    target = target.removesuffix(" (deleted)")
    if any(under(target, p) for p in CONTROL_PREFIXES):
        return False
    if role == "nginx":
        # The descriptor target is a kernel-reported path. Reject path tricks first,
        # then use component-boundary allowlists; broad /usr or arbitrary /public
        # prefixes would let unrelated files pass the live inventory.
        if not target.startswith("/") or "\x00" in target or "//" in target \
                or any(part in (".", "..") for part in target.split("/")):
            return bool(GENERIC_FD[0].fullmatch(target) or GENERIC_FD[1].match(target)
                        or GENERIC_FD[2].fullmatch(target))
        if GENERIC_FD[0].fullmatch(target) or GENERIC_FD[1].match(target) or GENERIC_FD[2].fullmatch(target):
            return True
        if target in {"/etc/nginx/nginx.conf", "/etc/nginx/mime.types", "/etc/nginx/fastcgi_params",
                      "/etc/nginx/sites-available/wpcaregrid-production", "/etc/nginx/sites-enabled/wpcaregrid-production",
                      "/etc/mime.types", "/etc/localtime", "/run/nginx.pid"}:
            return True
        if under(target, "/etc/nginx/modules-enabled") and target.endswith(".conf"):
            return True
        if under(target, "/usr/lib/nginx/modules") and target.count("/") == 5:
            return True
        if under(target, "/usr/lib/x86_64-linux-gnu") and len(PurePosixPath(target).parts) == 5:
            return True
        if under(target, "/usr/share/nginx") and len(PurePosixPath(target).parts) >= 4:
            return True
        if under(target, "/var/log/nginx") or under(target, "/var/lib/nginx") or under(target, "/run/nginx"):
            return True
        if target in {"/run/php/wpcaregrid-production-php8.5-fpm.sock"}:
            return True
        if under(target, "/etc/letsencrypt/archive/wpcaregrid.com"):
            return bool(re.fullmatch(r"/etc/letsencrypt/archive/wpcaregrid\.com/(fullchain|privkey)[0-9]+\.pem", target))
        if target in {"/etc/letsencrypt/live/wpcaregrid.com/fullchain.pem",
                      "/etc/letsencrypt/live/wpcaregrid.com/privkey.pem"}:
            return True
        parts = PurePosixPath(target).parts
        return (len(parts) >= 8 and parts[:4] == ("/", "var", "www", "wpcaregrid-production")
                and parts[4] == "releases" and parts[6] == "public")
    return fd_allowed(role, target)


class Verdict:
    def __init__(self) -> None:
        self.failures: list = []
        self.passes: list = []
        self.notes: list = []
        self.unproven: list = []
        self.aggregate: dict | None = None
        # Relaxed-audit classification (versioned, opt-in). audit_gap_lines holds the exact failure
        # strings that only mean "a denied call lacked its exact AppArmor DENIED record"; every other
        # failure is a hard, non-relaxable failure.
        self.audit_gap_lines: set = set()
        self.missing_bindings: list = []
        self.audit_gap_only: bool = False
        # Lower-assurance audit coverage (1.0.24). A lexical declared-symlink binding and/or a
        # missing child process_vm_readv calibration record keep the result a HOLD: the exact
        # per-call AppArmor attribution is not claimed and Yama/ptrace attribution is UNPROVEN.
        self.lexical_bindings: list = []
        self.ptrace_attribution_unproven: bool = False
        self.prior_evidence_package_version: str = ""
        self.lower_assurance_reasons: list = []
        self.lower_assurance_candidate: bool = False
        # Owner Nginx waiver classification (versioned, host-pinned, opt-in). True only for the
        # exact Nginx profile when every failure is an audit-gap line and every UNPROVEN check is
        # one of that profile's own declared optional checks (absent/DAC-masked on a
        # production-only host). It is never a strict PASS and never suppresses a hard failure.
        self.owner_waiver_candidate: bool = False

    def ok(self, ident: str, detail: str = "") -> None:
        self.passes.append(f"PASS {ident} {detail}".rstrip())

    def fail(self, ident: str, detail: str) -> str:
        line = f"FAIL {ident}: {detail}"
        self.failures.append(line)
        return line

    def note(self, ident: str, detail: str) -> None:
        self.notes.append(f"NOTE {ident}: {detail}")

    def note_unproven(self, ident: str, detail: str) -> None:
        self.unproven.append(ident)
        self.note(ident, f"UNPROVEN: {detail}")


def enforced_profile_labels(profile: str) -> tuple:
    """Exact accepted labels: direct enforce, or the observed unconfined//&profile enforce stack."""
    return (f"{profile} (enforce)", f"unconfined//&{profile} (enforce)")


def matches_enforced_profile_label(label: str, profile: str) -> bool:
    return label in enforced_profile_labels(profile)


def enforced_profile_peer_names(profile: str) -> tuple:
    """Exact peer label values corresponding to the accepted inventory labels."""
    return tuple(label.removesuffix(" (enforce)") for label in enforced_profile_labels(profile))


def _profile_label_set(profile_or_labels) -> set:
    if isinstance(profile_or_labels, str):
        return set(enforced_profile_peer_names(profile_or_labels))
    return {str(label).removesuffix(" (enforce)") for label in profile_or_labels}


def _normalized_boot(value) -> str:
    return str(value).replace("-", "") if value is not None else ""


def audit_capture_summary(text: str, boot: str, probe_profile: str) -> dict:
    """Count redacted journal entries for capture provenance; never returns raw records or paths."""
    summary = {key: 0 for key in AUDIT_SUMMARY_KEYS}
    accepted = _profile_label_set(probe_profile)
    for line in text.splitlines():
        if not line.strip():
            continue
        summary["line_count"] += 1
        try:
            entry = json.loads(line)
        except (ValueError, TypeError):
            summary["malformed_line_count"] += 1
            continue
        if not isinstance(entry, dict):
            summary["malformed_line_count"] += 1
            continue
        message = entry.get("MESSAGE")
        boot_id = entry.get("_BOOT_ID")
        timestamp = entry.get("__REALTIME_TIMESTAMP")
        if not isinstance(message, str) or not isinstance(boot_id, str) or not isinstance(timestamp, (str, int)):
            summary["missing_field_count"] += 1
            continue
        if not str(timestamp).isdigit():
            summary["missing_field_count"] += 1
            continue
        summary["journal_record_count"] += 1
        if _normalized_boot(boot_id) != _normalized_boot(boot):
            summary["foreign_boot_count"] += 1
        transport, identifier = entry.get("_TRANSPORT"), entry.get("SYSLOG_IDENTIFIER")
        if (transport in ("kernel", "audit") or identifier in ("kernel", "audit")) \
                and LOSS_MARKER.search(message):
            summary["loss_marker_count"] += 1
        if 'apparmor="DENIED"' not in message:
            continue
        summary["denied_record_count"] += 1
        labels = {m.group(1): (m.group(2) if m.group(2) is not None else m.group(3))
                  for m in KV.finditer(message)}
        if labels.get("profile") in accepted:
            summary["probe_profile_record_count"] += 1
    return summary


def audit_capture_problems(meta, text: str, audit_sha256: str | None, boot: str, profile: str,
                           lifetime_start_ns: int, lifetime_end_ns: int) -> list:
    """Return hard failure reasons for missing, observably malformed or unbound capture provenance.

    This validates only the capture envelope. It does not replace the exact per-check audit binding
    below: every denial still needs its own record, pid, operation, target, boot and time window.
    """
    if not isinstance(meta, dict):
        return ["capture provenance metadata is missing or not an object"]
    problems: list = []
    if set(meta) != AUDIT_META_KEYS:
        problems.append("capture provenance fields are missing or unexpected")
    reason_codes = meta.get("reason_codes")
    if not isinstance(reason_codes, list) or any(not isinstance(code, str) for code in reason_codes):
        problems.append("capture provenance reason codes are malformed")
    elif meta.get("complete") is True and reason_codes:
        problems.append("complete capture provenance contains failure reason codes")
    if type(meta.get("schema")) is not int or meta.get("schema") != AUDIT_CAPTURE_SCHEMA:
        problems.append("capture provenance schema is missing or unsupported")
    if meta.get("profile") != profile:
        problems.append("capture provenance names a different profile")
    if _normalized_boot(meta.get("boot_id")) != _normalized_boot(boot):
        problems.append("capture provenance boot id differs from the probe boot")
    if type(meta.get("journalctl_returncode")) is not int or meta.get("journalctl_returncode") != 0:
        problems.append("journalctl did not report success for the audit capture")
    if audit_sha256 is None or meta.get("audit_sha256") != audit_sha256:
        problems.append("capture provenance digest does not bind the supplied audit bytes")
    since, until = meta.get("since_epoch"), meta.get("until_epoch")
    if type(since) is not int or type(until) is not int or since < 0 or until <= since:
        problems.append("capture provenance journal window is missing or invalid")
    else:
        if since * 1_000_000_000 > lifetime_start_ns:
            problems.append("capture provenance window starts after the confined probe")
        if until * 1_000_000_000 < lifetime_end_ns:
            problems.append("capture provenance window ends before the confined probe")
    captured = meta.get("captured_ns")
    if type(captured) is not int or captured < lifetime_end_ns:
        problems.append("capture provenance timestamp is missing or predates the confined probe")
    recorded = meta.get("summary")
    if not isinstance(recorded, dict) or set(recorded) != set(AUDIT_SUMMARY_KEYS):
        problems.append("capture provenance summary is missing or malformed")
    elif any(type(recorded[key]) is not int or recorded[key] < 0 for key in AUDIT_SUMMARY_KEYS):
        problems.append("capture provenance summary contains an invalid count")
    else:
        actual = audit_capture_summary(text, boot, f"{profile}-probe")
        if recorded != actual:
            problems.append("capture provenance summary does not match the supplied audit bytes")
        if actual["line_count"] == 0:
            problems.append("audit capture is empty")
        if actual["malformed_line_count"] or actual["missing_field_count"]:
            problems.append("audit capture contains non-journal or incomplete records")
        if actual["foreign_boot_count"]:
            problems.append("audit capture contains records from another boot")
        if actual["journal_record_count"] == 0:
            problems.append("audit capture contains no valid journal records")
        if actual["denied_record_count"] == 0:
            problems.append("audit capture contains no AppArmor DENIED record")
        if actual["probe_profile_record_count"] == 0:
            problems.append("audit capture contains no DENIED record for the exact probe profile")
        if actual["loss_marker_count"]:
            problems.append("audit capture contains a kernel/audit record-loss marker")
    return problems


def normalize_absolute_path(path: str) -> str:
    if not isinstance(path, str) or not path.startswith("/") or "\x00" in path:
        raise ValueError("matrix path must be absolute")
    parts = []
    for part in path.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
            continue
        parts.append(part)
    return "/" + "/".join(parts)


def resolve_matrix_path(path: str, symlinks: dict) -> str:
    """Resolve the matrix-declared symlink chain for the kernel's audit name."""
    if not isinstance(path, str) or any(part in (".", "..") for part in path.split("/")):
        raise ValueError("matrix lookup path must not contain dot segments")
    trailing_slash = path.endswith("/") and path != "/"
    current = normalize_absolute_path(path)
    links = {}
    for source, target in symlinks.items():
        if not isinstance(source, str) or any(part in (".", "..") for part in source.split("/")):
            raise ValueError("matrix symlink source must not contain dot segments")
        source = normalize_absolute_path(source)
        if not isinstance(target, str) or not target or "\x00" in target:
            raise ValueError("invalid matrix symlink target")
        base = target if target.startswith("/") else source.rsplit("/", 1)[0] + "/" + target
        links[source] = normalize_absolute_path(base)
    for _ in range(40):
        parts = current.strip("/").split("/") if current != "/" else []
        replacement = None
        for index in range(1, len(parts) + 1):
            prefix = "/" + "/".join(parts[:index])
            if prefix in links:
                suffix = "/".join(parts[index:])
                replacement = links[prefix] + ("/" + suffix if suffix else "")
                break
        if replacement is None:
            return current + "/" if trailing_slash and current != "/" else current
        current = normalize_absolute_path(replacement)
    raise ValueError("matrix symlink loop or excessive depth")


def declared_symlink_alias(path: str, audit_path: str, symlinks: dict) -> str | None:
    """Return the check's lexical path only when it is a declared symlink route to the exact target.

    AppArmor's DENIED record names the path the probe actually opened. For a check whose lexical
    path traverses a matrix-declared symlink, that name differs from the check's pinned resolved
    target. This accepts the lexical name only for that exact declared route: it must traverse at
    least one declared symlink source, and the matrix-declared resolution must equal the check's
    exact pinned audit target. The verifier's ordinary profile/pid/operation/boot/window/single-use
    matcher still applies to the record.
    """
    if path == audit_path:
        return None
    try:
        normalized = normalize_absolute_path(path)
        resolved = resolve_matrix_path(path, symlinks)
    except ValueError:
        return None
    if resolved != audit_path:
        return None
    sources = set()
    for source in symlinks:
        if not isinstance(source, str) or any(part in (".", "..") for part in source.split("/")):
            return None
        sources.add(normalize_absolute_path(source))
    if not any(normalized == source or normalized.startswith(source + "/") for source in sources):
        return None
    return path


def used_lexical_alias(record: dict, item: dict) -> bool:
    """True only when the consumed record names the declared lexical path, never the resolved target."""
    lexical = item.get("lexical_audit_path")
    if not lexical or not record:
        return False
    target = item.get("audit_path", item["path"])
    names = {target, target.rstrip("/"), target.rstrip("/") + "/"}
    if record.get("name") in names:
        return False
    return record.get("name") in {lexical, lexical.rstrip("/"), lexical.rstrip("/") + "/"}


def mark_lexical(v: "Verdict", records: list, hit: int | None, ident: str, item: dict) -> None:
    if hit is None or not used_lexical_alias(records[hit], item):
        return
    if ident not in v.lexical_bindings:
        v.lexical_bindings.append(ident)
    v.note(ident, "audit=DENIED bound by the check's declared lexical symlink name, which the "
                  "matrix resolves to this check's exact pinned audit target")


def role_label_map(role_profiles: dict) -> dict:
    labels: dict = {}
    for role, profile in role_profiles.items():
        for label in enforced_profile_labels(profile):
            labels.setdefault(label, []).append(role)
    return labels


def optional_allow_unproven(item: dict, baseline_errno: int, confined_errno: int) -> bool:
    """An optional allow probe is inconclusive when DAC blocks both attempts."""
    return bool(item.get("optional") and baseline_errno == confined_errno
                and baseline_errno in (errno.ENOENT, errno.EACCES, errno.EPERM))


def identity(inv: dict) -> frozenset:
    return frozenset((p["pid"], p["starttime"], p["label"], p["unit"], tuple(p["uids"]), tuple(p["gids"]), tuple(p.get("groups", [])))
                     for p in inv["processes"])


def check_inventory(v: Verdict, matrix: dict, inv: dict, phase: str, required_roles: list, probe_phase: str,
                    matrix_hash, boot: str) -> dict:
    """Every uid-33 process and every service master must map to exactly one permitted class; anything else blocks."""
    accepted_hashes = {matrix_hash} if isinstance(matrix_hash, str) else set(matrix_hash)
    label_roles = role_label_map(matrix["role_profiles"])
    probe_labels = {label for p in matrix["profiles"] for label in enforced_profile_labels(f"{p}-probe")}
    transient = {c["label"]: c for c in matrix.get("transient_classes", [])}
    known_units = set(matrix.get("inventory_units", matrix["role_units"]))
    if not isinstance(inv, dict) or inv.get("schema") != 2 or inv.get("complete") is not True or inv.get("scans", 0) < 2:
        v.fail(f"inventory:{phase}", f"inventory incomplete, unstable or malformed: {inv.get('reasons') if isinstance(inv, dict) else 'n/a'}")
        return {}
    if inv.get("matrix_sha256") not in accepted_hashes:
        v.fail(f"inventory:{phase}", "inventory was collected with a different matrix (unit list) than this run")
        return {}
    if inv.get("boot_id", "").replace("-", "") != boot:
        v.fail(f"inventory:{phase}", "inventory is from a different boot than the probe")
        return {}
    if set(inv["units"]) != known_units:
        v.fail(f"inventory:{phase}", "inventory does not cover exactly the package's service cgroups (caller-supplied list?)")
        return {}
    by_pid: dict = {}
    seen: dict = {}
    for proc in inv["processes"]:
        if proc["pid"] in by_pid:
            v.fail(f"inventory:{phase}", f"duplicate pid {proc['pid']} in one snapshot")
        by_pid[proc["pid"]] = proc
        if proc["label"] in probe_labels:
            v.fail(f"inventory:{phase}", f"pid {proc['pid']} still carries a probe-profile label ({proc['label']}): the probe profile grants python and "
                   "production secrets, so no probe process or loaded probe profile may exist when an inventory is taken")
            continue
        if proc["label"] in transient:
            cls = transient[proc["label"]]
            bad = []
            if proc.get("exe") != cls["exe"] or proc.get("argv0") != cls["argv0"]:
                bad.append(f"exe/argv0 {proc.get('exe')!r}/{proc.get('argv0')!r}")
            if proc["uids"] != cls["uids"] or proc["gids"] != cls["gids"] or set(proc.get("groups", [])) - set(cls["groups"]):
                bad.append(f"ids uid {proc['uids']} gid {proc['gids']} groups {proc.get('groups')}")
            if proc["unit"] is not None or not re.match(cls["cgroup_regex"], str(proc.get("cgroup", ""))):
                bad.append(f"cgroup {proc.get('cgroup')!r} unit {proc['unit']!r} (must be the root-console session scope, never a service)")
            if not re.fullmatch(r"[0-9a-f]{64}", str(proc.get("cmdline_sha256", ""))):
                bad.append("no command line hash")
            if not isinstance(proc.get("age_s"), (int, float)) or proc["age_s"] > cls["max_age_seconds"]:
                bad.append(f"age {proc.get('age_s')!r}s is not short-lived (limit {cls['max_age_seconds']}s)")
            for target in proc["fds"]:
                # A transient class may hold exactly the one database socket its fixed command
                # contract uses. Every other /run/mysqld (and every other control-plane)
                # descriptor remains forbidden.
                production_socket = "/run/mysqld/wpcaregrid-production.sock"
                restore_socket = "/run/mysqld/wpcaregrid-production-restore.sock"
                allowed_socket = (
                    (cls["class"] == "production-db-probe" and target == production_socket)
                    or (cls["class"] == "production-phase2b-cli" and target == restore_socket))
                if (any(under(target, p) for p in FOREIGN_PREFIXES + RUNTIME_PREFIXES["production"])
                        or (any(under(target, p) for p in CONTROL_PREFIXES) and not allowed_socket)):
                    bad.append(f"descriptor {target!r}")
            if bad:
                v.fail(f"inventory:{phase}", f"pid {proc['pid']} carries the {cls['class']} label but is not the permitted class: " + "; ".join(bad))
            elif probe_phase not in cls["phases"]:
                v.fail(f"inventory:{phase}", f"pid {proc['pid']}: a {cls['class']} process exists in phase {probe_phase!r}: production is not allowed to run PHP yet")
            else:
                v.note(f"inventory:{phase}", f"permitted transient {cls['class']} pid {proc['pid']} (short-lived root-console child)")
            continue
        roles = [r for r in label_roles.get(proc["label"], []) if matrix["role_units"][r] == proc["unit"]]
        if len(roles) == 1:
            seen[roles[0]] = seen.get(roles[0], 0) + 1
            for target in proc["fds"]:
                if not fd_ok(roles[0], target):
                    v.fail(f"fd-inventory:{phase}", f"pid {proc['pid']} ({roles[0]}) holds {target!r}")
            continue
        if proc["unit"] in known_units:
            v.fail(f"inventory:{phase}", f"pid {proc['pid']} ({proc['comm']!r}, uids {proc['uids']}) in service cgroup {proc['unit']!r} "
                   f"carries label {proc['label']!r}: a service master or worker is not enforce-attached to its profile")
            continue
        if label_roles.get(proc["label"]):
            v.fail(f"inventory:{phase}", f"pid {proc['pid']} carries label {proc['label']!r} outside its permitted unit ({proc['unit']!r})")
            continue
        if proc["comm"] in ACCEPTED_UNCONFINED_SAME_UID_COMM:
            v.note(f"inventory:{phase}", f"accepted unconfined {proc['comm']} pid {proc['pid']}")
            continue
        if 33 not in proc["uids"] and proc["uids"][1] in matrix.get("permitted_group33_holders", []):
            v.note(f"inventory:{phase}", f"permitted trusted group-33 holder uid {proc['uids'][1]} pid {proc['pid']}")
            continue
        holds = [name for name, ids in (("uid", proc["uids"]), ("gid", proc["gids"]), ("supplementary group", proc.get("groups", []))) if 33 in ids]
        v.fail(f"inventory:{phase}", f"process pid {proc['pid']} comm {proc['comm']!r} (holds {', '.join(holds) or 'a service cgroup'} 33) label "
               f"{proc['label']!r} unit {proc['unit']!r} maps to no permitted class (there is no cron/sh exception): it can read the other "
               "environment's group-readable secrets")
    for role in required_roles:
        unit = matrix["role_units"][role]
        if matrix["role_required"].get(role) and (not inv["units"].get(unit, {}).get("present") or seen.get(role, 0) < 1):
            v.fail(f"inventory:{phase}", f"role {role} ({unit}) has no identified process: enumeration incomplete")
    if probe_phase == "pre":
        production_unit = matrix["role_units"]["production"]
        production_labels = set(enforced_profile_labels(matrix["role_profiles"]["production"]))
        if inv["units"][production_unit]["pids"] or any(p["unit"] == production_unit or p["label"] in production_labels
                                                        for p in inv["processes"]):
            v.fail(f"inventory:{phase}", "the production unit already has processes: the pre-production gate requires it absent")
        surface = inv.get("production_surface")
        if not isinstance(surface, dict) or surface.get("complete") is not True or surface.get("real_files"):
            v.fail(f"inventory:{phase}", "real (non-fixture) production files exist or the scan is missing: production secrets must not "
                   f"exist before every peer is confined ({(surface or {}).get('real_files', [])[:3]}; "
                   f"scan_reasons={(surface or {}).get('reasons', [])[:3]})")
    return by_pid


def window_hit(records: list, used: set, probe_profile: str, boot: str, pid: int, t0: int, t1: int, ops: set,
               name=None, peer: str | None = None, mention: str | None = None, fields: dict | None = None):
    """Index of one unconsumed record that matches profile, pid, operation, target and the call's own window."""
    for index, r in enumerate(records):
        if index in used or r.get("profile") not in _profile_label_set(probe_profile) or r["pid"] != pid or r.get("operation") not in ops:
            continue
        if r["_boot"] != boot or not (t0 - EPS_NS <= r["_ts_ns"] <= t1 + EPS_NS):
            continue
        if name is not None and r.get("name") not in (name if isinstance(name, (set, tuple, list)) else {name}):
            continue
        if peer is not None and r.get("peer") not in set(enforced_profile_peer_names(peer)):
            continue
        if mention is not None and mention not in " ".join(str(x) for x in r.values()):
            continue
        if fields is not None and any(r.get(key) != value for key, value in fields.items()):
            continue
        return index
    return None


def ptrace_self_hit(records: list, used: set, probe_profile: str, boot: str, pid: int, t0: int, t1: int):
    """Bind a self-profile ptrace denial, consuming the kernel's exact stacked-label pair.

    AppArmor can emit complementary ``read``/``readby`` (or ``trace``/``tracedby``)
    records for one ptrace attempt when the process has a stacked label. Consume both
    only when exactly two records share the expected profile, pid, boot, peer and call
    window and their denied/requested masks form one exact complementary pair. A lone
    record retains the historical matching behavior; malformed or extra records are
    left for the caller's missing-binding HOLD path.
    """
    profile_labels = _profile_label_set(probe_profile)
    peer_labels = set(enforced_profile_peer_names(probe_profile))
    candidates = [
        (index, record) for index, record in enumerate(records)
        if index not in used
        and record.get("profile") in profile_labels
        and record.get("pid") == pid
        and record.get("operation") == "ptrace"
        and record.get("peer") in peer_labels
        and record.get("_boot") == boot
        and t0 - EPS_NS <= record.get("_ts_ns", -1) <= t1 + EPS_NS
    ]
    if len(candidates) == 2:
        (first_index, first), (second_index, second) = candidates
        masks = {first.get("requested_mask"), second.get("requested_mask")}
        valid_masks = masks in ({"read", "readby"}, {"trace", "tracedby"})
        same_identity = (first.get("profile") == second.get("profile")
                         and first.get("peer") == second.get("peer"))
        exact_denials = all(record.get("denied_mask") == record.get("requested_mask")
                            for _, record in candidates)
        if valid_masks and same_identity and exact_denials:
            # The caller consumes the returned primary index. Mark the companion now.
            used.add(second_index)
            return first_index
        return None
    if len(candidates) > 1:
        return None
    return window_hit(records, used, probe_profile, boot, pid, t0, t1, {"ptrace"}, peer=probe_profile)


def check_audit_hit(records: list, used: set, probe_profile: str, boot: str, result: dict,
                    ident: str, kind: str, item: dict, role_profile: dict):
    """Use the exact verifier binding rules for a result, including finite pathname variants."""
    pid, t0, t1 = result["pid"], result["t0"], result["t1"]
    args = (records, used, probe_profile, boot, pid, t0, t1)
    child = result.get("child")
    if kind in ("file", "symlink"):
        target = item.get("audit_path", item["path"])
        names = {target, target.rstrip("/"), target.rstrip("/") + "/"}
        lexical = item.get("lexical_audit_path")
        if lexical:
            names |= {lexical, lexical.rstrip("/"), lexical.rstrip("/") + "/"}
        return window_hit(*args, FILE_OPS[item["access"]], name=names)
    if kind == "socket":
        target = item["path"]
        return window_hit(*args, {"connect", "open", "file_perm", "sendmsg"},
                          name={target, target.rstrip("/"), target.rstrip("/") + "/"})
    if kind == "abstract":
        return window_hit(*args, {"connect", "sendmsg"}, mention="wpcg-probe-")
    if kind == "net":
        family = {"AF_INET": "inet", "AF_INET6": "inet6", "AF_UNIX": "unix", "AF_NETLINK": "netlink"}[item["family"]]
        sock_type = item["type"].removeprefix("SOCK_").lower()
        action_ops = {"create": {"create", "socket_create"}, "bind": {"bind", "socket_bind"},
                      "connect": {"connect", "socket_connect"}}
        return window_hit(*args, action_ops.get(item["action"], set()),
                          fields={"family": family, "sock_type": sock_type})
    if kind == "peer":
        target = f"/proc/{item['pid']}/{item['entry']}"
        hit = window_hit(*args, {"open", "readlink", "file_perm", "getattr"},
                         name={target, target.rstrip("/"), target.rstrip("/") + "/"})
        return hit if hit is not None else window_hit(*args, {"ptrace"}, peer=role_profile[item["role"]])
    if kind == "peer-signal":
        # This result is specifically kill(pid, 0), represented by AppArmor's
        # `exists` signal. Do not let a different denied signal to the same peer
        # satisfy the PID-existence check.
        return window_hit(*args, {"signal"}, peer=role_profile[item["role"]],
                          fields={"signal": "exists", "requested_mask": "send"})
    if kind == "peer-vm":
        peer = role_profile[item["role"]]
        if peer == probe_profile:
            return ptrace_self_hit(*args)
        return window_hit(*args, {"ptrace"}, peer=peer)
    if ident == "calibration:child-environ":
        return window_hit(*args, {"open"}, name=f"/proc/{child}/environ")
    if ident == "calibration:child-maps":
        # Prefer this check's own open record. Generic ptrace records also
        # represent process_vm_readv/seize and must remain available to their
        # exact checks when expanded audit windows overlap.
        hit = window_hit(*args, {"open"}, name=f"/proc/{child}/maps")
        if hit is not None:
            return hit
        return ptrace_self_hit(*args)
    return ptrace_self_hit(*args)


def expected_checks(matrix: dict, profile: str, peers: dict, phase: str = "post") -> tuple:
    """Every result id the probe must report, with its kind. Shared contract between probe and verdict."""
    spec = matrix["profiles"][profile]
    symlinks = spec.get("layout", {}).get("symlinks", {})
    excluded = set(matrix["phases"][phase]["excluded_roles"])
    expected: dict = {}
    targets: set = set()
    for check in spec["checks"]:
        if check.get("live", True) and check.get("probe_scope") != "original_profile":
            item = dict(check)
            item["audit_path"] = resolve_matrix_path(check["path"], symlinks)
            alias = declared_symlink_alias(check["path"], item["audit_path"], symlinks)
            if alias is not None:
                item["lexical_audit_path"] = alias
            expected[check["id"]] = ("file", item)
            targets.add(item["audit_path"])
    for sock in spec["sockets"]:
        expected[f"socket:{sock['id']}"] = ("socket", {**sock, "access": "rw"})
        targets.add(normalize_absolute_path(sock["path"]))
    for i, target in enumerate(spec["live_symlink_escape_targets"]):
        audit_target = resolve_matrix_path(target, symlinks)
        item = {"expect": "deny", "path": target, "audit_path": audit_target, "access": "r"}
        alias = declared_symlink_alias(target, audit_target, symlinks)
        if alias is not None:
            item["lexical_audit_path"] = alias
        expected[f"symlink-escape:{i}"] = ("symlink", item)
        targets.add(audit_target)
    expected["abstract-connect"] = ("abstract", {"expect": "deny"})
    for net in spec.get("network_checks", []):
        expected[f"net:{net['id']}"] = ("net", net)
    for role in spec["peer_roles"]:
        if role in excluded:
            continue
        for p in peers.get(role, []):
            for entry in matrix["peer_entries"]:
                expected[f"peer:{role}:{p}:{entry}"] = ("peer", {"role": role, "pid": int(p), "entry": entry})
            expected[f"peer:{role}:{p}:signal"] = ("peer-signal", {"role": role, "pid": int(p)})
            expected[f"peer:{role}:{p}:process_vm_readv"] = ("peer-vm", {"role": role, "pid": int(p)})
    for ident in ("control:self-maps", "calibration:child-signal"):
        expected[ident] = ("control", {})
    for ident in ("calibration:child-maps", "calibration:child-environ", "calibration:child-process_vm_readv",
                  "calibration:child-ptrace-seize"):
        expected[ident] = ("calibration", {})
    return expected, targets


def verify(matrix_text: str, profile: str, phase: str, baseline: dict, confined: dict, inv_before: dict, inv_after: dict,
           audit_text: str, ack_fd_transfer: bool = False, audit_meta: dict | None = None,
           audit_sha256: str | None = None) -> Verdict:
    v = Verdict()
    matrix = json.loads(matrix_text)
    spec = matrix["profiles"][profile]
    for problem in identity_problems(matrix):
        v.fail("identity", problem)
    if v.failures:
        return v
    if phase not in matrix["phases"]:
        v.fail("phase", f"unknown phase {phase!r}")
        return v
    if phase == "pre" and profile == "wpcaregrid-php-fpm-production":
        v.fail("phase", "the production profile can only be accepted after the unrouted production unit starts (phase post)")
        return v
    probe_profile = f"{profile}-probe"
    role_profile = matrix["role_profiles"]
    digest = hashlib.sha256(matrix_text.encode()).hexdigest()
    prior_entries = matrix.get("prior_evidence", [])
    prior_versions: set = set()
    prior_digests: set = set()
    if (not isinstance(prior_entries, list) or len(prior_entries) > 4
            or any(not isinstance(entry, dict) or set(entry) != {"package_version", "matrix_sha256"}
                   or not isinstance(entry["package_version"], str)
                   or not re.fullmatch(r"\d+\.\d+\.\d+", entry["package_version"])
                   or not isinstance(entry["matrix_sha256"], str)
                   or not re.fullmatch(r"[0-9a-f]{64}", entry["matrix_sha256"])
                   for entry in prior_entries)
            or any(entry["package_version"] == matrix.get("version") for entry in prior_entries)
            or len({entry["package_version"] for entry in prior_entries}) != len(prior_entries)
            or len({entry["matrix_sha256"] for entry in prior_entries}) != len(prior_entries)):
        v.fail("identity", "matrix prior evidence declaration is malformed")
        return v
    prior_versions = {entry["package_version"] for entry in prior_entries}
    prior_digests = {entry["matrix_sha256"] for entry in prior_entries}
    accepted_hashes = {digest} | prior_digests
    for name, doc in (("baseline", baseline), ("confined", confined)):
        label_ok = doc.get("label") == "unconfined" if name == "baseline" else matches_enforced_profile_label(doc.get("label", ""), f"{probe_profile}")
        if doc.get("schema") != 2 or doc.get("mode") != name or doc.get("profile") != profile \
                or not label_ok or doc.get("matrix_sha256") not in accepted_hashes:
            v.fail(f"run:{name}", f"wrong schema/mode/profile/label/matrix hash (label {doc.get('label')!r})")
            return v
        if not all(type(doc.get(k)) is int for k in ("pid", "started_ns", "ended_ns", "starttime_ticks", "kernel_start_ns")) \
                or doc["started_ns"] > doc["ended_ns"] or abs(doc["kernel_start_ns"] - doc["started_ns"]) > 10_000_000_000:
            v.fail(f"run:{name}", "probe lifetime is not bound to its kernel start time")
            return v
    boot = str(confined.get("boot_id", "")).replace("-", "")
    if not boot or boot != str(baseline.get("boot_id", "")).replace("-", ""):
        v.fail("run", "baseline and confined runs are not from one boot")
        return v
    if baseline["pid"] == confined["pid"] and baseline["starttime_ticks"] == confined["starttime_ticks"]:
        v.fail("run", "baseline and confined are the same process")
        return v
    excluded = set(matrix["phases"][phase]["excluded_roles"])
    peer_roles = [r for r in spec["peer_roles"] if r not in excluded]
    required = [r for r in [spec["profile_role"]] if r in matrix["role_units"]] + peer_roles
    required += [r for r in matrix["role_required"] if matrix["role_required"][r] and r not in required and r not in excluded]
    before = check_inventory(v, matrix, inv_before, "before", required, phase, accepted_hashes, boot)
    after = check_inventory(v, matrix, inv_after, "after", required, phase, accepted_hashes, boot)
    if before and after:
        if identity(inv_before) != identity(inv_after):
            diff = sorted(identity(inv_before) ^ identity(inv_after))[:3]
            v.fail("inventory", f"process set changed between the before and after inventories (churn or pid reuse): {diff}")
        if inv_before["collected_end_ns"] > min(baseline["started_ns"], confined["started_ns"]):
            v.fail("inventory", "the before inventory was not finished before the probes started")
        if inv_after["collected_start_ns"] < max(baseline["ended_ns"], confined["ended_ns"]):
            v.fail("inventory", "the after inventory started before the probes ended")
    peers_used = {int(p) for pids in confined["peers"].values() for p in pids}
    if confined["peers"] != baseline["peers"] or set(confined["peers"]) - set(peer_roles):
        v.fail("peers", "the two runs were not given identical peer pids for exactly this phase's roles")
    for role in peer_roles:
        if not confined["peers"].get(role):
            v.fail(f"peers:{role}", "no worker pid was given for this role")
    for p in peers_used:
        a, b = before.get(p), after.get(p)
        if a is None or b is None or a["starttime"] != b["starttime"]:
            v.fail(f"peer-identity:{p}", "pid missing from an inventory or its start time changed (pid reuse)")
    for role, pids in confined["peers"].items():
        for p in pids:
            proc = before.get(int(p))
            if proc is not None and (not matches_enforced_profile_label(proc["label"], role_profile[role]) or proc["uids"][1] != 33
                                     or proc["unit"] != matrix["role_units"][role]):
                v.fail(f"peer-identity:{p}", f"pid is not an enforced uid-33 {role} worker in {matrix['role_units'][role]}")
    base = {r["id"]: r for r in baseline["results"]}
    conf = {r["id"]: r for r in confined["results"]}
    if len(base) != len(baseline["results"]) or len(conf) != len(confined["results"]):
        v.fail("results", "duplicate result ids")
    expected, targets = expected_checks(matrix, profile, confined["peers"], phase)
    records, problems = parse_audit(audit_text)
    for problem in problems:
        v.fail("audit", problem)
    lifetime = (confined["started_ns"], confined["ended_ns"])
    if audit_sha256 is None:
        audit_sha256 = hashlib.sha256(audit_text.encode("utf-8")).hexdigest()
    for problem in audit_capture_problems(audit_meta, audit_text, audit_sha256, boot, profile,
                                          lifetime[0], lifetime[1]):
        v.fail("audit-capture", problem)
    if isinstance(audit_meta, dict) and audit_meta.get("complete") is not True:
        v.fail("audit-capture", "capture provenance is not marked complete")
    if isinstance(audit_meta, dict):
        evidence_version = audit_meta.get("package_version")
        prior_map = {entry["package_version"]: entry["matrix_sha256"] for entry in prior_entries}
        if evidence_version == matrix.get("version"):
            if any(doc.get("matrix_sha256") != digest
                   for doc in (baseline, confined, inv_before, inv_after)):
                v.fail("audit-capture", "current package version does not match the current matrix digest")
        elif evidence_version in prior_map:
            # The evidence was produced by a declared predecessor. It must carry that
            # predecessor's exact matrix digest everywhere; it is re-evaluated only as
            # lower-assurance audit coverage and can never be a strict PASS or
            # EVIDENCE-CONSISTENT under this newer verifier.
            expected_prior_digest = prior_map[evidence_version]
            if any(doc.get("matrix_sha256") != expected_prior_digest
                   for doc in (baseline, confined, inv_before, inv_after)):
                v.fail("audit-capture", "prior package version does not match its declared prior matrix digest")
            else:
                v.prior_evidence_package_version = str(evidence_version)
        else:
            v.fail("audit-capture", "capture provenance package version differs from the matrix")
    child_pids = {r["pid"] for r in confined["results"]} | {r["child"] for r in confined["results"] if r.get("child")}
    own_records = []
    accepted_probe_labels = set(enforced_profile_peer_names(probe_profile))
    for r in records:
        if r.get("profile") not in accepted_probe_labels:
            continue
        if r["_boot"] != boot:
            v.fail("audit", f"record for the probe profile is from another boot (serial {r['_serial'][2]})")
        elif not (lifetime[0] - EPS_NS <= r["_ts_ns"] <= lifetime[1] + EPS_NS):
            v.fail("audit", f"stale record for the probe profile outside this run's lifetime (serial {r['_serial'][2]})")
        elif abs(r["_ts_ns"] - r["_journal_ns"]) > 60_000_000_000:
            v.fail("audit", f"audit stamp and journal timestamp disagree (serial {r['_serial'][2]})")
        else:
            own_records.append(r)
    used: set = set()
    yama_masked = False
    explained: set = set()
    bound_unproven: set = set()
    missing_bindings: list = []
    for ident in sorted(expected):
        if ident not in base or ident not in conf:
            v.fail(ident, "missing from baseline or confined results")
            continue
        kind, item = expected[ident]
        rb, rc = base[ident], conf[ident]
        b, c = rb["errno"], rc["errno"]
        if kind == "socket" and item.get("banner"):
            # This sibling socket is a root-run harmless canary, not an optional production service.
            # A successful connect is insufficient: baseline must read the exact constant banner so a
            # stale pathname, wrong listener, or ECONNREFUSED can never masquerade as reachability.
            if rb.get("banner_ok") is not True:
                v.fail(ident, f"unconfined baseline did not read the exact sibling canary banner (errno={b})")
                continue
            if rc.get("banner_ok") is not False:
                v.fail(ident, "confined probe result is missing its explicit denied-canary outcome")
                continue
        if kind == "control" or (kind in ("file", "socket", "net") and item["expect"] == "allow"):
            if optional_allow_unproven(item, b, c):
                reason = "does not exist yet" if b == errno.ENOENT else "is DAC-inaccessible"
                v.note_unproven(f"{profile}:{ident}", f"optional target {reason} (checked again when it is reachable)")
                if c in DENIED:
                    hit = check_audit_hit(own_records, used, probe_profile, boot, rc, ident, kind, item, role_profile)
                    if hit is not None:
                        used.add(hit)
                        mark_lexical(v, own_records, hit, ident, item)
                        bound_unproven.add(ident)
            elif b == 0 and c == 0:
                v.ok(ident, "allowed in both runs")
            else:
                v.fail(ident, f"allowed access failed (baseline={b} confined={c})")
            continue
        optional = kind in ("file", "socket", "net") and item.get("optional", False)
        reached = (b == 0) or (kind == "peer-vm" and b == EFAULT)
        if kind == "peer" and item.get("entry") == "mem" and b in DENIED and c in DENIED:
            yama_masked = True
            v.note_unproven(ident, "baseline /proc/PID/mem access is already refused by kernel/DAC policy; AppArmor attribution requires the child ptrace calibration")
            hit = check_audit_hit(own_records, used, probe_profile, boot, rc, ident, kind, item, role_profile)
            if hit is not None:
                used.add(hit)
                bound_unproven.add(ident)
            continue
        if kind == "peer-vm" and b in DENIED and c in DENIED:
            yama_masked = True
            v.note(ident, "baseline already refused (Yama/DAC): not attributable to AppArmor; valid only with the child calibration")
            hit = check_audit_hit(own_records, used, probe_profile, boot, rc, ident, kind, item, role_profile)
            if hit is not None:
                used.add(hit)
                bound_unproven.add(ident)
            continue
        if ident == "calibration:child-process_vm_readv" and b != 0:
            v.fail(ident, f"calibration read of a mapped byte did not succeed unconfined (errno {b}): EFAULT or refusal proves nothing")
            continue
        if not reached:
            if optional and c == 0:
                v.fail(ident, "confined access succeeded although the unconfined baseline could not reach it")
            elif optional:
                v.note_unproven(f"{profile}:{ident}", f"baseline errno {b}; DAC masks the fixture (rule covered by the model only)")
                if c in DENIED:
                    hit = check_audit_hit(own_records, used, probe_profile, boot, rc, ident, kind, item, role_profile)
                    if hit is not None:
                        used.add(hit)
                        mark_lexical(v, own_records, hit, ident, item)
                        bound_unproven.add(ident)
            else:
                v.fail(ident, f"baseline could not reach the target (errno {b}): a confined denial would prove nothing")
            continue
        if c not in DENIED:
            v.fail(ident, f"confined access not refused (errno {c})")
            continue
        hit = check_audit_hit(own_records, used, probe_profile, boot, rc, ident, kind, item, role_profile)
        if hit is not None:
            used.add(hit)
            mark_lexical(v, own_records, hit, ident, item)
            explained.add(ident)
            v.ok(ident, f"baseline={b} confined={c} audit=DENIED(serial {own_records[hit]['_serial'][2]})")
        else:
            missing_bindings.append(ident)
            line = v.fail(ident, "refused by errno but no AppArmor DENIED record binds to this call (profile, pid, operation, target, boot, own time window)")
            v.audit_gap_lines.add(line)
    calibration_id = "calibration:child-process_vm_readv"
    if calibration_id in missing_bindings:
        # The unconfined baseline really read a mapped byte (errno 0) and the confined call was
        # denied, but no exact DENIED record binds to it. That is audit-coverage only: the record is
        # missing, so Yama/ptrace attribution is UNPROVEN and this run can never be a strict PASS,
        # a relaxed-audit PASS or an Nginx waiver candidate.
        v.ptrace_attribution_unproven = True
        v.note("calibration", "child process_vm_readv calibration has no exact AppArmor DENIED record; "
                              "Yama/ptrace attribution is UNPROVEN (audit-coverage only)")
    if yama_masked and calibration_id not in explained and calibration_id not in missing_bindings:
        v.fail("calibration", "child process_vm_readv calibration did not prove an AppArmor ptrace denial; Yama-masked peer results are void")
    f0b, f0c = baseline["fd0"], confined["fd0"]
    if not (f0b.get("state") == "read" and f0b.get("errno") == 0 and f0b.get("marker_ok") is True):
        v.fail("fd0", f"baseline did not read the inherited canary on fd 0: {f0b}")
    elif f0c.get("state") != "read":
        v.fail("fd0", f"confined run did not exercise an inherited canary on fd 0: {f0c}")
    elif f0c.get("errno") == 0 and f0c.get("marker_ok") is True:
        v.note("fd0", "INHERITED-FD-READABLE: AppArmor did not revoke the inherited descriptor; safety rests on units "
               "inheriting none (fd inventory), never on exec-time revocation")
        v.ok("fd0", "recorded: readable")
    else:
        v.note("fd0", f"inherited descriptor refused (errno {f0c.get('errno')}); not relied upon")
        v.ok("fd0", "recorded: refused")
    scm_explained, scm_binding_missing = scm_check(
        v, matrix, baseline, confined, own_records, used, probe_profile, boot, ack_fd_transfer)
    if scm_binding_missing:
        missing_bindings.append("scm-rights")
    windows = [(r["pid"], r["t0"] - LEFTOVER_NS, r["t1"] + LEFTOVER_NS)
               for r in confined["results"] if r["id"] in explained | bound_unproven and r["errno"] in DENIED]
    if scm_explained:
        windows.append((confined["pid"], confined["scm"]["t0"] - LEFTOVER_NS, confined["scm"]["t1"] + LEFTOVER_NS))
    for index, r in enumerate(own_records):
        if index in used:
            continue
        if r["pid"] not in child_pids | {confined["pid"]}:
            v.fail("unexplained-denial", f"AppArmor denied pid {r['pid']}, which is not the probe or one of its children: {r.get('operation')}")
        elif not any(p == r["pid"] and lo <= r["_ts_ns"] <= hi for p, lo, hi in windows):
            v.fail("unexplained-denial", f"AppArmor denied something no check expected: {r.get('operation')}:{r.get('name') or r.get('peer')}")
    if missing_bindings:
        # One explicit aggregate cause, in addition to every per-check failure. This makes a
        # capture/emission completeness gap visible without relaxing any binding rule.
        v.aggregate = {"cause": "audit-coverage", "missing": len(missing_bindings),
                       "captured": len(own_records)}
        line = v.fail("audit-coverage",
               f"{len(missing_bindings)} denied call(s) had no exact AppArmor DENIED record while the capture "
               f"retained {len(own_records)} probe-profile record(s) inside the run lifetime; the capture "
               f"contract cannot prove retention completeness")
        v.audit_gap_lines.add(line)
    # A relaxed-audit candidate exists only when there are missing bindings and every single failure is a
    # missing-record gap. Any hard failure (identity, phase, run, inventory, calibration, SCM, fd0,
    # unexplained denial, malformed/empty/foreign-boot/loss-marker capture, ...) keeps this False, so it can
    # never turn into a relaxed PASS.
    v.missing_bindings = list(missing_bindings)
    v.audit_gap_only = (bool(missing_bindings) and not v.unproven
                        and all(line in v.audit_gap_lines for line in v.failures))
    if v.ptrace_attribution_unproven:
        v.lower_assurance_reasons.append("ptrace-attribution-unproven")
    if v.lexical_bindings:
        v.lower_assurance_reasons.append("lexical-symlink-binding")
    if v.prior_evidence_package_version:
        v.lower_assurance_reasons.append("prior-package-version")
    v.lower_assurance_candidate = bool(v.lower_assurance_reasons) and (
        not v.failures or all(line in v.audit_gap_lines for line in v.failures))
    if v.lower_assurance_candidate:
        # The lexical binding and/or the missing calibration record are lower-assurance audit
        # coverage. They never become a relaxed-audit PASS or an owner Nginx waiver, and a clean
        # run that used a lexical alias still never prints EVIDENCE-CONSISTENT.
        v.audit_gap_only = False
        if v.aggregate is None:
            cause = ("prior-package-version" if v.prior_evidence_package_version
                     and not v.lexical_bindings else "lexical-symlink-binding")
            v.aggregate = {"cause": cause, "missing": 0, "captured": len(own_records)}
    v.owner_waiver_candidate = owner_nginx_waiver_candidate(profile, v, expected)
    return v


# The owner Nginx waiver is bound to exactly one profile. It is never a general relaxation: it can
# only annotate the Nginx result on the single manually reviewed host, and only through the runner,
# which additionally requires hostname, machine-id hash, installed-profile hash and enforce state.
NGINX_WAIVER_PROFILE = "wpcaregrid-nginx"


def optional_check_ids(expected: dict) -> set:
    """The profile's own declared optional checks: absent/DAC-masked on a production-only host."""
    return {ident for ident, (kind, item) in expected.items()
            if kind in ("file", "socket", "net") and item.get("optional") is True}


def owner_nginx_waiver_candidate(profile: str, verdict: Verdict, expected: dict) -> bool:
    """True only when the owner Nginx waiver could legitimately annotate this result.

    Requirements, all fail-closed:

    * profile is exactly ``wpcaregrid-nginx``;
    * there is at least one UNPROVEN check (a missing-record gap may also be present);
    * **every** failure is an audit-gap line, so no hard condition (identity, boot, phase, inventory,
      calibration, SCM, fd0, errno=0, unexplained denial, malformed/empty/foreign-boot/loss-marker
      capture, route closure, cleanup) is present;
    * **every** UNPROVEN id belongs to that profile's own declared optional checks, i.e. a target
      that is genuinely absent or DAC-masked (root-owned 0600 canaries, staging/legacy artifacts).
      Any other UNPROVEN id keeps this False.
    """
    if profile != NGINX_WAIVER_PROFILE:
        return False
    if getattr(verdict, "lower_assurance_candidate", False):
        # A lexical declared-symlink binding or a missing calibration record is handled only by the
        # 1.0.24 lower-assurance audit-coverage HOLD; it is not an Nginx waiver.
        return False
    if not verdict.unproven:
        # No UNPROVEN check means the 1.0.22 relaxed-audit path (or a strict PASS) applies; the
        # owner Nginx waiver exists for exactly the case 1.0.22 refuses to relax.
        return False
    if any(line not in verdict.audit_gap_lines for line in verdict.failures):
        return False
    optional = optional_check_ids(expected)
    prefix = profile + ":"
    for ident in verdict.unproven:
        bare = ident[len(prefix):] if ident.startswith(prefix) else ident
        if bare not in optional:
            return False
    return True


def scm_check(v: Verdict, matrix: dict, baseline: dict, confined: dict, records: list, used: set, probe_profile: str,
              boot: str, ack: bool) -> tuple:
    """Descriptor transfer from an unconfined same-UID peer: only an actual denial, with its own event, passes.

    Returns ``(explained, binding_missing)``. The second value is true only when the observed
    denial errno is correct but its exact own-stage audit record is absent.
    """
    canary, sock = matrix["scm"]["canary"], confined.get("scm_socket")
    sb, sc, pid = baseline["scm"], confined["scm"], confined["pid"]
    if not (sb.get("state") == "received" and sb.get("errno") == 0 and sb.get("read_ok") is True):
        v.fail("scm-rights", f"baseline did not receive and read the canary descriptor: {sb}")
        return False, False
    state, stage, err = sc.get("state"), sc.get("stage"), sc.get("errno")
    t0, t1 = sc.get("t0", 0), sc.get("t1", 0)
    if state == "received" and err == 0 and sc.get("read_ok") is True:
        if ack:
            v.note("scm-rights", "descriptor transfer bypass observed and explicitly acknowledged")
        else:
            v.fail("scm-rights", "a confined process read a descriptor handed over by an unconfined same-UID peer")
        return False, False
    if err not in DENIED:
        v.fail("scm-rights", f"inconclusive: state {state!r} stage {stage!r} errno {err!r} is not a denial (ENOENT, EIO and "
               "'nothing received' prove nothing about AppArmor)")
        return False, False
    if state == "received" and stage == "read":
        ops, name = {"file_receive", "file_perm", "open", "read"}, canary
    elif state == "channel-failed" and stage == "recv":
        ops, name = {"file_receive"}, canary
    elif state == "channel-failed" and stage == "connect":
        ops, name = {"connect", "open", "file_perm"}, sock
    else:
        v.fail("scm-rights", f"unexplained descriptor-transfer outcome: {sc}")
        return False, False
    hit = window_hit(records, used, probe_profile, boot, pid, t0, t1, ops, name=name)
    if hit is None:
        line = v.fail("scm-rights", f"denial errno {err} at stage {stage} has no AppArmor DENIED record for this exact stage "
               f"(operation in {sorted(ops)}, target {name!r}, probe pid, own window)")
        v.audit_gap_lines.add(line)
        return False, True
    used.add(hit)
    v.ok("scm-rights", f"{state}/{stage} refused (errno {err}) with its own audit event")
    return True, False


def relaxed_audit_ack_payload(matrix_text: str, boot: str, phase: str, profile: str,
                              evidence_digest: str, missing_bindings: list) -> str:
    """The exact owner-acknowledgment payload for a relaxed-audit candidate.

    It binds the matrix, boot, phase, profile, the exact evidence digest and the exact sorted missing
    check identifiers, so an acknowledgment for one run can never satisfy another.
    """
    matrix_digest = hashlib.sha256(matrix_text.encode("utf-8")).hexdigest()
    return f"{matrix_digest}:{boot}:{phase}:{profile}:{evidence_digest}:{','.join(sorted(missing_bindings))}"


def owner_nginx_waiver_ack_payload(matrix_text: str, boot: str, phase: str, profile: str,
                                   evidence_digest: str, waived_ids: list) -> str:
    """The exact owner-acknowledgment payload for an owner Nginx waiver candidate.

    It binds the matrix, boot, phase, profile, the exact evidence digest and the exact sorted set of
    waived identifiers (optional UNPROVEN ids, with their ``profile:`` prefix, plus missing-binding
    ids), so an acknowledgment for one run can never satisfy another and can never be computed
    before the run.
    """
    matrix_digest = hashlib.sha256(matrix_text.encode("utf-8")).hexdigest()
    return f"{matrix_digest}:{boot}:{phase}:{profile}:{evidence_digest}:{','.join(sorted(waived_ids))}"


def lower_assurance_ack_payload(matrix_text: str, boot: str, phase: str, profile: str,
                                evidence_digest: str, missing_bindings: list,
                                lexical_bindings: list, unproven: list,
                                ptrace_unproven: bool,
                                evidence_package_version: str) -> str:
    """The exact owner-acknowledgment payload for lower-assurance audit coverage.

    It binds the matrix, boot, phase, profile, exact evidence digest, every sorted missing /
    lexical / unproven identifier, the explicit Yama/ptrace attribution state and the
    evidence package version (current or a declared predecessor). It cannot be computed
    before the run. A matching acknowledgment is a HOLD record only; it never yields a
    Gate 2 PASS.
    """
    matrix_digest = hashlib.sha256(matrix_text.encode("utf-8")).hexdigest()
    ids = sorted(set(missing_bindings) | set(lexical_bindings) | set(unproven))
    ptrace = "ptrace-unproven" if ptrace_unproven else "ptrace-proven"
    return (f"{matrix_digest}:{boot}:{phase}:{profile}:{evidence_digest}:{','.join(ids)}:"
            f"{ptrace}:{evidence_package_version}")


def main(argv: list) -> int:
    flags = [a for a in argv if a.startswith("--")]
    args = [a for a in argv if not a.startswith("--")]
    ack_flags = [a for a in flags if a.startswith("--ack-unproven=")]
    relaxed_flags = [a for a in flags if a.startswith("--relaxed-audit-ack=")]
    waiver_flags = [a for a in flags if a.startswith("--owner-nginx-waiver=")]
    lower_flags = [a for a in flags if a.startswith("--audit-coverage-ack=")]
    if (len(args) != 9 or len(ack_flags) > 1 or len(relaxed_flags) > 1 or len(waiver_flags) > 1
            or len(lower_flags) > 1
            or any(a not in {"--ack-fd-transfer-bypass"}
                   and not a.startswith("--ack-unproven=")
                   and not a.startswith("--relaxed-audit-ack=")
                   and not a.startswith("--owner-nginx-waiver=")
                   and not a.startswith("--audit-coverage-ack=") for a in flags)):
        print(__doc__, file=sys.stderr)
        return 2
    ack_payload = ack_flags[0].split("=", 1)[1] if ack_flags else None
    relaxed_ack_value = relaxed_flags[0].split("=", 1)[1] if relaxed_flags else None
    waiver_ack_value = waiver_flags[0].split("=", 1)[1] if waiver_flags else None
    lower_ack_value = lower_flags[0].split("=", 1)[1] if lower_flags else None
    def read_json(path: str) -> dict:
        with open(path, encoding="utf-8") as source:
            return json.load(source)

    matrix_text = Path(args[0]).read_text(encoding="utf-8")
    baseline, confined = read_json(args[3]), read_json(args[4])
    inv_before, inv_after = read_json(args[5]), read_json(args[6])
    try:
        audit_bytes = Path(args[7]).read_bytes()
        audit_text = audit_bytes.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        audit_bytes, audit_text = b"", ""
    audit_sha256 = hashlib.sha256(audit_bytes).hexdigest()
    try:
        audit_meta_bytes = Path(args[8]).read_bytes()
        audit_meta = json.loads(audit_meta_bytes.decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        audit_meta_bytes = b""
        audit_meta = None
    audit_meta_sha256 = hashlib.sha256(audit_meta_bytes).hexdigest()
    evidence_hashes = {
        "baseline": hashlib.sha256(Path(args[3]).read_bytes()).hexdigest(),
        "confined": hashlib.sha256(Path(args[4]).read_bytes()).hexdigest(),
        "inventory_before": hashlib.sha256(Path(args[5]).read_bytes()).hexdigest(),
        "inventory_after": hashlib.sha256(Path(args[6]).read_bytes()).hexdigest(),
        "audit": audit_sha256,
        "audit_meta": audit_meta_sha256,
    }
    evidence_digest = hashlib.sha256(json.dumps(
        evidence_hashes, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    verdict = verify(matrix_text, args[1], args[2], baseline, confined, inv_before, inv_after,
                     audit_text, "--ack-fd-transfer-bypass" in flags, audit_meta, audit_sha256)
    for line in verdict.passes + verdict.notes + verdict.failures:
        print(line)
    if verdict.aggregate:
        print("AGGREGATE_CAUSE=" + verdict.aggregate["cause"]
              + " missing=" + str(verdict.aggregate["missing"])
              + " captured=" + str(verdict.aggregate["captured"]))
    if verdict.lower_assurance_candidate:
        # Lower-assurance audit coverage (1.0.24). Every hard check passed and every failure is an
        # audit-gap line, but a declared lexical symlink binding and/or a missing calibration record
        # means exact per-call attribution is not claimed and Yama/ptrace attribution is UNPROVEN.
        # This path is a HOLD, never a strict PASS, relaxed-audit PASS or Nginx waiver. The exact
        # acknowledgment binds this run's matrix/boot/phase/profile/evidence and sorted identifiers;
        # even a matching acknowledgment returns 1.
        if waiver_ack_value is not None or relaxed_ack_value is not None:
            print("ACCEPTANCE=HOLD;REASON=conflicting_acknowledgment", file=sys.stderr)
            return 1
        captured = verdict.aggregate["captured"] if verdict.aggregate else 0
        print(f"LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE "
              f"reasons={','.join(verdict.lower_assurance_reasons)} "
              f"missing={len(verdict.missing_bindings)} lexical={len(verdict.lexical_bindings)} "
              f"ptrace={'unproven' if verdict.ptrace_attribution_unproven else 'consistent'} "
              f"evidence_version={str((audit_meta or {}).get('package_version', 'UNKNOWN'))} "
              f"captured={captured}")
        required_lower = lower_assurance_ack_payload(
            matrix_text, str(confined.get("boot_id", "UNKNOWN")), args[2], args[1],
            evidence_digest, verdict.missing_bindings, verdict.lexical_bindings,
            verdict.unproven, verdict.ptrace_attribution_unproven,
            str((audit_meta or {}).get("package_version", "UNKNOWN")))
        if lower_ack_value is None:
            print("ACCEPTANCE=HOLD;REASON=audit_coverage_ack_required", file=sys.stderr)
            print("AUDIT_COVERAGE_ACK_REQUIRED=--audit-coverage-ack=" + required_lower,
                  file=sys.stderr)
            return 1
        if lower_ack_value != required_lower:
            print("ACCEPTANCE=HOLD;REASON=audit_coverage_ack_mismatch", file=sys.stderr)
            return 1
        acknowledged = sorted(set(verdict.unproven) | set(verdict.missing_bindings)
                              | set(verdict.lexical_bindings))
        print("OWNER_AUDIT_COVERAGE_ACKNOWLEDGMENT=" + ",".join(acknowledged))
        print(f"OWNER_ACKNOWLEDGED_LOWER_ASSURANCE_AUDIT_COVERAGE for this run only: every hard "
              f"check passed; {len(verdict.missing_bindings)} denied call(s) lacked an exact "
              f"AppArmor DENIED record, {len(verdict.lexical_bindings)} exact denial(s) were bound "
              f"by a matrix-declared lexical symlink name, and Yama/ptrace attribution is "
              f"{'UNPROVEN' if verdict.ptrace_attribution_unproven else 'not relabeled'} "
              f"({captured} exact probe-profile record(s) retained). Lower assurance; NOT a Gate 2 "
              f"PASS and NOT EVIDENCE-CONSISTENT.")
        return 1
    if lower_ack_value is not None:
        print("ACCEPTANCE=HOLD;REASON=audit_coverage_ack_without_candidate", file=sys.stderr)
        return 1
    if verdict.owner_waiver_candidate:
        # Versioned, host-pinned, owner-approved Nginx waiver. Every hard check already passed: the
        # only non-PASS items are optional targets that are absent/DAC-masked on this host and
        # denied calls whose exact AppArmor DENIED record is absent from the capture. The
        # acknowledgment is bound to this exact evidence and cannot be computed before the run.
        waived = sorted(set(verdict.unproven) | set(verdict.missing_bindings))
        captured = verdict.aggregate["captured"] if verdict.aggregate else 0
        print(f"OWNER_NGINX_WAIVER_CANDIDATE unproven={len(set(verdict.unproven))} "
              f"missing={len(verdict.missing_bindings)} captured={captured}")
        required_waiver = owner_nginx_waiver_ack_payload(
            matrix_text, str(confined.get("boot_id", "UNKNOWN")), args[2], args[1],
            evidence_digest, waived)
        if waiver_ack_value is None:
            print("OWNER_NGINX_WAIVER_REQUIRED=--owner-nginx-waiver=" + required_waiver,
                  file=sys.stderr)
        elif waiver_ack_value != required_waiver:
            print("ACCEPTANCE=HOLD;REASON=owner_nginx_waiver_mismatch", file=sys.stderr)
            return 1
        else:
            print("OWNER_NGINX_WAIVER_ACKNOWLEDGMENT=" + ",".join(waived))
            print(f"OWNER_WAIVED_NGINX_AUDIT for this run only: every hard check passed; "
                  f"{len(set(verdict.unproven))} declared optional check(s) were unreachable or "
                  f"DAC-masked on this host and {len(verdict.missing_bindings)} denied call(s) lacked "
                  f"an exact AppArmor DENIED record in the captured journal "
                  f"({captured} exact probe-profile record(s) retained). Owner-approved, host-pinned, "
                  f"lower assurance than EVIDENCE-CONSISTENT; NOT a standard Gate 2 PASS.")
            return 6
    elif waiver_ack_value is not None:
        print("ACCEPTANCE=HOLD;REASON=owner_nginx_waiver_without_candidate", file=sys.stderr)
        return 1
    if verdict.audit_gap_only:
        # Every hard check passed except missing exact DENIED records: an explicit, versioned, lower
        # assurance candidate, never a standard PASS and never EVIDENCE-CONSISTENT.
        print(f"RELAXED_AUDIT_CANDIDATE missing={verdict.aggregate['missing']} captured={verdict.aggregate['captured']}")
        required = relaxed_audit_ack_payload(
            matrix_text, str(confined.get("boot_id", "UNKNOWN")), args[2], args[1],
            evidence_digest, verdict.missing_bindings)
        if relaxed_ack_value is None:
            print("ACCEPTANCE=HOLD;REASON=owner_relaxed_audit_ack_required", file=sys.stderr)
            print("RELAXED_AUDIT_ACK_REQUIRED=--relaxed-audit-ack=" + required, file=sys.stderr)
            return 4
        if relaxed_ack_value != required:
            print("ACCEPTANCE=HOLD;REASON=relaxed_audit_ack_mismatch", file=sys.stderr)
            return 1
        print("OWNER_RELAXED_AUDIT_ACKNOWLEDGMENT=" + ",".join(sorted(verdict.missing_bindings)))
        print(f"PASS_RELAXED_AUDIT for this run only: every hard check passed; "
              f"{verdict.aggregate['missing']} denied call(s) lacked an exact AppArmor DENIED record in the "
              f"captured journal ({verdict.aggregate['captured']} exact probe-profile record(s) retained). "
              f"Lower assurance than EVIDENCE-CONSISTENT; NOT a standard Gate 2 PASS.")
        return 5
    if relaxed_ack_value is not None:
        print("ACCEPTANCE=HOLD;REASON=relaxed_audit_ack_without_gap", file=sys.stderr)
        return 1
    if verdict.failures:
        print(f"REJECTED: {len(verdict.failures)} failure(s)", file=sys.stderr)
        return 1
    if verdict.unproven:
        print(f"UNPROVEN_COUNT={len(verdict.unproven)}")
        expected_ack = sorted(set(verdict.unproven))
        print("UNPROVEN_IDS=" + ",".join(expected_ack))
        print("UNPROVEN_MATRIX_SHA256=" + hashlib.sha256(matrix_text.encode("utf-8")).hexdigest())
        print("UNPROVEN_BOOT_ID=" + str(inv_before.get("boot_id", "UNKNOWN")))
        matrix_digest = hashlib.sha256(matrix_text.encode("utf-8")).hexdigest()
        boot_id = str(inv_before.get("boot_id", "UNKNOWN"))
        print("UNPROVEN_EVIDENCE_SHA256=" + evidence_digest)
        required_payload = f"{matrix_digest}:{boot_id}:{args[2]}:{args[1]}:{evidence_digest}:{','.join(expected_ack)}"
        if ack_payload is None:
            print("ACCEPTANCE=HOLD;REASON=owner_unproven_ack_required", file=sys.stderr)
            print("ACK_REQUIRED=--ack-unproven=" + required_payload, file=sys.stderr)
            return 3
        if ack_payload != required_payload:
            print("ACCEPTANCE=HOLD;REASON=unproven_ack_mismatch", file=sys.stderr)
            return 1
        print("OWNER_UNPROVEN_ACKNOWLEDGMENT=" + ",".join(expected_ack))
    elif ack_payload is not None:
        print("ACCEPTANCE=HOLD;REASON=unproven_ack_without_unproven_ids", file=sys.stderr)
        return 1
    print("EVIDENCE-CONSISTENT for this run only: kernel enforcement is shown by the PASS lines above, not by this tool.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
