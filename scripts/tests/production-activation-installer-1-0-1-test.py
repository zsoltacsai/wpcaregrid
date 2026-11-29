#!/usr/bin/env python3
"""Offline tests for the 1.0.1 activation-only fallback installer.

1.0.1 is a source-only successor to 1.0.0. It pins package 1.0.24 and can consume the
1.0.24 `LOWER_ASSURANCE_AUDIT_COVERAGE` HOLD only with the exact evidence-bound owner
acknowledgment. It still never emits a Gate 2 PASS/`EVIDENCE-CONSISTENT`/relaxed PASS/
Nginx waiver and never turns the audit-coverage HOLD into a pass.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "deploy/php-fpm-confinement/production-activation/1.0.1"
PREVIOUS_ART = ROOT / "deploy/php-fpm-confinement/production-activation/1.0.0"
PKG = ROOT / "deploy/php-fpm-confinement/1.0.24"
PREVIOUS_PKG = ROOT / "deploy/php-fpm-confinement/1.0.23"
PINS = json.loads((ART / "PINS.json").read_text())
MATRIX_TEXT = (PKG / "acceptance/matrix.json").read_text()


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


installer = load(ART / "activate-production.py", "wpcg_activation_installer_101")
verifier = load(PKG / "acceptance/verify-acceptance.py", "wpcg_verify_activation_101")
verifier_test = load(ROOT / "scripts/tests/production-only-confinement-1-0-24-verifier-test.py",
                     "wpcg_verifier_test_101")


def sample_report(evidence_path: str, **overrides) -> dict:
    report = {
        "phase": "acceptance-post",
        "rc": 1,
        "evidence_path": evidence_path,
        "package_pin_ok": True,
        "fixture_pre_match": True,
        "host_preflight_ok": True,
        "permission_report_ok": True,
        "profile_results": [{
            "profile": "wpcaregrid-nginx",
            "status": "HOLD",
            "inventory_before_rc": 0,
            "baseline_rc": 0,
            "confined_rc": 0,
            "inventory_after_rc": 0,
            "verifier_rc": 1,
            "sibling_required": False,
            "sibling_cleanup_ok": True,
            "probe_unloaded": True,
            "original_exec_check": True,
            "failure_code": "audit-coverage",
            "owner_waiver": None,
        }],
        "fixture_cleanup_rc": -1,
        "fixture_empty": False,
        "sibling_socket_absent": True,
        "overall_pass": False,
        "gate_result": "HOLD",
        "owner_nginx_waiver": False,
        "waived_profiles": [],
        "strict_pass_profiles": [],
        "failure_code": "audit-coverage",
        "preflight_findings": [],
        "exception_metadata_written": False,
        "exception_phase": "none",
        "exception_class": "none",
        "exception_errno": None,
        "exception_thrower": None,
        "exception_thrower_truncated": False,
    }
    report.update(overrides)
    return report


class FakeHost:
    def __init__(self, boot: str):
        self._boot = boot

    def require_rootonly_dir(self, path):
        assert Path(path).is_dir()

    def require_rootonly_file(self, path, max_size=None):
        assert Path(path).is_file()

    def boot_id(self):
        return self._boot

    def read_bytes(self, path):
        return Path(path).read_bytes()

    def read_text(self, path):
        return Path(path).read_text()


def write_evidence(root: Path, state: dict, meta: dict, matrix_sha: str | None = None) -> None:
    names = {
        "wpcaregrid-nginx-baseline.json": state["baseline"],
        "wpcaregrid-nginx-confined.json": state["confined"],
        "wpcaregrid-nginx-inventory-before.json": state["before"],
        "wpcaregrid-nginx-inventory-after.json": state["after"],
    }
    for name, data in names.items():
        if matrix_sha is not None:
            data = dict(data)
            data["matrix_sha256"] = matrix_sha
        (root / name).write_text(json.dumps(data))
    (root / "wpcaregrid-nginx-audit.jsonl").write_text(state["audit"])
    (root / "wpcaregrid-nginx-audit-meta.json").write_text(json.dumps(meta))
    (root / "wpcaregrid-nginx-verifier.stdout").write_text("")
    (root / "wpcaregrid-nginx-verifier.stderr").write_text("")


class Installer101Tests(unittest.TestCase):
    def test_1_0_0_and_1_0_23_are_immutable(self):
        self.assertEqual((PREVIOUS_ART / "activate-production.py").read_text().count("VERSION = '1.0.0'"), 1)
        self.assertEqual(json.loads((PREVIOUS_ART / "PINS.json").read_text())["package_version"], "1.0.23")
        self.assertEqual(json.loads((PREVIOUS_PKG / "binding.json").read_text())["package_version"], "1.0.23")
        self.assertNotIn("LOWER_ASSURANCE", (PREVIOUS_ART / "activate-production.py").read_text())

    def test_bundle_and_package_pins_are_1_0_24(self):
        self.assertEqual(PINS["version"], "1.0.1")
        self.assertEqual(PINS["package_version"], "1.0.24")
        self.assertEqual(PINS["package_tree"], "ba9968b3b545a4fe8893d675bb771b8400d3cf70")
        self.assertEqual(PINS["package_sha256sums"], "d55825ffbf16b5b5c17dc96536553bbbc1b22d58848687048c85fcc3ceb059ab")
        self.assertEqual(PINS["tools"]["verifier"], "eec30ff22f1745cff0675dd4108eff681d579cf459e75c0f3b57486d31e67710")
        self.assertEqual(PINS["prior_evidence_package_versions"], ["1.0.23"])
        previous_test = load(ROOT / "scripts/tests/production-activation-installer-1-0-0-test.py",
                             "wpcg_activation_100_fakehost")
        self.assertEqual(installer.package_problems(PKG, PINS, previous_test.FakeHost()), [])

    def test_report_must_remain_a_hold(self):
        report = sample_report("/root/evidence/acceptance-1.0.24-post-test")
        self.assertEqual(installer.gate2_report_problems(report), [])
        for mutate in (
            lambda r: r.update(overall_pass=True),
            lambda r: r.update(gate_result="PASS"),
            lambda r: r["profile_results"][0].update(status="PASS", failure_code="none"),
            lambda r: r["profile_results"][0].update(status="RELAXED_AUDIT_CANDIDATE",
                                                      failure_code="relaxed-audit-ack-required"),
            lambda r: r["profile_results"][0].update(status="OWNER_NGINX_WAIVER", failure_code="none"),
        ):
            candidate = sample_report("/root/evidence/acceptance-1.0.24-post-test")
            mutate(candidate)
            self.assertTrue(installer.gate2_report_problems(candidate))

    def test_lower_assurance_requires_the_exact_ack(self):
        state = verifier_test._state_for("wpcaregrid-nginx")
        verifier_test.observed_shape(state)
        meta = verifier_test.capture_meta("wpcaregrid-nginx", state["audit"], state["confined"])
        with tempfile.TemporaryDirectory(prefix="wpcg-101-act-") as temp:
            root = Path(temp)
            write_evidence(root, state, meta)
            report = sample_report(str(root))
            host = FakeHost(str(state["confined"]["boot_id"]).replace("-", ""))
            # The verifier's own printed payload is the only accepted acknowledgment.
            rc, out, err = verifier_test.run_cli(state)
            self.assertEqual(rc, 1)
            payload = verifier_test.required_payload(err, "AUDIT_COVERAGE_ACK_REQUIRED=")
            with self.assertRaises(installer.Hold) as missing:
                installer.validate_gate2_evidence(host, report, PKG, json.loads(MATRIX_TEXT),
                                                  MATRIX_TEXT, verifier)
            self.assertEqual(missing.exception.code, "audit-coverage-ack")
            summary = installer.validate_gate2_evidence(
                host, report, PKG, json.loads(MATRIX_TEXT), MATRIX_TEXT, verifier,
                [payload])
            record = summary["profiles"][0]
            self.assertEqual(record["level"], "lower-assurance-audit-coverage")
            self.assertEqual(record["ptrace_attribution"], "unproven")
            self.assertEqual(record["lexical_bindings"], 1)
            self.assertTrue(record["ack_sha256"])
            self.assertIn("public-staging-next", record["acknowledged_ids"])
            self.assertIn("calibration:child-process_vm_readv", record["acknowledged_ids"])

    def test_preserved_1_0_23_evidence_is_consumed_as_lower_assurance(self):
        state = verifier_test._state_for("wpcaregrid-nginx")
        verifier_test.observed_shape(state)
        verifier_test.prior_evidence_shape(state)
        meta = verifier_test.capture_meta("wpcaregrid-nginx", state["audit"], state["confined"])
        verifier_test.prior_evidence_meta(meta)
        boot = str(state["confined"]["boot_id"]).replace("-", "")
        with tempfile.TemporaryDirectory(prefix="wpcg-101-act-") as temp:
            root = Path(temp)
            write_evidence(root, state, meta)
            report = sample_report(str(root))
            host = FakeHost(boot)
            rc, out, err = verifier_test.run_cli(state, meta=meta)
            self.assertEqual(rc, 1)
            self.assertIn("evidence_version=1.0.23", out)
            payload = verifier_test.required_payload(err, "AUDIT_COVERAGE_ACK_REQUIRED=")
            summary = installer.validate_gate2_evidence(
                host, report, PKG, json.loads(MATRIX_TEXT), MATRIX_TEXT, verifier,
                [payload])
            record = summary["profiles"][0]
            self.assertEqual(record["level"], "lower-assurance-audit-coverage")
            self.assertEqual(record["evidence_package_version"], "1.0.23")
            self.assertEqual(record["ptrace_attribution"], "unproven")
            self.assertTrue(record["ack_sha256"])

    def test_mismatched_ack_is_refused(self):
        state = verifier_test._state_for("wpcaregrid-nginx")
        verifier_test.observed_shape(state)
        meta = verifier_test.capture_meta("wpcaregrid-nginx", state["audit"], state["confined"])
        boot = str(state["confined"]["boot_id"]).replace("-", "")
        with tempfile.TemporaryDirectory(prefix="wpcg-101-act-") as temp:
            root = Path(temp)
            write_evidence(root, state, meta)
            report = sample_report(str(root))
            host = FakeHost(boot)
            with self.assertRaises(installer.Hold) as bad:
                installer.validate_gate2_evidence(
                    host, report, PKG, json.loads(MATRIX_TEXT), MATRIX_TEXT, verifier,
                    ["deadbeef:" + boot + ":post:wpcaregrid-nginx"])
            self.assertEqual(bad.exception.code, "audit-coverage-ack")

    def test_receipt_never_claims_gate2_or_any_pass(self):
        receipt = {
            "status": installer.STATUS_ACTIVATED,
            "activation_only": True,
            "not_gate2_pass": True,
            "gate2": {"gate_result": "HOLD", "failure_code": "audit-coverage",
                      "lower_assurance_acknowledgments": [{"profile": "wpcaregrid-nginx",
                                                           "ack_sha256": "a" * 64,
                                                           "ids": ["calibration:child-process_vm_readv"]}]},
            "assurance": {"ptrace_attribution": "unproven",
                          "lexical_symlink_bindings": 1},
        }
        installer.assert_no_gate_pass(receipt)
        for mutate in (
            lambda r: r.update(status="PASS"),
            lambda r: r.update(not_gate2_pass=False),
            lambda r: r["gate2"].update(gate_result="PASS"),
            lambda r: r.update(overall_pass=True),
            lambda r: r["assurance"].update(note="EVIDENCE-CONSISTENT"),
        ):
            candidate = json.loads(json.dumps(receipt))
            mutate(candidate)
            with self.assertRaises(installer.Hold):
                installer.assert_no_gate_pass(candidate)


if __name__ == "__main__":
    unittest.main(verbosity=2)
