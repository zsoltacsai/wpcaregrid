#!/usr/bin/env bash
# The whole remediation rehearsal on two throw-away fixture instances, logs into $LOG_DIR (default: the repo's
# docs/evidence/remediation-rehearsal). Instance 1: row 8 (scanner sample, remediation off) then row 6 (backup and
# restore; the restore leaves that instance in its end state as evidence). Instance 2: rows 7, 1-5, 2-4, then row 9.
# Usage: REHEARSAL_DIR=/home/me/remediation-rehearsal REHEARSAL_PHP=/path/to/php8.5 REHEARSAL_MARIADB=/path/to/mariadb ./all.sh
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; REPO="$(cd "$HERE/../../.." && pwd)"
LOG_DIR="${LOG_DIR:-$REPO/docs/evidence/remediation-rehearsal}"; mkdir -p "$LOG_DIR"
export REHEARSAL_DIR="${REHEARSAL_DIR:-${TMPDIR:-/tmp}/remediation-rehearsal}"
redact() { sed -e "s#$REHEARSAL_DIR#\$R#g" -e "s#$REPO#\$REPO#g" -e "s#$HOME#\$HOME#g"; }
"$HERE/teardown.sh" --purge > /dev/null 2>&1
"$HERE/setup.sh" 2>&1 | redact > "$LOG_DIR/setup-instance-1.txt" || exit 1
"$HERE/scan-sample.sh" 2>&1 | redact > "$LOG_DIR/row8-scanner-sample.txt"
"$HERE/run-restore.sh" 2>&1 | redact > "$LOG_DIR/row6-restore.txt"
"$HERE/teardown.sh" --purge > /dev/null 2>&1
"$HERE/setup.sh" 2>&1 | redact > "$LOG_DIR/setup-instance-2.txt" || exit 1
"$HERE/run-matrix.sh" 2>&1 | redact > "$LOG_DIR/matrix.txt"
"$HERE/exit-check.sh" 2>&1 | redact > "$LOG_DIR/row9-exit.txt"
"$HERE/teardown.sh" > /dev/null 2>&1
grep -h '^# .*result' "$LOG_DIR"/*.txt
