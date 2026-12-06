<?php

namespace WPCareGrid\Connector\Updates;

/** Bounded ZIP inspection before WordPress is allowed to extract a signed release. */
final class PackageInspection
{
    public const MAX_PACKAGE_BYTES = 8 * 1024 * 1024;

    public const MAX_EXPANDED_BYTES = 32 * 1024 * 1024;

    public const MAX_ENTRY_BYTES = 8 * 1024 * 1024;

    public const MAX_ENTRIES = 1024;

    public static function valid_size($size): bool
    {
        return is_int($size) && $size > 0 && $size <= self::MAX_PACKAGE_BYTES;
    }

    public static function archive(string $file): bool
    {
        if (! class_exists('ZipArchive')) {
            return false;
        }
        $zip = new \ZipArchive;
        if ($zip->open($file, \ZipArchive::RDONLY) !== true) {
            return false;
        }
        try {
            if ($zip->numFiles < 1 || $zip->numFiles > self::MAX_ENTRIES) {
                return false;
            }
            $seen = [];
            $expanded = 0;
            for ($i = 0; $i < $zip->numFiles; $i++) {
                $stat = $zip->statIndex($i);
                if (! is_array($stat) || ! is_string($stat['name'] ?? null) || ! is_int($stat['size'] ?? null)) {
                    return false;
                }
                $name = $stat['name'];
                $directory = str_ends_with($name, '/');
                if (strlen($name) > 512 || preg_match('/[\\\\\x00-\x1f\x7f:]/', $name)
                    || ! str_starts_with($name, 'wp-caregrid-connector/')
                    || preg_match('#(?:^|/)(?:\.{1,2}|)(?:/|$)#', rtrim($name, '/'))
                    || isset($seen[strtolower(rtrim($name, '/'))])
                    || $stat['size'] < 0 || $stat['size'] > self::MAX_ENTRY_BYTES
                    || ($expanded += $stat['size']) > self::MAX_EXPANDED_BYTES
                    || ($directory && $stat['size'] !== 0)
                    || ($stat['encryption_method'] ?? 0) !== 0
                    || ! in_array($stat['comp_method'] ?? null, [\ZipArchive::CM_STORE, \ZipArchive::CM_DEFLATE], true)) {
                    return false;
                }
                $seen[strtolower(rtrim($name, '/'))] = true;
                if (! $zip->getExternalAttributesIndex($i, $system, $attributes)) {
                    return false;
                }
                $type = ($attributes >> 16) & 0170000;
                if ($type !== 0 && $type !== ($directory ? 0040000 : 0100000)) {
                    return false; // Symlinks and special files are never release content.
                }
                if ($directory) {
                    continue;
                }
                // Bound actual inflated bytes too; do not trust central-directory sizes.
                $stream = $zip->getStream($name);
                if (! is_resource($stream)) {
                    return false;
                }
                try {
                    $bytes = 0;
                    $crc = hash_init('crc32b');
                    while (! feof($stream)) {
                        $chunk = fread($stream, 65536);
                        if ($chunk === false || ($chunk === '' && ! feof($stream))) {
                            return false;
                        }
                        $bytes += strlen($chunk);
                        if ($bytes > $stat['size']) {
                            return false;
                        }
                        hash_update($crc, $chunk);
                    }
                    if ($bytes !== $stat['size'] || hash_final($crc) !== sprintf('%08x', $stat['crc'])) {
                        return false;
                    }
                } finally {
                    fclose($stream);
                }
            }

            return isset($seen['wp-caregrid-connector/wp-caregrid-connector.php'], $seen['wp-caregrid-connector/release.json']);
        } finally {
            $zip->close();
        }
    }
}
