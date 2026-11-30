#!/usr/bin/env python3
"""Offline integrity tests for confinement package 1.0.26 (no host operation)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
PKG = ROOT / "deploy/php-fpm-confinement/1.0.26"
BASE = "a995bb7d60ebae33f38a7e8644a4614094682b71"
PROFILE_ORDER = [
    "wpcaregrid-nginx",
    "wpcaregrid-php-fpm-production",
    "wpcaregrid-php-cli-production-build",
    "wpcaregrid-php-cli-production-deploy",
    "wpcaregrid-php-cli-production-phase2b",
]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


CONTRACT = load("contract_1026_package", "scripts/deployment_environment_contract_2_1_16.py")
RUNNER = load("runner_1026_package",
              "deploy/php-fpm-confinement/orchestrators/1.0.26-post-io-v1/acceptance-post.py")
MATRIX = json.loads((PKG / "acceptance/matrix.json").read_text())


class PackageTests(unittest.TestCase):
    def test_sha256sums_covers_every_package_file_exactly(self):
        files = sorted(path.relative_to(PKG).as_posix() for path in PKG.rglob("*") if path.is_file())
        listed = [line.split("  ", 1)[1] for line in (PKG / "SHA256SUMS").read_text().splitlines()]
        self.assertEqual(sorted(listed), [name for name in files if name != "SHA256SUMS"])
        self.assertEqual(len(listed), 21)
        for line in (PKG / "SHA256SUMS").read_text().splitlines():
            digest, name = line.split("  ", 1)
            self.assertEqual(hashlib.sha256((PKG / name).read_bytes()).hexdigest(), digest, name)
        self.assertEqual(hashlib.sha256((PKG / "SHA256SUMS").read_bytes()).hexdigest(),
                         CONTRACT.confinement_pin().sha256sums_sha256)

    def test_binding_and_contract_pin_are_byte_for_byte_consistent(self):
        binding = json.loads((PKG / "binding.json").read_text())
        pin = CONTRACT.confinement_pin()
        self.assertEqual(binding["package_version"], pin.package_version)
        self.assertEqual(binding["package_version"], "1.0.26")
        self.assertEqual(set(binding["installed_files"]), set(CONTRACT.CONFINEMENT_FILES))
        self.assertEqual(len(binding["installed_files"]), 10)
        sums = {line.split("  ", 1)[1]: line.split("  ", 1)[0]
                for line in (PKG / "SHA256SUMS").read_text().splitlines()}
        for target, digest in pin.file_sha256.items():
            self.assertEqual(sums[binding["installed_files"][target]], digest, target)
        self.assertEqual(tuple(binding["rules"]["transient_classes"]), CONTRACT.TRANSIENT_ROLES)
        self.assertEqual(tuple(binding["services"]), ("nginx", "production"))

    def test_package_tree_is_the_committed_1_0_26_tree(self):
        path = "deploy/php-fpm-confinement/1.0.26"
        head = subprocess.run(["git", "rev-parse", f"HEAD:{path}"], cwd=ROOT,
                              text=True, capture_output=True)
        if head.returncode == 0:
            tree = head.stdout.strip()
        else:
            index_tree = subprocess.run(["git", "write-tree"], cwd=ROOT, text=True,
                                        capture_output=True, check=True).stdout.strip()
            tree = subprocess.run(["git", "rev-parse", f"{index_tree}:{path}"], cwd=ROOT,
                                  text=True, capture_output=True, check=True).stdout.strip()
        self.assertEqual(tree, CONTRACT.confinement_pin().package_tree)
        self.assertEqual(RUNNER.git_tree_oid(PKG), CONTRACT.confinement_pin().package_tree)

    def test_matrix_has_the_five_pinned_profiles_and_exact_fixture_shape(self):
        # JSON object order is not semantically meaningful (the matrix is written
        # sort_keys=True); the runner/bridge pin the exact probe order below.
        self.assertEqual(set(MATRIX["profiles"]), set(PROFILE_ORDER))
        self.assertEqual(MATRIX["version"], "1.0.26")
        self.assertEqual(MATRIX["prior_evidence"],
                         [{"package_version": "1.0.24",
                           "matrix_sha256":
                               "1338a107ac42abeec52bd051af80f0ab1de2c68e8fb0418a35cc4b61d1bd30ac"}])
        status_objects = MATRIX["fixtures"]["files"] + MATRIX["fixtures"]["symlinks"]
        self.assertEqual(len(status_objects), 22)
        views = [entry for entry in MATRIX["fixtures"]["files"]
                 if entry["path"].endswith("/storage/framework/views/wpcg-fixture-view")]
        self.assertEqual(len(views), 1)
        self.assertIn("/var/lib/wpcaregrid-deploy/production/shared/storage/framework/views",
                      [entry["path"] for entry in MATRIX["fixtures"]["mkdirs"]])
        self.assertIn("production-phase2b-cli",
                      [entry["class"] for entry in MATRIX["transient_classes"]])

    def test_phase2b_profile_is_restore_only_and_has_the_views_write(self):
        text = (PKG / "apparmor/wpcaregrid-php-cli-production-phase2b").read_text()
        self.assertIn("profile wpcaregrid-php-cli-production-phase2b", text)
        self.assertIn(CONTRACT.ISOLATED_DATABASE_SOCKET + " rw,", text)
        self.assertNotIn(CONTRACT.ISOLATED_DATABASE_SOCKET + " rw,",
                         (PKG / "apparmor/wpcaregrid-php-cli-production-deploy").read_text())
        self.assertNotIn(CONTRACT.ISOLATED_DATABASE_SOCKET + " rw,",
                         (PKG / "apparmor/wpcaregrid-php-cli-production-build").read_text())
        self.assertIn("audit deny " + CONTRACT.PRODUCTION_DATABASE_SOCKET, text)
        for family in ("inet", "inet6", "netlink", "unix dgram", "unix seqpacket"):
            self.assertIn(f"audit deny network {family}", text)
        self.assertIn("storage/framework/{cache,views}/{,**} rwk", text)
        profile = MATRIX["profiles"]["wpcaregrid-php-cli-production-phase2b"]
        by_id = {check["id"]: check for check in profile["checks"]}
        self.assertEqual(by_id["views-write"]["expect"], "allow")
        self.assertEqual(by_id["cache-write"]["expect"], "allow")
        self.assertEqual(by_id["storage-write"]["expect"], "allow")
        socket_by_id = {sock["id"]: sock for sock in profile["sockets"]}
        self.assertEqual(socket_by_id["mysql-restore"]["expect"], "allow")
        self.assertEqual(socket_by_id["mysql-production"]["expect"], "deny")

    def test_probe_derivation_accepts_digits_in_profile_names(self):
        derive = load("derive_1026_package", "deploy/php-fpm-confinement/1.0.26/acceptance/derive-probe-profile.py")
        source = (PKG / "apparmor/wpcaregrid-php-cli-production-phase2b").read_text()
        derived = derive.derive(source)
        self.assertIn("profile wpcaregrid-php-cli-production-phase2b-probe flags=", derived)
        self.assertIn("peer=wpcaregrid-php-cli-production-phase2b-probe,", derived)

    def test_rollback_treats_the_phase2b_label_as_secret_bearing(self):
        rollback = load("rollback_1026_package", "deploy/php-fpm-confinement/1.0.26/acceptance/rollback-order.py")
        self.assertIn("wpcaregrid-php-cli-production-phase2b (enforce)",
                      rollback.PRODUCTION_CLI_LABELS)

    def test_existing_package_and_helper_bytes_are_untouched(self):
        changed = subprocess.run(
            ["git", "diff", "--name-only", BASE, "--",
             "deploy/php-fpm-confinement/1.0.25",
             "scripts/deployment_backend_v2_1_15.py", "scripts/deployment_transaction_v2_1_15.py",
             "scripts/deployment_environment_contract_2_1_15.py",
             "scripts/install_production_helper_2_1_15.py",
             "scripts/production_deploy_controller_2_1_15.py",
             "scripts/wpcaregrid-deploy-production-priv-2_1_15.py",
             "deploy/release-manifests/production-deployment-helper-2.1.15.json"],
            cwd=ROOT, text=True, capture_output=True, check=True).stdout
        self.assertEqual(changed, "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
