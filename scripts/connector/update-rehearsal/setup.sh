#!/usr/bin/env bash
# Isolated Connector update rehearsal fixture (docs/CONNECTOR_UPDATE_REHEARSAL.md).
# Everything lives under $REHEARSAL_DIR (default: a new directory under $TMPDIR). Nothing here
# touches production, staging or a real site; keys are generated here and never leave it.
#   setup.sh        build the fixture (Laravel copy at version N+1, WordPress with Connector N)
#   teardown.sh     stop the listeners
# Requires: php (sodium, zip, pdo_sqlite), composer deps installed in the repo root and wordpress/,
# openssl, socat, git.
set -euo pipefail
# Never let exported DB_* / APP_* variables redirect the fixture (Laravel gives exported variables priority over .env).
unset DB_CONNECTION DB_DATABASE DB_HOST DB_PORT DB_USERNAME DB_PASSWORD DB_URL APP_ENV APP_KEY APP_URL CAREGRID_DEPLOYMENT_ENV
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
R="${REHEARSAL_DIR:-${TMPDIR:-/tmp}/connector-update-rehearsal}"
case "$R" in *rehearsal*) ;; *) echo "REHEARSAL_DIR must contain the word 'rehearsal'" >&2; exit 2;; esac
[ -e "$R/server" ] && { echo "$R already exists; run teardown.sh and remove it first" >&2; exit 2; }
mkdir -p "$R"
printf 'R=%q\nHERE=%q\nREPO=%q\n' "$R" "$HERE" "$REPO" > "$R/env.sh"

# launch PIDFILE LOGFILE cmd...: detached; the pid file holds the PID of the final process (setsid forks when
# it is a process group leader, so $! is not reliable), which teardown.sh and wpserver.sh stop.
launch() { local pidfile="$1" log="$2"; shift 2; setsid sh -c 'echo $$ > "$0"; exec "$@"' "$pidfile" "$@" > "$log" 2>&1 < /dev/null & }

installed="$(php -r 'echo json_decode(file_get_contents($argv[1]), true)["version"];' "$REPO/wordpress/wp-caregrid-connector/release.json")"
target="$(php -r '[$a,$b,$c]=explode(".", $argv[1]); echo "$a.$b.".($c + 1);' "$installed")"
echo "installed Connector $installed, throw-away release $target"

# 1. Throw-away keys (never the Owner key; never committed).
php "$REPO/scripts/connector/keygen.php" "$R/throwaway.key" > "$R/throwaway.pub"
php "$REPO/scripts/connector/keygen.php" "$R/wrongkey.key" > "$R/wrong.pub"
cp "$R/wrongkey.key" "$R/proxy-wrongkey.key"

# 2. Laravel copy of the committed source with the target version and the throw-away pin (local commit only).
git -C "$REPO" worktree add --detach "$R/server" HEAD -q
ln -s "$REPO/vendor" "$R/server/vendor"
(
  cd "$R/server"
  printf '{"keys":["%s"]}\n' "$(cat "$R/throwaway.pub")" > wordpress/wp-caregrid-connector/update-keys.json
  sed -i "s/\"version\": \"$installed\"/\"version\": \"$target\"/" wordpress/wp-caregrid-connector/release.json
  sed -i "s/^\( \* Version:  *\)$installed/\1$target/" wordpress/wp-caregrid-connector/wp-caregrid-connector.php
  git checkout -q -b rehearsal-fixture-local
  git -c user.name=fixture -c user.email=fixture@invalid commit -qam "fixture: $target throw-away pin (local only, never pushed)"
  touch "$R/laravel.sqlite"
  cat > .env <<ENV
APP_NAME=rehearsal
APP_ENV=testing
CAREGRID_DEPLOYMENT_ENV=testing
MARKETING_RELEASE_ENFORCEMENT_MODE=testing
APP_KEY=base64:$(php -r 'echo base64_encode(random_bytes(32));')
APP_DEBUG=true
APP_URL=https://localhost:8443
DB_CONNECTION=sqlite
DB_DATABASE=$R/laravel.sqlite
SESSION_DRIVER=array
CACHE_STORE=array
QUEUE_CONNECTION=sync
MAIL_MAILER=array
CONNECTOR_REQUIRE_HTTPS=true
CONNECTOR_UPDATE_ENABLED=false
CONNECTOR_UPDATE_ROLLOUT=all
ENV
  php artisan migrate --force -q
  php artisan connector:package | tail -1
  php artisan connector:sign "$R/throwaway.key"
)

# 3. TLS: throw-away self-signed cert; socat terminates TLS in front of the tamper proxy and Laravel.
openssl req -x509 -newkey rsa:2048 -nodes -keyout "$R/tls.key" -out "$R/tls.crt" -days 2 \
  -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" 2>/dev/null
cat "$R/tls.key" "$R/tls.crt" > "$R/tls.pem"; chmod 600 "$R/tls.key" "$R/tls.pem"
echo pass > "$R/proxy-mode"
export REHEARSAL_SERVER="$R/server" REHEARSAL_DIR="$R" PHP_CLI_SERVER_WORKERS=4
APP_ENV=testing CAREGRID_DEPLOYMENT_ENV=testing launch "$R/laravel.pid" "$R/laravel.log" php -S 127.0.0.1:8317 -t "$R/server/public" "$HERE/router.php"
launch "$R/proxy.pid" "$R/proxy.log" php -S 127.0.0.1:8318 "$HERE/proxy.php"
launch "$R/socat.pid" "$R/socat.log" socat "OPENSSL-LISTEN:8443,bind=127.0.0.1,reuseaddr,fork,cert=$R/tls.pem,verify=0" TCP:127.0.0.1:8318

# 4. WordPress: core from wordpress/vendor (read-only), SQLite, the *committed* Connector $installed with
#    ONLY update-keys.json replaced by the throw-away public key, and a mu-plugin that trusts the throw-away CA.
CORE="$REPO/wordpress/vendor/johnpbloch/wordpress-core"
W="$R/wp"
mkdir -p "$W"/database "$W"/wp-content/{plugins,mu-plugins,uploads,themes} "$R/pristine"
cp "$REPO/wordpress/vendor/aaemnnosttv/wp-sqlite-db/src/db.php" "$W/wp-content/db.php"
cp -r "$CORE/wp-content/themes/twentytwentyfive" "$W/wp-content/themes/"
git -C "$REPO" archive HEAD wordpress/wp-caregrid-connector | tar -x -C "$R/pristine"
cp -r "$R/pristine/wordpress/wp-caregrid-connector" "$W/wp-content/plugins/"
printf '{"keys":["%s"]}\n' "$(cat "$R/throwaway.pub")" > "$W/wp-content/plugins/wp-caregrid-connector/update-keys.json"
cat > "$W/wp-config.php" <<PHP
<?php
define('ABSPATH', '$CORE/');
define('WP_CONTENT_DIR', '$W/wp-content');
define('WP_CONTENT_URL', 'https://localhost:8444/wp-content');
define('DB_DIR', '$W/database/'); define('DB_FILE', 'wp.sqlite');
define('DB_NAME', 'wordpress'); define('DB_USER', ''); define('DB_PASSWORD', ''); define('DB_HOST', ''); define('DB_CHARSET', 'utf8'); define('DB_COLLATE', '');
foreach (['AUTH_KEY','SECURE_AUTH_KEY','LOGGED_IN_KEY','NONCE_KEY','AUTH_SALT','SECURE_AUTH_SALT','LOGGED_IN_SALT','NONCE_SALT'] as \$s) { define(\$s, 'rehearsal-'.strtolower(\$s)); }
define('WP_DEBUG', true); define('WP_DEBUG_DISPLAY', false); define('WP_DEBUG_LOG', '$W/debug.log');
define('FS_METHOD', getenv('REHEARSAL_FS_METHOD') ?: 'direct');
define('DISABLE_WP_CRON', true);
define('WP_DEFAULT_THEME', 'twentytwentyfive');
define('WP_CAREGRID_API_URL', 'https://localhost:8443/api/v1/connector');
\$GLOBALS['table_prefix'] = 'wp_';
if (! function_exists('wp_mail')) { function wp_mail(...\$a): bool { return true; } }
if (PHP_SAPI === 'cli') {
    \$_SERVER['HTTP_HOST'] = 'localhost:8444'; \$_SERVER['SERVER_NAME'] = 'localhost'; \$_SERVER['SERVER_PORT'] = '8444'; \$_SERVER['HTTPS'] = 'on';
    \$_SERVER['REQUEST_URI'] = '/'; \$_SERVER['REQUEST_METHOD'] = 'GET'; \$_SERVER['SERVER_PROTOCOL'] = 'HTTP/1.1'; \$_SERVER['REMOTE_ADDR'] = '127.0.0.1';
}
PHP
cat > "$W/wp-content/mu-plugins/rehearsal.php" <<PHP
<?php
// FIXTURE ONLY: trust the throw-away local CA and let WordPress's safe-HTTP checks reach the loopback API origin.
add_filter('http_request_args', function (\$a) { \$a['sslcertificates'] = '$R/tls.crt'; return \$a; }, 5);
add_filter('http_request_host_is_external', function (\$e, \$host) { return \$host === 'localhost' ? true : \$e; }, 10, 2);
add_filter('http_allowed_safe_ports', function (\$ports) { \$ports[] = 8443; return \$ports; });
PHP
cat > "$W/install.php" <<'PHP'
<?php
require __DIR__.'/wp-config.php';
define('WP_INSTALLING', true);
require ABSPATH.'wp-settings.php';
require_once ABSPATH.'wp-admin/includes/upgrade.php';
require_once ABSPATH.'wp-admin/includes/plugin.php';
wp_install('Rehearsal Site', 'admin', 'admin@site.example', false, '', wp_generate_password(32));
update_option('home', 'https://localhost:8444'); update_option('siteurl', 'https://localhost:8444');
$r = activate_plugin('wp-caregrid-connector/wp-caregrid-connector.php');
echo is_wp_error($r) ? 'ACTIVATE FAIL '.$r->get_error_message() : 'WP '.get_bloginfo('version').' installed; connector active', "\n";
PHP
php -d memory_limit=512M "$W/install.php" 2>&1 | tail -1

# 4b. Serve the WordPress site itself (core's post-update loopback check needs a reachable site).
REHEARSAL_WP_DIR="$W" launch "$R/wpserver.pid" "$R/wpserver.log" php -S 127.0.0.1:8319 -t "$CORE" "$HERE/wp-router.php"
launch "$R/socat-wp.pid" "$R/socat-wp.log" socat "OPENSSL-LISTEN:8444,bind=127.0.0.1,reuseaddr,fork,cert=$R/tls.pem,verify=0" TCP:127.0.0.1:8319

# 5. Helper wrappers and pairing through the real plugin pairing service over real HTTPS.
cat > "$R/s.sh" <<SH
#!/usr/bin/env bash
exec php "$HERE/server.php" "$R/server" "\$@"
SH
cat > "$R/w.sh" <<SH
#!/usr/bin/env bash
exec php -d memory_limit=512M "$HERE/wp.php" "$R/wp" "\$@" 2> >(grep -v Deprecated >&2)
SH
chmod +x "$R/s.sh" "$R/w.sh"
sleep 2
CODE="$("$R/s.sh" seed | tail -1)"
"$R/w.sh" pair "$CODE"
"$R/w.sh" status
echo "fixture ready in $R (installed $installed, offered $target, kill switch OFF)"
