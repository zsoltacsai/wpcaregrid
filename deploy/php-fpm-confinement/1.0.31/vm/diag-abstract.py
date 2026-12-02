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
          "try: s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)\n"
          "except OSError as e: print('create=%s'%errno.errorcode.get(e.errno,e.errno)); sys.exit(0)\n"
          "try: s.connect('\\0'+sys.argv[1]); print('connect=ok')\n"
          "except OSError as e: print('connect=%s'%errno.errorcode.get(e.errno,e.errno))\n")


CLIENT_INET = ("import socket,errno\n"
               "try: socket.socket(socket.AF_INET,socket.SOCK_STREAM); print('inet_create=ok')\n"
               "except OSError as e: print('inet_create=%s'%errno.errorcode.get(e.errno,e.errno))\n")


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
real = real.replace('profile wpcaregrid-php-cli-production-build', 'profile wpcg-diag-real-build', 1)
real = real.rstrip().rstrip('}') + '  /usr/bin/python3* rix,\n  /usr/lib/python3*/** mr,\n}\n'
VARIANTS['wpcg-diag-real-build'] = real
for profile_name in ('wpcaregrid-php-cli-production-deploy', 'wpcaregrid-php-cli-production-phase2b'):
    source = (POLICY / profile_name).read_text()
    label = 'wpcg-diag-real-' + profile_name.rsplit('-', 1)[-1]
    source = source.replace('profile ' + profile_name, 'profile ' + label, 1)
    VARIANTS[label] = source.rstrip().rstrip('}') + '  /usr/bin/python3* rix,\n  /usr/lib/python3*/** mr,\n}\n'

# Leave-one-out over every unix/network rule of the real cli-build profile and of the shared
# abstraction: which rule makes the abstract connect / socket create silent?
rule_lines = []
for src in (POLICY / 'abstractions/wpcaregrid-php-fpm-common', POLICY / 'wpcaregrid-php-cli-production-build'):
    for line in src.read_text().splitlines():
        if re.match(r'^\s*(audit\s+)?deny\s+(network|unix)\b', line):
            rule_lines.append(line.strip())
rule_lines = list(dict.fromkeys(rule_lines))
print('== rules under test', len(rule_lines))
for i, line in enumerate(rule_lines):
    print('   rule', i, line)


def loo_text(label, skip):
    body = ''.join('  %s\n' % r for j, r in enumerate(rule_lines) if j != skip)
    return BASE % label + body + '}\n'


VARIANTS['wpcg-loo-all'] = loo_text('wpcg-loo-all', None)
for i in range(len(rule_lines)):
    VARIANTS['wpcg-loo-%02d' % i] = loo_text('wpcg-loo-%02d' % i, i)

# Additive groups on top of the empty base profile: which rule family silences the inet create record?
def add_text(label, rules):
    body = ''.join('  %s,\n' % rule.rstrip(',') for rule in rules)
    return BASE % label + body + '}\n'


GROUPS = {
    # Candidate forms are intentionally explicit: several are absent from the current real
    # profile, but these groups test their effect in isolation on the empty base profile.
    'a-raw-packet': ['deny network inet raw,', 'deny network inet6 raw,', 'deny network packet,'],
    'b-inet': ['audit deny network inet,'],
    'c-inet-stream': ['audit deny network inet stream,'],
    'd-inet-all': ['audit deny network inet,', 'audit deny network inet stream,',
                   'audit deny network inet dgram,', 'audit deny network inet6,',
                   'audit deny network inet6 stream,', 'audit deny network inet6 dgram,'],
    'e-unix-network': ['audit deny network unix dgram,', 'audit deny network unix seqpacket,',
                       'audit deny network unix stream,'],
    'f-netlink': ['audit deny network netlink,'],
    'g-inet-plus-raw': ['deny network inet raw,', 'deny network inet6 raw,', 'deny network packet,',
                        'audit deny network inet,', 'audit deny network inet stream,'],
    'h-unix-form': ['audit deny unix (connect, send, receive) peer=(addr=@**),',
                    'audit deny unix (bind, listen, accept) addr=@**,',
                    'audit deny unix type=dgram,', 'audit deny unix type=seqpacket,',
                    'audit deny unix type=raw,', 'audit deny network netlink,',
                    'audit deny unix (bind, listen, accept) type=stream,'],
}
for gname, rules in GROUPS.items():
    VARIANTS['wpcg-add-' + gname] = add_text('wpcg-add-' + gname, rules)

# Bind on an inherited (unconfined-created) inet socket vs. create on a fresh one, per candidate rule text.
BIND_CLIENT = ("import socket,errno\n"
               "s=socket.socket(fileno=3)\n"
               "try: s.bind(('127.0.0.1',0)); print('bind=ok')\n"
               "except OSError as e: print('bind=%s'%errno.errorcode.get(e.errno,e.errno))\n")
BIND_RULES = {
    'none': '',
    'subset': '  audit deny network (bind, listen, accept) inet stream,\n',
    'bind-only': '  audit deny network (bind) inet stream,\n',
    'quiet-subset': '  deny network (bind, listen, accept) inet stream,\n',
    'subset-all-ops': '  audit deny network (bind, listen, accept, connect, send, receive) inet stream,\n',
    'new-form': '  audit deny inet stream (bind, listen, accept),\n',
}
for bname, brule in BIND_RULES.items():
    VARIANTS['wpcg-bind-' + bname] = BASE % ('wpcg-bind-' + bname) + brule + '}\n'

# AF_UNIX dgram create on the real cli-build profile (current text, no explicit unix dgram rule) plus one candidate rule.
UD_RULES = {
    'none': '',
    'net-audit': '  audit deny network unix dgram,\n',
    'net-quiet': '  deny network unix dgram,\n',
    'unix-audit': '  audit deny unix type=dgram,\n',
    'unix-quiet': '  deny unix type=dgram,\n',
    'unix-create-audit': '  audit deny unix (create) type=dgram,\n',
    'both-audit': '  audit deny network unix dgram,\n  audit deny unix type=dgram,\n',
}
for uname_, urule in UD_RULES.items():
    label_ = 'wpcg-ud-' + uname_
    body = (POLICY / 'wpcaregrid-php-cli-production-build').read_text().replace(
        'profile wpcaregrid-php-cli-production-build', 'profile ' + label_, 1)
    # Strip the explicit unix dgram/seqpacket/raw denies so each variant tests exactly one candidate rule.
    body = '\n'.join(l for l in body.splitlines()
                     if not re.match(r'^\s*(audit\s+)?deny\s+(network\s+unix\s+(dgram|seqpacket|raw)|unix\s+type=(dgram|seqpacket|raw))\s*,', l))
    VARIANTS[label_] = body.rstrip().rstrip('}') + urule + '  /usr/bin/python3* rix,\n  /usr/lib/python3*/** mr,\n}\n'

# AF_NETLINK create: which rule text actually denies (and logs) it? Isolated on the empty base profile.
NL_RULES = {
    'none': '',
    'net-audit': '  audit deny network netlink,\n',
    'net-quiet': '  deny network netlink,\n',
    'raw-audit': '  audit deny network netlink raw,\n',
    'dgram-audit': '  audit deny network netlink dgram,\n',
    'create-audit': '  audit deny network (create) netlink,\n',
    'create-raw-audit': '  audit deny network (create) netlink raw,\n',
    'all-types': '  audit deny network netlink raw,\n  audit deny network netlink dgram,\n',
    'proto': '  audit deny network netlink stream,\n  audit deny network netlink seqpacket,\n  audit deny network netlink raw,\n  audit deny network netlink dgram,\n',
}
for nname_, nrule in NL_RULES.items():
    VARIANTS['wpcg-nl-' + nname_] = BASE % ('wpcg-nl-' + nname_) + nrule + '}\n'

name = 'wpcg-diag-' + os.urandom(8).hex()
listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
listener.bind('\0' + name); listener.listen(8)
print('== listener abstract name', name)
for label, text in sorted(VARIANTS.items()):
    with tempfile.NamedTemporaryFile('w', suffix='.profile', delete=False) as f:
        f.write(text)
    rc, out, err = run(['apparmor_parser', '--replace', '--skip-cache',
                        '--warn=rule-not-enforced', '--warn=rule-downgraded',
                        '-I', str(POLICY), f.name])
    print('== variant', label, 'parser_rc', rc, (err or out)[:500])
    os.unlink(f.name)
    if rc != 0:
        continue
    # Preserve the parser's expanded policy text so the tested rules can be checked against
    # the actual include expansion. --preprocess emits source text; -S is a binary-cache option.
    with tempfile.NamedTemporaryFile('w', suffix='.profile', delete=False) as pf:
        pf.write(text)
    prc, pout, perr = run(['apparmor_parser', '--preprocess',
                           '--warn=rule-not-enforced', '--warn=rule-downgraded',
                           '-I', str(POLICY), pf.name])
    expanded = pout or perr
    expanded_rules = [line.strip() for line in expanded.splitlines()
                      if re.search(r'\b(network|unix)\b', line) and
                      re.match(r'^\s*(audit\s+)?(deny\s+)?(network|unix)\b', line)]
    print('   POLICY_PREPROCESS', label, 'rc', prc,
          'network_rules=' + ' | '.join(expanded_rules)[:1200])
    os.unlink(pf.name)
    since = time.strftime('%H:%M:%S', time.localtime(time.time() - 1))
    rc, out, err = run(['aa-exec', '-p', label, '--', '/usr/bin/python3', '-c', CLIENT, name], user=33, group=33) \
        if False else run(['setpriv', '--reuid=33', '--regid=33', '--clear-groups', 'aa-exec', '-p', label, '--',
                           '/usr/bin/python3', '-I', '-S', '-c', CLIENT, name])
    print('   client rc', rc, '|', out, '|', err[-160:])
    time.sleep(1)
    records = audit_for(label, since)
    ops = sorted({(re.search(r'operation="(\w+)"', l) or [0, '?'])[1] for l in records})
    print('   RESULT %s -> %s avc=%d ops=%s' % (label, out.strip() or err[-80:], len(records), ops))
    for line in records[-2:]:
        print('   AVC', re.sub(r'\s+', ' ', line)[:300])
    # Unfiltered: every AppArmor record since the call, whatever label form it carries.
    rc, out, _ = run(['ausearch', '-m', 'AVC', '-ts', since, '--input-logs'])
    every = [re.sub(r'\s+', ' ', l)[:300] for l in out.splitlines() if 'apparmor=' in l]
    print('   unfiltered_apparmor_records', len(every))
    for line in every[-3:]:
        print('   ANY', line)
    off = Path('/var/log/audit/audit.log').stat().st_size
    rc2, out2, err2 = run(['setpriv', '--reuid=33', '--regid=33', '--clear-groups', 'aa-exec', '-p', label, '--',
                           '/usr/bin/python3', '-I', '-S', '-c', CLIENT_INET])
    time.sleep(0.6)
    with open('/var/log/audit/audit.log', 'rb') as fh:
        fh.seek(off); new = fh.read().decode('utf-8', 'replace')
    recs2 = [l for l in new.splitlines() if 'apparmor="DENIED"' in l and ('profile="%s"' % label) in l]
    ops2 = sorted({(re.search(r'operation="(\w+)"', l) or [0, '?'])[1] for l in recs2})
    print('   RESULT_INET %s -> %s avc=%d ops=%s' % (label, out2.strip() or err2[-80:], len(recs2), ops2))
    if label.startswith('wpcg-bind-'):
        off = Path('/var/log/audit/audit.log').stat().st_size
        pre = socket.socket(socket.AF_INET, socket.SOCK_STREAM)  # created unconfined, like the harness
        pre.set_inheritable(True)
        pb = subprocess.run(['setpriv', '--reuid=33', '--regid=33', '--clear-groups', 'aa-exec', '-p', label, '--',
                             '/usr/bin/python3', '-I', '-S', '-c', BIND_CLIENT],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
                            pass_fds=(3,), preexec_fn=lambda: os.dup2(pre.fileno(), 3))
        pre.close(); time.sleep(0.6)
        with open('/var/log/audit/audit.log', 'rb') as fh:
            fh.seek(off); new = fh.read().decode('utf-8', 'replace')
        bl = [l for l in new.splitlines() if 'apparmor="DENIED"' in l and ('profile="%s"' % label) in l]
        print('   BIND %s -> %s avc=%d ops=%s' % (label, (pb.stdout.strip() or pb.stderr.strip().splitlines()[-1][:160] if (pb.stdout.strip() or pb.stderr.strip()) else 'no-output'), len(bl),
              sorted({(re.search(r'operation="(\w+)"', l) or [0, '?'])[1] for l in bl})))
    if label.startswith(('wpcg-ud-', 'wpcg-nl-')):
        for fam, typ in (('AF_UNIX', 'SOCK_DGRAM'), ('AF_UNIX', 'SOCK_SEQPACKET'), ('AF_UNIX', 'SOCK_STREAM'),
                         ('AF_NETLINK', 'SOCK_RAW'), ('AF_NETLINK', 'SOCK_DGRAM'), ('AF_PACKET', 'SOCK_RAW')):
            code = ("import socket,errno\ntry: socket.socket(socket.%s,socket.%s); print('ok')\n"
                    "except OSError as e: print(errno.errorcode.get(e.errno,e.errno))\n") % (fam, typ)
            off = Path('/var/log/audit/audit.log').stat().st_size
            rc3, out3, err3 = run(['setpriv', '--reuid=33', '--regid=33', '--clear-groups', 'aa-exec', '-p', label,
                                   '--', '/usr/bin/python3', '-I', '-S', '-c', code])
            time.sleep(0.8)
            with open('/var/log/audit/audit.log', 'rb') as fh:
                fh.seek(off); new = fh.read().decode('utf-8', 'replace')
            ul = [l for l in new.splitlines() if 'apparmor="DENIED"' in l and ('profile="%s"' % label) in l]
            print('   UNIXCREATE %s %s %s -> %s avc=%d ops=%s' % (label, fam, typ, out3.strip() or err3[-60:], len(ul),
                  sorted({(re.search(r'operation="(\w+)"', l) or [0, '?'])[1] for l in ul})))
    if label.startswith(('wpcg-nl-', 'wpcg-diag-real-')):
        for action in ('create', 'bind', 'connect', 'send', 'receive'):
            code = ("import socket,struct,errno,sys\n"
                    "try:\n s=socket.socket(socket.AF_NETLINK,socket.SOCK_RAW,0)\n"
                    " if sys.argv[1]=='bind': s.bind((0,0))\n"
                    " elif sys.argv[1]=='connect': s.connect((0,0))\n"
                    " elif sys.argv[1]=='send':\n"
                    "  msg=struct.pack('=IHHII',32,18,0x301,1,0)+struct.pack('=BBHiII',0,0,0,0,0,0); s.sendto(msg,(0,0))\n"
                    " elif sys.argv[1]=='receive':\n"
                    "  try: s.recvfrom(256,socket.MSG_DONTWAIT)\n"
                    "  except BlockingIOError: pass\n"
                    " print(sys.argv[1]+'=ok')\n"
                    "except OSError as e: print(sys.argv[1]+'='+errno.errorcode.get(e.errno,str(e.errno)))\n")
            off = Path('/var/log/audit/audit.log').stat().st_size
            rc4, out4, err4 = run(['setpriv', '--reuid=33', '--regid=33', '--clear-groups',
                                   'aa-exec', '-p', label, '--', '/usr/bin/python3', '-I', '-S', '-c', code, action])
            time.sleep(0.6)
            with open('/var/log/audit/audit.log', 'rb') as fh:
                fh.seek(off); new = fh.read().decode('utf-8', 'replace')
            nl = [l for l in new.splitlines() if 'apparmor="DENIED"' in l and ('profile="%s"' % label) in l]
            ops4 = sorted({(re.search(r'operation="(\w+)"', l) or [0, '?'])[1] for l in nl})
            print('   NETLINK %s %s -> %s avc=%d ops=%s' % (label, action, out4.strip() or err4[-80:], len(nl), ops4))
    if label in ('wpcg-diag-real-build', 'wpcg-diag-real-deploy',
                 'wpcg-diag-real-phase2b', 'wpcg-loo-all'):
        for fam in ('AF_INET', 'AF_INET6'):
            for typ in ('SOCK_STREAM', 'SOCK_DGRAM'):
                code = ("import socket,errno\ntry: socket.socket(socket.%s,socket.%s); print('ok')\n"
                        "except OSError as e: print(errno.errorcode.get(e.errno,e.errno))\n") % (fam, typ)
                since3 = time.strftime('%H:%M:%S', time.localtime(time.time() - 1))
                rc3, out3, err3 = run(['setpriv', '--reuid=33', '--regid=33', '--clear-groups', 'aa-exec', '-p', label,
                                       '--', '/usr/bin/python3', '-I', '-S', '-c', code])
                time.sleep(1)
                lines = audit_for(label, since3)
                print('   MATRIX %s %s %s -> %s avc=%d' % (label, fam, typ, out3.strip() or err3[-60:], len(lines)))
                for l in lines[-2:]:
                    m = re.search(r'operation="(\w+)".*?(family="\w+").*?(sock_type="\w+")', l)
                    print('      ', re.sub(r'\s+', ' ', l)[:260] if not m else m.groups())
    run(['apparmor_parser', '--remove', label])
