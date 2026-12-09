<?php

return [
    'website_batch_size' => (int) env('MONITORING_WEBSITE_BATCH_SIZE', 250),
    'worker_queues' => [
        'default' => ['connection' => env('QUEUE_CONNECTION', 'database'), 'queue' => env('DB_QUEUE', 'default')],
        'backups' => ['connection' => env('BACKUP_QUEUE_CONNECTION', 'backups'), 'queue' => env('BACKUP_QUEUE', 'backups')],
    ],
    'confirmation' => [
        'website_http_failures' => 3,
        'website_http_recoveries' => 2,
        'worker_failures' => 2,
        'queue_backlog_age_seconds' => 900,
        'repeat_after_minutes' => 30,
    ],

    // Outbound push monitoring (docs/MONITORING_HEARTBEATS.md). Every URL is a secret token: empty = nothing is sent.
    // Only https is accepted, redirects are never followed and the URL is never logged or printed.
    'heartbeat' => (static function (): array {
        $int = static function (string $name, int $default, int $min, int $max): int {
            $raw = env($name);
            $value = is_string($raw) && preg_match('/^[0-9]{1,6}$/D', trim($raw)) === 1 ? (int) trim($raw) : (is_int($raw) ? $raw : $default);

            return max($min, min($max, $value));
        };
        $url = static fn (string $name): ?string => is_string($v = env($name)) && trim($v) !== '' ? trim($v) : null;

        return [
            'urls' => [
                'scheduler' => $url('HEARTBEAT_URL_SCHEDULER'),
                'queue' => $url('HEARTBEAT_URL_QUEUE'),
                'platform_backup' => $url('HEARTBEAT_URL_PLATFORM_BACKUP'),
                'customer_backup' => $url('HEARTBEAT_URL_CUSTOMER_BACKUP'),
            ],
            'timeout_seconds' => $int('HEARTBEAT_TIMEOUT_SECONDS', 5, 1, 10),
            // Customer backups: backup:schedule must have run within this time (it runs every five minutes) ...
            'customer_backup_run_max_age_minutes' => $int('HEARTBEAT_CUSTOMER_BACKUP_RUN_MAX_AGE_MINUTES', 30, 10, 240),
            // ... and a serviced website is overdue when its newest verified backup is older than cadence period x this factor.
            'customer_backup_overdue_factor' => $int('HEARTBEAT_CUSTOMER_BACKUP_OVERDUE_FACTOR', 2, 2, 10),
        ];
    })(),
];
