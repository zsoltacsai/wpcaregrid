<?php

namespace Tests\Feature\Connector;

use App\Connector\HealthIngest;
use App\Connector\HealthStatus;
use App\Jobs\Monitoring\RunWebsiteProbe;
use App\Models\MonitoringIncident;
use App\Models\MonitoringResult;
use App\Models\Website;
use App\Monitoring\MonitoringEngine;
use App\Monitoring\MonitoringReason;
use App\Security\SecurityPosture;
use App\SiteHealth\SiteHealth;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Carbon;
use Illuminate\Validation\ValidationException;
use Tests\Concerns\PairsConnectors;
use Tests\TestCase;

final class HealthReportBoundsTest extends TestCase
{
    use PairsConnectors, RefreshDatabase;

    public function test_future_report_uses_receipt_time_and_becomes_unknown_after_one_hour(): void
    {
        $this->travelTo(now()->startOfSecond());
        $receipt = now()->copy();
        $site = $this->pairedWebsite();
        $website = $site['website'];
        // Deliberately outside MySQL TIMESTAMP range: ingestion must normalize before any write.
        $this->withHeaders($this->connectorHeaders($site))->postJson(route('api.v1.connector.heartbeat'), $this->heartbeatPayload([
            'health' => ['status' => 'healthy', 'checked_at' => '2099-01-01T00:00:00Z', 'findings' => [
                ['id' => 'site_health.rest_api', 'status' => 'pass'],
            ]],
        ]))->assertOk();
        $website->refresh();
        $this->assertTrue($website->health_checked_at->equalTo($receipt));
        $this->assertSame($receipt->toIso8601String(), $website->health_findings[0]['checked_at']);
        $this->assertSame(HealthStatus::Healthy, $this->observe($website)->state);
        $this->travel(61)->minutes();
        $result = $this->observe($website->fresh());
        $this->assertSame(HealthStatus::Unknown, $result->state);
        $this->assertSame(MonitoringReason::MONITORING_SOURCE_UNVERIFIED, $result->reason_code);
        $this->assertTrue($result->source_at->equalTo($receipt));
    }

    public function test_configured_small_skew_is_accepted_and_older_reports_keep_their_actual_time(): void
    {
        $this->travelTo(now()->startOfSecond());
        config(['connector.health_max_future_skew_seconds' => 90]);
        $website = $this->pairedWebsite()['website'];
        $skewed = now()->addSeconds(90);
        app(HealthIngest::class)->store($website, $this->reportAt($skewed->toIso8601String()));
        $this->assertTrue($website->health_checked_at->equalTo($skewed));
        $this->assertSame($skewed->toIso8601String(), $website->health_findings[0]['checked_at']);
        $this->assertSame(HealthStatus::Healthy, $this->observe($website)->state);
        app(HealthIngest::class)->store($website, $this->reportAt(now()->addSeconds(91)->toIso8601String()));
        $this->assertTrue($website->health_checked_at->equalTo(now()));
        // Receipt order is retained: a delayed older report is stored honestly, never refreshed to now.
        $older = now()->subHours(2);
        app(HealthIngest::class)->store($website, $this->reportAt($older->toIso8601String()));
        $this->assertTrue($website->health_checked_at->equalTo($older));
        $this->assertSame($older->toIso8601String(), $website->health_findings[0]['checked_at']);
        $this->assertSame(HealthStatus::Unknown, $this->observe($website)->state);
    }

    public function test_monitoring_uses_the_configured_item_freshness_window(): void
    {
        $this->travelTo(Carbon::parse('2026-12-06T12:00:00Z'));
        config(['connector.health_freshness_seconds' => 600]);
        $website = $this->pairedWebsite()['website'];
        app(HealthIngest::class)->store($website, $this->reportAt(now()->subSeconds(599)->toIso8601String()));
        $this->assertSame(HealthStatus::Healthy, $this->observe($website)->state);
        $this->travel(1)->seconds();
        $this->assertSame(HealthStatus::Unknown, $this->observe($website)->state);
    }

    public function test_monitoring_ignores_legacy_future_source_and_cannot_recover_an_open_incident(): void
    {
        $this->travelTo(Carbon::parse('2026-12-06T00:00:00Z'));
        $website = $this->pairedWebsite()['website'];
        app(HealthIngest::class)->store($website, ['status' => 'critical', 'findings' => []]);
        $this->observe($website);
        $this->observe($website);
        $incident = MonitoringIncident::where('check_id', 'wordpress.health')->where('status', 'open')->firstOrFail();
        // Bypass ingestion with a date beyond skew but within MySQL's TIMESTAMP range.
        $website->update(['health_status' => HealthStatus::Healthy, 'health_checked_at' => now()->addDay()]);
        $website->refresh();
        $this->observe($website);
        $result = $this->observe($website);
        $this->assertSame(HealthStatus::Unknown, $result->state);
        $this->assertNull($result->source_at);
        $this->assertSame(0, $result->consecutive_successes);
        $this->assertSame('open', $incident->refresh()->status);
    }

    public function test_full_inbound_report_and_prior_item_set_fit_the_explicit_persisted_bound(): void
    {
        $website = $this->pairedWebsite()['website'];
        app(HealthIngest::class)->store($website, ['status' => 'attention', 'findings' => $this->findings('site_health.', 50, 'warning')]);
        app(HealthIngest::class)->store($website, ['status' => 'healthy', 'findings' => $this->findings('ordinary.', 50, 'pass')]);
        $this->assertCount(HealthIngest::MAX_PERSISTED_FINDINGS, $website->health_findings);
        $this->assertCount(50, array_filter($website->health_findings, fn ($finding) => $finding['status'] === 'warning'));
        app(HealthIngest::class)->store($website, ['status' => 'healthy', 'findings' => $this->findings('next.', 50, 'unknown')]);
        $this->assertCount(100, $website->health_findings);
        $this->assertCount(50, array_filter($website->health_findings, fn ($finding) => $finding['status'] === 'warning'));
        $this->assertNotContains('ordinary.0', array_column($website->health_findings, 'id'));
        // The inbound contract stays at 50, independently of the merged storage bound.
        $this->expectException(ValidationException::class);
        app(HealthIngest::class)->store($website, ['status' => 'healthy', 'findings' => $this->findings('inbound.', 51, 'pass')]);
    }

    public function test_oversized_legacy_merges_keep_actionable_entries_before_pass_or_unknown(): void
    {
        $website = $this->pairedWebsite()['website'];
        foreach ([['warning', 'pass'], ['fail', 'unknown'], ['pass', 'warning'], ['unknown', 'fail']] as [$oldStatus, $newStatus]) {
            $website->update(['health_findings' => $this->findings('site_health.', 100, $oldStatus)]);
            app(HealthIngest::class)->store($website, ['status' => 'attention', 'findings' => $this->findings('ordinary.', 50, $newStatus)]);
            $this->assertCount(100, $website->health_findings);
            $counts = array_count_values(array_column($website->health_findings, 'status'));
            $actionable = in_array($oldStatus, ['warning', 'fail'], true) ? $oldStatus : $newStatus;
            $this->assertSame(in_array($oldStatus, ['warning', 'fail'], true) ? 100 : 50, $counts[$actionable]);
        }
    }

    private function reportAt(string $time): array
    {
        return ['status' => 'healthy', 'checked_at' => $time, 'findings' => [['id' => 'site_health.rest_api', 'status' => 'pass']]];
    }

    private function findings(string $prefix, int $count, string $status): array
    {
        return array_map(fn ($i) => ['id' => $prefix.$i, 'status' => $status], range(0, $count - 1));
    }

    private function observe(Website $website): MonitoringResult
    {
        (new \ReflectionMethod(RunWebsiteProbe::class, 'recordSourceHealth'))->invoke(
            new RunWebsiteProbe($website->id), $website, app(MonitoringEngine::class), app(SiteHealth::class), app(SecurityPosture::class),
        );

        return MonitoringResult::where('check_id', 'wordpress.health')->where('subject_id', $website->uuid)->firstOrFail();
    }
}
