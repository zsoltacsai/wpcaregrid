"""B1a. Only on a fresh, disposable GitHub-hosted Ubuntu runner."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from generations import CASES, RELEASES, activate, verify
from prepare import REPO, pins
from deployment_environment_contract_2_1_41 import _enforced_labels, _label_enforced

STATE = Path("/var/lib/wpcaregrid-deploy/production")
POOL = Path("/etc/php/8.5/fpm-wpcaregrid-production")
SOCKET = "/run/php/wpcaregrid-production-php8.5-fpm.sock"
FPM = "wpcaregrid-php-fpm-production"
CLI = "wpcaregrid-php-cli-production-"
WWW = ["setpriv", "--reuid=www-data", "--regid=www-data", "--init-groups", "--"]
UNIT = "b1-fpm"
AUDIT = Path("/var/log/audit/audit.log")


def run(*args, **kwargs):
    return subprocess.check_output(args, text=True, timeout=60, **kwargs).strip()


def audit_records(offset, profile, pid):
    # auditd receives kernel AVCs directly. The printk ring is rate limited
    # and may not receive any AVCs while an audit listener is present.
    labels = [label.removesuffix(" (enforce)") for label in _enforced_labels(profile)]
    with AUDIT.open("rb") as stream:
        stream.seek(offset)
        for record in stream:
            line = record.decode("utf-8", "replace")
            if (all(field in line for field in ('type=AVC ', 'apparmor="DENIED"', f' pid={pid} '))
                    and any(f' profile="{name}" ' in line for name in labels)):
                yield line


def denied_open(line, path, access):
    # file_put_contents opens with O_CREAT even for the existing sentinel.
    # Require the entire requested mask to be denied, including the write.
    masks = ("w", "wc") if access == "w" else ("r",)
    return (' operation="open" ' in line and f' name="{path}" ' in line
            and any(f' requested_mask="{mask}" ' in line and f' denied_mask="{mask}"' in line
                    for mask in masks))


def check_denials(data, profile, key, offset):
    # Both files are accessible by DAC. Match actual kernel events, including
    # the worker pid, so open_basedir errors and missing files cannot pass.
    if not data["read_denied"] or not data["write_denied"]:
        raise RuntimeError(f"Unconfined access: {data}")
    outside = STATE / ("shared" if profile == FPM else "") / "vendor-generations"
    files = {outside / key / "vendor/autoload.php": "r", Path(data["vendor"]) / "write-control": "w"}
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        for line in audit_records(offset, profile, data["pid"]):
            for path, mask in list(files.items()):
                if denied_open(line, path, mask):
                    del files[path]
        if not files:
            print(profile, data, flush=True)
            return
        time.sleep(0.2)
    events = [line.strip() for line in audit_records(offset, profile, data["pid"]) if key in line]
    raise RuntimeError(f"Missing audit evidence for {profile}: {files}, matching events: {events[-4:]}")


def cli(case, hidden):
    release = RELEASES / case[0]
    for role in ("build", "deploy", "runtime", "phase2b"):
        profile = CLI + role
        command = [*WWW, "aa-exec", "-p", profile, "--", "/usr/bin/php8.5"]
        if role == "build":
            cache = release / "bootstrap/cache"
            shutil.chown(cache, "www-data", "www-data")
            (cache / "packages.php").unlink(missing_ok=True)
            run(*command, "artisan", "package:discover", "--no-interaction", cwd=release,
                env={"PATH": "/usr/bin:/bin", "APP_ENV": "testing", "LOG_CHANNEL": "stderr",
                     "CACHE_STORE": "array", "SESSION_DRIVER": "array", "DB_CONNECTION": "sqlite",
                     "DB_DATABASE": ":memory:", "APP_KEY": "base64:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="})
            if not (cache / "packages.php").stat().st_size:
                raise RuntimeError("Missing discovery manifest")
        offset = AUDIT.stat().st_size
        data = json.loads(run(*command, "public/generation.php", "controls", cwd=release))
        check_denials(verify(data, case, cli=True, hidden=hidden), profile, case[1], offset)


def check_fpm_label(pid):
    if type(pid) is not int or pid <= 1:
        raise RuntimeError(f"Invalid FPM PID: {pid!r}")
    label = Path(f"/proc/{pid}/attr/current").read_text().strip("\0\n ")
    if not _label_enforced(FPM, label):
        raise RuntimeError(f"Unexpected FPM AppArmor label for {pid}: {label!r}")
    print(f"FPM PID {pid}: {label}", flush=True)


def fpm(hidden):
    pointer = RELEASES.parent / "current"
    activate(pointer, CASES[0])
    run("systemd-run", "--unit=" + UNIT, "--collect", "-p", "User=www-data",
        "-p", "Group=www-data", "-p", "AppArmorProfile=" + FPM, "-p", "Type=notify",
        "/usr/sbin/php-fpm8.5", "-F", "-y", POOL / "php-fpm.conf")
    try:
        master = int(run("systemctl", "show", UNIT, "-p", "MainPID", "--value"))
        for step, index in enumerate((0, 1, 0)):
            case = CASES[index]
            if step:
                activate(pointer, case, master)
            check_fpm_label(master)
            offset = AUDIT.stat().st_size
            raw = run("cgi-fcgi", "-bind", "-connect", SOCKET, env={
                "REQUEST_METHOD": "GET", "QUERY_STRING": "controls=1",
                "SCRIPT_FILENAME": str(pointer / "public/generation.php"),
            })
            data = json.loads(raw.split("\n\n", 1)[1])
            check_fpm_label(data["pid"])
            check_denials(verify(data, case, hidden=hidden), FPM, case[1], offset)
    finally:
        run("systemctl", "stop", UNIT)


def main(source):
    if (os.geteuid() != 0 or os.getenv("B1_RUNNER") != "github-hosted"
            or 'VERSION_ID="26.04"' not in Path("/etc/os-release").read_text()
            or any(os.path.lexists(p) for p in (RELEASES.parent, STATE, POOL, SOCKET))):
        raise SystemExit("Requires an unused disposable GitHub-hosted runner")
    pins()
    aa = HERE / "apparmor"
    profiles = [*aa.glob("wpcaregrid-*"), REPO / "deploy/production-runtime/apparmor" / (CLI + "runtime")]
    for path in profiles:
        run("apparmor_parser", "-a", "-K", "-I", aa, path)
        if path.name + " (enforce)" not in Path("/sys/kernel/security/apparmor/profiles").read_text().splitlines():
            raise RuntimeError(f"Profile not enforced: {path.name}")
    shutil.copytree(HERE / "php-fpm/production", POOL)
    run("install", "-d", "-o", "www-data", "-g", "www-data", "/run/php",
        "/var/log/wpcaregrid-production", STATE / "shared/storage/logs",
        STATE / "shared/storage/framework/views", STATE / "shared/storage/framework/cache/data",
        STATE / "shared/storage/framework/sessions")
    shutil.copytree(source, RELEASES, symlinks=True)
    dotted = RELEASES / ".vendor-generations"
    plain = RELEASES / "vendor-generations"
    for parent in (STATE, STATE / "shared"):
        shutil.copytree(dotted, parent / "vendor-generations")
    for hidden in (True, False):
        if not hidden:
            # Exercise the fallback separately. Only the dotted bridge is FORMAT v2.
            dotted.rename(plain)
        for case in CASES:
            sha, key, _ = case
            bridge = RELEASES / sha / "vendor"
            if not hidden:
                for link in bridge.iterdir():
                    if link.is_symlink():
                        link.unlink()
                        link.symlink_to(plain / key / "vendor" / link.name)
                loader = bridge / "autoload.php"
                loader.write_bytes(loader.read_bytes().replace(b"/.vendor-generations/", b"/vendor-generations/"))
            control = (dotted if hidden else plain) / key / "vendor/write-control"
            control.write_text("unchanged")
            shutil.chown(control, "www-data", "www-data")
            run(*WWW, "test", "-w", control)
            for parent in (STATE, STATE / "shared"):
                run(*WWW, "test", "-r", parent / "vendor-generations" / key / "vendor/autoload.php")
            cli(case, hidden)
        fpm(hidden)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
