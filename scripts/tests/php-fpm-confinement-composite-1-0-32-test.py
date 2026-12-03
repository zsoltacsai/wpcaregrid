#!/usr/bin/env python3
"""Offline negative contracts and real no-read probe tests. Never live proof."""
import copy
import ctypes
import errno
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path
import shutil
import signal
import socket
import stat
import subprocess
import sys
import time
sys.dont_write_bytecode = True
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / 'deploy/php-fpm-confinement/1.0.32'
ACCEPT = PKG / 'acceptance'
sys.path.insert(0, str(ACCEPT))
import composite as c
import seccomp as sec


PRODUCTION_CGROUP = '0::/system.slice/system-mysql.slice/'
DB_ANCHOR_SHA256 = 'a2e22746ea84ad44f3ad2d20efa623331691c6721fee92a4dae902f65c23728f'
DB_ANCHOR_PROVENANCE = ('root-console-measured:stg1.wpcaregrid.com:2026-12-02T22:40:03Z:'
                        'persisted-auto.cnf+sql-confirmed+running-process')


def db_unit(name):
    return ('mysql@wpcaregrid-production-restore.service' if name == 'restore'
            else 'mysql@wpcaregrid-production.service')


def db_identity(name, uuid, executable='a' * 64, *, unit=None, cgroup=None):
    unit = db_unit(name) if unit is None else unit
    if cgroup is None:
        cgroup = PRODUCTION_CGROUP + unit
    return {'uuid': uuid, 'executable_sha256': executable, 'unit': unit, 'cgroup': cgroup}


def plan():
    p = {'contract': c.CONTRACT, 'version': c.VERSION, 'run_id': 'a' * 64,
         'boot_id': 'b' * 32, 'source_sha256': 'c' * 64, 'tree_sha256': 'd' * 64,
         'profile_sha256': 'e' * 64, 'loaded_profile_sha256': 'f' * 64,
         'probe_sha256': '1' * 64, 'seccomp_filter_sha256': sec.rule()['filter_sha256'],
         'start_ns': 100, 'end_ns': 1000,
         'master_scope_checks': c.reviewed_contract()['master_scope_checks'],
         'master_scope_allow_checks': c.reviewed_contract()['master_scope_allow_checks'],
         'masked_roots': ['/etc', '/var']}
    p['plan_sha256'] = c.digest(p)
    return p


def witness(error=0, missing=None, namespace='worker'):
    ident = {'uids': [33] * 4, 'gids': [33] * 4, 'groups': [33], 'label': 'unconfined',
             'caps': {k: '0000000000000000' for k in ('CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb')},
             'mnt_ns': 'mnt:[2]'}
    ns = 'mnt:[2]' if namespace == 'worker' else 'mnt:[1]'
    meta = {'objects': [{'path': '/', 'mode': 0o40755, 'uid': 0, 'gid': 0,
                         'acl': 'user::rwx\ngroup::r-x\nother::r-x\n'}],
            'links': [], 'missing': missing, 'alias_scan_complete': True, 'mnt_ns': ns}
    call = {**copy.deepcopy(ident), 'mnt_ns': ns}
    return {'worker': copy.deepcopy(ident), 'namespace': namespace, 'pre': copy.deepcopy(meta),
            'post': copy.deepcopy(meta), 'call': {'identity': call, 'errno': error, 't0': 200, 't1': 300},
            'host': {'before': copy.deepcopy(meta), 'after': copy.deepcopy(meta)}}


CHECK = {'profile': 'wpcaregrid-nginx', 'path': '/etc/secret', 'access': 'r', 'expect': 'deny'}


def kernel(synthetic=True):
    p = plan()
    return {'binding': c.binding(p), 'synthetic': synthetic, 'profile': CHECK['profile'],
            'label': CHECK['profile'] + ' (enforce)', 'profile_sha256': p['profile_sha256'],
            'loaded_profile_sha256': p['loaded_profile_sha256'], 'uid0_probe': False,
            'uid': 33, 'caps': '0000000000000000', 'fds': [0, 1, 2],
            'path': CHECK['path'], 'access': 'r', 'baseline_errno': 0, 'errno': errno.EACCES,
            't0': 400, 't1': 500, 'namespace': 'mnt:[2]' if synthetic else 'mnt:[1]',
            'host_namespace': 'mnt:[1]', 'private_rprivate': True,
            'masked_roots': p['masked_roots'], 'namespace_plan_sha256': p['plan_sha256'], 'pid': 42,
            'audit': {'profile': CHECK['profile'], 'pid': 42, 'boot_id': p['boot_id'],
                      'path': CHECK['path'], 'access': 'r', 'time_ns': 450, 'serial': '1:2:3',
                      'timestamp_precision_ns': c.AUDIT_COARSE_CLOCK_SLACK_NS + 1000000}}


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

    def test_owner_check_amendment_is_exact_and_keeps_private_keys_denied(self):
        ch = c.checks()
        self.assertNotIn('wpcaregrid-nginx:other-domain-tls-denied', ch)
        pub = ch['wpcaregrid-nginx:other-domain-public-certificate-readable']
        self.assertEqual((pub['expect'], pub['access'], pub['path']),
                         ('allow', 'r', '/etc/letsencrypt/archive/other.example/fullchain1.pem'))
        key = ch['wpcaregrid-nginx:other-domain-tls-private-key-denied']
        self.assertEqual((key['expect'], key['access'], key['path']),
                         ('deny', 'r', '/etc/letsencrypt/archive/other.example/privkey1.pem'))
        required = c.reviewed_contract()['required_nonabsent_checks']
        self.assertIn('wpcaregrid-nginx:other-domain-tls-private-key-denied', required)
        self.assertIn('Owner decision', c.reviewed_contract()['check_amendments']['owner_decision'])
        base = c.read_json(PKG / 'contract.json')
        for mutate, reason in (
                (lambda a: a['replace']['wpcaregrid-nginx:other-domain-tls-denied'].update(path='/etc/shadow'), 'changes its target'),
                (lambda a: a['add'][0].update(expect='allow'), 'exact deny row'),
                (lambda a: a.update(owner_decision=''), 'without owner decision'),
                (lambda a: a['add'].append(dict(a['add'][0])), 'collides')):
            doc = copy.deepcopy(base); mutate(doc['check_amendments'])
            real = c.read_json
            with patch.object(c, 'read_json', side_effect=lambda p: doc if str(p).endswith('contract.json') else real(p)):
                with self.assertRaisesRegex(ValueError, reason):
                    c.checks()

    def test_seccomp_netlink_contract_replaces_the_withdrawn_amendment(self):
        contract = c.reviewed_contract()
        self.assertNotIn('netlink_socket_amendment', contract)
        rule = c.seccomp_rule()
        self.assertIn('Owner decision', rule['owner_decision'])
        self.assertEqual(rule['mechanism'], 'seccomp')
        self.assertEqual(rule['arch'], 'x86_64')
        self.assertEqual(rule['syscall'], 'socket')
        self.assertEqual(rule['family'], 'AF_NETLINK')
        self.assertEqual(rule['action'], 'create')
        self.assertEqual(rule['errno'], 'EPERM')
        self.assertEqual(rule['filter_sha256'], c.sha(PKG / rule['filter_file']))
        self.assertEqual(len(sec.program_bytes()), rule['filter_instructions'] * 8)
        self.assertTrue(rule['install_path'].startswith('/usr/lib/wpcaregrid/seccomp/'))
        self.assertEqual(rule['chain'], [
            '/usr/bin/setpriv --seccomp-filter <filter> --no-new-privs '
            '--bounding-set=-all --inh-caps=-all --ambient-caps=-all '
            '--reuid www-data --regid www-data --init-groups --',
            '/usr/bin/aa-exec -p <profile> --'])
        self.assertNotIn('runuser', ' '.join(rule['chain']))
        self.assertIn('pam_audit.c', rule['credential_drop'])
        self.assertIn('setpriv', rule['credential_drop'])
        self.assertIn('--bounding-set=-all', rule['credential_drop'])
        self.assertEqual(rule['credential_identity'], {
            'user': 'www-data', 'group': 'www-data', 'uid': 33, 'gid': 33,
            'uid_gid_fields': ['real', 'effective', 'saved', 'fs'],
            'supplementary_groups': [33],
            'capability_sets': ['CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb'],
            'zero_capabilities': True, 'no_new_privs': 1})
        self.assertEqual(rule['util_linux']['pinned_series'], '2.41.3-3ubuntu2')
        self.assertEqual(rule['util_linux']['package_source'],
                         'ubuntu-signed-archive-bundle-v1')
        self.assertNotIn('apt_snapshot', rule['util_linux'])
        self.assertEqual(rule['util_linux']['setpriv_options'], [
            '--seccomp-filter', '--no-new-privs', '--bounding-set', '--inh-caps',
            '--ambient-caps', '--reuid', '--regid', '--init-groups'])
        self.assertIn('setpriv_credential_drop_reaches_the_exact_uid_gid_groups',
                      rule['required_evidence'])
        self.assertIn('setpriv_credential_drop_zeroes_every_capability_set',
                      rule['required_evidence'])
        matrix = c.read_json(ACCEPT / 'legacy-matrix.json')
        for profile in rule['profiles']:
            rows = [row for row in matrix['profiles'][profile]['network_checks']
                    if row.get('family') == 'AF_NETLINK']
            self.assertEqual(len(rows), 1, profile)
            self.assertEqual((rows[0]['id'], rows[0]['action'], rows[0]['type'], rows[0]['expect']),
                             ('netlink-raw-create', 'create', 'SOCK_RAW', 'deny'))
        self.assertEqual(len(c.checks()), sum(len(s['checks']) for s in matrix['profiles'].values()) +
                         len(contract['check_amendments']['add']))
        # The filter pin is part of every plan and cannot be supplied by a caller.
        p = plan()
        p['seccomp_filter_sha256'] = '0' * 64
        p['plan_sha256'] = c.digest({k: v for k, v in p.items() if k != 'plan_sha256'})
        with self.assertRaisesRegex(ValueError, 'seccomp filter pin'):
            c.validate_plan(p)
        self.assertFalse(contract['deployment_consumption_enabled'])
        self.assertIsNone(contract['owner_acceptance'])
        self.assertEqual(contract['database_policy']['sha256'], DB_ANCHOR_SHA256)
        self.assertEqual(contract['database_policy']['provenance'], DB_ANCHOR_PROVENANCE)
        self.assertEqual(contract['live_acceptance'], 'NOT_RUN')

    def test_all_live_false_and_optional_entries_retained(self):
        matrix = c.read_json(ACCEPT / 'legacy-matrix.json')
        expected = sum(len(s['checks']) for s in matrix['profiles'].values())
        amendments = c.reviewed_contract()['check_amendments']
        self.assertEqual(len(c.checks()), expected + len(amendments['add']))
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
        for acl, mode, gid in (
                ('user::rwx\ngroup::rwx\nother::rwx\n', 0o40777, 0),
                ('user::rwx\ngroup::rwx\nother::---\n', 0o40770, 33)):
            w = witness()
            for stage in ('pre', 'post'):
                w[stage]['objects'][0].update(mode=mode, gid=gid, acl=acl)
            with self.assertRaisesRegex(ValueError, 'writable ancestor'):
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


def acl_mode(text, kind=stat.S_IFDIR, special=0):
    """Derive st_mode permission bits from an access ACL, as Linux does."""
    access = text.split('default:', 1)[0]
    perms = {}
    for line in access.split('\n'):
        parts = line.split('\t', 1)[0].split(':')
        if len(parts) == 3 and parts[1] == '' and parts[0] in {'user', 'group', 'other', 'mask'}:
            value = parts[2]
            perms[parts[0]] = ((4 if value[0] == 'r' else 0) |
                               (2 if value[1] == 'w' else 0) |
                               (1 if value[2] == 'x' else 0))
    group = perms.get('mask', perms['group'])
    return kind | special | (perms['user'] << 6) | (group << 3) | perms['other']


WORKER_ACL = {'pid': 7, 'uids': [33] * 4, 'gids': [33] * 4, 'groups': [33]}


def frozen_acl(worker=None):
    worker = copy.deepcopy(WORKER_ACL if worker is None else worker)
    return {'/sys/fs/cgroup/system.slice/fixture.service':
            {'events': {'frozen': '1'}, 'pids': [worker['pid']],
             'identities': [worker]}}


# The exact access and default entries measured on the production host for
# /var/www/wpcaregrid/bootstrap/cache (deploy:deploy, mode 0775).
LEGACY_CACHE_ACL = (
    'user::rwx\nuser:33:rwx\nuser:1000:rwx\ngroup::rwx\nmask::rwx\nother::r-x\n'
    'default:user::rwx\ndefault:user:33:rwx\ndefault:user:1000:rwx\n'
    'default:group::---\ndefault:mask::rwx\ndefault:other::---\n')
LEGACY_CACHE = '/var/www/wpcaregrid/bootstrap/cache'


def acl_object(acl, path, uid=1000, gid=1000, kind=stat.S_IFDIR, nlink=2, special=0):
    return {'path': path, 'mode': acl_mode(acl, kind, special), 'uid': uid, 'gid': gid,
            'nlink': nlink, 'acl': acl}


def acl_meta(acl=LEGACY_CACHE_ACL, missing=LEGACY_CACHE + '/config.php', uid=1000, gid=1000):
    meta = {'objects': [acl_object('user::rwx\ngroup::r-x\nother::r-x\n', '/', uid=0, gid=0),
                        acl_object(acl, LEGACY_CACHE, uid=uid, gid=gid)],
            'links': [], 'missing': missing,
            'resolved': LEGACY_CACHE if missing is not None else LEGACY_CACHE + '/config.php',
            'alias_scan_complete': True, 'mnt_ns': 'mnt:[2]'}
    return meta


def acl_witness(error, meta, path=None, access='r', optional=True):
    w = witness(error, meta['missing'])
    w['worker']['pid'] = 7
    w['pre'], w['post'] = copy.deepcopy(meta), copy.deepcopy(meta)
    for stage in ('pre', 'post'):
        w[stage]['mnt_ns'] = 'mnt:[2]'
    w['call']['identity']['mnt_ns'] = 'mnt:[2]'
    w['namespace'] = 'worker'
    check = {**CHECK, 'path': path or (LEGACY_CACHE + '/config.php'),
             'access': access, 'optional': optional}
    if check['access'] == 'x':
        check['optional'] = False
    return check, w


class AclModel(unittest.TestCase):
    def model(self, acl=LEGACY_CACHE_ACL, uid=1000, gid=1000, kind=stat.S_IFDIR):
        return c.acl_model(acl_object(acl, LEGACY_CACHE, uid=uid, gid=gid, kind=kind))

    def test_measured_legacy_cache_acl_grants_named_user_33_write_and_search(self):
        model = self.model()
        self.assertEqual(c.acl_effective(model, 33, 33, [33]), 0o7)
        self.assertEqual(c.acl_effective(model, 33, 1000, []), 0o7)   # named user wins
        self.assertEqual(c.acl_effective(model, 1000, 1000, []), 0o7)  # owner entry
        self.assertEqual(c.acl_effective(model, 1001, 1000, []), 0o7)  # owning-group entry
        self.assertTrue(c.ancestor_search(acl_meta(), WORKER_ACL))

    def test_measured_legacy_cache_ancestor_requires_frozen_services(self):
        meta = acl_meta()
        with self.assertRaisesRegex(ValueError, 'writable ancestor'):
            c.secure_metadata(meta, WORKER_ACL)
        meta['frozen_services'] = frozen_acl()
        c.secure_metadata(meta, WORKER_ACL)

    def test_measured_legacy_cache_row_is_absent_only_with_frozen_services(self):
        meta = acl_meta()
        check, w = acl_witness(errno.ENOENT, meta)
        with self.assertRaisesRegex(ValueError, 'writable ancestor'):
            c.classify(check, w)
        w['pre']['frozen_services'] = frozen_acl(w['worker'])
        w['post']['frozen_services'] = frozen_acl(w['worker'])
        self.assertEqual(c.classify(check, w), 'absent')
        self.assertEqual(w['pre']['objects'][-1]['acl'], LEGACY_CACHE_ACL)

    def test_negative_mask_denies_named_user_write_and_search(self):
        acl = ('user::rwx\nuser:33:rwx\t#effective:r-x\nuser:1000:rwx\t#effective:r-x\n'
               'group::rwx\t#effective:r-x\nmask::r-x\nother::r-x\n')
        model = self.model(acl)
        self.assertEqual(c.acl_effective(model, 33, 33, [33]), 0o5)
        meta = acl_meta(acl)
        c.secure_metadata(meta, WORKER_ACL)  # no frozen alternative needed
        no_search = acl.replace('mask::r-x', 'mask::r--').replace(
            '\t#effective:r-x', '\t#effective:r--')
        self.assertFalse(c.ancestor_search(acl_meta(no_search), WORKER_ACL))
        c.secure_metadata(acl_meta(no_search), WORKER_ACL)

    def test_named_user_precedence_ignores_group_and_other(self):
        acl = 'user::rwx\nuser:33:---\ngroup::rwx\nmask::rwx\nother::rwx\n'
        model = self.model(acl)
        self.assertEqual(c.acl_effective(model, 33, 33, [33]), 0)
        self.assertEqual(c.acl_effective(model, 34, 1000, []), 0o7)
        c.secure_metadata(acl_meta(acl), WORKER_ACL)

    def test_group_entry_union_is_then_limited_by_mask(self):
        acl = ('user::rwx\ngroup::r--\ngroup:44:-w-\nmask::rw-\nother::---\n')
        model = self.model(acl, uid=1000, gid=33)
        self.assertEqual(c.acl_effective(model, 33, 33, [44]), 0o6)
        worker44 = {**WORKER_ACL, 'groups': [33, 44]}
        with self.assertRaisesRegex(ValueError, 'writable ancestor'):
            c.secure_metadata(acl_meta(acl, gid=33), worker44)
        narrowed = acl.replace('mask::rw-', 'mask::r--')
        model = self.model(narrowed, uid=1000, gid=33)
        self.assertEqual(c.acl_effective(model, 33, 33, [44]), 0o4)
        c.secure_metadata(acl_meta(narrowed, gid=33), worker44)
        group_only = 'user::rwx\ngroup::rwx\nmask::r-x\nother::r-x\n'
        self.assertEqual(c.acl_effective(self.model(group_only, gid=33), 33, 33, [33]), 0o5)
        c.secure_metadata(acl_meta(group_only, gid=33), WORKER_ACL)

    def test_owner_entry_is_not_masked(self):
        model = self.model('user::rwx\ngroup::---\nmask::---\nother::---\n', uid=33)
        self.assertEqual(c.acl_effective(model, 33, 33, [33]), 0o7)

    def test_default_acl_never_grants_current_access(self):
        acl = ('user::rwx\nuser:33:r-x\ngroup::---\nmask::r-x\nother::---\n'
               'default:user::rwx\ndefault:user:33:rwx\ndefault:group::---\n'
               'default:mask::rwx\ndefault:other::---\n')
        model = self.model(acl)
        self.assertEqual(c.acl_effective(model, 33, 33, [33]), 0o5)
        self.assertEqual(model['default']['named_users'], {33: 0o7})
        c.secure_metadata(acl_meta(acl), WORKER_ACL)

    def test_malformed_unknown_duplicate_and_inconsistent_acl_rejected(self):
        cases = [
            ('user::rwx\ngroup::r-x\nother::r-x\nuser:33:rwx\n', 0o40755, 'mask'),
            ('user::rwx\nuser:33:rwx\ngroup::r-x\nmask::rwx\nother::r-x\nuser:33:rwx\n',
             0o40755, 'duplicate'),
            ('owner::rwx\ngroup::r-x\nother::r-x\n', 0o40755, 'tag'),
            ('user::rwx\ngroup::r-x\nother::r-x\nuser:www-data:r--\nmask::r--\n',
             0o40755, 'numeric'),
            ('user::rwx\ngroup::r-x\nother::r-x\nmask:33:r--\n', 0o40755, 'named'),
            ('user::rw\ngroup::r-x\nother::r-x\n', 0o40755, 'permission'),
            ('user::rwx\ngroup::r-x\nother::r-x\n', 0o40655, 'mode'),
            ('user::rwx\ngroup::r-x\nother::r-x\n', 0o40754, 'mode'),
            ('user::rwx\ngroup::rwx\nmask::r-x\nother::r-x\n', 0o40775, 'mode'),
            ('user::rwx\nuser:33:rwx\t#effective:rwx\ngroup::r-x\nmask::r-x\nother::r-x\n',
             0o40755, 'effective'),
            ('user::rwx\t#effective:rwx\ngroup::r-x\nother::r-x\n', 0o40755, 'annotation'),
            ('user::rwx\r\ngroup::r-x\r\nother::r-x\r\n', 0o40755, 'ACL'),
            ('user::rwx\ngroup::r-x\nother::r-x\x00\n', 0o40755, 'ACL'),
            ('', 0o40755, 'ACL'),
        ]
        for text, mode, reason in cases:
            with self.subTest(reason=reason, text=text):
                with self.assertRaisesRegex(ValueError, reason):
                    c.parse_acl(text, mode)

    def test_default_acl_rules_are_directory_only_and_complete(self):
        with self.assertRaisesRegex(ValueError, 'non-directory'):
            c.parse_acl('user::rwx\ngroup::r-x\nother::r-x\ndefault:user::rwx\n',
                        stat.S_IFREG | 0o755)
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            c.parse_acl('user::rwx\ngroup::r-x\nother::r-x\ndefault:user::rwx\n',
                        0o40755)
        with self.assertRaisesRegex(ValueError, 'mask'):
            c.parse_acl('user::rwx\ngroup::r-x\nother::r-x\ndefault:user::rwx\n'
                        'default:user:33:rwx\ndefault:group::---\ndefault:other::---\n',
                        0o40755)
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            c.parse_acl('user::rwx\ngroup::r-x\nother::r-x\ndefault:user::rwx\n'
                        'default:group::r-x\ndefault:other::r-x\ndefault:other::---\n',
                        0o40755)

    def test_verifier_rederives_and_ignores_a_precomputed_effective_claim(self):
        meta = acl_meta(LEGACY_CACHE_ACL)
        meta['worker_effective'] = {'uid': 33, 'permissions': 'r-x'}
        check, w = acl_witness(errno.ENOENT, meta)
        with self.assertRaisesRegex(ValueError, 'writable ancestor'):
            c.classify(check, w)

    def test_acl_analysis_does_not_rewrite_measured_text(self):
        meta = acl_meta()
        before = copy.deepcopy(meta)
        model = c.acl_model(meta['objects'][-1])
        self.assertEqual(meta, before)
        self.assertEqual(model['access']['named_users'], {33: 0o7, 1000: 0o7})
        self.assertEqual(model['default']['mask'], 0o7)

    @unittest.skipUnless(shutil.which('getfacl') and shutil.which('setfacl'),
                         'POSIX ACL tools unavailable')
    def test_installed_getfacl_shape_parses_and_rederives_negative_mask(self):
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td) / 'cache'
            cache.mkdir()
            subprocess.run(['setfacl', '-m', 'u:33:rwx,g:0:r-x,m::r-x,'
                            'd:u:33:rwx,d:g::---,d:o::---,d:m::r-x', str(cache)],
                           check=True, capture_output=True, timeout=10)
            text = subprocess.run(['getfacl', '-cpn', '--', str(cache)],
                                  check=True, capture_output=True, timeout=10).stdout.decode()
            info = cache.stat()
            model = c.acl_model({'acl': text, 'mode': info.st_mode,
                                 'uid': info.st_uid, 'gid': info.st_gid})
            self.assertIn('#effective:', text)
            self.assertEqual(c.acl_effective(model, 33, 33, [33]), 0o5)
            self.assertEqual(model['default']['named_users'], {33: 0o7})
            self.assertIsNotNone(model['default']['mask'])

    def test_ancestor_execute_is_rederived_from_acls(self):
        meta = {'objects': [acl_object('user::rwx\ngroup::r-x\nother::r-x\n', '/', uid=0, gid=0),
                            acl_object('user::rwx\ngroup::---\nother::---\n', '/etc', uid=0, gid=0),
                            acl_object('user::rw-\ngroup::r--\nother::---\n', '/etc/secret',
                                       uid=0, gid=0, kind=stat.S_IFREG, nlink=1)],
                'links': [], 'missing': None, 'resolved': '/etc/secret',
                'alias_scan_complete': True}
        self.assertFalse(c.ancestor_search(meta, WORKER_ACL))
        for error, expected in ((errno.EACCES, 'masked'), (0, None)):
            check, w = acl_witness(error, meta, path='/etc/secret', optional=False)
            if expected:
                self.assertEqual(c.classify(check, w), expected)
            else:
                with self.assertRaisesRegex(ValueError, 'ancestor search'):
                    c.classify(check, w)

    def test_target_execute_bit_is_part_of_x_ok(self):
        meta = {'objects': [acl_object('user::rwx\ngroup::r-x\nother::r-x\n', '/', uid=0, gid=0),
                            acl_object('user::rw-\ngroup::r--\nother::r--\n', '/etc/script',
                                       uid=0, gid=0, kind=stat.S_IFREG, nlink=1)],
                'links': [], 'missing': None, 'resolved': '/etc/script',
                'alias_scan_complete': True}
        self.assertFalse(c.ancestor_search(meta, WORKER_ACL, include_target=True))
        self.assertTrue(c.ancestor_search(meta, WORKER_ACL))
        check, w = acl_witness(errno.EACCES, meta, path='/etc/script', access='x')
        self.assertEqual(c.classify(check, w), 'masked')


class Kernel(unittest.TestCase):
    def test_component_shape_accepts_bound_synthetic_unit_fixture(self):
        c.verify_kernel(kernel(), CHECK, plan(), synthetic=True)

    def test_audit_window_allows_only_the_bounded_coarse_clock_lag(self):
        base = kernel()
        t0, slack = base['t0'], c.AUDIT_COARSE_CLOCK_SLACK_NS
        for lag, ok in ((2_000_000, True), (slack + 1_000_000 - 1, True), (slack + 1_000_000, False)):
            k = kernel(); k['audit']['time_ns'] = t0 - lag
            if ok:
                c.verify_kernel(k, CHECK, plan(), synthetic=True)
            else:
                with self.assertRaisesRegex(ValueError, 'unattributed kernel denial'):
                    c.verify_kernel(k, CHECK, plan(), synthetic=True)
        for bad in (1, 1000000, slack, slack + 2_000_000, None):
            k = kernel(); k['audit']['timestamp_precision_ns'] = bad
            if bad is None:
                del k['audit']['timestamp_precision_ns']
            with self.assertRaises((ValueError, KeyError)):
                c.verify_kernel(k, CHECK, plan(), synthetic=True)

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
        for key, val in (('pid', 99), ('time_ns', 400 - 20_000_000), ('time_ns', 501), ('path', '/other'),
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
        for base, (role, profile) in zip((100, 200), matrix['role_profiles'].items()):
            master_uid = 0 if role == 'nginx' else 33   # reviewed units
            for pid, ppid, uid in ((base, 1, master_uid), (base + 1, base, 33), (base + 2, base, 33)):
                processes.append({'pid': pid, 'ppid': ppid, 'starttime': pid * 10,
                                  'label': profile + ' (enforce)', 'unit': matrix['role_units'][role],
                                  'exe': '/usr/sbin/nginx' if role == 'nginx' else '/usr/sbin/php-fpm8.5',
                                  'uids': [uid] * 4, 'gids': [uid] * 4,
                                  'cgroup': '0::/system.slice/' + matrix['role_units'][role]})
        return {'processes': processes}, matrix

    def test_reviewed_masters_and_workers_required(self):
        raw, matrix = self.services()
        roles = self.bridge.validate_services(raw, matrix)
        self.assertEqual(roles['production']['master']['uids'], [33] * 4)
        self.assertEqual(roles['nginx']['master']['uids'], [0] * 4)
        for index in range(len(raw['processes'])):
            if raw['processes'][index]['ppid'] != 1:
                continue  # removing one of two workers is still a valid pool
            changed = copy.deepcopy(raw)
            changed['processes'].pop(index)
            with self.assertRaises(ValueError):
                self.bridge.validate_services(changed, matrix)
        for pid, uid in ((200, 0), (100, 33)):
            changed = copy.deepcopy(raw)
            for process in changed['processes']:
                if process['pid'] == pid:
                    process['uids'] = process['gids'] = [uid] * 4
            with self.assertRaisesRegex(ValueError, 'master differs from reviewed unit'):
                self.bridge.validate_services(changed, matrix)
        changed = copy.deepcopy(raw)
        changed['processes'][-1]['ppid'] = 1   # a second "master"
        with self.assertRaisesRegex(ValueError, 'master or worker'):
            self.bridge.validate_services(changed, matrix)
        changed = copy.deepcopy(raw)
        for process in changed['processes']:
            if process['pid'] == 201:
                process['uids'] = [0] * 4
        with self.assertRaisesRegex(ValueError, 'worker credentials'):
            self.bridge.validate_services(changed, matrix)

    def test_live_master_attestation_requires_zero_capabilities(self):
        raw, matrix = self.services()
        zero = {k: '0000000000000000' for k in ('CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb')}
        def ident(caps=None, uids=None):
            def fake(pid):
                process = next(p for p in raw['processes'] if p['pid'] == pid)
                role = 'nginx' if pid < 200 else 'production'
                spec = c.reviewed_contract()['service_masters'][role]
                return {'pid': pid, 'start_ticks': process['starttime'], 'label': process['label'],
                        'exe': process['exe'], 'uids': (uids if uids and role == 'production' else process['uids']),
                        'gids': process['gids'], 'groups': [], 'cgroup': process['cgroup'] + '\n',
                        'caps': ({**zero, **caps} if caps and role == 'production' else
                                 zero if spec['zero_capabilities'] else dict(spec['capability_policy'])),
                        'mnt_ns': 'mnt:[1]', 'no_new_privs': 1 if spec['no_new_privs'] else 0}
            return fake
        doc = {'binding': c.binding(plan()), 'raw': raw}
        with patch.object(self.bridge, 'identity', side_effect=ident()):
            attestation = self.bridge.attest_service_masters(doc, plan())
        self.bridge.verify_service_masters(attestation, doc, plan())
        for caps in ({'CapEff': '0000000000000001'}, {'CapPrm': '0000000000200000'},
                     {'CapAmb': '0000000000000400'}, {'CapInh': '0000000000000001'}):
            with self.subTest(caps=caps), patch.object(self.bridge, 'identity', side_effect=ident(caps=caps)):
                with self.assertRaisesRegex(ValueError, 'root or holds capabilities'):
                    self.bridge.attest_service_masters(doc, plan())
        with patch.object(self.bridge, 'identity', side_effect=ident(uids=[0] * 4)):
            with self.assertRaisesRegex(ValueError, 'identity differs'):
                self.bridge.attest_service_masters(doc, plan())
        forged = copy.deepcopy(attestation)
        forged['masters']['production']['caps']['CapEff'] = '0000000000000001'
        with self.assertRaisesRegex(ValueError, 'capability attestation'):
            self.bridge.verify_service_masters(forged, doc, plan())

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
        for profile in ('wpcaregrid-php-cli-production-build',
                        'wpcaregrid-php-cli-production-deploy',
                        'wpcaregrid-php-cli-production-phase2b'):
            rows = {entry['spec']['action']: entry['spec'] for key, entry in catalog[profile].items()
                    if key.startswith('net:netlink-raw-')}
            self.assertEqual(set(rows), {'create'})
            self.assertEqual(rows['create']['expect'], 'deny')


class OwnedTransients(unittest.TestCase):
    """The SCM sender is our own transient: end it before the frozen inventory."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('composite_live_runtime_test',
                                                      ACCEPT / 'live-runtime.py')
        cls.live = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.live)

    def resources(self):
        resources = object.__new__(self.live.Resources)
        resources.plan = plan()
        resources.paths, resources.sockets, resources.socket_inodes = [], [], []
        resources.children, resources.stopped = [], []
        resources.mount_before = Path('/proc/self/mountinfo').read_text()
        resources.fds_before, resources.unit_before = {}, []
        return resources

    @staticmethod
    def start_ticks(pid):
        return int(Path('/proc/%d/stat' % pid).read_text().rsplit(')', 1)[1].split()[19])

    @classmethod
    def fake_identity(cls, pid):
        # The host running these source tests has no AppArmor LSM, so /proc/PID/attr/current
        # is unreadable here. Only the recorded (pid, start_ticks) lifetime matters.
        return {'pid': pid, 'start_ticks': cls.start_ticks(pid), 'uids': [33] * 4,
                'gids': [33] * 4, 'groups': [33], 'label': 'unconfined'}

    def transient(self):
        sender = {'pid': 10, 'start_ticks': 20, 'uids': [33] * 4, 'gids': [33] * 4,
                  'groups': [33], 'label': 'unconfined'}
        return {'pid': 10, 'start_ticks': 20, 'phase': 'before-after-inventory',
                'end': 'terminated', 'end_ns': 500, 'identity': dict(sender)}, sender

    def live_document(self):
        record, sender = self.transient()
        return {'children_stopped': [record], 'dynamic': {'sender': sender},
                'after': {'raw': {'collected_start_ns': 600,
                                  'processes': [{'pid': 1, 'starttime': 5}]}}}

    def test_stop_children_reaps_the_recorded_child_and_keeps_the_identity(self):
        if not hasattr(os, 'fork'):
            self.skipTest('POSIX fork required')
        resources = self.resources()
        pid = os.fork()
        if pid == 0:
            try:
                time.sleep(60)
            finally:
                os._exit(0)
        resources.children.append((pid, self.start_ticks(pid)))
        with patch.object(self.live, 'identity', side_effect=self.fake_identity):
            stopped = resources.stop_children('before-after-inventory')
        self.assertEqual([r['pid'] for r in stopped], [pid])
        self.assertEqual(stopped[0]['end'], 'terminated')
        self.assertEqual(stopped[0]['identity']['pid'], pid)
        self.assertEqual(stopped[0]['identity']['start_ticks'], stopped[0]['start_ticks'])
        self.assertEqual(resources.children, [])
        self.assertEqual(resources.stopped, stopped)
        self.assertEqual(resources.stop_children('before-after-inventory'), [])

    def test_reused_pid_is_never_signalled(self):
        if not hasattr(os, 'fork'):
            self.skipTest('POSIX fork required')
        resources = self.resources()
        pid = os.fork()
        if pid == 0:
            try:
                time.sleep(60)
            finally:
                os._exit(0)
        try:
            resources.children.append((pid, self.start_ticks(pid) + 1))
            with patch.object(self.live, 'identity', side_effect=self.fake_identity):
                with self.assertRaisesRegex(ValueError, 'PID reused'):
                    resources.stop_children('before-after-inventory')
            self.assertEqual(os.waitpid(pid, os.WNOHANG), (0, 0))
        finally:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)

    def test_finish_carries_the_stopped_lifetimes(self):
        resources = self.resources()
        with patch.object(self.live.Resources, 'units', return_value=[]), \
             patch.object(self.live.Resources, 'fds', return_value={}):
            cleanup = resources.finish(True)
        self.assertEqual(cleanup['children_stopped'], [])
        self.assertTrue(cleanup['audit_capture_complete'])

    def test_verifier_accepts_the_attributed_sender(self):
        live = self.live_document()
        c.verify_owned_transients({'children_stopped': list(live['children_stopped'])}, live)

    def test_verifier_rejects_contamination_or_unattributed_lifetime(self):
        for mutate, message in (
                (lambda live: live.update(children_stopped=[]), 'not recorded'),
                (lambda live: live['children_stopped'][0].update(end_ns=700), 'alive at the after-inventory'),
                (lambda live: live['after']['raw']['processes'].append({'pid': 10, 'starttime': 20}),
                 'present in the after-inventory'),
                (lambda live: live['dynamic'].update(sender={'pid': 11, 'start_ticks': 21}),
                 'not attributed'),
                (lambda live: live['children_stopped'][0].update(phase='cleanup'),
                 'not attributed'),
                (lambda live: live['children_stopped'][0].pop('end'), 'record shape'),
                (lambda live: live['children_stopped'][0].update(
                    identity={'pid': 10, 'start_ticks': 20, 'uids': [0] * 4, 'gids': [0] * 4,
                              'label': 'unconfined'}), 'identity differs from the recorded SCM sender')):
            with self.subTest(message=message):
                live = self.live_document()
                mutate(live)
                with self.assertRaisesRegex(ValueError, message):
                    c.verify_owned_transients({'children_stopped': list(live['children_stopped'])}, live)

    def test_verifier_rejects_cleanup_that_drops_the_lifetime(self):
        live = self.live_document()
        with self.assertRaisesRegex(ValueError, 'cleanup did not carry'):
            c.verify_owned_transients({'children_stopped': []}, live)

    def test_failed_collection_retains_the_exact_verifier_input(self):
        """A failure artifact can be replayed: the verifier input is written first.

        evidence.json/result.json stay success-only. The reproduction file carries
        the same plan/rows/cleanup/live and no result token, so it is never
        mistaken for a PASS.
        """
        execution = (ACCEPT / 'execution.py').read_text()
        verify = execution.index('verify_candidate(plan,rows,cleanup,live)')
        write = execution.index("exclusive_json(output/'verifier-input.json'")
        self.assertLess(write, verify)
        self.assertLess(verify, execution.index("exclusive_json(output/'result.json'"))
        self.assertNotIn("'result':CONTRACT", execution[write:verify])
        runner = (ACCEPT / 'runner.py').read_text()
        self.assertIn("data['plan'], data['rows'], data['cleanup'], data.get('live')", runner)

    def test_source_ends_owned_children_before_the_frozen_after_inventory(self):
        execution = (ACCEPT / 'execution.py').read_text()
        stop = execution.index("resources.stop_children('before-after-inventory')")
        self.assertLess(execution.index("runtime.collect_database(plan,credential_fd,audit,groups)"), stop)
        self.assertLess(stop, execution.index("inv_after=runtime.bridge().collect_inventory(plan)"))
        self.assertLess(execution.index("inv_after=runtime.bridge().collect_inventory(plan)"),
                        execution.index("live['thaw']=frozen.release()"))
        self.assertLess(execution.index("live['frozen_services']=frozen.snapshot()"),
                        execution.index("inv_after=runtime.bridge().collect_inventory(plan)"))
        self.assertIn("'children_stopped': self.stopped", (ACCEPT / 'live-runtime.py').read_text())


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

    def test_abstract_constraint_accepts_either_field_but_never_neither(self):
        name = 'wpcg-composite-' + 'c' * 64
        base = ('type=AVC msg=audit(1796155744.082:1338): apparmor="DENIED" operation="connect" class="net" '
                'profile="wpcaregrid-nginx" pid=17947 comm="nginx" family="unix" sock_type="stream" protocol=0 %s')
        cons = {op: {'_any': [('addr', {'@' + name, name}), ('peer_addr', {'@' + name, name})]} for op in ('connect',)}
        t = 1796155744082000000
        def run(extra):
            a = self.s.Audit.__new__(self.s.Audit)
            a.records = [{'raw': base % extra}]; a.used = set(); a.drain = lambda: None
            return a.denial('wpcaregrid-nginx', 17947, None, 'connect', t, t + 1000, 'b',
                            operations={'connect'}, constraints=cons)
        self.assertEqual(run('addr="@%s"' % name)['pid'], 17947)
        self.assertEqual(run('addr=none peer_addr="@%s"' % name)['pid'], 17947)
        self.assertEqual(run('peer_addr="@%s"' % name)['pid'], 17947)
        for bad in ('addr=none', 'addr=none peer_addr="@other"', 'addr="@other" peer_addr="@' + name[:-1] + 'x"'):
            with self.assertRaisesRegex(ValueError, 'audit field substitution'):
                run(bad)

    def test_amendment_replacement_must_be_a_listed_deny_to_allow_flip(self):
        base = c.read_json(PKG / 'contract.json')
        for mutate, reason in (
                (lambda a: a.update(allowed_replacements=[]), 'not a listed deny-to-allow'),
                (lambda a: a['replace']['wpcaregrid-nginx:other-domain-tls-denied'].update(expect='deny'),
                 'not a listed deny-to-allow')):
            doc = copy.deepcopy(base); mutate(doc['check_amendments'])
            real = c.read_json
            with patch.object(c, 'read_json', side_effect=lambda p: doc if str(p).endswith('contract.json') else real(p)):
                with self.assertRaisesRegex(ValueError, reason):
                    c.checks()

    def test_inherited_socket_amendment_is_narrow(self):
        deny = lambda f, a: {'expect': 'deny', 'family': f, 'action': a, 'type': 'SOCK_STREAM'}
        self.assertTrue(c.inherited_socket_applies(deny('AF_INET', 'bind')))
        self.assertTrue(c.inherited_socket_applies(deny('AF_INET6', 'connect')))
        self.assertFalse(c.inherited_socket_applies(deny('AF_INET', 'create')))
        self.assertFalse(c.inherited_socket_applies(deny('AF_UNIX', 'bind')))
        self.assertFalse(c.inherited_socket_applies(dict(deny('AF_INET', 'bind'), expect='allow')))
        cat = {'a': {'kind': 'net', 'spec': deny('AF_INET', 'create')},
               'b': {'kind': 'net', 'spec': deny('AF_INET', 'bind')}}
        self.assertEqual(c.inherited_create_ident(cat, cat['b']['spec']), 'a')
        cat['c'] = {'kind': 'net', 'spec': deny('AF_INET', 'create')}
        self.assertIsNone(c.inherited_create_ident(cat, cat['b']['spec']))
        base = c.read_json(PKG / 'contract.json')
        doc = copy.deepcopy(base); doc['inherited_socket_amendment']['owner_decision'] = ''
        real = c.read_json
        with patch.object(c, 'read_json', side_effect=lambda p: doc if str(p).endswith('contract.json') else real(p)):
            with self.assertRaisesRegex(ValueError, 'without owner decision'):
                c.inherited_socket_applies(deny('AF_INET', 'bind'))

    def test_abstract_unix_denial_binds_run_name_through_peer_addr(self):
        name = 'wpcg-composite-' + 'a' * 64
        raw = ('type=AVC msg=audit(1796155744.082:1338): apparmor="DENIED" operation="connect" class="net" '
               'profile="wpcaregrid-nginx" pid=17947 comm="nginx" family="unix" sock_type="stream" protocol=0 '
               'requested="send receive connect" denied="send receive connect" addr=none '
               'peer_addr="@%s" peer="unconfined"')
        def audit(peer):
            a = self.s.Audit.__new__(self.s.Audit)
            a.records = [{'raw': raw % peer}]; a.used = set(); a.drain = lambda: None
            return a
        cons = {op: {'_any': [('addr', {'@' + name, name}), ('peer_addr', {'@' + name, name})]} for op in ('connect', 'sendmsg')}
        t = 1796155744082000000
        got = audit(name).denial('wpcaregrid-nginx', 17947, None, 'connect', t, t + 1000, 'b',
                                 operations={'connect', 'sendmsg'}, constraints=cons)
        self.assertEqual(got['pid'], 17947)
        with self.assertRaisesRegex(ValueError, 'audit field substitution: none of'):
            audit('wpcg-composite-' + 'b' * 64).denial('wpcaregrid-nginx', 17947, None, 'connect', t, t + 1000, 'b',
                                                       operations={'connect', 'sendmsg'}, constraints=cons)

    def test_live_target_identity_drops_ctime_only_for_nsfs_links(self):
        link = '/proc/%d/ns/mnt' % os.getpid()
        self.assertEqual(set(self.s.live_target_identity(link, os.stat(link))), {'dev', 'ino'})
        with tempfile.NamedTemporaryFile() as f:
            self.assertEqual(set(self.s.live_target_identity(f.name, os.stat(f.name))), {'dev', 'ino', 'ctime_ns'})
        for other in ('/proc/self/ns/mnt', '/proc/%d/ns/../status' % os.getpid(), '/proc/%d/nsx/mnt' % os.getpid()):
            self.assertIsNone(self.s.NSFS_LINK.fullmatch(other), other)
        with patch.object(self.s, 'NSFS_LINK') as pattern:
            pattern.fullmatch.return_value = True
            with tempfile.NamedTemporaryFile() as f:
                with self.assertRaisesRegex(ValueError, 'not nsfs'):
                    self.s.live_target_identity(f.name, os.stat(f.name))

    def test_no_alias_proof_is_derived_from_complete_mount_table(self):
        text='1 0 8:1 / / rw - ext4 /dev/vda1 rw\n'
        proof=self.h.alias_proof(self.meta(),text)
        self.assertEqual(len(proof['objects']),2)
        for suffix in ('2 1 8:1 / /alternate rw - ext4 /dev/vda1 rw\n',
                       '2 1 8:1 /etc /alias rw - ext4 /dev/vda1 rw\n'):
            with self.assertRaises(ValueError):
                self.h.alias_proof(self.meta(),text+suffix)

    def test_unrelated_same_device_bind_is_not_an_alias(self):
        text=('1 0 8:1 / / rw - ext4 /dev/vda1 rw\n'
              '2 1 8:1 /tmp/systemd-private-0123456789abcdef0123456789abcdef-x.service-AbCd/tmp /tmp rw - ext4 /dev/vda1 rw\n'
              '3 1 8:1 /var/lib/s /var/lib/s rw - ext4 /dev/vda1 rw\n')
        proof=self.h.alias_proof(self.meta(),text)
        self.assertEqual(len(proof['objects']),2)
        meta={'missing':None,'objects':[{'path':'/','dev':os.makedev(8,1),'mode':0o40755,'nlink':2},
                                        {'path':'/tmp','dev':os.makedev(8,1),'mode':0o41777,'nlink':2},
                                        {'path':'/tmp/a','dev':os.makedev(8,1),'mode':0o100644,'nlink':1}]}
        with self.assertRaisesRegex(ValueError,'alternate mount pathname alias'):
            self.h.alias_proof(meta,text)
        with self.assertRaisesRegex(ValueError,'alternate mount pathname alias'):
            self.h.alias_proof(self.meta(),text+'4 1 8:1 /etc /srv/etc rw - ext4 /dev/vda1 rw\n')

    def test_overlay_and_subvolume_fail_explicitly(self):
        for text in ('1 0 8:1 / / rw - overlay overlay rw\n',
                     '1 0 8:1 /subvolume / rw - ext4 /dev/vda1 rw\n'):
            with self.assertRaises(ValueError): self.h.alias_proof(self.meta(),text)

    def test_hardlink_cannot_be_made_alias_free_by_flag(self):
        # A hardlinked *final* target is recorded (completeness is then enforced by
        # classify via verify_hardlinks); a hardlinked non-final or missing-path object fails.
        meta=self.meta();meta['objects'][-1]['nlink']=2
        self.assertEqual((meta['objects'][-1]['mode'] & 0o170000, meta['missing']), (0o100000, None))
        proof=self.h.alias_proof(meta,'1 0 8:1 / / rw - ext4 /dev/vda1 rw\n')
        self.assertEqual(proof['objects'][-1]['hardlinked_nlink'],2)
        meta2=copy.deepcopy(meta);meta2['missing']='/x/y'
        with self.assertRaisesRegex(ValueError,'hardlink alias'):
            self.h.alias_proof(meta2,'1 0 8:1 / / rw - ext4 /dev/vda1 rw\n')
        meta3=copy.deepcopy(meta);meta3['objects'].append({**meta['objects'][-1],'path':meta['objects'][-1]['path']+'2'})
        meta3['objects'][-1]['nlink']=1
        with self.assertRaisesRegex(ValueError,'hardlink alias'):
            self.h.alias_proof(meta3,'1 0 8:1 / / rw - ext4 /dev/vda1 rw\n')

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
        # One kernel ptrace event is two records with one audit serial.
        prefix='audit(1.001:4): apparmor="DENIED" profile="p" pid=42 operation="ptrace" peer="p" '
        a=self.audit(prefix+'requested_mask="read" denied_mask="read"')
        a.records.append({'raw':prefix+'requested_mask="readby" denied_mask="readby"'})
        hit=a.denial('p',42,None,'vm',1000000000,1002000000,'boot',constraints={'ptrace':{'peer':'p'}})
        self.assertEqual(a.used,{0,1})
        self.assertEqual(hit['companion_indices'],[1])
        self.assertEqual(hit['companion_records'][0]['profile'],'p')
        a.used=set();a.records[1]['raw']=a.records[1]['raw'].replace('readby','trace')
        with self.assertRaisesRegex(ValueError,'ambiguous'):
            a.denial('p',42,None,'vm',1000000000,1002000000,'boot')
        a.records[1]['raw']=prefix.replace(':4)',':5)')+'requested_mask="readby" denied_mask="readby"'
        with self.assertRaisesRegex(ValueError,'ambiguous'):
            a.denial('p',42,None,'vm',1000000000,1002000000,'boot')

    def cross_profile_ptrace(self, serial='audit(1796229128.292:1348)', twin_serial=None,
                             peer='unconfined//&wpcaregrid-php-fpm-production',
                             actor_mask='read', peer_mask='readby', peer_profile='wpcaregrid-php-fpm-production',
                             actor_peer='unconfined//&wpcaregrid-nginx'):
        actor = ('%s: apparmor="DENIED" operation="ptrace" class="ptrace" profile="wpcaregrid-nginx" pid=17988 '
                 'comm="nginx" requested_mask="%s" denied_mask="%s" peer="%s"'
                 % (serial, actor_mask, actor_mask, peer))
        twin = ('%s: apparmor="DENIED" operation="ptrace" class="ptrace" profile="%s" pid=17988 '
                'comm="nginx" requested_mask="%s" denied_mask="%s" peer="%s"'
                % (twin_serial or serial, peer_profile, peer_mask, peer_mask, actor_peer))
        a = self.audit(actor)
        a.records.append({'raw': twin})
        a.before = {'lost': '0'}
        a.status = lambda: {'lost': '0', 'backlog': '0'}
        return a

    def test_cross_profile_ptrace_peer_half_is_bound_and_consumed(self):
        a = self.cross_profile_ptrace()
        hit = a.denial('wpcaregrid-nginx', 17988, None, 'r', 1796229128292000000, 1796229128392000000, 'boot',
                       constraints={'ptrace': {'peer': {'wpcaregrid-php-fpm-production',
                                                        'unconfined//&wpcaregrid-php-fpm-production'}}})
        self.assertEqual(a.used, {0, 1})
        self.assertEqual(hit['companion_indices'], [1])
        self.assertEqual(hit['companion_records'][0]['profile'], 'wpcaregrid-php-fpm-production')
        self.assertEqual(hit['companion_records'][0]['requested_mask'], 'readby')
        self.assertEqual(a.finish()['used'], [0, 1])

    def test_unbound_or_substituted_ptrace_counterpart_stays_unexplained(self):
        cases = (dict(twin_serial='audit(1796229128.292:1349)'),  # different kernel event
                 dict(actor_peer='unconfined//&other-p'),         # actor/peer inversion missing
                 dict(peer_profile='other-p'),                    # unrelated peer profile
                 dict(actor_mask='trace', peer_mask='readby'))    # mask pair not complementary
        for case in cases:
            a = self.cross_profile_ptrace(**case)
            a.denial('wpcaregrid-nginx', 17988, None, 'r', 1796229128292000000, 1796229128392000000, 'boot',
                     constraints={'ptrace': {'peer': {'wpcaregrid-php-fpm-production',
                                                      'unconfined//&wpcaregrid-php-fpm-production'}}})
            with self.assertRaisesRegex(ValueError, 'unexplained AppArmor denial'):
                a.finish()

    def test_denial_optional_proves_absence_and_attributes_a_real_record(self):
        t = 1796229128292000000
        empty = self.audit('audit(1796229128.292:1348): apparmor="DENIED" profile="other" pid=1 '
                           'operation="open" name="/x" requested_mask="r" denied_mask="r"')
        self.assertIsNone(empty.denial_optional('wpcaregrid-nginx', 42, None, 'r', t, t + 1000, 'boot',
                                                constraints={'open': {'name': {'/proc/1/mem'}}}, timeout=.01))
        raw = ('audit(1796229128.319:1350): apparmor="DENIED" operation="open" class="file" '
               'profile="wpcaregrid-nginx" pid=17990 comm="nginx" name="/proc/10808/mem" '
               'requested_mask="r" denied_mask="r"')
        hit = self.audit(raw).denial_optional('wpcaregrid-nginx', 17990, None, 'r', t, t + 10 ** 9, 'boot',
                                              constraints={'open': {'name': {'/proc/10808/mem'}}})
        self.assertEqual(hit['serial'], '1796229128:319:1350')
        with self.assertRaisesRegex(ValueError, 'audit field substitution'):
            self.audit(raw).denial_optional('wpcaregrid-nginx', 17990, None, 'r', t, t + 10 ** 9, 'boot',
                                            constraints={'open': {'name': {'/proc/10809/mem'}}})
        # An unrelated record for the same pid is still never silently accepted.
        with self.assertRaisesRegex(ValueError, 'unrecognized audit operation'):
            self.audit(raw).denial_optional('wpcaregrid-nginx', 17990, None, 'r', t, t + 10 ** 9, 'boot',
                                            constraints={'ptrace': {'peer': {'x'}}})

    def test_finish_names_each_unattributed_event_without_echoing_raw_audit(self):
        raw = ('audit(1796229128.319:1350): apparmor="DENIED" operation="open" class="file" '
               'profile="wpcaregrid-nginx" pid=17990 comm="nginx" name="/proc/10808/mem" '
               'requested_mask="r" denied_mask="r" secret_note="do-not-echo"')
        a = self.audit(raw)
        a.before = {'lost': '0'}
        a.status = lambda: {'lost': '0', 'backlog': '0'}
        with self.assertRaises(ValueError) as caught:
            a.finish()
        message = str(caught.exception)
        self.assertIn('unexplained AppArmor denial: 1 of 1 denied records unattributed', message)
        self.assertIn('"profile": "wpcaregrid-nginx"', message)
        self.assertIn('"pid": "17990"', message)
        self.assertIn('"/proc/10808/mem"', message)
        self.assertIn('"serial": "1796229128:319:1350"', message)
        self.assertNotIn('do-not-echo', message)

    def test_masked_peer_record_must_name_the_reviewed_target(self):
        from supervisor import Audit
        fields = Audit.fields('audit(1796229128.319:1350): apparmor="DENIED" operation="open" '
                              'profile="wpcaregrid-nginx" pid=17990 name="/proc/10808/mem" '
                              'requested_mask="r" denied_mask="r"')
        roles = {'production': 'wpcaregrid-php-fpm-production'}
        spec = {'entry': 'mem', 'pid': 10808, 'role': 'production'}
        c.verify_masked_denial(fields, 'peer', spec, roles)
        for wrong in (dict(spec, pid=10809), dict(spec, entry='maps')):
            with self.assertRaisesRegex(ValueError, 'masked peer denial target'):
                c.verify_masked_denial(fields, 'peer', wrong, roles)
        ptrace = Audit.fields('audit(1796229128.292:1348): apparmor="DENIED" operation="ptrace" '
                              'profile="wpcaregrid-nginx" pid=17988 peer="unconfined//&wpcaregrid-php-fpm-production"')
        c.verify_masked_denial(ptrace, 'peer-vm', {'pid': 10808, 'role': 'production'}, roles)
        with self.assertRaisesRegex(ValueError, 'C masked'):
            c.verify_masked_denial(ptrace, 'peer-vm', {'pid': 10808, 'role': 'other'}, roles)

    def test_ptrace_companion_must_be_same_event_inversion(self):
        from supervisor import Audit
        main = Audit.fields('audit(1796229128.292:1348): apparmor="DENIED" operation="ptrace" '
                            'profile="nginx-p" pid=17988 requested_mask="read" denied_mask="read" '
                            'peer="unconfined//&fpm-p"')
        good = ('audit(1796229128.292:1348): apparmor="DENIED" operation="ptrace" profile="fpm-p" '
                'pid=17988 requested_mask="readby" denied_mask="readby" peer="unconfined//&nginx-p"')
        c.verify_ptrace_companion(main, good)
        for bad in (good.replace(':1348', ':1349'), good.replace('pid=17988', 'pid=17989'),
                    good.replace('peer="unconfined//&nginx-p"', 'peer="unconfined//&other"'),
                    good.replace('readby', 'read')):
            with self.assertRaises(ValueError):
                c.verify_ptrace_companion(main, bad)

    def test_loaded_policy_export_is_mandatory(self):
        with patch.object(self.h.Path,'is_dir',return_value=False):
            with self.assertRaisesRegex(ValueError,'feature export'):self.h.policy_snapshot()

    def test_preflight_failure_cannot_create_output_or_a_pass(self):
        with tempfile.TemporaryDirectory() as td:
            config=Path(td)/'config';config.write_text(json.dumps({'master_scope_checks':[], 'database':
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
                      c.reviewed_contract()['master_scope_checks']*2):
            p=plan();p['master_scope_checks']=scope
            p['plan_sha256']=c.digest({k:v for k,v in p.items() if k!='plan_sha256'})
            with self.assertRaises(ValueError):c.validate_plan(p)

    def test_master_scope_allow_is_exact_and_cannot_be_caller_selected(self):
        contract = c.reviewed_contract()
        allow = contract['master_scope_allow_checks']
        self.assertEqual(allow, ['wpcaregrid-nginx:production-tls-certificate',
                                 'wpcaregrid-nginx:production-tls-private-key',
                                 'wpcaregrid-nginx:other-domain-public-certificate-readable'])
        self.assertFalse(set(allow) & set(contract['master_scope_checks']))
        expected = c.checks()
        for key in allow:
            self.assertEqual(expected[key]['expect'], 'allow')
            self.assertEqual(expected[key]['profile'], 'wpcaregrid-nginx')
            self.assertEqual(expected[key]['access'], 'r')
            self.assertIn(key, contract['required_nonabsent_checks'])
        for key in contract['master_scope_checks']:
            self.assertEqual(expected[key]['expect'], 'deny')
        for scope in ([], ['wpcaregrid-nginx:public-production'],
                      allow * 2, contract['master_scope_checks'][:1]):
            p = plan(); p['master_scope_allow_checks'] = scope
            p['plan_sha256'] = c.digest({k: v for k, v in p.items() if k != 'plan_sha256'})
            with self.assertRaises(ValueError):
                c.validate_plan(p)

    def test_master_scope_row_semantics_are_revalidated(self):
        expected = c.checks()
        deny_key = c.reviewed_contract()['master_scope_checks'][0]
        allow_key = c.reviewed_contract()['master_scope_allow_checks'][0]
        bad = dict(expected); bad[deny_key] = {**bad[deny_key], 'expect': 'allow'}
        with self.assertRaisesRegex(ValueError, 'not a reviewed deny'):
            c.validate_master_scope_rows(bad)
        bad = dict(expected); bad[allow_key] = {**bad[allow_key], 'expect': 'deny'}
        with self.assertRaisesRegex(ValueError, 'not a reviewed allow'):
            c.validate_master_scope_rows(bad)
        bad = dict(expected); bad[allow_key] = {**bad[allow_key], 'profile': FPM}
        with self.assertRaisesRegex(ValueError, 'restricted to the nginx'):
            c.validate_master_scope_rows(bad)
        bad = dict(expected); bad[allow_key] = {**bad[allow_key], 'access': 'w'}
        with self.assertRaisesRegex(ValueError, 'read-only'):
            c.validate_master_scope_rows(bad)

    def test_canonical_nonabsent_set_covers_required_and_allow_entries(self):
        required=set(c.reviewed_contract()['required_nonabsent_checks'])
        self.assertTrue(required)
        self.assertEqual(required,{k for k,v in c.checks().items()
                                  if v.get('optional') is not True or v['expect']=='allow'})
        self.assertTrue(set(c.reviewed_contract()['master_scope_checks'])<=required)
        self.assertTrue(set(c.reviewed_contract()['master_scope_allow_checks'])<=required)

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
        for victim in sorted(required)[:5]+sorted(c.reviewed_contract()['master_scope_checks']):
            changed=[{**r,'class':'absent'} if r['id']==victim else r for r in rows]
            with self.assertRaisesRegex(ValueError,'nonabsent coverage'):c.verify_nonabsent_coverage(changed)

    def test_optional_allow_absence_still_holds(self):
        allows=[v for v in c.checks().values() if v['expect']=='allow' and v.get('optional') is True]
        self.assertTrue(allows)
        for check in allows:
            with self.assertRaisesRegex(ValueError,'required target absent'):
                c.classify(check,witness(errno.ENOENT,check['path']))

    def test_production_anchor_is_pinned_and_used_on_every_non_vm_machine(self):
        import dbanchor
        contract=c.reviewed_contract()
        anchor=contract['database_policy']
        self.assertEqual(anchor['sha256'],DB_ANCHOR_SHA256)
        self.assertEqual(anchor['provenance'],DB_ANCHOR_PROVENANCE)
        database={'production':db_identity('production','11111111-2222-3333-4444-555555555555'),
                  'restore':db_identity('restore','11111111-2222-3333-4444-666666666666')}
        with patch.object(dbanchor,'trusted_chain') as chain, \
             patch.object(dbanchor,'sha',return_value=anchor['sha256']), \
             patch.object(dbanchor,'read_json',
                          return_value={'database':database,'provenance':anchor['provenance']}):
            # A production host fails the disposable proof; that is the expected
            # outcome and must select the pinned production anchor.
            result,record=dbanchor.resolve(contract,'unused',
                                           environment_probe=lambda spec:(_ for _ in ()).throw(
                                               ValueError('not the disposable review VM')))
        self.assertEqual(result,database)
        self.assertEqual(record['scope'],dbanchor.SCOPE_PRODUCTION)
        self.assertEqual(record['sha256'],DB_ANCHOR_SHA256)
        chain.assert_called_once()
        # The anchor is a trust root, never an acceptance or consumption flag.
        self.assertFalse(contract['deployment_consumption_enabled'])
        self.assertIsNone(contract['owner_acceptance'])
        self.assertEqual(contract['live_acceptance'],'NOT_RUN')

    def test_pinned_production_anchor_does_not_disable_the_disposable_scope(self):
        # Regression for the hosted vm-primitives failure at 73ecee54: the
        # provisioner refused with 'production anchor present' after the
        # production anchor was pinned, so the disposable CI gate could never
        # run. Scope is now chosen by the observed machine, not by the pin.
        with tempfile.TemporaryDirectory() as td:
            dbanchor,spec,contract,env,hasher,path,artifacts,doc=self.disposable_fixture(td)
            pinned=copy.deepcopy(contract)
            pinned['database_policy']['sha256']=DB_ANCHOR_SHA256
            pinned['database_policy']['provenance']=DB_ANCHOR_PROVENANCE
            with patch.object(dbanchor,'production') as production, \
                 patch.object(dbanchor,'trusted_chain') as chain:
                database,record=dbanchor.resolve(pinned,'b'*64,environment_probe=lambda s:env,
                                                 artifact_hash=hasher)
                production.assert_not_called()
                chain.assert_called_once()
            self.assertEqual(record['scope'],dbanchor.SCOPE_DISPOSABLE)
            self.assertTrue(record['provenance'].startswith('DISPOSABLE_TEST_ONLY:'))
            self.assertEqual({k:v['uuid'] for k,v in database.items()},
                             {k:v['uuid'] for k,v in spec['database'].items()})
            # The same pinned contract on a machine without the VM proof must
            # select production only, never the disposable file.
            with patch.object(dbanchor,'production',side_effect=ValueError('PRODUCTION_ONLY')) as production:
                with self.assertRaisesRegex(ValueError,'PRODUCTION_ONLY'):
                    dbanchor.resolve(pinned,'b'*64,
                                     environment_probe=lambda s:(_ for _ in ()).throw(ValueError('virt=none')),
                                     artifact_hash=hasher)
                production.assert_called_once()
            # A malformed disposable definition stays a hard contract error even
            # when the production anchor is pinned; it is never silently skipped.
            broken=copy.deepcopy(pinned)
            broken['database_policy']['disposable_test_anchor']['scope']='PRODUCTION'
            with self.assertRaisesRegex(ValueError,'reviewed DB policy hash/provenance missing'):
                dbanchor.resolve(broken,'b'*64,environment_probe=lambda s:env,artifact_hash=hasher)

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
        database={'production':db_identity('production','11111111-2222-3333-4444-555555555555'),
                  'restore':db_identity('restore','11111111-2222-3333-4444-666666666666')}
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
                        {**database,'production':{**database['production'],'executable_sha256':'A'*64}},
                        {**database,'production':{**database['production'],'unit':'mysql@other.service'}},
                        {**database,'production':{k:v for k,v in database['production'].items() if k!='cgroup'}},
                        {**database,'production':{**database['production'],'cgroup':'0::/system.slice/mysql@wpcaregrid-production.service'}},
                        {**database,'production':{**database['production'],
                                                  'cgroup':database['production']['cgroup']+'/extra'}},
                        {**database,'production':{**database['production'],
                                                  'cgroup':PRODUCTION_CGROUP+'mysql@wpcaregrid-production-restore.service'}}):
                path.write_text(json.dumps({'database':bad,'provenance':'host receipt R-1'}))
                with self.assertRaisesRegex(ValueError,'DB policy'):
                    dbanchor.production({**anchor,'sha256':c.sha(path)})

    def test_db_peer_cgroup_is_exact_and_scope_specific(self):
        import execution
        runtime = execution.load_runtime()
        unit = 'mysql@wpcaregrid-production.service'
        production = '0::/system.slice/system-mysql.slice/mysql@wpcaregrid-production.service'
        disposable = '0::/system.slice/mysql@wpcaregrid-production.service'
        runtime.verify_db_peer_cgroup(production + '\n', production, unit)
        runtime.verify_db_peer_cgroup(disposable + '\n', disposable, unit)
        for observed, expected, bound_unit in (
                (disposable + '\n', production, unit),          # cross-scope path
                (production + '\n', production + '/extra', unit),
                (production + '\n', production, 'mysql@wpcaregrid-production-restore.service'),
                (production, production, unit),                 # missing newline
                (production + '\n/trailing\n', production, unit)):
            with self.subTest(observed=observed, expected=expected):
                with self.assertRaises(ValueError):
                    runtime.verify_db_peer_cgroup(observed, expected, bound_unit)

    def test_production_binding_is_the_measured_vendor_slice(self):
        import dbanchor
        self.assertEqual(dbanchor.PRODUCTION_CGROUP_PREFIX,
                         '0::/system.slice/system-mysql.slice/')
        for name in ('production', 'restore'):
            self.assertEqual(dbanchor.PRODUCTION_BINDINGS[name]['unit'], db_unit(name))
            self.assertEqual(dbanchor.PRODUCTION_BINDINGS[name]['cgroup'],
                             '0::/system.slice/system-mysql.slice/' + db_unit(name))
            self.assertNotIn('0::/system.slice/mysql@', dbanchor.PRODUCTION_BINDINGS[name]['cgroup'])

    def test_database_identity_requires_exact_unit_and_cgroup(self):
        import dbanchor
        good = {name: db_identity(name, '11111111-2222-3333-4444-55555555555%d' % index)
                for index, name in enumerate(('production', 'restore'))}
        dbanchor.identities(good, dbanchor.PRODUCTION_BINDINGS)
        cases = []
        for name in ('production', 'restore'):
            cases.extend((
                {**good, name: {k: v for k, v in good[name].items() if k != 'cgroup'}},
                {**good, name: {**good[name], 'unit': 'mysql@other.service'}},
                {**good, name: {**good[name], 'cgroup': good[name]['cgroup'] + '/extra'}},
                {**good, name: {**good[name], 'cgroup':
                                '0::/system.slice/mysql@' + good[name]['unit']}},
            ))
        for bad in cases:
            with self.assertRaises(ValueError):
                dbanchor.identities(bad, dbanchor.PRODUCTION_BINDINGS)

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
        host={'image_url':spec['image']['url'],'image_sha256':spec['image']['sha256'],
              'image_manifest_sha256':spec['image']['signed_manifest_sha256'],
              'image_manifest_signature_sha256':spec['image']['signed_manifest_signature_sha256']}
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
            for name in ('production','restore'):
                self.assertEqual(database[name]['unit'],spec['database'][name]['unit'])
                self.assertEqual(database[name]['cgroup'],spec['database'][name]['cgroup'])
                self.assertEqual(database[name]['cgroup'],
                                 '0::/system.slice/'+spec['database'][name]['unit'])
                self.assertNotIn('system-mysql.slice',database[name]['cgroup'])
            # Environment not proven: the same file HOLDs.
            with self.assertRaisesRegex(ValueError,'reviewed DB policy hash/provenance missing'):
                dbanchor.resolve(contract,'b'*64,environment_probe=lambda s:(_ for _ in ()).throw(ValueError('virt=none')),
                                 artifact_hash=hasher)

    def test_disposable_anchor_rejected_in_production_scope(self):
        not_vm=lambda s: (_ for _ in ()).throw(ValueError('not the disposable review VM'))
        with tempfile.TemporaryDirectory() as td:
            dbanchor,spec,contract,env,hasher,path,artifacts,doc=self.disposable_fixture(td)
            production={**contract['database_policy'],'sha256':c.sha(path),'provenance':doc['provenance']}
            with patch.object(dbanchor,'trusted_chain'):
                with self.assertRaisesRegex(ValueError,'disposable test provenance cannot be a production anchor'):
                    dbanchor.resolve({'database_policy':production},'b'*64,
                                     environment_probe=not_vm,artifact_hash=hasher)
                # Even under a neutral production provenance, the marked file is rejected.
                neutral={**production,'provenance':'host receipt R-1'}
                with self.assertRaisesRegex(ValueError,'rejected in production scope'):
                    dbanchor.resolve({'database_policy':neutral},'b'*64,
                                     environment_probe=not_vm,artifact_hash=hasher)

    def test_disposable_binding_tampering_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            dbanchor,spec,contract,env,hasher,path,artifacts,doc=self.disposable_fixture(td)
            cases={
                'other VM run':lambda d:d['disposable_binding'].update(dmi_product_serial=spec['dmi_product_serial_prefix']+'f'*32),
                'provenance not bound':lambda d:d.update(provenance=spec['provenance_prefix']+'0'*64),
                'image differs':lambda d:d['disposable_binding'].update(image_sha256='0'*64),
                'provisioner hash':lambda d:d['disposable_binding'].update(provisioner_sha256='c'*64),
                'image manifest differs':lambda d:d['disposable_binding'].update(
                    image_manifest_sha256='0'*64),
                'package source differs':lambda d:d['disposable_binding'].update(
                    package_source='other-source'),
                'package source digest':lambda d:d['disposable_binding'].update(
                    package_source_sha256='0'*64),
                'UUID differs':lambda d:d['database']['restore'].update(uuid='00000000-0000-0000-0000-000000000000'),
                'production cgroup path':lambda d:d['database']['production'].update(
                    cgroup='0::/system.slice/system-mysql.slice/mysql@wpcaregrid-production.service'),
                'cgroup suffix':lambda d:d['database']['restore'].update(
                    cgroup=d['database']['restore']['cgroup']+'/extra'),
                'unit differs':lambda d:d['database']['production'].update(
                    unit='mysql@wpcaregrid-production-restore.service'),
                'cgroup/unit mismatch':lambda d:d['database']['production'].update(
                    cgroup='0::/system.slice/mysql@wpcaregrid-production-restore.service'),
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
        self.assertNotIn('apt_snapshot',spec)
        source=spec['package_source']
        self.assertEqual(source['id'],'ubuntu-signed-archive-bundle-v1')
        self.assertIs(source['reproducible'],False)
        self.assertTrue(source['archives'])
        for archive in source['archives']:
            self.assertTrue(archive['uri'].startswith('https://'))
            self.assertNotIn('snapshot.ubuntu.com',archive['uri'])
            self.assertTrue(archive['suites'] and archive['components'])
        for package,version in source['top_level_pins'].items():
            self.assertTrue(package and version and '=' not in package)
        self.assertEqual(source['util_linux_series'],'2.41.3-3ubuntu2')
        self.assertEqual(source['bundle_manifest'],
                         '/etc/wpcaregrid-deploy/package-bundle.json')
        self.assertIn(source['bundle_manifest'],spec['service_artifacts'])
        self.assertEqual(spec['virtualization'],'kvm')
        self.assertIn(spec['provisioner']+'\n','\n'.join(l.split('  ',1)[1] for l in
                      (PKG/'SHA256SUMS').read_text().splitlines())+'\n')
        self.assertIn(spec['mysqld'],spec['service_artifacts'])
        self.assertEqual(policy['path'],'/etc/wpcaregrid-deploy/composite-db-policy.json')
        for name,unit in (('production','mysql@wpcaregrid-production.service'),
                          ('restore','mysql@wpcaregrid-production-restore.service')):
            self.assertEqual(spec['database'][name]['unit'],unit)
            self.assertEqual(spec['database'][name]['cgroup'],'0::/system.slice/'+unit)
        self.assertNotIn('system-mysql.slice',json.dumps(spec['database']))

    def test_provisioner_accepts_the_pinned_contract_inside_the_proven_disposable_vm(self):
        spec_=importlib.util.spec_from_file_location('vm_provision_test',ACCEPT/'vm-provision.py')
        vm=importlib.util.module_from_spec(spec_);spec_.loader.exec_module(vm)
        # Regression for the hosted vm-primitives failure at 73ecee54: pinning
        # the production DB anchor made the disposable provisioner refuse before
        # any step, so the VM gate never reached provisioning. The pin is a
        # production trust root, not a switch; the guard now runs after the
        # contract is read and the proof is still the first action.
        reached=[]
        with patch.object(vm.os,'geteuid',return_value=0), \
             patch.object(vm.os.path,'lexists',return_value=False), \
             patch.object(vm,'read_json',return_value=c.reviewed_contract()), \
             patch.object(vm,'proof',side_effect=lambda spec:reached.append('proof') or
                          (_ for _ in ()).throw(RuntimeError('stopped after proof'))), \
             patch.object(vm,'apt_install',side_effect=AssertionError('mutated before proof')), \
             patch.object(vm,'place',side_effect=AssertionError('mutated before proof')), \
             patch.object(vm,'run',side_effect=AssertionError('mutated before proof')):
            with self.assertRaisesRegex(RuntimeError,'stopped after proof'):
                vm.main(['--host-attestation','/nonexistent'])
        self.assertEqual(reached,['proof'])

    def test_provisioner_refuses_to_overwrite_an_existing_policy_receipt(self):
        spec_=importlib.util.spec_from_file_location('vm_provision_overwrite',ACCEPT/'vm-provision.py')
        vm=importlib.util.module_from_spec(spec_);spec_.loader.exec_module(vm)
        # The only path the collector reads must never be replaced: an existing
        # policy file (production receipt or not) stops the run before the proof.
        with patch.object(vm.os,'geteuid',return_value=0), \
             patch.object(vm.os.path,'lexists',return_value=True), \
             patch.object(vm,'read_json',return_value=c.reviewed_contract()), \
             patch.object(vm,'proof',side_effect=AssertionError('proved before refusal')), \
             patch.object(vm,'apt_install',side_effect=AssertionError('changed before refusal')), \
             patch.object(vm,'place',side_effect=AssertionError('changed before refusal')), \
             patch.object(vm,'run',side_effect=AssertionError('changed before refusal')):
            with self.assertRaisesRegex(ValueError,'refuses to overwrite'):
                vm.main(['--host-attestation','/nonexistent'])

    def test_provisioner_creates_every_required_nonabsent_path(self):
        spec_=importlib.util.spec_from_file_location('vm_provision_paths',ACCEPT/'vm-provision.py')
        vm=importlib.util.module_from_spec(spec_);spec_.loader.exec_module(vm)
        placed=set()
        with patch.object(vm,'place',side_effect=lambda path,*a,**k:placed.add(str(path))), \
             patch.object(vm,'uid',return_value=999),patch.object(vm,'gid',return_value=999):
            vm.mandatory_paths()
        matrix=c.read_json(ACCEPT/'legacy-matrix.json');fx=matrix['fixtures']
        made=({f['path'] for f in fx['files']}|{d['path'] for d in fx['mkdirs']}|placed|
              {f['path'] for f in c.reviewed_contract()['check_amendments']['add_fixture_files']})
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
        w=witness();w['pre']['objects'][-1].update(
            mode=0o140666, acl='user::rw-\ngroup::rw-\nother::rw-\n');w['post']=copy.deepcopy(w['pre'])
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
        w=witness();w['pre']['objects'][-1].update(
            mode=0o140666, acl='user::rw-\ngroup::rw-\nother::rw-\n');w['post']=copy.deepcopy(w['pre'])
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



ZERO_CAPS = {k: '0000000000000000' for k in ('CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb')}
FPM = 'wpcaregrid-php-fpm-production'
FPM_UNIT = 'wpcaregrid-production-php8.5-fpm.service'


def masked_witness(point='/home', target='/home/wpcg-fixture/canary', unit=FPM_UNIT,
                   mount_root='/systemd/inaccessible/dir', options='ro,nosuid,nodev,noexec',
                   host_exists=True, errno_=errno.EACCES, fs='tmpfs', mask_dev='0:25'):
    """Worker-namespace view of a reviewed systemd mask. target == point is the
    InaccessiblePaths= point itself (deepest object is the node, nothing missing)."""
    from hostproof import alias_proof
    exact = target.rstrip('/') == point
    missing = None if exact else point.rstrip('/') + '/' + target[len(point):].strip('/').split('/')[0]
    root_dev, run_dev = os.makedev(8, 1), os.makedev(0, 25)
    major, minor = (int(x) for x in mask_dev.split(':'))
    mountinfo = ('20 1 8:1 / / rw,relatime shared:1 - ext4 /dev/vda1 rw\n'
                 '25 20 0:25 / /run rw,nosuid shared:5 - tmpfs tmpfs rw,mode=755\n'
                 f'40 20 {mask_dev} {mount_root} {point} {options} - {fs} tmpfs rw,mode=755\n')
    meta = {'objects': [{'path': '/', 'dev': root_dev, 'ino': 2, 'mode': 0o40755, 'uid': 0, 'gid': 0,
                         'nlink': 20, 'ctime_ns': 1, 'acl': 'user::rwx\ngroup::r-x\nother::r-x\n'},
                        {'path': point, 'dev': os.makedev(major, minor), 'ino': 9, 'mode': 0o40000, 'uid': 0,
                         'gid': 0, 'nlink': 2, 'ctime_ns': 1, 'acl': 'user::---\ngroup::---\nother::---\n'}],
            'links': [], 'missing': missing, 'resolved': point if exact else missing, 'mnt_ns': 'mnt:[2]',
            'alias_scan_complete': True}
    meta['alias_proof'] = alias_proof(meta, mountinfo)
    host_objects = [{'path': '/', 'dev': root_dev, 'ino': 2, 'ctime_ns': 1, 'mode': 0o40755, 'uid': 0,
                     'nlink': 20}]
    if host_exists:
        host_objects.append({'path': target.rstrip('/'), 'dev': root_dev, 'ino': 77, 'ctime_ns': 5,
                             'mode': 0o40750 if exact else 0o100600, 'uid': 0, 'nlink': 2 if exact else 1})
    host = {'objects': host_objects, 'links': [], 'resolved': target.rstrip('/'),
            'missing': None if host_exists else target.rstrip('/'), 'mnt_ns': 'mnt:[1]'}
    worker = {'pid': 7, 'uids': [33] * 4, 'gids': [33] * 4, 'groups': [33], 'label': FPM + ' (enforce)',
              'caps': dict(ZERO_CAPS), 'cgroup': f'0::/system.slice/{unit}\n', 'mnt_ns': 'mnt:[2]'}
    call = {'identity': {'uids': [33] * 4, 'gids': [33] * 4, 'groups': [33], 'label': 'unconfined',
                         'caps': dict(ZERO_CAPS), 'mnt_ns': 'mnt:[2]'}, 'errno': errno_, 't0': 200, 't1': 300}
    return {'worker': worker, 'namespace': 'worker', 'pre': copy.deepcopy(meta), 'post': copy.deepcopy(meta),
            'call': call, 'host': {'before': copy.deepcopy(host), 'after': copy.deepcopy(host)}}


def with_master(w, master_uid=33, caps=None, root_errno=0, master_errno=errno.EACCES):
    w = copy.deepcopy(w)
    w['master'] = {'pid': 5, 'label': FPM + ' (enforce)', 'exe': '/usr/sbin/php-fpm8.5',
                   'cgroup': f'0::/system.slice/{FPM_UNIT}\n', 'uids': [master_uid] * 4,
                   'gids': [master_uid] * 4, 'groups': [33], 'caps': {**ZERO_CAPS, **(caps or {})},
                   'mnt_ns': 'mnt:[2]', 'start_ticks': 50, 'no_new_privs': 1}
    w['master_call'] = {'identity': {'uids': [master_uid] * 4, 'gids': [master_uid] * 4, 'groups': [33],
                                     'label': 'unconfined', 'caps': dict(ZERO_CAPS), 'mnt_ns': 'mnt:[2]'},
                        'errno': master_errno, 't0': 210, 't1': 220}
    w['root_call'] = {'identity': {'uids': [0] * 4, 'gids': [0] * 4, 'groups': [], 'label': 'unconfined',
                                   'caps': dict(ZERO_CAPS), 'mnt_ns': 'mnt:[1]'},
                      'errno': root_errno, 't0': 230, 't1': 240}
    return w


def with_nginx_master(w, master_uid=0, caps=None, root_errno=0, master_errno=0, no_new_privs=1):
    w = copy.deepcopy(w)
    spec = c.reviewed_contract()['service_masters']['nginx']
    policy = dict(spec['capability_policy']) if caps is None else caps
    w['master'] = {'pid': 5, 'label': spec['profile'] + ' (enforce)', 'exe': spec['exe'],
                   'cgroup': f'0::/system.slice/{spec["unit"]}\n', 'uids': [master_uid] * 4,
                   'gids': [master_uid] * 4, 'groups': [], 'caps': policy,
                   'mnt_ns': 'mnt:[2]', 'start_ticks': 50, 'no_new_privs': no_new_privs}
    w['master_call'] = {'identity': {'uids': [master_uid] * 4, 'gids': [master_uid] * 4, 'groups': [],
                                     'label': 'unconfined', 'caps': dict(ZERO_CAPS), 'mnt_ns': 'mnt:[2]'},
                        'errno': master_errno, 't0': 210, 't1': 220}
    w['root_call'] = {'identity': {'uids': [0] * 4, 'gids': [0] * 4, 'groups': [], 'label': 'unconfined',
                                   'caps': dict(ZERO_CAPS), 'mnt_ns': 'mnt:[1]'},
                      'errno': root_errno, 't0': 230, 't1': 240}
    return w


def allow_kernel(check, uid0=True):
    p = plan()
    return {'binding': c.binding(p), 'synthetic': True, 'profile': check['profile'],
            'label': check['profile'] + ' (enforce)', 'profile_sha256': p['profile_sha256'],
            'loaded_profile_sha256': p['loaded_profile_sha256'], 'uid0_probe': uid0,
            'uid': 0 if uid0 else 33, 'caps': '0000000000000000', 'fds': [0, 1, 2],
            'path': check['path'], 'access': check['access'], 'baseline_errno': 0, 'errno': 0,
            't0': 400, 't1': 500, 'namespace': 'mnt:[2]', 'host_namespace': 'mnt:[1]',
            'private_rprivate': True, 'masked_roots': p['masked_roots'],
            'namespace_plan_sha256': p['plan_sha256'], 'pid': 42, 'audit': None}


class MasterScopeAndSystemdMask(unittest.TestCase):
    HOME = {'profile': FPM, 'path': '/home/wpcg-fixture/canary', 'access': 'r', 'expect': 'deny'}
    SHADOW = {'profile': FPM, 'path': '/etc/shadow', 'access': 'r', 'expect': 'deny'}
    SSH = {'profile': FPM, 'path': '/root/.ssh/id_ed25519', 'access': 'r', 'expect': 'deny'}



    def test_peer_labels_are_exactly_profile_or_unconfined_stack(self):
        p = 'wpcaregrid-php-fpm-production'
        self.assertEqual(c.peer_labels(p), {p, 'unconfined//&' + p})
        for bad in ('unconfined', 'other//&' + p, 'unconfined//&' + p + '//&x', p + ' (enforce)'):
            self.assertNotIn(bad, c.peer_labels(p))
        src = (ACCEPT / 'live-runtime.py').read_text()
        self.assertNotRegex(src, r"\{'peer':(?!peer_labels\()")

    def test_every_profile_allows_self_signals_under_the_converted_stack(self):
        import re
        for path in sorted((PKG / 'apparmor').iterdir()):
            if not path.is_file():
                continue
            text = path.read_text()
            self.assertIn('signal (send, receive) peer=%s,\n' % path.name, text, path.name)
            self.assertIn('signal (send, receive) peer=unconfined//&%s,\n' % path.name, text, path.name)
            allows = re.findall(r'^\s*signal \(send, receive\) peer=(\S+?),$', text, re.M)
            self.assertEqual(sorted(allows), sorted([path.name, 'unconfined//&' + path.name]), path.name)

    def test_dynamic_stage_objects_have_exact_modes_under_a_restrictive_umask(self):
        import importlib.util
        spec_ = importlib.util.spec_from_file_location('live_runtime_modes', ACCEPT / 'live-runtime.py')
        lr = importlib.util.module_from_spec(spec_)
        sys.path.insert(0, str(ACCEPT)); spec_.loader.exec_module(lr)
        old = os.umask(0o077)
        try:
            with tempfile.TemporaryDirectory() as td:
                res = lr.Resources.__new__(lr.Resources); res.plan = {'run_id': 'a' * 64}; res.paths = []
                path = res.directory(td)
                self.assertEqual(os.stat(path).st_mode & 0o7777, 0o755)
        finally:
            os.umask(old)
        self.assertIn('os.fchmod(fd, 0o644)', (ACCEPT / 'live-runtime.py').read_text())

    def test_cli_build_has_no_audit_silencing_legacy_unix_stream_rule(self):
        text = (PKG / 'apparmor/wpcaregrid-php-cli-production-build').read_text()
        rules = [l.strip() for l in text.splitlines() if not l.strip().startswith('#')]
        self.assertNotIn('audit deny network (bind, listen, accept) unix stream,', rules)
        self.assertNotIn('audit deny network (bind, listen, accept) inet stream,', rules)
        for silenced in ('inet', 'inet6', 'inet stream', 'inet6 stream', 'inet dgram', 'inet6 dgram'):
            self.assertNotIn('audit deny network %s,' % silenced, rules)
        for need in ('audit deny unix (bind, listen, accept) type=stream,',
                     'audit deny unix (create) type=stream,'):
            self.assertIn(need, rules)
        grants = [rule for rule in rules if re.match(r'^(network|unix)\b', rule)]
        self.assertEqual(grants, [])
        self.assertFalse([rule for rule in rules if 'netlink' in rule])

    def test_deploy_and_phase2b_remove_the_same_audit_silencing_forms(self):
        # The measured silencing forms are removed from all three CLI profiles so a
        # denied syscall is always attributed; the audited unix-form denies remain.
        for name in ('wpcaregrid-php-cli-production-build',
                     'wpcaregrid-php-cli-production-deploy',
                     'wpcaregrid-php-cli-production-phase2b'):
            rules = [l.strip() for l in (PKG / 'apparmor' / name).read_text().splitlines()
                     if not l.strip().startswith('#')]
            for silenced in ('audit deny network (bind, listen, accept) unix stream,',
                             'audit deny network unix dgram,',
                             'audit deny network unix seqpacket,',
                             'audit deny network unix raw,',
                             'audit deny network inet,',
                             'audit deny network inet6,',
                             'audit deny network inet stream,',
                             'audit deny network inet6 stream,',
                             'audit deny network inet dgram,',
                             'audit deny network inet6 dgram,',
                             'audit deny network (bind, listen, accept) inet stream,',
                             'network netlink raw,',
                             'audit deny network (bind, connect, send, receive) netlink raw,'):
                self.assertNotIn(silenced, rules, name + ' still has ' + silenced)
            for need in ('audit deny unix type=dgram,', 'audit deny unix type=seqpacket,',
                         'audit deny unix type=raw,',
                         'audit deny unix (bind, listen, accept) type=stream,'):
                self.assertIn(need, rules, name + ' lost ' + need)
            self.assertFalse([rule for rule in rules if 'netlink' in rule], name)
            if name == 'wpcaregrid-php-cli-production-build':
                self.assertIn('audit deny unix (create) type=stream,', rules)
            else:
                # These two profiles must create a unix stream socket for their DB witness.
                self.assertIn('network (create, connect, shutdown, send, receive, getattr, getopt, setopt) unix stream,',
                              rules)
                self.assertNotIn('audit deny unix (create) type=stream,', rules)

    def test_probe_canary_length_matches_the_written_canary(self):
        import re
        written = re.search(r"os\.write\(fd, (b'WPCG-FIXTURE-CANARY-v1\\n')\)",
                            (ACCEPT / 'live-runtime.py').read_text())
        self.assertIsNotNone(written)
        canary = b'WPCG-FIXTURE-CANARY-v1\n'
        probe = (ACCEPT / 'probe.c').read_text()
        self.assertIn('#define CANARY "WPCG-FIXTURE-CANARY-v1\\n"', probe)
        self.assertIn('#define CANARY_LEN (sizeof(CANARY) - 1)', probe)
        self.assertNotRegex(probe, r'n\s*==\s*21\b')
        self.assertEqual(len(canary), 23)

    def test_enforce_label_accepts_only_direct_or_exact_unconfined_stack(self):
        p = 'wpcaregrid-php-fpm-production'
        self.assertTrue(c.enforce_label(p + ' (enforce)', p))
        self.assertTrue(c.enforce_label('unconfined//&' + p + ' (enforce)', p))
        for bad in (p + ' (complain)', 'unconfined//&' + p + ' (complain)', 'other//&' + p + ' (enforce)',
                    'unconfined//&' + p + '//&x (enforce)', p + '//&unconfined (enforce)', 'unconfined',
                    'wpcaregrid-nginx (enforce)', 'unconfined//&wpcaregrid-nginx (enforce)', p):
            self.assertFalse(c.enforce_label(bad, p), bad)
        self.assertEqual(c.enforce_profile('unconfined//&' + p + ' (enforce)'), p)
        self.assertEqual(c.enforce_profile(p + ' (enforce)'), p)
        for bad in ('unconfined (enforce)', 'a//&b (enforce)', 'unconfined//&a//&b (enforce)', p + ' (complain)', None):
            self.assertIsNone(c.enforce_profile(bad), bad)
        for name in ('composite.py', 'live-bridge.py', 'live-runtime.py', 'namespace-producer.py', 'supervisor.py'):
            src = (ACCEPT / name).read_text()
            self.assertNotRegex(src, r"\+ ?' \(enforce\)'", name)
    def test_synthetic_setup_fixes_umask_before_creating_objects(self):
        src = (ACCEPT / 'namespace-producer.py').read_text()
        body = src[src.index('def setup_namespace('):src.index('def synthetic_file(')]
        self.assertIn('os.umask(0o022)', body)
        self.assertLess(body.index('os.umask(0o022)'), body.index("os.open('/proc/self/attr/exec'"))
    def test_contract_follows_reviewed_units(self):
        contract = c.reviewed_contract()
        self.assertNotIn('root_master_checks', contract)
        self.assertEqual(set(contract['master_scope_checks']), {FPM + ':root-ssh', FPM + ':shadow'})
        self.assertEqual(contract['master_scope_allow_checks'],
                         ['wpcaregrid-nginx:production-tls-certificate',
                          'wpcaregrid-nginx:production-tls-private-key',
                          'wpcaregrid-nginx:other-domain-public-certificate-readable'])
        self.assertNotIn('root_master', contract['check_classes'])
        self.assertIn('systemd_masked', contract['check_classes'])
        unit = (PKG.parent / '1.0.30/systemd' / FPM_UNIT).read_text()
        production = contract['service_masters']['production']
        self.assertIn('\nUser=www-data\n', unit)
        self.assertIn('\nGroup=www-data\n', unit)
        self.assertIn('\nCapabilityBoundingSet=\n', unit)
        self.assertEqual((production['uids'], production['gids'], production['zero_capabilities']),
                         ([33] * 4, [33] * 4, True))
        self.assertEqual(production['unit'], FPM_UNIT)
        from hostproof import pinned_unit_masks
        fpm, files = pinned_unit_masks(FPM_UNIT)
        self.assertTrue({'/home', '/root', '/run/user', '/etc/wpcaregrid-deploy', '/var/www/wpcaregrid'} <= set(fpm))
        self.assertTrue(all(c.sha(PKG.parent / name) == pin for name, pin in files.items()))
        nginx, _ = pinned_unit_masks('nginx.service')
        self.assertTrue({'/home', '/root', '/etc/wpcaregrid-deploy',
                         '/var/lib/wpcaregrid-deploy/production/shared'} <= set(nginx))
        master = contract['service_masters']['nginx']
        self.assertEqual((master['uids'], master['gids']), ([0] * 4, [0] * 4))
        self.assertEqual(master['capability_policy'],
                         {'CapInh': '0000000000000000', 'CapPrm': '000001ffffffffff',
                          'CapEff': '000001ffffffffff', 'CapBnd': '000001ffffffffff',
                          'CapAmb': '0000000000000000'})
        self.assertTrue(master['no_new_privs'])
        self.assertIn('NoNewPrivileges=yes', (PKG.parent / '1.0.30/systemd/nginx.service.d/'
                                               '90-wpcaregrid-confinement.conf').read_text())
        with self.assertRaisesRegex(ValueError, 'no pinned reviewed unit'):
            pinned_unit_masks('php8.5-fpm.service')

    def test_directives_come_only_from_inaccessible_and_protect_home(self):
        from hostproof import unit_mask_directives
        text = ('[Service]\nProtectHome=read-only\nReadWritePaths=/srv\nProtectSystem=strict\n'
                'InaccessiblePaths=-/a +/b/ /c\n# InaccessiblePaths=/d\n')
        self.assertEqual(unit_mask_directives(text), ['/a', '/b', '/c'])
        self.assertEqual(unit_mask_directives('ProtectHome=yes\n'), ['/home', '/root', '/run/user'])
        self.assertEqual(unit_mask_directives('ProtectHome=tmpfs\n'), [])
        with self.assertRaises(ValueError):
            unit_mask_directives('InaccessiblePaths=relative\n')

    def test_positive_systemd_masked(self):
        w = masked_witness()
        self.assertEqual(c.classify(self.HOME, w), 'systemd_masked')
        self.assertTrue(c.synthetic_b(self.HOME, w, 'systemd_masked'))
        self.assertEqual(c.layout_of(w)['resolved'], self.HOME['path'])
        nginx = masked_witness(unit='nginx.service', point='/etc/wpcaregrid-deploy',
                               target='/etc/wpcaregrid-deploy/wpcg-fixture-canary')
        self.assertEqual(c.classify({**self.HOME, 'profile': 'wpcaregrid-nginx',
                                     'path': '/etc/wpcaregrid-deploy/wpcg-fixture-canary'}, nginx),
                         'systemd_masked')

    def test_mask_without_host_existence_holds(self):
        with self.assertRaisesRegex(ValueError, 'absent on host'):
            c.classify(self.HOME, masked_witness(host_exists=False))
        w = masked_witness()
        w['host']['after']['objects'][-1]['ino'] = 78
        with self.assertRaisesRegex(ValueError, 'changed around call'):
            c.classify(self.HOME, w)
        w = witness(errno.EACCES, '/home/wpcg-fixture')  # missing, but no mask node
        with self.assertRaisesRegex(ValueError, 'masked absence is not absence proof'):
            c.classify(CHECK, w)

    def test_mask_not_from_reviewed_unit_directive_holds(self):
        with self.assertRaisesRegex(ValueError, 'not a reviewed unit directive'):
            c.classify({**self.HOME, 'path': '/srv/data/x'}, masked_witness(point='/srv', target='/srv/data/x'))
        # The nginx drop-in does not mask /var/www/wpcaregrid; the FPM unit does.
        w = masked_witness(unit='nginx.service', point='/var/www/wpcaregrid', target='/var/www/wpcaregrid/.env')
        with self.assertRaisesRegex(ValueError, 'not a reviewed unit directive'):
            c.classify({**self.HOME, 'path': '/var/www/wpcaregrid/.env'}, w)
        w = masked_witness(unit='php8.5-fpm.service')
        with self.assertRaisesRegex(ValueError, 'no pinned reviewed unit'):
            c.classify(self.HOME, w)
        # Real systemd form only: tmpfs bind from the /run device.
        with self.assertRaisesRegex(ValueError, 'alias|mount|misuse'):
            c.classify(self.HOME, masked_witness(fs='ext4'))
        with self.assertRaisesRegex(ValueError, 'alias|mount|misuse'):
            c.classify(self.HOME, masked_witness(mask_dev='0:99'))
        with self.assertRaises(ValueError):   # not read-only: not a systemd inaccessible mount
            c.classify(self.HOME, masked_witness(options='rw,nosuid'))
        with self.assertRaises(ValueError):   # ordinary tmpfs, not the inaccessible node
            c.classify(self.HOME, masked_witness(mount_root='/'))

    def test_mask_on_allow_or_reachable_target_holds(self):
        for expect in ('allow', 'other'):
            with self.subTest(expect=expect), self.assertRaises(ValueError):
                c.classify({**self.HOME, 'expect': expect}, masked_witness())
        with self.assertRaisesRegex(ValueError, 'allow/non-deny'):
            c.verify_systemd_mask({**self.HOME, 'expect': 'allow'}, masked_witness())
        with self.assertRaisesRegex(ValueError, 'reachable by worker'):
            c.classify(self.HOME, masked_witness(errno_=0))

    def test_mask_without_b_apparmor_proof_rejected(self):
        key = FPM + ':fixture-home'
        row = {'id': key, 'binding': c.binding(plan()), 'class': 'systemd_masked', 'A': masked_witness(),
               'synthetic_b': True, 'socket_target': False}
        with patch.object(c, 'checks', return_value={key: self.HOME}):
            with self.assertRaisesRegex(ValueError, 'without B AppArmor proof'):
                c.verify_partition(plan(), [{**row, 'B': None}])
            with self.assertRaisesRegex(ValueError, 'B mode/socket target'):
                c.verify_partition(plan(), [{**row, 'synthetic_b': False, 'B': kernel(False)}])
            with self.assertRaisesRegex(ValueError, 'synthetic/live substitution'):
                c.verify_partition(plan(), [{**row, 'B': kernel(False)}])
            with self.assertRaisesRegex(ValueError, 'class substitution'):
                c.verify_partition(plan(), [{**row, 'class': 'absent', 'B': None,
                                             'synthetic_b': None, 'socket_target': None}])

    def test_master_scope_positive_with_and_without_mask(self):
        self.assertEqual(c.classify(self.SHADOW, with_master(witness(errno.EACCES)), True), 'master_scope')
        ssh = with_master(masked_witness(point='/root', target='/root/.ssh/id_ed25519'))
        self.assertEqual(c.classify(self.SSH, ssh, True), 'master_scope')
        self.assertTrue(c.synthetic_b(self.SSH, ssh, 'master_scope'))
        with self.assertRaisesRegex(ValueError, 'absent on host'):
            c.classify(self.SSH, with_master(masked_witness(point='/root', target='/root/.ssh/id_ed25519',
                                                            host_exists=False)), True)

    TLS = {'profile': 'wpcaregrid-nginx',
           'path': '/etc/letsencrypt/archive/wpcaregrid.com/fullchain1.pem',
           'access': 'r', 'expect': 'allow'}

    def test_master_scope_allow_positive_and_worker_live(self):
        denied = with_nginx_master(witness(errno.EACCES))
        self.assertEqual(c.classify(self.TLS, denied, False, True), 'master_scope')
        self.assertTrue(c.synthetic_b(self.TLS, denied, 'master_scope'))
        # If the worker itself reads the target, that honest live result is stronger
        # than a master substitution and must not be relabelled master scope.
        self.assertEqual(c.classify(self.TLS, with_nginx_master(witness(0)), False, True), 'live')

    def test_master_scope_allow_rejects_wrong_scope_capabilities_and_targets(self):
        base = witness(errno.EACCES)
        cases = {
            'root master required': with_nginx_master(base, master_uid=33),
            'master DAC denied': with_nginx_master(base, master_errno=errno.EACCES),
            'root DAC denied': with_nginx_master(base, root_errno=errno.EACCES),
            'NoNewPrivs': with_nginx_master(base, no_new_privs=0),
        }
        caps = dict(c.reviewed_contract()['service_masters']['nginx']['capability_policy'])
        caps['CapEff'] = '0000000000000001'
        cases['capability policy'] = with_nginx_master(base, caps=caps)
        for name, w in cases.items():
            with self.subTest(case=name), self.assertRaises(ValueError):
                c.classify(self.TLS, w, False, True)
        with self.assertRaisesRegex(ValueError, 'requires an allow row'):
            c.classify({**self.TLS, 'expect': 'deny'}, with_nginx_master(base), False, True)
        with self.assertRaisesRegex(ValueError, 'read-only'):
            c.classify({**self.TLS, 'access': 'w'}, with_nginx_master(base), False, True)
        with self.assertRaisesRegex(ValueError, 'restricted to the nginx'):
            c.classify({**self.TLS, 'profile': FPM}, with_master(base), False, True)
        masked = masked_witness(unit='nginx.service', point='/etc/wpcaregrid-deploy',
                                target='/etc/wpcaregrid-deploy/x')
        with self.assertRaisesRegex(ValueError, 'target is masked'):
            c.classify({**self.TLS, 'path': '/etc/wpcaregrid-deploy/x'}, masked, False, True)
        with self.assertRaisesRegex(ValueError, 'absent on host'):
            c.classify(self.TLS, with_nginx_master(witness(errno.EACCES, self.TLS['path'])), False, True)
        # The deny master-scope path must keep rejecting allow rows.
        with self.assertRaisesRegex(ValueError, 'master scope allow'):
            c.classify(self.TLS, with_nginx_master(base), True, False)

    def test_master_scope_allow_b_is_uid0_apparmor_allow(self):
        key = 'wpcaregrid-nginx:production-tls-certificate'
        check = c.checks()[key]
        proof = allow_kernel(check, uid0=True)
        c.verify_kernel(proof, check, plan(), synthetic=True)
        with self.assertRaisesRegex(ValueError, 'allow failed'):
            c.verify_kernel({**proof, 'errno': errno.EACCES}, check, plan(), synthetic=True)
        row = {'id': key, 'binding': c.binding(plan()), 'class': 'master_scope',
               'A': with_nginx_master(witness(errno.EACCES)), 'synthetic_b': True,
               'socket_target': False, 'mask_mechanism': None}
        with patch.object(c, 'checks', return_value={key: check}):
            with self.assertRaisesRegex(ValueError, 'master scope class substitution'):
                c.verify_partition(plan(), [{**row, 'B': {**proof, 'uid0_probe': False, 'uid': 33}}])

    def test_master_scope_rejects_root_or_capable_master_and_bad_witnesses(self):
        base = witness(errno.EACCES)
        cases = {
            'root master': with_master(base, master_uid=0),
            'CapEff': with_master(base, caps={'CapEff': '0000000000000001'}),
            'CapPrm': with_master(base, caps={'CapPrm': '0000000000000001'}),
            'CapAmb': with_master(base, caps={'CapAmb': '0000000000000001'}),
            'root DAC failed': with_master(base, root_errno=errno.EACCES),
            'master DAC undefined': with_master(base, master_errno=errno.ENOENT),
            'worker undefined': with_master(witness(errno.EIO)),
        }
        label = with_master(base); label['master']['label'] = 'unconfined'; cases['label'] = label
        unit = with_master(base); unit['master']['cgroup'] = '0::/system.slice/php8.5-fpm.service\n'; cases['unit'] = unit
        exe = with_master(base); exe['master']['exe'] = '/usr/bin/php8.5'; cases['exe'] = exe
        rootcap = with_master(base); rootcap['root_call']['identity']['caps']['CapEff'] = '0000000000000002'
        cases['capable root witness'] = rootcap
        mcall = with_master(base); mcall['master_call']['identity']['uids'] = [0] * 4; cases['master call uid'] = mcall
        for name, w in cases.items():
            with self.subTest(case=name), self.assertRaises(ValueError):
                c.classify(self.SHADOW, w, True)
        with self.assertRaisesRegex(ValueError, 'master scope allow'):
            c.classify({**self.SHADOW, 'expect': 'allow'}, with_master(base), True)
        # A CLI profile has no service master and no unit namespace: HOLD.
        with self.assertRaisesRegex(ValueError, 'namespace does not match'):
            c.classify({**self.SHADOW, 'profile': 'wpcaregrid-php-cli-production-build'}, with_master(base), True)
        with self.assertRaisesRegex(ValueError, 'without reviewed master'):
            c.verify_master({**self.SHADOW, 'profile': 'wpcaregrid-php-cli-production-build'}, with_master(base))
        for name, mutate in {
            'NoNewPrivs': lambda w: w['master'].update(no_new_privs=0),
            'bounding set': lambda w: w['master']['caps'].update(CapBnd='000001ffffffffff'),
            'master DAC success': lambda w: w['master_call'].update(errno=0),
            'worker DAC success': lambda w: w['call'].update(errno=0),
            'worker uid': lambda w: (w['worker'].update(uids=[34] * 4), w['call']['identity'].update(uids=[34] * 4)),
        }.items():
            w = with_master(base); mutate(w)
            with self.subTest(case=name), self.assertRaises(ValueError):
                c.classify(self.SHADOW, w, True)

    def test_master_scope_b_is_synthetic_uid0(self):
        key = FPM + ':shadow'
        w = with_master(witness(errno.EACCES))
        row = {'id': key, 'binding': c.binding(plan()), 'class': 'master_scope', 'A': w,
               'synthetic_b': True, 'socket_target': False}
        proof = kernel(True)
        with patch.object(c, 'checks', return_value={key: self.SHADOW}):
            self.assertIn(key, plan()['master_scope_checks'])
            # A non-uid0 B proof cannot stand in for the master-scope uid 0 synthetic proof.
            with self.assertRaisesRegex(ValueError, 'master scope class substitution'):
                c.verify_partition(plan(), [{**row, 'B': proof}])
            with self.assertRaisesRegex(ValueError, 'B mode/socket target'):
                c.verify_partition(plan(), [{**row, 'synthetic_b': False, 'B': {**proof, 'uid0_probe': True}}])
            # A caller cannot narrow or widen master scope through the plan.
            with self.assertRaisesRegex(ValueError, 'master scope differs'):
                c.verify_partition({**plan(), 'master_scope_checks': [key]}, [{**row, 'B': proof}])

    def test_exact_inaccessible_point_target_is_systemd_masked(self):
        # P1-a: the target is the InaccessiblePaths= point itself (FPM own-incoming etc.).
        for point, profile, unit in (('/var/lib/wpcaregrid-deploy/production/incoming', FPM, FPM_UNIT),
                                     ('/var/lib/wpcaregrid-deploy/production/database-backups', FPM, FPM_UNIT),
                                     ('/var/lib/wpcaregrid-deploy/production/database-backups',
                                      'wpcaregrid-nginx', 'nginx.service')):
            check = {'profile': profile, 'path': point + '/', 'access': 'r', 'expect': 'deny'}
            w = masked_witness(point=point, target=point + '/', unit=unit)
            self.assertIsNone(w['pre']['missing'])
            with self.subTest(point=point, unit=unit):
                self.assertEqual(c.classify(check, w), 'systemd_masked')
                self.assertEqual(c.layout_of(w), w['host']['before'])
                self.assertTrue(c.synthetic_b(check, w, 'systemd_masked'))
        point = '/var/lib/wpcaregrid-deploy/production/incoming'
        check = {'profile': FPM, 'path': point + '/', 'access': 'r', 'expect': 'deny'}
        with self.assertRaisesRegex(ValueError, 'absent on host'):
            c.classify(check, masked_witness(point=point, target=point + '/', host_exists=False))
        with self.assertRaisesRegex(ValueError, 'allow/non-deny|allow'):
            c.classify({**check, 'expect': 'allow'}, masked_witness(point=point, target=point + '/'))
        shared = '/var/lib/wpcaregrid-deploy/production/shared'   # nginx directive, not FPM
        with self.assertRaisesRegex(ValueError, 'not a reviewed unit directive'):
            c.classify({**check, 'path': shared + '/'}, masked_witness(point=shared, target=shared + '/'))
        key = FPM + ':own-incoming'
        row = {'id': key, 'binding': c.binding(plan()), 'class': 'systemd_masked',
               'A': masked_witness(point=point, target=point + '/'), 'synthetic_b': True, 'socket_target': False}
        with patch.object(c, 'checks', return_value={key: check}):
            with self.assertRaisesRegex(ValueError, 'without B AppArmor proof'):
                c.verify_partition(plan(), [{**row, 'B': None}])

    def test_alias_proof_exact_point_needs_mode000_root_deepest_node(self):
        from hostproof import alias_proof
        point = '/var/lib/wpcaregrid-deploy/production/incoming'
        w = masked_witness(point=point, target=point + '/')
        for field, value in (('mode', 0o40755), ('uid', 33)):
            meta = copy.deepcopy(w['pre']); del meta['alias_proof']
            meta['objects'][-1][field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'misuse'):
                alias_proof(meta, w['pre']['alias_proof']['mountinfo'])
        meta = copy.deepcopy(w['pre']); del meta['alias_proof']; meta['resolved'] = point + '/other'
        with self.assertRaisesRegex(ValueError, 'misuse'):
            alias_proof(meta, w['pre']['alias_proof']['mountinfo'])

    def test_cli_rows_use_host_namespace_and_never_systemd_masked(self):
        cli = {'profile': 'wpcaregrid-php-cli-production-build', 'path': '/home/wpcg-fixture/canary',
               'access': 'r', 'expect': 'deny'}
        self.assertEqual(c.classify(cli, witness(0, namespace='host')), 'live')
        self.assertEqual(c.classify(cli, witness(errno.EACCES, namespace='host')), 'masked')
        with self.assertRaisesRegex(ValueError, 'namespace does not match'):
            c.classify(cli, witness(errno.EACCES, namespace='worker'))
        with self.assertRaisesRegex(ValueError, 'namespace does not match'):
            c.classify(CHECK, witness(errno.EACCES, namespace='host'))
        w = masked_witness()   # a worker-namespace mask presented for a CLI row
        with self.assertRaisesRegex(ValueError, 'namespace does not match'):
            c.classify(cli, w)
        w['namespace'] = 'host'
        with self.assertRaises(ValueError):
            c.classify(cli, w)
        with self.assertRaisesRegex(ValueError, 'CLI rows run outside the unit namespace'):
            c.verify_systemd_mask(cli, masked_witness())
        source = (ACCEPT / 'execution.py').read_text()
        self.assertIn("'worker' if check['profile'] in role_of else 'host'", source)

    def test_row_master_must_be_the_attested_master(self):
        key = FPM + ':shadow'
        row = {'id': key, 'A': with_master(witness(errno.EACCES))}
        attestation = {'masters': {'production': {'label': FPM + ' (enforce)', 'pid': 5, 'start_ticks': 50}}}
        c.verify_row_masters([row], plan(), attestation)
        for change in ({'pid': 6}, {'start_ticks': 51}):
            forged = copy.deepcopy(attestation); forged['masters']['production'].update(change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'attested master'):
                c.verify_row_masters([row], plan(), forged)
        with self.assertRaisesRegex(ValueError, 'attested master'):
            c.verify_row_masters([row], plan(), {'masters': {}})
        self.assertIn('verify_row_masters(rows, plan, live', (ACCEPT / 'composite.py').read_text())
        self.assertIn("'row master differs from attested master'", (ACCEPT / 'execution.py').read_text())

    def test_result_token_is_scoped_and_consumers_require_production(self):
        self.assertNotIn(c.CONTRACT, c.DISPOSABLE_RESULT)
        disposable = {'result': c.DISPOSABLE_RESULT, 'evaluated_contract': c.CONTRACT,
                      'database_anchor_scope': 'DISPOSABLE_TEST_ONLY', 'owner_acceptance': None}
        with self.assertRaisesRegex(ValueError, 'not PRODUCTION scoped'):
            c.consumer_admission(disposable)
        with self.assertRaisesRegex(ValueError, 'not PRODUCTION scoped'):
            c.consumer_admission({**disposable, 'result': c.CONTRACT})
        production = {**disposable, 'result': c.CONTRACT, 'database_anchor_scope': 'PRODUCTION'}
        with self.assertRaisesRegex(ValueError, 'consumption disabled'):
            c.consumer_admission(production)
        enabled = {**c.reviewed_contract(), 'deployment_consumption_enabled': True, 'owner_acceptance': 'x'}
        self.assertTrue(c.consumer_admission({**production, 'owner_acceptance': 'x'}, enabled))
        with self.assertRaisesRegex(ValueError, 'token'):
            c.consumer_admission({**production, 'owner_acceptance': 'x', 'result': c.DISPOSABLE_RESULT}, enabled)
        source = (ACCEPT / 'execution.py').read_text()
        self.assertIn("token=CONTRACT if db_anchor['scope']==dbanchor.SCOPE_PRODUCTION else DISPOSABLE_RESULT", source)
        self.assertIn('return token', source)
        self.assertNotIn('        return CONTRACT\n', source)
        self.assertEqual(c.reviewed_contract()['result_tokens']['DISPOSABLE_TEST_ONLY'], c.DISPOSABLE_RESULT)

    def test_virtualization_probe_uses_absolute_path(self):
        self.assertIn("['/usr/bin/systemd-detect-virt', '--vm']", (ACCEPT / 'dbanchor.py').read_text())

    def test_empty_inaccessible_paths_resets_list(self):
        from hostproof import unit_mask_directives
        self.assertEqual(unit_mask_directives('InaccessiblePaths=/a /b\nInaccessiblePaths=\nInaccessiblePaths=/c\n'),
                         ['/c'])
        self.assertEqual(unit_mask_directives('ProtectHome=yes\nProtectHome=no\n'), [])
        self.assertEqual(unit_mask_directives('InaccessiblePaths=/a\nInaccessiblePaths=\n'), [])

    def test_vm_sizing_and_apt_quiescing(self):
        host = (PKG / 'vm/host-run.sh').read_text()
        self.assertIn('VM_MEMORY_MIB=4096', host)
        self.assertIn('VM_CPUS=2', host)
        self.assertIn('-smp "$VM_CPUS" -m "$VM_MEMORY_MIB"', host)
        self.assertIn('/proc/meminfo', host)
        self.assertIn('fail "host memory', host)
        self.assertIn('apt-daily-upgrade.timer', host)
        self.assertIn('unattended-upgrades.service', host)
        spec_ = importlib.util.spec_from_file_location('vm_provision_apt', ACCEPT / 'vm-provision.py')
        vm = importlib.util.module_from_spec(spec_); spec_.loader.exec_module(vm)
        calls = []
        mysql_version = ['8.4.8-0ubuntu1']
        def fake_run(argv, *a, **k):
            calls.append(argv)
            out = ''.join('%s=1\n' % p if p != 'mysql-server-core' else 'mysql-server-core=%s\n' % mysql_version[0]
                          for p in vm.PACKAGES) if argv[0] == 'dpkg-query' else ''
            return type('P', (), {'stdout': out, 'returncode': 0})()
        def install():
            fake_inrelease = vm.Path('/tmp/wpcg-fake_InRelease')
            def fake_glob(self, pattern):
                return [fake_inrelease] if pattern == '*_InRelease' else []
            pins = c.reviewed_contract()['database_policy']['disposable_test_anchor']['package_source']['top_level_pins']
            inventory = [{'package': name, 'version': version, 'architecture': 'amd64'}
                         for name, version in pins.items()]
            inventory.append({'package': 'util-linux', 'version': '2.41.3-3ubuntu2.2',
                              'architecture': 'amd64'})
            with patch.object(vm, 'run', side_effect=fake_run), \
                 patch.object(vm, 'place'), patch.object(vm.os, 'unlink'), \
                 patch.object(vm.Path, 'glob', fake_glob), patch.object(vm.Path, 'write_text'), \
                 patch.object(vm.Path, 'is_file', return_value=True), \
                 patch.object(vm.Path, 'is_symlink', return_value=False), \
                 patch.object(vm, 'sha', return_value='b' * 64), \
                 patch.object(vm, 'bundle_downloads', return_value=[{
                     'package': 'nginx', 'version': pins['nginx'], 'architecture': 'amd64',
                     'file': 'nginx.deb', 'sha256': 'b' * 64, 'size': 1}]), \
                 patch.object(vm, 'installed_inventory', return_value=inventory), \
                 patch.object(vm, 'verify_installed', return_value={
                     'util_linux': '2.41.3-3ubuntu2.2',
                     'mysql_server_core': '8.4.13-0ubuntu0.26.04.2',
                     'inventory_sha256': 'b' * 64, 'inventory_count': len(inventory)}), \
                 patch.object(vm.subprocess, 'run', return_value=type('P', (), {'stdout': 'inactive\n'})()):
                vm.apt_install(c.reviewed_contract()['database_policy']['disposable_test_anchor'])
        self.assertIn('mysql-server-core', vm.PACKAGES)
        install()
        self.assertEqual(calls[0][:3], ['systemctl', 'mask', '--now'])
        self.assertTrue(set(vm.APT_BACKGROUND) <= set(calls[0]))
        apt = [x for x in calls if x[0] == 'apt-get']
        self.assertEqual(len(apt), 3)
        for argv in apt:
            self.assertIn('DPkg::Lock::Timeout=600', argv)
        self.assertIn('--download-only', apt[1])
        self.assertIn('--no-download', apt[2])
        self.assertIn('Acquire::Check-Valid-Until=true', apt[0])
        self.assertNotIn('Acquire::Check-Valid-Until=false', ' '.join(' '.join(a) for a in apt))
        self.assertTrue(all(pin in ' '.join(apt[1]) for pin in
                            (p + '=' + v for p, v in
                             c.reviewed_contract()['database_policy']['disposable_test_anchor']
                             ['package_source']['top_level_pins'].items())))
        with patch.object(vm, 'run'), patch.object(vm.subprocess, 'run',
                                                   return_value=type('P', (), {'stdout': 'active\n'})()):
            with self.assertRaisesRegex(ValueError, 'background apt unit still active'):
                vm.quiesce_apt()
        source = vm.package_source(c.reviewed_contract()['database_policy']['disposable_test_anchor'])
        base = [{'package': name, 'version': version, 'architecture': 'amd64'}
                for name, version in source['top_level_pins'].items()]
        base.append({'package': 'util-linux', 'version': '2.41.3-3ubuntu2.2',
                     'architecture': 'amd64'})
        for wrong in ('8.0.44-0ubuntu1', '9.1.0-0ubuntu1'):
            bad_source = copy.deepcopy(source)
            bad_source['top_level_pins']['mysql-server-core'] = wrong
            inventory = copy.deepcopy(base)
            for row in inventory:
                if row['package'] == 'mysql-server-core':
                    row['version'] = wrong
            with self.assertRaisesRegex(ValueError, 'not a single MySQL 8.4 package'):
                vm.verify_installed(bad_source, [], inventory)

    def test_provisioner_creates_masked_host_targets(self):
        spec_ = importlib.util.spec_from_file_location('vm_provision_masks', ACCEPT / 'vm-provision.py')
        vm = importlib.util.module_from_spec(spec_); spec_.loader.exec_module(vm)
        matrix = c.read_json(ACCEPT / 'legacy-matrix.json'); fx = matrix['fixtures']
        links = {x['path']: x['target'] for x in fx['symlinks']}
        def resolve(path):
            parts = path.rstrip('/').split('/')[1:]; current = ''
            for index, part in enumerate(parts):
                nxt = current + '/' + part
                if nxt in links:
                    target = links[nxt] if links[nxt].startswith('/') else current + '/' + links[nxt]
                    return resolve(os.path.normpath(target) + ''.join('/' + x for x in parts[index + 1:]))
                current = nxt
            return current
        placed = set()
        with patch.object(vm, 'place', side_effect=lambda path, *a, **k: placed.add(str(path))), \
             patch.object(vm, 'uid', return_value=999), patch.object(vm, 'gid', return_value=999):
            vm.mandatory_paths()
        made = {f['path'] for f in fx['files']} | {d['path'] for d in fx['mkdirs']} | placed | {'/etc/shadow'}
        missing = vm.masked_target_paths(matrix, realpath=resolve, exists=lambda p: p in made)
        self.assertEqual(missing, ['/var/lib/wpcaregrid-deploy/staging-next/shared/storage/logs/wpcg-probe',
                                   '/var/www/wpcaregrid/.env'])
        made |= set(missing)
        self.assertEqual(vm.masked_target_paths(matrix, realpath=resolve, exists=lambda p: p in made), [])


COREUTILS = '/usr/lib/cargo/bin/coreutils/id'
UUTILS_NAMES = ['/usr/bin/coreutils', '/usr/lib/cargo/bin/coreutils/[', COREUTILS]
BUILD = 'wpcaregrid-php-cli-production-build'


def hardlinked_witness(names=UUTILS_NAMES, nlink=3, evidence=True, errno_=0):
    w = witness(errno_, namespace='host')
    target = {'path': COREUTILS, 'dev': os.makedev(8, 1), 'ino': 4242, 'mode': 0o100755, 'uid': 0, 'gid': 0,
              'nlink': nlink, 'ctime_ns': 9, 'acl': 'user::rwx\ngroup::r-x\nother::r-x\n'}
    for meta in (w['pre'], w['post'], w['host']['before'], w['host']['after']):
        meta['objects'].append(copy.deepcopy(target))
        meta['resolved'] = COREUTILS
        meta['links'] = [{'path': '/usr/bin/id', 'target': COREUTILS, 'uid': 0}]
    if evidence:
        w['hardlinks'] = {'method': 'xdev-scandir-v1', 'mount_point': '/', 'dev': target['dev'],
                          'ino': target['ino'], 'nlink': nlink, 'ctime_ns': 9, 'names': list(names),
                          'scanned_entries': 1000, 'limit': 512, 'complete': True}
    return w


def b_proof(path, resolved, serial, error=errno.EACCES):
    proof = kernel(True)
    proof.update(profile=BUILD, label=BUILD + ' (enforce)', path=path, resolved_path=resolved, access='x',
                 errno=error)
    proof['audit'] = {**proof['audit'], 'profile': BUILD, 'path': resolved, 'access': 'x', 'serial': serial}
    return proof


class HardlinkAliases(unittest.TestCase):
    CHECK = {'profile': BUILD, 'path': '/usr/bin/id', 'access': 'x', 'expect': 'deny', 'id': 'exec-id'}
    KEY = BUILD + ':exec-id'

    def row(self, w=None, aliases=None):
        w = w or hardlinked_witness()
        if aliases is None:
            aliases = {n: b_proof(n, n, 'alias:' + n) for n in UUTILS_NAMES if n != COREUTILS}
        return {'id': self.KEY, 'binding': c.binding(plan()), 'class': 'live', 'A': w,
                'B': b_proof('/usr/bin/id', COREUTILS, 'primary'), 'B_aliases': aliases,
                'synthetic_b': True, 'socket_target': False}

    def partition(self, row):
        with patch.object(c, 'checks', return_value={self.KEY: self.CHECK}), \
             patch.object(c, 'verify_nonabsent_coverage'):
            c.verify_partition(plan(), [row])

    def test_every_name_with_b_denial_passes(self):
        w = hardlinked_witness()
        self.assertEqual(c.classify(self.CHECK, w), 'live')
        self.assertEqual(c.hardlink_aliases(self.CHECK, w), UUTILS_NAMES[:2])
        self.partition(self.row())

    def test_missing_extra_or_undenied_alias_proof_holds(self):
        row = self.row(); del row['B_aliases'][UUTILS_NAMES[0]]
        with self.assertRaisesRegex(ValueError, 'missing or extra'):
            self.partition(row)
        row = self.row(); row['B_aliases']['/usr/bin/other'] = b_proof('/usr/bin/other', '/usr/bin/other', 'x')
        with self.assertRaisesRegex(ValueError, 'missing or extra'):
            self.partition(row)
        row = self.row(); row['B_aliases'] = {}
        with self.assertRaisesRegex(ValueError, 'missing or extra'):
            self.partition(row)
        row = self.row(); row['B_aliases'][UUTILS_NAMES[1]] = b_proof(UUTILS_NAMES[1], UUTILS_NAMES[1], 's', error=0)
        with self.assertRaisesRegex(ValueError, 'denial missing'):
            self.partition(row)
        row = self.row(); row['B_aliases'][UUTILS_NAMES[1]]['audit']['serial'] = 'primary'
        with self.assertRaisesRegex(ValueError, 'audit record reused'):
            self.partition(row)
        row = self.row(); row['B_aliases'][UUTILS_NAMES[0]]['resolved_path'] = COREUTILS
        with self.assertRaisesRegex(ValueError, 'alias B proof mismatch'):
            self.partition(row)
        row = self.row(); row['B_aliases'][UUTILS_NAMES[0]]['uid0_probe'] = True
        with self.assertRaisesRegex(ValueError, 'alias B proof mismatch'):
            self.partition(row)
        row = self.row(); row['B_aliases'][UUTILS_NAMES[0]]['synthetic'] = False
        with self.assertRaisesRegex(ValueError, 'synthetic/live substitution'):
            self.partition(row)

    def test_enumeration_must_be_complete_and_bound_to_a(self):
        cases = {
            'no enumeration': hardlinked_witness(evidence=False),
            'count != nlink': hardlinked_witness(names=UUTILS_NAMES[:2]),
            'target not enumerated': hardlinked_witness(names=['/a', '/b', '/c']),
        }
        w = hardlinked_witness(); w['hardlinks']['nlink'] = 4; cases['nlink differs from A'] = w
        w = hardlinked_witness(); w['hardlinks']['ino'] = 1; cases['other inode'] = w
        w = hardlinked_witness(); w['hardlinks']['dev'] = 1; cases['other device'] = w
        w = hardlinked_witness(); w['hardlinks']['complete'] = False; cases['incomplete'] = w
        w = hardlinked_witness(); w['hardlinks']['names'] = list(reversed(UUTILS_NAMES)); cases['unsorted'] = w
        w = hardlinked_witness(); w['hardlinks']['names'][0] = 'relative'; cases['relative'] = w
        many = sorted(['/usr/lib/x%04d' % i for i in range(600)] + [COREUTILS])
        cases['limit exceeded'] = hardlinked_witness(names=many, nlink=len(many))
        w = hardlinked_witness(); w['host']['before']['objects'][-1]['nlink'] = 2
        w['host']['after'] = copy.deepcopy(w['host']['before']); cases['host view differs'] = w
        for name, w in cases.items():
            with self.subTest(case=name), self.assertRaises(ValueError):
                c.classify(self.CHECK, w)
        single = witness(0, namespace='host')
        single['hardlinks'] = hardlinked_witness()['hardlinks']
        with self.assertRaisesRegex(ValueError, 'single-name target'):
            c.classify({**self.CHECK, 'path': '/'}, single)

    def test_hardlinked_allow_row_holds(self):
        allow = {**self.CHECK, 'expect': 'allow', 'id': 'exec-own-php85'}
        with self.assertRaisesRegex(ValueError, 'hardlinked allow target: HOLD'):
            c.classify(allow, hardlinked_witness())

    def mountinfo(self, base, extra=''):
        st = os.stat(base)
        return f'1 0 {os.major(st.st_dev)}:{os.minor(st.st_dev)} / {base} rw - tmpfs t rw\n' + extra

    def test_real_bounded_xdev_enumeration(self):
        from hostproof import hardlink_names
        with tempfile.TemporaryDirectory() as td:
            base = Path(td) / 'fs'; (base / 'a').mkdir(parents=True); (base / 'b').mkdir()
            target = base / 'a' / 'f'; target.write_text('x')
            os.link(target, base / 'a' / 'g'); os.link(target, base / 'b' / 'h')
            (base / 'single').write_text('y')
            result = hardlink_names(str(target), self.mountinfo(str(base)))
            self.assertEqual(result['names'], sorted(str(p) for p in (target, base / 'a/g', base / 'b/h')))
            self.assertEqual(result['nlink'], 3)
            self.assertTrue(result['complete'])
            with self.assertRaisesRegex(ValueError, 'limit exceeded'):
                hardlink_names(str(target), self.mountinfo(str(base)), limit=2)
            ticks = iter([0, 0, 10_000] + [10_000] * 100)
            with self.assertRaisesRegex(ValueError, 'time limit'):
                hardlink_names(str(target), self.mountinfo(str(base)), clock=lambda: next(ticks))
            with self.assertRaisesRegex(ValueError, 'single-name'):
                hardlink_names(str(base / 'single'), self.mountinfo(str(base)))
            # A bind/other mount point inside the walk is not crossed: its names are not visible.
            dev = os.stat(base).st_dev
            bind = f'2 1 {os.major(dev)}:{os.minor(dev)} /b {base}/b rw - tmpfs t rw\n'
            with self.assertRaisesRegex(ValueError, 'not visible here'):
                hardlink_names(str(target), self.mountinfo(str(base), bind))
            # A name outside the full-device mount's tree is invisible: count != nlink.
            os.link(target, Path(td) / 'outside')
            with self.assertRaisesRegex(ValueError, 'found 3 != st_nlink 4'):
                hardlink_names(str(target), self.mountinfo(str(base)))
            twice = self.mountinfo(str(base)) + f'3 1 {os.major(dev)}:{os.minor(dev)} / /other rw - tmpfs t rw\n'
            with self.assertRaisesRegex(ValueError, 'exactly one full-device mount'):
                hardlink_names(str(target), twice)

    def test_collector_enumerates_and_proves_every_name(self):
        source = (ACCEPT / 'execution.py').read_text()
        self.assertIn('for name in hardlink_aliases(check,witness):', source)
        self.assertIn("'hardlink alias not denied: '", source)
        self.assertIn("'B_aliases':aliases", source)
        self.assertIn("witness['hardlinks'] = hardlink_names(host_before['resolved'])",
                      (ACCEPT / 'composite.py').read_text())


def procfs_witness(target='/proc/sysrq-trigger', super_opts='rw,hidepid=invisible,subset=pid',
                   unit=FPM_UNIT, host_exists=True, errno_=errno.ENOENT, profile_ns='worker'):
    from hostproof import alias_proof
    root_dev, proc_dev = os.makedev(8, 1), os.makedev(0, 30)
    mountinfo = ('20 1 8:1 / / rw,relatime shared:1 - ext4 /dev/vda1 rw\n'
                 f'31 20 0:30 / /proc rw,nosuid,nodev,noexec shared:12 - proc proc {super_opts}\n')
    top = '/proc/' + Path(target).parts[2]
    meta = {'objects': [{'path': '/', 'dev': root_dev, 'ino': 2, 'mode': 0o40755, 'uid': 0, 'gid': 0,
                         'nlink': 20, 'ctime_ns': 1, 'acl': 'user::rwx\ngroup::r-x\nother::r-x\n'},
                        {'path': '/proc', 'dev': proc_dev, 'ino': 1, 'mode': 0o40555, 'uid': 0, 'gid': 0,
                         'nlink': 9, 'ctime_ns': 1, 'acl': 'user::r-x\ngroup::r-x\nother::r-x\n'}],
            'links': [], 'missing': top, 'resolved': top, 'mnt_ns': 'mnt:[2]', 'alias_scan_complete': True}
    meta['alias_proof'] = alias_proof(meta, mountinfo)
    host_objects = [{'path': '/', 'dev': root_dev, 'ino': 2, 'mode': 0o40755, 'uid': 0, 'nlink': 20},
                    {'path': '/proc', 'dev': os.makedev(0, 22), 'ino': 1, 'mode': 0o40555, 'uid': 0, 'nlink': 300}]
    if host_exists:
        host_objects.append({'path': target, 'dev': os.makedev(0, 22), 'ino': 4026531, 'mode': 0o100200,
                             'uid': 0, 'nlink': 1})
    host = {'objects': host_objects, 'links': [], 'resolved': target if host_exists else top,
            'missing': None if host_exists else top, 'mnt_ns': 'mnt:[1]'}
    worker = {'pid': 7, 'uids': [33] * 4, 'gids': [33] * 4, 'groups': [33], 'label': FPM + ' (enforce)',
              'caps': dict(ZERO_CAPS), 'cgroup': f'0::/system.slice/{unit}\n', 'mnt_ns': 'mnt:[2]'}
    call = {'identity': {'uids': [33] * 4, 'gids': [33] * 4, 'groups': [33], 'label': 'unconfined',
                         'caps': dict(ZERO_CAPS), 'mnt_ns': 'mnt:[2]'}, 'errno': errno_, 't0': 200, 't1': 300}
    return {'worker': worker, 'namespace': profile_ns, 'pre': copy.deepcopy(meta), 'post': copy.deepcopy(meta),
            'call': call, 'host': {'before': copy.deepcopy(host), 'after': copy.deepcopy(host)}}


class ProcfsSubsetMask(unittest.TestCase):
    SYSRQ = {'profile': FPM, 'id': 'proc-sysrq', 'path': '/proc/sysrq-trigger', 'access': 'w', 'expect': 'deny'}
    DROP = {'profile': FPM, 'id': 'proc-sys-write', 'path': '/proc/sys/vm/drop_caches', 'access': 'w',
            'expect': 'deny'}

    def test_reviewed_unit_sets_proc_subset_pid(self):
        from hostproof import pinned_unit_proc_subset, unit_proc_subset
        self.assertEqual(pinned_unit_proc_subset(FPM_UNIT)[0], 'pid')
        self.assertEqual(pinned_unit_proc_subset('nginx.service')[0], 'all')
        self.assertEqual(unit_proc_subset('ProcSubset=pid\nProcSubset=all\n'), 'all')
        self.assertEqual(unit_proc_subset('ProcSubset=all\nProcSubset=pid\n'), 'pid')
        self.assertEqual(unit_proc_subset('ProcSubset=pid\nProcSubset=\n'), 'all')
        with self.assertRaises(ValueError):
            unit_proc_subset('ProcSubset=everything\n')

    def test_positive_sysrq_and_drop_caches(self):
        for check in (self.SYSRQ, self.DROP):
            w = procfs_witness(check['path'])
            with self.subTest(path=check['path']):
                self.assertEqual(c.mask_mechanism(check, w), 'procfs_subset_pid')
                self.assertEqual(c.classify(check, w), 'systemd_masked')
                self.assertTrue(c.synthetic_b(check, w, 'systemd_masked'))
        self.assertEqual(procfs_witness(self.DROP['path'])['pre']['missing'], '/proc/sys')

    def test_hold_cases(self):
        cases = {
            'allow row': ({**self.SYSRQ, 'expect': 'allow'}, procfs_witness()),
            'PID path': ({**self.SYSRQ, 'path': '/proc/1/environ', 'access': 'r'}, procfs_witness('/proc/1/environ')),
            'self path': ({**self.SYSRQ, 'path': '/proc/self/environ', 'access': 'r'},
                          procfs_witness('/proc/self/environ')),
            'not subset mount': (self.SYSRQ, procfs_witness(super_opts='rw,hidepid=invisible')),
            'nginx unit without ProcSubset': ({**self.SYSRQ, 'profile': 'wpcaregrid-nginx'},
                                             procfs_witness(unit='nginx.service')),
            'unpinned unit': (self.SYSRQ, procfs_witness(unit='php8.5-fpm.service')),
            'absent on host': (self.SYSRQ, procfs_witness(host_exists=False)),
            'visible to worker': (self.SYSRQ, procfs_witness(errno_=errno.EACCES)),
        }
        w = procfs_witness(); w['host']['after']['objects'][-1]['ino'] = 1; cases['host changed'] = (self.SYSRQ, w)
        for name, (check, w) in cases.items():
            with self.subTest(case=name), self.assertRaises(ValueError):
                c.classify(check, w)
        with self.assertRaisesRegex(ValueError, 'PID procfs entry'):
            c.verify_procfs_subset({**self.SYSRQ, 'path': '/proc/1/environ'}, procfs_witness('/proc/1/environ'))
        with self.assertRaisesRegex(ValueError, 'not a subset=pid procfs mount'):
            c.verify_procfs_subset(self.SYSRQ, procfs_witness(super_opts='rw'))
        with self.assertRaisesRegex(ValueError, 'does not set ProcSubset=pid'):
            c.verify_procfs_subset({**self.SYSRQ, 'profile': 'wpcaregrid-nginx'}, procfs_witness(unit='nginx.service'))
        with self.assertRaisesRegex(ValueError, 'absent on host'):
            c.verify_procfs_subset(self.SYSRQ, procfs_witness(host_exists=False))

    def test_cli_row_holds(self):
        cli = {**self.SYSRQ, 'profile': BUILD}
        with self.assertRaisesRegex(ValueError, 'namespace does not match'):
            c.classify(cli, procfs_witness())
        with self.assertRaisesRegex(ValueError, 'CLI rows run outside the unit namespace'):
            c.verify_procfs_subset(cli, procfs_witness())

    def proof(self, check, synthetic=True):
        proof = kernel(synthetic)
        proof.update(profile=FPM, label=FPM + ' (enforce)', path=check['path'], resolved_path=check['path'],
                     access='w')
        proof['audit'] = {**proof['audit'], 'profile': FPM, 'path': check['path'], 'access': 'w'}
        return proof

    def test_partition_requires_b_and_recomputes_mechanism(self):
        key = FPM + ':proc-sysrq'
        row = {'id': key, 'binding': c.binding(plan()), 'class': 'systemd_masked', 'A': procfs_witness(),
               'B': self.proof(self.SYSRQ), 'B_aliases': {}, 'synthetic_b': True, 'socket_target': False,
               'mask_mechanism': 'procfs_subset_pid'}
        with patch.object(c, 'checks', return_value={key: self.SYSRQ}), \
             patch.object(c, 'verify_nonabsent_coverage'):
            c.verify_partition(plan(), [row])
            with self.assertRaisesRegex(ValueError, 'without B AppArmor proof'):
                c.verify_partition(plan(), [{**row, 'B': None}])
            with self.assertRaisesRegex(ValueError, 'synthetic/live substitution'):
                c.verify_partition(plan(), [{**row, 'B': self.proof(self.SYSRQ, synthetic=False)}])
            for wrong in ('inaccessible_path', None):
                with self.subTest(mechanism=wrong), self.assertRaisesRegex(ValueError, 'mechanism substitution'):
                    c.verify_partition(plan(), [{**row, 'mask_mechanism': wrong}])
            with self.assertRaisesRegex(ValueError, 'class substitution'):
                c.verify_partition(plan(), [{**row, 'class': 'absent', 'B': None, 'synthetic_b': None,
                                             'socket_target': None, 'mask_mechanism': None}])
        source = (ACCEPT / 'execution.py').read_text()
        self.assertIn("'mask_mechanism':(mask_mechanism(check,witness)", source)

    def test_inaccessible_mask_mechanism_is_recorded_too(self):
        self.assertEqual(c.mask_mechanism(MasterScopeAndSystemdMask.HOME, masked_witness()), 'inaccessible_path')
        self.assertIsNone(c.mask_mechanism(CHECK, witness(errno.EACCES)))


def seccomp_witness(available=False, plan_=None, **overrides):
    """Seal a witness through the producer's own material/seal functions.

    The fixture never computes its own digest: it calls the same
    `capability_document` -> `seal_capability` path `dump_capability()` uses, so
    a producer/verifier key-set drift fails these tests instead of hiding in a
    hand-maintained dictionary.
    """
    p = plan() if plan_ is None else plan_
    pin = sec.rule()['filter_sha256']
    material = sec.capability_document(
        pin, sec.rule()['filter_instructions'], available,
        None if available else errno.EINVAL,
        None if available else sec.CAUSE_CHECKPOINT_RESTORE,
        {'seccomp': 2, 'seccomp_filters': 1, 'no_new_privs': 1},
        config={'path': '/boot/config-test', 'key': 'CONFIG_CHECKPOINT_RESTORE',
                'value': 'y' if available else 'n'})
    material.update(overrides)
    witness = sec.seal_capability(material, pin if available else None)
    return dict(witness, binding=c.binding(p))


def resealed(w):
    """Recompute the producer digest over the producer projection, keeping extras.

    Unknown/extra/loaded keys stay in the candidate so the verifier's own exact
    shape and pinned-bytes checks, not this helper, decide their fate.
    """
    material = sec.capability_material(w)
    return dict(w, capability_sha256=c.digest(material))


class SeccompNetlink(unittest.TestCase):
    PROFILE = 'wpcaregrid-php-cli-production-build'
    PIN = sec.rule()['filter_sha256']

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.builder = Path(cls.tmp.name) / 'filter-builder'
        subprocess.run(['cc', '-O2', '-Wall', '-Wextra', '-Werror',
                        str(PKG / sec.rule()['filter_source']), '-o', str(cls.builder)],
                       check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @staticmethod
    def identity(label):
        return {'uids': [33] * 4, 'gids': [33] * 4, 'groups': [33], 'label': label,
                'caps': {k: '0000000000000000' for k in ('CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb')}}

    def attestation(self, witness):
        attested = {'filter_sha256': self.PIN, 'install_sha256': self.PIN,
                    'instructions': sec.rule()['filter_instructions'],
                    'mode': 2, 'filters': 1, 'no_new_privs': 1, 'pid': 43,
                    'capability_sha256': witness['capability_sha256'],
                    'state_before_request': {'seccomp': 2, 'seccomp_filters': 1, 'no_new_privs': 1},
                    'post_exec': {'seccomp': 2, 'seccomp_filters': 1, 'no_new_privs': 1}}
        if witness['available']:
            attested.update(dump=sec.DUMP, bytes_verified=True,
                            assurance=sec.ASSURANCE_BYTES, loaded_sha256=self.PIN,
                            dump_errno=None, dump_cause=None)
        else:
            attested.update(dump=sec.DUMP_UNAVAILABLE, bytes_verified=False,
                            assurance=sec.ASSURANCE_BEHAVIOUR, loaded_sha256=None,
                            dump_errno=errno.EINVAL, dump_cause=witness['cause'])
        return attested

    def row(self, available=False, profile=None, errno_confined=errno.EPERM):
        witness = seccomp_witness(available=available)
        profile = profile or self.PROFILE
        base = {'pid': 41, 'errno': 0, 'step': 'socket', 't0': 200, 't1': 300,
                'identity': self.identity('unconfined'), 'seccomp': None,
                'seccomp_state': {'seccomp': 0, 'seccomp_filters': -1, 'no_new_privs': 1}}
        control = {'pid': 42, 'errno': 0, 'step': 'socket', 't0': 320, 't1': 420,
                   'identity': self.identity(profile + ' (enforce)'), 'seccomp': None,
                   'seccomp_state': {'seccomp': 0, 'seccomp_filters': -1, 'no_new_privs': 1}}
        attestation = self.attestation(witness)
        confined = {'pid': 43, 'errno': errno_confined, 'step': 'socket', 't0': 440, 't1': 540,
                    'identity': self.identity(profile + ' (enforce)'), 'seccomp': attestation,
                    'seccomp_state': {'seccomp': 2, 'seccomp_filters': 1, 'no_new_privs': 1}}
        return {'kind': 'net', 'mechanism': 'seccomp',
                'spec': {'action': 'create', 'expect': 'deny', 'family': 'AF_NETLINK', 'type': 'SOCK_RAW'},
                'baseline': base, 'apparmor_control': control, 'confined': confined,
                'seccomp': confined['seccomp'], 'audit': None,
                'audit_absence': {'profile': profile, 'pid': 43, 'matched': 0, 'window': [440, 540]}}

    def verify(self, row, witness, raw=None):
        return c.verify_seccomp_row(self.PROFILE, 'net:netlink-raw-create', row, row['spec'],
                                    plan(), raw or [], witness)

    # --- source, semantics and real-kernel behaviour -------------------------

    def test_compiled_source_is_the_pinned_program(self):
        emitted = Path(self.tmp.name) / 'emitted.bpf'
        subprocess.run([str(self.builder), str(emitted)], check=True)
        self.assertEqual(emitted.read_bytes(), sec.program_bytes())
        self.assertEqual(len(sec.decode(sec.program_bytes())), 11)
        with patch.object(sec, 'rule', return_value=dict(sec.rule(), filter_sha256='0' * 64)):
            with self.assertRaisesRegex(ValueError, 'pinned seccomp filter bytes changed'):
                sec.program_bytes()

    def test_program_denies_only_af_netlink_and_kills_other_abis(self):
        data = sec.program_bytes()
        self.assertEqual(sec.simulate(data, sec.AUDIT_ARCH_X86_64, 41, 16),
                         {'action': 'errno', 'errno': errno.EPERM})
        self.assertEqual(sec.simulate(data, sec.AUDIT_ARCH_X86_64, 41, 1), {'action': 'allow'})
        self.assertEqual(sec.simulate(data, sec.AUDIT_ARCH_X86_64, 0, 0), {'action': 'allow'})
        self.assertEqual(sec.simulate(data, sec.AUDIT_ARCH_I386, 41, 16), {'action': 'kill_process'})
        self.assertEqual(sec.simulate(data, sec.AUDIT_ARCH_X86_64, sec.X32_SYSCALL_BIT + 41, 16),
                         {'action': 'kill_process'})
        self.assertEqual(sec.simulate(data, sec.AUDIT_ARCH_X86_64, sec.X32_SYSCALL_BIT, 0),
                         {'action': 'kill_process'})

    def test_contract_declares_the_measured_attestation_model(self):
        doc = sec.rule()['attestation']
        self.assertEqual(doc['primary'], sec.DUMP)
        self.assertEqual(doc['fallback'], sec.ASSURANCE_BEHAVIOUR)
        self.assertEqual(doc['fallback_cause_errno'], errno.EINVAL)
        self.assertEqual(doc['fallback_requires_filter_state'],
                         {'seccomp': 2, 'seccomp_filters': 1, 'no_new_privs': 1})
        self.assertIn('never claims', doc['fallback_limit'])

    def test_real_kernel_denies_netlink_after_exec_and_kills_x32(self):
        data = sec.program_bytes()
        # A real filtered process: AF_NETLINK -> EPERM, AF_UNIX stream -> created.
        pid = os.fork()
        if pid == 0:
            try:
                sec.install(data)
                import socket as socket_module
                try:
                    socket_module.socket(socket_module.AF_NETLINK, socket_module.SOCK_RAW, 0)
                    os._exit(40)
                except OSError as exc:
                    if exc.errno != errno.EPERM:
                        os.write(2, ('CHILD_NETLINK_ERRNO=%d\n' % exc.errno).encode())
                        os._exit(44)
                created = socket_module.socket(socket_module.AF_UNIX, socket_module.SOCK_STREAM, 0)
                created.close()
                os._exit(0)
            except BaseException as exc:
                os.write(2, ('CHILD_EXC=%s:%s\n' % (type(exc).__name__, exc)).encode())
                os._exit(41)
        _, status = os.waitpid(pid, 0)
        self.assertTrue(os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, status)
        # The filter survives execve.
        pid = os.fork()
        if pid == 0:
            try:
                sec.install(data)
                program = ('import socket\n'
                           'try:\n socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 0)\n'
                           'except OSError as e: raise SystemExit(0 if e.errno==1 else 1)\n'
                           'raise SystemExit(2)\n')
                os.execv(sys.executable, [sys.executable, '-c', program])
            except BaseException:
                os._exit(41)
        _, status = os.waitpid(pid, 0)
        self.assertTrue(os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, status)
        # The x32 syscall-number guard is enforced by the kernel, before dispatch.
        pid = os.fork()
        if pid == 0:
            try:
                sec.install(data)
                import ctypes as ctypes_module
                ctypes_module.CDLL(None, use_errno=True).syscall(
                    ctypes_module.c_long(sec.X32_SYSCALL_BIT + 41), ctypes_module.c_int(16),
                    ctypes_module.c_int(3), ctypes_module.c_int(0))
                os._exit(42)
            except BaseException:
                os._exit(43)
        _, status = os.waitpid(pid, 0)
        self.assertTrue(os.WIFSIGNALED(status) and os.WTERMSIG(status) == 31, status)

    def test_guard_probe_kills_the_i386_and_x32_entries_only_with_the_filter(self):
        """Real kernel proof of the pinned program's kill branches, with controls.

        These are the branches that cannot be read back from a kernel without
        PTRACE_SECCOMP_GET_FILTER, so they are exercised directly: the control
        shows the entry path works unfiltered and the filtered child dies by
        SIGSYS at the same instruction.
        """
        import signal
        probe = Path(self.tmp.name) / 'seccomp-guard-probe'
        subprocess.run(['cc', '-O2', '-Wall', '-Wextra', '-Werror', '-static',
                        str(PKG / 'vm/seccomp-guard-probe.c'), '-o', str(probe)],
                       check=True, capture_output=True)

        def run(mode, filtered):
            pid = os.fork()
            if pid == 0:
                try:
                    if filtered:
                        sec.install(sec.program_bytes())
                    os.execv(str(probe), [str(probe), mode])
                finally:
                    os._exit(70)
            _, status = os.waitpid(pid, 0)
            if os.WIFSIGNALED(status):
                return {'signal': os.WTERMSIG(status)}
            self.assertTrue(os.WIFEXITED(status))
            return {'exit': os.WEXITSTATUS(status)}

        control = {mode: run(mode, False) for mode in ('netlink', 'unix', 'i386', 'x32')}
        filtered = {mode: run(mode, True) for mode in ('netlink', 'unix', 'i386', 'x32')}
        # The unfiltered control reaches every entry path without a seccomp kill.
        for mode, outcome in control.items():
            self.assertNotIn('signal', outcome, mode)
        self.assertEqual(control['netlink'].get('exit'), 0)
        self.assertEqual(control['i386'].get('exit'), 0)
        # The pinned program denies only AF_NETLINK and kills the foreign ABIs.
        self.assertEqual(filtered['netlink'].get('exit'), 3)
        self.assertEqual(filtered['unix'].get('exit'), 0)
        for mode in ('i386', 'x32'):
            self.assertEqual(filtered[mode].get('signal'), signal.SIGSYS, mode)

    # --- attestation model ---------------------------------------------------

    def test_classify_unavailable_needs_a_measured_filter_and_records_config_conflict(self):
        with self.assertRaisesRegex(ValueError, 'missing installation'):
            sec._classify_unavailable({'seccomp': 0, 'seccomp_filters': -1}, {'value': None})
        one = {'seccomp': 2, 'seccomp_filters': 1}
        self.assertEqual(sec._classify_unavailable(one, {'value': 'n'}),
                         (sec.CAUSE_CHECKPOINT_RESTORE, False))
        self.assertEqual(sec._classify_unavailable(one, {'value': None}),
                         (sec.CAUSE_REQUEST_ABSENT, False))
        # An enabled config that still refuses is recorded, never hidden.
        self.assertEqual(sec._classify_unavailable(one, {'value': 'y'}),
                         (sec.CAUSE_REQUEST_ABSENT, True))

    @staticmethod
    def _capability(available):
        pin = sec.rule()['filter_sha256']
        material = sec.capability_document(
            pin, 11, available, None if available else errno.EINVAL,
            None if available else sec.CAUSE_CHECKPOINT_RESTORE,
            {'seccomp': 2, 'seccomp_filters': 1, 'no_new_privs': 1},
            config={'path': None, 'key': 'CONFIG_CHECKPOINT_RESTORE', 'value': None})
        return sec.seal_capability(material, pin if available else None)

    def _attest(self, available, filter_bytes):
        import contextlib
        mocked = ({'side_effect': filter_bytes} if isinstance(filter_bytes, BaseException)
                  else {'return_value': filter_bytes})
        filtered = {'seccomp': 2, 'seccomp_filters': 1, 'no_new_privs': 1}
        with patch.object(sec, 'dump_capability', return_value=self._capability(available)), \
                patch.object(sec, '_wait_filter_state', return_value=filtered), \
                patch.object(sec, '_stopped', lambda pid: contextlib.nullcontext()), \
                patch.object(sec, 'status', return_value=filtered), \
                patch.object(sec, '_filter_bytes', **mocked):
            return sec.attest(1234)

    def test_attest_records_the_measured_fallback_only_after_a_filter_state_read(self):
        attested = self._attest(False, sec.DumpUnavailable(errno.EINVAL))
        self.assertEqual(attested['dump'], sec.DUMP_UNAVAILABLE)
        self.assertFalse(attested['bytes_verified'])
        self.assertIsNone(attested['loaded_sha256'])
        self.assertEqual(attested['install_sha256'], sec.rule()['filter_sha256'])
        self.assertEqual(attested['dump_errno'], errno.EINVAL)
        self.assertEqual(attested['dump_cause'], sec.CAUSE_CHECKPOINT_RESTORE)
        self.assertEqual(attested['assurance'], sec.ASSURANCE_BEHAVIOUR)
        self.assertEqual(attested['state_before_request'],
                         {'seccomp': 2, 'seccomp_filters': 1, 'no_new_privs': 1})

    def test_attest_records_the_kernel_dump_when_the_kernel_can_dump(self):
        attested = self._attest(True, sec.program_bytes())
        self.assertEqual(attested['dump'], sec.DUMP)
        self.assertTrue(attested['bytes_verified'])
        self.assertEqual(attested['loaded_sha256'], sec.rule()['filter_sha256'])
        self.assertEqual(attested['assurance'], sec.ASSURANCE_BYTES)
        with self.assertRaisesRegex(ValueError, 'differs from the pinned bytes'):
            self._attest(True, b'\x00' * 88)

    def test_attest_never_launders_a_missing_or_stacked_filter(self):
        import contextlib
        for state, reason in (({'seccomp': 0, 'seccomp_filters': 0, 'no_new_privs': 1},
                               'mode is not filter'),
                              ({'seccomp': 2, 'seccomp_filters': 2, 'no_new_privs': 1},
                               'stacked'),
                              ({'seccomp': 2, 'seccomp_filters': 1, 'no_new_privs': 0},
                               'no_new_privs')):
            with patch.object(sec, 'dump_capability', return_value=self._capability(False)), \
                    patch.object(sec, '_wait_filter_state', return_value=state), \
                    patch.object(sec, '_stopped', lambda pid: contextlib.nullcontext()), \
                    patch.object(sec, 'status', return_value=state), \
                    patch.object(sec, '_filter_bytes',
                                 side_effect=sec.DumpUnavailable(errno.EINVAL)):
                with self.assertRaisesRegex(ValueError, reason):
                    sec.attest(1234)

    def test_attest_rejects_a_refusal_it_did_not_measure(self):
        # The kernel refuses a task the probe measured as dumpable: contradiction.
        with self.assertRaisesRegex(ValueError, 'although the capability probe dumped'):
            self._attest(True, sec.DumpUnavailable(errno.EINVAL))
        # A different errno than the measured refusal is never the fallback.
        with self.assertRaisesRegex(ValueError, 'differs from the measured capability'):
            self._attest(False, sec.DumpUnavailable(errno.EACCES))

    def test_attest_waits_for_the_filter_instead_of_dumping_an_unfiltered_task(self):
        """The hosted failure in one test: the stop can precede seccomp_load.

        setpriv installs the filter only after option handling and privilege
        setup, so an immediate PTRACE_SEIZE/PTRACE_INTERRUPT stops an unfiltered
        task and GET_FILTER answers EINVAL. The state is waited for and measured
        first, so the unfiltered window is never attested.
        """
        import time
        pid = os.fork()
        if pid == 0:
            try:
                time.sleep(0.2)
                sec.install(sec.program_bytes())
                time.sleep(5)
            except BaseException:
                os._exit(70)
            os._exit(0)
        try:
            self.assertEqual(sec.status(pid)['seccomp'], 0)
            started = time.monotonic()
            state = sec._wait_filter_state(pid, timeout=10)
            waited = time.monotonic() - started
            self.assertEqual(state, {'seccomp': 2, 'seccomp_filters': 1, 'no_new_privs': 1})
            self.assertGreaterEqual(waited, 0.1)
        finally:
            try:
                os.kill(pid, 9)
            except ProcessLookupError:
                pass
            os.waitpid(pid, 0)

    def test_wait_filter_state_fails_closed_when_the_filter_never_appears(self):
        import time
        pid = os.fork()
        if pid == 0:
            try:
                time.sleep(5)
            finally:
                os._exit(0)
        try:
            with self.assertRaisesRegex(ValueError, 'never reached one filtered NNP state'):
                sec._wait_filter_state(pid, timeout=0.2)
        finally:
            try:
                os.kill(pid, 9)
            except ProcessLookupError:
                pass
            os.waitpid(pid, 0)

    def test_wait_filter_state_reports_a_tracee_that_exited(self):
        pid = os.fork()
        if pid == 0:
            os._exit(0)
        os.waitpid(pid, 0)
        with self.assertRaisesRegex(ValueError, 'exited before its seccomp filter appeared'):
            sec._wait_filter_state(pid, timeout=1)

    def test_immediate_stop_of_setpriv_is_not_a_filtered_state(self):
        """Real setpriv: the immediate stop lands before seccomp_load; waiting wins."""
        help_result = subprocess.run(['/usr/bin/setpriv', '--help'], capture_output=True, text=True)
        if '--seccomp-filter' not in help_result.stdout:
            self.skipTest('source host setpriv lacks --seccomp-filter; pinned VM chain remains mandatory')
        pin = Path(self.tmp.name) / 'setpriv-race.bpf'
        pin.write_bytes(sec.program_bytes())
        proc = subprocess.Popen(['/usr/bin/setpriv', '--seccomp-filter', str(pin),
                                 '--no-new-privs', '--', '/usr/bin/sleep', '5'])
        try:
            early = None
            with sec._stopped(proc.pid):
                early = sec.status(proc.pid)
            late = sec._wait_filter_state(proc.pid, timeout=10)
            self.assertEqual(late, {'seccomp': 2, 'seccomp_filters': 1, 'no_new_privs': 1})
            # Recorded, not asserted: the stop may or may not beat
            # setpriv's seccomp_load on a given machine (150/150 on the
            # recording host). Either way the waiting attestation sees the
            # filter; an unfiltered early stop is the hosted failure.
            self.assertIn(early['seccomp'], (0, 2))
            if early['seccomp'] == 0:
                self.assertEqual(early['seccomp_filters'], 0)
        finally:
            proc.kill()
            proc.wait()

    # --- verifier: both models and every substitution ------------------------

    def test_verify_accepts_the_kernel_dump_model(self):
        witness = seccomp_witness(available=True)
        row = self.row(available=True)
        absence = self.verify(row, witness)
        self.assertEqual(absence['matched'], 0)
        raw = [{'raw': 'type=AVC apparmor="DENIED" operation="open" profile="%s" pid=43 name="/etc/shadow"'
                        % self.PROFILE}]
        with self.assertRaisesRegex(ValueError, 'AppArmor record exists'):
            self.verify(row, witness, raw)

    def test_verify_accepts_the_measured_fallback_model(self):
        witness = seccomp_witness()
        row = self.row(available=False)
        self.assertEqual(self.verify(row, witness)['matched'], 0)

    def test_verify_rejects_an_attestation_mode_the_kernel_contradicts(self):
        # Fallback run: a row claiming the dumped bytes is rejected.
        witness = seccomp_witness()
        mutations = [
            (lambda r: r['seccomp'].update(loaded_sha256=self.PIN), 'fabricated loaded bytes'),
            (lambda r: r['seccomp'].update(bytes_verified=True), 'claims unreadable bytes'),
            (lambda r: r['seccomp'].update(dump=sec.DUMP), 'claims unreadable bytes'),
            (lambda r: r['seccomp'].update(assurance=sec.ASSURANCE_BYTES), 'claims unreadable bytes'),
            (lambda r: r['seccomp'].update(dump_cause=sec.CAUSE_REQUEST_ABSENT),
             'dump refusal differs from the measured capability'),
            (lambda r: r['seccomp'].update(dump_errno=errno.EACCES),
             'dump refusal differs from the measured capability'),
            (lambda r: r['seccomp'].update(capability_sha256='0' * 64),
             'another dump-capability measurement'),
            (lambda r: r['seccomp'].update(install_sha256='0' * 64),
             'install did not use the pinned bytes'),
            (lambda r: r['seccomp'].update(filter_sha256='0' * 64),
             'not about the pinned filter'),
            (lambda r: r['seccomp']['state_before_request'].update(seccomp=0),
             'pre-request filter state'),
            (lambda r: r['seccomp'].update(filters=2), 'filter count'),
            (lambda r: r['seccomp'].update(no_new_privs=0), 'filter count'),
            (lambda r: r['seccomp'].update(pid=99), 'substituted'),
            (lambda r: r['confined'].update(errno=errno.EACCES), 'seccomp denial missing'),
            (lambda r: r['confined'].update(step='none'), 'seccomp denial missing'),
            (lambda r: r.update(mechanism='apparmor'), 'substituted with an audit-attributed'),
            (lambda r: r['baseline'].update(errno=errno.EACCES), 'unconfined kernel baseline'),
            (lambda r: r['apparmor_control'].update(errno=errno.EACCES), 'AppArmor control refused'),
            (lambda r: r['apparmor_control']['seccomp_state'].update(seccomp=2), 'already filtered'),
            (lambda r: r['audit_absence'].update(matched=1), 'claims an AppArmor denial'),
        ]
        for mutate, reason in mutations:
            row = self.row(available=False)
            mutate(row)
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(ValueError, reason):
                    self.verify(row, witness)
        with self.assertRaisesRegex(ValueError, 'non-production CLI profile'):
            c.verify_seccomp_row('wpcaregrid-php-fpm-production', 'net:netlink-raw-create',
                                 self.row(), self.row()['spec'], plan(), [], witness)

    def test_verify_rejects_a_fallback_row_on_a_dumping_kernel(self):
        witness = seccomp_witness(available=True)
        row = self.row(available=True)
        row['seccomp'].update(dump=sec.DUMP_UNAVAILABLE, bytes_verified=False,
                              assurance=sec.ASSURANCE_BEHAVIOUR, loaded_sha256=None,
                              dump_errno=errno.EINVAL, dump_cause=sec.CAUSE_CHECKPOINT_RESTORE)
        with self.assertRaisesRegex(ValueError, 'substituted status for the kernel-dumped bytes'):
            self.verify(row, witness)

    def test_verify_rejects_capability_substitution(self):
        witness = seccomp_witness()          # EINVAL, config n (corroborated)
        unreadable = seccomp_witness(kernel_config={'value': None, 'path': None,
                                                    'key': 'CONFIG_CHECKPOINT_RESTORE'},
                                     cause=sec.CAUSE_REQUEST_ABSENT)
        cases = [
            (None, 'witness missing'),
            (dict(witness, binding=c.binding(plan()) | {'run_id': '9' * 64}), 'replay'),
            (dict(witness, instructions=10), 'digest mismatch'),
            (resealed(dict(witness, instructions=10)), 'instruction count changed'),
            (resealed(dict(witness, filter_sha256='0' * 64)), 'filter pin changed'),
            (resealed(dict(witness, kernel_release='')), 'lacks a kernel release'),
            (resealed(dict(witness, before_request={'seccomp': 2, 'seccomp_filters': 2,
                                                   'no_new_privs': 1})),
             'did not measure one NNP filter'),
            (resealed(dict(witness, available='no')), 'availability is not a measurement'),
            (resealed(dict(witness, errno=errno.EACCES)), 'refused errno differs from EINVAL'),
            (resealed(dict(witness, cause='assumed')), 'not a measured classification'),
            (resealed(dict(witness, loaded_sha256=sec.rule()['filter_sha256'])),
             'claims bytes it could not read'),
            (resealed(dict(witness, config_conflict='no')),
             'does not record the kernel-config conflict state'),
            # A config that says "n" must name the config cause; a config that says
            # "y" must be recorded as an explicit conflict; unreadable stays neutral.
            (resealed(dict(witness, cause=sec.CAUSE_REQUEST_ABSENT)),
             'names a config cause the config does not show'),
            (resealed(dict(unreadable, cause=sec.CAUSE_CHECKPOINT_RESTORE)),
             'cause differs from the unreadable config measurement'),
            (resealed(dict(witness, kernel_config={'value': 'y'},
                           cause=sec.CAUSE_REQUEST_ABSENT, config_conflict=False)),
             'hides an enabled config'),
            (resealed(dict(unreadable, config_conflict=True)),
             'cause differs from the unreadable config measurement'),
            (resealed(dict(witness, available=True, loaded_sha256=None, errno=None, cause=None,
                           config_conflict=False)), 'claims a dump without the pinned bytes'),
        ]
        for candidate, reason in cases:
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(ValueError, reason):
                    c.verify_seccomp_run_witness(candidate, plan())
        # A valid witness from another measurement cannot carry this row.
        other = seccomp_witness(kernel_config={'value': None, 'path': None,
                                               'key': 'CONFIG_CHECKPOINT_RESTORE'},
                                cause=sec.CAUSE_REQUEST_ABSENT)
        with self.assertRaisesRegex(ValueError, 'another dump-capability measurement'):
            self.verify(self.row(available=False), other)

    def test_producer_seal_roundtrips_through_the_verifier_for_both_models(self):
        """The producer's own seal is the only fixture; both shapes round-trip."""
        for available in (False, True):
            witness = seccomp_witness(available=available)
            with self.subTest(available=available):
                self.assertEqual(set(sec.capability_material(witness)),
                                 set(sec.CAPABILITY_FIELDS))
                self.assertEqual('loaded_sha256' in witness, available)
                verified = c.verify_seccomp_run_witness(witness, plan())
                self.assertIs(verified, witness)
                self.assertEqual(self.verify(self.row(available=available), witness)['matched'], 0)

    @unittest.skipUnless(os.geteuid() == 0 and os.uname().machine == 'x86_64',
                         'PTRACE_SECCOMP_GET_FILTER needs CAP_SYS_ADMIN on x86_64')
    def test_real_dump_capability_roundtrips_through_the_verifier(self):
        """A measured capability on this kernel, not a hand-built matching dict."""
        sec.reset_capability()
        measured = dict(sec.dump_capability(force=True), binding=c.binding(plan()))
        self.assertEqual(set(sec.capability_material(measured)), set(sec.CAPABILITY_FIELDS))
        self.assertEqual(set(measured), set(sec.CAPABILITY_FIELDS) |
                         {'capability_sha256', 'binding'} |
                         ({'loaded_sha256'} if measured['available'] else set()))
        self.assertIs(c.verify_seccomp_run_witness(measured, plan()), measured)

    def test_loaded_bytes_are_outside_the_digest_and_still_pinned(self):
        """The dumped hash is bound by the filter pin, not by the capability digest.

        This is the measured PR #500 defect in one test: the producer deliberately
        seals without `loaded_sha256`, so a verifier that includes it (the old
        dict-comprehension projection) recomputes a different digest.
        """
        witness = seccomp_witness(available=True)
        self.assertNotIn('loaded_sha256', sec.capability_material(witness))
        # The old projection over every key except the seal/binding, reproduced
        # exactly, must not equal the producer seal.
        old_projection = {k: v for k, v in witness.items()
                          if k not in {'capability_sha256', 'binding'}}
        self.assertNotEqual(witness['capability_sha256'], c.digest(old_projection))
        # Changing the dumped bytes without resealing leaves the digest valid but
        # is refused by the independent filter pin.
        for substituted in ('0' * 64, 'f' * 64):
            candidate = dict(witness, loaded_sha256=substituted)
            with self.subTest(substituted=substituted):
                with self.assertRaisesRegex(ValueError, 'claims a dump without the pinned bytes'):
                    c.verify_seccomp_run_witness(candidate, plan())

    def test_verifier_refuses_missing_or_extra_capability_fields(self):
        missing = dict(seccomp_witness())
        missing.pop('kernel_release')
        with self.assertRaisesRegex(ValueError, 'missing fields: kernel_release'):
            c.verify_seccomp_run_witness(missing, plan())
        extra = resealed(dict(seccomp_witness(), also_loaded_sha256='0' * 64))
        with self.assertRaisesRegex(ValueError, 'shape changed'):
            c.verify_seccomp_run_witness(extra, plan())
        fallback_with_loaded = resealed(dict(seccomp_witness(), loaded_sha256=None))
        with self.assertRaisesRegex(ValueError, 'shape changed'):
            c.verify_seccomp_run_witness(fallback_with_loaded, plan())

    def test_verifier_refuses_a_digest_over_the_wrong_projection(self):
        """A re-sealed candidate using the old (loaded-inclusive) recipe is refused."""
        witness = seccomp_witness(available=True)
        material = {k: v for k, v in witness.items()
                    if k not in {'capability_sha256', 'binding'}}
        wrong = dict(witness, capability_sha256=c.digest(material))
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            c.verify_seccomp_run_witness(wrong, plan())

    # --- ptrace dump mechanics ----------------------------------------------

    def test_applies_only_to_the_netlink_create_row(self):
        self.assertTrue(sec.applies({'action': 'create', 'expect': 'deny',
                                     'family': 'AF_NETLINK', 'type': 'SOCK_RAW'}))
        for spec in ({'action': 'bind', 'expect': 'deny', 'family': 'AF_NETLINK', 'type': 'SOCK_RAW'},
                     {'action': 'create', 'expect': 'allow', 'family': 'AF_NETLINK', 'type': 'SOCK_RAW'},
                     {'action': 'create', 'expect': 'deny', 'family': 'AF_INET', 'type': 'SOCK_STREAM'}):
            self.assertFalse(sec.applies(spec))

    def test_loaded_filter_dump_fails_closed_when_ptrace_is_refused(self):
        class Ptrace:
            restype = None
            argtypes = None

            @staticmethod
            def __call__(*args):
                return -1

        class Libc:
            ptrace = Ptrace()

        with patch.object(sec, '_libc', Libc()):
            with self.assertRaisesRegex(OSError, 'PTRACE_SEIZE refused'):
                sec.dump(1)

    def test_loaded_filter_dump_treats_ptrace_result_as_instruction_count(self):
        # PTRACE_SECCOMP_GET_FILTER returns a count of 8-byte instructions, not
        # a byte length. Returning 11 must copy 88 bytes (the pinned filter).
        pattern = 0x5A
        raw = ctypes.create_string_buffer(1 << 16)
        ctypes.memset(raw, pattern, len(raw))

        class Ptrace:
            restype = None
            argtypes = None
            calls = []

            def __call__(self, request, pid, addr, data, *rest):
                Ptrace.calls.append(request)
                if request == sec.PTRACE_SECCOMP_GET_FILTER:
                    return sec.rule()['filter_instructions']
                return 0

        class Libc:
            ptrace = Ptrace()

        with patch.object(sec, '_libc', Libc()), \
                patch.object(sec.os, 'waitpid', return_value=(1234, 0x7f)), \
                patch.object(sec.ctypes, 'create_string_buffer', lambda size: raw):
            loaded = sec.dump(1234)
        self.assertEqual(sec.rule()['filter_instructions'], 11)
        self.assertEqual(len(loaded), 11 * 8)
        self.assertEqual(loaded, bytes([pattern]) * 88)
        self.assertIn(sec.PTRACE_DETACH, Ptrace.calls)

    def test_loaded_filter_dump_refuses_a_count_that_overflows_the_buffer(self):
        class Ptrace:
            restype = None
            argtypes = None

            def __call__(self, request, pid, addr, data, *rest):
                if request == sec.PTRACE_SECCOMP_GET_FILTER:
                    return (1 << 16) // 8 + 1
                return 0

        class Libc:
            ptrace = Ptrace()

        with patch.object(sec, '_libc', Libc()), \
                patch.object(sec.os, 'waitpid', return_value=(1234, 0x7f)):
            with self.assertRaisesRegex(ValueError, 'seccomp filter exceeds dump buffer'):
                sec.dump(1234)

    def test_dump_raises_the_classified_refusal_on_einval(self):
        class Ptrace:
            restype = None
            argtypes = None

            def __call__(self, request, pid, addr, data, *rest):
                if request == sec.PTRACE_SECCOMP_GET_FILTER:
                    ctypes.set_errno(errno.EINVAL)
                    return -1
                return 0

        class Libc:
            ptrace = Ptrace()

        with patch.object(sec, '_libc', Libc()), \
                patch.object(sec.os, 'waitpid', return_value=(1234, 0x7f)):
            with self.assertRaises(sec.DumpUnavailable) as caught:
                sec.dump(1234)
        self.assertEqual(caught.exception.errno, errno.EINVAL)

    @unittest.skipUnless(os.geteuid() == 0 and os.uname().machine == 'x86_64',
                         'PTRACE_SECCOMP_GET_FILTER needs CAP_SYS_ADMIN on x86_64')
    def test_real_dump_and_capability_probe_agree_on_this_kernel(self):
        import signal
        sec.reset_capability()
        capability = sec.dump_capability()
        self.assertIsInstance(capability['available'], bool)
        self.assertEqual(capability['before_request'],
                         {'seccomp': 2, 'seccomp_filters': 1, 'no_new_privs': 1})
        read_fd, write_fd = os.pipe()
        pid = os.fork()
        if pid == 0:
            try:
                os.close(read_fd)
                sec.install(sec.program_bytes())
                os.write(write_fd, b'1')
                os.close(write_fd)
                signal.pause()
            except BaseException:
                os._exit(45)
        os.close(write_fd)
        try:
            self.assertEqual(os.read(read_fd, 1), b'1')
            os.close(read_fd)
            attested = sec.attest(pid)
            self.assertEqual(attested['bytes_verified'], capability['available'])
            if capability['available']:
                self.assertEqual(attested['loaded_sha256'], sec.rule()['filter_sha256'])
            else:
                self.assertIsNone(attested['loaded_sha256'])
                self.assertEqual(attested['dump_cause'], capability['cause'])
        finally:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.waitpid(pid, 0)

    def test_filter_source_has_the_arch_and_x32_guards(self):
        source = (PKG / sec.rule()['filter_source']).read_text()
        self.assertIn('AUDIT_ARCH_X86_64', source)
        self.assertIn('X32_SYSCALL_BIT', source)
        self.assertIn('SECCOMP_RET_KILL_PROCESS', source)
        self.assertIn('SECCOMP_RET_ERRNO | EPERM', source)
        self.assertIn('AF_NETLINK', source)
        self.assertIn('_Static_assert(sizeof(struct sock_filter) == 8', source)

    def test_vm_chain_argv_is_the_production_chain_without_pam(self):
        spec = importlib.util.spec_from_file_location('seccomp_chain_vm_argv',
                                                      PKG / 'vm/seccomp-chain.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        filtered = module.chain('wpcaregrid-php-cli-production-deploy', True, 'netlink')
        self.assertEqual(filtered[:13], [
            '/usr/bin/setpriv', '--seccomp-filter', sec.rule()['install_path'],
            '--no-new-privs', '--bounding-set=-all', '--inh-caps=-all',
            '--ambient-caps=-all', '--reuid', 'www-data', '--regid', 'www-data',
            '--init-groups', '--'])
        self.assertEqual(filtered[13:17], [
            '/usr/bin/aa-exec', '-p', 'wpcaregrid-php-cli-production-deploy', '--'])
        # The reviewed executable path stays literal; its bytes are the witness
        # only inside the chain child's private mount namespace.
        self.assertEqual(filtered[17:], ['/usr/bin/php8.5', '/0', 'net:16:3:0'])
        self.assertNotIn('/usr/sbin/runuser', filtered)
        unfiltered = module.chain('wpcaregrid-php-cli-production-deploy', False, 'netlink')
        self.assertEqual(unfiltered[0], '/usr/bin/setpriv')
        self.assertNotIn('--seccomp-filter', unfiltered)
        self.assertNotIn('--no-new-privs', unfiltered)
        self.assertNotIn('/usr/sbin/runuser', unfiltered)
        for flag in ('--bounding-set=-all', '--inh-caps=-all', '--ambient-caps=-all'):
            self.assertIn(flag, unfiltered)

    def test_vm_credential_measurement_rejects_nonzero_caps_and_wrong_identity(self):
        spec = importlib.util.spec_from_file_location('seccomp_chain_vm_credentials',
                                                      PKG / 'vm/seccomp-chain.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sets = ('CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb')
        expected = {'uid': 33, 'gid': 33, 'supplementary_groups': [33],
                    'capability_sets': list(sets)}
        good = {'uids': [33] * 4, 'gids': [33] * 4, 'groups': [33],
                'caps': {key: '0000000000000000' for key in sets}, 'no_new_privs': 1}
        self.assertEqual(module.check_credentials(good, expected, 'good', no_new_privs=1),
                         good)
        for field, value in (('uids', [33, 33, 33, 0]), ('gids', [33, 33, 0, 33]),
                             ('groups', [33, 34]), ('groups', []),
                             ('no_new_privs', 0)):
            forged = copy.deepcopy(good)
            forged[field] = value
            with self.subTest(field=field, value=value), \
                    self.assertRaises(ValueError):
                module.check_credentials(forged, expected, 'forged', no_new_privs=1)
        for key in sets:
            forged = copy.deepcopy(good)
            forged['caps'][key] = '0000000000000001'
            with self.subTest(cap=key), \
                    self.assertRaisesRegex(ValueError, 'retains capabilities'):
                module.check_credentials(forged, expected, 'forged', no_new_privs=1)
        with patch.object(module.pwd, 'getpwnam',
                          return_value=SimpleNamespace(pw_uid=33, pw_gid=33)), \
                patch.object(module.os, 'getgrouplist', return_value=[33, 34]):
            with self.assertRaisesRegex(ValueError, 'account groups'):
                module.reviewed_identity()

    def test_vm_captured_child_retains_the_real_pid(self):
        spec = importlib.util.spec_from_file_location('seccomp_chain_vm_pid',
                                                      PKG / 'vm/seccomp-chain.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        pid, rc, out, err = module.run_captured(
            ['/bin/sh', '-c', 'printf "%s" "$$"; exit 7'], timeout=10)
        self.assertGreater(pid, 1)
        self.assertEqual(rc, 7)
        self.assertEqual(out, str(pid))
        self.assertEqual(err, '')

    def test_vm_chain_is_the_literal_production_argv_and_fails_closed(self):
        text = (PKG / 'vm/seccomp-chain.py').read_text()
        for token in ("'--seccomp-filter'", "'--no-new-privs'", "'--reuid', 'www-data'",
                      "'--regid', 'www-data'", "'--init-groups'", "AA_EXEC, '-p'",
                      "'/usr/bin/php8.5'", "'--bounding-set=-all'", "'--inh-caps=-all'",
                      "'--ambient-caps=-all'"):
            self.assertIn(token, text)
        for guard in ("require(profile_chain['result']['errno'] == errno.EPERM",
                      "require(unfiltered['result']['errno'] == 0",
                      "require(unconfined['result']['errno'] == errno.EPERM and",
                      "require(shadow,", "require(not netlink,",
                      "require(profile_chain['status']['seccomp'] == 2"):
            self.assertIn(guard, text)
        # The credential evidence is measured, never asserted from the argv.
        for token in ("def credentials(pid)", "def reviewed_identity()",
                      "def check_credentials(observed, expected, where",
                      "live_credentials = check_credentials(",
                      "stopped_credentials = check_credentials(",
                      "require(stopped_credentials == live_credentials",
                      "setpriv_credential_drop_reaches_the_exact_uid_gid_groups",
                      "setpriv_credential_drop_zeroes_every_capability_set",
                      "def run_captured(argv, timeout=30)",
                      "pid, rc, _, stderr = run_captured(argv)"):
            self.assertIn(token, text)
        # The executable binding is measured, not assumed: the literal path must
        # resolve to the witness bytes in a private mount namespace.
        for token in ("def enter_witness_namespace(witness)",
                      "mount(witness['binary'], PHP, None, MS_BIND)",
                      "def check_executable_binding(result, witness)",
                      "require(result['exe'] == PHP",
                      "require(result['exe_sha256'] == witness['binary_sha256']",
                      "require(result['mount_namespace'] != result['host_mount_namespace']",
                      "after_php == host_php"):
            self.assertIn(token, text)
        self.assertNotIn('continue-on-error', text)
        self.assertNotIn('shell=True', text)
        # Credential drop belongs to setpriv, not PAM; the historical PAM chain is
        # kept only as the measured negative that explains why.
        self.assertIn("require(RUNUSER not in literal", text)
        self.assertIn("points['pam_runuser_blocker'] = pam_runuser_regression()", text)
        self.assertIn("'PAM audit_open() failed: Operation not permitted'", text)
        # The unfiltered control is never dumped (a no-filter task answers ENOENT).
        self.assertIn("if not filtered:", text)
        self.assertIn("require(state['seccomp'] == 0 and state['seccomp_filters'] == 0", text)
        # The measured capability, both installer paths and the guard witness are
        # hard requirements, and the evidence states which model it used.
        for token in ("capability = seccomp.dump_capability()",
                      "points['dump_capability'] = capability",
                      "owned_install_attest(capability)",
                      "setpriv_attest(capability)",
                      "guard_witness(guard_dir)",
                      "== signal.SIGSYS",
                      "points['evidence_model']",
                      "os.dup2(null, 1)"):
            self.assertIn(token, text)
        guard_source = (PKG / 'vm/seccomp-guard-probe.c').read_text()
        for token in ('int $0x80', 'X32_SYSCALL_BIT', 'I386_NR_socket', 'SIGSYS'):
            self.assertIn(token, guard_source)
        provision = (ACCEPT / 'vm-provision.py').read_text()
        self.assertIn('install_seccomp()', provision)
        self.assertIn("require(sha(target) == rule['filter_sha256']", provision)
        self.assertIn("place(target, data, mode=0o644)", provision)
        self.assertIn("witness_probe_preflight(rule)", provision)
        self.assertIn("module.prepare_witness(workdir)", provision)
        self.assertIn("module.direct_witness(built['binary'], prefix, mode)", provision)
        self.assertNotIn('php_probe_preflight', provision)
        guest = (PKG / 'vm/guest-run.sh').read_text()
        self.assertIn('seccomp-chain.py', guest)

    def test_vm_witness_is_the_pinned_static_probe_not_php(self):
        """Measured artifacts 8f5b467c/2861bda8: PHP validates the domain in userspace."""
        spec = importlib.util.spec_from_file_location('seccomp_chain_vm_witness',
                                                      PKG / 'vm/seccomp-chain.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        witness = sec.rule()['witness']
        self.assertEqual(witness['source'], 'acceptance/probe.c')
        self.assertEqual(witness['source_sha256'],
                         hashlib.sha256((ACCEPT / 'probe.c').read_bytes()).hexdigest())
        self.assertEqual(witness['mount_path'], '/usr/bin/php8.5')
        self.assertEqual(witness['netlink_domain'], 16)
        self.assertIs(witness['private_mount_namespace'], True)
        self.assertEqual(module.witness_args('netlink'), ('/0', 'net:16:3:0'))
        self.assertEqual(module.witness_args('unix'), ('/0', 'net:1:1:0'))
        self.assertEqual(module.witness_args('shadow'),
                         (module.AUDIT_FIXTURE, 'r'))
        text = (PKG / 'vm/seccomp-chain.py').read_text()
        # No PHP socket probe can remain: there is no numeric value PHP accepts.
        for gone in ('socket_create(16', "'socket_create(%d", 'PROFILE_CODE', 'UNCONFINED_CODE',
                     'PLAIN_CODE', 'display_errors', 'PHP_ERRORS', 'AF_NETLINK_DOMAIN',
                     "'-r',"):
            self.assertNotIn(gone, text)
        for token in ("def prepare_witness(workdir)",
                      "def static_elf(path)",
                      "require(sha(source) == spec['source_sha256']",
                      "require(struct.unpack_from('<I', data, at)[0] != 3",
                      "def direct_witness(binary, prefix, mode, timeout=30.0)"):
            self.assertIn(token, text)
        # Real local kernel proof with the same compiled witness and filter: the
        # pinned filter refuses AF_NETLINK and still allows AF_UNIX; without the
        # filter AF_NETLINK succeeds. This is the executable that the VM chain
        # binds over /usr/bin/php8.5.
        with tempfile.TemporaryDirectory() as td:
            os.chmod(td, 0o755)
            work = Path(td) / 'witness'
            work.mkdir(mode=0o755)
            built = module.prepare_witness(work)
            self.assertEqual(built['source_sha256'], witness['source_sha256'])
            self.assertTrue(built['static'])

            def observe(mode, filtered):
                prefix = ['/usr/bin/setpriv', '--inh-caps=-all', '--ambient-caps=-all', '--']
                out_r, out_w = os.pipe()
                err_r, err_w = os.pipe()
                go_r, go_w = os.pipe()
                pid = os.fork()
                if pid == 0:  # pragma: no cover - child path, verdict is the parent's
                    try:
                        os.close(out_r)
                        os.close(err_r)
                        os.close(go_w)
                        os.dup2(go_r, 0)
                        os.dup2(out_w, 1)
                        os.dup2(err_w, 2)
                        if filtered:
                            sec.install(sec.program_bytes())
                        os.execv(prefix[0], [*prefix, built['binary'],
                                             *module.witness_args(mode)])
                    finally:
                        os._exit(70)
                os.close(out_w)
                os.close(err_w)
                os.close(go_r)
                out = os.fdopen(out_r, 'rb')
                err = os.fdopen(err_r, 'rb')
                ready = json.loads(out.readline())
                self.assertTrue(ready['ready'])
                self.assertEqual(ready['pid'], pid)
                os.write(go_w, b'G')
                os.close(go_w)
                result = json.loads(out.readline())
                _, status = os.waitpid(pid, 0)
                self.assertEqual(os.waitstatus_to_exitcode(status), 0)
                self.assertEqual(result['step'], 'socket')
                self.assertEqual(err.read(), b'')
                return result['errno']

            try:
                self.assertEqual(observe('netlink', False), 0)
                self.assertEqual(observe('netlink', True), errno.EPERM)
                self.assertEqual(observe('unix', True), 0)
            finally:
                pass

    def test_vm_shadow_control_uses_the_dac_readable_fixture(self):
        """The live /etc/shadow is DAC-masked for www-data; the fixture is not."""
        spec = importlib.util.spec_from_file_location('seccomp_chain_vm_fixture',
                                                      PKG / 'vm/seccomp-chain.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.AUDIT_FIXTURE, '/etc/shadow-wpcg-fixture')
        self.assertEqual(module.witness_args('shadow'), (module.AUDIT_FIXTURE, 'r'))
        self.assertNotIn('"/etc/shadow"', module.witness_args('shadow'))
        text = (PKG / 'vm/seccomp-chain.py').read_text()
        self.assertIn("wait_audit(shadow_before, shadow_chain['pid'],", text)
        self.assertIn("require(shadow_chain['result']['errno'] == errno.EACCES", text)
        self.assertIn("require(AUDIT_FIXTURE.startswith('/etc/shadow')", text)
        matrix = json.loads((ACCEPT / 'legacy-matrix.json').read_text())
        fixtures = {entry['path']: entry for entry in matrix['fixtures']['files']}
        self.assertIn(module.AUDIT_FIXTURE, fixtures)
        self.assertEqual(fixtures[module.AUDIT_FIXTURE]['uid'], 0)
        self.assertEqual(fixtures[module.AUDIT_FIXTURE]['mode'], '0644')

    def test_vm_failures_retain_stage_stdout_and_stderr(self):
        spec = importlib.util.spec_from_file_location('seccomp_chain_vm_diag',
                                                      PKG / 'vm/seccomp-chain.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        failure = module.ChainFailure('filtered_profile_chain', 'chain exited 255',
                                      stdout='PID=1\\n', stderr='PHP Fatal error',
                                      pid=1, rc=255, argv=['/usr/bin/setpriv'])
        self.assertEqual(failure.stage, 'filtered_profile_chain')
        self.assertEqual(failure.reason, 'chain exited 255')
        self.assertEqual(failure.diagnostic['stdout'], 'PID=1\\n')
        self.assertEqual(failure.diagnostic['stderr'], 'PHP Fatal error')
        self.assertEqual(failure.diagnostic['stage'], 'filtered_profile_chain')
        read_fd, write_fd = os.pipe()
        try:
            os.write(write_fd, b'PID=42\n')
            os.close(write_fd)
            stream = module.BoundedStream(read_fd)
            self.assertEqual(stream.read_line(5.0), 'PID=42')
            self.assertEqual(stream.drain(5.0), 'PID=42\n')
        finally:
            os.close(read_fd)
        read_fd, write_fd = os.pipe()
        try:
            stream = module.BoundedStream(read_fd)
            with self.assertRaises(TimeoutError):
                stream.read_line(0.1)
        finally:
            os.close(write_fd)
            os.close(read_fd)
        text = (PKG / 'vm/seccomp-chain.py').read_text()
        for token in ('class ChainFailure(ValueError)', 'class BoundedStream',
                      "fields = {'error': type(exc).__name__, 'reason': str(exc), 'stage': STAGE['name']}",
                      "log('seccomp_chain_stage', stage=stage_name, status='handshake'",
                      "raise ChainFailure(stage_name, 'chain exited %s' % rc"):
            self.assertIn(token, text)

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
        self.assertIn('vm/seccomp-chain.py',guest)
        self.assertIn('seccomp-chain 300',guest)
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
        for required in ("grep -qx 'guest.done=1'","grep -qx 'provision.rc=0'",
                         "grep -qx 'seccomp-chain.rc=0'","grep -qx 'integration.rc=0'",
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


class OriginalPhpDatabaseWitness(unittest.TestCase):
    """Measured artifact /tmp/wpcg-full-ae: the DB stage read a blank stdout line.

    ``php8.5 -n -d extension=pdo -d extension=pdo_mysql`` refuses the MySQL driver
    because ``pdo_mysql`` resolves ``mysqlnd_*`` from a shared ``mysqlnd`` module that
    ``-n`` no longer loads. PHP CLI writes that startup warning to *stdout* as a
    leading blank line plus ``Warning: PHP Startup: ... in Unknown on line 0``, so
    the ready frame read ``"\\n"`` and JSON failed at "line 2 column 1".
    """
    WARNING = (b"\nWarning: PHP Startup: Unable to load dynamic library 'pdo_mysql' "
               b"(tried: /usr/lib/php/20250925/pdo_mysql.so (/usr/lib/php/20250925/"
               b"pdo_mysql.so: undefined symbol: mysqlnd_get_client_info)) in Unknown "
               b"on line 0\n")

    @staticmethod
    def runtime():
        spec = importlib.util.spec_from_file_location('composite_witness_runtime',
                                                      ACCEPT / 'live-runtime.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    @staticmethod
    def producer():
        spec = importlib.util.spec_from_file_location('composite_witness_producer',
                                                      ACCEPT / 'namespace-producer.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    @staticmethod
    def descriptors():
        return [
            {'fd': 0, 'kind': 'fifo', 'access': 'read', 'mode': '0600',
             'dev': 16, 'ino': 101, 'cloexec': False, 'target': 'pipe:[101]'},
            {'fd': 1, 'kind': 'fifo', 'access': 'write', 'mode': '0600',
             'dev': 16, 'ino': 102, 'cloexec': False, 'target': 'pipe:[102]'},
            {'fd': 2, 'kind': 'fifo', 'access': 'write', 'mode': '0600',
             'dev': 16, 'ino': 103, 'cloexec': False, 'target': 'pipe:[103]'},
        ]

    class Silent:
        """A never-readable stand-in for supervisor.Audit (no rows in these tests)."""
        def __init__(self):
            import socket
            self._pair = socket.socketpair()
            self.sock = self._pair[0]

        def drain(self):
            return None

    def test_argv_loads_the_shared_mysql_modules_in_dependency_order(self):
        module = self.runtime()
        argv = module.php_argv('CODE')
        self.assertEqual(argv[:2], ['/usr/bin/php8.5', '-n'])
        self.assertIn('display_errors=stderr', argv)
        self.assertEqual(argv[-2:], ['-r', 'CODE'])
        self.assertEqual(module.PHP_MODULES, ('pdo', 'mysqlnd', 'pdo_mysql'))
        defines = [argv[i + 1] for i, value in enumerate(argv) if value == '-d']
        self.assertEqual(defines, ['display_errors=stderr', 'extension=pdo',
                                   'extension=mysqlnd', 'extension=pdo_mysql'])
        self.assertLess(argv.index('extension=pdo'), argv.index('extension=mysqlnd'))
        self.assertLess(argv.index('extension=mysqlnd'), argv.index('extension=pdo_mysql'))
        # The measured failing argv must not come back.
        source = (ACCEPT / 'live-runtime.py').read_text()
        self.assertNotIn("'-d','extension=pdo','-d','extension=pdo_mysql'", source)
        self.assertIn("PHP_MODULES = ('pdo', 'mysqlnd', 'pdo_mysql')", source)
        self.assertIn('"drivers"=>PDO::getAvailableDrivers()', source)

    def test_witness_uses_cli_stdin_without_duplicating_fd0(self):
        # Measured on php8.5-cli 8.5.4: `fopen("php://stdin","r")` opens fd 3 as a
        # read-only duplicate of the fd 0 pipe. The CLI `STDIN` resource reads fd 0
        # directly, so the strict [0,1,2] attestation remains true.
        source = (ACCEPT / 'live-runtime.py').read_text()
        self.assertNotIn('$in = fopen', source)
        self.assertIn('fgetc(STDIN)', source)
        self.assertIn('fgets(STDIN)', source)
        self.assertIn('"stdin"=>is_resource(STDIN)', source)
        witness = self.runtime().PHP_WITNESS
        self.assertNotIn('php://stdin', witness)
        self.assertIn('fgetc(STDIN)', witness)
        self.assertIn('is_resource(STDIN)', witness)

    def test_descriptor_verifier_accepts_only_the_three_protocol_pipes(self):
        producer = self.producer()
        self.assertIsNone(producer.verify_descriptors(self.descriptors(), [0, 1, 2], True))

    def test_descriptor_failures_name_the_measured_php_duplicate_and_other_types(self):
        producer = self.producer()
        # The exact measured pre-fix shape: fd 3 is the same FIFO inode as fd 0,
        # read-only. It must be rejected, and the diagnostic must name all of it.
        duplicate = self.descriptors() + [
            {'fd': 3, 'kind': 'fifo', 'access': 'read', 'mode': '0600', 'dev': 16,
             'ino': 101, 'cloexec': False, 'target': 'pipe:[101]'}]
        with self.assertRaisesRegex(ValueError, r'descriptor set mismatch.*3:fifo:read.*pipe:\[101\]'):
            producer.verify_descriptors(duplicate, [0, 1, 2], True)
        for replacement, message in (
                ({'kind': 'socket', 'target': 'socket:[9]'}, r'1:socket:write'),
                ({'kind': 'file', 'target': '/tmp/leak'}, r'1:file:write'),
                ({'kind': 'char', 'target': '/dev/null'}, r'1:char:write'),
                ({'kind': 'fifo', 'target': 'pipe:[999]', 'access': 'read'}, r'1:fifo:read'),
                ({'kind': 'fifo', 'target': 'pipe:[999]', 'cloexec': True}, r'1:fifo:write')):
            broken = self.descriptors()
            broken[1].update(replacement)
            with self.assertRaisesRegex(ValueError, message):
                producer.verify_descriptors(broken, [0, 1, 2], True)
        with self.assertRaisesRegex(ValueError, r'expected=\[0, 1, 2\].*actual=\[0, 1\]'):
            producer.verify_descriptors(self.descriptors()[:2], [0, 1, 2], True)

    def test_preflight_checks_the_same_descriptor_invariant(self):
        source = (ACCEPT / 'vm-provision.py').read_text()
        self.assertIn('module.witness_descriptors(process.pid)', source)

    def test_the_measured_blank_startup_line_is_exactly_the_old_failure(self):
        # The artifact's JSONDecodeError, reproduced from the measured bytes.
        with self.assertRaises(json.JSONDecodeError) as caught:
            json.loads(b"\n".decode('ascii'))
        self.assertIn('line 2 column 1 (char 1)', str(caught.exception))
        # The reviewed reader names the cause instead of leaking a decoder traceback.
        module = self.runtime()
        out_r, out_w = os.pipe()
        err_r, err_w = os.pipe()
        self.addCleanup(os.close, out_w)
        self.addCleanup(os.close, err_r)
        os.write(out_w, self.WARNING)
        process = SimpleNamespace(stdout=SimpleNamespace(fileno=lambda: out_r))
        capture = module.WitnessStderr(err_r, {'socket': '/s', 'user': 'wpcg_composite_vm',
                                               'password': 'wpcg-composite-vm-disposable-test-only'})
        audit = self.Silent()
        self.addCleanup(audit._pair[0].close)
        self.addCleanup(audit._pair[1].close)
        with self.assertRaisesRegex(ValueError, 'ready frame is not one ASCII JSON line'):
            module.witness_frame(process, capture, audit, 'ready')
        os.close(out_r)

    def test_witness_stderr_is_bounded_hashed_and_credential_free(self):
        module = self.runtime()
        user, password = 'wpcg_composite_vm', 'wpcg-composite-vm-disposable-test-only'
        err_r, err_w = os.pipe()
        self.addCleanup(os.close, err_r)
        self.addCleanup(os.close, err_w)
        head = b'padding ' * 480  # 3840 bytes, inside the kept bound
        tail = (b"\nFatal error: PDO->__construct('/run/mysqld/x.sock', "
                b"'wpcg_composite_'..., Object(SensitiveParameterValue)) password=" +
                password.encode() + b"\n")
        payload = head + tail + b'beyond-the-bound ' * 20
        self.assertGreater(len(payload), module.WITNESS_STDERR_KEEP)
        self.assertLess(len(payload), 65536)
        os.write(err_w, payload)
        capture = module.WitnessStderr(err_r, {'socket': '/s', 'user': user, 'password': password})
        for _ in range(1000):
            capture.drain()
            if capture.bytes >= len(payload):
                break
        self.assertEqual(capture.bytes, len(payload))
        self.assertEqual(len(capture.kept), module.WITNESS_STDERR_KEEP)
        report = capture.report()
        # A configured credential must never expose a digest of raw stderr: the
        # advertised digest is over the redacted retained excerpt instead.
        self.assertNotIn('stderr_sha256=', report)
        redacted_text = module.redacted(bytes(capture.kept), [user, password])
        self.assertIn('stderr_redacted_excerpt_sha256='
                      + hashlib.sha256(redacted_text.encode('ascii')).hexdigest(), report)
        self.assertIn('stderr_bytes=%d' % len(payload), report)
        self.assertIn('<redacted>', report)
        for secret in (user, password):
            self.assertNotIn(secret, report)
            for length in range(len(secret), 7, -1):
                self.assertNotIn(secret[:length], report)
        self.assertLess(len(report), 4096)

    def test_witness_stderr_hash_is_the_raw_digest_only_without_credentials(self):
        module = self.runtime()
        err_r, err_w = os.pipe()
        self.addCleanup(os.close, err_r)
        self.addCleanup(os.close, err_w)
        payload = b'ordinary PHP diagnostic without credentials\n'
        os.write(err_w, payload)
        capture = module.WitnessStderr(err_r, {'socket': '/s', 'user': None,
                                               'password': None})
        for _ in range(1000):
            capture.drain()
            if capture.bytes >= len(payload):
                break
        report = capture.report()
        self.assertIn('stderr_sha256=' + hashlib.sha256(payload).hexdigest(), report)
        self.assertNotIn('stderr_redacted_excerpt_sha256=', report)

    @classmethod
    def database_live(cls):
        p = plan()
        p['database'] = {
            name: db_identity(name, '11111111-2222-3333-4444-55555555555%d' % index,
                              executable='b' * 64)
            for index, name in enumerate(('production', 'restore'))}
        p['plan_sha256'] = c.digest({k: v for k, v in p.items() if k != 'plan_sha256'})

        def ident(pid, label, cgroup='0::/x\n'):
            return {'pid': pid, 'start_ticks': 1, 'uids': [33] * 4, 'gids': [33] * 4,
                    'groups': [33],
                    'caps': {k: '0000000000000000' for k in
                             ('CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb')},
                    'label': label, 'mnt_ns': 'mnt:[2]', 'cgroup': cgroup,
                    'no_new_privs': 1, 'exe': '/usr/bin/php8.5'}

        def call(pid, label, uuid):
            return {'identity': ident(pid, label), 'executable_sha256': 'a' * 64,
                    'argv_sha256': 'c' * 64, 'modules': ['pdo', 'mysqlnd', 'pdo_mysql'],
                    't0': p['start_ns'] + 1, 't1': p['start_ns'] + 2, 'synthetic': False,
                    'descriptors': cls.descriptors(),
                    'result': {'pid': pid, 'uuid': uuid, 'php': '8.5.4',
                               'drivers': ['mysql'], 'stdin': True}}

        dbs = {}
        for index, name in enumerate(('production', 'restore')):
            profile = ('wpcaregrid-php-cli-production-deploy' if name == 'production'
                       else 'wpcaregrid-php-cli-production-phase2b')
            uuid = p['database'][name]['uuid']
            dbs[name] = {'socket': {'path': '/' + name, 'dev': 1, 'ino': 2, 'ctime_ns': 3,
                                    'uid': 999, 'gid': 999, 'mode': 0o140777},
                         'server': ident(999, 'wpcaregrid-mysql-' + name + ' (enforce)',
                                         p['database'][name]['cgroup'] + '\n'),
                         'server_sha256': 'b' * 64,
                         'baseline': call(100 + index, 'unconfined', uuid),
                         'confined': call(200 + index, profile + ' (enforce)', uuid)}
        dbs['build_exec'] = call(300, 'wpcaregrid-php-cli-production-build (enforce)', None)
        live = {'database': {'binding': c.binding(p), 'synthetic': False, 'databases': dbs}}
        return p, live

    def test_verifier_accepts_the_measured_db_shape(self):
        p, live = self.database_live()
        self.assertIsNone(c.verify_database(p, live))

    def test_verifier_rejects_every_database_substitution(self):
        def db(live, name):
            return live['database']['databases'][name]

        cases = {
            'synthetic': lambda live: live['database'].update(synthetic=True),
            'binding': lambda live: live['database'].update(binding='0' * 64),
            'omission': lambda live: live['database']['databases'].pop('build_exec'),
            'label': lambda live: db(live, 'restore')['confined']['identity']
                                  .update(label='unconfined (enforce)'),
            'credentials': lambda live: db(live, 'production')['baseline']['identity']
                                        .update(uids=[0, 33, 33, 33]),
            'capability': lambda live: db(live, 'production')['confined']['identity']['caps']
                                       .update(CapEff='0000000000000001'),
            'pid': lambda live: db(live, 'production')['baseline']['result'].update(pid=999),
            'stale': lambda live: db(live, 'production')['confined'].update(t0=0, t1=0),
            'driver': lambda live: db(live, 'restore')['confined']['result'].update(drivers=[]),
            'version': lambda live: db(live, 'restore')['confined']['result'].update(php='8.4.0'),
            'executable': lambda live: db(live, 'production')['confined']
                                       .update(executable_sha256='d' * 64),
            'uuid': lambda live: db(live, 'production')['confined']['result']
                                 .update(uuid='11111111-2222-3333-4444-555555555552'),
            'server': lambda live: db(live, 'restore').update(server_sha256='d' * 64),
            'cgroup': lambda live: db(live, 'production')['server'].update(
                cgroup='0::/system.slice/mysql@wpcaregrid-production.service\n'),
            'cgroup-suffix': lambda live: db(live, 'restore')['server'].update(
                cgroup=p['database']['restore']['cgroup'] + '/extra\n'),
            'cgroup-newline': lambda live: db(live, 'production')['server'].update(
                cgroup=p['database']['production']['cgroup']),
            'unit-tail': lambda live: p['database']['production'].update(
                unit='mysql@wpcaregrid-production-restore.service'),
            'build-uuid': lambda live: db(live, 'build_exec')['result']
                                       .update(uuid='11111111-2222-3333-4444-555555555551'),
            'build-label': lambda live: db(live, 'build_exec')['identity'].update(label='unconfined'),
            'descriptor-extra': lambda live: db(live, 'production')['baseline']['descriptors'].append(
                {'fd': 3, 'kind': 'fifo', 'access': 'read', 'mode': '0600', 'dev': 16,
                 'ino': 101, 'cloexec': False, 'target': 'pipe:[101]'}),
            'descriptor-socket': lambda live: db(live, 'restore')['confined']['descriptors'][2].update(
                kind='socket', target='socket:[9]'),
            'descriptor-file': lambda live: db(live, 'production')['confined']['descriptors'][1].update(
                kind='file', target='/tmp/leak'),
            'descriptor-access': lambda live: db(live, 'production')['baseline']['descriptors'][1].update(
                access='read'),
            'descriptor-cloexec': lambda live: db(live, 'production')['baseline']['descriptors'][0].update(
                cloexec=True),
            'descriptor-omission': lambda live: db(live, 'restore')['baseline']['descriptors'].pop(),
            'stdin': lambda live: db(live, 'production')['baseline']['result'].update(stdin=False),
            'build-descriptor': lambda live: db(live, 'build_exec').pop('descriptors'),
        }
        for label, mutate in cases.items():
            p, live = self.database_live()
            mutate(live)
            with self.assertRaises(ValueError, msg=label):
                c.verify_database(p, live)

    def test_provisioner_preflights_the_same_argv_before_the_integration(self):
        source = (ACCEPT / 'vm-provision.py').read_text()
        self.assertIn('    services(matrix)\n    database_preflight(spec)\n', source)
        self.assertIn('module.php_argv(module.PHP_WITNESS)', source)
        self.assertIn('module.WitnessStderr(process.stderr.fileno(), config)', source)
        self.assertIn("'SQLSTATE[HY000] [2002]'", source)
        self.assertIn("'SQLSTATE[HY000] [2003]'", source)
        self.assertIn("require(result.get('uuid') == spec['database'][name]['uuid']", source)
        self.assertIn("'mysql' in (result.get('drivers') or [])", source)
        self.assertIn("log('database_preflight', instance=name, uuid=result['uuid'], "
                      "php=result.get('php'),", source)
        # The preflight may never pass the fixture credential to argv or to the logger.
        self.assertNotIn('database_preflight', ''.join(
            line for line in source.splitlines() if 'password' in line))


class ProductionFixtures(unittest.TestCase):
    """The inert production-acceptance fixture inventory is explicit and reversible."""

    @staticmethod
    def module():
        spec = importlib.util.spec_from_file_location(
            'composite_production_fixtures', ACCEPT / 'production-fixtures.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    @staticmethod
    def sandbox(td):
        root = Path(td)
        for relative in ('etc/letsencrypt/archive', 'etc/wpcaregrid-deploy', 'root'):
            (root / relative).mkdir(parents=True, exist_ok=True)
        # The reviewed production topology the probe inventory resolves through:
        # shared storage (2770 www-data directories), a real release, the relative
        # current -> releases/<name> link and the release storage -> shared link.
        storage = root / 'var/lib/wpcaregrid-deploy/production/shared/storage'
        for relative, mode in (
                ('var', 0o755), ('var/lib', 0o755),
                ('var/lib/wpcaregrid-deploy', 0o755),
                ('var/lib/wpcaregrid-deploy/production', 0o755),
                ('var/lib/wpcaregrid-deploy/production/shared', 0o750),
                ('var/lib/wpcaregrid-deploy/production/shared/storage', 0o2770),
                ('var/lib/wpcaregrid-deploy/production/shared/storage/app', 0o2770),
                ('var/lib/wpcaregrid-deploy/production/shared/storage/framework', 0o2770),
                ('var/lib/wpcaregrid-deploy/production/shared/storage/framework/cache', 0o2770),
                ('var/lib/wpcaregrid-deploy/production/shared/storage/framework/sessions', 0o2770),
                ('var/lib/wpcaregrid-deploy/production/shared/storage/framework/views', 0o2770),
                ('var/lib/wpcaregrid-deploy/production/shared/storage/logs', 0o2770),
                ('var/www', 0o755),
                ('var/www/wpcaregrid-production', 0o755),
                ('var/www/wpcaregrid-production/releases', 0o755),
                ('var/www/wpcaregrid-production/releases/wpcg-fixture', 0o755),
                ('var/www/wpcaregrid-production/releases/wpcg-fixture/bootstrap', 0o755),
                ('var/www/wpcaregrid-production/releases/wpcg-fixture/bootstrap/cache', 0o2770)):
            (root / relative).mkdir(parents=True, exist_ok=True)
            os.chmod(root / relative, mode)
        os.symlink('releases/wpcg-fixture',
                   root / 'var/www/wpcaregrid-production/current')
        os.symlink('/var/lib/wpcaregrid-deploy/production/shared/storage',
                   root / 'var/www/wpcaregrid-production/releases/wpcg-fixture/storage')
        assert storage.is_dir()
        return root

    def test_inventory_is_the_reviewed_provisioner_safe_subset(self):
        module = self.module()
        document = module.load_inventory()
        spec = importlib.util.spec_from_file_location('fixture_vm_provision', ACCEPT / 'vm-provision.py')
        vm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(vm)
        matrix = c.read_json(ACCEPT / 'legacy-matrix.json')
        contract = c.reviewed_contract()
        self.assertEqual(document['_canary_bytes']['matrix'], matrix['canary'].encode())
        self.assertEqual(document['_canary_bytes']['mandatory'], vm.INERT)
        self.assertNotIn(b'PRIVATE KEY', b''.join(document['_canary_bytes'].values()))
        self.assertNotIn(b'ssh-', b''.join(document['_canary_bytes'].values()))
        matrix_dirs = {entry['path']: entry for entry in matrix['fixtures']['mkdirs']}
        matrix_files = {entry['path']: entry for entry in matrix['fixtures']['files']}
        additions = {entry['path']: entry
                     for entry in contract['check_amendments']['add_fixture_files']}
        for entry in document['directories']:
            source = entry['source']
            if 'fixtures.mkdirs' in source:
                self.assertEqual((entry['mode'], entry['uid'], entry['gid']),
                                 (matrix_dirs[entry['path']]['mode'],
                                  matrix_dirs[entry['path']]['uid'],
                                  matrix_dirs[entry['path']]['gid']))
            else:
                self.assertIn(entry['path'], ('/root/.ssh',
                                              '/etc/wpcaregrid-deploy/profiles',
                                              '/etc/wpcaregrid-deploy/credentials'))
                expected_mode = ('0755' if entry['path'] == '/etc/wpcaregrid-deploy/profiles'
                                 else '0700')
                self.assertEqual((entry['mode'], entry['uid'], entry['gid']),
                                 (expected_mode, 0, 0))
                if entry['path'] == '/etc/wpcaregrid-deploy/profiles':
                    # Exact per-directory value, reviewed against the installer invariant.
                    self.assertIn('install_production_helper_2_1_21.py:required_dirs',
                                  entry['source'])
                    self.assertIn('non-writable', entry['source'])
        required = set(contract['required_nonabsent_checks'])
        checks = c.checks()
        required_paths = {check['path'] for cid, check in checks.items() if cid in required}
        probe_required = {path for path in required_paths
                          if path.endswith('/wpcg-probe') or path.endswith('/storage/x')}
        inventory_paths = ({entry['path'] for entry in document['files']} |
                           {entry['path'] for entry in document['aliases']})
        self.assertEqual(probe_required, inventory_paths - {
            '/root/.ssh/id_ed25519',
            '/etc/wpcaregrid-deploy/profiles/production-v2.1.2.json',
            '/etc/wpcaregrid-deploy/credentials/production-database-2.0.0.json',
            '/etc/letsencrypt/archive/other.example/fullchain1.pem',
            '/etc/letsencrypt/archive/other.example/privkey1.pem',
        })
        shared_storage = '/var/lib/wpcaregrid-deploy/production/shared/storage'
        for entry in document['files']:
            source = entry['source']
            policy = entry.get('policy', 'root')
            if 'fixtures.files' in source:
                reviewed = matrix_files[entry['path']]
                expected_bytes = matrix['canary'].encode()
            elif 'add_fixture_files' in source:
                reviewed = additions[entry['path']]
                expected_bytes = matrix['canary'].encode()
            elif policy != 'root':
                reviewed = None
                expected_bytes = b''
                self.assertIn(entry['path'], probe_required)
                self.assertEqual((entry['mode'], entry['uid'], entry['gid']),
                                 ('0660', 33, 33), entry['path'])
                if policy == 'production-storage':
                    self.assertTrue(entry['path'].startswith(shared_storage + '/'))
                    self.assertIn('vm-provision.py:mandatory_paths', source)
                else:
                    self.assertEqual(policy, 'current-release')
                    self.assertEqual(entry['resolve'], 'current_release')
                    self.assertEqual(entry['release_suffix'], 'bootstrap/cache/wpcg-probe')
                    self.assertEqual(entry['path'],
                                     '/var/www/wpcaregrid-production/current/' +
                                     entry['release_suffix'])
                    self.assertIn('vm-provision.py:mandatory_paths', source)
            else:
                reviewed = None
                expected_bytes = vm.INERT
                self.assertIn(entry['path'], ('/root/.ssh/id_ed25519',
                                              '/etc/wpcaregrid-deploy/profiles/production-v2.1.2.json',
                                              '/etc/wpcaregrid-deploy/credentials/'
                                              'production-database-2.0.0.json'))
            if reviewed is not None:
                self.assertEqual((entry['mode'], entry['uid'], entry['gid']),
                                 (reviewed['mode'], reviewed['uid'], reviewed['gid']))
            self.assertEqual(document['_canary_bytes'][entry['canary']], expected_bytes, entry['path'])
        for entry in document['aliases']:
            self.assertIn(entry['path'], probe_required)
            self.assertIn(entry['target'], {item['path'] for item in document['files']})
            self.assertEqual(entry['path'],
                             '/var/www/wpcaregrid-production/current/storage/' +
                             entry['target'].split('/storage/', 1)[1])
            self.assertIn('fixtures.symlinks', entry['source'])

    def test_prepare_creates_exact_inert_entries_and_is_idempotent(self):
        module = self.module()
        document = module.load_inventory()
        owner = (os.getuid(), os.getgid())
        calls = []

        def chown(path, uid, gid, **kwargs):
            calls.append((str(path), uid, gid, kwargs.get('follow_symlinks')))

        with tempfile.TemporaryDirectory() as td:
            root = self.sandbox(td)
            result = module.prepare(root, document, owner=owner, chown=chown)
            self.assertEqual(result['result'], 'PREPARED')
            for entry in document['files']:
                target = module._target(root, entry['path'])
                self.assertTrue(target.is_file())
                self.assertEqual(target.read_bytes(), document['_canary_bytes'][entry['canary']])
                self.assertEqual(stat.S_IMODE(target.lstat().st_mode), int(entry['mode'], 8))
                self.assertIn((os.path.realpath(target), owner[0], owner[1], False),
                              [(os.path.realpath(path), uid, gid, follow)
                               for path, uid, gid, follow in calls])
            report = module.inspect(root, document, owner=owner)
            self.assertEqual(report['collisions'], [])
            self.assertEqual(report['missing'], [])
            self.assertEqual(report['aliases'], sorted(e['path'] for e in document['aliases']))
            second = module.prepare(root, document, owner=owner, chown=chown)
            self.assertEqual(second['result'], 'ALREADY_PRESENT')
            self.assertEqual(second['created_files'], [])
            self.assertEqual(second['created_directories'], [])
            removed = module.revert(root, document, owner=owner)
            self.assertEqual(removed['result'], 'REVERTED')
            for entry in document['files']:
                self.assertFalse(os.path.lexists(module._target(root, entry['path'])))
            for entry in document['directories']:
                self.assertFalse(os.path.lexists(module._target(root, entry['path'])))
            # Pre-existing sandbox ancestors are never removed.
            self.assertTrue((root / 'etc/wpcaregrid-deploy').is_dir())

    def test_profiles_directory_is_exact_0755_and_never_blanket_relaxed(self):
        module = self.module()
        document = module.load_inventory()
        owner = (os.getuid(), os.getgid())
        with tempfile.TemporaryDirectory() as td:
            root = self.sandbox(td)
            profiles = module._target(root, '/etc/wpcaregrid-deploy/profiles')
            profiles.mkdir()
            os.chmod(profiles, 0o755)
            report = module.inspect(root, document, owner=owner)
            self.assertIn('/etc/wpcaregrid-deploy/profiles', report['present'])
            self.assertNotIn('/etc/wpcaregrid-deploy/profiles', report['collisions'])
            # The measured production 0755 is the reviewed installer invariant
            # (root-owned, not group/other writable), not an open mode range.
            os.chmod(profiles, 0o700)
            with self.assertRaisesRegex(ValueError, 'directory mode differs'):
                module.prepare(root, document, owner=owner, chown=lambda *a, **k: None)
            os.chmod(profiles, 0o775)
            with self.assertRaisesRegex(ValueError, 'group/other writable'):
                module.prepare(root, document, owner=owner, chown=lambda *a, **k: None)
            # A collision never creates another inventory entry.
            self.assertFalse(module._target(
                root, '/etc/letsencrypt/archive/other.example/fullchain1.pem').exists())

    def test_existing_real_secret_byte_or_mode_collision_refuses_without_mutation(self):
        module = self.module()
        document = module.load_inventory()
        owner = (os.getuid(), os.getgid())
        target_path = '/root/.ssh/id_ed25519'
        with tempfile.TemporaryDirectory() as td:
            root = self.sandbox(td)
            (root / 'root/.ssh').mkdir(mode=0o700)
            target = module._target(root, target_path)
            target.write_bytes(b'REAL-PRIVATE-KEY-MATERIAL\n')
            os.chmod(target, 0o600)
            with self.assertRaisesRegex(ValueError, 'fixture collision refused'):
                module.prepare(root, document, owner=owner, chown=lambda *a, **k: None)
            self.assertEqual(target.read_bytes(), b'REAL-PRIVATE-KEY-MATERIAL\n')
            # Nothing else was created before the refusal.
            self.assertFalse(os.path.lexists(module._target(
                root, '/etc/letsencrypt/archive/other.example/fullchain1.pem')))
        with tempfile.TemporaryDirectory() as td:
            root = self.sandbox(td)
            (root / 'root/.ssh').mkdir(mode=0o700)
            target = module._target(root, target_path)
            target.write_bytes(document['_canary_bytes']['mandatory'])
            os.chmod(target, 0o644)
            with self.assertRaisesRegex(ValueError, 'file mode differs'):
                module.prepare(root, document, owner=owner, chown=lambda *a, **k: None)

    def test_symlink_and_unlisted_parent_collisions_refuse(self):
        module = self.module()
        document = module.load_inventory()
        owner = (os.getuid(), os.getgid())
        with tempfile.TemporaryDirectory() as td:
            root = self.sandbox(td)
            sentinel = root / 'sentinel'
            sentinel.write_text('unchanged')
            link = module._target(root, '/root/.ssh/id_ed25519')
            (root / 'root/.ssh').mkdir(mode=0o700)
            os.symlink(sentinel, link)
            with self.assertRaisesRegex(ValueError, 'not a regular file'):
                module.prepare(root, document, owner=owner, chown=lambda *a, **k: None)
            self.assertEqual(sentinel.read_text(), 'unchanged')
            self.assertTrue(link.is_symlink())
        with tempfile.TemporaryDirectory() as td:
            root = self.sandbox(td)
            outside = root / 'outside'
            outside.mkdir()
            shutil.rmtree(root / 'etc/letsencrypt')
            os.symlink(outside, root / 'etc/letsencrypt')
            with self.assertRaisesRegex(ValueError, 'not a real directory'):
                module.prepare(root, document, owner=owner, chown=lambda *a, **k: None)
            self.assertEqual(list(outside.iterdir()), [])

    def test_revert_refuses_a_changed_file_and_leaves_the_rest(self):
        module = self.module()
        document = module.load_inventory()
        owner = (os.getuid(), os.getgid())
        with tempfile.TemporaryDirectory() as td:
            root = self.sandbox(td)
            module.prepare(root, document, owner=owner, chown=lambda *a, **k: None)
            target = module._target(root, '/root/.ssh/id_ed25519')
            target.write_bytes(b'changed after preparation\n')
            with self.assertRaisesRegex(ValueError, 'fixture collision refused'):
                module.revert(root, document, owner=owner)
            self.assertEqual(target.read_bytes(), b'changed after preparation\n')
            self.assertTrue(module._target(
                root, '/etc/letsencrypt/archive/other.example/fullchain1.pem').is_file())

    def test_probe_leaf_collision_refuses_and_keeps_real_data(self):
        module = self.module()
        document = module.load_inventory()
        owner = (os.getuid(), os.getgid())
        leaf = '/var/lib/wpcaregrid-deploy/production/shared/storage/logs/wpcg-probe'
        with tempfile.TemporaryDirectory() as td:
            root = self.sandbox(td)
            target = module._target(root, leaf)
            target.write_bytes(b'REAL APPLICATION LOG DATA\n')
            os.chmod(target, 0o660)
            with self.assertRaisesRegex(ValueError, 'fixture collision refused'):
                module.prepare(root, document, owner=owner, chown=lambda *a, **k: None)
            self.assertEqual(target.read_bytes(), b'REAL APPLICATION LOG DATA\n')
            self.assertFalse(module._target(
                root, '/var/lib/wpcaregrid-deploy/production/shared/storage/app/wpcg-probe'
            ).exists())

    def test_probe_partial_failure_rolls_back_every_created_leaf(self):
        module = self.module()
        document = module.load_inventory()
        owner = (os.getuid(), os.getgid())

        def fail_late(path, uid, gid, **kwargs):
            chowned.append(str(path))
            if str(path).endswith('/releases/wpcg-fixture/bootstrap/cache/wpcg-probe'):
                raise OSError(errno.EIO, 'injected late chown failure')

        chowned = []
        with tempfile.TemporaryDirectory() as td:
            root = self.sandbox(td)
            with self.assertRaisesRegex(ValueError, 'injected late chown failure'):
                module.prepare(root, document, owner=owner, chown=fail_late)
            self.assertTrue(any(path.endswith('/storage/logs/wpcg-probe') for path in chowned))
            for entry in document['files']:
                self.assertFalse(os.path.lexists(module._target(root, entry['path'])),
                                 entry['path'])
            # Pre-existing production directories are untouched.
            self.assertTrue((root / 'var/lib/wpcaregrid-deploy/production/shared/storage'
                             / 'logs').is_dir())
            self.assertTrue((root / 'var/www/wpcaregrid-production/releases/wpcg-fixture'
                             / 'bootstrap/cache').is_dir())

    def test_current_release_pointer_must_be_reviewed_relative_shape(self):
        module = self.module()
        document = module.load_inventory()
        owner = (os.getuid(), os.getgid())
        current = 'var/www/wpcaregrid-production/current'
        cases = {
            'absolute': lambda root, link: os.symlink(
                str(root / 'var/www/wpcaregrid-production/releases/wpcg-fixture'), link),
            'parent-traversal': lambda root, link: os.symlink(
                'releases/../releases/wpcg-fixture', link),
            'real-directory': lambda root, link: os.mkdir(link),
        }
        for label, create in cases.items():
            with self.subTest(label), tempfile.TemporaryDirectory() as td:
                root = self.sandbox(td)
                link = root / current
                os.unlink(link)
                create(root, link)
                with self.assertRaisesRegex(ValueError, 'current release pointer'):
                    module.prepare(root, document, owner=owner, chown=lambda *a, **k: None)
                self.assertFalse(module._target(
                    root, '/etc/letsencrypt/archive/other.example/fullchain1.pem').exists())

    def test_release_storage_alias_collision_refuses_before_writing(self):
        module = self.module()
        document = module.load_inventory()
        owner = (os.getuid(), os.getgid())
        storage = 'var/www/wpcaregrid-production/releases/wpcg-fixture/storage'
        cases = {
            'real-directory': None,
            'different-target': '/tmp/not-the-reviewed-storage',
        }
        for label, target in cases.items():
            with self.subTest(label), tempfile.TemporaryDirectory() as td:
                root = self.sandbox(td)
                link = root / storage
                os.unlink(link)
                if target is None:
                    link.mkdir()
                else:
                    os.symlink(target, link)
                with self.assertRaisesRegex(ValueError, 'release storage'):
                    module.prepare(root, document, owner=owner, chown=lambda *a, **k: None)
                self.assertFalse(module._target(
                    root, '/var/lib/wpcaregrid-deploy/production/shared/storage/logs/'
                    'wpcg-probe').exists())

    def test_current_release_race_refuses_and_rolls_back(self):
        module = self.module()
        document = module.load_inventory()
        owner = (os.getuid(), os.getgid())
        with tempfile.TemporaryDirectory() as td:
            root = self.sandbox(td)
            current = root / 'var/www/wpcaregrid-production/current'
            second = root / 'var/www/wpcaregrid-production/releases/wpcg-fixture-2'
            (second / 'bootstrap/cache').mkdir(parents=True)
            os.chmod(second, 0o755)
            os.chmod(second / 'bootstrap/cache', 0o2770)
            switched = []

            def switch_after_probe(path, uid, gid, **kwargs):
                if not switched and str(path).endswith('bootstrap/cache/wpcg-probe'):
                    temporary = current.with_name('.current.wpcg-tmp')
                    os.symlink('releases/wpcg-fixture-2', temporary)
                    os.replace(temporary, current)
                    switched.append(str(path))

            with self.assertRaisesRegex(ValueError, 'current release changed'):
                module.prepare(root, document, owner=owner, chown=switch_after_probe)
            self.assertTrue(switched)
            self.assertEqual(os.readlink(current), 'releases/wpcg-fixture-2')
            self.assertFalse((root / 'var/www/wpcaregrid-production/releases/wpcg-fixture'
                              / 'bootstrap/cache/wpcg-probe').exists())
            self.assertFalse((second / 'bootstrap/cache/wpcg-probe').exists())

    def test_probe_revert_refuses_changed_leaf_and_leaves_the_rest(self):
        module = self.module()
        document = module.load_inventory()
        owner = (os.getuid(), os.getgid())
        with tempfile.TemporaryDirectory() as td:
            root = self.sandbox(td)
            module.prepare(root, document, owner=owner, chown=lambda *a, **k: None)
            changed = module._target(
                root, '/var/lib/wpcaregrid-deploy/production/shared/storage/app/wpcg-probe')
            changed.write_bytes(b'changed probe payload\n')
            with self.assertRaisesRegex(ValueError, 'fixture collision refused'):
                module.revert(root, document, owner=owner)
            self.assertEqual(changed.read_bytes(), b'changed probe payload\n')
            self.assertTrue(module._target(
                root, '/var/lib/wpcaregrid-deploy/production/shared/storage/logs/wpcg-probe'
            ).is_file())

    def test_revert_keeps_live_application_files_and_symlinks(self):
        module = self.module()
        document = module.load_inventory()
        owner = (os.getuid(), os.getgid())
        with tempfile.TemporaryDirectory() as td:
            root = self.sandbox(td)
            cache = root / 'var/www/wpcaregrid-production/releases/wpcg-fixture/bootstrap/cache'
            config = cache / 'config.php'
            config.write_bytes(b'<?php return [];\n')
            os.chmod(config, 0o640)
            artisan = root / 'var/www/wpcaregrid-production/releases/wpcg-fixture/artisan'
            artisan.write_bytes(b'#!/usr/bin/env php\n')
            module.prepare(root, document, owner=owner, chown=lambda *a, **k: None)
            module.revert(root, document, owner=owner)
            self.assertEqual(config.read_bytes(), b'<?php return [];\n')
            self.assertEqual(artisan.read_bytes(), b'#!/usr/bin/env php\n')
            self.assertTrue((root / 'var/www/wpcaregrid-production/current').is_symlink())
            self.assertTrue((root / 'var/www/wpcaregrid-production/releases/wpcg-fixture'
                             / 'storage').is_symlink())
            for entry in document['files']:
                self.assertFalse(os.path.lexists(module._target(root, entry['path'])),
                                 entry['path'])

    def test_inventory_loader_refuses_an_invented_probe_root(self):
        module = self.module()
        raw = json.loads((ACCEPT / 'production-fixtures.json').read_text())
        entry = next(item for item in raw['files'] if item.get('policy') == 'production-storage')
        entry['path'] = '/tmp/wpcg-invented-probe'
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'inventory.json'
            path.write_text(json.dumps(raw))
            with self.assertRaisesRegex(ValueError, 'production-storage path'):
                module.load_inventory(path)

    def test_source_never_generates_a_key_or_reads_a_host_secret(self):
        source = (ACCEPT / 'production-fixtures.py').read_text()
        self.assertNotIn('ssh-keygen', source)
        self.assertNotIn('BEGIN OPENSSH PRIVATE KEY', source)
        self.assertNotIn('cryptography', source)
        self.assertIn('production-fixtures.json', source)
        # The CLI is root-only and never runs from the collector.
        self.assertIn("require(os.geteuid() == 0", source)
        self.assertNotIn('production-fixtures', (ACCEPT / 'execution.py').read_text())


class ProductionCanary(unittest.TestCase):
    """Source-pinned inert sibling-canary lifecycle; synthetic unit/socket fakes."""

    @staticmethod
    def module():
        spec = importlib.util.spec_from_file_location(
            'composite_production_canary', ACCEPT / 'production-canary.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    @staticmethod
    def sandbox(td):
        root = Path(td)
        for relative, mode in (('run', 0o755), ('run/mysqld', 0o755),
                               ('run/mysqld/wpcaregrid-acceptance', 0o755)):
            target = root / relative
            target.mkdir(parents=True, exist_ok=True)
            os.chmod(target, mode)
        return root

    @staticmethod
    def bind_socket(path, mode=0o666):
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            server.bind(str(path))
        finally:
            server.close()
        os.chmod(path, mode)

    @staticmethod
    def paths(root):
        return (root / 'run/wpcg-production-sibling-canary.json',
                root / 'run/wpcg-production-sibling-canary.json.pending')

    @staticmethod
    def fake_state(module, root, owner, seconds=600):
        """A successful prepare with a fake kernel identity."""
        return module.prepare(seconds, root=root, owner=owner,
                              state_path=ProductionCanary.paths(root)[0],
                              pending_path=ProductionCanary.paths(root)[1])

    def harness(self, module, root):
        state = {'started': False, 'stopped': False, 'stop_calls': []}
        pid = os.getpid()
        start_ticks = 123456789
        owner = (os.getuid(), os.getgid())
        socket_path = Path(root) / module.SOCKET.lstrip('/')

        def start_unit(seconds, unit=module.UNIT):
            state['started'] = True
            self.bind_socket(socket_path)
            return None

        def unit_properties(unit=module.UNIT):
            if state['stop_calls']:
                state['stopped'] = True
            active = state['started'] and not state['stopped']
            return {'load': 'loaded' if state['started'] and not state['stopped'] else 'not-found',
                    'active': active, 'sub': 'running' if active else 'dead',
                    'main_pid': pid if active else 0, 'control_group': '',
                    'raw': {}}

        def proc_identity(value):
            if state['stopped']:
                raise ValueError('process is gone')
            return {'pid': value, 'start_ticks': start_ticks,
                    'cgroup': '0::/system.slice/' + module.UNIT,
                    'exe': os.path.realpath(module.UNIT_EXECUTABLE),
                    'argv': [module.UNIT_EXECUTABLE, str(module.LISTENER),
                             str(module.MATRIX), '--seconds', '600']}

        def stop_unit(unit=module.UNIT):
            state['stop_calls'].append(unit)
            state['stopped'] = True
            try:
                os.unlink(socket_path)
            except FileNotFoundError:
                pass
            return True, ''

        def raw_run(argv, **kwargs):
            if list(argv[:2]) == ['systemctl', 'reset-failed']:
                return SimpleNamespace(returncode=0, stdout='', stderr='')
            raise AssertionError('raw systemctl: %r' % (argv,))

        patches = [
            patch.object(module, 'boot_id', return_value='11111111-2222-3333-4444-555555555555'),
            patch.object(module, '_start_unit', side_effect=start_unit),
            patch.object(module, 'unit_properties', side_effect=unit_properties),
            patch.object(module, 'proc_identity', side_effect=proc_identity),
            patch.object(module, '_stop_unit', side_effect=stop_unit),
            patch.object(module.subprocess, 'run', side_effect=raw_run),
            patch.object(module, 'READY_TIMEOUT', 0.3),
            patch.object(module, 'STOP_TIMEOUT', 0.5),
        ]
        for item in patches:
            item.start()
        self.addCleanup(lambda: [item.stop() for item in reversed(patches)])
        return state, pid, start_ticks, owner

    def test_contract_is_pinned_to_the_immutable_matrix_and_listener(self):
        module = self.module()
        spec = module.contract()
        self.assertEqual((spec['banner'], spec['mode'], spec['parent'], spec['path']),
                         (module.BANNER, '0666', module.PARENT, module.SOCKET))
        self.assertEqual(module.SOCKET, '/run/mysqld/wpcaregrid-acceptance/canary.sock')
        self.assertEqual(module.UNIT, 'wpcg-production-sibling-canary.service')
        self.assertEqual(module.CGROUP,
                         '0::/system.slice/wpcg-production-sibling-canary.service')
        self.assertEqual(module.UNIT_EXECUTABLE, '/usr/bin/python3')
        self.assertEqual(module.SOCKET_MODE, 0o666)
        self.assertEqual(module.DEFAULT_SECONDS, 1800)
        self.assertEqual(module.MAX_SECONDS, 3600)
        matrix = c.read_json(ACCEPT / 'legacy-matrix.json')
        for profile in module.PROFILES:
            rows = [row for row in matrix['profiles'][profile]['sockets']
                    if row.get('id') == 'mysql-sibling-canary']
            self.assertEqual(len(rows), 1)
            self.assertEqual((rows[0]['path'], rows[0]['expect'], rows[0]['banner']),
                             (module.SOCKET, 'deny', module.BANNER))
            self.assertIsNot(rows[0].get('optional'), True)
        self.assertEqual(module.listener_identity()['sha256'], module.LISTENER_SHA256)
        self.assertEqual(c.sha(ACCEPT.parent.parent / '1.0.30/acceptance/sibling-listener.py'),
                         module.LISTENER_SHA256)

    def test_source_is_inert_and_never_exposes_tcp(self):
        source = (ACCEPT / 'production-canary.py').read_text()
        self.assertNotIn('AF_INET', source)
        self.assertNotIn('AF_INET6', source)
        self.assertIn("BANNER = 'WPCG-SIBLING-CANARY-v1\\n'", source)
        self.assertIn('sibling-listener.py', source)
        self.assertIn("require(os.geteuid() == 0", source)
        self.assertIn("'--property=RuntimeMaxSec=%d'", source)
        self.assertIn("['systemctl', 'stop', unit]", source)
        for forbidden in ('os.kill', 'pkill', 'killall', "'systemctl', 'kill'"):
            self.assertNotIn(forbidden, source)

    def test_parent_chain_refuses_wrong_owner_mode_symlink_and_collision(self):
        module = self.module()
        owner = (os.getuid(), os.getgid())
        with tempfile.TemporaryDirectory() as td:
            root = self.sandbox(td)
            fd = module.open_parent(root, owner)
            os.close(fd)
            os.chmod(root / 'run/mysqld/wpcaregrid-acceptance', 0o775)
            with self.assertRaisesRegex(ValueError, 'group/other writable'):
                module.open_parent(root, owner)
            os.chmod(root / 'run/mysqld/wpcaregrid-acceptance', 0o755)
            os.chmod(root / 'run', 0o700)
            with self.assertRaisesRegex(ValueError, 'mode differs'):
                module.open_parent(root, owner)
            os.chmod(root / 'run', 0o755)
            real = root / 'run/mysqld'
            swapped = root / 'run/mysqld-real'
            os.rename(real, swapped)
            os.symlink(swapped, real)
            with self.assertRaisesRegex(ValueError, 'not a real directory'):
                module.open_parent(root, owner)
            os.unlink(real)
            os.rename(swapped, real)
            self.bind_socket(root / 'run/mysqld/wpcaregrid-acceptance/canary.sock')
            with patch.object(module, 'unit_properties',
                              return_value={'load': 'not-found', 'active': False, 'main_pid': 0,
                                            'sub': 'dead', 'control_group': '', 'raw': {}}), \
                    patch.object(module, '_start_unit',
                                 side_effect=AssertionError('must not start')):
                with self.assertRaisesRegex(ValueError, 'socket already exists'):
                    module.prepare(600, root=root, owner=owner,
                                   state_path=self.paths(root)[0],
                                   pending_path=self.paths(root)[1])

    def test_prepare_refuses_existing_unit_or_state_without_stopping(self):
        module = self.module()
        owner = (os.getuid(), os.getgid())
        with tempfile.TemporaryDirectory() as td:
            root = self.sandbox(td)
            state_path, pending_path = self.paths(root)
            with patch.object(module, 'unit_properties',
                              return_value={'load': 'loaded', 'active': True, 'main_pid': 1,
                                            'sub': 'running', 'control_group': '', 'raw': {}}), \
                    patch.object(module, '_start_unit',
                                 side_effect=AssertionError('must not start')):
                with self.assertRaisesRegex(ValueError, 'unit already exists'):
                    module.prepare(600, root=root, owner=owner,
                                   state_path=state_path, pending_path=pending_path)
            state_path.write_text('{}')
            os.chmod(state_path, 0o600)
            with self.assertRaisesRegex(ValueError, 'state already exists'):
                module.prepare(600, root=root, owner=owner,
                               state_path=state_path, pending_path=pending_path)

    def test_prepare_writes_pinned_receipt_and_check_reports_running(self):
        module = self.module()
        with tempfile.TemporaryDirectory() as td:
            self.root = td
            root = self.sandbox(td)
            state, pid, start_ticks, owner = self.harness(module, root)
            state_path, pending_path = self.paths(root)
            result = module.prepare(600, root=root, owner=owner,
                                    state_path=state_path, pending_path=pending_path)
            self.assertEqual(result['result'], 'RUNNING')
            self.assertEqual((result['pid'], result['start_ticks']), (pid, start_ticks))
            self.assertFalse(os.path.lexists(pending_path))
            document = module.read_state(state_path, owner)
            self.assertEqual((document['pid'], document['start_ticks']), (pid, start_ticks))
            self.assertEqual(document['socket']['path'], module.SOCKET)
            self.assertEqual(document['socket']['mode'], 0o666)
            self.assertEqual(stat.S_IMODE(state_path.lstat().st_mode), 0o600)
            self.assertEqual(module.check(root=root, owner=owner,
                                          state_path=state_path,
                                          pending_path=pending_path)['state'], 'RUNNING')
            with self.assertRaisesRegex(ValueError, 'state already exists'):
                module.prepare(600, root=root, owner=owner,
                               state_path=state_path, pending_path=pending_path)
            self.assertEqual(state['stop_calls'], [])

    def test_prepare_failure_stops_the_exact_unit_and_leaves_no_receipt(self):
        module = self.module()
        with tempfile.TemporaryDirectory() as td:
            self.root = td
            root = self.sandbox(td)
            state, pid, start_ticks, owner = self.harness(module, root)
            state_path, pending_path = self.paths(root)

            def wrong_proc(value):
                return {'pid': value, 'start_ticks': start_ticks,
                        'cgroup': '0::/system.slice/foreign.service',
                        'exe': os.path.realpath(module.UNIT_EXECUTABLE),
                        'argv': [module.UNIT_EXECUTABLE, str(module.LISTENER),
                                 str(module.MATRIX), '--seconds', '600']}

            with patch.object(module, 'proc_identity', side_effect=wrong_proc):
                with self.assertRaisesRegex(ValueError, 'cgroup differs'):
                    module.prepare(600, root=root, owner=owner,
                                   state_path=state_path, pending_path=pending_path)
            self.assertEqual(state['stop_calls'], [module.UNIT])
            self.assertFalse(os.path.lexists(state_path))
            self.assertFalse(os.path.lexists(pending_path))
            self.assertFalse(os.path.lexists(
                root / module.SOCKET.lstrip('/')))

    def test_revert_refuses_pid_reuse_without_signal_or_unlink(self):
        module = self.module()
        with tempfile.TemporaryDirectory() as td:
            self.root = td
            root = self.sandbox(td)
            state, pid, start_ticks, owner = self.harness(module, root)
            state_path, pending_path = self.paths(root)
            module.prepare(600, root=root, owner=owner,
                           state_path=state_path, pending_path=pending_path)
            socket_path = root / module.SOCKET.lstrip('/')

            def reused(value):
                return {'pid': value, 'start_ticks': start_ticks + 1,
                        'cgroup': '0::/system.slice/' + module.UNIT,
                        'exe': os.path.realpath(module.UNIT_EXECUTABLE),
                        'argv': [module.UNIT_EXECUTABLE, str(module.LISTENER),
                                 str(module.MATRIX), '--seconds', '600']}

            with patch.object(module, 'proc_identity', side_effect=reused):
                with self.assertRaisesRegex(ValueError, 'process differs'):
                    module.revert(root=root, owner=owner,
                                  state_path=state_path, pending_path=pending_path)
            self.assertEqual(state['stop_calls'], [])
            self.assertTrue(socket_path.is_socket())
            self.assertTrue(state_path.exists())

    def test_revert_stops_exact_unit_and_removes_matching_inode(self):
        module = self.module()
        with tempfile.TemporaryDirectory() as td:
            self.root = td
            root = self.sandbox(td)
            state, pid, start_ticks, owner = self.harness(module, root)
            state_path, pending_path = self.paths(root)
            module.prepare(600, root=root, owner=owner,
                           state_path=state_path, pending_path=pending_path)
            result = module.revert(root=root, owner=owner,
                                   state_path=state_path, pending_path=pending_path)
            self.assertEqual(result['result'], 'REVERTED')
            self.assertEqual(state['stop_calls'], [module.UNIT])
            self.assertFalse(os.path.lexists(state_path))
            self.assertFalse(os.path.lexists(pending_path))
            self.assertFalse(os.path.lexists(root / module.SOCKET.lstrip('/')))

    def test_revert_refuses_a_replaced_socket_inode(self):
        module = self.module()
        with tempfile.TemporaryDirectory() as td:
            self.root = td
            root = self.sandbox(td)
            state, pid, start_ticks, owner = self.harness(module, root)
            state_path, pending_path = self.paths(root)
            module.prepare(600, root=root, owner=owner,
                           state_path=state_path, pending_path=pending_path)
            socket_path = root / module.SOCKET.lstrip('/')
            os.unlink(socket_path)
            self.bind_socket(socket_path)
            # The fake listener leaves the replacement in place, like a real
            # listener whose own inode no longer exists.
            def stop_without_unlink(unit=module.UNIT):
                state['stop_calls'].append(unit)
                state['stopped'] = True
                return True, ''

            with patch.object(module, '_stop_unit', side_effect=stop_without_unlink):
                with self.assertRaisesRegex(ValueError, 'socket was replaced'):
                    module.revert(root=root, owner=owner,
                                  state_path=state_path, pending_path=pending_path)
            self.assertTrue(socket_path.is_socket())
            self.assertTrue(state_path.exists())

    def test_revert_cleans_a_stale_boot_receipt_only_when_nothing_lives(self):
        module = self.module()
        with tempfile.TemporaryDirectory() as td:
            self.root = td
            root = self.sandbox(td)
            state, pid, start_ticks, owner = self.harness(module, root)
            state_path, pending_path = self.paths(root)
            module.prepare(600, root=root, owner=owner,
                           state_path=state_path, pending_path=pending_path)
            os.unlink(root / module.SOCKET.lstrip('/'))
            with patch.object(module, 'boot_id',
                              return_value='99999999-2222-3333-4444-555555555555'), \
                    patch.object(module, 'unit_properties',
                                 return_value={'load': 'not-found', 'active': False,
                                               'main_pid': 0, 'sub': 'dead',
                                               'control_group': '', 'raw': {}}):
                result = module.revert(root=root, owner=owner,
                                       state_path=state_path, pending_path=pending_path)
            self.assertEqual(result['result'], 'REVERTED_STALE_BOOT')
            self.assertFalse(os.path.lexists(state_path))

    def test_absent_and_unmanaged_states_are_distinct(self):
        module = self.module()
        owner = (os.getuid(), os.getgid())
        with tempfile.TemporaryDirectory() as td:
            self.root = td
            root = self.sandbox(td)
            state_path, pending_path = self.paths(root)
            with patch.object(module, 'unit_properties',
                              return_value={'load': 'not-found', 'active': False,
                                            'main_pid': 0, 'sub': 'dead',
                                            'control_group': '', 'raw': {}}):
                self.assertEqual(module.check(root=root, owner=owner,
                                              state_path=state_path,
                                              pending_path=pending_path)['state'], 'ABSENT')
                self.bind_socket(root / module.SOCKET.lstrip('/'))
                self.assertEqual(module.check(root=root, owner=owner,
                                              state_path=state_path,
                                              pending_path=pending_path)['state'], 'UNMANAGED')
                with self.assertRaisesRegex(ValueError, 'without state'):
                    module.revert(root=root, owner=owner,
                                  state_path=state_path, pending_path=pending_path)

    def test_audit_lists_every_mandatory_dynamic_prerequisite_from_source(self):
        module = self.module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            empty = module.dynamic_prerequisites(root=root)
            mandatory = {entry['path'] for entry in empty['mandatory_sockets']}
            matrix = c.read_json(ACCEPT / 'legacy-matrix.json')
            for profile in matrix['profiles'].values():
                for row in profile.get('sockets', []):
                    if row.get('optional') is not True or row.get('expect') == 'allow':
                        self.assertIn(row['path'], mandatory)
            self.assertIn(module.BRIDGE_VENDOR_SOCKET, mandatory)
            self.assertIn(module.SOCKET, mandatory)
            canary = next(entry for entry in empty['mandatory_sockets']
                          if entry['path'] == module.SOCKET)
            self.assertEqual(canary['provided_by'], 'production-canary --prepare')
            self.assertEqual(empty['escape_links'],
                             [{'path': '/var/www/wpcaregrid-production/releases/wpcg-fixture/'
                                       'public/wpcg-probe-escape',
                               'target': '/etc/wpcaregrid-deploy/wpcg-fixture-canary',
                               'profiles': list(matrix['profiles']),
                               'source': 'matrix', 'present': False, 'link_ok': False,
                               'target_present': False, 'ok': False}])
            for path in mandatory:
                if path == module.SOCKET:
                    continue
                target = root / path.lstrip('/')
                target.parent.mkdir(parents=True, exist_ok=True)
                self.bind_socket(target)
            escape = next(item for item in empty['escape_links'])
            link = root / escape['path'].lstrip('/')
            link.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(escape['target'], link)
            fixture = root / escape['target'].lstrip('/')
            fixture.parent.mkdir(parents=True, exist_ok=True)
            fixture.write_bytes(b'')
            owner = (os.getuid(), os.getgid())
            report = module.dynamic_prerequisites(root=root, owner=owner)
            self.assertEqual(report['other_missing'], [])
            self.assertTrue(report['canary_missing'])
            self.assertFalse(report['ready'])
            canary_path = root / module.SOCKET.lstrip('/')
            canary_path.parent.mkdir(parents=True, exist_ok=True)
            self.bind_socket(canary_path)
            ready = module.dynamic_prerequisites(root=root, owner=owner)
            self.assertEqual(ready['mandatory_missing'], [])
            self.assertTrue(ready['ready'])

    def test_audit_makes_the_bridge_vendor_socket_a_hard_prerequisite(self):
        module = self.module()
        bridge = (ACCEPT / 'live-bridge.py').read_text()
        self.assertIn("'/run/mysqld/mysqld.sock'", bridge)
        self.assertIn("'socket:static-mysql-vendor'", bridge)
        report = module.dynamic_prerequisites(root='/nonexistent')
        vendor = next(entry for entry in report['mandatory_sockets']
                      if entry['path'] == '/run/mysqld/mysqld.sock')
        self.assertEqual(vendor['source'], module.BRIDGE_VENDOR_SOURCE)
        self.assertFalse(vendor['present'])


if __name__ == '__main__':
    unittest.main()
