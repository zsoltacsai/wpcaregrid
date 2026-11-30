#!/usr/bin/env python3
"""Offline tests for the 1.0.2 activation-only fallback installer.

1.0.2 is a source-only successor to 1.0.1. It keeps the 1.0.24 package pins, the
evidence-bound owner acknowledgment and the activation-only receipt, and fixes the
report/evidence cause contract:

* only the exact pinned-verifier causes ``audit-coverage``, ``lexical-symlink-binding``
  and ``prior-package-version`` are accepted, at the report and profile level;
* a multi-profile preserved 1.0.23 report may contain legacy ``PASS`` items, but they are
  re-evaluated only as lower-assurance ``prior-package-version`` and never as strict PASS;
* unsupported report shapes (relaxed/waiver/unknown cause/PASS shape) are refused;
* the declared predecessor pin is validated against the matrix and remains informational.

It still never emits a Gate 2 PASS/``EVIDENCE-CONSISTENT``/relaxed PASS/Nginx waiver.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "deploy/php-fpm-confinement/production-activation/1.0.2"
PREVIOUS_ART = ROOT / "deploy/php-fpm-confinement/production-activation/1.0.1"
ORIGINAL_ART = ROOT / "deploy/php-fpm-confinement/production-activation/1.0.0"
PKG = ROOT / "deploy/php-fpm-confinement/1.0.24"
PREVIOUS_PKG = ROOT / "deploy/php-fpm-confinement/1.0.23"
PINS = json.loads((ART / "PINS.json").read_text())
MATRIX_TEXT = (PKG / "acceptance/matrix.json").read_text()
MATRIX = json.loads(MATRIX_TEXT)
CAUSES = ("audit-coverage", "lexical-symlink-binding", "prior-package-version")


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


installer = load(ART / "activate-production.py", "wpcg_activation_installer_102")
verifier = load(PKG / "acceptance/verify-acceptance.py", "wpcg_verify_activation_102")
verifier_test = load(ROOT / "scripts/tests/production-only-confinement-1-0-24-verifier-test.py",
                     "wpcg_verifier_test_102")


def profile_result(profile: str, status: str, failure_code: str, verifier_rc: int) -> dict:
    return {
        "profile": profile,
        "status": status,
        "inventory_before_rc": 0,
        "baseline_rc": 0,
        "confined_rc": 0,
        "inventory_after_rc": 0,
        "verifier_rc": verifier_rc,
        "sibling_required": False,
        "sibling_cleanup_ok": True,
        "probe_unloaded": True,
        "original_exec_check": True,
        "failure_code": failure_code,
        "owner_waiver": None,
    }


def sample_report(evidence_path: str, profiles=None, failure_code: str = "audit-coverage",
                  **overrides) -> dict:
    report = {
        "phase": "acceptance-post",
        "rc": 1,
        "evidence_path": evidence_path,
        "package_pin_ok": True,
        "fixture_pre_match": True,
        "host_preflight_ok": True,
        "permission_report_ok": True,
        "profile_results": profiles if profiles is not None else [
            profile_result("wpcaregrid-nginx", "HOLD", failure_code, 1)],
        "fixture_cleanup_rc": -1,
        "fixture_empty": False,
        "sibling_socket_absent": True,
        "overall_pass": False,
        "gate_result": "HOLD",
        "owner_nginx_waiver": False,
        "waived_profiles": [],
        "strict_pass_profiles": [],
        "failure_code": failure_code,
        "preflight_findings": [],
        "exception_metadata_written": False,
        "exception_phase": "none",
        "exception_class": "none",
        "exception_errno": None,
        "exception_thrower": None,
        "exception_thrower_truncated": False,
    }
    report.update(overrides)
    return report


class FakeHost:
    def __init__(self, boot: str):
        self._boot = boot

    def require_rootonly_dir(self, path):
        assert Path(path).is_dir()

    def require_rootonly_file(self, path, max_size=None):
        assert Path(path).is_file()

    def boot_id(self):
        return self._boot

    def read_bytes(self, path):
        return Path(path).read_bytes()

    def read_text(self, path):
        return Path(path).read_text()


def write_evidence(root: Path, profile: str, state: dict, meta: dict) -> None:
    for suffix, key in (("baseline", "baseline"), ("confined", "confined"),
                        ("inventory-before", "before"), ("inventory-after", "after")):
        (root / f"{profile}-{suffix}.json").write_text(json.dumps(state[key]))
    (root / f"{profile}-audit.jsonl").write_text(state["audit"])
    (root / f"{profile}-audit-meta.json").write_text(json.dumps(meta))
    (root / f"{profile}-verifier.stdout").write_text("")
    (root / f"{profile}-verifier.stderr").write_text("")


def evidence_ack(root: Path, profile: str) -> str:
    """Recompute the exact verifier acknowledgment from the written evidence bytes."""
    names = {
        "baseline": f"{profile}-baseline.json",
        "confined": f"{profile}-confined.json",
        "inventory_before": f"{profile}-inventory-before.json",
        "inventory_after": f"{profile}-inventory-after.json",
        "audit": f"{profile}-audit.jsonl",
        "audit_meta": f"{profile}-audit-meta.json",
    }
    hashes = {key: hashlib.sha256((root / name).read_bytes()).hexdigest()
              for key, name in names.items()}
    digest = hashlib.sha256(json.dumps(
        hashes, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    docs = {key: json.loads((root / names[key]).read_text())
            for key in ("baseline", "confined", "inventory_before", "inventory_after")}
    meta = json.loads((root / names["audit_meta"]).read_text())
    audit_text = (root / names["audit"]).read_text()
    verdict = verifier.verify(MATRIX_TEXT, profile, "post", docs["baseline"],
                              docs["confined"], docs["inventory_before"],
                              docs["inventory_after"], audit_text,
                              audit_meta=meta, audit_sha256=hashes["audit"])
    return verifier.lower_assurance_ack_payload(
        MATRIX_TEXT, str(docs["confined"]["boot_id"]), "post", profile, digest,
        verdict.missing_bindings, verdict.lexical_bindings, verdict.unproven,
        verdict.ptrace_attribution_unproven, meta["package_version"])


def current_state(profile: str = "wpcaregrid-nginx", *, lexical=False, calibration=False):
    state = verifier_test._state_for(profile)
    if lexical:
        verifier_test.retarget_lexical(state)
    if calibration:
        verifier_test.drop_calibration_event(state)
    meta = verifier_test.capture_meta(profile, state["audit"], state["confined"])
    return state, meta


def drop_named_event(state: dict, target: str) -> None:
    before = state["audit"].splitlines()
    after = [line for line in before if f'name=\\"{target}\\"' not in line]
    if len(before) - len(after) != 1:
        raise AssertionError(f"expected one audit record for {target}, dropped {len(before) - len(after)}")
    state["audit"] = "\n".join(after)


def prior_state(profile: str, *, lexical=False, calibration=False, drop_target=None):
    state = verifier_test._state_for(profile)
    if lexical:
        verifier_test.retarget_lexical(state)
    if calibration:
        verifier_test.drop_calibration_event(state)
    if drop_target:
        drop_named_event(state, drop_target)
    verifier_test.prior_evidence_shape(state)
    meta = verifier_test.capture_meta(profile, state["audit"], state["confined"])
    verifier_test.prior_evidence_meta(meta)
    return state, meta


def boot_of(state: dict) -> str:
    return str(state["confined"]["boot_id"]).replace("-", "")


def validate(root: Path, report: dict, state: dict, acks=None):
    return installer.validate_gate2_evidence(
        FakeHost(boot_of(state)), report, PKG, MATRIX, MATRIX_TEXT, verifier,
        acks or [], MATRIX["prior_evidence"])


class Installer102Tests(unittest.TestCase):
    # ---- immutability and pins -----------------------------------------------------------
    def test_previous_installers_and_packages_are_immutable(self):
        self.assertEqual((ORIGINAL_ART / "activate-production.py").read_text().count(
            "VERSION = '1.0.0'"), 1)
        self.assertEqual(json.loads((ORIGINAL_ART / "PINS.json").read_text())["package_version"],
                         "1.0.23")
        self.assertEqual((PREVIOUS_ART / "activate-production.py").read_text().count(
            "VERSION = '1.0.1'"), 1)
        self.assertEqual(json.loads((PREVIOUS_ART / "PINS.json").read_text())["version"],
                         "1.0.1")
        self.assertEqual(json.loads((PREVIOUS_PKG / "binding.json").read_text())["package_version"],
                         "1.0.23")
        self.assertEqual(json.loads((PKG / "binding.json").read_text())["package_version"],
                         "1.0.24")
        self.assertNotIn("SUPPORTED_CAUSES", (PREVIOUS_ART / "activate-production.py").read_text())

    def test_bundle_and_package_pins_are_1_0_24(self):
        self.assertEqual(PINS["version"], "1.0.2")
        self.assertEqual(PINS["package_version"], "1.0.24")
        self.assertEqual(PINS["package_tree"], "ba9968b3b545a4fe8893d675bb771b8400d3cf70")
        self.assertEqual(PINS["package_sha256sums"],
                         "d55825ffbf16b5b5c17dc96536553bbbc1b22d58848687048c85fcc3ceb059ab")
        self.assertEqual(PINS["tools"]["verifier"],
                         "eec30ff22f1745cff0675dd4108eff681d579cf459e75c0f3b57486d31e67710")
        self.assertEqual(PINS["prior_evidence"], MATRIX["prior_evidence"])
        self.assertEqual(PINS["prior_evidence_package_versions"], ["1.0.23"])
        self.assertEqual(installer.bundle_problems(ART, require_owner=False), [])
        original_test = load(ROOT / "scripts/tests/production-activation-installer-1-0-0-test.py",
                             "wpcg_activation_100_fakehost_102")
        self.assertEqual(installer.package_problems(PKG, PINS, original_test.FakeHost()), [])
        self.assertEqual(installer.prior_evidence_problems(MATRIX, PINS), [])

    def test_prior_evidence_pin_is_validated_and_informational(self):
        self.assertEqual(MATRIX["prior_evidence"][0]["matrix_sha256"],
                         "20fd8e1bacbd665442ef28b563dc3b8fe7090b22e33002ffd72c0a1952cd9181")
        bad_pins = dict(PINS)
        bad_pins["prior_evidence"] = [{"package_version": "1.0.23", "matrix_sha256": "0" * 64}]
        self.assertEqual(installer.prior_evidence_problems(MATRIX, bad_pins),
                         ["package-prior-evidence-pin"])
        bad_versions = dict(PINS)
        bad_versions["prior_evidence_package_versions"] = ["1.0.22"]
        self.assertEqual(installer.prior_evidence_problems(MATRIX, bad_versions),
                         ["package-prior-evidence-pin"])
        bad_matrix = json.loads(json.dumps(MATRIX))
        bad_matrix["prior_evidence"][0]["matrix_sha256"] = "not-a-digest"
        self.assertEqual(installer.prior_evidence_problems(bad_matrix, PINS),
                         ["matrix-prior-evidence"])
        same_version = json.loads(json.dumps(MATRIX))
        same_version["prior_evidence"][0]["package_version"] = same_version["version"]
        self.assertIn("matrix-prior-evidence",
                      installer.prior_evidence_problems(same_version, PINS))
        # The pin is matrix-declared, not independently re-read: agreeing declarations
        # remain valid even if they would not match the real 1.0.23 package bytes.
        agreed_matrix = json.loads(json.dumps(MATRIX))
        agreed_matrix["prior_evidence"][0]["matrix_sha256"] = "1" * 64
        agreed_pins = dict(PINS)
        agreed_pins["prior_evidence"] = agreed_matrix["prior_evidence"]
        self.assertEqual(installer.prior_evidence_problems(agreed_matrix, agreed_pins), [])

    # ---- narrowed report contract --------------------------------------------------------
    def test_report_contract_accepts_only_the_three_exact_causes(self):
        for cause in CAUSES:
            report = sample_report("/root/evidence/run",
                                   [profile_result("wpcaregrid-nginx", "HOLD", cause, 1)],
                                   cause)
            self.assertEqual(installer.gate2_report_problems(report), [], cause)
        mixed = sample_report(
            "/root/evidence/run",
            [profile_result("wpcaregrid-nginx", "HOLD", "lexical-symlink-binding", 1),
             profile_result("wpcaregrid-php-fpm-production", "HOLD", "audit-coverage", 1),
             profile_result("wpcaregrid-php-cli-production-build", "PASS", "none", 0)],
            "lexical-symlink-binding")
        self.assertEqual(installer.gate2_report_problems(mixed), [])

    def test_1_0_1_refused_the_exact_causes_1_0_2_accepts(self):
        previous = load(PREVIOUS_ART / "activate-production.py", "wpcg_activation_installer_101_regress")
        for cause in CAUSES:
            report = sample_report("/root/evidence/run",
                                   [profile_result("wpcaregrid-nginx", "HOLD", cause, 1)],
                                   cause)
            if cause != "audit-coverage":
                # 1.0.1 hard-coded the audit-coverage report cause; 1.0.2 accepts the
                # other two exact pinned causes without widening the set.
                self.assertTrue(previous.gate2_report_problems(report), cause)
            self.assertEqual(installer.gate2_report_problems(report), [], cause)

    def test_report_contract_refuses_unsupported_or_inconsistent_shapes(self):
        def problems(profiles, failure_code):
            return installer.gate2_report_problems(
                sample_report("/root/evidence/run", profiles, failure_code))

        self.assertTrue(problems([profile_result("wpcaregrid-nginx", "HOLD", "verifier", 1)],
                                 "verifier"))
        self.assertTrue(problems([profile_result("wpcaregrid-nginx", "HOLD", "audit-coverage", 1)],
                                 "none"))
        self.assertTrue(problems([profile_result("wpcaregrid-nginx", "HOLD", "audit-coverage", 1)],
                                 "lexical-symlink-binding"))
        self.assertTrue(problems([profile_result("wpcaregrid-nginx", "RELAXED_AUDIT_CANDIDATE",
                                                 "relaxed-audit-ack-required", 4)],
                                 "relaxed-audit-ack-required"))
        self.assertTrue(problems([profile_result("wpcaregrid-nginx", "OWNER_NGINX_WAIVER",
                                                 "none", 6)], "none"))
        self.assertTrue(problems([profile_result("wpcaregrid-nginx", "PASS", "audit-coverage", 0)],
                                 "audit-coverage"))
        self.assertTrue(problems([profile_result("wpcaregrid-nginx", "UNPROVEN", "audit-coverage", 3)],
                                 "audit-coverage"))
        self.assertTrue(problems([profile_result("wpcaregrid-nginx", "PASS", "none", 0)],
                                 "audit-coverage"))
        waived = sample_report("/root/evidence/run", owner_nginx_waiver=True)
        self.assertTrue(installer.gate2_report_problems(waived))
        passing = sample_report("/root/evidence/run", overall_pass=True, gate_result="PASS")
        self.assertTrue(installer.gate2_report_problems(passing))

    # ---- end-to-end evidence combinations ------------------------------------------------
    def test_lexical_only_cause_end_to_end(self):
        state, meta = current_state(lexical=True)
        with tempfile.TemporaryDirectory(prefix="wpcg-102-lex-") as temp:
            root = Path(temp)
            write_evidence(root, "wpcaregrid-nginx", state, meta)
            report = sample_report(str(root), [
                profile_result("wpcaregrid-nginx", "HOLD", "lexical-symlink-binding", 1)],
                "lexical-symlink-binding")
            with self.assertRaises(installer.Hold) as missing:
                validate(root, report, state)
            self.assertEqual(missing.exception.code, "audit-coverage-ack")
            summary = validate(root, report, state,
                               [evidence_ack(root, "wpcaregrid-nginx")])
            record = summary["profiles"][0]
            self.assertEqual(record["level"], "lower-assurance-audit-coverage")
            self.assertEqual(record["cause"], "lexical-symlink-binding")
            self.assertEqual(record["evidence_package_version"], "1.0.24")
            self.assertEqual(record["lexical_bindings"], 1)
            self.assertFalse(record["report_reevaluated"])
            self.assertEqual(summary["causes"], ["lexical-symlink-binding"])

    def test_calibration_only_cause_end_to_end(self):
        state, meta = current_state(calibration=True)
        with tempfile.TemporaryDirectory(prefix="wpcg-102-cal-") as temp:
            root = Path(temp)
            write_evidence(root, "wpcaregrid-nginx", state, meta)
            report = sample_report(str(root), [
                profile_result("wpcaregrid-nginx", "HOLD", "audit-coverage", 1)],
                "audit-coverage")
            summary = validate(root, report, state,
                               [evidence_ack(root, "wpcaregrid-nginx")])
            record = summary["profiles"][0]
            self.assertEqual(record["cause"], "audit-coverage")
            self.assertEqual(record["missing_bindings"], 1)
            self.assertEqual(record["ptrace_attribution"], "unproven")
            self.assertIn("calibration:child-process_vm_readv",
                          record["acknowledged_ids"])

    def test_both_observed_shapes_are_one_audit_coverage_hold(self):
        state, meta = current_state(lexical=True, calibration=True)
        with tempfile.TemporaryDirectory(prefix="wpcg-102-both-") as temp:
            root = Path(temp)
            write_evidence(root, "wpcaregrid-nginx", state, meta)
            report = sample_report(str(root), [
                profile_result("wpcaregrid-nginx", "HOLD", "audit-coverage", 1)],
                "audit-coverage")
            summary = validate(root, report, state,
                               [evidence_ack(root, "wpcaregrid-nginx")])
            record = summary["profiles"][0]
            self.assertEqual(record["cause"], "audit-coverage")
            self.assertEqual(record["missing_bindings"], 1)
            self.assertEqual(record["lexical_bindings"], 1)
            self.assertEqual(record["ptrace_attribution"], "unproven")
            self.assertIn("public-staging-next", record["acknowledged_ids"])
            self.assertIn("calibration:child-process_vm_readv",
                          record["acknowledged_ids"])

    def test_prior_clean_evidence_reevaluates_as_lower_assurance_only(self):
        state, meta = prior_state("wpcaregrid-nginx")
        with tempfile.TemporaryDirectory(prefix="wpcg-102-prior-") as temp:
            root = Path(temp)
            write_evidence(root, "wpcaregrid-nginx", state, meta)
            report = sample_report(str(root), [
                profile_result("wpcaregrid-nginx", "HOLD", "prior-package-version", 1)],
                "prior-package-version")
            summary = validate(root, report, state,
                               [evidence_ack(root, "wpcaregrid-nginx")])
            record = summary["profiles"][0]
            self.assertEqual(record["level"], "lower-assurance-audit-coverage")
            self.assertEqual(record["cause"], "prior-package-version")
            self.assertEqual(record["prior_package_version"], "1.0.23")
            self.assertTrue(record["report_reevaluated"])
            self.assertEqual(record["declared_prior_matrix_sha256"],
                             MATRIX["prior_evidence"][0]["matrix_sha256"])
            self.assertNotEqual(record["level"], "strict-evidence")
            self.assertEqual(summary["prior_evidence"], MATRIX["prior_evidence"])
            self.assertEqual(summary["prior_evidence_pin"]["source"], "matrix-declared")
            self.assertFalse(summary["prior_evidence_pin"]["independently_read"])

    def test_multi_profile_preserved_1_0_23_report_never_claims_strict(self):
        profiles = ["wpcaregrid-nginx", "wpcaregrid-php-fpm-production",
                    "wpcaregrid-php-cli-production-deploy"]
        states, metas = {}, {}
        states["wpcaregrid-nginx"], metas["wpcaregrid-nginx"] = prior_state(
            "wpcaregrid-nginx", lexical=True, calibration=True)
        for name in profiles[1:]:
            states[name], metas[name] = prior_state(name)
        with tempfile.TemporaryDirectory(prefix="wpcg-102-multi-") as temp:
            root = Path(temp)
            for name in profiles:
                write_evidence(root, name, states[name], metas[name])
            report = sample_report(str(root), [
                profile_result("wpcaregrid-nginx", "HOLD", "audit-coverage", 1),
                profile_result("wpcaregrid-php-fpm-production", "PASS", "none", 0),
                profile_result("wpcaregrid-php-cli-production-deploy", "PASS", "none", 0),
            ], "audit-coverage")
            self.assertEqual(installer.gate2_report_problems(report), [])
            acks = [evidence_ack(root, name) for name in profiles]
            with self.assertRaises(installer.Hold) as incomplete:
                validate(root, report, states["wpcaregrid-nginx"], acks[:2])
            self.assertEqual(incomplete.exception.code, "audit-coverage-ack")
            summary = validate(root, report, states["wpcaregrid-nginx"], acks)
            self.assertEqual(len(summary["profiles"]), 3)
            for record in summary["profiles"]:
                self.assertEqual(record["level"], "lower-assurance-audit-coverage")
                self.assertTrue(record["report_reevaluated"])
                self.assertEqual(record["evidence_package_version"], "1.0.23")
                self.assertNotEqual(record["level"], "strict-evidence")
            self.assertEqual(sorted(summary["causes"]),
                             ["audit-coverage", "prior-package-version"])
            self.assertTrue(all(record["ack_sha256"] for record in summary["profiles"]))

    def test_multi_profile_mixed_causes_are_bound_per_profile(self):
        profiles = ["wpcaregrid-nginx", "wpcaregrid-php-fpm-production"]
        states, metas = {}, {}
        states["wpcaregrid-nginx"], metas["wpcaregrid-nginx"] = prior_state(
            "wpcaregrid-nginx", lexical=True)
        states["wpcaregrid-php-fpm-production"], metas["wpcaregrid-php-fpm-production"] = \
            prior_state("wpcaregrid-php-fpm-production",
                        drop_target="/var/lib/wpcaregrid-deploy/production/receipts/")
        with tempfile.TemporaryDirectory(prefix="wpcg-102-mixed-") as temp:
            root = Path(temp)
            for name in profiles:
                write_evidence(root, name, states[name], metas[name])
            report = sample_report(str(root), [
                profile_result("wpcaregrid-nginx", "HOLD", "lexical-symlink-binding", 1),
                profile_result("wpcaregrid-php-fpm-production", "HOLD", "audit-coverage", 1),
            ], "lexical-symlink-binding")
            self.assertEqual(installer.gate2_report_problems(report), [])
            summary = validate(root, report, states["wpcaregrid-nginx"],
                               [evidence_ack(root, name) for name in profiles])
            by_profile = {record["profile"]: record for record in summary["profiles"]}
            self.assertEqual(by_profile["wpcaregrid-nginx"]["cause"],
                             "lexical-symlink-binding")
            self.assertEqual(by_profile["wpcaregrid-php-fpm-production"]["cause"],
                             "audit-coverage")
            self.assertTrue(all(record["report_reevaluated"]
                                for record in summary["profiles"]))
            self.assertEqual(sorted(summary["causes"]),
                             ["audit-coverage", "lexical-symlink-binding"])

    # ---- fail-closed refusals ------------------------------------------------------------
    def test_prior_evidence_can_never_be_classified_as_strict(self):
        fake = SimpleNamespace(
            failures=[], audit_gap_lines=set(), aggregate=None, missing_bindings=[],
            unproven=[], lexical_bindings=[], prior_evidence_package_version="1.0.23",
            ptrace_attribution_unproven=False, lower_assurance_candidate=False,
            lower_assurance_reasons=[])
        with self.assertRaises(installer.Hold) as refused:
            installer.classify_verdict(fake)
        self.assertEqual(refused.exception.code, "gate2-hard-failure")
        fake.lower_assurance_candidate = True
        fake.lower_assurance_reasons = ["prior-package-version"]
        classification = installer.classify_verdict(fake)
        self.assertEqual(classification["level"], "lower-assurance-audit-coverage")
        self.assertEqual(classification["cause"], "prior-package-version")

    def test_current_clean_evidence_cannot_be_reported_as_a_hold(self):
        state, meta = current_state()
        with tempfile.TemporaryDirectory(prefix="wpcg-102-current-") as temp:
            root = Path(temp)
            write_evidence(root, "wpcaregrid-nginx", state, meta)
            report = sample_report(str(root), [
                profile_result("wpcaregrid-nginx", "HOLD", "audit-coverage", 1)],
                "audit-coverage")
            with self.assertRaises(installer.Hold) as mismatch:
                validate(root, report, state)
            self.assertEqual(mismatch.exception.code, "gate2-report-evidence-mismatch")

    def test_undeclared_or_mismatched_prior_evidence_is_a_hard_failure(self):
        state, meta = prior_state("wpcaregrid-nginx")
        with tempfile.TemporaryDirectory(prefix="wpcg-102-badprior-") as temp:
            root = Path(temp)
            write_evidence(root, "wpcaregrid-nginx", state, meta)
            bad_meta = dict(meta)
            bad_meta["package_version"] = "1.0.22"
            (root / "wpcaregrid-nginx-audit-meta.json").write_text(json.dumps(bad_meta))
            report = sample_report(str(root), [
                profile_result("wpcaregrid-nginx", "HOLD", "prior-package-version", 1)],
                "prior-package-version")
            with self.assertRaises(installer.Hold) as refused:
                validate(root, report, state)
            self.assertEqual(refused.exception.code, "gate2-hard-failure")

    def test_hard_verifier_failure_is_never_lower_assurance(self):
        state, meta = prior_state("wpcaregrid-nginx", lexical=True, calibration=True)
        row = next(r for r in state["confined"]["results"] if r["id"] == "production-code")
        row["errno"] = 0
        with tempfile.TemporaryDirectory(prefix="wpcg-102-hard-") as temp:
            root = Path(temp)
            write_evidence(root, "wpcaregrid-nginx", state, meta)
            report = sample_report(str(root), [
                profile_result("wpcaregrid-nginx", "HOLD", "audit-coverage", 1)],
                "audit-coverage")
            with self.assertRaises(installer.Hold) as refused:
                validate(root, report, state,
                         [evidence_ack(root, "wpcaregrid-nginx")])
            self.assertEqual(refused.exception.code, "gate2-hard-failure")

    def test_mismatched_ack_is_refused(self):
        state, meta = prior_state("wpcaregrid-nginx")
        with tempfile.TemporaryDirectory(prefix="wpcg-102-ack-") as temp:
            root = Path(temp)
            write_evidence(root, "wpcaregrid-nginx", state, meta)
            report = sample_report(str(root), [
                profile_result("wpcaregrid-nginx", "HOLD", "prior-package-version", 1)],
                "prior-package-version")
            with self.assertRaises(installer.Hold) as bad:
                validate(root, report, state, ["deadbeef:wrong"])
            self.assertEqual(bad.exception.code, "audit-coverage-ack")

    # ---- receipt shape and bundle integrity ----------------------------------------------
    def test_receipt_never_claims_gate2_or_any_pass(self):
        receipt = {
            "version": "1.0.2",
            "status": installer.STATUS_ACTIVATED,
            "activation_only": True,
            "not_gate2_pass": True,
            "gate2": {
                "gate_result": "HOLD",
                "failure_code": "prior-package-version",
                "causes": ["audit-coverage", "prior-package-version"],
                "prior_evidence_pin": {"source": "matrix-declared", "independently_read": False},
                "report_reevaluated_profiles": ["wpcaregrid-php-fpm-production"],
                "profiles": [{"profile": "wpcaregrid-nginx",
                              "level": "lower-assurance-audit-coverage",
                              "cause": "audit-coverage"}],
            },
            "assurance": {"level": "activation-only-lower-assurance",
                          "ptrace_attribution": "unproven",
                          "lexical_symlink_bindings": 1,
                          "lower_assurance_profiles": ["wpcaregrid-nginx"]},
        }
        installer.assert_no_gate_pass(receipt)
        for mutate in (
            lambda r: r.update(status="PASS"),
            lambda r: r.update(not_gate2_pass=False),
            lambda r: r["gate2"].update(gate_result="PASS"),
            lambda r: r["gate2"]["profiles"][0].update(report_status="PASS"),
            lambda r: r.update(overall_pass=True),
            lambda r: r["assurance"].update(note="EVIDENCE-CONSISTENT"),
        ):
            candidate = json.loads(json.dumps(receipt))
            mutate(candidate)
            with self.assertRaises(installer.Hold):
                installer.assert_no_gate_pass(candidate)

    def test_bundle_sha256sums_verify(self):
        rows = (ART / "SHA256SUMS").read_text().splitlines()
        self.assertEqual(len(rows), 3)
        names = set()
        for row in rows:
            digest, name = row.split("  ", 1)
            names.add(name)
            self.assertEqual(hashlib.sha256((ART / name).read_bytes()).hexdigest(), digest)
        self.assertEqual(names, {"activate-production.py", "README.md", "PINS.json"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
