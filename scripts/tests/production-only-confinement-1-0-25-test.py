#!/usr/bin/env python3
"""Offline integrity tests for confinement package 1.0.25 (no host operation)."""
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
PKG = ROOT / "deploy/php-fpm-confinement/1.0.25"
BASE = "9bbc250fd08e5d317bbbb060772a963369c6592b"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


CONTRACT = load("contract_1025", "scripts/deployment_environment_contract_2_1_15.py")


class PackageTests(unittest.TestCase):
    def test_sha256sums_covers_every_package_file_exactly(self):
        files = sorted(path.relative_to(PKG).as_posix() for path in PKG.rglob("*") if path.is_file())
        listed = [line.split("  ", 1)[1] for line in (PKG / "SHA256SUMS").read_text().splitlines()]
        self.assertEqual(sorted(listed), [name for name in files if name != "SHA256SUMS"])
        for line in (PKG / "SHA256SUMS").read_text().splitlines():
            digest, name = line.split("  ", 1)
            self.assertEqual(hashlib.sha256((PKG / name).read_bytes()).hexdigest(), digest, name)
        self.assertEqual(hashlib.sha256((PKG / "SHA256SUMS").read_bytes()).hexdigest(),
                         CONTRACT.confinement_pin().sha256sums_sha256)

    def test_binding_and_contract_pin_are_byte_for_byte_consistent(self):
        binding = json.loads((PKG / "binding.json").read_text())
        pin = CONTRACT.confinement_pin()
        self.assertEqual(binding["package_version"], pin.package_version)
        self.assertEqual(binding["package_version"], "1.0.25")
        self.assertEqual(set(binding["installed_files"]), set(CONTRACT.CONFINEMENT_FILES))
        self.assertEqual(len(binding["installed_files"]), 10)
        sums = {line.split("  ", 1)[1]: line.split("  ", 1)[0]
                for line in (PKG / "SHA256SUMS").read_text().splitlines()}
        for target, digest in pin.file_sha256.items():
            self.assertEqual(sums[binding["installed_files"][target]], digest, target)
        self.assertEqual(tuple(binding["rules"]["transient_classes"]), CONTRACT.TRANSIENT_ROLES)
        self.assertEqual(tuple(binding["services"]), ("nginx", "production"))

    def test_package_tree_is_the_committed_1_0_25_tree(self):
        path = "deploy/php-fpm-confinement/1.0.25"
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

    def test_new_profile_is_isolated_restore_only_and_denies_the_target(self):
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
        self.assertIn("audit deny /var/lib/wpcaregrid-deploy/production/state/{,**} rwklm,", text)
        self.assertIn("audit deny /etc/wpcaregrid-deploy/{,**} rwklm,", text)
        self.assertNotIn("/var/lib/wpcaregrid-deploy/production/state/{,**} r,", text)

    def test_existing_package_and_helper_bytes_are_untouched(self):
        changed = subprocess.run(
            ["git", "diff", "--name-only", BASE, "--",
             "deploy/php-fpm-confinement/1.0.24",
             "scripts/deployment_backend_v2_1_14.py", "scripts/deployment_transaction_v2_1_14.py",
             "scripts/deployment_environment_contract_2_1_14.py",
             "scripts/install_production_helper_2_1_14.py",
             "scripts/production_deploy_controller_2_1_14.py",
             "scripts/wpcaregrid-deploy-production-priv-2_1_14.py",
             "deploy/release-manifests/production-deployment-helper-2.1.14.json"],
            cwd=ROOT, text=True, capture_output=True, check=True).stdout
        self.assertEqual(changed, "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
