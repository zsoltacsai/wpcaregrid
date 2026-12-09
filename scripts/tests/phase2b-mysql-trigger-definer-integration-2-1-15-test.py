#!/usr/bin/env python3
"""Real MySQL 8.4 integration proof for the Phase 2B implicit trigger definer.

This test runs only when the disposable CI MySQL recovery service is provided:

    WPCG_PHASE2B_MYSQL_ROOT_PASSWORD=...
    WPCG_PHASE2B_MYSQL_HOST=127.0.0.1   (optional, default 127.0.0.1)
    WPCG_PHASE2B_MYSQL_PORT=3308        (optional, default 3308)

It proves the two facts helper 2.1.15 depends on, without touching the helper,
any host, any production/restore instance, or any credential outside this
throw-away database:

1. with ``log_bin=ON`` and ``log_bin_trust_function_creators=OFF``, a normal
   schema-scoped account cannot create a trigger without SUPER (MySQL 1419);
2. after SUPER is granted, the trigger created without an explicit DEFINER is
   owned by the exact account that executed CREATE TRIGGER (``CURRENT_USER()``).

That is why the helper must run the unmodified pinned pair as exactly
``DB_PHASE2B_TRIGGER_DEFINER`` rather than as a separate executor account.
No production socket, AppArmor profile, host unit or real secret is used.
"""
from __future__ import annotations

import os
import re
import subprocess
import unittest


HOST = os.environ.get("WPCG_PHASE2B_MYSQL_HOST", "127.0.0.1")
PORT = os.environ.get("WPCG_PHASE2B_MYSQL_PORT", "3308")
ROOT_PASSWORD = os.environ.get("WPCG_PHASE2B_MYSQL_ROOT_PASSWORD", "")
PREFIX = "wpcg_p2b_definer_probe_"


def _mysql(user: str, password: str, sql: str, *, database: str | None = None) -> str:
    argv = ["/usr/bin/mysql", "--protocol=TCP", "--host=" + HOST, "--port=" + PORT,
            "--user=" + user, "--batch", "--skip-column-names", "--raw",
            "--default-character-set=utf8mb4"]
    if database is not None:
        argv.append("--database=" + database)
    env = os.environ.copy()
    env["MYSQL_PWD"] = password
    result = subprocess.run(argv, input=sql.encode("utf-8"), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=60, check=False, env=env)
    if result.returncode != 0:
        raise RuntimeError(
            "mysql failed: " + result.stderr.decode("utf-8", "replace")[:2000])
    return result.stdout.decode("utf-8", "replace")


def _mysql_failure(user: str, password: str, sql: str, *, database: str) -> tuple[int, str]:
    argv = ["/usr/bin/mysql", "--protocol=TCP", "--host=" + HOST, "--port=" + PORT,
            "--user=" + user, "--batch", "--skip-column-names", "--raw",
            "--default-character-set=utf8mb4", "--database=" + database]
    env = os.environ.copy()
    env["MYSQL_PWD"] = password
    result = subprocess.run(argv, input=sql.encode("utf-8"), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=60, check=False, env=env)
    return result.returncode, (result.stderr + result.stdout).decode("utf-8", "replace")


class ImplicitTriggerDefinerIntegrationTests(unittest.TestCase):
    def setUp(self):
        if not ROOT_PASSWORD:
            self.skipTest("WPCG_PHASE2B_MYSQL_ROOT_PASSWORD is not set")
        self.database = PREFIX + os.urandom(6).hex()
        self.user = PREFIX + os.urandom(4).hex()
        self.password = os.urandom(18).hex()
        self.trigger = "transition_v2_requests_immutable_insert"
        _mysql("root", ROOT_PASSWORD,
               "CREATE DATABASE `" + self.database + "` CHARACTER SET utf8mb4;"
               "CREATE TABLE `" + self.database + "`.`transition_v2_requests` ("
               "`id` BIGINT NOT NULL PRIMARY KEY, `operation_id` CHAR(36) NOT NULL);"
               "CREATE USER '" + self.user + "'@'%' IDENTIFIED BY '" + self.password + "';"
               "GRANT ALL PRIVILEGES ON `" + self.database + "`.* TO '"
               + self.user + "'@'%';")

    def tearDown(self):
        if not getattr(self, "database", None):
            return
        _mysql("root", ROOT_PASSWORD,
               "DROP DATABASE IF EXISTS `" + self.database + "`;"
               "DROP USER IF EXISTS '" + self.user + "'@'%';")

    def test_super_is_required_and_the_implicit_definer_is_the_executing_account(self):
        settings = _mysql("root", ROOT_PASSWORD,
                          "SELECT @@GLOBAL.log_bin, @@GLOBAL.log_bin_trust_function_creators;")
        self.assertEqual(settings.strip().split("\t"), ["1", "0"],
                         "CI service must run log_bin=ON and trust_function_creators=OFF")

        current_user = _mysql(self.user, self.password,
                              "SELECT CURRENT_USER();").strip()
        self.assertEqual(current_user, self.user + "@%")

        create = ("CREATE TRIGGER `" + self.trigger + "` BEFORE INSERT ON "
                  "`transition_v2_requests` FOR EACH ROW "
                  "SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'phase2b definer probe';")
        returncode, output = _mysql_failure(self.user, self.password, create,
                                            database=self.database)
        self.assertNotEqual(returncode, 0)
        self.assertRegex(output, r"ERROR 1419\b", "without SUPER MySQL must raise 1419")

        _mysql("root", ROOT_PASSWORD,
               "GRANT SUPER ON *.* TO '" + self.user + "'@'%';")
        _mysql(self.user, self.password, create, database=self.database)
        definer = _mysql(self.user, self.password,
                         "SELECT DEFINER FROM information_schema.TRIGGERS "
                         "WHERE TRIGGER_SCHEMA = DATABASE() AND TRIGGER_NAME = '"
                         + self.trigger + "';", database=self.database).strip()
        self.assertEqual(definer, current_user,
                         "implicit trigger DEFINER must equal the executing account")
        self.assertTrue(re.fullmatch(re.escape(self.user) + r"@.+", definer))


if __name__ == "__main__":
    unittest.main(verbosity=2)
