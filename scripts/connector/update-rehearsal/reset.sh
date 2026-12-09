#!/usr/bin/env bash
# Put the WordPress fixture back to the committed installed Connector (fixture pin only), keep the pairing,
# clear the update state, and restore the default conditions (kill switch ON, rollout all, proxy pass).
R="${REHEARSAL_DIR:?set REHEARSAL_DIR}"
P="$R/wp/wp-content/plugins/wp-caregrid-connector"
rm -rf "$P"; cp -r "$R/pristine/wordpress/wp-caregrid-connector" "$P"
printf '{"keys":["%s"]}\n' "$(cat "$R/throwaway.pub")" > "$P/update-keys.json"
rm -f "$(php -r 'require $argv[1]; echo ABSPATH;' "$R/wp/wp-config.php")/.maintenance"
unset REHEARSAL_FS_METHOD
"$R/w.sh" activate >/dev/null; "$R/w.sh" clear-update-state >/dev/null; "$R/w.sh" set-option automatic_updates true >/dev/null
"$R/w.sh" drop-lease >/dev/null; "$R/w.sh" clear-jobs >/dev/null; "$R/w.sh" clear-backup-runs >/dev/null
"$R/s.sh" clear-jobs >/dev/null; "$R/s.sh" clear-backups >/dev/null
echo pass > "$R/proxy-mode"
. "$(dirname "$0")/lib.sh"; server_env CONNECTOR_UPDATE_ENABLED true; server_env CONNECTOR_UPDATE_ROLLOUT all; server_env_unset CONNECTOR_UPDATE_MIN_VERSION
"$R/w.sh" heartbeat >/dev/null
