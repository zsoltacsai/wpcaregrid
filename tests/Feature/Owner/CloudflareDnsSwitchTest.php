<?php

namespace Tests\Feature\Owner;

use App\Cloudflare\CloudflareDnsException;
use App\Cloudflare\CloudflareDnsService;
use App\Owner\SystemStatus;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Http;
use Tests\Concerns\ActsAsOwner;
use Tests\TestCase;

/**
 * CLOUDFLARE_DNS_ENABLED (default off) guards every path that calls Cloudflare, the read pages and the system status
 * probe included. While it is off nothing is sent, even with a token configured.
 */
class CloudflareDnsSwitchTest extends TestCase
{
    use ActsAsOwner, RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();
        Http::fake(fn () => Http::response(['success' => true, 'result' => ['status' => 'active'], 'result_info' => ['total_pages' => 1]]));
        config(['services.cloudflare.api_token' => 'cloudflare-token-not-used', 'cloudflare.allowed_zones' => ['wpcaregrid.com']]);
    }

    public function test_the_switch_is_off_in_the_shipped_configuration(): void
    {
        $this->assertFalse(config('cloudflare.enabled'));
        $this->assertFalse(CloudflareDnsService::enabled());
    }

    public function test_the_status_page_shows_a_neutral_notice_and_calls_nothing_when_off(): void
    {
        $this->asOwner();

        $this->get(route('owner.dns.cloudflare.index'))
            ->assertOk()
            ->assertSee('data-cloudflare-disabled', false)
            ->assertSee(__('owner.dns.disabled'))
            ->assertDontSee('cloudflare-token-not-used')
            ->assertDontSee(route('owner.dns.cloudflare.infrastructure'));

        Http::assertNothingSent();
    }

    public function test_every_other_dns_route_is_404_and_calls_nothing_when_off(): void
    {
        $this->asOwner();

        $this->get(route('owner.dns.cloudflare.zone', ['zone' => 'wpcaregrid.com']))->assertNotFound();
        $this->get(route('owner.dns.cloudflare.infrastructure'))->assertNotFound();
        foreach (['infrastructure.plan', 'infrastructure.apply', 'records.plan', 'records.apply', 'records.delete.plan', 'records.delete.apply'] as $name) {
            Cache::flush(); // the route's own rate limit runs first; reset it so each request reaches the switch
            $this->post(route('owner.dns.cloudflare.'.$name), [
                'definition_id' => 'staging_wp_test_a', 'zone' => 'wpcaregrid.com', 'preview_id' => str_repeat('a', 40), 'confirmed' => '1',
                'type' => 'A', 'name' => 'x.wpcaregrid.com', 'content' => '192.0.2.1', 'ttl' => 1, 'record_id' => str_repeat('b', 32),
            ])->assertNotFound();
        }

        Http::assertNothingSent();
    }

    public function test_the_system_status_does_not_probe_cloudflare_when_off(): void
    {
        $check = collect(app(SystemStatus::class)->checks())->firstWhere('key', 'cloudflare');

        $this->assertSame('NOT CONFIGURED', $check->level());
        $this->assertTrue($check->optional);
        $this->assertSame(__('owner.system.summaries.cloudflare_disabled'), $check->summary);
        Http::assertNothingSent();
    }

    public function test_the_api_client_itself_refuses_to_send_when_off(): void
    {
        try {
            app(CloudflareDnsService::class)->diagnose();
            $this->fail('A Cloudflare call ran with the integration switched off.');
        } catch (CloudflareDnsException $exception) {
            $this->assertSame('disabled', $exception->category);
        }

        Http::assertNothingSent();
    }

    public function test_a_non_canonical_value_is_still_off(): void
    {
        foreach (['off', 'no', 'disabled', 'false', '0', '', 'garbage'] as $value) {
            config(['cloudflare.enabled' => $value]);
            $this->assertFalse(CloudflareDnsService::enabled(), var_export($value, true));
        }
    }

    public function test_positive_control_when_on_the_status_page_contacts_cloudflare(): void
    {
        config(['cloudflare.enabled' => true]);
        $this->asOwner();

        $this->get(route('owner.dns.cloudflare.index'))->assertOk()->assertDontSee('data-cloudflare-disabled', false);
        $this->get(route('owner.dns.cloudflare.infrastructure'))->assertOk();

        Http::assertSent(fn ($request) => str_starts_with($request->url(), 'https://api.cloudflare.com/client/v4/'));
    }
}
