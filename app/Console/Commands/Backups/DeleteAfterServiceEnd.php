<?php

namespace App\Console\Commands\Backups;

use App\Backups\BackupDeletion;
use App\Backups\BackupRefused;
use App\Backups\ServiceEndRetention;
use App\Models\Backup;
use Illuminate\Console\Command;
use Throwable;

/** Hourly, bounded and resumable: an unfinished deletion is retried by the next run. */
class DeleteAfterServiceEnd extends Command
{
    /** Storage is probably down: stop instead of failing every backup in turn. */
    private const MAX_FAILURES = 3;

    protected $signature = 'backup:delete-after-service-end {--dry-run : List what is due, delete nothing} {--limit=25 : Most backups per run}';

    protected $description = 'Delete the stored backups of ended subscriptions after the promised retention time';

    public function handle(ServiceEndRetention $retention, BackupDeletion $deletion): int
    {
        $dryRun = (bool) $this->option('dry-run');
        if (! $dryRun && ! $retention->enabled()) {
            $this->components->info('Off: nothing was deleted (BACKUP_SERVICE_END_DELETION_ENABLED, platform recovery mode).');

            return self::SUCCESS;
        }

        $limit = max(1, min(200, (int) $this->option('limit')));
        $deleted = $waiting = $failed = 0;

        $websiteIds = [];
        foreach ($retention->endedWithStoredBackups()->get() as $subscription) {
            if (! $retention->isDue($subscription)) {
                continue;
            }
            $websiteIds[] = $subscription->website->id;
            if ($dryRun) {
                $count = $retention->stored(Backup::query()->where('website_id', $subscription->website->id))->count();
                $this->components->twoColumnDetail('Website '.$subscription->website->uuid, $count.' backup(s), due since '.$retention->dueAt($subscription)->toDateString());
            }
        }

        // Never tried first, then the longest untried: a few backups that keep failing cannot block the others.
        $backups = $dryRun ? collect() : $retention->stored(Backup::query()->whereIn('website_id', $websiteIds))
            ->withMax('objectDeletions as last_tried_at', 'updated_at')->orderBy('last_tried_at')->orderBy('id')->get();
        foreach ($backups as $backup) {
            if ($deleted + $failed >= $limit || $failed >= self::MAX_FAILURES) {
                break;
            }
            try {
                $deletion->removeAfterServiceEnd($backup);
                $deleted++;
            } catch (BackupRefused $refused) {
                $refused->errorCode === 'DELETION_RECONCILIATION_REQUIRED' ? $failed++ : $waiting++;
                $this->components->warn("Backup {$backup->uuid}: {$refused->errorCode}");
            } catch (Throwable $exception) {
                report($exception);
                $failed++;
            }
        }

        if (! $dryRun) {
            $this->components->info("Deleted {$deleted}, waiting {$waiting}, failed {$failed} (failed ones are retried by the next run).");
        }

        return $failed === 0 ? self::SUCCESS : self::FAILURE;
    }
}
