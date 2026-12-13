<?php
declare(strict_types=1);

use App\Backups\BackupReason;
use App\Backups\BackupService;
use App\Backups\BackupType;
use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Models\Website;
use App\Models\WebsiteJob;
use Illuminate\Contracts\Console\Kernel;

$repo = dirname(__DIR__, 3);
$e2e = $repo.'/storage/e2e';
$statePath = $e2e.'/connector-e2e-state.json';
if (getenv('APP_ENV') !== 'e2e' || getenv('CAREGRID_DEPLOYMENT_ENV') !== 'testing'
    || getenv('DB_CONNECTION') !== 'sqlite' || getenv('DB_DATABASE') !== $e2e.'/laravel.sqlite'
    || ! is_file($e2e.'/.wpcaregrid-linux-e2e') || ! is_file($statePath)) {
    fwrite(STDERR, "Unsafe E2E environment; refusing to request a safety backup.\n");
    exit(2);
}
require $repo.'/vendor/autoload.php';
$app = require $repo.'/bootstrap/app.php';
$app->make(Kernel::class)->bootstrap();
$state = json_decode((string) file_get_contents($statePath), true, flags: JSON_THROW_ON_ERROR);
$website = Website::where('uuid', $state['website_uuid'])->firstOrFail();
$failedUpdate = $website->jobs()->where('type', JobType::UpdatePlugin)
    ->where('status', JobStatus::Partial)->where('result_code', 'UPDATED_HEALTH_CRITICAL')->latest('id')->first();
if (! $failedUpdate || ! $website->activeConnector?->isActive()) {
    fwrite(STDERR, "A live Connector and recorded critical update result are required.\n");
    exit(2);
}
$backup = app(BackupService::class)->request($website, BackupReason::Manual, 'system:e2e-safety-backup', BackupType::Full);
fwrite(STDOUT, "Requested FULL safety backup for the marked failed-state fixture; job status={$backup->status->value}.\n");
