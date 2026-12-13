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
command -v podman >/dev/null || fail 'Rootless Podman is required for disposable MariaDB.'
php -m | grep -qi '^pdo_sqlite$' || fail 'pdo_sqlite extension is required for Laravel.'
php -m | grep -qi '^mysqli$' || fail 'mysqli extension is required for stock WordPress.'
php -m | grep -qi '^zip$' || fail 'zip extension is required.'

mkdir -p "$E2E"
if [[ ! -f "$REPO/vendor/autoload.php" ]]; then
  (cd "$REPO" && COMPOSER_HOME="$E2E/composer-home" COMPOSER_CACHE_DIR="$E2E/composer-cache" composer install --no-interaction --prefer-dist --no-progress --no-scripts)
fi
if [[ ! -f "$REPO/wordpress/vendor/autoload.php" ]]; then
  (cd "$REPO/wordpress" && COMPOSER_HOME="$E2E/composer-home" COMPOSER_CACHE_DIR="$E2E/composer-cache" composer install --no-interaction --prefer-dist --no-progress --no-scripts)
fi
[[ -f "$CORE/wp-load.php" ]] || fail 'WordPress core package is missing.'
[[ -f "$REPO/wordpress/vendor/aaemnnosttv/wp-sqlite-db/src/db.php" ]] || fail 'Vendored SQLite package is missing.'

# Keep DB credentials and the random host port in ignored storage only.
DB_ENV="$E2E/mariadb.env"
if [[ ! -f "$DB_ENV" ]]; then
  DB_PASSWORD="$(php -r 'echo bin2hex(random_bytes(24));')"
  DB_NAME=wpcaregrid_e2e
  DB_USER=wpcaregrid_e2e
  CONTAINER="wpcg-e2e-mariadb-$(php -r 'echo bin2hex(random_bytes(5));')"
  podman run -d --name "$CONTAINER" --label wpcaregrid.e2e=remote-updates \
    -e MARIADB_DATABASE="$DB_NAME" -e MARIADB_USER="$DB_USER" \
    -e MARIADB_PASSWORD="$DB_PASSWORD" -e MARIADB_ROOT_PASSWORD="$(php -r 'echo bin2hex(random_bytes(24));')" \
    -p 127.0.0.1::3306 docker.io/library/mariadb:11.4 >/dev/null
  DB_PORT="$(podman port "$CONTAINER" 3306/tcp | sed 's/.*://')"
  umask 077
  printf 'DB_NAME=%q\nDB_USER=%q\nDB_PASSWORD=%q\nDB_HOST=127.0.0.1\nDB_PORT=%q\nCONTAINER=%q\n' \
    "$DB_NAME" "$DB_USER" "$DB_PASSWORD" "$DB_PORT" "$CONTAINER" > "$DB_ENV"
fi
chmod 600 "$DB_ENV"
set -a; source "$DB_ENV"; set +a
for _ in $(seq 1 60); do
  if php -r 'mysqli_report(MYSQLI_REPORT_OFF); $m=@new mysqli("127.0.0.1", getenv("DB_USER"), getenv("DB_PASSWORD"), getenv("DB_NAME"), (int)getenv("DB_PORT")); exit($m->connect_errno ? 1 : 0);'; then break; fi
  sleep .5
done
php -r 'mysqli_report(MYSQLI_REPORT_OFF); $m=@new mysqli("127.0.0.1", getenv("DB_USER"), getenv("DB_PASSWORD"), getenv("DB_NAME"), (int)getenv("DB_PORT")); exit($m->connect_errno ? 1 : 0);' || fail 'Disposable MariaDB did not become ready over its loopback-only published TCP port.'

if [[ ! -e "$E2E/.wpcaregrid-linux-e2e" ]]; then
  [[ ! -e "$SITE" ]] || fail "Unmarked WordPress site exists; refusing to overwrite: $SITE"
  mkdir -p "$SITE"
  cp -a "$CORE/." "$SITE/"
  mkdir -p "$SITE/wp-content/plugins" "$SITE/wp-content/themes" "$SITE/wp-content/mu-plugins"
  cp -a "$PLUGIN" "$SITE/wp-content/plugins/wp-caregrid-connector"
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
define('DB_NAME', '$DB_NAME');
define('DB_USER', '$DB_USER'); define('DB_PASSWORD', '$DB_PASSWORD'); define('DB_HOST', '127.0.0.1:$DB_PORT'); define('DB_CHARSET', 'utf8');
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
QUEUE_CONNECTION=database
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
export DB_CONNECTION=sqlite DB_DATABASE="$E2E/laravel.sqlite" DB_URL= QUEUE_CONNECTION=database CACHE_STORE=file MAIL_MAILER=array FILESYSTEM_DISK=local
export STRIPE_SECRET= STRIPE_KEY= STRIPE_WEBHOOK_SECRET= STRIPE_ALLOW_LIVE_MODE=false
(cd "$REPO" && php artisan migrate --force)
php "$REPO/scripts/e2e/linux/wp-cli.php" install
php -r 'require "$argv[1]"; $wpdb->get_var("SELECT 1"); if ($wpdb->last_error) { fwrite(STDERR, "WordPress database check failed.\n"); exit(1); } echo "WordPress database engine: ".mysqli_get_server_info($wpdb->dbh)." (MariaDB/MySQL)\n";' "$SITE/wp-load.php"
printf 'Prepared isolated E2E data at storage/e2e. No server has been started.\n'
