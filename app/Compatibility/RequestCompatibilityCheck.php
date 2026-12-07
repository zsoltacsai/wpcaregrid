<?php

namespace App\Compatibility;

use App\Connector\ConnectorError;
use App\Connector\JobQueue;
use App\Models\Website;
use App\Websites\AuditLog;

/** Coalesce operation preflight and explicit checks under the website delivery lock. */
final class RequestCompatibilityCheck
{
    /** Returns true when new inventory or health work was queued. */
    public function request(Website $website, string $actor): bool
    {
        return app(JobQueue::class)->refreshCompatibility($website, substr($actor, 0, 32));
    }

    /**
     * The same request, with one audit row (compatibility.check_requested) when new work was queued and none when
     * a check was already waiting. Used by the operator console and the scheduled refresh; the jobs carry
     * $requestedBy, the audit row $auditActor ("operator:7", "system").
     *
     * @throws ConnectorError when the website may not be checked (not connected, no active service)
     */
    public function requestRecorded(Website $website, string $requestedBy, string $auditActor, string $source): bool
    {
        $queued = $this->request($website, $requestedBy);
        if ($queued) {
            AuditLog::record($website, 'compatibility.check_requested', actor: $auditActor, data: ['source' => $source]);
        }

        return $queued;
    }
}
