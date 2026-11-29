#!/usr/bin/env python3
"""Regression tests for the versioned 1.0.22 acceptance verifier: strict 1.0.21 behaviour
preserved, plus the opt-in, explicitly labelled owner-relaxed audit outcome."""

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
PKG = ROOT / "deploy/php-fpm-confinement/1.0.22"
PREVIOUS = ROOT / "deploy/php-fpm-confinement/1.0.21"
ACCEPTANCE = PKG / "acceptance"
MATRIX_TEXT = (ACCEPTANCE / "matrix.json").read_text(encoding="utf-8")
MATRIX = json.loads(MATRIX_TEXT)


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


base = load(ROOT / "scripts/tests/php-fpm-confinement-test.py", "wpcg_gate2_base_test_helpers_1022")
base.ACCEPTANCE = ACCEPTANCE
base.MATRIX_TEXT = MATRIX_TEXT
base.PROFILES = {name: "" for name in MATRIX["profiles"]}
verifier = load(ACCEPTANCE / "verify-acceptance.py", "wpcg_verify_1022_test")
strict_verifier = load(PREVIOUS / "acceptance" / "verify-acceptance.py", "wpcg_verify_1021_strict_test")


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


def verify_all(profile="wpcaregrid-nginx", *, mutate=None):
    module, matrix, baseline, confined, before, after, audit, ctx = base.synthetic_run(profile)
    state = {"matrix": MATRIX_TEXT, "baseline": baseline, "confined": confined,
             "before": before, "after": after, "audit": audit, "ctx": ctx}
    if mutate:
        mutate(state)
    meta = capture_meta(profile, state["audit"], state["confined"])
    sha = hashlib.sha256(state["audit"].encode("utf-8")).hexdigest()
    verdict = module.verify(state["matrix"], profile, "post", state["baseline"], state["confined"],
                            state["before"], state["after"], state["audit"], False, meta, sha)
    return verdict, state, meta


def keep_first_denials(state, count=7):
    lines = [line for line in state["audit"].splitlines() if line.strip()]
    state["audit"] = "\n".join(lines[:count])
    state["confined"] = dict(state["confined"])


def run_cli(state, extra=None):
    with tempfile.TemporaryDirectory(prefix="wpcg-1022-cli-") as temp:
        root = Path(temp)
        paths = [root / name for name in ("matrix.json", "base.json", "conf.json",
                                          "before.json", "after.json", "audit.jsonl", "audit-meta.json")]
        paths[0].write_text(MATRIX_TEXT)
        for path, data in zip(paths[1:5], (state["baseline"], state["confined"], state["before"], state["after"])):
            path.write_text(json.dumps(data))
        paths[5].write_text(state["audit"])
        paths[6].write_text(json.dumps(capture_meta("wpcaregrid-nginx", state["audit"], state["confined"])))
        argv = [str(paths[0]), "wpcaregrid-nginx", "post", *map(str, paths[1:])] + list(extra or [])
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            rc = verifier.main(argv)
        return rc, stdout.getvalue(), stderr.getvalue()


class Gate222VerifierTests(unittest.TestCase):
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
        new_binding = json.loads((PKG / "binding.json").read_text())
        self.assertEqual(new_binding["package_version"], "1.0.22")
        old_binding = json.loads((PREVIOUS / "binding.json").read_text())
        old_binding.pop("package_version"); new_binding.pop("package_version")
        self.assertEqual(new_binding, old_binding)
        new_matrix = json.loads((PKG / "acceptance/matrix.json").read_text())
        self.assertEqual(new_matrix.pop("version"), "1.0.22")
        old_matrix = json.loads((PREVIOUS / "acceptance/matrix.json").read_text())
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
            self.assertFalse(verdict.audit_gap_only, profile)

    # ---- relaxed candidate classification -------------------------------------------------
    def test_missing_bindings_only_is_a_relaxed_candidate_not_a_hard_failure(self):
        verdict, _, _ = verify_all(mutate=lambda state: keep_first_denials(state, 7))
        binding_failures = [f for f in verdict.failures if "no AppArmor DENIED record binds" in f]
        self.assertGreater(len(binding_failures), 1, verdict.failures[:8])
        self.assertIsNotNone(verdict.aggregate)
        self.assertEqual(verdict.aggregate["cause"], "audit-coverage")
        self.assertTrue(verdict.audit_gap_only)
        self.assertTrue(verdict.missing_bindings)

    def test_unproven_checks_and_missing_bindings_cannot_become_relaxed_candidate(self):
        def mixed(state):
            keep_first_denials(state, 7)
            for run_name in ("baseline", "confined"):
                row = next(r for r in state[run_name]["results"] if r["id"] == "public-staging-next")
                row["errno"] = 2  # Optional target is unreachable in both runs.
            state["audit"] = "\n".join(
                line for line in state["audit"].splitlines()
                if "staging-next/releases/rel1/public/index.php" not in line)

        verdict, state, _ = verify_all(mutate=mixed)
        self.assertTrue(verdict.missing_bindings)
        self.assertTrue(verdict.unproven)
        self.assertTrue(all(line in verdict.audit_gap_lines for line in verdict.failures), verdict.failures)
        self.assertFalse(verdict.audit_gap_only)
        rc, out, err = run_cli(state)
        self.assertEqual(rc, 1)
        self.assertNotIn("RELAXED_AUDIT_CANDIDATE", out)
        self.assertNotIn("PASS_RELAXED_AUDIT", out)
        self.assertIn("REJECTED:", err)

    def test_cli_returns_4_and_emits_explicit_relaxed_marker(self):
        verdict, state, _ = verify_all(mutate=lambda state: keep_first_denials(state, 7))
        self.assertTrue(verdict.audit_gap_only)
        rc, out, err = run_cli(state)
        self.assertEqual(rc, 4)
        self.assertTrue(any(line.startswith("RELAXED_AUDIT_CANDIDATE missing=") for line in out.splitlines()), out)
        self.assertTrue(any(line.startswith("AGGREGATE_CAUSE=audit-coverage missing=") for line in out.splitlines()), out)
        self.assertTrue(any(line.startswith("RELAXED_AUDIT_ACK_REQUIRED=--relaxed-audit-ack=") for line in err.splitlines()), err)
        self.assertNotIn("EVIDENCE-CONSISTENT for this run only", out)

    def test_valid_ack_confirms_pass_relaxed_audit_and_never_evidence_consistent(self):
        _, state, _ = verify_all(mutate=lambda state: keep_first_denials(state, 7))
        rc, out, err = run_cli(state)
        self.assertEqual(rc, 4)
        required = next(line for line in err.splitlines() if line.startswith("RELAXED_AUDIT_ACK_REQUIRED="))
        payload = required.split("=", 1)[1]
        rc2, out2, _ = run_cli(state, extra=[payload])
        self.assertEqual(rc2, 5)
        self.assertTrue(any(line.startswith("OWNER_RELAXED_AUDIT_ACKNOWLEDGMENT=") for line in out2.splitlines()), out2)
        self.assertTrue(any(line.startswith("PASS_RELAXED_AUDIT ") for line in out2.splitlines()), out2)
        self.assertNotIn("EVIDENCE-CONSISTENT for this run only", out2)

    def test_mismatched_ack_is_a_hard_failure(self):
        _, state, _ = verify_all(mutate=lambda state: keep_first_denials(state, 7))
        rc, _, err = run_cli(state, extra=["--relaxed-audit-ack=deadbeef:bad"])
        self.assertEqual(rc, 1)
        self.assertIn("relaxed_audit_ack_mismatch", err)

    def test_ack_without_gap_is_a_hard_failure(self):
        verdict, state, _ = verify_all()  # clean run, no gap
        self.assertFalse(verdict.audit_gap_only)
        rc, _, err = run_cli(state, extra=["--relaxed-audit-ack=deadbeef:bad"])
        self.assertEqual(rc, 1)
        self.assertIn("relaxed_audit_ack_without_gap", err)

    def test_ack_payload_binds_exact_evidence(self):
        _, state_a, _ = verify_all(mutate=lambda state: keep_first_denials(state, 7))
        _, state_b, _ = verify_all(mutate=lambda state: keep_first_denials(state, 6))
        rc_a, _, err_a = run_cli(state_a)
        rc_b, _, err_b = run_cli(state_b)
        self.assertEqual((rc_a, rc_b), (4, 4))
        payload_a = next(l for l in err_a.splitlines() if l.startswith("RELAXED_AUDIT_ACK_REQUIRED=")).split("=", 1)[1]
        payload_b = next(l for l in err_b.splitlines() if l.startswith("RELAXED_AUDIT_ACK_REQUIRED=")).split("=", 1)[1]
        self.assertNotEqual(payload_a, payload_b)
        # ack for A must not satisfy B
        rc, _, err = run_cli(state_b, extra=[payload_a])
        self.assertEqual(rc, 1)
        self.assertIn("relaxed_audit_ack_mismatch", err)

    # ---- hard failures can never become a relaxed candidate ---------------------------------
    def test_loss_marker_prevents_relaxed_candidate(self):
        def mutate(state):
            keep_first_denials(state, 7)
            boot = str(state["confined"]["boot_id"]).replace("-", "")
            marker = json.dumps({"_BOOT_ID": boot, "__REALTIME_TIMESTAMP": "1000000",
                                 "MESSAGE": "audit: lost 42 records",
                                 "_TRANSPORT": "kernel", "SYSLOG_IDENTIFIER": "kernel"})
            state["audit"] = state["audit"] + "\n" + marker
        verdict, _, _ = verify_all(mutate=mutate)
        self.assertFalse(verdict.audit_gap_only)
        self.assertTrue(any("record-loss marker" in f for f in verdict.failures), verdict.failures[:8])

    def test_empty_capture_prevents_relaxed_candidate(self):
        verdict, _, _ = verify_all(mutate=lambda state: state.update(audit=""))
        self.assertFalse(verdict.audit_gap_only)
        self.assertTrue(any("audit capture is empty" in f for f in verdict.failures), verdict.failures[:8])

    def test_wrong_profile_prevents_relaxed_candidate(self):
        def wrong_profile(state):
            state["audit"] = state["audit"].replace('profile=\\"wpcaregrid-nginx-probe\\"',
                                                    'profile=\\"wpcaregrid-nginx-probe-other\\"')
        verdict, _, _ = verify_all(mutate=wrong_profile)
        self.assertFalse(verdict.audit_gap_only)
        self.assertTrue(any("exact probe profile" in f for f in verdict.failures), verdict.failures[:8])

    def test_baseline_failure_prevents_relaxed_candidate(self):
        def break_baseline(state):
            row = next(r for r in state["baseline"]["results"] if r["id"] == "production-code")
            row["errno"] = 13
        verdict, _, _ = verify_all(mutate=break_baseline)
        self.assertFalse(verdict.audit_gap_only)
        self.assertTrue(any("baseline could not reach" in f for f in verdict.failures), verdict.failures[:8])

    def test_confined_errno_zero_prevents_relaxed_candidate(self):
        def allow(state):
            for r in state["confined"]["results"]:
                if r["errno"] in (13, 1):
                    r["errno"] = 0
        verdict, _, _ = verify_all(mutate=allow)
        self.assertFalse(verdict.audit_gap_only)
        self.assertTrue(any("confined access not refused" in f for f in verdict.failures), verdict.failures[:8])

    def test_mixed_hard_failure_and_gap_is_not_a_candidate(self):
        # A foreign-boot record is a hard capture failure; with missing bindings it must still
        # be a hard REJECTED, never a relaxed candidate.
        def foreign(state):
            keep_first_denials(state, 7)
            state["audit"] = state["audit"].replace(
                str(state["confined"]["boot_id"]).replace("-", ""), "f" * 32, 1)
        verdict, _, _ = verify_all(mutate=foreign)
        self.assertFalse(verdict.audit_gap_only)
        self.assertTrue(any("records from another boot" in f for f in verdict.failures), verdict.failures[:8])

    # ---- strict 1.0.21 unchanged ------------------------------------------------------------
    def test_strict_1_0_21_verifier_has_no_relaxed_outcome(self):
        self.assertFalse(hasattr(strict_verifier, "relaxed_audit_ack_payload"))
        source = (PREVIOUS / "acceptance" / "verify-acceptance.py").read_text()
        self.assertNotIn("RELAXED_AUDIT_CANDIDATE", source)
        self.assertNotIn("PASS_RELAXED_AUDIT", source)
        self.assertNotIn("audit_gap_only", source)
        # The 1.0.21 verifier still returns rc=1 for the exact missing-bindings scenario.
        base_s = load(ROOT / "scripts/tests/php-fpm-confinement-test.py", "wpcg_gate2_base_1021_cross")
        base_s.ACCEPTANCE = PREVIOUS / "acceptance"
        base_s.MATRIX_TEXT = (PREVIOUS / "acceptance" / "matrix.json").read_text(encoding="utf-8")
        base_s.PROFILES = {name: "" for name in json.loads(base_s.MATRIX_TEXT)["profiles"]}
        strict = load(PREVIOUS / "acceptance" / "verify-acceptance.py", "wpcg_verify_1021_cross_check")
        smod, matrix, baseline, confined, before, after, audit, ctx = base_s.synthetic_run("wpcaregrid-nginx")
        state = {"baseline": baseline, "confined": confined, "before": before, "after": after, "audit": audit}
        lines = [l for l in state["audit"].splitlines() if l.strip()]
        state["audit"] = "\n".join(lines[:7])
        meta = capture_meta("wpcaregrid-nginx", state["audit"], state["confined"])
        meta["package_version"] = "1.0.21"
        sha = hashlib.sha256(state["audit"].encode("utf-8")).hexdigest()
        with tempfile.TemporaryDirectory(prefix="wpcg-1021-strict-") as temp:
            root = Path(temp)
            paths = [root / n for n in ("matrix.json", "base.json", "conf.json", "before.json", "after.json", "audit.jsonl", "audit-meta.json")]
            paths[0].write_text(base_s.MATRIX_TEXT)
            for p, d in zip(paths[1:5], (baseline, confined, before, after)):
                p.write_text(json.dumps(d))
            paths[5].write_text(state["audit"])
            paths[6].write_text(json.dumps(meta))
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                rc = strict.main([str(paths[0]), "wpcaregrid-nginx", "post", *map(str, paths[1:])])
            self.assertEqual(rc, 1)
            self.assertNotIn("RELAXED_AUDIT_CANDIDATE", stdout.getvalue())
            self.assertNotIn("PASS_RELAXED_AUDIT", stdout.getvalue())
            self.assertNotIn("RELAXED_AUDIT_ACK_REQUIRED", stderr.getvalue())

    def test_verifier_has_no_broad_peer_or_ack_relaxation(self):
        source = (ACCEPTANCE / "verify-acceptance.py").read_text()
        # No matcher widening, no new unconfined-peer acceptance, no wildcard peer relaxation.
        self.assertEqual(verifier.EPS_NS, 5_000_000)
        self.assertEqual(verifier.ACCEPTED_UNCONFINED_SAME_UID_COMM, frozenset())
        self.assertNotIn('peer="@{', source)
        self.assertIn('_profile_label_set', source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
