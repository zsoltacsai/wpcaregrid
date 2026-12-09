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
if (in_array($mode, ['install', 'install-blank'], true)) {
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

if ($mode === 'install-blank') {
    // A blank WordPress on a site directory/database of its own (operator-assisted restore target): core only, no plugins
    // activated, same home/siteurl as the fixture site. The admin password is generated and thrown away.
    require_once ABSPATH.'wp-admin/includes/upgrade.php';
    wp_install('Blank restore target', 'blank-admin', 'blank@site.example.invalid', false, '', wp_generate_password(32));
    update_option('home', 'https://localhost:8544');
    update_option('siteurl', 'https://localhost:8544');
    global $wpdb;
    $out(['wordpress' => get_bloginfo('version'), 'db_server' => $wpdb->db_server_info(), 'table_prefix' => $wpdb->prefix, 'posts' => (int) $wpdb->get_var("SELECT COUNT(*) FROM {$wpdb->posts}")]);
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

// --- Operator-assisted restore rehearsal (docs/OPERATOR_ASSISTED_RESTORE.md) ---

if ($mode === 'seed-content') {
    // Realistic demo content on the fixture site: users, categories/tags, posts and pages (utf-8 incl. emoji, quotes and
    // backslashes, one large post), media uploads (real PNGs with generated sizes, a PDF-named blob, one large file), comments,
    // a menu, plugin options and a custom option with a serialized value that holds the site URL. Fixture only.
    require_once ABSPATH.'wp-admin/includes/image.php';
    require_once ABSPATH.'wp-admin/includes/media.php';
    global $wpdb;
    foreach (['akismet/akismet.php', 'contact-form-7/wp-contact-form-7.php'] as $plugin) {
        activate_plugin($plugin);
    }
    $fixtureRoot = dirname($dir);
    $pw = static fn () => wp_generate_password(24, false);
    $creds = ['rehearsal-admin' => $pw()];
    wp_set_password($creds['rehearsal-admin'], (int) get_user_by('login', 'rehearsal-admin')->ID);
    $users = [];
    foreach ([['anna.kovacs', 'editor'], ['bela.nagy', 'author'], ['csilla.szabo', 'author'], ['dani.toth', 'subscriber'], ['eszter.varga', 'contributor']] as [$login, $role]) {
        $creds[$login] = $pw();
        $users[$login] = wp_insert_user(['user_login' => $login, 'user_pass' => $creds[$login], 'user_email' => $login.'@site.example.invalid', 'role' => $role,
            'display_name' => ucwords(str_replace('.', ' ', $login)), 'description' => "Bio of {$login}: árvíztűrő tükörfúrógép."]);
    }
    file_put_contents($fixtureRoot.'/wp-users.json', json_encode($creds));
    chmod($fixtureRoot.'/wp-users.json', 0600);

    $cats = array_map(fn ($n) => wp_insert_term($n, 'category')['term_id'], ['News', 'Guides', 'Rólunk', 'Support']);
    $tags = ['maintenance', 'backup', 'wordpress', 'karbantartás'];
    mt_srand(20261208); // content is the same on every run; only ids/dates differ by run
    $mkpng = function (string $path, int $w, int $h, int $seed) {
        $im = imagecreatetruecolor($w, $h);
        for ($i = 0; $i < 12; $i++) {
            imagefilledrectangle($im, mt_rand(0, $w), mt_rand(0, $h), mt_rand(0, $w), mt_rand(0, $h), imagecolorallocate($im, mt_rand(0, 255), mt_rand(0, 255), mt_rand(0, 255)));
        }
        imagepng($im, $path);
        imagedestroy($im);
    };
    $attach = function (string $name, string $bytesPath, string $mime, int $parent = 0) {
        $bits = wp_upload_bits($name, null, file_get_contents($bytesPath));
        $id = wp_insert_attachment(['post_mime_type' => $mime, 'post_title' => pathinfo($name, PATHINFO_FILENAME), 'post_status' => 'inherit', 'guid' => $bits['url']], $bits['file'], $parent);
        if (str_starts_with($mime, 'image/')) {
            wp_update_attachment_metadata($id, wp_generate_attachment_metadata($id, $bits['file']));
        }

        return $id;
    };
    $tmp = sys_get_temp_dir().'/wpcg-seed-'.getmypid();
    mkdir($tmp);
    $images = [];
    for ($i = 1; $i <= 18; $i++) {
        $mkpng("$tmp/photo-$i.png", 1600, 1000, $i);
        $images[] = $attach("photo-$i.png", "$tmp/photo-$i.png", 'image/png');
    }
    file_put_contents("$tmp/price-list.pdf", random_bytes(1_500_000));
    $attach('price-list.pdf', "$tmp/price-list.pdf", 'application/pdf');
    file_put_contents("$tmp/catalogue-2026.pdf", random_bytes(24 * 1024 * 1024)); // one large, incompressible file
    $attach('catalogue-2026.pdf', "$tmp/catalogue-2026.pdf", 'application/pdf');
    foreach (glob("$tmp/*") as $f) {
        unlink($f);
    }
    rmdir($tmp);

    $author_ids = array_values($users);
    $postIds = [];
    for ($i = 1; $i <= 14; $i++) {
        $body = "<!-- wp:paragraph -->\n<p>Post {$i}: \"quoted\" and 'single' text, a backslash \\ and a path C:\\temp\\x, árvíztűrő tükörfúrógép, 日本語, emoji 🚀🔧.</p>\n<!-- /wp:paragraph -->\n"
            ."<!-- wp:paragraph -->\n<p>Line two with a link to <a href=\"https://localhost:8544/sample-page/\">the sample page</a>.</p>\n<!-- /wp:paragraph -->\n";
        if ($i === 7) {
            $body .= str_repeat("<p>Long post paragraph for a LONGTEXT value, 0123456789 abcdefghijklmnopqrstuvwxyz.</p>\n", 2500);
        }
        $postIds[] = $id = wp_insert_post(['post_title' => "Demo post {$i} ".($i % 3 === 0 ? 'Karbantartás' : 'Update notes'), 'post_name' => "demo-post-{$i}", 'post_content' => $body, 'post_excerpt' => "Excerpt {$i}",
            'post_status' => $i === 14 ? 'draft' : 'publish', 'post_author' => $author_ids[$i % count($author_ids)], 'post_category' => [$cats[$i % count($cats)]], 'tags_input' => [$tags[$i % 4], $tags[($i + 1) % 4]]]);
        set_post_thumbnail($id, $images[$i % count($images)]);
        update_post_meta($id, '_demo_seo', ['title' => "SEO {$i}", 'canonical' => "https://localhost:8544/demo-post-{$i}/", 'robots' => ['index', 'follow']]); // serialized, holds the site URL
        update_post_meta($id, '_demo_views', (string) ($i * 37));
        if ($i % 4 === 0) {
            wp_insert_comment(['comment_post_ID' => $id, 'comment_author' => 'Visitor '.$i, 'comment_author_email' => "visitor{$i}@site.example.invalid", 'comment_content' => "Köszönöm! \"Nice\" post {$i} 👍", 'comment_approved' => 1]);
        }
    }
    $pages = [];
    foreach (['Sample Page' => 'sample-page', 'About us' => 'about-us', 'Support' => 'support', 'Contact' => 'contact', 'Karbantartási szabályzat' => 'karbantartasi-szabalyzat'] as $title => $slug) {
        $pages[] = wp_insert_post(['post_type' => 'page', 'post_title' => $title, 'post_name' => $slug, 'post_status' => 'publish', 'post_content' => "<!-- wp:paragraph -->\n<p>{$title} page body.</p>\n<!-- /wp:paragraph -->"]);
    }
    $cf7 = wp_insert_post(['post_type' => 'wpcf7_contact_form', 'post_title' => 'Contact form 1', 'post_status' => 'publish', 'post_content' => '']);
    update_post_meta($cf7, '_form', "<label>Your name [text* your-name]</label>\n<label>Your email [email* your-email]</label>\n<label>Message [textarea your-message]</label>\n[submit \"Send\"]");
    update_post_meta($cf7, '_mail', ['active' => true, 'subject' => 'Demo form', 'sender' => 'Demo <wordpress@site.example.invalid>', 'recipient' => 'office@site.example.invalid', 'body' => "From: [your-name]\n[your-message]", 'additional_headers' => 'Reply-To: [your-email]']);
    $menu = wp_create_nav_menu('Primary');
    foreach ($pages as $n => $pid) {
        wp_update_nav_menu_item($menu, 0, ['menu-item-type' => 'post_type', 'menu-item-object' => 'page', 'menu-item-object-id' => $pid, 'menu-item-status' => 'publish', 'menu-item-position' => $n + 1]);
    }
    update_option('blogdescription', 'Demo site for the operator-assisted restore rehearsal');
    update_option('permalink_structure', '/%postname%/');
    update_option('posts_per_page', 7);
    update_option('show_on_front', 'page');
    update_option('page_on_front', $pages[0]);
    update_option('akismet_strictness', '1');
    update_option('wpcf7', ['version' => '6.2.6', 'bulk_validate' => ['timestamp' => 1796000000, 'version' => '6.2.6', 'count_valid' => 1, 'count_invalid' => 0]]);
    update_option('rehearsal_demo_settings', ['support_url' => 'https://localhost:8544/support/', 'banner' => 'Zárva ünnepnapokon 🎄', 'nested' => ['logo' => 'https://localhost:8544/wp-content/uploads/photo-1.png', 'ids' => [1, 2, 3]]]);
    update_option('rehearsal_json_setting', json_encode(['home' => 'https://localhost:8544/', 'items' => ['a', 'b']]));
    foreach (['wp-content/mu-plugins/rehearsal-demo-notes.txt' => "Demo note file in wp-content.\n"] as $rel => $content) {
        file_put_contents(ABSPATH.$rel, $content);
    }
    file_put_contents(ABSPATH.'robots.txt', "User-agent: *\nDisallow: /wp-admin/\n");
    file_put_contents(ABSPATH.'.htaccess', "# BEGIN WordPress\n<IfModule mod_rewrite.c>\nRewriteEngine On\nRewriteRule . /index.php [L]\n</IfModule>\n# END WordPress\n");
    flush_rewrite_rules();
    $out(['users' => count($creds), 'posts' => count($postIds), 'pages' => count($pages), 'attachments' => count($images) + 2, 'comments' => (int) $wpdb->get_var("SELECT COUNT(*) FROM {$wpdb->comments}")]);
    exit(0);
}

if ($mode === 'mutate') {
    // Visible damage after the backup: files deleted/changed/added, posts edited and deleted, a user removed, options changed.
    global $wpdb;
    require_once ABSPATH.'wp-admin/includes/user.php';
    $done = [];
    $up = WP_CONTENT_DIR.'/uploads';
    foreach (glob($up.'/*/*/photo-{1,2,3}.png', GLOB_BRACE) ?: [] as $f) {
        unlink($f);
        $done[] = 'deleted '.substr($f, strlen(WP_CONTENT_DIR) + 1);
    }
    $akismet = WP_CONTENT_DIR.'/plugins/akismet';
    $files = new RecursiveIteratorIterator(new RecursiveDirectoryIterator($akismet, FilesystemIterator::SKIP_DOTS), RecursiveIteratorIterator::CHILD_FIRST);
    foreach ($files as $f) {
        $f->isDir() ? rmdir($f->getPathname()) : unlink($f->getPathname());
    }
    rmdir($akismet);
    $done[] = 'deleted plugins/akismet (whole directory)';
    file_put_contents(WP_CONTENT_DIR.'/plugins/classic-editor/classic-editor.php', "\n// tampered after the backup\n", FILE_APPEND);
    file_put_contents(WP_CONTENT_DIR.'/uploads/unexpected-after-backup.txt', "added after the backup\n");
    $done[] = 'modified plugins/classic-editor/classic-editor.php; added uploads/unexpected-after-backup.txt';
    wp_delete_post((int) $wpdb->get_var("SELECT ID FROM {$wpdb->posts} WHERE post_name='demo-post-3'"), true);
    wp_delete_post((int) $wpdb->get_var("SELECT ID FROM {$wpdb->posts} WHERE post_name='contact'"), true);
    $id = (int) $wpdb->get_var("SELECT ID FROM {$wpdb->posts} WHERE post_name='demo-post-5'");
    wp_update_post(['ID' => $id, 'post_title' => 'DEFACED', 'post_content' => 'edited after the backup']);
    update_post_meta($id, '_demo_views', '999999');
    wp_delete_user((int) get_user_by('login', 'csilla.szabo')->ID);
    update_option('blogname', 'Changed after the backup');
    update_option('posts_per_page', 3);
    update_option('rehearsal_demo_settings', ['support_url' => 'https://elsewhere.example.invalid/']);
    delete_option('akismet_strictness');
    $done[] = 'deleted posts demo-post-3 and page contact; edited demo-post-5; deleted user csilla.szabo; changed blogname, posts_per_page, rehearsal_demo_settings; deleted akismet_strictness';
    $out(['mutations' => $done]);
    exit(0);
}

if ($mode === 'dbsum') {
    // Content checksum of the tables that carry the site (posts, meta, comments, terms, users, options), as SHA-256 over every
    // row ordered by primary key. Left out, like the backup's database dump leaves them out: transients and the Connector's
    // own options (wp_caregrid_*); and the per-login session tokens in usermeta, which change on every sign-in.
    // Argument 'nocron' also leaves out the cron option (the Connector reschedules its own events when it is paired again).
    global $wpdb;
    $p = $wpdb->prefix;
    $tables = [
        'posts' => ['ID', ''], 'postmeta' => ['meta_id', ''], 'comments' => ['comment_ID', ''], 'commentmeta' => ['meta_id', ''],
        'terms' => ['term_id', ''], 'term_taxonomy' => ['term_taxonomy_id', ''], 'term_relationships' => ['object_id, term_taxonomy_id', ''], 'termmeta' => ['meta_id', ''],
        'users' => ['ID', ''], 'usermeta' => ['umeta_id', " WHERE meta_key <> 'session_tokens'"],
        'options' => ['option_name', " WHERE option_name NOT LIKE '\\_transient\\_%' AND option_name NOT LIKE '\\_site\\_transient\\_%' AND option_name NOT LIKE 'wp\\_caregrid\\_%'".(($argv[3] ?? '') === 'nocron' ? " AND option_name <> 'cron'" : '')],
    ];
    $result = [];
    $all = hash_init('sha256');
    foreach ($tables as $t => [$order, $where]) {
        $h = hash_init('sha256');
        $n = 0;
        $q = $wpdb->dbh->query("SELECT * FROM `{$p}{$t}`{$where} ORDER BY {$order}", MYSQLI_USE_RESULT);
        while ($row = $q->fetch_assoc()) {
            hash_update($h, json_encode($row, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE)."\n");
            $n++;
        }
        $q->free();
        $sum = hash_final($h);
        hash_update($all, "{$t}:{$n}:{$sum}\n");
        $result[$t] = ['rows' => $n, 'sha256' => $sum];
    }
    $out(['dbsum' => hash_final($all), 'tables' => $result, 'charset' => $wpdb->charset, 'prefix' => $p]);
    exit(0);
}

fwrite(STDERR, "Unknown mode.\n");
exit(2);
