#!/usr/bin/env bash
# File fingerprint of a WordPress site directory, in the shape of a files backup (docs/OPERATOR_ASSISTED_RESTORE.md):
# every regular file under wp-content (minus what the backup policy leaves out) plus root/.htaccess, .user.ini, web.config,
# robots.txt; wp-config.php is NOT hashed (the backup redacts it). Output: one JSON line; the sorted "sha256  path" list goes
# to <out-dir>/<label>.sha256 so two fingerprints can be diffed.   Usage: fingerprint.sh SITE_DIR LABEL OUT_DIR
set -euo pipefail
site="${1:?site dir}"; label="${2:?label}"; out="${3:?out dir}"
mkdir -p "$out"
cd "$site"
# What FilePolicy standard-1 leaves out of wp-content (the fixture has none of these; the count proves it stays that way).
excluded() { find wp-content \( -type d \( -name cache -o -name upgrade -o -name upgrade-temp-backup -o -name backup -o -name backups -o -name backup-db -o -name updraft -o -name wflogs -o -name .git -o -name node_modules \) -prune -print \) -o \
  \( -type f \( -name '*.log' -o -name error_log -o -name '*.tmp' -o -name '*.temp' -o -name '*.swp' -o -name .DS_Store -o -name Thumbs.db \) -print \); }
excl="$(excluded | wc -l)"
{
  find wp-content -type f ! -name '*.log' ! -name error_log ! -name '*.tmp' ! -name '*.temp' ! -name '*.swp' ! -name .DS_Store ! -name Thumbs.db \
    -not -path '*/cache/*' -not -path '*/upgrade/*' -not -path '*/upgrade-temp-backup/*' -not -path '*/.git/*' -not -path '*/node_modules/*' -print0 \
    | xargs -0 -r sha256sum
  for f in .htaccess .user.ini web.config robots.txt; do [ -f "$f" ] && sha256sum "$f" | sed "s#  $f\$#  root/$f#"; done
} | LC_ALL=C sort -k2 > "$out/$label.sha256"
total="$(wc -l < "$out/$label.sha256")"
content="$(grep -c '  wp-content/' "$out/$label.sha256" || true)"
bytes="$(find wp-content -type f -printf '%s\n' | awk '{s+=$1} END {print s+0}')"
printf '{"label":"%s","files":%s,"wp_content_files":%s,"root_files":%s,"bytes":%s,"policy_excluded_present":%s,"list_sha256":"%s"}\n' \
  "$label" "$total" "$content" "$((total - content))" "$bytes" "$excl" "$(sha256sum "$out/$label.sha256" | cut -d' ' -f1)"
