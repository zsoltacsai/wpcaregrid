#!/bin/bash
# DISPOSABLE_TEST_ONLY -- runs inside the disposable QEMU/KVM review VM (cloud-init runcmd).
# Provisions, then runs the requested real kernel tests, collects evidence/logs into a tar
# stream on the dedicated output disk and powers off. Every step is bounded. A failed or
# missing step is recorded as failed; nothing is skipped into a pass.
set -u
umask 077
SRC=/opt/wpcg-src
PKG=$SRC/deploy/php-fpm-confinement/1.0.32
OUT=/var/tmp/wpcg-vm-out
OUTDISK=/dev/disk/by-id/virtio-wpcg-output
MODE=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["mode"])' "$SRC/host-attestation.json")
mkdir -p "$OUT/logs" "$OUT/evidence"
: > "$OUT/status"
exec > >(tee -a "$OUT/logs/guest-run.log" > /dev/ttyS0) 2>&1

record() { echo "$1" >> "$OUT/status"; }
# Evidence and diagnostics are exported on every exit path, then the VM powers off.
finish() {
  for d in /run/wpcg-composite-e2e-*; do
    [ -d "$d" ] && cp -a "$d" "$OUT/evidence/" 2>/dev/null
  done
  cp -a /etc/wpcaregrid-deploy/composite-db-policy.json "$OUT/evidence/" 2>/dev/null
  journalctl -b --no-pager -o short-monotonic > "$OUT/logs/journal.log" 2>&1
  cp -a /var/log/audit/audit.log "$OUT/logs/audit.log" 2>/dev/null
  aa-status > "$OUT/logs/aa-status.log" 2>&1
  systemctl list-units --all --no-pager > "$OUT/logs/units.log" 2>&1
  dpkg-query -W > "$OUT/logs/dpkg.log" 2>&1
  dpkg-query -W -f '${Package}\t${Version}\t${Architecture}\n' > "$OUT/logs/dpkg-inventory.tsv" 2>&1
  apt-mark showhold > "$OUT/logs/apt-holds.log" 2>&1
  mkdir -p "$OUT/bundle"
  cp -a /var/cache/apt/archives/*.deb "$OUT/bundle/" 2>/dev/null || true
  cp -a /etc/wpcaregrid-deploy/package-bundle.json "$OUT/package-bundle.json" 2>/dev/null || true
  uname -a > "$OUT/logs/uname.log" 2>&1
  WPCG_ISOLATED_VM_TEST=1 timeout 600 python3 /opt/wpcg-src/deploy/php-fpm-confinement/1.0.32/vm/diag-abstract.py > "$OUT/logs/diag-abstract.log" 2>&1 || true
  cp -a /var/log/mysql-wpcaregrid "$OUT/logs/" 2>/dev/null
  # The fixed test password is public and VM-only; it is still never exported.
  local pw='wpcg-composite-vm-disposable-test-only'
  record "redacted_files=$(grep -rlF -- "$pw" "$OUT" 2>/dev/null | wc -l)"
  grep -rlF -- "$pw" "$OUT" 2>/dev/null | while read -r f; do sed -i "s/$pw/[REDACTED-TEST-PASSWORD]/g" "$f"; done
  record "guest.done=1"
  sync
  tar -C "$OUT" -cf "$OUTDISK" . && sync
  systemctl poweroff --no-block
}
trap finish EXIT
step() {
  local name=$1 limit=$2; shift 2
  local start rc
  start=$(date +%s)
  echo "== step $name (limit ${limit}s): $*"
  timeout --kill-after=30 "$limit" "$@" > "$OUT/logs/$name.log" 2>&1
  rc=$?
  record "$name.rc=$rc"
  record "$name.seconds=$(( $(date +%s) - start ))"
  echo "== step $name rc=$rc"
  return "$rc"
}

record "mode=$MODE"
cd "$PKG/acceptance" || { record "chdir.rc=1"; }
export PYTHONDONTWRITEBYTECODE=1
if step provision 1800 python3 vm-provision.py --host-attestation "$SRC/host-attestation.json"; then
  SECCOMP_OUT=/run/wpcg-composite-e2e-seccomp
  mkdir -p "$SECCOMP_OUT"
  chmod 0700 "$SECCOMP_OUT"
  step seccomp-chain 300 python3 "$PKG/vm/seccomp-chain.py" --output "$SECCOMP_OUT/evidence.json"
  case "$MODE" in
    primitives)
      step integration 900 env WPCG_ISOLATED_VM_TEST=1 python3 vm-integration.py -v \
        KernelIntegration.test_real_supervised_worker_and_root_denials \
        KernelIntegration.test_real_exact_cli_allow_and_exec_deny \
        KernelIntegration.test_real_python_leaf_symlink ;;
    full)
      step integration 1500 env WPCG_ISOLATED_VM_TEST=1 python3 vm-integration.py -v \
        KernelIntegration.test_complete_owned_abc_collection ;;
    *)
      record "integration.rc=2"; echo "unknown mode" ;;
  esac
else
  record "integration.rc=125"
  record "integration.not_started=provision_failed"
fi
