"""Observed, bounded Linux proofs. No profile loading or host fixture writes."""
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
from composite import HERE, canonical, digest, require, sha


def unescape(value):
    return re.sub(r'\\([0-7]{3})', lambda m: chr(int(m[1], 8)), value)


def mounts(text):
    rows = []
    for line in text.splitlines():
        a, b = line.split(' - ', 1)
        f, tail = a.split(), b.split()
        require(len(f) >= 6 and len(tail) >= 3, 'malformed mountinfo')
        rows.append({'id': int(f[0]), 'parent': int(f[1]), 'dev': f[2],
                     'root': unescape(f[3]), 'point': unescape(f[4]),
                     'options': f[5], 'optional': f[6:], 'fs': tail[0],
                     'source': unescape(tail[1]), 'super': tail[2]})
    require(rows and len({r['id'] for r in rows}) == len(rows), 'invalid mount inventory')
    return rows


SYSTEMD_INACCESSIBLE_ROOTS = {'/systemd/inaccessible/' + kind
                              for kind in ('dir', 'reg', 'fifo', 'sock', 'chr', 'blk')}


def systemd_inaccessible(row, rows):
    """A read-only bind of systemd's fixed inaccessible node (InaccessiblePaths=/ProtectHome=).

    Such a mount exposes only the empty mode-000 node under /run/systemd/inaccessible,
    never another object, so it is not an alias of any probed target. It must be a
    tmpfs bind from the same device as the namespace's /run mount; any other form
    (if the real systemd differs) is not recognised and the hosted run fails with a
    precise mount error instead of an accepted mask.
    """
    run = [r for r in rows if r['point'] == '/run']
    return (row['root'] in SYSTEMD_INACCESSIBLE_ROOTS and 'ro' in row['options'].split(',') and
            row['fs'] == 'tmpfs' and bool(run) and row['dev'] == run[-1]['dev'])


def unit_mask_directives(text):
    """Inaccessible paths a reviewed unit file creates. Only InaccessiblePaths= and
    ProtectHome=yes/true make paths inaccessible; read-only/tmpfs forms do not."""
    result, home = [], []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(('#', ';', '[')):
            continue
        key, _, value = line.partition('=')
        key, value = key.strip(), value.strip()
        if key == 'InaccessiblePaths':
            if not value:
                result = []  # systemd: an empty assignment resets the list
                continue
            for item in value.split():
                path = item.lstrip('-+')
                require(path.startswith('/') and '..' not in Path(path).parts, 'unsafe unit directive path')
                result.append(path.rstrip('/') or '/')
        elif key == 'ProtectHome':
            # Last assignment wins; only yes/true make the paths inaccessible.
            home = ['/home', '/root', '/run/user'] if value.lower() in {'yes', 'true', '1', 'on'} else []
    return sorted(set(result) | set(home))


def pinned_unit_texts(unit):
    """The pinned reviewed unit file(s) for a service unit, hash-checked; never caller input."""
    sources = __import__('composite').reviewed_contract()['systemd_mask_sources']
    require(unit in sources, 'no pinned reviewed unit for worker: ' + str(unit))
    texts, files = [], {}
    for name, pin in sorted(sources[unit].items()):
        path = HERE.parent.parent / name
        require(sha(path) == pin, 'reviewed unit source changed: ' + name)
        files[name] = pin
        texts.append(path.read_text())
    return texts, files


def pinned_unit_masks(unit):
    """Directives recomputed from the pinned reviewed unit file(s), never caller input."""
    texts, files = pinned_unit_texts(unit)
    directives = []
    for text in texts:
        directives.extend(unit_mask_directives(text))
    return sorted(set(directives)), files


def unit_proc_subset(text, value='all'):
    """systemd ProcSubset=: 'all' (default) or 'pid'; the last assignment wins."""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(('#', ';', '[')):
            continue
        key, _, item = line.partition('=')
        if key.strip() == 'ProcSubset':
            item = item.strip()
            value = item if item else 'all'
            require(value in {'all', 'pid'}, 'unknown ProcSubset value: ' + value)
    return value


def pinned_unit_proc_subset(unit):
    texts, files = pinned_unit_texts(unit)
    value = 'all'
    for text in texts:  # drop-ins in pinned order; later assignments win
        value = unit_proc_subset(text, value)
    return value, files


def alias_proof(meta, text=None, empty_masks=None):
    """Bounded alternative: one full-root mount per device, no stacking/overlay.

    nlink=1 excludes hardlinks; symlink resolution is retained by metadata(), and
    AppArmor mediates the resolved path. proc/fd/root aliases are separate C checks.
    Any other mount exposing the object's device, subvolume, FUSE, network or
    overlay filesystem is rejected rather than described as alias-free.
    """
    text = Path('/proc/self/mountinfo').read_text() if text is None else text
    rows = mounts(text)
    observed = []
    empty_observed = {}
    for obj in meta['objects']:
        p = obj['path']
        matches = [r for r in rows if p == r['point'] or p.startswith(r['point'].rstrip('/') + '/')]
        require(matches, 'path has no mount')
        owner = max(matches, key=lambda r: len(r['point']))
        device = f"{os.major(obj['dev'])}:{os.minor(obj['dev'])}"
        require(owner['dev'] == device, 'mount/stat mismatch')
        if systemd_inaccessible(owner, rows):
            # Only the mask point itself may sit on a systemd inaccessible node, as the
            # deepest existing object: either the path continues beneath it, or the
            # target is the masked directive path itself.
            deepest = obj is meta['objects'][-1]
            beneath = meta['missing'] is not None and meta['missing'].startswith(p.rstrip('/') + '/')
            exact = meta['missing'] is None and meta.get('resolved') == p
            require(p == owner['point'] and obj['mode'] & 0o777 == 0 and obj['uid'] == 0 and
                    deepest and (beneath or exact), 'systemd inaccessible mask misuse')
            observed.append({'path': p, 'mount_id': owner['id'], 'dev': device,
                             'systemd_inaccessible_mask': owner['root']})
            continue
        aliases = [r for r in rows if r['dev'] == device and not systemd_inaccessible(r, rows)]
        bases = [r for r in aliases if r['root'] == '/']
        if len(bases) != 1:
            require(owner['fs']=='tmpfs' and meta['missing'] is not None and
                    all('ro' in r['options'].split(',') and r['root']=='/' for r in aliases),
                    'mount alias or subvolume')
            for r in aliases:
                if empty_masks is None:
                    st=os.lstat(r['point'])
                    require(stat.S_ISDIR(st.st_mode) and st.st_uid==0 and st.st_mode & 0o777==0 and
                            not list(os.scandir(r['point'])), 'inaccessible mask not empty')
                    record={'point':r['point'],'dev':st.st_dev,'ino':st.st_ino,'ctime_ns':st.st_ctime_ns,
                            'mode':st.st_mode,'uid':st.st_uid,'entries':[]}
                else:
                    record=empty_masks[r['point']]
                    require(record['point']==r['point'] and record['uid']==0 and
                            record['mode'] & 0o777==0 and record['entries']==[], 'invalid empty mask observation')
                empty_observed[r['point']]=record
            observed.append({'path':p,'mount_id':owner['id'],'dev':device,'empty_inaccessible_mask':True})
            continue
        base = bases[0]
        # Device-relative location of p through its owning mount. Another mount of the same
        # device is an alternate pathname for p only if its root subtree contains p; binds of
        # unrelated subtrees (systemd PrivateTmp, ReadWritePaths) cannot name p differently.
        suffix = p[len(owner['point'].rstrip('/')):] or '/'
        rel = suffix if owner['root'] == '/' else owner['root'].rstrip('/') + (suffix if suffix != '/' else '')
        relevant = [r for r in aliases if r is owner or r is base or rel == r['root'] or
                    rel.startswith(r['root'].rstrip('/') + '/')]
        offending = [r for r in relevant
                     if not (r['point'] == base['point'].rstrip('/') + r['root'] or r is base)]
        require(len({r['point'] for r in relevant}) == len(relevant) and not offending,
                'alternate mount pathname alias: %s via %s' % (
                    p, [(r['point'], r['root']) for r in offending][:4]))
        require(owner['fs'] in {'ext4', 'xfs', 'tmpfs', 'proc'}, 'unsupported alias proof filesystem')
        # Host mounts may propagate; probes always unshare and make every mount
        # private before binding. The complete host mountinfo is compared after.
        # Only the final existing target may carry further hardlink names; classify()
        # then requires the complete bounded name enumeration and a B proof per name.
        if stat.S_ISREG(obj['mode']) and obj['nlink'] != 1:
            require(obj is meta['objects'][-1] and meta['missing'] is None, 'hardlink alias')
        record = {'path': p, 'mount_id': owner['id'], 'dev': device}
        if stat.S_ISREG(obj['mode']) and obj['nlink'] > 1:
            record['hardlinked_nlink'] = obj['nlink']
        observed.append(record)
    return {'method': 'single-full-root-device-v1', 'mountinfo': text,
            'mountinfo_sha256': hashlib.sha256(text.encode()).hexdigest(), 'objects': observed,
            'empty_masks':empty_observed}


HARDLINK_NAME_LIMIT = 512
HARDLINK_SCAN_SECONDS = 120


def hardlink_names(target, mountinfo=None, limit=HARDLINK_NAME_LIMIT, seconds=HARDLINK_SCAN_SECONDS,
                   clock=None):
    """Every name of a hardlinked regular file, enumerated by root in this namespace.

    Walks the one full-device mount of the target's filesystem without crossing into
    other devices or other mount points (-xdev), matching dev+ino. Bounded by time and
    name count; exceeding either, any unreadable directory, a changed inode or a name
    count that differs from st_nlink (names not visible here) is a HOLD.
    """
    import time
    clock = clock or time.monotonic
    try:
        before = os.lstat(target)
        require(stat.S_ISREG(before.st_mode) and before.st_nlink > 1, 'hardlink scan of a single-name target')
        rows = mounts(Path('/proc/self/mountinfo').read_text() if mountinfo is None else mountinfo)
        device = f"{os.major(before.st_dev)}:{os.minor(before.st_dev)}"
        bases = [r for r in rows if r['dev'] == device and r['root'] == '/']
        require(len(bases) == 1, 'hardlink scan needs exactly one full-device mount: HOLD')
        base = bases[0]['point']
        other_points = {r['point'] for r in rows if r['point'] != base}
        deadline = clock() + seconds
        names, scanned, stack = [], 0, [base]
        while stack:
            directory = stack.pop()
            require(clock() < deadline, 'hardlink scan time limit exceeded: HOLD')
            with os.scandir(directory) as entries:
                for entry in entries:
                    scanned += 1
                    st = entry.stat(follow_symlinks=False)
                    if st.st_dev != before.st_dev:
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        if entry.path not in other_points:
                            stack.append(entry.path)
                    elif stat.S_ISREG(st.st_mode) and st.st_ino == before.st_ino:
                        names.append(entry.path)
                        require(len(names) <= limit, 'hardlink name limit exceeded: HOLD')
        after = os.lstat(target)
    except OSError as exc:
        raise ValueError('hardlink scan incomplete (HOLD): ' + str(exc)) from None
    require((after.st_dev, after.st_ino, after.st_nlink, after.st_ctime_ns) ==
            (before.st_dev, before.st_ino, before.st_nlink, before.st_ctime_ns),
            'hardlink set changed during scan: HOLD')
    names = sorted(names)
    require(len(names) == before.st_nlink,
            'hardlink names found %d != st_nlink %d: names not visible here (HOLD)' % (len(names), before.st_nlink))
    return {'method': 'xdev-scandir-v1', 'mount_point': base, 'dev': before.st_dev, 'ino': before.st_ino,
            'nlink': before.st_nlink, 'ctime_ns': before.st_ctime_ns, 'names': names, 'scanned_entries': scanned,
            'limit': limit, 'complete': True}


def complete_metadata(meta):
    proof = alias_proof(meta)
    require(proof['mountinfo_sha256'] == meta['mountinfo_sha256'], 'mount churn')
    return {**meta, 'alias_scan_complete': True, 'alias_proof': proof}


PARSER_ZSTD_HEADER = b'\x01\x03\x00\x00\x00\x00\x00\x00'


def policy_snapshot():
    """Compare parser output directly with exported uncompressed kernel blobs.

    Requires an AppArmor kernel exporting raw_data (zstd or uncompressed) and a
    parser matching the running kernel feature ABI. Unsupported exports fail.
    Both pre/post snapshots must agree; nothing is loaded/replaced here.
    """
    root = Path('/sys/kernel/security/apparmor')
    features = root / 'features'
    require(features.is_dir(), 'AppArmor feature export unavailable')
    feature_hash = digest({str(p.relative_to(features)): sha(p)
                           for p in sorted(features.rglob('*')) if p.is_file()})
    exported = {}
    for directory in sorted((root / 'policy/profiles').iterdir()):
        name = (directory / 'name').read_text().strip()
        if name not in {p.name for p in (HERE.parent / 'apparmor').iterdir() if p.is_file()}:
            continue
        require(name not in exported, 'duplicate/nested loaded profile')
        require((directory / 'mode').read_text().strip() == 'enforce', 'profile not enforce')
        raw = (directory / 'raw_data').read_bytes()
        if raw.startswith(b'\x28\xb5\x2f\xfd'):
            raw = subprocess.run(['zstd', '-d', '-q', '--stdout'], input=raw,
                                 check=True, capture_output=True, timeout=15).stdout
        source = HERE.parent / 'apparmor' / name
        proc = subprocess.run(['apparmor_parser', '--skip-cache', '--skip-read-cache',
                               '--stdout', '-I', str(HERE.parent / 'apparmor'), str(source)],
                              check=True, capture_output=True, timeout=30)
        require(not proc.stderr, 'parser diagnostics')
        compiled = proc.stdout
        # Newer apparmor_parser --stdout emits an 8-byte container header (01 03 00 .. 00)
        # followed by one zstd frame, while the kernel exports the uncompressed blob. Accept only
        # that exact header, decompress it, and still require byte equality with the kernel.
        if compiled[:8] == PARSER_ZSTD_HEADER and compiled[8:12] == b'\x28\xb5\x2f\xfd':
            compiled = subprocess.run(['zstd', '-d', '-q', '--stdout'], input=compiled[8:],
                                      check=True, capture_output=True, timeout=15).stdout
        if compiled != raw:
            a, b = compiled, raw
            at = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
            require(False, 'loaded/source compiled policy differs: %s (source %d B sha256 %s, '
                    'kernel %d B sha256 %s, first difference at byte %d: source %s kernel %s)' % (
                        name, len(a), hashlib.sha256(a).hexdigest(), len(b), hashlib.sha256(b).hexdigest(),
                        at, a[max(0, at - 16):at + 48].hex(), b[max(0, at - 16):at + 48].hex()))
        exported[name] = {'source': sha(source), 'compiled': hashlib.sha256(raw).hexdigest(),
                          'raw_sha256': sha(directory / 'raw_data'),
                          'revision': (directory / 'raw_abi').read_text().strip()}
    expected = {p.name for p in (HERE.parent / 'apparmor').iterdir() if p.is_file()}
    require(set(exported) == expected, 'missing exact loaded profile exports')
    return {'profiles': exported, 'features': feature_hash,
            'parser': sha('/usr/sbin/apparmor_parser')}


def socket_identity(path):
    s = os.lstat(path)
    require(stat.S_ISSOCK(s.st_mode), 'not a live socket')
    return {'path': path, 'dev': s.st_dev, 'ino': s.st_ino, 'ctime_ns': s.st_ctime_ns,
            'uid': s.st_uid, 'gid': s.st_gid, 'mode': s.st_mode}


class FrozenServices:
    """Bound writable ancestors by freezing the complete inventoried service set.

    This is a VM collection alternative to requiring immutable production storage.
    Only the exact matrix service cgroups are written; preexisting frozen cgroups
    are refused. No process is moved. Every acquisition is thawed in finally.
    """
    def __init__(self, inventory, matrix):
        self.processes = inventory['processes']
        self.paths = [Path('/sys/fs/cgroup/system.slice') / u for u in matrix['role_units'].values()]
        self.owned = []
        self.before = {}

    @staticmethod
    def events(path):
        return dict(line.split() for line in (path/'cgroup.events').read_text().splitlines())

    def acquire(self):
        import time
        try:
            for path in self.paths:
                before = self.events(path)
                require(before.get('frozen') == '0', 'service already frozen')
                self.before[str(path)] = before
                (path/'cgroup.freeze').write_text('1')
                self.owned.append(path)
                deadline=time.monotonic()+10
                while self.events(path).get('frozen') != '1':
                    require(time.monotonic()<deadline,'service freeze timeout')
                    __import__('select').select([],[],[],.01)
            self.initial = self.snapshot()
            return self
        except BaseException:
            self.release()
            raise

    def snapshot(self):
        from composite import identity
        result={}
        pids=set()
        for path in self.owned:
            events=self.events(path)
            require(events.get('frozen')=='1','service thawed during proof')
            members=sorted(int(x) for x in (path/'cgroup.procs').read_text().split())
            require(members,'frozen service empty')
            pids.update(members)
            result[str(path)]={'events':events,'pids':members,
                               'identities':[identity(pid) for pid in members]}
        require(pids=={p['pid'] for p in self.processes},'frozen process inventory differs')
        return result

    def release(self):
        import time
        observed, failures, journal = {}, {}, []
        # Attempt every owned cgroup even if a previous thaw fails. Keep failed
        # leases for the collector's finally retry and durable failure journal.
        for path in reversed(self.owned):
            last = None
            for attempt in range(3):
                try:
                    (path/'cgroup.freeze').write_text('0')
                    deadline=time.monotonic()+3
                    while self.events(path).get('frozen') != '0':
                        require(time.monotonic()<deadline,'service thaw timeout')
                        __import__('select').select([],[],[],.01)
                    observed[str(path)]=self.events(path)
                    last = None
                    journal.append({'path':str(path),'attempt':attempt+1,'thawed':True})
                    break
                except (OSError, ValueError) as exc:
                    last = str(exc)
                    journal.append({'path':str(path),'attempt':attempt+1,'error':last})
            if last is not None:
                failures[str(path)] = last
        self.owned = [p for p in self.owned if str(p) not in observed]
        self.thaw_journal = getattr(self, 'thaw_journal', []) + journal
        require(not failures, 'HARD_FAILURE service thaw failed: '+str(failures)+' journal='+str(self.thaw_journal))
        return {'before':self.before,'after':observed,'journal':self.thaw_journal}



def frozen_worker(proof, worker):
    require(proof, 'writable ancestor without service freeze')
    matches=[]
    for path, state in proof.items():
        require(path.startswith('/sys/fs/cgroup/system.slice/') and state['events']['frozen']=='1',
                'invalid frozen service observation')
        require(state['pids']==sorted(i['pid'] for i in state['identities']), 'freeze identity omission')
        matches.extend(i for i in state['identities'] if i['pid']==worker['pid'])
    require(matches==[worker], 'worker not in frozen complete inventory')
    return True
