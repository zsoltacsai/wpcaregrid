#!/usr/bin/env bash
# DISPOSABLE_TEST_ONLY: boots the fresh overlay once, installs one exact kernel package and powers off.
set -euo pipefail
WORK=${1:?work directory}
: "${WPCG_KERNEL:?}" "${WPCG_KERNEL_VERSION:?}" "${WPCG_KERNEL_SNAPSHOT:?}"
D=$WORK/kernel-stage; mkdir -p "$D" "$WORK/out"
cat > "$D/install.sh" <<GUEST
#!/bin/bash
# Not directly to the serial port: the login prompt hangs it up while apt is running.
exec > /var/tmp/wpcg-kernel-stage.log 2>&1
set -eux
trap 'set +e; sleep 5; { echo; cat /var/tmp/wpcg-kernel-stage.log; } > /dev/ttyS0; rm -f /var/tmp/wpcg-kernel-stage.log; sync; systemctl poweroff --no-block' EXIT
O="-o Dir::Etc::sourcelist=/run/wpcg-kernel.sources -o Dir::Etc::sourceparts=/dev/null -o APT::Get::List-Cleanup=0 -o DPkg::Lock::Timeout=300"
S=https://snapshot.ubuntu.com/ubuntu/$WPCG_KERNEL_SNAPSHOT
printf 'Types: deb\nURIs: %s\nSuites: resolute resolute-updates resolute-security\nComponents: main\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n' "\$S" > /run/wpcg-kernel.sources
apt-get -q \$O -o Acquire::Check-Valid-Until=false -o Acquire::Retries=5 -o APT::Update::Error-Mode=any update
DEBIAN_FRONTEND=noninteractive apt-get -q \$O -o Acquire::Retries=5 install -y --no-install-recommends \
  linux-image-$WPCG_KERNEL=$WPCG_KERNEL_VERSION linux-modules-$WPCG_KERNEL=$WPCG_KERNEL_VERSION
test -s /boot/vmlinuz-$WPCG_KERNEL
test -s /boot/initrd.img-$WPCG_KERNEL
rm -rf /var/lib/apt/lists/*
echo WPCG_KERNEL_STAGE_OK
GUEST
python3 - "$D/install.sh" "$D/user-data" <<'PY'
import base64, sys
script = base64.b64encode(open(sys.argv[1], 'rb').read()).decode()
open(sys.argv[2], 'w').write('''#cloud-config
ssh_pwauth: false
disable_root: true
package_update: false
package_upgrade: false
bootcmd:
  - [systemctl, mask, --now, apt-daily.timer, apt-daily-upgrade.timer, apt-daily.service, apt-daily-upgrade.service, unattended-upgrades.service]
write_files:
  - path: /run/wpcg-kernel-install.sh
    permissions: '0700'
    encoding: b64
    content: %s
runcmd:
  - [bash, /run/wpcg-kernel-install.sh]
''' % script)
PY
printf 'instance-id: wpcg-kernel-stage\nlocal-hostname: wpcg-composite-vm\n' > "$D/meta-data"
cloud-localds "$D/seed.img" "$D/user-data" "$D/meta-data"
cp /usr/share/OVMF/OVMF_VARS_4M.fd "$D/vars.fd"
set +e
timeout --kill-after=30 1200 qemu-system-x86_64 -machine q35,accel=kvm -cpu host -smp 2 -m 4096 \
  -drive "if=pflash,format=raw,unit=0,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd" \
  -drive "if=pflash,format=raw,unit=1,file=$D/vars.fd" \
  -display none -monitor none -serial "file:$D/console.log" -no-reboot \
  -drive "file=$WORK/overlay.qcow2,if=virtio,format=qcow2" \
  -drive "file=$D/seed.img,if=virtio,format=raw,readonly=on" \
  -nic user,model=virtio-net-pci
rc=$?
set -e
cp "$D/console.log" "$WORK/out/kernel-stage-console.log" || true
[ "$rc" -eq 0 ] || { echo "::error::kernel stage VM exited $rc"; tail -40 "$D/console.log"; exit 1; }
tr -d '\r' < "$D/console.log" | grep '^WPCG_KERNEL_STAGE_OK' > /dev/null || { echo '::error::kernel stage failed'; tail -60 "$D/console.log"; exit 1; }
echo "kernel stage ok: $WPCG_KERNEL"
