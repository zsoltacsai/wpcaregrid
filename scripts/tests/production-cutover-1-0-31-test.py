#!/usr/bin/env python3
"""Offline coverage for the 1.0.31 root-console production cutover.

These tests are source-only. They prove the versioned bundle/package pins, the
previous-state map, the helper-first ordering, the loaded-source attestation
comparison and the rollback/backup shape. They do not load AppArmor, restart a
service or touch a host.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import pathlib
import shutil
import stat
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
BUNDLE = ROOT / 'deploy/php-fpm-confinement/production-cutover/1.0.31'
PKG = ROOT / 'deploy/php-fpm-confinement/1.0.31'
SERVICE = ROOT / 'deploy/php-fpm-confinement/1.0.30'
PREVIOUS = ROOT / 'deploy/php-fpm-confinement/1.0.28'
MANIFEST = ROOT / 'deploy/release-manifests/confinement-composite-1.0.31.json'
HELPER_MANIFEST = ROOT / 'deploy/release-manifests/production-deployment-helper-2.1.21.json'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


CUT = load('cutover_1031', BUNDLE / 'cutover.py')
PINS = json.loads((BUNDLE / 'PINS.json').read_text())


class RealHelperPinShape(unittest.TestCase):
    def test_installed_policy_keys_map_to_real_bundle_pins(self):
        manifest = json.loads(HELPER_MANIFEST.read_text())
        for key in ('entrypoint_sha256', 'backend_sha256', 'transaction_module_sha256',
                    'environment_contract_sha256', 'release_review_policy_sha256',
                    'helper_artifact_sha256'):
            pin_key = 'artifact_sha256' if key == 'helper_artifact_sha256' else key
            self.assertEqual(manifest[key], PINS['helper'][pin_key])
        self.assertIn("helper[pin_key]", (BUNDLE / 'cutover.py').read_text())


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def package_tree(root: pathlib.Path) -> str:
    def oid(kind, data):
        return hashlib.sha1(kind.encode() + b' ' + str(len(data)).encode() + b'\0' + data).digest()

    def walk(directory):
        entries = []
        for child in sorted(directory.iterdir(), key=lambda item: item.name):
            if child.name == '__pycache__' or child.suffix == '.pyc':
                continue
            if child.is_dir():
                entries.append((child.name + '/', b'40000 ' + child.name.encode() + b'\0' + walk(child)))
            else:
                mode = b'100755' if child.stat().st_mode & stat.S_IXUSR else b'100644'
                entries.append((child.name, mode + b' ' + child.name.encode() + b'\0'
                                + oid('blob', child.read_bytes())))
        return oid('tree', b''.join(value for _, value in sorted(entries)))

    return walk(root).hex()


def clean_snapshot() -> dict:
    return {
        'identity': {
            'euid': 0, 'uid': 0,
            'hostname': PINS['host']['hostname'],
            'machine_id_sha256': PINS['host']['machine_id_sha256'],
            'arch': PINS['host']['arch'],
            'kernel': '7.0.0-43-generic',
            'apparmor_enabled': True,
            'parser_sha256': 'a' * 64,
        },
        'packages': {
            'bundle': {'problems': []},
            'confinement': {'sha256sums_sha256': PINS['confinement']['sha256sums_sha256'],
                            'package_tree': PINS['confinement']['package_tree'],
                            'problems': []},
            'service_source': {'sha256sums_sha256': PINS['service_source']['sha256sums_sha256'],
                               'package_tree': PINS['service_source']['package_tree'],
                               'problems': []},
        },
        'helper': {'problems': [], 'enabled': False, 'policy_present': True,
                   'bpf_sha256': PINS['helper']['seccomp_sha256']},
        'targets': [
            {'target': target, 'source': spec['source'], 'sha256': spec['sha256'],
             'mode': spec['mode'], 'package': package, 'state': 'previous',
             'uid': 0, 'gid': 0, 'nlink': 1}
            for package, files in (('confinement', PINS['confinement']['files']),
                                   ('service_source', PINS['service_source']['files']))
            for target, spec in files.items()
        ],
        'loaded': {
            name: {'loaded': True, 'source_sha256': 'b' * 64,
                   'compiled_sha256': 'c' * 64, 'mode': 'enforce'}
            for name in CUT.PROFILE_NAMES
        },
        'loaded_names': list(CUT.PROFILE_NAMES),
        'cli': [],
        'services': {
            'production': {'unit': CUT.FPM_UNIT, 'active': True, 'enabled': True,
                           'main_pid': 100, 'label': CUT.STACK_PREFIX + CUT.FPM_PROFILE + ' (enforce)',
                           'fragment_path': '/etc/systemd/system/wpcaregrid-production-php8.5-fpm.service',
                           'dropin_paths': [], 'apparmor_profile': CUT.FPM_PROFILE,
                           'expected_profile': CUT.FPM_PROFILE},
            'nginx': {'unit': CUT.NGINX_UNIT, 'active': True, 'enabled': True,
                      'main_pid': 101, 'label': CUT.NGINX_PROFILE + ' (enforce)',
                      'fragment_path': '/usr/lib/systemd/system/nginx.service',
                      'dropin_paths': ['/etc/systemd/system/nginx.service.d/90-wpcaregrid-confinement.conf'],
                      'apparmor_profile': CUT.NGINX_PROFILE,
                      'expected_profile': CUT.NGINX_PROFILE},
        },
        'database_anchor': {'present': False, 'sha256': None,
                            'required_for_cutover': False,
                            'consumption': 'DEFERRED_NOT_REQUIRED_FOR_CUTOVER'},
        'secret_access': 'NONE', 'network_access': 'NONE', 'route_changes': 'NONE',
        'problems': [],
    }


class PinTests(unittest.TestCase):
    def test_package_tree_and_sums_match_pins_manifest_and_contract(self):
        self.assertEqual(package_tree(PKG), PINS['confinement']['package_tree'])
        self.assertEqual(sha(PKG / 'SHA256SUMS'), PINS['confinement']['sha256sums_sha256'])
        self.assertEqual(sha(PKG / 'contract.json'), PINS['confinement']['contract_sha256'])
        manifest = json.loads(MANIFEST.read_text())
        self.assertEqual(manifest['package_tree'], PINS['confinement']['package_tree'])
        self.assertEqual(manifest['sha256sums_sha256'], PINS['confinement']['sha256sums_sha256'])
        self.assertEqual(manifest['contract_sha256'], PINS['confinement']['contract_sha256'])
        self.assertFalse(manifest['deployment_consumption_enabled'])

    def test_one_zero_thirty_service_source_is_byte_exact(self):
        self.assertEqual(package_tree(SERVICE), PINS['service_source']['package_tree'])
        self.assertEqual(sha(SERVICE / 'SHA256SUMS'), PINS['service_source']['sha256sums_sha256'])
        for target, spec in PINS['service_source']['files'].items():
            self.assertEqual(sha(SERVICE / spec['source']), spec['sha256'], target)

    def test_profiles_previous_state_and_target_hashes_are_from_the_packages(self):
        for target, spec in PINS['confinement']['files'].items():
            self.assertEqual(sha(PKG / spec['source']), spec['sha256'], target)
        for target, digest in PINS['previous_state']['files'].items():
            if '/apparmor.d/' in target:
                rel = target.split('/apparmor.d/', 1)[1]
                self.assertEqual(sha(PREVIOUS / 'apparmor' / rel), digest, target)

    def test_helper_pins_match_the_installer_sources_and_artifact(self):
        mapping = {
            'wpcaregrid-deploy-production-priv':
                'scripts/wpcaregrid-deploy-production-priv-2_1_21.py',
            'deployment_backend_v2_1_21.py': 'scripts/deployment_backend_v2_1_21.py',
            'deployment_transaction_v2_1_21.py': 'scripts/deployment_transaction_v2_1_21.py',
            'deployment_environment_contract_2_1_21.py':
                'scripts/deployment_environment_contract_2_1_21.py',
            'release_review_policy_v3_1.py': 'scripts/release_review_policy_v3_1.py',
            'production_deploy_controller.py': 'scripts/production_deploy_controller_2_1_21.py',
        }
        for installed, source in mapping.items():
            self.assertEqual(PINS['helper']['files'][installed]['sha256'],
                             sha(ROOT / source), installed)
        self.assertEqual(PINS['helper']['installer_sha256'],
                         sha(ROOT / 'scripts/install_production_helper_2_1_21.py'))
        self.assertEqual(PINS['helper']['seccomp_sha256'],
                         sha(PKG / 'seccomp/netlink-deny-x86_64.bpf'))
        helper_manifest = json.loads(HELPER_MANIFEST.read_text())
        self.assertEqual(helper_manifest['php_fpm_confinement_pin']['package_tree'],
                         PINS['confinement']['package_tree'])
        self.assertEqual(helper_manifest['php_fpm_confinement_pin']['sha256sums_sha256'],
                         PINS['confinement']['sha256sums_sha256'])
        self.assertEqual(helper_manifest['php_fpm_confinement_pin']['service_source'], {
            'package_version': PINS['service_source']['package_version'],
            'package_sha256sums_sha256': PINS['service_source']['sha256sums_sha256'],
            'package_tree': PINS['service_source']['package_tree'],
            'files': list(PINS['service_source']['files']),
        })

    def test_bundle_manifest_and_pins_are_self_consistent(self):
        self.assertEqual(CUT.bundle_problems(BUNDLE, require_owner=False), [])
        pins = CUT.load_pins(BUNDLE, require_owner=False)
        self.assertEqual(pins['artifact'], CUT.ARTIFACT)
        self.assertEqual(pins['version'], CUT.VERSION)
        self.assertFalse(pins['database_policy']['required_for_cutover'])
        contract = json.loads((PKG / 'contract.json').read_text())
        for key in ('path', 'sha256', 'provenance'):
            self.assertEqual(pins['database_policy'][key],
                             contract['database_policy'][key])

    def test_package_validator_rejects_a_wrong_tree_pin_without_reading_the_host(self):
        pin = dict(PINS['confinement'], package_tree='0' * 40)
        self.assertIn('package-tree', CUT.package_problems(PKG, pin, require_owner=False))


class PlanTests(unittest.TestCase):
    def test_clean_plan_is_ready_and_token_is_deterministic(self):
        one = CUT.evaluate(clean_snapshot(), PINS)
        two = CUT.evaluate(clean_snapshot(), PINS)
        self.assertTrue(one['ready'])
        self.assertEqual(one['plan_sha256'], two['plan_sha256'])
        self.assertEqual(one['authorization'], 'CUTOVER-1.0.31:' + one['plan_sha256'])

    def test_absent_database_anchor_does_not_block_the_cutover(self):
        snapshot = clean_snapshot()
        result = CUT.evaluate(snapshot, PINS)
        self.assertTrue(result['ready'])
        self.assertEqual(result['plan']['database_anchor']['consumption'],
                         'DEFERRED_NOT_REQUIRED_FOR_CUTOVER')
        self.assertFalse(result['plan']['database_anchor']['required_for_cutover'])

    def test_plan_requires_the_helper_first_and_has_no_network_step(self):
        steps = CUT.evaluate(clean_snapshot(), PINS)['plan']['steps']
        self.assertEqual(steps[0], 'require-helper-2.1.21-disabled-and-bpf')
        self.assertLess(steps.index('backup-previous-exact-bytes-and-metadata'),
                        steps.index('install-six-1.0.31-profiles-and-four-1.0.30-service-files'))
        self.assertIn('attest-loaded-source-equals-installed-source', steps)
        self.assertFalse(any('network' in step.lower() or 'route' in step.lower()
                             for step in steps))

    def test_every_known_preflight_blocker_is_preserved_in_the_plan(self):
        snapshot = clean_snapshot()
        snapshot['problems'] = ['production-cli-running', 'target-foreign']
        result = CUT.evaluate(snapshot, PINS)
        self.assertFalse(result['ready'])
        self.assertEqual(set(result['problems']), {'production-cli-running', 'target-foreign'})


class AttestationTests(unittest.TestCase):
    def test_loaded_source_attestation_requires_byte_equality(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = pathlib.Path(temporary)
            (directory / 'name').write_text('wpcaregrid-nginx\n')
            (directory / 'mode').write_text('enforce\n')
            (directory / 'raw_abi').write_text('1\n')
            (directory / 'raw_data').write_bytes(b'compiled-policy')
            original_loaded = CUT.loaded_policy_dirs
            original_compile = CUT.compile_policy
            CUT.loaded_policy_dirs = lambda: {'wpcaregrid-nginx': (directory, 'enforce')}
            try:
                CUT.compile_policy = lambda source, include: b'compiled-policy'
                result = CUT.attest_loaded_source('wpcaregrid-nginx',
                                                  BUNDLE / 'PINS.json', BUNDLE)
                self.assertEqual(result['compiled_sha256'],
                                 hashlib.sha256(b'compiled-policy').hexdigest())
                CUT.compile_policy = lambda source, include: b'different-policy'
                with self.assertRaises(CUT.CutoverRefused) as caught:
                    CUT.attest_loaded_source('wpcaregrid-nginx', BUNDLE / 'PINS.json', BUNDLE)
                self.assertEqual(caught.exception.code, 'loaded-source-policy-mismatch')
            finally:
                CUT.loaded_policy_dirs = original_loaded
                CUT.compile_policy = original_compile

    def test_loaded_raw_reads_kernel_securityfs_symlink(self):
        with tempfile.TemporaryDirectory() as temporary:
            policy = pathlib.Path(temporary) / 'policy'
            profile = policy / 'profiles' / 'wpcaregrid-nginx.168'
            rawdir = policy / 'raw_data' / '176'
            profile.mkdir(parents=True)
            rawdir.mkdir(parents=True)
            (rawdir / 'raw_data').write_bytes(b'compiled-policy')
            (profile / 'raw_data').symlink_to('../../raw_data/176/raw_data')
            original_base = CUT.APPARMOR_POLICY_BASE
            CUT.APPARMOR_POLICY_BASE = policy
            try:
                self.assertEqual(CUT.read_loaded_raw(profile), b'compiled-policy')
            finally:
                CUT.APPARMOR_POLICY_BASE = original_base

    def test_loaded_raw_refuses_symlink_escape(self):
        with tempfile.TemporaryDirectory() as temporary:
            policy = pathlib.Path(temporary) / 'policy'
            profile = policy / 'profiles' / 'wpcaregrid-nginx.168'
            profile.mkdir(parents=True)
            outside = pathlib.Path(temporary) / 'outside'
            outside.mkdir()
            (outside / 'raw_data').write_bytes(b'foreign')
            (profile / 'raw_data').symlink_to('../../../outside/raw_data')
            original_base = CUT.APPARMOR_POLICY_BASE
            CUT.APPARMOR_POLICY_BASE = policy
            try:
                with self.assertRaises(CUT.CutoverRefused) as caught:
                    CUT.read_loaded_raw(profile)
                self.assertEqual(caught.exception.code, 'policy-export-unreadable')
            finally:
                CUT.APPARMOR_POLICY_BASE = original_base

    def test_cli_guard_labels_are_exact_and_stack_aware(self):
        self.assertTrue(CUT.allowed_label('wpcaregrid-nginx (enforce)', 'wpcaregrid-nginx'))
        self.assertTrue(CUT.allowed_label('unconfined//&wpcaregrid-nginx (enforce)',
                                          'wpcaregrid-nginx'))
        self.assertFalse(CUT.allowed_label('unconfined', 'wpcaregrid-nginx'))
        self.assertEqual(set(CUT.CLI_LABELS), {
            'wpcaregrid-php-cli-production-build (enforce)',
            'wpcaregrid-php-cli-production-deploy (enforce)',
            'wpcaregrid-php-cli-production-phase2b (enforce)',
        })

    def test_metadata_rejects_symlink_and_hardlink(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            target = root / 'target'
            target.write_text('x')
            link = root / 'link'
            link.symlink_to(target)
            self.assertIn('symlink', CUT.metadata_problems(link))
            hard = root / 'hard'
            os.link(target, hard)
            self.assertIn('hardlink', CUT.metadata_problems(target))

    def test_classify_target_accepts_absent_and_rejects_foreign_without_root_ownership(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = pathlib.Path(temporary) / 'missing'
            self.assertEqual(CUT.classify_target(target, 'a' * 64, {}, 0o644)['state'], 'absent')
            target.write_text('foreign')
            self.assertEqual(CUT.classify_target(target, 'a' * 64, {}, 0o644)['state'],
                             'metadata')


class HelperTests(unittest.TestCase):
    def test_enabled_helper_policy_is_refused_even_when_files_are_exact(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            helper_dir = root / 'helper'
            helper_dir.mkdir()
            files = {}
            mapping = {
                'wpcaregrid-deploy-production-priv':
                    'scripts/wpcaregrid-deploy-production-priv-2_1_21.py',
                'deployment_backend_v2_1_21.py': 'scripts/deployment_backend_v2_1_21.py',
                'deployment_transaction_v2_1_21.py': 'scripts/deployment_transaction_v2_1_21.py',
                'deployment_environment_contract_2_1_21.py':
                    'scripts/deployment_environment_contract_2_1_21.py',
                'release_review_policy_v3_1.py': 'scripts/release_review_policy_v3_1.py',
                'production_deploy_controller.py': 'scripts/production_deploy_controller_2_1_21.py',
            }
            for installed, source in mapping.items():
                destination = helper_dir / installed
                shutil.copyfile(ROOT / source, destination)
                destination.chmod(0o755 if installed == 'wpcaregrid-deploy-production-priv' else 0o644)
                files[installed] = {'sha256': sha(destination),
                                    'mode': 0o755 if installed == 'wpcaregrid-deploy-production-priv' else 0o644}
            bpf = root / 'filter.bpf'
            shutil.copyfile(PKG / 'seccomp/netlink-deny-x86_64.bpf', bpf)
            policy = {'schema': 2, 'profile': 'production', 'enabled': True,
                      'privileged_invocation': 'root-console-direct'}
            policy.update({key: None for key in PINS['helper']['must_be_null']})
            policy_path = root / 'policy.json'
            policy_path.write_text(json.dumps(policy))
            pins = json.loads(json.dumps(PINS))
            pins['helper']['install_dir'] = str(helper_dir)
            pins['helper']['policy_path'] = str(policy_path)
            pins['helper']['seccomp_filter'] = str(bpf)
            pins['helper']['inbox'] = str(root / 'inbox')
            pins['helper']['files'] = files
            state = CUT.helper_state(pins)
            self.assertIn('helper-profile-enabled', state['problems'])
            self.assertTrue(state['enabled'])


class SourceBoundaryTests(unittest.TestCase):
    def test_source_has_no_network_client_and_no_secret_path(self):
        source = (BUNDLE / 'cutover.py').read_text()
        for forbidden in ('import socket', 'import urllib', 'import requests',
                          'http.client', 'curl ', 'APP_KEY', 'DB_PASSWORD', 'shared_env_file'):
            self.assertNotIn(forbidden, source)
        # `os.environ` is the only allowed spelling containing ".env".
        self.assertNotIn('production/shared/.env', source)
        self.assertNotIn('production-database', source)


if __name__ == '__main__':
    unittest.main()
