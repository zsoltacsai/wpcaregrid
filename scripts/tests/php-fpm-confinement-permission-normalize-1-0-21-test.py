#!/usr/bin/env python3
"""Offline tests for the 1.0.21 post-install permission-normalization stage."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "deploy/php-fpm-confinement/1.0.21"
BUNDLE = ROOT / "deploy/php-fpm-confinement/orchestrators/1.0.21-post-io-v1"
STAGE = ROOT / "deploy/php-fpm-confinement/permission-normalize/1.0.21"
spec = importlib.util.spec_from_file_location("wpcg_permission_normalize_1021",
                                              STAGE / "normalize-permissions.py")
normalizer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = normalizer
spec.loader.exec_module(normalizer)

PINS = json.loads((STAGE / "pins.json").read_text())
OWNER = (os.getuid(), os.getgid())


def mode(path: Path) -> int:
    return stat.S_IMODE(os.lstat(path).st_mode)


class Gate221PermissionNormalizeTests(unittest.TestCase):
    def test_pinned_repository_trees_verify_exactly(self):
        for side, root in (("package", PKG), ("runner", BUNDLE)):
            result = normalizer.normalize(root, PINS[side], owner=OWNER, allow_nonroot=True,
                                          verify_parents=False, apply=False)
            self.assertEqual(result["files"], len(PINS[side]["files"]))
            self.assertEqual(result["dirs"], len(PINS[side]["dirs"]))
            self.assertEqual(result["repaired"], [])
        self.assertEqual(normalizer.git_tree_oid(PKG), PINS["package"]["tree"])
        self.assertEqual(normalizer.git_tree_oid(BUNDLE), PINS["runner"]["tree"])

    def test_stage_manifest_and_pin_metadata(self):
        declared = {}
        for row in (STAGE / "SHA256SUMS").read_text(encoding="ascii").splitlines():
            digest, name = row.split("  ", 1)
            self.assertNotIn(name, declared)
            declared[name] = digest
        self.assertEqual(set(declared), {"README.md", "normalize-permissions.py", "pins.json"})
        self.assertEqual({p.name for p in STAGE.iterdir()} - {"SHA256SUMS"}, set(declared))
        for name, digest in declared.items():
            self.assertEqual(hashlib.sha256((STAGE / name).read_bytes()).hexdigest(), digest, name)
        self.assertEqual(PINS["package"]["version"], "1.0.21")
        self.assertEqual(PINS["runner"]["version"], "1.0.21-post-io-v1")
        self.assertEqual(len(PINS["package"]["files"]), 21)
        self.assertEqual(len(PINS["package"]["dirs"]), 9)
        self.assertEqual(len(PINS["runner"]["files"]), 6)
        self.assertEqual(len(PINS["runner"]["dirs"]), 1)

    def _copy(self, temp: str, side: str) -> Path:
        destination = Path(temp) / side
        shutil.copytree(PKG if side == "package" else BUNDLE, destination)
        return destination

    def test_wrong_modes_are_repaired_to_exact_git_modes(self):
        with tempfile.TemporaryDirectory(prefix="wpcg-perm-repair-") as temp:
            root = self._copy(temp, "package")
            os.chmod(root, 0o700)
            os.chmod(root / "acceptance", 0o700)
            os.chmod(root / "acceptance/probe.py", 0o600)
            os.chmod(root / "apparmor/wpcaregrid-nginx", 0o666)
            result = normalizer.normalize(root, PINS["package"], owner=OWNER, allow_nonroot=True,
                                          verify_parents=False)
            self.assertEqual(mode(root), 0o755)
            self.assertEqual(mode(root / "acceptance"), 0o755)
            self.assertEqual(mode(root / "acceptance/probe.py"), 0o755)
            self.assertEqual(mode(root / "apparmor/wpcaregrid-nginx"), 0o644)
            repaired = {row["path"]: (row["from"], row["to"]) for row in result["repaired"]}
            self.assertEqual(repaired["acceptance"], ("0700", "0755"))
            self.assertEqual(repaired["acceptance/probe.py"], ("0600", "0755"))
            self.assertEqual(normalizer.git_tree_oid(root), PINS["package"]["tree"])
            self.assertEqual(hashlib.sha256((root / "SHA256SUMS").read_bytes()).hexdigest(),
                             PINS["package"]["sha256sums"])

    def test_tampered_bytes_refuse_before_any_chmod(self):
        with tempfile.TemporaryDirectory(prefix="wpcg-perm-tamper-") as temp:
            root = self._copy(temp, "package")
            os.chmod(root / "acceptance", 0o700)
            os.chmod(root / "acceptance/probe.py", 0o600)
            with open(root / "acceptance/probe.py", "ab") as stream:
                stream.write(b"\n# tampered\n")
            before = {p: mode(p) for p in (root / "acceptance", root / "acceptance/probe.py")}
            with self.assertRaises(normalizer.Refuse) as caught:
                normalizer.normalize(root, PINS["package"], owner=OWNER, allow_nonroot=True,
                                     verify_parents=False)
            self.assertEqual(caught.exception.code, "content-mismatch")
            self.assertEqual({p: mode(p) for p in before}, before)

    def test_pair_validates_both_trees_before_any_chmod(self):
        with tempfile.TemporaryDirectory(prefix="wpcg-perm-pair-preflight-") as temp:
            package = self._copy(temp, "package")
            runner = Path(temp) / "runner"
            shutil.copytree(BUNDLE, runner)
            os.chmod(package / "acceptance", 0o700)
            with open(runner / "README.md", "ab") as stream:
                stream.write(b"\n# tampered\n")
            with self.assertRaises(normalizer.Refuse) as caught:
                normalizer.normalize_pair(
                    package, PINS["package"], runner, PINS["runner"], owner=OWNER,
                    allow_nonroot=True, verify_parents=False)
            self.assertEqual(caught.exception.code, "content-mismatch")
            self.assertEqual(mode(package / "acceptance"), 0o700)

    def test_symlink_entry_refuses_without_chmod(self):
        with tempfile.TemporaryDirectory(prefix="wpcg-perm-symlink-") as temp:
            root = self._copy(temp, "package")
            os.chmod(root / "acceptance", 0o700)
            target = root / "acceptance/probe.py"
            os.unlink(target)
            os.symlink(root / "acceptance/fd-sender.py", target)
            with self.assertRaises(normalizer.Refuse) as caught:
                normalizer.normalize(root, PINS["package"], owner=OWNER, allow_nonroot=True,
                                     verify_parents=False)
            self.assertEqual(caught.exception.code, "symlink-entry")
            self.assertEqual(mode(root / "acceptance"), 0o700)

    def test_hardlink_entry_refuses_without_chmod(self):
        with tempfile.TemporaryDirectory(prefix="wpcg-perm-hardlink-") as temp:
            root = self._copy(temp, "package")
            os.chmod(root / "acceptance", 0o700)
            target = root / "acceptance/fd-sender.py"
            os.unlink(target)
            os.link(root / "acceptance/probe.py", target)
            self.assertEqual(os.lstat(target).st_nlink, 2)
            with self.assertRaises(normalizer.Refuse) as caught:
                normalizer.normalize(root, PINS["package"], owner=OWNER, allow_nonroot=True,
                                     verify_parents=False)
            self.assertEqual(caught.exception.code, "unexpected-object-type")
            self.assertEqual(mode(root / "acceptance"), 0o700)

    def test_unexpected_file_refuses_without_chmod(self):
        with tempfile.TemporaryDirectory(prefix="wpcg-perm-extra-") as temp:
            root = self._copy(temp, "package")
            os.chmod(root / "acceptance", 0o700)
            (root / "acceptance/extra.py").write_text("x")
            with self.assertRaises(normalizer.Refuse) as caught:
                normalizer.normalize(root, PINS["package"], owner=OWNER, allow_nonroot=True,
                                     verify_parents=False)
            self.assertEqual(caught.exception.code, "unexpected-file-set")
            self.assertEqual(mode(root / "acceptance"), 0o700)

    def test_wrong_ownership_refuses_without_chmod(self):
        with tempfile.TemporaryDirectory(prefix="wpcg-perm-owner-") as temp:
            root = self._copy(temp, "package")
            os.chmod(root / "acceptance", 0o700)
            with self.assertRaises(normalizer.Refuse) as caught:
                normalizer.normalize(root, PINS["package"], owner=(0, 0),
                                     verify_parents=False)
            self.assertIn(caught.exception.code, {"wrong-root-owner", "wrong-object-owner"})
            self.assertEqual(mode(root / "acceptance"), 0o700)

    def test_unrepairable_mode_is_a_refusal(self):
        with tempfile.TemporaryDirectory(prefix="wpcg-perm-chmod-") as temp:
            root = self._copy(temp, "package")
            os.chmod(root / "acceptance", 0o700)
            with patch.object(normalizer.os, "fchmod", side_effect=PermissionError("denied")):
                with self.assertRaises(normalizer.Refuse) as caught:
                    normalizer.normalize(root, PINS["package"], owner=OWNER, allow_nonroot=True,
                                         verify_parents=False)
            self.assertEqual(caught.exception.code, "chmod-refused")
            self.assertEqual(mode(root / "acceptance"), 0o700)

    def test_parent_chain_rejects_symlink_and_writable_ancestor(self):
        with tempfile.TemporaryDirectory(prefix="wpcg-perm-parent-") as temp:
            base = Path(temp) / "real"
            base.mkdir()
            link = Path(temp) / "link"
            link.symlink_to(base)
            with self.assertRaises(normalizer.Refuse) as caught:
                normalizer.verify_parent_chain(link, OWNER, True, True)
            self.assertEqual(caught.exception.code, "unsafe-parent-chain")
            with self.assertRaises(normalizer.Refuse) as caught:
                normalizer.verify_parent_chain(base, OWNER, True, False)
            self.assertIn(caught.exception.code, {"unsafe-parent-mode", "unsafe-parent-owner"})

    def test_report_is_exclusive_and_has_no_content_or_ownership_claim(self):
        with tempfile.TemporaryDirectory(prefix="wpcg-perm-report-") as temp:
            report_path = Path(temp) / "envelope" / "permission-normalize.json"
            package = {"repaired": [], "files": 21, "dirs": 9}
            runner = {"repaired": [], "files": 6, "dirs": 1}
            normalizer.write_report(report_path, PINS, package, runner,
                                    {"package": [], "runner": []}, owner=OWNER)
            info = os.lstat(report_path)
            self.assertTrue(stat.S_ISREG(info.st_mode))
            self.assertEqual(mode(report_path), 0o600)
            self.assertEqual(info.st_nlink, 1)
            report = json.loads(report_path.read_text())
            self.assertEqual(set(report), {"schema", "status", "mode_scope", "content_changed",
                                           "ownership_changed", "package", "runner", "repaired"})
            self.assertEqual(report["mode_scope"], "mode-bits-only")
            self.assertFalse(report["content_changed"])
            self.assertFalse(report["ownership_changed"])
            self.assertEqual(report["package"]["tree"], PINS["package"]["tree"])
            self.assertEqual(report["runner"]["tree"], PINS["runner"]["tree"])
            with self.assertRaises(normalizer.Refuse) as caught:
                normalizer.write_report(report_path, PINS, package, runner,
                                        {"package": [], "runner": []}, owner=OWNER)
            self.assertEqual(caught.exception.code, "report-exists")

    def test_apply_false_never_changes_a_mode(self):
        with tempfile.TemporaryDirectory(prefix="wpcg-perm-checkonly-") as temp:
            root = self._copy(temp, "package")
            os.chmod(root / "acceptance", 0o700)
            with self.assertRaises(normalizer.Refuse) as caught:
                normalizer.normalize(root, PINS["package"], owner=OWNER, allow_nonroot=True,
                                     verify_parents=False, apply=False)
            self.assertEqual(caught.exception.code, "post-mode-mismatch")
            self.assertEqual(mode(root / "acceptance"), 0o700)


if __name__ == "__main__":
    unittest.main(verbosity=2)
