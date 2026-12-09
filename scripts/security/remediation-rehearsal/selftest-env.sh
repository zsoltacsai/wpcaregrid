#!/usr/bin/env bash
# Self-test: hostile production-like variables exported in the operator's shell must NOT reach any fixture process.
# Cheap part (always): fx/launch start from an empty environment. Full part (REHEARSAL_FULL=1): build the fixture with
# the hostile values exported, then assert the fixture's own storage/cache/queue/mail resolve to local drivers.
# Usage: REHEARSAL_DIR=/path/with/rehearsal/in/name [REHEARSAL_FULL=1] ./selftest-env.sh
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
export REHEARSAL_DIR="${REHEARSAL_DIR:-${TMPDIR:-/tmp}/remediation-rehearsal-selftest}"
R="$REHEARSAL_DIR"; mkdir -p "$R"
export BACKUP_STORAGE=s3 BACKUP_S3_BUCKET=hostile BACKUP_S3_KEY=hostile BACKUP_S3_SECRET=hostile BACKUP_S3_SSE_C_KEY=hostile \
  BACKUP_SFTP_HOST=hostile.example REDIS_HOST=hostile.example CACHE_STORE=redis QUEUE_CONNECTION=redis SESSION_DRIVER=redis \
  MAIL_MAILER=smtp MAIL_HOST=hostile.example STRIPE_SECRET=hostile AWS_ACCESS_KEY_ID=hostile DB_CONNECTION=mysql DB_HOST=hostile.example
. "$HERE/lib.sh" 2>/dev/null || { echo "lib.sh refused (REHEARSAL_DIR must contain 'rehearsal')"; exit 2; }
fail=0
leak="$(fx env | grep -E '^(BACKUP_|REDIS_|CACHE_|QUEUE_|SESSION_|MAIL_|STRIPE_|AWS_|DB_)' || true)"
if [ -n "$leak" ]; then echo "FAIL fx leaks: $(sed 's/=.*//' <<<"$leak" | tr '\n' ' ')"; fail=1; else echo "PASS fx environment is clean"; fi
launch "$R/envprobe.pid" "$R/envprobe.out" env
sleep 1; leak="$(grep -E '^(BACKUP_|REDIS_|CACHE_|QUEUE_|SESSION_|MAIL_|STRIPE_|AWS_|DB_)' "$R/envprobe.out" || true)"
if [ -n "$leak" ]; then echo "FAIL launch leaks: $(sed 's/=.*//' <<<"$leak" | tr '\n' ' ')"; fail=1; else echo "PASS launch environment is clean"; fi
rm -f "$R/envprobe.pid" "$R/envprobe.out"
if [ "${REHEARSAL_FULL:-}" = 1 ]; then
  "$HERE/teardown.sh" --purge > /dev/null 2>&1
  "$HERE/setup.sh" > "$R.setup.log" 2>&1 || { echo "FAIL setup under hostile env (see $R.setup.log)"; exit 1; }
  grep -q '^BACKUP_STORAGE=local$' "$R/server/.env" && echo "PASS fixture .env keeps local storage" || { echo "FAIL .env storage"; fail=1; }
  grep -q hostile "$R/server/.env" && { echo "FAIL hostile value reached the fixture .env"; fail=1; } || echo "PASS no hostile value in the fixture .env"
  "$R/s.sh" config > /dev/null 2>&1 && echo "PASS fixture guard accepts the local configuration" || { echo "FAIL guard refused the clean fixture"; fail=1; }
  for kv in CACHE_STORE=redis QUEUE_CONNECTION=redis MAIL_MAILER=smtp SESSION_DRIVER=redis BACKUP_STORAGE=s3; do
    cp "$R/server/.env" "$R/server/.env.keep"; server_env "${kv%%=*}" "${kv#*=}"
    if "$R/s.sh" config > /dev/null 2>&1; then echo "FAIL guard accepted $kv"; fail=1; else echo "PASS guard refuses $kv"; fi
    mv "$R/server/.env.keep" "$R/server/.env"
  done
  "$HERE/teardown.sh" --purge > /dev/null 2>&1
fi
[ "$fail" = 0 ] && echo "SELFTEST PASS" || { echo "SELFTEST FAIL"; exit 1; }
