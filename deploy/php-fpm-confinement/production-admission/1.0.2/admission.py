#!/usr/bin/env python3
"""Evidence-bound production confinement consumer admission, version 1.0.2.

This is a versioned, read-only consumer artifact. It does not install, reload,
restart, open a route, read a secret, write the production database policy or
enable any helper by itself. It produces one deterministic admission record that
a versioned consumer must verify before an enabled production policy is accepted.

1.0.2 is the successor of 1.0.1 and binds a genuinely fresh, post-upgrade
production measurement (helper 2.1.27 consumer, kernel ``7.0.0-44-generic``).
The measured package (1.0.31), service source (1.0.30), AppArmor profiles,
AF_NETLINK filter, production database policy and machine-id algorithm are
unchanged. The new evidence has a different canonical digest and a different
run id; the 1.0.1 proof and its record are **never** re-used or accepted as an
alternate for the new kernel.

The measurement's outer wrapper truthfully exited 2. Its core collector, canary
revert and inert-fixture revert all exited 0; the non-zero status came from the
expected post-revert fixture-absence check inheriting ``errexit``. 1.0.2
records that limitation explicitly, verifies the independent final-health
record, and keeps every real check (manifest inventory, canonical evidence,
row verifier, cleanup, seccomp, database anchor, host identity) fully enforced.
It never fabricates an exit 0 or a cleanup receipt.

The record binds the exact reviewed production composite result (canonical
evidence digest), the source/profile/package pins that produced it, the pinned
AF_NETLINK filter, the production database anchor, the measured host identity
and a bounded activation window. It also records the Owner's general activation
authority verbatim enough to audit it. It does not claim a human exact-digest
approval and it does not rewrite the measured evidence.

Refusal codes are stable. A missing, extra, stale, replayed, relabelled or
tampered input is never a pass.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import re
import socket
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
PINS_PATH = HERE / "PINS.json"
MACHINE_ID_PATH = Path("/etc/machine-id")
# The only accepted machine-id algorithm. The pin is the SHA-256 of the file
# bytes exactly as read; no strip/trim/normalisation is ever applied.
MACHINE_ID_ALGORITHM = "sha256-raw-bytes"
SHA1_RE = re.compile(r"[0-9a-f]{40}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
MAX_JSON_BYTES = 64 * 1024 * 1024
MAX_RECORD_BYTES = 1_000_000
MAX_MANIFEST_BYTES = 1_000_000
MAX_SOURCE_BYTES = 2_000_000

SERVICE_SOURCE_PATHS = {
    "/etc/php/8.5/fpm-wpcaregrid-production/php-fpm.conf":
        "php-fpm/production/php-fpm.conf",
    "/etc/php/8.5/fpm-wpcaregrid-production/pool.d/wpcaregrid-production.conf":
        "php-fpm/production/pool.d/wpcaregrid-production.conf",
    "/etc/systemd/system/nginx.service.d/90-wpcaregrid-confinement.conf":
        "systemd/nginx.service.d/90-wpcaregrid-confinement.conf",
    "/etc/systemd/system/wpcaregrid-production-php8.5-fpm.service":
        "systemd/wpcaregrid-production-php8.5-fpm.service",
}

REQUIRED_RECORD_KEYS = {
    "schema", "artifact", "version", "result", "evidence", "verification",
    "host", "authorization", "window", "consumption", "record_sha256",
}


class AdmissionRefused(ValueError):
    """A stable, non-sensitive admission refusal."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def refuse(code: str):
    raise AdmissionRefused(code)


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def digest(value) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: Path, *, maximum: int = MAX_JSON_BYTES):
    path = Path(path)
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
            refuse("json_not_regular_file")
        if info.st_size > maximum:
            refuse("json_oversized")
        raw = path.read_bytes()
    except AdmissionRefused:
        raise
    except OSError:
        refuse("json_unreadable")
    if len(raw) != info.st_size:
        refuse("json_read_incomplete")

    def pairs(items):
        obj = {}
        for key, value in items:
            if key in obj:
                refuse("json_duplicate_key")
            obj[key] = value
        return obj

    try:
        return json.loads(raw, object_pairs_hook=pairs,
                          parse_constant=lambda _: refuse("json_nonfinite"))
    except AdmissionRefused:
        raise
    except (ValueError, UnicodeDecodeError):
        refuse("json_malformed")


def _sha(value, code: str):
    if not isinstance(value, str) or SHA256_RE.fullmatch(value) is None:
        refuse(code)
    return value


def _rel(name: str) -> str:
    if name.startswith("./"):
        name = name[2:]
    pure = PurePosixPath(name)
    if (not name or pure.is_absolute() or ".." in pure.parts or "." in pure.parts
            or name != str(pure) or "\\" in name):
        refuse("bundle_path_invalid")
    return name


def load_pins(path: Path = PINS_PATH):
    pins = read_json(path, maximum=MAX_RECORD_BYTES)
    if (pins.get("schema") != 1
            or pins.get("artifact") != "wpcg-production-confinement-admission"
            or not isinstance(pins.get("version"), str)
            or pins.get("status") != "SOURCE_ONLY_READ_ONLY_ADMISSION"):
        refuse("pins_identity_invalid")
    _sha(pins.get("admission_file_sha256"), "pins_admission_file_sha_invalid")
    _sha(pins.get("admission_record_sha256"), "pins_admission_record_sha_invalid")
    if not isinstance(pins.get("measurement_source_git_sha"), str) or \
            SHA1_RE.fullmatch(pins["measurement_source_git_sha"]) is None:
        refuse("pins_source_sha_invalid")
    evidence = pins.get("evidence")
    if not isinstance(evidence, dict):
        refuse("pins_evidence_invalid")
    for key in ("bundle_manifest_sha256", "report_sha256", "canonical_sha256",
                "evidence_file_sha256", "verifier_input_file_sha256",
                "result_file_sha256", "plan_file_sha256", "cleanup_file_sha256",
                "source_sha256", "profile_sha256", "plan_sha256",
                "loaded_profile_sha256", "probe_sha256"):
        _sha(evidence.get(key), "pins_evidence_sha_invalid:" + key)
    if evidence.get("contract") != "COMPOSITE_SECURITY_ACCEPTANCE_PASS":
        refuse("pins_contract_token_invalid")
    if evidence.get("database_anchor_scope") != "PRODUCTION":
        refuse("pins_database_scope_invalid")
    if evidence.get("live_acceptance") != "NOT_RUN" or evidence.get("evidence_owner_acceptance") is not None:
        refuse("pins_evidence_state_invalid")
    if evidence.get("run_id") != "50c77fd0b29e54b26e13e3880c46a83bfc75b0b2e4af433be59ec9823b9727b5":
        refuse("pins_run_id_invalid")
    if evidence.get("source_git_sha") != "a54589b3fb11396fe997d7b3a7ff1dda66ca6030":
        refuse("pins_source_git_sha_invalid")
    if evidence.get("source_archive_sha256") != \
            "a644afd15fbff00ba1ebeef8b03224345f67f6a6c65ac85e6b566e5ab24ef9af":
        refuse("pins_source_archive_sha_invalid")
    if evidence.get("kernel") != "7.0.0-44-generic":
        refuse("pins_evidence_kernel_invalid")
    wrapper = evidence.get("wrapper")
    if (not isinstance(wrapper, dict)
            or wrapper.get("exit_code") != 2
            or wrapper.get("collector_exit_code") != 0
            or wrapper.get("canary_revert_exit_code") != 0
            or wrapper.get("fixture_revert_exit_code") != 0
            or wrapper.get("post_revert_fixture_check_exit_code") != 2
            or wrapper.get("exit_zero_fabricated") is not False
            or wrapper.get("cleanup_receipt_fabricated") is not False
            or wrapper.get("final_health_independent") is not True
            or not isinstance(wrapper.get("limitation"), str)
            or not wrapper["limitation"]):
        refuse("pins_wrapper_record_invalid")
    for key in ("final_health_file_sha256", "outer_wrapper_summary_sha256",
                "host_identity_file_sha256", "host_identity_receipt_sha256"):
        _sha(evidence.get(key), "pins_evidence_sha_invalid:" + key)
    supplement = evidence.get("host_identity")
    if (not isinstance(supplement, dict)
            or supplement.get("hostname") != "stg1.wpcaregrid.com"
            or supplement.get("machine_id_sha256")
            != "23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310"
            or supplement.get("machine_id_hash_algorithm") != MACHINE_ID_ALGORITHM
            or supplement.get("arch") != "x86_64"
            or supplement.get("kernel") != evidence.get("kernel")
            or supplement.get("boot_id") != evidence.get("boot_id")
            or not isinstance(supplement.get("observed_at"), str)):
        refuse("pins_supplemental_host_identity_invalid")
    if evidence.get("row_count") != 179:
        refuse("pins_row_count_invalid")
    if evidence.get("classes") != {"live": 92, "masked": 36, "systemd_masked": 24,
                                   "absent": 22, "master_scope": 5}:
        refuse("pins_class_partition_invalid")
    for key in ("package", "service_source", "seccomp", "database_policy", "database_identities"):
        if not isinstance(evidence.get(key), dict):
            refuse("pins_evidence_section_invalid:" + key)
    _sha(evidence["package"].get("sha256sums_sha256"), "pins_package_sums_invalid")
    _sha(evidence["package"].get("contract_sha256"), "pins_package_contract_invalid")
    _sha(evidence["service_source"].get("sha256sums_sha256"), "pins_service_sums_invalid")
    _sha(evidence["seccomp"].get("sha256"), "pins_seccomp_invalid")
    _sha(evidence["database_policy"].get("sha256"), "pins_database_policy_invalid")
    authorization = pins.get("authorization")
    if (not isinstance(authorization, dict)
            or authorization.get("kind") != "general_activation_authority"
            or authorization.get("owner_acceptance") is not True
            or authorization.get("exact_digest_approval") is not False):
        refuse("pins_authorization_invalid")
    recomputed = digest({k: v for k, v in authorization.items() if k != "authorization_sha256"})
    if authorization.get("authorization_sha256") != recomputed:
        refuse("pins_authorization_digest_invalid")
    consumption = pins.get("consumption")
    if (not isinstance(consumption, dict)
            or consumption.get("deployment_consumption_enabled") is not True
            or consumption.get("owner_acceptance") != recomputed
            or consumption.get("evidence_sha256") != evidence.get("canonical_sha256")
            or consumption.get("database_anchor_scope") != "PRODUCTION"):
        refuse("pins_consumption_invalid")
    window = pins.get("window")
    if not isinstance(window, dict):
        refuse("pins_window_invalid")
    _utc(window.get("not_before_utc"), "pins_window_invalid")
    _utc(window.get("not_after_utc"), "pins_window_invalid")
    if not isinstance(pins.get("host"), dict):
        refuse("pins_host_invalid")
    if pins["host"].get("machine_id_hash_algorithm") != MACHINE_ID_ALGORITHM:
        refuse("pins_host_hash_algorithm_invalid")
    _sha(pins["host"].get("machine_id_sha256"), "pins_host_machine_id_sha_invalid")
    if pins["host"].get("kernel") != evidence.get("kernel"):
        refuse("pins_host_kernel_mismatch")
    return pins


def _utc(value, code: str):
    if not isinstance(value, str) or not value.endswith("Z"):
        refuse(code)
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        refuse(code)
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        refuse(code)
    return parsed


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _bundle_inventory(evidence_dir: Path, pins) -> dict:
    evidence_dir = Path(evidence_dir)
    if not evidence_dir.is_dir() or evidence_dir.is_symlink():
        refuse("bundle_directory_invalid")
    manifest = evidence_dir / "MANIFEST.sha256"
    try:
        info = manifest.lstat()
        raw = manifest.read_bytes()
    except OSError:
        refuse("bundle_manifest_missing")
    if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
        refuse("bundle_manifest_not_regular")
    if len(raw) > MAX_MANIFEST_BYTES or len(raw) != info.st_size:
        refuse("bundle_manifest_size_invalid")
    if sha256_bytes(raw) != pins["evidence"]["bundle_manifest_sha256"]:
        refuse("bundle_manifest_sha_mismatch")
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError:
        refuse("bundle_manifest_not_ascii")
    listed = {}
    for line in text.splitlines():
        if len(line) <= 66 or line[64:66] != "  ":
            refuse("bundle_manifest_line_invalid")
        expected, name = line[:64], _rel(line[66:])
        _sha(expected, "bundle_manifest_line_invalid")
        if name in listed:
            refuse("bundle_manifest_duplicate")
        listed[name] = expected
    if not listed:
        refuse("bundle_manifest_empty")
    actual = set()
    for path in evidence_dir.rglob("*"):
        if path.is_symlink():
            refuse("bundle_symlink_present")
        if path.is_file():
            name = str(path.relative_to(evidence_dir))
            if name != "MANIFEST.sha256":
                actual.add(name)
    if actual != set(listed):
        refuse("bundle_inventory_mismatch")
    for name, expected in listed.items():
        path = evidence_dir / name
        try:
            info = path.lstat()
        except OSError:
            refuse("bundle_member_missing:" + name)
        if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
            refuse("bundle_member_not_regular:" + name)
        if sha256_file(path) != expected:
            refuse("bundle_member_sha_mismatch:" + name)
    return listed


def _verify_wrapper_record(evidence_dir: Path, pins) -> dict:
    """Verify the truthful wrapper status and the independent final-health.

    The measurement wrapper exited 2 because the outer shell inherited
    ``errexit`` and the post-revert fixture-absence check (rc 2) was the last
    command. The core collector and both fixture reverts exited 0. This
    function proves that no exit 0 and no cleanup receipt was fabricated, and
    that the independent final-health still shows every required invariant.
    It never relaxes the row verifier, cleanup or seccomp checks.
    """
    evidence_dir = Path(evidence_dir)
    evidence = pins["evidence"]
    report = read_json(evidence_dir / "REPORT.json", maximum=MAX_RECORD_BYTES)
    if sha256_file(evidence_dir / "REPORT.json") != evidence["report_sha256"]:
        refuse("wrapper_report_sha_mismatch")
    expected = {
        "scope": "PRODUCTION_POST_MAINTENANCE_MEASUREMENT_ONLY",
        "source_git_sha": evidence["source_git_sha"],
        "source_archive_sha256": evidence["source_archive_sha256"],
        "kernel": evidence["kernel"],
        "outer_wrapper_exit": 2,
    }
    for key, value in expected.items():
        if report.get(key) != value:
            refuse("wrapper_report_field_invalid:" + key)
    result = report.get("result")
    if (not isinstance(result, dict)
            or result.get("result") != "COMPOSITE_SECURITY_ACCEPTANCE_PASS"
            or result.get("evaluated_contract") != "COMPOSITE_SECURITY_ACCEPTANCE_PASS"
            or result.get("evidence_sha256") != evidence["canonical_sha256"]
            or result.get("run_id") != evidence["run_id"]
            or result.get("database_anchor_scope") != "PRODUCTION"
            or result.get("deployment_consumption_enabled") is not False
            or result.get("owner_acceptance") is not None
            or result.get("live_acceptance") != "NOT_RUN"):
        refuse("wrapper_report_result_invalid")
    note = report.get("outer_wrapper_exit_note")
    if (not isinstance(note, str) or "No exit0 is fabricated" not in note
            or "Collector rc0 PASS" not in note
            or "fixture check rc2" not in note):
        refuse("wrapper_report_note_invalid")
    fixture = report.get("fixture_runtime")
    if (not isinstance(fixture, dict)
            or fixture.get("removed_same_inode_and_exact_bytes") is not True
            or fixture.get("owner") != "root:root"
            or fixture.get("mode") != "0644"):
        refuse("wrapper_report_fixture_invalid")

    summary = evidence_dir / "outer-wrapper-summary.txt"
    if sha256_file(summary) != evidence["outer_wrapper_summary_sha256"]:
        refuse("wrapper_summary_sha_mismatch")
    try:
        summary_text = summary.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        refuse("wrapper_summary_unreadable")
    for marker in ("== FINALIZE rc=2 ", "== HEALTH POST ", "lost 0",
                   "leftover_procs:\nnone", "run_artifacts:\nnone"):
        if marker not in summary_text:
            refuse("wrapper_summary_field_invalid")

    health_path = evidence_dir / "final-health.json"
    if sha256_file(health_path) != evidence["final_health_file_sha256"]:
        refuse("wrapper_final_health_sha_mismatch")
    health = read_json(health_path, maximum=MAX_RECORD_BYTES)
    if health.get("kernel") != evidence["kernel"]:
        refuse("wrapper_final_health_kernel_mismatch")
    if health.get("frozen") != []:
        refuse("wrapper_final_health_frozen_present")
    if health.get("runtime_fixture_cleanup") != "ABSENT":
        refuse("wrapper_final_health_fixture_present")
    if health.get("bpf_sha256") != evidence["seccomp"]["sha256"]:
        refuse("wrapper_final_health_bpf_mismatch")
    if health.get("credential") != "EXISTING_ROOT_0600_SINGLE_LINK_NO_CONTENT_READ":
        refuse("wrapper_final_health_credential_invalid")
    services = health.get("services")
    if (not isinstance(services, dict)
            or set(services) != {"auditd.service",
                                 "mysql@wpcaregrid-production.service",
                                 "mysql@wpcaregrid-production-restore.service",
                                 "nginx.service",
                                 "wpcaregrid-production-php8.5-fpm.service"}
            or any(value != "active" for value in services.values())):
        refuse("wrapper_final_health_services_invalid")
    audit = health.get("audit")
    if not isinstance(audit, str) or "lost 0" not in audit:
        refuse("wrapper_final_health_audit_invalid")
    return {"report": report, "final_health": health}


def _load_composite(package_dir: Path):
    acceptance = Path(package_dir) / "acceptance"
    module_path = acceptance / "composite.py"
    if not module_path.is_file():
        refuse("verifier_composite_missing")
    sys.path.insert(0, str(acceptance))
    try:
        spec = importlib.util.spec_from_file_location("_wpcg_admission_composite", module_path)
        if spec is None or spec.loader is None:
            refuse("verifier_composite_unavailable")
        module = importlib.util.module_from_spec(spec)
        sys.modules["_wpcg_admission_composite"] = module
        spec.loader.exec_module(module)
    except AdmissionRefused:
        raise
    except Exception:
        refuse("verifier_composite_load_failed")
    if (getattr(module, "CONTRACT", None) != "COMPOSITE_SECURITY_ACCEPTANCE_PASS"
            or getattr(module, "VERSION", None) != "1.0.31"
            or not callable(getattr(module, "verify_candidate", None))
            or not callable(getattr(module, "binding", None))):
        refuse("verifier_composite_contract_invalid")
    return module


def _inventory(package_dir: Path) -> dict:
    package_dir = Path(package_dir)
    sums = package_dir / "SHA256SUMS"
    try:
        raw = sums.read_bytes()
    except OSError:
        refuse("source_sums_missing")
    if len(raw) > MAX_JSON_BYTES:
        refuse("source_sums_oversized")
    entries = {}
    for line in raw.decode("ascii").splitlines():
        if "  " not in line:
            refuse("source_sums_line_invalid")
        expected, name = line.split("  ", 1)
        _sha(expected, "source_sums_line_invalid")
        name = _rel(name)
        if name in entries:
            refuse("source_sums_duplicate")
        path = package_dir / name
        try:
            info = path.lstat()
        except OSError:
            refuse("source_file_missing:" + name)
        if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
            refuse("source_file_not_regular:" + name)
        if info.st_size > MAX_SOURCE_BYTES:
            refuse("source_file_oversized:" + name)
        if sha256_file(path) != expected:
            refuse("source_file_sha_mismatch:" + name)
        entries[name] = expected
    actual = {str(p.relative_to(package_dir)) for p in package_dir.rglob("*")
              if p.is_file() and p.name != "SHA256SUMS" and "__pycache__" not in p.parts}
    if set(entries) != actual:
        refuse("source_inventory_mismatch")
    return entries


def _oid(kind: str, data: bytes) -> bytes:
    return hashlib.sha1(kind.encode() + b" " + str(len(data)).encode() + b"\0" + data).digest()


def git_tree(path: Path) -> str:
    entries = []
    for child in sorted(Path(path).iterdir(), key=lambda item: item.name):
        if child.name == "__pycache__":
            continue
        if child.is_symlink():
            refuse("source_symlink_present")
        if child.is_dir():
            mode = "40000"
            value = bytes.fromhex(git_tree(child))
            key = child.name + "/"
        else:
            mode = "100755" if child.stat().st_mode & stat.S_IXUSR else "100644"
            value = _oid("blob", child.read_bytes())
            key = child.name
        entries.append(mode.encode() + b" " + child.name.encode() + b"\0" + value)
    return _oid("tree", b"".join(entries)).hex()


def _verify_package_source(package_dir: Path, pins) -> dict:
    package_dir = Path(package_dir)
    evidence = pins["evidence"]
    entries = _inventory(package_dir)
    if digest(entries) != evidence["source_sha256"]:
        refuse("source_digest_mismatch")
    profile = {name: value for name, value in entries.items() if name.startswith("apparmor/")}
    if digest(profile) != evidence["profile_sha256"]:
        refuse("profile_digest_mismatch")
    if sha256_file(package_dir / "SHA256SUMS") != evidence["package"]["sha256sums_sha256"]:
        refuse("source_sums_sha_mismatch")
    if sha256_file(package_dir / "contract.json") != evidence["package"]["contract_sha256"]:
        refuse("source_contract_sha_mismatch")
    if git_tree(package_dir) != evidence["package"]["tree"]:
        refuse("source_package_tree_mismatch")
    seccomp = package_dir / "seccomp" / "netlink-deny-x86_64.bpf"
    try:
        raw = seccomp.read_bytes()
    except OSError:
        refuse("seccomp_filter_missing")
    if len(raw) != evidence["seccomp"]["bytes"] or sha256_bytes(raw) != evidence["seccomp"]["sha256"]:
        refuse("seccomp_filter_mismatch")
    return {"source": entries, "profile": profile}


def _verify_installed_service_files(pins):
    """The helper consumes the installed four service files, not a package tree."""
    for name, expected in pins["evidence"]["service_source"]["files"].items():
        path = Path(name)
        try:
            info = path.lstat()
            raw = path.read_bytes()
        except OSError:
            refuse("installed_service_file_missing:" + name)
        if (not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode)
                or info.st_uid != 0 or info.st_gid != 0 or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o644):
            refuse("installed_service_file_metadata_invalid:" + name)
        if sha256_bytes(raw) != expected:
            refuse("installed_service_file_sha_mismatch:" + name)


def verify_package(package_dir: Path, service_dir: Path, pins) -> dict:
    package_dir = Path(package_dir)
    service_dir = Path(service_dir)
    evidence = pins["evidence"]
    result = _verify_package_source(package_dir, pins)
    service_entries = _inventory(service_dir)
    if sha256_file(service_dir / "SHA256SUMS") != evidence["service_source"]["sha256sums_sha256"]:
        refuse("service_sums_sha_mismatch")
    if git_tree(service_dir) != evidence["service_source"]["tree"]:
        refuse("service_package_tree_mismatch")
    for name, expected in evidence["service_source"]["files"].items():
        source = SERVICE_SOURCE_PATHS.get(name)
        if source is None or service_entries.get(source) != expected:
            refuse("service_file_pin_mismatch:" + name)
    result["service"] = service_entries
    return result


def verify_evidence(evidence_dir: Path, package_dir: Path, pins) -> dict:
    evidence_dir = Path(evidence_dir)
    inventory = _bundle_inventory(evidence_dir, pins)
    members = [name for name in inventory if name == "evidence.json" or name.endswith("/evidence.json")]
    if len(members) != 1:
        refuse("evidence_member_ambiguous")
    prefix = members[0][:-len("evidence.json")]
    base = evidence_dir / prefix
    evidence = read_json(base / "evidence.json")
    if sha256_file(base / "evidence.json") != pins["evidence"]["evidence_file_sha256"]:
        refuse("evidence_file_sha_mismatch")
    if (base / "verifier-input.json").read_bytes() != (base / "evidence.json").read_bytes():
        refuse("verifier_input_not_identical")
    if digest(evidence) != pins["evidence"]["canonical_sha256"]:
        refuse("evidence_canonical_digest_mismatch")
    for name, key in (("result.json", "result_file_sha256"),
                      ("plan.json", "plan_file_sha256"),
                      ("cleanup.json", "cleanup_file_sha256")):
        if sha256_file(base / name) != pins["evidence"][key]:
            refuse("evidence_member_sha_mismatch:" + name)
    result = read_json(base / "result.json", maximum=MAX_RECORD_BYTES)
    expected_result = {
        "result": "COMPOSITE_SECURITY_ACCEPTANCE_PASS",
        "evaluated_contract": "COMPOSITE_SECURITY_ACCEPTANCE_PASS",
        "database_anchor_scope": "PRODUCTION",
        "run_id": pins["evidence"]["run_id"],
        "evidence_sha256": pins["evidence"]["canonical_sha256"],
        "deployment_consumption_enabled": False,
        "owner_acceptance": None,
        "live_acceptance": "NOT_RUN",
    }
    for key, value in expected_result.items():
        if result.get(key) != value:
            refuse("evidence_result_field_invalid:" + key)
    plan = read_json(base / "plan.json", maximum=MAX_RECORD_BYTES)
    if plan != evidence.get("plan"):
        refuse("evidence_plan_not_embedded")
    if plan.get("plan_sha256") != pins["evidence"]["plan_sha256"]:
        refuse("evidence_plan_sha_mismatch")
    for key in ("source_sha256", "tree_sha256", "profile_sha256", "loaded_profile_sha256", "probe_sha256"):
        if plan.get(key) != pins["evidence"][key]:
            refuse("evidence_plan_pin_mismatch:" + key)
    if plan.get("source_sha256") != plan.get("tree_sha256"):
        refuse("evidence_plan_source_tree_mismatch")
    if plan.get("version") != "1.0.31" or plan.get("contract") != "COMPOSITE_SECURITY_ACCEPTANCE_PASS":
        refuse("evidence_plan_identity_invalid")
    if plan.get("run_id") != pins["evidence"]["run_id"] or plan.get("boot_id") != pins["evidence"]["boot_id"]:
        refuse("evidence_plan_run_identity_mismatch")
    if plan.get("seccomp_filter_sha256") != pins["evidence"]["seccomp"]["sha256"]:
        refuse("evidence_plan_seccomp_mismatch")
    if plan.get("database_policy") != pins["evidence"]["database_policy"]:
        refuse("evidence_plan_database_policy_mismatch")
    if plan.get("master_scope_checks") != pins["evidence"]["master_scope_checks"]:
        refuse("evidence_plan_master_deny_list_mismatch")
    if plan.get("master_scope_allow_checks") != pins["evidence"]["master_scope_allow_checks"]:
        refuse("evidence_plan_master_allow_list_mismatch")
    rows = evidence.get("rows")
    cleanup = evidence.get("cleanup")
    live = evidence.get("live")
    if not isinstance(rows, list) or len(rows) != pins["evidence"]["row_count"]:
        refuse("evidence_rows_invalid")
    if not isinstance(cleanup, dict) or not isinstance(live, dict):
        refuse("evidence_stages_invalid")
    counts = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("class"), str):
            refuse("evidence_row_invalid")
        counts[row["class"]] = counts.get(row["class"], 0) + 1
    if counts != pins["evidence"]["classes"]:
        refuse("evidence_class_partition_mismatch")
    if cleanup.get("audit_capture_complete") is not True or cleanup.get("audit_loss") != 0:
        refuse("evidence_audit_capture_invalid")
    for key in ("mounts_remaining", "sockets_remaining", "staging_remaining", "units_remaining"):
        if cleanup.get(key) != []:
            refuse("evidence_cleanup_incomplete:" + key)
    for key in ("database", "dynamic", "original_services_before", "original_services_after"):
        section = live.get(key)
        if not isinstance(section, dict) or section.get("synthetic") is not False:
            refuse("evidence_live_section_not_measured:" + key)
    seccomp_live = live.get("seccomp")
    if (not isinstance(seccomp_live, dict)
            or seccomp_live.get("filter_sha256") != pins["evidence"]["seccomp"]["sha256"]
            or seccomp_live.get("loaded_sha256") != pins["evidence"]["seccomp"]["sha256"]
            or seccomp_live.get("instructions") != pins["evidence"]["seccomp"]["instructions"]):
        refuse("evidence_live_seccomp_mismatch")
    database = plan.get("database")
    if database != pins["evidence"]["database_identities"]:
        refuse("evidence_database_identities_mismatch")
    live_databases = live.get("database", {}).get("databases")
    if not isinstance(live_databases, dict):
        refuse("evidence_live_database_invalid")
    for name, identity in pins["evidence"]["database_identities"].items():
        entry = live_databases.get(name)
        if not isinstance(entry, dict):
            refuse("evidence_live_database_missing:" + name)
        for stage in ("baseline", "confined"):
            result_uuid = entry.get(stage, {}).get("result", {}).get("uuid")
            if result_uuid != identity["uuid"]:
                refuse("evidence_live_database_uuid_mismatch:" + name + ":" + stage)
    composite = _load_composite(package_dir)
    if composite.binding(plan) != cleanup.get("binding") or composite.binding(plan) != live.get("binding"):
        refuse("evidence_stage_binding_mismatch")
    for row in rows:
        if row.get("binding") != composite.binding(plan):
            refuse("evidence_row_binding_mismatch")
    try:
        composite.verify_candidate(plan, rows, cleanup, live)
    except AdmissionRefused:
        raise
    except Exception:
        refuse("evidence_row_verification_failed")
    wrapper = _verify_wrapper_record(evidence_dir, pins)
    return {"evidence": evidence, "result": result, "plan": plan,
            "rows": rows, "cleanup": cleanup, "live": live,
            "report": wrapper["report"], "final_health": wrapper["final_health"]}


def machine_id_sha256(raw: bytes) -> str:
    """The only machine-id digest this artifact accepts: SHA-256 of raw bytes.

    ``raw`` is the exact content of ``/etc/machine-id``. A trailing newline is
    therefore part of the hash. Callers must never pass ``raw.strip()``.
    """
    return sha256_bytes(raw)


def verify_machine_id(host: dict, raw: bytes) -> str:
    """Validate the declared algorithm and the raw-byte machine-id pin."""
    if host.get("machine_id_hash_algorithm") != MACHINE_ID_ALGORITHM:
        refuse("pins_host_hash_algorithm_invalid")
    # Form check only. It never changes the bytes that are hashed below.
    if (not isinstance(raw, bytes) or len(raw) not in (32, 33)
            or re.fullmatch(rb"[0-9a-f]{32}\n?", raw) is None):
        refuse("host_machine_id_invalid")
    measured = machine_id_sha256(raw)
    if measured != host.get("machine_id_sha256"):
        refuse("host_machine_id_mismatch")
    return measured


def verify_host_identity(host: dict, window: dict, *, hostname: str, machine_id_raw: bytes,
                         arch: str, kernel: str, now: datetime) -> str:
    """Every measured host fact, in one testable, side-effect-free step."""
    if hostname != host["hostname"]:
        refuse("host_hostname_mismatch")
    measured = verify_machine_id(host, machine_id_raw)
    if arch != host["arch"]:
        refuse("host_arch_mismatch")
    if kernel != host["kernel"]:
        refuse("host_kernel_mismatch")
    if not (_utc(window["not_before_utc"], "window_invalid")
            <= now <= _utc(window["not_after_utc"], "window_invalid")):
        refuse("admission_window_closed")
    return measured


def verify_supplemental_host_identity(path: Path, pins) -> dict:
    """Verify the fresh root-console host receipt that is outside the bundle.

    The 193-member immutable bundle deliberately did not embed a fresh host
    identity. The reviewer's note is recorded honestly: this function verifies
    the adjacent supplemental receipt by its pinned SHA-256 and binds its exact
    values. It never replaces the consumption-time live host check.
    """
    path = Path(path)
    evidence = pins["evidence"]
    supplement = evidence["host_identity"]
    try:
        raw = path.read_bytes()
    except OSError:
        refuse("supplemental_host_identity_unreadable")
    if sha256_bytes(raw) != evidence["host_identity_file_sha256"]:
        refuse("supplemental_host_identity_sha_mismatch")
    value = read_json(path, maximum=MAX_RECORD_BYTES)
    if set(value) != {"hostname", "machine_id_sha256", "machine_id_hash_algorithm",
                      "arch", "kernel", "boot_id", "observed_at"}:
        refuse("supplemental_host_identity_schema_invalid")
    for key in ("hostname", "machine_id_sha256", "machine_id_hash_algorithm",
                "arch", "kernel", "boot_id", "observed_at"):
        if value.get(key) != supplement.get(key):
            refuse("supplemental_host_identity_value_mismatch:" + key)
    try:
        observed = datetime.fromisoformat(supplement["observed_at"])
    except ValueError:
        refuse("supplemental_host_identity_timestamp_invalid")
    if observed.tzinfo is None:
        refuse("supplemental_host_identity_timestamp_invalid")
    if not (_utc(pins["window"]["not_before_utc"], "window_invalid") <= observed):
        refuse("supplemental_host_identity_timestamp_invalid")
    return value


def verify_host_identity_receipt(path: Path, pins) -> str:
    """Verify the raw root transport wrapper around the supplemental receipt."""
    path = Path(path)
    try:
        raw = path.read_bytes()
    except OSError:
        refuse("supplemental_host_receipt_unreadable")
    if sha256_bytes(raw) != pins["evidence"]["host_identity_receipt_sha256"]:
        refuse("supplemental_host_receipt_sha_mismatch")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        refuse("supplemental_host_receipt_not_utf8")
    if "__EXIT__=0" not in text:
        refuse("supplemental_host_receipt_exit_invalid")
    payload = json.dumps(pins["evidence"]["host_identity"], sort_keys=True)
    if payload not in text:
        refuse("supplemental_host_receipt_payload_mismatch")
    return sha256_bytes(raw)


def host_check(pins, package_dir: Path) -> dict:
    host = pins["host"]
    evidence = pins["evidence"]
    _verify_package_source(package_dir, pins)
    _verify_installed_service_files(pins)
    try:
        hostname = socket.gethostname()
        machine_id_raw = MACHINE_ID_PATH.read_bytes()
    except OSError:
        refuse("host_identity_unreadable")
    now = now_utc()
    measured = verify_host_identity(host, pins["window"], hostname=hostname,
                                    machine_id_raw=machine_id_raw, arch=platform.machine(),
                                    kernel=platform.release(), now=now)
    composite = _load_composite(package_dir)
    dbanchor = sys.modules.get("dbanchor")
    if dbanchor is None:
        try:
            spec = importlib.util.spec_from_file_location(
                "dbanchor", Path(package_dir) / "acceptance" / "dbanchor.py")
            if spec is None or spec.loader is None:
                refuse("database_anchor_module_unavailable")
            dbanchor = importlib.util.module_from_spec(spec)
            sys.modules["dbanchor"] = dbanchor
            spec.loader.exec_module(dbanchor)
        except AdmissionRefused:
            raise
        except Exception:
            refuse("database_anchor_module_load_failed")
    try:
        database, binding = dbanchor.production(evidence["database_policy"])
    except AdmissionRefused:
        raise
    except Exception:
        refuse("database_anchor_host_verification_failed")
    if database != evidence["database_identities"]:
        refuse("database_anchor_identities_mismatch")
    if binding.get("sha256") != evidence["database_policy"]["sha256"]:
        refuse("database_anchor_sha_mismatch")
    return {
        "hostname": hostname,
        "machine_id_sha256": measured,
        "machine_id_hash_algorithm": MACHINE_ID_ALGORITHM,
        "arch": platform.machine(),
        "kernel": platform.release(),
        "checked_at_utc": now.isoformat().replace("+00:00", "Z"),
        "database_policy": binding,
        "database_identities": database,
    }


def _wrapper_verification(pins) -> dict:
    wrapper = pins["evidence"]["wrapper"]
    return {
        "exit_code": wrapper["exit_code"],
        "collector_exit_code": wrapper["collector_exit_code"],
        "canary_revert_exit_code": wrapper["canary_revert_exit_code"],
        "fixture_revert_exit_code": wrapper["fixture_revert_exit_code"],
        "post_revert_fixture_check_exit_code": wrapper["post_revert_fixture_check_exit_code"],
        "exit_zero_fabricated": wrapper["exit_zero_fabricated"],
        "cleanup_receipt_fabricated": wrapper["cleanup_receipt_fabricated"],
        "independent_final_health_verified": wrapper["final_health_independent"],
        "limitation": wrapper["limitation"],
    }


def _compose_record(pins, evidence_state, host=None) -> dict:
    evidence = dict(pins["evidence"])
    authorization = dict(pins["authorization"])
    auth_sha = digest({k: v for k, v in authorization.items() if k != "authorization_sha256"})
    if auth_sha != authorization.get("authorization_sha256"):
        refuse("authorization_digest_mismatch")
    consumption = dict(pins["consumption"])
    if consumption.get("owner_acceptance") != auth_sha:
        refuse("consumption_authorization_mismatch")
    record_host = dict(pins["host"])
    if host is None:
        record_host["attestation"] = \
            "PINNED_FROM_VERIFIED_SUPPLEMENTAL_HOST_IDENTITY_NOT_HOST_MEASURED"
        record_host["supplemental"] = dict(evidence["host_identity"])
    else:
        record_host["attestation"] = "HOST_MEASURED_AT_BUILD"
        record_host["measured"] = host
    record = {
        "schema": 1,
        "artifact": "wpcg-production-confinement-admission-record",
        "version": pins["version"],
        "result": pins["result_token"],
        "evidence": evidence,
        "verification": {
            "bundle_manifest_verified": True,
            "canonical_evidence_verified": True,
            "row_verifier": "deploy/php-fpm-confinement/1.0.31/acceptance/runner.py --verify (offline, source-pinned)",
            "source_package_verified": True,
            "service_source_verified": True,
            "seccomp_verified": True,
            "host_identity_at_build": record_host["attestation"],
            "host_identity_supplement": {
                "file_sha256": evidence["host_identity_file_sha256"],
                "receipt_sha256": evidence["host_identity_receipt_sha256"],
                "observed_at": evidence["host_identity"]["observed_at"],
                "source": "supplemental root-console receipt outside the immutable "
                          "193-member bundle; the bundle is unchanged",
                "live_host_check_still_required_at_consumption": True,
            },
            "database_anchor_at_build": ("MEASURED_AT_BUILD" if host is not None
                                         else "PINNED_FROM_EVIDENCE_NOT_HOST_MEASURED"),
            "host_checks_required_at_consumption": [
                "hostname", "machine_id_sha256_raw_bytes", "machine_id_hash_algorithm",
                "arch", "kernel", "activation_window", "database_policy_file_and_identities",
            ],
            "measurement_wrapper": _wrapper_verification(pins),
            "wrapper_verified_from": [
                "REPORT.json", "final-health.json", "outer-wrapper-summary.txt",
            ],
        },
        "host": record_host,
        "authorization": authorization,
        "window": dict(pins["window"]),
        "consumption": consumption,
    }
    if not isinstance(evidence_state, dict):
        refuse("evidence_state_invalid")
    if digest(evidence_state.get("evidence")) != pins["evidence"]["canonical_sha256"]:
        refuse("evidence_state_digest_mismatch")
    record["record_sha256"] = digest(record)
    return record


def build_record(pins, evidence_state, host=None) -> bytes:
    record = _compose_record(pins, evidence_state, host)
    if record["record_sha256"] != pins["admission_record_sha256"]:
        refuse("admission_record_digest_mismatch")
    raw = canonical(record) + b"\n"
    if sha256_bytes(raw) != pins["admission_file_sha256"]:
        refuse("admission_file_digest_mismatch")
    return raw


def _trusted_root_file(path: Path, *, mode: int):
    path = Path(path)
    try:
        leaf = path.lstat()
    except OSError:
        refuse("admission_record_missing")
    if (not stat.S_ISREG(leaf.st_mode) or stat.S_ISLNK(leaf.st_mode)
            or leaf.st_uid != 0 or leaf.st_gid != 0 or leaf.st_nlink != 1
            or stat.S_IMODE(leaf.st_mode) != mode):
        refuse("admission_record_metadata_invalid")
    cursor = path
    while True:
        if cursor.is_symlink():
            refuse("admission_record_parent_symlink")
        if cursor.exists():
            info = cursor.lstat()
            if info.st_uid != 0 or info.st_mode & 0o022:
                refuse("admission_record_parent_not_trusted")
        if cursor.parent == cursor:
            break
        cursor = cursor.parent


def check_record(path: Path, pins, *, require_root: bool = True,
                 now: datetime | None = None, evidence_dir: Path | None = None,
                 package_dir: Path | None = None, service_package: Path | None = None):
    path = Path(path)
    if require_root:
        _trusted_root_file(path, mode=0o644)
    try:
        info = path.lstat()
        raw = path.read_bytes()
    except OSError:
        refuse("admission_record_unreadable")
    if len(raw) > MAX_RECORD_BYTES or len(raw) != info.st_size:
        refuse("admission_record_size_invalid")
    if sha256_bytes(raw) != pins["admission_file_sha256"]:
        refuse("admission_record_file_sha_mismatch")
    record = read_json(path, maximum=MAX_RECORD_BYTES)
    if set(record) != REQUIRED_RECORD_KEYS:
        refuse("admission_record_schema_invalid")
    if (record.get("schema") != 1
            or record.get("artifact") != "wpcg-production-confinement-admission-record"
            or record.get("version") != pins["version"]
            or record.get("result") != pins["result_token"]):
        refuse("admission_record_identity_invalid")
    body = {k: v for k, v in record.items() if k != "record_sha256"}
    if record["record_sha256"] != digest(body) or record["record_sha256"] != pins["admission_record_sha256"]:
        refuse("admission_record_digest_invalid")
    if record["evidence"] != pins["evidence"]:
        refuse("admission_record_evidence_mismatch")
    if record["authorization"] != pins["authorization"]:
        refuse("admission_record_authorization_mismatch")
    if record["window"] != pins["window"]:
        refuse("admission_record_window_mismatch")
    if record["consumption"] != pins["consumption"]:
        refuse("admission_record_consumption_mismatch")
    verification = record.get("verification")
    if (not isinstance(verification, dict)
            or verification.get("measurement_wrapper") != _wrapper_verification(pins)
            or verification.get("wrapper_exit_zero_fabricated") is True
            or verification.get("wrapper_verified_from")
            != ["REPORT.json", "final-health.json", "outer-wrapper-summary.txt"]):
        refuse("admission_record_wrapper_mismatch")
    record_host = record.get("host")
    if not isinstance(record_host, dict):
        refuse("admission_record_host_mismatch")
    if any(record_host.get(key) != value for key, value in pins["host"].items()):
        refuse("admission_record_host_mismatch")
    if record_host.get("attestation") not in {
            "PINNED_FROM_VERIFIED_SUPPLEMENTAL_HOST_IDENTITY_NOT_HOST_MEASURED",
            "HOST_MEASURED_AT_BUILD"}:
        refuse("admission_record_host_attestation_invalid")
    if ("supplemental" in record_host
            and record_host["supplemental"] != pins["evidence"]["host_identity"]):
        refuse("admission_record_supplemental_host_mismatch")
    if "measured" in record_host and (
            record_host["measured"].get("machine_id_sha256") != pins["host"]["machine_id_sha256"]
            or record_host["measured"].get("machine_id_hash_algorithm") != MACHINE_ID_ALGORITHM):
        refuse("admission_record_host_mismatch")
    if now is not None:
        if not (_utc(record["window"]["not_before_utc"], "window_invalid")
                <= now <= _utc(record["window"]["not_after_utc"], "window_invalid")):
            refuse("admission_window_closed")
    if evidence_dir is not None or package_dir is not None or service_package is not None:
        if evidence_dir is None or package_dir is None or service_package is None:
            refuse("admission_reverification_inputs_incomplete")
        verify_package(package_dir, service_package, pins)
        state = verify_evidence(evidence_dir, package_dir, pins)
        if digest(state["evidence"]) != record["evidence"]["canonical_sha256"]:
            refuse("admission_record_evidence_reverification_mismatch")
        if state["plan"].get("source_sha256") != record["evidence"]["source_sha256"]:
            refuse("admission_record_evidence_reverification_mismatch")
        if state["plan"].get("profile_sha256") != record["evidence"]["profile_sha256"]:
            refuse("admission_record_evidence_reverification_mismatch")
    return record


def admit_record(path: Path = Path("/etc/wpcaregrid-deploy/production-confinement-admission-1.0.2.json"),
                 *, pins=None, package_dir: Path | None = None,
                 verify_host: bool = True, now: datetime | None = None):
    """The consumer API. A versioned helper must call this and nothing weaker."""
    pins = load_pins() if pins is None else pins
    record = check_record(path, pins, require_root=True, now=now or now_utc())
    if verify_host:
        if package_dir is None:
            package_dir = Path("/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31")
        host = host_check(pins, package_dir)
        if host["machine_id_sha256"] != pins["host"]["machine_id_sha256"]:
            refuse("admission_consumer_host_mismatch")
    return record["consumption"]


def pinned_admit_record(path: Path, *, expected_file_sha256: str,
                        expected_record_sha256: str, expected_evidence_sha256: str,
                        package_dir: Path, pins=None, verify_host: bool = True,
                        now: datetime | None = None):
    """Consumer API with the three exact digests compiled into the helper.

    A helper 2.1.22 environment contract passes its own compiled pins here. The
    caller cannot supply a weaker digest: every expected value must equal the
    source-pinned value, and the record, evidence and host are then re-verified.
    """
    pins = load_pins() if pins is None else pins
    for supplied, pinned, code in (
            (expected_file_sha256, pins["admission_file_sha256"], "consumer_file_sha_mismatch"),
            (expected_record_sha256, pins["admission_record_sha256"], "consumer_record_sha_mismatch"),
            (expected_evidence_sha256, pins["evidence"]["canonical_sha256"], "consumer_evidence_sha_mismatch")):
        if not isinstance(supplied, str) or supplied != pinned:
            refuse(code)
    return admit_record(path, pins=pins, package_dir=package_dir,
                        verify_host=verify_host, now=now)


def _write_new(path: Path, raw: bytes):
    path = Path(path)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0), 0o644)
        with os.fdopen(fd, "wb") as stream:
            fd = None
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError:
        refuse("admission_output_exists")
    except OSError:
        refuse("admission_output_failed")
    finally:
        if fd is not None:
            os.close(fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("verify", "build"):
        item = sub.add_parser(name)
        item.add_argument("--evidence-dir", type=Path, required=True)
        item.add_argument("--package", type=Path, required=True)
        item.add_argument("--service-package", type=Path, required=True)
        item.add_argument("--pins", type=Path, default=PINS_PATH)
        item.add_argument("--host-check", action="store_true")
        item.add_argument("--host-identity", type=Path)
        item.add_argument("--host-identity-receipt", type=Path)
        if name == "build":
            item.add_argument("--out", type=Path, required=True)
    check = sub.add_parser("check")
    check.add_argument("--record", type=Path, required=True)
    check.add_argument("--pins", type=Path, default=PINS_PATH)
    check.add_argument("--evidence-dir", type=Path)
    check.add_argument("--package", type=Path)
    check.add_argument("--service-package", type=Path)
    check.add_argument("--host-check", action="store_true")
    check.add_argument("--host-identity", type=Path)
    check.add_argument("--host-identity-receipt", type=Path)
    admit = sub.add_parser("admit")
    admit.add_argument("--record", type=Path, required=True)
    admit.add_argument("--pins", type=Path, default=PINS_PATH)
    admit.add_argument("--package", type=Path, default=Path("/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31"))
    args = parser.parse_args(argv)
    try:
        pins = load_pins(args.pins)
        if args.action in {"verify", "build"}:
            verify_package(args.package, args.service_package, pins)
            state = verify_evidence(args.evidence_dir, args.package, pins)
            if args.host_identity is not None:
                verify_supplemental_host_identity(args.host_identity, pins)
            if args.host_identity_receipt is not None:
                verify_host_identity_receipt(args.host_identity_receipt, pins)
            host = host_check(pins, args.package) if args.host_check else None
            if args.action == "verify":
                print(f"ADMISSION_VERIFY=PASS evidence={pins['evidence']['canonical_sha256']} "
                      f"source={pins['evidence']['source_sha256']} rows={pins['evidence']['row_count']}")
                return 0
            raw = build_record(pins, state, host)
            _write_new(args.out, raw)
            print(f"ADMISSION_BUILD=PASS path={args.out} "
                  f"sha256={sha256_bytes(raw)} record={pins['admission_record_sha256']}")
            return 0
        if args.action == "check":
            now = now_utc()
            record = check_record(args.record, pins, require_root=False, now=now,
                                  evidence_dir=args.evidence_dir, package_dir=args.package,
                                  service_package=args.service_package)
            if args.host_identity is not None:
                verify_supplemental_host_identity(args.host_identity, pins)
            if args.host_identity_receipt is not None:
                verify_host_identity_receipt(args.host_identity_receipt, pins)
            if args.host_check:
                if args.package is None:
                    refuse("host_check_package_required")
                host_check(pins, args.package)
            print(f"ADMISSION_CHECK=PASS evidence={record['evidence']['canonical_sha256']} "
                  f"record={record['record_sha256']} host_checked={bool(args.host_check)}")
            return 0
        consumption = admit_record(args.record, pins=pins, package_dir=args.package)
        print(f"ADMISSION=ADMITTED evidence={consumption['evidence_sha256']} "
              f"owner_acceptance={consumption['owner_acceptance']}")
        return 0
    except AdmissionRefused as exc:
        print(f"ADMISSION_REFUSED={exc.code}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
