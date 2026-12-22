<?php

use App\Support\StrictBool;

/*
|--------------------------------------------------------------------------
| Backup Engine
|--------------------------------------------------------------------------
|
| See docs/BACKUP_ENGINE.md. Storage credentials live here (from .env) and
| never leave the server: connectors upload to WP CareGrid, which moves the
| data to storage.
|
*/

$mib = 1024 * 1024;

return [

    /*
    | Active storage provider: "s3", "sftp" or "local" (development only).
    | Empty means backups are unavailable: nothing is queued.
    */
    'storage' => env('BACKUP_STORAGE'),

    'providers' => [
        // Any S3-compatible service (AWS, Wasabi, Backblaze B2, MinIO, Cloudflare R2…).
        's3' => [
            'driver' => 's3',
            'endpoint' => env('BACKUP_S3_ENDPOINT'),
            'region' => env('BACKUP_S3_REGION', 'us-east-1'),
            'bucket' => env('BACKUP_S3_BUCKET'),
            'key' => env('BACKUP_S3_KEY'),
            'secret' => env('BACKUP_S3_SECRET'),
            'prefix' => env('BACKUP_S3_PREFIX', 'backups'),
            'use_path_style_endpoint' => (bool) env('BACKUP_S3_PATH_STYLE', false),
            // `legacy` preserves BACKUP_S3_SSE behavior for existing deployments.
            // Explicit modes are `sse-s3`, `sse-c`, and `none`.
            'encryption_mode' => env('BACKUP_S3_ENCRYPTION_MODE', 'legacy'),
            // SSE-S3 setting (kept for backwards compatibility).
            'server_side_encryption' => env('BACKUP_S3_SSE', 'AES256'),
            // Exactly 64 hex characters (32 random bytes); required only for sse-c.
            'sse_customer_key' => env('BACKUP_S3_SSE_C_KEY'),
            // Production-only safety valve for provider-managed at-rest encryption with mode=none.
            'allow_unencrypted' => (bool) env('BACKUP_S3_ALLOW_UNENCRYPTED', false),
            // Objects up to this size are sent in one PUT with a SHA-256 checksum S3 verifies.
            'multipart_threshold' => (int) env('BACKUP_S3_MULTIPART_THRESHOLD', 100 * $mib),
            'part_size' => (int) env('BACKUP_S3_PART_SIZE', 16 * $mib),
        ],

        'sftp' => [
            'driver' => 'sftp',
            'host' => env('BACKUP_SFTP_HOST'),
            'port' => (int) env('BACKUP_SFTP_PORT', 22),
            'username' => env('BACKUP_SFTP_USERNAME'),
            'password' => env('BACKUP_SFTP_PASSWORD'),
            // Path to a private key file on this server (preferred over a password).
            'private_key' => env('BACKUP_SFTP_PRIVATE_KEY'),
            'passphrase' => env('BACKUP_SFTP_PASSPHRASE'),
            // Required: SHA256 fingerprint of the server's host key ("SHA256:…"), against MITM.
            'host_fingerprint' => env('BACKUP_SFTP_HOST_FINGERPRINT'),
            'root' => env('BACKUP_SFTP_ROOT', '/backups'),
            'timeout' => (int) env('BACKUP_SFTP_TIMEOUT', 30),
        ],

        // Development and tests only: a directory on this server.
        'local' => [
            'driver' => 'local',
            'root' => env('BACKUP_LOCAL_ROOT', storage_path('app/private/backup-storage')),
        ],
    ],

    'upload' => [
        // Chunk size the connector is told to use. Must stay below PHP's post_max_size.
        'chunk_size' => (int) env('BACKUP_CHUNK_SIZE', 4 * $mib),
        'max_chunk_size' => 8 * $mib,
        'max_object_size' => (int) env('BACKUP_MAX_OBJECT_SIZE', 50 * 1024 * $mib),
        // Received data waits here until it is stored and verified.
        'staging_path' => env('BACKUP_STAGING_PATH', storage_path('app/private/backup-staging')),
        // Warn (system:check, owner System page) when the staging disk has less free space
        // than this. Size it for the largest site times the number of parallel uploads.
        'staging_min_free_mb' => (int) env('BACKUP_STAGING_MIN_FREE_MB', 20480),
        // Restore downloads are served in ranges of at most this size.
        'download_chunk_size' => 8 * $mib,
    ],

    'transfer' => [
        // Attempts to store and verify an uploaded backup before it fails.
        'tries' => (int) env('BACKUP_TRANSFER_TRIES', 3),
        'backoff' => [60, 300, 900],
        'timeout' => (int) env('BACKUP_TRANSFER_TIMEOUT', 3600),
        // Queue connection and queue for transfers (config/queue.php "backups",
        // whose retry_after is longer than the timeout). Ignored when the
        // default connection is "sync" (tests, local development).
        'connection' => env('BACKUP_QUEUE_CONNECTION', 'backups'),
        'queue' => env('BACKUP_QUEUE', 'backups'),
        // Where storage has no native SHA-256, read the object back and hash it.
        'readback' => (bool) env('BACKUP_VERIFY_READBACK', true),
    ],

    // Customer downloads remain unavailable until an explicit reviewed rollout.
    'downloads' => [
        'enabled' => (bool) env('BACKUP_CUSTOMER_DOWNLOADS_ENABLED', false),
        'grant_ttl_seconds' => 600,
        'preparation_ttl_seconds' => 3600,
        'fingerprint_block_size' => 4 * $mib,
        'max_range_size' => 8 * $mib,
    ],

    // Internal support download of stored backup objects from the operator console (never shown to
    // customers; permission operator backups.download; docs/BACKUP_ENGINE.md). The switch alone grants nothing.
    'operator_downloads' => [
        // Off until switched on explicitly, like customer downloads (BACKUP_CUSTOMER_DOWNLOADS_ENABLED).
        'enabled' => (bool) env('BACKUP_OPERATOR_DOWNLOADS_ENABLED', false),
        // Concurrent streams: one per operator and this many in total (each holds a PHP-FPM worker for the whole
        // transfer). The cache locks carry a safety TTL, released when the stream ends.
        'max_concurrent' => (int) env('BACKUP_OPERATOR_DOWNLOAD_MAX_CONCURRENT', 2),
        'lock_seconds' => 7200,
        // Bytes read from storage and hashed per step (1 MiB to 8 MiB); at most two steps are held in memory.
        'block_size' => (int) env('BACKUP_OPERATOR_DOWNLOAD_BLOCK_SIZE', 4 * $mib),
    ],

    // A backup that has not finished uploading after this long has failed.
    'stale_after_hours' => (int) env('BACKUP_STALE_AFTER_HOURS', 6),
    // Staged data of failed backups is removed after this long.
    'staging_retention_hours' => (int) env('BACKUP_STAGING_RETENTION_HOURS', 24),
    // Minimum time between two customer-requested backups of one website.
    'manual_cooldown_minutes' => (int) env('BACKUP_MANUAL_COOLDOWN_MINUTES', 60),

    /*
    | Operational backup settings per plan. Commercial cadence, retained GFS
    | points, manual eligibility and restore eligibility come from PricingCatalog.
    |
    | Legacy count/day settings below are comparison inputs for backup:retention
    | only. That command is report-only and does not authorize deletion.
    */
    'plans' => collect(['wordpress', 'woocommerce'])->mapWithKeys(fn (string $product) => [
        $product => collect(['basic', 'business', 'secure'])->mapWithKeys(function (string $tier) use ($product) {
            $env = strtoupper("BACKUP_RETENTION_{$product}_{$tier}");

            return [$tier => [
                'type' => 'full',
                'retention_count' => env("{$env}_COUNT") !== null ? (int) env("{$env}_COUNT") : null,
                'retention_days' => env("{$env}_DAYS") !== null ? (int) env("{$env}_DAYS") : null,
                'pre_update_backup' => (bool) env('BACKUP_PRE_UPDATE_REQUIRED', true),
            ]];
        })->all(),
    ])->all(),

    /*
    | Scheduled customer backups (App\Console\Commands\Backups\ScheduleBackups, docs/BACKUP_SCHEDULER.md).
    | OFF unless BACKUP_SCHEDULER_ENABLED is exactly on (StrictBool); the release gate
    | (App\Release\BackupSchedulerGate) must also allow it. Cadence is never configured here:
    | it comes from the subscription's backup entitlement (pricing catalogue).
    */
    'scheduler' => (static function (): array {
        $int = static function (string $name, int $default, int $min, int $max): int {
            $raw = env($name);
            $value = is_string($raw) && preg_match('/^[0-9]{1,6}$/D', $raw) === 1 ? (int) $raw : (is_int($raw) ? $raw : $default);

            return max($min, min($max, $value));
        };

        return [
            'enabled' => StrictBool::env('BACKUP_SCHEDULER_ENABLED'),
            // Comma separated website UUIDs. Required (non-empty) on the production_owner profile; optional elsewhere.
            'website_ids' => env('BACKUP_SCHEDULER_WEBSITE_IDS'),
            // Every website instead of the list above; needed before the public purchase can open.
            'all_websites' => StrictBool::env('BACKUP_SCHEDULER_ALL_WEBSITES'),
            // Attempts per schedule window (the first run plus retries after a failed backup).
            'max_attempts' => $int('BACKUP_SCHEDULER_MAX_ATTEMPTS', 3, 1, 5),
            // Wait after a failed attempt, multiplied by the number of failed attempts.
            'retry_backoff_minutes' => $int('BACKUP_SCHEDULER_RETRY_BACKOFF_MINUTES', 60, 5, 720),
            // A backup job is only queued while the evidence still has this long to live: the connector
            // re-checks the evidence (COMPATIBILITY_OPERATION_TTL_SECONDS) when it collects the job.
            'min_evidence_remaining_seconds' => $int('BACKUP_SCHEDULER_MIN_EVIDENCE_REMAINING_SECONDS', 90, 30, 240),
            // At most one evidence refresh requested per website in this time.
            'refresh_cooldown_minutes' => $int('BACKUP_SCHEDULER_REFRESH_COOLDOWN_MINUTES', 10, 5, 120),
            'max_refreshes_per_run' => $int('BACKUP_SCHEDULER_MAX_REFRESHES_PER_RUN', 25, 1, 100),
        ];
    })(),

    // Deletes the stored backups of an ended subscription after the promised time (App\Backups\ServiceEndRetention:
    // 30 days or longer). Off unless exactly on; irreversible, so it needs the Owner's approval.
    'service_end_deletion' => [
        'enabled' => StrictBool::env('BACKUP_SERVICE_END_DELETION_ENABLED'),
    ],

    'restore' => [
        // Live restore runs only when enabled. Requests are refused otherwise.
        // Strict: only true/1/on/yes enables; off/no/disabled/empty/unknown stay off (App\Support\StrictBool).
        'enabled' => StrictBool::env('BACKUP_RESTORE_ENABLED'),
    ],

];
