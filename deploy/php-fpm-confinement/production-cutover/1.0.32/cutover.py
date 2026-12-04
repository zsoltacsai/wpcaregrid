#!/usr/bin/python3
"""Root-console cutover for the pinned 1.0.31 security profiles.

This is a versioned, reversible *source* cutover path. It installs the six exact
1.0.31 AppArmor files and the four exact 1.0.30 service files, reloads the five
profiles from those installed bytes, restarts the two existing production
services, and attests that the kernel holds the policy compiled from the
installed source. It never opens a route, never provisions or reads a secret,
never contacts the network, never writes the production DB policy, and never
enables the production helper profile.

Prerequisites are measured *before* the first mutation. The helper 2.1.21
install and its pinned BPF filter must already be present and disabled; this
tool refuses to start the cutover otherwise. The production-scope DB anchor and
composite acceptance are deliberately **not** prerequisites here: they are
production-proof inputs, and requiring them before the profile cutover would be
a chicken/egg gate. Their absence is recorded and the helper stays disabled.

Modes:

* ``preflight`` — read-only. Prints the measured plan, its SHA-256 and the exact
  ``--owner-authorization`` token needed by ``install``.
* ``install`` — runs the same preflight, then backup, install, reload, restart,
  attest and verify. Any failure after mutation invokes the same rollback path.
* ``verify`` — read-only post-cutover verification against the saved receipt.
* ``rollback`` — restores the exact previous bytes/metadata recorded before the
  cutover, reloads them and restarts the services that were active before it.

Closed refusal codes are printed; paths, file contents and credential material
are never printed. The evidence directory stores only allow-listed metadata,
file hashes and exact copies of the managed profile/service files.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import pathlib
import re
import secrets
import stat
import subprocess
import sys
import time
from dataclasses import dataclass

sys.dont_write_bytecode = True

ARTIFACT = 'wpcg-production-cutover'
VERSION = '1.0.32'
SCHEMA = 1
STATUS_PREFLIGHT_READY = 'CUTOVER_PREFLIGHT=READY'
STATUS_PREFLIGHT_BLOCKED = 'CUTOVER_PREFLIGHT=BLOCKED'
STATUS_INSTALLED = 'CUTOVER=VERIFIED'
STATUS_REFUSED = 'CUTOVER=REFUSED'
STATUS_ROLLED_BACK = 'CUTOVER_ROLLBACK=VERIFIED'
STATUS_ROLLBACK_BLOCKED = 'CUTOVER_ROLLBACK=BLOCKED'

BUNDLE_FILES = {'cutover.py', 'PINS.json', 'README.md'}
SHA256_RE = re.compile(r'[0-9a-f]{64}\Z')
MAX_JSON_BYTES = 4 * 1024 * 1024
PROFILE_NAMES = (
    'wpcaregrid-nginx',
    'wpcaregrid-php-fpm-production',
    'wpcaregrid-php-cli-production-build',
    'wpcaregrid-php-cli-production-deploy',
    'wpcaregrid-php-cli-production-phase2b',
)
SERVICE_PROFILE_NAMES = ('wpcaregrid-nginx', 'wpcaregrid-php-fpm-production')
CLI_LABELS = tuple(name + ' (enforce)' for name in (
    'wpcaregrid-php-cli-production-build',
    'wpcaregrid-php-cli-production-deploy',
    'wpcaregrid-php-cli-production-phase2b',
))
STACK_PREFIX = 'unconfined//&'
SERVICE_UNITS = {
    'production': 'wpcaregrid-production-php8.5-fpm.service',
    'nginx': 'nginx.service',
}
FPM_PROFILE = 'wpcaregrid-php-fpm-production'
NGINX_PROFILE = 'wpcaregrid-nginx'
FPM_UNIT = SERVICE_UNITS['production']
NGINX_UNIT = SERVICE_UNITS['nginx']
APPARMOR_POLICY_ROOT = pathlib.Path('/sys/kernel/security/apparmor/policy/profiles')
APPARMOR_POLICY_BASE = pathlib.Path('/sys/kernel/security/apparmor/policy')
APPARMOR_PROFILES = pathlib.Path('/sys/kernel/security/apparmor/profiles')
PARSER = '/usr/sbin/apparmor_parser'
SYSTEMCTL = '/usr/bin/systemctl'
ZSTD = '/usr/bin/zstd'
PROC = pathlib.Path('/proc')
PARSER_ZSTD_CONTAINER = b'\x01\x03\x00\x00\x00\x00\x00\x00'
ZSTD_MAGIC = b'\x28\xb5\x2f\xfd'


class CutoverRefused(Exception):
    """One closed refusal code. Never contains a path or secret."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def sha256_file_or_none(path: pathlib.Path) -> str | None:
    try:
        return sha256_file(path)
    except OSError:
        return None


def canonical_json(data) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(',', ':')).encode('utf-8')


def digest(data) -> str:
    return sha256_bytes(canonical_json(data))


def read_bytes_nofollow(path: pathlib.Path, maximum: int = MAX_JSON_BYTES) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > maximum:
            raise CutoverRefused('file-not-regular-or-too-large')
        chunks = []
        total = 0
        while True:
            block = os.read(fd, 1024 * 1024)
            if not block:
                return b''.join(chunks)
            total += len(block)
            if total > maximum:
                raise CutoverRefused('file-not-regular-or-too-large')
            chunks.append(block)
    finally:
        os.close(fd)


def read_text_nofollow(path: pathlib.Path, maximum: int = MAX_JSON_BYTES) -> str:
    return read_bytes_nofollow(path, maximum).decode('utf-8')


def parse_sums(text: str) -> dict:
    declared = {}
    for row in text.splitlines():
        if not row:
            continue
        parts = row.split('  ', 1)
        if len(parts) != 2 or not SHA256_RE.fullmatch(parts[0]):
            raise CutoverRefused('checksum-manifest')
        name = parts[1]
        if name in declared or name.startswith('/') or '..' in pathlib.PurePosixPath(name).parts:
            raise CutoverRefused('checksum-manifest')
        declared[name] = parts[0]
    return declared


def tree_oid(root: pathlib.Path) -> str:
    """Recompute the Git SHA-1 tree object from exact bytes and executable bits."""
    def build(directory: pathlib.Path) -> bytes:
        entries = []
        for child in sorted(directory.iterdir(), key=lambda item: item.name):
            if child.name == '__pycache__' or child.suffix == '.pyc':
                continue
            info = os.lstat(child)
            if stat.S_ISLNK(info.st_mode):
                raise CutoverRefused('source-symlink')
            if stat.S_ISDIR(info.st_mode):
                mode = b'40000'
                oid = build(child)
                name = os.fsencode(child.name) + b'/'
            elif stat.S_ISREG(info.st_mode):
                mode = b'100755' if stat.S_IMODE(info.st_mode) & 0o111 else b'100644'
                content = child.read_bytes()
                oid = hashlib.sha1(b'blob ' + str(len(content)).encode('ascii')
                                   + b'\0' + content).digest()
                name = os.fsencode(child.name)
            else:
                raise CutoverRefused('source-type')
            entries.append((name, mode + b' ' + os.fsencode(child.name) + b'\0' + oid))
        payload = b''.join(item for _, item in sorted(entries, key=lambda row: row[0]))
        return hashlib.sha1(b'tree ' + str(len(payload)).encode('ascii') + b'\0' + payload).digest()

    return build(root).hex()


@dataclass(frozen=True)
class Metadata:
    uid: int
    gid: int
    mode: int
    nlink: int
    kind: str
    dev: int
    ino: int
    ctime_ns: int
    size: int


def metadata(path: pathlib.Path) -> Metadata:
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode):
        kind = 'symlink'
    elif stat.S_ISREG(info.st_mode):
        kind = 'file'
    elif stat.S_ISDIR(info.st_mode):
        kind = 'dir'
    else:
        kind = 'other'
    return Metadata(info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), info.st_nlink,
                    kind, info.st_dev, info.st_ino, info.st_ctime_ns, info.st_size)


def metadata_problems(path: pathlib.Path, *, kind: str = 'file', mode: int | None = None,
                      owner: tuple | None = (0, 0), single_link: bool = True) -> list:
    problems = []
    try:
        info = metadata(path)
    except OSError:
        return ['missing']
    if info.kind != kind:
        problems.append('type')
    if info.kind == 'symlink':
        problems.append('symlink')
    if owner is not None and (info.uid, info.gid) != owner:
        problems.append('owner')
    if mode is not None and info.mode != mode:
        problems.append('mode')
    if single_link and kind == 'file' and info.nlink != 1:
        problems.append('hardlink')
    return problems


def parent_chain_problems(path: pathlib.Path, stop: pathlib.Path | None = None) -> list:
    """Every existing ancestor must be a root-owned, non-writable, non-symlink dir."""
    problems = []
    current = path if path.is_dir() else path.parent
    stop = stop or pathlib.Path('/')
    while True:
        try:
            info = metadata(current)
        except OSError:
            return problems + ['missing']
        if info.kind != 'dir':
            problems.append('ancestor-type')
        if info.kind == 'symlink':
            problems.append('ancestor-symlink')
        if (info.uid, info.gid) != (0, 0):
            problems.append('ancestor-owner')
        if info.mode & 0o022:
            problems.append('ancestor-writable')
        if current == stop or current == current.parent:
            break
        current = current.parent
    return sorted(set(problems))


def bundle_problems(root: pathlib.Path, require_owner: bool = True) -> list:
    problems = []
    try:
        info = metadata(root)
        if info.kind != 'dir':
            return ['bundle-type']
        if require_owner and (info.uid, info.gid) != (0, 0):
            problems.append('bundle-owner')
        if require_owner and info.mode != 0o755:
            problems.append('bundle-mode')
        sums_path = root / 'SHA256SUMS'
        declared = parse_sums(read_text_nofollow(sums_path, 65536))
        actual = {p.name for p in root.iterdir()
                  if p.name != '__pycache__' and p.suffix != '.pyc'} - {'SHA256SUMS'}
        if set(declared) != BUNDLE_FILES or actual != BUNDLE_FILES:
            problems.append('bundle-file-set')
        for name, expected in declared.items():
            path = root / name
            if metadata_problems(path, mode=0o755 if name == 'cutover.py' else 0o644,
                                 owner=(0, 0) if require_owner else None,
                                 single_link=True):
                problems.append('bundle-file-metadata')
            if sha256_file(path) != expected:
                problems.append('bundle-file-hash')
        pins = json.loads(read_text_nofollow(root / 'PINS.json', 65536))
        if pins.get('schema') != SCHEMA or pins.get('artifact') != ARTIFACT \
                or pins.get('version') != VERSION:
            problems.append('bundle-pins')
    except (OSError, ValueError, CutoverRefused):
        problems.append('bundle-read')
    return sorted(set(problems))


def load_pins(root: pathlib.Path, require_owner: bool = True) -> dict:
    if bundle_problems(root, require_owner=require_owner):
        raise CutoverRefused('bundle-pin')
    return json.loads(read_text_nofollow(root / 'PINS.json', 65536))


def package_problems(package: pathlib.Path, pin: dict,
                     require_owner: bool = True) -> list:
    """Exact staged-source validation; no target path is written.

    The immutable Git tree and ``SHA256SUMS`` pins are the file-set authority. A
    local worktree may contain ignored ``__pycache__`` directories; they are not
    part of the pinned tree and are skipped here exactly as in the tree digest.
    """
    problems = []
    try:
        info = metadata(package)
        if info.kind != 'dir':
            return ['package-type']
        if require_owner and (info.uid, info.gid) != (0, 0):
            problems.append('package-owner')
        if require_owner and info.mode != 0o755:
            problems.append('package-mode')
        declared = parse_sums(read_text_nofollow(package / 'SHA256SUMS'))
        actual = set()
        for base, dirnames, filenames in os.walk(package, topdown=True, followlinks=False):
            base_path = pathlib.Path(base)
            for name in list(dirnames):
                child = base_path / name
                if name == '__pycache__':
                    dirnames.remove(name)
                    continue
                if metadata_problems(child, kind='dir', mode=0o755,
                                     owner=(0, 0) if require_owner else None,
                                     single_link=False):
                    problems.append('package-dir-metadata')
                actual.add(child.relative_to(package).as_posix() + '/')
            for name in filenames:
                if name.endswith('.pyc'):
                    continue
                child = base_path / name
                rel = child.relative_to(package).as_posix()
                actual.add(rel)
                want_mode = 0o755 if stat.S_IMODE(os.lstat(child).st_mode) & 0o111 else 0o644
                if metadata_problems(child, mode=want_mode,
                                     owner=(0, 0) if require_owner else None):
                    problems.append('package-file-metadata')
        expected_dirs = set()
        for rel in declared:
            parent = pathlib.PurePosixPath(rel).parent
            while str(parent) != '.':
                expected_dirs.add(str(parent) + '/')
                parent = parent.parent
        if actual != set(declared) | expected_dirs | {'SHA256SUMS'}:
            problems.append('package-file-set')
        for rel, expected in declared.items():
            if sha256_file(package / rel) != expected:
                problems.append('package-file-hash')
                break
        if sha256_file(package / 'SHA256SUMS') != pin['sha256sums_sha256']:
            problems.append('package-sums')
        if tree_oid(package) != pin['package_tree']:
            problems.append('package-tree')
        if 'contract_sha256' in pin and sha256_file(package / 'contract.json') != pin['contract_sha256']:
            problems.append('package-contract')
    except (OSError, ValueError, CutoverRefused):
        problems.append('package-read')
    return sorted(set(problems))


def normalize_zstd_container(data: bytes) -> bytes:
    if not pathlib.Path(ZSTD).is_file():
        raise CutoverRefused('zstd-missing')
    if data.startswith(ZSTD_MAGIC):
        proc = subprocess.run([ZSTD, '-d', '-q', '--stdout'], input=data,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=30, check=False)
        if proc.returncode != 0 or proc.stderr:
            raise CutoverRefused('policy-decompress')
        return proc.stdout
    if data.startswith(PARSER_ZSTD_CONTAINER) and data[8:12] == ZSTD_MAGIC:
        proc = subprocess.run([ZSTD, '-d', '-q', '--stdout'], input=data[8:],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=30, check=False)
        if proc.returncode != 0 or proc.stderr:
            raise CutoverRefused('policy-decompress')
        return proc.stdout
    return data


def compile_policy(source: pathlib.Path, include_dir: pathlib.Path) -> bytes:
    if not pathlib.Path(PARSER).is_file():
        raise CutoverRefused('apparmor-parser-missing')
    proc = subprocess.run([PARSER, '--skip-cache', '--skip-read-cache', '--stdout',
                           '-I', str(include_dir), str(source)],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=60, check=False)
    if proc.returncode != 0 or proc.stderr:
        raise CutoverRefused('policy-compile')
    return normalize_zstd_container(proc.stdout)


def loaded_policy_dirs() -> dict:
    root = APPARMOR_POLICY_ROOT
    if not root.is_dir():
        raise CutoverRefused('policy-export-unavailable')
    found = {}
    for directory in sorted(root.iterdir()):
        try:
            name = (directory / 'name').read_text().strip()
            mode = (directory / 'mode').read_text().strip()
        except OSError:
            raise CutoverRefused('policy-export-unreadable') from None
        if name not in PROFILE_NAMES:
            continue
        if name in found:
            raise CutoverRefused('policy-export-duplicate')
        found[name] = (directory, mode)
    return found


def read_loaded_raw(directory: pathlib.Path) -> bytes:
    """Read the loaded policy blob, following the kernel's securityfs symlink.

    Recent AppArmor kernels expose ``<profile>/raw_data`` as a symlink into
    ``policy/raw_data/<id>/raw_data``. The target is resolved only inside the
    kernel policy tree; any other target is refused. On older kernels
    ``raw_data`` is already a regular file and is read without following links.
    """
    path = directory / 'raw_data'
    if not path.is_symlink():
        return read_bytes_nofollow(path)
    try:
        target = os.readlink(path)
    except OSError:
        raise CutoverRefused('policy-export-unreadable') from None
    if os.path.isabs(target):
        raise CutoverRefused('policy-export-unreadable')
    base = os.path.normpath(str(APPARMOR_POLICY_BASE))
    candidate = os.path.normpath(os.path.join(str(directory), target))
    if not candidate.startswith(base + os.sep):
        raise CutoverRefused('policy-export-unreadable')
    return read_bytes_nofollow(pathlib.Path(candidate))


def attest_loaded_source(name: str, source: pathlib.Path, include_dir: pathlib.Path) -> dict:
    """Prove the loaded kernel policy equals the compiled installed source."""
    loaded = loaded_policy_dirs()
    if name not in loaded:
        raise CutoverRefused('loaded-profile-missing')
    directory, mode = loaded[name]
    if mode != 'enforce':
        raise CutoverRefused('loaded-profile-not-enforce')
    raw = read_loaded_raw(directory)
    raw = normalize_zstd_container(raw)
    compiled = compile_policy(source, include_dir)
    if compiled != raw:
        raise CutoverRefused('loaded-source-policy-mismatch')
    return {
        'source_sha256': sha256_file(source),
        'compiled_sha256': sha256_bytes(compiled),
        'kernel_raw_sha256': sha256_bytes(raw),
        'revision': (directory / 'raw_abi').read_text().strip(),
        'mode': mode,
    }


def loaded_profile_names() -> set:
    try:
        text = APPARMOR_PROFILES.read_text(errors='replace')
    except OSError:
        raise CutoverRefused('apparmor-profile-list') from None
    names = set()
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        names.add(line.split(' ', 1)[0])
    return names


def process_label(pid: int) -> str:
    try:
        return (PROC / str(pid) / 'attr' / 'current').read_text(errors='replace').strip()
    except OSError:
        return ''


def cli_processes() -> list:
    """Only exact transient CLI labels, read from /proc — never process names."""
    found = []
    try:
        entries = list(PROC.iterdir())
    except OSError:
        raise CutoverRefused('proc-unavailable') from None
    for entry in entries:
        if not entry.name.isdigit():
            continue
        label = process_label(int(entry.name))
        if label in CLI_LABELS or label == STACK_PREFIX + CLI_LABELS[0] \
                or any(label == STACK_PREFIX + name for name in CLI_LABELS):
            found.append({'pid': int(entry.name), 'label': label})
    return sorted(found, key=lambda row: row['pid'])


def allowed_label(label: str, profile: str) -> bool:
    return label in (profile + ' (enforce)', STACK_PREFIX + profile + ' (enforce)')


def systemctl(*args) -> subprocess.CompletedProcess:
    return subprocess.run([SYSTEMCTL, *args], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=30, check=False)


def service_state(unit: str) -> dict:
    active = systemctl('is-active', '--quiet', unit).returncode == 0
    enabled = systemctl('is-enabled', '--quiet', unit).returncode == 0
    proc = systemctl('show', unit, '--property=MainPID', '--value')
    try:
        main_pid = int(proc.stdout.decode('ascii').strip() or '0')
    except ValueError:
        main_pid = 0
    return {'unit': unit, 'active': active, 'enabled': enabled, 'main_pid': main_pid}


def unit_attachments(unit: str) -> dict:
    fragment = systemctl('show', unit, '--property=FragmentPath', '--value')
    dropins = systemctl('show', unit, '--property=DropInPaths', '--value')
    apparmor = systemctl('show', unit, '--property=AppArmorProfile', '--value')
    return {
        'fragment_path': fragment.stdout.decode('utf-8', 'replace').strip(),
        'dropin_paths': dropins.stdout.decode('utf-8', 'replace').strip().split(),
        'apparmor_profile': apparmor.stdout.decode('utf-8', 'replace').strip(),
    }


def _helper_identity_candidates(helper: dict):
    """The reviewed helper identity first, then every explicitly pinned compatible one.

    A compatible identity is never a wildcard: every installed file hash, every
    policy pin and the artifact digest must match that exact record. Mixed
    identities (for example the reviewed entrypoint with the older contract) do
    not match any candidate and stay refused.
    """
    yield 'reviewed', helper
    for identity in helper.get('compatible_predecessor_identities') or ():
        yield identity['id'], identity


def _helper_identity_problems(identity: dict, policy: dict, helper_dir: pathlib.Path) -> list:
    problems = []
    for key in ('entrypoint_sha256', 'backend_sha256', 'transaction_module_sha256',
                'environment_contract_sha256', 'release_review_policy_sha256',
                'helper_artifact_sha256'):
        pin_key = 'artifact_sha256' if key == 'helper_artifact_sha256' else key
        if identity.get(pin_key) is None or policy.get(key) != identity[pin_key]:
            problems.append('helper-pin')
            break
    for rel, spec in identity['files'].items():
        path = helper_dir / rel
        if metadata_problems(path, kind='file', mode=spec['mode']):
            problems.append('helper-file-metadata')
        elif sha256_file(path) != spec['sha256']:
            problems.append('helper-file-hash')
    return problems


def helper_state(pins: dict) -> dict:
    helper = pins['helper']
    problems = []
    policy_path = pathlib.Path(helper['policy_path'])
    policy = None
    if not policy_path.exists():
        problems.append('helper-policy-missing')
    else:
        if metadata_problems(policy_path, kind='file', mode=0o644):
            problems.append('helper-policy-metadata')
        try:
            policy = json.loads(read_text_nofollow(policy_path, 65536))
        except (OSError, ValueError, CutoverRefused):
            problems.append('helper-policy-read')
    if policy is not None:
        if policy.get('schema') != 2 or policy.get('profile') != 'production':
            problems.append('helper-policy-schema')
        if policy.get('enabled') is not False:
            problems.append('helper-profile-enabled')
        if policy.get('privileged_invocation') != 'root-console-direct':
            problems.append('helper-invocation')
        for key in pins['helper']['must_be_null']:
            if policy.get(key) is not None:
                problems.append('helper-policy-not-null')
                break
    helper_dir = pathlib.Path(helper['install_dir'])
    if metadata_problems(helper_dir, kind='dir', mode=0o755, single_link=False):
        problems.append('helper-directory-metadata')
    identity = None
    if policy is not None:
        first_problems = None
        for identity_id, candidate in _helper_identity_candidates(helper):
            candidate_problems = _helper_identity_problems(candidate, policy, helper_dir)
            if first_problems is None:
                first_problems = candidate_problems
            if not candidate_problems:
                identity = identity_id
                break
        if identity is None:
            problems.extend(first_problems or ['helper-pin'])
    bpf = pathlib.Path(helper['seccomp_filter'])
    if metadata_problems(bpf, kind='file', mode=0o644):
        problems.append('helper-bpf-metadata')
    elif sha256_file(bpf) != helper['seccomp_sha256']:
        problems.append('helper-bpf-hash')
    sudoers = pathlib.Path('/etc/sudoers.d')
    if sudoers.is_dir():
        try:
            entries = list(sudoers.iterdir())
        except OSError:
            entries = []
        for child in entries:
            if child.name.startswith('wpcaregrid-production'):
                problems.append('production-sudoers-present')
                break
    if pathlib.Path(helper['inbox']).exists():
        problems.append('helper-inbox-present')
    return {
        'problems': sorted(set(problems)),
        'identity': identity,
        'enabled': policy.get('enabled') if isinstance(policy, dict) else None,
        'policy_present': policy is not None,
        'bpf_sha256': sha256_file(bpf) if bpf.is_file() else None,
    }


def classify_target(path: pathlib.Path, target_sha: str, previous: dict, mode: int) -> dict:
    try:
        info = metadata(path)
    except OSError:
        return {'state': 'absent', 'sha256': None, 'mode': None, 'uid': None, 'gid': None,
                'nlink': None}
    result = {'state': 'foreign', 'sha256': None, 'mode': info.mode, 'uid': info.uid,
              'gid': info.gid, 'nlink': info.nlink}
    if info.kind == 'symlink':
        result['state'] = 'symlink'
        return result
    if info.kind != 'file':
        result['state'] = 'type'
        return result
    if (info.uid, info.gid) != (0, 0) or info.mode != mode or info.nlink != 1:
        result['state'] = 'metadata'
        return result
    current = sha256_file(path)
    result['sha256'] = current
    if current == target_sha:
        result['state'] = 'target'
    elif previous.get(str(path)) == current:
        result['state'] = 'previous'
    return result


def target_files(pins: dict) -> list:
    rows = []
    for path, spec in pins['confinement']['files'].items():
        rows.append({'target': path, 'source': spec['source'], 'sha256': spec['sha256'],
                     'mode': spec['mode'], 'package': 'confinement'})
    for path, spec in pins['service_source']['files'].items():
        rows.append({'target': path, 'source': spec['source'], 'sha256': spec['sha256'],
                     'mode': spec['mode'], 'package': 'service_source'})
    return rows


def _safe_tree(path: pathlib.Path) -> str | None:
    if not path.is_dir():
        return None
    try:
        return tree_oid(path)
    except (OSError, CutoverRefused):
        return None


def inspect(pins: dict, bundle: pathlib.Path, package: pathlib.Path,
            service_package: pathlib.Path, *, require_owner: bool = True) -> dict:
    problems = []
    apparmor_param = pathlib.Path('/sys/module/apparmor/parameters/enabled')
    apparmor_enabled = False
    if apparmor_param.is_file():
        try:
            apparmor_enabled = apparmor_param.read_text().strip() == 'Y'
        except OSError:
            apparmor_enabled = False
    identity = {
        'euid': os.geteuid(),
        'uid': os.getuid(),
        'hostname': os.uname().nodename,
        'machine_id_sha256': sha256_file(pathlib.Path('/etc/machine-id')),
        'arch': os.uname().machine,
        'kernel': os.uname().release,
        'apparmor_enabled': apparmor_enabled,
        'parser_sha256': sha256_file(pathlib.Path(PARSER)) if pathlib.Path(PARSER).is_file() else None,
    }
    if identity['euid'] != 0 or identity['uid'] != 0:
        problems.append('not-root-console')
    for key in ('SUDO_UID', 'SUDO_GID', 'SUDO_USER', 'SUDO_COMMAND', 'PKEXEC_UID', 'DOAS_USER'):
        if key in os.environ:
            problems.append('delegated-privilege')
            break
    host = pins['host']
    if identity['hostname'] != host['hostname']:
        problems.append('hostname-mismatch')
    if identity['machine_id_sha256'] != host['machine_id_sha256']:
        problems.append('machine-id-mismatch')
    if identity['arch'] != host['arch']:
        problems.append('architecture-mismatch')
    if not identity['apparmor_enabled']:
        problems.append('apparmor-disabled')
    if identity['parser_sha256'] is None:
        problems.append('apparmor-parser-missing')
    if not pathlib.Path(ZSTD).is_file():
        problems.append('zstd-missing')

    for label, path, pin in (
            ('bundle', bundle, None),
            ('confinement-package', package, pins['confinement']),
            ('service-source', service_package, pins['service_source'])):
        if label == 'bundle':
            found = bundle_problems(path, require_owner=require_owner)
        else:
            found = package_problems(path, pin, require_owner=require_owner)
        if found:
            problems.extend(found)

    helper = helper_state(pins)
    problems.extend(helper['problems'])

    targets = []
    for row in target_files(pins):
        target = pathlib.Path(row['target'])
        chain = parent_chain_problems(target.parent)
        if chain:
            problems.extend(chain)
        state = classify_target(target, row['sha256'], pins['previous_state']['files'],
                                row['mode'])
        if state['state'] not in ('target', 'previous', 'absent'):
            problems.append('target-' + state['state'])
        targets.append({**row, **state})

    loaded = {}
    try:
        exported = loaded_policy_dirs()
        names = loaded_profile_names()
    except CutoverRefused as error:
        problems.append(error.code)
        exported, names = {}, set()
    apparmor_dir = pathlib.Path('/etc/apparmor.d')
    for name in PROFILE_NAMES:
        source_path = apparmor_dir / name
        if name in exported:
            try:
                loaded[name] = {'loaded': True,
                                **attest_loaded_source(name, source_path,
                                                       apparmor_dir)}
            except CutoverRefused as error:
                loaded[name] = {'loaded': True, 'error': error.code}
                problems.append(error.code)
        else:
            loaded[name] = {'loaded': False}
    for name in SERVICE_PROFILE_NAMES:
        if not loaded[name]['loaded']:
            problems.append('service-profile-not-loaded')

    cli = cli_processes()
    if cli:
        problems.append('production-cli-running')

    services = {}
    for role, unit in SERVICE_UNITS.items():
        state = service_state(unit)
        attachments = unit_attachments(unit)
        label = process_label(state['main_pid']) if state['main_pid'] > 0 and state['active'] else ''
        expected_profile = NGINX_PROFILE if role == 'nginx' else FPM_PROFILE
        if not state['active']:
            problems.append('service-inactive')
        if state['active'] and not label:
            problems.append('service-label-unreadable')
        if label and not allowed_label(label, expected_profile):
            problems.append('service-label-mismatch')
        if role == 'production':
            if attachments['fragment_path'] != '/etc/systemd/system/wpcaregrid-production-php8.5-fpm.service':
                problems.append('service-attachment')
        else:
            if '/etc/systemd/system/nginx.service.d/90-wpcaregrid-confinement.conf' \
                    not in attachments['dropin_paths']:
                problems.append('service-attachment')
        services[role] = {**state, **attachments, 'label': label,
                          'expected_profile': expected_profile}

    db_policy = pathlib.Path(pins['database_policy']['path'])
    db_anchor = {'present': db_policy.is_file(),
                 'sha256': sha256_file_or_none(db_policy) if db_policy.is_file() else None,
                 'required_for_cutover': False,
                 'consumption': 'DEFERRED_NOT_REQUIRED_FOR_CUTOVER'}

    return {
        'identity': identity,
        'packages': {
            'bundle': {'problems': bundle_problems(bundle, require_owner=require_owner)},
            'confinement': {'sha256sums_sha256': sha256_file_or_none(package / 'SHA256SUMS'),
                            'package_tree': _safe_tree(package),
                            'problems': package_problems(
                                package, pins['confinement'],
                                require_owner=require_owner)},
            'service_source': {'sha256sums_sha256': sha256_file_or_none(service_package / 'SHA256SUMS'),
                               'package_tree': _safe_tree(service_package),
                               'problems': package_problems(
                                   service_package, pins['service_source'],
                                   require_owner=require_owner)},
        },
        'helper': helper,
        'targets': targets,
        'loaded': loaded,
        'loaded_names': sorted(names),
        'cli': cli,
        'services': services,
        'database_anchor': db_anchor,
        'secret_access': 'NONE',
        'network_access': 'NONE',
        'route_changes': 'NONE',
        'problems': sorted(set(problems)),
    }


def plan_from_snapshot(snapshot: dict) -> dict:
    """Stable measured plan. No PID or ephemeral value is part of the token."""
    plan = {
        'schema': SCHEMA,
        'artifact': ARTIFACT,
        'version': VERSION,
        'host': {
            'hostname': snapshot['identity']['hostname'],
            'machine_id_sha256': snapshot['identity']['machine_id_sha256'],
            'arch': snapshot['identity']['arch'],
            'kernel': snapshot['identity']['kernel'],
            'parser_sha256': snapshot['identity']['parser_sha256'],
        },
        'packages': {
            'confinement_tree': snapshot['packages']['confinement']['package_tree'],
            'confinement_sums': snapshot['packages']['confinement']['sha256sums_sha256'],
            'service_tree': snapshot['packages']['service_source']['package_tree'],
            'service_sums': snapshot['packages']['service_source']['sha256sums_sha256'],
        },
        'helper': {'enabled': snapshot['helper']['enabled'],
                   'identity': snapshot['helper'].get('identity'),
                   'bpf_sha256': snapshot['helper']['bpf_sha256']},
        'targets': [{'target': row['target'], 'state': row['state'],
                     'sha256': row['sha256'], 'mode': row['mode']}
                    for row in snapshot['targets']],
        'loaded': {name: {'loaded': row['loaded'],
                          'source_sha256': row.get('source_sha256'),
                          'compiled_sha256': row.get('compiled_sha256')}
                   for name, row in snapshot['loaded'].items()},
        'services': {role: {'active': row['active'], 'enabled': row['enabled'],
                            'label': row['label'], 'unit': row['unit']}
                     for role, row in snapshot['services'].items()},
        'database_anchor': snapshot['database_anchor'],
        'secret_access': snapshot['secret_access'],
        'network_access': snapshot['network_access'],
        'route_changes': snapshot['route_changes'],
        'steps': [
            'require-helper-2.1.21-disabled-and-bpf',
            'recheck-no-production-cli',
            'backup-previous-exact-bytes-and-metadata',
            'install-six-1.0.31-profiles-and-four-1.0.30-service-files',
            'reload-five-profiles-from-installed-source',
            'attest-loaded-source-equals-installed-source',
            'daemon-reload-and-restart-existing-services',
            'verify-labels-installed-bytes-and-saved-receipt',
        ],
    }
    return plan


def evaluate(snapshot: dict, pins: dict) -> dict:
    plan = plan_from_snapshot(snapshot)
    plan_sha256 = digest(plan)
    return {
        'problems': list(snapshot['problems']),
        'plan': plan,
        'plan_sha256': plan_sha256,
        'authorization': 'CUTOVER-%s:%s' % (VERSION, plan_sha256),
        'ready': not snapshot['problems'],
    }


def atomic_write(path: pathlib.Path, data: bytes, mode: int = 0o644,
                 uid: int = 0, gid: int = 0) -> None:
    tmp = path.parent / ('.' + path.name + '.wpcg-' + secrets.token_hex(8))
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    try:
        os.fchmod(fd, mode)
        os.fchown(fd, uid, gid)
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
            os.unlink(tmp)
        except OSError:
            pass
        raise
    os.replace(tmp, path)
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def write_json(path: pathlib.Path, data) -> None:
    atomic_write(path, canonical_json(data) + b'\n', 0o600)


def ensure_state_root(root: pathlib.Path) -> None:
    chain = parent_chain_problems(root)
    if chain:
        raise CutoverRefused('state-root-chain')
    if not root.exists():
        os.mkdir(root, 0o700)
    if metadata_problems(root, kind='dir', mode=0o700, single_link=False):
        raise CutoverRefused('state-root-metadata')


class Lock:
    def __init__(self, path: pathlib.Path):
        self.path = path
        self.fd = None

    def __enter__(self):
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(self.fd)
            self.fd = None
            raise CutoverRefused('cutover-already-running') from None
        return self

    def __exit__(self, *exc):
        if self.fd is not None:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
            os.close(self.fd)
            self.fd = None


def run_id() -> str:
    return time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + '-' + secrets.token_hex(6)


def _backup(snapshot: dict, pins: dict, state_root: pathlib.Path, plan_sha256: str) -> dict:
    run = run_id()
    run_dir = state_root / 'runs' / run
    runs_root = state_root / 'runs'
    if not runs_root.exists():
        os.mkdir(runs_root, 0o700)
    if metadata_problems(runs_root, kind='dir', mode=0o700, single_link=False):
        raise CutoverRefused('state-runs-metadata')
    os.mkdir(run_dir, 0o700)
    os.chmod(run_dir, 0o700)
    os.mkdir(run_dir / 'files', 0o700)
    os.chmod(run_dir / 'files', 0o700)
    rows = []
    for index, row in enumerate(target_files(pins)):
        target = pathlib.Path(row['target'])
        current = next(item for item in snapshot['targets'] if item['target'] == row['target'])
        entry = {
            'target': row['target'],
            'source': row['source'],
            'target_sha256': row['sha256'],
            'original_sha256': current['sha256'],
            'mode': row['mode'],
            'state_before': current['state'],
            'existed': current['state'] != 'absent',
            'backup': None,
        }
        if current['state'] != 'absent':
            data = read_bytes_nofollow(target)
            if sha256_bytes(data) != current['sha256']:
                raise CutoverRefused('target-churn')
            backup_name = 'files/%03d' % index
            atomic_write(run_dir / backup_name, data, 0o600)
            entry['backup'] = backup_name
        rows.append(entry)
    loaded = {name: {'loaded': row['loaded'],
                     'source_sha256': row.get('source_sha256'),
                     'compiled_sha256': row.get('compiled_sha256')}
              for name, row in snapshot['loaded'].items()}
    services = {role: {'unit': row['unit'], 'active': row['active'],
                       'enabled': row['enabled']}
                for role, row in snapshot['services'].items()}
    manifest = {
        'schema': SCHEMA,
        'artifact': ARTIFACT,
        'version': VERSION,
        'run_id': run_dir.name,
        'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'plan_sha256': plan_sha256,
        'host': snapshot['identity'],
        'files': rows,
        'loaded': loaded,
        'services': services,
        'database_anchor': snapshot['database_anchor'],
    }
    write_json(run_dir / 'backup.json', manifest)
    state = {'schema': SCHEMA, 'run_id': run_dir.name, 'phase': 'backed-up',
             'plan_sha256': plan_sha256,
             'backup_sha256': sha256_file(run_dir / 'backup.json')}
    write_json(run_dir / 'state.json', state)
    write_json(state_root / 'latest.json', {'run_id': run_dir.name,
                                            'backup_sha256': state['backup_sha256'],
                                            'plan_sha256': plan_sha256})
    return {'run_dir': run_dir, 'manifest': manifest, 'state': state}


def update_phase(run_dir: pathlib.Path, phase: str) -> dict:
    state = json.loads(read_text_nofollow(run_dir / 'state.json', 65536))
    state['phase'] = phase
    state['updated_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    write_json(run_dir / 'state.json', state)
    return state


def source_path(pins: dict, row: dict, package: pathlib.Path,
                service_package: pathlib.Path) -> pathlib.Path:
    return (package if row['package'] == 'confinement' else service_package) / row['source']


def install_files(snapshot: dict, pins: dict, package: pathlib.Path,
                  service_package: pathlib.Path) -> list:
    written = []
    for row in target_files(pins):
        target = pathlib.Path(row['target'])
        current = next(item for item in snapshot['targets'] if item['target'] == row['target'])
        if current['state'] not in ('target', 'previous'):
            raise CutoverRefused('target-churn-before-install')
        source = source_path(pins, row, package, service_package)
        data = read_bytes_nofollow(source)
        if sha256_bytes(data) != row['sha256']:
            raise CutoverRefused('source-churn')
        if current['state'] == 'target':
            continue
        atomic_write(target, data, row['mode'], 0, 0)
        if sha256_file(target) != row['sha256']:
            raise CutoverRefused('install-readback')
        written.append(row['target'])
    return written


def reload_profiles(target_dir: pathlib.Path = pathlib.Path('/etc/apparmor.d'),
                    names=PROFILE_NAMES) -> list:
    """Reload from the installed source, never from the staged package copy."""
    loaded = []
    for name in names:
        source = target_dir / name
        proc = subprocess.run([PARSER, '-r', '-W', '-I', str(target_dir), str(source)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=60, check=False)
        if proc.returncode != 0 or proc.stderr:
            raise CutoverRefused('profile-reload')
        loaded.append(name)
    return loaded


def unload_profile_path(path: pathlib.Path) -> None:
    proc = subprocess.run([PARSER, '-R', str(path)], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=60, check=False)
    if proc.returncode != 0:
        # An already-absent profile is not an error here.
        return


def restart_services(services: dict) -> None:
    proc = systemctl('daemon-reload')
    if proc.returncode != 0:
        raise CutoverRefused('daemon-reload')
    for role in ('production', 'nginx'):
        unit = SERVICE_UNITS[role]
        proc = systemctl('restart', unit)
        if proc.returncode != 0:
            raise CutoverRefused('service-restart')


def verify_after(snapshot: dict, pins: dict, package: pathlib.Path) -> dict:
    problems = list(snapshot['problems'])
    for row in snapshot['targets']:
        if row['state'] != 'target':
            problems.append('target-not-installed')
            break
    for name in PROFILE_NAMES:
        if not snapshot['loaded'][name]['loaded'] or snapshot['loaded'][name].get('error'):
            problems.append('loaded-source-not-attested')
            break
    if snapshot['cli']:
        problems.append('production-cli-running')
    for name in SERVICE_PROFILE_NAMES:
        if not snapshot['services']['nginx' if name == NGINX_PROFILE else 'production']['active']:
            problems.append('service-inactive')
            break
    return {'problems': sorted(set(problems))}


def print_problems(problems: list) -> None:
    for code in sorted(set(problems)):
        print('CODE=' + code)


def cmd_preflight(args) -> int:
    bundle = pathlib.Path(__file__).resolve().parent
    pins = load_pins(bundle, require_owner=not args.allow_unowned_bundle)
    snapshot = inspect(pins, bundle, pathlib.Path(args.package),
                       pathlib.Path(args.service_package),
                       require_owner=not args.allow_unowned_bundle)
    result = evaluate(snapshot, pins)
    if result['problems']:
        print(STATUS_PREFLIGHT_BLOCKED)
        print_problems(result['problems'])
        return 1
    print(STATUS_PREFLIGHT_READY)
    print('PLAN_SHA256=' + result['plan_sha256'])
    print('OWNER_AUTHORIZATION=' + result['authorization'])
    print('HELPER=DISABLED')
    print('DB_ANCHOR=' + ('PRESENT-BUT-NOT-REQUIRED' if snapshot['database_anchor']['present']
                          else 'ABSENT-NOT-REQUIRED'))
    print('SECRET_ACCESS=NONE')
    print('NETWORK_ACCESS=NONE')
    print('ROUTE_CHANGES=NONE')
    return 0


def _authorized(args, result) -> bool:
    return args.owner_authorization == result['authorization']


def cmd_install(args) -> int:
    bundle = pathlib.Path(__file__).resolve().parent
    pins = load_pins(bundle, require_owner=not args.allow_unowned_bundle)
    package = pathlib.Path(args.package)
    service_package = pathlib.Path(args.service_package)
    snapshot = inspect(pins, bundle, package, service_package,
                       require_owner=not args.allow_unowned_bundle)
    result = evaluate(snapshot, pins)
    if result['problems']:
        print(STATUS_REFUSED + ';CODE=preflight')
        print_problems(result['problems'])
        return 1
    if not _authorized(args, result):
        print(STATUS_REFUSED + ';CODE=owner-authorization')
        print('EXPECTED=' + result['authorization'])
        return 1

    state_root = pathlib.Path(pins['state_root'])
    ensure_state_root(state_root)
    backup = None
    try:
        with Lock(state_root / 'lock'):
            backup = _backup(snapshot, pins, state_root, result['plan_sha256'])
            run_dir = backup['run_dir']
            written = install_files(snapshot, pins, package, service_package)
            update_phase(run_dir, 'files-installed')
            reload_profiles()
            update_phase(run_dir, 'profiles-reloaded')
            for name in PROFILE_NAMES:
                attest_loaded_source(name, pathlib.Path('/etc/apparmor.d') / name,
                                     pathlib.Path('/etc/apparmor.d'))
            restart_services(snapshot['services'])
            update_phase(run_dir, 'services-restarted')
            after = inspect(pins, bundle, package, service_package,
                            require_owner=not args.allow_unowned_bundle)
            outcome = verify_after(after, pins, package)
            if outcome['problems']:
                raise CutoverRefused('post-verify')
            receipt = {
                'schema': SCHEMA,
                'artifact': ARTIFACT,
                'version': VERSION,
                'result': 'CUTOVER_VERIFIED',
                'run_id': run_dir.name,
                'plan_sha256': result['plan_sha256'],
                'backup_sha256': backup['state']['backup_sha256'],
                'written_files': written,
                'loaded': after['loaded'],
                'services': {role: {'unit': row['unit'], 'active': row['active'],
                                    'label': row['label']}
                             for role, row in after['services'].items()},
                'database_anchor': after['database_anchor'],
                'helper': after['helper'],
                'secret_access': after['secret_access'],
                'network_access': after['network_access'],
                'route_changes': after['route_changes'],
                'completed_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            }
            write_json(run_dir / 'receipt.json', receipt)
            update_phase(run_dir, 'verified')
            print(STATUS_INSTALLED)
            print('RUN_ID=' + run_dir.name)
            print('PLAN_SHA256=' + result['plan_sha256'])
            print('RECEIPT_SHA256=' + sha256_file(run_dir / 'receipt.json'))
            print('HELPER=DISABLED')
            print('DB_ANCHOR=' + ('PRESENT-BUT-NOT-REQUIRED' if after['database_anchor']['present']
                                  else 'ABSENT-NOT-REQUIRED'))
            print('SECRET_ACCESS=NONE')
            print('NETWORK_ACCESS=NONE')
            return 0
    except (CutoverRefused, OSError, ValueError, json.JSONDecodeError) as error:
        code = error.code if isinstance(error, CutoverRefused) else 'internal-error'
        if backup is not None:
            try:
                rollback_run(backup['run_dir'], pins, package, service_package)
                print(STATUS_REFUSED + ';CODE=' + code + ';ROLLBACK=VERIFIED')
            except CutoverRefused as rollback_error:
                print(STATUS_REFUSED + ';CODE=' + code + ';ROLLBACK=' + rollback_error.code)
        else:
            print(STATUS_REFUSED + ';CODE=' + code)
        return 1


def latest_run(state_root: pathlib.Path) -> pathlib.Path:
    latest = json.loads(read_text_nofollow(state_root / 'latest.json', 65536))
    run_id_value = latest.get('run_id')
    if not isinstance(run_id_value, str) or not re.fullmatch(r'[0-9TZ-]+-[0-9a-f]{12}', run_id_value):
        raise CutoverRefused('state-run-id')
    run_dir = state_root / 'runs' / run_id_value
    if metadata_problems(run_dir / 'backup.json', kind='file', mode=0o600):
        raise CutoverRefused('state-backup')
    return run_dir


def rollback_run(run_dir: pathlib.Path, pins: dict, package: pathlib.Path,
                 service_package: pathlib.Path) -> dict:
    del package, service_package  # the restored installed bytes are the only source used
    if cli_processes():
        raise CutoverRefused('production-cli-running')
    manifest = json.loads(read_text_nofollow(run_dir / 'backup.json', MAX_JSON_BYTES))
    if manifest.get('schema') != SCHEMA or manifest.get('version') != VERSION:
        raise CutoverRefused('state-schema')
    problems = []
    apparmor_dir = pathlib.Path('/etc/apparmor.d')
    for row in manifest['files']:
        target = pathlib.Path(row['target'])
        if row['existed']:
            data = read_bytes_nofollow(run_dir / row['backup'])
            if sha256_bytes(data) != row['original_sha256']:
                raise CutoverRefused('rollback-backup-hash')
            atomic_write(target, data, row['mode'], 0, 0)
        else:
            try:
                info = metadata(target)
            except OSError:
                continue
            if info.kind != 'file' or info.kind == 'symlink' or info.nlink != 1:
                raise CutoverRefused('rollback-target-foreign')
            if sha256_file(target) != row['target_sha256']:
                raise CutoverRefused('rollback-target-foreign')
            if target.parent == apparmor_dir and target.name in manifest['loaded'] \
                    and not manifest['loaded'][target.name]['loaded']:
                # The profile did not exist before the cutover; unload it from
                # the installed source before removing that source file.
                unload_profile_path(target)
            os.unlink(target)
    update_phase(run_dir, 'files-restored')
    for name, row in manifest['loaded'].items():
        if row['loaded']:
            proc = subprocess.run([PARSER, '-r', '-W', '-I', str(apparmor_dir),
                                   str(apparmor_dir / name)], stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, timeout=60, check=False)
            if proc.returncode != 0 or proc.stderr:
                raise CutoverRefused('rollback-profile-reload')
        else:
            unload_profile_path(apparmor_dir / name)
    proc = systemctl('daemon-reload')
    if proc.returncode != 0:
        raise CutoverRefused('rollback-daemon-reload')
    for role, row in manifest['services'].items():
        if row['active']:
            proc = systemctl('restart', row['unit'])
            if proc.returncode != 0:
                raise CutoverRefused('rollback-service-restart')
    if cli_processes():
        problems.append('production-cli-running')
    for row in manifest['files']:
        target = pathlib.Path(row['target'])
        if row['existed']:
            if not target.is_file() or target.is_symlink() \
                    or sha256_file(target) != row['original_sha256']:
                problems.append('rollback-file-mismatch')
        elif target.exists():
            problems.append('rollback-file-still-present')
    for name, row in manifest['loaded'].items():
        if row['loaded']:
            try:
                attest_loaded_source(name, apparmor_dir / name, apparmor_dir)
            except CutoverRefused:
                problems.append('rollback-loaded-source-mismatch')
        elif name in loaded_profile_names():
            problems.append('rollback-profile-still-loaded')
    for role, row in manifest['services'].items():
        if row['active']:
            state = service_state(row['unit'])
            expected = NGINX_PROFILE if role == 'nginx' else FPM_PROFILE
            label = process_label(state['main_pid']) if state['main_pid'] > 0 else ''
            if not state['active'] or not allowed_label(label, expected):
                problems.append('rollback-service-label')
    receipt = {
        'schema': SCHEMA,
        'artifact': ARTIFACT,
        'version': VERSION,
        'result': 'CUTOVER_ROLLED_BACK',
        'run_id': run_dir.name,
        'restored_files': [row['target'] for row in manifest['files']],
        'problems': sorted(set(problems)),
        'secret_access': 'NONE',
        'network_access': 'NONE',
        'completed_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    }
    write_json(run_dir / 'rollback.json', receipt)
    update_phase(run_dir, 'rolled-back')
    if problems:
        raise CutoverRefused('rollback-verify')
    return receipt


def cmd_rollback(args) -> int:
    bundle = pathlib.Path(__file__).resolve().parent
    pins = load_pins(bundle, require_owner=not args.allow_unowned_bundle)
    package = pathlib.Path(args.package)
    service_package = pathlib.Path(args.service_package)
    state_root = pathlib.Path(pins['state_root'])
    try:
        with Lock(state_root / 'lock'):
            run_dir = latest_run(state_root)
            receipt = rollback_run(run_dir, pins, package, service_package)
            print(STATUS_ROLLED_BACK)
            print('RUN_ID=' + run_dir.name)
            print('ROLLBACK_SHA256=' + sha256_file(run_dir / 'rollback.json'))
            print('SECRET_ACCESS=NONE')
            print('NETWORK_ACCESS=NONE')
            return 0
    except CutoverRefused as error:
        print(STATUS_ROLLBACK_BLOCKED + ';CODE=' + error.code)
        return 1


def cmd_verify(args) -> int:
    bundle = pathlib.Path(__file__).resolve().parent
    pins = load_pins(bundle, require_owner=not args.allow_unowned_bundle)
    state_root = pathlib.Path(pins['state_root'])
    try:
        run_dir = latest_run(state_root)
        receipt = json.loads(read_text_nofollow(run_dir / 'receipt.json', 65536))
    except (OSError, ValueError, CutoverRefused) as error:
        code = error.code if isinstance(error, CutoverRefused) else 'no-verified-receipt'
        print(STATUS_REFUSED + ';CODE=' + code)
        return 1
    snapshot = inspect(pins, bundle, pathlib.Path(args.package),
                       pathlib.Path(args.service_package),
                       require_owner=not args.allow_unowned_bundle)
    outcome = verify_after(snapshot, pins, pathlib.Path(args.package))
    if outcome['problems']:
        print(STATUS_REFUSED + ';CODE=verify')
        print_problems(outcome['problems'])
        return 1
    print(STATUS_INSTALLED)
    print('RUN_ID=' + run_dir.name)
    print('RECEIPT_SHA256=' + sha256_file(run_dir / 'receipt.json'))
    print('HELPER=DISABLED')
    print('DB_ANCHOR=' + ('PRESENT-BUT-NOT-REQUIRED' if snapshot['database_anchor']['present']
                          else 'ABSENT-NOT-REQUIRED'))
    print('SECRET_ACCESS=NONE')
    print('NETWORK_ACCESS=NONE')
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description='Pinned 1.0.32 production cutover (root console)')
    p.add_argument('mode', choices=('preflight', 'install', 'verify', 'rollback'))
    p.add_argument('--package', required=True, help='root-owned staged 1.0.31 package')
    p.add_argument('--service-package', required=True, help='root-owned staged 1.0.30 package')
    p.add_argument('--owner-authorization', default='',
                   help='exact CUTOVER-1.0.32:<plan> token printed by preflight')
    p.add_argument('--allow-unowned-bundle', action='store_true', help=argparse.SUPPRESS)
    return p


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.mode == 'preflight':
            return cmd_preflight(args)
        if args.mode == 'install':
            return cmd_install(args)
        if args.mode == 'verify':
            return cmd_verify(args)
        return cmd_rollback(args)
    except CutoverRefused as error:
        print(STATUS_REFUSED + ';CODE=' + error.code)
        return 1
    except (OSError, ValueError, json.JSONDecodeError):
        print(STATUS_REFUSED + ';CODE=internal-error')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
