#!/usr/bin/env bash
# Matrix row 6 (R2/R3): a verified FULL backup of the fixture, then an isolated restore of exactly that backup on
# the fixture, through the operator console, with the product's safety backup and post-restore health checks.
# Run on a freshly built fixture BEFORE any remediation step: REHEARSAL_DIR=... ./run-restore.sh | tee restore.log
# The fixture is left as the restore left it (evidence); rebuild it (teardown.sh --purge; setup.sh) before run-matrix.sh.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/lib.sh"
require_fixture
WEBSITE_UUID="$("$R/s.sh" ids | jq -r .website_uuid)"
echo "# Remediation rehearsal row 6 (restore of the pre-remediation FULL backup), $(date -u +%FT%TZ)"
echo "# PHP $("$PHP" -r 'echo PHP_VERSION;'), MariaDB $("$MDB/bin/mariadb" --no-defaults -S "$R/mariadb.sock" -uroot -N -e 'SELECT VERSION()'), Laravel source $(git -C "$R/server" rev-parse --short HEAD)"

step "6.0 sign in (password + TOTP) and run the operator site check"
op_login remediator > /dev/null; op_login reviewer > /dev/null
health_check; expect "site check ran (SITE_HEALTH success)" '.last_site_health_job.status=="success"'
run "$R/s.sh" config; expect "fixture: remediation and live restore enabled in the fixture .env only" '.remediation_enabled==true and .restore_enabled==true'

step "6.1 pre-remediation FULL backup through the console, verified"
post remediator "/operator/websites/$WEBSITE_UUID/backups"; expect "backup accepted" '.http==302'
settle 60
run "$R/s.sh" backups 1; expect "FULL backup verified (manifest, files, database objects)" '.backups[0].type=="full" and .backups[0].status=="verified" and (.backups[0].objects|length)==3'
B="$(jq -r '.backups[0].uuid' "$LAST")"

step "6.2 change the site after the backup (what the restore must undo)"
run "$R/w.sh" mark changed-after-backup post
run "$R/w.sh" snapshot; expect "marker option and post exist before the restore" '.marker_option=="changed-after-backup" and .marker_posts==1'

step "6.3 restore that backup (scope full) through the console: typed host, 'I understand'"
health_check > /dev/null
A0="$("$R/s.sh" audit-last-id)"
post remediator "/operator/websites/$WEBSITE_UUID/backups/$B/restore" --data-urlencode scope=full --data-urlencode confirmation=localhost --data-urlencode understood=1
expect "restore accepted (safety backup first)" '.http==302'
SECONDS=0; settle 70; note "restore flow took ${SECONDS}s (safety backup + restore; settle stops early only when nothing is pending)"
run "$R/s.sh" restore
expect "safety backup verified before the restore ran" '.safety_backup.status=="verified"'
cp "$LAST" "$R/restore-result.json"
expect "restore reached 'restored'" '.status=="restored"'
audit_since "$A0"
run "$R/s.sh" jobs 3
# The restore's own RESTORE job (the first one after A0's request); a compensating recovery, if queued, is a later one.
artisan tinker --execute '$j=App\Models\WebsiteJob::where("type","RESTORE")->oldest("id")->first(); echo json_encode(["job_status"=>$j->status->value ?? $j->status, "post_checks"=>collect($j->result["post_checks"]??[])->map(fn($c)=>$c["id"].":".($c["passed"]?"pass":"fail"))->all(), "health"=>$j->result["health"]["status"]??null, "health_findings"=>collect($j->result["health"]["findings"]??[])->map(fn($f)=>$f["id"].":".$f["status"].(isset($f["message"])&&$f["status"]!=="pass"?" (".$f["message"].")":""))->all(), "destructive"=>$j->result["destructive_mutation_started"]??null, "failure_stage"=>$j->result["failure_stage"]??null, "files"=>$j->result["restored"]["files"]??null]), PHP_EOL;' > "$LAST" 2>/dev/null
cat "$LAST"
expect "post-restore file/database/version/theme checks ran and passed" '(.post_checks|length)>0 and ([.post_checks[] | endswith(":pass")] | all)'
expect "post-restore health check ran and is not critical" '.health!=null and .health!="critical"'

step "6.4 what the restore put back (read-only inspection; works during the Connector's maintenance)"
run "$R/w.sh" snapshot; expect "database restored: marker option and post gone" '.marker_option==false and .marker_posts==0'
note "files created after the backup are kept by design (BACKUP_ENGINE.md, 'Restore file semantics'): restore_probe_file stays"
run "$R/w.sh" status; expect "site out of maintenance after the restore" '.maintenance==false'
smoke; expect "public site answers again (fixture smoke)" '.home==200 and .rest==200'
artisan tinker --execute '$w=App\Models\Website::find(1); echo json_encode(["restore_isolation_refusal"=>app(App\Compatibility\CapabilityReadiness::class)->refusal($w, App\Connector\JobType::Restore), "snapshot_age_seconds"=>(int) abs(now()->diffInSeconds($w->capabilitySnapshot->checked_at)), "operation_ttl_seconds"=>config("compatibility.operation_ttl_seconds")]), PHP_EOL;' 2>/dev/null | tee "$LAST"

step "6.5 can the Connector fetch a queued recovery job while its own restore maintenance is active?"
note "On a real site the Connector polls only from WP-Cron; WordPress runs wp_maintenance() in wp-settings.php before any plugin loads."
note "w.sh poll boots WordPress exactly like that (wp-config.php -> wp-settings.php, DOING_CRON), with no maintenance bypass."
"$R/w.sh" status | jq -c '{maintenance}'
"$R/w.sh" poll > "$R/last.out" 2>&1; tail -c 400 "$R/last.out" | tr -s '\n' ' ' | sed 's/^/   poll output: /'; echo
if grep -q '"poll"' "$R/last.out"; then note "the poll ran"; else note "the poll did not run: WordPress stopped in maintenance before the Connector loaded"; fi
run "$R/s.sh" jobs 3; note "jobs left on the server after that poll (newest first)"

printf '\n# row 6 result: %d passed, %d failed\n' "$PASS" "$FAIL"
