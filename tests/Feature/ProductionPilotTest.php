<?php

namespace Tests\Feature;

use App\Http\Middleware\MarketingOnlyReleaseGate;
use Illuminate\Contracts\Routing\ResponseFactory;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Mockery;
use Symfony\Component\HttpFoundation\Response;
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

    public function test_the_pilot_paths_are_open_with_their_exact_methods(): void
    {
        $this->probe();
        foreach ([
            ['/login', 'GET'], ['/login', 'POST'], ['/logout', 'POST'], ['/checkout?product=wordpress&plan=basic&interval=monthly', 'GET'], ['/checkout/success', 'GET'],
            ['/checkout/promotion-preview', 'POST'], ['/account', 'GET'], ['/account/websites', 'POST'], ['/account/profile', 'PUT'],
            ['/stripe/webhook', 'POST'], ['/api/v1/connector/pair', 'POST'], ['/api/v1/connector/heartbeat', 'POST'],
            ['/api/v1/connector/jobs', 'GET'], ['/api/v1/connector/jobs/'.'0a1b2c3d-0000-4000-8000-000000000001'.'/result', 'POST'],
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
            ['/api', 'POST'], ['/register', 'POST'], ['/operator/login', 'GET'], ['/owner/websites/x/pairing-code', 'POST'],
            ['/account/../owner', 'GET'], ['/api/v1/connector/jobs', 'POST']] as [$path, $method]) {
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
            $this->assertSame(404, $this->gate('/stripe/webhook', 'POST')->getStatusCode(), $key);
            config([$key => $original]);
        }
        $this->assertSame(204, $this->gate('/login')->getStatusCode());
    }

    public function test_the_gate_identity_checks_still_apply_to_the_pilot(): void
    {
        $this->probe();
        foreach ([['HTTP_HOST' => 'staging-next.wpcaregrid.com'], ['HTTP_X_FORWARDED_FOR' => '203.0.113.10'], ['HTTP_FORWARDED' => 'host=wpcaregrid.com']]  as $i => $server) {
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
}
