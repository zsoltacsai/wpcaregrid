#!/usr/bin/env python3
"""Exercise the actual runner context with real Carbon, Date and Ramsey UUID."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
import tempfile
import hashlib
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('migration_context_backend',ROOT/'scripts/deployment_backend_v2_1_33.py')
B=importlib.util.module_from_spec(spec);sys.modules[spec.name]=B;spec.loader.exec_module(B)
class MigrationContextTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.php=shutil.which('php8.5') or shutil.which('php')
  cls.vendor=Path(os.environ.get('WPCG_VENDOR_AUTOLOAD',ROOT/'vendor/autoload.php'))
  if not cls.php or not cls.vendor.is_file():
   if os.environ.get('CI'):raise AssertionError('required real PHP/vendor context unavailable')
   raise unittest.SkipTest('real PHP/vendor unavailable')
 def run_context(self,seed='a'*64,clock='2026-12-03T22:00:00.123456+00:00'):
  fragment=B._MIGRATION_RUNNER_SCRIPT.split('$app["db"]->purge("mysql");',1)[1].split('$status=Illuminate\\Support\\Facades\\Artisan::call',1)[0]
  code='require $argv[1]; Illuminate\\Support\\Facades\\Date::swap(new Illuminate\\Support\\DateFactory());'+fragment+'echo json_encode([now()->format("Y-m-d H:i:s.u"), (string) Illuminate\\Support\\Str::uuid(), (string) Illuminate\\Support\\Str::uuid()]);'
  return subprocess.run([self.php,'-r',code,str(self.vendor)],capture_output=True,text=True,env={**os.environ,'WPCG_MIGRATION_CLOCK':clock,'WPCG_MIGRATION_SEED':seed},timeout=30)
 def test_rehearsal_and_target_are_byte_equal(self):
  a=self.run_context();b=self.run_context();self.assertEqual(a.returncode,0,a.stderr);self.assertEqual(b.returncode,0,b.stderr);self.assertEqual(a.stdout,b.stdout)
  value=json.loads(a.stdout);self.assertEqual(value[0],'2026-12-03 22:00:00.123456');self.assertNotEqual(value[1],value[2]);self.assertEqual(value[1][14],'5')
 def test_other_migration_seed_is_separate(self):
  a=json.loads(self.run_context().stdout);b=json.loads(self.run_context(seed='b'*64).stdout);self.assertEqual(a[0],b[0]);self.assertNotEqual(a[1:],b[1:])
 def test_missing_or_malformed_context_refuses(self):
  for seed,clock in [('', '2026-12-03T22:00:00.123456+00:00'),('a'*64,'not-a-clock')]:
   with self.subTest(seed=seed,clock=clock):self.assertNotEqual(self.run_context(seed=seed,clock=clock).returncode,0)
class ContextBoundaryTests(unittest.TestCase):
 def test_no_context_never_executes_sql(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);name='2026_12_03_000001_context_probe';path=root/'database/migrations'/f'{name}.php';path.parent.mkdir(parents=True);path.write_bytes(b'<?php // context boundary probe');path.chmod(0o644)
   profile=replace(B.STAGING_NEXT_PROFILE,test_only=True,expected_owner_uid=os.getuid())
   credential={'username':'fixture','password':'fixture'}
   policy=SimpleNamespace(credentials={'isolated':credential},restore_socket=B._TRANSACTION_MODULE.PHASE2B_RESTORE_SOCKET)
   with patch.object(B,'_ACTIVE_MIGRATION_CONTEXT',None),patch.object(B,'_run_as_php_fpm') as execute:
    with self.assertRaisesRegex(B.DeployRefused,'migration_execution_context_unbound'):
     B._execute_exact_migration(profile,root,migration={'name':name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()},database=B.DATABASE+'_rehearsal_'+'a'*32,isolated=True,operation='rehearsal',policy=policy)
    execute.assert_not_called()

if __name__=='__main__':unittest.main(verbosity=2)
