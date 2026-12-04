#!/usr/bin/env python3
"""Recompute the 1.0.0 production confinement admission pin chain.

Read-only. It does not need the external evidence bundle; it proves that the
committed admission record, the source package, the service source, the seccomp
filter and the release manifest agree with the reviewed pins.
"""
from __future__ import annotations

import hashlib
import json
import stat
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADMISSION = ROOT / "deploy/php-fpm-confinement/production-admission/1.0.0"
PACKAGE = ROOT / "deploy/php-fpm-confinement/1.0.31"
SERVICE = ROOT / "deploy/php-fpm-confinement/1.0.30"
MANIFEST = ROOT / "deploy/release-manifests/confinement-admission-1.0.0.json"

SERVICE_SOURCE_PATHS = {
    "/etc/php/8.5/fpm-wpcaregrid-production/php-fpm.conf": "php-fpm/production/php-fpm.conf",
    "/etc/php/8.5/fpm-wpcaregrid-production/pool.d/wpcaregrid-production.conf":
        "php-fpm/production/pool.d/wpcaregrid-production.conf",
    "/etc/systemd/system/nginx.service.d/90-wpcaregrid-confinement.conf":
        "systemd/nginx.service.d/90-wpcaregrid-confinement.conf",
    "/etc/systemd/system/wpcaregrid-production-php8.5-fpm.service":
        "systemd/wpcaregrid-production-php8.5-fpm.service",
}


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest(value) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def oid(kind: str, data: bytes) -> bytes:
    return hashlib.sha1(kind.encode() + b" " + str(len(data)).encode() + b"\0" + data).digest()


def tree(path: Path) -> str:
    entries = []
    for child in sorted(Path(path).iterdir(), key=lambda item: item.name):
        if child.name == "__pycache__":
            continue
        assert not child.is_symlink(), "unexpected source symlink"
        if child.is_dir():
            mode = "40000"
            value = bytes.fromhex(tree(child))
            key = child.name + "/"
        else:
            mode = "100755" if child.stat().st_mode & stat.S_IXUSR else "100644"
            value = oid("blob", child.read_bytes())
            key = child.name
        entries.append(mode.encode() + b" " + child.name.encode() + b"\0" + value)
    return oid("tree", b"".join(entries)).hex()


def inventory(path: Path) -> dict:
    sums = Path(path) / "SHA256SUMS"
    entries = {}
    for line in sums.read_text(encoding="ascii").splitlines():
        expected, name = line.split("  ", 1)
        entries[name] = expected
        assert sha(Path(path) / name) == expected, f"source file mismatch: {name}"
    actual = {str(p.relative_to(path)) for p in Path(path).rglob("*")
              if p.is_file() and p.name != "SHA256SUMS" and "__pycache__" not in p.parts}
    assert set(entries) == actual, "source inventory drift"
    return entries


def main() -> None:
    pins = json.loads((ADMISSION / "PINS.json").read_text())
    record_raw = (ADMISSION / "ADMISSION.json").read_bytes()
    record = json.loads(record_raw)
    manifest = json.loads(MANIFEST.read_text())

    # Record identity and canonical bytes.
    assert sha(ADMISSION / "ADMISSION.json") == pins["admission_file_sha256"], "record file sha"
    assert record_raw == canonical(record) + b"\n", "record is not canonical JSON + newline"
    assert record["record_sha256"] == pins["admission_record_sha256"], "record digest pin"
    assert record["record_sha256"] == digest({k: v for k, v in record.items() if k != "record_sha256"}), \
        "record self digest"
    assert set(record) == {"schema", "artifact", "version", "result", "evidence", "verification",
                           "host", "authorization", "window", "consumption", "record_sha256"}

    # Authorization: general activation authority, never a fabricated exact-digest approval.
    authorization = pins["authorization"]
    assert authorization["kind"] == "general_activation_authority"
    assert authorization["owner_acceptance"] is True
    assert authorization["exact_digest_approval"] is False
    assert authorization["quote_is_verbatim"] is False
    assert authorization["authorization_sha256"] == digest(
        {k: v for k, v in authorization.items() if k != "authorization_sha256"}), "authorization digest"
    assert record["authorization"] == authorization, "record authorization drift"
    assert pins["consumption"]["owner_acceptance"] == authorization["authorization_sha256"]
    assert pins["consumption"]["evidence_sha256"] == pins["evidence"]["canonical_sha256"]
    assert record["consumption"] == pins["consumption"]

    # Evidence pins are the reviewed production PASS, not a disposable run and not a new claim.
    evidence = pins["evidence"]
    assert evidence["contract"] == "COMPOSITE_SECURITY_ACCEPTANCE_PASS"
    assert evidence["database_anchor_scope"] == "PRODUCTION"
    assert evidence["live_acceptance"] == "NOT_RUN"
    assert evidence["evidence_owner_acceptance"] is None
    assert evidence["run_id"] == "7132f509d77c5db153747ea96d9091c7505a86c5610086b1d9bddc4d6a8d33ad"
    assert evidence["row_count"] == 179
    assert evidence["classes"] == {"live": 92, "masked": 36, "systemd_masked": 24,
                                   "absent": 22, "master_scope": 5}
    assert record["evidence"] == evidence

    # Source package pins.
    entries = inventory(PACKAGE)
    assert len(entries) == 42
    assert digest(entries) == evidence["source_sha256"], "source digest"
    profile = {name: value for name, value in entries.items() if name.startswith("apparmor/")}
    assert digest(profile) == evidence["profile_sha256"], "profile digest"
    assert sha(PACKAGE / "SHA256SUMS") == evidence["package"]["sha256sums_sha256"]
    assert sha(PACKAGE / "contract.json") == evidence["package"]["contract_sha256"]
    assert tree(PACKAGE) == evidence["package"]["tree"], "package tree"

    # Service source pins.
    service_entries = inventory(SERVICE)
    assert sha(SERVICE / "SHA256SUMS") == evidence["service_source"]["sha256sums_sha256"]
    assert tree(SERVICE) == evidence["service_source"]["tree"], "service tree"
    for installed, expected in evidence["service_source"]["files"].items():
        assert service_entries[SERVICE_SOURCE_PATHS[installed]] == expected, installed

    # Seccomp bytes.
    seccomp = (PACKAGE / "seccomp/netlink-deny-x86_64.bpf").read_bytes()
    assert len(seccomp) == evidence["seccomp"]["bytes"]
    assert hashlib.sha256(seccomp).hexdigest() == evidence["seccomp"]["sha256"]

    # DB anchor and host identity are exact pins; host verification is a consumption step.
    assert evidence["database_policy"]["scope"] == "PRODUCTION"
    assert evidence["database_policy"]["sha256"] == \
        "a2e22746ea84ad44f3ad2d20efa623331691c6721fee92a4dae902f65c23728f"
    assert pins["host"]["machine_id_sha256"] == \
        "23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310"
    assert record["host"] == pins["host"] or record["host"].get("machine_id_sha256") == pins["host"]["machine_id_sha256"]

    # Admission package inventory.
    sums = (ADMISSION / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    listed = {line.split("  ", 1)[1]: line.split("  ", 1)[0] for line in sums}
    assert set(listed) == {"PINS.json", "ADMISSION.json", "README.md", "admission.py"}
    for name, expected in listed.items():
        assert sha(ADMISSION / name) == expected, f"admission package mismatch: {name}"

    # The consumer is explicit; no blind constant.
    code = (ADMISSION / "admission.py").read_text(encoding="utf-8")
    assert "def pinned_admit_record(" in code
    assert "def admit_record(" in code
    assert "CONFINEMENT_CONSUMPTION_APPROVED = True" not in code
    assert "expected_file_sha256" in code and "expected_record_sha256" in code
    assert "expected_evidence_sha256" in code

    # Release manifest pins.
    assert manifest["admission_file_sha256"] == pins["admission_file_sha256"]
    assert manifest["admission_record_sha256"] == pins["admission_record_sha256"]
    assert manifest["admission_package_sha256sums_sha256"] == sha(ADMISSION / "SHA256SUMS")
    assert manifest["authorization_sha256"] == authorization["authorization_sha256"]
    assert manifest["evidence"]["canonical_sha256"] == evidence["canonical_sha256"]
    assert manifest["evidence"]["source_sha256"] == evidence["source_sha256"]
    assert manifest["evidence"]["profile_sha256"] == evidence["profile_sha256"]
    assert manifest["evidence"]["seccomp_sha256"] == evidence["seccomp"]["sha256"]
    assert manifest["evidence"]["database_policy_sha256"] == evidence["database_policy"]["sha256"]
    assert manifest["measurement_source_git_sha"] == pins["measurement_source_git_sha"]
    assert manifest["owner_authorization"]["exact_digest_approval"] is False
    assert manifest["consumption"]["required_successor_state"] == "SOURCE_NOT_APPLIED"

    print("PRODUCTION_ADMISSION_PINS_OK (source-only; no host action)")


if __name__ == "__main__":
    main()
