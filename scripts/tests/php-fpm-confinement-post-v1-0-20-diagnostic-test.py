#!/usr/bin/env python3
"""Structural safety tests for the read-only 1.0.20-post diagnostic helper."""
import ast
import contextlib
import hashlib
import importlib.util
import io
import os
import stat
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
HELPER_PATH = ROOT / "deploy/php-fpm-confinement/diagnostics/1.0.20-post-v1/helper.py"
SPEC = importlib.util.spec_from_file_location("evidence_export", HELPER_PATH)
HELPER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(HELPER)
VERIFIER_PATH = ROOT / "deploy/php-fpm-confinement/1.0.20/acceptance/verify-acceptance.py"
VERIFIER = types.ModuleType("pinned_1_0_20_verifier_for_test")
VERIFIER.__file__ = str(VERIFIER_PATH)
exec(compile(VERIFIER_PATH.read_bytes(), str(VERIFIER_PATH), "exec"), VERIFIER.__dict__)


class EvidenceExportSafetyTests(unittest.TestCase):
    def test_audit_capture_sidecar_summary_is_pinned_validated_and_redacted(self):
        boot = "a" * 32
        start = 1_700_000_000_000_000_000
        end = start + 1_000_000
        event = {
            "MESSAGE": 'apparmor="DENIED" profile="wpcaregrid-nginx-probe" pid=321 operation="open" name="/private/path"',
            "_BOOT_ID": boot,
            "__REALTIME_TIMESTAMP": "1700000000000000",
        }
        audit = (__import__("json").dumps(event) + "\n").encode()
        text = audit.decode()
        meta = {
            "schema": 1, "package_version": "1.0.20", "profile": "wpcaregrid-nginx",
            "boot_id": boot, "since_epoch": 1_699_999_999, "until_epoch": 1_700_000_002,
            "captured_ns": end + 1, "journalctl_returncode": 0,
            "audit_sha256": hashlib.sha256(audit).hexdigest(),
            "summary": VERIFIER.audit_capture_summary(text, boot, "wpcaregrid-nginx-probe"),
            "complete": True, "reason_codes": [],
        }
        raw = __import__("json").dumps(meta).encode()
        confined = {"boot_id": boot, "started_ns": start, "ended_ns": end}
        result = HELPER._audit_capture_summary(raw, audit, confined,
                                               {"version": "1.0.20"}, VERIFIER)
        self.assertEqual(result, {"status": "ENVELOPE_VALID", "problem_count": 0,
                                  "reason_code": "CAPTURE_ENVELOPE_VALID"})
        meta["raw_message"] = "private marker"
        invalid = HELPER._audit_capture_summary(__import__("json").dumps(meta).encode(), audit,
                                                confined, {"version": "1.0.20"}, VERIFIER)
        self.assertEqual(invalid["status"], "ENVELOPE_INVALID")
        self.assertNotIn("private marker", __import__("json").dumps(invalid))

    def test_audit_capture_sidecar_negative_shapes_are_diagnostic_only(self):
        boot = "a" * 32
        start = 1_700_000_000_000_000_000
        end = start + 1_000_000
        event = {"MESSAGE": 'apparmor="DENIED" profile="wpcaregrid-nginx-probe" pid=321 operation="open"',
                 "_BOOT_ID": boot, "__REALTIME_TIMESTAMP": "1700000000000000"}
        audit = (__import__("json").dumps(event) + "\n").encode()
        meta = {
            "schema": 1, "package_version": "1.0.20", "profile": "wpcaregrid-nginx",
            "boot_id": boot, "since_epoch": 1_699_999_999, "until_epoch": 1_700_000_002,
            "captured_ns": end + 1, "journalctl_returncode": 0,
            "audit_sha256": hashlib.sha256(audit).hexdigest(),
            "summary": VERIFIER.audit_capture_summary(audit.decode(), boot, "wpcaregrid-nginx-probe"),
            "complete": True, "reason_codes": [],
        }
        confined = {"boot_id": boot, "started_ns": start, "ended_ns": end}
        cases = []
        changed = dict(meta); changed["audit_sha256"] = "0" * 64; cases.append((changed, confined, None, "ENVELOPE_INVALID"))
        changed = dict(meta); changed["package_version"] = "1.0.19"; cases.append((changed, confined, None, "ENVELOPE_INVALID"))
        changed = dict(meta); changed["complete"] = False; cases.append((changed, confined, None, "ENVELOPE_INVALID"))
        cases.append((meta, {"boot_id": boot, "started_ns": "bad", "ended_ns": end}, None, "UNBOUND"))
        for changed, doc, manifest, expected_status in cases:
            with self.subTest(expected_status=expected_status, meta=changed, manifest=manifest):
                result = HELPER._audit_capture_summary(
                    __import__("json").dumps(changed).encode(), audit, doc,
                    {"version": "1.0.20"}, VERIFIER, manifest)
                self.assertEqual(result["status"], expected_status)
                self.assertEqual(set(result), {"status", "problem_count", "reason_code"})
                self.assertNotIn("apparmor", __import__("json").dumps(result))
        missing = HELPER._audit_capture_summary(None, audit, confined, {"version": "1.0.20"}, VERIFIER)
        self.assertEqual(missing["status"], "ENVELOPE_UNAVAILABLE")
        oversized = HELPER._audit_capture_summary(
            __import__("json").dumps(meta).encode(), None, confined, {"version": "1.0.20"},
            VERIFIER, [{"basename": "wpcaregrid-nginx-audit.jsonl", "reason_code": "file-size-bound"}])
        self.assertEqual(oversized["status"], "ENVELOPE_OVER_BOUND")

    def test_unconsumed_audit_summary_emits_only_fixed_categories(self):
        secret = "/private/raw-audit-target-secret"
        records = [
            {"profile": "wpcaregrid-nginx-probe", "pid": 321, "operation": "open",
             "_ts_ns": 90, "name": secret},
            {"profile": "wpcaregrid-nginx-probe", "pid": 322, "operation": "ptrace",
             "_ts_ns": 110, "peer": secret},
            {"profile": "wpcaregrid-nginx-probe", "pid": 999, "operation": secret,
             "_ts_ns": 210, "name": secret},
            {"profile": "other-profile", "pid": 321, "operation": "open", "_ts_ns": 110},
        ]
        confined = {"pid": 321, "started_ns": 100, "ended_ns": 200,
                    "results": [{"child": 322}]}
        summary = HELPER._unconsumed_profile_summary(records, {1}, confined,
                                                       "wpcaregrid-nginx-probe", 0)
        self.assertEqual(summary, {
            "status": "PARSED", "record_count": 2,
            "groups": [
                {"pid_class": "OTHER_PID", "time_class": "AFTER_PROBE_WINDOW",
                 "operation_class": "OTHER_OPERATION", "count": 1},
                {"pid_class": "PROBE", "time_class": "BEFORE_PROBE_WINDOW",
                 "operation_class": "open", "count": 1},
            ],
        })
        rendered = __import__("json").dumps(summary, sort_keys=True)
        self.assertNotIn(secret, rendered)
        self.assertNotIn("name", rendered)
        self.assertNotIn("peer", rendered)

    def test_stacked_profile_and_resolved_name_peer_dimensions_are_reported_separately(self):
        raw_path = "/var/www/wpcaregrid-production/current/.env"
        resolved_path = "/var/lib/wpcaregrid-deploy/production/shared/.env"
        self.assertEqual(HELPER._resolve_matrix_audit_path(
            __import__("json").loads((ROOT / "deploy/php-fpm-confinement/1.0.20/acceptance/matrix.json").read_text()),
            "wpcaregrid-nginx", raw_path), resolved_path)
        self.assertTrue(HELPER._resolve_matrix_audit_path(
            __import__("json").loads((ROOT / "deploy/php-fpm-confinement/1.0.20/acceptance/matrix.json").read_text()),
            "wpcaregrid-nginx", "/var/lib/wpcaregrid-deploy/production/database-backups/").endswith("/"))
        self.assertIsNone(HELPER._resolve_matrix_audit_path({}, "wpcaregrid-nginx", "/a/../b"))

        pinned_matrix = __import__("json").loads(
            (ROOT / "deploy/php-fpm-confinement/1.0.20/acceptance/matrix.json").read_text())
        matrix = {"role_profiles": {"production": "wpcaregrid-php-fpm-production"},
                  "profiles": {"wpcaregrid-nginx": {
                      "peer_roles": ["production"], "checks": [], "sockets": [], "live_symlink_escape_targets": [],
                      "layout": pinned_matrix["profiles"]["wpcaregrid-nginx"]["layout"]}}}
        records = [
            {"profile": "unconfined//&wpcaregrid-nginx-probe", "pid": 200, "operation": "open",
             "name": resolved_path, "_boot": "a" * 32, "_ts_ns": 150, "_journal_ns": 150, "_serial": ("0", "0", "1")},
            {"profile": "unconfined//&wpcaregrid-nginx-probe", "pid": 200, "operation": "signal",
             "peer": "unconfined//&wpcaregrid-php-fpm-production", "_boot": "a" * 32,
             "signal": "exists", "requested_mask": "send",
             "_ts_ns": 250, "_journal_ns": 250, "_serial": ("0", "0", "2")},
        ]
        expected = {
            "file-target": ("file", {"access": "r", "path": raw_path, "audit_path": resolved_path}),
            "peer-target": ("peer-signal", {"role": "production", "pid": 3001}),
        }
        fake_verifier = types.SimpleNamespace(
            parse_audit=lambda _text: (records, []),
            expected_checks=lambda *_args: (expected, set()),
            window_hit=lambda *_args, **_kwargs: None,
            check_audit_hit=lambda *_args, **_kwargs: None,
            FILE_OPS={"r": {"open"}}, EPS_NS=0,
        )
        confined = {"pid": 200, "started_ns": 100, "ended_ns": 300, "boot_id": "a" * 32,
                    "peers": {}, "results": [
                        {"id": "file-target", "pid": 200, "t0": 100, "t1": 200, "errno": 13},
                        {"id": "peer-target", "pid": 200, "t0": 200, "t1": 300, "errno": 13},
                    ]}
        baseline = {"results": [{"id": "file-target"}, {"id": "peer-target"}]}
        summary = HELPER._audit_summary(b"synthetic", baseline, confined, matrix, fake_verifier)
        by_id = {row["id"]: row for row in summary["checks"]}
        self.assertTrue(by_id["file-target"]["profile_match"])
        self.assertTrue(by_id["file-target"]["name_match"])
        self.assertFalse(by_id["file-target"]["peer_match"])
        self.assertEqual(by_id["file-target"]["denied_record_count_all_dimensions"], 1)
        self.assertTrue(by_id["peer-target"]["peer_match"])
        self.assertFalse(by_id["peer-target"]["name_match"])
        self.assertEqual(by_id["peer-target"]["denied_record_count_all_dimensions"], 1)
        self.assertEqual(summary["probe_profile_label_counts"]["accepted_stack"], 2)
        rendered = __import__("json").dumps(summary, sort_keys=True)
        self.assertNotIn(raw_path, rendered)
        self.assertNotIn(resolved_path, rendered)

    def test_audit_correlation_matches_pinned_1_0_19_matcher(self):
        boot = "a" * 32
        probe = "wpcaregrid-nginx-probe"
        production = "wpcaregrid-php-fpm-production"
        matrix = {"role_profiles": {"production": production}, "profiles": {"wpcaregrid-nginx": {}}}

        def summarize(ident, kind, item, record):
            record = {"profile": probe, "pid": 200, "_boot": boot, "_ts_ns": 150,
                      "_journal_ns": 150, "_serial": ("0", "0", "1"), **record}
            expected = {ident: (kind, item)}
            verifier = types.SimpleNamespace(
                parse_audit=lambda _text: ([record], []),
                expected_checks=lambda *_args: (expected, set()),
                check_audit_hit=VERIFIER.check_audit_hit,
                FILE_OPS=VERIFIER.FILE_OPS, EPS_NS=VERIFIER.EPS_NS,
                DENIED=VERIFIER.DENIED, EFAULT=VERIFIER.EFAULT,
                optional_allow_unproven=VERIFIER.optional_allow_unproven,
            )
            confined = {"pid": 200, "started_ns": 100, "ended_ns": 200, "boot_id": boot,
                        "peers": {}, "results": [{"id": ident, "pid": 200, "t0": 100, "t1": 200, "errno": 13}]}
            report = HELPER._audit_summary(b"synthetic", {"results": [{"id": ident, "errno": 0}]}, confined, matrix, verifier)
            return report["checks"][0]

        audit_path = "/var/lib/wpcaregrid-deploy/production/shared/.env"
        symlink_item = {"access": "r", "expect": "deny", "path": "/var/www/wpcaregrid-production/current/.env",
                        "audit_path": audit_path}
        symlink_match = summarize("production-env-via-link", "file", symlink_item,
                                  {"operation": "open", "name": audit_path})
        self.assertTrue(symlink_match["verifier_window_hit"])
        self.assertTrue(symlink_match["target_match"])
        symlink_impostor = summarize("production-env-via-link", "file", symlink_item,
                                     {"operation": "open", "name": symlink_item["path"]})
        self.assertFalse(symlink_impostor["verifier_window_hit"])

        socket_path = "/run/php/test-canary.sock"
        socket_match = summarize("socket:test", "socket", {"path": socket_path, "access": "rw"},
                                 {"operation": "open", "name": socket_path + "/"})
        self.assertTrue(socket_match["verifier_window_hit"])

        signal_item = {"role": "production", "pid": 300}
        wrong_signal = summarize("peer:production:300:signal", "peer-signal", signal_item,
                                 {"operation": "signal", "peer": production,
                                  "signal": "usr1", "requested_mask": "send"})
        self.assertFalse(wrong_signal["verifier_window_hit"])
        self.assertFalse(wrong_signal["fields_match"])
        correct_signal = summarize("peer:production:300:signal", "peer-signal", signal_item,
                                   {"operation": "signal", "peer": production,
                                    "signal": "exists", "requested_mask": "send"})
        self.assertTrue(correct_signal["verifier_window_hit"])
        self.assertTrue(correct_signal["fields_match"])

    def test_all_dimensions_count_requires_real_target_match_including_peer_fallback(self):
        boot = "a" * 32
        probe_profile = "wpcaregrid-nginx-probe"
        production_profile = "wpcaregrid-php-fpm-production"
        matrix = {"role_profiles": {"production": production_profile},
                  "profiles": {"wpcaregrid-nginx": {"peer_roles": ["production"], "checks": [],
                      "sockets": [], "network_checks": [], "live_symlink_escape_targets": [], "layout": {"symlinks": {}}}}}
        expected = {"peer:production:3001:mem": ("peer", {"role": "production", "pid": 3001, "entry": "mem"})}

        def summarize(peer_name):
            records = [{"profile": probe_profile, "pid": 200, "operation": "ptrace", "peer": peer_name,
                        "name": "/wrong/target", "_boot": boot, "_ts_ns": 150, "_journal_ns": 150,
                        "_serial": ("0", "0", "1")}]
            verifier = types.SimpleNamespace(
                parse_audit=lambda _text: (records, []),
                expected_checks=lambda *_args: (expected, set()),
                window_hit=lambda *_args, **_kwargs: None,
                check_audit_hit=lambda *_args, **_kwargs: None,
                FILE_OPS={"r": {"open"}}, EPS_NS=0,
            )
            confined = {"pid": 200, "started_ns": 100, "ended_ns": 200, "boot_id": boot,
                        "peers": {}, "results": [{"id": "peer:production:3001:mem", "pid": 200,
                                                          "t0": 100, "t1": 200, "errno": 13}]}
            report = HELPER._audit_summary(b"synthetic", {"results": []}, confined, matrix, verifier)
            return report["checks"][0]

        wrong_peer = summarize("unconfined//&unrelated-profile")
        self.assertFalse(wrong_peer["name_match"])
        self.assertFalse(wrong_peer["peer_match"])
        self.assertEqual(wrong_peer["denied_record_count_all_dimensions"], 0)
        valid_fallback = summarize("unconfined//&" + production_profile)
        self.assertFalse(valid_fallback["name_match"])
        self.assertTrue(valid_fallback["peer_match"])
        self.assertEqual(valid_fallback["denied_record_count_all_dimensions"], 1)

    def test_unconsumed_summary_includes_exact_accepted_stack_label(self):
        stack = "unconfined//&wpcaregrid-nginx-probe"
        records = [{"profile": stack, "pid": 321, "operation": "open", "_ts_ns": 150, "name": "/secret"}]
        summary = HELPER._unconsumed_profile_summary(
            records, set(), {"pid": 321, "started_ns": 100, "ended_ns": 200, "results": []},
            "wpcaregrid-nginx-probe", 0)
        self.assertEqual(summary["record_count"], 1)
        rendered = __import__("json").dumps(summary, sort_keys=True)
        self.assertNotIn(stack, rendered)
        self.assertNotIn("/secret", rendered)

    def test_run_pin_and_nginx_evidence_allowlist_are_exact(self):
        self.assertEqual(HELPER.RUN_DIR_NAME, "acceptance-1.0.20-post-20261129T074704Z-213480")
        self.assertEqual(HELPER.ENVELOPE_DIR, "/root/wpcg-route-attestation-20261127.KbA7hY")
        self.assertEqual(HELPER.PACKAGE_DIR,
                         "/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.20")
        self.assertEqual(HELPER.PINNED_PACKAGE_FILES["SHA256SUMS"],
                         "4e301ecd303fd110d1305a7c559553def95a9227fb43c4a97e1c34d00872b742")
        self.assertEqual(HELPER.PINNED_PACKAGE_FILES["acceptance/verify-acceptance.py"],
                         "acba80ae056984a41b104c8bb48ae2f96cd46f3d65b970736cd2578aa4ad88b0")
        self.assertEqual(HELPER.PACKAGE_TREE_EXPECTED,
                         "3957452a8a32eb4b8316be69b13c73f8362bb396")
        self.assertEqual(
            HELPER.EVIDENCE_ALLOWLIST,
            {
                "preflight-summary.json",
                "wpcaregrid-nginx-inventory-before.json",
                "wpcaregrid-nginx-inventory-before.stderr",
                "wpcaregrid-nginx-inventory-after.json",
                "wpcaregrid-nginx-inventory-after.stderr",
                "wpcaregrid-nginx-inventory-after.json",
                "wpcaregrid-nginx-inventory-after.stderr",
                "wpcaregrid-nginx-baseline.json",
                "wpcaregrid-nginx-baseline.stderr",
                "wpcaregrid-nginx-baseline.stderr.systemd-run",
                "wpcaregrid-nginx-confined.json",
                "wpcaregrid-nginx-confined.stderr",
                "wpcaregrid-nginx-confined.stderr.systemd-run",
                "wpcaregrid-nginx-derive.stderr",
                "wpcaregrid-nginx-audit.jsonl",
                "wpcaregrid-nginx-audit-meta.json",
                "wpcaregrid-nginx-audit.stderr",
                "wpcaregrid-nginx-verifier.stdout",
                "wpcaregrid-nginx-verifier.stderr",
            },
        )

    def test_verifier_summary_keeps_failures_and_ack_separate_and_redacted(self):
        secret = "/private/path/SECRET-ACK-PAYLOAD"
        pid = 4321
        dynamic_id = f"peer:production:{pid}:mem"
        stdout = (
            f"FAIL {dynamic_id}: baseline could not reach the target {secret}\n"
            f"FAIL scm-rights: unexplained descriptor-transfer outcome: {secret}\n"
            "UNPROVEN_COUNT=1\n"
            "UNPROVEN_IDS=secret-unproven-id\n"
            f"UNPROVEN_EVIDENCE_SHA256={secret}\n"
        ).encode()
        stderr = (
            "ACCEPTANCE=HOLD;REASON=owner_unproven_ack_required\n"
            f"ACK_REQUIRED=--ack-unproven={secret}\n"
        ).encode()
        verifier = types.SimpleNamespace(
            expected_checks=lambda *_args: ({dynamic_id: ("peer", {})}, []))
        matrix = {"role_profiles": {"production": "wpcaregrid-php-fpm-production"}}
        summary = HELPER._verifier_summary(stdout, stderr, matrix, {"peers": {}}, verifier)
        rendered = __import__("json").dumps(summary, sort_keys=True)
        self.assertEqual(summary["status"], "PARSED")
        self.assertEqual(summary["fail_count"], 2)
        self.assertEqual(summary["unproven_count"], 1)
        self.assertTrue(summary["ack_required"])
        self.assertEqual(summary["reason_code"], "FAILURES_AND_ACK_REQUIRED")
        self.assertEqual(summary["failures"], [
            {"check_id": "peer:production:PID:mem", "reason_code": "BASELINE_UNREACHABLE"},
            {"check_id": "scm-rights", "reason_code": "SCM_UNEXPECTED_OUTCOME"},
        ])
        self.assertNotIn(secret, rendered)
        self.assertNotIn(str(pid), rendered)
        self.assertNotIn("UNPROVEN_IDS", rendered)

    def test_verifier_rc1_rejection_shape_preserves_only_redacted_failure_categories(self):
        private_path = "/private/production/secret.env"
        verifier = types.SimpleNamespace(expected_checks=lambda *_args: ({
            "calibration:child-maps": ("calibration", {}),
            "unexplained-denial": ("static", {}),
        }, []))
        stdout = (f"FAIL calibration:child-maps: child process_vm_readv calibration failed {private_path}\n"
                  f"FAIL unexplained-denial: AppArmor denied something no check expected:open:{private_path}\n").encode()
        summary = HELPER._verifier_summary(stdout, b"REJECTED: 2 failure(s)\n", {}, {"peers": {}}, verifier)
        rendered = __import__("json").dumps(summary, sort_keys=True)
        self.assertEqual(summary["status"], "PARSED")
        self.assertEqual(summary["fail_count"], 2)
        self.assertEqual(summary["reason_code"], "REJECTED")
        self.assertEqual(summary["failures"], [
            {"check_id": "calibration:child-maps", "reason_code": "CALIBRATION_FAILURE"},
            {"check_id": "unexplained-denial", "reason_code": "UNEXPECTED_DENIAL"},
        ])
        self.assertNotIn(private_path, rendered)
        self.assertNotIn("AppArmor denied something", rendered)

    def test_probe_window_integrity_detects_overlapping_audit_windows(self):
        eps = 5_000_000
        separated = {"results": [{"t0": 10, "t1": 20}, {"t0": 20 + 3 * eps, "t1": 30 + 3 * eps}]}
        overlap = {"results": [{"t0": 10, "t1": 20}, {"t0": 20 + 2 * eps, "t1": 30 + 2 * eps}]}
        self.assertEqual(HELPER._window_integrity(separated, eps)["gap_class"], "SEPARATED")
        self.assertEqual(HELPER._window_integrity(overlap, eps)["gap_class"], "OVERLAP")

    def test_matcher_invocations_follow_sorted_verifier_check_order(self):
        ids = ["z-check", "a-check"]
        expected = {ident: ("file", {"path": "/target", "access": "r", "expect": "deny"})
                    for ident in ids}
        calls = []
        verifier = types.SimpleNamespace(
            parse_audit=lambda _text: ([], []),
            expected_checks=lambda *_args: (expected, set()),
            check_audit_hit=lambda records, used, _profile, _boot, _result, ident, *_args: calls.append(ident),
            FILE_OPS={"r": {"open"}}, EPS_NS=5_000_000, DENIED=(13, 1), EFAULT=14,
            optional_allow_unproven=lambda *_args: False,
        )
        rows = [{"id": ident, "errno": 13, "pid": 10, "t0": i * 100, "t1": i * 100 + 10}
                for i, ident in enumerate(ids)]
        base_rows = [{"id": ident, "errno": 0} for ident in ids]
        confined = {"pid": 10, "boot_id": "a" * 32, "started_ns": 1, "ended_ns": 1000,
                    "peers": {}, "results": rows}
        HELPER._audit_summary(b"synthetic", {"results": base_rows}, confined,
                              {"role_profiles": {}}, verifier)
        self.assertEqual(calls, sorted(ids))

    def test_verifier_summary_fails_closed_on_malformed_fail_line(self):
        verifier = types.SimpleNamespace(expected_checks=lambda *_args: ({}, []))
        summary = HELPER._verifier_summary(
            b"FAIL malformed secret detail without separator\n",
            b"ACCEPTANCE=HOLD;REASON=owner_unproven_ack_required\n",
            {}, {"peers": {}}, verifier)
        self.assertEqual(summary["status"], "INVALID_FORMAT")
        self.assertEqual(summary["failures"], [])
        self.assertIsNone(summary["fail_count"])
        self.assertNotIn("secret", __import__("json").dumps(summary))

    def test_unknown_verifier_id_is_hashed_not_echoed(self):
        secret_id = "private-token-id"
        verifier = types.SimpleNamespace(expected_checks=lambda *_args: ({}, []))
        summary = HELPER._verifier_summary(
            f"FAIL {secret_id}: unexpected secret detail\n".encode(), b"REJECTED: 1 failure(s)\n",
            {}, {"peers": {}}, verifier)
        self.assertEqual(summary["status"], "PARSED")
        self.assertTrue(summary["failures"][0]["check_id"].startswith("UNKNOWN_CHECK:"))
        self.assertNotIn(secret_id, __import__("json").dumps(summary))

    def test_verifier_run_identity_failures_keep_allowlisted_ids_and_reason(self):
        expected_ids = set()
        matrix = {"role_profiles": {}}
        for ident in ("run:baseline", "run:confined"):
            with self.subTest(ident=ident):
                self.assertEqual(HELPER._verifier_failure_id(ident, expected_ids, matrix), ident)
        self.assertEqual(
            HELPER._verifier_reason("wrong schema/mode/profile/label/matrix hash"),
            "RUN_IDENTITY_FAILURE",
        )

    def test_verifier_summary_requires_a_recognized_terminal_marker(self):
        verifier = types.SimpleNamespace(expected_checks=lambda *_args: ({}, []))
        cases = [
            (b"", b"", "UNRECOGNIZED_OUTPUT"),
            (b"   \n", b"\n", "UNRECOGNIZED_OUTPUT"),
            (b"", b"Traceback (most recent call last):\nValueError: private detail\n", "INVALID_FORMAT"),
            (b"PASS check: okay\n", b"", "UNRECOGNIZED_OUTPUT"),
            (
                b"EVIDENCE-CONSISTENT for this run only: kernel enforcement is shown by the PASS lines above, not by this tool.\n",
                b"", "UNRECOGNIZED_OUTPUT",
            ),
        ]
        for stdout, stderr, expected_status in cases:
            with self.subTest(stdout=stdout, stderr=stderr):
                summary = HELPER._verifier_summary(stdout, stderr, {}, {"peers": {}}, verifier)
                self.assertEqual(summary["status"], expected_status)
                self.assertIsNone(summary["fail_count"])
                self.assertEqual(summary["failures"], [])
                rendered = __import__("json").dumps(summary)
                self.assertNotIn("private detail", rendered)
                self.assertNotIn("Traceback", rendered)

    def test_verifier_summary_accepts_exact_consistent_terminal_marker(self):
        verifier = types.SimpleNamespace(expected_checks=lambda *_args: ({}, []))
        marker = (
            "EVIDENCE-CONSISTENT for this run only: kernel enforcement is shown by the PASS lines above, not by this tool.\n"
        )
        summary = HELPER._verifier_summary(b"PASS check: okay\n" + marker.encode(), b"", {}, {"peers": {}}, verifier)
        self.assertEqual(summary["status"], "PARSED")
        self.assertEqual(summary["fail_count"], 0)
        self.assertEqual(summary["reason_code"], "VERIFIER_PRINTED_CONSISTENT_MARKER")

    def test_verifier_summary_accepts_ack_hold_terminal_shapes_without_exposing_payload(self):
        verifier = types.SimpleNamespace(expected_checks=lambda *_args: ({}, []))
        ack_payload = "a" * 64 + ":" + "b" * 32 + ":post:nginx:" + "c" * 64 + ":check-one"
        cases = [
            (
                f"UNPROVEN_COUNT=1\nUNPROVEN_IDS=private-check\n".encode(),
                f"ACCEPTANCE=HOLD;REASON=owner_unproven_ack_required\nACK_REQUIRED=--ack-unproven={ack_payload}\n".encode(),
                "ACK_REQUIRED",
            ),
            (
                b"UNPROVEN_COUNT=1\nUNPROVEN_IDS=private-check\n",
                b"ACCEPTANCE=HOLD;REASON=unproven_ack_mismatch\n",
                "ACK_MISMATCH",
            ),
            (
                b"",
                b"ACCEPTANCE=HOLD;REASON=unproven_ack_without_unproven_ids\n",
                "ACK_WITHOUT_IDS",
            ),
        ]
        for stdout, stderr, reason_code in cases:
            with self.subTest(reason_code=reason_code):
                summary = HELPER._verifier_summary(stdout, stderr, {}, {"peers": {}}, verifier)
                self.assertEqual(summary["status"], "PARSED")
                self.assertEqual(summary["reason_code"], reason_code)
                self.assertEqual(summary["fail_count"], 0)
                self.assertNotIn(ack_payload, __import__("json").dumps(summary))
                self.assertNotIn("private-check", __import__("json").dumps(summary))

    def test_verifier_summary_rejects_terminal_count_mismatch(self):
        verifier = types.SimpleNamespace(expected_checks=lambda *_args: ({}, []))
        summary = HELPER._verifier_summary(
            b"FAIL scm-rights: unexpected outcome\n", b"REJECTED: 0 failure(s)\n",
            {}, {"peers": {}}, verifier)
        self.assertEqual(summary["status"], "UNRECOGNIZED_OUTPUT")
        self.assertIsNone(summary["fail_count"])

    def test_probe_identity_and_result_fields_are_allowlisted_and_redacted(self):
        secret = "/private/path/raw-secret-message"
        doc = {
            "schema": 2, "mode": "confined", "profile": "wpcaregrid-nginx",
            "label": secret, "pid": 321, "starttime_ticks": 12,
            "kernel_start_ns": 100, "started_ns": 101, "ended_ns": 102,
            "boot_id": "a" * 32, "matrix_sha256": HELPER.PINNED_PACKAGE_FILES["acceptance/matrix.json"],
            "peers": {}, "results": [{"id": secret, "state": secret, "stage": secret, "errno": 1}],
            "fd0": {"state": secret, "errno": 2}, "scm": {}, "scm_socket": {},
        }
        verifier = types.SimpleNamespace(expected_checks=lambda *_args: ({}, []))
        summary, _parsed, status = HELPER._probe_summary(
            "wpcaregrid-nginx-confined.json", __import__("json").dumps(doc).encode(),
            {"profiles": {"wpcaregrid-nginx": {"peer_roles": []}}}, "confined", verifier,
        )
        self.assertEqual(status, "parsed")
        self.assertEqual(summary["profile"], "wpcaregrid-nginx")
        self.assertEqual(summary["label_class"], "unexpected-redacted")
        self.assertEqual(summary["results"][0]["id"], "UNKNOWN_RESULT")
        self.assertEqual(summary["results"][0]["state"], "UNKNOWN")
        self.assertNotIn(secret, __import__("json").dumps(summary))

    def test_probe_identity_mismatches_disable_audit_correlation(self):
        matrix_sha = HELPER.PINNED_PACKAGE_FILES["acceptance/matrix.json"]
        valid = {
            "schema": 2, "mode": "confined", "profile": "wpcaregrid-nginx",
            "label": "wpcaregrid-nginx-probe (enforce)", "pid": 321, "starttime_ticks": 12,
            "kernel_start_ns": 100, "started_ns": 101, "ended_ns": 102,
            "boot_id": "a" * 32, "matrix_sha256": matrix_sha,
            "peers": {}, "results": [], "fd0": {}, "scm": {}, "scm_socket": {},
        }
        mismatches = {
            "schema": {"schema": 3},
            "mode": {"mode": "baseline"},
            "profile": {"profile": "other-profile"},
            "label": {"label": "raw-sensitive-label"},
            "matrix": {"matrix_sha256": "0" * 64},
            "boot": {"boot_id": "invalid"},
            "window": {"ended_ns": 100},
            "pid": {"pid": 0},
            "starttime": {"starttime_ticks": 0},
        }
        verifier = types.SimpleNamespace(expected_checks=lambda *_args: ({}, []))
        for case, updates in mismatches.items():
            with self.subTest(case=case):
                doc = {**valid, **updates}
                summary, _parsed, status = HELPER._probe_summary(
                    "wpcaregrid-nginx-confined.json", __import__("json").dumps(doc).encode(),
                    {"profiles": {"wpcaregrid-nginx": {"peer_roles": []}}}, "confined", verifier,
                )
                self.assertEqual(status, "parsed")
                self.assertFalse(summary["audit_correlation_eligible"])

    def test_ineligible_parsed_probe_suppresses_audit_checks(self):
        package = {"matrix": {}, "files": {}}
        baseline_doc = {"boot_id": "a" * 32}
        confined_doc = {"boot_id": "a" * 32}
        def probe(name, *_args):
            if name.endswith("baseline.json"):
                return ({"audit_correlation_eligible": True}, baseline_doc, "parsed")
            return ({"audit_correlation_eligible": False}, confined_doc, "parsed")
        audit_result = {"status": "PARSED", "check_correlation": "DIAGNOSTIC_ONLY", "checks": [{"id": "x"}]}
        with mock.patch.object(HELPER.os, "geteuid", return_value=0), \
             mock.patch.object(HELPER, "_load_pins", return_value=(package, object())), \
             mock.patch.object(HELPER, "_evidence_manifest", return_value=({}, {}, [])), \
             mock.patch.object(HELPER, "_probe_summary", side_effect=probe), \
             mock.patch.object(HELPER, "_audit_summary", return_value=audit_result) as audit:
            report = HELPER.summarize()
        self.assertIsNone(audit.call_args.args[2])
        self.assertEqual(report["audit"]["check_correlation"], "UNKNOWN")
        self.assertNotIn("checks", report["audit"])
        self.assertIn("confined-identity-or-window-invalid", report["audit"]["reason_codes"])

    def test_stderr_sidecars_are_summarized_independently(self):
        probe_error = b"permission denied"
        launcher_error = b"systemd-run: transient service failed"
        summaries = {
            "wpcaregrid-nginx-confined.stderr": HELPER._stderr_summary(probe_error),
            "wpcaregrid-nginx-confined.stderr.systemd-run": HELPER._stderr_summary(launcher_error),
        }
        self.assertEqual(set(summaries), {
            "wpcaregrid-nginx-confined.stderr",
            "wpcaregrid-nginx-confined.stderr.systemd-run",
        })
        self.assertNotEqual(summaries[next(iter(summaries))]["reason_class"], "")
        self.assertFalse(any("permission denied" in str(value) for value in summaries.values()))
        self.assertFalse(any("transient service failed" in str(value) for value in summaries.values()))

    def test_audit_without_confined_json_reports_only_aggregate_unknown_correlation(self):
        secret = "/private/path/raw-secret"
        records = [{"profile": "wpcaregrid-nginx-probe", "pid": 42, "_ts_ns": 1,
                    "name": secret, "operation": "open"}]
        verifier = types.SimpleNamespace(parse_audit=lambda _text: (records, []))
        report = HELPER._audit_summary(b"synthetic", None, None, {}, verifier)
        self.assertEqual(report["pid_profile_window"]["probe_pid_correlation"], "UNKNOWN_CONFINED_JSON_UNAVAILABLE")
        self.assertEqual(report["pid_profile_window"]["probe_window_correlation"], "UNKNOWN_CONFINED_JSON_UNAVAILABLE")
        self.assertEqual(report["unconsumed_profile_records"], {
            "status": "UNKNOWN", "record_count": None, "groups": [],
        })
        self.assertNotIn(secret, __import__("json").dumps(report))
        self.assertNotIn("42", __import__("json").dumps(report))

    def test_unconsumed_audit_field_is_stable_for_absent_or_invalid_input(self):
        expected = {"status": "UNKNOWN", "record_count": None, "groups": []}
        absent = HELPER._audit_summary(None, None, None, {}, types.SimpleNamespace())
        invalid = HELPER._audit_summary(b"raw-private", None, None, {},
                                        types.SimpleNamespace(parse_audit=lambda _text: (_ for _ in ()).throw(ValueError())))
        self.assertEqual(absent["unconsumed_profile_records"], expected)
        self.assertEqual(invalid["unconsumed_profile_records"], expected)

    def test_audit_window_correlation_checks_parent_then_child_pid(self):
        boot = "a" * 32
        record = {"profile": "wpcaregrid-nginx-probe", "pid": 202, "operation": "open",
                  "name": "/allowed", "_ts_ns": 150, "_journal_ns": 150, "_boot": boot}
        def check_hit(records, used, profile, boot_id, result, ident, kind, item, role_profiles):
            pid, t0, t1 = result["pid"], result["t0"], result["t1"]
            for index, row in enumerate(records):
                if index in used or row.get("profile") != profile or row.get("_boot") != boot_id:
                    continue
                if row.get("pid") != pid or row.get("operation") != "open" or not t0 <= row.get("_ts_ns", -1) <= t1:
                    continue
                if row.get("name") != item["path"]:
                    continue
                return index
            return None
        verifier = types.SimpleNamespace(
            parse_audit=lambda _text: ([record], []), expected_checks=lambda *_args: ({
                "file:one": ("file", {"access": "read", "path": "/allowed"}),
            }, []),
            check_audit_hit=check_hit, FILE_OPS={"read": {"open"}}, EPS_NS=0,
            DENIED=(13, 1), EFAULT=14, optional_allow_unproven=lambda *_args: False,
        )
        confined = {
            "boot_id": boot, "started_ns": 100, "ended_ns": 200,
            "peers": {}, "pid": 101,
            "results": [{"id": "file:one", "pid": 101, "child": 202, "t0": 100, "t1": 200, "errno": 13}],
        }
        report = HELPER._audit_summary(b"synthetic", {"results": [{"id": "file:one", "errno": 0}]}, confined, {"role_profiles": {}}, verifier)
        check = report["checks"][0]
        self.assertFalse(check["verifier_window_hit"])
        self.assertTrue(check["diagnostic_child_window_hit"])
        self.assertEqual(check["verifier_window_hit_scope"], "PINNED_CHECK_AUDIT_HIT_PARENT_PID")

    def test_calibration_child_maps_preserves_record_index_zero(self):
        boot = "b" * 32
        probe = "wpcaregrid-nginx-probe"
        for matching_pid in (10, 20):
            calls = []
            record = {"profile": probe, "pid": matching_pid, "operation": "ptrace", "peer": probe,
                      "_boot": boot, "_ts_ns": 150, "_journal_ns": 150, "_serial": ("0", "0", "1")}

            def check_hit(records, used, profile, boot_id, result, ident, kind, item, role_profiles):
                calls.append(result["pid"])
                if result["pid"] == matching_pid and records[0]["pid"] == matching_pid:
                    return 0
                return None

            verifier = types.SimpleNamespace(
                parse_audit=lambda _text: ([record], []),
                expected_checks=lambda *_args: ({"calibration:child-maps": ("calibration", {})}, set()),
                check_audit_hit=check_hit, FILE_OPS={}, EPS_NS=0,
                DENIED=(13, 1), EFAULT=14, optional_allow_unproven=lambda *_args: False,
            )
            confined = {"pid": 10, "started_ns": 100, "ended_ns": 200, "boot_id": boot,
                        "peers": {}, "results": [{"id": "calibration:child-maps", "pid": 10,
                                  "child": 20, "t0": 100, "t1": 200, "errno": 13}]}
            summary = HELPER._audit_summary(b"synthetic", {"results": [{"id": "calibration:child-maps", "errno": 0}]}, confined, {"role_profiles": {}}, verifier)
            if matching_pid == 10:
                self.assertTrue(summary["checks"][0]["verifier_window_hit"])
                self.assertFalse(summary["checks"][0]["diagnostic_child_window_hit"])
                self.assertEqual(calls, [10])
            else:
                self.assertFalse(summary["checks"][0]["verifier_window_hit"])
                self.assertTrue(summary["checks"][0]["diagnostic_child_window_hit"])
                self.assertEqual(calls, [10, 20])

    def test_progress_pipe_emits_only_fixed_stage_enums(self):
        read_fd, write_fd = os.pipe()
        original_fd = HELPER._PROGRESS_FD
        try:
            HELPER._PROGRESS_FD = write_fd
            HELPER._progress("PIN_LOAD")
            HELPER._progress("/private/path/raw-message")
            os.close(write_fd)
            write_fd = -1
            self.assertEqual(os.read(read_fd, 128), b"PIN_LOAD\n")
        finally:
            HELPER._PROGRESS_FD = original_fd
            os.close(read_fd)
            if write_fd >= 0:
                os.close(write_fd)

    def test_ast_contains_no_write_or_network_or_subprocess_api(self):
        tree = ast.parse(HELPER_PATH.read_text(encoding="utf-8"))
        forbidden_imports = {
            "subprocess", "socket", "urllib", "http", "requests", "pathlib", "tempfile", "shutil"
        }
        os_open_calls = []
        parents = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parents[child] = parent
        # pathlib is used only by the test harness, never by the helper.
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertTrue(all(alias.name.split(".", 1)[0] not in forbidden_imports for alias in node.names))
            elif isinstance(node, ast.ImportFrom):
                self.assertNotIn((node.module or "").split(".", 1)[0], forbidden_imports)
            elif isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name):
                    self.assertNotIn(func.id, {"open", "compileall", "system", "popen"})
                if isinstance(func, ast.Attribute):
                    if func.attr == "replace":
                        receiver = func.value
                        safe_conversion = (
                            isinstance(receiver, ast.Call)
                            and (
                                (isinstance(receiver.func, ast.Attribute) and receiver.func.attr == "strptime")
                                or (isinstance(receiver.func, ast.Name) and receiver.func.id == "str")
                            )
                        )
                        self.assertTrue(safe_conversion, "replace is allowed only for the two audited value conversions")
                    if func.attr == "write":
                        allowed_progress_write = isinstance(func.value, ast.Name) and func.value.id == "os"
                        self.assertTrue(allowed_progress_write, "only the progress-pipe os.write is permitted")
                        parent = parents.get(node)
                        while parent is not None and not isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            parent = parents.get(parent)
                        self.assertIsNotNone(parent)
                        self.assertEqual(parent.name, "_progress")
                    else:
                        self.assertNotIn(func.attr, {
                        "write", "writelines", "write_text", "write_bytes", "unlink", "remove", "mkdir",
                        "makedirs", "rmdir", "rename", "chmod", "chown", "truncate",
                        "mkstemp", "mkdtemp", "fdopen", "connect", "connect_ex", "Popen", "run",
                        })
                    if func.attr == "open":
                        allowed_os_open = isinstance(func.value, ast.Name) and func.value.id == "os"
                        self.assertTrue(allowed_os_open, "only guarded os.open with O_RDONLY is permitted")
                        self.assertEqual(len(node.args), 2)
                        flag_expr = node.args[1]
                        self.assertTrue(
                            (isinstance(flag_expr, ast.Name) and flag_expr.id == "flags")
                            or (isinstance(flag_expr, ast.Call)
                                and isinstance(flag_expr.func, ast.Name)
                                and flag_expr.func.id == "_directory_flags")
                        )
                        os_open_calls.append(node)
                    self.assertNotEqual(func.attr, "verify", "the diagnostic must never call the acceptance verifier")
        allowed_openers = {"_open_absolute_directory", "_open_dir_at", "_read_regular_at"}
        opener_names = set()
        for call in os_open_calls:
            parent = parents.get(call)
            while parent is not None and not isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
                parent = parents.get(parent)
            self.assertIsNotNone(parent)
            opener_names.add(parent.name)
        self.assertEqual(opener_names, allowed_openers)

    def test_verifier_source_matches_the_literal_pin(self):
        for relative, expected in HELPER.PINNED_PACKAGE_FILES.items():
            package_path = ROOT / "deploy/php-fpm-confinement/1.0.20" / relative
            self.assertEqual(hashlib.sha256(package_path.read_bytes()).hexdigest(), expected, relative)
            expected_mode = HELPER.PINNED_PACKAGE_MODES[relative]
            self.assertEqual(stat.S_IMODE(package_path.stat().st_mode), expected_mode, relative)

    def test_guarded_reader_opens_only_read_only(self):
        data = b"fixture bytes"
        fake_stat = types.SimpleNamespace(
            st_mode=stat.S_IFREG | 0o600, st_uid=0, st_gid=0, st_nlink=1,
            st_size=len(data), st_dev=11, st_ino=22, st_mtime_ns=33, st_ctime_ns=44,
        )
        flags_seen = []

        def guarded_open(_path, flags, **kwargs):
            self.assertEqual(kwargs, {"dir_fd": 123})
            flags_seen.append(flags)
            self.assertEqual(flags & os.O_ACCMODE, os.O_RDONLY)
            for name in ("O_WRONLY", "O_RDWR", "O_CREAT", "O_TRUNC", "O_APPEND"):
                self.assertFalse(flags & getattr(os, name, 0), name)
            self.assertTrue(flags & os.O_NOFOLLOW)
            self.assertTrue(flags & os.O_NONBLOCK)
            return 91

        chunks = [data, b""]
        with mock.patch.object(HELPER.os, "lstat", return_value=fake_stat), \
             mock.patch.object(HELPER.os, "open", side_effect=guarded_open), \
             mock.patch.object(HELPER.os, "stat", return_value=fake_stat), \
             mock.patch.object(HELPER.os, "fstat", return_value=fake_stat), \
             mock.patch.object(HELPER.os, "read", side_effect=lambda _fd, _size: chunks.pop(0)), \
             mock.patch.object(HELPER.os, "close", return_value=None):
            actual, metadata = HELPER._read_regular_at(123, "input", expected_mode=0o600)

        self.assertEqual(actual, data)
        self.assertEqual(metadata["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(len(flags_seen), 1)

    def test_reader_rejects_metadata_hash_and_race_mismatches(self):
        data = b"fixture bytes"
        original = types.SimpleNamespace(
            st_mode=stat.S_IFREG | 0o600, st_uid=0, st_gid=0, st_nlink=1,
            st_size=len(data), st_dev=11, st_ino=22, st_mtime_ns=33, st_ctime_ns=44,
        )
        bad_inputs = (
            ({"st_uid": 1000}, "input-metadata", None),
            ({"st_mode": stat.S_IFREG | 0o644}, "input-mode", 0o600),
            ({"st_nlink": 2}, "input-metadata", None),
        )
        for changes, code, expected_mode in bad_inputs:
            attrs = vars(original).copy()
            attrs.update(changes)
            bad_stat = types.SimpleNamespace(**attrs)
            with self.subTest(code=code, changes=changes), \
                 mock.patch.object(HELPER.os, "stat", return_value=bad_stat), \
                 mock.patch.object(HELPER.os, "open") as open_mock:
                with self.assertRaises(HELPER.DiagnosticHold) as caught:
                    HELPER._read_regular_at(123, "input", expected_mode=expected_mode)
                self.assertEqual(caught.exception.code, code)
                open_mock.assert_not_called()

        changed = types.SimpleNamespace(**{**vars(original), "st_ino": 99})
        with mock.patch.object(HELPER.os, "stat", return_value=original), \
             mock.patch.object(HELPER.os, "open", return_value=91), \
             mock.patch.object(HELPER.os, "fstat", return_value=changed), \
             mock.patch.object(HELPER.os, "close") as close_mock:
            with self.assertRaises(HELPER.DiagnosticHold) as caught:
                HELPER._read_regular_at(123, "input")
            self.assertEqual(caught.exception.code, "input-raced")
            close_mock.assert_called_once_with(91)

        drifted = types.SimpleNamespace(**{**vars(original), "st_mtime_ns": 34})
        chunks = [data, b""]
        with mock.patch.object(HELPER.os, "stat", return_value=original), \
             mock.patch.object(HELPER.os, "open", return_value=91), \
             mock.patch.object(HELPER.os, "fstat", side_effect=[original, drifted]), \
             mock.patch.object(HELPER.os, "read", side_effect=lambda _fd, _size: chunks.pop(0)), \
             mock.patch.object(HELPER.os, "close"):
            with self.assertRaises(HELPER.DiagnosticHold) as caught:
                HELPER._read_regular_at(123, "input")
            self.assertEqual(caught.exception.code, "input-raced")

        chunks = [data, b""]
        with mock.patch.object(HELPER.os, "stat", return_value=original), \
             mock.patch.object(HELPER.os, "open", return_value=91), \
             mock.patch.object(HELPER.os, "fstat", return_value=original), \
             mock.patch.object(HELPER.os, "read", side_effect=lambda _fd, _size: chunks.pop(0)), \
             mock.patch.object(HELPER.os, "close"):
            with self.assertRaises(HELPER.DiagnosticHold) as caught:
                HELPER._read_regular_at(123, "input", expected_sha256="0" * 64)
            self.assertEqual(caught.exception.code, "pinned-input-digest-mismatch")

        small = types.SimpleNamespace(**{**vars(original), "st_size": 4})
        chunks = [b"12345"]
        with mock.patch.object(HELPER, "MAX_FILE_BYTES", 4), \
             mock.patch.object(HELPER.os, "stat", return_value=small), \
             mock.patch.object(HELPER.os, "open", return_value=91), \
             mock.patch.object(HELPER.os, "fstat", return_value=small), \
             mock.patch.object(HELPER.os, "read", side_effect=lambda _fd, _size: chunks.pop(0)), \
             mock.patch.object(HELPER.os, "close"):
            with self.assertRaises(HELPER.DiagnosticHold) as caught:
                HELPER._read_regular_at(123, "input")
            self.assertEqual(caught.exception.code, "input-size-bound")

    def test_directory_and_file_openers_reject_nul_before_syscalls(self):
        with mock.patch.object(HELPER.os, "stat") as stat_mock, mock.patch.object(HELPER.os, "open") as open_mock:
            with self.assertRaises(HELPER.DiagnosticHold) as caught:
                HELPER._open_dir_at(77, "bad\x00component")
            self.assertEqual(caught.exception.code, "directory-component-invalid")
            stat_mock.assert_not_called()
            open_mock.assert_not_called()
            with self.assertRaises(HELPER.DiagnosticHold) as caught:
                HELPER._read_regular_at(77, "bad\x00name")
            self.assertEqual(caught.exception.code, "input-name-invalid")
            stat_mock.assert_not_called()
            open_mock.assert_not_called()

    def test_dirfd_open_detects_directory_replacement(self):
        before = types.SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=0, st_gid=0,
                                       st_nlink=2, st_dev=1, st_ino=10)
        replaced = types.SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=0, st_gid=0,
                                         st_nlink=2, st_dev=1, st_ino=11)
        with mock.patch.object(HELPER.os, "stat", return_value=before) as stat_mock, \
             mock.patch.object(HELPER.os, "open", return_value=91) as open_mock, \
             mock.patch.object(HELPER.os, "fstat", return_value=replaced), \
             mock.patch.object(HELPER.os, "close") as close_mock:
            with self.assertRaises(HELPER.DiagnosticHold) as caught:
                HELPER._open_dir_at(77, "child", expected_mode=0o755)
        self.assertEqual(caught.exception.code, "directory-raced")
        self.assertEqual(stat_mock.call_args.kwargs, {"dir_fd": 77, "follow_symlinks": False})
        self.assertEqual(open_mock.call_args.kwargs, {"dir_fd": 77})
        self.assertEqual(open_mock.call_args.args[1] & os.O_ACCMODE, os.O_RDONLY)
        self.assertTrue(open_mock.call_args.args[1] & os.O_NOFOLLOW)
        self.assertTrue(open_mock.call_args.args[1] & os.O_DIRECTORY)
        close_mock.assert_called_once_with(91)

    def test_untrusted_names_and_preflight_keys_are_not_echoed(self):
        info = types.SimpleNamespace(
            st_mode=stat.S_IFREG | 0o600, st_uid=0, st_gid=0, st_nlink=1,
            st_size=5, st_mtime_ns=7,
        )
        rendered = HELPER._meta("/private/token-value", info)
        self.assertEqual(rendered["basename"], "UNKNOWN_BASENAME")
        self.assertNotIn("token-value", str(rendered))

        preflight = HELPER._preflight_summary(
            b'{"pin_checks":{"verifier":true,"secret-key":"leak"},'
            b'"service_rcs":{"nginx":0,"secret-service":9}}'
        )
        self.assertEqual(preflight["pin_checks"], {"verifier": True})
        self.assertEqual(preflight["service_rcs"], {"nginx": 0})
        self.assertNotIn("secret", str(preflight))

    def test_symlinks_and_unallowlisted_files_are_never_opened(self):
        symlink_stat = types.SimpleNamespace(
            st_mode=stat.S_IFLNK | 0o777, st_uid=0, st_gid=0, st_nlink=1,
            st_size=18, st_mtime_ns=7,
        )
        regular_stat = types.SimpleNamespace(
            st_mode=stat.S_IFREG | 0o600, st_uid=0, st_gid=0, st_nlink=1,
            st_size=12, st_mtime_ns=7,
        )
        with mock.patch.object(HELPER, "_open_absolute_directory", return_value=10), \
             mock.patch.object(HELPER, "_open_dir_at", return_value=11), \
             mock.patch.object(HELPER.os, "listdir", return_value=["private-link", "private-file"]), \
             mock.patch.object(HELPER.os, "stat", side_effect=[symlink_stat, regular_stat]), \
             mock.patch.object(HELPER.os, "close", return_value=None), \
             mock.patch.object(HELPER.os, "open", side_effect=AssertionError("untrusted evidence must not be opened")):
            manifest, selected, unknown = HELPER._evidence_manifest(
                HELPER.os.path.join(HELPER.ENVELOPE_DIR, HELPER.RUN_DIR_NAME)
            )
        self.assertEqual(selected, {})
        self.assertEqual(len(unknown), 2)
        self.assertTrue(all(row["basename"] == "UNKNOWN_BASENAME" for row in manifest))
        self.assertTrue(all(row["sha256"] is None for row in manifest))

    def test_state_stage_and_stderr_are_enum_only(self):
        self.assertEqual(HELPER._bounded_token("unexpected-secret", HELPER.RESULT_STATES), "UNKNOWN")
        self.assertEqual(HELPER._bounded_token("connect", HELPER.RESULT_STAGES), "connect")
        for raw, expected in (
            (b"label mismatch private/path", "label-refusal"),
            (b"fixture mismatch private/path", "fixture-refusal"),
            (b"Traceback (most recent call last):", "traceback"),
            (b"arbitrary secret value", "other"),
            (b"", "empty"),
        ):
            self.assertEqual(HELPER._stderr_class(raw), expected)


    def test_traceback_summary_emits_only_allowlisted_metadata(self):
        raw = (b'Traceback (most recent call last):\n'
               b'  File "/root/private/path/probe.py", line 427, in main\n'
               b'PermissionError: /root/private/secret/value\n')
        summary = HELPER._traceback_summary(raw)
        rendered = str(summary)
        self.assertEqual(summary, {
            "status": "PARSED", "exception_class": "PermissionError", "frame_count": 1,
            "thrower_basename": "probe.py", "thrower_function": "main", "thrower_line": 427,
        })
        for forbidden in ("/root", "private", "secret", "PermissionError:"):
            self.assertNotIn(forbidden, rendered)

    def test_traceback_summary_hides_unrecognized_class_and_filename(self):
        raw = (b'Traceback (most recent call last):\n'
               b'  File "/etc/private/tokenized.py", line 9, in call\n'
               b'vendor.secret.Error: sensitive-message\n')
        summary = HELPER._traceback_summary(raw)
        self.assertEqual(summary["exception_class"], "OTHER_EXCEPTION")
        self.assertEqual(summary["thrower_basename"], "OTHER_BASENAME")
        self.assertNotIn("tokenized", str(summary))
        self.assertNotIn("sensitive", str(summary))

    def test_stderr_report_fields_never_echo_raw_input_or_exception_message(self):
        raw = (b'Traceback (most recent call last):\n'
               b'  File "/root/private/raw-path/probe.py", line 12, in main\n'
               b'PermissionError: raw-exception-message-secret\n')
        summary = HELPER._stderr_summary(raw)
        rendered = __import__("json").dumps(summary, sort_keys=True)
        self.assertEqual(summary["status"], "BOUND")
        self.assertEqual(summary["traceback"]["status"], "PARSED")
        self.assertFalse(summary["raw_text_emitted"])
        for forbidden in ("raw-path", "/root", "private", "raw-exception-message-secret", raw.decode()):
            self.assertNotIn(forbidden, rendered)

    def test_traceback_summary_rejects_unparsed_intermediate_lines(self):
        raw = (b'Traceback (most recent call last):\n'
               b'  File "/safe/probe.py", line 41, in call\n'
               b'not a traceback line\n'
               b'ValueError: secret\n')
        summary = HELPER._traceback_summary(raw)
        self.assertEqual(summary["status"], "UNPARSEABLE")
        self.assertEqual(summary["parse_failure_stage"], "FIRST_HEADER_SUFFIX_INVALID")
        self.assertNotIn("secret", str(summary))

    def test_traceback_summary_accepts_chained_and_syntax_context_structure(self):
        raw = (b'Traceback (most recent call last):\n'
               b'  File "/safe/first.py", line 10, in first\n'
               b'    raise ValueError()\n'
               b'ValueError: hidden-one\n'
               b'\n'
               b'The above exception was the direct cause of the following exception:\n'
               b'\n'
               b'Traceback (most recent call last):\n'
               b'  File "/safe/probe.py", line 427, in main\n'
               b'    bad syntax\n'
               b'    ^\n'
               b'TypeError: hidden-two\n')
        summary = HELPER._traceback_summary(raw)
        self.assertEqual(summary["status"], "PARSED")
        self.assertEqual(summary["exception_class"], "TypeError")
        self.assertEqual(summary["frame_count"], 2)
        self.assertEqual(summary["thrower_basename"], "probe.py")
        self.assertEqual(summary["thrower_line"], 427)
        self.assertNotIn("hidden", str(summary))
        self.assertNotIn("bad syntax", str(summary))

    def test_traceback_summary_rejects_extra_chain_separator_lines(self):
        raw = (b'Traceback (most recent call last):\n'
               b'  File "/safe/first.py", line 10, in first\n'
               b'ValueError: hidden-one\n'
               b'\n'
               b'not a chain marker\n'
               b'\n'
               b'The above exception was the direct cause of the following exception:\n'
               b'\n'
               b'Traceback (most recent call last):\n'
               b'  File "/safe/probe.py", line 427, in main\n'
               b'TypeError: hidden-two\n')
        summary = HELPER._traceback_summary(raw)
        self.assertEqual(summary["status"], "UNPARSEABLE")
        self.assertEqual(summary["parse_failure_stage"], "FIRST_HEADER_SUFFIX_INVALID")

    def test_traceback_summary_rejects_unsupported_multiline_exception_groups(self):
        raw = (b'Traceback (most recent call last):\n'
               b'  File "/safe/probe.py", line 9, in run\n'
               b'ExceptionGroup: grouped\n'
               b'  +-+---------------- 1 ----------------\n')
        summary = HELPER._traceback_summary(raw)
        self.assertEqual(summary["status"], "UNSUPPORTED_EXCEPTION_FORMAT")
        self.assertEqual(summary["parse_failure_stage"], "FIRST_HEADER_SUFFIX_INVALID")
        self.assertEqual(summary["parse_failure_substage"], "UNSUPPORTED_EXCEPTION_FORMAT")

    def test_traceback_summary_fails_closed_for_unbounded_or_malformed_input(self):
        self.assertEqual(HELPER._traceback_summary(None), {"status": "ABSENT_OR_UNKNOWN"})
        self.assertEqual(HELPER._traceback_summary(b""), {"status": "EMPTY"})
        over_bound = HELPER._traceback_summary(b"x" * (HELPER._MAX_TRACEBACK_BYTES + 1))
        self.assertEqual(over_bound["status"], "OVER_BOUND")
        self.assertEqual(over_bound["parse_failure_stage"], "OVER_BOUND")
        self.assertEqual(over_bound["next_line_category"], "OVER_BOUND")
        malformed_utf8 = HELPER._traceback_summary(b"\xffraw-secret")
        self.assertEqual(malformed_utf8["next_line_category"], "MALFORMED_UTF8")
        self.assertNotIn("raw-secret", __import__("json").dumps(malformed_utf8))
        malformed = HELPER._traceback_summary(b"Traceback (most recent call last):\nnot a frame\nValueError: x")
        self.assertEqual(malformed["status"], "UNPARSEABLE")
        self.assertEqual(malformed["parse_failure_stage"], "FIRST_HEADER_SUFFIX_INVALID")

    def test_traceback_summary_failure_stage_covers_rejected_grammar_without_echoing_input(self):
        header = b"Traceback (most recent call last):\n"
        frame = b'  File "/root/private/probe.py", line 41, in call\n'
        exception = b"ValueError: raw-exception-message-secret\n"
        chain = b"During handling of the above exception, another exception occurred:"
        valid_first = header + frame + exception
        cases = (
            ("no-header", b"system error: raw-exception-message-secret", "NO_EXACT_TRACEBACK_HEADER", None),
            ("blank-input", b"\n\n", "NO_EXACT_TRACEBACK_HEADER", None),
            ("header-without-frame", header + exception, "FIRST_HEADER_SUFFIX_INVALID", "NO_FRAME_AFTER_HEADER"),
            ("header-eof", header, "FIRST_HEADER_SUFFIX_INVALID", "NO_FRAME_AFTER_HEADER"),
            ("unexpected-after-header", header + b"wrapper raw-prefix-secret\n" + exception,
             "FIRST_HEADER_SUFFIX_INVALID", "UNEXPECTED_LINE_AFTER_HEADER"),
            ("malformed-frame", header + b'  File "/root/private/probe.py", line bad, call\n' + exception,
             "FIRST_HEADER_SUFFIX_INVALID", "MALFORMED_FRAME_LINE"),
            ("malformed-frame-unquoted-path", header + b"  File /root/private/probe.py, line 41, in call\n" + exception,
             "FIRST_HEADER_SUFFIX_INVALID", "MALFORMED_FRAME_LINE"),
            ("missing-exception", header + frame, "FIRST_HEADER_SUFFIX_INVALID", "MISSING_EXCEPTION_SUMMARY"),
            ("malformed-exception", header + frame + b"not an exception raw-secret\n",
             "FIRST_HEADER_SUFFIX_INVALID", "MALFORMED_EXCEPTION_SUMMARY"),
            ("missing-chain-separator", valid_first + b"raw-secret-missing-separator\n" + chain + b"\n" + header + frame + exception,
             "FIRST_HEADER_SUFFIX_INVALID", "EXPECTED_SEPARATOR_AFTER_EXCEPTION"),
            ("extra-before-chain", valid_first + b"\nraw-secret-before-chain\n\n" + chain + b"\n\n" + header + frame + exception,
             "FIRST_HEADER_SUFFIX_INVALID", "EXPECTED_CHAIN_MARKER"),
            ("wrong-chain-marker", valid_first + b"\nnot a marker raw-secret\n\n" + header + frame + exception,
             "FIRST_HEADER_SUFFIX_INVALID", "EXPECTED_CHAIN_MARKER"),
            ("missing-chain-trailing-separator", valid_first + b"\n" + chain + b"\nraw-secret-after-marker\n" + header + frame + exception,
             "FIRST_HEADER_SUFFIX_INVALID", "EXPECTED_SEPARATOR_AFTER_CHAIN_MARKER"),
            ("extra-after-chain", valid_first + b"\n" + chain + b"\n\nraw-secret-after-separator\n" + header + frame + exception,
             "FIRST_HEADER_SUFFIX_INVALID", "EXPECTED_NEXT_TRACEBACK_HEADER"),
            ("wrong-chained-header", valid_first + b"\n" + chain + b"\n\nnot a header raw-secret\n",
             "FIRST_HEADER_SUFFIX_INVALID", "EXPECTED_NEXT_TRACEBACK_HEADER"),
            ("too-many-context-lines", header + frame + b"    source one\n    source two\n    source three\n" + exception,
             "FIRST_HEADER_SUFFIX_INVALID", "SOURCE_CONTEXT_OVER_BOUND"),
        )
        for name, raw, expected_stage, expected_substage in cases:
            with self.subTest(name=name):
                summary = HELPER._traceback_summary(raw)
                self.assertEqual(summary["status"], "UNPARSEABLE")
                self.assertEqual(summary["parse_failure_stage"], expected_stage)
                self.assertEqual(summary["frame_count"], 0)
                if expected_substage is None:
                    self.assertNotIn("parse_failure_substage", summary)
                else:
                    self.assertEqual(summary["parse_failure_substage"], expected_substage)
                rendered = __import__("json").dumps(summary, sort_keys=True)
                self.assertNotIn("raw-exception-message-secret", rendered)
                self.assertNotIn("raw-secret", rendered)
                self.assertNotIn("/root", rendered)
                self.assertNotIn(raw.decode("utf-8"), rendered)

    def test_rejected_post_exception_line_has_only_fixed_structural_category(self):
        header = b"Traceback (most recent call last):\n"
        frame = b'  File "/root/private/probe.py", line 8, in call\n'
        exception = b"ValueError: raw-exception-secret\n"
        cases = (
            (b"During handling of the above exception, another exception occurred:", "EXACT_CHAIN_MARKER"),
            (b"Traceback (most recent call last):", "EXACT_TRACEBACK_HEADER"),
            (b"TypeError: raw-next-exception-secret", "VALID_EXCEPTION_SUMMARY"),
            (b"Exception ignored in: <function raw-secret>", "EXCEPTION_IGNORED_PREFIX"),
            (b'  File "/private/raw-path.py", line 8, in call', "FRAME_LIKE_LINE"),
            (b"    raw-indented-secret", "INDENTED_LINE"),
            (b"ERROR: raw-error-secret", "GENERIC_ERROR_PREFIX"),
            (b"launcher raw-next-line-secret", "OTHER_NONBLANK"),
        )
        for raw_line, expected in cases:
            with self.subTest(category=expected):
                summary = HELPER._traceback_summary(header + frame + exception + raw_line + b"\n")
                self.assertEqual(summary["parse_failure_substage"], "EXPECTED_SEPARATOR_AFTER_EXCEPTION")
                self.assertEqual(summary["next_line_category"], expected)
                self.assertEqual(summary["exception_class"], "ValueError")
                self.assertEqual(summary["frame_count"], 0)
                self.assertEqual(summary["last_valid_frame"], {
                    "basename": "probe.py", "function": "call", "line": 8,
                })
                rendered = __import__("json").dumps(summary)
                for forbidden in (raw_line.decode(), "raw-exception-secret", "/root/private", "raw-secret", "raw-path", "raw-error"):
                    self.assertNotIn(forbidden, rendered)
        unknown_exception = HELPER._traceback_summary(
            header + frame + b"PrivateExceptionNameError: raw-exception-message\n"
            + b"mystery raw-next-line\n"
        )
        self.assertEqual(unknown_exception["exception_class"], "OTHER_EXCEPTION")
        self.assertEqual(unknown_exception["next_line_category"], "OTHER_NONBLANK")
        self.assertEqual(unknown_exception["last_valid_frame"], {
            "basename": "probe.py", "function": "call", "line": 8,
        })
        rendered = __import__("json").dumps(unknown_exception)
        for forbidden in ("PrivateExceptionNameError", "raw-exception-message", "mystery raw-next-line", "/root/private"):
            self.assertNotIn(forbidden, rendered)

    def test_traceback_summary_accepts_only_complete_chained_suffix_after_prefix(self):
        prefix = b"systemd-run diagnostic prefix raw-prefix-secret\n"
        header = b"Traceback (most recent call last):\n"
        frame_one = b'  File "/root/private/first.py", line 9, in inner\n'
        frame_two = b'  File "/root/private/probe.py", line 27, in main\n'
        chain = b"\nDuring handling of the above exception, another exception occurred:\n\n"
        first = header + frame_one + b"ValueError: raw-inner-message\n"
        final = header + frame_two + b"PermissionError: raw-final-message\n"
        raw = prefix + first + chain + final

        summary = HELPER._traceback_summary(raw)
        self.assertEqual(summary, {
            "status": "PARSED", "exception_class": "PermissionError", "frame_count": 2,
            "thrower_basename": "probe.py", "thrower_function": "main", "thrower_line": 27,
            "parse_failure_stage": "PREFIX_BEFORE_TRACEBACK",
        })
        rendered = __import__("json").dumps(summary, sort_keys=True)
        for forbidden in ("raw-prefix-secret", "raw-inner-message", "raw-final-message", "/root", "private", raw.decode()):
            self.assertNotIn(forbidden, rendered)
        stderr_report = HELPER._stderr_summary(raw)
        stderr_rendered = __import__("json").dumps(stderr_report, sort_keys=True)
        self.assertFalse(stderr_report["raw_text_emitted"])
        self.assertEqual(stderr_report["traceback"], summary)
        for forbidden in ("raw-prefix-secret", "raw-inner-message", "raw-final-message", "/root", raw.decode()):
            self.assertNotIn(forbidden, stderr_rendered)

    def test_generic_error_wrapper_prefix_is_not_exception_summary(self):
        raw = (b"ERROR: raw-launcher-message\n"
               b"Traceback (most recent call last):\n"
               b'  File "/root/private/probe.py", line 12, in run\n'
               b"OSError: raw-exception-message\n")
        summary = HELPER._traceback_summary(raw)
        self.assertEqual(summary["status"], "PARSED")
        self.assertEqual(summary["parse_failure_stage"], "PREFIX_BEFORE_TRACEBACK")
        rendered = __import__("json").dumps(summary, sort_keys=True)
        for forbidden in ("raw-launcher-message", "raw-exception-message", "/root", raw.decode()):
            self.assertNotIn(forbidden, rendered)

    def test_traceback_summary_rejects_malformed_suffix_after_prefix(self):
        raw = (b"wrapper said error: raw-prefix-secret\n"
               b"Traceback (most recent call last):\n"
               b'  File "/root/private/probe.py", line 8, in call\n'
               b"ValueError: raw-message\n"
               b"trailing raw-suffix-secret\n")
        summary = HELPER._traceback_summary(raw)
        self.assertEqual(summary, {
            "status": "UNPARSEABLE", "parse_failure_stage": "FIRST_HEADER_SUFFIX_INVALID",
            "parse_failure_substage": "EXPECTED_SEPARATOR_AFTER_EXCEPTION",
            "frame_count": 0, "exception_class": "ValueError", "next_line_category": "OTHER_NONBLANK",
            "last_valid_frame": {"basename": "probe.py", "function": "call", "line": 8},
        })
        rendered = __import__("json").dumps(summary, sort_keys=True)
        for forbidden in ("raw-prefix-secret", "raw-message", "raw-suffix-secret", "/root", raw.decode()):
            self.assertNotIn(forbidden, rendered)

    def test_traceback_header_text_in_exception_message_is_not_a_header(self):
        raw = b"RuntimeError: Traceback (most recent call last): raw-message-secret\n"
        summary = HELPER._traceback_summary(raw)
        self.assertEqual(summary, {
            "status": "UNPARSEABLE", "parse_failure_stage": "NO_EXACT_TRACEBACK_HEADER",
            "frame_count": 0,
        })
        self.assertNotIn("raw-message-secret", __import__("json").dumps(summary))

        multiline_message = (b"RuntimeError: raw-prefix-message\n"
                             b"Traceback (most recent call last):\n"
                             b'  File "/root/private/probe.py", line 8, in call\n'
                             b"ValueError: raw-suffix-message\n")
        summary = HELPER._traceback_summary(multiline_message)
        self.assertEqual(summary, {
            "status": "UNPARSEABLE", "parse_failure_stage": "PREFIX_EXCEPTION_SUMMARY_BLOCKED_HEADER",
            "frame_count": 0,
        })
        rendered = __import__("json").dumps(summary)
        for forbidden in ("raw-prefix-message", "raw-suffix-message", "/root", multiline_message.decode()):
            self.assertNotIn(forbidden, rendered)

        class_only_message = (b"RuntimeError\n"
                              b"Traceback (most recent call last):\n"
                              b'  File "/root/private/probe.py", line 8, in call\n'
                              b"ValueError: raw-suffix-message\n")
        summary = HELPER._traceback_summary(class_only_message)
        self.assertEqual(summary, {
            "status": "UNPARSEABLE", "parse_failure_stage": "PREFIX_EXCEPTION_SUMMARY_BLOCKED_HEADER",
            "frame_count": 0,
        })
        rendered = __import__("json").dumps(summary)
        for forbidden in ("RuntimeError", "raw-suffix-message", "/root", class_only_message.decode()):
            self.assertNotIn(forbidden, rendered)

    def test_traceback_summary_rejects_multiple_unrelated_headers(self):
        header = b"Traceback (most recent call last):\n"
        frame = b'  File "/root/private/probe.py", line 8, in call\n'
        raw = (b"wrapper prefix raw-prefix-secret\n" + header + frame + b"ValueError: raw-one\n"
               + header + frame + b"TypeError: raw-two\n")
        summary = HELPER._traceback_summary(raw)
        self.assertEqual(summary, {
            "status": "UNPARSEABLE", "parse_failure_stage": "FIRST_HEADER_SUFFIX_INVALID",
            "parse_failure_substage": "EXPECTED_SEPARATOR_AFTER_EXCEPTION",
            "frame_count": 0, "exception_class": "ValueError", "next_line_category": "EXACT_TRACEBACK_HEADER",
            "last_valid_frame": {"basename": "probe.py", "function": "call", "line": 8},
        })
        rendered = __import__("json").dumps(summary, sort_keys=True)
        for forbidden in ("raw-prefix-secret", "raw-one", "raw-two", "/root", raw.decode()):
            self.assertNotIn(forbidden, rendered)

    def test_traceback_summary_failure_stages_cover_encoding_and_frame_bounds(self):
        invalid_encoding = HELPER._traceback_summary(b"\xffraw-secret")
        self.assertEqual(invalid_encoding, {
            "status": "UNPARSEABLE", "parse_failure_stage": "INVALID_ENCODING", "frame_count": 0,
            "next_line_category": "MALFORMED_UTF8",
        })
        frame = b'  File "/safe/probe.py", line 1, in f\n'
        too_many_frames = HELPER._traceback_summary(
            b"Traceback (most recent call last):\n" + frame * (HELPER._MAX_TRACEBACK_FRAMES + 1)
        )
        self.assertEqual(too_many_frames, {
            "status": "OVER_FRAME_BOUND", "parse_failure_stage": "FIRST_HEADER_SUFFIX_INVALID",
            "parse_failure_substage": "OVER_FRAME_BOUND",
            "frame_count": 0,
        })
        for summary in (invalid_encoding, too_many_frames):
            self.assertNotIn("raw-secret", str(summary))
            self.assertNotIn("Traceback", str(summary))

    def test_cli_emits_only_json_to_stdout_and_nothing_to_stderr(self):
        report = {"schema": 1, "diagnostic_only": True, "acceptance_verdict": "NOT_RUN"}
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.object(HELPER.sys, "argv", [str(HELPER_PATH)]), \
             mock.patch.object(HELPER, "summarize", return_value=report), \
             contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            rc = HELPER.main()
        self.assertEqual(rc, 0)
        self.assertEqual(stderr.getvalue(), "")
        self.assertEqual(__import__("json").loads(stdout.getvalue()), report)


if __name__ == "__main__":
    unittest.main()
