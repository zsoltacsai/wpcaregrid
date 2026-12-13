<?php

declare(strict_types=1);

use App\Models\Website;
use App\Models\WebsiteEvent;
use Illuminate\Contracts\Console\Kernel;

$repo = dirname(__DIR__, 3);
$e2e = $repo.'/storage/e2e';
$statePath = $e2e.'/connector-e2e-state.json';
if (getenv('APP_ENV') !== 'e2e' || getenv('CAREGRID_DEPLOYMENT_ENV') !== 'testing'
    || getenv('DB_CONNECTION') !== 'sqlite' || getenv('DB_DATABASE') !== $e2e.'/laravel.sqlite'
    || ! is_file($statePath)) {
    fwrite(STDERR, "Unsafe E2E environment or missing local pairing state.\n");
    exit(2);
}
require $repo.'/vendor/autoload.php';
$app = require $repo.'/bootstrap/app.php';
$app->make(Kernel::class)->bootstrap();
$state = json_decode((string) file_get_contents($statePath), true, flags: JSON_THROW_ON_ERROR);
$website = Website::where('uuid', $state['website_uuid'] ?? null)->firstOrFail();
$event = WebsiteEvent::where('website_id', $website->id)->where('event', 'update.functional_check')->latest('id')->first();
if (! $event || ($event->data['check_result'] ?? null) !== 'unknown' || ($event->data['level'] ?? null) !== 'health_check') {
    fwrite(STDERR, "The local loopback functional check did not resolve to unknown/health_check.\n");
    exit(1);
}
echo "Blocked-loopback check recorded unknown at health_check level; no functional_http claim.\n";
