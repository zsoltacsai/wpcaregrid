#!/usr/bin/env bash
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
E2E="$REPO/storage/e2e"
SITE="$E2E/wordpress-site"
CORE="$REPO/wordpress/vendor/johnpbloch/wordpress-core"
PLUGIN="$REPO/wordpress/wp-caregrid-connector"

fail() { printf 'setup: %s\n' "$1" >&2; exit 1; }
command -v php >/dev/null || fail 'PHP CLI is required.'
php -r 'exit(version_compare(PHP_VERSION, "8.4.1", ">=") ? 0 : 1);' || fail 'PHP 8.4.1+ is required.'
command -v composer >/dev/null || fail 'Composer is required.'
php -m | grep -qi '^pdo_sqlite$' || fail 'pdo_sqlite extension is required.'
php -m | grep -qi '^zip$' || fail 'zip extension is required.'

mkdir -p "$E2E"
if [[ ! -f "$REPO/vendor/autoload.php" ]]; then
  (cd "$REPO" && COMPOSER_HOME="$E2E/composer-home" COMPOSER_CACHE_DIR="$E2E/composer-cache" composer install --no-interaction --prefer-dist --no-progress --no-scripts)
fi
if [[ ! -f "$REPO/wordpress/vendor/autoload.php" ]]; then
  (cd "$REPO/wordpress" && COMPOSER_HOME="$E2E/composer-home" COMPOSER_CACHE_DIR="$E2E/composer-cache" composer install --no-interaction --prefer-dist --no-progress --no-scripts)
fi
[[ -f "$CORE/wp-load.php" ]] || fail 'WordPress core package is missing.'
[[ -f "$REPO/wordpress/vendor/aaemnnosttv/wp-sqlite-db/src/db.php" ]] || fail 'SQLite drop-in is missing.'

if [[ ! -e "$E2E/.wpcaregrid-linux-e2e" ]]; then
  [[ ! -e "$SITE" ]] || fail "Unmarked WordPress site exists; refusing to overwrite: $SITE"
  mkdir -p "$SITE"
  cp -a "$CORE/." "$SITE/"
  mkdir -p "$SITE/wp-content/plugins" "$SITE/wp-content/themes" "$SITE/wp-content/mu-plugins" "$SITE/database"
  cp -a "$PLUGIN" "$SITE/wp-content/plugins/wp-caregrid-connector"
  cp "$REPO/wordpress/vendor/aaemnnosttv/wp-sqlite-db/src/db.php" "$SITE/wp-content/db.php"
  if [[ -d "$CORE/wp-content/themes/twentytwentyfive" ]]; then cp -a "$CORE/wp-content/themes/twentytwentyfive" "$SITE/wp-content/themes/"; fi
  touch "$E2E/.wpcaregrid-linux-e2e"
fi
cat > "$SITE/wp-content/mu-plugins/e2e-mail-sink.php" <<'PHP'
<?php
add_filter('pre_wp_mail', static fn () => true);
PHP

if [[ ! -f "$E2E/laravel.sqlite" ]]; then touch "$E2E/laravel.sqlite"; fi
if [[ ! -f "$SITE/wp-config.php" ]]; then
  SALT="$(php -r 'echo bin2hex(random_bytes(32));')"
  cat > "$SITE/wp-config.php" <<PHP
<?php
if (! defined('ABSPATH')) { define('ABSPATH', __DIR__ . '/'); }
define('WP_HOME', 'http://localhost:8318');
define('WP_SITEURL', 'http://localhost:8318');
define('WP_CONTENT_DIR', __DIR__ . '/wp-content');
define('WP_CONTENT_URL', WP_SITEURL . '/wp-content');
define('DB_DIR', __DIR__ . '/database/');
define('DB_FILE', 'wp.sqlite');
define('DB_NAME', 'wpcaregrid_e2e');
define('DB_USER', ''); define('DB_PASSWORD', ''); define('DB_HOST', ''); define('DB_CHARSET', 'utf8');
define('AUTH_KEY', '$SALT'); define('SECURE_AUTH_KEY', '$SALT'); define('LOGGED_IN_KEY', '$SALT'); define('NONCE_KEY', '$SALT');
define('AUTH_SALT', '$SALT'); define('SECURE_AUTH_SALT', '$SALT'); define('LOGGED_IN_SALT', '$SALT'); define('NONCE_SALT', '$SALT');
define('WP_DEBUG', false); define('WP_DEBUG_DISPLAY', false); define('WP_DEBUG_LOG', false);
define('FS_METHOD', 'direct'); define('WP_HTTP_BLOCK_EXTERNAL', true); define('WP_ACCESSIBLE_HOSTS', '127.0.0.1:8317,127.0.0.1:8318,localhost:8317,localhost:8318');
define('WP_CAREGRID_API_URL', 'http://localhost:8317/api/v1/connector');
define('WP_CAREGRID_ALLOW_INSECURE_LOCALHOST', true);
define('AUTOMATIC_UPDATER_DISABLED', true); define('DISABLE_WP_CRON', true);
\$table_prefix = 'wp_';
require_once ABSPATH . 'wp-settings.php';
PHP
fi

if [[ ! -f "$E2E/laravel.env" ]]; then
  APP_KEY="base64:$(php -r 'echo base64_encode(random_bytes(32));')"
  cat > "$E2E/laravel.env" <<ENV
APP_NAME="WP CareGrid E2E"
APP_ENV=e2e
CAREGRID_DEPLOYMENT_ENV=testing
MARKETING_RELEASE_ENFORCEMENT_MODE=testing
APP_KEY=$APP_KEY
APP_DEBUG=false
APP_URL=http://localhost:8317
LOG_CHANNEL=stderr
LOG_LEVEL=error
DB_CONNECTION=sqlite
DB_DATABASE=$E2E/laravel.sqlite
DB_URL=
SESSION_DRIVER=file
CACHE_STORE=file
QUEUE_CONNECTION=sync
MAIL_MAILER=array
FILESYSTEM_DISK=local
BACKUP_STORAGE=local
BACKUP_LOCAL_ROOT=$E2E/backups
BACKUP_STAGING_PATH=$E2E/staging
BACKUP_PRE_UPDATE_REQUIRED=true
CONNECTOR_REQUIRE_HTTPS=false
STRIPE_KEY=
STRIPE_SECRET=
STRIPE_WEBHOOK_SECRET=
STRIPE_ALLOW_LIVE_MODE=false
SZAMLAZZ_PROVIDER_ENABLED=false
SZAMLAZZ_ISSUANCE_ENABLED=false
SZAMLAZZ_SYNTHETIC_TEST_ENABLED=false
CLOUDFLARE_API_TOKEN=
SECURITY_VULNERABILITY_SOURCE=none
ENV
fi

grep -q '^APP_ENV=e2e$' "$E2E/laravel.env" || fail 'Unexpected laravel.env; refusing to use it.'
grep -q '^CAREGRID_DEPLOYMENT_ENV=testing$' "$E2E/laravel.env" || fail 'Deployment identity must be testing.'
grep -q '^MARKETING_RELEASE_ENFORCEMENT_MODE=testing$' "$E2E/laravel.env" || fail 'Test-router enforcement mode must be testing.'
grep -q "^DB_DATABASE=$E2E/laravel.sqlite$" "$E2E/laravel.env" || fail 'Database path does not point to the disposable SQLite file.'
grep -q '^STRIPE_SECRET=$' "$E2E/laravel.env" || fail 'Stripe secret must remain empty.'
grep -q '^APP_URL=http://localhost:8317$' "$E2E/laravel.env" || fail 'APP_URL must be localhost.'

export APP_ENV=e2e CAREGRID_DEPLOYMENT_ENV=testing MARKETING_RELEASE_ENFORCEMENT_MODE=testing APP_KEY="$(sed -n 's/^APP_KEY=//p' "$E2E/laravel.env")" APP_DEBUG=false APP_URL=http://localhost:8317
export DB_CONNECTION=sqlite DB_DATABASE="$E2E/laravel.sqlite" DB_URL= QUEUE_CONNECTION=sync CACHE_STORE=file MAIL_MAILER=array FILESYSTEM_DISK=local
export STRIPE_SECRET= STRIPE_KEY= STRIPE_WEBHOOK_SECRET= STRIPE_ALLOW_LIVE_MODE=false
(cd "$REPO" && php artisan migrate --force)
php "$REPO/scripts/e2e/linux/wp-cli.php" install
printf 'Prepared isolated E2E data at storage/e2e. No server has been started.\n'
