<?php

// Fixture only: serves the throw-away WordPress site so core's post-update loopback
// ("scraping home page") has a real site to reach. TLS is terminated by socat.
$_SERVER['HTTPS'] = 'on';
$_SERVER['SERVER_PORT'] = '8444';
$_SERVER['HTTP_HOST'] = 'localhost:8444';
$dir = getenv('REHEARSAL_WP_DIR');
$path = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
if ($path !== '/' && is_file($dir.'/wp-content'.preg_replace('#^/wp-content#', '', $path)) && str_starts_with($path, '/wp-content/') && ! str_ends_with($path, '.php')) {
    return false;
}
define('WP_USE_THEMES', true);
require $dir.'/wp-config.php';
require ABSPATH.'wp-settings.php';
wp();
require ABSPATH.WPINC.'/template-loader.php';
