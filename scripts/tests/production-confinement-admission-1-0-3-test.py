#!/usr/bin/env python3
"""Admission 1.0.3 and its helper 2.1.43 binding; synthetic host, no evidence bundle needed."""
import copy, hashlib, importlib.util, json, sys, tempfile, unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
BASE = ROOT / "deploy/php-fpm-confinement/production-admission"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec); sys.modules[name] = module; spec.loader.exec_module(module)
    return module


A = load("admission_103", BASE / "1.0.3/admission.py")
C = load("contract_2143", ROOT / "scripts/deployment_environment_contract_2_1_43.py")
PINS = json.loads((BASE / "1.0.3/PINS.json").read_text())
OLD = json.loads((BASE / "1.0.2/PINS.json").read_text())
NOW = datetime(2027, 3, 1, tzinfo=timezone.utc)


class Admission(unittest.TestCase):
    def refused(self, code, call, *args, **kwargs):
        with self.assertRaises(A.AdmissionRefused) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def load_changed(self, change):
        pins = copy.deepcopy(PINS); change(pins)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "PINS.json"; path.write_text(json.dumps(pins))
            return A.load_pins(path)

    def test_package_checksums(self):
        listed = dict(reversed(line.split("  ")) for line in (BASE / "1.0.3/SHA256SUMS").read_text().splitlines())
        self.assertEqual(listed, {name: hashlib.sha256((BASE / "1.0.3" / name).read_bytes()).hexdigest()
                                  for name in ("ADMISSION.json", "PINS.json", "README.md", "admission.py")})

    def test_record_passes_inside_the_window_only(self):
        record = BASE / "1.0.3/ADMISSION.json"
        self.assertEqual(A.check_record(record, A.load_pins(), require_root=False, now=NOW)["version"], "1.0.3")
        for moment in (datetime(2026, 12, 21, 23, 48, 12, tzinfo=timezone.utc), datetime(2027, 6, 22, tzinfo=timezone.utc)):
            self.refused("admission_window_closed", A.check_record, record, PINS, require_root=False, now=moment)

    def test_the_old_record_and_pins_are_refused(self):
        self.refused("admission_record_file_sha_mismatch", A.check_record, BASE / "1.0.2/ADMISSION.json", PINS,
                     require_root=False, now=NOW)
        self.refused("pins_identity_invalid", A.load_pins, BASE / "1.0.2/PINS.json")
        for key in ("canonical_sha256", "run_id", "bundle_manifest_sha256", "plan_sha256", "boot_id"):
            self.assertNotEqual(PINS["evidence"][key], OLD["evidence"][key], key)
        for key in ("source_sha256", "profile_sha256", "loaded_profile_sha256", "package", "service_source",
                    "seccomp", "database_policy", "database_identities", "classes"):
            self.assertEqual(PINS["evidence"][key], OLD["evidence"][key], key)

    def test_host_checks_accept_only_the_measured_kernel(self):
        raw = b"a" * 32 + b"\n"
        host = {**PINS["host"], "machine_id_sha256": hashlib.sha256(raw).hexdigest()}
        args = dict(hostname="stg1.wpcaregrid.com", machine_id_raw=raw, arch="x86_64", now=NOW)
        A.verify_host_identity(host, PINS["window"], kernel="7.0.0-48-generic", **args)
        for kernel in ("7.0.0-44-generic", "7.0.0-49-generic"):
            self.refused("host_kernel_mismatch", A.verify_host_identity, host, PINS["window"], kernel=kernel, **args)

    def test_approval_must_name_exactly_what_is_admitted(self):
        def resign(pins):
            auth = pins["authorization"]
            auth["authorization_sha256"] = A.digest({k: v for k, v in auth.items() if k != "authorization_sha256"})
            pins["consumption"]["owner_acceptance"] = auth["authorization_sha256"]

        def scope(key, value):
            def change(pins): pins["authorization"]["approves"][key] = value; resign(pins)
            return change
        for key, value in (("evidence_sha256", "a" * 64), ("kernel", "7.0.0-44-generic"), ("run_id", "b" * 64)):
            self.refused("pins_authorization_scope_mismatch", self.load_changed, scope(key, value))

        def longer(pins): pins["window"]["not_after_utc"] = "2028-01-01T00:00:00Z"
        self.refused("pins_authorization_scope_mismatch", self.load_changed, longer)

        def general(pins): pins["authorization"]["exact_digest_approval"] = False; resign(pins)
        self.refused("pins_authorization_invalid", self.load_changed, general)

        def edited(pins): pins["authorization"]["quote"] += "x"
        self.refused("pins_authorization_digest_invalid", self.load_changed, edited)

    def test_the_recorded_approval_is_not_a_draft(self):
        self.assertNotIn("DRAFT", PINS["authorization"]["quote"])

    def test_measurement_record(self):
        good = {"audit_lost": {"after": "0", "before": "0"}, "current": "x", "failure": None, "http_before": "200",
                "kind": "wpcg-confinement-measurement", "restore_problems": [], "schema": 1, "scope": "PRODUCTION",
                "services": {name: "1" for name in (
                    "auditd.service", "mysql@wpcaregrid-production.service", "nginx.service",
                    "mysql@wpcaregrid-production-restore.service", "wpcaregrid-production-php8.5-fpm.service")},
                "tool_sha256": PINS["evidence"]["measurement_tool"]["sha256"]}

        def run(**change):
            with tempfile.TemporaryDirectory() as directory:
                root, pins = Path(directory), copy.deepcopy(PINS)
                (root / "summary.json").write_text(json.dumps({**good, **change}))
                (root / "collector.log").write_text("PASS")
                (root / "host-identity.json").write_text(json.dumps(PINS["evidence"]["host_identity"]))
                for name, key in (("summary.json", "summary_file_sha256"), ("collector.log", "collector_log_sha256"),
                                  ("host-identity.json", "host_identity_file_sha256")):
                    pins["evidence"][key] = A.sha256_file(root / name)
                return A._verify_measurement_record(root, pins)
        run()
        for change, code in ((dict(failure="x"), "measurement_not_clean"),
                             (dict(restore_problems=["x"]), "measurement_not_clean"),
                             (dict(scope="DISPOSABLE_VM"), "measurement_summary_identity_invalid"),
                             (dict(audit_lost={"before": "0", "after": "1"}), "measurement_audit_loss"),
                             (dict(tool_sha256="a" * 64), "measurement_tool_sha_mismatch"),
                             (dict(services={}), "measurement_services_invalid"),
                             (dict(extra=1), "measurement_summary_schema_invalid")):
            self.refused(code, run, **change)


class HelperBinding(unittest.TestCase):
    def bind(self, module):
        with patch.object(C, "_ADMISSION_MODULE", None), \
                patch.object(C, "CONFINEMENT_ADMISSION_MODULE_PATH", str(Path(module.__file__).resolve())), \
                patch.object(C, "CONFINEMENT_ADMISSION_PINS_PATH", str(Path(module.PINS_PATH).resolve())):
            C.bind_admission_consumer(module)

    def test_binds_1_0_3_and_refuses_1_0_2(self):
        self.bind(A)
        with self.assertRaises(C.EnvironmentRefused) as caught:
            self.bind(load("admission_102", BASE / "1.0.2/admission.py"))
        self.assertEqual(str(caught.exception), "confinement_admission_pin_mismatch")

    def test_every_compiled_admission_value_is_enforced(self):
        for name, value in list(vars(C).items()):
            if name.startswith("CONFINEMENT_ADMISSION_") and name.endswith(("_SHA256", "_KERNEL", "_BOOT_ID", "_GIT_SHA")) \
                    and name not in ("CONFINEMENT_ADMISSION_MODULE_SHA256", "CONFINEMENT_ADMISSION_PINS_SHA256"):
                with self.subTest(name), patch.object(C, name, "0" * len(value)), \
                        self.assertRaises(C.EnvironmentRefused):
                    self.bind(A)


if __name__ == "__main__":
    unittest.main()
