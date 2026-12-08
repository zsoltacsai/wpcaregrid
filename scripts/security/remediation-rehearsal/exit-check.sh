#!/usr/bin/env bash
# Matrix row 9 (R11): exit. Switch remediation (and the fixture's other dangerous switches) back off, rebuild the
# configuration cache, show system:check, and prove the cached configuration refuses a remediation request.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/lib.sh"
require_fixture
echo "# Remediation rehearsal row 9 (exit), $(date -u +%FT%TZ)"
step "9.0 system:check while the fixture still has remediation on (it must say so)"
artisan config:clear > /dev/null 2>&1
artisan system:check --json 2>/dev/null | jq -c '.[] | select(.check=="safety") | {check, level, summary, remediation: .details["Security remediation"]}' | tee "$LAST"
expect "system:check flags the enabled switch" '.level!="OK" and .remediation=="On"'
step "9.1 fixture .env back to the committed defaults"
server_env SECURITY_REMEDIATION_ENABLED false; server_env SECURITY_REMEDIATION_ALLOW_DISABLE_PLUGIN false; server_env BACKUP_RESTORE_ENABLED false
grep -E '^(SECURITY_REMEDIATION_[A-Z_]+|BACKUP_RESTORE_ENABLED)=' "$R/server/.env" | sed 's/^/   fixture .env: /'
grep -E '^SECURITY_REMEDIATION_(ENABLED|ALLOW_DISABLE_PLUGIN)=' "$REPO/.env.example" | sed 's/^/   committed .env.example: /'
step "9.2 rebuild the configuration cache"
artisan config:cache
run "$R/s.sh" config; expect "cached config: remediation off, plugin deactivation off, live restore off" '.remediation_enabled==false and .allow_disable_plugin==false and .restore_enabled==false and .config_cached==true'
step "9.3 system:check"
artisan system:check --json > "$R/system-check.json" 2>/dev/null; echo "   system:check exit code: $?"
jq -c '.[] | select(.check=="safety" or .check=="security_scanner") | {check, level, summary, details}' "$R/system-check.json" | tee "$LAST"
jq -c '.[] | select(.check=="safety")' "$R/system-check.json" > "$LAST"
expect "system:check safety switches: none enabled" '.level=="OK"'
artisan system:check 2>/dev/null | grep -i -E 'safety|switch' | sed 's/^/   /'
step "9.4 a remediation request is refused with the rebuilt configuration"
F="$("$R/s.sh" findings all | jq -r '.findings[0].id')"
run "$R/s.sh" request remediator "$F" quarantine_file; expect "REMEDIATION_DISABLED" '.refused=="REMEDIATION_DISABLED"'
printf '\n# row 9 result: %d passed, %d failed\n' "$PASS" "$FAIL"
