<?php

namespace Tests\Feature\Connector;

use App\Connector\HealthIngest;
use App\Http\Middleware\SetLocale;
use App\Models\User;
use App\Models\Website;
use App\Operator\Permission;
use App\Support\DisplayDateTime;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Carbon;
use Illuminate\Testing\TestResponse;
use Tests\Concerns\PairsConnectors;
use Tests\TestCase;

final class SiteHealthItemFreshnessTest extends TestCase
{
    use PairsConnectors, RefreshDatabase;

    public function test_aged_items_retained_after_a_fresh_itemless_report_are_explicitly_stale_in_both_views_and_languages(): void
    {
        $this->travelTo(Carbon::parse('2026-12-06T12:00:00Z'));
        $website = $this->pairedWebsite()['website'];
        $measuredAt = now()->subHours(2);
        app(HealthIngest::class)->store($website, ['status' => 'attention', 'checked_at' => $measuredAt->toIso8601String(), 'findings' => [
            ['id' => 'site_health.cache', 'status' => 'warning', 'label' => 'Historical warning item'],
            ['id' => 'site_health.rest', 'status' => 'pass', 'label' => 'Historical pass item'],
            ['id' => 'site_health.security', 'status' => 'fail', 'label' => 'Historical fail item'],
            ['id' => 'site_health.unavailable', 'status' => 'unknown', 'label' => 'Historical unknown item'],
        ]]);
        app(HealthIngest::class)->store($website, ['status' => 'healthy', 'checked_at' => now()->toIso8601String(), 'findings' => []]);
        $this->assertTrue($website->health_checked_at->equalTo(now()));
        $this->assertSame(['warning', 'pass', 'fail', 'unknown'], array_column($website->health_findings, 'status'));
        $this->assertRenderedInBothViews($website, function (TestResponse $response, string $locale) use ($measuredAt) {
            $this->assertSame(4, substr_count($response->getContent(), e(__('connector.account.health_item_stale', [], $locale))));
            $response->assertSee(__('connector.account.health_item_stale', [], $locale))
                ->assertSee(__('connector.account.health_item_as_of', ['time' => app(DisplayDateTime::class)->format($measuredAt)], $locale));
            foreach (['warning', 'pass', 'fail', 'unknown'] as $status) {
                $response->assertSee('Historical '.$status.' item')->assertSee(__('connector.finding_statuses.'.$status, [], $locale));
            }
        });
    }

    public function test_fresh_item_and_unknown_time_have_no_stale_label_in_both_views_and_languages(): void
    {
        $this->travelTo(Carbon::parse('2026-12-06T12:00:00Z'));
        config(['connector.health_freshness_seconds' => 600]);
        $website = $this->pairedWebsite()['website'];
        $measuredAt = now()->subSeconds(599);
        app(HealthIngest::class)->store($website, ['status' => 'healthy', 'checked_at' => $measuredAt->toIso8601String(), 'findings' => [
            ['id' => 'site_health.rest', 'status' => 'pass', 'label' => 'Fresh item'],
        ]]);
        app(HealthIngest::class)->store($website, ['status' => 'healthy', 'checked_at' => now()->toIso8601String(), 'findings' => []]);
        $this->assertRenderedInBothViews($website, function (TestResponse $response, string $locale) use ($measuredAt) {
            $response->assertSee('Fresh item')
                ->assertSee(__('connector.account.health_item_as_of', ['time' => app(DisplayDateTime::class)->format($measuredAt)], $locale))
                ->assertDontSee(__('connector.account.health_item_stale', [], $locale));
        });
        // Missing measurement time stays explicitly unknown, without inventing an age.
        app(HealthIngest::class)->store($website, ['status' => 'unknown', 'findings' => [
            ['id' => 'site_health.rest', 'status' => 'unknown', 'label' => 'Unknown item'],
        ]]);
        $this->assertRenderedInBothViews($website, function (TestResponse $response, string $locale) {
            $response->assertSee(__('connector.account.health_item_time_unknown', [], $locale))
                ->assertSee(__('connector.finding_statuses.unknown', [], $locale))
                ->assertDontSee(__('connector.account.health_item_stale', [], $locale));
        });
    }

    public function test_configured_freshness_boundary_labels_the_item_stale(): void
    {
        $this->travelTo(Carbon::parse('2026-12-06T12:00:00Z'));
        config(['connector.health_freshness_seconds' => 600]);
        $website = $this->pairedWebsite()['website'];
        app(HealthIngest::class)->store($website, ['status' => 'healthy', 'checked_at' => now()->subSeconds(600)->toIso8601String(), 'findings' => [
            ['id' => 'site_health.rest', 'status' => 'pass'],
        ]]);
        $this->assertRenderedInBothViews($website, fn (TestResponse $response, string $locale) => $response->assertSee(__('connector.account.health_item_stale', [], $locale)));
    }

    private function assertRenderedInBothViews(Website $website, callable $assertions): void
    {
        foreach (['en', 'hu'] as $locale) {
            $website->customer->user->forceFill(['locale' => $locale])->save();
            $response = $this->actingAs($website->customer->user, 'web')->get(route('account.websites.show', $website))->assertOk();
            $assertions($response, $locale);
        }
        // Staff routes stay English in production. Disable only locale selection to
        // verify the Operator template's EN/HU rendering; auth/permission checks still run.
        $this->withoutMiddleware(SetLocale::class);
        $operator = User::factory()->operator([Permission::WebsitesView])->create();
        foreach (['en', 'hu'] as $locale) {
            app()->setLocale($locale);
            $response = $this->actingAs($operator, 'operator')->get(route('operator.websites.show', $website))->assertOk();
            $assertions($response, $locale);
        }
        // Subsequent assertions should exercise the customer locale middleware again.
        $this->withMiddleware(SetLocale::class);
        app()->setLocale('en');
    }
}
