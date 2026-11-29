#!/usr/bin/env python3
"""Offline integrity and contract tests for the pinned 1.0.21 post runner bundle."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / 'deploy/php-fpm-confinement/1.0.21'
BUNDLE = ROOT / 'deploy/php-fpm-confinement/orchestrators/1.0.21-post-io-v1'
STAGE = ROOT / 'deploy/php-fpm-confinement/permission-normalize/1.0.21'
spec = importlib.util.spec_from_file_location('gate2_1021_runner_integrity', BUNDLE / 'acceptance-post.py')
runner = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = runner
spec.loader.exec_module(runner)


def manifest_rows(root: Path) -> dict:
    declared = {}
    for row in (root / 'SHA256SUMS').read_text(encoding='ascii').splitlines():
        digest, name = row.split('  ', 1)
        assert name not in declared
        declared[name] = digest
    return declared


def valid_report() -> dict:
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


class Gate221RunnerIntegrityTests(unittest.TestCase):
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
        self.assertEqual(json.loads((PKG / 'binding.json').read_text())['package_version'], '1.0.21')

    def test_pin_record_matches_runner_package_and_permission_stage(self):
        record = json.loads((BUNDLE / 'PINNED_INPUTS.json').read_text())
        stage = json.loads((STAGE / 'pins.json').read_text())
        self.assertEqual(record['acceptance_package_version'], '1.0.21')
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
        self.assertEqual(stage['runner']['sha256sums'], hashlib.sha256((BUNDLE / 'SHA256SUMS').read_bytes()).hexdigest())
        self.assertIn('/usr/local/libexec/wpcaregrid-php-fpm-harness/1.0.21/fd-sender.py',
                      (BUNDLE / 'acceptance-post.py').read_text())

    def test_runner_requires_permission_report_before_service_preflight(self):
        source = (BUNDLE / 'acceptance-post.py').read_text()
        self.assertLess(source.index('verify_permission_report(args.permission_report)'),
                        source.index('service_preflight(matrix,evidence)'))
        self.assertIn("if GATE_STATE.get('permission_report_ok') is not True:", source)
        runner.GATE_STATE['permission_report_ok'] = False
        with self.assertRaises(runner.Hold) as caught:
            runner.service_preflight({}, Path('/nonexistent'))
        self.assertEqual(caught.exception.code, 'permission-normalize')

    def test_permission_report_binds_both_trees_and_rejects_mutations(self):
        runner.PKG = PKG
        report = valid_report()
        tree = runner.git_tree_oid(BUNDLE)
        sums = hashlib.sha256((BUNDLE / 'SHA256SUMS').read_bytes()).hexdigest()
        package_files = runner._expected_package_files()
        self.assertEqual(runner.permission_report_problems(report, tree, sums, package_files), [])

        # The permission stage reports directory-mode repairs as well as files.
        # The runner must accept only directory paths and modes pinned by 1.0.21.
        directory_repairs = json.loads(json.dumps(report))
        directory_repairs['repaired']['package'] = [
            {'path': '', 'from': '2755', 'to': '0755'},
            {'path': 'acceptance', 'from': '0700', 'to': '0755'},
        ]
        directory_repairs['repaired']['runner'] = [
            {'path': '', 'from': '0700', 'to': '0755'},
        ]
        self.assertEqual(runner.permission_report_problems(
            directory_repairs, tree, sums, package_files), [])

        mutations = [
            lambda r: r.update(content_changed=True),
            lambda r: r.update(ownership_changed=True),
            lambda r: r.update(mode_scope='content-and-mode'),
            lambda r: r['package'].update(tree='0' * 40),
            lambda r: r['package'].update(files_verified=20),
            lambda r: r['runner'].update(tree='0' * 40),
            lambda r: r['runner'].update(sha256sums='0' * 64),
            lambda r: r['repaired'].update(package=[{'path': 'acceptance/probe.py', 'from': '0600', 'to': '0644'}]),
            lambda r: r['repaired'].update(package=[{'path': 'acceptance', 'from': '0700', 'to': '0700'}]),
            lambda r: r['repaired'].update(package=[{'path': 'unlisted-dir', 'from': '0700', 'to': '0755'}]),
            lambda r: r['repaired'].update(package=[{'path': 'acceptance', 'from': '0777', 'to': '0777'}]),
            lambda r: r['repaired'].update(package=[
                {'path': 'acceptance', 'from': '0700', 'to': '0755'},
                {'path': 'acceptance', 'from': '0700', 'to': '0755'},
            ]),
            lambda r: r['repaired'].update(runner=[{'path': '../escape', 'from': '0600', 'to': '0755'}]),
            lambda r: r.update(raw_message='sentinel'),
        ]
        for mutate in mutations:
            candidate = json.loads(json.dumps(report))
            mutate(candidate)
            self.assertNotEqual(runner.permission_report_problems(candidate, tree, sums, package_files), [],
                                candidate)

    def test_capture_requests_both_kernel_and_audit_transports(self):
        argv = runner.audit_journal_argv('boot-id', 10, 20)
        self.assertNotIn('-k', argv)
        self.assertIn('_TRANSPORT=kernel', argv)
        self.assertIn('_TRANSPORT=audit', argv)
        self.assertIn('+', argv)
        source = (BUNDLE / 'acceptance-post.py').read_text()
        self.assertEqual(source.count('run(audit_journal_argv'), 2)
        self.assertNotIn("'/usr/bin/journalctl','-k'", source)

    def test_aggregate_failure_code_is_strict_and_bounded(self):
        self.assertEqual(runner.aggregate_failure_code(
            'PASS x\nFAIL audit-coverage: one\nAGGREGATE_CAUSE=audit-coverage missing=34 captured=7\n'), 'audit-coverage')
        self.assertEqual(runner.aggregate_failure_code('AGGREGATE_CAUSE=../../etc/passwd'), 'verifier')
        self.assertEqual(runner.aggregate_failure_code('AGGREGATE_CAUSE=<script>'), 'verifier')
        self.assertEqual(runner.aggregate_failure_code('FAIL verifier'), 'verifier')

    def test_capture_sidecar_uses_the_pinned_verifier_coverage_summary(self):
        verifier_spec = importlib.util.spec_from_file_location(
            'gate2_1021_sidecar_verifier', PKG / 'acceptance/verify-acceptance.py')
        verifier = importlib.util.module_from_spec(verifier_spec)
        sys.modules[verifier_spec.name] = verifier
        verifier_spec.loader.exec_module(verifier)
        boot = 'a' * 32
        start, end = 10_000_000_000, 12_000_000_000
        denied = json.dumps({'_BOOT_ID': boot, '__REALTIME_TIMESTAMP': '11000000',
                             'MESSAGE': 'audit: type=1400 audit(1.000:001): apparmor="DENIED" '
                                        'operation="open" profile="wpcaregrid-nginx-probe" name="/tmp/x" pid=10'})
        marker = json.dumps({'_BOOT_ID': boot, '__REALTIME_TIMESTAMP': '11000001',
                             'MESSAGE': 'audit: lost 3 records', '_TRANSPORT': 'kernel',
                             'SYSLOG_IDENTIFIER': 'kernel'})
        text = denied + '\n' + marker
        sha = hashlib.sha256(text.encode()).hexdigest()
        meta, problems = runner.audit_capture_meta(
            text, sha, boot, 'wpcaregrid-nginx', '1.0.21', start // 1_000_000_000 - 1,
            end // 1_000_000_000 + 2, end + 1, 0, start, end, verifier)
        self.assertEqual(meta['summary']['loss_marker_count'], 1)
        self.assertIn('record-loss marker', ' '.join(problems))
        self.assertFalse(meta['complete'])
        self.assertTrue(meta['reason_codes'])

    def test_runner_report_schema_includes_permission_state(self):
        source = (BUNDLE / 'acceptance-post.py').read_text()
        bridge = (BUNDLE / 'one_shot_bridge.py').read_text()
        self.assertIn("'permission_report_ok':GATE_STATE['permission_report_ok']", source)
        self.assertIn('"permission_report_ok": bool', bridge)
        self.assertIn('--permission-report', bridge)

    def test_unproven_results_continue_but_do_not_enable_cleanup(self):
        source = (BUNDLE / 'acceptance-post.py').read_text()
        self.assertIn("if item['status']=='UNPROVEN':", source)
        self.assertIn("continue", source[source.index("if item['status']=='UNPROVEN':"):source.index("if item['status']!='PASS':")])
        self.assertIn("def cleanup_is_eligible(results, failed):", source)
        self.assertIn("all(item['status']=='PASS' for item in results)", source)
        self.assertIn("failed='owner-ack-required'", source)

    def test_probe_io_and_runtime_bounds_remain_separate_and_bounded(self):
        source = (BUNDLE / 'acceptance-post.py').read_text()
        start = source.index('def launch_probe(')
        end = source.index('\ndef start_sibling(', start)
        launch = source[start:end]
        self.assertIn("if not system_manager_is_unconfined()", launch)
        self.assertIn("'StandardOutput=append:'+str(out)", launch)
        self.assertIn("'StandardError=append:'+str(err)", launch)
        self.assertIn("'RuntimeMaxSec=75s'", launch)
        self.assertIn("timeout=90", launch)
        self.assertNotIn("'--pipe'", launch)


if __name__ == '__main__':
    unittest.main(verbosity=2)
