"""Pinned x86_64 seccomp AF_NETLINK denial (1.0.32).

The filter is the classic-BPF program built from `seccomp/netlink-deny-x86_64.c`
and stored byte for byte in `seccomp/netlink-deny-x86_64.bpf`. The contract pins
its SHA256, the exact three CLI profiles, the expected errno and the required
attestations. Nothing here may be supplied by a caller.

Attestation model (both modes are measured, never asserted):

  * `ptrace_get_filter` -- the primary assurance: PTRACE_SECCOMP_GET_FILTER
    returns the classic-BPF program the kernel holds for the task, which must
    equal the pinned bytes.
  * `owned_install_and_measured_behaviour` -- the explicit fallback for a kernel
    that does not implement PTRACE_SECCOMP_GET_FILTER. The pinned bytes are
    installed by this module's own `install()` (prctl) in the task under test or
    in an owned probe child, and the kernel-reported filter state plus the
    filter's observable effect (EPERM for AF_NETLINK create, other families
    allowed) and the absence of an AppArmor record are the evidence. The limits
    of that model are documented in README.md; it never claims to have read the
    loaded bytes.

A refused dump is classified, never converted into a pass: EINVAL with
`Seccomp: 2`/one filter measured *before* the request means the kernel lacks the
request (CONFIG_CHECKPOINT_RESTORE); EINVAL with no filter is a hard failure of
our own installation. Every other errno is fatal.
"""
from __future__ import annotations

import contextlib
import ctypes
import errno as _errno
import gzip
import hashlib
import os
from pathlib import Path
import re
import select
import time

from composite import HERE, digest, read_json, require, sha

PACKAGE = HERE.parent
SOURCE = 'seccomp/netlink-deny-x86_64.c'
BINARY = 'seccomp/netlink-deny-x86_64.bpf'

# UAPI constants; the C source static-asserts the same values.
AUDIT_ARCH_X86_64 = 0xC000003E
AUDIT_ARCH_I386 = 0x40000003
X32_SYSCALL_BIT = 0x40000000

BPF_LD = 0x00
BPF_W = 0x00
BPF_ABS = 0x20
BPF_JMP = 0x05
BPF_JEQ = 0x10
BPF_JGE = 0x30
BPF_K = 0x00
BPF_RET = 0x06

SECCOMP_RET_KILL_PROCESS = 0x80000000
SECCOMP_RET_ERRNO = 0x00050000
SECCOMP_RET_ALLOW = 0x7FFF0000
SECCOMP_RET_ACTION_FULL = 0xFFFF0000

PR_SET_NO_NEW_PRIVS = 38
PR_SET_SECCOMP = 22
SECCOMP_MODE_FILTER = 2

PTRACE_SEIZE = 0x4206
PTRACE_INTERRUPT = 0x4207
PTRACE_DETACH = 17
PTRACE_SECCOMP_GET_FILTER = 0x420C

PROFILE_BUILD = 'wpcaregrid-php-cli-production-build'
PROFILE_DEPLOY = 'wpcaregrid-php-cli-production-deploy'
PROFILE_PHASE2B = 'wpcaregrid-php-cli-production-phase2b'

DUMP = 'ptrace_get_filter'
DUMP_UNAVAILABLE = 'ptrace_get_filter_unavailable'
ASSURANCE_BYTES = 'kernel_loaded_bytes'
ASSURANCE_BEHAVIOUR = 'owned_install_and_measured_behaviour'
CAUSE_CHECKPOINT_RESTORE = 'CONFIG_CHECKPOINT_RESTORE_not_enabled'
CAUSE_REQUEST_ABSENT = 'ptrace_request_not_implemented'


def rule():
    doc = read_json(PACKAGE / 'contract.json').get('seccomp_netlink_denial')
    require(isinstance(doc, dict), 'missing seccomp Netlink contract')
    require(isinstance(doc.get('owner_decision'), str) and doc['owner_decision'],
            'seccomp Netlink contract without Owner decision')
    require(doc.get('mechanism') == 'seccomp' and doc.get('arch') == 'x86_64' and
            doc.get('filter_source') == SOURCE and doc.get('filter_file') == BINARY,
            'seccomp filter identity changed')
    require(doc.get('syscall') == 'socket' and doc.get('family') == 'AF_NETLINK' and
            doc.get('action') == 'create' and doc.get('errno') == 'EPERM',
            'seccomp claim changed')
    require(doc.get('profiles') == [PROFILE_BUILD, PROFILE_DEPLOY, PROFILE_PHASE2B],
            'seccomp profile scope changed')
    require(re.fullmatch('[a-f0-9]{64}', doc.get('filter_sha256') or '') is not None,
            'seccomp filter pin missing')
    require(doc.get('filter_instructions') == 11, 'seccomp instruction count changed')
    require(re.fullmatch('/[A-Za-z0-9_./-]+', doc.get('install_path') or '') is not None and
            doc['install_path'].endswith('.bpf'), 'seccomp install path invalid')
    attestation = doc.get('attestation')
    require(isinstance(attestation, dict), 'seccomp contract lacks an attestation model')
    require(attestation.get('primary') == DUMP, 'seccomp primary attestation changed')
    require(attestation.get('fallback') == ASSURANCE_BEHAVIOUR,
            'seccomp fallback attestation changed')
    require(attestation.get('fallback_requires_filter_state') ==
            {'seccomp': SECCOMP_MODE_FILTER, 'seccomp_filters': 1, 'no_new_privs': 1},
            'seccomp fallback filter state changed')
    require(attestation.get('fallback_cause_errno') == _errno.EINVAL,
            'seccomp fallback errno changed')
    require(isinstance(attestation.get('fallback_limit'), str) and
            attestation['fallback_limit'], 'seccomp fallback limit is undocumented')
    identity = doc.get('credential_identity')
    require(isinstance(identity, dict) and identity.get('user') == 'www-data' and
            identity.get('group') == 'www-data' and identity.get('uid') == 33 and
            identity.get('gid') == 33, 'seccomp credential identity changed')
    require(identity.get('uid_gid_fields') == ['real', 'effective', 'saved', 'fs'],
            'seccomp credential uid/gid fields changed')
    require(identity.get('supplementary_groups') == [33],
            'seccomp supplementary group pin changed')
    require(identity.get('capability_sets') == ['CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb'],
            'seccomp capability set pin changed')
    require(identity.get('zero_capabilities') is True and identity.get('no_new_privs') == 1,
            'seccomp capability/no_new_privs claim changed')
    util_linux = doc.get('util_linux')
    require(isinstance(util_linux, dict) and util_linux.get('package') == 'util-linux' and
            util_linux.get('pinned_series') == '2.41.3-3ubuntu2' and
            util_linux.get('package_source') == 'ubuntu-signed-archive-bundle-v1',
            'seccomp setpriv util-linux pin changed')
    # The installed util-linux is recorded in the signed-archive bundle manifest
    # and checked by vm-provision.py against this series. The exact patch level is
    # evidence, not a hidden pin: 2.41.3-3ubuntu2.2 from the pinned cloud image and
    # 2.41.3-3ubuntu2.4 from the current archive both carry the reviewed setpriv
    # option grammar, and the provisioner verifies --help before any chain runs.
    require(util_linux.get('setpriv_options') == [
        '--seccomp-filter', '--no-new-privs', '--bounding-set', '--inh-caps',
        '--ambient-caps', '--reuid', '--regid', '--init-groups'],
        'seccomp setpriv option pin changed')
    require(isinstance(util_linux.get('capability_syntax'), str) and
            util_linux['capability_syntax'].startswith('--bounding-set=-all --inh-caps=-all '
                                                       '--ambient-caps=-all'),
            'seccomp capability syntax is undocumented')
    witness = doc.get('witness')
    require(isinstance(witness, dict), 'seccomp contract lacks the syscall witness')
    require(witness.get('source') == 'acceptance/probe.c' and
            re.fullmatch('[a-f0-9]{64}', witness.get('source_sha256') or '') is not None,
            'seccomp witness source pin changed')
    require(sha(PACKAGE / witness['source']) == witness['source_sha256'],
            'seccomp witness source differs from its contract digest')
    require(witness.get('mount_path') == '/usr/bin/php8.5' and
            witness.get('netlink_domain') == 16 and
            witness.get('private_mount_namespace') is True,
            'seccomp witness chain binding changed')
    require(witness.get('compile') == ['cc', '-O2', '-Wall', '-Wextra', '-Werror', '-static'],
            'seccomp witness compile flags changed')
    require(witness.get('argv') == {
        'netlink': ['/0', 'net:16:3:0'],
        'unix': ['/0', 'net:1:1:0'],
        'shadow': ['/etc/shadow-wpcg-fixture', 'r'],
    }, 'seccomp witness argv changed')
    return doc


def witness():
    """The pinned static syscall witness and its reviewed chain binding."""
    return rule()['witness']


def credential_identity():
    """The reviewed post-exec identity every literal credential drop must reach."""
    return rule()['credential_identity']


def profiles():
    return set(rule()['profiles'])


def expected_errno():
    return _errno.EPERM


def program_bytes():
    """The pinned raw `struct sock_filter[]` image; fail closed on any drift."""
    doc = rule()
    path = PACKAGE / doc['filter_file']
    require(path.is_file() and not path.is_symlink(), 'pinned seccomp filter missing')
    data = path.read_bytes()
    require(sha(path) == doc['filter_sha256'], 'pinned seccomp filter bytes changed')
    require(len(data) == doc['filter_instructions'] * 8, 'pinned seccomp filter size changed')
    return data


def applies(spec):
    """True only for the one row shape the contract names: AF_NETLINK create deny."""
    return (spec.get('expect') == 'deny' and spec.get('family') == 'AF_NETLINK' and
            spec.get('type') == 'SOCK_RAW' and spec.get('action') == 'create')


def decode(data):
    require(len(data) % 8 == 0 and len(data) > 0, 'invalid seccomp program size')
    out = []
    for at in range(0, len(data), 8):
        code, jt, jf, k = int.from_bytes(data[at:at + 2], 'little'), data[at + 2], data[at + 3], \
            int.from_bytes(data[at + 4:at + 8], 'little')
        out.append({'at': at // 8, 'code': code, 'jt': jt, 'jf': jf, 'k': k})
    return out


def _action(k):
    """Semantic view of one RET value; comparison only, never a proof by itself."""
    action = k & SECCOMP_RET_ACTION_FULL
    if action == SECCOMP_RET_ALLOW:
        return {'action': 'allow'}
    if action == SECCOMP_RET_KILL_PROCESS:
        return {'action': 'kill_process'}
    if action == SECCOMP_RET_ERRNO:
        return {'action': 'errno', 'errno': k & 0xFFFF}
    return {'action': 'other', 'k': k}


def simulate(data, arch, nr, args0):
    """Deterministic interpreter for the emitted instruction subset.

    This is a source/semantic cross-check used by offline tests. It is never live
    enforcement evidence: the real kernel test and the collector execute the
    pinned bytes themselves.
    """
    fields = {4: arch, 0: nr, 16: args0}
    pc = 0
    for _ in range(64):
        require(0 <= pc < len(data) // 8, 'seccomp program fell off the end')
        insn = decode(data)[pc]
        code = insn['code']
        if code == (BPF_LD | BPF_W | BPF_ABS):
            require(insn['k'] in fields, 'unsupported seccomp load')
            accumulator = fields[insn['k']]
            pc += 1
        elif code == (BPF_JMP | BPF_JEQ | BPF_K):
            pc += 1 + (insn['jt'] if accumulator == insn['k'] else insn['jf'])
        elif code == (BPF_JMP | BPF_JGE | BPF_K):
            pc += 1 + (insn['jt'] if accumulator >= insn['k'] else insn['jf'])
        elif code == (BPF_RET | BPF_K):
            return _action(insn['k'])
        else:
            require(False, 'unsupported seccomp instruction: %#x' % code)
    require(False, 'seccomp program did not terminate')


def status(pid):
    """Kernel-reported filter state. Read-only; never sufficient on its own."""
    fields = {}
    for line in (Path('/proc') / str(pid) / 'status').read_text().splitlines():
        key, _, value = line.partition(':')
        fields[key] = value.strip()
    return {'seccomp': int(fields.get('Seccomp', '-1')),
            'seccomp_filters': int(fields.get('Seccomp_filters', '-1')),
            'no_new_privs': int(fields.get('NoNewPrivs', '-1'))}


_libc = ctypes.CDLL(None, use_errno=True)


class _SockFilter(ctypes.Structure):
    _fields_ = [('code', ctypes.c_uint16), ('jt', ctypes.c_uint8),
                ('jf', ctypes.c_uint8), ('k', ctypes.c_uint32)]


class _SockFprog(ctypes.Structure):
    _fields_ = [('len', ctypes.c_ushort), ('filter', ctypes.POINTER(_SockFilter))]


class DumpUnavailable(Exception):
    """PTRACE_SECCOMP_GET_FILTER answered EINVAL; the cause is classified by the caller."""

    def __init__(self, errno_value):
        super().__init__('PTRACE_SECCOMP_GET_FILTER failed errno=%d' % errno_value)
        self.errno = errno_value


def reset_capability():
    """Forget the measured dump capability (tests and a new kernel boot)."""
    global _capability
    _capability = None


def install(data):
    """Load the pinned filter into the current task.

    no_new_privs must already be set (the production chain uses setpriv with
    --no-new-privs, and the collector's launcher sets it before this call).
    """
    require(len(data) % 8 == 0 and len(data) > 0, 'invalid seccomp program')
    require(_libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) == 0, 'no_new_privs failed')
    count = len(data) // 8
    array = (_SockFilter * count).from_buffer_copy(data)
    program = _SockFprog(count, array)
    require(_libc.prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, ctypes.byref(program), 0, 0) == 0,
            'seccomp filter load failed errno=' + str(ctypes.get_errno()))


@contextlib.contextmanager
def _stopped(pid):
    """Seize, interrupt and reap one stop, detach afterwards.

    PTRACE_SECCOMP_GET_FILTER requires the tracee to be attached AND stopped
    (generic ptrace check). Attaching reparents the tracee to the tracer for
    wait purposes, so this also works for a non-child descendant.
    """
    _libc.ptrace.restype = ctypes.c_long
    _libc.ptrace.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
    if _libc.ptrace(PTRACE_SEIZE, pid, None, None) != 0:
        raise OSError(ctypes.get_errno(), 'PTRACE_SEIZE refused')
    try:
        if _libc.ptrace(PTRACE_INTERRUPT, pid, None, None) != 0:
            raise OSError(ctypes.get_errno(), 'PTRACE_INTERRUPT refused')
        stopped, status_ = os.waitpid(pid, os.WUNTRACED)
        require(stopped == pid and os.WIFSTOPPED(status_), 'ptrace stop not observed')
        yield
    finally:
        _libc.ptrace(PTRACE_DETACH, pid, None, None)


def _filter_bytes(pid):
    """One PTRACE_SECCOMP_GET_FILTER request against an already stopped task."""
    buffer = ctypes.create_string_buffer(1 << 16)
    size = _libc.ptrace(PTRACE_SECCOMP_GET_FILTER, pid, None, ctypes.byref(buffer))
    if size < 0:
        if ctypes.get_errno() == _errno.EINVAL:
            raise DumpUnavailable(_errno.EINVAL)
        require(False, 'PTRACE_SECCOMP_GET_FILTER failed errno=' + str(ctypes.get_errno()))
    require(size > 0, 'PTRACE_SECCOMP_GET_FILTER returned no instructions')
    # PTRACE_SECCOMP_GET_FILTER returns an instruction count, not bytes.
    require(size * 8 <= len(buffer), 'seccomp filter exceeds dump buffer')
    return bytes(buffer.raw[:size * 8])


def dump(pid):
    """Dump the loaded classic-BPF program from a stopped task via ptrace.

    Raises OSError when ptrace itself refuses to attach (a confined task) and
    DumpUnavailable when the request answers EINVAL; the meaning of EINVAL is
    only decided by `attest()`, which measures the filter state first.
    """
    with _stopped(pid):
        return _filter_bytes(pid)


@contextlib.contextmanager
def stopped(pid):
    """Hold one task stopped while the caller reads /proc and the loaded filter.

    The caller must issue no second attach inside the window: `_filter_bytes()`
    is the request shape for an already stopped task.
    """
    with _stopped(pid):
        yield


def loaded_filter_bytes(pid):
    """Read the loaded program from a task the caller already holds stopped."""
    return _filter_bytes(pid)


def kernel_config(key='CONFIG_CHECKPOINT_RESTORE'):
    """Read the running kernel's config value when the guest ships it.

    Corroborating evidence only: classification is driven by the measured
    filter state and the request errno, never by this file.
    """
    release = os.uname().release
    for path in (Path('/boot/config-' + release), Path('/proc/config.gz')):
        try:
            if path.suffix == '.gz':
                text = gzip.decompress(path.read_bytes()).decode('utf-8', 'replace')
            else:
                text = path.read_text(errors='replace')
        except OSError:
            continue
        for line in text.splitlines():
            if line.startswith(key + '='):
                return {'path': str(path), 'key': key, 'value': line.split('=', 1)[1].strip()}
    return {'path': None, 'key': key, 'value': None}


# The exact fields the capability digest covers. `loaded_sha256` is deliberately
# outside this set: the kernel-dumped bytes are pinned independently, and the
# field does not exist on the measured fallback. The producer seals with this
# projection and the verifier re-opens it, so the two sides cannot drift into a
# hand-built digest over a different key set.
CAPABILITY_FIELDS = ('filter_sha256', 'instructions', 'available', 'errno', 'cause',
                     'before_request', 'kernel_release', 'kernel_config', 'config_conflict')


def capability_document(filter_sha256, instructions, available, errno_value, cause, before,
                        config=None, conflict=False):
    """The measured material, exactly the fields the digest binds."""
    return {'filter_sha256': filter_sha256, 'instructions': instructions, 'available': available,
            'errno': errno_value, 'cause': cause, 'before_request': before,
            'kernel_release': os.uname().release,
            'kernel_config': kernel_config() if config is None else config,
            'config_conflict': conflict}


def seal_capability(material, loaded_sha256=None):
    """Seal measured material the one way the verifier reopens it.

    The digest covers CAPABILITY_FIELDS only. The optional dumped bytes are
    attached next to the seal, never inside it, because the fallback shape has
    no such field and the bytes are checked against the pin separately.
    """
    require(isinstance(material, dict) and set(material) == set(CAPABILITY_FIELDS),
            'seccomp capability material shape changed')
    witness = dict(material, capability_sha256=digest(material))
    if material['available'] is True:
        witness['loaded_sha256'] = loaded_sha256
    else:
        require(loaded_sha256 is None,
                'seccomp capability fallback cannot carry loaded bytes')
    return witness


def capability_material(witness):
    """Project a sealed witness onto the exact producer digest material.

    Missing fields are a hard failure; extra fields are judged by the verifier's
    exact shape check. This is the only projection either side may use.
    """
    require(isinstance(witness, dict), 'seccomp dump capability witness missing')
    missing = [name for name in CAPABILITY_FIELDS if name not in witness]
    require(not missing, 'seccomp dump capability missing fields: ' + ', '.join(missing))
    return {name: witness[name] for name in CAPABILITY_FIELDS}


_capability = None


def _classify_unavailable(before, config):
    """Measured meaning of EINVAL, with the kernel config as corroboration only.

    The request is decided by what was measured on the task, not by a config
    file: a kernel may be booted without the build its /boot/config describes.
    ``CONFIG_CHECKPOINT_RESTORE=n`` names the cause directly; an enabled config
    that still refuses is recorded as an explicit conflict instead of being
    hidden or silently accepted.
    """
    require(before.get('seccomp') == SECCOMP_MODE_FILTER and before.get('seccomp_filters') == 1,
            'EINVAL before a measured filter can only be a missing installation')
    value = config.get('value')
    if value == 'n':
        return CAUSE_CHECKPOINT_RESTORE, False
    return CAUSE_REQUEST_ABSENT, value == 'y'


def dump_capability(force=False):
    """Measure whether this kernel can reveal a loaded seccomp filter.

    The probe is an owned child: this module installs the pinned bytes into it,
    the kernel-reported state is read, and only then is the request issued. So
    EINVAL can only mean the kernel does not implement the request; a missing or
    stacked filter is reported as our own installation failure instead.
    """
    global _capability
    if _capability is not None and not force:
        return _capability
    data = program_bytes()
    doc = rule()
    ready_read, ready_write = os.pipe2(os.O_CLOEXEC)
    block_read, block_write = os.pipe2(os.O_CLOEXEC)
    pid = os.fork()
    if pid == 0:  # pragma: no cover - child path, verified through the parent
        try:
            os.close(ready_read)
            os.close(block_write)
            install(data)
            os.write(ready_write, b'F')
            os.close(ready_write)
            os.read(block_read, 1)
        finally:
            os._exit(0)
    os.close(ready_write)
    os.close(block_read)
    try:
        started = time.monotonic() + 10.0
        while True:
            if select.select([ready_read], [], [], 0.5)[0]:
                break
            require(time.monotonic() < started, 'seccomp capability probe timeout')
        require(os.read(ready_read, 1) == b'F', 'owned seccomp install failed in the probe child')
        os.close(ready_read)
        with _stopped(pid):
            before = status(pid)
            require(before['seccomp'] == SECCOMP_MODE_FILTER and before['seccomp_filters'] == 1,
                    'owned seccomp install produced mode=%s filters=%s' % (
                        before['seccomp'], before['seccomp_filters']))
            require(before['no_new_privs'] == 1, 'owned seccomp install lost no_new_privs')
            try:
                loaded = _filter_bytes(pid)
            except DumpUnavailable:
                config = kernel_config()
                cause, conflict = _classify_unavailable(before, config)
                material = capability_document(doc['filter_sha256'], doc['filter_instructions'],
                                               False, _errno.EINVAL, cause, before,
                                               config=config, conflict=conflict)
                _capability = seal_capability(material)
                return _capability
        require(loaded == data,
                'owned seccomp install loaded different bytes than the pinned filter')
        material = capability_document(doc['filter_sha256'], doc['filter_instructions'],
                                       True, None, None, before)
        _capability = seal_capability(material, hashlib.sha256(loaded).hexdigest())
        return _capability
    finally:
        try:
            os.write(block_write, b'X')
        except OSError:
            pass
        try:
            os.close(block_write)
        except OSError:
            pass
        try:
            os.kill(pid, 9)
        except ProcessLookupError:
            pass
        try:
            os.waitpid(pid, 0)
        except ChildProcessError:
            pass


def _attest_once(pid, expected, capability):
    with _stopped(pid):
        before = status(pid)
        require(before['seccomp'] == SECCOMP_MODE_FILTER,
                'tracee seccomp mode is not filter (mode=%s)' % before['seccomp'])
        require(before['seccomp_filters'] == 1,
                'unexpected stacked seccomp filters (%s)' % before['seccomp_filters'])
        require(before['no_new_privs'] == 1, 'no_new_privs missing')
        try:
            loaded = _filter_bytes(pid)
        except DumpUnavailable as exc:
            require(capability['available'] is False,
                    'kernel refused the filter dump for a filtered task although the '
                    'capability probe dumped the same program')
            require(exc.errno == capability['errno'],
                    'seccomp dump errno differs from the measured capability: %s' % exc.errno)
            return {'filter_sha256': rule()['filter_sha256'],
                    'install_sha256': hashlib.sha256(expected).hexdigest(),
                    'loaded_sha256': None, 'instructions': len(expected) // 8,
                    'mode': before['seccomp'], 'filters': before['seccomp_filters'],
                    'no_new_privs': before['no_new_privs'], 'pid': pid,
                    'dump': DUMP_UNAVAILABLE, 'bytes_verified': False,
                    'dump_errno': exc.errno, 'dump_cause': capability['cause'],
                    'assurance': ASSURANCE_BEHAVIOUR,
                    'capability_sha256': capability['capability_sha256'],
                    'state_before_request': before}
    require(loaded == expected, 'loaded seccomp filter differs from the pinned bytes')
    return {'filter_sha256': rule()['filter_sha256'],
            'install_sha256': hashlib.sha256(expected).hexdigest(),
            'loaded_sha256': hashlib.sha256(loaded).hexdigest(),
            'instructions': len(loaded) // 8, 'mode': before['seccomp'],
            'filters': before['seccomp_filters'], 'no_new_privs': before['no_new_privs'],
            'pid': pid, 'dump': DUMP, 'bytes_verified': True,
            'dump_errno': None, 'dump_cause': None, 'assurance': ASSURANCE_BYTES,
            'capability_sha256': capability['capability_sha256'],
            'state_before_request': before}


def _wait_filter_state(pid, timeout=10.0):
    """Wait until the kernel reports exactly one filtered NNP state.

    `setpriv` installs the filter only after option handling and privilege setup,
    so an immediate PTRACE_SEIZE/PTRACE_INTERRUPT stops it long before
    `seccomp_load()`: the stopped task has mode DISABLED and the kernel answers
    PTRACE_SECCOMP_GET_FILTER with EINVAL (get_nth_filter's mode check), which is
    exactly the hosted failure. The state is waited for and read without ptrace;
    a task that never reaches it, or exits first, is a hard failure.
    """
    deadline = time.monotonic() + timeout
    last = None
    while True:
        try:
            last = status(pid)
        except OSError as exc:
            if exc.errno == _errno.ENOENT:
                require(False, 'tracee exited before its seccomp filter appeared')
            raise
        if (last['seccomp'] == SECCOMP_MODE_FILTER and last['seccomp_filters'] == 1 and
                last['no_new_privs'] == 1):
            return last
        require(time.monotonic() < deadline,
                'tracee never reached one filtered NNP state: %r' % (last,))
        time.sleep(0.005)


def attest(pid, expected=None, timeout=10.0):
    """Attest the pinned filter on a stopped task, or classify why the kernel cannot.

    The kernel-reported state is waited for and measured before the request on
    every path, so a dump that answers EINVAL after a filter was observed can
    only be the missing ptrace request, and never an unfiltered tracee.
    """
    expected = program_bytes() if expected is None else expected
    capability = dump_capability()
    _wait_filter_state(pid, timeout)
    deadline = time.monotonic() + timeout
    while True:
        try:
            return _attest_once(pid, expected, capability)
        except OSError as exc:
            require(exc.errno in {_errno.EAGAIN, _errno.EBUSY, _errno.ESRCH},
                    'seccomp filter dump refused: ' + str(exc))
            require(time.monotonic() < deadline, 'seccomp filter dump timeout')
            time.sleep(0.05)


def absence_snapshot(records, profile, pid, t0, t1):
    """Recompute "no AppArmor record for this call" from retained raw audit.

    Both the direct profile and the converted `unconfined//&profile` stack form
    are denials of this task, so either one refutes the seccomp-only claim.
    """
    labels = ('profile="%s"' % profile, 'profile="unconfined//&%s"' % profile)
    hits = []
    for record in records:
        if 'apparmor="DENIED"' not in record.get('raw', ''):
            continue
        if ' pid=%s ' % pid not in record['raw'] or not any(label in record['raw'] for label in labels):
            continue
        hits.append(record)
    return {'profile': profile, 'pid': pid, 'window': [t0, t1], 'records': len(records),
            'matched': len(hits), 'sha256': hashlib.sha256(
                '\n'.join(sorted(r.get('raw', '') for r in hits)).encode()).hexdigest()}
