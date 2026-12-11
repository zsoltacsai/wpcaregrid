<?php

declare(strict_types=1);

use GuzzleHttp\Client;
use GuzzleHttp\Psr7\Request;
use Illuminate\Foundation\Application;
use phpseclib3\Crypt\AES;

$release = dirname(__DIR__);
require $release.'/vendor/autoload.php';

$classes = [
    Application::class,
    Carbon\Carbon::class,
    Client::class,
    Request::class,
    AES::class,
];
$paths = [];
foreach ($classes as $class) {
    $paths[] = realpath((new ReflectionClass($class))->getFileName());
}
$vendor = dirname(realpath($release.'/vendor/composer'));
$cached = array_keys(opcache_get_status(true)['scripts'] ?? []);
$mixed = false;
foreach (array_merge($paths, get_included_files(), $cached) as $path) {
    if (str_starts_with($path, $vendor.'/') || $path === $release.'/vendor/autoload.php') {
        continue;
    }
    if (in_array($path, $paths, true) || str_contains($path, '/vendor/')
        || (str_contains($path, '/releases/') && ! str_starts_with($path, $release.'/'))) {
        $mixed = true;
    }
}
$result = [
    'sapi' => PHP_SAPI,
    'uid' => posix_geteuid(),
    'pid' => getmypid(),
    'version' => Application::VERSION,
    'release' => $release,
    'vendor' => $vendor,
    'classes' => count($paths),
    'cached_classes' => count(array_intersect($paths, $cached)),
    'mixed' => $mixed,
];
if (isset($_GET['controls']) || isset($argv[1])) {
    $outside = PHP_SAPI === 'cli' ? 'vendor-generations' : 'shared/vendor-generations';
    $file = '/var/lib/wpcaregrid-deploy/production/'.$outside.'/'.basename(dirname($vendor)).'/vendor/autoload.php';
    $result['read_denied'] = @file_get_contents($file) === false;
    $result['write_denied'] = @file_put_contents($vendor.'/write-control', 'changed') === false;
}
echo json_encode($result, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES);
