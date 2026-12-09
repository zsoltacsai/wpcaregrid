<?php

namespace Tests\Feature;

use App\Billing\WebhookEndpoints\RemoteWebhookEndpoint;
use App\Billing\WebhookEndpoints\StripeWebhookEndpointGateway;
use App\Checkout\StripeWebhookEvents;
use App\Checkout\StripeWebhookHandler;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Artisan;
use Illuminate\Support\Facades\Log;
use ReflectionMethod;
use Tests\Fakes\FakeWebhookEndpointGateway;
use Tests\TestCase;

class StripeWebhookEndpointCommandTest extends TestCase
{
    use RefreshDatabase;

    private const URL = 'https://app.example.test/stripe/webhook';

    private FakeWebhookEndpointGateway $gateway;

    protected function setUp(): void
    {
        parent::setUp();

        config([
            'app.url' => 'https://app.example.test',
            'services.stripe.secret' => 'sk_test_SECRETVALUE123',
            'services.stripe.webhook_secret' => 'whsec_SIGNINGVALUE456',
            'services.stripe.mode' => 'test',
            'services.stripe.allow_live_mode' => false,
        ]);
        $this->gateway = new FakeWebhookEndpointGateway;
        $this->app->bind(StripeWebhookEndpointGateway::class, fn () => $this->gateway);
    }

    private function endpoint(array $events, string $url = self::URL, bool $live = false, string $id = 'we_1'): RemoteWebhookEndpoint
    {
        return new RemoteWebhookEndpoint($id, $url, 'enabled', '2026-09-30.endive', $live, $events);
    }

    public function test_the_handler_and_the_list_agree(): void
    {
        $source = file($file = (new ReflectionMethod(StripeWebhookHandler::class, 'dispatch'))->getFileName());
        $m = new ReflectionMethod(StripeWebhookHandler::class, 'dispatch');
        $body = implode('', array_slice($source, $m->getStartLine() - 1, $m->getEndLine() - $m->getStartLine() + 1));
        preg_match_all("/'([a-z_]+(?:\.[a-z_]+)+)'/", $body, $found);

        $dispatched = array_values(array_unique($found[1]));
        sort($dispatched);
        $listed = StripeWebhookEvents::handled();
        sort($listed);

        $this->assertSame($listed, $dispatched);
        $this->assertCount(12, StripeWebhookEvents::subscribed());
        $this->assertSame([], array_intersect(StripeWebhookEvents::subscribed(), StripeWebhookEvents::optional()));
    }

    public function test_in_sync_reports_success_and_changes_nothing(): void
    {
        $this->gateway->remote = [$this->endpoint(StripeWebhookEvents::subscribed())];

        $this->artisan('stripe:webhook-endpoint')->expectsOutputToContain('In sync.')->assertSuccessful();
        $this->assertSame(0, $this->gateway->updates);
    }

    public function test_reports_missing_and_surplus_events_status_version_and_livemode(): void
    {
        $this->gateway->remote = [$this->endpoint(['checkout.session.completed', 'customer.created'])];

        $this->artisan('stripe:webhook-endpoint')
            ->expectsOutputToContain('+ charge.refunded  (missing)')
            ->expectsOutputToContain('- customer.created  (surplus)')
            ->expectsOutputToContain('status: enabled   api_version: 2026-09-30.endive   livemode: false')
            ->assertFailed();
        $this->assertSame(0, $this->gateway->updates);
    }

    public function test_a_wildcard_endpoint_is_reported_as_such_not_as_twelve_missing_events(): void
    {
        $this->gateway->remote = [$this->endpoint(['*'])];

        $this->artisan('stripe:webhook-endpoint')
            ->expectsOutputToContain('subscribes to all events (*)')
            ->doesntExpectOutputToContain('(missing)')
            ->assertFailed();
    }

    public function test_an_api_version_differing_from_the_application_is_warned_about_not_changed(): void
    {
        config(['services.stripe.api_version' => '2030-01-01.future']);
        $this->gateway->remote = [$this->endpoint(StripeWebhookEvents::subscribed())];

        $this->artisan('stripe:webhook-endpoint')->expectsOutputToContain('API version differs')->assertSuccessful();
    }

    public function test_a_url_with_a_query_never_matches(): void
    {
        $this->gateway->remote = [$this->endpoint([], self::URL.'?x=1')];

        $this->artisan('stripe:webhook-endpoint')->expectsOutputToContain('No Stripe test-mode webhook endpoint')->assertFailed();
    }

    public function test_the_optional_admin_key_is_used_and_still_mode_checked(): void
    {
        config(['services.stripe.webhook_admin_key' => 'rk_live_RESTRICTED789']);
        $this->artisan('stripe:webhook-endpoint')->expectsOutputToContain('STRIPE_MODE')->assertFailed();

        config(['services.stripe.webhook_admin_key' => 'rk_test_RESTRICTED789']);
        $this->gateway->remote = [$this->endpoint(StripeWebhookEvents::subscribed())];
        $this->artisan('stripe:webhook-endpoint')->assertSuccessful();
    }

    public function test_an_optional_handled_event_is_not_surplus(): void
    {
        $this->gateway->remote = [$this->endpoint([...StripeWebhookEvents::subscribed(), 'invoice.finalized'])];

        $this->artisan('stripe:webhook-endpoint')->assertSuccessful();
    }

    public function test_no_matching_endpoint_stops_without_creating_one(): void
    {
        $this->gateway->remote = [$this->endpoint([], 'https://other.example.test/stripe/webhook')];

        $this->artisan('stripe:webhook-endpoint', ['--apply' => true, '--force' => true])
            ->expectsOutputToContain('No Stripe test-mode webhook endpoint')->assertFailed();
        $this->assertSame(0, $this->gateway->updates);
    }

    public function test_several_matching_endpoints_stop_without_guessing(): void
    {
        $this->gateway->remote = [$this->endpoint([], self::URL.'/', id: 'we_1'), $this->endpoint([], strtoupper('HTTPS').'://App.Example.Test/stripe/webhook', id: 'we_2')];

        $this->artisan('stripe:webhook-endpoint', ['--apply' => true, '--force' => true])
            ->expectsOutputToContain('refusing to choose one')->assertFailed();
        $this->assertSame(0, $this->gateway->updates);
    }

    public function test_the_url_option_selects_a_different_endpoint(): void
    {
        $this->gateway->remote = [$this->endpoint(StripeWebhookEvents::subscribed(), 'https://tunnel.example.test/stripe/webhook')];

        $this->artisan('stripe:webhook-endpoint', ['--url' => 'https://tunnel.example.test/stripe/webhook'])->assertSuccessful();
    }

    public function test_apply_updates_events_once_and_is_idempotent(): void
    {
        $this->gateway->remote = [$this->endpoint(['checkout.session.completed', 'customer.created'])];

        $this->artisan('stripe:webhook-endpoint', ['--apply' => true, '--force' => true])
            ->expectsOutputToContain('The signing secret is unchanged.')->assertSuccessful();
        $this->assertSame(1, $this->gateway->updates);
        $this->assertEqualsCanonicalizing(StripeWebhookEvents::subscribed(), $this->gateway->remote[0]->enabledEvents);

        $this->artisan('stripe:webhook-endpoint', ['--apply' => true, '--force' => true])
            ->expectsOutputToContain('Nothing to change.')->assertSuccessful();
        $this->assertSame(1, $this->gateway->updates);
    }

    public function test_apply_keeps_an_already_subscribed_optional_event(): void
    {
        $this->gateway->remote = [$this->endpoint(['invoice.finalized', 'charge.refunded'])];

        $this->artisan('stripe:webhook-endpoint', ['--apply' => true, '--force' => true])->assertSuccessful();
        $this->assertContains('invoice.finalized', $this->gateway->remote[0]->enabledEvents);
    }

    public function test_apply_asks_for_confirmation_and_declining_changes_nothing(): void
    {
        $this->gateway->remote = [$this->endpoint(['charge.refunded'])];

        $this->artisan('stripe:webhook-endpoint', ['--apply' => true])
            ->expectsConfirmation('Apply this change to the test-mode Stripe endpoint?', 'no')->assertFailed();
        $this->assertSame(0, $this->gateway->updates);

        $this->artisan('stripe:webhook-endpoint', ['--apply' => true])
            ->expectsConfirmation('Apply this change to the test-mode Stripe endpoint?', 'yes')->assertSuccessful();
        $this->assertSame(1, $this->gateway->updates);
    }

    public function test_a_live_key_is_blocked_without_the_allow_switch_and_without_confirm_live(): void
    {
        config(['services.stripe.secret' => 'sk_live_SECRETVALUE123', 'services.stripe.mode' => 'live']);
        $this->gateway->remote = [$this->endpoint(['charge.refunded'], live: true)];

        $this->artisan('stripe:webhook-endpoint', ['--confirm-live' => true])->expectsOutputToContain('STRIPE_ALLOW_LIVE_MODE')->assertFailed();

        config(['services.stripe.allow_live_mode' => true]);
        $this->artisan('stripe:webhook-endpoint', ['--apply' => true, '--force' => true])->expectsOutputToContain('--confirm-live')->assertFailed();
        $this->assertSame(0, $this->gateway->updates);
    }

    public function test_a_live_apply_ignores_force_and_needs_an_interactive_confirmation(): void
    {
        config(['services.stripe.secret' => 'sk_live_SECRETVALUE123', 'services.stripe.mode' => 'live', 'services.stripe.allow_live_mode' => true]);
        $this->gateway->remote = [$this->endpoint(['charge.refunded'], live: true)];

        $this->artisan('stripe:webhook-endpoint', ['--apply' => true, '--force' => true, '--confirm-live' => true])
            ->expectsConfirmation('Apply this change to the live-mode Stripe endpoint?', 'no')->assertFailed();
        $this->assertSame(0, $this->gateway->updates);

        $this->artisan('stripe:webhook-endpoint', ['--apply' => true, '--confirm-live' => true])
            ->expectsConfirmation('Apply this change to the live-mode Stripe endpoint?', 'yes')->assertSuccessful();
        $this->assertSame(1, $this->gateway->updates);
    }

    public function test_a_live_key_is_refused_on_staging_and_with_a_mode_mismatch(): void
    {
        config(['services.stripe.secret' => 'sk_live_SECRETVALUE123', 'services.stripe.allow_live_mode' => true]);
        $this->artisan('stripe:webhook-endpoint', ['--confirm-live' => true])->expectsOutputToContain('STRIPE_MODE')->assertFailed();

        config(['services.stripe.mode' => 'live', 'app.url' => 'https://staging.example.test']);
        $this->artisan('stripe:webhook-endpoint', ['--confirm-live' => true])->expectsOutputToContain('staging')->assertFailed();
    }

    public function test_an_endpoint_whose_livemode_differs_from_the_key_is_refused(): void
    {
        $this->gateway->remote = [$this->endpoint(['charge.refunded'], live: true)];

        $this->artisan('stripe:webhook-endpoint', ['--apply' => true, '--force' => true])->expectsOutputToContain('livemode does not match')->assertFailed();
        $this->assertSame(0, $this->gateway->updates);
    }

    public function test_stripe_failures_become_fixed_messages(): void
    {
        $this->gateway->failWith = 'permission';

        $this->artisan('stripe:webhook-endpoint')->expectsOutputToContain('Webhook Endpoints read')->assertFailed();
    }

    public function test_a_failure_after_the_update_request_says_the_state_is_unknown(): void
    {
        $this->gateway->remote = [$this->endpoint(['charge.refunded'])];
        $this->gateway->failOnUpdateWith = 'unexpected_response';

        $this->artisan('stripe:webhook-endpoint', ['--apply' => true, '--force' => true])
            ->expectsOutputToContain('state is unknown')->assertFailed();
    }

    public function test_no_secret_reaches_the_output_or_the_log(): void
    {
        Log::spy();
        $this->gateway->remote = [$this->endpoint(['charge.refunded'])];

        Artisan::call('stripe:webhook-endpoint', ['--apply' => true, '--force' => true]);
        $this->gateway->failWith = 'authentication';
        Artisan::call('stripe:webhook-endpoint');
        $output = Artisan::output();

        foreach (['SECRETVALUE123', 'SIGNINGVALUE456', 'whsec_', 'sk_test_'] as $needle) {
            $this->assertStringNotContainsString($needle, $output);
        }
        Log::shouldNotHaveReceived('error');
        Log::shouldNotHaveReceived('warning');
    }
}
