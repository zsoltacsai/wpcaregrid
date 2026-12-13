<?php

declare(strict_types=1);

// Test-only Laravel gate exemption for this local Linux E2E runtime. The listener
// must still bind to loopback; a runtime environment value alone grants nothing.
if (PHP_SAPI !== 'cli-server'
    || getenv('APP_ENV') !== 'e2e'
    || getenv('CAREGRID_DEPLOYMENT_ENV') !== 'testing'
    || getenv('MARKETING_RELEASE_ENFORCEMENT_MODE') !== 'testing') {
    http_response_code(404);
    exit;
}

require_once dirname(__DIR__, 3).'/tests/e2e/fixtures/marketing-test-router-policy.php';
if (! wpcg_test_router_client_is_loopback($_SERVER['REMOTE_ADDR'] ?? null)) {
    http_response_code(404);
    exit;
}

if (! defined('WPCG_TEST_RUNTIME')) {
    define('WPCG_TEST_RUNTIME', true);
}

$publicRoot = realpath(dirname(__DIR__, 3).'/public');
$requestPath = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH);
if (! is_string($publicRoot) || ! is_string($requestPath)) {
    http_response_code(404);
    exit;
}

$staticFile = realpath($publicRoot.'/'.ltrim($requestPath, '/'));
if (is_string($staticFile)
    && str_starts_with($staticFile, $publicRoot.DIRECTORY_SEPARATOR)
    && is_file($staticFile)) {
    return false;
}

require $publicRoot.'/index.php';
