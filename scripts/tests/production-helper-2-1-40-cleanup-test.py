#!/usr/bin/env python3
"""Helper 2.1.40 Phase 2B cleanup-order tests (synthetic SQL model).

These tests exercise the shipped ordering logic with a recording model of the
MySQL semantics that produced the measured defect: ``DROP USER`` fails with
error 4006 while any trigger in any schema names the account as definer. The
real MySQL 8.4 proof is scripts/tests/production-helper-2-1-25-mysql-restore-test.py.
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
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location(
    "backend_2126_cleanup", ROOT / "scripts/deployment_backend_v2_1_40.py")
B = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = B
spec.loader.exec_module(B)
T = B._TRANSACTION_MODULE

TXID = "0123456789abcdef0123456789abcdef"
DEFINER = "wpcg_prod_trigger@localhost"
USER, HOST = "wpcg_prod_trigger", "localhost"
SCHEMAS = tuple(T._database_name(role, TXID) for role in ("restore", "rehearsal"))


class FakeMySQL:
    """Minimal server model: accounts, schemas and their definer-bound triggers."""

    def __init__(self):
        self.accounts = set()
        self.schemas = set()
        self.references = 0
        self.revoked = set()
        self.events: list[str] = []

    @staticmethod
    def account(sql: str, marker: str):
        value = sql.split(marker, 1)[1].strip().rstrip(";").strip()
        if value.startswith("IF EXISTS "):
            value = value[len("IF EXISTS "):]
        value = value.strip("'")
        user, host = value.split("'@'", 1)
        return user, host

    def query(self, policy, credential, statement, *, timeout=30.0, maximum=64_000):
        sql = statement.strip()
        self.events.append(sql)
        if sql.startswith("SELECT @@server_uuid"):
            return f"server-uuid\t{T.PHASE2B_RESTORE_SOCKET}\t{credential['username']}@localhost\n".encode()
        if sql.startswith("SELECT (SELECT COUNT(*)"):
            return f"{self.references}\n".encode()
        if sql.startswith("SELECT COUNT(*) FROM mysql.user"):
            user = sql.split("User='", 1)[1].split("'", 1)[0]
            host = sql.split("Host='", 1)[1].split("'", 1)[0]
            return ("1\n" if (user, host) in self.accounts else "0\n").encode()
        if sql.startswith("SELECT ID FROM information_schema.PROCESSLIST"):
            return b""
        if sql.startswith("CREATE USER"):
            user, host = self.account(sql, "CREATE USER")
            self.accounts.add((user, host))
            return b""
        if sql.startswith("GRANT "):
            return b""
        if sql.startswith("REVOKE ALL PRIVILEGES"):
            self.revoked.add(self.account(sql, " FROM "))
            return b""
        if sql.startswith("ALTER USER"):
            return b""
        if sql.startswith("SHOW GRANTS FOR"):
            user, host = self.account(sql, "SHOW GRANTS FOR ")
            if (user, host) in self.revoked:
                return f"GRANT USAGE ON *.* TO `{user}`@`{host}`\n".encode()
            return f"GRANT ALL PRIVILEGES ON *.* TO `{user}`@`{host}`\n".encode()
        if sql.startswith("DROP USER IF EXISTS"):
            user, host = self.account(sql, "DROP USER IF EXISTS ")
            # The measured MySQL 8.4 refusal. The account is never a trigger
            # definer once the disposable schemas are gone.
            if self.schemas or self.references:
                raise B.DeployRefused("phase2b_mysql_error_4006_sqlstate_hy000")
            self.accounts.discard((user, host))
            return b""
        raise AssertionError(f"unexpected synthetic SQL: {sql}")


class CleanupOrderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.state = Path(self.temp.name)
        self.profile = SimpleNamespace(
            state_dir=self.state, expected_owner_uid=os.getuid(), test_only=True)
        self.policy = SimpleNamespace(
            restore_socket=T.PHASE2B_RESTORE_SOCKET,
            credentials={
                "target": {"username": "prod_app", "password": "unused"},
                "isolated": {"username": "prod_iso", "password": "unused"},
                "rehearsal_admin": {"username": "p2b_admin", "password": "unused"},
            },
            isolated_uuid_sha256=hashlib.sha256(b"server-uuid").hexdigest(),
        )
        self.fake = FakeMySQL()
        self.schemas = set(SCHEMAS)
        self.fake.schemas = self.schemas
        self.drop_calls = 0
        self.fail_drop = False

        def fake_cleanup(profile, policy, transaction_id):
            self.drop_calls += 1
            self.fake.events.append("DROP SCHEMAS")
            if self.fail_drop:
                raise B.DeployRefused("phase_b_restore_cleanup_failed")
            self.schemas.clear()
            self.fake.schemas = self.schemas

        self.patches = [
            patch.object(B, "_phase2b_socket_query", side_effect=self.fake.query),
            patch.object(B, "_cleanup_isolated_databases_verified", side_effect=fake_cleanup),
        ]
        for entry in self.patches:
            entry.start()

    def tearDown(self):
        for entry in reversed(self.patches):
            entry.stop()
        self.temp.cleanup()

    def pair_journal(self, *, cleanup_verified=False, definer_created=True):
        B._write_phase2b_journal(
            self.profile, TXID, state="VERIFIED", schema_name=SCHEMAS[1],
            expected_definer=DEFINER, pair_applied=2,
            cleanup_verified=cleanup_verified, definer_created=definer_created)

    def test_schema_drop_precedes_drop_user_and_journals_cleaned(self):
        self.pair_journal()
        self.fake.accounts.add((USER, HOST))
        B._phase2b_close_isolated_environment(self.profile, self.policy, TXID)
        self.assertEqual(self.fake.events[0], "DROP SCHEMAS")
        self.assertLess(next(i for i, e in enumerate(self.fake.events) if e == "DROP SCHEMAS"),
                        next(i for i, e in enumerate(self.fake.events)
                             if e.startswith("DROP USER")))
        self.assertNotIn((USER, HOST), self.fake.accounts)
        journal = json.loads(
            (self.state / f"phase2b-rehearsal-{TXID}.json").read_text())
        self.assertEqual(journal["state"], "CLEANED")
        self.assertTrue(journal["cleanup_verified"])
        self.assertTrue(journal["definer_created"])

    def test_old_order_is_refused_by_the_model_and_never_drops(self):
        self.pair_journal()
        self.fake.accounts.add((USER, HOST))
        self.fake.references = 1  # a trigger still names the definer
        with self.assertRaisesRegex(B.DeployRefused,
                                    "phase2b_rehearsal_definer_still_referenced"):
            B._phase2b_drop_definer_account(
                self.policy, user=USER, host=HOST, definer=DEFINER)
        self.assertIn((USER, HOST), self.fake.accounts)
        self.assertFalse(any(e.startswith("DROP USER") for e in self.fake.events))

    def test_failed_schema_drop_stops_before_the_account_and_retry_succeeds(self):
        self.pair_journal()
        self.fake.accounts.add((USER, HOST))
        self.fail_drop = True
        with self.assertRaisesRegex(B.DeployRefused, "phase_b_restore_cleanup_failed"):
            B._phase2b_close_isolated_environment(self.profile, self.policy, TXID)
        self.assertIn((USER, HOST), self.fake.accounts)
        self.assertFalse(any(e.startswith("DROP USER") for e in self.fake.events))
        journal = json.loads(
            (self.state / f"phase2b-rehearsal-{TXID}.json").read_text())
        self.assertEqual(journal["state"], "VERIFIED")
        self.assertFalse(journal["cleanup_verified"])
        # The next run retries from the same pre-restore point.
        self.fail_drop = False
        B._phase2b_close_isolated_environment(self.profile, self.policy, TXID)
        self.assertNotIn((USER, HOST), self.fake.accounts)
        self.assertTrue(json.loads(
            (self.state / f"phase2b-rehearsal-{TXID}.json").read_text())["cleanup_verified"])

    def test_cleanup_verified_journal_requires_observed_absence(self):
        self.pair_journal(cleanup_verified=True)
        self.fake.accounts.add((USER, HOST))
        with self.assertRaisesRegex(B.DeployRefused,
                                    "phase2b_rehearsal_cleanup_unverified"):
            B._phase2b_close_isolated_environment(self.profile, self.policy, TXID)

    def test_restore_standin_is_released_after_the_schemas(self):
        B._write_phase2b_restore_definer(
            self.profile, TXID, definer=DEFINER, schemas=SCHEMAS,
            created=True, cleanup_verified=False)
        self.fake.accounts.add((USER, HOST))
        B._phase2b_close_isolated_environment(self.profile, self.policy, TXID)
        self.assertNotIn((USER, HOST), self.fake.accounts)
        self.assertFalse((self.state / f"phase2b-restore-definer-{TXID}.json").exists())

    def test_verified_restore_journal_requires_observed_absence(self):
        B._write_phase2b_restore_definer(
            self.profile, TXID, definer=DEFINER, schemas=SCHEMAS,
            created=True, cleanup_verified=True)
        self.fake.accounts.add((USER, HOST))
        with self.assertRaisesRegex(B.DeployRefused,
                                    "phase2b_restore_definer_cleanup_unverified"):
            B._phase2b_close_isolated_environment(self.profile, self.policy, TXID)
        self.assertIn((USER, HOST), self.fake.accounts)
        self.assertTrue((self.state / f"phase2b-restore-definer-{TXID}.json").exists())

    def test_unrecorded_restore_standin_is_refused_not_dropped(self):
        B._write_phase2b_restore_definer(
            self.profile, TXID, definer=DEFINER, schemas=SCHEMAS,
            created=False, cleanup_verified=False)
        self.fake.accounts.add((USER, HOST))
        with self.assertRaisesRegex(B.DeployRefused, "phase2b_restore_definer_preexisting"):
            B._phase2b_close_isolated_environment(self.profile, self.policy, TXID)
        self.assertIn((USER, HOST), self.fake.accounts)


class ElevationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.state = Path(self.temp.name)
        self.profile = SimpleNamespace(
            state_dir=self.state, expected_owner_uid=os.getuid(), test_only=True)
        self.policy = SimpleNamespace(
            restore_socket=T.PHASE2B_RESTORE_SOCKET,
            credentials={
                "target": {"username": "prod_app", "password": "unused"},
                "isolated": {"username": "prod_iso", "password": "unused"},
                "rehearsal_admin": {"username": "p2b_admin", "password": "unused"},
            },
            isolated_uuid_sha256=hashlib.sha256(b"server-uuid").hexdigest(),
        )
        self.fake = FakeMySQL()
        self.fake.accounts.add((USER, HOST))
        self.fake.schemas = set(SCHEMAS)
        self.patches = [
            patch.object(B, "_phase2b_socket_query", side_effect=self.fake.query),
            patch.object(B, "_cleanup_isolated_databases_verified",
                         side_effect=lambda *a, **k: self.fake.schemas.clear()),
        ]
        for entry in self.patches:
            entry.start()

    def tearDown(self):
        for entry in reversed(self.patches):
            entry.stop()
        self.temp.cleanup()

    def test_verified_pair_revokes_and_locks_but_keeps_the_account(self):
        rehearsal = B.Phase2BRehearsal(
            transaction_id=TXID, schema_name=SCHEMAS[1], definer=DEFINER,
            definer_user=USER, definer_host=HOST, password="synthetic")
        B._finish_phase2b_rehearsal(
            self.profile, self.policy, rehearsal, pair_applied=2, verified=True)
        self.assertIn((USER, HOST), self.fake.revoked)
        self.assertIn((USER, HOST), self.fake.accounts)
        journal = json.loads(
            (self.state / f"phase2b-rehearsal-{TXID}.json").read_text())
        self.assertEqual(journal["state"], "VERIFIED")
        self.assertFalse(journal["cleanup_verified"])
        self.assertTrue(any(e.startswith("ALTER USER") for e in self.fake.events))
        self.assertFalse(any(e.startswith("DROP USER") for e in self.fake.events))

    def test_begin_refuses_a_stale_unverified_definer(self):
        B._write_phase2b_journal(
            self.profile, TXID, state="PAIR_APPLIED", schema_name=SCHEMAS[1],
            expected_definer=DEFINER, pair_applied=1,
            cleanup_verified=False, definer_created=True)
        with self.assertRaisesRegex(B.DeployRefused,
                                    "phase2b_rehearsal_cleanup_unverified"):
            B._begin_phase2b_rehearsal(
                self.profile, self.policy, transaction_id=TXID,
                schema_name=SCHEMAS[1], expected_definer=DEFINER)
        self.assertIn((USER, HOST), self.fake.accounts)


if __name__ == "__main__":
    unittest.main(verbosity=2)
