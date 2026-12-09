<?php

// Fixture only: serves the throw-away WordPress site behind socat TLS. While the fixture restore isolation
// gate is closed (fixture-gate.php), every request gets 503: that is how this fixture "gates the origin".
$_SERVER['HTTPS'] = 'on';
$_SERVER['SERVER_PORT'] = '8544';
$_SERVER['HTTP_HOST'] = 'localhost:8544';
$state = json_decode((string) @file_get_contents(getenv('REHEARSAL_GATE_DIR').'/state.json'), true);
if (! empty($state['active'])) {
    http_response_code(503);
    header('Retry-After: 30');
    echo 'fixture restore gate closed';

    return true;
}
$root = (string) getenv('REHEARSAL_SITE');
$path = (string) parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
if ($path !== '/' && is_file($root.$path)) {
    return false; // the built-in server serves (or executes) the file inside the web root
}
chdir($root);
require $root.'/index.php';
