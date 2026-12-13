#!/usr/bin/env bash
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
E2E="$REPO/storage/e2e"
[[ -f "$E2E/.wpcaregrid-linux-e2e" ]] || { echo 'Run setup.sh first.' >&2; exit 1; }
set -a; source "$E2E/laravel.env"; set +a
curl --resolve localhost:8317:127.0.0.1 --max-time 2 -fsS http://localhost:8317/up >/dev/null || { echo 'Start the local services first.' >&2; exit 1; }
curl --resolve localhost:8318:127.0.0.1 --max-time 2 -fsS http://localhost:8318/ >/dev/null || { echo 'Start the local services first.' >&2; exit 1; }
php "$REPO/scripts/e2e/linux/queue-functional-check.php"
php "$REPO/scripts/e2e/php/connector-e2e-wordpress.php" poll
php "$REPO/scripts/e2e/linux/check-functional-result.php"
