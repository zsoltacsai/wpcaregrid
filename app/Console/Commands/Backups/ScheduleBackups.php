<?php

namespace App\Console\Commands\Backups;

use App\Backups\Scheduling\ScheduledBackupPlanner;
use App\Models\Website;
use App\Release\BackupSchedulerGate;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Log;

/**
 * Queues the scheduled backups that are due (docs/BACKUP_SCHEDULER.md). Off unless BACKUP_SCHEDULER_ENABLED and the
 * release gate (BackupSchedulerGate) allow it. The decision per website is ScheduledBackupPlanner's: cadence from the
 * plan's backup entitlement, one backup per window (retries after a failure are bounded), nothing while another backup,
 * update, restore or security change is active or the connector is not reporting in, and an evidence refresh requested
 * first when the compatibility evidence is too old for a backup (the backup follows when the refresh arrives).
 */
class ScheduleBackups extends Command
{
    protected $signature = 'backup:schedule';

    protected $description = 'Queue scheduled backups that are due (run every five minutes)';

    /** Cache key of the last run summary (counts only), for the Owner system page and support. */
    public const LAST_RUN = 'backup-scheduler:last-run';

    public function handle(BackupSchedulerGate $gate, ScheduledBackupPlanner $planner): int
    {
        if (($denial = $gate->denial()) !== null) {
            $this->components->info("Scheduled backups are not running ({$denial}).");
            Cache::put(self::LAST_RUN, ['at' => now()->utc()->toIso8601String(), 'denied' => $denial], now()->addDays(2));

            return self::SUCCESS;
        }

        $at = now()->utc();
        $counts = [];
        $refreshes = 0;
        $maxRefreshes = (int) config('backup.scheduler.max_refreshes_per_run');

        $query = Website::query()
            ->whereNotNull('subscription_id')
            ->whereHas('activeConnector')
            ->whereDoesntHave('syntheticFixture')
            ->with(['subscription', 'customer', 'activeConnector', 'capabilitySnapshot']);
        if (($uuids = $gate->websiteUuids()) !== null) {
            $query->whereIn('uuid', $uuids);
        }

        $query->chunkById(100, function ($websites) use ($planner, $at, $maxRefreshes, &$counts, &$refreshes) {
            foreach ($websites as $website) {
                try {
                    $result = $planner->consider($website, $at, mayRefresh: $refreshes < $maxRefreshes);
                    $planner->report($website, $result);
                } catch (\Throwable $e) {
                    // One website must not stop the others. Code and UUID only: no message, no payload.
                    $result = ['outcome' => 'error', 'detail' => $e::class];
                    Log::error('Scheduled backup run failed for a website.', ['website' => $website->uuid, 'exception' => $e::class]);
                }
                if ($result['outcome'] === ScheduledBackupPlanner::REFRESH_REQUESTED) {
                    $refreshes++;
                }
                $counts[$result['outcome']] = ($counts[$result['outcome']] ?? 0) + 1;
                if (! in_array($result['outcome'], [ScheduledBackupPlanner::SATISFIED, ScheduledBackupPlanner::QUEUED, ScheduledBackupPlanner::NO_ENTITLEMENT, ScheduledBackupPlanner::NOT_INCLUDED, ScheduledBackupPlanner::NOT_DUE], true)) {
                    $this->components->twoColumnDetail($website->uuid, $result['outcome'].(isset($result['detail']) ? " ({$result['detail']})" : ''));
                }
            }
        });

        ksort($counts);
        $considered = array_sum($counts);
        $allErrored = $considered > 0 && ($counts['error'] ?? 0) === $considered;
        Cache::put(self::LAST_RUN, ['at' => $at->toIso8601String(), 'counts' => $counts], now()->addDays(2));
        $this->components->info(sprintf('Queued %d scheduled backup(s); %s.', $counts[ScheduledBackupPlanner::QUEUED] ?? 0, $counts === [] ? 'no websites' : collect($counts)->map(fn ($n, $k) => "{$k}={$n}")->implode(', ')));

        // A run in which every attempted website raised an exception is a failed run (cron/monitoring must see it).
        // Partial errors keep exit 0: the other websites were handled and the errors are logged per website.
        return $allErrored ? self::FAILURE : self::SUCCESS;
    }
}
