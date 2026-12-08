<?php

// Fixture only. TLS is terminated by socat in front of this loopback server; the repository's isolated
// marketing-test router is the only sanctioned exemption from the marketing release gate (it refuses
// anything but loopback clients and APP_ENV=CAREGRID_DEPLOYMENT_ENV=testing).
$_SERVER['HTTPS'] = 'on';
$_SERVER['SERVER_PORT'] = '8543';
$_SERVER['HTTP_HOST'] = 'localhost:8543';

return require getenv('REHEARSAL_SERVER').'/tests/e2e/fixtures/marketing-test-router.php';
