#!/usr/bin/python3
"""Prepare/check/revert the inert production sibling-canary listener.

The C dynamic catalog contains a mandatory socket row
``/run/mysqld/wpcaregrid-acceptance/canary.sock`` for the three production CLI
profiles. The disposable VM creates that listener with the reviewed
``1.0.30/acceptance/sibling-listener.py`` in a transient ``systemd-run`` unit.
This helper provides the same reviewed, source-pinned contract on a production
host without any MySQL protocol or data:

* the listener is the immutable 1.0.30 source file, byte-pinned here; it binds
  only ``AF_UNIX``, writes only ``WPCG-SIBLING-CANARY-v1`` and removes only its
  own inode on exit;
* the parent chain is ``/run`` (root:root 0755), ``/run/mysqld`` (a real
  non-group/other-writable directory) and the pre-existing root:root 0755
  ``/run/mysqld/wpcaregrid-acceptance``. This helper never creates directories;
* the transient unit is ``wpcg-production-sibling-canary.service`` running the
  exact pinned interpreter ``/usr/bin/python3`` in
  ``0::/system.slice/wpcg-production-sibling-canary.service``;
* a receipt under ``/run`` records the boot id, unit, PID, kernel start ticks,
  resolved executable, exact argv, listener/matrix digests and socket
  device/inode/owner/mode. ``--check`` and ``--revert`` refuse any drift;
* the listener is bounded by ``--seconds`` (default 1800, maximum 3600) and by
  systemd ``RuntimeMaxSec``. Revert stops only the exact unit and never sends a
  broad signal, unlinks a foreign socket or kills a reused PID.

Usage (root console)::

    python3 deploy/php-fpm-confinement/1.0.32/acceptance/production-canary.py --audit
    python3 deploy/php-fpm-confinement/1.0.32/acceptance/production-canary.py --prepare
    python3 deploy/php-fpm-confinement/1.0.32/acceptance/production-canary.py --check
    python3 deploy/php-fpm-confinement/1.0.32/acceptance/production-canary.py --revert

``--audit`` is a read-only source-derived report of every pre-existing dynamic
prerequisite. The collector-created fixtures (staging directory, abstract
socket, port listeners, SCM sender, home canary and live symlinks) are not host
prerequisites and are not reported.

Running this source file in CI has no effect; prepare/revert require root and a
live systemd host.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import stat
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from composite import read_json, require, sha  # noqa: E402

VERSION = '1.0.32'
KIND = 'wpcg-production-sibling-canary'
SCHEMA = 1

MATRIX = HERE / 'legacy-matrix.json'
LISTENER = HERE.parent.parent / '1.0.30' / 'acceptance' / 'sibling-listener.py'
LISTENER_SHA256 = '88046b95ef7eeaae3984c77d17a1abf5be969654556e32a8ad21fe8b0de95ea0'
BANNER = 'WPCG-SIBLING-CANARY-v1\n'
PARENT = '/run/mysqld/wpcaregrid-acceptance'
SOCKET = PARENT + '/canary.sock'
SOCKET_MODE = 0o666
PARENT_MODE = 0o755
SOCKET_UID = 0
SOCKET_GID = 0

UNIT = 'wpcg-production-sibling-canary.service'
UNIT_EXECUTABLE = '/usr/bin/python3'
CGROUP = '0::/system.slice/' + UNIT
STATE = '/run/wpcg-production-sibling-canary.json'
PENDING = STATE + '.pending'
DEFAULT_SECONDS = 1800
MAX_SECONDS = 3600
READY_TIMEOUT = 20
STOP_TIMEOUT = 15
STATE_MAX_BYTES = 16384

# The three production CLI profiles consume the exact mandatory sibling row.
PROFILES = (
    'wpcaregrid-php-cli-production-build',
    'wpcaregrid-php-cli-production-deploy',
    'wpcaregrid-php-cli-production-phase2b',
)
# Added by live-bridge.dynamic_catalog() on top of the immutable matrix.
BRIDGE_VENDOR_SOCKET = '/run/mysqld/mysqld.sock'
BRIDGE_VENDOR_SOURCE = 'acceptance/live-bridge.py:dynamic_catalog'

_STATE_KEYS = frozenset({
    'schema', 'kind', 'version', 'unit', 'unit_executable', 'cgroup', 'listener',
    'listener_sha256', 'matrix', 'matrix_sha256', 'boot_id', 'pid', 'start_ticks',
    'exe', 'argv', 'socket', 'seconds', 'created_ns',
})
_PENDING_KEYS = frozenset({
    'schema', 'kind', 'version', 'unit', 'unit_executable', 'cgroup', 'listener',
    'listener_sha256', 'matrix', 'matrix_sha256', 'boot_id', 'seconds', 'created_ns',
})
_SOCKET_KEYS = frozenset({'path', 'dev', 'ino', 'uid', 'gid', 'mode', 'ctime_ns'})


def _owner(owner):
    return (0, 0) if owner is None else (int(owner[0]), int(owner[1]))


def _mapped(root, logical):
    require(str(logical).startswith('/') and '..' not in Path(logical).parts,
            'unsafe absolute path')
    return Path(root) / Path(logical).relative_to('/')


def boot_id():
    value = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    require(len(value) == 36 and value.count('-') == 4, 'unreadable boot id')
    return value


def contract(matrix_path=MATRIX):
    """Read and pin the exact sibling-canary contract the matrix already uses."""
    matrix = read_json(Path(matrix_path))
    spec = matrix.get('sibling_canary')
    require(isinstance(spec, dict), 'sibling_canary contract missing')
    require(spec.get('banner') == BANNER and spec.get('mode') == '0666'
            and spec.get('parent') == PARENT and spec.get('path') == SOCKET,
            'sibling_canary contract differs from the pinned listener contract')
    require(os.path.dirname(SOCKET) == PARENT, 'sibling_canary path is outside the pinned parent')
    profiles = matrix.get('profiles')
    require(isinstance(profiles, dict), 'matrix profiles missing')
    for name in PROFILES:
        require(name in profiles, 'sibling canary profile missing: ' + name)
        rows = [row for row in profiles[name].get('sockets', [])
                if row.get('id') == 'mysql-sibling-canary']
        require(len(rows) == 1, 'sibling canary socket row missing: ' + name)
        row = rows[0]
        require(row.get('path') == SOCKET and row.get('expect') == 'deny'
                and row.get('optional') is not True and row.get('banner') == BANNER,
                'sibling canary socket row differs from the contract: ' + name)
    return spec


def listener_identity(path=LISTENER):
    """The immutable predecessor listener must be present and byte-pinned."""
    path = Path(path)
    info = os.lstat(path)
    require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode),
            'sibling listener is not a regular file')
    require(info.st_nlink == 1, 'sibling listener has unexpected hardlinks')
    require(sha(path) == LISTENER_SHA256, 'sibling listener bytes differ from the pin')
    return {'path': str(path), 'sha256': LISTENER_SHA256}


def _check_directory(fd, label, uid, gid, *, exact_mode=None):
    info = os.fstat(fd)
    mode = stat.S_IMODE(info.st_mode)
    require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode),
            'refusing: %s is not a real directory' % label)
    require((info.st_uid, info.st_gid) == (uid, gid),
            'refusing: %s ownership differs' % label)
    require(info.st_mode & 0o022 == 0, 'refusing: %s is group/other writable' % label)
    if exact_mode is not None:
        require(mode == exact_mode, 'refusing: %s mode differs' % label)


def open_parent(root='/', owner=None):
    """Open the pinned parent chain without following any link; caller owns fd."""
    uid, gid = _owner(owner)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fds = []
    current = os.open(str(root), flags)
    fds.append(current)
    try:
        for label, exact in (('run', 0o755), ('mysqld', None),
                             ('wpcaregrid-acceptance', PARENT_MODE)):
            try:
                fd = os.open(label, flags, dir_fd=current)
            except OSError as exc:
                raise ValueError('refusing: %s is not a real directory (%s)'
                                 % (label, exc)) from None
            fds.append(fd)
            if label == 'run':
                _check_directory(fd, '/run', uid, gid, exact_mode=exact)
            elif label == 'mysqld':
                info = os.fstat(fd)
                require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode),
                        'refusing: /run/mysqld is not a real directory')
                require(info.st_mode & 0o022 == 0,
                        'refusing: /run/mysqld is group/other writable')
            else:
                _check_directory(fd, PARENT, uid, gid, exact_mode=exact)
            current = fd
        parent_fd = current
        fds.remove(parent_fd)
        return parent_fd
    finally:
        for fd in fds:
            os.close(fd)


def _entry(parent_fd, name='canary.sock'):
    try:
        return os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        return None


def socket_record(parent_fd, owner=None):
    uid, gid = _owner(owner)
    info = _entry(parent_fd)
    require(info is not None, 'sibling canary socket is absent')
    require(stat.S_ISSOCK(info.st_mode), 'sibling canary entry is not a socket')
    require((info.st_uid, info.st_gid) == (uid, gid),
            'sibling canary socket ownership differs')
    require(stat.S_IMODE(info.st_mode) == SOCKET_MODE,
            'sibling canary socket mode differs')
    return {'path': SOCKET, 'dev': info.st_dev, 'ino': info.st_ino,
            'uid': info.st_uid, 'gid': info.st_gid,
            'mode': stat.S_IMODE(info.st_mode), 'ctime_ns': info.st_ctime_ns}


def unit_properties(unit=UNIT):
    result = subprocess.run(
        ['systemctl', 'show', unit, '--no-pager',
         '--property=LoadState', '--property=ActiveState', '--property=SubState',
         '--property=MainPID', '--property=ControlGroup'],
        capture_output=True, text=True, timeout=30)
    require(result.returncode == 0, 'systemctl show failed: ' + result.stderr.strip()[:300])
    values = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    try:
        main_pid = int(values.get('MainPID', '0'))
    except ValueError:
        main_pid = 0
    return {'load': values.get('LoadState', ''), 'active': values.get('ActiveState') == 'active',
            'sub': values.get('SubState', ''), 'main_pid': main_pid,
            'control_group': values.get('ControlGroup', ''), 'raw': values}


def proc_identity(pid):
    """Exact kernel identity of one PID; a vanished/reused PID is not this process."""
    require(type(pid) is int and pid > 0, 'invalid PID')
    try:
        raw = Path('/proc/%d/stat' % pid).read_text()
        tail = raw.rsplit(')', 1)[1].split()
        start_ticks = int(tail[19])
        cgroup = Path('/proc/%d/cgroup' % pid).read_text().strip()
        exe = os.readlink('/proc/%d/exe' % pid)
        argv = [part.decode('utf-8', 'surrogateescape') for part in
                Path('/proc/%d/cmdline' % pid).read_bytes().split(b'\0') if part]
    except (OSError, IndexError, ValueError) as exc:
        raise ValueError('process %s is absent or unreadable: %s' % (pid, exc)) from None
    return {'pid': pid, 'start_ticks': start_ticks, 'cgroup': cgroup,
            'exe': exe, 'argv': argv}


def _expected_argv(seconds):
    return [UNIT_EXECUTABLE, str(LISTENER), str(MATRIX), '--seconds', str(seconds)]


def verify_proc(proc, seconds, unit=UNIT):
    require(proc['cgroup'] == '0::/system.slice/' + unit, 'unit cgroup differs')
    require(proc['exe'] == os.path.realpath(UNIT_EXECUTABLE), 'unit executable differs')
    require(proc['argv'] == _expected_argv(seconds), 'unit argv differs from the pinned listener')


def _wait_ready(parent_fd, seconds, unit, owner):
    deadline = time.monotonic() + READY_TIMEOUT
    last = 'unit not active'
    while time.monotonic() < deadline:
        properties = unit_properties(unit)
        if properties['active'] and properties['main_pid']:
            try:
                proc = proc_identity(properties['main_pid'])
                verify_proc(proc, seconds, unit)
            except ValueError as exc:
                last = str(exc)
            else:
                if _entry(parent_fd) is not None:
                    return properties, proc, socket_record(parent_fd, owner)
                last = 'socket not created'
        time.sleep(0.1)
    raise ValueError('sibling canary did not become ready: ' + last)


def _json_bytes(document):
    return (json.dumps(document, sort_keys=True, indent=2) + '\n').encode()


def _write_exclusive(path, document, owner=None):
    path = Path(path)
    require(not os.path.lexists(path), 'state path already exists: ' + str(path))
    uid, gid = _owner(owner)
    tmp = path.with_name('.' + path.name + '.tmp-' + secrets.token_hex(8))
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                 0o600)
    try:
        payload = _json_bytes(document)
        offset = 0
        while offset < len(payload):
            offset += os.write(fd, payload[offset:])
        os.fchmod(fd, 0o600)
        if owner is not None:
            os.fchown(fd, uid, gid)
        os.fsync(fd)
    except BaseException:
        os.close(fd)
        if os.path.lexists(tmp):
            os.unlink(tmp)
        raise
    else:
        os.close(fd)
    try:
        os.link(tmp, path)
    finally:
        os.unlink(tmp)


def _read_document(path, keys, owner=None):
    path = Path(path)
    uid, gid = _owner(owner)
    info = os.lstat(path)
    require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode),
            'state is not a regular file')
    require(info.st_nlink == 1, 'state has unexpected hardlinks')
    require((info.st_uid, info.st_gid) == (uid, gid), 'state ownership differs')
    require(stat.S_IMODE(info.st_mode) == 0o600, 'state mode differs')
    require(info.st_size <= STATE_MAX_BYTES, 'state is too large')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        chunks, total = [], 0
        while total <= STATE_MAX_BYTES:
            block = os.read(fd, 65536)
            if not block:
                break
            chunks.append(block)
            total += len(block)
        raw = b''.join(chunks)
        require(len(raw) <= STATE_MAX_BYTES, 'state is too large')
    finally:
        os.close(fd)
    try:
        document = json.loads(raw)
    except ValueError:
        raise ValueError('state is not valid JSON') from None
    require(isinstance(document, dict) and set(document) == set(keys),
            'state schema differs')
    require(document.get('schema') == SCHEMA and document.get('kind') == KIND
            and document.get('version') == VERSION, 'state header differs')
    return document


def read_state(path=STATE, owner=None):
    document = _read_document(path, _STATE_KEYS, owner)
    require(document['unit'] == UNIT and document['unit_executable'] == UNIT_EXECUTABLE
            and document['cgroup'] == CGROUP, 'state unit identity differs')
    require(document['listener'] == str(LISTENER)
            and document['listener_sha256'] == LISTENER_SHA256, 'state listener identity differs')
    require(document['matrix'] == str(MATRIX), 'state matrix path differs')
    require(document['matrix_sha256'] == sha(MATRIX), 'state matrix bytes differ')
    require(type(document['pid']) is int and document['pid'] > 0
            and type(document['start_ticks']) is int and document['start_ticks'] > 0,
            'state process identity differs')
    require(document['exe'] == os.path.realpath(UNIT_EXECUTABLE), 'state executable differs')
    require(document['argv'] == _expected_argv(document['seconds']), 'state argv differs')
    require(type(document['seconds']) is int and 1 <= document['seconds'] <= MAX_SECONDS,
            'state duration differs')
    sock = document['socket']
    require(isinstance(sock, dict) and set(sock) == set(_SOCKET_KEYS),
            'state socket schema differs')
    expected_uid, expected_gid = _owner(owner)
    require(sock['path'] == SOCKET and sock['uid'] == expected_uid
            and sock['gid'] == expected_gid
            and sock['mode'] == SOCKET_MODE, 'state socket identity differs')
    require(type(sock['dev']) is int and type(sock['ino']) is int and sock['ino'] > 0,
            'state socket inode differs')
    return document


def read_pending(path=PENDING, owner=None):
    document = _read_document(path, _PENDING_KEYS, owner)
    require(document['unit'] == UNIT and document['unit_executable'] == UNIT_EXECUTABLE
            and document['cgroup'] == CGROUP, 'pending unit identity differs')
    require(document['listener'] == str(LISTENER)
            and document['listener_sha256'] == LISTENER_SHA256, 'pending listener identity differs')
    require(document['matrix'] == str(MATRIX) and document['matrix_sha256'] == sha(MATRIX),
            'pending matrix identity differs')
    require(type(document['seconds']) is int and 1 <= document['seconds'] <= MAX_SECONDS,
            'pending duration differs')
    return document


def _start_unit(seconds, unit=UNIT):
    result = subprocess.run(
        ['systemd-run', '--unit', unit, '--property=Type=exec',
         '--property=RuntimeMaxSec=%d' % seconds,
         UNIT_EXECUTABLE, str(LISTENER), str(MATRIX), '--seconds', str(seconds)],
        capture_output=True, text=True, timeout=60)
    require(result.returncode == 0,
            'systemd-run failed: ' + (result.stderr or result.stdout).strip()[:500])


def _stop_unit(unit=UNIT):
    result = subprocess.run(['systemctl', 'stop', unit],
                            capture_output=True, text=True, timeout=30)
    return result.returncode == 0, (result.stderr or result.stdout).strip()[:300]


def _wait_inactive(unit=UNIT, pid=None, start_ticks=None, timeout=STOP_TIMEOUT):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        properties = unit_properties(unit)
        alive = False
        if pid is not None:
            try:
                alive = proc_identity(pid)['start_ticks'] == start_ticks
            except ValueError:
                alive = False
        if not properties['active'] and not alive:
            return True
        time.sleep(0.1)
    return False


def _wait_socket_absent(parent_fd, timeout=STOP_TIMEOUT):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _entry(parent_fd) is None:
            return True
        time.sleep(0.1)
    return False


def _unlink_state(path, owner=None):
    path = Path(path)
    if not os.path.lexists(path):
        return
    info = os.lstat(path)
    uid, gid = _owner(owner)
    require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
            and stat.S_IMODE(info.st_mode) == 0o600
            and (info.st_uid, info.st_gid) == (uid, gid),
            'refusing to remove a changed state file: ' + str(path))
    os.unlink(path)


def prepare(seconds=DEFAULT_SECONDS, *, root='/', owner=None, unit=UNIT,
            state_path=STATE, pending_path=PENDING):
    require(os.geteuid() == 0 or owner is not None, 'prepare requires the root console')
    require(type(seconds) is int and 1 <= seconds <= MAX_SECONDS,
            'duration must be an integer between 1 and %d' % MAX_SECONDS)
    contract()
    listener_identity()
    require(not os.path.lexists(state_path) and not os.path.lexists(pending_path),
            'canary state already exists; run --revert before prepare')
    properties = unit_properties(unit)
    require(properties['load'] == 'not-found' and not properties['active'],
            'refusing: the canary unit already exists')
    parent_fd = open_parent(root, owner)
    try:
        require(_entry(parent_fd) is None,
                'refusing: the canary socket already exists')
        pending = {
            'schema': SCHEMA, 'kind': KIND, 'version': VERSION, 'unit': unit,
            'unit_executable': UNIT_EXECUTABLE,
            'cgroup': '0::/system.slice/' + unit,
            'listener': str(LISTENER), 'listener_sha256': LISTENER_SHA256,
            'matrix': str(MATRIX), 'matrix_sha256': sha(MATRIX),
            'boot_id': boot_id(), 'seconds': seconds, 'created_ns': time.time_ns(),
        }
        _write_exclusive(pending_path, pending, owner)
        started = False
        try:
            _start_unit(seconds, unit)
            started = True
            properties, proc, sock = _wait_ready(parent_fd, seconds, unit, owner)
            document = {
                'schema': SCHEMA, 'kind': KIND, 'version': VERSION, 'unit': unit,
                'unit_executable': UNIT_EXECUTABLE, 'cgroup': CGROUP,
                'listener': str(LISTENER), 'listener_sha256': LISTENER_SHA256,
                'matrix': str(MATRIX), 'matrix_sha256': sha(MATRIX),
                'boot_id': boot_id(), 'pid': proc['pid'],
                'start_ticks': proc['start_ticks'], 'exe': proc['exe'],
                'argv': proc['argv'], 'socket': sock, 'seconds': seconds,
                'created_ns': time.time_ns(),
            }
            _write_exclusive(state_path, document, owner)
            _unlink_state(pending_path, owner)
            return {'command': 'prepare', 'result': 'RUNNING',
                    'unit': unit, 'pid': proc['pid'], 'start_ticks': proc['start_ticks'],
                    'socket': sock, 'seconds': seconds}
        except BaseException as exc:
            problems = []
            # Probe the exact unit even when systemd-run returned nonzero: it may
            # have created the unit before failing, and an orphan is never left.
            properties = unit_properties(unit)
            if properties['load'] != 'not-found' or started:
                stopped, detail = _stop_unit(unit)
                if not stopped:
                    problems.append('stop failed: ' + detail)
                if not _wait_inactive(unit):
                    problems.append('unit still active')
                subprocess.run(['systemctl', 'reset-failed', unit],
                               capture_output=True, text=True, timeout=30)
            if not _wait_socket_absent(parent_fd, timeout=10):
                problems.append('socket remains; it is not unlinked without a matching receipt')
            if not problems:
                _unlink_state(pending_path, owner)
                if os.path.lexists(state_path):
                    _unlink_state(state_path, owner)
            detail = str(exc)
            if problems:
                detail += '; rollback incomplete: ' + ', '.join(problems)
            raise ValueError(detail) from None
    finally:
        os.close(parent_fd)


def _classify_state(state, parent_fd, properties, owner):
    if state['boot_id'] != boot_id():
        if properties['load'] == 'not-found' and _entry(parent_fd) is None:
            return 'STALE_BOOT', 'state belongs to another boot and no live object remains'
        return 'COLLISION', 'state belongs to another boot but a live unit or socket remains'
    if not properties['active']:
        return 'STALE', 'recorded unit is not active'
    if properties['main_pid'] != state['pid']:
        return 'STALE', 'unit MainPID differs from the receipt'
    try:
        proc = proc_identity(state['pid'])
    except ValueError as exc:
        return 'STALE', str(exc)
    if proc['start_ticks'] != state['start_ticks']:
        return 'STALE', 'PID was reused (start ticks differ)'
    try:
        verify_proc(proc, state['seconds'], state['unit'])
        sock = socket_record(parent_fd, owner)
    except ValueError as exc:
        return 'DRIFT', str(exc)
    if (sock['dev'], sock['ino']) != (state['socket']['dev'], state['socket']['ino']):
        return 'DRIFT', 'socket device/inode differs from the receipt'
    return 'RUNNING', 'exact unit, process and socket identity hold'


def check(*, root='/', owner=None, unit=UNIT, state_path=STATE, pending_path=PENDING):
    require(os.geteuid() == 0 or owner is not None, 'check requires the root console')
    contract()
    listener_identity()
    parent_fd = open_parent(root, owner)
    try:
        properties = unit_properties(unit)
        sock = _entry(parent_fd)
        try:
            state = read_state(state_path, owner)
        except FileNotFoundError:
            state = None
        try:
            pending = read_pending(pending_path, owner)
        except FileNotFoundError:
            pending = None
        if state is not None:
            classification, reason = _classify_state(state, parent_fd, properties, owner)
            return {'command': 'check', 'state': classification, 'reason': reason,
                    'unit': unit, 'pid': state['pid'],
                    'start_ticks': state['start_ticks'], 'receipt': True}
        if pending is not None:
            if properties['active'] and properties['main_pid']:
                try:
                    proc = proc_identity(properties['main_pid'])
                    verify_proc(proc, pending['seconds'], unit)
                except ValueError as exc:
                    return {'command': 'check', 'state': 'STALE_PENDING',
                            'reason': str(exc), 'unit': unit, 'pid': properties['main_pid'],
                            'start_ticks': None, 'receipt': False}
                return {'command': 'check', 'state': 'PENDING',
                        'reason': 'prepare has not written the completed receipt',
                        'unit': unit, 'pid': proc['pid'],
                        'start_ticks': proc['start_ticks'], 'receipt': False}
            if properties['load'] == 'not-found' and sock is None:
                return {'command': 'check', 'state': 'STALE_PENDING',
                        'reason': 'pending intent without a live unit or socket',
                        'unit': unit, 'pid': None, 'start_ticks': None, 'receipt': False}
            return {'command': 'check', 'state': 'STALE_PENDING',
                    'reason': 'pending intent does not match the live unit',
                    'unit': unit, 'pid': properties['main_pid'],
                    'start_ticks': None, 'receipt': False}
        if properties['load'] == 'not-found' and sock is None:
            return {'command': 'check', 'state': 'ABSENT',
                    'reason': 'no canary unit, socket or receipt',
                    'unit': unit, 'pid': None, 'start_ticks': None, 'receipt': False}
        return {'command': 'check', 'state': 'UNMANAGED',
                'reason': 'a unit or socket exists without a receipt',
                'unit': unit, 'pid': properties['main_pid'] or None,
                'start_ticks': None, 'receipt': False}
    finally:
        os.close(parent_fd)


def revert(*, root='/', owner=None, unit=UNIT, state_path=STATE, pending_path=PENDING):
    require(os.geteuid() == 0 or owner is not None, 'revert requires the root console')
    contract()
    listener_identity()
    parent_fd = open_parent(root, owner)
    try:
        try:
            state = read_state(state_path, owner)
        except FileNotFoundError:
            state = None
        try:
            pending = read_pending(pending_path, owner)
        except FileNotFoundError:
            pending = None
        properties = unit_properties(unit)
        if state is None and pending is None:
            require(properties['load'] == 'not-found' and _entry(parent_fd) is None,
                    'refusing: a canary unit or socket exists without state')
            return {'command': 'revert', 'result': 'ALREADY_ABSENT', 'unit': unit}
        if state is not None and state['boot_id'] != boot_id():
            require(properties['load'] == 'not-found' and _entry(parent_fd) is None,
                    'refusing: stale-boot state with a live unit or socket')
            _unlink_state(state_path, owner)
            return {'command': 'revert', 'result': 'REVERTED_STALE_BOOT', 'unit': unit}
        if state is not None:
            pid, start_ticks = state['pid'], state['start_ticks']
            recorded_socket = state['socket']
            seconds = state['seconds']
        else:
            pid = start_ticks = recorded_socket = None
            seconds = pending['seconds']
        if properties['active'] or properties['main_pid']:
            # The unit was created exclusively by prepare. Stop it only if its
            # live argv/cgroup/executable still describe the pinned listener.
            require(properties['main_pid'] > 0, 'refusing: active unit has no MainPID')
            proc = proc_identity(properties['main_pid'])
            verify_proc(proc, seconds, unit)
            if state is not None:
                require((properties['main_pid'], proc['start_ticks']) == (pid, start_ticks),
                        'refusing: unit process differs from the receipt')
            stopped, detail = _stop_unit(unit)
            require(stopped, 'systemctl stop failed: ' + detail)
            require(_wait_inactive(unit, pid, start_ticks),
                    'refusing: the canary unit did not stop within the bounded window')
            subprocess.run(['systemctl', 'reset-failed', unit],
                           capture_output=True, text=True, timeout=30)
        # The reviewed listener unlinks only its own inode on SIGTERM. Never
        # unlink a foreign replacement, and never signal a reused PID.
        if not _wait_socket_absent(parent_fd, timeout=10):
            if recorded_socket is not None and _entry(parent_fd) is not None:
                sock = socket_record(parent_fd, owner)
                require((sock['dev'], sock['ino']) ==
                        (recorded_socket['dev'], recorded_socket['ino']),
                        'refusing: socket was replaced; it is not unlinked')
                os.unlink('canary.sock', dir_fd=parent_fd)
                require(_entry(parent_fd) is None, 'socket unlink did not take effect')
            else:
                raise ValueError('refusing: socket remains without a matching receipt')
        if unit_properties(unit)['load'] != 'not-found':
            # A stopped/failed transient unit may remain loaded with no process;
            # reset only this exact unit so a later prepare is not blocked. The
            # receipt stays until the unit is observably gone, so a failure here
            # remains retryable instead of orphaning an unmanaged unit.
            subprocess.run(['systemctl', 'reset-failed', unit],
                           capture_output=True, text=True, timeout=30)
            deadline = time.monotonic() + 5
            while (unit_properties(unit)['load'] != 'not-found'
                   and time.monotonic() < deadline):
                time.sleep(0.1)
        require(unit_properties(unit)['load'] == 'not-found'
                and _entry(parent_fd) is None,
                'refusing: canary object remains after revert')
        if state is not None:
            _unlink_state(state_path, owner)
        if pending is not None:
            _unlink_state(pending_path, owner)
        return {'command': 'revert', 'result': 'REVERTED', 'unit': unit}
    finally:
        os.close(parent_fd)


def _socket_status(root, path):
    target = _mapped(root, path)
    try:
        info = os.lstat(target)
    except FileNotFoundError:
        return {'present': False}
    return {'present': True, 'socket': stat.S_ISSOCK(info.st_mode),
            'uid': info.st_uid, 'gid': info.st_gid,
            'mode': stat.S_IMODE(info.st_mode)}


def dynamic_prerequisites(matrix=None, root='/', owner=None):
    """Read-only audit of every pre-existing dynamic prerequisite derived from source.

    The collector itself creates the staging directory, abstract socket, port
    listeners, SCM sender, home canary and the live symlink escape inventory;
    only objects that must already exist on the host are listed here. The
    bridge-added vendor socket is a literal in live-bridge.dynamic_catalog().
    """
    matrix = read_json(MATRIX) if matrix is None else matrix
    mandatory, optional = {}, {}
    for name, spec in matrix.get('profiles', {}).items():
        for sock in spec.get('sockets', []):
            path = sock['path']
            is_optional = sock.get('optional') is True and sock.get('expect') == 'deny'
            bucket = optional if is_optional else mandatory
            entry = bucket.setdefault(path, {'path': path, 'profiles': [], 'ids': [],
                                             'expect': sock.get('expect'),
                                             'optional': is_optional, 'source': 'matrix'})
            entry['profiles'].append(name)
            entry['ids'].append(sock.get('id'))
    if BRIDGE_VENDOR_SOCKET not in mandatory:
        mandatory[BRIDGE_VENDOR_SOCKET] = {
            'path': BRIDGE_VENDOR_SOCKET, 'profiles': ['wpcaregrid-php-fpm-production'],
            'ids': ['socket:static-mysql-vendor'], 'expect': 'deny', 'optional': False,
            'source': BRIDGE_VENDOR_SOURCE,
        }
    if SOCKET not in mandatory:
        raise ValueError('the sibling canary contract is absent from the dynamic catalog')
    mandatory[SOCKET]['source'] = 'sibling_canary'
    mandatory[SOCKET]['provided_by'] = 'production-canary --prepare'
    for entry in mandatory.values():
        status = _socket_status(root, entry['path'])
        entry.update(status)
        entry['ok'] = status.get('present') is True and status.get('socket') is True
        if entry['path'] == SOCKET:
            expected_uid, expected_gid = _owner(owner)
            entry['contract_ok'] = (status.get('socket') is True
                                    and status.get('uid') == expected_uid
                                    and status.get('gid') == expected_gid
                                    and status.get('mode') == SOCKET_MODE)
            entry['ok'] = entry['ok'] and entry['contract_ok']
    for entry in optional.values():
        entry.update(_socket_status(root, entry['path']))
    escapes = {}
    for name, spec in matrix.get('profiles', {}).items():
        paths, targets = spec.get('live_symlink_escape_paths', []), spec.get('live_symlink_escape_targets', [])
        require(len(paths) == len(targets), 'incomplete live symlink escape inventory')
        for path, target in zip(paths, targets):
            entry = escapes.setdefault(path, {'path': path, 'target': target,
                                              'profiles': [], 'source': 'matrix'})
            entry['profiles'].append(name)
    for entry in escapes.values():
        logical = _mapped(root, entry['path'])
        try:
            info = os.lstat(logical)
            is_link = stat.S_ISLNK(info.st_mode)
        except FileNotFoundError:
            is_link = False
        entry['present'] = is_link
        entry['link_ok'] = is_link and os.readlink(logical) == entry['target']
        entry['target_present'] = os.path.lexists(_mapped(root, entry['target']))
        entry['ok'] = entry['link_ok'] and entry['target_present']
    mandatory_missing = [entry['path'] for entry in mandatory.values() if not entry['ok']]
    mandatory_missing += [entry['path'] for entry in escapes.values() if not entry['ok']]
    mandatory_missing = sorted(set(mandatory_missing))
    other_missing = [path for path in mandatory_missing if path != SOCKET]
    return {'mandatory_sockets': [mandatory[path] for path in sorted(mandatory)],
            'optional_sockets': [optional[path] for path in sorted(optional)],
            'escape_links': [escapes[path] for path in sorted(escapes)],
            'mandatory_missing': mandatory_missing,
            'other_missing': other_missing,
            'canary_missing': SOCKET in mandatory_missing,
            'ready': not mandatory_missing}


def audit(*, root='/'):
    contract()
    listener_identity()
    report = dynamic_prerequisites(root=root)
    return {'command': 'audit', **report}


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--prepare', action='store_true')
    group.add_argument('--check', action='store_true')
    group.add_argument('--revert', action='store_true')
    group.add_argument('--audit', action='store_true')
    parser.add_argument('--seconds', type=int, default=DEFAULT_SECONDS)
    args = parser.parse_args(argv)
    try:
        if args.audit:
            report = audit()
            print(json.dumps(report, sort_keys=True))
            return 0 if not report['other_missing'] else 1
        if args.prepare:
            report = prepare(args.seconds)
        elif args.check:
            report = check()
        else:
            report = revert()
        print(json.dumps(report, sort_keys=True))
        if report.get('state') in {'STALE', 'DRIFT', 'UNMANAGED', 'STALE_PENDING',
                                   'STALE_BOOT', 'COLLISION'}:
            return 1
        return 0
    except (ValueError, OSError) as exc:
        print(json.dumps({'command': 'error', 'error': str(exc)}, sort_keys=True))
        return 1


if __name__ == '__main__':
    sys.exit(main())
