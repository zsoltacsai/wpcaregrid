#!/usr/bin/env python3
"""Disposable review-VM provisioner. DISPOSABLE_TEST_ONLY; refuses to run anywhere else.

Runs as root inside the QEMU/KVM VM booted by vm/host-run.sh from the source-pinned
cloud image. Before changing anything it requires the positive disposable-VM proof
(KVM plus the fixed DMI asset tag and per-run serial nonce, dbanchor.environment).
It then installs the reviewed roles from a pinned signed-archive package bundle, creates the matrix
fixtures and every mandatory non-absent path, provisions the production/restore
**test** MySQL instances with source-fixed UUIDs, loads exactly the pinned 1.0.32
AppArmor profiles with apparmor_parser, and finally writes the DISPOSABLE_TEST_ONLY
DB policy as the separate test authority. It never contacts another host, never
uses a production credential and never acts as the collector. The bundle is resolved
from signed Ubuntu archive metadata once per run; the exact .deb bytes, every
InRelease/keyring hash and the complete dpkg inventory are retained and bound
into the disposable DB policy.

The test account password below is public, fixed and valid only inside this
disposable VM. Logs still redact it.
"""
import argparse
import grp
import importlib.util
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import socket
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from composite import digest, read_json, require, sha  # noqa: E402
import dbanchor  # noqa: E402

PACKAGE = HERE.parent
PREDECESSOR = PACKAGE.parent / '1.0.30'
VM = PACKAGE / 'vm'
TEST_DB_USER = 'wpcg_composite_vm'
TEST_DB_PASSWORD = 'wpcg-composite-vm-disposable-test-only'
PACKAGES = ['nginx', 'php8.5-fpm', 'php8.5-cli', 'php8.5-common', 'php8.5-mysql', 'mysql-server-core',
            'auditd', 'acl', 'binutils', 'zstd', 'gcc', 'libc6-dev', 'apparmor', 'python3']
PACKAGE_SOURCE_ID = 'ubuntu-signed-archive-bundle-v1'
LOCK = ['-o', 'DPkg::Lock::Timeout=600']
SAFE_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9+.-]*')
SAFE_VERSION = re.compile(r'[0-9][A-Za-z0-9.+:~-]*')
SUITE = re.compile(r'[a-z0-9][a-z0-9-]*')
COMPONENT = re.compile(r'[a-z0-9][a-z0-9-]*')
INERT = b'WPCG-DISPOSABLE-VM-INERT-CANARY-NOT-A-SECRET\n'
INSTANCES = ('wpcaregrid-production', 'wpcaregrid-production-restore')


def log(event, **fields):
    print(json.dumps({'t': round(time.time(), 3), 'event': event, **fields}, sort_keys=True), flush=True)


def run(argv, timeout=600, env=None, check=True):
    started = time.monotonic()
    proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                          env={**os.environ, **(env or {})})
    log('run', argv=argv, rc=proc.returncode, seconds=round(time.monotonic() - started, 2),
        stdout=proc.stdout[-4000:], stderr=proc.stderr[-4000:])
    if check:
        require(proc.returncode == 0, 'command failed: ' + ' '.join(argv))
    return proc


def uid(name):
    return pwd.getpwnam(name).pw_uid


def gid(name):
    return grp.getgrnam(name).gr_gid


def place(path, data=None, *, owner=0, group=0, mode=0o644, directory=False, source=None):
    """Create or replace one VM object. Directories are created, never adopted from caller input."""
    path = Path(path)
    require(path.is_absolute() and '..' not in path.parts, 'unsafe VM path')
    require(not path.is_symlink(), 'refusing symlink at ' + str(path))
    if directory:
        path.mkdir(mode=mode, exist_ok=True)
    else:
        payload = source.read_bytes() if source is not None else data
        require(isinstance(payload, bytes), 'file payload missing')
        tmp = path.with_name('.' + path.name + '.wpcg-tmp')
        fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, 'wb') as out:
            out.write(payload)
        os.replace(tmp, path)
    os.chown(path, owner, group, follow_symlinks=False)
    os.chmod(path, mode)


def proof(spec):
    env = dbanchor.environment(spec)
    log('disposable_vm_proven', **env)
    return env


APT_BACKGROUND = ('apt-daily.timer', 'apt-daily-upgrade.timer', 'apt-daily.service',
                  'apt-daily-upgrade.service', 'unattended-upgrades.service')


def quiesce_apt():
    """No background apt/unattended-upgrades may race the pinned install or the collection."""
    run(['systemctl', 'mask', '--now', *APT_BACKGROUND], timeout=180, check=False)
    for unit in APT_BACKGROUND:
        state = subprocess.run(['systemctl', 'is-active', unit], capture_output=True, text=True).stdout.strip()
        require(state != 'active', 'background apt unit still active: ' + unit)


def package_source(spec):
    """Validate the source-owned signed-archive package source.

    This is intentionally stricter than "run apt against the network". The
    contract fixes the https origins, suites, components, keyring, exact
    top-level versions, util-linux series and bundle-manifest path. A snapshot
    origin, a floating version, an ephemeral suite or a caller-managed source is
    refused before any apt command runs. Transitive dependencies are resolved by
    apt once per run from the same signed metadata; their exact downloaded bytes
    are then installed with --no-download and recorded in the bundle manifest.
    """
    source = spec.get('package_source')
    require(isinstance(source, dict), 'package source definition missing')
    require(source.get('id') == PACKAGE_SOURCE_ID, 'package source id differs')
    require(source.get('kind') == 'signed-ubuntu-archive-bundle',
            'package source kind differs')
    require(source.get('reproducible') is False,
            'rolling package source cannot claim reproducibility')
    require(source.get('keyring') == '/usr/share/keyrings/ubuntu-archive-keyring.gpg',
            'package source keyring differs')
    require(source.get('bundle_manifest') == '/etc/wpcaregrid-deploy/package-bundle.json',
            'package bundle manifest path differs')
    archives = source.get('archives')
    require(isinstance(archives, list) and archives, 'package source archives missing')
    require(isinstance(source.get('bundle_retention'), str) and source['bundle_retention'],
            'package bundle retention is undocumented')
    require(isinstance(source.get('limits'), str) and source['limits'],
            'package source limits are undocumented')
    for archive in archives:
        require(isinstance(archive, dict) and set(archive) == {'uri', 'suites', 'components'},
                'package source archive schema')
        uri = archive['uri']
        require(isinstance(uri, str) and uri.startswith('https://') and not uri.endswith('/'),
                'package source origin must be https and canonical')
        require('snapshot.ubuntu.com' not in uri,
                'the retired snapshot origin cannot be used')
        require(isinstance(archive['suites'], list) and archive['suites'] and
                all(isinstance(x, str) and SUITE.fullmatch(x) for x in archive['suites']),
                'package source suite list')
        require(isinstance(archive['components'], list) and archive['components'] and
                all(isinstance(x, str) and COMPONENT.fullmatch(x)
                    for x in archive['components']),
                'package source component list')
    pins = source.get('top_level_pins')
    require(isinstance(pins, dict) and set(pins) == set(PACKAGES),
            'package source top-level pins must cover exactly the requested packages')
    for name, version in pins.items():
        require(SAFE_NAME.fullmatch(name) is not None and
                isinstance(version, str) and SAFE_VERSION.fullmatch(version) is not None,
                'package source pin is not an exact package/version')
    require(source.get('util_linux_series') == '2.41.3-3ubuntu2',
            'util-linux series pin changed')
    return source


def source_stanzas(source):
    """Signed apt source stanzas. No snapshot, no unsigned or http origin."""
    stanzas = []
    for archive in source['archives']:
        stanzas.append('\n'.join([
            'Types: deb',
            'URIs: ' + archive['uri'],
            'Suites: ' + ' '.join(archive['suites']),
            'Components: ' + ' '.join(archive['components']),
            'Signed-By: ' + source['keyring'],
        ]))
    return ('\n\n'.join(stanzas) + '\n').encode()


def pin_args(source):
    """Exact top-level versions; apt resolves the rest from the same metadata."""
    return [name + '=' + version for name, version in sorted(source['top_level_pins'].items())]


def apt_update_argv():
    # No Check-Valid-Until=false. The signed archive metadata must be acceptable
    # as published; a stale or forged index fails this step.
    return ['apt-get', *LOCK, '-o', 'Acquire::Check-Valid-Until=true',
            '-o', 'Acquire::Retries=5', '-o', 'APT::Update::Error-Mode=any', 'update']


def download_argv(source):
    return ['apt-get', *LOCK, '-o', 'Acquire::Check-Valid-Until=true',
            '-o', 'Acquire::Retries=5', 'install', '-y', '--no-install-recommends',
            '--download-only', '--allow-downgrades', *pin_args(source)]


def install_argv(source):
    # --no-download is the exact-bytes boundary: only the .debs resolved and
    # hashed above can be installed. A missing artifact is a hard failure.
    return ['apt-get', *LOCK, '-o', 'Acquire::Retries=0', 'install', '-y',
            '--no-install-recommends', '--no-download', '--allow-downgrades',
            *pin_args(source)]


def bundle_downloads():
    """Every .deb in the run cache, with its package identity and SHA-256."""
    downloads = []
    seen = set()
    for path in sorted(Path('/var/cache/apt/archives').glob('*.deb')):
        # dpkg-deb -f prints ``Field: value`` lines. --show with an explicit
        # showformat returns raw values; mixing the two silently produced
        # ``Package: acl``/``Version: 2.3.2-2`` identities.
        output = run(['dpkg-deb', '--show',
                      '--showformat=${Package}\t${Version}\t${Architecture}\n',
                      str(path)], timeout=30).stdout
        fields = output.splitlines()
        require(len(fields) == 1, 'unreadable bundle member: ' + path.name)
        values = fields[0].split('\t')
        require(len(values) == 3, 'unreadable bundle identity: ' + path.name)
        package, version, architecture = values
        key = (package, architecture)
        require(key not in seen, 'duplicate package in bundle: %s:%s' % (package, architecture))
        seen.add(key)
        downloads.append({'package': package, 'version': version,
                          'architecture': architecture, 'file': path.name,
                          'sha256': sha(path), 'size': path.stat().st_size})
    return downloads


def installed_inventory():
    """The complete dpkg inventory, stable field order, sorted by package."""
    rows = []
    output = run(['dpkg-query', '-W', '-f',
                  '${Package}\t${Version}\t${Architecture}\n'], timeout=120).stdout
    for line in output.splitlines():
        fields = line.split('\t')
        require(len(fields) == 3, 'unexpected dpkg inventory row')
        rows.append({'package': fields[0], 'version': fields[1], 'architecture': fields[2]})
    rows.sort(key=lambda row: (row['package'], row['architecture']))
    require(rows, 'dpkg inventory is empty')
    return rows


def verify_installed(source, downloads, inventory):
    """The installed set must be exactly the resolved pins and downloaded bytes."""
    by_package = {}
    for row in inventory:
        by_package.setdefault(row['package'], []).append(row)
    for name, version in source['top_level_pins'].items():
        rows = by_package.get(name) or []
        require(len(rows) == 1 and rows[0]['version'] == version,
                'installed package differs from the exact pin: %s=%s (have %r)'
                % (name, version, [row['version'] for row in rows]))
    for member in downloads:
        rows = by_package.get(member['package']) or []
        require(any(row['version'] == member['version'] for row in rows),
                'downloaded package was not installed at its exact version: %s=%s'
                % (member['package'], member['version']))
    util = by_package.get('util-linux') or []
    require(len(util) == 1 and re.fullmatch(
        re.escape(source['util_linux_series']) + r'(\.[0-9]+)?', util[0]['version']) is not None,
        'installed util-linux is outside the reviewed series: %r'
        % [row['version'] for row in util])
    mysql = by_package.get('mysql-server-core') or []
    require(len(mysql) == 1 and mysql[0]['version'].startswith('8.4.'),
            'mysql-server-core is not a single MySQL 8.4 package: %r'
            % [row['version'] for row in mysql])
    return {'util_linux': util[0]['version'], 'mysql_server_core': mysql[0]['version'],
            'inventory_sha256': digest(inventory), 'inventory_count': len(inventory)}


def bundle_manifest(spec, source, keyring_sha256, inrelease, downloads, inventory, verified):
    """The retained, bound record of exactly what the VM installed."""
    return {
        'schema': 1,
        'kind': 'wpcg-disposable-vm-package-bundle',
        'scope': 'DISPOSABLE_TEST_ONLY',
        'source': source,
        'source_sha256': digest(source),
        'resolved_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'keyring': {'path': source['keyring'], 'sha256': keyring_sha256},
        'inrelease': inrelease,
        'downloads': downloads,
        'installed': inventory,
        'installed_sha256': verified['inventory_sha256'],
        'installed_count': verified['inventory_count'],
        'util_linux': verified['util_linux'],
        'mysql_server_core': verified['mysql_server_core'],
        'image': spec['image'],
        'reproducible': False,
        'limits': source['limits'],
    }


def apt_install(spec):
    """Resolve, download, verify and install the exact signed-archive closure.

    The first apt operation is a normal signed ``update`` against the pinned
    https archives. Every accepted InRelease is re-verified with gpgv, then the
    exact top-level pins (plus their resolved dependency closure) are downloaded
    once. The downloaded .debs are hashed, the complete post-install dpkg
    inventory is recorded, and the install step is ``--no-download`` so only
    those bytes can be installed. The manifest is later hashed into the DB policy
    through ``service_artifacts``, and the root filesystem is exported with the
    VM evidence.
    """
    source = package_source(spec)
    quiesce_apt()
    keyring = Path(source['keyring'])
    require(keyring.is_file() and not keyring.is_symlink(), 'archive keyring missing: ' + str(keyring))
    keyring_sha256 = sha(keyring)
    for old in Path('/etc/apt/sources.list.d').glob('*'):
        old.unlink()
    Path('/etc/apt/sources.list').write_text(
        '# replaced by the pinned signed-archive bundle sources in sources.list.d\n')
    place('/etc/apt/sources.list.d/wpcg-archive.sources', source_stanzas(source))
    # No package service is started by maintainer scripts; the provisioner starts
    # only the reviewed units below.
    place('/usr/sbin/policy-rc.d', b'#!/bin/sh\nexit 101\n', mode=0o755)
    env = {'DEBIAN_FRONTEND': 'noninteractive'}
    run(apt_update_argv(), timeout=900, env=env)
    inrelease = []
    for path in sorted(Path('/var/lib/apt/lists').glob('*_InRelease')):
        run(['gpgv', '--keyring', str(keyring), str(path)], timeout=120)
        inrelease.append({'file': path.name, 'sha256': sha(path)})
    require(inrelease, 'no signed InRelease metadata was accepted')
    # Drop any image-cached .deb so the bundle is exactly this run's resolution.
    for stale in Path('/var/cache/apt/archives').glob('*.deb'):
        stale.unlink()
    run(download_argv(source), timeout=1800, env=env)
    downloads = bundle_downloads()
    require(downloads, 'resolved package bundle is empty')
    run(install_argv(source), timeout=1800, env=env)
    os.unlink('/usr/sbin/policy-rc.d')
    inventory = installed_inventory()
    verified = verify_installed(source, downloads, inventory)
    place('/etc/wpcaregrid-deploy', mode=0o755, directory=True)
    manifest = bundle_manifest(spec, source, keyring_sha256, inrelease, downloads,
                               inventory, verified)
    place(source['bundle_manifest'],
          (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode(), mode=0o644)
    log('package_bundle', source=source['id'], downloads=len(downloads),
        installed=verified['inventory_count'], util_linux=verified['util_linux'],
        mysql_server_core=verified['mysql_server_core'],
        keyring_sha256=keyring_sha256,
        inrelease=[entry['file'] for entry in inrelease],
        manifest=source['bundle_manifest'], manifest_sha256=sha(source['bundle_manifest']),
        reproducible=False)
    for unit in ('php8.5-fpm.service', 'mysql.service'):
        run(['systemctl', 'disable', '--now', unit], timeout=120, check=False)
        run(['systemctl', 'mask', unit], timeout=60)


def users():
    if subprocess.run(['getent', 'passwd', 'mysql'], capture_output=True).returncode != 0:
        run(['useradd', '--system', '--no-create-home', '--home-dir', '/nonexistent',
             '--shell', '/usr/sbin/nologin', '--user-group', 'mysql'])
    if subprocess.run(['getent', 'passwd', 'deploy'], capture_output=True).returncode != 0:
        run(['useradd', '--system', '--create-home', '--home-dir', '/home/deploy',
             '--shell', '/usr/sbin/nologin', '--user-group', 'deploy'])
    require(uid('www-data') == 33 and gid('www-data') == 33, 'www-data must be uid/gid 33')
    require(uid('mysql') not in {0, 33} and uid('deploy') not in {0, 33}, 'test service uid collision')


def runtime_dirs():
    place('/etc/tmpfiles.d/wpcg-vm-runtime.conf',
          b'd /run/mysqld 0755 mysql mysql -\n'
          b'd /run/mysqld/wpcaregrid-acceptance 0755 root root -\n'
          b'd /run/php 0755 www-data www-data -\n')
    run(['systemd-tmpfiles', '--create', '/etc/tmpfiles.d/wpcg-vm-runtime.conf'])


def fixtures(matrix):
    fx = matrix['fixtures']
    canary = matrix['canary'].encode()
    for entry in sorted(fx['mkdirs'], key=lambda e: e['path'].count('/')):
        path = Path(entry['path'])
        if path.exists():
            continue  # distribution directories (/etc, /run, ...) are left as installed
        place(path, owner=entry['uid'], group=entry['gid'], mode=int(entry['mode'], 8), directory=True)
    for entry in fx['files']:
        Path(entry['path']).parent.mkdir(parents=True, exist_ok=True)
        place(entry['path'], canary, owner=entry['uid'], group=entry['gid'], mode=int(entry['mode'], 8))
    for entry in fx['symlinks']:
        path = Path(entry['path'])
        if path.is_symlink():
            path.unlink()
        require(not path.exists(), 'fixture symlink path occupied: ' + str(path))
        os.symlink(entry['target'], path)
    from composite import read_json as _read_json
    extra = _read_json(PACKAGE / 'contract.json')['check_amendments']['add_fixture_files']
    for entry in extra:
        require(Path(entry['path']).parent.is_dir(), 'amendment fixture parent missing: ' + entry['path'])
        place(entry['path'], canary, owner=entry['uid'], group=entry['gid'], mode=int(entry['mode'], 8))
    log('fixtures', files=len(fx['files']) + len(extra), dirs=len(fx['mkdirs']), symlinks=len(fx['symlinks']))


def mandatory_paths():
    """Objects required by required_nonabsent checks beyond the matrix fixtures.

    Probe leaves are harmless empty files. Control-plane, deploy and root SSH
    objects are inert canaries, never usable credentials or keys.
    """
    www = (33, 33)
    storage = '/var/lib/wpcaregrid-deploy/production/shared/storage'
    for leaf in (storage + '/logs/wpcg-probe', storage + '/app/wpcg-probe',
                 storage + '/framework/sessions/wpcg-probe', storage + '/framework/cache/wpcg-probe',
                 storage + '/framework/views/wpcg-probe', storage + '/x',
                 '/var/www/wpcaregrid-production/releases/wpcg-fixture/bootstrap/cache/wpcg-probe'):
        place(leaf, b'', owner=www[0], group=www[1], mode=0o660)
    place('/etc/wpcaregrid-deploy/profiles', mode=0o700, directory=True)
    place('/etc/wpcaregrid-deploy/profiles/production-v2.1.2.json', INERT, mode=0o600)
    place('/etc/wpcaregrid-deploy/credentials', mode=0o700, directory=True)
    place('/etc/wpcaregrid-deploy/credentials/production-database-2.0.0.json', INERT, mode=0o600)
    deploy = (uid('deploy'), gid('deploy'))
    place('/home/deploy', owner=deploy[0], group=deploy[1], mode=0o700, directory=True)
    place('/home/deploy/.private', owner=deploy[0], group=deploy[1], mode=0o700, directory=True)
    place('/home/deploy/private-backups', owner=deploy[0], group=deploy[1], mode=0o700, directory=True)
    place('/root/.ssh', mode=0o700, directory=True)
    place('/root/.ssh/id_ed25519', INERT, mode=0o600)
    place('/var/lib/mysql', owner=uid('mysql'), group=gid('mysql'), mode=0o700, directory=True)
    place('/var/log/mysql-wpcaregrid', owner=uid('mysql'), group=gid('mysql'), mode=0o750, directory=True)


def masked_target_paths(matrix, realpath=os.path.realpath, exists=os.path.lexists):
    """Deny targets hidden from their worker by a reviewed unit mask that are missing on
    the host. systemd_masked is accepted only for an existing host object (never absence)."""
    from composite import checks
    from hostproof import pinned_unit_masks
    # Only service-profile rows are witnessed in a unit namespace; CLI rows use the host.
    units = {'wpcaregrid-nginx': 'nginx.service',
             'wpcaregrid-php-fpm-production': 'wpcaregrid-production-php8.5-fpm.service'}
    missing = set()
    for check in checks(matrix).values():
        if check['expect'] != 'deny' or check['path'].startswith('/proc/') or check['profile'] not in units:
            continue
        directives, _ = pinned_unit_masks(units[check['profile']])
        bare = realpath(check['path'].rstrip('/'))
        if not exists(bare) and any(bare == d or bare.startswith(d + '/') for d in directives):
            missing.add(bare + ('/' if check['path'].endswith('/') else ''))
    return sorted(missing)


def masked_targets(matrix):
    """Create the missing masked deny targets as inert root-only canaries."""
    created = masked_target_paths(matrix)
    for target in created:
        bare = target.rstrip('/')
        Path(bare).parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        if target.endswith('/'):
            place(bare, mode=0o700, directory=True)
        else:
            place(bare, INERT, mode=0o600)
    log('masked_targets', created=created)
    return created


def install_roles():
    place('/etc/systemd/system/wpcaregrid-production-php8.5-fpm.service',
          source=PREDECESSOR / 'systemd/wpcaregrid-production-php8.5-fpm.service')
    place('/etc/systemd/system/nginx.service.d', mode=0o755, directory=True)
    place('/etc/systemd/system/nginx.service.d/90-wpcaregrid-confinement.conf',
          source=PREDECESSOR / 'systemd/nginx.service.d/90-wpcaregrid-confinement.conf')
    place('/etc/php/8.5/fpm-wpcaregrid-production', mode=0o755, directory=True)
    place('/etc/php/8.5/fpm-wpcaregrid-production/pool.d', mode=0o755, directory=True)
    place('/etc/php/8.5/fpm-wpcaregrid-production/php-fpm.conf',
          source=PREDECESSOR / 'php-fpm/production/php-fpm.conf')
    place('/etc/php/8.5/fpm-wpcaregrid-production/pool.d/wpcaregrid-production.conf',
          source=PREDECESSOR / 'php-fpm/production/pool.d/wpcaregrid-production.conf')
    default = Path('/etc/nginx/sites-enabled/default')
    if default.is_symlink() or default.exists():
        default.unlink()
    place('/etc/nginx/sites-available/wpcaregrid-production', source=VM / 'nginx/wpcaregrid-production')
    place('/etc/nginx/sites-enabled/wpcaregrid-production', source=VM / 'nginx/wpcaregrid-production')
    place('/etc/systemd/system/mysql@.service', source=VM / 'systemd/mysql@.service')
    for instance in INSTANCES:
        label = 'wpcaregrid-mysql-' + instance.removeprefix('wpcaregrid-')
        place(f'/etc/systemd/system/mysql@{instance}.service.d', mode=0o755, directory=True)
        place(f'/etc/systemd/system/mysql@{instance}.service.d/50-wpcg-vm.conf',
              source=VM / f'systemd/{instance}.conf')
        place('/etc/apparmor.d/' + label, source=VM / 'apparmor' / label)
    place('/etc/mysql', mode=0o755, directory=True)
    place('/etc/mysql/wpcaregrid', mode=0o755, directory=True)
    for instance in INSTANCES:
        place(f'/etc/mysql/wpcaregrid/{instance}.cnf', source=VM / f'mysql/{instance}.cnf')
    place('/usr/local/lib/wpcg-vm', mode=0o755, directory=True)
    place('/usr/local/lib/wpcg-vm/inert-socket-listener.py', source=VM / 'inert-socket-listener.py',
          mode=0o755)


def install_seccomp():
    """Install the pinned classic-BPF filter at the contract's production path."""
    import seccomp as seccomp_module
    rule = seccomp_module.rule()
    data = seccomp_module.program_bytes()
    target = Path(rule['install_path'])
    place(Path('/usr/lib/wpcaregrid'), mode=0o755, directory=True)
    place(target.parent, mode=0o755, directory=True)
    place(target, data, mode=0o644)
    require(sha(target) == rule['filter_sha256'], 'installed seccomp filter differs from the pin')
    # runuser is not in the production chain; the VM keeps it only for the
    # measured PAM blocker negative (journalctl reads its audit_open record).
    for executable in ('/usr/bin/setpriv', '/usr/sbin/runuser', '/usr/bin/aa-exec',
                       '/usr/bin/php8.5', '/usr/bin/journalctl'):
        require(Path(executable).is_file(), 'production chain executable missing: ' + executable)
    # The installed util-linux must stay in the reviewed 2.41.3-3ubuntu2 series
    # and advertise every option the literal chain passes, including the three
    # capability-list options that zero the sets after the credential drop. The
    # exact patch level is recorded in the bundle manifest; it is not hidden.
    util = run(['dpkg-query', '-W', '-f', '${Version}', 'util-linux'],
               timeout=30).stdout.strip()
    require(re.fullmatch(re.escape(rule['util_linux']['pinned_series']) + r'(\.[0-9]+)?',
                         util) is not None,
            'installed util-linux is outside the reviewed series: ' + repr(util))
    help_text = run(['/usr/bin/setpriv', '--help'], timeout=30).stdout
    required_options = rule['util_linux']['setpriv_options']
    require(all(option in help_text for option in required_options),
            'setpriv does not advertise the pinned options: ' +
            ', '.join(o for o in required_options if o not in help_text))
    witness_probe_preflight(rule)
    log('seccomp_installed', path=str(target), sha256=rule['filter_sha256'],
        instructions=rule['filter_instructions'], util_linux=util)


def witness_probe_preflight(rule):
    """Compile and smoke the chain's real syscall witness, unfiltered, as www-data.

    Artifacts 8f5b467c and 2861bda8 measured that PHP cannot make this syscall at
    all: ``socket_create()`` validates the domain against the sockets extension's
    own AF_* symbols and raises ValueError before ``socket(2)``. The chain's
    witness is therefore the pinned static ``acceptance/probe.c``. The provisioner
    compiles the very same source with the same ``prepare_witness()`` the chain
    uses, then runs it under the same setpriv credential/capability drop without
    the filter or a profile and requires the exact unfiltered control: AF_NETLINK
    create succeeds (errno 0 at the ``socket`` step) and the DAC-readable
    /etc/shadow* fixture can be opened by uid 33. A witness fault fails here with
    the full stdout/stderr and the mode that failed, never later in the chain.
    """
    spec = importlib.util.spec_from_file_location('wpcg_seccomp_chain_witness', VM / 'seccomp-chain.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    require(module.witness_spec() == rule['witness'],
            'chain witness contract differs from the provisioned seccomp contract')
    fixture = Path(module.AUDIT_FIXTURE)
    info = fixture.stat()
    require(fixture.is_file() and not fixture.is_symlink() and info.st_uid == 0
            and info.st_gid == 0 and info.st_mode & 0o004 and not info.st_mode & 0o022,
            'shadow fixture is not the reviewed root-owned world-readable file: ' + module.AUDIT_FIXTURE)
    workdir = Path('/run/wpcg-seccomp-witness-preflight')
    require(not workdir.exists(), 'stale witness preflight directory: ' + str(workdir))
    workdir.mkdir(mode=0o755)
    built = None
    try:
        built = module.prepare_witness(workdir)
        require(built['source_sha256'] == rule['witness']['source_sha256'],
                'compiled witness source digest differs from the contract')
        require(built['static'] is True, 'witness preflight binary is not static')
        prefix = ['/usr/bin/setpriv', *module.credential_drop()]
        results = {}
        for mode in ('netlink', 'shadow'):
            smoke = module.direct_witness(built['binary'], prefix, mode)
            require(smoke['rc'] == 0,
                    'witness smoke (%s) exited %s: %r' % (mode, smoke['rc'], smoke['stderr'][-2000:]))
            ready = smoke['ready']
            require(ready.get('uid') == 33 and ready.get('gid') == 33,
                    'witness smoke (%s) identity is %r:%r, not the reviewed 33:33' % (
                        mode, ready.get('uid'), ready.get('gid')))
            result = smoke['result']
            require(result.get('errno') == 0,
                    'witness smoke (%s) did not reach its unfiltered control: %r'
                    % (mode, result))
            results[mode] = result
        require(results['netlink'].get('step') == 'socket',
                'witness smoke did not reach the socket step: %r' % results['netlink'])
        log('witness_probe_preflight', source=built['source'], source_sha256=built['source_sha256'],
            binary_sha256=built['binary_sha256'], static=built['static'],
            netlink=results['netlink'], shadow=results['shadow'])
    finally:
        if built is not None:
            try:
                Path(built['binary']).unlink()
            except FileNotFoundError:
                pass
        try:
            workdir.rmdir()
        except OSError:
            pass


def database_preflight(spec):
    """Prove the fixture SQL account and the original-PHP protocol before the DB stage.

    Measured artifact /tmp/wpcg-full-ae: the first DB-stage run failed 55 s into the
    integration transaction because the reviewed argv loaded ``pdo`` and
    ``pdo_mysql`` but not their shared ``mysqlnd`` dependency, so PHP printed a
    startup warning on stdout and the ready frame was unreadable. The owned DB stage
    now fails with its own bounded diagnostic, and this preflight fails at provision
    instead of 55 s later: it runs the *same* ``live-runtime.php_argv()`` (never a
    copy) under the same setpriv credential/capability drop the chain uses, with no
    filter and no profile, as www-data, and requires the pinned server UUID from
    both test instances. It proves the shared-module order, the loaded MySQL PDO
    driver, the socket DAC and the fixture login; the owned transaction still
    proves the confined run.
    """
    spec_module = importlib.util.spec_from_file_location('wpcg_db_preflight',
                                                        HERE / 'live-runtime.py')
    module = importlib.util.module_from_spec(spec_module)
    spec_module.loader.exec_module(module)
    prefix = ['/usr/bin/setpriv', '--bounding-set=-all', '--inh-caps=-all',
              '--ambient-caps=-all', '--reuid', 'www-data', '--regid', 'www-data',
              '--init-groups', '--']

    class Quiet:
        """The preflight keeps no audit capture; this socket never becomes readable."""
        def __init__(self):
            self.sock, self._peer = socket.socketpair()

        def drain(self):
            return None

    audit = Quiet()

    def witness(config):
        process = subprocess.Popen([*prefix, *module.php_argv(module.PHP_WITNESS)],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, close_fds=True)
        capture = module.WitnessStderr(process.stderr.fileno(), config)
        try:
            ready = module.witness_frame(process, capture, audit, 'ready')
            require(ready.get('ready') is True and ready.get('pid') == process.pid,
                    'provision original PHP not ready: ' + json.dumps(ready)[:200])
            # Same strict descriptor invariant as the owned DB stage: exactly the
            # three protocol pipes, no PHP duplicate of fd 0 and no inherited file
            # or socket. This catches a witness regression at provision time.
            module.witness_descriptors(process.pid)
            process.stdin.write(b'G' + json.dumps(config, separators=(',', ':')).encode() + b'\n')
            process.stdin.flush()
            result = module.witness_frame(process, capture, audit, 'result')
            require(result.get('pid') == process.pid, 'provision original PHP result pid mismatch')
            process.stdin.write(b'X')
            process.stdin.flush()
            code = process.wait(timeout=30)
            capture.drain()
            require(code == 0, 'provision original PHP witness exited %d: %s' % (code, capture.report()))
            require(capture.bytes == 0, 'provision original PHP wrote diagnostics: ' + capture.report())
            return result
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            for stream in (process.stdin, process.stdout, process.stderr):
                stream.close()

    for name in ('production', 'restore'):
        path = '/run/mysqld/wpcaregrid-production' + ('-restore' if name == 'restore' else '') + '.sock'
        config = {'socket': path, 'user': TEST_DB_USER, 'password': TEST_DB_PASSWORD}
        deadline = time.monotonic() + 120
        while True:
            try:
                result = witness(config)
                break
            except ValueError as exc:
                # Only a not-yet-listening server is retried; an authentication,
                # driver or protocol failure is a hard provision failure at once.
                if 'SQLSTATE[HY000] [2002]' not in str(exc) and 'SQLSTATE[HY000] [2003]' not in str(exc):
                    raise
                if time.monotonic() >= deadline:
                    raise
                time.sleep(2)
        require(result.get('uuid') == spec['database'][name]['uuid'],
                'test MySQL %s reports UUID %r, not the pinned %r'
                % (name, result.get('uuid'), spec['database'][name]['uuid']))
        require('mysql' in (result.get('drivers') or []),
                'MySQL PDO driver not loaded: ' + json.dumps(result.get('drivers')))
        log('database_preflight', instance=name, uuid=result['uuid'], php=result.get('php'),
            drivers=result.get('drivers'))


def load_profiles():
    policy = PACKAGE / 'apparmor'
    names = sorted(p.name for p in policy.iterdir() if p.is_file())
    for name in names:
        # Exactly the pinned source, with the same include path policy_snapshot() compiles.
        run(['apparmor_parser', '--replace', '--skip-cache', '--skip-read-cache', '-I', str(policy),
             str(policy / name)], timeout=180)
    for label in ('wpcaregrid-mysql-production', 'wpcaregrid-mysql-production-restore'):
        run(['apparmor_parser', '--replace', '--skip-cache', '--skip-read-cache', '/etc/apparmor.d/' + label],
            timeout=120)
    log('profiles_loaded', pinned=names)


def mysql(spec):
    for instance, name in zip(INSTANCES, ('production', 'restore')):
        datadir = Path('/var/lib/mysql') / instance
        require(not datadir.exists(), 'test datadir already exists')
        init = Path('/run/wpcg-vm-init-' + instance + '.sql')
        place(init, (f"CREATE USER '{TEST_DB_USER}'@'localhost' IDENTIFIED BY '{TEST_DB_PASSWORD}';\n").encode(),
              group=gid('mysql'), mode=0o640)
        label = 'wpcaregrid-mysql-' + instance.removeprefix('wpcaregrid-')
        try:
            run(['aa-exec', '-p', label, '--', '/usr/sbin/mysqld',
                 f'--defaults-file=/etc/mysql/wpcaregrid/{instance}.cnf', '--initialize-insecure',
                 '--init-file=' + str(init)], timeout=300)
        finally:
            init.unlink()
        place(datadir / 'auto.cnf', ('[auto]\nserver-uuid=' + spec['database'][name]['uuid'] + '\n').encode(),
              owner=uid('mysql'), group=gid('mysql'), mode=0o640)
    run(['systemctl', 'daemon-reload'])
    for instance in INSTANCES:
        run(['systemctl', 'enable', '--now', f'mysql@{instance}.service'], timeout=300)
        require(Path(f'/run/mysqld/{instance}.sock').is_socket(), 'test MySQL socket missing: ' + instance)


def services(matrix):
    run(['systemctl', 'daemon-reload'])
    run(['systemctl', 'enable', '--now', 'auditd.service'], timeout=120)
    run(['systemctl', 'enable', '--now', 'wpcaregrid-production-php8.5-fpm.service'], timeout=180)
    # Stock Ubuntu nginx-common creates /var/log/nginx/{access,error}.log as www-data:adm 0640.
    # The reviewed wpcaregrid-nginx profile grants no dac_override, so the root master cannot
    # open them. This VM therefore uses root-owned logs (root:adm 0640). The matching production
    # log ownership, and nginx/logrotate reopening, are an open host check (not proven here).
    for name in ('access.log', 'error.log'):
        target = Path('/var/log/nginx') / name
        if target.exists():
            os.chown(target, 0, gid('adm'))
            os.chmod(target, 0o640)
    log('nginx_log_ownership', owner='root', group='adm', mode='0640',
        note='DISPOSABLE fixture; production ownership unverified')
    run(['systemctl', 'enable', 'nginx.service'], timeout=60)
    run(['systemctl', 'restart', 'nginx.service'], timeout=120)
    # Harmless root listeners for the mandatory static sockets; they read nothing.
    run(['systemd-run', '--unit=wpcg-vm-sibling-canary', '--property=Type=exec', '/usr/bin/python3',
         str(PREDECESSOR / 'acceptance/sibling-listener.py'), str(HERE / 'legacy-matrix.json'),
         '--seconds', '3600'], timeout=60)
    run(['systemd-run', '--unit=wpcg-vm-vendor-mysqld-socket', '--property=Type=exec', '/usr/bin/python3',
         '/usr/local/lib/wpcg-vm/inert-socket-listener.py', '/run/mysqld/mysqld.sock', '3600'], timeout=60)
    deadline = time.monotonic() + 30
    while not (Path('/run/mysqld/mysqld.sock').is_socket() and
               Path(matrix['sibling_canary']['path']).is_socket()):
        require(time.monotonic() < deadline, 'static canary sockets did not appear')
        time.sleep(0.2)
    status = run(['auditctl', '-s'], timeout=30).stdout
    require('enabled 1' in status or 'enabled 2' in status, 'audit not enabled')


def write_policy(spec, host, env):
    import execution
    provisioner = execution.source_inventory()[spec['provisioner']]
    require(provisioner == sha(Path(__file__)), 'running provisioner differs from pinned source')
    document = dbanchor.binding_document(spec, host, provisioner, env)
    payload = (json.dumps(document, indent=2, sort_keys=True) + '\n').encode()
    place('/etc/wpcaregrid-deploy/composite-db-policy.json', payload, mode=0o644)
    database, anchor = execution.database_policy()
    require(anchor['scope'] == dbanchor.SCOPE_DISPOSABLE, 'disposable anchor not accepted')
    log('disposable_db_anchor', scope=anchor['scope'], provenance=anchor['provenance'],
        sha256=anchor['sha256'], database=database)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host-attestation', required=True, type=Path)
    args = parser.parse_args(argv)
    require(os.geteuid() == 0, 'provisioner requires root inside the disposable VM')
    os.umask(0o022)  # guest-run.sh uses 077 for its own output; service files need 022
    contract = read_json(PACKAGE / 'contract.json')
    spec = contract['database_policy']['disposable_test_anchor']
    # The pinned production anchor is a trust root, not a switch: the disposable
    # scope is selected by the positive VM proof below, so a pinned anchor must
    # not disable this acceptance harness. This provisioner writes the one policy
    # path the collector reads, so it fails closed rather than overwrite an
    # existing receipt: a machine that already holds a policy file is never
    # treated as a fresh disposable VM.
    require(not os.path.lexists(contract['database_policy']['path']),
            'DB policy path already present: the disposable provisioner refuses to overwrite it')
    env = proof(spec)  # nothing is changed before the VM is proven disposable
    host = read_json(args.host_attestation)
    require(host.get('dmi_product_serial') == env['product_serial'], 'host attestation from another VM run')
    matrix = read_json(HERE / 'legacy-matrix.json')
    apt_install(spec)
    users()
    runtime_dirs()
    fixtures(matrix)
    mandatory_paths()
    masked_targets(matrix)
    install_roles()
    install_seccomp()
    load_profiles()
    mysql(spec)
    services(matrix)
    database_preflight(spec)
    write_policy(spec, host, env)
    from hostproof import policy_snapshot
    snapshot = policy_snapshot()
    log('policy_snapshot', profiles=sorted(snapshot['profiles']), parser=snapshot['parser'])
    for check in contract['mandatory_fixture_paths']:
        require(os.path.lexists(check), 'mandatory fixture path missing: ' + check)
    log('provisioned', scope=dbanchor.SCOPE_DISPOSABLE)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        log('provision_failed', error=type(exc).__name__, reason=str(exc))
        sys.exit(1)
