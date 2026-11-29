#!/usr/bin/env python3
"""Regression tests for the versioned 1.0.21 acceptance verifier and its audit-coverage contract."""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "deploy/php-fpm-confinement/1.0.21"
PREVIOUS = ROOT / "deploy/php-fpm-confinement/1.0.20"
ACCEPTANCE = PKG / "acceptance"
MATRIX_TEXT = (ACCEPTANCE / "matrix.json").read_text(encoding="utf-8")
MATRIX = json.loads(MATRIX_TEXT)


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


base = load(ROOT / "scripts/tests/php-fpm-confinement-test.py", "wpcg_gate2_base_test_helpers_1021")
base.ACCEPTANCE = ACCEPTANCE
base.MATRIX_TEXT = MATRIX_TEXT
base.PROFILES = {name: "" for name in MATRIX["profiles"]}
verifier = load(ACCEPTANCE / "verify-acceptance.py", "wpcg_verify_1021_test")


def capture_meta(profile: str, audit: str, confined: dict) -> dict:
    boot = str(confined["boot_id"]).replace("-", "")
    summary = verifier.audit_capture_summary(audit, boot, f"{profile}-probe")
    return {
        "schema": verifier.AUDIT_CAPTURE_SCHEMA,
        "package_version": MATRIX["version"],
        "profile": profile,
        "boot_id": boot,
        "since_epoch": confined["started_ns"] // 1_000_000_000 - 1,
        "until_epoch": confined["ended_ns"] // 1_000_000_000 + 2,
        "captured_ns": confined["ended_ns"] + 1,
        "journalctl_returncode": 0,
        "audit_sha256": hashlib.sha256(audit.encode("utf-8")).hexdigest(),
        "summary": summary,
        "complete": True,
        "reason_codes": [],
    }


def verify_all(profile="wpcaregrid-nginx", *, mutate=None, meta_mutate=None, drop_meta=False):
    module, matrix, baseline, confined, before, after, audit, ctx = base.synthetic_run(profile)
    state = {"matrix": MATRIX_TEXT, "baseline": baseline, "confined": confined,
             "before": before, "after": after, "audit": audit, "ctx": ctx}
    if mutate:
        mutate(state)
    meta = capture_meta(profile, state["audit"], state["confined"])
    if meta_mutate:
        meta_mutate(meta, state)
    sha = hashlib.sha256(state["audit"].encode("utf-8")).hexdigest()
    verdict = module.verify(state["matrix"], profile, "post", state["baseline"], state["confined"],
                            state["before"], state["after"], state["audit"], False,
                            None if drop_meta else meta, sha)
    return verdict, state, meta


def keep_first_denials(state, count=7):
    lines = [line for line in state["audit"].splitlines() if line.strip()]
    state["audit"] = "\n".join(lines[:count])
    state["confined"] = dict(state["confined"])


class Gate221VerifierTests(unittest.TestCase):
    def test_side_by_side_copy_preserves_runner_inputs_and_limits_policy_delta(self):
        previous_files = {p.relative_to(PREVIOUS).as_posix() for p in PREVIOUS.rglob("*") if p.is_file()}
        new_files = {p.relative_to(PKG).as_posix() for p in PKG.rglob("*") if p.is_file()}
        self.assertEqual(new_files, previous_files)
        permitted = {"binding.json", "acceptance/matrix.json", "SHA256SUMS",
                     "acceptance/verify-acceptance.py"}
        for rel in sorted(new_files):
            self.assertEqual((PKG / rel).stat().st_mode & 0o777,
                             (PREVIOUS / rel).stat().st_mode & 0o777, rel)
        for rel in sorted(new_files - permitted):
            self.assertEqual((PKG / rel).read_bytes(), (PREVIOUS / rel).read_bytes(), rel)
        old_binding = json.loads((PREVIOUS / "binding.json").read_text())
        new_binding = json.loads((PKG / "binding.json").read_text())
        self.assertEqual(new_binding["package_version"], "1.0.21")
        old_binding.pop("package_version")
        new_binding.pop("package_version")
        self.assertEqual(new_binding, old_binding)
        old_matrix = json.loads((PREVIOUS / "acceptance/matrix.json").read_text())
        new_matrix = json.loads((PKG / "acceptance/matrix.json").read_text())
        self.assertEqual(new_matrix.pop("version"), "1.0.21")
        old_matrix.pop("version")
        self.assertEqual(new_matrix, old_matrix)
        checksums = (PKG / "SHA256SUMS").read_text().splitlines()
        self.assertEqual(len(checksums), len(new_files) - 1)
        for line in checksums:
            digest, rel = line.split("  ", 1)
            self.assertFalse(rel.startswith("./"), rel)
            self.assertEqual(hashlib.sha256((PKG / rel).read_bytes()).hexdigest(), digest, rel)

    def test_synthetic_acceptance_still_passes_for_every_profile(self):
        for profile in MATRIX["profiles"]:
            verdict, _, _ = verify_all(profile)
            self.assertEqual(verdict.failures, [], (profile, verdict.failures[:5]))
            self.assertIsNone(verdict.aggregate, profile)

    def test_missing_capture_metadata_is_a_hard_audit_capture_failure(self):
        verdict, _, _ = verify_all(drop_meta=True)
        self.assertTrue(any("audit-capture" in f for f in verdict.failures), verdict.failures[:8])

    def test_empty_audit_capture_is_a_hard_failure(self):
        verdict, _, _ = verify_all(mutate=lambda state: state.update(audit=""))
        self.assertTrue(any("audit capture is empty" in f for f in verdict.failures), verdict.failures[:8])
        self.assertTrue(any("no valid journal records" in f for f in verdict.failures), verdict.failures[:8])

    def test_non_json_audit_line_is_a_hard_failure(self):
        verdict, _, _ = verify_all(mutate=lambda state: state.update(audit=state["audit"] + "\nnot-json\n"))
        self.assertTrue(any("non-journal or incomplete records" in f for f in verdict.failures), verdict.failures[:8])

    def test_missing_journal_fields_are_a_hard_failure(self):
        def strip_field(state):
            rows = [json.loads(line) for line in state["audit"].splitlines()]
            rows[0].pop("__REALTIME_TIMESTAMP")
            state["audit"] = "\n".join(json.dumps(row) for row in rows)
        verdict, _, _ = verify_all(mutate=strip_field)
        self.assertTrue(any("non-journal or incomplete records" in f for f in verdict.failures), verdict.failures[:8])

    def test_foreign_boot_audit_record_is_a_hard_failure(self):
        def foreign(state):
            state["audit"] = state["audit"].replace(
                state["confined"]["boot_id"].replace("-", ""), "f" * 32, 1)
        verdict, _, _ = verify_all(mutate=foreign)
        self.assertTrue(any("records from another boot" in f for f in verdict.failures), verdict.failures[:8])

    def test_stacked_probe_profile_is_counted_as_complete(self):
        def stacked(state):
            label = "unconfined//&wpcaregrid-nginx-probe"
            state["confined"]["label"] = label + " (enforce)"
            state["audit"] = state["audit"].replace('profile=\\"wpcaregrid-nginx-probe\\"', f'profile=\\"{label}\\"')
        verdict, _, _ = verify_all(mutate=stacked)
        self.assertEqual(verdict.failures, [], verdict.failures[:8])

    def test_capture_without_the_exact_probe_profile_is_a_hard_failure(self):
        def wrong_profile(state):
            state["audit"] = state["audit"].replace('profile=\\"wpcaregrid-nginx-probe\\"',
                                                    'profile=\\"wpcaregrid-nginx-probe-other\\"')
        verdict, _, _ = verify_all(mutate=wrong_profile)
        self.assertTrue(any("exact probe profile" in f for f in verdict.failures), verdict.failures[:8])

    def test_sidecar_digest_must_bind_the_audit_bytes(self):
        verdict, _, _ = verify_all(meta_mutate=lambda meta, _state: meta.update(audit_sha256="0" * 64))
        self.assertTrue(any("does not bind" in f for f in verdict.failures), verdict.failures[:8])

    def test_sidecar_window_must_cover_the_confined_probe(self):
        def narrow(meta, state):
            meta["since_epoch"] = state["confined"]["started_ns"] // 1_000_000_000 + 1
        verdict, _, _ = verify_all(meta_mutate=narrow)
        self.assertTrue(any("starts after the confined probe" in f for f in verdict.failures), verdict.failures[:8])

    def test_sidecar_boot_must_match_the_probe_boot(self):
        verdict, _, _ = verify_all(meta_mutate=lambda meta, _state: meta.update(boot_id="f" * 32))
        self.assertTrue(any("boot id differs" in f for f in verdict.failures), verdict.failures[:8])

    def test_sidecar_package_version_must_match_the_matrix(self):
        verdict, _, _ = verify_all(meta_mutate=lambda meta, _state: meta.update(package_version="1.0.20"))
        self.assertTrue(any("package version" in f for f in verdict.failures), verdict.failures[:8])

    def test_sidecar_summary_must_match_recomputed_counts(self):
        def alter(meta, _state):
            meta["summary"]["denied_record_count"] += 1
        verdict, _, _ = verify_all(meta_mutate=alter)
        self.assertTrue(any("summary does not match" in f for f in verdict.failures), verdict.failures[:8])

    def test_sidecar_marked_incomplete_is_a_hard_failure(self):
        verdict, _, _ = verify_all(meta_mutate=lambda meta, _state: meta.update(complete=False))
        self.assertTrue(any("not marked complete" in f for f in verdict.failures), verdict.failures[:8])

    def test_sidecar_rejects_unexpected_fields_and_complete_with_reasons(self):
        for mutate in (
            lambda meta, _state: meta.update(raw_message="sentinel-secret"),
            lambda meta, _state: meta.update(reason_codes=["capture-warning"]),
            lambda meta, _state: meta.update(schema=True),
        ):
            verdict, _, _ = verify_all(meta_mutate=mutate)
            self.assertTrue(any("capture provenance" in f for f in verdict.failures), verdict.failures[:8])
            self.assertNotIn("sentinel-secret", "\n".join(verdict.failures))

    def test_loss_marker_on_kernel_or_audit_transport_is_a_hard_failure(self):
        def add_marker(state):
            boot = str(state["confined"]["boot_id"]).replace("-", "")
            marker = json.dumps({"_BOOT_ID": boot, "__REALTIME_TIMESTAMP": "1000000",
                                 "MESSAGE": "audit: lost 42 records",
                                 "_TRANSPORT": "kernel", "SYSLOG_IDENTIFIER": "kernel"})
            state["audit"] = state["audit"] + "\n" + marker
        verdict, state, _ = verify_all(mutate=add_marker)
        self.assertTrue(any("record-loss marker" in f for f in verdict.failures), verdict.failures[:8])
        summary = verifier.audit_capture_summary(state["audit"], state["confined"]["boot_id"],
                                                 "wpcaregrid-nginx-probe")
        self.assertEqual(summary["loss_marker_count"], 1)

    def test_loss_text_on_an_unrelated_transport_is_not_a_capture_failure(self):
        def add_user_marker(state):
            boot = str(state["confined"]["boot_id"]).replace("-", "")
            marker = json.dumps({"_BOOT_ID": boot, "__REALTIME_TIMESTAMP": "1000000",
                                 "MESSAGE": "audit: lost 42 records",
                                 "_TRANSPORT": "journal", "SYSLOG_IDENTIFIER": "app"})
            state["audit"] = state["audit"] + "\n" + marker
        verdict, _, _ = verify_all(mutate=add_user_marker)
        self.assertFalse(any("record-loss marker" in f for f in verdict.failures), verdict.failures[:8])

    def test_audit_transport_records_are_accepted(self):
        def mark_transport(state):
            rows = []
            for line in state["audit"].splitlines():
                entry = json.loads(line)
                entry["_TRANSPORT"] = "audit"
                entry["SYSLOG_IDENTIFIER"] = "audit"
                rows.append(json.dumps(entry))
            state["audit"] = "\n".join(rows)
        verdict, _, _ = verify_all(mutate=mark_transport)
        self.assertEqual(verdict.failures, [], verdict.failures[:8])

    def test_missing_bindings_add_one_explicit_aggregate_cause(self):
        verdict, _, _ = verify_all(mutate=lambda state: keep_first_denials(state, 7))
        binding_failures = [f for f in verdict.failures if "no AppArmor DENIED record binds" in f]
        scm_failures = [f for f in verdict.failures if "scm-rights" in f]
        self.assertGreater(len(binding_failures), 1, verdict.failures[:8])
        self.assertTrue(scm_failures, verdict.failures[:8])
        self.assertIsNotNone(verdict.aggregate)
        self.assertEqual(verdict.aggregate["cause"], "audit-coverage")
        self.assertEqual(verdict.aggregate["captured"], 7)
        self.assertGreaterEqual(verdict.aggregate["missing"], len(binding_failures))
        coverage = [f for f in verdict.failures if f.startswith("FAIL audit-coverage:")]
        self.assertEqual(len(coverage), 1, verdict.failures)
        self.assertIn("cannot prove retention completeness", coverage[0])

    def test_aggregate_cause_is_printed_by_the_cli(self):
        _, state, meta = verify_all(mutate=lambda state: keep_first_denials(state, 7))
        with tempfile.TemporaryDirectory(prefix="wpcg-1021-aggregate-") as temp:
            root = Path(temp)
            paths = [root / name for name in ("matrix.json", "base.json", "conf.json",
                                              "before.json", "after.json", "audit.jsonl", "audit-meta.json")]
            paths[0].write_text(MATRIX_TEXT)
            for path, data in zip(paths[1:5], (state["baseline"], state["confined"], state["before"], state["after"])):
                path.write_text(json.dumps(data))
            paths[5].write_text(state["audit"])
            meta = capture_meta("wpcaregrid-nginx", state["audit"], state["confined"])
            paths[6].write_text(json.dumps(meta))
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                rc = verifier.main([str(paths[0]), "wpcaregrid-nginx", "post", *map(str, paths[1:])])
        self.assertEqual(rc, 1)
        lines = stdout.getvalue().splitlines()
        self.assertTrue(any(line.startswith("AGGREGATE_CAUSE=audit-coverage missing=") for line in lines), lines[-5:])
        self.assertTrue(any(line.startswith("FAIL audit-coverage:") for line in lines), lines[-5:])

    def test_valid_capture_does_not_emit_an_aggregate_cause(self):
        verdict, _, _ = verify_all()
        self.assertIsNone(verdict.aggregate)
        self.assertFalse(any(f.startswith("FAIL audit-coverage:") for f in verdict.failures))

    def test_ack_digest_binds_exact_capture_sidecar_bytes(self):
        _, state, meta = verify_all()
        row = next(r for r in state["baseline"]["results"] if r["id"] == "public-staging-next")
        row["errno"] = 2
        meta = capture_meta("wpcaregrid-nginx", state["audit"], state["confined"])
        meta_bytes_a = json.dumps(meta, sort_keys=True, separators=(",", ":")).encode()
        meta["captured_ns"] += 1
        meta_bytes_b = json.dumps(meta, sort_keys=True, separators=(",", ":")).encode()
        ack_payloads = []
        expected_digests = []
        with tempfile.TemporaryDirectory(prefix="wpcg-1021-ack-digest-") as temp:
            root = Path(temp)
            paths = [root / name for name in ("matrix.json", "base.json", "conf.json", "before.json",
                                              "after.json", "audit.jsonl", "audit-meta.json")]
            paths[0].write_text(MATRIX_TEXT)
            for path, data in zip(paths[1:5], (state["baseline"], state["confined"], state["before"], state["after"])):
                path.write_text(json.dumps(data))
            paths[5].write_text(state["audit"])
            for payload in (meta_bytes_a, meta_bytes_b):
                paths[6].write_bytes(payload)
                stdout, stderr = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    rc = verifier.main([str(paths[0]), "wpcaregrid-nginx", "post", *map(str, paths[1:])])
                self.assertEqual(rc, 3)
                ack_payloads.append(next(line for line in stderr.getvalue().splitlines()
                                         if line.startswith("ACK_REQUIRED=")))
                hashes = {
                    "baseline": hashlib.sha256(paths[1].read_bytes()).hexdigest(),
                    "confined": hashlib.sha256(paths[2].read_bytes()).hexdigest(),
                    "inventory_before": hashlib.sha256(paths[3].read_bytes()).hexdigest(),
                    "inventory_after": hashlib.sha256(paths[4].read_bytes()).hexdigest(),
                    "audit": hashlib.sha256(paths[5].read_bytes()).hexdigest(),
                    "audit_meta": hashlib.sha256(payload).hexdigest(),
                }
                expected_digests.append(
                    hashlib.sha256(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                )
        self.assertNotEqual(ack_payloads[0], ack_payloads[1])
        for payload, expected in zip(ack_payloads, expected_digests):
            ack = payload.removeprefix("ACK_REQUIRED=--ack-unproven=").split(":")
            self.assertEqual(ack[4], expected)

    def test_capture_metadata_does_not_replace_the_per_check_audit_binding(self):
        def remove_target(state):
            state["audit"] = state["audit"].replace(
                'name=\\"/var/www/wpcaregrid-production/releases/wpcg-fixture/artisan\\"',
                'name=\\"/unexpected/target\\"', 1)
        verdict, _, _ = verify_all(mutate=remove_target)
        self.assertTrue(any("production-code" in f for f in verdict.failures), verdict.failures[:8])
        self.assertTrue(any("unexplained-denial" in f for f in verdict.failures), verdict.failures[:8])
        self.assertIsNotNone(verdict.aggregate)
        self.assertEqual(verdict.aggregate["cause"], "audit-coverage")

    def test_cli_requires_the_capture_sidecar_and_accepts_a_valid_run(self):
        _, state, meta = verify_all("wpcaregrid-nginx")
        with tempfile.TemporaryDirectory(prefix="wpcg-1021-verifier-") as temp:
            root = Path(temp)
            paths = [root / name for name in ("matrix.json", "base.json", "conf.json",
                                              "before.json", "after.json", "audit.jsonl", "audit-meta.json")]
            paths[0].write_text(MATRIX_TEXT)
            for path, data in zip(paths[1:5], (state["baseline"], state["confined"], state["before"], state["after"])):
                path.write_text(json.dumps(data))
            paths[5].write_text(state["audit"])
            paths[6].write_text(json.dumps(meta))
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                short = verifier.main([str(paths[0]), "wpcaregrid-nginx", "post", *map(str, paths[1:6])])
                rc = verifier.main([str(paths[0]), "wpcaregrid-nginx", "post", *map(str, paths[1:7])])
        self.assertEqual(short, 2)
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
