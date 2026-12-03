#!/usr/bin/env python3
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m

M = load('coexistence', 'deploy/php-fpm-confinement/production-fixture-coexistence/1.0.0/fixtures.py')
T = load('fixture_original_tests', 'scripts/tests/php-fpm-confinement-composite-1-0-31-test.py')

class CoexistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = T.ProductionFixtures.sandbox(self.tmp.name)
        self.owner = (os.getuid(), os.getgid())
        self.file = self.root / M.CREDENTIAL.lstrip('/')
        self.file.parent.mkdir(mode=0o700)
        self.file.write_bytes(b'PRIVATE SYNTHETIC CREDENTIAL - never read by companion')
        self.file.chmod(0o600)
        self.original = T.ProductionFixtures.module()

    def test_real_fixture_prepare_check_revert_preserves_protected_file_without_open(self):
        before = M.protected_identity(self.root, self.owner)
        real_open = os.open
        def guarded_open(path, *args, **kwargs):
            if os.fspath(path) == str(self.file):
                raise AssertionError('protected file opened')
            return real_open(path, *args, **kwargs)
        with patch.object(os, 'open', guarded_open):
            result = M.operate(self.original, 'prepare', self.root, self.owner,
                               chown=lambda *a, **k: None)
            self.assertNotIn(M.CREDENTIAL, result['fixtures']['created_files'])
            check = M.operate(self.original, 'check', self.root, self.owner)
            self.assertEqual(check['fixtures']['collisions'], [])
            self.assertEqual(check['fixtures']['missing'], [])
            result = M.operate(self.original, 'revert', self.root, self.owner)
            self.assertNotIn(M.CREDENTIAL, result['fixtures']['removed_files'])
        self.assertEqual(M.protected_identity(self.root, self.owner), before)

    def test_symlink_hardlink_mode_empty_and_parent_write_refused(self):
        for kind in ('symlink', 'hardlink', 'mode', 'empty', 'parent'):
            with self.subTest(kind=kind):
                self.file.unlink()
                self.file.parent.chmod(0o700)
                self.file.write_bytes(b'synthetic')
                self.file.chmod(0o600)
                other = self.root / ('other-' + kind)
                if kind == 'symlink':
                    self.file.rename(other); self.file.symlink_to(other)
                elif kind == 'hardlink': os.link(self.file, other)
                elif kind == 'mode': self.file.chmod(0o640)
                elif kind == 'empty': self.file.write_bytes(b'')
                else: self.file.parent.chmod(0o777)
                with self.assertRaises((ValueError, OSError)):
                    M.operate(self.original, 'prepare', self.root, self.owner)
                self.assertFalse((self.root / 'etc/letsencrypt/archive/other.example').exists())

    def test_missing_credential_refuses_instead_of_creating_canary(self):
        self.file.unlink()
        with self.assertRaises(FileNotFoundError):
            M.operate(self.original, 'prepare', self.root, self.owner)
        self.assertFalse(self.file.exists())

    def test_replacement_during_operation_is_detected(self):
        def changed(*args, **kwargs):
            self.file.unlink(); self.file.write_bytes(b'replaced'); self.file.chmod(0o600)
            return {}
        with patch.object(self.original, 'inspect', changed):
            with self.assertRaisesRegex(ValueError, 'changed during operation'):
                M.operate(self.original, 'check', self.root, self.owner)

    def test_only_exact_inventory_entry_is_excluded(self):
        doc = M.companion_document(self.original)
        baseline = self.original.load_inventory()
        self.assertEqual([x for x in baseline['files'] if x['path'] != M.CREDENTIAL], doc['files'])
        self.assertEqual(baseline['directories'], doc['directories'])

if __name__ == '__main__': unittest.main()
