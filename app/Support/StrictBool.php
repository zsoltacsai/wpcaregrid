<?php

namespace App\Support;

/**
 * Fail-closed reading of on/off switches (safety switches and external integrations).
 *
 * Only an explicit "on" value enables: true, 1, on, yes (any case; Laravel's env() also maps "(true)" to true).
 * Everything else is off: unset, empty, false, 0, off, no, disabled, null, typos and any unknown value.
 * A plain (bool) cast is not used on purpose: it turns every non-empty string, "off", "no" and "disabled" included, on.
 */
final class StrictBool
{
    public static function parse(mixed $raw): bool
    {
        if (is_bool($raw)) {
            return $raw;
        }
        if (! is_string($raw) && ! is_int($raw)) {
            return false;
        }

        return filter_var($raw, FILTER_VALIDATE_BOOL, FILTER_NULL_ON_FAILURE) === true;
    }

    /** The environment variable read fail-closed. Unset is off; there is no "on" default. */
    public static function env(string $name): bool
    {
        return self::parse(env($name, false));
    }
}
