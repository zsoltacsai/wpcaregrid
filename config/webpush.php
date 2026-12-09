<?php

/*
| Web Push (VAPID) for Owner notifications. Server environment only: the private
| key is never stored in the repository, a database or a log (docs/OWNER_NOTIFICATIONS.md).
| Push is disabled unless all three values are set and valid.
*/
$public = trim((string) env('VAPID_PUBLIC_KEY', ''));
$private = trim((string) env('VAPID_PRIVATE_KEY', ''));
$subject = trim((string) env('VAPID_SUBJECT', ''));
$subjectValid = str_starts_with($subject, 'mailto:') || str_starts_with($subject, 'https://');

return [
    'enabled' => $public !== '' && $private !== '' && $subjectValid,
    'vapid' => [
        'public_key' => $public !== '' ? $public : null,
        'private_key' => $private !== '' ? $private : null,
        'subject' => $subjectValid ? $subject : null,
    ],
    // A subscription endpoint is called by the server, so only known push services are accepted (no SSRF).
    'allowed_endpoint_hosts' => ['fcm.googleapis.com'], // FCM uses one fixed host
    'allowed_endpoint_host_suffixes' => [ // the host itself or a subdomain, on a dot boundary
        'push.services.mozilla.com',
        'push.apple.com',
        'notify.windows.com',
    ],
    'max_subscriptions_per_user' => 10,
    'ttl_seconds' => 3600,
    'failures_before_removal' => 10,
];
