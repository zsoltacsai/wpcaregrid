#!/usr/bin/env python3
"""Offline contract tests for the 1.0.0 production-activation fallback installer.

Covers the activation-only success outcome, every hard-stop refusal class, rollback and
cleanup semantics, pin integrity, idempotent exact-byte/mode repair, and the absence of
any Gate-PASS-shaped receipt. No host, probe, acceptance, cleanup, AppArmor load or
service change is performed.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import io
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / 'deploy/php-fpm-confinement/production-activation/1.0.0'
PKG = ROOT / 'deploy/php-fpm-confinement/1.0.23'
RUNNER = ROOT / 'deploy/php-fpm-confinement/orchestrators/1.0.23-post-io-v1'
PINS = json.loads((ART / 'PINS.json').read_text())
MATRIX_TEXT = (PKG / 'acceptance/matrix.json').read_text()
MATRIX = json.loads(MATRIX_TEXT)
BOOT = 'b' * 32


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


installer = load(ART / 'activate-production.py', 'wpcg_activation_installer')


def write_json(path: Path, data, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps(data, sort_keys=True, separators=(',', ':')).encode('ascii'))
    os.chmod(path, mode)


def sample_report(**overrides) -> dict:
    report = {
        'phase': 'acceptance-post',
        'rc': 1,
        'evidence_path': '/root/evidence/acceptance-1.0.23-post-test',
        'package_pin_ok': True,
        'fixture_pre_match': True,
        'host_preflight_ok': True,
        'permission_report_ok': True,
        'profile_results': [{
            'profile': 'wpcaregrid-nginx',
            'status': 'HOLD',
            'inventory_before_rc': 0,
            'baseline_rc': 0,
            'confined_rc': 0,
            'inventory_after_rc': 0,
            'verifier_rc': 1,
            'sibling_required': False,
            'sibling_cleanup_ok': True,
            'probe_unloaded': True,
            'original_exec_check': True,
            'failure_code': 'audit-coverage',
            'owner_waiver': None,
        }],
        'fixture_cleanup_rc': -1,
        'fixture_empty': False,
        'sibling_socket_absent': True,
        'overall_pass': False,
        'gate_result': 'HOLD',
        'owner_nginx_waiver': False,
        'waived_profiles': [],
        'strict_pass_profiles': [],
        'failure_code': 'audit-coverage',
        'preflight_findings': [],
        'exception_metadata_written': False,
        'exception_phase': 'none',
        'exception_class': 'none',
        'exception_errno': None,
        'exception_thrower': None,
        'exception_thrower_truncated': False,
    }
    report.update(overrides)
    return report


def route_record(**overrides) -> dict:
    record = {
        'schema': 1,
        'host': 'stg1.wpcaregrid.com',
        'provider': 'cloudflare',
        'route_closed': True,
        'apex_dns_only': True,
        'www_dns_only': True,
        'no_aaaa': True,
        'no_load_balancer': True,
        'no_tunnel': True,
        'origin_explicit_404': True,
        'origin_app_upstreams': 0,
        'provider_export_sha256': 'a' * 64,
        'origin_config_sha256': 'b' * 64,
    }
    record.update(overrides)
    return record


def process(pid, label, unit, comm, exe):
    return {
        'pid': pid, 'ppid': 1, 'state': 'S',
        'uids': [33, 33, 33, 33], 'gids': [33, 33, 33, 33], 'groups': [33],
        'comm': comm, 'argv0': exe, 'cmdline_sha256': 'd' * 64, 'starttime': 10,
        'label': label, 'unit': unit, 'cgroup': '0::/system.slice/' + unit,
        'exe': exe, 'fds': [],
    }


def inventory(production: bool) -> dict:
    processes = [process(100, 'wpcaregrid-nginx (enforce)', 'nginx.service',
                         'nginx', '/usr/sbin/nginx')]
    units = {
        'nginx.service': {'present': True, 'pids': [100]},
        'wpcaregrid-production-php8.5-fpm.service': {
            'present': production, 'pids': [200] if production else []},
        'php8.5-fpm.service': {'present': False, 'pids': []},
    }
    if production:
        processes.append(process(200, 'wpcaregrid-php-fpm-production (enforce)',
                                 'wpcaregrid-production-php8.5-fpm.service',
                                 'php-fpm8.5', '/usr/sbin/php-fpm8.5'))
    return {
        'schema': 2, 'complete': True, 'reasons': [], 'incomplete_reasons': [],
        'matrix_sha256': hashlib.sha256(MATRIX_TEXT.encode()).hexdigest(),
        'boot_id': BOOT, 'collected_start_ns': 1, 'collected_end_ns': 2,
        'scans': 2, 'processes': processes, 'units': units,
        'production_surface': {'roots_present': True, 'complete': True,
                               'reasons': [], 'real_files': [],
                               'fixture_files': [x['path'] for x in MATRIX['fixtures']['files']]},
    }


class FakeHost(installer.RealHost):
    """Deterministic host boundary; real filesystem only for temp roots."""

    def __init__(self, *, euid=0, hostname='stg1.wpcaregrid.com',
                 machine_id='23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310',
                 boot=BOOT, fixtures_present=True, production=True,
                 inventory_override=None, inventory_by_label=None,
                 load_failure=None, load_fail_on=None, service_failure=None,
                 enable_failure=None, enable_persistent=True,
                 daemon_reload_failure=False,
                 restart_failure=None, fixture_left=False, app_kind='fixture',
                 app_sha='a' * 40, app_files=None, env_present=False,
                 env_mode=0o640, env_owner=(0, 33), write_fail_on=None, states=None,
                 cleanup_callback=None):
        self._euid = euid
        self._hostname = hostname
        self._machine_id = machine_id
        self._boot = boot
        self.fixtures_present = fixtures_present
        self.production = production
        self.inventory_override = inventory_override
        self.inventory_by_label = inventory_by_label or {}
        self.load_failure = load_failure
        self.load_fail_on = load_fail_on
        self.service_failure = service_failure
        self.enable_failure = enable_failure
        self.enable_persistent = enable_persistent
        self.daemon_reload_failure = daemon_reload_failure
        self.restart_failure = restart_failure
        self.fixture_left = fixture_left
        self.app = app_kind
        self.app_sha = app_sha
        if app_kind == 'release':
            self.app_dir = f'/var/www/wpcaregrid-production/releases/{app_sha}'
        elif app_kind == 'fixture':
            self.app_dir = '/var/www/wpcaregrid-production/releases/wpcg-fixture'
        else:
            self.app_dir = None
        self.app_files = set(app_files if app_files is not None
                             else installer.APP_REQUIRED_FILES)
        self.env_present = env_present
        self.env_mode = env_mode
        self.env_owner = env_owner
        self.write_fail_on = write_fail_on
        self.write_calls = 0
        self.cleanup_callback = cleanup_callback
        self.states = dict(states or {})
        self.active = {'nginx.service': True,
                       'wpcaregrid-production-php8.5-fpm.service': True}
        self.enabled = {'nginx.service': True,
                        'wpcaregrid-production-php8.5-fpm.service': False}
        self.loaded = []
        self.loaded_calls = []
        self.started = []
        self.stopped = []
        self.unloaded = []
        self.fixtures_removed = 0

    def _synthetic(self, path):
        name = str(path)
        if self.app_dir and name == str(installer.APP_CURRENT):
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777, st_uid=0,
                                   st_gid=0, st_nlink=1, st_size=0)
        if self.app_dir and name == self.app_dir:
            return SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=0,
                                   st_gid=0, st_nlink=2, st_size=0)
        if self.app_dir and name.startswith(self.app_dir + '/'):
            relative = name[len(self.app_dir) + 1:]
            if relative in self.app_files:
                return SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_uid=0,
                                       st_gid=0, st_nlink=1, st_size=1)
        if name == '/run/mysqld':
            return SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=105,
                                   st_gid=105, st_nlink=1, st_size=0)
        if name == '/run/mysqld/wpcaregrid-acceptance':
            return SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=0,
                                   st_gid=0, st_nlink=1, st_size=0)
        if name == str(installer.APP_ENV_FILE) and self.env_present:
            return SimpleNamespace(st_mode=stat.S_IFREG | self.env_mode,
                                   st_uid=self.env_owner[0], st_gid=self.env_owner[1],
                                   st_nlink=1, st_size=16)
        return None

    def lstat(self, path):
        synthetic = self._synthetic(path)
        if synthetic is not None:
            return synthetic
        info = os.lstat(path)
        return SimpleNamespace(st_mode=info.st_mode, st_uid=0, st_gid=0,
                               st_nlink=info.st_nlink, st_size=info.st_size,
                               st_ino=info.st_ino, st_dev=info.st_dev)

    def stat(self, path):
        synthetic = self._synthetic(path)
        if synthetic is not None:
            return synthetic
        info = os.stat(path)
        return SimpleNamespace(st_mode=info.st_mode, st_uid=0, st_gid=0,
                               st_nlink=info.st_nlink, st_size=info.st_size,
                               st_ino=info.st_ino, st_dev=info.st_dev)

    def readlink(self, path):
        if self.app_dir and str(path) == str(installer.APP_CURRENT):
            return self.app_dir
        return os.readlink(path)

    def write_new(self, path, data, mode):
        self.write_calls += 1
        if self.write_fail_on is not None and self.write_calls == self.write_fail_on:
            raise OSError('injected write failure')
        return super().write_new(path, data, mode)

    def euid(self):
        return self._euid

    def hostname(self):
        return self._hostname

    def machine_id_sha256(self):
        return self._machine_id

    def boot_id(self):
        return self._boot

    def require_rootonly_dir(self, path):
        if not os.path.isdir(path):
            raise installer.Hold('rootonly-dir')

    def require_rootonly_file(self, path, max_size=None):
        if not os.path.isfile(path):
            raise installer.Hold('rootonly-file')

    def loaded_profiles(self):
        self.loaded.append('read')
        return {f'{name} ({state})' for name, state in self.states.items()}

    def apparmor_load(self, path):
        name = Path(path).name
        self.loaded_calls.append(name)
        if self.load_failure:
            raise installer.Hold(self.load_failure)
        if self.load_fail_on == name:
            raise installer.Hold('apparmor-load')
        self.states[name] = 'enforce'

    def apparmor_unload(self, path):
        name = Path(path).name
        self.unloaded.append(name)
        self.states.pop(name, None)

    def systemctl(self, *args):
        if args[0] == 'daemon-reload':
            return SimpleNamespace(returncode=1 if self.daemon_reload_failure else 0,
                                   stdout=b'', stderr=b'')
        if args[0] == 'is-active':
            unit = args[-1]
            return SimpleNamespace(returncode=0 if self.active.get(unit) else 3,
                                   stdout=b'', stderr=b'')
        if args[0] == 'is-enabled':
            unit = args[-1]
            state = self.enabled.get(unit) and self.enable_persistent
            return SimpleNamespace(returncode=0 if state else 1,
                                   stdout=b'enabled\n' if state else b'disabled\n',
                                   stderr=b'')
        if args[0] == 'enable':
            unit = args[1]
            if self.enable_failure == unit:
                return SimpleNamespace(returncode=1, stdout=b'', stderr=b'')
            self.enabled[unit] = True
            return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')
        if args[0] == 'show':
            unit = args[1]
            profile = ('wpcaregrid-nginx' if unit == 'nginx.service'
                       else 'wpcaregrid-php-fpm-production')
            return SimpleNamespace(returncode=0, stdout=(profile + '\n').encode(),
                                   stderr=b'')
        if args[0] == 'restart':
            self.started.append(args[1])
            if self.restart_failure == args[1]:
                self.active[args[1]] = False
                return SimpleNamespace(returncode=1, stdout=b'', stderr=b'')
            self.active[args[1]] = self.service_failure != args[1]
            return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')
        if args[0] == 'stop':
            self.stopped.append(args[1])
            self.active[args[1]] = False
        return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')

    def collect_inventory(self, package, matrix_path, evidence, label):
        if label in self.inventory_by_label:
            return copy.deepcopy(self.inventory_by_label[label])
        if self.inventory_override is not None:
            return copy.deepcopy(self.inventory_override)
        return inventory(self.production if label != 'before' else False)

    def fixtures_status(self, package, matrix_path):
        expected = sorted(installer.fixture_set(MATRIX))
        return (1, expected) if self.fixtures_present else (0, [])

    def fixtures_remove(self, package, matrix_path):
        self.fixtures_removed += 1
        if self.fixture_left:
            return 1, {'removed': [], 'left': ['/var/lib/x']}
        self.fixtures_present = False
        if self.cleanup_callback is not None:
            self.cleanup_callback(self)
        return 0, {'removed': ['fixture'], 'left': []}


class InstallerTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='wpcg-activation-test-'))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.envelope = self.tmp / 'envelope'
        self.envelope.mkdir(mode=0o700)
        os.chmod(self.envelope, 0o700)
        self.route = self.envelope / 'route-closure.json'
        write_json(self.route, route_record())
        self.report = self.tmp / 'report.json'
        write_json(self.report, sample_report())
        self.root = self.tmp / 'root'

    def argv(self, *extra):
        return ['--package-dir', str(PKG), '--gate2-report', str(self.report),
                '--evidence-envelope', str(self.envelope),
                '--route-closure-evidence', str(self.route), *extra]

    def evidence_summary(self):
        return {
            'profiles': [{'profile': 'wpcaregrid-nginx', 'level': 'audit-coverage',
                          'missing_bindings': 2, 'captured_records': 3,
                          'unproven': 0, 'per_call_attribution': 'not_claimed'}],
            'audit_coverage_gap': True,
            'audit_attribution': 'not_claimed',
            'probe_rerun': False,
            'records_fabricated': False,
        }

    def run_main(self, host, *extra, summary=None, bundle_ok=True):
        patches = []
        if bundle_ok:
            patches.append(patch.object(installer, 'verify_bundle', return_value=PINS))
        if summary is not False:
            patches.append(patch.object(installer, 'validate_gate2_evidence',
                                        return_value=summary or self.evidence_summary()))
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        stream = io.StringIO()
        rc = installer.main(self.argv(*extra), host=host, stream=stream, target_root=self.root)
        return rc, stream.getvalue()

    @staticmethod
    def report_json(output):
        for line in output.splitlines():
            if line.startswith('__WPCG_ACTIVATION_REPORT__:'):
                return json.loads(line.split(':', 1)[1])
        raise AssertionError('no activation report line')

    def assert_refused(self, host, code, *extra, summary=None):
        rc, output = self.run_main(host, *extra, summary=summary)
        self.assertEqual(rc, 1, output)
        body = self.report_json(output)
        self.assertEqual(body['status'], 'REFUSED')
        self.assertEqual(body['failure_code'], code)
        self.assertNotIn('DEPLOY_ACTIVATED', output)
        for label in installer.FORBIDDEN_TEXT:
            self.assertNotIn(label, json.dumps(body))
        return body


class SuccessShapeTests(InstallerTestCase):
    def test_success_is_activation_only_and_never_gate_pass(self):
        host = FakeHost()
        rc, output = self.run_main(host)
        self.assertEqual(rc, 0, output)
        body = self.report_json(output)
        self.assertEqual(body['status'], 'DEPLOY_ACTIVATED')
        self.assertEqual(body['rc'], 0)
        self.assertTrue(body['activation_only'])
        self.assertTrue(body['not_gate2_pass'])
        self.assertEqual(body['gate2']['gate_result'], 'HOLD')
        self.assertTrue(body['gate2']['audit_coverage_gap'])
        self.assertEqual(body['gate2']['audit_attribution'], 'not_claimed')
        self.assertFalse(body['gate2']['probe_rerun'])
        self.assertFalse(body['gate2']['records_fabricated'])
        self.assertEqual(body['assurance']['gate2_pass'], False)
        self.assertEqual(body['assurance']['level'], 'activation-only-lower-assurance')
        self.assertNotIn('overall_pass', body)
        text = json.dumps(body, sort_keys=True)
        for label in installer.FORBIDDEN_TEXT:
            self.assertNotIn(label, text)
        self.assertNotRegex(text, r'"(?:gate_result|status)"\s*:\s*"PASS')
        self.assertTrue(output.rstrip().endswith('DEPLOY_ACTIVATED'))
        self.assertIn('activation-receipt.json',
                      [p.name for p in Path(body['evidence_path']).iterdir()])
        self.assertEqual(body['application']['installed'], False)
        self.assertEqual(body['application']['present'], False)
        self.assertEqual(body['application']['fixture'], True)
        self.assertEqual(body['application']['state'], 'fixture-only')
        self.assertEqual(body['application']['content_read'], False)
        self.assertEqual(body['application']['config']['state'], 'not-yet-provisioned')
        self.assertEqual(body['application']['config']['content_read'], False)
        self.assertEqual(body['mode'], 'activation')
        self.assertEqual(body['activation_stage'], 'pre-release-confinement')
        self.assertIn('application', body['scope']['does_not_install'])
        self.assertTrue(body['services']['started'] or body['services']['restarted'])
        self.assertIn('service-enable', [r['action'] for r in body['repairs']])
        self.assertIsNotNone(body['post_cleanup'])
        self.assertEqual(body['post_cleanup']['profiles_enforced'], list(installer.PROFILES))

    def test_already_enforced_profiles_are_reloaded_from_pinned_bytes(self):
        host = FakeHost(states={name: 'enforce' for name in installer.PROFILES})
        rc, output = self.run_main(host)
        self.assertEqual(rc, 0, output)
        body = self.report_json(output)
        self.assertEqual(host.loaded_calls, list(installer.PROFILES))
        reloads = [r for r in body['repairs'] if r['action'] == 'profile-reload']
        self.assertEqual({r['path'] for r in reloads},
                         {f'/etc/apparmor.d/{name}' for name in installer.PROFILES})
        self.assertEqual(body['profiles']['newly_loaded'], [])

    def test_production_fpm_is_enabled_and_persistent(self):
        host = FakeHost()
        rc, output = self.run_main(host)
        self.assertEqual(rc, 0, output)
        body = self.report_json(output)
        self.assertTrue(host.enabled['wpcaregrid-production-php8.5-fpm.service'])
        self.assertEqual(body['post_cleanup']['services']['production']['enabled'], True)

    def test_success_receipt_revalidates_itself(self):
        host = FakeHost()
        rc, output = self.run_main(host)
        body = self.report_json(output)
        installer.assert_no_gate_pass(body)  # must not raise
        with self.assertRaises(installer.Hold):
            installer.assert_no_gate_pass({**body, 'overall_pass': True})
        with self.assertRaises(installer.Hold):
            installer.assert_no_gate_pass({**body, 'status': 'PASS'})

    def activate_once(self):
        host = FakeHost()
        rc, output = self.run_main(host)
        self.assertEqual(rc, 0, output)
        host.fixtures_present = False
        host.states = {name: 'enforce' for name in installer.PROFILES}
        host.active = {'nginx.service': True,
                       'wpcaregrid-production-php8.5-fpm.service': True}
        return host

    def test_post_activation_rerun_is_refused_as_already_activated(self):
        host = self.activate_once()
        body = self.assert_refused(host, 'already-activated')
        self.assertEqual(host.fixtures_removed, 1)
        self.assertTrue(body['mutations'] == {'files': False, 'profiles': [],
                                              'services': [], 'rollback': 'none'})

    def test_verify_only_rechecks_without_mutating(self):
        host = self.activate_once()
        rc, output = self.run_main(host, '--verify-only')
        self.assertEqual(rc, 0, output)
        body = self.report_json(output)
        self.assertEqual(body['mode'], 'post')
        self.assertEqual(body['operation'], 'verify-only')
        self.assertEqual(body['application_observation_stage'],
                         'post-activation-verification')
        self.assertEqual(body['status'], 'DEPLOY_ACTIVATED')
        self.assertEqual(host.fixtures_removed, 1)
        self.assertEqual(host.started.count('nginx.service'), 1)
        self.assertEqual(body['application']['installed'], False)
        self.assertIsNotNone(body['post_cleanup'])

    def test_verify_only_with_fixtures_refuses_without_activation(self):
        host = FakeHost()
        body = self.assert_refused(host, 'verify-only-requires-post', '--verify-only')
        self.assertEqual(body['mutations'], {'files': False, 'profiles': [],
                                             'services': [], 'rollback': 'none'})
        self.assertEqual(host.fixtures_removed, 0)
        self.assertEqual(host.loaded_calls, [])
        self.assertEqual(host.started, [])
        self.assertFalse(host.enabled['wpcaregrid-production-php8.5-fpm.service'])
        self.assertFalse((self.root / 'etc').exists())

    def post_activation_host(self, **kwargs):
        host = FakeHost(fixtures_present=False, **kwargs)
        host.states = {name: 'enforce' for name in installer.PROFILES}
        host.enabled['wpcaregrid-production-php8.5-fpm.service'] = True
        self.root.mkdir(exist_ok=True)
        installer.install_installed_files(
            host, PKG, json.loads((PKG / 'binding.json').read_text()), self.root, [])
        return host

    def test_verify_only_accepts_absent_env_before_stage7(self):
        host = self.post_activation_host(app_kind='fixture', env_present=False)
        rc, output = self.run_main(host, '--verify-only')
        self.assertEqual(rc, 0, output)
        body = self.report_json(output)
        self.assertEqual(body['application']['config']['state'], 'not-yet-provisioned')

    def test_verify_only_accepts_canonical_root33_0640_env(self):
        host = self.post_activation_host(app_kind='release', env_present=True,
                                         env_mode=0o640, env_owner=(0, 33))
        rc, output = self.run_main(host, '--verify-only')
        self.assertEqual(rc, 0, output)
        body = self.report_json(output)
        self.assertTrue(body['application']['present'])
        self.assertFalse(body['application']['installed'])
        self.assertEqual(body['application']['config']['state'], 'provisioned')
        self.assertEqual(body['application']['config']['mode'], '0640')
        self.assertEqual(body['application']['config']['content_read'], False)

    def test_verify_only_rejects_noncanonical_env(self):
        host = self.post_activation_host(app_kind='release', env_present=True,
                                         env_mode=0o600, env_owner=(0, 0))
        self.assert_refused(host, 'app-env-metadata', '--verify-only')

    def test_verify_only_rejects_incomplete_release(self):
        host = self.post_activation_host(
            app_kind='release',
            app_files={'artisan', 'public/index.php', 'vendor/autoload.php'})
        self.assert_refused(host, 'app-release-incomplete', '--verify-only')

    def test_post_activation_mode_drift_is_not_repaired(self):
        host = self.activate_once()
        target = installer.real_target(self.root, '/etc/apparmor.d/wpcaregrid-nginx')
        os.chmod(target, 0o600)
        self.assert_refused(host, 'installed-file-metadata', '--verify-only')
        self.assertEqual(installer.stat.S_IMODE(os.lstat(target).st_mode), 0o600)

    def test_post_activation_content_drift_is_not_overwritten(self):
        host = self.activate_once()
        target = installer.real_target(self.root, '/etc/apparmor.d/wpcaregrid-nginx')
        target.write_bytes(b'operator change')
        self.assert_refused(host, 'installed-file-content', '--verify-only')
        self.assertEqual(target.read_bytes(), b'operator change')


class HardStopTests(InstallerTestCase):
    def test_unknown_current_target_is_not_classified_as_fixture(self):
        host = FakeHost()
        host.readlink = lambda path: '/var/www/wpcaregrid-production/releases/not-a-release-sha'
        with self.assertRaises(installer.Hold) as caught:
            installer.inspect_application(host, installer.APP_CURRENT,
                                          installer.APP_ENV_FILE, 'post')
        self.assertEqual(caught.exception.code, 'app-release-missing')

    def test_not_root(self):
        self.assert_refused(FakeHost(euid=1000), 'not-root')

    def test_fixture_only_pre_release_window_is_the_supported_activation_state(self):
        host = FakeHost(app_kind='fixture')
        rc, output = self.run_main(host)
        self.assertEqual(rc, 0, output)
        body = self.report_json(output)
        self.assertFalse(body['application']['present'])
        self.assertTrue(body['application']['fixture'])
        self.assertFalse(body['application']['installed'])

    def test_real_application_release_before_activation_is_stage4_violation(self):
        self.assert_refused(FakeHost(app_kind='release'),
                            'real-production-app-before-activation')

    def test_real_production_file_before_fixture_removal_is_stage4_violation(self):
        bad = inventory(False)
        bad['production_surface']['real_files'] = [
            '/var/www/wpcaregrid-production/releases/' + 'a' * 40 + '/artisan']
        self.assert_refused(FakeHost(inventory_override=bad), 'production-surface')

    def test_fixture_env_with_wrong_contract_is_refused(self):
        self.assert_refused(FakeHost(env_present=True, env_mode=0o600,
                                     env_owner=(0, 0)),
                            'production-config-before-stage7')

    def test_fixture_env_with_canonical_contract_is_fixture_only(self):
        host = FakeHost(env_present=True, env_mode=0o640, env_owner=(0, 33))
        rc, output = self.run_main(host)
        self.assertEqual(rc, 0, output)
        body = self.report_json(output)
        self.assertEqual(body['application']['config']['state'], 'fixture-only')
        self.assertEqual(body['application']['config']['content_read'], False)

    def test_post_activation_app_sha_pin_must_match(self):
        host = FakeHost(fixtures_present=False, app_kind='release')
        host.states = {name: 'enforce' for name in installer.PROFILES}
        self.root.mkdir(exist_ok=True)
        installer.install_installed_files(
            host, PKG, json.loads((PKG / 'binding.json').read_text()), self.root, [])
        self.assert_refused(host, 'app-release-sha', '--verify-only',
                            '--app-release-sha', 'b' * 40)

    def test_daemon_reload_failure_is_recorded(self):
        body = self.assert_refused(FakeHost(daemon_reload_failure=True),
                                   'daemon-reload')
        self.assertIn('daemon-reload', body['mutations']['services_failed'])

    def test_service_enable_failure_is_recorded(self):
        body = self.assert_refused(
            FakeHost(enable_failure='wpcaregrid-production-php8.5-fpm.service'),
            'service-enable')
        self.assertIn('wpcaregrid-production-php8.5-fpm.service',
                      body['mutations']['services_failed'])

    def test_service_enable_must_be_persistent(self):
        self.assert_refused(FakeHost(enable_persistent=False), 'service-not-enabled')

    def test_post_cleanup_inventory_is_rechecked_before_success(self):
        bad = inventory(True)
        bad['complete'] = False
        host = FakeHost(inventory_by_label={'post-cleanup': bad})
        body = self.assert_refused(host, 'inventory-incomplete')
        self.assertTrue(body['cleanup']['attempted'])
        self.assertFalse(body['cleanup']['verified'])
        self.assertEqual(host.fixtures_removed, 1)

    def test_partial_file_install_refuses_without_partial_files(self):
        body = self.assert_refused(FakeHost(write_fail_on=2), 'installed-file-write')
        self.assertEqual(body['mutations']['rollback'], 'files')
        self.assertTrue(body['mutations']['files'])

    def test_post_cleanup_service_is_rechecked_before_success(self):
        def stop_after_cleanup(host):
            host.active['wpcaregrid-production-php8.5-fpm.service'] = False
        body = self.assert_refused(FakeHost(cleanup_callback=stop_after_cleanup),
                                   'service-not-active')
        self.assertTrue(body['cleanup']['fixtures_removed'])
        self.assertFalse(body['cleanup']['verified'])

    def test_post_cleanup_profile_enforce_state_is_rechecked(self):
        def complain_after_cleanup(host):
            host.states['wpcaregrid-nginx'] = 'complain'
        body = self.assert_refused(FakeHost(cleanup_callback=complain_after_cleanup),
                                   'profile-not-enforced')
        self.assertTrue(body['cleanup']['fixtures_removed'])
        self.assertFalse(body['cleanup']['verified'])

    def test_host_identity(self):
        self.assert_refused(FakeHost(hostname='other.example'), 'host-identity')

    def test_machine_id_pin(self):
        self.assert_refused(FakeHost(machine_id='0' * 64), 'machine-id-pin')

    def test_report_must_be_hold(self):
        write_json(self.report, sample_report(overall_pass=True, gate_result='PASS',
                                              rc=0, failure_code='none'))
        self.assert_refused(FakeHost(), 'gate2-report')

    def test_report_must_carry_audit_coverage(self):
        write_json(self.report, sample_report(failure_code='verifier'))
        self.assert_refused(FakeHost(), 'gate2-report')

    def test_waiver_report_is_refused(self):
        report = sample_report(owner_nginx_waiver=True,
                               waived_profiles=['wpcaregrid-nginx'])
        write_json(self.report, report)
        self.assert_refused(FakeHost(), 'gate2-report')

    def test_hard_evidence_failure(self):
        with patch.object(installer, 'verify_bundle', return_value=PINS), \
             patch.object(installer, 'validate_gate2_evidence',
                          side_effect=installer.Hold('gate2-hard-failure')):
            stream = io.StringIO()
            rc = installer.main(self.argv(), host=FakeHost(), stream=stream,
                                target_root=self.root)
        self.assertEqual(rc, 1)
        body = self.report_json(stream.getvalue())
        self.assertEqual(body['failure_code'], 'gate2-hard-failure')

    def test_capture_loss_is_a_hard_stop(self):
        meta = {'complete': True, 'summary': {
            'line_count': 1, 'journal_record_count': 1, 'malformed_line_count': 0,
            'missing_field_count': 0, 'foreign_boot_count': 0,
            'denied_record_count': 1, 'probe_profile_record_count': 1,
            'loss_marker_count': 1}}
        self.assertEqual(installer.audit_meta_problems(meta),
                         ['audit-capture-loss'])

    def test_foreign_boot_and_malformed_capture_are_hard_stops(self):
        meta = {'complete': True, 'summary': {
            'line_count': 1, 'journal_record_count': 1, 'malformed_line_count': 1,
            'missing_field_count': 0, 'foreign_boot_count': 0,
            'denied_record_count': 1, 'probe_profile_record_count': 1,
            'loss_marker_count': 0}}
        self.assertEqual(installer.audit_meta_problems(meta),
                         ['audit-capture-malformed'])
        meta['summary']['malformed_line_count'] = 0
        meta['summary']['foreign_boot_count'] = 1
        self.assertEqual(installer.audit_meta_problems(meta),
                         ['audit-capture-foreign-boot'])

    def test_inventory_incomplete(self):
        bad = inventory(False)
        bad['complete'] = False
        self.assert_refused(FakeHost(inventory_override=bad), 'inventory-incomplete')

    def test_inventory_identity_failure(self):
        bad = inventory(False)
        bad['processes'][0]['label'] = 'unconfined'
        self.assert_refused(FakeHost(inventory_override=bad), 'inventory-identity')

    def test_production_surface_must_be_empty(self):
        bad = inventory(False)
        bad['production_surface']['real_files'] = [
            '/var/lib/wpcaregrid-deploy/production/inbox/evil']
        self.assert_refused(FakeHost(inventory_override=bad), 'production-surface')

    def test_fixtures_must_be_exact(self):
        host = FakeHost()
        host.fixtures_status = lambda *args: (1, ['/var/lib/wpcaregrid-deploy/production/shared/.env'])
        self.assert_refused(host, 'fixtures-before')

    def test_route_closure_must_hold(self):
        write_json(self.route, route_record(route_closed=False))
        self.assert_refused(FakeHost(), 'route-closure')

    def test_profile_load_failure(self):
        self.assert_refused(FakeHost(load_failure='apparmor-load'), 'apparmor-load')

    def test_service_restart_failure_is_recorded(self):
        body = self.assert_refused(
            FakeHost(restart_failure='wpcaregrid-production-php8.5-fpm.service'),
            'service-restart')
        self.assertEqual(body['mutations']['services_failed'],
                         ['wpcaregrid-production-php8.5-fpm.service'])
        self.assertEqual(body['mutations']['services'],
                         ['wpcaregrid-production-php8.5-fpm.service'])

    def test_service_stays_inactive_after_restart(self):
        self.assert_refused(
            FakeHost(service_failure='wpcaregrid-production-php8.5-fpm.service'),
            'service-not-active')

    def test_fixture_socket_present_is_a_cleanup_failure(self):
        class SocketHost(FakeHost):
            def lstat(self, path):
                if str(path).endswith('canary.sock'):
                    return SimpleNamespace(st_mode=stat.S_IFSOCK | 0o600, st_uid=0,
                                           st_gid=0, st_nlink=1, st_size=0)
                return super().lstat(path)

        host = SocketHost(fixtures_present=False)
        with self.assertRaises(installer.Hold) as caught:
            installer.validate_fixtures_after(host, PKG, PKG / 'acceptance/matrix.json',
                                              MATRIX)
        self.assertEqual(caught.exception.code, 'sibling-socket-present')

    def test_fixture_cleanup_left_files(self):
        self.assert_refused(FakeHost(fixture_left=True), 'fixture-cleanup')

    def test_installed_content_drift_is_never_overwritten(self):
        binding = json.loads((PKG / 'binding.json').read_text())
        target = installer.real_target(self.root, '/etc/apparmor.d/wpcaregrid-nginx')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b'changed-by-operator')
        os.chmod(target, 0o644)
        self.assert_refused(FakeHost(), 'installed-file-content')
        self.assertEqual(target.read_bytes(), b'changed-by-operator')

    def test_failure_before_cleanup_keeps_fixtures_and_rolls_back_files(self):
        host = FakeHost(load_failure='apparmor-load')
        body = self.assert_refused(host, 'apparmor-load')
        self.assertFalse(body['cleanup']['attempted'])
        self.assertTrue(host.fixtures_present)
        self.assertEqual(host.fixtures_removed, 0)
        target = installer.real_target(self.root, '/etc/apparmor.d/wpcaregrid-nginx')
        self.assertFalse(target.exists())

    def test_cleanup_failure_is_not_reported_as_activated(self):
        host = FakeHost(fixture_left=True)
        body = self.assert_refused(host, 'fixture-cleanup')
        self.assertTrue(body['cleanup']['attempted'])
        self.assertFalse(body['cleanup']['verified'])
        self.assertEqual(host.fixtures_removed, 1)


class RepairAndRollbackTests(InstallerTestCase):
    def test_mode_only_repair_is_logged_and_idempotent(self):
        binding = json.loads((PKG / 'binding.json').read_text())
        target = installer.real_target(self.root, '/etc/apparmor.d/wpcaregrid-nginx')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((PKG / binding['installed_files']['/etc/apparmor.d/wpcaregrid-nginx']).read_bytes())
        os.chmod(target, 0o600)
        host = FakeHost()
        repairs = []
        installer.install_installed_files(host, PKG, binding, self.root, repairs)
        self.assertEqual(installer.stat.S_IMODE(os.lstat(target).st_mode), 0o644)
        self.assertIn('mode', [r['action'] for r in repairs])
        repairs2 = []
        installer.install_installed_files(host, PKG, binding, self.root, repairs2)
        self.assertEqual(repairs2, [])

    def test_transaction_rollback_restores_created_and_mode_changed_files(self):
        binding = json.loads((PKG / 'binding.json').read_text())
        existing = installer.real_target(self.root, '/etc/apparmor.d/wpcaregrid-nginx')
        existing.parent.mkdir(parents=True, exist_ok=True)
        existing.write_bytes((PKG / binding['installed_files']['/etc/apparmor.d/wpcaregrid-nginx']).read_bytes())
        os.chmod(existing, 0o600)
        created = installer.real_target(self.root, '/etc/systemd/system/test-transaction.conf')
        repairs = []
        tx = installer.InstallTransaction(FakeHost(), self.root, repairs)
        tx.install(existing, existing.read_bytes(), 0o644)
        tx.install(created, b'new', 0o644)
        self.assertEqual(stat.S_IMODE(os.lstat(existing).st_mode), 0o644)
        self.assertTrue(created.exists())
        tx.rollback()
        self.assertFalse(created.exists())
        self.assertEqual(stat.S_IMODE(os.lstat(existing).st_mode), 0o600)

    def test_symlink_target_is_refused(self):
        binding = json.loads((PKG / 'binding.json').read_text())
        target = installer.real_target(self.root, '/etc/apparmor.d/wpcaregrid-nginx')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to('/tmp/not-a-profile')
        host = FakeHost()
        with self.assertRaises(installer.Hold) as caught:
            installer.preflight_installed_files(host, PKG, binding, self.root)
        self.assertEqual(caught.exception.code, 'installed-file-metadata')

    def test_partial_file_install_rolls_back_created_files(self):
        binding = json.loads((PKG / 'binding.json').read_text())
        host = FakeHost(write_fail_on=2)
        with self.assertRaises(installer.Hold) as caught:
            installer.install_installed_files(host, PKG, binding, self.root, [])
        self.assertEqual(caught.exception.code, 'installed-file-write')
        first = installer.real_target(
            self.root, sorted(binding['installed_files'])[0])
        self.assertFalse(first.exists())

    def test_partial_profile_load_unloads_newly_loaded_profiles(self):
        host = FakeHost(load_fail_on='wpcaregrid-php-fpm-production')
        body = self.assert_refused(host, 'apparmor-load')
        self.assertIn('apparmor-load', body['failure_code'])
        self.assertIn('wpcaregrid-nginx', host.unloaded)
        target = installer.real_target(self.root, '/etc/apparmor.d/wpcaregrid-nginx')
        self.assertFalse(target.exists())


class PinIntegrityTests(unittest.TestCase):
    def test_bundle_manifest_matches_pins(self):
        self.assertEqual(installer.bundle_problems(ART, require_owner=False), [])
        pins = installer.verify_bundle(ART, require_owner=False)
        self.assertEqual(pins['package_tree'], pins['package_tree'])
        self.assertEqual(pins['activation_status'], 'DEPLOY_ACTIVATED')

    def test_bundle_rejects_extra_or_changed_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / 'bundle'
            shutil.copytree(ART, copy)
            (copy / 'extra.txt').write_text('x')
            self.assertIn('bundle-file-set', installer.bundle_problems(copy, False))
            (copy / 'extra.txt').unlink()
            (copy / 'PINS.json').write_text('{}')
            self.assertTrue(installer.bundle_problems(copy, False))

    def test_package_pins_match_runner_and_immutable_hashes(self):
        pins = json.loads((RUNNER / 'PINNED_INPUTS.json').read_text())
        self.assertEqual(PINS['package_tree'], pins['acceptance_package_tree'])
        self.assertEqual(PINS['package_sha256sums'], pins['package_sha256sums'])
        self.assertEqual(PINS['binding_json'], pins['binding_json'])
        self.assertEqual(hashlib.sha256((PKG / 'SHA256SUMS').read_bytes()).hexdigest(),
                         PINS['package_sha256sums'])

    def test_package_problems_clean_for_pinned_tree(self):
        host = FakeHost()
        self.assertEqual(installer.package_problems(PKG, PINS, host), [])

    def test_package_content_change_breaks_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / 'pkg'
            shutil.copytree(PKG, copy)
            path = copy / 'acceptance/matrix.json'
            path.write_bytes(path.read_bytes() + b'\n')
            self.assertIn('package-file-hash',
                          installer.package_problems(copy, PINS, FakeHost()))

    def test_previous_runner_pins_are_untouched(self):
        expected = {
            'acceptance-post.py': '3cd4be89abab61d45df2995375036ad88d51f652b45809ee904104dfcb42b105',
            'one_shot_bridge.py': '61811e7804500e33e277ad33fed9c32523b02e36f2069074cde8cf9856d50585',
        }
        prev = ROOT / 'deploy/php-fpm-confinement/orchestrators/1.0.22-post-io-v1'
        for name, digest in expected.items():
            self.assertEqual(hashlib.sha256((prev / name).read_bytes()).hexdigest(), digest)


class VerdictAndReportTests(unittest.TestCase):
    def verdict(self, failures=(), gap=(), aggregate=None, missing=(), unproven=()):
        return SimpleNamespace(failures=list(failures), audit_gap_lines=set(gap),
                               aggregate=aggregate, missing_bindings=list(missing),
                               unproven=list(unproven))

    def test_strict_evidence_is_not_called_pass(self):
        result = installer.classify_verdict(self.verdict())
        self.assertEqual(result['level'], 'strict-evidence')
        self.assertEqual(result['per_call_attribution'], 'verifier-consistent')

    def test_audit_gap_is_lower_assurance_and_not_attribution(self):
        line = 'FAIL x: refused by errno but no AppArmor DENIED record binds to this call'
        result = installer.classify_verdict(self.verdict(
            failures=[line], gap=[line],
            aggregate={'cause': 'audit-coverage', 'missing': 2, 'captured': 3},
            missing=['x:y']))
        self.assertEqual(result['level'], 'audit-coverage')
        self.assertEqual(result['missing_bindings'], 1)
        self.assertEqual(result['per_call_attribution'], 'not_claimed')

    def test_any_non_gap_failure_is_hard(self):
        line = 'FAIL x: refused by errno but no AppArmor DENIED record binds to this call'
        with self.assertRaises(installer.Hold) as caught:
            installer.classify_verdict(self.verdict(
                failures=[line, 'FAIL inventory: incomplete'],
                gap=[line], aggregate={'cause': 'audit-coverage'}))
        self.assertEqual(caught.exception.code, 'gate2-hard-failure')

    def test_unknown_aggregate_is_hard(self):
        with self.assertRaises(installer.Hold):
            installer.classify_verdict(self.verdict(
                failures=['FAIL x'], gap=['FAIL x'],
                aggregate={'cause': 'something-else'}))

    def test_unproven_optional_is_lower(self):
        result = installer.classify_verdict(self.verdict(unproven=['x']))
        self.assertEqual(result['level'], 'unproven-optional')

    def test_required_deny_that_was_allowed_is_hard(self):
        with self.assertRaises(installer.Hold) as caught:
            installer.classify_verdict(self.verdict(
                failures=['FAIL production-env: confined access not refused (errno 0)']))
        self.assertEqual(caught.exception.code, 'gate2-hard-failure')

    def test_unexpected_denial_on_allowed_target_is_hard(self):
        with self.assertRaises(installer.Hold):
            installer.classify_verdict(self.verdict(
                failures=['FAIL public-production: allowed access failed (baseline=0 confined=13)']))

    def test_gate_pass_shapes_are_refused(self):
        for label in ('PASS', 'PASS_WITH_OWNER_NGINX_WAIVER'):
            report = sample_report(gate_result=label, overall_pass=True, rc=0,
                                   failure_code='none')
            self.assertTrue(installer.gate2_report_problems(report))

    def test_report_problems_valid_and_mutated(self):
        self.assertEqual(installer.gate2_report_problems(sample_report()), [])
        self.assertIn('report-not-hold',
                      installer.gate2_report_problems(sample_report(overall_pass=True)))
        self.assertIn('report-waiver',
                      installer.gate2_report_problems(sample_report(owner_nginx_waiver=True)))
        self.assertIn('report-not-audit-coverage',
                      installer.gate2_report_problems(sample_report(
                          failure_code='verifier', profile_results=[{
                              **sample_report()['profile_results'][0],
                              'failure_code': 'verifier'}])))
        report = sample_report()
        report['exception_phase'] = 'EVIDENCE-CONSISTENT'
        self.assertIn('report-forbidden-label',
                      installer.gate2_report_problems(report))

    def test_route_problems(self):
        self.assertEqual(installer.route_problems(route_record()), [])
        self.assertIn('route-values',
                      installer.route_problems(route_record(route_closed=False)))
        self.assertIn('route-schema',
                      installer.route_problems({'schema': 2}))


class EvidenceValidationTests(InstallerTestCase):
    def make_evidence(self, meta=None, profile='wpcaregrid-nginx'):
        evidence = self.tmp / 'evidence'
        evidence.mkdir(mode=0o700, exist_ok=True)
        stem = profile
        for suffix in ('baseline', 'confined'):
            write_json(evidence / f'{stem}-{suffix}.json',
                       {'boot_id': BOOT, 'label': 'x', 'schema': 2})
        for suffix in ('inventory-before', 'inventory-after'):
            write_json(evidence / f'{stem}-{suffix}.json', {})
        write_json(evidence / f'{stem}-audit-meta.json', meta or {
            'complete': True,
            'summary': {'line_count': 1, 'journal_record_count': 1,
                        'malformed_line_count': 0, 'missing_field_count': 0,
                        'foreign_boot_count': 0, 'denied_record_count': 1,
                        'probe_profile_record_count': 1, 'loss_marker_count': 0}})
        (evidence / f'{stem}-audit.jsonl').write_text('{}\n')
        for suffix in ('stdout', 'stderr'):
            (evidence / f'{stem}-verifier.{suffix}').write_text('')
        return evidence

    @staticmethod
    def fake_verifier(verdict):
        class FakeVerifier:
            @staticmethod
            def verify(*args, **kwargs):
                return verdict
        return FakeVerifier()

    def test_evidence_audit_gap_is_lower_assurance_not_a_pass(self):
        evidence = self.make_evidence()
        report = sample_report(evidence_path=str(evidence))
        line = 'FAIL x: refused by errno but no AppArmor DENIED record binds to this call'
        verdict = SimpleNamespace(
            failures=[line], audit_gap_lines={line},
            aggregate={'cause': 'audit-coverage', 'missing': 1, 'captured': 1},
            missing_bindings=['x'], unproven=[])
        result = installer.validate_gate2_evidence(
            FakeHost(), report, PKG, MATRIX, MATRIX_TEXT,
            self.fake_verifier(verdict))
        self.assertTrue(result['audit_coverage_gap'])
        self.assertEqual(result['profiles'][0]['level'], 'audit-coverage')
        self.assertEqual(result['audit_attribution'], 'not_claimed')

    def test_audit_coverage_report_must_match_recomputed_evidence(self):
        evidence = self.make_evidence()
        report = sample_report(evidence_path=str(evidence))
        verdict = SimpleNamespace(
            failures=[], audit_gap_lines=set(), aggregate=None,
            missing_bindings=[], unproven=[])
        with self.assertRaises(installer.Hold) as caught:
            installer.validate_gate2_evidence(
                FakeHost(), report, PKG, MATRIX, MATRIX_TEXT,
                self.fake_verifier(verdict))
        self.assertEqual(caught.exception.code, 'gate2-report-evidence-mismatch')

    def test_each_profile_report_classification_must_match_evidence(self):
        evidence = self.make_evidence()
        self.make_evidence(profile='wpcaregrid-php-fpm-production')
        report = sample_report(evidence_path=str(evidence))
        second = {**report['profile_results'][0],
                  'profile': 'wpcaregrid-php-fpm-production'}
        report['profile_results'].append(second)
        gap_line = 'FAIL x: refused by errno but no AppArmor DENIED record binds to this call'
        gap_verdict = SimpleNamespace(
            failures=[gap_line], audit_gap_lines={gap_line},
            aggregate={'cause': 'audit-coverage', 'missing': 1, 'captured': 1},
            missing_bindings=['x'], unproven=[])
        strict_verdict = SimpleNamespace(
            failures=[], audit_gap_lines=set(), aggregate=None,
            missing_bindings=[], unproven=[])

        class SequenceVerifier:
            verdicts = [gap_verdict, strict_verdict]

            @classmethod
            def verify(cls, *args, **kwargs):
                return cls.verdicts.pop(0)

        with self.assertRaises(installer.Hold) as caught:
            installer.validate_gate2_evidence(
                FakeHost(), report, PKG, MATRIX, MATRIX_TEXT, SequenceVerifier)
        self.assertEqual(caught.exception.code, 'gate2-report-evidence-mismatch')

    def test_evidence_hard_failure_is_a_stop(self):
        evidence = self.make_evidence()
        report = sample_report(evidence_path=str(evidence))
        verdict = SimpleNamespace(
            failures=['FAIL production-env: confined access not refused (errno 0)'],
            audit_gap_lines=set(), aggregate=None, missing_bindings=[], unproven=[])
        with self.assertRaises(installer.Hold) as caught:
            installer.validate_gate2_evidence(
                FakeHost(), report, PKG, MATRIX, MATRIX_TEXT,
                self.fake_verifier(verdict))
        self.assertEqual(caught.exception.code, 'gate2-hard-failure')

    def test_evidence_capture_loss_stops_before_verifier(self):
        meta = {
            'complete': True,
            'summary': {'line_count': 1, 'journal_record_count': 1,
                        'malformed_line_count': 0, 'missing_field_count': 0,
                        'foreign_boot_count': 0, 'denied_record_count': 1,
                        'probe_profile_record_count': 1, 'loss_marker_count': 2}}
        evidence = self.make_evidence(meta=meta)
        report = sample_report(evidence_path=str(evidence))
        with self.assertRaises(installer.Hold) as caught:
            installer.validate_gate2_evidence(
                FakeHost(), report, PKG, MATRIX, MATRIX_TEXT,
                self.fake_verifier(SimpleNamespace(failures=[], audit_gap_lines=set(),
                                                   aggregate=None, missing_bindings=[],
                                                   unproven=[])))
        self.assertEqual(caught.exception.code, 'audit-capture-loss')


if __name__ == '__main__':
    unittest.main(verbosity=2)
