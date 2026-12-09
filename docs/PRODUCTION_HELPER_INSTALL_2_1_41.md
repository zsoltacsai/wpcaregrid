# Production helper 2.1.41: shared-vendor transition for already released releases

Successor of 2.1.40. **Source, tests and docs only: not installed, not enabled, nothing run on a host.**

Everything not listed below is the 2.1.40 code with only the version strings changed. That includes the operator, owner
and pilot acceptance, the canonical env grammar, the exact 2.1.38 and 2.1.39 predecessors and the receipt handling. The
entrypoint, transaction module and environment contract differ from 2.1.40 only in their version strings. 2.1.41 adds one
exact, host-measured 2.1.40 predecessor (see "Predecessor identity" below).

Runbook that needs this helper: [PRODUCTION_VENDOR_REFRESH.md](PRODUCTION_VENDOR_REFRESH.md).

## Why

Release `e64901e3` (#581) adds `minishlink/web-push` and 9 dependencies. Its `composer.lock` has 97 runtime
packages; the live shared vendor (`/var/lib/wpcaregrid-deploy/production/shared/vendor`) has 87.

Helper 2.1.40 compares the shared vendor's `vendor/composer/installed.json` with a release's `composer.lock` by
**strict equality**, and it does that not only for the release being installed but also for the live and previous
release: in `preflight`, at the start of `deploy`, and on every rollback and interrupted-activation recovery.
Its bridge check also wants one link per top-level shared vendor name in every release.

- Vendor kept at 87 packages: the `e64901e3` candidate fails `composer_vendor_lock_mismatch`.
- Vendor refreshed to 97 packages: the live `4b4e9ba8` release fails `composer_vendor_lock_mismatch` and
  `release_vendor_bridge_inventory_invalid` (four new top-level names: `minishlink`, `php-http`, `spomky-labs`,
  `web-token`) in `preflight`, at the start of `deploy`, and in a failure rollback.

No ordering of "swap the vendor" and "deploy" passes 2.1.40.

## Change (backend only, one rule)

`_verify_shared_vendor_for_lock(..., released=False)` and `_current_release(..., released=False)` gain one keyword.
The default is the exact 2.1.40 rule.

| | Release being installed (default) | Already released release (`released=True` **and** a durable PASS receipt) |
|---|---|---|
| Package map | `installed == locked` (unchanged) | every locked package present with the **same name, version and reference**; the vendor may carry **more** packages |
| Extra packages | none | only non-dev: not in `installed.json` `dev-package-names` (which must be a list) and not in the release lock's `packages-dev`; otherwise `composer_vendor_dev_package_present` |
| `installed.json` `dev` | must be `false` (unchanged) | must be `false` (unchanged) |
| Ownership, modes, size limits, provenance grammar | unchanged | unchanged |
| Classmap: no `App\`, `Database\Factories\`, `Database\Seeders\` | unchanged | unchanged |
| Bridge (`releases/<sha>/vendor/`) | a link for **every** top-level shared name (unchanged) | a link for every top-level name **except** those that belong only to extra packages outside the release lock. `composer`, `bin` and the bridge `autoload.php` are never optional. Every present entry is still the exact symlink to the same shared entry; extra or foreign entries still fail |

`released=True` takes effect only when the release has a durable, identity-checked PASS receipt for its exact
application SHA and artifact (`_release_has_durable_pass`, the same `_successful_receipt` check `preflight` uses).
Without one, for example a never-accepted interrupted activation, the exact rule applies at every call site; an
invalid receipt still refuses (`release_receipt_identity_invalid`). It is passed only where the release is already
released:

| Call site | Release | Rule |
|---|---|---|
| `preflight` → `_current_release` | live release | released; **exact again** when the live release has no durable PASS receipt (an interrupted activation is not a released release) |
| `deploy_release` → `_current_release` (previous) | previous live release | released; **exact again** when `previous_sha == application_sha` (same-SHA redeploy or reconciliation) |
| `deploy_release` failure rollbacks (two sites) → `_current_release` | restored previous release | released |
| `_reconcile_database_success_receipt` → `_current_release` | receipt-backed active release | released |
| `_reconcile_unreceipted_active_release` → `_verify_release_directory` (base) and the restored base | rollback target | released |
| `_attach_candidate_shared_links`, `_verify_candidate_shared_links` | candidate being installed (incl. a resumed published candidate) | **exact** |
| `deploy_release`, right before `_atomic_symlink(final, …)` (after the cache re-verification) | **every** candidate, Phase A and Phase B, new or resumed | **exact** (review P1: a Phase A candidate has the same lock as the previous release and was otherwise never checked itself) |
| `deploy_release` bootstrap `COMPLETE` → `_current_release`, `_bootstrap_verify_inventory` | bootstrap release | **exact** |

`scripts/tests/production-helper-2-1-41-vendor-transition-test.py` pins this table: an AST census of every call
of `_current_release`, `_verify_shared_vendor_for_lock` and `_verify_vendor_bridge` with its enclosing function and
keyword, plus an AST check that the exact candidate check sits between the cache re-verification and the only
`_atomic_symlink(final, …)` with nothing in between that runs the candidate. Widening the rule to any install path,
or removing the pre-activation check, fails it.

**Not changed:** `dev=false`, root ownership and modes, the App\ classmap ban, the bridge byte format (frozen at
2.1.33) and content check, the bootstrap tree digest, the refusal of Composer/npm as root, the `current` symlink being
switched only by the helper. The helper still never writes to the shared vendor and never rewrites a published
release's bridge.

**What it allows, concretely:** with the 97-package vendor in place, the live `4b4e9ba8` release passes `preflight`,
the start of `deploy` and a failure rollback; `e64901e3` is still checked exactly (97 == 97) and gets a full bridge.

**What it does not allow:** a candidate on a vendor that differs from its lock in any way (`composer_vendor_lock_mismatch`,
as in 2.1.40), including a marketing-only (Phase A) release of the 87-package lock on the 97-package vendor; an
already active release without a PASS receipt on a superset vendor; a released release whose locked package changed version or reference, or is missing; an extra dev
package; an App\ classmap entry.

## Predecessor identity (done: measured 2.1.40 release pinned)

Every successor helper must accept the release that is active when it is installed. 2.1.41 keeps the exact 2.1.38 and
2.1.39 identities and adds one exact 2.1.40 identity. There is no general fallback.

**Measured on the host (read-only, root) and pinned as `_PRED_2140_*`** in `_release_helper_identity` and
`_receipt_helper_identity`, mirroring `_PRED_2139_*` (2.1.40 commit `f5623df0`):

| Field | Value |
|---|---|
| application SHA | `4b4e9ba88899c157184d63951cee6d7f70c6f992` |
| release `artifact_sha256` | `d4469f75ad3331b261e4f0f14b8fd741fd949c6b19a6095efba74c5c1b7f1a90` |
| building helper | 2.1.40, contract `wpcaregrid-deployment-profile-v2.2`, `helper_sha256` `e9e518087f5a6a81e250fbc252bc9a0239c36bf85a07c2c284a53bfde0ef8d5b` |
| `installation_mode` in the release manifest | absent |
| sealed PASS receipt (raw SHA-256) | `cd43621217c7e797915d8239b7427c9d467f3102851ace279983df2d7d7c0269` |
| receipt fields (as measured) | profile `production`, result `PASS`, reason `release_accepted`, helper 2.1.40, contract v2.2, `previous_sha` `64e1bdd570c66d6be280cdcd2fe04cd4e23f9fe3`, `completed_at` `2026-12-08T11:04:50.632118+00:00` |

The building helper digest equals `helper_artifact_sha256` in `production-deployment-helper-2.1.40.json` (the
predecessor test asserts this). The receipt's profile, result, application SHA, artifact and contract are exactly what
`_successful_receipt` requires; its raw bytes are not in the repository, only their digest.

**Only this release.** Any other 2.1.40-built release (another application SHA, artifact, helper digest or receipt) is
still refused by `preflight` (`release_manifest_identity_invalid` / `release_receipt_identity_invalid`): fail-closed,
production is not changed. If the active release is no longer `4b4e9ba8` when 2.1.41 is installed, measure again and
re-pin before the install GO.

Measurement procedure used (read-only, root, on the host; repeat it to re-check before the install GO):

```sh
R=/var/www/wpcaregrid-production
readlink $R/current                                   # releases/<application sha>
python3 -I -c 'import json,sys; m=json.load(open(sys.argv[1])); print(m["application_sha"], m["artifact_sha256"], m["helper_version"], m["helper_sha256"], m.get("installation_mode"))' "$R/current/release-manifest.json"
ls /var/lib/wpcaregrid-deploy/production/receipts/ | grep '^deploy-'   # the PASS receipt for that (sha, artifact)
sha256sum /var/lib/wpcaregrid-deploy/production/receipts/deploy-<id>-<…>.json
```

The pin changes the backend and therefore every pin after it (section "Pins"); the version stays 2.1.41 because it has
never been installed.

## Install procedure (disabled first; separate Owner GO)

Same as 2.1.40 ([PRODUCTION_HELPER_INSTALL_2_1_40.md](PRODUCTION_HELPER_INSTALL_2_1_40.md)):

1. Preconditions: the predecessor pin above is merged and reviewed; the active release is still the pinned `4b4e9ba8`; CI is
   green on the exact head; signed offline release evidence exists.
2. Copy the nine-file transfer chain from the manifest to `/home/deploy/.private/wpcg-production-helper-2.1.41`
   (mode `0600`, owned by the transfer user).
3. Verify the root-owned installer copy against `root_installer_sha256` in
   `deploy/release-manifests/production-deployment-helper-2.1.41.json`.
4. Temporarily disable the enabled 2.1.40 Phase B policy for the installer, run `install_production_helper_2_1_41.py`,
   then restore the 2.1.40 policy byte-for-byte.
5. Result: `/usr/local/libexec/wpcaregrid-deploy/production/2.1.41/` and `production-v2.1.41.json` with
   `enabled=false`. 2.1.40 stays installed and enabled.
6. Enabling 2.1.41 is a further Owner GO: build `production-v2.1.41.json` from the measured 2.1.40 policy, changing
   only the source pins (`backend`, `entrypoint`, `environment_contract`, `helper_artifact`, `transaction_module`); keep
   the disabled copy; close the production jobs fence, run `production_deploy_controller_2_1_41.py preflight`, expect
   `PASS`, open the fence.
7. Only then the vendor swap of [PRODUCTION_VENDOR_REFRESH.md](PRODUCTION_VENDOR_REFRESH.md) section 6.

**Rollback:** set the 2.1.41 policy back to `enabled=false` and use 2.1.40 again. That works **only while the
shared vendor still equals the live release's lock**. Once the vendor has been swapped, 2.1.40 cannot pass `preflight`
for the older release; swap the vendor back first (runbook 6.3, only while no 97-package release is live) or stay on 2.1.41.

**Companion provisioning:** owner provisioning 1.0.7 is bound to helper 2.1.40 paths and policy. It is not changed
here; if owner provisioning is needed after 2.1.40 is disabled, a 1.0.8 bound to 2.1.41 must follow.

## Pins (source)

| Item | SHA-256 |
|---|---|
| entrypoint | `cdd6313319d44165f70c966963b2368d419957b81d3b2af92942a9ab4cbdf7a3` |
| backend | `0ae332c419326a5fe48e9fbac013efcc4c5efbd151fc18862142bc88d0965f51` |
| transaction module | `36a64b6b068786bd7fc9e600b30d61dbc8b4dc394e97e528327b00b00dea0298` |
| environment contract | `5c2b1cfd7d9b89b8f67820b181f6f683dc9f3b948edff0acbde4983cf8189286` |
| review policy V3.2 | `59ec5f10f4bc22005f45dc81cb34d2572e5504aab04db2296506df90d16de2b9` (unchanged) |
| helper artifact | `de468d12ec17b5028d350adf329d3f4a40241982fbd2bdf9d9f6c20690e1c8b9` |
| controller | `3d83a0d4d41a2fbc6b68de7550ecc8da8614ced90fcd285692efd1455c33d9e7` |
| root installer | `90e25e2cbeecde141cffb7b8acf8ab55dc02af30b85994d75fc4a8a21a516299` |

Derived exactly as for 2.1.40 (the same procedure reproduces every 2.1.40 pin): file SHA-256 of each source;
`helper_artifact_sha256` = the entrypoint's `artifact_digest()` over `schema`, `helper_version`,
`compatibility_contract` and the seven source digests (including the admission module and pins); the controller pins
the artifact, the installer pins sources, artifact and controller, so `root_installer_sha256` is last. The
predecessor pin changed the backend and therefore every pin after it; the entrypoint, transaction module,
environment contract and review policy are unchanged.

## Tests

- `scripts/tests/production-helper-2-1-41-vendor-transition-test.py` (new, 24 tests, synthetic, real bridge, real
  file metadata and real PASS receipts): 87-package lock live release on a 97-package vendor passes as released; the same check without
  `released` fails `composer_vendor_lock_mismatch`; a new release on a different vendor still fails (both directions);
  a 97-package new release on the 97-package vendor passes exactly with a full bridge; extra or locked package with a
  changed version or reference, a missing package, an extra dev package (by `dev-package-names` or the lock's
  `packages-dev`), `dev=true`, a missing `dev-package-names`, an App\ classmap entry and wrong modes fail; the released
  bridge still needs every locked name, `composer` and `bin`, and refuses foreign or extra links and changed bridge
  bytes; the repository's own lock replayed as 87 → 97; no receipt, a foreign release's receipt or an unpinned
  2.1.40 receipt keeps the exact rule (or refuses); extras named `composer/*` or `bin/*` never make those links
  optional; the AST call-site census, the pre-activation ordering and the exact defaults.
- `production-helper-2-1-41-deploy-release-test.py`: the `_current_release` stub requires the `released` keyword on
  every deploy path it serves; the receipt-less `preflight` path re-checks exactly; a receipt-backed one does not;
  the last vendor check before the switch is the exact one on the candidate, and a candidate lock mismatch never
  switches the pointer; a same-SHA redeploy is refused by its exact re-check before anything else.
- `production-helper-2-1-41-predecessor-test.py`: 2.1.38 and 2.1.39 identities kept; the measured 2.1.40 release is
  accepted with its exact application SHA, artifact, building helper (equal to the 2.1.40 manifest pin) and raw receipt
  digest; a changed application SHA, artifact, helper digest or version, receipt digest, a bootstrap marker, another
  2.1.40-built release and a cross with the 2.1.39/2.1.38 identities are refused; exactly four `_PRED_2140_*` names.
- The other 2.1.40 suites rebased to 2.1.41 (installer, cleanup, CI evidence, DBA handoff, no-DDL, owner and operator
  acceptance, owner runtime).
- Mutation check (run manually before each commit, each one fails the suite by behaviour, not only by a pin):
  default `released=True`; candidate attach with `released=True`; subset comparison in the exact branch; dropping
  the dev-package check; making every bridge name optional; dropping the same-SHA exact re-check; `composer`/`bin`
  optional; dropping the pre-activation exact check; dropping the PASS-receipt condition.
