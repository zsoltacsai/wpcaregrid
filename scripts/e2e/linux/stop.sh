#!/usr/bin/env bash
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
E2E="$REPO/storage/e2e"
for name in laravel wordpress; do
  pidfile="$E2E/$name.pid"
  if [[ -f "$pidfile" ]]; then
    pid="$(cat "$pidfile")"
    if [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null; then
      # start.sh puts each built-in server in its own session/process group.
      if [[ "$(ps -o pgid= -p "$pid" 2>/dev/null | tr -d ' ')" == "$pid" ]]; then
        kill -- "-$pid" 2>/dev/null || true
      else
        kill "$pid" 2>/dev/null || true
      fi
      for _ in $(seq 1 25); do
        kill -0 "$pid" 2>/dev/null || break
        sleep .1
      done
      if kill -0 "$pid" 2>/dev/null; then
        echo "Could not stop $name listener (pid $pid)." >&2
        exit 1
      fi
    fi
    rm -f "$pidfile"
  fi
done
db_env="$E2E/mariadb.env"
if [[ -f "$db_env" ]]; then
  # This file contains random local credentials; never print or source it into logs.
  set -a; source "$db_env"; set +a
  if podman container exists "$CONTAINER"; then
    podman rm -f "$CONTAINER" >/dev/null
  fi
  rm -f "$db_env"
fi
echo 'Stopped local E2E listeners.'
