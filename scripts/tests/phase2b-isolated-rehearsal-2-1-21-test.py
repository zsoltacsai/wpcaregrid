#!/usr/bin/env python3
"""Offline adversarial coverage for helper 2.1.21 / package 1.0.31.

Synthetic only: no host, VPS, SSH, database, secret or root operation is performed.
The suite pins the exact isolated Phase 2B route: the exact trigger pair and the
following definer verifier may run only on the isolated rehearsal schema through
the new production-phase2b-cli profile, while the target keeps the unchanged
DBA_HANDOFF_REQUIRED pause.
"""
from __future__ import annotations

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
sys.path.insert(0, str(ROOT))


def load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


CONTRACT = load("contract_2121", "scripts/deployment_environment_contract_2_1_21.py")
TRANSACTION = load("transaction_2121", "scripts/deployment_transaction_v2_1_21.py")
BACKEND = load("backend_2121", "scripts/deployment_backend_v2_1_21.py")

TRANSACTION.PROFILE = "production"
TRANSACTION.DATABASE = "wpcg_prod_main"
BACKEND.DATABASE = "wpcg_prod_main"
BACKEND.BOUND_ENVIRONMENT = SimpleNamespace(database_socket=CONTRACT.PRODUCTION_DATABASE_SOCKET)
PKG = ROOT / "deploy/php-fpm-confinement/1.0.31"
DEFINER = "wpcg_prod_trigger@localhost"
PAIR = tuple(item[0] for item in TRANSACTION.PHASE2B_MIGRATIONS)


def sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class ExactRouteTests(unittest.TestCase):
    def test_target_migration_verifies_production_socket_before_execution(self):
        profile = SimpleNamespace(test_only=False)
        release = Path("/synthetic/release")
        migration = {"name": "2026_11_02_000001_example", "sha256": "a" * 64}
        events = []
        with mock.patch.object(BACKEND, "_verify_database_socket",
                               side_effect=lambda _profile: events.append("socket")), \
                mock.patch.object(BACKEND, "_execute_exact_migration",
                                  side_effect=lambda *a, **k: events.append("migration") or True) as execute:
            result = BACKEND._execute_target_migration_verified(
                profile, release, migration=migration, policy=object())
        self.assertTrue(result)
        self.assertEqual(events, ["socket", "migration"])
        self.assertEqual(execute.call_args.args, (profile, release))
        self.assertEqual(execute.call_args.kwargs, {
            "migration": migration, "database": BACKEND.DATABASE,
            "isolated": False, "operation": "target", "policy": execute.call_args.kwargs["policy"]})

    def test_test_profile_target_migration_skips_host_socket_probe(self):
        profile = SimpleNamespace(test_only=True)
        with mock.patch.object(BACKEND, "_verify_database_socket",
                               side_effect=AssertionError("test profile must not inspect host")), \
                mock.patch.object(BACKEND, "_execute_exact_migration", return_value=True) as execute:
            self.assertTrue(BACKEND._execute_target_migration_verified(
                profile, Path("/synthetic/release"),
                migration={"name": "2026_11_02_000001_example", "sha256": "a" * 64}, policy=object()))
        execute.assert_called_once()

    def test_target_migration_socket_failure_prevents_migration_argv(self):
        profile = SimpleNamespace(test_only=False)
        with mock.patch.object(BACKEND, "_verify_database_socket",
                               side_effect=BACKEND.DeployRefused("database_socket_identity_mismatch")), \
                mock.patch.object(BACKEND, "_execute_exact_migration") as execute:
            with self.assertRaisesRegex(BACKEND.DeployRefused, "database_socket_identity_mismatch"):
                BACKEND._execute_target_migration_verified(
                    profile, Path("/synthetic/release"),
                    migration={"name": "2026_11_02_000001_example", "sha256": "a" * 64}, policy=object())
        execute.assert_not_called()

    def test_final_schema_cleanup_rechecks_socket_and_credential_before_drop(self):
        profile = SimpleNamespace(test_only=False)
        events = []
        with mock.patch.object(BACKEND, "_verify_isolated_database_socket",
                               side_effect=lambda: events.append("socket")), \
                mock.patch.object(BACKEND, "_phase2b_isolated_identity",
                                  side_effect=lambda _policy: events.append("isolated-identity")), \
                mock.patch.object(BACKEND, "cleanup_isolated_databases",
                                  side_effect=lambda *_a, **_k: events.append("drop-schemas")):
            BACKEND._cleanup_isolated_databases_verified(profile, object(), "a" * 32)
        self.assertEqual(events, ["socket", "isolated-identity", "drop-schemas"])

    def test_account_cleanup_rechecks_restore_socket_and_admin_identity(self):
        profile = SimpleNamespace(test_only=False)
        events = []
        with mock.patch.object(BACKEND, "_verify_isolated_database_socket",
                               side_effect=lambda: events.append("socket")), \
                mock.patch.object(BACKEND, "_phase2b_socket_identity",
                                  side_effect=lambda _policy: events.append("admin-identity")), \
                mock.patch.object(BACKEND, "_phase2b_admin_credential",
                                  return_value={"username": "admin", "password": "pw"}), \
                mock.patch.object(BACKEND, "_phase2b_account_present", return_value=False), \
                mock.patch.object(BACKEND, "_write_phase2b_journal",
                                  side_effect=lambda *a, **k: events.append("journal")), \
                mock.patch.object(BACKEND, "_phase2b_socket_query",
                                  side_effect=lambda _policy, _credential, sql, **_kw:
                                  events.append("drop" if sql.startswith("DROP USER") else "query") or b""):
            BACKEND._phase2b_cleanup_accounts(
                profile, object(), "a" * 32, schema_name="wpcg_prod_main_rehearsal_" + "a" * 32,
                expected_definer="phase2b_definer@localhost", pair_applied=2, definer_created=True)
        self.assertEqual(events[:2], ["socket", "admin-identity"])
        self.assertLess(events.index("admin-identity"), events.index("drop"))

    def test_isolated_transaction_queries_use_only_the_restore_socket(self):
        policy = SimpleNamespace(
            credentials={"isolated": {"username": "wpcg_prod_iso", "password": "isopw"},
                        "target": {"username": "wpcg_prod_app", "password": "targetpw"}},
            restore_host="127.0.0.1", restore_port=3309,
            restore_socket=CONTRACT.ISOLATED_DATABASE_SOCKET)
        with mock.patch.object(TRANSACTION, "_mysql_socket_query", return_value=b"1\n") as socket_query, \
                mock.patch.object(TRANSACTION, "_mysql_defaults",
                                  side_effect=AssertionError("TCP defaults must not be used")):
            result = TRANSACTION._mysql_query(
                policy, isolated=True, sql="SELECT 1", database="wpcg_prod_main_rehearsal_" + "a" * 32)
        self.assertEqual(result, b"1\n")
        socket_query.assert_called_once_with(
            policy.credentials["isolated"], CONTRACT.ISOLATED_DATABASE_SOCKET, "SELECT 1",
            database="wpcg_prod_main_rehearsal_" + "a" * 32, timeout=15.0, maximum=1_000_000)

    def test_isolated_restore_import_uses_only_the_pinned_socket(self):
        policy = SimpleNamespace(
            credentials={"isolated": {"username": "wpcg_prod_iso", "password": "isopw"}},
            restore_socket=CONTRACT.ISOLATED_DATABASE_SOCKET,
            restore_host="127.0.0.1", restore_port=3309)
        class FakeProcess:
            def __init__(self):
                self.stdout = mock.Mock()
            def wait(self, timeout=None):
                return 0
            def poll(self):
                return 0
            def kill(self):
                return None
        calls = []
        def fake_popen(argv, **kwargs):
            calls.append((argv, kwargs))
            return FakeProcess()
        with mock.patch.object(TRANSACTION, "_verify_backup_sql", return_value=("a" * 64, 10)), \
                mock.patch.object(TRANSACTION, "_mysql_query", return_value=b"0\n") as query, \
                mock.patch.object(TRANSACTION, "_mysql_defaults",
                                  side_effect=AssertionError("TCP defaults must not be used")), \
                mock.patch.object(TRANSACTION.subprocess, "Popen", side_effect=fake_popen):
            names = TRANSACTION.restore_backup_to_isolated(
                policy, Path("/synthetic/backup.sql.gz"), "a" * 32)
        self.assertEqual(names, ("wpcg_prod_main_restore_" + "a" * 32,
                                 "wpcg_prod_main_rehearsal_" + "a" * 32))
        self.assertEqual(query.call_count, 4)
        mysql_calls = [(argv, kwargs) for argv, kwargs in calls if argv[0] == "/usr/bin/mysql"]
        self.assertEqual(len(mysql_calls), 2)
        for argv, _kwargs in mysql_calls:
            self.assertTrue(any("/proc/self/fd/" in arg for arg in argv))
            self.assertNotIn("--protocol=tcp", argv)
            self.assertNotIn("--host", argv)
            self.assertNotIn("--port", argv)

    def test_isolated_data_fingerprint_dump_uses_only_the_pinned_socket(self):
        policy = SimpleNamespace(
            credentials={"isolated": {"username": "wpcg_prod_iso", "password": "isopw"}},
            restore_socket=CONTRACT.ISOLATED_DATABASE_SOCKET,
            restore_host="127.0.0.1", restore_port=3309)
        stdout_read, stdout_write = os.pipe()
        stderr_read, stderr_write = os.pipe()
        os.write(stdout_write, b"synthetic-dump")
        os.close(stdout_write)
        os.close(stderr_write)
        class FakeProcess:
            stdout = SimpleNamespace(fileno=lambda: stdout_read)
            stderr = SimpleNamespace(fileno=lambda: stderr_read)
            def wait(self, timeout=None):
                return 0
            def poll(self):
                return 0
            def kill(self):
                return None
        calls = []
        def fake_popen(argv, **kwargs):
            calls.append((argv, kwargs))
            return FakeProcess()
        try:
            with mock.patch.object(TRANSACTION, "_mysql_socket_defaults",
                                   wraps=TRANSACTION._mysql_socket_defaults) as socket_defaults, \
                    mock.patch.object(TRANSACTION, "_mysql_defaults",
                                      side_effect=AssertionError("TCP defaults must not be used")), \
                    mock.patch.object(TRANSACTION.subprocess, "Popen", side_effect=fake_popen):
                digest, size = TRANSACTION._database_data_fingerprint(
                    policy, database="wpcg_prod_main_rehearsal_" + "a" * 32,
                    isolated=True, table_names=["phase2b_rows"])
        finally:
            os.close(stdout_read)
            os.close(stderr_read)
        self.assertEqual(size, len(b"synthetic-dump"))
        self.assertEqual(digest, hashlib.sha256(b"synthetic-dump").hexdigest())
        socket_defaults.assert_called_once_with(policy.credentials["isolated"],
                                                CONTRACT.ISOLATED_DATABASE_SOCKET)
        argv = calls[0][0]
        self.assertIn("--protocol=socket", argv)
        self.assertIn("--socket=" + CONTRACT.ISOLATED_DATABASE_SOCKET, argv)
        self.assertNotIn("--host=127.0.0.1", argv)
        self.assertNotIn("--port=3309", argv)

    def test_phase2b_runner_is_isolated_only_and_target_runner_is_production_only(self):
        deploy = BACKEND._deploy_cli_commands()
        phase2b = BACKEND._phase2b_cli_commands()
        self.assertEqual(len(deploy), 2)
        self.assertEqual(len(phase2b), 1)
        target_script = deploy[1][2]
        isolated_script = phase2b[0][2]
        self.assertIn(CONTRACT.PRODUCTION_DATABASE_SOCKET, target_script)
        self.assertNotIn(CONTRACT.ISOLATED_DATABASE_SOCKET, target_script)
        self.assertIn(CONTRACT.ISOLATED_DATABASE_SOCKET, isolated_script)
        self.assertNotIn(CONTRACT.PRODUCTION_DATABASE_SOCKET, isolated_script)
        self.assertIn('database.connections.mysql.host","localhost', isolated_script)
        self.assertIn('database.connections.mysql.host","localhost', target_script)
        self.assertNotIn("WPCG_MYSQL_HOST", isolated_script)
        self.assertNotIn("WPCG_MYSQL_PORT", isolated_script)
        self.assertNotEqual(target_script, isolated_script)
        self.assertEqual({len(BACKEND.deploy_cli_cmdline_sha256()),
                          len(BACKEND.phase2b_cli_cmdline_sha256())}, {2, 1})

    def test_fixed_socket_runner_clears_db_url(self):
        for script in (BACKEND._phase2b_cli_commands()[0][2],
                       BACKEND._deploy_cli_commands()[1][2]):
            self.assertIn('database.connections.mysql.url",null', script)
            self.assertIn('database.connections.mysql.host","localhost', script)
            self.assertNotIn("WPCG_MYSQL_HOST", script)
            self.assertNotIn("WPCG_MYSQL_PORT", script)

    def test_profile_selection_uses_the_exact_new_transient_profile(self):
        command = BACKEND._phase2b_cli_commands()[0]
        profile = SimpleNamespace(name="production", php_fpm_uid=33, php_fpm_gid=33,
                                  shared_storage_dir=Path("/synthetic-shared"), test_only=False)
        with mock.patch.object(BACKEND, "BOUND_ENVIRONMENT",
                               SimpleNamespace(database_socket=CONTRACT.PRODUCTION_DATABASE_SOCKET,
                                               php_fpm_confinement=object())), \
                mock.patch.object(BACKEND.os, "geteuid", return_value=0), \
                mock.patch.object(BACKEND.pwd, "getpwuid", return_value=SimpleNamespace(pw_name="www-data")), \
                mock.patch.object(BACKEND.grp, "getgrgid", return_value=SimpleNamespace(gr_name="www-data")), \
                mock.patch.object(BACKEND, "_run_fixed", return_value=b"{}") as run_fixed, \
                mock.patch.object(BACKEND, "_verify_seccomp_launcher") as seccomp, \
                mock.patch.object(BACKEND, "_verify_php_fpm_confinement") as verify:
            BACKEND._run_as_php_fpm(profile, list(command), cwd=Path("/release"), timeout=1)
        argv = run_fixed.call_args.args[0]
        self.assertEqual(argv[:7], ["/usr/bin/setpriv", "--seccomp-filter",
                                    CONTRACT.SECCOMP_FILTER_PATH, "--no-new-privs",
                                    "--bounding-set=-all", "--inh-caps=-all",
                                    "--ambient-caps=-all"])
        self.assertEqual(argv[7:12], ["--reuid", "www-data", "--regid", "www-data",
                                      "--init-groups"])
        self.assertEqual(argv[12], "--")
        self.assertIn("/usr/bin/aa-exec", argv)
        self.assertNotIn("runuser", " ".join(argv))
        self.assertIn(CONTRACT.PHASE2B_CLI_PROFILE, argv)
        self.assertNotIn(CONTRACT.DEPLOY_CLI_PROFILE, argv)
        seccomp.assert_called_once_with()
        verify.assert_called_once_with(profile, allow_transients=False)

    def test_target_pair_is_refused_before_any_argv(self):
        policy = SimpleNamespace(credentials={"target": {"username": "wpcg_prod_app", "password": "x"},
                                              "isolated": {"username": "wpcg_prod_iso", "password": "y"}})
        profile = SimpleNamespace(expected_owner_uid=os.getuid())
        migration = {"name": PAIR[0], "sha256": "0" * 64}
        with mock.patch.object(BACKEND, "_run_as_php_fpm") as run:
            with self.assertRaisesRegex(BACKEND.DeployRefused, "phase2b_trigger_pair_target_refused"):
                BACKEND._execute_exact_migration(
                    profile, Path("/x"), migration=migration, database="wpcg_prod_main",
                    isolated=False, operation="target", policy=policy)
            run.assert_not_called()

    def test_isolated_rehearsal_uses_restore_socket_and_generated_credential(self):
        with tempfile.TemporaryDirectory() as temp:
            release = Path(temp)
            migration_dir = release / "database" / "migrations"
            migration_dir.mkdir(parents=True)
            name = "2026_11_02_000000_create_example_table"
            raw = b"<?php // synthetic\n"
            (migration_dir / f"{name}.php").write_bytes(raw)
            os.chmod(migration_dir / f"{name}.php", 0o644)
            migration = {"name": name, "sha256": hashlib.sha256(raw).hexdigest()}
            profile = SimpleNamespace(expected_owner_uid=os.getuid(), test_only=True)
            policy = SimpleNamespace(credentials={
                "isolated": {"username": "wpcg_prod_iso", "password": "isopw"}})
            credential = {"username": "wpcg_p2b_0123456789abcdef", "password": "temppw"}
            with mock.patch.object(BACKEND, "_run_as_php_fpm",
                                   return_value=json.dumps({"exit_code": 0}).encode()) as run:
                BACKEND._execute_exact_migration(
                    profile, release, migration=migration, database="wpcg_prod_main_rehearsal_" + "a" * 32,
                    isolated=True, operation="rehearsal", policy=policy, credential=credential)
            argv = run.call_args.args[1]
            env = run.call_args.kwargs["extra_env"]
            self.assertIn(CONTRACT.ISOLATED_DATABASE_SOCKET, argv[2])
            self.assertNotIn(CONTRACT.PRODUCTION_DATABASE_SOCKET, argv[2])
            self.assertEqual(env["WPCG_MYSQL_USER"], credential["username"])
            self.assertEqual(env["WPCG_MYSQL_PASSWORD"], credential["password"])
            self.assertNotIn("WPCG_MYSQL_HOST", env)
            self.assertNotIn("WPCG_MYSQL_PORT", env)

    def test_package_profile_and_binding_are_exact(self):
        pin = CONTRACT.confinement_pin()
        self.assertEqual(pin.package_version, "1.0.31")
        self.assertEqual(pin.service_source_package_version, "1.0.30")
        self.assertEqual(len(pin.file_sha256), 10)
        binding = CONTRACT.confinement_binding()
        self.assertEqual(binding["package_version"], "1.0.31")
        self.assertEqual(binding["service_source"]["package_version"], "1.0.30")
        self.assertEqual(binding["seccomp"], dict(CONTRACT.seccomp_binding()))
        self.assertEqual(set(binding["transients"]), set(CONTRACT.TRANSIENT_ROLES))
        self.assertEqual(set(binding["files"]), set(CONTRACT.CONFINEMENT_FILES))
        sums = {line.split("  ", 1)[1]: line.split("  ", 1)[0]
                for line in (PKG / "SHA256SUMS").read_text().splitlines()}
        self.assertEqual(hashlib.sha256((PKG / "SHA256SUMS").read_bytes()).hexdigest(),
                         pin.sha256sums_sha256)
        service_pkg = ROOT / "deploy/php-fpm-confinement/1.0.30"
        service_sums = {line.split("  ", 1)[1]: line.split("  ", 1)[0]
                        for line in (service_pkg / "SHA256SUMS").read_text().splitlines()}
        self.assertEqual(hashlib.sha256((service_pkg / "SHA256SUMS").read_bytes()).hexdigest(),
                         pin.service_source_sha256sums_sha256)
        profile_rel = {
            "/etc/apparmor.d/abstractions/wpcaregrid-php-fpm-common": "apparmor/abstractions/wpcaregrid-php-fpm-common",
            "/etc/apparmor.d/wpcaregrid-nginx": "apparmor/wpcaregrid-nginx",
            "/etc/apparmor.d/wpcaregrid-php-cli-production-build": "apparmor/wpcaregrid-php-cli-production-build",
            "/etc/apparmor.d/wpcaregrid-php-cli-production-deploy": "apparmor/wpcaregrid-php-cli-production-deploy",
            "/etc/apparmor.d/wpcaregrid-php-cli-production-phase2b": "apparmor/wpcaregrid-php-cli-production-phase2b",
            "/etc/apparmor.d/wpcaregrid-php-fpm-production": "apparmor/wpcaregrid-php-fpm-production",
        }
        service_rel = {
            "/etc/php/8.5/fpm-wpcaregrid-production/php-fpm.conf": "php-fpm/production/php-fpm.conf",
            "/etc/php/8.5/fpm-wpcaregrid-production/pool.d/wpcaregrid-production.conf": "php-fpm/production/pool.d/wpcaregrid-production.conf",
            "/etc/systemd/system/nginx.service.d/90-wpcaregrid-confinement.conf": "systemd/nginx.service.d/90-wpcaregrid-confinement.conf",
            "/etc/systemd/system/wpcaregrid-production-php8.5-fpm.service": "systemd/wpcaregrid-production-php8.5-fpm.service",
        }
        for target, relative in profile_rel.items():
            self.assertEqual(sums[relative], pin.file_sha256[target], target)
        for target, relative in service_rel.items():
            self.assertEqual(service_sums[relative], pin.file_sha256[target], target)
        self.assertEqual(set(profile_rel) | set(service_rel), set(pin.file_sha256))

    def test_new_profile_has_no_target_socket_tcp_or_credentials_grant(self):
        text = (PKG / "apparmor/wpcaregrid-php-cli-production-phase2b").read_text()
        self.assertIn("profile wpcaregrid-php-cli-production-phase2b", text)
        self.assertIn(CONTRACT.ISOLATED_DATABASE_SOCKET + " rw,", text)
        self.assertIn("audit deny " + CONTRACT.PRODUCTION_DATABASE_SOCKET, text)
        # 1.0.31 removes the measured audit-silencing `audit deny network inet*`
        # forms; the allowlist grants no inet/inet6 and netlink is denied by seccomp.
        self.assertNotIn("network inet", text.replace("network inet*", ""))
        self.assertNotIn("network netlink", text)
        self.assertIn("#include <abstractions/wpcaregrid-php-fpm-common>", text)
        self.assertNotIn("/etc/wpcaregrid-deploy/{,**} r", text.replace(
            "audit deny /etc/wpcaregrid-deploy/{,**} rwklm,", ""))
        self.assertNotIn("/var/lib/wpcaregrid-deploy/production/shared/.env r,",
                         text.replace("/var/lib/wpcaregrid-deploy/production/shared/.env r,", ""))

    def test_fpm_profile_never_reaches_the_restore_socket(self):
        fpm = (PKG / "apparmor/wpcaregrid-php-fpm-production").read_text()
        self.assertNotIn(CONTRACT.ISOLATED_DATABASE_SOCKET + " rw", fpm)
        common = (PKG / "apparmor/abstractions/wpcaregrid-php-fpm-common").read_text()
        self.assertIn("audit deny /proc/[0-9]*/environ r,", common)
        self.assertIn("audit deny ptrace,", common)


class IdentityAndLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tx_id = "a" * 32
        self.schema = "wpcg_prod_main_rehearsal_" + self.tx_id
        self.policy = SimpleNamespace(
            credentials={"isolated": {"username": "wpcg_prod_iso", "password": "isopw"},
                         "rehearsal_admin": {"username": "wpcg_p2b_admin", "password": "adminpw"}},
            restore_socket=CONTRACT.ISOLATED_DATABASE_SOCKET,
            isolated_uuid_sha256=sha("isolated-uuid"))
        self.profile = SimpleNamespace(expected_owner_uid=os.getuid(),
                                       state_dir=Path("/synthetic-state"))

    def test_socket_identity_accepts_only_exact_localhost_identity(self):
        def query(_policy, _credential, sql, **_kwargs):
            self.assertIn("CURRENT_USER", sql)
            return ("isolated-uuid\t" + CONTRACT.ISOLATED_DATABASE_SOCKET
                    + "\twpcg_p2b_admin@localhost\n").encode()
        with mock.patch.object(BACKEND, "_phase2b_socket_query", side_effect=query):
            BACKEND._phase2b_socket_identity(self.policy)
        for value in ("wpcg_p2b_admin@127.0.0.1", "wpcg_p2b_admin@%", "other@localhost"):
            with self.subTest(value=value), \
                    mock.patch.object(BACKEND, "_phase2b_socket_query",
                                      return_value=("isolated-uuid\t" + CONTRACT.ISOLATED_DATABASE_SOCKET
                                                    + f"\t{value}\n").encode()), \
                    self.assertRaisesRegex(BACKEND.DeployRefused,
                                           "phase2b_rehearsal_identity_mismatch"):
                BACKEND._phase2b_socket_identity(self.policy)
        with mock.patch.object(BACKEND, "_phase2b_socket_query",
                               return_value=("isolated-uuid\t/run/mysqld/other.sock\t"
                                             "wpcg_p2b_admin@localhost\n").encode()):
            with self.assertRaisesRegex(BACKEND.DeployRefused, "phase2b_rehearsal_socket_mismatch"):
                BACKEND._phase2b_socket_identity(self.policy)
        with mock.patch.object(BACKEND, "_phase2b_socket_query",
                               return_value=(sha("other") + "\t" + CONTRACT.ISOLATED_DATABASE_SOCKET
                                             + "\twpcg_p2b_admin@localhost\n").encode()):
            with self.assertRaisesRegex(BACKEND.DeployRefused, "phase2b_rehearsal_uuid_mismatch"):
                BACKEND._phase2b_socket_identity(self.policy)

    def test_tcp_style_credential_is_absent_and_admin_is_required(self):
        with self.assertRaisesRegex(BACKEND.DeployRefused, "phase2b_rehearsal_admin_unavailable"):
            BACKEND._phase2b_admin_credential(
                SimpleNamespace(credentials={"isolated": {"username": "a", "password": "b"}},
                                restore_socket=CONTRACT.ISOLATED_DATABASE_SOCKET))
        with self.assertRaisesRegex(BACKEND.DeployRefused, "phase2b_rehearsal_socket_unavailable"):
            BACKEND._phase2b_admin_credential(
                SimpleNamespace(credentials={"rehearsal_admin": {"username": "a", "password": "b"}},
                                restore_socket="/run/mysqld/wpcaregrid-production.sock"))

    def _journal(self, **overrides):
        user, host = BACKEND._phase2b_rehearsal_account(self.tx_id, DEFINER)
        value = {"schema": 2, "transaction_id": self.tx_id, "state": "PAIR_APPLIED",
                 "schema_name": self.schema, "definer": DEFINER, "definer_user": user,
                 "definer_host": host, "definer_created": True,
                 "pair_applied": 2, "cleanup_verified": False,
                 "updated_at": "2026-11-30T00:00:00+00:00"}
        value.update(overrides)
        return value

    def test_stale_journal_is_cleaned_before_recreation_and_never_persists_password(self):
        with tempfile.TemporaryDirectory() as temp:
            state = Path(temp)
            profile = SimpleNamespace(expected_owner_uid=os.getuid(), state_dir=state, test_only=True)
            path = state / f"phase2b-rehearsal-{self.tx_id}.json"
            path.write_text(json.dumps(self._journal()))
            os.chmod(path, 0o600)
            calls = []
            def query(_policy, credential, sql, **_kwargs):
                calls.append(sql)
                if sql.startswith("SELECT @@server_uuid"):
                    name = credential["username"]
                    return ("isolated-uuid\t" + CONTRACT.ISOLATED_DATABASE_SOCKET
                            + f"\t{name}@localhost\n").encode()
                if sql.startswith("SELECT COUNT(*) FROM mysql.user"):
                    return b"0\n"
                if sql.startswith("SELECT ID FROM information_schema.PROCESSLIST"):
                    return b"77\n"
                return b""
            with mock.patch.object(BACKEND, "_phase2b_socket_query", side_effect=query):
                rehearsal = BACKEND._begin_phase2b_rehearsal(
                    profile, self.policy, transaction_id=self.tx_id,
                    schema_name=self.schema, expected_definer=DEFINER)
            joined = "\n".join(calls)
            self.assertIn("KILL 77;", joined)
            self.assertIn("DROP USER IF EXISTS", joined)
            self.assertIn("CREATE USER", joined)
            self.assertIn("GRANT SUPER ON *.*", joined)
            self.assertTrue(rehearsal.password)
            self.assertEqual(rehearsal.definer_user, "wpcg_prod_trigger")
            self.assertEqual(rehearsal.credential,
                             {"username": "wpcg_prod_trigger", "password": rehearsal.password})
            journal = json.loads(path.read_text())
            self.assertNotIn("password", journal)
            self.assertNotIn(rehearsal.password, path.read_text())

    def test_preexisting_account_refuses_rehearsal(self):
        with tempfile.TemporaryDirectory() as temp:
            profile = SimpleNamespace(expected_owner_uid=os.getuid(), state_dir=Path(temp), test_only=True)
            def query(_policy, credential, sql, **_kwargs):
                if sql.startswith("SELECT @@server_uuid"):
                    name = credential["username"]
                    return ("isolated-uuid\t" + CONTRACT.ISOLATED_DATABASE_SOCKET
                            + f"\t{name}@localhost\n").encode()
                if sql.startswith("SELECT COUNT(*) FROM mysql.user"):
                    return b"1\n"
                return b""
            with mock.patch.object(BACKEND, "_phase2b_socket_query", side_effect=query):
                with self.assertRaisesRegex(BACKEND.DeployRefused,
                                            "phase2b_rehearsal_account_preexisting"):
                    BACKEND._begin_phase2b_rehearsal(
                        profile, self.policy, transaction_id=self.tx_id,
                        schema_name=self.schema, expected_definer=DEFINER)

    def test_cleanup_failure_is_fail_closed_and_journal_is_failed(self):
        with tempfile.TemporaryDirectory() as temp:
            state = Path(temp)
            profile = SimpleNamespace(expected_owner_uid=os.getuid(), state_dir=state, test_only=True)
            rehearsal = BACKEND.Phase2BRehearsal(
                transaction_id=self.tx_id, schema_name=self.schema, definer=DEFINER,
                definer_user="wpcg_prod_trigger", definer_host="localhost", password="temppw")
            def query(_policy, _credential, sql, **_kwargs):
                if sql.startswith("SELECT ID FROM information_schema.PROCESSLIST"):
                    return b""
                if sql.startswith("DROP USER"):
                    return b""
                if sql.startswith("SELECT COUNT(*) FROM mysql.user"):
                    return b"1\n"
                return b""
            with mock.patch.object(BACKEND, "_phase2b_socket_query", side_effect=query):
                with self.assertRaisesRegex(BACKEND.DeployRefused,
                                            "phase2b_rehearsal_cleanup_unverified"):
                    BACKEND._finish_phase2b_rehearsal(
                        profile, self.policy, rehearsal, pair_applied=2, verified=True)
            journal = json.loads((state / f"phase2b-rehearsal-{self.tx_id}.json").read_text())
            self.assertEqual(journal["state"], "FAILED")
            self.assertFalse(journal["cleanup_verified"])
            self.assertNotIn("temppw", json.dumps(journal))

    def test_cleanup_terminates_sessions_drops_exact_account_and_writes_cleaned(self):
        with tempfile.TemporaryDirectory() as temp:
            state = Path(temp)
            profile = SimpleNamespace(expected_owner_uid=os.getuid(), state_dir=state, test_only=True)
            rehearsal = BACKEND.Phase2BRehearsal(
                transaction_id=self.tx_id, schema_name=self.schema, definer=DEFINER,
                definer_user="wpcg_prod_trigger", definer_host="localhost", password="temppw")
            calls = []
            def query(_policy, _credential, sql, **_kwargs):
                calls.append(sql)
                if sql.startswith("SELECT ID FROM information_schema.PROCESSLIST"):
                    return b"11\n12\n"
                if sql.startswith("SELECT COUNT(*) FROM mysql.user"):
                    return b"0\n"
                return b""
            with mock.patch.object(BACKEND, "_phase2b_socket_query", side_effect=query):
                BACKEND._finish_phase2b_rehearsal(
                    profile, self.policy, rehearsal, pair_applied=2, verified=True)
            joined = "\n".join(calls)
            self.assertIn("KILL 11;", joined)
            self.assertIn("KILL 12;", joined)
            self.assertIn("DROP USER IF EXISTS 'wpcg_prod_trigger'@'localhost'", joined)
            self.assertNotIn("wpcg_p2b_", joined)
            journal = json.loads((state / f"phase2b-rehearsal-{self.tx_id}.json").read_text())
            self.assertEqual(journal["state"], "CLEANED")
            self.assertTrue(journal["cleanup_verified"])

    def test_prepared_journal_never_drops_an_account_it_did_not_create(self):
        calls = []
        def query(_policy, _credential, sql, **_kwargs):
            calls.append(sql)
            if sql.startswith("SELECT ID FROM information_schema.PROCESSLIST"):
                return b""
            if sql.startswith("SELECT COUNT(*) FROM mysql.user"):
                return b"1\n"  # the definer exists although this run did not create it
            return b""
        with tempfile.TemporaryDirectory() as temp, \
                mock.patch.object(BACKEND, "_phase2b_socket_query", side_effect=query):
            with self.assertRaisesRegex(BACKEND.DeployRefused,
                                        "phase2b_rehearsal_cleanup_unverified"):
                BACKEND._phase2b_cleanup_accounts(
                    SimpleNamespace(expected_owner_uid=os.getuid(), state_dir=Path(temp), test_only=True),
                    self.policy, self.tx_id, schema_name=self.schema,
                    expected_definer=DEFINER, pair_applied=0, definer_created=False)
        self.assertFalse(any(sql.startswith("DROP USER") for sql in calls))

    def test_begin_journals_prepared_before_creating_anything(self):
        events = []
        def writer(_profile, _transaction_id, *, state, **_kwargs):
            events.append(("journal", state))
        def query(_policy, credential, sql, **_kwargs):
            if sql.startswith("SELECT @@server_uuid"):
                name = credential["username"]
                return ("isolated-uuid\t" + CONTRACT.ISOLATED_DATABASE_SOCKET
                        + f"\t{name}@localhost\n").encode()
            if sql.startswith("SELECT COUNT(*)"):
                return b"0\n"
            events.append(("sql", sql.split()[0]))
            return b""
        with tempfile.TemporaryDirectory() as temp, \
                mock.patch.object(BACKEND, "_phase2b_socket_query", side_effect=query), \
                mock.patch.object(BACKEND, "_write_phase2b_journal", side_effect=writer):
            BACKEND._begin_phase2b_rehearsal(
                SimpleNamespace(expected_owner_uid=os.getuid(), state_dir=Path(temp), test_only=True),
                self.policy, transaction_id=self.tx_id, schema_name=self.schema,
                expected_definer=DEFINER)
        first = next(index for index, event in enumerate(events)
                     if event == ("journal", "PREPARED"))
        first_create = next(index for index, event in enumerate(events)
                            if event == ("sql", "CREATE"))
        self.assertLess(first, first_create)

    def test_journal_identity_is_transaction_schema_and_definer_bound(self):
        bad = [
            self._journal(transaction_id="b" * 32),
            self._journal(schema_name="wpcg_prod_main_rehearsal_" + "b" * 32),
            self._journal(definer="wpcg_prod_trigger@127.0.0.1"),
            self._journal(definer_user="wpcg_p2b_other"),
            self._journal(password="plaintext"),
        ]
        for journal in bad:
            with self.subTest(journal=journal), self.assertRaises(BACKEND.DeployRefused):
                BACKEND._phase2b_journal_validate(
                    journal, transaction_id=self.tx_id, schema_name=self.schema,
                    expected_definer=DEFINER)

    def test_verifier_accepts_only_exactly_six_before_rows_with_the_approved_definer(self):
        rehearsal = BACKEND.Phase2BRehearsal(
            transaction_id=self.tx_id, schema_name=self.schema, definer=DEFINER,
            definer_user="wpcg_prod_trigger", definer_host="localhost", password="temppw")
        rows = []
        for table in BACKEND._PHASE2B_TRIGGER_TABLES:
            for event in BACKEND._PHASE2B_TRIGGER_EVENTS:
                rows.append(f"{table}_immutable_{event.lower()}\t{table}\t{event}\tBEFORE\t{DEFINER}")
        good = ("\n".join(rows) + "\n").encode()
        with mock.patch.object(BACKEND, "_phase2b_socket_query", return_value=good) as query:
            inventory = BACKEND._verify_phase2b_rehearsal(self.policy, rehearsal)
        self.assertEqual(query.call_args.args[1], rehearsal.credential)
        self.assertEqual(len(inventory), 6)
        mutations = [
            good.replace(DEFINER.encode(), b"wpcg_prod_app@localhost"),
            b"\n".join(good.splitlines()[:-1]) + b"\n",
            good + b"extra\tx\tINSERT\tBEFORE\t" + DEFINER.encode() + b"\n",
            good.replace(b"\tBEFORE\t", b"\tAFTER\t"),
            good.replace(b"\tINSERT\t", b"\tDELETE\t", 1),
        ]
        for mutated in mutations:
            with self.subTest(mutated=mutated[:40]), \
                    mock.patch.object(BACKEND, "_phase2b_socket_query", return_value=mutated), \
                    self.assertRaises(BACKEND.DeployRefused):
                BACKEND._verify_phase2b_rehearsal(self.policy, rehearsal)


    def test_isolated_credential_and_pair_credential_identities_are_exact(self):
        def query(_policy, credential, sql, **_kwargs):
            self.assertIn("CURRENT_USER", sql)
            return ("isolated-uuid\t" + CONTRACT.ISOLATED_DATABASE_SOCKET
                    + f"\t{credential['username']}@localhost\n").encode()
        with mock.patch.object(BACKEND, "_phase2b_socket_query", side_effect=query):
            BACKEND._phase2b_isolated_identity(self.policy)
            rehearsal = BACKEND.Phase2BRehearsal(
                transaction_id=self.tx_id, schema_name=self.schema, definer=DEFINER,
                definer_user="wpcg_prod_trigger", definer_host="localhost", password="generated")
            BACKEND._phase2b_execution_identity(self.policy, rehearsal)
        for value, code in ((f"wpcg_prod_iso@127.0.0.1", "phase2b_isolated_identity_mismatch"),
                            ("wpcg_prod_iso@%", "phase2b_isolated_identity_mismatch"),
                            ("other@localhost", "phase2b_isolated_identity_mismatch")):
            with self.subTest(value=value), \
                    mock.patch.object(BACKEND, "_phase2b_socket_query",
                                      return_value=("isolated-uuid\t"
                                                    + CONTRACT.ISOLATED_DATABASE_SOCKET
                                                    + f"\t{value}\n").encode()), \
                    self.assertRaisesRegex(BACKEND.DeployRefused, f"^{code}$"):
                BACKEND._phase2b_isolated_identity(self.policy)
        rehearsal = BACKEND.Phase2BRehearsal(
            transaction_id=self.tx_id, schema_name=self.schema, definer=DEFINER,
            definer_user="wpcg_prod_trigger", definer_host="localhost", password="generated")
        with mock.patch.object(BACKEND, "_phase2b_socket_query",
                               return_value=("isolated-uuid\t" + CONTRACT.ISOLATED_DATABASE_SOCKET
                                             + "\twpcg_prod_app@localhost\n").encode()), \
                self.assertRaisesRegex(BACKEND.DeployRefused,
                                       "phase2b_rehearsal_definer_identity_mismatch"):
            BACKEND._phase2b_execution_identity(self.policy, rehearsal)

    def test_restore_socket_is_verified_before_any_admin_query(self):
        profile = SimpleNamespace(expected_owner_uid=os.getuid(), state_dir=Path("/synthetic"),
                                  test_only=False)
        def denied():
            raise BACKEND.DeployRefused("isolated_database_socket_invalid")
        with mock.patch.object(BACKEND, "_verify_isolated_database_socket", side_effect=denied), \
                mock.patch.object(BACKEND, "_phase2b_socket_query") as query:
            with self.assertRaisesRegex(BACKEND.DeployRefused,
                                        "isolated_database_socket_invalid"):
                BACKEND._begin_phase2b_rehearsal(
                    profile, self.policy, transaction_id=self.tx_id,
                    schema_name=self.schema, expected_definer=DEFINER)
        query.assert_not_called()

    def test_prepared_crash_window_never_drops_an_unrecorded_account(self):
        with tempfile.TemporaryDirectory() as temp:
            state = Path(temp)
            path = state / f"phase2b-rehearsal-{self.tx_id}.json"
            path.write_text(json.dumps(self._journal(
                state="PREPARED", definer_created=False, pair_applied=0)))
            os.chmod(path, 0o600)
            calls = []
            def query(_policy, credential, sql, **_kwargs):
                calls.append(sql)
                if sql.startswith("SELECT @@server_uuid"):
                    return ("isolated-uuid\t" + CONTRACT.ISOLATED_DATABASE_SOCKET
                            + f"\t{credential['username']}@localhost\n").encode()
                if sql.startswith("SELECT COUNT(*) FROM mysql.user"):
                    return b"1\n"
                return b""
            with mock.patch.object(BACKEND, "_phase2b_socket_query", side_effect=query):
                with self.assertRaisesRegex(BACKEND.DeployRefused,
                                            "phase2b_rehearsal_cleanup_unverified"):
                    BACKEND._begin_phase2b_rehearsal(
                        SimpleNamespace(expected_owner_uid=os.getuid(), state_dir=state,
                                        test_only=True),
                        self.policy, transaction_id=self.tx_id, schema_name=self.schema,
                        expected_definer=DEFINER)
            self.assertFalse(any(sql.startswith("DROP USER") for sql in calls))
            journal = json.loads(path.read_text())
            self.assertEqual(journal["state"], "FAILED")
            self.assertFalse(journal["definer_created"])


class IsolatedSocketVerificationTests(unittest.TestCase):
    """The restore socket itself is proven root-side before any admin query."""

    def setUp(self):
        import socket as socket_module
        import shutil
        self.socket_module = socket_module
        self.shutil = shutil
        self.tmp = Path(tempfile.mkdtemp())
        self.proc = self.tmp / "proc"
        (self.proc / "net").mkdir(parents=True)
        self.path = self.tmp / CONTRACT.ISOLATED_DATABASE_SOCKET.lstrip("/")
        self.path.parent.mkdir(parents=True)
        self.listener = socket_module.socket(socket_module.AF_UNIX, socket_module.SOCK_STREAM)
        self.listener.bind(str(self.path))
        self.proc_pid = self.proc / "4100"
        (self.proc_pid / "fd").mkdir(parents=True)
        os.symlink("/usr/sbin/mysqld", self.proc_pid / "exe")
        os.symlink("socket:[4242]", self.proc_pid / "fd/0")
        self.unit = {"Id": CONTRACT.ISOLATED_DATABASE_UNIT, "LoadState": "loaded",
                     "ActiveState": "active", "MainPID": "4100"}

    def tearDown(self):
        self.listener.close()
        self.shutil.rmtree(self.tmp)

    def check(self):
        table = ("Num       RefCount Protocol Flags    Type St Inode Path\n"
                 f"0000000000000000: 00000002 00000000 00010000 0001 01 4242 "
                 f"{CONTRACT.ISOLATED_DATABASE_SOCKET}\n")
        with mock.patch.object(BACKEND, "DATABASE_SOCKET_ROOT", self.tmp), \
                mock.patch.object(BACKEND, "CONFINEMENT_PROC_ROOT", self.proc), \
                mock.patch.object(BACKEND, "_read_host_text", return_value=table), \
                mock.patch.object(BACKEND.pwd, "getpwnam",
                                  return_value=SimpleNamespace(pw_uid=os.getuid())), \
                mock.patch.object(BACKEND, "_systemd_properties", return_value=self.unit):
            BACKEND._verify_isolated_database_socket()

    def test_exact_restore_socket_and_owner_pass(self):
        self.check()

    def test_production_wrapper_keeps_the_production_contract(self):
        profile = SimpleNamespace(expected_owner_uid=os.getuid())
        with mock.patch.object(BACKEND, "BOUND_ENVIRONMENT",
                               SimpleNamespace(database_socket=CONTRACT.PRODUCTION_DATABASE_SOCKET)), \
                mock.patch.object(BACKEND, "_verify_mysql_socket") as check:
            BACKEND._verify_database_socket(profile)
        check.assert_called_once_with(
            CONTRACT.PRODUCTION_DATABASE_SOCKET, unit=CONTRACT.PRODUCTION_DATABASE_UNIT,
            executable=CONTRACT.PRODUCTION_DATABASE_EXECUTABLE, prefix="database_socket")

    def test_wrong_unit_or_listener_owner_is_refused(self):
        self.unit["ActiveState"] = "inactive"
        with self.assertRaisesRegex(BACKEND.DeployRefused,
                                    "isolated_database_socket_owner_mismatch"):
            self.check()
        self.unit["ActiveState"] = "active"
        os.unlink(self.proc_pid / "fd/0")
        os.symlink("socket:[5353]", self.proc_pid / "fd/0")
        with self.assertRaisesRegex(BACKEND.DeployRefused,
                                    "isolated_database_socket_owner_mismatch"):
            self.check()

    def test_wrong_socket_path_is_refused(self):
        table = ("Num       RefCount Protocol Flags    Type St Inode Path\n"
                 f"0000000000000000: 00000002 00000000 00010000 0001 01 4242 "
                 f"{CONTRACT.PRODUCTION_DATABASE_SOCKET}\n")
        with mock.patch.object(BACKEND, "DATABASE_SOCKET_ROOT", self.tmp), \
                mock.patch.object(BACKEND, "CONFINEMENT_PROC_ROOT", self.proc), \
                mock.patch.object(BACKEND, "_read_host_text", return_value=table), \
                mock.patch.object(BACKEND.pwd, "getpwnam",
                                  return_value=SimpleNamespace(pw_uid=os.getuid())), \
                mock.patch.object(BACKEND, "_systemd_properties", return_value=self.unit):
            with self.assertRaisesRegex(BACKEND.DeployRefused,
                                        "isolated_database_socket_listener_invalid"):
                BACKEND._verify_isolated_database_socket()


class TargetBoundaryTests(unittest.TestCase):
    def _transaction(self):
        identity = TRANSACTION.TransactionIdentity(
            application_sha="a" * 40, previous_sha="b" * 40, artifact_sha256="c" * 64,
            backup_sha256="d" * 64,
            backup_filename="production-" + "a" * 40 + "-1-abcdef12.sql.gz",
            mysql_uuid_sha256="e" * 64, migrations=(*PAIR, "2026_11_16_000001_after_trigger_boundary"))
        tx = TRANSACTION.DatabaseReleaseTransaction(Path("/synthetic-state"), identity)
        tx._lock_fd = 1
        tx._state = tx._new_state()
        tx._state["state"] = "FENCES_CLOSED"
        tx._state["evidence"] = {
            "RESTORE_REHEARSAL_VERIFIED": {
                "target_schema_sha256": "1" * 64, "target_ledger_sha256": "2" * 64,
                "target_data_sha256": "3" * 64}}
        tx._persist = lambda state, **_kw: setattr(tx, "_state", state)
        return tx

    def test_target_still_pauses_at_exact_pair_and_cannot_cross(self):
        tx = self._transaction()
        expected = {name: {"schema_sha256": "4" * 64, "ledger_sha256": "5" * 64,
                           "data_sha256": "6" * 64} for name in tx.identity.migrations}
        before = {"schema_sha256": "1" * 64, "ledger_sha256": "2" * 64,
                  "data_sha256": "3" * 64, "migrations": []}
        with self.assertRaisesRegex(TRANSACTION.TransactionRefused, "phase2b_dba_handoff_required"):
            tx.apply_rehearsed_migrations(expected_after=expected, observe=lambda: before,
                                          apply_one=lambda _name: self.fail("crossed the pair"))
        self.assertEqual(tx.state["state"], "DBA_HANDOFF_REQUIRED")
        self.assertEqual(tx.state["migration_cursor"], 0)
        self.assertEqual(tx.state["evidence"]["DBA_HANDOFF_REQUIRED"]["migration_expected_after"],
                         [expected[name] for name in PAIR])


class BackendRehearsalIntegrationTests(unittest.TestCase):
    """The backend loop reaches the pair and verifier only on the isolated schema."""

    def test_verifier_only_release_accepts_valid_distinct_definer_before_target_work(self):
        profile = SimpleNamespace(
            state_dir=Path("/synthetic-state"), phase_b_policy_file=Path("/synthetic/policy.json"),
            phase_b_policy_sha256="f" * 64,
        )
        policy = SimpleNamespace(credentials={"target": {"username": "wpcg_prod_app"}})
        verifier = [{"name": BACKEND.PHASE2B_DEFINER_VERIFIER_MIGRATION, "sha256": "d" * 64}]
        with mock.patch.object(BACKEND, "_load_phase_b_policy", return_value=policy), \
                mock.patch.object(BACKEND, "_phase2b_expected_definer",
                                  return_value="wpcg_prod_trigger@localhost") as definer, \
                mock.patch.object(BACKEND, "_verify_phase_b_fences",
                                  side_effect=BACKEND.DeployRefused("stop-after-preflight")) as fences, \
                mock.patch.object(BACKEND, "database_fingerprint") as fingerprint, \
                mock.patch.object(BACKEND, "create_database_backup") as backup:
            with self.assertRaisesRegex(BACKEND.DeployRefused, "stop-after-preflight"):
                BACKEND._prepare_phase_b_database(
                    profile, Path("/release"), previous_sha="b" * 40,
                    application_sha="a" * 40, artifact_sha256="c" * 64, migrations=verifier)
        definer.assert_called_once_with(profile)
        fences.assert_called_once_with(profile, policy)
        fingerprint.assert_not_called()
        backup.assert_not_called()

    def test_unrelated_migration_does_not_read_or_require_phase2b_definer(self):
        profile = SimpleNamespace(
            state_dir=Path("/synthetic-state"), phase_b_policy_file=Path("/synthetic/policy.json"),
            phase_b_policy_sha256="f" * 64,
        )
        policy = SimpleNamespace(credentials={"target": {"username": "wpcg_prod_app"}})
        unrelated = [{"name": "2026_11_16_000001_unrelated_migration", "sha256": "e" * 64}]
        with mock.patch.object(BACKEND, "_load_phase_b_policy", return_value=policy), \
                mock.patch.object(BACKEND, "_phase2b_expected_definer",
                                  side_effect=AssertionError("unrelated migration required a definer")) as definer, \
                mock.patch.object(BACKEND, "_verify_phase_b_fences",
                                  side_effect=BACKEND.DeployRefused("stop-after-preflight")) as fences:
            with self.assertRaisesRegex(BACKEND.DeployRefused, "stop-after-preflight"):
                BACKEND._prepare_phase_b_database(
                    profile, Path("/release"), previous_sha="b" * 40,
                    application_sha="a" * 40, artifact_sha256="c" * 64, migrations=unrelated)
        definer.assert_not_called()
        fences.assert_called_once_with(profile, policy)

    def test_verifier_only_release_preflights_definer_before_backup_or_target_ddl(self):
        profile = SimpleNamespace(
            state_dir=Path("/synthetic-state"), phase_b_policy_file=Path("/synthetic/policy.json"),
            phase_b_policy_sha256="f" * 64,
        )
        policy = SimpleNamespace(credentials={"target": {"username": "wpcg_prod_app"}})
        verifier = [{"name": BACKEND.PHASE2B_DEFINER_VERIFIER_MIGRATION, "sha256": "d" * 64}]
        with mock.patch.object(BACKEND, "_load_phase_b_policy", return_value=policy), \
                mock.patch.object(BACKEND, "_phase2b_expected_definer",
                                  side_effect=BACKEND.DeployRefused("phase2b_definer_unavailable")) as definer, \
                mock.patch.object(BACKEND, "_require_phase2b_definer_distinct_from_target") as distinct, \
                mock.patch.object(BACKEND, "database_fingerprint") as fingerprint, \
                mock.patch.object(BACKEND, "create_database_backup") as backup, \
                mock.patch.object(BACKEND, "_execute_exact_migration") as execute:
            with self.assertRaisesRegex(BACKEND.DeployRefused, "phase2b_definer_unavailable"):
                BACKEND._prepare_phase_b_database(
                    profile, Path("/release"), previous_sha="b" * 40,
                    application_sha="a" * 40, artifact_sha256="c" * 64, migrations=verifier)
        definer.assert_called_once_with(profile)
        distinct.assert_not_called()
        fingerprint.assert_not_called()
        backup.assert_not_called()
        execute.assert_not_called()

    def test_prepare_phase_b_runs_pair_and_verifier_isolated_then_cleans_up(self):
        transaction_id = "a" * 32
        state_dir = Path("/synthetic-state")
        profile = SimpleNamespace(
            state_dir=state_dir, test_only=False, mysql_server_uuid_sha256="e" * 64,
            phase_b_policy_file=Path("/synthetic/policy.json"), phase_b_policy_sha256="f" * 64,
            shared_storage_dir=Path("/synthetic-shared"), expected_owner_uid=os.getuid())
        policy = SimpleNamespace(
            credentials={"target": {"username": "wpcg_prod_app", "password": "t"},
                         "isolated": {"username": "wpcg_prod_iso", "password": "i"},
                         "rehearsal_admin": {"username": "wpcg_p2b_admin", "password": "a"}},
            restore_socket=CONTRACT.ISOLATED_DATABASE_SOCKET,
            backup_directory=Path("/synthetic-backups"))
        migrations = [
            {"name": "2026_11_01_000001_before_pair", "sha256": "1" * 64},
            {"name": PAIR[0], "sha256": TRANSACTION.PHASE2B_MIGRATIONS[0][1]},
            {"name": PAIR[1], "sha256": TRANSACTION.PHASE2B_MIGRATIONS[1][1]},
            {"name": "2026_11_16_000001_after_trigger_boundary", "sha256": "4" * 64},
        ]
        rehearsal_name = "wpcg_prod_main_rehearsal_" + transaction_id
        restore_name = "wpcg_prod_main_restore_" + transaction_id

        class FakeTransaction:
            def __init__(self, _state_dir, identity):
                self.transaction_id = transaction_id
                self.identity = identity
                self.state = {"state": "PREPARED", "evidence": {}, "migration_cursor": 0}
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return None
            def advance(self, name, evidence):
                self.state = {"state": name, "state_evidence": evidence,
                              "evidence": {**self.state.get("evidence", {}), name: evidence},
                              "migration_cursor": 0}
            @classmethod
            def find_unfinished_for_release(cls, *_args, **_kwargs):
                return None

        target = {"schema_sha256": "b" * 64, "ledger_sha256": "c" * 64,
                  "data_sha256": "d" * 64, "migrations": [], "mysql_uuid_sha256": "e" * 64}
        restored = {"schema_sha256": "b" * 64, "ledger_sha256": "c" * 64,
                    "data_sha256": "d" * 64, "migrations": [], "mysql_uuid_sha256": "e" * 64}
        ledger = []
        states = []
        counter = {"n": 0}
        all_names = [m["name"] for m in migrations]
        rehearsal_fps = [{"schema_sha256": "b" * 64, "ledger_sha256": "c" * 64,
                          "data_sha256": "d" * 64, "migrations": []}]
        for index, name in enumerate(all_names, start=1):
            ledger = [*ledger, name]
            rehearsal_fps.append({"schema_sha256": hashlib.sha256(f"s{index}".encode()).hexdigest(),
                                  "ledger_sha256": hashlib.sha256(f"l{index}".encode()).hexdigest(),
                                  "data_sha256": "d" * 64, "migrations": list(ledger)})

        def fingerprint(_policy, *, database, isolated):
            if not isolated:
                return dict(target)
            if database == restore_name:
                return dict(restored)
            index = counter["n"]
            counter["n"] += 1
            return dict(rehearsal_fps[min(index, len(rehearsal_fps) - 1)])

        execution = []
        socket_order = []
        def execute(_profile, _release, *, migration, database, isolated, operation, policy,
                    credential=None):
            execution.append((migration["name"], isolated, credential))
            return "receipt-" + migration["name"]

        rejection = []
        def begin(*_args, **_kwargs):
            return BACKEND.Phase2BRehearsal(
                transaction_id=transaction_id, schema_name=rehearsal_name,
                definer=DEFINER, definer_user="wpcg_prod_trigger", definer_host="localhost",
                password="generated")

        def verify(*_args, **_kwargs):
            rejection.append(("verify", [name for name, _i, _c in execution]))
            return [{"name": f"t{i}", "definer": DEFINER} for i in range(6)]

        def finish(_profile, _policy, _rehearsal, *, pair_applied, verified):
            rejection.append(("finish", pair_applied, verified))

        with mock.patch.multiple(
                BACKEND,
                DatabaseReleaseTransaction=FakeTransaction,
                TransactionIdentity=lambda **kwargs: SimpleNamespace(**kwargs),
                create_database_backup=lambda *_a, **_k: (Path("/synthetic-backups/b.sql.gz"), "9" * 64),
                _load_phase_b_policy=lambda _profile: policy,
                _phase2b_expected_definer=lambda _profile: DEFINER,
                _require_phase2b_definer_distinct_from_target=lambda *_a, **_k: None,
                _verify_phase_b_fences=lambda *_a, **_k: "fences",
                _verify_isolated_database_socket=lambda: socket_order.append("socket-verified"),
                _phase2b_isolated_identity=lambda _policy: socket_order.append("isolated-identity"),
                _phase2b_execution_identity=lambda _policy, _rehearsal: socket_order.append("definer-identity"),
                cleanup_isolated_databases=lambda *_a, **_k: socket_order.append("cleanup"),
                restore_backup_to_isolated=lambda *_a, **_k: (restore_name, rehearsal_name),
                database_fingerprint=fingerprint,
                _begin_phase2b_rehearsal=begin,
                _verify_phase2b_rehearsal=verify,
                _finish_phase2b_rehearsal=finish,
                _execute_exact_migration=execute,
                _ensure_maintenance_gate_closed=lambda _profile: (Path("/down"), 1, "g" * 64),
                _write_phase2b_journal=lambda *_a, **_k: None):
            result = BACKEND._prepare_phase_b_database(
                profile, Path("/release"), previous_sha="b" * 40, application_sha="a" * 40,
                artifact_sha256="c" * 64, migrations=migrations)

        self.assertEqual([name for name, _iso, _cred in execution], all_names)
        self.assertEqual(socket_order[:3], ["socket-verified", "isolated-identity", "cleanup"])
        self.assertEqual(socket_order[3:5], ["socket-verified", "isolated-identity"])
        self.assertEqual(socket_order[5:7], ["socket-verified", "definer-identity"])
        self.assertTrue(all(isolated for _name, isolated, _cred in execution))
        pair_calls = [(name, cred) for name, _iso, cred in execution if name in PAIR]
        self.assertEqual([name for name, _cred in pair_calls], list(PAIR))
        self.assertTrue(all(cred == {"username": "wpcg_prod_trigger", "password": "generated"}
                            for _name, cred in pair_calls))
        self.assertTrue(all(cred is None for name, _iso, cred in execution if name not in PAIR))
        self.assertEqual(rejection[0][0], "verify")
        self.assertEqual(rejection[0][1], all_names[:3])
        self.assertEqual(rejection[1], ("finish", 2, True))
        self.assertEqual(len(result["expected_after"]), len(all_names))

        # A single pinned trigger migration (not the exact consecutive pair) is refused before any backup.
        broken = [migrations[0], migrations[1], migrations[3]]
        with mock.patch.object(BACKEND, "_phase2b_expected_definer", return_value=DEFINER), \
                mock.patch.object(BACKEND, "create_database_backup") as create:
            with self.assertRaisesRegex(BACKEND.DeployRefused,
                                        "phase2b_trigger_migration_pin_mismatch"):
                BACKEND._prepare_phase_b_database(
                    profile, Path("/release"), previous_sha="b" * 40, application_sha="a" * 40,
                    artifact_sha256="c" * 64, migrations=broken)
            create.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
