#!/usr/bin/env python3
"""Exclusive, fixed-banner listeners for the two exact inactive FPM endpoints.

Never starts PHP, reads a request, unlinks a collision, or touches a DB socket.
The runner creates a unique transient root unit and owns its stop in finally.
"""
import argparse
import os
import signal
import socket
import stat
import subprocess
import time
import json

PATHS = ('/run/php/php8.5-fpm.sock', '/run/php/php8.4-fpm.sock')
BANNER = b'WPCG-FPM-CANARY-v1\n'


class Refused(Exception):
    pass


def inactive():
    for unit in ('php8.5-fpm.service', 'php8.4-fpm.service'):
        p = subprocess.run(['/usr/bin/systemctl', 'is-active', '--quiet', unit], check=False)
        if p.returncode not in (3, 4): raise Refused('real FPM service not inactive')


def prepare():
    inactive()
    current = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in ('run', 'php'):
            fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=current)
            os.close(current)
            current = fd
            st = os.fstat(current)
            if st.st_uid != 0 or st.st_gid != 0 or st.st_mode & 0o022:
                raise Refused('untrusted FPM socket parent')
        for path in PATHS:
            try: os.stat(os.path.basename(path), dir_fd=current, follow_symlinks=False)
            except FileNotFoundError: continue
            raise Refused('foreign FPM socket collision')
        fd, current = current, None
        return fd
    finally:
        if current is not None: os.close(current)


def teardown(parent, identities):
    left = []
    for leaf, expected in identities.items():
        try:
            st = os.stat(leaf, dir_fd=parent, follow_symlinks=False)
            if not stat.S_ISSOCK(st.st_mode) or (st.st_dev, st.st_ino) != expected:
                left.append(leaf)
                continue
            os.unlink(leaf, dir_fd=parent)
        except FileNotFoundError: pass
    return not left


def serve(parent, seconds=600):
    listeners, identities = [], {}
    stop = {'now': False}
    signal.signal(signal.SIGTERM, lambda *_: stop.update(now=True))
    signal.signal(signal.SIGINT, lambda *_: stop.update(now=True))
    try:
        for path in PATHS:
            inactive()  # phase-specific: the real services must still be inactive
            leaf = os.path.basename(path)
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            listeners.append(sock)
            old = os.umask(0o077)
            try: sock.bind(f'/proc/self/fd/{parent}/{leaf}')
            finally: os.umask(old)
            st = os.stat(leaf, dir_fd=parent, follow_symlinks=False)
            identities[leaf] = (st.st_dev, st.st_ino)
            os.chmod(leaf, 0o666, dir_fd=parent, follow_symlinks=False)
            sock.listen(16)
            sock.settimeout(0.1)
        print(json.dumps({'event': 'ready', 'paths': PATHS}), flush=True)
        end = time.monotonic() + seconds
        while not stop['now'] and time.monotonic() < end:
            for sock in listeners:
                try: conn, _ = sock.accept()
                except socket.timeout: continue
                with conn:
                    conn.settimeout(1)
                    try: conn.sendall(BANNER)
                    except OSError: pass
        return 0
    finally:
        for sock in listeners: sock.close()
        ok = teardown(parent, identities)
        os.close(parent)
        print(json.dumps({'event': 'stopped', 'identity_cleanup_ok': ok}), flush=True)
        if not ok: raise Refused('socket replaced; teardown refused foreign entry')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, default=600)
    args = parser.parse_args()
    if os.geteuid() != 0 or not 1 <= args.seconds <= 3600: raise Refused('root and bounded lifetime required')
    return serve(prepare(), args.seconds)

if __name__ == '__main__':
    try: raise SystemExit(main())
    except (Refused, OSError) as exc:
        print('REFUSED: ' + str(exc), flush=True)
        raise SystemExit(2)
