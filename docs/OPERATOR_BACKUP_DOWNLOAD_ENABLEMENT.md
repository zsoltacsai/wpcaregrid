# Operator backup download: enablement and rollback runbook (internal)

**Internal. English. Not a customer document: nothing here is shown or promised to customers.**

Status: **prepared, nothing enabled.** This document was written with the evidence below from a local harness. It changes no
host, no flag and no permission. Turning the download on in production is a separate decision of the Owner and a separate,
reviewed change.

## What this is, and what it is not

The operator download ([BACKUP_ENGINE.md](BACKUP_ENGINE.md), "Operator support download") lets a **named staff member** download
the stored objects of a **verified** backup (files archive, database dump, manifest) so that staff can help with a restore by
hand ([OPERATOR_ASSISTED_RESTORE.md](OPERATOR_ASSISTED_RESTORE.md)).

- It is an **internal staff tool**. There is no customer route, page, text, e-mail or website event for it. The customer cannot
  see it, cannot ask for it through the product and is told nothing about it by the product.
- **No customer promise is built on it.** Launch has no customer-facing restore or download promise (Owner decision
  2026-12-08). Whether staff can help in a given case is a support decision, not a product feature. Do not mention it on the
  website, in pricing, in plan descriptions or in automatic messages. If a customer asks for a restore, the answer comes from
  [SUPPORT_PROCESS.md](SUPPORT_PROCESS.md), not from this runbook.
- It is **not a restore** and does not enable one: `BACKUP_RESTORE_ENABLED` stays `false`, no Connector job is queued, no
  safety flag changes. It is also not the customer download (`BACKUP_CUSTOMER_DOWNLOADS_ENABLED` stays `false`).
- Production data leaves the server through this path. That is why it has four independent switches (below), an audit row for
  every attempt, and a rollback in two parts: config changes stop **new** downloads, revoking the permission also stops a **running** one at its next block (see Rollback).

## The four switches (all must be on; any one off means "closed")

| # | Switch | Where | Effect when off |
|---|---|---|---|
| 1 | `BACKUP_OPERATOR_DOWNLOADS_ENABLED=true` (default off) | host `.env` | every request is refused `DOWNLOAD_DISABLED` (audited) |
| 2 | `backup_download` named in `PRODUCTION_OPERATOR_SURFACES` and the website UUID in `PRODUCTION_OPERATOR_WEBSITE_IDS` | host `.env` ([PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md)) | the release gate answers an empty 404; no button |
| 3 | operator permission `backups.download` (plus `backups.view`), granted per person with the confirmation box | Owner Admin → Operators | 403, audited as `operator.backup_download_refused` / `NOT_AUTHORIZED` |
| 4 | the operator's e-mail is in `PRODUCTION_OPERATOR_EMAILS` and the console itself is open | host `.env` | the console is closed for that person |

Names checked against the code on 2026-12-09: `config/backup.php` (`operator_downloads.enabled`, `max_concurrent`,
`block_size`, `lock_seconds`), `App\Operator\Permission::BackupsDownload` (`backups.download`, never in `standard()`),
`App\Owner\OperatorAccounts::CONFIRM_REQUIRED`, `App\Release\ProductionOperatorConsole::ACTION_SURFACES`
(`security_scan`, `backup_run`, `compat_check`, `backup_download`). Related, optional tuning (leave unset): 
`BACKUP_OPERATOR_DOWNLOAD_MAX_CONCURRENT` (default 2), `BACKUP_OPERATOR_DOWNLOAD_BLOCK_SIZE` (default 4 MiB, clamped 1 to 8 MiB).

## Prerequisites (all three must be done and recorded before step 1)

### A. Large objects stream with bounded memory: proven locally, to be repeated on the target host

Harness: `tests/Feature/Backups/OperatorBackupDownloadLargeObjectTest.php` (runs in the normal suite). It writes a synthetic
object of random (incompressible, encrypted-looking) bytes to local backup storage in 1 MiB steps, then downloads it through
the real route, controller and service with the shipped 4 MiB block size. The response body goes to a hashing sink, so the
measurement is the application's, not the test's. It asserts that every byte arrives in order with the right SHA-256, and
compares peak memory of a 16 MiB and a 256 MiB object.

```bash
# default size 256 MiB; prints the measured values
OPERATOR_DOWNLOAD_REPORT=1 vendor/bin/phpunit tests/Feature/Backups/OperatorBackupDownloadLargeObjectTest.php
# bigger object, and a hard cap proving the memory is not just "small enough"
OPERATOR_DOWNLOAD_LARGE_MB=320 OPERATOR_DOWNLOAD_REPORT=1 php -d memory_limit=96M -d opcache.enable_cli=1 vendor/bin/phpunit --filter OperatorBackupDownloadLargeObjectTest
```

Measured on the development machine (2026-12-09, PHP 8.6 CLI, local storage, no secrets involved):

| Object | Peak memory above start | Wall | CPU |
|---|---:|---:|---:|
| 16 MiB | +12.1 MiB | 0.97 s | 0.96 s |
| 256 MiB | +12.1 MiB | 15.3 s | 15.1 s |
| 320 MiB, run under `memory_limit=96M` with `opcache.enable_cli=1` (without opcache the framework alone needs more) | +12.1 MiB (passed) | 20.6 s | 20.2 s |

- **Memory does not grow with the object**: the same +12.1 MiB at 16 times the size, and a 320 MiB object passes under a
  96 MiB limit (the framework and the test already use about 65 MiB of that). Two 4 MiB blocks plus the 256 KiB output pieces
  are the whole working set; nothing is written to disk.
- **Throughput and CPU in this table are not a production estimate.** This development PHP build hashes SHA-256 at only about
  40 MB/s (`hash_update` micro-benchmark), so the transfer was CPU-bound at 16 MiB/s (about 60 s CPU per GiB). A normal
  PHP 8.5 package hashes an order of magnitude faster. **Measure the real binary on the host** before choosing between the
  shared and the dedicated pool (Prerequisite B):

  ```bash
  php -r '$b=random_bytes(4194304);$h=hash_init("sha256");$t=hrtime(true);for($i=0;$i<64;$i++)hash_update($h,$b);printf("sha256 %.0f MB/s\n",268.4/((hrtime(true)-$t)/1e9));'
  ```
- **Interruptions are clean** (same harness): a client that disconnects after 40 MiB of a 96 MiB object ends the stream at the
  next write, writes exactly one `operator.backup_download_interrupted` row (`CLIENT_DISCONNECTED`, byte count equal to what was
  handed to the response, size 96 MiB) and releases the per-operator lock and the global slot; the same operator can start again
  immediately. A storage failure in the middle ends as one `interrupted` row with `STORAGE_UNAVAILABLE` (the provider's message,
  which can contain an endpoint, is not recorded) and also frees the locks. The slots cap parallel downloads at two (a third
  is `DOWNLOAD_BUSY`) and are given back when streams end.
- **Not covered by the harness** (state it in the record, do not claim it): behaviour under a real PHP-FPM + nginx pair (the
  disconnect is simulated at the output boundary), a real S3 or SFTP provider with SSE-C, and a worker killed by
  `request_terminate_timeout` or a reload, where `finally` and shutdown functions may not run. A real HTTP rehearsal against a
  local fixture was done for the manual restore ([OPERATOR_ASSISTED_RESTORE.md](OPERATOR_ASSISTED_RESTORE.md), 40 MB archive);
  repeat with a **multi-hundred-MB real object on staging** with the target pool and nginx before production (step 0 below).

### B. PHP-FPM sizing and a dedicated pool for long downloads

Facts from the code:

- A download holds **one PHP-FPM worker for its whole transfer**.
- **Parallel downloads are capped at two**, regardless of how many operators exist: one per operator, and
  `BACKUP_OPERATOR_DOWNLOAD_MAX_CONCURRENT` (default 2) in total, as cache locks (`operator-backup-download:operator:<id>`,
  `operator-backup-download:slot:<n>`) with a 2 hour safety TTL (`lock_seconds` 7200). A third attempt is a fast `429`
  (`DOWNLOAD_BUSY`, `Retry-After: 60`) and an audit row, so it needs a free worker for a moment but never holds one.
- The **rate limit** `operator-download` (`AppServiceProvider`, checked 2026-12-09) is **2 per minute and 10 per hour per
  operator, 20 per hour per website**. It limits *starts*, not parallelism: it counts refused attempts too. The ceiling for
  parallelism is the lock cap, not the throttle. With the default 2 slots the worst case is **2 workers busy for hours**.
- The production pool today (`deploy/php-fpm-confinement/<version>/php-fpm/production/pool.d/wpcaregrid-production.conf`,
  the only pool): `pm = dynamic`, `pm.max_children = 10`, `memory_limit = 256M`, **`max_execution_time = 60` as
  `php_admin_value`**. `set_time_limit(0)` in the stream cannot lift an admin value, and on Linux (non-threaded PHP) the limit counts
  **CPU time**, not waiting. A download is CPU work (SHA-256, TLS, SSE-C) plus long idle waits, so what matters is the CPU
  per GiB measured above, not the duration.

Choice (decide with the measured SHA-256 MB/s `T` of the production binary):

| Option | Use when | What it costs |
|---|---|---|
| **1. Shared pool, nginx location only** | the largest object of the pilot site is small: roughly `size <= 0.5 * 60 s * T` (the half is a margin for TLS/SSE-C and streaming overhead; an estimate to confirm in the staging rehearsal) | worst case 2 of the 10 workers are busy for the length of a download, 8 remain for ordinary requests. A download over the CPU limit dies with `PROCESS_ENDED` and the shutdown audit row |
| **2. Dedicated pool + nginx location** (recommended before any large or growing site) | objects may exceed the estimate above, or nobody should have to reason about the 60 s limit | a new socket and pool. **This is a confinement change, not a config tweak**: see "Dedicated pool prerequisites" |

Sizing of the dedicated pool (template below): `pm.max_children = 4` = **2 streams (the lock cap) + 2 workers for the fast
refusals** (`429`, redirects with a flash message) and the odd retry; `pm = static` is not needed, `dynamic` with
`pm.start_servers = 1`. Memory per worker is about 12 MiB above a normal Laravel request (measured above), so `memory_limit =
128M` is generous; the worst case adds `4 * 128M` of address space to the 4 GB host's existing `10 * 256M` ceiling, which is
far below what is actually resident. `request_terminate_timeout = 7200` equals the lock TTL on purpose: a worker killed
at that point (no shutdown function runs) frees its slot at the same moment, so a stuck slot never outlives the kill by
more than the TTL. `request_terminate_timeout = 7200` also caps **every single download at 2 hours of wall clock**: an object needs
an average of `size / 7200 s` of end-to-end throughput (about 7 GB at 1 MB/s, 36 GB at 5 MB/s), including the operator's own link. A slower
transfer is killed (no shutdown function, so a lone `granted` row) and must be retried; plan large objects accordingly. `max_execution_time = 0` is safe here only because the pool serves exactly one route (nginx location
below) and `request_terminate_timeout` is the wall-clock bound. Raise `max_children` only together with
`BACKUP_OPERATOR_DOWNLOAD_MAX_CONCURRENT` (`max_children >= max_concurrent + 2`).

#### nginx location (both options)

Production already has a regex location for the operator allowlist (`location ~* ^/operator(/|$)`, see
[PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md), "nginx allowlist for `/operator`"). The download route
needs **its own location placed before it** (nginx picks the first matching regex location in file order). Two traps:
**the allowlist must be repeated** (a location does not inherit `if`/`return` from a sibling, so without it this location
would be reachable from the public internet) and **the PHP handling must be reproduced** (front controller, no
`try_files`). Keep the addresses on the host only, never in the repository.

```nginx
# Operator backup download (docs/OPERATOR_BACKUP_DOWNLOAD_ENABLEMENT.md). Matches ONLY
# POST /operator/websites/<uuid>/backups/<uuid>/download/(files|database|manifest).
# Must come BEFORE the general `location ~* ^/operator(/|$)` block in the production vhost.
location ~* "^/operator/websites/[0-9a-f-]{36}/backups/[0-9a-f-]{36}/download/(files|database|manifest)$" {
    # 1. The same source allowlist as the /operator block (a sibling's `if` does not apply here).
    if ($remote_addr !~ "^(<tailnet node>|<tailnet node>|<host public address>|127\.0\.0\.1|::1)$") {
        return 404;
    }
    # 2. Only the download POST is ever served here; the body is a CSRF form field.
    if ($request_method != POST) {
        return 404;
    }
    client_max_body_size 64k;

    # 3. A multi-GB response must not be buffered, cached, compressed or cut short by a proxy timer.
    #    (The application also sends X-Accel-Buffering: no.)
    fastcgi_buffering off;
    gzip off;
    # Time between two reads from PHP / two writes to the client, not the total. PHP reads and hashes a
    # 4 MiB block before it writes, so a slow storage read shows up as a gap; 300 s is far above that.
    fastcgi_read_timeout 300s;
    fastcgi_send_timeout 60s;
    send_timeout 300s;

    # 4. The same PHP handling as the main location (front controller, original REQUEST_URI).
    include fastcgi_params;
    fastcgi_param SCRIPT_FILENAME $realpath_root/index.php;
    fastcgi_param SCRIPT_NAME     /index.php;
    fastcgi_param DOCUMENT_URI    /index.php;
    # Option 1 (shared pool): the production socket the vhost already uses.
    # fastcgi_pass unix:/run/php/wpcaregrid-production-php8.5-fpm.sock;
    # Option 2 (dedicated pool): the download socket.
    fastcgi_pass unix:/run/php/wpcaregrid-production-download-php8.5-fpm.sock;
}
```

The method check is an `if ... return 404` placed **after** the allowlist `if` (both only return, so they are safe together). Do not use
`limit_except POST { deny all; }`: it answers non-POST requests with 403, and from a non-allowlisted source the allowlist `if` does not run
in that context, so the public would see 403 (a fingerprint) instead of the 404 the console policy requires. Variants such as a trailing
slash fall through to the general `/operator` block, which is allowlisted and answers 404 through the application gate. Verify the exact vhost with `nginx -t` and reload; the vhost is outside the release helper,
so record the diff in the operations log (as for the allowlist). The `Host` header stays `wpcaregrid.com` and no
`Forwarded`/`X-Forwarded-*` header is added.

#### Dedicated pool template (option 2)

Follows the existing pool file (`deploy/php-fpm-confinement/<version>/php-fpm/production/pool.d/wpcaregrid-production.conf`):
same user, same `open_basedir`, same `clear_env`. It is a **template, not an installed artifact**.

```ini
; wpcaregrid-production-download -- TEMPLATE (docs/OPERATOR_BACKUP_DOWNLOAD_ENABLEMENT.md), not installed.
; Serves ONLY the operator backup download location. Same FPM master, same AppArmor-confined unit and
; user as the main pool; install next to it as
; /etc/php/8.5/fpm-wpcaregrid-production/pool.d/wpcaregrid-production-download.conf (root:root 0644).
[wpcaregrid-production-download]
user = www-data
group = www-data
listen = /run/php/wpcaregrid-production-download-php8.5-fpm.sock
listen.owner = www-data
listen.group = www-data
listen.mode = 0660
; 2 streams (BACKUP_OPERATOR_DOWNLOAD_MAX_CONCURRENT) + 2 workers for the fast 429/redirect answers.
pm = dynamic
pm.max_children = 4
pm.start_servers = 1
pm.min_spare_servers = 1
pm.max_spare_servers = 2
; A worker that has streamed a multi-GB object is recycled; short-lived refusals add up quickly.
pm.max_requests = 50
; Wall-clock kill, equal to backup.operator_downloads.lock_seconds (7200): a killed worker runs no shutdown
; function, so its lock and audit row are settled by the TTL, never later than this.
request_terminate_timeout = 7200
clear_env = yes
catch_workers_output = yes
decorate_workers_output = no
security.limit_extensions = .php
php_admin_value[open_basedir] = /var/www/wpcaregrid-production/:/var/lib/wpcaregrid-deploy/production/shared/:/tmp/:/usr/share/zoneinfo/:/etc/ssl/certs/:/dev/urandom
php_admin_value[upload_max_filesize] = 1M
php_admin_value[post_max_size] = 1M
php_admin_value[memory_limit] = 128M
; The CPU-time limit (Linux) is what would kill a long hashing stream; the wall-clock bound is
; request_terminate_timeout above. Acceptable only because this pool serves one route.
php_admin_value[max_execution_time] = 0
php_admin_value[session.upload_progress.enabled] = 0
php_admin_flag[expose_php] = off
```

#### Dedicated pool prerequisites (the part that is not a config tweak)

The production FPM unit is AppArmor-confined with an exact socket path, and the environment contract fixes one production
socket name (`scripts/deployment_environment_contract.py`: `/run/php/wpcaregrid-production-php<version>-fpm.sock`). A second
socket therefore needs, as a **new, reviewed confinement version** under `deploy/php-fpm-confinement/` (never an edit of an
installed version, whose files are hashed):

1. `wpcaregrid-php-fpm-production` AppArmor profile: `rwk` on the new socket path (next to the existing line);
2. `wpcaregrid-nginx` AppArmor profile: `rw` on the new socket path;
3. the pool file above in `php-fpm/production/pool.d/`, the contract script and its tests accepting exactly that second socket
   for the download pool and no other, and the confinement acceptance matrix covering it;
4. the normal confinement install path (Gate 2 acceptance, complain mode first), not a hand edit on the host.

Until that package exists and is installed, **option 1 is the only available option**, and the objects it can serve are
limited by the CPU estimate above. Do not install the pool file by hand: with the profile unchanged, nginx is denied the new
socket and the unit may fail its start.

### C. This runbook

You are reading it. It has to be reviewed before step 1 and the checklist at the end filled in.

## Enablement steps (production; every step is its own change and cache rebuild)

Do not skip a step; do not combine steps 3 to 5 in one change. Production changes follow the usual release discipline
(Owner approval, jobs fence, configuration cache rebuilt as `www-data` under the build profile, helper preflight), as in
[PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md).

0. **Staging rehearsal first.** On staging, with the same nginx location and pool as planned for production: run the
   harness with the staging PHP binary, then download a real object of several hundred MB through the console with a
   browser. Record: peak worker RSS (`ps`/`systemd-cgls` on the FPM unit while it runs), wall time, the three audit rows,
   and one deliberately cancelled download (close the tab) giving an `interrupted` row and a freed slot (a new download starts).
1. **Owner decision recorded**: who may download (named staff, normally one or two people), for which website(s) (the pilot
   site), and that this stays internal. Add it to [PROJECT_STATUS.md](PROJECT_STATUS.md).
2. **nginx** (and the dedicated pool, if option 2): install the location above in the production vhost, `nginx -t`,
   reload. With **no application change yet**, the new path must still answer an empty 404 from a public address and from an
   allowlisted source (the application gate is closed): `curl -si -X POST https://wpcaregrid.com/operator/websites/<uuid>/backups/<uuid>/download/files`
   from a public address and from the allowlist. **Also `GET` and `HEAD` on the same path from a public address: both must be `404`**
   (never 403). Also re-run the existing `/operator` curl matrix: nothing else may change.
3. **Switch 1**: set `BACKUP_OPERATOR_DOWNLOADS_ENABLED=true` in the host `.env` (the literal `true`; the setting is
   listed in [PRODUCTION_ENV_TEMPLATE.md](PRODUCTION_ENV_TEMPLATE.md) among the safety switches). Rebuild the configuration cache. On its own this
   grants nothing: the surface is still closed, so the path still answers 404.
4. **Switch 3, the permission**: Owner Admin → Operators → the named person → tick **Download backup files (internal
   support)** and the **confirmation box** (the warning says it can download the stored backup files of any website). The
   production owner mutation `operators_manage` must be open for this. The permission is never part of the standard set,
   so nobody else has it. An audit row `operator.permissions_changed` (or `operator.invited` for a new account) records the grant. Check the operator list: only the intended
   person has `backups.download`.
5. **Switch 2, the surface**: set `PRODUCTION_OPERATOR_WEBSITE_IDS` to the pilot website UUID if it is not yet, and add `backup_download` to `PRODUCTION_OPERATOR_SURFACES`,
   e.g. `websites_read,backups_read,security_read,security_scan,backup_run,backup_download` (unquoted, no blanks, no repeats).
   Rebuild the configuration cache. The change bumps the operator session configuration: operators sign in again.
6. **Verify** (next section) before telling anyone it is available.

## Verification

1. `php artisan system:check --json` as the application user: `operator_console` is `OK` and lists `backup_download`.
2. Curl matrix, anonymous: `POST` to `.../download/files` for the pilot website answers `419` (CSRF: it reached the application),
   for another website `404`, from a public address `404`.
3. As the named operator, in the console: open the pilot website, **Backups**, a **verified** backup. Download the
   **manifest** first (small), then the **database** dump, then the **files** archive. For each: the saved file's
   `sha256sum` equals the `X-Backup-Object-SHA256` response header (browser dev tools) and the checksum in the backup's
   manifest. One download at a time; after two in a minute the third is `429` (wait one minute).
4. A second, different operator without `backups.download` gets no button and a `403` if the URL is posted by hand.
5. Cancel one download midway (close the tab): next section shows an `interrupted` row, and a new download starts at once.
6. During step 3: the FPM unit's journal has no new errors, ordinary pages (`/up`, the public homepage) answer normally while a large
   download runs (the point of the pool sizing), and memory of the download worker stays flat.

## What the log and the audit must show

All rows are in `admin_audit_events` (Owner-only; there is no page for them on production, so read them with a read-only SQL
query as for other audit checks). Never run an update.

```sql
SELECT id, created_at, actor_user_id, event, subject_key AS backup_uuid, data
FROM admin_audit_events
WHERE event LIKE 'operator.backup_download_%'
ORDER BY id DESC LIMIT 50;
```

| Situation | Rows |
|---|---|
| normal download | `operator.backup_download_granted` then `operator.backup_download_completed`, `data.bytes = data.size` |
| client closed the tab | `granted`, then `interrupted` with `code = CLIENT_DISCONNECTED`, `bytes < size` |
| object changed in storage | `interrupted` with `OBJECT_INTEGRITY_MISMATCH` (the last block was never sent: the file is short) |
| storage error | `interrupted` with `STORAGE_UNAVAILABLE` |
| worker hit the CPU limit, was reloaded | `interrupted` with `PROCESS_ENDED` (shutdown function) |
| permission removed or operator disabled during a download | `interrupted` with `NOT_AUTHORIZED` at the next block (read from the database on every block) |
| not allowed / not downloadable | `refused` with a fixed code (`NOT_AUTHORIZED`, `DOWNLOAD_DISABLED`, `BACKUP_NOT_DOWNLOADABLE`, `OBJECT_NOT_DOWNLOADABLE`, `DOWNLOAD_BUSY`, …) |

- **A `granted` row without a following end row** means the process was killed without running shutdown functions
  (`request_terminate_timeout`, OOM kill, power loss). The slot is freed by the lock TTL (2 hours) at the latest. Look at the
  FPM journal for that time.
- A throttle `429` and a 404 for a bad name or another website are **not** audit rows; they are in the nginx access log.
- The rows contain ids, the object kind, a fixed code and byte counts only: no keys, URLs, SSE-C material, credentials or provider error
  text. If any of that ever appears in a row or a log line, treat it as an incident ([INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md)).
- Review the rows weekly while the surface is open: every `granted` must correspond to a support ticket.

## Rollback

What stops what (from the code, `OperatorBackupDownloads::resolve()`): on every 4 MiB block only the **database** state is re-read:
the operator is active, still holds `backups.view` and `backups.download`, and the backup and object are still downloadable.
The flag (`BACKUP_OPERATOR_DOWNLOADS_ENABLED`), the surface and website lists and the pinned e-mails come from `config()`, which a
PHP process loads once; rebuilding the configuration cache does **not** change a request that is already streaming.

- **New downloads** are stopped by any of steps 1 to 3 below.
- **A running download** is stopped only by revoking `backups.download` (or disabling the operator) in Owner Admin: it ends at its
  next block with `NOT_AUTHORIZED`. Otherwise it runs to its end, the 2 hour `request_terminate_timeout`, or the CPU limit on the
  shared pool, unless the FPM worker is reloaded or killed (then the audit row may be missing, see above).
- **Urgent stop = step 3 together with step 1.** Do the permission revoke first or at the same time; it is the only effective
  mid-stream switch.

1. **Close the surface (seconds, no deploy)**: remove `backup_download` from `PRODUCTION_OPERATOR_SURFACES`, rebuild the
   configuration cache. The path answers an empty 404 for **new** requests. This also ends operator sessions (new epoch).
2. **Switch off the flag**: `BACKUP_OPERATOR_DOWNLOADS_ENABLED=false`, rebuild the cache (refusals `DOWNLOAD_DISABLED`).
3. **Revoke the permission** (also stops a running download at its next block): Owner Admin → Operators → untick **Download backup files**,
   or disable the operator. Unpinning the person's e-mail from `PRODUCTION_OPERATOR_EMAILS` or
   `PRODUCTION_OPERATOR_CONSOLE_ENABLED=false` stops new access only.
4. **Remove the nginx location and pool** (only after 1 to 3): `nginx -t`, reload; stop/remove the pool via the same confinement
   path it came in. Removing the location while the surface is open sends the route to the general `/operator` block, which still
   works, only without the unbuffered handling (long downloads then may be cut by default proxy buffers and timeouts).
5. **A stuck slot** (`DOWNLOAD_BUSY` with no download running, after a killed worker) frees itself at the 2 hour TTL. To free it
   earlier, with the Owner's approval, delete only the cache entries named `operator-backup-download:*` (cache store table `cache_locks` on the
   database driver). Do not clear the whole cache.
6. Downloaded copies on staff machines contain customer data: they follow [OPERATOR_ASSISTED_RESTORE.md](OPERATOR_ASSISTED_RESTORE.md)
   (kept as short as possible, deleted after the case, not copied elsewhere).

The rollback never touches backups, queues, the Connector or any customer-visible state.

## Checklist before step 3 (copy into the change record)

- [ ] Staging rehearsal done with real object of several hundred MB; numbers recorded (RSS, time, rows).
- [ ] `sha256` MB/s of the production PHP binary measured; option 1 or 2 chosen with the reason.
- [ ] nginx location installed and verified: public 404, allowlist unchanged, no new reachable path.
- [ ] (option 2) Confinement package with the second socket reviewed and installed; pool answers; ordinary requests unaffected during a large download.
- [ ] Named operators and website(s) decided by the Owner and written down.
- [ ] Rollback steps 1 to 3 rehearsed on staging (a running download ends at the next block after the permission is revoked; config changes only stop new ones).
- [ ] Nothing customer-facing mentions the download; support wording unchanged.
