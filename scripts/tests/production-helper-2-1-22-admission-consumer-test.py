#!/usr/bin/env python3
"""Helper 2.1.22 exact admission-consumer wiring tests (no host operation)."""
from __future__ import annotations

import importlib.util
import inspect
import os
import shutil
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
ADMISSION = ROOT / "deploy/php-fpm-confinement/production-admission/1.0.0"
PACKAGE = ROOT / "deploy/php-fpm-confinement/1.0.31"
SERVICE = ROOT / "deploy/php-fpm-confinement/1.0.30"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def fresh_contract(name):
    return load(name, "scripts/deployment_environment_contract_2_1_22.py")


def real_admission(name):
    spec = importlib.util.spec_from_file_location(name, ADMISSION / "admission.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class RealConsumerTests(unittest.TestCase):
    def bound(self, name, *, package=PACKAGE, service=SERVICE, record=None):
        contract = fresh_contract(name)
        admission = real_admission(name + "_adm")
        contract.CONFINEMENT_ADMISSION_MODULE_PATH = str(ADMISSION / "admission.py")
        contract.CONFINEMENT_ADMISSION_PINS_PATH = str(ADMISSION / "PINS.json")
        contract.CONFINEMENT_ADMISSION_PACKAGE_DIR = str(package)
        contract.CONFINEMENT_SERVICE_PACKAGE_DIR = str(service)
        patches = []
        if record is not None:
            patches.append(patch.object(contract, "CONFINEMENT_ADMISSION_PATH", str(record)))
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        contract.bind_admission_consumer(admission)
        return contract

    def test_package_bytes_are_verified_before_the_record_is_read(self):
        with tempfile.TemporaryDirectory() as temp:
            missing_package = Path(temp) / "1.0.31"
            missing_package.mkdir()
            contract = self.bound("consumer_order", package=missing_package,
                                  record=Path(temp) / "missing-record.json")
            with self.assertRaisesRegex(contract.EnvironmentRefused,
                                        "confinement_admission_refused:source_sums_missing"):
                contract._confinement_config(contract.confinement_binding())

    def test_real_consumer_refuses_a_missing_record_after_package_verification(self):
        with tempfile.TemporaryDirectory() as temp:
            contract = self.bound("consumer_missing", record=Path(temp) / "missing-record.json")
            with self.assertRaisesRegex(
                    contract.EnvironmentRefused,
                    "confinement_admission_refused:admission_record_missing"):
                contract._confinement_config(contract.confinement_binding())

    def test_real_consumer_refuses_a_non_root_record_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            record = Path(temp) / "record.json"
            shutil.copyfile(ADMISSION / "ADMISSION.json", record)
            record.chmod(0o644)
            contract = self.bound("consumer_nonroot", record=record)
            with self.assertRaisesRegex(
                    contract.EnvironmentRefused,
                    "confinement_admission_refused:admission_record_metadata_invalid"):
                contract._confinement_config(contract.confinement_binding())

    def test_binding_forces_the_modules_own_load_pins(self):
        signature = inspect.signature(fresh_contract("consumer_sig").bind_admission_consumer)
        self.assertEqual(tuple(signature.parameters), ("admission_module",))
        source = (ROOT / "scripts/deployment_environment_contract_2_1_22.py").read_text()
        self.assertIn("pins = admission_module.load_pins()", source)
        consumer = source[source.index("def _admission_consumption("):]
        self.assertIn("pinned_admit_record(", consumer)
        self.assertNotIn("pins=_ADMISSION_PINS", consumer)
        self.assertIn("_ADMISSION_MODULE.load_pins()", consumer)
        self.assertLess(consumer.index("verify_package("), consumer.index("pinned_admit_record("))

    def test_entrypoint_executes_only_hash_verified_admission_bytes(self):
        source = (ROOT / "scripts/wpcaregrid-deploy-production-priv-2_1_22.py").read_text()
        self.assertIn('ADMISSION = ENTRYPOINT.parent / "confinement_admission.py"', source)
        self.assertIn('ADMISSION_PINS = ENTRYPOINT.parent / "PINS.json"', source)
        self.assertIn("_read_trusted(ADMISSION, mode=0o644", source)
        self.assertIn("hashlib.sha256(admission_raw).hexdigest() != ADMISSION_MODULE_SHA256", source)
        self.assertIn("hashlib.sha256(admission_pins_raw).hexdigest() != ADMISSION_PINS_SHA256", source)
        self.assertIn("_load_admission_module(admission_raw)", source)
        for forbidden in ("importlib.import_module", "runpy", "eval(", "exec(input"):
            self.assertNotIn(forbidden, source)


class InstallerAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.installer = load("installer_2122_consumer", "scripts/install_production_helper_2_1_22.py")

    def synthetic_layout(self, root):
        uid, gid = os.getuid(), os.getgid()
        return replace(
            self.installer.PRODUCTION, root_uid=uid, root_gid=gid,
            admission_record=root / "etc/wpcaregrid-deploy/production-confinement-admission-1.0.0.json",
            extra={"test_root": root})

    def test_installer_transfers_the_exact_package_bytes(self):
        import hashlib
        self.assertEqual(self.installer.SOURCE_HASHES[self.installer.ADMISSION_MODULE_SOURCE],
                         hashlib.sha256((ADMISSION / "admission.py").read_bytes()).hexdigest())
        self.assertEqual(self.installer.SOURCE_HASHES[self.installer.ADMISSION_PINS_SOURCE],
                         hashlib.sha256((ADMISSION / "PINS.json").read_bytes()).hexdigest())
        targets = {name: (path, mode) for name, path, mode in self.installer.PRODUCTION.targets()}
        self.assertEqual(targets[self.installer.ADMISSION_MODULE_SOURCE][0].name, "confinement_admission.py")
        self.assertEqual(targets[self.installer.ADMISSION_MODULE_SOURCE][1], 0o644)
        self.assertEqual(targets[self.installer.ADMISSION_PINS_SOURCE][0].name, "PINS.json")
        self.assertEqual(targets[self.installer.ADMISSION_PINS_SOURCE][1], 0o644)

    def test_installer_never_writes_the_record_or_an_enabled_policy(self):
        source = (ROOT / "scripts/install_production_helper_2_1_22.py").read_text()
        self.assertNotIn("_publish(layout.admission_record", source)
        self.assertIn('"enabled": False', source)
        targets = [path for _name, path, _mode in self.installer.PRODUCTION.targets()]
        self.assertNotIn(self.installer.PRODUCTION.admission_record, targets)
        policy = __import__("json").loads(self.installer._disabled_policy())
        self.assertFalse(policy["enabled"])
        self.assertEqual(policy["admission_module_sha256"],
                         self.installer.SOURCE_HASHES[self.installer.ADMISSION_MODULE_SOURCE])
        self.assertEqual(policy["admission_pins_sha256"],
                         self.installer.SOURCE_HASHES[self.installer.ADMISSION_PINS_SOURCE])

    def test_missing_record_is_absent_and_not_created(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "etc/wpcaregrid-deploy").mkdir(parents=True)
            (root / "etc/wpcaregrid-deploy").chmod(0o755)
            os.chmod(root / "etc", 0o755)
            layout = self.synthetic_layout(root)
            self.assertEqual(self.installer._admission_record_state(layout), "ABSENT")
            self.assertFalse(layout.admission_record.exists())

    def test_exact_record_is_trusted_and_tampered_record_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "etc/wpcaregrid-deploy").mkdir(parents=True)
            for directory in (root, root / "etc", root / "etc/wpcaregrid-deploy"):
                directory.chmod(0o755)
            layout = self.synthetic_layout(root)
            shutil.copyfile(ADMISSION / "ADMISSION.json", layout.admission_record)
            layout.admission_record.chmod(0o644)
            self.assertEqual(self.installer._admission_record_state(layout), "EXACT")
            layout.admission_record.write_bytes(b'{"tampered":true}\n')
            with self.assertRaisesRegex(self.installer.InstallError, "admission_record_untrusted"):
                self.installer._admission_record_state(layout)

    def test_symlinked_or_extra_link_record_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "etc/wpcaregrid-deploy").mkdir(parents=True)
            for directory in (root, root / "etc", root / "etc/wpcaregrid-deploy"):
                directory.chmod(0o755)
            layout = self.synthetic_layout(root)
            target = root / "target.json"
            shutil.copyfile(ADMISSION / "ADMISSION.json", target)
            target.chmod(0o644)
            os.symlink(target, layout.admission_record)
            with self.assertRaisesRegex(self.installer.InstallError, "admission_record_untrusted"):
                self.installer._admission_record_state(layout)
            layout.admission_record.unlink()
            shutil.copyfile(ADMISSION / "ADMISSION.json", layout.admission_record)
            layout.admission_record.chmod(0o644)
            os.link(layout.admission_record, root / "second-link.json")
            with self.assertRaisesRegex(self.installer.InstallError, "admission_record_untrusted"):
                self.installer._admission_record_state(layout)

    def test_installer_manifest_and_contract_use_the_same_pins(self):
        contract = fresh_contract("consumer_pins_crosscheck")
        self.assertEqual(self.installer.ADMISSION_FILE_SHA256,
                         contract.CONFINEMENT_ADMISSION_FILE_SHA256)
        self.assertEqual(self.installer.ADMISSION_RECORD_SHA256,
                         contract.CONFINEMENT_ADMISSION_RECORD_SHA256)
        self.assertEqual(self.installer.ADMISSION_EVIDENCE_SHA256,
                         contract.CONFINEMENT_ADMISSION_EVIDENCE_SHA256)
        self.assertEqual(self.installer.ADMISSION_AUTHORIZATION_SHA256,
                         contract.CONFINEMENT_ADMISSION_AUTHORIZATION_SHA256)
        self.assertEqual(self.installer.SOURCE_HASHES[self.installer.ADMISSION_MODULE_SOURCE],
                         contract.CONFINEMENT_ADMISSION_MODULE_SHA256)
        self.assertEqual(self.installer.SOURCE_HASHES[self.installer.ADMISSION_PINS_SOURCE],
                         contract.CONFINEMENT_ADMISSION_PINS_SHA256)


if __name__ == "__main__":
    unittest.main(verbosity=2)
