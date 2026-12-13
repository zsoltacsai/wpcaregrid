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
$path = $site.'/wp-content/mu-plugins/e2e-slow-upgrader.php';
$state = json_decode((string) file_get_contents($statePath), true, flags: JSON_THROW_ON_ERROR);
$marker = '// E2E fixture: '.$state['run_id'];
if ($mode === 'prepare') {
    if (is_file($path) && ! str_contains((string) file_get_contents($path), $marker)) {
        fwrite(STDERR, "Refusing to overwrite an unmarked slow-upgrader fixture.\n");
        exit(2);
    }
    $code = "<?php\n{$marker}\nadd_filter('upgrader_pre_install', static function (\$response, array \$hookExtra) {\n".
        "    if ((\$hookExtra['plugin'] ?? null) === 'e2e-active/e2e-active.php') {\n".
        "        update_option('e2e_slow_upgrader_started', time(), false);\n".
        "        sleep(120);\n".
        "    }\n".
        "    return \$response;\n".
        "}, 10, 2);\n";
    if (file_put_contents($path, $code, LOCK_EX) === false) {
        fwrite(STDERR, "Could not install the local slow-upgrader fixture.\n");
        exit(1);
    }
    echo "Marker-tagged 120-second upgrader hook installed for the local fixture only.\n";
    exit(0);
}
if ($mode === 'cleanup') {
    if (is_file($path)) {
        if (! str_contains((string) file_get_contents($path), $marker)) {
            fwrite(STDERR, "Refusing to remove an unmarked slow-upgrader fixture.\n");
            exit(2);
        }
        unlink($path);
    }
    echo "Marked slow-upgrader hook removed.\n";
    exit(0);
}
fwrite(STDERR, "Usage: prepare-interruption-fixture.php prepare|cleanup\n");
exit(2);
