#!/usr/bin/env python3
"""Source tests for the 1.0.0 production confinement consumer admission."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ADM = ROOT / "deploy/php-fpm-confinement/production-admission/1.0.0"
PKG = ROOT / "deploy/php-fpm-confinement/1.0.31"
SVC = ROOT / "deploy/php-fpm-confinement/1.0.30"
BUNDLE = Path("/tmp/opencode/wpcg-evidence-2e4f4ab7")


def load_module():
    spec = importlib.util.spec_from_file_location("wpcg_admission_test", ADM / "admission.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


a = load_module()


class AdmissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pins = a.load_pins(ADM / "PINS.json")

    def test_committed_record_is_canonical_and_self_digesting(self):
        raw = (ADM / "ADMISSION.json").read_bytes()
        record = json.loads(raw)
        self.assertEqual(raw, a.canonical(record) + b"\n")
        self.assertEqual(hashlib.sha256(raw).hexdigest(), self.pins["admission_file_sha256"])
        self.assertEqual(record["record_sha256"], self.pins["admission_record_sha256"])
        self.assertEqual(record["record_sha256"],
                         a.digest({k: v for k, v in record.items() if k != "record_sha256"}))
        self.assertEqual(record["result"], "CONFINEMENT_CONSUMPTION_ADMITTED")
        self.assertEqual(record["host"]["attestation"], "PINNED_FROM_REVIEWED_REPORT_NOT_HOST_MEASURED")
        self.assertEqual(record["verification"]["database_anchor_at_build"],
                         "PINNED_FROM_EVIDENCE_NOT_HOST_MEASURED")

    def test_offline_check_accepts_exact_committed_record(self):
        record = a.check_record(ADM / "ADMISSION.json", self.pins, require_root=False,
                                now=datetime(2026, 12, 3, 12, tzinfo=timezone.utc))
        self.assertEqual(record["evidence"]["canonical_sha256"],
                         "04be06a291fca8d32af284044bbfd0741677b65771c36aaebcbbc5172148cd40")
        self.assertEqual(record["consumption"]["deployment_consumption_enabled"], True)
        self.assertEqual(record["authorization"]["exact_digest_approval"], False)

    def test_record_tamper_is_refused(self):
        raw = (ADM / "ADMISSION.json").read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "record.json"
            path.write_bytes(raw.replace(b'"live":92', b'"live":91'))
            with self.assertRaisesRegex(a.AdmissionRefused, "admission_record_file_sha_mismatch"):
                a.check_record(path, self.pins, require_root=False)

    def test_record_digest_tamper_is_refused_even_with_recomputed_file_sha(self):
        record = json.loads((ADM / "ADMISSION.json").read_text())
        record["evidence"]["row_count"] = 178
        record["record_sha256"] = a.digest({k: v for k, v in record.items() if k != "record_sha256"})
        raw = a.canonical(record) + b"\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "record.json"
            path.write_bytes(raw)
            pins = dict(self.pins)
            pins["admission_file_sha256"] = hashlib.sha256(raw).hexdigest()
            with self.assertRaisesRegex(a.AdmissionRefused, "admission_record_digest_invalid"):
                a.check_record(path, pins, require_root=False)

    def test_authorization_cannot_be_relabelled_as_exact_digest_approval(self):
        pins = json.loads((ADM / "PINS.json").read_text())
        pins["authorization"]["exact_digest_approval"] = True
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "PINS.json"
            path.write_text(json.dumps(pins))
            with self.assertRaisesRegex(a.AdmissionRefused, "pins_authorization_invalid"):
                a.load_pins(path)

    def test_consumption_requires_the_authorization_digest(self):
        pins = json.loads((ADM / "PINS.json").read_text())
        pins["consumption"]["owner_acceptance"] = "0" * 64
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "PINS.json"
            path.write_text(json.dumps(pins))
            with self.assertRaisesRegex(a.AdmissionRefused, "pins_consumption_invalid"):
                a.load_pins(path)

    def test_closed_window_is_refused(self):
        with self.assertRaisesRegex(a.AdmissionRefused, "admission_window_closed"):
            a.check_record(ADM / "ADMISSION.json", self.pins, require_root=False,
                           now=datetime(2028, 1, 1, tzinfo=timezone.utc))

    def test_pinned_consumer_refuses_weaker_digests_before_file_access(self):
        with self.assertRaisesRegex(a.AdmissionRefused, "consumer_file_sha_mismatch"):
            a.pinned_admit_record(
                Path("/nonexistent/record.json"),
                expected_file_sha256="0" * 64,
                expected_record_sha256=self.pins["admission_record_sha256"],
                expected_evidence_sha256=self.pins["evidence"]["canonical_sha256"],
                package_dir=PKG, pins=self.pins, verify_host=False)
        with self.assertRaisesRegex(a.AdmissionRefused, "consumer_record_sha_mismatch"):
            a.pinned_admit_record(
                Path("/nonexistent/record.json"),
                expected_file_sha256=self.pins["admission_file_sha256"],
                expected_record_sha256="0" * 64,
                expected_evidence_sha256=self.pins["evidence"]["canonical_sha256"],
                package_dir=PKG, pins=self.pins, verify_host=False)
        with self.assertRaisesRegex(a.AdmissionRefused, "consumer_evidence_sha_mismatch"):
            a.pinned_admit_record(
                Path("/nonexistent/record.json"),
                expected_file_sha256=self.pins["admission_file_sha256"],
                expected_record_sha256=self.pins["admission_record_sha256"],
                expected_evidence_sha256="0" * 64,
                package_dir=PKG, pins=self.pins, verify_host=False)

    def test_consumer_requires_root_owned_record_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "record.json"
            shutil.copyfile(ADM / "ADMISSION.json", path)
            path.chmod(0o644)
            with self.assertRaises(a.AdmissionRefused):
                a.check_record(path, self.pins, require_root=True)

    def test_reverification_requires_complete_inputs(self):
        with self.assertRaisesRegex(a.AdmissionRefused, "admission_reverification_inputs_incomplete"):
            a.check_record(ADM / "ADMISSION.json", self.pins, require_root=False,
                           evidence_dir=BUNDLE, package_dir=PKG)

    def test_extra_package_file_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "1.0.31"
            shutil.copytree(PKG, package, ignore=shutil.ignore_patterns("__pycache__"))
            (package / "extra.py").write_text("raise SystemExit(1)\n")
            with self.assertRaisesRegex(a.AdmissionRefused, "source_inventory_mismatch"):
                a.verify_package(package, SVC, self.pins)

    def test_service_source_tamper_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = Path(tmp) / "1.0.30"
            shutil.copytree(SVC, service, ignore=shutil.ignore_patterns("__pycache__"))
            target = service / "php-fpm/production/php-fpm.conf"
            target.write_bytes(target.read_bytes() + b"\n; tampered\n")
            with self.assertRaisesRegex(a.AdmissionRefused, "source_file_sha_mismatch"):
                a.verify_package(PKG, service, self.pins)

    def test_bundle_inventory_rejects_extra_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            member = bundle / "member.json"
            member.write_text("{}\n")
            manifest = bundle / "MANIFEST.sha256"
            manifest.write_text(hashlib.sha256(member.read_bytes()).hexdigest() + "  ./member.json\n")
            pins = {"evidence": {"bundle_manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest()}}
            self.assertEqual(a._bundle_inventory(bundle, pins), {"member.json": hashlib.sha256(member.read_bytes()).hexdigest()})
            (bundle / "extra.json").write_text("{}\n")
            with self.assertRaisesRegex(a.AdmissionRefused, "bundle_inventory_mismatch"):
                a._bundle_inventory(bundle, pins)
            (bundle / "extra.json").unlink()
            (bundle / "link.json").symlink_to("member.json")
            with self.assertRaisesRegex(a.AdmissionRefused, "bundle_symlink_present"):
                a._bundle_inventory(bundle, pins)

    def test_pin_checker(self):
        result = subprocess.run(["python3", str(ROOT / "scripts/check-production-admission-1-0-0-pins.py")],
                                cwd=ROOT, check=False, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PRODUCTION_ADMISSION_PINS_OK", result.stdout)

    @unittest.skipUnless(BUNDLE.is_dir(), "reviewed evidence bundle not present")
    def test_reviewed_bundle_verifies_with_the_pinned_source(self):
        a.verify_package(PKG, SVC, self.pins)
        state = a.verify_evidence(BUNDLE, PKG, self.pins)
        self.assertEqual(a.digest(state["evidence"]), self.pins["evidence"]["canonical_sha256"])
        self.assertEqual(state["plan"]["source_sha256"], self.pins["evidence"]["source_sha256"])
        self.assertEqual(state["plan"]["profile_sha256"], self.pins["evidence"]["profile_sha256"])
        self.assertEqual(len(state["rows"]), 179)
        rebuilt = a._compose_record(self.pins, state)
        self.assertEqual(a.canonical(rebuilt) + b"\n", (ADM / "ADMISSION.json").read_bytes())

    @unittest.skipUnless(BUNDLE.is_dir(), "reviewed evidence bundle not present")
    def test_reviewed_bundle_manifest_is_intact(self):
        self.assertEqual(a.sha256_file(BUNDLE / "MANIFEST.sha256"),
                         "b414a7704e68b413fd6e01d37ecfbceee764edcdd732f2590ce57e4829e96a37")
        self.assertEqual(a.sha256_file(BUNDLE / "wpcg-composite-evidence-2e4f4ab7-20261203T065319Z/evidence.json"),
                         "21db07d0812253c5542a5265e69f7293f2b862523916e52e5adee7fc0aafc53f")


if __name__ == "__main__":
    unittest.main(verbosity=2)
