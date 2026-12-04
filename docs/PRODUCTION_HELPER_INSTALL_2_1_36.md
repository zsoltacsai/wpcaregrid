# Production helper 2.1.36 — application updates without DDL

Measured on the production host: helper 2.1.35 returned `database_scope_not_rehearsed` for primary `5ede15f49a5db70f3230561227ddfff5910548bd`, artifact `287384b52db490157880faefe411567d99d722d5d6db7b02c33ead6afdde4a2f`. This candidate changes PHP application code but has zero migration changes. The marketing-only Phase A allowlist is intentionally unchanged.

The successor permits an empty migration sequence through the existing Phase B backup, isolated restore, schema/ledger/data comparison, fence and durable journal path. It closes the maintenance gate before the no-DDL backup. An empty declared sequence must have identical migration source paths and blobs to the prior release. No migration callback or DBA handoff runs for that sequence. Before advancing, the coordinator requires the target schema, ledger and data to match the verified restore checkpoint. Its receipt records the unchanged fingerprint; resume remains journal-bound and idempotent. Runtime acceptance and atomic activation remain mandatory.

The installed release manifest records `database_rehearsal_required=true`; reconciliation therefore still verifies the complete database transaction for an application update whose `database_scope` is `unchanged`. `database_changed=false` honestly distinguishes this from a migration-bearing release. The compiled exact 5ede/2.1.33 archive handover, frozen 2.1.33 vendor bridge, admission 1.0.2, V3.2 and confinement remain unchanged. No source archive is rebuilt or relabelled.

Install disabled using the exact manifest `deploy/release-manifests/production-deployment-helper-2.1.36.json`; verify NO_OP and unchanged BPF inode. Enable only the measured policy pins. Companion 1.0.3 binds this helper. Predecessors 2.1.35 and companion 1.0.2 are preserved. Do not enable 2.1.34 (persisted bridge incompatibility).

Tests cover actual backend preparation plus durable coordinator advancement for zero DDL, refusal of schema/ledger/data drift, and no migration callback, alongside predecessor DBA-handoff regressions. These are synthetic source tests, not a production restore receipt. A confined host run and owner activation are still pending. No new host acceptance or deployment PASS is claimed.

Review corrections: an unreceipted no-DDL activation now enters the same fenced HOLD as a migration-bearing activation; it never synthesizes an incomplete PASS receipt. A durable no-DDL transaction receipt remains recognized after a later failure. Early preparation failures remove only a newly created, inode/content-verified maintenance gate, and only before a journal exists with no pending transaction. Pre-existing gates and journal-backed attempts remain closed. Repeating MIGRATIONS_VERIFIED rechecks the stored unchanged fingerprint, and final acceptance uses that checkpoint rather than a fresh baseline. Eight targeted tests cover these cases. Interrupted activation without a receipt still requires explicit recovery; automatic recovery or a host rehearsal is not claimed.

Pre-activation no-DDL read/cleanup errors retain FENCES_CLOSED or MIGRATIONS_VERIFIED instead of marking RECOVERY_REQUIRED. The gate stays closed, and the next invocation re-restores the pinned backup and rechecks its unchanged checkpoint before retrying. Migration-bearing and post-activation ambiguous failures retain the conservative recovery path. The ninth focused test covers retryable-journal preservation; this does not claim automatic recovery from an unreceipted pointer switch.

QA review corrections: a release **with** migrations that fails before the first migration is applied (for example a missing DBA receipt) keeps its resumable journal exactly as in 2.1.35; only a started mutation or a no-DDL journal enters the stop path. A retryable no-DDL stop returns `HOLD/phase_b_retryable`, distinct from `phase_b_recovery_required`. A no-DDL failure after the pointer switch (`activated`), or a drifted/invalidated target (`empty_migration_database_changed`, `phase_b_restore_target_*_mismatch`), marks `RECOVERY_REQUIRED` instead of looping. Resume through the controller: `preflight` recognises exactly one unfinished journal that has no migrations and is in `FENCES_CLOSED` or `MIGRATIONS_VERIFIED` (root-owned, 0600, valid hashes), requires a durable receipt for the active release and a verified closed maintenance gate, skips only the live HTTP acceptance (which the closed gate makes impossible) and returns `pending_retry`. `release` then resumes only that exact application SHA and artifact hash (anything else is `HOLD/retry_pending_for_other_release`), requires `authorize` to PASS, and calls `deploy`, which re-restores the pinned backup and refuses on any target drift. Any other, ambiguous or migration-bearing unfinished journal keeps the strict path and fails closed. The preflight itself is covered by unit tests of the journal selector and the controller branches; a full `preflight` run needs a host and was not exercised.

## Independent review record (head a8fa97db, DeepSeek V4.1 Flash, read-only)

QA: PASS WITH FINDINGS (corrected above; the journal-aware `preflight` and `deploy_release`-level no-DDL tests remain open). AppSec: PASS WITH FINDINGS, no Critical/High. Open, not yet changed in code:

- **Low:** after a durable PASS receipt, a failing `advance("COMPLETE")` re-closes the maintenance gate and `preflight` cannot reconcile while the gate returns 503. Recovery is to remove the verified gate and re-run `preflight`. Reachable for code-only releases as well.
- **Low:** the no-DDL freeze gate lives in the application-writable storage tree, so it is an availability control; tampering is caught afterwards by the unchanged-database comparison (`empty_migration_database_changed`, now `RECOVERY_REQUIRED`).
- **Low:** `database_scope`, `database_migrations` and `database_rehearsal_required` are read from the unhashed `release-manifest.json`; the source-delta check runs only for a freshly staged release, not when an existing `releases/<sha>` is resumed.
- **Info:** owner provisioning calls `_run_fixed` directly with a hash-pinned PHP snippet instead of the exact-argv allow-list; any edit to that snippet is a root-console DB mutation channel and needs explicit review.

Not verified by either review: host AppArmor/seccomp behaviour, a real restore or no-DDL deploy, and live manifest values.

## Re-review record (head 5e88bc89, DeepSeek V4.1 Flash, read-only)

QA re-review: PASS WITH FINDINGS; findings 1-6 FIXED, 7 partly (the `preflight` branch had no test). Addressed afterwards: preflight tests (qualifying retry, unverifiable gate, missing receipt, foreign base), a gate that cannot be verified now falls back to the strict path instead of stranding the journal, the selector also requires `previous_sha == active_sha`, and `_NO_DDL_NON_RETRYABLE` accepts the component-suffixed schema-mismatch codes. Recorded, not changed: the controller retry branch calls `deploy` without `stage` (if `inbox/<sha>.tar` is gone the retry is refused with `file_unavailable`); the retry offer exists only for no-DDL journals, so a migration-bearing `DBA_HANDOFF_REQUIRED` resume still cannot be driven through `controller release` (same as 2.1.35); a no-DDL failure before `FENCES_CLOSED` leaves a journal the selector does not offer; `preflight` returns `None` after a successful unreceipted-release reconcile (unchanged from 2.1.35).

## AppSec re-review record (head 5e88bc89)

Verdict: PASS WITH FINDINGS, no Critical/High.

- Fixed: the preflight retry offer no longer skips the whole database reconciliation of the active release.
  `_reconcile_database_success_receipt(..., accept_http=False)` runs the journal identity, pinned backup and live
  fingerprint checks and skips only the live HTTP acceptance, the fence check and the `COMPLETE` advance (`deploy`
  re-verifies fences itself). Drift of the active release therefore blocks the offer. Tested, mutation-verified.
- Recorded, unchanged: a failing `COMPLETE` advance after a PASS receipt re-closes the gate and also strands other
  gated unfinished journals the selector excludes (`PREPARED`/`BACKUP_VERIFIED`/`RESTORE_REHEARSAL_VERIFIED`,
  migration-bearing `DBA_HANDOFF_REQUIRED`); recovery stays manual (remove gate, strict preflight). The gate is
  application-writable (availability only). `release-manifest.json` migration fields are not hash-chained.
  Owner provisioning's pinned PHP snippet needs explicit review on any edit.
- Recorded, new: the selector does not validate `profile`/`database`/`schema`/`evidence` or inbox presence (the
  transaction module and `deploy` do, fail-closed); its ownership/no-follow paths are mocked in tests.
  `phase_b_restore_target_*_mismatch` raised during preparation returns a direct HOLD (journal stays `PREPARED`/
  `BACKUP_VERIFIED`, not offered for retry), not `RECOVERY_REQUIRED`. A gate re-creation failure on the stop path
  leaves the failed candidate serving (pre-existing, needs `storage/framework` to vanish).
- Not verified by any review: host behaviour (AppArmor/seccomp, real restore, real preflight/deploy).
