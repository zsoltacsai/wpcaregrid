#!/usr/bin/env python3
"""Production release and artifact retention (docs/RELEASE_RETENTION_DESIGN.md).

Reads helper state (the ``current`` link, PASS receipts) and removes only old release trees and old transfer
tarballs. It never creates, activates or modifies a release. Default is a dry run that prints a plan hash; an
apply run must present that exact hash. The deploy lock is held exclusively while the tool runs, so it can never
overlap a deploy.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path

SHA_RE = re.compile(r"[0-9a-f]{40}")
KEEP_DEFAULT = 5
KEEP_MIN = 3


class Refused(Exception):
    pass


def layout(root: Path, www: Path) -> dict[str, Path]:
    return {
        "releases": www / "releases",
        "current": www / "current",
        "inbox": root / "inbox",
        "incoming": root / "incoming",
        "receipts": root / "receipts",
        "state": root / "state",
    }


def _check_roots(paths: dict[str, Path]) -> None:
    """Every root must be a real directory reached without any symlink, owned by the running user (except incoming)."""
    for name in ("releases", "inbox", "incoming", "receipts", "state"):
        path = paths[name]
        try:
            info = path.lstat()
        except OSError:
            raise Refused(f"root_missing:{name}") from None
        # incoming is the deploy-owned transfer directory; every other root belongs to the running (root) user.
        owner_ok = name == "incoming" or info.st_uid == os.geteuid()
        if not stat.S_ISDIR(info.st_mode) or not owner_ok or os.path.realpath(path) != str(path):
            raise Refused(f"root_invalid:{name}")


def _read_regular(path: Path, limit: int = 1_000_000) -> str:
    """Read a regular file without following a final symlink; anything else is an error."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("not a regular file")
        return os.read(fd, limit).decode("utf-8")
    finally:
        os.close(fd)


def _check_state(state: Path) -> None:
    """Refuse on any fence, maintenance marker, temp file, rehearsal journal or unfinished release journal."""
    for entry in sorted(state.iterdir()):
        name = entry.name
        if name in ("deploy.lock", "database-release.lock", "jobs.lock"):
            continue
        if name == "maintenance":
            # Measured on production 2026-12-12: a static bootstrap fixture canary, not a live maintenance marker.
            try:
                canary = _read_regular(entry) == "WPCG-FIXTURE-CANARY-v1\n"
            except OSError:
                canary = False
            if not canary:
                raise Refused("state_not_idle:maintenance")
            continue
        if re.fullmatch(r"phase2b-rehearsal-[0-9A-Za-z_-]+\.json", name):
            try:
                data = json.loads(_read_regular(entry))
                done = data.get("state") == "CLEANED" and data.get("cleanup_verified") is True
            except (OSError, ValueError, AttributeError):
                done = False
            if not done:
                raise Refused(f"state_not_idle:{name}")
            continue
        receipt = re.fullmatch(r"phase2b-dba-receipt-([0-9A-Za-z_-]+)\.json", name)
        if receipt:
            # A receipt is only idle history when the same transaction's rehearsal journal is CLEANED and verified.
            try:
                ok = json.loads(_read_regular(entry)).get("schema") == 1
                rehearsal = json.loads(_read_regular(state / f"phase2b-rehearsal-{receipt.group(1)}.json"))
                ok = ok and rehearsal.get("state") == "CLEANED" and rehearsal.get("cleanup_verified") is True
            except (OSError, ValueError, AttributeError):
                ok = False
            if not ok:
                raise Refused(f"state_not_idle:{name}")
            continue
        if name.startswith(".") or name.startswith("phase2b-") or name == "workers-disabled":
            raise Refused(f"state_not_idle:{name}")
        if (name == "bootstrap-install.json" or re.fullmatch(r"db-release-[0-9A-Za-z_-]+\.json", name)):
            try:
                done = json.loads(_read_regular(entry)).get("state") == "COMPLETE"
            except (OSError, ValueError, AttributeError):
                done = False
            if not done:
                raise Refused(f"state_not_idle:{name}")
            continue
        raise Refused(f"state_unknown:{name}")


def _receipts(receipts_dir: Path) -> list[dict]:
    """PASS receipts, oldest first. An unreadable or malformed receipt refuses the whole run (fail closed)."""
    out = []
    for path in sorted(receipts_dir.glob("deploy-*.json")):
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            raise Refused(f"receipt_not_regular:{path.name}")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise Refused(f"receipt_unreadable:{path.name}") from None
        if not isinstance(data, dict):
            raise Refused(f"receipt_malformed:{path.name}")
        if data.get("result") != "PASS":
            continue
        sha, completed = data.get("application_sha"), data.get("completed_at")
        if not (isinstance(sha, str) and SHA_RE.fullmatch(sha) and isinstance(completed, str)):
            raise Refused(f"receipt_malformed:{path.name}")
        prev = data.get("previous_sha")
        if prev is not None and not (isinstance(prev, str) and SHA_RE.fullmatch(prev)):
            raise Refused(f"receipt_malformed:{path.name}")
        out.append({"sha": sha, "previous": prev, "at": completed})
    out.sort(key=lambda r: r["at"])  # stable: equal timestamps keep receipt filename order
    return out


def _live_sha(current: Path, releases: Path) -> str:
    if not current.is_symlink():
        raise Refused("current_not_symlink")
    target = Path(os.readlink(current))
    if not target.is_absolute():
        target = current.parent / target
    if target.parent != releases or not SHA_RE.fullmatch(target.name):
        raise Refused("current_target_invalid")
    return target.name


def _ident(path: Path) -> list[int]:
    info = path.lstat()
    return [info.st_dev, info.st_ino, info.st_mtime_ns]


def plan(paths: dict[str, Path], keep: int) -> dict:
    if keep < KEEP_MIN:
        raise Refused("keep_too_small")
    _check_roots(paths)
    _check_state(paths["state"])
    live = _live_sha(paths["current"], paths["releases"])
    receipts = _receipts(paths["receipts"])
    if not receipts:
        raise Refused("no_pass_receipts")
    passed = [r["sha"] for r in receipts]
    # Newest PASS per SHA, newest first.
    ordered: list[str] = []
    for sha in reversed(passed):
        if sha not in ordered:
            ordered.append(sha)
    if live not in ordered:
        raise Refused("live_release_without_pass_receipt")
    protected = {live}
    protected.add(receipts[-1]["sha"])
    for r in receipts:
        # The previous release of the live release and of the last three deploys is a rollback target.
        if r["previous"] and (r["sha"] == live or r in receipts[-3:]):
            protected.add(r["previous"])
    kept = set(ordered[:keep]) | protected
    present = sorted(p.name for p in paths["releases"].iterdir()
                     if SHA_RE.fullmatch(p.name) and p.is_dir() and not p.is_symlink())
    remove_releases = [s for s in present if s in ordered and s not in kept]
    identity = {f"releases/{s}": _ident(paths["releases"] / s) for s in remove_releases}
    remove_tars = []
    for key in ("inbox", "incoming"):
        for p in sorted(paths[key].iterdir()):
            m = re.fullmatch(r"([0-9a-f]{40})\.tar", p.name)
            if m and p.is_file() and not p.is_symlink() and m.group(1) in ordered and m.group(1) not in kept:
                remove_tars.append(f"{key}/{p.name}")
                identity[f"{key}/{p.name}"] = _ident(p)
    result = {"keep": keep, "live": live, "protected": sorted(protected), "kept": sorted(kept),
              "remove_releases": remove_releases, "remove_tars": remove_tars, "identity": identity}
    result["plan_sha256"] = hashlib.sha256(json.dumps(
        {k: result[k] for k in ("keep", "live", "remove_releases", "remove_tars", "identity")},
        sort_keys=True).encode()).hexdigest()
    return result


def _size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file() and not f.is_symlink())


def _audit(fd: int | None, record: dict) -> None:
    if fd is not None:
        record = {"time": datetime.now(timezone.utc).isoformat(), **record}
        data = (json.dumps(record, sort_keys=True) + "\n").encode()
        view = memoryview(data)
        while view:  # os.write may be short; a truncated record must never count as written
            written = os.write(fd, view)
            if written <= 0:
                raise OSError("audit write made no progress")
            view = view[written:]
        os.fsync(fd)


def _open_dir(path: Path) -> int:
    return os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)


def apply(paths: dict[str, Path], result: dict, audit_fd: int | None = None) -> dict:
    """Delete relative to pinned directory descriptors; a swapped object (identity changed) refuses."""
    freed = 0
    removed = []
    audit_incomplete: list[str] = []
    fds = {k: _open_dir(paths[k]) for k in ("releases", "inbox", "incoming")}
    try:
        for rel, expect in result["identity"].items():
            key, name = rel.split("/", 1)
            if key not in fds or "/" in name or name in ("", ".", ".."):
                raise Refused("path_invalid")
            info = os.stat(name, dir_fd=fds[key], follow_symlinks=False)
            if [info.st_dev, info.st_ino, info.st_mtime_ns] != expect:
                raise Refused(f"object_changed:{rel}")
            before = freed
            # Intent is made durable first: if the audit trail cannot be written, nothing more is deleted.
            _audit(audit_fd, {"event": "removing", "path": rel, "sha": name.removesuffix(".tar")})
            if key == "releases":
                if not stat.S_ISDIR(info.st_mode):
                    raise Refused(f"not_a_directory:{rel}")
                freed += _size(paths["releases"] / name)
                shutil.rmtree(name, dir_fd=fds[key])
            else:
                if not stat.S_ISREG(info.st_mode):
                    raise Refused(f"not_a_file:{rel}")
                freed += info.st_size
                os.unlink(name, dir_fd=fds[key])
            removed.append(rel)
            try:
                _audit(audit_fd, {"event": "removed", "path": rel, "bytes": freed - before,
                              "sha": name.removesuffix(".tar"),
                                  "reason": "beyond_keep_with_pass_receipt"})
            except OSError:
                audit_incomplete.append(rel)  # the durable "removing" record already exists
    finally:
        for fd in fds.values():
            os.close(fd)
    return {"removed": removed, "freed_bytes": freed, "audit_incomplete": audit_incomplete}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default="/var/lib/wpcaregrid-deploy/production")
    ap.add_argument("--www", default="/var/www/wpcaregrid-production")
    ap.add_argument("--keep", type=int, default=KEEP_DEFAULT)
    ap.add_argument("--audit-log", default="/var/log/wpcaregrid-release-retention.log")
    ap.add_argument("--apply", metavar="PLAN_SHA256", help="delete, only if the plan hash matches")
    args = ap.parse_args(argv)
    paths = layout(Path(args.root), Path(args.www))
    lock_fd = None
    jobs_fd = None
    try:
        lock_fd = os.open(paths["state"] / "deploy.lock", os.O_RDWR | os.O_NOFOLLOW)
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused("deployment_lock_busy") from None
        # Also serialise against runtime-jobs close/open/boot transitions.
        jobs_fd = os.open(paths["state"] / "jobs.lock", os.O_RDONLY | os.O_NOFOLLOW)
        try:
            fcntl.flock(jobs_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused("jobs_transition_busy") from None
        result = plan(paths, args.keep)
        print(json.dumps(result, indent=1, sort_keys=True))
        if args.apply is None:
            print("DRY RUN: nothing deleted", file=sys.stderr)
            return 0
        if args.apply != result["plan_sha256"]:
            raise Refused("plan_hash_mismatch")
        audit_fd = os.open(args.audit_log, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        try:
            if not stat.S_ISREG(os.fstat(audit_fd).st_mode):
                raise Refused("audit_log_not_regular")
            summary = apply(paths, result, audit_fd)
            try:
                _audit(audit_fd, {"event": "summary", "kept": len(result["kept"]),
                                  "removed": len(summary["removed"]), "freed_bytes": summary["freed_bytes"],
                                  "plan_sha256": result["plan_sha256"]})
            except OSError:
                summary["audit_incomplete"].append("summary")
        finally:
            os.close(audit_fd)
        print(json.dumps(summary, indent=1, sort_keys=True))
        if summary["audit_incomplete"]:
            print("DELETION DONE, audit trail incomplete (see audit_incomplete)", file=sys.stderr)
            return 3
        return 0
    except (Refused, OSError) as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        return 2
    finally:
        if lock_fd is not None:
            os.close(lock_fd)
        if jobs_fd is not None:
            os.close(jobs_fd)


if __name__ == "__main__":
    raise SystemExit(main())
