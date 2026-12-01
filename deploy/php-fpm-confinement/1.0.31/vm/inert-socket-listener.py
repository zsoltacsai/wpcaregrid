#!/usr/bin/env python3
"""DISPOSABLE_TEST_ONLY inert Unix listener for a mandatory static socket path.

Root creates exactly one socket (mode 0666) at an absent path, accepts, closes each
connection without reading or sending, and removes only its own inode on exit. It
reads nothing and holds no secret. Usage: inert-socket-listener.py PATH SECONDS
"""
import os
import select
import socket
import stat
import sys
import time

path, seconds = sys.argv[1], int(sys.argv[2])
if not path.startswith('/run/mysqld/') or '/..' in path or not 1 <= seconds <= 3600:
    sys.exit('refusing path or duration')
parent = os.lstat(os.path.dirname(path))
if not stat.S_ISDIR(parent.st_mode) or parent.st_mode & 0o022 or os.path.lexists(path):
    sys.exit('refusing unsafe parent or occupied path')
server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC)
server.bind(path)
os.chmod(path, 0o666)
identity = os.lstat(path)
server.listen(64)
deadline = time.monotonic() + seconds
try:
    while time.monotonic() < deadline:
        if select.select([server], [], [], 1)[0]:
            conn, _ = server.accept()
            conn.close()
finally:
    server.close()
    current = os.lstat(path)
    if (current.st_dev, current.st_ino) == (identity.st_dev, identity.st_ino):
        os.unlink(path)
