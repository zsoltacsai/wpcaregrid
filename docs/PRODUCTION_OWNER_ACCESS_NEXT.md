# First production owner access

Preparation only. Production remains on the deployed `ed4159dd` marketing-only release until a reviewed successor is deployed.

## Readiness and scope

| Surface | Current evidence | First activation |
| --- | --- | --- |
| Marketing | Live production acceptance completed | Keep public |
| Owner authentication | Separate guard, verified owner role, one pinned email, session rotation, throttling and CSRF | Enable with production identity gate |
| Owner dashboard | Local stored metrics; navigation restricted | Read only |
| Owner business mutations | Existing routes require permissions | Remain closed (since PR 3 only operator management can be opened by name, `PRODUCTION_OWNER_MUTATIONS=operators_manage`; see PRODUCTION_OPERATOR_CONSOLE.md). Update 2026-12-10: the mutation names are listed in `ProductionOwnerMutations::MUTATIONS`; `integrations_manage` lets through `wordfence_feed` and the three Stripe credential ids only, from the release that carries PR #602 (after the vendor generations, together with #593; no environment change) |
| Operator and customer access | Existing independent guards and activation flows | Remain closed |
| Connector, billing, backup operations | Separate operational acceptance needed | Remain closed |
| Workers and scheduler | Production workers stopped, scheduler masked | Keep fenced |
| MFA | Implemented in source (docs/STAFF_MFA.md), not deployed | Mandatory TOTP; no IP restriction by Owner decision |
| Email delivery | Production delivery not verified | Initial invitation captured privately, no queued mail |

## Release configuration

Use `MARKETING_RELEASE_PROFILE=production_owner`, enforced mode and explicit
`PRODUCTION_OWNER_ACCESS_ENABLED=true`. Supply the designated owner email privately
through `PRODUCTION_OWNER_EMAIL`, and the measured production database UUID digest
through `PRODUCTION_OWNER_DB_UUID_SHA256`. Never commit the actual email, token or
credentials. There is no source-IP setting or allowlist.

The gate requires the exact HTTPS production host, production environment, database
identity and secure database-backed session cookies. Only the owner dashboard and
authentication endpoints open. Activation and reset links carry their one-time token
in a URL fragment; browser code removes the fragment before mounting analytics and
submits it in the POST body. Legacy token-path endpoints stay closed in this profile.

## Remaining deployment steps

1. Complete exact-source CI and independent release reviews; deploy the reviewed
   successor through the confined deployment path with restore and rollback proof.
2. Add a reviewed confined provisioning operation for `owner:user --link-only`.
   The installed helper command catalogue does not currently authorize that command;
   do not bypass it with arbitrary root PHP or direct SQL account creation.
3. Capture the invitation into a root-only file without logging its output. Provision
   only the privately designated email, without a customer association. The account
   starts unverified and the existing single-use activation sets its password.
4. Verify activation, token replay refusal, login/logout, session rotation, reset,
   wrong-role denial and dashboard access. Keep business mutations and background
   consumers fenced. Confirm marketing remains public and origin restrictions hold.
5. Publish the acceptance receipt only after actual runtime checks. A source test PASS
   does not establish a live owner account or email delivery.

Rollback must restore the reviewed marketing-only configuration and its policy pins;
retain deployment journals and account audit evidence. Never reset journals to retry.

## Owner surfaces (separately switchable)

`PRODUCTION_OWNER_SURFACES` (comma separated, `App\Release\ProductionOwnerSurfaces`) names the owner read surfaces the
`production_owner` profile opens. Sign-in, MFA, logout and password-reset paths are always part of the profile and
are not surfaces.

| Name | Opens (GET/HEAD only) |
| --- | --- |
| `dashboard` | `/owner` (default when the variable is absent) |
| `customers_read` | `/owner/customers`, `/owner/customers/{uuid}`, `/owner/withdrawals` |
| `websites_read` | `/owner/websites`, `/owner/websites/{uuid}` |
| `operators_read` | `/owner/operators`, `/owner/operators/{id}` |
| `pricing_read` | `/owner/pricing`, `/owner/pricing/prices/{price key}`, `/owner/pricing/stripe-catalogue`, `/owner/pricing/stripe-catalogue/{ulid}` |
| `coupons_read` | `/owner/coupons`, `/owner/coupons/create`, `/owner/coupons/{code}` |
| `offers_read` | `/owner/offers`, `/owner/offers/create`, `/owner/offers/{uuid}` |
| `billing_read` | `/owner/billing/invoice-intents`, `/owner/billing/invoice-intents/{id}`, `/owner/billing/markers`, `/owner/billing/invoice-data`, `/owner/billing/eu-sales`, `/owner/billing/revenue-watch` |
| `content_read` | `/owner/content`, `/owner/content/{section}/{locale}`, `/owner/preview/{locale}` (signed draft preview) |
| `seo_read` | `/owner/seo`, `/owner/seo/{section}/{locale}` |
| `system_read` | `/owner/system` |
| `monitoring_read` | `/owner/monitoring` |
| `platform_updates_read` | `/owner/system/platform-updates`, `/owner/system/platform-updates/advisories/{id}` |
| `privacy_read` | `/owner/privacy-requests`, `/owner/privacy-requests/closure`, `/owner/privacy-requests/{uuid}`, `/owner/privacy-requests/{uuid}/execution-plans/{id}`, `/owner/settings/privacy-retention` |
| `legal_read` | `/owner/legal-documents`, `/owner/legal-documents/{id}/edit` |
| `settings_read` | `/owner/settings`, `/owner/settings/{general\|localization\|pricing\|mail\|backups\|billing_tax\|system}` |
| `integrations_read` | `/owner/integrations` (shows whether a key is set, never the key) |

`operators_read` accepts leading zeros in the id (`/owner/operators/007`); it binds the same operator and is left as is.

The new names (everything after `operators_read`) were added on 2026-12-09 so the whole Owner Admin can be read on
production. They are **closed until named**: the variable's default is still `dashboard`, so releasing the code changes
nothing. The owner sidebar shows a link only when its surface is named (same allowlist, no second route list).

**No surface by design (a plain GET calls a third party):** `/owner/infrastructure/platform-backups` (looks up the newest
backup object in S3), `/owner/dns/cloudflare/**` (Cloudflare API), `/owner/billing/m11-lifecycle-validation` and
`/owner/billing/synthetic-szamlazz-test` (provider test tooling), and outside the menu `/owner/backup-policies`,
`/owner/vat-verifications`, `/owner/websites/{uuid}/connector-package`. Writes: see "Owner Admin write names" in
[PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md), including the list that needs a separate decision.

Rules: an unknown or misspelled name opens nothing; an empty value opens only the sign-in paths; no surface opens a
POST/PUT/DELETE, a sibling path (`/permissions`, `/internal-plans`, `/connector-package`, `/publish`, `/send`) or anything that calls out.
Opening one more surface is a configuration change and an explicit decision, not a code change. The operator console
is not a surface here: it has its own gate and identity pin ([PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md)). The release that adds this variable changes no default:
without it the profile behaves as before (dashboard only).
