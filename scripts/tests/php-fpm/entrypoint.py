#!/usr/bin/env python3
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from policy import ALLOWED_ENV, fpm_environment, has_background_consumer, safe_php_fatal_detail, safe_runtime_critical_detail, validate_environment

from generations import CASES, activate, verify

ROOT = Path("/tmp/current")
TEST_DIR = Path("/opt/php-fpm-test")
FPM_CONFIG = TEST_DIR / "php-fpm.conf"
NGINX_CONFIG = TEST_DIR / "nginx.conf"
def fail(message):
    print(message, file=sys.stderr)
    raise SystemExit(1)

if os.geteuid() != 33:
    fail("FPM harness must run as the dedicated unprivileged www-data uid.")
for case in CASES:
    Path("/tmp/cache-" + case[0]).mkdir()
activate(ROOT, CASES[0])
os.chdir(ROOT)
if (ROOT / ".env").exists():
    fail("An .env file is forbidden in the disposable FPM image.")
if Path("/var/run/docker.sock").exists() or Path("/run/docker.sock").exists():
    fail("Docker socket is visible inside the FPM sandbox.")
if validate_environment(os.environ):
    fail("Disposable FPM environment does not match the fixed safe profile.")

fpm_env = fpm_environment(os.environ)
if set(fpm_env) - ALLOWED_ENV:
    fail("A variable outside the explicit FPM environment allowlist was selected.")

for path in ("/tmp/nginx/client", "/tmp/nginx/fastcgi", "/tmp/nginx/proxy",
             "/tmp/nginx/uwsgi", "/tmp/nginx/scgi", "/app/storage/framework/cache/data",
             "/app/storage/framework/sessions", "/app/storage/framework/views", "/app/storage/logs"):
    Path(path).mkdir(parents=True, exist_ok=True)

def checked(stage, command, env=None, timeout=20, capture=True):
    try:
        return subprocess.run(command, env=env, check=True, timeout=timeout,
                              stdout=subprocess.PIPE if capture else None,
                              stderr=subprocess.PIPE if capture else None, text=True)
    except subprocess.CalledProcessError as error:
        diagnostics = [
            line.strip() for line in (error.stderr or "").splitlines()
            if re.search(r"\b(?:ERROR|ALERT)\b", line, re.IGNORECASE)
        ]
        diagnostic = diagnostics[0][:240] if diagnostics else "no safe error-level diagnostic"
        diagnostic = re.sub(
            r"(?i)(app[_ -]?key|password|secret|token)([^\s:=]*\s*[:=]\s*)[^\s]+",
            r"\1\2[redacted]",
            diagnostic,
        )
        fail(f"Disposable {stage} failed (exit code {error.returncode}): {diagnostic}")
    except subprocess.TimeoutExpired:
        fail(f"Disposable {stage} timed out.")

checked("PHP-FPM configuration validation", ["php-fpm", "-tt", "-y", str(FPM_CONFIG)],
        env=fpm_env, timeout=10)
checked("Nginx configuration validation", ["nginx", "-t", "-c", str(NGINX_CONFIG)],
        env={"PATH": fpm_env["PATH"]}, timeout=10)
checked("Laravel SQLite migration", ["php", "artisan", "migrate", "--force", "--no-interaction"],
        env=fpm_env, timeout=60)

def assert_no_consumers():
    if has_background_consumer():
        fail("A forbidden queue, scheduler, Supervisor, or Connector consumer is running.")

fpm_log = Path("/tmp/php-fpm.log")
nginx_log = Path("/tmp/nginx.log")
fpm_log.touch()
nginx_log.touch()
children = []
clean_shutdown = True
probe_failure = None
probe = {}
try:
    fpm = subprocess.Popen(["php-fpm", "-F", "-y", str(FPM_CONFIG)], env=fpm_env,
                           stdout=fpm_log.open("ab"), stderr=subprocess.STDOUT)
    children.append(fpm)

    # Do not let the gateway generate expected upstream errors while FPM is still starting.
    fpm_socket = Path("/tmp/php-fpm.sock")
    fpm_socket_ready = False
    socket_deadline = time.monotonic() + 15
    while time.monotonic() < socket_deadline:
        if fpm.poll() is not None:
            fail("PHP-FPM exited before its FastCGI socket became ready.")
        if fpm_socket.exists():
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as readiness_probe:
                    readiness_probe.connect(str(fpm_socket))
                    fpm_socket_ready = True
                    break
            except OSError:
                pass
        time.sleep(0.1)
    if not fpm_socket_ready:
        fail("PHP-FPM FastCGI socket did not become ready.")

    nginx = subprocess.Popen(["nginx", "-g", "daemon off;", "-c", str(NGINX_CONFIG)],
                             env={"PATH": fpm_env["PATH"]},
                             stdout=nginx_log.open("ab"), stderr=subprocess.STDOUT)
    children.append(nginx)

    ready = False
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if any(child.poll() is not None for child in children):
            fail("FPM or the local HTTP gateway exited before readiness.")
        try:
            with urllib.request.urlopen("http://127.0.0.1:8080/up", timeout=2) as response:
                ready = response.status == 200
            if ready:
                break
        except (OSError, urllib.error.URLError):
            time.sleep(0.2)
    if not ready:
        fail("The loopback HTTP request did not complete through FastCGI/FPM.")

    try:
        with urllib.request.urlopen("http://127.0.0.1:8080/__ci_fpm_probe", timeout=10) as response:
            probe = json.loads(response.read().decode("utf-8"))
            if response.status != 200:
                fail("The FPM compatibility or isolation probe returned failure.")
    except urllib.error.HTTPError as error:
        try:
            payload = json.loads(error.read(16384).decode("utf-8"))
            failures = payload.get("failures")
            if not isinstance(failures, list) or any(not isinstance(item, str) for item in failures):
                raise ValueError
            probe_failure = f"FPM probe returned HTTP {error.code}; failed checks: {', '.join(failures)[:500]}"
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            probe_failure = f"FPM probe returned HTTP {error.code} with a nonconforming response."
    if probe_failure is None and probe.get("failures"):
        probe_failure = "FPM probe failed checks: " + ", ".join(probe["failures"])

    generations = []
    for index in (0, 1, 0):
        case = CASES[index]
        if generations:
            activate(ROOT, case, fpm.pid)
        with urllib.request.urlopen("http://127.0.0.1:8080/up", timeout=5) as response:
            if response.status != 200:
                fail("Laravel health check failed after activation")
        with urllib.request.urlopen("http://127.0.0.1:8080/generation.php", timeout=5) as response:
            generations.append(verify(json.load(response), case))

    listener_rows = [line.split() for line in checked(
        "TCP listener validation", ["ss", "-H", "-ltn"],
        env={"PATH": fpm_env["PATH"]},
    ).stdout.splitlines() if line.split()]
    if (len(listener_rows) != 1 or len(listener_rows[0]) < 5
            or listener_rows[0][0] != "LISTEN"
            or listener_rows[0][3] != "127.0.0.1:8080"):
        fail("A TCP listener other than the loopback-only HTTP gateway was detected.")
    assert_no_consumers()
finally:
    for child in reversed(children):
        if child.poll() is None:
            try:
                child.send_signal(signal.SIGQUIT)
                child.wait(timeout=8)
            except (subprocess.TimeoutExpired, ProcessLookupError):
                clean_shutdown = False
                child.terminate()
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=2)
        if child.returncode != 0:
            clean_shutdown = False
    if not clean_shutdown:
        fail("FPM or the HTTP gateway required forced shutdown or exited unsuccessfully.")

runtime_log_failure = None
for log_path in (fpm_log, nginx_log):
    output = log_path.read_text(errors="replace")
    for line in output.splitlines():
        category = re.search(r"PHP (?:Warning|Fatal error|Parse error|Deprecated)|\b(?:crit|alert)\b", line, re.IGNORECASE)
        if category:
            exception = re.search(r"Uncaught ([A-Za-z0-9_\\]+)", line)
            runtime_log_failure = category.group(0)
            if category.group(0).lower() in ("crit", "alert"):
                detail = safe_runtime_critical_detail(line)
                if detail:
                    runtime_log_failure = f"critical runtime {detail}"
            if exception:
                runtime_log_failure += " (" + exception.group(1) + ")"
            message = re.search(r"PHP Fatal error: (?:Uncaught [^:]+: )?(.+?)(?: in /app/[^:]+:\d+)?(?:$|, thrown)", line)
            location = re.search(r" in /app/([A-Za-z0-9_./-]+):(\d+)(?:$|, thrown)", line)
            if message:
                detail = safe_php_fatal_detail(message.group(1))
                if detail:
                    runtime_log_failure += ": " + detail
            if location:
                runtime_log_failure += f" at {Path(location.group(1)).name}:{location.group(2)}"
            break
    if runtime_log_failure:
        break
assert_no_consumers()
if runtime_log_failure:
    fail("FPM or Nginx logged a runtime error: " + runtime_log_failure)
if probe_failure:
    fail(probe_failure)
print(json.dumps({
    "generations": generations,
    "php_version": probe["php_version"],
    "sapi": probe["sapi"],
    "worker_uid": probe["worker_uid"],
    "extensions": sorted(probe["extensions"]),
    "opcache_enabled": probe["opcache_enabled"],
    "jobs_rows_after_smoke": probe["jobs_rows_after_smoke"],
    "fpm_fastcgi_http_200": True,
    "tcp_listener_scope": "127.0.0.1:8080 only",
    "background_consumers": "none",
    "egress_checks": {name: result for name, result in probe["checks"].items()
                      if "denied" in name or "witness" in name or "proxy" in name or "dns" in name},
}, sort_keys=True))
