#!/usr/bin/env python3
"""Run the unchanged 1.0.31 confinement collector on a host that serves a real release.

docs/PRODUCTION_HELPER_2_1_43_DESIGN.md, phase 3. The collector needs `current` to point to the inert fixture release.
This tool builds that release from the package's own pinned matrix, switches `current` to it (the site answers 503),
prepares the companion fixtures and the sibling canary, runs the collector, and puts everything back.

  check    read-only apart from two database logins; changes nothing
  run      check, then measure and restore; the result is written to a new --output directory
  restore  put the host back from the state file; the independent guard runs exactly this
  status   print the state file

Exit codes: 0 measured and restored; 1 refused, nothing changed; 2 measurement failed, host restored;
3 restore incomplete, the guard stays armed and `restore` must be repeated.

The state file survives a reboot; the guard does not. After a power loss during `run`, call `restore`.
Credentials reach the collector only through an anonymous descriptor. They are never printed or written.
"""
import argparse
import datetime
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import time

sys.dont_write_bytecode = True
APP = Path('/var/www/wpcaregrid-production')
CURRENT, RELEASES = APP / 'current', APP / 'releases'
FIXTURE, FIXTURE_LINK = RELEASES / 'wpcg-fixture', 'releases/wpcg-fixture'
LIVE_LINK = re.compile(re.escape(str(RELEASES)) + r'/[0-9a-f]{40}')
RUN_CANARY = Path('/run/mysqld/wpcg-fixture-canary')
SIBLING_PARENT = Path('/run/mysqld/wpcaregrid-acceptance')  # gone after every boot; the canary script does not create it
PHP_UNIT = 'wpcaregrid-production-php8.5-fpm.service'
HOST_STATE = Path('/var/lib/wpcaregrid-deploy/production/state')
STATE = Path('/root/wpcg-measurement-state.json')
LOCK = Path('/run/wpcg-measurement.lock')
GUARD = 'wpcg-measurement-guard'
CGROUPS = [Path('/sys/fs/cgroup/system.slice') / unit
           for unit in ('nginx.service', 'wpcaregrid-production-php8.5-fpm.service')]
SERVICES = ['nginx.service', 'wpcaregrid-production-php8.5-fpm.service', 'auditd.service',
            'mysql@wpcaregrid-production.service', 'mysql@wpcaregrid-production-restore.service']
QUIET = ['apt-daily.timer', 'apt-daily-upgrade.timer', 'apt-daily.service', 'apt-daily-upgrade.service']
SOCKETS = {'production': '/run/mysqld/wpcaregrid-production.sock',
           'restore': '/run/mysqld/wpcaregrid-production-restore.sock'}
ROLES = {'production': 'target', 'restore': 'isolated'}  # keys of the helper's credentials file
PACKAGE_MANIFEST = '1d4839bf860e5786f9a9a3dc5f4a54868547837695d5e8f1c83a5183ccc3bff3'
COMPANION_SHA256 = 'f68125b27065d4a9a5d20dc4c19821ac493c752026c7d1fc03400a30444343fc'
TOKENS = {'PRODUCTION': 'COMPOSITE_SECURITY_ACCEPTANCE_PASS',
          'DISPOSABLE_TEST_ONLY': 'COMPOSITE_DISPOSABLE_VM_TEST_ONLY_RESULT'}
COLLECT_SECONDS, INTERRUPT_SECONDS, GUARD_SECONDS = 1020, 90, 1260
ENV = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C.UTF-8', 'PYTHONDONTWRITEBYTECODE': '1', 'HOME': '/root'}
PAGE = b"""<?php
http_response_code(503);
header('Retry-After: 900');
header('Cache-Control: no-store');
header('Content-Type: text/html; charset=utf-8');
echo '<!doctype html><html lang="en"><meta name="viewport" content="width=device-width"><title>Maintenance</title>',
    '<p>Planned maintenance. We will be back shortly.</p>',
    '<p lang="hu">Tervezett karbantart\xc3\xa1s. Hamarosan visszat\xc3\xa9r\xc3\xbcnk.</p></html>';
"""
LOGIN = """$c = json_decode(stream_get_contents(STDIN), true);
try {
  $p = new PDO("mysql:unix_socket=".$c["socket"], $c["username"], $c["password"], [PDO::ATTR_TIMEOUT => 10]);
  echo $p->query("SELECT @@server_uuid")->fetchColumn();
} catch (Throwable $e) { echo "ERROR ", (int) $e->getCode(); exit(1); }"""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def say(event, **fields):
    """The terminal may be gone; losing a log line must never stop the way back."""
    line = json.dumps({'t': datetime.datetime.now(datetime.timezone.utc).strftime('%H:%M:%S'), 'event': event, **fields})
    try:
        print(line, flush=True)
    except OSError:
        pass


def sha(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as source:
        for block in iter(lambda: source.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def run(*argv, timeout=60, stdin=None):
    return subprocess.run([str(a) for a in argv], capture_output=True, text=True, timeout=timeout, env=ENV, input=stdin,
                          **({} if stdin is not None else {'stdin': subprocess.DEVNULL}), start_new_session=True)


def prop(unit, name):
    return run('systemctl', 'show', '-p', name, '--value', unit).stdout.strip()


def frozen(cgroup):
    return dict(line.split() for line in (cgroup / 'cgroup.events').read_text().splitlines()).get('frozen')


def audit_lost():
    fields = dict(line.split(None, 1) for line in run('auditctl', '-s').stdout.splitlines() if ' ' in line)
    require(fields.get('enabled') in ('1', '2') and int(fields.get('pid', 0)) > 0, 'audit is not active')
    return fields.get('lost')


def start_ticks(pid):
    """None when the process is gone or only waits to be reaped."""
    try:
        fields = Path('/proc/%d/stat' % pid).read_text().rsplit(')', 1)[1].split()
    except (OSError, IndexError):
        return None
    return None if fields[0] in 'ZX' else fields[19]


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_new(path, data, mode=0o600, uid=0, gid=0):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    with os.fdopen(fd, 'wb') as target:
        target.write(data)
        os.fchown(fd, uid, gid)
        os.fchmod(fd, mode)
        target.flush()
        os.fsync(fd)


def save(state):
    temporary = STATE.with_name(STATE.name + '.new')
    temporary.unlink(missing_ok=True)
    write_new(temporary, json.dumps(state, indent=1, sort_keys=True).encode())
    os.replace(temporary, STATE)
    sync_directory(STATE.parent)


def load_state():
    info = STATE.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o600, 'state file untrusted')
    return json.loads(STATE.read_text())


def set_current(text, uid, gid):
    temporary = APP / '.current.wpcg-measurement'
    if temporary.is_symlink():
        temporary.unlink()
    os.symlink(text, temporary)
    os.lchown(temporary, uid, gid)
    os.replace(temporary, CURRENT)
    sync_directory(APP)
    require(os.readlink(CURRENT) == text, 'current link was not written')


def reload_php():
    """nginx passes the unresolved `current` path, so PHP keeps running the old target until it is reloaded."""
    done = run('systemctl', 'reload', PHP_UNIT, timeout=30)
    require(done.returncode == 0 and prop(PHP_UNIT, 'ActiveState') == 'active', 'PHP reload failed')


def http(context, page=None):
    argv = ['curl', '-sk', '-o', '/dev/null', '-w', '%{http_code}', '--max-time', '10', '--noproxy', '*']
    resolve = ['--resolve', context['resolve']] if context['resolve'] else []
    return run(*argv, *resolve, context['site'] + (page or context['page'])).stdout


def http_until(context, wanted, seconds=60):
    deadline = time.monotonic() + seconds
    while True:
        seen = http(context)
        if seen == wanted or time.monotonic() > deadline:
            return seen
        time.sleep(2)


def package_script(context, name):
    return Path(context['base']) / '1.0.31/acceptance' / name


def helper(argv, expected=(0,)):
    """One of the packages' own scripts; its last output line is a JSON document without credentials."""
    done = run('/usr/bin/python3', '-B', '-E', '-s', *argv, timeout=120)
    lines = done.stdout.strip().splitlines()
    try:
        value = json.loads(lines[-1])
    except (IndexError, ValueError):
        value = {}
    require(done.returncode in expected, '%s %s failed: %s' % (Path(argv[0]).name, argv[1], json.dumps(value)[:600]))
    return value


def companion(context, command, expected=(0,)):
    return helper([context['companion'], command, '--package', Path(context['base']) / '1.0.31'], expected)['fixtures']


def credentials(path):
    """Exact root-only file of the release helper; returns the two logins the collector needs."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(fd, 'rb') as source:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o600
                and info.st_nlink == 1 and info.st_size <= 16384, 'credentials file metadata')
        raw = source.read()
    try:
        document = json.loads(raw)
        return {name: {'user': document[role]['username'], 'password': document[role]['password']}
                for name, role in ROLES.items()}
    except (ValueError, KeyError, TypeError):
        raise ValueError('credentials file schema') from None


def login(name, account):
    message = json.dumps({'socket': SOCKETS[name], 'username': account['user'], 'password': account['password']})
    done = run('/usr/bin/setpriv', '--reuid', '33', '--regid', '33', '--clear-groups', '--', '/usr/bin/php8.5',
               '-d', 'display_errors=0', '-r', LOGIN, stdin=message)
    require(done.returncode == 0 and re.fullmatch(r'[0-9a-f-]{36}', done.stdout) is not None,
            '%s database login failed (%s)' % (name, done.stdout if re.fullmatch(r'ERROR \d+', done.stdout) else 'no result'))
    return done.stdout


def foreign_group33():
    """Processes with uid or gid 33 outside the two reviewed services."""
    inside = {pid for cgroup in CGROUPS for pid in (cgroup / 'cgroup.procs').read_text().split()}
    found = []
    for entry in os.listdir('/proc'):
        if not entry.isdigit() or entry in inside:
            continue
        try:
            text = Path('/proc', entry, 'status').read_text()
        except OSError:
            continue
        ids = {value for line in text.splitlines() if line.startswith(('Uid:', 'Gid:', 'Groups:')) for value in line.split()[1:]}
        if '33' in ids:
            found.append(re.search(r'^Name:\s*(.*)$', text, re.M).group(1))
    return found


def fixture_plan(base):
    """The fixture release exactly as the package's matrix describes it; only index.php gets the 503 page."""
    matrix = json.loads((Path(base) / '1.0.31/acceptance/legacy-matrix.json').read_text())
    prefix, canary, entries = str(FIXTURE), matrix['canary'].encode(), matrix['fixtures']
    own = lambda entry: entry['path'] == prefix or entry['path'].startswith(prefix + '/')
    plan = {'dirs': sorted(filter(own, entries['mkdirs']), key=lambda e: e['path'].count('/')),
            'files': [dict(e, data=PAGE if e['path'] == prefix + '/public/index.php' else canary)
                      for e in filter(own, entries['files'])],
            'links': list(filter(own, entries['symlinks'])), 'canary': canary}
    require(plan['dirs'] and plan['dirs'][0]['path'] == prefix and len(plan['files']) == 4 and len(plan['links']) == 5
            and any(e['data'] is PAGE for e in plan['files']), 'fixture release differs from the reviewed layout')
    return plan


def build_fixture(plan):
    for entry in plan['dirs']:
        os.mkdir(entry['path'], 0o700)
        os.chown(entry['path'], entry['uid'], entry['gid'])
        os.chmod(entry['path'], int(entry['mode'], 8))
    for entry in plan['files']:
        write_new(entry['path'], entry['data'], int(entry['mode'], 8), entry['uid'], entry['gid'])
    for entry in plan['links']:
        os.symlink(entry['target'], entry['path'])


def check(args):
    """Every precondition. Returns the facts `run` needs; raises on the first problem."""
    require(os.geteuid() == 0, 'root required')
    require(Path('/proc/self/attr/current').read_text().strip('\0\n') == 'unconfined', 'unconfined root required')
    require(os.uname().release == args.kernel, 'running kernel is ' + os.uname().release)
    require(not os.path.lexists(STATE), 'a previous measurement was not restored; call restore')
    for unit in (GUARD + '.timer', GUARD + '.service'):
        require(prop(unit, 'LoadState') == 'not-found', unit + ' exists')
    for path in (Path(os.path.abspath(__file__)), args.companion, args.base / '1.0.31', args.base / '1.0.30'):
        for part in (path, *path.parents):
            info = part.lstat()
            require(info.st_uid == 0 and not stat.S_ISLNK(info.st_mode) and not info.st_mode & 0o022, 'untrusted path: %s' % part)
    require(sha(args.companion) == COMPANION_SHA256, 'companion differs from the pin')
    require(sha(args.base / '1.0.31/SHA256SUMS') == PACKAGE_MANIFEST, 'package manifest differs from the pin')
    sys.path.insert(0, str(args.base / '1.0.31/acceptance'))
    import execution
    execution.source_inventory()
    expected, anchor = execution.database_policy()
    require(anchor['scope'] == args.scope, 'database anchor scope is ' + str(anchor['scope']))
    for name, account in credentials(args.credentials).items():
        require(login(name, account) == expected[name]['uuid'], name + ' database is not the pinned instance')

    link = os.readlink(CURRENT)
    require(LIVE_LINK.fullmatch(link) is not None and Path(link).is_dir() and not Path(link).is_symlink(), 'current is not a live release')
    for path in (FIXTURE, RUN_CANARY):
        require(not os.path.lexists(path), 'already present: %s' % path)
    plan = fixture_plan(args.base)
    for entry in plan['links']:
        require(os.path.exists(entry['target']), 'fixture link target missing: ' + entry['target'])
    # Unlike a filesystem problem, these would surface only after the site is already down.
    for name in ('workers-disabled', 'scheduler-paused', 'deploy.lock'):
        require((HOST_STATE / name).is_file(), 'jobs fence is not closed: %s missing' % name)
    require(not foreign_group33(), 'group 33 processes outside the services: ' + ', '.join(foreign_group33()))
    for unit in SERVICES:
        require(prop(unit, 'ActiveState') == 'active', unit + ' is not active')
    for unit in QUIET:
        require(prop(unit, 'ActiveState') in ('inactive', 'failed'), unit + ' is active')
    require(all(frozen(cgroup) == '0' for cgroup in CGROUPS), 'a service is already frozen')
    context = {'site': args.site, 'page': args.page, 'resolve': args.resolve, 'base': str(args.base), 'companion': str(args.companion)}
    status = http(context)
    require(re.fullmatch(r'[23]\d\d', status) is not None, 'site does not answer normally: ' + status)
    info = CURRENT.lstat()
    return plan, {**context, 'link': link, 'link_uid': info.st_uid, 'link_gid': info.st_gid, 'http_before': status,
                  'lost_before': audit_lost(), 'pids': {unit: prop(unit, 'MainPID') for unit in SERVICES},
                  'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip(), 'steps': []}


def stop_collector(state):
    process = state.get('collector')
    if not process or state['boot_id'] != Path('/proc/sys/kernel/random/boot_id').read_text().strip():
        return
    # SIGINT lets the collector thaw and clean up in its own finally; SIGTERM and SIGKILL do not.
    for number, seconds in ((signal.SIGINT, INTERRUPT_SECONDS), (signal.SIGKILL, 10)):
        if start_ticks(process['pid']) != process['start_ticks']:
            return
        os.kill(process['pid'], number)
        deadline = time.monotonic() + seconds
        while start_ticks(process['pid']) == process['start_ticks'] and time.monotonic() < deadline:
            time.sleep(0.2)
    require(start_ticks(process['pid']) != process['start_ticks'], 'collector did not stop')


def session_members(session):
    members = []
    for entry in os.listdir('/proc'):
        try:
            if entry.isdigit() and os.getsid(int(entry)) == session and start_ticks(int(entry)) is not None:
                members.append(int(entry))
        except ProcessLookupError:
            pass
    return members


def remove_leftovers(state):
    """What a killed collector could not clean: children in its own session and its two run-named directories."""
    process = state.get('collector')
    if not process:
        return
    if state['boot_id'] == Path('/proc/sys/kernel/random/boot_id').read_text().strip():
        deadline = time.monotonic() + 10
        # The session id stays reserved while a member lives, so it cannot name anybody else's processes.
        while members := session_members(process['pid']):
            require(time.monotonic() < deadline, 'a collector child did not stop')
            for pid in members:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            time.sleep(0.2)
    plan = Path(state['output']) / 'evidence/plan.json'
    if plan.exists():
        run_id = json.loads(plan.read_text())['run_id']
        require(re.fullmatch(r'[0-9a-f]{64}', run_id) is not None, 'run id')
        for parent in ('/run', '/home'):
            path = Path(parent, 'wpcg-composite-' + run_id)
            if os.path.lexists(path):
                info = path.lstat()
                require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0, 'collector directory was replaced')
                shutil.rmtree(path)


def thaw():
    for cgroup in CGROUPS:
        (cgroup / 'cgroup.freeze').write_text('0')
    deadline = time.monotonic() + 10
    while not all(frozen(cgroup) == '0' for cgroup in CGROUPS):
        require(time.monotonic() < deadline, 'a service stays frozen')
        time.sleep(0.1)


def revert_probes(state):
    if 'probes' not in state['steps']:
        return
    result = companion(state, 'revert')
    # The companion also removes its root-owned directories that are empty but existed before; put those back.
    for path in reversed(result['removed_directories']):
        if path in state['directories']:
            os.mkdir(path, 0o700)
            os.chmod(path, state['directories'][path])
    state['steps'].remove('probes')
    save(state)


def revert_sibling(state):
    if 'sibling' in state['steps']:
        helper([package_script(state, 'production-canary.py'), '--revert'])
    if 'sibling-parent' in state['steps'] and os.path.lexists(SIBLING_PARENT):
        SIBLING_PARENT.rmdir()


def restore_link(state):
    link = os.readlink(CURRENT)
    if link != state['link']:
        require(link == FIXTURE_LINK, 'current is neither the fixture nor the saved release: ' + link)
        set_current(state['link'], state['link_uid'], state['link_gid'])
    if 'link' in state['steps']:  # also when an earlier attempt already restored the link
        reload_php()


def remove_fixture(state):
    require(os.readlink(CURRENT) == state['link'], 'current still needs the fixture release')
    if 'fixture' in state['steps'] and os.path.lexists(FIXTURE):
        info = FIXTURE.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0, 'fixture release was replaced')
        shutil.rmtree(FIXTURE)
        sync_directory(RELEASES)
    if 'run-canary' in state['steps'] and os.path.lexists(RUN_CANARY):
        info = RUN_CANARY.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0, 'canary file was replaced')
        RUN_CANARY.unlink()


def restore():
    """Idempotent and complete. Later steps run even if an earlier one fails; the live link never waits for cleanup errors."""
    with open(LOCK, 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not os.path.lexists(STATE):
            say('restore', result='NOTHING_TO_RESTORE')
            return []
        state, problems = load_state(), []
        for name, step in (('stop collector', lambda: stop_collector(state)), ('thaw', thaw),
                           ('canary', lambda: revert_sibling(state)),
                           ('probes', lambda: revert_probes(state)), ('current link', lambda: restore_link(state)),
                           ('fixture release', lambda: remove_fixture(state)),
                           ('leftovers', lambda: remove_leftovers(state))):
            try:
                step()
            except Exception as exc:  # every remaining step still has to run
                problems.append('%s: %s: %s' % (name, type(exc).__name__, exc))
        if not problems:
            STATE.unlink()
            sync_directory(STATE.parent)
        say('restore', result='INCOMPLETE' if problems else 'RESTORED', problems=problems, current=os.readlink(CURRENT))
        return problems


def arm_guard(seconds):
    done = run('systemd-run', '--quiet', '--collect', '--unit=' + GUARD, '--on-active=%ds' % seconds,
               '--timer-property=AccuracySec=1s', '--property=Restart=on-failure', '--property=RestartSec=15',
               '/usr/bin/python3', '-I', '-B', str(Path(__file__).resolve()), 'restore')
    require(done.returncode == 0 and prop(GUARD + '.timer', 'ActiveState') == 'active', 'guard could not be armed')


def disarm_guard():
    run('systemctl', 'stop', GUARD + '.timer')
    require(prop(GUARD + '.timer', 'ActiveState') != 'active', 'guard is still armed')


def collect(args, state, output):
    accounts = credentials(args.credentials)
    channel = os.memfd_create('wpcg-measurement', os.MFD_CLOEXEC)
    try:
        os.write(channel, json.dumps(accounts).encode())
        os.lseek(channel, 0, os.SEEK_SET)
        write_new(output / 'config.json', b'{}')
        with open(output / 'collector.log', 'xb') as log:
            process = subprocess.Popen(
                ['/usr/bin/python3', '-B', '-E', '-s', str(package_script(state, 'runner.py')), '--collect',
                 str(output / 'config.json'), str(output / 'evidence'), '--credentials-fd', str(channel)],
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, pass_fds=(channel,), env=ENV, cwd='/',
                start_new_session=True)
        state['collector'] = {'pid': process.pid, 'start_ticks': start_ticks(process.pid)}
        save(state)
    finally:
        os.close(channel)
    try:
        code = process.wait(COLLECT_SECONDS)
    except subprocess.TimeoutExpired:
        raise ValueError('collector exceeded its time limit') from None
    text = (output / 'collector.log').read_text(errors='replace').strip()
    require(code == 0 and text == TOKENS[args.scope], 'collector exit %s: %s' % (code, text[-600:]))
    result = json.loads((output / 'evidence/result.json').read_text())
    require(result['result'] == TOKENS[args.scope] and result['database_anchor_scope'] == args.scope, 'result document differs')
    require(json.loads((output / 'evidence/plan.json').read_text())['boot_id'] == state['boot_id'], 'evidence is from another boot')
    return result


def identity(state):
    return {'arch': os.uname().machine, 'boot_id': state['boot_id'], 'hostname': os.uname().nodename,
            'kernel': os.uname().release, 'kernel_version': os.uname().version,
            'machine_id_hash_algorithm': 'sha256-raw-bytes', 'machine_id_sha256': sha('/etc/machine-id'),
            'observed_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}


def verify_restored(state):
    try:
        return differences(state)
    except Exception as exc:
        return ['verification failed: %s: %s' % (type(exc).__name__, exc)]


def differences(state):
    problems = []
    if os.readlink(CURRENT) != state['link']:
        problems.append('current link differs')
    problems += ['left behind: %s' % path for path in (FIXTURE, RUN_CANARY, STATE, *([SIBLING_PARENT] if 'sibling-parent' in state['steps'] else [])) if os.path.lexists(path)]
    problems += ['%s is frozen' % cgroup.name for cgroup in CGROUPS if frozen(cgroup) != '0']
    problems += [unit + ' changed' for unit in SERVICES
                 if prop(unit, 'ActiveState') != 'active' or prop(unit, 'MainPID') != state['pids'][unit]]
    problems += ['process left behind: ' + name for name in foreign_group33()]
    status = http_until(state, state['http_before'])
    if status != state['http_before']:
        problems.append('site answers %s, before %s' % (status, state['http_before']))
    return problems


def measure(args):
    # A lost connection must not end the way back. Handlers, not SIG_IGN: the collector would inherit an ignored
    # SIGTERM and could then not stop its own children.
    for number in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(number, lambda *_: None)
    os.umask(0o022)
    output = args.output
    require(output.is_absolute() and not os.path.lexists(output), 'output must be a new absolute path')
    parent = output.parent.lstat()
    require(stat.S_ISDIR(parent.st_mode) and parent.st_uid == 0 and not parent.st_mode & 0o022, 'output parent untrusted')
    with open(HOST_STATE / 'deploy.lock', 'rb') as release_lock:
        fcntl.flock(release_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # no release may start meanwhile
        plan, state = check(args)
        state['output'] = str(output)
        output.mkdir(mode=0o700)
        say('checked', kernel=args.kernel, current=state['link'], http=state['http_before'])
        failure = None
        save(state)
        try:
            arm_guard(args.guard_seconds)
            state['steps'] += ['fixture', 'run-canary']
            save(state)
            build_fixture(plan)
            write_new(RUN_CANARY, plan['canary'], 0o644)
            state['steps'].append('link')
            save(state)
            set_current(FIXTURE_LINK, 0, 0)
            reload_php()
            require(http_until(state, '503', 20) == '503', 'site does not answer with the maintenance page')
            require(http(state, '/storage/logs/laravel.log') != '200', 'storage is readable over HTTP')
            present = companion(state, 'check', (0, 2))['present']
            state['directories'] = {path: stat.S_IMODE(os.lstat(path).st_mode) for path in present if os.path.isdir(path)}
            require(len(state['directories']) == len(present), 'an inert probe file already exists')
            state['steps'].append('probes')
            save(state)
            companion(state, 'prepare')
            if not os.path.lexists(SIBLING_PARENT):
                state['steps'].append('sibling-parent')
                save(state)
                SIBLING_PARENT.mkdir(mode=0o755)
            state['steps'].append('sibling')
            save(state)
            helper([package_script(state, 'production-canary.py'), '--prepare'])
            audit = helper([package_script(state, 'production-canary.py'), '--audit'], (0, 1))
            require(audit.get('ready') is True, 'missing prerequisites: %s' % audit.get('mandatory_missing'))
            time.sleep(3)  # let the workers settle after the HTTP checks
            say('collecting')
            result = collect(args, state, output)
            say('collected', result=result['result'])
        except Exception as exc:
            failure = '%s: %s' % (type(exc).__name__, exc)
            say('failed', reason=failure)
        problems = restore()
        if not problems:
            problems = verify_restored(state)
        lost = audit_lost()
        if failure is None and lost != state['lost_before']:
            failure = 'audit records were lost'
        if not problems:
            disarm_guard()
        summary = {'schema': 1, 'kind': 'wpcg-confinement-measurement', 'scope': args.scope, 'failure': failure,
                   'restore_problems': problems, 'current': os.readlink(CURRENT), 'http_before': state['http_before'],
                   'audit_lost': {'before': state['lost_before'], 'after': lost}, 'services': state['pids'],
                   'tool_sha256': sha(__file__)}
        write_new(output / 'host-identity.json', json.dumps(identity(state), indent=2, sort_keys=True).encode() + b'\n')
        write_new(output / 'summary.json', json.dumps(summary, indent=2, sort_keys=True).encode() + b'\n')
        files = sorted(p for p in output.rglob('*') if p.is_file())
        write_new(output / 'MANIFEST.sha256', ''.join('%s  %s\n' % (sha(p), p.relative_to(output)) for p in files).encode())
        say('finished', failure=failure, restore_problems=problems, manifest_sha256=sha(output / 'MANIFEST.sha256'))
        return 3 if problems else 2 if failure else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=('check', 'run', 'restore', 'status'))
    parser.add_argument('--kernel', help='exact release name that must be running')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--scope', choices=sorted(TOKENS), default='PRODUCTION')
    parser.add_argument('--base', type=Path, default=Path('/usr/local/libexec/wpcaregrid-php-fpm-confinement'))
    parser.add_argument('--companion', type=Path, default=Path(__file__).resolve().parent / 'fixtures.py')
    parser.add_argument('--credentials', type=Path,
                        default=Path('/etc/wpcaregrid-deploy/credentials/production-database-2.0.0.json'))
    parser.add_argument('--site', default='https://wpcaregrid.com')
    parser.add_argument('--page', default='/hu')
    parser.add_argument('--resolve', default='wpcaregrid.com:443:127.0.0.1')
    parser.add_argument('--guard-seconds', type=int, default=GUARD_SECONDS)
    args = parser.parse_args()
    args.base, args.companion = Path(os.path.abspath(args.base)), Path(os.path.abspath(args.companion))
    if args.command == 'restore':
        require(os.geteuid() == 0, 'root required')
        return 3 if restore() else 0
    if args.command == 'status':
        print(json.dumps(load_state(), indent=1) if os.path.lexists(STATE) else 'no measurement in progress')
        return 0
    require(args.kernel, '--kernel required')
    if args.command == 'check':
        _, state = check(args)
        say('check', result='READY', kernel=args.kernel, current=state['link'], http=state['http_before'], lost=state['lost_before'])
        return 0
    require(args.output, '--output required')
    return measure(args)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        say('refused', reason='%s: %s' % (type(exc).__name__, exc))
        sys.exit(3 if os.geteuid() == 0 and os.path.lexists(STATE) else 1)
