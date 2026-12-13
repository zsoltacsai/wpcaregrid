<?php

declare(strict_types=1);

use App\Auth\StaffMfa;
use App\Auth\Totp;
use App\Models\StaffMfaCredential;
use App\Models\User;
use App\Operator\Permission;
use Illuminate\Contracts\Console\Kernel;
use Illuminate\Support\Facades\Hash;

$repo = dirname(__DIR__, 3);
$e2e = $repo.'/storage/e2e';
if (getenv('APP_ENV') !== 'e2e' || getenv('CAREGRID_DEPLOYMENT_ENV') !== 'testing'
    || getenv('DB_CONNECTION') !== 'sqlite' || getenv('DB_DATABASE') !== $e2e.'/laravel.sqlite'
    || ! is_file($e2e.'/.wpcaregrid-linux-e2e')) {
    fwrite(STDERR, "Unsafe E2E environment; refusing to seed an operator.\n");
    exit(2);
}
require $repo.'/vendor/autoload.php';
$app = require $repo.'/bootstrap/app.php';
$app->make(Kernel::class)->bootstrap();

$email = 'operator-e2e@site.invalid';
if (User::where('email', $email)->exists()) {
    fwrite(STDERR, "E2E operator already exists; refusing to replace it.\n");
    exit(2);
}
$password = bin2hex(random_bytes(24));
$user = User::create(['name' => 'E2E Operator', 'email' => $email, 'password' => Hash::make($password)]);
$user->forceFill(['role' => User::ROLE_OPERATOR, 'email_verified_at' => now(), 'operator_permissions' => [
    Permission::UpdatesRun->value, Permission::UpdatesView->value, Permission::BackupsView->value, Permission::WebsitesView->value,
]])->save();
$secret = Totp::generateSecret();
$proof = StaffMfa::enrol($user, $secret, Totp::code($secret, Totp::step(time())), StaffMfa::passwordFingerprint($user->getAuthPassword()), StaffMfa::generation($user->id));
if ($proof === null || $proof === false) {
    $user->delete();
    fwrite(STDERR, "Could not enroll the E2E operator in staff MFA.\n");
    exit(1);
}
$path = $e2e.'/operator-totp.secret';
$passwordPath = $e2e.'/operator-password.secret';
if (file_put_contents($path, $secret, LOCK_EX) === false || file_put_contents($passwordPath, $password, LOCK_EX) === false) {
    StaffMfaCredential::where('user_id', $user->id)->delete();
    $user->delete();
    fwrite(STDERR, "Could not store the E2E-only TOTP secret.\n");
    exit(1);
}
chmod($path, 0600);
chmod($passwordPath, 0600);
fwrite(STDOUT, "Seeded isolated operator id={$user->id}; exact permissions granted; staff TOTP enrolled (secret stored mode 0600 under ignored storage/e2e).\n");
