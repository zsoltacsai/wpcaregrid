<?php

declare(strict_types=1);

use WPCareGrid\Connector\Core\Plugin;
use WPCareGrid\Connector\Inventory\InventoryCollector;
use WPCareGrid\Connector\Licenses\LicenseDetector;

$repo = dirname(__DIR__, 3);
$site = $repo.'/storage/e2e/wordpress-site';
if (! is_file($repo.'/storage/e2e/connector-e2e-state.json')) {
    fwrite(STDERR, "Pair the disposable site before reporting inventory.\n");
    exit(2);
}
require $site.'/wp-load.php';
$inventory = (new InventoryCollector(new LicenseDetector))->collect();
$response = Plugin::instance()->api()->post('inventory', $inventory);
if ($response->status !== 202 && $response->status !== 200) {
    fwrite(STDERR, 'Local Connector inventory report was refused (HTTP '.$response->status.").\n");
    exit(1);
}
echo "Real Connector inventory accepted by local Laravel.\n";
