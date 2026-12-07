#!/usr/bin/env bash
# Stop the rehearsal listeners (by recorded PID) and remove the Laravel git worktree.
set -u
R="${REHEARSAL_DIR:-${TMPDIR:-/tmp}/connector-update-rehearsal}"
for p in laravel proxy socat wpserver socat-wp; do
  if [ -f "$R/$p.pid" ]; then pkill -P "$(cat "$R/$p.pid")" 2>/dev/null; kill "$(cat "$R/$p.pid")" 2>/dev/null; fi
done
. "$R/env.sh" 2>/dev/null && git -C "$REPO" worktree remove --force "$R/server" 2>/dev/null
git -C "${REPO:-.}" branch -D rehearsal-fixture-local 2>/dev/null
echo "stopped; delete $R yourself when done (it holds the throw-away keys)"
