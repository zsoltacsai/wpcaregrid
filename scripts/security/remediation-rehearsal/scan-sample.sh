#!/usr/bin/env bash
# Matrix row 8 (R4): scanner false-positive sample with remediation OFF. A full scan (integrity + malware; the
# vulnerability source is not configured in the fixture) over a clean WordPress tree (the locked core, default themes)
# and the benign WordPress.org plugin sample in plugins.txt (every file verified against WordPress.org checksums at
# setup). Lists every medium/high/critical finding. Run on a fresh fixture: REHEARSAL_DIR=... ./scan-sample.sh | tee scan.log
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/lib.sh"
require_fixture
WEBSITE_UUID="$("$R/s.sh" ids | jq -r .website_uuid)"
echo "# Remediation rehearsal row 8 (scanner false-positive sample, remediation OFF), $(date -u +%FT%TZ)"
echo "# PHP $("$PHP" -r 'echo PHP_VERSION;'), WordPress $(grep -o "wp_version = '[^']*'" "$R/site/wp-includes/version.php" | cut -d"'" -f2), Connector $(jq -r .version "$R/site/wp-content/plugins/wp-caregrid-connector/release.json")"
echo "# sample: core + $(ls "$R/site/wp-content/themes" | tr '\n' ' ')themes; plugins: $(grep -v '^#' "$HERE/plugins.txt" | tr '\n' ';')"
server_env SECURITY_REMEDIATION_ENABLED false
run "$R/s.sh" config; expect "remediation OFF for the sample" '.remediation_enabled==false'
op_login remediator > /dev/null
health_check > /dev/null
step "8.1 full scan"
SECONDS=0
post remediator "/operator/websites/$WEBSITE_UUID/security/scans" --data-urlencode type=full; settle 120
note "scan took ${SECONDS}s"
run "$R/s.sh" scan; expect "full scan completed" '.status=="completed"'
jq -c '.coverage' "$LAST"
step "8.2 every finding at medium, high or critical severity (clean sample: each one is a false positive)"
"$R/s.sh" findings all > "$R/scan-findings.json"
jq -r '.findings | group_by(.severity) | map("\(.[0].severity // "none"): \(length)") | join(", ")' "$R/scan-findings.json" | sed 's/^/   all findings by severity: /'
jq -r '.findings[] | select(.severity=="medium" or .severity=="high" or .severity=="critical") | "\(.severity)\t\(.confidence)\t\(.type)\t\(.code)\t\(.component // "-")\t\(.path // "-")"' "$R/scan-findings.json" | sort | tee "$R/scan-medium-high.tsv"
expect_eq "medium/high/critical findings on the clean sample" "$(wc -l < "$R/scan-medium-high.tsv" | tr -d ' ')" "0"
step "8.3 low/info findings (for completeness)"
jq -r '.findings[] | select(.severity!="medium" and .severity!="high" and .severity!="critical") | "\(.severity // "none")\t\(.confidence)\t\(.type)\t\(.code)\t\(.component // "-")\t\(.path // "-")"' "$R/scan-findings.json" | sort | uniq -c | head -60
server_env SECURITY_REMEDIATION_ENABLED true
printf '\n# row 8 result: %d passed, %d failed\n' "$PASS" "$FAIL"
