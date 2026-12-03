#!/usr/bin/env python3
"""Helper 2.1.25 real Phase B policy loader tests (root-only).

The loader reads root-owned 0644/0600 files with O_NOFOLLOW and exact
ownership. These tests use the real loader, the real file checks and two real
environment contract bindings. Run as root (CI: ``sudo -n python3``).
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location(
    "transaction_2125_loader", ROOT / "scripts/deployment_transaction_v2_1_25.py")
T = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = T
spec.loader.exec_module(T)


def staging_contract():
    return SimpleNamespace(
        name="staging-next", enabled=True, database="wpcg_staging_next",
        state_root="/var/lib/wpcaregrid-deploy/staging-next/state",
        backup_root="/var/lib/wpcaregrid-deploy/staging-next/database-backups",
        worker_programs=("wpcaregrid-staging-next-default", "wpcaregrid-staging-next-backups"),
        scheduler_unit="wpcaregrid-staging-next-scheduler.timer",
        database_host="127.0.0.1", database_port=3306,
        isolated_database="wpcg_staging_next_restore",
        database_server_uuid_sha256="e" * 64,
        isolated_database_uuid_sha256="f" * 64,
        isolated_database_host="127.0.0.1", isolated_database_port=3307,
        worker_fence_marker="/var/lib/wpcaregrid-deploy/staging-next/state/workers-disabled",
        scheduler_fence_marker="/var/lib/wpcaregrid-deploy/staging-next/state/scheduler-paused")


def production_contract():
    return SimpleNamespace(
        name="production", enabled=True, database="wpcg_prod_main",
        state_root="/var/lib/wpcaregrid-deploy/production/state",
        backup_root="/var/lib/wpcaregrid-deploy/production/database-backups",
        worker_programs=("wpcaregrid-production-default", "wpcaregrid-production-backups"),
        scheduler_unit="wpcaregrid-production-scheduler.timer",
        database_host="127.0.0.1", database_port=3308,
        isolated_database="wpcg_prod_restore_main",
        database_server_uuid_sha256="e" * 64,
        isolated_database_uuid_sha256="f" * 64,
        isolated_database_host="127.0.0.1", isolated_database_port=3309,
        worker_fence_marker="/var/lib/wpcaregrid-deploy/production/state/workers-disabled",
        scheduler_fence_marker="/var/lib/wpcaregrid-deploy/production/state/scheduler-paused")


class PolicyLoaderTests(unittest.TestCase):
    def setUp(self):
        if os.geteuid() != 0:
            self.skipTest("root-owned policy/credential files require root (CI: sudo -n)")
        T.bind_environment_contract(staging_contract())
        self.temp = tempfile.TemporaryDirectory(prefix="wpcg-phase-b-policy-")
        self.root = Path(self.temp.name)
        self.root.chmod(0o700)
        self.backup = self.root / "backups"
        self.backup.mkdir(mode=0o700)
        self.credentials = self.root / "credentials.json"
        self.worker_marker = self.root / "workers-disabled"
        self.scheduler_marker = self.root / "scheduler-paused"
        for marker in (self.worker_marker, self.scheduler_marker):
            marker.write_bytes(b"fence\n")
            marker.chmod(0o600)
        self.policy_path = self.root / "policy.json"
        self.credentials_raw = self.credentials_payload()
        self.write_credentials(self.credentials_raw)

    def tearDown(self):
        self.temp.cleanup()

    def credentials_payload(self, **overrides):
        payload = {
            "schema": 1,
            "target": {"username": "prod_app", "password": "synthetic-target"},
            "isolated": {"username": "prod_iso", "password": "synthetic-isolated"},
            "rehearsal_admin": {"username": "p2b_admin", "password": "synthetic-admin"},
        }
        payload.update(overrides)
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()

    def write_credentials(self, raw):
        self.credentials.write_bytes(raw)
        self.credentials.chmod(0o600)

    def policy_payload(self, *, restore_socket=False, overrides=None):
        policy = {
            "schema": 1, "profile": T.PROFILE, "enabled": True,
            "target_database": T.DATABASE,
            "target_uuid_sha256": "e" * 64,
            "isolated_uuid_sha256": "f" * 64,
            "backup_directory": str(self.backup),
            "credentials_file": str(self.credentials),
            "credentials_sha256": hashlib.sha256(self.credentials_raw).hexdigest(),
            "target_host": T.PHASE_B_TARGET_HOST, "target_port": T.PHASE_B_TARGET_PORT,
            "restore_host": T.PHASE_B_RESTORE_HOST, "restore_port": T.PHASE_B_RESTORE_PORT,
            "maintenance_file": str(self.root / "storage/framework/down"),
            "worker_programs": list(T.PHASE_B_WORKERS),
            "scheduler_unit": T.PHASE_B_SCHEDULER,
            "worker_disabled_marker": str(self.worker_marker),
            "scheduler_paused_marker": str(self.scheduler_marker),
        }
        if restore_socket:
            policy["restore_socket"] = T.PHASE2B_RESTORE_SOCKET
        if overrides:
            policy.update(overrides)
        return policy

    def write_policy(self, policy):
        raw = json.dumps(policy, sort_keys=True, separators=(",", ":")).encode()
        self.policy_path.write_bytes(raw)
        self.policy_path.chmod(0o644)
        return raw, hashlib.sha256(raw).hexdigest()

    def load(self, policy, *, digest=None, paths=None):
        raw, computed = self.write_policy(policy)
        return T.load_execution_policy(
            self.policy_path, computed if digest is None else digest,
            expected_target_uuid_sha256="e" * 64,
            maintenance_file=Path(policy["maintenance_file"]),
            test_only_paths=paths or {
                "policy": self.policy_path, "credentials": self.credentials,
                "backup": self.backup, "worker_disabled_marker": self.worker_marker,
                "scheduler_paused_marker": self.scheduler_marker,
            })

    def refusal(self, policy, code, **kwargs):
        with self.assertRaisesRegex(T.TransactionRefused, code):
            self.load(policy, **kwargs)

    def test_valid_staging_policy_loads_without_restore_socket(self):
        loaded = self.load(self.policy_payload())
        self.assertEqual(loaded.credentials["rehearsal_admin"]["username"], "p2b_admin")
        self.assertIsNone(loaded.restore_socket)
        self.assertEqual(loaded.worker_programs, T.PHASE_B_WORKERS)
        self.assertNotIn("synthetic-target", repr(loaded))
        self.assertNotIn("synthetic-admin", repr(loaded))

    def test_valid_production_policy_with_restore_socket_loads(self):
        T.bind_environment_contract(production_contract())
        loaded = self.load(self.policy_payload(restore_socket=True))
        self.assertEqual(loaded.restore_socket, T.PHASE2B_RESTORE_SOCKET)
        self.assertEqual(loaded.credentials["rehearsal_admin"]["username"], "p2b_admin")

    def test_restore_socket_is_refused_on_staging(self):
        self.refusal(self.policy_payload(restore_socket=True),
                     "phase_b_policy_contract_invalid")

    def test_unknown_or_missing_keys_are_refused_with_a_fixed_code_not_typeerror(self):
        for overrides in ({"unexpected": True},
                          {"scheduler_unit": "wrong.timer"}):
            self.refusal(self.policy_payload(overrides=overrides),
                         "phase_b_policy_contract_invalid")
        missing = self.policy_payload()
        del missing["enabled"]
        self.refusal(missing, "phase_b_policy_contract_invalid")

    def test_non_object_and_duplicate_policies_are_refused(self):
        raw = b'["not-an-object"]'
        self.policy_path.write_bytes(raw)
        self.policy_path.chmod(0o644)
        with self.assertRaisesRegex(T.TransactionRefused, "phase_b_policy_contract_invalid"):
            T.load_execution_policy(
                self.policy_path, hashlib.sha256(raw).hexdigest(),
                expected_target_uuid_sha256="e" * 64,
                maintenance_file=Path(self.root / "storage/framework/down"),
                test_only_paths={"policy": self.policy_path, "credentials": self.credentials,
                                 "backup": self.backup,
                                 "worker_disabled_marker": self.worker_marker,
                                 "scheduler_paused_marker": self.scheduler_marker})
        duplicate = ('{"schema":1,"schema":1,"profile":"' + T.PROFILE + '"}').encode()
        self.policy_path.write_bytes(duplicate)
        self.policy_path.chmod(0o644)
        with self.assertRaisesRegex(T.TransactionRefused, "phase_b_policy_invalid"):
            T.load_execution_policy(
                self.policy_path, hashlib.sha256(duplicate).hexdigest(),
                expected_target_uuid_sha256="e" * 64,
                maintenance_file=Path(self.root / "storage/framework/down"),
                test_only_paths={"policy": self.policy_path, "credentials": self.credentials,
                                 "backup": self.backup,
                                 "worker_disabled_marker": self.worker_marker,
                                 "scheduler_paused_marker": self.scheduler_marker})

    def test_hash_uuid_and_bool_schema_mismatches_are_refused(self):
        self.refusal(self.policy_payload(), "phase_b_policy_hash_mismatch", digest="0" * 64)
        self.refusal(self.policy_payload(overrides={"isolated_uuid_sha256": "e" * 64}),
                     "phase_b_policy_contract_invalid")
        self.refusal(self.policy_payload(overrides={"schema": True}),
                     "phase_b_policy_contract_invalid")
        self.refusal(self.policy_payload(overrides={"enabled": "true"}),
                     "phase_b_policy_contract_invalid")

    def test_credential_contract_and_role_identity_reuse_are_refused(self):
        for payload in (
                self.credentials_payload(unexpected={"username": "x", "password": "y"}),
                self.credentials_payload(target={"username": "same", "password": "a"},
                                         isolated={"username": "same", "password": "b"})):
            self.write_credentials(payload)
            self.credentials_raw = payload
            self.refusal(self.policy_payload(),
                         "phase_b_credentials_invalid|phase_b_credentials_identity_reused")

    def test_wrong_file_ownership_or_mode_is_refused(self):
        self.credentials.chmod(0o644)
        with self.assertRaisesRegex(T.TransactionRefused, "phase_b_file_metadata_invalid"):
            self.load(self.policy_payload())

    def test_restore_import_identity_must_be_the_reviewed_admin_and_socket(self):
        policy = SimpleNamespace(
            restore_socket=T.PHASE2B_RESTORE_SOCKET,
            credentials={"target": {"username": "prod_app", "password": "t"},
                         "isolated": {"username": "prod_iso", "password": "i"},
                         "rehearsal_admin": {"username": "p2b_admin", "password": "a"}})
        with self.assertRaisesRegex(T.TransactionRefused, "bootstrap_restore_admin_scope_invalid"):
            T.restore_backup_to_isolated(
                policy, Path("/nonexistent"), "0123456789abcdef0123456789abcdef",
                import_credential={"username": "prod_iso", "password": "i"})
        wrong_socket = SimpleNamespace(restore_socket="/run/mysqld/foreign.sock",
                                       credentials=policy.credentials)
        with self.assertRaisesRegex(T.TransactionRefused, "bootstrap_restore_admin_scope_invalid"):
            T.restore_backup_to_isolated(
                wrong_socket, Path("/nonexistent"), "0123456789abcdef0123456789abcdef",
                import_credential={"username": "p2b_admin", "password": "a"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
