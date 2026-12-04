#!/usr/bin/env python3
"""Adversarial Phase B backup SQL guard tests for transaction 2.1.31.

These tests are offline: they build synthetic ``mysqldump``-shaped gzip files and
run the exact ``_verify_backup_sql`` used by the production helper. They prove
that ordinary WordPress/WooCommerce dumps are accepted (numeric decimals,
fractional timestamps, domain-like string data, multi-line trigger bodies and
views) while genuine cross-database references stay refused. No database,
storage, host or network access is used.
"""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


TRANSACTION = load("transaction_2_1_31_sql_guard", "deployment_transaction_v2_1_31.py")
LEGACY = load("transaction_v2_legacy_guard", "deployment_transaction_v2.py")
TRANSACTION.bind_environment_contract(type("Contract", (), {
    "name": "production", "enabled": True, "database": "wpcg_prod_main",
    "state_root": "/var/lib/wpcaregrid-deploy/production/state",
    "backup_root": "/var/lib/wpcaregrid-deploy/production/database-backups",
    "worker_programs": ("wpcaregrid-production-default", "wpcaregrid-production-queue"),
    "scheduler_unit": "wpcaregrid-production-scheduler.timer",
    "database_host": "127.0.0.1", "database_port": 3306,
    "isolated_database": "wpcg_prod_restore_test", "isolated_database_host": "127.0.0.1",
    "isolated_database_port": 3307,
    "database_server_uuid_sha256": "a" * 64, "isolated_database_uuid_sha256": "b" * 64,
    "worker_fence_marker": "/var/lib/wpcaregrid-deploy/production/state/workers-disabled",
    "scheduler_fence_marker": "/var/lib/wpcaregrid-deploy/production/state/scheduler-paused",
})())

ACCEPTED_DUMP = b"""-- MySQL dump 10.13  Distrib 8.0.36, for Linux (x86_64)
--
-- Host: 127.0.0.1    Database: wpcg_prod_main
-- ------------------------------------------------------
/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!50503 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;
DROP TABLE IF EXISTS `wp_options`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `wp_options` (
  `option_id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `option_name` varchar(191) NOT NULL DEFAULT '',
  `option_value` longtext NOT NULL,
  `price` decimal(10,2) NOT NULL DEFAULT '0.00',
  `created_at` datetime(6) DEFAULT NULL,
  PRIMARY KEY (`option_id`),
  UNIQUE KEY `option_name` (`option_name`)
) ENGINE=InnoDB AUTO_INCREMENT=12345 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_520_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
LOCK TABLES `wp_options` WRITE;
/*!40000 ALTER TABLE `wp_options` DISABLE KEYS */;
INSERT INTO `wp_options` VALUES (1,'siteurl','https://wpcaregrid.com',8990.00,'2026-11-30 09:15:12.654321'),(2,'admin_email','owner@wpcaregrid.com',0.00,'2026-11-30 09:15:12.000000'),(3,'serialized','a:2:{s:3:\\"url\\";s:21:\\"https://example.com/x\\";s:6:\\"amount\\";s:4:\\"1.25\\";}',14900.50,'2026-11-30 10:00:00.123456');
/*!40000 ALTER TABLE `wp_options` ENABLE KEYS */;
UNLOCK TABLES;
DROP TABLE IF EXISTS `wp_posts`;
CREATE TABLE `wp_posts` (
  `ID` bigint unsigned NOT NULL AUTO_INCREMENT,
  `post_parent` bigint unsigned NOT NULL DEFAULT '0',
  `post_content` longtext NOT NULL,
  `latitude` double NOT NULL DEFAULT '0',
  `longitude` double NOT NULL DEFAULT '0',
  PRIMARY KEY (`ID`),
  KEY `post_parent` (`post_parent`),
  CONSTRAINT `fk_parent` FOREIGN KEY (`post_parent`) REFERENCES `wp_posts` (`ID`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO `wp_posts` VALUES (1,0,'Hello example.org 1.2.3.4 1.5e-10',47.497913,19.040236);
/*!50003 SET @saved_cs_client      = @@character_set_client */ ;
/*!50003 SET @saved_sql_mode       = @@sql_mode */ ;
/*!50003 SET @saved_time_zone      = @@time_zone */ ;
DELIMITER ;;
/*!50003 CREATE*/ /*!50017 DEFINER=`root`@`localhost`*/ /*!50003 TRIGGER `wp_posts_price` BEFORE INSERT ON `wp_posts` FOR EACH ROW BEGIN
  SET NEW.`latitude` = ROUND(NEW.`latitude`, 6) * 1.0000001;
  SET NEW.`longitude` = OLD.`longitude` + NEW.`latitude`;
  IF NEW.`post_parent` = OLD.`ID` THEN
    SET NEW.`post_content` = CONCAT(NEW.`post_content`, ' example.com');
  END IF;
END */;;
DELIMITER ;
/*!50003 SET sql_mode              = @saved_sql_mode */ ;
/*!50003 SET time_zone             = @saved_time_zone */ ;
/*!50001 DROP VIEW IF EXISTS `v_reports`*/;
/*!50001 SET @saved_cs_client     = @@character_set_client */;
/*!50001 SET @saved_cs_results    = @@character_set_results */;
/*!50001 SET @saved_col_connection = @@collation_connection */;
/*!50001 SET character_set_client  = utf8mb4 */;
/*!50001 SET character_set_results = NULL */;
/*!50001 SET collation_connection  = utf8mb4_general_ci */;
/*!50001 CREATE ALGORITHM=UNDEFINED */
/*!50013 DEFINER=`root`@`localhost` SQL SECURITY DEFINER */
/*!50001 VIEW `v_reports` AS select `p`.`ID` AS `ID`,sum(`p`.`latitude`) AS `total`,count(0) AS `n` from `wp_posts` `p` group by `p`.`ID` */;
/*!50001 SET character_set_client      = @saved_cs_client */;
/*!50001 SET character_set_results     = @saved_cs_results */;
/*!50001 SET collation_connection      = @saved_col_connection */;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;
/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;
-- Dump completed on 2026-11-30 11:00:00
"""


class BackupSQLGuard(unittest.TestCase):
    def verify(self, sql: bytes) -> tuple[str, int]:
        with tempfile.TemporaryDirectory(prefix="wpcg-phase-b-sql-") as temporary:
            path = Path(temporary) / "phase-b.sql.gz"
            path.write_bytes(gzip.compress(sql))
            return TRANSACTION._verify_backup_sql(path)

    def assert_refused(self, sql: bytes, code: str = "phase_b_backup_sql_unsafe") -> None:
        with self.assertRaises(TRANSACTION.TransactionRefused) as caught:
            self.verify(sql)
        self.assertIn(code, str(caught.exception))

    def test_realistic_wordpress_dump_is_accepted(self):
        digest, size = self.verify(ACCEPTED_DUMP)
        self.assertEqual(len(digest), 64)
        self.assertGreater(size, 0)

    def test_numeric_decimals_ips_and_exponents_are_accepted(self):
        for sql in (
                b"INSERT INTO `t` VALUES (1.5,-2.25,0.00,123.456,1.5e-10,3.14159265358979);\n",
                b"INSERT INTO `t` (`ip`) VALUES (1.2.3.4),(127.0.0.1),(0.0.0.0);\n",
                b"ALTER TABLE `t` MODIFY `price` decimal(10,2) NOT NULL DEFAULT 0.00;\n"):
            with self.subTest(sql=sql):
                self.assertEqual(len(self.verify(sql)[0]), 64)

    def test_fractional_timestamps_and_domain_like_literals_are_accepted(self):
        for sql in (
                b"INSERT INTO `t` VALUES ('2026-11-30 10:00:00.123456'),('2026-11-30 10:00:00');\n",
                b"INSERT INTO `t` VALUES ('https://example.com/path?q=1','user.name@example.co.uk');\n",
                b"INSERT INTO `t` VALUES ('a:1:{s:3:\"url\";s:11:\"example.com\";}');\n",
                b"INSERT INTO `t` VALUES (\"example.com 1.2.3.4\");\n",
                b"-- example.com and 1.2.3.4 in a comment\n# example.org\n"):
            with self.subTest(sql=sql):
                self.assertEqual(len(self.verify(sql)[0]), 64)

    def test_alias_column_pairs_are_accepted_and_table_pairs_are_refused(self):
        accepted = (
            b"CREATE TABLE `wp_posts` (`ID` bigint, `post_title` text);\n"
            b"SELECT `p`.`ID`, `p`.`post_title` FROM `wp_posts` `p`;\n",
            b"CREATE TABLE `t` (`id` int, `name` varchar(10));\n"
            b"SELECT `x`.`id` FROM `t` `x` WHERE `x`.`name` = 'example.com';\n")
        for sql in accepted:
            with self.subTest(sql=sql):
                self.assertEqual(len(self.verify(sql)[0]), 64)
        refused = (
            b"CREATE TABLE `wp_options` (`option_id` bigint);\n"
            b"SELECT `legacy`.`wp_options` FROM `wp_options`;\n",
            b"CREATE TABLE `t` (`id` int);\n"
            b"SELECT `legacy`.`t` FROM `t`;\n")
        for sql in refused:
            with self.subTest(sql=sql):
                self.assert_refused(sql)

    def test_trigger_body_new_old_references_and_multiline_strings_are_accepted(self):
        for sql in (
                b"/*!50003 CREATE*/ /*!50003 TRIGGER `t` BEFORE INSERT ON `x` FOR EACH ROW BEGIN\n"
                b"SET NEW.`a` = OLD.`b` * 1.5;\nEND */;;\n",
                b"CREATE TRIGGER `t` BEFORE INSERT ON `x` FOR EACH ROW SET NEW.a = OLD.b;\n",
                b"CREATE VIEW `v` AS SELECT 'line one\n"
                b"example.com . still inside the string' AS `x`;\n"):
            with self.subTest(sql=sql):
                self.assertEqual(len(self.verify(sql)[0]), 64)

    def test_multiple_stored_objects_keep_mysqldump_sql_mode_preambles_accepted(self):
        # mysqldump repeats this exact whitespace-padded save before each
        # trigger/routine. The second instance must not look like a clobber.
        extra = (
            b"/*!50003 SET @saved_sql_mode       = @@sql_mode */ ;\n"
            b"DELIMITER ;;\n"
            b"/*!50003 CREATE*/ /*!50017 DEFINER=`root`@`localhost`*/ "
            b"/*!50003 TRIGGER `wp_posts_price_2` AFTER INSERT ON `wp_posts` "
            b"FOR EACH ROW BEGIN\n"
            b"  SET @x = NEW.`latitude`;\n"
            b"END */;;\n"
            b"DELIMITER ;\n"
            b"/*!50003 SET sql_mode              = @saved_sql_mode */ ;\n"
        )
        self.assertEqual(len(self.verify(ACCEPTED_DUMP + extra)[0]), 64)

    def test_blocked_settings_and_table_modifiers_across_three_lines_fail_closed(self):
        for sql in (
                b"SET @a=1;\nSET\nSESSION\nSQL_LOG_BIN=0;\n",
                b"SET\n@@SESSION.\nSQL_LOG_BIN=0;\n",
                b"INSERT\nIGNORE\n`legacy`.`t` VALUES (1);\n",
                b"UPDATE\nLOW_PRIORITY\n`legacy`.`t` SET x=1;\n",
                b"DELETE\nQUICK IGNORE\n`legacy`.`t` FROM t;\n",
                b"REPLACE\nLOW_PRIORITY\n`legacy`.`t` VALUES (1);\n",
                b"DROP TABLE IF\nEXISTS\n`legacy`.`t`;\n"):
            with self.subTest(sql=sql):
                self.assert_refused(sql)

    def test_persist_local_scopes_and_multi_target_saved_mode_clobbers_are_refused(self):
        for sql in (
                b"SET @@PERSIST_ONLY.max_connections=10;\n",
                b"SET @@PERSIST.max_connections=10;\n",
                b"SET @@LOCAL.sql_log_bin=0;\n",
                b"SET LOCAL sql_log_bin=0;\n",
                b"SET SQL_MODE='NO_AUTO_VALUE_ON_ZERO';\n"
                b"SET @saved_mode=@@SQL_MODE;\n"
                b"SELECT 'ANSI_QUOTES' INTO @junk, @saved_mode;\n"
                b"SET SQL_MODE=@saved_mode;\n"):
            with self.subTest(sql=sql):
                self.assert_refused(sql)

    def test_join_on_alias_columns_remain_accepted(self):
        sql = (
            b"CREATE TABLE `a` (`id` int); CREATE TABLE `b` (`id` int);\n"
            b"/*!50001 VIEW `v` AS SELECT `x`.`id` FROM `a` `x` JOIN `b` `y` "
            b"ON `x`.`id`=`y`.`id` */;\n"
            b"/*!50001 VIEW `vp` AS SELECT `x`.`id` FROM `a` `x` JOIN `b` `y` "
            b"ON (`x`.`id`=`y`.`id`) */;\n"
            b"/*!50001 VIEW `vl` AS SELECT `x`.`id` FROM `a` `x` JOIN `b` `y` "
            b"ON `x`.`id`=`y`.`id` WHERE `x`.`name` LIKE `y`.`pattern` */;\n"
        )
        self.assertEqual(len(self.verify(sql)[0]), 64)

    def test_cross_schema_references_are_refused(self):
        for sql, why in (
                (b"INSERT INTO `wpcg_prod_other`.`users` VALUES (1);\n", "backticked schema"),
                (b"INSERT INTO `wpcg_staging_next`.`users` VALUES (1);\n", "staging schema"),
                (b"SELECT * FROM `legacy`.`wp_options`;\n", "from schema"),
                (b"INSERT INTO otherdb.users VALUES (1);\n", "unquoted schema"),
                (b"UPDATE `legacy`.`wp_options` SET `x`=1;\n", "update schema"),
                (b"SELECT `legacy`.`wp_options`.`option_value` FROM `wp_options`;\n", "triple"),
                (b"SELECT mysql.user FROM x;\n", "system schema unquoted"),
                (b"CONSTRAINT `fk` FOREIGN KEY (`pid`) REFERENCES `legacy`.`t` (`id`)\n", "fk schema"),
                (b"SELECT * FROM `t`, `legacy`.`u` WHERE 1;\n", "comma table list"),
                (b"LOCK TABLES `legacy`.`t` WRITE;\n", "lock tables"),
                (b"SELECT * FROM `wpcg_prod_main`.`t`;\n", "own schema qualification"),
                (b"SELECT `legacy`.`fn`(1);\n", "schema function"),
                (b"SELECT * FROM `t` WHERE `legacy`.`wp_options`.`id` = 1;\n", "qualified column"),
                (b"/*!50001 VIEW `v` AS select `t`.`a` AS `a` from `legacy`.`t` */;\n", "view"),
                (b"SELECT *\nFROM `t`,\n`legacy`.`u`;\n", "multi-line table list"),
                (b"SELECT * FROM `t`, `legacy`\n.`u`;\n", "dot on next line"),
                (b"SELECT * FROM /* note */ `legacy`.`t`;\n", "comment-separated"),
        ):
            with self.subTest(why=why, sql=sql):
                self.assert_refused(sql)

    def test_masking_does_not_hide_cross_schema_references_inside_strings(self):
        # A backticked cross-schema reference inside a string literal is data,
        # not SQL, and stays accepted; the same text outside the string is refused.
        self.assertEqual(len(self.verify(
            b"INSERT INTO `t` VALUES ('`legacy`.`t`','`mysql`.`user`');\n")[0]), 64)
        self.assert_refused(b"SELECT * FROM `legacy`.`t`;\n")

    def test_session_and_global_variable_references_are_not_schema_qualifications(self):
        for sql in (
                b"/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;\n",
                b"SET @x = @@SESSION.sql_mode;\n",
                b"SET @y = @@GLOBAL.time_zone;\n"):
            with self.subTest(sql=sql):
                self.assertEqual(len(self.verify(sql)[0]), 64)

    def test_existing_forbidden_statements_stay_refused(self):
        for sql, code in (
                (b"USE `wpcg_prod_main`;\n", "phase_b_backup_sql_unsafe"),
                (b"CREATE DATABASE `evil`;\n", "phase_b_backup_sql_unsafe"),
                (b"SET GLOBAL log_bin_trust_function_creators=ON;\n", "phase_b_backup_sql_unsafe"),
                (b"SET @@SESSION.GTID_PURGED='x';\n", "phase_b_backup_sql_unsafe"),
                (b"SET PERSIST_ONLY max_connections=10;\n", "phase_b_backup_sql_unsafe"),
                (b"SET SESSION SQL_LOG_BIN=0;\n", "phase_b_backup_sql_unsafe"),
                (b"SET SQL_LOG_BIN=0;\n", "phase_b_backup_sql_unsafe")):
            with self.subTest(sql=sql):
                self.assert_refused(sql, code)

    def test_schema_qualified_object_and_parenthesized_table_positions_are_refused(self):
        statements = (
            b"INSERT `legacy`.`t` VALUES (1);\n",
            b"DROP VIEW `legacy`.`v`;\n",
            b"DROP TRIGGER `legacy`.`trg`;\n",
            b"DROP PROCEDURE `legacy`.`p`;\n",
            b"DROP FUNCTION `legacy`.`f`;\n",
            b"DROP EVENT `legacy`.`e`;\n",
            b"CREATE VIEW `legacy`.`v` AS SELECT 1;\n",
            b"CREATE TRIGGER `legacy`.`trg` BEFORE INSERT ON `t` FOR EACH ROW SET NEW.a=1;\n",
            b"DROP INDEX `i` ON `legacy`.`t`;\n",
            b"CREATE TABLE `x` LIKE `legacy`.`t`;\n",
            b"SELECT * FROM (`legacy`.`t`);\n",
            b"DELETE FROM (`legacy`.`t`);\n",
            b"DROP TABLE IF EXISTS `legacy`.`t`;\n",
            b"DROP VIEW IF EXISTS `legacy`.`v`;\n",
            b"DROP TRIGGER IF EXISTS `legacy`.`trg`;\n",
            b"DROP PROCEDURE IF EXISTS `legacy`.`p`;\n",
            b"DROP FUNCTION IF EXISTS `legacy`.`f`;\n",
            b"DROP EVENT IF EXISTS `legacy`.`e`;\n",
            b"CREATE TABLE IF NOT EXISTS `legacy`.`t` AS SELECT 1;\n",
            b"CREATE TABLE IF NOT EXISTS `legacy`.`t` LIKE `source`;\n",
            b"INSERT IGNORE `legacy`.`t` VALUES (1);\n",
            b"INSERT LOW_PRIORITY `legacy`.`t` VALUES (1);\n",
            b"REPLACE LOW_PRIORITY `legacy`.`t` VALUES (1);\n",
            b"UPDATE IGNORE `legacy`.`t` SET `x`=1;\n",
            b"UPDATE LOW_PRIORITY `legacy`.`t` SET `x`=1;\n",
            b"DELETE QUICK IGNORE `legacy`.`t` FROM `t`;\n",
            b"CREATE INDEX `i` ON `legacy`.`t` (`id`);\n",
            b"CREATE TRIGGER `trg` BEFORE INSERT ON `legacy`.`t` FOR EACH ROW SET NEW.a=1;\n",
        )
        for sql in statements:
            with self.subTest(sql=sql):
                self.assert_refused(sql)

    def test_forbidden_statements_are_checked_after_masking_and_at_statement_boundaries(self):
        statements = (
            b"CREATE/*comment*/DATABASE `evil`;\n",
            b"/*!50000 USE `legacy` */;\n",
            b"/*!50000 DROP DATABASE `legacy` */;\n",
            b"SELECT 1;DROP DATABASE `evil`;\n",
            b"/*!50000 SET @@GLOBAL.read_only=0 */;\n",
            b"SET /*comment*/ @@GLOBAL.read_only=0;\n",
            b"SET\n@@GLOBAL.read_only=0;\n",
        )
        for sql in statements:
            with self.subTest(sql=sql):
                self.assert_refused(sql)

    def test_unsupported_sql_quote_modes_fail_closed_before_masking_can_desynchronize(self):
        for sql in (
                b"SET SQL_MODE='NO_BACKSLASH_ESCAPES';\n"
                b"INSERT INTO `t` VALUES ('a\\');\n"
                b"DROP TABLE `wpcg_prod_restore_main`.`users`;\n",
                b"SET SQL_MODE='ANSI_QUOTES';\n"
                b"DROP TABLE \"legacy\".\"t\";\n",
                b"SET\nSQL_MODE='ANSI_QUOTES';\nSELECT 1;\n"):
            with self.subTest(sql=sql):
                self.assert_refused(sql)
        for alias in (b"ANSI", b"DB2", b"MAXDB", b"MSSQL", b"ORACLE", b"POSTGRESQL"):
            sql = b"SET SQL_MODE='" + alias + b"';\nDROP TABLE \"legacy\".\"t\";\n"
            with self.subTest(alias=alias):
                self.assert_refused(sql)
        self.assert_refused(b"SET @m='ANSI_QUOTES';\nSET SQL_MODE=@m;\nDROP TABLE \"legacy\".\"t\";\n")
        self.assert_refused(b"SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE=@OLD_SQL_MODE;\n"
                            b"DROP TABLE \"legacy\".\"t\";\n")
        self.assert_refused(b"SET SQL_MODE='NO_AUTO_VALUE_ON_ZERO';\n"
                            b"SET @saved_mode=@@SQL_MODE;\n"
                            b"SET @saved_mode='ANSI_QUOTES';\n"
                            b"SET SQL_MODE=@saved_mode;\n")
        self.assert_refused(b"SET SQL_MODE='NO_AUTO_VALUE_ON_ZERO';\n"
                            b"SET @saved_mode=@@SQL_MODE;\n"
                            b"SELECT 'ANSI_QUOTES' INTO @saved_mode;\n"
                            b"SET SQL_MODE=@saved_mode;\n")
        self.assert_refused(b"SET SQL_MODE='NO_AUTO_VALUE_ON_ZERO';\n"
                            b"SET @saved_mode=@@SQL_MODE;\n"
                            b"SELECT @saved_mode:='ANSI_QUOTES';\n"
                            b"SET SQL_MODE=@saved_mode;\n")

    def test_single_dump_line_over_one_mib_is_scanned_and_accepted(self):
        sql = b"INSERT INTO `wp_options` VALUES ('" + (b"x" * (1024 * 1024 + 4096)) + b"');\n"
        digest, size = self.verify(sql)
        self.assertEqual(len(digest), 64)
        self.assertGreater(size, 0)

    def test_many_numeric_dotted_values_are_scanned_without_quadratic_prefix_work(self):
        sql = b"INSERT INTO `prices` VALUES (" + b",".join([b"1.25"] * 20_000) + b");\n"
        digest, size = self.verify(sql)
        self.assertEqual(len(digest), 64)
        self.assertGreater(size, 0)

    def test_legacy_shared_transaction_still_rejects_the_old_way(self):
        # The predecessor file is byte-identical and keeps its historical guard;
        # this proves 2.1.31 is a side-by-side fix, not an edit of older helpers.
        with tempfile.TemporaryDirectory(prefix="wpcg-phase-b-sql-legacy-") as temporary:
            path = Path(temporary) / "phase-b.sql.gz"
            path.write_bytes(gzip.compress(b"INSERT INTO `t` VALUES (1.5);\n"))
            with self.assertRaises(LEGACY.TransactionRefused):
                LEGACY._verify_backup_sql(path)
        self.assertEqual(
            hashlib.sha256((ROOT / "deployment_transaction_v2.py").read_bytes()).hexdigest(),
            "ba4c9fd3ea821cb8a1aa5581a74da8c1477b5e30484fc2e09546a26fe60f2d00")


if __name__ == "__main__":
    unittest.main(verbosity=2)
