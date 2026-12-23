<?php

use App\Monitoring\Heartbeat\HeartbeatName;
use App\Owner\SystemStatus;
use App\Platform\Updates\PlatformUpdateGate;
use App\Release\StagingSchedulePolicy;
use Illuminate\Foundation\Inspiring;
use Illuminate\Support\Facades\Artisan;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Schedule;

Artisan::command('inspire', function () {
    $this->comment(Inspiring::quote());
})->purpose('Display an inspiring quote');

// One scheduler process (cron: schedule:run every minute, docs/DEPLOYMENT.md). Every task
// is withoutOverlapping() and onOneServer() (cache lock), so a slow run or a second app
// server never starts the same task twice.

// Websites whose connector stopped reporting in.
Schedule::command('connector:update-presence')->everyTenMinutes()->withoutOverlapping()->onOneServer();

// Customer backups: queue due runs and time out stuck work. Platform database
// backups use their own persisted Owner schedule and their own expiry (platform:database-backup-expire).
// backup:schedule is off unless BACKUP_SCHEDULER_ENABLED and the release gate (BackupSchedulerGate) allow it; the
// command checks the gate itself (docs/BACKUP_SCHEDULER.md). Every five minutes: a backup needs evidence younger than five minutes, so a
// due website gets an evidence refresh first and its backup follows (also from the inventory ingest).
Schedule::command('backup:schedule')->everyFiveMinutes()->withoutOverlapping()->onOneServer();
Schedule::command('backup:monitor')->everyTenMinutes()->withoutOverlapping()->onOneServer();
Schedule::command('backup:retention')->dailyAt('03:30')->withoutOverlapping()->onOneServer();
// The backups of an ended subscription, once the promised time is over. Off unless BACKUP_SERVICE_END_DELETION_ENABLED; the
// command and the deletion itself check the switch again.
Schedule::command('backup:delete-after-service-end')->hourlyAt(40)->withoutOverlapping()->onOneServer()
    ->when(fn () => config('backup.service_end_deletion.enabled') === true);
// Temporary encrypted privacy export artifacts only; this never touches source records.
Schedule::command('privacy:exports-expire --limit=100')->everyFifteenMinutes()->timezone('UTC')->withoutOverlapping()->onOneServer();
// Finished technical data after the times of the privacy notice. Off unless PRIVACY_SHORT_RETENTION_ENABLED; the command checks it again.
Schedule::command('privacy:expire-short-lived')->dailyAt('03:50')->withoutOverlapping()->onOneServer()
    ->when(fn () => config('privacy.short_retention.enabled') === true);
// Accounts whose last contract ended 90 days ago; after the backups and the technical data, and not in the minute of the website checks. Off unless PRIVACY_ACCOUNT_CLOSING_ENABLED.
Schedule::command('privacy:close-ended-accounts')->dailyAt('04:02')->withoutOverlapping()->onOneServer()
    ->when(fn () => config('privacy.account_closing.enabled') === true);
// Owner-managed cadence is evaluated from the database-backed settings on each
// invocation. A unique UTC slot row bounds catch-up and prevents duplicate dispatch.
Schedule::command('platform:database-backup-schedule')->everyTenMinutes()->timezone('UTC')->withoutOverlapping()->onOneServer();
// Copies past their expiry date. Off unless PLATFORM_DB_BACKUP_EXPIRY_DELETION_ENABLED; the command checks it again.
Schedule::command('platform:database-backup-expire')->dailyAt('04:20')->withoutOverlapping()->onOneServer()
    ->when(fn () => config('platform_backup.expiry_deletion.enabled') === true);

// Read-only compatibility evidence (GET_INVENTORY + SITE_HEALTH) for connected, serviced websites; off unless
// COMPATIBILITY_AUTO_REFRESH_ENABLED. The command itself spaces each website by the configured interval.
Schedule::command('compatibility:refresh')->everyFiveMinutes()->withoutOverlapping()->onOneServer()
    ->when(fn () => config('compatibility.auto_refresh.enabled') === true);

// Admin access: unused tokens and ended sessions expire server-side.
Schedule::command('admin-access:expire')->everyMinute()->withoutOverlapping()->onOneServer();

// Security: time out stuck scans; scheduled scans (off unless SECURITY_SCHEDULE_ENABLED);
// vulnerability feed refresh (only when a source and feed URL are configured).
Schedule::command('security:monitor')->everyTenMinutes()->withoutOverlapping()->onOneServer();
Schedule::command('security:schedule')->hourly()->withoutOverlapping()->onOneServer();
Schedule::command('security:vulnerabilities:sync')->dailyAt('04:10')->withoutOverlapping()->onOneServer()
    ->when(fn () => config('security.vulnerabilities.source') === 'wordfence'
        && config('security.vulnerabilities.feed_url')
        && config('security.vulnerabilities.scheduled_sync_enabled'));

// Monitoring is a single bounded dispatcher; probe jobs are site-unique and queued.
Schedule::command('monitoring:run')->everyFiveMinutes()->timezone('UTC')->withoutOverlapping()->onOneServer();
Schedule::command('monitoring:deliver-alerts')->everyMinute()->timezone('UTC')->withoutOverlapping()->onOneServer();

// Outbound push monitoring (docs/MONITORING_HEARTBEATS.md): a ping goes out only while its condition holds, so a missing
// ping raises the external alert. All four are registered, but each runs only while its URL is configured (all empty by
// default), so nothing is sent otherwise. The command times out in seconds and never throws.
foreach ([
    HeartbeatName::Scheduler->value => 'everyMinute',
    HeartbeatName::Queue->value => 'everyMinute',
    HeartbeatName::PlatformBackup->value => 'everyFiveMinutes',
    HeartbeatName::CustomerBackup->value => 'everyFiveMinutes',
] as $heartbeat => $frequency) {
    Schedule::command('monitoring:heartbeat '.$heartbeat)->{$frequency}()->timezone('UTC')->withoutOverlapping()->onOneServer()
        ->when(fn () => HeartbeatName::from($heartbeat)->configured());
}

// Withdrawal receipts and Owner notices that were over the mail limit.
Schedule::command('withdrawals:send-pending')->everyTenMinutes()->withoutOverlapping()->onOneServer();

// Owner system page: proof that the scheduler runs (a timestamp, nothing else).
Schedule::call(fn () => Cache::forever(SystemStatus::SCHEDULER_HEARTBEAT, now()->toIso8601String()))
    ->everyMinute()->name('system:scheduler-heartbeat')->onOneServer();

// Internal plans (PROBONO) and recovery offers follow their dates.
Schedule::command('internal-plans:sync')->hourly()->withoutOverlapping()->onOneServer();
Schedule::command('offers:expire')->hourly()->withoutOverlapping()->onOneServer();
Schedule::command('stripe:webhooks:drain')->everyMinute()->timezone('UTC')->withoutOverlapping()->onOneServer();
Schedule::command('billing:emails:drain')->everyMinute()->timezone('UTC')->withoutOverlapping()->onOneServer();
Schedule::command('stripe:subscriptions:reconcile --limit=100')->everyFifteenMinutes()->timezone('UTC')->withoutOverlapping()->onOneServer();
// Refunds and disputes arrive without their invoice; Stripe is asked for it (docs/BILLING_RECONCILIATION_MARKERS.md).
Schedule::command('stripe:markers:link --limit=100')->everyFifteenMinutes()->timezone('UTC')->withoutOverlapping()->onOneServer();
// Invoice data of payments whose VAT number VIES could not confirm yet, and the monthly reminder of the EU sales list (docs/INVOICE_DATA.md).
Schedule::command('billing:invoice-data:check')->everyTenMinutes()->timezone('UTC')->withoutOverlapping()->onOneServer();
Schedule::command('billing:eu-sales:remind')->dailyAt('07:10')->timezone('UTC')->withoutOverlapping()->onOneServer();
Schedule::command('billing:subscriptions:expire-grace')->hourly()->timezone('UTC')->withoutOverlapping()->onOneServer();

// Platform Update Intelligence: a daily, read-only advisory check (off unless PLATFORM_UPDATES_ENABLED). It reports;
// it never updates or installs anything (docs/PLATFORM_UPDATE_INTELLIGENCE.md).
Schedule::command('platform:updates:check')->dailyAt('05:20')->timezone('UTC')->withoutOverlapping()->onOneServer()
    ->when(fn () => PlatformUpdateGate::enabled());

Schedule::command('platform:updates:digest')->dailyAt('06:30')->timezone('UTC')->withoutOverlapping()->onOneServer()
    ->when(fn () => PlatformUpdateGate::enabled());

// staging-next only (docs/STAGING_ACTIVE.md, docs/STAGING_SCHEDULER.md): every task above is checked
// against one central, fail-closed allowlist (App\Release\StagingSchedulePolicy). A task that is not
// classified there, or whose isolation is not proven, does not run. Elsewhere this changes nothing.
// Keep this block LAST so that it sees every event defined above.
foreach (Schedule::events() as $event) {
    $event->when(fn () => app(StagingSchedulePolicy::class)->permits($event));
    if (StagingSchedulePolicy::appliesHere() && $event->withoutOverlapping) {
        // A run killed by the one-minute oneshot timeout must not lock its task for the default 24 hours.
        $event->expiresAt = StagingSchedulePolicy::MUTEX_MINUTES;
    }
}
