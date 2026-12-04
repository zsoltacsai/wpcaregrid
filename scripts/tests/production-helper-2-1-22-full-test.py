#!/usr/bin/env python3
"""Helper 2.1.22 integrity, manifest and admission-consumer tests (synthetic only)."""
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
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
# The commit that introduced the reviewed 1.0.0 admission package. Helper 2.1.22
# must not modify it or any installed predecessor helper/package byte.
BASE = "e534022702fc4b5b4ed6cd415b6e421fd57d125e"
ADMISSION = ROOT / "deploy/php-fpm-confinement/production-admission/1.0.0"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_contract(name):
    return load(name, "scripts/deployment_environment_contract_2_1_22.py")


CONTRACT = load("contract_2122_full", "scripts/deployment_environment_contract_2_1_22.py")
BACKEND = load("backend_2122_full", "scripts/deployment_backend_v2_1_22.py")
INSTALLER = load("installer_2122_full", "scripts/install_production_helper_2_1_22.py")
CONTROLLER = load("controller_2122_full", "scripts/production_deploy_controller_2_1_22.py")
MANIFEST = json.loads((ROOT / "deploy/release-manifests/production-deployment-helper-2.1.22.json").read_text())
PINS = json.loads((ADMISSION / "PINS.json").read_text())
RECORD = json.loads((ADMISSION / "ADMISSION.json").read_text())

SOURCES = {
    "entrypoint_sha256": "scripts/wpcaregrid-deploy-production-priv-2_1_22.py",
    "backend_sha256": "scripts/deployment_backend_v2_1_22.py",
    "transaction_module_sha256": "scripts/deployment_transaction_v2_1_22.py",
    "environment_contract_sha256": "scripts/deployment_environment_contract_2_1_22.py",
    "release_review_policy_sha256": "scripts/release_review_policy_v3_1.py",
    "controller_sha256": "scripts/production_deploy_controller_2_1_22.py",
    "root_installer_sha256": "scripts/install_production_helper_2_1_22.py",
}


class FakeRefused(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class FakeAdmission:
    """A structurally valid stand-in for the pinned module; never used in production."""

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
        if isinstance(self._consumption, BaseException):
            raise self._consumption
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

    def test_manifest_pins_the_exact_admission_artifacts(self):
        admission = MANIFEST["admission"]
        self.assertEqual(admission["module_sha256"],
                         hashlib.sha256((ADMISSION / "admission.py").read_bytes()).hexdigest())
        self.assertEqual(admission["pins_sha256"],
                         hashlib.sha256((ADMISSION / "PINS.json").read_bytes()).hexdigest())
        self.assertEqual(admission["record_file_sha256"],
                         hashlib.sha256((ADMISSION / "ADMISSION.json").read_bytes()).hexdigest())
        self.assertEqual(admission["package_sha256sums_sha256"],
                         hashlib.sha256((ADMISSION / "SHA256SUMS").read_bytes()).hexdigest())
        for key in ("module_source", "pins_source", "record_source"):
            self.assertTrue((ROOT / admission[key]).is_file(), key)
        self.assertEqual(admission["record_digest"], PINS["admission_record_sha256"])
        self.assertEqual(admission["evidence_sha256"], PINS["evidence"]["canonical_sha256"])
        self.assertEqual(admission["authorization_sha256"],
                         PINS["authorization"]["authorization_sha256"])
        self.assertEqual(admission["consumption"], "PINNED_ADMISSION_CONSUMER")
        self.assertFalse(admission["exact_digest_approval"])
        self.assertFalse(admission["installer_writes_record"])
        self.assertEqual(admission["module_installed_name"], "confinement_admission.py")
        self.assertEqual(admission["pins_installed_name"], "PINS.json")
        self.assertEqual(MANIFEST["php_fpm_confinement_pin"]["admission"],
                         {key: admission[key] for key in (
                             "record_path", "record_file_sha256", "record_digest", "evidence_sha256",
                             "authorization_sha256", "exact_digest_approval")})

    def test_admission_pins_match_contract_installer_entrypoint_and_controller(self):
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_FILE_SHA256, MANIFEST["admission"]["record_file_sha256"])
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_RECORD_SHA256, MANIFEST["admission"]["record_digest"])
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_EVIDENCE_SHA256, MANIFEST["admission"]["evidence_sha256"])
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_AUTHORIZATION_SHA256,
                         MANIFEST["admission"]["authorization_sha256"])
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_MODULE_SHA256, MANIFEST["admission"]["module_sha256"])
        self.assertEqual(CONTRACT.CONFINEMENT_ADMISSION_PINS_SHA256, MANIFEST["admission"]["pins_sha256"])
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
        self.assertEqual(CONTROLLER.ADMISSION_RECORD_SHA256, MANIFEST["admission"]["record_digest"])
        self.assertEqual(CONTROLLER.ADMISSION_FILE_SHA256, MANIFEST["admission"]["record_file_sha256"])

    def test_helper_artifact_digest_matches_installer_and_entrypoint_inputs(self):
        material = {
            "schema": 1,
            "helper_version": "2.1.22",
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

    def test_service_source_and_seccomp_are_bound_explicitly(self):
        pin = MANIFEST["php_fpm_confinement_pin"]
        self.assertEqual(pin["service_source"]["package_version"], "1.0.30")
        self.assertEqual(pin["service_source"],
                         dict(CONTRACT.confinement_binding()["service_source"]))
        self.assertEqual(pin["seccomp"], dict(CONTRACT.seccomp_binding()))
        self.assertEqual(pin["seccomp"]["credential_identity"]["uid"], 33)
        self.assertEqual(pin["seccomp"]["credential_identity"]["gid"], 33)
        self.assertEqual(pin["seccomp"]["credential_identity"]["supplementary_groups"], [33])
        self.assertEqual(pin["seccomp"]["credential_identity"]["capability_sets"],
                         ["CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"])
        self.assertEqual(pin["seccomp"]["util_linux"]["pinned_snapshot_version"],
                         "2.41.3-3ubuntu2")
        self.assertIn("--bounding-set=-all", pin["seccomp"]["chain"][0])
        self.assertEqual(BACKEND.SECCOMP_FILTER_PATH, Path(CONTRACT.SECCOMP_FILTER_PATH))
        self.assertEqual(BACKEND.SECCOMP_FILTER_SHA256, CONTRACT.SECCOMP_FILTER_SHA256)
        self.assertEqual(INSTALLER.SECCOMP_SHA256, CONTRACT.SECCOMP_FILTER_SHA256)
        self.assertEqual(CONTROLLER.SECCOMP_FILTER_SHA256, CONTRACT.SECCOMP_FILTER_SHA256)
        self.assertEqual(INSTALLER.SECCOMP_FILTER_PATH, CONTRACT.SECCOMP_FILTER_PATH)

    def test_no_boolean_consumption_constant_exists(self):
        source = (ROOT / "scripts/deployment_environment_contract_2_1_22.py").read_text()
        self.assertNotIn("CONFINEMENT_CONSUMPTION_APPROVED", source)
        self.assertNotIn("deployment_consumption_enabled = True", source)
        self.assertNotIn("deployment_consumption_enabled=True", source)
        self.assertFalse(hasattr(CONTRACT, "CONFINEMENT_CONSUMPTION_APPROVED"))

    def test_enabled_confinement_is_refused_until_the_consumer_is_bound(self):
        contract = load_contract("contract_2122_unbound")
        with self.assertRaises(contract.EnvironmentRefused) as caught:
            contract._confinement_config(contract.confinement_binding())
        self.assertEqual(str(caught.exception), "confinement_admission_not_bound")

    def test_exact_admission_consumer_admits_the_exact_binding(self):
        contract = load_contract("contract_2122_bound_ok")
        fake = FakeAdmission(PINS, exact_consumption())
        contract.bind_admission_consumer(fake)
        admitted = contract._confinement_config(contract.confinement_binding())
        self.assertEqual(admitted.package_version, "1.0.31")
        self.assertEqual(fake.calls[0], "load_pins")
        self.assertEqual(fake.calls[1], "load_pins")
        self.assertEqual(fake.calls[2][0], "verify_package")
        # verify_package must precede the record consumer, which can execute
        # the pinned composite.py through host_check.
        self.assertEqual(fake.calls[2][1], Path(contract.CONFINEMENT_ADMISSION_PACKAGE_DIR))
        self.assertEqual(fake.calls[2][2], Path(contract.CONFINEMENT_SERVICE_PACKAGE_DIR))
        self.assertEqual(fake.calls[3][0], "pinned_admit_record")
        self.assertNotIn("pins", fake.calls[3][2])

    def test_admission_consumer_tampering_is_refused(self):
        cases = [
            ("deployment_consumption_enabled", False, "confinement_admission_consumption_invalid"),
            ("evidence_sha256", "0" * 64, "confinement_admission_consumption_invalid"),
            ("owner_acceptance", "0" * 64, "confinement_admission_consumption_invalid"),
            ("database_anchor_scope", "DISPOSABLE", "confinement_admission_consumption_invalid"),
            ("package_version", "1.0.30", "confinement_admission_consumption_invalid"),
            ("admission_schema", 2, "confinement_admission_consumption_invalid"),
        ]
        for field, value, expected in cases:
            with self.subTest(field=field):
                contract = load_contract("contract_2122_tamper_" + field)
                consumption = exact_consumption()
                consumption[field] = value
                contract.bind_admission_consumer(FakeAdmission(PINS, consumption))
                with self.assertRaisesRegex(contract.EnvironmentRefused, expected):
                    contract._confinement_config(contract.confinement_binding())

    def test_missing_stale_or_tampered_record_refusals_are_preserved(self):
        for code in ("admission_record_missing", "admission_record_metadata_invalid",
                     "admission_record_file_sha_mismatch", "admission_window_closed",
                     "host_hostname_mismatch", "database_anchor_sha_mismatch"):
            with self.subTest(code=code):
                contract = load_contract("contract_2122_refuse_" + code)
                fake = FakeAdmission(PINS, FakeAdmission.AdmissionRefused(code))
                contract.bind_admission_consumer(fake)
                with self.assertRaisesRegex(
                        contract.EnvironmentRefused,
                        "confinement_admission_refused:" + code):
                    contract._confinement_config(contract.confinement_binding())

    def test_pins_must_compile_to_the_reviewed_identities(self):
        tampered = json.loads((ADMISSION / "PINS.json").read_text())
        tampered["admission_record_sha256"] = "0" * 64
        contract = load_contract("contract_2122_pins_tamper")
        with self.assertRaisesRegex(contract.EnvironmentRefused,
                                    "confinement_admission_pin_mismatch"):
            contract.bind_admission_consumer(FakeAdmission(tampered, exact_consumption()))

    def test_consumer_cannot_be_bound_twice(self):
        contract = load_contract("contract_2122_double_bind")
        contract.bind_admission_consumer(FakeAdmission(PINS, exact_consumption()))
        with self.assertRaisesRegex(contract.EnvironmentRefused,
                                    "confinement_admission_already_bound"):
            contract.bind_admission_consumer(FakeAdmission(PINS, exact_consumption()))

    def test_literal_seccomp_chain_precedes_aa_exec(self):
        prefix = BACKEND._production_cli_prefix("www-data", "www-data")
        self.assertEqual(prefix[:7], ["/usr/bin/setpriv", "--seccomp-filter",
                                      CONTRACT.SECCOMP_FILTER_PATH, "--no-new-privs",
                                      "--bounding-set=-all", "--inh-caps=-all",
                                      "--ambient-caps=-all"])
        self.assertEqual(prefix[7:12], ["--reuid", "www-data", "--regid", "www-data",
                                        "--init-groups"])
        self.assertEqual(prefix[12], "--")
        self.assertNotIn("/usr/sbin/runuser", prefix)
        self.assertEqual(BACKEND.SECCOMP_AA_EXEC, CONTRACT.SECCOMP_AA_EXEC)
        self.assertEqual(tuple(prefix[4:7]), CONTRACT.SECCOMP_CAPABILITY_DROP)
        self.assertEqual((CONTRACT.SECCOMP_RUN_AS_UID, CONTRACT.SECCOMP_RUN_AS_GID,
                          CONTRACT.SECCOMP_SUPPLEMENTARY_GROUPS), (33, 33, (33,)))

    def test_immediate_predecessor_metadata(self):
        self.assertEqual(MANIFEST['supersedes_helper_version'], '2.1.21')
        self.assertIn('2.1.21', MANIFEST['coexists_with_helper_versions'])

    def test_defaults_remain_disabled_and_activation_needs_the_record(self):
        self.assertEqual(MANIFEST["phase_b_default"], "DISABLED")
        self.assertEqual(MANIFEST["production_activation"],
                         "ENABLED_POLICY_REQUIRES_EXACT_ADMISSION_RECORD_AND_HOST_VERIFICATION")
        self.assertEqual(MANIFEST["phase2b_rehearsal"]["scope"], "ISOLATED_RESTORE_SCHEMA_ONLY")
        self.assertEqual(MANIFEST["phase2b_rehearsal"]["target_boundary"],
                         "DBA_HANDOFF_REQUIRED unchanged; the pair is refused on the target before any migration argv")

    def test_docs_pin_table_matches_manifest(self):
        doc = (ROOT / "docs/PRODUCTION_HELPER_INSTALL_2_1_22.md").read_text()
        start = doc.rfind("| Artifact | SHA-256 |")
        block = doc[start:]
        for key, path in SOURCES.items():
            digest = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
            self.assertEqual(MANIFEST[key], digest, key)
            self.assertIn(f"| `{path}` | `{digest}` |", block, key)
        self.assertIn(f"| `helper artifact digest` | `{MANIFEST['helper_artifact_sha256']}` |", block)
        self.assertIn(f"| `deploy/php-fpm-confinement/production-admission/1.0.0/admission.py` "
                      f"| `{MANIFEST['admission']['module_sha256']}` |", block)
        self.assertIn(f"| `deploy/php-fpm-confinement/production-admission/1.0.0/PINS.json` "
                      f"| `{MANIFEST['admission']['pins_sha256']}` |", block)
        self.assertIn(f"| `deploy/php-fpm-confinement/production-admission/1.0.0/ADMISSION.json` "
                      f"| `{MANIFEST['admission']['record_file_sha256']}` |", block)
        activation = (ROOT / "docs/PRODUCTION_CONFINEMENT_ACTIVATION_1_0_0.md").read_text()
        for text in (doc, activation):
            self.assertIn(f"expected={MANIFEST['root_installer_sha256']}", text)

    def test_required_profiles_directory_invariant_is_nonwritable_not_exact_mode(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            profiles = root / "etc/wpcaregrid-deploy/profiles"
            profiles.mkdir(parents=True)
            layout = replace(INSTALLER.PRODUCTION, root_uid=os.getuid(), root_gid=os.getgid(),
                             extra={"test_root": root})
            self.assertIn("/etc/wpcaregrid-deploy/profiles",
                          {str(path) for path in INSTALLER.PRODUCTION.required_dirs})
            for mode in (0o755, 0o700):
                os.chmod(profiles, mode)
                INSTALLER._check_parent_chain(profiles, layout)
            os.chmod(profiles, 0o775)
            with self.assertRaisesRegex(INSTALLER.InstallError,
                                        "directory_writable_by_group_or_other"):
                INSTALLER._check_parent_chain(profiles, layout)

    def test_predecessor_helper_package_and_admission_bytes_are_untouched(self):
        changed = subprocess.run(
            ["git", "diff", "--name-only", BASE, "--",
             "deploy/php-fpm-confinement/1.0.30",
             "deploy/php-fpm-confinement/1.0.31",
             # Protect the version consumed by this predecessor, not future successors.
             "deploy/php-fpm-confinement/production-admission/1.0.0",
             "deploy/release-manifests/production-deployment-helper-2.1.21.json",
             "deploy/release-manifests/confinement-admission-1.0.0.json",
             "scripts/deployment_backend_v2_1_20.py", "scripts/deployment_transaction_v2_1_20.py",
             "scripts/deployment_environment_contract_2_1_20.py",
             "scripts/install_production_helper_2_1_20.py",
             "scripts/production_deploy_controller_2_1_20.py",
             "scripts/wpcaregrid-deploy-production-priv-2_1_20.py",
             "scripts/deployment_backend_v2_1_21.py", "scripts/deployment_transaction_v2_1_21.py",
             "scripts/deployment_environment_contract_2_1_21.py",
             "scripts/install_production_helper_2_1_21.py",
             "scripts/production_deploy_controller_2_1_21.py",
             "scripts/wpcaregrid-deploy-production-priv-2_1_21.py"],
            cwd=ROOT, text=True, capture_output=True, check=True).stdout
        self.assertEqual(set(changed.splitlines()), set())

    def test_rehearsal_contract_is_exact_and_uses_the_new_profile(self):
        self.assertEqual(CONTRACT.PHASE2B_CLI_PROFILE, "wpcaregrid-php-cli-production-phase2b")
        self.assertEqual(CONTRACT.ISOLATED_DATABASE_SOCKET,
                         "/run/mysqld/wpcaregrid-production-restore.sock")
        self.assertIn("production-phase2b-cli", CONTRACT.TRANSIENT_ROLES)
        self.assertEqual(BACKEND._ENVIRONMENT_MODULE.CONTRACT_VERSION, "2.1.22")
        self.assertTrue(hasattr(BACKEND, "_begin_phase2b_rehearsal"))
        self.assertTrue(hasattr(BACKEND, "_verify_phase2b_rehearsal"))
        self.assertTrue(hasattr(BACKEND, "_finish_phase2b_rehearsal"))
        self.assertTrue(hasattr(BACKEND, "_verify_isolated_database_socket"))
        self.assertTrue(hasattr(BACKEND, "_phase2b_isolated_identity"))
        self.assertEqual(CONTRACT.ISOLATED_DATABASE_UNIT,
                         "mysql@wpcaregrid-production-restore.service")
        verifier_migration = (ROOT / "database/migrations"
                              / f"{BACKEND.PHASE2B_DEFINER_VERIFIER_MIGRATION}.php")
        self.assertTrue(verifier_migration.is_file())
        self.assertIn("phase2b_trigger_pair_target_refused",
                      (ROOT / "scripts/deployment_backend_v2_1_22.py").read_text())

    def test_required_ci_jobs_unchanged(self):
        self.assertEqual(BACKEND.REQUIRED_CI_JOBS, (
            "Quality (lint, style, dependencies, build, secrets)",
            "Connector tests in WordPress (PHP 8.4, sqlite)",
            "Connector tests in WordPress (PHP 8.4, mysql)",
            "Connector tests in WordPress (PHP 8.4, mariadb)",
            "Server tests (PHP 8.5, mysql)",
            "Server SQLite regression gate (PHP 8.5)"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
