<?php

namespace Tests\Feature\Backups;

use App\Backups\BackupPolicy;
use App\Backups\BackupReason;
use App\Backups\BackupRefused;
use App\Backups\BackupService;
use App\Backups\BackupStatus;
use App\Backups\Scheduling\ScheduledBackupPlanner;
use App\Backups\SubscriptionBackupEntitlementRecorder;
use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Models\Backup;
use App\Models\Website;
use App\Models\WebsiteEvent;
use App\Pricing\PlanTier;
use App\Pricing\ProductType;
use App\Release\BackupSchedulerGate;
use App\Support\StrictBool;
use Carbon\Carbon;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Artisan;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Queue;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\Concerns\CreatesBackups;
use Tests\TestCase;

class ScheduledBackupSchedulerTest extends TestCase
{
    use CreatesBackups, RefreshDatabase;

    private const UUID_A = '0f5d3a52-7a3a-4a34-9d1f-3a7a6b1c0001';

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups();
        Queue::fake();
        Cache::flush();
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    /** @return array{website: Website, credential: string} */
    private function planSite(string $product = 'wordpress', string $tier = 'secure', string $url = 'https://company.example'): array
    {
        $site = $this->backupReadySite($url);
        $site['website']->subscription->update(['product_type' => ProductType::from($product), 'plan' => PlanTier::from($tier)]);
        app(SubscriptionBackupEntitlementRecorder::class)->record($site['website']->subscription->refresh(), 'scheduler-test', now()->subMinute());

        return ['website' => $site['website']->refresh(), 'credential' => $site['credential']];
    }

    private function freshEvidence(Website $website): void
    {
        $website->activeConnector->forceFill(['last_seen_at' => now()])->save();
        $this->refreshCapabilityEvidence($website->fresh());
    }

    private function staleEvidence(Website $website, int $secondsOld = 900): void
    {
        $website->capabilitySnapshot()->update(['checked_at' => now()->subSeconds($secondsOld)]);
    }

    private function runScheduler(): void
    {
        $this->artisan('backup:schedule')->assertSuccessful();
    }

    private function backupJobs(Website $website): int
    {
        return $website->jobs()->whereIn('type', ['BACKUP_FILES', 'BACKUP_DATABASE', 'BACKUP_FULL'])->count();
    }

    // --- switch and release gate -------------------------------------------------------------------------------------

    public function test_default_configuration_is_off_and_dangerous_switches_stay_off(): void
    {
        $config = require base_path('config/backup.php');
        $this->assertFalse($config['scheduler']['enabled'], 'BACKUP_SCHEDULER_ENABLED defaults to off');
        $this->assertFalse($config['restore']['enabled']);
        $this->assertFalse(config('security.remediation.enabled'));
    }

    public function test_switch_off_queues_nothing_and_requests_no_refresh(): void
    {
        config(['backup.scheduler.enabled' => false]);
        $site = $this->planSite();
        $this->staleEvidence($site['website']);

        $this->runScheduler();

        $this->assertSame('switch_off', app(BackupSchedulerGate::class)->denial());
        $this->assertSame(0, $site['website']->backups()->count());
        $this->assertSame(0, $site['website']->jobs()->count());
    }

    #[DataProvider('nonStrictValues')]
    public function test_only_an_explicit_on_value_enables_the_switch(mixed $raw, bool $expected): void
    {
        $this->assertSame($expected, StrictBool::parse($raw));
    }

    public static function nonStrictValues(): array
    {
        return [['true', true], ['1', true], ['on', true], ['false', false], ['off', false], ['', false], ['enabled', false], ['yes please', false], [null, false]];
    }

    public function test_a_marketing_profile_in_production_keeps_the_scheduler_closed(): void
    {
        $this->app['env'] = 'production';
        config(['marketing_release.profile' => 'marketing_only']);
        $site = $this->planSite();

        $this->runScheduler();

        $this->assertSame('release_profile_closed', app(BackupSchedulerGate::class)->denial());
        $this->assertSame(0, $site['website']->backups()->count());
    }

    public function test_production_owner_profile_needs_the_pilot_and_listed_websites(): void
    {
        $this->app['env'] = 'production';
        config(['marketing_release.profile' => 'production_owner', 'marketing_release.production_owner_enabled' => true]);
        $site = $this->planSite();
        $gate = app(BackupSchedulerGate::class);

        $this->assertSame('pilot_closed', $gate->denial());
        $this->runScheduler();
        $this->assertSame(0, $site['website']->backups()->count());

        config([
            'marketing_release.production_pilot_enabled' => true,
            'marketing_release.production_pilot_emails' => ['invited@example.test'],
            'services.stripe.secret' => 'sk_test_x', 'services.stripe.key' => 'pk_test_x',
            'services.stripe.allow_live_mode' => false, 'services.stripe.mode' => 'test', 'services.stripe.webhook_secret' => 'whsec_x',
        ]);
        $this->assertSame('website_ids_missing', $gate->denial(), 'the pilot never schedules a site nobody listed');

        config(['backup.scheduler.website_ids' => 'not-a-uuid']);
        $this->assertSame('website_ids_invalid', $gate->denial());

        config(['backup.scheduler.website_ids' => $site['website']->uuid]);
        $this->assertNull($gate->denial());
        $this->runScheduler();
        $this->assertSame(1, $site['website']->backups()->count());

        config(['marketing_release.production_pilot_enabled' => false]);
        $this->assertSame('pilot_closed', $gate->denial());
    }

    public function test_platform_recovery_mode_closes_the_gate(): void
    {
        config(['platform.recovery_mode' => true]);

        $this->assertSame('platform_recovery_mode', app(BackupSchedulerGate::class)->denial());
    }

    // --- cadence from the plan ---------------------------------------------------------------------------------------

    #[DataProvider('plans')]
    public function test_cadence_comes_from_the_plan_entitlement(string $product, string $tier, string $windowPrefix): void
    {
        $site = $this->planSite($product, $tier);

        $this->runScheduler();

        $backup = $site['website']->backups()->sole();
        $this->assertStringStartsWith($windowPrefix.':', (string) $backup->schedule_window);
        $this->assertSame(BackupReason::Scheduled, $backup->reason);
        $this->assertSame(1, $this->backupJobs($site['website']));
    }

    public static function plans(): array
    {
        return [
            'wp basic monthly' => ['wordpress', 'basic', 'monthly'],
            'wp business weekly' => ['wordpress', 'business', 'weekly'],
            'wp secure daily' => ['wordpress', 'secure', 'daily'],
            'woo basic weekly' => ['woocommerce', 'basic', 'weekly'],
            'woo business daily' => ['woocommerce', 'business', 'daily'],
            'woo secure daily' => ['woocommerce', 'secure', 'daily'],
        ];
    }

    public function test_repeated_runs_never_queue_a_second_backup_in_the_window(): void
    {
        $site = $this->planSite();

        $this->runScheduler();
        $this->runScheduler();
        $this->runScheduler();

        $this->assertSame(1, $site['website']->backups()->count());
        $this->assertSame(1, $this->backupJobs($site['website']));
    }

    public function test_a_verified_backup_satisfies_the_window(): void
    {
        $site = $this->planSite();
        $this->runScheduler();
        $backup = $site['website']->backups()->sole();
        $backup->forceFill(['status' => BackupStatus::Verified, 'verified_at' => now()])->save();
        $site['website']->jobs()->delete();

        $this->runScheduler();

        $this->assertSame(1, $site['website']->backups()->count());
    }

    // --- evidence freshness -------------------------------------------------------------------------------------------

    public function test_stale_evidence_requests_a_refresh_and_no_backup(): void
    {
        $site = $this->planSite();
        $this->staleEvidence($site['website']);

        $this->runScheduler();
        $this->runScheduler(); // cooldown + a refresh already waiting: no second one

        $this->assertSame(0, $site['website']->backups()->count());
        $this->assertSame(0, $this->backupJobs($site['website']));
        $refresh = $site['website']->jobs()->where('type', JobType::GetInventory)->get();
        $this->assertCount(1, $refresh);
        $this->assertSame('system:backup-scheduler', $refresh[0]->requested_by);
        $this->assertTrue($site['website']->events()->where('event', 'compatibility.check_requested')->where('data->source', 'backup_scheduler')->exists());
    }

    public function test_evidence_about_to_expire_is_refreshed_not_used(): void
    {
        $site = $this->planSite();
        // 250 s old: still valid for the capability layer, but not for the time the connector needs to collect the job.
        $this->staleEvidence($site['website'], 250);

        $this->runScheduler();

        $this->assertSame(0, $this->backupJobs($site['website']));
        $this->assertSame(1, $site['website']->jobs()->where('type', JobType::GetInventory)->count());
    }

    public function test_arriving_evidence_queues_the_waiting_backup_once(): void
    {
        $site = $this->planSite();
        $this->staleEvidence($site['website']);
        $this->runScheduler();
        $this->assertSame(0, $this->backupJobs($site['website']));

        $this->withHeaders($this->connectorHeaders($site))
            ->postJson(route('api.v1.connector.inventory'), $this->inventoryPayload() + ['compatibility' => $this->compatibilityFacts()])
            ->assertSuccessful();

        $this->assertSame(1, $site['website']->backups()->count());
        $this->assertSame(1, $this->backupJobs($site['website']));

        // A second inventory (customer button, scheduled refresh) and another scheduler pass add nothing.
        $this->withHeaders($this->connectorHeaders($site))
            ->postJson(route('api.v1.connector.inventory'), $this->inventoryPayload() + ['compatibility' => $this->compatibilityFacts()])
            ->assertSuccessful();
        $this->runScheduler();
        $this->assertSame(1, $site['website']->backups()->count());
    }

    public function test_the_ingest_hook_is_inert_while_the_gate_is_closed(): void
    {
        config(['backup.scheduler.enabled' => false]);
        $site = $this->planSite();

        $this->withHeaders($this->connectorHeaders($site))
            ->postJson(route('api.v1.connector.inventory'), $this->inventoryPayload() + ['compatibility' => $this->compatibilityFacts()])
            ->assertSuccessful();

        $this->assertSame(0, $site['website']->backups()->count());
    }

    // --- skip rules ---------------------------------------------------------------------------------------------------

    public function test_an_active_update_restore_or_backup_job_blocks_the_scheduler(): void
    {
        foreach ([JobType::UpdatePlugin, JobType::Restore, JobType::BackupFiles] as $i => $type) {
            $site = $this->planSite('wordpress', 'secure', "https://busy{$i}.example");
            $site['website']->jobs()->create(['type' => $type, 'payload' => [], 'status' => JobStatus::Queued, 'requested_by' => 'test']);

            $this->runScheduler();

            $this->assertSame(0, $site['website']->backups()->count(), $type->value);
        }
    }

    public function test_a_backup_in_progress_blocks_the_scheduler_in_another_window(): void
    {
        $site = $this->planSite();
        app(BackupService::class)->request($site['website'], BackupReason::Manual, 'test');
        $site['website']->jobs()->delete();

        $this->runScheduler();

        $this->assertSame(1, $site['website']->backups()->count(), 'only the manual one');
    }

    public function test_an_offline_connector_gets_nothing_not_even_a_refresh(): void
    {
        $site = $this->planSite();
        $site['website']->activeConnector->forceFill(['last_seen_at' => now()->subHours(2)])->save();
        $this->staleEvidence($site['website']);

        $this->runScheduler();

        $this->assertSame(0, $site['website']->jobs()->count());
        $this->assertSame(0, $site['website']->backups()->count());
    }

    public function test_an_inactive_subscription_gets_nothing(): void
    {
        $site = $this->planSite();
        $site['website']->subscription->update(['status' => 'past_due']);

        $this->runScheduler();

        $this->assertSame(0, $site['website']->backups()->count());
    }

    public function test_a_blocked_capability_is_not_refreshed_around(): void
    {
        $site = $this->planSite();
        $capabilities = $site['website']->capabilitySnapshot->capabilities;
        $capabilities['BACKUP_READY']['scopes']['files']['status'] = 'BLOCK';
        $site['website']->capabilitySnapshot->forceFill(['capabilities' => $capabilities])->save();

        $this->runScheduler();

        $this->assertSame(0, $site['website']->backups()->count());
        $this->assertSame(0, $site['website']->jobs()->where('type', JobType::GetInventory)->count());
    }

    // --- failures, retries, visibility --------------------------------------------------------------------------------

    public function test_failed_backups_are_retried_with_backoff_then_reported_once(): void
    {
        $this->travelTo('2026-12-07 02:00:00 UTC'); // far from midnight: all retries stay in one daily window
        $site = $this->planSite();
        $website = $site['website'];
        $this->runScheduler();
        $this->assertSame(1, $website->backups()->count());

        foreach ([1 => 61, 2 => 121] as $failures => $minutes) {
            $this->failLatest($website);
            $this->runScheduler(); // right after a failure: backoff, nothing new
            $this->assertSame($failures, $website->backups()->count());

            $this->travel($minutes)->minutes();
            $this->freshEvidence($website);
            $this->runScheduler();
            $this->assertSame($failures + 1, $website->backups()->count(), "retry {$failures}");
            $this->assertStringEndsWith('#'.($failures + 1), (string) $website->backups()->latest('id')->first()->schedule_window);
        }

        $this->failLatest($website);
        $this->travel(181)->minutes();
        $this->freshEvidence($website);
        $this->runScheduler();
        $this->runScheduler();

        $this->assertSame(3, $website->backups()->count(), 'attempts are bounded');
        $this->assertSame(1, WebsiteEvent::where('website_id', $website->id)->where('event', 'backup.schedule_exhausted')->count(), 'reported once');
    }

    public function test_a_corrupt_backup_counts_as_a_failed_attempt(): void
    {
        $site = $this->planSite();
        $this->runScheduler();
        $site['website']->backups()->sole()->forceFill(['status' => BackupStatus::Corrupt, 'completed_at' => now()->subHours(3)])->save();
        $site['website']->jobs()->delete();
        $this->freshEvidence($site['website']);

        $this->runScheduler();

        $this->assertSame(2, $site['website']->backups()->count());
    }

    public function test_only_verified_counts_as_a_successful_backup_for_the_site(): void
    {
        $site = $this->planSite();
        $this->runScheduler();

        $this->assertSame(0, $site['website']->backups()->where('status', BackupStatus::Verified)->count());
    }

    // --- tenant isolation ---------------------------------------------------------------------------------------------

    public function test_website_allowlist_limits_every_action_to_the_listed_site(): void
    {
        $a = $this->planSite('wordpress', 'secure', 'https://a.example');
        $b = $this->planSite('wordpress', 'secure', 'https://b.example');
        $this->assertNotSame($a['website']->customer_id, $b['website']->customer_id);
        $this->staleEvidence($b['website']);
        config(['backup.scheduler.website_ids' => strtoupper($a['website']->uuid)]);

        $this->runScheduler();

        $this->assertSame(1, $a['website']->backups()->count());
        $this->assertSame(0, $b['website']->backups()->count());
        $this->assertSame(0, $b['website']->jobs()->count(), 'no refresh for an unlisted site either');

        // The ingest hook honours the same list.
        $this->staleEvidence($b['website']);
        $this->withHeaders($this->connectorHeaders($b))
            ->postJson(route('api.v1.connector.inventory'), $this->inventoryPayload() + ['compatibility' => $this->compatibilityFacts()])
            ->assertSuccessful();
        $this->assertSame(0, $b['website']->backups()->count());
    }

    public function test_each_backup_and_refresh_belongs_to_its_own_website(): void
    {
        $a = $this->planSite('wordpress', 'secure', 'https://a.example');
        $b = $this->planSite('woocommerce', 'basic', 'https://b.example');
        $this->staleEvidence($b['website']);

        $this->runScheduler();

        $this->assertSame($a['website']->id, Backup::where('schedule_window', 'like', 'daily:%')->sole()->website_id);
        $this->assertSame(0, $b['website']->backups()->count());
        $this->assertSame(1, $b['website']->jobs()->where('type', JobType::GetInventory)->count());
        $this->assertSame(0, $a['website']->jobs()->where('type', JobType::GetInventory)->count());
    }

    // --- follow-up hardening (PR #551 review notes) -------------------------------------------------------------------

    public function test_a_deleted_backup_does_not_satisfy_the_window_and_is_replaced_once(): void
    {
        $this->travelTo('2026-12-07 02:00:00 UTC');
        $site = $this->planSite();
        $website = $site['website'];
        $this->runScheduler();
        $website->backups()->sole()->forceFill(['status' => BackupStatus::Deleted, 'completed_at' => now()->subHours(5)])->save();
        $website->jobs()->delete();
        $this->freshEvidence($website);

        $this->runScheduler();
        $this->runScheduler();

        $this->assertSame(2, $website->backups()->count(), 'the deleted backup is replaced, not counted as the window\'s backup');
        $this->assertStringEndsWith('#2', (string) $website->backups()->latest('id')->first()->schedule_window);
        $this->assertSame(0, WebsiteEvent::where('website_id', $website->id)->where('event', 'backup.schedule_exhausted')->count());
    }

    public function test_a_verified_backup_after_a_failed_one_satisfies_the_window(): void
    {
        $this->travelTo('2026-12-07 02:00:00 UTC');
        $site = $this->planSite();
        $website = $site['website'];
        $this->runScheduler();
        $this->failLatest($website);
        $this->travel(61)->minutes();
        $this->freshEvidence($website);
        $this->runScheduler();
        $this->assertSame(2, $website->backups()->count());
        $website->backups()->latest('id')->first()->forceFill(['status' => BackupStatus::Verified, 'verified_at' => now()])->save();
        $website->jobs()->delete();
        $this->freshEvidence($website);

        $this->runScheduler();

        $this->assertSame(2, $website->backups()->count());
    }

    public function test_a_missed_window_is_not_made_up_and_the_next_one_gets_its_own_backup(): void
    {
        $this->travelTo('2026-12-07 02:00:00 UTC');
        $site = $this->planSite();
        $website = $site['website'];
        $this->runScheduler();
        $website->backups()->sole()->forceFill(['status' => BackupStatus::Verified, 'verified_at' => now()])->save();
        $website->jobs()->delete();

        $this->travelTo('2026-12-09 02:00:00 UTC'); // 12-08 was missed entirely
        $this->freshEvidence($website);
        $this->runScheduler();

        $this->assertEqualsCanonicalizing(['daily:2026-12-07', 'daily:2026-12-09'], $website->backups()->pluck('schedule_window')->all());
    }

    public function test_exhausted_is_not_claimed_when_max_attempts_is_missing_or_zero(): void
    {
        foreach ([0, null, -3] as $value) {
            Cache::flush();
            config(['backup.scheduler.max_attempts' => $value]);
            $site = $this->planSite('wordpress', 'secure', 'https://m'.abs((int) $value).($value === null ? 'n' : '').'.example');

            $this->runScheduler();

            $this->assertSame(1, $site['website']->backups()->count(), 'one attempt is always allowed');
            $this->assertSame(0, WebsiteEvent::where('website_id', $site['website']->id)->where('event', 'backup.schedule_exhausted')->count());
        }
    }

    #[DataProvider('windowBoundaries')]
    public function test_window_boundaries(string $frequency, string $at, string $zone, ?string $expected): void
    {
        $this->assertSame($expected, BackupPolicy::window($frequency, Carbon::parse($at, $zone)));
    }

    public static function windowBoundaries(): array
    {
        return [
            'daily year end' => ['daily', '2026-12-31 23:59:59', 'UTC', 'daily:2026-12-31'],
            'daily year start' => ['daily', '2027-01-01 00:00:00', 'UTC', 'daily:2027-01-01'],
            'daily local time is converted to UTC (before midnight UTC)' => ['daily', '2027-01-01 00:30:00', 'Europe/Budapest', 'daily:2026-12-31'],
            'daily local time is converted to UTC (after midnight UTC)' => ['daily', '2026-12-31 23:30:00', 'America/New_York', 'daily:2027-01-01'],
            'weekly ISO week 53' => ['weekly', '2027-01-03 12:00:00', 'UTC', 'weekly:2026-W53'],
            'weekly new ISO year' => ['weekly', '2027-01-04 00:00:00', 'UTC', 'weekly:2027-W01'],
            'weekly monday start' => ['weekly', '2026-12-07 00:00:00', 'UTC', 'weekly:2026-W50'],
            'weekly sunday end' => ['weekly', '2026-12-13 23:59:59', 'UTC', 'weekly:2026-W50'],
            'monthly month end' => ['monthly', '2026-01-31 23:59:59', 'UTC', 'monthly:2026-01'],
            'monthly month start' => ['monthly', '2026-02-01 00:00:00', 'UTC', 'monthly:2026-02'],
            'monthly year end' => ['monthly', '2026-12-31 23:00:00', 'UTC', 'monthly:2026-12'],
            'unknown cadence has no window' => ['hourly', '2026-12-07 00:00:00', 'UTC', null],
        ];
    }

    public function test_an_unexpected_exception_for_one_website_does_not_stop_the_others(): void
    {
        $broken = $this->planSite('wordpress', 'secure', 'https://broken.example');
        $other = $this->planSite('wordpress', 'secure', 'https://other.example');
        DB::table('subscriptions')->where('id', $broken['website']->subscription_id)->update(['plan' => 'not-a-plan']);
        Log::spy();

        $this->runScheduler();

        $this->assertSame(0, $broken['website']->backups()->count());
        $this->assertSame(1, $other['website']->backups()->count(), 'the run continued');
        Log::shouldHaveReceived('error')->withArgs(fn ($message, $context = []) => $message === 'Scheduled backup run failed for a website.'
            && ($context['website'] ?? null) === $broken['website']->uuid
            && array_keys($context) === ['website', 'exception'])->once();
    }

    public function test_exit_code_is_non_zero_only_when_every_attempted_website_errored(): void
    {
        $a = $this->planSite('wordpress', 'secure', 'https://a.example');
        $b = $this->planSite('wordpress', 'secure', 'https://b.example');
        DB::table('subscriptions')->where('id', $a['website']->subscription_id)->update(['plan' => 'not-a-plan']);

        // partial failure: the other website is handled, the run is not a failed run
        $this->assertSame(0, Artisan::call('backup:schedule'));
        $this->assertSame(1, $b['website']->backups()->count());

        // every attempted website errors
        DB::table('subscriptions')->where('id', $b['website']->subscription_id)->update(['plan' => 'not-a-plan']);
        $this->assertSame(1, Artisan::call('backup:schedule'));
        $this->assertSame(2, Cache::get('backup-scheduler:last-run')['counts']['error']);
    }

    public function test_already_scheduled_is_only_satisfied_when_a_window_backup_exists(): void
    {
        $site = $this->planSite();
        $this->partialMock(BackupService::class, fn ($mock) => $mock->shouldReceive('request')->once()->andThrow(new BackupRefused('ALREADY_SCHEDULED')));

        $this->runScheduler();

        $this->assertSame(0, $site['website']->backups()->count());
        $this->assertSame(1, (int) (Cache::get('backup-scheduler:last-run')['counts']['refused'] ?? 0), 'not reported as satisfied');
        $this->assertArrayNotHasKey('satisfied', Cache::get('backup-scheduler:last-run')['counts']);
    }

    public function test_the_exhausted_row_is_checked_and_written_inside_one_transaction(): void
    {
        $site = $this->planSite();
        $website = $site['website'];
        $levels = [];
        WebsiteEvent::creating(function (WebsiteEvent $event) use (&$levels) {
            if ($event->event === 'backup.schedule_exhausted') {
                $levels[] = DB::transactionLevel();
            }
        });
        $baseline = DB::transactionLevel();
        $planner = app(ScheduledBackupPlanner::class);
        $result = ['outcome' => 'exhausted', 'detail' => 'daily:2026-12-07'];

        $planner->report($website, $result);
        $planner->report($website, $result);

        $this->assertSame([$baseline + 1], $levels, 'written once, inside its own transaction (with the website row lock)');
    }

    // --- release profile gate branches --------------------------------------------------------------------------------

    public function test_staging_active_profile_follows_its_own_switch(): void
    {
        $this->app['env'] = 'production';
        config(['marketing_release.profile' => 'staging_active', 'marketing_release.staging_active_enabled' => false]);
        $gate = app(BackupSchedulerGate::class);

        $this->assertSame('release_profile_closed', $gate->denial());

        config(['marketing_release.staging_active_enabled' => true]);
        $this->assertNull($gate->denial());
    }

    #[DataProvider('closedProfiles')]
    public function test_other_profiles_are_closed_in_production_and_open_only_locally(string $profile): void
    {
        config(['marketing_release.profile' => $profile]);
        $gate = app(BackupSchedulerGate::class);

        $this->app['env'] = 'production';
        $this->assertSame('release_profile_closed', $gate->denial());

        $this->app['env'] = 'testing';
        $this->assertNull($gate->denial());
    }

    public static function closedProfiles(): array
    {
        return [['marketing_only'], ['invitation_beta'], ['staging_admin_qa']];
    }

    public function test_the_gate_is_closed_for_the_switch_even_on_an_open_profile(): void
    {
        config(['backup.scheduler.enabled' => false]);

        $this->assertSame('switch_off', app(BackupSchedulerGate::class)->denial());
    }

    private function failLatest(Website $website): void
    {
        $backup = $website->backups()->latest('id')->firstOrFail();
        app(BackupService::class)->fail($backup, 'BACKUP_FAILED', 'test');
    }

    /** @return array<string, mixed> */
    private function compatibilityFacts(): array
    {
        return [
            'schema_version' => 1, 'multisite' => false, 'layout' => 'standard', 'root_symlink' => false,
            'filesystem' => ['read_root' => true, 'read_content' => true, 'writable_root' => true, 'writable_content' => true, 'write_probe' => true, 'rename_probe' => true],
            'disk_free_bytes' => 1073741824,
            'database' => ['engine' => 'mysql', 'version' => '8.4.0', 'charset' => 'utf8mb4', 'standard_prefix' => true],
            'extensions' => ['curl' => true, 'openssl' => true, 'sodium' => true, 'zlib' => true, 'mysqli' => true],
            'php_limits' => ['memory_bytes' => 268435456, 'max_execution_seconds' => 120],
            'cron' => ['wp_cron_disabled' => false],
            'restore_isolation_provider_id' => 'tests.fake-host-isolation',
        ];
    }
}
