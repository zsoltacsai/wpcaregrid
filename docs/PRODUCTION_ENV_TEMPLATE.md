# Production release-profile environment: names and meaning (no values, no secrets)

Why this exists: the 2026-12-08 DR drill ([PLATFORM_DR_DRILL_2026-12-08.md](PLATFORM_DR_DRILL_2026-12-08.md)) restored the database onto a clean host and the application answered
404 on every public path, because the release-profile switches were missing. This file lists which settings define the production profile so a recovery can rebuild them.
It deliberately contains **no values**: read the current values from the live host's `.env` (or the Owner's record) and never guess them; defaults are fail-closed.

`.env` is shared between releases (it lives outside the release directory), so these are host settings, not part of the release artifact.

## Identity and release profile (gate everything else)

`APP_ENV`, `APP_URL` (must be `https://wpcaregrid.com` for the production profile), `APP_DEBUG` (false), `CAREGRID_DEPLOYMENT_ENV`, `MARKETING_RELEASE_PROFILE`
(`marketing_only` when unset; `production_owner` for the pilot), `MARKETING_RELEASE_ENFORCEMENT_MODE`, `DB_CONNECTION`, `DB_HOST`, `DB_PORT`, `DB_DATABASE`.
`PRODUCTION_OWNER_DB_UUID_SHA256` binds the profile to one database identity, so a restored database on a new host must be re-bound deliberately (a mismatch closes the owner surfaces).

## Owner, pilot and operator surfaces (all inert unless the profile above is eligible)

`PRODUCTION_OWNER_ACCESS_ENABLED`, `PRODUCTION_OWNER_EMAIL`, `PRODUCTION_OWNER_SURFACES`, `PRODUCTION_OWNER_MUTATIONS`, `PRODUCTION_OWNER_DB_UUID_SHA256`,
`PRODUCTION_PILOT_ENABLED`, `PRODUCTION_PILOT_ALLOWED_EMAILS`, `PRODUCTION_PILOT_STRIPE_LIVE_APPROVED`, `PRODUCTION_OPERATOR_CONSOLE_ENABLED`, `PRODUCTION_OPERATOR_EMAILS`,
`PRODUCTION_OPERATOR_SURFACES`, `PRODUCTION_OPERATOR_WEBSITE_IDS`, `PRODUCTION_OPERATOR_SESSION_EPOCH`.

`PRODUCTION_OWNER_SURFACES` and `PRODUCTION_OWNER_MUTATIONS` are lists of **names** (lowercase, comma separated, no blanks); the names and the routes each opens are in [PRODUCTION_OWNER_ACCESS_NEXT.md](PRODUCTION_OWNER_ACCESS_NEXT.md) and [PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md). Absent or empty `PRODUCTION_OWNER_MUTATIONS` opens no change; a malformed list or an unknown name closes all of them. Recover the live lists from the host's `.env`; never reconstruct them from memory.

## Safety switches (keep closed after a recovery until reviewed)

`SECURITY_REMEDIATION_ENABLED` (false), `ADMIN_ACCESS_OPERATOR_FULL_ADMIN` (false), `BACKUP_RESTORE_ENABLED` (false), `BACKUP_OPERATOR_DOWNLOADS_ENABLED` (false; [OPERATOR_BACKUP_DOWNLOAD_ENABLEMENT.md](OPERATOR_BACKUP_DOWNLOAD_ENABLEMENT.md)), `STRIPE_ALLOW_LIVE_MODE`, `SZAMLAZZ_PROVIDER_ENABLED` (false),
`SZAMLAZZ_DRY_RUN` (true), `SZAMLAZZ_ISSUANCE_ENABLED` (false), `BACKUP_SCHEDULER_ENABLED`, `PLATFORM_RECOVERY_MODE` (true during a recovery, see PLATFORM_DISASTER_RECOVERY.md).

## Owner Web Push (docs/OWNER_NOTIFICATIONS.md)

`VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` (`mailto:` or `https://`). Push stays off unless all three are set. The private key is a secret (escrow with the other keys; never in the repo or a log); losing or replacing it only forces every device to re-subscribe. Stored push subscriptions are encrypted with `APP_KEY` (key D).

## Secrets (escrow, see OWNER_KEY_CUSTODY.md; never copy into this repo)

`APP_KEY` (key D), `VAPID_PRIVATE_KEY`, the platform backup keyring (`PLATFORM_DB_BACKUP_ENCRYPTION_*`, key B), the customer-backup SSE-C key (key C), database, storage, Stripe, mail and invoicing credentials.

## Recovery use

1. Start from the host's last known `.env` record; if none exists, start with the safe defaults above and open surfaces one at a time.
2. Restore the database, then `PLATFORM_RECOVERY_MODE=true`, quarantine the queue, check `/up`, and only then open the profile switches.
3. A public 404 on every path means the profile fell back to `marketing_only` or `APP_URL` does not match: check those first.
