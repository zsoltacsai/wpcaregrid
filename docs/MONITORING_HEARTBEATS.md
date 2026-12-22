# Heartbeat pings (push monitoring)

Uptime monitoring (for example Better Stack on the public site) sees that the site answers. It does not see that the
scheduler, the queue workers, the platform database backup or the customer backup scheduler have silently stopped. Those
parts are watched the other way round: the application sends an outbound HTTPS GET ("heartbeat") to an external monitor,
**only while the matching health condition is true**. The external monitor raises the alert when a ping is **missing**.

Everything is **off by default**: all four tasks are always registered (`schedule:list` shows them), but each one runs only while its own URL is configured, so with no URL nothing is requested and nothing is sent.

## What each ping means

`php artisan monitoring:heartbeat <name>` (`App\Console\Commands\Monitoring\SendHeartbeat`). The conditions reuse the existing health
sources (`App\Monitoring\Heartbeat\HeartbeatConditions`); there is no second health calculation.

| Name | Schedule | URL variable | A ping is sent only while |
| --- | --- | --- | --- |
| `scheduler` | every minute | `HEARTBEAT_URL_SCHEDULER` | `system:scheduler-heartbeat` (written by the scheduler every minute, shown on Owner → System) is younger than 5 minutes (`SystemStatus::scheduler()`) |
| `queue` | every minute | `HEARTBEAT_URL_QUEUE` | the queue check of Owner → System is not critical (no job waiting longer than 15 minutes, transfer queue safe; leftover failed jobs alone do not stop the ping), the driver is not `sync`, and **every** monitored worker queue (`default`, `backups`) has a pulse that a worker really executed within the last 15 minutes (`RecordWorkerPulse`: `monitoring:run` queues one per queue every 5 minutes, and only the worker running it advances the row's `source_at`; the monitoring engine's own bookkeeping times are not proof of life) |
| `platform_backup` | every 5 minutes | `HEARTBEAT_URL_PLATFORM_BACKUP` | the data of the newest **verified** platform database backup (`created_for_backup_at`, not the time of the verification) is younger than `platform_backup.max_verified_age_hours` (default **26**; with a daily schedule a run may take about 2 hours before this turns stale). A backup that is only uploaded, failed or `verification_failed` never counts |
| `customer_backup` | every 5 minutes | `HEARTBEAT_URL_CUSTOMER_BACKUP` | the scheduler gate is **open** (`BackupSchedulerGate`) **and** `backup:schedule` ran within 30 minutes (`HEARTBEAT_CUSTOMER_BACKUP_RUN_MAX_AGE_MINUTES`, default 30, range 10 to 240) without a website error (`backup-scheduler:last-run`) **and** no serviced website is overdue (below) |

Each ping is one `GET` of the configured URL. The result is `sent`, `failed` (connection error, timeout, any non-2xx
including a redirect), `refused` (URL not acceptable) or `not_configured`; conditions that do not hold print `unhealthy` or
`not_applicable` and send nothing.

### Not applicable is not healthy

`customer_backup` is **not applicable** while the scheduler gate is closed: `BACKUP_SCHEDULER_ENABLED` is off, platform recovery
mode is on, the release profile or the controlled pilot is closed, or the website list is missing or invalid (the reason codes of
`BackupSchedulerGate`, [BACKUP_SCHEDULER.md](BACKUP_SCHEDULER.md)). In that state **no ping is sent**, because a ping would
claim a working service that is intentionally not running. It is also not treated as a failure inside the application. At the
monitor this looks like a missing ping, so **create the `customer_backup` monitor only when the scheduler is switched on**, and
pause or delete it again when the scheduler is switched off on purpose.

### Which websites count (customer backups)

Same scope as `backup:schedule`: websites with a subscription and an active connector, not synthetic fixtures, limited to
`BACKUP_SCHEDULER_WEBSITE_IDS` when set. The ping stops (unhealthy) when **backups are not shown to be running** for any of them:

* **Skipped, never a problem:** a subscription that does not grant access or `SUBSCRIPTION_INACTIVE`, and a plan without backups
  (PROBONO, `BACKUPS_NOT_INCLUDED`). A site whose connector is not reporting in is also skipped: that is the connector alert, not a
  scheduler failure.
* **Problem, no ping:** any other `BackupPolicy` refusal (for example `STORAGE_NOT_CONFIGURED` when the backup storage setting is lost,
  or `NO_BACKUP_PLAN`; `backup:schedule` only reports these as `refused`, so the heartbeat checks them itself), a serviced site
  without a known entitlement or cadence, and an **overdue** site: its newest verified backup (or, if it has none, the start of
  service: the later of connector creation and the entitlement's effective date) is older than the cadence period times
  `HEARTBEAT_CUSTOMER_BACKUP_OVERDUE_FACTOR` (default 2, range 2 to 10): daily 2 days, weekly 14 days, monthly 62 days.
* **Website list:** when `BACKUP_SCHEDULER_WEBSITE_IDS` is set (the production pilot needs it unless `BACKUP_SCHEDULER_ALL_WEBSITES` is on; then every website counts and this check does not apply), every listed UUID must be a website
  in scope. A typo, or a pilot site that was re-paired or recreated under a new UUID, stops the ping, because `backup:schedule` would
  then consider nothing. Update the list when the pilot site changes.
* Without a list (local, staging) and with no serviced website at all, nothing is overdue and the ping is sent.

One problem site is enough to stop the ping.

## The one platform-backup freshness value

Before this change three places hard-coded **24 hours** (`PlatformDatabaseBackup::recoveryHealth()` → `Stale`, the `platform.backup`
monitor, the Owner platform-backups page) while `PLATFORM_DISASTER_RECOVERY.md` named **26 hours** as the warning threshold and the
Owner's recovery objective is a **7 day RPO** (noted in `PRODUCTION_READINESS_REVIEW.md`). They now all read
`config('platform_backup.max_verified_age_hours')` (`PLATFORM_DB_BACKUP_MAX_AGE_HOURS`, default **26**, range 1 to 1440), and
`monitoring:heartbeat platform_backup` uses the same value, so the Owner page, the in-app alert and the external heartbeat can never
disagree.

* **Daily cadence:** keep 26 (a daily slot plus slack so that normal jitter never flaps).
* **Weekly cadence under the 7 day RPO:** set `PLATFORM_DB_BACKUP_MAX_AGE_HOURS=192` (7 days plus one day of slack). Without this a weekly
  schedule shows "Stale" and stops the ping for most of each week.
* The value is a freshness alarm, not the RPO itself. The 48 hour critical level named in the disaster-recovery document is not
  implemented in code and is unchanged.

The default moved from 24 to 26 hours (the documented target). That is the only behaviour change outside the heartbeat.

## Better Stack setup

1. In Better Stack → Uptime → **Heartbeats**, create one heartbeat per ping you want. Suggested names: `wpcaregrid scheduler`,
   `wpcaregrid queue`, `wpcaregrid platform backup`, and (only when the customer backup scheduler is on) `wpcaregrid customer backup`.
2. Expected period and grace per heartbeat:

   | Heartbeat | Expected every | Grace period |
   | --- | --- | --- |
   | scheduler, queue | 1 minute | 5 minutes |
   | platform backup, customer backup | 5 minutes | 15 minutes |

   Choose the escalation channel (call, SMS or push) you will actually notice. A heartbeat that is down for the grace period alerts.
3. Copy each heartbeat's URL. It is a **secret token**: treat it like a password. Do not paste it into chat, tickets or the repository.
4. On the production host, add the values to the application `.env` (mode 0600, owner `deploy`), then rebuild the config cache as for any
   `.env` change (the next release does it, or the documented manual rebuild):

   ```dotenv
   HEARTBEAT_URL_SCHEDULER=https://uptime.betterstack.com/api/v1/heartbeat/<token>
   HEARTBEAT_URL_QUEUE=https://uptime.betterstack.com/api/v1/heartbeat/<token>
   HEARTBEAT_URL_PLATFORM_BACKUP=https://uptime.betterstack.com/api/v1/heartbeat/<token>
   # Only while BACKUP_SCHEDULER_ENABLED is on:
   HEARTBEAT_URL_CUSTOMER_BACKUP=https://uptime.betterstack.com/api/v1/heartbeat/<token>
   HEARTBEAT_TIMEOUT_SECONDS=5
   ```

5. Verify: `php artisan schedule:list` lists the four `monitoring:heartbeat <name>` tasks (each runs only while its URL is set). Run `php artisan monitoring:heartbeat scheduler`
   once: it prints `scheduler: sent` and the heartbeat turns "up" in Better Stack. A line such as `queue: unhealthy (no ping)` is the condition
   failing, not a delivery problem; see Owner → System.
6. Stop the scheduler on a test window (or pause the cron) to see that the alert actually arrives after the grace period.

Other monitors that accept a plain HTTPS GET (Healthchecks.io, Uptime Kuma push monitors, Cronitor) work the same way.

## What an absent ping means

A missing ping is the alert. It means either that the condition is false (scheduler stalled, a worker not pulsing, a stuck job,
no verified platform backup within the threshold, a customer backup window overdue), or that the pinging itself cannot run (the
scheduler or the host is down, the config cache is missing, the monitor URL is unreachable from the host). Check in this order:
`php artisan system:check` and Owner → System; `php artisan monitoring:heartbeat <name>` (the printed line says which); the
`laravel` log for `Monitoring heartbeat ping did not succeed.` (contains the heartbeat name and `failed`/`refused` only).
An absent `scheduler` ping with everything else present points at the scheduler; all pings absent together point at the host,
the network or the config cache. A worker that has just died is noticed when its last executed pulse is 15 minutes old, so within about 15 to 20 minutes (see the
limits below); a queue without a pulse is reported as unhealthy, never as healthy, even when it is empty.

## Safety rules (enforced in code and tests)

* **The URL is a secret.** It is never logged, printed, audited or placed in an exception. Logs and command output contain the
  heartbeat name and a fixed result code only (`scheduler: sent`). Exceptions from the HTTP client are discarded because their message
  contains the URL.
* Only `https://` URLs with a host, no embedded credentials, no whitespace, at most 2048 characters, and not `localhost` or a
  private/reserved IPv4/IPv6 literal. This is a literal check only: names that resolve to private addresses, numeric host shorthand, `*.localhost`,
  carrier-grade NAT ranges and non-standard ports are not blocked, so the URL must be one you got from the monitor. Anything refused is `refused` and nothing is requested. The URL comes from the host `.env`, never from a
  browser or an Owner form.
* Redirects are never followed (`allow_redirects=false`; a 3xx is a failed ping), no proxy, no cookies, one `GET`, no body sent, no retries.
  Timeout `HEARTBEAT_TIMEOUT_SECONDS` (default 5, limited to 1 to 10; the connect timeout is at most 5).
* A failed or refused ping is caught and logged as a warning; the command still exits 0, so it can never break the scheduler. Only an
  unknown heartbeat name exits non-zero.
* Each heartbeat is its own scheduled task (`withoutOverlapping`, `onOneServer`, UTC), registered always but **run only while its URL is configured**,
  so local, testing and staging environments send nothing unless a URL is set there. **Never reuse a production heartbeat URL in staging or
  any copied `.env`**: a staging ping would keep the production monitor green during a production outage. On the staging-next stack the task is classified
  `external` and stays held until the Owner's external opt-in ([STAGING_SCHEDULER.md](STAGING_SCHEDULER.md)).
* The heartbeats only read state. They start no job, change no setting and run no remote operation.

## Known limits

* A heartbeat proves that this host could reach the monitor and the condition held a moment ago; it does not prove that customers can
  use the site (that is the uptime monitor) or that a backup can be restored (restore rehearsals).
* Worker liveness relies on `monitoring:run` (every 5 minutes) queuing a pulse job per queue and on the time a worker last executed one
  (`RecordWorkerPulse::lastPulseAt`, 15 minute limit): a dead worker is noticed after about 15 to 20 minutes, not immediately. Before this
  change the monitor judged staleness from a timestamp that every monitoring write renewed, so the pulse could never go stale; the
  dispatcher in `RunMonitoring` now uses the pulse's own time (`source_at`) for both the in-app `platform.worker` monitor and the heartbeat.
  Rows written before the change carry a recent time once, so the first 15 minutes after the release are not proof.
* The customer backup heartbeat skips websites whose connector is not reporting in. If every connector drops for a platform-side reason,
  backups stop and this heartbeat stays green; the signal is the in-app connector alert and the uptime monitor.
* The customer backup check is a freshness check by cadence period, not a per-window audit. A website whose single window failed but
  whose previous backup is still younger than the factor allows is not flagged until it becomes overdue; failed windows stay visible
  in activity rows and logs ([BACKUP_SCHEDULER.md](BACKUP_SCHEDULER.md)).
* Heartbeat URLs sit in `.env` and, with a config cache, in `bootstrap/cache/config.php`, which is already private to the deploy user.
  Rotate a heartbeat by creating a new one at the monitor and replacing the value.

## Tests

`tests/Feature/Monitoring/MonitoringHeartbeatTest.php` (`Http::fake`): defaults send nothing and register nothing; each condition
healthy → exactly one ping to the exact URL, unhealthy → none; customer backup not applicable with the gate closed, overdue and
out-of-scope sites; one threshold drives `recoveryHealth()` and the heartbeat; non-https, credentials, private IP and `localhost` are
refused; redirects are not followed; client options (no redirects, no proxy, clamped timeout); exceptions and 500s do not throw and
never put the URL into logs or output. `tests/Feature/StagingSchedulerPolicyTest.php` classifies the task.
