#!/usr/bin/env python3
"""Disposable CI MySQL 8.4 foreign-definer dump/restore lifecycle proof.

Uses only WPCG_PHASE2B_MYSQL_* CI service settings. Transport adapters select
that throwaway TCP service; account lifecycle, SQL validation, gzip import and
cleanup are the helper's actual implementations. No production socket is used.
"""
import gzip
import hashlib
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.dont_write_bytecode=True
spec=importlib.util.spec_from_file_location('mysql_restore20',ROOT/'scripts/deployment_backend_v2_1_21.py')
B=importlib.util.module_from_spec(spec);sys.modules[spec.name]=B;spec.loader.exec_module(B)
T=B._TRANSACTION_MODULE

class MySQLRecoveryRestore(unittest.TestCase):
    def test_foreign_definer_restore_and_cleanup_without_app_elevation(self):
        password=os.environ.get('WPCG_PHASE2B_MYSQL_ROOT_PASSWORD')
        if not password:
            if os.environ.get('CI'):self.fail('required disposable CI MySQL service not configured')
            self.skipTest('disposable CI MySQL service not configured')
        host=os.environ.get('WPCG_PHASE2B_MYSQL_HOST','127.0.0.1')
        port=os.environ.get('WPCG_PHASE2B_MYSQL_PORT','3308')
        self.assertEqual(host,'127.0.0.1')
        # GRANT database patterns include escaped underscores within MySQL's
        # 64-character limit; reserve space for role and transaction identity.
        prefix='wr20_'+os.urandom(5).hex();source=prefix+'_source';user=prefix+'_definer'
        app=prefix+'_app';txid=os.urandom(16).hex()
        env={**os.environ,'MYSQL_PWD':password}
        base=['--protocol=TCP','--host='+host,'--port='+port,'--user=root']
        def sql(statement,database=None):
            args=['/usr/bin/mysql',*base,'--batch','--skip-column-names','--raw']
            if database:args+=['--database='+database]
            result=subprocess.run(args,input=statement.encode(),env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60)
            if result.returncode:
                code = re.search(rb'ERROR ([0-9]+) \(([A-Z0-9]+)\)', result.stderr)
                detail = code.group(1).decode()+"/"+code.group(2).decode() if code else "unclassified"
                raise AssertionError('disposable MySQL SQL operation failed: '+detail)
            return result.stdout
        self.assertEqual(sql('SELECT @@GLOBAL.log_bin,@@GLOBAL.log_bin_trust_function_creators;').strip(),b'1\t0')
        self.assertTrue(sql('SELECT VERSION();').startswith(b'8.4.'))
        state={'state':'TARGET_READY'}
        with tempfile.TemporaryDirectory() as temp,ExitStack() as stack:
            root=Path(temp);root.chmod(0o700)
            profile=SimpleNamespace(state_dir=root,expected_owner_uid=os.getuid())
            admin={'username':'root','password':password}
            policy=SimpleNamespace(restore_socket=T.PHASE2B_RESTORE_SOCKET,credentials={
                'rehearsal_admin':admin,'target':{'username':app,'password':'unused'},
                'isolated':{'username':prefix+'_isolated','password':'unused'}})
            names=[prefix+'_'+role+'_'+txid for role in ('restore','rehearsal')]
            for name in names:
                self.assertLessEqual(len(name.replace('_', '\\_')), 64)
            def query(policy,credential,statement,**kwargs):
                self.assertEqual(credential,admin);return sql(statement)
            def defaults(credential,socket):
                self.assertEqual(credential,admin);self.assertEqual(socket,T.PHASE2B_RESTORE_SOCKET)
                fd=os.memfd_create('synthetic-ci-mysql',0)
                # MySQL ignores world-writable option files, including memfd.
                os.fchmod(fd,0o600)
                self.assertEqual(os.fstat(fd).st_mode & 0o777, 0o600)
                os.write(fd,('[client]\nprotocol=TCP\nhost='+host+'\nport='+port+'\nuser=root\npassword='+password+'\n').encode())
                os.lseek(fd,0,os.SEEK_SET);return fd,'/proc/self/fd/'+str(fd)
            def cleanup(profile,policy,transaction_id):
                self.assertEqual(transaction_id,txid)
                for name in names:sql('DROP DATABASE IF EXISTS `'+name+'`;')
            verify=T._verify_backup_sql
            real_popen = subprocess.Popen
            def observed_popen(args, **kwargs):
                if args[0] != '/usr/bin/mysql' or not any(
                        arg.startswith('--defaults-file=') for arg in args[1:]):
                    return real_popen(args, **kwargs)
                # Preserve the actual import; capture only a bounded error code.
                diagnostic = tempfile.TemporaryFile()
                kwargs['stderr'] = diagnostic
                child = real_popen(args, **kwargs)
                real_wait = child.wait
                def wait(*args, **kwargs):
                    status = real_wait(*args, **kwargs)
                    if status:
                        diagnostic.seek(0)
                        raw = diagnostic.read(8192)
                        code = re.search(rb'ERROR ([0-9]+) \(([A-Z0-9]+)\)', raw)
                        detail = code.group(1).decode()+"/"+code.group(2).decode() if code else "unclassified"
                        raise AssertionError('disposable MySQL import failed: '+detail)
                    return status
                child.wait = wait
                return child
            stack.enter_context(patch.object(T.subprocess, 'Popen', side_effect=observed_popen))
            stack.enter_context(patch.object(B,'DATABASE',prefix));stack.enter_context(patch.object(T,'DATABASE',prefix))
            stack.enter_context(patch.object(B,'_verify_directory_chain'))
            stack.enter_context(patch.object(B,'_verify_isolated_database_socket'))
            # Socket/UUID contract has separate tests; CI TCP adapter is explicit.
            stack.enter_context(patch.object(B,'_phase2b_socket_identity'))
            stack.enter_context(patch.object(B,'_phase2b_expected_definer',return_value=user+'@localhost'))
            stack.enter_context(patch.object(B,'_phase2b_socket_query',side_effect=query))
            stack.enter_context(patch.object(T,'_mysql_socket_query',side_effect=lambda credential,socket,statement,**kwargs:sql(statement)))
            stack.enter_context(patch.object(T,'_mysql_socket_defaults',side_effect=defaults))
            stack.enter_context(patch.object(T,'_verify_backup_sql',side_effect=lambda path:verify(path,expected_uid=os.getuid())))
            stack.enter_context(patch.object(B,'_cleanup_isolated_databases_verified',side_effect=cleanup))
            try:
                sql('CREATE DATABASE `'+source+'`; CREATE TABLE `'+source+'`.`probe` (id INT PRIMARY KEY); '
                    "CREATE USER '"+user+"'@'localhost' ACCOUNT LOCK; "
                    "CREATE USER '"+app+"'@'%' IDENTIFIED BY 'disposable-ci-only'; "
                    "CREATE DEFINER='"+user+"'@'localhost' TRIGGER `"+source+"`.`probe_block` BEFORE INSERT ON `"+source+"`.`probe` "
                    "FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='restore_trigger_proof';")
                grants_before=sql("SHOW GRANTS FOR '"+app+"'@'%';")
                result=subprocess.run(['/usr/bin/mysqldump',*base,'--set-gtid-purged=OFF','--no-tablespaces',
                    '--single-transaction','--routines','--events','--triggers',source],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60)
                self.assertEqual(result.returncode,0,'disposable dump failed')
                backup=root/'actual.sql.gz';backup.write_bytes(gzip.compress(result.stdout));backup.chmod(0o600)
                verify(backup,expected_uid=os.getuid())
                sql('DROP DATABASE `'+source+'`; DROP USER \''+user+"'@'localhost';")
                restored=B._bootstrap_restore_recovery(profile,policy,backup,txid,state)
                self.assertEqual(list(restored),names)
                self.assertEqual(sql("SELECT account_locked FROM mysql.user WHERE User='"+user+"' AND Host='localhost';").strip(),b'Y')
                for name in names:
                    self.assertEqual(sql('SELECT DEFINER FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=\''+name+"';").strip(),(user+'@localhost').encode())
                    # Insertion reaches the restored foreign-definer trigger, not 1449/1142.
                    result=subprocess.run(['/usr/bin/mysql',*base,'--database='+name],input=b'INSERT INTO probe VALUES (1);',env=env,
                        stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
                    self.assertNotEqual(result.returncode,0);self.assertIn(b'1644',result.stderr);self.assertIn(b'restore_trigger_proof',result.stderr)
                self.assertEqual(sql("SHOW GRANTS FOR '"+app+"'@'%';"),grants_before)
                self.assertEqual(sql('SELECT @@GLOBAL.log_bin,@@GLOBAL.log_bin_trust_function_creators;').strip(),b'1\t0')
                B._bootstrap_cleanup_restore_definer(profile,policy,txid,state)
                self.assertTrue(state['restore_definer_cleanup_verified'])
                self.assertFalse(B._phase2b_account_present(policy,user,'localhost'))
            finally:
                for name in [source,*names]:sql('DROP DATABASE IF EXISTS `'+name+'`;')
                sql("DROP USER IF EXISTS '"+user+"'@'localhost'; DROP USER IF EXISTS '"+app+"'@'%';")

if __name__=='__main__':unittest.main(verbosity=2)
