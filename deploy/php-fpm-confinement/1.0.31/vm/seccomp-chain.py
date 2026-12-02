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
        --reuid www-data --regid www-data --init-groups -- \
        aa-exec -p <profile> -- php8.5 ...
    reaches the exact profile with the filter, and socket(AF_NETLINK) fails with
    EPERM there while the same chain without the filter succeeds (AppArmor
    permits it) and an unconfined filtered process also gets EPERM while AF_UNIX
    still succeeds,
  * the historical PAM chain is disproven on this pinned image: the same filter
    in front of ``runuser`` makes libpam's setcred audit record fail at
    ``audit_open()`` (AF_NETLINK, EPERM), so ``runuser`` exits with "failed to
    establish user credentials: System error". Credential drop therefore belongs
    to the same setpriv invocation and never to PAM,
  * the pinned program's own guard branches are live: the i386 `int $0x80` entry
    and the x32 syscall-number bit are killed by the kernel, while the same
    controls without the filter are not killed,
  * no AppArmor record exists for the netlink call, while the same pid's denied
    /etc/shadow read does produce one (the audit channel is live).

Every requirement is a hard failure. There is no skip and no waiver.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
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

PROFILE_CODE = ('echo "PID=".getmypid()."\\n"; flush(); usleep(1500000);'
                '$n=@socket_create(AF_NETLINK,SOCK_RAW,0);$ne=($n===false)?socket_last_error():0;'
                '$s=@file_get_contents("/etc/shadow");'
                'echo "NETLINK=$ne SHADOW=".($s===false?1:0)."\\n";')
UNCONFINED_CODE = ('echo "PID=".getmypid()."\\n"; flush(); usleep(1500000);'
                   '$n=@socket_create(AF_NETLINK,SOCK_RAW,0);$ne=($n===false)?socket_last_error():0;'
                   '$u=@socket_create(AF_UNIX,SOCK_STREAM,0);$ue=($u===false)?socket_last_error():0;'
                   'echo "NETLINK=$ne UNIX=$ue\\n";')
PLAIN_CODE = ('$n=@socket_create(AF_NETLINK,SOCK_RAW,0);$ne=($n===false)?socket_last_error():0;'
              'echo "NETLINK=$ne\\n";')

GUARD_SOURCE = HERE / 'seccomp-guard-probe.c'
GUARD_MODES = ('netlink', 'unix', 'i386', 'x32')


def log(event, **fields):
    print(json.dumps({'t': round(time.time(), 3), 'event': event, **fields}, sort_keys=True), flush=True)


def read(path):
    try:
        return Path(path).read_text(errors='replace').strip('\0\n ')
    except OSError:
        return None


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


def chain(profile=None, filtered=True, code=PROFILE_CODE):
    argv = [SETPRIV]
    if filtered:
        argv += ['--seccomp-filter', seccomp.rule()['install_path'], '--no-new-privs']
    argv += ['--reuid', 'www-data', '--regid', 'www-data', '--init-groups', '--']
    if profile is not None:
        argv += [AA_EXEC, '-p', profile, '--']
    argv += [PHP, '-d', 'display_errors=0', '-d', 'log_errors=0', '-r', code]
    return argv


def dump_bound(pid, filtered, capability):
    """One recorded dump attempt; never a pass unless the bytes are measured."""
    if not filtered:
        return None, None
    try:
        dumped = seccomp.dump(pid)
    except OSError as exc:
        return None, {'kind': 'ptrace_refused', 'errno': exc.errno, 'reason': str(exc)}
    except seccomp.DumpUnavailable as exc:
        require(capability['available'] is False,
                'kernel refused one dump although the capability probe measured it can dump')
        return None, {'kind': 'request_unavailable', 'errno': exc.errno,
                      'cause': capability['cause'], 'reason': str(exc)}
    require(dumped == seccomp.program_bytes(),
            'dumped filter differs from the pinned bytes')
    return hashlib.sha256(dumped).hexdigest(), None


def run_chain(profile, filtered, code, capability):
    argv = chain(profile, filtered, code)
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, close_fds=True)
    first = proc.stdout.readline().strip()
    if not first.startswith('PID='):
        proc.kill()
        proc.wait(timeout=10)
        require(False, 'chain did not report its pid: %r (stderr=%r)' % (
            first, proc.stderr.read()[-2000:]))
    pid = int(first.split('=', 1)[1])
    label = read('/proc/%d/attr/current' % pid)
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
    loaded_sha256, dump_error = dump_bound(pid, filtered, capability)
    second = proc.stdout.readline().strip()
    stderr = proc.stderr.read()
    rc = proc.wait(timeout=20)
    require(rc == 0, 'chain exited %s: stderr=%r' % (rc, stderr[-2000:]))
    values = {}
    for token in second.split():
        key, _, value = token.partition('=')
        values[key] = value
    return {'argv': argv, 'pid': pid, 'label': label, 'parents': parents,
            'status': state, 'stdout': second, 'stderr': stderr[-2000:], 'rc': rc,
            'values': values, 'loaded_sha256': loaded_sha256,
            'filter_dump_error': dump_error}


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
    proc = subprocess.run(argv, capture_output=True, text=True, timeout=30, close_fds=True)
    require(proc.returncode != 0,
            'runuser under the pinned filter unexpectedly succeeded; the measured PAM '
            'audit_open blocker no longer holds on this image')
    require('failed to establish user credentials: System error' in proc.stderr,
            'runuser under the pinned filter failed for another reason: %r'
            % proc.stderr[-2000:])
    deadline = time.monotonic() + 5.0
    while True:
        lines = journal_since(started - 1, proc.pid)
        matching = [line for line in lines
                    if 'PAM audit_open() failed: Operation not permitted' in line]
        if matching or time.monotonic() >= deadline:
            break
        time.sleep(0.1)
    require(matching, 'no journal record proves PAM audit_open() was refused with EPERM: %r'
            % lines[-10:])
    return {'argv': argv, 'rc': proc.returncode, 'stderr': proc.stderr[-2000:],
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
    installed = Path(rule['install_path'])
    require(installed.is_file() and not installed.is_symlink(), 'installed seccomp filter missing')
    require(sha(installed) == rule['filter_sha256'], 'installed seccomp filter differs from the pin')
    for exe in (SETPRIV, RUNUSER, AA_EXEC, PHP, JOURNALCTL):
        require(Path(exe).is_file(), 'production chain executable missing: ' + exe)
    pinned = seccomp.program_bytes()
    literal = chain(rule['profiles'][0], True, PROFILE_CODE)
    require(RUNUSER not in literal and literal[:1] == [SETPRIV]
            and all(flag in literal for flag in ('--reuid', '--regid', '--init-groups',
                                                 '--seccomp-filter', '--no-new-privs')),
            'production chain is not the setpriv filter+credential-drop chain: %r' % literal)
    points = {'filter': {'install_path': str(installed), 'sha256': rule['filter_sha256'],
                         'instructions': len(pinned) // 8}}

    # 0. Measured dump capability of this kernel; decides the evidence model.
    capability = seccomp.dump_capability()
    require(capability['filter_sha256'] == rule['filter_sha256'],
            'capability probe measured another filter')
    points['dump_capability'] = capability
    log('seccomp_dump_capability', available=capability['available'],
        cause=capability['cause'], errno=capability['errno'])

    # 1a. The owned installer loads exactly the pinned bytes into a task we exec.
    owned = owned_install_attest(capability)
    points['owned_install_attestation'] = owned
    # 1b. The literal production installer (setpriv) does the same.
    points['setpriv_attestation'] = setpriv_attest(capability)

    # 1c. Measured blocker: PAM's setcred audit socket cannot exist under the pin.
    # The production chain therefore drops credentials in the same setpriv call.
    points['pam_runuser_blocker'] = pam_runuser_regression()

    # 2. Literal production chain: EPERM for AF_NETLINK, AppArmor denial for /etc/shadow.
    before = audit_offset()
    profile_chain = run_chain(rule['profiles'][0], True, PROFILE_CODE, capability)
    points['filtered_profile_chain'] = profile_chain
    require(profile_chain['label'] is not None and
            enforce_label(profile_chain['label'], rule['profiles'][0]),
            'chain did not reach the exact enforce profile: %r' % profile_chain['label'])
    require(profile_chain['status']['seccomp'] == 2 and
            profile_chain['status']['seccomp_filters'] == 1 and
            profile_chain['status']['no_new_privs'] == 1,
            'chain lacks seccomp filter/no_new_privs: %r' % profile_chain['status'])
    require(profile_chain['values'].get('NETLINK') == '1',
            'chain did not get EPERM from socket(AF_NETLINK): %r' % profile_chain['values'])
    require(profile_chain['values'].get('SHADOW') == '1',
            'chain AppArmor /etc/shadow control did not fail: %r' % profile_chain['values'])
    text, shadow = wait_audit(before, profile_chain['pid'], rule['profiles'][0], '/etc/shadow')
    points['apparmor_positive_control'] = {'records': shadow, 'count': len(shadow)}
    require(shadow, 'no AppArmor record for the denied /etc/shadow read; audit channel unproven')
    netlink = netlink_records(text, profile_chain['pid'])
    points['seccomp_audit_absence'] = {'records': netlink, 'count': len(netlink)}
    require(not netlink, 'AppArmor produced a netlink record for a seccomp-denied call')
    require(not any('apparmor="DENIED"' in line and ' pid=%s ' % profile_chain['pid'] in line
                    and 'name="/etc/shadow"' not in line for line in text.splitlines()
                    if 'netlink' in line.lower()),
            'unexplained netlink AppArmor record')

    # 3. Same chain without the filter: AppArmor permits creation (distinction proof).
    unfiltered = run_chain(rule['profiles'][0], False, PLAIN_CODE, capability)
    points['unfiltered_profile_chain'] = unfiltered
    require(enforce_label(unfiltered['label'], rule['profiles'][0]),
            'unfiltered control lost the exact profile')
    require(unfiltered['values'].get('NETLINK') == '0',
            'unfiltered profile control was denied; seccomp/AppArmor distinction unproven: %r'
            % unfiltered['values'])

    # 4. Filter without AppArmor: EPERM for netlink, AF_UNIX still allowed.
    unconfined = run_chain(None, True, UNCONFINED_CODE, capability)
    points['filtered_unconfined_chain'] = unconfined
    require(unconfined['label'] == 'unconfined', 'unconfined control is confined: %r' % unconfined['label'])
    require(unconfined['values'].get('NETLINK') == '1' and
            unconfined['values'].get('UNIX') == '0',
            'filter is not selective for AF_NETLINK: %r' % unconfined['values'])
    require(unconfined['status']['seccomp'] == 2 and
            unconfined['status']['seccomp_filters'] == 1,
            'unconfined filtered control lacks the filter')

    # 5. The pinned program's own guard branches, with unfiltered controls.
    guard_dir = Path('/run/wpcg-seccomp-guard')
    guard_dir.mkdir(mode=0o700)
    points['guard_witness'] = guard_witness(guard_dir)

    # 6. The confined dump bound: a refusal is recorded, never converted into a pass.
    points['confined_dump_bound'] = profile_chain['filter_dump_error']
    if profile_chain['loaded_sha256'] is not None:
        require(profile_chain['loaded_sha256'] == rule['filter_sha256'],
                'confined dump succeeded but differs from the pin')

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
                  'EPERM/allow behaviour, the live i386/x32 kill guards and the absence of an '
                  'AppArmor record.'),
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
        log('seccomp_chain_failed', error=type(exc).__name__, reason=str(exc))
        sys.exit(1)
