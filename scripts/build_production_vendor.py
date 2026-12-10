#!/usr/bin/env python3
"""Deterministic off-host build of the production shared vendor (runbook: docs/PRODUCTION_VENDOR_REFRESH.md).

Reproduces the 2026-12-03 procedure that produced the live shared vendor:

* only ``composer.json`` and ``composer.lock`` in an empty build directory (no ``app/``, so no
  ``App\\`` class can reach the shared classmap);
* PHP 8.5.x: a single static ELF binary (not a wrapper script) whose SHA-256 the operator pins
  with ``--php-sha256`` and which always runs with ``-n`` (no ini files, no extensions loaded
  from outside the binary); Composer 2.8.4 from a phar whose SHA-256 must equal the pinned
  official digest. Both digests are checked before anything is executed;
* ``composer install --no-dev --no-scripts --no-plugins --prefer-dist --no-autoloader``, then
  separately ``composer dump-autoload --no-dev --optimize --no-scripts --no-plugins`` (the one-shot
  install had a PSR-4 order variance). Never ``--classmap-authoritative`` or ``--apcu``: the
  per-release bridge adds the release's own namespaces with ``setPsr4``;
* normalized tree: dirs 0755, files 0644, no symlinks, hardlinks or special files;
* a deterministic GNU tar (``--sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner
  --format=gnu``) and the helper-format tree digest (``shared_vendor_sha256`` form).

Verified locally on 2026-12-09 with PHP 8.5.13 and the pinned Composer 2.8.4: the ed4159dd lock
reproduces the live tree digest ``a06437fb…`` and the live archive ``b098ed4b…`` exactly.

It refuses to run as root, never contacts the production host and never writes outside
``--out`` and its own temporary build directories. Composer downloads the locked dist archives
over the network; nothing else is fetched.

Usage:
  build_production_vendor.py --composer-json F --composer-lock F --php PHP85 \\
      --php-sha256 HEX --composer-phar composer-2.8.4.phar --out DIR \\
      [--repeat] [--old-archive LIVE_TAR]

Output (in --out): ``wpcg-vendor-<lock sha256 prefix>.tar``, ``generation.json`` and
``build-receipt.json`` with the toolchain, input digests, the generation key ``packages_sha256``,
tree digest, archive SHA-256, counts and the read-only checks (provenance against the lock; with
--old-archive, which must be the live archive ``b098ed4b…`` by SHA-256, the byte-identity
comparison of every common file). Exit 0 only when every check passes.

``generation.json`` is the vendor-generation record in its canonical bytes
(docs/PRODUCTION_VENDOR_GENERATION_FORMAT.md, #595 B0): ``packages_sha256`` (computed from the
lock and equal to the one computed from the built ``installed.json``), ``tree_sha256``,
``archive_sha256``, ``build_lock_sha256`` and ``package_count``. Nothing on the host reads it yet.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import production_vendor_refresh_check as check

COMPOSER_VERSION = "2.8.4"
# Official https://getcomposer.org/download/2.8.4/composer.phar.sha256sum; also the 2026-12-03 build record.
COMPOSER_PHAR_SHA256 = "c4c4e2e1beab0ea04e0bd042a5dbba9feda1fbf5eda0d36203958edd343c0a8a"
PHP_MINOR = "8.5."
# The live shared vendor archive of 2026-12-03 (ed4159dd lock); the only accepted --old-archive.
LIVE_ARCHIVE_SHA256 = "b098ed4b7accfc8aee20b42cca0eba4a84a09c62a54099238c8b1e6313787b00"
INSTALL_ARGS = ("install", "--no-dev", "--no-scripts", "--no-plugins", "--prefer-dist", "--no-autoloader",
                "--no-progress", "--no-interaction")
DUMP_ARGS = ("dump-autoload", "--no-dev", "--optimize", "--no-scripts", "--no-plugins", "--no-interaction")
FORBIDDEN_ARGS = ("--classmap-authoritative", "-a", "--apcu", "--apcu-autoloader")


class BuildFailed(Exception):
    pass


def _require(ok: bool, reason: str) -> None:
    if not ok:
        raise BuildFailed(reason)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _environment(home: Path) -> dict[str, str]:
    """A fixed environment: no inherited Composer, proxy-free auth or PHP ini overrides."""
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(home), "LC_ALL": "C", "TZ": "UTC",
        "COMPOSER_HOME": str(home / "composer-home"), "COMPOSER_CACHE_DIR": str(home / "composer-cache"),
        "COMPOSER_NO_INTERACTION": "1", "COMPOSER_DISABLE_XDEBUG_WARN": "1", "PHP_INI_SCAN_DIR": "",
    }
    for key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "NO_PROXY", "no_proxy", "SSL_CERT_FILE"):
        if key in os.environ:
            env[key] = os.environ[key]
    return env


def _run(argv: list[str], cwd: Path, env: dict[str, str]) -> str:
    _require(not any(arg in FORBIDDEN_ARGS for arg in argv), "forbidden_composer_argument")
    result = subprocess.run(argv, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, check=False)
    if result.returncode != 0:
        sys.stderr.write(result.stdout[-4000:])
        raise BuildFailed(f"command_failed:{' '.join(argv[:3])}")
    return result.stdout


def php_command(php: Path) -> list[str]:
    """Every PHP invocation: the pinned binary without any ini file."""
    return [str(php), "-n", "-d", "memory_limit=-1"]


def verify_toolchain(php: Path, php_sha256: str, phar: Path, env: dict[str, str], cwd: Path) -> dict:
    _require(sha256_file(phar) == COMPOSER_PHAR_SHA256, "composer_phar_sha256_mismatch")
    _require(re.fullmatch(r"[0-9a-f]{64}", php_sha256) is not None, "php_sha256_invalid")
    info = os.lstat(php)
    _require(stat.S_ISREG(info.st_mode), "php_binary_not_regular_file")
    with open(php, "rb") as stream:
        _require(stream.read(4) == b"\x7fELF", "php_binary_not_elf")
    _require(sha256_file(php) == php_sha256, "php_binary_sha256_mismatch")
    php_version = _run(php_command(php) + ["-r", "echo PHP_VERSION;"], cwd, env).strip()
    _require(php_version.startswith(PHP_MINOR), f"php_version_not_8_5:{php_version}")
    composer_version = _run(php_command(php) + [str(phar), "--version", "--no-ansi"], cwd, env)
    _require(re.search(r"\bComposer version " + re.escape(COMPOSER_VERSION) + r"\b", composer_version) is not None,
             "composer_version_not_2_8_4")
    return {"php": str(php), "php_version": php_version, "php_sha256": php_sha256,
            "composer_version": COMPOSER_VERSION, "composer_phar_sha256": COMPOSER_PHAR_SHA256}


def normalize(vendor: Path) -> None:
    """Dirs 0755, files 0644; refuse symlinks, hardlinks and special files."""
    for rel, path in [("", vendor)] + check._walk(vendor):
        info = os.lstat(path)
        if stat.S_ISDIR(info.st_mode):
            os.chmod(path, 0o755)
        elif stat.S_ISREG(info.st_mode):
            _require(info.st_nlink == 1, f"hardlink_in_vendor:{rel}")
            os.chmod(path, 0o644)
        else:
            raise BuildFailed(f"symlink_or_special_in_vendor:{rel}")


TAR_ARGS = ("--sort=name", "--mtime=@0", "--owner=0", "--group=0", "--numeric-owner", "--format=gnu")


def write_tar(vendor: Path, destination: Path, env: dict[str, str]) -> None:
    """Deterministic GNU tar of ``vendor/`` (sorted, mtime 0, numeric root owner), the 2026-12-03 format.

    With the normalized tree this reproduces the live archive byte for byte
    (``b098ed4b…`` from the ed4159dd lock).
    """
    version = _run(["tar", "--version"], vendor.parent, env)
    _require(version.startswith("tar (GNU tar) "), "gnu_tar_required")
    _require(not destination.exists(), "archive_exists")
    _run(["tar", *TAR_ARGS, "-cf", str(destination), "vendor"], vendor.parent, env)


def verify_tar_members(archive: Path) -> dict:
    """Only vendor/ dirs and regular files, relative, no '..', no links; mirrors the host-side check."""
    counts = {"directories": 0, "files": 0}
    with tarfile.open(archive, mode="r:") as tar:
        for member in tar.getmembers():
            parts = member.name.split("/")
            _require(parts[0] == "vendor" and not member.name.startswith("/") and ".." not in parts,
                     f"archive_member_path_invalid:{member.name}")
            _require(member.isdir() or member.isreg(), f"archive_member_type_invalid:{member.name}")
            _require(member.uid == 0 and member.gid == 0 and member.mtime == 0, "archive_member_metadata_invalid")
            counts["directories" if member.isdir() else "files"] += 1
    return counts


def build_once(args, workdir: Path, toolchain_env: dict[str, str], lock_bytes: bytes) -> dict:
    """One build. ``lock_bytes`` is the single read of the lock: it is hashed once (by the caller), written here,
    and the key is computed from it, so the hash and the key can never describe different bytes."""
    build = workdir / "build"
    build.mkdir()
    shutil.copyfile(args.composer_json, build / "composer.json")
    (build / "composer.lock").write_bytes(lock_bytes)
    composer = php_command(args.php) + [str(args.composer_phar)]
    _run(composer + list(INSTALL_ARGS), build, toolchain_env)
    _run(composer + list(DUMP_ARGS), build, toolchain_env)
    _require(hashlib.sha256((build / "composer.lock").read_bytes()).digest() == hashlib.sha256(lock_bytes).digest(),
             "build_lock_changed")
    vendor = build / "vendor"
    normalize(vendor)
    provenance = check.cmd_provenance(build / "composer.lock", vendor, released=False)
    _require(provenance["result"] == "PASS", "provenance_failed:" + json.dumps(provenance, sort_keys=True))
    digest = packages_digest(build / "composer.lock", vendor)
    tree = check.cmd_tree(vendor, require_root=False)
    _require(tree["result"] == "PASS", "tree_failed:" + json.dumps(tree["violations"][:20]))
    archive = workdir / "vendor.tar"
    write_tar(vendor, archive, toolchain_env)
    return {"vendor": vendor, "archive": archive, "archive_sha256": sha256_file(archive),
            "tree": tree, "provenance": provenance, "members": verify_tar_members(archive),
            "packages_sha256": digest}


def packages_digest(lock: Path, vendor: Path) -> str:
    """The generation key, computed from the lock and from the built installed.json; both must agree."""
    locked, _ = check._lock(lock)
    observed = check._package_map(check._installed(vendor).get("packages"))
    digest = check.packages_sha256(locked)
    _require(check.packages_sha256(observed) == digest, "packages_sha256_mismatch")
    return digest


def write_generation_json(out: Path, *, packages_sha256: str, tree_sha256: str, archive_sha256: str,
                          build_lock_sha256: str, package_count: int) -> str:
    """Write ``generation.json`` once (O_EXCL, 0644) in its canonical bytes; returns their SHA-256."""
    raw = check.generation_json_bytes({
        "schema": check.GENERATION_SCHEMA, "packages_sha256": packages_sha256, "tree_sha256": tree_sha256,
        "archive_sha256": archive_sha256, "build_lock_sha256": build_lock_sha256, "package_count": package_count,
    })
    path = out / check.GENERATION_FILE
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
    try:
        os.fchmod(fd, 0o644)
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
    finally:
        os.close(fd)
    return hashlib.sha256(raw).hexdigest()


def _old_vendor(args, scratch: Path) -> Path | None:
    if not args.old_archive:
        return None
    _require(sha256_file(args.old_archive) == LIVE_ARCHIVE_SHA256, "old_archive_not_the_live_archive")
    target = scratch / "old"
    target.mkdir()
    verify_tar_members(args.old_archive)
    with tarfile.open(args.old_archive, mode="r:") as tar:
        tar.extractall(target, filter="data")
    return target / "vendor"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--composer-json", type=Path, required=True)
    parser.add_argument("--composer-lock", type=Path, required=True)
    parser.add_argument("--php", type=Path, required=True, help="PHP 8.5.x static ELF binary (not a wrapper)")
    parser.add_argument("--php-sha256", required=True, help="expected SHA-256 of that binary")
    parser.add_argument("--composer-phar", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="new, empty output directory")
    parser.add_argument("--repeat", action="store_true",
                        help="build a second time under a longer path; digests and archive must match")
    parser.add_argument("--old-archive", type=Path,
                        help="the live vendor archive (SHA-256 b098ed4b…) to compare with")
    args = parser.parse_args(argv)

    try:
        _require(os.geteuid() != 0, "refusing_to_run_as_root")
        args.out.mkdir(mode=0o755)  # must not exist yet
        lock_bytes = check._read_nofollow(args.composer_lock, 16_000_000)
        lock_sha256 = hashlib.sha256(lock_bytes).hexdigest()
        with tempfile.TemporaryDirectory(prefix="wpcg-vendor-") as temp:
            scratch = Path(temp)
            home = scratch / "home"
            home.mkdir()
            env = _environment(home)
            toolchain = verify_toolchain(args.php, args.php_sha256, args.composer_phar, env, scratch)
            first_dir = scratch / "a"
            first_dir.mkdir()
            first = build_once(args, first_dir, env, lock_bytes)
            repeat = None
            if args.repeat:
                second_dir = scratch / ("b" * 64) / "deeper-build-path"
                second_dir.mkdir(parents=True)
                second = build_once(args, second_dir, env, lock_bytes)
                repeat = {"tree_sha256": second["tree"]["tree_sha256"], "archive_sha256": second["archive_sha256"],
                          "packages_sha256": second["packages_sha256"]}
                _require(repeat == {"tree_sha256": first["tree"]["tree_sha256"],
                                    "archive_sha256": first["archive_sha256"],
                                    "packages_sha256": first["packages_sha256"]}, "build_not_reproducible")
            comparison = None
            old_vendor = _old_vendor(args, scratch)
            if old_vendor is not None:
                comparison = check.cmd_compare(old_vendor, first["vendor"])
            name = f"wpcg-vendor-{lock_sha256[:16]}.tar"
            shutil.copyfile(first["archive"], args.out / name)
            os.chmod(args.out / name, 0o644)
            archive_sha256 = sha256_file(args.out / name)
            _require(archive_sha256 == first["archive_sha256"], "archive_copy_mismatch")
            generation_sha256 = write_generation_json(
                args.out, packages_sha256=first["packages_sha256"], tree_sha256=first["tree"]["tree_sha256"],
                archive_sha256=archive_sha256, build_lock_sha256=lock_sha256,
                package_count=first["provenance"]["package_count"])
            receipt = {
                "schema": 1, "kind": "wpcaregrid-production-shared-vendor-build",
                "toolchain": toolchain,
                "inputs": {"composer_json_sha256": sha256_file(args.composer_json), "composer_lock_sha256": lock_sha256},
                "commands": [list(INSTALL_ARGS), list(DUMP_ARGS)],
                "archive": name, "archive_sha256": archive_sha256,
                "packages_sha256": first["packages_sha256"],
                "generation_json": check.GENERATION_FILE, "generation_json_sha256": generation_sha256,
                "tree_sha256": first["tree"]["tree_sha256"], "files": first["tree"]["files"],
                "directories": first["tree"]["directories"], "bytes": first["tree"]["bytes"],
                "archive_members": first["members"], "package_count": first["provenance"]["package_count"],
                "repeat": repeat, "old_vendor_compare": comparison,
            }
        (args.out / "build-receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
        print(json.dumps(receipt, indent=2, sort_keys=True))
        return 0 if comparison is None or comparison["result"] == "PASS" else 1
    except (BuildFailed, check.CheckFailed, OSError, tarfile.TarError) as error:
        print(json.dumps({"result": "FAIL", "reason": str(error)}, sort_keys=True), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
