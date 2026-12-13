<?php

declare(strict_types=1);

use App\Connector\FunctionalCheckKinds;
use App\Connector\JobQueue;
use App\Connector\JobType;
use App\Models\Website;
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
$job = app(JobQueue::class)->queue($website, JobType::FunctionalCheck, ['checks' => FunctionalCheckKinds::BASE], 'e2e-functional-check');
echo 'Queued one read-only functional check job: '.$job->uuid.PHP_EOL;
