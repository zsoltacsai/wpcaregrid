<?php

/*
| Multi-factor authentication for the owner and operator areas (docs/STAFF_MFA.md).
| Required unless explicitly and validly switched off: an unknown or empty value
| keeps it required. The production_owner profile refuses to open with it off.
*/
return [
    // Only a literal false switches it off: unset, empty or unrecognised values keep it required.
    'required' => ! (($raw = env('STAFF_MFA_REQUIRED', true)) === false
        || (is_string($raw) && in_array(strtolower(trim($raw)), ['false', '0', 'no', 'off'], true))),
    'pending_minutes' => 10,
    'max_attempts' => 5,
    'lockout_failures' => 10,
    'lockout_minutes' => 15,
    'daily_failures' => 20,
    'recovery_codes' => 8,
    'issuer' => 'WP CareGrid',
];
