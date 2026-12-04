#!/usr/bin/env python3
"""Independent versioned-layout checks for helper 2.1.21 (no host operation)."""
from __future__ import annotations

import importlib.util
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


CONTRACT = load("contract_2121_coexistence", "scripts/deployment_environment_contract_2_1_21.py")
INSTALLER = load("installer_2121_coexistence", "scripts/install_production_helper_2_1_21.py")
PKG = ROOT / "deploy/php-fpm-confinement/1.0.31"


class CoexistenceTests(unittest.TestCase):
    def test_versioned_paths_do_not_overlap_immutable_predecessors(self):
        self.assertEqual(INSTALLER.VERSION, "2.1.21")
        self.assertEqual(str(INSTALLER.PRODUCTION.helper_dir),
                         "/usr/local/libexec/wpcaregrid-deploy/production/2.1.21")
        self.assertEqual(str(INSTALLER.PRODUCTION.policy),
                         "/etc/wpcaregrid-deploy/profiles/production-v2.1.21.json")
        self.assertEqual(str(INSTALLER.PRODUCTION.inbox),
                         "/var/lib/wpcaregrid-deploy/production-helper-inbox/2.1.21")
        for path in (str(INSTALLER.PRODUCTION.helper_dir), str(INSTALLER.PRODUCTION.policy),
                     str(INSTALLER.PRODUCTION.inbox)):
            for predecessor in ("2.1.6", "2.1.11", "2.1.12", "2.1.14", "2.1.15", "2.1.16", "2.1.17", "2.1.18", "2.1.19", "2.1.20"):
                self.assertNotIn(predecessor, path)

    def test_security_profiles_and_prior_service_files_are_bound(self):
        pin = CONTRACT.confinement_pin()
        self.assertEqual(pin.package_version, "1.0.31")
        self.assertEqual(pin.service_source_package_version, "1.0.30")
        # 1.0.31 has no service units; the four service files come from 1.0.30.
        self.assertEqual(set(CONTRACT.SERVICE_SOURCE_FILES), {
            "/etc/php/8.5/fpm-wpcaregrid-production/php-fpm.conf",
            "/etc/php/8.5/fpm-wpcaregrid-production/pool.d/wpcaregrid-production.conf",
            "/etc/systemd/system/nginx.service.d/90-wpcaregrid-confinement.conf",
            "/etc/systemd/system/wpcaregrid-production-php8.5-fpm.service",
        })
        self.assertFalse((PKG / "systemd").exists())
        self.assertFalse((PKG / "php-fpm").exists())
        self.assertTrue((ROOT / "deploy/php-fpm-confinement/1.0.30/systemd"
                         / "wpcaregrid-production-php8.5-fpm.service").is_file())
        self.assertEqual(set(pin.file_sha256), set(CONTRACT.CONFINEMENT_FILES))
        self.assertEqual(set(CONTRACT.CONFINEMENT_SERVICES), {"production", "nginx"})
        self.assertEqual(CONTRACT.TRANSIENT_ROLES,
                         ("production-deploy-cli", "production-build-cli", "production-phase2b-cli"))
        self.assertIn("php8.5-fpm.service", CONTRACT.INVENTORY_SERVICE_UNITS)
        self.assertNotIn("php8.5-fpm.service",
                         [value.unit for value in CONTRACT.CONFINEMENT_SERVICES.values()])

    def test_pinned_seccomp_filter_bytes_match_the_package(self):
        pin = CONTRACT.seccomp_binding()
        raw = (PKG / "seccomp/netlink-deny-x86_64.bpf").read_bytes()
        self.assertEqual(len(raw), pin["filter_bytes"])
        self.assertEqual(hashlib.sha256(raw).hexdigest(), pin["filter_sha256"])
        self.assertEqual(pin["arch"], "x86_64")
        self.assertEqual(pin["profiles"], list(CONTRACT.SECCOMP_CLI_PROFILES))

    def test_confinement_package_tree_is_the_committed_tree(self):
        path = "deploy/php-fpm-confinement/1.0.31"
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

    def test_previous_helper_and_package_pins_are_preserved(self):
        for helper, package in (("2.1.12", "1.0.24"), ("2.1.14", "1.0.24"), ("2.1.15", "1.0.25"), ("2.1.19", "1.0.29"), ("2.1.20", "1.0.29")):
            manifest = json.loads(
                (ROOT / f"deploy/release-manifests/production-deployment-helper-{helper}.json").read_text())
            self.assertEqual(manifest["php_fpm_confinement_pin"]["package_version"], package)


if __name__ == "__main__":
    unittest.main(verbosity=2)
