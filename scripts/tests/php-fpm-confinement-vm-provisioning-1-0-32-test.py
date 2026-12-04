#!/usr/bin/env python3
"""Source-only tests for the 1.0.32 signed-archive provisioning successor.

These tests exercise the exact decisions that replaced the unreachable Ubuntu
snapshot: the pinned package-source schema, the signed apt stanzas, the exact
top-level version pins, the download/install argv, the bundle manifest, the
installed-inventory verification and the DB-policy binding. They do not run
apt, QEMU, AppArmor or the collector; the real primitive and A/B/C gates are
the vm-primitives/vm-full-collect jobs.
"""
import copy
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / 'deploy/php-fpm-confinement/1.0.32'
ACCEPT = PKG / 'acceptance'
PREDECESSOR = ROOT / 'deploy/php-fpm-confinement/1.0.31'
WORKFLOW = ROOT / '.github/workflows/composite-security-acceptance-1-0-31.yml'
HOST_RUN = PKG / 'vm/host-run.sh'
GUEST_RUN = PKG / 'vm/guest-run.sh'
CHECKER = ROOT / 'scripts/check-composite-1-0-32-pins.py'
sys.dont_write_bytecode = True
sys.path.insert(0, str(ACCEPT))
import composite as c  # noqa: E402
import dbanchor  # noqa: E402


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vm = load('wpcg_vm_provision_1_0_32', ACCEPT / 'vm-provision.py')
SPEC = c.reviewed_contract()['database_policy']['disposable_test_anchor']


class PackageSource(unittest.TestCase):
    def test_pinned_source_is_accepted(self):
        source = vm.package_source(SPEC)
        self.assertEqual(source['id'], 'ubuntu-signed-archive-bundle-v1')
        self.assertFalse(source['reproducible'])
        self.assertEqual(set(source['top_level_pins']), set(vm.PACKAGES))
        self.assertNotIn('util-linux', source['top_level_pins'])
        self.assertEqual(source['util_linux_series'], '2.41.3-3ubuntu2')
        self.assertTrue(all(version and not any(ch.isspace() for ch in version)
                            for version in source['top_level_pins'].values()))

    def test_snapshot_or_unsigned_source_is_refused(self):
        cases = {
            'id': lambda s: s.update(id='other'),
            'kind': lambda s: s.update(kind='snapshot'),
            'reproducible': lambda s: s.update(reproducible=True),
            'http origin': lambda s: s['archives'][0].update(uri='http://archive.ubuntu.com/ubuntu'),
            'snapshot origin': lambda s: s['archives'][0].update(
                uri='https://snapshot.ubuntu.com/ubuntu/20261115T000000Z'),
            'trailing slash': lambda s: s['archives'][0].update(
                uri='https://archive.ubuntu.com/ubuntu/'),
            'missing suite': lambda s: s['archives'][0].update(suites=[]),
            'bad component': lambda s: s['archives'][0].update(components=['main', 'bad component']),
            'keyring': lambda s: s.update(keyring='/etc/apt/trusted.gpg'),
            'manifest path': lambda s: s.update(bundle_manifest='/tmp/bundle.json'),
            'retention': lambda s: s.update(bundle_retention=''),
            'limits': lambda s: s.update(limits=''),
            'util-linux series': lambda s: s.update(util_linux_series='9'),
            'missing pin': lambda s: s['top_level_pins'].pop('nginx'),
            'extra pin': lambda s: s['top_level_pins'].update({'util-linux': '2.41.3-3ubuntu2'}),
            'floating pin': lambda s: s['top_level_pins'].update(nginx='1.28.*'),
            'space pin': lambda s: s['top_level_pins'].update(nginx='1.28.3 2'),
            'empty pin': lambda s: s['top_level_pins'].update(nginx=''),
        }
        for reason, mutate in cases.items():
            with self.subTest(reason=reason):
                source = copy.deepcopy(SPEC['package_source'])
                mutate(source)
                with self.assertRaises(ValueError):
                    vm.package_source(dict(SPEC, package_source=source))

    def test_signed_stanzas_have_no_snapshot_and_no_http(self):
        text = vm.source_stanzas(vm.package_source(SPEC)).decode()
        self.assertIn('URIs: https://archive.ubuntu.com/ubuntu', text)
        self.assertIn('URIs: https://security.ubuntu.com/ubuntu', text)
        self.assertIn('Suites: resolute resolute-updates', text)
        self.assertIn('Suites: resolute-security', text)
        self.assertIn('Components: main universe', text)
        self.assertIn('Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg', text)
        self.assertNotIn('snapshot.ubuntu.com', text)
        self.assertNotIn('http://', text)

    def test_apt_argv_pins_versions_and_forces_exact_bytes(self):
        source = vm.package_source(SPEC)
        update = vm.apt_update_argv()
        download = vm.download_argv(source)
        install = vm.install_argv(source)
        self.assertEqual(update[-1], 'update')
        self.assertIn('Acquire::Check-Valid-Until=true', update)
        self.assertNotIn('Acquire::Check-Valid-Until=false', ' '.join(update))
        self.assertIn('APT::Update::Error-Mode=any', update)
        self.assertIn('--download-only', download)
        self.assertIn('--no-download', install)
        self.assertIn('--allow-downgrades', download)
        self.assertIn('--allow-downgrades', install)
        for name, version in source['top_level_pins'].items():
            self.assertIn(name + '=' + version, download)
            self.assertIn(name + '=' + version, install)
        self.assertNotIn('snapshot.ubuntu.com', ' '.join(download + install))


class Bundle(unittest.TestCase):
    def _manifest(self):
        source = vm.package_source(SPEC)
        downloads = [{'package': 'nginx', 'version': source['top_level_pins']['nginx'],
                      'architecture': 'amd64', 'file': 'nginx.deb',
                      'sha256': 'a' * 64, 'size': 123}]
        inventory = [{'package': name, 'version': version, 'architecture': 'amd64'}
                     for name, version in sorted(source['top_level_pins'].items())]
        inventory.append({'package': 'util-linux', 'version': '2.41.3-3ubuntu2.2',
                          'architecture': 'amd64'})
        verified = {'util_linux': '2.41.3-3ubuntu2.2',
                    'mysql_server_core': source['top_level_pins']['mysql-server-core'],
                    'inventory_sha256': c.digest(inventory), 'inventory_count': len(inventory)}
        return source, downloads, inventory, verified

    def test_bundle_downloads_parses_raw_dpkg_deb_identity(self):
        with tempfile.TemporaryDirectory() as td:
            member = Path(td) / 'acl_2.3.2-2_amd64.deb'
            member.write_bytes(b'fake deb bytes')
            def fake_run(argv, *args, **kwargs):
                self.assertIn('--show', argv)
                self.assertTrue(argv[2].startswith('--showformat='))
                return type('P', (), {'stdout': 'acl\t2.3.2-2\tamd64\n'})()
            with patch.object(vm, 'run', side_effect=fake_run), \
                 patch.object(vm.Path, 'glob', return_value=[member]):
                downloads = vm.bundle_downloads()
            self.assertEqual(downloads[0]['package'], 'acl')
            self.assertEqual(downloads[0]['version'], '2.3.2-2')
            self.assertEqual(downloads[0]['architecture'], 'amd64')
            self.assertEqual(downloads[0]['file'], member.name)
            self.assertEqual(downloads[0]['sha256'], c.sha(member))

    def test_manifest_is_complete_and_truthful(self):
        source, downloads, inventory, verified = self._manifest()
        manifest = vm.bundle_manifest(SPEC, source, 'b' * 64,
                                      [{'file': 'resolute_InRelease', 'sha256': 'c' * 64}],
                                      downloads, inventory, verified)
        self.assertEqual(manifest['kind'], 'wpcg-disposable-vm-package-bundle')
        self.assertEqual(manifest['scope'], 'DISPOSABLE_TEST_ONLY')
        self.assertFalse(manifest['reproducible'])
        self.assertEqual(manifest['source_sha256'], c.digest(source))
        self.assertEqual(manifest['downloads'], downloads)
        self.assertEqual(manifest['installed_sha256'], c.digest(inventory))
        self.assertEqual(manifest['installed_count'], len(inventory))
        self.assertEqual(manifest['image'], SPEC['image'])
        self.assertEqual(manifest['keyring']['sha256'], 'b' * 64)
        self.assertEqual(manifest['inrelease'][0]['sha256'], 'c' * 64)

    def test_verify_installed_requires_exact_pins_and_the_reviewed_series(self):
        source, _, inventory, _ = self._manifest()
        result = vm.verify_installed(source, [], inventory)
        self.assertEqual(result['util_linux'], '2.41.3-3ubuntu2.2')
        self.assertEqual(result['inventory_sha256'], c.digest(inventory))
        # A newer patch in the same series is accepted and recorded.
        newer = copy.deepcopy(inventory)
        for row in newer:
            if row['package'] == 'util-linux':
                row['version'] = '2.41.3-3ubuntu2.4'
        self.assertEqual(vm.verify_installed(source, [], newer)['util_linux'],
                         '2.41.3-3ubuntu2.4')
        # A different series is not.
        bad = copy.deepcopy(inventory)
        for row in bad:
            if row['package'] == 'util-linux':
                row['version'] = '2.41.3-4ubuntu1'
        with self.assertRaisesRegex(ValueError, 'util-linux'):
            vm.verify_installed(source, [], bad)
        # Every top-level pin must be exactly installed.
        bad = copy.deepcopy(inventory)
        for row in bad:
            if row['package'] == 'nginx':
                row['version'] = '1.28.3-2ubuntu1.13'
        with self.assertRaisesRegex(ValueError, 'exact pin'):
            vm.verify_installed(source, [], bad)
        # A downloaded member must be installed at its exact version.
        with self.assertRaisesRegex(ValueError, 'not installed at its exact version'):
            vm.verify_installed(source, [{'package': 'zstd', 'version': '9',
                                          'architecture': 'amd64'}], inventory)
        # MySQL 8.4 is a mandatory series, even if a caller changes the pin.
        bad_source = copy.deepcopy(source)
        bad_source['top_level_pins']['mysql-server-core'] = '8.0.44-0ubuntu1'
        bad_inventory = copy.deepcopy(inventory)
        for row in bad_inventory:
            if row['package'] == 'mysql-server-core':
                row['version'] = '8.0.44-0ubuntu1'
        with self.assertRaisesRegex(ValueError, 'MySQL 8.4'):
            vm.verify_installed(bad_source, [], bad_inventory)


class Binding(unittest.TestCase):
    def _fixture(self, td):
        artifacts = {}
        for index, name in enumerate(SPEC['service_artifacts']):
            local = Path(td) / ('artifact-' + str(index))
            local.write_text('artifact ' + name)
            artifacts[name] = str(local)
        hasher = lambda name: c.sha(artifacts[name])
        env = {'virtualization': 'kvm',
               'chassis_asset_tag': SPEC['dmi_chassis_asset_tag'],
               'product_serial': SPEC['dmi_product_serial_prefix'] + 'a' * 32}
        host = {'image_url': SPEC['image']['url'],
                'image_sha256': SPEC['image']['sha256'],
                'image_manifest_sha256': SPEC['image']['signed_manifest_sha256'],
                'image_manifest_signature_sha256':
                    SPEC['image']['signed_manifest_signature_sha256']}
        return artifacts, hasher, env, host

    def test_policy_binds_source_digest_and_bundle_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            artifacts, hasher, env, host = self._fixture(td)
            doc = dbanchor.binding_document(SPEC, host, 'b' * 64, env, artifact_hash=hasher)
            binding = doc['disposable_binding']
            self.assertEqual(binding['package_source'], SPEC['package_source']['id'])
            self.assertEqual(binding['package_source_sha256'],
                             c.digest(SPEC['package_source']))
            self.assertEqual(binding['image_manifest_sha256'],
                             SPEC['image']['signed_manifest_sha256'])
            self.assertIn(SPEC['package_source']['bundle_manifest'],
                          binding['service_artifacts'])
            self.assertEqual(binding['service_artifacts'][
                SPEC['package_source']['bundle_manifest']],
                hasher(SPEC['package_source']['bundle_manifest']))
            path = Path(td) / 'policy.json'
            path.write_text(json.dumps(doc))
            with patch.object(dbanchor, 'trusted_chain'):
                database, record = dbanchor.disposable(SPEC, path, 'b' * 64, env,
                                                       artifact_hash=hasher)
            self.assertEqual(record['scope'], 'DISPOSABLE_TEST_ONLY')
            self.assertEqual({k: v['uuid'] for k, v in database.items()},
                             {k: v['uuid'] for k, v in SPEC['database'].items()})
            # A different source id or digest is refused.
            for reason, mutate in {
                'source id': lambda d: d['disposable_binding'].update(package_source='other'),
                'source digest': lambda d: d['disposable_binding'].update(
                    package_source_sha256='0' * 64),
                'image manifest': lambda d: d['disposable_binding'].update(
                    image_manifest_sha256='0' * 64),
            }.items():
                with self.subTest(reason=reason):
                    changed = copy.deepcopy(doc)
                    mutate(changed)
                    path.write_text(json.dumps(changed))
                    with patch.object(dbanchor, 'trusted_chain'):
                        with self.assertRaises(ValueError):
                            dbanchor.disposable(SPEC, path, 'b' * 64, env, artifact_hash=hasher)

    def test_host_attestation_requires_the_manifest_pins(self):
        with tempfile.TemporaryDirectory() as td:
            artifacts, hasher, env, host = self._fixture(td)
            for key in ('image_manifest_sha256', 'image_manifest_signature_sha256'):
                bad = dict(host)
                bad[key] = '0' * 64
                with self.assertRaisesRegex(ValueError, 'image manifest'):
                    dbanchor.binding_document(SPEC, bad, 'b' * 64, env, artifact_hash=hasher)


class Wiring(unittest.TestCase):
    def test_workflow_uses_the_successor_for_both_mandatory_jobs(self):
        text = WORKFLOW.read_text()
        self.assertIn('vm-primitives:', text)
        self.assertIn('vm-full-collect:', text)
        self.assertIn('deploy/php-fpm-confinement/1.0.32/vm/host-run.sh primitives', text)
        self.assertIn('deploy/php-fpm-confinement/1.0.32/vm/host-run.sh full', text)
        self.assertNotIn('run: deploy/php-fpm-confinement/1.0.31/vm/host-run.sh', text)
        self.assertNotIn('continue-on-error', text)
        self.assertNotIn('if: false', text)

    def test_host_and_guest_scripts_pin_the_image_manifest_and_bundle(self):
        host = HOST_RUN.read_text()
        self.assertIn('1.0.32/vm/guest-run.sh', host)
        self.assertIn('deploy/php-fpm-confinement/1.0.32 deploy/php-fpm-confinement/1.0.31', host)
        self.assertIn('signed_manifest_sha256', host)
        self.assertIn('signed_manifest_signature_sha256', host)
        self.assertIn('image_manifest_sha256', host)
        self.assertIn('image_manifest_signature_sha256', host)
        self.assertIn('grep -Fqx', host)
        guest = GUEST_RUN.read_text()
        self.assertIn('package-bundle.json', guest)
        self.assertIn('dpkg-inventory.tsv', guest)
        self.assertIn('cp -a /var/cache/apt/archives/*.deb', guest)

    def test_no_snapshot_reference_in_executable_sources(self):
        for path in PKG.rglob('*'):
            if path.is_file() and path.suffix in {'.py', '.sh', '.json'} and \
                    '__pycache__' not in path.parts:
                text = path.read_text(errors='ignore')
                if path.name == 'vm-provision.py':
                    text = text.replace("'snapshot.ubuntu.com' not in uri",
                                        "'RETIRED' not in uri")
                self.assertNotIn('snapshot.ubuntu.com', text,
                                 'retired snapshot reference in ' + str(path.relative_to(PKG)))

    def test_successor_source_checker_passes(self):
        checker = load('wpcg_check_1_0_32', CHECKER)
        checker.check_successor_source()
        self.assertEqual(c.VERSION, '1.0.32')
        self.assertFalse(c.reviewed_contract()['deployment_consumption_enabled'])
        self.assertIsNone(c.reviewed_contract()['owner_acceptance'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
