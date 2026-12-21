#!/usr/bin/env python3
"""Read-only gap check for the next confinement measurement (docs/PRODUCTION_HELPER_2_1_43_DESIGN.md, phase 1).

Answers one question: could the unchanged 1.0.31 collector run on this host as it is today? It uses the installed,
hash-checked package's own read-only functions. It never starts the collector, freezes or stops a service, loads a
policy, creates a fixture or opens a database connection. It prints names, metadata, digests and counts only: no file
contents, credentials or command lines. The result is a report and has no admission or deployment authority.

Usage (root): python3 -I -B gap_check.py --companion fixtures.py --expected expected-2026-12-03.json
"""
import argparse
import glob
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

sys.dont_write_bytecode = True
BASE = Path('/usr/local/libexec/wpcaregrid-php-fpm-confinement')
PACKAGE = BASE / '1.0.31'
SERVICE_PACKAGE = BASE / '1.0.30'
SERVICE_MANIFEST_SHA256 = '2585b44ff45142f83486e3c7f1c74d12ef69c50a3a7aa4792eee682776aa2371'
COMPANION_SHA256 = 'f68125b27065d4a9a5d20dc4c19821ac493c752026c7d1fc03400a30444343fc'
EXPECTED_SHA256 = '52837b2c90d4538d95183b044dba9053bbc22ce4b89e9ff10fa9adb068099964'
MYSQL_UNITS = {'production': 'mysql@wpcaregrid-production.service',
               'restore': 'mysql@wpcaregrid-production-restore.service'}
KINDS = {stat.S_IFREG: 'file', stat.S_IFDIR: 'dir', stat.S_IFSOCK: 'socket', stat.S_IFCHR: 'char',
         stat.S_IFBLK: 'block', stat.S_IFIFO: 'fifo'}
# Units whose group-33 processes disappear once the jobs fence is closed.
FENCED_UNITS = re.compile(r'(supervisor|wpcaregrid-production-[a-z-]+)\.service')

gaps = []


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(*argv, timeout=60):
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)


def reason(exc):
    """The packages' own refusals and a failed path are named; any other message could quote data, so only its type is."""
    if type(exc) is ValueError:
        return 'ValueError: %s' % exc
    if isinstance(exc, OSError):
        return '%s: %s: %s' % (type(exc).__name__, exc.strerror, exc.filename)
    return type(exc).__name__


def section(name, function):
    try:
        value, problems = function()
    except Exception as exc:  # one failed section must not hide the others
        value, problems = None, ['check failed: ' + reason(exc)]
    gaps.extend('%s: %s' % (name, problem) for problem in problems)
    print(json.dumps({'section': name, 'ok': not problems, 'problems': problems, 'value': value}, sort_keys=True))


def trusted_tree(package, manifest_sha256):
    for parent in (package, *package.parents):
        s = parent.lstat()
        require(stat.S_ISDIR(s.st_mode) and s.st_uid == s.st_gid == 0 and not s.st_mode & 0o022,
                'untrusted directory: %s' % parent)
    manifest = package / 'SHA256SUMS'
    require(sha(manifest) == manifest_sha256, 'package manifest differs')
    lines = manifest.read_text().splitlines()
    for line in lines:
        expected, name = line.split(None, 1)
        name = name.lstrip('*')
        require(not Path(name).is_absolute() and '..' not in Path(name).parts, 'unsafe manifest path')
        member = package / name
        s = member.lstat()
        require(stat.S_ISREG(s.st_mode) and s.st_uid == s.st_gid == 0 and not s.st_mode & 0o022,
                'untrusted package file: ' + name)
        require(sha(member) == expected, 'package file differs: ' + name)
    return len(lines)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def host():
    grub = run('grub-editenv', 'list').stdout
    saved = re.search(r'^saved_entry=(.*)$', grub, re.M)
    once = re.search(r'^next_entry=(.*)$', grub, re.M)
    free = shutil.disk_usage('/root').free
    value = {'kernel': os.uname().release,
             'installed_kernels': sorted(p.name[len('vmlinuz-'):] for p in Path('/boot').glob('vmlinuz-*')),
             'grub_saved_entry': saved and saved[1], 'grub_next_entry': (once and once[1]) or None,
             'root_free_gib': round(free / 2**30, 1),
             'reboot_required': Path('/run/reboot-required').exists()}
    return value, [] if free > 2 * 2**30 else ['less than 2 GiB free for evidence']


def tools():
    missing = [t for t in ('cc', 'readelf', 'apparmor_parser', 'auditctl', 'getfacl', 'zstd', 'systemd-run',
                           'grub-reboot') if shutil.which(t) is None]
    libc = run('cc', '-print-file-name=libc.a').stdout.strip() if 'cc' not in missing else ''
    static = bool(libc) and os.path.isabs(libc) and os.path.exists(libc)
    return {'missing': missing, 'static_libc': static}, (
        ['tool missing: ' + t for t in missing] + ([] if static else ['no static libc for the probe']))


def audit_state():
    fields = dict(line.split(None, 1) for line in run('auditctl', '-s').stdout.splitlines() if ' ' in line)
    value = {k: fields.get(k) for k in ('enabled', 'pid', 'lost', 'backlog', 'backlog_limit', 'rate_limit')}
    ok = value['enabled'] in ('1', '2') and int(value['pid'] or 0) > 0
    return value, [] if ok else ['audit daemon inactive']


def runner_identity(composite):
    me = composite.identity(os.getpid())
    value = {'label': me['label'], 'cgroup': me['cgroup'].strip(), 'uids': me['uids'], 'groups': me['groups']}
    return value, [] if me['label'] == 'unconfined' and me['uids'] == [0] * 4 else ['runner is not unconfined root']


def policy(hostproof):
    snapshot = hostproof.policy_snapshot()  # compiles to stdout and compares with the kernel; loads nothing
    return {'profiles': sorted(snapshot['profiles']), 'features': snapshot['features'],
            'parser': snapshot['parser']}, []


def database(execution):
    expected, anchor = execution.database_policy()
    problems, value = [], {'scope': anchor['scope']}
    if anchor['scope'] != 'PRODUCTION':
        problems.append('database anchor scope is not PRODUCTION')
    uuids = set()
    for path in glob.glob('/var/lib/mysql*/auto.cnf') + glob.glob('/var/lib/mysql*/*/auto.cnf'):
        uuids.update(re.findall(r'^\s*server[-_]uuid\s*=\s*([0-9a-f-]{36})\s*$', Path(path).read_text(), re.M))
    for name, unit in MYSQL_UNITS.items():
        pid = run('systemctl', 'show', '-p', 'MainPID', '--value', unit).stdout.strip()
        if not pid.isdigit() or pid == '0':
            problems.append(name + ' instance is not running')
            continue
        running = sha('/proc/%s/exe' % pid)
        cgroup = Path('/proc/%s/cgroup' % pid).read_text().strip()
        value[name] = {'executable_sha256': running, 'cgroup_ok': cgroup == expected[name]['cgroup'],
                       'uuid_found': expected[name]['uuid'] in uuids}
        if running != expected[name]['executable_sha256']:
            problems.append(name + ' mysqld differs from the pinned policy')
        if cgroup != expected[name]['cgroup']:
            problems.append(name + ' cgroup differs from the pinned policy')
        if expected[name]['uuid'] not in uuids:
            problems.append(name + ' server uuid not found in an auto.cnf')
    return value, problems


def processes(bridge, composite):
    matrix = composite.read_json(PACKAGE / 'acceptance/legacy-matrix.json')
    collector = bridge.load_pinned('collect-peers.py', 'gap_collector')
    raw = collector.collect({u: u for u in matrix['inventory_units']}, uid=33, attempts=3, production=None)
    groups, problems = {}, []
    for p in raw['processes']:
        reviewed = any(p['unit'] == matrix['role_units'][role] and composite.enforce_label(p['label'], profile)
                       for role, profile in matrix['role_profiles'].items())
        kind = 'reviewed service' if reviewed else (
            'jobs, stop before the run' if p['unit'] and FENCED_UNITS.fullmatch(p['unit']) else 'UNEXPLAINED')
        key = json.dumps([kind, p['unit'], p['comm'], p['label']])
        groups[key] = groups.get(key, 0) + 1
        if kind == 'UNEXPLAINED':
            problems.append('group 33 process outside the services and jobs: %s (unit %s)' % (p['comm'], p['unit']))
    # Service masters exactly as the collector reviews them, without the jobs that the fence will stop.
    services = [p for p in raw['processes'] if p['unit'] in set(matrix['role_units'].values())]
    try:
        bridge.validate_services({**raw, 'processes': services}, matrix)
    except ValueError as exc:
        problems.append('service identity: %s' % exc)
    for unit in matrix['role_units'].values():
        events = Path('/sys/fs/cgroup/system.slice/%s/cgroup.events' % unit).read_text()
        if 'frozen 0' not in events:
            problems.append(unit + ' is already frozen')
    # Job churn is normal while the fence is open, so churn alone is reported, not counted. Any other reason is a gap.
    problems.extend('process scan: ' + r for r in raw['reasons'] if 'churn: ' not in r)
    return {'groups': [json.loads(k) + [n] for k, n in sorted(groups.items())], 'stable_scan': raw['complete'],
            'scan_reasons': raw['reasons']}, problems


def fixtures(companion):
    module = companion.load_package(str(PACKAGE))
    report = companion.operate(module, 'check')['fixtures']
    value = {k: [list(x) if isinstance(x, tuple) else x for x in report[k]]
             for k in ('present', 'missing', 'collisions', 'aliases')}
    return value, ['fixture collision: %s: %s' % tuple(c) for c in report['collisions']]


def canary(module):
    report = module.audit()
    value = {'mandatory_missing': report['mandatory_missing'], 'ready_after_prepare': not report['other_missing']}
    return value, ['missing prerequisite: ' + p for p in report['other_missing']]


def created_by_prepare(companion):
    module = companion.load_package(str(PACKAGE))
    document = module.load_inventory()
    return {e['path'] for e in document['files']} | {e['path'] for e in document['aliases']}


def matrix_paths(composite, hostproof, companion, expected):
    require(set(expected) == set(composite.checks()), 'expected rows differ from the matrix')
    prepared, seen, changed, problems, pending = created_by_prepare(companion), {}, [], [], set()
    for ident, was in sorted(expected.items()):
        path = was['path']
        require(path == composite.checks()[ident]['path'], 'expected path differs: ' + ident)
        if path not in seen:
            try:
                meta = composite.metadata(path)
                last = meta['objects'][-1]
                now = {'present': meta['missing'] is None}
                now.update({'kind': KINDS[stat.S_IFMT(last['mode'])], 'mode': format(last['mode'] & 0o7777, '04o'),
                            'uid': last['uid'], 'gid': last['gid']} if now['present'] else
                           {'kind': None, 'mode': None, 'uid': None, 'gid': None})
                names = last['nlink'] if now['present'] and now['kind'] == 'file' else 1
                try:
                    hostproof.complete_metadata(meta)
                    alias = None
                except ValueError as exc:
                    alias = str(exc)
                seen[path] = (now, names, alias)
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                seen[path] = (None, 1, reason(exc))
        now, names, alias = seen[path]
        if now is not None and not now['present'] and was['present'] and path in prepared:
            pending.add(path)
            continue
        if alias:
            problems.append('path proof %s: %s' % (path, alias))
        before = {k: was[k] for k in ('present', 'kind', 'mode', 'uid', 'gid')}
        if now is not None and now != before:
            changed.append({'id': ident, 'path': path, 'class': was['class'], 'before': before, 'now': now})
            if now['present'] != before['present'] or now['kind'] != before['kind']:
                problems.append('%s was %s, now %s (class %s)' % (
                    path, before['kind'] or 'absent', now['kind'] or 'absent', was['class']))
    links = {p: n for p, (_, n, _) in seen.items() if n > 1}
    return {'rows': len(expected), 'paths': len(seen), 'created_by_prepare': sorted(pending),
            'metadata_changes': changed, 'hardlinked': links}, sorted(set(problems))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--companion', required=True)
    parser.add_argument('--expected', required=True)
    args = parser.parse_args()
    require(os.geteuid() == 0, 'root required')
    require(sha(args.companion) == COMPANION_SHA256, 'companion differs')
    require(sha(args.expected) == EXPECTED_SHA256, 'expected rows file differs')
    # Nothing from the installed packages is imported before every byte is verified.
    companion = load(args.companion, 'gap_companion')
    companion.load_package(str(PACKAGE))
    count = trusted_tree(SERVICE_PACKAGE, SERVICE_MANIFEST_SHA256)
    print(json.dumps({'section': 'packages', 'ok': True, 'value': {'1.0.31': 'verified', '1.0.30_files': count}}))
    sys.path.insert(0, str(PACKAGE / 'acceptance'))
    import composite
    import execution
    import hostproof
    execution.source_inventory()
    bridge = load(PACKAGE / 'acceptance/live-bridge.py', 'gap_bridge')
    canary_module = load(PACKAGE / 'acceptance/production-canary.py', 'gap_canary')
    expected = json.loads(Path(args.expected).read_text())
    section('host', host)
    section('tools', tools)
    section('audit', audit_state)
    section('runner', lambda: runner_identity(composite))
    section('apparmor_policy', lambda: policy(hostproof))
    section('database', lambda: database(execution))
    section('processes', lambda: processes(bridge, composite))
    section('fixtures', lambda: fixtures(companion))
    section('canary', lambda: canary(canary_module))
    section('matrix_paths', lambda: matrix_paths(composite, hostproof, companion, expected))
    print(json.dumps({'result': 'GAP_CHECK_COMPLETE', 'gaps': len(gaps), 'admission_authority': False}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
