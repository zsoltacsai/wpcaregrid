#!/usr/bin/env bash
# The whole operator-assisted restore rehearsal (docs/OPERATOR_ASSISTED_RESTORE.md) on one throw-away fixture: build it,
# run run-operator-restore.sh, tear it down. Logs go to $LOG_DIR (default: the repo's docs/evidence/operator-assisted-restore)
# with the fixture, repository and home paths redacted. About 10 minutes.
# Usage: REHEARSAL_DIR=/home/me/operator-restore-rehearsal REHEARSAL_PHP=/path/to/php8.5 REHEARSAL_MARIADB=/path/to/mariadb ./all-operator-restore.sh
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; REPO="$(cd "$HERE/../../.." && pwd)"
LOG_DIR="${LOG_DIR:-$REPO/docs/evidence/operator-assisted-restore}"; mkdir -p "$LOG_DIR"
export REHEARSAL_DIR="${REHEARSAL_DIR:-${TMPDIR:-/tmp}/operator-restore-rehearsal}" REHEARSAL_PROFILE=operator-restore
redact() { sed -e "s#$REHEARSAL_DIR#\$R#g" -e "s#$REPO#\$REPO#g" -e "s#$HOME#\$HOME#g"; }
"$HERE/teardown.sh" --purge > /dev/null 2>&1
"$HERE/setup.sh" 2>&1 | redact > "$LOG_DIR/setup.txt" || exit 1
"$HERE/run-operator-restore.sh" 2>&1 | redact > "$LOG_DIR/run.txt"
status=${PIPESTATUS[0]}
"$HERE/teardown.sh" > /dev/null 2>&1
grep -h '^# .*result' "$LOG_DIR/run.txt"
exit "$status"
