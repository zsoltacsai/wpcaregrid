<?php

namespace Tests\Feature\Compatibility;

use App\Billing\InternalPlan;
use App\Billing\InternalPlans;
use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Console\Commands\RefreshCompatibilityEvidence;
use App\Models\Connector;
use App\Models\Subscription;
use App\Models\SyntheticSiteFixture;
use App\Models\Website;
use App\Models\WebsiteEvent;
use App\Models\WebsiteJob;
use App\Pricing\ProductType;
use App\Release\StagingSchedulePolicy;
use App\Websites\Actor;
use Illuminate\Console\Scheduling\Schedule;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Routing\Middleware\ThrottleRequests;
use Illuminate\Support\Facades\Artisan;
use Tests\Concerns\ActsAsOwner;
use Tests\Concerns\PairsConnectors;
use Tests\TestCase;

/**
 * The scheduled compatibility evidence refresh (compatibility:refresh, docs/CONNECTOR_COMPATIBILITY.md "Scheduled
 * refresh"): off by default, read-only jobs only, at most once per interval, no pile-up, nothing for sites that are
 * offline, unserviced, synthetic or in recovery mode, one audit row (actor system) per queued refresh.
 */
class CompatibilityAutoRefreshTest extends TestCase
{
    use ActsAsOwner, PairsConnectors, RefreshDatabase;

    private const READ_ONLY = [JobType::GetInventory, JobType::SiteHealth];

    protected function setUp(): void
    {
        parent::setUp();
        $this->withoutMiddleware(ThrottleRequests::class); // several sites pair from the same test address
        config(['compatibility.auto_refresh.enabled' => true, 'compatibility.auto_refresh.interval_minutes' => 20]);
    }

    /** A connected, serviced website whose evidence is older than any interval. */
    private function staleSite(string $url = 'https://company.example'): Website
    {
        $website = $this->pairedWebsite($url)['website'];
        $website->jobs()->delete();
        $website->capabilitySnapshot->forceFill(['checked_at' => now()->subHours(3)])->save();
        $website->activeConnector->forceFill(['last_seen_at' => now()])->save();

        return $website->refresh();
    }

    private function refresh(): void
    {
        $this->assertSame(0, Artisan::call('compatibility:refresh'));
    }

    /** @return list<string> the job types queued for this website, sorted */
    private function types(Website $website): array
    {
        $types = $website->jobs()->pluck('type')->map(fn (JobType $type) => $type->value)->sort()->values()->all();

        return $types;
    }

    private function audits(Website $website)
    {
        return WebsiteEvent::where('website_id', $website->id)->where('event', 'compatibility.check_requested')->get();
    }

    /** Mark this site's refresh jobs as reported (the connector answered). */
    private function report(Website $website, JobStatus $status = JobStatus::Success): void
    {
        $website->jobs()->update(['status' => $status->value]);
    }

    public function test_it_is_off_by_default_and_queues_nothing(): void
    {
        $website = $this->staleSite();
        foreach ([false, null, 'true', 1, 'on'] as $value) {
            config(['compatibility.auto_refresh.enabled' => $value]);
            $this->refresh();
            $this->assertSame([], $this->types($website), var_export($value, true));
        }
        $this->assertCount(0, $this->audits($website));
    }

    public function test_it_queues_only_the_read_only_pair_with_the_system_actor_and_one_audit_row(): void
    {
        $website = $this->staleSite();

        $this->refresh();

        $this->assertSame(['GET_INVENTORY', 'SITE_HEALTH'], $this->types($website));
        $this->assertSame([RefreshCompatibilityEvidence::REQUESTED_BY], $website->jobs()->distinct()->pluck('requested_by')->all());
        $this->assertSame([JobStatus::Queued], $website->jobs()->get()->pluck('status')->unique()->values()->all());
        $audit = $this->audits($website)->sole();
        $this->assertSame('system', $audit->actor);
        $this->assertSame(Actor::SYSTEM, $audit->actor_type);
        $this->assertNull($audit->actor_user_id);
        $this->assertSame(['source' => 'auto_refresh'], $audit->data);
        // Nothing else: no backup, update, scan or any other job type anywhere.
        $this->assertSame(0, WebsiteJob::whereNotIn('type', array_map(fn (JobType $type) => $type->value, self::READ_ONLY))->count());
    }

    public function test_no_second_refresh_while_one_is_on_its_way_and_at_most_once_per_interval(): void
    {
        $website = $this->staleSite();
        $this->refresh();
        $this->assertCount(2, $website->jobs()->get());

        // Queued, then delivered: never a second pair.
        $this->refresh();
        $website->jobs()->update(['status' => JobStatus::Delivered->value]);
        $this->refresh();
        $this->assertCount(2, $website->jobs()->get());

        // Reported but the evidence did not change (still old): the interval still holds.
        $this->report($website);
        $this->travel(19)->minutes();
        $website->activeConnector->forceFill(['last_seen_at' => now()])->save();
        $this->refresh();
        $this->assertCount(2, $website->jobs()->get());

        // After the interval plus the largest jitter (a fifth of it) the next refresh is queued.
        $this->travel(6)->minutes();
        $website->activeConnector->forceFill(['last_seen_at' => now()])->save();
        $this->refresh();
        $this->assertCount(4, $website->jobs()->get());
        $this->assertCount(2, $this->audits($website), 'one audit row per queued refresh');
    }

    public function test_fresh_evidence_from_anyone_is_not_refreshed(): void
    {
        $website = $this->staleSite();
        $this->refreshCapabilityEvidence($website); // checked now, e.g. after a customer or operator check
        $website->jobs()->delete();

        $this->refresh();

        $this->assertSame([], $this->types($website));
        $this->assertCount(0, $this->audits($website));
    }

    public function test_offline_revoked_unserviced_and_synthetic_sites_get_nothing(): void
    {
        $offline = $this->staleSite('https://offline.example');
        $offline->activeConnector->forceFill(['last_seen_at' => now()->subHours(2)])->save();

        $revoked = $this->staleSite('https://revoked.example');
        $revoked->activeConnector->forceFill(['status' => Connector::REVOKED, 'revoked_at' => now()])->save();

        $inactive = $this->staleSite('https://inactive.example');
        $inactive->subscription->forceFill(['status' => 'canceled'])->save();

        $customerOff = $this->staleSite('https://customer-off.example');
        $customerOff->customer->forceFill(['active' => false])->save();

        $synthetic = $this->staleSite('https://synthetic.example');
        SyntheticSiteFixture::query()->create(['purpose' => 'auto-refresh-test', 'environment' => 'testing', 'customer_id' => $synthetic->customer_id,
            'website_id' => $synthetic->id, 'enabled' => true, 'backup_restore_entitled' => false]);

        $eligible = $this->staleSite('https://eligible.example');

        $this->refresh();

        foreach ([$offline, $revoked, $inactive, $customerOff, $synthetic] as $website) {
            $this->assertSame([], $this->types($website), $website->url);
            $this->assertCount(0, $this->audits($website), $website->url);
        }
        $this->assertSame(['GET_INVENTORY', 'SITE_HEALTH'], $this->types($eligible), 'only the eligible tenant is refreshed');
    }

    public function test_probono_sites_are_refreshed_like_any_serviced_site(): void
    {
        $website = $this->staleSite();
        $previous = $website->subscription_id;
        $plan = app(InternalPlans::class)->assign($website->customer, InternalPlan::Probono, ProductType::WordPress, null, null, null, $this->owner());
        $website->update(['subscription_id' => $plan->id]);
        Subscription::whereKey($previous)->delete();

        $this->refresh();

        $this->assertSame(['GET_INVENTORY', 'SITE_HEALTH'], $this->types($website->refresh()));
    }

    public function test_platform_recovery_mode_queues_nothing(): void
    {
        $website = $this->staleSite();
        config(['platform.recovery_mode' => true]);

        $this->refresh();

        $this->assertSame([], $this->types($website));
    }

    public function test_refreshes_that_did_not_complete_back_off(): void
    {
        $website = $this->staleSite();
        $this->refresh();
        $this->report($website, JobStatus::Expired);

        // One expired refresh: twice the interval (plus jitter) before the next.
        $this->travel(25)->minutes();
        $website->activeConnector->forceFill(['last_seen_at' => now()])->save();
        $this->refresh();
        $this->assertCount(2, $website->jobs()->get());

        $this->travel(24)->minutes();
        $website->activeConnector->forceFill(['last_seen_at' => now()])->save();
        $this->refresh();
        $this->assertCount(4, $website->jobs()->get());
    }

    public function test_the_interval_and_switch_are_read_strictly(): void
    {
        foreach (['true' => true, '1' => true, 'on' => true, 'yes' => true, 'false' => false, '' => false, 'ture' => false, 'enabled' => false] as $raw => $expected) {
            $this->assertSame($expected, $this->loadConfig(['COMPATIBILITY_AUTO_REFRESH_ENABLED' => $raw])['auto_refresh']['enabled'], 'switch '.$raw);
        }
        $this->assertFalse($this->loadConfig([])['auto_refresh']['enabled'], 'unset is off');
        foreach (['20' => 20, '5' => 5, '120' => 120, '3' => 5, '0' => 5, '500' => 120, '45' => 45, 'abc' => 20, '' => 20, '-10' => 20, '12.5' => 20, ' 30' => 20] as $raw => $expected) {
            $this->assertSame($expected, $this->loadConfig(['COMPATIBILITY_AUTO_REFRESH_INTERVAL_MINUTES' => (string) $raw])['auto_refresh']['interval_minutes'], 'interval '.var_export($raw, true));
        }
        $this->assertSame(20, $this->loadConfig([])['auto_refresh']['interval_minutes']);
    }

    public function test_the_schedule_runs_it_only_while_switched_on_and_staging_classifies_it_as_connector_work(): void
    {
        $event = collect(app(Schedule::class)->events())->first(fn ($event) => StagingSchedulePolicy::taskKey($event) === 'compatibility:refresh');
        $this->assertNotNull($event);
        $this->assertSame('*/5 * * * *', $event->expression);
        $this->assertTrue($event->filtersPass($this->app));
        config(['compatibility.auto_refresh.enabled' => false]);
        $this->assertFalse($event->filtersPass($this->app));
        $this->assertSame(StagingSchedulePolicy::CONNECTOR, StagingSchedulePolicy::TASKS['compatibility:refresh']);
    }

    /** @param array<string, string> $values */
    private function loadConfig(array $values): array
    {
        $names = ['COMPATIBILITY_AUTO_REFRESH_ENABLED', 'COMPATIBILITY_AUTO_REFRESH_INTERVAL_MINUTES'];
        $previous = [];
        foreach ($names as $name) {
            $previous[$name] = [$_ENV[$name] ?? null, $_SERVER[$name] ?? null, getenv($name)];
            unset($_ENV[$name], $_SERVER[$name]);
            putenv($name);
            if (array_key_exists($name, $values)) {
                putenv($name.'='.$values[$name]);
                $_ENV[$name] = $_SERVER[$name] = $values[$name];
            }
        }
        try {
            return require config_path('compatibility.php');
        } finally {
            foreach ($previous as $name => [$env, $server, $put]) {
                unset($_ENV[$name], $_SERVER[$name]);
                putenv($put === false ? $name : $name.'='.$put);
                if ($env !== null) {
                    $_ENV[$name] = $env;
                }
                if ($server !== null) {
                    $_SERVER[$name] = $server;
                }
            }
        }
    }
}
