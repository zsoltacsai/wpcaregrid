#!/usr/bin/env python3
"""DISPOSABLE_TEST_ONLY: rehearse measurement/1.0.0/measure.py on a guest that looks like the production host.

Runs inside the VM after the package's own provisioner. The guest gets a real-style release with an absolute `current`
link and loses the fixture release and probes. Three runs: the tool and the collector are killed while the services are
frozen (the guard must recover alone); the guard fires while the tool waits (the tool must report failure); a full
measurement. After each one the host tree must be exactly what it was.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import time

sys.dont_write_bytecode = True
PACKAGES = Path('/opt/wpcg-src/deploy/php-fpm-confinement')
TOOL = PACKAGES / 'measurement/1.0.0/measure.py'
ACCEPTANCE = PACKAGES / '1.0.31/acceptance'
APP = Path('/var/www/wpcaregrid-production')
DATA = Path('/var/lib/wpcaregrid-deploy/production')
SHA = '0123456789abcdef0123456789abcdef01234567'
LIVE = APP / 'releases' / SHA
STATE = Path('/root/wpcg-measurement-state.json')
FREEZE = [Path('/sys/fs/cgroup/system.slice') / u / 'cgroup.events'
          for u in ('nginx.service', 'wpcaregrid-production-php8.5-fpm.service')]
CREDENTIALS = Path('/root/wpcg-vm-credentials.json')


def require(ok, message):
    if not ok:
        raise SystemExit('TOOL_TEST_FAILED: ' + message)


def production_like():
    subprocess.run(['systemctl', 'stop', 'wpcg-vm-sibling-canary.service'], check=True)
    inventory = json.loads((ACCEPTANCE / 'production-fixtures.json').read_text())
    for entry in inventory['files']:
        if 'credentials' not in entry['path']:
            Path(entry['path']).unlink(missing_ok=True)
    shutil.rmtree('/etc/letsencrypt/archive/other.example')
    for entry in inventory['directories']:  # the package's provisioner uses other modes than its production inventory
        if Path(entry['path']).is_dir():
            os.chmod(entry['path'], int(entry['mode'], 8))
    shutil.rmtree(APP / 'releases/wpcg-fixture')
    os.unlink('/run/mysqld/wpcg-fixture-canary')
    os.rmdir('/run/mysqld/wpcaregrid-acceptance')  # not there after a production boot
    site = Path('/etc/nginx/sites-enabled/wpcaregrid-production')
    text = site.read_text()
    require(text.count('$realpath_root') == 1, 'nginx fixture changed')
    site.write_text(text.replace('$realpath_root', '$document_root'))  # as on production: PHP sees the `current` path
    subprocess.run(['systemctl', 'reload', 'nginx.service'], check=True)
    for directory in (LIVE, LIVE / 'public', LIVE / 'bootstrap', LIVE / 'bootstrap/cache'):
        directory.mkdir(mode=0o755)
    (LIVE / 'public/index.php').write_text('<?php echo "LIVE RELEASE";\n')
    for name in ('.env', 'storage', 'vendor'):
        os.symlink(DATA / 'shared' / name, LIVE / name)
    os.unlink(APP / 'current')
    os.symlink(LIVE, APP / 'current')
    for name in ('workers-disabled', 'scheduler-paused', 'deploy.lock'):
        (DATA / 'state' / name).touch(mode=0o600)
    spec = importlib.util.spec_from_file_location('provision', ACCEPTANCE / 'vm-provision.py')
    provision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(provision)
    account = {'username': provision.TEST_DB_USER, 'password': provision.TEST_DB_PASSWORD}
    CREDENTIALS.touch(mode=0o600)
    CREDENTIALS.write_text(json.dumps({'target': account, 'isolated': account}))


def snapshot():
    """Every object below the trees the tool or the companion may touch. Log contents are left out."""
    result = {}
    for root in (APP, DATA, Path('/etc/wpcaregrid-deploy'), Path('/etc/letsencrypt'), Path('/run/mysqld'), Path('/root')):
        for directory, names, files in os.walk(root):
            for name in ['.'] + names + files:
                path = Path(directory) / name
                info = path.lstat()
                content = None
                if stat.S_ISLNK(info.st_mode):
                    content = os.readlink(path)
                elif stat.S_ISREG(info.st_mode) and '/logs/' not in str(path):
                    content = hashlib.sha256(path.read_bytes()).hexdigest()
                result[str(path)] = [stat.S_IFMT(info.st_mode), stat.S_IMODE(info.st_mode), info.st_uid, info.st_gid, content]
    for parent in ('/run', '/home'):  # the collector's own run-named directories
        for path in Path(parent).glob('wpcg-composite-' + '[0-9a-f]' * 64):
            result[str(path)] = 'collector directory'
    result['group 33 python'] = subprocess.run(['pgrep', '-c', '-U', '33', 'python'], capture_output=True, text=True).stdout
    return result


def command(action, *extra):
    return ['/usr/bin/python3', '-I', '-B', str(TOOL), action, '--kernel', os.uname().release, '--scope', 'DISPOSABLE_TEST_ONLY',
            '--base', str(PACKAGES), '--companion', str(PACKAGES / 'production-fixture-coexistence/1.0.0/fixtures.py'),
            '--credentials', str(CREDENTIALS), '--site', 'http://127.0.0.1', '--page', '/', '--resolve', '', *extra]


def frozen():
    return ['frozen 1' in path.read_text() for path in FREEZE]


def body():
    return subprocess.run(['curl', '-s', '--max-time', '10', 'http://127.0.0.1/'], capture_output=True, text=True).stdout


def until(condition, seconds, message):
    deadline = time.monotonic() + seconds
    while not condition():
        require(time.monotonic() < deadline, message)
        time.sleep(0.2)


def same(before, name):
    require(not any(frozen()), name + ': a service is still frozen')
    require(body() == 'LIVE RELEASE', name + ': the live release does not answer')
    after = snapshot()
    different = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    require(not different, name + ': host differs: ' + str(different[:20]))
    units = subprocess.run(['systemctl', 'is-active', 'wpcg-measurement-guard.timer', 'wpcg-measurement-guard.service',
                            'wpcg-production-sibling-canary.service'], capture_output=True, text=True).stdout.split()
    require('active' not in units, name + ': a unit is left: ' + str(units))
    print('TOOL_TEST_OK', name, flush=True)


def main():
    require(os.environ.get('WPCG_ISOLATED_VM_TEST') == '1', 'disposable VM only')
    subprocess.run(['systemd-detect-virt', '--vm', '--quiet'], check=True)
    sys.path.insert(0, str(ACCEPTANCE))
    import composite
    import dbanchor
    dbanchor.environment(composite.reviewed_contract()['database_policy']['disposable_test_anchor'])
    os.umask(0o022)
    production_like()
    require(body() == 'LIVE RELEASE', 'live release does not answer before the test')
    before = snapshot()

    checked = subprocess.run(command('check'), capture_output=True, text=True)
    print(checked.stdout, checked.stderr, flush=True)
    require(checked.returncode == 0, 'check refused')
    (DATA / 'state/workers-disabled').unlink()
    refused = subprocess.run(command('run', '--output', '/run/wpcg-refused'), capture_output=True, text=True)
    print(refused.stdout, refused.stderr, flush=True)
    require(refused.returncode == 1 and not Path('/run/wpcg-refused').exists(), 'open fence was not refused')
    (DATA / 'state/workers-disabled').touch(mode=0o600)
    same(before, 'refusal')

    # 1. Tool and collector are gone while both services are frozen. Only the guard is left.
    tool = subprocess.Popen(command('run', '--output', '/run/wpcg-composite-e2e-killed', '--guard-seconds', '120'))
    # The collector's uid 33 child and its temporary directories exist from here on.
    until(lambda: all(frozen()) and any(Path('/run').glob('wpcg-composite-*/scm.sock')), 110, 'collector did not get far enough')
    collector = json.loads(STATE.read_text())['collector']['pid']
    tool.kill()
    os.kill(collector, signal.SIGKILL)
    tool.wait()
    require(os.readlink(APP / 'current') == 'releases/wpcg-fixture' and all(frozen()), 'kill came too late to prove anything')
    require(snapshot()['group 33 python'].strip() == '1', 'no orphan to clean up')
    until(lambda: not STATE.exists(), 150, 'guard did not restore the host')
    time.sleep(3)
    same(before, 'guard after kill')

    # 2. The guard fires while tool and collector are alive.
    late = subprocess.run(command('run', '--output', '/run/wpcg-composite-e2e-late', '--guard-seconds', '40'))
    require(late.returncode == 2, 'interrupted run returned %s' % late.returncode)
    time.sleep(3)
    same(before, 'guard before the end')

    # 3. The real thing.
    full = subprocess.run(command('run', '--output', '/run/wpcg-composite-e2e-measured'))
    require(full.returncode == 0, 'measurement returned %s' % full.returncode)
    output = Path('/run/wpcg-composite-e2e-measured')
    require(subprocess.run(['sha256sum', '--quiet', '-c', 'MANIFEST.sha256'], cwd=output).returncode == 0, 'manifest')
    summary = json.loads((output / 'summary.json').read_text())
    require(summary['failure'] is None and summary['restore_problems'] == [], 'summary')
    same(before, 'measurement')
    print('TOOL_TEST_PASSED (DISPOSABLE_TEST_ONLY)')


if __name__ == '__main__':
    main()
