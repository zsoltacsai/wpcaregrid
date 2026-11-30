#!/usr/bin/python3
"""Activation-only installer for the pinned WP CareGrid production confinement stack.

This is NOT the Gate 2 acceptance runner and it never produces a Gate 2 PASS. It exists
only as the Owner-approved fallback after an audit-coverage HOLD: it installs the exact
pinned 1.0.24 bytes, attaches the pinned AppArmor profiles in enforce mode, brings the
production and Nginx services up, proves the same-UID peer mapping, removes the acceptance
fixtures, and records a single success outcome:

    DEPLOY_ACTIVATED

The audit-coverage gap is carried into the receipt as lower assurance. This installer does
not claim per-call AppArmor attribution, does not re-run acceptance probes, and does not
fabricate or retry audit records. A hard failure is `REFUSED`, never a relaxed PASS.

Inputs are the commit-pinned 1.0.24 package, the preserved Gate 2 post report and its
evidence directory, and the Owner route-closure attestation. Repairs are limited to exact
pinned bytes/modes and are evidence-logged; content drift is never overwritten. Initial
activation is one-shot. After activation, ``--verify-only`` performs a read-only check of
the managed state; application repairs and releases use the separately authorized
production release controller.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import secrets
import stat
import subprocess
import sys
import time

sys.dont_write_bytecode = True

ARTIFACT = 'wpcg-production-activation-installer'
VERSION = '1.0.2'
SCHEMA = 1
STATUS_ACTIVATED = 'DEPLOY_ACTIVATED'
STATUS_REFUSED = 'REFUSED'
ACTIVATION_ONLY_NOTE = ('activation only; this receipt is not a Gate 2 acceptance result '
                        'and must never be reported as one')
FORBIDDEN_TEXT = ('EVIDENCE-CONSISTENT', 'PASS_RELAXED_AUDIT',
                  'PASS_WITH_OWNER_NGINX_WAIVER')
PROFILES = ('wpcaregrid-nginx', 'wpcaregrid-php-fpm-production',
            'wpcaregrid-php-cli-production-build', 'wpcaregrid-php-cli-production-deploy')
SERVICE_UNITS = (('production', 'wpcaregrid-production-php8.5-fpm.service'),
                 ('nginx', 'nginx.service'))
FIXTURE_COUNT = 21
PACKAGE_FILE_COUNT = 21
PACKAGE_DIR_COUNT = 8
AUDIT_MAX_BYTES = 64 * 1024 * 1024
JSON_MAX_BYTES = 8 * 1024 * 1024
REPORT_MAX_BYTES = 1024 * 1024
APPARMOR_DIR = pathlib.Path('/etc/apparmor.d')
PROFILES_PATH = pathlib.Path('/sys/kernel/security/apparmor/profiles')
APP_CURRENT = pathlib.Path('/var/www/wpcaregrid-production/current')
APP_RELEASES = pathlib.PurePosixPath('/var/www/wpcaregrid-production/releases')
APP_ENV_FILE = pathlib.Path('/var/lib/wpcaregrid-deploy/production/shared/.env')
APP_REQUIRED_FILES = ('artisan', 'composer.json', 'public/index.php', 'vendor/autoload.php')
APP_RELEASE_SHA = re.compile(r'[0-9a-f]{40}\Z')
APP_ALLOWED_REAL_PREFIXES = (
    '/var/lib/wpcaregrid-deploy/production/shared/',
    '/var/lib/wpcaregrid-deploy/production/state/',
    '/var/log/wpcaregrid-production/',
)

# The only success label this installer may emit. Kept as module data so tests can prove
# no other Gate label is reachable.
SUCCESS_LABEL = STATUS_ACTIVATED

# Exact Gate 2 post report schema accepted from the pinned one-shot bridge. The report is
# only a context/HOLD binding; activation never reuses a profile status as a PASS.
REPORT_TYPES = {
    'phase': str,
    'rc': int,
    'evidence_path': str,
    'package_pin_ok': bool,
    'fixture_pre_match': bool,
    'host_preflight_ok': bool,
    'permission_report_ok': bool,
    'profile_results': list,
    'fixture_cleanup_rc': int,
    'fixture_empty': bool,
    'sibling_socket_absent': bool,
    'overall_pass': bool,
    'gate_result': str,
    'owner_nginx_waiver': bool,
    'waived_profiles': list,
    'strict_pass_profiles': list,
    'failure_code': str,
    'preflight_findings': list,
    'exception_metadata_written': bool,
    'exception_phase': str,
    'exception_class': str,
    'exception_errno': (int, type(None)),
    'exception_thrower': (dict, type(None)),
    'exception_thrower_truncated': bool,
}
PROFILE_RESULT_KEYS = {'profile', 'status', 'inventory_before_rc', 'baseline_rc',
                       'confined_rc', 'inventory_after_rc', 'verifier_rc',
                       'sibling_required', 'sibling_cleanup_ok', 'probe_unloaded',
                       'original_exec_check', 'failure_code', 'owner_waiver'}
REPORT_STATUSES = {'PASS', 'HOLD', 'UNPROVEN', 'RELAXED_AUDIT_CANDIDATE',
                   'OWNER_NGINX_WAIVER'}
# The exact aggregate causes the pinned 1.0.24 verifier can emit for a tolerated
# lower-assurance HOLD. No other report/profile cause is supported by this installer.
SUPPORTED_CAUSES = ('audit-coverage', 'lexical-symlink-binding', 'prior-package-version')
# A preserved report item may use only these statuses. Relaxed/waiver shapes are a
# different contract and are refused rather than reinterpreted.
REPORT_ITEM_STATUSES = {'PASS', 'HOLD', 'UNPROVEN'}
PRIOR_EVIDENCE_KEYS = {'package_version', 'matrix_sha256'}
PRIOR_VERSION_RE = re.compile(r'[0-9]+\.[0-9]+\.[0-9]+\Z')

ROUTE_FIELDS = {'schema', 'host', 'provider', 'route_closed', 'apex_dns_only',
                'www_dns_only', 'no_aaaa', 'no_load_balancer', 'no_tunnel',
                'origin_explicit_404', 'origin_app_upstreams',
                'provider_export_sha256', 'origin_config_sha256'}
ROUTE_TRUE_FIELDS = ('route_closed', 'apex_dns_only', 'www_dns_only', 'no_aaaa',
                     'no_load_balancer', 'no_tunnel', 'origin_explicit_404')


class Hold(Exception):
    """One closed, redacted refusal code. Never contains a path or secret."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def normalize_boot(value) -> str:
    return str(value).replace('-', '') if value is not None else ''


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(data) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(',', ':')).encode('ascii')


def json_sha256(data) -> str:
    return sha256_bytes(canonical_json(data))


def git_tree_oid(root: pathlib.Path) -> str:
    """Recompute the exact Git SHA-1 tree object from a staged package's bytes/modes."""
    root = pathlib.Path(root)

    def build(directory):
        entries = []
        for child in directory.iterdir():
            info = os.lstat(child)
            if stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                mode = b'40000'
                oid = build(child)
                sort_name = os.fsencode(child.name) + b'/'
            elif stat.S_ISREG(info.st_mode):
                mode = b'100755' if stat.S_IMODE(info.st_mode) & 0o111 else b'100644'
                content = child.read_bytes()
                oid = hashlib.sha1(b'blob ' + str(len(content)).encode('ascii')
                                   + b'\0' + content).digest()
                sort_name = os.fsencode(child.name)
            else:
                raise Hold('package-tree-object')
            entries.append((sort_name, mode + b' ' + os.fsencode(child.name)
                            + b'\0' + oid))
        payload = b''.join(item for _, item in sorted(entries, key=lambda row: row[0]))
        return hashlib.sha1(b'tree ' + str(len(payload)).encode('ascii')
                            + b'\0' + payload).digest()

    return build(root).hex()


def mode_text(mode: int) -> str:
    return format(mode, '04o')


def stat_problems(info, *, owner=(0, 0), mode=None, max_size=None,
                  regular=True, allow_link=False) -> list:
    """Fixed metadata problems for a root-owned object; never returns raw paths."""
    problems = []
    if regular and not stat.S_ISREG(info.st_mode):
        problems.append('type')
    if not regular and not stat.S_ISDIR(info.st_mode):
        problems.append('type')
    if stat.S_ISLNK(info.st_mode):
        problems.append('symlink')
    if (info.st_uid, info.st_gid) != owner:
        problems.append('owner')
    if regular and not allow_link and info.st_nlink != 1:
        problems.append('links')
    if mode is not None and stat.S_IMODE(info.st_mode) != mode:
        problems.append('mode')
    if max_size is not None and info.st_size > max_size:
        problems.append('size')
    return problems


# --------------------------------------------------------------------------------------
# Host boundary. Every side effect goes through this object so the contract is testable
# without touching a live host. Tests substitute a deterministic fake.
# --------------------------------------------------------------------------------------
class RealHost:
    def euid(self) -> int:
        return os.geteuid()

    def hostname(self) -> str:
        proc = subprocess.run(['/usr/bin/hostname', '-f'], stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, check=False)
        return proc.stdout.decode('utf-8', 'replace').strip()

    def machine_id_sha256(self) -> str:
        return sha256_bytes(self.read_bytes(pathlib.Path('/etc/machine-id')))

    def boot_id(self) -> str:
        return normalize_boot(self.read_text(
            pathlib.Path('/proc/sys/kernel/random/boot_id')).strip())

    def lstat(self, path):
        return os.lstat(path)

    def stat(self, path):
        return os.stat(path)

    def readlink(self, path) -> str:
        return os.readlink(path)

    def read_bytes(self, path) -> bytes:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            chunks = []
            while True:
                block = os.read(fd, 1024 * 1024)
                if not block:
                    return b''.join(chunks)
                chunks.append(block)
        finally:
            os.close(fd)

    def read_text(self, path) -> str:
        return self.read_bytes(path).decode('utf-8')

    def write_new(self, path, data: bytes, mode: int) -> None:
        nofollow = getattr(os, 'O_NOFOLLOW', None)
        if nofollow is None:
            raise Hold('no-follow-unavailable')
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | nofollow, mode)
        try:
            os.fchmod(fd, mode)
            with os.fdopen(fd, 'wb', closefd=True) as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        except BaseException:
            try:
                os.close(fd)
            except OSError:
                pass
            try:
                os.unlink(path)
            except OSError:
                pass
            raise

    def chmod(self, path, mode: int) -> None:
        os.chmod(path, mode, follow_symlinks=False)

    def mkdir(self, path, mode: int) -> None:
        os.mkdir(path, mode)

    def unlink(self, path) -> None:
        os.unlink(path)

    def rmdir(self, path) -> None:
        os.rmdir(path)

    def listdir(self, path):
        return os.listdir(path)

    def run(self, argv, out=None, err=None, timeout=60, cwd=None):
        stdout = self._open_output(out) if out is not None else subprocess.PIPE
        stderr = self._open_output(err) if err is not None else subprocess.PIPE
        try:
            return subprocess.run(argv, stdout=stdout, stderr=stderr,
                                  timeout=timeout, cwd=cwd, check=False)
        finally:
            if out is not None:
                stdout.close()
            if err is not None:
                stderr.close()

    @staticmethod
    def _open_output(path):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        return os.fdopen(fd, 'wb')

    def sha256_file(self, path) -> str:
        return sha256_bytes(self.read_bytes(path))

    def require_rootonly_dir(self, path) -> None:
        info = self.lstat(path)
        if stat_problems(info, mode=0o700, regular=False):
            raise Hold('rootonly-dir')

    def require_rootonly_file(self, path, max_size=None) -> None:
        info = self.lstat(path)
        if stat_problems(info, mode=0o600, max_size=max_size):
            raise Hold('rootonly-file')

    def loaded_profiles(self) -> set:
        try:
            text = pathlib.Path(PROFILES_PATH).read_text(errors='replace')
        except OSError:
            raise Hold('apparmor-profile-list') from None
        return {line.strip() for line in text.splitlines() if line.strip()}

    def apparmor_load(self, path) -> None:
        proc = self.run(['/usr/sbin/apparmor_parser', '-r', '-W', '-I',
                         str(APPARMOR_DIR), str(path)])
        if proc.returncode != 0:
            raise Hold('apparmor-load')

    def apparmor_unload(self, path) -> None:
        proc = self.run(['/usr/sbin/apparmor_parser', '-R', str(path)])
        if proc.returncode != 0:
            raise Hold('apparmor-unload')

    def systemctl(self, *args):
        return self.run(['/usr/bin/systemctl', *args])

    def service_active(self, unit) -> bool:
        return self.systemctl('is-active', '--quiet', unit).returncode == 0

    def service_apparmor(self, unit) -> str:
        proc = self.systemctl('show', unit, '--property=AppArmorProfile', '--value')
        if proc.returncode != 0 or not proc.stdout:
            return ''
        return proc.stdout.decode('utf-8', 'replace').strip()

    def service_enabled(self, unit) -> bool:
        proc = self.systemctl('is-enabled', unit)
        if proc.returncode != 0 or not proc.stdout:
            return False
        return proc.stdout.decode('utf-8', 'replace').strip() == 'enabled'

    def collect_inventory(self, package, matrix_path, evidence, label) -> dict:
        out = evidence / f'activation-{label}-inventory.json'
        proc = self.run(['/usr/bin/python3', '-B',
                         str(package / 'acceptance/collect-peers.py'),
                         str(matrix_path)], out=out,
                        err=evidence / f'activation-{label}-inventory.stderr',
                        timeout=90)
        if proc.returncode != 0:
            raise Hold('inventory')
        try:
            info = self.lstat(out)
            if stat_problems(info, mode=0o600, max_size=JSON_MAX_BYTES):
                raise Hold('inventory-evidence')
            return json.loads(self.read_bytes(out))
        except (OSError, ValueError, UnicodeDecodeError):
            raise Hold('inventory-evidence') from None

    def fixtures_status(self, package, matrix_path):
        out = subprocess.run(['/usr/bin/python3', '-B',
                              str(package / 'acceptance/fixtures.py'), 'status',
                              str(matrix_path)], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, check=False)
        try:
            found = json.loads(out.stdout.decode('ascii'))
        except (ValueError, UnicodeDecodeError):
            return out.returncode, None
        return out.returncode, found

    def fixtures_remove(self, package, matrix_path):
        out = subprocess.run(['/usr/bin/python3', '-B',
                              str(package / 'acceptance/fixtures.py'), 'remove',
                              str(matrix_path)], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, check=False)
        try:
            result = json.loads(out.stdout.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            return out.returncode, None
        return out.returncode, result


HOST = RealHost()


# --------------------------------------------------------------------------------------
# Bundle and package pins
# --------------------------------------------------------------------------------------
def bundle_problems(root: pathlib.Path, require_owner: bool = True) -> list:
    problems = []
    required = {'activate-production.py', 'README.md', 'PINS.json'}
    try:
        info = os.lstat(root)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            return ['bundle-type']
        if require_owner and (info.st_uid, info.st_gid) != (0, 0):
            problems.append('bundle-owner')
        if require_owner and stat.S_IMODE(info.st_mode) != 0o755:
            problems.append('bundle-mode')
        rows = (root / 'SHA256SUMS').read_text(encoding='ascii').splitlines()
        declared = {}
        for row in rows:
            digest, name = row.split('  ', 1)
            if not re.fullmatch(r'[0-9a-f]{64}', digest) or name in declared or '/' in name:
                return problems + ['bundle-manifest']
            declared[name] = digest
        actual = {p.name for p in root.iterdir()} - {'SHA256SUMS'}
        if set(declared) != required or actual != required:
            return problems + ['bundle-file-set']
        for name, digest in declared.items():
            path = root / name
            file_info = os.lstat(path)
            if stat.S_ISLNK(file_info.st_mode) or not stat.S_ISREG(file_info.st_mode):
                problems.append('bundle-file-type')
                continue
            if require_owner and (file_info.st_uid, file_info.st_gid) != (0, 0):
                problems.append('bundle-file-owner')
            want = 0o755 if name == 'activate-production.py' else 0o644
            if stat.S_IMODE(file_info.st_mode) != want:
                problems.append('bundle-file-mode')
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                problems.append('bundle-file-hash')
        pins = json.loads((root / 'PINS.json').read_text(encoding='utf-8'))
        sums_info = os.lstat(root / 'SHA256SUMS')
        if (stat.S_ISLNK(sums_info.st_mode) or not stat.S_ISREG(sums_info.st_mode)
                or stat.S_IMODE(sums_info.st_mode) != 0o644):
            problems.append('bundle-sums-mode')
        if (pins.get('schema') != SCHEMA or pins.get('artifact') != ARTIFACT
                or pins.get('version') != VERSION
                or pins.get('activation_status') != STATUS_ACTIVATED
                or pins.get('package_version') != '1.0.24'):
            problems.append('bundle-pins')
    except (OSError, ValueError, UnicodeDecodeError):
        problems.append('bundle-read')
    return problems


def verify_bundle(root: pathlib.Path | None = None, require_owner: bool = True) -> dict:
    root = pathlib.Path(root) if root is not None else pathlib.Path(__file__).resolve().parent
    if bundle_problems(root, require_owner=require_owner):
        raise Hold('bundle-pin')
    return json.loads((root / 'PINS.json').read_text(encoding='utf-8'))


def prior_evidence_problems(matrix, pins) -> list:
    """Validate the declared predecessor evidence pin without re-reading its package.

    The 1.0.24 matrix declares the only accepted predecessor package version and its exact
    matrix digest. This installer validates that the bundle pin agrees with that declaration
    and that the evidence documents carry the same digest (the verifier enforces the latter).
    It does not read or import the 1.0.23 package, so the digest remains a matrix-declared
    (informational) pin rather than an independently measured one.
    """
    problems = []
    declared = matrix.get('prior_evidence', [])
    if not isinstance(declared, list):
        return ['matrix-prior-evidence']
    versions = set()
    for entry in declared:
        if not isinstance(entry, dict) or set(entry) != PRIOR_EVIDENCE_KEYS:
            problems.append('matrix-prior-evidence')
            continue
        version = entry.get('package_version')
        digest = entry.get('matrix_sha256')
        if not isinstance(version, str) or not PRIOR_VERSION_RE.fullmatch(version) \
                or version in versions or version == matrix.get('version'):
            problems.append('matrix-prior-evidence')
        if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
            problems.append('matrix-prior-evidence')
        versions.add(version)
    if problems:
        return sorted(set(problems))
    pinned = pins.get('prior_evidence')
    if pinned is not None and pinned != declared:
        problems.append('package-prior-evidence-pin')
    pinned_versions = pins.get('prior_evidence_package_versions')
    if pinned_versions is not None:
        if not isinstance(pinned_versions, list) or sorted(pinned_versions) != sorted(versions):
            problems.append('package-prior-evidence-pin')
    return sorted(set(problems))


def package_problems(package: pathlib.Path, pins: dict, host) -> list:
    problems = []
    expected_files = {'acceptance/collect-peers.py', 'acceptance/derive-probe-profile.py',
                      'acceptance/fd-sender.py', 'acceptance/fence-production.py',
                      'acceptance/fixtures.py', 'acceptance/matrix.json',
                      'acceptance/probe.py', 'acceptance/rollback-order.py',
                      'acceptance/sibling-listener.py', 'acceptance/verify-acceptance.py',
                      'apparmor/abstractions/wpcaregrid-php-fpm-common',
                      'apparmor/wpcaregrid-nginx',
                      'apparmor/wpcaregrid-php-cli-production-build',
                      'apparmor/wpcaregrid-php-cli-production-deploy',
                      'apparmor/wpcaregrid-php-fpm-production', 'binding.json',
                      'php-fpm/production/php-fpm.conf',
                      'php-fpm/production/pool.d/wpcaregrid-production.conf',
                      'systemd/nginx.service.d/90-wpcaregrid-confinement.conf',
                      'systemd/wpcaregrid-production-php8.5-fpm.service',
                      'SHA256SUMS'}
    try:
        root_info = host.lstat(package)
        if stat.S_ISLNK(root_info.st_mode) or not stat.S_ISDIR(root_info.st_mode) \
                or (root_info.st_uid, root_info.st_gid) != (0, 0) \
                or stat.S_IMODE(root_info.st_mode) != 0o755:
            problems.append('package-root')
        rows = host.read_text(package / 'SHA256SUMS').splitlines()
        declared = {}
        for row in rows:
            parts = row.split('  ', 1)
            if len(parts) != 2 or not re.fullmatch(r'[0-9a-f]{64}', parts[0]):
                return problems + ['package-manifest']
            declared[parts[1]] = parts[0]
        if set(declared) | {'SHA256SUMS'} != expected_files:
            problems.append('package-file-set')
        actual_files = set()
        actual_dirs = set()
        for base, dirnames, filenames in os.walk(package, topdown=True, followlinks=False):
            for name in list(dirnames):
                path = pathlib.Path(base) / name
                info = host.lstat(path)
                if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                    problems.append('package-dir-metadata')
                actual_dirs.add(path.relative_to(package).as_posix())
            for name in filenames:
                path = pathlib.Path(base) / name
                info = host.lstat(path)
                if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
                    problems.append('package-file-metadata')
                actual_files.add(path.relative_to(package).as_posix())
        if actual_files != expected_files:
            problems.append('package-file-set')
        for rel, digest in declared.items():
            info = host.lstat(package / rel)
            want = 0o755 if rel in ('acceptance/derive-probe-profile.py',
                                    'acceptance/probe.py') else 0o644
            if stat_problems(info, mode=want, max_size=JSON_MAX_BYTES if rel.endswith('.json') else None):
                problems.append('package-file-metadata')
                break
            if hashlib.sha256(host.read_bytes(package / rel)).hexdigest() != digest:
                problems.append('package-file-hash')
                break
        dirs = set()
        for rel in expected_files:
            parent = pathlib.PurePosixPath(rel).parent
            while str(parent) != '.':
                dirs.add(str(parent))
                parent = parent.parent
        if len(dirs) != PACKAGE_DIR_COUNT:
            problems.append('package-dir-count')
        for rel in sorted(dirs):
            info = host.lstat(package / rel)
            if stat_problems(info, mode=0o755, regular=False):
                problems.append('package-dir-metadata')
                break
        if git_tree_oid(package) != pins['package_tree']:
            problems.append('package-tree')
        if hashlib.sha256(host.read_bytes(package / 'SHA256SUMS')).hexdigest() \
                != pins['package_sha256sums']:
            problems.append('package-sums')
        if hashlib.sha256(host.read_bytes(package / 'binding.json')).hexdigest() \
                != pins['binding_json']:
            problems.append('package-binding')
        tools = {
            'acceptance/collect-peers.py': 'collector',
            'acceptance/derive-probe-profile.py': 'derive',
            'acceptance/probe.py': 'probe',
            'acceptance/fd-sender.py': 'sender',
            'acceptance/sibling-listener.py': 'listener',
            'acceptance/verify-acceptance.py': 'verifier',
            'acceptance/fixtures.py': 'fixtures',
            'acceptance/matrix.json': 'matrix',
        }
        for rel, key in tools.items():
            if hashlib.sha256(host.read_bytes(package / rel)).hexdigest() != pins['tools'][key]:
                problems.append('package-tool-pin')
                break
        binding = json.loads(host.read_text(package / 'binding.json'))
        if binding.get('package_version') != pins['package_version']:
            problems.append('package-version')
        if len(binding.get('installed_files', {})) != pins['installed_files_count']:
            problems.append('package-binding-map')
    except (OSError, ValueError, UnicodeDecodeError, Hold):
        problems.append('package-read')
    return problems


def validate_package(package: pathlib.Path, pins: dict, host) -> dict:
    problems = package_problems(package, pins, host)
    if problems:
        raise Hold('package-pin')
    return json.loads(host.read_text(package / 'binding.json'))


# --------------------------------------------------------------------------------------
# Gate 2 report / evidence validation (no probe is run and no record is created)
# --------------------------------------------------------------------------------------
def _report_shape_problems(report) -> list:
    if not isinstance(report, dict) or set(report) != set(REPORT_TYPES):
        return ['report-schema']
    for key, expected in REPORT_TYPES.items():
        if isinstance(expected, tuple):
            if type(report[key]) not in expected:
                return ['report-type']
        elif type(report[key]) is not expected:
            return ['report-type']
    if not (0 <= report['rc'] <= 255) or len(report['evidence_path']) > 512:
        return ['report-value']
    if not report['evidence_path'].startswith('/') or '..' in pathlib.PurePosixPath(
            report['evidence_path']).parts:
        return ['report-value']
    if not re.fullmatch(r'[a-z0-9_.-]{1,64}', report['failure_code']):
        return ['report-value']
    if len(report['profile_results']) > 4 or len(report['preflight_findings']) > 40:
        return ['report-value']
    for finding in report['preflight_findings']:
        if not isinstance(finding, dict) or set(finding) != {'code', 'blocking', 'detail'}:
            return ['report-finding']
        if type(finding['code']) is not str or not re.fullmatch(r'[a-z0-9_.-]{1,64}',
                                                               finding['code']):
            return ['report-finding']
        if type(finding['blocking']) is not bool or type(finding['detail']) is not str:
            return ['report-finding']
    names = set()
    for item in report['profile_results']:
        if not isinstance(item, dict) or set(item) != PROFILE_RESULT_KEYS:
            return ['report-profile']
        if item['profile'] not in PROFILES or item['profile'] in names:
            return ['report-profile']
        names.add(item['profile'])
        if item['status'] not in REPORT_STATUSES:
            return ['report-profile-status']
        if type(item['failure_code']) is not str or not re.fullmatch(r'[a-z0-9_.-]{1,64}',
                                                                     item['failure_code']):
            return ['report-profile-failure']
        for key in ('inventory_before_rc', 'baseline_rc', 'confined_rc',
                    'inventory_after_rc', 'verifier_rc'):
            if type(item[key]) is not int or item[key] not in (-1, 0, 1, 2, 3, 4, 5, 6, 255):
                return ['report-profile-value']
        for key in ('sibling_required', 'sibling_cleanup_ok', 'probe_unloaded',
                    'original_exec_check'):
            if type(item[key]) is not bool:
                return ['report-profile-value']
    return []


def gate2_report_problems(report) -> list:
    """Fixed reasons a report is not the expected audit-coverage HOLD fallback context."""
    problems = _report_shape_problems(report)
    if problems:
        return problems
    if report['phase'] != 'acceptance-post':
        problems.append('report-phase')
    if report['overall_pass'] is not False or report['gate_result'] != 'HOLD':
        problems.append('report-not-hold')
    if report['rc'] == 0 or report['failure_code'] == 'none':
        problems.append('report-not-hold')
    if not all(report[key] is True for key in ('package_pin_ok', 'fixture_pre_match',
                                               'host_preflight_ok', 'permission_report_ok')):
        problems.append('report-preconditions')
    if report['owner_nginx_waiver'] or report['waived_profiles']:
        problems.append('report-waiver')
    if any(item['status'] not in REPORT_ITEM_STATUSES
           for item in report['profile_results']):
        problems.append('report-waiver')
    if any(item['status'] == 'HOLD' and item['failure_code'] not in SUPPORTED_CAUSES
           for item in report['profile_results']):
        problems.append('report-unsupported-cause')
    if any(item['status'] == 'PASS' and item['failure_code'] != 'none'
           for item in report['profile_results']):
        problems.append('report-unsupported-cause')
    if any(item['status'] == 'UNPROVEN' and item['failure_code'] != 'owner-ack-required'
           for item in report['profile_results']):
        problems.append('report-unsupported-cause')
    if any(item['status'] == 'PASS' for item in report['profile_results']) \
            and not any(item['status'] == 'HOLD' for item in report['profile_results']):
        problems.append('report-pass-shape')
    if not any(item['status'] == 'HOLD' and item['failure_code'] in SUPPORTED_CAUSES
               and item['verifier_rc'] not in (0, 5, 6)
               for item in report['profile_results']):
        problems.append('report-not-audit-coverage')
    if report['failure_code'] not in SUPPORTED_CAUSES:
        problems.append('report-unsupported-cause')
    elif not any(item['status'] == 'HOLD'
                 and item['failure_code'] == report['failure_code']
                 for item in report['profile_results']):
        # The runner records the first failing profile's cause at the top level. A report
        # whose top-level cause has no matching profile is a different, unsupported shape.
        problems.append('report-cause-mismatch')
    text = json.dumps(report, sort_keys=True)
    for label in FORBIDDEN_TEXT:
        if label in text:
            problems.append('report-forbidden-label')
            break
    if 'gate_result' in report and report['gate_result'].startswith('PASS'):
        problems.append('report-pass-shape')
    return sorted(set(problems))


def load_rootonly_json(host, path: pathlib.Path, max_size: int, code: str):
    try:
        host.require_rootonly_file(path, max_size=max_size)
        return json.loads(host.read_bytes(path))
    except Hold:
        raise Hold(code) from None
    except (OSError, ValueError, UnicodeDecodeError):
        raise Hold(code) from None


def validate_gate2_report(host, path: pathlib.Path) -> dict:
    report = load_rootonly_json(host, path, REPORT_MAX_BYTES, 'gate2-report')
    if gate2_report_problems(report):
        raise Hold('gate2-report')
    return report


def audit_meta_problems(meta) -> list:
    if not isinstance(meta, dict):
        return ['audit-meta-schema']
    summary = meta.get('summary')
    if meta.get('complete') is not True:
        return ['audit-capture-incomplete']
    if not isinstance(summary, dict):
        return ['audit-meta-summary']
    if summary.get('loss_marker_count'):
        return ['audit-capture-loss']
    if summary.get('foreign_boot_count'):
        return ['audit-capture-foreign-boot']
    if summary.get('malformed_line_count') or summary.get('missing_field_count'):
        return ['audit-capture-malformed']
    if summary.get('line_count') == 0 or summary.get('journal_record_count') == 0:
        return ['audit-capture-empty']
    return []


def classify_verdict(verdict) -> dict:
    """Classify a pinned-verifier verdict without converting it into a PASS.

    Only failures the pinned verifier itself marked as audit-gap lines are tolerated.
    Any other failure is a hard stop. Missing per-call attribution stays visible as a
    lower-assurance audit-coverage record; it is never called AppArmor attribution.

    1.0.24 adds three explicit aggregate causes, and this installer supports exactly those
    three: ``audit-coverage``, ``lexical-symlink-binding`` and ``prior-package-version``.
    A matrix-declared lexical symlink binding, a missing calibration record whose baseline
    succeeded and whose confined call was denied, and any evidence from a declared
    predecessor package are lower assurance. All keep the result a HOLD, explicitly mark
    Yama/ptrace attribution UNPROVEN when applicable and never become a strict PASS.
    """
    failures = list(getattr(verdict, 'failures', []))
    gap_lines = set(getattr(verdict, 'audit_gap_lines', set()))
    hard = [line for line in failures if line not in gap_lines]
    if hard:
        raise Hold('gate2-hard-failure')
    aggregate = getattr(verdict, 'aggregate', None) or {}
    aggregate_cause = aggregate.get('cause')
    if aggregate_cause is not None and aggregate_cause not in SUPPORTED_CAUSES:
        raise Hold('gate2-hard-failure')
    missing = list(getattr(verdict, 'missing_bindings', []))
    unproven = list(getattr(verdict, 'unproven', []))
    lexical = list(getattr(verdict, 'lexical_bindings', []))
    prior_version = str(getattr(verdict, 'prior_evidence_package_version', '') or '')
    ptrace_unproven = bool(getattr(verdict, 'ptrace_attribution_unproven', False))
    lower = bool(getattr(verdict, 'lower_assurance_candidate', False))
    reasons = list(getattr(verdict, 'lower_assurance_reasons', []))
    if prior_version and not lower:
        # A declared predecessor can never be classified as strict evidence by this
        # installer, even if a future/defective verifier omitted the lower-assurance flag.
        raise Hold('gate2-hard-failure')
    if lower:
        level = 'lower-assurance-audit-coverage'
    elif missing or aggregate_cause == 'audit-coverage':
        level = 'audit-coverage'
    elif unproven:
        level = 'unproven-optional'
    elif not failures:
        level = 'strict-evidence'
    else:
        # Every failure was an audit-gap line but the verifier did not aggregate it.
        level = 'audit-coverage'
    if level in ('strict-evidence', 'unproven-optional'):
        cause = 'none'
    elif aggregate_cause in SUPPORTED_CAUSES:
        cause = aggregate_cause
    elif missing:
        cause = 'audit-coverage'
    elif lexical:
        cause = 'lexical-symlink-binding'
    elif prior_version:
        cause = 'prior-package-version'
    else:
        cause = 'audit-coverage'
    return {
        'level': level,
        'cause': cause,
        'missing_bindings': len(missing) if missing else int(aggregate.get('missing', 0) or 0),
        'captured_records': int(aggregate.get('captured', 0) or 0),
        'unproven': len(unproven),
        'lexical_bindings': len(lexical),
        'prior_package_version': prior_version,
        'ptrace_attribution': 'unproven' if ptrace_unproven else 'not_claimed',
        'lower_assurance_reasons': reasons,
        'per_call_attribution': 'not_claimed' if level in (
            'audit-coverage', 'lower-assurance-audit-coverage') else 'verifier-consistent',
    }


def load_verifier(package: pathlib.Path):
    path = package / 'acceptance/verify-acceptance.py'
    spec = importlib.util.spec_from_file_location('wpcg_activation_verify', path)
    if spec is None or spec.loader is None:
        raise Hold('gate2-verifier')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def validate_gate2_evidence(host, report, package, matrix, matrix_text, verifier,
                            owner_acks=None, prior_evidence=None) -> dict:
    owner_acks = [ack.split('=', 1)[1] if ack.startswith('--audit-coverage-ack=') else ack
                  for ack in (owner_acks or [])]
    declared_prior = {}
    for entry in (prior_evidence if prior_evidence is not None
                  else matrix.get('prior_evidence', []) or []):
        if isinstance(entry, dict) and set(entry) == PRIOR_EVIDENCE_KEYS:
            declared_prior[str(entry['package_version'])] = str(entry['matrix_sha256'])
    evidence = pathlib.Path(report['evidence_path'])
    try:
        host.require_rootonly_dir(evidence)
    except Hold:
        raise Hold('gate2-evidence') from None
    current_boot = host.boot_id()
    records = []
    audit_gap_seen = False
    for item in report['profile_results']:
        name = item['profile']
        required = {
            f'{name}-baseline.json', f'{name}-confined.json',
            f'{name}-inventory-before.json', f'{name}-inventory-after.json',
            f'{name}-audit.jsonl', f'{name}-audit-meta.json',
            f'{name}-verifier.stdout', f'{name}-verifier.stderr',
        }
        for filename in sorted(required):
            try:
                host.require_rootonly_file(evidence / filename,
                                           max_size=AUDIT_MAX_BYTES
                                           if filename.endswith('.jsonl') else JSON_MAX_BYTES)
            except Hold:
                raise Hold('gate2-evidence') from None
        try:
            baseline_bytes = host.read_bytes(evidence / f'{name}-baseline.json')
            confined_bytes = host.read_bytes(evidence / f'{name}-confined.json')
            inv_before_bytes = host.read_bytes(evidence / f'{name}-inventory-before.json')
            inv_after_bytes = host.read_bytes(evidence / f'{name}-inventory-after.json')
            audit_bytes = host.read_bytes(evidence / f'{name}-audit.jsonl')
            audit_meta_bytes = host.read_bytes(evidence / f'{name}-audit-meta.json')
            baseline = json.loads(baseline_bytes)
            confined = json.loads(confined_bytes)
            inv_before = json.loads(inv_before_bytes)
            inv_after = json.loads(inv_after_bytes)
            audit_meta = json.loads(audit_meta_bytes)
            audit_text = audit_bytes.decode('utf-8')
        except (OSError, ValueError, UnicodeDecodeError):
            raise Hold('gate2-evidence') from None
        boot = normalize_boot(confined.get('boot_id'))
        if not boot or boot != normalize_boot(baseline.get('boot_id')):
            raise Hold('gate2-evidence-boot')
        if boot != current_boot:
            raise Hold('gate2-evidence-foreign-boot')
        meta_problems = audit_meta_problems(audit_meta)
        if meta_problems:
            raise Hold(meta_problems[0])
        audit_sha256 = hashlib.sha256(audit_bytes).hexdigest()
        try:
            verdict = verifier.verify(matrix_text, name, 'post', baseline, confined,
                                      inv_before, inv_after, audit_text,
                                      audit_meta=audit_meta,
                                      audit_sha256=audit_sha256)
        except (KeyError, TypeError, ValueError, AttributeError):
            raise Hold('gate2-evidence-verifier') from None
        classification = classify_verdict(verdict)
        prior_version = classification['prior_package_version']
        report_reevaluated = False
        if prior_version:
            if prior_version not in declared_prior:
                raise Hold('gate2-hard-failure')
            if classification['level'] != 'lower-assurance-audit-coverage':
                # Declared predecessor evidence can never be strict evidence here.
                raise Hold('gate2-hard-failure')
            # The preserved item was produced by the predecessor verifier. Its legacy
            # status may be strict PASS/none, a supported HOLD cause or UNPROVEN. The
            # evidence is re-evaluated only as lower assurance; the legacy status is
            # never copied into the receipt or treated as a Gate 2 PASS.
            legacy = (item['status'], item['failure_code'])
            if legacy not in (('PASS', 'none'), ('UNPROVEN', 'owner-ack-required')) \
                    and not (item['status'] == 'HOLD'
                             and item['failure_code'] in SUPPORTED_CAUSES):
                raise Hold('gate2-report-evidence-mismatch')
            report_reevaluated = True
        else:
            expected_report_result = {
                'strict-evidence': ('PASS', 'none'),
                'unproven-optional': ('UNPROVEN', 'owner-ack-required'),
                'audit-coverage': ('HOLD', 'audit-coverage'),
                'lower-assurance-audit-coverage': ('HOLD', classification['cause']),
            }.get(classification['level'])
            if expected_report_result != (item['status'], item['failure_code']):
                raise Hold('gate2-report-evidence-mismatch')
        if classification['level'] in ('audit-coverage', 'lower-assurance-audit-coverage'):
            audit_gap_seen = True
        ack_sha256 = ''
        acknowledged_ids = []
        if classification['level'] == 'lower-assurance-audit-coverage':
            evidence_hashes = {
                'baseline': hashlib.sha256(baseline_bytes).hexdigest(),
                'confined': hashlib.sha256(confined_bytes).hexdigest(),
                'inventory_before': hashlib.sha256(inv_before_bytes).hexdigest(),
                'inventory_after': hashlib.sha256(inv_after_bytes).hexdigest(),
                'audit': audit_sha256,
                'audit_meta': hashlib.sha256(audit_meta_bytes).hexdigest(),
            }
            evidence_digest = hashlib.sha256(json.dumps(
                evidence_hashes, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()
            required = verifier.lower_assurance_ack_payload(
                matrix_text, str(confined.get('boot_id', 'UNKNOWN')), 'post', name,
                evidence_digest, verdict.missing_bindings, verdict.lexical_bindings,
                verdict.unproven, verdict.ptrace_attribution_unproven,
                str(audit_meta.get('package_version', 'UNKNOWN')))
            if not any(ack == required for ack in owner_acks):
                raise Hold('audit-coverage-ack')
            acknowledged_ids = sorted(set(verdict.missing_bindings)
                                      | set(verdict.lexical_bindings)
                                      | set(verdict.unproven))
            ack_sha256 = hashlib.sha256(required.encode('utf-8')).hexdigest()
        records.append({'profile': name,
                        'report_failure_code': item['failure_code'],
                        'report_reevaluated': report_reevaluated,
                        'evidence_package_version': str(audit_meta.get('package_version', 'UNKNOWN')),
                        'declared_prior_matrix_sha256': declared_prior.get(prior_version, ''),
                        'ack_sha256': ack_sha256,
                        'acknowledged_ids': acknowledged_ids,
                        **classification})
    if not records:
        raise Hold('gate2-evidence')
    if not audit_gap_seen:
        # The input report claims a supported lower-assurance HOLD. Do not issue an
        # activation receipt if independent re-evaluation cannot reproduce it.
        raise Hold('gate2-report-evidence-mismatch')
    if not any(r['cause'] in SUPPORTED_CAUSES for r in records):
        raise Hold('gate2-report-evidence-mismatch')
    return {
        'profiles': records,
        'audit_coverage_gap': audit_gap_seen,
        'causes': sorted({r['cause'] for r in records if r['cause'] in SUPPORTED_CAUSES}),
        'prior_evidence': [
            {'package_version': version, 'matrix_sha256': digest}
            for version, digest in sorted(declared_prior.items())],
        'prior_evidence_pin': {
            'source': 'matrix-declared',
            'validated_against_matrix': True,
            'independently_read': False,
            'note': ('the declared predecessor matrix digest is a pinned contract; the '
                     'installer does not read or import the predecessor package'),
        },
        'audit_attribution': 'not_claimed',
        'probe_rerun': False,
        'records_fabricated': False,
    }


# --------------------------------------------------------------------------------------
# Route and fixture preconditions
# --------------------------------------------------------------------------------------
def route_problems(record) -> list:
    if not isinstance(record, dict) or set(record) != ROUTE_FIELDS:
        return ['route-schema']
    if type(record.get('schema')) is not int or record.get('schema') != 1:
        return ['route-schema']
    if record.get('host') != 'stg1.wpcaregrid.com' or record.get('provider') != 'cloudflare':
        return ['route-values']
    if any(record.get(key) is not True for key in ROUTE_TRUE_FIELDS):
        return ['route-values']
    if type(record.get('origin_app_upstreams')) is not int \
            or record.get('origin_app_upstreams') != 0:
        return ['route-values']
    for key in ('provider_export_sha256', 'origin_config_sha256'):
        if not isinstance(record.get(key), str) or not re.fullmatch(r'[0-9a-f]{64}',
                                                                     record[key]):
            return ['route-values']
    return []


def validate_route_closure(host, path: pathlib.Path, envelope: pathlib.Path) -> dict:
    try:
        host.require_rootonly_file(path, max_size=16384)
        if path.parent != envelope:
            raise Hold('route-closure-parent')
        raw = host.read_bytes(path)
        record = json.loads(raw)
    except Hold:
        raise Hold('route-closure') from None
    except (OSError, ValueError, UnicodeDecodeError):
        raise Hold('route-closure') from None
    if route_problems(record):
        raise Hold('route-closure')
    return {'attested': True, 'provider': 'cloudflare', 'origin_app_upstreams': 0,
            'attestation_sha256': sha256_bytes(raw)}


def _under(path: str, prefix: str) -> bool:
    prefix = prefix.rstrip('/')
    return path == prefix or path.startswith(prefix + '/')


def inspect_application(host, current, env_file, mode, expected_sha=None) -> dict:
    """Observe the application release/config state without reading env contents.

    ``mode='activation'`` is the documented pre-release window: the fixture release and
    no real production files are expected, and a real app release or provisioned config
    is a Stage-4 violation. ``mode='post'`` is a read-only verification after activation,
    where a separately authorized release/config may already exist.
    """
    state = {
        'installed': False,
        'present': False,
        'fixture': False,
        'state': 'not-yet-provisioned',
        'release_sha': None,
        'release_dir': None,
        'release_stage': 'separate-authorized-application-release-after-stage-7',
        'required_files': list(APP_REQUIRED_FILES),
        'content_read': False,
    }
    try:
        info = host.lstat(current)
    except FileNotFoundError:
        info = None
    target_path = None
    if info is not None:
        if stat.S_ISLNK(info.st_mode):
            try:
                target = host.readlink(current)
            except OSError:
                raise Hold('app-release-missing') from None
            if not target.startswith('/'):
                target = str(pathlib.PurePosixPath(current).parent / target)
            target_path = pathlib.PurePosixPath(target)
        elif stat.S_ISDIR(info.st_mode):
            target_path = pathlib.PurePosixPath(current)
        else:
            raise Hold('app-release-missing')
    if target_path is None:
        state['state'] = 'absent'
    else:
        if not target_path.is_absolute() or '..' in target_path.parts:
            raise Hold('app-release-missing')
        name = target_path.name
        if target_path == APP_RELEASES / 'wpcg-fixture':
            state.update({'fixture': True, 'state': 'fixture-only',
                          'release_dir': str(target_path)})
        else:
            if target_path.parent != APP_RELEASES or not APP_RELEASE_SHA.fullmatch(name):
                raise Hold('app-release-missing')
            if mode == 'activation':
                raise Hold('real-production-app-before-activation')
            if expected_sha and name != expected_sha:
                raise Hold('app-release-sha')
            if not str(target_path).startswith(str(APP_RELEASES) + '/'):
                raise Hold('app-release-missing')
            try:
                release_info = host.lstat(target_path)
            except OSError:
                raise Hold('app-release-missing') from None
            if (stat.S_ISLNK(release_info.st_mode)
                    or not stat.S_ISDIR(release_info.st_mode)
                    or stat.S_IMODE(release_info.st_mode) & 0o022):
                raise Hold('app-release-metadata')
            for relative in APP_REQUIRED_FILES:
                path = pathlib.Path(str(target_path)) / relative
                try:
                    file_info = host.stat(path)
                except OSError:
                    raise Hold('app-release-incomplete') from None
                if not stat.S_ISREG(file_info.st_mode):
                    raise Hold('app-release-incomplete')
            state.update({'present': True, 'state': 'present-not-installed',
                          'release_sha': name, 'release_dir': str(target_path)})
    try:
        env_info = host.lstat(env_file)
    except FileNotFoundError:
        env_info = None
    except OSError:
        raise Hold('app-env-metadata') from None
    if env_info is None:
        state['config'] = {'state': 'not-yet-provisioned', 'path': str(env_file),
                           'content_read': False}
    elif mode == 'activation':
        if (stat.S_ISLNK(env_info.st_mode) or not stat.S_ISREG(env_info.st_mode)
                or (env_info.st_uid, env_info.st_gid) != (0, 33)
                or stat.S_IMODE(env_info.st_mode) != 0o640
                or env_info.st_nlink != 1):
            raise Hold('production-config-before-stage7')
        state['config'] = {'state': 'fixture-only', 'path': str(env_file),
                           'content_read': False}
    else:
        if (stat.S_ISLNK(env_info.st_mode) or not stat.S_ISREG(env_info.st_mode)
                or (env_info.st_uid, env_info.st_gid) != (0, 33)
                or stat.S_IMODE(env_info.st_mode) != 0o640
                or env_info.st_nlink != 1 or env_info.st_size <= 0):
            raise Hold('app-env-metadata')
        state['config'] = {'state': 'provisioned', 'path': str(env_file),
                           'mode': '0640', 'owner_uid': 0, 'owner_gid': 33,
                           'content_read': False}
    return state


def production_surface_problems(surface, app_state, mode) -> list:
    if not isinstance(surface, dict) or surface.get('complete') is not True:
        return ['production-surface']
    real_files = surface.get('real_files')
    if not isinstance(real_files, list):
        return ['production-surface']
    if mode == 'activation':
        # Stage 4: no real production release/config file may exist before fixtures are
        # removed and production config is provisioned at Stage 7.
        return [] if not real_files else ['production-surface']
    if not real_files:
        return []
    allowed = list(APP_ALLOWED_REAL_PREFIXES)
    if app_state.get('present') and app_state.get('release_dir'):
        allowed.append(str(app_state['release_dir']) + '/')
    allowed.append('/var/www/wpcaregrid-production/current')
    for path in real_files:
        if not isinstance(path, str) or not path.startswith('/'):
            return ['production-surface']
        if not any(_under(path, prefix) for prefix in allowed):
            return ['production-surface']
    return []




def fixture_set(matrix: dict) -> set:
    return ({x['path'] for x in matrix['fixtures']['files']}
            | {x['path'] for x in matrix['fixtures']['symlinks']})


def fixture_state(host, package, matrix_path, matrix) -> dict:
    rc, found = host.fixtures_status(package, matrix_path)
    expected = fixture_set(matrix)
    exact = isinstance(found, list) and set(found) == expected and len(found) == FIXTURE_COUNT
    return {'rc': rc, 'count': len(found) if isinstance(found, list) else -1,
            'exact': exact, 'present': isinstance(found, list) and bool(found),
            'empty': isinstance(found, list) and found == []}


def validate_fixtures_before(host, package, matrix_path, matrix) -> dict:
    state = fixture_state(host, package, matrix_path, matrix)
    if not state['exact'] or state['rc'] != 1:
        raise Hold('fixtures-before')
    return state


def validate_fixtures_after(host, package, matrix_path, matrix) -> dict:
    state = fixture_state(host, package, matrix_path, matrix)
    if not state['empty'] or state['rc'] != 0:
        raise Hold('fixture-zero-check')
    parent = pathlib.Path('/run/mysqld')
    canary = pathlib.Path('/run/mysqld/wpcaregrid-acceptance')
    try:
        my = host.lstat(parent)
        ca = host.lstat(canary)
        if (stat.S_ISLNK(my.st_mode) or not stat.S_ISDIR(my.st_mode)
                or (my.st_uid, my.st_gid) != (105, 105)
                or stat.S_IMODE(my.st_mode) != 0o755):
            raise Hold('mysqld-parent-after')
        if (stat.S_ISLNK(ca.st_mode) or not stat.S_ISDIR(ca.st_mode)
                or (ca.st_uid, ca.st_gid) != (0, 0)
                or stat.S_IMODE(ca.st_mode) != 0o755):
            raise Hold('canary-parent-after')
        try:
            host.lstat('/run/mysqld/wpcaregrid-acceptance/canary.sock')
            raise Hold('sibling-socket-present')
        except FileNotFoundError:
            pass
    except Hold:
        raise
    except OSError:
        raise Hold('canary-parent-after') from None
    return state


# --------------------------------------------------------------------------------------
# Inventory / peer identity
# --------------------------------------------------------------------------------------
def validate_inventory(host, matrix, matrix_text, document, phase, verifier,
                       app_state, mode) -> dict:
    matrix_hash = hashlib.sha256(matrix_text.encode('utf-8')).hexdigest()
    boot = host.boot_id()
    excluded = set(matrix['phases'][phase]['excluded_roles'])
    required = [role for role, needed in matrix['role_required'].items()
                if needed and role not in excluded]
    if not isinstance(document, dict) or document.get('complete') is not True:
        raise Hold('inventory-incomplete')
    if normalize_boot(document.get('boot_id')) != boot:
        raise Hold('inventory-boot')
    surface = document.get('production_surface')
    surface_problems = production_surface_problems(surface, app_state, mode)
    if surface_problems:
        raise Hold(surface_problems[0])
    verdict = verifier.Verdict()
    verifier.check_inventory(verdict, matrix, document, phase, required, phase,
                             matrix_hash, boot)
    if verdict.failures:
        if any('inventory incomplete, unstable or malformed' in line
               for line in verdict.failures):
            raise Hold('inventory-incomplete')
        raise Hold('inventory-identity')
    return {'phase': phase, 'processes': len(document.get('processes', [])),
            'units': sorted(document.get('units', {})),
            'production_surface_clean': True,
            'identity': 'proven'}


def production_unit_present(document, matrix) -> bool:
    unit = matrix['role_units']['production']
    entry = document.get('units', {}).get(unit, {}) if isinstance(document, dict) else {}
    return bool(entry.get('pids'))


# --------------------------------------------------------------------------------------
# Bounded file installation and rollback
# --------------------------------------------------------------------------------------
def real_target(root: pathlib.Path, absolute: str) -> pathlib.Path:
    path = pathlib.PurePosixPath(absolute)
    if not path.is_absolute() or '..' in path.parts:
        raise Hold('install-path')
    return pathlib.Path(root) / path.relative_to('/')


def _dir_sane(info) -> bool:
    return (not stat.S_ISLNK(info.st_mode) and stat.S_ISDIR(info.st_mode)
            and (info.st_uid, info.st_gid) == (0, 0)
            and not (stat.S_IMODE(info.st_mode) & 0o022))


class InstallTransaction:
    """Exact-byte/mode install with idempotent no-ops and an in-memory undo log."""

    def __init__(self, host, target_root: pathlib.Path, repairs: list):
        self.host = host
        self.root = pathlib.Path(target_root)
        self.repairs = repairs
        self.undo = []

    def _ensure_parent(self, path: pathlib.Path) -> None:
        missing = []
        current = path.parent
        while True:
            try:
                info = self.host.lstat(current)
                if not _dir_sane(info):
                    raise Hold('install-dir')
                break
            except FileNotFoundError:
                missing.append(current)
                if current == self.root or current == current.parent:
                    break
                current = current.parent
        for directory in reversed(missing):
            self.host.mkdir(directory, 0o755)
            self.host.chmod(directory, 0o755)
            self.undo.append(('rmdir', directory))

    def install(self, target: pathlib.Path, data: bytes, mode: int) -> None:
        try:
            info = self.host.lstat(target)
        except FileNotFoundError:
            self._ensure_parent(target)
            self.host.write_new(target, data, mode)
            self.host.chmod(target, mode)
            self.undo.append(('unlink', target))
            self.repairs.append({'path': str(target), 'action': 'install',
                                 'from': 'absent', 'to': mode_text(mode)})
            return
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise Hold('installed-file-metadata')
        if (info.st_uid, info.st_gid) != (0, 0) or info.st_nlink != 1:
            raise Hold('installed-file-metadata')
        current = self.host.read_bytes(target)
        if current != data:
            raise Hold('installed-file-content')
        current_mode = stat.S_IMODE(info.st_mode)
        if current_mode != mode:
            self.host.chmod(target, mode)
            self.undo.append(('chmod', target, current_mode))
            self.repairs.append({'path': str(target), 'action': 'mode',
                                 'from': mode_text(current_mode), 'to': mode_text(mode)})

    def rollback(self) -> list:
        restored = []
        for entry in reversed(self.undo):
            try:
                if entry[0] == 'unlink':
                    self.host.unlink(entry[1])
                elif entry[0] == 'chmod':
                    self.host.chmod(entry[1], entry[2])
                elif entry[0] == 'rmdir':
                    self.host.rmdir(entry[1])
                restored.append(entry[0])
            except OSError:
                restored.append('failed')
        self.undo = []
        return restored


def install_installed_files(host, package, binding, target_root, repairs) -> dict:
    transaction = InstallTransaction(host, target_root, repairs)
    try:
        for target, source in sorted(binding['installed_files'].items()):
            data = host.read_bytes(package / source)
            transaction.install(real_target(target_root, target), data, 0o644)
    except Hold:
        transaction.rollback()
        raise
    except OSError:
        transaction.rollback()
        raise Hold('installed-file-write') from None
    except BaseException:
        transaction.rollback()
        raise
    return {'transaction': transaction, 'files': len(binding['installed_files'])}


def validate_installed_files(host, package, binding, target_root, require_present=True) -> dict:
    for target, source in sorted(binding['installed_files'].items()):
        path = real_target(target_root, target)
        try:
            info = host.lstat(path)
        except FileNotFoundError:
            if require_present:
                raise Hold('installed-file-missing')
            continue
        if stat_problems(info, mode=0o644):
            raise Hold('installed-file-metadata')
        if host.read_bytes(path) != host.read_bytes(package / source):
            raise Hold('installed-file-content')
    return {'files': len(binding['installed_files']), 'exact': True}


def preflight_installed_files(host, package, binding, target_root) -> dict:
    """Allow only an absent file or exact bytes (mode drift is repaired later)."""
    for target, source in sorted(binding['installed_files'].items()):
        path = real_target(target_root, target)
        try:
            info = host.lstat(path)
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise Hold('installed-file-metadata')
        if (info.st_uid, info.st_gid) != (0, 0) or info.st_nlink != 1:
            raise Hold('installed-file-metadata')
        if host.read_bytes(path) != host.read_bytes(package / source):
            raise Hold('installed-file-content')
    return {'checked': len(binding['installed_files'])}



# --------------------------------------------------------------------------------------
# AppArmor / services
# --------------------------------------------------------------------------------------
def enforce_state(loaded: set, name: str):
    for state in ('enforce', 'complain'):
        if f'{name} ({state})' in loaded:
            return state
    return None


def load_profiles(host, target_root, repairs, state) -> dict:
    loaded_before = host.loaded_profiles()
    state['loaded_before'] = sorted(loaded_before)
    state.setdefault('newly_loaded', [])
    state.setdefault('reloaded', [])
    state['previous_states'] = {name: enforce_state(loaded_before, name)
                                for name in PROFILES}
    paths = {name: real_target(target_root, f'/etc/apparmor.d/{name}') for name in PROFILES}
    for name in PROFILES:
        previous = state['previous_states'][name]
        host.apparmor_load(paths[name])
        if previous is None:
            state['newly_loaded'].append(name)
        else:
            state['reloaded'].append(name)
        repairs.append({'path': f'/etc/apparmor.d/{name}',
                        'action': 'profile-reload' if previous else 'profile-load',
                        'from': previous or 'not-loaded', 'to': 'enforce'})
    loaded_after = host.loaded_profiles()
    for name in PROFILES:
        if enforce_state(loaded_after, name) != 'enforce':
            raise Hold('profile-not-enforced')
    state['enforced'] = list(PROFILES)
    return state


def start_services(host, services_state, repairs) -> dict:
    services_state.setdefault('attempted', [])
    services_state.setdefault('failed', [])
    reload = host.systemctl('daemon-reload')
    if reload.returncode != 0:
        services_state['failed'].append('daemon-reload')
        raise Hold('daemon-reload')
    started = []
    restarted = []
    for role, unit in SERVICE_UNITS:
        was_active = host.service_active(unit)
        was_enabled = host.service_enabled(unit)
        services_state['attempted'].append(unit)
        if role == 'production':
            enabled = host.systemctl('enable', unit)
            if enabled.returncode != 0:
                services_state['failed'].append(unit)
                raise Hold('service-enable')
            if not host.service_enabled(unit):
                services_state['failed'].append(unit)
                raise Hold('service-not-enabled')
            if not was_enabled:
                repairs.append({'path': unit, 'action': 'service-enable',
                                'from': 'disabled', 'to': 'enabled'})
        restart = host.systemctl('restart', unit)
        if restart.returncode != 0:
            services_state['failed'].append(unit)
            raise Hold('service-restart')
        if not host.service_active(unit):
            services_state['failed'].append(unit)
            raise Hold('service-not-active')
        if was_active:
            restarted.append(unit)
        else:
            started.append(unit)
        repairs.append({'path': unit, 'action': 'service-restart',
                        'from': 'active' if was_active else 'inactive', 'to': 'active'})
    services_state['started'] = started
    services_state['restarted'] = restarted
    return services_state


def verify_services(host, binding, matrix) -> dict:
    for role, unit in SERVICE_UNITS:
        profile = binding['services'][role]['apparmor_profile']
        if not host.service_active(unit):
            raise Hold('service-not-active')
        observed = host.service_apparmor(unit)
        if observed != profile:
            raise Hold('unit-attachment')
        if role == 'production' and not host.service_enabled(unit):
            raise Hold('service-not-enabled')
    return {role: {'unit': unit,
                   'profile': binding['services'][role]['apparmor_profile'],
                   'state': 'active',
                   'enabled': host.service_enabled(unit)}
            for role, unit in SERVICE_UNITS}


def rollback_runtime(host, profiles_state, services_state, target_root='/') -> dict:
    stopped = []
    for unit in reversed(services_state.get('started', [])):
        try:
            host.systemctl('stop', unit)
            stopped.append(unit)
        except Exception:
            stopped.append('failed')
    unloaded = []
    for name in reversed(profiles_state.get('newly_loaded', [])):
        try:
            host.apparmor_unload(real_target(pathlib.Path(target_root), f'/etc/apparmor.d/{name}'))
            unloaded.append(name)
        except Exception:
            unloaded.append('failed')
    return {'stopped': stopped, 'unloaded': unloaded}


# --------------------------------------------------------------------------------------
# Receipt
# --------------------------------------------------------------------------------------
def activation_summary(pins, report, report_sha, evidence_summary, repairs,
                       services_state, profiles_state, inventory_before,
                       inventory_after, fixtures_before, fixtures_after,
                       route, app_state, post_cleanup, package_sha, mode) -> dict:
    return {
        'schema': SCHEMA,
        'artifact': ARTIFACT,
        'version': VERSION,
        'status': STATUS_ACTIVATED,
        'rc': 0,
        'activation_only': True,
        'not_gate2_pass': True,
        'note': ACTIVATION_ONLY_NOTE,
        'mode': mode,
        'operation': 'activation' if mode == 'activation' else 'verify-only',
        'activation_stage': ('pre-release-confinement' if mode == 'activation'
                             else 'post-activation-verification'),
        'next_stage': ('separately authorized application release after the documented '
                       'Stage 7 configuration/secret provisioning'),
        'scope': {
            'installs': 'pinned confinement profiles, units and runtime files',
            'does_not_install': ('the WPG application, database, secrets, protected '
                                 'configuration or public route'),
            'application_precondition': 'not-required-for-pre-release-confinement',
        },
        'application': app_state,
        'application_observation_stage': ('before-fixture-cleanup'
                                          if mode == 'activation'
                                          else 'post-activation-verification'),
        'package': {
            'version': pins['package_version'],
            'tree': pins['package_tree'],
            'sha256sums': pins['package_sha256sums'],
            'binding': pins['binding_json'],
            'matrix': pins['tools']['matrix'],
            'tree_recomputed': package_sha,
        },
        'host': {
            'hostname': pins['host']['hostname'],
            'machine_id_sha256': pins['host']['machine_id_sha256'],
        },
        'gate2': {
            'gate_result': 'HOLD',
            'failure_code': report['failure_code'],
            'causes': evidence_summary['causes'],
            'report_sha256': report_sha,
            'evidence_basename': pathlib.Path(report['evidence_path']).name,
            'audit_coverage_gap': evidence_summary['audit_coverage_gap'],
            'audit_attribution': 'not_claimed',
            'prior_evidence_pin': evidence_summary['prior_evidence_pin'],
            'report_reevaluated_profiles': [
                r['profile'] for r in evidence_summary['profiles']
                if r.get('report_reevaluated')],
            'evidence_package_versions': sorted({r.get('evidence_package_version', 'UNKNOWN')
                                                 for r in evidence_summary['profiles']}),
            'prior_evidence_package_versions': sorted({
                r.get('evidence_package_version', 'UNKNOWN')
                for r in evidence_summary['profiles']
                if r.get('evidence_package_version') not in (None, '', pins['package_version'])
            }),
            'lower_assurance_acknowledgments': [
                {'profile': r['profile'], 'ack_sha256': r['ack_sha256'],
                 'ids': r['acknowledged_ids']}
                for r in evidence_summary['profiles'] if r.get('ack_sha256')
            ],
            'probe_rerun': False,
            'records_fabricated': False,
            'profiles': evidence_summary['profiles'],
        },
        'assurance': {
            'level': 'activation-only-lower-assurance',
            'gate2_pass': False,
            'causes': evidence_summary['causes'],
            'per_call_apparmor_attribution': 'not_claimed',
            'ptrace_attribution': ('unproven' if any(
                r.get('ptrace_attribution') == 'unproven'
                for r in evidence_summary['profiles']) else 'not_claimed'),
            'lexical_symlink_bindings': sum(
                int(r.get('lexical_bindings', 0)) for r in evidence_summary['profiles']),
            'lower_assurance_profiles': [
                r['profile'] for r in evidence_summary['profiles']
                if r.get('level') == 'lower-assurance-audit-coverage'],
            'prior_evidence_pin_validated': True,
            'audit_coverage_gap_visible': bool(evidence_summary['audit_coverage_gap']),
            'runtime_evidence_profiles': [r['profile'] for r in evidence_summary['profiles']],
        },
        'profiles': profiles_state,
        'services': services_state,
        'inventory_before': inventory_before,
        'inventory_after': inventory_after,
        'post_cleanup': post_cleanup,
        'route': route,
        'fixtures': {'before': fixtures_before, 'after': fixtures_after},
        'repairs': repairs,
    }


def assert_no_gate_pass(report: dict) -> None:
    """Fail closed if a success receipt could be mistaken for a Gate 2 result."""
    if report.get('status') != STATUS_ACTIVATED:
        raise Hold('receipt-status')
    if report.get('activation_only') is not True or report.get('not_gate2_pass') is not True:
        raise Hold('receipt-shape')
    if 'overall_pass' in report or 'gate_pass' in report:
        raise Hold('receipt-shape')
    if str(report.get('gate2', {}).get('gate_result')) != 'HOLD':
        raise Hold('receipt-shape')
    text = json.dumps(report, sort_keys=True)
    for label in FORBIDDEN_TEXT:
        if label in text:
            raise Hold('receipt-shape')
    if re.search(r'\bPASS\b', text):
        raise Hold('receipt-shape')
    if re.search(r'"(?:gate_result|status)"\s*:\s*"PASS', text):
        raise Hold('receipt-shape')


def write_receipt(host, evidence, report) -> pathlib.Path:
    assert_no_gate_pass(report)
    path = evidence / 'activation-receipt.json'
    data = canonical_json(report)
    host.write_new(path, data, 0o600)
    host.chmod(path, 0o600)
    return path


def refusal_report(code, evidence, mutations, cleanup, rc=1) -> dict:
    return {
        'schema': SCHEMA,
        'artifact': ARTIFACT,
        'version': VERSION,
        'status': STATUS_REFUSED,
        'rc': rc,
        'activation_only': True,
        'not_gate2_pass': True,
        'note': ACTIVATION_ONLY_NOTE,
        'failure_code': code,
        'evidence_path': str(evidence) if evidence else '',
        'mutations': mutations,
        'cleanup': cleanup,
    }


# --------------------------------------------------------------------------------------
# Main state machine
# --------------------------------------------------------------------------------------
def _parse(argv):
    parser = argparse.ArgumentParser(
        description='Install and activate the pinned WPG production confinement stack '
                    '(activation-only; never Gate 2 acceptance).')
    parser.add_argument('--package-dir', required=True)
    parser.add_argument('--gate2-report', required=True)
    parser.add_argument('--evidence-envelope', required=True)
    parser.add_argument('--route-closure-evidence', required=True)
    parser.add_argument('--app-release-sha', default=None,
                        help='optional exact 40-hex application release SHA; the current '
                             'release target name must match it')
    parser.add_argument('--production-env-file',
                        default=str(APP_ENV_FILE),
                        help='existing protected production environment file; only metadata '
                             'is checked and its contents are never read or logged')
    parser.add_argument('--verify-only', action='store_true',
                        help='verify only an already activated system; refuses while '
                             'acceptance fixtures remain')
    parser.add_argument('--owner-audit-coverage-ack', action='append', default=[],
                        help='exact lower-assurance audit-coverage acknowledgment printed by the '
                             'pinned 1.0.24 verifier; repeat once per acknowledged profile. It is a '
                             'HOLD record only and never a Gate 2 PASS')
    return parser.parse_args(argv)


def _new_evidence(host, envelope: pathlib.Path) -> pathlib.Path:
    host.require_rootonly_dir(envelope)
    stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    path = envelope / ('production-activation-' + stamp + '-' + secrets.token_hex(3))
    host.mkdir(path, 0o700)
    host.chmod(path, 0o700)
    info = host.lstat(path)
    if stat_problems(info, mode=0o700, regular=False):
        raise Hold('evidence-dir')
    return path


def main(argv=None, host=None, stream=None, target_root='/') -> int:
    global HOST
    HOST = host or RealHost()
    args = _parse(argv)
    stream = stream or sys.stdout
    evidence = None
    repairs = []
    mutations = {'files': False, 'profiles': [], 'services': [],
                 'rollback': 'none'}
    cleanup = {'attempted': False, 'fixtures_removed': False, 'verified': False}
    post_cleanup = None
    package = pathlib.Path(args.package_dir)
    envelope = pathlib.Path(args.evidence_envelope)
    route_path = pathlib.Path(args.route_closure_evidence)
    try:
        if HOST.euid() != 0:
            raise Hold('not-root')
        pins = verify_bundle()
        if HOST.hostname() != pins['host']['hostname']:
            raise Hold('host-identity')
        if HOST.machine_id_sha256() != pins['host']['machine_id_sha256']:
            raise Hold('machine-id-pin')
        report = validate_gate2_report(HOST, pathlib.Path(args.gate2_report))
        report_sha = json_sha256(report)
        binding = validate_package(package, pins, HOST)
        matrix_text = HOST.read_text(package / 'acceptance/matrix.json')
        matrix = json.loads(matrix_text)
        if set(matrix.get('profiles', {})) != set(PROFILES):
            raise Hold('matrix-profile-set')
        prior_problems = prior_evidence_problems(matrix, pins)
        if prior_problems:
            raise Hold(prior_problems[0])
        route = validate_route_closure(HOST, route_path, envelope)
        verifier = load_verifier(package)
        evidence_summary = validate_gate2_evidence(HOST, report, package, matrix,
                                                   matrix_text, verifier,
                                                   args.owner_audit_coverage_ack,
                                                   matrix.get('prior_evidence', []))
        evidence = _new_evidence(HOST, envelope)
        package_sha = git_tree_oid(package)
        repairs_path = evidence / 'activation-repairs.json'

        fixtures = fixture_state(HOST, package, package / 'acceptance/matrix.json', matrix)
        if fixtures['exact'] and fixtures['rc'] == 1:
            mode = 'activation'
        elif fixtures['empty'] and fixtures['rc'] == 0:
            mode = 'post'
        else:
            raise Hold('fixtures-before')
        if args.verify_only and mode != 'post':
            raise Hold('verify-only-requires-post')
        if args.app_release_sha is not None and not APP_RELEASE_SHA.fullmatch(
                args.app_release_sha):
            raise Hold('app-release-sha')
        if mode == 'activation' and args.app_release_sha is not None:
            raise Hold('app-release-sha')
        app_state = inspect_application(HOST, APP_CURRENT,
                                        pathlib.Path(args.production_env_file), mode,
                                        args.app_release_sha)
        preflight_installed_files(HOST, package, binding, target_root)

        if mode == 'activation':
            fixtures_before = validate_fixtures_before(
                HOST, package, package / 'acceptance/matrix.json', matrix)
            before_doc = HOST.collect_inventory(package,
                                                package / 'acceptance/matrix.json',
                                                evidence, 'before')
            before_phase = 'post' if production_unit_present(before_doc, matrix) else 'pre'
            inventory_before = validate_inventory(HOST, matrix, matrix_text, before_doc,
                                                  before_phase, verifier, app_state, mode)
        else:
            if not args.verify_only:
                validate_installed_files(HOST, package, binding, target_root,
                                         require_present=True)
                loaded = HOST.loaded_profiles()
                for name in PROFILES:
                    if enforce_state(loaded, name) != 'enforce':
                        raise Hold('profile-not-enforced')
                verify_services(HOST, binding, matrix)
                raise Hold('already-activated')
            fixtures_before = fixtures
            before_doc = HOST.collect_inventory(package,
                                                package / 'acceptance/matrix.json',
                                                evidence, 'verify-before')
            inventory_before = validate_inventory(HOST, matrix, matrix_text, before_doc,
                                                  'post', verifier, app_state, mode)

        if mode == 'post':
            validate_installed_files(HOST, package, binding, target_root, require_present=True)
            loaded = HOST.loaded_profiles()
            for name in PROFILES:
                if enforce_state(loaded, name) != 'enforce':
                    raise Hold('profile-not-enforced')
            services_state = verify_services(HOST, binding, matrix)
            after_doc = HOST.collect_inventory(package,
                                               package / 'acceptance/matrix.json',
                                               evidence, 'verify-after')
            inventory_after = validate_inventory(HOST, matrix, matrix_text, after_doc,
                                                 'post', verifier, app_state, mode)
            fixtures_after = validate_fixtures_after(
                HOST, package, package / 'acceptance/matrix.json', matrix)
            profiles_state = {'enforced': list(PROFILES), 'newly_loaded': []}
            post_cleanup = {'services': services_state,
                            'profiles_enforced': list(PROFILES),
                            'inventory': inventory_after,
                            'installed_files': {'files': len(binding['installed_files']),
                                                'exact': True}}
        else:
            mutations['files'] = True
            try:
                install = install_installed_files(HOST, package, binding, target_root,
                                                  repairs)
            except BaseException:
                mutations['rollback'] = 'files'
                raise
            transaction = install['transaction']
            try:
                validate_installed_files(HOST, package, binding, target_root,
                                         require_present=True)
                profiles_state = {'newly_loaded': [], 'reloaded': [],
                                  'previous_states': {}}
                load_profiles(HOST, target_root, repairs, profiles_state)
                mutations['profiles'] = list(profiles_state['newly_loaded'])
                services_state = {}
                start_services(HOST, services_state, repairs)
                mutations['services'] = (list(services_state['started'])
                                         + list(services_state['restarted']))
                verify_services(HOST, binding, matrix)
                after_doc = HOST.collect_inventory(package,
                                                   package / 'acceptance/matrix.json',
                                                   evidence, 'after')
                inventory_after = validate_inventory(HOST, matrix, matrix_text, after_doc,
                                                     'post', verifier, app_state, mode)
                # Fixtures must still be the exact canary set immediately before cleanup.
                validate_fixtures_before(HOST, package,
                                         package / 'acceptance/matrix.json', matrix)
                cleanup['attempted'] = True
                rc, result = HOST.fixtures_remove(package,
                                                  package / 'acceptance/matrix.json')
                if rc != 0 or not isinstance(result, dict) or result.get('left'):
                    raise Hold('fixture-cleanup')
                fixtures_after = validate_fixtures_after(
                    HOST, package, package / 'acceptance/matrix.json', matrix)
                cleanup['fixtures_removed'] = True
                # B4: cleanup changes the host. Re-prove the final runtime state before
                # any DEPLOY_ACTIVATED receipt is written.
                final_loaded = HOST.loaded_profiles()
                for name in PROFILES:
                    if enforce_state(final_loaded, name) != 'enforce':
                        raise Hold('profile-not-enforced')
                final_services = verify_services(HOST, binding, matrix)
                final_doc = HOST.collect_inventory(package,
                                                   package / 'acceptance/matrix.json',
                                                   evidence, 'post-cleanup')
                final_inventory = validate_inventory(HOST, matrix, matrix_text, final_doc,
                                                     'post', verifier, app_state, mode)
                final_installed = validate_installed_files(
                    HOST, package, binding, target_root, require_present=True)
                post_cleanup = {'services': final_services,
                                'profiles_enforced': list(PROFILES),
                                'inventory': final_inventory,
                                'installed_files': final_installed}
                cleanup['verified'] = True
            except BaseException:
                state = services_state if 'services_state' in locals() else {}
                if 'profiles_state' in locals():
                    mutations['profiles'] = (list(profiles_state.get('newly_loaded', []))
                                             + list(profiles_state.get('reloaded', [])))
                mutations['services'] = list(state.get('attempted', []))
                mutations['services_failed'] = list(state.get('failed', []))
                touched = bool(state.get('attempted') or state.get('started')
                               or state.get('restarted'))
                if touched:
                    # Never remove files or unload profiles that a running service may
                    # be using. The refusal records the partial service mutation and the
                    # deferred rollback for the operator; a later verified run can repair.
                    mutations['rollback'] = 'deferred-services-touched'
                else:
                    rollback_runtime(HOST,
                                     profiles_state if 'profiles_state' in locals() else {},
                                     state, target_root)
                    transaction.rollback()
                    mutations['rollback'] = 'files'
                raise

        if repairs:
            HOST.write_new(repairs_path, canonical_json({'schema': SCHEMA,
                                                         'repairs': repairs}), 0o600)
            HOST.chmod(repairs_path, 0o600)
        receipt = activation_summary(
            pins, report, report_sha, evidence_summary, repairs, services_state,
            profiles_state, inventory_before, inventory_after, fixtures_before,
            fixtures_after, route, app_state, post_cleanup, package_sha, mode)
        receipt['evidence_path'] = str(evidence)
        write_receipt(HOST, evidence, receipt)
        print('__WPCG_ACTIVATION_REPORT__:'
              + json.dumps(receipt, sort_keys=True, separators=(',', ':')), file=stream)
        print(STATUS_ACTIVATED, file=stream)
        return 0
    except Hold as exc:
        report = refusal_report(exc.code, evidence, mutations, cleanup)
        if evidence is not None:
            try:
                HOST.write_new(evidence / 'activation-refused.json',
                               canonical_json(report), 0o600)
                HOST.chmod(evidence / 'activation-refused.json', 0o600)
            except Exception:
                pass
        print('__WPCG_ACTIVATION_REPORT__:'
              + json.dumps(report, sort_keys=True, separators=(',', ':')), file=stream)
        return 1
    except Exception:
        report = refusal_report('unhandled', evidence, mutations, cleanup, rc=2)
        if evidence is not None:
            try:
                HOST.write_new(evidence / 'activation-refused.json',
                               canonical_json(report), 0o600)
                HOST.chmod(evidence / 'activation-refused.json', 0o600)
            except Exception:
                pass
        print('__WPCG_ACTIVATION_REPORT__:'
              + json.dumps(report, sort_keys=True, separators=(',', ':')), file=stream)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
