"""Shared release identities and evidence checks for both isolated lanes."""
import os
import signal
import time
from pathlib import Path

RELEASES = Path("/var/www/wpcaregrid-production/releases")
# Historical inputs stay reproducible after N4 changes the repository lock.
CASES = (
    ("4f70acf9c017d75468756d5c53302a6511069a88",
     "4f8d69703946450a8165c523226fa1227b5baecc571a1cc754c0d029420b48e6", "13.44.1"),
    ("6d915e752026b3963fbc35b0e42425ea1312ebcc",
     "3be0896624a5c6c678678c1e384abbed70bb6778493ef7a77a45f7a332005c47", "13.46.0"),
)


def verify(data, case, *, cli=False, hidden=True):
    sha, key, version = case
    root = RELEASES / (".vendor-generations" if hidden else "vendor-generations") / key / "vendor"
    expected = {"release": str(RELEASES / sha), "vendor": str(root), "version": version,
                "sapi": "cli" if cli else "fpm-fcgi", "uid": 33, "classes": 5, "mixed": False}
    if any(data.get(k) != v for k, v in expected.items()) or (not cli and not data["cached_classes"] == 5):
        raise RuntimeError(f"Unexpected generation evidence: {data} expected {expected}")
    return data


def activate(pointer, case, master=None):
    target = RELEASES / case[0]
    temporary = pointer.with_suffix(".next")
    temporary.symlink_to(target)
    temporary.replace(pointer)
    if master is None:
        return
    # The listening socket survives re-exec. Wait for replacement workers,
    # never retry a wrong-generation response until it happens to pass.
    children = Path(f"/proc/{master}/task/{master}/children")
    old = set(children.read_text().split())
    if not old:
        raise RuntimeError("Missing FPM workers before reload")
    os.kill(master, signal.SIGUSR2)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        new = set(children.read_text().split())
        if new and new.isdisjoint(old):
            return
        time.sleep(0.05)
    raise RuntimeError("FPM workers did not turn over")
