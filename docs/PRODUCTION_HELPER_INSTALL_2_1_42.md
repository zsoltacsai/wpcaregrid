# Production helper 2.1.42 — immutable vendor generations

**Status 2026-12-12: installed and enabled on production (N0–N3 done); the first v2 release (N4) is pending.** The
[manifest](../deploy/release-manifests/production-deployment-helper-2.1.42.json)
pins a new version alongside 2.1.41. Operations, policy keys, V3.2 review,
confinement, admission, database gates and first-install bootstrap stay fixed.
CI runs both helper versions independently.

## Evidence and scope

The B1 jobs passed on `d13ff134` ([AppArmor](https://github.com/zsoltacsai/wpcaregrid/actions/runs/48888473972/job/150348633266),
[FPM](https://github.com/zsoltacsai/wpcaregrid/actions/runs/48888473972/job/150348633496))
and again on the Pint-only successor `e62abb80`
([AppArmor](https://github.com/zsoltacsai/wpcaregrid/actions/runs/48890050842/job/150354057396),
[FPM](https://github.com/zsoltacsai/wpcaregrid/actions/runs/48890050842/job/150354056992)).
These runs establish the hidden path on isolated runners. Production still
requires its own admission, runtime checks and Owner decisions.

The [format specification](PRODUCTION_VENDOR_GENERATION_FORMAT.md) defines
the immutable generation. The contract binds
`/var/www/wpcaregrid-production/releases/.vendor-generations` directly
beneath the release root. There is no operator-selectable path. Only the
separate B4 installer publishes generations. The helper never installs,
updates or garbage-collects one.

| Role | Verification |
|---|---|
| Existing byte-exact v1 bridge | The 2.1.41 shared vendor rule. Only a previously released identity with a durable PASS may use a compatible superset. |
| First-install bootstrap | Frozen v1 bridge, exact package map and independently pinned shared tree. |
| Ordinary candidate, new or resumed | Only v2. Check before discovery and cache building, and recheck the complete tree after cache verification immediately before pointer publication. |
| Live, previous, rollback or recovering v2 release | Always exact, including when a PASS exists. Never use a shared vendor fallback. |

The helper derives the key from the release lock and regenerates the entire
v2 file with that key in both positions. This enforces the FORMAT §4 pattern
and byte comparison without resolving a path from PHP text. Only the frozen
v1 bytes select legacy verification. The bridge inventory has one exact
absolute symlink per other top-level name. The helper checks metadata,
canonical six-key provenance, installed production packages, loader settings,
root classmap exclusions, file count, total size and tree digest.
`vendor_generation_missing` stops a candidate before activation.

V2 deploy receipts carry `vendor_generation.packages_sha256`,
`vendor_generation.tree_sha256`, `build_lock_sha256` and `lock_sha256`.
These fields are informational. A package key can survive a lock byte change.
Compare both lock hashes in the GO record. Preflight reopens a newly
reconciled PASS and checks its digest before reporting success.

## N0 through N5

The [live release record](PROJECT_STATUS.md) supersedes the older example in
[design R.1](PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md).

1. **N0, read-only.** Confirm all four values below together against the
   current release manifest and raw durable PASS. Stop on any drift. Replace
   the missing pin and its pending-state test only after measurement, then
   regenerate the source chain, rerun tests and review the exact final diff.
2. **N1.** Only G1 is needed for N4. Verify it with B4 before proceeding.
   Keep the shared vendor, the live v1 release and its PASS through N5.
   The #604 lock hold is removed by the N4 source PR.
3. **N2, disabled first.** After separate approval, use the nine-file chain
   specified by the versioned installer under
   `/home/deploy/.private/wpcg-production-helper-2.1.42`. Verify the
   root-owned installer against the reviewed manifest. Follow the
   [prior coexistence procedure](PRODUCTION_HELPER_INSTALL_2_1_41.md#install-procedure-disabled-first-separate-owner-go)
   with 2.1.41 as predecessor, preserving the previous Phase B policy bytes.
   Require `production-v2.1.42.json` with `enabled=false`. No shared vendor swap.
4. **N3.** A separate Owner GO covers the enabled policy with the new pins,
   jobs fence closure, controller preflight against the v1 predecessor and
   reopening the fence on PASS. Preserve the disabled policy copy.
5. **N4.** Require the reviewed primary head and the restored #601 lock.
   Check the Phase B conditions below before authorizing this deployment.
   From the first v2 pointer switch onward only 2.1.42 can reconcile that
   release. Never revert helper policy during an interrupted activation.
6. **N5.** The second v2 deployment uses a later approved primary head.
   #602 is already live. There is no manual rollback command or automatic GC.

| Predecessor field | Repository evidence to confirm at N0 |
|---|---|
| Application | `4f70acf9c017d75468756d5c53302a6511069a88` |
| Release artifact | `6cac34f396e42ae9a1d9168a8cc2bc2739b06a41af4442777f48c5b3b80f691c`, measured by N0 and pinned by #613. |
| Building helper | `de468d12ec17b5028d350adf329d3f4a40241982fbd2bdf9d9f6c20690e1c8b9` |
| PASS file | `deploy-1ddacc55dff7d27ad701-422c03a3032f.json`, SHA-256 `f017faf468056fc6f83f526fa753f0aafed786eabbe46e2684376e27f80d90a6` |

### Recovery boundary for N4

**The Phase A assumption in design R.1 does not hold for a fresh lock change.**
The inherited `_phase_a_paths_only` allowlist excludes `composer.lock`.
The actual G0 → G1 change requires Phase B rehearsal even with zero migrations.
Keep the backup, restore, maintenance gate and journal requirements. A
qualifying pre-activation no-DDL stop can be retryable. After the switch,
a no-DDL failure requires fenced recovery. An unreceipted activation marked
`database_rehearsal_required` holds for recovery. Do not promise automatic
pointer rollback for N4 or run a manual pointer switch.

Only the ordinary Phase A failure path automatically restores the previous
pointer and reloads FPM. Interrupted Phase A activation verifies the previous
release, accepts and seals a healthy candidate or restores and verifies
the base. Both v1 and v2 bases are checked using their respective rules.

## Source pins before N0

| Item | SHA-256 |
|---|---|
| entrypoint | `773a4c1868131a484f2cfc2402385a2b1ab69e31453466ca78bdbab356ab65da` |
| backend | `86cda11cd915ae96ff16583bacd74660aaaa6377d2268d08dd28cc415616f6e9` |
| transaction module | `e5648f7f40e3c22f0d7f6cda48db8f650335d2494cc964f2a142dbd8fc10052a` |
| environment contract | `c304bb8ed6d1740f967b5ee0ae504c207c5fe56ac93355ea48b30f2c95a4207c` |
| release review policy | `59ec5f10f4bc22005f45dc81cb34d2572e5504aab04db2296506df90d16de2b9` |
| helper artifact | `fb2919392086784e42f00e5f91fb1b510d9079882e6474df1ee18d38c944c5c7` |
| controller | `156fd218cea9633387bbe4337631ed599c055c39164eed42c5e3b091422122cb` |
| root installer | `5bbfc716886ea0a9ea37198f194ee07dd826079e9525f43926215e2b8c79041f` |

Hash individual sources first. The entrypoint computes `artifact_digest` over
the version, schema, compatibility contract and seven digests including both
admission inputs. Update the controller's artifact pin, then the installer
source, artifact and controller pins. Hash the installer last. Refresh the
manifest and this table. The installer and owner-runtime tests check the chain.

## Local checks

Use an unprivileged checkout with both historical commits available.

```sh
for suite in scripts/tests/production-helper-2-1-42-*-test.py; do
    python3 -B "$suite" || exit 1
done
```

The optional real-tree test expects `out-old` and `out-new` below a build
directory, each with `generation.json` and `extracted/vendor/`. It copies
both trees into private temporary storage, verifies the full hashes and runs
pointer and rollback exercises with synthetic ownership and mocked services.

```sh
WPCG_B3_BUILDS=/path/to/builds python3 -B \
  scripts/tests/production-helper-2-1-42-vendor-generations-test.py Generations.test_real_trees
```

### Off-host evidence, 2026-12-11

Both local passes completed with the two 97-package no-dev trees. The timed
full generation checks below include metadata and provenance. The runs
overlapped, so these timings are local observations only.

| Build input | Tree SHA-256 | First run | Repeat |
|---|---|---:|---:|
| G0, `4f70acf9` | `94a04109d683f529fafb5000357c5dd82dc99078f2595f3dea73c3834c52f399` | 8.984 s | 19.687 s |
| G1, `6d915e75` | `ea9a09466b9ab9c0942076464f5ed6ff3ea3c7da14a8c9bba66fb28a7f71937c` | 9.604 s | 11.239 s |

The private Phase A fixtures exercised failed acceptance back to v1,
successful activation on G1 and v2 rollback in both directions. The fresh
lock-change test separately confirmed the Phase B rehearsal path and stopped
at the mocked database boundary. The no-DDL suite exercised journal recovery.

Behavioral mutation checks caught a v1 candidate, installed extras, a mismatched
directory key, disabled final tree hashing, ignored manifest keys, ignored
bridge bytes, relative links, incoming fallback, removal of the final check
and removal of the durable PASS requirement. The isolated B4 tests also
failed when the deploy lock was bypassed or an existing target was renamed over.
