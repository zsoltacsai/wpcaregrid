<?php

namespace Tests\Feature\Monitoring;

use App\Backups\SubscriptionBackupEntitlementRecorder;
use App\Billing\InternalPlan;
use App\Billing\SubscriptionStatus;
use App\Connector\HealthStatus;
use App\Console\Commands\Backups\ScheduleBackups;
use App\Jobs\Monitoring\RecordWorkerPulse;
use App\Models\MonitoringResult;
use App\Models\PlatformDatabaseBackup;
use App\Models\Website;
use App\Monitoring\Heartbeat\HeartbeatConditions;
use App\Monitoring\Heartbeat\HeartbeatName;
use App\Monitoring\Heartbeat\HeartbeatPinger;
use App\Monitoring\Heartbeat\HeartbeatState;
use App\Monitoring\MonitoringEngine;
use App\Monitoring\MonitoringReason;
use App\Owner\SystemStatus;
use App\Platform\DisasterRecovery\PlatformRecoveryHealth;
use App\Pricing\PlanTier;
use App\Pricing\ProductType;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\Client\Factory;
use Illuminate\Http\Client\Request;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\Artisan;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Queue;
use Illuminate\Support\Facades\Schedule;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\Concerns\ActsAsOwner;
use Tests\Concerns\CreatesBackups;
use Tests\TestCase;

final class MonitoringHeartbeatTest extends TestCase
{
    use ActsAsOwner, CreatesBackups, RefreshDatabase;

    private const TOKEN = 'SECRET-HEARTBEAT-TOKEN-4f9c2d';

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups();
        Cache::flush();
        Http::preventStrayRequests();
        Http::fake(['*' => Http::response('', 200)]);
        config(['backup.scheduler.enabled' => false]);
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    private function url(HeartbeatName $name): string
    {
        return 'https://uptime.example/api/v1/heartbeat/'.self::TOKEN.'-'.$name->value;
    }

    private function configure(HeartbeatName ...$names): void
    {
        foreach ($names as $name) {
            config(['monitoring.heartbeat.urls.'.$name->value => $this->url($name)]);
        }
    }

    private function beat(HeartbeatName $name): string
    {
        Artisan::call('monitoring:heartbeat', ['name' => $name->value]);

        return Artisan::output();
    }

    private function assertPings(int $count): void
    {
        Http::assertSentCount($count);
    }

    // --- defaults ----------------------------------------------------------------------------------------------------

    public function test_defaults_configure_nothing_and_send_nothing(): void
    {
        $config = require base_path('config/monitoring.php');
        foreach (HeartbeatName::cases() as $name) {
            $this->assertNull($config['heartbeat']['urls'][$name->value]);
            $this->assertFalse($name->configured());
            $this->assertStringContainsString('not_configured', $this->beat($name));
        }
        $this->assertPings(0);
        $this->assertSame(5, $config['heartbeat']['timeout_seconds']);
        $this->assertSame(26, (require base_path('config/platform_backup.php'))['max_verified_age_hours']);
    }

    public function test_no_heartbeat_is_scheduled_without_a_url_and_each_is_scheduled_with_one(): void
    {
        $due = fn (): array => collect(Schedule::events())
            ->filter(fn ($event) => str_contains((string) $event->command, 'monitoring:heartbeat') && $event->filtersPass($this->app))
            ->map(fn ($event) => (string) $event->command)->all();

        $this->assertSame([], $due());

        $this->configure(...HeartbeatName::cases());
        $this->assertCount(4, $due());
        $this->assertTrue(collect(Schedule::events())->every(fn ($e) => ! str_contains((string) $e->command, 'monitoring:heartbeat') || $e->withoutOverlapping));
    }

    public function test_unknown_name_fails_without_pinging(): void
    {
        $this->artisan('monitoring:heartbeat', ['name' => 'bogus'])->assertFailed();
        $this->assertPings(0);
    }

    // --- scheduler ---------------------------------------------------------------------------------------------------

    public function test_scheduler_pings_once_while_the_scheduler_heartbeat_is_fresh(): void
    {
        $this->configure(HeartbeatName::Scheduler);
        Cache::forever(SystemStatus::SCHEDULER_HEARTBEAT, now()->subMinute()->toIso8601String());

        $this->assertStringContainsString('scheduler: sent', $this->beat(HeartbeatName::Scheduler));

        Http::assertSentCount(1);
        Http::assertSent(fn (Request $r) => $r->method() === 'GET' && $r->url() === $this->url(HeartbeatName::Scheduler));
    }

    public function test_scheduler_stays_silent_when_stale_or_never_run(): void
    {
        $this->configure(HeartbeatName::Scheduler);

        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::Scheduler));
        Cache::forever(SystemStatus::SCHEDULER_HEARTBEAT, now()->subMinutes(10)->toIso8601String());
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::Scheduler));

        $this->assertPings(0);
    }

    // --- queue -------------------------------------------------------------------------------------------------------

    private function databaseQueue(): void
    {
        config(['queue.default' => 'database', 'queue.connections.database.driver' => 'database']);
    }

    /** What a live worker does when it runs the pulse job that monitoring:run queued. */
    private function workerPulse(string $queue, int $minutesAgo = 0): void
    {
        Carbon::setTestNow(now()->subMinutes($minutesAgo));
        try {
            (new RecordWorkerPulse($queue))->handle(app(MonitoringEngine::class));
        } finally {
            Carbon::setTestNow();
        }
    }

    public function test_queue_pings_when_workers_pulse_and_nothing_is_stuck(): void
    {
        $this->configure(HeartbeatName::Queue);
        $this->databaseQueue();
        $this->workerPulse('default');
        $this->workerPulse('backups');

        $this->assertStringContainsString('queue: sent', $this->beat(HeartbeatName::Queue));

        $this->assertPings(1);
    }

    public function test_queue_stays_silent_for_a_stale_pulse_a_missing_pulse_a_stuck_job_the_sync_driver_or_no_monitored_queue(): void
    {
        $this->configure(HeartbeatName::Queue);
        $this->databaseQueue();

        // no pulse at all
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::Queue));

        // one pulse older than 15 minutes
        $this->workerPulse('default');
        $this->workerPulse('backups', minutesAgo: 20);
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::Queue));
        $this->workerPulse('backups');
        $this->assertStringContainsString('queue: sent', $this->beat(HeartbeatName::Queue));
        $this->assertPings(1);

        // a job waiting longer than the Owner system page's 15 minute limit
        DB::table('jobs')->insert(['queue' => 'default', 'payload' => '{}', 'attempts' => 0, 'reserved_at' => null, 'available_at' => now()->subMinutes(30)->timestamp, 'created_at' => now()->subMinutes(30)->timestamp]);
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::Queue));
        DB::table('jobs')->delete();

        // no queue to monitor: nothing proves a worker is alive
        $configured = config('monitoring.worker_queues');
        config(['monitoring.worker_queues' => []]);
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::Queue));
        config(['monitoring.worker_queues' => $configured]);

        // sync driver: no worker exists
        config(['queue.default' => 'sync']);
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::Queue));

        $this->assertPings(1);
    }

    public function test_a_dead_worker_is_noticed_even_though_monitoring_run_keeps_writing_the_worker_rows(): void
    {
        $this->configure(HeartbeatName::Queue);
        $this->databaseQueue();
        Queue::fake(); // monitoring:run queues its pulse jobs, but no worker ever runs them
        $this->workerPulse('default');
        $this->workerPulse('backups');
        $pulse = RecordWorkerPulse::lastPulseAt('default');
        $outputs = [];

        try {
            foreach ([5, 10, 15, 20, 25, 30] as $minute) {
                Carbon::setTestNow($pulse->copy()->addMinutes($minute));
                $this->artisan('monitoring:run')->assertSuccessful();
                $outputs[$minute] = $this->beat(HeartbeatName::Queue);
            }
            $row = MonitoringResult::query()->where('check_id', 'platform.worker')->where('subject_id', 'default')->firstOrFail();

            $this->assertStringContainsString('queue: sent', $outputs[5]);
            $this->assertStringContainsString('queue: sent', $outputs[10]);
            $this->assertStringContainsString('queue: sent', $outputs[15]); // exactly 15 minutes: not older than the limit
            $this->assertStringContainsString('unhealthy', $outputs[20]);
            $this->assertStringContainsString('unhealthy', $outputs[30]);
            // The dispatcher's own writes never advance the proof of life ...
            $this->assertTrue($row->source_at->equalTo($pulse), 'source_at is still the last real pulse');
            $this->assertTrue($row->observed_at->greaterThan($pulse), 'while the engine renewed observed_at on every run');
            // ... so the in-app monitor reports the same dead worker.
            $this->assertSame(HealthStatus::Critical, $row->state);
            $this->assertSame(MonitoringReason::WORKER_STALE, $row->reason_code);
        } finally {
            Carbon::setTestNow();
        }
    }

    // --- platform backup ---------------------------------------------------------------------------------------------

    private function platformBackup(string $status, ?\DateTimeInterface $verifiedAt, ?\DateTimeInterface $createdAt = null): void
    {
        PlatformDatabaseBackup::query()->create([
            'source_environment' => 'testing', 'database_identity_sha256' => str_repeat('b', 64), 'database_driver' => 'sqlite',
            'retention_class' => 'daily', 'status' => $status, 'storage_disk' => 'platform-backups',
            'object_key' => 'platform/test/'.uniqid().'.enc', 'manifest_object_key' => 'platform/test/'.uniqid().'.json',
            'created_for_backup_at' => $createdAt ?? $verifiedAt ?? now(), 'verified_at' => $verifiedAt, 'size_bytes' => 1, 'sha256' => str_repeat('a', 64),
        ]);
    }

    public function test_an_old_platform_backup_verified_again_is_still_old(): void
    {
        $this->platformBackup('verified', now(), now()->subDays(20));
        $this->assertFalse(PlatformDatabaseBackup::newestVerified()->isFresh());
        $this->assertSame(PlatformRecoveryHealth::Stale, PlatformDatabaseBackup::newestVerified()->recoveryHealth());
        Queue::fake();
        $this->artisan('monitoring:run')->assertSuccessful();
        $this->assertSame(HealthStatus::Attention, MonitoringResult::query()->where('check_id', 'platform.backup')->sole()->state);
        $this->assertSame(HeartbeatState::Unhealthy, app(HeartbeatConditions::class)->evaluate(HeartbeatName::PlatformBackup));

        $this->platformBackup('verified', now()->subHour());
        $this->assertSame(HeartbeatState::Healthy, app(HeartbeatConditions::class)->evaluate(HeartbeatName::PlatformBackup));
    }

    public function test_platform_backup_pings_for_a_young_verified_backup_only(): void
    {
        $this->configure(HeartbeatName::PlatformBackup);

        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::PlatformBackup)); // none at all
        $this->platformBackup('verification_failed', now());
        $this->platformBackup('uploaded', null);
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::PlatformBackup)); // newest is not verified
        $this->platformBackup('verified', now()->subHours(27));
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::PlatformBackup)); // too old
        $this->assertPings(0);

        $this->platformBackup('verified', now()->subHours(25));
        $this->assertStringContainsString('platform_backup: sent', $this->beat(HeartbeatName::PlatformBackup));
        $this->assertPings(1);
    }

    public function test_one_named_threshold_drives_the_heartbeat_and_recovery_health(): void
    {
        $this->configure(HeartbeatName::PlatformBackup);
        $this->platformBackup('verified', now()->subHours(100));
        $backup = PlatformDatabaseBackup::query()->firstOrFail();

        $this->assertSame('stale', $backup->recoveryHealth()->value);
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::PlatformBackup));

        config(['platform_backup.max_verified_age_hours' => 192]); // weekly cadence under the 7-day RPO
        $this->assertSame('healthy', $backup->recoveryHealth()->value);
        $this->assertStringContainsString('platform_backup: sent', $this->beat(HeartbeatName::PlatformBackup));
    }

    public function test_the_monitor_and_the_owner_page_read_the_same_named_threshold(): void
    {
        Queue::fake();
        $this->platformBackup('verified', now()->subHours(25));

        // 25 hours is inside the default 26 hours ...
        $this->artisan('monitoring:run')->assertSuccessful();
        $result = MonitoringResult::query()->where('check_id', 'platform.backup')->firstOrFail();
        $this->assertSame(HealthStatus::Healthy, $result->state);
        $this->assertSame(MonitoringReason::MONITORING_OK, $result->reason_code);
        $this->assertNotSame('stale', $this->ownerReadiness());

        // ... and outside a 24 hour value, for every consumer at once
        config(['platform_backup.max_verified_age_hours' => 24]);
        $this->artisan('monitoring:run')->assertSuccessful();
        $this->assertSame(MonitoringReason::PLATFORM_BACKUP_STALE, MonitoringResult::query()->where('check_id', 'platform.backup')->firstOrFail()->reason_code);
        $this->assertSame('stale', $this->ownerReadiness());
        $this->assertSame('stale', PlatformDatabaseBackup::query()->firstOrFail()->recoveryHealth()->value);
    }

    private function ownerReadiness(): string
    {
        config([
            'platform_backup.storage_driver' => 's3',
            'filesystems.disks.platform_backups.driver' => 's3',
            'filesystems.disks.platform_backups.endpoint' => 'https://fsn1.your-objectstorage.com',
            'filesystems.disks.platform_backups.region' => 'fsn1',
            'filesystems.disks.platform_backups.bucket' => 'platform-private-bucket',
            'filesystems.disks.platform_backups.key' => 'k',
            'filesystems.disks.platform_backups.secret' => 's',
            'owner_integration_credentials.environment_fallbacks.platform_backup_s3_access_key' => true,
            'owner_integration_credentials.environment_fallbacks.platform_backup_s3_secret_key' => true,
            'platform_backup.encryption.current_key_id' => 'test-v1',
            'platform_backup.encryption.keys.test-v1' => base64_encode(str_repeat('x', 32)),
            'platform_backup.verification_connection' => 'm9_platform_verify',
            'platform_backup.verification_database_prefix' => 'wpcg_m9_dr_test_',
            'platform_backup.verification_isolated' => true,
            'database.connections.m9_platform_verify' => array_merge(config('database.connections.mysql'), [
                'driver' => 'mysql', 'host' => '127.0.0.1', 'database' => 'information_schema', 'username' => 'u', 'password' => 'p',
            ]),
        ]);
        $this->asOwner();
        $response = $this->get(route('owner.platform-backups.index'))->assertOk();

        return (string) $response->viewData('readiness');
    }

    // --- customer backup ---------------------------------------------------------------------------------------------

    private function serviceSite(string $tier = 'secure', string $url = 'https://company.example'): Website
    {
        $site = $this->backupReadySite($url);
        $site['website']->subscription->update(['product_type' => ProductType::WordPress, 'plan' => PlanTier::from($tier)]);
        app(SubscriptionBackupEntitlementRecorder::class)->record($site['website']->subscription->refresh(), 'heartbeat-test', now()->subDays(60));
        $site['website']->activeConnector->forceFill(['last_seen_at' => now(), 'created_at' => now()->subDays(60)])->save();

        return $site['website']->refresh();
    }

    private function lastRun(array $overrides = []): void
    {
        Cache::put(ScheduleBackups::LAST_RUN, array_replace(['at' => now()->subMinutes(2)->toIso8601String(), 'counts' => ['satisfied' => 1]], $overrides), now()->addDay());
    }

    public function test_customer_backup_is_not_applicable_while_the_scheduler_gate_is_closed(): void
    {
        $this->configure(HeartbeatName::CustomerBackup);
        $this->serviceSite();
        $this->lastRun();

        config(['backup.scheduler.enabled' => false]);
        $output = $this->beat(HeartbeatName::CustomerBackup);
        $this->assertStringContainsString('not_applicable', $output);
        $this->assertStringNotContainsString('sent', $output);

        config(['backup.scheduler.enabled' => true, 'platform.recovery_mode' => true]);
        $this->assertStringContainsString('not_applicable', $this->beat(HeartbeatName::CustomerBackup));

        $this->assertPings(0);
    }

    public function test_customer_backup_pings_when_the_scheduler_ran_and_no_site_is_overdue(): void
    {
        $this->configure(HeartbeatName::CustomerBackup);
        config(['backup.scheduler.enabled' => true]);
        $site = $this->serviceSite();
        $this->verifiedBackup($site, at: now()->subHours(20));
        $this->lastRun();

        $this->assertStringContainsString('customer_backup: sent', $this->beat(HeartbeatName::CustomerBackup));
        $this->assertPings(1);
    }

    public function test_customer_backup_with_no_serviced_site_pings_because_nothing_is_overdue(): void
    {
        $this->configure(HeartbeatName::CustomerBackup);
        config(['backup.scheduler.enabled' => true]);
        $this->lastRun();

        $this->assertStringContainsString('customer_backup: sent', $this->beat(HeartbeatName::CustomerBackup));
    }

    public function test_customer_backup_stays_silent_when_the_scheduler_never_ran_ran_long_ago_or_reported_errors(): void
    {
        $this->configure(HeartbeatName::CustomerBackup);
        config(['backup.scheduler.enabled' => true]);

        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::CustomerBackup)); // no last-run entry
        $this->lastRun(['at' => now()->subHour()->toIso8601String()]);
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::CustomerBackup)); // too old
        $this->lastRun(['counts' => ['error' => 1, 'satisfied' => 2]]);
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::CustomerBackup)); // a website raised
        $this->lastRun(['denied' => 'switch_off']);
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::CustomerBackup)); // gate open now, last run was denied

        $this->assertPings(0);
    }

    public function test_customer_backup_stays_silent_for_an_overdue_site_and_ignores_an_offline_connector(): void
    {
        $this->configure(HeartbeatName::CustomerBackup);
        config(['backup.scheduler.enabled' => true]);
        $site = $this->serviceSite(); // secure = daily: overdue after 2 days
        $this->lastRun();

        // never backed up, service started 60 days ago
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::CustomerBackup));
        // last verified backup 3 days ago
        $this->verifiedBackup($site, at: now()->subDays(3));
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::CustomerBackup));
        $this->assertPings(0);

        // a connector that stopped reporting in is a different alert, not a scheduler failure
        $site->activeConnector->forceFill(['last_seen_at' => now()->subDays(5)])->save();
        $this->assertStringContainsString('customer_backup: sent', $this->beat(HeartbeatName::CustomerBackup));
    }

    public function test_the_gate_website_list_must_match_websites_in_scope(): void
    {
        $this->configure(HeartbeatName::CustomerBackup);
        config(['backup.scheduler.enabled' => true]);
        $site = $this->serviceSite();
        $this->serviceSite(url: 'https://other.example'); // overdue, but not on the list
        $this->verifiedBackup($site, at: now()->subHours(5));
        $this->lastRun();

        // a typo or a recreated site: backup:schedule would consider nothing
        config(['backup.scheduler.website_ids' => '0f5d3a52-7a3a-4a34-9d1f-3a7a6b1c0099']);
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::CustomerBackup));

        // one listed site exists, the other listed UUID does not
        config(['backup.scheduler.website_ids' => $site->uuid.',0f5d3a52-7a3a-4a34-9d1f-3a7a6b1c0099']);
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::CustomerBackup));
        $this->assertPings(0);

        // the listed site is healthy; the unlisted overdue site is not the scheduler's business
        config(['backup.scheduler.website_ids' => $site->uuid]);
        $this->assertStringContainsString('customer_backup: sent', $this->beat(HeartbeatName::CustomerBackup));

        // without a list the overdue second site counts
        config(['backup.scheduler.website_ids' => null]);
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::CustomerBackup));
    }

    public function test_lost_backup_storage_stops_the_ping_although_backup_schedule_only_reports_refused(): void
    {
        $this->configure(HeartbeatName::CustomerBackup);
        config(['backup.scheduler.enabled' => true]);
        $site = $this->serviceSite();
        $this->verifiedBackup($site, at: now()->subHours(5)); // nothing is overdue: only the platform fault is left
        $this->artisan('backup:schedule')->assertSuccessful();
        $this->assertStringContainsString('customer_backup: sent', $this->beat(HeartbeatName::CustomerBackup));

        config(['backup.storage' => null]);
        $this->artisan('backup:schedule')->assertSuccessful();

        $this->assertSame(['refused' => 1], Cache::get(ScheduleBackups::LAST_RUN)['counts']);
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::CustomerBackup));
        $this->assertPings(1);

        config(['backup.storage' => 'local']);
        $this->artisan('backup:schedule')->assertSuccessful();
        $this->assertStringContainsString('customer_backup: sent', $this->beat(HeartbeatName::CustomerBackup));
    }

    public function test_a_missing_backup_plan_configuration_stops_the_ping(): void
    {
        $this->configure(HeartbeatName::CustomerBackup);
        config(['backup.scheduler.enabled' => true]);
        $site = $this->serviceSite();
        $this->verifiedBackup($site, at: now()->subHours(5));
        config(['backup.plans.wordpress.secure' => []]);
        $this->lastRun();

        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::CustomerBackup));
    }

    public function test_a_plan_without_backups_and_an_inactive_subscription_are_not_this_heartbeats_business(): void
    {
        $this->configure(HeartbeatName::CustomerBackup);
        config(['backup.scheduler.enabled' => true]);
        $this->lastRun();

        // PROBONO has no backups: no verified backup for 60 days is expected, not a failure
        $site = $this->serviceSite();
        $site->subscription->forceFill(['internal_plan' => InternalPlan::Probono, 'status' => SubscriptionStatus::Active, 'internal_ends_at' => null])->save();
        $this->assertStringContainsString('customer_backup: sent', $this->beat(HeartbeatName::CustomerBackup));

        // the same site on a normal plan is overdue ...
        $site->subscription->forceFill(['internal_plan' => null])->save();
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::CustomerBackup));

        // ... unless the subscription does not grant access: backup:schedule serves no past-due site, even inside its grace period
        $site->subscription->forceFill(['status' => SubscriptionStatus::PastDue, 'grace_ends_at' => now()->addDays(3)])->save();
        $this->assertStringContainsString('customer_backup: sent', $this->beat(HeartbeatName::CustomerBackup));
        $site->subscription->forceFill(['status' => SubscriptionStatus::Active])->save();
        $this->assertStringContainsString('unhealthy', $this->beat(HeartbeatName::CustomerBackup));

        // ... and an ended subscription
        $site->subscription->forceFill(['status' => SubscriptionStatus::Canceled])->save();
        $this->assertStringContainsString('customer_backup: sent', $this->beat(HeartbeatName::CustomerBackup));
    }

    public function test_a_young_service_start_is_not_overdue_yet(): void
    {
        $this->configure(HeartbeatName::CustomerBackup);
        config(['backup.scheduler.enabled' => true]);
        $site = $this->serviceSite();
        $site->activeConnector->forceFill(['created_at' => now()->subHours(5)])->save();
        DB::table('subscription_backup_entitlements')->update(['effective_at' => now()->subHours(5)]);
        $this->lastRun();

        $this->assertStringContainsString('customer_backup: sent', $this->beat(HeartbeatName::CustomerBackup));
    }

    // --- URL handling and failure ------------------------------------------------------------------------------------

    #[DataProvider('unacceptableUrls')]
    public function test_only_plain_https_urls_are_ever_requested(string $url): void
    {
        Cache::forever(SystemStatus::SCHEDULER_HEARTBEAT, now()->toIso8601String());
        config(['monitoring.heartbeat.urls.scheduler' => $url]);
        Log::spy();

        $output = $this->beat(HeartbeatName::Scheduler);

        $this->assertStringContainsString('scheduler: refused', $output);
        $this->assertPings(0);
        $this->assertStringNotContainsString('SECRET', $output);
        Log::shouldHaveReceived('warning')->once()->withArgs(fn (string $message, array $context) => $context === ['heartbeat' => 'scheduler', 'result' => 'refused']);
    }

    public static function unacceptableUrls(): array
    {
        return [
            'http' => ['http://uptime.example/SECRET'],
            'ftp' => ['ftp://uptime.example/SECRET'],
            'no scheme' => ['uptime.example/SECRET'],
            'credentials' => ['https://user:SECRET@uptime.example/x'],
            'whitespace' => ['https://uptime.example/SECRET x'],
            'loopback ip' => ['https://127.0.0.1/SECRET'],
            'private ip' => ['https://10.0.0.5/SECRET'],
            'metadata ip' => ['https://169.254.169.254/SECRET'],
            'localhost' => ['https://localhost/SECRET'],
        ];
    }

    public function test_redirects_are_not_followed_and_count_as_a_failed_ping(): void
    {
        Cache::forever(SystemStatus::SCHEDULER_HEARTBEAT, now()->toIso8601String());
        $this->configure(HeartbeatName::Scheduler);
        Http::swap(new Factory);
        Http::fake([
            $this->url(HeartbeatName::Scheduler) => Http::response('', 302, ['Location' => 'https://elsewhere.example/'.self::TOKEN]),
            'https://elsewhere.example/*' => Http::response('', 200),
        ]);
        Log::spy();

        $this->assertStringContainsString('scheduler: failed', $this->beat(HeartbeatName::Scheduler));

        Http::assertSentCount(1);
        Http::assertNotSent(fn (Request $r) => str_contains($r->url(), 'elsewhere.example'));
    }

    public function test_the_http_client_is_configured_without_redirects_proxy_and_with_a_short_timeout(): void
    {
        Cache::forever(SystemStatus::SCHEDULER_HEARTBEAT, now()->toIso8601String());
        $this->configure(HeartbeatName::Scheduler);
        config(['monitoring.heartbeat.timeout_seconds' => 99]);
        $captured = null;
        Http::fake(function (Request $request, array $options) use (&$captured) {
            $captured = $options;

            return Http::response('', 200);
        });

        $this->beat(HeartbeatName::Scheduler);

        $this->assertFalse($captured['allow_redirects']);
        $this->assertSame('', $captured['proxy']);
        $this->assertFalse($captured['cookies']);
        $this->assertSame(10, (int) $captured['timeout'], 'a configured 99 s is clamped to 10 s');
        $this->assertLessThanOrEqual(5, (int) $captured['connect_timeout']);
    }

    public function test_a_failing_ping_never_throws_and_never_leaks_the_url(): void
    {
        Cache::forever(SystemStatus::SCHEDULER_HEARTBEAT, now()->toIso8601String());
        $this->configure(HeartbeatName::Scheduler);
        Http::fake(fn () => throw new ConnectionException('cURL error 28: timeout for '.$this->url(HeartbeatName::Scheduler)));
        Log::spy();

        $exit = Artisan::call('monitoring:heartbeat', ['name' => 'scheduler']);
        $output = Artisan::output();

        $this->assertSame(0, $exit);
        $this->assertStringContainsString('scheduler: failed', $output);
        $this->assertStringNotContainsString(self::TOKEN, $output);
        Log::shouldHaveReceived('warning')->once()->withArgs(function (string $message, array $context) {
            return $context === ['heartbeat' => 'scheduler', 'result' => 'failed'] && ! str_contains($message.json_encode($context), self::TOKEN);
        });
    }

    public function test_a_server_error_is_a_failed_ping_without_the_url_in_logs(): void
    {
        Cache::forever(SystemStatus::SCHEDULER_HEARTBEAT, now()->toIso8601String());
        $this->configure(HeartbeatName::Scheduler);
        Http::swap(new Factory);
        Http::fake(['*' => Http::response('boom', 500)]);
        Log::spy();

        $this->assertStringContainsString('scheduler: failed', $this->beat(HeartbeatName::Scheduler));
        Log::shouldHaveReceived('warning')->once()->withArgs(fn (string $message, array $context) => ! str_contains($message.json_encode($context), self::TOKEN));
    }

    public function test_a_healthy_ping_prints_and_logs_no_url(): void
    {
        Cache::forever(SystemStatus::SCHEDULER_HEARTBEAT, now()->toIso8601String());
        $this->configure(HeartbeatName::Scheduler);
        Log::spy();

        $output = $this->beat(HeartbeatName::Scheduler);

        $this->assertSame("scheduler: sent\n", $output);
        Log::shouldNotHaveReceived('warning');
        $this->assertTrue(HeartbeatPinger::acceptable('https://uptime.betterstack.com/api/v1/heartbeat/abc123'));
    }
}
