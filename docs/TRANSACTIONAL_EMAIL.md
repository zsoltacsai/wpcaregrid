# Transactional email (production)

Live since 2026-12-05. Provider: Resend, through its SMTP endpoint (no new Composer dependency: the shared
production `vendor/` does not contain `resend/resend-php`, and Laravel's SMTP mailer is enough).

- Production `.env`: `MAIL_MAILER=smtp`, `MAIL_SCHEME=smtps`, `MAIL_HOST=smtp.resend.com`, `MAIL_PORT=465`,
  `MAIL_USERNAME=resend`, `MAIL_PASSWORD=<sending-only Resend key restricted to wpcaregrid.com>`,
  `MAIL_FROM_ADDRESS=hello@wpcaregrid.com`. The key is only in the production `.env` (`root:www-data 0640`).
- Domain `wpcaregrid.com` is verified at Resend (eu-west-1): DKIM `resend._domainkey`, return-path `send.` / `rsend.`
  CNAMEs, DMARC `v=DMARC1; p=none` (monitoring only; tighten to `quarantine` once real mail has been observed).
- Verified with a test message through the application (confined runtime profile) to Resend's sink address:
  status `delivered`.
- A `.env` change takes effect after a release or the manual config-cache rebuild in
  `docs/PRODUCTION_RUNTIME_JOBS.md`.
- Customer emails use the language saved on the customer's login (`users.locale`, `en`/`hu`; the checkout language is stored before the activation mail) and fall back to the site default; see the inventory below. Owner and Operator mail is always English (docs/LOCALIZATION.md).
- Rotate: create a new sending key in Resend, replace `MAIL_PASSWORD`, rebuild the config cache, delete the old key.

## Layout

Every markdown mailable (`resources/views/mail/*`) renders through one theme: `config('mail.markdown')` →
`resources/views/markdown-mail/html/*` and `themes/caregrid.css`. Palette and typeface are those of CLAUDE.md §3 (text `#27313A`,
primary `#17212B`, background `#F6F6F2`, border `#D9DDD8`, accent `#5B8C72`, danger `#C84735`; IBM Plex Sans first in the font stack,
system fonts as the e-mail client's fallback). No gradients, shadows or logo image; header is the app name, footer is
`WP CareGrid · wpcaregrid.com`. The plain-text part keeps Laravel's default. Two older owner mails are plain HTML views
(`emails/monitoring-incident`, `emails/platform-update-notice`) and do not use the theme yet (gap 3).

## Inventory

All mail goes through the one configured mailer (`MAIL_*`). "Q" = queued (`default` queue, after commit), "now" = sent in the calling job/command.

| Mail | Trigger | Recipient | Language | Sent | Status |
|---|---|---|---|---|---|
| `AccountActivation` | Stripe webhook provisions a customer (`ProvisionCustomer`) | the new customer | `Customer::mailLocale()` (checkout language saved first) | Q | live |
| `WelcomeEmail` | customer activates the account | that customer | `mailLocale()` | Q | live |
| `PaymentConfirmation`, `PaymentFailed`, `SubscriptionActivated`, `SubscriptionCanceled`, `BillingLifecycleNotice` | billing email outbox (signed Stripe webhooks) | the subscription's customer | locale snapshot on the outbox row | now (outbox job, idempotent) | live |
| `CustomerPasswordReset` (notification) | "forgot password" | that customer | `users.locale`; staff always English | Q | live |
| `RecoveryOfferSent`, `RecoveryOfferPaid` | Owner sends an offer / signed webhook confirms payment | the offer's customer | `mailLocale()` | Q | live |
| `StaffInvitation` | Owner creates an Owner/Operator login | that staff user | English | Q | live |
| `MonitoringIncidentMail` | `monitoring:deliver-alerts` for an incident | Owner/Operator recipients of the delivery | English | now | live (plain view) |
| `PlatformUpdateNotice` | platform update scanner | verified Owner logins, one claim per recipient | English | now | live (plain view) |
| Owner settings test mail | Owner → Settings → mail test | the address entered by the Owner | English | now | live |
| `ScheduledBackupExhausted` | scheduled backup retries used up (`backup.schedule_exhausted`) | the website's own customer, if active | `mailLocale()` | Q | **new, off by default** |
| `ScheduledBackupExhaustedOwner` | same event | verified Owner logins | English | Q | **new, off by default** |
| `WithdrawalReceipt`, `WithdrawalReceivedOwner` | somebody sends `/withdrawal` or `/termination` | the typed address / verified Owner logins | page language / English | Q | closed until the portal opens (docs/PUBLIC_PURCHASE.md) |
| `OwnerPaymentReceived` | billing email outbox, every paid subscription invoice above zero | verified Owner logins | English | now (outbox job, idempotent) | off by default (`MAIL_OWNER_PAYMENT_NOTICES_ENABLED`, docs/PUBLIC_PURCHASE.md) |

Safeguards that already exist: `StagingMailGuard` cancels mail on staging-next unless a sink mailer or an allowlist confines it;
`system:check` reports a local `APP_URL`, and `MAIL_MAILER=log` as "not configured"; mail never contains a password, token (other
than the single-use link itself) or license key; logs carry UUIDs and exception classes, never addresses.

### Scheduled-backup notice (new)

- Trigger: `ScheduledBackupPlanner::report()` has just written the one `backup.schedule_exhausted` row for a website and window
  (under the website row lock), then calls `ExhaustedBackupNotifier`. The notice is therefore sent at most once per website
  and window; a cache key per website and window (8 days) is a second guard.
- Off unless `MAIL_BACKUP_EXHAUSTED_NOTICES_ENABLED` is `true`/`1`/`on`/`yes` (`StrictBool`, default off). The scheduler itself is
  off by default (docs/BACKUP_SCHEDULER.md), so nothing changes on production until both are enabled. With the switch off the
  activity row and log line are written exactly as before.
- Customer mail: only the website's own customer (`$website->customer`), only while the customer is active; contains the host of
  that website, the plain period (`daily:2026-12-07`, no attempt suffix), the attempt count and a link to that website's backup list
  in the portal. It says no verified backup exists for the period and that a new attempt is made in the next period. It makes no
  claim about the cause, the site's safety or a manual action.
- Owner mail: host, website UUID, period and attempts, with a link to the Owner website page. No customer contact data.
- Queue-based, after commit; a failure to queue is logged (`website` UUID and exception class) and never stops the scheduler run.

## Gaps (not done here)

1. DMARC is `p=none`; tighten to `quarantine` after real mail has been observed (Owner, DNS).
2. No mail yet for: a single failed backup, an expired third-party license, a security incident, a failed update or restore. Each is
   visible in the portal timeline only. Add one at a time, each behind its own switch.
3. `MonitoringIncidentMail` and `PlatformUpdateNotice` are plain HTML views, not the shared theme.
4. No bounce/complaint handling (Resend webhooks) and no suppression list.
5. Operator notice for exhausted backups: Operators are not mailed (Owner only).
6. The Hungarian copy of `backup_exhausted_owner` is English on purpose (Owner mail); the key exists in `lang/hu` for key parity.

## Production configuration for the backup notice

`MAIL_BACKUP_EXHAUSTED_NOTICES_ENABLED=true` in the production `.env`, then rebuild the config cache (docs/PRODUCTION_RUNTIME_JOBS.md).
Requires the working `MAIL_*` configuration above, a running `default` queue worker and at least one verified Owner login.
Without the variable nothing is sent.

## Tests

`tests/Feature/Backups/ExhaustedBackupMailTest.php`: switch off/default off, once per website and window, Hungarian customer copy and
English Owner copy, cross-tenant isolation (another customer's address and host never appear), inactive customer, mail failure
isolation without addresses in the log, theme configured. Existing: `CustomerTransactionEmailLocalizationTest`, `StagingMailGuardTest`,
`BillingEmailOutboxTest`.
