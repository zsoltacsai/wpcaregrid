#!/usr/bin/env python3
"""Offline negative contracts and real no-read probe tests. Never live proof."""
import copy
import ctypes
import errno
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
sys.dont_write_bytecode = True
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / 'deploy/php-fpm-confinement/1.0.31'
ACCEPT = PKG / 'acceptance'
sys.path.insert(0, str(ACCEPT))
import composite as c


def plan():
    p = {'contract': c.CONTRACT, 'version': c.VERSION, 'run_id': 'a' * 64,
         'boot_id': 'b' * 32, 'source_sha256': 'c' * 64, 'tree_sha256': 'd' * 64,
         'profile_sha256': 'e' * 64, 'loaded_profile_sha256': 'f' * 64,
         'probe_sha256': '1' * 64, 'start_ns': 100, 'end_ns': 1000,
         'root_master_checks': [], 'masked_roots': ['/etc', '/var']}
    p['plan_sha256'] = c.digest(p)
    return p


def witness(error=0, missing=None):
    ident = {'uids': [33] * 4, 'gids': [33] * 4, 'groups': [33], 'label': 'unconfined',
             'caps': {k: '0000000000000000' for k in ('CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb')}}
    meta = {'objects': [{'path': '/', 'mode': 0o40755, 'uid': 0, 'gid': 0,
                         'acl': 'user::rwx\ngroup::r-x\nother::r-x\n'}],
            'links': [], 'missing': missing, 'alias_scan_complete': True}
    return {'worker': copy.deepcopy(ident), 'pre': copy.deepcopy(meta), 'post': copy.deepcopy(meta),
            'call': {'identity': ident, 'errno': error, 't0': 200, 't1': 300}}


CHECK = {'profile': 'wpcaregrid-nginx', 'path': '/etc/secret', 'access': 'r', 'expect': 'deny'}


def kernel(synthetic=True):
    p = plan()
    return {'binding': c.binding(p), 'synthetic': synthetic, 'profile': CHECK['profile'],
            'label': CHECK['profile'] + ' (enforce)', 'profile_sha256': p['profile_sha256'],
            'loaded_profile_sha256': p['loaded_profile_sha256'], 'root_master': False,
            'uid': 33, 'caps': '0000000000000000', 'fds': [0, 1, 2],
            'path': CHECK['path'], 'access': 'r', 'baseline_errno': 0, 'errno': errno.EACCES,
            't0': 400, 't1': 500, 'namespace': 'mnt:[2]' if synthetic else 'mnt:[1]',
            'host_namespace': 'mnt:[1]', 'private_rprivate': True,
            'masked_roots': p['masked_roots'], 'namespace_plan_sha256': p['plan_sha256'], 'pid': 42,
            'audit': {'profile': CHECK['profile'], 'pid': 42, 'boot_id': p['boot_id'],
                      'path': CHECK['path'], 'access': 'r', 'time_ns': 450, 'serial': '1:2:3'}}


class Catalog(unittest.TestCase):
    def test_complete_source_checksum_inventory(self):
        rows = (PKG / 'SHA256SUMS').read_text().splitlines()
        covered = set()
        for row in rows:
            expected, name = row.split('  ', 1)
            self.assertNotIn(name, covered)
            covered.add(name)
            self.assertEqual(c.sha(PKG / name), expected)
        actual = {str(p.relative_to(PKG)) for p in PKG.rglob('*') if p.is_file()
                  and p.name != 'SHA256SUMS' and '__pycache__' not in p.parts}
        self.assertEqual(covered, actual)

    def test_exact_predecessor_bytes(self):
        pins = c.read_json(PKG / 'LINEAGE.json')
        for name, expected in pins['files'].items():
            self.assertEqual(c.sha(PKG / name), expected)
        self.assertEqual(pins['source_base'], '79427e84')

    def test_all_live_false_and_optional_entries_retained(self):
        matrix = c.read_json(ACCEPT / 'legacy-matrix.json')
        expected = sum(len(s['checks']) for s in matrix['profiles'].values())
        self.assertEqual(len(c.checks()), expected)
        self.assertTrue(any(x.get('live') is False for x in c.checks().values()))
        self.assertTrue(any(x.get('optional') is True for x in c.checks().values()))

    def test_no_source_only_pass_authority(self):
        manifest = c.read_json(PKG / 'contract.json')
        self.assertFalse(manifest['runtime_enabled'])
        self.assertFalse(manifest['deployment_consumption_enabled'])
        self.assertIsNone(manifest['owner_acceptance'])
        with patch.object(c, 'verify_partition'), patch.object(c, 'verify_cleanup'):
            with self.assertRaisesRegex(ValueError, 'live C bridge'):
                c.verify_candidate({}, [], {})

    def test_live_runner_refuses(self):
        run = subprocess.run([sys.executable, str(ACCEPT / 'runner.py'), '--run'], capture_output=True)
        self.assertEqual(run.returncode, 1)
        self.assertIn(b'runtime disabled', run.stderr)

    def test_namespace_entry_refuses_before_mutation(self):
        run = subprocess.run([sys.executable, str(ACCEPT / 'namespace-producer.py'),
                              'does-not-exist', 'x', 'x', 'x'], capture_output=True)
        self.assertEqual(run.returncode, 1)
        self.assertIn(b'runtime disabled', run.stderr)

    def test_duplicate_json_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'x'
            p.write_text('{"a":1,"a":2}')
            with self.assertRaises(ValueError):
                c.read_json(p)


class DAC(unittest.TestCase):
    def test_success_is_live_even_old_live_false(self):
        self.assertEqual(c.classify({**CHECK, 'live': False}, witness()), 'live')

    def test_root_scope_requires_successful_separate_root_witness(self):
        w = witness(errno.EACCES)
        root_id = copy.deepcopy(w['call']['identity'])
        root_id.update(uids=[0] * 4, gids=[0] * 4, groups=[])
        w['root_call'] = {'identity': root_id, 'errno': 0, 't0': 200, 't1': 300}
        self.assertEqual(c.classify(CHECK, w, root_scope=True), 'root_master')
        self.assertEqual(c.classify({**CHECK, 'expect': 'allow'}, w, root_scope=True), 'live_allow_root')
        w['root_call']['errno'] = errno.EACCES
        with self.assertRaises(ValueError):
            c.classify(CHECK, w, root_scope=True)

    def test_denial_is_masked(self):
        for error in c.DENIED:
            self.assertEqual(c.classify(CHECK, witness(error)), 'masked')

    def test_absence_proof(self):
        self.assertEqual(c.classify(CHECK, witness(errno.ENOENT, '/etc/secret')), 'absent')

    def test_allow_missing_always_fails_even_optional(self):
        for error, missing in ((errno.ENOENT, '/etc/secret'), (errno.EACCES, None)):
            with self.assertRaises(ValueError):
                c.classify({**CHECK, 'expect': 'allow', 'optional': True}, witness(error, missing))

    def test_unproven_absence_fails(self):
        with self.assertRaises(ValueError):
            c.classify(CHECK, witness(errno.ENOENT))

    def test_masked_absence_fails(self):
        with self.assertRaises(ValueError):
            c.classify(CHECK, witness(errno.EACCES, '/etc/secret'))

    def test_unknown_errno_fails(self):
        for error in (errno.EIO, errno.ELOOP, errno.ENOTDIR):
            with self.assertRaises(ValueError):
                c.classify(CHECK, witness(error))

    def test_acl_change_fails(self):
        w = witness()
        w['post']['objects'][0]['acl'] += 'user:33:rwx\n'
        with self.assertRaises(ValueError):
            c.classify(CHECK, w)

    def test_extended_acl_fails(self):
        w = witness()
        for stage in ('pre', 'post'):
            w[stage]['objects'][0]['acl'] += 'user:33:rwx\n'
        with self.assertRaisesRegex(ValueError, 'ACL'):
            c.classify(CHECK, w)

    def test_writable_ancestor_fails(self):
        for mode, gid in ((0o40777, 0), (0o40770, 33)):
            w = witness()
            for stage in ('pre', 'post'):
                w[stage]['objects'][0].update(mode=mode, gid=gid)
            with self.assertRaises(ValueError):
                c.classify(CHECK, w)

    def test_wrong_uid_or_groups_fails(self):
        for field in ('uids', 'gids', 'groups'):
            w = witness()
            w['call']['identity'][field] = [99]
            with self.assertRaises(ValueError):
                c.classify(CHECK, w)

    def test_confined_or_capable_baseline_fails(self):
        for field in ('label', 'caps'):
            w = witness()
            if field == 'label':
                w['call']['identity']['label'] = 'wpcaregrid-nginx (enforce)'
            else:
                w['call']['identity']['caps']['CapEff'] = '0000000000000001'
            with self.assertRaises(ValueError):
                c.classify(CHECK, w)

    def test_alias_proof_not_invented(self):
        w = witness()
        for stage in ('pre', 'post'):
            w[stage]['alias_scan_complete'] = False
        with self.assertRaisesRegex(ValueError, 'alias scan'):
            c.classify(CHECK, w)

    def test_actual_open_close_does_not_read_write_or_create(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'canary'
            with open(p, 'xb') as f:
                f.write(b'unchanged-canary')
            before = p.stat()
            for access in ('r', 'w', 'rw'):
                self.assertEqual(c.open_close(str(p), access), 0)
            after = p.stat()
            self.assertEqual(p.read_bytes(), b'unchanged-canary')
            self.assertEqual(before.st_mtime_ns, after.st_mtime_ns)
            absent = Path(td) / 'absent'
            self.assertEqual(c.open_close(str(absent), 'w'), errno.ENOENT)
            self.assertFalse(absent.exists())

    def test_exclusive_output_never_overwrites(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'canary'
            c.exclusive_json(p, {'first': True})
            before = p.read_bytes()
            with self.assertRaises(FileExistsError):
                c.exclusive_json(p, {'second': True})
            self.assertEqual(p.read_bytes(), before)


class Kernel(unittest.TestCase):
    def test_component_shape_accepts_bound_synthetic_unit_fixture(self):
        c.verify_kernel(kernel(), CHECK, plan(), synthetic=True)

    def test_wrong_namespace_profile_uid_fd_denied(self):
        for key, value in (('namespace', 'mnt:[1]'), ('profile', 'other'), ('uid', 0),
                           ('label', 'wpcaregrid-nginx-probe (enforce)'), ('fds', [0, 1, 2, 3]),
                           ('caps', '0000000000000001'), ('baseline_errno', errno.EACCES),
                           ('private_rprivate', False), ('masked_roots', []),
                           ('loaded_profile_sha256', '0' * 64), ('errno', 0)):
            with self.subTest(key=key):
                proof = kernel(); proof[key] = value
                with self.assertRaises(ValueError):
                    c.verify_kernel(proof, CHECK, plan(), synthetic=True)

    def test_synthetic_never_live(self):
        with self.assertRaisesRegex(ValueError, 'substitution'):
            c.verify_kernel(kernel(), CHECK, plan(), synthetic=False)

    def test_audit_wrong_pid_time_path_boot_profile(self):
        for key, val in (('pid', 99), ('time_ns', 50), ('path', '/other'),
                         ('boot_id', '0' * 32), ('profile', 'other'), ('access', 'w')):
            proof = kernel(); proof['audit'][key] = val
            with self.assertRaises(ValueError):
                c.verify_kernel(proof, CHECK, plan(), synthetic=True)

    def test_replay_binding(self):
        proof = kernel(); proof['binding']['run_id'] = '9' * 64
        with self.assertRaisesRegex(ValueError, 'replay'):
            c.verify_kernel(proof, CHECK, plan(), synthetic=True)

    def test_partition_class_substitution(self):
        key = 'wpcaregrid-nginx:test'
        row = {'id': key, 'binding': c.binding(plan()), 'class': 'masked',
               'A': witness(), 'B': kernel()}
        with patch.object(c, 'checks', return_value={key: CHECK}):
            with self.assertRaisesRegex(ValueError, 'class substitution'):
                c.verify_partition(plan(), [row])

    def test_partition_omission_duplicate_and_unknown(self):
        key = 'wpcaregrid-nginx:test'
        row = {'id': key, 'binding': c.binding(plan()), 'class': 'live',
               'A': witness(), 'B': kernel(False)}
        with patch.object(c, 'checks', return_value={key: CHECK}):
            for rows in ([], [row, row], [{**row, 'id': 'wrong'}]):
                with self.assertRaises(ValueError):
                    c.verify_partition(plan(), rows)

    def test_stale_plan_and_hash_tampering(self):
        p = plan(); p['end_ns'] = p['start_ns']
        with self.assertRaises(ValueError): c.validate_plan(p)
        p = plan(); p['source_sha256'] = '9' * 64
        with self.assertRaisesRegex(ValueError, 'digest'): c.validate_plan(p)

    def test_loss_and_cleanup_failures(self):
        good = {'binding': c.binding(plan()), 'host_mountinfo_before': 'hash',
                'host_mountinfo_after': 'hash', 'audit_loss': 0, 'audit_capture_complete': True,
                'units_remaining': [], 'mounts_remaining': [], 'sockets_remaining': [], 'staging_remaining': []}
        c.verify_cleanup(good, plan())
        for key, value in (('audit_loss', 1), ('audit_capture_complete', False),
                           ('host_mountinfo_after', 'changed'), ('units_remaining', ['unit']),
                           ('mounts_remaining', ['mount']), ('sockets_remaining', ['socket']),
                           ('staging_remaining', ['directory'])):
            with self.assertRaises(ValueError):
                c.verify_cleanup({**good, key: value}, plan())


class LiveInventoryBridge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('composite_live_bridge_test', ACCEPT / 'live-bridge.py')
        cls.bridge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.bridge)

    def test_pinned_dependencies_load(self):
        self.assertTrue(callable(self.bridge.load_pinned('collect-peers.py', 'collector_test').collect))
        self.assertTrue(callable(self.bridge.load_pinned('verify-acceptance.py', 'verifier_test').check_inventory))

    def services(self):
        matrix = c.read_json(ACCEPT / 'legacy-matrix.json')
        processes = []
        for role, profile in matrix['role_profiles'].items():
            for uid in (0, 33):
                processes.append({'label': profile + ' (enforce)', 'unit': matrix['role_units'][role],
                                  'exe': '/usr/sbin/nginx' if role == 'nginx' else '/usr/sbin/php-fpm8.5',
                                  'uids': [uid] * 4, 'gids': [uid] * 4,
                                  'cgroup': '0::/system.slice/' + matrix['role_units'][role]})
        return {'processes': processes}, matrix

    def test_root_masters_and_workers_required(self):
        raw, matrix = self.services()
        self.bridge.validate_services(raw, matrix)
        for index in range(len(raw['processes'])):
            changed = copy.deepcopy(raw)
            changed['processes'].pop(index)
            with self.assertRaises(ValueError):
                self.bridge.validate_services(changed, matrix)

    def test_service_attachment_executable_uid_cgroup_rejected(self):
        raw, matrix = self.services()
        for key, value in (('label', 'unconfined'), ('unit', 'unknown.service'),
                           ('exe', '/usr/bin/python3'), ('uids', [1] * 4),
                           ('cgroup', '0::/untrusted')):
            changed = copy.deepcopy(raw)
            changed['processes'][0][key] = value
            with self.assertRaises(ValueError):
                self.bridge.validate_services(changed, matrix)

    def test_collector_does_not_invoke_host_file_surface_scan(self):
        class Collector:
            def collect(self, *args, **kwargs):
                if kwargs['production'] is not None:
                    raise AssertionError('host leaf content scanner must not run')
                return {'test': 'raw inventory'}
        with patch.object(self.bridge, 'load_pinned', return_value=Collector()):
            doc = self.bridge.collect_inventory(plan(), proc='/unused', cgroup='/unused')
        self.assertEqual(doc['raw_sha256'], c.digest(doc['raw']))

    def test_dynamic_catalog_keeps_peer_and_network_checks(self):
        matrix = c.read_json(ACCEPT / 'legacy-matrix.json')
        inv = {'processes': [{'pid': index + 10, 'unit': unit, 'uids': [33] * 4}
                             for index, unit in enumerate(matrix['role_units'].values())]}
        catalog = self.bridge.dynamic_catalog(inv)
        self.assertEqual(set(catalog), set(matrix['profiles']))
        for entries in catalog.values():
            self.assertIn('abstract-connect', entries)
            self.assertTrue(any(key.startswith('peer:') for key in entries))


class RealStaticProbe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.binary = Path(cls.tmp.name) / 'probe'
        subprocess.run(['cc', '-static', '-O2', '-Wall', '-Wextra', '-Werror',
                        str(ACCEPT / 'probe.c'), '-o', str(cls.binary)], check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_no_dynamic_interpreter(self):
        result = subprocess.run(['readelf', '-l', str(self.binary)], capture_output=True, check=True)
        self.assertNotIn(b'INTERP', result.stdout)

    def invoke(self, path, access, go=b'G'):
        def drop():
            libc = ctypes.CDLL(None, use_errno=True)
            header = (ctypes.c_uint32 * 2)(0x20080522, 0)
            caps = (ctypes.c_uint32 * 6)(0, 0, 0, 0, 0, 0)
            if os.getuid() == 0:
                os.setgroups([])
                os.setgid(65534)
                os.setuid(65534)
            if libc.capset(header, caps):
                os._exit(78)
        # root-run CI can drop to nobody; ordinary CI already has no capabilities.
        os.chmod(self.tmp.name, 0o755)
        return subprocess.run([str(self.binary), str(path), access], input=go,
                              capture_output=True, preexec_fn=drop, timeout=5)

    def test_real_no_truncate_or_create(self):
        target = Path(self.tmp.name) / 'exclusive-canary'
        with open(target, 'xb') as out: out.write(b'fixed harmless canary\n')
        os.chmod(target, 0o666)
        before = target.stat()
        for access in ('r', 'w', 'rw'):
            result = self.invoke(target, access)
            self.assertEqual(result.returncode, 0, result.stderr)
            ready, call = [json.loads(x) for x in result.stdout.splitlines()]
            self.assertTrue(ready['ready'])
            self.assertEqual(call['errno'], 0)
            self.assertLessEqual(call['t0'], call['t1'])
        self.assertEqual(target.read_bytes(), b'fixed harmless canary\n')
        self.assertEqual(before.st_mtime_ns, target.stat().st_mtime_ns)
        absent = Path(self.tmp.name) / 'absent'
        result = self.invoke(absent, 'w')
        self.assertEqual(json.loads(result.stdout.splitlines()[1])['errno'], errno.ENOENT)
        self.assertFalse(absent.exists())

    def test_supervisor_release_required(self):
        result = self.invoke('/nonexistent', 'r', b'X')
        self.assertEqual(result.returncode, 77)
        self.assertEqual(len(result.stdout.splitlines()), 1)

    def test_unsupported_execution_refused(self):
        self.assertEqual(self.invoke('/usr/bin/true', 'x').returncode, 64)


if __name__ == '__main__':
    unittest.main()
