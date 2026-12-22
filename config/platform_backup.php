<?php

use App\Platform\DisasterRecovery\ReleaseIdentity;
use App\Support\StrictBool;

return [
    'enabled' => (bool) env('PLATFORM_DB_BACKUP_ENABLED', false),
    'disk' => env('PLATFORM_DB_BACKUP_DISK', 'platform_backups'),
    'storage_driver' => env('PLATFORM_DB_BACKUP_DRIVER', 'local'),
    'prefix' => trim((string) env('PLATFORM_DB_BACKUP_PREFIX', 'platform-database'), '/'),
    'local_root' => env('PLATFORM_DB_BACKUP_LOCAL_ROOT', storage_path('app/private/platform-database-backups')),
    'source_connection' => env('PLATFORM_DB_BACKUP_SOURCE_CONNECTION'),
    'mysql_dump_binary' => env('PLATFORM_DB_BACKUP_MYSQLDUMP', 'mysqldump'),
    'mysql_binary' => env('PLATFORM_DB_BACKUP_MYSQL', 'mysql'),
    'timeout' => (int) env('PLATFORM_DB_BACKUP_TIMEOUT', 3600),
    // One named freshness threshold: the newest verified platform backup must be younger than this many hours. It drives
    // PlatformDatabaseBackup::recoveryHealth() (Stale), the platform.backup monitor, the Owner page and the platform_backup
    // heartbeat. 26 = daily cadence plus slack (docs/PLATFORM_DISASTER_RECOVERY.md). A weekly cadence under the Owner's
    // 7-day RPO needs a larger value (for example 192 = 7 days + 24 h); that is a deliberate Owner choice, not a default.
    'max_verified_age_hours' => max(1, min(24 * 60, (int) (is_numeric(env('PLATFORM_DB_BACKUP_MAX_AGE_HOURS')) ? env('PLATFORM_DB_BACKUP_MAX_AGE_HOURS') : 26))),
    'verification_connection' => env('PLATFORM_DB_BACKUP_VERIFY_CONNECTION'),
    'verification_database_prefix' => env('PLATFORM_DB_BACKUP_VERIFY_DATABASE_PREFIX', ''),
    'verification_isolated' => (bool) env('PLATFORM_DB_BACKUP_VERIFY_ISOLATED', false),
    // Explicit APP_RELEASE_SHA, else the 40-hex release directory name the deployment helper installs under.
    'release_sha' => ReleaseIdentity::detect(env('APP_RELEASE_SHA'), base_path()),
    'retention' => [
        'daily' => (int) env('PLATFORM_DB_BACKUP_RETAIN_DAILY', 7),
        'weekly' => (int) env('PLATFORM_DB_BACKUP_RETAIN_WEEKLY', 4),
        'monthly' => (int) env('PLATFORM_DB_BACKUP_RETAIN_MONTHLY', 12),
    ],
    'retention_days' => ['daily' => 7, 'weekly' => 28, 'monthly' => 365],
    // Delete copies after their expiry date (App\Platform\DisasterRecovery\PlatformBackupExpiry). Irreversible.
    'expiry_deletion' => [
        'enabled' => StrictBool::env('PLATFORM_DB_BACKUP_EXPIRY_DELETION_ENABLED'),
    ],
    'critical_tables' => ['users', 'customers', 'websites', 'subscriptions', 'connectors', 'backups', 'backup_objects', 'backup_restores', 'website_jobs', 'stripe_events', 'admin_audit_events', 'security_incidents', 'billing_invoices', 'integration_credentials'],
    'encryption' => [
        'current_key_id' => env('PLATFORM_DB_BACKUP_ENCRYPTION_CURRENT_KEY_ID', ''),
        // JSON map of key IDs to base64-encoded 32-byte keys supplied by the secret manager.
        'keys' => json_decode((string) env('PLATFORM_DB_BACKUP_ENCRYPTION_KEYRING', '{}'), true) ?: [],
    ],
];
