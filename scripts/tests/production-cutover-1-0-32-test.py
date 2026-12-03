#!/usr/bin/env python3
"""Offline tests for the 1.0.32 cutover helper-identity reconciliation.

Source-only. They prove that the reviewed 2.1.21 identity remains accepted, the
exact older installed identity is accepted only when every file and policy pin
matches, and mixed/foreign identities stay refused. No host operation.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
BUNDLE = ROOT / "deploy/php-fpm-confinement/production-cutover/1.0.32"
PKG = ROOT / "deploy/php-fpm-confinement/1.0.31"
HELPER_MANIFEST = ROOT / "deploy/release-manifests/production-deployment-helper-2.1.21.json"
OLD_COMMIT = "7c7c0849034da84745c9542b31165f6db6a4e1f3"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


CUT = load("cutover_1032", BUNDLE / "cutover.py")
PINS = json.loads((BUNDLE / "PINS.json").read_text())
MANIFEST = json.loads(HELPER_MANIFEST.read_text())
COMPATIBLE = PINS["helper"]["compatible_predecessor_identities"][0]


def git_show(path: str) -> bytes:
    result = subprocess.run(["git", "show", f"{OLD_COMMIT}:{path}"], cwd=ROOT,
                            capture_output=True, check=False)
    if result.returncode != 0:
        raise unittest.SkipTest("7c7c0849 history not available")
    return result.stdout


def no_owner(original):
    def wrapper(*args, **kwargs):
        kwargs["owner"] = None
        return original(*args, **kwargs)
    return wrapper


class BundleTests(unittest.TestCase):
    def test_bundle_manifest_and_pins_are_self_consistent(self):
        self.assertEqual(CUT.bundle_problems(BUNDLE, require_owner=False), [])
        pins = CUT.load_pins(BUNDLE, require_owner=False)
        self.assertEqual(pins["artifact"], CUT.ARTIFACT)
        self.assertEqual(pins["version"], "1.0.32")
        self.assertEqual(pins["state_root"], "/var/lib/wpcaregrid-deploy/production-cutover-1.0.32")

    def test_reviewed_helper_identity_remains_the_primary_pin(self):
        self.assertEqual(PINS["helper"]["installer_sha256"],
                         hashlib.sha256((ROOT / "scripts/install_production_helper_2_1_21.py").read_bytes()).hexdigest())
        self.assertEqual(PINS["helper"]["artifact_sha256"], MANIFEST["helper_artifact_sha256"])
        for key in ("entrypoint_sha256", "backend_sha256", "transaction_module_sha256",
                    "environment_contract_sha256", "release_review_policy_sha256"):
            self.assertEqual(PINS["helper"][key], MANIFEST[key], key)

    def test_compatible_identity_is_exactly_the_installed_older_build(self):
        self.assertEqual(COMPATIBLE["status"], "EXACT_COMPATIBLE_PREDECESSOR_ONLY")
        self.assertEqual(COMPATIBLE["source_commit"], OLD_COMMIT)
        mapping = {
            "wpcaregrid-deploy-production-priv":
                "scripts/wpcaregrid-deploy-production-priv-2_1_21.py",
            "deployment_backend_v2_1_21.py": "scripts/deployment_backend_v2_1_21.py",
            "deployment_transaction_v2_1_21.py": "scripts/deployment_transaction_v2_1_21.py",
            "deployment_environment_contract_2_1_21.py":
                "scripts/deployment_environment_contract_2_1_21.py",
            "release_review_policy_v3_1.py": "scripts/release_review_policy_v3_1.py",
            "production_deploy_controller.py": "scripts/production_deploy_controller_2_1_21.py",
        }
        for installed, source in mapping.items():
            self.assertEqual(COMPATIBLE["files"][installed]["sha256"],
                             hashlib.sha256(git_show(source)).hexdigest(), installed)
        self.assertEqual(COMPATIBLE["environment_contract_sha256"],
                         hashlib.sha256(git_show("scripts/deployment_environment_contract_2_1_21.py")).hexdigest())
        self.assertEqual(COMPATIBLE["controller_sha256"],
                         hashlib.sha256(git_show("scripts/production_deploy_controller_2_1_21.py")).hexdigest())
        self.assertNotEqual(COMPATIBLE["environment_contract_sha256"],
                            PINS["helper"]["environment_contract_sha256"])
        self.assertNotEqual(COMPATIBLE["controller_sha256"], PINS["helper"]["controller_sha256"])

    def test_one_zero_thirty_one_cutover_is_preserved(self):
        previous = ROOT / "deploy/php-fpm-confinement/production-cutover/1.0.31"
        previous_pins = json.loads((previous / "PINS.json").read_text())
        self.assertEqual(previous_pins["version"], "1.0.31")
        self.assertEqual(previous_pins["state_root"],
                         "/var/lib/wpcaregrid-deploy/production-cutover-1.0.31")
        self.assertNotIn("compatible_predecessor_identities", previous_pins["helper"])


class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.patcher = patch.object(CUT, "metadata_problems", no_owner(CUT.metadata_problems))
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def layout(self, root: Path, files: dict, policy_pins: dict):
        helper_dir = root / "helper"
        helper_dir.mkdir()
        helper_dir.chmod(0o755)
        for name, raw in files.items():
            path = helper_dir / name
            path.write_bytes(raw)
            path.chmod(0o755 if name == "wpcaregrid-deploy-production-priv" else 0o644)
        bpf = root / "filter.bpf"
        shutil.copyfile(PKG / "seccomp/netlink-deny-x86_64.bpf", bpf)
        bpf.chmod(0o644)
        policy = {"schema": 2, "profile": "production", "enabled": False,
                  "privileged_invocation": "root-console-direct"}
        policy.update({key: None for key in PINS["helper"]["must_be_null"]})
        policy.update(policy_pins)
        policy_path = root / "policy.json"
        policy_path.write_text(json.dumps(policy))
        policy_path.chmod(0o644)
        pins = json.loads(json.dumps(PINS))
        pins["helper"]["install_dir"] = str(helper_dir)
        pins["helper"]["policy_path"] = str(policy_path)
        pins["helper"]["seccomp_filter"] = str(bpf)
        pins["helper"]["inbox"] = str(root / "inbox")
        return pins

    def policy_pins(self, identity):
        return {
            "entrypoint_sha256": identity["entrypoint_sha256"],
            "backend_sha256": identity["backend_sha256"],
            "transaction_module_sha256": identity["transaction_module_sha256"],
            "environment_contract_sha256": identity["environment_contract_sha256"],
            "release_review_policy_sha256": identity["release_review_policy_sha256"],
            "helper_artifact_sha256": identity["artifact_sha256"],
        }

    def reviewed_files(self):
        mapping = {
            "wpcaregrid-deploy-production-priv": "scripts/wpcaregrid-deploy-production-priv-2_1_21.py",
            "deployment_backend_v2_1_21.py": "scripts/deployment_backend_v2_1_21.py",
            "deployment_transaction_v2_1_21.py": "scripts/deployment_transaction_v2_1_21.py",
            "deployment_environment_contract_2_1_21.py":
                "scripts/deployment_environment_contract_2_1_21.py",
            "release_review_policy_v3_1.py": "scripts/release_review_policy_v3_1.py",
            "production_deploy_controller.py": "scripts/production_deploy_controller_2_1_21.py",
        }
        return {installed: (ROOT / source).read_bytes() for installed, source in mapping.items()}

    def older_files(self):
        mapping = {
            "wpcaregrid-deploy-production-priv": "scripts/wpcaregrid-deploy-production-priv-2_1_21.py",
            "deployment_backend_v2_1_21.py": "scripts/deployment_backend_v2_1_21.py",
            "deployment_transaction_v2_1_21.py": "scripts/deployment_transaction_v2_1_21.py",
            "deployment_environment_contract_2_1_21.py":
                "scripts/deployment_environment_contract_2_1_21.py",
            "release_review_policy_v3_1.py": "scripts/release_review_policy_v3_1.py",
            "production_deploy_controller.py": "scripts/production_deploy_controller_2_1_21.py",
        }
        return {installed: git_show(source) for installed, source in mapping.items()}

    def test_reviewed_identity_is_accepted_and_named(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pins = self.layout(root, self.reviewed_files(), self.policy_pins(PINS["helper"]))
            state = CUT.helper_state(pins)
        self.assertEqual(state["problems"], [])
        self.assertEqual(state["identity"], "reviewed")

    def test_exact_compatible_identity_is_accepted_and_named(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pins = self.layout(root, self.older_files(), self.policy_pins(COMPATIBLE))
            state = CUT.helper_state(pins)
        self.assertEqual(state["problems"], [])
        self.assertEqual(state["identity"], COMPATIBLE["id"])

    def test_mixed_identity_is_refused(self):
        files = self.older_files()
        files["deployment_environment_contract_2_1_21.py"] = \
            (ROOT / "scripts/deployment_environment_contract_2_1_21.py").read_bytes()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            # Policy pins follow the older identity, but one file is reviewed.
            pins = self.layout(root, files, self.policy_pins(COMPATIBLE))
            state = CUT.helper_state(pins)
        self.assertIsNone(state["identity"])
        self.assertIn("helper-file-hash", state["problems"])

    def test_policy_pin_mixing_two_identities_is_refused(self):
        files = self.older_files()
        policy = self.policy_pins(COMPATIBLE)
        policy["environment_contract_sha256"] = PINS["helper"]["environment_contract_sha256"]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pins = self.layout(root, files, policy)
            state = CUT.helper_state(pins)
        self.assertIsNone(state["identity"])
        self.assertIn("helper-pin", state["problems"])

    def test_unknown_foreign_helper_bytes_are_refused(self):
        files = self.older_files()
        files["production_deploy_controller.py"] = b"# foreign controller\n"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pins = self.layout(root, files, self.policy_pins(COMPATIBLE))
            state = CUT.helper_state(pins)
        self.assertIsNone(state["identity"])
        self.assertIn("helper-file-hash", state["problems"])

    def test_both_identities_are_still_refused_when_the_policy_is_enabled(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pins = self.layout(root, self.older_files(), self.policy_pins(COMPATIBLE))
            policy = json.loads(Path(pins["helper"]["policy_path"]).read_text())
            policy["enabled"] = True
            Path(pins["helper"]["policy_path"]).write_text(json.dumps(policy))
            state = CUT.helper_state(pins)
        self.assertIn("helper-profile-enabled", state["problems"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
