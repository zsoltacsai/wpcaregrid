<?php

namespace Tests\Feature\Connector;

use App\Connector\HealthIngest;
use App\Connector\JobQueue;
use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Support\DisplayDateTime;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Carbon;
use Tests\Concerns\PairsConnectors;
use Tests\TestCase;

final class CompatibilityHealthRefreshTest extends TestCase
{
    use PairsConnectors, RefreshDatabase;

    public function test_customer_refresh_adds_health_even_when_inventory_is_pending_and_deduplicates_running_work(): void
    {
        $site = $this->pairedWebsite();
        $website = $site['website'];
        $website->jobs()->where('type', JobType::SiteHealth)->delete();
        // Missing mutating-operation evidence must not block either read-only job.
        $website->capabilitySnapshot()->delete();
        $url = route('account.websites.compatibility-check', $website);
        $this->actingAs($website->customer->user)->post($url)->assertRedirect();
        $this->assertSame(1, $website->jobs()->where('type', JobType::SiteHealth)->count());
        $this->assertSame(1, $website->jobs()->where('type', JobType::GetInventory)->count());
        $this->post($url)->assertSessionHas('status', __('compatibility.check_pending'));
        $health = $website->jobs()->where('type', JobType::SiteHealth)->firstOrFail();
        $health->update(['status' => JobStatus::Delivered, 'started_at' => now()]);
        $this->post($url)->assertSessionHas('status', __('compatibility.check_pending'));
        $this->assertSame(1, $website->jobs()->where('type', JobType::SiteHealth)->count());
        $health->update(['status' => JobStatus::Success]);
        $this->post($url)->assertRedirect();
        $this->assertSame(2, $website->jobs()->where('type', JobType::SiteHealth)->count());
        $this->assertNotNull(app(JobQueue::class)->deliver($website->activeConnector)->firstWhere('type', JobType::SiteHealth));
    }

    public function test_cross_tenant_refresh_is_denied_without_jobs_and_other_tenant_pending_work_does_not_deduplicate(): void
    {
        $website = $this->pairedWebsite()['website'];
        $other = $this->pairedWebsite('https://other.example')['website'];
        $website->jobs()->delete();
        $this->actingAs($other->customer->user)->post(route('account.websites.compatibility-check', $website))->assertForbidden();
        $this->assertSame(0, $website->jobs()->count());
        $this->actingAs($website->customer->user)->post(route('account.websites.compatibility-check', $website))->assertRedirect();
        $this->assertSame(2, $website->jobs()->count());
        $this->assertSame(3, $other->jobs()->count());
    }

    public function test_inactive_service_cannot_queue_either_refresh_job(): void
    {
        $website = $this->pairedWebsite()['website'];
        $website->jobs()->delete();
        $website->subscription->update(['status' => 'canceled']);
        $this->actingAs($website->customer->user)->post(route('account.websites.compatibility-check', $website))
            ->assertSessionHas('compatibility_error');
        $this->assertSame(0, $website->jobs()->count());
    }

    public function test_itemless_heartbeat_and_inventory_result_retain_items_with_their_original_time(): void
    {
        $this->travelTo(now()->startOfSecond());
        $site = $this->pairedWebsite();
        $website = $site['website'];
        $measured = now()->subMinutes(20)->toIso8601String();
        $jobs = app(JobQueue::class)->deliver($website->activeConnector);
        $healthJob = $jobs->firstWhere('type', JobType::SiteHealth);
        $this->withHeaders($this->connectorHeaders($site))->postJson(route('api.v1.connector.jobs.result', $healthJob->uuid), [
            'status' => 'success', 'result_code' => 'HEALTH_CHECKED', 'data' => ['health' => [
                'status' => 'attention', 'checked_at' => $measured, 'findings' => [
                    ['id' => 'site_health.page_cache', 'status' => 'warning', 'label' => 'Missing page cache'],
                ],
            ]],
        ])->assertStatus(202);
        $this->assertTrue($website->refresh()->health_checked_at->equalTo($measured));
        $this->withHeaders($this->connectorHeaders($site))->postJson(route('api.v1.connector.heartbeat'), $this->heartbeatPayload())
            ->assertOk();
        $inventory = $jobs->firstWhere('type', JobType::GetInventory);
        $reportTime = now()->subMinutes(2)->toIso8601String();
        $this->withHeaders($this->connectorHeaders($site))->postJson(route('api.v1.connector.jobs.result', $inventory->uuid), [
            'status' => 'success', 'result_code' => 'INVENTORY_COLLECTED', 'data' => [
                'inventory' => $this->inventoryPayload(),
                'health' => ['status' => 'healthy', 'checked_at' => $reportTime, 'findings' => [['id' => 'site_health', 'status' => 'pass', 'label' => 'Aggregate']]],
            ],
        ])->assertStatus(202);
        $website->refresh();
        $item = collect($website->health_findings)->firstWhere('id', 'site_health.page_cache');
        $this->assertSame($measured, $item['checked_at']);
        $this->assertTrue($website->health_checked_at->equalTo($reportTime));
        foreach (['en', 'hu'] as $locale) {
            $website->customer->user->forceFill(['locale' => $locale])->save();
            $this->actingAs($website->customer->user)->get(route('account.websites.show', $website))
                ->assertOk()->assertSee(__('connector.account.health_item_as_of', ['time' => app(DisplayDateTime::class)->format(Carbon::parse($measured))], $locale));
        }
        // A subsequent item-bearing report replaces the whole item set, removing resolved entries.
        app(HealthIngest::class)->store($website, ['status' => 'healthy', 'findings' => [
            ['id' => 'site_health.rest_api', 'status' => 'pass', 'label' => 'REST API'],
        ]]);
        $this->assertCount(1, $website->refresh()->health_findings);
        $this->assertSame('site_health.rest_api', $website->health_findings[0]['id']);
    }

    public function test_legacy_items_keep_unknown_measurement_time_instead_of_using_new_report_time(): void
    {
        $website = $this->pairedWebsite()['website'];
        $website->update(['health_findings' => [['id' => 'site_health.page_cache', 'status' => 'warning']], 'health_checked_at' => now()->subDay()]);
        app(HealthIngest::class)->store($website, ['status' => 'healthy', 'findings' => []]);
        $this->assertNull($website->refresh()->health_findings[0]['checked_at']);
        $this->actingAs($website->customer->user)->get(route('account.websites.show', $website))
            ->assertOk()->assertSee(__('connector.account.health_item_time_unknown'));
    }
}
