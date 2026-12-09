<?php

namespace App\Jobs;

use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Models\Website;
use App\Monitoring\PublicAddressLookup;
use App\Monitoring\PublicOrigin;
use GuzzleHttp\Handler\CurlHandler;
use GuzzleHttp\Psr7\Uri;
use Illuminate\Contracts\Queue\ShouldBeUnique;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Queue\Queueable;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;
use Throwable;

final class NudgeWebsiteCron implements ShouldBeUnique, ShouldQueue
{
    use Queueable;

    public int $tries = 1;

    public int $timeout = 10;

    public function __construct(public int $websiteId) {}

    public function uniqueId(): string
    {
        return (string) $this->websiteId;
    }

    public function handle(PublicAddressLookup $lookup): void
    {
        if (! config('connector.cron_nudge_enabled')) {
            return;
        }

        try {
            $website = Website::find($this->websiteId);
            if (! $website || ! $website->activeConnector || ! $website->jobs()
                ->where('status', JobStatus::Queued)->where('type', '!=', JobType::CreateAdminSession)->exists()) {
                return;
            }
            if (! Cache::add('connector-cron-nudge:last:'.$this->websiteId, true, max(60, (int) config('connector.cron_nudge_min_interval')))) {
                return;
            }
            if (! function_exists('curl_init') || (new Uri($website->url))->getScheme() !== 'https') {
                throw new \DomainException('Unsafe cron origin');
            }
            $origin = PublicOrigin::resolve($website->url, $lookup);
            // Preserve a WordPress subdirectory, discard stored query/fragment.
            $path = rtrim((new Uri($website->url))->getPath(), '/');
            if (preg_match('~[^/a-zA-Z0-9_-]~', $path) || str_contains($path, '//')) {
                throw new \DomainException('Unsafe cron path');
            }
            // A nonempty doing_wp_cron is an existing WP lock token, not a wake timestamp.
            $response = Http::withOptions([
                'allow_redirects' => false,
                'proxy' => '',
                'cookies' => false,
                'curl' => $origin->curlResolve(),
                'progress' => static function ($total, $downloaded): void {
                    if ($downloaded > 1024) {
                        throw new \DomainException('Cron response too large');
                    }
                },
            ])->setHandler(new CurlHandler)->connectTimeout(2)->timeout(3)->get($origin->url($path.'/wp-cron.php'), ['doing_wp_cron' => '']);
            if (! $response->successful()) {
                throw new \DomainException('Cron request unsuccessful');
            }
        } catch (Throwable) {
            try {
                // Never log a URL, response body or exception message.
                Log::notice('Connector cron nudge failed.', ['website_id' => $this->websiteId]);
            } catch (Throwable) {
                // Best effort only.
            }
        }
    }
}
