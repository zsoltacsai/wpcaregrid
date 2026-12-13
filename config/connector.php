<?php

/*
|--------------------------------------------------------------------------
| WP CareGrid Connector
|--------------------------------------------------------------------------
|
| Server-side settings for the WordPress connector plugin. Intervals are
| sent to the connector, which enforces its own minimums.
|
*/

$release = json_decode((string) @file_get_contents(base_path('wordpress/wp-caregrid-connector/release.json')), true);

return [
    'update' => [
        // Kill switch, read fail-closed: only an explicit on value (true/1/yes/on)
        // enables it. false/0/off/no/disabled/empty/unknown keep it off.
        'enabled' => filter_var(env('CONNECTOR_UPDATE_ENABLED', false), FILTER_VALIDATE_BOOL, FILTER_NULL_ON_FAILURE) === true,
        'min_version' => env('CONNECTOR_UPDATE_MIN_VERSION'),
        // Only the explicit all/disabled policies are supported. Unknown values refuse.
        'rollout' => env('CONNECTOR_UPDATE_ROLLOUT', 'disabled'),
        'public_keys' => json_decode((string) @file_get_contents(base_path('wordpress/wp-caregrid-connector/update-keys.json')), true)['keys'] ?? [],
    ],

    // Canonical release metadata lives with the distributable plugin source.
    'latest_version' => is_array($release) && is_string($release['version'] ?? null) ? $release['version'] : '0.0.0',

    // Refuse plain-HTTP connector requests (on by default in production). An empty
    // CONNECTOR_REQUIRE_HTTPS= counts as not set, so the production default stays.
    'require_https' => in_array(env('CONNECTOR_REQUIRE_HTTPS'), [null, ''], true) ? env('APP_ENV') === 'production' : (bool) env('CONNECTOR_REQUIRE_HTTPS'),

    // Server-defined tolerance for customer WordPress clock drift in health reports.
    'health_max_future_skew_seconds' => 300,

    // Shared by WordPress source monitoring and per-item historical-result labels.
    'health_freshness_seconds' => 3600,

    'heartbeat_interval' => (int) env('CONNECTOR_HEARTBEAT_INTERVAL', 900),

    'cron_nudge_enabled' => (bool) env('CONNECTOR_CRON_NUDGE_ENABLED', true),
    'cron_nudge_min_interval' => max(60, (int) env('CONNECTOR_CRON_NUDGE_MIN_INTERVAL', 60)),
    'delivery_notice_minutes' => max(1, (int) env('CONNECTOR_DELIVERY_NOTICE_MINUTES', 10)),

    'poll_interval' => (int) env('CONNECTOR_POLL_INTERVAL', 300),

    // No contact for longer than this: "stale". Much longer: "disconnected".
    'stale_after' => (int) env('CONNECTOR_STALE_AFTER', 2700),

    'disconnected_after' => (int) env('CONNECTOR_DISCONNECTED_AFTER', 86400),

    'pairing_code_ttl' => (int) env('CONNECTOR_PAIRING_CODE_TTL', 1800),

    // A job not reported back after this many deliveries is expired.
    'max_job_attempts' => 5,

    // Jobs returned per poll.
    'jobs_per_poll' => 5,

    // Queue the fixed read-only FUNCTIONAL_CHECK after an update that installed something (D3). Needs the connector capability.
    'functional_check' => ['auto' => env('CONNECTOR_FUNCTIONAL_CHECK_AUTO', true)],

    // Major WordPress core updates (e.g. 7.x → 8.0) are refused unless enabled.
    'allow_major_core_updates' => (bool) env('CONNECTOR_ALLOW_MAJOR_CORE_UPDATES', false),

    // Where `php artisan connector:package` writes the plugin ZIP.
    'package_path' => storage_path('app/private/connector'),

    'plugin_source' => base_path('wordpress/wp-caregrid-connector'),

];
