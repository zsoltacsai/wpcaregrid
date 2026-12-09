<?php

namespace Tests\Feature\Monitoring;

use App\Jobs\Monitoring\RunWebsiteProbe;
use App\Models\MonitoringResult;
use App\Models\SecurityScan;
use App\Models\Website;
use App\Monitoring\MonitoringEvidence;
use App\Monitoring\MonitoringReason;
use App\Security\ScanStatus;
use App\Security\ScanType;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Queue;
use Tests\TestCase;

/**
 * Regression: production logged "Monitoring evidence must be bounded scalar data." every five minutes from the first
 * completed security scan on. RunMonitoring put the ScanStatus enum object (SecurityScan casts status) into the
 * platform.security-scan evidence; MonitoringEvidence rightly refused it, which aborted the whole run before the
 * pipeline check and the website probe dispatch.
 */
final class MonitoringRunEvidenceTest extends TestCase
{
    use RefreshDatabase;

    private function scan(Website $website, ScanStatus $status, string $completedAt): SecurityScan
    {
        return SecurityScan::query()->create([
            'website_id' => $website->id,
            'type' => ScanType::Full,
            'status' => $status,
            'requested_by' => 'system:test',
            'scanner_version' => '1.0.0',
            'started_at' => now()->subHour(),
            'completed_at' => $completedAt,
        ]);
    }

    public function test_a_completed_security_scan_does_not_abort_the_run_and_is_stored_as_its_string_value(): void
    {
        Queue::fake();
        $website = Website::factory()->create();
        $this->scan($website, ScanStatus::Completed, now()->subDay()->toDateTimeString());

        $this->artisan('monitoring:run')->assertSuccessful();

        $scan = MonitoringResult::query()->where('check_id', 'platform.security-scan')->firstOrFail();
        $this->assertSame('healthy', $scan->state->value);
        $this->assertSame(MonitoringReason::MONITORING_OK, $scan->reason_code);
        $this->assertSame('completed', $scan->evidence['scan_status']);

        // The checks after security() ran too: the pipeline sample, the probe dispatch and its own observation.
        $this->assertTrue(MonitoringResult::query()->where('check_id', 'monitoring.pipeline')->exists());
        $this->assertSame(1, MonitoringResult::query()->where('check_id', 'monitoring.dispatch')->firstOrFail()->evidence['probes_queued']);
        Queue::assertPushed(RunWebsiteProbe::class, fn (RunWebsiteProbe $job) => $job->websiteId === $website->id);
    }

    public function test_an_overdue_partial_scan_is_reported_with_its_string_value(): void
    {
        Queue::fake();
        $website = Website::factory()->create();
        $this->scan($website, ScanStatus::Partial, now()->subDays(45)->toDateTimeString());

        $this->artisan('monitoring:run')->assertSuccessful();

        $scan = MonitoringResult::query()->where('check_id', 'platform.security-scan')->firstOrFail();
        $this->assertSame('attention', $scan->state->value);
        $this->assertSame(MonitoringReason::SECURITY_SCAN_OVERDUE, $scan->reason_code);
        $this->assertSame('partial', $scan->evidence['scan_status']);
    }

    public function test_no_completed_scan_keeps_null_evidence_and_unknown_state(): void
    {
        Queue::fake();

        $this->artisan('monitoring:run')->assertSuccessful();

        $scan = MonitoringResult::query()->where('check_id', 'platform.security-scan')->firstOrFail();
        $this->assertSame('unknown', $scan->state->value);
        $this->assertNull($scan->evidence['scan_status']);
    }

    public function test_the_evidence_rule_still_refuses_an_enum_object(): void
    {
        $this->expectException(\InvalidArgumentException::class);
        $this->expectExceptionMessage('Monitoring evidence must be bounded scalar data.');

        MonitoringEvidence::assertSafe(['scan_status' => ScanStatus::Completed]);
    }
}
