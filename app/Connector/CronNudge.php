<?php

namespace App\Connector;

use App\Jobs\NudgeWebsiteCron;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;
use Throwable;

final class CronNudge
{
    public function schedule(int $websiteId): void
    {
        if (! config('connector.cron_nudge_enabled')) {
            return;
        }

        try {
            DB::afterCommit(function () use ($websiteId): void {
                try {
                    // Always asynchronous, including installations with a sync default.
                    NudgeWebsiteCron::dispatch($websiteId)->onConnection('database');
                } catch (Throwable) {
                    $this->failed($websiteId);
                }
            });
        } catch (Throwable) {
            $this->failed($websiteId);
        }
    }

    private function failed(int $websiteId): void
    {
        try {
            Log::notice('Connector cron nudge dispatch failed.', ['website_id' => $websiteId]);
        } catch (Throwable) {
            // Logging is best effort too; job creation must succeed.
        }
    }
}
