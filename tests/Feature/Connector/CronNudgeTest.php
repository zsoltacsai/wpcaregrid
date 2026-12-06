<?php

namespace Tests\Feature\Connector;

use App\Connector\HealthIngest;
use App\Connector\JobQueue;
use App\Connector\JobType;
use App\Jobs\NudgeWebsiteCron;
use App\Monitoring\PublicAddressLookup;
use GuzzleHttp\Exception\ConnectException;
use GuzzleHttp\Psr7\Request;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Queue;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\Concerns\PairsConnectors;
use Tests\TestCase;

class CronNudgeTest extends TestCase
{
    use PairsConnectors, RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();
        config(['connector.cron_nudge_enabled' => false]);
        Http::preventStrayRequests();
        $this->withoutVite();
    }

    private function site(string $url = 'https://company.example')
    {
        $site = $this->pairedWebsite($url)['website'];
        config(['connector.cron_nudge_enabled' => true]);

        return $site;
    }

    private function lookup(array $addresses = ['93.184.216.34']): PublicAddressLookup
    {
        return new class($addresses) implements PublicAddressLookup
        {
            public function __construct(private array $values) {}

            public function addresses(string $host): array
            {
                return $this->values;
            }
        };
    }

    public function test_queueing_dispatches_only_one_pending_nudge_per_site_after_commit(): void
    {
        $site = $this->site();
        Queue::fake();
        DB::beginTransaction();
        app(JobQueue::class)->queue($site, JobType::GetInventory);
        app(JobQueue::class)->queue($site, JobType::SiteHealth);
        Queue::assertNothingPushed();
        DB::commit();
        Queue::assertPushed(NudgeWebsiteCron::class, 1);
        Queue::assertPushed(NudgeWebsiteCron::class, fn ($job) => $job->websiteId === $site->id && $job->connection === 'database');
        Http::assertNothingSent();
    }

    #[DataProvider('refreshStates')]
    public function test_compatibility_refresh_health_work_shares_one_after_commit_nudge(bool $inventoryPending): void
    {
        $site = $this->site();
        $site->jobs()->delete();
        Queue::fake();
        Http::fake(['*' => Http::response('', 200)]);
        DB::beginTransaction();
        if ($inventoryPending) {
            app(JobQueue::class)->queue($site, JobType::GetInventory);
        }
        $this->assertTrue(app(JobQueue::class)->refreshCompatibility($site, 'test'));
        $this->assertFalse(app(JobQueue::class)->refreshCompatibility($site, 'test'));
        Queue::assertNothingPushed();
        DB::commit();
        $this->assertSame(1, $site->jobs()->where('type', JobType::SiteHealth)->count());
        $this->assertSame(1, $site->jobs()->where('type', JobType::GetInventory)->count());
        Queue::assertPushed(NudgeWebsiteCron::class, 1);
        $nudge = new NudgeWebsiteCron($site->id);
        $nudge->handle($this->lookup());
        $nudge->handle($this->lookup());
        Http::assertSentCount(1);
    }

    public static function refreshStates(): array
    {
        return ['both missing' => [false], 'inventory already pending' => [true]];
    }

    public function test_stalled_work_note_coexists_with_refresh_feedback_and_historical_health_in_both_languages(): void
    {
        $site = $this->site();
        $site->jobs()->update(['created_at' => now()->subMinutes(11)]);
        app(HealthIngest::class)->store($site, [
            'status' => 'attention', 'checked_at' => now()->subHours(2)->toIso8601String(),
            'findings' => [['id' => 'site_health.cache', 'status' => 'warning', 'label' => 'Historical cache item']],
        ]);
        app(HealthIngest::class)->store($site, [
            'status' => 'healthy', 'checked_at' => now()->toIso8601String(), 'findings' => [],
        ]);
        foreach (['en', 'hu'] as $locale) {
            $site->customer->user->forceFill(['locale' => $locale])->save();
            $this->actingAs($site->customer->user->fresh());
            $this->post(route('account.websites.compatibility-check', $site))
                ->assertSessionHas('status', __('compatibility.check_pending', [], $locale));
            $this->get(route('account.websites.show', $site))->assertOk()
                ->assertSee(__('compatibility.check_pending', [], $locale))
                ->assertSee(__('connector.delivery_delayed', [], $locale))
                ->assertSee(__('connector.account.health_item_stale', [], $locale))
                ->assertSee(__('connector.account.health_items_note', [], $locale))
                ->assertSee('Historical cache item');
        }
    }

    public function test_rollback_and_disabled_flag_do_not_dispatch(): void
    {
        $site = $this->site();
        Queue::fake();
        DB::beginTransaction();
        app(JobQueue::class)->queue($site, JobType::GetInventory);
        DB::rollBack();
        config(['connector.cron_nudge_enabled' => false]);
        app(JobQueue::class)->queue($site, JobType::SiteHealth);
        Queue::assertNothingPushed();
    }

    public function test_dispatch_failure_preserves_created_job(): void
    {
        $site = $this->site();
        Cache::shouldReceive('lock')->andThrow(new \RuntimeException('cache unavailable'));
        Log::spy();
        $job = app(JobQueue::class)->queue($site, JobType::GetInventory);
        $this->assertDatabaseHas('website_jobs', ['id' => $job->id, 'status' => 'queued']);
        Log::shouldHaveReceived('notice')->with('Connector cron nudge dispatch failed.', ['website_id' => $site->id]);
    }

    public function test_https_request_uses_fixed_path_no_secrets_and_pinned_transport(): void
    {
        $site = $this->site();
        $site->update(['url' => 'https://company.example/wordpress?secret=hidden#fragment']);
        $options = [];
        Http::fake(function ($request, $requestOptions) use (&$options) {
            $options = $requestOptions;

            return Http::response('', 200);
        });
        (new NudgeWebsiteCron($site->id))->handle($this->lookup());
        Http::assertSent(function ($request) use (&$options) {
            $this->assertFalse($options['allow_redirects']);
            $this->assertSame('', $options['proxy']);
            $this->assertSame(['company.example:443:93.184.216.34'], $options['curl'][CURLOPT_RESOLVE]);
            $this->assertSame(3, $options['timeout']);
            $this->assertSame(2, $options['connect_timeout']);
            $this->assertFalse($request->hasHeader('Authorization'));
            $this->assertSame('GET', $request->method());
            $this->assertSame([], $request->data() === [] ? [] : array_diff_key($request->data(), ['doing_wp_cron' => true]));
            $this->assertSame('https://company.example/wordpress/wp-cron.php?doing_wp_cron=', $request->url());
            $this->assertStringNotContainsString('secret', $request->url());

            return true;
        });
        $this->expectException(\DomainException::class);
        $options['progress'](100000, 2048);
    }

    public function test_rate_limit_is_per_site_and_failure_is_best_effort(): void
    {
        $site = $this->site();
        config(['connector.cron_nudge_enabled' => false]);
        $other = $this->site('https://other.example');
        $attempts = 0;
        Http::fake(function () use (&$attempts) {
            $attempts++;
            throw new ConnectException('do not log URL secrets', new Request('GET', 'https://company.example'));
        });
        $nudge = new NudgeWebsiteCron($site->id);
        $nudge->handle($this->lookup());
        $nudge->handle($this->lookup());
        (new NudgeWebsiteCron($other->id))->handle($this->lookup());
        $this->assertSame(2, $attempts);
        $this->travel(61)->seconds();
        $nudge->handle($this->lookup());
        $this->assertSame(3, $attempts);
        $this->assertDatabaseHas('website_jobs', ['website_id' => $site->id, 'status' => 'queued']);
    }

    public function test_redirect_is_not_followed_and_pending_nudge_rechecks_current_state(): void
    {
        $site = $this->site();
        Http::fake(['*' => Http::response('', 302, ['Location' => 'http://127.0.0.1/private'])]);
        (new NudgeWebsiteCron($site->id))->handle($this->lookup());
        Http::assertSentCount(1);
        $this->travel(61)->seconds();
        config(['connector.cron_nudge_enabled' => false]);
        (new NudgeWebsiteCron($site->id))->handle($this->lookup());
        config(['connector.cron_nudge_enabled' => true]);
        $site->jobs()->update(['status' => 'delivered']);
        (new NudgeWebsiteCron($site->id))->handle($this->lookup());
        Http::assertSentCount(1);
    }

    #[DataProvider('unsafeTargets')]
    public function test_unsafe_targets_are_refused(string $url, array $addresses): void
    {
        $site = $this->site();
        $site->update(['url' => $url]);
        Http::fake();
        (new NudgeWebsiteCron($site->id))->handle($this->lookup($addresses));
        Http::assertNothingSent();
    }

    public static function unsafeTargets(): array
    {
        $public = ['93.184.216.34'];

        return [
            ['http://company.example', $public],
            ['https://company.example:8443', $public],
            ['https://user:secret@company.example', $public],
            ['https://127.0.0.1', $public],
            ['https://company.example/../private', $public],
            ['https://company.example/%2fprivate', $public],
            ['https://company.example', []],
            ['https://company.example', ['127.0.0.1']],
            ['https://company.example', ['10.0.0.1']],
            ['https://company.example', ['169.254.169.254']],
            ['https://company.example', ['::1']],
            ['https://company.example', ['fe80::1']],
            ['https://company.example', ['::ffff:127.0.0.1']],
            ['https://company.example', ['93.184.216.34', '192.168.1.1']],
        ];
    }

    public function test_notice_is_localized_scoped_and_only_for_undelivered_old_work(): void
    {
        $site = $this->site();
        config(['connector.cron_nudge_enabled' => false]);
        $other = $this->websiteWithPlan('https://other.example');
        $site->jobs()->update(['created_at' => now()->subMinutes(11)]);
        $this->actingAs($other->customer->user)->get(route('account.websites.show', $other))
            ->assertOk()->assertDontSee(__('connector.delivery_delayed'));
        $this->get(route('account.websites.show', $site))->assertForbidden();
        $this->actingAs($site->customer->user)->get(route('account.websites.show', $site))
            ->assertOk()->assertSee(__('connector.delivery_delayed'));
        $site->customer->user->forceFill(['locale' => 'hu'])->save();
        $this->actingAs($site->customer->user->fresh());
        $this->get(route('account.websites.show', $site))->assertOk()->assertSee(__('connector.delivery_delayed', [], 'hu'));
        $site->jobs()->update(['status' => 'delivered', 'delivered_at' => now()]);
        $this->get(route('account.websites.show', $site))->assertOk()->assertDontSee(__('connector.delivery_delayed', [], 'hu'));
        $site->jobs()->update(['status' => 'queued', 'delivered_at' => null, 'created_at' => now()]);
        $this->get(route('account.websites.show', $site))->assertOk()->assertDontSee(__('connector.delivery_delayed', [], 'hu'));
    }
}
