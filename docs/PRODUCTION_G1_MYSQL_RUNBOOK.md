# Production G1 MySQL — operator runbook (GO-0 … GO-5)

Scope: remove the statically installed #325 package, install the #328 package
(`zz-` option files) and prepare — but, per gate, only with explicit Owner approval —
provision, initialize and start the two isolated MySQL 8.4 instances
`wpcaregrid-production` (127.0.0.1:3308) and `wpcaregrid-production-restore`
(127.0.0.1:3309). The existing `mysql.service` (3306) is never touched.

Companion documents: `docs/PRODUCTION_G1_MYSQL_PROVISIONING.md` (package contract,
why `zz-`), `scripts/production-g1-ops/` (the tools below, pinned by SHA-256).

## GO-5.4b — exact AppArmor label matcher update

The GO-5.4a helper can report a stacked label when systemd starts MySQL beneath
the enforced G1 profile. The exact accepted values are
`wpcaregrid-mysql-production (enforce)` or
`unconfined//&wpcaregrid-mysql-production (enforce)`, and the corresponding
restore profile values. All other profiles, stacks, suffixes, and modes remain
refused. Before another G1 start, use the reviewed GO-5.4b source commit and
run `GO54B-HELPER-LABEL-UPGRADE.md`: it atomically updates only the helper and
manifest from the installed 9ff1/25d8 pair to helper
`08f82f001949ca760088c41bcf2f54bb0165bc68540d3e6b5e268e0aeba2d1bb` and
manifest `80e6b4da51e2f3f132b67e49d41247bd0d3256d1a4357362b70af8b452ddf5de`.
The updater requires both dedicated G1 units inactive and proves that the
general `mysql.service` PID, both initialized datadirs, both logs, contract,
and AppArmor profiles stay unchanged. It does not start either instance.

After the updater prints `G1_GO54B_LABEL_HELPER_UPGRADE=PASS`, verify the two
installed artifacts directly: helper SHA-256
`08f82f001949ca760088c41bcf2f54bb0165bc68540d3e6b5e268e0aeba2d1bb` and manifest
SHA-256 `80e6b4da51e2f3f132b67e49d41247bd0d3256d1a4357362b70af8b452ddf5de`.
Require root:root ownership and modes 0755 (helper) / 0644 (manifest), then run
the installed helper's `verify-install` and `preflight --instance` for both
instances. `g1-state-check.py 328h` is a historical GO-4b check and is not valid
for the provisioned post-GO-5.4a host state.

```bash
printf '%s  %s\n' \
  08f82f001949ca760088c41bcf2f54bb0165bc68540d3e6b5e268e0aeba2d1bb /usr/local/libexec/wpcaregrid-g1-mysql.py \
  80e6b4da51e2f3f132b67e49d41247bd0d3256d1a4357362b70af8b452ddf5de /usr/local/libexec/production_g1_mysql_manifest.json \
  | sha256sum -c --strict -
[ "$(stat -c '%u:%g:%a' /usr/local/libexec/wpcaregrid-g1-mysql.py)" = '0:0:755' ]
[ "$(stat -c '%u:%g:%a' /usr/local/libexec/production_g1_mysql_manifest.json)" = '0:0:644' ]
python3 -I -B /usr/local/libexec/wpcaregrid-g1-mysql.py verify-install
python3 -I -B /usr/local/libexec/wpcaregrid-g1-mysql.py preflight --instance wpcaregrid-production
python3 -I -B /usr/local/libexec/wpcaregrid-g1-mysql.py preflight --instance wpcaregrid-production-restore
```

The GO-5.4b-aware read-only runtime acceptance script is not part of the immutable
GO-0 toolkit. Acquire it from the same exact reviewed source commit used for the
GO-5.4b payload, verify its SHA-256 before execution, and run it against the
original `mysql.service` MainPID:

```bash
M=<exact-reviewed-40-hex-source-commit>
B="https://raw.githubusercontent.com/zsoltacsai/wpcaregrid/$M/scripts/production-g1-ops"
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
  --tlsv1.2 --max-time 60 -o /root/go5-runtime-acceptance-go54b.py \
  "$B/go5-runtime-acceptance.py"
echo '6f585292a68ced7a860e05d8e39432be7b5f3deae8deda3d4c157c4c814752a0  /root/go5-runtime-acceptance-go54b.py' \
  | sha256sum -c --strict -
chmod 0700 /root/go5-runtime-acceptance-go54b.py
python3 -I -B /root/go5-runtime-acceptance-go54b.py --mysql-main-pid <GO-1-MainPID>
```

Only after the separate GO-5.4 Owner authorization, start production once and
restore once in sequence, running `verify-running` after each start, then run the
verified runtime acceptance. Do not retry a failed start; preserve both
datadirs. This G1 runtime acceptance does not select an application release SHA,
configure `.env`, run migrations, or authorize public traffic.

## Rules that apply to every gate

* Each gate is a separate Owner approval. A gate ends with exactly one result line
  `<TAG>=PASS` (exit 0) or `<TAG>=STOP;CODE=<cause>` (non-zero). Anything else is a STOP.
* On STOP: do not retry, do not "fix up" by hand, do not continue to the next gate.
  Report the complete output. Nothing in this runbook deletes data or restarts
  `mysql.service`.
* All read-only checks are idempotent and may be repeated at any time.
* The tools read; only GO-2 (rollback), GO-4 (`install`) and GO-5 (`provision-paths`,
  `initialize`, `start`) change the host, and each of them changes only the named files.

## Tools and pins

| Item | Pinned by |
| --- | --- |
| Package `#328` | merge commit `bb7e20e8c62d7977b7f2650b39d76d9b203198c4` (four files, hashes in `go3-fetch-package.sh`) |
| Toolkit `scripts/production-g1-ops/` | the merge commit of the toolkit PR and the SHA-256 of its `SHA256SUMS` (printed in the hand-over, verified by GO-0) |

## GO-0 — fetch and verify the operator toolkit (writes under `/root/` only)

The pins below are the authorized GO-0 toolkit commit and its manifest SHA-256. The block
creates a fresh, uniquely named incoming directory and promotes it only after every file,
metadata check, and exact-count check passes. A failed attempt leaves its unique incoming
directory in place for read-only investigation; reruns get a new path.

```bash
( set -euo pipefail; umask 077
  OPS_SHA=0951d9e829364296796a1d4acd303feef698cbc7
  SUMS_SHA256=70f92e3a2aba84ca13f5d6c81f732be605c50a09531308878991f7b671c48a9e
  [[ $OPS_SHA =~ ^[0-9a-f]{40}$ && $SUMS_SHA256 =~ ^[0-9a-f]{64}$ ]] || { echo "STOP: pins malformed"; exit 1; }
  RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)-$(od -An -N4 -tx1 /dev/urandom | tr -d '[:space:]')"
  [[ $RUN_ID =~ ^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$ ]] || { echo "STOP: run id malformed"; exit 1; }
  D=/root/wpcg-g1-ops-${OPS_SHA:0:7}; W="$D.incoming-${RUN_ID}-UNVERIFIED"
  LEGACY_W="$D.incoming-UNVERIFIED"
  [[ "$W" != "$LEGACY_W" ]] || { echo "STOP: incoming path must be unique"; exit 1; }
  [ "$(id -u)" = 0 ] || { echo "STOP: not root"; exit 1; }
  for p in "$D" "$W"; do { [ ! -e "$p" ] && [ ! -L "$p" ]; } || { echo "STOP: $p exists"; exit 1; }; done
  install -d -o root -g root -m 0700 "$W"; cd "$W"
  [ "$(stat -c '%u:%g:%a' -- .)" = "0:0:700" ] || { echo "STOP: incoming directory metadata"; exit 1; }
  B=https://raw.githubusercontent.com/zsoltacsai/wpcaregrid/$OPS_SHA/scripts/production-g1-ops
  get() { curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --tlsv1.2 \
               --max-filesize 2000000 --max-time 60 --output "$1" "$B/$1" </dev/null; }
  get SHA256SUMS || { echo "STOP: download failed: SHA256SUMS"; exit 1; }
  echo "$SUMS_SHA256  SHA256SUMS" | sha256sum -c --strict - >/dev/null || { echo "STOP: SHA256SUMS hash mismatch"; exit 1; }
  [ "$(wc -l < SHA256SUMS)" = 23 ] || { echo "STOP: manifest entry count"; exit 1; }
  [ "$(awk '{print $2}' SHA256SUMS | LC_ALL=C sort -u | wc -l)" = 23 ] || { echo "STOP: duplicate manifest filename"; exit 1; }
  while read -r digest name; do
    [[ $name =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ && $digest =~ ^[0-9a-f]{64}$ ]] || { echo "STOP: bad SHA256SUMS entry"; exit 1; }
    get "$name" || { echo "STOP: download failed: $name"; exit 1; }
  done < SHA256SUMS
  sha256sum -c --strict SHA256SUMS >/dev/null || { echo "STOP: file hash mismatch"; exit 1; }
  [ "$(ls -A | wc -l)" = 24 ] || { echo "STOP: unexpected file count"; exit 1; }
  for f in *; do
    [[ -f "$f" && ! -L "$f" ]] || { echo "STOP: non-regular toolkit entry"; exit 1; }
    [ "$(stat -c '%u:%g:%a' -- "$f")" = "0:0:600" ] || { echo "STOP: toolkit file metadata"; exit 1; }
  done
  cd /
  python3 - "$W" "$D" <<'PY'
import ctypes
import errno
import os
import sys

try:
    renameat2 = ctypes.CDLL(None, use_errno=True).renameat2
except AttributeError:
    print("STOP: atomic renameat2(RENAME_NOREPLACE) is unavailable", file=sys.stderr)
    raise SystemExit(2)
renameat2.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
renameat2.restype = ctypes.c_int
result = renameat2(-100, os.fsencode(sys.argv[1]), -100, os.fsencode(sys.argv[2]), 1)
if result == 0:
    raise SystemExit(0)
error = ctypes.get_errno()
if error == errno.EEXIST:
    print("STOP: final destination already exists", file=sys.stderr)
else:
    print(f"STOP: atomic promotion failed (errno={error})", file=sys.stderr)
raise SystemExit(1 if error == errno.EEXIST else 2)
PY
  { [ ! -e "$W" ] && [ ! -L "$W" ] && [ -d "$D" ] && [ ! -L "$D" ]; } || { echo "STOP: promotion collision or incomplete rename"; exit 1; }
  [ "$(stat -c '%u:%g:%a' -- "$D")" = "0:0:700" ] || { echo "STOP: promoted directory metadata"; exit 1; }
  cd "$D"
  echo "$SUMS_SHA256  SHA256SUMS" | sha256sum -c --strict - >/dev/null || { echo "STOP: promoted manifest hash mismatch"; exit 1; }
  sha256sum -c --strict SHA256SUMS >/dev/null || { echo "STOP: promoted file hash mismatch"; exit 1; }
  [ "$(ls -A | wc -l)" = 24 ] || { echo "STOP: promoted file count"; exit 1; }
  for f in *; do
    [[ -f "$f" && ! -L "$f" ]] || { echo "STOP: promoted non-regular entry"; exit 1; }
    [ "$(stat -c '%u:%g:%a' -- "$f")" = "0:0:600" ] || { echo "STOP: promoted file metadata"; exit 1; }
  done
  echo "G1_GO0_TOOLKIT=PASS $D" )
```

From here on `OPS=/root/wpcg-g1-ops-<sha7>`.

## GO-0 recovery after an interrupted download (Owner GO required; plan only)

The Owner's read-only VPS inspection found `/root/wpcg-g1-ops-cc46e2a.incoming-UNVERIFIED`
as `root:root 0700`, with the pinned manifest hash correct, 11 of 21 listed toolkit files
present and checksum-correct, 10 missing, and no extra files. The final
`/root/wpcg-g1-ops-cc46e2a` directory was absent. This is an incomplete toolkit and remains
**HOLD**; it is not installable or usable.

Preserve that incoming directory unchanged as recovery evidence. Do not resume into it,
copy files out of it, delete it, or rename it. The GO-0 block above now creates a fresh
directory named from a UTC timestamp and random nonce; it never uses the old fixed incoming
path. It requires both the final destination and generated incoming path to be absent and
not symlinks. Each run downloads all 23 files again from the commit pinned in the GO-0 block above
(`0951d9e829364296796a1d4acd303feef698cbc7`) and does not overwrite or trust the 11
files in the preserved directory.

After a separate Owner GO, the exact root-console block above is the recovery procedure.
It pins toolkit commit `0951d9e829364296796a1d4acd303feef698cbc7` and manifest SHA-256
`70f92e3a2aba84ca13f5d6c81f732be605c50a09531308878991f7b671c48a9e`, verifies 23 unique
safe filenames including the GO-5.4a tools, checks every file checksum, exact file
count, regular-file type, `root:root 0600` file metadata, and `root:root 0700` directory
metadata. Promotion uses Linux `renameat2(..., RENAME_NOREPLACE)` through libc, which performs
an atomic rename only when the destination does not exist. Missing `renameat2`, any error,
or an existing destination stops the procedure; it does not fall back to `mv` or a racy
existence-check-plus-rename. It then rechecks the manifest, every file hash,
destination type/mode, and exact count after the rename. Keep the original incomplete
directory untouched after a successful fresh download as well. Mark `VERIFIED_COMPLETE`
only after the post-promotion checks pass.

**STOP** on a malformed pin/run ID, existing or symlinked incoming/final path, invalid or
duplicate manifest entry, checksum/pin mismatch, missing/extra file, wrong type/owner/mode,
failed download, interrupted command, or failed/no-replace promotion or post-promotion
verification. Preserve all directories for read-only investigation; cleanup or another
GO-0 attempt requires a separate Owner decision. This plan authorizes no root command or
GO-0 execution.

### Pre-push verification

Before committing a GO-0 runbook or regression-test change, run the complete
`PYTHONDONTWRITEBYTECODE=1 python3 scripts/tests/production-g1-ops-test.py` suite, the
embedded GO-0 Bash syntax check, manifest/name and no-replace regressions, and
`git diff --check`. Record pass, skip, and failure counts. Docker/MySQL-dependent skips
are not passes; the corresponding required CI job must complete successfully before
claiming full validation or starting another CI run.

## GO-1 — preflight of the installed #325 state (read-only, done before; repeatable)

```bash
python3 -I -B "$OPS/g1-state-check.py" 325      # G1_GO1_PREFLIGHT=PASS
```

Expected: nine #325 files exact, both G1 units inactive, both profiles loaded in
`enforce`, effective `ExecStart` correct, no G1 data/tmp/log/socket paths, `mysql.service`
active with 3306 listening, 3308/3309 free, vendor template unchanged. Note the printed
`mysql.service MainPID=` — GO-5 compares against it.

## GO-2 — remove exactly the #325 artifacts (Owner approval)

Removes only the nine hash-identified files and the two empty drop-in directories and
unloads only the two named profiles. Pass 1 verifies every target (type, owner, mode,
SHA-256), inactivity of both units and the profile state before anything changes; each
file is verified again immediately before it is removed. The first error stops
everything and prints which profiles were unloaded and which files were removed.

```bash
bash "$OPS/go2-rollback.sh"                     # G1_GO2_ROLLBACK=PASS
python3 -I -B "$OPS/g1-state-check.py" clean    # G1_GO2_ROLLBACK_VERIFY=PASS
```

STOP handling: a `G1_GO2_ROLLBACK=STOP` line names `PROFILES_UNLOADED` and
`FILES_REMOVED`; the partial state is preserved. Re-running `g1-state-check.py 325` shows
what is left. Recovery is a fresh Owner decision (the #325 package could be reinstalled
from its pinned commit); never delete by hand.

## GO-3 — fetch and verify the #328 package (Owner approval; creates `/root/wpcg-production-g1-mysql-bb7e20e`)

```bash
bash "$OPS/go3-fetch-package.sh"                # G1_GO3_DOWNLOAD=PASS (pinned commit + hashes)
PKG=/root/wpcg-production-g1-mysql-bb7e20e
python3 -I -B "$OPS/go3-manifest-check.py" "$PKG"        # G1_GO3_MANIFEST=PASS
bash "$OPS/go3-apparmor-compile.sh" "$PKG"               # G1_GO3_APPARMOR_COMPILE=PASS (no kernel load)
python3 -I -B "$OPS/go3-effective-config-dryrun.py" "$PKG"   # G1_GO3_DRYRUN=PASS
```

`go3-fetch-package.sh` refuses an existing target or staging directory, downloads only
from the pinned commit over HTTPS, checks `SHA256SUMS` on its own, every source file
against the pinned hash and `sha256sum -c --strict`, and renames the verified directory
only at the end; a failed download leaves only the `…incoming-UNVERIFIED` directory.
The dry-run mirrors the host's real option-file directories in a private temporary
tree, leaves out the #325 `90-` files, adds the two `zz-` files and resolves the options
with the real `my_print_defaults`; it can run before or after GO-2 and changes nothing.
Expected after GO-2: all 13 contract options correct for both instances. A `MISMATCH`
names the instance, the option and the host option-file line that overrides it.

## GO-4 — install the package (Owner approval; changes the host)

Preconditions (run, all must PASS): `g1-state-check.py clean`, GO-3 complete, the package
hashes re-verified:

```bash
python3 -I -B "$OPS/g1-state-check.py" clean            # G1_GO2_ROLLBACK_VERIFY=PASS
cd "$PKG" && sha256sum -c --strict SHA256SUMS            # all OK
python3 -I ./production-g1-mysql.py install              # installer PASS line, exit 0
python3 -I -B "$OPS/g1-state-check.py" 328               # G1_GO4_POSTINSTALL=PASS
python3 -I -B "$OPS/g1-effective-config-check.py"        # G1_EFFECTIVE_CONFIG=PASS
```

`install` writes the nine files (no-overwrite), loads only the two named profiles and runs
`systemctl daemon-reload`; it does not initialize MySQL or start a unit. Its own failure
rollback covers only what that run created. Afterwards the engine checks the installed
bytes, owners, modes, drop-in directories, both profiles in `enforce`, the effective
`ExecStart`/`ExecStartPre`, absence of runtime paths, `mysql.service` (3306) and the vendor
template.

STOP after a failed `install`: if the installer reports
`install_rollback_incomplete_preserve_files`, nothing is deleted automatically; report and
decide (the state is then exactly what `g1-state-check.py 328`/`clean` print).

## GO-4b — log-directory hotfix of the installed helper (Owner approval; replaces two installed files)

Why: the helper installed by GO-4 refuses `/var/log/mysql` unless it is `mysql:adm 02750`; Ubuntu 26.04.1
ships `0750` and `provision-paths` stops with `managed_directory_mode_invalid` (nothing is created before that
check). The hotfix package accepts exactly `0750` and `02750` (see the package document). The installer is
no-overwrite, so GO-4b replaces **only** `/usr/local/libexec/wpcaregrid-g1-mysql.py` and
`/usr/local/libexec/production_g1_mysql_manifest.json`; the contract, the option files, the AppArmor profiles and
the systemd drop-ins stay byte-identical (the tool refuses to run otherwise). `<MERGE_SHA>` is the 40-hex merge
commit of the hotfix pull request, `OPS` is the toolkit directory fetched by GO-0 from that same commit.

```bash
python3 -I -B "$OPS/g1-state-check.py" 328                   # G1_GO4_POSTINSTALL=PASS  (old installed state, nothing provisioned)
bash "$OPS/go4b-fetch-hotfix-package.sh" <MERGE_SHA>         # G1_GO4B_DOWNLOAD=PASS    (new dir /root/wpcg-production-g1-mysql-hf-<sha7>)
HF=/root/wpcg-production-g1-mysql-hf-<sha7>
python3 -I -B "$OPS/go3-manifest-check.py" "$HF"             # G1_GO3_MANIFEST=PASS
python3 -I -B "$OPS/go4b-upgrade-installed-helper.py" "$HF"  # G1_GO4B_HELPER_UPGRADE=PASS
python3 -I -B "$OPS/g1-state-check.py" 328h                  # G1_GO4B_POSTUPGRADE=PASS
python3 -I -B "$OPS/g1-effective-config-check.py"            # G1_EFFECTIVE_CONFIG=PASS
```

The upgrade tool checks before any write: the package files (hash-pinned, root-owned directory), the installed
helper/contract/manifest (old pinned hashes, owner, mode, no symlink), both G1 units inactive and no leftover
temporary file. Each file is replaced by a same-directory temporary file, `fsync` and atomic `rename`; afterwards
the new helper's static verification (`verify_static_install()`, the same check `install` ends with: bundle, systemd,
AppArmor) must pass, otherwise the old bytes are restored (`ROLLED_BACK=yes`). It deliberately does not call the helper's
`verify-install` command: that also runs `mysqld --validate-config`, which needs the instance tmpdirs created only by
`provision-paths`, so it fails on every host between GO-4 and GO-5.1 (the first GO-4b attempt stopped with
`verify_install_failed` for exactly this reason; nothing was changed, the rollback restored the old files). A second
run reports `NOTE=already_upgraded`. State `328` in `g1-state-check.py` is the old installed state, `328h` the
hotfix state. `provision-paths` (GO-5.1) is a separate gate afterwards.

## GO-5.2 hotfix — base-config symlink (Owner approval; replaces the same two installed files)

Why: GO-5.2 `verify-install` stopped with `G1_MYSQL=STOP;CODE=managed_file_type_invalid` because Ubuntu provides
`/etc/mysql/my.cnf` as a symlink (`/etc/mysql/my.cnf` -> `/etc/alternatives/my.cnf` -> `/etc/mysql/mysql.cnf`) and the
installed helper's `verify_preflight()` applied the generic no-symlink `check_file()` to it. The new helper verifies
exactly that chain and its final file (see the package document, "Base configuration through the Ubuntu alternatives
symlink") and still refuses everything else. `/etc/mysql/my.cnf` is **not** replaced or edited. GO-5.1 is not repeated;
the already created data and temporary directories are left as they are; no MySQL is initialized or started and
`mysql.service` (3306) is not touched. The tool replaces **only** `/usr/local/libexec/wpcaregrid-g1-mysql.py` and
`/usr/local/libexec/production_g1_mysql_manifest.json`; contract, option files, AppArmor profiles and drop-ins must be
byte-identical: the tool itself checks the contract hash and that both units are inactive, and the mandatory
`g1-state-check.py 328hp` step (run first by the sequence) proves the rest (any STOP there ends the procedure). `<MERGE_SHA>` is the 40-hex merge commit of the hotfix pull request,
`OPS` the toolkit directory fetched by GO-0 from that same commit.

```bash
bash "$OPS/go52h-sequence.sh" <MERGE_SHA>                    # G1_GO52H_SEQUENCE=PASS
```

The sequence is written for the host as it really is after GO-5.1: `provision-paths` has created the empty datadir
(`mysql:mysql 0750`), tmpdir (`0700`) and error log (`0600`) of both instances, nothing was initialized or started.
Therefore it does **not** use state `328h` / `328h2` (those require the runtime paths to be absent, GO-4b era) but
`328hp` / `328h2p` (same installed files, plus: the three paths of each instance exist, empty, `mysql:mysql` with the
exact modes, no socket/pid marker). The script (a) detects the installed helper by SHA-256 (GO-4b hotfix 1 ->
`328hp`; already replaced -> `328h2p`; anything else is a STOP), (b) verifies that state first, (c) fetches the
package into `/root/wpcg-production-g1-mysql-hf2-<sha7>` or re-verifies it if the directory already exists,
(d) runs the manifest check and the (idempotent) upgrade tool, (e) verifies `328h2p` and the effective
configuration. It can therefore be started again from any point after a STOP that left the host unchanged or after
a successful upgrade. It never runs `provision-paths`, `initialize` or `start`, never deletes or changes the
MySQL directories, the logs, `mysql.service` or `/etc/mysql/my.cnf`. State `328h2` stays the pre-GO-5.1 state.

Before anything else the script re-verifies the toolkit directory (`sha256sum -c --strict SHA256SUMS`, exact file
count). An existing package directory is reused only after the same checks the fetch script applies before its rename
(root:root 0700 directory, exactly four root:root 0600 files, the pinned `SHA256SUMS` hash, `sha256sum -c --strict`).
If a fetch was interrupted it leaves `/root/wpcg-production-g1-mysql-hf2-<sha7>.incoming-UNVERIFIED`; the next run
then stops with `staging_directory_exists`. Nothing was installed at that point: report it, the Owner removes that one
unverified staging directory by hand (it is not a MySQL path) and starts the same command again. A hard kill
(SIGKILL, power loss) during the upgrade can leave a `.g1-upgrade-tmp` file or a helper/manifest pair that is half
replaced; the sequence then stops (`leftover_temporary_file` / `installed_helper_or_manifest_unrecognized`) and needs a
manual look before any retry.


The upgrade tool checks before any write: the package files (hash-pinned, root-owned directory), the installed
helper/contract/manifest (GO-4b pins, owner, mode, no symlink), both G1 units inactive and no leftover temporary file.
Each file is replaced by a same-directory temporary file, `fsync` and atomic `rename`; then the new helper's
`verify_static_install()` **and** `check_base_config()` must pass, otherwise the old bytes are restored
(`ROLLED_BACK=yes`) and the exact code of the host's `/etc/mysql/my.cnf` problem is reported
(`verify_static_install_failed:<code>`). A second run reports `NOTE=already_upgraded`. State `328h2p` in
`g1-state-check.py` is the hotfix state after GO-5.1; `328hp` is the previous one (`328h` / `328h2` are the pre-GO-5.1 variants).

After PASS, GO-5.2 is repeated (`verify-install`, then `preflight --instance <each>`, see below). GO-5.1 is not.

**GO-5.2c — confined read-only probe (mandatory gate before GO-5.3).** AppArmor mediates the resolved path of a symlink.
`verify-install` runs MySQL unconfined and cannot show a profile gap. The probe `go5p-confined-probe.sh` runs only
`/usr/bin/my_print_defaults` (reads option files, starts no server, writes nothing) under each instance's enforcing
profile, prints no option value and reports `G1_GO52C_CONFINED_PROBE=PASS` only if both instances exit 0 and resolve
exactly their own `--datadir=` line. It is also the last step of the AppArmor hotfix sequence below and can be run
alone: `bash "$OPS/go5p-confined-probe.sh"`.

## GO-5.2c hotfix — AppArmor profiles (Owner approval; replaces four installed files, reloads two profiles)

Why: the GO-5.2c probe was denied for both instances (`apparmor="DENIED" ... name="/etc/mysql/mysql.cnf"
denied_mask="r"`): `/etc/mysql/my.cnf` is the Ubuntu alternatives symlink whose resolved target
`/etc/mysql/mysql.cnf` the generated profiles did not allow. The new contract generates both profiles with exactly one
extra line, `/etc/mysql/mysql.cnf r,` (read only, that file only; pinned: removing the line reproduces the previous profile
hashes). The helper (`32da9353…`), the option files and the systemd drop-ins are unchanged. `<MERGE_SHA>` is the 40-hex
merge commit of the hotfix pull request; the toolkit directory `OPS` is fetched by GO-0 from that same commit.

```bash
bash "$OPS/go5p-sequence.sh" <MERGE_SHA>                     # G1_GO52C_SEQUENCE=PASS
```

The sequence (a) checks the toolkit directory (`sha256sum -c --strict`, exact file count), the installed helper hash and
detects the installed contract by hash (hotfix-2 contract -> state `328h2p`; already upgraded -> `328ap`; else STOP),
(b) records `mysql.service` MainPID and the SHA-256 of `/etc/apparmor.d/usr.sbin.mysqld`, (c) verifies the state
(`g1-state-check.py`; `328h2p`/`328ap` require the exact post-GO-5.1 runtime paths and no socket/pid), (d) fetches the
package into `/root/wpcg-production-g1-mysql-ap-<sha7>` or re-verifies an existing directory with the fetch script's
checks, (e) `go5p-manifest-check.py`, (f) `go5p-upgrade-apparmor.py`, (g) `g1-state-check.py 328ap` and
`g1-effective-config-check.py`, (h) proves MainPID and the `usr.sbin.mysqld` profile hash unchanged (else STOP), (i) runs
the confined probe. It never runs `provision-paths`, `initialize` or `start`, never touches the MySQL directories, logs,
`mysql.service` (3306) or `/etc/mysql/my.cnf`.

`go5p-upgrade-apparmor.py` checks before any write: package hashes (contract, manifest), the profiles generated by exactly
those contract bytes (pinned), `apparmor_parser -Q -T` compile of both new profiles (no kernel load), the pinned helper,
contract/manifest/both profiles all OLD or all NEW, both units inactive, both profiles loaded in enforce, no leftover
temporary file. Then each file is replaced by a same-directory temporary file (`.dpkg-new` suffix in `/etc/apparmor.d`, which
the AppArmor loader ignores), `fsync` and atomic `rename`; exactly the two named profiles are reloaded with
`apparmor_parser -r`; the helper's `verify_static_install()` and `check_base_config()` must pass and both profiles must be
in enforce mode. Any failure (including: first profile reloaded, second reload fails) restores the four old files, reloads both
old profiles, re-checks that both are loaded in enforce mode and reports `ROLLED_BACK=yes|NO` (`NO` means a file, a reload or
the enforce check of the rollback itself failed: stop and look). After a failed upgrade the sequence prints
`G1_GO52C_BASELINE_UNCHANGED=yes|NO` (mysql.service MainPID, `usr.sbin.mysqld` file/local override/loaded profile).
Limit of the evidence: the kernel does not expose the loaded policy text, so "old policy restored" is shown by the reload of the old
files (`-r -T`, cache skipped) plus the enforce-mode re-check, not by comparing policy content; the confined probe is the functional proof. A second run reports `NOTE=already_upgraded` and re-reloads the two
profiles (heals an interruption between swap and reload). After a hard kill (SIGKILL, power loss) a leftover `*.dpkg-new` /
`*.g1-upgrade-tmp` file or a half-replaced set makes the tool and the sequence STOP (`leftover_temporary_file` /
`installed_files_unrecognized`): look before retrying. Rollback by hand is never needed for the normal failure paths.

If the probe still fails after PASS of the sequence, STOP before GO-5.3; nothing in this procedure initializes or starts
MySQL. GO-5.3 stays a separate Owner approval.

## GO-5.3 incident — interrupted `initialize` of `wpcaregrid-production` (recovery, read-only diagnosis)

**Proven on the VPS:** `initialize` stopped with `G1_MYSQL=STOP;CODE=command_unavailable_or_timeout` after the 180 s limit; the
`mysqld --initialize` process (PPID 1, 28 threads waiting) kept running for more than 7 minutes, created about 200 MB of data in the datadir (Owner's report)
(`mysql` directory, `auto.cnf`, redo/undo files) and an error log of only 655 bytes; the Owner stopped it with a verified
`SIGTERM`; the datadir is preserved, the restore instance was not initialized, `mysql.service` (MainPID 1131) is unchanged.

**Root causes (separated):**
* *Proven (reproduced by `InitializerRecoveryTest.test_the_old_subprocess_run_timeout_really_orphaned_the_child_chain`):* the helper ran the chain
  `runuser -> aa-exec -> mysqld` with the blocking run-with-timeout helper of `subprocess`; on a timeout that kills only its direct
  child (`runuser`), the rest is re-parented to init and keeps running, and nothing checked for it afterwards.
* *Proven by measurement (real MySQL 8.4.13):* a normal `--initialize` takes about 5 s and logs, in order,
  `MY-015017 Initialization - start`, `MY-013576 InnoDB initialization has started`, `MY-013577 ... has ended` and, last,
  `MY-015018 Initialization - end`. `mysql`, `auto.cnf` and the other artefacts appear long before the end marker, so their presence
  proves nothing about completion.
* *Not proven (hypothesis):* why this run stalled. A 655-byte log is consistent with a stall inside InnoDB initialization (start lines present,
  no `has ended`). Candidates are an AppArmor denial, storage/AIO limits or memory limits; the diagnostic below prints the
  kernel's `wpcaregrid-mysql` AppArmor denials and the log marker flags to decide this without guessing.
* The old success test looked only at the existence of `mysql/` and `auto.cnf` after an exit code 0; the new proof (below) does not.

**Fix in the helper (`production-g1-mysql.py`, no longer a simple timeout increase):**
* the chain runs in its own session; on timeout, on `SIGTERM`/`SIGHUP`/`SIGINT` of the helper and on an orphan left after exit
  the helper sends `SIGTERM`, then `SIGKILL`, to that process group, verifies by `/proc` that neither the group nor any process naming the
  instance's `--defaults-group-suffix` is left, and stops with a distinct code:
  `initialize_timeout_terminated_partial_datadir`, `initialize_interrupted_partial_datadir`,
  `initialize_orphan_process_after_exit`, `initialize_failed_partial_datadir` (non-zero exit) or `initialize_process_survived`;
  all of them print `INITIALIZE_DATADIR=PRESERVED;INITIALIZE_RETRY=NOT_ATTEMPTED`. The limit is 600 s (it was 180 s; a real run takes seconds);
* a second start is refused while any process of the instance exists (`initialize_process_already_running`) and while the error log is not empty (`initialize_log_not_empty`, so the proof can only come from this run's markers);
* success needs proof (`initialize_completion_not_proven` otherwise, with `INITIALIZE_PROOF_MISSING=<token>`): exit 0, the exact datadir
  contents of a finished initialization (no symlink/special file/foreign owner anywhere in the tree), the server's own start line followed by its end
  line in the error log (never printed: it contains the generated root password), no `[ERROR]` line, log `mysql:mysql 0600`, no process, no socket/pid file;
  every nested entry must also be `mysql:mysql`; directories require owner `rwx`, ordinary files owner `rw`, and neither may grant `other` access, group write, or special mode bits (group read/execute is permitted for MySQL's own group). The only exception is the four top-level public artifacts `ca.pem`, `server-cert.pem`, `client-cert.pem`, and `public_key.pem`, which MySQL 8.4 deliberately creates as regular `mysql:mysql` files with exact mode `0644`; private keys (`ca-key.pem`, `server-key.pem`, `client-key.pem`, and `private_key.pem`) require exact `0600` at any depth, and same-named nested public files receive no exception ([MySQL 8.4 SSL/RSA file modes](https://dev.mysql.com/doc/refman/8.4/en/creating-ssl-rsa-files-using-mysql.html)). The initializer child still runs with umask 0027; MySQL explicitly chmods these four public artifacts.
* a datadir that already holds initialization artefacts is refused with `datadir_initialization_present` (other content: `datadir_not_empty`),
  so an accidental second initialization is impossible. Nothing is ever deleted, cleaned or restarted by the helper.

**Read-only diagnostic (`go53-init-state.py`, toolkit; root; no argument; writes, signals and starts nothing):**

```bash
python3 -I -B "$OPS/go53-init-state.py"
```

It prints per instance: entry count, size, the first 40 top-level names, log size, marker flags (`start`, `end`, `innodb_started`,
`innodb_ended`), initialization-scoped and post-initialization error counts, the initialization end-marker timestamp, post-initialization
datadir-touch evidence, process and socket/pid markers, missing required entries and the `STATE`, then the kernel AppArmor denials
of the two profiles (distinct paths only) and a final `G1_GO53_INIT_STATE=DONE;WPCAREGRID_PRODUCTION=<state>;WPCAREGRID_PRODUCTION_RESTORE=<state>`.
States: `EMPTY` (exactly as `provision-paths` left it), `PROVEN_COMPLETE` (proof above), `PARTIAL` (sane, artefacts present, end marker missing),
`UNCLEAR` (anything else, e.g. symlink, foreign owner/mode, running process, end marker without the files, initialization-phase error
lines, duplicated/unordered/overlapping markers, unparseable marker timestamps): completion is **not**
proven for `PARTIAL` and `UNCLEAR`; STOP. Expected for the incident: production `PARTIAL` with `innodb_started=yes innodb_ended=no`, restore `EMPTY`.

GO-20.35 semantics (initialization vs later startup events): the shared error log may contain later, separate startup attempts
after the one-time initialization section. `[ERROR]` lines located before the initialization end marker are initialization
failings and stay blocking; `[ERROR]` lines after it belong to later events and are reported as `POST_INIT` facts —
`post_errors`, `touched` (datadir mtimes newer than the end-marker timestamp, beyond a 60 s finalize grace), `newest_mtime`
and `truncated` (log beyond the 2 MiB analysis window) — without downgrading a proven-complete initialization. The later
events' datadir consequences are exactly the `touched`/`newest_mtime` evidence plus the standing structural checks; the
marker-line timestamp is the only log text the tool ever emits (never log contents or the generated root password).

**Recovery plan (every step a separate Owner decision; nothing automatic):**
1. Run the diagnostic. `PROVEN_COMPLETE` would allow `verify-install`/`preflight` and a later GO-5.4; `PARTIAL`/`UNCLEAR` stays STOP.
2. Find out *why* the run stalled before any retry (denials in the diagnostic, then `journalctl -k` for the AppArmor profile, storage and memory limits). A retry
   without a cause is not approved.
3. The fixed helper must be installed (hash-pinned) before `initialize` runs again.
   The 180 s blind-timeout statement above is historical incident context, not a
   current-host assertion: the GO-5.4a OLD pin (`27c7e1e6…`) already contains the
   600 s timeout and process-group cleanup. Verify the live helper hash before any
   action; an unknown hash is STOP. The GO-5.4a transaction installs a separately
   reviewed helper revision but does not initialize or clean either datadir.
4. A `PARTIAL` datadir contains only system tables created by the killed run (the instance never started, no application data). Cleaning it is a
   deliberate Owner decision with its own narrowly scoped, verified procedure (state `PARTIAL`, units inactive, no process, exact path, no symlink; it must
   also reset the instance error log to an empty `mysql:mysql 0600` file, because `initialize` refuses a non-empty log with `initialize_log_not_empty`); the helper and the
   toolkit contain no such step and never will remove the datadir on their own. Until then the datadir stays untouched and `initialize` is refused with `datadir_initialization_present`.
5. GO-5.4 (start) and GO-5.5 stay HOLD; `mysql.service`, 3306, `/etc/mysql/my.cnf`, `/etc/apparmor.d/usr.sbin.mysqld` and the restore datadir are never touched.

## GO-5.4a — socket-lock AppArmor hotfix (separate gate before GO-5.4 start)

This gate installs the reviewed source package and updates only the three pinned G1
helper artifacts and the two named G1 AppArmor profiles. It does not start MySQL,
initialize/clean a datadir, change application files, or alter `mysql.service`,
port 3306, or the vendor AppArmor profile. The helper change is part of the reviewed
five-file transaction and must be included in review of the full diff.

**No implicit execution authorization:** a separate exact-scope Owner GO is required
for this host transaction. PR merge, green CI, or a matching OLD hash is not that GO.
Do not chain this gate into GO-5.4 (MySQL start).

Before execution, require and record all of the following:

1. The GO-0 toolkit source is the exact reviewed PR #377 merge commit
   `0951d9e829364296796a1d4acd303feef698cbc7` in protected primary, and GO-0
   installed the toolkit fetched from that commit. The GO-5.4a payload itself
   was reviewed at `92a8f55ee7c37276fa8914859ca9abbaec6f2370`; this is distinct
   from the immutable GO-0 toolkit commit. This runbook may be a later
   docs-only primary commit; verify that its pin still names the reviewed toolkit source.
2. The exact-head required CI, AppArmor parser validation, independent Integration QA,
   and AppSec reviews are PASS.
3. A fresh read-only host inventory confirms the target host, all five exact OLD hashes
   in `docs/PRODUCTION_G1_MYSQL_GO54A_APPARMOR_HOTFIX.md`, file owners/modes, both G1
   units exactly `inactive`, both G1 profiles loaded in `enforce`, vendor
   `mysql.service` with matching initial/closing observations (ActiveState
   and MainPID; matching observations, never continuous stability), and
   unchanged datadir/log fingerprints.
   A unit state of `failed` is not `inactive`: STOP. Do not run `reset-failed`,
   start, reload, or retry as part of this gate.
4. No transaction, lock, unknown journal, or unrecognized temporary file is present.
   GO-5.4a changes only pinned helper/profile artifacts; the initial-database
   backup-receipt acceptance below is scoped to GO-5.3 initialization, not this
   artifact-only transaction.
5. The fetch package and the updater validate their exact hashes, package ownership/modes,
   regenerated profile hashes, and parser compile before the updater writes anything.

Run from the approved root console only, after the separate GO:

```bash
bash "$OPS/go54a-fetch-package.sh" 92a8f55ee7c37276fa8914859ca9abbaec6f2370
python3 -I -B "$OPS/go54a-upgrade-apparmor.py" /root/wpcg-go54a-92a8f55
```

The first command must report `G1_GO54A_DOWNLOAD=PASS`; the second must report
`G1_GO54A_APPARMOR=PASS`. Any non-zero exit, STOP code, interrupted journal, hash,
ownership/mode, service, policy, datadir, log, or backup-evidence mismatch stops the
gate. Do not retry in the same invocation. On a transaction failure, accept only the
tool's verified `ROLLED_BACK=yes`; `ROLLED_BACK=NO` means STOP for manual recovery.
A recognized interrupted journal is recovered and then the invocation stops for
manual review; do not chain recovery into a new update.
If the updater reports `G1_GO54A_APPARMOR=PASS;NOTE=already_upgraded`, it did not perform a fresh transaction. Treat that as an unchanged-state report only: verify all five NEW hashes and every post-PASS invariant independently before recording the gate result. If the fetch leaves `/root/wpcg-go54a-92a8f55.incoming-UNVERIFIED`, preserve it and STOP; do not delete it or retry until a read-only inspection and a separate exact-scope Owner decision address that path. This GO-5.4a transaction has already completed on the inspected host; do not rerun it as part of GO-5.4b.

After PASS, independently record all five NEW hashes, exact modes/owners, both profile
enforce states, unchanged `mysql.service` MainPID and vendor profile, and unchanged
datadir/log fingerprints. GO-5.4 (one controlled start attempt) remains a separate
gate with its own authorization and evidence.

## GO-5.4b — exact AppArmor-label matcher helper update

The earlier GO-5.4a diagnostics remain pinned to their reviewed historical toolkit
snapshot. After GO-5.4b, do not use `go54a-readiness.py` as a current companion-manifest
check; use the exact GO-5.4b transaction, direct installed-file hash/owner/mode
verification, both helper preflights, and the separately pinned read-only runtime
acceptance described above. For any GO-5.4b STOP, preserve the transaction
journal and incoming package and investigate read-only; do not retry or start MySQL.

Acquire both GO-5.4b scripts from the exact reviewed 40-hex source commit using the
HTTPS and SHA-256 procedure in [`GO54B-HELPER-LABEL-UPGRADE.md`](../scripts/production-g1-ops/GO54B-HELPER-LABEL-UPGRADE.md).
The expected script digests are fetcher `e985efac2dba6a4f543e19d32a520512216a1ff0a6eab53943d9eb6ef4918df4`
and updater `ad563cd9dab7fdde6ade4966087c20ca71d855f9694c03d8bafd5c9109304366`.
Run the fetcher only after the staged scripts both verify, then run the updater on
its root-owned package. Require `G1_GO54B_LABEL_HELPER_UPGRADE=PASS` and independently
verify the new helper/manifest hashes and unchanged data, logs, units, profiles and
vendor MySQL identity before a separate start/acceptance gate.

## GO-5 — runtime preparation (each step is its own Owner gate)

`provision-paths` is the first step that creates instance paths. After it, the clean-state
rollback of GO-2 no longer applies as written (`g1_runtime_paths_absent` would STOP):
undoing it needs its own approved procedure that removes only the empty, exactly named
directories/files created by it.

| Gate | Command | Notes |
| --- | --- | --- |
| 5.1 | `python3 -I /usr/local/libexec/wpcaregrid-g1-mysql.py provision-paths` | creates the exact datadir (mysql:mysql 0750), tmpdir (0700) and error-log (0600) of both instances; refuses non-empty existing paths and active units |
| 5.2 | `python3 -I /usr/local/libexec/wpcaregrid-g1-mysql.py verify-install` and `preflight --instance <each>` | first run of `mysqld --validate-config` and `--verbose --help` (they need the tmpdirs); first attempt stopped with `managed_file_type_invalid` (symlinked `/etc/mysql/my.cnf`) -> GO-5.2 hotfix above, then repeat; GO-5.2c probe before 5.3 |
| 5.3 | `… initialize --instance wpcaregrid-production`, then `… wpcaregrid-production-restore` | one-time, never retried, never cleaned automatically |
| 5.4 | `… start --instance <each>` then `… verify-running --instance <each>` | one `systemctl start` per instance, no retry; failed postcheck stops only that instance and keeps datadir/log |
| 5.5 | `python3 -I -B /root/go5-runtime-acceptance-go54b.py --mysql-main-pid <GO-1 MainPID>` | read-only: run only after acquiring the updated script and verifying its pinned SHA-256 above; checks exact direct/stacked AppArmor `enforce` labels, instance group in process arguments, loopback-only 3308/3309, no 33060, `mysql.service` PID unchanged, three distinct processes |

Every `G1_MYSQL=STOP` or non-zero result stops the sequence. No gate starts the next
automatically; no gate enables a unit at boot; application schemas, DB users, Laravel
deployment and routing are out of scope.

**GO-5.3 initial empty-database bootstrap — Owner decision
`DEC-2026-11-30-BOOTSTRAP-001`:** for this initial cycle only, when each target is a
newly provisioned, confirmed-empty dedicated G1 instance, the pre-existing backup /
restore-receipt prerequisite is `PASS BY OWNER ACCEPTANCE`; no pre-existing backup
is expected. This is a policy acceptance, not backup evidence or proof that the
7-day RPO / 8-hour RTO is met. “Confirmed-empty” means the pinned one-time
initializer created the instance for this release cycle and no dump, application
schema, application account, or customer data has been imported; standard MySQL
system schemas are expected. If an instance is already running, verify schema names
only through its pinned local socket. Do not inspect or mutate the unidentified
`wpcaregrid` schema on `mysql.service` / port 3306. This acceptance does not apply to
data-bearing targets or waive exact application SHA, migration/DEFINER, runtime,
QA, release approval, or the weekly backup plus isolated-restore gate before
customer data or public traffic. For data-bearing operations, require a verified
recoverable backup and isolated restore evidence before migration.

## STOP conditions (global)

* Any result line other than the documented `PASS`, a non-zero exit, or output that cannot be
  classified.
* A host file whose owner/mode/hash differs from the pinned value, a symlink where a regular
  file is expected, or a foreign file in a directory the runbook would remove.
* An active G1 unit, a G1 port in use, or any change to `mysql.service`, its PID, port 3306 or
  `/etc/apparmor.d/usr.sbin.mysqld`.
* A dry-run or effective-config `MISMATCH`.
