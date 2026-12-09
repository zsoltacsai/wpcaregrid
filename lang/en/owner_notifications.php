<?php

return [
    'critical_needs_channel' => 'Critical alerts need at least one channel (e-mail or push).',
    'push_not_configured' => 'Web Push is not configured on this server.',
    'endpoint_not_allowed' => 'This push endpoint is not a supported push service.',
    'invalid_key' => 'The push subscription key is not valid.',
    'too_many_devices' => 'Too many devices are registered. Remove one first.',
    'test' => ['title' => 'WP CareGrid test notification', 'body' => 'Push notifications work on this device.'],
    'push' => [
        'opened' => 'Alert: :reason',
        'escalated' => 'Alert updated: :reason',
        'resolved' => 'Resolved: :reason',
        'body' => ':severity alert. Open Owner monitoring for details.',
        'severity' => ['critical' => 'Critical', 'warning' => 'Attention', 'info' => 'Info'],
    ],
];
