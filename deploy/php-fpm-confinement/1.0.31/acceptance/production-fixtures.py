#!/usr/bin/python3
"""Prepare the explicit inert production-acceptance fixture inventory.

This is a source-only, root-console preparation helper. It never creates a real
SSH key, certificate, database credential or other secret. Every file payload is
the inert canary text recorded in ``production-fixtures.json``; the inventory is
the production-safe subset of the reviewed disposable provisioner
(``acceptance/vm-provision.py``) and the immutable matrix fixtures.

Safety rules:

* The whole inventory is preflighted before the first write. Any existing object
  whose type, symlink state, owner, mode, link count, size or bytes differ from
  the exact expected inert entry is a collision; the run refuses and changes
  nothing.
* Files are created with ``O_CREAT|O_EXCL|O_NOFOLLOW`` at the exact mode and
  uid/gid 0. No existing file is replaced or chmod/chowned.
* Parent components must be real, root-owned, non-group/other-writable
  directories. Only the inventory's own leaf directories are created. Every
  inventory directory mode is exact per entry, never a blanket range: the
  measured production ``/etc/wpcaregrid-deploy/profiles`` is 0755 because the
  root installer's reviewed invariant for required directories is root
  ownership plus no group/other write, while ``/root/.ssh`` and the
  credentials directory stay 0700.
* ``--revert`` removes only files that still match the inert bytes/metadata, and
  only empty inventory leaf directories. A changed file refuses the whole
  revert.

Commands (root console, read-only check first)::

    python3 deploy/php-fpm-confinement/1.0.31/acceptance/production-fixtures.py --check
    python3 deploy/php-fpm-confinement/1.0.31/acceptance/production-fixtures.py --prepare
    python3 deploy/php-fpm-confinement/1.0.31/acceptance/production-fixtures.py --revert

No host mutation happens by running this source file in CI; prepare/revert are
root-only and are not invoked by the collector.
"""
import argparse
import base64
import errno
import json
import os
from pathlib import Path
import re
import stat
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from composite import read_json, require  # noqa: E402

INVENTORY = HERE / 'production-fixtures.json'
KIND = 'wpcg-production-acceptance-inert-fixtures'
SCOPE = 'PRODUCTION_ACCEPTANCE_FIXTURES_INERT_ONLY'
MODE = re.compile(r'0[0-7]{3}')
HEX = re.compile(r'[0-9a-f]{64}')


def _entry(path):
    path = Path(path)
    require(path.is_absolute() and '..' not in path.parts and str(path) == path.as_posix(),
            'unsafe fixture path')
    return path


def load_inventory(path=INVENTORY):
    doc = read_json(Path(path))
    require(doc.get('schema') == 1 and doc.get('kind') == KIND and doc.get('scope') == SCOPE,
            'fixture inventory header')
    canaries = doc.get('canaries')
    require(isinstance(canaries, dict) and canaries, 'fixture canaries')
    for name, canary in canaries.items():
        require(isinstance(name, str) and isinstance(canary, dict), 'fixture canary schema')
        raw = base64.b64decode(canary.get('content_b64', ''), validate=True)
        require(len(raw) == canary.get('size') and __import__('hashlib').sha256(raw).hexdigest() ==
                canary.get('sha256') and HEX.fullmatch(canary.get('sha256')) is not None,
                'fixture canary digest')
        require(b'PRIVATE KEY' not in raw and b'ssh-' not in raw, 'fixture canary is key material')
    seen = set()
    inventory_dirs = set()
    for entry in doc.get('directories', []):
        require(isinstance(entry, dict), 'fixture directory schema')
        target = _entry(entry.get('path'))
        require(target not in seen, 'duplicate fixture path')
        seen.add(target)
        inventory_dirs.add(target)
        require(MODE.fullmatch(str(entry.get('mode'))) is not None, 'fixture directory mode')
        require(entry.get('uid') == 0 and entry.get('gid') == 0, 'fixture directory ownership')
        require(isinstance(entry.get('source'), str) and entry['source'], 'fixture directory source')
    for entry in doc.get('files', []):
        require(isinstance(entry, dict), 'fixture file schema')
        target = _entry(entry.get('path'))
        require(target not in seen, 'duplicate fixture path')
        seen.add(target)
        require(MODE.fullmatch(str(entry.get('mode'))) is not None, 'fixture file mode')
        require(entry.get('uid') == 0 and entry.get('gid') == 0, 'fixture file ownership')
        require(entry.get('canary') in canaries, 'fixture file canary')
        require(isinstance(entry.get('source'), str) and entry['source'], 'fixture file source')
        require(not str(target).endswith('/'), 'fixture file path')
    for directory in inventory_dirs:
        require(not str(directory).endswith('/'), 'fixture directory path')
    doc['_canary_bytes'] = {name: base64.b64decode(canary['content_b64'], validate=True)
                            for name, canary in canaries.items()}
    doc['_inventory_dirs'] = inventory_dirs
    return doc


def _target(root, path):
    return Path(root) / Path(path).relative_to('/')


def _lstat(path):
    return os.lstat(path)


def _read_nofollow(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        chunks, total = [], 0
        while total <= (1 << 20):
            block = os.read(fd, 65536)
            if not block:
                break
            chunks.append(block)
            total += len(block)
        return b''.join(chunks), os.fstat(fd)
    finally:
        os.close(fd)


def _ancestors(path):
    parts = Path(path).relative_to('/').parts
    current = Path('/')
    for part in parts[:-1]:
        current = current / part
        yield current


def _bound_owner(entry, owner):
    """Production expects the inventory's root ownership; a test sandbox may override."""
    return (entry['uid'], entry['gid']) if owner is None else (int(owner[0]), int(owner[1]))


def _check_parent_chain(root, path, inventory_dirs, owner=None):
    problems = []
    for ancestor in _ancestors(path):
        target = _target(root, ancestor)
        if not os.path.lexists(target):
            if ancestor not in inventory_dirs:
                problems.append((str(ancestor), 'unlisted parent missing'))
            continue
        st = _lstat(target)
        expected_owner = (0, 0) if owner is None else (int(owner[0]), int(owner[1]))
        if not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode):
            problems.append((str(ancestor), 'parent is not a real directory'))
        elif (st.st_uid, st.st_gid) != expected_owner:
            problems.append((str(ancestor), 'parent ownership differs'))
        elif st.st_mode & 0o022:
            problems.append((str(ancestor), 'parent is group/other writable'))
    return problems


def _dir_problem(root, entry, owner=None):
    target = _target(root, entry['path'])
    if not os.path.lexists(target):
        return (str(entry['path']), 'missing')
    st = _lstat(target)
    if not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode):
        return (str(entry['path']), 'not a real directory')
    if (st.st_uid, st.st_gid) != _bound_owner(entry, owner):
        return (str(entry['path']), 'directory ownership differs')
    if stat.S_IMODE(st.st_mode) != int(entry['mode'], 8):
        return (str(entry['path']), 'directory mode differs')
    return None


def _file_problem(root, entry, canary, owner=None):
    target = _target(root, entry['path'])
    if not os.path.lexists(target):
        return (str(entry['path']), 'missing')
    st = _lstat(target)
    if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
        return (str(entry['path']), 'not a regular file')
    if st.st_nlink != 1:
        return (str(entry['path']), 'hardlink collision')
    if (st.st_uid, st.st_gid) != _bound_owner(entry, owner):
        return (str(entry['path']), 'file ownership differs')
    if stat.S_IMODE(st.st_mode) != int(entry['mode'], 8):
        return (str(entry['path']), 'file mode differs')
    if st.st_size != len(canary):
        return (str(entry['path']), 'file size differs')
    try:
        payload, fd_stat = _read_nofollow(target)
    except OSError:
        return (str(entry['path']), 'file unreadable without following links')
    if (fd_stat.st_dev, fd_stat.st_ino) != (st.st_dev, st.st_ino):
        return (str(entry['path']), 'file changed during inspection')
    if payload != canary:
        return (str(entry['path']), 'file bytes differ')
    return None


def inspect(root='/', document=None, owner=None):
    """Read-only report: present, missing and collisions. Never mutates."""
    document = load_inventory() if document is None else document
    inventory_dirs = document['_inventory_dirs']
    present, missing, collisions = [], [], []
    for entry in document['directories']:
        for problem in _check_parent_chain(root, entry['path'], inventory_dirs, owner):
            collisions.append(problem)
        result = _dir_problem(root, entry, owner)
        if result is None:
            present.append(entry['path'])
        elif result[1] == 'missing':
            missing.append(result)
        else:
            collisions.append(result)
    for entry in document['files']:
        for problem in _check_parent_chain(root, entry['path'], inventory_dirs, owner):
            collisions.append(problem)
        result = _file_problem(root, entry, document['_canary_bytes'][entry['canary']], owner)
        if result is None:
            present.append(entry['path'])
        elif result[1] == 'missing':
            missing.append(result)
        else:
            collisions.append(result)
    return {'present': sorted(present), 'missing': sorted(missing), 'collisions': sorted(collisions)}


def _refuse_collisions(report):
    if report['collisions']:
        detail = '; '.join('%s: %s' % item for item in report['collisions'])
        raise ValueError('fixture collision refused (no change): ' + detail)


def prepare(root='/', document=None, owner=None, chown=os.chown):
    """Create only missing exact entries. Refuse on any collision before writing."""
    document = load_inventory() if document is None else document
    report = inspect(root, document, owner)
    _refuse_collisions(report)
    missing = {path for path, _reason in report['missing']}
    created_files, created_directories = [], []
    try:
        for entry in sorted(document['directories'], key=lambda e: str(e['path']).count('/')):
            if entry['path'] not in missing:
                continue
            target = _target(root, entry['path'])
            uid_gid = _bound_owner(entry, owner)
            os.mkdir(target, 0o700)
            os.chmod(target, int(entry['mode'], 8))
            chown(target, uid_gid[0], uid_gid[1], follow_symlinks=False)
            created_directories.append(entry['path'])
        for entry in document['files']:
            if entry['path'] not in missing:
                continue
            target = _target(root, entry['path'])
            canary = document['_canary_bytes'][entry['canary']]
            uid_gid = _bound_owner(entry, owner)
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                         0o600)
            try:
                offset = 0
                while offset < len(canary):
                    offset += os.write(fd, canary[offset:])
                os.fchmod(fd, int(entry['mode'], 8))
                chown(target, uid_gid[0], uid_gid[1], follow_symlinks=False)
            except OSError:
                os.close(fd)
                os.unlink(target)
                raise
            else:
                os.close(fd)
            created_files.append(entry['path'])
    except OSError:
        for path in created_files:
            try:
                os.unlink(_target(root, path))
            except OSError:
                pass
        for path in reversed(created_directories):
            try:
                os.rmdir(_target(root, path))
            except OSError:
                pass
        raise
    after = inspect(root, document, owner)
    require(not after['collisions'] and not after['missing'], 'fixture preparation did not reach the exact state')
    return {'result': 'PREPARED' if created_files or created_directories else 'ALREADY_PRESENT',
            'created_files': created_files, 'created_directories': created_directories}


def revert(root='/', document=None, owner=None):
    """Remove only exact inert files, then only empty inventory leaf directories."""
    document = load_inventory() if document is None else document
    report = inspect(root, document, owner)
    _refuse_collisions(report)
    present = set(report['present'])
    removed_files, removed_directories = [], []
    for entry in document['files']:
        if entry['path'] not in present:
            continue
        # Re-verify every present file before the first unlink; one changed object
        # refuses the whole revert instead of leaving a partial removal.
        require(_file_problem(root, entry, document['_canary_bytes'][entry['canary']], owner) is None,
                'fixture file changed before revert: ' + entry['path'])
    for entry in document['files']:
        if entry['path'] not in present:
            continue
        os.unlink(_target(root, entry['path']))
        removed_files.append(entry['path'])
    for entry in sorted(document['directories'], key=lambda e: str(e['path']).count('/'), reverse=True):
        if entry['path'] not in present:
            continue
        target = _target(root, entry['path'])
        if _dir_problem(root, entry, owner) is not None:
            continue
        try:
            os.rmdir(target)
        except OSError as exc:
            if exc.errno not in (errno.ENOTEMPTY, errno.EEXIST):
                raise
            continue
        removed_directories.append(entry['path'])
    return {'result': 'REVERTED', 'removed_files': removed_files,
            'removed_directories': removed_directories}


def _summary(report, command):
    missing = [path for path, _reason in report['missing']]
    collisions = ['%s: %s' % item for item in report['collisions']]
    return {'command': command, 'present': report['present'], 'missing': missing,
            'collisions': collisions}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--check', action='store_true', help='read-only inventory report')
    group.add_argument('--prepare', action='store_true', help='create only missing exact inert entries')
    group.add_argument('--revert', action='store_true', help='remove only exact inert entries')
    args = parser.parse_args(argv)
    require(os.geteuid() == 0, 'fixture preparation requires the root console')
    document = load_inventory()
    if args.check:
        report = inspect('/', document)
        print(json.dumps(_summary(report, 'check'), sort_keys=True))
        return 0 if not report['collisions'] and not report['missing'] else (
            1 if report['collisions'] else 2)
    if args.prepare:
        try:
            result = prepare('/', document)
        except (ValueError, OSError) as exc:
            print(json.dumps({'command': 'prepare', 'result': 'REFUSED', 'reason': str(exc)},
                             sort_keys=True))
            return 1
        print(json.dumps({'command': 'prepare', **result}, sort_keys=True))
        return 0
    try:
        result = revert('/', document)
    except (ValueError, OSError) as exc:
        print(json.dumps({'command': 'revert', 'result': 'REFUSED', 'reason': str(exc)},
                         sort_keys=True))
        return 1
    print(json.dumps({'command': 'revert', **result}, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
