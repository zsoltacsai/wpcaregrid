<?php

namespace App\Backups\Scheduling;

use App\Mail\ScheduledBackupExhausted;
use App\Mail\ScheduledBackupExhaustedOwner;
use App\Models\User;
use App\Models\Website;
use Illuminate\Mail\Mailable;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Mail;
use Throwable;

/**
 * E-mail about a scheduled backup whose retries are used up (docs/BACKUP_SCHEDULER.md, docs/TRANSACTIONAL_EMAIL.md).
 *
 * Off unless MAIL_BACKUP_EXHAUSTED_NOTICES_ENABLED is on. Called only by the one caller that has just written the
 * `backup.schedule_exhausted` activity row (once per website and window, under the website row lock), and guarded again
 * by a cache key per website and window (set after queueing succeeded). Mail is queued. A failure here
 * is logged with the website UUID and exception class only and never reaches the scheduler run.
 */
final class ExhaustedBackupNotifier
{
    public function notify(Website $website, string $window, int $attempts): void
    {
        if (! config('mail.notices.backup_exhausted')) {
            return;
        }
        $key = 'backup-exhausted-mail:'.$website->uuid.':'.sha1($window);
        try {
            if (Cache::has($key)) {
                return;
            }
            // "#2" attempt suffixes are scheduler bookkeeping; the period is the plain window.
            $period = explode('#', $window)[0];
            $failed = false;
            // The website's own customer and nobody else.
            $customer = $website->customer;
            if ($customer !== null && $customer->active === true && filled($customer->email)) {
                $failed = ! $this->queue($website, $customer->email, new ScheduledBackupExhausted($website, $period, $attempts)) || $failed;
            }
            $owners = User::query()->where('role', User::ROLE_OWNER)->whereNotNull('email_verified_at')->whereDoesntHave('customer')->orderBy('id')->pluck('email');
            foreach ($owners as $email) {
                $failed = ! $this->queue($website, $email, new ScheduledBackupExhaustedOwner($website, $period, $attempts)) || $failed;
            }
            // Marked only once everything was queued: a queue failure must not suppress this window's notice.
            if (! $failed) {
                Cache::put($key, true, now()->addDays(8));
            }
        } catch (Throwable $e) {
            Log::warning('Scheduled backup notice not queued.', ['website' => $website->uuid, 'exception' => $e::class]);
        }
    }

    /** One recipient failing never stops the others; logs the website UUID and exception class only. */
    private function queue(Website $website, string $to, Mailable $mail): bool
    {
        try {
            Mail::to($to)->queue($mail);

            return true;
        } catch (Throwable $e) {
            Log::warning('Scheduled backup notice not queued.', ['website' => $website->uuid, 'exception' => $e::class]);

            return false;
        }
    }
}
