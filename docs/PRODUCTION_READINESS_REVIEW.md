# Production readiness review: controlled pilot to paying customers

Date: 2026-12-08. Base: `claude/ecstatic-wozniak-oemyuf` at `64e1bdd5`. **Repository-only review.** Nothing here was
observed on a host: no SSH, no production or staging access, no secrets read, nothing enabled or changed. A statement
about production runtime is only as current as the dated record it cites. Where the repository cannot show the state,
the item says so and names the check the Owner runs.

Status words: **ready** (implemented, tested, and where relevant host-proven with a dated record), **gap** (work or
evidence is missing), **owner decision** (needs a business or legal decision before engineering can finish).
Owner = the Owner (provider consoles, keys, legal, money). Claude = repository work and docs.

Sources: `CLAUDE.md`, [PROJECT_STATUS.md](PROJECT_STATUS.md), [PRODUCTION_PILOT.md](PRODUCTION_PILOT.md),
[DEPLOYMENT.md](DEPLOYMENT.md), [BACKUP_SCHEDULER.md](BACKUP_SCHEDULER.md), [OWNER_KEY_CUSTODY.md](OWNER_KEY_CUSTODY.md),
[PLATFORM_DISASTER_RECOVERY.md](PLATFORM_DISASTER_RECOVERY.md), [STRIPE_TEST_MODE.md](STRIPE_TEST_MODE.md),
[TRANSACTIONAL_EMAIL.md](TRANSACTIONAL_EMAIL.md), [SECURITY_INCIDENTS.md](SECURITY_INCIDENTS.md),
[RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md) (largely a historical snapshot: do not use its old "NOT READY" rows as
current state).

## Verdict

**Controlled pilot (one invited customer, Stripe test mode): GO, as it runs today.** **Paying customers: NO-GO.**
The blocking reasons are in the ranked list at the end; the largest are that Stripe live mode is deliberately not
reachable by configuration, no legal invoice provider is live, restore is unavailable to customers, and the scheduled
customer-backup path (the product's main promise) is off and not proven against the real storage provider.

## 1. Security switches and defaults

Defaults come from `.env.example`; the production values are not visible from the repository (check with
`php artisan system:check` on the host, or Owner → System).

| Item | Status | Evidence | Next step (owner) |
|---|---|---|---|
| `SECURITY_REMEDIATION_ENABLED` default false, strict parsing (`true`/`1`/`on`/`yes` only) | ready | `.env.example:373`, `App\Support\StrictBool`, `tests/Feature/SafetySwitchParsingTest.php`; quarantine undo honours the switch (PROJECT_STATUS 2026-12-06) | Keep false. Record value in each release acceptance (Claude) |
| `ADMIN_ACCESS_OPERATOR_FULL_ADMIN`, `BACKUP_RESTORE_ENABLED` default false, strict | ready | `.env.example:354,341`, same test | As above |
| Operator console on production opens only while all three are exactly false, MFA on, e-mail pin set | ready | `ProductionOperatorConsole`, `ProductionSafetySwitches`, `tests/Feature/ProductionOperatorConsoleTest.php` | none |
| Sensitive operator permissions (`backups.restore`, `security.remediate`, `admin_access.full`) refused on production | ready | `OperatorAccounts`, `User::hasOperatorPermission()`; PROJECT_STATUS 2026-12-06/07 | none |
| Production `.env` mistakes fail closed (unknown values, `CAREGRID_DEPLOYMENT_ENV` unset counts as production) | ready | `ProductionEnvironment`, `ProductionOwnerMutationsTest` | Owner: confirm `CAREGRID_DEPLOYMENT_ENV` handling on non-production hosts after the 2026-12-06 change |
| Release profile `production_owner` + pilot gate; everything else 404 | ready | [PRODUCTION_PILOT.md](PRODUCTION_PILOT.md), `ProductionPilotTest`, `ProductionOwnerProfileTest`, `MarketingOnlyReleaseGateTest` | none for pilot. Paying customers need a **new, reviewed release surface** (see blocker 1) (Claude + Owner GO) |
| Staff MFA, session lifetime and revocation (operator epoch) | ready | [STAFF_MFA.md](STAFF_MFA.md), `StaffMfaTest`; 60-minute hard operator session | Known P3s accepted for pilot (PROJECT_STATUS 2026-12-07): non-atomic sign-in-failed limiter, invitation token in `failed_jobs`. Fix before widening (Claude) |
| HTTP security headers, CSP mode | gap | `SecurityHeaders` middleware, `config('http.csp.mode')` (report-only or enforce) | Owner: confirm production runs `enforce`, not `report-only`; Claude: add a header assertion to the helper's acceptance matrix |
| `APP_DEBUG` / `APP_ENV` on production | gap (not visible) | `.env.example` ships `local`/`true`; `system:check` reports a local `APP_URL` as error | Owner: run `system:check` and attach the output to the go decision |
| Staff roles: one Owner, no second operator | owner decision | `PRODUCTION_OPERATOR_EMAILS` is a pin list; no production path creates an operator except the Owner flow | Owner: decide who else may hold operator access and when (bus factor) |

## 2. Tenant isolation coverage

| Item | Status | Evidence | Next step |
|---|---|---|---|
| Customer portal cross-customer denial (websites, subscriptions, backups, billing, activity) | ready | `tests/Feature/Account/AuthorizationTest.php`, `AuthorizationMatrixTest.php`, `Backups/AccountBackupsTest.php`, `Backups/CustomerBackupDownloadTest.php`, `Connector/AccountConnectorTest.php`, `Privacy/PrivacyExportTest.php` | none |
| Operator / owner scoping (permissions, website allowlist on production) | ready | `Operator/OperatorActionsTest.php`, `ProductionOperatorCompatibilityCheckTest.php`, `Owner/OwnerAccessTest.php`; every owner route requires exactly one ability (route test) | none |
| Security findings, incidents, remediation, admin access | ready | `Security/SecurityVisibilityAndPermissionsTest.php`, `Security/RemediationTest.php`, `AdminAccess/AdminAccessTest.php` | none |
| Connector API: a credential reaches only its own website | ready | `tests/Feature/Connector/*`, `SyntheticFixtures` | none |
| Scheduler/hook touches only listed websites | ready | `Backups/ScheduledBackupSchedulerTest.php` (cross-tenant allowlist) | none |
| **Real multi-customer evidence** | gap | The pilot has one customer. Every isolation test is synthetic (SQLite; MySQL in CI). No production run with two customers. | Claude: a short checklist script of read-only cross-tenant probes using two test customers, run on staging before the second paying customer. Owner: approve staging run |
| Test-file census is by name only | gap | No automated census that every new tenant-bearing route has a cross-tenant test (there is one for owner abilities and operator routes only) | Claude: route census test for `/account/*` like the operator one |

## 3. Secrets handling

| Item | Status | Evidence | Next step |
|---|---|---|---|
| No secret in logs, exports, mail (tests check) | ready | DEPLOYMENT "Logging and monitoring"; `Backups/BackupSecurityTest.php`; export exclusion tests in `Privacy/PrivacyExportTest.php` | none |
| Secret scanning in CI | ready | gitleaks with a narrow allowlist for the public key fingerprint (PR #548) | none |
| Storage credentials never sent to the Connector; Connector credential hashed server-side, encrypted on WordPress | ready | CLAUDE.md §14/§16, connector tests | none |
| `.env` mode 0640 `root:www-data` (production) | ready (Owner-reported / helper-checked) | [TRANSACTIONAL_EMAIL.md](TRANSACTIONAL_EMAIL.md), helper preflight | none |
| Offline copies of **APP_KEY**, platform backup key `k1`, customer SSE-C key, Connector signing key | **gap** | [OWNER_KEY_CUSTODY.md](OWNER_KEY_CUSTODY.md) is procedure and tooling only; the register of executed recovery tests is the Owner's own and not in the repository. PROJECT_STATUS (2026-12-07): "Not yet executed by the Owner". | **Owner:** execute the runbook (sections 4-6), pass at least the 6.A and 6.B tests, keep the register. Blocks a customer-data promise (losing `k1` or SSE-C makes backups unreadable; losing `APP_KEY` loses Owner-managed credentials) |
| SSE-C real-provider behaviour (Hetzner `HeadObject` checksums, canary write/read) | gap | Runbook 6.C caveat; DEPLOYMENT "no real Hetzner E2E has been performed" | Claude + Owner: do it with the pilot site's manual backup (BACKUP_SCHEDULER item 1) |
| Secret rotation drills (Stripe webhook secret, mail key, storage key, Wordfence feed key) | gap | Rotation steps are written (STRIPE_TEST_MODE, TRANSACTIONAL_EMAIL, PLATFORM_DISASTER_RECOVERY runbook 5); Wordfence key rotation listed open | Owner: rotate the Wordfence feed key (open since 2026-12-06); Claude: one-page rotation index |

## 4. Backup and restore (RPO / RTO evidence)

Owner-set maximums: **RPO 7 days, RTO 8 hours** (`DEC-2026-11-30-RECOVERY-002`). The 24 h / 4 h numbers in
PLATFORM_DISASTER_RECOVERY are design targets, not measurements.

| Item | Status | Evidence | Next step |
|---|---|---|---|
| Platform DB backup: encrypted, uploaded to Hetzner `wpcaregrid-platform-db`, verified by isolated import; scheduled slot produced a verified backup | ready | PROJECT_STATUS "Production scheduler, workers and platform backup are live (2026-12-05)"; `tests/Feature/Platform/*` | none |
| Isolated restore of the platform DB, measured against the 8 h RTO | gap | FIRST_LAUNCH_READINESS_INVENTORY: two matching isolated restores during bootstrap (`PRODUCTION_LAUNCH_ACCEPTANCE_ed4159dd.md`); no timed full recovery (DB + `.env`/`APP_KEY` + release + queue restart) is recorded. Restored-app boot from the scratch schema is explicitly untested (PLATFORM_DISASTER_RECOVERY drill record) | Owner + Claude: one timed full-VPS-loss drill on a disposable host, record in the drill acceptance format; first measured RPO/RTO |
| Freshness alert thresholds | **partly closed** (2026-12-09: one named value `platform_backup.max_verified_age_hours`, default 26, set 192 for a weekly cadence; [MONITORING_HEARTBEATS.md](MONITORING_HEARTBEATS.md)) | Before: `recoveryHealth()` marked the platform backup stale after a hard-coded 24 h even under the Owner's 7-day RPO. Now one value (default 26 h) drives `recoveryHealth()`, the `platform.backup` monitor, the Owner page and the heartbeat | Owner: set `PLATFORM_DB_BACKUP_MAX_AGE_HOURS=192` if the schedule is weekly |
| Customer backups: manual backups verified on the pilot site | ready (pilot) | PROJECT_STATUS 2026-12-06: backups 12-15 `verified`; failure 11 root-caused (nginx 413) | none |
| Customer backups: scheduler | gap | `BACKUP_SCHEDULER_ENABLED` default off; gate requires pilot + website UUID list; no customer e-mail on `exhausted`; real Hetzner E2E, dedicated bucket and credentials, SSE-C escrow, lifecycle rule all open ([BACKUP_SCHEDULER.md](BACKUP_SCHEDULER.md) items 1-10) | Owner: items 2, 3, 4, 5, 10; Claude: items 1, 6, 9 |
| Customer backup retention | gap | Deletion after the service ends is built, off by default (BACKUP_ENGINE.md). During a running subscription `backup:retention` is report-only with no deletion executor; storage grows without bound once scheduled | Owner decision: GFS counts and legal retention; Claude: reviewed executor |
| **Customer restore** | gap | `BACKUP_RESTORE_ENABLED=false`; no reviewed host-isolation provider; customer UI says restore is not available for this website yet (#536) | Owner decision: either sell no restore promise at launch or rehearse. Claude: staging restore rehearsal per [ISOLATED_STAGING_RESTORE_V2.md](ISOLATED_STAGING_RESTORE_V2.md); time it against the 8 h RTO |
| What is **untested** | gap | Live restore of a customer site; restore after a failed update; backup of a large (multi-GB) site on production; provider-side deletion/versioning; Object Lock; restored-app boot; multipart abort lifecycle | Track in PROJECT_STATUS; each needs its own Owner GO |
| Pre-update backup gate (`BACKUP_REQUIRED_FAILED`) | ready | CLAUDE.md §16, `Backups/*`, `PreUpdateBackups` | none |

## 5. Monitoring and alerting

| Item | Status | Evidence | Next step |
|---|---|---|---|
| In-app health: `system:check`, Owner → System, scheduler heartbeat, failed jobs | ready | DEPLOYMENT "Logging and monitoring"; `system:scheduler-heartbeat` | none |
| Monitoring engine with in-app and e-mail alert deliveries to owner/operators | ready (source, tested) | `App\Monitoring\MonitoringEngine`, `tests/Feature/Monitoring/*` (6 files, e.g. `MonitoringAlertDeliveryTest`) | Owner: confirm which rules are enabled on production and that alert e-mail reaches a monitored mailbox |
| **External** uptime check, error alerting, disk/queue alarm | **gap** | FIRST_LAUNCH_READINESS_INVENTORY: "uptime and disk monitoring not configured (M17-03)". `GET /up` exists but nothing in the repository polls it from outside. If the VPS or the scheduler dies, the in-app alerts die with it | Owner: external uptime monitor on `/up` and `/login` plus a push/SMS channel; Claude: document it and a dead-man heartbeat from the scheduler (heartbeat pings implemented 2026-12-09, off until the Owner sets URLs: [MONITORING_HEARTBEATS.md](MONITORING_HEARTBEATS.md)) |
| Backup failure notification | gap | `backup.failed` / `backup.schedule_exhausted` are activity rows and logs only | Claude: owner e-mail on `exhausted` and when no verified backup is younger than 2x cadence |
| Stripe webhook failures | gap | Monitoring evidence includes `failed_webhooks`; Stripe also e-mails the account owner on endpoint failures | Owner: confirm the Stripe account notification address is monitored |
| Log shipping / retention | gap | `LOG_CHANNEL=daily`; no off-host shipping documented | Owner decision: ship or rotate and cap; Claude: document |
| Log of Owner/operator actions | ready | `admin_audit_events`, operator sign-in events, per-operation activity rows | none |

## 6. E-mail and DMARC

| Item | Status | Evidence | Next step |
|---|---|---|---|
| Provider Resend over SMTP, domain verified, DKIM, return-path, test mail delivered | ready | [TRANSACTIONAL_EMAIL.md](TRANSACTIONAL_EMAIL.md) (live 2026-12-05) | none |
| **DMARC `p=none`** | gap | TRANSACTIONAL_EMAIL, PROJECT_STATUS 2026-12-06 open items | Owner: read aggregate reports for about two weeks of real pilot mail, then `p=quarantine`, later `p=reject`; also confirm SPF covers every sender (CLOUDFLARE_DNS.md manages DNS only on preview-and-confirm) |
| Mail content: activation, payment, failure | ready (English only) | `CustomerTransactionEmailLocalizationTest`; emails stay English until the language is stored at checkout | Owner decision: acceptable for Hungarian customers at launch? Claude: store locale at checkout |
| Failure paths: queued mail on a dead worker, bounce handling | gap | No bounce/complaint webhook handling in the repository | Claude: Resend event intake or a documented manual check; Owner: monitor the Resend dashboard |
| Quota and sending-key rotation | ready (documented) | TRANSACTIONAL_EMAIL "Rotate" | Owner: confirm plan limits cover launch volume |

## 7. Billing and the Stripe test to live switch

Today production runs the pilot in test mode: `ProductionPilot` requires `sk_test_`/`rk_test_`, `STRIPE_MODE=test`,
`STRIPE_ALLOW_LIVE_MODE=false`. A complete live set is accepted only with the separate switch
`PRODUCTION_PILOT_STRIPE_LIVE_APPROVED` ([STRIPE_LIVE_SWITCH.md](STRIPE_LIVE_SWITCH.md), code reviewed, default off); live is not enabled.
It remains the first blocker until the Owner's GO, the Stripe account, live prices and the invoice path exist.

| Item | Status | Evidence | Next step |
|---|---|---|---|
| Server-side price resolution, webhook-only activation, idempotency, out-of-order events | ready | `StripeSubscriptionConcurrencyTest`, `StripeSubscriptionReconciliationTest`, `StripeWebhookInboxTest`, `CheckoutTest`; [STRIPE_SUBSCRIPTION_STATE_MACHINE.md](STRIPE_SUBSCRIPTION_STATE_MACHINE.md) | none |
| Real test-mode purchase E2E, decline, replay, cancellation, coupons, offers | ready | STRIPE_TEST_MODE (2026-10-04, 2026-10-05); Playwright specs; not in CI | Repeat one run on the exact release before live (Claude) |
| Test-to-live switch: **procedure** | done: live since 2026-12-12; first real purchase and refund open | [STRIPE_LIVE_SWITCH.md](STRIPE_LIVE_SWITCH.md); new switch `PRODUCTION_PILOT_STRIPE_LIVE_APPROVED` (default off, `ProductionPilotTest`) | Owner: GO, Stripe account verification, bank, Radar, receipts, invoice path; Claude: rehearse on the exact release, then the live checklist |
| Currency scope | owner decision | `STRIPE_TEST_MODE.md` and `DEPLOYMENT.md` describe 48 Prices (HUF/EUR/USD/GBP); CLAUDE.md §22 says English offers only currencies with real prices, today HUF only; non-HU tax treatment is `undetermined` | Owner decision 2026-12-08: launch in all currencies (HUF, EUR, USD, GBP). Non-HU sales wait for the accountant's answers (place of supply, OSS/SME, FX): see STRIPE_LIVE_SWITCH.md |
| Invoicing | **gap** | `InvoiceProvider` abstraction with Számlázz.hu dry-run and a synthetic TEST E2E (PROJECT_STATUS 2026-10-08); no live provider, no invoice for coupon or offer sales; `docs/tax/` and TAX_ENGINE_FOUNDATION are foundation only; seller tax facts are not seeded | Owner decision: provider, account, seller identity and the AAM statement; Claude: live provider switch with the same gating discipline |
| Tax statement | owner decision | CLAUDE.md §5: Hungarian price is final, no VAT added under the AAM model; the platform does not calculate tax | Owner: written confirmation with the accountant before the first paid invoice |
| Dunning / failed payment behaviour | ready (test mode) | Failed-payment scenario in STRIPE_TEST_MODE; `past_due` pauses onboarding | Owner decision: grace period and when service stops (not specified in the repository) |
| Refunds, disputes | partial (visibility) | `charge.refunded`, `charge.dispute.created/closed` (twelve-event list) record an Owner-visible reconciliation marker, no automatic action: [BILLING_RECONCILIATION_MARKERS.md](BILLING_RECONCILIATION_MARKERS.md), `BillingReconciliationMarkersTest`. Production gate unchanged (list and actions closed there) | Owner: add the three events to the live endpoint; decide the process for acting on a marker and whether to open the list in production |

## 8. Legal and privacy pages, export routes

| Item | Status | Evidence | Next step |
|---|---|---|---|
| Public routes `/terms`, `/privacy`, `/cookie-policy`, `/dpa`, `/legal/history/{uuid}` resolve only approved, published, effective versions; acceptance is tracked per customer | ready (mechanism) | `routes/web.php:40-45`, `EnsureCurrentLegalAcceptance`, `Privacy/LegalDocumentWorkflowTest` | none |
| **Content** of terms, privacy notice, cookie notice, DPA, and whether approved versions exist in production | **gap / owner decision** | The repository holds the workflow, not reviewed legal text; the production state is not visible. CLAUDE.md §19/§32 claims need terms covering changes made during an incident (SECURITY_INCIDENTS prerequisite 7) | Owner: lawyer-reviewed Hungarian and English texts, published through Owner → Legal documents; Claude: add the "changes during an incident" and backup/restore limits wording as drafts for the lawyer |
| Imprint/company details, consumer vs business customers, withdrawal rules (B2C online purchase) | owner decision | Not in the repository | Owner with counsel |
| Customer privacy page (read-only, tenant-scoped history, legal documents, profile editor) | ready (pilot) | PRODUCTION_PILOT "Privacy page (2026-12-05)"; tests | none |
| **Export and rectification routes closed on production** | gap | `POST /account/privacy/export`, `/rectification`, signed download all 404 under the pilot gate. Prerequisites listed as unverified: retention policy rows (RET-05/06), queue consumer, shared cache locks, private storage, `APP_KEY`, expiry scheduler | Claude: a production-prerequisite verification checklist (read-only `system:check` rows). Owner: a manual written procedure for GDPR requests (access, rectification, erasure) until the routes open, with a deadline owner |
| Erasure / closure | gap | `AccountClosureOrchestrationTest`, `ErasureExecutionPlanTest` exist; all `M12_*` destructive and anonymization flags are off; retention periods for cancelled accounts, backups and audit are an unresolved legal decision | Owner decision (counsel): retention schedule; Claude: enable behind separate GOs |
| Cookie/analytics | ready | `MarketingAnalyticsPolicy`, `MarketingAnalyticsPolicyTest` | Owner: confirm no analytics is loaded without consent |

## 9. Connector update and signing

| Item | Status | Evidence | Next step |
|---|---|---|---|
| Ed25519 signed packages, size and hash binding, ZIP bounds, wrong key refused, kill switch fail-closed | ready | [CONNECTOR_UPDATES.md](CONNECTOR_UPDATES.md), `ConnectorUpdateKeysTest`, WordPress `ConnectorUpdaterTest` (22 tests / 429 assertions) | none |
| Public key pinned in `update-keys.json` (fp `4eed4592...37bd2`) | ready | PROJECT_STATUS 2026-12-07 | none |
| Local rehearsal on an isolated fixture: 88 assertions, 0 failures; found and fixed the cron `BUSY` blocker in 0.4.12 | ready | [CONNECTOR_UPDATE_REHEARSAL.md](CONNECTOR_UPDATE_REHEARSAL.md), `docs/evidence/connector-update-rehearsal/` | none |
| Not covered by the rehearsal | gap | Production TLS/nginx behaviour, PHP 8.4 with MySQL, real FTP-style hosts, long-running installs, UI pages | Claude: a second rehearsal on a second real (non-pilot) WordPress site before any customer site receives an automatic update |
| Rollout state | owner decision | **Live since 2026-12-08:** `CONNECTOR_UPDATE_ENABLED=true`, `CONNECTOR_UPDATE_ROLLOUT=all` on production (pilot site only, Connector 0.4.12 installed by hand) | Owner: before paying customers, rollout should be `staged` or an allowlist, not `all`; verify the current value with `system:check` |
| Signing key custody | gap | Key offline; recovery test not executed (section 3). Loss means no further updates, so every site needs a manual install | Owner: execute custody 6.A, keep a second encrypted copy |
| Version skew policy | ready, with a cost | A server with a newer `latest_version` makes older sites outdated and blocks mutating jobs (backups, updates) until installed | Owner/Claude: for each release, plan the pilot site's manual install with the deploy (already the practice) |
| Release procedure depends on the Owner's offline workstation | gap | Packaging is offline; helper-assisted packaging was only an idea | Claude: write a one-page release-day sequence with timing |

## 10. Deployment and rollback

| Item | Status | Evidence | Next step |
|---|---|---|---|
| Gated, SHA-pinned production release through the helper (stage, deploy, preflight) with migration and fence handling | ready | [PRODUCTION_RELEASE_CONTROLLER_V3.md](PRODUCTION_RELEASE_CONTROLLER_V3.md), helper 2.1.40, release `64e1bdd5` live | none |
| Known release friction | gap | HOLD `file_mode_invalid` on the first `deploy`: seen again 2026-12-22, caused by running the helper with `umask 077`; use `umask 022`. `collect39.py` needs free `/tmp`. Connector ZIP is not part of releases and is installed by hand | Claude: fix or document in the helper |
| Code rollback | ready | Documented in DEPLOYMENT "Rollback"; releases are SHA-pinned | none |
| **Database rollback** | gap | Production uses "a separately reviewed recovery procedure" (DEPLOYMENT rollback step 3); `down()` migrations destroy PROBONO rows, recovery offers, integration credentials. A pre-update dump is required and is not proven restorable in time | Claude: production rollback runbook written and rehearsed on the staging restore; Owner: approve |
| CI and exact-SHA acceptance | ready | PHP 8.5 server CI, MySQL 8.4, exact-head reviews (Owner-approved reviewer policy) | none |
| nginx facts persisted in automation | gap | `client_max_body_size 9m` set by hand on the production vhost; `system:nginx-upload-limit` exists; the result on production was not recorded | Owner: run it and record; Claude: persist the setting in deployment automation |
| Legacy FATAL supervisor programs, shared-vendor Laravel refresh | gap | PROJECT_STATUS 2026-12-06 open items | Owner: remove the legacy programs; Claude: vendor refresh release |
| Single production host, no standby | owner decision | DEPLOYMENT "One application server is assumed" | Owner: accept the stated 4 h RTO target as a hope, not a promise, in customer terms |

## 11. Incident runbook

| Item | Status | Evidence | Next step |
|---|---|---|---|
| Customer-site security incidents (open, investigate, contain, remediate, rescan, resolve) | ready (workflow) | [SECURITY_INCIDENTS.md](SECURITY_INCIDENTS.md), `Security/IncidentLifecycleTest.php` | Remediation itself is intentionally off |
| Platform disaster scenarios and runbooks 1-7 (rollback, DB recovery, VPS loss, storage outage, credential rotation, inconsistency, security incident) | ready (written), untested | [PLATFORM_DISASTER_RECOVERY.md](PLATFORM_DISASTER_RECOVERY.md) | Run one drill (see section 4) |
| Single operational incident runbook: who is paged, severities, customer communication, status page, post-incident record | **gap** | Content is spread over the files above; no severity table, contact tree or customer-notice template. No status page. A breach-notification procedure (GDPR 72 h) is not written | Claude: `docs/INCIDENT_RESPONSE.md` with severities, first-15-minutes checklist (fences, `system:check`, preserve evidence), and notice templates; Owner: decide the contact channel, and who the data-protection contact is |
| Emergency stops | ready | Safety switches, `wpcaregrid-production-jobs close`, pilot gate (removing an invitee closes their portal), `operator:user --disable`, connector kill switch | Claude: list them in one place in the new runbook |
| Support channel for paying customers | owner decision | Not defined in the repository beyond `hello@wpcaregrid.com` as sender | Owner: support address, hours and response targets that match the plan promises |

## 12. Capacity

| Item | Status | Evidence | Next step |
|---|---|---|---|
| Single VPS, PHP-FPM 8.4/8.5, MySQL 8.4 (MariaDB 11.4 for the connector matrix), database queue and cache, two workers | ready for the pilot | DEPLOYMENT "What runs"; pilot has one site | none |
| No load or soak numbers | **gap** | No benchmark in the repository: how many websites one worker pair serves with heartbeats (cron-driven) + compatibility refresh (every 20 min) + 5-minute scheduler + backups (4 MiB chunks via nginx/PHP-FPM) | Claude: synthetic load test on staging (N fake connectors polling and uploading) to size the first 25 / 100 sites; Owner: decide the paid-customer cap for launch |
| Database queue and cache as bottleneck | gap | `QUEUE_CONNECTION=database`, `CACHE_STORE=database`; atomic cache locks needed for scheduling | Claude: measure; decide on Redis only if the test shows contention (do not move before then) |
| Disk: backup staging, logs, privacy-export temp | gap | `BACKUP_STAGING_MIN_FREE_MB` warns at 20 GiB; no disk alert off-host (section 5); platform dump grows; customer objects grow unbounded until retention exists | Owner: provider disk alarm; Claude: size guidance in DEPLOYMENT |
| Bucket and provider limits | gap | Hetzner request/size limits and cost not modelled; retention absent | Owner: cost per GiB per plan estimate |
| WordPress side | ready (documented) | WP-Cron guidance, PHP memory note in DEPLOYMENT | Owner: system-cron onboarding text is still to be written |

## Ranked blockers: pilot to paying customers

Ordered by how long each takes to clear and what it stops. Items 1-4 stop any charge; 5-9 stop an honest promise.

| # | Blocker | Why it blocks | Owner action | Claude action |
|---|---|---|---|---|
| 1 | **Live Stripe not enabled; procedure written, Owner steps open** | The pilot gate accepts live only behind `PRODUCTION_PILOT_STRIPE_LIVE_APPROVED` (default off); no live account, prices, webhook or invoice path yet | Owner GO, Stripe account ready, decide HUF-only scope | Rehearse on test keys, then follow [STRIPE_LIVE_SWITCH.md](STRIPE_LIVE_SWITCH.md) |
| 2 | **No live legal invoice path** | A paid Hungarian subscription needs a compliant invoice; only a dry-run/synthetic provider exists | Choose provider, account, seller identity, AAM wording with the accountant | Live provider adapter with the same dry-run/guarded rollout |
| 3 | **Legal texts and GDPR handling** | Terms, privacy notice, DPA content unreviewed; export/rectification routes closed; erasure and retention undecided | Counsel-reviewed texts, written request-handling procedure, retention schedule | Wording drafts, production-prerequisite checks, then open the export route behind its own GO |
| 4 | **Key custody not executed** | Loss of `k1`, SSE-C or `APP_KEY` makes backups or credentials unrecoverable, which turns a customer promise into data loss | Run [OWNER_KEY_CUSTODY.md](OWNER_KEY_CUSTODY.md) to a passed recovery test; keep the register | Close the three low open items in the custody runbook (`sse-c-raw` cleanup on a failed write, `platform-artifact` path guard, unanchored custody names in `.gitignore`) |
| 5 | **Customer backup path unproven at scale and unscheduled** | The core promise (weekly/daily/monthly verified backups) runs only manually on one site; no real SSE-C/Hetzner E2E, no dedicated bucket and credentials, no retention, no failure e-mail | Dedicated bucket/credentials, lifecycle rule, cost decision | E2E on the pilot, retention executor, failure notification, then the scheduler for the pilot, then widen |
| 6 | **No external monitoring or alert channel** | If the host dies no one is told; DMARC still `p=none` | Uptime monitor with a push channel, DMARC tightening, Resend/Stripe notification addresses | Dead-man heartbeat, backup-age alert, bounce handling |
| 7 | **Restore unavailable and RTO unmeasured** | A "recovery" product with no recovery, and no timed drill for the platform itself | Decide the launch wording (no restore promise) and approve the drill | Staging restore rehearsal, timed full-VPS drill, production rollback runbook |
| 8 | **Incident response and support** (written, unrehearsed; Owner decisions open) | Breach notification, severities, status communication, support hours | Contact channel, DPO/contact person, support hours, deputy, breach procedure with counsel | Done (docs only): [INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md) and [SUPPORT_PROCESS.md](SUPPORT_PROCESS.md). Still open: the Owner decisions they mark, external monitoring, a drill |
| 9 | **Capacity unknown** | No load evidence; DB queue/cache untested beyond one site | Launch cap per week | Staging load test, size guidance |
| 10 | **Automatic Connector updates at `rollout=all` without a second-site rehearsal** | A bad signed release reaches every customer site at once | Use staged/allowlist rollout; custody test | Second rehearsal on a non-pilot WordPress site |

Not blockers but must be resolved at the same time: hardening P3s from the operator console review (section 1);
CSP enforce confirmation; the stale-flag mismatch between platform backup health (24 h) and the Owner RPO (7 days);
the `RELEASE_CHECKLIST.md` historical rows (replace with this review's tables once accepted).

**Commercial wording to check before launch (CLAUDE.md §32):** the Secure plan promises "malware handling" and "priority
support". With remediation off and no support process, public copy must say what is delivered (scan, finding,
operator-assisted handling) and must not say malware is removed automatically or that restore is available.

## Remediation rehearsal: prerequisites (plan only)

**This is a plan.** `SECURITY_REMEDIATION_ENABLED` stays `false` everywhere: production, staging and every fixture
until a separate, explicit Owner GO. The console-opening rules also require it false (`ProductionSafetySwitches`).
Nothing in this review enables, schedules or runs a remediation. A rehearsal may only happen on an isolated
fixture or a staging copy, never on a production customer site, and the enabling of a switch in that environment is
its own approval.

From [SECURITY_INCIDENTS.md](SECURITY_INCIDENTS.md) "Before remediation is enabled in production", made concrete:

| # | Prerequisite | Status today | Who |
|---|---|---|---|
| R1 | Written site-owner consent and a named target: a staging copy or a disposable WordPress site, exact version, exact Connector (currently 0.4.12; the text says 0.4.0, refresh it) | gap | Owner |
| R2 | Verified **FULL** backup no older than 60 minutes (`SECURITY_REMEDIATION_BACKUP_MAX_AGE`) restorable on that target | gap: customer restore is unavailable. Fixture (2026-12-08, [REMEDIATION_REHEARSAL.md](REMEDIATION_REHEARSAL.md)): verified FULL backup and its restore rehearsed; the restore fails its own post-restore health check (finding A) | Owner + Claude |
| R3 | Restore of the pre-remediation backup rehearsed on staging **first**, including post-restore health checks (section 4) | gap. Fixture: **fails**: post-restore health runs inside the Connector's own maintenance (finding A); compensating recovery cannot run (finding B). Design decided: [RESTORE_HEALTH_RECOVERY_DESIGN.md](RESTORE_HEALTH_RECOVERY_DESIGN.md); implementation waits for the host provider. Remediation is removed from the rollout plan (Owner, 2026-12-08) | Claude |
| R4 | Rule review: scanner run across a representative set of real sites with remediation off, every medium/high finding reviewed, false positives fixed (the pilot's `ip-geo-api` and image-tag noise cases are the starting examples) | gap (one site only). Fixture: clean WordPress 7.1.5 + 9 WordPress.org plugins, 0 medium/high findings; real sites still open | Claude + Owner |
| R5 | Vulnerability feed decision (licensed Wordfence feed active, key rotated) or "not included" wording | gap | Owner |
| R6 | Operator procedure: who may hold `security.remediate`, when the customer is called, when customer-confirmed full admin is used. Permission stays refused on production by code until a separate change | gap | Owner decision |
| R7 | `WP_CAREGRID_QUARANTINE_DIR` outside the web root where the host allows it; quarantine storage monitored | gap. Fixture: outside the web root, dir 0700, files 0600, undo restores the hash; real host and monitoring open | Owner + Claude |
| R8 | Customer terms cover changes made to the site during an incident (section 8) | gap | Owner with counsel |
| R9 | Matrix to run, one finding at a time: quarantine, undo, core repair, plugin repair, deactivation (only with `SECURITY_REMEDIATION_ALLOW_DISABLE_PLUGIN` on the fixture), refused paths (stale backup, changed file hash `FILE_CHANGED`, double request) | done on the local fixture (75/75 checks); real hosting not covered | Claude |
| R10 | Evidence: audit rows (`security.remediation_requested` through `quarantine_restored`), rescan, health check, functional check recorded by a named person | fixture: audit rows, rescans and health checks recorded; **no functional check** (health check only) | Claude + Owner |
| R11 | Exit: switch back to `false`, config rebuilt, `system:check` shows it, record in PROJECT_STATUS; production enablement remains a separate decision after review | done on the fixture (`system:check` safety On → OK); production was never switched on | Claude |

## Next documents Claude can write without production access

1. `docs/STRIPE_LIVE_SWITCH.md` (blocker 1) and the guarded code change.
2. ~~`docs/INCIDENT_RESPONSE.md` (blocker 8)~~ written, with [SUPPORT_PROCESS.md](SUPPORT_PROCESS.md); Owner decisions remain.
3. Cross-tenant probe script and `/account/*` route census (section 2).
4. Production rollback runbook and a staging restore drill report (blocker 7).
5. Load test harness and capacity note (blocker 9).
