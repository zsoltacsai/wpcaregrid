#!/usr/bin/env bash
# Isolated security-remediation rehearsal fixture (docs/REMEDIATION_REHEARSAL.md).
#
# Everything lives under $REHEARSAL_DIR (name must contain "rehearsal"): a throw-away MariaDB (socket only, no TCP),
# a throw-away WordPress with the Connector from this repository, a detached git worktree of this repository's
# committed Laravel source on SQLite with local backup storage, self-signed TLS on loopback, and fixture operators.
# Nothing here touches production, staging, the pilot site, a real customer site or any Owner key.
# SECURITY_REMEDIATION_ENABLED=true is written ONLY into the fixture's own .env; no committed default changes.
#
#   setup.sh      build the fixture (idempotent: refuses to overwrite; run teardown.sh first)
#                 REHEARSAL_PROFILE=operator-restore builds the operator-assisted restore fixture instead
#                 (docs/OPERATOR_ASSISTED_RESTORE.md): BACKUP_RESTORE_ENABLED and SECURITY_REMEDIATION_ENABLED stay false,
#                 BACKUP_OPERATOR_DOWNLOADS_ENABLED starts false, a small plugin set, an extra support operator and owner.
#   teardown.sh   stop the listeners and remove the git worktree
#
# Requires: PHP on a branch the compatibility policy lists as tested (config/compatibility.php; otherwise every
# mutating capability is UNKNOWN and correctly refused) with mysqli, pdo_sqlite, sodium, zip, curl: set REHEARSAL_PHP, composer deps installed in the repo root and in
# wordpress/, openssl, socat, jq, curl, unzip, git, and a MariaDB 11.4 binary tarball (REHEARSAL_MARIADB, see the doc).
# Outbound HTTPS to api.wordpress.org / downloads.wordpress.org / *.svn.wordpress.org is required: the product's
# repair source and integrity checksums are WordPress.org.
set -euo pipefail
# Nothing from the operator's shell reaches a fixture process: lib.sh starts each one through `env -i` + an allowlist (fx / launch).
unset DB_CONNECTION DB_DATABASE DB_HOST DB_PORT DB_USERNAME DB_PASSWORD DB_URL APP_ENV APP_KEY APP_URL CAREGRID_DEPLOYMENT_ENV
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
export REHEARSAL_DIR="${REHEARSAL_DIR:-${TMPDIR:-/tmp}/remediation-rehearsal}"
R="$REHEARSAL_DIR"
case "$R" in *rehearsal*) ;; *) echo "REHEARSAL_DIR must contain the word 'rehearsal'" >&2; exit 2;; esac
[ -e "$R/server" ] && { echo "$R already exists; run teardown.sh and remove it first" >&2; exit 2; }
PHP="${REHEARSAL_PHP:-php}"
branch="$("$PHP" -r 'echo PHP_MAJOR_VERSION.".".PHP_MINOR_VERSION;')"
grep -q "'tested_php_branches' => \[.*'$branch'" "$REPO/config/compatibility.php" || { echo "PHP $branch is not a tested branch in config/compatibility.php; set REHEARSAL_PHP" >&2; exit 2; }
MDB="${REHEARSAL_MARIADB:-$HOME/.cache/wpcaregrid-rehearsal/mariadb}"
CACHE="${REHEARSAL_CACHE:-$HOME/.cache/wpcaregrid-rehearsal}"
[ -x "$MDB/bin/mariadbd" ] || { echo "MariaDB not found at $MDB (set REHEARSAL_MARIADB to an extracted 11.4 bintar, see docs/REMEDIATION_REHEARSAL.md)" >&2; exit 2; }
PROFILE="${REHEARSAL_PROFILE:-remediation}"
case "$PROFILE" in
  remediation) PLUGINS_FILE="$HERE/plugins.txt";;
  operator-restore) PLUGINS_FILE="$HERE/plugins-operator-restore.txt";;
  *) echo "unknown REHEARSAL_PROFILE '$PROFILE' (remediation|operator-restore)" >&2; exit 2;;
esac
mkdir -p "$R" "$CACHE/plugins"
printf 'R=%q\nHERE=%q\nREPO=%q\nMDB=%q\nCACHE=%q\nPHP=%q\n' "$R" "$HERE" "$REPO" "$MDB" "$CACHE" "$PHP" > "$R/env.sh"
. "$HERE/lib.sh"
[ -d "$MDB/compat-lib" ] && export LD_LIBRARY_PATH="$MDB/compat-lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
echo "LD_LIBRARY_PATH=${LD_LIBRARY_PATH:-}" >> "$R/env.sh"

# 1. Throw-away MariaDB: socket only (skip-networking), data in $R/mariadb.
mkdir -p "$R/mariadb"
"$MDB/scripts/mariadb-install-db" --no-defaults --basedir="$MDB" --datadir="$R/mariadb/data" --auth-root-authentication-method=normal --skip-test-db > "$R/mariadb-install.log" 2>&1
launch "$R/mariadb.pid" "$R/mariadb.log" env LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-}" "$MDB/bin/mariadbd" --no-defaults --basedir="$MDB" --datadir="$R/mariadb/data" \
  --socket="$R/mariadb.sock" --skip-networking --pid-file="$R/mariadb/mariadbd.pid" --log-error="$R/mariadb/error.log"
for _ in $(seq 1 360); do "$MDB/bin/mariadb-admin" --no-defaults -S "$R/mariadb.sock" -uroot ping > /dev/null 2>&1 && break; sleep 0.5; done
"$MDB/bin/mariadb-admin" --no-defaults -S "$R/mariadb.sock" -uroot ping > /dev/null 2>&1 || { echo "MariaDB did not become ready (see $R/mariadb/error.log)" >&2; exit 1; }
DBPW="$("$PHP" -r 'echo bin2hex(random_bytes(16));')"
"$MDB/bin/mariadb" --no-defaults -S "$R/mariadb.sock" -uroot -e "CREATE DATABASE wordpress CHARACTER SET utf8mb4; CREATE USER 'wp'@'localhost' IDENTIFIED BY '$DBPW'; GRANT ALL ON wordpress.* TO 'wp'@'localhost';"
echo "MariaDB $("$MDB/bin/mariadb" --no-defaults -S "$R/mariadb.sock" -uroot -N -e 'SELECT VERSION()') on $R/mariadb.sock (no TCP)"

# 2. Laravel: detached worktree of the committed HEAD (no local changes), SQLite, local backup storage.
git -C "$REPO" worktree add --detach "$R/server" HEAD -q
ln -s "$REPO/vendor" "$R/server/vendor"
mkdir -p "$R/backup-storage" "$R/backup-staging"
touch "$R/laravel.sqlite"
cat > "$R/server/.env" <<ENV
APP_NAME=rehearsal
APP_ENV=testing
CAREGRID_DEPLOYMENT_ENV=testing
MARKETING_RELEASE_ENFORCEMENT_MODE=testing
APP_KEY=base64:$("$PHP" -r 'echo base64_encode(random_bytes(32));')
APP_DEBUG=false
APP_URL=https://localhost:$API_PORT
DB_CONNECTION=sqlite
DB_DATABASE=$R/laravel.sqlite
SESSION_DRIVER=file
SESSION_SECURE_COOKIE=true
CACHE_STORE=file
QUEUE_CONNECTION=database
MAIL_MAILER=array
BROADCAST_CONNECTION=log
FILESYSTEM_DISK=local
LOG_CHANNEL=single
CONNECTOR_REQUIRE_HTTPS=true
CONNECTOR_UPDATE_ENABLED=false
BACKUP_STORAGE=local
BACKUP_LOCAL_ROOT=$R/backup-storage
BACKUP_STAGING_PATH=$R/backup-staging
BACKUP_STAGING_MIN_FREE_MB=100
ENV
if [ "$PROFILE" = operator-restore ]; then
  # No live restore, no remediation, no isolation provider: staff restore by hand from the downloaded objects.
  cat >> "$R/server/.env" <<ENV
BACKUP_RESTORE_ENABLED=false
SECURITY_REMEDIATION_ENABLED=false
BACKUP_OPERATOR_DOWNLOADS_ENABLED=false
ENV
else
  cat >> "$R/server/.env" <<ENV
BACKUP_RESTORE_ENABLED=true
COMPATIBILITY_RESTORE_ISOLATION_PROVIDER_IDS=rehearsal-fixture-gate
SECURITY_REMEDIATION_ENABLED=true
SECURITY_REMEDIATION_ALLOW_DISABLE_PLUGIN=false
SECURITY_REMEDIATION_BACKUP_MAX_AGE=60
ENV
fi
artisan migrate --force -q
echo "Laravel fixture at $(git -C "$R/server" rev-parse --short HEAD) (detached, unchanged), SQLite $R/laravel.sqlite"

# 3. TLS on loopback: throw-away self-signed certificate, socat terminates TLS in front of php -S.
openssl req -x509 -newkey rsa:2048 -nodes -keyout "$R/tls.key" -out "$R/tls.crt" -days 2 \
  -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" 2>/dev/null
cat "$R/tls.key" "$R/tls.crt" > "$R/tls.pem"; chmod 600 "$R/tls.key" "$R/tls.pem"
REHEARSAL_SERVER="$R/server" APP_ENV=testing CAREGRID_DEPLOYMENT_ENV=testing PHP_CLI_SERVER_WORKERS=4 \
  launch "$R/laravel.pid" "$R/laravel.log" "$PHP" -S "127.0.0.1:$API_HTTP_PORT" -t "$R/server/public" "$HERE/router.php"
launch "$R/socat.pid" "$R/socat.log" socat "OPENSSL-LISTEN:$API_PORT,bind=127.0.0.1,reuseaddr,fork,cert=$R/tls.pem,verify=0" "TCP:127.0.0.1:$API_HTTP_PORT"

# 4. WordPress: a writable copy of the locked core (so core files can be changed and repaired), MariaDB,
#    the committed Connector, pinned WordPress.org plugins (verified against WordPress.org checksums),
#    quarantine directory OUTSIDE the web root (R7), and a fixture-only restore isolation gate.
CORE="$REPO/wordpress/vendor/johnpbloch/wordpress-core"
S="$R/site"   # the web root (ABSPATH); $R/quarantine is outside it
mkdir -p "$S" "$R/quarantine" "$R/gate" "$R/connector-tmp"
cp -r "$CORE/." "$S/"
rm -f "$S/composer.json"
mkdir -p "$S/wp-content/plugins" "$S/wp-content/mu-plugins" "$S/wp-content/uploads"
git -C "$REPO" archive HEAD wordpress/wp-caregrid-connector | tar -x -C "$R" && mv "$R/wordpress/wp-caregrid-connector" "$S/wp-content/plugins/" && rmdir "$R/wordpress"
while read -r slug version; do
  [ -z "$slug" ] || [ "${slug#\#}" != "$slug" ] && continue
  zip="$CACHE/plugins/$slug.$version.zip"
  [ -s "$zip" ] || curl -sfL --max-time 300 -o "$zip" "https://downloads.wordpress.org/plugin/$slug.$version.zip"
  unzip -q -o "$zip" -d "$S/wp-content/plugins/"
  fx "$PHP" "$HERE/verify-plugin.php" "$S/wp-content/plugins/$slug" "$slug" "$version"
done < "$PLUGINS_FILE"
cat > "$S/wp-config.php" <<PHP
<?php
// FIXTURE ONLY (remediation rehearsal): throw-away site, throw-away database.
define('DB_NAME', 'wordpress'); define('DB_USER', 'wp'); define('DB_PASSWORD', '$DBPW'); define('DB_HOST', 'localhost:$R/mariadb.sock');
define('DB_CHARSET', 'utf8mb4'); define('DB_COLLATE', '');
foreach (['AUTH_KEY','SECURE_AUTH_KEY','LOGGED_IN_KEY','NONCE_KEY','AUTH_SALT','SECURE_AUTH_SALT','LOGGED_IN_SALT','NONCE_SALT'] as \$s) { define(\$s, 'rehearsal-'.strtolower(\$s)); }
define('WP_DEBUG', true); define('WP_DEBUG_DISPLAY', false); define('WP_DEBUG_LOG', '$R/wp-debug.log');
define('FS_METHOD', 'direct');
define('DISABLE_WP_CRON', true);
define('AUTOMATIC_UPDATER_DISABLED', true);
define('WP_CAREGRID_API_URL', 'https://localhost:$API_PORT/api/v1/connector');
define('WP_CAREGRID_QUARANTINE_DIR', '$R/quarantine');
define('WP_CAREGRID_BACKUP_DIR', '$R/connector-tmp');
\$table_prefix = 'wp_';
if (PHP_SAPI === 'cli') {
    \$_SERVER['HTTP_HOST'] = 'localhost:$WP_PORT'; \$_SERVER['SERVER_NAME'] = 'localhost'; \$_SERVER['SERVER_PORT'] = '$WP_PORT'; \$_SERVER['HTTPS'] = 'on';
    \$_SERVER['REQUEST_URI'] = '/'; \$_SERVER['REQUEST_METHOD'] = 'GET'; \$_SERVER['SERVER_PROTOCOL'] = 'HTTP/1.1'; \$_SERVER['REMOTE_ADDR'] = '127.0.0.1';
}
if (! defined('ABSPATH')) { define('ABSPATH', __DIR__.'/'); }
require_once ABSPATH.'wp-settings.php';
PHP
cat > "$S/wp-content/mu-plugins/rehearsal.php" <<PHP
<?php
// FIXTURE ONLY: trust the throw-away local CA for the loopback API origin (and only there), let WordPress's
// safe-HTTP checks reach it, never send mail, and register the fixture restore isolation gate.
add_filter('http_request_args', function (\$a, \$url) { if (parse_url(\$url, PHP_URL_HOST) === 'localhost') { \$a['sslcertificates'] = '$R/tls.crt'; } return \$a; }, 5, 2);
add_filter('http_request_host_is_external', function (\$e, \$host) { return \$host === 'localhost' ? true : \$e; }, 10, 2);
add_filter('http_allowed_safe_ports', function (\$ports) { \$ports[] = $API_PORT; return \$ports; });
add_filter('pre_wp_mail', '__return_false');
define('REHEARSAL_GATE_DIR', '$R/gate');
require_once '$HERE/fixture-gate.php';
PHP
fx "$PHP" -d memory_limit=512M "$HERE/wp.php" "$S" install

# 4b. Serve the site (health checks and core's loopback requests need a reachable site).
REHEARSAL_SITE="$S" REHEARSAL_GATE_DIR="$R/gate" PHP_CLI_SERVER_WORKERS=4 \
  launch "$R/wpserver.pid" "$R/wpserver.log" "$PHP" -S "127.0.0.1:$WP_HTTP_PORT" -t "$S" "$HERE/wp-router.php"
launch "$R/socat-wp.pid" "$R/socat-wp.log" socat "OPENSSL-LISTEN:$WP_PORT,bind=127.0.0.1,reuseaddr,fork,cert=$R/tls.pem,verify=0" "TCP:127.0.0.1:$WP_HTTP_PORT"

# 5. Wrappers, seed (customers, website, operators with MFA), pairing through the real plugin pairing service.
cat > "$R/s.sh" <<SH
#!/usr/bin/env bash
cd "$R/server" && exec env -i PATH="\$PATH" HOME="$R/home" LANG=C.UTF-8 TMPDIR="$R/tmp" \${LD_LIBRARY_PATH:+LD_LIBRARY_PATH="\$LD_LIBRARY_PATH"} "$PHP" "$HERE/server.php" "$R/server" "\$@"
SH
cat > "$R/w.sh" <<SH
#!/usr/bin/env bash
exec env -i PATH="\$PATH" HOME="$R/home" LANG=C.UTF-8 TMPDIR="$R/tmp" \${LD_LIBRARY_PATH:+LD_LIBRARY_PATH="\$LD_LIBRARY_PATH"} "$PHP" -d memory_limit=1024M "$HERE/wp.php" "$S" "\$@" 2> >(grep -v -E 'Deprecated|^\$' >&2)
SH
chmod +x "$R/s.sh" "$R/w.sh"
sleep 2
CODE="$("$R/s.sh" seed | tail -1)"
"$R/w.sh" pair "$CODE"
"$R/w.sh" heartbeat
if [ "$PROFILE" = operator-restore ]; then
  "$R/s.sh" seed-support > /dev/null
  echo "operator-restore fixture ready in $R (live restore, remediation and operator downloads all OFF in the fixture .env; support operator and owner seeded)"
else
  echo "fixture ready in $R (remediation ON in the fixture .env only; quarantine dir $R/quarantine, outside the web root $S)"
fi
