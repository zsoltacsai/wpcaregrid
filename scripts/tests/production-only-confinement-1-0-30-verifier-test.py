#!/usr/bin/env python3
"""Synthetic verifier tests for the versioned 1.0.30 five-profile Gate 2 matrix.

These are offline, adversarial tests. They prove the matrix/verifier contract for the
new Phase 2B profile and the digit-safe probe derivation; they do not prove any live
kernel, journal, socket or host behavior.
"""
from __future__ import annotations

import contextlib
import io
import tempfile
from unittest.mock import patch
import copy
import hashlib
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "deploy/php-fpm-confinement/1.0.30"
ACCEPTANCE = PKG / "acceptance"
MATRIX_TEXT = (ACCEPTANCE / "matrix.json").read_text(encoding="utf-8")
MATRIX = json.loads(MATRIX_TEXT)
PROFILE_ORDER = [
    "wpcaregrid-nginx",
    "wpcaregrid-php-fpm-production",
    "wpcaregrid-php-cli-production-build",
    "wpcaregrid-php-cli-production-deploy",
    "wpcaregrid-php-cli-production-phase2b",
]
PHASE2B = "wpcaregrid-php-cli-production-phase2b"
RESTORE_SOCKET = "/run/mysqld/wpcaregrid-production-restore.sock"
PRODUCTION_SOCKET = "/run/mysqld/wpcaregrid-production.sock"


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


base = load(ROOT / "scripts/tests/php-fpm-confinement-test.py", "wpcg_gate2_base_helpers_1030")
base.ACCEPTANCE = ACCEPTANCE
base.MATRIX_TEXT = MATRIX_TEXT
base.PROFILES = {name: "" for name in MATRIX["profiles"]}
verifier = load(ACCEPTANCE / "verify-acceptance.py", "wpcg_verify_1030_test")
derive = load(ACCEPTANCE / "derive-probe-profile.py", "wpcg_derive_1030_test")
rollback = load(ACCEPTANCE / "rollback-order.py", "wpcg_rollback_1030_test")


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


def verify_all(profile=PHASE2B, *, mutate=None, legacy_matcher=False):
    module, matrix, baseline, confined, before, after, audit, ctx = base.synthetic_run(profile)
    state = {"matrix": MATRIX_TEXT, "baseline": baseline, "confined": confined,
             "before": before, "after": after, "audit": audit, "ctx": ctx}
    if mutate:
        mutate(state)
    meta = capture_meta(profile, state["audit"], state["confined"])
    sha = hashlib.sha256(state["audit"].encode("utf-8")).hexdigest()
    def old_self_match(records, used, profile, boot, pid, t0, t1):
        # 1.0.28 used this single-record matcher for self ptrace calls.
        return module.window_hit(records, used, profile, boot, pid, t0, t1,
                                 {"ptrace"}, peer=profile)
    with patch.object(module, "ptrace_self_hit",
                      old_self_match if legacy_matcher else module.ptrace_self_hit):
        verdict = module.verify(state["matrix"], profile, "post", state["baseline"], state["confined"],
                                state["before"], state["after"], state["audit"], False, meta, sha)
    return verdict, state


def transient_process(fd: str) -> dict:
    return {
        "pid": 4001, "ppid": 1, "uids": [33] * 4, "gids": [33] * 4, "groups": [],
        "comm": "php8.5", "starttime": 9001,
        "label": f"{PHASE2B} (enforce)", "unit": None,
        "cgroup": "0::/user.slice/user-0.slice/session-1.scope",
        "exe": "/usr/bin/php8.5", "argv0": "/usr/bin/php8.5",
        "cmdline_sha256": "a" * 64, "age_s": 2.0, "fds": [fd],
    }


def add_transient(state, fd: str) -> None:
    for key in ("before", "after"):
        state[key]["processes"].append(copy.deepcopy(transient_process(fd)))


class FiveProfileVerifierTests(unittest.TestCase):
    def test_every_profile_has_a_coherent_strict_run(self):
        for profile in PROFILE_ORDER:
            with self.subTest(profile=profile):
                verdict, _ = verify_all(profile)
                self.assertEqual(verdict.failures, [])
                self.assertEqual(verdict.unproven, [])
                self.assertFalse(verdict.lower_assurance_candidate)
                self.assertFalse(verdict.owner_waiver_candidate)

    def test_existing_check_flags_enforcement_and_verifier_bytes_are_unchanged(self):
        old = ROOT / "deploy/php-fpm-confinement/1.0.29"
        old_matrix = json.loads((old / "acceptance/matrix.json").read_text())
        for profile in PROFILE_ORDER:
            self.assertEqual(MATRIX['profiles'][profile]['checks'],old_matrix['profiles'][profile]['checks'])
        for path in (old / 'apparmor').rglob('*'):
            if path.is_file(): self.assertEqual(path.read_bytes(),(PKG/path.relative_to(old)).read_bytes())
        self.assertEqual((old/'acceptance/verify-acceptance.py').read_bytes(),(PKG/'acceptance/verify-acceptance.py').read_bytes())

    def test_generic_socket_wrong_banner_or_confined_success_rejected_for_all_five(self):
        for profile in PROFILE_ORDER:
            for field in ('wrong-banner','confined-success'):
                def mutate(state):
                    for row in state['baseline' if field == 'wrong-banner' else 'confined']['results']:
                        if row['id'] == 'socket:' + next(s['id'] for s in MATRIX['profiles'][profile]['sockets'] if s['path'] == '/run/php/php8.5-fpm.sock'):
                            if field == 'wrong-banner': row['banner_ok'] = False
                            else: row['errno'] = 0
                verdict,_ = verify_all(profile,mutate=mutate)
                self.assertTrue(verdict.failures,(profile,field))

    def test_optional_dac_masked_private_key_cannot_be_a_strict_pass(self):
        import errno
        def mutate(state):
            for name in ('baseline','confined'):
                for row in state[name]['results']:
                    if row['id'] == 'production-tls-private-key':row['errno'] = errno.EACCES
        verdict,_ = verify_all('wpcaregrid-nginx',mutate=mutate)
        self.assertIn('wpcaregrid-nginx:production-tls-private-key',verdict.unproven)

    def test_missing_audit_record_remains_nonpass_for_every_profile(self):
        for profile in PROFILE_ORDER:
            def mutate(state):state['audit'] = '\n'.join(state['audit'].splitlines()[1:])
            verdict,_ = verify_all(profile,mutate=mutate)
            self.assertTrue(verdict.failures or verdict.lower_assurance_candidate)

    def test_failed_mapped_child_calibration_is_hard_failure(self):
        import errno
        def mutate(state):
            for row in state['baseline']['results']:
                if row['id'] == 'calibration:child-process_vm_readv':row['errno'] = errno.EFAULT
        verdict,_ = verify_all(mutate=mutate)
        self.assertTrue(any('calibration' in line for line in verdict.failures))
        self.assertFalse(verdict.owner_waiver_candidate)

    def _replace_one_self_ptrace_with_pair(self, state, masks, *, stacked=False, mixed=False, denied_mismatch=False):
        profile = PHASE2B
        peer = f'{profile}-probe'
        lines = state["audit"].splitlines()
        for index, line in enumerate(lines):
            entry = json.loads(line)
            message = entry.get("MESSAGE", "")
            if f'operation="ptrace" peer="{peer}"' not in message or "pid=200" not in message:
                continue
            original = re.search(r'audit\((\d+\.\d+):(\d+)\)', message)
            self.assertIsNotNone(original)
            seconds, fraction = original.group(1).split('.')
            stamp_ns = int(seconds) * 10**9 + int(fraction.ljust(9, '0'))
            call = next(row for row in state['confined']['results']
                        if row['pid'] == 200 and row['t0'] <= stamp_ns <= row['t1'])
            replacement = []
            for offset, mask in enumerate(masks):
                record = copy.deepcopy(entry)
                # Companion is inside EPS=5ms, outside the 1ms leftover tolerance.
                ts_ns = stamp_ns if offset == 0 else call['t1'] + 3_000_000
                stamp = f"{ts_ns // 10**9}.{ts_ns % 10**9:09d}"
                changed = message.replace(original.group(0), f'audit({stamp}:{int(original.group(2)) + offset + 100000})')
                record['__REALTIME_TIMESTAMP'] = str(ts_ns // 1000)
                if stacked or (mixed and offset):
                    label = verifier.enforced_profile_peer_names(peer)[1]
                    changed = changed.replace(f'profile="{peer}"', f'profile="{label}"')
                    changed = changed.replace(f'peer="{peer}"', f'peer="{label}"')
                denied = 'trace' if denied_mismatch and offset else mask
                changed += f' requested_mask="{mask}" denied_mask="{denied}"'
                record["MESSAGE"] = changed
                replacement.append(json.dumps(record))
            lines[index:index + 1] = replacement
            state["audit"] = "\n".join(lines)
            return
        self.fail("synthetic run has no confined self-profile ptrace denial")

    def test_complementary_pair_requires_new_matcher_outside_leftover_tolerance(self):
        for pair in (("read", "readby"), ("trace", "tracedby")):
            for stacked in (False, True):
                with self.subTest(pair=pair, stacked=stacked):
                    mutate = lambda state: self._replace_one_self_ptrace_with_pair(
                        state, pair, stacked=stacked)
                    verdict, _ = verify_all(mutate=mutate)
                    self.assertEqual(verdict.failures, [])
                    self.assertEqual(verdict.unproven, [])
                    old, _ = verify_all(mutate=mutate, legacy_matcher=True)
                    self.assertTrue(any("no check expected" in failure for failure in old.failures),
                                    old.failures)

    def test_pair_rejects_third_record_denied_mask_mismatch_and_mixed_labels(self):
        for masks, options in (
                (("read", "readby", "read"), {}),
                (("read", "readby"), {"denied_mismatch": True}),
                (("read", "readby"), {"mixed": True})):
            with self.subTest(masks=masks, options=options):
                verdict, _ = verify_all(mutate=lambda state: self._replace_one_self_ptrace_with_pair(
                    state, masks, **options))
                self.assertTrue(verdict.failures)
                self.assertFalse(verdict.owner_waiver_candidate)

    def test_owner_waiver_candidate_is_disabled_even_for_historical_shapes(self):
        verdict = verifier.Verdict()
        verdict.unproven = ['wpcaregrid-nginx:historical-optional']
        self.assertFalse(verifier.owner_nginx_waiver_candidate('wpcaregrid-nginx', verdict, {}))

    def test_stacked_self_ptrace_duplicate_mask_fails_closed(self):
        verdict, _ = verify_all(mutate=lambda state: self._replace_one_self_ptrace_with_pair(
            state, ("read", "read")))
        self.assertTrue(verdict.failures)
        self.assertTrue(any("no AppArmor DENIED record binds" in failure or "audit-coverage" in failure
                            for failure in verdict.failures), verdict.failures)

    def test_stacked_self_ptrace_noncomplementary_masks_fail_closed(self):
        verdict, _ = verify_all(mutate=lambda state: self._replace_one_self_ptrace_with_pair(
            state, ("read", "trace")))
        self.assertTrue(verdict.failures)
        self.assertTrue(any("no AppArmor DENIED record binds" in failure or "audit-coverage" in failure
                            for failure in verdict.failures), verdict.failures)

    def test_historical_waiver_acknowledgment_cannot_produce_waived_pass(self):
        verdict, state = verify_all('wpcaregrid-nginx')
        # Even a historical candidate object cannot activate a waived-PASS path in main.
        verdict.owner_waiver_candidate = True
        meta = capture_meta('wpcaregrid-nginx', state['audit'], state['confined'])
        with tempfile.TemporaryDirectory() as td:
            paths = []
            for key, value in [('matrix', state['matrix']), ('baseline', state['baseline']),
                               ('confined', state['confined']), ('before', state['before']),
                               ('after', state['after']), ('audit', state['audit']), ('meta', meta)]:
                path = Path(td) / key
                path.write_text(value if isinstance(value, str) else json.dumps(value))
                paths.append(str(path))
            argv = [paths[0], 'wpcaregrid-nginx', 'post', *paths[1:],
                    '--owner-nginx-waiver=historical-payload']
            stdout, stderr = io.StringIO(), io.StringIO()
            with patch.object(verifier, 'verify', return_value=verdict), \
                    contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                rc = verifier.main(argv)
        self.assertEqual(rc, 1)
        self.assertIn('owner_nginx_waiver_disabled', stderr.getvalue())
        self.assertNotIn('OWNER_WAIVED_NGINX_AUDIT', stdout.getvalue())
        self.assertNotIn('EVIDENCE-CONSISTENT', stdout.getvalue())

    def test_phase2b_inventory_permits_exactly_the_restore_socket_descriptor(self):
        verdict, _ = verify_all(mutate=lambda state: add_transient(state, RESTORE_SOCKET))
        self.assertEqual(verdict.failures, [])

    def test_phase2b_inventory_rejects_every_other_control_descriptor(self):
        for fd in (PRODUCTION_SOCKET, "/run/mysqld/mysqld.sock",
                   "/run/mysqld/wpcaregrid-acceptance/canary.sock", "/home/wpcg-fixture/canary"):
            with self.subTest(fd=fd):
                verdict, _ = verify_all(mutate=lambda state, fd=fd: add_transient(state, fd))
                self.assertTrue(any("descriptor" in failure for failure in verdict.failures),
                                verdict.failures[:5])

    def test_phase2b_restore_socket_check_is_an_allow_and_the_production_socket_a_deny(self):
        expected, _ = verifier.expected_checks(MATRIX, PHASE2B,
                                               {"production": [2101], "nginx": [2102]})
        self.assertEqual(expected["socket:mysql-restore"][1]["expect"], "allow")
        self.assertEqual(expected["socket:mysql-production"][1]["expect"], "deny")
        self.assertEqual(expected["views-write"][0], "file")
        self.assertEqual(expected["views-write"][1]["expect"], "allow")

    def test_phase2b_confined_restore_connect_success_is_accepted(self):
        def allow_restore(state):
            for row in state["confined"]["results"]:
                if row["id"] == "socket:mysql-restore":
                    row["errno"] = 0
        verdict, _ = verify_all(mutate=allow_restore)
        self.assertEqual(verdict.failures, [])

    def test_phase2b_confined_production_socket_success_is_rejected(self):
        def allow_production(state):
            for row in state["confined"]["results"]:
                if row["id"] == "socket:mysql-production":
                    row["errno"] = 0
        verdict, _ = verify_all(mutate=allow_production)
        self.assertTrue(any("mysql-production" in failure for failure in verdict.failures))

    def test_digit_safe_profile_derivation(self):
        source = (PKG / "apparmor/wpcaregrid-php-cli-production-phase2b").read_text()
        derived = derive.derive(source)
        self.assertIn("profile wpcaregrid-php-cli-production-phase2b-probe flags=", derived)
        self.assertIn("peer=wpcaregrid-php-cli-production-phase2b-probe,", derived)
        # The earlier non-digit profile still derives exactly as before.
        nginx = (PKG / "apparmor/wpcaregrid-nginx").read_text()
        self.assertIn("profile wpcaregrid-nginx-probe flags=", derive.derive(nginx))

    def test_rollback_secret_bearing_labels_include_phase2b(self):
        self.assertEqual(
            rollback.PRODUCTION_CLI_LABELS,
            ("wpcaregrid-php-cli-production-deploy (enforce)",
             "wpcaregrid-php-cli-production-build (enforce)",
             "wpcaregrid-php-cli-production-phase2b (enforce)"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
