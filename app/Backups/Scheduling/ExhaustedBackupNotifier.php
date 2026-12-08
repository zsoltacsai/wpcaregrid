<?php

namespace App\Backups\Scheduling;

use App\Mail\ScheduledBackupExhausted;
use App\Mail\ScheduledBackupExhaustedOwner;
use App\Models\User;
use App\Models\Website;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Mail;
use Throwable;

/**
 * E-mail about a scheduled backup whose retries are used up (docs/BACKUP_SCHEDULER.md, docs/TRANSACTIONAL_EMAIL.md).
 *
 * Off unless MAIL_BACKUP_EXHAUSTED_NOTICES_ENABLED is on. Called only by the one caller that has just written the
 * `backup.schedule_exhausted` activity row (once per website and window, under the website row lock), and guarded again
 * by a cache key per website and window, so a window never produces a second round of mail. Mail is queued. A failure here
 * is logged with the website UUID and exception class only and never reaches the scheduler run.
 */
final class ExhaustedBackupNotifier
{
    public function notify(Website $website, string $window, int $attempts): void
    {
        if (! config('mail.notices.backup_exhausted')) {
            return;
        }
        try {
            // The website's own customer and nobody else; the key keeps one round per website and window.
            if (! Cache::add('backup-exhausted-mail:'.$website->uuid.':'.sha1($window), true, now()->addDays(8))) {
                return;
            }
            // "#2" attempt suffixes are scheduler bookkeeping; the period is the plain window.
            $period = explode('#', $window)[0];
            $customer = $website->customer;
            if ($customer !== null && $customer->active === true && filled($customer->email)) {
                Mail::to($customer->email)->queue(new ScheduledBackupExhausted($website, $period, $attempts));
            }
            $owners = User::query()->where('role', User::ROLE_OWNER)->whereNotNull('email_verified_at')->whereDoesntHave('customer')->orderBy('id')->pluck('email');
            foreach ($owners as $email) {
                Mail::to($email)->queue(new ScheduledBackupExhaustedOwner($website, $period, $attempts));
            }
        } catch (Throwable $e) {
            Log::warning('Scheduled backup notice not queued.', ['website' => $website->uuid, 'exception' => $e::class]);
        }
    }
}
