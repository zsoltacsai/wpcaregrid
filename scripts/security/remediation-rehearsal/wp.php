<?php

declare(strict_types=1);

/**
 * WordPress-side helper for the isolated remediation rehearsal (docs/REMEDIATION_REHEARSAL.md).
 * Usage: php wp.php <rehearsal-site-dir> <mode> [args]
 *
 * It boots the throw-away WordPress site and drives the real Connector over real HTTPS to the
 * rehearsal Laravel. Each mode prints one JSON line. It never contacts anything but the
 * fixture API (loopback) and WordPress.org (checksums / clean files, as the product does).
 */

use WPCareGrid\Connector\Core\Plugin;
use WPCareGrid\Connector\Core\Settings;

$dir = $argv[1] ?? '';
$mode = $argv[2] ?? '';
if (! is_file($dir.'/wp-config.php') || ! str_contains((string) file_get_contents($dir.'/wp-config.php'), 'FIXTURE ONLY (remediation rehearsal)')) {
    fwrite(STDERR, "Refusing to run: not a remediation rehearsal WordPress directory.\n");
    exit(2);
}
if ($mode === 'install') {
    define('WP_INSTALLING', true);
}
if ($mode === 'poll') {
    define('DOING_CRON', true); // the Connector's poll runs from WP-Cron on a real site
}
if (in_array($mode, ['snapshot', 'hash', 'status', 'quarantine', 'plugin'], true)) {
    // Read-only inspection must work while the site is in the Connector's restore maintenance (as WP-CLI does it):
    // a pre-registered enable_maintenance_mode filter. Never used for modes that change or run anything.
    $GLOBALS['wp_filter']['enable_maintenance_mode'][10][] = ['function' => static fn () => false, 'accepted_args' => 1];
}
require $dir.'/wp-config.php';
require_once ABSPATH.'wp-admin/includes/plugin.php';
require_once ABSPATH.'wp-admin/includes/file.php';

$out = static fn (array $v) => print json_encode($v, JSON_UNESCAPED_SLASHES).PHP_EOL;
$abs = static function (string $relative): string {
    // Harness input only, but never let a relative name leave the site: no absolute paths, no '..' segments, no NUL.
    if ($relative === '' || $relative[0] === '/' || str_contains($relative, "\0") || in_array('..', explode('/', $relative), true)) {
        fwrite(STDERR, "Refusing a path outside the fixture site: {$relative}\n");
        exit(2);
    }

    return str_starts_with($relative, 'wp-content/') ? WP_CONTENT_DIR.'/'.substr($relative, 11) : ABSPATH.$relative;
};
$hash = static fn (string $relative) => is_file($abs($relative)) ? hash_file('sha256', $abs($relative)) : null;

if ($mode === 'install') {
    require_once ABSPATH.'wp-admin/includes/upgrade.php';
    wp_install('Remediation Rehearsal Site', 'rehearsal-admin', 'admin@site.example', false, '', wp_generate_password(32));
    update_option('home', 'https://localhost:8544');
    update_option('siteurl', 'https://localhost:8544');
    $results = [];
    foreach (['wp-caregrid-connector/wp-caregrid-connector.php', 'classic-editor/classic-editor.php'] as $plugin) {
        $r = activate_plugin($plugin);
        $results[$plugin] = is_wp_error($r) ? $r->get_error_message() : 'active';
    }
    global $wpdb;
    $out(['wordpress' => get_bloginfo('version'), 'db_server' => $wpdb->db_server_info(), 'plugins' => $results]);
    exit(0);
}

if ($mode === 'pair') {
    $result = Plugin::instance()->pairing()->pair((string) ($argv[3] ?? ''));
    $out(['result' => $result, 'connected' => Settings::is_connected()]);
    exit(0);
}

if ($mode === 'heartbeat') {
    Plugin::instance()->heartbeat()->send();
    $out(['heartbeat' => 'sent', 'version' => WP_CAREGRID_VERSION, 'last_error' => Settings::get('last_error')]);
    exit(0);
}

if ($mode === 'poll') {
    // One poll exactly as WP-Cron runs it (Scheduler::POLL → Plugin::run_poll()).
    $summary = Plugin::instance()->runner()->poll();
    $out(['poll' => $summary, 'last_error' => Settings::get('last_error')]);
    exit(0);
}

if ($mode === 'hash') {
    // sha256 of a site-relative path, or null when the file is missing.
    $out(['path' => $argv[3], 'exists' => is_file($abs($argv[3])), 'sha256' => $hash($argv[3])]);
    exit(0);
}

if ($mode === 'write') {
    // Fixture change: write <content-file> to a site-relative path (a planted sample or a modified official file).
    $target = $abs($argv[3]);
    wp_mkdir_p(dirname($target));
    file_put_contents($target, file_get_contents($argv[4]));
    $out(['wrote' => $argv[3], 'sha256' => $hash($argv[3])]);
    exit(0);
}

if ($mode === 'append') {
    // Fixture change: append a line to an existing site file (simulates tampering with an official file).
    file_put_contents($abs($argv[3]), $argv[4]."\n", FILE_APPEND);
    $out(['appended' => $argv[3], 'sha256' => $hash($argv[3])]);
    exit(0);
}

if ($mode === 'plugin') {
    $file = $argv[3];
    $data = get_plugin_data(WP_PLUGIN_DIR.'/'.$file, false, false);
    $out(['plugin' => $file, 'active' => is_plugin_active($file), 'version' => $data['Version'] ?? null]);
    exit(0);
}

if ($mode === 'activate') {
    $r = activate_plugin($argv[3]);
    $out(['activated' => $argv[3], 'ok' => ! is_wp_error($r)]);
    exit(0);
}

if ($mode === 'quarantine') {
    // What the quarantine store holds (metadata only) and where it is.
    $dir = rtrim((string) WP_CAREGRID_QUARANTINE_DIR, '/');
    $items = [];
    foreach (glob($dir.'/*.json') ?: [] as $f) {
        $m = json_decode((string) file_get_contents($f), true);
        $items[] = ['id' => basename($f, '.json'), 'status' => $m['status'] ?? null, 'original_path' => $m['original_path'] ?? null, 'sha256' => $m['sha256'] ?? null,
            'stored_file_mode' => is_file($dir.'/'.basename($f, '.json').'.quarantined') ? substr(sprintf('%o', fileperms($dir.'/'.basename($f, '.json').'.quarantined')), -4) : null];
    }
    $root = rtrim(wp_normalize_path(ABSPATH), '/');
    $out(['dir' => $dir, 'outside_web_root' => ! str_starts_with(wp_normalize_path($dir).'/', $root.'/'), 'dir_mode' => is_dir($dir) ? substr(sprintf('%o', fileperms($dir)), -4) : null, 'items' => $items]);
    exit(0);
}

if ($mode === 'snapshot') {
    // A small content fingerprint for the restore rehearsal: a marker option and a marker post.
    global $wpdb;
    $out(['marker_option' => get_option('rehearsal_marker'), 'marker_posts' => (int) $wpdb->get_var("SELECT COUNT(*) FROM {$wpdb->posts} WHERE post_title = 'Rehearsal restore marker'"),
        'restore_probe_file' => is_file(WP_CONTENT_DIR.'/uploads/rehearsal-restore-probe.txt') ? trim((string) file_get_contents(WP_CONTENT_DIR.'/uploads/rehearsal-restore-probe.txt')) : null]);
    exit(0);
}

if ($mode === 'mark') {
    // Fixture change between backup and restore: values the restore must put back.
    update_option('rehearsal_marker', $argv[3]);
    file_put_contents(WP_CONTENT_DIR.'/uploads/rehearsal-restore-probe.txt', $argv[3]."\n");
    if (($argv[4] ?? '') === 'post') {
        wp_insert_post(['post_title' => 'Rehearsal restore marker', 'post_status' => 'publish', 'post_content' => 'fixture']);
    }
    $out(['marked' => $argv[3]]);
    exit(0);
}

if ($mode === 'status') {
    $out(['version' => WP_CAREGRID_VERSION, 'connected' => Settings::is_connected(), 'last_error' => Settings::get('last_error'),
        'maintenance' => file_exists(ABSPATH.'.maintenance')]);
    exit(0);
}

fwrite(STDERR, "Unknown mode.\n");
exit(2);
