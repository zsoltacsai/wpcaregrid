#!/usr/bin/env python3
"""Read-only checks for a production shared-vendor refresh (runbook: docs/PRODUCTION_VENDOR_REFRESH.md).

This tool never writes, never runs Composer or PHP, never follows symlinks and
never needs network access. It mirrors the vendor checks of production helper
2.1.41 (scripts/deployment_backend_v2_1_41.py: ``_verify_shared_vendor_for_lock``,
``_verify_vendor_bridge``, ``_verify_shared_root_classmap_absent`` and the
``_bootstrap_shared_inputs`` tree digest), so a candidate vendor tree can be
judged off-host before an Owner root step, and the live tree can be inspected
on-host (as root, read-only) after it. The helper stays the authority; this
tool only predicts its verdict.

Subcommands (all print one JSON document and exit 0 = PASS, 1 = FAIL, 2 = usage):

  lock-diff OLD_LOCK NEW_LOCK
      Additivity of composer.lock "packages": no removed or changed
      (name, version, reference); lists the added packages and the new
      top-level vendor names.

  provenance LOCK VENDOR_DIR [--released]
      Default: the exact rule for the release being installed (installed.json
      dev=false, package map == lock map). --released: the 2.1.41 rule for an
      already released release (every locked package present with the same
      version and reference; extras only non-dev). Both: no root-namespace
      classmap shadow and no authoritative classmap (it would disable the
      per-release PSR-4 bridge).

  tree VENDOR_DIR [--require-root]
      Helper-format inventory digest (``shared_vendor_sha256`` form): dirs 0755,
      files 0644 single-link, no symlink or special file; with --require-root
      also uid 0 / gid 0.

  compare OLD_VENDOR NEW_VENDOR
      Every old file must exist in the new tree. Outside vendor/composer/ and
      the root autoload.php the bytes must be identical; inside, only the
      Composer-generated autoload/installed files may change, and
      ClassLoader.php / InstalledVersions.php must stay identical.

  bridge RELEASE_DIR VENDOR_DIR [--released]
      Predicts ``_verify_vendor_bridge`` for an existing release against a
      (candidate) shared vendor at VENDOR_DIR. Default: every top-level shared
      name must be linked. --released: names that belong only to packages
      outside RELEASE_DIR/composer.lock may be missing. Extra or foreign links
      always fail. Read-only; it never creates or repairs a bridge.

  dist-vs-source PACKAGE_DIR SOURCE_EXPORT_DIR
      Compares an installed package directory with an independent export of
      the locked upstream commit (``git archive <reference>``, honoring
      export-ignore). The lock has no dist shasum for GitHub zipballs, so this
      is the content check of new packages.

Vendor generations (format: docs/PRODUCTION_VENDOR_GENERATION_FORMAT.md, #595 B0).
Nothing reads these yet on the host: helper 2.1.41 knows only the shared vendor.

  packages-digest LOCK
      The generation key ``packages_sha256`` of a composer.lock: SHA-256 of the
      canonical JSON ``{name: [version, reference]}`` of its "packages" (the
      helper's package-map rule; packages-dev and content-hash do not count).

  generation GENERATION_DIR LOCK [--installed]
      GENERATION_DIR holds ``generation.json`` and ``vendor/``. Checks that the
      file is in the canonical format and that it, the tree and the lock agree:
      lock SHA-256 = build_lock_sha256, lock and installed.json package digests
      = packages_sha256, package_count, tree digest = tree_sha256, a clean tree,
      dev=false with no dev package names, the exact provenance rule.
      --installed: the on-host layout as well (root:root, directory 0755,
      exactly ``generation.json`` and ``vendor``, directory name = digest).

  bridge-v2 PACKAGES_SHA256 [--raw]
      The exact bytes of the per-release v2 bridge ``vendor/autoload.php`` for
      that generation (JSON with the text and its SHA-256; --raw: only the
      bytes on stdout). It prints, it never writes a file.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

NAME_RE = re.compile(r"[a-z0-9_.-]+/[a-z0-9_.-]+")
VERSION_RE = re.compile(r"[A-Za-z0-9.+~-]{1,128}")
REF_RE = re.compile(r"[A-Za-z0-9._/-]{1,256}")
# The helper's _ROOT_AUTOLOAD_PREFIXES: the release's own namespaces the bridge re-binds.
ROOT_AUTOLOAD_PREFIXES = (
    ("App\\", "app"),
    ("Database\\Factories\\", "database/factories"),
    ("Database\\Seeders\\", "database/seeders"),
)
ROOT_PREFIXES = tuple(prefix for prefix, _rel in ROOT_AUTOLOAD_PREFIXES)
BRIDGE_NAME = "autoload.php"
REQUIRED_TOP_LEVEL = frozenset({"composer", "bin"})
MAX_FILES = 100_000
MAX_BYTES = 2 * 1024 * 1024 * 1024
# Composer-generated files that may differ between two vendor trees built from different locks.
COMPOSER_GENERATED = frozenset({
    "autoload.php", "composer/autoload_classmap.php", "composer/autoload_files.php",
    "composer/autoload_namespaces.php", "composer/autoload_psr4.php", "composer/autoload_real.php",
    "composer/autoload_static.php", "composer/installed.json", "composer/installed.php",
    "composer/platform_check.php",
})
COMPOSER_RUNTIME_IDENTICAL = ("composer/ClassLoader.php", "composer/InstalledVersions.php")
MAX_PACKAGES = 512

# Vendor generations (docs/PRODUCTION_VENDOR_GENERATION_FORMAT.md). D1: a direct child of the
# production release_root; the name is not 40 hex, so the helper never takes it for a release.
GENERATIONS_ROOT = "/var/www/wpcaregrid-production/releases/.vendor-generations"
DIGEST_RE = re.compile(r"[0-9a-f]{64}")
GENERATION_FILE = "generation.json"
GENERATION_SCHEMA = 1
GENERATION_DIGEST_KEYS = ("packages_sha256", "tree_sha256", "archive_sha256", "build_lock_sha256")
GENERATION_KEYS = frozenset({"schema", "package_count", *GENERATION_DIGEST_KEYS})
GENERATION_MAX_BYTES = 4096
GENERATION_ENTRIES = frozenset({GENERATION_FILE, "vendor"})


class CheckFailed(Exception):
    pass


def _require(ok: bool, reason: str) -> None:
    if not ok:
        raise CheckFailed(reason)


def _json_hash(value) -> str:
    # Same canonical form as the helper's _bootstrap_json_hash.
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _read_nofollow(path: Path, limit: int = MAX_BYTES) -> bytes:
    info = os.lstat(path)
    _require(stat.S_ISREG(info.st_mode), f"not_regular_file:{path}")
    _require(info.st_size <= limit, f"file_too_large:{path}")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0))
    try:
        opened = os.fstat(fd)
        _require(opened.st_ino == info.st_ino and opened.st_dev == info.st_dev, f"file_changed:{path}")
        chunks, total = [], 0
        while True:
            chunk = os.read(fd, 1 << 20)
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            _require(total <= limit, f"file_too_large:{path}")
        return b"".join(chunks)
    finally:
        os.close(fd)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(_read_nofollow(path)).hexdigest()


def _load_json(path: Path) -> object:
    try:
        return json.loads(_read_nofollow(path, 16_000_000).decode("utf-8"))
    except (UnicodeError, ValueError):
        raise CheckFailed(f"json_invalid:{path}") from None


def _walk(root: Path):
    """(relative posix path, absolute path) for every entry below root, sorted; never follows links."""
    found = []
    for directory, dirnames, filenames in os.walk(root, followlinks=False):
        base = Path(directory)
        for name in dirnames + filenames:
            path = base / name
            found.append((path.relative_to(root).as_posix(), path))
            _require(len(found) <= MAX_FILES, "vendor_unbounded")
    return sorted(found)


def _package_map(packages: object) -> dict[str, tuple[str, str]]:
    # Mirrors package_map() in the helper's _verify_shared_vendor_for_lock.
    _require(isinstance(packages, list), "composer_provenance_invalid")
    result: dict[str, tuple[str, str]] = {}
    for package in packages:
        _require(isinstance(package, dict), "composer_provenance_invalid")
        name, version = package.get("name"), package.get("version")
        _require(isinstance(name, str) and NAME_RE.fullmatch(name) is not None
                 and isinstance(version, str) and VERSION_RE.fullmatch(version) is not None,
                 "composer_provenance_invalid")
        dist, source = package.get("dist"), package.get("source")
        reference = ((dist.get("reference") if isinstance(dist, dict) else None)
                     or (source.get("reference") if isinstance(source, dict) else None))
        _require(isinstance(reference, str) and REF_RE.fullmatch(reference) is not None,
                 "composer_provenance_invalid")
        _require(name not in result, "composer_provenance_duplicate_package")
        result[name] = (version, reference)
    return result


def _lock(lock_path: Path) -> tuple[dict[str, tuple[str, str]], dict[str, tuple[str, str]]]:
    lock = _load_json(lock_path)
    _require(isinstance(lock, dict) and isinstance(lock.get("packages-dev"), list), "composer_provenance_invalid")
    return _package_map(lock.get("packages")), _package_map(lock.get("packages-dev"))


def _installed(vendor: Path) -> dict:
    installed = _load_json(vendor / "composer" / "installed.json")
    _require(isinstance(installed, dict) and installed.get("dev") is False, "installed_dev_not_false")
    return installed


def _optional_bridge_names(locked: dict, observed: dict) -> set[str]:
    extra = set(observed) - set(locked)
    locked_top = {name.split("/", 1)[0] for name in locked}
    return ({name.split("/", 1)[0] for name in extra} - locked_top) - REQUIRED_TOP_LEVEL - {BRIDGE_NAME}


def cmd_lock_diff(old_lock: Path, new_lock: Path) -> dict:
    old, _ = _lock(old_lock)
    new, _ = _lock(new_lock)
    removed = sorted(set(old) - set(new))
    changed = sorted(name for name in set(old) & set(new) if old[name] != new[name])
    added = sorted(set(new) - set(old))
    old_top = {name.split("/", 1)[0] for name in old}
    new_top = sorted({name.split("/", 1)[0] for name in added} - old_top)
    return {
        "result": "PASS" if not removed and not changed else "FAIL",
        "check": "lock-diff", "old_count": len(old), "new_count": len(new),
        "removed": removed, "changed": changed,
        "added": [{"name": n, "version": new[n][0], "reference": new[n][1]} for n in added],
        "new_top_level_vendor_names": new_top,
    }


def cmd_provenance(lock_path: Path, vendor: Path, released: bool) -> dict:
    installed = _installed(vendor)
    locked, locked_dev = _lock(lock_path)
    observed = _package_map(installed.get("packages"))
    _require(len(locked) <= MAX_PACKAGES and len(observed) <= MAX_PACKAGES, "lock_too_large")
    missing = sorted(set(locked) - set(observed))
    extra = sorted(set(observed) - set(locked))
    different = sorted(n for n in set(locked) & set(observed) if locked[n] != observed[n])
    dev_names = installed.get("dev-package-names")
    dev_extra: list[str] = []
    if released:
        _require(isinstance(dev_names, list) and all(isinstance(n, str) for n in dev_names),
                 "composer_provenance_invalid")
        dev_extra = sorted(set(extra) & (set(dev_names) | set(locked_dev)))
    classmap = _read_nofollow(vendor / "composer" / "autoload_classmap.php", 16_000_000)
    shadow = [p for p in ROOT_PREFIXES if ("'" + p.replace("\\", "\\\\")).encode("ascii") in classmap]
    real = _read_nofollow(vendor / "composer" / "autoload_real.php", 1_000_000)
    authoritative = b"setClassMapAuthoritative(true)" in real or b"setApcuPrefix(" in real
    lock_ok = (not missing and not different and not dev_extra) if released else not (missing or extra or different)
    ok = lock_ok and not shadow and not authoritative
    return {"result": "PASS" if ok else "FAIL", "check": "provenance",
            "rule": "released" if released else "exact", "package_count": len(observed),
            "missing_in_vendor": missing, "extra_in_vendor": extra, "different": different,
            "dev_extra": dev_extra, "root_classmap_shadow": shadow,
            "classmap_authoritative_or_apcu": authoritative}


def cmd_tree(vendor: Path, require_root: bool) -> dict:
    top = os.lstat(vendor)
    _require(stat.S_ISDIR(top.st_mode) and stat.S_IMODE(top.st_mode) == 0o755, "vendor_root_metadata_invalid")
    if require_root:
        _require(top.st_uid == 0 and top.st_gid == 0, "vendor_root_metadata_invalid")
    entries: dict[str, str] = {}
    violations: list[str] = []
    files = dirs = total = 0
    for name, path in _walk(vendor):
        info = os.lstat(path)
        total += info.st_size
        _require(total <= MAX_BYTES, "vendor_unbounded")
        if require_root and (info.st_uid != 0 or info.st_gid != 0):
            violations.append(f"owner:{name}")
        if stat.S_ISDIR(info.st_mode):
            if stat.S_IMODE(info.st_mode) != 0o755:
                violations.append(f"dir_mode:{name}")
            entries[name + "/"] = "directory"
            dirs += 1
        elif stat.S_ISREG(info.st_mode):
            if stat.S_IMODE(info.st_mode) != 0o644 or info.st_nlink != 1:
                violations.append(f"file_mode_or_link:{name}")
            entries[name] = _sha256_file(path)
            files += 1
        else:
            violations.append(f"symlink_or_special:{name}")
    _require(stat.S_ISREG(os.lstat(vendor / "autoload.php").st_mode), "shared_vendor_incomplete")
    return {"result": "PASS" if not violations else "FAIL", "check": "tree",
            "tree_sha256": _json_hash(entries), "files": files, "directories": dirs,
            "bytes": total, "violations": violations[:200], "violation_count": len(violations)}


def _file_index(root: Path) -> dict[str, Path]:
    index = {}
    for rel, path in _walk(root):
        info = os.lstat(path)
        if not stat.S_ISDIR(info.st_mode):
            index[rel] = path
    return index


def cmd_compare(old: Path, new: Path) -> dict:
    old_index, new_index = _file_index(old), _file_index(new)
    missing, changed_pkg, changed_generated, changed_other_composer = [], [], [], []
    for rel, path in sorted(old_index.items()):
        other = new_index.get(rel)
        if other is None:
            missing.append(rel)
            continue
        if _sha256_file(path) != _sha256_file(other):
            if rel in COMPOSER_GENERATED:
                changed_generated.append(rel)
            elif rel.startswith("composer/"):
                changed_other_composer.append(rel)
            else:
                changed_pkg.append(rel)
    added = sorted(set(new_index) - set(old_index))
    added_by_package: dict[str, int] = {}
    for rel in added:
        key = "/".join(rel.split("/")[:2])
        added_by_package[key] = added_by_package.get(key, 0) + 1
    runtime_identical = all(rel in old_index and rel in new_index and rel not in changed_other_composer
                            for rel in COMPOSER_RUNTIME_IDENTICAL)
    ok = not missing and not changed_pkg and not changed_other_composer and runtime_identical
    return {"result": "PASS" if ok else "FAIL", "check": "compare",
            "old_files": len(old_index), "new_files": len(new_index),
            "common_files_identical": len(old_index) - len(missing) - len(changed_pkg)
            - len(changed_generated) - len(changed_other_composer),
            "missing_from_new": missing[:200], "changed_package_files": changed_pkg[:200],
            "changed_generated_composer_files": changed_generated,
            "changed_other_composer_files": changed_other_composer,
            "composer_runtime_identical": runtime_identical,
            "added_files": len(added), "added_by_package_dir": added_by_package}


def cmd_bridge(release: Path, vendor: Path, released: bool) -> dict:
    bridge = release / "vendor"
    info = os.lstat(bridge)
    _require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode), "release_vendor_bridge_invalid")
    shared = {entry.name for entry in os.scandir(vendor)}
    present = {}
    for entry in os.scandir(bridge):
        present[entry.name] = os.readlink(entry.path) if entry.is_symlink() else None
    optional: set[str] = set()
    if released:
        locked, _ = _lock(release / "composer.lock")
        optional = _optional_bridge_names(locked, _package_map(_installed(vendor).get("packages")))
    missing = sorted(shared - set(present))
    extra = sorted(set(present) - shared)
    wrong = sorted(n for n, t in present.items()
                   if n != BRIDGE_NAME and n in shared and t != str(vendor / n))
    not_a_link = sorted(n for n, t in present.items() if n != BRIDGE_NAME and t is None)
    ok = not (set(missing) - optional) and not extra and not wrong and not not_a_link
    return {"result": "PASS" if ok else "FAIL", "check": "bridge",
            "rule": "released" if released else "exact",
            "missing_bridge_entries": missing, "allowed_missing": sorted(optional & set(missing)),
            "extra_bridge_entries": extra, "foreign_link_targets": wrong, "not_a_link": not_a_link,
            "note": "link targets are compared with VENDOR_DIR; the helper compares them with the "
                    "bound shared vendor path"}


def cmd_dist_vs_source(package_dir: Path, source_dir: Path) -> dict:
    installed, upstream = _file_index(package_dir), _file_index(source_dir)
    only_installed = sorted(set(installed) - set(upstream))
    only_upstream = sorted(set(upstream) - set(installed))
    differ = sorted(r for r in set(installed) & set(upstream)
                    if _sha256_file(installed[r]) != _sha256_file(upstream[r]))
    ok = not only_installed and not only_upstream and not differ
    return {"result": "PASS" if ok else "FAIL", "check": "dist-vs-source",
            "files": len(installed), "only_installed": only_installed[:100],
            "only_upstream": only_upstream[:100], "differ": differ[:100]}


def packages_sha256(package_map: dict[str, tuple[str, str]]) -> str:
    """The generation key: canonical JSON ``{name: [version, reference]}`` (sorted keys, no spaces)."""
    _require(0 < len(package_map) <= MAX_PACKAGES, "package_count_invalid")
    return _json_hash({name: [version, reference] for name, (version, reference) in package_map.items()})


def _digest(value: object, reason: str) -> str:
    _require(isinstance(value, str) and DIGEST_RE.fullmatch(value) is not None, reason)
    return value


def generation_json_bytes(document: dict) -> bytes:
    """The one canonical byte form of generation.json; refuses anything outside the format."""
    _require(isinstance(document, dict) and set(document) == GENERATION_KEYS, "generation_json_keys_invalid")
    _require(type(document["schema"]) is int and document["schema"] == GENERATION_SCHEMA,
             "generation_json_schema_invalid")
    count = document["package_count"]
    _require(type(count) is int and 0 < count <= MAX_PACKAGES, "generation_json_package_count_invalid")
    for key in GENERATION_DIGEST_KEYS:
        _digest(document[key], f"generation_json_{key}_invalid")
    raw = (json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("ascii")
    _require(len(raw) <= GENERATION_MAX_BYTES, "generation_json_too_large")
    return raw


def parse_generation_json(raw: bytes) -> dict:
    """Strict: at most 4 KiB, UTF-8, no duplicate keys or NaN, exact keys, and the canonical bytes."""
    _require(len(raw) <= GENERATION_MAX_BYTES, "generation_json_too_large")

    def pairs(items):
        keys = [key for key, _value in items]
        _require(len(keys) == len(set(keys)), "generation_json_duplicate_key")
        return dict(items)

    def constant(_name):
        raise CheckFailed("generation_json_invalid")

    try:
        document = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
    except (UnicodeError, ValueError):
        raise CheckFailed("generation_json_invalid") from None
    _require(generation_json_bytes(document) == raw, "generation_json_not_canonical")
    return document


def _php_single_quoted(value: str) -> str:
    # The helper's _php_single_quoted.
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def generation_autoload_path(digest: str) -> str:
    return f"{GENERATIONS_ROOT}/{_digest(digest, 'generation_digest_invalid')}/vendor/{BRIDGE_NAME}"


def bridge_v2_bytes(digest: str) -> bytes:
    """The exact v2 bridge bytes for one generation (same layout as the helper's v1 bridge)."""
    lines = [
        "<?php",
        "// WP CareGrid per-release Composer root-namespace bridge (helper 2.1.42, vendor generation).",
        f"// Generation {_digest(digest, 'generation_digest_invalid')}; generation bytes are never modified.",
        "$loader = require " + _php_single_quoted(generation_autoload_path(digest)) + ";",
        "$base = dirname(__DIR__);",
    ]
    for prefix, rel in ROOT_AUTOLOAD_PREFIXES:
        lines.append("$loader->setPsr4(" + _php_single_quoted(prefix)
                     + ", [$base . " + _php_single_quoted("/" + rel) + "]);")
    lines.extend(["return $loader;", ""])
    return "\n".join(lines).encode("utf-8")


_PLACEHOLDER = "0" * 64
BRIDGE_V2_RE = re.compile(
    re.escape(bridge_v2_bytes(_PLACEHOLDER)).replace(_PLACEHOLDER.encode(), rb"(?P<digest>[0-9a-f]{64})", 1)
    .replace(_PLACEHOLDER.encode(), rb"(?P=digest)"), re.DOTALL)


def bridge_v2_digest(raw: bytes) -> str | None:
    """The generation a v2 bridge names, or None: strict match, then byte-exact regeneration."""
    match = BRIDGE_V2_RE.fullmatch(raw)
    if match is None:
        return None
    digest = match.group("digest").decode("ascii")
    return digest if bridge_v2_bytes(digest) == raw else None


def cmd_packages_digest(lock_path: Path) -> dict:
    locked, _ = _lock(lock_path)
    digest = packages_sha256(locked)
    return {"result": "PASS", "check": "packages-digest", "packages_sha256": digest,
            "package_count": len(locked), "lock_sha256": _sha256_file(lock_path),
            "generation_dir": f"{GENERATIONS_ROOT}/{digest}"}


def cmd_bridge_v2(digest: str) -> dict:
    raw = bridge_v2_bytes(digest)
    return {"result": "PASS", "check": "bridge-v2", "packages_sha256": digest,
            "require": generation_autoload_path(digest), "bridge_sha256": hashlib.sha256(raw).hexdigest(),
            "bridge_bytes": len(raw), "bridge_php": raw.decode("utf-8"),
            "links": f"every top-level name of {GENERATIONS_ROOT}/{digest}/vendor except {BRIDGE_NAME}, "
                     "each once, as an absolute symlink to that entry"}


def cmd_generation(generation_dir: Path, lock_path: Path, installed_layout: bool) -> dict:
    top = os.lstat(generation_dir)
    _require(stat.S_ISDIR(top.st_mode), "generation_dir_invalid")
    document_path = generation_dir / GENERATION_FILE
    info = os.lstat(document_path)
    _require(stat.S_ISREG(info.st_mode), "generation_json_not_regular_file")
    document = parse_generation_json(_read_nofollow(document_path, GENERATION_MAX_BYTES))
    digest = document["packages_sha256"]
    vendor = generation_dir / "vendor"
    installed = _installed(vendor)
    observed = _package_map(installed.get("packages"))
    locked, _ = _lock(lock_path)
    tree = cmd_tree(vendor, require_root=installed_layout)
    provenance = cmd_provenance(lock_path, vendor, released=False)
    checks = {
        "generation_json_mode": stat.S_IMODE(info.st_mode) == 0o644 and info.st_nlink == 1,
        "lock_sha256_matches": _sha256_file(lock_path) == document["build_lock_sha256"],
        "lock_packages_sha256_matches": packages_sha256(locked) == digest,
        "installed_packages_sha256_matches": packages_sha256(observed) == digest,
        "package_count_matches": len(observed) == document["package_count"],
        "dev_package_names_empty": installed.get("dev-package-names") == [],
        "tree_clean": tree["result"] == "PASS",
        "tree_sha256_matches": tree["tree_sha256"] == document["tree_sha256"],
        "provenance_exact": provenance["result"] == "PASS",
    }
    if installed_layout:
        entries = {entry.name for entry in os.scandir(generation_dir)}
        checks.update({
            "directory_metadata": (stat.S_IMODE(top.st_mode) == 0o755 and top.st_uid == 0 and top.st_gid == 0),
            "generation_json_owner": info.st_uid == 0 and info.st_gid == 0,
            "directory_name_matches": generation_dir.name == digest,
            "directory_inventory_exact": entries == GENERATION_ENTRIES,
        })
    failed = sorted(name for name, ok in checks.items() if not ok)
    return {"result": "PASS" if not failed else "FAIL", "check": "generation",
            "layout": "installed" if installed_layout else "build", "packages_sha256": digest,
            "tree_sha256": tree["tree_sha256"], "package_count": len(observed),
            "checks": checks, "failed": failed,
            "tree_violations": tree["violations"], "provenance": {
                key: provenance[key] for key in ("missing_in_vendor", "extra_in_vendor", "different",
                                                 "root_classmap_shadow", "classmap_authoritative_or_apcu")},
            "production_path": str(generation_dir) == f"{GENERATIONS_ROOT}/{digest}"}


def run(argv: list[str]) -> dict | None:
    if not argv:
        return None
    command, args = argv[0], argv[1:]
    flag = args[-1] if args and args[-1].startswith("--") else None
    positional = args[:-1] if flag else args
    try:
        if command == "lock-diff" and len(args) == 2 and flag is None:
            return cmd_lock_diff(Path(args[0]), Path(args[1]))
        if command == "provenance" and len(positional) == 2 and flag in (None, "--released"):
            return cmd_provenance(Path(positional[0]), Path(positional[1]), released=flag == "--released")
        if command == "tree" and len(positional) == 1 and flag in (None, "--require-root"):
            return cmd_tree(Path(positional[0]), require_root=flag == "--require-root")
        if command == "compare" and len(args) == 2 and flag is None:
            return cmd_compare(Path(args[0]), Path(args[1]))
        if command == "bridge" and len(positional) == 2 and flag in (None, "--released"):
            return cmd_bridge(Path(positional[0]), Path(positional[1]), released=flag == "--released")
        if command == "dist-vs-source" and len(args) == 2 and flag is None:
            return cmd_dist_vs_source(Path(args[0]), Path(args[1]))
        if command == "packages-digest" and len(args) == 1 and flag is None:
            return cmd_packages_digest(Path(args[0]))
        if command == "generation" and len(positional) == 2 and flag in (None, "--installed"):
            return cmd_generation(Path(positional[0]), Path(positional[1]), installed_layout=flag == "--installed")
        if command == "bridge-v2" and len(positional) == 1 and flag in (None, "--raw"):
            return cmd_bridge_v2(positional[0])
    except (CheckFailed, OSError) as error:
        return {"result": "FAIL", "check": command, "reason": str(error)}
    return None


def main(argv: list[str]) -> int:
    result = run(argv)
    if result is None:
        print(__doc__, file=sys.stderr)
        return 2
    if argv[0] == "bridge-v2" and argv[-1] == "--raw" and result.get("result") == "PASS":
        sys.stdout.buffer.write(bridge_v2_bytes(result["packages_sha256"]))
        sys.stdout.buffer.flush()
        return 0
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("result") == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
