#!/usr/bin/env python3
"""Regression tests for the versioned 1.0.23 acceptance verifier.

The 1.0.22 strict/relaxed behaviour is preserved byte-for-byte except for the new,
host-pinned owner Nginx waiver classification: the Nginx profile may be annotated only
when every failure is an audit-gap line and every UNPROVEN check is one of that
profile's own declared optional checks. The runner (not this verifier) supplies the
host fingerprint; here we prove the evidence-side classification and the exact
evidence-bound acknowledgment.
"""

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
PKG = ROOT / "deploy/php-fpm-confinement/1.0.23"
PREVIOUS = ROOT / "deploy/php-fpm-confinement/1.0.22"
ACCEPTANCE = PKG / "acceptance"
MATRIX_TEXT = (ACCEPTANCE / "matrix.json").read_text(encoding="utf-8")
MATRIX = json.loads(MATRIX_TEXT)

# 1.0.22 is immutable: these are its published package pins.
PREVIOUS_TREE = "2b5b0f8cc24fe614b4c1e6546a00c2af4b8b68e3"
PREVIOUS_SUMS = "939dce818eb11f0cbb50dcefe44cdc05236e396e28da68766660616b78acab76"
PREVIOUS_VERIFIER = "47e5c21a0ab733513b8ae25293d17f07b664b42e13f4b4a915333d5a07ba62e9"

# Optional Nginx checks that are genuinely absent / DAC-masked on the production-only host.
OPTIONAL_UNREACHABLE = ("public-staging-next", "staging-code", "production-tls-private-key")


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


base = load(ROOT / "scripts/tests/php-fpm-confinement-test.py", "wpcg_gate2_base_test_helpers_1023")
base.ACCEPTANCE = ACCEPTANCE
base.MATRIX_TEXT = MATRIX_TEXT
base.PROFILES = {name: "" for name in MATRIX["profiles"]}
verifier = load(ACCEPTANCE / "verify-acceptance.py", "wpcg_verify_1023_test")
runner = load(ROOT / "deploy/php-fpm-confinement/orchestrators/1.0.23-post-io-v1/acceptance-post.py",
              "wpcg_runner_1023_pins")


def git_tree_oid(root: Path) -> str:
    return runner.git_tree_oid(root)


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


def drop_audit_targets(state, profile, ids):
    expected, _ = verifier.expected_checks(MATRIX, profile, {"production": [100]}, "post")
    paths = {expected[ident][1].get("audit_path", expected[ident][1].get("path")) for ident in ids}
    state["audit"] = "\n".join(line for line in state["audit"].splitlines()
                               if not any(path in line for path in paths))


def make_optional_unproven(state, profile="wpcaregrid-nginx", ids=OPTIONAL_UNREACHABLE):
    """Model absent/root-only optional Nginx targets: unreachable in both runs, no audit event."""
    for ident in ids:
        for run_name in ("baseline", "confined"):
            row = next(r for r in state[run_name]["results"] if r["id"] == ident)
            row["errno"] = 2
    drop_audit_targets(state, profile, ids)


def run_cli(state, extra=None, profile="wpcaregrid-nginx", meta=None):
    with tempfile.TemporaryDirectory(prefix="wpcg-1023-cli-") as temp:
        root = Path(temp)
        paths = [root / name for name in ("matrix.json", "base.json", "conf.json",
                                          "before.json", "after.json", "audit.jsonl", "audit-meta.json")]
        paths[0].write_text(MATRIX_TEXT)
        for path, data in zip(paths[1:5], (state["baseline"], state["confined"], state["before"], state["after"])):
            path.write_text(json.dumps(data))
        paths[5].write_text(state["audit"])
        paths[6].write_text(json.dumps(meta or capture_meta(profile, state["audit"], state["confined"])))
        argv = [str(paths[0]), profile, "post", *map(str, paths[1:])] + list(extra or [])
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            rc = verifier.main(argv)
        return rc, stdout.getvalue(), stderr.getvalue()


def required_payload(stderr: str, prefix: str) -> str:
    line = next(line for line in stderr.splitlines() if line.startswith(prefix))
    return line.split("=", 1)[1]


class Gate223VerifierTests(unittest.TestCase):
    # ---- package invariants ---------------------------------------------------------------
    def test_side_by_side_copy_limits_the_policy_delta(self):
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
        self.assertEqual(new_binding["package_version"], "1.0.23")
        old_binding = json.loads((PREVIOUS / "binding.json").read_text())
        old_binding.pop("package_version"); new_binding.pop("package_version")
        self.assertEqual(new_binding, old_binding)
        new_matrix = json.loads((PKG / "acceptance/matrix.json").read_text())
        self.assertEqual(new_matrix.pop("version"), "1.0.23")
        old_matrix = json.loads((PREVIOUS / "acceptance/matrix.json").read_text())
        old_matrix.pop("version")
        self.assertEqual(new_matrix, old_matrix)
        checksums = (PKG / "SHA256SUMS").read_text().splitlines()
        self.assertEqual(len(checksums), len(new_files) - 1)
        for line in checksums:
            digest, rel = line.split("  ", 1)
            self.assertFalse(rel.startswith("./"), rel)
            self.assertEqual(hashlib.sha256((PKG / rel).read_bytes()).hexdigest(), digest, rel)

    def test_package_1_0_22_and_its_verifier_are_immutable(self):
        self.assertEqual(git_tree_oid(PREVIOUS), PREVIOUS_TREE)
        self.assertEqual(hashlib.sha256((PREVIOUS / "SHA256SUMS").read_bytes()).hexdigest(), PREVIOUS_SUMS)
        self.assertEqual(hashlib.sha256((PREVIOUS / "acceptance/verify-acceptance.py").read_bytes()).hexdigest(),
                         PREVIOUS_VERIFIER)
        source = (PREVIOUS / "acceptance/verify-acceptance.py").read_text()
        for marker in ("OWNER_NGINX_WAIVER", "OWNER_WAIVED_NGINX_AUDIT", "owner_waiver_candidate",
                       "owner_nginx_waiver_ack_payload"):
            self.assertNotIn(marker, source)

    # ---- strict behaviour preserved -------------------------------------------------------
    def test_synthetic_acceptance_still_passes_for_every_profile(self):
        for profile in MATRIX["profiles"]:
            verdict, _, _ = verify_all(profile)
            self.assertEqual(verdict.failures, [], (profile, verdict.failures[:5]))
            self.assertIsNone(verdict.aggregate, profile)
            self.assertFalse(verdict.audit_gap_only, profile)
            self.assertFalse(verdict.owner_waiver_candidate, profile)
            rc, out, err = run_cli(_state_for(profile), profile=profile)
            self.assertEqual(rc, 0, (profile, out, err))
            self.assertNotIn("OWNER_NGINX_WAIVER", out)
            self.assertNotIn("OWNER_WAIVED_NGINX_AUDIT", out)

    def test_1_0_22_relaxed_ack_path_is_unchanged(self):
        state = _state_for("wpcaregrid-nginx")
        keep_first_denials(state, 7)
        rc, out, err = run_cli(state)
        self.assertEqual(rc, 4, (out, err))
        self.assertTrue(any(line.startswith("RELAXED_AUDIT_CANDIDATE missing=") for line in out.splitlines()), out)
        # Zero UNPROVEN checks means the owner Nginx waiver never applies.
        self.assertFalse(any(line.startswith("OWNER_NGINX_WAIVER_CANDIDATE") for line in out.splitlines()), out)
        payload = required_payload(err, "RELAXED_AUDIT_ACK_REQUIRED=")
        rc2, out2, _ = run_cli(state, extra=[payload])
        self.assertEqual(rc2, 5)
        self.assertNotIn("OWNER_WAIVED_NGINX_AUDIT", out2)

    # ---- owner Nginx waiver classification -----------------------------------------------
    def test_optional_unproven_only_is_an_owner_waiver_candidate(self):
        state = _state_for("wpcaregrid-nginx")
        make_optional_unproven(state)
        verdict, _, _ = verify_all("wpcaregrid-nginx", mutate=make_optional_unproven)
        self.assertTrue(verdict.owner_waiver_candidate)
        self.assertEqual(len(verdict.unproven), len(OPTIONAL_UNREACHABLE))
        self.assertEqual(verdict.failures, [])
        rc, out, err = run_cli(state)
        self.assertEqual(rc, 3, (out, err))
        self.assertTrue(any(line.startswith("OWNER_NGINX_WAIVER_CANDIDATE unproven=3 missing=0 ")
                            for line in out.splitlines()), out)
        self.assertIn("OWNER_NGINX_WAIVER_REQUIRED=--owner-nginx-waiver=", err)
        self.assertNotIn("OWNER_WAIVED_NGINX_AUDIT", out)

    def test_audit_gap_plus_optional_unproven_is_an_owner_waiver_candidate(self):
        def mutate(state):
            keep_first_denials(state, 7)
            make_optional_unproven(state)

        verdict, state, _ = verify_all(mutate=mutate)
        self.assertTrue(verdict.owner_waiver_candidate)
        self.assertTrue(verdict.unproven)
        self.assertTrue(verdict.missing_bindings)
        self.assertTrue(all(line in verdict.audit_gap_lines for line in verdict.failures))
        rc, out, err = run_cli(state)
        self.assertEqual(rc, 1, (out, err))
        self.assertTrue(any(line.startswith("OWNER_NGINX_WAIVER_CANDIDATE unproven=") for line in out.splitlines()), out)
        self.assertIn("AGGREGATE_CAUSE=audit-coverage", out)
        self.assertIn("OWNER_NGINX_WAIVER_REQUIRED=--owner-nginx-waiver=", err)

    def test_exact_owner_waiver_ack_is_rc6_and_never_evidence_consistent(self):
        def mutate(state):
            keep_first_denials(state, 7)
            make_optional_unproven(state)

        _, state, _ = verify_all(mutate=mutate)
        rc, out, err = run_cli(state)
        self.assertEqual(rc, 1)
        payload = required_payload(err, "OWNER_NGINX_WAIVER_REQUIRED=")
        rc2, out2, err2 = run_cli(state, extra=[payload])
        self.assertEqual(rc2, 6, (out2, err2))
        self.assertTrue(any(line.startswith("OWNER_NGINX_WAIVER_ACKNOWLEDGMENT=") for line in out2.splitlines()), out2)
        self.assertTrue(any(line.startswith("OWNER_WAIVED_NGINX_AUDIT ") for line in out2.splitlines()), out2)
        self.assertFalse(any(line.startswith("EVIDENCE-CONSISTENT for this run only") for line in out2.splitlines()), out2)
        self.assertNotIn("PASS_RELAXED_AUDIT", out2)

    def test_owner_waiver_ack_is_bound_to_the_exact_evidence(self):
        def mutate_a(state):
            make_optional_unproven(state, ids=OPTIONAL_UNREACHABLE[:2])

        def mutate_b(state):
            make_optional_unproven(state, ids=OPTIONAL_UNREACHABLE[:3])

        _, state_a, _ = verify_all(mutate=mutate_a)
        _, state_b, _ = verify_all(mutate=mutate_b)
        rc_a, _, err_a = run_cli(state_a)
        rc_b, _, err_b = run_cli(state_b)
        self.assertEqual((rc_a, rc_b), (3, 3))
        payload_a = required_payload(err_a, "OWNER_NGINX_WAIVER_REQUIRED=")
        payload_b = required_payload(err_b, "OWNER_NGINX_WAIVER_REQUIRED=")
        self.assertNotEqual(payload_a, payload_b)
        rc, out, err = run_cli(state_b, extra=[payload_a])
        self.assertEqual(rc, 1)
        self.assertIn("owner_nginx_waiver_mismatch", err)
        self.assertNotIn("OWNER_WAIVED_NGINX_AUDIT", out)

    def test_owner_waiver_ack_without_a_candidate_is_a_hard_failure(self):
        state = _state_for("wpcaregrid-nginx")
        self.assertFalse(verify_all("wpcaregrid-nginx")[0].owner_waiver_candidate)
        rc, out, err = run_cli(state, extra=["--owner-nginx-waiver=deadbeef:bad"])
        self.assertEqual(rc, 1)
        self.assertIn("owner_nginx_waiver_without_candidate", err)

    def test_owner_waiver_never_applies_to_another_profile(self):
        state = _state_for("wpcaregrid-php-fpm-production")
        rc, out, err = run_cli(state, profile="wpcaregrid-php-fpm-production",
                               extra=["--owner-nginx-waiver=deadbeef:bad"])
        self.assertEqual(rc, 1)
        self.assertIn("owner_nginx_waiver_without_candidate", err)
        verdict, _, _ = verify_all("wpcaregrid-php-fpm-production")
        self.assertFalse(verdict.owner_waiver_candidate)

    # ---- a non-optional UNPROVEN id keeps the waiver closed --------------------------------
    def test_non_optional_unproven_id_is_never_a_candidate(self):
        expected, _ = verifier.expected_checks(MATRIX, "wpcaregrid-nginx", {"production": [100]}, "post")

        def candidate(unproven, failures=(), gap_lines=()):
            verdict = verifier.Verdict()
            verdict.unproven = list(unproven)
            verdict.failures = list(failures)
            verdict.audit_gap_lines = set(gap_lines)
            return verifier.owner_nginx_waiver_candidate("wpcaregrid-nginx", verdict, expected)

        self.assertTrue(candidate(["wpcaregrid-nginx:public-staging-next"]))
        self.assertTrue(candidate(["wpcaregrid-nginx:production-tls-private-key"]))
        # A fabricated/non-declared optional id, an undeclared id, and a bare peer id are refused.
        self.assertFalse(candidate(["wpcaregrid-nginx:not-a-declared-check"]))
        self.assertFalse(candidate(["peer:production:100:mem"]))
        # Mixed optional and non-optional UNPROVEN ids are refused as a whole.
        self.assertFalse(candidate(["wpcaregrid-nginx:public-staging-next", "peer:production:100:mem"]))

    def test_owner_waiver_never_covers_a_hard_failure(self):
        def hard_failure_excluded(self):
            expected, _ = verifier.expected_checks(MATRIX, "wpcaregrid-nginx", {"production": [100]}, "post")
            verdict = verifier.Verdict()
            verdict.unproven = ["wpcaregrid-nginx:public-staging-next"]
            verdict.failures = ["FAIL production-code: baseline could not reach the target (errno 2)"]
            self.assertFalse(verifier.owner_nginx_waiver_candidate("wpcaregrid-nginx", verdict, expected))
        hard_failure_excluded(self)

    def test_record_loss_marker_prevents_the_owner_waiver(self):
        def mutate(state):
            make_optional_unproven(state)
            keep_first_denials(state, 7)
            boot = str(state["confined"]["boot_id"]).replace("-", "")
            marker = json.dumps({"_BOOT_ID": boot, "__REALTIME_TIMESTAMP": "1000000",
                                 "MESSAGE": "audit: lost 42 records",
                                 "_TRANSPORT": "kernel", "SYSLOG_IDENTIFIER": "kernel"})
            state["audit"] = state["audit"] + "\n" + marker

        verdict, state, _ = verify_all(mutate=mutate)
        self.assertFalse(verdict.owner_waiver_candidate)
        rc, out, err = run_cli(state)
        self.assertEqual(rc, 1)
        self.assertNotIn("OWNER_NGINX_WAIVER_CANDIDATE", out)
        self.assertNotIn("OWNER_NGINX_WAIVER_REQUIRED", err)

    def test_confined_errno_zero_prevents_the_owner_waiver(self):
        def mutate(state):
            make_optional_unproven(state)
            row = next(r for r in state["confined"]["results"] if r["id"] == "production-code")
            row["errno"] = 0

        verdict, state, _ = verify_all(mutate=mutate)
        self.assertFalse(verdict.owner_waiver_candidate)
        rc, out, _ = run_cli(state)
        self.assertEqual(rc, 1)
        self.assertNotIn("OWNER_NGINX_WAIVER_CANDIDATE", out)

    def test_empty_capture_prevents_the_owner_waiver(self):
        def mutate(state):
            make_optional_unproven(state)
            state["audit"] = ""

        verdict, state, _ = verify_all(mutate=mutate)
        self.assertFalse(verdict.owner_waiver_candidate)
        rc, out, _ = run_cli(state)
        self.assertEqual(rc, 1)
        self.assertNotIn("OWNER_NGINX_WAIVER_CANDIDATE", out)

    def test_verifier_has_no_broad_relaxation(self):
        source = (ACCEPTANCE / "verify-acceptance.py").read_text()
        self.assertEqual(verifier.EPS_NS, 5_000_000)
        self.assertEqual(verifier.ACCEPTED_UNCONFINED_SAME_UID_COMM, frozenset())
        self.assertNotIn('peer="@{', source)
        self.assertIn('_profile_label_set', source)
        self.assertIn('NGINX_WAIVER_PROFILE = "wpcaregrid-nginx"', source)


def _state_for(profile):
    """A fresh synthetic evidence state for CLI runs."""
    module, matrix, baseline, confined, before, after, audit, _ctx = base.synthetic_run(profile)
    return {"baseline": baseline, "confined": confined, "before": before,
            "after": after, "audit": audit}


if __name__ == "__main__":
    unittest.main(verbosity=2)
