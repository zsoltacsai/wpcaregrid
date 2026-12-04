# First-launch readiness inventory (2026-12-04)

Scope: work package 1–3 of the post-marketing launch order (inventory, production application profile,
owner/operator access). Source of this inventory is the repository at `5ede15f4` (base
`claude/ecstatic-wozniak-oemyuf`), its tests, and the existing evidence documents. Nothing here is a host
observation: a statement about production runtime is only made where an acceptance record
(`PRODUCTION_LAUNCH_ACCEPTANCE_ed4159dd.md`) exists. "Tested" means a source test exists and passes in CI, not
that the feature was exercised on production.

Production today: exact application `ed4159dd`, profile `marketing_only` / `enforced`, public marketing only.
Workers stopped, scheduler masked, live Stripe, remediation, restore, operator full-admin and platform updates
disabled.

## Evidence classes

| Class | Meaning |
| --- | --- |
| Source | Implemented in the repository |
| Tested | Automated tests exist (counts are test methods in the matching test directory) |
| Host-proven | Exercised on a real host/provider with a dated record |
| Open | Missing, unverified or blocked |

## Inventory by area

| Area | Source | Tested | Host-proven | Open / gap |
| --- | --- | --- | --- | --- |
| **Owner console** (`routes/owner.php`, 136 routes: dashboard, customers, websites, operators and permissions, pricing, coupons, PROBONO, recovery offers, content/CMS, legal documents, SEO, Stripe catalogue, invoice intents, privacy, platform backups/updates, monitoring, Cloudflare DNS, AI providers, integration credentials) | Yes, own guard and login | `tests/Feature/Owner` ≈ 298 methods; every route requires owner role plus a named ability | Staging-next admin QA only; **not** on production | On production only dashboard and authentication open (`production_owner`). All business mutations closed by design |
| **Owner authentication on production** (activation, login/logout, password reset, session rotation, pinned owner e-mail) | Yes (`ProductionOwnerProfile`, `ProductionOwnerAuthenticationTest`) | 127 tests pass in the focused auth/authorisation set (owner, operator, matrix, profile) | No: the `production_owner` profile is **not deployed** (production runs `ed4159dd` marketing-only) | Successor release and confined `owner:user --link-only` provisioning (PR #504 line); real owner account not created; **MFA implemented in source (PR #505, docs/STAFF_MFA.md), not deployed** |
| **Operator console** (`routes/operator.php`, 33 routes: websites, activity, backups, updates, security, admin access, licenses) | Yes, own guard, per-permission routes | `tests/Feature/Operator` ≈ 79 methods; permission revocation and disable observed on the next request | Staging admin QA read pages only | Closed on production. Support coverage, escalation owner and runbook not evidenced |
| **Customer portal** (`routes/web.php` account area, 78 route declarations incl. public pages; websites, subscription, billing snapshot, payment method portal, backups browse) | Yes | `tests/Feature/Account` ≈ 69, `Privacy` ≈ 74 | Not on production | Closed on production. Hungarian customer e-mail NOT READY (`RELEASE_CHECKLIST.md`); legal acceptances flow untested end-to-end |
| **WordPress connector** (plugin 0.4.2, `routes/api.php` 13 routes: pairing, heartbeat, poll, results) | Yes | `tests/Feature/Connector` ≈ 57, `Compatibility` ≈ 24, plugin CI matrix PHP 8.2–8.4 × WP 6.8/7.1 × MySQL/MariaDB | Local E2E and synthetic fixture only | Pairing over HTTPS on a real host NOT READY; no consented site; `connector_api` closed on production |
| **Billing and payment** (checkout, Stripe webhooks, subscription state machine, coupons, recovery offers, Számlázz.hu intents) | Yes | Stripe, subscription, invoice, tax tests (31 test files in `tests/Feature`) | Stripe **test mode** historical evidence (`STRIPE_TEST_MODE.md`) | Live mode NOT READY; 48 test prices `pricing:verify-stripe` PENDING; invoices for offers/coupons NOT READY; webhooks closed on production |
| **Backup engine and restore** (verified-backup states, S3/SFTP, restore, platform backups) | Yes | `tests/Feature/Backups` ≈ 139, `Platform` ≈ 137 | Isolated database restores proven during the production bootstrap (two matching restores, `PRODUCTION_LAUNCH_ACCEPTANCE_ed4159dd.md`) | No daily DB backup/retention/periodic restore proof on production (post-production M17-04/M15-04); customer Backup & Restore is milestone M15 |
| **Security / malware engine, admin access, site health** | Yes | `tests/Feature/Security` ≈ 110, `AdminAccess` ≈ 22 | Synthetic fixtures only | Remediation and full admin intentionally off; rule set not reviewed on real sites |
| **Monitoring, notifications, privacy** | Yes | `Monitoring` ≈ 24; no dedicated notification test directory | Not on production | Production mail delivery, error alerting, uptime and disk monitoring not configured (M17-03); Mailpit proves templates only |
| **Release gate and fencing** (`MarketingOnlyReleaseGate`, staging/production profiles, worker and scheduler policy) | Yes | `MarketingOnlyReleaseGateTest`, `ProductionOwnerProfileTest`, `StagingScheduler*`, deployment tests (≈ 55) | Marketing launch acceptance (404 on origin IP, `/login`, arbitrary PHP) | Worker/scheduler start procedure and confinement update for queue workers not done |

## Proposed first live function list

Open in this order, each behind its own release surface (see work package 2):

1. **Owner authentication and dashboard** (read only) — pinned owner, no customer association.
2. Owner read pages that need no outbound call (customers, websites, operators lists) after the dashboard
   acceptance — optional, separate decision.
3. Operator console for named operators — only after owner access is accepted and MFA exists.
4. Everything with an external effect (mail, connector, Stripe, backups, updates) stays closed until its own
   acceptance (work packages 4–9).

## Findings that change the plan

1. **MFA was missing; it is now implemented in source** (mandatory TOTP with recovery codes for owner and operator,
   `docs/STAFF_MFA.md`, PR #505) but not deployed: it needs a migration-bearing release. Until it is deployed, a
   password-only owner login on the public origin must not be opened.
2. **The `production_owner` profile is a single fixed surface** (owner dashboard plus auth paths, hard-coded in
   `ProductionOwnerProfile::allowsRequest`). The requested "separately enableable surfaces" need a surface
   registry; today adding a surface means editing that method.
3. **Mail delivery on production is unverified.** The first owner invitation is captured privately and not mailed;
   password reset for the pinned owner sends mail, so reset is only dependable once a provider is configured.
4. Test evidence for tenant separation is strong at source level (`AuthorizationMatrixTest`: every area turns
   away other roles and anonymous visitors; a login on one area does not carry over to another). It has not been
   shown against a real database on the production profile.

## Verification run for this inventory

`php vendor/bin/phpunit` on the owner, operator, authorisation-matrix and production-profile tests, SQLite
in memory: 127 tests, 2898 assertions, all passed. Run on this branch only; it does not replace the full CI.
