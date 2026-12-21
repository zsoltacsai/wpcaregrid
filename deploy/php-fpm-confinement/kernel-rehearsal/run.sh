#!/usr/bin/env bash
# DISPOSABLE_TEST_ONLY rehearsal: the unchanged 1.0.31 VM harness, but the guest runs the kernel named here.
# Usage: run.sh primitives|full WORKDIR
#
# The packages 1.0.30 and 1.0.31 stay byte-identical. The pinned host-run.sh is copied and gets one extra step: after the
# overlay disk is created, a first boot installs the kernel from its own pinned apt snapshot and powers off. The second
# boot is the original harness. The result is a rehearsal, never production, admission or Owner acceptance evidence.
set -euo pipefail
export WPCG_KERNEL=7.0.0-48-generic WPCG_KERNEL_VERSION=7.0.0-48.48 WPCG_KERNEL_SNAPSHOT=20261215T000000Z
MODE=${1:?mode}; WORK=${2:?work directory}
export WPCG_KERNEL_STAGE=$(cd "$(dirname "$0")" && pwd)/kernel-stage.sh
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
SRC=$ROOT/deploy/php-fpm-confinement/1.0.31/vm/host-run.sh
echo "e1e818717201363362351e5241a7c28d4daa12706bf683797be58bab9b1dd358  $SRC" | sha256sum -c -
mkdir -p "$WORK"
python3 - "$SRC" "$WORK/host-run-rehearsal.sh" "$ROOT" <<'PY'
import sys
source, target, root = sys.argv[1:]
text = open(source).read()
def once(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)
once('ROOT=$(cd "$(dirname "$0")/../../../.." && pwd)\n', 'ROOT=%s\n' % root)
once('"$WORK/overlay.qcow2" 24G\n', '"$WORK/overlay.qcow2" 24G\nbash "$WPCG_KERNEL_STAGE" "$WORK"\n')
open(target, 'w').write(text)
PY
bash "$WORK/host-run-rehearsal.sh" "$MODE" "$WORK"
grep -q " $WPCG_KERNEL " "$WORK/out/logs/uname.log" || { echo "::error::guest did not run $WPCG_KERNEL"; cat "$WORK/out/logs/uname.log"; exit 1; }
echo "REHEARSAL_OK mode=$MODE kernel=$WPCG_KERNEL (DISPOSABLE_TEST_ONLY)"
