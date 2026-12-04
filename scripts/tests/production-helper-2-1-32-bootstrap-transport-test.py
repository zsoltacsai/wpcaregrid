#!/usr/bin/env python3
"""Helper 2.1.32 production/restore transport identity dispatch proof.

The first-install observation must use the production socket while every
restore path keeps the isolated restore socket. These tests call the real
bootstrap observation and inspect the exact argv/defaults file of the real
transport; only ``subprocess.run`` is replaced (the same boundary the real
MySQL test uses). The transport helpers themselves are never monkeypatched.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location(
    "transaction_2128_transport", ROOT / "scripts/deployment_transaction_v2_1_32.py")
T = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = T
spec.loader.exec_module(T)

UUID = "ef801a91-dc7b-11f1-bfcc-606f0df39b2e"
TARGET = {"username": "app", "password": "synthetic-target"}
VERIFIER = {"username": "boot_verify", "password": "synthetic-verifier"}
GRANTS = b"GRANT SELECT, SHOW_ROUTINE, TRIGGER, EVENT ON *.* TO `boot_verify`@`localhost`\n"


class BootstrapTransportTests(unittest.TestCase):
    def setUp(self):
        self.profile = T.PROFILE
        self.database = T.DATABASE
        T.PROFILE = "production"
        T.DATABASE = "wpcg_prod_main"

    def tearDown(self):
        T.PROFILE = self.profile
        T.DATABASE = self.database

    def policy(self, **overrides):
        policy = SimpleNamespace(
            target_uuid_sha256=hashlib.sha256(UUID.encode()).hexdigest(),
            target_host="127.0.0.1", target_port=3308,
            credentials={"target": dict(TARGET), "bootstrap_verifier": dict(VERIFIER)},
        )
        for key, value in overrides.items():
            setattr(policy, key, value)
        return policy

    def fake_run(self, calls, grants=GRANTS):
        def run(argv, input=None, **kwargs):
            self.assertTrue(argv[0] == "/usr/bin/mysql")
            defaults = next(item for item in argv if item.startswith("--defaults-file="))
            path = defaults.split("=", 1)[1]
            self.assertRegex(path, r"^/proc/self/fd/[0-9]+$")
            fd = int(path.rsplit("/", 1)[1])
            raw = os.pread(fd, 8192, 0).decode("utf-8")
            match = re.search(r"^socket=(.+)$", raw, re.M)
            self.assertIsNotNone(match, raw)
            socket_path = match.group(1).strip('"')
            user = re.search(r"^user=(.+)$", raw, re.M).group(1).strip('"')
            sql = input.decode("utf-8") if isinstance(input, bytes) else str(input)
            calls.append({"socket": socket_path, "user": user, "sql": sql})
            self.assertIn("protocol=socket", raw)
            if sql == "SHOW GRANTS":
                stdout = grants
            elif sql.startswith("SELECT VERSION()"):
                stdout = (f"8.4.13\t{UUID}\twpcg_prod_main\t{user}@localhost\t3308\n").encode()
            else:
                stdout = b"0\n"
            return SimpleNamespace(returncode=0, stdout=stdout, stderr=b"")
        return run

    def test_real_observation_uses_only_the_production_socket_and_both_identities(self):
        calls = []
        with patch.object(T.subprocess, "run", side_effect=self.fake_run(calls)):
            baseline = T.bootstrap_empty_fingerprint(
                self.policy(), socket_path=T.PRODUCTION_DATABASE_SOCKET)
        self.assertEqual(baseline["kind"], "BOOTSTRAP_EMPTY_V1")
        self.assertEqual(baseline["objects"],
                         {"tables_and_views": 0, "triggers": 0, "events": 0, "routines": 0})
        self.assertTrue(calls)
        self.assertEqual({item["socket"] for item in calls}, {T.PRODUCTION_DATABASE_SOCKET})
        self.assertEqual({item["user"] for item in calls}, {TARGET["username"], VERIFIER["username"]})
        self.assertEqual(sum(item["sql"] == "SHOW GRANTS" for item in calls), 1)

    def test_verifier_must_still_prove_global_metadata_visibility(self):
        calls = []
        grants = b"GRANT SELECT ON *.* TO `boot_verify`@`localhost`\n"
        with patch.object(T.subprocess, "run", side_effect=self.fake_run(calls, grants=grants)):
            with self.assertRaisesRegex(T.TransactionRefused,
                                        "bootstrap_verifier_metadata_visibility_unproven"):
                T.bootstrap_empty_fingerprint(self.policy(), socket_path=T.PRODUCTION_DATABASE_SOCKET)
        self.assertEqual(calls[0]["socket"], T.PRODUCTION_DATABASE_SOCKET)

    def test_verifier_must_be_a_distinct_identity(self):
        calls = []
        policy = self.policy(credentials={"target": dict(TARGET), "bootstrap_verifier": dict(TARGET)})
        with self.assertRaisesRegex(T.TransactionRefused, "bootstrap_independent_verifier_required"):
            T.bootstrap_empty_fingerprint(policy, socket_path=T.PRODUCTION_DATABASE_SOCKET)
        self.assertEqual(calls, [])

    def test_restore_transport_still_accepts_only_the_restore_socket(self):
        with self.assertRaisesRegex(T.TransactionRefused, "phase2b_restore_socket_invalid"):
            T._mysql_socket_query(TARGET, T.PRODUCTION_DATABASE_SOCKET, "SELECT 1")
        with self.assertRaisesRegex(T.TransactionRefused, "bootstrap_production_socket_invalid"):
            T._mysql_production_socket_query(TARGET, T.PHASE2B_RESTORE_SOCKET, "SELECT 1")

    def test_defaults_files_name_their_exact_scope(self):
        restore_fd, restore_path = T._mysql_socket_defaults(TARGET, T.PHASE2B_RESTORE_SOCKET)
        try:
            restore_raw = os.pread(restore_fd, 8192, 0).decode("utf-8")
        finally:
            os.close(restore_fd)
        self.assertIn(f'socket="{T.PHASE2B_RESTORE_SOCKET}"', restore_raw)
        production_fd, production_path = T._mysql_production_socket_defaults(
            TARGET, T.PRODUCTION_DATABASE_SOCKET)
        try:
            production_raw = os.pread(production_fd, 8192, 0).decode("utf-8")
        finally:
            os.close(production_fd)
        self.assertIn(f'socket="{T.PRODUCTION_DATABASE_SOCKET}"', production_raw)
        self.assertRegex(restore_path, r"^/proc/self/fd/[0-9]+$")
        self.assertRegex(production_path, r"^/proc/self/fd/[0-9]+$")


if __name__ == "__main__":
    unittest.main(verbosity=2)
