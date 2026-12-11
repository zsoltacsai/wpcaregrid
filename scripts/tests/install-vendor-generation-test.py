#!/usr/bin/env python3
"""Root-only B4 integration tests. All writes are under a private temporary directory."""
import fcntl
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]


class Install(unittest.TestCase):
    def setUp(self):
        self.assertEqual(os.geteuid(), 0, "use disposable root or a user namespace")
        tmp = tempfile.TemporaryDirectory(dir="/root")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("install_vendor_generation.py", "production_vendor_refresh_check.py"):
            shutil.copyfile(SCRIPTS / name, self.root / name)
        spec = importlib.util.spec_from_file_location("installer", self.root / "install_vendor_generation.py")
        self.i = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.i)
        self.c = self.i.load_checker()
        self.i.DEPLOY_LOCK = self.root / "deploy.lock"
        self.i.DEPLOY_LOCK.touch(mode=0o600)
        self.generations = self.root / ".vendor-generations"
        self.i.GENERATIONS_ROOT = self.generations
        self.vendor = self.root / "vendor"
        composer = self.vendor / "composer"
        composer.mkdir(parents=True)
        for path in (self.vendor, composer):
            path.chmod(0o755)
        packages = [{"name": "example/lib", "version": "1.0", "dist": {"reference": "abc"}}]
        (composer / "installed.json").write_text(json.dumps({
            "packages": packages, "dev": False, "dev-package-names": []}))
        for path in (self.vendor / "autoload.php", composer / "autoload_classmap.php",
                     composer / "autoload_real.php"):
            path.write_text("<?php")
        lock = self.root / "new.lock"
        lock.write_text(json.dumps({"packages": packages, "packages-dev": []}))
        pins = self.c.cmd_packages_digest(lock)
        self.target = self.generations / pins["packages_sha256"]
        self.args = SimpleNamespace(archive=self.root / "vendor.tar", lock=lock, generation=None,
                                    packages_sha256=self.target.name, verify_only=False, gc_report=False)
        self.build()

    def build(self, extra=None):
        def normalize(member):
            member.uid = member.gid = member.mtime = 0
            member.mode = 0o755 if member.isdir() else 0o644
            return member

        with tarfile.open(self.args.archive, "w") as tar:
            tar.add(self.vendor, "vendor", filter=normalize)
            if extra:
                tar.addfile(normalize(extra), io.BytesIO(b"x" * extra.size))
        self.args.archive_sha256 = hashlib.sha256(self.args.archive.read_bytes()).hexdigest()
        self.args.tree_sha256 = self.c.cmd_tree(self.vendor, True)["tree_sha256"]
        self.metadata = dict(schema=1, package_count=1, packages_sha256=self.target.name,
                             tree_sha256=self.args.tree_sha256, archive_sha256=self.args.archive_sha256,
                             build_lock_sha256=hashlib.sha256(self.args.lock.read_bytes()).hexdigest())
        (self.root / "generation.json").write_bytes(self.c.generation_json_bytes(self.metadata))

    def install(self):
        return self.i.run(self.c, self.args)

    def test_roundtrip_recheck_and_no_overwrite(self):
        self.assertEqual(self.install()["action"], "installed")
        inode = self.target.stat().st_ino
        self.assertEqual(self.install()["action"], "verified")
        self.args.verify_only = True
        self.assertEqual(self.install()["action"], "verified")
        file = self.target / "vendor/autoload.php"
        file.write_text("changed")
        self.args.verify_only = False
        with self.assertRaisesRegex(self.i.Refused, "invalid_generation"):
            self.install()
        self.assertEqual(self.target.stat().st_ino, inode)
        self.assertEqual(file.read_text(), "changed")

    def test_second_generation_keeps_first_readable_and_unchanged(self):
        self.install()
        first = self.target
        original = (first / "generation.json").read_bytes()
        old_lock = self.root / "old.lock"
        shutil.copyfile(self.args.lock, old_lock)
        for path in (self.args.lock, self.vendor / "composer/installed.json"):
            document = json.loads(path.read_bytes())
            document["packages"][0]["version"] = "2.0"
            path.write_text(json.dumps(document))
        self.args.packages_sha256 = self.c.cmd_packages_digest(self.args.lock)["packages_sha256"]
        self.target = self.generations / self.args.packages_sha256
        self.build()
        self.assertEqual(self.install()["action"], "installed")
        self.assertNotEqual(first, self.target)
        self.i.verify(self.c, first, old_lock, original)
        self.assertEqual(set(self.generations.iterdir()), {first, self.target})

    def test_read_only_modes_never_create(self):
        for mode in ("gc_report", "verify_only"):
            with patch.object(self.args, mode, True), self.assertRaisesRegex(self.i.Refused, "missing"):
                self.install()
            self.assertFalse(self.generations.exists())

    def test_gc_only_reports_and_preserves_partial_install(self):
        self.generations.mkdir()
        self.generations.chmod(0o755)
        partial = self.generations / ".incoming-old"
        partial.mkdir()
        self.install()
        release = self.root / ("a" * 40)
        (release / "vendor").mkdir(parents=True)
        (release / "vendor/autoload.php").write_bytes(self.c.bridge_v2_bytes(self.target.name))
        self.args.gc_report = True
        result = self.install()
        self.assertEqual(result["release_references"], [release.name])
        self.assertFalse(result["deletion_authorized"])
        self.assertTrue(partial.is_dir() and self.target.is_dir())

    def test_lock_missing_busy_or_untrusted(self):
        with self.i.DEPLOY_LOCK.open() as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.assertRaisesRegex(self.i.Refused, "busy"):
                self.install()
        self.i.DEPLOY_LOCK.chmod(0o644)
        with self.assertRaisesRegex(self.i.Refused, "invalid_deploy_lock"):
            self.install()
        self.i.DEPLOY_LOCK.unlink()
        with self.assertRaises(FileNotFoundError):
            self.install()
        self.assertFalse(self.generations.exists())

    def test_bad_tar_inventory(self):
        for name, kind in [("/outside", b"0"), ("vendor/../outside", b"0"), ("other/file", b"0"),
                           ("vendor/autoload.php", b"0"), ("vendor/x", b"2"),
                           ("vendor/x", b"1"), ("vendor/x", b"6")]:
            with self.subTest(name=name, kind=kind):
                extra = tarfile.TarInfo(name)
                extra.type = kind
                self.build(extra)
                with self.assertRaises(self.i.Refused):
                    self.install()
                self.assertEqual(list(self.generations.iterdir()), [])

    def test_bounds_and_interruption_leave_no_publication(self):
        for key in ("MAX_MEMBER", "MAX_MEMBERS"):
            with patch.object(self.i, key, 1), self.assertRaisesRegex(self.i.Refused, "archive_limit"):
                self.install()
        with patch.object(self.i, "verify", side_effect=OSError), self.assertRaises(OSError):
            self.install()
        self.assertEqual(list(self.generations.iterdir()), [])

    def test_pins_and_archive_bytes(self):
        for key in ("archive_sha256", "packages_sha256", "tree_sha256"):
            with patch.object(self.args, key, "0" * 64), self.assertRaises(self.i.Refused):
                self.install()
        self.args.archive.write_bytes(b"modified")
        with self.assertRaisesRegex(self.i.Refused, "archive_digest_mismatch"):
            self.install()
        self.assertFalse(self.generations.exists())

    def test_provenance_despite_matching_tree(self):
        (self.vendor / "composer/autoload_classmap.php").write_text(r"<?php return ['App\\Foo' => 'foo'];")
        self.build()
        with self.assertRaisesRegex(self.i.Refused, "provenance_exact"):
            self.install()
        self.assertFalse(self.target.exists())

    def test_existing_link_and_checker_drift(self):
        self.generations.mkdir()
        self.generations.chmod(0o755)
        self.target.symlink_to(self.root)
        with self.assertRaisesRegex(self.i.Refused, "untrusted_directory"):
            self.install()
        (self.root / "production_vendor_refresh_check.py").write_text("raise AssertionError")
        with self.assertRaisesRegex(self.i.Refused, "checker_pin_mismatch"):
            self.i.load_checker()


if __name__ == "__main__":
    unittest.main()
