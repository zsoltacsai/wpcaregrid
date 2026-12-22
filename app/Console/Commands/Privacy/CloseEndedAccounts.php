<?php

namespace App\Console\Commands\Privacy;

use App\Privacy\AccountClosing;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Log;
use Throwable;

/** Daily and bounded: what waits or is over the limit is tried again by the next run. */
class CloseEndedAccounts extends Command
{
    protected $signature = 'privacy:close-ended-accounts {--dry-run : List what is due, change nothing} {--limit=25 : Most accounts per run}';

    protected $description = 'Close and anonymise accounts 90 days after their last contract ended';

    public function handle(AccountClosing $closing): int
    {
        $dryRun = (bool) $this->option('dry-run');
        if (! $dryRun && ! $closing->enabled()) {
            $this->components->info('Off: no account was closed (PRIVACY_ACCOUNT_CLOSING_ENABLED, platform recovery mode).');

            return self::SUCCESS;
        }

        $limit = max(1, min(200, (int) $this->option('limit')));
        $closed = $waiting = $failed = 0;
        foreach ($closing->due()->get() as $customer) {
            if (! $dryRun && $closed + $failed >= $limit) {
                break;
            }
            try {
                $blocker = $closing->blocker($customer);
                if ($dryRun || $blocker !== null) {
                    $this->components->twoColumnDetail('Customer '.$customer->uuid, $blocker === null ? 'due' : 'waits: '.$blocker);
                }
                if ($blocker !== null) {
                    $waiting++;
                } elseif (! $dryRun) {
                    $closing->close($customer) ? $closed++ : $waiting++;
                }
            } catch (Throwable $exception) {
                // Not the exception itself: a database error names the values, the old e-mail address among them.
                Log::error('Closing an account failed.', ['customer' => $customer->uuid, 'exception' => $exception::class]);
                $failed++;
            }
        }

        if (! $dryRun) {
            $this->components->info("Closed {$closed}, waiting {$waiting}, failed {$failed} (tried again by the next run).");
        }

        return $failed === 0 ? self::SUCCESS : self::FAILURE;
    }
}
