<?php

declare(strict_types=1);

$repo = dirname(__DIR__, 3);
$e2e = $repo.'/storage/e2e';
$site = $e2e.'/wordpress-site';
$statePath = $e2e.'/connector-e2e-state.json';
if (! is_file($e2e.'/.wpcaregrid-linux-e2e') || ! is_file($statePath) || ! is_file($site.'/wp-config.php')) {
    fwrite(STDERR, "The isolated, paired Linux E2E site is required.\n");
    exit(2);
}
if (! class_exists(ZipArchive::class)) {
    fwrite(STDERR, "PHP ZipArchive is required.\n");
    exit(2);
}
chdir($site);
require $site.'/wp-load.php';
require_once ABSPATH.'wp-admin/includes/update.php';
$state = json_decode((string) file_get_contents($statePath), true, flags: JSON_THROW_ON_ERROR);
$artifacts = WP_CONTENT_DIR.'/e2e-update-artifacts';
$marker = $artifacts.'/.wp-caregrid-e2e-fixture';
if (! is_file($marker) || ! hash_equals((string) $state['run_id'], (string) file_get_contents($marker))) {
    fwrite(STDERR, "Refusing to use unmarked update artifacts.\n");
    exit(2);
}
$current = (string) get_bloginfo('version');
if (preg_match('/^(\d+)\.(\d+)\.(\d+)$/D', $current, $parts) !== 1) {
    fwrite(STDERR, "The local WordPress version is not a patch version.\n");
    exit(2);
}
$target = $parts[1].'.'.$parts[2].'.'.((int) $parts[3] + 1);
$zipPath = $artifacts.'/wordpress-core-'.$target.'.zip';
$zip = new ZipArchive;
if ($zip->open($zipPath, ZipArchive::CREATE | ZipArchive::OVERWRITE) !== true) {
    fwrite(STDERR, "Could not create the local WordPress core package.\n");
    exit(1);
}
$addTree = static function (string $source, string $archivePrefix) use ($zip, $current, $target): void {
    $iterator = new RecursiveIteratorIterator(new RecursiveDirectoryIterator($source, FilesystemIterator::SKIP_DOTS), RecursiveIteratorIterator::SELF_FIRST);
    foreach ($iterator as $entry) {
        if ($entry->isLink()) {
            continue;
        }
        $relative = substr($entry->getPathname(), strlen(dirname($source)) + 1);
        $archiveName = 'wordpress/'.$relative;
        if ($entry->isDir()) {
            $zip->addEmptyDir($archiveName);

            continue;
        }
        if ($relative === 'wp-includes/version.php') {
            $contents = (string) file_get_contents($entry->getPathname());
            $old = "\$wp_version = '{$current}';";
            if (! str_contains($contents, $old)) {
                throw new RuntimeException('The local core version file does not match WordPress.');
            }
            $contents = str_replace($old, "\$wp_version = '{$target}';", $contents);
            $zip->addFromString($archiveName, $contents);

            continue;
        }
        $zip->addFile($entry->getPathname(), $archiveName);
    }
};
try {
    $addTree(ABSPATH.'wp-admin', 'wp-admin');
    $addTree(ABSPATH.'wp-includes', 'wp-includes');
    foreach (new DirectoryIterator(ABSPATH) as $entry) {
        if (! $entry->isFile() || $entry->isLink()) {
            continue;
        }
        $name = $entry->getFilename();
        if ($name !== 'index.php' && $name !== 'xmlrpc.php' && $name !== 'license.txt' && $name !== 'readme.html' && preg_match('/^wp-[A-Za-z0-9_-]+\.php$/D', $name) !== 1) {
            continue;
        }
        $zip->addFile($entry->getPathname(), 'wordpress/'.$name);
    }
} catch (Throwable $e) {
    $zip->close();
    @unlink($zipPath);
    fwrite(STDERR, $e->getMessage()."\n");
    exit(1);
}
$zip->close();
$download = 'http://localhost:8318/wp-content/e2e-update-artifacts/wordpress-core-'.$target.'.zip';
set_site_transient('update_core', (object) [
    'updates' => [(object) [
        'response' => 'upgrade', 'current' => $target, 'version' => $target, 'locale' => get_locale(),
        'download' => $download, 'packages' => (object) ['full' => $download],
    ]],
    'last_checked' => time(), 'version_checked' => $current, 'translations' => [],
]);
$offers = get_core_updates(['dismissed' => false]);
$found = false;
foreach ((array) $offers as $offer) {
    if (($offer->response ?? null) === 'upgrade' && ($offer->current ?? null) === $target && ($offer->download ?? null) === $download) {
        $found = true;
        break;
    }
}
if (! $found) {
    fwrite(STDERR, "WordPress did not expose the marked local core update offer.\n");
    exit(1);
}
fwrite(STDOUT, "Local WordPress core offer {$current}->{$target} prepared with a fixture-site ZIP only.\n");
