#!/usr/bin/env bash
# DISPOSABLE_TEST_ONLY -- boots the disposable composite 1.0.32 review VM on a GitHub-hosted
# Ubuntu runner and returns its evidence. Usage: host-run.sh primitives|full WORKDIR
#
# Fail closed: no /dev/kvm, no qemu, a checksum mismatch, a VM timeout, a missing status or a
# nonzero guest step is a failure. There is no TCG fallback: emulation would change the kernel,
# KVM detection and timing semantics the collector relies on. No secret is used; no other host
# is contacted except the pinned image URL and the pinned Ubuntu apt snapshot (inside the VM).
set -euo pipefail
MODE=${1:?mode primitives|full}
WORK=${2:?work directory}
case "$MODE" in primitives|full) ;; *) echo "unknown mode" >&2; exit 2 ;; esac
ROOT=$(cd "$(dirname "$0")/../../../.." && pwd)
PKG=$ROOT/deploy/php-fpm-confinement/1.0.32
VM_TIMEOUT=${WPCG_VM_TIMEOUT_SECONDS:-3000}
fail() { echo "::error::$*" >&2; exit 1; }

[ -c /dev/kvm ] || fail "/dev/kvm absent: refusing TCG fallback"
if ! { [ -r /dev/kvm ] && [ -w /dev/kvm ]; }; then fail "/dev/kvm not accessible to this user"; fi
# UEFI firmware (OVMF) from the runner's distribution package; no BIOS/SeaBIOS boot path.
OVMF_CODE=/usr/share/OVMF/OVMF_CODE_4M.fd
OVMF_VARS_TEMPLATE=/usr/share/OVMF/OVMF_VARS_4M.fd
for fw in "$OVMF_CODE" "$OVMF_VARS_TEMPLATE"; do
  [ -r "$fw" ] || fail "missing UEFI firmware: $fw (install ovmf)"
done
for tool in qemu-system-x86_64 qemu-img cloud-localds sha256sum curl tar python3; do
  command -v "$tool" > /dev/null || fail "missing host tool: $tool"
done
# VM sizing fits the standard hosted runner; refuse a host that cannot hold it.
VM_MEMORY_MIB=4096
VM_CPUS=2
host_mem_mib=$(( $(awk '/^MemTotal:/ {print $2}' /proc/meminfo) / 1024 ))
host_cpus=$(nproc)
[ "$host_mem_mib" -ge $(( VM_MEMORY_MIB + 2048 )) ] || fail "host memory ${host_mem_mib} MiB < VM ${VM_MEMORY_MIB} MiB + 2048 MiB headroom"
[ "$host_cpus" -ge "$VM_CPUS" ] || fail "host has ${host_cpus} CPUs < ${VM_CPUS}"
mkdir -p "$WORK"; WORK=$(cd "$WORK" && pwd)
mkdir -p "$WORK/stage/src" "$WORK/out"

read -r URL SHA ASSET PREFIX MANIFEST_URL MANIFEST_SHA SIG_URL SIG_SHA < <(python3 - "$PKG/contract.json" <<'PY'
import json, sys
spec = json.load(open(sys.argv[1]))['database_policy']['disposable_test_anchor']
image = spec['image']
print(image['url'], image['sha256'], spec['dmi_chassis_asset_tag'],
      spec['dmi_product_serial_prefix'], image['signed_manifest_url'],
      image['signed_manifest_sha256'], image['signed_manifest_signature_url'],
      image['signed_manifest_signature_sha256'])
PY
)
BASE="$WORK/base.img"
# The image URL/SHA and both signed-manifest pins are source-pinned in contract.json.
# Fetch the published SHA256SUMS and its detached signature too, verify their exact
# pinned bytes, and require the manifest to name this image with this digest. This
# does not replace a local gpgv check of the detached signature: the key fingerprint
# is recorded in the contract and the evidence, and the pinned SHA256SUMS bytes are
# the authority used by the hard image checksum below.
for pair in "$MANIFEST_URL $MANIFEST_SHA $WORK/SHA256SUMS" "$SIG_URL $SIG_SHA $WORK/SHA256SUMS.gpg"; do
  set -- $pair
  curl -fsSL --retry 3 --max-time 120 -o "$3.part" "$1" || fail "cannot fetch pinned image metadata: $1"
  mv "$3.part" "$3"
  echo "$2  $3" | sha256sum -c - || fail "pinned image metadata mismatch: $3"
done
grep -Fqx "$SHA *$(basename "$URL")" "$WORK/SHA256SUMS" || fail "signed image manifest does not name the pinned image digest"
if [ ! -f "$BASE" ]; then
  curl -fsSL --retry 3 --max-time 900 -o "$BASE.part" "$URL"
  mv "$BASE.part" "$BASE"
fi
echo "$SHA  $BASE" | sha256sum -c - || fail "cloud image checksum mismatch"
qemu-img create -q -f qcow2 -F qcow2 -b "$BASE" "$WORK/overlay.qcow2" 24G

NONCE=$(od -An -tx1 -N16 /dev/urandom | tr -d ' \n')
SERIAL="$PREFIX$NONCE"
# Only the two package trees the guest needs; root-owned, never group/other writable.
tar -C "$ROOT" --owner=0 --group=0 --numeric-owner --mode=go-w -cf - \
  deploy/php-fpm-confinement/1.0.32 deploy/php-fpm-confinement/1.0.31 \
  deploy/php-fpm-confinement/1.0.30 | tar -C "$WORK/stage/src" -xf -
python3 - "$WORK/stage/src/host-attestation.json" "$URL" "$SHA" "$SERIAL" "$MODE" \
  "$MANIFEST_SHA" "$SIG_SHA" <<'PY'
import json, sys
out, url, sha, serial, mode, manifest, signature = sys.argv[1:]
json.dump({'image_url': url, 'image_sha256': sha,
           'image_manifest_sha256': manifest,
           'image_manifest_signature_sha256': signature,
           'verified_by': 'host-run.sh pinned SHA256 for image and both signed-manifest files before boot',
           'dmi_product_serial': serial, 'mode': mode}, open(out, 'w'), indent=2, sort_keys=True)
PY
tar -C "$WORK/stage/src" --owner=0 --group=0 --numeric-owner -cf "$WORK/input.tar" .
truncate -s 2G "$WORK/output.raw"

cat > "$WORK/user-data" <<'YAML'
#cloud-config
ssh_pwauth: false
disable_root: true
package_update: false
package_upgrade: false
bootcmd:
  - [systemctl, mask, --now, apt-daily.timer, apt-daily-upgrade.timer, apt-daily.service, apt-daily-upgrade.service, unattended-upgrades.service]
runcmd:
  - [bash, -c, "mkdir -m 0755 -p /opt/wpcg-src && tar -C /opt/wpcg-src --no-same-owner -xf /dev/disk/by-id/virtio-wpcg-input && chown -R root:root /opt/wpcg-src && exec bash /opt/wpcg-src/deploy/php-fpm-confinement/1.0.32/vm/guest-run.sh"]
YAML
printf 'instance-id: wpcg-composite-%s\nlocal-hostname: wpcg-composite-vm\n' "$NONCE" > "$WORK/meta-data"
cloud-localds "$WORK/seed.img" "$WORK/user-data" "$WORK/meta-data"

cp "$OVMF_VARS_TEMPLATE" "$WORK/ovmf-vars.fd"
# A guest that writes nothing to the serial console within BOOT_SILENCE seconds never reached
# firmware/kernel output; stop early with a diagnostic instead of burning the whole timeout.
BOOT_SILENCE=${WPCG_VM_BOOT_SILENCE_SECONDS:-300}
: > "$WORK/console.log"
started=$(date +%s)
set +e
timeout --kill-after=60 "$VM_TIMEOUT" qemu-system-x86_64 \
  -machine q35,accel=kvm -cpu host -smp "$VM_CPUS" -m "$VM_MEMORY_MIB" \
  -drive "if=pflash,format=raw,unit=0,readonly=on,file=$OVMF_CODE" \
  -drive "if=pflash,format=raw,unit=1,file=$WORK/ovmf-vars.fd" \
  -display none -monitor none -serial "file:$WORK/console.log" -no-reboot \
  -smbios "type=1,serial=$SERIAL" -smbios "type=3,asset=$ASSET" \
  -drive "file=$WORK/overlay.qcow2,if=virtio,format=qcow2" \
  -drive "file=$WORK/seed.img,if=virtio,format=raw,readonly=on" \
  -drive "file=$WORK/input.tar,if=none,id=wpcginput,format=raw,readonly=on" \
  -device "virtio-blk-pci,drive=wpcginput,serial=wpcg-input" \
  -drive "file=$WORK/output.raw,if=none,id=wpcgoutput,format=raw" \
  -device "virtio-blk-pci,drive=wpcgoutput,serial=wpcg-output" \
  -nic user,model=virtio-net-pci 2> "$WORK/qemu-stderr.log" &
qemu_pid=$!
boot_silent=0
while kill -0 "$qemu_pid" 2> /dev/null; do
  if [ ! -s "$WORK/console.log" ] && [ $(( $(date +%s) - started )) -ge "$BOOT_SILENCE" ]; then
    boot_silent=1
    kill "$qemu_pid" 2> /dev/null
    break
  fi
  [ -s "$WORK/console.log" ] && break
  sleep 5
done
wait "$qemu_pid"
qemu_rc=$?
set -e
echo "qemu_rc=$qemu_rc seconds=$(( $(date +%s) - started )) boot_silent=$boot_silent" | tee "$WORK/host-status"
cp "$WORK/console.log" "$WORK/out/console.log" 2>/dev/null || true
cp "$WORK/qemu-stderr.log" "$WORK/out/qemu-stderr.log" 2>/dev/null || true
cp "$WORK/SHA256SUMS" "$WORK/out/image-SHA256SUMS" 2>/dev/null || true
cp "$WORK/SHA256SUMS.gpg" "$WORK/out/image-SHA256SUMS.gpg" 2>/dev/null || true
cp "$WORK/host-status" "$WORK/out/host-status"
[ "$boot_silent" -eq 0 ] || fail "no serial console output within ${BOOT_SILENCE}s: firmware/boot hang; see qemu-stderr.log"

tar -C "$WORK/out" -xf "$WORK/output.raw" || fail "no guest output archive (VM timeout or crash); see console.log"
cp "$WORK/console.log" "$WORK/out/console.log" 2>/dev/null || true
cp "$WORK/host-status" "$WORK/out/host-status"
PW='wpcg-composite-vm-disposable-test-only'
{ grep -rlF -- "$PW" "$WORK/out" || true; } | while read -r f; do sed -i "s/$PW/[REDACTED-TEST-PASSWORD]/g" "$f"; done
cat "$WORK/out/status"
[ "$qemu_rc" -eq 0 ] || fail "qemu exited $qemu_rc"
grep -qx 'guest.done=1' "$WORK/out/status" || fail "guest did not finish"
if ! grep -qx 'provision.rc=0' "$WORK/out/status"; then
  # Surface the provisioner's own bounded reason in the GitHub annotation/check-run
  # output. The full log stays in the artifact; this only makes a failure actionable
  # without an authenticated log download.
  if [ -s "$WORK/out/logs/provision.log" ]; then
    grep -a '"event": "provision_failed"' "$WORK/out/logs/provision.log" | tail -n 1 | cut -c1-900 | \
      while IFS= read -r line; do echo "::error::provision_failed: $line"; done
    tail -n 8 "$WORK/out/logs/provision.log" | cut -c1-900 | \
      while IFS= read -r line; do echo "::error::provision log: $line"; done
  fi
  fail "disposable VM provisioning failed"
fi
if ! grep -qx 'seccomp-chain.rc=0' "$WORK/out/status"; then
  if [ -s "$WORK/out/logs/seccomp-chain.log" ]; then
    tail -n 12 "$WORK/out/logs/seccomp-chain.log" | cut -c1-900 | \
      while IFS= read -r line; do echo "::error::seccomp-chain: $line"; done
  fi
  fail "pinned seccomp production chain failed"
fi
if ! grep -qx 'integration.rc=0' "$WORK/out/status"; then
  if [ -s "$WORK/out/logs/integration.log" ]; then
    tail -n 30 "$WORK/out/logs/integration.log" | cut -c1-900 | \
      while IFS= read -r line; do echo "::error::integration: $line"; done
  fi
  fail "VM $MODE tests failed"
fi
echo "VM $MODE run completed (DISPOSABLE_TEST_ONLY; not production or Owner acceptance)"
