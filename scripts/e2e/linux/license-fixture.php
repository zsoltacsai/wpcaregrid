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
$mode = $argv[1] ?? '';
$value = $argv[2] ?? '';
chdir($site);
require $site.'/wp-load.php';
require_once ABSPATH.'wp-admin/includes/plugin.php';
$state = json_decode((string) file_get_contents($statePath), true, flags: JSON_THROW_ON_ERROR);
$dir = WP_PLUGIN_DIR.'/e2e-license';
$marker = $dir.'/.wp-caregrid-e2e-fixture';
$mu = WPMU_PLUGIN_DIR.'/e2e-license-fixture.php';
if ($mode === 'prepare') {
    if (file_exists($dir) && (! is_file($marker) || ! hash_equals((string) $state['run_id'], (string) file_get_contents($marker)))) {
        fwrite(STDERR, "Refusing to overwrite an unmarked license fixture.\n");
        exit(2);
    }
    wp_mkdir_p($dir);
    file_put_contents($marker, (string) $state['run_id'], LOCK_EX);
    file_put_contents($dir.'/e2e-license.php', "<?php\n/**\n * Plugin Name: E2E License Fixture\n * Version: 1.0.0\n * UpdateURI: https://vendor.example.invalid/e2e-license\n */\n");
    $muCode = <<<'LICENSE_FIXTURE'
<?php
add_filter('wp_caregrid_license_providers', static function (array $providers): array {
    $providers['e2e_license_fixture'] = static function (string $file): ?array {
        if ($file !== 'e2e-license/e2e-license.php' || get_option('e2e_license_fixture_status') !== 'expired') {
            return null;
        }

        return ['status' => 'expired', 'expires_at' => '2025-01-01'];
    };

    return $providers;
});
LICENSE_FIXTURE;
    $muMarker = '// E2E fixture: '.$state['run_id'];
    if (is_file($mu) && ! str_contains((string) file_get_contents($mu), $muMarker)) {
        fwrite(STDERR, "Refusing to overwrite an unmarked MU license fixture.\n");
        exit(2);
    }
    file_put_contents($mu, "<?php\n{$muMarker}\n".str_replace("<?php\n", '', $muCode)."\n", LOCK_EX);
    update_option('e2e_license_fixture_status', 'expired', false);
    fwrite(STDOUT, "Marker-tagged license plugin and detector fixture prepared.\n");
    exit(0);
}
if ($mode === 'status' && in_array($value, ['expired', 'unknown'], true)) {
    update_option('e2e_license_fixture_status', $value, false);
    fwrite(STDOUT, "License detector fixture status set to {$value}.\n");
    exit(0);
}
if ($mode === 'offer' && preg_match('/^\d+\.\d+\.\d+$/D', $value) === 1) {
    if (! is_file($marker) || ! hash_equals((string) $state['run_id'], (string) file_get_contents($marker))) {
        fwrite(STDERR, "Marked license plugin fixture is missing.\n");
        exit(2);
    }
    $zip = new ZipArchive;
    $package = 'e2e-license-'.$value.'.zip';
    if ($zip->open(WP_CONTENT_DIR.'/e2e-update-artifacts/'.$package, ZipArchive::CREATE | ZipArchive::OVERWRITE) !== true) {
        fwrite(STDERR, "Could not create the local license fixture package.\n");
        exit(1);
    }
    $zip->addFromString('e2e-license/e2e-license.php', "<?php\n/**\n * Plugin Name: E2E License Fixture\n * Version: {$value}\n * UpdateURI: https://vendor.example.invalid/e2e-license\n */\n");
    $zip->addFromString('e2e-license/.wp-caregrid-e2e-fixture', (string) $state['run_id']);
    $zip->close();
    $checked = [];
    foreach (get_plugins() as $file => $data) {
        $checked[$file] = (string) ($data['Version'] ?? '');
    }
    set_site_transient('update_plugins', (object) [
        'last_checked' => time(), 'checked' => $checked,
        'response' => ['e2e-license/e2e-license.php' => (object) [
            'slug' => 'e2e-license', 'plugin' => 'e2e-license/e2e-license.php', 'new_version' => $value,
            'url' => 'https://vendor.example.invalid/e2e-license',
            'package' => 'http://localhost:8318/wp-content/e2e-update-artifacts/'.$package,
        ]],
        'no_update' => [], 'translations' => [],
    ]);
    fwrite(STDOUT, "Local license fixture offer {$value} installed.\n");
    exit(0);
}
if ($mode === 'no-offer') {
    $checked = [];
    foreach (get_plugins() as $file => $data) {
        $checked[$file] = (string) ($data['Version'] ?? '');
    }
    set_site_transient('update_plugins', (object) ['last_checked' => time(), 'checked' => $checked, 'response' => [], 'no_update' => [], 'translations' => []]);
    fwrite(STDOUT, "Plugin update offers cleared without contacting an update provider.\n");
    exit(0);
}
fwrite(STDERR, "Usage: license-fixture.php prepare|status expired|unknown|offer X.Y.Z|no-offer\n");
exit(2);
