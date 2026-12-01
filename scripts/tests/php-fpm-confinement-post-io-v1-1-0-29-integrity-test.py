#!/usr/bin/env python3
"""Offline integrity and contract tests for the pinned 1.0.29 post runner bundle.

Covers: exact package/runner/permission pins, 1.0.25/2.1.15 byte immutability, the
five exact profile order, the five-profile gate/cleanup rule, the phase2b transient
result shape, and the bridge report schema. Synthetic only; no host operation.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / 'deploy/php-fpm-confinement/1.0.29'
BUNDLE = ROOT / 'deploy/php-fpm-confinement/orchestrators/1.0.29-post-io-v1'
STAGE = ROOT / 'deploy/php-fpm-confinement/permission-normalize/1.0.29'
BASE = 'a100bb2878d6f86e3071d1b19d6bda25dd2a691a'
PREVIOUS = {
    '1.0.28': {
        'pkg': ROOT / 'deploy/php-fpm-confinement/1.0.28',
        'pkg_tree': 'a4288ebd9ca4bd3c6a4583344a044253c1c99e18',
        'bundle': ROOT / 'deploy/php-fpm-confinement/orchestrators/1.0.28-post-io-v1',
        'bundle_tree': '27b72fc283a0b7412cb3f0ce9175ef8d97955c54',
        'bundle_sums': 'e0eebba6d6abd9d72d3cbf3f1237ab2abb109569bdd5b8ea21afb2c41561cfd7',
        'stage_sums': 'dea30c782662de7e879976bac8aa951c081f6173dde0d8891730544b6bee72ff',
    },
    '1.0.25': {
        'pkg': ROOT / 'deploy/php-fpm-confinement/1.0.25',
        'pkg_tree': '20c48131464b2b283ae734a8c6d17317b21190de',
    },
    '1.0.24': {
        'pkg': ROOT / 'deploy/php-fpm-confinement/1.0.24',
        'pkg_tree': 'ba9968b3b545a4fe8893d675bb771b8400d3cf70',
        'bundle': ROOT / 'deploy/php-fpm-confinement/orchestrators/1.0.24-post-io-v1',
        'bundle_tree': '6e375d4b79c4d7f145d2460005ad721db4314af6',
        'bundle_sums': 'ba91f61079e7b2973062b022ce5c0590c3902c5d30f931fd3a57591a6ac289c5',
        'stage_sums': 'ff8481800afc26072f75f7d9376f900f32c6aea82e3aabedef0a7b06f1773e14',
    },
    '1.0.23': {
        'pkg': ROOT / 'deploy/php-fpm-confinement/1.0.23',
        'pkg_tree': '584aa19216c7506e0bf847449b4a5191c1b6bb6c',
        'bundle': ROOT / 'deploy/php-fpm-confinement/orchestrators/1.0.23-post-io-v1',
        'bundle_tree': '578fd7fe94c996d1bcf0c5df991d3ead6984924e',
        'bundle_sums': '498fca1a64253f1a9bf0373f5594c09499da6a00abd16cff0e9e49534e78edc9',
        'stage_sums': '6d5499e3cd3a46d16941aee572a47bd870d1604c9fa96356a8c13fab92588deb',
    },
}
PROFILE_ORDER = [
    'wpcaregrid-nginx', 'wpcaregrid-php-fpm-production',
    'wpcaregrid-php-cli-production-build', 'wpcaregrid-php-cli-production-deploy',
    'wpcaregrid-php-cli-production-phase2b',
]


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


runner = load(BUNDLE / 'acceptance-post.py', 'gate2_1029_runner_integrity')
verifier_test = load(ROOT / 'scripts/tests/production-only-confinement-1-0-27-verifier-test.py',
                     'gate2_1029_verifier_end_to_end')
sys.path.insert(0, str(BUNDLE))
bridge = load(BUNDLE / 'one_shot_bridge.py', 'gate2_1029_bridge_integrity')
sys.path.remove(str(BUNDLE))

PINS = json.loads((STAGE / 'pins.json').read_text())
LOWER_ACK = ('a' * 64 + ':' + 'b' * 32 + ':post:wpcaregrid-nginx:' + 'c' * 64
             + ':calibration:child-process_vm_readv:ptrace-unproven:1.0.29')


def manifest_rows(root: Path) -> dict:
    declared = {}
    for row in (root / 'SHA256SUMS').read_text(encoding='ascii').splitlines():
        digest, name = row.split('  ', 1)
        assert name not in declared
        declared[name] = digest
    return declared


def valid_permission_report() -> dict:
    runner_tree = runner.git_tree_oid(BUNDLE)
    runner_sums = hashlib.sha256((BUNDLE / 'SHA256SUMS').read_bytes()).hexdigest()
    return {
        'schema': 1, 'status': 'complete', 'mode_scope': 'mode-bits-only',
        'content_changed': False, 'ownership_changed': False,
        'package': {
            'version': PINS['package']['version'], 'tree': PINS['package']['tree'],
            'sha256sums': PINS['package']['sha256sums'],
            'files_verified': len(PINS['package']['files']),
            'dirs_verified': len(PINS['package']['dirs']),
        },
        'runner': {
            'version': PINS['runner']['version'], 'tree': runner_tree,
            'sha256sums': runner_sums,
            'files_verified': len(PINS['runner']['files']),
            'dirs_verified': len(PINS['runner']['dirs']),
        },
        'repaired': {'package': [], 'runner': []},
    }


def profile_result(profile, status, verifier_rc, failure_code, waiver=None, lower=None) -> dict:
    return {'profile': profile, 'status': status, 'inventory_before_rc': 0, 'baseline_rc': 0,
            'confined_rc': 0, 'inventory_after_rc': 0, 'verifier_rc': verifier_rc,
            'sibling_required': profile.endswith(('production-build', 'production-deploy',
                                                  'production-phase2b')),
            'sibling_cleanup_ok': True, 'probe_unloaded': True,
            'original_exec_check': True, 'failure_code': failure_code,
            'owner_waiver': waiver, 'lower_assurance': lower}


def lower_record(*, cause='audit-coverage', reasons=('ptrace-attribution-unproven',),
                 missing=1, lexical=0, captured=7, ptrace='unproven',
                 evidence_version='1.0.29') -> dict:
    return {'status': 'candidate', 'aggregate_cause': cause, 'reasons': sorted(reasons),
            'missing': missing, 'lexical': lexical, 'captured': captured, 'ptrace': ptrace,
            'evidence_version': evidence_version, 'ack_required': True,
            'ack_sha256': 'e' * 64}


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
        'audit_coverage': runner.summarize_audit_coverage(results),
        'failure_code': failure_code, 'preflight_findings': [],
        'exception_metadata_written': False, 'exception_phase': 'none',
        'exception_class': 'none', 'exception_errno': None, 'exception_thrower': None,
        'exception_thrower_truncated': False,
    }


class Gate226RunnerIntegrityTests(unittest.TestCase):
    # ---- pins, manifests, order ----------------------------------------------------------
    def test_manifest_exact_file_set_modes_and_hashes(self):
        required = {'acceptance-post.py', 'one_shot_bridge.py', 'pty_io.py',
                    'PINNED_INPUTS.json', 'README.md'}
        declared = manifest_rows(BUNDLE)
        self.assertEqual(set(declared), required)
        self.assertEqual({p.name for p in BUNDLE.iterdir()} - {'SHA256SUMS'}, required)
        for name, digest in declared.items():
            path = BUNDLE / name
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
        self.assertEqual(json.loads((PKG / 'binding.json').read_text())['package_version'], '1.0.29')
        self.assertEqual(json.loads((PKG / 'acceptance/matrix.json').read_text())['version'], '1.0.29')

    def test_five_exact_profile_order_is_pinned_everywhere(self):
        self.assertEqual(runner.PROFILES, PROFILE_ORDER)
        matrix = json.loads((PKG / 'acceptance/matrix.json').read_text())
        self.assertEqual(set(matrix['profiles']), set(PROFILE_ORDER))
        self.assertIn('"wpcaregrid-php-cli-production-phase2b"}', (BUNDLE / 'one_shot_bridge.py').read_text())
        self.assertIn("'wpcaregrid-php-cli-production-phase2b']", (BUNDLE / 'acceptance-post.py').read_text())

    def test_original_fpm_profile_python_exec_is_denied_and_audited(self):
        profile = 'wpcaregrid-php-fpm-production'
        with tempfile.TemporaryDirectory() as td:
            evidence = Path(td)

            def run(argv, out=None, err=None, timeout=30, cwd=None):
                if argv[0] == '/usr/bin/systemd-run':
                    self.assertIn('-p', argv)
                    self.assertIn('AppArmorProfile=' + profile, argv)
                    self.assertEqual(argv[-2:], ['/usr/bin/python3', '--version'])
                    return SimpleNamespace(returncode=1)
                self.assertEqual(argv[0], 'journalctl')
                self.assertIn('--boot', argv)
                self.assertIn('boot-id', argv)
                self.assertIn('-o', argv)
                self.assertIn('json', argv)
                Path(out).write_text(json.dumps({'MESSAGE':
                    f'audit: apparmor="DENIED" operation="exec" profile="{profile}" '
                    'name="/usr/bin/python3"'}) + '\n')
                return SimpleNamespace(returncode=0)

            with patch.object(runner, 'run', side_effect=run), \
                 patch.object(runner, 'audit_journal_argv', return_value=[
                     'journalctl', '--boot', 'boot-id', '--since', '1', '--until', '10', '-o', 'json']), \
                 patch.object(runner.time, 'sleep'):
                rc, denied = runner.original_exec_check(profile, evidence, 'boot-id')
            self.assertNotEqual(rc, 0)
            self.assertTrue(denied)

    def test_original_fpm_profile_python_exec_without_matching_audit_stops(self):
        profile = 'wpcaregrid-php-fpm-production'
        with tempfile.TemporaryDirectory() as td:
            evidence = Path(td)

            def run(argv, out=None, err=None, timeout=30, cwd=None):
                if argv[0] == '/usr/bin/systemd-run':
                    return SimpleNamespace(returncode=0)
                Path(out).write_text(json.dumps({'MESSAGE':
                    'audit: apparmor="DENIED" operation="exec" '
                    'profile="some-other-profile" name="/usr/bin/python3"'}) + '\n')
                return SimpleNamespace(returncode=0)

            with patch.object(runner, 'run', side_effect=run), \
                 patch.object(runner, 'audit_journal_argv', return_value=['journalctl']), \
                 patch.object(runner.time, 'sleep'):
                rc, denied = runner.original_exec_check(profile, evidence, 'boot-id')
            self.assertEqual(rc, 0)
            self.assertFalse(denied)

    def test_pin_record_matches_runner_package_and_permission_stage(self):
        record = json.loads((BUNDLE / 'PINNED_INPUTS.json').read_text())
        stage = json.loads((STAGE / 'pins.json').read_text())
        self.assertEqual(record['acceptance_package_version'], '1.0.29')
        self.assertEqual(record['acceptance_package_tree'], runner.EXPECTED['package_tree'])
        self.assertEqual(record['package_sha256sums'], runner.EXPECTED['sums'])
        self.assertEqual(record['binding_json'], runner.EXPECTED['binding'])
        self.assertEqual(record['permission_normalize']['stage_version'], '1.0.29')
        for key, rel in {'matrix.json': 'matrix', 'collect-peers.py': 'collector',
                         'derive-probe-profile.py': 'derive', 'probe.py': 'probe',
                         'fd-sender.py': 'sender', 'sibling-listener.py': 'listener',
                         'verify-acceptance.py': 'verifier', 'fixtures.py': 'fixtures'}.items():
            self.assertEqual(record['tools'][key], runner.EXPECTED[rel])
        self.assertEqual(record['tools']['fence-production.py'],
                         hashlib.sha256((PKG / 'acceptance/fence-production.py').read_bytes()).hexdigest())
        self.assertEqual(record['tools']['rollback-order.py'],
                         hashlib.sha256((PKG / 'acceptance/rollback-order.py').read_bytes()).hexdigest())
        self.assertEqual(stage['package']['tree'], runner.EXPECTED['package_tree'])
        self.assertEqual(stage['package']['sha256sums'], runner.EXPECTED['sums'])
        self.assertEqual(stage['package']['version'], '1.0.29')
        self.assertEqual(stage['runner']['version'], '1.0.29-post-io-v1')
        self.assertEqual(len(stage['package']['files']), 22)
        self.assertEqual(len(stage['package']['dirs']), 9)
        self.assertEqual(len(stage['runner']['files']), 6)
        self.assertEqual(stage['runner']['tree'], runner.git_tree_oid(BUNDLE))
        self.assertEqual(stage['runner']['sha256sums'],
                         hashlib.sha256((BUNDLE / 'SHA256SUMS').read_bytes()).hexdigest())
        self.assertIn('/usr/local/libexec/wpcaregrid-php-fpm-harness/1.0.29/fd-sender.py',
                      (BUNDLE / 'acceptance-post.py').read_text())

    def test_predecessor_artifacts_are_byte_identical(self):
        for version, previous in PREVIOUS.items():
            with self.subTest(version=version):
                self.assertEqual(runner.git_tree_oid(previous['pkg']), previous['pkg_tree'])
                if 'bundle' in previous:
                    self.assertEqual(runner.git_tree_oid(previous['bundle']), previous['bundle_tree'])
                    self.assertEqual(
                        hashlib.sha256((previous['bundle'] / 'SHA256SUMS').read_bytes()).hexdigest(),
                        previous['bundle_sums'])
                if 'stage_sums' in previous:
                    stage = ROOT / 'deploy/php-fpm-confinement/permission-normalize' / version
                    self.assertEqual(
                        hashlib.sha256((stage / 'SHA256SUMS').read_bytes()).hexdigest(),
                        previous['stage_sums'])
        changed = subprocess.run(
            ['git', 'diff', '--name-only', BASE, '--',
             'deploy/php-fpm-confinement/1.0.28',
             'deploy/php-fpm-confinement/orchestrators/1.0.28-post-io-v1',
             'deploy/php-fpm-confinement/permission-normalize/1.0.28',
             'scripts/deployment_backend_v2_1_18.py', 'scripts/deployment_transaction_v2_1_18.py',
             'scripts/deployment_environment_contract_2_1_18.py',
             'scripts/install_production_helper_2_1_18.py',
             'scripts/production_deploy_controller_2_1_18.py',
             'scripts/wpcaregrid-deploy-production-priv-2_1_18.py',
             'deploy/release-manifests/production-deployment-helper-2.1.18.json'],
            cwd=ROOT, text=True, capture_output=True, check=True).stdout
        self.assertEqual(changed, '')

    def test_permission_report_binds_both_trees_and_rejects_mutations(self):
        runner.PKG = PKG
        report = valid_permission_report()
        tree = runner.git_tree_oid(BUNDLE)
        sums = hashlib.sha256((BUNDLE / 'SHA256SUMS').read_bytes()).hexdigest()
        package_files = runner._expected_package_files()
        self.assertEqual(runner.permission_report_problems(report, tree, sums, package_files), [])
        for mutate in (
                lambda r: r.update(content_changed=True),
                lambda r: r.update(ownership_changed=True),
                lambda r: r['package'].update(version='1.0.25'),
                lambda r: r['package'].update(tree='0' * 40),
                lambda r: r['package'].update(files_verified=21),
                lambda r: r['runner'].update(version='1.0.25-post-io-v1'),
                lambda r: r['runner'].update(files_verified=5),
                lambda r: r.update(raw_message='sentinel')):
            candidate = json.loads(json.dumps(report))
            mutate(candidate)
            self.assertNotEqual(runner.permission_report_problems(candidate, tree, sums, package_files), [])

    # ---- five-profile gate ---------------------------------------------------------------
    def strict_results(self):
        return [profile_result(name, 'PASS', 0, 'none') for name in PROFILE_ORDER]

    def waived_results(self):
        results = self.strict_results()
        results[0] = profile_result('wpcaregrid-nginx', 'OWNER_NGINX_WAIVER', 6, 'none', {
            'code': 'OWNER_NGINX_WAIVER', 'profile': 'wpcaregrid-nginx',
            'hostname': 'stg1.wpcaregrid.com',
            'machine_id_sha256': 'a' * 64,
            'profile_source_sha256': 'b' * 64,
            'loaded_state': 'enforce', 'unproven': 2, 'missing': 3, 'captured': 7,
            'ack_sha256': 'd' * 64, 'applied': True, 'problems': [],
        })
        return results

    def test_gate_requires_five_strict_and_rejects_historical_waiver(self):
        self.assertTrue(runner.gate_passes(self.strict_results()))
        self.assertTrue(runner.cleanup_is_eligible(self.strict_results(), ''))
        self.assertFalse(runner.gate_passes(self.waived_results()))
        self.assertFalse(runner.cleanup_is_eligible(self.waived_results(), ''))

    def test_waiver_disabled_in_pins_and_forged_pass_rows(self):
        pins = json.loads((BUNDLE / 'PINNED_INPUTS.json').read_text())
        self.assertIs(pins['owner_nginx_waiver']['enabled'], False)
        self.assertFalse(hasattr(runner, 'nginx_owner_waiver'))
        for change in ({'verifier_rc': 6}, {'owner_waiver': {'applied': True}}):
            rows = self.strict_results()
            rows[0].update(change)
            self.assertFalse(runner.gate_passes(rows))
            self.assertFalse(runner.cleanup_is_eligible(rows, ''))

    def test_gate_rejects_four_profiles_reordering_duplicates_and_lower_assurance(self):
        strict = self.strict_results()
        self.assertFalse(runner.gate_passes(strict[:4]))
        reordered = list(reversed(strict))
        self.assertFalse(runner.gate_passes(reordered))
        duplicate = [dict(strict[0]) for _ in PROFILE_ORDER]
        self.assertFalse(runner.gate_passes(duplicate))
        lower = self.strict_results()
        lower[0] = profile_result('wpcaregrid-nginx', 'HOLD', 1, 'audit-coverage',
                                  lower=lower_record())
        self.assertFalse(runner.gate_passes(lower))
        self.assertFalse(runner.cleanup_is_eligible(lower, 'audit-coverage'))

    def test_lower_assurance_record_still_parses_for_the_new_package_version(self):
        line = ('LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE reasons=ptrace-attribution-unproven '
                'missing=1 lexical=0 ptrace=unproven evidence_version=1.0.29 captured=7')
        record = runner.lower_assurance_record(
            1, line + '\nAGGREGATE_CAUSE=audit-coverage missing=1 captured=7\n',
            'AUDIT_COVERAGE_ACK_REQUIRED=--audit-coverage-ack=' + LOWER_ACK + '\n')
        self.assertIsNotNone(record)
        self.assertEqual(record['evidence_version'], '1.0.29')
        self.assertEqual(record['aggregate_cause'], 'audit-coverage')

    # ---- bridge schema -------------------------------------------------------------------
    def test_bridge_accepts_five_profile_reports(self):
        def parsed(report):
            return bridge._parse_report(
                b'__WPCG_ONESHOT_REPORT__:' + json.dumps(report).encode() + b'\n')
        strict = parsed(acceptance_report(self.strict_results()))
        self.assertIsNotNone(strict)
        self.assertEqual(strict['strict_pass_profiles'], PROFILE_ORDER)
        waived = parsed(acceptance_report(self.waived_results(),
                                          gate_result='PASS_WITH_OWNER_NGINX_WAIVER'))
        self.assertIsNone(waived)
        lower_results = self.strict_results()
        lower_results[0] = profile_result('wpcaregrid-nginx', 'HOLD', 1, 'audit-coverage',
                                          lower=lower_record())
        lower = parsed(acceptance_report(lower_results, gate_result='HOLD',
                                         overall_pass=False, rc=1,
                                         failure_code='audit-coverage'))
        self.assertIsNotNone(lower)
        self.assertEqual(lower['audit_coverage']['status'], 'hold')

    def test_bridge_rejects_four_profiles_reordering_and_duplicates(self):
        def rejected(report):
            return bridge._parse_report(
                b'__WPCG_ONESHOT_REPORT__:' + json.dumps(report).encode() + b'\n') is None
        strict = self.strict_results()
        self.assertFalse(rejected(acceptance_report(strict)))
        # A four-profile PASS-shaped report is impossible: the gate needs all five.
        four_pass = acceptance_report(strict[:4])
        self.assertTrue(rejected(four_pass))
        # A four-profile HOLD is a valid hard-stop prefix (the runner stopped before phase2b);
        # it must never be reported as an overall PASS.
        four_hold = acceptance_report(strict[:4], overall_pass=False, rc=1,
                                      failure_code='preflight', gate_result='HOLD')
        four_hold['fixture_cleanup_rc'] = -1
        four_hold['fixture_empty'] = False
        four_hold['sibling_socket_absent'] = False
        self.assertFalse(rejected(four_hold))
        self.assertFalse(four_hold['overall_pass'])
        reordered = acceptance_report(list(reversed(strict)))
        self.assertTrue(rejected(reordered))
        duplicate = acceptance_report([dict(strict[0]) for _ in PROFILE_ORDER])
        self.assertTrue(rejected(duplicate))
        bad_precondition = acceptance_report(strict)
        bad_precondition['permission_report_ok'] = False
        self.assertTrue(rejected(bad_precondition))

    def test_bridge_rejects_a_mislabelled_phase2b_waiver(self):
        results = self.strict_results()
        results[4] = profile_result('wpcaregrid-php-cli-production-phase2b',
                                    'OWNER_NGINX_WAIVER', 6, 'none',
                                    self.waived_results()[0]['owner_waiver'])
        self.assertIsNone(bridge._parse_report(
            b'__WPCG_ONESHOT_REPORT__:' + json.dumps(acceptance_report(results)).encode() + b'\n'))

    def test_runner_failure_report_is_bridge_valid(self):
        import io
        runner.ACTIVE_EVIDENCE = ''
        stream = io.StringIO()

        def explode():
            raise runner.Hold('preflight')
        rc = runner.run_and_emit(main_fn=explode, stream=stream)
        self.assertEqual(rc, 1)
        parsed = bridge._parse_report(stream.getvalue().encode())
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed['gate_result'], 'HOLD')
        self.assertFalse(parsed['overall_pass'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
