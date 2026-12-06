<?php

use WPCareGrid\Connector\Security\Malware\FileInspector;

// Run in a separate 128 MiB PHP process so an allocation regression fails the test.
$connector = dirname(__DIR__, 2).'/wp-caregrid-connector';
define('WP_CAREGRID_DIR', $connector);
spl_autoload_register(static function (string $class) use ($connector): void {
    $prefix = 'WPCareGrid\\Connector\\';
    if (str_starts_with($class, $prefix)) {
        require $connector.'/includes/'.str_replace('\\', '/', substr($class, strlen($prefix))).'.php';
    }
});
ini_set('memory_limit', '128M');
$baseline = memory_get_usage(true);
memory_reset_peak_usage();
$results = [];
foreach (array_slice($argv, 1) as $path) {
    $inspector = new FileInspector;
    $finding = $inspector->inspect('wp-content/uploads/probe/.htaccess', $path, null);
    $results[] = [
        'rules' => $finding?->evidence['rules'] ?? [],
        'severity' => $finding?->severity,
        'confidence' => $finding?->confidence,
        'too_large' => $inspector->too_large,
    ];
}
echo json_encode(['limit' => ini_get('memory_limit'), 'peak_delta' => memory_get_peak_usage(true) - $baseline, 'results' => $results], JSON_THROW_ON_ERROR);
