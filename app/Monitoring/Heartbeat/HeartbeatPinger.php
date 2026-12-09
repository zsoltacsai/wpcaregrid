<?php

namespace App\Monitoring\Heartbeat;

use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;
use Throwable;

/**
 * One outbound HTTPS GET to the configured heartbeat URL. The URL is a secret token: it is never logged, printed, put in
 * an exception or an audit row; only the heartbeat name and a fixed result code are. Never throws.
 */
final class HeartbeatPinger
{
    public const SENT = 'sent';

    public const FAILED = 'failed';

    public const REFUSED = 'refused';

    public const NOT_CONFIGURED = 'not_configured';

    /** Only https, a host, no credentials, no whitespace/control characters, bounded length, no private/reserved IP literal. */
    public static function acceptable(?string $url): bool
    {
        if ($url === null || $url === '' || strlen($url) > 2048 || preg_match('/[\s\x00-\x1f\x7f]/', $url) === 1) {
            return false;
        }
        $parts = parse_url($url);
        if ($parts === false || strtolower((string) ($parts['scheme'] ?? '')) !== 'https' || ($parts['host'] ?? '') === ''
            || isset($parts['user']) || isset($parts['pass'])) {
            return false;
        }
        $host = trim((string) $parts['host'], '[]');
        if (filter_var($host, FILTER_VALIDATE_IP) !== false) {
            return filter_var($host, FILTER_VALIDATE_IP, FILTER_FLAG_NO_PRIV_RANGE | FILTER_FLAG_NO_RES_RANGE) !== false;
        }

        return strtolower($host) !== 'localhost';
    }

    /** @return self::SENT|self::FAILED|self::REFUSED|self::NOT_CONFIGURED */
    public function ping(HeartbeatName $name): string
    {
        $url = $name->url();
        if ($url === null) {
            return self::NOT_CONFIGURED;
        }
        if (! self::acceptable($url)) {
            $this->log($name, self::REFUSED);

            return self::REFUSED;
        }

        $timeout = max(1, min(10, (int) config('monitoring.heartbeat.timeout_seconds', 5)));
        try {
            $response = Http::withOptions(['allow_redirects' => false, 'proxy' => '', 'cookies' => false])
                ->connectTimeout(min($timeout, 5))->timeout($timeout)->get($url);
            if ($response->successful()) {
                return self::SENT;
            }
        } catch (Throwable) {
            // The exception message can contain the URL: discard it.
        }
        $this->log($name, self::FAILED);

        return self::FAILED;
    }

    private function log(HeartbeatName $name, string $result): void
    {
        try {
            Log::warning('Monitoring heartbeat ping did not succeed.', ['heartbeat' => $name->value, 'result' => $result]);
        } catch (Throwable) {
            // Best effort only: a failed ping must never break the scheduler.
        }
    }
}
