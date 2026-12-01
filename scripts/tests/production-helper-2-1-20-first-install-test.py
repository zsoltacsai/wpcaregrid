#!/usr/bin/env python3
"""Mocked first install through real archive/staging and durable DB journals.

External MySQL, PHP, host ownership, TLS and confinement observations are mocked.
Filesystem publication, per-migration transaction logic and resume are real.
"""
import copy
import gzip
import hashlib
import importlib.util
import io
import json
import os
import sys
import tarfile
import tempfile
import unittest
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('bootstrap_pipeline20', ROOT/'scripts/deployment_backend_v2_1_20.py')
B = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = B
spec.loader.exec_module(B)
T = B._TRANSACTION_MODULE
T.PROFILE = B.PROFILE = 'production'
T.DATABASE = B.DATABASE = 'wpcg_prod_main'
SHA = 'a'*40
UUID = 'e'*64
DEFINER = 'wpcg_prod_trigger@localhost'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


class RootMetadataOS:
    """Only transaction metadata observes synthetic root ownership."""
    def __getattr__(self, key):
        return getattr(os, key)
    def _root(self, item):
        return SimpleNamespace(**{key: 0 if key == 'st_uid' else getattr(item, key)
                                  for key in dir(item) if key.startswith('st_')})
    def lstat(self, *args, **kwargs):
        return self._root(os.lstat(*args, **kwargs))
    def fstat(self, *args, **kwargs):
        return self._root(os.fstat(*args, **kwargs))


class Pipeline:
    def __init__(self, root, pair=False):
        self.root, self.stack = root, ExitStack()
        for name in ('state','receipts','releases','incoming','inbox','storage','vendor','backups'):
            (root/name).mkdir(mode=0o700 if name in {'state','receipts','incoming','backups'} else 0o755)
        (root/'storage/framework').mkdir()
        (root/'env').write_text('synthetic-only')
        self.profile = replace(B.STAGING_NEXT_PROFILE, name='production', test_only=True,
            allowed_uid=os.getuid(), expected_owner_uid=os.getuid(), transfer_uid=os.getuid(),
            php_fpm_uid=os.getuid(), php_fpm_gid=os.getgid(), build_application_bootstrap=False,
            application_link=root/'current', releases_dir=root/'releases', state_dir=root/'state',
            receipts_dir=root/'receipts', incoming_dir=root/'incoming', inbox_dir=root/'inbox',
            shared_env_file=root/'env', shared_storage_dir=root/'storage', shared_vendor_dir=root/'vendor',
            mysql_server_uuid_sha256=UUID, helper_artifact_sha256='f'*64, basic_auth_file=None, protected_acceptance_urls=(),
            phase_b_policy_file=root/'phase-b.json', phase_b_policy_sha256='b'*64,
            bootstrap_policy_sha256='c'*64, acceptance_urls=(('https://prod.invalid/up',200),))
        self.policy = SimpleNamespace(credentials={'target':{'username':'app','password':'mock'},
            'isolated':{'username':'restore','password':'mock'},'rehearsal_admin':{'username':'admin','password':'mock'}},
            restore_socket=T.PHASE2B_RESTORE_SOCKET, backup_directory=root/'backups', target_uuid_sha256=UUID)
        self.initial = '2020_01_01_000001_initial'
        self.names = [self.initial]
        if pair:
            self.names += [name for name, _ in T.PHASE2B_MIGRATIONS]
        self.names += ['2026_12_01_000001_after']
        self.files = {name:b'<?php // synthetic\n' for name in B.REQUIRED_RUNTIME_FILES}
        self.files['package-lock.json'] = b'{}'
        self.files['bootstrap/cache/.gitignore'] = b'*\n!.gitignore\n'
        self.migrations = []
        for name in self.names:
            path = 'database/migrations/'+name+'.php'
            raw = (ROOT/path).read_bytes() if pair and name in dict(T.PHASE2B_MIGRATIONS) else ('<?php // '+name).encode()
            self.files[path] = raw
            self.migrations.append({'name':name,'sha256':hashlib.sha256(raw).hexdigest()})
        self.tree = {name:hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
                     for name,raw in self.files.items()}
        inventory = B._bootstrap_full_inventory(self.tree)
        for item in inventory:
            item['sha256'] = hashlib.sha256(self.files[item['path']]).hexdigest()
        self.bp = {'migration_inventory_sha256':B._bootstrap_json_hash(inventory)}
        manifest = dict(schema=1,profile='production',application_sha=SHA,base_application_sha=SHA,
            php_minimum='8.4',database_scope='migrations',database_migrations=self.migrations,
            files_sha256=B._canonical_files_hash({k:hashlib.sha256(v).hexdigest() for k,v in self.files.items()}),
            helper_version=B.HELPER_VERSION,helper_sha256=self.profile.helper_artifact_sha256,
            helper_contract=B.HELPER_CONTRACT,frontend_build={},installation_mode=B._BOOTSTRAP_MODE)
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream,mode='w:') as archive:
            for name,raw in {**self.files,'release-manifest.json':json.dumps(manifest).encode()}.items():
                item=tarfile.TarInfo(name); item.size=len(raw); item.mode=0o644
                archive.addfile(item,io.BytesIO(raw))
        self.artifact = hashlib.sha256(stream.getvalue()).hexdigest()
        (root/'inbox'/f'{SHA}.tar').write_bytes(stream.getvalue())
        (root/'inbox'/f'{SHA}.tar').chmod(0o600)
        self.schemas = {B.DATABASE:[]}
        self.dumps, self.executions = {}, []
        self.fail_rehearsal = self.fail_target = self.partial_target = False
        self.dba_ready = False
        mocks = dict(_safe_profile=lambda *_:None, _verify_directory_chain=lambda *a,**k:None,
            _verify_php_fpm_confinement=lambda *a,**k:None,
            _bootstrap_load_policy=lambda *a:self.bp, _bootstrap_shared_inputs=lambda *a:None,
            _verify_shared_inputs=lambda *a:None, _verify_shared_vendor_for_lock=lambda *a:None,
            _verify_frontend_build=lambda *a:None, _local_git_tree=lambda *a:self.tree,
            _verify_primary_ci_and_reviews=lambda *a:None, _load_phase_b_policy=lambda *a:self.policy,
            _verify_phase_b_fences=lambda *a:'f'*64, _verify_database_socket=lambda *a:None,
            _verify_isolated_database_socket=lambda:None, _phase2b_isolated_identity=lambda *a:None,
            _phase2b_socket_identity=lambda *a:None, _policy_database_socket=lambda:B._ENVIRONMENT_MODULE.PRODUCTION_DATABASE_SOCKET,
            _run_fixed=lambda *a,**k:b'', _bootstrap_verify_nginx=lambda *a:None,
            _bootstrap_public_closed=lambda *a:None, _bootstrap_http_acceptance=self.accept,
            _verify_runtime=lambda *a,**k:{'mock':True}, _reload_php_fpm=lambda *a:None,
            _verify_generated_bootstrap_caches=lambda *a:None,
            database_fingerprint=self.fingerprint, create_database_backup=self.backup,
            restore_backup_to_isolated=self.restore, _cleanup_isolated_databases_verified=self.cleanup,
            _execute_exact_migration=self.execute, _phase2b_expected_definer=lambda *a:DEFINER,
            _begin_phase2b_rehearsal=lambda *a,**k:SimpleNamespace(credential={'username':'generated','password':'mock'},definer=DEFINER),
            _verify_phase2b_rehearsal=lambda *a:[], _finish_phase2b_rehearsal=lambda *a,**k:None,
            _write_phase2b_journal=lambda *a,**k:None, _consume_phase2b_dba_handoff=self.consume,
            _verify_backup_sql=lambda path,**k:(hashlib.sha256(path.read_bytes()).hexdigest(),path.stat().st_size))
        for key,value in mocks.items(): self.stack.enter_context(patch.object(B,key,value))
        self.stack.enter_context(patch.object(T,'os',RootMetadataOS()))
        self.stack.enter_context(patch.object(T,'bootstrap_empty_fingerprint',self.empty))
    def close(self): self.stack.close()
    def empty(self,*a,**k):
        if self.schemas[B.DATABASE]: raise T.TransactionRefused('bootstrap_target_not_empty')
        return {'kind':B._BOOTSTRAP_MODE,'prior_ledger':'ABSENT','baseline_sha256':'1'*64}
    def fingerprint(self,_policy,*,database,isolated,bootstrap=False):
        names=self.schemas[database]
        return {'schema_sha256':digest(['schema',names]),'ledger_sha256':digest(['ledger',names]),
                # Include per-file batches: combining the DBA pair changes this.
                'data_sha256':digest(list(enumerate(names,1))), 'migrations':list(names),
                'mysql_uuid_sha256':UUID if not isolated else 'd'*64}
    def backup(self,_policy,*,application_sha):
        name=f'production-{SHA}-{len(self.dumps)+1}-abcdef12.sql.gz'
        path=self.root/'backups'/name
        path.write_bytes(gzip.compress(b'-- Mocked SQL evidence only\n'));path.chmod(0o600)
        self.dumps[path]=list(self.schemas[B.DATABASE])
        return path,hashlib.sha256(path.read_bytes()).hexdigest()
    def restore(self,_policy,path,txid):
        names=(B.DATABASE+'_restore_'+txid,B.DATABASE+'_rehearsal_'+txid)
        for name in names:self.schemas[name]=list(self.dumps[path])
        return names
    def cleanup(self,_profile,_policy,txid):
        for role in ('restore','rehearsal'):self.schemas.pop(B.DATABASE+'_'+role+'_'+txid,None)
    def execute(self,_profile,_release,*,migration,database,isolated,operation,policy,credential=None,bootstrap=False):
        assert bootstrap, 'bootstrap did not disable the premature DB mutex'
        name=migration['name']
        if not isolated:assert name not in dict(T.PHASE2B_MIGRATIONS), 'target pair executed'
        self.executions.append((name,isolated,credential))
        if isolated and self.fail_rehearsal:raise B.DeployRefused('mock_rehearsal_failed')
        if not isolated and self.fail_target:
            if self.partial_target:self.schemas[database].append('ambiguous_partial_ddl')
            raise B.DeployRefused('mock_target_failed')
        self.schemas[database].append(name)
        return digest(['command',name])
    def accept(self,*args):
        # Recovery evidence and local acceptance must precede publication.
        state=json.loads((self.root/'state/bootstrap-install.json').read_text())
        assert state['recovery_artifacts']
        return (200,)
    def consume(self,_profile,tx,policy,**kwargs):
        if tx.state['state']!='DBA_HANDOFF_REQUIRED' or not self.dba_ready:return False
        cp=tx.state['evidence']['DBA_HANDOFF_REQUIRED']
        before={**cp['before'],'migrations':cp['ledger_before']}
        checkpoints=[]
        for index,(name,sha) in enumerate(T.PHASE2B_MIGRATIONS):
            self.schemas[B.DATABASE].append(name)
            observed=self.fingerprint(policy,database=B.DATABASE,isolated=False)
            checkpoints.append(dict(name=name,sha256=sha,**{k:observed[k] for k in ('schema_sha256','ledger_sha256','data_sha256','migrations')}))
        observed=self.fingerprint(policy,database=B.DATABASE,isolated=False)
        after={k:observed[k] for k in ('schema_sha256','ledger_sha256','data_sha256','migrations')}
        inventory=[{'name':f't{i}','definer':DEFINER,'valid':True} for i in range(6)]
        receipt=dict(schema=1,transaction_id=tx.transaction_id,application_sha=SHA,artifact_sha256=self.artifact,
            source_sha256=SHA,target_uuid_sha256=UUID,database=B.DATABASE,
            mysql={'log_bin':True,'binlog_format':'ROW','trust_function_creators':'OFF'},
            migration_files=[{'name':n+'.php','sha256':d} for n,d in T.PHASE2B_MIGRATIONS],
            migration_checkpoints=checkpoints,before=before,after=after,trigger_inventory=inventory,
            dba={'approved_definer':DEFINER,'temporary_super_revoked':True,'elevated_sessions_terminated':True,
                 'global_privileges_only_usage':True,'account_locked':True,'definer_durable':True,'schema_grants_minimized':True})
        receipt['receipt_sha256']=T._dba_receipt_hash(receipt)
        tx.resume_dba_handoff(receipt=receipt,observed=observed,trigger_inventory=inventory,
            source_sha256=SHA,expected_definer=DEFINER,expected_target_username='app')
        return True
    def deploy(self):
        return B.deploy_release(self.profile,invoking_uid=os.getuid(),application_sha=SHA,
                                artifact_sha256=self.artifact,bootstrap=True)


class FirstInstallTests(unittest.TestCase):
    def pipeline(self,pair=False):
        temporary=tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        harness=Pipeline(Path(temporary.name),pair);self.addCleanup(harness.close)
        return harness
    def test_full_archive_first_install_success_and_durable_noop(self):
        p=self.pipeline(); result=p.deploy()
        self.assertEqual(result.status,'PASS',result)
        self.assertEqual(p.schemas[B.DATABASE],p.names)
        self.assertEqual(Path(os.readlink(p.profile.application_link)),p.profile.releases_dir/SHA)
        state=json.loads((p.root/'state/bootstrap-install.json').read_text())
        self.assertEqual(state['state'],'COMPLETE');self.assertIsNone(state['preexisting_backup'])
        self.assertTrue(state['recovery_artifacts'])
        receipt=json.loads(Path(result.receipt_path).read_text())
        self.assertIsNone(receipt['previous_sha']);self.assertEqual(receipt['public_route'],'CLOSED')
        self.assertEqual(p.deploy().status,'NO_OP')
    def test_rehearsal_failure_never_mutates_target_or_current(self):
        p=self.pipeline();p.fail_rehearsal=True;result=p.deploy()
        self.assertEqual(result.status,'HOLD',result)
        self.assertEqual(p.schemas[B.DATABASE],[])
        self.assertFalse(os.path.lexists(p.profile.application_link))
    def test_safe_target_failure_resumes_same_durable_transaction(self):
        p=self.pipeline();p.fail_target=True;result=p.deploy()
        self.assertEqual(result.status,'HOLD',result)
        journals=list((p.root/'state').glob('db-release-*.json'))
        self.assertEqual(len(journals),1)
        self.assertEqual(json.loads(journals[0].read_text())['state'],'FENCES_CLOSED')
        p.fail_target=False;result=p.deploy()
        self.assertEqual(result.status,'PASS',result)
        self.assertEqual(len(list((p.root/'state').glob('db-release-*.json'))),1)
    def test_partial_target_failure_requires_manual_recovery(self):
        p=self.pipeline();p.fail_target=p.partial_target=True;result=p.deploy()
        self.assertEqual(result.status,'HOLD',result)
        journal=next((p.root/'state').glob('db-release-*.json'))
        self.assertEqual(json.loads(journal.read_text())['state'],'RECOVERY_REQUIRED')
        self.assertFalse(os.path.lexists(p.profile.application_link))
        p.fail_target=False;self.assertEqual(p.deploy().status,'HOLD')
    def test_exact_pair_pauses_and_root_receipt_resumes_before_remaining_migration(self):
        p=self.pipeline(pair=True);result=p.deploy()
        self.assertEqual(result.reason,'phase2b_dba_handoff_required',result)
        self.assertEqual(p.schemas[B.DATABASE],[p.initial])
        self.assertFalse(os.path.lexists(p.profile.application_link))
        p.dba_ready=True;result=p.deploy()
        self.assertEqual(result.status,'PASS',result)
        self.assertEqual(p.schemas[B.DATABASE],p.names)
        self.assertFalse(any(not isolated and name in dict(T.PHASE2B_MIGRATIONS)
                             for name,isolated,_ in p.executions))


class AdmissionAndTransportTests(unittest.TestCase):
    def test_disabled_default_cannot_start_bootstrap(self):
        profile=replace(B.STAGING_NEXT_PROFILE,phase_b_policy_file=Path('/policy'),bootstrap_policy_sha256=None)
        with self.assertRaisesRegex(B.DeployRefused,'bootstrap_disabled_or_unpinned'):
            B._bootstrap_load_policy(profile,SHA,'b'*64)

    def test_inventory_sha256_and_blob_both_checked(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p=Pipeline(root);self.addCleanup(p.close)
            result=p.deploy();self.assertEqual(result.status,'PASS',result)
            candidate=p.profile.releases_dir/SHA
            manifest=json.loads((candidate/'release-manifest.json').read_text())
            target=candidate/'database/migrations'/f'{p.initial}.php'
            target.write_bytes(b'<?php // substituted bytes')
            with self.assertRaisesRegex(B.DeployRefused,'bootstrap_migration_blob_mismatch'):
                B._bootstrap_verify_inventory(p.profile,candidate,manifest)

    def test_bootstrap_runner_disables_database_cache_mutex_without_file_cache(self):
        script=B._MIGRATION_RUNNER_SCRIPT
        self.assertIn('"--isolated"=>getenv("WPCG_BOOTSTRAP_LOCKED") !== "1"',script)
        self.assertNotIn('CACHE_STORE',script)
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);name='2020_01_01_000001_initial'
            directory=root/'database/migrations';directory.mkdir(parents=True)
            raw=b'<?php // initial';(directory/(name+'.php')).write_bytes(raw)
            profile=replace(B.STAGING_NEXT_PROFILE,test_only=True,expected_owner_uid=os.getuid())
            policy=SimpleNamespace(credentials={'target':{'username':'app','password':'mock'}})
            with patch.object(B,'_run_as_php_fpm',return_value=b'{"exit_code":0}') as run:
                B._execute_exact_migration(profile,root,migration={'name':name,'sha256':hashlib.sha256(raw).hexdigest()},
                    database=B.DATABASE,isolated=False,operation='target',policy=policy,bootstrap=True)
            self.assertEqual(run.call_args.kwargs['extra_env']['WPCG_BOOTSTRAP_LOCKED'],'1')

    def test_ledger_absence_is_a_separate_observed_domain_no_missing_table_query(self):
        policy=SimpleNamespace(target_uuid_sha256=hashlib.sha256(b'uuid').hexdigest())
        calls=[]
        def query(_policy,*,sql,**kwargs):
            calls.append(sql)
            if sql=='SELECT VERSION(),@@server_uuid,DATABASE()':return f'8.4.11\tuuid\t{B.DATABASE}\n'.encode()
            if sql.startswith('SELECT COUNT(*) FROM information_schema.TABLES'):return b'0\n'
            return b''
        with patch.object(T,'_mysql_query',side_effect=query),patch.object(T,'_database_data_fingerprint',return_value=(hashlib.sha256(b'').hexdigest(),0)):
            value=T.database_fingerprint(policy,database=B.DATABASE,isolated=False,bootstrap=True)
        self.assertNotIn('SELECT migration FROM migrations ORDER BY migration',calls)
        self.assertEqual(value['migrations'],())
        self.assertNotEqual(value['ledger_sha256'],hashlib.sha256(b'').hexdigest())

    def test_tls_host_sni_and_peer_are_pinned_public_404_is_required(self):
        profile=replace(B.STAGING_NEXT_PROFILE,acceptance_urls=((f'https://{B.APPLICATION_HOST}/up',200),))
        with patch.object(B,'_bootstrap_verify_nginx'),patch.object(B,'_run_fixed',side_effect=[b'config',b'404',b'200']) as run:
            self.assertEqual(B._bootstrap_http_acceptance(profile,Path('/candidate'),{}),(200,))
        argv=run.call_args.args[0]
        self.assertIn(f'{B.APPLICATION_HOST}:8443:127.0.0.1',argv)
        self.assertIn(f'https://{B.APPLICATION_HOST}:8443/up',argv)
        self.assertNotIn('--insecure',argv);self.assertNotIn('--location',argv)
        with patch.object(B,'_bootstrap_verify_nginx'),patch.object(B,'_run_fixed',side_effect=[b'config',b'200']):
            with self.assertRaisesRegex(B.DeployRefused,'bootstrap_public_route_not_closed'):
                B._bootstrap_http_acceptance(profile,Path('/candidate'),{})

    def test_exact_cleaned_fixture_admitted_drift_and_real_release_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);releases=root/'releases';releases.mkdir()
            fixture=releases/'wpcg-fixture';fixture.mkdir(mode=0o755)
            for name in ('public','bootstrap','bootstrap/cache','config'):
                (fixture/name).mkdir(mode=0o755)
            os.symlink('releases/wpcg-fixture',root/'current')
            profile=replace(B.STAGING_NEXT_PROFILE,releases_dir=releases,application_link=root/'current',expected_owner_uid=0)
            class FixtureMetadata(RootMetadataOS):
                def _root(self,item):
                    value=super()._root(item);value.st_gid=0;return value
            with patch.object(B,'os',FixtureMetadata()),patch.object(B,'_lstat',side_effect=lambda path,reason:FixtureMetadata().lstat(path)),patch.object(B,'_verify_directory_chain'):
                self.assertEqual(B._bootstrap_fixture(profile)['kind'],'STRICT_CLEANED_FIXTURE_V1')
                (fixture/'public/index.php').write_bytes(b'<?php // residual code')
                with self.assertRaisesRegex(B.DeployRefused,'bootstrap_fixture_inventory_mismatch'):
                    B._bootstrap_fixture(profile)
                (fixture/'public/index.php').unlink()
                (root/'current').unlink();os.symlink('releases/'+'b'*40,root/'current')
                with self.assertRaisesRegex(B.DeployRefused,'bootstrap_fixture_pointer_invalid'):
                    B._bootstrap_fixture(profile)

    def test_nginx_gate_requires_closed_public_and_only_loopback_candidate(self):
        profile=B.STAGING_NEXT_PROFILE;candidate=Path('/candidate')
        text=(f'# configuration file /etc/nginx/sites-enabled/production:\n'
              f'server {{ listen 443 ssl; server_name {B.APPLICATION_HOST}; return 404; }}\n'
              f'server {{ listen 127.0.0.1:8443 ssl; server_name {B.APPLICATION_HOST}; root /candidate/public; '
              f'location ~ \\.php$ {{ fastcgi_pass unix:{B.EXPECTED_FPM_SOCKET}; }} }}\n').encode()
        B._bootstrap_verify_nginx(profile,candidate,{'nginx_dump_sha256':hashlib.sha256(text).hexdigest()},text)
        for bad in (text.replace(b'return 404;',b'return 200;'),
                    text.replace(b'127.0.0.1:8443',b'0.0.0.0:8443'),
                    text.replace(b'root /candidate/public;',b'root /other/public;')):
            with self.assertRaises(B.DeployRefused):
                B._bootstrap_verify_nginx(profile,candidate,{'nginx_dump_sha256':hashlib.sha256(bad).hexdigest()},bad)

    def test_local_acceptance_failure_preserves_fixture_and_requires_recovery(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Pipeline(Path(temp));self.addCleanup(p.close)
            with patch.object(B,'_bootstrap_http_acceptance',side_effect=B.DeployRefused('mock_http_rejected')):
                result=p.deploy()
            self.assertEqual(result.status,'HOLD',result)
            self.assertFalse(os.path.lexists(p.profile.application_link))
            state=json.loads((p.root/'state/bootstrap-install.json').read_text())
            self.assertEqual(state['state'],'RECOVERY_REQUIRED')
            self.assertTrue(state['recovery_artifacts'][0]['restore_verified'])

    def test_preflight_validates_admin_before_backup_or_restore(self):
        policy=SimpleNamespace(credentials={'target':{'username':'app'},'rehearsal_admin':{'username':'admin'}},
                               restore_socket=T.PHASE2B_RESTORE_SOCKET)
        profile=SimpleNamespace()
        migrations=[{'name':'2020_01_01_000001_initial','sha256':'a'*64}]
        with patch.object(B,'_load_phase_b_policy',return_value=policy),patch.object(B,'_verify_phase_b_fences'), \
             patch.object(B,'_verify_isolated_database_socket'),patch.object(B,'_phase2b_isolated_identity'), \
             patch.object(B,'_phase2b_socket_identity',side_effect=B.DeployRefused('admin_identity_bad')), \
             patch.object(B,'create_database_backup') as backup,patch.object(B,'restore_backup_to_isolated') as restore:
            with self.assertRaisesRegex(B.DeployRefused,'admin_identity_bad'):
                B._prepare_phase_b_database(profile,Path('/candidate'),previous_sha=SHA,application_sha=SHA,
                    artifact_sha256='b'*64,migrations=migrations,bootstrap=True)
            backup.assert_not_called();restore.assert_not_called()


if __name__=='__main__':unittest.main(verbosity=2)
