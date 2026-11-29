#!/usr/bin/env python3
"""Offline integrity and contract tests for the pinned 1.0.23 post runner bundle.

Covers: exact package/runner/permission pins, the host-pinned owner Nginx waiver gate
(pins, refusal paths, acknowledgment binding), the revised gate and cleanup rule, the
bridge report schema for OWNER_NGINX_WAIVER, and 1.0.22 immutability.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / 'deploy/php-fpm-confinement/1.0.23'
BUNDLE = ROOT / 'deploy/php-fpm-confinement/orchestrators/1.0.23-post-io-v1'
STAGE = ROOT / 'deploy/php-fpm-confinement/permission-normalize/1.0.23'
PREVIOUS_PKG = ROOT / 'deploy/php-fpm-confinement/1.0.22'
PREVIOUS_BUNDLE = ROOT / 'deploy/php-fpm-confinement/orchestrators/1.0.22-post-io-v1'

# 1.0.22 is immutable: published runner pins.
PREVIOUS_RUNNER_TREE = 'baf66c8f01aa10d2765794ef27078bb8c4c275b3'
PREVIOUS_RUNNER_SUMS = 'dbb2224bcd97f067b1aeb82422bc25ba2ff8abdd1f760c8813e394b33bfe3864'
PREVIOUS_RUNNER_FILES = {
    'acceptance-post.py': '3cd4be89abab61d45df2995375036ad88d51f652b45809ee904104dfcb42b105',
    'one_shot_bridge.py': '61811e7804500e33e277ad33fed9c32523b02e36f2069074cde8cf9856d50585',
}


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


runner = load(BUNDLE / 'acceptance-post.py', 'gate2_1023_runner_integrity')
sys.path.insert(0, str(BUNDLE))
bridge = load(BUNDLE / 'one_shot_bridge.py', 'gate2_1023_bridge_integrity')
sys.path.remove(str(BUNDLE))

PINS = json.loads((STAGE / 'pins.json').read_text())
ACK = ('a' * 64 + ':' + 'b' * 32 + ':post:wpcaregrid-nginx:' + 'c' * 64
       + ':wpcaregrid-nginx:public-staging-next,wpcaregrid-nginx:staging-code')
CANDIDATE_LINE = 'OWNER_NGINX_WAIVER_CANDIDATE unproven=2 missing=3 captured=7'
REQUIRED_LINE = 'OWNER_NGINX_WAIVER_REQUIRED=--owner-nginx-waiver=' + ACK
WAIVED_STDOUT = ('OWNER_NGINX_WAIVER_ACKNOWLEDGMENT=wpcaregrid-nginx:public-staging-next\n'
                 'OWNER_WAIVED_NGINX_AUDIT for this run only: every hard check passed\n')


def manifest_rows(root: Path) -> dict:
    declared = {}
    for row in (root / 'SHA256SUMS').read_text(encoding='ascii').splitlines():
        digest, name = row.split('  ', 1)
        assert name not in declared
        declared[name] = digest
    return declared


def valid_permission_report() -> dict:
    pins = json.loads((STAGE / 'pins.json').read_text())
    return {
        'schema': 1,
        'status': 'complete',
        'mode_scope': 'mode-bits-only',
        'content_changed': False,
        'ownership_changed': False,
        'package': {
            'version': pins['package']['version'],
            'tree': pins['package']['tree'],
            'sha256sums': pins['package']['sha256sums'],
            'files_verified': len(pins['package']['files']),
            'dirs_verified': len(pins['package']['dirs']),
        },
        'runner': {
            'version': pins['runner']['version'],
            'tree': pins['runner']['tree'],
            'sha256sums': pins['runner']['sha256sums'],
            'files_verified': len(pins['runner']['files']),
            'dirs_verified': len(pins['runner']['dirs']),
        },
        'repaired': {'package': [], 'runner': []},
    }


def observation(**overrides) -> dict:
    base = {'hostname': 'stg1.wpcaregrid.com',
            'machine_id_sha256': runner.NGINX_OWNER_WAIVER['machine_id_sha256'],
            'profile_source_sha256': runner.NGINX_OWNER_WAIVER['profile_source_sha256'],
            'loaded_state': 'enforce'}
    base.update(overrides)
    return base


def waiver_record(applied=True, problems=()) -> dict:
    return {
        'code': 'OWNER_NGINX_WAIVER', 'profile': 'wpcaregrid-nginx',
        'hostname': 'stg1.wpcaregrid.com',
        'machine_id_sha256': runner.NGINX_OWNER_WAIVER['machine_id_sha256'],
        'profile_source_sha256': runner.NGINX_OWNER_WAIVER['profile_source_sha256'],
        'loaded_state': 'enforce', 'unproven': 2, 'missing': 3, 'captured': 7,
        'ack_sha256': 'd' * 64 if applied else '',
        'applied': applied, 'problems': list(problems),
    }


def profile_result(profile, status, verifier_rc, failure_code, waiver=None) -> dict:
    return {'profile': profile, 'status': status, 'inventory_before_rc': 0, 'baseline_rc': 0,
            'confined_rc': 0, 'inventory_after_rc': 0, 'verifier_rc': verifier_rc,
            'sibling_required': False, 'sibling_cleanup_ok': True, 'probe_unloaded': True,
            'original_exec_check': True, 'failure_code': failure_code, 'owner_waiver': waiver}


def acceptance_report(results, *, gate_result='PASS', overall_pass=True, rc=0,
                      failure_code='none') -> dict:
    return {
        'phase': 'acceptance-post', 'rc': rc, 'evidence_path': '/tmp/evidence',
        'package_pin_ok': True, 'fixture_pre_match': True, 'host_preflight_ok': True,
        'permission_report_ok': True, 'profile_results': results,
        'fixture_cleanup_rc': 0 if overall_pass else -1,
        'fixture_empty': bool(overall_pass), 'sibling_socket_absent': bool(overall_pass),
        'overall_pass': overall_pass, 'gate_result': gate_result,
        'owner_nginx_waiver': any(r['status'] == 'OWNER_NGINX_WAIVER' for r in results),
        'waived_profiles': [r['profile'] for r in results if r['status'] == 'OWNER_NGINX_WAIVER'],
        'strict_pass_profiles': [r['profile'] for r in results if r['status'] == 'PASS'],
        'failure_code': failure_code, 'preflight_findings': [],
        'exception_metadata_written': False, 'exception_phase': 'none',
        'exception_class': 'none', 'exception_errno': None, 'exception_thrower': None,
        'exception_thrower_truncated': False,
    }


def strict_results():
    return [profile_result(name, 'PASS', 0, 'none') for name in runner.PROFILES]


def waived_results():
    results = strict_results()
    results[0] = profile_result('wpcaregrid-nginx', 'OWNER_NGINX_WAIVER', 6, 'none', waiver_record())
    return results


class Gate223RunnerIntegrityTests(unittest.TestCase):
    # ---- pins and manifests ---------------------------------------------------------------
    def test_manifest_exact_file_set_modes_and_hashes(self):
        required = {'acceptance-post.py', 'one_shot_bridge.py', 'pty_io.py', 'PINNED_INPUTS.json', 'README.md'}
        declared = manifest_rows(BUNDLE)
        self.assertEqual(set(declared), required)
        self.assertEqual({p.name for p in BUNDLE.iterdir()} - {'SHA256SUMS'}, required)
        for name, digest in declared.items():
            path = BUNDLE / name
            self.assertTrue(path.is_file())
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest, name)
            self.assertEqual(path.stat().st_mode & 0o777,
                             0o755 if name in {'acceptance-post.py', 'one_shot_bridge.py'} else 0o644)

    def test_package_pins_match_exact_side_by_side_package(self):
        pins = runner.EXPECTED
        self.assertEqual(runner.git_tree_oid(PKG), pins['package_tree'])
        fields = {
            'sums': 'SHA256SUMS', 'binding': 'binding.json',
            'matrix': 'acceptance/matrix.json', 'collector': 'acceptance/collect-peers.py',
            'derive': 'acceptance/derive-probe-profile.py', 'probe': 'acceptance/probe.py',
            'sender': 'acceptance/fd-sender.py', 'listener': 'acceptance/sibling-listener.py',
            'verifier': 'acceptance/verify-acceptance.py', 'fixtures': 'acceptance/fixtures.py',
        }
        for key, rel in fields.items():
            self.assertEqual(hashlib.sha256((PKG / rel).read_bytes()).hexdigest(), pins[key], rel)
        self.assertEqual(json.loads((PKG / 'binding.json').read_text())['package_version'], '1.0.23')

    def test_pin_record_matches_runner_package_and_permission_stage(self):
        record = json.loads((BUNDLE / 'PINNED_INPUTS.json').read_text())
        stage = json.loads((STAGE / 'pins.json').read_text())
        self.assertEqual(record['acceptance_package_version'], '1.0.23')
        self.assertEqual(record['acceptance_package_tree'], runner.EXPECTED['package_tree'])
        self.assertEqual(record['package_sha256sums'], runner.EXPECTED['sums'])
        self.assertEqual(record['binding_json'], runner.EXPECTED['binding'])
        for key, rel in {'matrix.json': 'matrix', 'collect-peers.py': 'collector',
                         'derive-probe-profile.py': 'derive', 'probe.py': 'probe',
                         'fd-sender.py': 'sender', 'sibling-listener.py': 'listener',
                         'verify-acceptance.py': 'verifier', 'fixtures.py': 'fixtures'}.items():
            self.assertEqual(record['tools'][key], runner.EXPECTED[rel])
        self.assertEqual(stage['package']['tree'], runner.EXPECTED['package_tree'])
        self.assertEqual(stage['package']['sha256sums'], runner.EXPECTED['sums'])
        self.assertEqual(runner.PACKAGE_DIR_MODES, stage['package']['dirs'])
        self.assertEqual(runner.BUNDLE_DIR_MODES, stage['runner']['dirs'])
        self.assertEqual(stage['runner']['tree'], runner.git_tree_oid(BUNDLE))
        self.assertEqual(stage['runner']['sha256sums'],
                         hashlib.sha256((BUNDLE / 'SHA256SUMS').read_bytes()).hexdigest())
        self.assertIn('/usr/local/libexec/wpcaregrid-php-fpm-harness/1.0.23/fd-sender.py',
                      (BUNDLE / 'acceptance-post.py').read_text())

    def test_pin_record_carries_the_explicit_waiver_pins(self):
        record = json.loads((BUNDLE / 'PINNED_INPUTS.json').read_text())['owner_nginx_waiver']
        self.assertEqual(record['profile'], runner.NGINX_OWNER_WAIVER['profile'])
        self.assertEqual(record['hostname'], runner.NGINX_OWNER_WAIVER['hostname'])
        self.assertEqual(record['machine_id_sha256'], runner.NGINX_OWNER_WAIVER['machine_id_sha256'])
        self.assertEqual(record['profile_source_sha256'], runner.NGINX_OWNER_WAIVER['profile_source_sha256'])
        self.assertEqual(record['loaded_state'], runner.NGINX_OWNER_WAIVER['loaded_state'])
        self.assertEqual(record['verifier_rc'], 6)
        self.assertEqual(len(record['machine_id_sha256']), 64)
        self.assertEqual(len(record['profile_source_sha256']), 64)

    def test_1_0_22_runner_and_package_are_immutable(self):
        self.assertEqual(runner.git_tree_oid(PREVIOUS_BUNDLE), PREVIOUS_RUNNER_TREE)
        self.assertEqual(hashlib.sha256((PREVIOUS_BUNDLE / 'SHA256SUMS').read_bytes()).hexdigest(),
                         PREVIOUS_RUNNER_SUMS)
        for name, digest in PREVIOUS_RUNNER_FILES.items():
            self.assertEqual(hashlib.sha256((PREVIOUS_BUNDLE / name).read_bytes()).hexdigest(), digest, name)
        for source in ((PREVIOUS_BUNDLE / 'acceptance-post.py').read_text(),
                       (PREVIOUS_BUNDLE / 'one_shot_bridge.py').read_text(),
                       (PREVIOUS_PKG / 'acceptance/verify-acceptance.py').read_text()):
            self.assertNotIn('OWNER_NGINX_WAIVER', source)
            self.assertNotIn('OWNER_WAIVED_NGINX_AUDIT', source)
        self.assertEqual(runner.git_tree_oid(PREVIOUS_PKG),
                         '2b5b0f8cc24fe614b4c1e6546a00c2af4b8b68e3')

    def test_runner_requires_permission_report_before_preflight_repair(self):
        source = (BUNDLE / 'acceptance-post.py').read_text()
        main_source = source[source.index('def main(argv=None):'):]
        self.assertLess(main_source.index('verify_permission_report(args.permission_report)'),
                        main_source.index('repair_preflight(evidence)'))
        self.assertLess(main_source.index('repair_preflight(evidence)'),
                        main_source.index('service_preflight(matrix,evidence)'))
        self.assertIn("if GATE_STATE.get('permission_report_ok') is not True:", source)

    def test_permission_report_binds_both_trees_and_rejects_mutations(self):
        runner.PKG = PKG
        report = valid_permission_report()
        tree = runner.git_tree_oid(BUNDLE)
        sums = hashlib.sha256((BUNDLE / 'SHA256SUMS').read_bytes()).hexdigest()
        package_files = runner._expected_package_files()
        self.assertEqual(runner.permission_report_problems(report, tree, sums, package_files), [])

        mutations = [
            lambda r: r.update(content_changed=True),
            lambda r: r.update(ownership_changed=True),
            lambda r: r.update(mode_scope='content-and-mode'),
            lambda r: r['package'].update(tree='0' * 40),
            lambda r: r['package'].update(files_verified=20),
            lambda r: r['runner'].update(tree='0' * 40),
            lambda r: r['runner'].update(sha256sums='0' * 64),
            lambda r: r['runner'].update(version='1.0.22-post-io-v1'),
            lambda r: r['repaired'].update(package=[{'path': 'acceptance/probe.py', 'from': '0600', 'to': '0644'}]),
            lambda r: r.update(raw_message='sentinel'),
        ]
        for mutate in mutations:
            candidate = json.loads(json.dumps(report))
            mutate(candidate)
            self.assertNotEqual(runner.permission_report_problems(candidate, tree, sums, package_files), [],
                                candidate)

    # ---- owner Nginx waiver queue ---------------------------------------------------------
    def test_waiver_requires_the_exact_host_and_profile_pins(self):
        self.assertEqual(runner.waiver_pin_problems('wpcaregrid-nginx', 1, observation()), [])
        self.assertEqual(runner.waiver_pin_problems('wpcaregrid-nginx', 3, observation()), [])
        cases = {
            'host-pin': dict(hostname='stg1.example.com'),
            'machine-id-pin': dict(machine_id_sha256='0' * 64),
            'profile-source-pin': dict(profile_source_sha256='0' * 64),
            'profile-state-pin': dict(loaded_state='complain'),
        }
        for expected, override in cases.items():
            self.assertIn(expected, runner.waiver_pin_problems('wpcaregrid-nginx', 1, observation(**override)))
        # Unknown/unreadable observations never default to a match.
        for value in ('', 'unknown', None):
            self.assertIn('machine-id-pin',
                          runner.waiver_pin_problems('wpcaregrid-nginx', 1,
                                                     observation(machine_id_sha256=value)))
            self.assertIn('profile-state-pin',
                          runner.waiver_pin_problems('wpcaregrid-nginx', 1,
                                                     observation(loaded_state=value)))
        self.assertIn('profile-state-pin',
                      runner.waiver_pin_problems('wpcaregrid-nginx', 1, observation(loaded_state='unknown')))
        # A non-dict observation is a complete refusal, never a pass.
        self.assertEqual(len(runner.waiver_pin_problems('wpcaregrid-nginx', 1, None)), 5)

    def test_waiver_never_applies_to_another_profile_or_an_ordinary_pass(self):
        for profile in runner.PROFILES[1:]:
            self.assertIn('candidate-only', runner.waiver_pin_problems(profile, 1, observation()))
        for rc in (0, 4, 5, 6):
            self.assertIn('candidate-only',
                          runner.waiver_pin_problems('wpcaregrid-nginx', rc, observation()))

    def _evidence(self, temp, *, stdout=CANDIDATE_LINE + '\n', stderr=REQUIRED_LINE + '\n'):
        evidence = Path(temp)
        (evidence / 'wpcaregrid-nginx-verifier.stdout').write_text(stdout)
        (evidence / 'wpcaregrid-nginx-verifier.stderr').write_text(stderr)
        return evidence

    def _confirmed_run(self, rc=6, text=WAIVED_STDOUT, calls=None):
        def fake_run(argv, out=None, err=None, timeout=30, cwd=None):
            if calls is not None:
                calls.append(list(argv))
            if out is not None:
                Path(out).write_text(text)
            if err is not None:
                Path(err).write_text('')
            return SimpleNamespace(returncode=rc)
        return fake_run

    def test_waiver_applies_only_with_matching_pins_and_exact_acknowledgment(self):
        with tempfile.TemporaryDirectory(prefix='wpcg-1023-waiver-') as temp:
            evidence = self._evidence(temp)
            calls = []
            with patch.object(runner, 'run', side_effect=self._confirmed_run(calls=calls)):
                decision = runner.nginx_owner_waiver('wpcaregrid-nginx', 1, evidence,
                                                     observation=observation())
            self.assertTrue(decision['applied'], decision['problems'])
            self.assertEqual(decision['problems'], [])
            record = decision['record']
            self.assertEqual(record['code'], 'OWNER_NGINX_WAIVER')
            self.assertEqual((record['unproven'], record['missing'], record['captured']), (2, 3, 7))
            self.assertEqual(record['ack_sha256'], hashlib.sha256(ACK.encode()).hexdigest())
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][-1], '--owner-nginx-waiver=' + ACK)
            self.assertTrue((evidence / 'wpcaregrid-nginx-verifier-waiver.stdout').exists())

    def test_waiver_refuses_any_pin_mismatch_without_reinvoking_the_verifier(self):
        for override in (dict(hostname='other'), dict(machine_id_sha256='0' * 64),
                         dict(profile_source_sha256='0' * 64), dict(loaded_state='complain')):
            with tempfile.TemporaryDirectory(prefix='wpcg-1023-waiver-') as temp:
                evidence = self._evidence(temp)
                with patch.object(runner, 'run', side_effect=AssertionError('must not re-invoke')):
                    decision = runner.nginx_owner_waiver('wpcaregrid-nginx', 1, evidence,
                                                         observation=observation(**override))
                self.assertFalse(decision['applied'])
                self.assertTrue(decision['problems'])

    def test_waiver_refuses_a_non_candidate_or_missing_payload(self):
        with tempfile.TemporaryDirectory(prefix='wpcg-1023-waiver-') as temp:
            evidence = self._evidence(temp, stdout='PASS production-code\n')
            with patch.object(runner, 'run', side_effect=AssertionError('must not re-invoke')):
                decision = runner.nginx_owner_waiver('wpcaregrid-nginx', 1, evidence,
                                                     observation=observation())
            self.assertFalse(decision['applied'])
            self.assertIn('candidate-output', decision['problems'])
        with tempfile.TemporaryDirectory(prefix='wpcg-1023-waiver-') as temp:
            evidence = self._evidence(temp, stderr='nothing here\n')
            with patch.object(runner, 'run', side_effect=AssertionError('must not re-invoke')):
                decision = runner.nginx_owner_waiver('wpcaregrid-nginx', 1, evidence,
                                                     observation=observation())
            self.assertFalse(decision['applied'])
            self.assertIn('ack-payload', decision['problems'])
        with tempfile.TemporaryDirectory(prefix='wpcg-1023-waiver-') as temp:
            evidence = self._evidence(temp, stderr='OWNER_NGINX_WAIVER_REQUIRED=--owner-nginx-waiver=bad\n')
            with patch.object(runner, 'run', side_effect=AssertionError('must not re-invoke')):
                decision = runner.nginx_owner_waiver('wpcaregrid-nginx', 1, evidence,
                                                     observation=observation())
            self.assertFalse(decision['applied'])
            self.assertIn('ack-payload', decision['problems'])

    def test_waiver_requires_rc6_and_the_explicit_waived_line(self):
        for rc, text, expected in ((5, WAIVED_STDOUT, 'waiver-ack-mismatch'),
                                   (6, 'OWNER_NGINX_WAIVER_ACKNOWLEDGMENT=x\n', 'waiver-ack-mismatch'),
                                   (6, 'OWNER_WAIVED_NGINX_AUDIT only\n', 'waiver-ack-mismatch'),
                                   (6, WAIVED_STDOUT + 'EVIDENCE-CONSISTENT for this run only\n',
                                    'waiver-ack-mismatch')):
            with tempfile.TemporaryDirectory(prefix='wpcg-1023-waiver-') as temp:
                evidence = self._evidence(temp)
                with patch.object(runner, 'run', side_effect=self._confirmed_run(rc=rc, text=text)):
                    decision = runner.nginx_owner_waiver('wpcaregrid-nginx', 1, evidence,
                                                         observation=observation())
                self.assertFalse(decision['applied'], (rc, text))
                self.assertEqual(decision['problems'], [expected])

    # ---- revised gate and cleanup ---------------------------------------------------------
    def test_gate_accepts_one_pinned_nginx_waiver_plus_three_strict_passes(self):
        self.assertTrue(runner.gate_passes(strict_results()))
        self.assertTrue(runner.cleanup_is_eligible(strict_results(), ''))
        waived = waived_results()
        self.assertTrue(runner.gate_passes(waived))
        self.assertTrue(runner.cleanup_is_eligible(waived, ''))
        self.assertEqual(runner.NGINX_OWNER_WAIVER['profile'], waived[0]['profile'])

    def test_gate_and_cleanup_reject_everything_else(self):
        strict = strict_results()
        self.assertFalse(runner.gate_passes(strict[:3]))
        self.assertFalse(runner.cleanup_is_eligible(strict[:3], ''))
        # A waiver on any other profile is impossible.
        wrong = strict_results()
        wrong[1] = profile_result('wpcaregrid-php-fpm-production', 'OWNER_NGINX_WAIVER', 6, 'none',
                                  waiver_record())
        self.assertFalse(runner.gate_passes(wrong))
        self.assertFalse(runner.cleanup_is_eligible(wrong, ''))
        # Two waivers are impossible.
        two = waived_results()
        two[1] = profile_result('wpcaregrid-php-fpm-production', 'OWNER_NGINX_WAIVER', 6, 'none',
                                waiver_record())
        self.assertFalse(runner.gate_passes(two))
        # A waived Nginx plus any non-PASS profile stays ineligible.
        for status, rc, code in (('UNPROVEN', 3, 'owner-ack-required'),
                                 ('RELAXED_AUDIT_CANDIDATE', 4, 'relaxed-audit-ack-required'),
                                 ('HOLD', -1, 'backup')):
            results = waived_results()
            results[1] = profile_result('wpcaregrid-php-fpm-production', status, rc, code)
            self.assertFalse(runner.gate_passes(results), status)
            self.assertFalse(runner.cleanup_is_eligible(results, ''), status)
        self.assertFalse(runner.cleanup_is_eligible(waived_results(), 'relaxed-audit-ack-required'))

    def test_collect_continues_past_the_waiver_but_not_past_a_hold(self):
        statuses = [
            ('wpcaregrid-nginx', 'OWNER_NGINX_WAIVER', 6, 'none'),
            ('wpcaregrid-php-fpm-production', 'PASS', 0, 'none'),
            ('wpcaregrid-php-cli-production-build', 'PASS', 0, 'none'),
            ('wpcaregrid-php-cli-production-deploy', 'PASS', 0, 'none'),
        ]

        def fake_profile_run(name, *_args, **_kwargs):
            row = statuses.pop(0)
            return profile_result(row[0], row[1], row[2], row[3])

        with patch.object(runner, 'profile_run', side_effect=fake_profile_run):
            results, failed = runner.collect_profile_results('', {}, None, 'boot', Path('/tmp'))
        self.assertEqual(failed, '')
        self.assertEqual([r['status'] for r in results],
                         ['OWNER_NGINX_WAIVER', 'PASS', 'PASS', 'PASS'])

        statuses = [('wpcaregrid-nginx', 'OWNER_NGINX_WAIVER', 6, 'none'),
                    ('wpcaregrid-php-fpm-production', 'UNPROVEN', 3, 'owner-ack-required'),
                    ('wpcaregrid-php-cli-production-build', 'PASS', 0, 'none'),
                    ('wpcaregrid-php-cli-production-deploy', 'PASS', 0, 'none')]

        def fake_unproven(name, *_args, **_kwargs):
            row = statuses.pop(0)
            return profile_result(row[0], row[1], row[2], row[3])

        with patch.object(runner, 'profile_run', side_effect=fake_unproven):
            results, failed = runner.collect_profile_results('', {}, None, 'boot', Path('/tmp'))
        # A waived profile never hides an unproven one.
        self.assertEqual(failed, 'owner-ack-required')
        self.assertEqual(len(results), 4)
        self.assertFalse(runner.cleanup_is_eligible(results, failed))

        statuses = [('wpcaregrid-nginx', 'OWNER_NGINX_WAIVER', 6, 'none'),
                    ('wpcaregrid-php-fpm-production', 'HOLD', -1, 'preflight')]

        def fake_hold(name, *_args, **_kwargs):
            row = statuses.pop(0)
            return profile_result(row[0], row[1], row[2], row[3])

        with patch.object(runner, 'profile_run', side_effect=fake_hold):
            results, failed = runner.collect_profile_results('', {}, None, 'boot', Path('/tmp'))
        # A hard HOLD still stops the run immediately, even after a waived profile.
        self.assertEqual(failed, 'preflight')
        self.assertEqual(len(results), 2)
        self.assertFalse(runner.cleanup_is_eligible(results, failed))

    def test_report_carries_the_machine_readable_waiver_annotation(self):
        source = (BUNDLE / 'acceptance-post.py').read_text()
        for marker in ("'gate_result':gate_result", "'owner_nginx_waiver':bool(waived)",
                       "'waived_profiles':waived", "'strict_pass_profiles':strict",
                       "gate_result='PASS_WITH_OWNER_NGINX_WAIVER'", "result['status']='OWNER_NGINX_WAIVER'",
                       "result['verifier_rc']=6", "nginx-owner-waiver.json"):
            self.assertIn(marker, source)
        self.assertIn('report_gate_defaults()', source)
        # A waived result is never reported without its written evidence record.
        self.assertIn("waiver['problems']=['waiver-evidence']", source)
        # The runner never re-runs probes or accepts a bare rc=6 without the ack path.
        self.assertIn("if name==NGINX_OWNER_WAIVER['profile'] and vp.returncode in (1,3):", source)
        self.assertNotIn("retry", source[source.index('def profile_run'):])

    # ---- bridge report schema -------------------------------------------------------------
    def test_bridge_accepts_strict_and_waived_reports(self):
        self.assertIsNotNone(bridge._parse_report(
            b'__WPCG_ONESHOT_REPORT__:' + json.dumps(acceptance_report(strict_results())).encode() + b'\n'))
        parsed = bridge._parse_report(
            b'__WPCG_ONESHOT_REPORT__:' + json.dumps(acceptance_report(
                waived_results(), gate_result='PASS_WITH_OWNER_NGINX_WAIVER')).encode() + b'\n')
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed['gate_result'], 'PASS_WITH_OWNER_NGINX_WAIVER')

    def test_bridge_rejects_mislabelled_waivers(self):
        def rejected(report):
            return bridge._parse_report(
                b'__WPCG_ONESHOT_REPORT__:' + json.dumps(report).encode() + b'\n') is None

        base = acceptance_report(waived_results(), gate_result='PASS_WITH_OWNER_NGINX_WAIVER')
        self.assertFalse(rejected(base))

        mutations = [
            # Plain PASS label with a waived profile.
            lambda r: r.update(gate_result='PASS'),
            # A waiver on another profile.
            lambda r: r.update(profile_results=[
                profile_result('wpcaregrid-php-fpm-production', 'OWNER_NGINX_WAIVER', 6, 'none',
                               waiver_record())] + strict_results()[1:]),
            # Waived status without verifier rc=6.
            lambda r: r['profile_results'][0].update(verifier_rc=5),
            # Waived status with a failure code.
            lambda r: r['profile_results'][0].update(failure_code='relaxed-audit-ack-required'),
            # Waived status without its mandatory nested annotation.
            lambda r: r['profile_results'][0].update(owner_waiver=None),
            # Waiver annotation claiming applied but with problems, and vice versa.
            lambda r: r['profile_results'][0]['owner_waiver'].update(problems=['host-pin']),
            lambda r: r['profile_results'][0]['owner_waiver'].update(applied=False),
            # Missing acknowledgment digest.
            lambda r: r['profile_results'][0]['owner_waiver'].update(ack_sha256=''),
            # Extra/unknown keys in the annotation.
            lambda r: r['profile_results'][0]['owner_waiver'].update(extra=True),
            # Waiver on a profile that is not Nginx-annotated.
            lambda r: r['profile_results'][1].update(owner_waiver=waiver_record()),
            # Inconsistent top-level annotations.
            lambda r: r.update(owner_nginx_waiver=False),
            lambda r: r.update(waived_profiles=[]),
            lambda r: r.update(strict_pass_profiles=['wpcaregrid-nginx']),
            # Overall pass without cleanup/empty-fixture evidence.
            lambda r: r.update(fixture_empty=False),
        ]
        for mutate in mutations:
            candidate = json.loads(json.dumps(base))
            mutate(candidate)
            self.assertTrue(rejected(candidate), candidate)

    def test_bridge_preserves_a_later_hold_after_nginx_waiver(self):
        results = [profile_result('wpcaregrid-nginx', 'OWNER_NGINX_WAIVER', 6, 'none', waiver_record()),
                   profile_result('wpcaregrid-php-fpm-production', 'HOLD', -1, 'preflight')]
        report = acceptance_report(results, gate_result='HOLD', overall_pass=False, rc=1,
                                   failure_code='preflight')
        report['fixture_cleanup_rc'] = -1
        parsed = bridge._parse_report(
            b'__WPCG_ONESHOT_REPORT__:' + json.dumps(report).encode() + b'\n')
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed['gate_result'], 'HOLD')
        self.assertEqual(parsed['waived_profiles'], ['wpcaregrid-nginx'])
        self.assertEqual(parsed['profile_results'][0]['status'], 'OWNER_NGINX_WAIVER')

    def test_bridge_preserves_cleanup_holds_after_nginx_waiver(self):
        results = waived_results()
        cases = (
            ('fixture-cleanup', 1, False),
            ('fixture-zero-check', 0, False),
        )
        for failure_code, cleanup_rc, fixture_empty in cases:
            with self.subTest(failure_code=failure_code):
                report = acceptance_report(results, gate_result='HOLD', overall_pass=False, rc=1,
                                           failure_code=failure_code)
                report['fixture_cleanup_rc'] = cleanup_rc
                report['fixture_empty'] = fixture_empty
                parsed = bridge._parse_report(
                    b'__WPCG_ONESHOT_REPORT__:' + json.dumps(report).encode() + b'\n')
                self.assertIsNotNone(parsed)
                self.assertEqual(parsed['gate_result'], 'HOLD')
                self.assertEqual(parsed['failure_code'], failure_code)
                self.assertEqual(parsed['waived_profiles'], ['wpcaregrid-nginx'])

    def test_runner_failure_report_is_bridge_valid(self):
        import io
        runner.ACTIVE_EVIDENCE = ''
        stream = io.StringIO()

        def explode():
            raise runner.Hold('preflight')

        rc = runner.run_and_emit(main_fn=explode, stream=stream)
        self.assertEqual(rc, 1)
        captured = stream.getvalue().encode()
        parsed = bridge._parse_report(captured)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed['gate_result'], 'HOLD')
        self.assertFalse(parsed['overall_pass'])
        self.assertEqual(parsed['waived_profiles'], [])
        self.assertEqual(parsed['strict_pass_profiles'], [])

    def test_bridge_success_requires_overall_pass(self):
        source = (BUNDLE / 'one_shot_bridge.py').read_text()
        self.assertIn('"gate_result": str', source)
        self.assertIn('"owner_nginx_waiver": bool', source)
        self.assertIn('"waived_profiles": list', source)
        self.assertIn('"strict_pass_profiles": list', source)
        self.assertIn('OWNER_NGINX_WAIVER', source)
        self.assertIn('"owner_waiver"', source)


if __name__ == '__main__':
    unittest.main(verbosity=2)
