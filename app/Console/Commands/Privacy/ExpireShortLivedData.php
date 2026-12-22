<?php

namespace App\Console\Commands\Privacy;

use App\Privacy\ShortRetention;
use Illuminate\Console\Command;

/** Daily and bounded: what is over the limit goes with the next run. */
class ExpireShortLivedData extends Command
{
    protected $signature = 'privacy:expire-short-lived {--dry-run : Count what is due, delete nothing} {--limit=20000 : Most records per kind and run}';

    protected $description = 'Delete technical data after the short retention times named in the privacy notice';

    public function handle(ShortRetention $retention): int
    {
        $dryRun = (bool) $this->option('dry-run');
        if (! $dryRun && ! $retention->enabled()) {
            $this->components->info('Off: nothing was deleted (PRIVACY_SHORT_RETENTION_ENABLED, platform recovery mode).');

            return self::SUCCESS;
        }

        foreach ($dryRun ? $retention->due() : $retention->apply(max(1, min(100000, (int) $this->option('limit')))) as $name => $count) {
            $this->components->twoColumnDetail($name, $count.($dryRun ? ' due' : ' removed'));
        }

        return self::SUCCESS;
    }
}
