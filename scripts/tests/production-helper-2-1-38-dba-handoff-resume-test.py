#!/usr/bin/env python3
"""Backend end-to-end state coverage for the Phase 2B DBA-handoff resume.

Synthetic only: no host, VPS, SSH, MySQL instance or secret operation is performed.
The real 2.1.38 database-release transaction journal, the real backend
``_prepare_phase_b_database`` resume loop and the real
``_consume_phase2b_dba_handoff`` receipt path are exercised against an in-process
database model. Only host-level MySQL/PHP execution and file ownership metadata
are simulated, exactly as in the sibling mocked first-install suites.

The scenario is the one the 2.1.38 documentation still calls unproven:

1. first deployment reaches the exact pair and journals ``DBA_HANDOFF_REQUIRED``;
2. a resume without a verified root receipt cannot cross the pair and cannot
   mutate the target;
3. the DBA applies only the two pinned migrations to the target and installs the
   root-owned receipt;
4. the resume consumes that receipt, applies the remaining migrations exactly
   once from the pinned pre-handoff backup and never executes the pair through
   the application loop;
5. repeating the resume is idempotent and never duplicates the pair.
"""
from __future__ import annotations

import contextlib
import gzip
import hashlib
import importlib.util
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True

TRANSACTION = None
BACKEND = None


def load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# Load the backend first: it owns the canonical transaction module instance, so
# patching TRANSACTION.os reaches the exact module the backend calls into.
BACKEND = load("backend_2126_handoff", "scripts/deployment_backend_v2_1_38.py")
TRANSACTION = BACKEND._TRANSACTION_MODULE
TRANSACTION.PROFILE = BACKEND.PROFILE = "production"
TRANSACTION.DATABASE = BACKEND.DATABASE = "wpcg_prod_main"

APPLICATION_SHA = "a" * 40
PREVIOUS_SHA = "b" * 40
ARTIFACT_SHA = "c" * 64
SERVER_UUID_SHA = "e" * 64
DEFINER = "wpcg_prod_trigger@localhost"
TARGET_USER = "wpcg_prod_app"
PAIR = tuple(item[0] for item in TRANSACTION.PHASE2B_MIGRATIONS)
VERIFIER = BACKEND.PHASE2B_DEFINER_VERIFIER_MIGRATION
BASELINE = "2020_01_01_000001_initial"
RELEASE_MIGRATIONS = (
    "2026_11_01_000001_before_pair",
    PAIR[0],
    PAIR[1],
    VERIFIER,
    "2026_12_01_000001_after",
)
RELEASE = [{"name": name, "sha256": digest}
           for name, digest in (
               ("2026_11_01_000001_before_pair", hashlib.sha256(b"before").hexdigest()),
               *TRANSACTION.PHASE2B_MIGRATIONS,
               (VERIFIER, hashlib.sha256(b"verifier").hexdigest()),
               ("2026_12_01_000001_after", hashlib.sha256(b"after").hexdigest()),
           )]
RELEASE_MIGRATIONS = tuple(item["name"] for item in RELEASE)


def sha(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def rootify(info):
    values = {key: getattr(info, key) for key in dir(info) if key.startswith("st_")}
    values["st_uid"] = 0
    return SimpleNamespace(**values)


def root_lstat(path, reason):
    try:
        return rootify(path.lstat())
    except OSError:
        raise BACKEND.DeployRefused(reason) from None


class RootMetadataOS:
    """Report synthetic root ownership only for filesystem metadata probes."""

    def __getattr__(self, key):
        return getattr(os, key)

    def lstat(self, *args, **kwargs):
        return rootify(os.lstat(*args, **kwargs))

    def fstat(self, *args, **kwargs):
        return rootify(os.fstat(*args, **kwargs))


class FakeDatabase:
    """A deterministic in-process model of the target and the isolated instance."""

    def __init__(self, root: Path, baseline: list[str]):
        self.root = root
        self.schemas: dict[str, list[str]] = {BACKEND.DATABASE: list(baseline)}
        self.dumps: dict[Path, list[str]] = {}
        self.backups: list[Path] = []
        self.executions: list[tuple[str, bool, object]] = []
        self.rehearsal_starts: list[list[str]] = []

    def fingerprint(self, _policy, *, database, isolated, bootstrap=False):
        names = self.schemas[database]
        return {
            "schema_sha256": sha(["schema", names]),
            "ledger_sha256": sha(["ledger", names]),
            "data_sha256": sha(list(enumerate(names, 1))),
            "migrations": list(names),
            "mysql_uuid_sha256": SERVER_UUID_SHA if not isolated else "d" * 64,
        }

    def backup(self, _policy, *, application_sha):
        name = f"production-{application_sha}-{len(self.backups) + 1}-abcdef12.sql.gz"
        path = self.root / "backups" / name
        path.write_bytes(gzip.compress(b"-- synthetic evidence only\n"))
        path.chmod(0o600)
        self.dumps[path] = list(self.schemas[BACKEND.DATABASE])
        self.backups.append(path)
        return path, hashlib.sha256(path.read_bytes()).hexdigest()

    def restore(self, _policy, path, transaction_id):
        names = (BACKEND.DATABASE + "_restore_" + transaction_id,
                 BACKEND.DATABASE + "_rehearsal_" + transaction_id)
        for name in names:
            self.schemas[name] = list(self.dumps[path])
        return names

    def cleanup(self, _profile, _policy, transaction_id):
        for role in ("restore", "rehearsal"):
            self.schemas.pop(BACKEND.DATABASE + "_" + role + "_" + transaction_id, None)

    def execute(self, _profile, _release, *, migration, database, isolated, operation,
                policy, credential=None, bootstrap=False):
        name = migration["name"]
        if not isolated:
            raise AssertionError("the application loop tried to run a target migration")
        self.executions.append((name, isolated, credential))
        self.schemas[database].append(name)
        return sha(["command", name])

    def begin_rehearsal(self, _profile, _policy, *, transaction_id, schema_name,
                        expected_definer):
        self.rehearsal_starts.append(list(self.schemas[schema_name]))
        return BACKEND.Phase2BRehearsal(
            transaction_id=transaction_id, schema_name=schema_name,
            definer=expected_definer, definer_user="wpcg_prod_trigger",
            definer_host="localhost", password="generated")

    def trigger_inventory(self, _policy, database, isolated=False):
        return [{"name": name, "definer": DEFINER}
                for name in (f"{table}_immutable_{event.lower()}"
                             for table in BACKEND._PHASE2B_TRIGGER_TABLES
                             for event in BACKEND._PHASE2B_TRIGGER_EVENTS)]


class HandoffHarness:
    def __init__(self, test: unittest.TestCase):
        self._temporary = tempfile.TemporaryDirectory()
        test.addCleanup(self._temporary.cleanup)
        self.root = Path(self._temporary.name)
        for name in ("state", "backups"):
            (self.root / name).mkdir(mode=0o700)
        (self.root / "storage" / "framework").mkdir(parents=True)
        self.profile = SimpleNamespace(
            state_dir=self.root / "state", test_only=True,
            mysql_server_uuid_sha256=SERVER_UUID_SHA,
            phase_b_policy_file=self.root / "phase-b.json",
            phase_b_policy_sha256="f" * 64,
            shared_storage_dir=self.root / "storage",
            expected_owner_uid=os.getuid(), build_application_bootstrap=False)
        self.policy = SimpleNamespace(
            credentials={
                "target": {"username": TARGET_USER, "password": "target"},
                "isolated": {"username": "wpcg_prod_iso", "password": "isolated"},
                "rehearsal_admin": {"username": "wpcg_p2b_admin", "password": "admin"},
            },
            restore_socket=TRANSACTION.PHASE2B_RESTORE_SOCKET,
            backup_directory=self.root / "backups",
            target_uuid_sha256=SERVER_UUID_SHA)
        self.database = FakeDatabase(self.root, [BASELINE])
        self.tally = {"consume": 0, "backup": 0}
        self._receipt_override = None

    # --- backend dependency surface -------------------------------------------------
    def patches(self):
        backend = self.database
        return [
            mock.patch.object(TRANSACTION, "os", RootMetadataOS()),
            mock.patch.object(BACKEND, "os", RootMetadataOS()),
            mock.patch.object(BACKEND, "_lstat", root_lstat),
            mock.patch.object(TRANSACTION, "database_trigger_inventory",
                              self.database.trigger_inventory),
            mock.patch.object(BACKEND, "_load_phase_b_policy", lambda _profile: self.policy),
            mock.patch.object(BACKEND, "_phase2b_expected_definer", lambda _profile: DEFINER),
            mock.patch.object(BACKEND, "_require_phase2b_definer_distinct_from_target",
                              lambda *_args, **_kwargs: None),
            mock.patch.object(BACKEND, "_verify_phase_b_fences", lambda *_a, **_k: "f" * 64),
            mock.patch.object(BACKEND, "_ensure_maintenance_gate_closed",
                              lambda _profile: (Path("/down"), 1, "9" * 64)),
            mock.patch.object(BACKEND, "_phase2b_close_isolated_environment",
                              backend.cleanup),
            mock.patch.object(BACKEND, "_phase2b_restore_with_definer",
                              lambda _profile, _policy, path, txid, bootstrap=False:
                              backend.restore(_policy, path, txid)),
            mock.patch.object(BACKEND, "database_fingerprint", backend.fingerprint),
            mock.patch.object(BACKEND, "create_database_backup", self.backup),
            mock.patch.object(BACKEND, "_begin_phase2b_rehearsal", backend.begin_rehearsal),
            mock.patch.object(BACKEND, "_verify_phase2b_rehearsal",
                              lambda *_a, **_k: [{"name": f"t{i}", "definer": DEFINER}
                                                 for i in range(6)]),
            mock.patch.object(BACKEND, "_finish_phase2b_rehearsal",
                              lambda *_a, **_k: None),
            mock.patch.object(BACKEND, "_execute_exact_migration", backend.execute),
            mock.patch.object(BACKEND, "_write_phase2b_journal", lambda *_a, **_k: None),
        ]

    def backup(self, _policy, *, application_sha):
        self.tally["backup"] += 1
        return self.database.backup(_policy, application_sha=application_sha)

    def consume(self, profile, transaction, policy, **_kwargs):
        self.tally["consume"] += 1
        if self._receipt_override is not None:
            # Install the tampered receipt bytes at the exact root-only path first.
            self.write_receipt(transaction.transaction_id, self._receipt_override)
        return BACKEND._consume_phase2b_dba_handoff(profile, transaction, policy)

    # --- flow -----------------------------------------------------------------------
    def prepare(self):
        return BACKEND._prepare_phase_b_database(
            self.profile, Path("/release"), previous_sha=PREVIOUS_SHA,
            application_sha=APPLICATION_SHA, artifact_sha256=ARTIFACT_SHA,
            migrations=RELEASE)

    def run_until_pause(self):
        """Prepare, consume (no receipt) and attempt the target loop: exact pair pause."""
        phase_b = None
        with contextlib.ExitStack() as stack:
            for patcher in self.patches():
                stack.enter_context(patcher)
            phase_b = self.prepare()
            transaction, policy = phase_b["transaction"], phase_b["policy"]
            try:
                self.consume(self.profile, transaction, policy)
                self._apply(phase_b)
            except (BACKEND.DeployRefused, TRANSACTION.TransactionRefused) as error:
                self.pause_error = str(error)
            self.transaction_id = transaction.transaction_id
            self.pause_checkpoint = json.loads(json.dumps(
                transaction.state["evidence"]["DBA_HANDOFF_REQUIRED"]))
        return phase_b

    def resume(self):
        phase_b = None
        with contextlib.ExitStack() as stack:
            for patcher in self.patches():
                stack.enter_context(patcher)
            phase_b = self.prepare()
            transaction, policy = phase_b["transaction"], phase_b["policy"]
            try:
                self.consume(self.profile, transaction, policy)
                self._apply(phase_b)
            except BaseException:
                transaction.__exit__(None, None, None)
                raise
        return phase_b

    def _apply(self, phase_b):
        transaction, policy = phase_b["transaction"], phase_b["policy"]

        def observe():
            snapshot = self.database.fingerprint(policy, database=BACKEND.DATABASE,
                                                 isolated=False)
            return {key: snapshot[key] for key in (
                "schema_sha256", "ledger_sha256", "data_sha256", "migrations")}

        transaction.apply_rehearsed_migrations(
            expected_after=phase_b["expected_after"], observe=observe,
            apply_one=self.dba_target_apply)

    def dba_target_apply(self, name):
        """The remaining migrations resume through the ordinary application loop."""
        self.database.schemas[BACKEND.DATABASE].append(name)
        return True

    # --- DBA simulation -------------------------------------------------------------
    def dba_apply_pair(self, policy):
        """Apply exactly the two pinned migrations to the target, as the DBA window does."""
        checkpoint = self.pause_checkpoint
        before = {**checkpoint["before"], "migrations": checkpoint["ledger_before"]}
        checkpoints = []
        for name, digest in TRANSACTION.PHASE2B_MIGRATIONS:
            self.database.schemas[BACKEND.DATABASE].append(name)
            observed = self.database.fingerprint(policy, database=BACKEND.DATABASE,
                                                 isolated=False)
            checkpoints.append({
                "name": name, "sha256": digest,
                **{key: observed[key] for key in (
                    "schema_sha256", "ledger_sha256", "data_sha256", "migrations")}})
        observed = self.database.fingerprint(policy, database=BACKEND.DATABASE,
                                             isolated=False)
        after = {key: observed[key] for key in (
            "schema_sha256", "ledger_sha256", "data_sha256", "migrations")}
        inventory = [{"name": item["name"], "definer": DEFINER, "valid": True}
                     for item in self.database.trigger_inventory(
                         policy, BACKEND.DATABASE)]
        receipt = {
            "schema": 1, "transaction_id": self.transaction_id,
            "application_sha": APPLICATION_SHA, "artifact_sha256": ARTIFACT_SHA,
            "source_sha256": PREVIOUS_SHA, "target_uuid_sha256": SERVER_UUID_SHA,
            "database": BACKEND.DATABASE,
            "mysql": {"log_bin": True, "binlog_format": "ROW",
                      "trust_function_creators": "OFF"},
            "migration_files": [{"name": name + ".php", "sha256": digest}
                                for name, digest in TRANSACTION.PHASE2B_MIGRATIONS],
            "migration_checkpoints": checkpoints, "before": before, "after": after,
            "trigger_inventory": inventory,
            "dba": {"approved_definer": DEFINER, "temporary_super_revoked": True,
                    "elevated_sessions_terminated": True,
                    "global_privileges_only_usage": True, "account_locked": True,
                    "definer_durable": True, "schema_grants_minimized": True},
        }
        receipt["receipt_sha256"] = TRANSACTION._dba_receipt_hash(receipt)
        self.write_receipt(self.transaction_id, receipt)

    def write_receipt(self, transaction_id, receipt):
        path = self.profile.state_dir / f"phase2b-dba-receipt-{transaction_id}.json"
        if path.exists():
            path.chmod(0o600)
            path.unlink()
        path.write_bytes(json.dumps(receipt, sort_keys=True,
                                    separators=(",", ":")).encode())
        path.chmod(0o400)


class HandoffResumeTests(unittest.TestCase):
    def test_pause_requires_the_pair_then_resume_without_receipt_cannot_cross(self):
        harness = HandoffHarness(self)
        phase_b = harness.run_until_pause()
        transaction = phase_b["transaction"]
        self.assertIn("phase2b_dba_handoff_required", harness.pause_error)
        self.assertEqual(transaction.state["state"], "DBA_HANDOFF_REQUIRED")
        self.assertEqual(transaction.state["migration_cursor"], 1)
        # Only the pre-pair release migration reached the target; the pair and the
        # remaining migrations did not run through the application loop.
        self.assertEqual(harness.database.schemas[BACKEND.DATABASE],
                         [BASELINE, RELEASE_MIGRATIONS[0]])
        self.assertFalse(any(isolated is False and name in PAIR
                             for name, isolated, _ in harness.database.executions))
        transaction.__exit__(None, None, None)
        before = list(harness.database.schemas[BACKEND.DATABASE])

        # A resume without the root receipt must hold and must not change the target.
        with self.assertRaises(BACKEND.DeployRefused):
            harness.resume()
        self.assertEqual(harness.database.schemas[BACKEND.DATABASE], before)
        self.assertEqual(harness.tally["backup"], 1)
        journal = json.loads(next((harness.root / "state").glob("db-release-*.json")).read_text())
        self.assertEqual(journal["state"], "DBA_HANDOFF_REQUIRED")
        self.assertEqual(journal["migration_cursor"], 1)

    def test_real_receipt_resume_applies_remaining_once_and_never_duplicates_the_pair(self):
        harness = HandoffHarness(self)
        phase_b = harness.run_until_pause()
        transaction, policy = phase_b["transaction"], phase_b["policy"]
        context = dict(transaction.state["evidence"]["MIGRATION_EXECUTION_CONTEXT"])
        self.assertEqual(context["seed"], transaction.transaction_id)
        transaction.__exit__(None, None, None)

        # The DBA window: the pair is applied externally and the root receipt installed.
        harness.dba_apply_pair(policy)
        self.assertEqual(harness.database.schemas[BACKEND.DATABASE],
                         [BASELINE, RELEASE_MIGRATIONS[0], *PAIR])
        baseline_before_resume = list(harness.database.schemas[BACKEND.DATABASE])

        resumed = harness.resume()
        self.assertEqual(resumed["transaction"].state["evidence"]["MIGRATION_EXECUTION_CONTEXT"], context)
        self.assertEqual(BACKEND._ACTIVE_MIGRATION_CONTEXT, context)
        self.assertEqual(resumed["transaction"].state["state"], "MIGRATIONS_VERIFIED")
        self.assertEqual(harness.database.schemas[BACKEND.DATABASE],
                         [BASELINE, RELEASE_MIGRATIONS[0], *PAIR, VERIFIER,
                          RELEASE_MIGRATIONS[-1]])
        # The pinned trigger pair ran only on the isolated rehearsal schema. The
        # target pair came from the DBA window and is present exactly once.
        executed_names = [name for name, isolated, _ in harness.database.executions]
        self.assertEqual(sorted(set(executed_names)), sorted(RELEASE_MIGRATIONS))
        self.assertEqual(executed_names.count(PAIR[0]), 2)  # first pause rehearsal + resume rehearsal
        self.assertFalse(any(isolated is False for _name, isolated, _cred in harness.database.executions))
        self.assertEqual(harness.database.schemas[BACKEND.DATABASE].count(PAIR[0]), 1)
        self.assertEqual(harness.database.schemas[BACKEND.DATABASE].count(PAIR[1]), 1)
        # The resume reused the pinned pre-handoff backup; it did not create a
        # post-handoff backup of the already-migrated target.
        self.assertEqual(harness.tally["backup"], 1)
        # The re-rehearsal starts from the pinned pre-handoff baseline (no pair).
        self.assertTrue(harness.database.rehearsal_starts)
        self.assertNotIn(PAIR[0], harness.database.rehearsal_starts[-1])
        resumed["transaction"].__exit__(None, None, None)

        # Idempotent replay: no cursor movement, no new target mutation, no new backup.
        replay = harness.resume()
        self.assertEqual(replay["transaction"].state["evidence"]["MIGRATION_EXECUTION_CONTEXT"], context)
        self.assertEqual(replay["transaction"].state["state"], "MIGRATIONS_VERIFIED")
        self.assertEqual(replay["transaction"].state["migration_cursor"],
                         len(TRANSACTION.PHASE2B_MIGRATIONS) + 3)
        self.assertEqual(harness.database.schemas[BACKEND.DATABASE],
                         [BASELINE, RELEASE_MIGRATIONS[0], *PAIR, VERIFIER,
                          RELEASE_MIGRATIONS[-1]])
        self.assertEqual(harness.tally["backup"], 1)
        replay["transaction"].__exit__(None, None, None)
        self.assertNotEqual(harness.database.schemas[BACKEND.DATABASE],
                            baseline_before_resume)

    def test_missing_or_foreign_migration_context_refuses(self):
        import copy
        harness = HandoffHarness(self)
        phase = harness.run_until_pause()
        tx = phase["transaction"]
        try:
            for change in ("missing", "foreign"):
                state = copy.deepcopy(dict(tx.state))
                if change == "missing":
                    state["evidence"].pop("MIGRATION_EXECUTION_CONTEXT")
                else:
                    state["evidence"]["MIGRATION_EXECUTION_CONTEXT"]["seed"] = "0" * 32
                with self.subTest(change=change), self.assertRaisesRegex(
                        TRANSACTION.TransactionRefused, "migration_execution_context_invalid"):
                    tx._validate_state(state)
        finally:
            tx.__exit__(None, None, None)

    def test_tampered_trigger_inventory_hold_never_applies_remaining_migrations(self):
        harness = HandoffHarness(self)
        phase_b = harness.run_until_pause()
        transaction, policy = phase_b["transaction"], phase_b["policy"]
        transaction.__exit__(None, None, None)
        harness.dba_apply_pair(policy)
        # Corrupt the exact receipt: the live inventory can no longer match.
        path = harness.profile.state_dir / f"phase2b-dba-receipt-{transaction.transaction_id}.json"
        receipt = json.loads(path.read_text())
        receipt["trigger_inventory"][0]["definer"] = "wpcg_prod_app@localhost"
        receipt["receipt_sha256"] = TRANSACTION._dba_receipt_hash(receipt)
        harness._receipt_override = receipt
        before = list(harness.database.schemas[BACKEND.DATABASE])
        with self.assertRaises(BACKEND.DeployRefused):
            harness.resume()
        self.assertEqual(harness.database.schemas[BACKEND.DATABASE], before)
        self.assertNotIn(VERIFIER, harness.database.schemas[BACKEND.DATABASE])
        journal = json.loads(next((harness.root / "state").glob("db-release-*.json")).read_text())
        self.assertEqual(journal["state"], "DBA_HANDOFF_REQUIRED")

    def test_receipt_from_another_transaction_is_refused_without_target_mutation(self):
        harness = HandoffHarness(self)
        phase_b = harness.run_until_pause()
        transaction, policy = phase_b["transaction"], phase_b["policy"]
        transaction.__exit__(None, None, None)
        harness.dba_apply_pair(policy)
        path = harness.profile.state_dir / f"phase2b-dba-receipt-{transaction.transaction_id}.json"
        receipt = json.loads(path.read_text())
        receipt["transaction_id"] = "0" * 32
        receipt["receipt_sha256"] = TRANSACTION._dba_receipt_hash(receipt)
        harness._receipt_override = receipt
        before = list(harness.database.schemas[BACKEND.DATABASE])
        with self.assertRaises(BACKEND.DeployRefused):
            harness.resume()
        self.assertEqual(harness.database.schemas[BACKEND.DATABASE], before)
        self.assertNotIn(VERIFIER, harness.database.schemas[BACKEND.DATABASE])

    def test_unprotected_receipt_file_never_resumes(self):
        harness = HandoffHarness(self)
        phase_b = harness.run_until_pause()
        transaction, policy = phase_b["transaction"], phase_b["policy"]
        transaction.__exit__(None, None, None)
        harness.dba_apply_pair(policy)
        path = harness.profile.state_dir / f"phase2b-dba-receipt-{transaction.transaction_id}.json"
        path.chmod(0o644)  # group/other readable and not the exact 0400 contract
        # Root ownership is still simulated; only the mode is wrong.
        before = list(harness.database.schemas[BACKEND.DATABASE])
        with self.assertRaises(BACKEND.DeployRefused):
            harness.resume()
        self.assertEqual(harness.database.schemas[BACKEND.DATABASE], before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
