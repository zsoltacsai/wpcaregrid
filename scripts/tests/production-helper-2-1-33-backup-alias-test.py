#!/usr/bin/env python3
"""Real approved-trigger dump regression and cross-schema adversarial controls."""
import hashlib
import importlib.util
import pathlib
import sys
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[2]
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,ROOT/path);module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module);return module
T=load('tx31_alias','scripts/deployment_transaction_v2_1_33.py')
OLD=load('tx30_alias','scripts/deployment_transaction_v2_1_30.py')
B=load('backend31_alias','scripts/deployment_backend_v2_1_33.py')
CREATE=b'CREATE TABLE `deployment_transition_fences` (`fence_key` varchar(255), PRIMARY KEY (`fence_key`));\n'
# Exact masked trigger structure observed on production (string literals retain
# their ordinary SQL quotes here). No application row data or credential bytes.
TRIGGER=b"CREATE DEFINER=`wpcg_prod_trigger`@`localhost` TRIGGER `transition_v2_requests_immutable_insert` BEFORE INSERT ON `transition_v2_requests` FOR EACH ROW BEGIN IF NOT (NEW.operation = 'x' AND EXISTS (SELECT 1 FROM deployment_transition_fences AS f WHERE f.fence_key = 'x' AND f.operation_id = NEW.operation_id AND f.generation = NEW.generation AND f.phase2b_state = 'x' AND f.phase2b_event_sequence = NEW.history_sequence AND f.phase2b_tuple_digest = NEW.target_tuple_digest)) THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'closed'; END IF; END ;;\n"
def unsafe(fragment,klass=T._BackupSQLGuard):
 g=klass();assert not g.unsafe(CREATE)
 return any(g.unsafe(line) for line in fragment.splitlines(keepends=True))
class Tests(unittest.TestCase):
 def test_measured_old_false_positive_and_successor_acceptance(self):
  self.assertTrue(unsafe(TRIGGER,OLD._BackupSQLGuard));self.assertFalse(unsafe(TRIGGER))
 def test_local_alias_multiline(self):
  self.assertFalse(unsafe(b'SELECT 1 FROM deployment_transition_fences AS f\nWHERE f.fence_key = NEW.operation;\n'))
 def test_undeclared_or_unknown_table_alias_refused(self):
  self.assertTrue(unsafe(b'SELECT f.fence_key;'))
  self.assertTrue(unsafe(b'SELECT 1 FROM unknown AS f WHERE f.fence_key=1;'))
 def test_schema_targets_calls_and_three_part_refs_still_refuse(self):
  prefix=b'SELECT 1 FROM deployment_transition_fences AS f WHERE '
  for suffix in (b'f.other.secret=1;',b'f.secret()=1;',b'EXISTS(SELECT 1 FROM f.secret);',b'EXISTS(SELECT 1 FROM `f`.`secret`);'):
   with self.subTest(suffix=suffix):self.assertTrue(unsafe(prefix+suffix))
 def test_system_and_managed_schema_aliases_cannot_override_refusal(self):
  for alias in (b'mysql',b'information_schema',b'wpcg_prod_main',b'wpcg_prod_main_restore_' + b'a'*32):
   with self.subTest(alias=alias):self.assertTrue(unsafe(b'SELECT 1 FROM deployment_transition_fences AS '+alias+b' WHERE '+alias+b'.secret=1;'))
 def test_aliases_do_not_leak_between_statements(self):
  self.assertTrue(unsafe(b'SELECT 1 FROM deployment_transition_fences AS f;\nSELECT f.secret;\n'))
 def test_alias_scope_and_declaration_order_on_one_line(self):
  self.assertTrue(unsafe(b'SELECT 1 FROM deployment_transition_fences AS f; SELECT f.secret;'))
  self.assertTrue(unsafe(b'SELECT f.fence_key FROM deployment_transition_fences AS f;'))
  self.assertFalse(unsafe(b'SELECT 1 FROM `deployment_transition_fences` AS `f` WHERE `f`.`fence_key`=1;'))
 def test_strings_comments_never_declare_aliases(self):
  for declaration in (b"SELECT 'FROM deployment_transition_fences AS f';\n",b'-- FROM deployment_transition_fences AS f\n',b'/* FROM deployment_transition_fences AS f */\n'):
   self.assertTrue(unsafe(declaration+b'SELECT f.secret;\n'))
 def test_exact_predecessor_compatibility_and_tamper_refusal(self):
  m={'helper_version':'2.1.30','helper_sha256':B._RESUME_2130_HELPER,'application_sha':B._RESUME_2130_APP,'installation_mode':'BOOTSTRAP_EMPTY_V1'}
  args={'application_sha':B._RESUME_2130_APP,'artifact_sha256':B._RESUME_2130_ARTIFACT,'helper_artifact_sha256':'a'*64}
  self.assertTrue(B._release_helper_identity(m,**args))
  for key in m:
   with self.subTest(key=key):self.assertFalse(B._release_helper_identity({**m,key:'foreign'},**args))
  for key in ('application_sha','artifact_sha256'):
   self.assertFalse(B._release_helper_identity(m,**{**args,key:'f'*len(args[key])}))
 def test_full_dump_forward_local_table_reference(self):
  import tempfile,gzip,os
  dump=b"CREATE TABLE `history` (`id` int PRIMARY KEY);\n"+TRIGGER+b"CREATE TABLE `deployment_transition_fences` (`fence_key` varchar(255) PRIMARY KEY);\n"
  with tempfile.TemporaryDirectory() as d:
   path=pathlib.Path(d)/'forward.sql.gz';path.write_bytes(gzip.compress(dump));path.chmod(0o600)
   self.assertEqual(T._verify_backup_sql(path,expected_uid=os.getuid())[0],hashlib.sha256(path.read_bytes()).hexdigest())
   path.write_bytes(gzip.compress(dump.replace(b'FROM deployment_transition_fences AS f',b'FROM foreign_schema.deployment_transition_fences AS f')))
   with self.assertRaisesRegex(T.TransactionRefused,'phase_b_backup_sql_unsafe'):T._verify_backup_sql(path,expected_uid=os.getuid())
 def test_predecessor_source_preserved(self):
  import subprocess
  for path in ('scripts/deployment_transaction_v2_1_30.py','scripts/deployment_backend_v2_1_30.py'):
   self.assertEqual((ROOT/path).read_bytes(),subprocess.check_output(['git','show','aeb9211858004e9fcff8e3dd9af9ad54f46a2740:'+path],cwd=ROOT))
if __name__=='__main__':unittest.main()
