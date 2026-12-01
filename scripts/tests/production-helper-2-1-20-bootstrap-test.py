#!/usr/bin/env python3
"""First-install admission integration and negatives; no host or secret access."""
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True

def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / filename)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

B = load('bootstrap20_backend', 'deployment_backend_v2_1_20.py')
T = B._TRANSACTION_MODULE
T.PROFILE = B.PROFILE = 'production'
T.DATABASE = B.DATABASE = 'wpcg_prod_main'
E = load('bootstrap20_entry', 'wpcaregrid-deploy-production-priv-2_1_20.py')
C = load('bootstrap20_controller', 'production_deploy_controller_2_1_20.py')
SHA = 'a' * 40
UUID = 'dedicated-g1'
SOCKET = '/run/mysqld/wpcaregrid-production.sock'
GRANTS = b'GRANT SELECT, SHOW_ROUTINE, TRIGGER, EVENT ON *.* TO `inspector`@`localhost`\n'


def policy():
    return T.DatabaseExecutionPolicy(
        target_uuid_sha256=hashlib.sha256(UUID.encode()).hexdigest(),
        isolated_uuid_sha256='b' * 64, backup_directory=Path('/backup'),
        credentials_file=Path('/credentials'), credentials_sha256='c' * 64,
        target_host='127.0.0.1', target_port=3308, restore_host='127.0.0.1', restore_port=3309,
        maintenance_file=Path('/down'), worker_programs=(), scheduler_unit='scheduler',
        worker_disabled_marker=Path('/workers'), scheduler_paused_marker=Path('/scheduler'),
        credentials={'target': {'username': 'app', 'password': 'synthetic'},
                     'bootstrap_verifier': {'username': 'inspector', 'password': 'synthetic'}})


def query(credential, socket, sql, **kwargs):
    assert socket == SOCKET
    assert kwargs['database'] == T.DATABASE
    if sql == 'SHOW GRANTS':
        return GRANTS
    if sql.startswith('SELECT VERSION()'):
        return f'8.4.11\t{UUID}\t{T.DATABASE}\t{credential["username"]}@localhost\t3308\n'.encode()
    assert sql in T.BOOTSTRAP_EMPTY_QUERIES, sql
    return b'0\n'


class EmptyTargetTests(unittest.TestCase):
    def test_empty_baseline_has_no_fabricated_upgrade_digests_or_ledger(self):
        with patch.object(T, '_mysql_socket_query', side_effect=query) as sql:
            baseline = T.bootstrap_empty_fingerprint(policy(), socket_path=SOCKET)
        self.assertEqual(sql.call_count, 11)
        self.assertEqual(baseline['kind'], 'BOOTSTRAP_EMPTY_V1')
        self.assertEqual(baseline['prior_ledger'], 'ABSENT')
        self.assertNotIn('ledger_sha256', baseline)
        self.assertNotIn('data_sha256', baseline)
        self.assertNotIn('migrations', baseline)

    def test_every_object_type_and_either_observer_refuses_nonempty(self):
        for observer in ('app', 'inspector'):
            for object_query in T.BOOTSTRAP_EMPTY_QUERIES:
                with self.subTest(observer=observer, sql=object_query):
                    def nonempty(credential, socket, sql, **kwargs):
                        if credential['username'] == observer and sql == object_query:
                            return b'1\n'
                        return query(credential, socket, sql, **kwargs)
                    with patch.object(T, '_mysql_socket_query', side_effect=nonempty):
                        with self.assertRaisesRegex(T.TransactionRefused, 'bootstrap_target_not_empty'):
                            T.bootstrap_empty_fingerprint(policy(), socket_path=SOCKET)

    def test_partial_revokes_cannot_hide_schema_objects(self):
        with patch.object(T, '_mysql_socket_query', return_value=GRANTS + b'REVOKE SELECT ON `wpcg_prod_main`.* FROM `inspector`@`localhost`\n'):
            with self.assertRaisesRegex(T.TransactionRefused, 'partial_revokes_unsupported'):
                T.bootstrap_empty_fingerprint(policy(), socket_path=SOCKET)

    def test_other_database_or_endpoint_refuses_before_query(self):
        with patch.object(T, '_mysql_socket_query') as sql:
            for bad in (replace(policy(), target_port=3306), replace(policy(), target_host='remote')):
                with self.assertRaisesRegex(T.TransactionRefused, 'scope_invalid'):
                    T.bootstrap_empty_fingerprint(bad, socket_path=SOCKET)
            with patch.object(T, 'DATABASE', 'wpcg_staging_next'):
                with self.assertRaisesRegex(T.TransactionRefused, 'scope_invalid'):
                    T.bootstrap_empty_fingerprint(policy(), socket_path=SOCKET)
            sql.assert_not_called()

    def test_missing_independent_identity_wrong_socket_uuid_or_visibility_refuse(self):
        bad = replace(policy(), credentials={'target': policy().credentials['target']})
        with self.assertRaisesRegex(T.TransactionRefused, 'independent_verifier'):
            T.bootstrap_empty_fingerprint(bad, socket_path=SOCKET)
        with self.assertRaisesRegex(T.TransactionRefused, 'socket_invalid'):
            T.bootstrap_empty_fingerprint(policy(), socket_path='/run/mysqld/mysqld.sock')
        with patch.object(T, '_mysql_socket_query', side_effect=query):
            with self.assertRaisesRegex(T.TransactionRefused, 'identity_mismatch'):
                T.bootstrap_empty_fingerprint(replace(policy(), target_uuid_sha256='d' * 64), socket_path=SOCKET)
        with patch.object(T, '_mysql_socket_query', return_value=b'GRANT USAGE ON *.* TO `inspector`@`localhost`\n'):
            with self.assertRaisesRegex(T.TransactionRefused, 'visibility_unproven'):
                T.bootstrap_empty_fingerprint(policy(), socket_path=SOCKET)


class BootstrapPlanTests(unittest.TestCase):
    def test_explicit_operation_and_controller_skip_upgrade_preflight(self):
        self.assertEqual(E._parse_operation(['bootstrap-plan', SHA]), ('bootstrap-plan', SHA, None))
        for args in (['bootstrap'], ['bootstrap-plan'], ['bootstrap-plan', SHA, SHA]):
            with self.assertRaises(E.Refused):
                E._parse_operation(args)
        with patch.object(C, '_require_root_console'), patch.object(C, '_helper', return_value={'result':'HOLD'}) as helper:
            C.bootstrap_plan(SHA)
        helper.assert_called_once_with('bootstrap-plan', SHA)

    def test_full_inventory_is_sorted_bounded_and_not_a_delta(self):
        tree = {'database/migrations/2026_01_01_000001_one.php': 'a'*40,
                'database/migrations/2020_01_01_000001_old.php': 'b'*40,
                'app/code.php': 'c'*40}
        inventory = B._bootstrap_full_inventory(tree)
        self.assertEqual(len(inventory), 2)
        self.assertEqual(inventory[0]['name'], '2020_01_01_000001_old')
        for bad in ({}, {'database/migrations/weird.php': 'a'*40},
                    {'database/migrations/2020_01_01_000001_old.php': 'wrong'}):
            with self.assertRaises(B.DeployRefused):
                B._bootstrap_full_inventory(bad)

    def test_mocked_first_install_writes_only_hold_planning_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ('state', 'receipts', 'releases'):
                (root/name).mkdir(mode=0o700)
            profile = replace(B.STAGING_NEXT_PROFILE, name='production', test_only=True,
                allowed_uid=os.getuid(), expected_owner_uid=os.getuid(), transfer_uid=os.getuid(),
                application_link=root/'current', releases_dir=root/'releases', state_dir=root/'state',
                receipts_dir=root/'receipts', php_fpm_uid=os.getuid(), php_fpm_gid=os.getgid(),
                helper_artifact_sha256=C.HELPER_ARTIFACT_SHA256)
            raw = b'<?php // test migration'
            tree = {'database/migrations/2020_01_01_000001_old.php': hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()}
            # Path ownership verification is covered by the inherited runtime suite;
            # only this synthetic temporary directory's root chain is bypassed.
            with patch.object(B, '_verify_directory_chain'), patch.object(B, '_verify_php_fpm_confinement'), \
                 patch.object(B, '_local_git_tree', return_value=tree), \
                 patch.object(B, '_bootstrap_git_blob', return_value=raw), \
                 patch.object(B, '_verify_primary_ci_and_reviews') as ci, \
                 patch.object(B, '_load_phase_b_policy', return_value=policy()), \
                 patch.object(B, '_verify_phase_b_fences', return_value='e'*64), \
                 patch.object(B, '_verify_database_socket') as socket, \
                 patch.object(B, '_policy_database_socket', return_value=SOCKET), \
                 patch.object(T, '_mysql_socket_query', side_effect=query), \
                 patch.object(B, '_current_release', side_effect=AssertionError('upgrade baseline used')), \
                 patch.object(B, '_execute_exact_migration', side_effect=AssertionError('mutation attempted')):
                result = B.bootstrap_plan(profile, invoking_uid=os.getuid(), application_sha=SHA)
                self.assertEqual(result.get('admission'), 'PASS', result)
                self.assertEqual(result['result'], 'HOLD')
                self.assertEqual(result['helper_contract'], E.CONTRACT)
                self.assertNotIn('migration_inventory', result)
                self.assertEqual(result['migration_count'], 1)
                self.assertFalse(result['mutation_authorized'])
                self.assertEqual(result['preexisting_backup']['result'], 'PASS')
                self.assertEqual(result['recovery_artifacts'], [])
                self.assertIsNone(result['active_release'])
                receipt = Path(result['receipt_path'])
                self.assertEqual(hashlib.sha256(receipt.read_bytes()).hexdigest(), result['receipt_sha256'])
                self.assertEqual(json.loads(receipt.read_bytes())['operation'], 'bootstrap-plan')
                ci.assert_called_once_with(profile, SHA)
                self.assertEqual(socket.call_count, 2)
                with patch.object(C, '_verify_helper_file'), patch.object(C, '_helper_process', return_value=json.dumps(result).encode()):
                    self.assertEqual(C._helper('bootstrap-plan', SHA)['receipt_sha256'], result['receipt_sha256'])
                ci.side_effect = B.DeployRefused('required_ci_job_not_successful')
                held = B.bootstrap_plan(profile, invoking_uid=os.getuid(), application_sha=SHA)
                self.assertEqual(held['reason'], 'required_ci_job_not_successful')
                self.assertEqual(socket.call_count, 2)
                self.assertEqual(len(list(profile.receipts_dir.iterdir())), 1)
                ci.side_effect = None
                self.assertFalse(profile.application_link.exists())
                self.assertEqual(list(profile.releases_dir.iterdir()), [])
                # A fixture, a dangling symlink and real current are all refused.
                profile.application_link.symlink_to(profile.releases_dir/'wpcg-fixture')
                held = B.bootstrap_plan(profile, invoking_uid=os.getuid(), application_sha=SHA)
                self.assertEqual(held['reason'], 'bootstrap_current_not_absent')
                profile.application_link.unlink()
                (profile.state_dir/'transaction.json').write_text('{}')
                held = B.bootstrap_plan(profile, invoking_uid=os.getuid(), application_sha=SHA)
                self.assertEqual(held['reason'], 'bootstrap_prior_transaction_evidence_present')


if __name__ == '__main__':
    unittest.main(verbosity=2)
