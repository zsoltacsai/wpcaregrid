#!/usr/bin/env python3
"""Offline integrity and contract tests for the pinned 1.0.24 post runner bundle.

Covers: exact package/runner/permission pins, 1.0.21-1.0.23 byte immutability, the 1.0.24
lower-assurance audit-coverage HOLD (exact aggregate causes, reasons, counts, acknowledgment
preservation, never PASS/waiver), the preserved host-pinned owner Nginx waiver gate, the
revised gate and cleanup rule, and the bridge report schema for both shapes.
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
PKG = ROOT / 'deploy/php-fpm-confinement/1.0.24'
BUNDLE = ROOT / 'deploy/php-fpm-confinement/orchestrators/1.0.24-post-io-v1'
STAGE = ROOT / 'deploy/php-fpm-confinement/permission-normalize/1.0.24'
PREVIOUS = {
    '1.0.21': {
        'pkg': ROOT / 'deploy/php-fpm-confinement/1.0.21',
        'pkg_tree': '6a8847063001f32fb35580ac8a93fb494f8dd62a',
        'bundle': ROOT / 'deploy/php-fpm-confinement/orchestrators/1.0.21-post-io-v1',
        'bundle_tree': '06fe951963d2d4756494c3c51262c4ecc5e0f497',
        'bundle_sums': '82d45b7de386b2a055dc0cb40b5227419fd26d56768484f04735274de4b6a353',
        'stage': ROOT / 'deploy/php-fpm-confinement/permission-normalize/1.0.21',
        'stage_sums': '8798c9c968d9027677539ed591f019b51df0088705862bf9b0b682735722d01f',
    },
    '1.0.22': {
        'pkg': ROOT / 'deploy/php-fpm-confinement/1.0.22',
        'pkg_tree': '2b5b0f8cc24fe614b4c1e6546a00c2af4b8b68e3',
        'bundle': ROOT / 'deploy/php-fpm-confinement/orchestrators/1.0.22-post-io-v1',
        'bundle_tree': 'baf66c8f01aa10d2765794ef27078bb8c4c275b3',
        'bundle_sums': 'dbb2224bcd97f067b1aeb82422bc25ba2ff8abdd1f760c8813e394b33bfe3864',
        'stage': ROOT / 'deploy/php-fpm-confinement/permission-normalize/1.0.22',
        'stage_sums': '4e50923c55905ae236c4688db134b843231fa38c5b8092e24e9ad5cfda6e3402',
    },
    '1.0.23': {
        'pkg': ROOT / 'deploy/php-fpm-confinement/1.0.23',
        'pkg_tree': '584aa19216c7506e0bf847449b4a5191c1b6bb6c',
        'bundle': ROOT / 'deploy/php-fpm-confinement/orchestrators/1.0.23-post-io-v1',
        'bundle_tree': '578fd7fe94c996d1bcf0c5df991d3ead6984924e',
        'bundle_sums': '498fca1a64253f1a9bf0373f5594c09499da6a00abd16cff0e9e49534e78edc9',
        'stage': ROOT / 'deploy/php-fpm-confinement/permission-normalize/1.0.23',
        'stage_sums': '6d5499e3cd3a46d16941aee572a47bd870d1604c9fa96356a8c13fab92588deb',
        'runner_files': {
            'acceptance-post.py': 'f396f3d90f518a8ab1ae0dab7ca37303bf9997009fe7e71496017a7e6130f475',
            'one_shot_bridge.py': 'fa4505f605fd8ecda0d731066db7c497d0b26e1007d2cedf654adf60ea121df5',
        },
    },
}


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


runner = load(BUNDLE / 'acceptance-post.py', 'gate2_1024_runner_integrity')
verifier_test = load(ROOT / 'scripts/tests/production-only-confinement-1-0-24-verifier-test.py',
                     'gate2_1024_verifier_end_to_end')
sys.path.insert(0, str(BUNDLE))
bridge = load(BUNDLE / 'one_shot_bridge.py', 'gate2_1024_bridge_integrity')
sys.path.remove(str(BUNDLE))

PINS = json.loads((STAGE / 'pins.json').read_text())
ACK = ('a' * 64 + ':' + 'b' * 32 + ':post:wpcaregrid-nginx:' + 'c' * 64
       + ':wpcaregrid-nginx:public-staging-next,wpcaregrid-nginx:staging-code')
CANDIDATE_LINE = 'OWNER_NGINX_WAIVER_CANDIDATE unproven=2 missing=3 captured=7'
REQUIRED_LINE = 'OWNER_NGINX_WAIVER_REQUIRED=--owner-nginx-waiver=' + ACK
WAIVED_STDOUT = ('OWNER_NGINX_WAIVER_ACKNOWLEDGMENT=wpcaregrid-nginx:public-staging-next\n'
                 'OWNER_WAIVED_NGINX_AUDIT for this run only: every hard check passed\n')
LOWER_ACK = ('a' * 64 + ':' + 'b' * 32 + ':post:wpcaregrid-nginx:' + 'c' * 64
             + ':calibration:child-process_vm_readv:ptrace-unproven:1.0.24')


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
        'schema': 1,
        'status': 'complete',
        'mode_scope': 'mode-bits-only',
        'content_changed': False,
        'ownership_changed': False,
        'package': {
            'version': PINS['package']['version'],
            'tree': PINS['package']['tree'],
            'sha256sums': PINS['package']['sha256sums'],
            'files_verified': len(PINS['package']['files']),
            'dirs_verified': len(PINS['package']['dirs']),
        },
        'runner': {
            'version': PINS['runner']['version'],
            'tree': runner_tree,
            'sha256sums': runner_sums,
            'files_verified': len(PINS['runner']['files']),
            'dirs_verified': len(PINS['runner']['dirs']),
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


def lower_record(*, cause='audit-coverage', reasons=('ptrace-attribution-unproven',),
                 missing=1, lexical=0, captured=7, ptrace='unproven',
                 evidence_version='1.0.24') -> dict:
    return {'status': 'candidate', 'aggregate_cause': cause, 'reasons': sorted(reasons),
            'missing': missing, 'lexical': lexical, 'captured': captured, 'ptrace': ptrace,
            'evidence_version': evidence_version, 'ack_required': True,
            'ack_sha256': 'e' * 64}


def profile_result(profile, status, verifier_rc, failure_code, waiver=None, lower=None) -> dict:
    return {'profile': profile, 'status': status, 'inventory_before_rc': 0, 'baseline_rc': 0,
            'confined_rc': 0, 'inventory_after_rc': 0, 'verifier_rc': verifier_rc,
            'sibling_required': False, 'sibling_cleanup_ok': True, 'probe_unloaded': True,
            'original_exec_check': True, 'failure_code': failure_code, 'owner_waiver': waiver,
            'lower_assurance': lower}


def acceptance_report(results, *, gate_result='PASS', overall_pass=True, rc=0,
                      failure_code='none', audit_coverage=None) -> dict:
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
        'audit_coverage': (audit_coverage if audit_coverage is not None
                           else runner.summarize_audit_coverage(results)),
        'failure_code': failure_code, 'preflight_findings': [],
        'exception_metadata_written': False, 'exception_phase': 'none',
        'exception_class': 'none', 'exception_errno': None, 'exception_thrower': None,
        'exception_thrower_truncated': False,
    }


def strict_results():
    return [profile_result(name, 'PASS', 0, 'none') for name in runner.PROFILES]


def waived_results():
    results = strict_results()
    results[0] = profile_result('wpcaregrid-nginx', 'OWNER_NGINX_WAIVER', 6, 'none',
                                waiver_record())
    return results


def lower_results(record=None):
    record = lower_record() if record is None else record
    return [profile_result(name, 'HOLD', 1, record['aggregate_cause'], lower=dict(record))
            for name in runner.PROFILES]


def mixed_lower_results(record=None):
    record = lower_record() if record is None else record
    results = strict_results()
    results[0] = profile_result('wpcaregrid-nginx', 'HOLD', 1, record['aggregate_cause'],
                                lower=dict(record))
    return results


class Gate224RunnerIntegrityTests(unittest.TestCase):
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
        self.assertEqual(json.loads((PKG / 'binding.json').read_text())['package_version'], '1.0.24')
        self.assertEqual(json.loads((PKG / 'acceptance/matrix.json').read_text())['version'],
                         '1.0.24')

    def test_pin_record_matches_runner_package_and_permission_stage(self):
        record = json.loads((BUNDLE / 'PINNED_INPUTS.json').read_text())
        stage = json.loads((STAGE / 'pins.json').read_text())
        self.assertEqual(record['acceptance_package_version'], '1.0.24')
        self.assertEqual(record['acceptance_package_tree'], runner.EXPECTED['package_tree'])
        self.assertEqual(record['package_sha256sums'], runner.EXPECTED['sums'])
        self.assertEqual(record['binding_json'], runner.EXPECTED['binding'])
        self.assertEqual(record['permission_normalize']['stage_version'], '1.0.24')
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
        self.assertEqual(runner.PACKAGE_DIR_MODES, stage['package']['dirs'])
        self.assertEqual(runner.BUNDLE_DIR_MODES, stage['runner']['dirs'])
        self.assertEqual(stage['runner']['tree'], runner.git_tree_oid(BUNDLE))
        self.assertEqual(stage['runner']['sha256sums'],
                         hashlib.sha256((BUNDLE / 'SHA256SUMS').read_bytes()).hexdigest())
        self.assertIn('/usr/local/libexec/wpcaregrid-php-fpm-harness/1.0.24/fd-sender.py',
                      (BUNDLE / 'acceptance-post.py').read_text())

    def test_pin_record_carries_the_explicit_waiver_pins(self):
        record = json.loads((BUNDLE / 'PINNED_INPUTS.json').read_text())['owner_nginx_waiver']
        self.assertEqual(record['profile'], runner.NGINX_OWNER_WAIVER['profile'])
        self.assertEqual(record['hostname'], runner.NGINX_OWNER_WAIVER['hostname'])
        self.assertEqual(record['machine_id_sha256'], runner.NGINX_OWNER_WAIVER['machine_id_sha256'])
        self.assertEqual(record['profile_source_sha256'], runner.NGINX_OWNER_WAIVER['profile_source_sha256'])
        self.assertEqual(record['loaded_state'], runner.NGINX_OWNER_WAIVER['loaded_state'])
        self.assertEqual(record['verifier_rc'], 6)

    def test_1_0_21_to_1_0_23_artifacts_are_byte_identical(self):
        for version, previous in PREVIOUS.items():
            with self.subTest(version=version):
                self.assertEqual(runner.git_tree_oid(previous['pkg']), previous['pkg_tree'])
                self.assertEqual(runner.git_tree_oid(previous['bundle']), previous['bundle_tree'])
                self.assertEqual(
                    hashlib.sha256((previous['bundle'] / 'SHA256SUMS').read_bytes()).hexdigest(),
                    previous['bundle_sums'])
                self.assertEqual(
                    hashlib.sha256((previous['stage'] / 'SHA256SUMS').read_bytes()).hexdigest(),
                    previous['stage_sums'])
        for name, digest in PREVIOUS['1.0.23']['runner_files'].items():
            self.assertEqual(
                hashlib.sha256((PREVIOUS['1.0.23']['bundle'] / name).read_bytes()).hexdigest(),
                digest, name)
        for source in ((PREVIOUS['1.0.23']['bundle'] / 'acceptance-post.py').read_text(),
                       (PREVIOUS['1.0.23']['bundle'] / 'one_shot_bridge.py').read_text(),
                       (PREVIOUS['1.0.23']['pkg'] / 'acceptance/verify-acceptance.py').read_text()):
            self.assertNotIn('LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE', source)
            self.assertNotIn('audit_coverage', source)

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
            lambda r: r['package'].update(version='1.0.23'),
            lambda r: r['package'].update(tree='0' * 40),
            lambda r: r['package'].update(files_verified=20),
            lambda r: r['runner'].update(tree='0' * 40),
            lambda r: r['runner'].update(sha256sums='0' * 64),
            lambda r: r['runner'].update(version='1.0.23-post-io-v1'),
            lambda r: r['repaired'].update(package=[{'path': 'acceptance/probe.py', 'from': '0600', 'to': '0644'}]),
            lambda r: r.update(raw_message='sentinel'),
        ]
        for mutate in mutations:
            candidate = json.loads(json.dumps(report))
            mutate(candidate)
            self.assertNotEqual(runner.permission_report_problems(candidate, tree, sums, package_files), [],
                                candidate)

    def test_runner_requires_permission_report_before_preflight_repair(self):
        source = (BUNDLE / 'acceptance-post.py').read_text()
        main_source = source[source.index('def main(argv=None):'):]
        self.assertLess(main_source.index('verify_permission_report(args.permission_report, ENVELOPE)'),
                        main_source.index('repair_preflight(evidence)'))
        self.assertLess(main_source.index('repair_preflight(evidence)'),
                        main_source.index('service_preflight(matrix,evidence)'))
        self.assertIn("if GATE_STATE.get('permission_report_ok') is not True:", source)

    def test_permission_report_must_be_in_the_root_only_envelope_and_is_fd_read(self):
        runner.PKG = PKG
        runner.GATE_STATE['permission_report_ok'] = False
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            envelope = root / 'envelope'
            envelope.mkdir(mode=0o700)
            os.chmod(envelope, 0o700)
            report_path = envelope / 'permission-normalize.json'
            report_path.write_text(json.dumps(valid_permission_report()), encoding='utf-8')
            os.chmod(report_path, 0o600)
            real_fstat = os.fstat
            def root_fstat(fd):
                value = real_fstat(fd)
                return SimpleNamespace(st_mode=value.st_mode, st_uid=0, st_gid=0,
                                       st_dev=value.st_dev, st_ino=value.st_ino,
                                       st_nlink=value.st_nlink, st_size=value.st_size)
            with patch.object(runner.os, 'fstat', side_effect=root_fstat):
                self.assertTrue(runner.verify_permission_report(report_path, envelope))
            self.assertTrue(runner.GATE_STATE['permission_report_ok'])

            outside = root / 'outside'
            outside.mkdir(mode=0o755)
            os.chmod(outside, 0o755)
            outside_report = outside / 'permission-normalize.json'
            outside_report.write_text(json.dumps(valid_permission_report()), encoding='utf-8')
            os.chmod(outside_report, 0o600)
            runner.GATE_STATE['permission_report_ok'] = False
            with patch.object(runner.os, 'fstat', side_effect=root_fstat):
                with self.assertRaises(runner.Hold):
                    runner.verify_permission_report(outside_report, envelope)
            self.assertFalse(runner.GATE_STATE['permission_report_ok'])
        source = (BUNDLE / 'acceptance-post.py').read_text()
        self.assertIn('os.open(report_path.name', source)
        self.assertNotIn('pathlib.Path(path).read_text(encoding=\'utf-8\')', source)

    # ---- 1.0.24 lower-assurance audit coverage --------------------------------------------
    def _lower_output(self, line, aggregate='AGGREGATE_CAUSE=audit-coverage missing=1 captured=7'):
        return line + '\n' + aggregate + '\n'

    def _lower_stderr(self, ack=LOWER_ACK):
        return 'AUDIT_COVERAGE_ACK_REQUIRED=--audit-coverage-ack=' + ack + '\n'

    def test_lower_assurance_candidate_is_parsed_exactly(self):
        line = ('LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE reasons=ptrace-attribution-unproven '
                'missing=1 lexical=0 ptrace=unproven evidence_version=1.0.24 captured=7')
        record = runner.lower_assurance_record(1, self._lower_output(line),
                                               self._lower_stderr())
        self.assertEqual(record['aggregate_cause'], 'audit-coverage')
        self.assertEqual(record['reasons'], ['ptrace-attribution-unproven'])
        self.assertEqual((record['missing'], record['lexical'], record['captured']), (1, 0, 7))
        self.assertEqual(record['ptrace'], 'unproven')
        self.assertEqual(record['evidence_version'], '1.0.24')
        self.assertTrue(record['ack_required'])
        self.assertEqual(record['ack_sha256'], hashlib.sha256(LOWER_ACK.encode()).hexdigest())

    def test_real_verifier_uuid_and_peer_path_ack_parse_end_to_end(self):
        def remove_peer_cwd_record(state):
            verifier_test.retarget_lexical(state)
            target = next(row for row in state['confined']['results']
                          if row['id'] == 'peer:production:2101:cwd/')
            rows, _ = verifier_test.verifier.parse_audit(state['audit'])
            matches = [row for row in rows if target['t0'] <= row['_ts_ns'] <= target['t1']]
            self.assertEqual(len(matches), 1)
            serial = matches[0]['_serial'][2]
            kept = []
            removed = 0
            for raw in state['audit'].splitlines():
                message = json.loads(raw)['MESSAGE']
                if f':{serial})' in message:
                    removed += 1
                else:
                    kept.append(raw)
            self.assertEqual(removed, 1)
            state['audit'] = '\n'.join(kept)

        state = verifier_test._state_for('wpcaregrid-nginx')
        remove_peer_cwd_record(state)
        meta = verifier_test.capture_meta('wpcaregrid-nginx', state['audit'], state['confined'])
        rc, stdout, stderr = verifier_test.run_cli(state, meta=meta)
        self.assertEqual(rc, 1)
        self.assertIn('LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE', stdout)
        self.assertRegex(stderr, r':0123abcd-0000-4000-8000-0000000000aa:post:')
        self.assertIn('peer:production:2101:cwd/', stderr)
        record = runner.lower_assurance_record(rc, stdout, stderr)
        self.assertIsNotNone(record)
        self.assertIn('lexical-symlink-binding', record['reasons'])
        self.assertIn('peer:production:2101:cwd/',
                      next(line for line in stderr.splitlines()
                           if line.startswith(runner.LOWER_ASSURANCE_ACK_REQUIRED)))

    def test_waiver_ack_accepts_raw_uuid_and_slash_identifiers(self):
        payload = ('a' * 64 + ':0123abcd-0000-4000-8000-0000000000aa:post:wpcaregrid-nginx:'
                   + 'c' * 64 + ':wpcaregrid-nginx:root_path/root/,public-staging-next')
        self.assertEqual(runner.ack_payload_from_stderr(
            'OWNER_NGINX_WAIVER_REQUIRED=--owner-nginx-waiver=' + payload + '\n'), payload)
        for bad_boot in ('z123abcd-0000-4000-8000-0000000000aa', '0123abcd-0000-4000-8000-0000000000a'):
            invalid = payload.replace('0123abcd-0000-4000-8000-0000000000aa', bad_boot)
            self.assertIsNone(runner.ack_payload_from_stderr(
                'OWNER_NGINX_WAIVER_REQUIRED=--owner-nginx-waiver=' + invalid + '\n'))

    def test_lower_assurance_lexical_and_prior_causes_are_parsed(self):
        lexical = ('LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE reasons=lexical-symlink-binding '
                   'missing=0 lexical=1 ptrace=consistent evidence_version=1.0.24 captured=9')
        record = runner.lower_assurance_record(
            1, self._lower_output(lexical, 'AGGREGATE_CAUSE=lexical-symlink-binding missing=0 captured=9'),
            self._lower_stderr())
        self.assertEqual(record['aggregate_cause'], 'lexical-symlink-binding')
        self.assertEqual(record['lexical'], 1)
        prior = ('LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE reasons=prior-package-version '
                 'missing=0 lexical=0 ptrace=consistent evidence_version=1.0.23 captured=4')
        record = runner.lower_assurance_record(
            1, self._lower_output(prior, 'AGGREGATE_CAUSE=prior-package-version missing=0 captured=4'),
            self._lower_stderr())
        self.assertEqual(record['aggregate_cause'], 'prior-package-version')
        self.assertEqual(record['evidence_version'], '1.0.23')

    def test_lower_assurance_refuses_every_near_miss(self):
        line = ('LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE reasons=ptrace-attribution-unproven '
                'missing=1 lexical=0 ptrace=unproven evidence_version=1.0.24 captured=7')
        good_out = self._lower_output(line)
        good_err = self._lower_stderr()
        # Wrong return codes: only the verifier's explicit rc=1 candidate is lower assurance.
        for rc in (0, 2, 3, 4, 5, 6, 255):
            self.assertIsNone(runner.lower_assurance_record(rc, good_out, good_err), rc)
        # Missing/duplicate candidate line, missing/duplicate aggregate line.
        self.assertIsNone(runner.lower_assurance_record(1, 'PASS x\nAGGREGATE_CAUSE=audit-coverage missing=1 captured=7\n', good_err))
        self.assertIsNone(runner.lower_assurance_record(1, good_out + line + '\n', good_err))
        self.assertIsNone(runner.lower_assurance_record(1, line + '\n', good_err))
        self.assertIsNone(runner.lower_assurance_record(
            1, good_out + 'AGGREGATE_CAUSE=lexical-symlink-binding missing=0 captured=9\n', good_err))
        # Unknown/duplicate reason, unknown cause.
        for reasons in ('unknown-reason', 'ptrace-attribution-unproven,ptrace-attribution-unproven'):
            bad = line.replace('ptrace-attribution-unproven', reasons)
            self.assertIsNone(runner.lower_assurance_record(1, self._lower_output(bad), good_err), reasons)
        bad = line.replace('reasons=ptrace-attribution-unproven', 'reasons=')
        self.assertIsNone(runner.lower_assurance_record(1, self._lower_output(bad), good_err))
        # Count, state and cause consistency mismatches.
        cases = (
            (line, 'AGGREGATE_CAUSE=audit-coverage missing=2 captured=7'),
            (line, 'AGGREGATE_CAUSE=audit-coverage missing=1 captured=8'),
            (line, 'AGGREGATE_CAUSE=lexical-symlink-binding missing=1 captured=7'),
            (line, 'AGGREGATE_CAUSE=not-a-cause missing=1 captured=7'),
            (line.replace('missing=1 lexical=0', 'missing=0 lexical=0'),
             'AGGREGATE_CAUSE=lexical-symlink-binding missing=0 captured=7'),
            (line.replace('ptrace=unproven', 'ptrace=consistent'), None),
            (line.replace('lexical=0', 'lexical=2'), None),
        )
        for candidate, aggregate in cases:
            output = self._lower_output(candidate, aggregate) if aggregate else self._lower_output(candidate)
            self.assertIsNone(runner.lower_assurance_record(1, output, good_err), (candidate, aggregate))
        # Missing, duplicate and malformed acknowledgment payloads.
        self.assertIsNone(runner.lower_assurance_record(1, good_out, ''))
        self.assertIsNone(runner.lower_assurance_record(1, good_out, good_err + good_err))
        self.assertIsNone(runner.lower_assurance_record(1, good_out, self._lower_stderr('bad')))

    def test_summary_reports_exact_causes_and_never_a_pass(self):
        none = runner.summarize_audit_coverage(strict_results())
        self.assertEqual(none, {'status': 'none', 'aggregate_causes': [], 'reasons': [],
                                'profiles': []})
        results = mixed_lower_results()
        summary = runner.summarize_audit_coverage(results)
        self.assertEqual(summary['status'], 'hold')
        self.assertEqual(summary['aggregate_causes'], ['audit-coverage'])
        self.assertEqual(summary['reasons'], ['ptrace-attribution-unproven'])
        self.assertEqual(summary['profiles'], ['wpcaregrid-nginx'])

    def test_lower_assurance_is_a_hold_and_never_cleanup_eligible(self):
        results = lower_results()
        for item in results:
            self.assertEqual(item['status'], 'HOLD')
            self.assertEqual(item['verifier_rc'], 1)
            self.assertEqual(item['failure_code'], 'audit-coverage')
        self.assertFalse(runner.gate_passes(results))
        self.assertFalse(runner.cleanup_is_eligible(results, 'audit-coverage'))
        mixed = mixed_lower_results()
        self.assertFalse(runner.gate_passes(mixed))
        self.assertFalse(runner.cleanup_is_eligible(mixed, 'audit-coverage'))
        # Even a malformed row that claims PASS cannot pass while it carries the record.
        forged = strict_results()
        forged[0]['lower_assurance'] = lower_record()
        self.assertFalse(runner.gate_passes(forged))

    def test_collect_continues_past_lower_assurance_but_not_a_hard_hold(self):
        statuses = [
            ('wpcaregrid-nginx', 'HOLD', 1, 'audit-coverage', lower_record()),
            ('wpcaregrid-php-fpm-production', 'PASS', 0, 'none', None),
            ('wpcaregrid-php-cli-production-build', 'PASS', 0, 'none', None),
            ('wpcaregrid-php-cli-production-deploy', 'PASS', 0, 'none', None),
        ]

        def fake_profile_run(name, *_args, **_kwargs):
            row = statuses.pop(0)
            return profile_result(row[0], row[1], row[2], row[3], lower=row[4])

        with patch.object(runner, 'profile_run', side_effect=fake_profile_run):
            results, failed = runner.collect_profile_results('', {}, None, 'boot', Path('/tmp'))
        self.assertEqual(failed, 'audit-coverage')
        self.assertEqual([r['status'] for r in results], ['HOLD', 'PASS', 'PASS', 'PASS'])
        self.assertFalse(runner.cleanup_is_eligible(results, failed))

        statuses = [
            ('wpcaregrid-nginx', 'HOLD', 1, 'audit-coverage', lower_record()),
            ('wpcaregrid-php-fpm-production', 'HOLD', -1, 'preflight', None),
        ]

        def fake_hold(name, *_args, **_kwargs):
            row = statuses.pop(0)
            return profile_result(row[0], row[1], row[2], row[3], lower=row[4])

        with patch.object(runner, 'profile_run', side_effect=fake_hold):
            results, failed = runner.collect_profile_results('', {}, None, 'boot', Path('/tmp'))
        self.assertEqual(failed, 'preflight')
        self.assertEqual(len(results), 2)
        self.assertFalse(runner.cleanup_is_eligible(results, failed))

        # A lexical-only run reports its exact cause rather than the audit-coverage family.
        statuses = [(name, 'HOLD', 1, 'lexical-symlink-binding',
                     lower_record(cause='lexical-symlink-binding', reasons=('lexical-symlink-binding',),
                                  missing=0, lexical=1, ptrace='consistent'))
                    for name in runner.PROFILES]

        def fake_lexical(name, *_args, **_kwargs):
            row = statuses.pop(0)
            return profile_result(row[0], row[1], row[2], row[3], lower=row[4])

        with patch.object(runner, 'profile_run', side_effect=fake_lexical):
            results, failed = runner.collect_profile_results('', {}, None, 'boot', Path('/tmp'))
        self.assertEqual(failed, 'lexical-symlink-binding')
        self.assertFalse(runner.gate_passes(results))

    def test_runner_records_lower_assurance_without_supplying_the_acknowledgment(self):
        source = (BUNDLE / 'acceptance-post.py').read_text()
        for marker in ("lower_assurance_record(vp.returncode,stdout_text,stderr_text)",
                       "result['failure_code']=lower['aggregate_cause']",
                       "result['lower_assurance']=lower", "-lower-assurance.json",
                       "os.chmod(record_path,0o600)", "'audit_coverage':audit_coverage",
                       "summarize_audit_coverage(results)", "audit-coverage-record",
                       "LOWER_ASSURANCE_MARKER in stdout_text",
                       "LOWER_ASSURANCE_ACK_REQUIRED in stderr_text"):
            self.assertIn(marker, source)
        # The runner must never pass the acknowledgment to the verifier.
        self.assertNotIn("'--audit-coverage-ack=", source)
        self.assertNotIn('"--audit-coverage-ack=', source)
        verifier_argv_source = source[source.index('def verifier_argv'):
                                      source.index('def nginx_owner_waiver')]
        self.assertNotIn('audit-coverage-ack', verifier_argv_source)
        # Only the Nginx waiver acknowledgment may be appended to the verifier argv.
        self.assertIn('argv.append(WAIVER_ACK_PREFIX + ack)', verifier_argv_source)
        # The lower-assurance branch runs before the Nginx waiver branch and returns a HOLD.
        profile_source = source[source.index('def profile_run'):source.index('def collect_profile_results')]
        self.assertLess(profile_source.index('lower_assurance_record('),
                        profile_source.index('nginx_owner_waiver('))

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
        for value in ('', 'unknown', None):
            self.assertIn('machine-id-pin',
                          runner.waiver_pin_problems('wpcaregrid-nginx', 1,
                                                     observation(machine_id_sha256=value)))
            self.assertIn('profile-state-pin',
                          runner.waiver_pin_problems('wpcaregrid-nginx', 1,
                                                     observation(loaded_state=value)))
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
        with tempfile.TemporaryDirectory(prefix='wpcg-1024-waiver-') as temp:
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

    def test_waiver_refuses_any_pin_mismatch_without_reinvoking_the_verifier(self):
        for override in (dict(hostname='other'), dict(machine_id_sha256='0' * 64),
                         dict(profile_source_sha256='0' * 64), dict(loaded_state='complain')):
            with tempfile.TemporaryDirectory(prefix='wpcg-1024-waiver-') as temp:
                evidence = self._evidence(temp)
                with patch.object(runner, 'run', side_effect=AssertionError('must not re-invoke')):
                    decision = runner.nginx_owner_waiver('wpcaregrid-nginx', 1, evidence,
                                                         observation=observation(**override))
                self.assertFalse(decision['applied'])
                self.assertTrue(decision['problems'])

    def test_waiver_refuses_a_non_candidate_or_missing_payload(self):
        with tempfile.TemporaryDirectory(prefix='wpcg-1024-waiver-') as temp:
            evidence = self._evidence(temp, stdout='PASS production-code\n')
            with patch.object(runner, 'run', side_effect=AssertionError('must not re-invoke')):
                decision = runner.nginx_owner_waiver('wpcaregrid-nginx', 1, evidence,
                                                     observation=observation())
            self.assertFalse(decision['applied'])
            self.assertIn('candidate-output', decision['problems'])
        with tempfile.TemporaryDirectory(prefix='wpcg-1024-waiver-') as temp:
            evidence = self._evidence(temp, stderr='nothing here\n')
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
            with tempfile.TemporaryDirectory(prefix='wpcg-1024-waiver-') as temp:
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

    def test_gate_and_cleanup_reject_everything_else(self):
        strict = strict_results()
        self.assertFalse(runner.gate_passes(strict[:3]))
        duplicate = [dict(strict[0]) for _ in runner.PROFILES]
        self.assertFalse(runner.gate_passes(duplicate))
        wrong = strict_results()
        wrong[1] = profile_result('wpcaregrid-php-fpm-production', 'OWNER_NGINX_WAIVER', 6, 'none',
                                  waiver_record())
        self.assertFalse(runner.gate_passes(wrong))
        two = waived_results()
        two[1] = profile_result('wpcaregrid-php-fpm-production', 'OWNER_NGINX_WAIVER', 6, 'none',
                                waiver_record())
        self.assertFalse(runner.gate_passes(two))
        for status, rc, code in (('UNPROVEN', 3, 'owner-ack-required'),
                                 ('RELAXED_AUDIT_CANDIDATE', 4, 'relaxed-audit-ack-required'),
                                 ('HOLD', -1, 'backup')):
            results = waived_results()
            results[1] = profile_result('wpcaregrid-php-fpm-production', status, rc, code)
            self.assertFalse(runner.gate_passes(results), status)
            self.assertFalse(runner.cleanup_is_eligible(results, ''), status)
        self.assertFalse(runner.cleanup_is_eligible(waived_results(), 'relaxed-audit-ack-required'))

    def test_report_carries_the_machine_readable_annotations(self):
        source = (BUNDLE / 'acceptance-post.py').read_text()
        for marker in ("'gate_result':gate_result", "'owner_nginx_waiver':bool(waived)",
                       "'waived_profiles':waived", "'strict_pass_profiles':strict",
                       "'audit_coverage':audit_coverage", "gate_result='PASS_WITH_OWNER_NGINX_WAIVER'",
                       "result['status']='OWNER_NGINX_WAIVER'", "result['verifier_rc']=6",
                       "nginx-owner-waiver.json", "'audit_coverage':{'status':'none'"):
            self.assertIn(marker, source)
        self.assertIn('report_gate_defaults()', source)
        self.assertIn("waiver['problems']=['waiver-evidence']", source)

    # ---- bridge report schema -------------------------------------------------------------
    def test_bridge_accepts_strict_waived_and_lower_assurance_reports(self):
        def parsed(report):
            return bridge._parse_report(
                b'__WPCG_ONESHOT_REPORT__:' + json.dumps(report).encode() + b'\n')

        self.assertIsNotNone(parsed(acceptance_report(strict_results())))
        waived = parsed(acceptance_report(waived_results(),
                                          gate_result='PASS_WITH_OWNER_NGINX_WAIVER'))
        self.assertIsNotNone(waived)
        self.assertEqual(waived['gate_result'], 'PASS_WITH_OWNER_NGINX_WAIVER')
        self.assertEqual(waived['audit_coverage']['status'], 'none')
        lower = parsed(acceptance_report(mixed_lower_results(), gate_result='HOLD',
                                         overall_pass=False, rc=1,
                                         failure_code='audit-coverage'))
        self.assertIsNotNone(lower)
        self.assertEqual(lower['gate_result'], 'HOLD')
        self.assertEqual(lower['audit_coverage']['status'], 'hold')
        self.assertEqual(lower['audit_coverage']['profiles'], ['wpcaregrid-nginx'])
        self.assertEqual(lower['profile_results'][0]['failure_code'], 'audit-coverage')
        all_lower = parsed(acceptance_report(lower_results(), gate_result='HOLD',
                                            overall_pass=False, rc=1,
                                            failure_code='audit-coverage'))
        self.assertIsNotNone(all_lower)
        self.assertEqual(all_lower['audit_coverage']['profiles'], runner.PROFILES)

    def test_bridge_rejects_false_pass_preconditions_and_duplicate_profiles(self):
        def rejected(report):
            captured = b'__WPCG_ONESHOT_REPORT__:' + json.dumps(report).encode() + b'\n'
            return bridge._parse_report(captured) is None

        base = acceptance_report(strict_results())
        self.assertFalse(rejected(base))
        for field in ('package_pin_ok', 'fixture_pre_match', 'host_preflight_ok',
                      'permission_report_ok', 'fixture_empty', 'sibling_socket_absent'):
            candidate = json.loads(json.dumps(base))
            candidate[field] = False
            self.assertTrue(rejected(candidate), field)
        for field in ('sibling_cleanup_ok', 'probe_unloaded', 'original_exec_check'):
            candidate = json.loads(json.dumps(base))
            candidate['profile_results'][0][field] = False
            self.assertTrue(rejected(candidate), field)
        bad_rc = json.loads(json.dumps(base))
        bad_rc['profile_results'][0]['baseline_rc'] = 1
        self.assertTrue(rejected(bad_rc), 'baseline rc')
        duplicate = json.loads(json.dumps(base))
        duplicate['profile_results'] = [dict(duplicate['profile_results'][0]) for _ in runner.PROFILES]
        duplicate['strict_pass_profiles'] = [runner.PROFILES[0]] * 4
        self.assertTrue(rejected(duplicate), 'duplicate profiles')
        waived_duplicate = acceptance_report(waived_results(),
                                             gate_result='PASS_WITH_OWNER_NGINX_WAIVER')
        waived_duplicate['profile_results'][1] = dict(waived_duplicate['profile_results'][0])
        self.assertTrue(rejected(waived_duplicate), 'waiver with duplicate profile')

    def test_bridge_rejects_mislabelled_lower_assurance(self):
        def rejected(report):
            return bridge._parse_report(
                b'__WPCG_ONESHOT_REPORT__:' + json.dumps(report).encode() + b'\n') is None

        base = acceptance_report(mixed_lower_results(), gate_result='HOLD', overall_pass=False,
                                 rc=1, failure_code='audit-coverage')
        self.assertFalse(rejected(base))

        def with_row(mutate):
            candidate = json.loads(json.dumps(base))
            mutate(candidate['profile_results'][0])
            return candidate

        mutations = [
            # A lower-assurance record can never be a PASS or any other status.
            with_row(lambda row: row.update(status='PASS')),
            # ... or carry another verifier return code.
            with_row(lambda row: row.update(verifier_rc=3)),
            # ... or a different failure code than its exact aggregate cause.
            with_row(lambda row: row.update(failure_code='verifier')),
            # ... or an owner waiver annotation.
            with_row(lambda row: row.update(owner_waiver=waiver_record())),
            # Unknown cause, unknown reason, unsorted reasons.
            with_row(lambda row: row['lower_assurance'].update(aggregate_cause='verifier')),
            with_row(lambda row: row['lower_assurance'].update(reasons=['unknown'])),
            # ptrace/lexical/state and count inconsistencies.
            with_row(lambda row: row['lower_assurance'].update(ptrace='consistent')),
            with_row(lambda row: row['lower_assurance'].update(lexical=2)),
            with_row(lambda row: row['lower_assurance'].update(missing=0)),
            with_row(lambda row: row['lower_assurance'].update(captured=-1)),
            with_row(lambda row: row['lower_assurance'].update(ack_required=False)),
            with_row(lambda row: row['lower_assurance'].update(ack_sha256='')),
            # Extra annotation key.
            with_row(lambda row: row['lower_assurance'].update(extra=True)),
        ]
        for candidate in mutations:
            self.assertTrue(rejected(candidate), candidate)

        top_mutations = [
            lambda r: r.update(audit_coverage={'status': 'none', 'aggregate_causes': [],
                                               'reasons': [], 'profiles': []}),
            lambda r: r['audit_coverage'].update(aggregate_causes=['lexical-symlink-binding']),
            lambda r: r['audit_coverage'].update(reasons=['lexical-symlink-binding']),
            lambda r: r['audit_coverage'].update(profiles=[]),
            lambda r: r['audit_coverage'].update(extra=1),
            lambda r: r.update(overall_pass=True, rc=0, failure_code='none'),
            lambda r: r.update(gate_result='PASS'),
            lambda r: r.update(lower_assurance_profiles=[]),
        ]
        for mutate in top_mutations:
            candidate = json.loads(json.dumps(base))
            mutate(candidate)
            self.assertTrue(rejected(candidate), candidate)

    def test_bridge_accepts_a_hard_hold_that_carries_the_aggregate_cause_token(self):
        # A hard failure may report failure_code=audit-coverage; without a real lower-assurance
        # record the audit_coverage summary must stay `none` (never a lower-assurance HOLD).
        results = [profile_result('wpcaregrid-nginx', 'HOLD', -1, 'audit-coverage')]
        report = acceptance_report(results, gate_result='HOLD', overall_pass=False, rc=1,
                                   failure_code='audit-coverage')
        parsed = bridge._parse_report(
            b'__WPCG_ONESHOT_REPORT__:' + json.dumps(report).encode() + b'\n')
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed['audit_coverage']['status'], 'none')
        self.assertEqual(parsed['profile_results'][0]['lower_assurance'], None)

    def test_bridge_preserves_a_later_hold_after_nginx_waiver(self):
        results = [profile_result('wpcaregrid-nginx', 'OWNER_NGINX_WAIVER', 6, 'none', waiver_record()),
                   profile_result('wpcaregrid-php-fpm-production', 'HOLD', -1, 'preflight')]
        report = acceptance_report(results, gate_result='HOLD', overall_pass=False, rc=1,
                                   failure_code='preflight')
        parsed = bridge._parse_report(
            b'__WPCG_ONESHOT_REPORT__:' + json.dumps(report).encode() + b'\n')
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed['gate_result'], 'HOLD')
        self.assertEqual(parsed['waived_profiles'], ['wpcaregrid-nginx'])
        self.assertEqual(parsed['audit_coverage']['status'], 'none')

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
        self.assertEqual(parsed['audit_coverage']['status'], 'none')
        self.assertEqual(parsed['waived_profiles'], [])

    def test_bridge_schema_declares_the_new_fields(self):
        source = (BUNDLE / 'one_shot_bridge.py').read_text()
        for marker in ('"audit_coverage": dict', '"lower_assurance"', 'lower_names',
                       'lower_causes', 'lower_reasons'):
            self.assertIn(marker, source)


if __name__ == '__main__':
    unittest.main(verbosity=2)
