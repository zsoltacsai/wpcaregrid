#!/usr/bin/env bash
# Operator-assisted restore rehearsal (docs/OPERATOR_ASSISTED_RESTORE.md): no live restore, no remediation. A staff member
# downloads the objects of a verified backup through the real operator console and restores them BY HAND onto a second,
# blank WordPress, with wp-cli-free tools only (tar, gunzip, the MariaDB client, curl, sha256sum, jq).
#
#   REHEARSAL_PROFILE=operator-restore REHEARSAL_DIR=... REHEARSAL_PHP=... ./setup.sh
#   REHEARSAL_DIR=... REHEARSAL_PHP=... ./run-operator-restore.sh | tee run.txt
#
# Stages (STAGES="1 2 3 4 5 6" by default; later stages need the earlier ones to have run on the same fixture):
#   1 demo content + fingerprint   2 verified FULL backup through the console   3 damage the site + safety backup
#   4 permission, switch and operator download (audit, no secrets)   5 manual restore onto a blank WordPress   6 summary
# Local fixture only: loopback, throw-away MariaDB and SQLite, local backup storage, no Owner key, no production data.
# shellcheck disable=SC2016,SC2028,SC2012,SC2015  # the commands shown to the reader are printed single-quoted on purpose
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/lib.sh"
require_fixture
STAGES="${STAGES:-1 2 3 4 5 6}"
WEBSITE_UUID="$("$R/s.sh" ids | jq -r .website_uuid)"
export OP_FORM_PAGE=""   # console forms read their CSRF token from the website page (the support operator has no security.view)
FP="$R/fingerprints"; WORK="$R/restore-work"; DL="$R/downloads"; S2="$R/site-restore"
STATE="$R/operator-restore-state.json"
mkdir -p "$FP" "$DL"
[ -f "$STATE" ] || echo '{}' > "$STATE"
state_set() { local v; v="$(jq -c --arg k "$1" --arg v "$2" '.[$k]=$v' "$STATE")"; echo "$v" > "$STATE"; }
state_get() { jq -r --arg k "$1" '.[$k] // empty' "$STATE"; }
now() { date +%s.%N; }
elapsed() { awk -v a="$1" -v b="$(now)" 'BEGIN {printf "%.1f", b - a}'; }
stage() { case " $STAGES " in *" $1 "*) return 0;; *) return 1;; esac; }
j() { jq -r "$1" "$LAST"; }

echo "# Operator-assisted restore rehearsal, $(date -u +%FT%TZ)"
echo "# PHP $("$PHP" -r 'echo PHP_VERSION;'), MariaDB $("$MDB/bin/mariadb" --no-defaults -S "$R/mariadb.sock" -uroot -N -e 'SELECT VERSION()'), Laravel source $(git -C "$R/server" rev-parse --short HEAD), tar $(tar --version | head -1 | sed 's/.* //'), $(uname -sr | sed 's/ .*//') kernel"
run "$R/s.sh" config
expect "live restore OFF and remediation OFF in the fixture (neither is enabled by this rehearsal)" '.restore_enabled==false and .remediation_enabled==false'

# ---- console helpers (support operator = the staff member; owner = the Owner Admin) ----
site_check() { # a fresh operator site check (inventory + SITE_HEALTH through the Connector): backups need a current snapshot
  post support "/operator/websites/$WEBSITE_UUID/compatibility-check" > /dev/null; settle 30 > /dev/null
}
backup_via_console() { # LABEL: FULL backup through the console, up to verified; records timings in the state file
  local label="$1" t b
  site_check
  t="$(now)"
  post support "/operator/websites/$WEBSITE_UUID/backups"; expect "$label: backup accepted" '.http==302'
  settle 60; state_set "${label}_settle_seconds" "$(elapsed "$t")"
  run "$R/s.sh" backup-uuid verified full
  expect "$label: FULL backup reached verified" '.uuid!=null'
  b="$(j .uuid)"; state_set "${label}_uuid" "$b"
  note "harness wall clock POST -> verified: $(elapsed "$t")s (includes the harness's own 1-second-spaced Connector polls and queue runs)"
  note "backup: files $(j .files_size) B, database $(j .database_size) B, total $(j .total_size) B; created $(j .created_at | cut -c12-23), started $(j .started_at | cut -c12-23), uploaded $(j .uploaded_at | cut -c12-23), verified $(j .verified_at | cut -c12-23) (server clock)"
  cp "$LAST" "$R/$label-backup.json"
}
dbsum() { "$R/w.sh" dbsum | tail -1; }
wpsmoke() { # HOST_PORT=8544 over TLS: home, REST, login page: HTTP status only
  local h r l; h="$(_curl -o /dev/null -w '%{http_code}' "https://localhost:$WP_PORT/")"; r="$(_curl -o /dev/null -w '%{http_code}' "https://localhost:$WP_PORT/wp-json/")"; l="$(_curl -o /dev/null -w '%{http_code}' "https://localhost:$WP_PORT/wp-login.php")"
  echo "{\"home\":$h,\"rest\":$r,\"login\":$l}" > "$LAST"; cat "$LAST"
}

if stage 1; then
  step "1 demo content on the fixture WordPress, and its fingerprint"
  t="$(now)"
  [ -f "$R/wp-users.json" ] || { run "$R/w.sh" seed-content; expect "demo content seeded" '.posts==14 and .pages==5 and .users==6'; note "seed took $(elapsed "$t")s (fixture only: generates 18 PNGs with their sizes and a 24 MiB incompressible file)"; }
  run "$R/w.sh" status; expect "Connector connected" '.connected==true'
  step "1b warm-up before the fingerprint: the first front-end request and the first operator site check make WordPress write lazily created data (a block theme's global styles post and theme_mods option); the baseline is taken after them"
  op_login support | sed 's/^/   login: /'
  site_check; wpsmoke > /dev/null; _curl -o /dev/null "https://localhost:$WP_PORT/demo-post-1/"; _curl -o /dev/null "https://localhost:$WP_PORT/sample-page/"
  state_set site_name "$(_curl "https://localhost:$WP_PORT/wp-json/" | jq -r .name)"
  run "$R/s.sh" health; note "Unified Site Health of the demo site before anything is done (the baseline the restored site is compared with)"
  note "baseline fingerprint (files) and database checksum"
  "$HERE/fingerprint.sh" "$R/site" A-before "$FP" | tee "$LAST"
  expect "no file the backup policy would leave out is present (fingerprint covers exactly the archive scope)" '.policy_excluded_present==0'
  dbsum | tee "$LAST" > /dev/null; cp "$LAST" "$FP/A-before.db.json"; "$R/w.sh" dbsum nocron | tail -1 > "$FP/A-before.db-nocron.json"
  jq -c '{dbsum, rows: (.tables | map_values(.rows))}' "$LAST"
  "$HERE/fingerprint.sh" "$R/site" A-before-2 "$FP" > "$R/last.out"
  expect_eq "fingerprint is stable (second run, same list hash)" "$(jq -r .list_sha256 "$R/last.out")" "$(sha256sum "$FP/A-before.sha256" | cut -d' ' -f1)"
  expect_eq "database checksum is stable (second run)" "$(dbsum | jq -r .dbsum)" "$(jq -r .dbsum "$FP/A-before.db.json")"
  wpsmoke; expect "demo site answers (home, REST, login page)" '.home==200 and .rest==200 and .login==200'
  note "pretty permalinks, 14 posts (1 draft), 5 pages, 20 attachments, 6 users, serialized options and post meta that contain the site URL"
fi

if stage 2; then
  step "2 verified FULL backup through the operator console (support operator, password + TOTP)"
  [ -f "$R/jar-support" ] || op_login support | sed 's/^/   login: /'
  expect_eq "support operator holds no download permission yet" "$("$R/s.sh" operator support | jq -r .download)" "false"
  run "$R/s.sh" jobs 30 > /dev/null
  backup_via_console backup1
  "$HERE/fingerprint.sh" "$R/site" A-after-backup "$FP" > "$LAST"
  expect_eq "site files unchanged by the backup (list hash equals step 1)" "$(j .list_sha256)" "$(sha256sum "$FP/A-before.sha256" | cut -d' ' -f1)"
  expect_eq "database content unchanged by the backup (checksum equals step 1)" "$(dbsum | jq -r .dbsum)" "$(jq -r .dbsum "$FP/A-before.db.json")"
  run "$R/s.sh" backups 1; expect "manifest, files archive and database dump are all verified objects" '.backups[0].status=="verified" and (.backups[0].objects|map(.name)|sort)==["database","files","manifest"]'
fi

if stage 3; then
  step "3 damage the demo site after the backup (visible damage), then a safety backup of the damaged state"
  run "$R/w.sh" mutate; jq -r '.mutations[]' "$LAST" | sed 's/^/   - /'
  "$HERE/fingerprint.sh" "$R/site" A-damaged "$FP" > "$LAST"; note "damaged site: $(j .files) files (was $(wc -l < "$FP/A-before.sha256"))"
  expect "files differ from the backup" ".list_sha256!=\"$(sha256sum "$FP/A-before.sha256" | cut -d' ' -f1)\""
  expect_eq "database differs from the backup" "$([ "$(dbsum | jq -r .dbsum)" != "$(jq -r .dbsum "$FP/A-before.db.json")" ] && echo differs)" "differs"
  echo "   files only in the damaged state (+) or only in the backup state (-):"
  diff <(cut -d' ' -f3- "$FP/A-before.sha256" | sort) <(cut -d' ' -f3- "$FP/A-damaged.sha256" | sort) | grep '^[<>]' | sed 's/^< /   - /; s/^> /   + /' | awk '{c[substr($0,4,1)]++} NR<=6 {print} END {print "   ... " NR " path differences in total"}'
  wpsmoke
  note "the safety backup of the damaged state (pre-condition of every restore): a second FULL backup"
  site_check
  post support "/operator/websites/$WEBSITE_UUID/backups"; expect "the console refuses a second manual backup inside the cooldown (BACKUP_MANUAL_COOLDOWN_MINUTES, 60): TOO_SOON" '.http==302 and (.flash|test("TOO_SOON"))'
  note "staff take the safety backup with 'php artisan backup:admin run <website uuid> --type=full' (reason 'recovery', no customer cooldown); the same engine, the same verification"
  t="$(now)"
  artisan backup:admin run "$WEBSITE_UUID" --type=full 2>&1 | sed 's/^/   /'
  settle 60; state_set safety_settle_seconds "$(elapsed "$t")"
  run "$R/s.sh" backup-uuid verified full
  expect "safety: FULL backup of the damaged state reached verified" '.uuid!=null and .reason=="recovery"'
  state_set safety_uuid "$(j .uuid)"; cp "$LAST" "$R/safety-backup.json"
  note "harness wall clock request -> verified: $(elapsed "$t")s; files $(j .files_size) B, database $(j .database_size) B; created $(j .created_at | cut -c12-23), uploaded $(j .uploaded_at | cut -c12-23), verified $(j .verified_at | cut -c12-23) (server clock)"
  expect "safety backup is a different backup from the one to restore" '.uuid!="'"$(state_get backup1_uuid)"'"'
fi

if stage 4; then
  step "4 permission, switch, operator download (checksum verified) and audit"
  UUID_B="$(state_get backup1_uuid)"; SUP_ID="$("$R/s.sh" operator support | jq -r .id)"
  W0="$("$R/s.sh" audit-last-id)"; A0="$("$R/s.sh" owner-audit-last-id)"
  dl_form() { _curl -c "$R/jar-support" -b "$R/jar-support" "$API/operator/websites/$WEBSITE_UUID" | _token; }
  dl() { # OBJECT OUTFILE: real POST to the operator download route; prints "<http> <bytes> <seconds> <sha256 header>"
    local tok res h; tok="$(dl_form)"; rm -f "$R/dl.hdr"
    res="$(_curl -c "$R/jar-support" -b "$R/jar-support" -D "$R/dl.hdr" -o "$2" -w '%{http_code} %{size_download} %{time_total}' -H "Referer: $API/operator/websites/$WEBSITE_UUID" \
      --data-urlencode "_token=$tok" "$API/operator/websites/$WEBSITE_UUID/backups/$UUID_B/download/$1")"
    h="$(grep -i '^x-backup-object-sha256:' "$R/dl.hdr" 2>/dev/null | tr -d '\r' | awk '{print $2}')"
    echo "$res $h"
  }

  server_env BACKUP_OPERATOR_DOWNLOADS_ENABLED false
  echo "-- 4a no permission, switch off: refused at the route"
  out="$(dl files /dev/null)"; echo "   $out"; expect_eq "download refused with 403 (no backups.download)" "${out%% *}" "403"

  echo "-- 4b the Owner grants backups.download in Owner Admin (real UI route; the permission needs the confirmation box)"
  owner_login | sed 's/^/   owner login: /'
  owner_perms() { # CONFIRM(0|1): PUT the support operator's complete permission set plus backups.download
    local tok p args=()
    tok="$(_curl -c "$R/jar-owner" -b "$R/jar-owner" "$API/owner/operators/$SUP_ID" | _token)"
    for p in $("$R/s.sh" operator support | jq -r '.permissions[]') backups.download; do args+=(--data-urlencode "permissions[]=$p"); done
    [ "$1" = 1 ] && args+=(--data-urlencode "confirm_sensitive=1")
    _curl -c "$R/jar-owner" -b "$R/jar-owner" -o /dev/null -w '%{http_code}\n' -H "Referer: $API/owner/operators/$SUP_ID" --data-urlencode "_token=$tok" --data-urlencode "_method=PUT" "${args[@]}" "$API/owner/operators/$SUP_ID/permissions"
  }
  owner_perms 0 | sed 's/^/   PUT without the confirmation box: HTTP /'
  expect_eq "without the confirmation the permission is NOT granted" "$("$R/s.sh" operator support | jq -r .download)" "false"
  owner_perms 1 | sed 's/^/   PUT with the confirmation box: HTTP /'
  expect_eq "with the confirmation the permission is granted" "$("$R/s.sh" operator support | jq -r .download)" "true"

  echo "-- 4c permission held but BACKUP_OPERATOR_DOWNLOADS_ENABLED still false"
  post support "/operator/websites/$WEBSITE_UUID/backups/$UUID_B/download/files"; expect "refused in the console: downloads are switched off on this server" '.http==302 and (.flash|test("switched off"))'
  echo "   waiting 62 s: the download route allows 2 attempts a minute per operator and that attempt counted"; sleep 62

  echo "-- 4d switch on (fixture .env only), restore stays off"
  server_env BACKUP_OPERATOR_DOWNLOADS_ENABLED true
  run "$R/s.sh" config; expect "downloads enabled, live restore still off" '.operator_downloads_enabled==true and .restore_enabled==false'

  echo "-- 4e download the verified objects through the real operator route"
  umask 077   # runbook step 2: the raw objects hold the customer's whole database; only the owner may read them
  rm -rf "$DL/b1"; mkdir -p "$DL/b1"
  for o in files database; do
    out="$(dl "$o" "$DL/b1/$o")"; echo "   $o: HTTP/bytes/seconds/header-sha256 = $out"
    read -r code bytes secs hsha <<<"$out"
    want="$("$R/s.sh" backups 3 | jq -r --arg u "$UUID_B" --arg o "$o" '.backups[]|select(.uuid==$u)|.objects[]|select(.name==$o)|"\(.size) \(.sha256)"')"
    expect_eq "$o: HTTP 200" "$code" "200"
    expect_eq "$o: size equals the verified object size" "$bytes" "${want%% *}"
    expect_eq "$o: sha256 of the saved file equals the verified checksum" "$(sha256sum "$DL/b1/$o" | cut -d' ' -f1)" "${want##* }"
    expect_eq "$o: X-Backup-Object-SHA256 header equals the verified checksum" "$hsha" "${want##* }"
    state_set "dl_${o}_seconds" "$secs"
  done
  out="$(dl manifest "$DL/b1/manifest")"; echo "   manifest immediately after two downloads: $out"
  expect_eq "third download inside one minute is throttled (2/min per operator): 429" "${out%% *}" "429"
  echo "   waiting 62 s for the per-minute limit ..."; sleep 62
  out="$(dl manifest "$DL/b1/manifest")"; echo "   manifest: $out"
  read -r code bytes secs hsha <<<"$out"; expect_eq "manifest: HTTP 200 after the wait" "$code" "200"
  expect_eq "manifest: sha256 of the saved file equals the verified checksum" "$(sha256sum "$DL/b1/manifest" | cut -d' ' -f1)" "${hsha}"
  mv "$DL/b1/files" "$DL/b1/files.tar.gz"; mv "$DL/b1/database" "$DL/b1/database.sql.gz"; mv "$DL/b1/manifest" "$DL/b1/manifest.json"
  expect_eq "the raw downloaded objects are 0600 (umask 077 as the runbook prescribes)" "$(stat -c %a "$DL/b1/"* | sort -u | tr '\n' ' ')" "600 "
  umask 022
  expect_eq "downloaded manifest checksums equal the downloaded files (sha256sum -c)" "$(cd "$DL/b1" && jq -r '.checksums | to_entries[] | select(.key != "algorithm") | "\(.value)  \(.key)"' manifest.json | sha256sum -c - 2>&1 | grep -c ': OK')" "2"

  echo "-- 4f audit rows (Owner audit: admin_audit_events) and what the customer can see"
  "$R/s.sh" owner-audit "$A0" > "$LAST"; cp "$LAST" "$R/owner-audit-4.json"
  jq -c '.events[] | {event, actor_id, subject: (.subject_key|.[0:8]), data}' "$LAST" | sed 's/^/   /'
  expect "refused (403 gate), permission change, refused (switch off), 3 x granted, 3 x completed are all written" \
    '([.events[].event] | map(select(startswith("operator.backup_download_"))) | group_by(.) | map({(.[0]): length}) | add) == {"operator.backup_download_refused":2,"operator.backup_download_granted":3,"operator.backup_download_completed":3} and ([.events[].event]|index("operator.permissions_changed")!=null)'
  expect "completed rows carry byte counts equal to the object sizes" '[.events[]|select(.event=="operator.backup_download_completed")|.data|.bytes==.size]|all'
  jq '.events |= map(select(.event | test("backup_download|permissions_changed")))' "$R/owner-audit-4.json" > "$R/owner-audit-4-selected.json"; cp "$R/owner-audit-4-selected.json" "$LAST"
  expect "download and permission audit data holds ids, object kind, code and byte counts only" '[.events[].data|keys[]] | unique | all(IN("operator","website","backup","object","code","bytes","size","granted","revoked"))'
  # Secrets and storage identity must be nowhere in the audit rows: every credential the fixture generated, URLs, paths, 64-hex checksums.
  secrets_file="$R/known-secrets.txt"
  { jq -r '.. | strings' "$R/operators.json" "$R/wp-users.json"; grep -E "^APP_KEY=" "$R/server/.env" | cut -d= -f2-; grep -o "DB_PASSWORD', '[^']*" "$R/site/wp-config.php" | sed "s/.*', '//"; } | awk 'length($0) >= 8' | sort -u > "$secrets_file"
  chmod 600 "$secrets_file"
  hits="$(grep -c -F -f "$secrets_file" "$R/owner-audit-4.json" || true)"
  expect_eq "no fixture credential (operator, owner, WordPress, DB password, APP_KEY, TOTP secret) appears in the audit rows" "$hits" "0"
  expect_eq "no URL, path, storage root or 64-hex checksum in the audit rows" "$(grep -c -E 'https?://|/home/|backup-storage|[0-9a-f]{64}' "$R/owner-audit-4-selected.json" || true)" "0"
  "$R/s.sh" audit "$W0" > "$LAST"; expect "customer-visible website events carry nothing about the download" '[.events[].event | select(test("download"))] | length == 0'
  run "$R/s.sh" jobs 40; expect "no RESTORE job exists on the server (no live restore path was used)" '[.jobs[].type] | index("RESTORE") == null'
  state_set a0_owner_audit "$A0"
fi

if stage 5; then
  step "5 manual restore onto a SECOND, blank WordPress (staff steps, wp-cli-free)"
  UUID_B="$(state_get backup1_uuid)"
  note "target preparation is the host's job (a blank WordPress of the same version, an empty database, a wp-config.php of its own); not counted in the restore time"
  t="$(now)"
  mkdir -p "$S2" "$R/connector-tmp-b"; cp -r "$REPO/wordpress/vendor/johnpbloch/wordpress-core/." "$S2/"; rm -f "$S2/composer.json"
  mkdir -p "$S2/wp-content/plugins" "$S2/wp-content/uploads"
  DBPW2="$("$PHP" -r 'echo bin2hex(random_bytes(16));')"
  "$MDB/bin/mariadb" --no-defaults -S "$R/mariadb.sock" -uroot -e "CREATE DATABASE wordpress_restore CHARACTER SET utf8mb4; CREATE USER 'wprestore'@'localhost' IDENTIFIED BY '$DBPW2'; GRANT ALL ON wordpress_restore.* TO 'wprestore'@'localhost';"
  { sed -e "s#'DB_NAME', 'wordpress'#'DB_NAME', 'wordpress_restore'#" -e "s#'DB_USER', 'wp'#'DB_USER', 'wprestore'#" -e "s#'DB_PASSWORD', '[^']*'#'DB_PASSWORD', '$DBPW2'#" \
      -e "s#wp-debug.log#wp-debug-restore.log#" -e "s#connector-tmp#connector-tmp-b#" -e "s#'rehearsal-'#'restore-'#" "$R/site/wp-config.php"; } > "$S2/wp-config.php"
  grep -q "FIXTURE ONLY (remediation rehearsal)" "$S2/wp-config.php" || { echo "target wp-config lost the fixture marker" >&2; exit 1; }
  sed "s#$R/site#$S2#g" "$R/w.sh" > "$R/w-b.sh"; chmod +x "$R/w-b.sh"
  run "$R/w-b.sh" install-blank
  expect "blank target: same WordPress version as the backup, one blank install, same table prefix" ".wordpress==\"$(jq -r '.wordpress_version' "$R/backup1-backup.json")\" and .table_prefix==\"wp_\""
  note "target prepared in $(elapsed "$t")s"
  BASE_FILES="$(find "$S2/wp-content" -type f | wc -l)"

  umask 077   # runbook step 2: the working directory and the raw objects are private (mktemp -d gives 0700 on a real workstation)
  rm -rf "$WORK"; mkdir -p "$WORK"; cp "$DL/b1/"* "$WORK/"
  expect_eq "working directory 0700, raw objects 0600" "$(stat -c %a "$WORK") $(stat -c %a "$WORK/"* | sort -u | tr '\n' ' ')" "700 600 "
  BACKUP_UUID="$UUID_B"   # WEBSITE_UUID and BACKUP_UUID are the values the ticket names (runbook pre-condition 1)
  T_ALL="$(now)"; TICK="$(now)"
  tk() { printf '   [time] %s: %ss\n' "$1" "$(elapsed "$TICK")"; TICK="$(now)"; }
  cd "$WORK" || exit 1

  step "R1 verify the downloaded objects against the manifest"
  echo '$ jq -r ".checksums | to_entries[] | select(.key != \"algorithm\") | \"\(.value)  \(.key)\"" manifest.json | sha256sum -c -'
  jq -r '.checksums | to_entries[] | select(.key != "algorithm") | "\(.value)  \(.key)"' manifest.json | sha256sum -c - | sed 's/^/   /'
  echo '$ jq -e --arg w "$WEBSITE_UUID" --arg b "$BACKUP_UUID" ".website_uuid == \$w and .backup_uuid == \$b" manifest.json   (must print true: the objects are the ticket'"'"'s website and backup)'
  ident="$(jq -e --arg w "$WEBSITE_UUID" --arg b "$BACKUP_UUID" '.website_uuid == $w and .backup_uuid == $b' manifest.json)"; echo "   $ident"
  expect_eq "manifest website_uuid and backup_uuid equal the ticket's values" "$ident" "true"
  echo '$ sha256sum manifest.json   vs.   php artisan backup:admin show "$BACKUP_UUID" | grep -o "object manifest.*sha256:[0-9a-f]*"   (the manifest cannot vouch for itself)'
  MSHA="$(sha256sum manifest.json | cut -d' ' -f1)"; echo "   downloaded manifest.json: $MSHA"
  SSHA="$(artisan backup:admin show "$BACKUP_UUID" | grep -o 'object manifest.*sha256:[0-9a-f]*' | sed 's/.*sha256://')"; echo "   server (backup:admin show, object manifest): $SSHA"
  expect_eq "downloaded manifest.json SHA-256 equals the verified value on the server" "$MSHA" "$SSHA"; tk R1

  step "R2 read the manifest: what must the target match?"
  echo '$ jq "{wordpress_version, table_prefix: .database.table_prefix, engine: .database.engine, server_version: .database.server_version, charset: .database.charset, tables: .database.tables, rows: .database.rows, files_compression: .files.compression, database_compression: .database.compression, files: .files | {file_count, uncompressed_size, wp_config, policy, skipped}}" manifest.json'
  jq -c '{wordpress_version, table_prefix: .database.table_prefix, engine: .database.engine, server_version: .database.server_version, charset: .database.charset, tables: .database.tables, rows: .database.rows, files_compression: .files.compression, database_compression: .database.compression, files: (.files|{file_count, uncompressed_size, wp_config, policy, skipped})}' manifest.json | sed 's/^/   /'
  PREFIX="$(jq -r .database.table_prefix manifest.json)"; echo "   PREFIX=$PREFIX"
  jq . manifest.json | head -60 | sed 's/^/   | /'; tk R2

  step "R3 target pre-flight: version, table prefix, empty database, disk"
  echo '$ grep -E "table_prefix" $TARGET/wp-config.php; mariadb ... -e "SHOW TABLES" (target database)'
  grep -E 'table_prefix' "$S2/wp-config.php" | sed 's/^/   /'
  MYSQL_PWD="$DBPW2" "$MDB/bin/mariadb" --no-defaults -S "$R/mariadb.sock" -uwprestore wordpress_restore -N -e "SELECT CONCAT(COUNT(*), ' tables in the blank target database') FROM information_schema.tables WHERE table_schema='wordpress_restore'" | sed 's/^/   /'
  echo '$ comm -23 <(mariadb ... -N -e "SHOW TABLES LIKE '"'"'${PREFIX}%'"'"'" | sort) <(zcat database.sql.gz | sed -n "s/^DROP TABLE IF EXISTS `\(.*\)`;/\1/p" | sort)   (prefixed tables the dump will NOT replace: must be empty)'
  MYSQL_PWD="$DBPW2" "$MDB/bin/mariadb" --no-defaults -S "$R/mariadb.sock" -uwprestore wordpress_restore -N -e "SHOW TABLES LIKE '${PREFIX}%'" | sort > "$R/tmp/target-tables.txt"
  zcat database.sql.gz | sed -n 's/^DROP TABLE IF EXISTS `\(.*\)`;.*/\1/p' | sort > "$R/tmp/dump-tables.txt"
  echo "   prefixed tables in the target: $(wc -l < "$R/tmp/target-tables.txt") (a fresh WordPress install); tables the dump drops and recreates: $(wc -l < "$R/tmp/dump-tables.txt")"
  expect_eq "no prefixed table of the target is left over that the dump would not replace" "$(comm -23 "$R/tmp/target-tables.txt" "$R/tmp/dump-tables.txt" | wc -l)" "0"
  echo '$ mariadb ... -e "SELECT @@max_allowed_packet"   vs. the longest statement in the dump'
  MYSQL_PWD="$DBPW2" "$MDB/bin/mariadb" --no-defaults -S "$R/mariadb.sock" -uwprestore wordpress_restore -N -e "SELECT CONCAT('target max_allowed_packet: ', @@max_allowed_packet, ' bytes')" | sed 's/^/   /'
  zcat database.sql.gz | awk '{ if (length($0) > m) m = length($0) } END {print "   longest statement in the dump: " m " bytes (one INSERT holds up to 500 rows)"}'
  echo '$ df -h --output=avail $TARGET | tail -1'; df -h --output=avail "$S2" | tail -1 | sed 's/^/   free space: /'; tk R3

  step "R4 maintenance on (WordPress's own flag file) while the target is changed"
  echo '$ umask 022   # from here on everything that lands in the target must be readable by the web server user; $WORK itself stays 0700'
  umask 022
  echo '$ printf "<?php \$upgrading = %s;\n" "$(date +%s)" > $TARGET/.maintenance'
  printf '<?php $upgrading = %s;\n' "$(date +%s)" > "$S2/.maintenance"; tk R4

  step "R5 inspect the files archive BEFORE unpacking it"
  echo '$ tar -tzf files.tar.gz | wc -l ; tar -tzf files.tar.gz | grep -E "^/|(^|/)\.\.(/|$)" | wc -l ; tar -tzf files.tar.gz | cut -d/ -f1 | sort | uniq -c'
  tar -tzf files.tar.gz | wc -l | sed 's/^/   entries: /'
  tar -tzf files.tar.gz | grep -cE '^/|(^|/)\.\.(/|$)' | sed 's/^/   absolute or ".." paths: /'
  tar -tzf files.tar.gz | cut -d/ -f1 | sort | uniq -c | sed 's/^/   /'
  echo '$ tar -tvzf files.tar.gz | grep -c "^[lh]"   (symlink or hard-link entries: must be 0)'
  expect_eq "no symlink or hard-link entry in the archive" "$(tar -tvzf files.tar.gz | grep -c '^[lh]')" "0"
  echo '$ tar -tvzf files.tar.gz | head -4   (owner, group, mode as stored)'; tar -tvzf files.tar.gz | head -4 | sed 's/^/   /'
  echo '$ tar -tzf files.tar.gz | grep "^root/"'; tar -tzf files.tar.gz | grep '^root/' | sed 's/^/   /'; tk R5

  step "R6 unpack into a staging directory (never straight over the target)"
  echo '$ mkdir stage && tar -xzf files.tar.gz -C stage --no-same-owner --no-same-permissions   (umask 022: the archive'"'"'s 0644/0755 come out as stored)'
  mkdir stage && tar -xzf files.tar.gz -C stage --no-same-owner --no-same-permissions; ls -A stage | sed 's/^/   stage\//'; tk R6
  echo '$ cat stage/root/wp-config.php | grep -E "removed-by|table_prefix|define"   (what the backup keeps of wp-config.php)'
  grep -E "removed-by-wp-caregrid|table_prefix|WP_CAREGRID|define\('(WP_DEBUG|FS_METHOD|DISABLE_WP_CRON)" stage/root/wp-config.php | cut -c1-150 | sed "s#$R#\$R#g; s/^/   /"
  echo "   NOTE: the secret values are replaced by 'removed-by-wp-caregrid'; this file must NOT be copied over the target's own wp-config.php"

  step "R7 copy into the target: wp-content as a whole, and only the allowed root files; NOT root/wp-config.php"
  echo '$ cp -a stage/wp-content/. $TARGET/wp-content/ ; cp -a stage/root/.htaccess stage/root/robots.txt $TARGET/'
  cp -a stage/wp-content/. "$S2/wp-content/"; for f in .htaccess .user.ini web.config robots.txt; do [ -f "stage/root/$f" ] && cp -a "stage/root/$f" "$S2/$f"; done; tk R7
  echo '$ find $TARGET/wp-content -type f | wc -l   (target before: '"$BASE_FILES"')'; find "$S2/wp-content" -type f | wc -l | sed 's/^/   /'

  step "R8 import the database dump (gunzip | mariadb); the dump drops and recreates each table of the site"
  echo '$ zcat database.sql.gz | head -3 ; zcat database.sql.gz | grep -c "^DROP TABLE IF EXISTS"'
  zcat database.sql.gz | head -3 | cut -c1-120 | sed 's/^/   /'; zcat database.sql.gz | grep -c '^DROP TABLE IF EXISTS' | sed 's/^/   DROP TABLE statements: /'
  echo '$ zcat database.sql.gz | grep -o "COLLATE=[a-z0-9_]*" | sort | uniq -c'; zcat database.sql.gz | grep -o 'COLLATE=[a-z0-9_]*' | sort | uniq -c | sed 's/^/   /'
  echo '$ zcat database.sql.gz | grep -o "wp_caregrid_[a-z_]*" | sort | uniq -c   (what of the Connector is in the dump: only cron hook names; no credential or job option)'; zcat database.sql.gz | grep -o 'wp_caregrid_[a-z_]*' | sort | uniq -c | sed 's/^/   /'
  echo '$ read -rs MYSQL_PWD; export MYSQL_PWD   # typed or pasted once, never on a command line'
  echo '$ gunzip -c database.sql.gz | mariadb -S <socket> -u <db user> <db name>'
  tdb="$(now)"; gunzip -c database.sql.gz | MYSQL_PWD="$DBPW2" "$MDB/bin/mariadb" --no-defaults -S "$R/mariadb.sock" -uwprestore wordpress_restore; echo "   import exit status: $?"
  state_set import_seconds "$(elapsed "$tdb")"; tk R8
  MYSQL_PWD="$DBPW2" "$MDB/bin/mariadb" --no-defaults -S "$R/mariadb.sock" -uwprestore wordpress_restore -N -e "SELECT CONCAT(COUNT(*), ' tables in the target database after the import') FROM information_schema.tables WHERE table_schema='wordpress_restore'" | sed 's/^/   /'

  step "R9 URLs: does the restored siteurl/home equal the address the site is served from?"
  echo '$ mariadb ... -e "SELECT option_name, option_value FROM ${PREFIX}options WHERE option_name IN (\"siteurl\",\"home\")"   (PREFIX from the manifest)'
  MYSQL_PWD="$DBPW2" "$MDB/bin/mariadb" --no-defaults -S "$R/mariadb.sock" -uwprestore wordpress_restore -N -e "SELECT option_name, option_value FROM ${PREFIX}options WHERE option_name IN ('siteurl','home')" | sed 's/^/   /'
  note "same address here, so no search-and-replace is needed. What a changed address would need (serialized values) is shown after the checks."; tk R9

  step "R10 file permissions and ownership of what was copied"
  echo '$ find $TARGET/wp-content -type f ! -perm 0644 | wc -l ; find ... -type d ! -perm 0755 | wc -l ; stat -c %U $TARGET/wp-content/uploads   (must be the web server user)'
  nf="$(find "$S2/wp-content" -type f ! -perm 0644 | wc -l)"; nd="$(find "$S2/wp-content" -type d ! -perm 0755 | wc -l)"
  echo "   files not 0644: $nf; directories not 0755: $nd"
  expect_eq "no file or directory of the copy is outside 0644/0755 (the umask 077 of step 2 did not leak into the copy)" "$nf $nd" "0 0"
  echo '$ chown -R "<web user>:" $TARGET/wp-content   (always: as root the files are root-owned; as any other user they are that user'"'"'s)'
  chown -R "$(id -un):" "$S2/wp-content"
  echo "   owner of uploads after the chown: the web server user (here the fixture's own user, who also runs php -S)"; tk R10

  step "R11 maintenance off; the web server now serves the restored copy"
  echo '$ rm $TARGET/.maintenance'; rm -f "$S2/.maintenance"
  note "the fixture stands in for 'point the vhost at the restored copy': the original site's listener is stopped and the restored site's started on the same address"
  stop_pid "$R/wpserver.pid"
  REHEARSAL_SITE="$S2" REHEARSAL_GATE_DIR="$R/gate" PHP_CLI_SERVER_WORKERS=4 launch "$R/wpserver-b.pid" "$R/wpserver-b.log" "$PHP" -S "127.0.0.1:$WP_HTTP_PORT" -t "$S2" "$HERE/wp-router.php"
  sleep 2; tk R11

  step "R12 verify: files and database must equal the backed-up state; then HTTP"
  T_VERIFY="$(now)"
  "$HERE/fingerprint.sh" "$S2" B-restored "$FP" > "$LAST"; cat "$LAST"
  expect_eq "file list hash equals the original (step 1)" "$(j .list_sha256)" "$(sha256sum "$FP/A-before.sha256" | cut -d' ' -f1)"
  expect_eq "file count equals the original" "$(j .files)" "$(wc -l < "$FP/A-before.sha256" | tr -d ' ')"
  if ! diff -q "$FP/A-before.sha256" "$FP/B-restored.sha256" > /dev/null; then diff "$FP/A-before.sha256" "$FP/B-restored.sha256" | head -10 | sed 's/^/   /'; fi
  "$R/w-b.sh" dbsum | tail -1 > "$LAST"; cp "$LAST" "$FP/B-restored.db.json"
  expect_eq "database content checksum equals the original (step 1)" "$(j .dbsum)" "$(jq -r .dbsum "$FP/A-before.db.json")"
  jq -c '[.tables|to_entries[]|{(.key):.value.rows}]|add' "$LAST" | sed 's/^/   rows per table: /'
  expect_eq "manifest rows equals the total row count of the restored tables" "$(jq '[.tables[].rows]|add' "$LAST")" "$(jq -r .database.rows manifest.json)"
  expect_eq "manifest file_count equals the restored files (wp-content + root files + the redacted wp-config.php)" "$(( $(wc -l < "$FP/B-restored.sha256") + 1 ))" "$(jq -r .files.file_count manifest.json)"
  echo '$ (cd stage && find wp-content -type f -print0 | xargs -0 sha256sum) | (cd $TARGET && sha256sum -c --quiet -)'
  (cd stage && find wp-content -type f -print0 | xargs -0 sha256sum) | (cd "$S2" && sha256sum -c --quiet -); expect_eq "every unpacked wp-content file is byte-identical in the target (sha256sum -c exit status)" "$?" "0"
  wpsmoke; expect "restored site: home page, REST API, login page answer 200 (HTTP only)" '.home==200 and .rest==200 and .login==200'
  # Content-level HTTP checks (still not the product's functional verification):
  tmp="$R/tmp/restore-http"; rm -rf "$tmp"; mkdir -p "$tmp"
  code="$(_curl -o "$tmp/post.html" -w '%{http_code}' "https://localhost:$WP_PORT/demo-post-1/")"; expect_eq "pretty-permalink post URL answers 200" "$code" "200"
  grep -q "Demo post 1" "$tmp/post.html" && echo "   the post page contains its title" || { FAIL=$((FAIL+1)); echo "  FAIL  post page lacks its title"; }
  total="$(_curl -D - -o /dev/null "https://localhost:$WP_PORT/wp-json/wp/v2/posts?per_page=1" | tr -d '\r' | awk -F': ' 'tolower($1)=="x-wp-total" {print $2}')"; expect_eq "REST lists the 14 published posts (13 demo posts + WordPress's own first post; the draft is not public)" "$total" "14"
  expect_eq "the post deleted after the backup is back (demo-post-3)" "$(_curl -o /dev/null -w '%{http_code}' "https://localhost:$WP_PORT/demo-post-3/")" "200"
  expect_eq "the page deleted after the backup is back (contact)" "$(_curl -o /dev/null -w '%{http_code}' "https://localhost:$WP_PORT/contact/")" "200"
  expect_eq "the edited post has its original title again (demo-post-5)" "$(_curl "https://localhost:$WP_PORT/wp-json/wp/v2/posts?slug=demo-post-5" | jq -r '.[0].title.rendered')" "Demo post 5 Update notes"
  expect_eq "the site title changed after the backup is the original again" "$(_curl "https://localhost:$WP_PORT/wp-json/" | jq -r .name)" "$(state_get site_name)"
  expect_eq "the plugin deleted after the backup is back (akismet main file)" "$([ -f "$S2/wp-content/plugins/akismet/akismet.php" ] && echo yes)" "yes"
  up="$(grep -o 'wp-content/uploads/[^ ]*photo-5.png$' "$FP/A-before.sha256" | head -1)"; usha="$(grep "  $up\$" "$FP/A-before.sha256" | cut -d' ' -f1)"
  expect_eq "an uploaded image is served byte-identical ($up)" "$(_curl "https://localhost:$WP_PORT/$up" | sha256sum | cut -d' ' -f1)" "$usha"
  echo "   [time] verification R12: $(elapsed "$T_VERIFY")s"
  state_set restore_total_seconds "$(elapsed "$T_ALL")"
  echo "   [time] manual restore R1..R12 in total: $(state_get restore_total_seconds)s (includes the checks)"

  step "R13 the Connector on the restored site: the dump holds none of its options"
  run "$R/w-b.sh" status; expect "restored site is NOT connected (credential and job options are left out of the dump)" '.connected==false'
  note "so on a live site a manual import also drops the Connector's pairing: the site must be paired again from the console"
  CODE="$("$R/s.sh" pairing-code)"; "$R/w-b.sh" pair "$CODE" | sed 's/"code":[^,}]*/"code":"<hidden>"/'; "$R/w-b.sh" heartbeat | tail -1
  site_check_b() { post support "/operator/websites/$WEBSITE_UUID/compatibility-check" > /dev/null; WP_WRAPPER="$R/w-b.sh" settle 30 > /dev/null; }
  site_check_b; run "$R/s.sh" health; expect "operator site check (inventory + SITE_HEALTH) reaches the restored site" '.last_site_health_job.status=="success"'
  "$R/w-b.sh" dbsum | tail -1 > "$LAST"
  expect_eq "after re-pairing the database content equals the original except the cron option (the Connector schedules its own heartbeat and poll events when paired)" "$("$R/w-b.sh" dbsum nocron | tail -1 | jq -r .dbsum)" "$(jq -r .dbsum "$FP/A-before.db-nocron.json")"

  step "R13b sign in with a restored account (this writes data: the dashboard's quick-draft widget creates an auto-draft, so it comes after the checksums)"
  tmp="$R/tmp/restore-http"; mkdir -p "$tmp"
  # a real sign-in with a restored user's password (fixture credential), then the dashboard
  pw="$(jq -r '."anna.kovacs"' "$R/wp-users.json")"; jar="$tmp/jar"
  _curl -c "$jar" -b "$jar" -o /dev/null "https://localhost:$WP_PORT/wp-login.php"
  code="$(_curl -c "$jar" -b "$jar" -o /dev/null -w '%{http_code}' --data-urlencode "log=anna.kovacs" --data-urlencode "pwd=$pw" --data-urlencode "wp-submit=Log In" --data-urlencode "redirect_to=https://localhost:$WP_PORT/wp-admin/" --data-urlencode "testcookie=1" "https://localhost:$WP_PORT/wp-login.php")"
  expect_eq "a restored user can sign in (302 to the dashboard)" "$code" "302"
  expect_eq "the editor's dashboard answers 200" "$(_curl -b "$jar" -o /dev/null -w '%{http_code}' "https://localhost:$WP_PORT/wp-admin/index.php")" "200"
  rm -rf "$tmp"

  step "R14 changing the address later: why a plain text replace of the dump breaks serialized options"
  MYSQL_PWD="$DBPW2" "$MDB/bin/mariadb" --no-defaults -S "$R/mariadb.sock" --default-character-set=utf8mb4 -uwprestore wordpress_restore -N -e "SELECT option_value FROM wp_options WHERE option_name='rehearsal_demo_settings'" > "$R/tmp/serialized.txt"
  "$PHP" -r '
    $v = rtrim(file_get_contents($argv[1]), "\n");
    $naive = str_replace("localhost:8544", "new-site.example.invalid", $v);
    echo "   original value (with the site URL inside a serialized array) unserializes: ", var_export(is_array(@unserialize($v)), true), "\n";
    echo "   after sed-style replace unserializes: ", var_export(@unserialize($naive) !== false, true), "  (string lengths no longer match)\n";
    $fix = function ($x) use (&$fix) { if (is_array($x)) { return array_map($fix, $x); } return is_string($x) ? str_replace("localhost:8544", "new-site.example.invalid", $x) : $x; };
    $ok = serialize($fix(unserialize($v)));
    echo "   unserialize -> replace -> serialize round-trips: ", var_export(is_array(@unserialize($ok)), true), "\n";' "$R/tmp/serialized.txt"
  cd "$HERE" || exit 1

  step "R15 the same objects onto the DAMAGED original instead of a blank site (in place): what differs"
  note "pre-condition: the safety backup of the damaged state (step 3) is verified: $(state_get safety_uuid | cut -c1-8)"
  cd "$WORK" || exit 1
  ADBPW="$(grep -o "DB_PASSWORD', '[^']*" "$R/site/wp-config.php" | sed "s/.*', '//")"
  printf '<?php $upgrading = %s;\n' "$(date +%s)" > "$R/site/.maintenance"
  t="$(now)"
  echo '$ cp -a stage/wp-content/. $SITE/wp-content/ ; gunzip -c database.sql.gz | mariadb ... <the site database>'
  cp -a stage/wp-content/. "$R/site/wp-content/"; gunzip -c database.sql.gz | MYSQL_PWD="$ADBPW" "$MDB/bin/mariadb" --no-defaults -S "$R/mariadb.sock" -uwp wordpress
  rm -f "$R/site/.maintenance"; echo "   [time] in-place files + database: $(elapsed "$t")s"
  "$HERE/fingerprint.sh" "$R/site" A-inplace "$FP" > "$LAST"
  echo "   files that differ from the backed-up state after the copy:"; diff "$FP/A-before.sha256" "$FP/A-inplace.sha256" | sed 's/^/   /'
  expect_eq "in place: only the file created after the backup is left over (files are overwritten, never deleted)" "$(diff "$FP/A-before.sha256" "$FP/A-inplace.sha256" | grep -c '^[<>]')" "1"
  expect_eq "in place: database content equals the backed-up state" "$(dbsum | jq -r .dbsum)" "$(jq -r .dbsum "$FP/A-before.db.json")"
  run "$R/w.sh" status; expect "in place: the Connector lost its pairing (its options live in the table the import dropped)" '.connected==false'
  rm -f "$R/site/wp-content/uploads/unexpected-after-backup.txt"
  "$HERE/fingerprint.sh" "$R/site" A-inplace-clean "$FP" > "$LAST"
  expect_eq "in place: after deleting that file the file list equals the backed-up state" "$(j .list_sha256)" "$(sha256sum "$FP/A-before.sha256" | cut -d' ' -f1)"
  cd "$HERE" || exit 1
fi

if stage 6; then
  step "6 summary"
  secs() { echo $(( $(date -d "$2" +%s) - $(date -d "$1" +%s) )); }
  b1="$R/backup1-backup.json"; sf="$R/safety-backup.json"
  echo "   numbers of this run (small local fixture, loopback, local storage, one machine; not a performance claim):"
  echo "   - site: $(wc -l < "$FP/A-before.sha256" | tr -d ' ') files, $(jq -r .bytes < <("$HERE/fingerprint.sh" "$R/site-restore" B-final "$FP")) bytes on disk; database 12 tables, 487 rows"
  echo "   - backup 1 (console, verified FULL): files.tar.gz $(jq -r .files_size "$b1") B, database.sql.gz $(jq -r .database_size "$b1") B; request->started $(secs "$(jq -r .created_at "$b1")" "$(jq -r .started_at "$b1")") s, started->uploaded $(secs "$(jq -r .started_at "$b1")" "$(jq -r .uploaded_at "$b1")") s, uploaded->verified $(secs "$(jq -r .uploaded_at "$b1")" "$(jq -r .verified_at "$b1")") s, request->verified $(secs "$(jq -r .created_at "$b1")" "$(jq -r .verified_at "$b1")") s"
  echo "   - safety backup (backup:admin, verified FULL of the damaged site): files $(jq -r .files_size "$sf") B, database $(jq -r .database_size "$sf") B, request->verified $(secs "$(jq -r .created_at "$sf")" "$(jq -r .verified_at "$sf")") s"
  echo "   - operator download of files.tar.gz $(state_get dl_files_seconds) s, database.sql.gz $(state_get dl_database_seconds) s (curl total time)"
  echo "   - manual restore onto the blank site, steps R1-R12 including checks: $(state_get restore_total_seconds) s; database import alone: $(state_get import_seconds) s"
  run "$R/s.sh" config; expect "live restore and remediation are still OFF at the end" '.restore_enabled==false and .remediation_enabled==false'
  grep -c . "$R/known-secrets.txt" 2>/dev/null | sed 's/^/   credentials checked against logs: /'
  for f in "$R/laravel.log" "$R/worker.log" "$R/poll.log" "$R/wpserver.log" "$R/wpserver-b.log" "$R/socat.log"; do
    [ -f "$f" ] && printf '   %s: %s credential matches\n' "$(basename "$f")" "$(grep -c -F -f "$R/known-secrets.txt" "$f" || true)"
  done
  expect_eq "no fixture credential in any fixture log" "$(for f in "$R"/*.log; do grep -c -F -f "$R/known-secrets.txt" "$f"; done | awk '{s+=$1} END {print s+0}')" "0"
fi
printf '\n# operator-assisted restore result: %d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" = 0 ]
