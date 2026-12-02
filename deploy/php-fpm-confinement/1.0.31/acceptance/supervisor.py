"""Root external supervisor. Receipts are derived from kernel/proc observations."""
import ctypes
import errno
import importlib.util
import json
import os
from pathlib import Path
import resource
import select
import signal
import socket
import struct
import subprocess
import time
from composite import (AUDIT_BASE_PRECISIONS_NS, AUDIT_COARSE_CLOCK_SLACK_NS, HERE, STACK_PREFIX, binding,
                       canonical, digest, exclusive_json, identity, require, sha)
import seccomp as _seccomp

# A ptrace denial is one kernel event with two audit records (one per side of the
# access check). Same-profile probes match both records directly; a cross-profile
# peer probe reports the actor's mask on the actor profile and the complementary
# mask on the peer profile, so the second record must be consumed as a companion.
PTRACE_PAIR_MASKS = ({'read', 'readby'}, {'trace', 'tracedby'})


def namespace_module():
    spec = importlib.util.spec_from_file_location('namespace_producer', HERE / 'namespace-producer.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Audit:
    def __init__(self):
        self.sock = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW | socket.SOCK_CLOEXEC, 9)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8 * 1024 * 1024)
        self.sock.bind((0, 1))  # AUDIT_NLGRP_READLOG, kernel multicast, never audit daemon
        self.sock.setblocking(False)
        self.records, self.used = [], set()
        self.before = self.status()
        require(self.before.get('enabled') in {'1', '2'} and int(self.before.get('pid', '0')) > 0,
                'audit daemon inactive')
        self.drain()  # Capture begins before any probe; preexisting events cannot match fresh PIDs/times.

    @staticmethod
    def status():
        p = subprocess.run(['auditctl', '-s'], capture_output=True, check=True, timeout=10)
        require(not p.stderr, 'audit status diagnostics')
        fields = dict(line.split(None, 1) for line in p.stdout.decode().splitlines())
        require({'lost', 'backlog', 'enabled', 'pid'} <= fields.keys(), 'incomplete audit status')
        return fields

    def drain(self):
        while True:
            try:
                data, _, flags, address = self.sock.recvmsg(1024 * 1024)
            except BlockingIOError:
                return
            require(address[0] == 0 and not flags & socket.MSG_TRUNC, 'untrusted/truncated audit packet')
            at = 0
            while at < len(data):
                require(len(data) - at >= 16, 'truncated netlink header')
                size, kind, _, _, sender = struct.unpack_from('IHHII', data, at)
                require(size >= 16 and at + size <= len(data) and sender == 0, 'bad kernel audit frame')
                require(kind not in {2, 4}, 'audit netlink error/overrun')
                self.records.append({'type': kind, 'raw': data[at + 16:at + size].rstrip(b'\0').decode('ascii'),
                                     'received_ns': time.time_ns()})
                at += (size + 3) & ~3
                require(len(self.records) <= 200000, 'audit capture bound exceeded')

    @staticmethod
    def fields(raw):
        import re
        result = {}
        for m in re.finditer(r'(\w+)=("[^"]*"|[^\s]+)', raw):
            key, value = m[1], m[2]
            require(key not in result, 'duplicate audit field')
            result[key] = value.strip('"')
        stamp = re.search(r'audit\((\d+)\.(\d+):(\d+)\)', raw)
        require(stamp is not None, 'audit timestamp absent')
        require(3 <= len(stamp[2]) <= 9, 'unsupported audit timestamp precision')
        base = 10 ** (9-len(stamp[2]))
        require(base in AUDIT_BASE_PRECISIONS_NS, 'unsupported audit timestamp precision')
        require(time.clock_getres(5) * 10**9 <= AUDIT_COARSE_CLOCK_SLACK_NS,  # CLOCK_REALTIME_COARSE
                'coarse realtime clock resolution exceeds the audit window bound')
        result['timestamp_precision_ns'] = base + AUDIT_COARSE_CLOCK_SLACK_NS
        result['time_ns'] = int(stamp[1]) * 10**9 + int(stamp[2].ljust(9, '0'))
        result['serial'] = ':'.join(stamp.groups())
        return result

    @staticmethod
    def unstack(label):
        """Profile name of an exact `unconfined//&profile` stack, else the label unchanged."""
        return label[len(STACK_PREFIX):] if isinstance(label, str) and label.startswith(STACK_PREFIX) else label

    @classmethod
    def denial_summary(cls, raw):
        """Allow-listed audit fields for diagnostics. Unparsable records stay opaque.

        Never echo the raw line: a diagnostic may be printed or retained, so only the
        kernel fields that name this event's profile, pid and target are copied.
        """
        try:
            fields = cls.fields(raw)
        except ValueError:
            return {'fields': 'unparsable'}
        summary = {k: fields.get(k) for k in ('apparmor', 'operation', 'class', 'profile', 'pid', 'comm',
                                              'name', 'requested_mask', 'denied_mask', 'peer', 'serial')
                   if fields.get(k) is not None}
        summary['time_ns'] = fields['time_ns']
        return summary

    def wait_for_pid_denial(self, profile, pid, timeout=3.0):
        """Audit records reach the multicast socket asynchronously; wait (bounded) until at least one
        DENIED record for this exact profile and pid has been captured. Attribution is unchanged:
        the caller still requires an exact, single, in-window, constraint-matching record."""
        deadline = time.monotonic() + timeout
        while True:
            self.drain()
            for record in self.records:
                raw = record['raw']
                if 'apparmor="DENIED"' in raw and ' pid=%s ' % pid in raw and 'profile="%s"' % profile in raw:
                    return True
            if time.monotonic() >= deadline:
                return False
            select.select([self.sock] if getattr(self, 'sock', None) is not None else [], [], [], .02)

    def absence(self, profile, pid, t0, t1, timeout=3.0):
        """Prove that no AppArmor denial exists for one pid/profile.

        A seccomp denial happens before any LSM hook, so a correct seccomp row
        has no AppArmor record at all. Absence is asserted only after a bounded
        wait for asynchronous delivery; the retained raw audit is re-checked by
        verify_candidate, independently of this claim. Both the direct profile
        and the converted `unconfined//&profile` stack form count as a record.
        """
        labels = ('profile="%s"' % profile, 'profile="unconfined//&%s"' % profile)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.drain()
            if any('apparmor="DENIED"' in record['raw'] and ' pid=%s ' % pid in record['raw'] and
                   any(label in record['raw'] for label in labels) for record in self.records):
                break
            select.select([self.sock] if getattr(self, 'sock', None) is not None else [], [], [], .02)
        self.drain()
        hits = []
        for record in self.records:
            if 'apparmor="DENIED"' not in record['raw']:
                continue
            if ' pid=%s ' % pid not in record['raw'] or not any(label in record['raw'] for label in labels):
                continue
            hits.append(record)
        require(not hits, 'AppArmor record present for a seccomp-only call: profile=%s pid=%s' % (profile, pid))
        return {'profile': profile, 'pid': pid, 'window': [t0, t1], 'matched': 0,
                'records': len(self.records), 'waited_ns': int(timeout * 1e9)}

    def denial(self, profile, pid, path, access, t0, t1, boot, operations=None, peer=None, constraints=None, aliases=None):
        self.wait_for_pid_denial(profile, pid)
        self.drain()
        hits = []
        for i, record in enumerate(self.records):
            if 'apparmor="DENIED"' not in record['raw']:
                continue
            f = self.fields(record['raw'])
            # Audit timestamps have millisecond precision on some kernels. Include
            # the containing millisecond, with PID/start attested before release.
            if (f.get('profile') == profile and f.get('pid') == str(pid) and
                    f['time_ns'] <= t1 and t0 < f['time_ns'] + f['timestamp_precision_ns']):
                if constraints is not None:
                    require(f.get('operation') in constraints, 'unrecognized audit operation')
                    for key,value in constraints[f['operation']].items():
                        if key == '_any':
                            # Alternatives: at least one (field, allowed-values) pair must match exactly.
                            require(any(f.get(k) in v for k, v in value),
                                    'audit field substitution: none of %s matched' % ([k for k, _ in value],))
                            continue
                        require(f.get(key) in value if isinstance(value,(set,list,tuple)) else f.get(key)==value,
                                'audit field substitution: %s=%r not in %r' % (
                                    key, f.get(key), sorted(value) if isinstance(value,(set,list,tuple)) else value))
                if operations is not None:
                    require(f.get('operation') in operations, 'audit operation substitution')
                if peer is not None:
                    require(f.get('peer') == peer, 'audit peer substitution')
                if path is not None:
                    names = aliases if aliases is not None else {path}
                    require(path in names and 1 <= len(names) <= 4 and
                            all(n.startswith('/') and '..' not in Path(n).parts for n in names),
                            'invalid declared audit aliases')
                    require(f.get('name') in names, 'audit names different target')
                    if access in {'r','w','rw','x'}:
                        mask = f.get('denied_mask', '')
                        require((mask == 'x' if access == 'x' else bool(mask) and set(mask) <= set(access)),
                                'audit denied different access')
                hits.append((i, f))
        if len(hits) not in {1, 2}:
            near = []
            for record in self.records:
                if 'apparmor=' not in record['raw']:
                    continue
                f = self.fields(record['raw'])
                if t0 - 2 * 10**9 <= f['time_ns'] <= t1 + 5 * 10**9 or f.get('pid') == str(pid):
                    near.append({k: f.get(k) for k in ('apparmor', 'operation', 'profile', 'pid', 'name',
                                                       'requested_mask', 'denied_mask', 'info', 'time_ns')})
            require(False, 'missing/ambiguous per-call kernel denial: hits=%d expected profile=%s pid=%s '
                    'path=%s access=%s window=[%d,%d] records=%d nearby=%s' % (
                        len(hits), profile, pid, path, access, t0, t1, len(self.records),
                        json.dumps(near[-12:], sort_keys=True)))
        if len(hits)==2:
            fields=[f for _,f in hits]
            require(fields[0].get('serial')==fields[1].get('serial') and
                    all(f.get('operation')=='ptrace' and f.get('requested_mask')==f.get('denied_mask')
                        for f in fields) and
                    {f.get('requested_mask') for f in fields} in ({'read','readby'},{'trace','tracedby'}) and
                    fields[0].get('peer')==fields[1].get('peer'), 'ambiguous denial pair')
        pair = [index for index, _ in hits]
        companions = []
        for index in pair:
            companions += [j for j in self.ptrace_companions(index) if j not in pair]
        for index in pair + companions:
            require(index not in self.used, 'audit event replay')
            self.used.add(index)
        i, f = hits[0]
        all_companions = pair[1:] + companions
        return {'profile': profile, 'pid': pid, 'boot_id': boot, 'path': path, 'access': access,
                'time_ns': f['time_ns'], 'timestamp_precision_ns': f['timestamp_precision_ns'], 'serial': f['serial'],
                'raw_index': i, 'companion_indices': all_companions,
                'companion_records': [dict(self.denial_summary(self.records[index]['raw']), raw_index=index)
                                      for index in all_companions]}

    def ptrace_companions(self, index):
        """Indices of the complementary peer-profile record(s) of one ptrace denial.

        A cross-profile ptrace denial names the actor profile in one record and the
        peer profile in the other with complementary masks; both are the same kernel
        event (same serial, pid and peer inversion) and both must be consumed, never
        ignored, so finish() can still require every denial to be explained. A
        same-profile pair returns its second record as well.
        """
        fields = self.fields(self.records[index]['raw'])
        if fields.get('operation') != 'ptrace':
            return []
        found = []
        serial_tag = ':' + fields['serial'].rsplit(':', 1)[1] + ')'
        for j, record in enumerate(self.records):
            if j == index or 'apparmor="DENIED"' not in record['raw'] or serial_tag not in record['raw']:
                continue
            g = self.fields(record['raw'])
            if g.get('serial') != fields['serial'] or g.get('operation') != 'ptrace':
                continue
            if g.get('pid') != fields.get('pid') or g.get('requested_mask') != g.get('denied_mask'):
                continue
            if {fields.get('requested_mask'), g.get('requested_mask')} not in PTRACE_PAIR_MASKS:
                continue
            if (self.unstack(g.get('peer')) != fields.get('profile') or
                    self.unstack(fields.get('peer')) != g.get('profile')):
                continue
            found.append(j)
        return found

    def denial_optional(self, profile, pid, path, access, t0, t1, boot, operations=None, peer=None,
                        constraints=None, aliases=None, timeout=3.0):
        """Attribute this call's denial only when the kernel actually emitted one.

        Used for a kernel-masked peer baseline: equal EACCES/EPERM is not proof that the
        confined call was unmediated. The retained audit decides. No record at all for
        this exact pid/profile is proven absence; any record must satisfy the same exact
        constraints as denial(), so an unrelated event can never be silently skipped.
        """
        labels = ('profile="%s"' % profile, 'profile="%s%s"' % (STACK_PREFIX, profile))
        deadline = time.monotonic() + timeout
        while True:
            self.drain()
            seen = [record for record in self.records
                    if 'apparmor="DENIED"' in record['raw'] and ' pid=%s ' % pid in record['raw'] and
                    any(label in record['raw'] for label in labels)]
            if seen or time.monotonic() >= deadline:
                break
            select.select([self.sock] if getattr(self, 'sock', None) is not None else [], [], [], .02)
        if not seen:
            return None
        return self.denial(profile, pid, path, access, t0, t1, boot, operations=operations, peer=peer,
                           constraints=constraints, aliases=aliases)

    def finish(self):
        self.drain()
        after = self.status()
        self.drain()
        require(after['lost'] == self.before['lost'] and after['backlog'] == '0' and
                all(after.get(k)==self.before.get(k) for k in ('enabled','pid')), 'audit loss/backlog/daemon change')
        relevant = [i for i, r in enumerate(self.records)
                    if 'apparmor="DENIED"' in r['raw'] and 'wpcaregrid-' in r['raw']]
        unexplained = [i for i in relevant if i not in self.used]
        require(not unexplained, 'unexplained AppArmor denial: %d of %d denied records unattributed; ' % (
                    len(unexplained), len(relevant)) +
                json.dumps([dict(self.denial_summary(self.records[i]['raw']), raw_index=i)
                            for i in unexplained[:6]], sort_keys=True) +
                (' (showing 6)' if len(unexplained) > 6 else ''))
        return {'before': self.before, 'after': after, 'records': self.records,
                'used': sorted(self.used), 'sha256': digest(self.records)}

    def close(self):
        self.sock.close()


def line(fd, audit, timeout=15):
    data = b''
    deadline = time.monotonic() + timeout
    while True:
        require(time.monotonic() < deadline, 'probe timeout')
        ready, _, _ = select.select([fd, audit.sock], [], [], min(.1, max(0, deadline - time.monotonic())))
        if audit.sock in ready:
            audit.drain()
        if fd in ready:
            byte = os.read(fd, 1)
            require(byte, 'probe exited before protocol completion')
            data += byte
            require(len(data) <= 65536, 'oversize probe output')
            if byte == b'\n':
                return data.decode('ascii')


NSFS_LINK = __import__('re').compile(r'/proc/[1-9][0-9]*/ns/(cgroup|ipc|mnt|net|pid|pid_for_children|time|time_for_children|user|uts)')
NSFS_MAGIC = 0x6e736673


def live_target_identity(target, st):
    """dev/ino/ctime of a live target. A /proc/<pid>/ns/<type> link resolves to an nsfs inode
    that the kernel may re-instantiate with a fresh ctime on each lookup (observed +1 ms
    between two stats); its namespace identity is exactly dev+ino on nsfs, so ctime is
    excluded only there, after the filesystem is confirmed to be nsfs."""
    if NSFS_LINK.fullmatch(target):
        buf = (ctypes.c_long * 16)()
        libc = ctypes.CDLL(None, use_errno=True)
        require(libc.statfs(target.encode(), buf) == 0 and buf[0] == NSFS_MAGIC,
                'namespace link target is not nsfs')
        return {'dev': st.st_dev, 'ino': st.st_ino}
    return {'dev': st.st_dev, 'ino': st.st_ino, 'ctime_ns': st.st_ctime_ns}


def protocol_json(text):
    """Parse one probe protocol line; a non-JSON line (e.g. SETUP_FAILED) is a named failure."""
    try:
        return json.loads(text)
    except ValueError:
        raise ValueError('probe protocol line is not JSON: ' + text.strip()[:400]) from None


def spawn(plan, probe, profile, target, access, uid, gid, groups, synthetic, baseline=False, inherited_fd=None, layout=None, network_socket=None, seccomp=None):
    ns = namespace_module()
    r_in, w_in = os.pipe2(os.O_CLOEXEC)
    r_out, w_out = os.pipe2(os.O_CLOEXEC)
    sync = None
    if seccomp is not None:
        # Filter attestation handshake. The launcher writes FILTER_READY only after
        # loading the pinned program, then waits for the supervisor's kernel dump.
        # It is still unconfined and is the same TID that execs into the probe; the
        # pinned CLI profiles deny ptrace, so the confined task itself cannot be
        # dumped. The filter cannot be removed by exec, and the supervisor re-reads
        # the post-exec kernel state.
        c2f_r, c2f_w = os.pipe2(os.O_CLOEXEC)
        f2c_r, f2c_w = os.pipe2(os.O_CLOEXEC)
        sync = (c2f_r, c2f_w, f2c_r, f2c_w)
    pid = os.fork()
    if pid == 0:
        try:
            os.setsid()
            os.dup2(r_in, 0); os.dup2(w_out, 1); os.dup2(w_out, 2)
            for fd in (r_in, w_in, r_out, w_out):
                if fd > 2:
                    os.close(fd)
            if sync is not None:
                os.close(sync[0]); os.close(sync[3])
            if inherited_fd is not None:
                os.dup2(0, 3, inheritable=True)
                os.dup2(inherited_fd, 0)
            if network_socket is not None:
                os.dup2(network_socket.fileno(),3,inheritable=True)
            if synthetic:
                transition, probe_fd, _, _ = ns.setup_namespace(plan, probe)
                executable = ns.bind_probe(plan, probe_fd, profile)
                if layout is not None:
                    ns.reproduce_links(layout)
                # Bind source was copied before constructing any target. For exec
                # targets create a second copy, including the own-executable case.
                creation_target = (layout['resolved'] if layout is not None and
                                   not target.startswith('/proc/') else target)
                if creation_target != executable:
                    if access == 'x':
                        ns.synthetic_executable(creation_target, probe_fd, plan['probe_sha256'])
                    else:
                        ns.synthetic_file(creation_target.rstrip('/')+'/' if target.endswith('/') else creation_target)
                elif access != 'x':
                    raise ValueError('probe bind collision')
            else:
                require(access != 'x', 'live execution of arbitrary host target forbidden')
                transition = os.open('/proc/self/attr/exec', os.O_WRONLY | os.O_CLOEXEC)
                require(ns.libc.unshare(0x00020000) == 0, 'live bind namespace failed')
                ns.mount(None, '/', None, (1 << 14) | (1 << 18))
                executable = ns.EXECUTABLES[profile]
                require(not os.path.islink(executable), 'symlink executable bind target')
                ns.mount(str(probe), executable, None, 4096)
            ns.drop_and_exec(transition, None if baseline else profile, executable,
                             target, access, uid, gid, groups, seccomp=seccomp,
                             sync=None if sync is None else (sync[2], sync[1]))
        except BaseException as exc:
            os.write(2, ('SETUP_FAILED: ' + str(exc) + '\n').encode())
            os._exit(78)
    os.close(r_in); os.close(w_out)
    if sync is not None:
        os.close(sync[1]); os.close(sync[2])
        sync = (sync[0], sync[3])
    return pid, w_in, r_out, sync


def call(plan, probe, profile, target, access, credentials, synthetic, audit, baseline=False, inherited_fd=None, layout=None, network_socket=None, seccomp=None):
    ns = namespace_module()
    host_ns = os.readlink('/proc/self/ns/mnt')
    pid, go, out, sync = spawn(plan, probe, profile, target, access, *credentials, synthetic, baseline, inherited_fd, layout, network_socket, seccomp)
    reaped = False
    attestation = None
    try:
        if sync is not None:
            sync_r, sync_w = sync
            try:
                require(select.select([sync_r], [], [], 15)[0], 'seccomp filter attestation timeout')
                require(os.read(sync_r, 1) == b'F', 'probe failed before seccomp attestation')
                attestation = _seccomp.attest(pid, seccomp)
                os.write(sync_w, b'P')
            finally:
                os.close(sync_r); os.close(sync_w)
        ready = protocol_json(line(out, audit))
        require(ready.get('ready') is True and ready['pid'] == pid, 'probe readiness failed')
        observed = identity(pid)
        expected_ns = observed['mnt_ns']
        require(expected_ns != host_ns, 'probe namespace not isolated')
        observed = ns.attest_probe(pid, None if baseline else profile, expected_ns,
                                   plan['probe_sha256'], *credentials,
                                   expected_fds=[0, 1, 2, 3] if inherited_fd is not None or network_socket is not None else None)
        # Kernel-observed filter state of this very process after exec. The
        # AppArmor control for a seccomp row must show mode 0 (no inherited
        # filter); the filtered call must show mode 2 with exactly our one filter.
        seccomp_state = _seccomp.status(pid)
        if attestation is not None:
            post = seccomp_state
            require(post['seccomp'] == 2 and post['seccomp_filters'] == 1 and
                    post['no_new_privs'] == 1,
                    'seccomp filter/state lost across exec')
            attestation = dict(attestation, post_exec=post)
        fd_targets = {str(i): os.readlink(f'/proc/{pid}/fd/{i}')
                      for i in range(4 if inherited_fd is not None or network_socket is not None else 3)}
        require(all(v.startswith('pipe:[') for k, v in fd_targets.items()
                    if not (inherited_fd is not None and k=='0' or network_socket is not None and k=='3')),
                'non-protocol probe FD')
        if network_socket is not None:
            if access.startswith('unix:'):
                family,type_ = socket.AF_UNIX,socket.SOCK_STREAM
            else:
                _,family,type_,_=access.split(':')
            require(network_socket.getsockopt(socket.SOL_SOCKET,socket.SO_DOMAIN)==int(family) and
                    network_socket.getsockopt(socket.SOL_SOCKET,socket.SO_TYPE)==int(type_),
                    'wrong inherited socket family/type')
            actual,expected=os.stat(f'/proc/{pid}/fd/3'),os.fstat(network_socket.fileno())
            require((actual.st_dev,actual.st_ino)==(expected.st_dev,expected.st_ino),
                    'wrong inherited network socket')
            require(network_socket.getsockname() in {('',0),('0.0.0.0',0),('::',0,0,0),'',b''},
                    'network action socket already bound')
        if inherited_fd is not None:
            actual, expected = os.stat(f'/proc/{pid}/fd/0'), os.fstat(inherited_fd)
            require((actual.st_dev, actual.st_ino) == (expected.st_dev, expected.st_ino),
                    'wrong inherited canary descriptor')
        require(os.readlink(f'/proc/{pid}/ns/net') == os.readlink('/proc/self/ns/net'),
                'probe network namespace differs')
        mountinfo = Path(f'/proc/{pid}/mountinfo').read_text()
        if not synthetic:
            from hostproof import mounts
            host_mounts = mounts(Path('/proc/self/mountinfo').read_text())
            child_mounts = mounts(mountinfo)
            executable = ns.EXECUTABLES[profile]
            def layout(rows):
                return sorted((r['dev'],r['root'],r['point'],r['fs']) for r in rows
                              if r['point'] != executable)
            require(layout(host_mounts) == layout(child_mounts), 'live namespace mount substitution')
        target_identity = None
        if not synthetic and access in {'r', 'w', 'rw', 'x', 'link', 'dir'} and not target.startswith('/proc/self/'):
            host = os.stat(target)
            child = os.stat(f'/proc/{pid}/root' + target)
            target_identity = live_target_identity(target, host)
            require(target_identity == live_target_identity(target, child), 'live target changed by namespace')
            require(os.readlink(f'/proc/{pid}/ns/net') == os.readlink('/proc/self/ns/net'),
                    'live probe network namespace differs')
        if synthetic:
            rows = __import__('hostproof').mounts(mountinfo)
            require(not any(r['optional'] for r in rows), 'namespace not recursively private')
            for root in plan['masked_roots']:
                require(any(r['point'] == root and r['fs'] == 'tmpfs' and
                            r['source'] == 'wpcg-composite-' + plan['run_id'] for r in rows),
                        'missing synthetic root')
        t0 = time.time_ns()
        os.write(go, b'G')
        raw = line(out, audit)
        calibration_child = None
        if raw.startswith('CHILD '):
            calibration_child = int(raw.split()[1])
            child = identity(calibration_child)
            require(int(Path(f'/proc/{calibration_child}/stat').read_text().rsplit(')',1)[1].split()[1]) == pid,
                    'calibration process is not probe descendant')
            require(child['label'] == observed['label'] and child['uids'] == observed['uids'] and
                    child['gids'] == observed['gids'] and child['groups'] == observed['groups'] and
                    child['mnt_ns'] == observed['mnt_ns'] and child['caps'] == observed['caps'],
                    'calibration child identity mismatch')
            require(sha(f'/proc/{calibration_child}/exe') == plan['probe_sha256'], 'calibration child exe')
            require(sorted(int(x.name) for x in Path(f'/proc/{calibration_child}/fd').iterdir()) == [0,1,2],
                    'calibration child descriptors')
            os.write(go, b'G')
            raw = line(out, audit)
        result = {'pid': pid, 'errno': 0} if raw == 'EXECUTED\n' and access == 'x' else protocol_json(raw)
        require(result['pid'] == pid, 'result PID substitution')
        deadline = time.monotonic() + 10
        while True:
            audit.drain()
            done, status = os.waitpid(pid, os.WNOHANG)
            if done:
                reaped = True
                require(status == 0, 'probe failed')
                break
            require(time.monotonic() < deadline, 'probe failed to exit')
            select.select([audit.sock], [], [], .01)
        t1 = time.time_ns()
        require(plan['start_ns'] <= t0 <= t1 <= plan['end_ns'], 'run deadline')
        if target_identity is not None:
            after = os.stat(target)
            now = live_target_identity(target, after)
            require(target_identity == now,
                    'live target changed during syscall: %s %s profile=%s access=%s before=%s after=%s' % (
                        target, 'baseline' if baseline else 'confined', profile, access, target_identity, now))
        if calibration_child is not None:
            require(not Path(f'/proc/{calibration_child}').exists(), 'calibration child cleanup failed')
            result['child'] = calibration_child
        result.update(t0=t0, t1=t1, identity=observed, namespace=expected_ns,
                      host_namespace=host_ns, fd_targets=fd_targets, mountinfo=mountinfo,
                      target_identity=target_identity, seccomp_state=seccomp_state)
        if attestation is not None:
            result['seccomp'] = attestation
        else:
            result['seccomp'] = None
        return result
    finally:
        os.close(go); os.close(out)
        if not reaped:
            os.killpg(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        require(not Path(f'/proc/{pid}').exists(), 'probe/namespace cleanup failed')


def kernel_proof(plan, probe, check, root, synthetic, audit, groups, layout=None):
    credentials = (0, 0, []) if root else (33, 33, groups)
    base = call(plan, probe, check['profile'], check['path'], check['access'],
                credentials, synthetic, audit, baseline=True, layout=layout)
    require(base['errno'] == 0, 'unconfined kernel baseline failed')
    result = call(plan, probe, check['profile'], check['path'], check['access'],
                  credentials, synthetic, audit, layout=layout)
    resolved = (layout['resolved'] if layout is not None and not check['path'].startswith('/proc/') else check['path'])
    proof = {'binding': binding(plan), 'synthetic': synthetic, 'uid0_probe': root,
             'profile': check['profile'], 'label': result['identity']['label'],
             'profile_sha256': plan['profile_sha256'], 'loaded_profile_sha256': plan['loaded_profile_sha256'],
             'uid': credentials[0], 'caps': result['identity']['caps']['CapEff'], 'fds': [0, 1, 2],
             'path': check['path'], 'resolved_path': resolved, 'access': check['access'], 'baseline_errno': base['errno'],
             'errno': result['errno'], 't0': result['t0'], 't1': result['t1'], 'pid': result['pid'],
             'namespace': result['namespace'], 'host_namespace': result['host_namespace'],
             'private_rprivate': synthetic, 'masked_roots': plan['masked_roots'],
             'namespace_plan_sha256': plan['plan_sha256'], 'live_target_observed': not synthetic, 'raw_baseline': base, 'raw_confined': result}
    if check['expect'] == 'deny':
        require(result['errno'] in {errno.EACCES, errno.EPERM},
                'expected denial missing: %s %s %s errno=%s (%s) synthetic=%s uid0=%s resolved=%s' % (
                    check['profile'], check['access'], check['path'], result['errno'],
                    errno.errorcode.get(result['errno'], '?'), synthetic, root, resolved))
        proof['audit'] = audit.denial(check['profile'], result['pid'], resolved,
                                      check['access'], result['t0'], result['t1'], plan['boot_id'],
                                      operations={'exec'} if check['access']=='x' else {'open','file_perm'},
                                      aliases=({resolved,check['path'],resolved.rstrip('/')+'/',check['path'].rstrip('/')+'/'}
                                               if layout is not None and __import__('stat').S_ISDIR(layout['objects'][-1]['mode'])
                                               else {resolved,check['path']}))
    else:
        require(result['errno'] == 0, 'kernel allow failed')
    return proof
