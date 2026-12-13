<?php

declare(strict_types=1);

use App\Auth\Totp;
use App\Models\StaffMfaCredential;
use Illuminate\Contracts\Console\Kernel;

$repo = dirname(__DIR__, 3);
$e2e = $repo.'/storage/e2e';
$statePath = $e2e.'/connector-e2e-state.json';
if (getenv('APP_ENV') !== 'e2e' || getenv('CAREGRID_DEPLOYMENT_ENV') !== 'testing'
    || getenv('DB_CONNECTION') !== 'sqlite' || getenv('DB_DATABASE') !== $e2e.'/laravel.sqlite'
    || ! is_file($e2e.'/.wpcaregrid-linux-e2e') || ! is_file($statePath)
    || ! is_file($e2e.'/operator-password.secret') || ! is_file($e2e.'/operator-totp.secret')) {
    fwrite(STDERR, "Unsafe E2E environment or missing isolated operator credentials.\n");
    exit(2);
}
$kind = $argv[1] ?? '';
$target = $kind === 'core' ? null : ($argv[2] ?? '');
$version = $kind === 'core' ? ($argv[2] ?? '') : ($argv[3] ?? '');
if (! in_array($kind, ['plugin', 'theme', 'core'], true)
    || ($kind !== 'core' && preg_match('/^[A-Za-z0-9._-]+(?:\/[A-Za-z0-9._-]+)?\.php$|^[A-Za-z0-9._-]+$/D', (string) $target) !== 1)
    || preg_match('/^\d+\.\d+\.\d+$/D', $version) !== 1) {
    fwrite(STDERR, "Usage: request-update.php plugin|theme TARGET X.Y.Z | core X.Y.Z\n");
    exit(2);
}
if (! extension_loaded('curl')) {
    fwrite(STDERR, "PHP cURL extension is required.\n");
    exit(2);
}
require $repo.'/vendor/autoload.php';
$app = require $repo.'/bootstrap/app.php';
$app->make(Kernel::class)->bootstrap();
$credential = StaffMfaCredential::query()->whereNotNull('confirmed_at')->firstOrFail();
$step = intdiv(time(), Totp::PERIOD);
while ($step <= (int) $credential->last_used_step) {
    sleep(max(1, Totp::PERIOD - (time() % Totp::PERIOD) + 1));
    $step = intdiv(time(), Totp::PERIOD);
}
$totp = Totp::code((string) file_get_contents($e2e.'/operator-totp.secret'), $step);
$password = trim((string) file_get_contents($e2e.'/operator-password.secret'));
$state = json_decode((string) file_get_contents($statePath), true, flags: JSON_THROW_ON_ERROR);
$cookie = $e2e.'/request-update.cookies';
touch($cookie);
chmod($cookie, 0600);

$request = static function (string $path, string $method = 'GET', array $data = [], bool $follow = true) use ($cookie): array {
    $handle = curl_init('http://localhost:8317'.$path);
    $location = null;
    curl_setopt_array($handle, [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_FOLLOWLOCATION => $follow,
        CURLOPT_MAXREDIRS => 5,
        CURLOPT_CONNECTTIMEOUT => 5,
        CURLOPT_TIMEOUT => 15,
        CURLOPT_RESOLVE => ['localhost:8317:127.0.0.1'],
        CURLOPT_COOKIEFILE => $cookie,
        CURLOPT_COOKIEJAR => $cookie,
        CURLOPT_CUSTOMREQUEST => $method,
        CURLOPT_HTTPHEADER => ['Accept: text/html'],
        CURLOPT_HEADERFUNCTION => static function ($handle, string $line) use (&$location): int {
            if (stripos($line, 'Location:') === 0) {
                $location = trim(substr($line, 9));
            }

            return strlen($line);
        },
    ]);
    if ($method === 'POST') {
        curl_setopt($handle, CURLOPT_POSTFIELDS, http_build_query($data));
    }
    $body = curl_exec($handle);
    $status = (int) curl_getinfo($handle, CURLINFO_RESPONSE_CODE);
    $path = (string) curl_getinfo($handle, CURLINFO_EFFECTIVE_URL);
    $error = curl_error($handle);
    curl_close($handle);
    if (! is_string($body) || $status < 200 || $status >= 400) {
        $route = (string) parse_url($path, PHP_URL_PATH);
        throw new RuntimeException("Local operator request failed (HTTP {$status} at {$route}; {$error}).");
    }

    return [$body, $path, $status, $location];
};
$csrf = static function (string $html): string {
    if (preg_match('/name="_token"\s+value="([^"]+)"/', $html, $match) !== 1) {
        throw new RuntimeException('The local operator form did not contain a CSRF token.');
    }

    return html_entity_decode($match[1], ENT_QUOTES | ENT_HTML5);
};
try {
    [$login] = $request('/operator/login');
    [, , $loginStatus, $loginLocation] = $request('/operator/login', 'POST', [
        '_token' => $csrf($login), 'email' => 'operator-e2e@site.invalid', 'password' => $password,
    ], false);
    if ($loginStatus < 300 || $loginStatus >= 400 || ! is_string($loginLocation) || ! str_contains($loginLocation, '/operator/mfa')) {
        throw new RuntimeException('The isolated operator password step did not open the staff MFA challenge.');
    }
    [$challenge] = $request('/operator/mfa');
    [, , $mfaStatus, $mfaLocation] = $request('/operator/mfa', 'POST', ['_token' => $csrf($challenge), 'code' => $totp], false);
    if ($mfaStatus < 300 || $mfaStatus >= 400 || ! is_string($mfaLocation) || str_contains($mfaLocation, '/operator/mfa')) {
        throw new RuntimeException('The isolated operator TOTP step was refused.');
    }
    $website = rawurlencode((string) $state['website_uuid']);
    [$page, $url] = $request('/operator/websites/'.$website);
    if (str_contains($url, '/operator/login')) {
        throw new RuntimeException('The operator session did not reach the local website page.');
    }
    $form = ['_token' => $csrf($page), 'kind' => $kind, 'offered_version' => $version];
    if ($kind !== 'core') {
        $form['target'] = $target;
    }
    [, , $postStatus] = $request('/operator/websites/'.$website.'/updates', 'POST', $form, false);
    if ($postStatus < 300 || $postStatus >= 400) {
        throw new RuntimeException('The local update route did not redirect after submission.');
    }
    [$result] = $request('/operator/websites/'.$website);
    $queued = str_contains($result, __('operator.updates.queued')) || str_contains($result, __('operator.updates.queued_after_backup'));
    fwrite(STDOUT, 'Real operator route submitted; update queued='.($queued ? 'yes' : 'no').".\n");
} catch (Throwable $e) {
    fwrite(STDERR, $e->getMessage()."\n");
    exit(1);
} finally {
    @unlink($cookie);
}
