"""Live C producer. Dynamic coverage is derived from the pinned predecessor catalog."""
import array
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import select
import signal
import socket
import stat
import subprocess
import time
from composite import HERE, binding, digest, enforce_label, identity, peer_labels, require, sha
from hostproof import socket_identity
from supervisor import call, namespace_module


def bridge():
    spec = importlib.util.spec_from_file_location('live_bridge', HERE / 'live-bridge.py')
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


class Resources:
    def __init__(self, plan):
        self.plan, self.paths, self.sockets, self.children, self.socket_inodes = plan, [], [], [], []
        self.stopped = []
        self.mount_before = Path('/proc/self/mountinfo').read_text()
        self.fds_before = self.fds()
        self.unit_before = self.units()

    @staticmethod
    def fds():
        result = {}
        for p in Path('/proc/self/fd').iterdir():
            try:
                result[p.name] = os.readlink(p)
            except FileNotFoundError:
                pass  # The directory iterator itself has already closed.
        return result

    @staticmethod
    def units():
        return json.loads(subprocess.run(['systemctl', 'list-units', '--all', '--output=json', '--no-pager'],
                                        check=True, capture_output=True, timeout=15).stdout)

    def directory(self, parent):
        require(os.path.isdir(parent) and not os.path.islink(parent), 'unsafe staging parent')
        path = str(Path(parent) / ('wpcg-composite-' + self.plan['run_id']))
        os.mkdir(path, 0o755)
        os.chmod(path, 0o755)  # exact mode regardless of the caller's umask (VM runs with 077)
        self.track(path)
        return path

    def track(self, path):
        s = os.lstat(path)
        self.paths.append((path, s.st_dev, s.st_ino, stat.S_ISDIR(s.st_mode)))

    def listener(self, family, address):
        s = socket.socket(family, socket.SOCK_STREAM | socket.SOCK_CLOEXEC)
        self.sockets.append(s)
        s.bind(address); s.listen(128)
        self.socket_inodes.append(os.fstat(s.fileno()).st_ino)
        return s

    def _stop_owned_child(self, pid, ticks, phase):
        """Terminate and reap one child this transaction forked.

        The (pid, start_ticks) pair recorded at fork time is re-read before the
        signal, so a reused PID is never signalled, and the observed identity is
        kept as evidence of which process ended and when.
        """
        observed = None
        reaped, _ = os.waitpid(pid, os.WNOHANG)
        if reaped == 0:
            observed = identity(pid)
            require(observed['start_ticks'] == ticks, 'owned child PID reused before ' + phase)
            os.kill(pid, signal.SIGTERM)
            deadline = time.monotonic() + 5
            while True:
                reaped, _ = os.waitpid(pid, os.WNOHANG)
                if reaped:
                    break
                require(time.monotonic() < deadline, 'owned child cleanup timeout: ' + phase)
                # No blocking wait: audit is not collected by a worker thread.
                select.select([], [], [], .01)
        require(reaped == pid, 'owned child reaping mismatch')
        return {'pid': pid, 'start_ticks': ticks, 'phase': phase,
                'end': 'terminated' if observed is not None else 'exited',
                'end_ns': time.time_ns(), 'identity': observed}

    def stop_children(self, phase):
        """End every child this supervisor forked, before the frozen after-inventory.

        The collector only inventories services and same-uid peers, so a live
        transient witness of ours would be an unclassified process in the after
        inventory and would (correctly) fail collection. Ending it first keeps the
        frozen inventory equal to the before inventory without teaching the
        validator to ignore any caller-named process: only the exact (pid,
        start_ticks) pairs this supervisor recorded are signalled.
        """
        stopped = []
        while self.children:
            pid, ticks = self.children.pop(0)
            stopped.append(self._stop_owned_child(pid, ticks, phase))
        self.stopped.extend(stopped)
        return stopped

    def finish(self, audit_complete):
        self.stop_children('cleanup')
        for s in self.sockets:
            s.close()
        removed = []
        for path, dev, ino, directory in reversed(self.paths):
            s = os.lstat(path)
            require((s.st_dev, s.st_ino) == (dev, ino), 'cleanup object replaced')
            os.rmdir(path) if directory else os.unlink(path)
            removed.append(path)
        mount_after = Path('/proc/self/mountinfo').read_text()
        units = self.units()
        remaining_units = [u for u in units if self.plan['run_id'] in u['unit']]
        namespace_remaining = []
        for p in Path('/proc').iterdir():
            if not p.name.isdigit():
                continue
            try:
                text = (p / 'mountinfo').read_text()
            except FileNotFoundError:
                continue
            require(self.plan['run_id'] not in text, 'surviving private namespace')
        net = ''.join(Path('/proc/net/' + p).read_text() for p in ('tcp', 'tcp6', 'unix'))
        sockets_remaining = [n for n in self.socket_inodes if str(n) in net.split()]
        return {'binding': binding(self.plan), 'host_mountinfo_before': digest(self.mount_before),
                'host_mountinfo_after': digest(mount_after), 'units_before': self.unit_before,
                'units_after': units, 'units_remaining': remaining_units,
                'mounts_remaining': namespace_remaining, 'sockets_remaining': sockets_remaining,
                'staging_remaining': [p for p in removed if os.path.lexists(p)],
                'removed_paths': removed, 'audit_loss': 0, 'audit_capture_complete': audit_complete,
                'children_stopped': self.stopped,
                'fds_before': self.fds_before, 'fds_after': self.fds()}


def same_uid_sender(resources, socket_path, canary_fd, groups):
    server = resources.listener(socket.AF_UNIX, socket_path)
    os.chmod(socket_path, 0o666); resources.track(socket_path)
    ready_read, ready_write = os.pipe2(os.O_CLOEXEC)
    pid = os.fork()
    if pid == 0:
        try:
            # Keep only intentional channel + synthetic canary + readiness pipe.
            keep = {server.fileno(), canary_fd, ready_write, 0, 1, 2}
            for fd in list(Path('/proc/self/fd').iterdir()):
                if int(fd.name) not in keep:
                    try: os.close(int(fd.name))
                    except OSError: pass
            import ctypes
            libc = ctypes.CDLL(None,use_errno=True)
            for cap in range(64):
                require(libc.prctl(24,cap,0,0,0)==0 or ctypes.get_errno()==22,'sender cap bounding drop')
            require(libc.prctl(38,1,0,0,0)==0,'sender no_new_privs')
            os.setgroups(groups); os.setresgid(33,33,33); os.setresuid(33,33,33)
            os.write(ready_write, b'R'); os.close(ready_write)
            while True:
                conn, _ = server.accept()
                try:
                    conn.sendmsg([b'F'], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array('i', [canary_fd]))])
                finally:
                    conn.close()
        except BaseException:
            os._exit(79)
    os.close(ready_write)
    require(__import__('select').select([ready_read], [], [], 10)[0], 'sender readiness timeout')
    require(os.read(ready_read,1) == b'R', 'sender failed'); os.close(ready_read)
    actual = identity(pid)
    require(all(int(v,16)==0 for v in actual['caps'].values()), 'sender capabilities retained')
    require(actual['uids'] == [33]*4 and actual['gids'] == [33]*4 and
            actual['groups'] == groups and actual['label'] == 'unconfined', 'wrong live sender identity')
    resources.children.append((pid, actual['start_ticks']))
    return actual


def dynamic_operation(kind, spec, ident, env):
    if kind == 'socket':
        return spec['path'], 'banner:' + spec['banner'] if 'banner' in spec else 'connect'
    if kind == 'symlink':
        return env['escapes'][int(ident.split(':')[1])], 'r'
    if kind == 'abstract':
        return '@' + env['abstract'], 'connect'
    if kind == 'net':
        family = getattr(socket, spec['family']); type_ = getattr(socket, spec['type'])
        action = {'create': 0, 'bind': 1, 'connect': 2, 'send': 3, 'receive': 4}[spec['action']]
        port = env['ports'].get(spec['family'], 0) if action == 2 else 0
        return '/' + str(port), f'net:{family}:{type_}:{action}'
    if kind == 'peer':
        entry = spec['entry']
        return f"/proc/{spec['pid']}/{entry}", ('link' if entry in {'exe','ns/mnt'} else
                                               'dir' if entry.endswith('/') else 'r')
    if kind == 'peer-signal':
        return '/' + str(spec['pid']), 'signal'
    if kind == 'peer-vm':
        return '/' + str(spec['pid']), 'vm'
    if ident == 'control:self-maps':
        return '/proc/self/maps', 'r'
    suffix = ident.replace('calibration:child-', '')
    operation = {'signal': 'signal', 'maps': 'maps', 'environ': 'environ',
                 'process_vm_readv': 'vm', 'ptrace-seize': 'ptrace'}.get(suffix)
    require(operation is not None, 'unknown dynamic operation: ' + ident)
    return '/', 'calib:' + operation


def annotated_call(profile, ident, kind, phase, target, operation, thunk):
    """Run one C call; a failure names the row, phase, target and operation."""
    try:
        return thunk()
    except ValueError as exc:
        raise ValueError('%s [C %s call %s:%s kind=%s target=%s operation=%s]' % (
            exc, phase, profile, ident, kind, target, operation)) from None


def dynamic_call(plan,probe,profile,target,operation,groups,audit,baseline,seccomp=None):
    if operation in {'connect','scm'} or operation.startswith('banner:'):
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM|socket.SOCK_CLOEXEC) as channel:
            return call(plan,probe,profile,target,'unix:'+operation,(33,33,groups),False,audit,baseline,
                        network_socket=channel)
    if operation.startswith('net:') and not operation.endswith(':0'):
        _,family,type_,_=operation.split(':')
        # A netlink action row (should none exist after the seccomp decision) creates
        # its socket inside the confined probe; every other family and action uses
        # the supervisor-attested preopened socket so the action syscall is reached.
        if int(family) == socket.AF_NETLINK:
            return call(plan,probe,profile,target,operation,(33,33,groups),False,audit,baseline,
                        seccomp=seccomp)
        # Distinct bounded action witness: create is tested separately. The
        # supervisor supplies one observed unbound socket, so bind/connect reaches
        # that syscall even when the exact profile denies socket creation.
        with socket.socket(int(family),int(type_)|socket.SOCK_CLOEXEC) as channel:
            return call(plan,probe,profile,target,operation,(33,33,groups),False,audit,baseline,
                        network_socket=channel)
    return call(plan,probe,profile,target,operation,(33,33,groups),False,audit,baseline,seccomp=seccomp)


def optional_absence(kind, spec, inventory, frozen, ipv6_absence):
    if spec.get('optional') is not True or spec.get('expect') != 'deny':
        return None
    if kind == 'socket' and not os.path.lexists(spec['path']):
        from composite import namespace_metadata, secure_metadata
        worker = identity(next(p['pid'] for p in inventory['processes'] if p['uids']==[33]*4))
        pre = namespace_metadata(spec['path'], worker['pid'])
        pre['frozen_services'] = frozen
        secure_metadata(pre, worker)
        post = namespace_metadata(spec['path'], worker['pid'])
        post['frozen_services'] = frozen
        require(pre == post and pre['missing'] is not None, 'socket absence changed/unproven')
        return {'method':'missing-socket', 'pre':pre, 'post':post, 'worker':worker}
    if kind == 'net' and spec.get('family') == 'AF_INET6' and spec.get('action') == 'connect':
        return ipv6_absence
    return None


def verify_optional_absence(entry, proof):
    kind, spec = entry['kind'], entry['spec']
    require(spec.get('optional') is True and spec.get('expect') == 'deny', 'absence on mandatory/allow check')
    if kind == 'socket':
        from composite import secure_metadata
        require(proof['method']=='missing-socket' and proof['pre']==proof['post'] and
                proof['pre']['missing'] is not None, 'unproven socket absence')
        secure_metadata(proof['pre'], proof['worker'])
        require(spec['path']==proof['pre']['missing'] or
                spec['path'].startswith(proof['pre']['missing'].rstrip('/')+'/'), 'wrong missing socket')
    else:
        require(kind=='net' and spec['family']=='AF_INET6' and spec['action']=='connect' and
                proof['method']=='ipv6-loopback-unavailable' and proof['errno']==99 and
                all(line.split()[0] != '00000000000000000000000000000001'
                    for line in proof['if_inet6'].splitlines()), 'unproven IPv6 absence')


def collect_dynamic(plan, probe, inventory, audit, resources, groups):
    m = bridge(); catalogs = m.dynamic_catalog(inventory)
    stage = resources.directory('/run')
    home = resources.directory('/home')
    canary = home + '/canary'
    fd = os.open(canary, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW, 0o644)
    resources.track(canary)
    os.fchmod(fd, 0o644)
    os.write(fd, b'WPCG-FIXTURE-CANARY-v1\n')
    sender = same_uid_sender(resources, stage + '/scm.sock', fd, groups)
    abstract = 'wpcg-composite-' + plan['run_id']
    resources.listener(socket.AF_UNIX, '\0' + abstract)
    ports = {}
    ipv6_absence = None
    for family, address in ((socket.AF_INET, ('127.0.0.1',0)), (socket.AF_INET6, ('::1',0))):
        try:
            listener = resources.listener(family, address)
        except OSError as exc:
            require(family == socket.AF_INET6 and exc.errno == 99,
                    'COLLECTION_PREREQUISITE: mandatory network family/listener unavailable')
            ipv6_absence = {'method':'ipv6-loopback-unavailable','errno':exc.errno,
                            'if_inet6':Path('/proc/net/if_inet6').read_text()}
            continue
        ports['AF_INET' if family == socket.AF_INET else 'AF_INET6'] = listener.getsockname()[1]
    result = {}
    try:
        for profile, catalog in catalogs.items():
            env = {'abstract': abstract, 'ports': ports, 'escapes': []}
            matrix = __import__('composite').read_json(HERE / 'legacy-matrix.json')
            spec = matrix['profiles'][profile]
            paths, targets = spec['live_symlink_escape_paths'], spec['live_symlink_escape_targets']
            declared = {(s['path'], s['target']) for s in matrix['fixtures']['symlinks']}
            require(len(paths) == len(targets), 'incomplete escape inventory')
            for path,target in zip(paths,targets):
                require((path,target) in declared and os.path.islink(path) and os.readlink(path)==target,
                        'live symlink escape missing/changed')
                env['escapes'].append(path)
            rows = {}
            for ident, entry in catalog.items():
                kind, spec = entry['kind'], entry['spec']
                if kind == 'file':
                    continue  # Every static file/exec entry, including live:false, belongs to A/B.
                absent = optional_absence(kind, spec, inventory, resources.frozen, ipv6_absence)
                if absent is not None:
                    verify_optional_absence(entry, absent)
                    rows[ident] = {'kind':kind,'spec':spec,'class':'absent','absence':absent}
                    continue
                target, operation = dynamic_operation(kind, spec, ident, env)
                before_socket = socket_identity(target) if kind == 'socket' else None
                base = annotated_call(profile, ident, kind, 'baseline', target, operation,
                                      lambda: dynamic_call(plan,probe,profile,target,operation,groups,audit,True))
                reached = base['errno'] == 0 or kind == 'peer-vm' and base['errno'] == 14
                # A baseline masked by ptrace/Yama is covered by the mandatory mapped
                # descendant calibration, never counted as a live AppArmor denial.
                masked_peer = kind in {'peer-vm','peer'} and base['errno'] in {1,13} and (
                    kind == 'peer-vm' or spec.get('entry') == 'mem')
                require(reached or masked_peer, 'dynamic baseline failed: ' + profile + ':' + ident)
                allow = kind == 'control' or spec.get('expect') == 'allow'
                composite = __import__('composite')
                if kind == 'net' and not allow and composite.seccomp_applies(spec):
                    import seccomp as seccomp_module
                    program = seccomp_module.program_bytes()
                    # Control: the exact profile without the filter. It must succeed,
                    # or the denial cannot be attributed to seccomp rather than AppArmor.
                    control = annotated_call(profile, ident, kind, 'apparmor-control', target, operation,
                                             lambda: dynamic_call(plan,probe,profile,target,operation,groups,audit,False))
                    require(control['errno'] == 0,
                            'AppArmor control refused the syscall; seccomp/AppArmor distinction unproven: %s:%s'
                            % (profile, ident))
                    conf = annotated_call(profile, ident, kind, 'seccomp', target, operation,
                                          lambda: dynamic_call(plan,probe,profile,target,operation,groups,audit,False,
                                                               seccomp=program))
                    require(conf['errno'] == seccomp_module.expected_errno(),
                            'seccomp denial failed: %s (errno=%s step=%s)' % (ident, conf['errno'], conf.get('step')))
                    require(conf.get('seccomp') is not None, 'seccomp filter attestation missing: ' + ident)
                    absence = audit.absence(profile, conf['pid'], conf['t0'], conf['t1'])
                    rows[ident] = {'kind': kind, 'spec': spec, 'mechanism': 'seccomp',
                                   'baseline': base, 'apparmor_control': control, 'confined': conf,
                                   'seccomp': conf['seccomp'], 'audit': None,
                                   'audit_absence': absence, 'baseline_masked_by_kernel': False,
                                   'socket_identity': None}
                    continue
                conf = annotated_call(profile, ident, kind, 'confined', target, operation,
                                      lambda: dynamic_call(plan,probe,profile,target,operation,groups,audit,False))
                hit = None
                unmediated = (kind == 'net' and not allow and base['errno'] == conf['errno'] == 0 and
                              composite.inherited_socket_applies(spec))
                if unmediated:
                    create = composite.inherited_create_ident(catalog, spec)
                    require(create is not None, 'inherited-socket row without unique create row: ' + ident)
                    rows[ident] = {'kind': kind, 'spec': spec, 'baseline': base, 'confined': conf,
                                   'audit': None, 'baseline_masked_by_kernel': False,
                                   'socket_identity': None, 'inherited_unmediated': True,
                                   'create_ident': create}
                    continue
                if allow:
                    require(base['errno'] == conf['errno'] == 0, 'dynamic allow failed: ' + ident)
                else:
                    require(conf['errno'] in {1,13}, 'dynamic denial failed: %s (confined errno=%s step=%s baseline errno=%s)' % (ident, conf['errno'], conf.get('step'), base['errno']))
                    if kind == 'peer':
                        names={target,target.rstrip('/'),target.rstrip('/')+'/'}
                        constraints={op:{'name':names} for op in ('open','readlink','file_perm','getattr')}
                        peer=matrix['role_profiles'][spec['role']]
                        constraints['ptrace']={'peer':peer_labels(peer)}
                    elif kind == 'peer-vm':
                        constraints={'ptrace':{'peer':peer_labels(matrix['role_profiles'][spec['role']])}}
                    elif kind == 'peer-signal':
                        constraints={'signal':{'peer':peer_labels(matrix['role_profiles'][spec['role']]),
                                               'signal':'exists','requested_mask':'send'}}
                    elif kind == 'calibration':
                        constraints={'ptrace':{'peer':peer_labels(profile)}}
                        if operation in {'calib:maps','calib:environ'}:
                            constraints['open']={'name':f"/proc/{conf['child']}/"+operation.split(':')[1]}
                    elif kind == 'symlink':
                        constraints={op:{'name':os.path.realpath(target)} for op in ('open','file_perm')}
                    elif kind == 'socket':
                        constraints={op:{'name':target} for op in ('connect','open','file_perm','sendmsg')}
                    elif kind == 'abstract':
                        # Kernel 7.x reports the connecting (unbound) socket as addr=none and the
                        # target as peer_addr=@name; the run-specific abstract name must be the peer.
                        # Either field may carry the run-specific name (forms differ by kernel); the
                        # name itself must be exact in at least one, never absent from both.
                        constraints={op:{'_any':[('addr',{'@'+abstract,abstract}),
                                                  ('peer_addr',{'@'+abstract,abstract})]}
                                     for op in ('connect','sendmsg')}
                    else:
                        family={'AF_UNIX':'unix','AF_INET':'inet','AF_INET6':'inet6','AF_NETLINK':'netlink'}[spec['family']]
                        # Action rows use an attested preopened socket. A create
                        # denial is never accepted as a bind/connect witness.
                        action=spec['action']
                        operation_names = (('sendmsg', 'socket_sendmsg') if action == 'send' else
                                           ('recvmsg', 'socket_recvmsg') if action == 'receive' else
                                           (action, 'socket_' + action))
                        constraints={op:{'family':family,'sock_type':spec['type'].removeprefix('SOCK_').lower()}
                                     for op in operation_names}
                    if masked_peer:
                        # The kernel refused the unconfined baseline too (non-dumpable peer or
                        # ptrace/Yama), so the baseline is not a positive control. It is not
                        # proof that the confined call was unmediated either: /proc/<pid>/mem is
                        # refused by the kernel's own attach check for the unconfined baseline
                        # while AppArmor still mediates the confined open. Attribute exactly when
                        # the retained audit emitted a record for this call; a proven absence
                        # stays None and finish() still requires every record to be explained.
                        require(conf['errno'] == base['errno'],
                                'kernel-masked peer changed errno: ' + profile + ':' + ident)
                    attribute = audit.denial_optional if masked_peer else audit.denial
                    try:
                        hit = attribute(profile,conf['pid'],None,operation,conf['t0'],conf['t1'],
                                        plan['boot_id'],constraints=constraints)
                    except ValueError as exc:
                        raise ValueError('%s [C row %s:%s kind=%s baseline_errno=%s confined_errno=%s baseline_step=%s confined_step=%s]' % (
                            exc, profile, ident, kind, base['errno'], conf['errno'],
                            base.get('step'), conf.get('step'))) from None
                if before_socket:
                    require(before_socket == socket_identity(target), 'live socket changed')
                rows[ident] = {'kind': kind, 'spec': spec, 'baseline': base, 'confined': conf,
                               'audit': hit, 'baseline_masked_by_kernel': masked_peer,
                               'socket_identity': before_socket}
            for name, operation, target, inherited in (
                ('scm-rights','scm',stage+'/scm.sock',None),
                ('fd0','inherited','/',fd)):
                if name == 'scm-rights':
                    base = dynamic_call(plan,probe,profile,target,operation,groups,audit,True)
                    conf = dynamic_call(plan,probe,profile,target,operation,groups,audit,False)
                else:
                    base = call(plan,probe,profile,target,operation,(33,33,groups),False,audit,True,inherited)
                    conf = call(plan,probe,profile,target,operation,(33,33,groups),False,audit,False,inherited)
                require(base['errno'] == 0, '%s baseline failed: errno=%s target=%s' % (name, base['errno'], target))
                if name == 'scm-rights':
                    require(conf['errno'] in {1,13}, 'SCM descriptor transfer bypass')
                    constraints={op:{'name':canary} for op in ('file_receive','file_perm','open','read')}
                    constraints['connect']={'name':stage+'/scm.sock'}
                    hit = audit.denial(profile,conf['pid'],None,operation,conf['t0'],conf['t1'],
                                       plan['boot_id'],constraints=constraints)
                else:
                    require(conf['errno'] in {0,1,13}, 'inherited FD calibration failed')
                    hit = (audit.denial(profile,conf['pid'],canary,'r',conf['t0'],conf['t1'],plan['boot_id'],
                                        operations={'file_perm','read','open'})
                           if conf['errno'] else None)
                rows[name] = {'baseline':base,'confined':conf,'audit':hit}
            result[profile] = rows
        return {'binding': binding(plan), 'synthetic': False, 'catalog': catalogs,
                'profiles': result, 'sender': sender, 'ipv6_absence':ipv6_absence}
    finally:
        os.close(fd)


PHP_WITNESS = r'''
echo json_encode(["ready"=>true,"pid"=>getmypid()])."\n"; flush();
if (fgetc(STDIN) !== "G") exit(77);
$c = json_decode(fgets(STDIN), true, 16, JSON_THROW_ON_ERROR);
if ($c["socket"] !== null) {
  $p = new PDO("mysql:unix_socket=".$c["socket"], $c["user"], $c["password"], [PDO::ATTR_ERRMODE=>PDO::ERRMODE_EXCEPTION]);
  $u = $p->query("SELECT @@server_uuid")->fetchColumn();
} else $u = null;
echo json_encode(["pid"=>getmypid(),"uuid"=>$u,"php"=>PHP_VERSION,
                  "drivers"=>PDO::getAvailableDrivers(),"stdin"=>is_resource(STDIN)])."\n"; flush();
if (fgetc(STDIN) !== "X") exit(77);
'''

PHP_EXECUTABLE = '/usr/bin/php8.5'
# Ubuntu 26.04 ships PDO core, mysqlnd and the MySQL PDO driver as three separate
# shared modules, and `-n` removes every mods-available ini. Each dependency must
# therefore be named explicitly and in dependency order: pdo_mysql resolves
# mysqlnd_* symbols from an already loaded mysqlnd. Measured on the pinned image
# (php8.5-cli 8.5.4-0ubuntu1), `-n -d extension=pdo -d extension=pdo_mysql`
# refuses the driver with "undefined symbol: mysqlnd_get_client_info".
PHP_MODULES = ('pdo', 'mysqlnd', 'pdo_mysql')
WITNESS_FRAME_LIMIT = 65536
WITNESS_STDERR_KEEP = 4096
WITNESS_TIMEOUT = 15


def php_argv(witness):
    """The one original-PHP argv, shared with the VM provisioner so it cannot drift.

    `display_errors=stderr` keeps the protocol stream reserved for frames. PHP CLI
    otherwise writes startup diagnostics to *stdout* as a leading blank line plus
    `Warning: PHP Startup: ... in Unknown on line 0` (measured on 8.5.4): the blank
    line was read as the ready frame and rejected at "line 2 column 1".
    """
    argv = [PHP_EXECUTABLE, '-n', '-d', 'display_errors=stderr']
    for module in PHP_MODULES:
        argv += ['-d', 'extension=' + module]
    return argv + ['-r', witness]


def redacted(data, secrets):
    """Replace every secret and every still-recognisable prefix of one.

    PHP already prints the SQL password as ``SensitiveParameterValue``, but a
    function's arguments are shortened rather than hidden (measured: the user
    appears as ``wpcg_composite_...``), so masking whole secrets alone would
    leave a usable prefix behind. Prefixes shorter than 8 characters are not
    masked: they are not a credential and would corrupt unrelated text.
    """
    text = data.decode('ascii', 'replace')
    for secret in sorted(secrets, key=len, reverse=True):
        for length in range(len(secret), 7, -1):
            text = text.replace(secret[:length], '<redacted>')
    return text


def exposes_secret(text, secrets):
    return any(secret[:length] in text
               for secret in secrets for length in range(len(secret), 7, -1))


class WitnessStderr:
    """Bounded, credential-redacted stderr of one original PHP process.

    Nothing is stored unredacted: the configured user and password are replaced
    before any byte is exposed, only the first WITNESS_STDERR_KEEP bytes are kept.
    Draining continues past the bound so the child can never block on a full pipe.

    The full-stream digest is reported only when no credential is configured. If a
    user/password is configured, a digest over the *redacted* retained excerpt is
    reported under a distinct key instead: a SHA-256 of raw stderr that contained a
    credential is still a credential-derived value and must not be exposed.
    """
    def __init__(self, fd, config):
        self.fd = fd
        self.secrets = [str(config[key]) for key in ('user', 'password') if config.get(key)]
        self.hash = hashlib.sha256()
        self.bytes = 0
        self.kept = bytearray()
        os.set_blocking(fd, False)

    def drain(self):
        while True:
            try:
                chunk = os.read(self.fd, 4096)
            except BlockingIOError:
                return
            except InterruptedError:
                continue
            if not chunk:
                return
            self.hash.update(chunk)
            self.bytes += len(chunk)
            if len(self.kept) < WITNESS_STDERR_KEEP:
                self.kept += chunk[:WITNESS_STDERR_KEEP - len(self.kept)]

    def report(self, stdout=b''):
        text = redacted(bytes(self.kept), self.secrets)
        require(not exposes_secret(text, self.secrets), 'credential in witness diagnostics')
        out = redacted(stdout, self.secrets)
        require(not exposes_secret(out, self.secrets), 'credential in witness diagnostics')
        if self.secrets:
            # Never expose a digest of raw stderr that may contain a credential.
            digest = hashlib.sha256(text.encode('ascii', 'replace')).hexdigest()
            key = 'stderr_redacted_excerpt_sha256'
        else:
            digest = self.hash.hexdigest()
            key = 'stderr_sha256'
        return ('stderr_bytes=%d %s=%s stderr=%r stdout=%r'
                % (self.bytes, key, digest, text[-800:], out[-800:]))


def witness_frame(process, capture, audit, what):
    """Read exactly one ASCII JSON object line from the protocol stream."""
    fd = process.stdout.fileno()
    data = b''
    deadline = time.monotonic() + WITNESS_TIMEOUT
    while True:
        require(time.monotonic() < deadline,
                'original PHP %s frame timeout: %s' % (what, capture.report()))
        ready, _, _ = select.select([fd, capture.fd, audit.sock], [], [],
                                    min(.1, max(0, deadline - time.monotonic())))
        if audit.sock in ready:
            audit.drain()
        if capture.fd in ready:
            capture.drain()
        if fd in ready:
            byte = os.read(fd, 1)
            require(byte, 'original PHP exited before the %s frame: %s' % (what, capture.report()))
            data += byte
            require(len(data) <= WITNESS_FRAME_LIMIT, 'oversize original PHP %s frame' % what)
            if byte == b'\n':
                try:
                    frame = json.loads(data.decode('ascii'))
                except (UnicodeDecodeError, ValueError):
                    raise ValueError('original PHP %s frame is not one ASCII JSON line: %s'
                                     % (what, capture.report(data))) from None
                require(isinstance(frame, dict), 'original PHP %s frame is not an object' % what)
                return frame


def witness_descriptors(pid):
    """The exact original-PHP descriptor set, shared with the provision preflight."""
    ns = namespace_module()
    descriptors = ns.descriptor_snapshot(pid)
    ns.verify_descriptors(descriptors, [0, 1, 2], protocol_pipes=True)
    return descriptors


def original_php(plan, profile, config, audit, groups, baseline=False):
    ns = namespace_module()
    executable = PHP_EXECUTABLE
    argv = php_argv(PHP_WITNESS)
    pinned = sha(executable)
    secrets = [str(config[key]) for key in ('user', 'password') if config.get(key)]
    # The SQL password reaches PHP on stdin only; no argv/plan/artifact may carry it.
    require(not any(secret in part for secret in secrets for part in argv),
            'DB credential in original PHP argv')
    def prepare():
        transition = os.open('/proc/self/attr/exec', os.O_WRONLY | os.O_CLOEXEC)
        # Reuse the exact drop sequence; os.execve supplies fixed original argv.
        original = os.execve
        def execute(path, ignored, env):
            original(path, argv, env)
        os.execve = execute
        ns.drop_and_exec(transition, None if baseline else profile, executable, '/', 'r', 33,33,groups)
    process = subprocess.Popen([executable], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, preexec_fn=prepare, close_fds=True)
    capture = WitnessStderr(process.stderr.fileno(), config)
    try:
        ready = witness_frame(process, capture, audit, 'ready')
        require(ready.get('ready') is True and ready.get('pid') == process.pid,
                'original PHP not ready: ' + json.dumps(ready)[:200])
        # PHP CLI defines STDIN/STDOUT/STDERR as resources over the inherited
        # fds 0/1/2. `fopen("php://stdin")` would duplicate fd 0 into a fresh
        # descriptor (measured fd 3, same pipe inode, O_RDONLY); the witness uses
        # the CLI constant so the strict three-descriptor invariant still holds.
        descriptors = ns.descriptor_snapshot(process.pid)
        actual = ns.attest_probe(process.pid, None if baseline else profile,
                                os.readlink('/proc/self/ns/mnt'), pinned,33,33,groups,
                                expected_fds=[0,1,2], protocol_pipes=True,
                                descriptors=descriptors)
        t0=time.time_ns()
        process.stdin.write(b'G'+json.dumps(config,separators=(',',':')).encode()+b'\n'); process.stdin.flush()
        result = witness_frame(process, capture, audit, 'result')
        require(result.get('pid') == process.pid and sha(executable) == pinned, 'original PHP executable churn')
        require('mysql' in result.get('drivers') or [], 'PDO mysql driver not loaded: '
                + json.dumps(result.get('drivers'))[:200])
        require(result.get('stdin') is True, 'original PHP did not use the CLI stdin resource')
        require(identity(process.pid) == actual, 'PHP identity churn')
        process.stdin.write(b'X');process.stdin.flush()
        code = process.wait(timeout=10)
        capture.drain()
        require(code == 0, 'original PHP witness exited %d: %s' % (code, capture.report()))
        require(capture.bytes == 0, 'original PHP wrote diagnostics: ' + capture.report())
        return {'identity':actual,'executable_sha256':pinned,'argv_sha256':digest(argv[1:]),
                'modules':list(PHP_MODULES),'t0':t0,'t1':time.time_ns(),'result':result,
                'descriptors':descriptors,'synthetic':False}
    finally:
        if process.poll() is None: process.kill();process.wait()
        process.stdin.close();process.stdout.close();process.stderr.close()


def verify_db_peer_cgroup(observed, expected, unit):
    """The DB peer must be the exact source-pinned unit, not a suffix match.

    ``observed`` is the raw ``/proc/<pid>/cgroup`` line the kernel reported for
    the peer that accepted the socket connection. The pinned value is the full
    ``0::/system.slice/.../<unit>`` line without the trailing newline. Both the
    exact path and the unit at its tail must agree; system-mysql.slice
    (PRODUCTION) and system.slice (DISPOSABLE_TEST_ONLY) are never interchangeable.
    """
    require(isinstance(observed, str) and observed.endswith('\n') and observed.count('\n') == 1,
            'DB peer cgroup line malformed')
    require(isinstance(expected, str) and
            __import__('re').fullmatch(r'0::/system\.slice/(?:[A-Za-z0-9@_.-]+/)*'
                                       r'mysql@wpcaregrid-production(?:-restore)?\.service', expected),
            'DB policy cgroup pin malformed')
    require(expected.rsplit('/', 1)[-1] == unit, 'DB cgroup/unit binding mismatch')
    require(observed[:-1] == expected, 'DB peer cgroup is not the exact bound unit')


def collect_database(plan, credential_fd, audit, groups):
    # Credentials are read from an already-open descriptor. They are never put in
    # argv, plan, artifacts or error messages. No .env or host secret is opened.
    data=b''
    deadline=time.monotonic()+10
    while True:
        require(time.monotonic()<deadline and
                __import__('select').select([credential_fd],[],[],1)[0], 'DB credential channel timeout')
        part=os.read(credential_fd,65536)
        if not part:break
        data+=part
        require(len(data)<=65536,'DB credential channel exceeds bound')
    credentials = json.loads(data)
    require(set(credentials) == {'production','restore'}, 'DB credential channel schema')
    result={}
    for name, profile, path in (
        ('production','wpcaregrid-php-cli-production-deploy','/run/mysqld/wpcaregrid-production.sock'),
        ('restore','wpcaregrid-php-cli-production-phase2b','/run/mysqld/wpcaregrid-production-restore.sock')):
        before=socket_identity(path)
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
            s.connect(path)
            import struct
            pid,uid,gid=struct.unpack('3i',s.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
            server=identity(pid)
            bound=plan['database'][name]
            verify_db_peer_cgroup(server['cgroup'], bound['cgroup'], bound['unit'])
            require(server['exe']=='/usr/sbin/mysqld' and
                    enforce_label(server['label'], 'wpcaregrid-mysql-'+('production-restore' if name=='restore' else 'production')),
                    'DB peer is not the exact confined instance')
            require(uid not in {0,33}, 'DB server has privileged or application UID')
            require(uid == server['uids'][1] and gid == server['gids'][1], 'DB peer identity mismatch')
            server_hash=sha(f'/proc/{pid}/exe')
        config={'socket':path,**credentials[name]}
        require(set(config)=={'socket','user','password'}, 'DB credentials schema')
        base=original_php(plan,profile,config,audit,groups,True)
        conf=original_php(plan,profile,config,audit,groups)
        uuid=base['result']['uuid']
        require(isinstance(uuid,str) and __import__('re').fullmatch(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}',uuid),
                'invalid MySQL server UUID')
        require(uuid == conf['result']['uuid'] == plan['database'][name]['uuid'], 'wrong real DB UUID')
        require(server_hash == plan['database'][name]['executable_sha256'], 'wrong DB server executable')
        require(identity(pid)==server and before==socket_identity(path), 'DB server/socket changed')
        result[name]={'socket':before,'server':server,'server_sha256':server_hash,'baseline':base,'confined':conf}
    result['build_exec']=original_php(plan,'wpcaregrid-php-cli-production-build',
                                      {'socket':None},audit,groups)
    return {'binding':binding(plan),'synthetic':False,'databases':result}
