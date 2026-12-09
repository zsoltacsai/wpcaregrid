<?php

namespace App\Platform\DisasterRecovery;

/**
 * Names the deployed release for platform-backup manifests. The deployment helper installs each release
 * under a directory named by its 40-hex application SHA, while `.env` is shared between releases, so the
 * running code's own path is the only reliable source. An explicit APP_RELEASE_SHA still wins.
 */
final class ReleaseIdentity
{
    public static function detect(?string $configured, string $basePath): ?string
    {
        $configured = is_string($configured) ? strtolower(trim($configured)) : '';
        if (preg_match('/\A[0-9a-f]{40}\z/', $configured) === 1) {
            return $configured;
        }
        $real = realpath($basePath);
        $name = $real === false ? '' : strtolower(basename($real));

        return preg_match('/\A[0-9a-f]{40}\z/', $name) === 1 ? $name : null;
    }
}
