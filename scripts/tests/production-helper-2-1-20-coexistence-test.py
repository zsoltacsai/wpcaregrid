#!/usr/bin/env python3
"""Independent versioned-layout checks for helper 2.1.20 (no host operation)."""
from __future__ import annotations

import importlib.util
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


CONTRACT = load("contract_2120_coexistence", "scripts/deployment_environment_contract_2_1_20.py")
INSTALLER = load("installer_2120_coexistence", "scripts/install_production_helper_2_1_20.py")
PKG = ROOT / "deploy/php-fpm-confinement/1.0.29"


class CoexistenceTests(unittest.TestCase):
    def test_versioned_paths_do_not_overlap_immutable_predecessors(self):
        self.assertEqual(INSTALLER.VERSION, "2.1.20")
        self.assertEqual(str(INSTALLER.PRODUCTION.helper_dir),
                         "/usr/local/libexec/wpcaregrid-deploy/production/2.1.20")
        self.assertEqual(str(INSTALLER.PRODUCTION.policy),
                         "/etc/wpcaregrid-deploy/profiles/production-v2.1.20.json")
        self.assertEqual(str(INSTALLER.PRODUCTION.inbox),
                         "/var/lib/wpcaregrid-deploy/production-helper-inbox/2.1.20")
        for path in (str(INSTALLER.PRODUCTION.helper_dir), str(INSTALLER.PRODUCTION.policy),
                     str(INSTALLER.PRODUCTION.inbox)):
            for predecessor in ("2.1.6", "2.1.11", "2.1.12", "2.1.14", "2.1.15", "2.1.16", "2.1.17", "2.1.18", "2.1.19"):
                self.assertNotIn(predecessor, path)

    def test_package_binding_and_new_transient_class(self):
        binding = json.loads((PKG / "binding.json").read_text())
        self.assertEqual(binding["package_version"], "1.0.29")
        self.assertEqual(set(binding["installed_files"]), set(CONTRACT.CONFINEMENT_FILES))
        self.assertEqual(set(binding["services"]), {"production", "nginx"})
        self.assertEqual(CONTRACT.TRANSIENT_ROLES,
                         ("production-deploy-cli", "production-build-cli", "production-phase2b-cli"))
        self.assertIn("php8.5-fpm.service", CONTRACT.INVENTORY_SERVICE_UNITS)
        self.assertNotIn("php8.5-fpm.service",
                         [value.unit for value in CONTRACT.CONFINEMENT_SERVICES.values()])

    def test_confinement_package_tree_is_the_committed_tree(self):
        path = "deploy/php-fpm-confinement/1.0.29"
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
        for helper, package in (("2.1.12", "1.0.24"), ("2.1.14", "1.0.24"), ("2.1.15", "1.0.25"), ("2.1.19", "1.0.29")):
            manifest = json.loads(
                (ROOT / f"deploy/release-manifests/production-deployment-helper-{helper}.json").read_text())
            self.assertEqual(manifest["php_fpm_confinement_pin"]["package_version"], package)


if __name__ == "__main__":
    unittest.main(verbosity=2)
