<?php

/*
| Multi-factor authentication for the owner and operator areas (docs/STAFF_MFA.md).
| Required unless explicitly and validly switched off: an unknown or empty value
| keeps it required. The production_owner profile refuses to open with it off.
*/
return [
    'required' => filter_var(env('STAFF_MFA_REQUIRED', true), FILTER_VALIDATE_BOOL, FILTER_NULL_ON_FAILURE) ?? true,
    'pending_minutes' => 10,
    'max_attempts' => 5,
    'lockout_failures' => 10,
    'lockout_minutes' => 15,
    'recovery_codes' => 8,
    'issuer' => 'WP CareGrid',
];
