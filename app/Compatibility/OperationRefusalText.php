<?php

namespace App\Compatibility;

/** Shared, safe wording for capability refusals; never display server exception text. */
final class OperationRefusalText
{
    public static function message(?string $code): ?string
    {
        $key = match ($code) {
            'COMPATIBILITY_UNKNOWN_OR_STALE' => 'operation_check_required',
            'COMPATIBILITY_CHECK_PENDING' => 'operation_check_pending',
            'COMPATIBILITY_CHECK_UNAVAILABLE' => 'check_unavailable',
            default => null,
        };
        if ($key === null && preg_match('/^COMPATIBILITY_(BACKUP_READY|UPDATE_READY|RESTORE_READY)_(BLOCK|UNKNOWN|WARN)$/D', (string) $code, $matches)) {
            $key = $matches[2] === 'UNKNOWN' ? 'operation_unknown' : 'operation_blocked';
        }

        return $key === null ? null : __('compatibility.'.$key);
    }
}
