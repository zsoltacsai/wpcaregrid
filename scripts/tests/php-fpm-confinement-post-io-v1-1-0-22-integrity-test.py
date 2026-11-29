#!/usr/bin/env python3
"""Offline integrity and contract tests for the pinned 1.0.22 post runner bundle:
relaxed-audit mapping, bounded sender self-repair, and collect-all preflight diagnostics."""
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
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / 'deploy/php-fpm-confinement/1.0.22'
BUNDLE = ROOT / 'deploy/php-fpm-confinement/orchestrators/1.0.22-post-io-v1'
STAGE = ROOT / 'deploy/php-fpm-confinement/permission-normalize/1.0.22'
spec = importlib.util.spec_from_file_location('gate2_1022_runner_integrity', BUNDLE / 'acceptance-post.py')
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


class Gate222RunnerIntegrityTests(unittest.TestCase):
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
        self.assertEqual(json.loads((PKG / 'binding.json').read_text())['package_version'], '1.0.22')

    def test_pin_record_matches_runner_package_and_permission_stage(self):
        record = json.loads((BUNDLE / 'PINNED_INPUTS.json').read_text())
        stage = json.loads((STAGE / 'pins.json').read_text())
        self.assertEqual(record['acceptance_package_version'], '1.0.22')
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
        self.assertIn('/usr/local/libexec/wpcaregrid-php-fpm-harness/1.0.22/fd-sender.py',
                      (BUNDLE / 'acceptance-post.py').read_text())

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
        report = valid_report()
        tree = runner.git_tree_oid(BUNDLE)
        sums = hashlib.sha256((BUNDLE / 'SHA256SUMS').read_bytes()).hexdigest()
        package_files = runner._expected_package_files()
        self.assertEqual(runner.permission_report_problems(report, tree, sums, package_files), [])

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
            lambda r: r['repaired'].update(package=[{'path': 'unlisted-dir', 'from': '0700', 'to': '0755'}]),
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

    def test_aggregate_failure_code_is_strict_and_bounded(self):
        self.assertEqual(runner.aggregate_failure_code(
            'PASS x\nFAIL audit-coverage: one\nAGGREGATE_CAUSE=audit-coverage missing=34 captured=7\n'), 'audit-coverage')
        self.assertEqual(runner.aggregate_failure_code('AGGREGATE_CAUSE=../../etc/passwd'), 'verifier')
        self.assertEqual(runner.aggregate_failure_code('FAIL verifier'), 'verifier')

    def test_capture_sidecar_uses_the_pinned_verifier_coverage_summary(self):
        verifier_spec = importlib.util.spec_from_file_location(
            'gate2_1022_sidecar_verifier', PKG / 'acceptance/verify-acceptance.py')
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
            text, sha, boot, 'wpcaregrid-nginx', '1.0.22', start // 1_000_000_000 - 1,
            end // 1_000_000_000 + 2, end + 1, 0, start, end, verifier)
        self.assertEqual(meta['summary']['loss_marker_count'], 1)
        self.assertIn('record-loss marker', ' '.join(problems))
        self.assertFalse(meta['complete'])
        self.assertTrue(meta['reason_codes'])

    def test_runner_report_schema_includes_preflight_findings(self):
        source = (BUNDLE / 'acceptance-post.py').read_text()
        bridge = (BUNDLE / 'one_shot_bridge.py').read_text()
        self.assertIn("'preflight_findings':list(PREFLIGHT_FINDINGS)", source)
        self.assertIn('"preflight_findings": list', bridge)
        self.assertIn('RELAXED_AUDIT_CANDIDATE', bridge)

    # ---- bounded, idempotent sender self-repair --------------------------------------------
    def test_sender_self_repair_installs_exact_pinned_bytes_when_missing(self):
        with tempfile.TemporaryDirectory(prefix='wpcg-1022-sender-') as temp:
            runner.PKG = PKG
            runner.SENDER = Path(temp) / 'fd-sender.py'
            with patch.object(runner, '_ensure_sender_parent', return_value=None):
                repaired = {'sender': []}
                runner._repair_sender_harness(repaired, allow_nonroot=True)
            self.assertEqual(len(repaired['sender']), 1)
            self.assertEqual(repaired['sender'][0]['action'], 'installed')
            self.assertTrue(runner.SENDER.is_file())
            self.assertEqual(stat.S_IMODE(os.lstat(runner.SENDER).st_mode), 0o644)
            self.assertEqual(os.lstat(runner.SENDER).st_nlink, 1)
            self.assertEqual(hashlib.sha256(runner.SENDER.read_bytes()).hexdigest(), runner.EXPECTED['sender'])

    def test_sender_self_repair_never_rewrites_wrong_content(self):
        with tempfile.TemporaryDirectory(prefix='wpcg-1022-sender-') as temp:
            runner.PKG = PKG
            runner.SENDER = Path(temp) / 'fd-sender.py'
            runner.SENDER.write_text('# tampered sender\n')
            with patch.object(runner, '_ensure_sender_parent', return_value=None):
                with self.assertRaises(runner.Hold) as caught:
                    runner._repair_sender_harness({'sender': []}, allow_nonroot=True)
                self.assertEqual(caught.exception.code, 'sender-pin')
            self.assertEqual(runner.SENDER.read_text(), '# tampered sender\n')

    def test_sender_self_repair_corrects_mode_only_drift(self):
        with tempfile.TemporaryDirectory(prefix='wpcg-1022-sender-') as temp:
            runner.PKG = PKG
            runner.SENDER = Path(temp) / 'fd-sender.py'
            runner.SENDER.write_bytes((PKG / 'acceptance' / 'fd-sender.py').read_bytes())
            os.chmod(runner.SENDER, 0o600)
            with patch.object(runner, '_ensure_sender_parent', return_value=None):
                repaired = {'sender': []}
                runner._repair_sender_harness(repaired, allow_nonroot=True)
            self.assertEqual(len(repaired['sender']), 1)
            self.assertEqual(repaired['sender'][0]['action'], 'mode-corrected')
            self.assertEqual(stat.S_IMODE(os.lstat(runner.SENDER).st_mode), 0o644)

    def test_sender_self_repair_is_idempotent(self):
        with tempfile.TemporaryDirectory(prefix='wpcg-1022-sender-') as temp:
            runner.PKG = PKG
            runner.SENDER = Path(temp) / 'fd-sender.py'
            runner.SENDER.write_bytes((PKG / 'acceptance' / 'fd-sender.py').read_bytes())
            os.chmod(runner.SENDER, 0o644)
            with patch.object(runner, '_ensure_sender_parent', return_value=None):
                repaired = {'sender': []}
                runner._repair_sender_harness(repaired, allow_nonroot=True)
            self.assertEqual(repaired['sender'], [])

    def test_existing_sender_repairs_stale_version_directory(self):
        with tempfile.TemporaryDirectory(prefix='wpcg-1022-stale-parent-') as temp:
            parent = Path(temp) / 'harness' / '1.0.22'
            parent.mkdir(parents=True, mode=0o755)
            os.chmod(parent, 0o700)
            runner.PKG = PKG
            runner.SENDER = parent / 'fd-sender.py'
            runner.SENDER.write_bytes((PKG / 'acceptance' / 'fd-sender.py').read_bytes())
            os.chmod(runner.SENDER, 0o644)
            def normalize_parent():
                os.chmod(parent, 0o755)
                return '0700'
            with patch.object(runner, '_ensure_sender_parent', side_effect=normalize_parent):
                repaired = {'sender': []}
                runner._repair_sender_harness(repaired, allow_nonroot=True)
            self.assertEqual(stat.S_IMODE(os.stat(parent).st_mode), 0o755)
            self.assertIn({'path': str(parent), 'action': 'directory-mode-corrected',
                           'from': '0700', 'to': '0755'}, repaired['sender'])
            self.assertEqual(stat.S_IMODE(os.stat(runner.SENDER).st_mode), 0o644)

    def test_sender_parent_is_traversable_under_restrictive_umask(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory(prefix='wpcg-1022-parent-') as temp:
            parent = Path(temp) / 'harness' / '1.0.22'
            parent.parent.mkdir()
            runner.SENDER = parent / 'fd-sender.py'
            directory_type = stat.S_IFDIR
            before = SimpleNamespace(st_mode=directory_type | 0o700, st_uid=0, st_gid=0,
                                     st_dev=1, st_ino=2)
            after = SimpleNamespace(st_mode=directory_type | 0o755, st_uid=0, st_gid=0,
                                    st_dev=1, st_ino=2)
            original_umask = os.umask(0o077)
            try:
                with patch.object(runner.os, 'lstat', return_value=SimpleNamespace(
                        st_mode=directory_type | 0o755, st_uid=0, st_gid=0)), \
                     patch.object(runner.os, 'fstat', side_effect=[before, after]):
                    runner._ensure_sender_parent()
            finally:
                os.umask(original_umask)
            self.assertEqual(stat.S_IMODE(os.stat(parent).st_mode), 0o755)

    # ---- collect-all preflight diagnostics -------------------------------------------------
    def test_preflight_accumulates_independent_findings(self):
        runner.PKG = PKG
        matrix = json.loads((PKG / 'acceptance/matrix.json').read_text())
        with tempfile.TemporaryDirectory(prefix='wpcg-1022-pf-') as temp:
            evidence = Path(temp)
            completed = subprocess.CompletedProcess(['x'], 0, b'', b'')
            with patch.object(runner, 'installed_apparmor_sources_match', return_value=False), \
                 patch.object(runner, 'systemd_append_io_supported', return_value=False), \
                 patch.object(runner, 'system_manager_is_unconfined', return_value=False), \
                 patch.object(runner, 'command_ok', return_value=3), \
                 patch.object(runner, 'validate_route_closure_evidence',
                              side_effect=runner.Hold('route-closure-evidence')), \
                 patch.object(runner, 'run', return_value=completed), \
                 patch.object(runner.subprocess, 'run', return_value=completed):
                with self.assertRaises(runner.Hold) as caught:
                    runner.service_preflight(matrix, evidence)
            self.assertEqual(caught.exception.code, 'preflight')
            codes = {f['code'] for f in runner.PREFLIGHT_FINDINGS}
            # One error must not suppress the others.
            self.assertIn('installed-apparmor-sources', codes)
            self.assertIn('systemd-append-output', codes)
            self.assertIn('system-manager-apparmor-label', codes)
            self.assertIn('service-state', codes)
            self.assertIn('route-closure-evidence', codes)
            # Every finding is execution-blocking and redacted.
            for f in runner.PREFLIGHT_FINDINGS:
                self.assertTrue(f['blocking'])
                self.assertLessEqual(len(f['detail']), 160)
            # The redacted finding set is written to evidence.
            self.assertTrue((evidence / 'preflight-findings.json').exists())

    def test_relaxed_candidate_mapping_and_cleanup_gate(self):
        source = (BUNDLE / 'acceptance-post.py').read_text()
        # rc=4 maps to an explicit RELAXED_AUDIT_CANDIDATE, not PASS and not a hard HOLD.
        self.assertIn("if vp.returncode==4:", source)
        self.assertIn("result['status']='RELAXED_AUDIT_CANDIDATE'", source)
        self.assertIn("result['failure_code']='relaxed-audit-ack-required'", source)
        # Continue past unproven and relaxed candidates only.
        self.assertIn("if item['status']=='RELAXED_AUDIT_CANDIDATE':", source)
        self.assertIn("relaxed_seen=True", source)
        self.assertIn("failed='relaxed-audit-ack-required'", source)
        # Cleanup remains strict-PASS-only; a relaxed candidate is not cleanup-eligible.
        self.assertIn("def cleanup_is_eligible(results, failed):", source)
        self.assertIn("all(item['status']=='PASS' for item in results)", source)

    def test_no_auto_retry_or_evidence_reclassification(self):
        source = (BUNDLE / 'acceptance-post.py').read_text()
        # Bounded repair never retries probes/acceptance and never touches audit evidence.
        self.assertIn('def repair_preflight(evidence):', source)
        self.assertNotIn('retry', source[source.index('def repair_preflight'):source.index('def service_preflight')])
        self.assertIn("raise Hold('sender-pin')", source)


if __name__ == '__main__':
    unittest.main(verbosity=2)
