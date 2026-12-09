<?php

declare(strict_types=1);

/**
 * WordPress-side helper for the isolated Connector update rehearsal.
 * Usage: php wp.php <rehearsal-wp-dir> <mode> [args]
 * It boots the throw-away WordPress site (wp-config.php in that directory) and
 * drives the real plugin, core upgrader and real HTTP to the rehearsal Laravel.
 */

use WPCareGrid\Connector\Backups\TempDir;
use WPCareGrid\Connector\Core\Lock;
use WPCareGrid\Connector\Core\Plugin;
use WPCareGrid\Connector\Core\Settings;
use WPCareGrid\Connector\Jobs\JobStore;
use WPCareGrid\Connector\Updates\ConnectorUpdater;

$dir = $argv[1] ?? '';
$mode = $argv[2] ?? '';
if (! is_file($dir.'/wp-config.php') || ! str_contains(file_get_contents($dir.'/wp-config.php'), 'rehearsal-')) {
    fwrite(STDERR, "Refusing to run: not a rehearsal WordPress directory.\n");
    exit(2);
}
if ($mode === 'cron-update' && ! defined('DOING_CRON')) {
    // WordPress's background updater runs inside cron: core then keeps an active plugin active.
    define('DOING_CRON', true);
}
require $dir.'/wp-config.php';
require ABSPATH.'wp-settings.php';
require_once ABSPATH.'wp-admin/includes/plugin.php';
require_once ABSPATH.'wp-admin/includes/file.php';
require_once ABSPATH.'wp-admin/includes/misc.php';
require_once ABSPATH.'wp-admin/includes/class-wp-upgrader.php';
require_once ABSPATH.'wp-admin/includes/update.php';

$out = static fn (array $v) => print json_encode($v, JSON_UNESCAPED_SLASHES).PHP_EOL;

if ($mode === 'pair') {
    $result = Plugin::instance()->pairing()->pair((string) ($argv[3] ?? ''));
    $out(['result' => $result, 'connected' => Settings::is_connected()]);
    exit(0);
}

if ($mode === 'heartbeat') {
    Plugin::instance()->heartbeat()->send();
    $out(['version' => WP_CAREGRID_VERSION, 'heartbeat' => 'sent']);
    exit(0);
}

if ($mode === 'status') {
    $out([
        'version' => WP_CAREGRID_VERSION,
        'connected' => Settings::is_connected(),
        'automatic_updates' => Settings::get('automatic_updates'),
        'connector_update' => Settings::get('connector_update'),
        'blocked' => (new ConnectorUpdater(Plugin::instance()->api()))->blocked(),
        'plugin_header_version' => get_plugin_data(WP_PLUGIN_DIR.'/'.ConnectorUpdater::PLUGIN)['Version'],
        'plugin_active' => is_plugin_active(ConnectorUpdater::PLUGIN),
        'core_maintenance_file' => file_exists(ABSPATH.'.maintenance'),
        'lease_row_present' => Lock::inspect() !== null,
        'download_dirs_left' => array_map('basename', glob(TempDir::path().'/update-*') ?: []),
    ]);
    exit(0);
}

if ($mode === 'set-option') {
    Settings::update([$argv[3] => filter_var($argv[4], FILTER_VALIDATE_BOOL, FILTER_NULL_ON_FAILURE) ?? $argv[4]]);
    $out(['set' => $argv[3]]);
    exit(0);
}

if ($mode === 'check') {
    // What WordPress's own update check yields for the connector (real HTTP to the API).
    delete_site_transient('update_plugins');
    wp_update_plugins();
    $t = get_site_transient('update_plugins');
    $r = $t->response[ConnectorUpdater::PLUGIN] ?? null;
    $out(['offered' => $r !== null, 'new_version' => $r->new_version ?? null, 'autoupdate' => $r->autoupdate ?? null,
        'package_host' => $r ? parse_url($r->package, PHP_URL_HOST).':'.parse_url($r->package, PHP_URL_PORT) : null]);
    exit(0);
}

if ($mode === 'hold-lease') {
    // Another poller holds the shared poll lease.
    global $wpdb;
    $wpdb->replace($wpdb->options, ['option_name' => Lock::optionName(),
        'option_value' => sprintf('%010d:%s', time() + Lock::TTL, str_repeat('f', 64)), 'autoload' => 'no']);
    $out(['lease' => 'held by another poller']);
    exit(0);
}

if ($mode === 'drop-lease') {
    global $wpdb;
    $wpdb->delete($wpdb->options, ['option_name' => Lock::optionName()]);
    $out(['lease' => 'dropped']);
    exit(0);
}

if ($mode === 'begin-job') {
    // A poll job still running on the site.
    (new JobStore)->begin(wp_generate_uuid4(), 'BACKUP_FULL');
    $out(['job' => 'running']);
    exit(0);
}

if ($mode === 'clear-jobs') {
    delete_option('wp_caregrid_jobs');
    $out(['jobs' => 'cleared']);
    exit(0);
}

if ($mode === 'backup-run') {
    // Local backup-run record created <age> seconds ago (900 s is the poll-lease TTL).
    update_option('wp_caregrid_backup_runs', ['rehearsal' => ['created_at' => gmdate('c', time() - (int) ($argv[3] ?? 0))]]);
    $out(['backup_run_age_seconds' => (int) ($argv[3] ?? 0)]);
    exit(0);
}

if ($mode === 'clear-backup-runs') {
    delete_option('wp_caregrid_backup_runs');
    $out(['backup_runs' => 'cleared']);
    exit(0);
}

if ($mode === 'veto') {
    // Another plugin vetoes this item before ours runs.
    add_filter('auto_update_plugin', static fn ($u, $item) => ($item->plugin ?? '') === ConnectorUpdater::PLUGIN ? false : $u, 5, 2);
    delete_site_transient('update_plugins');
    wp_update_plugins();
    $item = get_site_transient('update_plugins')->response[ConnectorUpdater::PLUGIN] ?? null;
    $out(['item' => $item !== null, 'auto_update_plugin' => $item ? apply_filters('auto_update_plugin', null, $item) : null]);
    exit(0);
}

if ($mode === 'release') {
    // Raw release metadata as the server returns it (download_url is a short-lived capability URL; fixture only).
    $response = Plugin::instance()->api()->get('release');
    echo json_encode(['http_ok' => $response->ok(), 'release' => $response->data['release'] ?? null], JSON_UNESCAPED_SLASHES).PHP_EOL;
    exit(0);
}

if ($mode === 'upgrade') {
    // The same path WordPress takes: Plugin_Upgrader::upgrade() on the offered update ("cached": use the stored list).
    if (($argv[3] ?? '') !== 'cached') {
        delete_site_transient('update_plugins');
        wp_update_plugins();
    }
    $skin = new Automatic_Upgrader_Skin;
    $upgrader = new Plugin_Upgrader($skin);
    $result = $upgrader->upgrade(ConnectorUpdater::PLUGIN);
    $out([
        'result' => is_wp_error($result) ? 'WP_Error:'.$result->get_error_code().':'.$result->get_error_message() : var_export($result, true),
        'skin_errors' => $skin->get_upgrade_messages(),
        'connector_update' => Settings::get('connector_update'),
        'tmp_leftovers' => glob(WP_CONTENT_DIR.'/**/update-*') ?: [],
    ]);
    exit(0);
}

if ($mode === 'activate') {
    $r = activate_plugin('wp-caregrid-connector/wp-caregrid-connector.php');
    $out(['activated' => ! is_wp_error($r)]);
    exit(0);
}

if ($mode === 'clear-update-state') {
    Settings::update(['connector_update' => null]);
    $out(['cleared' => true]);
    exit(0);
}

if ($mode === 'cron-update') {
    // The real background auto-updater (WP_Automatic_Updater) as wp-cron runs it. With the argument
    // "cached" it uses the update list already stored by an earlier check instead of refreshing it.
    if (($argv[3] ?? '') !== 'cached') {
        delete_site_transient('update_plugins');
        wp_update_plugins();
    }
    wp_maybe_auto_update();
    $out(['ran' => 'wp_maybe_auto_update', 'connector_update' => Settings::get('connector_update'),
        'installed_header_version' => get_plugin_data(WP_PLUGIN_DIR.'/'.ConnectorUpdater::PLUGIN)['Version'],
        'active' => is_plugin_active(ConnectorUpdater::PLUGIN),
        'core_maintenance_file' => file_exists(ABSPATH.'.maintenance')]);
    exit(0);
}

if ($mode === 'auto') {
    // Core's background auto-updater decision, the way wp_maybe_auto_update() asks it.
    delete_site_transient('update_plugins');
    wp_update_plugins();
    $t = get_site_transient('update_plugins');
    $item = $t->response[ConnectorUpdater::PLUGIN] ?? null;
    $decision = $item ? apply_filters('auto_update_plugin', null, $item) : null;
    $out(['item' => $item !== null, 'auto_update_plugin' => $decision]);
    exit(0);
}

fwrite(STDERR, "Unknown mode.\n");
exit(2);
