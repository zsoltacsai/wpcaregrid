# Backup Engine

Backups of WordPress sites, stored off-site, verified before they count, with retention, backups required before updates, and the foundation for restores. It builds on the connector (see [CONNECTOR.md](CONNECTOR.md)): backups and restores are ordinary whitelisted connector jobs.

Scope: files, database and full backups; S3-compatible and SFTP storage; verification; retention; pre-update backups; restore with safety backup. Not included: malware scanning or removal, automated disaster recovery, browser-based functional tests.

## Architecture

```
WordPress (connector)                     WP CareGrid (Laravel)                         Storage
┌─────────────────────────┐   HTTPS   ┌──────────────────────────────────┐          ┌───────────────┐
│ BACKUP_* job            │──chunks──▶│ /api/v1/connector/backups/…      │          │ S3-compatible │
│  build locally (tmp)    │           │  BackupUploads → staging (0700)  │          │  or SFTP      │
│  tar.gz + sql.gz        │──finalize▶│  BackupManifest (strict)         │          │               │
│  SHA-256 while writing  │           │  queue: TransferBackup ──────────┼── put ──▶│ {site}/{bkp}/ │
│                         │           │   verify size + SHA-256 ◀────────┼─ check ──│               │
│ RESTORE job             │◀─ranges───│  content endpoint (restore only) │◀─ read ──│               │
└─────────────────────────┘           └──────────────────────────────────┘          └───────────────┘
```

- **The connector never sees storage credentials.** It uploads to WP CareGrid, which moves the data to storage. Storage credentials live in the server's `.env` only.
- **The server never sees database credentials.** The connector dumps the database locally. The `wp-config.php` copy in the files backup has the database user and password, and all keys and salts, removed.
- The backup domain only knows the `BackupStorage` interface.

| Server part | Where |
| --- | --- |
| Models | `Backup`, `BackupObject`, `BackupRestore`, `WebsiteEvent` (audit log) |
| States and types | `app/Backups/BackupStatus.php`, `RestoreStatus.php`, `BackupType.php`, `BackupReason.php`, `BackupObjectName.php` |
| Starting and settling backups | `app/Backups/BackupService.php` |
| Upload ingestion and manifest | `BackupUploads.php`, `BackupManifest.php`, `app/Http/Controllers/Api/V1/BackupController.php` |
| Store and verify | `app/Jobs/TransferBackup.php` |
| Storage | `app/Backups/Storage/` (`BackupStorage`, `S3Storage`, `SftpStorage`, `LocalStorage`, `StorageManager`, `ObjectKey`) |
| Policy, retention, deletion | `BackupPolicy.php`, `Retention.php`, `BackupDeletion.php` |
| Pre-update backups | `PreUpdateBackups.php` |
| Restores | `RestoreService.php` |
| Customer area | `app/Http/Controllers/Account/BackupController.php`, `resources/views/account/websites/{backups,restore}.blade.php`, `components/backups/summary.blade.php` |
| Commands | `backup:schedule` (every 5 min, gated), `backup:monitor` (10 min), `backup:retention` (daily), `backup:admin` |
| Settings | `config/backup.php` |

| Connector part | Where |
| --- | --- |
| Backup job | `includes/Jobs/Handlers/BackupHandler.php` |
| Restore job | `includes/Jobs/Handlers/RestoreHandler.php` |
| Files archive | `Backups/FilesArchiver.php`, `FilePolicy.php`, `TarWriter.php`, `WpConfigRedactor.php` |
| Database dump | `Backups/DatabaseDumper.php` |
| Upload and download | `Backups/Uploader.php`, `Downloader.php` |
| Restore safety | `Backups/BackupIndex.php`, `SqlImporter.php`, `TarReader.php`, `FileRestorer.php`, `PathGuard.php`, `Maintenance.php` |
| Local files | `Backups/TempDir.php`, `Sink.php`, `DiskSpace.php` |

## Backup types

| Type | Job | Objects |
| --- | --- | --- |
| `files` | `BACKUP_FILES` | `files.tar.gz` |
| `database` | `BACKUP_DATABASE` | `database.sql.gz` |
| `full` | `BACKUP_FULL` | both |

Every backup also has a `manifest.json`. Every backup belongs to exactly one website.

### What a files backup contains (policy `standard-1`)

- `wp-content/…`: all of `WP_CONTENT_DIR`, except:
  - caches: `cache`, `et-cache`, `litespeed`, `uploads/cache`;
  - upgrade leftovers: `upgrade`, `upgrade-temp-backup`;
  - other backup plugins' archives: `backup(s)`, `backup-db`, `updraft`, `ai1wm-backups`, `backups-dup-*`, `wpvividbackups`, `wp-snapshots`, `uploads/backwpup-*`;
  - logs: `*.log`, `error_log`, `wflogs`, `uploads/wc-logs`;
  - temporary and editor files: `*.tmp`, `*.temp`, `*.swp`, `.DS_Store`, `Thumbs.db`, `core.NNN`;
  - `.git`, `.svn`, `.hg` and `node_modules` folders;
  - the connector's own temporary directory;
  - files over 1 GiB (`wp_caregrid_backup_max_file_size`, a local filter).
- `root/.htaccess`, `root/.user.ini`, `root/web.config` and `root/robots.txt`, taken from the WordPress root.
- `root/wp-config.php`, with the database user and password, and the 8 keys and salts, replaced by `removed-by-wp-caregrid`. If any secret value would still be in the file (unusual syntax), the file is left out. The manifest records `wp_config: redacted | excluded | missing`.
- **Not included:** WordPress core (`wp-admin`, `wp-includes`, `wp-*.php`). Core is reinstalled for the version recorded in the manifest. Nothing outside the installation is included.
- **Symlinks are never followed.** They are counted as skipped (`skipped.symlinks`), like excluded, too-large and unreadable files.

### Restore file semantics

- The restore applies regular-file bytes and creates required directories for entries allowed by `standard-1`. It does not restore file ownership, group, mode, timestamps, ACLs, or extended attributes; new/replaced files use the Connector process defaults. Existing directories are not chmodded.
- Files created after the backup are preserved. Restore does not delete paths absent from the archive.
- Before the database swap, the Connector builds a path-guarded file plan. Existing regular files with the same SHA-256 and existing directories that need no guaranteed metadata change are `noop`; they are not rewritten and need no parent write permission. A differing or missing destination requires the corresponding write permission and fails preflight if unavailable.
- The plan is rechecked during file application. A path whose type or content changed since planning fails closed. Protected paths and symlinks remain outside the write path.

### Database backup

- Made locally, from a second connection that uses the credentials in `wp-config.php`, inside one consistent snapshot (`START TRANSACTION WITH CONSISTENT SNAPSHOT`).
- Covers tables with the site's table prefix only.
- Rows are read in batches of 500, so memory does not grow with table size.
- The output has one statement per line. INSERT values are only `NULL` or quoted strings. This is the grammar the restore accepts, nothing more.
- **Left out:** transients, and the connector's own options (credential, job records).
- Recorded in the manifest: engine (`mysql`/`mariadb`), server version, charset, table prefix, table and row counts, compression, size and SHA-256. No credentials.
- Needs MySQL or MariaDB. Without it, the connector does not advertise `backup_database`, `backup_full`, `restore_database` or `restore_full`.

## Format

Objects are stored under deterministic keys, `{prefix}/{website_uuid}/{backup_uuid}/`:

```
manifest.json
files.tar.gz      POSIX ustar (+ pax headers for long names), gzip
database.sql.gz   SQL as described above, gzip
```

- Gzip, not Zstandard: zlib is on practically every PHP host, and zstd is not. Without zlib, the connector writes uncompressed files and records `compression: none`.
- No shell tools are used. Archives are plain tar, readable with `tar -xzf`.
- Keys never contain customer names, URLs or internal IDs (`ObjectKey` refuses any other key).

### Manifest

```json
{
  "format": "wp-caregrid-backup/1",
  "backup_uuid": "…", "website_uuid": "…", "type": "full", "reason": "manual",
  "installation_id": "…", "connector_version": "0.2.0", "wordpress_version": "7.1.2", "php_version": "8.4.19",
  "created_at": "…", "completed_at": "…",
  "site": {"multisite": false, "table_prefix": "wp_"},
  "files": {"object": "files.tar.gz", "size": 16368941, "sha256": "…", "compression": "gzip", "format": "ustar",
            "file_count": 512, "uncompressed_size": 18489344, "policy": "standard-1", "wp_config": "redacted",
            "skipped": {"symlinks": 0, "too_large": 0, "unreadable": 0, "excluded": 3}},
  "database": {"object": "database.sql.gz", "size": 8775, "sha256": "…", "compression": "gzip", "engine": "mariadb",
               "server_version": "10.11.14-MariaDB", "charset": "utf8mb4", "table_prefix": "wp_", "tables": 12, "rows": 154,
               "excluded": ["transients", "connector_state"]},
  "total_size": 16377716,
  "checksums": {"algorithm": "sha256", "files.tar.gz": "…", "database.sql.gz": "…"}
}
```

The connector's manifest is validated key by key (`array:` whitelists, formats, enums). Unknown keys are refused, so no password, token, license key or site data can end up in it. Sizes and checksums must match the objects actually received.

## Upload

| Request | Purpose |
| --- | --- |
| `GET /api/v1/connector/backups/{uuid}/objects/{files\|database}` | Resume point: `received_bytes`. |
| `PUT …/objects/{name}?offset=N` | One chunk as the raw body, with `X-Chunk-SHA256`. At most 8 MiB (4 MiB by default). |
| `POST …/objects/{name}/complete` | `{size, sha256}`. The server hashes the staged file and compares. On mismatch it discards the file (`CHECKSUM_MISMATCH`) and the connector uploads it once more. |
| `POST /api/v1/connector/backups/{uuid}/finalize` | `{manifest}`. The backup becomes `uploaded` and `TransferBackup` is queued. |

- **Resuming:** a chunk must start at `received_bytes` (`409 OFFSET_MISMATCH` returns `expected_offset`), and offset 0 restarts the object.
  - The connector retries temporary failures 6 times with backoff, then fails the job (no endless loops).
  - If the process dies while uploading, the next poll resumes the upload from the server's offset. It never builds the backup again: the job's payload and local files are kept for this (`ResumableJob`), and the files are re-hashed first.
- **Scope and rate limit:** every request is scoped to the connector's website (another website's backup is `404`), and limited to 600 per minute per connector.
- **Memory:** nothing is ever loaded whole. Chunks are streamed to disk and hashed as they arrive. Staged files are `0600` in `0700` directories under `storage/app/private/backup-staging`.

A 2 GB site needs neither 2 GB of PHP memory nor a 2 GB request.

## Verification

`TransferBackup` stores every object, then checks every object again in storage:

| Storage | Check |
| --- | --- |
| S3, objects ≤ `multipart_threshold` | Uploaded in one `PutObject` with `ChecksumSHA256`: S3 recomputes it and rejects a mismatch (`BadDigest` → corrupt). Verification reads the checksum back (`HeadObject`, `ChecksumMode=ENABLED`) and compares; nothing is downloaded. |
| S3, larger (multipart) | S3 only has a checksum of part checksums, so the object is streamed back and hashed. |
| SFTP | SFTP has no checksum command: size check (`stat`), then streamed read-back in 8 MiB pieces. |
| Any S3 service that does not return `ChecksumSHA256` | Read-back. |

- **Status:** a backup is `verified` only when every object passed. The customer only sees "Verified" in that case; every other state is neutral or red.
- **Read-back switch:** `BACKUP_VERIFY_READBACK=false` turns read-back off. Objects that then cannot be checked fail as `VERIFICATION_UNAVAILABLE`, never as verified.
- **Mismatch:** a wrong size or checksum marks the backup `corrupt`. Its unusable objects are deleted and the record is kept.
- **Re-check later:** `backup:admin verify {backup}` re-checks a stored backup.

## States

```
Backup:  queued → running → uploading → uploaded → verifying → verified → expired | deleted
                  └──────────────┴──────────┴──────────┴→ failed      verifying → corrupt
         verifying → uploaded (storage unavailable, retry)             verified → verifying (re-check)

Restore: awaiting_safety_backup → queued → restoring → restored | needs_attention | failed
         restoring → recovery_queued → recovering → recovered | recovery_failed
         restoring | recovery_queued → manual_recovery_required
         awaiting_safety_backup → failed (safety backup not verified) | cancelled
```

- **Transitions:** `Backup::transitionTo()` and `BackupRestore::transitionTo()` refuse any transition not listed above.
- **Monitoring:** `backup:monitor` fails backups stuck unfinished for 6 hours (`BACKUP_TIMED_OUT`), re-dispatches lost transfers, hands over transfers abandoned in `verifying` by a dead worker (after the transfer timeout + 15 minutes; stored objects are not uploaded again, everything is verified again), and removes staged data of failed backups after 24 hours.
- **Transfer queue:** `TransferBackup` runs on its own queue connection `backups` (config/queue.php) whose `retry_after` is `BACKUP_TRANSFER_TIMEOUT` + 600 s, so a transfer that is still running is never picked up by a second worker. At most one transfer per backup is queued (`ShouldBeUnique`). Worker: `php artisan queue:work backups --queue=backups --timeout=3660` (docs/DEPLOYMENT.md). With the `sync` queue (tests, local development) it runs inline.
- **Storage outages:** 3 attempts (retries after 1 and 5 minutes), then the backup fails as `STORAGE_UNAVAILABLE` ("Remote storage unavailable" for the customer).
- **Connector-side files:** temporary files are removed after upload or failure. Leftovers of jobs that are not running are removed after 6 hours.

## Policy, schedule, retention

`BackupPolicy::for($website)` decides:
- eligibility (plan, active subscription, storage configured);
- frequency (from the plan in `config/pricing.php`);
- type;
- retention;
- storage;
- whether manual backups, pre-update backups and restores are allowed.

Business rules never live in the connector.

| Plan | Frequency |
| --- | --- |
| WordPress Basic / Business / Secure | monthly / weekly / daily |
| WooCommerce Basic / Business / Secure | weekly / daily / daily |

- **Scheduling:** `backup:schedule` runs every five minutes, is off by default and is gated by the release profile; one scheduled backup per website and window (`daily:2026-09-25`, `weekly:2026-W39`, `monthly:2026-09`, UTC; retries after a failure use `...#2`, `#3`). Full behaviour, switches and the off-host storage checklist: [BACKUP_SCHEDULER.md](BACKUP_SCHEDULER.md).
- **Legacy retention** values may be supplied through `BACKUP_RETENTION_{PRODUCT}_{TIER}_COUNT` / `_DAYS`, but are comparison inputs only. `backup:retention` reports the points those values would select; it never changes backup state or deletes customer/provider objects. New verified backups do not receive an expiry from these values. The future commercial GFS policy and any separately authorized deletion executor are not part of this legacy command.
- **Manual backups** ("Backup now"): only for the website owner with an active plan and a connected site. At most one in progress, and one per 60 minutes (`BACKUP_MANUAL_COOLDOWN_MINUTES`). Always queued; never run inside the web request.

## Pre-update backups

```
update requested → plan requires a backup (BACKUP_PRE_UPDATE_REQUIRED, default on)
  → full backup (reason pre_update) → update job "waiting" (never delivered)
  → backup verified → update queued with backup_uuid → update → health check
  → backup failed/corrupt → update failed: BACKUP_REQUIRED_FAILED
```

- **Link to the update:** the backup records `update_job_id` and `update_target` (kind, identifier, previous version). The update job records `backup_id`.
- **What the customer sees:** "Protected by backup" in the website's activity.
- **What the connector reports:** `backup: {status: verified_by_server, backup_uuid}` when a backup protects the update, or `{status: none}` when none was required.
- **Unavailable backup:** if a backup cannot even start (no storage, old connector), the update is not run.

## Restore

A restore always names one verified, unexpired backup of the same website, and a scope: `files`, `database` or `full`. A `files` backup can only restore files, and a `database` backup only the database. The newest backup is never picked implicitly.

1. **Request** (customer confirmation page, or `RestoreService`). The server checks:
   - the backup belongs to the website, and the website to the customer;
   - the plan allows restores and the backup is verified and not expired;
   - the connector is active and reporting in now (not stale), and advertises `restore_{scope}` and `backup_full`;
   - no other restore is running;
   - the customer typed the website address and ticked "I understand".
2. **Safety backup:** a full backup of the current site (reason `pre_restore`). Nothing is restored unless it is verified; there is no override.
3. **`RESTORE` job:** `{restore_uuid, backup_uuid, scope, objects: [{name, size, sha256}]}`. The connector:
   - refuses backups it did not make: the UUID and checksums must be in its local `BackupIndex`, so a compromised server cannot push data;
   - downloads each object in ranges through WP CareGrid. Each range is checked against `X-Chunk-SHA256` and the whole file against its SHA-256. Downloads are only allowed while this connector's restore of that backup runs, and only for objects in its scope;
   - **files:** unpacks the whole archive into a private staging directory first. Only regular files and directories are accepted; links, devices, `..` or absolute paths reject the archive before anything live is touched;
   - **database:** validates every line against the dump grammar and loads it into temporary tables (`cgr…_`). Anything else is refused (`SELECT`, `LOAD_FILE`, `FEDERATED`/`CONNECTION`, `DATA DIRECTORY`, other databases, tables without the site prefix, `GRANT`, `SET GLOBAL`, …). The live site keeps running meanwhile;
   - **maintenance mode:** WordPress's `.maintenance` is turned on for the critical part only;
   - **swap and copy:** one atomic `RENAME TABLE` for all tables, then the connector's own options (credential, jobs, backup index) are put back, so a restore never disconnects the site. Files are copied into place, never through a symlink or outside `wp-content`/the root. `wp-config.php` and the connector plugin are never overwritten;
   - **turning maintenance off,** in four ways: a `finally` block, a shutdown function, WordPress's own 10-minute expiry, and a cleanup at the next poll. Only a `.maintenance` file the connector created is removed;
   - **post-restore checks:** WordPress files are present, the database answers and has `siteurl`, the WordPress version is readable, and the active theme exists. Then the health checks run (home page, REST API, theme, plugin loading).
4. **Result:**
   - `restored` only if the post-checks passed and health is not critical;
   - `needs_attention` if the restore ran but the checks found problems;
   - `failed` for an explicitly reported failure before destructive changes;
   - `recovery_queued` when the Connector confirms destructive changes began and a single compensating full restore from the linked verified safety backup is safely queued;
   - `recovering`, followed by `recovered` or `recovery_failed`, for that compensating restore;
   - `manual_recovery_required` if the destructive boundary is unknown, the safety backup is no longer eligible, a recovery was already attempted, or safe automatic recovery cannot be queued. The system never guesses that an ambiguous failure was harmless.

   The original failure code/stage and the recovery outcome are retained separately on the same restore record. The automatic compensation is limited to one attempt and is never recursive. Source and safety backup artifacts remain protected from deletion while recovery is active or operator recovery is required. Every phase is in the audit log (`restore.queued`, `restore.recovery_requested`, `restore.recovery_started`, `restore.recovery_completed`, and `restore.manual_recovery_required`, alongside the original request/start/failure events).

- **Feature flag:** live restores are off by default (`BACKUP_RESTORE_ENABLED`, read strictly: only `true`, `1`, `on` or `yes` enable it; `off`, `no`, `disabled`, empty or any unknown value keep it off). While they are off, the customer area says restores are handled on request.
- **Known limits:**
  - files added after the backup stay in place;
  - a confirmed post-mutation failure now queues one compensating full restore from the pre-restore safety backup. If that compensation fails, or the Connector cannot prove whether destructive work began (for example, a process interruption during the database swap), the restore is marked for manual recovery and both artifacts are retained. Automatic recovery is bounded, not a substitute for operator recovery procedures.

## Security

- **Storage credentials** are in the server's `.env` only.
  - They never appear in job payloads, responses, logs, customer pages or exceptions: provider errors carry an error code only.
  - SFTP requires a pinned host-key fingerprint.
  - S3 encryption mode is `BACKUP_S3_ENCRYPTION_MODE` (`legacy` by default, preserving `BACKUP_S3_SSE=AES256`; explicit `sse-s3`, `sse-c`, and `none` modes are available). In `sse-c` mode, `BACKUP_S3_SSE` is ignored for encryption-header selection; `BACKUP_S3_SSE=AES256` does not activate SSE-C. SSE-C uses `BACKUP_S3_SSE_C_KEY`, exactly 64 hexadecimal characters for 32 random bytes. The provider does not store this key; losing it makes encrypted backups unrecoverable. Securely escrow it outside the server and repository. Escrow and recovery-test procedure (including `scripts/key-custody/verify-backup-key.php`): [OWNER_KEY_CUSTODY.md](OWNER_KEY_CUSTODY.md). `none` is only appropriate when encryption is supplied by another layer and requires `BACKUP_S3_ALLOW_UNENCRYPTED=true` in production.
- **Connector jobs carry logical identifiers only:** backup UUID, reason and chunk size. There are no paths, URLs or credentials, and unknown payload keys are refused on both sides.
- **Tenant isolation:**
  - backups, uploads, downloads and restores are scoped to the authenticated connector's website, and to the customer's own websites through `WebsitePolicy` and scoped route bindings;
  - another tenant's backup is "not found";
  - a revoked connector cannot upload (`401`).
- **Deletion** exists only through `backup:admin delete` and the deletion after the service ends (below). `backup:admin` can never delete the only verified backup. A held backup, or one a restore or update depends on, cannot be deleted on either path. Metadata is always kept. Customers have no delete route.
- **Deletion after the service ends** (`backup:delete-after-service-end`, hourly, **off unless `BACKUP_SERVICE_END_DELETION_ENABLED` is exactly on**; `ServiceEndRetention`, `BackupDeletion::removeAfterServiceEnd()`):
  - Due: the website's subscription is `canceled` or `incomplete_expired` and its `ended_at` is at least 30 days old. An active RET-04 policy or the Owner's "post-service days" (Owner Admin → Backup policies) can only lengthen this. Past due, unpaid and paused subscriptions, and ended ones without an end date, are never deleted.
  - It removes every stored backup, the last verified one too. Switch, end and time are checked again under lock for each backup; platform recovery mode stops it.
  - A returning customer keeps them: buying or assigning a plan for the same address moves the website to the new subscription (`ReattachWebsite`). Longer post-service days belong to the old subscription: set them again on the new one. While the customer has a running subscription without a website, nothing of theirs is deleted and System asks for attention.
  - At most 25 backups per run; it stops after three failures, and the next run starts with those not tried yet, so failing ones cannot block the rest. Nothing is marked deleted before the objects are read back as absent.
  - A customer asks for the backups in the 30 days: raise the post-service days, then hand them over with the operator download.
  - Owner Admin → System, "Backups of ended subscriptions", asks for attention when something is more than two days late, also while the switch is off.
  - An object recorded as stored must be seen in storage once before its first deletion (not for a corrupt backup, whose objects were already removed). If it is missing (another bucket or prefix is configured), the backup is not marked deleted and System asks for attention. If the objects are truly lost, nothing clears this by itself: settle it by hand and record why.
  - Absence is checked on the live keys only. Parts of an interrupted large upload are not seen either: the bucket needs a rule that aborts incomplete uploads. If the bucket keeps versions or has Object Lock, old versions remain: check both before switching it on.
  - The time counts from `ended_at`, as in the terms. The account closure preview counts from the later of that and the backup's completion, so it can show a later date.
  - Not covered: a website without a subscription; a subscription that stays unpaid without ending (set Stripe to cancel it); GFS cleanup during a running subscription.
- **Audit log** (`website_events`):
  - backup events: requested, started, uploaded, verified, failed, corrupt, expired, deleted;
  - restore events: requested, started, completed, failed;
  - `update.blocked`.

  Entries carry codes and sizes only.

### Customer object downloads — Phase A (default off)

`BACKUP_CUSTOMER_DOWNLOADS_ENABLED` defaults to `false`. Phase A provides only the authenticated backend; it adds no customer UI, recovery archive, offboarding grace, retention hold, deletion scheduling, or restore entitlement. Do not enable it until the separately required M12 privacy/retention review and Owner rollout approval are complete.

The customer session must own the website, and the backup/object are resolved through that website. Only verified objects belonging to a verified, unexpired, retained backup can be requested. The route accepts only the fixed object names (`files`, `database`, `manifest`); provider names, storage keys and URLs come exclusively from server-side records. A download request creates or reuses a short-lived, revocable grant bound to user, customer, website, backup, object, storage provider, canonical key, expected size and SHA-256. A background backup-queue job streams the object once in bounded chunks, checks its full byte count and SHA-256 against the already verified object record, and stores only encrypted per-block SHA-256 fingerprints in the grant. No backup copy is created.

Each content request requires one bounded HTTP `Range` header of at most 8 MiB. Fingerprint validation reads the complete aligned edge blocks. If `R` is the requested range length and `B` is the configured fingerprint block size, the aligned provider read is bounded by `min(object_size, R + 2 × (B − 1 byte))`: both partial edge blocks can add data. The code refuses `R` or `B` above 8 MiB; the conservative maximum under those limits is therefore at most 24 MiB minus 2 bytes, capped by the object size. During validation, the aligned read plus either one fingerprint block or the requested-range slice are simultaneously retained, so application payload strings are conservatively bounded by `aligned_read + max(B, R)` (at most 32 MiB minus 2 bytes under the code limits), excluding PHP runtime and storage-SDK internal overhead. The returned HTTP body remains at most the requested 8 MiB range. Regression coverage requests two bytes across a block boundary and verifies that both full edge blocks are read and validated.

After the complete aligned block(s) have been checked against the encrypted fingerprints, this content-addressed check binds both S3 and SFTP reads to the exact bytes that passed the full SHA-256 preparation scan. A later provider read may come from another physical version, but no bytes are returned unless they match those fingerprints. Missing, changed, truncated or unavailable objects fail closed. Requests require the normal authenticated customer session; the grant UUID is not a bearer credential. Rate limits apply per grant creation and per content request. The `bytes_served` counter and byte-count audit field mean bytes submitted to PHP's response output by the server; they are not an acknowledgement that the remote client received the bytes. Interrupted responses are recorded as interrupted, never completed. Customer-download lifecycle and refusal events use structured application logs with fixed event codes, actor/site/backup identifiers, fixed object names and byte counts only; they do not contain storage keys, provider URLs, checksums, credentials or provider exception text. Download lifecycle entries are not added to `website_events` in Phase A, so the customer-visible audit timeline and its translations are unchanged.

The endpoint intentionally supports one range per request; clients resume by requesting the next range with the same unexpired grant. It never serves an unbounded whole-object response. The background scan can take up to the configured preparation timeout; a preparation grant expires after one hour and a ready grant after ten minutes. The encrypted block-hash manifest is transient grant data and is cleared on revocation or preparation failure. Database backup/restore and encryption-key lifecycle policy must account for this encrypted transient data; it is not a substitute for the pending M12 retention/privacy review. Local storage and any provider without bounded streaming support are refused.

### Customer backup browser — Phase B (#191B)

The customer page lists only the fixed manifest/database/files objects actually recorded for each backup, with verification state, size, verification time and an expandable SHA-256. The UI does not expose provider URLs or storage keys. The feature remains default-off; when disabled, the page keeps backup history visible and explains that customer downloads are unavailable. When enabled, the grant-creation route remains the only way to start a transfer, and each subsequent content range is authenticated and revalidated by Phase A. This page does not add retention, offboarding grace, deletion, or restore behavior.

The browser client requests at most 8 MiB per range and paces requests to the content endpoint's six-per-minute limit, honoring a bounded `Retry-After` if the server still returns 429. It checks each 206 response's exact Content-Range, Content-Length, and SHA-256 ETag before saving the chunk. Browsers with the File System Access API can write ranges directly to a user-selected file, with a current UI cap of 256 MiB. Other browsers use a Blob fallback capped at 16 MiB; files over the active browser cap are disabled with an explanation. This fallback is deliberately not used to buffer a multi-gigabyte object. Interrupted transfers can retry the current range and retain completed ranges only while the page and selected file writer remain available; closing/reloading the page requires starting a new download.

The current API is not a universal native-browser large-file transport: it requires many authenticated Range requests, has a six-per-minute content throttle, and ready grants expire after ten minutes. Safari/iOS and other browsers without the File System Access API therefore cannot download files above the small Blob cap through this UI. Do not work around these limits with a public object URL or by buffering the whole backup in JavaScript. A later, separately reviewed backend enhancement could provide a same-origin authenticated streamed response that rechecks the same grant, tenant, entitlement, deletion state and object fingerprint while streaming to the browser's native download manager; it must preserve bounded memory, cancellation audit, and revocation checks. Until then, the UI must continue disabling unsupported sizes instead of offering a nonfunctional button.

Recovery Package v1 remains a set of separate files. The guide identifies the manifest, files archive and database dump, their exclusions/redactions, and explicitly states that downloading them is not a one-click WordPress restore. A stream-during-backup-deletion regression remains a separate non-blocking follow-up; it is not changed by this UI phase.
- **Connector side:**
  - `PathGuard` refuses absolute paths, `..`, backslashes, NUL and drive letters;
  - `realpath` containment is checked before any write;
  - temporary files are `0600` in `0700` directories outside the web root when possible. The connector uses `WP_CAREGRID_BACKUP_DIR`, then the system temp directory, then a randomly named `wp-content` folder with deny rules;
  - logs never contain credentials.

### Operator support download (internal; Owner decision 2026-12-08)

Launch has **no customer-facing restore or download promise**. Instead, staff can give technical help on a restore: the operator console lets an operator holding the explicit permission `backups.download` download the stored objects of a website's **verified** backup (files archive, database dump, `manifest.json`). It is internal. There is no customer route, view, text, mail or `website_events` row for it, and the customer download machinery above (`BACKUP_CUSTOMER_DOWNLOADS_ENABLED`, still default off) is not touched.

- **Code:** `App\Backups\OperatorDownloads\OperatorBackupDownloads` (+ `OperatorDownload`), `Operator\BackupDownloadController`, route `POST /operator/websites/{website}/backups/{backup}/download/{object}` (`operator.websites.backups.download`, `can:operator.backups.download`, `throttle:operator-download`, scoped bindings, `object` must be one of `files|database|manifest`, else 404). It reuses the customer path's pieces rather than copying them: `BackupObjectName`, `ObjectKey`, `BackupDownloadRefused` codes, `DownloadResponseOutput` (the output/abort boundary), and `StorageManager`/`BackupStorage::readRange` (so S3 SSE-C, SFTP and local storage work exactly as for backups; the SSE-C key never leaves the storage layer).
- **Why not the customer grant:** that machinery is bound to a customer login and the customer-downloads switch, and prepares per-block fingerprints in a queue job. The operator path needs neither a grant row nor a migration: a POST (CSRF, operator session) streams straight into that one response, so there is no link, token or signed URL that could be passed on. The request is the grant: single actor, short-lived, and authorization is re-read from the database before **every** block, so removing the permission, disabling the operator, or a backup expiring/deleting stops a running download at its next block.
- **Who and what:** the operator is active and holds both `backups.view` and `backups.download` (never in `Permission::standard()`; the Owner ticks it per operator). The backup belongs to the website, is `verified`, unexpired and not deleted (`isRestorable()`); the object is one of that backup's own manifest objects, `verified`, within the size bound, with a valid SHA-256 and no deletion record. The storage key is derived from the stored rows (`{website_uuid}/{backup_uuid}/{file}`), never from the request. Anything else is a polite refusal in the console (`BACKUP_NOT_DOWNLOADABLE`, `OBJECT_NOT_DOWNLOADABLE`, …).
- **Streaming and integrity:** the object is read in blocks (`BACKUP_OPERATOR_DOWNLOAD_BLOCK_SIZE`, default 4 MiB, clamped to 1 to 8 MiB) with a running SHA-256; at most two blocks are in memory and nothing is written to disk. The **final block is held back** until the SHA-256 of everything read equals the verified checksum, so a changed or truncated object ends as a visibly incomplete download (`Content-Length` not reached), never as a complete-looking wrong one. The verified SHA-256 is sent as `X-Backup-Object-SHA256` so the operator can check the saved file. **No `Range` support** (the customer path's ranges rely on its prepared fingerprints); a download is one pass, so retry from the start after an interruption.
- **Audit:** every attempt is an owner audit row (`AdminAudit`, `admin_audit_events`, visible to the Owner only): `operator.backup_download_granted | _refused | _completed | _interrupted`, actor = the operator, subject = the backup UUID, data = operator id, website id, backup id, object kind, a fixed refusal/interruption code, and byte counts. Never keys, URLs, credentials, SSE-C keys, checksums of customer data beyond the response header, or provider exception text (storage errors become `STORAGE_UNAVAILABLE`). A request the route permission gate turns away (403) never reaches the service; a `Gate::after` hook writes the same `operator.backup_download_refused` row for it (`NOT_AUTHORIZED`). A throttle 429 and a scope-binding or bad-name 404 are not audit rows. If the PHP process dies mid-stream (fatal error, the pool's `max_execution_time`, a reload), a shutdown function records `operator.backup_download_interrupted` with `PROCESS_ENDED`; a lone `granted` row without an end row therefore means the shutdown could not write either.
- **Limits and switches:** `throttle:operator-download` (2/min and 10/h per operator, 20/h per website). **Concurrency:** each stream holds a PHP-FPM worker for its whole transfer and the production pool is small, so a download takes a cache lock for its life: one per operator and `BACKUP_OPERATOR_DOWNLOAD_MAX_CONCURRENT` (default 2) in total, released when the stream ends (also on interruption or fatal, via `finally`/shutdown), with a 2 hour safety TTL. An extra request is a 429 (`DOWNLOAD_BUSY`, `Retry-After`) and an audit row. `BACKUP_OPERATOR_DOWNLOADS_ENABLED` **defaults to off** and must be set explicitly (like `BACKUP_CUSTOMER_DOWNLOADS_ENABLED`); on its own it grants nothing. It does not enable restore (`BACKUP_RESTORE_ENABLED` stays as configured), queues no connector job and changes no safety flag. On production the path is closed by the release gate until the `backup_download` surface is named and the website is in `PRODUCTION_OPERATOR_WEBSITE_IDS` ([PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md)); the permission is deliberately **not** in `OperatorAccounts::SENSITIVE` (it changes nothing on a site and must stay grantable on production), but it is in `OperatorAccounts::CONFIRM_REQUIRED`: Owner Admin shows its warning and newly granting it needs the confirmation box, on production too. It is not in the standard set either. On production the console's own gate (`allowsUser()`, `allowsWebsiteAction()`) is asked again before every block, so unpinning the operator or closing the surface stops **new** downloads (config is loaded once per PHP process, so a request already streaming is not affected; only revoking `backups.download` or disabling the operator, which are read from the database on every block, ends a running download at its next block) (the 60 minute session limit is not re-read mid-stream).
- **Deployment note:** the response sets `X-Accel-Buffering: no`; a reverse proxy in front must allow long, unbuffered responses for `/operator`. The production pool sets `max_execution_time = 60` as an admin value, which `set_time_limit(0)` cannot lift; on Linux that limit counts CPU time (SHA-256, TLS/SSE-C), so a very large object can still hit it (the shutdown audit above records it as `PROCESS_ENDED`). Before enabling this on production, size the pool for it (the concurrency cap above) or route `/operator/*/download/*` to a dedicated pool with a higher limit, and test with a real large object. The measured large-object proof (`OperatorBackupDownloadLargeObjectTest`), the nginx location, the dedicated-pool template and the step-by-step enablement and rollback are in [OPERATOR_BACKUP_DOWNLOAD_ENABLEMENT.md](OPERATOR_BACKUP_DOWNLOAD_ENABLEMENT.md).

Tests: `OperatorBackupDownloadTest`, `OperatorBackupDownloadLargeObjectTest`, `ProductionOperatorBackupDownloadTest`, the route census in `ProductionOperatorConsoleTest`.

Staff runbook for restoring by hand from these objects, rehearsed on a local fixture: [OPERATOR_ASSISTED_RESTORE.md](OPERATOR_ASSISTED_RESTORE.md). It is not the automated customer restore (host isolation provider, broker/HMR, [RESTORE_HEALTH_RECOVERY_DESIGN.md](RESTORE_HEALTH_RECOVERY_DESIGN.md)), which is not built.

## Operations

| Command | |
| --- | --- |
| `backup:admin list {website}` | Backups of a website |
| `backup:admin show {backup}` | Details, objects, checksums and the audit log |
| `backup:admin run {website} [--type=]` | Request a backup (reason `recovery`) |
| `backup:admin retry {backup}` | Replace a failed or corrupt backup |
| `backup:admin verify {backup}` | Re-check the stored objects |
| `backup:admin delete {backup}` | Remove the stored objects, keep the record |
| `backup:admin hold {backup}` / `release {backup}` | Keep a backup from every deletion (dispute, legal request), and end that |
| `backup:delete-after-service-end [--dry-run] [--limit=25]` | Delete what is due after the service ended; `--dry-run` only lists it and works while the switch is off |

Run the scheduler (`php artisan schedule:work`, or cron with `schedule:run`) and two queue workers: `php artisan queue:work database --queue=default` and `php artisan queue:work backups --queue=backups --timeout=3660` (docs/DEPLOYMENT.md).

## Configuration

All settings are in `config/backup.php`, read from `.env` (see `.env.example`):

- **storage:** `BACKUP_STORAGE` (`s3`, `sftp`, or `local` for development only; empty means backups are unavailable), with `BACKUP_S3_*` and `BACKUP_SFTP_*`;
- **S3 encryption:** legacy mode preserves `BACKUP_S3_SSE` behavior; explicit `sse-s3` uses that setting, `sse-c` requires the 32-byte hex key, and `none` sends no server-side encryption header. The SSE-C key is required for HEAD, GET, range reads, and multipart operations and must be recoverable for restores. Do not log or commit it.
- **S3 permissions:** object-level put, get, and delete for the configured bucket/prefix. `HeadObject` uses get permission. The application does not require `ListBucket`/object listing, bucket creation/deletion, copy, or tagging.
- **S3 provider validation status:** SSE-C support is implemented in the current local code changes; CI validation is pending, and real Hetzner Object Storage E2E has not been performed. Hetzner `HeadObject` checksum behavior remains unverified. Keep SHA-256 verification enabled; missing native checksums use readback hashing when configured.
- **uploads and staging:** chunk size, maximum object size, staging path;
- **transfer:** tries, backoff and timeout;
- **verification:** read-back;
- **customer downloads:** `BACKUP_CUSTOMER_DOWNLOADS_ENABLED` (default `false`), 10-minute ready-grant TTL, 1-hour preparation TTL, 4 MiB default fingerprint blocks (allowed 1–8 MiB) and 8 MiB maximum HTTP ranges. These are bounded code defaults, not production activation approval;
- **timeouts and cooldowns:** stale-after hours, staging retention, manual cooldown;
- **per plan:** retention, whether pre-update backups are required, restore allowed;
- **restores:** the restore feature flag.

## Testing

- **Server:** `php artisan test`.
  - `tests/Feature/Backups` covers the whole flow through the real API and the storage contract.
  - Storage runs against real protocol servers when available: moto for S3 and OpenSSH for SFTP. The test harness starts both; the tests are skipped if the binaries are missing.
- **Connector:** `cd wordpress && vendor/bin/phpunit`, in a real WordPress. Set `WP_CAREGRID_TEST_MYSQL=user:password@host/database` to run on MySQL/MariaDB. Database backups and restores need it; on SQLite those tests are skipped.

Note: moto does not return or validate `x-amz-checksum-sha256`, so against moto S3 verification uses read-back. The native checksum path is covered with the AWS SDK's mock handler.
