# WP CareGrid Connector

The connector is a small WordPress plugin (`wordpress/wp-caregrid-connector`, slug `wp-caregrid-connector`, text domain `wp-caregrid`) that links one WordPress site to WP CareGrid. It is distributed privately as a ZIP from the customer area.

Design rule: **a small, explicit, auditable attack surface.** The connector runs a fixed list of six jobs. It cannot run PHP, shell commands, WordPress hooks or anything else the server asks for.

## Architecture

```
WordPress site                                   WP CareGrid (Laravel)
┌──────────────────────────────┐   HTTPS, outbound only   ┌───────────────────────────────┐
│ WP-Cron: heartbeat (15 min)  │ ───────────────────────▶ │ /api/v1/connector/*           │
│ WP-Cron: poll jobs (5 min)   │ ◀── jobs / results ───── │ AuthenticateConnector         │
│ Settings → WP CareGrid       │                          │ JobQueue, RecordJobResult     │
│ JobRunner → 6 handlers       │                          │ InventoryIngest, HealthIngest │
└──────────────────────────────┘                          └───────────────────────────────┘
```

- **Outbound only.** The site always starts the connection. WP CareGrid never calls in, so it works behind NAT and firewalls, and the site has no endpoint to attack.
- **Entry points in the plugin:** two WP-Cron events (`wp_caregrid_heartbeat`, `wp_caregrid_poll`) and one admin page with three `admin-post` actions. There are no REST routes, no public or logged-in AJAX, and no `init`/`admin_init` handlers.

| Plugin part | Where |
| --- | --- |
| Bootstrap, autoloader, activation hooks | `wp-caregrid-connector.php`, `includes/Core/` |
| HTTPS client | `includes/Api/Client.php` |
| Credential storage, installation ID | `includes/Auth/` |
| Pairing | `includes/Pairing/PairingService.php` |
| Heartbeat | `includes/Heartbeat/HeartbeatService.php` |
| Inventory and licenses | `includes/Inventory/`, `includes/Licenses/` |
| Health checks | `includes/Health/` |
| Jobs: whitelist, runner, local store, handlers | `includes/Jobs/` |
| Upgrader loading, update guard | `includes/Updates/` |
| Log with redaction | `includes/Security/` |
| Admin page | `includes/Admin/SettingsPage.php` |

| Server part | Where |
| --- | --- |
| Domain (pairing, job queue, results, ingest, enums) | `app/Connector/` |
| API | `routes/api.php`, `app/Http/Controllers/Api/V1/ConnectorController.php` |
| Connector authentication | `app/Http/Middleware/AuthenticateConnector.php` |
| Models | `Connector`, `ConnectorPairingCode`, `WebsiteJob`, `WebsiteInventory` |
| Customer area (pairing code, status, health, inventory, disconnect) | `app/Http/Controllers/Account/WebsiteController.php`, `resources/views/account/websites/show.blade.php` |
| Settings | `config/connector.php` (`CONNECTOR_*` in `.env`) |
| Commands | `connector:package`, `connector:queue-job`, `connector:update-presence` (scheduled every 10 min) |

## Authentication

Every call after pairing carries two headers:

```
Authorization: Bearer cgc_<48 random characters>
X-CareGrid-Website: <website UUID>
```

- The **credential** is `cgc_` + 48 characters from `Str::random` (a CSPRNG, ~285 bits). It is created by the server at pairing time and returned **once**.
- The server stores only its **SHA-256 hash** (`connectors.credential_hash`) and a short non-secret hint. A database leak does not reveal usable credentials.
- The website header must match the connector's website (`hash_equals`), so a credential can never act for another website.
- A revoked connector gets `401 CONNECTOR_REVOKED`; an unknown credential `401 UNAUTHENTICATED`. In production (`CONNECTOR_REQUIRE_HTTPS`), plain HTTP is refused.
- `connectors.public_key` is reserved for request signing in a later version.

### Credential storage in WordPress

- Kept in the non-autoloaded option `wp_caregrid_credential`, **encrypted with libsodium** (`crypto_secretbox`, XSalsa20-Poly1305). The key is derived from the site's `SECURE_AUTH_SALT` via HMAC-SHA256. A database dump alone does not reveal it; tampered ciphertext is rejected. If the salts change, the site must be paired again.
- Never printed (not even partially), never logged, never exposed through the front end, REST, JavaScript or the admin page. Sent only to the WP CareGrid API URL, only over HTTPS (TLS verified, redirects not followed).
- For development only, `WP_CAREGRID_ALLOW_INSECURE_LOCALHOST` allows `http://localhost` / `http://127.0.0.1`.

## Pairing flow

No WordPress, hosting, FTP or database password is asked for or stored at any point.

1. The customer opens their website in the WP CareGrid account and clicks **Generate pairing code** (needs an active subscription).
2. The server creates a code of 12 characters from a 31-character alphabet without look-alikes (`XXXX-XXXX-XXXX`, ~59 bits), stores only its SHA-256 hash, and shows it once. It is flashed through the session, never put in a URL.
   - Valid for 30 minutes (`CONNECTOR_PAIRING_CODE_TTL`), single use, bound to one website. A new code invalidates older ones; disconnecting invalidates open codes.
3. In WordPress: **Settings → WP CareGrid**, enter the code. The plugin posts it with its installation ID, site URL, versions and capabilities to `POST /pair` (the only unauthenticated call).
4. The server checks, under a row lock: code exists, unused, not expired or invalidated; the subscription allows service; the reported site URL has the same host as the registered website (scheme and `www.` ignored). Then it marks the code used, revokes any earlier connector of that website (`re_paired`), creates the connector, and marks the website **Connected**.
5. The response carries the credential (once), website and connector UUIDs, accepted capabilities and intervals. The plugin validates the format of every field before storing anything, then immediately sends a heartbeat and polls. The server has already queued the initial check: `GET_INVENTORY`, `SITE_HEALTH`, `LICENSE_CHECK`.

A website is only "connected" after this real confirmation from the connector.

### Scheduling on the WordPress site (WP-Cron) — onboarding guidance

The Connector has no listener: it acts only when its two WP-Cron events run (heartbeat every 15 minutes, `CONNECTOR_HEARTBEAT_INTERVAL`; job poll every 5 minutes, `CONNECTOR_POLL_INTERVAL`). Standard WP-Cron is visitor-triggered: WordPress checks for due events when a page is requested. On a quiet site, heartbeats and polls run late, and queued work (backups, updates, checks) waits for the next visit.

What the server already does: when work is queued, it sends one best-effort request to the site's `wp-cron.php` (since #533; details in [CONNECTOR_COMPATIBILITY.md](CONNECTOR_COMPATIBILITY.md#low-traffic-sites-and-cron-wake-nudges)). This shortens the wait for that work only. It does not run the heartbeat on schedule, it is not a delivery guarantee, and it fails when `wp-cron.php` is blocked (firewall, security plugin, host rule). After 10 minutes of undelivered work the customer's website page shows the en/hu note `connector.delivery_delayed`.

Recommended setup when onboarding a site (done by the customer or their hosting provider; WP CareGrid asks for no hosting or WordPress credentials and does not change the site's configuration):

1. Configure a real system cron (hosting control panel "Cron jobs", or a server crontab) that requests WordPress cron **every 5 minutes**, for example `*/5 * * * * curl -fsS -o /dev/null https://example.com/wp-cron.php` (use the site's real address; for WordPress in a subdirectory, that directory's `wp-cron.php`). Where WP-CLI is available, `wp cron event run --due-now --path=/path/to/wordpress` is an equivalent.
2. Verify that it runs: without site visits, the website's **Last contact** in the customer area and **Last heartbeat** in the operator console keep moving forward (heartbeat at least every 15 minutes).
3. Only then, optionally, add `define('DISABLE_WP_CRON', true);` to `wp-config.php` to stop visitor-triggered spawning. Never set it before the system cron is verified.

**Sites that already have `DISABLE_WP_CRON` set to `true`:** a working system cron that requests `wp-cron.php` is **required**. Without one, the heartbeat and the scheduled polls never run: the site's heartbeat goes stale and queued work is collected only when a server nudge reaches `wp-cron.php`, which is best-effort. Ask the customer or host to confirm the system cron before pairing, and check the heartbeat after pairing. The Connector reports the setting in its inventory compatibility facts (`compatibility.cron.wp_cron_disabled`); it is stored but not currently shown in the customer area, so check it in the inventory data or ask.

This is operator and onboarding guidance, not a service promise: WP CareGrid cannot guarantee polling timing on a site whose cron it does not control.

## API

Base: `/api/v1/connector`. JSON in, JSON out. Errors are always `{"error": {"code": "...", "message": "..."}}` (validation errors add `fields`), never stack traces.

| Method, path | Auth | Purpose | Rate limit |
| --- | --- | --- | --- |
| `POST /pair` | pairing code | Exchange a code for a credential. `201` | 5/min and 20/hour per IP |
| `POST /heartbeat` | credential | Versions, capabilities, latest health summary. Returns intervals and latest connector version. | 30/min per connector (shared) |
| `POST /inventory` | credential | Full inventory. `202` | ″ |
| `GET /jobs` | credential | Up to 5 queued jobs, marked delivered. | ″ |
| `POST /jobs/{uuid}/result` | credential | Result of a delivered job. `202`, or `200` with `duplicate: true` if already recorded. | ″ |
| `POST /disconnect` | credential | The site disconnects itself; the credential is revoked. | ″ |
| `POST /admin-access/claim` | credential | Consumes a one-time admin-access token brought by the customer's browser; returns the `CREATE_ADMIN_SESSION` job ([ADMIN_ACCESS.md](ADMIN_ACCESS.md)). | 20/min per connector |
| `POST /admin-access/{uuid}/ended` | credential | The site ended an admin session (expired, revoked on the site, disconnected, deactivated). | ″ |

Error codes include `INVALID_REQUEST`, `RATE_LIMITED`, `UNAUTHENTICATED`, `CONNECTOR_REVOKED`, `WEBSITE_MISMATCH`, `HTTPS_REQUIRED`, `INVALID_PAIRING_CODE`, `SITE_URL_MISMATCH`, `SERVICE_INACTIVE`, `JOB_NOT_FOUND`, `JOB_NOT_DELIVERED`, `JOB_NOT_ALLOWED`.

**Multi-tenant isolation:** every lookup after authentication is scoped to the authenticated connector's website. A job UUID of another website is `404 JOB_NOT_FOUND`, exactly like an unknown one. Customer pages go through `WebsitePolicy`. Cross-tenant cases are covered by tests on both the API and the account side.

**URL safety:** customer-entered website URLs must be public `http(s)` addresses: no credentials in the URL, no IP literals, no ports other than 80/443, no internal names (`localhost`, `.local`, `.internal`…) (`App\Rules\PublicWebsiteUrl`). The server never fetches these URLs; they are only compared with what the connector reports.

## Jobs

| Type | Capability | Payload (only these keys) | Does |
| --- | --- | --- | --- |
| `GET_INVENTORY` | inventory | – | Collects the inventory |
| `SITE_HEALTH` | health | – | Runs the health checks |
| `LICENSE_CHECK` | license_check | – | Reports license states |
| `UPDATE_PLUGIN` | updates | `plugin` (basename, e.g. `akismet/akismet.php`), `target_version` (required; always set by the server), optional `backup_uuid` | Updates one plugin |
| `UPDATE_THEME` | updates | `stylesheet` (e.g. `twentytwentyfive`), `target_version` (required; always set by the server), optional `backup_uuid` | Updates one theme |
| `UPDATE_CORE` | updates | `policy` (`minor`/`major`), `target_version` (required; always set by the server), optional `backup_uuid` | Updates WordPress |
| `BACKUP_FILES` / `BACKUP_DATABASE` / `BACKUP_FULL` | backup_files / backup_database / backup_full | `backup_uuid`, `reason`, `chunk_size` | Builds a backup locally and uploads it to WP CareGrid ([BACKUP_ENGINE.md](BACKUP_ENGINE.md)) |
| `CREATE_ADMIN_SESSION` | admin_access | `request_uuid`, `access_level` (`maintenance`/`full_admin`), `website_uuid`, `session_expires_at` | Starts a temporary WordPress session for a managed account. Never delivered by poll: only returned by `/admin-access/claim` inside the customer's browser request ([ADMIN_ACCESS.md](ADMIN_ACCESS.md)) |
| `RESTORE` | restore_files / restore_database / restore_full (by `scope`) | `restore_uuid`, `backup_uuid`, `scope`, `objects` (name, size, sha256) | Restores one of this site's own backups |
| `SECURITY_SCAN` | security_scan | `scan_uuid`, `scan_type` (`integrity`/`malware`/`full`), `part`, `time_budget` | Read-only security scan in resumable parts; reports findings only ([MALWARE_SCANNING.md](MALWARE_SCANNING.md)) |
| `SECURITY_QUARANTINE` | security_quarantine | `remediation_uuid`, `finding_uuid`, `path`, `sha256` | Moves one file into the connector's quarantine (reversible) |
| `SECURITY_RESTORE_QUARANTINE` | security_quarantine | `remediation_uuid`, `quarantine_uuid`, `path`, `sha256` | Puts a quarantined file back, never over another file |
| `SECURITY_REPAIR_FILE` | security_remediate | `remediation_uuid`, `source` (`core`/`plugin`), `plugin`, `path`, optional `sha256` | Replaces one official file with its verified clean copy from WordPress.org |
| `SECURITY_DISABLE_PLUGIN` | security_remediate | `remediation_uuid`, `plugin` | Deactivates one plugin silently |
| `FUNCTIONAL_CHECK` | functional_check | `checks` (closed list: `front_page`, `login_page`, `rest_root`, `woo_shop`, `woo_product`, `woo_cart`, `woo_checkout`), optional `update_job_uuid` | Read-only HTTP GETs of the site's own pages (own host only, no redirect followed, size and time limited, no cookie or form data); reports an outcome per check (`pass`/`fail`/`attention`/`unknown`/`not_applicable`), the HTTP status and a short fixed code, never page content. Never a purchase, login or e-mail test. |

`backup_uuid` on updates is set by the server only after it verified a pre-update backup. Database jobs and capabilities exist only on MySQL/MariaDB sites; capabilities are sent with every heartbeat, so the server always knows what a site can do.

There is no `RUN_PHP`, `RUN_COMMAND`, `EXECUTE_CODE` or `EVAL`, and no way to add a type: the list is a constant on both sides (`App\Connector\JobType`, `JobRegistry::TYPES`), not a filter.

**Authorisation (server, when queueing and again when delivering):** the website exists and has an active connector; the subscription allows service; the job type is known; the connector advertised the capability; the payload passes strict validation (unknown keys rejected, identifiers by regex, no paths, `..`, URLs or code). `policy: major` is refused unless `CONNECTOR_ALLOW_MAJOR_CORE_UPDATES=true`. A job that is no longer allowed at delivery time is cancelled, not sent.

**Validation again in the plugin (defence in depth):** unknown type → `UNSUPPORTED_JOB_TYPE`; bad payload → `INVALID_PAYLOAD`. Nothing runs in either case.

**Statuses:** `queued → delivered → success | failed | partial | skipped`, plus `expired` (not delivered successfully after 5 deliveries) and `cancelled`.

**Idempotency and retries.** Running a job and delivering its result are separate:

- Before a job runs, the plugin records its UUID as `running` in `wp_caregrid_jobs`. A UUID it has seen is **never executed again**: a completed one has its stored result re-sent; one left `running` (the process died) is reported as `JOB_INTERRUPTED`, not re-run.
- Results that cannot be delivered (network error, timeout, 429, 5xx) stay in a local outbox and are sent on the next poll, without re-running the job. Permanent refusals (4xx) are dropped after logging.
- The server accepts one result per job; repeats get `duplicate: true` and change nothing.
- One poll at a time per site (option lock, taken over after 15 minutes if a process died; long backups and restores keep it fresh).
- A backup interrupted while uploading resumes its upload at the next poll instead of being reported as interrupted; it is never built twice.

**Restore destructive-boundary reporting.** The Connector persists restore progress (`database_staging`, `database_swap`, `file_staging`, `file_apply`, or `post_restore_health`) in its own `wp_caregrid_jobs` state. It reports whether destructive mutation began with a failed restore result. The server uses an explicit `true` only to queue one compensating restore from the verified pre-restore safety backup; explicit `false` means the failure was before the live site was changed. Missing/ambiguous evidence is reported as unknown and requires manual recovery. If a worker restarts while a restore is marked running, the Connector does not rerun it: it reports the persisted destructive marker when available, and reports unknown if interruption occurred during the database-swap boundary before a durable marker could be confirmed. This fail-closed behavior prevents an unsafe automatic retry.

**Updates** use WordPress's own `Plugin_Upgrader`, `Theme_Upgrader` and `Core_Upgrader` with the update WordPress itself offers (the package URL is never taken from WP CareGrid). The handler:

1. reports `skipped` if nothing is offered or the offer differs from `target_version`; for core, `MAJOR_UPDATE_NOT_ALLOWED` when the policy is `minor` and the offer is on another `x.y` branch;
2. records the backup state: `{status: verified_by_server, backup_uuid}` when a verified backup protects the update, `{status: none}` otherwise (see pre-update backups in [BACKUP_ENGINE.md](BACKUP_ENGINE.md));
3. runs the upgrader with its output buffered;
4. re-reads the version **from disk** and only reports success when it actually increased; reactivates a plugin WordPress deactivated during the update;
5. runs the health checks and a fresh inventory: `partial` (`UPDATED_HEALTH_CRITICAL`) if the site is critical afterwards.

Results carry `previous_version`, `new_version`, `backup`, `health` and `inventory`.

The server (`RequestUpdate`) pins `target_version` to the exact version string the stored inventory offers, and only when it is a valid version, not `"0"`, and newer (`version_compare`) than the installed version the same inventory reports; otherwise the update is refused with `TARGET_VERSION_UNKNOWN` and nothing is queued. **Known limitation (Connector, unchanged):** the Connector compares the offer with `version_compare(…, '!=')`, which treats differently written but `version_compare`-equal versions as the same (for example `5.4-1` and `5.4.1`), and its own version pattern (`InvalidPayload::version()`) has no `D` modifier. A strict string comparison is planned for a later Connector release ([REMOTE_UPDATES_PLAN.md](REMOTE_UPDATES_PLAN.md) §2.1).

**Admin access entry points in the plugin.** Besides cron, the plugin has two request-time hooks, both for [admin access](ADMIN_ACCESS.md): `wp-login.php?action=wp_caregrid_access` (POST only; the browser landing that claims a one-time token) and an `init` guard that ends expired admin sessions. The site reports the landing URL as `admin_access_url` at pairing and with every heartbeat; poll and heartbeat responses carry `admin_access`, the list of sessions WP CareGrid still considers live, and the plugin ends any other.

## Health

Checks: home page and REST API (loopback requests), active theme present, plugins loading (none paused after a fatal error), WordPress's Site Health summary, PHP version, error display. Each finding keeps its status (`pass`, `warning`, `fail`, `unknown`) and message.

Summary: `critical` if a critical check fails (home page 5xx, theme missing, plugins paused), `attention` for any other failure or warning, `healthy` if something passed and nothing failed, `unknown` if nothing could be verified. A blocked loopback request is `unknown`, not critical.

## Licenses

Per plugin: `valid`, `expired`, `unknown` or `not_available`.

- `valid` / `expired` only with evidence from a license provider (filter `wp_caregrid_license_providers`); providers cannot report anything else.
- `unknown`: the plugin looks commercial (updates from somewhere other than WordPress.org) but its license cannot be read.
- `not_available`: no license concept detected.

"Could not check" is never reported as expired or valid. The customer area says so next to the table.

## Transmitted data

| Sent | When | Content |
| --- | --- | --- |
| Pairing | once | pairing code, installation ID (random UUID), home URL, connector/WordPress/PHP versions, capabilities |
| Heartbeat | every 15 min | connector/WordPress/PHP versions, home URL, WooCommerce installed/active/version, last poll time, capabilities, latest health summary and findings |
| Inventory | on request | WordPress version and whether an update is offered (`null` = not checked, never guessed as "up to date"); PHP version; per plugin: file, slug, name, version, active, update offered, new version, update source **host**, license state; per theme: stylesheet, name, version, active, update offered, new version |
| Job results | per job | status, result code, versions before/after, health findings, inventory, structured error (code, message, safe details) |
| Backups | on request | the backup objects and manifest described in [BACKUP_ENGINE.md](BACKUP_ENGINE.md): site files (`wp-config.php` with database credentials, keys and salts removed) and the database without transients and without the connector's state, only when a backup job asks for them |

**Never sent outside a backup:** post or page content, users or user data, passwords, e-mail addresses, payment data, `wp_options` values, plugin settings, license keys, package URLs, files, media, database contents or credentials, salts, the WP CareGrid credential, stack traces. The server also drops unexpected fields from inventory payloads.

**Logs** (last 100 entries in `wp_caregrid_log`, shown to administrators; the PHP error log with `WP_DEBUG_LOG`): events and error codes only. Credentials, bearer tokens, pairing codes and values under keys like `password`, `token`, `secret`, `auth`, `cookie`, `salt` are redacted.

## Admin page

**Settings → WP CareGrid** (`manage_options` only): connection status, active WP CareGrid admin access (level, expiry) with **Revoke admin access**, connected website UUID, connector version (and newer version if any), last successful communication, next poll, capabilities, recent log events; the pairing form when not connected, otherwise **Check connection now** and **Disconnect**. Every action checks the capability and a nonce; other users get a 403 and nothing happens.

## Disconnect and revocation

- **From WordPress** (Disconnect button): the plugin calls `POST /disconnect` (server revokes, marks the website disconnected, cancels open jobs), then deletes the credential and the schedule and ends every admin session. The local reset happens even if WP CareGrid is unreachable.
- **From the customer area** (Disconnect website): the server revokes all connectors of the website, invalidates open pairing codes and cancels open jobs. The site's next heartbeat or poll gets `CONNECTOR_REVOKED`; the plugin deletes its credential, stops its schedule and shows "Disconnected by WP CareGrid – pair again".
- **Re-pairing** revokes the previous connector.
- A revoked connector **never reconnects on its own**: only a new pairing code does. Other errors (network, 5xx, a proxy's plain 401) never drop the credential.
- **Deactivating** the plugin stops the schedule and keeps the pairing; **uninstalling** tells WP CareGrid and deletes every option.

Presence (`connector:update-presence`): connected, `stale` after 45 minutes without contact, `disconnected` after 24 hours. A disconnected site that reports in again becomes connected.

## Development

```sh
php artisan connector:package                           # builds or verifies the immutable private release ZIP
php artisan connector:queue-job <website-uuid> GET_INVENTORY
# Updates go through RequestUpdate like the Operator Console: the server pins target_version from the
# stored inventory; --offered-version must equal it (otherwise UPDATE_OFFER_CHANGED, nothing queued).
# --offered-version on a job type that is not an update is an error (nothing queued).
php artisan connector:queue-job <website-uuid> UPDATE_PLUGIN --payload='{"plugin":"akismet/akismet.php"}' --offered-version=5.4
```

`wordpress/wp-caregrid-connector/release.json` is the canonical Connector version (`0.4.16`). The WordPress plugin header is checked against it. The server derives its advertised version from this file; no `.env` override exists. CI rejects distributable Connector changes without a semantic version increase, except for an explicitly reviewed unpublished-release consolidation pinned to the exact base commit and final plugin Git tree in `scripts/connector-release-consolidations.json`. This permits the single combined 0.4.10 package; it does not permit later same-version source changes. Packaging embeds a per-file SHA-256 manifest and writes a private sidecar containing the release and ZIP SHA-256. Same-version artifacts are immutable: a source mismatch fails and requires a version bump. Deployment always builds or verifies the package from the exact deployed source.

### Manual ZIP replacement

Customers download the private ZIP from their authenticated account. The exact configured M8 synthetic fixture also has a private Owner-only package download. For that fixture, the supported update path is WordPress Admin → Plugins → Add New Plugin → Upload Plugin, using the downloaded versioned ZIP. WordPress replaces plugin files while retaining the Connector's database options; no pairing reset or direct server file copy is used. Verify the response's `X-Connector-Version` and `X-Connector-Package-SHA256` headers against the release report before upload.

Plugin tests run inside a real WordPress (from Composer) on SQLite; only outbound HTTP is faked:

```sh
cd wordpress && composer install && vendor/bin/phpunit
```

Local install against a local WP CareGrid: add to the site's `wp-config.php`

```php
define('WP_CAREGRID_API_URL', 'http://127.0.0.1:8000/api/v1/connector');
define('WP_CAREGRID_ALLOW_INSECURE_LOCALHOST', true); // development only
```

then upload the ZIP (Plugins → Add New → Upload Plugin), activate, and pair from Settings → WP CareGrid with a code from the website's page in the account. Note: `php artisan serve` and `php -S` handle one request at a time unless `PHP_CLI_SERVER_WORKERS` is set; the site's health checks make loopback requests, so give the WordPress server a few workers.

## Versions

| Version | Changes |
| --- | --- |
| 0.4.12 | Found by the local update rehearsal (docs/CONNECTOR_UPDATE_REHEARSAL.md): WordPress's background updater turns maintenance mode on before the download, so the 0.4.11 updater always deferred a cron update as `BUSY`. The download now ignores only core's own fresh `.maintenance` marker created in cron; other, stale or restore-gate markers still defer. Sites on 0.4.11 can still be updated from the WordPress admin, but not by the background updater: install 0.4.12 once by hand. |
| 0.4.13 | Remote updates (#592 PR-4). The three update handlers call `set_time_limit(0)` and `ignore_user_abort(true)` like backup/restore, refresh the poll lease right before the upgrader runs, and write a durable stage marker (`before_upgrade` → `upgrading` with the previous version → `verifying`; `Updates/UpdateStage`). A `JOB_INTERRUPTED` update result now carries `stage`, `previous_version`, `target_version`, `version_on_disk` and `maintenance_file_present`. Read-only: the update is never re-run and a `.maintenance` file is never removed. No payload or job-type change. |
| 0.4.16 | Release-review fix, unpublished. `FunctionalChecker` pins the validated public addresses for its one request (`CURLOPT_RESOLVE` via `http_api_curl`; without the cURL transport the request is refused), so DNS cannot change between the address check and the request. 0.4.14 and 0.4.15 were never signed or published. |
| 0.4.15 | Rehearsal fixes (#632), unpublished. `FunctionalChecker` refuses a home host that resolves to a loopback/private address (WordPress exempts its exact home host from the safe-API check); `HomepageCheck` reports PHP's rendered fatal page (file and line markup) served with HTTP 200 as a critical failure. Distributable source changed after 0.4.14, so the version is bumped (0.4.14 was never signed or published). |
| 0.4.14 | Remote updates (#592 PR-8). New fixed read-only job `FUNCTIONAL_CHECK` (capability `functional_check`, `Health/FunctionalChecker`): the server names check kinds from a closed list and never a URL; the Connector requests the site's own pages (front page, login page, REST root, and with WooCommerce the shop, a public product, cart and checkout page), own host only, GET only through WordPress's safe request API (private, loopback and link-local destinations are refused: such a site reports `unknown`), no redirect followed, 10 s per request and 60 s in total. Each check reports `pass`, `fail`, `attention`, `unknown` (e.g. loopback blocked, never a pass) or `not_applicable`, with the HTTP status and a fixed code; no page content is sent. 0.4.13 was never published; this release carries its changes too. |
| 0.4.11 | Signed-updater review follow-up: fail-closed kill switch parsing, tolerant heartbeat update report, missing ext-zip/sodium refusal, per-item auto-update veto respected, bounded stale backup-run deferral, own-upgrade-only lock release, stale download directory cleanup, correct deferral reasons, translatable opt-out label. The Owner public key is pinned from this release; automatic updates stay off (kill switch default off). See [CONNECTOR_UPDATES.md](CONNECTOR_UPDATES.md#0411-follow-up). |
| 0.4.10 | One package: scanner corrections with rules 2026.12.1 and the signed WordPress Connector updater. Older sites need one manual bootstrap; future automatic updates require Owner public-key provisioning, offline signing and enabled rollout. |
| 0.4.1 | File restore containment check normalises Windows paths (`PathGuard::contained()`), as the security scanner already did: on Windows hosts every restored file was refused as unsafe. No change on Linux. |
| 0.4.2 | Adds the project-local controlled poll runner and immutable package manifest; release metadata is canonical and package upgrades preserve the normal WordPress pairing state. |
| 0.4.0 | Security scanning, quarantine and controlled file repair (SECURITY_ENGINE.md). |

## Future capabilities

Not in this version, and not advertised: request signing with a per-connector key pair (`public_key`), automated disaster recovery. Backups and restores are in [BACKUP_ENGINE.md](BACKUP_ENGINE.md), admin access in [ADMIN_ACCESS.md](ADMIN_ACCESS.md), security scanning and remediation (connector 0.4.0) in [SECURITY_ENGINE.md](SECURITY_ENGINE.md). A new capability is only advertised once its jobs exist on both sides and are covered by tests.


### 0.4.10 — combined scanner corrections and signed updater

0.4.10 is one release/package containing both the scanner corrections below and
the standard WordPress signed-update channel. See [CONNECTOR_UPDATES.md](CONNECTOR_UPDATES.md)
for offline key custody/signing, the disabled-by-default rollout and the one-time
manual bootstrap required by older connectors. Server deployment alone installs
neither the scanner fixes nor updater hooks on customer sites.

Rules version 2026.12.1 requires actual PHP handler/type arguments, excludes Wordfence CGI execution protection, and tracks image/text `Files`/`FilesMatch` scope for SetHandler without a padding-distance cutoff. PHP tags in images stay high/medium; only short-tag bytes structurally inside JPEG entropy receive a separate low/low indicator. No indicator auto-confirms malware. Details: [Malware scanning](MALWARE_SCANNING.md#connector-0410-false-positive-corrections-rules-2026121).

Sites must install/update **Connector 0.4.10** to receive bundled rules **2026.12.1**; updating the server alone does not update site rules. Until the site reports 0.4.10 and compatibility evidence is refreshed, the existing compatibility policy **BLOCKs mutating operations** (updates, backups, restores and security remediation) for older Connectors. Monitoring/scanning continues with a warning using that site's old bundled rules. Keep this mutation gate unchanged. After the upgrade and evidence refresh, the operator/owner should run a new security scan and assess existing findings. Use the [manual WordPress ZIP replacement path](CONNECTOR.md#manual-zip-replacement) to update the site without resetting pairing.
### 0.4.9 — individual Site Health findings

SITE_HEALTH now includes fixed core per-item tests and bounded page-cache probing.
Performance/other critical results are warnings; only critical security items may
raise these findings to critical. Cached counts are informational. See
[CONNECTOR_SITE_HEALTH.md](CONNECTOR_SITE_HEALTH.md) for the allowlist, privacy,
execution deadline and heartbeat behavior.
