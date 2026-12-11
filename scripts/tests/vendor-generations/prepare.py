"""Build disposable B1 fixtures outside the checkout, without running Composer as root."""
import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path[:0] = [str(HERE), str(REPO / "scripts")]
from generations import CASES, RELEASES
import production_vendor_refresh_check as checker
from deployment_environment_contract_2_1_41 import CONFINEMENT_PIN


def pins():
    for prefix, root in (("/etc/apparmor.d/", HERE / "apparmor"),
                         ("/etc/php/8.5/fpm-wpcaregrid-production/", HERE / "php-fpm/production")):
        expected = {root / name.removeprefix(prefix): digest
                    for name, digest in CONFINEMENT_PIN.file_sha256.items() if name.startswith(prefix)}
        actual = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*")
                  if p.is_file() and not p.is_symlink()}
        if not expected or actual != expected or any(p.is_symlink() for p in root.rglob("*")):
            raise RuntimeError(f"Fixture inventory or pin mismatch: {root}")


def prepare(out, docker, builds=None):
    pins()
    out.mkdir()
    for i, (sha, key, _) in enumerate(CASES):
        release = out / sha
        release.mkdir()
        for name in "app bootstrap config database lang public resources routes".split():
            shutil.copytree(REPO / name, release / name, ignore=shutil.ignore_patterns("cache") if name == "bootstrap" else None)
        shutil.copyfile(REPO / "artisan", release / "artisan")
        shutil.copyfile(HERE / "generation.php", release / "public/generation.php")
        if docker:
            (release / "storage").symlink_to("/app/storage")
            (release / "bootstrap/cache").symlink_to("/tmp/cache-" + sha)
        else:
            (release / "bootstrap/cache").mkdir()
            (release / "storage").symlink_to("/var/lib/wpcaregrid-deploy/production/shared/storage")
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("composer.json", "composer.lock"):
                raw = subprocess.check_output(["git", "show", f"{sha}:{name}"], cwd=REPO)
                (Path(tmp) / name).write_bytes(raw)
                (release / name).write_bytes(raw)
            lock = release / "composer.lock"
            if checker.cmd_packages_digest(lock)["packages_sha256"] != key:
                raise RuntimeError("Wrong historical lock")
            if builds:
                source = builds[i]
            else:
                for args in (["install", "--prefer-dist", "--no-progress", "--no-autoloader"],
                             ["dump-autoload", "--optimize"]):
                    subprocess.run(["composer", *args, "--no-dev", "--no-plugins", "--no-scripts",
                                    "--no-interaction"], cwd=tmp, check=True)
                source = Path(tmp) / "vendor"
            if checker.cmd_provenance(lock, source, False)["result"] != "PASS":
                raise RuntimeError("Vendor provenance mismatch")
            relative = Path(".vendor-generations") / key / "vendor"
            # Like B4, write fresh files. Preserving the deterministic tar's
            # mtime=0 prevents OPcache from caching the extracted scripts.
            shutil.copytree(source, out / relative, copy_function=shutil.copy)
        bridge = release / "vendor"
        bridge.mkdir()
        (bridge / "autoload.php").write_bytes(checker.bridge_v2_bytes(key))
        for item in (out / relative).iterdir():
            if item.name != "autoload.php":
                (bridge / item.name).symlink_to(RELEASES / relative / item.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--docker", action="store_true")
    args = parser.parse_args()
    prepare(args.out, args.docker)
