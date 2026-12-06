<?php

use WPCareGrid\Connector\Security\Scan\FileWalker;

$connector = dirname(__DIR__, 2).'/wp-caregrid-connector';
spl_autoload_register(static function (string $class) use ($connector): void {
    $prefix = 'WPCareGrid\\Connector\\';
    if (str_starts_with($class, $prefix)) {
        require $connector.'/includes/'.str_replace('\\', '/', substr($class, strlen($prefix))).'.php';
    }
});
function wp_normalize_path($path)
{
    return str_replace('\\', '/', $path);
}
define('ABSPATH', $argv[1].'/');
define('WP_CONTENT_DIR', $argv[1].'/wp-content');
$walker = new FileWalker;
$events = iterator_to_array($walker->files(), false);
echo json_encode(['entry_stat_failed' => @lstat($argv[1].'/.htaccess') === false, 'events' => $events, 'skipped' => $walker->skipped], JSON_THROW_ON_ERROR);
