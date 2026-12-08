<?php

namespace Tests\Unit;

use PHPUnit\Framework\TestCase;

/**
 * The production release helper refuses any archive member with a ".git",
 * "node_modules", "storage" or "vendor" path element (archive_forbidden_path), so
 * a tracked application file under such a directory makes the main branch
 * unreleasable. storage/ and bootstrap/cache/ keep only their .gitignore files.
 */
final class ReleaseArchivePathsTest extends TestCase
{
    public function test_no_tracked_application_path_uses_a_forbidden_directory_name(): void
    {
        $root = dirname(__DIR__, 2);
        $forbidden = ['.git', 'node_modules', 'storage', 'vendor'];
        $bad = [];

        foreach (['app', 'config', 'database', 'resources', 'routes', 'lang', 'public'] as $dir) {
            if (! is_dir($root.'/'.$dir)) {
                continue;
            }
            $it = new \RecursiveIteratorIterator(new \RecursiveDirectoryIterator($root.'/'.$dir, \FilesystemIterator::SKIP_DOTS));
            foreach ($it as $file) {
                $rel = substr($file->getPathname(), strlen($root) + 1);
                foreach (explode('/', str_replace('\\', '/', $rel)) as $part) {
                    if (in_array($part, $forbidden, true)) {
                        $bad[] = $rel;
                        break;
                    }
                }
            }
        }

        $this->assertSame([], $bad, 'The release helper refuses archive paths containing .git, node_modules, storage or vendor directories.');
    }
}
