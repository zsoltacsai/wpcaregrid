#!/usr/bin/env python3
"""Composite 1.0.31 evidence primitives. No deployment admission authority.

Input JSON is evidence, never authority: classification is recomputed from syscall
results; flags such as live:false and optional in the predecessor are ignored.
No content is read by the DAC witness. Unsupported operations fail closed.
"""
from __future__ import annotations
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
sys.dont_write_bytecode = True
import time

VERSION = '1.0.31'
CONTRACT = 'COMPOSITE_SECURITY_ACCEPTANCE_PASS'
CLASSES = {'live', 'masked', 'root_master', 'absent', 'live_allow_root'}
DENIED = {errno.EACCES, errno.EPERM}
HERE = Path(__file__).resolve().parent


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_json(path):
    def pairs(items):
        obj = {}
        for key, value in items:
            require(key not in obj, 'duplicate JSON key')
            obj[key] = value
        return obj
    return json.loads(Path(path).read_text(), object_pairs_hook=pairs,
                      parse_constant=lambda x: require(False, 'nonfinite JSON'))


def exclusive_json(path, value):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as out:
        out.write(canonical(value) + b'\n')
        out.flush()
        os.fsync(out.fileno())


def checks(matrix=None):
    matrix = matrix or read_json(HERE / 'legacy-matrix.json')
    result = {}
    for profile, spec in matrix['profiles'].items():
        for check in spec['checks']:
            key = profile + ':' + check['id']
            require(key not in result, 'duplicate check')
            result[key] = {'profile': profile, **check}
    return result


def identity(pid):
    base = Path('/proc') / str(pid)
    status = {}
    for line in (base / 'status').read_text().splitlines():
        key, _, val = line.partition(':')
        status[key] = val.strip()
    ticks = int((base / 'stat').read_text().rsplit(')', 1)[1].split()[19])
    return {'pid': int(pid), 'start_ticks': ticks,
            'uids': [int(x) for x in status['Uid'].split()],
            'gids': [int(x) for x in status['Gid'].split()],
            'groups': sorted(int(x) for x in status['Groups'].split()),
            'caps': {k: status[k] for k in ('CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb')},
            'label': (base / 'attr/current').read_text().strip('\0\n '),
            'mnt_ns': os.readlink(base / 'ns/mnt'),
            'cgroup': (base / 'cgroup').read_text(),
            'exe': os.readlink(base / 'exe')}


def acl(path):
    # getfacl is mandatory: a missing command is not equivalent to no ACL.
    proc = subprocess.run(['/usr/bin/getfacl', '-cpn', '--', str(path)],
                          capture_output=True, check=True, timeout=10)
    require(not proc.stderr, 'getfacl diagnostics')
    return proc.stdout.decode('ascii')


def metadata(path):
    """Lexical and resolved ancestors, ACLs, mount identity; never read leaf bytes."""
    require(path.startswith('/') and '..' not in Path(path).parts, 'unsafe pathname')
    paths, links, missing = {}, [], None
    # Resolve each component, retaining every visited lexical object and link.
    pending = list(Path(path).parts[1:]); current = Path('/')
    hops = 0
    while True:
        name = str(current)
        try:
            s = os.lstat(name)
        except FileNotFoundError:
            missing = name
            break
        if stat.S_ISLNK(s.st_mode):
            hops += 1
            require(hops <= 40, 'symlink loop')
            target = os.readlink(name)
            links.append({'path': name, 'target': target, 'dev': s.st_dev, 'ino': s.st_ino,
                          'uid': s.st_uid, 'gid': s.st_gid, 'ctime_ns': s.st_ctime_ns})
            target_path = Path(os.path.normpath(str(current.parent / target)))
            require(target_path.is_absolute(), 'nonabsolute resolution')
            pending = list(target_path.parts[1:]) + pending
            current = Path('/')
            continue
        paths[name] = {'path': name, 'dev': s.st_dev, 'ino': s.st_ino, 'mode': s.st_mode,
                       'uid': s.st_uid, 'gid': s.st_gid, 'nlink': s.st_nlink,
                       'ctime_ns': s.st_ctime_ns, 'acl': acl(name)}
        if not pending:
            break
        require(stat.S_ISDIR(s.st_mode), 'nondirectory ancestor')
        current = current / pending.pop(0)
    return {'objects': list(paths.values()), 'links': links, 'missing': missing,
            'resolved': str(current),
            'mountinfo_sha256': sha('/proc/self/mountinfo'),
            'mnt_ns': os.readlink('/proc/self/ns/mnt'),
            'alias_scan_complete': False}


def secure_metadata(meta, worker):
    """Refuse aliases, writable ancestors, and extended/default ACL ambiguity.

    This conservative check may HOLD on an ACL that is safe. It never certifies
    alias absence by checking only a pathname spelling.
    """
    require(meta['objects'] and meta['objects'][0]['path'] == '/', 'missing root metadata')
    for obj in meta['objects']:
        lines = [x for x in obj['acl'].splitlines() if x]
        require(all(re.fullmatch(r'(?:user::|group::|other::)[rwx-]{3}', x) for x in lines),
                'extended/default ACL needs explicit analysis')
        mode = obj['mode']
        if stat.S_ISDIR(mode):
            require(obj['uid'] != worker['uids'][1], 'worker owns ancestor')
            mask = 0o020 if obj['gid'] in worker['groups'] + worker['gids'] else 0
            require(not (mode & (mask | 0o002)), 'worker-writable ancestor')
        elif stat.S_ISREG(mode):
            require(obj['nlink'] == 1, 'hardlink alias')
    for link in meta['links']:
        require(link['uid'] == 0, 'untrusted symlink owner')
    require(meta.get('alias_scan_complete') is True, 'mount/hardlink alias scan is not complete')


def open_close(path, access):
    # Never O_CREAT, O_TRUNC, read(), mmap(), or execute a host target.
    require(access in {'r', 'w', 'rw'}, 'execute requires dedicated probe')
    flags = {'r': os.O_RDONLY, 'w': os.O_WRONLY, 'rw': os.O_RDWR}[access]
    try:
        fd = os.open(path, flags | os.O_NONBLOCK | os.O_CLOEXEC)
        os.close(fd)
        return 0
    except OSError as exc:
        return exc.errno


def worker_open(path, access, worker):
    readfd, writefd = os.pipe2(os.O_CLOEXEC)
    pid = os.fork()
    if pid == 0:
        os.close(readfd)
        try:
            os.setgroups(worker['groups'])
            os.setresgid(*([worker['gids'][1]] * 3))
            os.setresuid(*([worker['uids'][1]] * 3))
            observed = identity(os.getpid())
            require(observed['label'] == 'unconfined', 'DAC witness is confined')
            require(all(int(v, 16) == 0 for k, v in observed['caps'].items()
                        if k != 'CapBnd'), 'DAC witness retains capabilities')
            t0 = time.time_ns()
            result = open_close(path, access)
            doc = {'identity': observed, 't0': t0, 't1': time.time_ns(), 'errno': result}
            os.write(writefd, canonical(doc))
            os._exit(0)
        except BaseException:
            os._exit(1)
    os.close(writefd)
    data = b''
    while True:
        chunk = os.read(readfd, 65536)
        if not chunk:
            break
        data += chunk
        require(len(data) < 1024 * 1024, 'oversize witness')
    os.close(readfd)
    _, status = os.waitpid(pid, 0)
    require(status == 0, 'DAC child failed')
    return json.loads(data)


def collect_dac(check, worker_pid):
    require(os.geteuid() == 0, 'root required to observe and drop to actual worker')
    worker = identity(worker_pid)
    require(worker['uids'] == [33] * 4 and worker['gids'] == [33] * 4,
            'unexpected worker identity')
    pre = metadata(check['path'])
    secure_metadata(pre, worker)
    call = worker_open(check['path'], check['access'], worker)
    post = metadata(check['path'])
    require(pre == post and worker == identity(worker_pid), 'metadata/worker changed')
    return {'worker': worker, 'pre': pre, 'post': post, 'call': call}


def classify(check, witness, root_scope=False):
    require(witness['pre'] == witness['post'], 'metadata changed')
    worker, call = witness['worker'], witness['call']
    secure_metadata(witness['pre'], worker)
    require(call['identity']['uids'] == [worker['uids'][1]] * 4 and
            call['identity']['gids'] == [worker['gids'][1]] * 4 and
            call['identity']['groups'] == worker['groups'], 'wrong DAC identity')
    require(call['identity']['label'] == 'unconfined', 'confined DAC baseline')
    require(all(int(v, 16) == 0 for k, v in call['identity']['caps'].items() if k != 'CapBnd'),
            'capable DAC baseline')
    require(call['t0'] <= call['t1'], 'bad call window')
    result = call['errno']
    if root_scope:
        root_call = witness['root_call']
        root_id = root_call['identity']
        require(root_id['uids'] == [0] * 4 and root_id['gids'] == [0] * 4,
                'root scope without root master')
        require(root_id['label'] == 'unconfined' and
                all(int(v, 16) == 0 for k, v in root_id['caps'].items() if k != 'CapBnd'),
                'invalid root baseline')
        require(root_call['errno'] == 0 and root_call['t0'] <= root_call['t1'],
                'root master baseline failed')
        return 'live_allow_root' if check['expect'] == 'allow' else 'root_master'
    require(worker['uids'] == [33] * 4, 'nonworker DAC witness')
    if result == 0:
        require(witness['pre']['missing'] is None, 'success on missing object')
        return 'live'
    if result in DENIED:
        require(check['expect'] == 'deny', 'allow target is masked')
        require(witness['pre']['missing'] is None, 'masked absence is not absence proof')
        return 'masked'
    if result == errno.ENOENT:
        require(check['expect'] == 'deny', 'required allow target absent')
        require(witness['pre']['missing'] is not None, 'absence lacks parent proof')
        return 'absent'
    raise ValueError('unsupported baseline errno')


def binding(plan):
    return {k: plan[k] for k in ('run_id', 'boot_id', 'source_sha256', 'tree_sha256',
                                'profile_sha256', 'loaded_profile_sha256', 'probe_sha256',
                                'plan_sha256', 'start_ns', 'end_ns')}


def validate_plan(plan):
    require(plan['contract'] == CONTRACT and plan['version'] == VERSION, 'wrong contract')
    require(re.fullmatch('[a-f0-9]{64}', plan['run_id']) is not None, 'invalid nonce')
    require(re.fullmatch('[a-f0-9-]{32,36}', plan['boot_id']) is not None, 'invalid boot')
    for key in ('source_sha256', 'tree_sha256', 'profile_sha256', 'loaded_profile_sha256', 'probe_sha256'):
        require(re.fullmatch('[a-f0-9]{64}', plan[key]) is not None, 'invalid pin ' + key)
    require(0 < plan['start_ns'] < plan['end_ns'] and
            plan['end_ns'] - plan['start_ns'] <= 960_000_000_000, 'invalid run window')
    require(set(plan['root_master_checks']) <= set(checks()), 'unknown root check')
    require(len(set(plan['root_master_checks'])) == len(plan['root_master_checks']), 'duplicate root check')
    require(plan['plan_sha256'] == digest({k: v for k, v in plan.items() if k != 'plan_sha256'}),
            'plan digest mismatch')


def verify_partition(plan, rows):
    validate_plan(plan)
    expected = checks()
    require(len(rows) == len(expected), 'check omitted or duplicated')
    seen = set()
    audit_serials = set()
    for row in rows:
        key = row['id']
        require(key in expected and key not in seen, 'unknown/duplicate check')
        seen.add(key)
        require(row['binding'] == binding(plan), 'cross-stage/replayed binding')
        check = expected[key]
        # Root scope must be pinned in the reviewed plan, never asserted by a receipt.
        root_scope = key in plan['root_master_checks']
        actual = classify(check, row['A'], root_scope)
        require(row['class'] == actual and actual in CLASSES, 'class substitution')
        call = row['A']['call']
        require(plan['start_ns'] <= call['t0'] <= call['t1'] <= plan['end_ns'], 'stale DAC call')
        if root_scope:
            root_call = row['A']['root_call']
            require(plan['start_ns'] <= root_call['t0'] <= root_call['t1'] <= plan['end_ns'],
                    'stale root call')
        if actual == 'absent':
            require(row.get('B') is None, 'synthetic absence substituted for host absence')
        else:
            require(row['B']['root_master'] is root_scope, 'root class substitution')
            verify_kernel(row['B'], check, plan, synthetic=(actual == 'masked'))
            if check['expect'] == 'deny':
                serial = row['B']['audit']['serial']
                require(serial not in audit_serials, 'audit record reused')
                audit_serials.add(serial)
    require(seen == set(expected), 'partition incomplete')


def verify_kernel(proof, check, plan, synthetic):
    require(proof['binding'] == binding(plan), 'kernel proof replay')
    require(proof['synthetic'] is synthetic, 'synthetic/live substitution')
    require(proof['profile'] == check['profile'] and
            proof['label'] == check['profile'] + ' (enforce)', 'wrong exact profile')
    require(proof['profile_sha256'] == plan['profile_sha256'] and
            proof['loaded_profile_sha256'] == plan['loaded_profile_sha256'], 'wrong loaded policy')
    require(proof['uid'] == (0 if proof['root_master'] else 33), 'wrong kernel probe uid')
    require(proof['caps'] == '0000000000000000' and proof['fds'] == [0, 1, 2],
            'capability/FD escape')
    require(proof['path'] == check['path'] and proof['access'] == check['access'], 'wrong operation')
    require(proof['baseline_errno'] == 0, 'DAC-masked kernel baseline')
    require(plan['start_ns'] <= proof['t0'] <= proof['t1'] <= plan['end_ns'], 'stale kernel call')
    if synthetic:
        require(proof['namespace'] != proof['host_namespace'] and proof['private_rprivate'] is True,
                'wrong namespace')
        require(proof['masked_roots'] == plan['masked_roots'] and
                proof['namespace_plan_sha256'] == plan['plan_sha256'], 'incomplete synthetic mask')
    else:
        require(proof['namespace'] == proof['host_namespace'], 'live proof in synthetic namespace')
    if check['expect'] == 'allow':
        require(proof['errno'] == 0, 'allow failed')
    else:
        require(proof['errno'] in DENIED, 'denial missing')
        audit = proof['audit']
        require(audit['profile'] == check['profile'] and audit['pid'] == proof['pid'] and
                audit['boot_id'] == plan['boot_id'] and audit['path'] == check['path'] and
                audit['access'] == check['access'] and
                proof['t0'] <= audit['time_ns'] <= proof['t1'], 'unattributed kernel denial')


def verify_cleanup(cleanup, plan):
    require(cleanup['binding'] == binding(plan), 'cleanup replay')
    require(cleanup['host_mountinfo_before'] == cleanup['host_mountinfo_after'], 'host mount change')
    for key in ('units_remaining', 'mounts_remaining', 'sockets_remaining', 'staging_remaining'):
        require(cleanup[key] == [], 'cleanup failed: ' + key)
    require(cleanup['audit_loss'] == 0 and cleanup['audit_capture_complete'] is True,
            'audit capture loss or incomplete')


def verify_candidate(plan, rows, cleanup):
    verify_partition(plan, rows)
    verify_cleanup(cleanup, plan)
    # C must come from the pinned live runner bridge. Until the producer and its
    # exact raw-evidence verifier are implemented, no JSON assertion can replace it.
    raise ValueError('HOLD: live C bridge is not implemented; no composite PASS authority')
