#!/usr/bin/env python3
"""Direct contracts and local TLS regression tests; never contacts a production host."""
import hashlib
import gzip
import importlib.util
import json
import os
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import ExitStack
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True

def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT/'scripts'/filename)
    module = importlib.util.module_from_spec(spec);sys.modules[name] = module;spec.loader.exec_module(module)
    return module

B = load('review20_backend', 'deployment_backend_v2_1_22.py')
C = load('review20_controller', 'production_deploy_controller_2_1_22.py')
T = B._TRANSACTION_MODULE
SHA = 'a'*40

class ReviewRegressions(unittest.TestCase):
    def test_executable_migration_is_refused_in_plan_package_and_verification(self):
        path='database/migrations/2020_01_01_000001_initial.php'
        blob='b'*40
        entry={'path':path,'mode':'100755','type':'blob','sha':blob}
        with patch.object(B,'_github_json',side_effect=[{'commit':{'sha':SHA}},
                {'tree':{'sha':'c'*40}},{'truncated':False,'tree':[entry]}]):
            with self.assertRaisesRegex(B.DeployRefused,'bootstrap_migration_mode_invalid'):
                B._github_primary_tree(None,SHA)
        with patch.object(C,'_git',return_value=('100755 blob '+blob+'\t'+path+'\n').encode()):
            with self.assertRaisesRegex(C.ControllerHold,'bootstrap_migration_inventory_invalid'):
                C._bootstrap_inventory(SHA)
        with tempfile.TemporaryDirectory() as temp:
            repo=Path(temp)
            subprocess.run(['git','init','-q',str(repo)],check=True)
            (repo/path).parent.mkdir(parents=True);(repo/path).write_text('<?php')
            (repo/path).chmod(0o755)
            subprocess.run(['git','-C',str(repo),'add','.'],check=True)
            subprocess.run(['git','-C',str(repo),'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','test'],check=True)
            sha=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD']).decode().strip()
            profile=replace(B.STAGING_NEXT_PROFILE,test_only=True,test_git_repo=repo)
            branch=subprocess.check_output(['git','-C',str(repo),'branch','--show-current']).decode().strip()
            with patch.object(B,'PRIMARY_BRANCH',branch):
                with self.assertRaisesRegex(B.DeployRefused,'bootstrap_migration_mode_invalid'):
                    B._local_git_tree(profile,sha)

    def test_real_curl_preserves_actual_host_sni_and_certificate_verification(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);key=root/'key';cert=root/'cert'
            host=B.APPLICATION_HOST
            subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                '-subj','/CN='+host,'-addext','subjectAltName=DNS:'+host,
                '-keyout',str(key),'-out',str(cert)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            observed=[];snis=[]
            class Handler(BaseHTTPRequestHandler):
                def do_GET(self):
                    observed.append(self.headers['Host'])
                    self.send_response(200 if self.headers['Host']==host else 404);self.send_header('Content-Length','0');self.end_headers()
                def log_message(self,*args):pass
            server=HTTPServer(('127.0.0.1',0),Handler)
            server.handle_error=lambda *args:None
            context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.load_cert_chain(cert,key)
            context.set_servername_callback(lambda socket,name,ctx:snis.append(name))
            server.socket=context.wrap_socket(server.socket,server_side=True)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
            port=server.server_port
            run_fixed=B._run_fixed
            argv_seen=[]
            def run(argv,**kwargs):
                if argv[0]=='/usr/sbin/nginx':return b'config'
                argv_seen.append(argv)
                if '--connect-to' in argv and argv[argv.index('--connect-to')+1].endswith(':8443'):
                    actual=[arg.replace(':127.0.0.1:8443',f':127.0.0.1:{port}') for arg in argv]
                    return run_fixed(actual+['--cacert',str(cert)],**kwargs)
                return b'404'
            profile=replace(B.STAGING_NEXT_PROFILE,acceptance_urls=((f'https://{host}/up',200),))
            with patch.object(B,'_run_fixed',side_effect=run),patch.object(B,'_bootstrap_verify_nginx'):
                self.assertEqual(B._bootstrap_http_acceptance(profile,root,{}),(200,))
            self.assertEqual(observed,[host]);self.assertEqual(snis,[host])
            self.assertIn('--noproxy',argv_seen[-1]);self.assertNotIn('--insecure',argv_seen[-1])
            # The former URL actually produces the rejected authority with a port.
            old=['/usr/bin/curl','--silent','--noproxy','*','--cacert',str(cert),
                 '--connect-to',f'{host}:8443:127.0.0.1:{port}',
                 '--output','/dev/null','--write-out','%{http_code}',f'https://{host}:8443/up']
            self.assertEqual(run_fixed(old),b'404');self.assertEqual(observed[-1],host+':8443')
            # An unrelated CA is not implicitly trusted by the probe.
            untrusted=[arg for arg in old];i=untrusted.index('--cacert');del untrusted[i:i+2]
            with self.assertRaisesRegex(B.DeployRefused,'bootstrap_https_probe_failed'):
                B._bootstrap_curl(untrusted)

    def test_one_canonical_git_inventory_for_plan_package_and_candidate(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);subprocess.run(['git','init','-q',str(root)],check=True)
            path='database/migrations/2020_01_01_000001_initial.php'
            (root/path).parent.mkdir(parents=True);(root/path).write_bytes(b'<?php // real Git bytes')
            subprocess.run(['git','-C',str(root),'add','.'],check=True)
            subprocess.run(['git','-C',str(root),'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','test'],check=True)
            sha=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD']).decode().strip()
            blob=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD:'+path]).decode().strip()
            profile=replace(B.STAGING_NEXT_PROFILE,test_only=True,test_git_repo=root,expected_owner_uid=os.getuid())
            tree={path:blob}
            inventory=B._bootstrap_full_inventory(tree,lambda path,blob:B._bootstrap_git_blob(profile,blob))
            self.assertEqual(set(inventory[0]),{'name','path','git_blob_sha','sha256'})
            with self.assertRaisesRegex(T.TransactionRefused,'bootstrap_inventory_digest_requires_content'):
                T.bootstrap_inventory_digest(B._bootstrap_full_inventory(tree))
            with patch.object(C,'SOURCE_CHECKOUT',root):
                packaged=C._bootstrap_migrations(sha)
            self.assertEqual(packaged,[{'name':inventory[0]['name'],'sha256':inventory[0]['sha256']}])
            policy={'migration_inventory_sha256':B._bootstrap_json_hash(inventory)}
            manifest={'installation_mode':B._BOOTSTRAP_MODE,'application_sha':sha,'base_application_sha':sha,
                      'artifact_sha256':'b'*64,'database_migrations':packaged,
                      'migration_inventory_sha256':T.bootstrap_inventory_digest(inventory)}
            with patch.object(B,'_local_git_tree',return_value=tree),patch.object(B,'_bootstrap_load_policy',return_value=policy), \
                 patch.object(B,'_bootstrap_shared_inputs'),patch.object(B,'_verify_shared_vendor_for_lock'):
                self.assertEqual(B._bootstrap_verify_inventory(profile,root,manifest),inventory)
                with self.assertRaisesRegex(B.DeployRefused,'bootstrap_inventory_manifest_digest_mismatch'):
                    B._bootstrap_verify_inventory(profile,root,{**manifest,'migration_inventory_sha256':'f'*64})
                (root/path).write_bytes(b'<?php // drift')
                with self.assertRaisesRegex(B.DeployRefused,'bootstrap_migration_blob_mismatch'):
                    B._bootstrap_verify_inventory(profile,root,manifest)

    def test_policy_shared_inputs_and_vendor_provenance_directly(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);vendor=root/'vendor';vendor.mkdir();storage=root/'storage';storage.mkdir()
            env=root/'env';env.write_bytes(b'SYNTHETIC=true\n');env.chmod(0o640)
            (vendor/'autoload.php').write_bytes(b'<?php // synthetic')
            (vendor/'composer').mkdir();installed={'dev':False,'packages':[]}
            (vendor/'composer/installed.json').write_text(json.dumps(installed))
            (root/'composer.lock').write_text(json.dumps({'packages':[],'packages-dev':[]}))
            for name in ('framework','framework/cache','framework/cache/data','framework/sessions','framework/views','logs'):
                (storage/name).mkdir()
            for directory in [storage,*storage.rglob('*')]:directory.chmod(0o2770)
            profile=replace(B.STAGING_NEXT_PROFILE,expected_owner_uid=os.getuid(),php_fpm_uid=os.getuid(),php_fpm_gid=os.getgid(),
                shared_env_file=env,shared_vendor_dir=vendor,shared_storage_dir=storage,phase_b_policy_file=root/'phase-b.json')
            entries={p.relative_to(vendor).as_posix()+('/' if p.is_dir() else ''):
                'directory' if p.is_dir() else hashlib.sha256(p.read_bytes()).hexdigest() for p in vendor.rglob('*')}
            policy={'schema':1,'enabled':True,'mode':B._BOOTSTRAP_MODE,'application_sha':SHA,'artifact_sha256':'b'*64,
                'migration_inventory_sha256':'c'*64,'shared_env_sha256':hashlib.sha256(env.read_bytes()).hexdigest(),
                'shared_vendor_sha256':B._bootstrap_json_hash(entries),'nginx_dump_sha256':'d'*64,'local_port':8443}
            raw=json.dumps(policy).encode();(root/'bootstrap-policy.json').write_bytes(raw);(root/'bootstrap-policy.json').chmod(0o600)
            profile=replace(profile,bootstrap_policy_sha256=hashlib.sha256(raw).hexdigest())
            real_lstat=os.lstat
            # Only vendor group metadata and /tmp's ancestor ownership are synthetic.
            def metadata(path,*args,**kwargs):
                info=real_lstat(path,*args,**kwargs)
                return SimpleNamespace(**{key:0 if key=='st_gid' else getattr(info,key) for key in dir(info) if key.startswith('st_')})
            with patch.object(B,'_verify_directory_chain'):
                self.assertEqual(B._bootstrap_load_policy(profile,SHA,'b'*64),policy)
                with self.assertRaisesRegex(B.DeployRefused,'bootstrap_policy_invalid'):
                    B._bootstrap_load_policy(profile,'e'*40,'b'*64)
            B._verify_shared_vendor_for_lock(profile,root)
            # Python 3.12 pathlib uses os.stat(follow_symlinks=False), while
            # newer Python uses os.lstat. Adapt only metadata, keep validation real.
            with patch.object(B.os,'lstat',side_effect=metadata), \
                 patch.object(B,'_lstat',side_effect=lambda path, reason: metadata(path)):
                # _verify_shared_inputs needs real FPM group; mock neither its logic nor hashing.
                profile=replace(profile,php_fpm_gid=0)
                B._bootstrap_shared_inputs(profile,policy)
                env.write_bytes(b'CHANGED=true\n')
                with self.assertRaisesRegex(B.DeployRefused,'bootstrap_env_identity_mismatch'):
                    B._bootstrap_shared_inputs(profile,policy)
                env.write_bytes(b'SYNTHETIC=true\n')
                (vendor/'autoload.php').write_bytes(b'<?php // changed')
                with self.assertRaisesRegex(B.DeployRefused,'bootstrap_vendor_identity_mismatch'):
                    B._bootstrap_shared_inputs(profile,policy)
            (vendor/'composer/installed.json').write_text(json.dumps({'dev':True,'packages':[]}))
            with self.assertRaisesRegex(B.DeployRefused,'composer_provenance_invalid'):
                B._verify_shared_vendor_for_lock(profile,root)

    def test_maintenance_and_journal_failure_still_attempt_both_recovery_marks(self):
        state={'application_sha':SHA,'recovery_artifacts':[]};tx=SimpleNamespace(state={'state':'MIGRATIONS_VERIFIED'})
        from unittest.mock import Mock
        tx.mark_recovery_required=Mock(side_effect=RuntimeError('journal unavailable'))
        with patch.object(B,'_ensure_maintenance_gate_closed',side_effect=OSError('secret diagnostic')), \
             patch.object(B,'_bootstrap_checkpoint',side_effect=OSError('disk full')) as checkpoint:
            details=B._bootstrap_fail_closed(None,state,activated=True,phase_b={'transaction':tx},failure_cause='original_failure')
        self.assertEqual(checkpoint.call_args.args[2],'RECOVERY_REQUIRED');tx.mark_recovery_required.assert_called_once_with('original_failure')
        self.assertEqual(state['state'],'RECOVERY_REQUIRED');self.assertEqual(state['failure_cause'],'original_failure')
        self.assertEqual(details['maintenance_close'],'FAILED');self.assertEqual(details['database_journal'],'FAILED')
        self.assertEqual(details['bootstrap_journal'],'FAILED')

    def test_curl_failure_is_fixed_sanitized_and_separate_from_status_failure(self):
        with patch.object(B,'_run_fixed',side_effect=B.DeployRefused('runtime_probe_output_invalid')):
            with self.assertRaisesRegex(B.DeployRefused,'^bootstrap_https_probe_failed$'):B._bootstrap_curl(['curl'])
        with patch.object(B,'_run_fixed',return_value=b'200secret'):
            with self.assertRaisesRegex(B.DeployRefused,'^bootstrap_https_status_invalid$'):B._bootstrap_curl(['curl'])

    def test_nginx_flags_dual_stack_and_extra_public_listens(self):
        host=B.APPLICATION_HOST
        base=(f'# configuration file /etc/nginx/test.conf:\n'
              f'server {{ listen 443 ssl default_server; listen [::]:443 ssl ipv6only=on; server_name {host}; return 404; }}\n'
              f'server {{ listen 127.0.0.1:8443 default_server ssl; server_name {host}; root /candidate/public; '
              f'location ~ \\.php$ {{ fastcgi_pass unix:{B.EXPECTED_FPM_SOCKET}; }} }}\n').encode()
        B._bootstrap_verify_nginx(None,Path('/candidate'),{'nginx_dump_sha256':hashlib.sha256(base).hexdigest()},base)
        for extra in ('listen 80;', 'listen 9443 ssl;'):
            bad=base.replace(b'listen 443 ssl default_server;',('listen 443 ssl default_server; '+extra).encode())
            with self.assertRaisesRegex(B.DeployRefused,'bootstrap_public_route_not_closed'):
                B._bootstrap_verify_nginx(None,Path('/candidate'),{'nginx_dump_sha256':hashlib.sha256(bad).hexdigest()},bad)

    def test_dba_bootstrap_source_anchor_is_selected_application_not_previous(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as temp:
            profile=replace(B.STAGING_NEXT_PROFILE,state_dir=Path(temp))
            tx=SimpleNamespace(state={'state':'DBA_HANDOFF_REQUIRED'},transaction_id='d'*32,
                identity=SimpleNamespace(application_sha=SHA,previous_sha='e'*40),resume_dba_handoff=Mock())
            policy=SimpleNamespace(credentials={'target':{'username':'app'}})
            with patch.object(B,'_lstat',return_value=SimpleNamespace(st_mode=0o100400,st_uid=0,st_nlink=1)), \
                 patch.object(B,'_read_regular_nofollow',return_value=b'{"trigger_inventory":[]}'), \
                 patch.object(B,'database_fingerprint',return_value={k:[] if k=='migrations' else 'f'*64 for k in ('schema_sha256','ledger_sha256','data_sha256','migrations')}), \
                 patch.object(T,'database_trigger_inventory',return_value=[]), \
                 patch.object(B,'_phase2b_expected_definer',return_value='trigger@localhost'):
                self.assertTrue(B._consume_phase2b_dba_handoff(profile,tx,policy,bootstrap=True))
                self.assertEqual(tx.resume_dba_handoff.call_args.kwargs['source_sha256'],SHA)
                B._consume_phase2b_dba_handoff(profile,tx,policy,bootstrap=False)
                self.assertEqual(tx.resume_dba_handoff.call_args.kwargs['source_sha256'],'e'*40)

    def test_recorded_recovery_dump_rehashed_and_never_replaced_on_resume(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);backup=root/'recorded.sql.gz'
            backup.write_bytes(gzip.compress(b'CREATE TABLE `probe` (`id` int);\n'));backup.chmod(0o600)
            profile=SimpleNamespace(expected_owner_uid=os.getuid())
            state={'state':'TARGET_READY','recovery_artifacts':[{'path':str(backup),'sha256':'a'*64}]}
            phase={'policy':SimpleNamespace(backup_directory=root),
                   'transaction':SimpleNamespace(state={'state':'MIGRATIONS_VERIFIED'},transaction_id='d'*32)}
            with patch.object(B,'_bootstrap_checkpoint'),patch.object(B,'_verify_database_socket'), \
                 patch.object(B,'create_database_backup') as create:
                with self.assertRaisesRegex(B.DeployRefused,'bootstrap_postmutation_backup_mismatch'):
                    B._bootstrap_gate_before_publication(profile,root,{},state,phase)
                create.assert_not_called()
            state.update(recovery_artifacts=[],recovery_capture_started=True)
            with patch.object(B,'_bootstrap_checkpoint'),patch.object(B,'_verify_database_socket'), \
                 patch.object(B,'create_database_backup') as create:
                with self.assertRaisesRegex(B.DeployRefused,'bootstrap_recovery_capture_interrupted'):
                    B._bootstrap_gate_before_publication(profile,root,{},state,phase)
                create.assert_not_called()

    def test_restore_definer_lifecycle_uses_admin_and_exact_bounded_schemas(self):
        from unittest.mock import Mock
        profile=SimpleNamespace()
        policy=SimpleNamespace(restore_socket=T.PHASE2B_RESTORE_SOCKET,credentials={
            'target':{'username':'app','password':'fake'},'isolated':{'username':'restore','password':'fake'},
            'rehearsal_admin':{'username':'admin','password':'fake'}})
        state={'state':'TARGET_READY'};statements=[];present=[False,False]
        def query(policy,credential,sql,**kwargs):
            self.assertEqual(credential,policy.credentials['rehearsal_admin']);statements.append(sql)
            return b'GRANT ALL PRIVILEGES ON *.* TO admin\nGRANT SET_ANY_DEFINER ON *.* TO admin\n'
        def checkpoint(profile,state,target,**kwargs):state.update(kwargs,state=target)
        with patch.object(B,'_verify_isolated_database_socket'),patch.object(B,'_phase2b_socket_identity'), \
             patch.object(B,'_phase2b_expected_definer',return_value='trigger@localhost'), \
             patch.object(B,'_phase2b_account_present',side_effect=present), \
             patch.object(B,'_phase2b_socket_query',side_effect=query), \
             patch.object(B,'_bootstrap_checkpoint',side_effect=checkpoint), \
             patch.object(B,'restore_backup_to_isolated',return_value=('restored','rehearsal')) as restore, \
             patch.object(B,'_cleanup_isolated_databases_verified'):
            B._bootstrap_restore_recovery(profile,policy,Path('/fake'),'d'*32,state)
            self.assertEqual(restore.call_args.kwargs,{'import_credential':policy.credentials['rehearsal_admin']})
            self.assertTrue(state['restore_definer_created'])
            B._bootstrap_cleanup_restore_definer(profile,policy,'d'*32,state)
            self.assertTrue(state['restore_definer_cleanup_verified'])
        self.assertIn("CREATE USER 'trigger'@'localhost' ACCOUNT LOCK;",statements)
        self.assertIn("DROP USER 'trigger'@'localhost';",statements)
        self.assertEqual(len([s for s in statements if s.startswith('GRANT SELECT, TRIGGER ON')]),2)
        self.assertFalse(any('TO \'app\'' in s or 'SET GLOBAL' in s for s in statements))
        # A stale intent or existing definer is never adopted/dropped automatically.
        with patch.object(B,'_verify_isolated_database_socket'),patch.object(B,'_phase2b_socket_identity'), \
             patch.object(B,'_phase2b_expected_definer',return_value='trigger@localhost'), \
             patch.object(B,'_phase2b_account_present',return_value=True), \
             patch.object(B,'_phase2b_socket_query') as sql:
            with self.assertRaisesRegex(B.DeployRefused,'bootstrap_restore_definer_preexisting'):
                B._bootstrap_restore_recovery(profile,policy,Path('/fake'),'d'*32,{'state':'TARGET_READY'})
            sql.assert_not_called()

if __name__=='__main__':unittest.main(verbosity=2)
