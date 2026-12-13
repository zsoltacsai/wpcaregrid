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
$kind = $argv[1] ?? '';
$version = $argv[2] ?? '';
$fatal = ($argv[3] ?? '') === 'fatal';
if (! in_array($kind, ['plugin', 'theme'], true) || preg_match('/^\d+\.\d+\.\d+$/D', $version) !== 1) {
    fwrite(STDERR, "Usage: set-update-offer.php plugin|theme X.Y.Z [fatal]\n");
    exit(2);
}
chdir($site);
require $site.'/wp-load.php';
require_once ABSPATH.'wp-admin/includes/plugin.php';
require_once ABSPATH.'wp-admin/includes/theme.php';
$state = json_decode((string) file_get_contents($statePath), true, flags: JSON_THROW_ON_ERROR);
$artifacts = WP_CONTENT_DIR.'/e2e-update-artifacts';
$marker = $artifacts.'/.wp-caregrid-e2e-fixture';
if (! is_file($marker) || ! hash_equals((string) $state['run_id'], (string) file_get_contents($marker))) {
    fwrite(STDERR, "Refusing to use unmarked update artifacts.\n");
    exit(2);
}
if (! class_exists(ZipArchive::class)) {
    fwrite(STDERR, "PHP ZipArchive is required.\n");
    exit(2);
}
$writeZip = static function (string $path, array $files): void {
    $zip = new ZipArchive;
    if ($zip->open($path, ZipArchive::CREATE | ZipArchive::OVERWRITE) !== true) {
        throw new RuntimeException('Could not write the local fixture package.');
    }
    foreach ($files as $name => $contents) {
        $zip->addFromString($name, $contents);
    }
    $zip->close();
};
$origin = 'http://localhost:8318/wp-content/e2e-update-artifacts/';
if ($kind === 'plugin') {
    $file = 'e2e-active/e2e-active.php';
    $current = get_plugins()[$file]['Version'] ?? null;
    if (! is_string($current)) {
        fwrite(STDERR, "Marked active plugin fixture is missing.\n");
        exit(2);
    }
    $package = 'e2e-active-'.$version.($fatal ? '-fatal' : '').'.zip';
    $php = "<?php\n/**\n * Plugin Name: E2E Active Fixture\n * Version: {$version}\n */\n";
    if ($fatal) {
        $php .= "if (! defined('WP_SANDBOX_SCRAPING') && (\$_SERVER['REQUEST_URI'] ?? '') === '/') { throw new RuntimeException('E2E fatal fixture'); }\n";
    }
    $writeZip($artifacts.'/'.$package, [
        'e2e-active/e2e-active.php' => $php,
        'e2e-active/.wp-caregrid-e2e-fixture' => (string) $state['run_id'],
    ]);
    $checked = [];
    foreach (get_plugins() as $pluginFile => $data) {
        $checked[$pluginFile] = (string) ($data['Version'] ?? '');
    }
    set_site_transient('update_plugins', (object) [
        'last_checked' => time(), 'checked' => $checked,
        'response' => [$file => (object) ['slug' => 'e2e-active', 'plugin' => $file, 'new_version' => $version,
            'url' => 'https://updates.example.invalid/e2e-active', 'package' => $origin.$package]],
        'no_update' => [], 'translations' => [],
    ]);
} else {
    $slug = 'e2e-active-theme';
    if (! wp_get_theme($slug)->exists()) {
        fwrite(STDERR, "Marked active theme fixture is missing.\n");
        exit(2);
    }
    $package = $slug.'-'.$version.'.zip';
    $writeZip($artifacts.'/'.$package, [
        $slug.'/style.css' => "/*\nTheme Name: E2E Active Theme\nVersion: {$version}\n*/\n",
        $slug.'/index.php' => "<?php\n",
        $slug.'/.wp-caregrid-e2e-fixture' => (string) $state['run_id'],
    ]);
    $checked = [];
    foreach (wp_get_themes() as $themeSlug => $theme) {
        $checked[$themeSlug] = (string) $theme->get('Version');
    }
    set_site_transient('update_themes', (object) [
        'last_checked' => time(), 'checked' => $checked,
        'response' => [$slug => ['new_version' => $version, 'url' => 'https://themes.example.invalid/e2e-active-theme', 'package' => $origin.$package]],
        'no_update' => [],
    ]);
}
fwrite(STDOUT, "Local {$kind} offer {$version} installed; package is served by the disposable WordPress site.\n");
