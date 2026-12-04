#!/usr/bin/env python3
"""Real durable coordinator + backend restore seams; synthetic, no host claims."""
import contextlib, importlib.util, pathlib, sys, unittest
from unittest import mock
p=pathlib.Path(__file__).with_name('production-helper-2-1-36-dba-handoff-resume-test.py')
s=importlib.util.spec_from_file_location('handoff36',p);m=importlib.util.module_from_spec(s);sys.modules[s.name]=m;s.loader.exec_module(m)

class NoDDL(unittest.TestCase):
 def run_flow(self, tamper=None):
  h=m.HandoffHarness(self)
  with contextlib.ExitStack() as stack:
   for patch in h.patches():stack.enter_context(patch)
   stack.enter_context(mock.patch.object(m.BACKEND,"_create_maintenance_gate",return_value=(pathlib.Path("/down"),1,"9"*64)))
   flow=m.BACKEND._prepare_phase_b_database(h.profile,pathlib.Path('/release'),previous_sha=m.PREVIOUS_SHA,application_sha=m.APPLICATION_SHA,artifact_sha256=m.ARTIFACT_SHA,migrations=[])
   tx=flow['transaction']
   try:
    self.assertEqual(h.tally['backup'],1)
    self.assertEqual(tx.state['state'],'FENCES_CLOSED')
    self.assertEqual(flow['expected_after'],{})
    def observe():
     snap=h.database.fingerprint(h.policy,database=m.BACKEND.DATABASE,isolated=False)
     if tamper:snap[tamper]='e'*64
     return snap
    apply=mock.Mock(side_effect=AssertionError('no target migration allowed'))
    if tamper:
     with self.assertRaisesRegex(m.TRANSACTION.TransactionRefused,'empty_migration_database_changed'):
      tx.apply_rehearsed_migrations(expected_after={},observe=observe,apply_one=apply)
     self.assertEqual(tx.state['state'],'FENCES_CLOSED')
    else:
     tx.apply_rehearsed_migrations(expected_after={},observe=observe,apply_one=apply)
     self.assertEqual(tx.state['state'],'MIGRATIONS_VERIFIED')
     tx.apply_rehearsed_migrations(expected_after={},observe=observe,apply_one=apply)
     self.assertEqual(tx.state['migration_cursor'],0)
     with self.assertRaisesRegex(m.TRANSACTION.TransactionRefused,'empty_migration_database_changed'):
      tx.apply_rehearsed_migrations(expected_after={},observe=lambda:{'schema_sha256':'e'*64},apply_one=apply)
    apply.assert_not_called()
   finally:tx.__exit__(None,None,None)
 def test_no_ddl_still_requires_real_restore_checkpoint(self):self.run_flow()
 def test_schema_drift_refuses(self):self.run_flow('schema_sha256')
 def test_ledger_drift_refuses(self):self.run_flow('ledger_sha256')
 def test_data_drift_refuses(self):self.run_flow('data_sha256')
 def test_unreceipted_no_ddl_activation_holds_without_writing_pass(self):
  with mock.patch.object(m.BACKEND,'_create_maintenance_gate'), mock.patch.object(m.BACKEND,'_write_receipt') as writer:
   result=m.BACKEND._reconcile_unreceipted_active_release(object(),application_sha=m.APPLICATION_SHA,active_path=pathlib.Path('/release'),active_manifest={'database_scope':'unchanged','database_rehearsal_required':True},artifact_sha256=m.ARTIFACT_SHA)
   self.assertEqual(result.reason,'phase_b_unreceipted_activation_requires_recovery')
   writer.assert_not_called()
 def test_no_ddl_durable_receipt_is_not_marked_recovery_required(self):
  from types import SimpleNamespace
  tx=SimpleNamespace(state={'state':'ACCEPTANCE_VERIFIED'},transaction_id='a'*32,identity=SimpleNamespace(migrations=()),mark_recovery_required=mock.Mock())
  receipt=({'database_changed':False,'database_transaction_id':tx.transaction_id},'b'*64)
  with mock.patch.object(m.BACKEND,'_ensure_maintenance_gate_closed'),mock.patch.object(m.BACKEND,'_successful_receipt',return_value=receipt):
   m.BACKEND._stop_after_database_mutation(object(),phase_b={'transaction':tx},application_sha=m.APPLICATION_SHA,previous_sha=m.PREVIOUS_SHA,artifact_sha256=m.ARTIFACT_SHA,reason_code='test_failure')
  tx.mark_recovery_required.assert_not_called()
 def test_prejournal_failure_removes_only_new_gate(self):
  h=m.HandoffHarness(self)
  token=(pathlib.Path('/down'),1,'9'*64)
  with contextlib.ExitStack() as stack:
   for patch in h.patches():stack.enter_context(patch)
   stack.enter_context(mock.patch.object(m.BACKEND,'_create_maintenance_gate',return_value=token))
   remove=stack.enter_context(mock.patch.object(m.BACKEND,'_remove_maintenance_gate'))
   real=h.database.fingerprint
   calls=0
   def fingerprint(*args,**kwargs):
    nonlocal calls
    calls+=1
    if calls==2:raise m.BACKEND.DeployRefused('probe_refused')
    return real(*args,**kwargs)
   stack.enter_context(mock.patch.object(m.BACKEND,'database_fingerprint',side_effect=fingerprint))
   with self.assertRaisesRegex(m.BACKEND.DeployRefused,'probe_refused'):
    m.BACKEND._prepare_phase_b_database(h.profile,pathlib.Path('/release'),previous_sha=m.PREVIOUS_SHA,application_sha=m.APPLICATION_SHA,artifact_sha256=m.ARTIFACT_SHA,migrations=[])
   remove.assert_called_once_with(h.profile,token)
   self.assertEqual(list(h.profile.state_dir.glob('db-release-*')),[])
 def test_preexisting_gate_is_never_removed_on_prejournal_failure(self):
  h=m.HandoffHarness(self)
  with contextlib.ExitStack() as stack:
   for patch in h.patches():stack.enter_context(patch)
   stack.enter_context(mock.patch.object(m.BACKEND,'_create_maintenance_gate',side_effect=m.BACKEND.DeployRefused('phase_b_maintenance_gate_preexisting')))
   stack.enter_context(mock.patch.object(m.BACKEND,'_verify_maintenance_gate_closed'))
   remove=stack.enter_context(mock.patch.object(m.BACKEND,'_remove_maintenance_gate'))
   stack.enter_context(mock.patch.object(m.BACKEND,'create_database_backup',side_effect=m.BACKEND.DeployRefused('backup_refused')))
   with self.assertRaisesRegex(m.BACKEND.DeployRefused,'backup_refused'):
    m.BACKEND._prepare_phase_b_database(h.profile,pathlib.Path('/release'),previous_sha=m.PREVIOUS_SHA,application_sha=m.APPLICATION_SHA,artifact_sha256=m.ARTIFACT_SHA,migrations=[])
   remove.assert_not_called()
 def test_pre_activation_no_ddl_failure_keeps_retryable_journal(self):
  from types import SimpleNamespace
  for state in ('FENCES_CLOSED','MIGRATIONS_VERIFIED'):
   tx=SimpleNamespace(state={'state':state},identity=SimpleNamespace(migrations=()),mark_recovery_required=mock.Mock())
   with mock.patch.object(m.BACKEND,'_ensure_maintenance_gate_closed'):
    result=m.BACKEND._stop_after_database_mutation(object(),phase_b={'transaction':tx},application_sha=m.APPLICATION_SHA,previous_sha=m.PREVIOUS_SHA,artifact_sha256=m.ARTIFACT_SHA,reason_code='fingerprint_read_failed')
   tx.mark_recovery_required.assert_not_called()
   self.assertEqual(tx.state['state'],state)
 def _stop(self,state,migrations,reason='fingerprint_read_failed',activated=False):
  from types import SimpleNamespace
  tx=SimpleNamespace(state={'state':state},identity=SimpleNamespace(migrations=migrations),mark_recovery_required=mock.Mock(),transaction_id='t')
  with mock.patch.object(m.BACKEND,'_ensure_maintenance_gate_closed'):
   result=m.BACKEND._stop_after_database_mutation(object(),phase_b={'transaction':tx},application_sha=m.APPLICATION_SHA,previous_sha=m.PREVIOUS_SHA,artifact_sha256=m.ARTIFACT_SHA,reason_code=reason,activated=activated)
  return tx,result
 def test_retryable_no_ddl_has_its_own_reason_and_unmarked_journal(self):
  for state in ('FENCES_CLOSED','MIGRATIONS_VERIFIED'):
   tx,result=self._stop(state,())
   tx.mark_recovery_required.assert_not_called()
   self.assertEqual(result.reason,'phase_b_retryable')
 def test_post_activation_or_drifted_no_ddl_failure_requires_recovery(self):
  tx,result=self._stop('MIGRATIONS_VERIFIED',(),activated=True)
  tx.mark_recovery_required.assert_called_once()
  self.assertEqual(result.reason,'phase_b_recovery_required')
  for reason in ('empty_migration_database_changed','phase_b_restore_target_schema_mismatch','phase_b_restore_target_ledger_mismatch','phase_b_restore_target_data_mismatch'):
   tx,result=self._stop('MIGRATIONS_VERIFIED',(),reason=reason)
   tx.mark_recovery_required.assert_called_once()
   self.assertEqual(result.reason,'phase_b_recovery_required')
 def test_released_activated_no_ddl_requires_recovery(self):
  tx,_=self._stop('RELEASE_ACTIVATED',())
  tx.mark_recovery_required.assert_called_once()
 def test_migration_bearing_failures_stay_conservative_in_the_stop_path(self):
  for state in ('DBA_HANDOFF_REQUIRED','FENCES_CLOSED','MIGRATIONS_VERIFIED'):
   tx,result=self._stop(state,('2026_01_01_000000_x',))
   tx.mark_recovery_required.assert_called_once()
 def test_pre_apply_failure_of_a_migration_bearing_journal_does_not_enter_the_stop_path(self):
  from types import SimpleNamespace
  with_migrations={'transaction':SimpleNamespace(identity=SimpleNamespace(migrations=('x',)))}
  no_ddl={'transaction':SimpleNamespace(identity=SimpleNamespace(migrations=()))}
  self.assertFalse(m.BACKEND._phase_b_requires_stop(with_migrations,False))
  self.assertTrue(m.BACKEND._phase_b_requires_stop(with_migrations,True))
  self.assertTrue(m.BACKEND._phase_b_requires_stop(no_ddl,False))
  self.assertFalse(m.BACKEND._phase_b_requires_stop(None,False))
  self.assertTrue(m.BACKEND._phase_b_requires_stop(None,True))
if __name__=='__main__':unittest.main()
