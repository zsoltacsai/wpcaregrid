<?php

namespace App\Compatibility;

use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Models\Website;
use Carbon\CarbonInterface;

/**
 * How old the website's compatibility evidence is, for display: the same snapshot checks CapabilityReadiness applies
 * (isFresh() with the operation window or the dynamic window, matchesCurrent()). It decides nothing; the services
 * still check the evidence themselves when an operation is requested and again when it is delivered.
 */
final class EvidenceFreshness
{
    /** No snapshot yet. */
    public const MISSING = 'missing';

    /** A snapshot of another connector, connector version or capability set, WordPress or PHP version. */
    public const MISMATCH = 'mismatch';

    /** Younger than compatibility.operation_ttl_seconds: enough for a backup or an update. */
    public const OPERATION = 'operation_fresh';

    /** Younger than compatibility.dynamic_ttl_seconds: enough for a security scan, too old for a backup. */
    public const DYNAMIC = 'dynamic_fresh';

    /** Older than both windows. */
    public const STALE = 'stale';

    /**
     * @return array{state: string, checked_at: CarbonInterface|null, age_seconds: int|null, pending: bool, operation_ttl_seconds: int, dynamic_ttl_seconds: int}
     */
    public function of(Website $website): array
    {
        $snapshot = $website->capabilitySnapshot;
        $operationTtl = (int) config('compatibility.operation_ttl_seconds');
        $state = match (true) {
            $snapshot === null => self::MISSING,
            ! $snapshot->matchesCurrent($website, $website->activeConnector) => self::MISMATCH,
            $snapshot->isFresh($operationTtl) => self::OPERATION,
            $snapshot->isFresh() => self::DYNAMIC,
            default => self::STALE,
        };
        $checkedAt = $snapshot?->checked_at;

        return [
            'state' => $state,
            'checked_at' => $checkedAt,
            'age_seconds' => $checkedAt !== null ? max(0, now()->getTimestamp() - $checkedAt->getTimestamp()) : null,
            // A refresh (inventory or health) is queued or with the connector; JobQueue::refreshCompatibility() queues
            // no second one meanwhile.
            'pending' => $website->jobs()->whereIn('type', [JobType::GetInventory, JobType::SiteHealth])
                ->whereIn('status', [JobStatus::Queued, JobStatus::Delivered])->exists(),
            'operation_ttl_seconds' => $operationTtl,
            'dynamic_ttl_seconds' => (int) config('compatibility.dynamic_ttl_seconds'),
        ];
    }
}
