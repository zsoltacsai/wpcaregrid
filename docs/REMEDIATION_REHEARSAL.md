# Security remediation rehearsal (local fixture, 2026-12-08)

**Production remediation stays disabled.** `SECURITY_REMEDIATION_ENABLED` is `false` in `.env.example`, in
`config/security.php` and in the committed deployment examples (the live host values are the Owner's to confirm with `system:check`); this work changed no committed default. The switch was
`true` only inside a throw-away fixture `.env` under `$REHEARSAL_DIR`, and row 9 turned it back off.

This rehearsal attempted R2/R3 (not met, see row 6) and covers R4 (fixture sample only), R7 (fixture only), R9, R10 (without the
functional check) and R11 from [PRODUCTION_READINESS_REVIEW.md](PRODUCTION_READINESS_REVIEW.md) "Remediation
rehearsal: prerequisites". It ran on an isolated local fixture only: no production, no staging, no pilot site, no
SSH, no customer site, no Owner key.

Harness: [scripts/security/remediation-rehearsal/](../scripts/security/remediation-rehearsal/README.md).
Logs: [docs/evidence/remediation-rehearsal/](evidence/remediation-rehearsal/) (paths redacted to `$R`, `$REPO`,
`$HOME`; the logs contain no passwords, TOTP secrets, tokens, pairing codes or real hostnames: the fixture uses
`localhost` and `*.example.invalid`).

## Result

Final evidence run on 2026-12-08 (after the harness isolation fix, see "Harness isolation"): one `all.sh` run from scratch: instance 1
(rows 8 and 6), then instance 2 (rows 7, 1-5, 2-4, then row 9). Each row's checks are in the linked log.

| Row | What | Result | Checks | Log |
|---|---|---|---|---|
| 1 | Quarantine a flagged file (inert `WEBSHELL_MARKER` sample in uploads), then undo: file back, SHA-256 equal | **pass** | 1, 1a-1d: 23/23 | [matrix.txt](evidence/remediation-rehearsal/matrix.txt) |
| 2 | Core file repair (`wp-includes/class-wp-embed.php`) after a verified FULL backup: official 7.1.5 bytes back, tampered copy in quarantine, rescan clean | **pass** (health check only) | 9/9 | matrix.txt |
| 3 | Plugin file repair (classic-editor 1.7.0): official file back, plugin still active, rescan clean | **pass** (health check only) | 7/7 | matrix.txt |
| 4 | Plugin deactivation: refused `DISABLE_PLUGIN_NOT_ALLOWED` with the switch off; with `SECURITY_REMEDIATION_ALLOW_DISABLE_PLUGIN=true` on the fixture, plugin inactive, files untouched | **pass** (health check only) | 6/6 | matrix.txt |
| 5a | Refused: finding not confirmed (`FINDING_NOT_CONFIRMED`) | **pass** | 2/2 | matrix.txt |
| 5b | Refused: missing `security.remediate`: HTTP 403 (route middleware), service `NOT_AUTHORIZED`, no row | **pass** | 3/3 | matrix.txt |
| 5c | Refused: unauthenticated: 302 to `/operator/login`, no row | **pass** | 2/2 | matrix.txt |
| 5d | Refused: wrong tenant: tenant B's finding under tenant A's website 404 (scoped binding); tenant B's incident with tenant A's finding `NOT_AUTHORIZED`; no row | **pass** | 3/3 | matrix.txt |
| 5e | Refused: switch off (`REMEDIATION_DISABLED`, audited) | **pass** | 2/2 | matrix.txt |
| 5f | Refused: double request while the first is queued (`REMEDIATION_IN_PROGRESS`, audited) | **pass** | in 1b | matrix.txt |
| 5g | Replay of the same `SECURITY_QUARANTINE` payload: Connector `REMEDIATION_ALREADY_APPLIED`, completed remediation unchanged | **pass** | 2/2 | matrix.txt |
| 5h | Refused: file changed since the scan: `FILE_CHANGED`, nothing moved, audited | **pass** | 3/3 | matrix.txt |
| 5i | Stale backup (older than 60 min): not used; a new FULL backup (`recovery`) is made and verified first, then the change runs | **pass** | 2/2 | matrix.txt |
| 5j | Required backup impossible: `BACKUP_REQUIRED_FAILED`, remediation `blocked`, file untouched, audited | **pass** | 3/3 | matrix.txt |
| 5k | Request rate: 4th request within a minute HTTP 429, no row | **pass** | 2/2 | matrix.txt |
| 6 | Pre-remediation FULL backup verified (6a in the matrix and 6.1), then restore of exactly that backup on the fixture through the console | **fail**: product findings A and B | 9/13 | [row6-restore.txt](evidence/remediation-rehearsal/row6-restore.txt) |
| 7 | Quarantine dir outside the web root (dir 0700, stored files 0600) | **pass** (fixture only) | 1/1 + in 1b | matrix.txt |
| 8 | Scanner false-positive sample, remediation off: full scan of clean core + 3 default themes + 9 plugins | **pass**: 0 medium/high/critical findings (1 low: `CONFIG_FILE_EDITOR_ENABLED`) | 3/3 | [row8-scanner-sample.txt](evidence/remediation-rehearsal/row8-scanner-sample.txt) |
| 9 | Exit: `system:check` shows remediation On, switches back to `false`, `config:cache`, `system:check` safety OK, request refused `REMEDIATION_DISABLED` | **pass** | 4/4 | [row9-exit.txt](evidence/remediation-rehearsal/row9-exit.txt) |
| - | Functional verification (checkout, forms, user login, e-mail) after any change | **not run** | - | - |
| - | Restore isolation on a real host, real hosting, staging copy (R1) | **not run** | - | - |

Order: on instance 2 the verified pre-remediation FULL backup (6a) came before every remediation step. The restore of
such a backup (row 6) ran on instance 1, a separate fixture built the same way, because a failed restore leaves its
site in maintenance by design (finding A). The restore rehearsal therefore **did not succeed** before remediation, so
R2/R3 are not met.

Audit (instance 2, `security.*`): 9 `remediation_requested`, 2 `finding_quarantined`, 2 `quarantine_restored`,
3 `finding_remediated`, 1 `remediation_failed FILE_CHANGED`, 1 `remediation_blocked BACKUP_REQUIRED_FAILED`,
refusals `FINDING_NOT_CONFIRMED` 1, `NOT_AUTHORIZED` 2, `REMEDIATION_DISABLED` 1, `REMEDIATION_IN_PROGRESS` 1,
`DISABLE_PLUGIN_NOT_ALLOWED` 4; the incident for the critical finding stays open (it needs an operator's functional
check to resolve). After each change: a rescan, the operator site check (inventory + `SITE_HEALTH`) and a fixture HTTP
smoke (home, REST API, login page 200). **Health check only, no functional check.**

Integrity coverage on the clean sample: 21,935 files verified, 0 modified/missing/extra; 2 `unavailable` by design
(`hello.php` and the Connector itself have no WordPress.org package). The vulnerability scanner is not configured in
the fixture (`VULNERABILITY_SOURCE_NOT_CONFIGURED`), so R4 says nothing about vulnerability findings.

### Harness corrections during the rehearsal

- Every request must follow a fresh operator site check (300 s TTL); the harness runs it before each request.
- The console's rate limit (3/min per operator, 10/h per website) is real; the matrix needs more requests, so each
  row starts with an empty limiter (`cache:clear`, fixture only), and row 5k shows the limit.
- Row 6's first evidence run read the newest RESTORE job, which was the queued compensating recovery; its empty
  result made two checks pass vacuously. Fixed in `e1bcf04c` (reads the restore's own job, requires checks present)
  and instance 1 was re-run. The earlier run is described under finding B.

## What ran

| | Version / value |
|---|---|
| Laravel source | the committed head the run started from (`07fc4e1f`, shown in each log header), detached `git worktree`s of the branch; application code identical to `8ebe681c` (only the harness differs), Laravel framework v13.44.1 |
| PHP | 8.5.13 (CLI, `php -S` behind `socat` TLS; not PHP-FPM) |
| Database | Laravel: SQLite. WordPress: MariaDB 11.4.9 (bintar, unix socket only) |
| WordPress | 7.1.5 (the locked `johnpbloch/wordpress-core` in `wordpress/composer.lock`), default themes |
| Connector | 0.4.12 (from `git archive HEAD`, unsigned working copy; the update channel is not involved) |
| Plugins (sample) | classic-editor 1.7.0, akismet 5.7.2, contact-form-7 6.2.6, wordpress-seo 29.0, woocommerce 11.3.1, elementor 4.4.2, wpforms-lite 2.0.5.3, wordfence 9.2.0, updraftplus 1.26.16; every file verified against WordPress.org checksums at setup (0 mismatched, 0 unlisted) |
| Fixture switches | `SECURITY_REMEDIATION_ENABLED=true`, `SECURITY_REMEDIATION_ALLOW_DISABLE_PLUGIN=false` (true only inside row 4), `SECURITY_REMEDIATION_BACKUP_MAX_AGE=60`, `BACKUP_RESTORE_ENABLED=true`, `BACKUP_STORAGE=local`, `COMPATIBILITY_RESTORE_ISOLATION_PROVIDER_IDS=rehearsal-fixture-gate` |
| Access path | the real operator console: password + TOTP sign-in, CSRF, `can:operator.security.remediate`, `throttle:operator-remediate`, scoped route bindings; the real Connector polling the real job API over TLS |

Two fixture instances: instance 1 ran row 8 (scanner sample, remediation off) and row 6 (backup and restore);
instance 2 ran rows 0, 7, 1-5, 2-4 and row 9. Command: `scripts/security/remediation-rehearsal/all.sh`.

### How repair works (what the rehearsal shows)

`repair_core_file` and `repair_plugin_file` do **not** copy the file from the backup. The Connector downloads the
clean file for the installed version from WordPress.org (`core.svn.wordpress.org`, `plugins.svn.wordpress.org`),
checks it against the official checksums (core MD5 from `api.wordpress.org`, plugin SHA-256 from
`downloads.wordpress.org`), moves the current file to quarantine (reversible) and writes the clean copy. The verified
FULL backup is a **precondition** (the rollback point), not the repair source. Premium or custom plugins without
WordPress.org checksums cannot be repaired this way.

## Harness isolation (AppSec review of #562)

The first run let fixture processes inherit the operator's shell. Laravel's dotenv never overrides an existing
variable, so an exported `BACKUP_S3_*`, `BACKUP_SFTP_*`, `CACHE_STORE`, `REDIS_*`, `QUEUE_CONNECTION`, `MAIL_*`,
`STRIPE_*` or `AWS_*` could have sent fixture backups to a real target or made the per-row `cache:clear` flush a
non-fixture cache. Fixed in the harness only (no product code):

- Every fixture process (Laravel and WordPress servers, `artisan`, `s.sh`, `w.sh`, the WordPress install, MariaDB)
  starts through `env -i` plus an explicit allowlist (`fx` / `launch` in `lib.sh`; `HOME` and `TMPDIR` inside `$REHEARSAL_DIR`).
- `server.php` refuses to run unless backup storage is local inside the fixture (or deliberately unset, row 5j),
  cache is file/array/database, queue sync/database, mail array/log, sessions file/array/database and the database is SQLite.
- `selftest-env.sh` exports hostile values, builds the fixture and asserts nothing leaked and that the guard refuses
  `CACHE_STORE=redis`, `QUEUE_CONNECTION=redis`, `MAIL_MAILER=smtp`, `SESSION_DRIVER=redis` and `BACKUP_STORAGE=s3` (all pass).
- Also: `wp.php` refuses absolute, `..` and NUL paths; `teardown.sh --purge` only removes a directory the harness built.

After the fix the whole matrix was run again from scratch (`all.sh`): rows 1-5 and 7 75/75, row 6 9/13 (findings A and B,
unchanged), row 8 3/3, row 9 4/4. The committed logs are from that run. A first re-run showed one failure in row 5j because the new guard
rejected the deliberately blanked `BACKUP_STORAGE`; the guard now accepts "unset" but still refuses every real driver.

Review P3s not changed: `APP_ENV` / `CAREGRID_DEPLOYMENT_ENV` stay on the allowlist and reach `artisan`, so the fixture's `system:check` can reflect the operator's shell (set them explicitly in `artisan()` next time); the self-test's two leak checks need a positive control (`PATH=` set) to rule out vacuous passes; readiness still hides the `FINDING_NOT_CONFIRMED` / `REMEDIATION_IN_PROGRESS` audit reasons, `confirm=` is
only enforced at the HTTP layer, the "outside web root" check in `wp.php` does not resolve symlinks, `RestoreService` uses the same
ordering pattern as the fixed `RemediationService::refusal()`, and the earlier row 6 log (before the correction) is described in prose only.

## Product findings

### A. Live restore: post-restore health check runs while the site is in maintenance (not fixed, Owner/architecture decision)

The Connector's `RestoreHandler` runs the post-restore checks while its own durable `.maintenance` marker
(`$upgrading = 2147483647`) and the restore isolation gate are still active. `HealthChecker` loops back to the home
page and the REST API, and WordPress answers both with 503 "Briefly unavailable for scheduled maintenance".

- **Result:** health `critical`, so the restore job reports `RESTORED_CHECKS_FAILED` with
  `destructive_mutation_started=true` and the server starts compensating recovery.
- **Evidence (row 6.3):** the restore's own job ended `partial`, `failure_stage=post_restore_health`,
  `homepage:fail (HTTP 503)`, `rest_api:fail (HTTP 503)`, `destructive=true`. In the fixture, the fixture gate also
  answers 503 while it is held, but WordPress itself is in maintenance at that point: step 6.5 shows WordPress
  stopping with "Briefly unavailable for scheduled maintenance" for a CLI boot that never touches the gate, and a dev
  run with the fixture gate opened got the same 503 from WordPress. Any real isolation provider that closes public
  traffic would add the same effect.
- **What still passed:** the file and database checks (`files_present`, `database`, `wordpress_version`,
  `active_theme`). The database really was restored: the marker option and post made after the backup were gone.
- **Files:** files created after the backup are kept, as documented in BACKUP_ENGINE.md "Restore file semantics".
- **No production impact:** `BACKUP_RESTORE_ENABLED=false` in production.
- **Why it was not worked around:** the M15 host-provider ADR
  ([reports/m15-restore-isolation-host-provider-adr.md](../reports/m15-restore-isolation-host-provider-adr.md))
  allows direct-origin access during isolation only for "separately scoped authenticated control and health paths".
  A maintenance bypass for the health check would need that design, so it is surfaced here rather than patched.
- **Status:** R3 ("restore rehearsed, including post-restore health checks") cannot pass until this is decided.

### B. A failed live restore cannot recover automatically (not fixed, follows from A)

After `RESTORED_CHECKS_FAILED` with a destructive mutation, the server tries to queue a compensating recovery restore.
Across the runs two outcomes were seen, and neither recovers the site:

1. **Recovery queued but never fetched** (the committed evidence, [row6-restore.txt](evidence/remediation-rehearsal/row6-restore.txt)):
   the restore ended `recovery_queued` (audit `restore.failed RESTORED_CHECKS_FAILED`, `restore.recovery_requested`) after
   666 s for the safety backup plus the restore, and the recovery `RESTORE` job was still `queued` after 70 poll rounds.
   The Connector polls only from WP-Cron, and WordPress runs `wp_maintenance()` in `wp-settings.php` before any plugin
   loads. The Connector's own durable `.maintenance` (`$upgrading = 2147483647`) therefore stops every poll, so the
   Connector cannot fetch the recovery job it is waiting for. Step 6.5 shows this: a poll booted like WP-Cron ends in
   WordPress's maintenance page and the server jobs are unchanged. A *new* restore request at that point is refused
   (`RESTORE_ISOLATION_UNAVAILABLE`, snapshot 690 s old against a 300 s `COMPATIBILITY_OPERATION_TTL_SECONDS`).
2. **Recovery not queued** (an earlier evidence run whose log was replaced by the re-runs, so it is quoted, not committed):
   after a 324 s restore the result was `RECOVERY_QUEUE_FAILED` → `manual_recovery_required`. The cause was **not
   isolated**. The 300 s TTL was the working hypothesis, but the committed run queued a recovery after 666 s, and
   `RestoreService::beginCompensatingRecovery()` has no TTL check of its own, so run duration alone does not decide the outcome.
   Treat the cause of this branch as open.

Both outcomes fail closed: nothing runs on stale evidence and nothing is changed blindly. But the site stays in
maintenance (public 503) until someone acts on the host, and the automatic recovery path is unreachable
on a real host. The fix is a design decision, not a one-line change. Options include a recovery inside an authorized
restore that reuses that authorization instead of a fresh 300 s snapshot, and a Connector control path that runs
during its own maintenance (a scoped bypass for the Connector's poll, or a system cron / WP-CLI runner). It belongs
with A.

### C. Refusal order: stale compatibility evidence was reported before permission and switches (fixed)

`RemediationService::refusal()` asked `CapabilityReadiness` first. An operator without `security.remediate`, or a
request with the switch off, was therefore refused and audited as `COMPATIBILITY_UNKNOWN_OR_STALE` whenever the
snapshot was older than 300 s. The real reason (`NOT_AUTHORIZED`, `REMEDIATION_DISABLED`,
`DISABLE_PLUGIN_NOT_ALLOWED`) was hidden. Nothing unsafe ran, but the audit trail recorded the wrong reason.

- **Fix:** commit `8ebe681c` "Decide remediation permission and switches before compatibility readiness" decides
  permission and switches first.
- **Test:** `RemediationTest::test_permission_and_switches_are_decided_before_compatibility_readiness`. It fails
  without the fix and passes with it.

### Operational notes (not bugs)

- Every remediation request needs a site check (`compatibility-check`) younger than 300 s. Scans and backups take
  longer, so an operator must run the site check right before requesting a change. The console refuses with
  `COMPATIBILITY_UNKNOWN_OR_STALE` otherwise.
- While an incident for a critical finding is open, Unified Site Health keeps `security` and `overall` at `critical`
  even after the file is quarantined. This is by design: an incident is resolved by an operator with a functional
  check, which the fixture did not do. The harness therefore asserts on the `wordpress` dimension and the
  `SITE_HEALTH` job.
- The harness's read-only inspection commands (`w.sh snapshot|hash|status|quarantine|plugin`) register an
  `enable_maintenance_mode` filter before WordPress loads so they work during maintenance. The poll does not, on
  purpose (finding B).

## Not covered

- **Real hosting:** shared hosting, Apache/nginx, PHP-FPM, file ownership and permission models, `open_basedir`,
  disk quotas, slow storage. The fixture is `php -S` on loopback with one Unix user.
- **Production TLS:** the fixture uses a self-signed certificate on `localhost`; no real CA chain, SNI, CDN or WAF.
- **Real customer data:** no customer site, database or files were touched. The sample is a clean WordPress plus
  nine WordPress.org plugins and default themes, so R4 (a representative set of **real** sites) remains open.
- **PHP/MySQL combinations:** only PHP 8.5.13 with MariaDB 11.4.9. Not PHP 8.2-8.4, MySQL 5.7/8.x, other MariaDB
  versions or other WordPress versions.
- **Functional verification beyond health:** no checkout, form submission, login as a user or e-mail check. Each
  row ran the operator site check (inventory + `SITE_HEALTH`) and a fixture HTTP smoke (home, REST API, login page
  return 200). That is **health check only**, not a functional check.
- **Restore isolation on a real host:** the gate is a fixture provider (`rehearsal-fixture-gate`) that makes the PHP
  router answer 503. No real host isolation provider exists or was tested.
- **Web-server deny rules:** with the quarantine outside the web root, deny rules for `wp-config.php`, backups and
  quarantine paths on Apache/nginx were not tested.
- **Other paths:** the vulnerability feed (R5: not configured in the fixture); premium plugins without WordPress.org
  checksums; multisite; malware remediation of database content; e-mail notifications (suppressed in the fixture);
  the customer portal's view of remediations.
- **Owner prerequisites:** R1 (consent and named staging target), R5, R6 (operator procedure), R8 (customer terms).

## Decisions made (Owner, 2026-12-08)

- **Remediation is removed from the current rollout plan.** It returns only as a new, separate decision after R1 to R3
  and R5, R6, R8 are met. It is not marked done.
- **Findings A and B are decided as a design**, not patched in the Connector: [RESTORE_HEALTH_RECOVERY_DESIGN.md](RESTORE_HEALTH_RECOVERY_DESIGN.md).
  Implementation waits for the host provider (broker/HMR) from the M15 ADR.

## Decisions that remain with the Owner

1. **Production enablement stays a separate decision.** Nothing here enables remediation anywhere but the fixture.
2. **Finding A:** decide how the post-restore health check runs during isolation, either through the
   authenticated, scoped health path from the M15 ADR or by running it after maintenance ends, inside the lease.
   Live restore and R3 depend on it.
3. **Finding B:** how a failed restore recovers. Either a compensating recovery inside an authorized restore reuses
   that authorization rather than a fresh 300 s snapshot, or the Connector gets a control path (poll) that runs
   during its own maintenance. Today a failed live restore needs manual recovery on the host.
4. **R1:** a staging copy or a disposable real site, with written consent, for a second rehearsal on real hosting.
5. **R4:** the false-positive review across real sites. The fixture sample is only a first, clean-site data point.
6. **R5, R6, R8:** the vulnerability feed decision, the operator procedure and the customer terms.
