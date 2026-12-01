#!/usr/bin/env python3
"""Helper 2.1.20 integrity, manifest and immutability tests (synthetic only)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
BASE = "a61790202c36ec0078ce36de674d2a58eba7b156"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


CONTRACT = load("contract_2120_full", "scripts/deployment_environment_contract_2_1_20.py")
BACKEND = load("backend_2120_full", "scripts/deployment_backend_v2_1_20.py")
INSTALLER = load("installer_2120_full", "scripts/install_production_helper_2_1_20.py")
CONTROLLER = load("controller_2120_full", "scripts/production_deploy_controller_2_1_20.py")
MANIFEST = json.loads((ROOT / "deploy/release-manifests/production-deployment-helper-2.1.20.json").read_text())

SOURCES = {
    "entrypoint_sha256": "scripts/wpcaregrid-deploy-production-priv-2_1_20.py",
    "backend_sha256": "scripts/deployment_backend_v2_1_20.py",
    "transaction_module_sha256": "scripts/deployment_transaction_v2_1_20.py",
    "environment_contract_sha256": "scripts/deployment_environment_contract_2_1_20.py",
    "release_review_policy_sha256": "scripts/release_review_policy_v3_1.py",
    "controller_sha256": "scripts/production_deploy_controller_2_1_20.py",
    "root_installer_sha256": "scripts/install_production_helper_2_1_20.py",
}


class ManifestTests(unittest.TestCase):
    def test_manifest_pins_all_exact_helper_sources(self):
        for key, path in SOURCES.items():
            self.assertEqual(MANIFEST[key], hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), key)

    def test_helper_artifact_digest_matches_installer_and_entrypoint_inputs(self):
        material = {
            "schema": 1,
            "helper_version": "2.1.20",
            "compatibility_contract": "wpcaregrid-deployment-profile-v2.2",
            **{key: MANIFEST[key] for key in (
                "entrypoint_sha256", "backend_sha256", "transaction_module_sha256",
                "environment_contract_sha256", "release_review_policy_sha256")},
        }
        digest = hashlib.sha256(json.dumps(material, sort_keys=True,
                                           separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(MANIFEST["helper_artifact_sha256"], digest)
        self.assertEqual(INSTALLER.HELPER_ARTIFACT_SHA256, digest)
        self.assertEqual(CONTROLLER.HELPER_ARTIFACT_SHA256, digest)

    def test_confinement_pin_matches_contract_installer_and_controller(self):
        pin = CONTRACT.confinement_pin()
        self.assertEqual(pin.package_version, "1.0.29")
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

    def test_immediate_predecessor_metadata(self):
        self.assertEqual(MANIFEST['supersedes_helper_version'], '2.1.19')
        self.assertIn('2.1.19', MANIFEST['coexists_with_helper_versions'])

    def test_defaults_remain_disabled_and_activation_blocked(self):
        self.assertEqual(MANIFEST["phase_b_default"], "DISABLED")
        self.assertEqual(MANIFEST["production_activation"],
                         "BLOCKED_UNTIL_CONFINEMENT_PIN_APPROVED_POLICY_AND_RECOVERY_EVIDENCE")
        self.assertEqual(MANIFEST["phase2b_rehearsal"]["scope"], "ISOLATED_RESTORE_SCHEMA_ONLY")
        self.assertEqual(MANIFEST["phase2b_rehearsal"]["target_boundary"],
                         "DBA_HANDOFF_REQUIRED unchanged; the pair is refused on the target before any migration argv")

    def test_docs_pin_table_matches_manifest(self):
        doc = (ROOT / "docs/PRODUCTION_HELPER_INSTALL_2_1_20.md").read_text()
        start = doc.rfind("| Artifact | SHA-256 |")
        block = doc[start:]
        for key, path in SOURCES.items():
            digest = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
            self.assertEqual(MANIFEST[key], digest, key)
            self.assertIn(f"| `{path}` | `{digest}` |", block, key)
        self.assertIn(f"| `helper artifact digest` | `{MANIFEST['helper_artifact_sha256']}` |", block)

    def test_immediate_predecessor_helper_and_package_bytes_are_untouched(self):
        changed = subprocess.run(
            ["git", "diff", "--name-only", BASE, "--",
             "deploy/php-fpm-confinement/1.0.29",
             "deploy/php-fpm-confinement/orchestrators/1.0.29-post-io-v1",
             "deploy/php-fpm-confinement/permission-normalize/1.0.29",
             "scripts/deployment_backend_v2_1_19.py", "scripts/deployment_transaction_v2_1_19.py",
             "scripts/deployment_environment_contract_2_1_19.py",
             "scripts/install_production_helper_2_1_19.py",
             "scripts/production_deploy_controller_2_1_19.py",
             "scripts/wpcaregrid-deploy-production-priv-2_1_19.py",
             "deploy/release-manifests/production-deployment-helper-2.1.19.json"],
            cwd=ROOT, text=True, capture_output=True, check=True).stdout
        self.assertEqual(changed, "")

    def test_rehearsal_contract_is_exact_and_uses_the_new_profile(self):
        self.assertEqual(CONTRACT.PHASE2B_CLI_PROFILE, "wpcaregrid-php-cli-production-phase2b")
        self.assertEqual(CONTRACT.ISOLATED_DATABASE_SOCKET,
                         "/run/mysqld/wpcaregrid-production-restore.sock")
        self.assertIn("production-phase2b-cli", CONTRACT.TRANSIENT_ROLES)
        self.assertEqual(BACKEND._ENVIRONMENT_MODULE.CONTRACT_VERSION, "2.1.20")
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
                      (ROOT / "scripts/deployment_backend_v2_1_20.py").read_text())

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
