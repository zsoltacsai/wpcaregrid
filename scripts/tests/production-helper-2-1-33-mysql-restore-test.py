#!/usr/bin/env python3
"""Helper 2.1.33 disposable CI MySQL 8.4 Phase 2B runtime proofs.

Uses only the WPCG_PHASE2B_MYSQL_* disposable CI service. Transport adapters
select that throwaway TCP service; the account lifecycle, SQL, gzip import and
cleanup under test are the helper's actual implementations. No production
socket, host or credential is used.

Covers the three measured 2.1.23/2.1.24-runtime defects:

1. ``DROP USER`` before the trigger-bound disposable schema is refused with
   4006 for an account-management administrator without SET_ANY_DEFINER /
   ALLOW_NONEXISTENT_DEFINER. The reviewed production administrator carries
   SET_ANY_DEFINER, so MySQL lets *it* drop the account and orphan the trigger;
   that measured override is why the helper re-proves zero definer references
   before every DROP USER. The shipped helper still drops the schemas first,
   and a failed schema drop keeps the account for a verified retry.
2. A trigger-bearing dump cannot be imported by the ordinary isolated
   credential (1419); the reviewed isolated administrator plus a locked definer
   stand-in imports it, and the stand-in is removed only after the schemas.
3. The import credential is exactly the reviewed administrator and the exact
   isolated socket; the target credential is never accepted.

Disposable transport identity: the CI service is published on the runner's
loopback and Docker rewrites the client address, so MySQL observes the bridge
gateway (for example ``172.18.0.1``) rather than ``localhost``. The test asks
the disposable server which host it actually observes (``USER()``) and creates
every login account at exactly that host, then proves each one authenticates
before its mechanism test. The production ``user@localhost`` assertions stay
exact: they run over the mocked socket identity, which the TCP adapter only
transports.
"""
import gzip
import hashlib
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location(
    "backend_2126_mysql", ROOT / "scripts/deployment_backend_v2_1_33.py")
B = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = B
spec.loader.exec_module(B)
T = B._TRANSACTION_MODULE


class MySQLRuntime(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = os.environ.get("WPCG_PHASE2B_MYSQL_ROOT_PASSWORD")
        if not cls.password:
            if os.environ.get("CI"):
                raise AssertionError("required disposable CI MySQL service not configured")
            raise unittest.SkipTest("disposable CI MySQL service not configured")
        cls.host = os.environ.get("WPCG_PHASE2B_MYSQL_HOST", "127.0.0.1")
        cls.port = os.environ.get("WPCG_PHASE2B_MYSQL_PORT", "3308")
        assert cls.host == "127.0.0.1"
        cls.env = {**os.environ, "MYSQL_PWD": cls.password}
        cls.base = ["--protocol=TCP", "--host=" + cls.host, "--port=" + cls.port,
                    "--user=root", "--get-server-public-key"]
        cls.client_host = cls.observed_client_host()
        cls.real_verify_backup_sql = staticmethod(T._verify_backup_sql)
        settings = cls.root_sql("SELECT @@GLOBAL.log_bin,@@GLOBAL.log_bin_trust_function_creators;")
        assert settings.strip() == b"1\t0", settings
        assert cls.root_sql("SELECT VERSION();").startswith(b"8.4.")

    @classmethod
    def observed_client_host(cls):
        """The exact host MySQL sees for this client, never an assumed localhost.

        The disposable service is reached through a published port, so the
        server sees the Docker bridge gateway (for example ``172.18.0.1``) and
        an account created at ``localhost`` can never authenticate (1045).
        ``USER()`` is the client-reported identity; ``CURRENT_USER()`` would
        only echo the wildcard account that matched.
        """
        raw = cls.root_sql("SELECT SUBSTRING_INDEX(USER(), '@', -1);").strip()
        try:
            host = raw.decode("ascii")
        except UnicodeError:
            raise AssertionError("disposable MySQL reported an unusable client host") from None
        if re.fullmatch(r"[A-Za-z0-9:._-]{1,255}", host) is None or host == "%":
            raise AssertionError("disposable MySQL reported an unusable client host: " + host)
        return host

    @classmethod
    def root_sql(cls, statement, database=None):
        args = ["/usr/bin/mysql", *cls.base,
                "--batch", "--skip-column-names", "--raw"]
        if database:
            args += ["--database=" + database]
        result = subprocess.run(args, input=statement.encode(), env=cls.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        if result.returncode:
            raise AssertionError("disposable MySQL operation failed: "
                                 + cls.error_code(result.stderr))
        return result.stdout

    @staticmethod
    def error_code(raw):
        code = re.search(rb"ERROR ([0-9]+) \(([A-Z0-9]+)\)", raw)
        return code.group(1).decode() + "/" + code.group(2).decode() if code else "unclassified"

    def user_sql(self, credential, statement, database=None, maximum=None):
        args = ["/usr/bin/mysql", "--protocol=TCP", "--host=" + self.host,
                "--port=" + self.port, "--user=" + credential["username"],
                "--get-server-public-key", "--batch", "--skip-column-names", "--raw"]
        if database:
            args += ["--database=" + database]
        result = subprocess.run(args, input=statement.encode(),
                                env={**os.environ, "MYSQL_PWD": credential["password"]},
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        if result.returncode:
            raise AssertionError("disposable MySQL operation failed: "
                                 + self.error_code(result.stderr))
        return result.stdout

    def attempt_sql(self, credential, statement):
        """Run one statement as a named account and return the raw result, no raising."""
        args = ["/usr/bin/mysql", "--protocol=TCP", "--host=" + self.host,
                "--port=" + self.port, "--user=" + credential["username"],
                "--get-server-public-key", "--batch", "--skip-column-names", "--raw"]
        return subprocess.run(args, input=statement.encode(),
                              env={**os.environ, "MYSQL_PWD": credential["password"]},
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)

    def definer_account_count(self):
        return self.root_sql(
            "SELECT COUNT(*) FROM mysql.user WHERE User='" + self.definer_user
            + "' AND Host='localhost';").strip()

    def tcp_defaults(self, credential, *, database=None):
        def build(_credential, _endpoint):
            assert _credential == credential
            fd = os.memfd_create("synthetic-ci-mysql", 0)
            os.fchmod(fd, 0o600)
            fd_body = ("[client]\nprotocol=TCP\nget-server-public-key=1\nhost=" + self.host + "\nport=" + self.port
                       + "\nuser=" + credential["username"] + "\npassword="
                       + credential["password"] + "\n[mysqldump]\nprotocol=TCP\nhost="
                       + self.host + "\nport=" + self.port + "\nuser="
                       + credential["username"] + "\npassword=" + credential["password"] + "\n")
            os.write(fd, fd_body.encode())
            os.lseek(fd, 0, os.SEEK_SET)
            return fd, "/proc/self/fd/" + str(fd)
        return build

    def setUp(self):
        self.prefix = "wr24_" + os.urandom(5).hex()
        self.txid = os.urandom(16).hex()
        self.client_host = self.__class__.client_host
        # The target database itself (the release's fixed database name is
        # patched to this prefix inside each test).
        self.source = self.prefix
        self.definer = self.prefix + "_definer@localhost"
        self.definer_user = self.definer.split("@")[0]
        self.definer_account = "'" + self.definer_user + "'@'localhost'"
        self.iso = {"username": self.prefix + "_iso", "password": "disposable-ci-only"}
        self.app = {"username": self.prefix + "_app", "password": "disposable-ci-only"}
        self.admin = {"username": self.prefix + "_admin", "password": "disposable-ci-only"}
        self.limited = {"username": self.prefix + "_lim", "password": "disposable-ci-only"}
        self.extra_accounts = []
        self.schemas = tuple(self.prefix + "_" + role + "_" + self.txid
                             for role in ("restore", "rehearsal"))
        for name in (self.source, *self.schemas):
            self.assertLessEqual(len(name.replace("_", "\\_")), 64)
        self.state = tempfile.TemporaryDirectory()
        self.root = Path(self.state.name)
        self.root.chmod(0o700)
        self.profile = SimpleNamespace(
            state_dir=self.root, expected_owner_uid=os.getuid(), test_only=False)
        self.policy = SimpleNamespace(
            restore_socket=T.PHASE2B_RESTORE_SOCKET,
            credentials={"target": self.app, "isolated": self.iso, "rehearsal_admin": self.admin},
            isolated_uuid_sha256="0" * 64,
            target_host=self.host, target_port=int(self.port),
            restore_host=self.host, restore_port=int(self.port),
        )
        self.policy.isolated_uuid_sha256 = hashlib.sha256(
            self.root_sql("SELECT @@server_uuid;").strip()).hexdigest()

    def tearDown(self):
        try:
            for name in (self.source, *self.schemas):
                self.root_sql("DROP DATABASE IF EXISTS `" + name + "`;")
            for credential in self.extra_accounts:
                self.root_sql("DROP USER IF EXISTS " + self.account(credential) + ";")
            self.root_sql("DROP USER IF EXISTS " + self.definer_account + "; "
                          "DROP USER IF EXISTS " + self.account(self.iso) + "; "
                          "DROP USER IF EXISTS " + self.account(self.app) + "; "
                          "DROP USER IF EXISTS " + self.account(self.admin) + "; "
                          "DROP USER IF EXISTS " + self.account(self.limited) + ";")
        finally:
            self.state.cleanup()

    def create_trigger_schema(self, database, *, triggers=1):
        self.root_sql("CREATE USER IF NOT EXISTS " + self.definer_account + " ACCOUNT LOCK; "
                      "CREATE DATABASE `" + database + "`; "
                      "CREATE TABLE `" + database + "`.`probe` (id INT PRIMARY KEY); "
                      "CREATE TABLE `" + database + "`.`z_probe` (id INT PRIMARY KEY);")
        for index in range(triggers):
            self.root_sql(
                "DELIMITER $$\nCREATE DEFINER=" + self.definer_account + " TRIGGER `" + database
                + "`.`probe_block_" + str(index) + "` BEFORE INSERT ON `" + database
                + "`.`probe` FOR EACH ROW BEGIN "
                "IF EXISTS (SELECT 1 FROM z_probe AS f WHERE f.id = NEW.id) THEN "
                "SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='duplicate'; END IF; "
                "SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='restore_trigger_proof'; END$$\nDELIMITER ;\n")

    def account(self, credential):
        """The exact disposable-only identity at the host the server observes."""
        return "'" + credential["username"] + "'@'" + self.client_host + "'"

    def assert_login(self, credential):
        """Prove the exact disposable account authenticates before its mechanism test."""
        result = self.attempt_sql(credential, "SELECT CURRENT_USER();")
        self.assertEqual(
            result.returncode, 0,
            "disposable account " + credential["username"] + "@" + self.client_host
            + " cannot authenticate: " + self.error_code(result.stderr))
        self.assertEqual(
            result.stdout.decode("ascii", "strict").strip().casefold(),
            (credential["username"] + "@" + self.client_host).casefold(),
            "disposable account authenticated as a different identity")

    def create_accounts(self):
        self.root_sql(
            "CREATE USER " + self.account(self.iso) + " IDENTIFIED BY '"
            + self.iso["password"] + "'; "
            "CREATE USER " + self.account(self.app) + " IDENTIFIED BY '"
            + self.app["password"] + "'; "
            "CREATE USER " + self.account(self.admin) + " IDENTIFIED BY '"
            + self.admin["password"] + "'; "
            "CREATE USER " + self.account(self.limited) + " IDENTIFIED BY '"
            + self.limited["password"] + "'; "
            "GRANT CREATE, DROP, SELECT, INSERT, UPDATE, DELETE, ALTER, INDEX, REFERENCES, "
            "CREATE TEMPORARY TABLES, CREATE VIEW, SHOW VIEW, TRIGGER, EVENT, "
            "CREATE ROUTINE, ALTER ROUTINE, EXECUTE, LOCK TABLES ON `"
            + self.prefix + "\\_%`.* TO " + self.account(self.iso) + "; "
            "GRANT SELECT, TRIGGER ON `" + self.prefix + "`.* TO "
            + self.account(self.app) + "; "
            # The reviewed production administrator: ALL PRIVILEGES plus
            # SET_ANY_DEFINER (docs/PRODUCTION_HELPER_INSTALL_2_1_33.md). MySQL
            # also lets SET_ANY_DEFINER override the 4006 orphan check, so the
            # helper's own zero-reference proof - not a server refusal - is the
            # production guarantee.
            "GRANT ALL PRIVILEGES ON *.* TO " + self.account(self.admin) + " "
            "WITH GRANT OPTION; "
            "GRANT SET_ANY_DEFINER ON *.* TO " + self.account(self.admin) + "; "
            # The oracle for MySQL's 4006 refusal. MySQL 8.4's ALL PRIVILEGES
            # also grants every dynamic privilege (including SET_ANY_DEFINER and
            # ALLOW_NONEXISTENT_DEFINER), so only the static account-management
            # set is granted here; it has no orphan override.
            "GRANT CREATE USER, PROCESS, SUPER, SELECT ON *.* TO "
            + self.account(self.limited) + ";")
        # The disposable-only host is proven, not assumed: a 1045 here names the
        # published-port identity instead of surfacing later as a mechanism
        # failure.
        for credential in (self.iso, self.app, self.admin, self.limited):
            self.assert_login(credential)

    def socket_patches(self, stack):
        """Route the helper's exact socket transport to the disposable TCP service.

        The two patched production entry points have different signatures:
        ``_mysql_socket_query(credential, socket, sql)`` in the transaction
        module and ``_phase2b_socket_query(policy, credential, sql)`` in the
        backend. Each stub mirrors its own production signature, so an
        argument-order drift fails here instead of silently passing policy or
        credential objects as the socket path.
        """

        def answer(credential, statement, database=None):
            if statement.strip() == "SELECT @@server_uuid, @@socket, CURRENT_USER();":
                # The mocked production socket identity stays exactly
                # ``user@localhost``. Only the transport is disposably TCP; the
                # helper's identity assertions must keep seeing their real
                # production value, not the CI published-port host.
                return (self.root_sql("SELECT @@server_uuid;").strip() + b"\t"
                        + T.PHASE2B_RESTORE_SOCKET.encode() + b"\t"
                        + credential["username"].encode() + b"@localhost\n")
            return self.user_sql(credential, statement, database=database)

        def transaction_socket_query(credential, socket, statement, *, database=None,
                                     timeout=15.0, maximum=1_000_000):
            self.assertEqual(socket, T.PHASE2B_RESTORE_SOCKET)
            return answer(credential, statement, database=database)

        def backend_socket_query(policy, credential, statement, *, timeout=30.0,
                                 maximum=64_000):
            self.assertEqual(policy.restore_socket, T.PHASE2B_RESTORE_SOCKET)
            return answer(credential, statement)

        def socket_defaults(credential, socket):
            self.assertEqual(socket, T.PHASE2B_RESTORE_SOCKET)
            return self.tcp_defaults(credential)(credential, socket)

        stack.enter_context(patch.object(B, "DATABASE", self.prefix))
        stack.enter_context(patch.object(T, "DATABASE", self.prefix))
        stack.enter_context(patch.object(B, "_phase2b_socket_query", side_effect=backend_socket_query))
        stack.enter_context(patch.object(T, "_mysql_socket_query", side_effect=transaction_socket_query))
        stack.enter_context(patch.object(T, "_mysql_socket_defaults", side_effect=socket_defaults))
        stack.enter_context(patch.object(
            T, "_verify_backup_sql",
            side_effect=lambda path: self.real_verify_backup_sql(
                path, expected_uid=os.getuid())))
        stack.enter_context(patch.object(B, "_verify_isolated_database_socket"))

    def make_backup(self):
        result = subprocess.run(
            ["/usr/bin/mysqldump", *self.base, "--set-gtid-purged=OFF", "--no-tablespaces",
             "--single-transaction", "--routines", "--events", "--triggers", self.source],
            env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(result.returncode, 0, "disposable dump failed")
        backup = self.root / "actual.sql.gz"
        backup.write_bytes(gzip.compress(result.stdout))
        backup.chmod(0o600)
        self.real_verify_backup_sql(backup, expected_uid=os.getuid(), expected_mode=0o600)
        return backup

    def test_bootstrap_empty_observation_runs_on_production_transport(self):
        """The real observation must use the production scope and a distinct verifier.

        Only the socket transport is replaced (with a disposable TCP bridge).
        ``bootstrap_empty_fingerprint`` itself runs unmodified, so a restore/
        production dispatch mix-up fails here instead of before the first boot.
        """
        self.create_accounts()
        self.root_sql("CREATE DATABASE `" + self.source + "`;")
        verifier = {"username": self.prefix + "_ver", "password": "disposable-ci-only"}
        limited = {"username": self.prefix + "_vlim", "password": "disposable-ci-only"}
        self.extra_accounts.extend((verifier, limited))
        self.root_sql(
            "CREATE USER " + self.account(verifier) + " IDENTIFIED BY '"
            + verifier["password"] + "'; "
            "GRANT SELECT, SHOW_ROUTINE, TRIGGER, EVENT ON *.* TO " + self.account(verifier) + "; "
            "CREATE USER " + self.account(limited) + " IDENTIFIED BY '"
            + limited["password"] + "'; "
            "GRANT SELECT, TRIGGER, EVENT ON *.* TO " + self.account(limited) + ";")
        for credential in (verifier, limited):
            self.assert_login(credential)
        uuid = self.root_sql("SELECT @@server_uuid;").strip()
        policy = SimpleNamespace(
            target_uuid_sha256=hashlib.sha256(uuid).hexdigest(),
            target_host="127.0.0.1", target_port=3308,
            credentials={"target": self.app, "bootstrap_verifier": verifier})

        def answer(credential, statement, database=None):
            if statement == "SHOW GRANTS":
                return self.user_sql(credential, statement)
            if statement.startswith("SELECT VERSION()"):
                return (b"8.4.13\t" + uuid + b"\twpcg_prod_main"
                        + b"\t" + credential["username"].encode() + b"@localhost\t3308\n")
            return self.user_sql(credential, statement, database=database)

        def production_query(credential, socket, statement, *, database=None,
                             timeout=15.0, maximum=1_000_000):
            self.assertEqual(socket, T.PRODUCTION_DATABASE_SOCKET)
            self.assertEqual(database, "wpcg_prod_main")
            # Keep the real production scope guard intact; only the transport
            # maps its schema to this run's disposable, uniquely named schema.
            return answer(credential, statement, database=self.source)

        with patch.object(T, "PROFILE", "production"), \
             patch.object(T, "DATABASE", "wpcg_prod_main"), \
             patch.object(T, "_mysql_production_socket_query", side_effect=production_query):
            baseline = T.bootstrap_empty_fingerprint(
                policy, socket_path=T.PRODUCTION_DATABASE_SOCKET)
            self.assertEqual(baseline["objects"],
                             {"tables_and_views": 0, "triggers": 0, "events": 0, "routines": 0})
            insufficient = SimpleNamespace(**{
                **policy.__dict__,
                "credentials": {"target": self.app, "bootstrap_verifier": limited}})
            with self.assertRaisesRegex(T.TransactionRefused,
                                        "bootstrap_verifier_metadata_visibility_unproven"):
                T.bootstrap_empty_fingerprint(
                    insufficient, socket_path=T.PRODUCTION_DATABASE_SOCKET)
            self.root_sql("CREATE TABLE `" + self.source + "`.`probe` (id INT PRIMARY KEY);")
            with self.assertRaisesRegex(T.TransactionRefused, "bootstrap_target_not_empty"):
                T.bootstrap_empty_fingerprint(
                    policy, socket_path=T.PRODUCTION_DATABASE_SOCKET)
            self.root_sql("DROP TABLE `" + self.source + "`.`probe`;")

    def test_limited_admin_refuses_drop_first_and_reviewed_admin_override_proves_the_guard(self):
        self.create_accounts()
        database = self.schemas[1]
        self.create_trigger_schema(database)
        # A static account-management administrator (no dynamic orphan
        # override) is refused while the trigger names the account. This is the
        # exact oracle for 4006.
        wrong = self.attempt_sql(
            self.limited, "DROP USER IF EXISTS " + self.definer_account + ";")
        self.assertNotEqual(wrong.returncode, 0)
        self.assertIn(b"ERROR 4006", wrong.stderr)
        self.assertIn(b"referenced as a definer account in a trigger", wrong.stderr)
        self.assertEqual(self.definer_account_count(), b"1")
        # The shipped order: the disposable schema (and its trigger) goes first.
        self.root_sql("DROP DATABASE `" + database + "`;")
        released = self.attempt_sql(
            self.limited, "DROP USER IF EXISTS " + self.definer_account + ";")
        self.assertEqual(released.returncode, 0, self.error_code(released.stderr))
        self.assertEqual(self.definer_account_count(), b"0")
        # The reviewed production administrator carries SET_ANY_DEFINER. MySQL
        # therefore *does* let it drop the still-referenced account and orphan
        # the trigger, which is why the helper must prove zero definer
        # references itself instead of relying on the server's 4006 refusal.
        self.create_trigger_schema(self.schemas[0])
        override = self.attempt_sql(
            self.admin, "DROP USER " + self.definer_account + ";")
        self.assertEqual(override.returncode, 0, self.error_code(override.stderr))
        self.assertEqual(self.definer_account_count(), b"0")
        self.assertEqual(self.root_sql(
            "SELECT COUNT(*) FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA='"
            + self.schemas[0] + "' AND DEFINER='" + self.definer + "';").strip(), b"1")
        self.root_sql("DROP DATABASE `" + self.schemas[0] + "`;")

    def test_helper_close_drops_schemas_before_the_account_and_retries(self):
        from contextlib import ExitStack
        self.create_accounts()
        self.create_trigger_schema(self.schemas[1])
        self.root_sql("CREATE DATABASE `" + self.schemas[0] + "`;")
        # Journal exactly what the pair rehearsal writes before cleanup.
        B._write_phase2b_journal(
            self.profile, self.txid, state="VERIFIED", schema_name=self.schemas[1],
            expected_definer=self.definer, pair_applied=2,
            cleanup_verified=False, definer_created=True)
        with ExitStack() as stack:
            self.socket_patches(stack)
            B._phase2b_close_isolated_environment(self.profile, self.policy, self.txid)
        self.assertEqual(self.root_sql(
            "SELECT COUNT(*) FROM mysql.user WHERE User='" + self.definer_user
            + "' AND Host='localhost';").strip(), b"0")
        for name in self.schemas:
            self.assertEqual(self.root_sql(
                "SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name='"
                + name + "';").strip(), b"0")
        journal = __import__("json").loads(
            (self.root / ("phase2b-rehearsal-" + self.txid + ".json")).read_text())
        self.assertEqual(journal["state"], "CLEANED")
        self.assertTrue(journal["cleanup_verified"])

    def test_failed_schema_drop_keeps_the_account_then_retry_releases_it(self):
        from contextlib import ExitStack
        self.create_accounts()
        self.create_trigger_schema(self.schemas[1])
        B._write_phase2b_journal(
            self.profile, self.txid, state="FAILED", schema_name=self.schemas[1],
            expected_definer=self.definer, pair_applied=1,
            cleanup_verified=False, definer_created=True)
        with ExitStack() as stack:
            self.socket_patches(stack)
            stack.enter_context(patch.object(
                B, "_cleanup_isolated_databases_verified",
                side_effect=B.DeployRefused("phase_b_restore_cleanup_failed")))
            with self.assertRaisesRegex(B.DeployRefused, "phase_b_restore_cleanup_failed"):
                B._phase2b_close_isolated_environment(self.profile, self.policy, self.txid)
        # The elevated account is never dropped while its trigger still binds it.
        self.assertEqual(self.root_sql(
            "SELECT COUNT(*) FROM mysql.user WHERE User='" + self.definer_user
            + "' AND Host='localhost';").strip(), b"1")
        with ExitStack() as stack:
            self.socket_patches(stack)
            B._phase2b_close_isolated_environment(self.profile, self.policy, self.txid)
        self.assertEqual(self.root_sql(
            "SELECT COUNT(*) FROM mysql.user WHERE User='" + self.definer_user
            + "' AND Host='localhost';").strip(), b"0")

    def test_isolated_credential_cannot_restore_triggers_and_reviewed_admin_can(self):
        from contextlib import ExitStack
        self.create_accounts()
        self.create_trigger_schema(self.source)
        backup = self.make_backup()
        # The isolated restore instance never carries the target schema: the
        # source dump is all that crosses the boundary. Removing it keeps the
        # 4006 oracle and the schema-first cleanup proof scoped to the two
        # disposable schemas the helper itself created.
        self.root_sql("DROP DATABASE `" + self.source + "`;")
        with ExitStack() as stack:
            self.socket_patches(stack)
            with self.assertRaisesRegex(T.TransactionRefused, "phase_b_restore_import_failed"):
                T.restore_backup_to_isolated(self.policy, backup, self.txid)
        # Never attempt the same forbidden import through the wrong identity.
        with ExitStack() as stack:
            self.socket_patches(stack)
            with self.assertRaisesRegex(T.TransactionRefused,
                                        "bootstrap_restore_admin_scope_invalid"):
                T.restore_backup_to_isolated(
                    self.policy, backup, self.txid, import_credential=dict(self.iso))
            altered = SimpleNamespace(**vars(self.policy))
            altered.restore_socket = "/run/mysqld/foreign.sock"
            with self.assertRaisesRegex(T.TransactionRefused,
                                        "bootstrap_restore_admin_scope_invalid"):
                T.restore_backup_to_isolated(
                    altered, backup, self.txid, import_credential=self.admin)
        for name in self.schemas:
            self.root_sql("DROP DATABASE IF EXISTS `" + name + "`;")
        # The reviewed administrator path reuses the existing definer account.
        result = subprocess.run(
            ["/usr/bin/mysql", *self.base], env=self.env, input=(
                "GRANT SELECT, TRIGGER ON `" + self.schemas[0].replace("_", "\\_") + "`.* TO "
                + self.definer_account + "; "
                "GRANT SELECT, TRIGGER ON `" + self.schemas[1].replace("_", "\\_") + "`.* TO "
                + self.definer_account + ";").encode(),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        self.assertEqual(result.returncode, 0, self.error_code(result.stderr))
        with ExitStack() as stack:
            self.socket_patches(stack)
            restored = T.restore_backup_to_isolated(
                self.policy, backup, self.txid, import_credential=self.admin)
        self.assertEqual(list(restored), list(self.schemas))
        for name in self.schemas:
            definers = self.root_sql(
                "SELECT DISTINCT DEFINER FROM information_schema.TRIGGERS "
                "WHERE TRIGGER_SCHEMA='" + name + "';").strip()
            self.assertEqual(definers.decode(), self.definer)
        # The wrong order is refused only for an administrator without the
        # orphan override; the reviewed admin's SET_ANY_DEFINER overrides it.
        # The helper's own zero-reference proof is what keeps the order safe.
        wrong = self.attempt_sql(
            self.limited, "DROP USER " + self.definer_account + ";")
        self.assertNotEqual(wrong.returncode, 0)
        self.assertIn(b"ERROR 4006", wrong.stderr)
        self.assertEqual(self.definer_account_count(), b"1")
        self.root_sql("DROP DATABASE `" + self.schemas[0] + "`; DROP DATABASE `"
                      + self.schemas[1] + "`;")
        shipped = self.attempt_sql(
            self.admin, "DROP USER " + self.definer_account + ";")
        self.assertEqual(shipped.returncode, 0, self.error_code(shipped.stderr))
        self.assertEqual(self.definer_account_count(), b"0")

    def test_real_restore_route_creates_and_releases_the_standin(self):
        from contextlib import ExitStack
        self.create_accounts()
        self.create_trigger_schema(self.source)
        backup = self.make_backup()
        self.root_sql("DROP USER " + self.definer_account + ";")
        with ExitStack() as stack:
            self.socket_patches(stack)
            stack.enter_context(patch.object(
                B, "_phase2b_expected_definer", return_value=self.definer))
            # The target inventory is read through the normal target connection.
            stack.enter_context(patch.object(
                T, "_mysql_defaults",
                side_effect=lambda credential, host, port: self.tcp_defaults(
                    credential)(credential, (host, port))))
            restored = B._phase2b_restore_with_definer(
                self.profile, self.policy, backup, self.txid, bootstrap=False)
            self.assertEqual(list(restored), list(self.schemas))
            self.assertEqual(self.root_sql(
                "SELECT account_locked FROM mysql.user WHERE User='" + self.definer_user
                + "' AND Host='localhost';").strip(), b"Y")
            # Model the separate target instance: its own trigger (and orphaned
            # definer) is not visible on the isolated restore instance during
            # account release, so only the disposable schemas bind the stand-in.
            self.root_sql("DROP DATABASE `" + self.source + "`;")
            # The helper keeps the stand-in while the schemas exist.
            with self.assertRaisesRegex(B.DeployRefused,
                                        "phase2b_rehearsal_definer_still_referenced"):
                B._phase2b_drop_definer_account(
                    self.policy, user=self.definer_user, host="localhost",
                    definer=self.definer)
            B._phase2b_close_isolated_environment(self.profile, self.policy, self.txid)
        self.assertEqual(self.root_sql(
            "SELECT COUNT(*) FROM mysql.user WHERE User='" + self.definer_user
            + "' AND Host='localhost';").strip(), b"0")
        self.assertFalse((self.root / ("phase2b-restore-definer-" + self.txid + ".json")).exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
