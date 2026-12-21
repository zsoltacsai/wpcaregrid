<?php

use App\Support\StrictBool;

return [
    'policy_version' => env('COMPATIBILITY_POLICY_VERSION', 'compatibility-policy-v1'),
    'evaluator_version' => '2',
    'dynamic_ttl_seconds' => (int) env('COMPATIBILITY_DYNAMIC_TTL_SECONDS', 1800),
    // High-impact mutations require a recently completed inventory/preflight.
    // Extra evidence age tolerated at delivery for a job that waited for the connector's next poll.
    // Bounded; the evidence must still match the current connector, and a newer failing snapshot replaces it.
    'delivery_grace_seconds' => (int) env('COMPATIBILITY_DELIVERY_GRACE_SECONDS', 900),
    'operation_ttl_seconds' => (int) env('COMPATIBILITY_OPERATION_TTL_SECONDS', 300),
    // Scheduled refresh of the read-only evidence (compatibility:refresh, docs/CONNECTOR_COMPATIBILITY.md, "Scheduled refresh").
    // Off unless COMPATIBILITY_AUTO_REFRESH_ENABLED is exactly on (StrictBool, fail closed). The interval is whole
    // minutes, 5..120; a value outside is clamped, anything that is not plain digits falls back to 20.
    'auto_refresh' => [
        'enabled' => StrictBool::env('COMPATIBILITY_AUTO_REFRESH_ENABLED'),
        'interval_minutes' => (static function (mixed $raw): int {
            $minutes = is_string($raw) && preg_match('/^[0-9]{1,6}$/D', $raw) === 1 ? (int) $raw : (is_int($raw) ? $raw : 20);

            return max(5, min(120, $minutes));
        })(env('COMPATIBILITY_AUTO_REFRESH_INTERVAL_MINUTES')),
    ],
    'disk_reserve_bytes' => (int) env('COMPATIBILITY_DISK_RESERVE_BYTES', 52428800),
    'minimum_read_connector' => env('COMPATIBILITY_MINIMUM_READ_CONNECTOR', '0.4.5'),
    'minimum_mutating_connector' => env('COMPATIBILITY_MINIMUM_MUTATING_CONNECTOR', '0.4.6'),
    'declared_minimum_php' => '8.1',
    // Optional legacy visibility only. PHP 8.1 is EOL and remains UNKNOWN for
    // every operation until an explicitly reviewed legacy test policy exists.
    'legacy_eol_php_branches' => ['8.1'],
    'tested_php_branches' => ['8.2', '8.3', '8.4', '8.5'],
    'declared_minimum_wordpress' => '6.4',
    'tested_wordpress_branches' => ['6.8', '7.1', '7.2'],
    // The Connector runs against current WordPress core, whose legacy MySQL
    // floor is 5.5.5. Backup/restore still require an exact tested branch.
    'declared_minimum_mysql' => '5.5.5',
    'tested_mysql_branches' => ['5.7', '8.0', '8.4'],
    'tested_mariadb_branches' => ['10.11', '11.4'],
    // Empty until a concrete host provider and its compatibility evidence are reviewed.
    'restore_isolation_provider_ids' => array_values(array_unique(array_filter(
        array_map('trim', explode(',', (string) env('COMPATIBILITY_RESTORE_ISOLATION_PROVIDER_IDS', ''))),
        static fn (string $providerId): bool => preg_match('/^[a-z0-9][a-z0-9._-]{0,63}$/D', $providerId) === 1,
    ))),
];
