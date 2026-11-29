#!/usr/bin/python3
"""Pre-acceptance mode normalization for the exact Gate 2 1.0.21 package and runner.

This stage runs as root after the package and runner bundle have been installed and
before the acceptance preflight/probe. It repairs **permission bits only**, and only for
the exact file and directory set pinned in ``pins.json``.

Before any ``chmod`` it verifies, for every object:

* the exact expected file/directory set, with no missing or unexpected entries;
* regular-file or directory type, never a symlink;
* root ownership and single link count for every regular file;
* the pinned SHA-256 of every file and of the checksum manifest;
* a non-symlink, root-owned, non-group/world-writable parent chain.

Any preflight mismatch refuses the whole stage before changing a mode bit. An
operating-system failure during chmod or post-repair validation can leave earlier exact
mode corrections in place, but writes no success report. After applying the pinned Git
modes it rescans the tree, recomputes the Git tree object and re-verifies the checksum
manifest. It never changes content, ownership, group, type or link count.

Usage:
    normalize-permissions.py --package-dir DIR --runner-dir DIR --report FILE
    normalize-permissions.py --package-dir DIR --runner-dir DIR --check-only

Exit codes: 0 = modes exact and (unless --check-only) report written; 2 = refused.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import stat
import sys

sys.dont_write_bytecode = True
SELF = pathlib.Path(__file__).resolve()
DEFAULT_PINS = SELF.parent / "pins.json"
MODE_RE = re.compile(r"0[0-7]{3}\Z")
REPORT_SCHEMA = 1
MAX_REPORT_BYTES = 1024 * 1024


class Refuse(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def sha256_fd(fd: int) -> str:
    digest = hashlib.sha256()
    while True:
        block = os.read(fd, 1024 * 1024)
        if not block:
            return digest.hexdigest()
        digest.update(block)


def git_tree_oid(root: pathlib.Path) -> str:
    """Recompute the Git SHA-1 tree object from a tree's bytes and modes."""
    def build(directory: pathlib.Path) -> bytes:
        entries = []
        for child in directory.iterdir():
            info = os.lstat(child)
            if stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                mode = b"40000"
                oid = build(child)
                sort_name = os.fsencode(child.name) + b"/"
            elif stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                mode = b"100755" if stat.S_IMODE(info.st_mode) & 0o111 else b"100644"
                with open(child, "rb") as stream:
                    content = stream.read()
                oid = hashlib.sha1(b"blob " + str(len(content)).encode("ascii") + b"\0" + content).digest()
                sort_name = os.fsencode(child.name)
            else:
                raise Refuse("unexpected-object-type")
            entries.append((sort_name, mode + b" " + os.fsencode(child.name) + b"\0" + oid))
        payload = b"".join(item for _, item in sorted(entries, key=lambda row: row[0]))
        return hashlib.sha1(b"tree " + str(len(payload)).encode("ascii") + b"\0" + payload).digest()
    return build(root).hex()


def _lstat(path: pathlib.Path) -> os.stat_result:
    try:
        return os.lstat(path)
    except OSError as exc:
        raise Refuse("unreadable-object") from exc


def _open_regular(path: pathlib.Path) -> int:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as exc:
        raise Refuse("unreadable-object") from exc
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        os.close(fd)
        raise Refuse("unexpected-object-type")
    return fd


def _open_directory(path: pathlib.Path) -> int:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as exc:
        raise Refuse("unreadable-object") from exc
    info = os.fstat(fd)
    if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
        os.close(fd)
        raise Refuse("unexpected-object-type")
    return fd


def verify_parent_chain(root: pathlib.Path, owner: tuple, allow_nonroot: bool,
                        allow_writable_parents: bool) -> None:
    """Every ancestor must be a real, root-owned, non-group/world-writable directory."""
    chain = [root] + list(root.parents)
    for item in chain:
        info = _lstat(item)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise Refuse("unsafe-parent-chain")
        if not allow_nonroot and (info.st_uid, info.st_gid) != owner:
            raise Refuse("unsafe-parent-owner")
        if not allow_writable_parents and stat.S_IMODE(info.st_mode) & 0o022:
            raise Refuse("unsafe-parent-mode")


def scan(root: pathlib.Path) -> tuple:
    """Return (files, dirs) as relative POSIX paths, without following links."""
    files, dirs = {}, {}
    stack = [(root, "")]
    while stack:
        directory, prefix = stack.pop()
        try:
            entries = list(os.scandir(directory))
        except OSError as exc:
            raise Refuse("unreadable-object") from exc
        for entry in entries:
            relative = entry.name if not prefix else prefix + "/" + entry.name
            info = entry.stat(follow_symlinks=False)
            if entry.is_symlink() or stat.S_ISLNK(info.st_mode):
                raise Refuse("symlink-entry")
            if stat.S_ISDIR(info.st_mode):
                dirs[relative] = (info.st_dev, info.st_ino)
                stack.append((pathlib.Path(entry.path), relative))
            elif stat.S_ISREG(info.st_mode):
                files[relative] = (info.st_dev, info.st_ino)
            else:
                raise Refuse("unexpected-object-type")
    return files, dirs


def verify_tree(root: pathlib.Path, spec: dict, owner: tuple, allow_nonroot: bool) -> dict:
    """Verify the exact set, types, ownership, links, content hashes and manifest."""
    expected_files = spec["files"]
    expected_dirs = spec["dirs"]
    if not isinstance(expected_files, dict) or not isinstance(expected_dirs, dict):
        raise Refuse("invalid-pins")
    if "" not in expected_dirs:
        raise Refuse("invalid-pins")
    info = _lstat(root)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise Refuse("unexpected-root-type")
    if not allow_nonroot and (info.st_uid, info.st_gid) != owner:
        raise Refuse("wrong-root-owner")
    actual_files, actual_dirs = scan(root)
    if set(actual_files) != set(expected_files) or actual_dirs.keys() != set(expected_dirs) - {""}:
        raise Refuse("unexpected-file-set")
    # Verify each directory identity/ownership and keep its identity for the chmod pass.
    directory_ids = {"": (info.st_dev, info.st_ino)}
    for relative in sorted(expected_dirs):
        if relative == "":
            continue
        path = root / relative
        current = _lstat(path)
        if (not stat.S_ISDIR(current.st_mode) or stat.S_ISLNK(current.st_mode)
                or actual_dirs.get(relative) != (current.st_dev, current.st_ino)):
            raise Refuse("unexpected-object-type")
        if not allow_nonroot and (current.st_uid, current.st_gid) != owner:
            raise Refuse("wrong-object-owner")
        if not MODE_RE.fullmatch(expected_dirs[relative]):
            raise Refuse("invalid-pins")
        directory_ids[relative] = (current.st_dev, current.st_ino)
    file_ids = {}
    for relative in sorted(expected_files):
        pin = expected_files[relative]
        if not isinstance(pin, dict) or set(pin) != {"sha256", "mode"}:
            raise Refuse("invalid-pins")
        if not isinstance(pin["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", pin["sha256"]):
            raise Refuse("invalid-pins")
        if not isinstance(pin["mode"], str) or not MODE_RE.fullmatch(pin["mode"]):
            raise Refuse("invalid-pins")
        path = root / relative
        fd = _open_regular(path)
        try:
            current = os.fstat(fd)
            if actual_files.get(relative) != (current.st_dev, current.st_ino):
                raise Refuse("object-replaced")
            if not allow_nonroot and (current.st_uid, current.st_gid) != owner:
                raise Refuse("wrong-object-owner")
            if sha256_fd(fd) != pin["sha256"]:
                raise Refuse("content-mismatch")
        finally:
            os.close(fd)
        file_ids[relative] = actual_files[relative]
    manifest = root / "SHA256SUMS"
    if "SHA256SUMS" not in expected_files:
        raise Refuse("invalid-pins")
    sums_fd = _open_regular(manifest)
    try:
        if sha256_fd(sums_fd) != expected_files["SHA256SUMS"]["sha256"]:
            raise Refuse("manifest-mismatch")
    finally:
        os.close(sums_fd)
    return {"files": file_ids, "dirs": directory_ids}


def apply_modes(root: pathlib.Path, spec: dict, identities: dict) -> list:
    """Apply only the pinned mode bits after re-checking each object's identity."""
    repaired = []
    targets = [("", spec["dirs"][""], True)]
    targets += [(rel, spec["dirs"][rel], True) for rel in sorted(spec["dirs"]) if rel]
    targets += [(rel, spec["files"][rel]["mode"], False) for rel in sorted(spec["files"])]
    for relative, mode_text, is_dir in targets:
        path = root if relative == "" else root / relative
        expected_id = identities["dirs" if is_dir else "files"].get(relative)
        if expected_id is None:
            raise Refuse("object-replaced")
        fd = _open_directory(path) if is_dir else _open_regular(path)
        try:
            current = os.fstat(fd)
            if (current.st_dev, current.st_ino) != expected_id:
                raise Refuse("object-replaced")
            target = int(mode_text, 8)
            if stat.S_IMODE(current.st_mode) != target:
                try:
                    os.fchmod(fd, target)
                except OSError as exc:
                    raise Refuse("chmod-refused") from exc
                after = os.fstat(fd)
                if (after.st_dev, after.st_ino) != expected_id or stat.S_IMODE(after.st_mode) != target:
                    raise Refuse("chmod-verification-failed")
                repaired.append({"path": relative, "from": oct(stat.S_IMODE(current.st_mode))[2:].zfill(4),
                                 "to": mode_text})
        finally:
            os.close(fd)
    return repaired


def verify_after(root: pathlib.Path, spec: dict, owner: tuple, allow_nonroot: bool) -> None:
    """Recompute the tree, modes and checksum relationships after the repair."""
    for relative, pin in spec["files"].items():
        info = _lstat(root / relative)
        if (not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != int(pin["mode"], 8)):
            raise Refuse("post-mode-mismatch")
    for relative, mode_text in spec["dirs"].items():
        path = root if relative == "" else root / relative
        info = _lstat(path)
        if (not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode)
                or stat.S_IMODE(info.st_mode) != int(mode_text, 8)):
            raise Refuse("post-mode-mismatch")
    if git_tree_oid(root) != spec["tree"]:
        raise Refuse("post-tree-mismatch")
    sums = root / "SHA256SUMS"
    with open(sums, "rb") as stream:
        if hashlib.sha256(stream.read()).hexdigest() != spec["sha256sums"]:
            raise Refuse("post-sums-mismatch")
    # Verify every declared checksum relationship as the final content check.
    fd = _open_regular(sums)
    try:
        text = os.read(fd, MAX_REPORT_BYTES).decode("ascii")
    finally:
        os.close(fd)
    declared = {}
    for row in text.splitlines():
        parts = row.split("  ", 1)
        if len(parts) != 2 or not re.fullmatch(r"[0-9a-f]{64}", parts[0]) or parts[1] in declared:
            raise Refuse("invalid-manifest")
        declared[parts[1]] = parts[0]
    if set(declared) != set(spec["files"]) - {"SHA256SUMS"}:
        raise Refuse("invalid-manifest")
    for relative, digest in declared.items():
        if digest != spec["files"][relative]["sha256"]:
            raise Refuse("post-checksum-mismatch")


def prepare_tree(root: pathlib.Path, spec: dict, *, owner=(0, 0), allow_nonroot=False,
                 verify_parents=True, allow_writable_parents=False) -> dict:
    """Validate one complete tree without changing its permissions."""
    root = pathlib.Path(root)
    if verify_parents:
        verify_parent_chain(root, owner, allow_nonroot, allow_writable_parents)
    identities = verify_tree(root, spec, owner, allow_nonroot)
    return {"root": root, "spec": spec, "identities": identities}


def finish_tree(prepared: dict, *, owner=(0, 0), allow_nonroot=False, apply=True) -> dict:
    """Apply the already-approved mode set, then verify the final tree."""
    root, spec, identities = prepared["root"], prepared["spec"], prepared["identities"]
    repaired = apply_modes(root, spec, identities) if apply else []
    verify_after(root, spec, owner, allow_nonroot)
    return {"repaired": repaired, "files": len(spec["files"]), "dirs": len(spec["dirs"])}


def normalize_pair(package_root: pathlib.Path, package_spec: dict,
                   runner_root: pathlib.Path, runner_spec: dict, *, owner=(0, 0),
                   allow_nonroot=False, verify_parents=True,
                   allow_writable_parents=False) -> tuple:
    """Preflight both trees completely before changing any package or runner mode."""
    package_prepared = prepare_tree(package_root, package_spec, owner=owner,
                                    allow_nonroot=allow_nonroot,
                                    verify_parents=verify_parents,
                                    allow_writable_parents=allow_writable_parents)
    runner_prepared = prepare_tree(runner_root, runner_spec, owner=owner,
                                   allow_nonroot=allow_nonroot,
                                   verify_parents=verify_parents,
                                   allow_writable_parents=allow_writable_parents)
    package = finish_tree(package_prepared, owner=owner, allow_nonroot=allow_nonroot)
    runner = finish_tree(runner_prepared, owner=owner, allow_nonroot=allow_nonroot)
    return package, runner


def normalize(root: pathlib.Path, spec: dict, *, owner=(0, 0), allow_nonroot=False,
              verify_parents=True, allow_writable_parents=False, apply=True) -> dict:
    prepared = prepare_tree(root, spec, owner=owner, allow_nonroot=allow_nonroot,
                            verify_parents=verify_parents,
                            allow_writable_parents=allow_writable_parents)
    return finish_tree(prepared, owner=owner, allow_nonroot=allow_nonroot, apply=apply)


def load_pins(path: pathlib.Path) -> dict:
    try:
        raw = path.read_text(encoding="utf-8")
        pins = json.loads(raw)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        raise Refuse("invalid-pins") from exc
    if not isinstance(pins, dict) or set(pins) != {"schema", "package", "runner"}:
        raise Refuse("invalid-pins")
    if pins.get("schema") != 1:
        raise Refuse("invalid-pins")
    for side in ("package", "runner"):
        spec = pins.get(side)
        if not isinstance(spec, dict) or set(spec) != {"version", "tree", "sha256sums", "files", "dirs"}:
            raise Refuse("invalid-pins")
        if not re.fullmatch(r"[0-9a-f]{40}", spec["tree"]) or not re.fullmatch(r"[0-9a-f]{64}", spec["sha256sums"]):
            raise Refuse("invalid-pins")
    return pins


def write_report(path: pathlib.Path, pins: dict, package: dict, runner: dict,
                 repaired: dict, owner=(0, 0)) -> None:
    report = {
        "schema": REPORT_SCHEMA,
        "status": "complete",
        "mode_scope": "mode-bits-only",
        "content_changed": False,
        "ownership_changed": False,
        "package": {
            "version": pins["package"]["version"],
            "tree": pins["package"]["tree"],
            "sha256sums": pins["package"]["sha256sums"],
            "files_verified": package["files"],
            "dirs_verified": package["dirs"],
        },
        "runner": {
            "version": pins["runner"]["version"],
            "tree": pins["runner"]["tree"],
            "sha256sums": pins["runner"]["sha256sums"],
            "files_verified": runner["files"],
            "dirs_verified": runner["dirs"],
        },
        "repaired": repaired,
    }
    payload = json.dumps(report, sort_keys=True, separators=(",", ":")).encode("ascii")
    path.parent.mkdir(mode=0o700, parents=False, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    except OSError as exc:
        raise Refuse("report-exists") from exc
    try:
        os.fchmod(fd, 0o600)
        view = memoryview(payload)
        while view:
            written = os.write(fd, view)
            if written <= 0:
                raise OSError("short write")
            view = view[written:]
        os.fsync(fd)
    except OSError as exc:
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            os.unlink(path)
        except OSError:
            pass
        raise Refuse("report-write-failed") from exc
    os.close(fd)
    info = _lstat(path)
    if (not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode)
            or (info.st_uid, info.st_gid) != owner
            or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1):
        raise Refuse("report-metadata")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Normalize Gate 2 1.0.21 package/runner mode bits.")
    parser.add_argument("--package-dir", required=True)
    parser.add_argument("--runner-dir", required=True)
    parser.add_argument("--report")
    parser.add_argument("--pins", default=str(DEFAULT_PINS))
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args(argv)
    if os.geteuid() != 0:
        print("REFUSED:not-root", file=sys.stderr)
        return 2
    if not args.check_only and not args.report:
        print("REFUSED:report-required", file=sys.stderr)
        return 2
    try:
        pins = load_pins(pathlib.Path(args.pins))
        if pins["package"]["version"] != "1.0.21" or pins["runner"]["version"] != "1.0.21-post-io-v1":
            raise Refuse("version-mismatch")
        if args.check_only:
            package = normalize(pathlib.Path(args.package_dir), pins["package"], apply=False)
            runner = normalize(pathlib.Path(args.runner_dir), pins["runner"], apply=False)
        else:
            package, runner = normalize_pair(pathlib.Path(args.package_dir), pins["package"],
                                             pathlib.Path(args.runner_dir), pins["runner"])
        if args.check_only:
            print("OK: modes exact")
            return 0
        write_report(pathlib.Path(args.report), pins, package, runner,
                     {"package": package["repaired"], "runner": runner["repaired"]})
        print("OK: normalized package=%d runner=%d" % (len(package["repaired"]), len(runner["repaired"])))
        return 0
    except Refuse as exc:
        print("REFUSED:" + exc.code, file=sys.stderr)
        return 2
    except OSError:
        print("REFUSED:io", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
