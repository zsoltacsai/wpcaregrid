# Scheduled customer backups

`php artisan backup:schedule` (every five minutes) queues the recurring backup of each serviced website. It reuses the
existing engine: `BackupService::request` → `BackupPolicy` → `JobQueue` → `CapabilityReadiness` → connector job
(`BACKUP_FULL`) → `TransferBackup`. Only a backup that reaches **`verified`** counts as a successful backup.
This document is the contract for the scheduler; the engine itself is described in [BACKUP_ENGINE.md](BACKUP_ENGINE.md).

**Status:** implemented, **off by default**. Nothing is scheduled on production until the Owner switches it on (see
[Enabling it for the pilot](#enabling-it-for-the-pilot)).

## Cadence (one source)

The cadence is never configured here. It is the `cadence` of the subscription's backup entitlement
(`SubscriptionBackupEntitlement`, written from the pricing catalogue) and is cross-checked against
`BackupPolicy::for()->frequency`; a disagreement fails closed (`entitlement_mismatch`, nothing queued).

| Plan | WordPress | WooCommerce |
|---|---|---|
| Basic | monthly | weekly |
| Business | weekly | daily |
| Secure | daily | daily |

PROBONO (an internal plan) has **no backups**: `BackupPolicy` answers `BACKUPS_NOT_INCLUDED` before anything else is
read, and `JobQueue::refusal` refuses any backup job for it again at queue and delivery time. A missing price, plan
or entitlement never means "backups allowed" (`no_entitlement`, nothing queued).

## Switch and release gate

Every condition must hold (`App\Release\BackupSchedulerGate`, fixed reason codes, fail closed):

| Condition | Reason code when it fails |
|---|---|
| `BACKUP_SCHEDULER_ENABLED` is exactly `true`/`1`/`on`/`yes` (`StrictBool`; **default off**) | `switch_off` |
| platform recovery mode is off | `platform_recovery_mode` |
| `BACKUP_SCHEDULER_WEBSITE_IDS`, when set, is a valid UUID list | `website_ids_invalid` |
| profile `production_owner`: the controlled pilot is enabled (`ProductionPilot::enabled()`: pilot switch, invited e-mail, a consistent Stripe set: test mode, or live with the separate approval) | `pilot_closed` |
| profile `production_owner`: `BACKUP_SCHEDULER_WEBSITE_IDS` lists at least one website, or `BACKUP_SCHEDULER_ALL_WEBSITES` is on (covers every website, replaces the list) | `website_ids_missing` |
| profile `staging_active`: allowed here; `StagingSchedulePolicy` still holds `backup:schedule` until the connector opt-in | – |
| `marketing_only`, `invitation_beta`, `staging_admin_qa` (outside local/testing) | `release_profile_closed` |

The command checks the gate itself, so a closed gate only prints the reason and stores it in the `backup-scheduler:last-run`
cache entry. The inventory hook (below) checks the same gate. When `BACKUP_SCHEDULER_WEBSITE_IDS` is set and `BACKUP_SCHEDULER_ALL_WEBSITES` is off, every
action — queueing, evidence refresh and the hook — is limited to those websites (other customers' sites are never
touched).

The scheduler does not depend on, and never changes, `BACKUP_RESTORE_ENABLED` and `SECURITY_REMEDIATION_ENABLED`; both
stay `false`. When the pilot ends (Stripe mode changes, or the profile changes) the gate has to be revisited
deliberately: on `production_owner` it closes with the pilot, which is the safe direction.

## One run, per website

`ScheduledBackupPlanner::consider()` returns one fixed outcome code per website, in this order:

1. entitlement known and subscription grants access, else `no_entitlement`; plan without backups → `not_included`;
   other policy refusal → `refused`;
2. window of the current cadence (UTC `daily:YYYY-MM-DD`, `weekly:YYYY-Www`, `monthly:YYYY-MM`);
3. **idempotency:** any backup of the window that did not fail and was not deleted (queued … verified, expired) →
   `satisfied`. A `deleted` backup never satisfies a window: it counts as a used attempt (its window key stays taken by
   the unique index), so the replacement takes the next attempt number (`…#2` after a first-attempt deletion, `…#3` after a deleted `#2`). The unique `(website_id, schedule_window)` index remains the last
   line against two racing runs (`ALREADY_SCHEDULED`, which is only `satisfied` when a non-failed backup of the window
   really exists, otherwise `refused`);
4. **failures:** a `failed`, `corrupt` or `deleted` backup is a used attempt. After one, the next attempt waits
   `failed attempts × BACKUP_SCHEDULER_RETRY_BACKOFF_MINUTES` (`backoff`) and uses window `…#2`, `…#3`. At
   `BACKUP_SCHEDULER_MAX_ATTEMPTS` (default 3) → `exhausted`;
5. connector not reporting in → `offline` (nothing is queued, not even a refresh);
6. **no overlap:** a backup in progress, an active restore, or a queued/waiting/delivered backup, update, restore or
   security-change job → `busy` (the next run looks again; pre-update backups are backups, so they count too);
7. **evidence:** `CapabilityReadiness` must pass for the backup job *and* the evidence must still have
   `BACKUP_SCHEDULER_MIN_EVIDENCE_REMAINING_SECONDS` (default 90) of its 300 s
   (`COMPATIBILITY_OPERATION_TTL_SECONDS`) left. Delivery itself adds `compatibility.delivery_grace_seconds` (default
   900 s) on top, so this margin is deliberately stricter than the delivery rule: a backup is queued only while its
   evidence would still be valid without that grace. Otherwise
   the scheduler requests the same read-only refresh as the customer/operator button (`RequestCompatibilityCheck`:
   `GET_INVENTORY` + `SITE_HEALTH`, `requested_by = system:backup-scheduler`, audit `compatibility.check_requested`
   with `source: backup_scheduler`) → `refresh_requested` / `refresh_pending` (at most one per website per
   `BACKUP_SCHEDULER_REFRESH_COOLDOWN_MINUTES`, at most `BACKUP_SCHEDULER_MAX_REFRESHES_PER_RUN` per run).
   A blocked or unknown capability (not just stale evidence) is never refreshed around: `capability_blocked`;
8. otherwise the backup is queued (`queued`, reason `scheduled`, actor `scheduler`).

**Why a hook:** a refresh only completes when the connector next polls, and the evidence is valid for five minutes.
`InventoryIngest::store` therefore calls `ScheduledBackupPlanner::evidenceRefreshed()` right after it stores fresh
evidence; if a backup is due it is queued immediately, while the evidence is fresh. The hook never asks for another
refresh, never throws into the ingest, and is inert while the gate is closed or for websites not on the list.

"Backup required" semantics are unchanged: pre-update backups, `BACKUP_REQUIRED_FAILED`, restore safety backups and
remediation preconditions use `BackupService`/`PreUpdateBackups` exactly as before. A scheduled backup that fails
does not block updates by itself; an update still needs its own verified pre-update backup.

## Failure visibility

- Per run: the console summary (`queued N; satisfied=…, backoff=…`) and the `backup-scheduler:last-run` cache entry (UTC time and outcome counts, or the gate reason).
- Each failed backup already writes `backup.failed` (customer- and operator-visible activity). `backup:monitor`
  fails backups stuck for `BACKUP_STALE_AFTER_HOURS`.
- When retries are used up, one `backup.schedule_exhausted` activity row per window (customer/operator visible) and an
  `error` log line (`website` UUID and window only).
- `capability_blocked`, `refresh_refused`, `entitlement_mismatch` and `refused` produce one `warning` log line per website, outcome and code
  per six hours. Logs carry UUIDs and fixed codes only, never domains, paths or credentials.
- E-mail for `backup.schedule_exhausted` (customer in their language, Owner in English), once per website and window, off unless `MAIL_BACKUP_EXHAUSTED_NOTICES_ENABLED` is on: [TRANSACTIONAL_EMAIL.md](TRANSACTIONAL_EMAIL.md). A single failed attempt is not mailed.

## Enabling it for the pilot

Prerequisites (all must be true; none is changed by this code):

1. Release containing this change deployed; `BACKUP_STORAGE=s3` configured and the [off-host checklist](#off-host-storage-checklist) below worked through, at least items 1–4;
2. the pilot website has a **manual verified** backup first (operator button) so storage, transfer and verification are proven on the real site;
3. the pilot is enabled (`PRODUCTION_PILOT_ENABLED=true`, Stripe test mode), workers `default` and `backups` running, scheduler timer running (fence open);
4. in the production `.env`: `BACKUP_SCHEDULER_WEBSITE_IDS=<pilot website UUID>` and `BACKUP_SCHEDULER_ENABLED=true`, then rebuild the config cache (the next release does it; manual rebuild per [PRODUCTION_RUNTIME_JOBS.md](PRODUCTION_RUNTIME_JOBS.md)).

Verify: `php artisan backup:schedule` prints `Queued …`; `php artisan schedule:list` shows `backup:schedule` every five minutes; the
website's activity shows `backup.requested` (actor system), then `backup.verified`. Roll back by setting `BACKUP_SCHEDULER_ENABLED=false` and rebuilding the config; queued/running backups finish normally.

Connector polling matters: the connector is nudged when a job is queued (`CONNECTOR_CRON_NUDGE_ENABLED`), but WP-Cron
decides when it runs. If the connector collects a backup job later than the evidence TTL, `JobQueue` cancels it
(`JOB_NOT_ALLOWED`), the backup fails and the retry rules above apply. Watch this on the pilot site before widening.

## Off-host storage checklist

Facts from this repository (not verified against the live provider):

- Customer backups use `BACKUP_STORAGE` (`s3`, `sftp`, `local` development only). `docs/DEPLOYMENT.md` states that the S3 path
  (SSE-C, Hetzner `HeadObject` checksum behaviour) has **not** had a real Hetzner E2E. The platform *database* backup (separate code path,
  `PLATFORM_DB_BACKUP_*`, bucket `wpcaregrid-platform-db`) is live; that is not evidence for customer backups.
- Verification is SHA-256: native checksum when the provider returns one, otherwise read-back hashing (`BACKUP_VERIFY_READBACK`, default on).
- `backup:retention` is **report-only**; new verified backups get no expiry from the legacy values; the GFS evaluator runs in shadow
  mode and no deletion executor is enabled for running subscriptions. Backups of an **ended** subscription have their own path, off by default: `BACKUP_SERVICE_END_DELETION_ENABLED` ([BACKUP_ENGINE.md](BACKUP_ENGINE.md)). `M12_BACKUP_DELETION_ENABLED` belongs to the privacy erasure plans and does not control it.
- The scheduler adds recurring backups, so storage now grows without an application-side bound until retention is enabled.

Still missing / to decide (Owner or later milestone):

| # | Item | Who | Notes |
|---|---|---|---|
| 1 | Real E2E of the customer-backup S3 path against Hetzner (upload, multipart, `HeadObject`, read-back verify, one range download) | Claude + Owner (credentials) | Do with the pilot site's manual backup. Record result in `PROJECT_STATUS.md`. |
| 2 | Dedicated bucket (or prefix) and credentials for customer backups, scoped to put/get/delete on the prefix, no listing | Owner | Do not reuse the platform-DB key. Private bucket. |
| 3 | `BACKUP_S3_ENCRYPTION_MODE=sse-c` and `BACKUP_S3_SSE_C_KEY` (64 hex), **escrowed off-host** (offline copy held by the Owner, separate from the server and from `APP_KEY` backups) | Owner | Losing the key makes every backup unrecoverable. Confirm the copy exists before enabling the scheduler. |
| 4 | Offline copies of `APP_KEY`, platform-DB encryption key `k1` (`~/.local/state/wpcaregrid/platform-backup-encryption-key-k1` on the Owner's machine) and the Connector update signing key | Owner | Recovery needs DB backup **and** matching `APP_KEY`. |
| 5 | Bucket lifecycle: add **only** "abort incomplete multipart uploads after 7 days". No expiration rule on objects until the application retention/GFS executor is enabled, or objects disappear while rows still say `verified`. | Owner | Verify the provider supports the rule. |
| 6 | Application retention: decide GFS counts, enable the reviewed deletion executor (M12 review) and `backup:retention` follow-up | Claude + Owner | Until then monitor bucket size manually. |
| 7 | Object versioning/lock for ransomware protection | Owner decision | Provider support not verified here; versioning interacts with deletion cost. |
| 8 | Restore rehearsal: isolated restore of one real pilot backup, timed against the 8 h RTO / 7 d RPO; live restore stays off (`BACKUP_RESTORE_ENABLED=false`) | Owner + Claude | Staging rehearsal first ([ISOLATED_STAGING_RESTORE_V2.md](ISOLATED_STAGING_RESTORE_V2.md)). |
| 9 | Alerting on missing backups (e-mail/notification when `exhausted` or when no `verified` backup is younger than 2× cadence) | Claude, next milestone | Visibility today is activity rows and logs. |
| 10 | Storage monitoring: bucket size/cost alert at the provider | Owner | |

## Known limitations

- E-mail exists only for the exhausted case and only when switched on (item 9, first half); a missing-backup-age alert is still open.
- A backup window is "satisfied" by an in-progress backup; if it later fails or is corrupt, the retry rules apply, so a window is not final until the backup is verified.
- Windows are UTC; a site that comes online late in a window is backed up when it is next seen and the window is still current.
- Evidence timing depends on the connector collecting jobs within the five-minute evidence window.
- Owner → System shows three read-only detail rows on the "Safety switches" check: the switch, the gate (open, or closed with its reason code) and the number of listed websites (never the ids). They are deliberately not a status-driving switch: `scripts/deploy-staging.sh` requires `safety` to be OK, so enabling the scheduler never changes it. The last-run summary is not shown there yet (data is in the `backup-scheduler:last-run` cache entry).
- One website raising an unexpected exception no longer stops the run: it is logged with the exception class and the website UUID only (outcome `error`) and the next website is processed.
- The `backup.schedule_exhausted` row is written under the website row lock after re-checking for an existing row, so concurrent runs write it once. There is no unique key without a migration; the lock is the guard.
- Exit code: `backup:schedule` exits non-zero only when **every** attempted website raised an exception (outcome `error` for all of them, so cron/monitoring sees a failed run); a run with some errors still exits 0 because the other websites were handled and each error is logged. A gate denial and a run with no websites exit 0.
- The row lock has no automated test: `lockForUpdate()` is a no-op on SQLite (the CI database for this suite), and proving mutual exclusion needs two real connections on MySQL/InnoDB, which this suite does not have. What is pinned instead: the check and the write happen inside one transaction. Verify the lock in a MySQL rehearsal before relying on it for concurrent runners (the scheduler runs on one host, `withoutOverlapping`, so this is defence in depth).
- Max attempts is read as `max(1, …)`: a partial or stale configuration cannot produce a false "retries used up" row.

## Tests

`tests/Feature/Backups/ScheduledBackupSchedulerTest.php`: default off and strict switch values, gate per release profile,
cadence for all six plans, idempotency, evidence refresh and hook, busy/offline/inactive/capability skips, retry/backoff/exhaustion,
cross-tenant allowlist; window boundaries (year/ISO-week/month rollover, timezone conversion), a missed window, a verified-after-failed mix, a deleted backup, `max_attempts` 0/null/negative, exception isolation, `ALREADY_SCHEDULED` narrowing, every release-profile branch, the exhausted row written inside one transaction (the lock itself only bites on MySQL; there is no two-connection test), and the Owner display (`tests/Feature/Owner/SystemStatusTest.php`). Existing coverage: `TransferAndRetentionTest` (windows, entitlement), `ProbonoPlanTest` (no backups), `StagingSchedulerPolicyTest`.
