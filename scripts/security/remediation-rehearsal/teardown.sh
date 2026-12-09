#!/usr/bin/env bash
# Stop the remediation rehearsal listeners and MariaDB (by recorded PID) and remove the Laravel git worktree.
# With --purge also delete $REHEARSAL_DIR (it holds only throw-away data, keys and fixture credentials).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
export REHEARSAL_DIR="${REHEARSAL_DIR:-${TMPDIR:-/tmp}/remediation-rehearsal}"
. "$HERE/lib.sh"
for p in laravel socat wpserver wpserver-b socat-wp worker; do stop_pid "$R/$p.pid"; done
if [ -f "$R/mariadb.pid" ]; then kill "$(cat "$R/mariadb.pid")" 2>/dev/null; for _ in $(seq 1 20); do [ -S "$R/mariadb.sock" ] || break; sleep 0.5; done; rm -f "$R/mariadb.pid"; fi
[ -n "${REPO:-}" ] && git -C "$REPO" worktree remove --force "$R/server" 2>/dev/null
[ -n "${REPO:-}" ] && git -C "$REPO" worktree prune 2>/dev/null
if [ "${1:-}" = "--purge" ]; then
  # Only a directory this harness built (env.sh written by setup.sh), named *rehearsal*, never a bare top-level path.
  [ -f "$R/env.sh" ] && [ -d "$R/site" ] && [ "$(realpath "$R")" != "/" ] && [ "$(realpath "$R")" != "$(realpath "$HOME")" ] || { echo "refusing --purge: $R is not a rehearsal fixture directory" >&2; exit 2; }
  rm -rf -- "$R"; echo "stopped and removed $R"; else echo "stopped; delete $R yourself (or run teardown.sh --purge)"; fi
