#!/usr/bin/env bash
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
E2E="$REPO/storage/e2e"
[[ -f "$E2E/.wpcaregrid-linux-e2e" ]] || { echo 'Run setup.sh first.' >&2; exit 1; }
set -a; source "$E2E/laravel.env"; set +a
for port in 8317 8318; do
  if curl --resolve "localhost:$port:127.0.0.1" --max-time 1 -sS -o /dev/null "http://localhost:$port/" 2>/dev/null; then echo "Port $port already serves a site; refusing to continue." >&2; exit 1; fi
done
mkdir -p "$E2E/logs"
export APP_ENV CAREGRID_DEPLOYMENT_ENV MARKETING_RELEASE_ENFORCEMENT_MODE APP_KEY APP_DEBUG APP_URL DB_CONNECTION DB_DATABASE DB_URL QUEUE_CONNECTION CACHE_STORE MAIL_MAILER FILESYSTEM_DISK
export STRIPE_SECRET STRIPE_KEY STRIPE_WEBHOOK_SECRET STRIPE_ALLOW_LIVE_MODE
cd "$REPO"
nohup setsid php -S 127.0.0.1:8317 -t "$REPO/public" "$REPO/scripts/e2e/linux/laravel-router.php" >"$E2E/logs/laravel.log" 2>&1 < /dev/null &
echo $! > "$E2E/laravel.pid"
nohup setsid php -S 127.0.0.1:8318 -t "$E2E/wordpress-site" >"$E2E/logs/wordpress.log" 2>&1 < /dev/null &
echo $! > "$E2E/wordpress.pid"
for _ in $(seq 1 50); do
  if curl --resolve localhost:8317:127.0.0.1 --max-time 1 -fsS http://localhost:8317/up >/dev/null 2>&1 && curl --resolve localhost:8318:127.0.0.1 --max-time 1 -fsS http://localhost:8318/ >/dev/null 2>&1; then
    echo 'Laravel and WordPress are listening on loopback.'
    exit 0
  fi
  sleep .2
done
echo 'Local services did not become ready; inspect ignored storage/e2e/logs.' >&2
"$REPO/scripts/e2e/linux/stop.sh" || true
exit 1
