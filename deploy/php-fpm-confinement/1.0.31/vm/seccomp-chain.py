#!/usr/bin/env python3
"""VM-only: the literal production CLI chain with the pinned seccomp filter.

Runs inside the disposable QEMU/KVM review VM after vm-provision.py has installed
the pinned AppArmor profiles, the pinned filter and the test PHP. It is not a
verdict producer for deployment; it is the concrete live evidence that

  * the pinned filter can be attested on this kernel: either the kernel dumps the
    loaded program and it equals the pinned bytes, or the measured state proves
    the filter is installed and the kernel refuses the dump request (EINVAL with
    `Seccomp: 2`/one filter read before the request), which selects the
    contract's explicit fallback evidence model,
  * both the owned installer path and `setpriv` install exactly the pinned bytes
    and the filter survives exec with `Seccomp: 2`, one filter and no_new_privs,
  * the production chain
        setpriv --seccomp-filter ... --no-new-privs \
        --bounding-set=-all --inh-caps=-all --ambient-caps=-all \
        --reuid www-data --regid www-data --init-groups -- \
        aa-exec -p <profile> -- /usr/bin/php8.5 ...
    reaches the exact profile with the filter, and socket(AF_NETLINK) fails with
    EPERM there while the same chain without the filter succeeds (AppArmor
    permits it) and an unconfined filtered process also gets EPERM while AF_UNIX
    still succeeds,
  * the witness that makes that syscall is a real `socket(2)` in the compiled
    `acceptance/probe.c`, not PHP. The chain still execs the literal, reviewed
    `/usr/bin/php8.5` path: a private, recursively private mount namespace made
    by the chain child binds the pinned static witness **over that path** before
    `exec`, so the exact AppArmor profile/executable binding is unchanged while
    the bytes at the path are the witness. `/proc/<pid>/exe` must resolve to
    `/usr/bin/php8.5` and hash to the witness, the host `/usr/bin/php8.5` must
    hash to the untouched PHP before and after, and the chain mount namespace
    must differ from the host's,
  * the stopped/handshake lifetime of every chain carries the reviewed identity:
    /proc/<pid>/status reports Uid and Gid four times 33, exactly the account's
    reviewed supplementary groups and zero CapInh/CapPrm/CapEff/CapBnd/CapAmb.
    The identity is read once while the process runs and again while it is
    stopped for the filter request; the two readings must agree,
  * the historical PAM chain is disproven on this pinned image: the same filter
    in front of ``runuser`` makes libpam's setcred audit record fail at
    ``audit_open()`` (AF_NETLINK, EPERM), so ``runuser`` exits with "failed to
    establish user credentials: System error". Credential drop therefore belongs
    to the same setpriv invocation and never to PAM,
  * the pinned program's own guard branches are live: the i386 `int $0x80` entry
    and the x32 syscall-number bit are killed by the kernel, while the same
    controls without the filter are not killed,
  * no AppArmor record exists for the netlink call, while the same pid's read of
    the reviewed /etc/shadow* fixture is denied by the profile and produces one
    (the audit channel is live).

Every requirement is a hard failure. There is no skip and no waiver.

Measured failure shape this module must not repeat. Artifact /tmp/wpcg-primitives-8f
(PR #500, commit 8f5b467c) reached ``seccomp_dump_capability available=true`` and
then failed the filtered profile chain with ``chain exited 255`` and an empty
stderr 1.5 s after the PHP handshake, because PHP's sockets extension registers
only AF_UNIX/AF_INET/AF_INET6/AF_PACKET (php-src ext/sockets/sockets_arginfo.h,
``register_sockets_symbols``) and the symbolic AF_NETLINK constant was undefined.
Commit 2861bda8 passed the domain numerically (16) and the next artifact
(/tmp/wpcg-primitives-286) failed the provision smoke with an uncaught
``ValueError: socket_create(): Argument #1 ($domain) must be one of AF_UNIX,
AF_PACKET, AF_INET6, or AF_INET``. That is the architectural conclusion: PHP's
``socket_create`` validates the domain against its own registered symbol set in
userspace and raises before ``socket(2)`` is ever issued, so **no numeric value
outside that set can reach the kernel through PHP**. PHP cannot be the syscall
witness. The witness is therefore the pinned static C probe (the same source the
acceptance supervisor already uses for its AF_NETLINK rows), executed through the
literal chain path.
"""
import argparse
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import pwd
import select
import signal
import socket
import struct
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
sys.path.insert(0, str(PACKAGE / 'acceptance'))
from composite import enforce_label, require, sha  # noqa: E402
import seccomp  # noqa: E402

SETPRIV = '/usr/bin/setpriv'
RUNUSER = '/usr/sbin/runuser'
AA_EXEC = '/usr/bin/aa-exec'
PHP = '/usr/bin/php8.5'
JOURNALCTL = '/usr/bin/journalctl'
AUDIT_LOG = Path('/var/log/audit/audit.log')

# The reviewed matrix's DAC-readable deny fixture (/etc/shadow-wpcg-fixture,
# root:root 0644). The live /etc/shadow is DAC-masked for www-data, which would
# deny the read before the profile deny could emit the audited record this
# positive control needs; the fixture is refused only by the pinned
# ``audit deny /etc/shadow*`` rule.
AUDIT_FIXTURE = '/etc/shadow-wpcg-fixture'

# The chain child creates this directory and compiles the witness into it. The
# directory and binary are 0755 so the dropped uid can execute the bind source.
WITNESS_DIR = Path('/run/wpcg-seccomp-witness')
WITNESS_NAME = 'seccomp-net16-witness'

# The witness protocol is the acceptance probe's: one readiness JSON line, one
# GO byte on stdin, then the result JSON line. The witness blocks on GO, so no
# sleep is needed and every attestation happens before the syscall is issued.
WITNESS_MODES = ('netlink', 'unix', 'shadow')

MS_BIND = 4096
MS_REC = 16384
MS_PRIVATE = 1 << 18

GUARD_SOURCE = HERE / 'seccomp-guard-probe.c'
GUARD_MODES = ('netlink', 'unix', 'i386', 'x32')
CAP_KEYS = ('CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb')
STATUS_KEYS = ('Uid', 'Gid', 'Groups') + CAP_KEYS

libc = ctypes.CDLL(None, use_errno=True)


def log(event, **fields):
    print(json.dumps({'t': round(time.time(), 3), 'event': event, **fields}, sort_keys=True), flush=True)


# The stage currently running. Any failure, wherever it is raised, names it.
STAGE = {'name': 'startup'}


def stage(name):
    STAGE['name'] = name
    log('seccomp_chain_stage', stage=name, status='start')


class ChainFailure(ValueError):
    """One chain stage failed; carries the bounded diagnostic into the artifact."""

    def __init__(self, stage_name, reason, **diagnostic):
        super().__init__('%s: %s' % (stage_name, reason))
        self.stage = stage_name
        self.reason = reason
        self.diagnostic = {'stage': stage_name, **diagnostic}


class BoundedStream:
    """Read one process pipe by line under a wall-clock bound, keeping every byte.

    ``readline()`` on a pipe has no deadline: a probe that dies before its
    handshake line, or never writes it, would block until the step timeout and
    leave the artifact without a reason. This reader keeps the full output for
    the diagnostic and fails with the bound instead of hanging.
    """

    def __init__(self, fd):
        self.fd = fd
        self.pending = b''
        self.raw = b''
        self.eof = False

    def _fill(self, deadline):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('stream did not produce a line in time')
        ready, _, _ = select.select([self.fd], [], [], remaining)
        if not ready:
            raise TimeoutError('stream did not produce a line in time')
        chunk = os.read(self.fd, 4096)
        if not chunk:
            self.eof = True
            return False
        self.raw += chunk
        self.pending += chunk
        return True

    def read_line(self, timeout):
        deadline = time.monotonic() + timeout
        while b'\n' not in self.pending and not self.eof:
            self._fill(deadline)
        line, _, self.pending = self.pending.partition(b'\n')
        return line.decode('utf-8', 'replace')

    def drain(self, timeout):
        deadline = time.monotonic() + timeout
        while not self.eof:
            self._fill(deadline)
        return self.text()

    def text(self):
        return self.raw.decode('utf-8', 'replace')


def bounded_drain(stream, timeout=1.0):
    """Everything read from the stream so far, never raising a second failure."""
    try:
        stream.drain(timeout)
    except TimeoutError:
        pass
    return stream.text()


def protocol_json(text, where):
    """One witness protocol line as an object; anything else is a named failure."""
    try:
        value = json.loads(text)
    except ValueError:
        raise ValueError('%s is not a JSON protocol line: %r' % (where, text[-400:])) from None
    require(isinstance(value, dict), '%s is not a JSON object' % where)
    return value


def audit_for(offset, pid, limit=20):
    """This pid's audit records since the stage offset, bounded."""
    if pid is None:
        return []
    return [line for line in audit_since(offset).splitlines()
            if ' pid=%s ' % pid in line][-limit:]


def read(path):
    try:
        return Path(path).read_text(errors='replace').strip('\0\n ')
    except OSError:
        return None


def credentials(pid):
    """Read the kernel-reported credentials of one live or ptrace-stopped task."""
    text = read('/proc/%d/status' % pid)
    require(text is not None, 'credential status for pid %d is unreadable' % pid)
    fields = {}
    for line in text.splitlines():
        key, _, value = line.partition(':')
        fields[key] = value.strip()
    missing = [key for key in STATUS_KEYS if key not in fields]
    require(not missing, 'pid %d status lacks %s' % (pid, ', '.join(missing)))
    return {
        'uids': [int(value) for value in fields['Uid'].split()],
        'gids': [int(value) for value in fields['Gid'].split()],
        'groups': sorted(int(value) for value in fields['Groups'].split()),
        'caps': {key: fields[key] for key in CAP_KEYS},
        'no_new_privs': int(fields.get('NoNewPrivs', '-1')),
    }


def reviewed_identity():
    """The reviewed identity, with the account's groups measured, never assumed.

    The contract pins www-data:33/[33]. The account itself is re-derived from
    the pinned image: its uid/gid must match and its supplementary groups
    (getgrouplist, exactly what setpriv --init-groups installs) must equal the
    reviewed set. A changed account group list fails closed instead of being
    accepted as "the account groups".
    """
    spec = seccomp.credential_identity()
    account = pwd.getpwnam(spec['user'])
    require(account.pw_uid == spec['uid'] and account.pw_gid == spec['gid'],
            '%s account is %d:%d, not the reviewed %d:%d' % (
                spec['user'], account.pw_uid, account.pw_gid, spec['uid'], spec['gid']))
    groups = sorted(os.getgrouplist(spec['user'], account.pw_gid))
    require(groups == spec['supplementary_groups'],
            '%s account groups are %r, not the reviewed %r' % (
                spec['user'], groups, spec['supplementary_groups']))
    return {'uid': spec['uid'], 'gid': spec['gid'],
            'supplementary_groups': groups,
            'capability_sets': list(spec['capability_sets'])}


def check_credentials(observed, expected, where, *, no_new_privs):
    """Assert one exact measured identity and return its evidence view."""
    require(isinstance(observed, dict), '%s identity is not an object' % where)
    require(observed.get('uids') == [expected['uid']] * 4,
            '%s Uid is not four %d: %r' % (where, expected['uid'], observed.get('uids')))
    require(observed.get('gids') == [expected['gid']] * 4,
            '%s Gid is not four %d: %r' % (where, expected['gid'], observed.get('gids')))
    require(observed.get('groups') == expected['supplementary_groups'],
            '%s supplementary groups are not the reviewed account groups: %r' % (where, observed.get('groups')))
    caps = observed.get('caps')
    require(isinstance(caps, dict) and set(caps) == set(expected['capability_sets']),
            '%s capability sets are incomplete: %r' % (where, caps))
    require(all(int(value, 16) == 0 for value in caps.values()),
            '%s retains capabilities: %r' % (where, caps))
    if no_new_privs is not None:
        require(observed.get('no_new_privs') == no_new_privs,
                '%s NoNewPrivs is %r, not %r' % (
                    where, observed.get('no_new_privs'), no_new_privs))
    return {'uids': observed['uids'], 'gids': observed['gids'],
            'groups': observed['groups'], 'caps': dict(caps),
            'no_new_privs': observed['no_new_privs']}


def audit_offset():
    return AUDIT_LOG.stat().st_size if AUDIT_LOG.is_file() else 0


def audit_since(offset):
    if not AUDIT_LOG.is_file():
        return ''
    with AUDIT_LOG.open('rb') as handle:
        handle.seek(offset)
        return handle.read().decode('utf-8', 'replace')


def records_for(text, pid, profile=None, name=None):
    labels = () if profile is None else ('profile="%s"' % profile,
                                         'profile="unconfined//&%s"' % profile)
    hits = []
    for line in text.splitlines():
        if 'apparmor="DENIED"' not in line or ' pid=%s ' % pid not in line:
            continue
        if labels and not any(label in line for label in labels):
            continue
        if name is not None and 'name="%s"' % name not in line:
            continue
        hits.append(line)
    return hits


def netlink_records(text, pid):
    hits = []
    for line in text.splitlines():
        if 'apparmor="DENIED"' not in line or ' pid=%s ' % pid not in line:
            continue
        if 'netlink' in line or ('sock_type="raw"' in line and 'AF_NETLINK' in line):
            hits.append(line)
    return hits


def wait_audit(offset, pid, profile, name, timeout=5.0):
    deadline = time.monotonic() + timeout
    while True:
        text = audit_since(offset)
        hits = records_for(text, pid, profile=profile, name=name)
        if hits or time.monotonic() >= deadline:
            return text, hits
        time.sleep(0.1)


def witness_spec():
    """The contract's pinned witness identity, re-derived on every use."""
    spec = seccomp.witness()
    source = PACKAGE / spec['source']
    require(source.is_file() and not source.is_symlink(), 'pinned witness source missing')
    require(sha(source) == spec['source_sha256'],
            'pinned witness source differs from its contract digest')
    return spec


def witness_args(mode):
    require(mode in WITNESS_MODES, 'unknown witness mode: ' + str(mode))
    return tuple(witness_spec()['argv'][mode])


def credential_drop():
    """The exact reviewed setpriv credential/capability drop, as one argv list."""
    return ['--bounding-set=-all', '--inh-caps=-all', '--ambient-caps=-all',
            '--reuid', 'www-data', '--regid', 'www-data', '--init-groups', '--']


def chain(profile=None, filtered=True, mode='netlink'):
    """The literal production chain; the witness is exec'd through the PHP path."""
    argv = [SETPRIV]
    if filtered:
        argv += ['--seccomp-filter', seccomp.rule()['install_path'], '--no-new-privs']
    argv += credential_drop()
    if profile is not None:
        argv += [AA_EXEC, '-p', profile, '--']
    argv += [PHP, *witness_args(mode)]
    return argv


def static_elf(path):
    """True when the ELF has no PT_INTERP (statically linked), verified from bytes."""
    data = Path(path).read_bytes()
    require(data[:4] == b'\x7fELF', 'witness is not an ELF file')
    require(data[4] == 2 and data[5] == 1, 'witness is not a little-endian ELF64 file')
    e_phoff = struct.unpack_from('<Q', data, 32)[0]
    e_phentsize = struct.unpack_from('<H', data, 54)[0]
    e_phnum = struct.unpack_from('<H', data, 56)[0]
    require(e_phentsize == 56 and e_phnum > 0, 'witness has no readable program headers')
    for index in range(e_phnum):
        at = e_phoff + index * e_phentsize
        require(at + 4 <= len(data), 'witness program header is truncated')
        require(struct.unpack_from('<I', data, at)[0] != 3,
                'witness has a PT_INTERP segment: it is not statically linked')
    return True


def prepare_witness(workdir):
    """Compile the pinned static syscall witness; never reuse an existing binary.

    The source digest comes from the contract; the compiled bytes are recorded and
    every chain re-verifies them before the bind. This is the only executable the
    chain substitutes for `/usr/bin/php8.5`, and it is compiled from the reviewed
    acceptance probe that already implements ``net:16:3:0``.
    """
    spec = witness_spec()
    workdir = Path(workdir)
    require(workdir.is_absolute() and workdir.is_dir() and not workdir.is_symlink(),
            'witness work directory is missing or unsafe')
    binary = workdir / WITNESS_NAME
    require(not binary.exists() and not binary.is_symlink(),
            'witness binary already exists: ' + str(binary))
    argv = [*spec['compile'], str(PACKAGE / spec['source']), '-o', str(binary)]
    proc = subprocess.run(argv, capture_output=True, text=True, timeout=120)
    require(proc.returncode == 0, 'witness build failed: %r' % proc.stderr[-2000:])
    os.chmod(binary, 0o755)
    require(static_elf(binary), 'witness static check failed')
    return {'binary': str(binary), 'binary_sha256': sha(binary),
            'source': spec['source'], 'source_sha256': sha(PACKAGE / spec['source']),
            'source_sha256_pinned': spec['source_sha256'],
            'compile_argv': argv, 'static': True, 'mode': 'PIE-less static ELF64'}


def mount(source, target, filesystem, flags):
    args = [None if value is None else os.fsencode(value) for value in (source, target, filesystem)]
    require(libc.mount(*args, ctypes.c_ulong(flags), None) == 0,
            'mount failed errno=' + str(ctypes.get_errno()))


def enter_witness_namespace(witness):
    """Child-side: private mount namespace, witness bound over the reviewed PHP path.

    No host mount is changed: the new namespace is made recursively private
    first, and the bind exists only until this process (and its namespace) exits.
    """
    require(os.geteuid() == 0, 'witness namespace setup requires root')
    require(sha(witness['binary']) == witness['binary_sha256'],
            'witness bytes changed before the bind')
    require(Path(PHP).is_file() and not Path(PHP).is_symlink(),
            'reviewed chain executable is not a regular file: ' + PHP)
    host_namespace = os.readlink('/proc/self/ns/mnt')
    require(libc.unshare(0x00020000) == 0, 'unshare mount namespace failed errno=' +
            str(ctypes.get_errno()))  # CLONE_NEWNS
    require(os.readlink('/proc/self/ns/mnt') != host_namespace,
            'mount namespace isolation failed')
    mount(None, '/', None, MS_REC | MS_PRIVATE)
    mount(witness['binary'], PHP, None, MS_BIND)
    require(sha(PHP) == witness['binary_sha256'],
            'bound witness bytes differ at the reviewed executable path')


def _spawn(argv, witness):
    out_r, out_w = os.pipe2(os.O_CLOEXEC)
    err_r, err_w = os.pipe2(os.O_CLOEXEC)
    go_r, go_w = os.pipe2(os.O_CLOEXEC)
    pid = os.fork()
    if pid == 0:  # pragma: no cover - child path, verified through the parent
        try:
            os.setsid()
            os.close(out_r)
            os.close(err_r)
            os.close(go_w)
            os.dup2(go_r, 0)
            os.dup2(out_w, 1)
            os.dup2(err_w, 2)
            for fd in (out_w, err_w, go_r):
                if fd > 2:
                    os.close(fd)
            enter_witness_namespace(witness)
            os.execv(argv[0], argv)
        except BaseException as exc:
            try:
                os.write(2, ('WITNESS_SETUP_FAILED: %s: %s\n' % (
                    type(exc).__name__, exc)).encode('utf-8', 'replace'))
            except OSError:
                pass
            os._exit(78)
    os.close(out_w)
    os.close(err_w)
    os.close(go_r)
    return pid, go_w, out_r, err_r


def _terminate(pid):
    for kill in (lambda: os.killpg(pid, signal.SIGKILL), lambda: os.kill(pid, signal.SIGKILL)):
        try:
            kill()
        except (ProcessLookupError, PermissionError):
            pass
    try:
        _, status = os.waitpid(pid, 0)
        return status
    except ChildProcessError:
        return None


def _reap(pid, timeout=20.0):
    deadline = time.monotonic() + timeout
    while True:
        done, status = os.waitpid(pid, os.WNOHANG)
        if done:
            break
        require(time.monotonic() < deadline, 'chain did not exit')
        select.select([], [], [], 0.01)
    if os.WIFSIGNALED(status):
        return -os.WTERMSIG(status)
    require(os.WIFEXITED(status), 'chain gave an unreadable wait status')
    return os.WEXITSTATUS(status)


def check_executable_binding(result, witness):
    """The chain path is the reviewed PHP path, but its bytes are the witness."""
    require(result['exe'] == PHP,
            'chain /proc/<pid>/exe is %r, not the reviewed %s' % (result['exe'], PHP))
    require(result['exe_sha256'] == witness['binary_sha256'],
            'chain executable bytes are not the pinned witness')
    require(result['mount_namespace'] != result['host_mount_namespace'],
            'chain did not run in a private mount namespace')
    return {'path': PHP, 'resolved_exe': result['exe'],
            'exe_sha256': result['exe_sha256'],
            'witness_sha256': witness['binary_sha256'],
            'host_mount_namespace': result['host_mount_namespace'],
            'chain_mount_namespace': result['mount_namespace'],
            'private_mount_namespace': True}


def dump_bound(pid, filtered, capability):
    """One recorded dump attempt; never a pass unless the bytes are measured.

    The task is held stopped for the kernel request, so the credential and
    filter state read inside this window is the state the request was made on.
    """
    if not filtered:
        return None, None, None
    try:
        with seccomp.stopped(pid):
            stopped = {'status': seccomp.status(pid), 'credentials': credentials(pid)}
            try:
                dumped = seccomp.loaded_filter_bytes(pid)
            except OSError as exc:
                return None, {'kind': 'ptrace_refused', 'errno': exc.errno,
                              'reason': str(exc)}, stopped
            except seccomp.DumpUnavailable as exc:
                require(capability['available'] is False,
                        'kernel refused one dump although the capability probe measured it can dump')
                return None, {'kind': 'request_unavailable', 'errno': exc.errno,
                              'cause': capability['cause'], 'reason': str(exc)}, stopped
    except OSError as exc:
        return None, {'kind': 'ptrace_refused', 'errno': exc.errno, 'reason': str(exc)}, None
    require(dumped == seccomp.program_bytes(),
            'dumped filter differs from the pinned bytes')
    return hashlib.sha256(dumped).hexdigest(), None, stopped


def run_chain(stage_name, profile, filtered, mode, capability, expected, witness):
    """Run one chain stage; any failure keeps the stage, stdout, stderr and audit.

    The witness readiness and result lines are read with a wall-clock bound, so a
    witness/infrastructure fault surfaces as the exact stage that failed together
    with a reason, never as a bare exit status.
    """
    stage(stage_name)
    argv = chain(profile, filtered, mode)
    offset = audit_offset()
    pid, go, out_fd, err_fd = _spawn(argv, witness)
    out = BoundedStream(out_fd)
    err = BoundedStream(err_fd)
    observed = {'pid': None, 'rc': None}
    reaped = False

    def failure(reason):
        status = _terminate(pid)
        observed['rc'] = None if status is None else os.waitstatus_to_exitcode(status)
        stdout = bounded_drain(out)
        stderr = bounded_drain(err)
        for handle in (go, out_fd, err_fd):
            try:
                os.close(handle)
            except OSError:
                pass
        return ChainFailure(stage_name, reason, argv=argv, pid=observed['pid'],
                            rc=observed['rc'], filtered=filtered, mode=mode,
                            profile=profile, stdout=stdout, stderr=stderr,
                            audit=audit_for(offset, observed['pid']))

    log('seccomp_chain_stage', stage=stage_name, status='handshake', pid=pid,
        filtered=filtered, profile=profile, mode=mode, witness=witness['binary_sha256'])
    try:
        first = out.read_line(30.0).strip()
        if not first:
            raise failure('witness did not report its readiness line')
        try:
            ready = protocol_json(first, 'witness readiness')
        except ValueError as exc:
            raise failure(str(exc)) from None
        if ready.get('ready') is not True:
            raise failure('witness readiness is not true: %r' % ready)
        ready_pid = ready.get('pid')
        if not isinstance(ready_pid, int) or ready_pid != pid:
            raise failure('witness reported pid %r, not %d' % (ready_pid, pid))
        observed['pid'] = ready_pid
        label = read('/proc/%d/attr/current' % pid)
        exe = os.readlink('/proc/%d/exe' % pid)
        mount_namespace = os.readlink('/proc/%d/ns/mnt' % pid)
        exe_sha256 = sha('/proc/%d/exe' % pid)
        require(ready.get('uid') == expected['uid'] and ready.get('gid') == expected['gid'],
                'witness readiness identity is %r:%r, not %d:%d' % (
                    ready.get('uid'), ready.get('gid'), expected['uid'], expected['gid']))
        parents = []
        cursor = pid
        for _ in range(4):
            parent = read('/proc/%d/status' % cursor)
            if parent is None:
                break
            ppid = next((int(line.split()[1]) for line in parent.splitlines()
                         if line.startswith('PPid:')), 0)
            if ppid <= 1:
                break
            parents.append({'pid': ppid, 'cmdline': read('/proc/%d/cmdline' % ppid)})
            cursor = ppid
        state = seccomp.status(pid)
        if not filtered:
            require(state['seccomp'] == 0 and state['seccomp_filters'] == 0,
                    'unfiltered control inherited a seccomp filter: %r' % state)
        # The handshake window: the witness has exec'd and reported readiness, so
        # these are the credentials that will issue the syscall. They are
        # re-measured below while the task is stopped for the filter request and
        # both readings must agree.
        live_credentials = check_credentials(
            credentials(pid), expected, 'chain pid %d' % pid,
            no_new_privs=(1 if filtered else None))
        loaded_sha256, dump_error, stopped = dump_bound(pid, filtered, capability)
        stopped_credentials = None
        if stopped is not None:
            require(stopped['status'] == state,
                    'filter state changed inside the stopped window: %r -> %r' % (
                        state, stopped['status']))
            stopped_credentials = check_credentials(
                stopped['credentials'], expected, 'stopped pid %d' % pid, no_new_privs=1)
            require(stopped_credentials == live_credentials,
                    'credentials changed between the handshake and the stopped window')
        try:
            os.write(go, b'G')
        except OSError as exc:
            raise failure('witness GO delivery failed: %s' % exc) from None
        second = out.read_line(30.0).strip()
        if not second:
            raise failure('witness exited without a result line')
        try:
            result = protocol_json(second, 'witness result')
        except ValueError as exc:
            raise failure(str(exc)) from None
        require(result.get('pid') == pid, 'witness result PID substitution')
        require(isinstance(result.get('errno'), int) and 0 <= result['errno'] <= 4095,
                'witness result errno is not a kernel error number: %r' % result.get('errno'))
    except TimeoutError as exc:
        raise failure('witness protocol: %s' % exc) from None
    except (ValueError, OSError) as exc:
        if isinstance(exc, ChainFailure):
            raise
        raise failure('%s: %s' % (type(exc).__name__, exc)) from exc
    # Drain both pipes to EOF (bounded) before reaping: a tiny witness output can
    # never fill a pipe, and the bound keeps a stuck child from hanging the step.
    err_text = bounded_drain(err, 20.0)
    out_text = bounded_drain(out, 5.0)
    try:
        rc = _reap(pid)
    except ValueError:
        raise failure('chain did not exit') from None
    observed['rc'] = rc
    os.close(go)
    os.close(out_fd)
    os.close(err_fd)
    if rc != 0:
        raise ChainFailure(stage_name, 'chain exited %s' % rc, argv=argv,
                           pid=observed['pid'], rc=rc, filtered=filtered, mode=mode,
                           profile=profile, stdout=out_text[-4000:],
                           stderr=err_text[-4000:], audit=audit_for(offset, observed['pid']))
    log('seccomp_chain_stage', stage=stage_name, status='ok', pid=pid, rc=rc)
    return {'argv': argv, 'pid': pid, 'label': label, 'parents': parents,
            'status': state, 'ready': ready, 'result': result,
            'stdout': second, 'stdout_full': out_text[-2000:],
            'stderr': err_text[-2000:], 'rc': rc,
            'exe': exe, 'exe_sha256': exe_sha256, 'mount_namespace': mount_namespace,
            'host_mount_namespace': HOST_MOUNT_NAMESPACE,
            'loaded_sha256': loaded_sha256,
            'filter_dump_error': dump_error, 'credentials': live_credentials,
            'stopped_credentials': stopped_credentials, 'witness': witness}


HOST_MOUNT_NAMESPACE = os.readlink('/proc/self/ns/mnt')


def direct_witness(binary, prefix, mode, timeout=30.0):
    """Run the compiled witness once under an argv prefix; the provisioner's smoke.

    The same protocol and the same compiled source as the chain, but started as
    the reviewed uid without the filter or the profile. This proves the witness
    itself works on this image before the chain depends on it, so a witness fault
    fails at provision with the visible stdout/stderr and the exact mode.
    """
    argv = [*prefix, str(binary), *witness_args(mode)]
    proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, close_fds=True)
    out = BoundedStream(proc.stdout.fileno())
    err = BoundedStream(proc.stderr.fileno())
    try:
        ready_line = out.read_line(timeout)
        if ready_line.strip() == '':
            raise ValueError('witness smoke (%s) produced no readiness line: rc=%r stderr=%r'
                             % (mode, proc.poll(), bounded_drain(err, 1.0)[-2000:]))
        ready = protocol_json(ready_line, 'witness smoke readiness')
        require(ready.get('ready') is True and ready.get('pid') == proc.pid,
                'witness smoke (%s) readiness is %r' % (mode, ready))
        require(proc.stdin is not None, 'witness smoke stdin is unavailable')
        try:
            proc.stdin.write(b'G')
            proc.stdin.flush()
        except OSError as exc:
            raise ValueError('witness smoke (%s) GO delivery failed: %s: %s' % (
                mode, type(exc).__name__, exc)) from None
        result_line = out.read_line(timeout)
        if result_line.strip() == '':
            raise ValueError('witness smoke (%s) produced no result line: rc=%r stderr=%r'
                             % (mode, proc.poll(), bounded_drain(err, 1.0)[-2000:]))
        result = protocol_json(result_line, 'witness smoke result')
        require(result.get('pid') == proc.pid, 'witness smoke (%s) PID substitution' % mode)
        err_text = bounded_drain(err, 5.0)
        out_text = bounded_drain(out, 2.0)
        rc = proc.wait(timeout=timeout)
        return {'mode': mode, 'argv': argv, 'ready': ready, 'result': result,
                'rc': rc, 'stdout': out_text, 'stderr': err_text}
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        for handle in (proc.stdin, proc.stdout, proc.stderr):
            try:
                handle.close()
            except (OSError, AttributeError):
                pass


def owned_install_attest(capability):
    """Attest the same pinned bytes installed by this module's own prctl call.

    The child installs the bytes before exec, so the attested task is the one
    that runs afterwards; the kernel state is read before the dump request.
    """
    pinned = seccomp.program_bytes()
    pid = os.fork()
    if pid == 0:  # pragma: no cover - child path, verified through the parent
        try:
            seccomp.install(pinned)
            os.execv('/usr/bin/sleep', ['/usr/bin/sleep', '30'])
        finally:
            os._exit(70)
    try:
        attestation = seccomp.attest(pid, pinned)
    finally:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        os.waitpid(pid, 0)
    require(attestation['capability_sha256'] == capability['capability_sha256'],
            'owned attestation used another dump-capability measurement')
    return attestation


def setpriv_attest(capability):
    holder = subprocess.Popen([SETPRIV, '--seccomp-filter', seccomp.rule()['install_path'],
                               '--no-new-privs', '--', '/usr/bin/sleep', '30'])
    try:
        require(holder.pid > 0, 'setpriv holder missing')
        attestation = seccomp.attest(holder.pid, seccomp.program_bytes())
    finally:
        holder.kill()
        holder.wait(timeout=10)
    require(attestation['capability_sha256'] == capability['capability_sha256'],
            'setpriv attestation used another dump-capability measurement')
    return attestation


def journal_since(epoch, pid):
    """Read this runuser pid's journal lines after a wall-clock instant."""
    proc = subprocess.run([JOURNALCTL, '--no-pager', '-q', '--output=cat',
                           '--since', '@%d' % int(epoch), '_PID=%d' % pid],
                          capture_output=True, text=True, timeout=30, check=False,
                          env={'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'LANG': 'C'})
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def run_captured(argv, timeout=30):
    """Run one argv without a shell and retain the real child pid.

    ``subprocess.run`` returns a CompletedProcess without ``pid``; the caller
    needs the task id whose journal record proves the PAM failure, so the child
    is started with Popen, drained with the same bounded timeout and explicitly
    reaped here.
    """
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, close_fds=True)
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        raise
    require(proc.pid > 1, 'captured child pid is not a real task id: %r' % proc.pid)
    require(proc.returncode is not None, 'captured child was not reaped')
    return proc.pid, proc.returncode, stdout, stderr


def pam_runuser_regression():
    """The measured PR #500 blocker: a PAM credential drop cannot run under the filter.

    libpam's pam_audit.c opens an AF_NETLINK NETLINK_AUDIT socket in
    ``audit_open()`` when it writes the setcred record. The pinned filter denies
    every AF_NETLINK create with EPERM, so ``pam_setcred`` returns PAM_SYSTEM_ERR
    and runuser prints exactly the measured message. The production chain must
    therefore never put PAM inside the filtered process; setpriv drops uid, gid
    and supplementary groups itself after installing the filter.
    """
    argv = [SETPRIV, '--seccomp-filter', seccomp.rule()['install_path'], '--no-new-privs', '--',
            RUNUSER, '--user', 'www-data', '--group', 'www-data', '--', '/usr/bin/true']
    started = time.time()
    pid, rc, _, stderr = run_captured(argv)
    require(rc != 0,
             'runuser under the pinned filter unexpectedly succeeded; the measured PAM '
             'audit_open blocker no longer holds on this image')
    require('failed to establish user credentials: System error' in stderr,
            'runuser under the pinned filter failed for another reason: %r'
            % stderr[-2000:])
    deadline = time.monotonic() + 5.0
    while True:
        lines = journal_since(started - 1, pid)
        matching = [line for line in lines
                    if 'PAM audit_open() failed: Operation not permitted' in line]
        if matching or time.monotonic() >= deadline:
            break
        time.sleep(0.1)
    require(matching, 'no journal record proves PAM audit_open() was refused with EPERM: %r'
            % lines[-10:])
    return {'argv': argv, 'pid': pid, 'rc': rc, 'stderr': stderr[-2000:],
            'journal': matching[-3:]}


def guard_witness(workdir):
    """The pinned program's own kill branches, with unfiltered controls.

    A kill is only observable by the parent, so the probe cannot report it. The
    control proves the syscall path is reachable without the filter, and the
    filtered child must die by SIGSYS at that point.
    """
    require(GUARD_SOURCE.is_file() and not GUARD_SOURCE.is_symlink(),
            'seccomp guard probe source missing')
    require(Path(workdir).is_dir(), 'seccomp guard work directory missing')
    binary = Path(workdir) / 'seccomp-guard-probe'
    require(not binary.exists(), 'seccomp guard probe already exists')
    subprocess.run(['cc', '-O2', '-Wall', '-Wextra', '-Werror', '-static',
                    str(GUARD_SOURCE), '-o', str(binary)], check=True, capture_output=True,
                   timeout=120)
    os.chmod(binary, 0o700)
    pinned = seccomp.program_bytes()

    def run(mode, filtered):
        pid = os.fork()
        if pid == 0:  # pragma: no cover - child path, verdict is the wait status
            try:
                if filtered:
                    seccomp.install(pinned)
                # The probe's own output is not evidence; keep the step log JSON.
                null = os.open(os.devnull, os.O_RDWR)
                os.dup2(null, 1)
                os.dup2(null, 2)
                os.execv(str(binary), [str(binary), mode])
            finally:
                os._exit(70)
        _, status_now = os.waitpid(pid, 0)
        if os.WIFSIGNALED(status_now):
            return {'signal': os.WTERMSIG(status_now)}
        require(os.WIFEXITED(status_now), 'guard probe gave an unreadable wait status')
        return {'exit': os.WEXITSTATUS(status_now)}

    points = {'probe_sha256': sha(binary), 'source': GUARD_SOURCE.name,
              'filter_sha256': seccomp.rule()['filter_sha256'], 'modes': {}}
    for mode in GUARD_MODES:
        control = run(mode, False)
        filtered = run(mode, True)
        require('signal' not in control,
                'guard control %s was killed without the filter: %r' % (mode, control))
        points['modes'][mode] = {'control': control, 'filtered': filtered}
    require(points['modes']['netlink']['filtered'].get('exit') == 3,
            'pinned filter did not refuse AF_NETLINK in the guard probe')
    require(points['modes']['unix']['filtered'].get('exit') == 0,
            'pinned filter refused AF_UNIX in the guard probe')
    for mode in ('i386', 'x32'):
        require(points['modes'][mode]['filtered'].get('signal') == signal.SIGSYS,
                'pinned %s guard branch is not live: %r' % (mode, points['modes'][mode]))
    return points


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    require(os.geteuid() == 0, 'seccomp chain test requires root inside the disposable VM')
    rule = seccomp.rule()
    spec = witness_spec()
    installed = Path(rule['install_path'])
    require(installed.is_file() and not installed.is_symlink(), 'installed seccomp filter missing')
    require(sha(installed) == rule['filter_sha256'], 'installed seccomp filter differs from the pin')
    for exe in (SETPRIV, RUNUSER, AA_EXEC, PHP, JOURNALCTL):
        require(Path(exe).is_file(), 'production chain executable missing: ' + exe)
    pinned = seccomp.program_bytes()
    literal = chain(rule['profiles'][0], True, 'netlink')
    require(RUNUSER not in literal and literal[:1] == [SETPRIV]
            and all(flag in literal for flag in (
                '--reuid', '--regid', '--init-groups', '--seccomp-filter', '--no-new-privs',
                '--bounding-set=-all', '--inh-caps=-all', '--ambient-caps=-all')),
            'production chain is not the setpriv filter+credential+capability-drop chain: %r'
            % literal)
    require(literal[-3:] == [PHP, *witness_args('netlink')],
            'production chain does not exec the reviewed path with the witness: %r' % literal)
    expected = reviewed_identity()
    # The witness is the acceptance probe, whose netlink row is AF_NETLINK=16 /
    # SOCK_RAW. The kernel value is re-measured before any argv is built.
    require(socket.AF_NETLINK == spec['netlink_domain'],
            'kernel AF_NETLINK is %r, not the pinned %d' % (
                socket.AF_NETLINK, spec['netlink_domain']))
    require(witness_args('netlink') == ('/0', 'net:16:3:0') and
            witness_args('unix') == ('/0', 'net:1:1:0'),
            'witness netlink/unix argv changed: %r' % (spec['argv'],))
    require(AUDIT_FIXTURE.startswith('/etc/shadow'),
            'audit fixture is not covered by the pinned /etc/shadow* deny: ' + AUDIT_FIXTURE)
    require(spec['mount_path'] == PHP, 'witness mount path is not the reviewed executable')
    require(witness_args('shadow') == (AUDIT_FIXTURE, 'r'),
            'witness shadow argv is not the reviewed fixture read')
    fixture = Path(AUDIT_FIXTURE)
    require(fixture.is_file() and not fixture.is_symlink(),
            'reviewed shadow fixture missing: ' + AUDIT_FIXTURE)
    fixture_mode = fixture.stat()
    require(fixture_mode.st_uid == 0 and fixture_mode.st_gid == 0
            and fixture_mode.st_mode & 0o004 and not fixture_mode.st_mode & 0o022,
            'shadow fixture is not a root-owned, world-readable, unwritable file: %o'
            % fixture_mode.st_mode)
    host_php = sha(PHP)
    require(len(host_php) == 64, 'reviewed executable digest is unavailable')
    points = {'filter': {'install_path': str(installed), 'sha256': rule['filter_sha256'],
                         'instructions': len(pinned) // 8},
              'reviewed_identity': expected,
              'witness_contract': spec,
              'witness': {'audit_fixture': AUDIT_FIXTURE,
                          'fixture_mode': '%o' % fixture_mode.st_mode,
                          'netlink_domain': spec['netlink_domain']},
              'reviewed_executable': {'path': PHP, 'host_sha256': host_php}}
    log('witness_contract', source=spec['source'], source_sha256=spec['source_sha256'],
        mount_path=spec['mount_path'], netlink=witness_args('netlink'),
        unix=witness_args('unix'), shadow=witness_args('shadow'))

    # 0. Measured dump capability of this kernel; decides the evidence model.
    stage('dump_capability')
    capability = seccomp.dump_capability()
    require(capability['filter_sha256'] == rule['filter_sha256'],
            'capability probe measured another filter')
    points['dump_capability'] = capability
    log('seccomp_dump_capability', available=capability['available'],
        cause=capability['cause'], errno=capability['errno'])

    # 0b. Compile the pinned witness. Nothing else is ever exec'd in place of PHP.
    stage('witness_build')
    require(not WITNESS_DIR.exists(), 'stale witness directory: ' + str(WITNESS_DIR))
    WITNESS_DIR.mkdir(mode=0o755)
    witness = prepare_witness(WITNESS_DIR)
    require(witness['source_sha256'] == spec['source_sha256'],
            'compiled witness source digest differs from the contract')
    require(witness['binary_sha256'] != host_php,
            'witness bytes equal the reviewed PHP executable')
    points['witness'].update({key: witness[key] for key in (
        'binary', 'binary_sha256', 'source', 'source_sha256', 'compile_argv', 'static')})
    log('witness_built', source=witness['source'], source_sha256=witness['source_sha256'],
        binary_sha256=witness['binary_sha256'], static=witness['static'])

    # 1a. The owned installer loads exactly the pinned bytes into a task we exec.
    stage('owned_install_attestation')
    owned = owned_install_attest(capability)
    points['owned_install_attestation'] = owned
    # 1b. The literal production installer (setpriv) does the same.
    stage('setpriv_attestation')
    points['setpriv_attestation'] = setpriv_attest(capability)

    # 1c. Measured blocker: PAM's setcred audit socket cannot exist under the pin.
    # The production chain therefore drops credentials in the same setpriv call.
    stage('pam_runuser_blocker')
    points['pam_runuser_blocker'] = pam_runuser_regression()

    # 2. Literal production chain, real socket(AF_NETLINK) witness: EPERM.
    before = audit_offset()
    profile_chain = run_chain('filtered_profile_chain', rule['profiles'][0], True,
                              'netlink', capability, expected, witness)
    points['filtered_profile_chain'] = profile_chain
    points['setpriv_credential_drop_reaches_the_exact_uid_gid_groups'] = {
        'handshake': profile_chain['credentials'],
        'stopped': profile_chain['stopped_credentials'],
        'reviewed': expected,
    }
    points['setpriv_credential_drop_zeroes_every_capability_set'] = {
        'handshake': profile_chain['credentials']['caps'],
        'stopped': (None if profile_chain['stopped_credentials'] is None
                    else profile_chain['stopped_credentials']['caps']),
        'sets': expected['capability_sets'],
    }
    require(profile_chain['label'] is not None and
            enforce_label(profile_chain['label'], rule['profiles'][0]),
            'chain did not reach the exact enforce profile: %r' % profile_chain['label'])
    require(profile_chain['status']['seccomp'] == 2 and
            profile_chain['status']['seccomp_filters'] == 1 and
            profile_chain['status']['no_new_privs'] == 1,
            'chain lacks seccomp filter/no_new_privs: %r' % profile_chain['status'])
    require(profile_chain['result']['errno'] == errno.EPERM,
            'witness did not get EPERM from socket(AF_NETLINK): %r' % profile_chain['result'])
    points['executable_binding'] = check_executable_binding(profile_chain, witness)

    # 2b. The same confined witness reads the DAC-reachable fixture: only the
    # profile can refuse it, and the refusal must be audited for this pid.
    shadow_before = audit_offset()
    shadow_chain = run_chain('filtered_profile_audit_control', rule['profiles'][0], True,
                             'shadow', capability, expected, witness)
    points['filtered_profile_audit_control'] = shadow_chain
    check_executable_binding(shadow_chain, witness)
    require(enforce_label(shadow_chain['label'], rule['profiles'][0]),
            'audit control lost the exact profile: %r' % shadow_chain['label'])
    require(shadow_chain['result']['errno'] == errno.EACCES,
            'witness AppArmor shadow-fixture control did not fail with EACCES: %r'
            % shadow_chain['result'])
    _, shadow = wait_audit(shadow_before, shadow_chain['pid'],
                           rule['profiles'][0], AUDIT_FIXTURE)
    points['apparmor_positive_control'] = {
        'name': AUDIT_FIXTURE, 'records': shadow, 'count': len(shadow),
        'pid': shadow_chain['pid'], 'errno': shadow_chain['result']['errno'],
        'dac': 'root-owned world-readable fixture; only the pinned profile deny can refuse it',
    }
    require(shadow, 'no AppArmor record for the denied shadow-fixture read; audit channel unproven')
    # The netlink pid produced no AppArmor record in the whole window that also
    # produced the positive record above.
    text = audit_since(before)
    netlink = netlink_records(text, profile_chain['pid'])
    points['seccomp_audit_absence'] = {'records': netlink, 'count': len(netlink)}
    require(not netlink, 'AppArmor produced a netlink record for a seccomp-denied call')

    # 3. Same chain without the filter: AppArmor permits creation (distinction proof).
    unfiltered = run_chain('unfiltered_profile_chain', rule['profiles'][0], False,
                           'netlink', capability, expected, witness)
    points['unfiltered_profile_chain'] = unfiltered
    check_executable_binding(unfiltered, witness)
    require(enforce_label(unfiltered['label'], rule['profiles'][0]),
            'unfiltered control lost the exact profile')
    require(unfiltered['result']['errno'] == 0,
            'unfiltered profile control was denied; seccomp/AppArmor distinction unproven: %r'
            % unfiltered['result'])

    # 4. Filter without AppArmor: EPERM for netlink, AF_UNIX still allowed.
    unconfined = run_chain('filtered_unconfined_chain', None, True,
                           'netlink', capability, expected, witness)
    unconfined_unix = run_chain('filtered_unconfined_unix_chain', None, True,
                                'unix', capability, expected, witness)
    points['filtered_unconfined_chain'] = unconfined
    points['filtered_unconfined_unix_chain'] = unconfined_unix
    for control in (unconfined, unconfined_unix):
        check_executable_binding(control, witness)
        require(control['label'] == 'unconfined',
                'unconfined control is confined: %r' % control['label'])
        require(control['status']['seccomp'] == 2 and
                control['status']['seccomp_filters'] == 1,
                'unconfined filtered control lacks the filter')
    require(unconfined['result']['errno'] == errno.EPERM and
            unconfined_unix['result']['errno'] == 0,
            'filter is not selective for AF_NETLINK: %r / %r' % (
                unconfined['result'], unconfined_unix['result']))

    # 5. The pinned program's own guard branches, with unfiltered controls.
    stage('guard_witness')
    guard_dir = Path('/run/wpcg-seccomp-guard')
    guard_dir.mkdir(mode=0o700)
    points['guard_witness'] = guard_witness(guard_dir)

    # 6. The confined dump bound: a refusal is recorded, never converted into a pass.
    stage('evidence_model')
    points['confined_dump_bound'] = profile_chain['filter_dump_error']
    if profile_chain['loaded_sha256'] is not None:
        require(profile_chain['loaded_sha256'] == rule['filter_sha256'],
                'confined dump succeeded but differs from the pin')

    # The private bind must have left the reviewed host executable untouched.
    after_php = sha(PHP)
    require(after_php == host_php,
            'the chain changed the host /usr/bin/php8.5 bytes: %s -> %s' % (host_php, after_php))
    points['reviewed_executable']['host_sha256_after'] = after_php
    points['reviewed_executable']['host_unchanged'] = True
    points['reviewed_executable']['witness_sha256'] = witness['binary_sha256']
    points['reviewed_executable']['private_mount_namespace'] = True

    # The explicit model this evidence supports, restated for the reader.
    mode = seccomp.ASSURANCE_BYTES if capability['available'] else seccomp.ASSURANCE_BEHAVIOUR
    points['evidence_model'] = {
        'mode': mode,
        'dump_available': capability['available'],
        'dump_cause': capability['cause'],
        'dump_errno': capability['errno'],
        'limit': (None if capability['available'] else
                  'PTRACE_SECCOMP_GET_FILTER is not implemented by this kernel; the loaded bytes '
                  'were not read. The evidence is the pinned bytes installed by owned code and by '
                  'setpriv, the kernel-reported filter state before the request, the measured '
                  'EPERM/allow behaviour of the pinned static witness, the live i386/x32 kill '
                  'guards and the absence of an AppArmor record.'),
    }
    if capability['available'] is False:
        require(owned['bytes_verified'] is False and
                owned['dump_cause'] == capability['cause'],
                'verdict contradicts the measured dump capability')
    else:
        require(owned['bytes_verified'] is True and
                owned['loaded_sha256'] == rule['filter_sha256'],
                'kernel can dump but the owned install was not measured')

    # A VM local test marker only; this is not a composite result or admission.
    points['result'] = 'SECCOMP_CHAIN_LIVE_TEST_ONLY'
    args.output.write_text(json.dumps(points, indent=2, sort_keys=True) + '\n')
    log('seccomp_chain_ok', output=str(args.output),
        model=points['evidence_model']['mode'], dump_available=capability['available'])
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        fields = {'error': type(exc).__name__, 'reason': str(exc), 'stage': STAGE['name']}
        if isinstance(exc, ChainFailure):
            fields.update(exc.diagnostic)
            fields['reason'] = exc.reason
        log('seccomp_chain_failed', **fields)
        sys.exit(1)
