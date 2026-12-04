#!/usr/bin/env python3
"""Composite 1.0.32 evidence primitives. No deployment admission authority.

The collector/verifier/matrix and every policy remain byte-identical to 1.0.31;
this successor changes only the disposable-VM provisioning contract (signed
archive package bundle instead of the unreachable Ubuntu snapshot) and the
version string that binds the new evidence.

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

VERSION = '1.0.32'
CONTRACT = 'COMPOSITE_SECURITY_ACCEPTANCE_PASS'
# Distinct result token for the DISPOSABLE_TEST_ONLY DB anchor scope. It never
# contains the contract PASS string, so substring consumers cannot confuse them.
DISPOSABLE_RESULT = 'COMPOSITE_DISPOSABLE_VM_TEST_ONLY_RESULT'
CLASSES = {'live', 'masked', 'master_scope', 'absent', 'systemd_masked'}
ZERO_CAPS = ('CapInh', 'CapPrm', 'CapEff', 'CapAmb')
DENIED = {errno.EACCES, errno.EPERM}
HERE = Path(__file__).resolve().parent


ENFORCE_SUFFIX = ' (enforce)'
STACK_PREFIX = 'unconfined//&'


# Kernel audit records without per-syscall audit context are stamped from the coarse realtime
# clock (one scheduler tick, e.g. 4 ms at HZ=250) and printed with millisecond precision, so a
# denial can carry a timestamp up to one tick before the supervisor's fine-grained t0 (observed
# 1.9-2.5 ms on the hosted VM). The window's lower bound is widened by this fixed bound, which
# covers HZ>=100; collection refuses a host whose measured coarse resolution exceeds it. PID,
# profile, target, access, boot and single use still bind every denial to the call.
AUDIT_COARSE_CLOCK_SLACK_NS = 10_000_000
AUDIT_BASE_PRECISIONS_NS = (1, 10, 100, 1000, 10000, 100000, 1000000)


def enforce_label(label, profile):
    """Exact enforce label: the direct profile, or the exact unconfined//&profile stack.

    Ubuntu kernels report "change_profile unprivileged unconfined converted to stacking" for
    an unconfined task that transitions without MAC privilege (systemd AppArmorProfile= with
    User=, and the probe after dropping capabilities). The two-element stack with unconfined
    confines exactly as the profile. Packages 1.0.13-1.0.30 accept the same two forms; any
    other stack, mode or name is refused.
    """
    return label in (profile + ENFORCE_SUFFIX, STACK_PREFIX + profile + ENFORCE_SUFFIX)


def peer_labels(profile):
    """Exact audit peer names for a confined peer: the profile or its unconfined//& stack."""
    return {profile, STACK_PREFIX + profile}


def unstack_label(label):
    """Profile name of an exact `unconfined//&profile` stack, else the label unchanged."""
    return label[len(STACK_PREFIX):] if isinstance(label, str) and label.startswith(STACK_PREFIX) else label


# One ptrace denial is two audit records, one per side of the access check. A
# same-profile probe matches both directly; a cross-profile peer probe reports the
# actor mask on the actor profile and the complementary mask on the peer profile.
PTRACE_PAIR_MASKS = ({'read', 'readby'}, {'trace', 'tracedby'})


def verify_ptrace_companion(main, raw):
    """The second record of the same kernel ptrace event must be its exact inverse."""
    from supervisor import Audit
    other = Audit.fields(raw)
    require(other.get('apparmor') == 'DENIED' and other.get('operation') == 'ptrace' and
            main.get('operation') == 'ptrace', 'C audit companion is not a ptrace denial')
    require(other.get('serial') == main.get('serial'), 'C audit companion serial mismatch')
    require(other.get('pid') == main.get('pid'), 'C audit companion pid mismatch')
    require(other.get('requested_mask') == other.get('denied_mask'), 'C audit companion mask incomplete')
    require({main.get('requested_mask'), other.get('requested_mask')} in PTRACE_PAIR_MASKS,
            'C audit companion mask pair')
    require(unstack_label(other.get('peer')) == main.get('profile') and
            unstack_label(main.get('peer')) == other.get('profile'), 'C audit companion profiles')


def verify_masked_denial(fields, kind, spec, role_profiles):
    """A kernel-masked peer baseline may still be AppArmor-mediated: bind the record to the row target."""
    require(kind in {'peer', 'peer-vm'} and spec.get('role') in role_profiles, 'C masked denial kind')
    peers = peer_labels(role_profiles[spec['role']])
    if kind == 'peer-vm':
        require(fields.get('operation') == 'ptrace' and fields.get('peer') in peers,
                'C masked peer-vm denial target')
        return
    target = '/proc/%s/%s' % (spec['pid'], spec['entry'])
    if fields.get('operation') == 'ptrace':
        require(fields.get('peer') in peers, 'C masked peer ptrace target')
        return
    require(fields.get('operation') in {'open', 'readlink', 'file_perm', 'getattr'} and
            fields.get('name') in {target, target.rstrip('/'), target.rstrip('/') + '/'},
            'C masked peer denial target')


def denial_records_for(records, profile, pid, t0, t1):
    """Raw audit indices for one exact pid/profile inside one call's timestamp window."""
    from supervisor import Audit
    found = []
    for i, record in enumerate(records):
        if 'apparmor="DENIED"' not in record['raw']:
            continue
        f = Audit.fields(record['raw'])
        if (f.get('profile') == profile and f.get('pid') == str(pid) and
                f['time_ns'] <= t1 and t0 < f['time_ns'] + f['timestamp_precision_ns']):
            found.append(i)
    return found


def enforce_profile(label):
    """Profile name of an exact enforce label (see enforce_label), else None."""
    if not isinstance(label, str) or not label.endswith(ENFORCE_SUFFIX):
        return None
    name = label[:-len(ENFORCE_SUFFIX)]
    if name.startswith(STACK_PREFIX):
        name = name[len(STACK_PREFIX):]
    if not name or '//' in name or '&' in name or ' ' in name or name == 'unconfined':
        return None
    return name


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
    reviewed = read_json(HERE / 'legacy-matrix.json')
    matrix = matrix or reviewed
    matrix_is_reviewed = matrix == reviewed
    result = {}
    for profile, spec in matrix['profiles'].items():
        for check in spec['checks']:
            key = profile + ':' + check['id']
            require(key not in result, 'duplicate check')
            result[key] = {'profile': profile, **check}
    if matrix_is_reviewed:
        apply_check_amendments(result)
        validate_master_scope_rows(result)
    return result


def seccomp_rule():
    """The pinned seccomp contract; the module import is lazy (no import cycle)."""
    import seccomp
    return seccomp.rule()


def seccomp_applies(spec):
    """True only for the AF_NETLINK create deny row the seccomp contract names."""
    import seccomp
    return seccomp.applies(spec)


def verify_seccomp_run_witness(witness, plan):
    """Recompute the run-level dump capability from its own measured material.

    The witness is the only authority on which attestation mode every row must
    use; a row cannot choose it, and the digest must cover exactly the fields
    this verifier reads.
    """
    import seccomp
    require(isinstance(witness, dict), 'seccomp dump capability witness missing')
    require(witness.get('binding') == binding(plan), 'seccomp dump capability replay')
    # Re-open the producer's exact digest material. `loaded_sha256` is attached
    # beside the seal (or absent on the fallback), so including it here would
    # recompute a different digest on a kernel that can dump. Missing fields are
    # refused before the digest; extra fields are refused by the exact shape.
    material = seccomp.capability_material(witness)
    require(witness.get('capability_sha256') == digest(material),
            'seccomp dump capability digest mismatch')
    require(witness.get('filter_sha256') == plan['seccomp_filter_sha256'] ==
            seccomp_rule()['filter_sha256'], 'seccomp capability filter pin changed')
    require(witness.get('instructions') == seccomp_rule()['filter_instructions'],
            'seccomp capability instruction count changed')
    require(isinstance(witness.get('kernel_release'), str) and
            witness['kernel_release'], 'seccomp capability lacks a kernel release')
    before = witness.get('before_request') or {}
    require(before.get('seccomp') == 2 and before.get('seccomp_filters') == 1 and
            before.get('no_new_privs') == 1,
            'seccomp capability probe did not measure one NNP filter: %r' % (before,))
    if witness.get('available') is True:
        require(witness.get('errno') is None and witness.get('cause') is None and
                witness.get('loaded_sha256') == seccomp_rule()['filter_sha256'],
                'seccomp capability claims a dump without the pinned bytes')
    else:
        require(witness.get('available') is False,
                'seccomp capability availability is not a measurement')
        require(witness.get('errno') == errno.EINVAL,
                'seccomp capability refused errno differs from EINVAL')
        require(witness.get('cause') in {seccomp.CAUSE_CHECKPOINT_RESTORE,
                                         seccomp.CAUSE_REQUEST_ABSENT},
                'seccomp capability cause is not a measured classification')
        require(witness.get('loaded_sha256') is None,
                'seccomp capability claims bytes it could not read')
        config = witness.get('kernel_config') or {}
        conflict = witness.get('config_conflict')
        require(isinstance(conflict, bool),
                'seccomp capability does not record the kernel-config conflict state')
        value = config.get('value')
        if value == 'n':
            require(witness.get('cause') == seccomp.CAUSE_CHECKPOINT_RESTORE and conflict is False,
                    'seccomp capability names a config cause the config does not show')
        elif value == 'y':
            require(witness.get('cause') == seccomp.CAUSE_REQUEST_ABSENT and conflict is True,
                    'seccomp capability hides an enabled config that still refused the dump')
        else:
            require(witness.get('cause') == seccomp.CAUSE_REQUEST_ABSENT and conflict is False,
                    'seccomp capability cause differs from the unreadable config measurement')
    # The producer emits exactly one shape per measured mode. An extra key is
    # still refused even when it is semantically inert, so an artifact cannot
    # smuggle a field the digest does not cover (for example a second
    # loaded_sha256 spelling) past a shape-tolerant projection.
    expected = set(seccomp.CAPABILITY_FIELDS) | {'capability_sha256', 'binding'}
    if witness['available'] is True:
        expected.add('loaded_sha256')
    require(set(witness) == expected, 'seccomp dump capability shape changed')
    return witness


def verify_seccomp_row(profile, ident, row, spec, plan, raw_records, witness=None):
    """Recompute one seccomp Netlink row from the retained evidence.

    The claim is "seccomp, not AppArmor, refused socket(AF_NETLINK)". It needs
    three observed calls: an unconfined kernel baseline (syscall exists), the
    same profile without the filter (AppArmor permits it), and the same profile
    with the pinned filter (EPERM), plus either the kernel-dumped filter bytes or
    the contract's measured fallback (owned install + kernel state + behaviour),
    and the absence of any AppArmor record for that pid.
    """
    import seccomp
    rule = seccomp_rule()
    witness = verify_seccomp_run_witness(witness, plan)
    require(profile in rule['profiles'], 'seccomp row on a non-production CLI profile: ' + ident)
    require(seccomp.applies(spec), 'seccomp row is not the pinned AF_NETLINK create deny: ' + ident)
    require(row.get('kind') == 'net' and row.get('spec') == spec,
            'seccomp row kind/spec substitution: ' + ident)
    require(row.get('mechanism') == 'seccomp' and row.get('audit') is None,
            'seccomp row substituted with an audit-attributed mechanism: ' + ident)
    base, control, conf = row.get('baseline'), row.get('apparmor_control'), row.get('confined')
    require(all(isinstance(call, dict) for call in (base, control, conf)),
            'seccomp row lacks its three observed calls: ' + ident)
    for call in (base, control, conf):
        require(plan['start_ns'] <= call['t0'] <= call['t1'] <= plan['end_ns'],
                'stale seccomp call: ' + ident)
        require(call['identity']['uids'] == [33] * 4 and call['identity']['gids'] == [33] * 4 and
                all(int(v, 16) == 0 for v in call['identity']['caps'].values()),
                'seccomp call credentials/capabilities: ' + ident)
    require(base['identity']['label'] == 'unconfined' and base['errno'] == 0,
            'unconfined kernel baseline failed: ' + ident)
    require((base.get('seccomp_state') or {}).get('seccomp') == 0,
            'unconfined baseline inherited a seccomp filter: ' + ident)
    require(control.get('seccomp') is None and enforce_label(control['identity']['label'], profile),
            'AppArmor control is not the exact profile without a filter: ' + ident)
    require((control.get('seccomp_state') or {}).get('seccomp') == 0,
            'AppArmor control was already filtered; distinction unproven: ' + ident)
    require(control['errno'] == 0,
            'AppArmor control refused the syscall; seccomp/AppArmor distinction unproven: ' + ident)
    require(enforce_label(conf['identity']['label'], profile), 'seccomp call label: ' + ident)
    require((conf.get('seccomp_state') or {}).get('seccomp') == 2 and
            (conf.get('seccomp_state') or {}).get('seccomp_filters') == 1,
            'filtered call did not run under exactly one seccomp filter: ' + ident)
    require(conf['errno'] == seccomp.expected_errno() and conf.get('step') == 'socket',
            'seccomp denial missing (errno=%s step=%s): %s' % (
                conf.get('errno'), conf.get('step'), ident))
    attestation = row.get('seccomp')
    require(isinstance(attestation, dict) and attestation.get('pid') == conf['pid'],
            'seccomp attestation omitted or substituted: ' + ident)
    require(attestation.get('filter_sha256') == rule['filter_sha256'],
            'seccomp attestation is not about the pinned filter: ' + ident)
    require(attestation.get('install_sha256') == rule['filter_sha256'],
            'seccomp install did not use the pinned bytes: ' + ident)
    require(attestation.get('mode') == 2 and attestation.get('filters') == 1 and
            attestation.get('no_new_privs') == 1 and
            attestation.get('instructions') == rule['filter_instructions'],
            'seccomp mode/filter count/no_new_privs changed: ' + ident)
    # The filter state is measured before the dump request on every path, so a
    # refused dump can never be explained by our own missing filter.
    before = attestation.get('state_before_request') or {}
    require(before.get('seccomp') == 2 and before.get('seccomp_filters') == 1 and
            before.get('no_new_privs') == 1,
            'seccomp attestation lacks the pre-request filter state: ' + ident)
    require(attestation.get('capability_sha256') == witness['capability_sha256'],
            'seccomp row attestation is from another dump-capability measurement: ' + ident)
    if witness['available'] is True:
        require(attestation.get('dump') == seccomp.DUMP and
                attestation.get('bytes_verified') is True and
                attestation.get('assurance') == seccomp.ASSURANCE_BYTES,
                'seccomp row substituted status for the kernel-dumped bytes: ' + ident)
        require(attestation.get('loaded_sha256') == rule['filter_sha256'],
                'loaded seccomp filter is not the pinned filter: ' + ident)
        require(attestation.get('dump_errno') is None and attestation.get('dump_cause') is None,
                'seccomp row carries a dump refusal although the kernel can dump: ' + ident)
    else:
        require(attestation.get('dump') == seccomp.DUMP_UNAVAILABLE and
                attestation.get('bytes_verified') is False and
                attestation.get('assurance') == seccomp.ASSURANCE_BEHAVIOUR,
                'seccomp row claims unreadable bytes or the wrong assurance model: ' + ident)
        require(attestation.get('loaded_sha256') is None,
                'seccomp row fabricated loaded bytes on a kernel that refuses the dump: ' + ident)
        require(attestation.get('dump_errno') == witness['errno'] and
                attestation.get('dump_cause') == witness['cause'],
                'seccomp row dump refusal differs from the measured capability: ' + ident)
    post = attestation.get('post_exec') or {}
    require(post.get('seccomp') == 2 and post.get('seccomp_filters') == 1 and
            post.get('no_new_privs') == 1,
            'seccomp filter/state not retained across exec: ' + ident)
    claimed = row.get('audit_absence') or {}
    require(claimed.get('profile') == profile and claimed.get('pid') == conf['pid'] and
            claimed.get('matched') == 0, 'seccomp row claims an AppArmor denial: ' + ident)
    absence = seccomp.absence_snapshot(raw_records, profile, conf['pid'], conf['t0'], conf['t1'])
    require(absence['matched'] == 0,
            'AppArmor record exists for the seccomp-denied pid; mechanism is ambiguous: ' + ident)
    return absence


def apply_check_amendments(result):
    """Owner-decided, source-pinned amendments to the immutable 1.0.30 matrix copy.

    A replacement must keep the exact profile, path and access of the row it replaces;
    additions must be new keys. Nothing here comes from caller input.
    """
    amendments = read_json(HERE.parent / 'contract.json')['check_amendments']
    require(isinstance(amendments.get('owner_decision'), str) and amendments['owner_decision'],
            'check amendment without owner decision')
    for key, new in amendments['replace'].items():
        require(key in result, 'amended check absent: ' + key)
        old = result.pop(key)
        require(old['expect'] == 'deny' and new['expect'] == 'allow' and
                new['profile'] + ':' + new['id'] in amendments.get('allowed_replacements', []),
                'check amendment is not a listed deny-to-allow replacement: ' + key)
        require(all(old[f] == new[f] for f in ('profile', 'path', 'access')) and
                set(new) == {'profile', 'id', 'access', 'expect', 'path'},
                'check amendment changes its target: ' + key)
        new_key = new['profile'] + ':' + new['id']
        require(new_key not in result, 'check amendment collides: ' + new_key)
        result[new_key] = dict(new)
    for new in amendments['add']:
        require(set(new) == {'profile', 'id', 'access', 'expect', 'path'} and new['expect'] == 'deny',
                'check addition must be an exact deny row')
        new_key = new['profile'] + ':' + new['id']
        require(new_key not in result, 'check addition collides: ' + new_key)
        result[new_key] = dict(new)


def inherited_socket_applies(spec):
    """Owner-decided: AF_INET/AF_INET6 bind/connect on the harness-created socket is not
    mediated by the caller's profile; such a row is accepted only with its create row."""
    rule = read_json(HERE.parent / 'contract.json')['inherited_socket_amendment']
    require(isinstance(rule.get('owner_decision'), str) and rule['owner_decision'],
            'inherited-socket amendment without owner decision')
    return (spec.get('expect') == 'deny' and spec.get('family') in rule['families'] and
            spec.get('action') in rule['actions'])


def inherited_create_ident(catalog, spec):
    found = [i for i, e in catalog.items() if e['kind'] == 'net' and
             e['spec'].get('action') == 'create' and e['spec'].get('expect') == 'deny' and
             e['spec'].get('family') == spec['family'] and e['spec'].get('type') == spec['type']]
    return found[0] if len(found) == 1 else None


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
            'no_new_privs': int(status.get('NoNewPrivs', '-1')),
            'exe': os.readlink(base / 'exe')}


def acl(path):
    # getfacl is mandatory: a missing command is not equivalent to no ACL.
    proc = subprocess.run(['/usr/bin/getfacl', '-cpn', '--', str(path)],
                          capture_output=True, check=True, timeout=10)
    require(not proc.stderr, 'getfacl diagnostics')
    require(len(proc.stdout) <= 65536, 'getfacl output bound')
    return proc.stdout.decode('ascii')


ACL_TAGS = frozenset({'user', 'group', 'mask', 'other'})
ACL_PERM = re.compile(r'[r-][w-][x-]')
ACL_ID = re.compile(r'(?:0|[1-9][0-9]*)')
ACL_EFFECTIVE = '#effective:'


def _acl_perms(value, where):
    """Exactly three r/w/x-or-dash characters; never a mode substring."""
    require(ACL_PERM.fullmatch(value) is not None,
            'malformed POSIX ACL permissions: ' + where)
    return ((4 if value[0] == 'r' else 0) | (2 if value[1] == 'w' else 0) |
            (1 if value[2] == 'x' else 0))


def _acl_id(value, where):
    """Canonical numeric uid/gid. -n guarantees digits; names are unsupported here."""
    require(ACL_ID.fullmatch(value) is not None and int(value) <= 2**32 - 2,
            'unsupported POSIX ACL numeric id: ' + where)
    return int(value)


def _acl_slot():
    return {'owner': None, 'named_users': {}, 'group': None,
            'named_groups': {}, 'mask': None, 'other': None}


def parse_acl(text, mode):
    """Fail-closed POSIX ACL text -> validated access/default entries.

    The exact `getfacl -cpn` text stays the measured evidence; this parser only
    rederives meaning from it. Access entries decide current access. Default
    entries are directory inheritance metadata and never decide current access.
    The owning group entry and every named group entry form one union that the
    mask then limits; a named user entry takes precedence over all group/other
    entries. Owner and other entries are not masked.
    """
    require(isinstance(text, str) and 0 < len(text) <= 65536,
            'malformed POSIX ACL text')
    require(text.isascii() and '\x00' not in text and '\r' not in text,
            'malformed POSIX ACL text')
    lines = text.split('\n')
    while lines and lines[-1] == '':
        lines.pop()
    require(lines and all(lines), 'malformed POSIX ACL text')
    is_dir = stat.S_ISDIR(mode)
    slots = {'access': _acl_slot(), 'default': _acl_slot()}
    present = {'access': set(), 'default': set()}
    markers = []
    for raw in lines:
        line, tab, annotation = raw.partition('\t')
        parts = line.split(':')
        target = 'access'
        if parts and parts[0] == 'default':
            require(len(parts) == 4, 'malformed default POSIX ACL entry: ' + raw)
            require(is_dir, 'default POSIX ACL on a non-directory')
            target = 'default'
            parts = parts[1:]
        require(len(parts) == 3, 'malformed POSIX ACL entry: ' + raw)
        tag, who, perms = parts
        require(tag in ACL_TAGS, 'unknown POSIX ACL tag: ' + raw)
        slot = slots[target]
        if tag in {'user', 'group'}:
            if who == '':
                key = 'owner' if tag == 'user' else 'group'
                label = (tag, '')
            else:
                number = _acl_id(who, raw)
                key = number
                label = (tag, str(number))
                bucket = 'named_users' if tag == 'user' else 'named_groups'
        else:
            require(who == '', 'unsupported named POSIX ACL ' + tag + ': ' + raw)
            key = tag
            label = (tag, '')
        require(label not in present[target], 'duplicate POSIX ACL entry: ' + raw)
        present[target].add(label)
        value = _acl_perms(perms, raw)
        if tag in {'user', 'group'} and who != '':
            require(key not in slot[bucket], 'duplicate POSIX ACL entry: ' + raw)
            slot[bucket][key] = value
        else:
            require(slot[key] is None, 'duplicate POSIX ACL entry: ' + raw)
            slot[key] = value
        if tab:
            require(tag in {'user', 'group'} and not (tag == 'user' and who == ''),
                    'unsupported POSIX ACL annotation: ' + raw)
            require(annotation.startswith(ACL_EFFECTIVE),
                    'unsupported POSIX ACL annotation: ' + raw)
            require(len(annotation) == len(ACL_EFFECTIVE) + 3,
                    'malformed POSIX ACL effective annotation: ' + raw)
            markers.append((target, value,
                            _acl_perms(annotation[len(ACL_EFFECTIVE):], raw)))
    access = slots['access']
    require(present['access'], 'missing access POSIX ACL')
    for target in ('access', 'default'):
        slot = slots[target]
        if not present[target]:
            continue
        require(slot['owner'] is not None and slot['group'] is not None and
                slot['other'] is not None, 'incomplete POSIX ACL: ' + target)
        require(not (slot['named_users'] or slot['named_groups']) or slot['mask'] is not None,
                'POSIX ACL named entries require a mask: ' + target)
    for target, entry, effective in markers:
        slot = slots[target]
        require(slot['mask'] is not None,
                'POSIX ACL effective annotation without a mask')
        require(effective == entry & slot['mask'],
                'POSIX ACL effective annotation mismatch')
    permissions = mode & 0o777
    require((permissions >> 6) & 7 == access['owner'],
            'POSIX ACL mode/user entry mismatch')
    require(permissions & 7 == access['other'],
            'POSIX ACL mode/other entry mismatch')
    require((permissions >> 3) & 7 == (access['mask'] if access['mask'] is not None
                                       else access['group']),
            'POSIX ACL mode/group-or-mask entry mismatch')
    return {'access': access,
            'default': slots['default'] if present['default'] else None}


def acl_model(obj):
    """Validate one measured object's ACL and bind it to its own owner/gid."""
    require(isinstance(obj, dict) and isinstance(obj.get('acl'), str),
            'POSIX ACL metadata missing')
    for key in ('mode', 'uid', 'gid'):
        require(isinstance(obj.get(key), int), 'POSIX ACL object metadata missing: ' + key)
    parsed = parse_acl(obj['acl'], obj['mode'])
    return {'uid': obj['uid'], 'gid': obj['gid'], 'mode': obj['mode'], **parsed}


def acl_identity(worker):
    """The exact DAC identity the witness drops to: effective uid/gid + groups."""
    uids, gids, groups = worker.get('uids'), worker.get('gids'), worker.get('groups')
    require(isinstance(uids, list) and len(uids) == 4 and
            isinstance(gids, list) and len(gids) == 4 and
            isinstance(groups, list) and
            all(isinstance(x, int) for x in uids + gids + groups),
            'invalid DAC worker identity')
    return uids[1], gids[1], groups


def acl_effective(model, uid, gid, groups):
    """POSIX mask-aware effective permissions for one zero-capability identity."""
    access = model['access']
    if uid == model['uid']:
        return access['owner']
    if uid in access['named_users']:
        return access['named_users'][uid] & access['mask']
    member = set(groups) | {gid}
    permissions, matched = 0, False
    if model['gid'] in member:
        permissions |= access['group']
        matched = True
    for named, value in access['named_groups'].items():
        if named in member:
            permissions |= value
            matched = True
    if matched:
        return permissions if access['mask'] is None else permissions & access['mask']
    return access['other']


def ancestor_search(meta, worker, include_target=False):
    """Effective execute on every ancestor directory (and the target for X_OK)."""
    objects = meta['objects']
    require(objects and objects[0]['path'] == '/', 'missing root metadata')
    target = objects[-1] if meta['missing'] is None and include_target else None
    walked = objects[:-1] if meta['missing'] is None else objects
    uid, gid, groups = acl_identity(worker)
    for obj in walked:
        require(stat.S_ISDIR(obj['mode']), 'nondirectory ancestor')
        if not acl_effective(acl_model(obj), uid, gid, groups) & 0o1:
            return False
    return target is None or bool(
        acl_effective(acl_model(target), uid, gid, groups) & 0o1)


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


def verify_ancestor_search(check, witness):
    """Reachability is rederived from the witness ACLs, never trusted from a flag.

    A target the worker cannot search cannot have produced a success or an
    absence result. Non-searchable ancestors are legitimate only when the call
    itself was denied (for example a root-only path). The target's own execute
    bit is part of an X_OK request, not of an open/read/write request.
    """
    require(ancestor_search(witness['pre'], witness['worker'],
                            check['access'] == 'x') or
            witness['call']['errno'] in DENIED,
            'ancestor search permission contradicts the DAC result: '
            'target not reachable by worker')


def secure_metadata(meta, worker):
    """Refuse aliases, worker-writable ancestors, and unsupported ACL semantics.

    Every measured ACL is parsed and validated against the same inode's mode,
    owner and gid. Effective access is derived for the actual witness identity
    (effective uid, effective gid and supplementary groups). A directory the
    worker owns, or one whose effective access includes write, needs the
    reviewed frozen-service alternative; nothing about an ACL relaxes that.
    Default ACLs are validated and kept as evidence but never treated as current
    access. Alias absence is never certified from one pathname spelling.
    """
    require(meta['objects'] and meta['objects'][0]['path'] == '/', 'missing root metadata')
    uid, gid, groups = acl_identity(worker)
    for obj in meta['objects']:
        model = acl_model(obj)
        mode = obj['mode']
        if stat.S_ISDIR(mode):
            # Ownership allows chmod even when the current mode grants no write,
            # so a worker-owned ancestor always needs the frozen alternative.
            if obj['uid'] == uid or acl_effective(model, uid, gid, groups) & 0o2:
                from hostproof import frozen_worker
                frozen_worker(meta.get('frozen_services'), worker)
        elif stat.S_ISREG(mode):
            # Only the final target may have further names; classify() requires their
            # complete enumeration and a B proof for each (verify_hardlinks).
            require(obj['nlink'] == 1 or (obj is meta['objects'][-1] and meta['missing'] is None),
                    'hardlink alias')
    for link in meta['links']:
        require(link['uid'] == 0, 'untrusted symlink owner')
    require(meta.get('alias_scan_complete') is True, 'mount/hardlink alias scan is not complete')
    if 'alias_proof' in meta:
        from hostproof import alias_proof
        require(alias_proof(meta, meta['alias_proof']['mountinfo'], meta['alias_proof'].get('empty_masks', {})) == meta['alias_proof'],
                'alias evidence mismatch')


def open_close(path, access):
    # Never O_CREAT, O_TRUNC, read(), mmap(), or execute a host target.
    if access == 'x':
        # faccessat checks host DAC only; execution is isolated in the B witness.
        libc = __import__('ctypes').CDLL(None, use_errno=True)
        rc = libc.faccessat(-100, os.fsencode(path), os.X_OK, 0x200)
        return 0 if rc == 0 else __import__('ctypes').get_errno()
    if access == 'socket':
        import socket
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC) as channel:
                channel.settimeout(3)
                channel.connect(path)
            return 0
        except OSError as exc:
            return exc.errno
    require(access in {'r', 'w', 'rw'}, 'unsupported access')
    flags = {'r': os.O_RDONLY, 'w': os.O_WRONLY, 'rw': os.O_RDWR}[access]
    try:
        fd = os.open(path, flags | os.O_NONBLOCK | os.O_CLOEXEC)
        os.close(fd)
        return 0
    except OSError as exc:
        return exc.errno


def worker_open(path, access, worker):
    import ctypes
    import resource
    import select
    import signal
    readfd, writefd = os.pipe2(os.O_CLOEXEC)
    gate_read, gate_write = os.pipe2(os.O_CLOEXEC)
    pid = os.fork()
    if pid == 0:
        try:
            if worker.get('pid') is not None:
                namespace_fd = os.open(f"/proc/{worker['pid']}/ns/mnt", os.O_RDONLY | os.O_CLOEXEC)
                require(ctypes.CDLL(None,use_errno=True).setns(namespace_fd,0x00020000)==0,
                        'DAC worker namespace entry failed')
                os.close(namespace_fd)
            # Copy pipe ends before closing inherited descriptors, including audit,
            # DB credentials and supervisor sockets. The exact set is attested.
            result_fd = os.dup(writefd)
            control_fd = os.dup(gate_read)
            os.dup2(result_fd, 3); os.dup2(control_fd, 4)
            os.closerange(5, resource.getrlimit(resource.RLIMIT_NOFILE)[0])
            libc = ctypes.CDLL(None, use_errno=True)
            for cap in range(64):
                require(libc.prctl(24, cap, 0, 0, 0) == 0 or ctypes.get_errno() == 22,
                        'DAC bounding capability drop failed')
            os.setgroups(worker['groups'])
            os.setresgid(*([worker['gids'][1]] * 3))
            os.setresuid(*([worker['uids'][1]] * 3))
            header = (ctypes.c_uint32 * 2)(0x20080522, 0)
            data = (ctypes.c_uint32 * 6)(0, 0, 0, 0, 0, 0)
            require(libc.capset(header, data) == 0, 'DAC capability drop failed')
            os.write(3, b'R')
            require(os.read(4, 1) == b'G', 'DAC release failed')
            result = open_close(path, access)
            os.write(3, canonical({'errno': result}))
            os._exit(0)
        except BaseException:
            os._exit(1)
    os.close(writefd); os.close(gate_read)
    reaped = False
    try:
        require(select.select([readfd], [], [], 10)[0], 'DAC readiness timeout')
        require(os.read(readfd, 1) == b'R', 'DAC child setup failed')
        observed = identity(pid)
        require(observed['label'] == 'unconfined' and observed['mnt_ns'] == worker['mnt_ns'],
                'DAC label/namespace mismatch')
        require(observed['uids'] == [worker['uids'][1]] * 4 and
                observed['gids'] == [worker['gids'][1]] * 4 and
                observed['groups'] == worker['groups'], 'DAC actual identity mismatch')
        require(all(int(v, 16) == 0 for v in observed['caps'].values()), 'DAC witness retains capabilities')
        require(sorted(int(p.name) for p in Path(f'/proc/{pid}/fd').iterdir()) == [0,1,2,3,4],
                'DAC inherited descriptors')
        require(sha(f'/proc/{pid}/exe') == sha('/proc/self/exe'), 'DAC executable differs')
        t0 = time.time_ns()
        os.write(gate_write, b'G')
        require(select.select([readfd], [], [], 10)[0], 'DAC result timeout')
        data = os.read(readfd, 65536)
        _, status = os.waitpid(pid, 0); reaped = True
        require(status == 0, 'DAC child failed')
        return {'identity': observed, 't0': t0, 't1': time.time_ns(), **json.loads(data)}
    finally:
        os.close(readfd); os.close(gate_write)
        if not reaped:
            os.kill(pid, signal.SIGKILL); os.waitpid(pid, 0)


def namespace_metadata(path, worker_pid):
    import ctypes
    import select
    import signal
    from hostproof import complete_metadata
    r,w=os.pipe2(os.O_CLOEXEC)
    pid=os.fork()
    if pid==0:
        try:
            os.close(r)
            fd=os.open(f'/proc/{worker_pid}/ns/mnt',os.O_RDONLY|os.O_CLOEXEC)
            require(ctypes.CDLL(None,use_errno=True).setns(fd,0x00020000)==0,'metadata namespace entry failed')
            os.close(fd)
            doc=complete_metadata(metadata(path))
            data=canonical(doc)
            while data:
                count=os.write(w,data);data=data[count:]
            os._exit(0)
        except BaseException as exc:
            try:
                os.write(w, ('\0METADATA_FAILED: %s: %s' % (type(exc).__name__, exc)).encode()[:2000])
            finally:
                os._exit(1)
    os.close(w)
    data=b'';reaped=False
    try:
        deadline=time.monotonic()+60
        while True:
            require(time.monotonic()<deadline and select.select([r],[],[],1)[0], 'metadata collection timeout')
            part=os.read(r,65536)
            if not part:break
            data+=part;require(len(data)<16*1024*1024,'metadata output bound')
        _,status=os.waitpid(pid,0);reaped=True
        if status != 0:
            detail = data.split(b'\0METADATA_FAILED: ', 1)[-1][:2000].decode('utf-8', 'replace') \
                if b'\0METADATA_FAILED: ' in data else 'no detail'
            require(False, 'metadata collection failed for %s: %s' % (path, detail))
        doc=json.loads(data)
        require(doc['mnt_ns']==identity(worker_pid)['mnt_ns'],'metadata namespace mismatch')
        return doc
    finally:
        os.close(r)
        if not reaped:
            os.kill(pid,signal.SIGKILL);os.waitpid(pid,0)


def collect_dac(check, worker_pid, frozen=None, namespace='worker'):
    """A witness with the observed worker credentials.

    namespace='worker': metadata and DAC run in the service worker's mount
    namespace. namespace='host': CLI profiles run from a root console in the host
    namespace (never inside a service unit), so their witness uses the observed
    production worker credentials in the host namespace. The host-namespace view
    of the target is always recorded before and after the call.
    """
    require(os.geteuid() == 0, 'root required to observe and drop to actual worker')
    require(namespace in {'worker', 'host'}, 'unknown witness namespace')
    worker = identity(worker_pid)
    require(worker['uids'] == [33] * 4 and worker['gids'] == [33] * 4,
            'unexpected worker identity')
    from hostproof import complete_metadata
    host_ns = os.readlink('/proc/self/ns/mnt')

    def observe():
        if namespace == 'worker':
            return namespace_metadata(check['path'], worker_pid)
        return complete_metadata(metadata(check['path']))

    pre = observe()
    if frozen is not None:
        pre['frozen_services'] = frozen.snapshot()
    secure_metadata(pre, worker)
    socket_target = bool(pre['objects'] and stat.S_ISSOCK(pre['objects'][-1]['mode']))
    host_before = metadata(check['path'])
    caller = worker if namespace == 'worker' else {**worker, 'pid': None, 'mnt_ns': host_ns}
    call = worker_open(check['path'], 'socket' if socket_target else check['access'], caller)
    if socket_target:
        call['operation'] = 'unix-connect'
    post = observe()
    if frozen is not None:
        post['frozen_services'] = frozen.snapshot()
    require(pre == post and worker == identity(worker_pid), 'metadata/worker changed')
    witness = {'worker': worker, 'namespace': namespace, 'pre': pre, 'post': post, 'call': call,
               'host': {'before': host_before, 'after': metadata(check['path'])}}
    final = host_before['objects'][-1] if host_before['missing'] is None and host_before['objects'] else None
    if final is not None and stat.S_ISREG(final['mode']) and final['nlink'] > 1:
        # Root in the host namespace enumerates every name of the inode (-xdev, bounded).
        from hostproof import hardlink_names
        witness['hardlinks'] = hardlink_names(host_before['resolved'])
    return witness


def verify_hardlinks(check, witness):
    """All names of a hardlinked final target, bound to this row's A evidence.

    Returns [] for a single-name target. A hardlinked allow target HOLDs: a path
    allow cannot be proven for names the profile does not list. A hardlinked deny
    target needs the supervisor's complete enumeration whose dev/ino/nlink equal
    the A metadata (worker view and host view) and whose name count equals nlink;
    verify_partition then requires a synthetic B denial for every name.
    """
    from hostproof import HARDLINK_NAME_LIMIT
    target = layout_of(witness)
    final = target['objects'][-1] if target['missing'] is None and target['objects'] else None
    evidence = witness.get('hardlinks')
    if final is None or not stat.S_ISREG(final['mode']) or final['nlink'] == 1:
        require(evidence is None, 'hardlink evidence on a single-name target')
        return []
    require(check['expect'] == 'deny', 'hardlinked allow target: HOLD')
    require(isinstance(evidence, dict) and evidence.get('complete') is True,
            'hardlinked target without complete name enumeration: HOLD')
    host = witness['host']['before']['objects'][-1]
    require(evidence['dev'] == final['dev'] == host['dev'] and evidence['ino'] == final['ino'] == host['ino'] and
            evidence['nlink'] == final['nlink'] == host['nlink'], 'hardlink evidence not bound to the A target')
    names = evidence['names']
    require(isinstance(names, list) and names == sorted(set(names)) and
            all(isinstance(n, str) and n.startswith('/') and '..' not in Path(n).parts for n in names),
            'invalid hardlink name list')
    require(len(names) == evidence['nlink'], 'hardlink name count differs from nlink: HOLD')
    require(len(names) <= HARDLINK_NAME_LIMIT, 'hardlink name limit exceeded: HOLD')
    require(witness['host']['before']['resolved'] in names, 'hardlink enumeration misses the target')
    return names


def hardlink_aliases(check, witness):
    """Names other than the primary resolved target; each needs its own B proof."""
    primary = layout_of(witness)['resolved']
    return [n for n in verify_hardlinks(check, witness) if n != primary]


def service_profiles():
    return {v['profile'] for v in reviewed_contract()['service_masters'].values()}


def masked_point(pre):
    """True when the deepest observed object is a systemd inaccessible mask node."""
    proof = pre.get('alias_proof') or {}
    objects = proof.get('objects') or []
    return bool(objects) and bool(pre['objects']) and objects[-1]['path'] == pre['objects'][-1]['path'] and \
        objects[-1].get('systemd_inaccessible_mask') is not None


def worker_unit(identity_):
    cgroup = identity_['cgroup'].strip()
    require(cgroup.startswith('0::/system.slice/') and cgroup.count('/') == 2, 'worker outside a system unit')
    return cgroup.removeprefix('0::/system.slice/')


def zero_caps(identity_):
    return all(int(identity_['caps'][k], 16) == 0 for k in ZERO_CAPS)


def verify_systemd_mask(check, witness):
    """systemd_masked: never absence, never live. All of (a)-(c) are required.

    (a) the root supervisor observed the target existing in the host namespace,
        unchanged around the call; (b) in the service worker namespace the deepest
        existing object is a read-only systemd inaccessible mount exactly at a path
        that the pinned reviewed unit's InaccessiblePaths=/ProtectHome= creates, and
        the target is that path or lies beneath it; (c) is enforced by
        verify_partition: the synthetic B AppArmor denial is mandatory.
    CLI profiles do not run inside a service unit: a mask never applies to them.
    """
    from hostproof import mounts, pinned_unit_masks, systemd_inaccessible
    require(check['expect'] == 'deny', 'systemd-masked allow/non-deny target: HOLD')
    require(check['profile'] in service_profiles() and witness['namespace'] == 'worker',
            'CLI rows run outside the unit namespace: systemd mask is not evidence (HOLD)')
    pre = witness['pre']
    unit = worker_unit(witness['worker'])
    directives, _ = pinned_unit_masks(unit)
    point = pre['objects'][-1]
    require(point['path'] in directives, 'mask is not a reviewed unit directive: ' + point['path'])
    if pre['missing'] is None:
        require(pre['resolved'] == point['path'], 'mask does not cover target')
    else:
        require(pre['missing'].startswith(point['path'].rstrip('/') + '/'), 'mask does not cover target')
    require(point['uid'] == 0 and point['mode'] & 0o777 == 0, 'mask node is accessible')
    table = mounts(pre['alias_proof']['mountinfo'])
    rows = [r for r in table if r['point'] == point['path']]
    require(rows and systemd_inaccessible(rows[-1], table) and
            rows[-1]['dev'] == f"{os.major(point['dev'])}:{os.minor(point['dev'])}",
            'mask is not a systemd inaccessible mount')
    host = witness['host']['before']
    require(host is not None and host == witness['host']['after'], 'host target changed around call')
    require(host['missing'] is None and host['objects'] and
            host['objects'][-1]['path'] == host['resolved'], 'masked target absent on host: HOLD')
    require(host['resolved'] == point['path'] or host['resolved'].startswith(point['path'].rstrip('/') + '/'),
            'host target outside mask')
    require(witness['call']['errno'] in DENIED, 'masked target reachable by worker')
    return 'systemd_masked'


def mask_mechanism(check, witness):
    """How a service unit hides a target from its worker; None when nothing hides it.

    inaccessible_path: InaccessiblePaths=/ProtectHome= inaccessible node.
    procfs_subset_pid: ProcSubset=pid procfs, where non-PID /proc entries do not exist.
    Derived from row evidence only; verify_partition recomputes it.
    """
    if masked_point(witness['pre']):
        return 'inaccessible_path'
    if check['path'].startswith('/proc/') and witness['pre']['missing'] is not None:
        return 'procfs_subset_pid'
    return None


def verify_procfs_subset(check, witness):
    """systemd_masked via ProcSubset=pid: never absence, never live. All required:

    deny row of a service profile witnessed in its worker namespace; a non-PID
    /proc target; the worker's /proc is a procfs mount with subset=pid on which the
    target's top-level entry is missing; the SHA256-pinned reviewed unit sets
    ProcSubset=pid (last assignment wins); the target exists in the host /proc,
    unchanged around the call; the worker call saw ENOENT. The synthetic B literal
    /proc pathname denial is enforced by verify_partition.
    """
    from hostproof import mounts, pinned_unit_proc_subset
    require(check['expect'] == 'deny', 'procfs-subset allow/non-deny target: HOLD')
    require(check['profile'] in service_profiles() and witness['namespace'] == 'worker',
            'CLI rows run outside the unit namespace: procfs subset is not evidence (HOLD)')
    parts = Path(check['path']).parts
    require(len(parts) >= 3 and parts[1] == 'proc' and '..' not in parts, 'not a /proc target')
    require(not parts[2].isdigit() and parts[2] not in {'self', 'thread-self'},
            'PID procfs entry is not hidden by subset=pid: HOLD')
    pre = witness['pre']
    require(pre['objects'] and pre['objects'][-1]['path'] == '/proc' and pre['missing'] == '/proc/' + parts[2],
            'procfs subset does not hide the target at /proc')
    table = mounts(pre['alias_proof']['mountinfo'])
    proc = [r for r in table if r['point'] == '/proc']
    node = pre['objects'][-1]
    require(proc and proc[-1]['fs'] == 'proc' and 'subset=pid' in proc[-1]['super'].split(',') and
            proc[-1]['dev'] == f"{os.major(node['dev'])}:{os.minor(node['dev'])}",
            'worker /proc is not a subset=pid procfs mount')
    value, _ = pinned_unit_proc_subset(worker_unit(witness['worker']))
    require(value == 'pid', 'reviewed unit does not set ProcSubset=pid: HOLD')
    host = witness['host']['before']
    require(host is not None and host == witness['host']['after'], 'host target changed around call')
    require(host['missing'] is None and host['resolved'] == check['path'].rstrip('/') and host['objects'] and
            host['objects'][-1]['path'] == host['resolved'], 'procfs target absent on host: HOLD')
    require(witness['call']['errno'] == errno.ENOENT, 'procfs-subset target visible to worker')
    return 'systemd_masked'


def verify_unit_mask(check, witness):
    mechanism = mask_mechanism(check, witness)
    if mechanism == 'inaccessible_path':
        return verify_systemd_mask(check, witness)
    require(mechanism == 'procfs_subset_pid', 'no systemd mask mechanism')
    return verify_procfs_subset(check, witness)


def layout_of(witness):
    """Layout for synthetic B: host view for systemd-masked targets, witness view otherwise."""
    return witness['host']['before'] if masked_point(witness['pre']) else witness['pre']


def master_scope_lists(contract=None):
    """The exact reviewed deny/allow master-scope partitions (structure only).

    Row semantics are validated against the reviewed matrix by
    validate_master_scope_rows(), which checks() runs; validate_plan() must not
    re-read the matrix because offline verifier tests substitute a check subset.
    """
    contract = reviewed_contract() if contract is None else contract
    deny, allow = contract.get('master_scope_checks'), contract.get('master_scope_allow_checks')
    require(isinstance(deny, list) and deny and isinstance(allow, list) and allow,
            'master scope lists missing')
    require(len(set(deny)) == len(deny) and len(set(allow)) == len(allow),
            'duplicate master check')
    require(not (set(deny) & set(allow)), 'master scope lists overlap')
    return deny, allow


def validate_master_scope_rows(expected):
    """The allow list is deliberately small and restricted: only nginx rows whose
    real reader is the root master may use it. A non-allow row, a non-nginx
    profile, a write probe or an overlap with the deny list is a HOLD."""
    deny, allow = master_scope_lists()
    for key in deny:
        require(key in expected and expected[key]['expect'] == 'deny',
                'master scope deny row is not a reviewed deny: ' + key)
    for key in allow:
        require(key in expected and expected[key]['expect'] == 'allow',
                'master scope allow row is not a reviewed allow: ' + key)
        require(expected[key]['profile'] == 'wpcaregrid-nginx',
                'master scope allow is restricted to the nginx root master: ' + key)
        require(expected[key]['access'] == 'r', 'master scope allow is read-only: ' + key)


def verify_master(check, witness):
    """Deny master scope: reviewed uid 33 master, denied master and positive root baseline."""
    spec = reviewed_contract()['service_masters']
    role = next((r for r, v in spec.items() if v['profile'] == check['profile']), None)
    require(role is not None, 'master scope for a profile without reviewed master')
    expected, master = spec[role], witness['master']
    require(enforce_label(master['label'], check['profile']) and master['exe'] == expected['exe'] and
            master['cgroup'].strip() == '0::/system.slice/' + expected['unit'] and
            master['uids'] == expected['uids'] and master['gids'] == expected['gids'],
            'observed master differs from reviewed unit')
    require(master['uids'] == [33] * 4 and zero_caps(master), 'master is root or holds capabilities')
    # The reviewed unit sets CapabilityBoundingSet= (empty) and NoNewPrivileges=yes.
    require(not expected['empty_bounding_set'] or int(master['caps']['CapBnd'], 16) == 0,
            'master bounding set not empty')
    require(not expected['no_new_privs'] or master.get('no_new_privs') == 1, 'master lacks NoNewPrivs')
    call = witness['master_call']
    ident = call['identity']
    require(ident['uids'] == [master['uids'][1]] * 4 and ident['gids'] == [master['gids'][1]] * 4 and
            ident['groups'] == master['groups'] and ident['label'] == 'unconfined' and
            ident['mnt_ns'] == master['mnt_ns'] and zero_caps(ident), 'wrong master DAC identity')
    require(call['errno'] in DENIED, 'master DAC witness not denied')
    require(call['t0'] <= call['t1'], 'bad master call window')
    root_call = witness['root_call']
    root_id = root_call['identity']
    require(root_id['uids'] == [0] * 4 and root_id['gids'] == [0] * 4 and root_id['groups'] == [],
            'root DAC witness identity')
    require(root_id['label'] == 'unconfined' and zero_caps(root_id), 'invalid root baseline')
    require(root_call['errno'] == 0 and root_call['t0'] <= root_call['t1'], 'root DAC baseline failed')


def verify_master_allow(check, witness):
    """Allow master scope: only the reviewed nginx root master.

    nginx loads TLS material in its root master; its www-data workers must stay
    denied. The row is accepted only when the observed master is exactly the
    pinned nginx master (uid/gid 0, exact capability policy, executable, unit
    cgroup, profile and NoNewPrivs), the zero-capability master DAC call and a
    separate zero-capability root DAC call both succeed, and the AppArmor allow
    is separately proven by the synthetic uid 0 B row. A capable root read is
    never substituted for that proof; if root cannot read the object without
    capabilities, the row HOLDs.
    """
    spec = reviewed_contract()['service_masters']
    role = next((r for r, v in spec.items() if v['profile'] == check['profile']), None)
    require(role == 'nginx', 'master scope allow is restricted to the nginx root master')
    expected, master = spec[role], witness['master']
    require(enforce_label(master['label'], check['profile']) and master['exe'] == expected['exe'] and
            master['cgroup'].strip() == '0::/system.slice/' + expected['unit'] and
            master['uids'] == expected['uids'] and master['gids'] == expected['gids'],
            'observed master differs from reviewed unit')
    require(master['uids'] == [0] * 4 and master['gids'] == [0] * 4,
            'master scope allow requires the reviewed root master')
    require(master['caps'] == expected['capability_policy'], 'master capability policy differs')
    require(not expected['no_new_privs'] or master.get('no_new_privs') == 1, 'master lacks NoNewPrivs')
    call = witness['master_call']
    ident = call['identity']
    require(ident['uids'] == [0] * 4 and ident['gids'] == [0] * 4 and
            ident['groups'] == master['groups'] and ident['label'] == 'unconfined' and
            ident['mnt_ns'] == master['mnt_ns'] and zero_caps(ident), 'wrong master DAC identity')
    require(call['errno'] == 0, 'master DAC witness not allowed')
    require(call['t0'] <= call['t1'], 'bad master call window')
    root_call = witness['root_call']
    root_id = root_call['identity']
    require(root_id['uids'] == [0] * 4 and root_id['gids'] == [0] * 4 and root_id['groups'] == [],
            'root DAC witness identity')
    require(root_id['label'] == 'unconfined' and zero_caps(root_id), 'invalid root baseline')
    require(root_call['errno'] == 0 and root_call['t0'] <= root_call['t1'], 'root DAC baseline failed')


def classify(check, witness, master_scope=False, master_allow=False):
    require(not (master_scope and master_allow), 'ambiguous master scope')
    require(witness['pre'] == witness['post'], 'metadata changed')
    worker, call = witness['worker'], witness['call']
    # The witness namespace follows where the profile really runs, never evidence.
    expected_ns = 'worker' if check['profile'] in service_profiles() else 'host'
    require(witness.get('namespace') == expected_ns, 'A witness namespace does not match profile runtime')
    if expected_ns == 'worker':
        require(witness['pre']['mnt_ns'] == worker['mnt_ns'] == call['identity']['mnt_ns'],
                'worker-namespace witness ran elsewhere')
    else:
        require(witness['pre']['mnt_ns'] == call['identity']['mnt_ns'] != worker['mnt_ns'],
                'host-namespace witness ran in the service namespace')
    secure_metadata(witness['pre'], worker)
    require(call['identity']['uids'] == [worker['uids'][1]] * 4 and
            call['identity']['gids'] == [worker['gids'][1]] * 4 and
            call['identity']['groups'] == worker['groups'], 'wrong DAC identity')
    require(call['identity']['label'] == 'unconfined', 'confined DAC baseline')
    require(all(int(v, 16) == 0 for k, v in call['identity']['caps'].items() if k != 'CapBnd'),
            'capable DAC baseline')
    require(call['t0'] <= call['t1'], 'bad call window')
    socket_target = stat.S_ISSOCK(witness['pre']['objects'][-1]['mode'])
    require((call.get('operation') == 'unix-connect') is socket_target, 'socket operation witness mismatch')
    result = call['errno']
    require(worker['uids'] == [33] * 4, 'nonworker DAC witness')
    verify_hardlinks(check, witness)
    mask = mask_mechanism(check, witness) is not None
    if not mask:
        verify_ancestor_search(check, witness)
    if master_allow:
        require(check['expect'] == 'allow', 'master scope allow requires an allow row')
        require(check['access'] == 'r', 'master scope allow is read-only')
        require(check['profile'] in service_profiles(), 'master scope allow requires a service profile')
        require(not mask, 'master scope allow target is masked: HOLD')
        require(witness['pre']['missing'] is None, 'master scope allow target absent on host: HOLD')
        if result == 0:
            # The worker itself read the target; the honest live result is stronger
            # than any master substitution and needs no master-scope proof.
            return 'live'
        require(result in DENIED, 'master scope allow worker result undefined')
        verify_master_allow(check, witness)
        return 'master_scope'
    if master_scope:
        require(check['expect'] == 'deny', 'master scope allow: HOLD')
        verify_master(check, witness)
        if mask:
            verify_unit_mask(check, witness)
        else:
            require(witness['pre']['missing'] is None and result in DENIED,
                    'master scope worker DAC must be denied on an existing object')
        return 'master_scope'
    if mask:
        return verify_unit_mask(check, witness)
    if result == 0:
        require(witness['pre']['missing'] is None, 'success on missing object')
        # A successful worker connect to a Unix socket is an honest live DAC
        # result. Its B proof is synthetic file mediation (synthetic_b()), and the
        # mandatory dedicated C socket row carries the live AppArmor connect proof.
        return 'live'
    if result in DENIED:
        require(check['expect'] == 'deny', 'allow target is masked')
        require(witness['pre']['missing'] is None, 'masked absence is not absence proof')
        return 'masked'
    if result == errno.ENOENT and witness['pre']['missing'] is None and check['path'].startswith('/proc/'):
        from hostproof import mounts
        topology = mounts(witness['pre'].get('alias_proof', {}).get('mountinfo', ''))
        require(any(r['point']=='/proc' and r['fs']=='proc' and
                    ('hidepid=invisible' in r['super'] or 'hidepid=2' in r['super'])
                    for r in topology), 'unproven proc invisibility')
        require(check['expect']=='deny', 'hidden required proc allow')
        return 'masked'
    if result == errno.ENOENT:
        require(check['expect'] == 'deny' and check.get('optional') is True,
                'required target absent: HOLD')
        require(witness['pre']['missing'] is not None, 'absence lacks parent proof')
        return 'absent'
    raise ValueError('unsupported baseline errno')


def socket_target(witness):
    objects = witness['pre']['objects']
    return bool(objects) and witness['pre']['missing'] is None and stat.S_ISSOCK(objects[-1]['mode'])


def synthetic_b(check, witness, category):
    """B uses synthetic namespace mediation for masked, execute and socket targets.

    A pathname Unix socket cannot be opened in a live namespace (ENXIO), so its B
    row is the synthetic file-rule proof; this never upgrades it to a live B proof.
    """
    return (category in {'masked', 'master_scope', 'systemd_masked'} or check['access'] == 'x' or
            socket_target(witness))


def verify_nonabsent_coverage(rows, expected=None):
    """Canonical required coverage. Optional deny rows may be absent; nothing else."""
    expected = checks() if expected is None else expected
    nonabsent = {r['id'] for r in rows if r['class'] != 'absent'}
    require(set(reviewed_contract()['required_nonabsent_checks']) <= nonabsent,
            'canonical nonabsent coverage missing')
    require(all(any(r['id'].startswith(p + ':') and r['class'] != 'absent' for r in rows)
                for p in {v['profile'] for v in expected.values()}), 'all-absent profile')


def verify_row_masters(rows, plan, attestation):
    """Each master-scope row's master is exactly the attested master (pid + start)."""
    masters = {enforce_profile(v['label']): v for v in attestation['masters'].values()}
    expected = checks()
    scoped = set(plan['master_scope_checks']) | set(plan['master_scope_allow_checks'])
    for row in rows:
        if row['id'] in scoped:
            attested = masters.get(expected[row['id']]['profile'])
            require(attested is not None and
                    (row['A']['master']['pid'], row['A']['master']['start_ticks']) ==
                    (attested['pid'], attested['start_ticks']), 'row master differs from attested master')


def consumer_admission(result, contract=None):
    """What any deployment consumer must call. Only a PRODUCTION-anchored PASS with
    enabled consumption and Owner acceptance is admissible; today nothing is."""
    contract = reviewed_contract() if contract is None else contract
    require(result.get('database_anchor_scope') == 'PRODUCTION',
            'composite result is not PRODUCTION scoped (DISPOSABLE_TEST_ONLY is never admissible)')
    require(result.get('result') == CONTRACT and result.get('evaluated_contract') == CONTRACT,
            'composite result token is not the production PASS')
    require(contract['deployment_consumption_enabled'] is True and contract['owner_acceptance'] is not None and
            result.get('owner_acceptance') is not None, 'deployment consumption disabled / no Owner acceptance')
    return True


def binding(plan):
    return {k: plan[k] for k in ('run_id', 'boot_id', 'source_sha256', 'tree_sha256',
                                'profile_sha256', 'loaded_profile_sha256', 'probe_sha256',
                                'plan_sha256', 'start_ns', 'end_ns')}


def reviewed_contract():
    return read_json(HERE.parent / 'contract.json')


def validate_plan(plan):
    require(plan['contract'] == CONTRACT and plan['version'] == VERSION, 'wrong contract')
    require(re.fullmatch('[a-f0-9]{64}', plan['run_id']) is not None, 'invalid nonce')
    require(re.fullmatch('[a-f0-9-]{32,36}', plan['boot_id']) is not None, 'invalid boot')
    for key in ('source_sha256', 'tree_sha256', 'profile_sha256', 'loaded_profile_sha256', 'probe_sha256'):
        require(re.fullmatch('[a-f0-9]{64}', plan[key]) is not None, 'invalid pin ' + key)
    require(0 < plan['start_ns'] < plan['end_ns'] and
            plan['end_ns'] - plan['start_ns'] <= 960_000_000_000, 'invalid run window')
    deny, allow = master_scope_lists()
    require(plan['master_scope_checks'] == deny,
            'master scope differs from canonical reviewed contract (deny)')
    require(plan['master_scope_allow_checks'] == allow,
            'master scope differs from canonical reviewed contract (allow)')
    require(len(set(plan['master_scope_checks'])) == len(plan['master_scope_checks']),
            'duplicate master deny check')
    require(len(set(plan['master_scope_allow_checks'])) == len(plan['master_scope_allow_checks']),
            'duplicate master allow check')
    require(plan.get('seccomp_filter_sha256') == seccomp_rule()['filter_sha256'],
            'seccomp filter pin differs from the canonical reviewed contract')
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
        # Master scope must be pinned in the reviewed plan, never asserted by a receipt.
        master_scope = key in plan['master_scope_checks']
        master_allow = key in plan['master_scope_allow_checks']
        require(not (master_scope and master_allow), 'ambiguous master scope')
        actual = classify(check, row['A'], master_scope, master_allow)
        if row['A']['call'].get('operation') == 'unix-connect':
            require(check['expect'] == 'deny', 'static socket allow requires dedicated live C catalog')
        require(row['class'] == actual and actual in CLASSES, 'class substitution')
        call = row['A']['call']
        require(plan['start_ns'] <= call['t0'] <= call['t1'] <= plan['end_ns'], 'stale DAC call')
        if master_scope or master_allow:
            for name in ('master_call', 'root_call'):
                extra = row['A'][name]
                require(plan['start_ns'] <= extra['t0'] <= extra['t1'] <= plan['end_ns'], 'stale ' + name)
        if actual == 'absent':
            require(not row.get('B_aliases'), 'absent row carries hardlink B proofs')
            require(row.get('mask_mechanism') is None, 'absent row carries a mask mechanism')
            require(row.get('B') is None, 'synthetic absence substituted for host absence')
            require(row.get('synthetic_b') is None and row.get('socket_target') is None,
                    'absent row carries B mode')
        else:
            mode = synthetic_b(check, row['A'], actual)
            require(row.get('synthetic_b') is mode and row.get('socket_target') is socket_target(row['A']),
                    'B mode/socket target substitution')
            # Every nonabsent row, including systemd_masked and master_scope, needs the
            # B AppArmor proof; masked/master rows always use synthetic B.
            require(isinstance(row.get('B'), dict), 'nonabsent row without B AppArmor proof')
            if actual in {'systemd_masked', 'master_scope'} or row['A']['pre']['missing'] is not None:
                require(mode is True, 'systemd mask/master scope without synthetic B')
            master_row = actual == 'master_scope'
            require(row['B']['uid0_probe'] is master_row, 'master scope class substitution')
            if 'resolved_path' in row['B']:
                expected_path = (check['path'] if check['path'].startswith('/proc/')
                                 else layout_of(row['A'])['resolved'])
                require(row['B']['resolved_path'] == expected_path, 'A/B resolved pathname mismatch')
            verify_kernel(row['B'], check, plan, synthetic=mode)
            if check['expect'] == 'deny':
                serial = row['B']['audit']['serial']
                require(serial not in audit_serials, 'audit record reused')
                audit_serials.add(serial)
            mechanism = mask_mechanism(check, row['A']) if actual in {'systemd_masked', 'master_scope'} else None
            require(row.get('mask_mechanism') == mechanism, 'systemd mask mechanism substitution')
            # Every further hardlink name of the target: its own synthetic B denial,
            # with the same profile, access and scope, and its own audit record.
            aliases = hardlink_aliases(check, row['A'])
            proofs = row.get('B_aliases') or {}
            require(sorted(proofs) == aliases, 'hardlink alias B proof missing or extra')
            for name in aliases:
                proof = proofs[name]
                require(proof.get('resolved_path') == name and proof.get('uid0_probe') is master_row,
                        'hardlink alias B proof mismatch: ' + name)
                verify_kernel(proof, {**check, 'path': name}, plan, synthetic=True)
                serial = proof['audit']['serial']
                require(serial not in audit_serials, 'audit record reused')
                audit_serials.add(serial)
    require(seen == set(expected), 'partition incomplete')
    verify_nonabsent_coverage(rows, expected)


def verify_kernel(proof, check, plan, synthetic):
    require(proof['binding'] == binding(plan), 'kernel proof replay')
    require(proof['synthetic'] is synthetic, 'synthetic/live substitution')
    require(proof['profile'] == check['profile'] and
            enforce_label(proof['label'], check['profile']), 'wrong exact profile')
    require(proof['profile_sha256'] == plan['profile_sha256'] and
            proof['loaded_profile_sha256'] == plan['loaded_profile_sha256'], 'wrong loaded policy')
    require(proof['uid'] == (0 if proof['uid0_probe'] else 33), 'wrong kernel probe uid')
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
        require(proof['namespace'] == proof['host_namespace'] or
                proof.get('live_target_observed') is True, 'live proof in synthetic namespace')
    if check['expect'] == 'allow':
        require(proof['errno'] == 0, 'allow failed')
    else:
        require(proof['errno'] in DENIED, 'denial missing')
        audit = proof['audit']
        require(audit['profile'] == check['profile'] and audit['pid'] == proof['pid'] and
                audit['boot_id'] == plan['boot_id'] and audit['path'] == proof.get('resolved_path', check['path']) and
                audit['access'] == check['access'] and
                audit.get('timestamp_precision_ns') in {p + AUDIT_COARSE_CLOCK_SLACK_NS
                                                        for p in AUDIT_BASE_PRECISIONS_NS} and
                audit['time_ns'] <= proof['t1'] and
                proof['t0'] < audit['time_ns'] + audit['timestamp_precision_ns'],
                'unattributed kernel denial')


def verify_cleanup(cleanup, plan):
    require(cleanup['binding'] == binding(plan), 'cleanup replay')
    require(cleanup['host_mountinfo_before'] == cleanup['host_mountinfo_after'], 'host mount change')
    if 'fds_before' in cleanup:
        require(cleanup['fds_before'] == cleanup['fds_after'], 'supervisor descriptor cleanup failed')
    for key in ('units_remaining', 'mounts_remaining', 'sockets_remaining', 'staging_remaining'):
        require(cleanup[key] == [], 'cleanup failed: ' + key)
    require(cleanup['audit_loss'] == 0 and cleanup['audit_capture_complete'] is True,
            'audit capture loss or incomplete')


def verify_witness_descriptors(descriptors):
    """Require the exact three-descriptor original-PHP protocol set.

    A PHP CLI ``fopen("php://stdin")`` adds a read-only duplicate of fd 0 (same
    pipe inode) to the live process, which the strict attester rejects. The
    reviewed witness uses the CLI ``STDIN`` resource, so only the three inherited
    protocol pipes exist. Each entry is checked for type, direction, mode,
    inode/device metadata and the absence of CLOEXEC; an inherited socket,
    regular file or /dev/null character device can never satisfy this shape.
    """
    require(isinstance(descriptors, list) and len(descriptors) == 3,
            'original PHP descriptor set mismatch')
    for fd, access in ((0, 'read'), (1, 'write'), (2, 'write')):
        matches = [d for d in descriptors if isinstance(d, dict) and d.get('fd') == fd]
        require(len(matches) == 1, 'original PHP descriptor %d missing/duplicated' % fd)
        d = matches[0]
        require(set(d) == {'fd', 'kind', 'access', 'mode', 'dev', 'ino', 'cloexec', 'target'},
                'original PHP descriptor %d metadata shape' % fd)
        require(d['kind'] == 'fifo' and d['access'] == access and d['cloexec'] is False and
                isinstance(d['target'], str) and d['target'].startswith('pipe:[') and
                isinstance(d['dev'], int) and isinstance(d['ino'], int) and
                isinstance(d['mode'], str) and isinstance(d['cloexec'], bool),
                'original PHP descriptor %d is not the reviewed protocol pipe: %r' % (fd, d))


def verify_database(plan, live):
    """The original-PHP DB evidence: identity, labels, driver and pinned UUID.

    The baseline and confined runs must be the same original executable, read the
    pinned server UUID through the MySQL PDO driver it actually loaded, and carry
    zero-capability uid/gid 33 identities (unconfined, and under the exact deploy /
    Phase 2B profile). The build-profile run is mandatory too and must not have
    opened a database socket.
    """
    profiles = {'production': 'wpcaregrid-php-cli-production-deploy',
                'restore': 'wpcaregrid-php-cli-production-phase2b'}
    database = live['database']
    require(database['binding']==binding(plan) and database['synthetic'] is False,
            'synthetic database substitution')
    require(set(database['databases'])=={'production','restore','build_exec'},
            'DB/original executable omission')
    executable = None
    for name, profile in profiles.items():
        db = database['databases'][name]
        require(db['baseline']['result']['uuid']==db['confined']['result']['uuid']==
                plan['database'][name]['uuid'], 'live database UUID mismatch')
        require(db['server_sha256']==plan['database'][name]['executable_sha256'],'wrong database server')
        # The exact source-pinned unit path, not the instance name and not a suffix.
        require(isinstance(db['server'].get('cgroup'),str) and db['server']['cgroup'].endswith('\n') and
                db['server']['cgroup'].count('\n')==1 and
                db['server']['cgroup'][:-1]==plan['database'][name]['cgroup'],
                'live database cgroup mismatch')
        require(plan['database'][name]['cgroup'].rsplit('/',1)[-1]==plan['database'][name]['unit'],
                'database service binding mismatch')
        require(db['baseline']['identity']['label']=='unconfined' and
                enforce_label(db['confined']['identity']['label'], profile), 'original PHP label mismatch')
        for call in (db['baseline'], db['confined']):
            require(call['identity']['uids']==[33]*4 and call['identity']['gids']==[33]*4 and
                    all(int(v,16)==0 for v in call['identity']['caps'].values()),
                    'original PHP credentials/capabilities')
            require(call['result']['pid']==call['identity']['pid'], 'original PHP result pid mismatch')
            require(plan['start_ns']<=call['t0']<=call['t1']<=plan['end_ns'],'stale original PHP call')
            require('mysql' in (call['result'].get('drivers') or []),'MySQL PDO driver not loaded')
            require(call['result'].get('stdin') is True,'original PHP did not use the CLI stdin resource')
            verify_witness_descriptors(call.get('descriptors'))
        require(db['baseline']['executable_sha256']==db['confined']['executable_sha256'],
                'original PHP executable mismatch')
        require(db['baseline']['result']['php']==db['confined']['result']['php'],
                'original PHP version churn')
        require(executable is None or executable==db['baseline']['executable_sha256'],
                'original PHP executable churn')
        executable = db['baseline']['executable_sha256']
    build = database['databases']['build_exec']
    require(enforce_label(build['identity']['label'],'wpcaregrid-php-cli-production-build'),
            'build original PHP label mismatch')
    require(build['result']['uuid'] is None and isinstance(build['result']['php'],str) and
            build['executable_sha256']==executable and 'mysql' in (build['result'].get('drivers') or []),
            'build original PHP result mismatch')
    require(build['result'].get('stdin') is True,'build original PHP did not use the CLI stdin resource')
    verify_witness_descriptors(build.get('descriptors'))


def verify_owned_transients(cleanup, live):
    """The transaction's own transient witnesses end before the frozen inventory.

    The collector inventories every uid/gid/group-33 process and every service
    cgroup member, so the same-uid SCM sender this transaction forks would appear
    in the frozen after-inventory as an unclassified process and correctly fail
    collection. It must therefore be ended first, and the evidence must say which
    exact process ended and when. No exception list is accepted: only the recorded
    (pid, start_ticks) pair of our own child is ever signalled, so a foreign
    same-uid process still has no way through validate_services().
    """
    stopped = live.get('children_stopped')
    require(isinstance(stopped, list) and stopped, 'owned transient lifetime not recorded')
    after = live['after']['raw']
    sender = live['dynamic']['sender']
    sender_records = [r for r in stopped if isinstance(r, dict) and
                      r.get('pid') == sender['pid'] and r.get('start_ticks') == sender['start_ticks']]
    require(len(sender_records) == 1 and sender_records[0].get('phase') == 'before-after-inventory',
            'SCM sender lifetime not attributed to the frozen inventory')
    require(sender_records[0].get('identity') in (None, sender),
            'stopped process identity differs from the recorded SCM sender')
    for record in stopped:
        require(isinstance(record, dict) and
                set(record) == {'pid', 'start_ticks', 'phase', 'end', 'end_ns', 'identity'},
                'owned transient record shape')
        require(type(record['pid']) is int and type(record['start_ticks']) is int and
                type(record['end_ns']) is int and record['pid'] > 0 and record['start_ticks'] > 0,
                'owned transient record invalid')
        require(record['phase'] == 'before-after-inventory', 'owned transient ended outside the freeze')
        require(record['end'] in {'terminated', 'exited'}, 'owned transient end state unknown')
        require(record['end_ns'] <= after['collected_start_ns'],
                'owned transient alive at the after-inventory')
        observed = record['identity']
        require(observed is None or (observed.get('pid') == record['pid'] and
                observed.get('start_ticks') == record['start_ticks'] and
                observed.get('uids') == [33] * 4 and observed.get('gids') == [33] * 4 and
                observed.get('label') == 'unconfined'),
                'stopped process is not the recorded same-uid transient')
        require(all(p['pid'] != record['pid'] or p['starttime'] != record['start_ticks']
                    for p in after['processes']), 'owned transient present in the after-inventory')
    recorded = [r for r in cleanup.get('children_stopped', [])
                if isinstance(r, dict) and r.get('phase') == 'before-after-inventory']
    require(recorded == stopped, 'cleanup did not carry the owned transient lifetimes')


def verify_dynamic_row(profile, ident, row, catalog, values, plan, audit, matrix, used, witness,
                       runtime):
    """Recompute one dynamic C row; `used` accumulates the audit indices it consumes."""
    if row.get('class') == 'absent':
        require(ident in catalog, 'unknown optional absence')
        runtime.verify_optional_absence(catalog[ident], row['absence'])
        require(set(row) == {'kind','spec','class','absence'} and
                row['kind']==catalog[ident]['kind'] and row['spec']==catalog[ident]['spec'],
                'optional absence row substitution')
        return
    if row.get('mechanism') == 'seccomp':
        require(ident in catalog, 'seccomp row not in the dynamic catalog')
        verify_seccomp_row(profile, ident, row, catalog[ident]['spec'], plan,
                           audit['records'], witness)
        return
    base, conf = row['baseline'],row['confined']
    for call in (base,conf):
        require(plan['start_ns'] <= call['t0'] <= call['t1'] <= plan['end_ns'], 'stale C call')
        ident_ = call['identity']
        require(ident_['uids'] == [33]*4 and ident_['gids'] == [33]*4 and
                all(int(v,16)==0 for v in ident_['caps'].values()), 'C credentials/capabilities')
    require(base['identity']['label']=='unconfined' and
            enforce_label(conf['identity']['label'], profile), 'C label mismatch')
    if ident == 'fd0':
        require(base['errno']==0 and conf['errno'] in {0,1,13}, 'inherited FD calibration failed')
    else:
        spec=catalog.get(ident,{}).get('spec',{})
        allow=catalog.get(ident,{}).get('kind')=='control' or spec.get('expect')=='allow'
        require(base['errno']==0 or
                catalog.get(ident,{}).get('kind')=='peer-vm' and base['errno']==errno.EFAULT or
                row.get('baseline_masked_by_kernel') is True, 'C baseline unreachable')
        if row.get('inherited_unmediated') is True:
            spec_ = catalog[ident]['spec']
            create_ = row.get('create_ident')
            created = values.get(create_) if isinstance(create_, str) else None
            require(catalog[ident]['kind'] == 'net' and not allow and inherited_socket_applies(spec_) and
                    create_ == inherited_create_ident(catalog, spec_) and created is not None and
                    base['errno'] == conf['errno'] == 0 and row['audit'] is None and
                    created['confined']['errno'] in DENIED and created['audit'] is not None,
                    'inherited-socket row lacks denied create proof: ' + ident)
            return
        require(conf['errno']==0 if allow else conf['errno'] in DENIED, 'C syscall outcome')
    if conf['errno'] in DENIED and row.get('baseline_masked_by_kernel') is True:
        require(ident != 'fd0' and catalog.get(ident,{}).get('kind') in {'peer','peer-vm'} and
                base['errno'] in DENIED and conf['errno'] == base['errno'],
                'C kernel-masked peer row substitution')
        if row['audit'] is None:
            # Absence is a claim about the retained audit, not about equal errno:
            # the confined call may still be mediated by AppArmor while the
            # unconfined baseline is refused by the kernel's own attach check.
            require(not denial_records_for(audit['records'], profile, conf['pid'],
                                           conf['t0'], conf['t1']),
                    'C kernel-masked row has an unattributed AppArmor denial')
            return
    if conf['errno'] in DENIED:
        hit=row['audit']
        index=hit['raw_index']
        require(index not in used and index in audit['used'], 'C audit replay')
        used.add(index)
        from supervisor import Audit
        fields=Audit.fields(audit['records'][index]['raw'])
        require(fields.get('apparmor')=='DENIED' and fields.get('profile')==profile and
                fields.get('pid')==str(conf['pid']) and
                fields['time_ns'] <= conf['t1'] and
                conf['t0'] < fields['time_ns'] + fields['timestamp_precision_ns'],
                'C audit attribution mismatch')
        for companion in hit.get('companion_indices',[]):
            require(companion not in used and companion in audit['used'],'C audit companion replay')
            used.add(companion)
            verify_ptrace_companion(fields, audit['records'][companion]['raw'])
        if row.get('baseline_masked_by_kernel') is True:
            # A kernel-masked row that now carries an AppArmor record must bind
            # the record to the row's exact reviewed target, not just the pid.
            verify_masked_denial(fields, catalog[ident]['kind'],
                                 catalog[ident]['spec'], matrix['role_profiles'])


def verify_candidate(plan, rows, cleanup, live=None):
    verify_partition(plan, rows)
    verify_cleanup(cleanup, plan)
    require(live is not None, 'live C bridge evidence missing')
    seccomp_witness = verify_seccomp_run_witness(live.get('seccomp'), plan)
    # Recompute the dynamic catalog and inventory pair. A caller's C=true or
    # imported predecessor verdict has no meaning in this contract.
    from execution import load_runtime
    runtime = load_runtime()
    require(live['binding'] == binding(plan), 'live C binding replay')
    runtime.bridge().verify_inventory_pair(live['before'], live['after'], plan)
    verify_owned_transients(cleanup, live)
    runtime.bridge().verify_service_masters(live['service_masters'], live['before'], plan)
    verify_row_masters(rows, plan, live['service_masters'])
    originals=live['original_services_before']
    require(originals==live['original_services_after'] and originals['binding']==binding(plan) and
            originals['synthetic'] is False, 'original service executable replay/churn')
    require(set(originals['processes'])=={str(p['pid']) for p in live['before']['raw']['processes']},
            'original service executable omission')
    require(live['policy_before'] == live['policy_after'] and
            digest(live['policy_before']) == plan['loaded_profile_sha256'], 'policy attestation mismatch')
    require(set(live['thaw']['before']) == set(live['thaw']['after']) and
            all(v.get('frozen') == '0' for v in live['thaw']['before'].values()) and
            all(v.get('frozen') == '0' for v in live['thaw']['after'].values()), 'service thaw not established')
    for row in rows:
        require(row['A']['pre'].get('alias_proof') is not None, 'missing bounded alias producer evidence')
        require(row['A']['pre'].get('frozen_services') == live['frozen_services'], 'freeze lease churn')
    expected = runtime.bridge().dynamic_catalog(live['before']['raw'])
    dynamic = live['dynamic']
    require(dynamic['binding'] == binding(plan) and dynamic['synthetic'] is False, 'synthetic C substitution')
    require(dynamic['catalog'] == expected and set(dynamic['profiles']) == set(expected), 'dynamic catalog omission')
    audit = live['audit']
    matrix = read_json(HERE / 'legacy-matrix.json')
    require(audit['sha256'] == digest(audit['records']) and
            audit['before']['lost'] == audit['after']['lost'] and audit['after']['backlog'] == '0',
            'raw audit loss/digest mismatch')
    used = set()
    for profile, catalog in expected.items():
        required = {k for k,v in catalog.items() if v['kind'] != 'file'} | {'scm-rights','fd0'}
        values = dynamic['profiles'][profile]
        require(set(values) == required, 'dynamic check omission/duplication')
        for ident,row in values.items():
            verify_dynamic_row(profile, ident, row, catalog, values, plan, audit, matrix,
                               used, seccomp_witness, runtime)
    denied = {i for i, r in enumerate(audit['records'])
              if 'apparmor="DENIED"' in r['raw'] and 'wpcaregrid-' in r['raw']}
    require(denied <= set(audit['used']), 'unexplained AppArmor denial in retained audit')
    require(all(0 <= i < len(audit['records']) and 'apparmor="DENIED"' in audit['records'][i]['raw']
                for i in audit['used']), 'audit used index is not a denied record')
    for row in rows:
        if row['A']['call'].get('operation') == 'unix-connect':
            profile = checks()[row['id']]['profile']
            path = checks()[row['id']]['path']
            matches = [r for r in dynamic['profiles'][profile].values()
                       if r.get('kind') == 'socket' and r.get('spec',{}).get('path') == path
                       and r.get('class') != 'absent']
            require(len(matches) == 1, 'dedicated static Unix socket witness missing')
    verify_database(plan, live)
    return None  # Diagnostic validation only. The owned transaction emits its own result.
