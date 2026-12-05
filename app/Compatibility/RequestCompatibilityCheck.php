<?php

namespace App\Compatibility;

use App\Connector\JobQueue;
use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Models\Website;
use Illuminate\Support\Facades\DB;

/** Coalesce customer preflight and explicit checks under the website delivery lock. */
final class RequestCompatibilityCheck
{
    /** Returns true when a new check was queued, false when one is already active. */
    public function request(Website $website, string $actor): bool
    {
        return DB::transaction(function () use ($website, $actor) {
            $website = Website::query()->whereKey($website->id)->lockForUpdate()->firstOrFail();
            if ($website->jobs()->where('type', JobType::GetInventory)
                ->whereIn('status', [JobStatus::Queued, JobStatus::Delivered])->exists()) {
                return false;
            }

            app(JobQueue::class)->queue($website, JobType::GetInventory, requestedBy: substr($actor, 0, 32));

            return true;
        }, 3);
    }
}
