# Production vendor generations · operator runbook (B5)

**Current state (2026-12-12): N0–N3 done, N4 pending.** N0 measured the live
release and #613 pinned the 2.1.41 artifact `6cac34f3…` in helper 2.1.42. N1
installed G1, N2 installed 2.1.42 disabled and N3 enabled it (controller
preflight PASS for `4f70acf9`). The steps below are the reference for the
remaining approved windows. Each one still needs its own Owner GO.

Use the [format](PRODUCTION_VENDOR_GENERATION_FORMAT.md), [helper contract](PRODUCTION_HELPER_INSTALL_2_1_42.md)
and [jobs procedure](PRODUCTION_RUNTIME_JOBS.md#releases-close-the-fences-first).
The [design](PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md) predates the #604 lock
hold. #593 and #602 are already live in `4f70acf9`. N4 changes the lock and
requires **Phase B even without DDL**. N5 is the next approved v2 release.

## Operator record

Use a separate Owner GO and private root card for each N step. Read each block
in context before running it. Bash examples assume `set -euo pipefail` and
absolute paths. Run root commands in the verified Owner console, deploy
commands as the transfer account, and build commands on an unprivileged
workstation. Each new shell needs the relevant variables again. Never copy
credentials, the signing key, full policies or environment files into reports.

Record this for each approval and attach the resulting non-secret evidence.

| Field | Required value |
|---|---|
| Scope | N step, UTC window, host identity, approved change, operator, rollback boundary |
| Current | Application SHA, artifact SHA-256, helper version/digest, raw PASS name and digest, bridge kind, tree, jobs state |
| Build | Source commit, composer.json and lock digests, package key, package count, tree, tar, generation.json and receipt digests, PHP and Composer versions and digests, repeat and audit results |
| Tooling | B4 installer and checker digests, final post-N0 helper manifest, installer and helper digests, admission and confinement match |
| Release | Approved primary and base SHAs, app tar digest, exact-head CI and two V3 reports, signed evidence validity, expected DB scope, backup and recovery owner |
| Outcome | PASS or exact stop reason, current target, receipt file and raw digest, journal status, health, fences and next permitted action |

The app tar, vendor tar and helper artifact have **different** digests. Preserve
the G0 archive and receipt off-host. Keep the v1 release, its PASS and
`shared/vendor` unchanged through N5. Publish only G1 at N1.

## Off-host · prepare G1

Use these reviewed build inputs. If another lock is required, stop and repeat
the build, review and approval with new values. The package key alone cannot
authenticate an archive. Reuse these constants for N1.

```bash
set -euo pipefail
G1=3be0896624a5c6c678678c1e384abbed70bb6778493ef7a77a45f7a332005c47
TREE=ea9a09466b9ab9c0942076464f5ed6ff3ea3c7da14a8c9bba66fb28a7f71937c
TAR_SHA=baa154930533ec0f46f2fcd8fd301e9961c5e03f1a82969814d89249b2dfd799
LOCK_SHA=cd8bc535f5e4c6899ef0987d52dc5545ae9cf4e69d39184fc8a6ea5598cde376
GEN_SHA=6018ead6d400938a08c5de5c2a7d16040821d79c6e858ec7fb559e09c3780f87
B4_SHA=ce3b4c1252d7ff961e4aa630b24100a5799dc7c7cb5826bc48555a38e8381a06
CHECK_SHA=adb5e66e456e661684723d19fd0ace95cbe1ded8d961955cf6fceca8a6b46f89
TAR=wpcg-vendor-cd8bc535f5e4c689.tar
```

From the reviewed checkout, set `PHP_BIN` to the PHP 8.5.13 ELF and
`PHAR` to Composer 2.8.4. The builder pins Composer to
`c4c4e2e1beab0ea04e0bd042a5dbba9feda1fbf5eda0d36203958edd343c0a8a`.
The historical #601 pair is the source for this build until N4 removes the
hold. Do not pass the builder's legacy `--old-archive` option.

```bash
SRC=6d915e752026b3963fbc35b0e42425ea1312ebcc
W=$(mktemp -d)
OUT=$W/build
git show "$SRC:composer.json" > "$W/composer.json"
git show "$SRC:composer.lock" > "$W/composer.lock"
printf '%s  %s\n' "$LOCK_SHA" "$W/composer.lock" | sha256sum -c -
python3 -I scripts/build_production_vendor.py --composer-json "$W/composer.json" \
  --composer-lock "$W/composer.lock" --php "${PHP_BIN:?}" \
  --php-sha256 a4c38289f09a6200cd793cc59da8fca3ecff02f1c069f1c3209ee81a3ecd43f5 \
  --composer-phar "${PHAR:?}" --out "$OUT" --repeat
printf '%s  %s\n' "$TAR_SHA" "$OUT/$TAR" "$GEN_SHA" "$OUT/generation.json" | sha256sum -c -
sha256sum "$OUT/build-receipt.json" "$W/composer.json"
(cd "$W" && "$PHP_BIN" -n "$PHAR" --no-plugins --no-scripts audit --locked --no-dev)
mkdir "$W/check"
cp "$OUT/generation.json" "$W/check/"
tar -xf "$OUT/$TAR" -C "$W/check"
C=(python3 -I scripts/production_vendor_refresh_check.py)
"${C[@]}" packages-digest "$W/composer.lock"
"${C[@]}" provenance "$W/composer.lock" "$W/check/vendor"
"${C[@]}" tree "$W/check/vendor"
"${C[@]}" generation "$W/check" "$W/composer.lock"
"${C[@]}" bridge-v2 "$G1" --raw > "$W/bridge.php"
```

Require 97 production packages, no dev packages, exact digests above and
matching repeat results. The historical composer.json SHA-256 is
`b66359f381582503d019117fbac7b4349b58447f22161f32139b4ebf17893221`.
Compare against a verified G0 extraction (`G0_VENDOR`). Set `EXPORTS` to
the directory containing clean `git archive` exports of the five exact lock
references, named as below. Keep the complete diff for review if a checker
list reaches its 200-entry cap. For the archived pair the full byte comparison
found 891 Laravel files including two additions, 14 Guzzle, four PSR-7,
13 Carbon, 11 phpseclib and four generated files. No files were removed.

```bash
rc=0
"${C[@]}" compare "${G0_VENDOR:?}" "$W/check/vendor" > "$W/compare.json" || rc=$?
test "$rc" = 1
for pkg in laravel/framework nesbot/carbon guzzlehttp/guzzle guzzlehttp/psr7 phpseclib/phpseclib; do
  "${C[@]}" dist-vs-source "$W/check/vendor/$pkg" "${EXPORTS:?}/${pkg/\//--}"
done
```

Only the comparison should report FAIL. Require a valid compare report,
identical Composer runtime, and differences confined to the five packages
and generated autoload files. Reject missing inputs or other changes.
Run the B1 isolated jobs on the reviewed code. In a disposable runtime with
the exact bridge path, verify Laravel 13.46.0, Carbon date formatting,
`php artisan list`, FPM reload and rollback. Never run the privileged B1
harness on production. Preserve the signed-off build evidence separately.

## N0 · read-only host measurement

Check host identity against the approved record before each window. Confirm
capacity for a staged and published tree, releases, backups and isolated
restore, including free inodes. Capture these non-secret values.

```bash
set -euo pipefail
APP=/var/www/wpcaregrid-production
DATA=/var/lib/wpcaregrid-deploy/production
LIVE=4f70acf9c017d75468756d5c53302a6511069a88
PASS=$DATA/receipts/deploy-1ddacc55dff7d27ad701-422c03a3032f.json
JOBS=/usr/local/sbin/wpcaregrid-production-jobs
CTL=/usr/local/libexec/wpcaregrid-deploy/production/2.1.42/production_deploy_controller.py
hostname -f
sha256sum /etc/machine-id
uname -r
df -h "$APP/releases" "$DATA"
df -i "$APP/releases" "$DATA"
du -sh "$APP/releases"
"$JOBS" status
test "$(readlink -f "$APP/current")" = "$APP/releases/$LIVE"
printf '%s  %s\n' f017faf468056fc6f83f526fa753f0aafed786eabbe46e2684376e27f80d90a6 "$PASS" | sha256sum -c -
python3 -I - "$APP/current/release-manifest.json" "$PASS" "$LIVE" <<'PY'
import json, re, sys
from pathlib import Path
m, r = (json.loads(Path(p).read_bytes()) for p in sys.argv[1:3])
if not (m["application_sha"] == r["application_sha"] == sys.argv[3]
        and m["helper_version"] == r["helper_version"] == "2.1.41"
        and m["helper_sha256"] == "de468d12ec17b5028d350adf329d3f4a40241982fbd2bdf9d9f6c20690e1c8b9"
        and m["artifact_sha256"] == r["artifact_sha256"]
        and re.fullmatch("[0-9a-f]{64}", m["artifact_sha256"])
        and r["result"] == "PASS" and r["profile"] == "production"):
    raise SystemExit("HOLD predecessor drift")
print("Measured application artifact", m["artifact_sha256"])
PY
aa-status | grep wpcaregrid
grep -F '/var/www/wpcaregrid-production/releases/' /etc/apparmor.d/wpcaregrid-php-*
php8.5 -i | grep -E '^(open_basedir|opcache.enable|opcache.validate_timestamps) '
grep '^TRUSTED_PROXIES=' "$DATA/shared/.env"
grep -o "'trusted_proxies' => [^,]*" "$APP/current/bootstrap/cache/config.php"
```

Require empty proxy settings, expected enforcing labels and reviewed profile
hashes, and compatible CLI and FPM paths. Check the production pool and
OPcache settings separately. CLI settings alone cannot attest FPM.
Use an already trusted root-owned copy of the checker matching CHECK_SHA
to run `python3 -I "$CHECKER" tree "$DATA/shared/vendor" --require-root`.
Require `94a04109d683f529fafb5000357c5dd82dc99078f2595f3dea73c3834c52f399`
for the G0 tree. Stop on any drift.

In source, bind the measured artifact and verify the other three
`_PRED_2141_*` values. Replace the pending-state fixture with a positive
exact predecessor and negative drift cases. Recompute the entire pin chain
as described in the [helper document](PRODUCTION_HELPER_INSTALL_2_1_42.md#source-pins-before-n0).
Require fresh CI, independent QA and AppSec on the resulting commit and
merge before install. Recheck the live identity after any intervening release.

## N1 · install G1 only

Freeze unrelated primary merges from G1 approval through N4 PASS. Reserve
the reviewed N4 lock-restoration merge. Transfer the reviewed build, receipt,
lock and both B4 scripts outside the app inbox. Use a fresh private root
directory `D` with root-owned, single-link 0600 copies. Name the lock
`composer.lock`. Verify every transferred checksum against independent
approved values. Do not execute code from the transfer account.

```bash
cd "${D:?}"
printf '%s  %s\n' "$B4_SHA" install_vendor_generation.py \
  "$CHECK_SHA" production_vendor_refresh_check.py "$LOCK_SHA" composer.lock \
  "$GEN_SHA" generation.json "$TAR_SHA" "$TAR" \
  "${BUILD_RECEIPT_SHA:?}" build-receipt.json | sha256sum -c -
B4=(python3 -I "$D/install_vendor_generation.py" --archive "$D/$TAR"
    --archive-sha256 "$TAR_SHA" --tree-sha256 "$TREE" --packages-sha256 "$G1"
    --lock "$D/composer.lock")
"${B4[@]}"
"${B4[@]}" --verify-only
python3 -I "$D/production_vendor_refresh_check.py" generation \
  "$APP/releases/.vendor-generations/$G1" "$D/composer.lock" --installed
```

Require PASS for all three and record the verification JSON. Existing targets
must verify unchanged. On a busy lock, drift, wrong metadata or stale staging
area, stop and investigate. Keep the existing deploy lock. The B4 command
takes it internally. There is no FPM reload or shared vendor swap at N1.
An unused G1 may remain in place. `--gc-report` only lists bridge references.
It cannot attest open files or authorize deletion.

## N2 · install the final helper disabled

Use the **post-N0 merged manifest**. Keep the previous helper, policy, BPF
inode and admission record. As deploy, create a fresh 0700 transfer directory
`/home/deploy/.private/wpcg-production-helper-2.1.42`. Stage exactly these
nine reviewed files as deploy-owned single-link 0600 files. Match the
installer's `SOURCE_HASHES`, including the two admission 1.0.2 inputs.

```text
wpcaregrid-deploy-production-priv-2_1_42.py
deployment_backend_v2_1_42.py
deployment_environment_contract_2_1_42.py
deployment_transaction_v2_1_42.py
production_deploy_controller_2_1_42.py
release_review_policy_v3_2.py
netlink-deny-x86_64.bpf
confinement_admission.py
PINS.json
```

Leave the private inbox at
`/var/lib/wpcaregrid-deploy/production-helper-inbox/2.1.42` absent on
first install. The installer reads the transfer directory, checks its exact
inventory and hashes, creates the inbox itself and rechecks the published
bytes. A partial installation must be investigated before a retry.

In a private root directory stage the installer separately. Record the SHA-256
of the enabled Phase B file and preserve an exact copy. Use a reviewed
disabled Phase B candidate with identical credential path and pins. Coordinate
exclusive maintenance of policies with other operators. Verify no active
deployment. Do not touch the credentials. Use the same filesystem for atomic
policy replacement. The following subshell restores Phase B on normal shell
exit or error. If interrupted externally, verify and restore the saved Phase B
bytes before any subsequent operation.

```bash
P=/etc/wpcaregrid-deploy/profiles
PHASE=$P/production-phase-b-2.0.0.json
BPF=/usr/lib/wpcaregrid/seccomp/netlink-deny-x86_64.bpf
I=${ROOT_STAGE:?}/install_production_helper_2_1_42.py
printf '%s  %s\n' "${FINAL_INSTALLER_SHA:?}" "$I" "${PHASE_SHA:?}" "$PHASE" \
  "${DISABLED_PHASE_SHA:?}" "$ROOT_STAGE/phase-disabled.json" | sha256sum -c -
stat -c '%i %U %G %a' "$BPF"
sha256sum "$BPF"
publish_policy() {
  local tmp
  tmp=$(mktemp "$P/.policy.XXXXXXXX")
  install -o root -g root -m 0644 "$1" "$tmp"
  mv -T "$tmp" "$2"
}
(
  set -e
  backup=$(mktemp -d /root/vendor-n2.XXXXXXXX)
  echo "$backup"
  cp -p "$PHASE" "$backup/phase.json"
  cmp "$PHASE" "$backup/phase.json"
  trap 'publish_policy "$backup/phase.json" "$PHASE"' EXIT
  publish_policy "$ROOT_STAGE/phase-disabled.json" "$PHASE"
  env -i /usr/bin/python3 -I "$I"
  env -i /usr/bin/python3 -I "$I" --verify
)
printf '%s  %s\n' "$PHASE_SHA" "$PHASE" | sha256sum -c -
stat -c '%i %U %G %a' "$BPF"
sha256sum "$BPF"
```

Require install PASS then NO_OP on verify, profile DISABLED, production
sudoers ABSENT, staging sudo unchanged, admission record EXACT and identical
BPF inode and bytes. A missing admission record blocks activation even if
the installer tolerates absence. Keep 2.1.41 enabled at this point.

## N3 · validate the v1 predecessor

Build the candidate from the measured 2.1.41 enabled policy, replacing only
`entrypoint_sha256`, `backend_sha256`, `transaction_module_sha256`,
`environment_contract_sha256` and `helper_artifact_sha256` from the final
disabled 2.1.42 policy. Compare every remaining key including the Phase B
binding, operations, admission and confinement. Store the reviewed candidate
and a private disabled backup. Use the N2 publication function.

```bash
V42=$P/production-v2.1.42.json
printf '%s  %s\n' "${V42_DISABLED_SHA:?}" "$V42" \
  "${V42_ENABLED_SHA:?}" "$ROOT_STAGE/enabled-42.json" | sha256sum -c -
python3 -I - "$P/production-v2.1.41.json" "$V42" "$ROOT_STAGE/enabled-42.json" <<'PY'
import json, sys
from pathlib import Path
old, disabled, candidate = [json.loads(Path(p).read_bytes()) for p in sys.argv[1:]]
if old["enabled"] is not True or disabled["enabled"] is not False:
    raise SystemExit("HOLD unexpected policy state")
for name in ("entrypoint", "backend", "transaction_module", "environment_contract", "helper_artifact"):
    key = name + "_sha256"
    old[key] = disabled[key]
if candidate != old or candidate["enabled"] is not True:
    raise SystemExit("HOLD unexpected policy delta")
PY
test ! -e "$ROOT_STAGE/disabled-42.json"
cp -p "$V42" "$ROOT_STAGE/disabled-42.json"
cmp "$V42" "$ROOT_STAGE/disabled-42.json"
"$JOBS" close
"$JOBS" status
publish_policy "$ROOT_STAGE/enabled-42.json" "$V42"
env -i /usr/bin/python3 -I "$CTL" preflight
```

Stop unless preflight returns PASS for LIVE, without a pending retry. Confirm
current still resolves to LIVE. Only then run `"$JOBS" open` and
`"$JOBS" status`. Before any v2 switch, a failed N3 may return to 2.1.41
after inspecting the failure and verifying the original v1 target and PASS.
Restore the saved disabled policy with `publish_policy`, run the 2.1.41
controller preflight under the closed fence and require PASS before reopening.
Never change helper policy to resolve a pending transaction.

## N4 · first v2 release

In a dedicated source PR restore the exact #601 lock, remove all temporary
root audit exceptions and the special case in `validate_no_audit_relaxation`.
Keep other reviewed composer.json changes. Require the guard to reject
`config.audit` and `config.policy` again. Review the complete diff against LIVE,
including migrations, trusted proxies and pilot settings. Require green CI,
both independent exact-head reviews, the V3 records and matching artifacts.
Rebuild if input bytes have changed. After the approved merge, verify the
exact latest protected primary on the workstation.

```bash
PRIMARY=claude/ecstatic-wozniak-oemyuf
git fetch origin "$PRIMARY"
test "$(git rev-parse "origin/$PRIMARY")" = "${H:?}"
git show "$H:composer.lock" > "$W/release.lock"
printf '%s  %s\n' "$LOCK_SHA" "$W/release.lock" | sha256sum -c -
git diff --name-status "$LIVE" "$H" -- database/migrations composer.json composer.lock
python3 -I scripts/production_vendor_refresh_check.py packages-digest "$W/release.lock"
```

Recheck G1 with the N1 read-only commands. Prepare a fresh signed offline
evidence envelope for H through the existing release-signing process.
Install the verified envelope as root:root 0600 at
`/etc/wpcaregrid-deploy/release-evidence.json`. Check subject, expiry and
approved digest. No private signing key goes to the server.

Set BASE to LIVE. From the deploy account run the **package** operation
with the reviewed controller. The base is the active application SHA, not
the PR parent. Retain the returned artifact digest as ART. Confirm the
transferred archive and the Owner GO bind the same H, BASE and ART.

```bash
BASE=$LIVE
python3 -I "$CTL" package "${H:?}" "${BASE:?}"
```

From the Owner console confirm the Phase B policy, credentials, backup
space, isolated restore instance, maintenance window and recovery operator
are ready. A zero migration count still requires backup and restore rehearsal.
Unexpected migrations require a new scope review. Recheck the release GO
before executing the following steps.

```bash
test "$(readlink -f "$APP/current")" = "$APP/releases/${BASE:?}"
printf '%s  %s\n' "${EVIDENCE_SHA:?}" /etc/wpcaregrid-deploy/release-evidence.json | sha256sum -c -
"$JOBS" close
"$JOBS" status
env -i /usr/bin/python3 -I "$CTL" preflight
```

Check PASS, matching base and absence of pending retry before proceeding.

```bash
env -i /usr/bin/python3 -I "$CTL" release "${H:?}" "${ART:?}"
```

### Acceptance and recovery

Keep jobs closed until all of these conditions hold.

- Require a newly verified durable PASS, current and active SHA equal to H,
  previous SHA equal to BASE, exact ART and helper 2.1.42. Check every
  expected and observed HTTP status. Verify the raw receipt digest and
  preserve it. NO_OP alone does not establish a fresh deployment.
- Compare `vendor_generation.packages_sha256`, `vendor_generation.tree_sha256`,
  `build_lock_sha256` and `lock_sha256` against the approved record. For N4
  both lock digests must match LOCK_SHA. Independently validate the generation.
- For N4 require the database transaction ID, backup, restore, migration
  rehearsal and migration receipt hashes, journal COMPLETE bound to this
  PASS and no maintenance gate. With zero migrations require
  `database_changed=false`. Never alter a journal, ledger or receipt by hand.

```bash
test "$(readlink -f "$APP/current")" = "$APP/releases/$H"
printf '%s  %s\n' "${PASS_SHA:?}" "${PASS_FILE:?}" | sha256sum -c -
python3 -I - "$PASS_FILE" "$PASS_SHA" "$H" "$BASE" "$ART" "$G1" "$TREE" "$LOCK_SHA" "$DATA" <<'PY'
import json, re, sys
from pathlib import Path
path, digest, head, base, artifact, key, tree, lock, data = sys.argv[1:]
r = json.loads(Path(path).read_bytes())
def require(ok):
    if not ok:
        raise SystemExit("HOLD receipt or transaction mismatch")
require(r["profile"] == "production" and r["result"] == "PASS" and r["helper_version"] == "2.1.42")
require(r["application_sha"] == r["active_sha_after_deploy"] == head and r["previous_sha"] == base)
require(r["artifact_sha256"] == artifact and r["lock_sha256"] == r["build_lock_sha256"] == lock)
require(r["vendor_generation"] == {"packages_sha256": key, "tree_sha256": tree})
require(r["acceptance"] and all(x["expected_status"] == x["observed_status"] for x in r["acceptance"]))
# Production configures no staging HTTP Basic probes.
require(r["unauthenticated_protected_acceptance"] == [])
tx = r["database_transaction_id"]
require(re.fullmatch("[0-9a-f]{32}", tx) and r["database_changed"] is False)
j = json.loads((Path(data) / "state" / f"db-release-{tx}.json").read_bytes())
require(j["state"] == "COMPLETE" and j["transaction_id"] == tx and j["migration_cursor"] == 0)
ev = j["evidence"]
require(ev["COMPLETE"]["release_receipt_sha256"] == digest)
for stage, field, source in (
    ("RESTORE_REHEARSAL_VERIFIED", "database_backup_sha256", "backup_sha256"),
    ("RESTORE_REHEARSAL_VERIFIED", "restore_receipt_sha256", "restore_receipt_sha256"),
    ("MIGRATION_REHEARSAL_VERIFIED", "migration_rehearsal_receipt_sha256", "migration_rehearsal_receipt_sha256"),
    ("MIGRATIONS_VERIFIED", "migration_receipt_sha256", "migration_receipt_sha256"),
):
    require(re.fullmatch("[0-9a-f]{64}", r[field]) and ev[stage][source] == r[field])
print("N4 receipt and sealed no-DDL journal match")
PY
test ! -e "$DATA/shared/storage/framework/down"
systemctl is-active wpcaregrid-production-php8.5-fpm.service
env -i /usr/bin/python3 -I "$CTL" preflight
```

The Python block above is specific to the N4 no-DDL transaction. Set
PASS_FILE and PASS_SHA from the controller result. Require successful
preflight to independently validate the receipt against the active release
and database. Probe from the origin and separately from outside the host.

```bash
for path in /up /hu /en; do
  test "$(curl -sS --max-time 15 --resolve wpcaregrid.com:443:127.0.0.1 -o /dev/null -w '%{http_code}' "https://wpcaregrid.com$path")" = 200
done
# External workstation
for path in /up /hu /en; do
  test "$(curl -sS --max-time 15 -o /dev/null -w '%{http_code}' "https://wpcaregrid.com$path")" = 200
done
```

After PASS and the expected origin and public responses, run
`"$JOBS" open` and `"$JOBS" status`. Verify workers, scheduler and health
again. Record the outcome and end the merge freeze only after N4 PASS.

| Stop point | Required response |
|---|---|
| Before switch | Keep the fence closed. Inspect the base, gate and journal. Resume a retryable no-DDL stop only when preflight returns the exact pending H and ART. Use the same release command and fresh evidence. |
| After switch, Phase B, missing PASS or recovery required | Preserve the gate, journals, release directories and backups. Stop for reviewed fenced recovery. No manual symlink change, helper downgrade or automatic rollback assumption. |
| Phase A failure | Allow the helper to verify and restore the previous release. Confirm the active SHA, runtime and receipt before reopening. Interrupted Phase A activation can reconcile on preflight. |
| Regression after durable PASS | Prepare a forward fix with a reviewed newer primary head. A different package map requires its own approved generation. |

## N5 · second v2 release

Choose a later reviewed primary with a real application change. Set BASE to
the N4 PASS application SHA and H to the new primary. Repeat N4 evidence,
package, fence, preflight, release and acceptance using the new approvals.
**Do not repeat the #601 source edit.** For Phase A inspect the receipt
through the HTTP status checks only, omit the N4 transaction block and
require `database_changed=false`. For Phase B with DDL verify the journal
cursor against the reviewed migration count and require the corresponding
migration evidence. Use the actual build and candidate lock digests in
the receipt comparison. For unchanged G1 reuse the verified
generation and build lock. If only lock bytes change, record the two distinct
lock hashes, verify the generation with its original build lock and check
the candidate package key separately. If the key changes, return to the
build and N1 procedure with fresh pins. Determine the database path from
the complete diff. Only Phase A has automatic pointer rollback.

Require v2 on both the new and previous releases. Retain the legacy v1
release, receipt, shared vendor and archives. Removal is a separate decision.
Record both releases, their receipts, generation keys, tree and lock digests,
CI, reviews and final health in [PROJECT_STATUS](PROJECT_STATUS.md).
