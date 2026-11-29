#!/usr/bin/env python3
"""Regression tests for the 1.0.20 runner audit-capture provenance contract."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "deploy/php-fpm-confinement/1.0.20"
BUNDLE = ROOT / "deploy/php-fpm-confinement/orchestrators/1.0.20-post-io-v1"
sys.dont_write_bytecode = True
sys.path.insert(0, str(BUNDLE))
import one_shot_bridge
spec = importlib.util.spec_from_file_location("gate2_1020_runner", BUNDLE / "acceptance-post.py")
runner = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = runner
spec.loader.exec_module(runner)
verifier_spec = importlib.util.spec_from_file_location(
    "gate2_1020_audit_verifier", PKG / "acceptance/verify-acceptance.py")
verifier = importlib.util.module_from_spec(verifier_spec)
sys.modules[verifier_spec.name] = verifier
verifier_spec.loader.exec_module(verifier)

BOOT = "0123abcd00004000800000000000aa"


def journal_line(profile="wpcaregrid-nginx-probe", boot=BOOT, serial=1, extra="") -> str:
    message = (f'audit: type=1400 audit(1.000:{serial:03d}): apparmor="DENIED" '
               f'operation="open" profile="{profile}" name="/tmp/x" pid=10{extra}')
    return json.dumps({"_BOOT_ID": boot, "__REALTIME_TIMESTAMP": "1000000", "MESSAGE": message})


def result(status, failure_code="none"):
    return {"profile": "test", "status": status, "failure_code": failure_code}


def fake_run(text, rc=0):
    def call(argv, out=None, err=None, timeout=30, cwd=None):
        if out:
            Path(out).write_text(text, encoding="utf-8")
        if err:
            Path(err).write_text("", encoding="utf-8")
        return subprocess.CompletedProcess(argv, rc)
    return call


def owned_lstat(real_lstat, *, mode=None):
    def call(path):
        info = real_lstat(path)
        if str(path).endswith("audit.jsonl") or str(path).endswith("audit-meta.json"):
            return SimpleNamespace(st_mode=0o100600 if mode is None else mode,
                                   st_uid=0, st_gid=0, st_nlink=info.st_nlink, st_size=info.st_size)
        return info
    return call


class Gate220RunnerContinuationTests(unittest.TestCase):
    def test_unproven_only_continues_through_all_roles_but_blocks_cleanup(self):
        calls = []
        replies = [result("UNPROVEN", "owner-ack-required"), result("PASS"), result("PASS"), result("PASS")]

        def fake_profile(profile, *_args):
            calls.append(profile)
            item = replies[len(calls) - 1].copy()
            item["profile"] = profile
            return item

        with patch.object(runner, "profile_run", side_effect=fake_profile):
            outcomes, failed = runner.collect_profile_results("matrix", {}, object(), "boot", Path("/evidence"))

        self.assertEqual(calls, runner.PROFILES)
        self.assertEqual([item["status"] for item in outcomes], ["UNPROVEN", "PASS", "PASS", "PASS"])
        self.assertEqual(failed, "owner-ack-required")
        self.assertFalse(runner.cleanup_is_eligible(outcomes, failed))

    def test_hard_hold_stops_later_roles(self):
        calls = []

        def fake_profile(profile, *_args):
            calls.append(profile)
            if len(calls) == 1:
                return result("HOLD", "audit-capture-incomplete")
            return result("PASS")

        with patch.object(runner, "profile_run", side_effect=fake_profile):
            outcomes, failed = runner.collect_profile_results("matrix", {}, object(), "boot", Path("/evidence"))

        self.assertEqual(calls, runner.PROFILES[:1])
        self.assertEqual([item["status"] for item in outcomes], ["HOLD"])
        self.assertEqual(failed, "audit-capture-incomplete")
        self.assertFalse(runner.cleanup_is_eligible(outcomes, failed))

    def test_all_strict_pass_is_the_only_cleanup_eligible_result(self):
        outcomes = [result("PASS") for _ in runner.PROFILES]
        self.assertTrue(runner.cleanup_is_eligible(outcomes, ""))
        self.assertFalse(runner.cleanup_is_eligible(outcomes[:-1], ""))
        self.assertFalse(runner.cleanup_is_eligible(outcomes, "owner-ack-required"))

    def test_bridge_accepts_unproven_hold_but_rejects_false_pass(self):
        profiles = []
        for index, profile in enumerate(runner.PROFILES):
            status = "UNPROVEN" if index == 0 else "PASS"
            profiles.append({
                "profile": profile, "status": status,
                "inventory_before_rc": 0, "baseline_rc": 0, "confined_rc": 0,
                "inventory_after_rc": 0, "verifier_rc": 3 if status == "UNPROVEN" else 0,
                "sibling_required": profile.endswith("build") or profile.endswith("deploy"),
                "sibling_cleanup_ok": True, "probe_unloaded": True, "original_exec_check": True,
                "failure_code": "owner-ack-required" if status == "UNPROVEN" else "none",
            })
        report = {
            "phase": "acceptance-post", "rc": 1, "evidence_path": "/root/run",
            "package_pin_ok": True, "fixture_pre_match": True, "host_preflight_ok": True,
            "profile_results": profiles, "fixture_cleanup_rc": -1, "fixture_empty": False,
            "sibling_socket_absent": True, "overall_pass": False,
            "failure_code": "owner-ack-required", "exception_metadata_written": False,
            "exception_phase": "none", "exception_class": "none", "exception_errno": None,
            "exception_thrower": None, "exception_thrower_truncated": False,
        }
        encoded = b"__WPCG_ONESHOT_REPORT__:" + json.dumps(report).encode("ascii")
        self.assertIsNotNone(one_shot_bridge._parse_report(encoded))
        forged = dict(report, rc=0, overall_pass=True, fixture_cleanup_rc=0, fixture_empty=True)
        forged_encoded = b"__WPCG_ONESHOT_REPORT__:" + json.dumps(forged).encode("ascii")
        self.assertIsNone(one_shot_bridge._parse_report(forged_encoded))


class Gate220AuditCaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="wpcg-1020-audit-")
        self.evidence = Path(self.temp.name)
        self.confined = {"started_ns": 1_760_000_000 * 10**9, "ended_ns": 1_760_000_001 * 10**9}

    def tearDown(self):
        self.temp.cleanup()

    def capture(self, text, rc=0, mode=None):
        real_lstat = os.lstat
        with patch.object(runner, "PKG", PKG), patch.object(runner, "run", side_effect=fake_run(text, rc)), \
             patch.object(runner.os, "lstat", side_effect=owned_lstat(real_lstat, mode=mode)):
            return runner.capture_audit("wpcaregrid-nginx", self.evidence, BOOT, self.confined, verifier)

    def test_valid_capture_writes_complete_hash_bound_sidecar(self):
        audit, meta_path = self.capture(journal_line() + "\n")
        self.assertTrue(audit.is_file())
        self.assertTrue(meta_path.is_file())
        self.assertEqual(os.stat(meta_path).st_mode & 0o777, 0o600)
        meta = json.loads(meta_path.read_text())
        self.assertEqual(set(meta["summary"]),
                         {"line_count", "journal_record_count", "malformed_line_count",
                          "missing_field_count", "foreign_boot_count", "denied_record_count",
                          "probe_profile_record_count"})
        self.assertTrue(meta["complete"])
        self.assertEqual(meta["reason_codes"], [])
        self.assertEqual(meta["package_version"], "1.0.20")
        self.assertEqual(meta["audit_sha256"], __import__("hashlib").sha256(audit.read_bytes()).hexdigest())
        self.assertNotIn("/tmp/x", meta_path.read_text())

    def test_sidecar_open_failure_is_a_specific_hard_hold(self):
        real_lstat = os.lstat
        with patch.object(runner, "PKG", PKG), patch.object(runner, "run", side_effect=fake_run(journal_line() + "\n")), \
             patch.object(runner.os, "lstat", side_effect=owned_lstat(real_lstat)), \
             patch.object(runner.os, "open", side_effect=PermissionError("private detail")):
            with self.assertRaises(runner.Hold) as caught:
                runner.capture_audit("wpcaregrid-nginx", self.evidence, BOOT, self.confined, verifier)
        self.assertEqual(caught.exception.code, "audit-capture-meta")
        self.assertFalse((self.evidence / "wpcaregrid-nginx-audit-meta.json").exists())

    def test_journalctl_failure_is_a_hard_hold(self):
        with self.assertRaises(runner.Hold) as caught:
            self.capture(journal_line(), rc=1)
        self.assertEqual(caught.exception.code, "audit-capture")

    def test_empty_capture_is_a_hard_hold(self):
        with self.assertRaises(runner.Hold) as caught:
            self.capture("")
        self.assertEqual(caught.exception.code, "audit-capture-file")

    def test_wrong_mode_capture_is_a_hard_hold(self):
        with self.assertRaises(runner.Hold) as caught:
            self.capture(journal_line(), mode=0o100644)
        self.assertEqual(caught.exception.code, "audit-capture-file")

    def test_non_json_capture_is_incomplete_and_preserves_sidecar(self):
        with self.assertRaises(runner.Hold) as caught:
            self.capture(journal_line() + "\nnot-json\n")
        self.assertEqual(caught.exception.code, "audit-capture-incomplete")
        meta = json.loads((self.evidence / "wpcaregrid-nginx-audit-meta.json").read_text())
        self.assertFalse(meta["complete"])
        self.assertTrue(any("non-journal" in reason for reason in meta["reason_codes"]))

    def test_foreign_boot_capture_is_incomplete(self):
        with self.assertRaises(runner.Hold) as caught:
            self.capture(journal_line(boot="f" * 32))
        self.assertEqual(caught.exception.code, "audit-capture-incomplete")
        meta = json.loads((self.evidence / "wpcaregrid-nginx-audit-meta.json").read_text())
        self.assertTrue(any("another boot" in reason for reason in meta["reason_codes"]))

    def test_missing_probe_profile_capture_is_incomplete(self):
        with self.assertRaises(runner.Hold) as caught:
            self.capture(journal_line(profile="wpcaregrid-nginx-probe-other"))
        self.assertEqual(caught.exception.code, "audit-capture-incomplete")
        meta = json.loads((self.evidence / "wpcaregrid-nginx-audit-meta.json").read_text())
        self.assertTrue(any("exact probe profile" in reason for reason in meta["reason_codes"]))

    def test_runner_passes_the_sidecar_to_the_pinned_verifier(self):
        source = (BUNDLE / "acceptance-post.py").read_text(encoding="utf-8")
        self.assertIn("str(audit_meta)", source)
        self.assertIn("audit-capture-incomplete", source)
        self.assertIn("audit_capture_problems", source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
