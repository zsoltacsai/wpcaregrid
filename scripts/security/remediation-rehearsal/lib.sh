# Shared helpers for the remediation rehearsal scripts (docs/REMEDIATION_REHEARSAL.md). Requires REHEARSAL_DIR.
R="${REHEARSAL_DIR:?set REHEARSAL_DIR}"
case "$R" in *rehearsal*) ;; *) echo "REHEARSAL_DIR must contain the word 'rehearsal'" >&2; exit 2;; esac
[ -f "$R/env.sh" ] && . "$R/env.sh"
# Matrix scripts need a built fixture (setup.sh sources this file before the fixture exists, so only they check).
require_fixture() { [ -x "$R/s.sh" ] && [ -x "$R/w.sh" ] || { echo "no fixture in $R: run setup.sh first" >&2; exit 2; }; }

# Fixture ports (loopback only). Different from the Connector update rehearsal so both can coexist.
API_PORT=8543      # TLS (socat) in front of Laravel
API_HTTP_PORT=8427 # php -S Laravel
WP_PORT=8544       # TLS (socat) in front of WordPress
WP_HTTP_PORT=8429  # php -S WordPress

# Every fixture process starts from an EMPTY environment plus this explicit allowlist (never the operator's shell):
# Laravel's dotenv does not override variables that already exist, so an exported BACKUP_S3_*, BACKUP_SFTP_*,
# CACHE_STORE, REDIS_*, QUEUE_CONNECTION, MAIL_*, STRIPE_*, AWS_* ... would otherwise win over the fixture .env.
# Only these names pass through (the fixture's own wiring); HOME and TMPDIR point inside $R.
FX_PASS="REHEARSAL_SERVER REHEARSAL_SITE REHEARSAL_GATE_DIR PHP_CLI_SERVER_WORKERS APP_ENV CAREGRID_DEPLOYMENT_ENV"
_fx_build() {
  local n; FXA=(PATH="$PATH" HOME="$R/home" LANG=C.UTF-8 TMPDIR="$R/tmp")
  [ -n "${LD_LIBRARY_PATH:-}" ] && FXA+=(LD_LIBRARY_PATH="$LD_LIBRARY_PATH")
  for n in $FX_PASS; do [ -n "${!n:-}" ] && FXA+=("$n=${!n}"); done
  mkdir -p "$R/home" "$R/tmp"
}
fx() { _fx_build; env -i "${FXA[@]}" "$@"; }

# set/replace KEY=VALUE in the Laravel fixture .env (each request reloads it while no config cache exists)
server_env() {
  if grep -q "^$1=" "$R/server/.env"; then sed -i "s|^$1=.*|$1=$2|" "$R/server/.env"; else echo "$1=$2" >> "$R/server/.env"; fi
}
server_env_unset() { sed -i "/^$1=/d" "$R/server/.env"; }

# Run a command with the fixture's Laravel environment only (empty environment + allowlist, see fx).
artisan() { (cd "$R/server" && fx "$PHP" artisan "$@"); }

# launch PIDFILE LOGFILE cmd...: detached; the pid file holds the PID of the final process.
launch() { local pidfile="$1" log="$2"; shift 2; _fx_build; setsid sh -c 'echo $$ > "$0"; exec "$@"' "$pidfile" env -i "${FXA[@]}" "$@" > "$log" 2>&1 < /dev/null & }
stop_pid() { [ -f "$1" ] && { pkill -P "$(cat "$1")" 2>/dev/null; kill "$(cat "$1")" 2>/dev/null; rm -f "$1"; }; return 0; }

# --- Operator console over HTTPS (real login: password + TOTP; real CSRF; real routes and middleware) ---
API="https://localhost:$API_PORT"
_curl() { curl -s --cacert "$R/tls.crt" "$@"; }
_token() { grep -o 'name="_token" value="[^"]*"' | head -1 | sed 's/.*value="//;s/"$//'; }
# op_login NAME: sign in as fixture operator NAME (remediator|reviewer); cookie jar $R/jar-NAME
op_login() {
  local name="$1" jar="$R/jar-$1" email pw tok code
  rm -f "$jar"
  email="$(jq -r ".$name.email" "$R/operators.json")"; pw="$(jq -r ".$name.password" "$R/operators.json")"
  tok="$(_curl -c "$jar" -b "$jar" "$API/operator/login" | _token)"
  _curl -c "$jar" -b "$jar" -o /dev/null --data-urlencode "_token=$tok" --data-urlencode "email=$email" --data-urlencode "password=$pw" "$API/operator/login"
  tok="$(_curl -c "$jar" -b "$jar" "$API/operator/mfa" | _token)"
  code="$("$R/s.sh" totp "$name")"
  _curl -c "$jar" -b "$jar" -o /dev/null -w '%{http_code} %{redirect_url}\n' --data-urlencode "_token=$tok" --data-urlencode "code=$code" "$API/operator/mfa"
}
# op_post NAME PATH [curl --data args...]: POST a console form with a fresh CSRF token from the website's security page
# (or from /operator/websites/<uuid>/<OP_FORM_PAGE> when OP_FORM_PAGE is set; empty = the website page itself).
# Prints "<http status> <flash text or ->" (the flash is read from the page the redirect leads to).
op_post() {
  local name="$1" path="$2" jar="$R/jar-$1" tok code loc flash; shift 2
  local page="/operator/websites/$WEBSITE_UUID${OP_FORM_PAGE-/security}"
  tok="$(_curl -c "$jar" -b "$jar" "$API$page" | _token)"
  read -r code loc < <(_curl -c "$jar" -b "$jar" -o /dev/null -w '%{http_code} %{redirect_url}\n' -H "Referer: $API$page" \
    --data-urlencode "_token=$tok" "$@" "$API$path")
  flash="-"
  if [ "$code" = 302 ] && [ -n "$loc" ]; then
    flash="$(_curl -c "$jar" -b "$jar" "$loc" | php -r '$h=stream_get_contents(STDIN); if (preg_match("#<[^>]+role=\"(?:alert|status)\"[^>]*>(.*?)</p>#s",$h,$m)) echo trim(preg_replace("/\s+/"," ",strip_tags(html_entity_decode($m[1]))));')"
    [ -z "$flash" ] && flash="(redirect $(sed "s#$API##" <<<"$loc"))"
  fi
  echo "$code $flash"
}
# owner_login: sign in as the fixture owner (password + TOTP) on the Owner Admin; cookie jar $R/jar-owner
owner_login() {
  local jar="$R/jar-owner" tok code
  rm -f "$jar"
  tok="$(_curl -c "$jar" -b "$jar" "$API/owner/login" | _token)"
  _curl -c "$jar" -b "$jar" -o /dev/null --data-urlencode "_token=$tok" --data-urlencode "email=$(jq -r .owner.email "$R/operators.json")" --data-urlencode "password=$(jq -r .owner.password "$R/operators.json")" "$API/owner/login"
  tok="$(_curl -c "$jar" -b "$jar" "$API/owner/mfa" | _token)"
  code="$("$R/s.sh" totp owner)"
  _curl -c "$jar" -b "$jar" -o /dev/null -w '%{http_code} %{redirect_url}\n' --data-urlencode "_token=$tok" --data-urlencode "code=$code" "$API/owner/mfa"
}
# Run the Laravel queue (TransferBackup etc.) until empty, as the production workers would.
pump_queue() { artisan queue:work database --queue=backups,default --stop-when-empty --timeout=600 -q >> "$R/worker.log" 2>&1; }
# One Connector poll (as WP-Cron runs it), then the server queue; repeat until the site has no pending jobs.
# WP_WRAPPER selects another WordPress driver (the operator-assisted restore target) than the fixture's own w.sh.
settle() {
  local i
  for i in $(seq 1 "${1:-30}"); do
    "${WP_WRAPPER:-$R/w.sh}" heartbeat > /dev/null
    "${WP_WRAPPER:-$R/w.sh}" poll >> "$R/poll.log"
    pump_queue
    [ "$("$R/s.sh" pending-jobs | jq '.pending + .queue')" = 0 ] && return 0
  done
  echo "settle: still pending after ${1:-30} rounds" >&2; return 1
}

# --- Assertions for the matrix scripts: one JSON line in $LAST; PASS/FAIL counters ---
PASS=0; FAIL=0
LAST="$R/last.json"
step() { printf '\n## %s\n' "$*"; }
note() { printf '   %s\n' "$*"; }
run() { printf '$ %s\n' "$(sed "s#$R#\$R#g; s#$HERE/##g" <<<"$*")"; "$@" > "$R/last.out" 2>&1; tail -1 "$R/last.out" > "$LAST"; sed "s#$R#\$R#g" "$LAST" | cut -c1-600; }
expect() { # expect "description" 'jq boolean expression over $LAST'
  if jq -e "$2" "$LAST" > /dev/null 2>&1; then PASS=$((PASS+1)); echo "  PASS  $1"; else FAIL=$((FAIL+1)); echo "  FAIL  $1   [$2]"; tail -3 "$R/last.out" | cut -c1-300 | sed "s#$R#\$R#g; s/^/  | /"; fi
}
expect_eq() { # expect_eq "description" actual wanted
  if [ "$2" = "$3" ]; then PASS=$((PASS+1)); echo "  PASS  $1 ($2)"; else FAIL=$((FAIL+1)); echo "  FAIL  $1 (got '$2', want '$3')"; fi
}
post() { local out; printf '$ POST %s %s\n' "$2" "$(sed 's/--data-urlencode //g' <<<"${*:3}")"; out="$(op_post "$@")"; echo "$out"; echo "{\"http\":${out%% *},\"flash\":$(jq -Rn --arg f "${out#* }" '$f')}" > "$LAST"; }
audit_since() { "$R/s.sh" audit "$1" > "$LAST"; jq -c '[.events[] | .event + (if .code then ":" + .code else "" end)]' "$LAST"; }
smoke() { # fixture HTTP smoke of the public site (NOT the product's functional verification)
  local h r l; h="$(_curl -o /dev/null -w '%{http_code}' "https://localhost:$WP_PORT/")"; r="$(_curl -o /dev/null -w '%{http_code}' "https://localhost:$WP_PORT/wp-json/")"; l="$(_curl -o /dev/null -w '%{http_code}' "https://localhost:$WP_PORT/wp-login.php")"
  echo "{\"home\":$h,\"rest\":$r,\"login\":$l}" > "$LAST"; cat "$LAST"
}
health_check() { # the operator's site check (inventory + SITE_HEALTH through the Connector), then Unified Site Health
  post remediator "/operator/websites/$WEBSITE_UUID/compatibility-check" > /dev/null; settle > /dev/null; run "$R/s.sh" health
}
