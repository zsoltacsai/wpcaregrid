#!/usr/bin/env python3
"""Helper 2.1.29 integrity, manifest and admission-consumer tests (synthetic only)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
ADMISSION = ROOT / "deploy/php-fpm-confinement/production-admission/1.0.2"
PREDECESSOR_ADMISSION = ROOT / "deploy/php-fpm-confinement/production-admission/1.0.2"
PRIOR_ADMISSION = ROOT / "deploy/php-fpm-confinement/production-admission/1.0.1"
ORIGINAL_ADMISSION = ROOT / "deploy/php-fpm-confinement/production-admission/1.0.0"
MANIFEST = json.loads((ROOT / "deploy/release-manifests/production-deployment-helper-2.1.29.json").read_text())
PREDECESSOR_MANIFEST = json.loads(
    (ROOT / "deploy/release-manifests/production-deployment-helper-2.1.28.json").read_text())
PINS = json.loads((ADMISSION / "PINS.json").read_text())


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


TRANSACTION = load("transaction_2126_full", "scripts/deployment_transaction_v2_1_29.py")
CONTRACT = load("contract_2126_full", "scripts/deployment_environment_contract_2_1_29.py")
BACKEND = load("backend_2126_full", "scripts/deployment_backend_v2_1_29.py")
INSTALLER = load("installer_2126_full", "scripts/install_production_helper_2_1_29.py")
CONTROLLER = load("controller_2126_full", "scripts/production_deploy_controller_2_1_29.py")

SOURCES = {
    "entrypoint_sha256": "scripts/wpcaregrid-deploy-production-priv-2_1_29.py",
    "backend_sha256": "scripts/deployment_backend_v2_1_29.py",
    "transaction_module_sha256": "scripts/deployment_transaction_v2_1_29.py",
    "environment_contract_sha256": "scripts/deployment_environment_contract_2_1_29.py",
    "release_review_policy_sha256": "scripts/release_review_policy_v3_2.py",
    "controller_sha256": "scripts/production_deploy_controller_2_1_29.py",
    "root_installer_sha256": "scripts/install_production_helper_2_1_29.py",
}


class FakeRefused(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class FakeAdmission:
    AdmissionRefused = FakeRefused

    def __init__(self, pins, consumption=None):
        self.__file__ = CONTRACT.CONFINEMENT_ADMISSION_MODULE_PATH
        self.PINS_PATH = Path(CONTRACT.CONFINEMENT_ADMISSION_PINS_PATH)
        self._pins = pins
        self._consumption = consumption
        self.calls = []

    def load_pins(self):
        self.calls.append("load_pins")
        return self._pins

    def verify_package(self, package, service, pins):
        self.calls.append(("verify_package", Path(package), Path(service)))
        return {}

    def pinned_admit_record(self, path, **kwargs):
        self.calls.append(("pinned_admit_record", Path(path), dict(kwargs)))
        return self._consumption


def exact_consumption():
    return {
        "admission_schema": 1,
        "deployment_consumption_enabled": True,
        "evidence_sha256": CONTRACT.CONFINEMENT_ADMISSION_EVIDENCE_SHA256,
        "owner_acceptance": CONTRACT.CONFINEMENT_ADMISSION_AUTHORIZATION_SHA256,
        "database_anchor_scope": "PRODUCTION",
        "package_version": "1.0.31",
    }


class ManifestTests(unittest.TestCase):
    def test_manifest_pins_all_exact_helper_sources(self):
        for key, path in SOURCES.items():
            self.assertEqual(MANIFEST[key], hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), key)
        self.assertEqual(MANIFEST["helper_version"], "2.1.29")
        self.assertEqual(MANIFEST["supersedes_helper_version"], "2.1.28")
        for version in ("2.1.26", "2.1.28"):
            self.assertIn(version, MANIFEST["coexists_with_helper_versions"])

    def test_v32_policy_is_in_the_nine_file_chain_and_exact_installed_path(self):
        policy_path = "scripts/release_review_policy_v3_2.py"
        digest = hashlib.sha256((ROOT / policy_path).read_bytes()).hexdigest()
        self.assertEqual(INSTALLER.REVIEW_POLICY_SOURCE, "release_review_policy_v3_2.py")
        self.assertEqual(INSTALLER.REVIEW_POLICY_SHA256, digest)
        self.assertEqual(MANIFEST["release_review_policy"], "V3.2")
        self.assertEqual(MANIFEST["release_review_policy_module"], policy_path)
        self.assertEqual(MANIFEST["release_review_policy_sha256"], digest)
        self.assertEqual(len(INSTALLER.SOURCE_HASHES), 9)
        self.assertEqual(INSTALLER.SOURCE_HASHES[INSTALLER.REVIEW_POLICY_SOURCE], digest)
        installed = {name: (path, mode) for name, path, mode in INSTALLER.PRODUCTION.targets()}
        self.assertEqual(installed[INSTALLER.REVIEW_POLICY_SOURCE][0],
                         Path("/usr/local/libexec/wpcaregrid-deploy/production/2.1.29/"
                              "release_review_policy_v3_2.py"))
        self.assertEqual(installed[INSTALLER.REVIEW_POLICY_SOURCE][1], 0o644)
        entrypoint = (ROOT / SOURCES["entrypoint_sha256"]).read_text()
        self.assertIn('REVIEW_POLICY = ENTRYPOINT.parent / "release_review_policy_v3_2.py"',
                      entrypoint)
        self.assertIn('module_name = "_wpcg_release_review_policy_v3_2"', entrypoint)
        backend = (ROOT / SOURCES["backend_sha256"]).read_text()
        self.assertIn('with_name("release_review_policy_v3_2.py")', backend)
        self.assertIn('_wpcg_release_review_policy_v3_2', backend)
        installer = (ROOT / SOURCES["root_installer_sha256"]).read_text()
        self.assertIn('(REVIEW_POLICY_SOURCE, self.helper_dir / '
                      '"release_review_policy_v3_2.py", 0o644)', installer)
        self.assertIn('"release_review_policy": "V3.2"', installer)
        disabled = json.loads(INSTALLER._disabled_policy())
        self.assertEqual(disabled["release_review_policy_sha256"], digest)
        self.assertEqual(INSTALLER._receipt(
            "PASS", (), {}, (), "ABSENT", INSTALLER.PRODUCTION, "ABSENT")
            ["release_review_policy"], "V3.2")

    def test_manifest_pins_the_exact_admission_artifacts(self):
        admission = MANIFEST["admission"]
        self.assertEqual(admission["package"], "deploy/php-fpm-confinement/production-admission/1.0.2")
        self.assertEqual(admission["module_sha256"],
                         hashlib.sha256((ADMISSION / "admission.py").read_bytes()).hexdigest())
        self.assertEqual(admission["pins_sha256"],
                         hashlib.sha256((ADMISSION / "PINS.json").read_bytes()).hexdigest())
        self.assertEqual(admission["record_file_sha256"],
                         hashlib.sha256((ADMISSION / "ADMISSION.json").read_bytes()).hexdigest())
        self.assertEqual(admission["package_sha256sums_sha256"],
                         hashlib.sha256((ADMISSION / "SHA256SUMS").read_bytes()).hexdigest())
        self.assertEqual(admission["record_digest"], PINS["admission_record_sha256"])
        self.assertEqual(admission["evidence_sha256"], PINS["evidence"]["canonical_sha256"])
        self.assertEqual(admission["authorization_sha256"],
                         PINS["authorization"]["authorization_sha256"])
        self.assertEqual(admission["machine_id_hash_algorithm"], "sha256-raw-bytes")
        self.assertEqual(admission["consumption"], "PINNED_ADMISSION_CONSUMER")
        self.assertFalse(admission["exact_digest_approval"])
        self.assertFalse(admission["installer_writes_record"])
        self.assertEqual(admission["record_path"],
                         "/etc/wpcaregrid-deploy/production-confinement-admission-1.0.2.json")
        self.assertEqual(MANIFEST["php_fpm_confinement_pin"]["admission"]["admission_version"], "1.0.2")

    def test_admission_pins_match_contract_installer_entrypoint_and_controller(self):
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_FILE_SHA256, MANIFEST["admission"]["record_file_sha256"])
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_RECORD_SHA256, MANIFEST["admission"]["record_digest"])
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_EVIDENCE_SHA256, MANIFEST["admission"]["evidence_sha256"])
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_AUTHORIZATION_SHA256,
                         MANIFEST["admission"]["authorization_sha256"])
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_MODULE_SHA256, MANIFEST["admission"]["module_sha256"])
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_PINS_SHA256, MANIFEST["admission"]["pins_sha256"])
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_MACHINE_ID_ALGORITHM, "sha256-raw-bytes")
        self.assertEqual(INSTALLER.ADMISSION_FILE_SHA256, MANIFEST["admission"]["record_file_sha256"])
        self.assertEqual(INSTALLER.ADMISSION_RECORD_SHA256, MANIFEST["admission"]["record_digest"])
        self.assertEqual(INSTALLER.ADMISSION_EVIDENCE_SHA256, MANIFEST["admission"]["evidence_sha256"])
        self.assertEqual(INSTALLER.ADMISSION_AUTHORIZATION_SHA256,
                         MANIFEST["admission"]["authorization_sha256"])
        self.assertEqual(INSTALLER.SOURCE_HASHES[INSTALLER.ADMISSION_MODULE_SOURCE],
                         MANIFEST["admission"]["module_sha256"])
        self.assertEqual(INSTALLER.SOURCE_HASHES[INSTALLER.ADMISSION_PINS_SOURCE],
                         MANIFEST["admission"]["pins_sha256"])
        entrypoint = (ROOT / SOURCES["entrypoint_sha256"]).read_text()
        self.assertIn(f'ADMISSION_MODULE_SHA256 = "{MANIFEST["admission"]["module_sha256"]}"', entrypoint)
        self.assertIn(f'ADMISSION_PINS_SHA256 = "{MANIFEST["admission"]["pins_sha256"]}"', entrypoint)
        self.assertIn('ADMISSION_RECORD_FILE_SHA256 = "f44af3c2', entrypoint)
        for attr, key in [("MODULE", "module_sha256"), ("PINS", "pins_sha256"),
                          ("EVIDENCE", "evidence_sha256"), ("AUTHORIZATION", "authorization_sha256")]:
            self.assertEqual(getattr(CONTROLLER, "ADMISSION_" + attr + "_SHA256"),
                             MANIFEST["admission"][key])
        self.assertEqual(CONTROLLER.ADMISSION_RECORD_SHA256, MANIFEST["admission"]["record_digest"])
        self.assertEqual(CONTROLLER.ADMISSION_FILE_SHA256, MANIFEST["admission"]["record_file_sha256"])

    def test_helper_artifact_digest_matches_installer_and_entrypoint_inputs(self):
        material = {
            "schema": 1,
            "helper_version": "2.1.29",
            "compatibility_contract": "wpcaregrid-deployment-profile-v2.2",
            **{key: MANIFEST[key] for key in (
                "entrypoint_sha256", "backend_sha256", "transaction_module_sha256",
                "environment_contract_sha256", "release_review_policy_sha256")},
            "admission_module_sha256": MANIFEST["admission"]["module_sha256"],
            "admission_pins_sha256": MANIFEST["admission"]["pins_sha256"],
        }
        digest = hashlib.sha256(json.dumps(material, sort_keys=True,
                                           separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(MANIFEST["helper_artifact_sha256"], digest)
        self.assertEqual(INSTALLER.HELPER_ARTIFACT_SHA256, digest)
        self.assertEqual(CONTROLLER.HELPER_ARTIFACT_SHA256, digest)
        self.assertEqual(BACKEND.HELPER_VERSION, "2.1.29")
        self.assertEqual(CONTRACT.CONTRACT_VERSION, "2.1.29")
        self.assertEqual(CONTROLLER.HELPER_VERSION, "2.1.29")

    def test_confinement_pin_matches_contract_installer_and_controller(self):
        pin = CONTRACT.confinement_pin()
        self.assertEqual(pin.package_version, "1.0.31")
        self.assertEqual(MANIFEST["php_fpm_confinement_pin"]["package_version"], pin.package_version)
        self.assertEqual(MANIFEST["php_fpm_confinement_pin"]["sha256sums_sha256"], pin.sha256sums_sha256)
        self.assertEqual(MANIFEST["php_fpm_confinement_pin"]["package_tree"], pin.package_tree)
        self.assertEqual(MANIFEST["php_fpm_confinement_pin"]["binding_sha256"],
                         CONTRACT.confinement_binding_sha256())
        self.assertEqual(MANIFEST["php_fpm_confinement_pin"]["files"], 10)
        self.assertEqual(MANIFEST["php_fpm_confinement_pin"]["transients"],
                         list(CONTRACT.TRANSIENT_ROLES))
        for module in (INSTALLER, CONTROLLER):
            self.assertEqual(module.CONFINEMENT_PACKAGE_VERSION, pin.package_version)
            self.assertEqual(module.CONFINEMENT_SHA256SUMS_SHA256, pin.sha256sums_sha256)
            self.assertEqual(module.CONFINEMENT_PACKAGE_TREE, pin.package_tree)
            self.assertEqual(module.CONFINEMENT_FILE_COUNT, 10)
            self.assertEqual(module.CONFINEMENT_TRANSIENT_ROLES, CONTRACT.TRANSIENT_ROLES)
            self.assertEqual(module.CONFINEMENT_BINDING_SHA256,
                             CONTRACT.confinement_binding_sha256())
            self.assertEqual(module.CONFINEMENT_CONSUMPTION, "PINNED_ADMISSION_CONSUMER")
        self.assertEqual(INSTALLER.SECCOMP_SHA256, CONTRACT.SECCOMP_FILTER_SHA256)
        self.assertEqual(INSTALLER.SECCOMP_FILTER_PATH, CONTRACT.SECCOMP_FILTER_PATH)

    def test_no_boolean_consumption_constant_exists(self):
        source = (ROOT / SOURCES["environment_contract_sha256"]).read_text()
        self.assertNotIn("CONFINEMENT_CONSUMPTION_APPROVED", source)
        self.assertNotIn("deployment_consumption_enabled = True", source)
        self.assertNotIn("deployment_consumption_enabled=True", source)
        self.assertFalse(hasattr(CONTRACT, "CONFINEMENT_CONSUMPTION_APPROVED"))

    def test_admission_consumer_verifies_the_package_before_the_record(self):
        contract = load("contract_2126_bound", "scripts/deployment_environment_contract_2_1_29.py")
        fake = FakeAdmission(PINS, exact_consumption())
        contract.bind_admission_consumer(fake)
        admitted = contract._confinement_config(contract.confinement_binding())
        self.assertEqual(admitted.package_version, "1.0.31")
        self.assertEqual(fake.calls[2][0], "verify_package")
        self.assertEqual(fake.calls[3][0], "pinned_admit_record")
        self.assertNotIn("pins", fake.calls[3][2])

    def test_wrong_admission_version_or_algorithm_is_refused(self):
        for field, value in (("version", "1.0.0"),
                             ("admission_path", "/etc/wpcaregrid-deploy/production-confinement-admission-1.0.0.json")):
            with self.subTest(field=field):
                tampered = json.loads((ADMISSION / "PINS.json").read_text())
                tampered[field] = value
                contract = load("contract_2126_tamper_" + field,
                                "scripts/deployment_environment_contract_2_1_29.py")
                with self.assertRaisesRegex(contract.EnvironmentRefused,
                                            "confinement_admission_pin_mismatch"):
                    contract.bind_admission_consumer(FakeAdmission(tampered, exact_consumption()))
        tampered = json.loads((ADMISSION / "PINS.json").read_text())
        tampered["host"]["machine_id_hash_algorithm"] = "sha256-stripped"
        contract = load("contract_2126_tamper_algo", "scripts/deployment_environment_contract_2_1_29.py")
        with self.assertRaisesRegex(contract.EnvironmentRefused,
                                    "confinement_admission_pin_mismatch"):
            contract.bind_admission_consumer(FakeAdmission(tampered, exact_consumption()))

    def test_predecessor_helper_and_admission_bytes_are_preserved(self):
        for key, path in (
                ("entrypoint_sha256", "scripts/wpcaregrid-deploy-production-priv-2_1_28.py"),
                ("backend_sha256", "scripts/deployment_backend_v2_1_28.py"),
                ("transaction_module_sha256", "scripts/deployment_transaction_v2_1_28.py"),
                ("environment_contract_sha256", "scripts/deployment_environment_contract_2_1_28.py"),
                ("controller_sha256", "scripts/production_deploy_controller_2_1_28.py"),
                ("root_installer_sha256", "scripts/install_production_helper_2_1_28.py")):
            self.assertEqual(PREDECESSOR_MANIFEST[key],
                             hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), key)
        self.assertEqual(hashlib.sha256((PREDECESSOR_ADMISSION / "admission.py").read_bytes()).hexdigest(),
                         "c74c20a7ee5650b3bac4cfa695ed34a5966133a67b28d6ec2d2e5845c0aec936")
        self.assertEqual(hashlib.sha256((PREDECESSOR_ADMISSION / "PINS.json").read_bytes()).hexdigest(),
                         "447841db022916e91f74d46bd4b7a3506be2eeb86a948b491197c60125153181")
        self.assertEqual(hashlib.sha256((PREDECESSOR_ADMISSION / "ADMISSION.json").read_bytes()).hexdigest(),
                         "f44af3c244a7e83f16c37b143a11c90f355b50f51027ec72065a276a02fc8f58")
        self.assertEqual(hashlib.sha256((PRIOR_ADMISSION / "admission.py").read_bytes()).hexdigest(),
                         "7f7f9304e7a6c792b252b315e9d5212f99137ab18b58262a3743d70b1bb65895")
        self.assertEqual(hashlib.sha256((PRIOR_ADMISSION / "PINS.json").read_bytes()).hexdigest(),
                         "97e1eb660dabaa8e44d2efea9066440a0ea05e94186ae5a8b726bd6d180bfbe2")
        self.assertEqual(hashlib.sha256((PRIOR_ADMISSION / "ADMISSION.json").read_bytes()).hexdigest(),
                         "8ce3ba47eb1e6912dca206ed1f08f6907ab906a20fdda39a772ed8b5c21bfb06")
        self.assertEqual(hashlib.sha256((ORIGINAL_ADMISSION / "admission.py").read_bytes()).hexdigest(),
                         "058e6a7c6ae81e8721e4a3d434d86c42e8603e45fd6cbed2d4d2068d814abb62")
        self.assertEqual(hashlib.sha256((ADMISSION / "admission.py").read_bytes()).hexdigest(),
                         "c74c20a7ee5650b3bac4cfa695ed34a5966133a67b28d6ec2d2e5845c0aec936")
        self.assertEqual(hashlib.sha256((ADMISSION / "PINS.json").read_bytes()).hexdigest(),
                         "447841db022916e91f74d46bd4b7a3506be2eeb86a948b491197c60125153181")
        self.assertEqual(hashlib.sha256((ADMISSION / "ADMISSION.json").read_bytes()).hexdigest(),
                         "f44af3c244a7e83f16c37b143a11c90f355b50f51027ec72065a276a02fc8f58")

    def test_policy_key_acceptance_never_builds_a_set_of_sets(self):
        transaction = TRANSACTION
        valid = {key: None for key in sorted(transaction._PHASE_B_POLICY_KEYS)}
        self.assertTrue(transaction._phase_b_policy_keys_accepted(dict(valid)))
        self.assertTrue(transaction._phase_b_policy_keys_accepted({**valid, "restore_socket": "/x"}))
        # The regression: a differing key set must return False, never raise TypeError.
        for mutated in ({k: v for k, v in valid.items() if k != "enabled"},
                        {**valid, "unknown_key": True},
                        {**valid, "restore_socket": None, "extra": 1}):
            self.assertFalse(transaction._phase_b_policy_keys_accepted(mutated))
        for value in (None, [], "policy", 7, ("schema",)):
            self.assertFalse(transaction._phase_b_policy_keys_accepted(value))

    def test_policy_key_acceptance_is_used_by_the_real_loader(self):
        source = (ROOT / SOURCES["transaction_module_sha256"]).read_text()
        self.assertIn("_phase_b_policy_keys_accepted(policy)", source)
        self.assertNotIn("set(policy) in {", source)
        self.assertNotIn("in {keys, keys | ", source)

    def test_trigger_bearing_restore_uses_the_reviewed_admin_path(self):
        source = (ROOT / SOURCES["backend_sha256"]).read_text()
        self.assertIn("_phase2b_restore_with_definer(", source)
        self.assertIn("import_credential=admin", source)
        self.assertNotIn("_phase2b_cleanup_accounts", source)
        self.assertIn("_phase2b_close_isolated_environment(", source)
        # Schema removal must be in the close helper before the account release.
        close = source.split("def _phase2b_close_isolated_environment(", 1)[1].split("\ndef ", 1)[0]
        self.assertLess(close.index("_cleanup_isolated_databases_verified"),
                        close.index("_phase2b_release_definer_accounts"))

    def test_defaults_remain_disabled_and_activation_needs_the_record(self):
        self.assertEqual(MANIFEST["phase_b_default"], "DISABLED")
        self.assertEqual(MANIFEST["production_activation"],
                         "ENABLED_POLICY_REQUIRES_EXACT_ADMISSION_RECORD_AND_HOST_VERIFICATION")
        self.assertEqual(MANIFEST["phase2b_rehearsal"]["scope"], "ISOLATED_RESTORE_SCHEMA_ONLY")
        self.assertFalse(INSTALLER._disabled_policy().endswith(b'"enabled":true}\n'))

    def test_docs_pin_table_matches_manifest(self):
        doc = (ROOT / "docs/PRODUCTION_HELPER_INSTALL_2_1_29.md").read_text()
        start = doc.rfind("| Artifact | SHA-256 |")
        self.assertGreater(start, 0, "2.1.29 pin table missing")
        block = doc[start:]
        for key, path in SOURCES.items():
            digest = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
            self.assertIn(f"| `{path}` | `{digest}` |", block, key)
        self.assertIn(f"| `helper artifact digest` | `{MANIFEST['helper_artifact_sha256']}` |", block)
        self.assertIn(f"| `deploy/php-fpm-confinement/production-admission/1.0.2/admission.py` "
                      f"| `{MANIFEST['admission']['module_sha256']}` |", block)
        self.assertIn(f"| `deploy/php-fpm-confinement/production-admission/1.0.2/PINS.json` "
                      f"| `{MANIFEST['admission']['pins_sha256']}` |", block)
        self.assertIn(f"| `deploy/php-fpm-confinement/production-admission/1.0.2/ADMISSION.json` "
                      f"| `{MANIFEST['admission']['record_file_sha256']}` |", block)


if __name__ == "__main__":
    unittest.main(verbosity=2)
