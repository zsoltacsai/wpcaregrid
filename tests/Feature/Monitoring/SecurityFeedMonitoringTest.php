<?php

namespace Tests\Feature\Monitoring;

use App\Mail\MonitoringIncidentMail;
use App\Models\MonitoringAlertDelivery;
use App\Models\MonitoringIncident;
use App\Models\MonitoringResult;
use App\Models\User;
use App\Monitoring\MonitoringReason;
use App\Security\Vulnerabilities\NoVulnerabilitySource;
use App\Security\Vulnerabilities\VulnerabilitySource;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Queue;
use Tests\Concerns\ActsAsOwner;
use Tests\TestCase;

final class SecurityFeedMonitoringTest extends TestCase
{
    use ActsAsOwner, RefreshDatabase;

    private function bindSource(string $name, bool $available, string $reason = 'VULNERABILITY_FEED_STALE'): void
    {
        $this->app->instance(VulnerabilitySource::class, new class($name, $available, $reason) implements VulnerabilitySource
        {
            public function __construct(private string $n, private bool $a, private string $r) {}

            public function name(): string
            {
                return $this->n;
            }

            public function available(): bool
            {
                return $this->a;
            }

            public function unavailableReason(): string
            {
                return $this->r;
            }

            public function affecting(string $type, string $slug, string $version): array
            {
                return [];
            }
        });
    }

    private function feedResult(): MonitoringResult
    {
        return MonitoringResult::query()->where('check_id', 'platform.security-feed')->firstOrFail();
    }

    public function test_no_source_is_reported_as_not_configured_and_never_healthy(): void
    {
        Queue::fake();
        $this->app->instance(VulnerabilitySource::class, new NoVulnerabilitySource);

        $this->artisan('monitoring:run')->assertSuccessful();

        $result = $this->feedResult();
        $this->assertSame('attention', $result->state->value);
        $this->assertSame(MonitoringReason::SECURITY_FEED_NOT_CONFIGURED, $result->reason_code);
        $this->assertFalse($result->evidence['configured']);
        $this->assertSame('none', $result->evidence['source']);
        $this->assertArrayNotHasKey('error_category', $result->evidence);
        $this->assertSame('Vulnerability scanner not configured', MonitoringReason::label($result->reason_code));
        app()->setLocale('hu');
        $this->assertSame('Sérülékenységvizsgáló nincs beállítva', MonitoringReason::label($result->reason_code));
    }

    public function test_configured_source_with_old_index_is_stale_with_reason_in_evidence(): void
    {
        Queue::fake();
        $this->bindSource('wordfence', false, 'VULNERABILITY_FEED_STALE');

        $this->artisan('monitoring:run')->assertSuccessful();

        $result = $this->feedResult();
        $this->assertSame('attention', $result->state->value);
        $this->assertSame(MonitoringReason::SECURITY_FEED_STALE, $result->reason_code);
        $this->assertTrue($result->evidence['configured']);
        $this->assertSame('wordfence', $result->evidence['source']);
        $this->assertSame('VULNERABILITY_FEED_STALE', $result->evidence['error_category']);
        $this->assertSame('Vulnerability feed is stale or unavailable', MonitoringReason::label($result->reason_code));
    }

    public function test_configured_source_with_fresh_index_is_healthy(): void
    {
        Queue::fake();
        $this->bindSource('wordfence', true);

        $this->artisan('monitoring:run')->assertSuccessful();

        $this->assertSame('healthy', $this->feedResult()->state->value);
        $this->assertSame(MonitoringReason::MONITORING_OK, $this->feedResult()->reason_code);
    }

    public function test_not_configured_keeps_one_incident_and_changes_reason_when_source_is_configured_later(): void
    {
        Queue::fake();
        $this->app->instance(VulnerabilitySource::class, new NoVulnerabilitySource);
        $this->artisan('monitoring:run')->assertSuccessful();
        $this->artisan('monitoring:run')->assertSuccessful();

        $incident = MonitoringIncident::query()->where('check_id', 'platform.security-feed')->firstOrFail();
        $this->assertSame(1, MonitoringIncident::query()->where('check_id', 'platform.security-feed')->count());
        $this->assertSame(MonitoringReason::SECURITY_FEED_NOT_CONFIGURED, $incident->reason_code);

        $this->bindSource('wordfence', false);
        $this->artisan('monitoring:run')->assertSuccessful();
        $this->assertSame(1, MonitoringIncident::query()->where('check_id', 'platform.security-feed')->count());
        $this->assertSame(MonitoringReason::SECURITY_FEED_STALE, $incident->refresh()->reason_code);

        $this->bindSource('wordfence', true);
        $this->artisan('monitoring:run')->assertSuccessful();
        $this->assertSame('resolved', $incident->refresh()->status);
    }

    public function test_owner_page_and_mail_show_the_not_configured_text(): void
    {
        Queue::fake();
        $this->asOwner();
        User::query()->update(['email_verified_at' => now()]);
        $this->app->instance(VulnerabilitySource::class, new NoVulnerabilitySource);
        $this->artisan('monitoring:run')->assertSuccessful();

        $incident = MonitoringIncident::query()->where('check_id', 'platform.security-feed')->firstOrFail();

        $this->get(route('owner.monitoring.index'))->assertOk()
            ->assertSee('Vulnerability scanner not configured')
            ->assertDontSee('Vulnerability feed is stale');

        $html = (new MonitoringIncidentMail(MonitoringAlertDelivery::query()->where('incident_id', $incident->id)->where('channel', 'email')->firstOrFail()))->render();
        $this->assertStringContainsString('Vulnerability scanner not configured', $html);
        $this->assertStringNotContainsString('feed is stale', $html);
    }
}
