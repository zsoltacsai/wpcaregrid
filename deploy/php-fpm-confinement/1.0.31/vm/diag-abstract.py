#!/usr/bin/env python3
"""DISPOSABLE_TEST_ONLY diagnostics (never a verdict, never run on a production host).

Explains why a confined abstract-socket connect returns EACCES without an AppArmor record in the
disposable VM: dumps AppArmor kernel features and the parser version, then loads four throwaway
profiles (not the pinned ones; distinct names) and connects to an abstract listener from each.
Everything goes to stdout; the guest exports it as logs/diag-abstract.log.
"""
import errno
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

if os.environ.get('WPCG_ISOLATED_VM_TEST') != '1' or subprocess.run(
        ['/usr/bin/systemd-detect-virt', '--vm', '--quiet']).returncode != 0:
    sys.exit('refusing: not the disposable VM')

POLICY = Path('/opt/wpcg-src/deploy/php-fpm-confinement/1.0.31/apparmor')
BASE = ('#include <tunables/global>\nprofile %s flags=(attach_disconnected) {\n'
        '  #include <abstractions/base>\n  /usr/bin/python3* rix,\n  /usr/lib/python3*/** mr,\n  /proc/** r,\n')
ABSTRACT_DENY = '  audit deny unix (connect, send, receive) peer=(addr=@**),\n'
CREATE_DENY = '  audit deny unix (create) type=stream,\n'
VARIANTS = {
    'wpcg-diag-d1': BASE % 'wpcg-diag-d1' + ABSTRACT_DENY + '}\n',
    'wpcg-diag-d2': BASE % 'wpcg-diag-d2' + '  network unix stream,\n' + ABSTRACT_DENY + '}\n',
    'wpcg-diag-d3': BASE % 'wpcg-diag-d3' + ABSTRACT_DENY + CREATE_DENY + '}\n',
    'wpcg-diag-d4': BASE % 'wpcg-diag-d4' + '  network unix stream,\n' + ABSTRACT_DENY + CREATE_DENY + '}\n',
    'wpcg-diag-d5': BASE % 'wpcg-diag-d5' + '}\n',
    'wpcg-diag-d6': BASE % 'wpcg-diag-d6' + '  network unix stream,\n}\n',
}
CLIENT = ("import socket,sys,errno\n"
          "s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)\n"
          "try:\n s.connect('\\0'+sys.argv[1]); print('connect=ok')\n"
          "except OSError as e: print('connect=%s'%errno.errorcode.get(e.errno,e.errno))\n")


def run(argv, **kw):
    p = subprocess.run(argv, capture_output=True, text=True, timeout=60, **kw)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def audit_for(profile, since):
    rc, out, _ = run(['ausearch', '-m', 'AVC', '-ts', since, '--input-logs'])
    return [l for l in out.splitlines() if 'apparmor=' in l and ('profile="%s"' % profile) in l]


print('== parser', run(['apparmor_parser', '--version'])[1].replace('\n', ' | '))
print('== kernel', run(['uname', '-r'])[1])
features = Path('/sys/kernel/security/apparmor/features')
for p in sorted(features.rglob('*')):
    if p.is_file():
        try:
            print('feature', p.relative_to(features), '=', p.read_text().strip().replace('\n', ' ')[:200])
        except OSError as exc:
            print('feature', p.relative_to(features), 'unreadable', exc)

# The real cli-build profile with only its name changed, plus exec rights for python.
real = (POLICY / 'wpcaregrid-php-cli-production-build').read_text()
real = real.replace('profile wpcaregrid-php-cli-production-build', 'profile wpcg-diag-real', 1)
real = real.rstrip().rstrip('}') + '  /usr/bin/python3* rix,\n  /usr/lib/python3*/** mr,\n}\n'
VARIANTS['wpcg-diag-real'] = real

name = 'wpcg-diag-' + os.urandom(8).hex()
listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
listener.bind('\0' + name); listener.listen(8)
print('== listener abstract name', name)
for label, text in sorted(VARIANTS.items()):
    with tempfile.NamedTemporaryFile('w', suffix='.profile', delete=False) as f:
        f.write(text)
    rc, out, err = run(['apparmor_parser', '--replace', '--skip-cache', '-I', str(POLICY), f.name])
    print('== variant', label, 'parser_rc', rc, err[:300])
    os.unlink(f.name)
    if rc != 0:
        continue
    since = time.strftime('%H:%M:%S', time.localtime(time.time() - 1))
    rc, out, err = run(['aa-exec', '-p', label, '--', '/usr/bin/python3', '-c', CLIENT, name], user=33, group=33) \
        if False else run(['setpriv', '--reuid=33', '--regid=33', '--clear-groups', 'aa-exec', '-p', label, '--',
                           '/usr/bin/python3', '-I', '-S', '-c', CLIENT, name])
    print('   client rc', rc, '|', out, '|', err[:200])
    time.sleep(1)
    records = audit_for(label, since)
    for line in records[-6:]:
        print('   AVC', re.sub(r'\s+', ' ', line)[:400])
    print('   avc_records', len(records))
    # Unfiltered: every AppArmor record since the call, whatever label form it carries.
    rc, out, _ = run(['ausearch', '-m', 'AVC', '-ts', since, '--input-logs'])
    every = [re.sub(r'\s+', ' ', l)[:300] for l in out.splitlines() if 'apparmor=' in l]
    print('   unfiltered_apparmor_records', len(every))
    for line in every[-8:]:
        print('   ANY', line)
    run(['apparmor_parser', '--remove', label])
