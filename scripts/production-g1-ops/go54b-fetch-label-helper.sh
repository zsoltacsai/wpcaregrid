#!/usr/bin/env bash
set -euo pipefail
# Stage the exact GO-5.4b helper-label package from a reviewed commit. This does
# not install files or start MySQL; go54b-upgrade-label-helper.py owns the transaction.
M=${1:-}
[[ $M =~ ^[0-9a-f]{40}$ ]] || { echo "G1_GO54B_DOWNLOAD=STOP;CODE=commit_argument_invalid"; exit 3; }
N=/root/wpcg-go54b-label-helper-${M:0:7}
W="$N.incoming-UNVERIFIED"
BASE="https://raw.githubusercontent.com/zsoltacsai/wpcaregrid/$M/scripts"
FILES=(production-g1-mysql.py production_g1_mysql_contract.py production-g1-mysql-manifest.json SHA256SUMS)
CODE=""
stop() { CODE=$1; exit 3; }
trap 'rc=$?; if [ "$rc" -ne 0 ]; then echo "G1_GO54B_DOWNLOAD=STOP;CODE=${CODE:-unexpected_command_failure};NOTE=incoming_package_preserved"; fi' EXIT

[ "$(id -u)" = 0 ] || stop not_root
for p in "$N" "$W"; do
  { [ ! -e "$p" ] && [ ! -L "$p" ]; } || stop target_path_exists
done
umask 077
install -d -o root -g root -m 0700 "$W"
cd "$W"
for f in "${FILES[@]}"; do
  curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --tlsv1.2 \
       --max-filesize 2000000 --max-time 60 --output "$f" "$BASE/$f" </dev/null || stop download_failed
done
chown root:root "${FILES[@]}"
chmod 0600 "${FILES[@]}"
[ "$(find . -mindepth 1 -maxdepth 1 -type f | wc -l)" = 4 ] || stop package_file_count_invalid
for f in "${FILES[@]}"; do
  [ "$(stat -c '%U:%G:%a:%F' -- "$f")" = "root:root:600:regular file" ] || stop package_file_metadata_invalid
done
printf '%s  %s\n' 407d6e26f84472a00c0f4f1a2e11cc5eedae95362c99289cb7674ab9e92947d4 SHA256SUMS | sha256sum -c --strict - >/dev/null || stop sums_file_hash_mismatch
printf '%s  %s\n' \
  08f82f001949ca760088c41bcf2f54bb0165bc68540d3e6b5e268e0aeba2d1bb production-g1-mysql.py \
  c81af789c99876cd9cf60ed26681eb8501c6bfe7cacfd46b120f748e43d8b4d8 production_g1_mysql_contract.py \
  80e6b4da51e2f3f132b67e49d41247bd0d3256d1a4357362b70af8b452ddf5de production-g1-mysql-manifest.json \
  | sha256sum -c --strict - >/dev/null || stop package_content_hash_mismatch
sha256sum -c --strict SHA256SUMS >/dev/null || stop package_sums_mismatch
[ "$(wc -l < SHA256SUMS)" = 3 ] || stop sums_entry_count_invalid
cd /
mv -T -- "$W" "$N" || stop final_directory_promotion_failed
trap - EXIT
echo "G1_GO54B_DOWNLOAD=PASS;PACKAGE=$N"
