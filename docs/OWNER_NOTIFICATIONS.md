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
- Payload: JSON `{title, body, url}` only. Title is the generic reason label (e.g. "Alert: Vulnerability feed is stale"), body is "<Severity> alert. Open the alerts list for details.", `url` is the relative path `/owner/notifications/alerts` (same surface and scope as the PWA, so a tap never hits a closed gate). No customer domain, website id, check id, token, license key or evidence is ever included. A `Topic` header (HMAC of the incident id with `APP_KEY`) lets the push service replace a repeated notification for the same incident; TTL is 1 h.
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
| POST | `/owner/notifications/push-subscriptions/{id}/remove` | remove one of the caller's devices (a POST: the release-gate registry has no DELETE/PATCH) |
| POST | `/owner/notifications/push-test` | send a test push to the caller's devices |

The routes sit behind the existing Owner login (including its MFA) and `can:owner.system.view`. Settings changes are audited (`owner_notifications.*`, ids and booleans only). Release gate: see "PWA surface" below.

## PWA surface (Blade + Alpine, Owner only)

Mobile pages under `/owner/notifications/`, rendered in their own shell (`components/layouts/owner-app`, bottom tab bar, safe-area aware):

| Method | Path | Purpose |
|---|---|---|
| GET | `/owner/notifications/alerts` | open monitoring alerts, critical first (title, state, since/last seen; no subject ids, no evidence). No acknowledge action: no such route exists and none was invented. |
| GET | `/owner/notifications/preferences` | six switches, "Enable push" (user-gesture button), test push, devices, iOS guide, warnings |
| GET | `/owner/notifications/manifest.webmanifest` | web app manifest (`start_url` = alerts, `scope` = `/owner/`, standalone, brand colours) |
| GET | `/owner/notifications/sw.js` | service worker (served with `Service-Worker-Allowed: /owner/notifications/`, `no-store`) |
| GET | `/owner/notifications/icons/icon-{180,192,512}.png` | public brand icons (derived from `design/brand/icons/wpcaregrid-app-icon.svg`, opaque, nothing private; iOS may fetch them without cookies) |

- **Service worker:** handles only `push` and `notificationclick`. No `fetch` handler, no Cache API, no offline mode. A push always shows a notification (iOS requires it). The click target is accepted only if it is a path starting with `/owner/` (resolved like a browser would, so `..`, `//host`, `javascript:`, `data:` and backslash tricks fall back to `/owner/notifications/alerts`), then it focuses an open window or opens one.
- **No secrets in the page:** only the VAPID **public** key is rendered, and only when push is configured. The private key, subscription keys and endpoints are never in a template. The CSP is unchanged (`script-src 'self'` + nonce, no external hosts; `worker-src`/`manifest-src` fall back to `'self'`).
- **Client:** the browser sends `subscription.toJSON()` to `POST /owner/notifications/push-subscriptions`. Settings are saved as a real POST with `_method=PUT` (the gate's registry accepts nothing else). A 409 from subscribe/test is shown as "Push is not configured on the server (VAPID keys missing)". `unreachable_severities` is shown as a warning, worded as e-mail fallback for critical; critical cannot lose its last channel (the switch is locked and the server also refuses).
- **Release gate (`production_owner`):** closed by default. Read surface `notifications_read` (alerts, preferences, settings JSON, manifest, service worker, icons) and write name `notifications_manage` (`push-subscriptions`, `push-subscriptions/{id}/remove`, `push-test`, `PUT settings`). To open on production the Owner sets, in the server environment, `PRODUCTION_OWNER_SURFACES=...,notifications_read` and `PRODUCTION_OWNER_MUTATIONS=...,notifications_manage`. The alerts page links to Owner monitoring only when `monitoring_read` is also named. Nothing is opened by this change; `ProductionOwnerMutationsTest` and `ProductionOwnerSurfaceGatesTest` census every route.
- The manifest link uses `crossorigin="use-credentials"`, so the manifest is fetched with the session cookie.
- The browser fetches the service worker and the manifest on its own, also when signed out. `MarkOwnerPwaBackgroundFetch` keeps them out of the session's "page after sign-in" and "previous page"; signed out they answer 401, not a redirect.

### Installing on an iPhone / iPad (iOS/iPadOS 16.4+)

1. Open `https://<owner host>/owner/notifications/preferences` in **Safari** and sign in (password + MFA).
2. Share → **Add to Home Screen** → Add.
3. Open "WP CareGrid" **from the Home Screen icon** (not from Safari).
4. Sign in again inside the app (password + MFA): the installed app does not share Safari's cookies.
5. Settings → **Enable push** → allow notifications. iOS only shows the prompt in the installed app and only after the button tap.
6. **Send test**. It should arrive within seconds.

### Troubleshooting

- *No "Enable push" prompt:* not opened from the Home Screen icon, iOS < 16.4, or notifications were denied earlier (iOS Settings → Notifications → WP CareGrid; if it is not listed, remove the icon and add it again).
- *"Push is not configured":* VAPID keys missing in the server env (409). Critical alerts still arrive by e-mail.
- *Test sent but nothing arrives:* Focus/Do Not Disturb, notifications switched off for the app, or the push service refused the subscription (a 404/410 removes the device; remove it and enable push again). Delivery is best effort.
- *VAPID key rotated:* "Enable push" compares the existing subscription's `applicationServerKey` with the current public key and replaces the subscription when they differ; devices that never tap it again stay unreachable until they do.
- *Reinstalled the app:* it has a new subscription; enable push again and remove the old device entry.
- *Page 404 on production:* the surface/mutation names above are not set (closed by default).
- Real-device verification is a separate step with the Owner; the automated browser test uses a faked push service.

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

## iOS limits

- Web Push works on iOS/iPadOS **16.4+** and only for a web app **added to the Home Screen**; the permission prompt can only be requested from the installed app, from a user gesture (button).
- No push in a normal Safari tab, no silent push, and the user can disable notifications in system settings at any time; delivery is best effort. This is why critical alerts keep the e-mail fallback.
- A reinstalled Home Screen app gets a new subscription; the old one is removed when the push service answers 410.

## Tests

`tests/Feature/Owner/OwnerNotificationsTest.php`: defaults, critical-not-mutable, per-user isolation, encrypted storage, endpoint allow-list, dispatch per settings (email off → push only; push off → e-mail only), critical fallback, dedup, gone/failed endpoint cleanup, payload content, VAPID private key never in responses, config gating. The key-generation test needs an OpenSSL build able to create EC keys and is skipped otherwise.

Note: with critical push on but no device, `unreachable_severities` can list `critical` although dispatch forces e-mail; the UI words it as "e-mail fallback".

The browser client sends `subscription.toJSON()` (base64url keys). Standard base64 (`+`, `/`) is rejected by the server.


PWA tests: `tests/Feature/Owner/OwnerNotificationsPwaTest.php` (pages, manifest, service worker content, icons, no secrets/external resources, isolation), `tests/js/owner-notifications.test.js` (`npm test`), `tests/e2e/owner-notifications.spec.ts` (Playwright, phone viewport, faked Notification/PushManager; needs a seeded Owner, see the file header).
