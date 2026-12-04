#!/usr/bin/env python3
"""Helper 2.1.30 bootstrap state-directory fence coexistence and negatives.

Synthetic ownership only. The measured host has deploy.lock plus the three
existing fence markers; 2.1.24 refused that exact state. These tests prove the
2.1.30 verifier accepts only the exact trusted markers and refuses every
foreign, transaction, symlink, hardlink, mode, byte or path mismatch without
deleting or rewriting a fence.
"""
from __future__ import annotations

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
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


B = load("bootstrap_2126_backend", "deployment_backend_v2_1_30.py")
T = B._TRANSACTION_MODULE
T.PROFILE = B.PROFILE = "production"
T.DATABASE = B.DATABASE = "wpcg_prod_main"
SHA = "a" * 40
UUID = "dedicated-g1"
SOCKET = "/run/mysqld/wpcaregrid-production.sock"
GRANTS = b"GRANT SELECT, SHOW_ROUTINE, TRIGGER, EVENT ON *.* TO `inspector`@`localhost`\n"
WORKER_BYTES = b"schema=1;profile=production;workers=disabled\n"
SCHEDULER_BYTES = b"schema=1;profile=production;scheduler=paused\n"
CANARY_BYTES = b"WPCG-FIXTURE-CANARY-v1\n"


class BootstrapStateFenceTests(unittest.TestCase):
    def make_profile(self, root: Path):
        for name in ("state", "receipts", "releases", "shared/storage/framework"):
            (root / name).mkdir(mode=0o700, parents=True)
        return replace(
            B.STAGING_NEXT_PROFILE, name="production", test_only=True,
            allowed_uid=os.getuid(), expected_owner_uid=os.getuid(),
            transfer_uid=os.getuid(), application_link=root / "current",
            releases_dir=root / "releases", state_dir=root / "state",
            receipts_dir=root / "receipts", php_fpm_uid=os.getuid(),
            php_fpm_gid=os.getgid(), helper_artifact_sha256="b" * 64,
            shared_storage_dir=root / "shared/storage",
            phase_b_test_only_paths={
                "worker_disabled_marker": root / "state/workers-disabled",
                "scheduler_paused_marker": root / "state/scheduler-paused",
            })

    def policy(self, profile):
        return T.DatabaseExecutionPolicy(
            target_uuid_sha256=hashlib.sha256(UUID.encode()).hexdigest(),
            isolated_uuid_sha256="b" * 64, backup_directory=Path("/backup"),
            credentials_file=Path("/credentials"), credentials_sha256="c" * 64,
            target_host="127.0.0.1", target_port=3308, restore_host="127.0.0.1",
            restore_port=3309, maintenance_file=profile.shared_storage_dir / "framework" / "down",
            worker_programs=(), scheduler_unit="scheduler",
            worker_disabled_marker=profile.state_dir / "workers-disabled",
            scheduler_paused_marker=profile.state_dir / "scheduler-paused",
            credentials={"target": {"username": "app", "password": "synthetic"},
                         "bootstrap_verifier": {"username": "inspector", "password": "synthetic"}})

    def mark(self, path: Path, raw: bytes, *, mode=0o600, uid=None, gid=None):
        path.write_bytes(raw)
        path.chmod(mode)
        if uid is not None or gid is not None:
            os.chown(path, os.getuid() if uid is None else uid,
                     os.getgid() if gid is None else gid)
        return path

    def write_fences(self, profile, *, maintenance=CANARY_BYTES):
        self.mark(profile.state_dir / "workers-disabled", WORKER_BYTES)
        self.mark(profile.state_dir / "scheduler-paused", SCHEDULER_BYTES)
        self.mark(profile.state_dir / "maintenance", maintenance,
                  mode=0o640, gid=profile.php_fpm_gid)
        lock = profile.state_dir / "deploy.lock"
        lock.write_bytes(b"")
        lock.chmod(0o600)

    def check(self, profile, policy):
        with patch.object(B, "_verify_directory_chain"):
            B._bootstrap_absent_baseline(profile, policy)

    def assert_held(self, profile, policy, code):
        with self.assertRaisesRegex(B.DeployRefused, code):
            self.check(profile, policy)

    def test_exact_three_fences_and_deploy_lock_are_accepted_and_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            profile = self.make_profile(root)
            policy = self.policy(profile)
            self.write_fences(profile)
            before = {p.name: (os.lstat(p).st_ino, p.read_bytes())
                      for p in profile.state_dir.iterdir()}
            self.check(profile, policy)
            after = {p.name: (os.lstat(p).st_ino, p.read_bytes())
                     for p in profile.state_dir.iterdir()}
            self.assertEqual(before, after)
            self.assertIn("maintenance", after)
            self.assertIn("workers-disabled", after)
            self.assertIn("scheduler-paused", after)

    def test_canonical_laravel_maintenance_payload_is_accepted(self):
        with tempfile.TemporaryDirectory() as temp:
            profile = self.make_profile(Path(temp))
            policy = self.policy(profile)
            payload = json.dumps({
                "except": [], "redirect": None, "refresh": None, "retry": None,
                "secret": None, "status": 503, "template": None,
            }, sort_keys=True, separators=(",", ":")).encode()
            self.write_fences(profile, maintenance=payload)
            self.check(profile, policy)

    def test_missing_fence_marker_refuses(self):
        for name in ("maintenance", "workers-disabled", "scheduler-paused"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp:
                profile = self.make_profile(Path(temp))
                policy = self.policy(profile)
                self.write_fences(profile)
                (profile.state_dir / name).unlink()
                self.assert_held(profile, policy, "bootstrap_fence_marker_missing")

    def test_extra_state_file_or_transaction_journal_refuses(self):
        for name in ("transaction.json", "bootstrap-install.json", "db-release-1.json"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp:
                profile = self.make_profile(Path(temp))
                policy = self.policy(profile)
                self.write_fences(profile)
                (profile.state_dir / name).write_text("{}")
                self.assert_held(profile, policy, "bootstrap_prior_transaction_evidence_present")

    def test_symlink_hardlink_and_foreign_metadata_refuse(self):
        with tempfile.TemporaryDirectory() as temp:
            profile = self.make_profile(Path(temp))
            policy = self.policy(profile)
            self.write_fences(profile)
            marker = profile.state_dir / "workers-disabled"
            raw = marker.read_bytes()
            marker.unlink()
            marker.symlink_to(profile.state_dir / "maintenance")
            self.assert_held(profile, policy, "bootstrap_fence_marker_metadata_invalid")
            marker.unlink()
            marker.write_bytes(raw)
            marker.chmod(0o600)
            link = Path(temp) / "foreign-link"
            os.link(marker, link)
            self.assert_held(profile, policy, "bootstrap_fence_marker_metadata_invalid")
            link.unlink()
            marker.chmod(0o644)
            self.assert_held(profile, policy, "bootstrap_fence_marker_metadata_invalid")
            marker.chmod(0o600)

    def test_wrong_fence_bytes_and_wrong_maintenance_schema_refuse(self):
        with tempfile.TemporaryDirectory() as temp:
            profile = self.make_profile(Path(temp))
            policy = self.policy(profile)
            self.write_fences(profile)
            (profile.state_dir / "workers-disabled").write_bytes(
                b"schema=1;profile=production;workers=enabled\n")
            self.assert_held(profile, policy, "bootstrap_fence_marker_bytes_invalid")
        with tempfile.TemporaryDirectory() as temp:
            profile = self.make_profile(Path(temp))
            policy = self.policy(profile)
            self.write_fences(profile, maintenance=b'{"status":200}')
            self.assert_held(profile, policy, "bootstrap_fence_marker_bytes_invalid")

    def test_fence_path_outside_state_directory_refuses(self):
        with tempfile.TemporaryDirectory() as temp:
            profile = self.make_profile(Path(temp))
            policy = replace(self.policy(profile),
                             worker_disabled_marker=Path("/elsewhere/workers-disabled"))
            self.write_fences(profile)
            self.assert_held(profile, policy, "bootstrap_fence_path_invalid")

    def test_maintenance_fence_is_the_state_sentinel_not_the_policy_framework_path(self):
        payload = json.dumps({
            "except": [], "redirect": None, "refresh": None, "retry": None,
            "secret": None, "status": 503, "template": None,
        }, sort_keys=True, separators=(",", ":")).encode()
        with tempfile.TemporaryDirectory() as temp:
            profile = self.make_profile(Path(temp))
            policy = self.policy(profile)
            self.write_fences(profile)
            (profile.state_dir / "maintenance").unlink()
            # A valid closed-maintenance payload at the Phase B framework path
            # cannot satisfy the state-sentinel contract.
            self.mark(policy.maintenance_file, payload, mode=0o640,
                      gid=profile.php_fpm_gid)
            self.assert_held(profile, policy, "bootstrap_fence_marker_missing")
            # The state sentinel itself is the only accepted path.
            self.mark(profile.state_dir / "maintenance", payload, mode=0o640,
                      gid=profile.php_fpm_gid)
            self.check(profile, policy)
            # A symlink to the framework path is still not a state sentinel.
            (profile.state_dir / "maintenance").unlink()
            (profile.state_dir / "maintenance").symlink_to(policy.maintenance_file)
            self.assert_held(profile, policy, "bootstrap_fence_marker_metadata_invalid")

    def test_bootstrap_plan_accepts_the_measured_state_and_writes_only_a_hold_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            profile = self.make_profile(root)
            policy = self.policy(profile)
            self.write_fences(profile)
            raw = b"<?php // test migration"
            tree = {"database/migrations/2020_01_01_000001_old.php":
                    hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()}
            def query(credential, socket, sql, **kwargs):
                if sql == "SHOW GRANTS":
                    return GRANTS
                if sql.startswith("SELECT VERSION()"):
                    return f"8.4.11\t{UUID}\t{T.DATABASE}\t{credential['username']}@localhost\t3308\n".encode()
                return b"0\n"
            before = {p.name: p.read_bytes() for p in profile.state_dir.iterdir()}
            with patch.object(B, "_verify_directory_chain"), \
                 patch.object(B, "_verify_php_fpm_confinement"), \
                 patch.object(B, "_local_git_tree", return_value=tree), \
                 patch.object(B, "_bootstrap_git_blob", return_value=raw), \
                 patch.object(B, "_verify_primary_ci_and_reviews"), \
                 patch.object(B, "_load_phase_b_policy", return_value=policy), \
                 patch.object(B, "_verify_phase_b_fences", return_value="e" * 64), \
                 patch.object(B, "_verify_database_socket"), \
                 patch.object(B, "_policy_database_socket", return_value=SOCKET), \
                 patch.object(T, "_mysql_production_socket_query", side_effect=query), \
                 patch.object(B, "_current_release", side_effect=AssertionError("upgrade baseline used")), \
                 patch.object(B, "_execute_exact_migration", side_effect=AssertionError("mutation attempted")):
                result = B.bootstrap_plan(profile, invoking_uid=os.getuid(), application_sha=SHA)
            self.assertEqual(result.get("admission"), "PASS", result)
            self.assertEqual(result["result"], "HOLD")
            self.assertFalse(result["mutation_authorized"])
            receipts = list(profile.receipts_dir.iterdir())
            self.assertEqual(len(receipts), 1)
            self.assertEqual(json.loads(receipts[0].read_bytes())["operation"], "bootstrap-plan")
            after = {p.name: p.read_bytes() for p in profile.state_dir.iterdir()}
            self.assertEqual(before, after)
            self.assertEqual(len(list(profile.releases_dir.iterdir())), 0)
            self.assertFalse(profile.application_link.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
