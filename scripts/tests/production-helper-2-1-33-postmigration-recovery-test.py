#!/usr/bin/env python3
"""Actual recovery state transition and orchestration ordering; no DB writes."""
import importlib.util,json,pathlib,sys,unittest,copy,stat,tempfile,os,hashlib
from types import SimpleNamespace
from unittest.mock import patch,Mock
R=pathlib.Path(__file__).resolve().parents[2]
sp=importlib.util.spec_from_file_location('b32_recovery',R/'scripts/deployment_backend_v2_1_33.py');B=importlib.util.module_from_spec(sp);sys.modules[sp.name]=B;sp.loader.exec_module(B);T=B._TRANSACTION_MODULE
TX='a'*32;NAME='2026_11_15_000001_verify_phase2b_trigger_definers';FP={k:'b'*64 for k in ('schema_sha256','ledger_sha256','data_sha256')}
def state():
 return {'schema':1,'state':'RECOVERY_REQUIRED','migration_cursor':1,'migrations':[NAME],'migration_before':None,'migration_started_at':None,'transaction_id':TX,'application_sha':B._RESUME_2130_APP,'previous_sha':B._RESUME_2130_APP,'artifact_sha256':B._RESUME_2130_ARTIFACT,'backup_sha256':'c'*64,'backup_filename':'original.sql.gz','mysql_uuid_sha256':'e'*64,'evidence':{'recovery_required':{'reason':'phase_b_backup_sql_unsafe'},'MIGRATIONS_VERIFIED':{'migration_receipt_sha256':'d'*64},'migration:'+NAME:{**FP,'receipt_sha256':'d'*64}}}
def proof():return {'schema':1,'transaction_id':TX,'target':FP,'restored':[FP,FP],'cleanup_verified':True,'backup_sha256':'c'*64,'receipt_sha256':'d'*64}
class StateTests(unittest.TestCase):
 def transition(self,s,p):
  obj=SimpleNamespace(state=s,transaction_id=TX,_persist=Mock());T.DatabaseReleaseTransaction.resume_verified_postmigration_backup_recovery(obj,p);return obj
 def test_actual_transition_preserves_original_evidence_cursor_identity(self):
  s=state();obj=self.transition(s,proof());out=obj._persist.call_args.args[0];self.assertEqual(out['state'],'MIGRATIONS_VERIFIED');self.assertEqual(out['migration_cursor'],1);self.assertEqual(out['evidence']['recovery_required'],s['evidence']['recovery_required']);self.assertIn('POSTMIGRATION_BACKUP_RECOVERY',out['evidence']);self.assertEqual(s['state'],'RECOVERY_REQUIRED')
 def test_partial_unknown_failure_or_inflight_states_never_resume(self):
  changes=[{'migration_cursor':0},{'migration_before':FP},{'migration_started_at':'now'},{'state':'DBA_HANDOFF_REQUIRED'},{'evidence':{**state()['evidence'],'recovery_required':{'reason':'other'}}}]
  for change in changes:
   with self.subTest(change=change),self.assertRaises(T.TransactionRefused):self.transition({**state(),**change},proof())
 def test_tampered_fingerprint_missing_restore_or_cleanup_refuses(self):
  for change in ({'target':{}},{'restored':[FP]},{'cleanup_verified':False},{'transaction_id':'f'*32},{'receipt_sha256':'invalid'}):
   with self.subTest(change=change),self.assertRaises(T.TransactionRefused):self.transition(state(),{**proof(),**change})
class BackendTests(unittest.TestCase):
 def run_flow(self,*,drift=False,restore_bad=False,cleanup_bad=False):
  from contextlib import ExitStack
  j=state();boot={'state':'RECOVERY_REQUIRED','failure_cause':'phase_b_backup_sql_unsafe','application_sha':B._RESUME_2130_APP,'artifact_sha256':B._RESUME_2130_ARTIFACT,'database_transaction_id':TX,'recovery_artifacts':[]};profile=SimpleNamespace(state_dir=pathlib.Path('/fixture/state'));policy=SimpleNamespace();target={**FP,'migrations':[NAME]};events=[];persist=Mock(side_effect=lambda updated:events.append('transaction-resume'));transaction=SimpleNamespace(transaction_id=TX,_validate_state=Mock(),state=j,_persist=persist,__enter__=Mock(),__exit__=Mock())
  transaction.resume_verified_postmigration_backup_recovery=lambda p:T.DatabaseReleaseTransaction.resume_verified_postmigration_backup_recovery(transaction,p)
  samples=[{**target,**({'data_sha256':'f'*64} if drift else {})},{**target,**({'data_sha256':'f'*64} if restore_bad else {})},target,target]
  with ExitStack() as stack:
   receipt_dir=pathlib.Path(stack.enter_context(tempfile.TemporaryDirectory()));profile.receipts_dir=receipt_dir;profile.expected_owner_uid=os.getuid()
   stack.enter_context(patch.object(B,'_verify_directory_chain'))
   for name in ('_verify_phase_b_fences','_verify_database_socket','_cleanup_isolated_databases_verified','_verify_isolated_database_socket'):stack.enter_context(patch.object(B,name))
   stack.enter_context(patch.object(B,'_read_regular_nofollow',return_value=json.dumps(j).encode()));stack.enter_context(patch.object(B,'DatabaseReleaseTransaction',return_value=transaction));stack.enter_context(patch.object(B,'database_fingerprint',side_effect=samples))
   backup=stack.enter_context(patch.object(B,'create_database_backup',side_effect=lambda *a,**k:(events.append('backup') or (pathlib.Path('/fixture/backup.sql.gz'),'c'*64))))
   stack.enter_context(patch.object(B,'_bootstrap_restore_recovery',side_effect=lambda *a:(events.append('two-restores') or ('restore','rehearsal'))))
   def cleanup(*a):
    events.append('cleanup')
    if cleanup_bad:raise B.DeployRefused('cleanup_failed')
   stack.enter_context(patch.object(B,'_bootstrap_cleanup_restore_definer',side_effect=cleanup));stack.enter_context(patch.object(B,'_bootstrap_checkpoint',side_effect=lambda *a,**k:events.append('bootstrap-resume')));execute=stack.enter_context(patch.object(B,'_execute_exact_migration',side_effect=AssertionError('target DDL forbidden')))
   try:B._bootstrap_recover_postmigration_backup(profile,boot,policy)
   except B.DeployRefused:
    self.assertFalse(persist.called);self.assertNotIn('bootstrap-resume',events);raise
   finally:execute.assert_not_called()
   receipts=[json.loads(path.read_bytes()) for path in receipt_dir.glob('deploy-*.json')]
   if not (drift or restore_bad or cleanup_bad):
    self.assertEqual(len(receipts),2)
    self.assertEqual({item['result'] for item in receipts},{'HISTORY_PRESERVED','RECOVERY_VERIFIED'})
    for item in receipts:
     self.assertIn('completed_at',item);self.assertEqual(item['application_sha'],B._RESUME_2130_APP)
  return events
 def test_real_orchestration_only_advances_after_both_restore_proofs_and_cleanup(self):self.assertEqual(self.run_flow(),['backup','two-restores','cleanup','transaction-resume','bootstrap-resume'])
 def test_target_drift_never_advances(self):
  with self.assertRaisesRegex(B.DeployRefused,'target_drift'):self.run_flow(drift=True)
 def test_restore_mismatch_never_advances(self):
  with self.assertRaisesRegex(B.DeployRefused,'restore_mismatch'):self.run_flow(restore_bad=True)
 def test_cleanup_failure_never_advances(self):
  with self.assertRaisesRegex(B.DeployRefused,'cleanup_failed'):self.run_flow(cleanup_bad=True)
if __name__=='__main__':unittest.main()
