#!/usr/bin/env python3
"""Regression tests for the versioned 1.0.24 acceptance verifier.

1.0.24 is a source-only successor to 1.0.23. It keeps every 1.0.23 matcher, window,
single-use, calibration, SCM, capture-provenance and Nginx-waiver rule, and adds exactly
two narrow classifications:

* a matrix check may bind an AppArmor DENIED record whose ``name`` is the check's own
  lexical path only when that path is a declared matrix symlink source and the declared
  resolution equals the check's exact pinned audit target;
* a missing ``calibration:child-process_vm_readv`` record is lower-assurance
  audit-coverage (never a hard calibration failure) only when its unconfined baseline
  read a mapped byte (errno 0) and its confined call was denied.

Both make the run a ``LOWER_ASSURANCE_AUDIT_COVERAGE`` HOLD with Yama/ptrace attribution
explicitly UNPROVEN. They never produce a strict PASS, ``EVIDENCE-CONSISTENT``, a relaxed
PASS or an Nginx waiver. The exact owner acknowledgment binds the matrix, boot, phase,
profile, evidence digest and sorted identifiers.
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
PKG = ROOT / "deploy/php-fpm-confinement/1.0.24"
PREVIOUS = ROOT / "deploy/php-fpm-confinement/1.0.23"
ACCEPTANCE = PKG / "acceptance"
MATRIX_TEXT = (ACCEPTANCE / "matrix.json").read_text(encoding="utf-8")
MATRIX = json.loads(MATRIX_TEXT)

# 1.0.23 is immutable: these are its published package pins.
PREVIOUS_TREE = "584aa19216c7506e0bf847449b4a5191c1b6bb6c"
PREVIOUS_SUMS = "f0ff7589afc684838e8f6d6358937dfa45d60985d13ccf1e5ecb5a856fb48b5d"
PREVIOUS_VERIFIER = "77737da4b6ca4bd4052808613e5bf3adcd3740348415e442e82b836891ba917e"

LEXICAL_ID = "public-staging-next"
LEXICAL_PATH = "/var/www/wpcaregrid-staging-new/public/index.php"
LEXICAL_TARGET = "/var/lib/wpcaregrid-deploy/staging-next/releases/rel1/public/index.php"
CALIBRATION_ID = "calibration:child-process_vm_readv"


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


base = load(ROOT / "scripts/tests/php-fpm-confinement-test.py", "wpcg_gate2_base_test_helpers_1024")
base.ACCEPTANCE = ACCEPTANCE
base.MATRIX_TEXT = MATRIX_TEXT
base.PROFILES = {name: "" for name in MATRIX["profiles"]}
verifier = load(ACCEPTANCE / "verify-acceptance.py", "wpcg_verify_1024_test")


def git_tree_oid(root: Path) -> str:
    # Reuse the 1.0.23 runner's Git tree implementation; the 1.0.24 package has no runner.
    runner = load(ROOT / "deploy/php-fpm-confinement/orchestrators/1.0.23-post-io-v1/acceptance-post.py",
                  "wpcg_runner_tree_1024")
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


def verify_with_meta(profile="wpcaregrid-nginx", *, mutate=None, meta_mutate=None):
    module, matrix, baseline, confined, before, after, audit, ctx = base.synthetic_run(profile)
    state = {"matrix": MATRIX_TEXT, "baseline": baseline, "confined": confined,
             "before": before, "after": after, "audit": audit, "ctx": ctx}
    if mutate:
        mutate(state)
    meta = capture_meta(profile, state["audit"], state["confined"])
    if meta_mutate:
        meta_mutate(meta)
    sha = hashlib.sha256(state["audit"].encode("utf-8")).hexdigest()
    verdict = module.verify(state["matrix"], profile, "post", state["baseline"], state["confined"],
                            state["before"], state["after"], state["audit"], False, meta, sha)
    return verdict, state, meta


def run_cli(state, extra=None, profile="wpcaregrid-nginx", meta=None):
    with tempfile.TemporaryDirectory(prefix="wpcg-1024-cli-") as temp:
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


def _state_for(profile):
    module, matrix, baseline, confined, before, after, audit, _ctx = base.synthetic_run(profile)
    return {"baseline": baseline, "confined": confined, "before": before,
            "after": after, "audit": audit}


def retarget_lexical(state, ident=LEXICAL_ID, lexical=LEXICAL_PATH, target=LEXICAL_TARGET):
    """Make the check's own audit event use the kernel-observed lexical symlink name."""
    lines = state["audit"].splitlines()
    changed = 0
    out = []
    old = f'name=\\"{target}\\"'
    new = f'name=\\"{lexical}\\"'
    for line in lines:
        if old in line and changed == 0:
            out.append(line.replace(old, new))
            changed += 1
        else:
            out.append(line)
    if changed != 1:
        raise AssertionError(f"expected exactly one audit record for {target}, changed {changed}")
    state["audit"] = "\n".join(out)


def drop_calibration_event(state, profile="wpcaregrid-nginx"):
    """Remove the child process_vm_readv ptrace record, leaving child-maps and child-ptrace-seize.

    The synthetic model represents child-maps with a ptrace fallback record; the real host has an
    exact open(/proc/<child>/maps) record. The second ptrace record is therefore the
    child-process_vm_readv calibration in this model.
    """
    probe = f"{profile}-probe"
    lines = state["audit"].splitlines()
    out, seen, dropped = [], 0, 0
    for line in lines:
        if 'operation=\\"ptrace\\"' in line and f'peer=\\"{probe}\\"' in line:
            seen += 1
            if seen == 2:
                dropped += 1
                continue
        out.append(line)
    if dropped != 1:
        raise AssertionError(f"expected one calibration ptrace record, dropped {dropped}")
    state["audit"] = "\n".join(out)


def observed_shape(state):
    retarget_lexical(state)
    drop_calibration_event(state)


def prior_evidence_shape(state):
    digest = MATRIX["prior_evidence"][0]["matrix_sha256"]
    for name in ("baseline", "confined", "before", "after"):
        state[name]["matrix_sha256"] = digest


def prior_evidence_meta(meta):
    meta["package_version"] = MATRIX["prior_evidence"][0]["package_version"]


class Gate224VerifierTests(unittest.TestCase):
    # ---- package invariants ---------------------------------------------------------------
    def test_side_by_side_copy_limits_the_policy_delta(self):
        def files(root):
            return {p.relative_to(root).as_posix() for p in root.rglob("*")
                    if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"}

        previous_files = files(PREVIOUS)
        new_files = files(PKG)
        self.assertEqual(new_files, previous_files)
        permitted = {"binding.json", "acceptance/matrix.json", "SHA256SUMS",
                     "acceptance/verify-acceptance.py"}
        for rel in sorted(new_files):
            self.assertEqual((PKG / rel).stat().st_mode & 0o777,
                             (PREVIOUS / rel).stat().st_mode & 0o777, rel)
        for rel in sorted(new_files - permitted):
            self.assertEqual((PKG / rel).read_bytes(), (PREVIOUS / rel).read_bytes(), rel)
        new_binding = json.loads((PKG / "binding.json").read_text())
        self.assertEqual(new_binding["package_version"], "1.0.24")
        old_binding = json.loads((PREVIOUS / "binding.json").read_text())
        old_binding.pop("package_version"); new_binding.pop("package_version")
        self.assertEqual(new_binding, old_binding)
        new_matrix = json.loads((PKG / "acceptance/matrix.json").read_text())
        self.assertEqual(new_matrix.pop("version"), "1.0.24")
        self.assertEqual(new_matrix.pop("prior_evidence"),
                         [{"package_version": "1.0.23",
                           "matrix_sha256": "20fd8e1bacbd665442ef28b563dc3b8fe7090b22e33002ffd72c0a1952cd9181"}])
        old_matrix = json.loads((PREVIOUS / "acceptance/matrix.json").read_text())
        old_matrix.pop("version")
        self.assertEqual(new_matrix, old_matrix)
        checksums = (PKG / "SHA256SUMS").read_text().splitlines()
        self.assertEqual(len(checksums), len(new_files) - 1)
        for line in checksums:
            digest, rel = line.split("  ", 1)
            self.assertFalse(rel.startswith("./"), rel)
            self.assertEqual(hashlib.sha256((PKG / rel).read_bytes()).hexdigest(), digest, rel)

    def test_package_1_0_23_and_its_verifier_are_immutable(self):
        self.assertEqual(git_tree_oid(PREVIOUS), PREVIOUS_TREE)
        self.assertEqual(hashlib.sha256((PREVIOUS / "SHA256SUMS").read_bytes()).hexdigest(), PREVIOUS_SUMS)
        self.assertEqual(hashlib.sha256((PREVIOUS / "acceptance/verify-acceptance.py").read_bytes()).hexdigest(),
                         PREVIOUS_VERIFIER)
        source = (PREVIOUS / "acceptance/verify-acceptance.py").read_text()
        for marker in ("declared_symlink_alias", "LOWER_ASSURANCE_AUDIT_COVERAGE",
                       "ptrace-attribution-unproven", "used_lexical_alias"):
            self.assertNotIn(marker, source)

    # ---- strict behaviour preserved -------------------------------------------------------
    def test_synthetic_acceptance_still_passes_for_every_profile(self):
        for profile in MATRIX["profiles"]:
            verdict, _, _ = verify_all(profile)
            self.assertEqual(verdict.failures, [], (profile, verdict.failures[:5]))
            self.assertIsNone(verdict.aggregate, profile)
            self.assertFalse(verdict.audit_gap_only, profile)
            self.assertFalse(verdict.owner_waiver_candidate, profile)
            self.assertFalse(verdict.lower_assurance_candidate, profile)
            rc, out, err = run_cli(_state_for(profile), profile=profile)
            self.assertEqual(rc, 0, (profile, out, err))
            self.assertIn("EVIDENCE-CONSISTENT", out)
            self.assertNotIn("LOWER_ASSURANCE", out)

    def test_1_0_23_relaxed_audit_path_is_unchanged(self):
        def mutate(state):
            # Remove two ordinary check records while keeping the calibration record explained:
            # this is the 1.0.23 audit-gap-only shape, not the 1.0.24 lower-assurance shape.
            for target in ("/var/www/wpcaregrid-production/current/artisan",
                           "/var/log/wpcaregrid-production/php-fpm.log"):
                state["audit"] = "\n".join(line for line in state["audit"].splitlines()
                                           if f'name=\\"{target}\\"' not in line)

        verdict, state, _ = verify_all(mutate=mutate)
        self.assertTrue(verdict.audit_gap_only)
        self.assertFalse(verdict.lower_assurance_candidate)
        rc, out, err = run_cli(state)
        self.assertEqual(rc, 4, (out, err))
        self.assertIn("RELAXED_AUDIT_CANDIDATE", out)
        self.assertNotIn("LOWER_ASSURANCE", out)
        self.assertNotIn("OWNER_NGINX_WAIVER_CANDIDATE", out)

    # ---- observed shape: lexical symlink binding -----------------------------------------
    def test_declared_lexical_symlink_name_binds_the_exact_check(self):
        def mutate(state):
            retarget_lexical(state)

        verdict, state, _ = verify_all(mutate=mutate)
        self.assertTrue(verdict.lexical_bindings)
        self.assertIn(LEXICAL_ID, verdict.lexical_bindings)
        self.assertNotIn(LEXICAL_ID, verdict.missing_bindings)
        self.assertFalse(any("unexplained-denial" in f for f in verdict.failures), verdict.failures)
        # A lexical binding is lower assurance by itself: never a strict PASS/EVIDENCE-CONSISTENT.
        self.assertTrue(verdict.lower_assurance_candidate)
        self.assertEqual(verdict.lower_assurance_reasons, ["lexical-symlink-binding"])
        rc, out, err = run_cli(state)
        self.assertEqual(rc, 1, (out, err))
        self.assertIn("LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE", out)
        self.assertIn("AGGREGATE_CAUSE=lexical-symlink-binding missing=0", out)
        self.assertIn("AUDIT_COVERAGE_ACK_REQUIRED=--audit-coverage-ack=", err)
        self.assertFalse(any(line.startswith("EVIDENCE-CONSISTENT") for line in out.splitlines()), out)
        self.assertNotIn("PASS_RELAXED_AUDIT", out)
        self.assertNotIn("OWNER_WAIVED_NGINX_AUDIT", out)

    def test_exact_lexical_ack_is_still_a_hold_and_never_a_pass(self):
        _, state, _ = verify_all(mutate=retarget_lexical)
        rc, out, err = run_cli(state)
        self.assertEqual(rc, 1)
        payload = required_payload(err, "AUDIT_COVERAGE_ACK_REQUIRED=")
        rc2, out2, err2 = run_cli(state, extra=[payload])
        self.assertEqual(rc2, 1, (out2, err2))
        self.assertIn("OWNER_AUDIT_COVERAGE_ACKNOWLEDGMENT=", out2)
        self.assertIn("OWNER_ACKNOWLEDGED_LOWER_ASSURANCE_AUDIT_COVERAGE", out2)
        self.assertFalse(any(line.startswith("EVIDENCE-CONSISTENT") for line in out2.splitlines()), out2)
        self.assertNotIn("PASS_RELAXED_AUDIT", out2)
        self.assertNotIn("OWNER_WAIVED_NGINX_AUDIT", out2)

    def test_lexical_ack_is_bound_to_the_exact_evidence_and_ids(self):
        _, state_a, _ = verify_all(mutate=retarget_lexical)
        _, state_b, _ = verify_all(mutate=lambda s: (retarget_lexical(s), drop_calibration_event(s)))
        rc_a, _, err_a = run_cli(state_a)
        rc_b, _, err_b = run_cli(state_b)
        self.assertEqual((rc_a, rc_b), (1, 1))
        payload_a = required_payload(err_a, "AUDIT_COVERAGE_ACK_REQUIRED=")
        payload_b = required_payload(err_b, "AUDIT_COVERAGE_ACK_REQUIRED=")
        self.assertNotEqual(payload_a, payload_b)
        rc, out, err = run_cli(state_b, extra=[payload_a])
        self.assertEqual(rc, 1)
        self.assertIn("audit_coverage_ack_mismatch", err)
        self.assertNotIn("OWNER_AUDIT_COVERAGE_ACKNOWLEDGMENT", out)

    def test_ack_without_a_candidate_is_a_hard_hold(self):
        state = _state_for("wpcaregrid-nginx")
        rc, out, err = run_cli(state, extra=["--audit-coverage-ack=deadbeef:bad"])
        self.assertEqual(rc, 1)
        self.assertIn("audit_coverage_ack_without_candidate", err)

    # ---- observed shape: missing calibration record --------------------------------------
    def test_missing_calibration_record_is_lower_assurance_not_a_hard_calibration_failure(self):
        def mutate(state):
            drop_calibration_event(state)

        verdict, state, _ = verify_all(mutate=mutate)
        self.assertTrue(verdict.ptrace_attribution_unproven)
        self.assertIn(CALIBRATION_ID, verdict.missing_bindings)
        self.assertFalse(any(f.startswith("FAIL calibration: ") for f in verdict.failures), verdict.failures)
        self.assertTrue(verdict.lower_assurance_candidate)
        self.assertFalse(verdict.audit_gap_only)
        self.assertFalse(verdict.owner_waiver_candidate)
        rc, out, err = run_cli(state)
        self.assertEqual(rc, 1, (out, err))
        self.assertIn("ptrace=unproven", out)
        self.assertIn(f"missing=1", out)
        self.assertIn("AUDIT_COVERAGE_ACK_REQUIRED=--audit-coverage-ack=", err)
        self.assertFalse(any(line.startswith("EVIDENCE-CONSISTENT") for line in out.splitlines()), out)

    def test_calibration_baseline_failure_remains_a_hard_failure(self):
        def mutate(state):
            drop_calibration_event(state)
            row = next(r for r in state["baseline"]["results"] if r["id"] == CALIBRATION_ID)
            row["errno"] = 14  # EFAULT

        verdict, _, _ = verify_all(mutate=mutate)
        self.assertFalse(verdict.lower_assurance_candidate)
        self.assertTrue(any(f.startswith("FAIL calibration:child-process_vm_readv:") for f in verdict.failures),
                        verdict.failures)

    def test_calibration_confined_not_denied_remains_a_hard_failure(self):
        def mutate(state):
            drop_calibration_event(state)
            row = next(r for r in state["confined"]["results"] if r["id"] == CALIBRATION_ID)
            row["errno"] = 0

        verdict, _, _ = verify_all(mutate=mutate)
        self.assertFalse(verdict.lower_assurance_candidate)
        self.assertTrue(any(f.startswith("FAIL calibration:child-process_vm_readv:") for f in verdict.failures),
                        verdict.failures)

    # ---- adversarial near misses for the lexical alias -----------------------------------
    def test_undeclared_symlink_source_is_not_accepted(self):
        def mutate(state):
            retarget_lexical(state, lexical="/var/www/not-declared/public/index.php")

        verdict, _, _ = verify_all(mutate=mutate)
        self.assertFalse(verdict.lexical_bindings)
        self.assertIn(LEXICAL_ID, verdict.missing_bindings)
        self.assertTrue(any("unexplained-denial" in f for f in verdict.failures), verdict.failures)
        self.assertFalse(verdict.lower_assurance_candidate)

    def test_other_declared_symlink_route_is_not_the_checks_lexical_name(self):
        state = _state_for("wpcaregrid-nginx")
        retarget_lexical(state, lexical="/var/www/alternate-staging/public/index.php")
        expected, _ = verifier.expected_checks(MATRIX, "wpcaregrid-nginx", {"production": [2101]}, "post")
        kind, item = expected[LEXICAL_ID]
        self.assertEqual(item["lexical_audit_path"], LEXICAL_PATH)
        records, problems = verifier.parse_audit(state["audit"])
        self.assertEqual(problems, [])
        row = next(r for r in state["confined"]["results"] if r["id"] == LEXICAL_ID)
        hit = verifier.check_audit_hit(records, set(), "wpcaregrid-nginx-probe",
                                       str(state["confined"]["boot_id"]).replace("-", ""),
                                       row, LEXICAL_ID, kind, item,
                                       MATRIX["role_profiles"])
        self.assertIsNone(hit)

    def test_lexical_alias_requires_the_exact_pid_operation_and_window(self):
        for field, value in (("pid", 999), ("operation", "exec")):
            state = _state_for("wpcaregrid-nginx")
            retarget_lexical(state)
            lines = []
            for line in state["audit"].splitlines():
                if f'name=\\"{LEXICAL_PATH}\\"' in line:
                    if field == "pid":
                        line = line.replace('pid=200', 'pid=999')
                    else:
                        line = line.replace('operation=\\"open\\"', 'operation=\\"exec\\"')
                lines.append(line)
            state["audit"] = "\n".join(lines)
            verdict, _, _ = verify_all(mutate=lambda s, st=state: s.update(audit=st["audit"]))
            self.assertNotIn(LEXICAL_ID, verdict.lexical_bindings, (field, value))
            self.assertTrue(any("unexplained-denial" in f for f in verdict.failures), (field, verdict.failures))

    def test_lexical_alias_is_single_use(self):
        state = _state_for("wpcaregrid-nginx")
        retarget_lexical(state)
        expected, _ = verifier.expected_checks(MATRIX, "wpcaregrid-nginx", {"production": [2101]}, "post")
        kind, item = expected[LEXICAL_ID]
        records, problems = verifier.parse_audit(state["audit"])
        self.assertEqual(problems, [])
        row = next(r for r in state["confined"]["results"] if r["id"] == LEXICAL_ID)
        used = set()
        boot = str(state["confined"]["boot_id"]).replace("-", "")
        first = verifier.check_audit_hit(records, used, "wpcaregrid-nginx-probe", boot,
                                         row, LEXICAL_ID, kind, item, MATRIX["role_profiles"])
        self.assertIsNotNone(first)
        self.assertEqual(records[first]["name"], LEXICAL_PATH)
        used.add(first)
        second = verifier.check_audit_hit(records, used, "wpcaregrid-nginx-probe", boot,
                                          row, LEXICAL_ID, kind, item, MATRIX["role_profiles"])
        self.assertIsNone(second)

    def test_lexical_binding_never_suppresses_another_hard_failure(self):
        def mutate(state):
            retarget_lexical(state)
            row = next(r for r in state["confined"]["results"] if r["id"] == "production-code")
            row["errno"] = 0

        verdict, _, _ = verify_all(mutate=mutate)
        self.assertTrue(verdict.lexical_bindings)
        self.assertFalse(verdict.lower_assurance_candidate)
        self.assertTrue(any("production-code" in f for f in verdict.failures), verdict.failures)

    # ---- both observed shapes together ---------------------------------------------------
    def test_both_observed_shapes_are_one_lower_assurance_hold(self):
        verdict, state, _ = verify_all(mutate=observed_shape)
        self.assertTrue(verdict.lower_assurance_candidate)
        self.assertEqual(sorted(verdict.lower_assurance_reasons),
                         ["lexical-symlink-binding", "ptrace-attribution-unproven"])
        self.assertEqual(verdict.lexical_bindings, [LEXICAL_ID])
        self.assertEqual(verdict.missing_bindings, [CALIBRATION_ID])
        self.assertTrue(all(line in verdict.audit_gap_lines for line in verdict.failures))
        rc, out, err = run_cli(state)
        self.assertEqual(rc, 1, (out, err))
        self.assertIn("reasons=ptrace-attribution-unproven,lexical-symlink-binding", out)
        self.assertIn("missing=1 lexical=1 ptrace=unproven", out)
        self.assertIn("AGGREGATE_CAUSE=audit-coverage missing=1", out)
        self.assertNotIn("OWNER_NGINX_WAIVER_CANDIDATE", out)
        self.assertNotIn("RELAXED_AUDIT_CANDIDATE", out)
        self.assertFalse(any(line.startswith("EVIDENCE-CONSISTENT") for line in out.splitlines()), out)
        payload = required_payload(err, "AUDIT_COVERAGE_ACK_REQUIRED=")
        rc2, out2, _ = run_cli(state, extra=[payload])
        self.assertEqual(rc2, 1)
        self.assertIn(CALIBRATION_ID, out2)
        self.assertIn(LEXICAL_ID, out2)
        self.assertNotIn("PASS_RELAXED_AUDIT", out2)
        self.assertNotIn("OWNER_WAIVED_NGINX_AUDIT", out2)

    def test_declared_prior_evidence_version_is_lower_assurance_only(self):
        # A clean 1.0.24-shaped run on declared 1.0.23 evidence is still a lower-assurance HOLD,
        # never a strict PASS or EVIDENCE-CONSISTENT.
        verdict, state, meta = verify_with_meta(mutate=prior_evidence_shape,
                                                meta_mutate=prior_evidence_meta)
        self.assertEqual(verdict.failures, [])
        self.assertEqual(verdict.prior_evidence_package_version, "1.0.23")
        self.assertTrue(verdict.lower_assurance_candidate)
        self.assertIn("prior-package-version", verdict.lower_assurance_reasons)
        rc, out, err = run_cli(state, meta=meta)
        self.assertEqual(rc, 1, (out, err))
        self.assertIn("evidence_version=1.0.23", out)
        self.assertNotIn("EVIDENCE-CONSISTENT", out)
        payload = required_payload(err, "AUDIT_COVERAGE_ACK_REQUIRED=")
        self.assertTrue(payload.endswith(":1.0.23"))

    def test_undeclared_prior_evidence_version_is_a_hard_capture_failure(self):
        def wrong_version(meta):
            prior_evidence_meta(meta)
            meta["package_version"] = "1.0.22"

        verdict, _, _ = verify_with_meta(mutate=prior_evidence_shape,
                                         meta_mutate=wrong_version)
        self.assertFalse(verdict.lower_assurance_candidate)
        self.assertTrue(any("package version differs" in f for f in verdict.failures), verdict.failures)

    def test_prior_version_with_a_different_matrix_digest_is_a_hard_failure(self):
        # The prior package version must carry the exact declared prior matrix digest everywhere.
        verdict, _, _ = verify_with_meta(meta_mutate=prior_evidence_meta)
        self.assertFalse(verdict.lower_assurance_candidate)
        self.assertTrue(any("declared prior matrix digest" in f for f in verdict.failures), verdict.failures)

    def test_current_version_with_prior_matrix_digest_is_a_hard_failure(self):
        # Current package provenance must never be mixed with a predecessor matrix digest.
        verdict, _, _ = verify_with_meta(mutate=prior_evidence_shape)
        self.assertFalse(verdict.lower_assurance_candidate)
        self.assertTrue(any("current matrix digest" in f for f in verdict.failures), verdict.failures)

    def test_prior_evidence_and_observed_shapes_share_one_ack(self):
        verdict, state, meta = verify_with_meta(
            mutate=lambda s: (observed_shape(s), prior_evidence_shape(s)),
            meta_mutate=prior_evidence_meta)
        self.assertTrue(verdict.lower_assurance_candidate)
        self.assertIn("prior-package-version", verdict.lower_assurance_reasons)
        self.assertIn("lexical-symlink-binding", verdict.lower_assurance_reasons)
        self.assertIn("ptrace-attribution-unproven", verdict.lower_assurance_reasons)
        rc, out, err = run_cli(state, meta=meta)
        self.assertEqual(rc, 1)
        payload = required_payload(err, "AUDIT_COVERAGE_ACK_REQUIRED=")
        rc2, out2, _ = run_cli(state, extra=[payload], meta=meta)
        self.assertEqual(rc2, 1)
        self.assertIn("OWNER_AUDIT_COVERAGE_ACKNOWLEDGMENT=", out2)
        self.assertFalse(any(line.startswith("EVIDENCE-CONSISTENT") for line in out2.splitlines()), out2)

    def test_verifier_has_no_broad_relaxation(self):
        source = (ACCEPTANCE / "verify-acceptance.py").read_text()
        self.assertEqual(verifier.EPS_NS, 5_000_000)
        self.assertEqual(verifier.ACCEPTED_UNCONFINED_SAME_UID_COMM, frozenset())
        self.assertNotIn('peer="@{', source)
        self.assertIn("declared_symlink_alias", source)
        self.assertIn("ptrace-attribution-unproven", source)
        self.assertIn("NGINX_WAIVER_PROFILE = \"wpcaregrid-nginx\"", source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
