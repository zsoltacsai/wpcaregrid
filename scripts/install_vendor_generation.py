#!/usr/bin/env python3
"""B4: publish one reviewed vendor build. Run the pinned copy with python3 -I.

Stage the pinned checker alongside this script. The build's generation.json
defaults to the archive's sibling. No helper, PHP or Composer is executed.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tarfile
import tempfile
import types

CHECKER_SHA256 = "adb5e66e456e661684723d19fd0ace95cbe1ded8d961955cf6fceca8a6b46f89"
DEPLOY_LOCK = Path("/var/lib/wpcaregrid-deploy/production/state/deploy.lock")
GENERATIONS_ROOT = Path("/var/www/wpcaregrid-production/releases/.vendor-generations")
MAX_ARCHIVE = 512 << 20
MAX_MEMBER = 64 << 20
MAX_MEMBERS = 50000


class Refused(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Refused(reason)


def trusted_dir(path):
    require(path.is_absolute() and ".." not in path.parts, "absolute_path_required")
    for parent in (*reversed(path.parents), path):
        info = parent.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == info.st_gid == 0
                and not info.st_mode & 0o022, "untrusted_directory")


def trusted_file(path, limit):
    trusted_dir(path.parent)
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == info.st_gid == 0
            and info.st_nlink == 1 and not info.st_mode & 0o022
            and 0 < info.st_size <= limit, "untrusted_input")


def load_checker():
    path = Path(__file__).with_name("production_vendor_refresh_check.py")
    trusted_file(path, 256 << 10)
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == CHECKER_SHA256, "checker_pin_mismatch")
    module = types.ModuleType("pinned_vendor_checker")
    exec(compile(raw, str(path), "exec"), module.__dict__)
    return module


def sync_dir(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_file(path, source, size):
    with path.open("xb") as out:
        shutil.copyfileobj(source, out, length=1 << 20)
        require(out.tell() == size, "short_write")
        out.flush()
        os.fchmod(out.fileno(), 0o644)
        os.fsync(out.fileno())


def unpack(stream, stage):
    # Builder emits explicit directories before children. Never restore tar
    # ownership, links, special files, extended attributes or permissions.
    directories = {stage}
    total = 0
    with tarfile.open(fileobj=stream, mode="r:") as archive:
        for index, member in enumerate(archive):
            parts = member.name.split("/")
            require(parts[0] == "vendor" and len(parts) <= 64
                    and all(p not in ("", ".", "..") for p in parts), "invalid_path")
            total += member.size
            require(index < MAX_MEMBERS and 0 <= member.size <= MAX_MEMBER
                    and total <= MAX_ARCHIVE, "archive_limit")
            directory = member.type == tarfile.DIRTYPE
            require((directory and member.size == 0 or member.type == tarfile.REGTYPE)
                    and member.sparse is None and not member.linkname, "invalid_type")
            require(member.uid == member.gid == member.mtime == 0
                    and member.mode == (0o755 if directory else 0o644), "invalid_metadata")
            path = stage.joinpath(*parts)
            require(path.parent in directories and not os.path.lexists(path), "invalid_inventory")
            if directory:
                path.mkdir()
                path.chmod(0o755)
                directories.add(path)
            else:
                with archive.extractfile(member) as source:
                    write_file(path, source, member.size)
    for path in sorted(directories, key=lambda p: len(p.parts), reverse=True):
        sync_dir(path)


def verify(check, path, lock, raw):
    trusted_dir(path)
    require(stat.S_IMODE(path.lstat().st_mode) == 0o755, "generation_mode")
    for directory in (path / "vendor", path / "vendor/composer"):
        trusted_dir(directory)
    trusted_file(path / "generation.json", check.GENERATION_MAX_BYTES)
    require((path / "generation.json").read_bytes() == raw, "generation_mismatch")
    result = check.cmd_generation(path, lock, installed_layout=True)
    require(result["result"] == "PASS", "invalid_generation:" + ",".join(result["failed"]))


def references(check, releases, digest):
    matches, unknown = [], []
    for path in sorted(releases.iterdir()):
        if not re.fullmatch("[0-9a-f]{40}", path.name):
            continue
        try:
            trusted_dir(path / "vendor")
            bridge = check._read_nofollow(path / "vendor/autoload.php", 65536)
            generation = check.bridge_v2_digest(bridge)
            if generation == digest:
                matches.append(path.name)
            elif generation is None:
                unknown.append(path.name)
        except (OSError, Refused, check.CheckFailed):
            unknown.append(path.name)
    return {"release_references": matches, "unclassified_releases": unknown,
            "running_processes_checked": False, "deletion_authorized": False}


def publish(check, args, archive):
    root = GENERATIONS_ROOT
    target = root / args.packages_sha256
    trusted_dir(root.parent)
    document = args.generation or args.archive.with_name("generation.json")
    trusted_file(document, check.GENERATION_MAX_BYTES)
    trusted_file(args.lock, 16_000_000)
    raw = document.read_bytes()
    metadata = check.parse_generation_json(raw)
    for key in ("packages_sha256", "tree_sha256", "archive_sha256"):
        require(metadata[key] == getattr(args, key), key + "_mismatch")
    require(hashlib.file_digest(archive, "sha256").hexdigest() == args.archive_sha256,
            "archive_digest_mismatch")
    archive.seek(0)
    lock = check.cmd_packages_digest(args.lock)
    require(lock["lock_sha256"] == metadata["build_lock_sha256"]
            and lock["packages_sha256"] == target.name, "lock_mismatch")
    readonly = args.verify_only or args.gc_report
    if not os.path.lexists(root):
        require(not readonly, "generation_missing")
        root.mkdir()
        root.chmod(0o755)
        sync_dir(root.parent)
    trusted_dir(root)
    require(stat.S_IMODE(root.lstat().st_mode) == 0o755, "generations_mode")
    action = "verified"
    if not os.path.lexists(target):
        require(not readonly, "generation_missing")
        # A private parent lets the staged child have its final name and mode
        # during the exact same installed-layout check as a subsequent run.
        with tempfile.TemporaryDirectory(prefix=".incoming-", dir=root) as tmp:
            stage = Path(tmp) / target.name
            stage.mkdir()
            stage.chmod(0o755)
            unpack(archive, stage)
            with document.open("rb") as source:
                write_file(stage / "generation.json", source, len(raw))
            sync_dir(stage)
            verify(check, stage, args.lock, raw)
            require(not os.path.lexists(target), "target_appeared")
            stage.rename(target)
            sync_dir(Path(tmp))
        sync_dir(root)
        action = "installed"
    else:
        verify(check, target, args.lock, raw)
    report = {"result": "PASS", "action": action, **metadata}
    if args.gc_report:
        report.update(references(check, root.parent, target.name))
    return report


def run(check, args):
    trusted_dir(DEPLOY_LOCK.parent)
    info = DEPLOY_LOCK.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == info.st_gid == 0
            and info.st_nlink == 1 and stat.S_IMODE(info.st_mode) == 0o600, "invalid_deploy_lock")
    with DEPLOY_LOCK.open("rb") as lock:
        require(os.path.samestat(info, os.fstat(lock.fileno())), "deploy_lock_changed")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused("deploy_lock_busy") from None
        trusted_file(args.archive, MAX_ARCHIVE)
        with args.archive.open("rb") as archive:
            return publish(check, args, archive)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--lock", required=True, type=Path)
    parser.add_argument("--generation", type=Path)
    for key in ("archive", "tree", "packages"):
        parser.add_argument("--" + key + "-sha256", required=True)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--verify-only", action="store_true")
    modes.add_argument("--gc-report", action="store_true")
    args = parser.parse_args()
    require(os.geteuid() == os.getegid() == 0 and sys.flags.isolated, "isolated_root_required")
    os.umask(0o077)
    check = load_checker()
    try:
        print(json.dumps(run(check, args), sort_keys=True))
    except check.CheckFailed as error:
        raise Refused(str(error).split(":")[0]) from None


if __name__ == "__main__":
    try:
        main()
    except (Refused, OSError, tarfile.TarError, ValueError, RecursionError) as error:
        print(json.dumps({"result": "FAIL", "reason": str(error) if isinstance(error, Refused)
                          else type(error).__name__}))
        sys.exit(1)
