#!/usr/bin/env python3
"""Helper 2.1.43 installer tests: shared BPF coexistence, foreign refusal, rollback.

Synthetic ownership only. These tests never run on the production host.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
ADMISSION = ROOT / "deploy/php-fpm-confinement/production-admission/1.0.3"
PACKAGE = ROOT / "scripts/tests/fixtures"  # Exact immutable 1.0.31 BPF bytes; installer verifies its compiled digest.


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


INSTALLER = load("installer_2143_bpf", "scripts/install_production_helper_2_1_43.py")


def runner(argv, **kwargs):
    if argv == ["/usr/sbin/visudo", "-c"]:
        return subprocess.CompletedProcess(argv, 0, b"parsed OK\n", b"")
    if argv[:5] == ["/usr/bin/sudo", "-n", "-l", "-U", "deploy"]:
        output = ("User deploy may run commands:\n"
                  "    (root) NOPASSWD: /usr/local/sbin/wpcaregrid-deploy-priv *\n")
        return subprocess.CompletedProcess(argv, 0, output.encode(), b"")
    if argv[0] == "/usr/sbin/runuser":
        return subprocess.CompletedProcess(argv, 1, b"", b"denied\n")
    raise AssertionError(f"unexpected synthetic command: {argv}")


class ArtifactTests(unittest.TestCase):
    def test_generation_root_is_compiled_and_only_the_admission_changed(self):
        def read_manifest(version):
            return json.loads((ROOT / f"deploy/release-manifests/production-deployment-helper-{version}.json").read_bytes())

        prior, current = read_manifest("2.1.42"), read_manifest("2.1.43")
        for key in ("policy_schema", "bootstrap", "phase2b_rehearsal", "release_review_policy_sha256"):
            self.assertEqual(current[key], prior[key], key)
        variable = {"admission", "composite_acceptance"}
        self.assertEqual({k: v for k, v in current["php_fpm_confinement_pin"].items() if k not in variable},
                         {k: v for k, v in prior["php_fpm_confinement_pin"].items() if k not in variable})
        self.assertEqual(current["admission"]["admission_version"], "1.0.3")
        self.assertEqual(current["admission"]["evidence_kernel"], "7.0.0-48-generic")
        self.assertIs(current["admission"]["exact_digest_approval"], True)
        old_contract = load("contract_2142", prior["environment_contract"])
        contract = load("contract_2143", current["environment_contract"])
        self.assertEqual(contract._PRODUCTION_KEYS, old_contract._PRODUCTION_KEYS)
        self.assertEqual(contract.PRODUCTION_VENDOR_GENERATIONS_ROOT,
                         "/var/www/wpcaregrid-production/releases/.vendor-generations")
        old_installer = load("installer_2142", prior["root_installer"])
        self.assertEqual(INSTALLER.POLICY_KEYS, old_installer.POLICY_KEYS)
        self.assertEqual(INSTALLER.OPERATIONS, old_installer.OPERATIONS)
        self.assertIs(json.loads(INSTALLER._disabled_policy())["enabled"], False)

    def test_artifact_chain(self):
        manifest = json.loads((ROOT / "deploy/release-manifests/production-deployment-helper-2.1.43.json").read_bytes())
        entry = load("entry_2143", manifest["entrypoint"])
        controller = load("controller_2143", manifest["controller"])
        self.assertEqual(manifest["supersedes_helper_version"], "2.1.42")
        for version in (manifest["helper_version"], INSTALLER.VERSION, entry.VERSION, controller.HELPER_VERSION):
            self.assertEqual(version, "2.1.43")
        sources = {field: ROOT / manifest[field] for field in
                   ("entrypoint", "backend", "transaction_module", "environment_contract")}
        sources.update(release_review_policy=ROOT / manifest["release_review_policy_module"],
                       admission_module=ADMISSION / "admission.py", admission_pins=ADMISSION / "PINS.json")
        hashes = {field + "_sha256": hashlib.sha256(path.read_bytes()).hexdigest()
                  for field, path in sources.items()}
        for key, digest in hashes.items():
            self.assertEqual(manifest[key], digest, key)
        artifact = entry.artifact_digest(hashes)
        self.assertEqual(manifest["helper_artifact_sha256"], artifact)
        self.assertEqual(INSTALLER.HELPER_ARTIFACT_SHA256, artifact)
        self.assertEqual(controller.HELPER_ARTIFACT_SHA256, artifact)


class InstallerBpfTests(unittest.TestCase):
    def layout(self, root: Path):
        for relative in ("usr-lib", "usr-lib/wpcaregrid", "usr-lib/wpcaregrid/seccomp",
                         "usr-libexec", "etc-wpcg/profiles", "etc-wpcg/credentials",
                         "var-lib-wpcg", "sudoers.d", "home-deploy/.private"):
            (root / relative).mkdir(parents=True, exist_ok=True)
        for directory in root.rglob("*"):
            if directory.is_dir():
                directory.chmod(0o755)
        (root / "sudoers").write_text("root ALL=(ALL:ALL) ALL\n@includedir /etc/sudoers.d\n")
        staging = root / "sudoers.d/wpcaregrid-deploy"
        staging.write_text("deploy ALL=(root) NOPASSWD: /usr/local/sbin/wpcaregrid-deploy-priv *\n")
        staging.chmod(0o440)
        source = root / "home-deploy/.private/wpcg-production-helper-2.1.43"
        source.mkdir()
        source.chmod(0o700)
        for name in INSTALLER.SOURCE_HASHES:
            target = source / name
            if name == INSTALLER.SECCOMP_SOURCE:
                origin = PACKAGE / "seccomp" / name
            elif name == INSTALLER.ADMISSION_MODULE_SOURCE:
                origin = ADMISSION / "admission.py"
            elif name == INSTALLER.ADMISSION_PINS_SOURCE:
                origin = ADMISSION / "PINS.json"
            else:
                origin = ROOT / "scripts" / name
            target.write_bytes(origin.read_bytes())
            target.chmod(0o600)
        uid, gid = os.getuid(), os.getgid()
        return replace(
            INSTALLER.PRODUCTION, root_uid=uid, root_gid=gid, source_dir=source,
            inbox_parent=root / "var-lib-wpcg/production-helper-inbox",
            helper_parent=root / "usr-libexec/production",
            helper_dir=root / "usr-libexec/production/2.1.43",
            policy=root / "etc-wpcg/profiles/production-v2.1.43.json",
            sudoers_main=root / "sudoers", sudoers_dir=root / "sudoers.d",
            required_dirs=(root / "usr-libexec", root / "etc-wpcg", root / "etc-wpcg/profiles",
                           root / "var-lib-wpcg"),
            seccomp_dirs=(root / "usr-lib/wpcaregrid", root / "usr-lib/wpcaregrid/seccomp"),
            seccomp_filter=root / "usr-lib/wpcaregrid/seccomp/netlink-deny-x86_64.bpf",
            legacy_paths=(), phase_b_policy=root / "etc-wpcg/profiles/phase-b.json",
            database_credentials=root / "etc-wpcg/credentials/database.json",
            admission_record=root / "etc-wpcg/admission-record.json",
            extra={"test_root": root, "transfer_uid": uid})

    def preinstall_bpf(self, layout, raw=None, mode=0o644):
        path = layout.seccomp_filter
        path.write_bytes((PACKAGE / "seccomp/netlink-deny-x86_64.bpf").read_bytes()
                         if raw is None else raw)
        path.chmod(mode)
        info = os.lstat(path)
        return info.st_dev, info.st_ino, path.read_bytes()

    def test_exact_preexisting_bpf_coexists_without_move_or_replace(self):
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            dev, ino, raw = self.preinstall_bpf(layout)
            self.assertEqual(INSTALLER._seccomp_filter_state(layout), "EXACT")
            self.assertEqual(INSTALLER._state(layout), "NONE")
            self.assertEqual(INSTALLER._recovery(layout), "PROCEED")

            receipt = INSTALLER.install(layout, runner=runner)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["seccomp_filter_state"], "EXACT")
            after = os.lstat(layout.seccomp_filter)
            self.assertEqual((after.st_dev, after.st_ino), (dev, ino))
            self.assertEqual(layout.seccomp_filter.read_bytes(), raw)
            self.assertFalse(layout.inbox_parent.exists())
            for name, path, mode in layout.targets():
                if name == INSTALLER.SECCOMP_SOURCE:
                    continue
                info = os.lstat(path)
                self.assertEqual(stat.S_IMODE(info.st_mode), mode, name)

            again = INSTALLER.install(layout, runner=runner)
            self.assertEqual(again["result"], "NO_OP")
            self.assertEqual(again["seccomp_filter_state"], "EXACT")
            self.assertEqual((os.lstat(layout.seccomp_filter).st_dev,
                              os.lstat(layout.seccomp_filter).st_ino), (dev, ino))

    def test_absent_bpf_is_published_and_then_verified(self):
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            self.assertEqual(INSTALLER._seccomp_filter_state(layout), "ABSENT")
            receipt = INSTALLER.install(layout, runner=runner)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["seccomp_filter_state"], "ABSENT")
            self.assertEqual(INSTALLER._seccomp_filter_state(layout), "EXACT")
            self.assertEqual(hashlib.sha256(layout.seccomp_filter.read_bytes()).hexdigest(),
                             INSTALLER.SECCOMP_SHA256)

    def test_foreign_bpf_bytes_are_refused_before_any_mutation(self):
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            dev, ino, raw = self.preinstall_bpf(layout, raw=b"foreign-filter\n")
            before = sorted(p.name for p in layout.helper_parent.iterdir()) \
                if layout.helper_parent.exists() else []
            with self.assertRaisesRegex(INSTALLER.InstallError, "seccomp_filter_foreign"):
                INSTALLER.install(layout, runner=runner)
            info = os.lstat(layout.seccomp_filter)
            self.assertEqual((info.st_dev, info.st_ino), (dev, ino))
            self.assertEqual(layout.seccomp_filter.read_bytes(), raw)
            after = sorted(p.name for p in layout.helper_parent.iterdir()) \
                if layout.helper_parent.exists() else []
            self.assertEqual(after, before)
            self.assertFalse(layout.policy.exists())

    def test_foreign_bpf_metadata_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            self.preinstall_bpf(layout, mode=0o600)
            with self.assertRaisesRegex(INSTALLER.InstallError, "seccomp_filter_foreign"):
                INSTALLER.install(layout, runner=runner)
            self.assertFalse(layout.policy.exists())

    def test_foreign_bpf_symlink_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            target = Path(temp) / "elsewhere.bpf"
            target.write_bytes((PACKAGE / "seccomp/netlink-deny-x86_64.bpf").read_bytes())
            os.symlink(target, layout.seccomp_filter)
            with self.assertRaisesRegex(INSTALLER.InstallError, "seccomp_filter_foreign"):
                INSTALLER.install(layout, runner=runner)

    def test_rollback_keeps_the_preexisting_bpf_and_removes_only_created_inodes(self):
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            dev, ino, raw = self.preinstall_bpf(layout)
            with patch.object(INSTALLER, "_negative_authorization_tests",
                              side_effect=INSTALLER.InstallError("synthetic_post_publish_failure")):
                with self.assertRaisesRegex(INSTALLER.InstallError,
                                            "synthetic_post_publish_failure;ROLLBACK=PASS"):
                    INSTALLER.install(layout, runner=runner)
            info = os.lstat(layout.seccomp_filter)
            self.assertEqual((info.st_dev, info.st_ino), (dev, ino))
            self.assertEqual(layout.seccomp_filter.read_bytes(), raw)
            self.assertFalse(layout.helper_dir.exists())
            self.assertFalse(layout.policy.exists())
            self.assertFalse(layout.inbox.exists())
            self.assertFalse(layout.inbox_parent.exists())

    def test_rollback_after_publishing_a_new_bpf_removes_it(self):
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            with patch.object(INSTALLER, "_negative_authorization_tests",
                              side_effect=INSTALLER.InstallError("synthetic_after_bpf_publish")):
                with self.assertRaisesRegex(INSTALLER.InstallError, "ROLLBACK=PASS"):
                    INSTALLER.install(layout, runner=runner)
            self.assertFalse(layout.seccomp_filter.exists())
            self.assertFalse(layout.helper_dir.exists())
            self.assertFalse(layout.policy.exists())


class PhaseBCoexistenceTests(unittest.TestCase):
    def layout(self, root: Path):
        layout = InstallerBpfTests.layout(self, root)
        (layout.phase_b_policy.parent).mkdir(parents=True, exist_ok=True)
        (layout.database_credentials.parent).mkdir(parents=True, exist_ok=True)
        return layout

    def credential(self, layout, raw=b'{"schema":1,"target":{"username":"u","password":"synthetic"}}',
                   mode=0o600, gid=None):
        path = layout.database_credentials
        path.write_bytes(raw)
        path.chmod(mode)
        os.chown(path, layout.root_uid, layout.root_gid)
        return path

    def policy(self, layout, *, enabled=False, credentials_file=None, digest=None):
        layout.phase_b_policy.write_text(json.dumps({
            "schema": 1, "profile": "production", "enabled": enabled,
            "credentials_file": str(credentials_file or layout.database_credentials),
            "credentials_sha256": digest,
        }))
        os.chmod(layout.phase_b_policy, 0o644)

    def test_existing_credential_is_preserved_in_place_without_readout(self):
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            path = self.credential(layout)
            before = os.lstat(path)
            state = INSTALLER._phase_b_coexistence_state(layout)
            self.assertEqual(state, {"policy": "ABSENT", "credentials": "EXACT_PRESERVED"})
            receipt = INSTALLER.install(layout, runner=runner)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["phase_b_coexistence"], state)
            after = os.lstat(path)
            self.assertEqual((after.st_dev, after.st_ino), (before.st_dev, before.st_ino))
            self.assertNotIn("synthetic", json.dumps(receipt))

    def test_disabled_policy_and_pinned_credential_are_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            path = self.credential(layout)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.policy(layout, enabled=False, digest=digest)
            before = os.lstat(path)
            state = INSTALLER._phase_b_coexistence_state(layout)
            self.assertEqual(state, {"policy": "DISABLED_PRESERVED",
                                     "credentials": "EXACT_PRESERVED"})
            after = os.lstat(path)
            self.assertEqual((after.st_dev, after.st_ino), (before.st_dev, before.st_ino))

    def test_enabled_policy_or_relocated_path_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            self.credential(layout)
            self.policy(layout, enabled=True)
            with self.assertRaisesRegex(INSTALLER.InstallError,
                                        "phase_b_policy_enabled_refused"):
                INSTALLER._phase_b_coexistence_state(layout)
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            self.credential(layout)
            self.policy(layout, enabled=False, credentials_file=Path("/elsewhere/cred.json"))
            with self.assertRaisesRegex(INSTALLER.InstallError,
                                        "phase_b_credentials_path_relocation_refused"):
                INSTALLER._phase_b_coexistence_state(layout)

    def test_pinned_digest_mismatch_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            self.credential(layout)
            self.policy(layout, enabled=False, digest="a" * 64)
            with self.assertRaisesRegex(INSTALLER.InstallError,
                                        "phase_b_credentials_identity_mismatch"):
                INSTALLER._phase_b_coexistence_state(layout)

    def test_foreign_credentials_metadata_and_symlink_are_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            self.credential(layout, mode=0o644)
            with self.assertRaisesRegex(INSTALLER.InstallError,
                                        "phase_b_credentials_foreign"):
                INSTALLER._phase_b_coexistence_state(layout)
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            self.credential(layout)
            layout = replace(layout, root_gid=layout.root_gid + 1)
            with self.assertRaisesRegex(INSTALLER.InstallError,
                                        "phase_b_credentials_foreign"):
                INSTALLER._phase_b_coexistence_state(layout)
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            target = Path(temp) / "outside"
            target.write_bytes(b"secret")
            layout.database_credentials.symlink_to(target)
            with self.assertRaisesRegex(INSTALLER.InstallError,
                                        "phase_b_credentials_foreign"):
                INSTALLER._phase_b_coexistence_state(layout)

    def test_hardlink_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            layout = self.layout(Path(temp))
            path = self.credential(layout)
            os.link(path, Path(temp) / "outside-link")
            with self.assertRaisesRegex(INSTALLER.InstallError,
                                        "phase_b_credentials_foreign"):
                INSTALLER._phase_b_coexistence_state(layout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
