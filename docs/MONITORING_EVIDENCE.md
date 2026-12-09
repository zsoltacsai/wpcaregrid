# Monitoring evidence

Every `MonitoringObservation` carries a small `evidence` map. `MonitoringEngine::record()` passes it to
`MonitoringEvidence::assertSafe()` before anything is stored, and the rule is strict on purpose:

- only the allowlisted keys in `App\Monitoring\MonitoringEvidence::KEYS`;
- each value is a PHP scalar (`string`, `int`, `float`, `bool`) or `null`; strings are at most 512 bytes;
- no arrays, no objects: not a model, not a Carbon date, **not an enum**.

The caller converts: an enum goes in as `->value`, a date as `->toIso8601String()`, a count as `int`. The rule is never
relaxed to accept what a caller forgot to convert.

## Incident: `monitoring:run` failed every five minutes (2026-12-06 → fix)

**Symptom (production log):** `production.ERROR: Monitoring evidence must be bounded scalar data.` on every
`monitoring:run`, from 2026-12-06 on, also after the `c2c8e05e` release.

**Cause:** `RunMonitoring::security()` stored the latest finished security scan as
`['scan_status' => $lastScan?->status]`. `SecurityScan` casts `status` to the `App\Security\ScanStatus` enum, so the
value was an enum object, and `MonitoringEvidence` refused it. The bug existed since M10, but `$lastScan` stays `null`
until a scan is `completed` or `partial`; the first one on production was the pilot site's console security scan on
2026-12-06 (operator console opening). From then on every run threw.

**Effect:** the exception aborted the whole command at `security()`. The checks before it (database, scheduler, queue,
workers, platform backup/recovery, providers, billing, security feed) were still recorded; everything after it was not:
`platform.security-scan`, `monitoring.pipeline`, the `website.*` probe dispatch (`RunWebsiteProbe`) and
`monitoring.dispatch`. Website monitoring results therefore stayed at their 2026-12-06 values. The heartbeat pings
(`monitoring:heartbeat`) are a separate scheduled command and were not affected.

**Fix:** `'scan_status' => $lastScan?->status?->value` (`'completed'` / `'partial'` / `null`). The evidence rule is
unchanged. The other evidence values in `RunMonitoring`, `RunWebsiteProbe`, `RecordWorkerPulse` and `WebsiteProbe` were
reviewed: they are already ints, bools, strings, `->value` strings or ISO-8601 strings.

**Tests:** `tests/Feature/Monitoring/MonitoringRunEvidenceTest.php` runs `monitoring:run` with a completed and with an
overdue partial scan (both failed with the production message before the fix), checks that the run reaches the probe
dispatch, and that `MonitoringEvidence` still refuses an enum object.

**After deploying the fix:** the first run dispatches the website probes again. Expect `website.*` results and possibly
incidents/Owner alerts to catch up with the current state (for example the pilot site's existing `attention`). If no
production worker runs the probes, `monitoring.pipeline` becomes critical after two runs, which is a real finding, not a
side effect of the fix.

**Read-only check on the server (no code change needed):**
`php artisan tinker --execute="dump(App\Models\SecurityScan::query()->whereIn('status',['completed','partial'])->min('completed_at'));"`
should show a time on 2026-12-06 that matches the first error line; after the release the log line stops and
`monitoring_results` has a fresh `observed_at` for `check_id = 'monitoring.dispatch'`.
