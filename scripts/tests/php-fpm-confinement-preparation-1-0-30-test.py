#!/usr/bin/env python3
"""Offline preparation adversarial tests. Never use host fixture/service paths."""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import stat
import sys
import tempfile
import time
import signal
import threading
import contextlib
import io
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT/'deploy/php-fpm-confinement/1.0.30'
OLD = ROOT/'deploy/php-fpm-confinement/1.0.29'

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

F = load('prep30', PKG/'acceptance/fixtures.py')
L = load('fpm30', PKG/'acceptance/fpm-canary-listener.py')
P = load('probe30', PKG/'acceptance/probe.py')
R = load('runner30', ROOT/'deploy/php-fpm-confinement/orchestrators/1.0.30-post-io-v1/acceptance-post.py')
M = json.loads((PKG/'acceptance/matrix.json').read_text())

class PreparationTests(unittest.TestCase):
    def test_pinned_receipt_paths_match_persistent_default(self):
        binding = json.loads((PKG/"binding.json").read_text())
        self.assertEqual(M["preparation"]["receipt_path"], str(F.DEFAULT_RECEIPT))
        self.assertEqual(binding["acceptance_preparation"]["receipt_path"], str(F.DEFAULT_RECEIPT))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)/'root'
        self.root.mkdir()
        self.receipt = str(Path(self.tmp.name)/'receipt.json')
        self.env = patch.dict(os.environ, {'WPCG_FIXTURES_TEST_ONLY':'1'})
        self.env.start()
        self.addCleanup(self.env.stop)

    def path(self, path): return self.root/path.lstrip('/')
    def create(self): return F.create(M['fixtures'], str(self.root), self.receipt, False)
    def remove(self): return F.remove(M['fixtures'], str(self.root), self.receipt)
    def metadata(self):
        return {str(p.relative_to(self.root)): (os.lstat(p).st_mode, os.lstat(p).st_ino)
                for p in self.root.rglob('*')}

    def test_fresh_idempotent_cleanup_and_independent_absence(self):
        doc = self.create()
        before = self.metadata()
        self.assertEqual(self.create(), doc)
        self.assertEqual(before, self.metadata())
        self.assertEqual(len(F.status(M['fixtures'], str(self.root), self.receipt)),
                         len(M['fixtures']['files'])+len(M['fixtures']['symlinks']))
        self.assertFalse(self.remove()['left'])
        self.assertFalse(F.status(M['fixtures'], str(self.root), self.receipt))
        self.assertFalse(list(self.root.iterdir()))
        self.assertFalse(self.remove()['left'])
        archives = list(Path(self.receipt).parent.glob('receipt.json.cleaned-*.json'))
        self.assertEqual(len(archives), 1)
        archived = json.loads(archives[0].read_text())
        self.assertTrue(archived['verified_absent'])
        self.assertEqual(set(archived['receipt']['objects']), set(doc['objects']))
        self.assertTrue(self.create()['objects'])
        self.assertFalse(self.remove()['left'])

    def test_cleanup_archive_survives_interrupted_active_reset(self):
        self.create()
        original=F.save
        def fail_reset(path,doc):
            if path == self.receipt and doc.get('objects') == {}:
                raise RuntimeError('interrupted reset')
            return original(path,doc)
        with patch.object(F,'save',side_effect=fail_reset), self.assertRaises(RuntimeError):self.remove()
        archives=list(Path(self.receipt).parent.glob('receipt.json.cleaned-*.json'))
        self.assertEqual(len(archives),1)
        before=archives[0].read_bytes()
        self.assertFalse(self.remove()['left'])
        self.assertEqual(archives[0].read_bytes(),before)
        self.assertTrue(self.create()['objects'])

    def test_foreign_canary_not_read_or_adopted(self):
        p = self.path('/etc/shadow-wpcg-fixture');p.parent.mkdir(parents=True)
        p.write_text(F.CANARY)
        before = self.metadata()
        original = os.open
        def no_read(path, flags, *args, **kwargs):
            if str(path) == p.name: self.fail('foreign file opened')
            return original(path, flags, *args, **kwargs)
        with patch.object(F.os, 'open', no_read), self.assertRaises(F.Refused): self.create()
        self.assertEqual(before, self.metadata())
        self.assertFalse(Path(self.receipt).exists())

    def test_foreign_directory_modes_never_changed_or_owned(self):
        p = self.path('/etc/ssl/private');p.mkdir(parents=True);p.chmod(0o710)
        st = os.lstat(p)
        doc = self.create()
        self.assertNotIn('/etc/ssl/private', doc['objects'])
        self.assertEqual((st.st_ino, st.st_mode), (os.lstat(p).st_ino, os.lstat(p).st_mode))
        self.assertFalse(self.remove()['left'])
        self.assertTrue(p.exists())

    def test_cleanup_refuses_unowned_child_before_sealing_or_removing(self):
        self.create()
        p = self.path('/etc/ssl/private/foreign')
        p.write_text('foreign-content')
        before = self.metadata()
        with self.assertRaisesRegex(F.Refused,'unowned child'):self.remove()
        self.assertEqual(before,self.metadata())
        self.assertEqual(p.read_text(),'foreign-content')

    def test_create_refuses_all_foreign_writable_or_owned_ancestors_atomically(self):
        for path in ('/etc/ssl/private', '/var/lib/wpcaregrid-deploy/production/shared/storage',
                     '/var/lib/wpcaregrid-deploy/staging-next/shared'):
            with self.subTest(path=path):
                p = self.path(path);p.mkdir(parents=True,exist_ok=True);p.chmod(0o777)
                before = self.metadata()
                with self.assertRaisesRegex(F.Refused,'trusted unowned ancestor'):self.create()
                self.assertEqual(before,self.metadata())
                self.assertFalse(Path(self.receipt).exists())
                p.chmod(0o755)
        p = self.path('/etc/ssl/private')
        with patch.object(F.os, 'geteuid', return_value=os.geteuid()+1):
            with self.assertRaises(F.Refused):self.create()

    def test_acl_ancestor_refuses_before_mutation(self):
        with patch.object(F.os, 'listxattr', return_value=['system.posix_acl_default']):
            with self.assertRaisesRegex(F.Refused, 'ACL'): self.create()
        self.assertFalse(list(self.root.iterdir()))
        self.assertFalse(Path(self.receipt).exists())

    def legacy_current(self):
        old = {'dirs': [], 'files': [], 'symlinks': []}
        for kind, group in F.LEGACY_CURRENT_PLAN.items():
            for e in group:
                p = self.path(e['path']);p.parent.mkdir(parents=True, exist_ok=True)
                if kind == 'files':p.write_text(F.CANARY)
                else:p.symlink_to(F._link(str(self.root),e))
                old[kind].append(e['path'])
        old_path = str(Path(self.tmp.name)/'legacy.json')
        F.save(old_path,old)
        snap = str(Path(self.tmp.name)/'snapshot.json')
        result = F.snapshot_legacy(str(self.root),old_path,snap)
        return old_path,snap,result['authorization_required']

    def test_current_evidence_reconcile_preserves_evidence_and_never_adopts_dirs(self):
        old,snap,token = self.legacy_current()
        original = Path(old).read_bytes(); snapshot = Path(snap).read_bytes()
        result = F.reconcile_legacy(str(self.root),self.receipt,old,snap,token)
        self.assertEqual(len(result['removed']),22)
        self.assertEqual(Path(old).read_bytes(),original)
        self.assertEqual(Path(snap).read_bytes(),snapshot)
        self.assertFalse(Path(self.receipt).exists())
        evidence=json.loads(Path(result['evidence']).read_text())
        self.assertTrue(evidence['complete'])
        self.assertEqual(evidence['snapshot']['historical_provenance'],'NOT_ESTABLISHED')
        self.assertTrue(self.path('/etc/ssl/private').is_dir())

    def test_current_evidence_reconcile_rejects_bad_token_modified_link_and_hardlink(self):
        old,snap,token=self.legacy_current()
        before=self.metadata()
        with self.assertRaises(F.Refused):F.reconcile_legacy(str(self.root),self.receipt,old,snap,'CURRENT-EVIDENCE:'+'0'*64)
        self.assertEqual(before,self.metadata())
        p=self.path('/etc/shadow-wpcg-fixture');p.write_text('foreign')
        before=self.metadata()
        with self.assertRaises(F.Refused):F.reconcile_legacy(str(self.root),self.receipt,old,snap,token)
        self.assertEqual(before,self.metadata())
        p.write_text(F.CANARY);os.link(p,Path(self.tmp.name)/'extra-link')
        with self.assertRaises(F.Refused):F.reconcile_legacy(str(self.root),self.receipt,old,snap,token)

    def test_current_evidence_refuses_writable_canary_changed_link_and_old_receipt(self):
        old,snap,token=self.legacy_current()
        p=self.path('/etc/shadow-wpcg-fixture');p.chmod(0o666)
        with self.assertRaisesRegex(F.Refused,'writable by another identity'):
            F.current_legacy_snapshot(str(self.root),old)
        p.chmod(0o644)
        link=self.path('/var/www/wpcaregrid-production/current')
        link.unlink();link.symlink_to('releases/foreign')
        with self.assertRaises(F.Refused):F.reconcile_legacy(str(self.root),self.receipt,old,snap,token)
        link.unlink();link.symlink_to('releases/wpcg-fixture')
        Path(old).write_text(Path(old).read_text()+' ')
        with self.assertRaises(F.Refused):F.reconcile_legacy(str(self.root),self.receipt,old,snap,token)
        self.assertTrue(p.exists())

    def test_current_evidence_reconcile_rechecks_before_unlink(self):
        old,snap,token=self.legacy_current()
        original=F.verify_owned
        def changed(root,path,rec):
            if path == '/etc/shadow-wpcg-fixture':
                self.path(path).write_text('raced')
            return original(root,path,rec)
        with patch.object(F,'verify_owned',side_effect=changed), self.assertRaises(F.Refused):
            F.reconcile_legacy(str(self.root),self.receipt,old,snap,token)
        self.assertEqual(self.path('/etc/shadow-wpcg-fixture').read_text(),'raced')
        self.assertTrue(list(Path(self.receipt).parent.glob('receipt.json.reconcile-*.json')))

    def test_full_length_reads_and_writes(self):
        with tempfile.TemporaryFile() as f:
            real_write, real_read = os.write, os.read
            with patch.object(F.os,'write',side_effect=lambda fd,b:real_write(fd,b[:2])):
                F.write_full(f.fileno(),F.CANARY.encode())
            f.seek(0)
            with patch.object(F.os,'read',side_effect=lambda fd,n:real_read(fd,min(n,2))):
                self.assertEqual(F.read_full(f.fileno(),len(F.CANARY)+1),F.CANARY.encode())

    def test_foreign_collision_late_in_manifest_is_preflight_atomic(self):
        p = self.path('/var/lib/wpcaregrid/scheduler.lock');p.parent.mkdir(parents=True);p.touch()
        before = self.metadata()
        with self.assertRaises(F.Refused): self.create()
        self.assertEqual(before, self.metadata())

    def test_replacement_hardlink_symlink_refuse_without_content_read_or_mutation(self):
        initial_root, initial_receipt = self.root, self.receipt
        for variant in ('replacement','hardlink','symlink'):
            with self.subTest(variant=variant):
                self.root = initial_root/variant
                self.root.mkdir()
                self.receipt = initial_receipt + '.' + variant
                doc = self.create()
                p = self.path('/etc/shadow-wpcg-fixture')
                backup = Path(self.tmp.name)/'backup'
                p.rename(backup)
                if variant == 'replacement': p.write_text(F.CANARY)
                elif variant == 'hardlink': os.link(backup,p)
                else: p.symlink_to(backup)
                before = self.metadata()
                with patch.object(F, 'owned_open', side_effect=AssertionError('unexpected content read')):
                    with self.assertRaises(F.Refused):
                        # Validate the attacked object directly to prove identity is
                        # checked before any content is opened.
                        F.verify_owned(str(self.root), '/etc/shadow-wpcg-fixture',doc['objects']['/etc/shadow-wpcg-fixture'])
                with self.assertRaises(F.Refused): self.remove()
                self.assertEqual(before, self.metadata())
                p.unlink();backup.rename(p)
                # Renaming/linking also changes ctime: restored bytes are not
                # sufficient to recover historical identity. Keep refusal.
                with self.assertRaises(F.Refused): self.remove()

    def test_symlink_ancestor_refuses_before_mutation(self):
        outside = Path(self.tmp.name)/'outside';outside.mkdir()
        self.path('/etc').symlink_to(outside)
        with self.assertRaises(F.Refused): self.create()
        self.assertFalse(list(outside.iterdir()))

    def test_interruption_never_adopts_ambiguous_created_inode(self):
        real_save = F.save
        calls = 0
        def interrupt(receipt, doc):
            nonlocal calls
            calls += 1
            if calls == 2: raise RuntimeError('simulated power loss')
            return real_save(receipt, doc)
        with patch.object(F, 'save', interrupt), self.assertRaises(RuntimeError): self.create()
        before = self.metadata()
        with self.assertRaisesRegex(F.Refused, 'interrupted creation'): self.create()
        with self.assertRaises(F.Refused): self.remove()
        self.assertEqual(before, self.metadata())

    def test_unpinned_path_manifest_refused(self):
        fixtures = copy.deepcopy(M['fixtures']);fixtures['files'].append(dict(path='/arbitrary',mode='0644',uid=0,gid=0))
        with self.assertRaises(F.Refused): F.create(fixtures,str(self.root),self.receipt,False)
        self.assertFalse(list(self.root.iterdir()))

    def test_old_path_receipt_without_historical_proof_refused(self):
        self.create()
        Path(self.receipt).write_text(json.dumps({'dirs':[],'files':[],'symlinks':[]}))
        with self.assertRaisesRegex(F.Refused,'authenticated inode provenance'): self.create()

    def test_pinned_legacy_migration_and_only_canary_mode_repair(self):
        # A synthetic historical attestation is built while the old creator owns
        # the inode, before migration. Never generate this from a live unknown state.
        old = load('old_fixture30',OLD/'acceptance/fixtures.py')
        old_matrix = json.loads((OLD/'acceptance/matrix.json').read_text())
        for d in M['fixtures']['mkdirs']:
            self.path(d['path']).mkdir(exist_ok=True,parents=True)
        old_receipt = str(Path(self.tmp.name)/'old.json')
        old.create(old_matrix['fixtures'],str(self.root),old_receipt,False)
        old_doc = json.loads(Path(old_receipt).read_text())
        records = {}
        links = {e['path']:e for e in old_matrix['fixtures']['symlinks']}
        for key,kind in [('dirs','mkdirs'),('files','files'),('symlinks','symlinks')]:
            for p in old_doc[key]:
                records[p] = dict(kind=kind,identity=F.identity(os.lstat(self.path(p))),complete=True)
                if kind=='symlinks':records[p]['target']=old._link(str(self.root), links[p])
        proof = dict(schema=1,old_matrix_sha256=F.LEGACY_MATRIX_SHA256,old_manifest_sha256=F.LEGACY_SUMS_SHA256,
                     old_receipt_sha256=hashlib.sha256(Path(old_receipt).read_bytes()).hexdigest(),objects=records)
        proof_path = Path(self.tmp.name)/'proof.json';proof_path.write_text(json.dumps(proof));proof_path.chmod(0o600)
        proof_sha = hashlib.sha256(proof_path.read_bytes()).hexdigest()
        with self.assertRaises(F.Refused): F.migrate(M['fixtures'],str(self.root),self.receipt,old_receipt,str(proof_path),'0'*64)
        F.migrate(M['fixtures'],str(self.root),self.receipt,old_receipt,str(proof_path),proof_sha)
        before = {p:os.lstat(self.path(p)).st_ino for p in records}
        self.create()
        self.assertEqual(before,{p:os.lstat(self.path(p)).st_ino for p in records})
        self.assertEqual(stat.S_IMODE(os.lstat(self.path('/etc/ssl/private/canary.pem')).st_mode),0o644)
        self.assertTrue(Path(old_receipt).exists())

class ListenerTests(unittest.TestCase):
    def test_fixed_only_paths(self):
        self.assertEqual(L.PATHS,('/run/php/php8.5-fpm.sock','/run/php/php8.4-fpm.sock'))
        self.assertNotIn('mysql',repr(L.PATHS))

    def test_inode_teardown_does_not_remove_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = os.open(tmp,os.O_RDONLY|os.O_DIRECTORY)
            self.addCleanup(os.close,parent)
            with socket.socket(socket.AF_UNIX) as sock:
                sock.bind(tmp+'/owned.sock')
                st = os.lstat(tmp+'/owned.sock')
                os.rename(tmp+'/owned.sock',tmp+'/old.sock')
                with socket.socket(socket.AF_UNIX) as foreign:
                    foreign.bind(tmp+'/owned.sock')
                    self.assertFalse(L.teardown(parent,{'owned.sock':(st.st_dev,st.st_ino)}))
                    self.assertTrue(os.path.lexists(tmp+'/owned.sock'))
                self.assertTrue(L.teardown(parent,{'old.sock':(st.st_dev,st.st_ino)}))

    def test_start_collision_and_active_service_refuse(self):
        with patch.object(R,'fpm_gone',return_value=False), self.assertRaises(R.Hold):
            R.start_fpm(Path('/unused'),lambda _:None)
        with patch.object(R,'fpm_gone',return_value=True), patch.object(R,'command_ok',return_value=0),self.assertRaises(R.Hold):
            R.start_fpm(Path('/unused'),lambda _:None)

    def test_real_fixed_listeners_exclusive_bind_banner_and_finally(self):
        # Isolated temp dir only, with the exact two fixed basenames. No host
        # service command is executed: inactive() is replaced in the child.
        with tempfile.TemporaryDirectory() as tmp:
            parent = os.open(tmp,os.O_RDONLY|os.O_DIRECTORY)
            pid = os.fork()
            if pid == 0:
                L.inactive = lambda: None
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        L.serve(parent, 5)
                    os._exit(0)
                except BaseException: os._exit(99)
            os.close(parent)
            try:
                deadline = time.monotonic()+3
                paths = [tmp+'/'+Path(p).name for p in L.PATHS]
                while not all(os.path.lexists(p) for p in paths) and time.monotonic()<deadline:
                    time.sleep(0.01)
                for path in paths:
                    self.assertEqual(P.connect_banner(path,L.BANNER.decode()),(0,True))
                    # No unlink-before-bind: a second bind refuses and retains
                    # the original inode, even while the first is listening.
                    st = os.lstat(path)
                    with socket.socket(socket.AF_UNIX) as other, self.assertRaises(OSError): other.bind(path)
                    self.assertEqual(os.lstat(path).st_ino,st.st_ino)
                os.kill(pid,signal.SIGTERM)
                _, status = os.waitpid(pid,0)
                pid = None
                self.assertEqual(os.waitstatus_to_exitcode(status),0)
                self.assertFalse(any(os.path.lexists(p) for p in paths))
            finally:
                if pid is not None:
                    os.kill(pid,signal.SIGTERM)
                    os.waitpid(pid,0)

    def test_wrong_and_extra_banner_bytes_refuse(self):
        for banner in (b'WRONG',L.BANNER+b'extra'):
            with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as server:
                path = tmp+'/listener.sock';server.bind(path);server.listen()
                def send():
                    conn,_ = server.accept()
                    with conn:conn.sendall(banner)
                thread = threading.Thread(target=send)
                thread.start()
                try:self.assertEqual(P.connect_banner(path,L.BANNER.decode()),(0,False))
                finally:thread.join(2)

    def test_profile_finally_stops_owned_listener_after_setup_failure(self):
        unit = 'wpcg-g2-fpm-'+'a'*32+'.service'
        def fail_after_owned(evidence, on_started):
            on_started(unit)
            raise R.Hold('simulated-setup-failure')
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(R,'capture_inventory',return_value=({},'sig',0)), \
             patch.object(R,'pick_peers',return_value={}), \
             patch.object(R,'start_fpm',side_effect=fail_after_owned), \
             patch.object(R,'stop_fpm',return_value=True) as stop:
            result = R.profile_run(R.PROFILES[0],'matrix',M,None,'boot',Path(tmp))
        self.assertEqual(result['status'],'HOLD')
        self.assertEqual(result['failure_code'],'simulated-setup-failure')
        stop.assert_called_once_with(unit)

    def test_only_five_strict_results_cleanup(self):
        rows = [dict(profile=p,status='PASS',verifier_rc=0,probe_unloaded=True,sibling_cleanup_ok=True,
                     original_exec_check=True,owner_waiver=None,lower_assurance=None) for p in R.PROFILES]
        self.assertTrue(R.cleanup_is_eligible(rows,''))
        for state in ('UNPROVEN','HOLD','OWNER_NGINX_WAIVER','RELAXED_AUDIT_CANDIDATE'):
            bad=copy.deepcopy(rows);bad[0]['status']=state
            self.assertFalse(R.cleanup_is_eligible(bad,''))
        for key in ('probe_unloaded','sibling_cleanup_ok','original_exec_check'):
            bad=copy.deepcopy(rows);bad[0][key]=False
            self.assertFalse(R.cleanup_is_eligible(bad,''))
        self.assertFalse(R.cleanup_is_eligible(rows,'failure'))

if __name__=='__main__':unittest.main()
