#!/usr/bin/python3
"""Prepare the explicit inert production-acceptance fixture inventory.

This is a source-only, root-console preparation helper. It never creates a real
SSH key, certificate, database credential or other secret. Every file payload is
the inert canary text recorded in ``production-fixtures.json`` or an empty probe
leaf; the inventory is the production-safe subset of the reviewed disposable
provisioner (``acceptance/vm-provision.py``) and the immutable matrix fixtures.

Safety rules:

* The whole inventory is preflighted before the first write. Any existing object
  whose type, symlink state, owner, mode, link count, size or bytes differ from
  the exact expected entry is a collision; the run refuses and changes nothing.
* Files are created with ``O_CREAT|O_EXCL|O_NOFOLLOW`` at the exact mode and
  uid/gid. No existing file is replaced or chmod/chowned.
* Root-owned fixtures still require every parent to be a real root-owned
  directory without group/other write. The production-storage probe leaves are
  the reviewed exception: their parent chain may be root-owned or owned by the
  leaf's www-data uid/gid, never other-writable, and group write is accepted
  only for the leaf's own gid (the provisioner's 2770 storage directories).
* The current-release probe is resolved only through the reviewed relative
  ``current`` symlink. The target must match ``releases/<name>``, the release
  must be a real root-owned directory under the reviewed releases root, and
  ``<release>/storage`` must be exactly the reviewed symlink to the shared
  storage root. The link text and resolved device/inode are checked before and
  after the operation; a change refuses and rolls back. Arbitrary symlinks are
  never followed, and no live application file is touched.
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
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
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
PROBE_POLICIES = ('production-storage', 'current-release')


def _entry(path):
    path = Path(path)
    require(path.is_absolute() and '..' not in path.parts and str(path) == path.as_posix(),
            'unsafe fixture path')
    return path


def _posix(path):
    return PurePosixPath(str(path))


def _under(path, root):
    path, root = _posix(path), _posix(root)
    return path == root or root in path.parents


def load_inventory(path=INVENTORY):
    doc = read_json(Path(path))
    require(doc.get('schema') == 1 and doc.get('kind') == KIND and doc.get('scope') == SCOPE,
            'fixture inventory header')
    canaries = doc.get('canaries')
    require(isinstance(canaries, dict) and canaries, 'fixture canaries')
    canary_bytes = {}
    for name, canary in canaries.items():
        require(isinstance(name, str) and isinstance(canary, dict), 'fixture canary schema')
        raw = base64.b64decode(canary.get('content_b64', ''), validate=True)
        require(len(raw) == canary.get('size') and hashlib.sha256(raw).hexdigest() ==
                canary.get('sha256') and HEX.fullmatch(canary.get('sha256')) is not None,
                'fixture canary digest')
        require(b'PRIVATE KEY' not in raw and b'ssh-' not in raw, 'fixture canary is key material')
        canary_bytes[name] = raw

    roots = doc.get('roots')
    require(isinstance(roots, dict) and set(roots) == {'production_storage', 'current_release'},
            'fixture roots schema')
    for name, root in roots.items():
        require(_entry(root) == _posix(root) and str(root) != '/', 'fixture root path')

    spec = doc.get('current_release')
    require(isinstance(spec, dict), 'current-release schema')
    require(_entry(spec.get('link')) == _posix(spec['link']) and
            _posix(spec['link']).name == 'current', 'current-release link')
    require(_entry(spec.get('releases')) == _posix(spec['releases']) and
            _posix(spec['releases']).parent == _posix(spec['link']).parent and
            _posix(spec['releases']).name == 'releases', 'current-release root')
    require(roots['current_release'] == spec['link'], 'current-release root binding')
    pattern = spec.get('target_pattern')
    require(isinstance(pattern, str) and re.compile(pattern).fullmatch('releases/x') and
            re.compile(pattern).fullmatch('releases/../x') is None, 'current-release pattern')
    require(_entry(spec.get('release_storage')) == _posix(spec['release_storage']) and
            _posix(spec['release_storage']).name == 'storage' and
            roots['production_storage'] == spec['release_storage'], 'release storage root')
    require(isinstance(spec.get('source'), str) and spec['source'], 'current-release source')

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

    file_paths = set()
    for entry in doc.get('files', []):
        require(isinstance(entry, dict), 'fixture file schema')
        target = _entry(entry.get('path'))
        require(target not in seen, 'duplicate fixture path')
        seen.add(target)
        file_paths.add(target)
        require(MODE.fullmatch(str(entry.get('mode'))) is not None, 'fixture file mode')
        require(isinstance(entry.get('uid'), int) and isinstance(entry.get('gid'), int) and
                entry['uid'] >= 0 and entry['gid'] >= 0, 'fixture file ownership')
        require(entry.get('canary') in canaries, 'fixture file canary')
        require(isinstance(entry.get('source'), str) and entry['source'], 'fixture file source')
        require(not str(target).endswith('/'), 'fixture file path')
        policy = entry.get('policy', 'root')
        require(policy in ('root',) + PROBE_POLICIES, 'fixture file policy')
        if policy == 'root':
            require(entry['uid'] == 0 and entry['gid'] == 0, 'root fixture ownership')
        else:
            require(canary_bytes[entry['canary']] == b'', 'probe canary must be empty')
        resolve = entry.get('resolve', 'path')
        require(resolve in ('path', 'current_release'), 'fixture resolve policy')
        if resolve == 'current_release':
            require(policy == 'current-release', 'current-release policy binding')
            suffix = entry.get('release_suffix')
            require(isinstance(suffix, str) and suffix and
                    _entry('/' + suffix) == _posix('/' + suffix) and
                    _posix(entry['path']) == _posix(spec['link']) / _posix(suffix),
                    'current-release suffix')
            require(_under(entry['path'], spec['link']), 'current-release path')
        elif policy == 'current-release':
            raise ValueError('current-release policy without resolution')
        if policy == 'production-storage':
            require(_under(entry['path'], roots['production_storage']) and
                    entry['path'] != roots['production_storage'], 'production-storage path')

    aliases = doc.get('aliases', [])
    require(isinstance(aliases, list), 'fixture aliases schema')
    alias_paths = set()
    for entry in aliases:
        require(isinstance(entry, dict), 'fixture alias schema')
        alias = _entry(entry.get('path'))
        target = _entry(entry.get('target'))
        require(alias not in seen and target in file_paths, 'alias must bind an inventory file')
        require(alias not in alias_paths, 'duplicate fixture alias')
        alias_paths.add(alias)
        require(_under(alias, spec['link']) and target != spec['release_storage'] and
                _under(target, spec['release_storage']), 'alias path binding')
        relative = _posix(target).relative_to(_posix(spec['release_storage']))
        require(_posix(alias) == _posix(spec['link']) / 'storage' / relative, 'alias symlink binding')
        require(isinstance(entry.get('source'), str) and entry['source'], 'fixture alias source')
        require(next(item for item in doc['files'] if item['path'] == str(target))
                .get('policy', 'root') == 'production-storage', 'alias target policy')

    for directory in inventory_dirs:
        require(not str(directory).endswith('/'), 'fixture directory path')
    doc['_canary_bytes'] = canary_bytes
    doc['_inventory_dirs'] = inventory_dirs
    doc['_file_paths'] = file_paths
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
    """Production expects the inventory's exact ownership; a test sandbox may override."""
    return (entry['uid'], entry['gid']) if owner is None else (int(owner[0]), int(owner[1]))


def _root_owner(owner):
    return (0, 0) if owner is None else (int(owner[0]), int(owner[1]))


def _allowed_owner_pairs(entry, owner):
    bound = _bound_owner(entry, owner)
    return {(0, 0), (0, bound[1]), bound}


def _check_parent_chain(root, path, inventory_dirs, entry, owner=None, skip=()):
    problems = []
    policy = entry.get('policy', 'root')
    bound = _bound_owner(entry, owner)
    allowed = {_root_owner(owner)} if policy == 'root' else _allowed_owner_pairs(entry, owner)
    for ancestor in _ancestors(path):
        if str(ancestor) in skip:
            continue
        target = _target(root, ancestor)
        if not os.path.lexists(target):
            if ancestor not in inventory_dirs:
                problems.append((str(ancestor), 'unlisted parent missing'))
            continue
        st = _lstat(target)
        if not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode):
            problems.append((str(ancestor), 'parent is not a real directory'))
        elif (st.st_uid, st.st_gid) not in allowed:
            problems.append((str(ancestor), 'parent ownership differs'))
        elif st.st_mode & 0o002:
            problems.append((str(ancestor), 'parent is other writable'))
        elif policy == 'root' and st.st_mode & 0o020:
            problems.append((str(ancestor), 'parent is group/other writable'))
        elif policy != 'root' and st.st_mode & 0o020 and st.st_gid != bound[1]:
            problems.append((str(ancestor), 'parent group writable outside the fixture gid'))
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


def _file_problem(root, entry, canary, owner=None, current=None):
    target = _effective_actual(root, entry, current)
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


def _effective_logical(entry, current):
    if entry.get('resolve') == 'current_release':
        require(current is not None, 'current release unresolved')
        return _posix(current['logical']) / _posix(entry['release_suffix'])
    return _posix(entry['path'])


def _effective_actual(root, entry, current):
    if entry.get('resolve') == 'current_release':
        require(current is not None, 'current release unresolved')
        return Path(current['actual']) / entry['release_suffix']
    return _target(root, entry['path'])


def _current_state(root, document, owner=None):
    """Resolve the reviewed relative current symlink without following anything else."""
    spec = document['current_release']
    problems = []
    link = _target(root, spec['link'])
    if not os.path.lexists(link):
        return None, [(spec['link'], 'current release pointer missing')]
    st = _lstat(link)
    if not stat.S_ISLNK(st.st_mode):
        return None, [(spec['link'], 'current release pointer is not the reviewed symlink')]
    raw = os.readlink(link)
    if re.compile(spec['target_pattern']).fullmatch(raw) is None:
        return None, [(spec['link'], 'current release pointer target is not the reviewed shape')]
    name = raw.split('/', 1)[1]
    if name in ('.', '..') or '/' in name:
        return None, [(spec['link'], 'current release pointer target is unsafe')]
    release_logical = str(_posix(spec['releases']) / name)
    expected = _root_owner(owner)
    for logical in (str(_posix(spec['releases']).parent), spec['releases'], release_logical):
        target = _target(root, logical)
        if not os.path.lexists(target):
            problems.append((logical, 'current release directory missing'))
            continue
        info = _lstat(target)
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            problems.append((logical, 'current release is not a real directory'))
        elif (info.st_uid, info.st_gid) != expected:
            problems.append((logical, 'current release ownership differs'))
        elif info.st_mode & 0o022:
            problems.append((logical, 'current release is group/other writable'))
    if problems:
        return None, problems
    release = _target(root, release_logical)
    try:
        linked = os.stat(link)
    except OSError:
        return None, [(spec['link'], 'current release pointer is broken')]
    info = _lstat(release)
    if (linked.st_dev, linked.st_ino) != (info.st_dev, info.st_ino):
        return None, [(spec['link'], 'current release pointer does not resolve to the release')]
    return {'logical': release_logical, 'actual': release, 'link': spec['link'],
            'readlink': raw, 'dev': info.st_dev, 'ino': info.st_ino}, []


def _verify_current_unchanged(root, document, current):
    require(current is not None, 'current release changed during fixture operation')
    spec = document['current_release']
    link = _target(root, spec['link'])
    info = _lstat(link)
    require(stat.S_ISLNK(info.st_mode), 'current release changed during fixture operation')
    raw = os.readlink(link)
    linked = os.stat(link)
    require(raw == current['readlink'] and
            (linked.st_dev, linked.st_ino) == (current['dev'], current['ino']) and
            os.path.realpath(link) == str(current['actual']),
            'current release changed during fixture operation')


def _alias_state(root, document, current):
    """Validate the reviewed symlink topology; aliases are never created or unlinked."""
    spec = document['current_release']
    present, collisions = [], []
    if current is None:
        return present, collisions
    storage_link = Path(current['actual']) / 'storage'
    if not os.path.lexists(storage_link):
        return present, [(spec['link'] + '/storage', 'release storage link missing')]
    info = _lstat(storage_link)
    if not stat.S_ISLNK(info.st_mode):
        return present, [(spec['link'] + '/storage', 'release storage is not the reviewed symlink')]
    if os.readlink(storage_link) != spec['release_storage']:
        return present, [(spec['link'] + '/storage', 'release storage link target differs')]
    for entry in document.get('aliases', []):
        present.append(entry['path'])
    return present, collisions


def _inspect_with(root, document, owner, current, current_problems):
    inventory_dirs = document['_inventory_dirs']
    present, missing, collisions = [], [], list(current_problems)
    spec = document['current_release']
    skip = {spec['releases'], current['logical']} if current is not None else set()
    for entry in document['directories']:
        for problem in _check_parent_chain(root, entry['path'], inventory_dirs, entry, owner):
            collisions.append(problem)
        result = _dir_problem(root, entry, owner)
        if result is None:
            present.append(entry['path'])
        elif result[1] == 'missing':
            missing.append(result)
        else:
            collisions.append(result)
    for entry in document['files']:
        if entry.get('resolve') == 'current_release' and current is None:
            collisions.append((entry['path'], 'current release unresolved'))
            continue
        logical = _effective_logical(entry, current)
        for problem in _check_parent_chain(root, str(logical), inventory_dirs, entry, owner,
                                           skip=skip if entry.get('resolve') == 'current_release'
                                           else ()):
            collisions.append(problem)
        result = _file_problem(root, entry, document['_canary_bytes'][entry['canary']], owner,
                               current)
        if result is None:
            present.append(entry['path'])
        elif result[1] == 'missing':
            missing.append(result)
        else:
            collisions.append(result)
    alias_present, alias_collisions = _alias_state(root, document, current)
    collisions.extend(alias_collisions)
    return {'present': sorted(present), 'missing': sorted(missing),
            'collisions': sorted(set(collisions)), 'aliases': sorted(alias_present)}


def inspect(root='/', document=None, owner=None):
    """Read-only report: present, missing and collisions. Never mutates."""
    document = load_inventory() if document is None else document
    current, current_problems = _current_state(root, document, owner)
    return _inspect_with(root, document, owner, current, current_problems)


def _refuse_collisions(report):
    if report['collisions']:
        detail = '; '.join('%s: %s' % item for item in report['collisions'])
        raise ValueError('fixture collision refused (no change): ' + detail)


def _rollback(created):
    leftovers = []
    for target, identity, is_dir in reversed(created):
        try:
            info = _lstat(target)
        except OSError:
            continue
        if (info.st_dev, info.st_ino) != identity:
            leftovers.append(str(target))
            continue
        try:
            if is_dir:
                if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
                    leftovers.append(str(target))
                else:
                    os.rmdir(target)
            elif not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
                leftovers.append(str(target))
            else:
                os.unlink(target)
        except OSError:
            leftovers.append(str(target))
    return leftovers


def prepare(root='/', document=None, owner=None, chown=os.chown):
    """Create only missing exact entries. Refuse on any collision before writing."""
    document = load_inventory() if document is None else document
    current, current_problems = _current_state(root, document, owner)
    report = _inspect_with(root, document, owner, current, current_problems)
    _refuse_collisions(report)
    _alias_state_ok = _alias_state(root, document, current)[1]
    if _alias_state_ok:
        detail = '; '.join('%s: %s' % item for item in _alias_state_ok)
        raise ValueError('fixture collision refused (no change): ' + detail)
    missing = {path for path, _reason in report['missing']}
    created = []
    try:
        for entry in sorted(document['directories'], key=lambda e: str(e['path']).count('/')):
            if entry['path'] not in missing:
                continue
            target = _target(root, entry['path'])
            uid_gid = _bound_owner(entry, owner)
            os.mkdir(target, 0o700)
            info = _lstat(target)
            created.append((target, (info.st_dev, info.st_ino), True))
            os.chmod(target, int(entry['mode'], 8))
            chown(target, uid_gid[0], uid_gid[1], follow_symlinks=False)
        for entry in document['files']:
            if entry['path'] not in missing:
                continue
            target = _effective_actual(root, entry, current)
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
            info = _lstat(target)
            created.append((target, (info.st_dev, info.st_ino), False))
        _verify_current_unchanged(root, document, current)
        after = _inspect_with(root, document, owner, current, current_problems)
        require(not after['collisions'] and not after['missing'],
                'fixture preparation did not reach the exact state')
    except (OSError, ValueError) as exc:
        leftovers = _rollback(created)
        detail = str(exc) + ('; rollback left: ' + ', '.join(leftovers) if leftovers else '')
        raise ValueError(detail) from exc
    return {'result': 'PREPARED' if created else 'ALREADY_PRESENT',
            'created_files': [entry['path'] for entry in document['files']
                              if entry['path'] in missing],
            'created_directories': [entry['path'] for entry in document['directories']
                                    if entry['path'] in missing]}


def revert(root='/', document=None, owner=None):
    """Remove only exact inert files, then only empty inventory leaf directories."""
    document = load_inventory() if document is None else document
    current, current_problems = _current_state(root, document, owner)
    report = _inspect_with(root, document, owner, current, current_problems)
    _refuse_collisions(report)
    present = set(report['present'])
    release_present = any(entry.get('resolve') == 'current_release' and entry['path'] in present
                          for entry in document['files'])
    for entry in document['files']:
        if entry['path'] not in present:
            continue
        # Re-verify every present file before the first unlink; one changed object
        # refuses the whole revert instead of leaving a partial removal.
        require(_file_problem(root, entry, document['_canary_bytes'][entry['canary']], owner,
                              current) is None,
                'fixture file changed before revert: ' + entry['path'])
    if release_present:
        _verify_current_unchanged(root, document, current)
    removed_files, removed_directories = [], []
    for entry in document['files']:
        if entry['path'] not in present:
            continue
        os.unlink(_effective_actual(root, entry, current))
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
            'collisions': collisions, 'aliases': report.get('aliases', [])}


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
