<?php

declare(strict_types=1);

/**
 * Laravel-side helper for the isolated Connector update rehearsal.
 * Usage: php server.php <laravel-root> <mode> [args]
 * It only touches the throw-away SQLite database of that Laravel copy.
 */

use App\Connector\JobQueue;
use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Connector\PairingCodes;
use App\Models\Connector;
use App\Models\Customer;
use App\Models\Subscription;
use App\Models\Website;
use Illuminate\Contracts\Console\Kernel;
use Illuminate\Support\Str;

$root = $argv[1] ?? '';
$mode = $argv[2] ?? '';
if (! is_file($root.'/bootstrap/app.php')) {
    fwrite(STDERR, "Usage: php server.php <laravel-root> <mode>\n");
    exit(2);
}
require $root.'/vendor/autoload.php';
$app = require $root.'/bootstrap/app.php';
$app->make(Kernel::class)->bootstrap();
if (! str_contains((string) config('database.connections.sqlite.database'), 'rehearsal')) {
    fwrite(STDERR, "Refusing to run: the database is not a rehearsal SQLite file.\n");
    exit(2);
}

$website = fn () => Website::query()->orderByDesc('id')->firstOrFail();

if ($mode === 'seed') {
    $tag = Str::lower(Str::random(8));
    $customer = Customer::factory()->withUser()->create(['email' => "rehearsal+{$tag}@example.invalid"]);
    $subscription = Subscription::factory()->for($customer)->create([
        'stripe_customer_id' => "cus_rehearsal_{$tag}", 'stripe_subscription_id' => "sub_rehearsal_{$tag}",
    ]);
    $site = Website::factory()->for($customer)->create(['subscription_id' => $subscription->id, 'url' => 'https://localhost:8444']);
    echo app(PairingCodes::class)->issue($site, $customer->user), PHP_EOL;
    exit(0);
}

if ($mode === 'inspect') {
    $site = $website();
    $connector = $site->connectors()->latest('id')->first();
    echo json_encode([
        'connector_status' => $connector?->status,
        'connector_version' => $connector?->connector_version,
        'update_status' => $connector?->update_status,
        'jobs_delivered' => $site->jobs()->where('status', 'delivered')->count(),
    ], JSON_UNESCAPED_SLASHES), PHP_EOL;
    exit(0);
}

if ($mode === 'delivered-job') {
    // A job the server has handed to a poller: the server-side lease/execution state.
    $job = app(JobQueue::class)->queue($website(), JobType::GetInventory, [], 'rehearsal');
    $job->forceFill(['status' => JobStatus::Delivered])->save();
    echo "delivered job {$job->uuid}\n";
    exit(0);
}

if ($mode === 'backup-running') {
    // A backup the server believes is in progress for this website (status given as argument).
    $site = $website();
    $backup = $site->backups()->create(['uuid' => (string) Str::uuid(), 'type' => 'full', 'reason' => 'manual',
        'status' => $argv[3] ?? 'running', 'requested_by' => 'rehearsal']);
    echo "backup {$backup->uuid} {$backup->status}\n";
    exit(0);
}

if ($mode === 'clear-backups') {
    $website()->backups()->delete();
    echo "backups cleared\n";
    exit(0);
}

if ($mode === 'clear-jobs') {
    $website()->jobs()->delete();
    echo "jobs cleared\n";
    exit(0);
}

fwrite(STDERR, "Unknown mode.\n");
exit(2);
