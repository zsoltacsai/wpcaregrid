#!/usr/bin/env python3
"""Off-host B3 tests. Real historical locks, private releases, no PHP or system services."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


legacy = load("legacy_tests", Path(__file__).with_name("production-helper-2-1-42-vendor-transition-test.py"))
B = legacy.B
C = load("format_checker", ROOT / "scripts/production_vendor_refresh_check.py")
LIVE = "4f70acf9c017d75468756d5c53302a6511069a88"
NEW = "6d915e752026b3963fbc35b0e42425ea1312ebcc"
G0 = "4f8d69703946450a8165c523226fa1227b5baecc571a1cc754c0d029420b48e6"
G1 = "3be0896624a5c6c678678c1e384abbed70bb6778493ef7a77a45f7a332005c47"
LOCKS = {key: subprocess.check_output(["git", "show", commit + ":composer.lock"], cwd=ROOT)
         for key, commit in ((G0, LIVE), (G1, NEW))}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class Generations(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.fx = legacy.Fixture(root)
        self.gen = root / ".vendor-generations"
        self.p = replace(self.fx.profile, test_only=True, releases_dir=root, vendor_generations_dir=self.gen,
                         application_link=root / "current", shared_env_file=root / "env",
                         shared_storage_dir=root / "storage", php_fpm_gid=os.getgid(), php_fpm_uid=os.getuid(),
                         allowed_uid=os.getuid(), transfer_uid=os.getuid(), basic_auth_file=None,
                         state_dir=root / "state", incoming_dir=root / "incoming", inbox_dir=root / "inbox",
                         helper_artifact_sha256="b" * 64, build_application_bootstrap=False)
        self.fx.profile = self.p
        for path, mode in ((self.gen, 0o755), (self.p.state_dir, 0o700), (self.p.incoming_dir, 0o700),
                           (self.p.inbox_dir, 0o755), (self.p.shared_storage_dir, 0o2770)):
            path.mkdir()
            path.chmod(mode)
        self.fx.write(self.p.shared_env_file, b"", 0o640)
        self.fx.install(json.loads(LOCKS[G0])["packages"])
        self.live = self.release(LIVE, G0, "0" * 40, legacy_bridge=True)
        self.p.application_link.symlink_to(self.live)
        receipt = self.fx.receipt(self.live, helper_version="2.1.41", database_changed=False)
        # A synthetic tuple exists only inside this test. N0 remains a separate gate.
        self.enterContext(patch.object(B, "_PRED_2141_ARTIFACT", self.fx.artifact(self.live)))
        self.enterContext(patch.object(B, "_PRED_2141_RECEIPT", sha(receipt.read_bytes())))
        self.install(G1)
        self.vendor = self.gen / G1 / "vendor"
        self.doc = self.vendor.parent / "generation.json"
        self.new = self.release(NEW, G1, LIVE)
        self.bridge = self.new / "vendor"
        for name in ("_verify_directory_chain", "_verify_artifact_matches_primary", "_verify_frontend_build",
                     "_verify_php_fpm_confinement", "_verify_runtime", "_reload_php_fpm"):
            self.enterContext(patch.object(B, name, return_value=None))
        self.accept = self.enterContext(patch.object(B, "_bounded_acceptance", return_value=(True, (200,), ())))

    def install(self, key):
        directory = self.gen / key
        directory.mkdir()
        directory.chmod(0o755)
        fx = self.fx
        vendor = directory / "vendor"
        vendor.mkdir()
        vendor.chmod(0o755)
        packages = json.loads(LOCKS[key])["packages"]
        with patch.object(fx, "vendor", vendor):
            fx.install(packages)
        fx.write(vendor / "composer/autoload_real.php", b"<?php")
        doc = dict(schema=1, packages_sha256=key, package_count=len(packages), build_lock_sha256=sha(LOCKS[key]),
                   archive_sha256="a" * 64, tree_sha256=C.cmd_tree(vendor, False)["tree_sha256"])
        fx.write(directory / "generation.json", C.generation_json_bytes(doc))

    def release(self, name, key, base, *, legacy_bridge=False):
        path = self.fx.release(name, [])
        path = path.rename(self.fx.temp / name)
        self.fx.write(path / "composer.lock", LOCKS[key])
        for file in B.REQUIRED_RUNTIME_FILES:
            if not (path / file).exists():
                self.fx.write(path / file, b"")
        (path / ".env").symlink_to(self.p.shared_env_file)
        (path / "storage").symlink_to(self.p.shared_storage_dir)
        B._create_candidate_bridge(self.p, path, bootstrap=legacy_bridge)
        files = B._hash_release_tree(path, expected_uid=os.getuid(), shared_env_file=self.p.shared_env_file,
                                     shared_storage_dir=self.p.shared_storage_dir, shared_vendor_dir=self.fx.vendor)
        manifest = dict(schema=1, profile=self.p.name, application_sha=name, base_application_sha=base,
                        artifact_sha256=self.fx.artifact(path), helper_contract=B.HELPER_CONTRACT,
                        helper_version="2.1.41" if legacy_bridge else B.HELPER_VERSION,
                        helper_sha256=B._PRED_2141_HELPER if legacy_bridge else self.p.helper_artifact_sha256,
                        database_scope="unchanged", database_migrations=[], php_minimum="8.5",
                        files_sha256=B._canonical_files_hash(files), frontend_build={})
        self.fx.write(path / "release-manifest.json", json.dumps(manifest).encode())
        self.fx.write(self.p.inbox_dir / (name + ".tar"), name.encode(), 0o600)
        return path

    def deploy(self, path):
        return B.deploy_release(self.p, invoking_uid=os.getuid(), application_sha=path.name,
                                artifact_sha256=self.fx.artifact(path))

    def verify(self):
        return B._verify_release_vendor(self.p, self.new, released=True)

    def test_format_and_bootstrap(self):
        contract = B._ENVIRONMENT_MODULE
        root = Path(contract.PRODUCTION_VENDOR_GENERATIONS_ROOT)
        prod = replace(self.p, releases_dir=root.parent, vendor_generations_dir=root)
        for key, path in ((G0, self.live), (G1, self.new)):
            self.assertEqual(C.cmd_packages_digest(path / "composer.lock")["packages_sha256"], key)
            self.assertEqual(B._generation_for_lock(self.p, path), (key, sha(LOCKS[key])))
            self.assertEqual(B._vendor_bridge_bytes_v2(prod, key), C.bridge_v2_bytes(key))
        self.assertEqual((self.live / "vendor/autoload.php").read_bytes(), B._vendor_bridge_bytes(self.p))
        self.assertEqual((self.bridge / "autoload.php").read_bytes(), B._vendor_bridge_bytes_v2(self.p, G1))
        self.assertFalse((self.gen / G0).exists())
        self.assertEqual(B._current_release(self.p, released=True)[0], LIVE)
        self.assertFalse(B._phase_a_paths_only({"composer.lock": sha(LOCKS[G0])},
                                                {"composer.lock": sha(LOCKS[G1])}))

    def test_rehearsal_attaches_and_removes_only_release_links(self):
        stage = self.fx.release("stage", [])
        self.fx.write(stage / "composer.lock", LOCKS[G1])
        links = B._attach_candidate_shared_links(self.p, stage, bootstrap=False)
        B._verify_candidate_shared_links(self.p, stage, bootstrap=False)
        B._remove_candidate_shared_links(links)
        self.assertFalse(any(os.path.lexists(link) for link in links))
        self.verify()

    def test_two_generations_and_receipts(self):
        result = self.deploy(self.new)
        self.assertEqual(result.status, "PASS", result)
        receipt = B._successful_receipt(self.p, NEW, self.fx.artifact(self.new))[0]
        self.assertEqual(receipt["lock_sha256"], sha(LOCKS[G1]))
        self.assertEqual(receipt["vendor_generation"]["packages_sha256"], G1)
        self.assertEqual(receipt["vendor_generation"]["tree_sha256"], json.loads(self.doc.read_bytes())["tree_sha256"])
        self.install(G0)
        second = self.release("c" * 40, G0, NEW)
        self.assertEqual(self.deploy(second).status, "PASS")
        self.assertEqual(B._current_release(self.p, released=True)[0], second.name)
        self.verify()

    def test_phase_a_rollback_to_both_bridge_versions(self):
        # Published synthetic Phase A manifests isolate pointer recovery. A fresh
        # lock change goes through the independent Phase B no-DDL journal.
        self.accept.return_value = (False, (500,), ())
        result = self.deploy(self.new)
        self.assertEqual((result.status, result.previous_sha), ("FAIL", LIVE), result)
        self.assertEqual(self.p.application_link.readlink(), self.live)
        self.accept.return_value = (True, (200,), ())
        self.assertEqual(self.deploy(self.new).status, "PASS")
        second = self.release("d" * 40, G1, NEW)
        self.accept.return_value = (False, (500,), ())
        result = self.deploy(second)
        self.assertEqual((result.status, result.previous_sha), ("FAIL", NEW), result)
        self.assertEqual(self.p.application_link.readlink(), self.new)
        self.verify()

    def test_preflight_validates_v1_reopens_recovered_pass_and_rechecks_v2_tree(self):
        self.assertEqual(B.preflight(self.p, invoking_uid=os.getuid())["application_sha"], LIVE)
        B._atomic_symlink(self.new, self.p.application_link, expected_owner_uid=os.getuid())
        result = B.preflight(self.p, invoking_uid=os.getuid())
        self.assertEqual((result["result"], result["application_sha"]), ("PASS", NEW))
        self.assertEqual(B._successful_receipt(self.p, NEW, self.fx.artifact(self.new))[0]["lock_sha256"],
                         sha(LOCKS[G1]))
        (self.vendor / "autoload.php").write_bytes(b"changed")
        with self.assertRaisesRegex(B.DeployRefused, "vendor_generation_tree_mismatch"):
            B.preflight(self.p, invoking_uid=os.getuid())

    def test_recovery_requires_durable_receipt_readback(self):
        B._atomic_symlink(self.new, self.p.application_link, expected_owner_uid=os.getuid())
        with (patch.object(B, "_write_receipt", return_value=("missing", "a" * 64)),
              self.assertRaisesRegex(B.DeployRefused, "interrupted_release_receipt_mismatch")):
            B.preflight(self.p, invoking_uid=os.getuid())

    def test_interrupted_activation_rollback_then_reconciliation(self):
        B._atomic_symlink(self.new, self.p.application_link, expected_owner_uid=os.getuid())
        self.accept.side_effect = [(False, (500,), ()), (True, (200,), ()), (True, (200,), ())]
        result = self.deploy(self.new)
        self.assertEqual(result.reason, "interrupted_activation_acceptance_failed_rolled_back", result)
        self.assertEqual(self.p.application_link.readlink(), self.live)
        B._atomic_symlink(self.new, self.p.application_link, expected_owner_uid=os.getuid())
        result = self.deploy(self.new)
        self.assertEqual(result.reason, "interrupted_activation_reconciled", result)
        self.assertEqual(json.loads(Path(result.receipt_path).read_bytes())["vendor_generation"]["packages_sha256"], G1)

    def test_missing_and_incoming_are_never_candidates(self):
        incoming = self.gen / (".incoming-" + G1)
        self.vendor.parent.rename(incoming)
        with self.assertRaises(B.DeployRefused):
            B._verify_vendor_generation(self.p, incoming.name, full_tree=True)
        with patch.object(B, "_prepare_application_bootstrap") as build:
            result = self.deploy(self.new)
            self.assertEqual((result.status, result.reason), ("HOLD", "vendor_generation_missing"), result)
            build.assert_not_called()
        self.assertEqual(self.p.application_link.readlink(), self.live)

    def test_tamper_after_build_blocks_activation(self):
        def change(*args):
            (self.vendor / "autoload.php").write_bytes(b"changed")
        with patch.object(B, "_prepare_application_bootstrap", side_effect=change):
            result = self.deploy(self.new)
        self.assertEqual((result.status, result.reason), ("HOLD", "vendor_generation_tree_mismatch"), result)
        self.assertEqual(self.p.application_link.readlink(), self.live)

    def test_equal_package_maps_keep_both_lock_hashes(self):
        path = self.new / "composer.lock"
        path.write_bytes(LOCKS[G1] + b"\n")
        evidence = self.verify()
        self.assertEqual(evidence["lock_sha256"], sha(path.read_bytes()))
        self.assertEqual(evidence["build_lock_sha256"], sha(LOCKS[G1]))
        self.assertNotEqual(evidence["lock_sha256"], evidence["build_lock_sha256"])

    def test_fresh_lock_change_verifies_generation_before_rehearsal(self):
        # Exercise the actual path classifier, staging, attach and cleanup. Stop at the DB boundary without running any PHP.
        self.p = replace(self.p, phase_b_policy_sha256="e" * 64)
        source = self.new.rename(self.fx.temp / "archive")
        def extract(_archive, stage, **kwargs):
            for name in B.REQUIRED_RUNTIME_FILES:
                self.fx.write(stage / name, (source / name).read_bytes())
            for _, rel in B._ROOT_AUTOLOAD_PREFIXES:
                (stage / rel).mkdir(parents=True, exist_ok=True)
            return ({name: sha((stage / name).read_bytes()) for name in B.REQUIRED_RUNTIME_FILES},
                    json.loads((source / "release-manifest.json").read_bytes()))
        def check(profile, stage):
            self.assertEqual(B._verify_generation_for_lock(profile, stage, full_tree=True)["lock_sha256"],
                             sha(LOCKS[G1]))
        with (patch.object(B, "_extract_archive", side_effect=extract),
              patch.object(B, "_prepare_package_discovery_cache", side_effect=check) as discover,
              patch.object(B, "_prepare_phase_b_database", side_effect=B.DeployRefused("rehearsal_stop"))):
            result = self.deploy(self.new)
            self.assertEqual(result.reason, "rehearsal_stop", result)
            discover.assert_called_once()
            self.vendor.parent.rename(self.gen / ".incoming-only")
            result = self.deploy(self.new)
            self.assertEqual(result.reason, "vendor_generation_missing", result)
            discover.assert_called_once()
        self.assertEqual(self.p.application_link.readlink(), self.live)
        self.assertFalse(self.new.exists())

    def test_no_v1_fallback_even_if_shared_packages_match(self):
        self.fx.install(json.loads(LOCKS[G1])["packages"])
        B._remove_vendor_bridge(self.new)
        B._create_vendor_bridge(self.p, self.new, generation=None)
        with self.assertRaises(B.DeployRefused):
            B._verify_candidate_shared_links(self.p, self.new, bootstrap=False)

    def test_installed_extra_is_never_an_optional_package(self):
        self.fx.receipt(self.new)
        installed = self.vendor / "composer/installed.json"
        data = json.loads(installed.read_bytes())
        data["packages"].append(legacy.package("extra/new", "1.0"))
        installed.write_text(json.dumps(data))
        self.rehash(dict(json.loads(self.doc.read_bytes()), package_count=len(data["packages"])))
        with self.assertRaises(B.DeployRefused):
            self.verify()

    def test_generation_inventory(self):
        extra = self.vendor.parent / "other"
        extra.touch()
        with self.assertRaises(B.DeployRefused):
            self.verify()
        extra.unlink()
        for name in ("bin", "composer", "autoload.php"):
            item = self.vendor / name
            moved = item.rename(self.fx.temp / name)
            with self.assertRaises(B.DeployRefused):
                B._verify_vendor_generation(self.p, G1, full_tree=False)
            moved.rename(item)

    def test_manifest(self):
        raw = self.doc.read_bytes()
        doc = json.loads(raw)
        for bad in (b" " + raw, raw[:-1], b'{"schema":1,' + raw[1:], b"x" * 4097,
                    *(json.dumps(dict(doc, **change), sort_keys=True, separators=(",", ":")).encode() + b"\n"
                      for change in (dict(extra=1), dict(schema=True), dict(package_count=True),
                                     dict(package_count=98), dict(packages_sha256=G0),
                                     dict(archive_sha256="A" * 64), dict(build_lock_sha256="x")))):
            self.doc.write_bytes(bad)
            with self.subTest(bad=bad[:80]), self.assertRaises(B.DeployRefused):
                self.verify()
        self.doc.unlink()
        with self.assertRaises(B.DeployRefused):
            self.verify()
        self.doc.symlink_to(self.live / "composer.lock")
        with self.assertRaises(B.DeployRefused):
            self.verify()

    def test_vendor_metadata_and_limits(self):
        for path in (self.gen, self.vendor.parent, self.vendor, self.doc, self.vendor / "autoload.php"):
            mode = path.stat().st_mode
            path.chmod(0o777)
            with self.subTest(path=path), self.assertRaises(B.DeployRefused):
                self.verify()
            path.chmod(mode)
        for bound in ("MAX_ARCHIVE_FILES", "MAX_UNPACKED_BYTES"):
            with patch.object(B, bound, 1), self.assertRaises(B.DeployRefused):
                self.verify()
        extra = self.vendor / "extra"
        for make in (lambda: extra.touch(), lambda: extra.symlink_to(self.live),
                     lambda: extra.hardlink_to(self.vendor / "autoload.php"), lambda: os.mkfifo(extra)):
            make()
            with self.assertRaises(B.DeployRefused):
                self.verify()
            extra.unlink()
        moved = self.gen.rename(self.fx.temp / "moved")
        self.gen.symlink_to(moved)
        with self.assertRaises(B.DeployRefused):
            self.verify()

    def test_foreign_owner(self):
        for path in (self.gen, self.doc, self.vendor / "autoload.php"):
            def foreign(item, reason, original=B._lstat):
                info = original(item, reason)
                if item == path:
                    fields = list(info)
                    fields[4] += 1
                    return os.stat_result(fields)
                return info
            with patch.object(B, "_lstat", foreign), self.assertRaises(B.DeployRefused):
                self.verify()

    def test_installed_and_loader_checks_even_with_updated_tree(self):
        installed = self.vendor / "composer/installed.json"
        doc = json.loads(self.doc.read_bytes())
        packages = json.loads(installed.read_bytes())
        self.fx.receipt(self.new)
        for change in (dict(dev=True), {"dev-package-names": ["a/b"]},
                       dict(packages=json.loads(LOCKS[G0])["packages"]),
                       dict(packages=packages["packages"] + [legacy.package("other/new", "1.0")])):
            installed.write_text(json.dumps(dict(packages, **change)))
            self.rehash(doc)
            with self.assertRaises(B.DeployRefused):
                self.verify()
        installed.write_text(json.dumps(packages))
        for name, raw in (("autoload_classmap.php", rb"'App\\Shadow'"),
                          ("autoload_real.php", b"setClassMapAuthoritative(true)"),
                          ("autoload_real.php", b"setApcuPrefix(")):
            path = self.vendor / "composer" / name
            before = path.read_bytes()
            path.write_bytes(raw)
            self.rehash(doc)
            with self.assertRaises(B.DeployRefused):
                self.verify()
            path.write_bytes(before)

    def rehash(self, doc):
        doc["tree_sha256"] = C.cmd_tree(self.vendor, False)["tree_sha256"]
        self.doc.write_bytes(C.generation_json_bytes(doc))

    def test_bridge_and_lock_must_agree(self):
        path = self.bridge / "autoload.php"
        raw = path.read_bytes()
        for bad in (B._vendor_bridge_bytes(self.p), B._vendor_bridge_bytes_v2(self.p, G0),
                    raw.replace(G1.encode(), G0.encode(), 1), raw + b" "):
            path.write_bytes(bad)
            with self.assertRaises(B.DeployRefused):
                self.verify()
        path.write_bytes(raw)
        self.install(G0)
        (self.new / "composer.lock").write_bytes(LOCKS[G0])
        with self.assertRaises(B.DeployRefused):
            self.verify()

    def test_bridge_inventory(self):
        self.install(G0)
        for name in ("composer", "bin", "laravel"):
            link = self.bridge / name
            target = link.readlink()
            link.unlink()
            with self.assertRaises(B.DeployRefused):
                self.verify()
            for foreign in (self.gen / G0 / "vendor" / name, self.fx.vendor / name,
                            os.path.relpath(target, self.bridge)):
                link.symlink_to(foreign)
                with self.assertRaises(B.DeployRefused):
                    self.verify()
                link.unlink()
            link.symlink_to(target)
        (self.bridge / "extra").symlink_to(self.vendor)
        with self.assertRaises(B.DeployRefused):
            self.verify()

    @unittest.skipUnless(os.environ.get("WPCG_B3_BUILDS"), "optional local G0/G1 no-dev builds")
    def test_real_trees(self):
        from time import monotonic
        builds = Path(os.environ["WPCG_B3_BUILDS"])
        shutil.rmtree(self.fx.vendor)
        shutil.copytree(builds / "out-old/extracted/vendor", self.fx.vendor, symlinks=True)
        for key, name in ((G0, "old"), (G1, "new")):
            directory = self.gen / key
            if directory.exists():
                shutil.rmtree(directory)
            directory.mkdir(mode=0o755)
            source = builds / ("out-" + name)
            shutil.copytree(source / "extracted/vendor", directory / "vendor", symlinks=True)
            shutil.copy2(source / "generation.json", directory / "generation.json")
            start = monotonic()
            doc = B._verify_vendor_generation(self.p, key, full_tree=True)
            print(name, doc["tree_sha256"], f"{monotonic() - start:.3f}s")
            self.assertEqual(doc["build_lock_sha256"], sha(LOCKS[key]))
            self.assertEqual(doc["tree_sha256"], C.cmd_tree(directory / "vendor", False)["tree_sha256"])
        self.assertEqual(B._generation_tree_hash(self.p, self.fx.vendor),
                         json.loads((self.gen / G0 / "generation.json").read_bytes())["tree_sha256"])
        # Recreate bridges against the actual top-level listings.
        for path, bootstrap in ((self.live, True), (self.new, False)):
            B._remove_vendor_bridge(path)
            B._create_candidate_bridge(self.p, path, bootstrap=bootstrap)
        self.test_phase_a_rollback_to_both_bridge_versions()
        for index, key in enumerate((G0, G1)):
            base = self.p.application_link.readlink()
            release = self.release(str(index + 1) * 40, key, base.name)
            self.accept.return_value = (False, (500,), ())
            self.assertEqual(self.deploy(release).status, "FAIL")
            self.assertEqual(self.p.application_link.readlink(), base)
            self.accept.return_value = (True, (200,), ())
            self.assertEqual(self.deploy(release).status, "PASS")
            self.assertEqual(self.p.application_link.readlink(), release)


if __name__ == "__main__":
    unittest.main()
