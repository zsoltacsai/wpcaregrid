#!/usr/bin/env python3
"""Helper 2.1.29 fresh-admission binding, tamper and installer-coexistence tests."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
ADMISSION = ROOT / "deploy/php-fpm-confinement/production-admission/1.0.2"
PREDECESSOR_ADMISSION = ROOT / "deploy/php-fpm-confinement/production-admission/1.0.1"
PKG = ROOT / "deploy/php-fpm-confinement/1.0.31"
SVC = ROOT / "deploy/php-fpm-confinement/1.0.30"
MANIFEST = json.loads(
    (ROOT / "deploy/release-manifests/production-deployment-helper-2.1.29.json").read_text())
PINS = json.loads((ADMISSION / "PINS.json").read_text())
REVIEW = Path("/home/zsolt/.local/state/wpcaregrid/postmaint-a54589b3")
BUNDLE = REVIEW / "wpcg-reviewed-bundle-postmaint-a54589b3"
HOST_IDENTITY = REVIEW / "host-identity.json"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ADM = load("admission_2127_binding", ADMISSION / "admission.py")
CONTRACT = load("contract_2127_binding", "scripts/deployment_environment_contract_2_1_29.py")
INSTALLER = load("installer_2127_binding", "scripts/install_production_helper_2_1_29.py")
CONTROLLER = load("controller_2127_binding", "scripts/production_deploy_controller_2_1_29.py")


class FakeRefused(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class FakeAdmission:
    AdmissionRefused = FakeRefused

    def __init__(self, pins):
        self.__file__ = CONTRACT.CONFINEMENT_ADMISSION_MODULE_PATH
        self.PINS_PATH = Path(CONTRACT.CONFINEMENT_ADMISSION_PINS_PATH)
        self._pins = pins
        self.calls = []

    def load_pins(self):
        self.calls.append("load_pins")
        return self._pins

    def verify_package(self, package, service, pins):
        self.calls.append("verify_package")
        return {}

    def pinned_admit_record(self, path, **kwargs):
        self.calls.append("pinned_admit_record")
        return {
            "admission_schema": 1,
            "deployment_consumption_enabled": True,
            "evidence_sha256": CONTRACT.CONFINEMENT_ADMISSION_EVIDENCE_SHA256,
            "owner_acceptance": CONTRACT.CONFINEMENT_ADMISSION_AUTHORIZATION_SHA256,
            "database_anchor_scope": "PRODUCTION",
            "package_version": "1.0.31",
        }


class CompiledPinTests(unittest.TestCase):
    def test_compiled_three_digests_match_the_1_0_2_artifacts(self):
        module_sha = hashlib.sha256((ADMISSION / "admission.py").read_bytes()).hexdigest()
        pins_sha = hashlib.sha256((ADMISSION / "PINS.json").read_bytes()).hexdigest()
        record_sha = hashlib.sha256((ADMISSION / "ADMISSION.json").read_bytes()).hexdigest()
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_MODULE_SHA256, module_sha)
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_PINS_SHA256, pins_sha)
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_RECORD_SHA256, PINS["admission_record_sha256"])
        self.assertEqual(CONTROLLER.ADMISSION_MODULE_SHA256, module_sha)
        self.assertEqual(CONTROLLER.ADMISSION_PINS_SHA256, pins_sha)
        self.assertEqual(CONTROLLER.ADMISSION_RECORD_SHA256, PINS["admission_record_sha256"])
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_FILE_SHA256, record_sha)
        self.assertEqual(CONTROLLER.ADMISSION_FILE_SHA256, record_sha)
        self.assertEqual(INSTALLER.SOURCE_HASHES[INSTALLER.ADMISSION_MODULE_SOURCE], module_sha)
        self.assertEqual(INSTALLER.SOURCE_HASHES[INSTALLER.ADMISSION_PINS_SOURCE], pins_sha)
        self.assertEqual(INSTALLER.ADMISSION_FILE_SHA256, record_sha)
        self.assertEqual(INSTALLER.ADMISSION_RECORD_SHA256, PINS["admission_record_sha256"])
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_EVIDENCE_SHA256,
                         "232455c28db44b8bc5b00b617f312f9834e9397ee8e1b15ed3bf3d29ece6d6df")
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_KERNEL, "7.0.0-44-generic")

    def test_binding_refuses_old_or_wrong_kernel_pins_before_the_record(self):
        for field, value in (("version", "1.0.1"),
                             ("admission_path",
                              "/etc/wpcaregrid-deploy/production-confinement-admission-1.0.1.json")):
            with self.subTest(field=field):
                pins = json.loads((ADMISSION / "PINS.json").read_text())
                pins[field] = value
                contract = load("contract_2127_old_" + field,
                                "scripts/deployment_environment_contract_2_1_29.py")
                with self.assertRaisesRegex(contract.EnvironmentRefused,
                                            "confinement_admission_pin_mismatch"):
                    contract.bind_admission_consumer(FakeAdmission(pins))
        pins = json.loads((ADMISSION / "PINS.json").read_text())
        pins["evidence"]["kernel"] = "7.0.0-43-generic"
        contract = load("contract_2127_old_kernel",
                        "scripts/deployment_environment_contract_2_1_29.py")
        with self.assertRaisesRegex(contract.EnvironmentRefused,
                                    "confinement_admission_pin_mismatch"):
            contract.bind_admission_consumer(FakeAdmission(pins))

    def test_binding_verifies_package_before_the_record(self):
        contract = load("contract_2127_order", "scripts/deployment_environment_contract_2_1_29.py")
        fake = FakeAdmission(PINS)
        contract.bind_admission_consumer(fake)
        contract._confinement_config(contract.confinement_binding())
        self.assertEqual(fake.calls[2], "verify_package")
        self.assertEqual(fake.calls[3], "pinned_admit_record")


@unittest.skipUnless(BUNDLE.is_dir(), "reviewed evidence bundle not present")
class AdmissionProofTests(unittest.TestCase):
    def test_deterministic_record_matches_committed_bytes(self):
        state = ADM.verify_evidence(BUNDLE, PKG, PINS)
        rebuilt = ADM._compose_record(PINS, state)
        self.assertEqual(ADM.canonical(rebuilt) + b"\n", (ADMISSION / "ADMISSION.json").read_bytes())

    def test_real_bundle_and_supplemental_host_identity(self):
        state = ADM.verify_evidence(BUNDLE, PKG, PINS)
        self.assertEqual(ADM.digest(state["evidence"]), PINS["evidence"]["canonical_sha256"])
        self.assertEqual(state["plan"]["run_id"], PINS["evidence"]["run_id"])
        self.assertEqual(state["report"]["outer_wrapper_exit"], 2)
        self.assertEqual(state["final_health"]["frozen"], [])
        supplement = ADM.verify_supplemental_host_identity(HOST_IDENTITY, PINS)
        self.assertEqual(supplement["boot_id"], PINS["evidence"]["boot_id"])

    def test_record_tamper_and_old_proof_are_refused(self):
        raw = (ADMISSION / "ADMISSION.json").read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "record.json"
            path.write_bytes(raw.replace(b'"live":92', b'"live":91'))
            with self.assertRaisesRegex(ADM.AdmissionRefused,
                                        "admission_record_file_sha_mismatch"):
                ADM.check_record(path, PINS, require_root=False)
        with self.assertRaises(ADM.AdmissionRefused):
            ADM.check_record(PREDECESSOR_ADMISSION / "ADMISSION.json", PINS, require_root=False)

    def test_wrong_kernel_record_is_refused(self):
        record = json.loads((ADMISSION / "ADMISSION.json").read_text())
        record["host"]["kernel"] = "7.0.0-43-generic"
        record["record_sha256"] = ADM.digest({k: v for k, v in record.items() if k != "record_sha256"})
        raw = ADM.canonical(record) + b"\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "record.json"
            path.write_bytes(raw)
            pins = json.loads((ADMISSION / "PINS.json").read_text())
            pins["admission_file_sha256"] = hashlib.sha256(raw).hexdigest()
            pins["admission_record_sha256"] = record["record_sha256"]
            with self.assertRaisesRegex(ADM.AdmissionRefused,
                                        "admission_record_host_mismatch"):
                ADM.check_record(path, pins, require_root=False)


class InstallerCoexistenceTests(unittest.TestCase):
    def test_predecessor_2_1_27_is_not_a_target_of_2_1_29(self):
        targets = {name: (path, mode) for name, path, mode in INSTALLER.PRODUCTION.targets()}
        self.assertEqual(len(targets), 10)
        self.assertEqual(targets[INSTALLER.SECCOMP_SOURCE][0],
                         Path("/usr/lib/wpcaregrid/seccomp/netlink-deny-x86_64.bpf"))
        for name, (path, mode) in targets.items():
            if name in {INSTALLER.SECCOMP_SOURCE, "policy"}:
                continue
            self.assertIn("/2.1.29/", str(path), name)
            self.assertNotIn("/2.1.27/", str(path), name)
        self.assertEqual(INSTALLER.PRODUCTION.policy,
                         Path("/etc/wpcaregrid-deploy/profiles/production-v2.1.29.json"))
        self.assertEqual(INSTALLER.REVIEW_POLICY_SOURCE, "release_review_policy_v3_2.py")
        self.assertEqual(INSTALLER.REVIEW_POLICY_SHA256,
                         hashlib.sha256((ROOT / "scripts/release_review_policy_v3_2.py").read_bytes()).hexdigest())
        predecessor = json.loads(
            (ROOT / "deploy/release-manifests/production-deployment-helper-2.1.28.json").read_text())
        self.assertEqual(predecessor["helper_version"], "2.1.28")
        self.assertEqual(MANIFEST["helper_version"], "2.1.29")
        self.assertEqual(hashlib.sha256((ROOT / MANIFEST["entrypoint"]).read_bytes()).hexdigest(),
                         MANIFEST["entrypoint_sha256"])
        self.assertNotEqual(predecessor["entrypoint_sha256"], MANIFEST["entrypoint_sha256"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
