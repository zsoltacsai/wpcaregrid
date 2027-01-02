# WordPress Connector compatibility policy

This policy describes the PHP runtime on the **customer-hosted WordPress site** where the Connector executes. It does not describe the Laravel SaaS server runtime, which remains governed by the root Composer requirements and its own CI lane.

## Evidence and promotion rule

The full Connector CI matrix (run whenever the Connector, its dependencies, a workflow or `config/compatibility.php` changes; other pull requests run 6 lanes, docs/CI_RUNNER_TIME.md) runs the real WordPress integration suite across PHP 8.2, 8.3, 8.4 and 8.5; WordPress 6.8 and 7.1 (plus 7.2 on the PHP 8.4 SQLite, MySQL and MariaDB lanes, whose exact-head matrix passed and which is therefore promoted in the server capability policy as a tested WordPress branch); and the explicitly listed MySQL and MariaDB branches in `.github/workflows/ci.yml`. Each lane exercises inventory and environment-fact collection, authenticated polling and job/result handling, security scanning, file and database backup/restore paths, and their filesystem, credential, tenant and authorization tests. The lane asserts the actual PHP, WordPress and database versions so a misconfigured runner cannot produce a false green result. A branch remains unpromoted in the server capability policy until its exact-head matrix passes.

CI evidence is necessary but not sufficient to enable a runtime/database branch in `config/compatibility.php`: add the branch only after the relevant exact-head CI matrix passes. Keep unknown branches as `UNKNOWN`, especially for backup, restore, remediation and other high-impact operations. Do not infer support from a neighboring PHP minor or from Laravel server tests.

The connector test harness selects PHPUnit versions that can run on each PHP branch. The Laravel server test suite stays on its separately declared PHP 8.4 runtime.

## Operation-specific support

Runtime and database facts are evaluated separately for each capability. Read-only inventory or security scanning may be supported while database backup/restore is not. WordPress upstream documents MySQL 5.5.5+ as its legacy minimum for current releases and recommends MySQL 8.0+ or MariaDB 10.11+. That core minimum does not certify Connector behavior or authorize backups. Versions below MySQL 5.5.5 are blocked; versions at or above that floor still require an exact tested Connector branch for database backup/restore. The tested MySQL branches are 5.7, 8.0 and 8.4; the tested MariaDB branches are 10.11 and 11.4 (CI fixtures `mariadb` and `mariadb114`); other branches remain `UNKNOWN`. MySQL 5.7 and 8.0 are end-of-life upstream, so operators should plan upgrades even where the Connector tests pass. Compatibility testing does not mean the database vendor still provides security updates. Database backup also requires `mysqli` and the normal capability, storage and authorization checks. A passing PHP result alone never implies database backup or restore support.

Sources: [WordPress requirements](https://wordpress.org/about/requirements/), [MySQL 5.7 release notes](https://dev.mysql.com/doc/relnotes/mysql/5.7/en/), and [MySQL 8.0 release notes](https://dev.mysql.com/doc/relnotes/mysql/8.0/en/).

## PHP 8.1 legacy policy

PHP 8.1 is an optional legacy-recognition branch only. It is end-of-life upstream and must show an explicit `RUNTIME_VERSION_EOL` warning. It is not in the tested support matrix and must remain `UNKNOWN` for capability authorization until a separately reviewed legacy test policy establishes a narrower safe operation set. Do not advertise it as a supported secure runtime.

## Extending the matrix

To add a PHP, WordPress, MySQL or MariaDB branch, extend the GitHub Actions matrix and its exact-runtime assertions, run the full Connector integration suite for the relevant combinations, inspect each job result, then update the matching tested branch in `config/compatibility.php` only after those fixtures pass. Unsupported or unavailable fixture combinations remain untested; no production capability may be inferred for them. The Laravel SaaS server database matrix is separate and is not evidence for customer-hosted Connector databases.

## Evidence freshness for queued operations

A mutating operation (backup, update, restore, security change, admin session) needs compatibility evidence no older than `COMPATIBILITY_OPERATION_TTL_SECONDS` (default 300 s) when it is **requested**. The connector polls every few minutes, so a backup or update that was admitted on fresh evidence may reach delivery after that window. For backups and updates only, delivery accepts evidence that was fresh when the job was requested: the allowed age is the operation window plus the time the job waited, capped by `COMPATIBILITY_DELIVERY_GRACE_SECONDS` (default 900 s). Restore, security changes and admin sessions keep the strict window at delivery. The snapshot must still match the current connector and every capability check must still pass; a newer failing snapshot replaces the older evidence.

## Low-traffic sites and cron wake nudges

Connector polling is scheduled by WordPress cron (`CONNECTOR_POLL_INTERVAL`, normally 300 seconds). Visitor-triggered WP-Cron may not run on a quiet site. When `JobQueue` creates queued work, the server schedules one unique, best-effort `NudgeWebsiteCron` job per website **after commit** on the `database` queue connection. This includes initial inventory, health and license jobs created during pairing. Denied customer actions, backup shadow evaluation and transfer monitoring do not themselves queue wakes. A worker consuming that connection's default queue and a shared cache supporting atomic locks are required. No migration or Connector release is needed. A sync default does not run HTTP inline. Dispatch/transport failures leave the original work queued; fixed-message logs contain only the website ID.

`CONNECTOR_CRON_NUDGE_ENABLED=true` enables this server-only aid (checked both at scheduling and execution). `CONNECTOR_CRON_NUDGE_MIN_INTERVAL=60` limits HTTP attempts per website, including failures, with a hard minimum of 60 seconds. Pending nudges hold a unique cache lock until processed; they are not retried. Disconnect/deletion or absence of eligible queued work makes a pending nudge a no-op. Use the existing shared cache consistently across web/worker processes. Do not clear unique locks while nudges remain pending.

The request is an unauthenticated GET to the saved site's fixed `wp-cron.php` endpoint (preserving a safe WordPress subdirectory), with only an **empty** `doing_wp_cron` value so WordPress acquires its own cron lock. A fresh nonempty timestamp does not wake WordPress: it is interpreted as an existing lock token and must exactly match the `doing_cron` transient, otherwise cron returns without running. See [WordPress cron source](https://github.com/WordPress/WordPress/blob/master/wp-cron.php). Saved query strings/fragments are discarded; credentials and job payloads are never sent. Only HTTPS/443 is accepted. Monitoring's public-origin validator rejects literal IPs, local/private/link-local/reserved answers and mixed public/private DNS; cURL pins the validated public answer, disables proxies and follows no redirects. Connect/total timeouts are 2/3 seconds and response download is aborted once the transport progress callback observes more than 1 KiB (a cURL chunk may exceed that threshold). No response content is used or logged. A redirect is a failed attempt, not a second request. This requests standard WordPress cron; it adds no remote execution endpoint or Connector command.

This is not a delivery guarantee: a firewall, blocked cron endpoint, stale schedule, or stopped SaaS worker can still prevent collection. After `CONNECTOR_DELIVERY_NOTICE_MINUTES=10`, the customer's website page shows an en/hu note for queued, never-delivered work. Waiting-for-backup and browser-claimed admin sessions are excluded. The note describes visitor-triggered cron as a usual explanation, not a diagnosis. For reliable scheduling ask the hosting provider to configure system cron to invoke WordPress cron regularly, verify that it runs, and then configure `DISABLE_WP_CRON` to disable visitor-triggered spawning. Never disable visitor spawning before the replacement schedule works. No production configuration is changed by this implementation. Onboarding steps, including sites that already set `DISABLE_WP_CRON`: [CONNECTOR.md](CONNECTOR.md#scheduling-on-the-wordpress-site-wp-cron--onboarding-guidance).

## Server read-only refresh and Site Health history (2026-12-06)

Customer and Operator compatibility refresh queue GET_INVENTORY and, when supported
and allowed by the existing service rules, SITE_HEALTH. Both are read-only and do
not require fresh mutating-operation evidence. Per-website locking prevents a
second queued/delivered SITE_HEALTH while one is pending or executing (execution
remains delivered until its final result). An existing inventory request does not
prevent the missing health request. Initial pairing already requests both; the only
periodic request is the opt-in scheduled refresh below. Connectors lacking health capability
can still refresh inventory. This is server-only and requires no Connector upgrade
or reinstall; individual items require the already implemented 0.4.9 SITE_HEALTH
behavior.

All report sources share HealthIngest. An item-less report updates the aggregate
status and ordinary findings but retains the last `site_health.*` item set. A new
item-bearing report replaces that set. Stored items carry their own report's
checked_at and are displayed “as of” that time, even when the aggregate is newer.
The aggregate health_checked_at uses the supplied report checked_at, falling back
to receipt time when missing. Item measurement times are unknown when checked_at
was absent or items predate this change; the UI explicitly says so. Retained
historical items do not override the latest aggregate status. No schema migration,
compatibility policy promotion or Connector source change is involved.

## Manual backup and update preflight

A customer pressing **Backup now** with missing, mismatched or stale evidence automatically requests `GET_INVENTORY` and, when supported, `SITE_HEALTH`. Update requests use the same preflight. The response explicitly says the check is queued or running and asks the user to retry after it completes: **no backup/update is auto-chained**. This avoids persisting a delayed operation intent or authorizing a later operation from an old click. A completed check does not imply the operation is supported; fresh UNKNOWN/BLOCK results get specific messages and remain refused. English and Hungarian messages explain missing/stale evidence, blocked/unknown capabilities, check queue failures and generic server policy refusal without exposing exception text.

Automatic preflight and the customer/Operator compatibility-check buttons share RequestCompatibilityCheck → JobQueue::refreshCompatibility, using one website row lock and reusing existing queued/delivered inventory and health jobs independently. Pending inventory does not suppress missing health work. Manual backups hold the same website lock through the active-backup check and job creation. An unfinished backup record or a queued/delivered backup job (including jobs without a backup link) prevents a second manual backup. Delivered is the job's active execution state; backup records additionally track running/uploading/verifying. All queries remain website-scoped, and customer authorization runs before any refresh is requested.

The 300-second request window and bounded delivery grace above are unchanged. `JobQueue` still enforces admission and delivery readiness independently. Preflight adds no Connector code, migration, production operation or new configuration. Its inventory and SITE_HEALTH jobs use the same JobQueue wake hook documented above; paired refresh work shares one unique pending nudge and the per-website HTTP throttle.

## Scheduled refresh (`compatibility:refresh`)

Evidence otherwise ages out because nothing refreshes it between explicit checks. `php artisan compatibility:refresh`
(scheduled every five minutes, `App\Console\Commands\RefreshCompatibilityEvidence`) requests the same refresh as the
customer and Operator buttons, through `RequestCompatibilityCheck` → `JobQueue::refreshCompatibility`: `GET_INVENTORY`
and, when supported, `SITE_HEALTH`. It never queues a backup, update, restore, scan or any other job, and `JobQueue`
still authorises each job (active connector of the website, active service).

| Variable | Default | Meaning |
|---|---|---|
| `COMPATIBILITY_AUTO_REFRESH_ENABLED` | `false` | Strict boolean (`App\Support\StrictBool`): only `true`, `1`, `on`, `yes` enable it; anything else, typos included, is off. The scheduler skips the task while it is off and the command checks again. |
| `COMPATIBILITY_AUTO_REFRESH_INTERVAL_MINUTES` | `20` | Whole minutes between two refreshes of one website, clamped to 5..120. A value that is not plain digits falls back to 20. |

A website is refreshed only when **all** hold:

- it has a subscription that permits service (`Website::allowsServiceOperations()`, the same rule `JobQueue` applies:
  active or grace-period paid plans and PROBONO within its dates) and an active customer;
- its active connector is reporting in (`Presence::Connected`); an offline connector gets nothing, so work never
  piles up for a site that cannot collect it;
- it is not a synthetic fixture;
- no `GET_INVENTORY` or `SITE_HEALTH` job (from any source) is queued, waiting or delivered;
- its evidence is older than the interval (plus jitter), or does not match the current connector, whoever refreshed it last;
- the previous scheduled refresh is older than the interval plus a stable per-website jitter (0–20 % of the interval,
  from the website UUID, so sites spread out). After scheduled refreshes that did not complete (failed, expired or
  cancelled) the wait doubles per such refresh, at most eight intervals;
- platform recovery mode is off (`PLATFORM_RECOVERY_MODE`): then the command queues nothing at all.

At most 25 websites are refreshed per run. The jobs carry `requested_by = system:compatibility-refresh`; each queued
refresh writes one `compatibility.check_requested` website audit row (actor `system`, `source: auto_refresh`), none
when nothing was queued. Operator-console checks write the same row with the operator as actor (`source: operator`).
`php artisan system:check` shows a **Compatibility refresh** row: off (default), on with the interval, or paused by
recovery mode (WARNING). On staging-next the task is classified `connector` and held until the connector opt-in.

**What it can and cannot keep fresh.** A security scan needs evidence younger than `COMPATIBILITY_DYNAMIC_TTL_SECONDS`
(default 1800 s, 30 minutes); a 20-minute refresh (plus jitter and the connector's poll delay) keeps that window
covered for a connected site. Keep the interval at 20 or below for that; a longer interval saves requests but lets
scan evidence lapse in between. A backup or update needs evidence younger than `COMPATIBILITY_OPERATION_TTL_SECONDS`
(300 s, plus at most `COMPATIBILITY_DELIVERY_GRACE_SECONDS` for a job that was already admitted). No schedule can meet
the 5-minute window without hammering every site, so the scheduled refresh does not try: a backup still needs a
compatibility check right before it (the customer's **Backup now** preflight, or the Operator console's
**Run site compatibility check** button, then the backup once the connector has reported).

## Health report time and persisted bounds (AppSec follow-up, 2026-12-06)

Health report measurement times are bounded by the server's
`connector.health_max_future_skew_seconds` (default **300 seconds**). A timestamp
later than server receipt + that skew is replaced by receipt time for the aggregate
and supplied item measurements; the report is accepted rather than dropped. Older
measurements are preserved as measured, even when stale. Missing item times stay
unknown. The WordPress health source in RunWebsiteProbe also ignores timestamps
beyond the same bound, emitting unknown/unverified with no trusted source time;
legacy future dates cannot create indefinitely fresh observations or recover an
incident. The existing one-hour source freshness window and health calculator remain.

Inbound reports allow **50 findings**. Persisted merged findings have an explicit
**100-finding maximum**, enough for a previous valid 50-item Site Health set plus a
new 50-finding item-less report. Normal merges therefore retain every fail/warning
entry. Oversized legacy merges are stably ordered with fail/warning entries first,
then pass/unknown, and capped at 100; no fail/warning is displaced in favour of a
pass/unknown. If even actionable entries exceed 100 in an oversized legacy row,
the first 100 are retained in merge order. The latest aggregate status is unchanged.

Replacement uses **receipt order**, serialized under the existing website lock.
An older item-bearing report can replace newer items, but keeps its older measured
time visibly and becomes stale accordingly; no measurement-order/replay protection
is claimed. No migration, Connector release/reinstall or environment variable is
needed. Deployments refresh the normal server config cache for the new default.

## Historical item freshness label (QA follow-up, 2026-12-06)

The shared customer/Operator item-time component explicitly labels a measured item
**Older result — may be out of date** once its own measurement is at or beyond
`connector.health_freshness_seconds` old (default **3600 seconds**), and directs the
reader to refresh through the compatibility check. The original status badge and
measured date remain historical information. A fresh aggregate report does not
reset item age; fresh items have no stale label. Missing item measurement times
remain unknown, without an invented age. These labels do not change stored status,
severity or the unified health calculation.

RunWebsiteProbe uses that same setting for WordPress source freshness instead of
its previous hardcoded one hour; the default and future-skew protection are
unchanged. EN/HU text is covered in both templates; live Operator routes retain the
existing English-only locale policy. No schema/Connector/reinstall change is needed;
normal deployment config-cache refresh loads the new shared default.

## Signed Connector self-updates (0.4.10)

Connector **0.4.10** is a single combined release: signed updater plus scanner
corrections with bundled rules **2026.12.1**. Bootstrap the final merged package
once to obtain both; server deployment alone does not replace site plugin files.

The standard WordPress updater requires libsodium, ZipArchive, direct filesystem access and
no Connector work/restore/maintenance state. Unknown rollout, missing public pin,
unsigned package and incompatible PHP/WP minimums refuse automatic updates. Sites
using FTP credentials continue heartbeat/read-only operation and report automatic
updates unavailable. Existing outdated-version mutation blocking is unchanged.
Versions older than 0.4.10 need a one-time manual bootstrap. 0.4.10 itself pins no
update key, so 0.4.10 -> 0.4.11 also requires a manual install; only releases after
0.4.11 can update automatically (once the kill switch is enabled); see
[CONNECTOR_UPDATES.md](CONNECTOR_UPDATES.md) for offline signing, custody, rollout
and recovery. No PHP/database capability branch is promoted by this feature.
