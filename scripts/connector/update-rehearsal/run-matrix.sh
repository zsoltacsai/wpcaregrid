#!/usr/bin/env bash
# Runs the whole rehearsal matrix against the fixture built by setup.sh and prints a log with
# PASS/FAIL per assertion. Usage: REHEARSAL_DIR=/path/to/dir ./run-matrix.sh | tee matrix.log
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/lib.sh"
PASS=0; FAIL=0
step() { printf '\n## %s\n' "$*"; }
LAST="$(mktemp)"; FULL="$(mktemp)"
run() { printf '$ %s\n' "${*##*/}"; "$@" > "$FULL" 2>&1; tail -1 "$FULL" > "$LAST"; cat "$LAST"; }
expect() { # expect "description" 'jq boolean expression' (JSON of the last run on stdin file)
  if jq -e "$2" "$LAST" >/dev/null 2>&1; then PASS=$((PASS+1)); echo "  PASS  $1"; else FAIL=$((FAIL+1)); echo "  FAIL  $1   [$2]"; echo "  --- last command output (tail):"; tail -5 "$FULL" | cut -c1-300 | sed 's/^/  | /'; fi
}
reset() { "$HERE/reset.sh" >/dev/null 2>&1; }
cron() { run "$R/w.sh" cron-update; }
reset
INSTALLED="$(jq -r .version "$R/pristine/wordpress/wp-caregrid-connector/release.json")"; TARGET="$(jq -r .version "$R/server/wordpress/wp-caregrid-connector/release.json")"
# (the rehearsal commands print one JSON line; the temp files above hold their full output)
echo "# Connector update rehearsal: installed $INSTALLED, throw-away release $TARGET, $(date -u +%FT%TZ)"

step "A1 kill switch OFF: no offer, no automatic update, an old capability URL stops working"
reset
M="$("$R/w.sh" release)"; URL="$(jq -r .release.download_url <<<"$M")"
echo "release metadata while ON: $(jq -c '.release | .download_url="<redacted>" | .signature=(.signature[0:12]+"…")' <<<"$M")"
code() { curl -s --cacert "$R/tls.crt" -o /dev/null -w '%{http_code}' "$1"; }
echo "download with the URL while ON: HTTP $(code "$URL")"
server_env CONNECTOR_UPDATE_ENABLED false
run "$R/w.sh" check; expect "not offered" '.offered==false'
run "$R/w.sh" auto; expect "no automatic decision to update" '.item==false'
echo "previously issued URL after switching OFF: HTTP $(code "$URL")"; [ "$(code "$URL")" = 403 ] && { PASS=$((PASS+1)); echo "  PASS  old URL refused (403)"; } || { FAIL=$((FAIL+1)); echo "  FAIL  old URL not refused"; }
for v in off no disabled "" maybe; do server_env CONNECTOR_UPDATE_ENABLED "$v"; run "$R/w.sh" check; expect "kill switch value '$v' keeps it off" '.offered==false'; done
server_env CONNECTOR_UPDATE_ENABLED true

step "A2 rollout policy and minimum installed version"
for v in disabled percentage:10 ""; do server_env CONNECTOR_UPDATE_ROLLOUT "$v"; run "$R/w.sh" check; expect "rollout '$v' refuses" '.offered==false'; done
server_env CONNECTOR_UPDATE_ROLLOUT all
server_env CONNECTOR_UPDATE_MIN_VERSION 9.9.9; run "$R/w.sh" check; expect "installed version below CONNECTOR_UPDATE_MIN_VERSION refuses" '.offered==false'
server_env CONNECTOR_UPDATE_MIN_VERSION 0.4.10; run "$R/w.sh" check; expect "installed >= minimum offers" '.offered==true'
server_env_unset CONNECTOR_UPDATE_MIN_VERSION

step "A3 offer and signed download route (kill switch ON, rollout all)"
reset
run "$R/w.sh" check; expect "offered $TARGET with autoupdate flag" ".offered==true and .new_version==\"$TARGET\" and .autoupdate==true"
M="$("$R/w.sh" release)"; URL="$(jq -r .release.download_url <<<"$M")"
curl -s --cacert "$R/tls.crt" -D "$R/hdr" -o "$R/dl.zip" "$URL"
echo "download: HTTP $(head -1 "$R/hdr" | cut -d' ' -f2); $(grep -i '^content-type' "$R/hdr" | tr -d '\r'); $(grep -i '^cache-control' "$R/hdr" | tr -d '\r')"
[ "$(sha256sum "$R/dl.zip" | cut -d' ' -f1)" = "$(jq -r .release.sha256 <<<"$M")" ] && { PASS=$((PASS+1)); echo "  PASS  downloaded bytes match the signed SHA-256"; } || { FAIL=$((FAIL+1)); echo "  FAIL  hash mismatch"; }
[ "$(stat -c %s "$R/dl.zip")" = "$(jq -r .release.size_bytes <<<"$M")" ] && { PASS=$((PASS+1)); echo "  PASS  downloaded size equals size_bytes"; } || { FAIL=$((FAIL+1)); echo "  FAIL  size mismatch"; }
[ "$(code "${URL}0")" = 403 ] && { PASS=$((PASS+1)); echo "  PASS  altered signature refused (403)"; } || { FAIL=$((FAIL+1)); echo "  FAIL  altered signature accepted"; }
[ "$(code "${URL%%\?*}")" = 403 ] && { PASS=$((PASS+1)); echo "  PASS  unsigned URL refused (403)"; } || { FAIL=$((FAIL+1)); echo "  FAIL  unsigned URL accepted"; }
[ "$(code "$(sed 's/version=[^&]*/version=0.0.1/' <<<"$URL")")" = 403 ] && { PASS=$((PASS+1)); echo "  PASS  URL with another version refused (403)"; } || { FAIL=$((FAIL+1)); echo "  FAIL  version rewrite not refused"; }
[ "$(curl -s --cacert "$R/tls.crt" -o /dev/null -w '%{http_code}' -H 'Authorization: Bearer x' "https://localhost:8443/api/v1/connector/release")" != 200 ] && { PASS=$((PASS+1)); echo "  PASS  release metadata refuses a bad bearer"; } || { FAIL=$((FAIL+1)); echo "  FAIL  metadata open to bad bearer"; }

step "B background auto-update (WP_Automatic_Updater in cron) -> install -> version confirmation"
reset
run "$R/s.sh" inspect; expect "server sees $INSTALLED" ".connector_version==\"$INSTALLED\""
cron; expect "attempt STARTED recorded for $TARGET" ".connector_update.result==\"STARTED\" and .connector_update.target_version==\"$TARGET\""
expect "new files installed ($TARGET header)" ".installed_header_version==\"$TARGET\""
expect "plugin still active after the cron update" '.active==true'
expect "core maintenance marker removed" '.core_maintenance_file==false'
run "$R/w.sh" status; expect "next plugin load runs $TARGET and confirms INSTALLED" ".version==\"$TARGET\" and .connector_update.result==\"INSTALLED\""
expect "lease released, no download dir left" '.lease_row_present==false and (.download_dirs_left|length)==0'
run "$R/w.sh" heartbeat; run "$R/s.sh" inspect
expect "server heartbeat shows $TARGET with INSTALLED" ".connector_version==\"$TARGET\" and .update_status.result==\"INSTALLED\" and .update_status.target_version==\"$TARGET\""
run "$R/w.sh" check; expect "no further offer once current" '.offered==false'
server_env CONNECTOR_UPDATE_ENABLED false
run "$R/w.sh" check; expect "kill switch OFF again: nothing offered" '.offered==false'
server_env CONNECTOR_UPDATE_ENABLED true

step "B2 manual path (admin 'Update now', not cron)"
reset
run "$R/w.sh" upgrade; expect "core upgrader installs it" '.result=="true"'
run "$R/w.sh" activate
run "$R/w.sh" status; expect "next load confirms INSTALLED at $TARGET" ".version==\"$TARGET\" and .connector_update.result==\"INSTALLED\""

step "C1-C3 client-side integrity refusals with HONEST server metadata (tamper proxy)"
for mode in tamper-zip truncate-zip oversize-zip; do
  reset; echo "$mode" > "$R/proxy-mode"; echo "proxy mode: $mode"
  cron; expect "$mode: refused, status not INSTALLED" '.connector_update.result as $r | ($r=="INTEGRITY_FAILED" or $r=="FAILED")'
  expect "$mode: still on $INSTALLED" ".installed_header_version==\"$INSTALLED\" and .active==true and .core_maintenance_file==false"
  run "$R/w.sh" status; expect "$mode: lease released, no leftover download dir" '.lease_row_present==false and (.download_dirs_left|length)==0'
  run "$R/w.sh" heartbeat >/dev/null; run "$R/s.sh" inspect; expect "$mode: server reports the failure" '.update_status.result!="INSTALLED" and .connector_version!=null'
done
echo pass > "$R/proxy-mode"

step "C4-C8 client refuses unacceptable metadata (nothing is offered, nothing is downloaded)"
for mode in wrong-key-sig strip-sig bad-size redirect-host http-url; do
  reset; echo "$mode" > "$R/proxy-mode"
  run "$R/w.sh" check; expect "$mode: not offered by the plugin" '.offered==false'
  cron; expect "$mode: cron update does not install" ".installed_header_version==\"$INSTALLED\""
done
echo pass > "$R/proxy-mode"

step "C9 server-side signature gates (wrong key / missing signature / stale package)"
SIG="$R/server/storage/app/private/connector/wp-caregrid-connector-$TARGET.zip.signature"; cp "$SIG" "$R/sig.bak"
reset
php -r '$k=base64_decode(trim(file_get_contents($argv[1])),true); $j=json_decode(file_get_contents($argv[2]),true); [$a,$b,$c,$d]=[$argv[3],$argv[4],$argv[5],$argv[6]]; echo base64_encode(sodium_crypto_sign_detached("wpcaregrid-connector\n$a\n$b\n$d",$k)),"\n";' \
  "$R/wrongkey.key" /dev/null "$TARGET" "$(sha256sum "$R/server/storage/app/private/connector/wp-caregrid-connector-$TARGET.zip" | cut -d' ' -f1)" x "$(stat -c %s "$R/server/storage/app/private/connector/wp-caregrid-connector-$TARGET.zip")" > "$SIG"
run "$R/w.sh" check; expect "signature from a key that is not pinned: no offer" '.offered==false'
rm -f "$SIG"; run "$R/w.sh" check; expect "missing .signature: no offer" '.offered==false'
cp "$R/sig.bak" "$SIG"; run "$R/w.sh" check; expect "signature restored: offered again" '.offered==true'
ZIP="$R/server/storage/app/private/connector/wp-caregrid-connector-$TARGET.zip"; cp "$ZIP" "$R/zip.bak"; printf 'x' | dd of="$ZIP" bs=1 seek=100 conv=notrunc 2>/dev/null
run "$R/w.sh" check; expect "server ZIP altered after signing: no offer" '.offered==false'
cp "$R/zip.bak" "$ZIP"; run "$R/w.sh" check; expect "ZIP restored: offered again" '.offered==true'

step "D1 lease held by another poller / job running / backup in progress / maintenance (site-side deferral)"
reset; run "$R/w.sh" hold-lease; cron
expect "poll lease held: deferred BUSY, not installed" ".connector_update.result==\"BUSY\" and .installed_header_version==\"$INSTALLED\""
run "$R/w.sh" status; expect "foreign lease is left alone" '.lease_row_present==true'
reset; run "$R/w.sh" begin-job; cron
expect "job in progress: BUSY" ".connector_update.result==\"BUSY\" and .installed_header_version==\"$INSTALLED\""
reset; run "$R/w.sh" backup-run 10; cron
expect "fresh backup-run record: BUSY" ".connector_update.result==\"BUSY\" and .installed_header_version==\"$INSTALLED\""
reset; run "$R/w.sh" backup-run 1200; cron
expect "backup-run record older than the 900 s lease TTL no longer defers" ".installed_header_version==\"$TARGET\""

step "D2 server-side deferral (job delivered / backup running) withholds the offer"
reset; run "$R/s.sh" delivered-job; run "$R/w.sh" check; expect "delivered job: no offer" '.offered==false'
"$R/s.sh" clear-jobs >/dev/null
for st in queued running uploading verifying; do reset; "$R/s.sh" backup-running "$st" >/dev/null; run "$R/w.sh" check; expect "backup $st: no offer" '.offered==false'; done
reset; "$R/s.sh" backup-running verified >/dev/null; run "$R/w.sh" check; expect "a verified (finished) backup does not defer" '.offered==true'
reset

step "E FTP/SSH-style filesystem refuses (no credentials requested)"
reset; export REHEARSAL_FS_METHOD=ftpext
run "$R/w.sh" status; expect "blocked reason FILESYSTEM_NOT_DIRECT" '.blocked=="FILESYSTEM_NOT_DIRECT"'
run "$R/w.sh" auto; expect "no automatic decision" '.auto_update_plugin==false'
cron; expect "cron update refuses and installs nothing" ".installed_header_version==\"$INSTALLED\""
run "$R/w.sh" upgrade >/dev/null; run "$R/w.sh" status; expect "manual updater path also refused" ".version==\"$INSTALLED\""
unset REHEARSAL_FS_METHOD

step "F opt-out preference"
reset; run "$R/w.sh" set-option automatic_updates false
run "$R/w.sh" status; expect "blocked reason OPTED_OUT" '.blocked=="OPTED_OUT" and .automatic_updates==false'
run "$R/w.sh" auto; expect "no automatic decision" '.auto_update_plugin==false'
cron; expect "cron update installs nothing" ".installed_header_version==\"$INSTALLED\""
run "$R/w.sh" heartbeat >/dev/null; run "$R/s.sh" inspect; expect "server records enabled=false" '.update_status.enabled==false'
"$R/w.sh" set-option automatic_updates true >/dev/null; run "$R/w.sh" auto; expect "re-enabled: automatic decision true" '.auto_update_plugin==true'

step "G kill switch turned OFF after the update list was cached"
# (WP_Automatic_Updater refreshes the update list when it finishes, so each variant starts from a fresh cache.)
reset; run "$R/w.sh" auto; server_env CONNECTOR_UPDATE_ENABLED false
run "$R/w.sh" upgrade cached; expect "a manual upgrade on the cached offer is refused at download time (UNAVAILABLE)" ".connector_update.result==\"UNAVAILABLE\""
run "$R/w.sh" status; expect "still $INSTALLED, lease released, no core marker" ".version==\"$INSTALLED\" and .lease_row_present==false and .core_maintenance_file==false"
server_env CONNECTOR_UPDATE_ENABLED true
reset; run "$R/w.sh" auto; server_env CONNECTOR_UPDATE_ENABLED false
run "$R/w.sh" cron-update cached; expect "background updater on the cached offer installs nothing" ".installed_header_version==\"$INSTALLED\""
server_env CONNECTOR_UPDATE_ENABLED true

step "I core's post-update site check fails (site unreachable) -> core rolls the plugin back, Connector reports FAILED"
reset; "$HERE/wpserver.sh" stop
cron; expect "update attempted" ".connector_update.result==\"STARTED\""
"$HERE/wpserver.sh" start
run "$R/w.sh" status; expect "core restored $INSTALLED; next load reports FAILED, plugin active, lease released" ".version==\"$INSTALLED\" and .connector_update.result==\"FAILED\" and .plugin_active==true and .lease_row_present==false and .core_maintenance_file==false"
run "$R/w.sh" heartbeat >/dev/null; run "$R/s.sh" inspect; expect "server shows FAILED for $TARGET" ".connector_version==\"$INSTALLED\" and .update_status.result==\"FAILED\""
run "$R/w.sh" check; expect "still offered; the next attempt can succeed" '.offered==true'
cron; run "$R/w.sh" status; expect "retry succeeds" ".version==\"$TARGET\" and .connector_update.result==\"INSTALLED\""

step "H another plugin's explicit veto is respected"
reset; run "$R/w.sh" veto; expect "auto_update_plugin=false from another filter stays false" '.auto_update_plugin==false'

reset
printf '\n# RESULT: %d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
