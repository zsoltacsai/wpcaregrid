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
         'root_master_checks': c.reviewed_contract()['root_master_checks'], 'masked_roots': ['/etc', '/var']}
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

    def test_root_scope_records_and_requires_worker_result(self):
        root_id = {'uids': [0] * 4, 'gids': [0] * 4, 'groups': [], 'label': 'unconfined',
                   'caps': {k: '0000000000000000' for k in ('CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb')}}
        for error in (errno.ENOENT, errno.ENXIO, errno.EIO):
            w = witness(error)
            w['root_call'] = {'identity': root_id, 'errno': 0, 't0': 200, 't1': 300}
            with self.assertRaisesRegex(ValueError, 'root scope worker'):
                c.classify(CHECK, w, root_scope=True)
        w = witness(errno.EACCES, '/root')
        w['root_call'] = {'identity': root_id, 'errno': 0, 't0': 200, 't1': 300}
        with self.assertRaisesRegex(ValueError, 'root scope target absent'):
            c.classify(CHECK, w, root_scope=True)

    def test_denial_is_masked(self):
        for error in c.DENIED:
            self.assertEqual(c.classify(CHECK, witness(error)), 'masked')

    def test_absence_proof(self):
        self.assertEqual(c.classify({**CHECK,'optional':True}, witness(errno.ENOENT, '/etc/secret')), 'absent')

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

    def invoke(self, path, access, go=b'G', network_socket=None):
        def drop():
            if network_socket is not None:
                os.dup2(network_socket.fileno(),3,inheritable=True)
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
                              capture_output=True, preexec_fn=drop, timeout=5,
                              pass_fds=tuple(sorted({3,network_socket.fileno()})) if network_socket is not None else ())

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

    def test_execute_only_new_synthetic_executable(self):
        target = Path(self.tmp.name) / 'new-exec-canary'
        with target.open('xb') as out:
            out.write(self.binary.read_bytes())
        os.chmod(target, 0o755)
        result = self.invoke(target, 'x')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[1], b'EXECUTED')
        os.chmod(target, 0o644)
        result = self.invoke(target, 'x')
        self.assertEqual(json.loads(result.stdout.splitlines()[1])['errno'], errno.EACCES)

    def test_unknown_operation_cannot_succeed(self):
        result = self.invoke('/nonexistent', 'unsupported')
        self.assertEqual(json.loads(result.stdout.splitlines()[1])['errno'], errno.EINVAL)

    def test_actual_child_vm_calibration_reads_only_new_child(self):
        result = self.invoke('/', 'calib:vm', b'GG')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.splitlines()[1].startswith(b'CHILD '))
        self.assertEqual(json.loads(result.stdout.splitlines()[2])['errno'], 0)

    def test_actual_unix_connect_uses_preopened_socket(self):
        import socket
        path=str(Path(self.tmp.name)/'real-unix-listener')
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as listener, \
             socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as channel:
            listener.bind(path);listener.listen(2);os.chmod(path,0o666)
            result=self.invoke(path,'unix:connect',network_socket=channel)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout.splitlines()[-1])['errno'],0)
        os.unlink(path)

    def test_actual_network_bind_action_uses_observed_preopened_socket(self):
        import socket
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as channel:
            result=self.invoke('/0',f'net:{socket.AF_INET}:{socket.SOCK_STREAM}:1',network_socket=channel)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout.splitlines()[1])['errno'],0)
            self.assertNotEqual(channel.getsockname()[1],0)

    def test_actual_no_content_directory_and_link_operations(self):
        target = Path(self.tmp.name) / 'probe-link'
        target.symlink_to(self.binary)
        for path,operation in ((self.tmp.name,'dir'),(target,'link')):
            result=self.invoke(path,operation)
            self.assertEqual(json.loads(result.stdout.splitlines()[1])['errno'],0)




class BoundedProducers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import hostproof, supervisor, execution
        cls.h=hostproof;cls.s=supervisor;cls.e=execution

    def meta(self):
        return {'missing':None,'objects':[{'path':'/','dev':os.makedev(8,1),'mode':0o40755,'nlink':2},
                           {'path':'/etc/canary','dev':os.makedev(8,1),'mode':0o100644,'nlink':1}]}

    def test_no_alias_proof_is_derived_from_complete_mount_table(self):
        text='1 0 8:1 / / rw - ext4 /dev/vda1 rw\n'
        proof=self.h.alias_proof(self.meta(),text)
        self.assertEqual(len(proof['objects']),2)
        for suffix in ('2 1 8:1 / /alternate rw - ext4 /dev/vda1 rw\n',
                       '2 1 8:1 /etc /alias rw - ext4 /dev/vda1 rw\n'):
            with self.assertRaises(ValueError):
                self.h.alias_proof(self.meta(),text+suffix)

    def test_overlay_and_subvolume_fail_explicitly(self):
        for text in ('1 0 8:1 / / rw - overlay overlay rw\n',
                     '1 0 8:1 /subvolume / rw - ext4 /dev/vda1 rw\n'):
            with self.assertRaises(ValueError): self.h.alias_proof(self.meta(),text)

    def test_hardlink_cannot_be_made_alias_free_by_flag(self):
        meta=self.meta();meta['objects'][1]['nlink']=2
        with self.assertRaises(ValueError):
            self.h.alias_proof(meta,'1 0 8:1 / / rw - ext4 /dev/vda1 rw\n')

    def test_kernel_submount_at_same_path_is_not_an_alternate_name(self):
        meta={'objects':[{'path':'/proc/sys','dev':os.makedev(0,7),'mode':0o40555,'nlink':2}]}
        text='2 1 0:7 / /proc rw - proc proc rw\n3 2 0:7 /sys /proc/sys ro - proc proc rw\n'
        self.h.alias_proof(meta,text)
        with self.assertRaises(ValueError):
            self.h.alias_proof(meta,text.replace('/proc/sys ro','/elsewhere ro'))

    def test_audit_loss_and_unexplained_events_reject(self):
        audit=object.__new__(self.s.Audit)
        audit.before={'lost':'0'};audit.records=[];audit.used=set();audit.drain=lambda:None
        audit.status=lambda:{'lost':'1','backlog':'0'}
        with self.assertRaisesRegex(ValueError,'loss'):audit.finish()
        audit.status=lambda:{'lost':'0','backlog':'0'}
        audit.records=[{'raw':'apparmor="DENIED" profile="wpcaregrid-nginx"'}]
        with self.assertRaisesRegex(ValueError,'unexplained'):audit.finish()

    def audit(self,raw):
        a=object.__new__(self.s.Audit);a.records=[{'raw':raw}];a.used=set();a.drain=lambda:None
        return a

    def test_audit_wrong_label_path_operation_and_replay_reject(self):
        raw='audit(1.001:4): apparmor="DENIED" profile="p" pid=42 operation="open" name="/canary" denied_mask="r"'
        a=self.audit(raw)
        a.denial('p',42,'/canary','r',1000000000,1002000000,'boot',operations={'open'})
        with self.assertRaisesRegex(ValueError,'replay'):
            a.denial('p',42,'/canary','r',1000000000,1002000000,'boot')
        for profile,path,ops in (('wrong','/canary',{'open'}),('p','/wrong',{'open'}),('p','/canary',{'exec'})):
            with self.assertRaises(ValueError):
                self.audit(raw).denial(profile,42,path,'r',1000000000,1002000000,'boot',operations=ops)

    def test_complementary_self_ptrace_records_are_consumed_together(self):
        prefix='audit(1.001:4): apparmor="DENIED" profile="p" pid=42 operation="ptrace" peer="p" '
        a=self.audit(prefix+'requested_mask="read" denied_mask="read"')
        a.records.append({'raw':prefix.replace(':4)',':5)')+'requested_mask="readby" denied_mask="readby"'})
        hit=a.denial('p',42,None,'vm',1000000000,1002000000,'boot',constraints={'ptrace':{'peer':'p'}})
        self.assertEqual(a.used,{0,1})
        self.assertEqual(hit['companion_indices'],[1])
        a.used=set();a.records[1]['raw']=a.records[1]['raw'].replace('readby','trace')
        with self.assertRaisesRegex(ValueError,'ambiguous'):
            a.denial('p',42,None,'vm',1000000000,1002000000,'boot')

    def test_loaded_policy_export_is_mandatory(self):
        with patch.object(self.h.Path,'is_dir',return_value=False):
            with self.assertRaisesRegex(ValueError,'feature export'):self.h.policy_snapshot()

    def test_preflight_failure_cannot_create_output_or_a_pass(self):
        with tempfile.TemporaryDirectory() as td:
            config=Path(td)/'config';config.write_text(json.dumps({'root_master_checks':[], 'database':
                {name:{'uuid':'11111111-2222-3333-4444-555555555555','executable_sha256':'a'*64}
                 for name in ('production','restore')}}))
            output=Path(td)/'output'
            with patch.object(self.e.os,'geteuid',return_value=0), \
                 patch.object(self.e,'identity',return_value={'label':'unconfined'}), \
                 patch.object(self.e,'policy_snapshot',side_effect=ValueError('export unavailable')):
                with self.assertRaisesRegex(ValueError,'config cannot supply'):
                    self.e.collect(config,output,99)
            self.assertFalse(output.exists())

    def test_writable_ancestor_needs_actual_frozen_worker_observation(self):
        worker={'pid':7,'uids':[33]*4}
        with self.assertRaises(ValueError):self.h.frozen_worker({},worker)
        state={'/sys/fs/cgroup/system.slice/x.service':
               {'events':{'frozen':'1'},'pids':[7],'identities':[worker]}}
        self.assertTrue(self.h.frozen_worker(state,worker))
        state[next(iter(state))]['events']['frozen']='0'
        with self.assertRaises(ValueError):self.h.frozen_worker(state,worker)

    def test_supervisor_fd_leak_is_cleanup_failure(self):
        p=plan()
        cleanup={'binding':c.binding(p),'host_mountinfo_before':'a','host_mountinfo_after':'a',
                 'units_remaining':[],'mounts_remaining':[],'sockets_remaining':[],
                 'staging_remaining':[],'audit_loss':0,'audit_capture_complete':True,
                 'fds_before':{'0':'pipe:[1]'},'fds_after':{'0':'pipe:[1]','3':'socket:[2]'}}
        with self.assertRaisesRegex(ValueError,'descriptor cleanup'):c.verify_cleanup(cleanup,p)

    def test_source_has_no_unconditional_final_hold(self):
        source=(ACCEPT/'composite.py').read_text()
        self.assertNotIn('HOLD: live C bridge is not implemented',source)
        self.assertIn('runtime.bridge().verify_inventory_pair',source)
        self.assertIn('COMPOSITE_EVIDENCE_VALIDATED_UNTRUSTED',(ACCEPT/'runner.py').read_text())


class HardenedAdmission(unittest.TestCase):
    def test_required_deny_absence_holds(self):
        for optional in (False, None):
            with self.assertRaisesRegex(ValueError, 'required target absent'):
                c.classify({**CHECK,'optional':optional},witness(errno.ENOENT,'/etc/secret'))

    def test_root_scope_cannot_be_empty_or_caller_selected(self):
        for scope in ([], ['wpcaregrid-nginx:public-production'],
                      c.reviewed_contract()['root_master_checks']*2):
            p=plan();p['root_master_checks']=scope
            p['plan_sha256']=c.digest({k:v for k,v in p.items() if k!='plan_sha256'})
            with self.assertRaises(ValueError):c.validate_plan(p)

    def test_canonical_nonabsent_set_covers_required_and_allow_entries(self):
        required=set(c.reviewed_contract()['required_nonabsent_checks'])
        self.assertTrue(required)
        self.assertEqual(required,{k for k,v in c.checks().items()
                                  if v.get('optional') is not True or v['expect']=='allow'})
        self.assertTrue(set(c.reviewed_contract()['root_master_checks'])<=required)

    def test_all_absent_partition_rejected(self):
        p=plan();rows=[{'id':k,'binding':c.binding(p),'class':'absent',
                      'A':witness(errno.ENOENT,v['path']),'B':None} for k,v in c.checks().items()]
        with self.assertRaises(ValueError):c.verify_partition(p,rows)
        with self.assertRaisesRegex(ValueError,'nonabsent coverage'):c.verify_nonabsent_coverage(rows)

    def test_optional_absence_with_required_present_is_the_only_accepted_partition(self):
        required=set(c.reviewed_contract()['required_nonabsent_checks'])
        rows=[{'id':k,'class':'live' if k in required else 'absent'} for k in c.checks()]
        self.assertTrue(any(r['class']=='absent' for r in rows))
        c.verify_nonabsent_coverage(rows)  # optional denies absent, every required present
        for victim in sorted(required)[:5]+sorted(c.reviewed_contract()['root_master_checks']):
            changed=[{**r,'class':'absent'} if r['id']==victim else r for r in rows]
            with self.assertRaisesRegex(ValueError,'nonabsent coverage'):c.verify_nonabsent_coverage(changed)

    def test_optional_allow_absence_still_holds(self):
        allows=[v for v in c.checks().values() if v['expect']=='allow' and v.get('optional') is True]
        self.assertTrue(allows)
        for check in allows:
            with self.assertRaisesRegex(ValueError,'required target absent'):
                c.classify(check,witness(errno.ENOENT,check['path']))

    def test_production_path_holds_with_null_anchor(self):
        import execution
        contract=c.reviewed_contract()
        self.assertIsNone(contract['database_policy']['sha256'])
        self.assertIsNone(contract['database_policy']['provenance'])
        # This host is not the disposable VM: the production anchor HOLD stands.
        with self.assertRaisesRegex(ValueError,'reviewed DB policy hash/provenance missing'):
            execution.database_policy()
        import dbanchor
        for env in (lambda spec:(_ for _ in ()).throw(ValueError('no kvm')),
                    lambda spec:(_ for _ in ()).throw(FileNotFoundError('no dmi'))):
            with self.assertRaisesRegex(ValueError,'reviewed DB policy hash/provenance missing'):
                dbanchor.resolve(contract,'0'*64,environment_probe=env)
        with self.assertRaisesRegex(ValueError,'reviewed DB policy'):
            dbanchor.production({**contract['database_policy']})

    def test_database_manifest_wrong_hash_and_provenance(self):
        import dbanchor
        with tempfile.TemporaryDirectory() as td, patch.object(dbanchor,'trusted_chain'):
            path=Path(td)/'policy';path.write_text('{"database":{},"provenance":"fake"}')
            anchor={'path':str(path),'sha256':'a'*64,'provenance':'reviewed receipt'}
            with self.assertRaisesRegex(ValueError,'trusted hash'):dbanchor.production(anchor)
            anchor['sha256']=c.sha(path)
            with self.assertRaisesRegex(ValueError,'provenance'):dbanchor.production(anchor)

    def test_production_database_manifest_positive_parser(self):
        import dbanchor
        database={'production':{'uuid':'11111111-2222-3333-4444-555555555555','executable_sha256':'a'*64},
                  'restore':{'uuid':'11111111-2222-3333-4444-666666666666','executable_sha256':'a'*64}}
        with tempfile.TemporaryDirectory() as td, patch.object(dbanchor,'trusted_chain') as chain:
            path=Path(td)/'policy'
            path.write_text(json.dumps({'database':database,'provenance':'host receipt R-1'}))
            anchor={'path':str(path),'sha256':c.sha(path),'provenance':'host receipt R-1'}
            result,record=dbanchor.resolve({'database_policy':anchor},'unused',
                                           environment_probe=lambda spec:self.fail('VM probe consulted'))
            self.assertEqual(result,database)
            self.assertEqual(record['scope'],'PRODUCTION')
            chain.assert_called_once()
            for bad in ({**database,'extra':{}},
                        {**database,'restore':{**database['restore'],'uuid':'not-a-uuid'}},
                        {**database,'production':{**database['production'],'executable_sha256':'A'*64}}):
                path.write_text(json.dumps({'database':bad,'provenance':'host receipt R-1'}))
                with self.assertRaisesRegex(ValueError,'DB policy'):
                    dbanchor.production({**anchor,'sha256':c.sha(path)})

    def test_trusted_chain_rejects_writable_symlink_and_nonroot(self):
        import dbanchor
        class S:
            def __init__(self,uid=0,mode=0o100644,nlink=1):self.st_uid,self.st_mode,self.st_nlink=uid,mode,nlink
        for bad in (S(uid=1000),S(mode=0o100664),S(mode=0o120777),S(mode=0o40777)):
            with patch.object(dbanchor.Path,'lstat',return_value=bad):
                with self.assertRaisesRegex(ValueError,'trust path'):dbanchor.trusted_chain('/etc/x/policy.json')
        with patch.object(dbanchor.Path,'lstat',return_value=S(nlink=2)):
            with self.assertRaisesRegex(ValueError,'one regular file'):dbanchor.trusted_chain('/etc/x/policy.json')
        with patch.object(dbanchor.Path,'lstat',return_value=S()):
            dbanchor.trusted_chain('/etc/x/policy.json')

    def disposable_fixture(self,td):
        import dbanchor
        spec=copy.deepcopy(c.reviewed_contract()['database_policy']['disposable_test_anchor'])
        artifacts={}
        for index,name in enumerate(spec['service_artifacts']):
            local=Path(td)/('artifact-'+str(index));local.write_text('artifact '+name)
            artifacts[name]=str(local)
        hasher=lambda name:c.sha(artifacts[name])
        env={'virtualization':'kvm','chassis_asset_tag':spec['dmi_chassis_asset_tag'],
             'product_serial':spec['dmi_product_serial_prefix']+'0123456789abcdef0123456789abcdef'}
        host={'image_url':spec['image']['url'],'image_sha256':spec['image']['sha256']}
        doc=dbanchor.binding_document(spec,host,'b'*64,env,artifact_hash=hasher)
        path=Path(td)/'composite-db-policy.json';path.write_text(json.dumps(doc))
        contract={'database_policy':{'path':str(path),'sha256':None,'provenance':None,
                                     'disposable_test_anchor':spec}}
        return dbanchor,spec,contract,env,hasher,path,artifacts,doc

    def test_disposable_anchor_accepted_only_in_disposable_scope(self):
        with tempfile.TemporaryDirectory() as td:
            dbanchor,spec,contract,env,hasher,path,artifacts,doc=self.disposable_fixture(td)
            with patch.object(dbanchor,'trusted_chain') as chain:
                database,record=dbanchor.resolve(contract,'b'*64,environment_probe=lambda s:env,artifact_hash=hasher)
                chain.assert_called_once()
            self.assertEqual(record['scope'],'DISPOSABLE_TEST_ONLY')
            self.assertTrue(record['provenance'].startswith('DISPOSABLE_TEST_ONLY:'))
            self.assertEqual({k:v['uuid'] for k,v in database.items()},
                             {k:v['uuid'] for k,v in spec['database'].items()})
            # Environment not proven: the same file HOLDs.
            with self.assertRaisesRegex(ValueError,'reviewed DB policy hash/provenance missing'):
                dbanchor.resolve(contract,'b'*64,environment_probe=lambda s:(_ for _ in ()).throw(ValueError('virt=none')),
                                 artifact_hash=hasher)

    def test_disposable_anchor_rejected_in_production_scope(self):
        with tempfile.TemporaryDirectory() as td:
            dbanchor,spec,contract,env,hasher,path,artifacts,doc=self.disposable_fixture(td)
            production={**contract['database_policy'],'sha256':c.sha(path),'provenance':doc['provenance']}
            with patch.object(dbanchor,'trusted_chain'):
                with self.assertRaisesRegex(ValueError,'disposable test provenance cannot be a production anchor'):
                    dbanchor.resolve({'database_policy':production},'b'*64,
                                     environment_probe=lambda s:env,artifact_hash=hasher)
                # Even under a neutral production provenance, the marked file is rejected.
                neutral={**production,'provenance':'host receipt R-1'}
                with self.assertRaisesRegex(ValueError,'rejected in production scope'):
                    dbanchor.resolve({'database_policy':neutral},'b'*64,
                                     environment_probe=lambda s:env,artifact_hash=hasher)

    def test_disposable_binding_tampering_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            dbanchor,spec,contract,env,hasher,path,artifacts,doc=self.disposable_fixture(td)
            cases={
                'other VM run':lambda d:d['disposable_binding'].update(dmi_product_serial=spec['dmi_product_serial_prefix']+'f'*32),
                'provenance not bound':lambda d:d.update(provenance=spec['provenance_prefix']+'0'*64),
                'image differs':lambda d:d['disposable_binding'].update(image_sha256='0'*64),
                'provisioner hash':lambda d:d['disposable_binding'].update(provisioner_sha256='c'*64),
                'apt snapshot':lambda d:d['disposable_binding'].update(apt_snapshot='20200101T000000Z'),
                'UUID differs':lambda d:d['database']['restore'].update(uuid='00000000-0000-0000-0000-000000000000'),
                'artifact set':lambda d:d['disposable_binding']['service_artifacts'].pop(spec['mysqld']),
                'schema':lambda d:d.update(extra=True),
            }
            for reason,mutate in cases.items():
                with self.subTest(reason=reason):
                    changed=copy.deepcopy(doc);mutate(changed);path.write_text(json.dumps(changed))
                    with patch.object(dbanchor,'trusted_chain'), self.assertRaises(ValueError):
                        dbanchor.resolve(contract,'b'*64,environment_probe=lambda s:env,artifact_hash=hasher)
            path.write_text(json.dumps(doc))
            Path(artifacts[spec['mysqld']]).write_text('replaced mysqld')
            with patch.object(dbanchor,'trusted_chain'), self.assertRaisesRegex(ValueError,'artifact changed'):
                dbanchor.resolve(contract,'b'*64,environment_probe=lambda s:env,artifact_hash=hasher)

    def test_disposable_environment_proof_is_positive_only(self):
        import dbanchor
        spec=c.reviewed_contract()['database_policy']['disposable_test_anchor']
        good={'chassis_asset_tag':spec['dmi_chassis_asset_tag'],
              'product_serial':spec['dmi_product_serial_prefix']+'a'*32}
        with tempfile.TemporaryDirectory() as td:
            def probe(virt='kvm',**fields):
                for k,v in {**good,**fields}.items():(Path(td)/k).write_text(v+'\n')
                return dbanchor.environment(spec,dmi=td,virtualization=lambda:virt)
            self.assertEqual(probe()['virtualization'],'kvm')
            for bad in ({'virt':'qemu'},{'virt':'microsoft'},{'virt':''},
                        {'chassis_asset_tag':'Default string'},{'product_serial':'WPCG-DISPOSABLE-'},
                        {'product_serial':spec['dmi_product_serial_prefix']+'A'*32}):
                with self.subTest(bad=bad), self.assertRaises(ValueError):probe(**bad)
            (Path(td)/'chassis_asset_tag').unlink()
            with self.assertRaises(OSError):dbanchor.environment(spec,dmi=td,virtualization=lambda:'kvm')

    def test_contract_test_anchor_is_scoped_and_pinned(self):
        policy=c.reviewed_contract()['database_policy']
        spec=policy['disposable_test_anchor']
        self.assertEqual(spec['scope'],'DISPOSABLE_TEST_ONLY')
        self.assertTrue(spec['provenance_prefix'].startswith('DISPOSABLE_TEST_ONLY:'))
        self.assertRegex(spec['image']['sha256'],'^[0-9a-f]{64}$')
        self.assertTrue(spec['image']['url'].startswith('https://cloud-images.ubuntu.com/releases/'))
        self.assertRegex(spec['apt_snapshot'],'^[0-9]{8}T[0-9]{6}Z$')
        self.assertEqual(spec['virtualization'],'kvm')
        self.assertIn(spec['provisioner']+'\n','\n'.join(l.split('  ',1)[1] for l in
                      (PKG/'SHA256SUMS').read_text().splitlines())+'\n')
        self.assertIn(spec['mysqld'],spec['service_artifacts'])
        self.assertEqual(policy['path'],'/etc/wpcaregrid-deploy/composite-db-policy.json')

    def test_provisioner_refuses_before_any_change_outside_disposable_vm(self):
        spec_=importlib.util.spec_from_file_location('vm_provision_test',ACCEPT/'vm-provision.py')
        vm=importlib.util.module_from_spec(spec_);spec_.loader.exec_module(vm)
        with patch.object(vm.os,'geteuid',return_value=0), \
             patch.object(vm,'apt_install',side_effect=AssertionError('changed before proof')), \
             patch.object(vm,'place',side_effect=AssertionError('changed before proof')), \
             patch.object(vm,'run',side_effect=AssertionError('changed before proof')), \
             patch.object(vm.dbanchor,'environment',side_effect=ValueError('not the disposable KVM review VM')):
            with self.assertRaisesRegex(ValueError,'disposable KVM'):
                vm.main(['--host-attestation','/nonexistent'])

    def test_provisioner_creates_every_required_nonabsent_path(self):
        spec_=importlib.util.spec_from_file_location('vm_provision_paths',ACCEPT/'vm-provision.py')
        vm=importlib.util.module_from_spec(spec_);spec_.loader.exec_module(vm)
        placed=set()
        with patch.object(vm,'place',side_effect=lambda path,*a,**k:placed.add(str(path))), \
             patch.object(vm,'uid',return_value=999),patch.object(vm,'gid',return_value=999):
            vm.mandatory_paths()
        matrix=c.read_json(ACCEPT/'legacy-matrix.json');fx=matrix['fixtures']
        made={f['path'] for f in fx['files']}|{d['path'] for d in fx['mkdirs']}|placed
        links={x['path']:x['target'] for x in fx['symlinks']}
        def resolve(path):
            parts=path.rstrip('/').split('/')[1:];current=''
            for index,part in enumerate(parts):
                nxt=current+'/'+part
                if nxt in links:
                    target=links[nxt] if links[nxt].startswith('/') else current+'/'+links[nxt]
                    return resolve(os.path.normpath(target)+''.join('/'+x for x in parts[index+1:]))
                current=nxt
            return current
        distro={'/usr/bin/dash','/usr/bin/id','/usr/bin/python3','/usr/bin/php8.5','/etc/shadow',
                '/run/mysqld/mysqld.sock'}  # packages / inert listener unit
        checks=c.checks()
        for key in c.reviewed_contract()['required_nonabsent_checks']:
            path=checks[key]['path']
            if path.startswith('/proc/'):continue
            with self.subTest(key=key):
                self.assertTrue(resolve(path) in made|distro, key+' -> '+resolve(path))
        for path in c.reviewed_contract()['mandatory_fixture_paths']:
            self.assertTrue(path.rstrip('/') in placed|distro, path)

    def test_mysql_socket_denial_is_path_rule_plus_mandatory_live_connect(self):
        # AppArmor unix rules mediate abstract/anonymous addresses; a pathname socket
        # connect is mediated by the file rule (write on the socket inode). The FPM
        # profile therefore relies on the audited path rule, and C keeps a mandatory
        # dedicated live connect row whose audit must name the socket path.
        profile=(PKG/'apparmor/wpcaregrid-php-fpm-production').read_text()
        self.assertIn('audit deny /run/mysqld/{,**} rwklm,',profile)
        self.assertNotIn('/run/mysqld/mysqld.sock rw,',profile)
        spec_=importlib.util.spec_from_file_location('bridge_mysql',ACCEPT/'live-bridge.py')
        bridge=importlib.util.module_from_spec(spec_);spec_.loader.exec_module(bridge)
        matrix=c.read_json(ACCEPT/'legacy-matrix.json')
        inv={'processes':[{'pid':i+10,'unit':u,'uids':[33]*4} for i,u in enumerate(matrix['role_units'].values())]}
        row=bridge.dynamic_catalog(inv)['wpcaregrid-php-fpm-production']['socket:static-mysql-vendor']
        self.assertEqual(row,{'kind':'socket','spec':{'path':'/run/mysqld/mysqld.sock','access':'rw',
                                                      'expect':'deny','optional':False}})
        runtime=(ACCEPT/'live-runtime.py').read_text()
        self.assertIn("constraints={op:{'name':target} for op in ('connect','open','file_perm','sendmsg')}",runtime)

    def test_known_blocker_fpm_root_master_versus_reviewed_unit(self):
        # Recorded blocker, not a pass: the collector requires an exact-profile root
        # FPM master while the reviewed unit runs the master as www-data and the FPM
        # profile grants no setuid/setgid. The VM installs the reviewed unit unchanged.
        unit=(PKG.parent/'1.0.30/systemd/wpcaregrid-production-php8.5-fpm.service').read_text()
        self.assertIn('\nUser=www-data\n',unit)
        self.assertNotIn('capability setuid',(PKG/'apparmor/wpcaregrid-php-fpm-production').read_text())
        self.assertIn('missing exact confined root master or worker',(ACCEPT/'live-bridge.py').read_text())
        self.assertIn('wpcaregrid-php-fpm-production:root-ssh',c.reviewed_contract()['root_master_checks'])
        provision=(ACCEPT/'vm-provision.py').read_text()
        self.assertIn("PREDECESSOR / 'systemd/wpcaregrid-production-php8.5-fpm.service'",provision)
        self.assertIn('Structural blockers',(PKG/'README.md').read_text())

    def test_optional_absence_requires_optional_deny_and_proof(self):
        import execution
        runtime=execution.load_runtime()
        for spec in ({'optional':True,'expect':'allow'}, {'expect':'deny'}):
            with self.assertRaisesRegex(ValueError,'mandatory/allow'):
                runtime.verify_optional_absence({'kind':'socket','spec':spec},{})
        entry={'kind':'net','spec':{'optional':True,'expect':'deny','family':'AF_INET6','action':'connect'}}
        proof={'method':'ipv6-loopback-unavailable','errno':99,'if_inet6':''}
        runtime.verify_optional_absence(entry,proof)
        proof['if_inet6']='00000000000000000000000000000001 01 80 10 80 lo'
        with self.assertRaisesRegex(ValueError,'unproven IPv6'):runtime.verify_optional_absence(entry,proof)

    def test_static_socket_open_enxio_is_not_a_denial(self):
        import socket
        with tempfile.TemporaryDirectory() as td:
            path=str(Path(td)/'socket')
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as listener:
                listener.bind(path);listener.listen(2)
                self.assertEqual(c.open_close(path,'rw'),errno.ENXIO)
                self.assertEqual(c.open_close(path,'socket'),0)
        with self.assertRaisesRegex(ValueError,'unsupported baseline'):
            c.classify(CHECK,witness(errno.ENXIO))

    def test_socket_requires_dedicated_operation(self):
        w=witness();w['pre']['objects'][-1]['mode']=0o140666;w['post']=copy.deepcopy(w['pre'])
        with self.assertRaisesRegex(ValueError,'socket operation'):c.classify(CHECK,w)
        w['call']['operation']='unix-connect'
        # Honest class: a successful worker connect is live. B remains synthetic
        # file mediation and is marked separately; it is never a live B proof.
        self.assertEqual(c.classify(CHECK,w),'live')
        self.assertTrue(c.socket_target(w))
        self.assertTrue(c.synthetic_b(CHECK,w,'live'))
        self.assertFalse(c.synthetic_b(CHECK,witness(),'live'))

    def test_socket_row_b_mode_cannot_be_substituted(self):
        key='wpcaregrid-nginx:test'
        w=witness();w['pre']['objects'][-1]['mode']=0o140666;w['post']=copy.deepcopy(w['pre'])
        w['call']['operation']='unix-connect'
        base={'id':key,'binding':c.binding(plan()),'class':'live','A':w,'B':kernel(True)}
        with patch.object(c,'checks',return_value={key:CHECK}):
            for mode,target in ((False,True),(True,False),(None,True)):
                with self.subTest(mode=mode,target=target):
                    with self.assertRaisesRegex(ValueError,'B mode/socket target'):
                        c.verify_partition(plan(),[{**base,'synthetic_b':mode,'socket_target':target}])
            with self.assertRaisesRegex(ValueError,'synthetic/live substitution'):
                c.verify_partition(plan(),[{**base,'synthetic_b':True,'socket_target':True,'B':kernel(False)}])

    def test_leaf_symlink_canary_created_at_resolved_target(self):
        from supervisor import namespace_module
        ns=namespace_module()
        with tempfile.TemporaryDirectory() as td, patch.object(ns,'MASKS',[td]):
            alias=str(Path(td)/'link');target=str(Path(td)/'resolved')
            meta={'links':[{'path':alias,'target':target}], 'resolved':target}
            ns.reproduce_links(meta);ns.synthetic_file(meta['resolved'])
            self.assertTrue(Path(alias).is_symlink())
            self.assertEqual(Path(alias).read_bytes(),Path(target).read_bytes())
            with self.assertRaises(FileExistsError):ns.synthetic_file(meta['resolved'])

    def test_leaf_symlink_executable_created_at_resolved_target(self):
        from supervisor import namespace_module
        ns=namespace_module()
        with tempfile.TemporaryDirectory() as td, patch.object(ns,'MASKS',[td]):
            source=Path(td)/'source';source.write_bytes(b'new harmless executable')
            alias=str(Path(td)/'python3');target=str(Path(td)/'python3.13')
            ns.reproduce_links({'links':[{'path':alias,'target':target}],'resolved':target})
            fd=os.open(source,os.O_RDONLY)
            try:ns.synthetic_executable(target,fd,c.sha(source))
            finally:os.close(fd)
            self.assertEqual(c.sha(alias),c.sha(source))
            self.assertTrue(Path(alias).is_symlink())

    def test_rw_denial_subset_precisely_mapped(self):
        from supervisor import Audit
        raw='audit(1.001:4): apparmor="DENIED" profile="p" pid=42 operation="open" name="/c" denied_mask="{}"'
        for mask,valid in [('r',True),('w',True),('rw',True),('x',False),('',False),('rx',False)]:
            a=object.__new__(Audit);a.records=[{'raw':raw.format(mask)}];a.used=set();a.drain=lambda:None
            if valid:a.denial('p',42,'/c','rw',1000000000,1002000000,'boot')
            else:
                with self.assertRaises(ValueError):a.denial('p',42,'/c','rw',1000000000,1002000000,'boot')

    def test_thaw_failure_retries_and_attempts_other_cgroups(self):
        from hostproof import FrozenServices
        class FreezeFile:
            def write_text(self,value):
                writes.append(value)
                raise OSError('injected thaw failure')
        class Group:
            def __truediv__(self,key):return FreezeFile()
            def __str__(self):return 'failed-group'
        class Good:
            def __truediv__(self,key):return type('F',(),{'write_text':lambda self,value:None})()
            def __str__(self):return 'good-group'
        lease=object.__new__(FrozenServices);bad=Group();good=Good()
        lease.owned=[good,bad];lease.before={};lease.events=lambda path:{'frozen':'0'}
        writes=[]
        with self.assertRaisesRegex(ValueError,'HARD_FAILURE'):lease.release()
        self.assertEqual(len(writes),3);self.assertEqual(lease.owned,[bad])
        self.assertTrue(any(x.get('thawed') for x in lease.thaw_journal))



class WorkflowPolicy(unittest.TestCase):
    WF=ROOT/'.github/workflows/composite-security-acceptance-1-0-31.yml'

    def setUp(self):
        self.text=self.WF.read_text()
        self.jobs={}
        current=None
        for line in self.text.splitlines():
            if line.startswith('  ') and not line.startswith('   ') and line.rstrip().endswith(':') \
                    and self.text.index('jobs:')<self.text.index(line):
                current=line.strip()[:-1];self.jobs[current]=[]
            elif current:self.jobs[current].append(line)

    def job(self,name):
        self.assertIn(name,self.jobs);return '\n'.join(self.jobs[name])

    def test_no_skip_or_soft_fail_paths(self):
        for banned in ('continue-on-error','if: false',"if: ${{ false","self-hosted",'|| true','exit 0',
                       'cancel-in-progress: true','wpcg-composite-disposable-vm'):
            self.assertNotIn(banned,self.text,banned)
        for line in self.text.splitlines():
            if line.strip().startswith('if:'):
                self.assertEqual(line.strip(),'if: always()',line)

    def test_hosted_runners_timeouts_and_triggers(self):
        self.assertEqual(set(self.jobs),{'source','vm-primitives','vm-full-collect'})
        for name in self.jobs:
            job=self.job(name)
            self.assertIn('runs-on: ubuntu-24.04',job)
            self.assertRegex(job,r'timeout-minutes: (\d+)')
            minutes=int(__import__('re').search(r'timeout-minutes: (\d+)',job)[1])
            self.assertLessEqual(minutes,90)
        for trigger in ('workflow_dispatch:','pull_request:','push:'):
            self.assertIn(trigger,self.text)
        self.assertIn('needs: source',self.job('vm-primitives'))
        self.assertIn('needs: vm-primitives',self.job('vm-full-collect'))

    def test_jobs_really_run_the_producers(self):
        source=self.job('source')
        self.assertIn('python3 scripts/check-composite-1-0-31-pins.py',source)
        self.assertIn('python3 scripts/tests/php-fpm-confinement-composite-1-0-31-test.py',source)
        self.assertIn('host-run.sh primitives',self.job('vm-primitives'))
        full=self.job('vm-full-collect')
        self.assertIn('host-run.sh full',full)
        guest=(PKG/'vm/guest-run.sh').read_text()
        self.assertIn('KernelIntegration.test_complete_owned_abc_collection',guest)
        vm=(ACCEPT/'vm-integration.py').read_text()
        self.assertIn('from execution import collect',vm)
        self.assertIn('self.assertEqual(collect(config,root/',vm)
        for name in ('vm-primitives','vm-full-collect'):
            job=self.job(name)
            self.assertIn('test -c /dev/kvm',job)
            self.assertIn('actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9',job)
            self.assertIn('if-no-files-found: error',job)

    def test_actions_pinned_by_sha(self):
        for line in self.text.splitlines():
            if 'uses:' in line:
                self.assertRegex(line.strip(),r'^- uses: [\w./-]+@[0-9a-f]{40} # v|^uses: [\w./-]+@[0-9a-f]{40} # v')

    def test_host_launcher_fails_closed(self):
        host=(PKG/'vm/host-run.sh').read_text()
        self.assertIn('set -euo pipefail',host)
        self.assertIn('[ -c /dev/kvm ] || fail',host)
        self.assertIn('sha256sum -c',host)
        self.assertIn('accel=kvm',host)
        self.assertNotIn('tcg',host.lower().replace('refusing tcg fallback','').replace('no tcg fallback',''))
        for required in ("grep -qx 'guest.done=1'","grep -qx 'provision.rc=0'","grep -qx 'integration.rc=0'",
                         '[ "$qemu_rc" -eq 0 ] || fail','timeout --kill-after=60'):
            self.assertIn(required,host)
        self.assertIn('[REDACTED-TEST-PASSWORD]',host)
        self.assertIn('[REDACTED-TEST-PASSWORD]',(PKG/'vm/guest-run.sh').read_text())

    def test_missing_requirements_fail_the_launcher(self):
        with tempfile.TemporaryDirectory() as td:
            # An empty PATH and a missing /dev/kvm or tool must fail, never succeed.
            run=subprocess.run(['/bin/bash',str(PKG/'vm/host-run.sh'),'full',td],
                               env={'PATH':'/nonexistent'},capture_output=True,text=True,timeout=30)
            self.assertNotEqual(run.returncode,0)
            self.assertRegex(run.stderr,'/dev/kvm|missing host tool|No such file|command not found')
            run=subprocess.run(['/bin/bash',str(PKG/'vm/host-run.sh'),'bogus',td],
                               capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,2)


if __name__ == '__main__':
    unittest.main()
