<?php

declare(strict_types=1);

/**
 * Fixture setup only: verify an extracted WordPress.org plugin against the official
 * plugin checksums (downloads.wordpress.org/plugin-checksums/{slug}/{version}.json).
 * Usage: php verify-plugin.php <plugin-dir> <slug> <version>. Exit 1 on any mismatch.
 */
[$_, $dir, $slug, $version] = $argv + [null, '', '', ''];
if (! is_dir($dir) || ! preg_match('/^[a-z0-9-]+$/', $slug) || ! preg_match('/^[0-9][0-9.]*$/', $version)) {
    fwrite(STDERR, "usage: verify-plugin.php <dir> <slug> <version>\n");
    exit(2);
}
$json = json_decode((string) file_get_contents("https://downloads.wordpress.org/plugin-checksums/{$slug}/{$version}.json"), true);
$files = is_array($json['files'] ?? null) ? $json['files'] : [];
if ($files === []) {
    fwrite(STDERR, "no checksums for {$slug} {$version}\n");
    exit(1);
}
$bad = 0;
foreach ($files as $path => $h) {
    $file = $dir.'/'.$path;
    $want = (array) ($h['sha256'] ?? []);
    if (! is_file($file) || ! in_array(hash_file('sha256', $file), $want, true)) {
        $bad++;
    }
}
$it = new RecursiveIteratorIterator(new RecursiveDirectoryIterator($dir, FilesystemIterator::SKIP_DOTS));
$extra = 0;
foreach ($it as $f) {
    $extra += isset($files[substr($f->getPathname(), strlen($dir) + 1)]) ? 0 : 1;
}
printf("plugin %s %s: %d files verified against WordPress.org checksums, %d mismatched/missing, %d unlisted\n", $slug, $version, count($files) - $bad, $bad, $extra);
exit($bad === 0 && $extra === 0 ? 0 : 1);
