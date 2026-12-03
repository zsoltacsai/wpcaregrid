#!/usr/bin/env python3
"""Helper 2.1.21 integrity, manifest and immutability tests (synthetic only)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
BASE = "2cc4b36059f4e2a18479273c9886cb74703b9f45"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


CONTRACT = load("contract_2121_full", "scripts/deployment_environment_contract_2_1_21.py")
BACKEND = load("backend_2121_full", "scripts/deployment_backend_v2_1_21.py")
INSTALLER = load("installer_2121_full", "scripts/install_production_helper_2_1_21.py")
CONTROLLER = load("controller_2121_full", "scripts/production_deploy_controller_2_1_21.py")
MANIFEST = json.loads((ROOT / "deploy/release-manifests/production-deployment-helper-2.1.21.json").read_text())

SOURCES = {
    "entrypoint_sha256": "scripts/wpcaregrid-deploy-production-priv-2_1_21.py",
    "backend_sha256": "scripts/deployment_backend_v2_1_21.py",
    "transaction_module_sha256": "scripts/deployment_transaction_v2_1_21.py",
    "environment_contract_sha256": "scripts/deployment_environment_contract_2_1_21.py",
    "release_review_policy_sha256": "scripts/release_review_policy_v3_1.py",
    "controller_sha256": "scripts/production_deploy_controller_2_1_21.py",
    "root_installer_sha256": "scripts/install_production_helper_2_1_21.py",
}


class ManifestTests(unittest.TestCase):
    def test_manifest_pins_all_exact_helper_sources(self):
        for key, path in SOURCES.items():
            self.assertEqual(MANIFEST[key], hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), key)

    def test_helper_artifact_digest_matches_installer_and_entrypoint_inputs(self):
        material = {
            "schema": 1,
            "helper_version": "2.1.21",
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
        self.assertEqual(pin["consumption"],
                         "BLOCKED_PENDING_LIVE_COMPOSITE_ACCEPTANCE_AND_OWNER_ACCEPTANCE")
        self.assertEqual(CONTRACT.CONFINEMENT_CONSUMPTION_APPROVED, False)
        self.assertEqual(pin["database_anchor"], "PINNED_PRODUCTION_ROOT_CONSOLE_MEASURED")
        self.assertEqual(BACKEND.SECCOMP_FILTER_PATH, Path(CONTRACT.SECCOMP_FILTER_PATH))
        self.assertEqual(BACKEND.SECCOMP_FILTER_SHA256, CONTRACT.SECCOMP_FILTER_SHA256)
        self.assertEqual(INSTALLER.SECCOMP_SHA256, CONTRACT.SECCOMP_FILTER_SHA256)
        self.assertEqual(CONTROLLER.SECCOMP_FILTER_SHA256, CONTRACT.SECCOMP_FILTER_SHA256)
        self.assertEqual(INSTALLER.SECCOMP_FILTER_PATH, CONTRACT.SECCOMP_FILTER_PATH)

    def test_enabled_confinement_consumption_is_refused_until_accepted(self):
        with self.assertRaises(CONTRACT.EnvironmentRefused) as caught:
            CONTRACT._confinement_config(CONTRACT.confinement_binding())
        self.assertEqual(str(caught.exception), "confinement_consumption_not_approved")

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
        self.assertEqual(MANIFEST['supersedes_helper_version'], '2.1.20')
        self.assertIn('2.1.20', MANIFEST['coexists_with_helper_versions'])

    def test_defaults_remain_disabled_and_activation_blocked(self):
        self.assertEqual(MANIFEST["phase_b_default"], "DISABLED")
        self.assertEqual(MANIFEST["production_activation"],
                         "BLOCKED_UNTIL_LIVE_COMPOSITE_ACCEPTANCE_AND_APPROVED_POLICY")
        self.assertEqual(MANIFEST["phase2b_rehearsal"]["scope"], "ISOLATED_RESTORE_SCHEMA_ONLY")
        self.assertEqual(MANIFEST["phase2b_rehearsal"]["target_boundary"],
                         "DBA_HANDOFF_REQUIRED unchanged; the pair is refused on the target before any migration argv")

    def test_docs_pin_table_matches_manifest(self):
        doc = (ROOT / "docs/PRODUCTION_HELPER_INSTALL_2_1_21.md").read_text()
        start = doc.rfind("| Artifact | SHA-256 |")
        block = doc[start:]
        for key, path in SOURCES.items():
            digest = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
            self.assertEqual(MANIFEST[key], digest, key)
            self.assertIn(f"| `{path}` | `{digest}` |", block, key)
        self.assertIn(f"| `helper artifact digest` | `{MANIFEST['helper_artifact_sha256']}` |", block)

    def test_required_profiles_directory_invariant_is_nonwritable_not_exact_mode(self):
        # The production fixture inventory pins /etc/wpcaregrid-deploy/profiles to
        # the measured 0755. That is permitted because the installer's reviewed
        # required-directory invariant is root ownership plus no group/other
        # write, not a single exact mode; a writable directory still fails.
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

    def test_immediate_predecessor_helper_and_package_bytes_are_untouched(self):
        changed = subprocess.run(
            ["git", "diff", "--name-only", BASE, "--",
             "deploy/php-fpm-confinement/1.0.30",
             "deploy/php-fpm-confinement/1.0.31",
             "scripts/deployment_backend_v2_1_20.py", "scripts/deployment_transaction_v2_1_20.py",
             "scripts/deployment_environment_contract_2_1_20.py",
             "scripts/install_production_helper_2_1_20.py",
             "scripts/production_deploy_controller_2_1_20.py",
             "scripts/wpcaregrid-deploy-production-priv-2_1_20.py",
             "deploy/release-manifests/production-deployment-helper-2.1.20.json"],
            cwd=ROOT, text=True, capture_output=True, check=True).stdout
        # The 1.0.31 acceptance harness carries the review fixes: the ptrace
        # instruction-count dump, the measured dump-capability attestation model
        # and the measured PAM blocker (the filter refuses libpam's AF_NETLINK
        # audit socket, so the chain drops credentials with setpriv). The three
        # CLI profile comments name the new chain; the 1.0.30 package and every
        # other installed profile byte stay identical to the base.
        allowed = {
            "deploy/php-fpm-confinement/1.0.31/README.md",
            "deploy/php-fpm-confinement/1.0.31/SHA256SUMS",
            "deploy/php-fpm-confinement/1.0.31/contract.json",
            "deploy/php-fpm-confinement/1.0.31/acceptance/composite.py",
            "deploy/php-fpm-confinement/1.0.31/acceptance/execution.py",
            "deploy/php-fpm-confinement/1.0.31/acceptance/live-runtime.py",
            "deploy/php-fpm-confinement/1.0.31/acceptance/namespace-producer.py",
            "deploy/php-fpm-confinement/1.0.31/acceptance/seccomp.py",
            # The pre-verification verifier-input.json lets a failed transaction
            # be replayed offline; runner.py --verify reads the same shape.
            "deploy/php-fpm-confinement/1.0.31/acceptance/runner.py",
            # One ptrace denial is two audit records (actor and peer profile) and a
            # kernel-masked /proc/<pid>/mem baseline can still be mediated by
            # AppArmor; supervisor.py binds both against the raw audit.
            "deploy/php-fpm-confinement/1.0.31/acceptance/supervisor.py",
            "deploy/php-fpm-confinement/1.0.31/vm/seccomp-chain.py",
            "deploy/php-fpm-confinement/1.0.31/vm/seccomp-guard-probe.c",
            "deploy/php-fpm-confinement/1.0.31/acceptance/vm-provision.py",
            # Exact per-scope DB unit/cgroup binding and the inert production
            # fixture inventory (source only; no host mutation).
            "deploy/php-fpm-confinement/1.0.31/acceptance/dbanchor.py",
            "deploy/php-fpm-confinement/1.0.31/acceptance/production-fixtures.py",
            "deploy/php-fpm-confinement/1.0.31/acceptance/production-fixtures.json",
            # New bounded production canary lifecycle; predecessor packages stay pinned.
            "deploy/php-fpm-confinement/1.0.31/acceptance/production-canary.py",
            # Exact nginx root-master capability attestation and the allow-scope
            # plan/VM producer wiring for the reviewed TLS rows.
            "deploy/php-fpm-confinement/1.0.31/acceptance/live-bridge.py",
            "deploy/php-fpm-confinement/1.0.31/acceptance/vm-integration.py",
            "deploy/php-fpm-confinement/1.0.31/vm/systemd/mysql@.service",
            "deploy/php-fpm-confinement/1.0.31/LINEAGE.json",
            "deploy/php-fpm-confinement/1.0.31/apparmor/wpcaregrid-php-cli-production-build",
            "deploy/php-fpm-confinement/1.0.31/apparmor/wpcaregrid-php-cli-production-deploy",
            "deploy/php-fpm-confinement/1.0.31/apparmor/wpcaregrid-php-cli-production-phase2b",
        }
        self.assertEqual(set(changed.splitlines()) - allowed, set())

    def test_rehearsal_contract_is_exact_and_uses_the_new_profile(self):
        self.assertEqual(CONTRACT.PHASE2B_CLI_PROFILE, "wpcaregrid-php-cli-production-phase2b")
        self.assertEqual(CONTRACT.ISOLATED_DATABASE_SOCKET,
                         "/run/mysqld/wpcaregrid-production-restore.sock")
        self.assertIn("production-phase2b-cli", CONTRACT.TRANSIENT_ROLES)
        self.assertEqual(BACKEND._ENVIRONMENT_MODULE.CONTRACT_VERSION, "2.1.21")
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
                      (ROOT / "scripts/deployment_backend_v2_1_21.py").read_text())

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
