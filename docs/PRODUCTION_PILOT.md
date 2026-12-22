# Production pilot surface

The production site runs the `production_owner` release profile: only the Owner area is open, the public marketing pages
are served, everything else is a 404. For the controlled pilot (one invited customer, Stripe **test mode**) the same
profile can open a fixed, method-exact set of paths. It is not a profile of its own, so every identity, host, header and
database check of `ProductionOwnerProfile` still runs first (`App\Release\ProductionPilot`).

## Switches (production `.env`)

| Variable | Meaning |
|---|---|
| `PRODUCTION_PILOT_ENABLED=true` | master switch; inert unless `production_owner` is eligible |
| `PRODUCTION_PILOT_ALLOWED_EMAILS=a@x.tld,b@y.tld` | invited billing e-mails; a checkout can only be started with one of them |
| `STRIPE_*` | sandbox keys (`sk_test_`/`rk_test_`, `pk_test_`), `STRIPE_MODE=test`, `STRIPE_ALLOW_LIVE_MODE=false`, webhook secret set |
| `PRODUCTION_PILOT_STRIPE_LIVE_APPROVED=true` | off by default. Only with it does the gate accept a complete live set (`sk_live_`, `pk_live_`, `STRIPE_MODE=live`, `STRIPE_ALLOW_LIVE_MODE=true`, webhook secret); see [STRIPE_LIVE_SWITCH.md](STRIPE_LIVE_SWITCH.md) |

The sale to everyone, the open portal and foreign sales have their own default-off switches: [PUBLIC_PURCHASE.md](PUBLIC_PURCHASE.md).

Any unmet condition, or a mixed test/live set, closes the whole pilot surface again (404). Going live with Stripe is a separate
Owner decision with its own switch and checklist; the invited-e-mail restriction stays in force in live mode.

## What opens

GET `/login`, `/checkout?product=…` (the bare `/checkout` stays 404), `/checkout/success`, `/checkout/cancel/{id}`,
`/account/activate/{token}`, and an explicit list of customer-area pages: `/account`, `/account/websites` (+ `new`,
`options`, `{id}`, `{id}/backups`), `/account/connector/download`, `/account/subscription`, `/account/subscriptions/{id}`,
`/account/billing`, `/account/profile`, `/account/legal-documents`, `/account/privacy` (read-only). POST: `/login`, `/logout`, `/checkout`,
`/checkout/promotion-preview`, `/account/activate`, `/stripe/webhook`, `/account/websites` and
`/account/websites/{id}/{compatibility-check|pairing-code|disconnect|backups|admin-access}` (+ admin-access revoke),
`/account/legal-documents/{id}/accept`; PUT `/account/profile`; the Connector API with its exact methods, including the signed self-update pair `GET /api/v1/connector/release` (the offer, behind connector authentication) and `GET /api/v1/connector/release/{connector-uuid}/{website-uuid}` (the five-minute signed package download). Without these two a production site answered 404 to the offer and could never update itself automatically (found 2026-12-14 on the pilot, which had been waiting for 0.4.16).

Deliberately closed: recovery offers, VAT verification (it calls the live EU VIES service), privacy mutations and export downloads, website
purchase/assign, subscription changes and the payment-method portal, restore, full-admin access, backup download
grants. Routes keep their own guards, roles and CSRF. `/register`, the bare `/api`, `/operator` (unless the separate, default-off
operator console gate opens it: [PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md)), `/staff/activate/…`
and every other path stay 404. Forwarded headers, a foreign host or plain HTTP still produce 404. Method overrides remain rejected globally,
with one exact pilot-only exception: the shipped profile form sends real POST with `_method=PUT` to exactly
`/account/profile`. This exception requires all pilot prerequisites; the route still checks authentication,
customer identity, invitation membership and CSRF before updating. POST → PATCH/DELETE, other paths (including
Connector uploads), and the same override with the pilot disabled remain 404. The other pilot-allowlisted
customer forms use real POST; no other PUT/PATCH/DELETE form override needs an exception.

## Invitation

`EnsureInvitedPilotCustomer` is on the checkout store/preview routes and on the whole customer area. The identity it
checks is the effective one: a signed-in customer's own login e-mail (a posted e-mail is ignored), otherwise the
posted e-mail. Removing an address from `PRODUCTION_PILOT_ALLOWED_EMAILS` stops that customer's portal and purchases
(unless the portal or the sale is open to everyone, [PUBLIC_PURCHASE.md](PUBLIC_PURCHASE.md)).
It is a no-op whenever the pilot is off. The Stripe webhook is signature- and livemode-checked and creates customers
only from checkout sessions this application started.

## Release helper

Anonymous GET `/login` now answers 200 and `/account` 302 while the pilot is on. Helper 2.1.39 expects exactly that
(and 404 on every other denied route) only when the shared `.env` pins `MARKETING_RELEASE_PROFILE=production_owner`
and exactly one `PRODUCTION_PILOT_ENABLED=true`; otherwise the strict table applies.


## Privacy page (2026-12-05)

Only exact GET/HEAD `/account/privacy` is newly allowed (`~^/account/privacy$~D`); HEAD follows
the pilot's existing GET semantics. No identifier-bearing privacy route is opened.
Authentication, verified active customer, invitation, release identity/host/database checks still apply.

The pilot page shows tenant-scoped history, a link to the already-open legal documents page, and a link
to the existing profile editor. English/Hungarian text explicitly says export requests/downloads are
unavailable and staff-review requests cannot be processed through this portal. No password form, export,
renewal or signed download link is rendered, even for an existing available artifact. It does not claim
automatic deletion or a fixed link lifetime. Ordinary non-pilot privacy UI remains available as before.

Closed: POST `/account/privacy/export`, POST `/account/privacy/rectification`,
POST `/account/privacy/exports/{artifact}/link`, GET/HEAD
`/account/privacy/exports/{artifact}/download`, and every other privacy path/method.
Owner privacy operations and the operator console gain no routes. Existing owner authentication and
explicitly configured read surfaces are separate from this pilot allowlist and are unchanged.

### Dependency analysis and a future export opening

Production was not accessed or reconfigured for this change. The following prerequisites are **unverified**,
not asserted missing. The page-only opening requires no new key, worker, disk, flag or policy activation;
it uses the existing privacy tables from the M12 migrations. Export routes remain closed until the complete
production path can be verified:

- `PrivacyExportPolicy` requires enabled, activated, effective, owner-approved `report_only` RET-05
  (integer hours, 1–720) and RET-06 (integer days, 1–365). The Wave 4 migration seeds 24 hours/7 days;
  database values remain authoritative, so seed defaults alone are not production evidence.
- `GeneratePrivacyExport` uses the default queue connection/queue, dispatches after commit, and needs
  an active consumer (unless the configured connection is synchronous). It uses cache locks for uniqueness
  and overlapping generation; verify a shared lock-capable cache, worker permissions, timeout/retry settings
  suitable for its 300-second timeout, and that workers are not disabled.
- PHP ZipArchive, writable private `storage/app/private/privacy-export-tmp` (directory 0700,
  temporary files 0600), and the explicitly named `local` disk rooted at `storage/app/private` are required.
  Encrypted artifacts go to `privacy-exports/{uuid}.enc`. Web and worker processes must see the same
  private storage; confinement/ACLs must permit create/read/delete. Never expose this root through the web.
- A valid, stable Laravel `APP_KEY` and matching encryption configuration across web/worker processes
  encrypt/decrypt packages with `Crypt`. There is no separate export key. Customer tax identifier
  encryption also uses application encryption; no credentials or key values belong in evidence.
- Signed downloads use Laravel temporary signed routes, canonical HTTPS `APP_URL`, the application
  signing key and consistent clocks. Authentication and customer ownership remain mandatory even with
  a valid signature. Artifacts bind by UUID and fixed storage path, checksum and both expiry timestamps.
- `privacy:exports-expire --limit=100` is scheduled every 15 minutes. Verify the production scheduler,
  shared scheduler locks and deletion permissions before making any cleanup promise. Failed generation
  or cleanup can require Owner review, which is unavailable through the pilot.
- The platform backup snapshot lock `privacy-tombstone-journal-snapshot` serializes snapshots with
  access restriction, restoration, replay and export revocation. Customer export request/generation/download
  do not acquire that lock; revocation needs the independent tombstone journal and shared cache lock.
  Do not disable/bypass the lock or open staff operations to make exports work.

Rectification itself does **not** inherently require staff: password confirmation creates a verified case,
redirects to `account.profile?privacy_request={uuid}`, and an actual profile change completes that case.
No changes leave it open; historical invoice identities are preserved. For this minimal pilot opening,
the existing profile editor already supplies the useful correction path without creating new cases;
the rectification POST remains closed. Requests beyond editable fields still need a separate operational
handling decision. Legal documents read published versions/acceptance history; they do not depend on export
storage or workers and were already allowed. No legal rights/fulfilment promises are added here.

All `M12_*` destructive/anonymization/provider/backup/bulk/synthetic execution flags remain off,
and `SECURITY_REMEDIATION_ENABLED=false`. Export generation itself does not require enabling them.

### Verification boundary

Feature tests submit a real password-confirmed HTTP export request, assert the queued job, run that job's
real handler against Laravel's fake local disk, decrypt and inspect the ZIP, and fetch the signed HTTP
download. They check unsigned/tampered/expired URLs, cross-customer denial, no extra download count,
renewal, excluded tax/password/application-key/foreign-customer values, and missing-policy fail-closed
behavior. This is application E2E with SQLite, fake queue/storage and explicit handler execution, not
evidence of a running production worker or production filesystem permissions.
