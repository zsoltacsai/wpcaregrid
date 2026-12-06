<?php

namespace App\Compatibility;

use App\Connector\JobQueue;
use App\Models\Website;

/** Coalesce operation preflight and explicit checks under the website delivery lock. */
final class RequestCompatibilityCheck
{
    /** Returns true when new inventory or health work was queued. */
    public function request(Website $website, string $actor): bool
    {
        return app(JobQueue::class)->refreshCompatibility($website, substr($actor, 0, 32));
    }
}
