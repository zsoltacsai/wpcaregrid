<?php

namespace WPCareGrid\Connector\Security\Scan;

use WPCareGrid\Connector\Backups\TempDir;
use WPCareGrid\Connector\Security\Quarantine\QuarantineStore;

/**
 * Walks the files a security scan looks at, in a fixed order, so a scan can
 * stop after N files and continue with file N+1 in its next part.
 *
 * Roots are fixed here, never supplied by the server: WordPress core
 * (root files, wp-admin, wp-includes) and wp-content (plugins, themes,
 * uploads, mu-plugins and the rest). Symlinks are never followed, and every
 * directory must resolve inside its root. Not scanned: version control and
 * node_modules folders, backup archives of backup plugins, and the
 * connector's own temporary and quarantine directories.
 */
final class FileWalker
{
    private const SKIPPED_DIRS = ['.git', '.svn', '.hg', 'node_modules'];

    /** wp-content subdirectories holding other backup plugins' archives. */
    private const SKIPPED_CONTENT_DIRS = ['updraft', 'ai1wm-backups', 'wpvividbackups', 'backups-dup-lite', 'backups-dup-pro', 'backup-db', 'wp-snapshots'];

    /** @var array{links: int, unreadable: int, outside: int} */
    public array $skipped = ['links' => 0, 'unreadable' => 0, 'outside' => 0];

    /**
     * Files in scan order, as [relative path, absolute path]. A null absolute path marks an
     * inspection failure event; it shares the resumable cursor with real files.
     *
     * @return \Generator<int, array{0: ?string, 1: ?string}>
     */
    public function files(): \Generator
    {
        $abspath = rtrim(wp_normalize_path(ABSPATH), '/');
        $content = rtrim(wp_normalize_path(WP_CONTENT_DIR), '/');

        // Root files of the WordPress installation (not wp-config.php's contents: see ConfigInspector).
        $entries = $this->entries($abspath);
        if ($entries === null) {
            yield from $this->incomplete($abspath);
        }
        foreach ($entries ?? [] as $name) {
            $path = $abspath.'/'.$name;
            $metadata = @lstat($path);
            if ($metadata === false) {
                yield from $this->incomplete($path);
            } elseif (($metadata['mode'] & 0170000) === 0120000) {
                $this->skipped['links']++;
            } elseif (($metadata['mode'] & 0170000) === 0100000) {
                yield [$name, $path];
            }
        }

        foreach (['wp-admin', 'wp-includes'] as $dir) {
            yield from $this->walk($abspath.'/'.$dir, $abspath);
        }

        yield from $this->walk($content, $content);
    }

    /** @return \Generator<int, array{0: ?string, 1: ?string}> */
    private function walk(string $dir, string $root): \Generator
    {
        $metadata = @lstat($dir);
        if ($metadata === false) {
            yield from $this->incomplete($dir);

            return;
        }
        if (($metadata['mode'] & 0170000) === 0120000) {
            $this->skipped['links']++;

            return;
        }

        $real = realpath($dir);
        $real_root = realpath($root);
        if ($real === false || $real_root === false || ($metadata['mode'] & 0170000) !== 0040000) {
            yield from $this->incomplete($dir);

            return;
        }
        if (! ($real === $real_root || str_starts_with(wp_normalize_path($real).'/', rtrim(wp_normalize_path($real_root), '/').'/'))) {
            $this->skipped['outside']++;

            return;
        }

        if ($this->skipped_dir($dir)) {
            return;
        }

        $subdirs = [];
        $entries = $this->entries($dir);
        if ($entries === null) {
            yield from $this->incomplete($dir);

            return;
        }
        foreach ($entries as $name) {
            $path = $dir.'/'.$name;

            $metadata = @lstat($path);
            if ($metadata === false) {
                yield from $this->incomplete($path);

                continue;
            }
            if (($metadata['mode'] & 0170000) === 0120000) {
                $this->skipped['links']++;

                continue;
            }

            if (($metadata['mode'] & 0170000) === 0040000) {
                $subdirs[] = $path;
            } elseif (($metadata['mode'] & 0170000) === 0100000) {
                $relative = SitePaths::relative($path);
                if ($relative !== null) {
                    yield [$relative, $path];
                }
            }
        }

        foreach ($subdirs as $subdir) {
            yield from $this->walk($subdir, $root);
        }
    }

    /** @return list<string>|null Sorted, so the order is the same on every part. */
    private function entries(string $dir): ?array
    {
        $items = @scandir($dir);
        if ($items === false) {
            return null;
        }

        return array_values(array_filter($items, fn ($item) => $item !== '.' && $item !== '..'));
    }

    /** Failure events stay bounded and resumable rather than accumulating a path list. */
    private function incomplete(string $path): \Generator
    {
        $this->skipped['unreadable']++;
        $relative = SitePaths::relative($path);
        if ($path === rtrim(wp_normalize_path(WP_CONTENT_DIR), '/')) {
            $relative = 'wp-content';
        }
        // A root failure has no file-relative path; never expose its absolute path.
        yield [$relative, null];
    }

    private function skipped_dir(string $dir): bool
    {
        $name = basename($dir);
        if (in_array($name, self::SKIPPED_DIRS, true)) {
            return true;
        }

        $relative = SitePaths::relative($dir);
        if ($relative !== null && str_starts_with($relative, 'wp-content/') && in_array(substr($relative, strlen('wp-content/')), self::SKIPPED_CONTENT_DIRS, true)) {
            return true;
        }

        return TempDir::inside($dir, TempDir::path()) || TempDir::inside($dir, QuarantineStore::path());
    }
}
