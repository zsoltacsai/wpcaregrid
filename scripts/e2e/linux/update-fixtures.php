<?php

declare(strict_types=1);

$repo = dirname(__DIR__, 3);
$site = $repo.'/storage/e2e/wordpress-site';
$statePath = $repo.'/storage/e2e/connector-e2e-state.json';
if (! is_file($site.'/wp-config.php') || ! is_file($statePath)) {
    fwrite(STDERR, "Disposable WordPress and pairing state are required.\n");
    exit(2);
}
chdir($site);
require $site.'/wp-load.php';
require_once ABSPATH.'wp-admin/includes/plugin.php';
require_once ABSPATH.'wp-admin/includes/theme.php';
$state = json_decode((string) file_get_contents($statePath), true, flags: JSON_THROW_ON_ERROR);
$artifacts = WP_CONTENT_DIR.'/e2e-update-artifacts';
$marker = $artifacts.'/.wp-caregrid-e2e-fixture';
$mode = $argv[1] ?? '';

if ($mode === 'cleanup') {
    if (is_dir($artifacts)) {
        if (! is_file($marker) || ! hash_equals((string) $state['run_id'], (string) file_get_contents($marker))) {
            fwrite(STDERR, "Refusing to remove unmarked update artifacts.\n");
            exit(2);
        }
        foreach (new RecursiveIteratorIterator(new RecursiveDirectoryIterator($artifacts, FilesystemIterator::SKIP_DOTS), RecursiveIteratorIterator::CHILD_FIRST) as $entry) {
            $entry->isDir() ? rmdir($entry->getPathname()) : unlink($entry->getPathname());
        }
        rmdir($artifacts);
    }
    delete_site_transient('update_plugins');
    delete_site_transient('update_themes');
    wp_clean_plugins_cache(false);
    wp_clean_themes_cache(false);
    echo "Local update artifacts and synthetic transients cleared.\n";
    exit;
}

if ($mode !== 'prepare') {
    fwrite(STDERR, "Usage: update-fixtures.php prepare|cleanup\n");
    exit(2);
}
if (! class_exists(ZipArchive::class)) {
    fwrite(STDERR, "PHP ZipArchive is required.\n");
    exit(2);
}
if (file_exists($artifacts) && (! is_file($marker) || ! hash_equals((string) $state['run_id'], (string) file_get_contents($marker)))) {
    fwrite(STDERR, "Refusing to overwrite unmarked update artifacts.\n");
    exit(2);
}
if (! is_plugin_active('e2e-active/e2e-active.php') || get_stylesheet() !== 'e2e-active-theme') {
    fwrite(STDERR, "Run the marked fixture setup before preparing update packages.\n");
    exit(2);
}

wp_mkdir_p($artifacts);
file_put_contents($marker, (string) $state['run_id'], LOCK_EX);
$pluginZip = $artifacts.'/e2e-active-1.0.1.zip';
$themeZip = $artifacts.'/e2e-active-theme-3.0.1.zip';
$writeZip = static function (string $path, array $files): void {
    $zip = new ZipArchive;
    if ($zip->open($path, ZipArchive::CREATE | ZipArchive::OVERWRITE) !== true) {
        throw new RuntimeException('Could not create local fixture ZIP.');
    }
    foreach ($files as $name => $contents) {
        $zip->addFromString($name, $contents);
    }
    $zip->close();
};
$pluginPhp = "<?php\n/**\n * Plugin Name: E2E Active Fixture\n * Version: 1.0.1\n */\n";
$themeCss = "/*\nTheme Name: E2E Active Theme\nVersion: 3.0.1\n*/\n";
$writeZip($pluginZip, [
    'e2e-active/e2e-active.php' => $pluginPhp,
    'e2e-active/.wp-caregrid-e2e-fixture' => (string) $state['run_id'],
]);
$writeZip($themeZip, [
    'e2e-active-theme/style.css' => $themeCss,
    'e2e-active-theme/index.php' => "<?php\n",
    'e2e-active-theme/.wp-caregrid-e2e-fixture' => (string) $state['run_id'],
]);
$origin = 'http://localhost:8318/wp-content/e2e-update-artifacts/';
$pluginsChecked = [];
foreach (get_plugins() as $file => $data) {
    $pluginsChecked[$file] = (string) ($data['Version'] ?? '');
}
$themesChecked = [];
foreach (wp_get_themes() as $slug => $theme) {
    $themesChecked[$slug] = (string) $theme->get('Version');
}
set_site_transient('update_plugins', (object) [
    'last_checked' => time(),
    'checked' => $pluginsChecked,
    'response' => ['e2e-active/e2e-active.php' => (object) [
        'slug' => 'e2e-active', 'plugin' => 'e2e-active/e2e-active.php', 'new_version' => '1.0.1',
        'url' => 'https://updates.example.invalid/e2e-active', 'package' => $origin.'e2e-active-1.0.1.zip',
    ]],
    'no_update' => [], 'translations' => [],
]);
set_site_transient('update_themes', (object) [
    'last_checked' => time(), 'checked' => $themesChecked,
    'response' => ['e2e-active-theme' => ['new_version' => '3.0.1', 'url' => 'https://themes.example.invalid/e2e-active-theme', 'package' => $origin.'e2e-active-theme-3.0.1.zip']],
    'no_update' => [],
]);
echo "Marker-tagged plugin/theme update offers now point to local ZIPs only.\n";
