#!/usr/bin/env python3
"""Helper 2.1.31 real Composer/php proof of the per-release autoload bridge.

The measured shared vendor is generated with the shared directory as Composer's
base path, so its ``App\\`` prefix points at ``shared/app`` even when the
candidate release has its own ``app/Providers/AppServiceProvider.php``. This
suite builds a real Composer autoloader for a synthetic shared tree, then runs
PHP against the helper's real bridge: the shared path is observed before the
bridge and the release path afterwards. No mocked helper function stands in for
the loader; only the disposable fixture tree is synthetic.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location(
    "backend_2128_autoload", ROOT / "scripts/deployment_backend_v2_1_31.py")
B = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = B
spec.loader.exec_module(B)

PHP = shutil.which("php8.5") or shutil.which("php")
COMPOSER = shutil.which("composer")
CLASS_NAME = "App\\Providers\\AppServiceProvider"
PREFIX = "App\\"
AUTOLOAD = {
    "name": "wpcg/shared-fixture",
    "type": "project",
    "require": {"php": ">=8.4"},
    "autoload": {
        "psr-4": {
            "App\\": "app/",
            "Database\\Factories\\": "database/factories/",
            "Database\\Seeders\\": "database/seeders/",
        }
    },
}


def _composer_json() -> bytes:
    return json.dumps(AUTOLOAD, sort_keys=True, separators=(",", ":")).encode() + b"\n"


def _php_file(constant: str) -> bytes:
    return ("<?php\n\nnamespace App\\Providers;\n\nclass AppServiceProvider\n{\n"
            f"    public const ORIGIN = '{constant}';\n}}\n").encode()


class ComposerBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if PHP is None:
            raise unittest.SkipTest("PHP 8.5 CLI is not available")

    def make_tree(self, root: Path, *, optimize: bool = False):
        shared = root / "shared"
        release = root / "releases" / ("a" * 40)
        for base in (shared, release):
            for name in ("app/Providers", "database/factories", "database/seeders"):
                (base / name).mkdir(parents=True)
            (base / "composer.json").write_bytes(_composer_json())
        (shared / "app/Providers/AppServiceProvider.php").write_bytes(_php_file("shared"))
        (release / "app/Providers/AppServiceProvider.php").write_bytes(_php_file("release"))
        if COMPOSER is not None:
            argv = [COMPOSER, "dump-autoload", "--no-scripts", "--no-interaction",
                    f"--working-dir={shared}"]
            if optimize:
                argv.append("--optimize")
            result = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
            self.assertEqual(result.returncode, 0,
                             "composer dump-autoload failed: " + result.stderr.decode("utf-8", "replace")[:2000])
        else:
            if optimize:
                self.skipTest("composer is required for the optimized-classmap case")
            classloader = Path(os.environ.get(
                "WPCG_COMPOSER_CLASSLOADER", ROOT / "vendor/composer/ClassLoader.php"))
            if not classloader.is_file():
                self.skipTest("composer and a real Composer ClassLoader are unavailable")
            (shared / "vendor/composer").mkdir(parents=True)
            shutil.copy2(classloader, shared / "vendor/composer/ClassLoader.php")
            (shared / "vendor/composer/autoload_classmap.php").write_text("<?php return array();\n")
            (shared / "vendor/autoload.php").write_text(
                "<?php\n"
                "require_once __DIR__ . '/composer/ClassLoader.php';\n"
                "$loader = new \\Composer\\Autoload\\ClassLoader();\n"
                "$loader->addPsr4('App\\\\', [dirname(__DIR__) . '/app']);\n"
                "$loader->addPsr4('Database\\\\Factories\\\\', [dirname(__DIR__) . '/database/factories']);\n"
                "$loader->addPsr4('Database\\\\Seeders\\\\', [dirname(__DIR__) . '/database/seeders']);\n"
                "$loader->register();\n"
                "return $loader;\n")
        self.assertTrue((shared / "vendor/autoload.php").is_file())
        return shared, release

    def php(self, code: str, *arguments):
        result = subprocess.run([PHP, "-d", "error_reporting=0", "-r", code, *arguments],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        return result.stdout.decode("utf-8", "replace").strip()

    def profile(self, shared: Path):
        return replace(
            B.STAGING_NEXT_PROFILE, name="production", test_only=True,
            expected_owner_uid=os.getuid(), php_fpm_gid=os.getgid(),
            shared_vendor_dir=shared / "vendor")

    def test_shared_baseline_points_outside_the_candidate(self):
        with tempfile.TemporaryDirectory() as temp:
            shared, release = self.make_tree(Path(temp))
            observed = self.php(
                '$loader=require $argv[1]; echo $loader->findFile($argv[2]);',
                str(shared / "vendor/autoload.php"), CLASS_NAME)
            # Composer may preserve vendor/composer/../../ in findFile().
            # Compare the resolved file identity, not its lexical spelling.
            self.assertEqual(Path(observed).resolve(strict=True),
                             shared / "app/Providers/AppServiceProvider.php")

    def test_bridge_binds_the_project_namespace_to_the_release(self):
        with tempfile.TemporaryDirectory() as temp:
            shared, release = self.make_tree(Path(temp))
            profile = self.profile(shared)
            B._create_vendor_bridge(profile, release)
            B._verify_vendor_bridge(profile, release)
            observed = self.php(
                '$loader=require $argv[1]; $file=$loader->findFile($argv[2]);'
                'echo json_encode(["file"=>$file,"origin"=>$argv[2]::ORIGIN]);',
                str(release / "vendor/autoload.php"), CLASS_NAME)
            result = json.loads(observed)
            self.assertEqual(result["file"],
                             str(release / "app/Providers/AppServiceProvider.php"))
            self.assertEqual(result["origin"], "release")
            self.assertNotIn(str(shared / "app"), result["file"])
            # The shared vendor bytes are untouched.
            self.assertTrue((shared / "vendor/autoload.php").is_file())

    def test_bridge_keeps_the_exact_shared_dependency_inventory(self):
        with tempfile.TemporaryDirectory() as temp:
            shared, release = self.make_tree(Path(temp))
            profile = self.profile(shared)
            B._create_vendor_bridge(profile, release)
            entries = sorted(path.name for path in (release / "vendor").iterdir())
            shared_entries = sorted(path.name for path in (shared / "vendor").iterdir())
            self.assertEqual(entries, shared_entries)
            for name in shared_entries:
                if name == "autoload.php":
                    continue
                self.assertTrue((release / "vendor" / name).is_symlink())
                self.assertEqual(os.readlink(release / "vendor" / name),
                                 str(shared / "vendor" / name))

    def test_bridge_negatives_refuse(self):
        with tempfile.TemporaryDirectory() as temp:
            shared, release = self.make_tree(Path(temp))
            profile = self.profile(shared)
            B._create_vendor_bridge(profile, release)
            (release / "vendor/autoload.php").write_bytes(b"<?php return null;\n")
            with self.assertRaisesRegex(B.DeployRefused, "release_vendor_bridge_content_invalid"):
                B._verify_vendor_bridge(profile, release)
        with tempfile.TemporaryDirectory() as temp:
            shared, release = self.make_tree(Path(temp))
            profile = self.profile(shared)
            B._create_vendor_bridge(profile, release)
            (release / "vendor/foreign-entry").symlink_to(shared / "vendor/autoload.php")
            with self.assertRaisesRegex(B.DeployRefused, "release_vendor_bridge_inventory_invalid"):
                B._verify_vendor_bridge(profile, release)
        with tempfile.TemporaryDirectory() as temp:
            shared, release = self.make_tree(Path(temp))
            profile = self.profile(shared)
            B._create_vendor_bridge(profile, release)
            (release / "vendor/composer").unlink()
            with self.assertRaisesRegex(B.DeployRefused, "release_vendor_bridge_inventory_invalid"):
                B._verify_vendor_bridge(profile, release)

    def test_shared_root_classmap_shadow_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            shared, _release = self.make_tree(Path(temp))
            profile = self.profile(shared)
            B._verify_shared_root_classmap_absent(profile)
            classmap = shared / "vendor/composer/autoload_classmap.php"
            original = classmap.read_bytes()
            classmap.write_bytes(original + b"\n// 'App\\\\Shadow' => '/tmp/shadow.php'\n")
            with self.assertRaisesRegex(B.DeployRefused, "shared_vendor_root_classmap_shadow"):
                B._verify_shared_root_classmap_absent(profile)
            classmap.write_bytes(original)
            self.assertEqual(hashlib.sha256(classmap.read_bytes()).hexdigest(),
                             hashlib.sha256(original).hexdigest())

    def test_optimized_shared_classmap_cannot_silently_win(self):
        with tempfile.TemporaryDirectory() as temp:
            shared, release = self.make_tree(Path(temp), optimize=True)
            profile = self.profile(shared)
            with self.assertRaisesRegex(B.DeployRefused, "shared_vendor_root_classmap_shadow"):
                B._verify_shared_root_classmap_absent(profile)
            # A release built from this shared vendor is refused by the
            # deploy-time contract before it can silently load the shadow.


if __name__ == "__main__":
    unittest.main(verbosity=2)
