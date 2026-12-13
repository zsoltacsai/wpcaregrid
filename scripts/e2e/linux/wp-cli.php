<?php

declare(strict_types=1);

$repo = dirname(__DIR__, 3);
$site = $repo.'/storage/e2e/wordpress-site';
if (! is_file($site.'/wp-config.php')) {
    fwrite(STDERR, "Missing disposable WordPress site; run setup.sh first.\n");
    exit(2);
}
chdir($site);
if (($argv[1] ?? '') === 'install') {
    define('WP_INSTALLING', true);
}
require $site.'/wp-load.php';
require_once ABSPATH.'wp-admin/includes/upgrade.php';
require_once ABSPATH.'wp-admin/includes/plugin.php';

$command = $argv[1] ?? '';
if ($command === 'install') {
    if (! get_option('siteurl')) {
        $result = wp_install('CareGrid E2E', 'e2e-admin', 'admin@site.invalid', false, '', wp_generate_password(40));
        if (is_wp_error($result)) {
            fwrite(STDERR, "wp_install failed.\n");
            exit(1);
        }
        update_option('permalink_structure', '/%postname%/');
    }
    update_option('home', 'http://localhost:8318');
    update_option('siteurl', 'http://localhost:8318');
    if (! is_plugin_active('wp-caregrid-connector/wp-caregrid-connector.php')) {
        $error = activate_plugin('wp-caregrid-connector/wp-caregrid-connector.php');
        if (is_wp_error($error)) {
            fwrite(STDERR, "Connector activation failed.\n");
            exit(1);
        }
    }
    echo 'WordPress '.get_bloginfo('version').' installed; Connector '.get_plugin_data(WP_PLUGIN_DIR.'/wp-caregrid-connector/wp-caregrid-connector.php')['Version']." active.\n";
    exit;
}
if ($command === 'status') {
    echo wp_json_encode(['url' => home_url('/'), 'version' => get_bloginfo('version'), 'connector_active' => is_plugin_active('wp-caregrid-connector/wp-caregrid-connector.php')], JSON_UNESCAPED_SLASHES)."\n";
    exit;
}
fwrite(STDERR, "Usage: wp-cli.php install|status\n");
exit(2);
