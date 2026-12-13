<?php

declare(strict_types=1);

use App\Connector\PairingCodes;
use App\Models\Customer;
use App\Models\Subscription;
use App\Models\Website;
use Illuminate\Contracts\Console\Kernel;

$repo = dirname(__DIR__, 3);
$e2e = $repo.'/storage/e2e';
$statePath = $e2e.'/connector-e2e-state.json';
if (getenv('APP_ENV') !== 'e2e'
    || getenv('CAREGRID_DEPLOYMENT_ENV') !== 'testing'
    || getenv('DB_CONNECTION') !== 'sqlite'
    || getenv('DB_DATABASE') !== $e2e.'/laravel.sqlite'
    || is_file($statePath)) {
    fwrite(STDERR, "Unsafe E2E environment or existing pairing state; refusing to seed.\n");
    exit(2);
}

require $repo.'/vendor/autoload.php';
$app = require $repo.'/bootstrap/app.php';
$app->make(Kernel::class)->bootstrap();

$customer = Customer::factory()->withUser()->create([
    'email' => 'linux-e2e-'.bin2hex(random_bytes(6)).'@site.invalid',
    'first_name' => 'Linux',
    'last_name' => 'E2E Fixture',
]);
$subscription = Subscription::factory()->for($customer)->create([
    'stripe_customer_id' => 'cus_e2e_'.bin2hex(random_bytes(6)),
    'stripe_subscription_id' => 'sub_e2e_'.bin2hex(random_bytes(6)),
]);
$website = Website::factory()->for($customer)->create([
    'subscription_id' => $subscription->id,
    'url' => 'http://localhost:8318',
]);
$code = app(PairingCodes::class)->issue($website);
$state = [
    'run_id' => bin2hex(random_bytes(16)),
    'pairing_code' => $code,
    'website_uuid' => $website->uuid,
    'website_url' => $website->url,
];
if (file_put_contents($statePath, json_encode($state, JSON_PRETTY_PRINT | JSON_THROW_ON_ERROR), LOCK_EX) === false) {
    fwrite(STDERR, "Could not save local pairing state.\n");
    exit(1);
}
chmod($statePath, 0600);
fwrite(STDOUT, "Synthetic local website seeded; one-time pairing material is stored only in ignored storage/e2e.\n");
