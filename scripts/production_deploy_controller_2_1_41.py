#!/usr/bin/env python3
"""Production release packager and root-console orchestrator (helper 2.1.41).

Successor of ``production_deploy_controller_2_1_17.py`` (unchanged, bound to package
1.0.17); before it, ``production_deploy_controller_2_1_2.py`` (unchanged) and the
PHP 8.5 ``production_deploy_controller_2_1_5.py`` (unchanged). GO-13 splits the 2.1.2
controller by identity; nothing in it uses sudo:

``package <application-SHA> <base-SHA>``
    Runs only as the existing ``deploy`` account (untrusted, transfer-only).
    It builds the release archive from deploy's own source checkout and
    places ``<application-SHA>.tar`` (mode 0600) in the incoming transfer
    directory. It never calls the privileged helper.

``preflight`` and ``release <application-SHA> <artifact-SHA-256>``
    Run only from the Owner-controlled root console (real and effective UID
    0, no sudo/pkexec/doas variables, isolated interpreter). They invoke the
    root-owned 2.1.41 helper *directly* and never run git, npm, a shell or any
    file owned by ``deploy``. The helper independently re-verifies the exact
    latest protected-primary SHA, V3 review admission, the transferred bytes,
    the PHP-FPM confinement observation and the pinned admission record before
    any enabled policy is consumed.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import pwd
import sys
import tarfile
import tempfile
import time
from pathlib import Path


PROFILE = "production"
APPLICATION_DIRECTORY = Path("/var/www/wpcaregrid-production")
PRIMARY_BRANCH = "claude/ecstatic-wozniak-oemyuf"
TRANSFER_USER = "deploy"
SOURCE_CHECKOUT = Path("/var/lib/wpcaregrid-deploy/production/source")
INCOMING_DIRECTORY = Path("/var/lib/wpcaregrid-deploy/production/incoming")
HELPER = Path("/usr/local/libexec/wpcaregrid-deploy/production/2.1.41/wpcaregrid-deploy-production-priv")
HELPER_ARTIFACT_SHA256 = "b2f7558302cf7f801b514a9f7f78374ca85dabcc5fe87aa16e43c4b2ae0e39df"
HELPER_VERSION = "2.1.41"
HELPER_CONTRACT = "wpcaregrid-deployment-profile-v2.2"
# Exact side-by-side confinement binding, as compiled by the helper's schema-3
# environment contract: 1.0.31 security profiles plus the explicit 1.0.30
# service source and the pinned AF_NETLINK seccomp chain. The digest covers both
# packages, every installed file hash, every role binding and the seccomp
# boundary. This controller never loads or edits the package.
CONFINEMENT_SCHEMA = 3
CONFINEMENT_PACKAGE_VERSION = "1.0.31"
CONFINEMENT_SHA256SUMS_SHA256 = "1d4839bf860e5786f9a9a3dc5f4a54868547837695d5e8f1c83a5183ccc3bff3"
CONFINEMENT_PACKAGE_TREE = "399c1f480b6f1bf5320801b2cb30834bc0218406"
CONFINEMENT_SERVICE_SOURCE = {
    "package_version": "1.0.30",
    "package_sha256sums_sha256": "2585b44ff45142f83486e3c7f1c74d12ef69c50a3a7aa4792eee682776aa2371",
    "package_tree": "9ea566b67376f75da68ff389cb258f7c5ff6fc24",
    "files": [
        "/etc/php/8.5/fpm-wpcaregrid-production/php-fpm.conf",
        "/etc/php/8.5/fpm-wpcaregrid-production/pool.d/wpcaregrid-production.conf",
        "/etc/systemd/system/nginx.service.d/90-wpcaregrid-confinement.conf",
        "/etc/systemd/system/wpcaregrid-production-php8.5-fpm.service",
    ],
}
CONFINEMENT_FILE_COUNT = 10
CONFINEMENT_SERVICE_ROLES = ("production", "nginx")
CONFINEMENT_TRANSIENT_ROLES = ("production-deploy-cli", "production-build-cli", "production-phase2b-cli")
CONFINEMENT_BINDING_SHA256 = "a56c38bbc005230a92d7522cd9eb1a7d155b21e9f3f22a083e66749314f0c700"
CONFINEMENT_CONSUMPTION = "PINNED_ADMISSION_CONSUMER"
ADMISSION_MODULE_SHA256 = "c74c20a7ee5650b3bac4cfa695ed34a5966133a67b28d6ec2d2e5845c0aec936"
ADMISSION_PINS_SHA256 = "447841db022916e91f74d46bd4b7a3506be2eeb86a948b491197c60125153181"
ADMISSION_RECORD_PATH = "/etc/wpcaregrid-deploy/production-confinement-admission-1.0.2.json"
ADMISSION_FILE_SHA256 = "f44af3c244a7e83f16c37b143a11c90f355b50f51027ec72065a276a02fc8f58"
ADMISSION_RECORD_SHA256 = "9ad4b965f9e650647d8aef69f8da5ebaed356d517c99f931d4f89588a29010d0"
ADMISSION_EVIDENCE_SHA256 = "232455c28db44b8bc5b00b617f312f9834e9397ee8e1b15ed3bf3d29ece6d6df"
ADMISSION_AUTHORIZATION_SHA256 = "7442a7e4f9f99e76cb1b8b89cd68563ec75aa46f02ae0bbeca2aa3446b957933"
SECCOMP_FILTER_PATH = "/usr/lib/wpcaregrid/seccomp/netlink-deny-x86_64.bpf"
SECCOMP_FILTER_SHA256 = "226723913d4478b42e35c55f7928517eceb8f02cbcdd248e5c4ff03f63d7c78d"
DELEGATION_VARIABLES = frozenset({
    "SUDO_UID", "SUDO_GID", "SUDO_USER", "SUDO_COMMAND", "SUDO_HOME", "PKEXEC_UID", "DOAS_USER",
})
MAX_ARTIFACT_BYTES = 512 * 1024 * 1024
MAX_FILES = 100_000
MAX_UNPACKED_BYTES = 2 * 1024 * 1024 * 1024
DEPLOYMENT_SOURCE_EXCLUDED = ("storage/", "vendor/")
SHA_RE = re.compile(r"[0-9a-f]{40}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
NODE_VERSION_RE = re.compile(r"v22\.\d+\.\d+\Z")
NPM_VERSION_RE = re.compile(r"10\.\d+\.\d+\Z")


class ControllerHold(Exception):
    def __init__(self, code):
        self.code = code


def _verify_built_assets_match_source(asset_files: dict[str, bytes], source_build_files: dict[str, bytes]) -> None:
    """Bind generated frontend bytes to the exact committed public/build tree."""
    if (not source_build_files or "public/build/manifest.json" not in source_build_files
            or set(asset_files) != set(source_build_files)):
        raise ControllerHold("frontend_build_not_bound_to_source_tree")
    for name, raw in asset_files.items():
        if not isinstance(raw, bytes) or hashlib.sha256(raw).digest() != hashlib.sha256(
                source_build_files[name]).digest():
            raise ControllerHold("frontend_build_not_bound_to_source_tree")


def _source_member_in_release(name: str) -> bool:
    """One exclusion policy for both the file manifest and final archive."""
    return (name != ".env" and not name.startswith(DEPLOYMENT_SOURCE_EXCLUDED)
            and not name.startswith("public/build/"))


def _run(argv, *, timeout, maximum=128_000, cwd=None, path="/usr/bin:/bin"):
    try:
        result = subprocess.run(argv, cwd=cwd, env={"PATH": path, "HOME": str(SOURCE_CHECKOUT),
                                                    "LANG": "C", "GIT_TERMINAL_PROMPT": "0"},
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        raise ControllerHold("subprocess_timeout") from None
    except OSError:
        raise ControllerHold("subprocess_unavailable") from None
    if len(result.stdout) > maximum or len(result.stderr) > maximum:
        raise ControllerHold("subprocess_output_invalid")
    if result.returncode != 0:
        raise ControllerHold("subprocess_failed")
    return result.stdout


def _git(args, *, maximum=128_000):
    return _run(["/usr/bin/git", "-C", str(SOURCE_CHECKOUT), *args], timeout=60, maximum=maximum)


def _database_migrations_between(base_sha: str, application_sha: str) -> list[dict[str, str]]:
    """Pin only newly added Laravel migration files; edits/deletions fail closed."""
    if not SHA_RE.fullmatch(base_sha) or not SHA_RE.fullmatch(application_sha):
        raise ControllerHold("migration_release_identity_invalid")
    try:
        raw = _git(["diff", "--name-status", "--no-renames", base_sha, application_sha,
                    "--", "database/migrations"], maximum=256_000)
        lines = raw.decode("utf-8").splitlines()
    except (UnicodeError, ControllerHold):
        raise ControllerHold("migration_diff_unavailable") from None
    result = []
    for line in lines:
        fields = line.split("\t")
        if len(fields) != 2 or fields[0] != "A":
            raise ControllerHold("existing_migration_mutation_rejected")
        name = fields[1]
        if not re.fullmatch(r"database/migrations/[0-9]{4}_[0-9]{2}_[0-9]{2}_[0-9]{6}_[a-z0-9_]+\.php", name):
            raise ControllerHold("migration_path_invalid")
        try:
            raw_migration = _git(["show", f"{application_sha}:{name}"], maximum=4_000_000)
        except ControllerHold:
            raise ControllerHold("migration_source_unavailable") from None
        # The deployment manifest and DB journal use Laravel's migration key
        # (the ledger value), which omits the source filename's `.php` suffix.
        result.append({"name": name.rsplit("/", 1)[1][:-4],
                       "sha256": hashlib.sha256(raw_migration).hexdigest()})
    return sorted(result, key=lambda item: item["name"])


def _verify_transfer_identity():
    """The packager is the untrusted transfer identity; it never runs as root."""
    if os.geteuid() == 0 or os.getuid() == 0:
        raise ControllerHold("unprivileged_controller_required")
    try:
        transfer_uid = pwd.getpwnam(TRANSFER_USER).pw_uid
    except KeyError:
        raise ControllerHold("controller_identity_invalid") from None
    if transfer_uid <= 0 or transfer_uid != os.geteuid() or transfer_uid != os.getuid():
        raise ControllerHold("controller_identity_invalid")


def _verify_transfer_paths():
    """Root-owned data root; deploy-owned 0700 incoming directory and source checkout."""
    for path, final_owner in ((INCOMING_DIRECTORY.parent, 0), (SOURCE_CHECKOUT, os.geteuid())):
        current = Path(path.anchor)
        for component in path.parts[1:]:
            current /= component
            item = os.lstat(current)
            if not stat.S_ISDIR(item.st_mode) or stat.S_ISLNK(item.st_mode):
                raise ControllerHold("deployment_path_component_invalid")
            is_final = current == path
            expected_owner = final_owner if is_final else 0
            if item.st_uid != expected_owner or stat.S_IMODE(item.st_mode) & 0o022:
                raise ControllerHold("deployment_path_component_metadata_invalid")
    info = os.lstat(INCOMING_DIRECTORY)
    if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode) or info.st_uid != os.geteuid() \
            or stat.S_IMODE(info.st_mode) != 0o700:
        raise ControllerHold("incoming_directory_metadata_invalid")
    source = os.lstat(SOURCE_CHECKOUT)
    if not stat.S_ISDIR(source.st_mode) or stat.S_ISLNK(source.st_mode) or source.st_uid != os.geteuid() \
            or stat.S_IMODE(source.st_mode) & 0o022:
        raise ControllerHold("source_checkout_metadata_invalid")
    origin = _git(["remote", "get-url", "origin"], maximum=4096).decode("utf-8").strip()
    if origin != "https://github.com/zsoltacsai/wpcaregrid.git":
        raise ControllerHold("source_remote_identity_invalid")
    if _git(["status", "--porcelain", "--untracked-files=all"], maximum=4096).strip():
        raise ControllerHold("source_checkout_dirty")
    free = shutil.disk_usage(INCOMING_DIRECTORY).free
    if free < MAX_ARTIFACT_BYTES * 2:
        raise ControllerHold("free_space_below_release_floor")


def _require_root_console(environ=None):
    """Production privileged operations come only from the Owner root console."""
    environ = os.environ if environ is None else environ
    if DELEGATION_VARIABLES & set(environ):
        raise ControllerHold("delegated_invocation_refused")
    if os.getuid() != 0 or os.geteuid() != 0:
        raise ControllerHold("root_console_required")
    if sys.flags.isolated != 1:
        raise ControllerHold("isolated_interpreter_required")


def _verify_helper_file():
    cursor = Path("/")
    for component in HELPER.parts[1:]:
        cursor /= component
        try:
            info = os.lstat(cursor)
        except OSError:
            raise ControllerHold("helper_unavailable") from None
        if stat.S_ISLNK(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o022:
            raise ControllerHold("helper_metadata_invalid")
    if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o755:
        raise ControllerHold("helper_metadata_invalid")


def _helper_process(argv):
    """Run the root-owned helper directly (never through sudo) with an empty environment."""
    try:
        result = subprocess.run(argv, cwd="/", env={}, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=28_800 if len(argv) > 1 and argv[1] == "bootstrap-deploy" else 900, check=False)
    except subprocess.TimeoutExpired:
        raise ControllerHold("helper_timeout") from None
    except OSError:
        raise ControllerHold("helper_unavailable") from None
    if len(result.stdout) > 64_000 or len(result.stderr) > 64_000:
        raise ControllerHold("helper_output_invalid")
    if result.returncode not in {0, 3, 4}:
        raise ControllerHold("helper_failed")
    if not result.stdout and result.returncode == 3:
        refusal = result.stderr.decode("utf-8", "replace").strip()
        match = re.fullmatch(r"DEPLOYMENT=HOLD;CODE=([a-z0-9_]{1,80})", refusal)
        return {"result": "HOLD", "reason": match.group(1) if match else "helper_refused",
                "helper_version": HELPER_VERSION, "helper_contract": HELPER_CONTRACT,
                "helper_artifact_sha256": HELPER_ARTIFACT_SHA256}
    return result.stdout


def _helper(operation, *arguments):
    _verify_helper_file()
    raw = _helper_process([str(HELPER), operation, *arguments])
    if isinstance(raw, dict):
        return raw
    try:
        result = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise ControllerHold("helper_response_invalid") from None
    if not isinstance(result, dict) or result.get("helper_version") != HELPER_VERSION \
            or result.get("helper_contract") != HELPER_CONTRACT \
            or result.get("helper_artifact_sha256") != HELPER_ARTIFACT_SHA256:
        raise ControllerHold("helper_contract_mismatch")
    if result.get("result") not in {"PASS", "NO_OP", "HOLD", "FAIL"}:
        raise ControllerHold("helper_response_invalid")
    return result


def _latest_primary_sha():
    refs = _run(["/usr/bin/git", "ls-remote", "origin", f"refs/heads/{PRIMARY_BRANCH}"],
                cwd=SOURCE_CHECKOUT, timeout=15, maximum=4096).decode("ascii").splitlines()
    if len(refs) != 1:
        raise ControllerHold("primary_ref_ambiguous")
    fields = refs[0].split("\t")
    if len(fields) != 2 or fields[1] != f"refs/heads/{PRIMARY_BRANCH}" or not SHA_RE.fullmatch(fields[0]):
        raise ControllerHold("primary_ref_invalid")
    return fields[0]


def _package_release(application_sha: str, base_sha: str, *, test_only: bool = False, bootstrap: bool = False) -> tuple[Path, str]:
    if not SHA_RE.fullmatch(application_sha) or not SHA_RE.fullmatch(base_sha):
        raise ControllerHold("release_identity_invalid")
    nonce = f"{application_sha}-{os.getpid()}-{time.monotonic_ns()}"
    source_tar = INCOMING_DIRECTORY / f".source-{nonce}.tar"
    temporary = INCOMING_DIRECTORY / f".package-{nonce}.tar"
    fd = os.open(source_tar, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=True) as output:
            try:
                subprocess.run(["/usr/bin/git", "-C", str(SOURCE_CHECKOUT), "archive",
                                "--format=tar", application_sha],
                               stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.PIPE,
                               timeout=60, check=True,
                               env={"PATH": "/usr/bin:/bin", "HOME": str(SOURCE_CHECKOUT),
                                    "LANG": "C", "GIT_TERMINAL_PROMPT": "0"})
            except (OSError, subprocess.TimeoutExpired):
                raise ControllerHold("release_archive_failed") from None
            except subprocess.CalledProcessError:
                raise ControllerHold("release_archive_failed")
            output.flush()
            os.fsync(output.fileno())
        if os.path.getsize(source_tar) > MAX_ARTIFACT_BYTES:
            raise ControllerHold("artifact_size_invalid")

        # Compile production assets from the exact source archive in a private
        # disposable build tree. Generated Vite files are included in the
        # immutable release archive and are separately bound to package-lock.
        build_root = Path(tempfile.mkdtemp(prefix="wpcg-production-build-", dir="/tmp"))
        os.chmod(build_root, 0o700)
        source_build_files: dict[str, bytes] = {}
        try:
            with tarfile.open(source_tar, mode="r:") as source:
                for member in source.getmembers():
                    if member.isdir():
                        continue
                    if not member.isfile() or member.name.startswith("/") or ".." in Path(member.name).parts:
                        raise ControllerHold("source_archive_member_invalid")
                    stream = source.extractfile(member)
                    if stream is None:
                        raise ControllerHold("source_archive_member_unreadable")
                    target = build_root / member.name
                    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                    with target.open("xb") as output:
                        shutil.copyfileobj(stream, output, length=1024 * 1024)
                    if member.name.startswith("public/build/"):
                        source_build_files[member.name] = target.read_bytes()
            node = shutil.which("node", path="/usr/local/bin:/usr/bin")
            npm = shutil.which("npm", path="/usr/local/bin:/usr/bin")
            if node is None or npm is None:
                raise ControllerHold("frontend_builder_unavailable")
            builder_path = "/usr/local/bin:/usr/bin:/bin"
            node_version = _run([node, "--version"], cwd=build_root, timeout=5, maximum=4096,
                                path=builder_path).decode("ascii").strip()
            npm_version = _run([npm, "--version"], cwd=build_root, timeout=5, maximum=4096,
                               path=builder_path).decode("ascii").strip()
            if not NODE_VERSION_RE.fullmatch(node_version) or not NPM_VERSION_RE.fullmatch(npm_version):
                raise ControllerHold("frontend_builder_version_unsupported")
            builder_prefix = []
            if os.geteuid() == 0 or os.getuid() == 0:
                # Target-controlled build scripts never run as root.
                raise ControllerHold("frontend_build_requires_unprivileged_identity")
            try:
                npm_cache = ("/opt/wpcg-npm-cache" if test_only else str(build_root / ".npm-cache"))
                subprocess.run([*builder_prefix, npm, "ci", "--no-audit", "--no-fund"], cwd=build_root,
                               env={"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(build_root / ".home"),
                                    "CI": "1", "LANG": "C", "NPM_CONFIG_CACHE": npm_cache,
                                    **({"npm_config_offline": "true"} if test_only else {})},
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=300, check=True)
                subprocess.run([*builder_prefix, npm, "run", "build"], cwd=build_root,
                               env={"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(build_root / ".home"),
                                    "CI": "1", "LANG": "C", "NPM_CONFIG_CACHE": npm_cache,
                                    **({"npm_config_offline": "true"} if test_only else {})},
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=180, check=True)
            except (OSError, subprocess.TimeoutExpired, subprocess.CalledProcessError):
                raise ControllerHold("frontend_build_failed") from None
            build_dir = build_root / "public" / "build"
            if not build_dir.is_dir() or build_dir.is_symlink():
                raise ControllerHold("frontend_build_output_missing")
            asset_files = {}
            for path in sorted(build_dir.rglob("*")):
                if path.is_symlink():
                    raise ControllerHold("frontend_build_symlink_rejected")
                if path.is_dir():
                    continue
                if not path.is_file():
                    raise ControllerHold("frontend_build_file_type_invalid")
                name = path.relative_to(build_root).as_posix()
                if name in asset_files:
                    raise ControllerHold("frontend_build_path_duplicate")
                asset_files[name] = path.read_bytes()
            if "public/build/manifest.json" not in asset_files or not asset_files:
                raise ControllerHold("frontend_build_manifest_missing")
            _verify_built_assets_match_source(asset_files, source_build_files)
            package_lock = (build_root / "package-lock.json").read_bytes()
        except ControllerHold:
            raise
        except (OSError, tarfile.TarError):
            raise ControllerHold("frontend_build_source_invalid") from None
        hashes = {}
        unpacked = 0
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        os.close(fd)
        with tarfile.open(source_tar, mode="r:") as source:
            members = source.getmembers()
            if not members or len(members) > MAX_FILES:
                raise ControllerHold("artifact_file_count_invalid")
            for member in members:
                if member.isdir():
                    continue
                if not member.isfile():
                    raise ControllerHold("artifact_member_type_invalid")
                if not _source_member_in_release(member.name):
                    continue
                if member.name in hashes or member.size < 0:
                    raise ControllerHold("artifact_member_invalid")
                unpacked += member.size
                if unpacked > MAX_UNPACKED_BYTES:
                    raise ControllerHold("artifact_unpacked_size_invalid")
                stream = source.extractfile(member)
                if stream is None:
                    raise ControllerHold("artifact_member_unreadable")
                digest = hashlib.sha256()
                remaining = member.size
                while remaining:
                    chunk = stream.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ControllerHold("artifact_member_unreadable")
                    digest.update(chunk)
                    remaining -= len(chunk)
                hashes[member.name] = digest.hexdigest()
        for name, raw in asset_files.items():
            if name in hashes:
                raise ControllerHold("frontend_build_path_conflict")
            hashes[name] = hashlib.sha256(raw).hexdigest()
            unpacked += len(raw)
            if unpacked > MAX_UNPACKED_BYTES:
                raise ControllerHold("artifact_unpacked_size_invalid")
        frontend_build = {
            "node_version": node_version, "npm_version": npm_version,
            "package_lock_sha256": hashlib.sha256(package_lock).hexdigest(),
            "files_sha256": hashlib.sha256("".join(
                f"{name}\0{digest}\n" for name, digest in sorted(hashes.items())
                if name.startswith("public/build/")).encode()).hexdigest(),
        }
        canonical = "".join(f"{name}\0{digest}\n" for name, digest in sorted(hashes.items())).encode()
        inventory = _bootstrap_inventory(application_sha) if bootstrap else None
        database_migrations = ([{"name": item["name"], "sha256": item["sha256"]} for item in inventory]
                               if bootstrap else _database_migrations_between(base_sha, application_sha))
        manifest = {
            "schema": 1, "profile": PROFILE, "application_sha": application_sha,
            "base_application_sha": base_sha, "php_minimum": "8.4",
            "database_scope": "migrations" if database_migrations else "unchanged",
            "database_migrations": database_migrations,
            "helper_version": HELPER_VERSION, "helper_sha256": HELPER_ARTIFACT_SHA256,
            "helper_contract": HELPER_CONTRACT,
            "frontend_build": frontend_build,
            "files_sha256": hashlib.sha256(canonical).hexdigest(),
        }
        if bootstrap:
            manifest["installation_mode"] = "BOOTSTRAP_EMPTY_V1"
            manifest["migration_inventory_sha256"] = sys.modules[
                "_wpcg_controller_transaction24"].bootstrap_inventory_digest(inventory)
        with tarfile.open(source_tar, mode="r:") as source, tarfile.open(temporary, mode="w:") as target:
            for member in source.getmembers():
                if not member.isfile() or not _source_member_in_release(member.name):
                    continue
                stream = source.extractfile(member)
                if stream is None:
                    raise ControllerHold("artifact_member_unreadable")
                normalized = tarfile.TarInfo(member.name)
                normalized.size = member.size
                normalized.mode = 0o644
                normalized.uid = normalized.gid = 0
                normalized.mtime = 0
                target.addfile(normalized, stream)
            for name, raw in sorted(asset_files.items()):
                info = tarfile.TarInfo(name)
                info.size = len(raw)
                info.mode = 0o644
                info.uid = info.gid = 0
                info.mtime = 0
                target.addfile(info, fileobj=io.BytesIO(raw))
            raw_manifest = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
            info = tarfile.TarInfo("release-manifest.json")
            info.size = len(raw_manifest)
            info.mode = 0o644
            target.addfile(info, fileobj=io.BytesIO(raw_manifest))
        if os.path.getsize(temporary) > MAX_ARTIFACT_BYTES:
            raise ControllerHold("artifact_size_invalid")
        archive = temporary.read_bytes()
        artifact_sha = hashlib.sha256(archive).hexdigest()
        destination = INCOMING_DIRECTORY / f"{application_sha}.tar"
        try:
            os.link(temporary, destination, follow_symlinks=False)
        except FileExistsError:
            existing = destination.lstat()
            if not stat.S_ISREG(existing.st_mode) or existing.st_uid != os.geteuid() \
                    or stat.S_IMODE(existing.st_mode) != 0o600 \
                    or hashlib.sha256(destination.read_bytes()).hexdigest() != artifact_sha:
                raise ControllerHold("incoming_artifact_conflict") from None
        return destination, artifact_sha
    finally:
        if "build_root" in locals():
            shutil.rmtree(build_root, ignore_errors=True)
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
        try:
            source_tar.unlink()
        except FileNotFoundError:
            pass


def package(application_sha: str, base_sha: str, *, bootstrap: bool = False) -> dict[str, object]:
    """Build and transfer one release archive as the untrusted ``deploy`` identity."""
    _verify_transfer_identity()
    _verify_transfer_paths()
    if not SHA_RE.fullmatch(application_sha) or not SHA_RE.fullmatch(base_sha):
        raise ControllerHold("release_identity_invalid")
    latest_sha = _latest_primary_sha()
    if latest_sha != application_sha:
        raise ControllerHold("authorized_release_not_latest_primary")
    _git(["fetch", "--quiet", "--no-tags", "origin", f"{PRIMARY_BRANCH}"])
    local_sha = _git(["rev-parse", f"refs/remotes/origin/{PRIMARY_BRANCH}"]).decode("ascii").strip()
    if local_sha != latest_sha:
        raise ControllerHold("primary_fetch_identity_mismatch")
    archive, artifact_sha = _package_release(latest_sha, base_sha, bootstrap=bootstrap)
    return {"result": "PASS", "reason": "release_archive_transferred", "application_sha": latest_sha,
            "base_application_sha": base_sha, "artifact_sha256": artifact_sha,
            "transfer_path": str(archive), "helper_version": HELPER_VERSION,
            "php_fpm_confinement": {
                "schema": CONFINEMENT_SCHEMA, "package_version": CONFINEMENT_PACKAGE_VERSION,
                "sha256sums_sha256": CONFINEMENT_SHA256SUMS_SHA256,
                "package_tree": CONFINEMENT_PACKAGE_TREE, "files": CONFINEMENT_FILE_COUNT,
                "service_source": dict(CONFINEMENT_SERVICE_SOURCE),
                "services": list(CONFINEMENT_SERVICE_ROLES),
                "transients": list(CONFINEMENT_TRANSIENT_ROLES),
                "binding_sha256": CONFINEMENT_BINDING_SHA256,
                "seccomp": {"mechanism": "seccomp", "arch": "x86_64",
                            "filter_path": SECCOMP_FILTER_PATH,
                            "filter_sha256": SECCOMP_FILTER_SHA256},
                "admission": {"module_sha256": ADMISSION_MODULE_SHA256,
                              "pins_sha256": ADMISSION_PINS_SHA256,
                              "record_path": ADMISSION_RECORD_PATH,
                              "record_file_sha256": ADMISSION_FILE_SHA256,
                              "record_digest": ADMISSION_RECORD_SHA256,
                              "evidence_sha256": ADMISSION_EVIDENCE_SHA256,
                              "authorization_sha256": ADMISSION_AUTHORIZATION_SHA256},
                "consumption": CONFINEMENT_CONSUMPTION}}


def root_preflight() -> dict[str, object]:
    _require_root_console()
    return _helper("preflight")


def release(application_sha: str, artifact_sha256: str) -> dict[str, object]:
    """Owner root console: admit, stage and deploy one exact transferred release."""
    _require_root_console()
    if not SHA_RE.fullmatch(application_sha) or not SHA256_RE.fullmatch(artifact_sha256):
        raise ControllerHold("release_identity_invalid")
    readiness = _helper("preflight")
    if readiness.get("result") != "PASS":
        return {"result": "HOLD", "reason": "helper_preflight_failed",
                "helper_reason": readiness.get("reason")}
    base_sha = readiness.get("application_sha")
    if not isinstance(base_sha, str) or not SHA_RE.fullmatch(base_sha):
        raise ControllerHold("active_release_identity_invalid")
    retry = readiness.get("pending_retry")
    if retry is not None:
        # A retryable no-DDL journal exists: only that exact release may resume. The helper
        # deploy re-restores the pinned backup and refuses on any target drift.
        if (not isinstance(retry, dict) or retry.get("application_sha") != application_sha
                or retry.get("artifact_sha256") != artifact_sha256):
            return {"result": "HOLD", "reason": "retry_pending_for_other_release",
                    "pending_application_sha": retry.get("application_sha") if isinstance(retry, dict) else None}
        authorization = _helper("authorize", application_sha)
        if authorization.get("result") != "PASS" or authorization.get("application_sha") != application_sha:
            return {"result": "HOLD", "reason": "release_not_authorized",
                    "helper_reason": authorization.get("reason"), "application_sha": application_sha}
        return _helper("deploy", application_sha, artifact_sha256)
    if base_sha == application_sha:
        return _helper("deploy", application_sha, artifact_sha256)
    authorization = _helper("authorize", application_sha)
    if authorization.get("result") != "PASS" or authorization.get("application_sha") != application_sha:
        return {"result": "HOLD", "reason": "release_not_authorized",
                "helper_reason": authorization.get("reason"), "application_sha": application_sha}
    staged = _helper("stage", application_sha, artifact_sha256)
    if staged.get("result") != "PASS":
        return staged
    return _helper("deploy", application_sha, artifact_sha256)


def _bootstrap_inventory(application_sha: str) -> list[dict[str, str]]:
    # The same pinned transaction routine defines the plan and verification digest.
    import importlib.util
    spec = importlib.util.spec_from_file_location("_wpcg_controller_transaction24",
        Path(__file__).with_name("deployment_transaction_v2_1_41.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    raw = _git(["ls-tree", "-r", application_sha, "--", "database/migrations"], maximum=256_000)
    tree = {}
    for line in raw.decode("ascii").splitlines():
        metadata, path = line.split("\t", 1)
        mode, kind, blob = metadata.split()
        if kind != "blob" or mode != "100644":
            raise ControllerHold("bootstrap_migration_inventory_invalid")
        tree[path] = blob
    try:
        inventory = module.bootstrap_inventory(tree,
            lambda path, blob: _git(["cat-file", "blob", blob], maximum=4_000_000))
    except module.TransactionRefused as error:
        raise ControllerHold(str(error)) from None
    return inventory


def _bootstrap_migrations(application_sha: str) -> list[dict[str, str]]:
    return [{"name": item["name"], "sha256": item["sha256"]}
            for item in _bootstrap_inventory(application_sha)]


def bootstrap_release(application_sha: str, artifact_sha256: str) -> dict[str, object]:
    _require_root_console()
    staged = _helper("stage", application_sha, artifact_sha256)
    if staged.get("result") != "PASS":
        return staged
    return _helper("bootstrap-deploy", application_sha, artifact_sha256)


def bootstrap_plan(application_sha: str) -> dict[str, object]:
    """Owner root console: inspect first-install readiness without upgrade preflight."""
    _require_root_console()
    if not SHA_RE.fullmatch(application_sha):
        raise ControllerHold("release_identity_invalid")
    return _helper("bootstrap-plan", application_sha)


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        if len(args) == 3 and args[0] == "package" and SHA_RE.fullmatch(args[1]) and SHA_RE.fullmatch(args[2]):
            result = package(args[1], args[2])
        elif len(args) == 2 and args[0] == "bootstrap-package" and SHA_RE.fullmatch(args[1]):
            result = package(args[1], args[1], bootstrap=True)
        elif len(args) == 3 and args[0] == "bootstrap-release" and SHA_RE.fullmatch(args[1]) and SHA256_RE.fullmatch(args[2]):
            result = bootstrap_release(args[1], args[2])
        elif len(args) == 2 and args[0] == "bootstrap-plan" and SHA_RE.fullmatch(args[1]):
            result = bootstrap_plan(args[1])
        elif len(args) == 1 and args[0] == "preflight":
            result = root_preflight()
        elif len(args) == 3 and args[0] == "release" and SHA_RE.fullmatch(args[1]) \
                and SHA256_RE.fullmatch(args[2]):
            result = release(args[1], args[2])
        else:
            result = {"result": "HOLD", "reason": "operation_not_allowed"}
    except ControllerHold as error:
        result = {"result": "HOLD", "reason": error.code}
    except Exception:
        result = {"result": "FAIL", "reason": "controller_internal_error"}
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0 if result.get("result") in {"PASS", "NO_OP"} else 3 if result.get("result") == "HOLD" else 4


if __name__ == "__main__":
    raise SystemExit(main())
