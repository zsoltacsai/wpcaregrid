#!/usr/bin/env python3
"""Helper 2.1.42 shared-vendor transition rule; synthetic, no host access.

The legacy v1 path retains the 2.1.41 exact and released rules. Ordinary candidates use v2.
Only an already released (live/previous/rollback-target) release may sit on a superset shared
vendor: every locked package present with the same name, version and reference, extras only
non-dev, and its older bridge needs links only for the locked top-level names.
"""
from __future__ import annotations

import ast
import collections
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import typing
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "scripts/deployment_backend_v2_1_42.py"
spec = importlib.util.spec_from_file_location("vendor_transition_2142", BACKEND)
B = importlib.util.module_from_spec(spec); sys.modules[spec.name] = B; spec.loader.exec_module(B)

# The ten packages #581 added, with their four new top-level vendor names (docs/PRODUCTION_VENDOR_REFRESH.md).
NEW_PACKAGES = (
    ("minishlink/web-push", "v11.0.1"), ("php-http/discovery", "1.21.0"), ("php-http/httplug", "2.4.1"),
    ("php-http/promise", "1.3.1"), ("spomky-labs/base64url", "v2.0.4"), ("spomky-labs/pki-framework", "1.4.0"),
    ("symfony/polyfill-php83", "v1.33.0"), ("web-token/jwt-library", "4.1.3"), ("web-token/jwt-rsa15", "4.1.3"),
    ("web-token/jwt-unsecured", "4.1.3"),
)
NEW_TOP = {"minishlink", "php-http", "spomky-labs", "web-token"}


def package(name: str, version: str, reference: str | None = None) -> dict:
    ref = reference or (name.replace("/", "-") + "-" + version)[:40]
    return {"name": name, "version": version, "dist": {"type": "zip", "url": "https://example.invalid/x",
                                                       "reference": ref}}


def old_packages() -> list[dict]:
    # 87 synthetic packages spread over the 29 old top-level names (+ composer/, bin/ and autoload.php = 32).
    prefixes = [f"vendor{n:02d}" for n in range(28)] + ["symfony"]
    result = []
    for index in range(87):
        result.append(package(f"{prefixes[index % len(prefixes)]}/pkg{index:02d}", f"1.{index}.0"))
    return result


def new_packages() -> list[dict]:
    return old_packages() + [package(name, version) for name, version in NEW_PACKAGES]


class Fixture:
    def __init__(self, temp: Path):
        self.temp = temp
        self.vendor = temp / "shared-vendor"
        self.vendor.mkdir(mode=0o755)
        self.vendor.chmod(0o755)
        self.receipts = temp / "receipts"
        self.receipts.mkdir(mode=0o700)
        self.profile = replace(B.STAGING_NEXT_PROFILE, expected_owner_uid=os.getuid(),
                               shared_vendor_dir=self.vendor, receipts_dir=self.receipts)

    @staticmethod
    def artifact(release: Path) -> str:
        return hashlib.sha256(release.name.encode()).hexdigest()

    def receipt(self, release: Path, **over) -> Path:
        """A real, identity-checked PASS receipt for this exact release (what _successful_receipt reads)."""
        sha, artifact = release.name, self.artifact(release)
        body = {"schema": 1, "profile": self.profile.name, "result": "PASS", "application_sha": sha,
                "artifact_sha256": artifact, "helper_version": B.HELPER_VERSION,
                "helper_contract": B.HELPER_CONTRACT, **over}
        identity = hashlib.sha256(f"{sha}:{artifact}:PASS".encode()).hexdigest()[:20]
        path = self.receipts / f"deploy-{identity}-1.json"
        self.write(path, json.dumps(body).encode(), mode=0o600)
        return path

    @staticmethod
    def write(path: Path, raw: bytes, mode: int = 0o644) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        path.chmod(mode)

    def release(self, name: str, packages: list[dict], dev_packages: list[dict] | None = None) -> Path:
        release = self.temp / hashlib.sha1(name.encode()).hexdigest()  # a release directory is its SHA
        release.mkdir(mode=0o755)
        release.chmod(0o755)
        composer = {"autoload": {"psr-4": {prefix: rel + "/" for prefix, rel in B._ROOT_AUTOLOAD_PREFIXES}}}
        self.write(release / "composer.json", json.dumps(composer).encode())
        for _prefix, rel in B._ROOT_AUTOLOAD_PREFIXES:
            (release / rel).mkdir(parents=True, exist_ok=True)
            (release / rel).chmod(0o755)
        lock = {"packages": packages, "packages-dev": dev_packages or []}
        self.write(release / "composer.lock", json.dumps(lock).encode())
        return release

    def install(self, packages: list[dict], *, dev: bool = False, dev_names: list[str] | None = None,
                classmap: bytes = b"<?php return array('Psr\\\\Log\\\\LoggerInterface' => 'x');\n") -> None:
        tops = {item["name"].split("/", 1)[0] for item in packages}
        for top in tops:
            (self.vendor / top).mkdir(exist_ok=True)
            (self.vendor / top).chmod(0o755)
        for extra in ("bin",):
            (self.vendor / extra).mkdir(exist_ok=True)
        self.write(self.vendor / "autoload.php", b"<?php // synthetic shared autoload\n")
        installed = {"packages": packages, "dev": dev,
                     "dev-package-names": [] if dev_names is None else dev_names}
        self.write(self.vendor / "composer/installed.json", json.dumps(installed).encode())
        self.write(self.vendor / "composer/autoload_classmap.php", classmap)
        (self.vendor / "composer").chmod(0o755)


def _manifest(_profile, release_dir, **_kwargs):
    return {"application_sha": release_dir.name, "artifact_sha256": Fixture.artifact(release_dir)}


class VendorTransition(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        patcher = mock.patch.object(B, "_release_manifest", _manifest)
        patcher.start(); self.addCleanup(patcher.stop)
        self.fx = Fixture(Path(self._temp.name))
        # The live 87-package release, published (bridge created) while the shared vendor had 87 packages.
        self.fx.install(old_packages())
        self.old = self.fx.release("old", old_packages())
        B._create_vendor_bridge(self.fx.profile, self.old, generation=None)
        B._verify_shared_vendor_for_lock(self.fx.profile, self.old)
        self.fx.receipt(self.old)  # accepted: a durable PASS receipt exists

    def tearDown(self):
        self._temp.cleanup()

    def check(self, release: Path, *, released: bool) -> None:
        B._verify_shared_vendor_for_lock(self.fx.profile, release, released=released)

    def refused(self, reason: str, release: Path, *, released: bool) -> None:
        with self.assertRaises(B.DeployRefused) as caught:
            self.check(release, released=released)
        self.assertEqual(str(caught.exception), reason)

    def widen(self, packages=None, **kwargs) -> None:
        self.fx.install(new_packages() if packages is None else packages, **kwargs)

    # --- Released (live/previous/rollback-target) release on the 97-package vendor ---

    def test_released_87_lock_on_97_vendor_passes(self):
        self.widen()
        self.assertEqual(len(json.loads((self.fx.vendor / "composer/installed.json").read_text())["packages"]), 97)
        self.check(self.old, released=True)
        # The old bridge really lacks exactly the four new top-level names.
        bridged = {entry.name for entry in (self.old / "vendor").iterdir()}
        shared = {entry.name for entry in self.fx.vendor.iterdir()}
        self.assertEqual(shared - bridged, NEW_TOP)

    def test_released_rule_is_never_the_default(self):
        self.widen()
        self.refused("composer_vendor_lock_mismatch", self.old, released=False)
        with self.assertRaises(B.DeployRefused) as caught:
            B._verify_shared_vendor_for_lock(self.fx.profile, self.old)
        self.assertEqual(str(caught.exception), "composer_vendor_lock_mismatch")

    def test_released_extra_with_changed_version_or_reference_fails(self):
        for field in ("version", "reference"):
            packages = new_packages()
            target = packages[5]
            if field == "version":
                target["version"] = "9.9.9"
            else:
                target["dist"]["reference"] = "f" * 40
            self.widen(packages)
            self.refused("composer_vendor_lock_mismatch", self.old, released=True)

    def test_released_source_reference_fallback_must_match(self):
        packages = new_packages()
        del packages[3]["dist"]
        packages[3]["source"] = {"type": "git", "url": "https://example.invalid/x", "reference": "e" * 40}
        self.widen(packages)
        self.refused("composer_vendor_lock_mismatch", self.old, released=True)

    def test_released_missing_locked_package_fails(self):
        packages = new_packages()
        del packages[10]
        self.widen(packages)
        self.refused("composer_vendor_lock_mismatch", self.old, released=True)

    def test_released_extra_dev_package_fails(self):
        self.widen(dev_names=["minishlink/web-push"])
        self.refused("composer_vendor_dev_package_present", self.old, released=True)
        # An extra that the release lock lists as a dev package is a dev install, too.
        old_with_dev = self.fx.release("old-dev", old_packages(), dev_packages=[package("phpunit/phpunit", "11.0.0")])
        self.fx.install(old_packages())
        B._create_vendor_bridge(self.fx.profile, old_with_dev, generation=None)
        self.fx.receipt(old_with_dev)
        self.widen(new_packages() + [package("phpunit/phpunit", "11.0.0")])
        self.refused("composer_vendor_dev_package_present", old_with_dev, released=True)

    def test_released_dev_install_and_missing_dev_names_fail(self):
        self.widen(dev=True)
        self.refused("composer_provenance_invalid", self.old, released=True)
        self.widen()
        installed = json.loads((self.fx.vendor / "composer/installed.json").read_text())
        del installed["dev-package-names"]
        self.fx.write(self.fx.vendor / "composer/installed.json", json.dumps(installed).encode())
        self.refused("composer_provenance_invalid", self.old, released=True)

    def test_released_classmap_shadow_and_metadata_unchanged(self):
        self.widen(classmap=b"<?php return array('App\\\\Models\\\\User' => 'x');\n")
        self.refused("shared_vendor_root_classmap_shadow", self.old, released=True)
        self.widen()
        (self.fx.vendor / "composer/installed.json").chmod(0o664)
        self.refused("file_mode_invalid", self.old, released=True)
        (self.fx.vendor / "composer/installed.json").chmod(0o644)
        (self.old / "composer.lock").chmod(0o664)
        self.refused("file_mode_invalid", self.old, released=True)

    def test_released_bridge_must_still_link_every_locked_name(self):
        self.widen()
        for name in ("vendor03", "symfony", "composer", "bin"):
            link = self.old / "vendor" / name
            target = os.readlink(link)
            link.unlink()
            self.refused("release_vendor_bridge_inventory_invalid", self.old, released=True)
            os.symlink(target, link)
        self.check(self.old, released=True)

    def test_released_bridge_content_and_targets_unchanged(self):
        self.widen()
        link = self.old / "vendor" / "vendor03"
        link.unlink()
        os.symlink(str(self.fx.temp / "elsewhere"), link)
        self.refused("release_vendor_bridge_inventory_invalid", self.old, released=True)
        link.unlink(); os.symlink(str(self.fx.vendor / "vendor03"), link)
        os.symlink(str(self.fx.vendor / "minishlink"), self.old / "vendor" / "foreign")
        self.refused("release_vendor_bridge_inventory_invalid", self.old, released=True)
        (self.old / "vendor" / "foreign").unlink()
        bridge = self.old / "vendor" / "autoload.php"
        bridge.chmod(0o644)
        raw = bridge.read_bytes()
        bridge.write_bytes(raw + b"// drift\n")
        self.refused("release_vendor_bridge_content_invalid", self.old, released=True)
        bridge.write_bytes(raw)
        self.check(self.old, released=True)

    def test_new_names_under_a_locked_top_level_are_not_optional(self):
        # symfony/polyfill-php83 is an extra under the locked "symfony" name: its link stays required.
        self.widen()
        (self.old / "vendor" / "symfony").unlink()
        self.refused("release_vendor_bridge_inventory_invalid", self.old, released=True)

    def test_reserved_names_are_never_optional(self):
        with self.assertRaises(B.DeployRefused):
            B._verify_vendor_bridge(self.fx.profile, self.old, optional_names=frozenset({"composer"}))
        with self.assertRaises(B.DeployRefused):
            B._verify_vendor_bridge(self.fx.profile, self.old, optional_names=frozenset({"autoload.php"}))

    def test_released_without_a_durable_pass_receipt_is_exact(self):
        # An interrupted, never-accepted activation is not a released release (2.1.42 review P2-1).
        self.widen()
        for receipt in self.fx.receipts.iterdir():
            receipt.unlink()
        self.refused("composer_vendor_lock_mismatch", self.old, released=True)
        self.fx.receipt(self.old, helper_version="2.1.40")  # a 2.1.40 receipt of an unpinned release: refused
        self.refused("release_receipt_identity_invalid", self.old, released=True)
        for receipt in self.fx.receipts.iterdir():
            receipt.unlink()
        self.fx.receipt(self.old)
        self.check(self.old, released=True)

    def test_released_receipt_must_belong_to_this_release(self):
        self.widen()
        other = self.fx.release("other", old_packages())
        (other / "vendor").mkdir()
        for receipt in self.fx.receipts.iterdir():
            receipt.unlink()
        self.fx.receipt(other)
        self.refused("composer_vendor_lock_mismatch", self.old, released=True)

    def test_extra_packages_under_reserved_names_keep_those_links_required(self):
        # composer/ca-bundle or a bin entry as extras never make composer/ or bin/ optional.
        packages = new_packages() + [package("composer/ca-bundle", "1.5.0"), package("bin/tool", "1.0.0")]
        self.widen(packages)
        self.check(self.old, released=True)
        for name in ("composer", "bin"):
            link = self.old / "vendor" / name
            target = os.readlink(link)
            link.unlink()
            self.refused("release_vendor_bridge_inventory_invalid", self.old, released=True)
            os.symlink(target, link)

    # --- The release being installed: exact 2.1.40 equality, full bridge ---

    def test_new_release_97_lock_on_97_vendor_passes_strictly(self):
        self.widen()
        new = self.fx.release("new", new_packages())
        B._create_vendor_bridge(self.fx.profile, new, generation=None)
        self.check(new, released=False)
        self.assertEqual({e.name for e in (new / "vendor").iterdir()}, {e.name for e in self.fx.vendor.iterdir()})

    def test_new_release_on_different_vendor_still_mismatches(self):
        # Regression of the exact rule: the 97-package release on the 87-package vendor.
        new = self.fx.release("new", new_packages())
        B._create_vendor_bridge(self.fx.profile, new, generation=None)
        self.refused("composer_vendor_lock_mismatch", new, released=False)
        # And an 87-package new release on a 97-package vendor.
        self.widen()
        candidate = self.fx.release("candidate", old_packages())
        B._create_vendor_bridge(self.fx.profile, candidate, generation=None)
        self.refused("composer_vendor_lock_mismatch", candidate, released=False)

    def test_new_release_bridge_still_needs_every_shared_name(self):
        self.widen()
        new = self.fx.release("new", new_packages())
        B._create_vendor_bridge(self.fx.profile, new, generation=None)
        (new / "vendor" / "minishlink").unlink()
        self.refused("release_vendor_bridge_inventory_invalid", new, released=False)

    def test_real_repository_lock_transition(self):
        lock_path = ROOT / "composer.lock"
        if not lock_path.is_file():
            self.skipTest("no repository composer.lock")
        lock = json.loads(lock_path.read_text())
        names = {item["name"] for item in lock["packages"]}
        if not {name for name, _ in NEW_PACKAGES} <= names:
            self.skipTest("repository lock does not carry the #581 packages")
        new_lock = lock["packages"]
        old_lock = [item for item in new_lock if item["name"] not in {name for name, _ in NEW_PACKAGES}]
        real = Path(self._temp.name) / "real"
        real.mkdir()
        fx = Fixture(real)
        fx.install(old_lock)
        live = fx.release("live", old_lock)
        B._create_vendor_bridge(fx.profile, live, generation=None)
        fx.receipt(live)
        B._verify_shared_vendor_for_lock(fx.profile, live)
        fx.install(new_lock)
        B._verify_shared_vendor_for_lock(fx.profile, live, released=True)
        with self.assertRaises(B.DeployRefused):
            B._verify_shared_vendor_for_lock(fx.profile, live)
        candidate = fx.release("candidate", new_lock)
        B._create_vendor_bridge(fx.profile, candidate, generation=None)
        B._verify_shared_vendor_for_lock(fx.profile, candidate)


def _released_call_sites() -> collections.Counter:
    """(enclosing function, callee, released) for every vendor-rule call in the backend source."""
    tree = ast.parse(BACKEND.read_text())
    sites: collections.Counter = collections.Counter()
    callees = {"_current_release", "_verify_release_vendor", "_verify_generation_for_lock", "_create_vendor_bridge", "_verify_shared_vendor_for_lock", "_verify_vendor_bridge"}

    def visit(node, function):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                visit(child, child.name)
                continue
            if (isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
                    and child.func.id in callees):
                flag = None
                for keyword in child.keywords:
                    if keyword.arg in {"released", "optional_names", "full_tree", "generation"}:
                        flag = ast.unparse(keyword.value)
                sites[(function, child.func.id, flag)] += 1
            visit(child, function)

    visit(tree, "<module>")
    return sites


class CallSites(unittest.TestCase):
    """Every caller is classified; widening the rule to an install path fails here (mutation guard)."""

    EXPECTED: typing.ClassVar[collections.Counter] = collections.Counter({
        # Released releases only.
        ("_current_release", "_verify_release_vendor", "released"): 1,
        ("_reconcile_database_success_receipt", "_current_release", "True"): 1,
        ("_verify_release_directory", "_verify_release_vendor", "True"): 1,
        ("_reconcile_unreceipted_active_release", "_current_release", "True"): 1,
        ("preflight", "_current_release", "True"): 1,
        ("deploy_release", "_current_release", "True"): 3,          # previous release + two rollbacks
        ("_verify_shared_vendor_for_lock", "_verify_vendor_bridge", "optional_names"): 1,
        # Exact rule: the release being installed, and the receipt-less / same-SHA re-checks.
        ("preflight", "_verify_release_vendor", None): 1,
        ("deploy_release", "_verify_release_vendor", None): 1,
        ("deploy_release", "_verify_shared_vendor_for_lock", None): 1,
        ("deploy_release", "_verify_generation_for_lock", "True"): 1,
        ("_verify_release_vendor", "_verify_generation_for_lock", "True"): 1,
        ("_verify_release_vendor", "_verify_shared_vendor_for_lock", "released"): 1,
        ("_verify_generation_for_lock", "_verify_vendor_bridge", "digest"): 1,
        ("_verify_candidate_shared_links", "_verify_generation_for_lock", "True"): 1,
        ("_create_candidate_bridge", "_create_vendor_bridge", "None"): 1,
        ("_create_candidate_bridge", "_create_vendor_bridge", "digest"): 1,
        ("deploy_release", "_current_release", None): 1,            # bootstrap COMPLETE: the installed SHA
        ("_create_candidate_bridge", "_verify_shared_vendor_for_lock", None): 1,
        ("_verify_candidate_shared_links", "_verify_shared_vendor_for_lock", None): 1,
        ("_bootstrap_verify_inventory", "_verify_shared_vendor_for_lock", None): 1,
        ("_create_vendor_bridge", "_verify_vendor_bridge", "generation"): 1,
    })

    def test_every_call_site_is_classified_exactly(self):
        self.assertEqual(_released_call_sites(), self.EXPECTED)

    def test_only_bootstrap_selects_v1_and_all_other_candidates_use_the_lock(self):
        tree = ast.parse(BACKEND.read_text())
        functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
        create = functions["_create_candidate_bridge"]
        guard = next(node for node in create.body if isinstance(node, ast.If))
        self.assertEqual(ast.unparse(guard.test), "bootstrap")
        self.assertEqual([ast.unparse(item) for item in guard.body], [
            "_create_vendor_bridge(profile, release_dir, generation=None)",
            "_verify_shared_vendor_for_lock(profile, release_dir)",
        ])
        self.assertEqual([ast.unparse(item) for item in guard.orelse], [
            "digest, _ = _generation_for_lock(profile, release_dir)",
            "_verify_vendor_generation(profile, digest, full_tree=True)",
            "_create_vendor_bridge(profile, release_dir, generation=digest)",
        ])
        callers = collections.Counter()
        for name, function in functions.items():
            for node in ast.walk(function):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id in {"_create_candidate_bridge", "_attach_candidate_shared_links",
                                             "_verify_candidate_shared_links"}):
                    self.assertEqual([ast.unparse(k) for k in node.keywords], ["bootstrap=bootstrap"])
                    callers[name, node.func.id] += 1
        self.assertEqual(callers, collections.Counter({
            ("deploy_release", "_create_candidate_bridge"): 1,
            ("deploy_release", "_attach_candidate_shared_links"): 1,
            ("deploy_release", "_verify_candidate_shared_links"): 1,
            ("_attach_candidate_shared_links", "_create_candidate_bridge"): 1,
        }))

    def test_defaults_are_exact(self):
        import inspect
        for function in (B._current_release, B._verify_release_vendor, B._verify_shared_vendor_for_lock):
            self.assertIs(inspect.signature(function).parameters["released"].default, False)
        self.assertEqual(inspect.signature(B._verify_vendor_bridge).parameters["optional_names"].default,
                         frozenset())

    def test_the_candidate_is_checked_exactly_right_before_activation(self):
        """The pointer switch to the candidate must be immediately preceded by the exact vendor rule
        (2.1.42 review P1: a Phase A candidate otherwise only rode on the previous release's check)."""
        tree = ast.parse(BACKEND.read_text())
        deploy = next(node for node in tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == "deploy_release")

        def calls(name, first_arg):
            return sorted(node.lineno for node in ast.walk(deploy)
                          if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                          and node.func.id == name and len(node.args) >= 2
                          and isinstance(node.args[1], ast.Name) and node.args[1].id == first_arg
                          and (not node.keywords or ast.unparse(node.keywords[0]) == "full_tree=True"))

        switches = sorted(
            node.lineno for node in ast.walk(deploy)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "_atomic_symlink" and isinstance(node.args[0], ast.Name)
            and node.args[0].id == "final")
        exact = calls("_verify_generation_for_lock", "final")
        caches = calls("_verify_generated_bootstrap_caches", "final")
        self.assertEqual(len(switches), 1)
        self.assertEqual(len(exact), 1, "exactly one exact candidate check in deploy_release")
        self.assertTrue(max(caches) < exact[0] < switches[0],
                        "exact check after the cache re-verification and before the switch")
        # Nothing between the check and the switch may run the candidate or swap the vendor.
        between = [node for node in ast.walk(deploy)
                   if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                   and exact[0] < node.lineno < switches[0]]
        self.assertEqual(between, [])

    def test_released_rule_requires_a_durable_pass_receipt_in_source(self):
        source = BACKEND.read_text()
        body = source[source.index("def _verify_shared_vendor_for_lock("):]
        self.assertLess(body.index("if released and not _release_has_durable_pass(profile, release_dir):"),
                        body.index("lock_raw = "))

    def test_strict_rechecks_precede_reconciliation(self):
        source = BACKEND.read_text()
        preflight = source[source.index("def preflight("):]
        self.assertLess(preflight.index("_verify_release_vendor(profile, active_path)"),
                        preflight.index("_reconcile_unreceipted_active_release("))
        deploy = source[source.index("def deploy_release("):]
        recheck = deploy.index("if previous_sha == application_sha:\n                # The release being")
        self.assertLess(recheck, deploy.index("_reconcile_unreceipted_active_release("))


if __name__ == "__main__":
    unittest.main()
