#!/usr/bin/env python3
"""VM-only: the literal production CLI chain with the pinned seccomp filter.

Runs inside the disposable QEMU/KVM review VM after vm-provision.py has installed
the pinned AppArmor profiles, the pinned filter and the test PHP. It is not a
verdict producer for deployment; it is the concrete live evidence that

  * setpriv loads exactly the pinned filter bytes (kernel dump of the filtered,
    still-unconfined task that the filter was installed in),
  * the production chain
        setpriv --seccomp-filter ... --no-new-privs -- \
        runuser --user www-data --group www-data -- \
        aa-exec -p <profile> -- php8.5 ...
    reaches the exact profile with seccomp mode filter, exactly one filter and
    no_new_privs,
  * socket(AF_NETLINK) fails with EPERM there while the same chain without the
    filter succeeds (AppArmor permits it) and an unconfined filtered process also
    gets EPERM while AF_UNIX still succeeds,
  * no AppArmor record exists for the netlink call, while the same pid's denied
    /etc/shadow read does produce one (the audit channel is live).

Every requirement is a hard failure. There is no skip and no waiver.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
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
    argv = []
    if filtered:
        argv += [SETPRIV, '--seccomp-filter', seccomp.rule()['install_path'], '--no-new-privs', '--']
    argv += [RUNUSER, '--user', 'www-data', '--group', 'www-data', '--']
    if profile is not None:
        argv += [AA_EXEC, '-p', profile, '--']
    argv += [PHP, '-d', 'display_errors=0', '-d', 'log_errors=0', '-r', code]
    return argv


def run_chain(profile, filtered, code):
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
    dumped = None
    dump_error = None
    try:
        dumped = seccomp.dump(pid)
    except OSError as exc:
        dump_error = {'errno': exc.errno, 'reason': str(exc)}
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
            'values': values, 'filter_dump': (
                {'sha256': hashlib.sha256(dumped).hexdigest(),
                 'matches_pinned': dumped == seccomp.program_bytes()}
                if dumped is not None else None),
            'filter_dump_error': dump_error}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    require(os.geteuid() == 0, 'seccomp chain test requires root inside the disposable VM')
    rule = seccomp.rule()
    installed = Path(rule['install_path'])
    require(installed.is_file() and not installed.is_symlink(), 'installed seccomp filter missing')
    require(sha(installed) == rule['filter_sha256'], 'installed seccomp filter differs from the pin')
    for exe in (SETPRIV, RUNUSER, AA_EXEC, PHP):
        require(Path(exe).is_file(), 'production chain executable missing: ' + exe)
    pinned = seccomp.program_bytes()
    points = {'filter': {'install_path': str(installed), 'sha256': rule['filter_sha256'],
                         'instructions': len(pinned) // 8}}

    # 1. setpriv loads exactly the pinned bytes into the task it execs.
    holder = subprocess.Popen([SETPRIV, '--seccomp-filter', str(installed), '--no-new-privs',
                               '--', '/usr/bin/sleep', '30'])
    try:
        require(holder.pid > 0, 'setpriv holder missing')
        loaded = seccomp.attest(holder.pid, pinned)
    finally:
        holder.kill()
        holder.wait(timeout=10)
    points['setpriv_loaded_filter'] = loaded

    # 2. Literal production chain: EPERM for AF_NETLINK, AppArmor denial for /etc/shadow.
    before = audit_offset()
    profile_chain = run_chain(rule['profiles'][0], True, PROFILE_CODE)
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
    unfiltered = run_chain(rule['profiles'][0], False, PLAIN_CODE)
    points['unfiltered_profile_chain'] = unfiltered
    require(enforce_label(unfiltered['label'], rule['profiles'][0]),
            'unfiltered control lost the exact profile')
    require(unfiltered['values'].get('NETLINK') == '0',
            'unfiltered profile control was denied; seccomp/AppArmor distinction unproven: %r'
            % unfiltered['values'])
    require(unfiltered['status']['seccomp'] == 0,
            'unfiltered control unexpectedly has a seccomp filter')

    # 4. Filter without AppArmor: EPERM for netlink, AF_UNIX still allowed.
    unconfined = run_chain(None, True, UNCONFINED_CODE)
    points['filtered_unconfined_chain'] = unconfined
    require(unconfined['label'] == 'unconfined', 'unconfined control is confined: %r' % unconfined['label'])
    require(unconfined['values'].get('NETLINK') == '1' and
            unconfined['values'].get('UNIX') == '0',
            'filter is not selective for AF_NETLINK: %r' % unconfined['values'])
    require(unconfined['status']['seccomp'] == 2 and
            unconfined['status']['seccomp_filters'] == 1,
            'unconfined filtered control lacks the filter')

    # 5. The filtered, confined task refuses a byte dump (pinned profiles deny ptrace):
    #    record the bound instead of converting it into attestation.
    points['confined_dump_bound'] = profile_chain['filter_dump_error']
    if profile_chain['filter_dump'] is not None:
        require(profile_chain['filter_dump']['matches_pinned'],
                'confined dump succeeded but differs from the pin')

    # A VM local test marker only; this is not a composite result or admission.
    points['result'] = 'SECCOMP_CHAIN_LIVE_TEST_ONLY'
    args.output.write_text(json.dumps(points, indent=2, sort_keys=True) + '\n')
    log('seccomp_chain_ok', output=str(args.output))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        log('seccomp_chain_failed', error=type(exc).__name__, reason=str(exc))
        sys.exit(1)
