<?php

namespace Tests\Feature\Connector;

use App\Connector\HealthIngest;
use App\Connector\HealthStatus;
use App\Jobs\Monitoring\RunWebsiteProbe;
use App\Models\MonitoringResult;
use App\Monitoring\MonitoringEngine;
use App\Monitoring\MonitoringSeverity;
use App\Security\SecurityPosture;
use App\SiteHealth\SiteHealth;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\Concerns\PairsConnectors;
use Tests\TestCase;

final class SiteHealthItemsTest extends TestCase
{
    use PairsConnectors, RefreshDatabase;

    public function test_item_findings_survive_ingest_and_render_escaped_for_both_customer_languages(): void
    {
        $site = $this->pairedWebsite();
        $website = $site['website'];
        $findings = [
            ['id' => 'site_health.page_cache', 'status' => 'warning', 'label' => '<b>Page cache is missing</b>', 'message' => 'Performance: critical'],
            ['id' => 'site_health.autoloaded_options', 'status' => 'warning', 'label' => 'Autoloaded options could affect performance', 'message' => 'Performance: critical'],
        ];
        app(HealthIngest::class)->store($website, ['status' => 'attention', 'findings' => $findings]);
        // MySQL JSON columns normalise object key order, so compare by content.
        $this->assertEquals($findings, array_map(function ($finding) {
            unset($finding['checked_at']);

            return $finding;
        }, $website->refresh()->health_findings));
        foreach (['en', 'hu'] as $locale) {
            $website->customer->user->forceFill(['locale' => $locale])->save();
            $this->actingAs($website->customer->user)->get(route('account.websites.show', $website))
                ->assertOk()->assertSee('&lt;b&gt;Page cache is missing&lt;/b&gt;', false)
                ->assertDontSee('<b>Page cache is missing</b>', false)
                ->assertSee('Performance: critical')
                ->assertSee(__('connector.account.health_items_note', [], $locale));
        }
        $other = $this->pairedWebsite();
        $this->actingAs($other['website']->customer->user)->get(route('account.websites.show', $website))->assertForbidden();
    }

    public function test_performance_item_report_creates_warning_wordpress_observation_and_never_critical(): void
    {
        $website = $this->pairedWebsite()['website'];
        app(HealthIngest::class)->store($website, ['status' => 'attention', 'findings' => [
            ['id' => 'site_health.page_cache', 'status' => 'warning', 'label' => 'Page cache is missing', 'message' => 'Performance: critical'],
        ]]);
        (new \ReflectionMethod(RunWebsiteProbe::class, 'recordSourceHealth'))->invoke(
            new RunWebsiteProbe($website->id), $website, app(MonitoringEngine::class), app(SiteHealth::class), app(SecurityPosture::class),
        );
        $result = MonitoringResult::where('check_id', 'wordpress.health')->firstOrFail();
        $this->assertSame(HealthStatus::Attention, $result->state);
        $this->assertSame(MonitoringSeverity::Warning, $result->severity);
        $this->assertSame(1, $result->evidence['finding_count']);
    }
}
