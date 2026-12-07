# Shared helpers for the rehearsal scripts. Requires REHEARSAL_DIR.
R="${REHEARSAL_DIR:?set REHEARSAL_DIR}"
server_env() { # set/replace KEY=VALUE in the Laravel fixture .env (each request reloads it; no config cache)
  if grep -q "^$1=" "$R/server/.env"; then sed -i "s|^$1=.*|$1=$2|" "$R/server/.env"; else echo "$1=$2" >> "$R/server/.env"; fi
}
server_env_unset() { sed -i "/^$1=/d" "$R/server/.env"; }
j() { jq -c "$@"; }
