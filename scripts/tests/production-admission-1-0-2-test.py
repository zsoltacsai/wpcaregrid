#!/usr/bin/env python3
"""Source tests for the 1.0.2 fresh post-upgrade consumer admission."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
ADM = ROOT / "deploy/php-fpm-confinement/production-admission/1.0.2"
PREDECESSOR = ROOT / "deploy/php-fpm-confinement/production-admission/1.0.1"
ORIGINAL = ROOT / "deploy/php-fpm-confinement/production-admission/1.0.0"
PKG = ROOT / "deploy/php-fpm-confinement/1.0.31"
SVC = ROOT / "deploy/php-fpm-confinement/1.0.30"
REVIEW = Path("/home/zsolt/.local/state/wpcaregrid/postmaint-a54589b3")
BUNDLE = REVIEW / "wpcg-reviewed-bundle-postmaint-a54589b3"
HOST_IDENTITY = REVIEW / "host-identity.json"
HOST_RECEIPT = REVIEW / "host-identity-receipt.txt"
FIXED_NOW = datetime(2026, 12, 3, 18, tzinfo=timezone.utc)
MACHINE_ID_RAW = b"0123456789abcdef0123456789abcdef\n"
NEW_CANONICAL = "232455c28db44b8bc5b00b617f312f9834e9397ee8e1b15ed3bf3d29ece6d6df"
OLD_CANONICAL = "04be06a291fca8d32af284044bbfd0741677b65771c36aaebcbbc5172148cd40"
NEW_RUN = "50c77fd0b29e54b26e13e3880c46a83bfc75b0b2e4af433be59ec9823b9727b5"
OLD_RUN = "7132f509d77c5db153747ea96d9091c7505a86c5610086b1d9bddc4d6a8d33ad"


def load_module():
    spec = importlib.util.spec_from_file_location("wpcg_admission_102_test", ADM / "admission.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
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
        self.assertEqual(record["version"], "1.0.2")
        self.assertEqual(record["result"], "CONFINEMENT_CONSUMPTION_ADMITTED")
        self.assertEqual(record["host"]["attestation"],
                         "PINNED_FROM_VERIFIED_SUPPLEMENTAL_HOST_IDENTITY_NOT_HOST_MEASURED")
        self.assertEqual(record["host"]["supplemental"], self.pins["evidence"]["host_identity"])
        self.assertEqual(record["host"]["machine_id_hash_algorithm"], "sha256-raw-bytes")
        self.assertEqual(record["verification"]["database_anchor_at_build"],
                         "PINNED_FROM_EVIDENCE_NOT_HOST_MEASURED")
        self.assertIn("machine_id_sha256_raw_bytes",
                      record["verification"]["host_checks_required_at_consumption"])

    def test_offline_check_accepts_exact_committed_record(self):
        record = a.check_record(ADM / "ADMISSION.json", self.pins, require_root=False, now=FIXED_NOW)
        self.assertEqual(record["evidence"]["canonical_sha256"], NEW_CANONICAL)
        self.assertEqual(record["evidence"]["run_id"], NEW_RUN)
        self.assertEqual(record["consumption"]["deployment_consumption_enabled"], True)
        self.assertEqual(record["authorization"]["exact_digest_approval"], False)

    def test_fresh_evidence_is_not_the_old_proof(self):
        self.assertNotEqual(self.pins["evidence"]["canonical_sha256"], OLD_CANONICAL)
        self.assertNotEqual(self.pins["evidence"]["run_id"], OLD_RUN)
        self.assertEqual(self.pins["evidence"]["kernel"], "7.0.0-44-generic")
        self.assertEqual(self.pins["evidence"]["source_git_sha"],
                         "a54589b3fb11396fe997d7b3a7ff1dda66ca6030")
        self.assertEqual(self.pins["evidence"]["source_archive_sha256"],
                         "a644afd15fbff00ba1ebeef8b03224345f67f6a6c65ac85e6b566e5ab24ef9af")

    def test_wrapper_exit_two_limitation_is_recorded_without_weakening_checks(self):
        wrapper = self.pins["evidence"]["wrapper"]
        self.assertEqual(wrapper["exit_code"], 2)
        self.assertEqual(wrapper["collector_exit_code"], 0)
        self.assertEqual(wrapper["canary_revert_exit_code"], 0)
        self.assertEqual(wrapper["fixture_revert_exit_code"], 0)
        self.assertEqual(wrapper["post_revert_fixture_check_exit_code"], 2)
        self.assertFalse(wrapper["exit_zero_fabricated"])
        self.assertFalse(wrapper["cleanup_receipt_fabricated"])
        self.assertTrue(wrapper["final_health_independent"])
        record = json.loads((ADM / "ADMISSION.json").read_text())
        self.assertEqual(record["verification"]["measurement_wrapper"], {
            "exit_code": 2, "collector_exit_code": 0, "canary_revert_exit_code": 0,
            "fixture_revert_exit_code": 0, "post_revert_fixture_check_exit_code": 2,
            "exit_zero_fabricated": False, "cleanup_receipt_fabricated": False,
            "independent_final_health_verified": True, "limitation": wrapper["limitation"],
        })
        # The row verifier, cleanup and evidence pins are still fully required.
        self.assertTrue(record["verification"]["bundle_manifest_verified"])
        self.assertTrue(record["verification"]["canonical_evidence_verified"])
        self.assertEqual(record["evidence"]["row_count"], 179)

    def test_raw_machine_id_bytes_include_the_trailing_newline(self):
        digest = a.verify_machine_id(
            {"machine_id_hash_algorithm": "sha256-raw-bytes",
             "machine_id_sha256": hashlib.sha256(MACHINE_ID_RAW).hexdigest()},
            MACHINE_ID_RAW)
        self.assertEqual(digest, hashlib.sha256(MACHINE_ID_RAW).hexdigest())
        self.assertNotEqual(digest, hashlib.sha256(MACHINE_ID_RAW.strip()).hexdigest())

    def test_wrong_kernel_is_refused(self):
        host = {"hostname": "stg1.wpcaregrid.com",
                "machine_id_hash_algorithm": "sha256-raw-bytes",
                "machine_id_sha256": hashlib.sha256(MACHINE_ID_RAW).hexdigest(),
                "arch": "x86_64", "kernel": "7.0.0-44-generic"}
        window = {"not_before_utc": "2026-12-03T16:17:18Z",
                  "not_after_utc": "2027-01-31T23:59:59Z"}
        with self.assertRaisesRegex(a.AdmissionRefused, "host_kernel_mismatch"):
            a.verify_host_identity(host, window, hostname=host["hostname"],
                                   machine_id_raw=MACHINE_ID_RAW, arch=host["arch"],
                                   kernel="7.0.0-43-generic", now=FIXED_NOW)

    def test_old_kernel_pins_are_not_accepted(self):
        pins = json.loads((ADM / "PINS.json").read_text())
        pins["host"]["kernel"] = "7.0.0-43-generic"
        pins["evidence"]["kernel"] = "7.0.0-43-generic"
        pins["evidence"]["host_identity"]["kernel"] = "7.0.0-43-generic"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "PINS.json"
            path.write_text(json.dumps(pins))
            with self.assertRaisesRegex(a.AdmissionRefused, "pins_evidence_kernel_invalid"):
                a.load_pins(path)
        # A record carrying a kernel mismatch is refused before host execution.
        pins = json.loads((ADM / "PINS.json").read_text())
        record = json.loads((ADM / "ADMISSION.json").read_text())
        record["host"]["kernel"] = "7.0.0-43-generic"
        record["record_sha256"] = a.digest({k: v for k, v in record.items() if k != "record_sha256"})
        raw = a.canonical(record) + b"\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "record.json"
            path.write_bytes(raw)
            pins["admission_file_sha256"] = hashlib.sha256(raw).hexdigest()
            pins["admission_record_sha256"] = record["record_sha256"]
            with self.assertRaisesRegex(a.AdmissionRefused, "admission_record_host_mismatch"):
                a.check_record(path, pins, require_root=False)

    def test_old_1_0_1_record_is_refused(self):
        old = json.loads((PREDECESSOR / "ADMISSION.json").read_text())
        self.assertEqual(old["version"], "1.0.1")
        self.assertEqual(old["evidence"]["run_id"], OLD_RUN)
        with self.assertRaises(a.AdmissionRefused):
            a.check_record(PREDECESSOR / "ADMISSION.json", self.pins, require_root=False)

    def test_old_evidence_pins_are_refused(self):
        pins = json.loads((ADM / "PINS.json").read_text())
        pins["evidence"]["run_id"] = OLD_RUN
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "PINS.json"
            path.write_text(json.dumps(pins))
            with self.assertRaisesRegex(a.AdmissionRefused, "pins_run_id_invalid"):
                a.load_pins(path)
        pins = json.loads((ADM / "PINS.json").read_text())
        pins["evidence"]["canonical_sha256"] = OLD_CANONICAL
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "PINS.json"
            path.write_text(json.dumps(pins))
            # The old canonical can never be relabelled as the new consumption.
            with self.assertRaisesRegex(a.AdmissionRefused, "pins_consumption_invalid"):
                a.load_pins(path)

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

    def test_bundle_inventory_rejects_extra_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            member = bundle / "member.json"
            member.write_text("{}\n")
            manifest = bundle / "MANIFEST.sha256"
            manifest.write_text(hashlib.sha256(member.read_bytes()).hexdigest() + "  ./member.json\n")
            pins = {"evidence": {"bundle_manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest()}}
            self.assertEqual(a._bundle_inventory(bundle, pins),
                             {"member.json": hashlib.sha256(member.read_bytes()).hexdigest()})
            (bundle / "extra.json").write_text("{}\n")
            with self.assertRaisesRegex(a.AdmissionRefused, "bundle_inventory_mismatch"):
                a._bundle_inventory(bundle, pins)
            (bundle / "extra.json").unlink()
            (bundle / "link.json").symlink_to("member.json")
            with self.assertRaisesRegex(a.AdmissionRefused, "bundle_symlink_present"):
                a._bundle_inventory(bundle, pins)

    def test_predecessor_packages_are_byte_preserved(self):
        expected = {
            PREDECESSOR: {
                "PINS.json": "97e1eb660dabaa8e44d2efea9066440a0ea05e94186ae5a8b726bd6d180bfbe2",
                "ADMISSION.json": "8ce3ba47eb1e6912dca206ed1f08f6907ab906a20fdda39a772ed8b5c21bfb06",
                "README.md": "a163f215befb19573c3bddd60d56e8023e414f8ed98d37b9591024b76720947f",
                "admission.py": "7f7f9304e7a6c792b252b315e9d5212f99137ab18b58262a3743d70b1bb65895",
                "SHA256SUMS": "3da2277e5d5d3bd71dfe0201855f61c7751bf4b45c24dd7ddddfe5c93fade3d9",
            },
            ORIGINAL: {
                "PINS.json": "066715b1611772299fc2d46a01996529698a4213ae9f2366bea6db69f1e3182b",
                "ADMISSION.json": "3f8992e5b581202540692495cd53852301a672a4d6edaaab556cff8056e92434",
                "README.md": "13851512a792bf343853213fd52b272d7b9c121e69f2fb67ee117ba837fa558f",
                "admission.py": "058e6a7c6ae81e8721e4a3d434d86c42e8603e45fd6cbed2d4d2068d814abb62",
                "SHA256SUMS": "e45a1418b61bb7fd1e64f4b49208c37a172be6568b2c2dbfc95c18e17c741c86",
            },
        }
        for base, files in expected.items():
            for name, digest in files.items():
                self.assertEqual(hashlib.sha256((base / name).read_bytes()).hexdigest(),
                                 digest, f"{base.name}/{name}")

    def test_pin_checker(self):
        result = subprocess.run(["python3", "-B",
                                 str(ROOT / "scripts/check-production-admission-1-0-2-pins.py")],
                                cwd=ROOT, check=False, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PRODUCTION_ADMISSION_1_0_2_PINS_OK", result.stdout)

    @unittest.skipUnless(BUNDLE.is_dir(), "reviewed evidence bundle not present")
    def test_real_bundle_verifies_with_the_pinned_source(self):
        a.verify_package(PKG, SVC, self.pins)
        state = a.verify_evidence(BUNDLE, PKG, self.pins)
        self.assertEqual(a.digest(state["evidence"]), NEW_CANONICAL)
        self.assertEqual(state["plan"]["run_id"], NEW_RUN)
        self.assertEqual(state["plan"]["source_sha256"], self.pins["evidence"]["source_sha256"])
        self.assertEqual(state["plan"]["profile_sha256"], self.pins["evidence"]["profile_sha256"])
        self.assertEqual(len(state["rows"]), 179)
        self.assertEqual(state["report"]["outer_wrapper_exit"], 2)
        self.assertEqual(state["final_health"]["frozen"], [])
        rebuilt = a._compose_record(self.pins, state)
        self.assertEqual(a.canonical(rebuilt) + b"\n", (ADM / "ADMISSION.json").read_bytes())

    @unittest.skipUnless(BUNDLE.is_dir(), "reviewed evidence bundle not present")
    def test_reviewed_bundle_manifest_is_intact_and_193_members(self):
        self.assertEqual(a.sha256_file(BUNDLE / "MANIFEST.sha256"),
                         "fca5a19aca3623826ac85ca324455de2297643a6cd1728ee2450317606b7570d")
        listed = (BUNDLE / "MANIFEST.sha256").read_text().splitlines()
        self.assertEqual(len(listed), 193)
        self.assertEqual(a.sha256_file(
            BUNDLE / "wpcg-composite-evidence-postmaint-a54589b3-20261203T161718Z/evidence.json"),
            "50966f94fed0ec948eba170fd656acb45ae0bfca3c631c374c5f4418db1b9fca")

    @unittest.skipUnless(HOST_IDENTITY.is_file(), "supplemental host identity not present")
    def test_supplemental_host_identity_and_raw_receipt(self):
        value = a.verify_supplemental_host_identity(HOST_IDENTITY, self.pins)
        self.assertEqual(value["boot_id"], "f72704ef-837d-4882-ba1e-3099e32988a2")
        self.assertEqual(value["kernel"], "7.0.0-44-generic")
        self.assertEqual(value["hostname"], "stg1.wpcaregrid.com")
        if HOST_RECEIPT.is_file():
            self.assertEqual(a.verify_host_identity_receipt(HOST_RECEIPT, self.pins),
                             self.pins["evidence"]["host_identity_receipt_sha256"])

    @unittest.skipUnless(HOST_IDENTITY.is_file(), "supplemental host identity not present")
    def test_supplemental_host_identity_tamper_is_refused(self):
        value = json.loads(HOST_IDENTITY.read_text())
        value["kernel"] = "7.0.0-43-generic"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "host-identity.json"
            path.write_text(json.dumps(value))
            with self.assertRaisesRegex(a.AdmissionRefused,
                                        "supplemental_host_identity_sha_mismatch"):
                a.verify_supplemental_host_identity(path, self.pins)


if __name__ == "__main__":
    unittest.main(verbosity=2)
