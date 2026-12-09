<?php

namespace App\Console\Commands;

use App\Compatibility\RequestCompatibilityCheck;
use App\Connector\ConnectorError;
use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Connector\Presence;
use App\Models\Connector;
use App\Models\Website;
use Illuminate\Console\Command;

/**
 * Keeps the read-only compatibility evidence of serviced websites fresh (docs/CONNECTOR_COMPATIBILITY.md,
 * "Scheduled refresh"). Off unless COMPATIBILITY_AUTO_REFRESH_ENABLED. It asks the customer portal's own service
 * (RequestCompatibilityCheck → JobQueue::refreshCompatibility), which queues GET_INVENTORY and SITE_HEALTH and nothing
 * else: never a backup, update or scan. JobQueue still authorises each job (active connector, active service).
 *
 * A website is refreshed at most once per interval (plus a stable per-website jitter), only while its connector is
 * reporting in, never while an inventory or health job is queued or with the connector, never for a synthetic
 * fixture, and never during platform recovery mode. After refreshes that did not complete the next one waits longer
 * (doubling, at most 8 intervals). One audit row (actor "system") per queued refresh.
 */
class RefreshCompatibilityEvidence extends Command
{
    protected $signature = 'compatibility:refresh';

    protected $description = 'Queue the read-only compatibility evidence refresh for connected, serviced websites';

    /** requested_by of the jobs this command queues (Actor type "system"). */
    public const REQUESTED_BY = 'system:compatibility-refresh';

    /** Upper bound of refreshes queued by one run. */
    public const MAX_PER_RUN = 25;

    /** Backoff ceiling: 2^3 = 8 intervals after three refreshes in a row that did not complete. */
    private const MAX_BACKOFF_STEPS = 3;

    public function handle(RequestCompatibilityCheck $checks): int
    {
        if (config('compatibility.auto_refresh.enabled') !== true) {
            $this->components->info('Scheduled compatibility refresh is disabled (COMPATIBILITY_AUTO_REFRESH_ENABLED).');

            return self::SUCCESS;
        }
        if (config('platform.recovery_mode')) {
            $this->components->info('Platform recovery mode is active: no compatibility refresh is queued.');

            return self::SUCCESS;
        }

        $interval = 60 * (int) config('compatibility.auto_refresh.interval_minutes');
        $queued = 0;
        $websites = Website::query()
            ->whereNotNull('subscription_id')
            ->whereHas('connectors', fn ($query) => $query->where('status', Connector::ACTIVE))
            ->whereDoesntHave('syntheticFixture')
            ->with(['customer', 'subscription', 'activeConnector', 'capabilitySnapshot'])
            ->lazyById(100);

        foreach ($websites as $website) {
            if ($queued >= self::MAX_PER_RUN) {
                break;
            }
            if (! $this->due($website, $interval)) {
                continue;
            }
            try {
                if ($checks->requestRecorded($website, self::REQUESTED_BY, 'system', 'auto_refresh')) {
                    $queued++;
                }
            } catch (ConnectorError) {
                // Not connected, no active service or no inventory support: nothing is queued; the next run looks again.
            }
        }

        $this->components->info("Queued {$queued} compatibility refresh(es).");

        return self::SUCCESS;
    }

    private function due(Website $website, int $interval): bool
    {
        if (! $website->allowsServiceOperations() || $website->activeConnector?->presence() !== Presence::Connected) {
            return false; // no service, or the connector is not reporting in: nothing would be delivered
        }
        $jitter = crc32((string) $website->uuid) % max(1, intdiv($interval, 5));
        $snapshot = $website->capabilitySnapshot;
        if ($snapshot && $snapshot->isFresh($interval + $jitter) && $snapshot->matchesCurrent($website, $website->activeConnector)) {
            return false; // recent evidence, whoever asked for it
        }
        if ($website->jobs()->whereIn('type', [JobType::GetInventory, JobType::SiteHealth])
            ->whereIn('status', [JobStatus::Queued, JobStatus::Waiting, JobStatus::Delivered])->exists()) {
            return false; // a refresh is already on its way: never a second one
        }

        $recent = $website->jobs()->where('requested_by', self::REQUESTED_BY)->where('type', JobType::GetInventory)
            ->latest('id')->limit(self::MAX_BACKOFF_STEPS)->get(['id', 'status', 'created_at']);
        $last = $recent->first();
        if ($last === null) {
            return true;
        }
        $failures = 0;
        foreach ($recent as $job) {
            if (! in_array($job->status, [JobStatus::Failed, JobStatus::Expired, JobStatus::Cancelled], true)) {
                break;
            }
            $failures++;
        }

        return $last->created_at->lessThanOrEqualTo(now()->subSeconds($interval * (2 ** $failures) + $jitter));
    }
}
