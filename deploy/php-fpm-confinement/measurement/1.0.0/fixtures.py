#!/usr/bin/env python3
"""Preserve an existing Phase B credential while managing inert 1.0.31 fixtures.

This provisioning companion does not change collector/verifier bytes or evidence.
The protected credential is inspected by lstat only, never opened or hashed.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import sys

sys.dont_write_bytecode = True
CREDENTIAL = '/etc/wpcaregrid-deploy/credentials/production-database-2.0.0.json'
FIXTURES_SHA256 = '91f7d0b9cbcd7e97c9d4cb3f10c1c720e79a5276de4919349f4ecc556b26e98f'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def protected_identity(root=Path('/'), owner=(0, 0)):
    """Metadata only. Reject links and any writable/untrusted parent."""
    root = Path(root)
    target = root / CREDENTIAL.lstrip('/')
    for parent in [root, *list(target.parents)[:-1][::-1]]:
        # Only ancestors within the synthetic/real root are relevant.
        if parent != root and root not in parent.parents:
            continue
        s = parent.lstat()
        require(stat.S_ISDIR(s.st_mode) and not stat.S_ISLNK(s.st_mode)
                and (s.st_uid, s.st_gid) == owner and not s.st_mode & 0o022,
                'protected credential parent untrusted')
    s = target.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1
            and (s.st_uid, s.st_gid) == owner and stat.S_IMODE(s.st_mode) == 0o600
            and 0 < s.st_size <= 16384, 'protected credential metadata invalid')
    return (s.st_dev, s.st_ino, s.st_mode, s.st_uid, s.st_gid, s.st_nlink,
            s.st_size, s.st_mtime_ns, s.st_ctime_ns)


def companion_document(module):
    document = module.load_inventory()
    selected = [e for e in document['files'] if e['path'] == CREDENTIAL]
    require(len(selected) == 1 and selected[0]['mode'] == '0600'
            and selected[0]['uid'] == selected[0]['gid'] == 0,
            'protected inventory entry differs')
    document['files'] = [e for e in document['files'] if e['path'] != CREDENTIAL]
    return document


def operate(module, command, root=Path('/'), owner=(0, 0), fixture_owner=None, **kwargs):
    require(command in ('check', 'prepare', 'revert'), 'unknown operation')
    before = protected_identity(root, owner)
    document = companion_document(module)
    try:
        if command == 'check':
            result = module.inspect(str(root), document, owner=fixture_owner, **kwargs)
        else:
            result = getattr(module, command)(str(root), document, owner=fixture_owner, **kwargs)
    finally:
        require(protected_identity(root, owner) == before,
                'protected credential changed during operation')
    return {'operation': command, 'protected_credential': 'EXISTING_PRESERVED',
            'fixtures': result}


def load_package(package):
    package = Path(package).resolve()
    require(package.name == '1.0.31', 'wrong package version')
    # Root execution imports code only from a root-owned non-writable tree.
    for parent in (package, *package.parents):
        s = parent.lstat()
        require(stat.S_ISDIR(s.st_mode) and s.st_uid == s.st_gid == 0
                and not s.st_mode & 0o022, 'package parent untrusted')
    manifest = (package / 'SHA256SUMS').read_bytes()
    require(hashlib.sha256(manifest).hexdigest() ==
            '1d4839bf860e5786f9a9a3dc5f4a54868547837695d5e8f1c83a5183ccc3bff3',
            'package manifest pin differs')
    for line in manifest.decode().splitlines():
        expected, name = line.split(None, 1)
        name = name.lstrip('*')
        require(not Path(name).is_absolute() and '..' not in Path(name).parts,
                'unsafe package manifest path')
        p = package / name
        s = p.lstat()
        require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1
                and s.st_uid == s.st_gid == 0 and not s.st_mode & 0o022,
                'package member untrusted')
        require(hashlib.sha256(p.read_bytes()).hexdigest() == expected,
                'package member bytes differ')
    path = package / 'acceptance/production-fixtures.py'
    require(hashlib.sha256(path.read_bytes()).hexdigest() == FIXTURES_SHA256,
            'fixture module pin differs')
    spec = importlib.util.spec_from_file_location('preserved_production_fixtures', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('check', 'prepare', 'revert'))
    parser.add_argument('--package', required=True)
    args = parser.parse_args()
    require(os.geteuid() == 0, 'root console required')
    result = operate(load_package(args.package), args.command)
    print(json.dumps(result, sort_keys=True))
    if args.command == 'check':
        report = result['fixtures']
        return 1 if report['collisions'] else (2 if report['missing'] else 0)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError):
        print(json.dumps({'result': 'REFUSED', 'reason': 'fixture_coexistence_refused'}))
        sys.exit(1)
