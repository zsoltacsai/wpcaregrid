#!/usr/bin/env python3
"""Vendor refresh tooling: read-only checker and deterministic build helpers; synthetic, offline.

Includes the #595 B0 vendor-generation format (docs/PRODUCTION_VENDOR_GENERATION_FORMAT.md):
``packages-digest``, ``generation``, ``bridge-v2`` and the build's ``generation.json``.
"""
from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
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


# --- #595 B0: vendor generations ---------------------------------------------------------------

# Golden value: changes only if the generation-key formula changes (that would orphan every
# installed generation, so it must never change silently).
GOLDEN_MAP = {"acme/a": ("1.0.0", "r1"), "acme/b": ("2.0.0", "r2")}
GOLDEN_DIGEST = "0140eb23733d1f76d854fcf135caead32d4b439021584981d3e78fe4a80a4276"
SPEC_DIGEST = "4f8d69703946450a8165c523226fa1227b5baecc571a1cc754c0d029420b48e6"
# The exact v2 bridge of docs/PRODUCTION_VENDOR_GENERATION_FORMAT.md §4 (and the B design §1.3).
SPEC_BRIDGE = (
    "<?php\n"
    "// WP CareGrid per-release Composer root-namespace bridge (helper 2.1.42, vendor generation).\n"
    f"// Generation {SPEC_DIGEST}; generation bytes are never modified.\n"
    "$loader = require '/var/www/wpcaregrid-production/releases/.vendor-generations/"
    f"{SPEC_DIGEST}/vendor/autoload.php';\n"
    "$base = dirname(__DIR__);\n"
    "$loader->setPsr4('App\\\\', [$base . '/app']);\n"
    "$loader->setPsr4('Database\\\\Factories\\\\', [$base . '/database/factories']);\n"
    "$loader->setPsr4('Database\\\\Seeders\\\\', [$base . '/database/seeders']);\n"
    "return $loader;\n"
).encode()


def canonical(document: dict) -> bytes:
    return (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()


class Generation:
    """A synthetic generation directory (build layout) with a canonical generation.json."""

    def __init__(self, root: Path, lock: Path, packages=NEW, **vendor_kwargs):
        self.root, self.lock = root, lock
        root.mkdir(mode=0o755, parents=True)
        root.chmod(0o755)
        self.tree = Tree(root / "vendor")
        self.vendor = self.tree.vendor(packages, **vendor_kwargs)
        self.document = {
            "schema": 1, "packages_sha256": C.cmd_packages_digest(lock)["packages_sha256"],
            "tree_sha256": C.cmd_tree(self.vendor, require_root=False)["tree_sha256"],
            "archive_sha256": "a" * 64, "build_lock_sha256": hashlib.sha256(lock.read_bytes()).hexdigest(),
            "package_count": len(packages)}
        self.write()

    def write(self, raw: bytes | None = None, **over):
        path = self.root / "generation.json"
        if path.is_symlink() or path.exists():
            path.unlink()
        path.write_bytes(raw if raw is not None else canonical({**self.document, **over}))
        path.chmod(0o644)

    def check(self, installed=False, lock=None, root=None):
        return C.run(["generation", str(root or self.root), str(lock or self.lock)]
                     + (["--installed"] if installed else []))


def as_root(not_root: Path | None = None, real_lstat=os.lstat, uid: int = 1000, gid: int = 1000):
    """Pretend every inode except ``not_root`` is root:root (the --installed owner rules without root).

    ``not_root`` gets the given ``uid`` and ``gid``, so a test can break the owner and the group separately.
    """
    def fake(path, *args, **kwargs):
        st = real_lstat(path, *args, **kwargs)
        owner, group = (uid, gid) if not_root is not None and Path(path) == not_root else (0, 0)
        return os.stat_result((st.st_mode, st.st_ino, st.st_dev, st.st_nlink, owner, group, st.st_size,
                               int(st.st_atime), int(st.st_mtime), int(st.st_ctime)))
    return mock.patch.object(C.os, "lstat", fake)


def snapshot(root: Path) -> list:
    result = []
    for directory, dirnames, filenames in os.walk(root):
        for name in sorted(dirnames + filenames):
            path = Path(directory) / name
            st = os.lstat(path)
            body = path.read_bytes() if path.is_file() and not path.is_symlink() else b""
            result.append((str(path), st.st_mode, st.st_mtime_ns, st.st_nlink, hashlib.sha256(body).hexdigest()))
    return sorted(result)


class PackagesDigest(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory(); self.t = Path(self._t.name)

    def tearDown(self):
        self._t.cleanup()

    def digest(self, packages, name="x.lock", **extra):
        path = self.t / name
        path.write_text(json.dumps({"packages": packages, "packages-dev": [], **extra}))
        return C.run(["packages-digest", str(path)])

    def test_formula_is_pinned(self):
        self.assertEqual(C.packages_sha256(GOLDEN_MAP), GOLDEN_DIGEST)
        self.assertEqual(GOLDEN_DIGEST, hashlib.sha256(
            b'{"acme/a":["1.0.0","r1"],"acme/b":["2.0.0","r2"]}').hexdigest())
        result = self.digest([pkg("acme/b", "2.0.0", "r2"), pkg("acme/a", "1.0.0", "r1")])
        self.assertEqual((result["result"], result["packages_sha256"], result["package_count"]),
                         ("PASS", GOLDEN_DIGEST, 2))
        self.assertEqual(result["generation_dir"],
                         "/var/www/wpcaregrid-production/releases/.vendor-generations/" + GOLDEN_DIGEST)

    def test_only_the_package_map_counts(self):
        base = self.digest(NEW)["packages_sha256"]
        # Order, content-hash, packages-dev, extra package fields and JSON whitespace do not count (D2).
        self.assertEqual(self.digest(list(reversed(NEW)), "a.lock", **{"content-hash": "x"})["packages_sha256"], base)
        path = self.t / "b.lock"
        path.write_text(json.dumps({"content-hash": "y", "packages-dev": [pkg("phpunit/phpunit")],
                                    "packages": [{**p, "description": "d"} for p in NEW]}, indent=4))
        self.assertEqual(C.run(["packages-digest", str(path)])["packages_sha256"], base)
        # Version and reference do count; dist wins over source; source is the fallback.
        changed = [pkg("acme/a", "1.0.1")] + NEW[1:]
        self.assertNotEqual(self.digest(changed, "c.lock")["packages_sha256"], base)
        reref = [pkg("acme/a", ref="other")] + NEW[1:]
        self.assertNotEqual(self.digest(reref, "d.lock")["packages_sha256"], base)
        both = [{**NEW[0], "source": {"type": "git", "reference": "ignored"}}] + NEW[1:]
        self.assertEqual(self.digest(both, "e.lock")["packages_sha256"], base)
        source_only = [{"name": "acme/a", "version": "1.0.0", "source": {"reference": "racme-a"}}] + NEW[1:]
        self.assertEqual(self.digest(source_only, "f.lock")["packages_sha256"], base)

    def test_invalid_locks_fail(self):
        for name, packages in (("dup", [pkg("acme/a"), pkg("acme/a")]), ("name", [pkg("Acme/A")]),
                               ("noref", [{"name": "acme/a", "version": "1"}]), ("empty", []),
                               ("path", [pkg("acme/a", ref="../../x y")])):
            self.assertEqual(self.digest(packages, name + ".lock")["result"], "FAIL", name)
        (self.t / "bad.lock").write_text("{")
        self.assertEqual(C.run(["packages-digest", str(self.t / "bad.lock")])["result"], "FAIL")
        self.assertEqual(C.run(["packages-digest", str(self.t / "missing.lock")])["result"], "FAIL")

    def test_digest_agrees_with_the_helper_exact_rule(self):
        """Common fixture: equal digests <=> helper 2.1.41 exact package-map rule PASS."""
        vendor = Tree(self.t / "shared").vendor(NEW)
        profile = dataclasses.replace(HELPER.STAGING_NEXT_PROFILE, expected_owner_uid=os.getuid(),
                                      shared_vendor_dir=vendor, receipts_dir=self.t)
        observed = C.packages_sha256(C._package_map(C._installed(vendor)["packages"]))
        cases = {
            "same": list(reversed(NEW)), "version": [pkg("acme/a", "1.0.1")] + NEW[1:],
            "reference": [pkg("acme/a", ref="zz")] + NEW[1:], "missing": NEW[1:],
            "extra": NEW + [pkg("acme/c")],
            "source": [{"name": "acme/a", "version": "1.0.0", "source": {"reference": "racme-a"}}] + NEW[1:],
        }
        for name, packages in cases.items():
            release = self.t / name
            release.mkdir(mode=0o755)
            lock = release / "composer.lock"
            lock.write_text(json.dumps({"packages": packages, "packages-dev": []})); lock.chmod(0o644)
            try:
                HELPER._verify_shared_vendor_for_lock(profile, release, require_bridge=False)
                helper_pass = True
            except HELPER.DeployRefused as refused:
                self.assertEqual(str(refused), "composer_vendor_lock_mismatch", name)
                helper_pass = False
            same = C.cmd_packages_digest(lock)["packages_sha256"] == observed
            self.assertEqual(same, helper_pass, name)
            self.assertEqual(helper_pass, name in ("same", "source"), name)


class BridgeV2(unittest.TestCase):
    def test_bytes_are_the_spec(self):
        self.assertEqual(C.bridge_v2_bytes(SPEC_DIGEST), SPEC_BRIDGE)
        result = C.run(["bridge-v2", SPEC_DIGEST])
        self.assertEqual((result["result"], result["bridge_sha256"], result["bridge_php"].encode()),
                         ("PASS", hashlib.sha256(SPEC_BRIDGE).hexdigest(), SPEC_BRIDGE))

    def test_layout_equals_the_helper_v1_bridge_except_the_loader(self):
        profile = dataclasses.replace(HELPER.STAGING_NEXT_PROFILE, shared_vendor_dir=Path("/x/shared/vendor"))
        v1 = HELPER._vendor_bridge_bytes(profile).split(b"\n")
        v2 = C.bridge_v2_bytes(SPEC_DIGEST).split(b"\n")
        self.assertEqual(len(v1), len(v2))
        self.assertEqual((v1[0], v1[4:]), (v2[0], v2[4:]))
        self.assertEqual([p for p, _ in HELPER._ROOT_AUTOLOAD_PREFIXES], list(C.ROOT_PREFIXES))
        self.assertEqual(HELPER._ROOT_AUTOLOAD_PREFIXES, C.ROOT_AUTOLOAD_PREFIXES)
        for value in ("a'b", "c\\d", "App\\", "/x/y"):
            self.assertEqual(C._php_single_quoted(value), HELPER._php_single_quoted(value))
        # The generation root is a direct child of the production release_root (D1), not a release name.
        self.assertEqual(str(Path(C.GENERATIONS_ROOT).parent), "/var/www/wpcaregrid-production/releases")
        self.assertIsNone(HELPER.APPLICATION_SHA_RE.match(Path(C.GENERATIONS_ROOT).name))

    def test_classification_is_strict(self):
        raw = C.bridge_v2_bytes(SPEC_DIGEST)
        self.assertEqual(C.bridge_v2_digest(raw), SPEC_DIGEST)
        other = "b" * 64
        self.assertEqual(C.bridge_v2_digest(C.bridge_v2_bytes(other)), other)
        profile = dataclasses.replace(HELPER.STAGING_NEXT_PROFILE, shared_vendor_dir=Path("/x/shared/vendor"))
        for mutated in (
                raw.replace(SPEC_DIGEST.encode(), other.encode(), 1),  # comment and loader disagree
                raw.replace(f"{SPEC_DIGEST}/vendor".encode(), f"{other}/vendor".encode()),
                raw + b"\n", raw[:-1], raw.replace(b"\n", b"\r\n"), b" " + raw,
                raw.replace(SPEC_DIGEST.encode(), SPEC_DIGEST.upper().encode()),
                raw.replace(b".vendor-generations", b"vendor-generations"),
                raw.replace(b"return $loader;", b"return $loader; // x"),
                raw.replace(b"'/app'", b"'/app2'"),
                HELPER._vendor_bridge_bytes(profile), b""):
            self.assertIsNone(C.bridge_v2_digest(mutated), mutated[:200])
        # The strict pattern alone (before the byte-exact regeneration) binds both digest mentions
        # and the whole file.
        self.assertIsNone(C.BRIDGE_V2_RE.fullmatch(raw.replace(SPEC_DIGEST.encode(), other.encode(), 1)))
        self.assertIsNotNone(C.BRIDGE_V2_RE.fullmatch(raw))
        evil = raw + b"<?php evil();"
        with mock.patch.object(C, "bridge_v2_bytes", side_effect=lambda digest: evil):
            # Regeneration disabled: the pattern alone must still refuse trailing bytes.
            self.assertIsNone(C.bridge_v2_digest(evil))
        lax = re.compile(rb".*?(?P<digest>[0-9a-f]{64}).*", re.DOTALL)
        with mock.patch.object(C, "BRIDGE_V2_RE", lax):
            # Pattern disabled: the byte-exact regeneration alone must still refuse anything else.
            self.assertEqual(C.bridge_v2_digest(raw), SPEC_DIGEST)
            self.assertIsNone(C.bridge_v2_digest(evil))
            self.assertIsNone(C.bridge_v2_digest(raw.replace(b"'/app'", b"'/evil'")))

    def test_invalid_digest_is_refused(self):
        for value in ("../../etc/passwd", "a" * 63, "A" * 64, "a" * 65, "a" * 64 + "\n", "a" * 32 + "/" + "a" * 31,
                      ""):
            result = C.run(["bridge-v2", value])
            self.assertEqual((result["result"], result["reason"]), ("FAIL", "generation_digest_invalid"), value)
            with self.assertRaises(C.CheckFailed):
                C.bridge_v2_bytes(value)

    def test_cli_raw_and_json_are_deterministic(self):
        def capture(argv):
            buffer = io.BytesIO()
            wrapper = io.TextIOWrapper(buffer, encoding="utf-8")
            with mock.patch("sys.stdout", wrapper):
                code = C.main(argv)
                wrapper.flush()
            return code, buffer.getvalue()
        code, out = capture(["bridge-v2", SPEC_DIGEST, "--raw"])
        self.assertEqual((code, out), (0, SPEC_BRIDGE))
        first, second = capture(["bridge-v2", SPEC_DIGEST]), capture(["bridge-v2", SPEC_DIGEST])
        self.assertEqual(first, second)
        self.assertEqual(json.loads(first[1])["bridge_php"].encode(), SPEC_BRIDGE)
        code, out = capture(["bridge-v2", "../x", "--raw"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["result"], "FAIL")


class GenerationJson(unittest.TestCase):
    DOC = {"schema": 1, "packages_sha256": "1" * 64, "tree_sha256": "2" * 64, "archive_sha256": "3" * 64,
           "build_lock_sha256": "4" * 64, "package_count": 97}

    def test_canonical_bytes_round_trip(self):
        raw = C.generation_json_bytes(dict(reversed(list(self.DOC.items()))))
        self.assertEqual(raw, canonical(self.DOC))
        self.assertTrue(raw.startswith(b'{"archive_sha256":"333') and raw.endswith(b',"tree_sha256":"' + b"2" * 64 + b'"}\n'))
        self.assertEqual(C.parse_generation_json(raw), self.DOC)

    def test_strict_parser_refuses(self):
        good = canonical(self.DOC)
        cases = {
            "missing_key": canonical({k: v for k, v in self.DOC.items() if k != "archive_sha256"}),
            "unknown_key": canonical({**self.DOC, "note": "x"}),
            "duplicate_key": good[:-2] + b',"schema":1}\n',
            "spaces": json.dumps(self.DOC, sort_keys=True).encode() + b"\n",
            "unsorted": (json.dumps(dict(reversed(list(self.DOC.items()))), separators=(",", ":")) + "\n").encode(),
            "no_newline": good[:-1], "crlf": good[:-1] + b"\r\n",
            "schema_bool": canonical({**self.DOC, "schema": True}), "schema_2": canonical({**self.DOC, "schema": 2}),
            "count_bool": canonical({**self.DOC, "package_count": True}),
            "count_zero": canonical({**self.DOC, "package_count": 0}),
            "count_big": canonical({**self.DOC, "package_count": 513}),
            "count_str": canonical({**self.DOC, "package_count": "97"}),
            "count_float": canonical({**self.DOC, "package_count": 97.0}),
            "digest_upper": canonical({**self.DOC, "tree_sha256": "A" * 64}),
            "digest_short": canonical({**self.DOC, "tree_sha256": "a" * 63}),
            "digest_escape": canonical({**self.DOC, "packages_sha256": "../" + "a" * 61}),
            "nan": good.replace(b'"package_count":97', b'"package_count":NaN'),
            "too_large": good[:-2] + b" " * 4096 + b"}\n",
            "not_utf8": b"\xff" + good, "array": b"[]\n", "empty": b"",
        }
        for name, raw in cases.items():
            with self.assertRaises(C.CheckFailed, msg=name):
                C.parse_generation_json(raw)
        # Each layer on its own (the canonical-bytes rule would also catch these).
        for raw, reason in ((cases["duplicate_key"], "generation_json_duplicate_key"),
                            (cases["too_large"], "generation_json_too_large"),
                            (cases["nan"], "generation_json_invalid"),
                            (cases["spaces"], "generation_json_not_canonical")):
            with self.assertRaises(C.CheckFailed) as caught:
                C.parse_generation_json(raw)
            self.assertEqual(str(caught.exception), reason)


class GenerationCheck(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory(); self.t = Path(self._t.name)
        self.lock = write_lock(self.t / "composer.lock", NEW)
        self.gen = Generation(self.t / "out", self.lock)

    def tearDown(self):
        self._t.cleanup()

    def failed(self, result):
        self.assertEqual(result["result"], "FAIL", result)
        return set(result.get("failed", ())) | ({result["reason"]} if "reason" in result else set())

    def test_build_layout_passes_and_output_is_deterministic(self):
        result = self.gen.check()
        self.assertEqual((result["result"], result["layout"], result["package_count"]), ("PASS", "build", len(NEW)), result)
        self.assertFalse(result["production_path"])
        # The build output also holds the archive and the receipt; the build layout ignores them.
        (self.gen.root / "build-receipt.json").write_text("{}")
        again = self.gen.check()
        self.assertEqual(json.dumps(result, sort_keys=True), json.dumps(again, sort_keys=True))
        # Same tree at another path, built independently: byte-identical verdict.
        other = Generation(self.t / ("y" * 80) / "out", self.lock)
        self.assertEqual(json.dumps(other.check(), sort_keys=True), json.dumps(result, sort_keys=True))

    def test_wrong_digests_and_counts_fail(self):
        self.gen.write(packages_sha256="e" * 64)
        self.assertEqual(self.failed(self.gen.check()),
                         {"lock_packages_sha256_matches", "installed_packages_sha256_matches"})
        self.gen.write(tree_sha256="e" * 64)
        self.assertEqual(self.failed(self.gen.check()), {"tree_sha256_matches"})
        self.gen.write(package_count=len(NEW) + 1)
        self.assertEqual(self.failed(self.gen.check()), {"package_count_matches"})
        self.gen.write(build_lock_sha256="e" * 64)
        self.assertEqual(self.failed(self.gen.check()), {"lock_sha256_matches"})
        self.gen.write()
        # A lock with the same package map but other bytes (content-hash): same key, other build lock.
        relock = self.t / "relock.lock"
        relock.write_text(json.dumps({"content-hash": "z", "packages": NEW, "packages-dev": []}))
        self.assertEqual(self.failed(self.gen.check(lock=relock)), {"lock_sha256_matches"})
        # A lock with another package map: nothing about it matches the generation.
        other = write_lock(self.t / "other.lock", OLD)
        self.assertEqual(self.failed(self.gen.check(lock=other)),
                         {"lock_sha256_matches", "lock_packages_sha256_matches", "provenance_exact"})

    def test_generation_json_problems_fail(self):
        self.gen.write(raw=json.dumps(self.gen.document, indent=1).encode())
        self.assertIn("generation_json_not_canonical", self.failed(self.gen.check()))
        self.gen.write(raw=canonical({**self.gen.document, "extra": 1}))
        self.assertIn("generation_json_keys_invalid", self.failed(self.gen.check()))
        self.gen.write(raw=canonical({**self.gen.document, "packages_sha256": "../" + "a" * 61}))
        self.assertIn("generation_json_packages_sha256_invalid", self.failed(self.gen.check()))
        self.gen.write()
        (self.gen.root / "generation.json").chmod(0o664)
        self.assertEqual(self.failed(self.gen.check()), {"generation_json_mode"})
        (self.gen.root / "generation.json").chmod(0o644)
        os.link(self.gen.root / "generation.json", self.t / "hardlink")
        self.assertEqual(self.failed(self.gen.check()), {"generation_json_mode"})
        (self.t / "hardlink").unlink()
        real = self.t / "real.json"; real.write_bytes((self.gen.root / "generation.json").read_bytes())
        (self.gen.root / "generation.json").unlink()
        self.assertIn("[Errno 2]", next(iter(self.failed(self.gen.check()))))  # missing file
        os.symlink(real, self.gen.root / "generation.json")
        self.assertEqual(self.failed(self.gen.check()), {"generation_json_not_regular_file"})

    def test_tree_tampering_fails(self):
        target = self.gen.vendor / "acme/a/src/Lib.php"
        for tamper, restore in (
                (lambda: target.write_bytes(b"<?php // tampered"), lambda: target.write_bytes(b"<?php // acme/a")),
                (lambda: self.gen.tree.file("acme/a/src/Extra.php"), lambda: (self.gen.vendor / "acme/a/src/Extra.php").unlink()),
                (lambda: target.unlink(), lambda: self.gen.tree.file("acme/a/src/Lib.php", b"<?php // acme/a"))):
            tamper()
            self.assertIn("tree_sha256_matches", self.failed(self.gen.check()))
            restore()
            self.assertEqual(self.gen.check()["result"], "PASS")

    def test_links_modes_and_special_files_fail(self):
        for make, undo in (
                (lambda p: os.symlink("/etc/passwd", p), None),
                (lambda p: os.symlink("../../../outside", p), None),
                (lambda p: os.mkfifo(p), None),
                (lambda p: os.link(self.gen.vendor / "acme/b/src/Lib.php", p), None)):
            path = self.gen.vendor / "acme/a/x.php"
            make(path)
            # A symlink or FIFO has no digest entry; a hardlink changes nothing but nlink: tree_clean catches all.
            self.assertIn("tree_clean", self.failed(self.gen.check()), make)
            path.unlink()
        for path, mode in ((self.gen.vendor / "acme/a/src/Lib.php", 0o600), (self.gen.vendor / "acme/a/src/Lib.php", 0o664),
                           (self.gen.vendor / "acme/a/src/Lib.php", 0o755), (self.gen.vendor / "acme", 0o700),
                           (self.gen.vendor / "acme", 0o775)):
            original = stat_mode(path)
            path.chmod(mode)
            self.assertEqual(self.failed(self.gen.check()), {"tree_clean"}, (path, oct(mode)))
            path.chmod(original)
        self.assertEqual(self.gen.check()["result"], "PASS")

    def test_vendor_and_directory_links_fail(self):
        os.rename(self.gen.vendor, self.t / "real-vendor")
        os.symlink(self.t / "real-vendor", self.gen.vendor)
        self.assertEqual(self.failed(self.gen.check()), {"vendor_root_metadata_invalid"})
        self.gen.vendor.unlink(); os.rename(self.t / "real-vendor", self.gen.vendor)
        os.symlink(self.gen.root, self.t / "linked-gen")
        self.assertEqual(self.failed(self.gen.check(root=self.t / "linked-gen")), {"generation_dir_invalid"})
        self.assertIn("[Errno 2]", next(iter(self.failed(self.gen.check(root=self.t / "nope")))))
        (self.gen.vendor / "autoload.php").unlink()
        self.assertIn("vendor/autoload.php", next(iter(self.failed(self.gen.check()))))

    def test_dev_and_shadow_fail(self):
        dev = Generation(self.t / "dev", self.lock, dev_names=["acme/a"])
        self.assertEqual(self.failed(dev.check()), {"dev_package_names_empty"})
        devtrue = Generation(self.t / "devtrue", self.lock, dev=True)
        self.assertEqual(self.failed(devtrue.check()), {"installed_dev_not_false"})
        shadow = Generation(self.t / "shadow", self.lock, classmap=b"<?php return array('App\\\\X' => 'y');")
        self.assertEqual(self.failed(shadow.check()), {"provenance_exact"})
        auth = Generation(self.t / "auth", self.lock, real=b"<?php $loader->setClassMapAuthoritative(true);")
        self.assertEqual(self.failed(auth.check()), {"provenance_exact"})
        extra = Generation(self.t / "extra", self.lock, packages=NEW + [pkg("acme/c")])
        extra.write(packages_sha256=extra.document["packages_sha256"])
        self.assertEqual(self.failed(extra.check()),
                         {"installed_packages_sha256_matches", "provenance_exact"})

    def test_installed_layout(self):
        digest = self.gen.document["packages_sha256"]
        installed = self.t / ".vendor-generations" / digest
        installed.parent.mkdir()
        os.rename(self.gen.root, installed)
        self.gen.root, self.gen.vendor = installed, installed / "vendor"
        # Not root-owned (this test does not run as root): refused.
        self.assertEqual(self.failed(self.gen.check(installed=True)), {"vendor_root_metadata_invalid"})
        with as_root():
            result = self.gen.check(installed=True)
            self.assertEqual((result["result"], result["layout"]), ("PASS", "installed"), result)
            (installed / "build-receipt.json").write_text("{}")
            self.assertEqual(self.failed(self.gen.check(installed=True)), {"directory_inventory_exact"})
            (installed / "build-receipt.json").unlink()
            installed.chmod(0o700)
            self.assertEqual(self.failed(self.gen.check(installed=True)), {"directory_metadata"})
            installed.chmod(0o755)
            for name in (".incoming-abcdef", "e" * 64, digest[:-1]):
                moved = installed.parent / name
                os.rename(installed, moved)
                self.assertEqual(self.failed(self.gen.check(installed=True, root=moved)), {"directory_name_matches"})
                os.rename(moved, installed)
            self.assertEqual(self.gen.check(installed=True)["result"], "PASS")
        # The owner (uid) and the group (gid) are broken separately: each alone must fail.
        for uid, gid in ((1000, 1000), (1000, 0), (0, 1000)):
            for path, expected in ((installed, {"directory_metadata"}),
                                   (installed / "generation.json", {"generation_json_owner"}),
                                   (self.gen.vendor / "acme/a/src/Lib.php", {"tree_clean"}),
                                   (self.gen.vendor / "acme", {"tree_clean"}),
                                   (self.gen.vendor, {"vendor_root_metadata_invalid"})):
                with as_root(not_root=path, uid=uid, gid=gid):
                    self.assertEqual(self.failed(self.gen.check(installed=True)), expected, (path, uid, gid))
        # The vendor root itself is part of "root:root of the whole tree": a group-only difference fails too,
        # and the build layout (no --installed) does not look at owners at all.
        with as_root(not_root=self.gen.vendor, uid=0, gid=1000):
            self.assertEqual(self.failed(self.gen.check(installed=True)), {"vendor_root_metadata_invalid"})
            self.assertEqual(self.gen.check(installed=False)["result"], "PASS")

    def test_checker_never_writes(self):
        before = snapshot(self.t)
        for argv in (["generation", str(self.gen.root), str(self.lock)],
                     ["generation", str(self.gen.root), str(self.lock), "--installed"],
                     ["packages-digest", str(self.lock)], ["bridge-v2", SPEC_DIGEST],
                     ["tree", str(self.gen.vendor)], ["provenance", str(self.lock), str(self.gen.vendor)]):
            with mock.patch("sys.stdout", io.StringIO()):
                C.main(argv)
        self.assertEqual(snapshot(self.t), before)
        source = (ROOT / "scripts/production_vendor_refresh_check.py").read_text()
        for forbidden in ("write_bytes", "write_text", "O_WRONLY", "O_CREAT", "O_RDWR", "os.remove", "unlink(",
                          "rename(", "chmod(", "chown(", "mkdir(", "rmtree", "shutil", "subprocess", "open(path, \"w"):
            self.assertNotIn(forbidden, source, forbidden)

    def test_cli_usage(self):
        for argv in (["generation", "a"], ["generation", "a", "b", "--raw"], ["generation", "a", "b", "--released"],
                     ["bridge-v2"], ["bridge-v2", "a", "--installed"], ["bridge-v2", "a", "b"],
                     ["packages-digest"], ["packages-digest", "a", "--installed"], ["packages-digest", "a", "b"]):
            self.assertIsNone(C.run(argv), argv)


def stat_mode(path: Path) -> int:
    return os.lstat(path).st_mode & 0o7777


class BuildGeneration(unittest.TestCase):
    """build_production_vendor.py end to end with Composer replaced by a synthetic install."""

    def setUp(self):
        self._t = tempfile.TemporaryDirectory(); self.t = Path(self._t.name)
        self.lock = write_lock(self.t / "composer.lock", NEW)
        self.json = self.t / "composer.json"; self.json.write_text("{}")
        real_run = BUILD._run

        def fake_run(argv, cwd, env):
            if argv[0] == "tar":
                return real_run(argv, cwd, env)
            if "install" in argv:
                Tree(Path(cwd) / "vendor").vendor(NEW)
            return ""
        toolchain = {"php": "php", "php_version": "8.5.0", "php_sha256": "0" * 64,
                     "composer_version": "2.8.4", "composer_phar_sha256": BUILD.COMPOSER_PHAR_SHA256}
        for patcher in (mock.patch.object(BUILD, "_run", side_effect=fake_run),
                        mock.patch.object(BUILD, "verify_toolchain", return_value=toolchain)):
            patcher.start(); self.addCleanup(patcher.stop)

    def tearDown(self):
        self._t.cleanup()

    def build(self, out: Path, *extra) -> int:
        self.stderr = io.StringIO()
        with mock.patch("sys.stdout", io.StringIO()), mock.patch("sys.stderr", self.stderr):
            return BUILD.main(["--composer-json", str(self.json), "--composer-lock", str(self.lock), "--php", "p",
                               "--php-sha256", "0" * 64, "--composer-phar", "c", "--out", str(out), *extra])

    def test_receipt_and_generation_json_and_the_checker_agree(self):
        out = self.t / "out"
        self.assertEqual(self.build(out, "--repeat"), 0)
        receipt = json.loads((out / "build-receipt.json").read_text())
        raw = (out / "generation.json").read_bytes()
        document = C.parse_generation_json(raw)
        self.assertEqual(stat_mode(out / "generation.json"), 0o644)
        expected = C.cmd_packages_digest(self.lock)
        self.assertEqual(receipt["packages_sha256"], expected["packages_sha256"])
        self.assertEqual(receipt["repeat"]["packages_sha256"], expected["packages_sha256"])
        self.assertEqual(receipt["generation_json_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(document, {
            "schema": 1, "packages_sha256": expected["packages_sha256"], "tree_sha256": receipt["tree_sha256"],
            "archive_sha256": receipt["archive_sha256"], "build_lock_sha256": expected["lock_sha256"],
            "package_count": len(NEW)})
        self.assertEqual(BUILD.sha256_file(out / receipt["archive"]), document["archive_sha256"])
        # The documented off-host check: extract the archive next to generation.json, then `generation`.
        old_umask = os.umask(0o022)
        try:
            subprocess.run(["tar", "-xf", str(out / receipt["archive"]), "-C", str(out)], check=True)
        finally:
            os.umask(old_umask)
        result = C.run(["generation", str(out), str(self.lock)])
        self.assertEqual(result["result"], "PASS", result)
        # Deterministic: a second, independent build gives byte-identical generation.json and archive.
        second = self.t / ("z" * 50) / "out2"
        second.parent.mkdir()
        self.assertEqual(self.build(second), 0)
        self.assertEqual((second / "generation.json").read_bytes(), raw)
        self.assertEqual(BUILD.sha256_file(second / receipt["archive"]), document["archive_sha256"])

    def test_repeat_compares_packages_sha256_of_the_second_build(self):
        """The two builds read the same lock, so only a stub can make the second key differ: it must still fail."""
        real = BUILD.packages_digest
        calls = []

        def second_differs(lock, vendor):
            calls.append(lock)
            return real(lock, vendor) if len(calls) == 1 else "9" * 64
        out = self.t / "out"
        with mock.patch.object(BUILD, "packages_digest", side_effect=second_differs):
            self.assertEqual(self.build(out, "--repeat"), 1)
        self.assertEqual(len(calls), 2)
        self.assertIn("build_not_reproducible", self.stderr.getvalue())
        self.assertFalse((out / "generation.json").exists())
        self.assertFalse((out / "build-receipt.json").exists())

    def test_lock_is_read_once_and_the_hash_and_the_key_come_from_the_same_bytes(self):
        original = self.lock.read_bytes()
        original_key = C.cmd_packages_digest(self.lock)["packages_sha256"]
        real = BUILD._run

        def swap_source_lock(argv, cwd, env):
            if "install" in argv:
                write_lock(self.lock, OLD)  # the source lock changes after it was read
            return real(argv, cwd, env)
        out = self.t / "out"
        with mock.patch.object(BUILD, "_run", side_effect=swap_source_lock):
            self.assertEqual(self.build(out, "--repeat"), 0)
        document = C.parse_generation_json((out / "generation.json").read_bytes())
        self.assertEqual(document["build_lock_sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(document["packages_sha256"], original_key)
        self.assertEqual(json.loads((out / "build-receipt.json").read_text())["inputs"]["composer_lock_sha256"],
                         document["build_lock_sha256"])

    def test_the_build_copy_of_the_lock_must_not_change_during_the_build(self):
        real = BUILD._run

        def rewrite_build_lock(argv, cwd, env):
            if "install" in argv:
                write_lock(Path(cwd) / "composer.lock", OLD)
            return real(argv, cwd, env)
        out = self.t / "out"
        with mock.patch.object(BUILD, "_run", side_effect=rewrite_build_lock):
            self.assertEqual(self.build(out), 1)
        self.assertIn("build_lock_changed", self.stderr.getvalue())
        self.assertFalse((out / "generation.json").exists())

    def test_packages_digest_must_agree_with_installed(self):
        vendor = Tree(self.t / "v").vendor(NEW)
        self.assertEqual(BUILD.packages_digest(self.lock, vendor), C.cmd_packages_digest(self.lock)["packages_sha256"])
        other = write_lock(self.t / "other.lock", OLD)
        with self.assertRaisesRegex(BUILD.BuildFailed, "packages_sha256_mismatch"):
            BUILD.packages_digest(other, vendor)

    def test_generation_json_is_written_once_and_never_through_a_link(self):
        values = dict(packages_sha256="1" * 64, tree_sha256="2" * 64, archive_sha256="3" * 64,
                      build_lock_sha256="4" * 64, package_count=5)
        out = self.t / "o"; out.mkdir()
        digest = BUILD.write_generation_json(out, **values)
        self.assertEqual(digest, hashlib.sha256((out / "generation.json").read_bytes()).hexdigest())
        with self.assertRaises(FileExistsError):
            BUILD.write_generation_json(out, **values)
        link = self.t / "l"; link.mkdir()
        os.symlink(self.t / "target", link / "generation.json")
        with self.assertRaises(OSError):
            BUILD.write_generation_json(link, **values)
        self.assertFalse((self.t / "target").exists())
        with self.assertRaises(C.CheckFailed):
            BUILD.write_generation_json(self.t / "o", **{**values, "tree_sha256": "../x"})


if __name__ == "__main__":
    unittest.main()
