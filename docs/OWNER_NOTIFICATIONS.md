# Owner notifications (e-mail and Web Push)

Status: backend (PR A). The PWA surface (manifest, service worker, Alerts list, settings page) is PR B and is not part of this document's scope yet.

## What it does

Monitoring alerts (`MonitoringEngine` → `monitoring_alert_deliveries`) can reach an Owner by e-mail, by Web Push, or both, chosen **per Owner login and per severity**. The routing decision is made in exactly one place: `App\Notifications\Owner\OwnerAlertChannels::forSeverity()`, called by `MonitoringEngine::queueOwnerDeliveries()` when a transition is queued. No alert logic is duplicated: the engine, the thresholds, maintenance windows and the cooldown are unchanged.

Severities follow the existing `MonitoringSeverity` model: `critical`, `warning` (shown to the Owner as "attention") and `info`.

| | Default (no row stored) | Notes |
|---|---|---|
| E-mail, every severity | **on** | Today's behaviour is unchanged. |
| Push, every severity | **off** | The first registered device turns push on once (all severities); after that the Owner's own choices apply. |

### Rules that cannot be configured away

- A **critical** alert always has a channel. The settings API refuses to save critical with e-mail and push both off (422). At dispatch, if critical has e-mail off and push cannot be delivered (Web Push not configured, or the Owner has no device), e-mail is used anyway. If a push for a critical alert does not arrive (all devices failed or none left), an e-mail delivery is created as a fallback in the same delivery run.
- For `warning` and `info`, both channels may be off. The settings response then lists the severity in `unreachable_severities` so the UI must show a warning; the alert is still recorded in the in-app history and the Owner monitoring page.
- Settings and devices are bound to the signed-in Owner (`auth:owner`). No request parameter names a user; a device id of another login is a 404.
- Operator critical-website e-mails are unchanged and not configurable here.

## Recipients (why one alert reached two addresses)

`queueOwnerDeliveries()` addresses **every user with `role = owner` and a verified e-mail**. There is no separate setting. `PlatformUpdateNotifier` additionally excludes owner-role users that also have a `Customer`; the monitoring path does not. A second owner-role login (for example a customer-linked login that also carries the owner role) therefore receives every monitoring alert too. That is a recipient-resolution difference, not a duplicate delivery: each login gets one delivery per transition and channel (idempotency key = transition | channel | user).

This change deliberately does **not** change the recipient set. What it adds: each login can now switch its own e-mail off per severity. Aligning the recipient resolution with `PlatformUpdateNotifier` (and with `EnsureOwner`, which also rejects owner logins that have a customer) is a separate decision.

## Web Push

- Library: `minishlink/web-push` (^11), the standard PHP implementation of RFC 8030/8291/8292 (VAPID, aes128gcm payload encryption). Used instead of hand-rolled ECDH/HKDF/JWT code, which would be a security risk. It brings `web-token/jwt-library`, `spomky-labs/*` and `php-http/*` as transitive dependencies; `composer audit` is clean. The `php-http/discovery` composer plugin is disabled in `allow-plugins` (nothing needs it; the sender passes its Guzzle client explicitly); a clean `composer install` works.
- Sender is behind `App\Notifications\Owner\Push\WebPushSender`; tests bind a fake and never contact a push service.
- Payload: JSON `{title, body, url}` only. Title is the generic reason label (e.g. "Alert: Vulnerability feed is stale"), body is "<Severity> alert. Open Owner monitoring for details.", `url` is the relative path `/owner/monitoring`. No customer domain, website id, check id, token, license key or evidence is ever included. A `Topic` header (HMAC of the incident id with `APP_KEY`) lets the push service replace a repeated notification for the same incident; TTL is 1 h.
- Dedup: one `push` delivery row per (transition, user) with a unique idempotency key; the row is claimed before sending and an interrupted claim is marked `failed` (`delivery_interrupted`), never replayed (same rule as e-mail). A failed push is not retried automatically; for critical alerts it falls back to e-mail. The same fallback also runs in the stale-claim recovery (interrupted claims, or a crash between closing the push row and creating the e-mail row), with the same idempotency key, so it is repeatable and never duplicates.
- Endpoint safety: the server calls the endpoint stored by the browser, so only `https` endpoints are accepted, on exactly `fcm.googleapis.com` (FCM uses one fixed host), or on `push.services.mozilla.com`, `push.apple.com`, `notify.windows.com` or a subdomain of them (dot boundary: `evilpush.apple.com` and `push.apple.com.evil.com` are refused); `config/webpush.php`. IP hosts, credentials in the URL and non-443 ports are refused. Redirects are never followed, and a 3xx answer is not counted as delivered.
- Storage (`owner_push_subscriptions`): endpoint, `p256dh` key and `auth` secret are stored with Laravel's `encrypted` cast (APP_KEY), tied to the user, with device name, `last_success_at`, `last_failure_at` and `failure_count`. They are hidden from serialization and never returned by the API. A `404/410` answer deletes the subscription immediately. Only answers in which the push service refuses the subscription itself (4xx other than 404/410/401/403/429) count toward removal (10 in a row; same default in code and config); our own network or DNS errors, a bad VAPID key, 401/403/429 and 5xx are recorded as `last_failure_at` but never counted, so an outage cannot silently remove every device. At most 10 devices per login.
- Keys are validated on registration: `p256dh` must be base64url of a 65-byte uncompressed point, `auth` of 16 bytes.
- One severity definition (`OwnerAlertChannels::alertSeverity`) serves routing, the push text and the critical e-mail fallback: an alert is critical when its incident has a critical transition at or before this alert's transition. A later weaker sample (a repeated escalation with a warning sample, a resolve with an info sample) never downgrades it, and a later escalation never upgrades an older non-critical alert. The recovery selects only such critical rows that still lack an e-mail row.
- Parallel requests: device registration runs in a transaction under a row lock on the login (the 10-device limit holds) and a lost unique-index race is retried once; the first preference save is retried likewise.
- Exception text from the push library is discarded (it can contain the endpoint).

### Endpoints (JSON, Owner login required, ability `owner.system.view`)

| Method | Path | Purpose |
|---|---|---|
| GET | `/owner/notifications/settings` | preferences, devices, `push.configured`, VAPID **public** key, `unreachable_severities` |
| PUT | `/owner/notifications/settings` | all six booleans (`{critical,warning,info}_{email,push}`) |
| POST | `/owner/notifications/push-subscriptions` | `{endpoint, keys:{p256dh,auth}, device_name?}` (409 when push is not configured) |
| DELETE | `/owner/notifications/push-subscriptions/{id}` | remove one of the caller's devices |
| POST | `/owner/notifications/push-test` | send a test push to the caller's devices |

The release gate is unchanged. On `marketing_only` every Owner path is closed; on `production_owner` only the paths of the surfaces named in `PRODUCTION_OWNER_SURFACES` are open (`ProductionOwnerSurfaces`), and `/owner/notifications/*` is in none of them, so these endpoints answer 404 there. The three mutating routes are not in `ProductionOwnerMutations`, so they stay closed too. PR B adds the surface key (closed by default). The routes sit behind the existing Owner login (including its MFA) and `can:owner.system.view`. Settings changes are audited (`owner_notifications.*`, ids and booleans only).

## Configuration and VAPID keys

Server environment only (never the repository, a database row or a log):

```
VAPID_PUBLIC_KEY=
VAPID_PRIVATE_KEY=
VAPID_SUBJECT=mailto:ops@your-domain      # mailto: or https:// URL
```

Push is disabled (no deliveries are created, the subscribe/test endpoints answer 409) unless all three are set and the subject is valid. Generate a pair once:

```
php artisan webpush:generate-vapid-keys
```

The private key is printed once to stdout (notes go to stderr) and is not stored anywhere. Put the two lines into the server `.env`/secret store. Changing the pair invalidates all existing subscriptions; devices must re-subscribe. `.env.example` lists the variables with empty values. The names are also listed in [PRODUCTION_ENV_TEMPLATE.md](PRODUCTION_ENV_TEMPLATE.md).

## iOS limits (relevant for PR B)

- Web Push works on iOS/iPadOS **16.4+** and only for a web app **added to the Home Screen**; the permission prompt can only be requested from the installed app, from a user gesture (button).
- No push in a normal Safari tab, no silent push, and the user can disable notifications in system settings at any time; delivery is best effort. This is why critical alerts keep the e-mail fallback.
- A reinstalled Home Screen app gets a new subscription; the old one is removed when the push service answers 410.

## Tests

`tests/Feature/Owner/OwnerNotificationsTest.php`: defaults, critical-not-mutable, per-user isolation, encrypted storage, endpoint allow-list, dispatch per settings (email off → push only; push off → e-mail only), critical fallback, dedup, gone/failed endpoint cleanup, payload content, VAPID private key never in responses, config gating. The key-generation test needs an OpenSSL build able to create EC keys and is skipped otherwise.

Note for the UI (PR B): with critical push on but no device, `unreachable_severities` can list `critical` although dispatch forces e-mail; word it as "e-mail fallback".

Note for the browser client (PR B): send `subscription.toJSON()` (base64url keys). Standard base64 (`+`, `/`) is rejected by the server.
