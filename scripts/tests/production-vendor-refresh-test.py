#!/usr/bin/env python3
"""Vendor refresh tooling: read-only checker and deterministic build helpers; synthetic, offline."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec); sys.modules[name] = module; spec.loader.exec_module(module)
    return module


C = _load("production_vendor_refresh_check", "scripts/production_vendor_refresh_check.py")
BUILD = _load("build_production_vendor", "scripts/build_production_vendor.py")
HELPER = _load("vendor_refresh_backend_2141", "scripts/deployment_backend_v2_1_41.py")


def pkg(name, version="1.0.0", ref=None):
    return {"name": name, "version": version, "dist": {"type": "zip", "reference": ref or ("r" + name.replace("/", "-"))}}


OLD = [pkg("acme/a"), pkg("acme/b"), pkg("symfony/console")]
NEW = OLD + [pkg("minishlink/web-push"), pkg("symfony/polyfill-php83")]


class Tree:
    def __init__(self, root: Path):
        self.root = root

    def file(self, rel, raw=b"x", mode=0o644):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        for parent in [path.parent, *path.parent.parents]:
            if parent == self.root.parent:
                break
            parent.chmod(0o755)
        path.write_bytes(raw); path.chmod(mode)
        return path

    def vendor(self, packages, *, dev=False, dev_names=(), classmap=b"<?php return array();", real=b"<?php // real"):
        self.root.mkdir(mode=0o755, parents=True, exist_ok=True); self.root.chmod(0o755)
        for item in packages:
            self.file(item["name"] + "/src/Lib.php", ("<?php // " + item["name"]).encode())
        self.file("autoload.php", b"<?php // autoload")
        self.file("composer/ClassLoader.php", b"<?php // loader")
        self.file("composer/InstalledVersions.php", b"<?php // versions")
        self.file("composer/installed.json", json.dumps(
            {"packages": packages, "dev": dev, "dev-package-names": list(dev_names)}).encode())
        self.file("composer/autoload_classmap.php", classmap)
        self.file("composer/autoload_real.php", real)
        return self.root


def write_lock(path: Path, packages, dev=()):
    path.write_text(json.dumps({"packages": packages, "packages-dev": list(dev)}))
    return path


class Checker(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory(); self.t = Path(self._t.name)
        self.old_lock = write_lock(self.t / "old.lock", OLD)
        self.new_lock = write_lock(self.t / "new.lock", NEW)

    def tearDown(self):
        self._t.cleanup()

    def test_lock_diff_is_additive_and_names_new_top_level(self):
        result = C.cmd_lock_diff(self.old_lock, self.new_lock)
        self.assertEqual((result["result"], result["new_top_level_vendor_names"]), ("PASS", ["minishlink"]))
        changed = write_lock(self.t / "changed.lock", [pkg("acme/a", "2.0.0")] + NEW[1:])
        self.assertEqual(C.cmd_lock_diff(self.old_lock, changed)["changed"], ["acme/a"])

    def test_provenance_exact_and_released(self):
        vendor = Tree(self.t / "v").vendor(NEW)
        self.assertEqual(C.cmd_provenance(self.new_lock, vendor, released=False)["result"], "PASS")
        self.assertEqual(C.cmd_provenance(self.old_lock, vendor, released=False)["result"], "FAIL")
        self.assertEqual(C.cmd_provenance(self.old_lock, vendor, released=True)["result"], "PASS")

    def test_provenance_released_refuses_changed_missing_and_dev(self):
        for packages, kwargs, lock in [
                ([pkg("acme/a", "9.0.0")] + NEW[1:], {}, self.old_lock),
                (NEW[1:], {}, self.old_lock),
                (NEW, {"dev_names": ["minishlink/web-push"]}, self.old_lock),
                (NEW, {}, write_lock(self.t / "dev.lock", OLD, dev=[pkg("minishlink/web-push")]))]:
            vendor = Tree(self.t / f"v{len(list(self.t.iterdir()))}").vendor(packages, **kwargs)
            self.assertEqual(C.cmd_provenance(lock, vendor, released=True)["result"], "FAIL", (packages, kwargs))
        with self.assertRaises(C.CheckFailed):
            C.cmd_provenance(self.new_lock, Tree(self.t / "dev").vendor(NEW, dev=True), released=False)

    def test_provenance_refuses_shadow_and_authoritative_classmap(self):
        shadow = Tree(self.t / "s").vendor(NEW, classmap=b"<?php return array('App\\\\X' => 'y');")
        self.assertEqual(C.cmd_provenance(self.new_lock, shadow, released=False)["root_classmap_shadow"], ["App\\"])
        auth = Tree(self.t / "a").vendor(NEW, real=b"<?php $loader->setClassMapAuthoritative(true);")
        self.assertEqual(C.cmd_provenance(self.new_lock, auth, released=False)["result"], "FAIL")

    def test_tree_digest_equals_the_helper_bootstrap_form_and_flags_violations(self):
        vendor = Tree(self.t / "v").vendor(NEW)
        entries = {}
        for path in sorted(vendor.rglob("*")):
            name = path.relative_to(vendor).as_posix()
            entries[name + "/" if path.is_dir() else name] = (
                "directory" if path.is_dir() else hashlib.sha256(path.read_bytes()).hexdigest())
        result = C.cmd_tree(vendor, require_root=False)
        self.assertEqual((result["result"], result["tree_sha256"]), ("PASS", HELPER._bootstrap_json_hash(entries)))
        (vendor / "acme/a/src/Lib.php").chmod(0o664)
        os.symlink("/etc/passwd", vendor / "acme/link")
        os.link(vendor / "acme/b/src/Lib.php", vendor / "acme/hard.php")
        violations = C.cmd_tree(vendor, require_root=False)["violations"]
        self.assertIn("file_mode_or_link:acme/a/src/Lib.php", violations)
        self.assertIn("symlink_or_special:acme/link", violations)
        self.assertIn("file_mode_or_link:acme/hard.php", violations)

    def test_compare_allows_only_generated_composer_changes(self):
        old = Tree(self.t / "old").vendor(OLD)
        new_tree = Tree(self.t / "new"); new = new_tree.vendor(NEW)
        result = C.cmd_compare(old, new)
        self.assertEqual(result["result"], "PASS", result)
        self.assertEqual(result["changed_generated_composer_files"], ["composer/installed.json"])
        new_tree.file("acme/a/src/Lib.php", b"<?php // changed")
        self.assertEqual(C.cmd_compare(old, new)["changed_package_files"], ["acme/a/src/Lib.php"])
        new_tree.file("acme/a/src/Lib.php", b"<?php // acme/a")
        new_tree.file("composer/ClassLoader.php", b"<?php // other loader")
        self.assertEqual(C.cmd_compare(old, new)["result"], "FAIL")
        new_tree.file("composer/ClassLoader.php", b"<?php // loader")
        (new / "acme/b/src/Lib.php").unlink()
        self.assertEqual(C.cmd_compare(old, new)["missing_from_new"], ["acme/b/src/Lib.php"])

    def test_bridge_prediction_matches_the_helper_rule(self):
        vendor = Tree(self.t / "v").vendor(NEW)
        release = self.t / "release"; (release / "vendor").mkdir(parents=True)
        write_lock(release / "composer.lock", OLD)
        (release / "vendor/autoload.php").write_bytes(b"bridge")
        for name in ("acme", "symfony", "composer"):
            os.symlink(str(vendor / name), release / "vendor" / name)
        self.assertEqual(C.cmd_bridge(release, vendor, released=False)["result"], "FAIL")
        result = C.cmd_bridge(release, vendor, released=True)
        self.assertEqual((result["result"], result["allowed_missing"]), ("PASS", ["minishlink"]))
        (release / "vendor/symfony").unlink()
        self.assertEqual(C.cmd_bridge(release, vendor, released=True)["result"], "FAIL")
        os.symlink(str(self.t), release / "vendor/symfony")
        self.assertEqual(C.cmd_bridge(release, vendor, released=True)["foreign_link_targets"], ["symfony"])

    def test_cli_usage_and_exit_codes(self):
        self.assertIsNone(C.run([]))
        self.assertIsNone(C.run(["tree", "a", "--released"]))
        self.assertIsNone(C.run(["provenance", "a", "b", "--require-root"]))
        with mock.patch("sys.stdout"):
            self.assertEqual(C.main(["lock-diff", str(self.old_lock), str(self.new_lock)]), 0)
        self.assertEqual(C.run(["tree", str(self.t / "missing")])["result"], "FAIL")


class Build(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory(); self.t = Path(self._t.name)
        self.env = BUILD._environment(self.t)

    def tearDown(self):
        self._t.cleanup()

    def test_normalize_sets_modes_and_refuses_links(self):
        vendor = Tree(self.t / "b" / "vendor").vendor(NEW)
        (vendor / "acme/a/src/Lib.php").chmod(0o600); (vendor / "acme").chmod(0o700)
        BUILD.normalize(vendor)
        self.assertEqual(C.cmd_tree(vendor, require_root=False)["result"], "PASS")
        os.symlink("x", vendor / "acme/link")
        with self.assertRaisesRegex(BUILD.BuildFailed, "symlink_or_special_in_vendor"):
            BUILD.normalize(vendor)
        (vendor / "acme/link").unlink()
        os.link(vendor / "acme/b/src/Lib.php", vendor / "acme/hard.php")
        with self.assertRaisesRegex(BUILD.BuildFailed, "hardlink_in_vendor"):
            BUILD.normalize(vendor)

    def test_archive_is_deterministic_across_paths_and_members_are_safe(self):
        digests = []
        for base in (self.t / "a", self.t / ("x" * 60) / "b"):
            vendor = Tree(base / "vendor").vendor(NEW)
            BUILD.normalize(vendor)
            archive = base / "vendor.tar"
            BUILD.write_tar(vendor, archive, self.env)
            self.assertEqual(BUILD.verify_tar_members(archive)["files"], len(NEW) + 6)
            digests.append(BUILD.sha256_file(archive))
        self.assertEqual(digests[0], digests[1])
        with self.assertRaisesRegex(BUILD.BuildFailed, "archive_exists"):
            BUILD.write_tar(vendor, archive, self.env)

    def test_member_check_refuses_links_and_foreign_paths(self):
        for name, kind in (("vendor/link", tarfile.SYMTYPE), ("etc/passwd", tarfile.REGTYPE),
                           ("vendor/../x", tarfile.REGTYPE)):
            archive = self.t / (str(abs(hash(name))) + ".tar")
            with tarfile.open(archive, "w", format=tarfile.GNU_FORMAT) as tar:
                info = tarfile.TarInfo(name); info.type = kind; info.linkname = "/etc" if kind == tarfile.SYMTYPE else ""
                tar.addfile(info)
            with self.assertRaises(BUILD.BuildFailed):
                BUILD.verify_tar_members(archive)

    def test_toolchain_pins_and_forbidden_flags(self):
        phar = self.t / "composer.phar"; phar.write_bytes(b"not composer")
        with self.assertRaisesRegex(BUILD.BuildFailed, "composer_phar_sha256_mismatch"):
            BUILD.verify_toolchain(Path("/bin/false"), "0" * 64, phar, self.env, self.t)
        self.assertEqual(BUILD.COMPOSER_PHAR_SHA256,
                         "c4c4e2e1beab0ea04e0bd042a5dbba9feda1fbf5eda0d36203958edd343c0a8a")
        for flag in ("--classmap-authoritative", "-a", "--apcu"):
            with self.assertRaisesRegex(BUILD.BuildFailed, "forbidden_composer_argument"):
                BUILD._run(["php", "composer.phar", "dump-autoload", flag], self.t, self.env)
        self.assertNotIn("--classmap-authoritative", BUILD.DUMP_ARGS)
        self.assertIn("--optimize", BUILD.DUMP_ARGS)
        self.assertEqual(BUILD.INSTALL_ARGS[:6], ("install", "--no-dev", "--no-scripts", "--no-plugins",
                                                  "--prefer-dist", "--no-autoloader"))

    def test_php_binary_must_be_the_pinned_static_elf(self):
        # Checked before anything is executed: a wrapper script, a wrong digest, a bad pin.
        phar = self.t / "composer.phar"
        with mock.patch.object(BUILD, "COMPOSER_PHAR_SHA256", "0" * 64), \
                mock.patch.object(BUILD, "sha256_file", side_effect=lambda path: (
                    "0" * 64 if Path(path) == phar else hashlib.sha256(Path(path).read_bytes()).hexdigest())), \
                mock.patch.object(BUILD, "_run", side_effect=AssertionError("nothing may run")):
            wrapper = self.t / "php"; wrapper.write_bytes(b"#!/bin/sh\nexec /usr/bin/php \"$@\"\n")
            with self.assertRaisesRegex(BUILD.BuildFailed, "php_binary_not_elf"):
                BUILD.verify_toolchain(wrapper, hashlib.sha256(wrapper.read_bytes()).hexdigest(), phar, self.env, self.t)
            elf = self.t / "php-elf"; elf.write_bytes(b"\x7fELF fake static php")
            with self.assertRaisesRegex(BUILD.BuildFailed, "php_binary_sha256_mismatch"):
                BUILD.verify_toolchain(elf, "1" * 64, phar, self.env, self.t)
            with self.assertRaisesRegex(BUILD.BuildFailed, "php_sha256_invalid"):
                BUILD.verify_toolchain(elf, "not-a-digest", phar, self.env, self.t)
        self.assertEqual(BUILD.php_command(Path("/x/php"))[:2], ["/x/php", "-n"])

    def test_old_archive_must_be_the_live_archive(self):
        archive = self.t / "other.tar"
        with tarfile.open(archive, "w", format=tarfile.GNU_FORMAT) as tar:
            info = tarfile.TarInfo("vendor"); info.type = tarfile.DIRTYPE; tar.addfile(info)
        with self.assertRaisesRegex(BUILD.BuildFailed, "old_archive_not_the_live_archive"):
            BUILD._old_vendor(SimpleNamespace(old_archive=archive), self.t)
        self.assertIsNone(BUILD._old_vendor(SimpleNamespace(old_archive=None), self.t))
        self.assertEqual(BUILD.LIVE_ARCHIVE_SHA256,
                         "b098ed4b7accfc8aee20b42cca0eba4a84a09c62a54099238c8b1e6313787b00")

    def test_refuses_root(self):
        with mock.patch.object(BUILD.os, "geteuid", return_value=0), mock.patch("sys.stderr"):
            self.assertEqual(BUILD.main(["--composer-json", "a", "--composer-lock", "b", "--php", "p", "--php-sha256", "0" * 64,
                                         "--composer-phar", "c", "--out", str(self.t / "out")]), 1)
        self.assertFalse((self.t / "out").exists())


if __name__ == "__main__":
    unittest.main()
