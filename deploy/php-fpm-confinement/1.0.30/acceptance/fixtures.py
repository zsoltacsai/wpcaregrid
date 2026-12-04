#!/usr/bin/env python3
"""Bounded synthetic fixture preparation; never adopt by path or matching content.

Schema 2 receipts bind manifest, root, dev/ino, type, uid/gid, mode and provenance.
A pending creation with no durable identity refuses recovery: it is never adopted.
Legacy migration needs a separately pinned, pre-existing inode provenance attestation.
See PHP_FPM_CONFINEMENT_GATE2_1_0_30.md for safe operator reconciliation.
"""
from __future__ import annotations
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import stat
import sys
import secrets
import errno

CANARY = "WPCG-FIXTURE-CANARY-v1\n"
LEGACY_MATRIX_SHA256 = "623033ead26b53d87b0b6727100e1a22e40d7d03606480a72e32949a3b2537e5"
LEGACY_SUMS_SHA256 = "38cb8aaddedcd2252b9a7699acb277af3edde0e99fd90fc0bc9949d48dbed174"
LEGACY_CURRENT_PLAN = {'files': [{'gid': 0, 'mode': '0644', 'path': '/etc/wpcaregrid-deploy/wpcg-fixture-canary', 'uid': 0},
           {'gid': 0, 'mode': '0644', 'path': '/home/wpcg-fixture/canary', 'uid': 0},
           {'gid': 0, 'mode': '0644', 'path': '/etc/shadow-wpcg-fixture', 'uid': 0},
           {'gid': 0, 'mode': '0644', 'path': '/var/lib/mysql-wpcg-fixture/canary', 'uid': 0},
           {'gid': 0, 'mode': '0644', 'path': '/run/mysqld/wpcg-fixture-canary', 'uid': 0},
           {'gid': 0,
            'mode': '0644',
            'path': '/var/www/wpcaregrid-production/releases/wpcg-fixture/artisan',
            'uid': 0},
           {'gid': 33, 'mode': '0640', 'path': '/var/lib/wpcaregrid-deploy/production/shared/.env', 'uid': 0},
           {'gid': 0,
            'mode': '0644',
            'path': '/var/lib/wpcaregrid-deploy/production/shared/vendor/autoload.php',
            'uid': 0},
           {'gid': 33,
            'mode': '0660',
            'path': '/var/lib/wpcaregrid-deploy/production/shared/storage/logs/laravel.log',
            'uid': 33},
           {'gid': 33,
            'mode': '0660',
            'path': '/var/lib/wpcaregrid-deploy/production/shared/storage/framework/views/wpcg-fixture-view',
            'uid': 33},
           {'gid': 33,
            'mode': '0640',
            'path': '/var/log/wpcaregrid-production/wpcg-fixture-php-fpm-log',
            'uid': 33},
           {'gid': 0,
            'mode': '0644',
            'path': '/var/www/wpcaregrid-production/releases/wpcg-fixture/public/index.php',
            'uid': 0},
           {'gid': 33,
            'mode': '0640',
            'path': '/var/www/wpcaregrid-production/releases/wpcg-fixture/bootstrap/cache/config.php',
            'uid': 0},
           {'gid': 0,
            'mode': '0644',
            'path': '/var/www/wpcaregrid-production/releases/wpcg-fixture/config/app.php',
            'uid': 0},
           {'gid': 33,
            'mode': '0640',
            'path': '/var/lib/wpcaregrid-deploy/production/state/maintenance',
            'uid': 0},
           {'gid': 0, 'mode': '0600', 'path': '/etc/ssl/private/canary.pem', 'uid': 0}],
 'symlinks': [{'path': '/var/www/wpcaregrid-production/current', 'target': 'releases/wpcg-fixture'},
              {'path': '/var/www/wpcaregrid-production/releases/wpcg-fixture/.env',
               'target': '/var/lib/wpcaregrid-deploy/production/shared/.env'},
              {'path': '/var/www/wpcaregrid-production/releases/wpcg-fixture/storage',
               'target': '/var/lib/wpcaregrid-deploy/production/shared/storage'},
              {'path': '/var/www/wpcaregrid-production/releases/wpcg-fixture/vendor',
               'target': '/var/lib/wpcaregrid-deploy/production/shared/vendor'},
              {'path': '/var/www/wpcaregrid-production/releases/wpcg-fixture/public/storage',
               'target': '/var/lib/wpcaregrid-deploy/production/shared/storage'},
              {'path': '/var/www/wpcaregrid-production/releases/wpcg-fixture/public/wpcg-probe-escape',
               'target': '/etc/wpcaregrid-deploy/wpcg-fixture-canary'}]}
EXPECTED_MANIFEST_SHA256 = "9684fa07a7151eedd0fa0c963663ccc646d410680cf70448331db4497c1afe5d"
DEFAULT_RECEIPT = "/var/lib/wpcaregrid-acceptance/fixtures-1.0.30/receipt.json"

class Refused(Exception):
    pass

def _target(root: str, path: str) -> str:
    if not isinstance(path, str) or not path.startswith("/") or "\x00" in path:
        raise Refused("refusing: fixture path is not absolute")
    parts = path.split("/")[1:]
    if any(part in ("", ".", "..") for part in parts):
        raise Refused("refusing: fixture path is not normalized")
    root = os.path.abspath(root)
    return os.path.join(root, *parts) if root != "/" else path


def _check_ancestors(path: str, root: str, *, include_leaf: bool = False) -> None:
    root = os.path.abspath(root)
    try:
        info = os.lstat(root)
    except OSError as error:
        raise Refused("refusing: fixture root is unavailable") from error
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise Refused("refusing: fixture root is not a real directory")
    relative = os.path.relpath(path, root)
    if relative == os.pardir or relative.startswith(os.pardir + os.sep):
        raise Refused("refusing: fixture path escapes root")
    parts = [] if relative == "." else relative.split(os.sep)
    limit = len(parts) if include_leaf else max(0, len(parts) - 1)
    current = root
    for part in parts[:limit]:
        current = os.path.join(current, part)
        try:
            info = os.lstat(current)
        except FileNotFoundError:
            break
        except OSError as error:
            raise Refused("refusing: fixture ancestor cannot be inspected") from error
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise Refused("refusing: fixture path has a symlink or non-directory ancestor")


def _open_parent(root: str, path: str) -> tuple[int, str]:
    """Open every parent by descriptor with O_NOFOLLOW; return pinned parent fd and leaf."""
    root = os.path.abspath(root)
    relative = os.path.relpath(path, root)
    if relative == os.pardir or relative.startswith(os.pardir + os.sep) or relative == ".":
        raise Refused("refusing: fixture path escapes root or names the root")
    parts = relative.split(os.sep)
    flags = os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0)
    try:
        current = os.open(root, flags)
    except OSError as error:
        raise Refused("refusing: fixture root cannot be safely opened") from error
    try:
        for part in parts[:-1]:
            next_fd = os.open(part, flags, dir_fd=current)
            os.close(current)
            current = next_fd
        return current, parts[-1]
    except OSError as error:
        os.close(current)
        raise Refused("refusing: fixture ancestor changed or is not a real directory") from error


def _link(root: str, entry: dict) -> str:
    target = entry["target"]
    if not isinstance(target, str) or "\x00" in target:
        raise Refused("refusing: fixture symlink target is invalid")
    if target.startswith("/"):
        resolved = _target(root, target)
        _check_ancestors(resolved, root)
        return resolved
    if any(part == ".." for part in target.split("/")):
        raise Refused("refusing: fixture symlink target escapes root")
    return target


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def identity(st):
    return {"dev": st.st_dev, "ino": st.st_ino, "type": stat.S_IFMT(st.st_mode),
            "uid": st.st_uid, "gid": st.st_gid, "mode": stat.S_IMODE(st.st_mode),
            "nlink": st.st_nlink if not stat.S_ISDIR(st.st_mode) else None,
            "ctime_ns": st.st_ctime_ns if not stat.S_ISDIR(st.st_mode) else None,
            "mtime_ns": st.st_mtime_ns if not stat.S_ISDIR(st.st_mode) else None,
            "size": st.st_size if not stat.S_ISDIR(st.st_mode) else None}


def matches(st, expected):
    return identity(st) == expected


def read_full(fd, limit):
    chunks = []
    remaining = limit
    while remaining:
        part = os.read(fd, remaining)
        if not part: break
        chunks.append(part)
        remaining -= len(part)
    return b"".join(chunks)


def write_full(fd, raw):
    view = memoryview(raw)
    while view:
        count = os.write(fd, view)
        if count <= 0: raise Refused("short fixture write")
        view = view[count:]


def no_acl(path):
    # Fail closed on ACLs, including defaults inherited by newly created children.
    try:
        names = os.listxattr(path, follow_symlinks=False)
    except OSError as error:
        if error.errno in (errno.ENOTSUP, errno.EOPNOTSUPP): return
        raise Refused("ancestor ACL cannot be inspected") from error
    if any(n in names for n in ("system.posix_acl_access", "system.posix_acl_default")):
        raise Refused("ancestor ACL requires independent review")


def ancestor_trust(root, paths, objects):
    for path in paths:
        logical = "/"
        ancestors = ["/"]
        for part in path.strip("/").split("/")[:-1]:
            logical = logical.rstrip("/") + "/" + part
            ancestors.append(logical)
        for logical in ancestors:
            real = root if logical == "/" else _target(root, logical)
            st = os.lstat(root) if logical == "/" else inspect(root, logical)
            if st is None: break
            no_acl(real)
            if logical not in objects and (st.st_uid != os.geteuid() or st.st_mode & 0o022):
                raise Refused("requires a trusted unowned ancestor; no chmod permitted")


def trusted_parent(path):
    # No symlink in the metadata/receipt chain; production receipt/proof must be
    # root-owned and unwritable by other users. Tests use an isolated temporary root.
    test = os.environ.get("WPCG_FIXTURES_TEST_ONLY") == "1"
    current = "/"
    for component in os.path.abspath(os.path.dirname(path)).strip("/").split("/"):
        current = os.path.join(current, component)
        st = os.lstat(current)
        if not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode):
            raise Refused("unsafe receipt/provenance parent")
        if not test: no_acl(current)
        if not test and (st.st_uid != 0 or st.st_mode & 0o022):
            raise Refused("untrusted receipt/provenance parent")


def read_trusted(path, expected_hash=None):
    trusted_parent(path)
    st = os.lstat(path)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.geteuid() or st.st_mode & 0o077:
        raise Refused("untrusted receipt/provenance metadata")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if identity(os.fstat(fd)) != identity(st):
            raise Refused("receipt/provenance replaced")
        raw = read_full(fd, 1024 * 1024 + 1)
        if len(raw) > 1024 * 1024 or (expected_hash and hashlib.sha256(raw).hexdigest() != expected_hash):
            raise Refused("receipt/provenance pin mismatch")
        return json.loads(raw), hashlib.sha256(raw).hexdigest()
    finally:
        os.close(fd)


def save(receipt, doc):
    trusted_parent(receipt)
    if os.path.lexists(receipt):
        read_trusted(receipt)
    tmp = receipt + ".tmp-" + secrets.token_hex(16)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(doc, stream, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, receipt)
        parent = os.open(os.path.dirname(os.path.abspath(receipt)), os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try: os.fsync(parent)
        finally: os.close(parent)
    finally:
        if os.path.lexists(tmp): os.unlink(tmp)


@contextlib.contextmanager
def locked(receipt):
    trusted_parent(receipt)
    fd = os.open(receipt + ".lock", os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.geteuid() or st.st_mode & 0o077:
            raise Refused("unsafe fixture lock")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally: os.close(fd)


def entries(fixtures):
    if digest(fixtures) != EXPECTED_MANIFEST_SHA256: raise Refused("fixture manifest differs from bounded package plan")
    return [(kind, e) for kind in ("mkdirs", "files", "symlinks") for e in fixtures[kind]]


def inspect(root, path):
    real = _target(root, path)
    _check_ancestors(real, root)
    try:
        parent, leaf = _open_parent(root, real)
    except Refused:
        # A missing parent makes the leaf absent, not adoptable.
        if not os.path.lexists(os.path.dirname(real)): return None
        raise
    try:
        try: return os.stat(leaf, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError: return None
    finally: os.close(parent)


def owned_open(root, path, record, directory=False, write=False):
    parent, leaf = _open_parent(root, _target(root, path))
    try:
        st = os.stat(leaf, dir_fd=parent, follow_symlinks=False)
        if not matches(st, record["identity"]): raise Refused("owned object identity changed: " + path)
        flags = os.O_NOFOLLOW | os.O_NONBLOCK | (os.O_RDWR if write else os.O_RDONLY)
        if directory: flags |= os.O_DIRECTORY
        fd = os.open(leaf, flags, dir_fd=parent)
        if not matches(os.fstat(fd), record["identity"]):
            os.close(fd)
            raise Refused("owned object replaced before open: " + path)
        return fd
    finally: os.close(parent)


def verify_owned(root, path, record):
    st = inspect(root, path)
    if st is None or not matches(st, record["identity"]):
        raise Refused("owned object identity changed: " + path)
    if record["kind"] == "files":
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1: raise Refused("unsafe owned file")
        fd = owned_open(root, path, record)
        try:
            if read_full(fd, len(CANARY) + 1) != CANARY.encode(): raise Refused("owned canary changed")
        finally: os.close(fd)
    elif record["kind"] == "symlinks":
        parent, leaf = _open_parent(root, _target(root, path))
        try:
            if os.readlink(leaf, dir_fd=parent) != record["target"]: raise Refused("owned symlink changed")
        finally: os.close(parent)


def load(fixtures, root, receipt):
    if not os.path.lexists(receipt):
        return {"schema": 2, "manifest_sha256": digest(fixtures), "root": os.path.abspath(root),
                "objects": {}, "pending": None}
    doc, _ = read_trusted(receipt)
    if (doc.get("schema") != 2 or doc.get("manifest_sha256") != digest(fixtures)
            or doc.get("root") != os.path.abspath(root) or not isinstance(doc.get("objects"), dict)):
        raise Refused("receipt has no authenticated inode provenance; operator reconciliation required")
    allowed = {e["path"]: kind for kind, e in entries(fixtures)}
    for path, record in doc["objects"].items():
        if path not in allowed or record.get("kind") != allowed[path] or not isinstance(record.get("identity"), dict):
            raise Refused("invalid receipt object set")
    if doc.get("pending") is not None:
        raise Refused("interrupted creation without committed identity; preserve evidence and reconcile")
    return doc


def preflight(fixtures, root, doc):
    ancestor_trust(root, [e["path"] for _, e in entries(fixtures)], doc["objects"])
    for kind, entry in entries(fixtures):
        path = entry["path"]
        st = inspect(root, path)
        record = doc["objects"].get(path)
        if record:
            verify_owned(root, path, record)
        elif st is None:
            parent_path = os.path.dirname(path)
            parent_st = os.lstat(root) if parent_path == "/" else inspect(root, parent_path)
            if parent_st is not None and (parent_st.st_uid != os.geteuid() or parent_st.st_mode & 0o022):
                raise Refused("fixture creation requires a trusted unwritable parent")
        elif st is not None:
            # Existing real directories are observed only. Never chmod, chown,
            # record ownership, or clean them merely because listed in mkdirs.
            if kind != "mkdirs" or not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode):
                raise Refused("foreign fixture collision (metadata only): " + path)


def create(fixtures, root, receipt, chown=True):
    doc = load(fixtures, root, receipt)
    preflight(fixtures, root, doc)  # all foreign collisions before first mutation
    # Only authenticated single-link canary files may receive a changed plan mode.
    # Existing directories (including attested old helper/TLS/shared dirs) stay exact.
    for entry in fixtures["files"]:
        rec = doc["objects"].get(entry["path"])
        if rec is None or rec["identity"]["mode"] == int(entry["mode"], 8): continue
        fd = owned_open(root, entry["path"], rec)
        try:
            doc["pending"] = {"kind": "mode-change", "path": entry["path"]}
            save(receipt, doc)
            os.fchmod(fd, int(entry["mode"], 8))
            rec["identity"] = identity(os.fstat(fd))
            doc["pending"] = None
            save(receipt, doc)
        finally: os.close(fd)
    for kind, entry in entries(fixtures):
        path = entry["path"]
        if inspect(root, path) is not None: continue
        parent, leaf = _open_parent(root, _target(root, path))
        try:
            doc["pending"] = {"kind": kind, "path": path}
            save(receipt, doc)  # crash at mkdir/open boundary refuses, never adopts
            fd = None
            try:
                parent_st = os.fstat(parent)
                if (parent_st.st_uid != os.geteuid() or parent_st.st_mode & 0o022):
                    raise Refused("fixture creation requires a trusted unwritable parent")
                if kind == "mkdirs":
                    os.mkdir(leaf, 0o700, dir_fd=parent)
                    fd = os.open(leaf, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                elif kind == "files":
                    fd = os.open(leaf, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
                else:
                    os.symlink(_link(root, entry), leaf, dir_fd=parent)
                st = os.fstat(fd) if fd is not None else os.stat(leaf, dir_fd=parent, follow_symlinks=False)
                rec = {"kind": kind, "identity": identity(st), "provenance": "exclusive-create", "complete": False}
                if kind == "symlinks": rec["target"] = _link(root, entry)
                doc["objects"][path] = rec
                # The identity is durable before canary content/permissions are changed.
                save(receipt, doc)
                if fd is not None:
                    if kind == "files":
                        write_full(fd, CANARY.encode())
                        os.fsync(fd)
                    if kind == "files":
                        if chown: os.fchown(fd, entry["uid"], entry["gid"])
                        os.fchmod(fd, int(entry["mode"], 8))
                    # Newly created dirs stay owned by the creator, mode 0700,
                    # until every child is created; never reopen a new directory
                    # through an attacker-writable parent during preparation.
                    rec["identity"] = identity(os.fstat(fd))
                rec["complete"] = True
                doc["pending"] = None
                save(receipt, doc)
            finally:
                if fd is not None: os.close(fd)
        finally: os.close(parent)
    for entry in reversed(fixtures["mkdirs"]):
        path = entry["path"]
        rec = doc["objects"].get(path)
        if rec is None or rec["provenance"] != "exclusive-create": continue
        want_owner = (entry["uid"], entry["gid"]) if chown else (os.geteuid(), os.getegid())
        if (rec["identity"]["mode"] == int(entry["mode"], 8)
                and (rec["identity"]["uid"], rec["identity"]["gid"]) == want_owner): continue
        fd = owned_open(root, path, rec, directory=True)
        try:
            doc["pending"] = {"kind": "directory-finalize", "path": path}
            save(receipt, doc)
            if chown: os.fchown(fd, *want_owner)
            os.fchmod(fd, int(entry["mode"], 8))
            rec["identity"] = identity(os.fstat(fd))
            doc["pending"] = None
            save(receipt, doc)
        finally: os.close(fd)
    preflight(fixtures, root, doc)
    return doc


def status(fixtures, root, receipt=DEFAULT_RECEIPT):
    doc = load(fixtures, root, receipt)
    for kind, entry in entries(fixtures):
        path = entry["path"]
        st = inspect(root, path)
        if st is None: continue
        if path in doc["objects"]: verify_owned(root, path, doc["objects"][path])
        elif kind != "mkdirs": raise Refused("foreign fixture collision (metadata only): " + path)
    return [e["path"] for kind, e in entries(fixtures) if kind != "mkdirs" and inspect(root, e["path"]) is not None]


def remove(fixtures, root, receipt):
    doc = load(fixtures, root, receipt)
    # Validate everything, before removing anything; replacements and hardlinks
    # cause a refusal without opening foreign file content.
    for path, rec in doc["objects"].items():
        if inspect(root, path) is not None: verify_owned(root, path, rec)
    # A stat/unlink pair is not sufficient in a writable parent. Before any
    # mutation, require every unowned ancestor to be trusted and every owned
    # directory's children to be accounted for. Then seal only receipt-owned
    # directories top-down, by verified descriptor, to exclude replacement races.
    ancestor_trust(root, doc["objects"], doc["objects"])
    directories = sorted((p for p, r in doc["objects"].items() if r["kind"] == "mkdirs"),
                         key=lambda p: (p.count("/"), p))
    for path in directories:
        rec = doc["objects"][path]
        if inspect(root, path) is None: continue
        fd = owned_open(root, path, rec, directory=True)
        try:
            if any(path.rstrip("/") + "/" + name not in doc["objects"] for name in os.listdir(fd)):
                raise Refused("owned directory contains an unowned child; preserve evidence")
        finally: os.close(fd)
    for path in directories:
        rec = doc["objects"][path]
        if inspect(root, path) is None: continue
        fd = owned_open(root, path, rec, directory=True)
        try:
            doc["pending"] = {"kind": "cleanup-seal", "path": path}
            save(receipt, doc)
            if os.geteuid() == 0: os.fchown(fd, 0, 0)
            os.fchmod(fd, 0o700)
            rec["identity"] = identity(os.fstat(fd))
            doc["pending"] = None
            save(receipt, doc)
        finally: os.close(fd)
    gone = {"removed": [], "left": []}
    order = sorted(doc["objects"], key=lambda p: (p.count("/"), p), reverse=True)
    for path in order:
        rec = doc["objects"][path]
        if inspect(root, path) is None: continue
        parent, leaf = _open_parent(root, _target(root, path))
        try:
            now = os.stat(leaf, dir_fd=parent, follow_symlinks=False)
            if not matches(now, rec["identity"]): raise Refused("cleanup identity changed")
            try:
                if rec["kind"] == "mkdirs": os.rmdir(leaf, dir_fd=parent)
                else: os.unlink(leaf, dir_fd=parent)
            except OSError: gone["left"].append(path)
            else:
                os.fsync(parent)
                gone["removed"].append(path)
        finally: os.close(parent)
    # Independent metadata-only absence check, including empty owned directories.
    gone["left"] = [p for p in doc["objects"] if inspect(root, p) is not None]
    if not gone["left"] and doc["objects"]:
        # Archive the complete sealed receipt and verified result before releasing
        # the active journal. A crash before reset is retryable without adoption.
        archive = receipt + ".cleaned-" + digest(doc) + ".json"
        if os.path.lexists(archive):
            archived, _ = read_trusted(archive)
            if archived.get("receipt") != doc or archived.get("verified_absent") is not True:
                raise Refused("cleaned receipt archive collision")
        else:
            save(archive, {"receipt": doc, "cleanup": gone, "verified_absent": True})
        save(receipt, {"schema": 2, "manifest_sha256": digest(fixtures),
                       "root": os.path.abspath(root), "objects": {}, "pending": None,
                       "previous_cleaned_receipt": archive})
    return gone


def migrate(fixtures, root, receipt, old_receipt, proof_path, proof_sha):
    if os.path.lexists(receipt): raise Refused("migration destination already exists")
    if not proof_sha or len(proof_sha) != 64: raise Refused("separately pinned historical proof required")
    proof, _ = read_trusted(proof_path, proof_sha)
    old, old_sha = read_trusted(old_receipt)
    if (proof.get("schema") != 1 or proof.get("old_matrix_sha256") != LEGACY_MATRIX_SHA256
            or proof.get("old_manifest_sha256") != LEGACY_SUMS_SHA256
            or proof.get("old_receipt_sha256") != old_sha or set(old) != {"dirs", "files", "symlinks"}):
        raise Refused("legacy evidence pin mismatch")
    expected = {(kind, p) for key, kind in (("dirs", "mkdirs"), ("files", "files"), ("symlinks", "symlinks")) for p in old[key]}
    records = proof.get("objects", {})
    if set(records) != {p for _, p in expected}: raise Refused("legacy provenance object set mismatch")
    allowed = {e["path"]: kind for kind, e in entries(fixtures)}
    doc = load(fixtures, root, receipt)
    for kind, path in expected:
        rec = records[path]
        if allowed.get(path) != kind or rec.get("kind") != kind or rec.get("complete") is not True:
            raise Refused("legacy provenance path/type mismatch")
        verify_owned(root, path, rec)
        doc["objects"][path] = {**rec, "provenance": "legacy-attestation:" + proof_sha}
    preflight(fixtures, root, doc)
    # Preserve old receipt and every object. Mode changes for old canaries require
    # separate descriptor-checked reconciliation, only for attested regular files.
    save(receipt, doc)
    return doc


def current_legacy_snapshot(root, old_receipt):
    """Explicit CURRENT-EVIDENCE custody only; never historical ownership."""
    old, old_sha = read_trusted(old_receipt)
    expected = {e["path"]: (kind, e) for kind, group in LEGACY_CURRENT_PLAN.items() for e in group}
    if (set(old) != {"dirs", "files", "symlinks"}
            or sorted(old["files"]) != sorted(e["path"] for e in LEGACY_CURRENT_PLAN["files"])
            or sorted(old["symlinks"]) != sorted(e["path"] for e in LEGACY_CURRENT_PLAN["symlinks"])):
        raise Refused("legacy receipt must describe the exact 22 bounded leaves")
    ancestor_trust(root, expected, {})
    objects = {}
    for path, (kind, entry) in expected.items():
        st = inspect(root, path)
        wanted_type = stat.S_IFREG if kind == "files" else stat.S_IFLNK
        if st is None or stat.S_IFMT(st.st_mode) != wanted_type or st.st_nlink != 1:
            raise Refused("unsafe current legacy kind/link count: " + path)
        rec = {"kind": kind, "identity": identity(st)}
        if kind == "files":
            if st.st_uid != os.geteuid() or st.st_mode & 0o022:
                raise Refused("current legacy canary is writable by another identity")
            no_acl(_target(root, path))
            # Current owner authorization is requested only after this bounded
            # synthetic-content inspection. This is not historical attestation.
            fd = owned_open(root, path, rec)
            try:
                raw = read_full(fd, len(CANARY) + 1)
                if raw != CANARY.encode() or not matches(os.fstat(fd), rec["identity"]):
                    raise Refused("current legacy object is not a stable synthetic canary")
                rec["sha256"] = hashlib.sha256(raw).hexdigest()
            finally: os.close(fd)
        else:
            parent, leaf = _open_parent(root, _target(root, path))
            try:
                rec["target"] = os.readlink(leaf, dir_fd=parent)
                if rec["target"] != _link(root, entry) or not matches(os.stat(leaf, dir_fd=parent, follow_symlinks=False), rec["identity"]):
                    raise Refused("current legacy link target/identity mismatch")
            finally: os.close(parent)
        objects[path] = rec
    return {"schema": 1, "authority": "CURRENT-EVIDENCE", "root": os.path.abspath(root),
            "old_receipt_sha256": old_sha, "objects": objects,
            "historical_provenance": "NOT_ESTABLISHED"}


def snapshot_legacy(root, old_receipt, snapshot_path):
    if os.path.lexists(snapshot_path): raise Refused("snapshot already exists; preserve evidence")
    snapshot = current_legacy_snapshot(root, old_receipt)
    save(snapshot_path, snapshot)
    _, sha = read_trusted(snapshot_path)
    return {"snapshot": snapshot_path, "authorization_required": "CURRENT-EVIDENCE:" + sha,
            "historical_provenance": "NOT_ESTABLISHED"}


def reconcile_legacy(root, receipt, old_receipt, snapshot_path, authorization):
    if not isinstance(authorization, str) or not authorization.startswith("CURRENT-EVIDENCE:"):
        raise Refused("explicit owner CURRENT-EVIDENCE authorization required")
    snapshot, snapshot_sha = read_trusted(snapshot_path, authorization[len("CURRENT-EVIDENCE:"):])
    if authorization != "CURRENT-EVIDENCE:" + snapshot_sha:
        raise Refused("authorization does not bind exact snapshot bytes")
    if current_legacy_snapshot(root, old_receipt) != snapshot:
        raise Refused("current legacy snapshot changed; no removals")
    evidence = receipt + ".reconcile-" + snapshot_sha + ".json"
    if os.path.lexists(evidence): raise Refused("reconciliation already attempted; preserve evidence")
    original, old_sha = read_trusted(old_receipt)
    journal = {"snapshot": snapshot, "snapshot_sha256": snapshot_sha,
               "original_receipt": original, "old_receipt_sha256": old_sha,
               "authority": "CURRENT-EVIDENCE", "removed": [], "complete": False}
    save(evidence, journal)  # Durable evidence before the first unlink.
    for path, rec in snapshot["objects"].items():
        ancestor_trust(root, [path], {})
        verify_owned(root, path, rec)
        parent, leaf = _open_parent(root, _target(root, path))
        try:
            if not matches(os.stat(leaf, dir_fd=parent, follow_symlinks=False), rec["identity"]):
                raise Refused("current legacy object raced; preserve evidence")
            os.unlink(leaf, dir_fd=parent)
            os.fsync(parent)
        finally: os.close(parent)
        journal["removed"].append(path)
        save(evidence, journal)
    if any(inspect(root, path) is not None for path in snapshot["objects"]):
        raise Refused("reconciliation absence check failed")
    journal["complete"] = True
    save(evidence, journal)
    return {"removed": journal["removed"], "evidence": evidence,
            "historical_provenance": "NOT_ESTABLISHED"}


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "remove", "status", "migrate", "snapshot-legacy", "reconcile-legacy"))
    parser.add_argument("matrix")
    parser.add_argument("--root", default="/")
    parser.add_argument("--receipt", default=DEFAULT_RECEIPT)
    parser.add_argument("--legacy-receipt")
    parser.add_argument("--legacy-proof")
    parser.add_argument("--legacy-proof-sha256")
    parser.add_argument("--snapshot")
    parser.add_argument("--owner-authorization")
    args = parser.parse_args(argv)
    if os.geteuid() != 0 and not (os.environ.get("WPCG_FIXTURES_TEST_ONLY") == "1" and args.root != "/"):
        raise Refused("root required outside isolated tests")
    with open(args.matrix) as stream: matrix = json.load(stream)
    if matrix.get("canary") != CANARY: raise Refused("matrix canary mismatch")
    with locked(args.receipt):
        if args.action == "create": result = create(matrix["fixtures"], args.root, args.receipt, os.geteuid() == 0)
        elif args.action == "remove": result = remove(matrix["fixtures"], args.root, args.receipt)
        elif args.action == "snapshot-legacy":
            result = snapshot_legacy(args.root, args.legacy_receipt, args.snapshot)
        elif args.action == "reconcile-legacy":
            result = reconcile_legacy(args.root, args.receipt, args.legacy_receipt, args.snapshot, args.owner_authorization)
        elif args.action == "migrate":
            result = migrate(matrix["fixtures"], args.root, args.receipt, args.legacy_receipt, args.legacy_proof, args.legacy_proof_sha256)
        else: result = status(matrix["fixtures"], args.root, args.receipt)
    print(json.dumps(result, sort_keys=True))
    return (1 if result else 0) if args.action == "status" else (1 if args.action == "remove" and result["left"] else 0)

if __name__ == "__main__":
    try: raise SystemExit(main(sys.argv[1:]))
    except (Refused, OSError, ValueError, TypeError, KeyError) as error:
        print("REFUSED: " + str(error), file=sys.stderr)
        raise SystemExit(2)
