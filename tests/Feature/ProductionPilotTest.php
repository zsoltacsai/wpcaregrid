<?php

namespace Tests\Feature;

use App\Http\Controllers\Account\ProfileController;
use App\Http\Middleware\EnsureInvitedPilotCustomer;
use App\Http\Middleware\MarketingOnlyReleaseGate;
use App\Release\ProductionPilot;
use App\Support\StrictBool;
use Illuminate\Contracts\Routing\ResponseFactory;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Mockery;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpKernel\Exception\NotFoundHttpException;
use Tests\TestCase;

class ProductionPilotTest extends TestCase
{
    protected function setUp(): void
    {
        parent::setUp();
        app(ResponseFactory::class);
        config([
            'marketing_release.profile' => 'production_owner',
            'marketing_release.enforcement_mode' => 'enforced',
            'marketing_release.production_owner_enabled' => true,
            'marketing_release.production_owner_email' => 'owner@example.com',
            'marketing_release.production_owner_db_uuid_sha256' => hash('sha256', 'production-uuid'),
            'marketing_release.production_pilot_enabled' => true,
            'marketing_release.production_pilot_emails' => ['pilot@example.com'],
            'services.stripe.secret' => 'sk_test_abc', 'services.stripe.key' => 'pk_test_abc',
            'services.stripe.allow_live_mode' => false, 'services.stripe.mode' => 'test',
            'services.stripe.webhook_secret' => 'whsec_abc',
            'app.env' => 'production', 'app.deployment_environment' => 'production',
            'app.url' => 'https://wpcaregrid.com', 'app.debug' => false,
            'database.default' => 'mysql', 'database.connections.mysql.host' => '127.0.0.1',
            'database.connections.mysql.port' => '3308', 'database.connections.mysql.database' => 'wpcg_prod_main',
            'database.connections.mysql.url' => null, 'database.connections.mysql.unix_socket' => '',
            'session.secure' => true, 'session.http_only' => true, 'session.same_site' => 'lax', 'session.driver' => 'database', 'staff_mfa.required' => true,
        ]);
    }

    private function probe(): void
    {
        $connection = Mockery::mock();
        $connection->shouldReceive('selectOne')->andReturn((object) ['server_uuid' => 'production-uuid', 'database_name' => 'wpcg_prod_main', 'server_port' => 3308]);
        DB::shouldReceive('connection')->with('mysql')->andReturn($connection);
    }

    private function gate(string $path, string $method = 'GET', array $parameters = [], array $server = []): Response
    {
        $request = Request::create('https://'.($server['HTTP_HOST'] ?? 'wpcaregrid.com').$path, $method, $parameters, server: array_merge([
            'REMOTE_ADDR' => '203.0.113.10', 'HTTP_HOST' => 'wpcaregrid.com', 'HTTPS' => 'on',
        ], $server));

        return (new MarketingOnlyReleaseGate(false))->handle($request, fn () => response('', 204));
    }

    /** Dispatch the shipped route through the enforced gate and its invitation middleware. */
    private function submitProfileForm(string $email): Response
    {
        $route = app('router')->getRoutes()->getByName('account.profile.update');
        // No session/CSRF/database setup: retain the real route, controller dispatch and invitation check.
        $action = $route->getAction();
        $action['middleware'] = [EnsureInvitedPilotCustomer::class];
        $route->setAction($action);
        Request::enableHttpMethodParameterOverride();
        $request = Request::create('https://wpcaregrid.com/account/profile', 'POST', [
            '_method' => 'PUT', 'locale' => 'hu', 'first_name' => 'Pilot', 'last_name' => 'Customer',
            'customer_type' => 'individual', 'country_code' => 'HU',
        ]);
        app()->instance('request', $request);
        $request->setUserResolver(fn () => (object) ['email' => $email]);

        return (new MarketingOnlyReleaseGate(false))->handle($request, fn ($request) => app('router')->dispatch($request));
    }

    public function test_the_browser_profile_form_reaches_the_real_update_route(): void
    {
        $this->probe();
        $controller = Mockery::mock(ProfileController::class)->makePartial();
        $controller->shouldReceive('update')->once()->withArgs(fn (Request $request, ...$dependencies) => $request->getRealMethod() === 'POST' && $request->method() === 'PUT' && $request->input('locale') === 'hu'
        )->andReturn(redirect('/account/profile'));
        app()->instance(ProfileController::class, $controller);
        $response = $this->submitProfileForm('pilot@example.com');
        $this->assertSame(302, $response->getStatusCode(), $response->getContent());
    }

    public function test_the_browser_profile_form_rejects_an_uninvited_identity(): void
    {
        $this->probe();
        $this->assertSame(404, $this->submitProfileForm('stranger@example.com')->getStatusCode());
    }

    public function test_every_other_method_override_stays_closed(): void
    {
        $this->probe();
        Request::enableHttpMethodParameterOverride();
        foreach ([['/login', 'PUT'], ['/owner/login', 'PUT'], ['/account/websites', 'DELETE'],
            ['/api/v1/connector/backups/abc/objects/files', 'PUT'], ['/account/profile/extra', 'PUT'],
            ['/account/profile', 'PATCH'], ['/account/profile', 'DELETE']] as [$path, $method]) {
            $this->assertSame(404, $this->gate($path, 'POST', ['_method' => $method])->getStatusCode());
        }
        config(['marketing_release.production_pilot_enabled' => false]);
        $this->assertSame(404, $this->gate('/account/profile', 'POST', ['_method' => 'PUT'])->getStatusCode());
    }

    public function test_the_pilot_paths_are_open_with_their_exact_methods(): void
    {
        $this->probe();
        foreach ([
            ['/login', 'GET'], ['/login', 'POST'], ['/logout', 'POST'], ['/checkout?product=wordpress&plan=basic&interval=monthly', 'GET'], ['/checkout/success', 'GET'],
            ['/checkout/promotion-preview', 'POST'], ['/account', 'GET'], ['/account/privacy', 'GET'], ['/account/privacy', 'HEAD'], ['/account/legal-documents', 'GET'], ['/account/websites', 'POST'], ['/account/websites/assign', 'POST'], ['/account/websites/abc-1/admin-access/full-admin', 'GET'], ['/account/websites/abc-1/admin-access/full-admin', 'POST'], ['/account/profile', 'PUT'], ['/account/websites/abc-1/pairing-code', 'POST'], ['/account/subscription', 'GET'],
            ['/stripe/webhook', 'POST'], ['/api/v1/connector/pair', 'POST'], ['/api/v1/connector/heartbeat', 'POST'],
            ['/api/v1/connector/jobs', 'GET'], ['/api/v1/connector/jobs/'.'0a1b2c3d-0000-4000-8000-000000000001'.'/result', 'POST'],
            ['/api/v1/connector/release', 'GET'], ['/api/v1/connector/release/0a1b2c3d-0000-4000-8000-000000000001/0a1b2c3d-0000-4000-8000-000000000002?expires=9999999999&signature=synthetic', 'GET'],
            ['/api/v1/connector/backups/abc/objects/files.tar.gz', 'PUT'], ['/api/v1/connector/backups/abc/finalize', 'POST'],
        ] as [$path, $method]) {
            $this->assertSame(204, $this->gate($path, $method)->getStatusCode(), $method.' '.$path);
        }
    }

    public function test_the_helper_acceptance_probes_other_than_login_and_account_stay_closed(): void
    {
        $this->probe();
        foreach (['/register', '/checkout', '/api', '/api/v1/connector/pair', '/stripe/webhook', '/operator', '/staff/activate/synthetic-token'] as $path) {
            $this->assertSame(404, $this->gate($path)->getStatusCode(), 'GET '.$path);
        }
    }

    public function test_wrong_methods_and_unlisted_paths_stay_closed(): void
    {
        $this->probe();
        foreach ([['/login', 'DELETE'], ['/stripe/webhook', 'PUT'], ['/api/v1/connector/heartbeat', 'GET'], ['/api/v1/connector/pair', 'PUT'],
            ['/api/v1/connector/release', 'POST'], ['/api/v1/connector/release/', 'GET'], ['/api/v1/connector/release/abc/def', 'GET'], ['/api/v1/connector/release/0a1b2c3d-0000-4000-8000-000000000001/0a1b2c3d-0000-4000-8000-000000000002/extra', 'GET'], ['/api/v1/connector/release/0a1b2c3d-0000-4000-8000-000000000001/0a1b2c3d-0000-4000-8000-000000000002', 'DELETE'],
            ['/api', 'POST'], ['/register', 'POST'], ['/operator/login', 'GET'], ['/owner/websites/x/pairing-code', 'POST'],
            ['/account/../owner', 'GET'], ['/account/profile/vat-verification', 'POST'], ['/account/offers', 'GET'], ['/account/offers/x/pay', 'POST'], ['/account/privacy/export', 'POST'], ['/account/privacy/rectification', 'POST'],
            ['/account/privacy', 'POST'], ['/account/privacy', 'PUT'], ['/account/privacy', 'PATCH'], ['/account/privacy', 'DELETE'],
            ['/account/privacy/export', 'GET'], ['/account/privacy/rectification', 'GET'],
            ['/account/privacy/extra', 'GET'], ['/account/privacy/', 'GET'],
            ['/account/privacy/exports/0a1b2c3d-0000-4000-8000-000000000001/link', 'POST'],
            ['/account/privacy/exports/0a1b2c3d-0000-4000-8000-000000000001/download?expires=9999999999&signature=synthetic', 'GET'],
            ['/owner/privacy-requests', 'GET'], ['/operator/privacy', 'GET'], ['/account/websites/purchase', 'POST'], ['/account/websites/a/backups/b/restore', 'POST'], ['/account/billing/payment-method', 'POST'], ['/account/subscriptions/x/cancel', 'POST'], ['/account/profile', 'DELETE'], ['/api/v1/connector/jobs', 'POST']] as [$path, $method]) {
            $this->assertSame(404, $this->gate($path, $method)->getStatusCode(), $method.' '.$path);
        }
    }

    public function test_a_checkout_needs_an_invited_email(): void
    {
        $this->probe();
        $this->assertSame(204, $this->gate('/checkout', 'POST', ['email' => ' Pilot@Example.com '])->getStatusCode());
        $this->assertSame(404, $this->gate('/checkout', 'POST', ['email' => 'stranger@example.com'])->getStatusCode());
        $this->assertSame(404, $this->gate('/checkout', 'POST', ['email' => ['pilot@example.com']])->getStatusCode());
    }

    public function test_the_pricing_page_links_each_plan_to_checkout_only_while_the_pilot_is_enabled(): void
    {
        $this->withoutMiddleware(MarketingOnlyReleaseGate::class);
        config(['database.default' => 'sqlite', 'session.driver' => 'array']);
        $enabled = $this->get('/en/pricing')->assertOk()->getContent();
        $this->assertStringContainsString('data-marketing-plan', $enabled);
        $this->assertStringContainsString('/checkout?product=wordpress', $enabled);

        config(['marketing_release.production_pilot_enabled' => false]);
        $disabled = $this->get('/en/pricing')->assertOk()->getContent();
        $this->assertStringNotContainsString('/checkout?product=', $disabled);
    }

    public function test_every_precondition_closes_the_whole_pilot_surface(): void
    {
        $this->probe();
        foreach ([
            'marketing_release.production_pilot_enabled' => false,
            'marketing_release.production_pilot_emails' => [],
            'services.stripe.secret' => 'sk_live_abc',
            'services.stripe.key' => 'pk_live_abc',
            'services.stripe.allow_live_mode' => true,
            'services.stripe.mode' => 'live',
            'services.stripe.webhook_secret' => '',
        ] as $key => $value) {
            $original = config($key);
            config([$key => $value]);
            $this->assertSame(404, $this->gate('/login')->getStatusCode(), $key);
            $this->assertSame(404, $this->gate('/account/privacy')->getStatusCode(), $key);
            $this->assertSame(404, $this->gate('/stripe/webhook', 'POST')->getStatusCode(), $key);
            config([$key => $original]);
        }
        $this->assertSame(204, $this->gate('/login')->getStatusCode());
    }

    private function liveConfig(): void
    {
        config([
            'marketing_release.production_pilot_stripe_live_approved' => true,
            'services.stripe.secret' => 'sk_live_abc', 'services.stripe.key' => 'pk_live_abc',
            'services.stripe.allow_live_mode' => true, 'services.stripe.mode' => 'live',
            'services.stripe.webhook_secret' => 'whsec_live',
        ]);
    }

    public function test_live_keys_alone_never_open_the_pilot_without_the_separate_approval(): void
    {
        $this->probe();
        $this->liveConfig();
        config(['marketing_release.production_pilot_stripe_live_approved' => false]);
        $this->assertSame(404, $this->gate('/login')->getStatusCode());
        $this->assertContains('stripe_secret_not_test', app(ProductionPilot::class)->stripeProblems());
    }

    public function test_the_approval_with_a_complete_live_set_opens_the_pilot_for_live_money(): void
    {
        $this->probe();
        $this->liveConfig();
        $this->assertSame([], app(ProductionPilot::class)->stripeProblems());
        $this->assertSame(204, $this->gate('/login')->getStatusCode());
        $this->assertSame(204, $this->gate('/stripe/webhook', 'POST')->getStatusCode());
        // the invited-e-mail restriction is unchanged
        config(['marketing_release.production_pilot_emails' => []]);
        $this->assertSame(404, $this->gate('/login')->getStatusCode());
    }

    public function test_the_approval_with_any_mixed_or_incomplete_set_closes_the_pilot(): void
    {
        $this->probe();
        foreach ([
            'services.stripe.secret' => 'sk_test_abc',
            'services.stripe.key' => 'pk_test_abc',
            'services.stripe.allow_live_mode' => false,
            'services.stripe.mode' => 'test',
            'services.stripe.webhook_secret' => '',
        ] as $key => $value) {
            $this->liveConfig();
            config([$key => $value]);
            $this->assertSame(404, $this->gate('/login')->getStatusCode(), $key);
            $this->assertSame(404, $this->gate('/stripe/webhook', 'POST')->getStatusCode(), $key);
        }
        $this->liveConfig();
        config(['services.stripe.secret' => 'rk_live_abc']);
        $this->assertContains('stripe_secret_not_live', app(ProductionPilot::class)->stripeProblems());
        $this->liveConfig();
        config(['services.stripe.mode' => 'LIVE']);
        $this->assertSame(404, $this->gate('/login')->getStatusCode());
    }

    public function test_the_approval_flag_needs_a_strict_on_value(): void
    {
        foreach (['false', '0', 'off', '', 'no', 'disabled', 'tru', 'live'] as $raw) {
            $this->assertFalse(StrictBool::parse($raw), $raw);
        }
        $this->assertTrue(StrictBool::parse('true'));
    }

    public function test_a_non_boolean_approval_value_never_counts_as_live(): void
    {
        $this->probe();
        $this->liveConfig();
        foreach (['true', 1, 'yes'] as $value) {
            config(['marketing_release.production_pilot_stripe_live_approved' => $value]);
            $this->assertFalse(app(ProductionPilot::class)->stripeLiveApproved());
            $this->assertSame(404, $this->gate('/login')->getStatusCode());
        }
    }

    public function test_the_gate_identity_checks_still_apply_to_the_pilot(): void
    {
        $this->probe();
        foreach ([['HTTP_HOST' => 'staging-next.wpcaregrid.com'], ['HTTP_X_FORWARDED_FOR' => '203.0.113.10'], ['HTTP_FORWARDED' => 'host=wpcaregrid.com']] as $i => $server) {
            $this->assertSame(404, $this->gate('/stripe/webhook', 'POST', [], $server)->getStatusCode(), 'case '.$i);
        }
        $insecure = Request::create('http://wpcaregrid.com/stripe/webhook', 'POST', server: ['HTTP_HOST' => 'wpcaregrid.com']);
        $this->assertSame(404, (new MarketingOnlyReleaseGate(false))->handle($insecure, fn () => response('', 204))->getStatusCode());
        config(['app.debug' => true]);
        $this->assertSame(404, $this->gate('/login')->getStatusCode());
    }

    public function test_the_pilot_is_inert_when_the_profile_is_not_eligible(): void
    {
        config(['marketing_release.production_owner_enabled' => false]);
        $this->assertSame(404, $this->gate('/login')->getStatusCode());
    }

    private function throughInvitation(?string $userEmail, array $input = []): int
    {
        $request = Request::create('https://wpcaregrid.com/checkout', 'POST', $input);
        if ($userEmail !== null) {
            $request->setUserResolver(fn () => (object) ['email' => $userEmail]);
        }

        try {
            return (new EnsureInvitedPilotCustomer)->handle($request, fn () => response('', 204))->getStatusCode();
        } catch (NotFoundHttpException) {
            return 404;
        }
    }

    public function test_the_effective_identity_decides_not_the_posted_email(): void
    {
        $this->assertSame(204, $this->throughInvitation(null, ['email' => ' PILOT@example.com ']));
        $this->assertSame(404, $this->throughInvitation(null, ['email' => 'stranger@example.com']));
        $this->assertSame(404, $this->throughInvitation(null));
        $this->assertSame(404, $this->throughInvitation(null, ['email' => ['pilot@example.com']]));
        // A signed-in customer is judged by their own login e-mail; a decoy invited e-mail does not help.
        $this->assertSame(204, $this->throughInvitation('pilot@example.com'));
        $this->assertSame(404, $this->throughInvitation('stranger@example.com'));
        $this->assertSame(404, $this->throughInvitation('stranger@example.com', ['email' => 'pilot@example.com']));
        // Removing the invitation stops an existing customer.
        config(['marketing_release.production_pilot_emails' => []]);
        $this->assertSame(404, $this->throughInvitation('pilot@example.com'));
    }

    public function test_the_invitation_check_is_a_no_op_outside_the_pilot(): void
    {
        config(['marketing_release.production_pilot_enabled' => false]);
        $this->assertSame(204, $this->throughInvitation('stranger@example.com'));
    }

    public function test_the_customer_area_and_checkout_routes_carry_the_invitation_middleware(): void
    {
        foreach (['checkout.store', 'checkout.promotion-preview', 'account.dashboard', 'account.websites.index', 'account.profile.update', 'account.privacy.index', 'account.websites.pairing-code', 'account.activate.store'] as $name) {
            $route = app('router')->getRoutes()->getByName($name);
            $this->assertNotNull($route, $name);
            $this->assertContains(EnsureInvitedPilotCustomer::class, $route->gatherMiddleware(), $name);
        }
    }
}
