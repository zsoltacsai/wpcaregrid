#!/usr/bin/env python3
"""Private mount-namespace producer used by the supervised collection transaction.

The systemd manager starts this launcher UNCONFINED as root. Mount preparation
precedes onexec transition. No AppArmorProfile= is set on the launcher unit.
An exact loaded profile is selected through the kernel's onexec interface.
No profile is generated, changed, loaded, or widened here.
"""
import ctypes
import os
from pathlib import Path
import resource
import select
import signal
import stat
import subprocess
import sys
import time
import seccomp as seccomp_module
from composite import (HERE, canonical, digest, enforce_label, exclusive_json, identity,
                       read_json, require, sha)

MASKS = ['/etc', '/var', '/home', '/root', '/run', '/tmp', '/proc', '/sys', '/dev', '/mnt', '/media', '/srv', '/opt', '/usr']
EXECUTABLES = {
    'wpcaregrid-nginx': '/usr/sbin/nginx',
    'wpcaregrid-php-fpm-production': '/usr/sbin/php-fpm8.5',
    'wpcaregrid-php-cli-production-build': '/usr/bin/php8.5',
    'wpcaregrid-php-cli-production-deploy': '/usr/bin/php8.5',
    'wpcaregrid-php-cli-production-phase2b': '/usr/bin/php8.5',
}
libc = ctypes.CDLL(None, use_errno=True)


def mount(source, target, fs, flags, options=None):
    args = [None if x is None else os.fsencode(x) for x in (source, target, fs)]
    require(libc.mount(*args, ctypes.c_ulong(flags),
                       None if options is None else os.fsencode(options)) == 0,
            'mount failed errno=' + str(ctypes.get_errno()))


def setup_namespace(plan, probe):
    require(os.geteuid() == 0 and identity(os.getpid())['label'] == 'unconfined',
            'setup must be root unconfined')
    require(plan['masked_roots'] == MASKS, 'mask plan mismatch')
    # Synthetic directories, the probe bind source and executable placeholders must be
    # exactly 0755 (files 0666 via fchmod) regardless of the caller's umask: a 077 umask
    # made them 0700 and the dropped uid could not execute the probe (EACCES).
    os.umask(0o022)
    host_namespace = os.readlink('/proc/self/ns/mnt')
    # Hold the only required AppArmor control FD before synthetic /proc hides it.
    transition_fd = os.open('/proc/self/attr/exec', os.O_WRONLY | os.O_CLOEXEC)
    probe_fd = os.open(probe, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    require(stat.S_ISREG(os.fstat(probe_fd).st_mode) and sha(probe) == plan['probe_sha256'],
            'probe pin mismatch')
    require(libc.unshare(0x00020000) == 0, 'unshare mount failed')  # CLONE_NEWNS
    namespace = os.readlink('/proc/self/ns/mnt')
    require(namespace != host_namespace, 'namespace isolation failed')
    mount(None, '/', None, 1 << 14 | 1 << 18)  # MS_REC | MS_PRIVATE
    # Do not make host directories. Every mountpoint must already exist, without
    # symlink traversal, and mounts exist only in this private namespace.
    for root in MASKS:
        require(os.path.isdir(root) and not os.path.islink(root), 'missing mask root: ' + root)
        mount('wpcg-composite-' + plan['run_id'], root, 'tmpfs', 2 | 4, 'mode=0755,size=16m')
    return transition_fd, probe_fd, host_namespace, namespace


def synthetic_file(path):
    require(any(path == root or path.startswith(root + '/') for root in MASKS),
            'synthetic leaf outside masked roots')
    leaf = Path(path)
    if path.endswith('/'):
        leaf.mkdir(mode=0o755, parents=True, exist_ok=False)
        return
    leaf.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    fd = os.open(leaf, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o666)
    os.fchmod(fd, 0o666)
    os.write(fd, b'WPCG-COMPOSITE-SYNTHETIC-1.0.31\n')
    os.close(fd)


def bind_probe(plan, probe_fd, profile):
    executable = EXECUTABLES[profile]
    Path(executable).parent.mkdir(parents=True, exist_ok=True)
    placeholder = os.open(executable, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o755)
    os.close(placeholder)
    # /proc is synthetic, so use a temporary bind source copied from the retained
    # descriptor. New synthetic canaries and executable are O_EXCL only.
    out = '/tmp/composite-static-probe'
    fd = os.open(out, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o755)
    os.lseek(probe_fd, 0, os.SEEK_SET)
    with os.fdopen(fd, 'wb') as target:
        while True:
            data = os.read(probe_fd, 65536)
            if not data:
                break
            target.write(data)
    require(sha(out) == plan['probe_sha256'], 'copied static probe mismatch')
    mount(out, executable, None, 4096)  # MS_BIND, executable already allowed by exact policy
    return executable


def drop_and_exec(transition_fd, profile, executable, path, access, uid, gid, groups,
                  seccomp=None, sync=None):
    # The kernel consumes this at the immediately following exec. No intermediate
    # program runs and no chroot/pivot_root or AppArmor policy change is used.
    if profile is not None:
        os.write(transition_fd, b'exec ' + profile.encode('ascii'))
    os.close(transition_fd)
    for cap in range(64):
        rc = libc.prctl(24, cap, 0, 0, 0)  # PR_CAPBSET_DROP
        require(rc == 0 or ctypes.get_errno() == 22, 'capability bounding-set drop failed')
    os.setgroups(groups)
    os.setresgid(gid, gid, gid)
    os.setresuid(uid, uid, uid)
    header = (ctypes.c_uint32 * 2)(0x20080522, 0)
    data = (ctypes.c_uint32 * 6)(0, 0, 0, 0, 0, 0)
    require(libc.capset(header, data) == 0, 'capset failed')
    require(libc.prctl(38, 1, 0, 0, 0) == 0, 'no_new_privs failed')
    if seccomp is not None:
        # Same task, still unconfined until the exec below. The supervisor dumps
        # this exact loaded program by ptrace here; the program then survives exec.
        require(sync is not None, 'seccomp attestation handshake missing')
        seccomp_module.install(seccomp)
        os.write(sync[1], b'F')
        require(os.read(sync[0], 1) == b'P', 'seccomp attestation not released')
        os.close(sync[0]); os.close(sync[1])
    intentional_fd = access == 'inherited' or access.startswith('unix:') or (access.startswith('net:') and not access.endswith(':0'))
    os.closerange(4 if intentional_fd else 3, resource.getrlimit(resource.RLIMIT_NOFILE)[0])
    os.execve(executable, [executable, path, access], {'LANG': 'C'})


DESCRIPTOR_KINDS = {stat.S_IFIFO: 'fifo', stat.S_IFSOCK: 'socket', stat.S_IFREG: 'file',
                    stat.S_IFCHR: 'char', stat.S_IFDIR: 'dir', stat.S_IFBLK: 'block'}
DESCRIPTOR_ACCESS = {os.O_RDONLY: 'read', os.O_WRONLY: 'write', os.O_RDWR: 'readwrite'}
# The only descriptors a supervised witness may inherit: the protocol pipes. fd 0
# is the GO/frame channel; fd 1 and fd 2 are the write-only output channels. A
# PHP CLI `fopen("php://stdin")` duplicates fd 0 into a fresh descriptor, so the
# witness uses the CLI `STDIN` resource instead. Every extra descriptor is
# rejected with its exact type/access/inode/target in the diagnostic.
PROTOCOL_FDS = (0, 1, 2)
PROTOCOL_ACCESS = {0: 'read', 1: 'write', 2: 'write'}


def descriptor_snapshot(pid):
    """Describe every /proc/<pid>/fd entry without reading any descriptor content.

    Only kernel metadata is exposed: fd number, kind, access mode, permission bits,
    CLOEXEC and the symlink target (``pipe:[N]``, ``socket:[N]`` or a pathname).
    The target is diagnostic only and is truncated; it is never used as an identity
    by itself. No descriptor is opened, read or written here.
    """
    base = Path('/proc') / str(pid)
    try:
        entries = sorted((base / 'fd').iterdir(), key=lambda p: int(p.name))
    except (FileNotFoundError, NotADirectoryError):
        raise ValueError('probe descriptor view disappeared') from None
    result = []
    for entry in entries:
        fd = int(entry.name)
        try:
            target = os.readlink(entry)
            info = (base / 'fdinfo' / entry.name).read_text().splitlines()
            st = os.stat(entry)
        except (FileNotFoundError, ProcessLookupError):
            raise ValueError('probe descriptor %d disappeared during attestation' % fd) from None
        flags = next((int(line.split()[1], 8) for line in info if line.startswith('flags:')), None)
        require(flags is not None, 'descriptor %d has no fdinfo flags' % fd)
        result.append({
            'fd': fd,
            'kind': DESCRIPTOR_KINDS.get(stat.S_IFMT(st.st_mode), 'other'),
            'access': DESCRIPTOR_ACCESS.get(flags & 3, 'unknown'),
            'mode': '%04o' % (stat.S_IMODE(st.st_mode)),
            'dev': st.st_dev,
            'ino': st.st_ino,
            'cloexec': bool(flags & os.O_CLOEXEC),
            'target': target if len(target) <= 160 else target[:157] + '...',
        })
    return result


def descriptor_summary(descriptors):
    return ', '.join('%d:%s:%s:mode=%s:cloexec=%s:%s'
                     % (d['fd'], d['kind'], d['access'], d['mode'],
                        'yes' if d['cloexec'] else 'no', d['target'])
                     for d in descriptors) or 'none'


def verify_descriptors(descriptors, expected_fds=None, protocol_pipes=False):
    """Reject any descriptor set not exactly the reviewed one, with metadata.

    ``protocol_pipes`` additionally requires fd 0/1/2 to be live protocol FIFOs
    with the reviewed access direction and without CLOEXEC. Any socket, regular
    file, character device (including /dev/null) or duplicate protocol stream is
    therefore an exact failure naming the fd, not a broad allowance.
    """
    expected = list(PROTOCOL_FDS if expected_fds is None else expected_fds)
    actual = sorted(d['fd'] for d in descriptors)
    require(actual == sorted(expected),
            'probe descriptor set mismatch: expected=%s actual=%s descriptors=[%s]'
            % (expected, actual, descriptor_summary(descriptors)))
    by_fd = {d['fd']: d for d in descriptors}
    if protocol_pipes:
        for fd in PROTOCOL_FDS:
            d = by_fd[fd]
            require(d['kind'] == 'fifo' and d['target'].startswith('pipe:['),
                    'protocol descriptor %d is not a pipe: %s' % (fd, descriptor_summary([d])))
            require(d['access'] == PROTOCOL_ACCESS[fd] and d['cloexec'] is False,
                    'protocol descriptor %d has wrong access/cloexec: %s'
                    % (fd, descriptor_summary([d])))


def attest_probe(pid, profile, namespace, probe_sha256, uid, gid, groups, expected_fds=None,
                 protocol_pipes=False, descriptors=None):
    observed = identity(pid)  # Supervisor retains the real host /proc view.
    require(observed['label'] == 'unconfined' if profile is None else enforce_label(observed['label'], profile),
            'wrong exact enforce label')
    require(observed['mnt_ns'] == namespace, 'probe escaped namespace')
    require(observed['uids'] == [uid] * 4 and observed['gids'] == [gid] * 4 and
            observed['groups'] == sorted(groups), 'probe credentials mismatch')
    require(all(int(v, 16) == 0 for v in observed['caps'].values()), 'probe retains capabilities')
    base = Path('/proc') / str(pid)
    if descriptors is None:
        descriptors = descriptor_snapshot(pid)
    verify_descriptors(descriptors, expected_fds, protocol_pipes)
    require(sha(base / 'exe') == probe_sha256, 'wrong probe executable')
    return observed


def synthetic_executable(path, source_fd, expected):
    require(any(path.startswith(root + '/') for root in MASKS), 'exec target outside masks')
    Path(path).parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o755)
    os.lseek(source_fd, 0, os.SEEK_SET)
    with os.fdopen(fd, 'wb') as out:
        while True:
            data = os.read(source_fd, 65536)
            if not data:
                break
            out.write(data)
    require(sha(path) == expected, 'synthetic executable copy mismatch')


def launch_command(plan_path, check_id, probe_path, evidence_dir):
    # Standalone invocations cannot bypass the run-wide inventory, audit or cleanup.
    raise ValueError('runtime disabled outside runner.py --collect supervised transaction')


if __name__ == '__main__':
    try:
        require(len(sys.argv) == 5, 'usage: namespace-producer.py PLAN CHECK PROBE EVIDENCE')
        launch_command(*sys.argv[1:])
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)


def reproduce_links(meta):
    """Recreate observed root-owned data symlinks entirely inside synthetic masks.

    proc magic links are not userspace symlinks: their literal pathname rule is
    tested here, and their live kernel semantics are mandatory C peer probes.
    """
    for link in meta['links']:
        path=link['path']
        if path.startswith('/proc/'):
            continue
        target=os.path.normpath(str(Path(path).parent/link['target']))
        require(any(target.startswith(root+'/') for root in MASKS), 'symlink leaves synthetic masks')
        require(any(path.startswith(root+'/') for root in MASKS), 'symlink source leaves masks')
        Path(path).parent.mkdir(mode=0o755,parents=True,exist_ok=True)
        Path(target).parent.mkdir(mode=0o755,parents=True,exist_ok=True)
        if target != meta['resolved']:
            Path(target).mkdir(mode=0o755,parents=True,exist_ok=True)
        os.symlink(link['target'],path)  # refuses every collision
