# Deployment

Cloudflare DNS access is optional and does not affect application boot. Configure a scoped token through Owner → Integrations; see [CLOUDFLARE_DNS.md](CLOUDFLARE_DNS.md). Keep `CLOUDFLARE_ALLOWED_ZONES` limited to exact zone names and mirror that restriction in the token. DNS changes are never run automatically by deployment, readiness checks or the scheduler. Each Owner DNS mutation requires a preview and explicit confirmation.

A clean deployment of WP CareGrid from this repository to a Linux server, and how to run it: web server, database, queue workers, scheduler, storage, mail, Stripe and security settings. Release gates are in [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md), the pilot in [PILOT.md](PILOT.md). No real credentials belong in this file or in the repository.

## What runs

```
                 HTTPS (443)
 browsers ──────────────┐        ┌───────── WordPress sites (connector, outbound HTTPS only)
                        ▼        ▼
                  nginx ─▶ PHP-FPM 8.4 (Laravel)
                                 │
         ┌───────────────────────┼─────────────────────────────┐
         ▼                       ▼                             ▼
   MySQL 8.4              queue workers (2)              scheduler (cron, every minute)
   (app data, jobs,       default: mail, owner           presence, backups, retention,
    sessions, cache)      backups: backup transfers      admin access expiry, security
                                 │
                                 ▼
               backup storage (S3-compatible or SFTP), mail (SMTP), Stripe
```

One application server is assumed. Everything below works with more than one (shared database, `onOneServer()` on every scheduled task), but then sessions, cache and the staging directory must be shared or sticky; not covered here.

## Server requirements

| | |
| --- | --- |
| OS | Linux, x86_64 (Ubuntu 24.04 LTS is what CI runs) |
| PHP | **8.4** is the current staging runtime and required patched rollback (CLI and FPM). Laravel Quality and server CI run PHP 8.5; CI configuration does not change a host runtime or authorize an operation. Ubuntu 24.04 ships 8.3, so the current 8.4 installation uses the `ppa:ondrej/php` repository |
| PHP extensions | Required by the locked packages (`composer check-platform-reqs --no-dev --lock`): ctype, curl, dom, fileinfo, filter, hash, iconv, json, libxml, mbstring, openssl, pcre, session, simplexml, tokenizer. Required by the application: **intl** (`Number::fileSize`), **zip** (`connector:package` and Connector package verification), **sodium** (signed Connector release verification; built into Ubuntu's PHP, without it no automatic update is offered), **pdo_mysql** (MySQL), **pcntl** (CLI only: queue worker `--timeout`). Ubuntu packages: `php8.4-fpm php8.4-cli php8.4-mysql php8.4-mbstring php8.4-xml php8.4-curl php8.4-zip php8.4-intl` (the others are built in) |
| Database | **MySQL 8.4 LTS** is the production database target and the only full Laravel server integration engine. Ubuntu 24.04 ships MySQL 8.0 (end of life April 2026); install 8.4 from the MySQL APT repository. SQLite is for development and tests only |
| Web server | nginx with TLS (Let's Encrypt / certbot) |
| Process supervisor | supervisor (or systemd), for the two queue workers |
| Build tools | Composer 2; Node.js **22** + npm to build assets (Vite 8 needs Node ≥ 20.19 or ≥ 22.12; Ubuntu 24.04 ships 18, so use the NodeSource 22.x repository) |
| Disk | Application + logs, plus the backup **staging** space (see Capacity) |

PHP settings for the web (FPM) pool: `upload_max_filesize` and `post_max_size` ≥ 16M (backup chunks are 4 MiB by default, 8 MiB at most), `memory_limit` 256M, `max_execution_time` 60. The CLI (workers) uses no time limit; the workers' own `--timeout` applies.

For **customer WordPress sites using WP CareGrid**, recommend PHP `memory_limit` ≥ 512M for the web runtime and any CLI runtime that executes Connector work. This is a hosting recommendation based on the test evidence below, not a proven hard production minimum. Values below 512M require compatibility verification with representative backups and restores on the target host. This recommendation applies to the customer WordPress runtime; it does not change the WP CareGrid Laravel server's FPM setting above.

## First installation

```sh
# as the deploy user, e.g. in /var/www/wpcaregrid
git clone <repository> /var/www/wpcaregrid && cd /var/www/wpcaregrid
composer install --no-dev --optimize-autoloader --no-interaction
npm ci && npm run build            # public/build; node_modules can be removed afterwards
cp .env.example .env               # then fill in the production values (next section)
php artisan key:generate
php artisan migrate --force
php artisan connector:package      # build or verify the immutable ZIP from Connector release.json
php artisan config:cache && php artisan route:cache && php artisan view:cache && php artisan event:cache
php artisan system:check           # must not report ERROR; see below
php artisan owner:user owner@your-domain --name="Owner"   # prints a one-time invitation link
```

Permissions: the web and worker users write to `storage/` and `bootstrap/cache/` only; nothing else needs to be writable, and `storage:link` is not needed (no public disk is used). The document root is `public/` and only `public/`; `storage/app/private` (connector package, backup staging, vulnerability feed) is never served (the `local` disk's HTTP serving is switched off).

Files are owned by the deploy user; the web, worker and cron processes run as `www-data`. Give both users write access to the two writable trees with default ACLs, so files created by either stay writable by the other (otherwise a log file created by a deploy command can lock out the web server):

```sh
sudo setfacl -R  -m u:www-data:rwX -m u:deploy:rwX storage bootstrap/cache
sudo setfacl -dR -m u:www-data:rwX -m u:deploy:rwX storage bootstrap/cache
```

No seeders run in production: `migrate --force` creates empty tables only. Demo data exists only in development databases.

### Production `.env` (the values that differ from `.env.example`)

| Setting | Production value |
| --- | --- |
| `APP_ENV` / `APP_DEBUG` | `production` / `false` |
| `APP_URL` | `https://<your domain>` (links in emails, redirects and signed URLs use it) |
| `APP_KEY` | generated once (`php artisan key:generate`), kept secret, never reused; also encrypts Owner-managed integration credentials stored in the database. Preserve a secure recovery copy with the deployment secrets. Losing it makes those credentials undecryptable. |
| `LOG_LEVEL` | `info` (or `warning`) |
| `DB_*` | MySQL connection, a dedicated database user with rights on this database only |
| `DB_PHASE2B_TRIGGER_DEFINER` | Exact `user@host` value expected in `information_schema.TRIGGERS.DEFINER` for all six Phase 2B guards. Required by the forward verification migration on MySQL/MariaDB. `scripts/deploy-staging.sh` clears inherited Laravel config and validates the effective value before migrations when the target contains the verifier. The staging-next helper requires the exact value in its protected shared `.env` before any target migrations when the pinned trigger pair is pending, pauses before the first trigger migration, and checks the observed trigger inventory again on receipt resume. No production value is currently approved, and this setting does not authorize or replace the DBA migration/restore gates. |
| `QUEUE_CONNECTION` | `database` |
| `MAIL_*` | a real mailer (SMTP), `MAIL_FROM_ADDRESS` on your domain |
| `STRIPE_*` | see Stripe below |
| `BACKUP_*` | see Backup storage below |
| `BACKUP_SCHEDULER_ENABLED` | default off; only `true`/`1`/`on` enable scheduled customer backups (needs the release gate; [BACKUP_SCHEDULER.md](BACKUP_SCHEDULER.md)). Shown read-only in Owner → System (detail rows of the Safety switches check; they do not change its status) |
| `BACKUP_SCHEDULER_WEBSITE_IDS` | comma-separated website UUIDs; required on `production_owner`, optional elsewhere (limits every profile to those sites). Shown in Owner → System as a count only |
| `BACKUP_SCHEDULER_MAX_ATTEMPTS`, `_RETRY_BACKOFF_MINUTES`, `_MIN_EVIDENCE_REMAINING_SECONDS`, `_REFRESH_COOLDOWN_MINUTES`, `_MAX_REFRESHES_PER_RUN` | tuning, clamped (see `.env.example`); keep the defaults |
| `TRUSTED_PROXIES` | only behind a load balancer / reverse proxy: its address(es) |
| `HTTP_CSP` | `report-only` first, `enforce` after checking (see HTTP security) |

Defaults that must **stay** as shipped until their documented approval: `SECURITY_REMEDIATION_ENABLED=false`, `ADMIN_ACCESS_OPERATOR_FULL_ADMIN=false`, `BACKUP_RESTORE_ENABLED=false`, `SECURITY_REMEDIATION_ALLOW_DISABLE_PLUGIN=false`. `php artisan system:check` shows any of them that is on ("Safety switches").

The Owner Settings foundation adds the `owner_settings` table via normal migrations. Its typed values are stored in the database and applied at Laravel runtime; the deployment must retain the standard order of `migrate --force`, config/cache rebuild and worker restart. Owner Settings values are not written into `bootstrap/cache/config.php`; the database remains authoritative after each boot. Secrets such as SMTP passwords remain in encrypted Service Credentials. Persisted settings are memoized only for a Laravel request/job and refreshed after committed changes; no shared cache needs invalidation.

Leave optional switches with secure defaults unset rather than empty: an empty `HTTP_FORCE_HTTPS=`, `HTTP_HSTS=`, `SESSION_SECURE_COOKIE=` or `CONNECTOR_REQUIRE_HTTPS=` counts as unset, so the secure default applies.

## Web server

nginx, PHP-FPM socket, TLS from Let's Encrypt (certbot) or your provider:

```nginx
server {
    listen 80;
    server_name app.example.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name app.example.com;
    root /var/www/wpcaregrid/public;
    index index.php;

    ssl_certificate     /etc/letsencrypt/live/app.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/app.example.com/privkey.pem;

    client_max_body_size 16m;          # backup chunks
    charset utf-8;

    location / {
        try_files $uri $uri/ /index.php?$query_string;
    }

    location ~ \.php$ {
        fastcgi_pass unix:/run/php/php8.4-fpm.sock;
        fastcgi_param SCRIPT_FILENAME $realpath_root$fastcgi_script_name;
        include fastcgi_params;
        fastcgi_read_timeout 120;
    }

    location ~ /\.(?!well-known) { deny all; }
}
```

#### Upload limit for backup chunks

The Connector uploads backups in raw chunk `PUT`s of up to `backup.upload.max_chunk_size` (8 MiB, `config/backup.php`). nginx checks `client_max_body_size` against the location that matches the **original** request URI, before `try_files` hands it to `/index.php`, so the directive must be at **server** level (or inherited from `http`); a value inside `location = /index.php` or `location ~ \.php$` has no effect for `/api/v1/connector/…`, and no location may lower it again. The nginx default is 1m, which answers `413` and fails every backup.

- **Minimum:** chunk size + 1 MiB headroom = **9m**. **Recommended for new hosts:** **16m** (as in the block above). Production currently runs `9m` (set by hand on 2026-12-06, see PROJECT_STATUS.md); it meets the minimum and is not changed by this document.
- **Check every host** after creating or changing the vhost, and before the first customer backup on a new host:

  ```bash
  sudo nginx -T 2>/dev/null | php artisan system:nginx-upload-limit -                 # host = APP_URL host
  sudo nginx -T 2>/dev/null | php artisan system:nginx-upload-limit - --host=staging.wpcaregrid.com
  ```

  It reads only the dump, prints server names, config file names and sizes (no other configuration value), and ends with `NGINX_UPLOAD_LIMIT=PASS` (exit 0) or `NGINX_UPLOAD_LIMIT=FAIL` (exit 1). It fails when no HTTPS server block exists for the host, when any HTTPS block of the host is below the minimum (including the 1m default), or when a location lowers it. The minimum is derived from `backup.upload.max_chunk_size`, so raising the chunk size raises the check. `tests/Feature/Deployment/NginxUploadLimitTest.php` runs the same check on the server block above.

### HTTP security

`App\Http\Middleware\SecurityHeaders` adds to every response: `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN` (`DENY` on the admin access hand-over page), `Referrer-Policy: strict-origin-when-cross-origin` (`no-referrer` where a token is involved), `Permissions-Policy`, `Cross-Origin-Opener-Policy`. With `APP_URL=https://…`:

- plain HTTP is redirected to HTTPS (except `/up`) and all generated links are `https://` (`HTTP_FORCE_HTTPS`);
- session cookies are `Secure`, `HttpOnly`, `SameSite=Lax` (`SESSION_SECURE_COOKIE`);
- in production, `Strict-Transport-Security` is sent (`HTTP_HSTS`, 180 days, no subdomains unless `HTTP_HSTS_INCLUDE_SUBDOMAINS=true`);
- the connector API refuses plain HTTP (`CONNECTOR_REQUIRE_HTTPS`).

Content-Security-Policy is staged: `HTTP_CSP=off` (default) → `report-only` on staging (browser console shows what would be blocked) → `enforce`. The policy allows the app's own scripts and styles, Alpine.js (`'unsafe-eval'`), the one inline script by nonce, and form posts to `https:` (admin access hands a token to the customer's site).

Behind a proxy that terminates TLS, set `TRUSTED_PROXIES`, or Laravel sees plain HTTP and redirects in a loop.

The customer, operator and owner areas use separate guards; a session is regenerated at every sign-in and invalidated at sign-out.

## Queue workers

Two workers, both under a process supervisor. The backup worker has its own queue connection whose `retry_after` (transfer timeout + 600 s) is longer than any transfer, so a running transfer is never picked up a second time.

```ini
; /etc/supervisor/conf.d/wpcaregrid.conf
[program:wpcaregrid-default]
command=php /var/www/wpcaregrid/artisan queue:work database --queue=default --sleep=3 --tries=3 --backoff=60 --timeout=120 --max-time=3600 --memory=256
user=www-data
autostart=true
autorestart=true
stopwaitsecs=150
stdout_logfile=/var/www/wpcaregrid/storage/logs/worker-default.log

[program:wpcaregrid-backups]
command=php /var/www/wpcaregrid/artisan queue:work backups --queue=backups --sleep=3 --timeout=3660 --max-time=14400 --memory=512
user=www-data
autostart=true
autorestart=true
stopwaitsecs=3700
stdout_logfile=/var/www/wpcaregrid/storage/logs/worker-backups.log
```

| Queue | Jobs | Retry behaviour |
| --- | --- | --- |
| `default` | emails (activation, payment, invitations…) | up to 3 tries, 60 s apart; a duplicate email is the worst case |
| `backups` | `TransferBackup`: store a staged backup in storage and verify it | its own tries (`BACKUP_TRANSFER_TRIES`, back-off 60/300/900 s); idempotent (status guard; stored objects are not uploaded twice); at most one queued per backup; a transfer abandoned by a dead worker is handed over again by `backup:monitor`; a checksum mismatch marks the backup corrupt, never "verified" |

Connector jobs (backups, updates, restores, scans, admin access) are **not** queue jobs: the sites fetch them. They run once (UUID), are never replayed blindly, and stuck ones time out (`backup:monitor`, `security:monitor`, `admin-access:expire`). Stripe webhooks are processed in the request (signature, idempotent by event ID, in a transaction; Stripe retries on failure).

One `backups` worker transfers one backup at a time. Add workers only with enough staging disk and storage bandwidth.

Failed jobs: `php artisan queue:failed` (also counted on the owner System page and in `system:check`). Retrying a `TransferBackup` is safe (`php artisan queue:retry <id>`). Deploys must restart workers: `php artisan queue:restart` (they finish the current job first, which is why `stopwaitsecs` is longer than `--timeout`).

## Scheduler

Exactly one cron entry, on one server. On staging, the deployment script installs the root-owned wrapper and migrates the reviewed direct Artisan cron line on its first run. The resulting entry is:

```cron
# crontab -u www-data -e   (the same user as the workers)
* * * * * /usr/local/bin/wpcaregrid-scheduler >> /dev/null 2>&1
```

The wrapper takes a nonblocking shared `flock` on `/var/lib/wpcaregrid/scheduler.lock`, checks the persistent `/var/lib/wpcaregrid/scheduler-paused` marker and verifies that `bootstrap/cache/config.php` is readable before it starts Laravel. If a deployment holds the exclusive lock or the pause marker remains after an interrupted deploy, it logs a skip through syslog and exits without booting Artisan. If the config cache is unexpectedly missing outside a deployment, it logs an error and exits before Laravel can fall back to SQLite. The lock file is `deploy:www-data` mode `0660`; the root-owned wrapper is installed mode `0755`. `.env` remains `deploy:deploy` mode `0600` and is never read by the scheduler user. `php artisan schedule:work` in the foreground is for development. Every task is `withoutOverlapping()` and `onOneServer()`; the locks use the cache store (`CACHE_STORE=database`). Times are UTC (`config/app.php`), so "03:30" is 03:30 UTC. `system:check` reports the scheduler as NOT CONFIGURED until the first run records its heartbeat.

| Task | When | Purpose |
| --- | --- | --- |
| `connector:update-presence` | every 10 min | mark sites that stopped reporting in |
| `backup:schedule` | every 5 minutes | queue due scheduled backups per plan; does nothing unless `BACKUP_SCHEDULER_ENABLED` and the release gate allow it ([BACKUP_SCHEDULER.md](BACKUP_SCHEDULER.md)) |
| `backup:monitor` | every 10 min | time out stuck uploads, hand over lost/abandoned transfers, clean staging |
| `backup:retention` | daily 03:30 | report legacy per-plan retention candidates only; never deletes customer/provider backups |
| `backup:delete-after-service-end` | hourly (:40) | delete the stored backups of ended subscriptions after 30 days or longer (only with `BACKUP_SERVICE_END_DELETION_ENABLED=true`; [BACKUP_ENGINE.md](BACKUP_ENGINE.md)) |
| `privacy:expire-short-lived` | daily 03:50 | delete finished technical data (30 / 180 days), expired sessions and links, orders not paid within 90 days (only with `PRIVACY_SHORT_RETENTION_ENABLED=true`; [DATA_RETENTION.md](DATA_RETENTION.md)) |
| `privacy:close-ended-accounts` | daily 04:02 | close and anonymise accounts 90 days after the last contract (only with `PRIVACY_ACCOUNT_CLOSING_ENABLED=true`; [DATA_RETENTION.md](DATA_RETENTION.md)) |
| `platform:database-backup-expire` | daily 04:20 | delete platform database backups past their expiry date (only with `PLATFORM_DB_BACKUP_EXPIRY_DELETION_ENABLED=true`; [PLATFORM_DISASTER_RECOVERY.md](PLATFORM_DISASTER_RECOVERY.md)) |
| `admin-access:expire` | every minute | expire unused tokens and ended sessions |
| `security:monitor` | every 10 min | time out stuck scans |
| `security:schedule` | hourly | scheduled scans (only with `SECURITY_SCHEDULE_ENABLED=true`) |
| `compatibility:refresh` | every 5 min | read-only compatibility evidence refresh per website at most once per interval (only with `COMPATIBILITY_AUTO_REFRESH_ENABLED=true`; [CONNECTOR_COMPATIBILITY.md](CONNECTOR_COMPATIBILITY.md)) |
| `security:vulnerabilities:sync` | daily 04:10 | refresh the vulnerability feed (only when configured) |
| `withdrawals:send-pending` | every 10 min | queue withdrawal and termination receipts and Owner notices that were over the mail limit |
| `internal-plans:sync` | hourly | start PROBONO plans at their start date, end them at their end date |
| `offers:expire` | hourly | expire recovery offers whose validity passed, stop their unpaid Checkout Sessions |
| `system:scheduler-heartbeat` | every minute | proof for the System page that the scheduler runs |

## Mail

Transactional only (activation, welcome, payment confirmation and failure, subscription changes, operator/owner invitations).

Transports that work with the installed packages: **SMTP** (any provider's SMTP relay: `MAIL_MAILER=smtp`, `MAIL_HOST`, `MAIL_PORT=587` with STARTTLS or `465` with `MAIL_SCHEME=smtps`, `MAIL_USERNAME`, `MAIL_PASSWORD`) and **Amazon SES** (`MAIL_MAILER=ses` with the `AWS_*` keys; the AWS SDK is installed). SMTP password and SES access/secret values may be entered under Owner → Integrations; mailer selection and non-secret server settings remain in environment configuration. Laravel's `postmark` and `resend` API transports need packages that are not installed: the Owner page can store those API keys but they are not operationally consumed; use those providers through their SMTP relay. `MAIL_FROM_ADDRESS` must be on a domain verified at the provider with SPF and DKIM (and a DMARC record), or mail lands in spam or is rejected. Mailpit and `log` are development tools only. All mail is queued (`default` worker) and sent after the database transaction that triggered it commits. Links are built from `APP_URL` (also in the worker), so production mail never contains `localhost` links: `system:check` reports a local `APP_URL` in production as an error. Mail contains links, never passwords or tokens other than the single-use link itself. A failure is a failed job (visible on the System page) and a log entry. `MAIL_MAILER=log` writes mail to the log file and is reported as "not configured".

## Stripe (test mode first)

Keys may be supplied through the environment or replaced in Owner → Integrations. Owner-managed values are encrypted with `APP_KEY`, applied to the Stripe config at runtime, and never displayed after saving. `STRIPE_ALLOW_LIVE_MODE` remains a server-side safety switch; live keys are refused unless it is deliberately true.

Full procedure, price mapping, tax setting and troubleshooting: [STRIPE_TEST_MODE.md](STRIPE_TEST_MODE.md).

1. In the Stripe dashboard (test mode) reuse/create the two products, **WordPress** and **WooCommerce**, and configure all **48 recurring prices** (6 plans × 2 intervals × HUF/EUR/USD/GBP) exactly matching `config/pricing.php`:

   | Plan | HUF month/year | EUR month/year | USD month/year | GBP month/year |
   | --- | --- | --- | --- | --- |
   | WordPress Basic | 8 990 / 89 900 Ft | €49 / €490 | $49 / $490 | £49 / £490 |
   | WordPress Business | 18 990 / 189 900 Ft | €89 / €890 | $89 / $890 | £89 / £890 |
   | WordPress Secure | 28 990 / 289 900 Ft | €149 / €1 490 | $149 / $1 490 | £149 / £1 490 |
   | WooCommerce Basic | 14 900 / 149 000 Ft | €69 / €690 | $69 / $690 | £69 / £690 |
   | WooCommerce Business | 24 900 / 249 000 Ft | €99 / €990 | $99 / $990 | £99 / £990 |
   | WooCommerce Secure | 39 900 / 399 000 Ft | €159 / €1 590 | $159 / $1 590 | £159 / £1 590 |

   Monthly prices recur every month, annual every year (interval count 1).
2. Put the Price IDs into `STRIPE_PRICE_<PRODUCT>_<PLAN>_<INTERVAL>_<CURRENCY>` for each HUF/EUR/USD/GBP combination; the product IDs go in `STRIPE_PRODUCT_WORDPRESS` / `STRIPE_PRODUCT_WOOCOMMERCE`. Set `STRIPE_SECRET` (`sk_test_…`) and `STRIPE_KEY` (`pk_test_…`) in the environment or Owner → Integrations. Annual prices are exactly 10× monthly; these are fixed market prices, not live FX conversions.
3. Add a webhook endpoint `https://<APP_URL>/stripe/webhook` with these events: `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`, `checkout.session.expired`, `customer.subscription.created`, `customer.subscription.updated`, `customer.subscription.deleted`, `invoice.paid`, `invoice.payment_failed`. Set `STRIPE_WEBHOOK_SECRET` in the environment or Owner → Integrations.
4. `php artisan config:cache && php artisan pricing:verify-stripe` must print `ok` for all 48 prices (exists, active, TEST mode, recurring, exact amount/currency/interval, attached to the configured product). The Owner Pricing & Currencies page shows the per-price verification state; “Check prices in Stripe” runs the same check.
5. Test purchase with Stripe's test card. The account is created only when the signed webhook arrives; the success page alone never activates anything.

Without `STRIPE_SECRET` checkout refuses to start, `system:check` reports Stripe as NOT CONFIGURED, and the webhook answers 500 "not configured" (Stripe will retry).

Prices changed later in the owner area affect new checkouts only (docs/PRICING_ADMIN.md).

## Backup storage

Set `BACKUP_STORAGE=s3` or `sftp` (empty = backups unavailable, `local` = development only and reported as such).

**S3-compatible:** `BACKUP_S3_ENDPOINT` (empty for AWS), `BACKUP_S3_REGION`, `BACKUP_S3_BUCKET`, `BACKUP_S3_KEY`, `BACKUP_S3_SECRET`, optional `BACKUP_S3_PREFIX`, `BACKUP_S3_PATH_STYLE` as the provider requires, and `BACKUP_S3_ENCRYPTION_MODE`. The access/secret pair and SSE-C key can be set in the environment or Owner → Integrations; endpoint, region, bucket, prefix, path-style and encryption mode remain server configuration. The default `legacy` preserves `BACKUP_S3_SSE` (`AES256` by default). Explicit `sse-s3` uses `BACKUP_S3_SSE`; `sse-c` selects customer-provided-key encryption and ignores `BACKUP_S3_SSE` for encryption-header selection. `BACKUP_S3_SSE=AES256` does not select SSE-C. `none` sends no encryption header and is allowed in production only with `BACKUP_S3_ALLOW_UNENCRYPTED=true`, an explicit operator confirmation that the provider supplies at-rest encryption. For `sse-c`, the key must be exactly 64 hexadecimal characters encoding 32 random bytes. The key is not stored by the object-storage provider; losing it makes those backups unrecoverable. If Owner-managed, its database copy is encrypted with `APP_KEY`; keep a separate recoverable escrow copy. Never place it in source control, logs, or `.env.example`. Existing deployments keep their `BACKUP_S3_SSE` behavior in `legacy` mode. Use a private bucket and restrict credentials to the configured backup object prefix. The application needs object-level put, get, and delete; `HeadObject` is authorized by get. It does not list buckets or objects, create/delete buckets, copy, or tag objects. Where the service returns a native SHA-256 checksum it is used; otherwise objects are read back and hashed (`BACKUP_VERIFY_READBACK`).

SSE-C support is implemented in the current local code changes. CI validation for these changes is pending, and no real Hetzner Object Storage E2E validation has been performed. In particular, Hetzner `HeadObject` checksum behavior remains unverified; the existing SHA-256/readback verification contract has not been weakened.

**SFTP:** `BACKUP_SFTP_HOST`, `BACKUP_SFTP_PORT`, `BACKUP_SFTP_USERNAME`, a private key file (`BACKUP_SFTP_PRIVATE_KEY`, preferred) or password, `BACKUP_SFTP_ROOT`, and the **required** host key fingerprint `BACKUP_SFTP_HOST_FINGERPRINT` (`ssh-keyscan -t ed25519 host | ssh-keygen -lf -`, the `SHA256:…` part). An unknown host key is refused.

Storage credentials stay on this server: they are never sent to WordPress, never logged, never shown (the System page shows only "Configured"). Object names are `{website_uuid}/{backup_uuid}/…`, never customer names or URLs.

### Capacity

- **Staging:** every upload is written to `BACKUP_STAGING_PATH` (default `storage/app/private/backup-staging`) and removed once stored and verified; staged data of failed backups is removed after `BACKUP_STAGING_RETENTION_HOURS` (24) by `backup:monitor`. Size this disk for the largest site's full backup times the number of uploads that can run at once, with margin. `system:check` and the System page warn below `BACKUP_STAGING_MIN_FREE_MB` (20 GiB by default).
- **Object size:** `BACKUP_MAX_OBJECT_SIZE` (50 GiB default) caps one archive; larger uploads are refused.
- **Memory:** uploads, transfers and restores are streamed in chunks; a backup is never loaded into memory whole.
- **Large sites:** the connector splits the archive into chunks (`BACKUP_CHUNK_SIZE`, 4 MiB) and resumes interrupted uploads; the transfer worker's timeout (`BACKUP_TRANSFER_TIMEOUT`, 1 h) must cover storing and verifying the largest site.

#### WordPress PHP memory recommendation

The isolated WordPress PHPUnit backup run observed an out-of-memory failure with a 128M test-process limit. At 256M, the `BackupTest` class passed but the full suite failed; at 512M, the full suite passed with an observed peak of approximately 234 MiB. These measurements describe the local test runner and synthetic test workload. They do not establish 512M as a hard production minimum or measure every site's production backup workload. Keep the PHPUnit wrapper's process-only 512M override for test runs. Hosts using lower WordPress limits should verify representative backup and restore workloads on their own PHP and site configuration.

**Proposed follow-up:** include the effective WordPress PHP `memory_limit` in Connector health reporting and warn when it is below 512M. The warning should be advisory; the observed test-runner limit is not proof that backups cannot work below 512M. This health check is not implemented.

### Backups of WP CareGrid itself

The application database (customers, subscriptions, audit logs, backup records) needs its own nightly backup (e.g. `mysqldump --single-transaction`) to storage separate from the server, plus `.env` kept in a password manager. Not done by the application.

## Restore

Live restore is off (`BACKUP_RESTORE_ENABLED=false`) until the staging rehearsal in RELEASE_CHECKLIST.md is done. When on, it still requires a verified backup of the same website, an active connector with the restore capability, the typed confirmation, a verified safety backup of the current site first, and post-restore health checks (BACKUP_ENGINE.md). Restores can be partial if a site fails midway; the safety backup is the way back.

## Security configuration

- Malware rules ship with the connector (rule set `2026.10.1`, connector 0.4.2); severity and confidence are separate; scanners never confirm malware.
- Vulnerability data: `SECURITY_VULNERABILITY_SOURCE=wordfence` with a licensed feed (`SECURITY_VULNERABILITY_FEED_URL`, `…_KEY`), or leave `none` and tell customers vulnerability checks are not included; the UI then says "not configured", never "no vulnerabilities".
- Scheduled scans: `SECURITY_SCHEDULE_ENABLED=true` when wanted (frequency from the plan).
- Remediation stays off (`SECURITY_REMEDIATION_ENABLED=false`); the checklist before turning it on is in SECURITY_INCIDENTS.md.
- On customer sites: `define('WP_CAREGRID_QUARANTINE_DIR', '/path/outside/the/web/root');` in `wp-config.php` where the host allows it. The default location inside `wp-content` relies on deny files (Apache, IIS) and an unguessable directory name; nginx ignores `.htaccess`.

## Logging and monitoring

- `LOG_CHANNEL=daily` (or `stack` with `daily`), `LOG_LEVEL=info`; rotate or ship `storage/logs`. Logged: checkout and subscription changes, connector pairing and failures, every website event (backup, restore, update, security scan, remediation, admin access), owner changes (content, prices, operators, customers), sign-ins refused. Never logged: passwords, tokens, connector credentials, storage or Stripe secrets, pairing codes (tests check this).
- Health endpoint for the load balancer / uptime monitor: `GET /up`.
- `php artisan system:check --json` for monitoring (exit 1 on any ERROR, and in production on NOT CONFIGURED). It reads configuration and the database only; it never contacts Stripe or storage, so it is cheap to run every few minutes.
- Watch: failed jobs, the scheduler heartbeat, connectors not reporting in, failed backups (owner dashboard / System page).
- Silent stops (scheduler, queue worker, platform database backup, customer backup scheduler) are watched from outside by outbound heartbeat pings that are sent only while the condition holds; a missing ping alerts. Off until a URL is set in `.env`: [MONITORING_HEARTBEATS.md](MONITORING_HEARTBEATS.md).

## Updating a running installation

### Staging deployment

Use the reviewed deployment controller and its co-located `scripts/verify-release-ci.py` from the same exact merged primary commit on the staging VPS only (except for the temporary reviewed-branch pin described below). The controller source SHA is an independently reviewed tool version: update it and both file hashes whenever the controller or CI verifier changes. The deployment target has its own exact-SHA push-CI gate. Prepare the two files from a trusted local clone at the exact source commit, transfer them into a private staging directory, verify both SHA-256 values there, and run the controller as `deploy` with `/var/www/wpcaregrid` as its working directory. Do not run the controller from the application checkout: it resolves `verify-release-ci.py` relative to its own file, and the live checkout may have an outdated or missing verifier. The controller still reads the scheduler wrapper and post-deployment receipt writer from the application checkout at their documented stages.

The reviewed controller source commit is `53fa71dcd9e310ed6da868a1ad94ef40a631d0d1`. Its expected file hashes are:

- `scripts/deploy-staging.sh`: `56461f9f1ed552e9b7bc1a7e52d8d9c4fe0c0d6d496da1a9dd918e3ec22799ca`
- `scripts/verify-release-ci.py`: `1006cf134a1e4afe05267aa089d5e71445ff3d4901fda540af13f3df98038ecf`

This source SHA is in the reviewed change branch until that change merges. Use a
merge commit so the pinned SHA remains reachable; if the change is squash- or
rebase-merged, refresh this pin to a commit on the protected primary and
re-verify both file hashes before using the procedure.

`CONTROLLER_SOURCE_SHA` identifies only the commit used to extract the reviewed controller files. It is not the release target. At the later, separately approved deployment, set `DEPLOYMENT_TARGET_SHA` to the exact then-current primary-branch tip after its push CI has passed all six mandatory jobs, including the MySQL process-concurrency gate. Never default the target to `CONTROLLER_SOURCE_SHA`; the target may change when this documentation PR or other work merges.

On a trusted workstation with the controller source commit available, extract the Git blobs without checkout filters, then verify the local copies:

```sh
CONTROLLER_SOURCE_SHA=53fa71dcd9e310ed6da868a1ad94ef40a631d0d1
git cat-file -e "${CONTROLLER_SOURCE_SHA}^{commit}"
git cat-file blob "${CONTROLLER_SOURCE_SHA}:scripts/deploy-staging.sh" > deploy-staging.sh
git cat-file blob "${CONTROLLER_SOURCE_SHA}:scripts/verify-release-ci.py" > verify-release-ci.py
printf '%s  %s\n' \
  56461f9f1ed552e9b7bc1a7e52d8d9c4fe0c0d6d496da1a9dd918e3ec22799ca deploy-staging.sh \
  1006cf134a1e4afe05267aa089d5e71445ff3d4901fda540af13f3df98038ecf verify-release-ci.py \
  | sha256sum -c -
```

For the separately approved deployment preparation, create a new release-specific directory on staging. If the private parent already exists, verify that it is a real directory owned by `deploy:deploy` with mode `0700`; stop if it is a symlink or has different metadata. Create the SHA-named child with `mkdir -m 0700` so an existing path is never reused, transfer only the two verified files using the `caregrid-staging` SSH profile, then set ownership to `deploy:deploy`, mode `0700` on the controller and `0600` on the verifier. Verify the directory and file metadata, reject symlinks, and run `sha256sum -c` against the expected hashes before execution. Keep the directory private and remove it only under a separately approved cleanup step.

The target SHA is supplied separately at deployment time. The following guard intentionally stops if that separately approved exact current branch tip has not been provided; do not substitute the controller source SHA:

```sh
CONTROLLER_SOURCE_SHA=53fa71dcd9e310ed6da868a1ad94ef40a631d0d1
: "${DEPLOYMENT_TARGET_SHA:?Set this to the separately approved exact current primary-branch tip}"
[[ "${DEPLOYMENT_TARGET_SHA}" =~ ^[0-9a-f]{40}$ ]] || exit 2
cd /var/www/wpcaregrid
bash "/home/deploy/private-deploy-controller/${CONTROLLER_SOURCE_SHA}/deploy-staging.sh" "${DEPLOYMENT_TARGET_SHA}"
```

Forward deployment accepts only an exact 40-character SHA equal to the fetched tip of `claude/ecstatic-wozniak-oemyuf`. Before any backup or gate mutation, the controller requires a completed successful `push` run of `.github/workflows/ci.yml` attached to that exact SHA and verifies all six mandatory jobs, including the MySQL process/concurrency step. The check uses unauthenticated read-only GitHub API requests and fails closed on missing, in-progress, canceled, failed, rate-limited, malformed or oversized evidence. PR-head CI, a parent SHA, an ancestor, or a feature-branch run cannot authorize a forward deploy. The script serializes concurrent deploys, rejects dirty or untracked repository state, and never runs `git clean` or resets local changes. `.env` and `storage/` are deployment data, not release files.

A read-only inspection on 2026-12-01 found active repository ruleset `25300175`
requiring the same six contexts: Quality, the three PHP 8.4 WordPress Connector
contexts, Server PHP 8.5/MySQL, and Server SQLite/PHP 8.5. The ruleset was not
changed by this work; verify its current contents again before a future release.
This six-context check applies to forward deployment and recovery tools that use
the pinned verifier. Staging-next helper versions 1.4.6 through 1.4.11 and the
unversioned staging-next backend retain the retired seven-context list and are
frozen. No 1.4.12 successor is present; staging-next releases remain blocked until
a separately reviewed successor matches the current CI policy.

Rollback is a separate explicit operation, never an alternate forward-target mode:

The rollback command uses the same protected controller source directory as a forward deployment. Keep the rollback target distinct, and preserve the existing root-approved SHA-file requirement described below:

```sh
CONTROLLER_SOURCE_SHA=53fa71dcd9e310ed6da868a1ad94ef40a631d0d1
: "${ROLLBACK_TARGET_SHA:?Set this to the separately authorized rollback SHA}"
[[ "${ROLLBACK_TARGET_SHA}" =~ ^[0-9a-f]{40}$ ]] || exit 2
cd /var/www/wpcaregrid
bash "/home/deploy/private-deploy-controller/${CONTROLLER_SOURCE_SHA}/deploy-staging.sh" --rollback "${ROLLBACK_TARGET_SHA}"
```

The rollback target must be an ancestor of the currently deployed baseline and fetched authoritative branch tip, must have the same exact-SHA successful mandatory CI evidence, and must match the single SHA that a staging administrator previously placed in the root-owned `/var/lib/wpcaregrid/approved-rollback-sha` file (`root:root`, mode `0600`, exactly 40 lowercase hexadecimal characters plus newline). The deploy user cannot write that approval file. Updating it is a separate audited root/admin action after reviewing a known-good staging release. If the file is absent, unsafe, or mismatched, rollback is refused. Automatic code recovery after a failed deployment remains a separate fail-closed baseline-recovery path.

The current verifier requires six contexts. A rollback target whose successful
push run predates the PHP 8.5 SQLite gate or otherwise lacks any current context
will be refused; recheck the approved rollback SHA against the current verifier
before authorization. The current receipt writer records a configured six-check
count kept aligned with the verifier by test. A rollback to an older application SHA
may use that release's older receipt writer, so `mandatory_checks` in a historical receipt is
descriptive metadata; the exact CI job evidence accepted by the controller is
authoritative.

Before the first use, the staging HTTPS server block in `/etc/nginx/sites-available/wpcaregrid` must contain this gate inside the `staging.wpcaregrid.com` TLS server only:

```nginx
    if (-f /var/lib/wpcaregrid/deploy-maintenance) {
        return 503 "Staging deployment in progress.\n";
    }
```

Validate the Nginx configuration and reload it after adding the gate. Do not add this to a production server block. The script verifies the active configuration and probes that the gate returns HTTP 503 before it changes the release. The marker is stored under `/var/lib`, outside the web root, and persists through a reboot so an interrupted deployment remains closed rather than falling back to PHP-FPM.

The script then follows this order:

1. Verify staging identity, the protected `.env`, writable application directories, cron and active config cache. Acquire the staging deployment lock, then capture the current clean Git commit once as the immutable baseline. Check `/up`, the root page (200 or one same-origin 301 ending in 200), the guest Owner redirect and protected paths. Verify PHP 8.4, Composer 2, Node.js 22 and both Supervisor workers.
2. Fetch the authoritative staging branch, require the forward target to equal its exact tip (or validate the separately approved rollback target), and verify the target's exact-SHA push CI and mandatory job results. Only then recheck the baseline and create a new gzip-verified MySQL backup in `/home/deploy/private-backups`. Existing backups are never overwritten or removed. Automated snapshot pruning is intentionally disabled; define and approve a separate retention policy before enabling any cleanup. Recheck the baseline and then install or update the scheduler wrapper, confirming cron has invoked it before deployment proceeds.
3. Acquire the scheduler lock exclusively, wait for any already-running scheduler process to finish, and create the persistent scheduler pause marker. Then enable the Nginx 503 gate and Laravel maintenance mode. The scheduler pause prevents cron from booting Laravel while the config cache may be absent; the Nginx gate independently prevents web requests from reaching PHP-FPM.
4. Stop `wpcaregrid-default` and `wpcaregrid-backups` through Supervisor. Supervisor waits for each worker's configured graceful stop interval, allowing an in-progress job to finish before application files change.
5. Recheck that the live checkout still matches the pinned baseline, then check out the exact target SHA. Install Composer dependencies with `--no-dev`, verify PHP-FPM can read the Composer autoloader and PHP dependency files, build Vite assets, remove build-only `node_modules`, inspect whether target migrations are pending, and run migrations with `--force`.
6. Run `optimize:clear` and rebuild config, route, view and event caches while both the Nginx gate and scheduler pause are active. This also clears the scheduler heartbeat. Bootstrap config cache contains secrets, so bootstrap cache files are private to `deploy` and readable by `www-data` through per-file ACLs; group and other access is removed and checked. Compiled Blade views must be readable by PHP-FPM; the script resets prior default ACLs, reapplies the documented deploy/`www-data` entries, and verifies readability before and after the HTTP smoke. `.env` remains `deploy:deploy` mode `0600` throughout. Build or verify the immutable Connector package from the deployed source on every deployment; a same-version content mismatch fails closed.
   Git checkout runs under the script's restrictive `umask 077`. Immediately after checkout, and again after Composer/frontend generation, the script restores tracked regular-file modes from Git (`0644` for normal files, `0755` for executable scripts) and source-tree directory traversal to `0755`. It excludes private/runtime trees such as `storage/`, `bootstrap/cache/` and generated `public/build/`; Composer and frontend outputs use their own controlled build umask and checks. Before release, representative Laravel source, config, vendor autoload, Blade, and build-manifest paths plus every tracked PHP and shell source file are checked as `www-data` for readability and directory traversal. This prevents a successful Git checkout or later build step from leaving PHP-FPM unable to read source files without relaxing `.env` or runtime-cache permissions.
7. Bring Laravel out of maintenance mode while the Nginx gate remains active. Signal `queue:restart`, start both named Supervisor programs, and require each to be `RUNNING` with a new PID. After the new config cache and workers are verified, remove the scheduler pause marker and release the exclusive lock. The wrapper can then run the normal cron tick and restore the heartbeat while HTTP remains gated.
8. Verify migration status, scheduler availability and `system:check`. `application`, `database`, `queue`, `scheduler` and `safety` must be `OK`; any `ERROR` fails the deploy. Expected staging `WARNING` and `NOT CONFIGURED` integrations (for example Stripe, mail, connectors or backup storage) are reported but do not block deployment.
9. Remove the Nginx gate and test the HTTPS homepage, `/up`, the guest Owner authentication redirect, `/.env` and `/.git/config`; recheck worker states before marking the gate released. The script keeps its recovery flag active through these checks and reinstalls the gate before recovery if interrupted. Any failed HTTP, permission or worker check re-engages the gate and Laravel maintenance mode.
10. Write a machine-readable, mode-0600 receipt under `/home/deploy/private-backups/deployment-receipts/`. It records baseline/target/runtime SHA, verified workflow run ID and mode, UTC time, tool versions, lockfile hashes, migration/health result, Connector version/source/package hashes, and Vite manifest hash. It contains no `.env` values or credentials. The directory is deploy-owned operational evidence and is not itself release authorization; GitHub's exact-SHA API readback remains the authorization source.

The deployment is an in-place, single-node update. It provides a controlled 503 during code, migration and cache transitions, not zero downtime. The one-minute cron continues to invoke the scheduler wrapper; its shared lock and pause marker prevent any Laravel scheduler process from starting during the config-cache transition. Queue workers are stopped so jobs cannot execute against mixed code. The approach does not provide multi-node coordination or blue/green rollback.

The script exits non-zero on any failed command. Before a code switch, its exit handler tries to restore the still-current pinned baseline. After a code switch, it gates traffic and stops any restarted workers before code recovery. If no pending target migration was attempted, it restores the pinned baseline code, dependencies, assets, caches and private Connector package, then checks baseline health before reopening traffic. If a pending migration may have changed the database, or baseline restoration cannot be verified, it deliberately leaves the Nginx gate active and attempts to leave Laravel in maintenance mode; if Laravel cannot boot, the Nginx gate still returns the controlled 503. It prints the recovery marker path. It never runs an automatic migration rollback or database restore.

For a failed deployment, inspect the exact phase and logs first. Keep both `/var/lib/wpcaregrid/deploy-maintenance` and `/var/lib/wpcaregrid/scheduler-paused` in place until the code, production dependencies, database and caches agree. The kernel releases the `flock` automatically when the deployment process exits; the lock file itself is not a stale lock. The pause marker deliberately survives an interruption, so cron keeps exiting without booting Laravel until recovery is complete. Restore a known commit and its production dependencies, rebuild all four caches, verify critical `system:check` components and both workers, run `php artisan up`, then remove the scheduler pause marker and Nginx gate in that order only after the scheduler heartbeat and smoke checks are healthy. Do not remove either marker merely to test whether the site has recovered.

### Interrupted gated migration recovery

`scripts/recover-staging-deployment.py` is a narrowly pinned continuation for the interrupted staging release `ee3d29818ff1647d82087446dfaf017ca688cb77`. It is not a general deployment or gate-release command. Before any phase, it takes the normal deploy controller's existing nonblocking exclusive lock at `/home/deploy/private-backups/.deploy.lock`; if the lock is missing, unsafe, or busy, it stops without racing the controller. The read-only `recovery-readiness` phase reports independent fixed blocker codes without changing host state. Migration continuation accepts only the two reviewed Phase 2B migrations, and only after the exact application/tool CI evidence, protected backup and restore receipt, helper/runtime pins, closed HTTP gate, root-owned worker-disabled/scheduler-paused markers, FATAL_INERT proof, and recognized partial schema pass. FATAL_INERT requires each worker's exact `FATAL` status, PID output exactly `0` with a supported Supervisor result, and an independent process census finding no runtime consumers. The normal installer continues to require `STOPPED`; recovery does not reinterpret FATAL as STOPPED. A root-owned DBA attestation must establish that the MySQL instance is dedicated to staging, is not replicated or shared, and that the DBA-authorized temporary `log_bin_trust_function_creators=ON` window is active. Before finalization, a separate root-owned DBA attestation must confirm the original `OFF` value has been restored and independently verified. The controller never changes a MySQL global setting or grants database privileges. Each migration is invoked by its exact path, then its ledger state, schema, and three trigger definitions are checked before continuation; an already-completed migration is verified and not re-executed.

The interrupted deployment may lack `bootstrap/cache/config.php`. The recovery-only FATAL_INERT precondition therefore validates the protected `.env` without requiring a pre-existing Laravel config cache. Migration snapshots use Laravel bootstrap from `.env`. Finalization rebuilds the config cache and then requires it to exist as a regular, non-symlink file before it writes the release receipt. STOPPED-only normal deployment checks remain unchanged.

#### Recovery from inert Supervisor FATAL launcher failures

`recover-runtime-launcher` is a distinct, one-time recovery phase for the known launcher failure. It does not change the normal `php-runtime-install` or database-recovery contract: both continue to require Supervisor workers to be exactly `STOPPED`. This phase requires both workers to report exactly `FATAL`, both Supervisor PIDs to report `0`, the maintenance/worker-disabled/scheduler-paused markers to be valid, the configured Nginx gate to pass `nginx -t`, and the staging `/up` endpoint to return HTTP 503. A root-only process census rejects any matching application Artisan command, runtime launcher, queue consumer or scheduler process; it never prints process arguments. The existing Supervisor configuration must already satisfy the approved command/ACL contract. This phase does not edit it.

The only accepted launcher input is `/home/deploy/.private/wpcg-runtime-launcher-6d91e5e1.sh`, a deploy-owned regular file with mode `0600` in a deploy-owned `0700` directory, with the exact launcher SHA pinned in the helper. The helper writes a non-overwriting, root-only verified copy of the known previous launcher under `/var/lib/wpcaregrid/`, then uses the existing atomic, fsync-backed publisher to install the new launcher as `root:root 0755`. It invokes no Supervisor process-control command, does not reopen traffic, and does not alter workers, scheduler, queue or database state. Success returns a structured `FATAL_INERT` evidence record; FATAL remains FATAL. Refusal codes are propagated through the recovery controller from a fixed allowlist; malformed helper output is reduced to a generic fail-closed code. On any refusal the application remains gated. Migration recovery uses its separate FATAL_INERT proof and does not reinterpret the launcher's STOPPED-only installer contract. A failure after atomic publication keeps the corrected launcher installed and reports the failed postcheck; it does not restore the known-broken binary. No host execution is authorized by this code change; a separate Owner GO is required for launcher transfer/installation.

The `finalize` phase requires both migration entries, both complete table schemas, all six expected trigger definitions, the DBA restoration attestation, PHP 8.4 and Nginx preflight, Composer platform requirements, the marketing-only profile and gated health checks. It rebuilds application caches and checks the release while the site remains gated. It does not run `artisan up`, remove any marker, start workers, resume the scheduler, open the HTTP gate, or claim public acceptance. Only after successful verification does it write a mode-0600 receipt that records the deployed application SHA separately from the recovery-tool SHA and explicitly states `VERIFIED_GATE_CLOSED`. Gate release requires a separate Owner decision and the normal release checks. Any mismatch stops; failure handling attempts every approved fail-closed fence operation and verifies marker and worker state. It never drops partial tables, edits migration history, restores the database, or runs automatic migration rollback.

The least-privilege one-time SSH operator interface and its separate provisioning/DBA authorization gates are specified in [STAGING_RECOVERY_OPERATOR.md](STAGING_RECOVERY_OPERATOR.md). It is preparation only; account, key, SSH, sudoers, MySQL, or host changes require their own exact Owner GO.

This script is staging-specific. Production deployment remains a separately reviewed operation. Run the full read-only HTTP smoke test against the result when required: `php tests/smoke/http-smoke.php https://<APP_URL>`.

### Manual production update reference

For a separately approved production release, preserve the existing production procedure and take a protected database backup before migration. Run Artisan as the deployment user with the documented ACLs; keep `.env` mode `0600`, rebuild the config cache before reopening traffic, restart queue workers, and perform the health checks. The staging deployment script must not be pointed at production.

## Rollback

1. `php artisan down --retry=60`.
2. If the release added migrations and they must be undone: `php artisan migrate:rollback --step=<number of new migrations> --pretend` first, then without `--pretend`. Every migration has a working `down()` (full server CI migrates, rolls back and migrates again on MySQL 8.4; targeted SQLite regressions run separately), but rolling back drops columns and tables with their data. When in doubt, restore the dump taken before the update instead.

   **Data loss in owner-managed migrations.** Rolling back a release that contains these migrations destroys data that cannot be rebuilt from Stripe or from the code. The commercial migrations are documented in COUPONS.md, PROBONO.md and RECOVERY_OFFERS.md:

   | Migration | What its `down()` removes |
   | --- | --- |
   | `add_internal_plans_to_subscriptions` | **deletes every PROBONO / internal-plan subscription row** (they have no Stripe counterpart), then drops the internal-plan columns (`internal_plan`, dates, internal note, assigned-by) |
   | `create_recovery_offers_table` | **drops the `recovery_offers` table** with every offer, its scope, price, status and payment reference |
   | `add_owner_management_to_promotions` | drops the coupon duration, per-customer limit, internal note, Stripe coupon ID and creator columns, and turns `percent_off` back into a whole number (a fractional percentage such as 12.5 is rounded) |
   | `create_integration_credentials_table` | drops every Owner-managed encrypted integration credential; recover them only from a protected database backup plus the matching `APP_KEY` |

   A database backup is therefore **required before any rollback that includes these migrations**: the `mysqldump` from "Updating a running installation" taken immediately before the update is the one to keep. Do not run `migrate:rollback` for them without it. A payment already confirmed by Stripe for an offer is not undone by dropping the table; the offer record would be gone, so restore the dump if the offers must survive.
3. For a failed staging deployment, first inspect whether the script already restored its pinned baseline. If a migration or another unsafe condition left the Nginx gate active, follow the manual gated recovery sequence above using the recorded baseline SHA and protected backup as evidence; review migration effects before any code or database rollback. Do not rerun `scripts/deploy-staging.sh` through an active gate or remove the gate merely to make its preflight pass. A separately approved, healthy staging release can be deployed only with an explicit full target SHA. For production, use a separately reviewed recovery procedure that keeps requests gated while dependencies and all four caches are restored.
4. Restore database state only when required by the failed migration and only after reviewing the migration's `down()` behavior and the protected pre-deploy dump. Never run an automatic destructive rollback as part of deployment recovery.
5. Verify `system:check`, both queue workers, scheduler and the HTTP/security smoke checks before reopening traffic.

Stripe events that arrived during the downtime are retried by Stripe; connectors retry on their own.

## Staging: staging.wpcaregrid.com

Staging runs the same code and configuration as production would, against Stripe **test mode**, a real mail provider and real S3-compatible storage, with non-production WordPress sites. It is where PILOT.md's end-to-end test and the restore rehearsal run. It is **not** production: no real customers, no live payments.

### Server

Ubuntu 24.04 x86_64, 2 vCPU, 4 GB RAM, 80 GB SSD, public IPv4. DNS: an `A` record for `staging.wpcaregrid.com`. Firewall: only 22, 80 and 443 open (`ufw allow OpenSSH`, `ufw allow 'Nginx Full'`); MySQL listens on 127.0.0.1 only.

```sh
sudo add-apt-repository ppa:ondrej/php
# MySQL 8.4 LTS: add the MySQL APT repository (dev.mysql.com/downloads/repo/apt), select "mysql-8.4-lts"
# Node.js 22: add the NodeSource 22.x repository
sudo apt update
sudo apt install nginx mysql-server supervisor git unzip acl certbot python3-certbot-nginx nodejs \
  php8.4-fpm php8.4-cli php8.4-mysql php8.4-mbstring php8.4-xml php8.4-curl php8.4-zip php8.4-intl
# Composer 2: getcomposer.org/download (verify the installer checksum)
php -v && mysql --version && node -v && php -m | grep -Ei 'intl|zip|pdo_mysql|pcntl'
```

On 4 GB: `innodb_buffer_pool_size = 1G`, PHP-FPM `pm.max_children = 10`; the PHP settings from Server requirements above.

Database: `CREATE DATABASE wpcaregrid CHARACTER SET utf8mb4 COLLATION utf8mb4_unicode_ci; CREATE USER 'wpcaregrid'@'localhost' IDENTIFIED BY '<generated>'; GRANT ALL ON wpcaregrid.* TO 'wpcaregrid'@'localhost';`

Code: the repository is private; give the server a read-only GitHub **deploy key**, clone into `/var/www/wpcaregrid` as the deploy user, then follow First installation and the ACLs above.

### Staging `.env`

Production values from the table above, and:

| Setting | Staging value |
| --- | --- |
| `APP_ENV` | `production`. The application's production safeguards are tied to this value: `system:check` fails on missing configuration, debug / non-https `APP_URL` are errors, HSTS and connector HTTPS are on by default, admin access is handed over to `https` sites only. Staging must rehearse them; it is told apart by `APP_URL` and `APP_NAME` |
| `APP_NAME` | `"WP CareGrid Staging"` (shown in page titles and as the mail sender name) |
| `APP_URL` | `https://staging.wpcaregrid.com` |
| `APP_DEBUG` | `false` |
| `APP_LOCALE` | the language for visitors who have not chosen: `hu` or `en` (docs/LOCALIZATION.md). Everyone can switch; the choice is remembered in a cookie and, for customers, on their login |
| `LOG_CHANNEL` / `LOG_LEVEL` | `daily` / `info` |
| `MAIL_*` | the provider's SMTP relay; `MAIL_FROM_ADDRESS` on a verified domain (for example `staging@wpcaregrid.com`) |
| `STRIPE_*` | test-mode keys (`sk_test_…`, `pk_test_…`), the 48 price IDs and 2 product IDs (STRIPE_TEST_MODE.md), the staging endpoint's `whsec_…`, `STRIPE_ALLOW_LIVE_MODE=false` |
| `BACKUP_STORAGE` | `s3`, with endpoint, region, private staging-only bucket, credentials scoped to the backup object prefix (put, get, delete; no bucket listing required), prefix and provider-specific path style. Select `BACKUP_S3_ENCRYPTION_MODE` explicitly when changing from the legacy `BACKUP_S3_SSE=AES256` behavior. In `sse-c` mode the legacy `BACKUP_S3_SSE` setting is ignored; `BACKUP_S3_SSE=AES256` does not activate SSE-C. For Hetzner Object Storage use `sse-c` and a securely escrowed `BACKUP_S3_SSE_C_KEY`; no real Hetzner E2E has been performed and `HeadObject` checksum compatibility remains unverified. |
| `BACKUP_RETENTION_*` | set per plan before scheduled backups run for long (no default: nothing is deleted while unset) |
| `HTTP_CSP` | `report-only` |
| Safety switches | unchanged: `SECURITY_REMEDIATION_ENABLED=false`, `ADMIN_ACCESS_OPERATOR_FULL_ADMIN=false`, `BACKUP_RESTORE_ENABLED=false` (until the restore rehearsal) |

There is no application-level backup encryption key: archives are protected in transit by TLS and at rest by the selected storage encryption. With SSE-C, the key is not stored by the provider and is required for every read/restore; losing it makes associated backups unrecoverable. The key may be supplied through `BACKUP_S3_SSE_C_KEY` or Owner → Integrations, where the database copy is encrypted with `APP_KEY`. Escrow the SSE-C key independently and securely. `APP_KEY` signs sessions, cookies and activation tokens and encrypts Owner-managed integration credentials; keep a secure recovery copy with deployment secrets. Losing `APP_KEY` prevents decryption of those credentials, and changing it without re-encrypting the stored values makes them unusable. Recovery of Owner-managed values requires both the protected database backup and the matching `APP_KEY`; disaster recovery must preserve that pairing. Backups containing the `integration_credentials` table must be protected to the same standard as the key.

### nginx

The server block from Web server above with `server_name staging.wpcaregrid.com`, `root /var/www/wpcaregrid/public`, the certificate from `sudo certbot --nginx -d staging.wpcaregrid.com`, and one addition so staging is never indexed (the marketing pages say `index,follow`):

```nginx
    add_header X-Robots-Tag "noindex, nofollow" always;
```

Do not put HTTP basic authentication in front of the whole site: Stripe webhooks (`/stripe/webhook`) and connectors (`/api/v1/connector/…`) must reach it.

### Stripe (test mode)

Use the existing test sandbox (STRIPE_TEST_MODE.md): the same products and prices. **Coupons are not carried over.** They are managed in the Owner Admin (Owner → Coupons, [COUPONS.md](COUPONS.md)), and staging does not depend on a promotion code created by hand in the Stripe dashboard: the staging `promotions` table starts empty, and when the owner creates a coupon in the WP CareGrid Owner interface the application creates the matching Stripe coupon and promotion code itself (`PromotionGateway`, with the staging `STRIPE_SECRET`). A code that exists only in Stripe, or only from an earlier local test, is not accepted by the staging checkout; there is nothing to copy or sync. Create a **new** webhook endpoint `https://staging.wpcaregrid.com/stripe/webhook` with the twelve events and put its signing secret into the staging `.env`. Delete the temporary endpoint left from the local tunnel test. Every endpoint of a sandbox receives all of its events, so keep only staging's endpoint enabled while staging is in use (events for checkouts it did not create are ignored, but they clutter its logs).

### Staging checklist

The staging runtime remains PHP 8.4 until a separate, approved PHP 8.5 cutover is completed. Preserve PHP 8.4 packages and its shared FPM socket as the patched rollback path; do not infer staging migration from CI results.

1. Packages installed; `php -v` 8.4, `mysql --version` 8.4, `node -v` 22; `composer check-platform-reqs --no-dev`.
2. First installation done; `.env` per the table; caches built; ACLs set.
3. nginx + certificate; `https://staging.wpcaregrid.com/up` answers 200; `http://` redirects; `X-Robots-Tag` present; `sudo nginx -T 2>/dev/null | php artisan system:nginx-upload-limit -` ends with `NGINX_UPLOAD_LIMIT=PASS` (see [Upload limit for backup chunks](#upload-limit-for-backup-chunks)).
4. Supervisor running both workers (`supervisorctl status`); cron as `www-data`.
5. `php artisan system:check` exits 0: every part OK (scheduler after its first minute).
6. `php artisan pricing:verify-stripe`: ok for all 48.
7. Smoke test: `php tests/smoke/http-smoke.php https://staging.wpcaregrid.com`.
8. Owner created (`php artisan owner:user <email> --name="…"`); invitation email received through the real provider (not spam); link is `https://staging.wpcaregrid.com/…`.
9. PILOT.md end-to-end run, including the Stripe test purchase from `/pricing` with the webhook arriving at staging.
10. A manual FULL backup of a test site reaches the bucket and is **verified**; then the restore rehearsal (RELEASE_CHECKLIST.md) before `BACKUP_RESTORE_ENABLED` is reconsidered.
11. Nightly `mysqldump` of the staging database to storage off the server.
12. Scheduled commands of the owner commercial tools (`internal-plans:sync`, `offers:expire`):
    1. Registered: `sudo -u www-data php artisan schedule:list` shows both as `0 * * * *` (hourly) with a "Next Due" time.
    2. Scheduler heartbeat running: `php artisan system:check` shows Scheduler OK (heartbeat younger than 5 minutes), and the owner System page agrees.
    3. They run successfully: `sudo -u www-data php artisan internal-plans:sync` prints "Started 0, ended 0 internal plan(s)." and `sudo -u www-data php artisan offers:expire` prints "Expired 0 recovery offer(s).", both exit 0 (the numbers differ when a PROBONO plan or an offer is due). Then, once, during the first minute of an hour, `sudo -u www-data php artisan schedule:run`: both commands are listed as running and finish without an error. This is the same path cron uses.

## Continuous integration

`.github/workflows/ci.yml` runs on pushes to the development branch and on pull requests (never deploys):

- **quality:** no tracked `.env`/keys/databases, `composer validate`, PHP lint, Pint, `composer audit` (app and connector tests), `npm ci && npm run build`, plain `npm audit --audit-level=high` (the GHSA-fc5q-39xc-vjpf exception was closed 2026-11-18 after the advisory was withdrawn upstream; docs/SECURITY_EXCEPTIONS.md), gitleaks over the full history (`.gitleaks.toml`).
- **Laravel full server tests:** one PHP 8.5 lane runs against MySQL 8.4 LTS. It verifies the actual Laravel PDO driver and server version, runs the full strict PHPUnit suite, migrations and rollback, production cache build, S3/Moto and SFTP integration, system check, HTTP smoke, and the required MySQL process-concurrency gate. The full Laravel MariaDB lanes were removed because they did not establish MariaDB connections and are not the production database target.
- **Laravel SQLite regressions:** a separate PHP 8.5 gate verifies the actual PDO SQLite connection and runs selected Unit and Feature regressions without S3/SFTP services. It does not replace full server integration.
- **WordPress Connector:** customer-runtime compatibility is tested across PHP 8.2–8.5, WordPress 6.8 and 7.1, MySQL 5.7/8.0/8.4, and MariaDB 10.11 and 11.4 (the `mariadb114` fixtures are additive and not required checks). The required PHP 8.4 + WordPress 7.1 SQLite/MySQL/MariaDB contexts remain; Connector MariaDB 10.11 coverage is unchanged and independent of the Laravel server matrix.

The Linux CI run is the authoritative result for filesystem behaviour (permissions, symlinks); on Windows those few assertions are skipped with an explicit reason.
