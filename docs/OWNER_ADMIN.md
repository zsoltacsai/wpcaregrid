# Owner administration

The owner area (`/owner`) is where the business owner of WP CareGrid manages customers, websites, operators, pricing, public content, SEO and sees system status. It is separate from the customer portal (`/account`) and the operator console (`/operator`, see OPERATOR_CONSOLE.md). Content and pricing are covered in CONTENT_MANAGEMENT.md and PRICING_ADMIN.md.

## Owner role and sign-in

- An owner is a `users` row with `role = "owner"`, a verified email and **no** customer record. Owners are not operators (they hold no operator permissions) and not customers.
- Own guard `owner` (config/auth.php) and own login page `/owner/login`. Signing in to the customer area or the operator console never signs anyone in here, and the reverse. The session is shared, so signing out of one area ends the whole session.
- `EnsureOwner` (middleware `owner`) checks the role, the verified email and the absence of a customer on every request, and signs out anyone who does not pass. Responses carry `Cache-Control: no-store, private` and `X-Robots-Tag: noindex, nofollow`.
- Every sign-in is audited (`owner.signed_in`).

### Creating owners

Owners are created only on the server, never from a web page:

```bash
php artisan owner:user owner@example.com --name="Owner"
```

This creates the login with an unusable random password and prints a single-use invitation link (also emailed); the owner sets their own password at `/staff/activate/{token}` and then signs in at `/owner/login`. Running the command again for an owner who has not activated yet issues a new link (the old one stops working). `--remove` takes the owner role away. The command refuses emails that belong to a customer or operator login.

## Authorization

Every owner route has `auth:owner`, `owner` and exactly one ability `can:owner.*` (`App\Owner\OwnerAbility`); a test fails if a route is missing one. Changes are `PUT`/`POST` with CSRF (web middleware group) and rate limits.

| Ability | Routes |
| --- | --- |
| `owner.dashboard.view` | `/owner` |
| `owner.customers.view` / `owner.customers.manage` | customer list and detail / editing customer details |
| `owner.websites.view` / `owner.websites.operate` | website list and detail / backup and security scan |
| `owner.operators.manage` | operators, invitations, permissions, disable/enable |
| `owner.pricing.manage` | prices, plan wording links, Stripe price check, Stripe Catalogue (STRIPE_CATALOGUE.md) |
| `owner.coupons.manage` | coupons: create, edit rules, activate / deactivate, delete if unused ([COUPONS.md](COUPONS.md)) |
| `owner.plans.assign` | assign, change and end PROBONO, the internal plan ([PROBONO.md](PROBONO.md)) |
| `owner.offers.manage` | custom recovery offers: create, send, edit, cancel, complete ([RECOVERY_OFFERS.md](RECOVERY_OFFERS.md)) |
| `owner.content.manage` | homepage, navigation, footer, plan wording, draft preview |
| `owner.seo.manage` | SEO metadata |
| `owner.system.view` | system status |
| `owner.integrations.manage` | replace or clear fixed application service credentials; values are never readable |
| `owner.settings.manage` | manage the fixed allowlist of non-secret Owner Settings and send a harmless mail test |
| `owner.dns.manage` | inspect approved Cloudflare zones and preview/apply DNS changes |

All abilities pass only for a verified owner without a customer record; customers and operators never pass, whatever permissions they hold. Owners may replace fixed application-wide integration credentials on `/owner/integrations`, but cannot read stored values or manage customer/connector credentials, impersonate customers, restore, update, open admin access or remediate websites.

Cloudflare DNS is managed separately at `/owner/dns/cloudflare`. Its scoped API token is a fixed Owner Integration (`cloudflare_api_token`), encrypted using Laravel encryption and never displayed after saving. See [CLOUDFLARE_DNS.md](CLOUDFLARE_DNS.md) for token scope, zone allowlist, previews, protected records and audit behavior. Database backups containing `integration_credentials` must be preserved with the matching `APP_KEY`; losing or replacing that key without re-encryption makes stored credentials unreadable.

Rate limiters: `owner-sensitive` (20/min, 200/hour per owner) for customer, operator, price and content changes; `owner-external` (5/min) for actions that reach Stripe or a website; `staff-invitation` (5/min, 30/hour) for invitations; `owner-coupons` (10/min, 60/hour) for the coupon actions that reach Stripe.

## Owner Settings

`/owner/settings` is the non-secret configuration area. `App\Owner\OwnerSettings` is the server-authoritative typed repository; `owner_settings` stores JSON-encoded typed values under a fixed, code-defined set of setting identifiers. It validates each supported group and applies defaults from application configuration where intended. Persisted values are memoized only within the current Laravel request/job; a successful write clears that snapshot before runtime configuration is reapplied. There is no shared-cache invalidation race, generic key/value editor, or `.env` editor. The UI labels each field as Owner Settings or server configuration/application default so an inherited value is not mistaken for a persisted override.

General settings hold the display name, support contact, timezone and business-country code. Localization supports `hu` and `en`; browser locale only suggests an initial display currency (`hu` → HUF, `en-US` → USD, `en-GB` → GBP, Euro/EU locales and unknown locales → EUR). Language and currency preferences are independent. Billing country HU requires HUF; all other countries may choose EUR, USD, or GBP at checkout.

Pricing & Currencies lists the fixed server-owned price matrix and per-price Stripe verification state for HUF/EUR/USD/GBP, covering WordPress and WooCommerce Basic/Business/Secure plans on monthly and annual billing. The Owner page is read-only for catalogue prices and Stripe Price IDs; changing the display currency never changes billing. Checkout enforces HU→HUF and non-HU→EUR/USD/GBP server-side. Annual amounts are fixed at 10× monthly. VAT/tax calculation and non-HU tax treatment are not implemented; these prices are not FX conversions.

Mail settings contain only transport mode, host, port, username, scheme and sender identity. A local SMTP mode accepts a loopback endpoint (or the current server-configured local mail host/domain pair) and clears SMTP authentication from the active mailer. External SMTP requires a DNS hostname (not an IP literal or local/reserved name), one of the standard mail ports (25, 465, 587 or 2525), and explicit SMTP/STARTTLS or SMTPS mode. Direct IP literals, local/reserved suffixes, and arbitrary ports are rejected. As with any Owner-configured external transport, DNS for the selected public hostname is trusted; DNS rebinding is not pinned at the socket layer and remains a risk if the Owner account or its configuration is compromised. Passwords remain in Service Credentials (`smtp_password`), are shown only as configured/not configured, and are never copied into `owner_settings` or audit records. Saving mail settings selects Laravel's configured SMTP mailer; the test action sends a fixed harmless message to a validated recipient only when the active Laravel mailer can deliver. It is disabled and rejected for `log` and `array` transports, and audits only success/failure, never recipient or message content. SMTP username values are deliberately omitted from audit metadata because it can identify an external account and is not needed to investigate configuration changes.

Backups and Billing & Tax are structured, read-only placeholders. No system backup, retention policy, invoice provider, VAT calculation or VIES behavior is implemented by these pages. System Settings links to the existing safe system health view and reveals no `APP_KEY`, database password, or raw runtime configuration. Stripe, Cloudflare, Hetzner/S3, SSE-C, SMTP passwords and future API credentials remain under Service Credentials, encrypted using Laravel encryption and protected by the matching `APP_KEY`.

Settings changes are transactional with `owner_setting.updated` audit events. Safe values may be included for review; SMTP usernames and all credentials are excluded. The mail test emits `owner_settings.mail_test_sent` or `owner_settings.mail_test_failed` with a result only. Mutations require `owner.settings.manage`, the web CSRF middleware and owner-specific throttles; customers and operators have no access.

Commercial operations (coupons, PROBONO, recovery offers) are owner-only: operators never receive these abilities, whatever operator permissions they hold, and customers cannot reach any of the routes.

## Dashboard

`App\Owner\BusinessMetrics`, counted from stored data only; an empty system shows zeros.

- **MRR**: subscriptions with status `active` (trialing ones pay nothing yet), local amount per month (annual ÷ 12), one total per currency; currencies are never added together.
- **Active customers / subscriptions / websites**: a subscription that grants access (active or trialing), on an active customer.
- **Healthy / attention / critical websites**: Unified Site Health (`App\SiteHealth\SiteHealth`) of active websites; no second health calculation. Websites with nothing known are counted separately as unknown.
- **Failed backups**: websites whose latest backup failed (as in the operator console). **Open security findings**: the security engine's count. **Expired licenses**: sum of detected expired licenses in inventories.
- **Open refunds and disputes**: Stripe refund/dispute markers not yet acknowledged (visibility only; list under Invoice intents, [BILLING_RECONCILIATION_MARKERS.md](BILLING_RECONCILIATION_MARKERS.md)).

## Customers

List with server-side pagination (25), search by email, company or website URL, filters by subscription state (or none), billing country, product type and plan. Detail: customer and billing details, subscriptions (plan, interval, amount, status, next charge), websites with Site Health, recent website activity and owner changes.

The owner may change first and last name, customer type, company, billing country, tax ID and billing address. Not editable (and not shown, where secret): login email, password, payment methods and card data (in Stripe), Stripe data other than the customer reference, subscriptions, connector and storage credentials. Unknown form fields are ignored. Each change is audited as `customer.updated` with the **names** of the changed fields, not their values. Changing the billing country affects future checkouts only. Local changes are not pushed to Stripe.

The Stripe customer ID is shown on the detail page as a reference for finding the customer in the Stripe dashboard; it is not a secret.

The detail page also holds the **Internal plan** panel (assign PROBONO, change its dates, end it; [PROBONO.md](PROBONO.md)) and a **New offer** button for a custom recovery offer ([RECOVERY_OFFERS.md](RECOVERY_OFFERS.md)). Internal plans show as "PROBONO" in the customer and website lists.

## Coupons, internal plan and recovery offers

The **Coupons** and **Recovery offers** menu items open the coupon management and the offers list. Descriptions: [COUPONS.md](COUPONS.md), [PROBONO.md](PROBONO.md), [RECOVERY_OFFERS.md](RECOVERY_OFFERS.md). PROBONO has no menu item of its own and is nowhere public.

## Websites

Every website with URL, customer, type, plan, Site Health, connector, latest backup, security state, pending updates and last seen; search, filters and sorting reuse the operator console's `WebsiteDirectory`. The detail page shows all Site Health dimensions with their reason codes.

The owner can **run a backup** and **run a security scan**. Both go through `BackupService` and `SecurityScanService` with the actor `owner:{id}`, so plan, connector, capability, cooldown and in-progress checks apply exactly as for operators, and the website audit log records `actor_type = owner`. Restores, updates, admin access and remediation are not available to the owner: they stay with operators and their explicit permissions.

## Operators

`App\Owner\OperatorAccounts`.

- **Invite**: name, email and the permissions ticked (nothing is ticked by default; there is no "grant all"). An operator login is created with an unusable random password and `email_verified_at = null`; an email with a single-use link (72 h, `staff_invitations` broker, own token table) lets the operator set their own password. Until then the operator console refuses the login. An email that already has any login is refused.
- **Permissions**: the 15 operator permissions as checkboxes, grouped, with their codes. Newly granting `backups.restore`, `security.remediate` or `admin_access.full` needs an explicit confirmation. On production (`App\Release\ProductionEnvironment`) they cannot be granted at all, not even confirmed: invitations, permission saves, resent invitations and re-enabling refuse any set that contains one (`operator.sensitive_permission_refused` is audited). `admin_access.full` still has no effect while `ADMIN_ACCESS_OPERATOR_FULL_ADMIN=false` (the default); the page says so.
- **Disable / enable**: sets `users.operator_disabled_at`. A disabled operator holds no permissions, is signed out of the console on the next request, cannot sign in and cannot accept an invitation; permissions are kept for re-enabling.
- **Resend invitation**: a new link; the previous one stops working.

Audit: `operator.invited` (with permissions), `operator.permissions_changed` (granted and revoked), `operator.disabled`, `operator.enabled`, `operator.invitation_resent`.

`php artisan operator:user` keeps working as before (it now also refuses owner logins).

## System status

`App\Owner\SystemStatus`, one card per part, each `healthy`, `attention`, `critical` or `unknown`:

| Part | What is checked |
| --- | --- |
| Application | environment, debug (critical in production), APP_KEY set |
| Database | reachable, pending migrations |
| Queue | driver, failed jobs, jobs waiting more than 15 minutes (database driver) |
| Scheduler | heartbeat written every minute by the scheduler (`system:scheduler-heartbeat`); none yet = unknown, older than 5 minutes = critical |
| Connector API | websites reporting / not reporting, latest connector version |
| Stripe | secret, publishable key and webhook secret set (never shown), test or live mode, catalogue valid, prices on sale without a Price ID, last Stripe price check |
| Backup storage | provider selected and fully configured, a backup verified in the last 7 days |
| Security scanner | scanner version, vulnerability data configured, last scan, remediation on/off |
| Mail | driver (log/array is not sending), sender address |

The page reads configuration and stored data only; it does not contact Stripe or storage. Secret values are read only to tell whether they are set; a test asserts that none appears on the page.

## Integration credentials

`/owner/integrations` accepts only fixed credential fields. Laravel `Crypt::encryptString()` encrypts each value with the configured Laravel cipher and `APP_KEY`; the authenticated Laravel payload (including its IV and MAC or AEAD tag) is stored in `integration_credentials.value`. At application boot the ciphertext is decrypted and applied only to the allowlisted config paths; the database-backed values are excluded when building Laravel's config cache. The page displays source/status only, never the value. A blank form makes no change; replacement requires a newly entered value. Status distinguishes an Owner-managed value, an environment fallback, and no value configured anywhere. Clear physically deletes only the Owner-managed database row and restores any server environment fallback as the active value; the confirmation and status warn that this does not revoke that fallback. Remove or rotate the server-side value to revoke it. Changing `APP_KEY` without migrating/re-encrypting credentials makes existing stored credentials undecryptable; losing it means restoring the matching `APP_KEY` from secure recovery, not resetting it. Database backups containing `integration_credentials` must be protected together with the matching `APP_KEY`. Disaster recovery must preserve and restore that exact database-backup/`APP_KEY` pairing.

| Credential | UI stores | Runtime use | Additional configuration / limitation |
| --- | --- | --- | --- |
| Stripe publishable, secret, webhook | Yes | Yes | Stripe live-mode guard remains a separate server setting. The form accepts each Stripe value only in its documented shape and only for the server's `STRIPE_MODE` (fixed message, never the value). From the release that carries PR #602 (after the vendor generations, together with #593; no environment change), the production gate lets these three ids (and `wordfence_feed`) through, and no other (PRODUCTION_OPERATOR_CONSOLE.md, "Owner mutations"); a stored live key does not take payments until the server settings allow live mode, and production cannot clear a stored value (replace it). |
| S3 access, secret, SSE-C key | Yes | Yes, via `backup.providers.s3` | `BACKUP_STORAGE`, endpoint, region, bucket, prefix and encryption mode remain server config. Hetzner provider E2E is separately unverified. |
| SMTP password | Yes | Yes, with `MAIL_MAILER=smtp` | Host, username, port, sender and TLS settings remain server config. |
| Amazon SES access/secret | Yes | Yes, with `MAIL_MAILER=ses`; the same AWS credentials also populate the configured S3/SQS/DynamoDB config paths | Region and provider selection remain server config. |
| Postmark / Resend API keys | Yes | **No, not operationally** | The installed mail transports require packages not present in `composer.lock`; use SMTP relay until those packages/integration are added. |
| Wordfence feed key | Yes | Yes, for the vulnerability sync command | Feed source and URL must also be configured. |

The UI does not accept arbitrary setting names, personal credentials, customer WordPress/hosting/FTP/database passwords, or Hetzner account-management tokens. Hetzner Object Storage uses its S3-compatible access/secret pair. Non-secret endpoint and bucket settings remain server configuration. Web requests use saved values immediately; long-running queue workers must be restarted after a credential change. Számlázz.hu is not integrated; adding credentials alone would not enable invoicing and requires a separate integration.

The Service Credentials page also reports only whether the Laravel `APP_KEY` is configured. It never renders the key or a partial value, hash, or fingerprint. A missing key is marked critical because Laravel-encrypted credentials and platform recovery are not ready; the page cannot generate or rotate this infrastructure key. APP_KEY escrow is attested separately on Owner → Infrastructure → Platform Backups after the current key has been placed in an independent secure vault and its retrieval has been checked. The attestation stores only a boolean and the existing append-only audit event records the Owner ID and UTC timestamp. It can be revoked, and it cannot be recorded while `APP_KEY` is missing. Never enter APP_KEY into an Owner form or report.

## Audit log

`admin_audit_events` (`App\Owner\AdminAudit`): owner user, actor type, event, subject type and key (content key and locale, price key, customer UUID, operator ID), data (identifiers, field names, codes), IP address and time. Never passwords, tokens, secrets or card data. Events: `billing_marker.recorded|updated|acknowledged|resolved` ([BILLING_RECONCILIATION_MARKERS.md](BILLING_RECONCILIATION_MARKERS.md)), `owner.signed_in`, `content.*`, `price.*`, `customer.updated`, `operator.*`, `stripe.verified`, `integration_credential.updated`, `integration_credential.cleared`. Credential events contain the actor, action, field identifier and timestamp only, never plaintext or ciphertext. Website operations started by an owner are recorded in the website audit log (`website_events`) by the services.

The dashboard shows the latest owner changes; customer and operator pages show their own.

## Security considerations

- Separate guard, role check on every request, one explicit ability per route, CSRF, rate limits, audit.
- Identifiers in URLs: customers and websites by UUID, operators by ID bound to operator logins only (a customer or owner ID is a 404), prices by validated key, content by schema key and configured locale.
- No secrets in pages: password hashes, remember tokens, connector credentials and service credential values are never rendered; only configured status is shown.
- No customer impersonation, no customer or connector credential editing, no server configuration, no bulk operations.
