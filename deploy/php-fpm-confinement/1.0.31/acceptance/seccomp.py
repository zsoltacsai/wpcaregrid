"""Pinned x86_64 seccomp AF_NETLINK denial (1.0.31).

The filter is the classic-BPF program built from `seccomp/netlink-deny-x86_64.c`
and stored byte for byte in `seccomp/netlink-deny-x86_64.bpf`. The contract pins
its SHA256, the exact three CLI profiles, the expected errno and the required
attestations. Nothing here may be supplied by a caller.
"""
from __future__ import annotations

import ctypes
import errno as _errno
import hashlib
import os
from pathlib import Path
import re
import time

from composite import HERE, read_json, require, sha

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
    return doc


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


def dump(pid):
    """Dump the loaded classic-BPF program from a stopped task via ptrace.

    PTRACE_SECCOMP_GET_FILTER requires the tracee to be attached AND stopped
    (generic ptrace check), so the task is seized, interrupted and reaped for
    its stop, then detached. Attaching reparents the tracee to the tracer for
    wait purposes, so this also works for a non-child descendant.

    The pinned CLI profiles include `audit deny ptrace`, so their own tasks refuse
    to be traced. The collector therefore attests the pre-exec launcher task
    (still unconfined, same TID that execs into the probe); the production-chain
    VM test attests the unconfined task that setpriv filtered. A refused dump is
    reported, never converted into a pass.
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
        buffer = ctypes.create_string_buffer(1 << 16)
        size = _libc.ptrace(PTRACE_SECCOMP_GET_FILTER, pid, None, ctypes.byref(buffer))
        require(size > 0, 'PTRACE_SECCOMP_GET_FILTER failed errno=' + str(ctypes.get_errno()))
        # PTRACE_SECCOMP_GET_FILTER returns an instruction count, not bytes.
        require(size * 8 <= len(buffer), 'seccomp filter exceeds dump buffer')
        return bytes(buffer.raw[:size * 8])
    finally:
        _libc.ptrace(PTRACE_DETACH, pid, None, None)


def attest(pid, expected=None, timeout=10.0):
    """Attest the exact loaded filter bytes plus the kernel filter state."""
    expected = program_bytes() if expected is None else expected
    deadline = time.monotonic() + timeout
    while True:
        try:
            loaded = dump(pid)
            break
        except OSError as exc:
            require(exc.errno in {_errno.EAGAIN, _errno.EBUSY, _errno.ESRCH},
                    'seccomp filter dump refused: ' + str(exc))
            require(time.monotonic() < deadline, 'seccomp filter dump timeout')
            time.sleep(0.05)
    state = status(pid)
    require(state['seccomp'] == SECCOMP_MODE_FILTER, 'seccomp mode is not filter')
    require(state['seccomp_filters'] == 1, 'unexpected stacked seccomp filters')
    require(state['no_new_privs'] == 1, 'no_new_privs missing')
    require(loaded == expected, 'loaded seccomp filter differs from the pinned bytes')
    return {'filter_sha256': rule()['filter_sha256'], 'loaded_sha256': hashlib.sha256(loaded).hexdigest(),
            'instructions': len(loaded) // 8, 'mode': state['seccomp'],
            'filters': state['seccomp_filters'], 'no_new_privs': state['no_new_privs'],
            'pid': pid, 'dump': 'ptrace_get_filter'}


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
