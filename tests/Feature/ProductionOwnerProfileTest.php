<?php

namespace Tests\Feature;

use App\Http\Middleware\MarketingOnlyReleaseGate;
use Illuminate\Contracts\Routing\ResponseFactory;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Mockery;
use Symfony\Component\HttpFoundation\Response;
use Tests\TestCase;

class ProductionOwnerProfileTest extends TestCase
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
            'app.env' => 'production', 'app.deployment_environment' => 'production',
            'app.url' => 'https://wpcaregrid.com', 'app.debug' => false,
            'database.default' => 'mysql', 'database.connections.mysql.host' => '127.0.0.1',
            'database.connections.mysql.port' => '3308', 'database.connections.mysql.database' => 'wpcg_prod_main',
            'database.connections.mysql.url' => null, 'database.connections.mysql.unix_socket' => '',
            'session.secure' => true, 'session.http_only' => true, 'session.same_site' => 'lax', 'session.driver' => 'database', 'staff_mfa.required' => true,
        ]);
    }

    private function probe(?object $row = null): void
    {
        $connection = Mockery::mock();
        $expect = $connection->shouldReceive('selectOne')->with('SELECT @@server_uuid AS server_uuid, DATABASE() AS database_name, @@port AS server_port');
        if ($row instanceof \Throwable) {
            $expect->andThrow($row);
        } else {
            $expect->andReturn($row ?? (object) ['server_uuid' => 'production-uuid', 'database_name' => 'wpcg_prod_main', 'server_port' => 3308]);
        }
        DB::shouldReceive('connection')->with('mysql')->andReturn($connection);
    }

    private function gate(string $path, string $method = 'GET', array $server = []): Response
    {
        $request = Request::create('https://wpcaregrid.com'.$path, $method, server: array_merge([
            'REMOTE_ADDR' => '203.0.113.10', 'HTTP_HOST' => 'wpcaregrid.com', 'HTTPS' => 'on',
        ], $server));

        return (new MarketingOnlyReleaseGate(false))->handle($request, fn () => response('', 204));
    }

    public function test_exact_owner_surface_dispatches_and_every_other_business_surface_stays_closed(): void
    {
        $this->probe();
        foreach ([['/owner', 'GET'], ['/owner/login', 'GET'], ['/owner/login', 'POST'], ['/owner/logout', 'POST'], ['/staff/activate', 'GET'], ['/reset-password', 'GET'], ['/staff/activate', 'POST'], ['/forgot-password', 'POST'], ['/reset-password', 'POST']] as [$path, $method]) {
            $this->assertSame(204, $this->gate($path, $method)->getStatusCode(), $path);
        }
        foreach ([['/staff/activate/'.str_repeat('a', 64), 'GET'], ['/reset-password/'.str_repeat('a', 64), 'GET'], ['/owner/customers', 'GET'], ['/owner', 'POST'], ['/owner/settings', 'PUT'], ['/operator/login', 'GET'], ['/account', 'GET'], ['/checkout', 'POST'], ['/stripe/webhook', 'POST'], ['/api/v1/connector/jobs', 'GET']] as [$path, $method]) {
            $this->assertSame(404, $this->gate($path, $method)->getStatusCode(), $path);
        }
    }

    public function test_owner_surface_has_no_source_ip_restriction(): void
    {
        $this->probe();
        foreach (['203.0.113.11', '198.51.100.42', '2001:db8::1', ''] as $address) {
            $this->assertSame(204, $this->gate('/owner/login', server: ['REMOTE_ADDR' => $address])->getStatusCode());
        }
    }

    public function test_foreign_hosts_forwarded_headers_and_method_spoofing_are_refused(): void
    {
        foreach ([['HTTP_HOST' => 'staging-next.wpcaregrid.com'], ['HTTP_X_FORWARDED_FOR' => '203.0.113.10'], ['HTTP_FORWARDED' => 'host=wpcaregrid.com'], ['HTTP_X_FORWARDED_HOST' => 'wpcaregrid.com'], ['HTTP_X_HTTP_METHOD_OVERRIDE' => 'DELETE'], ['HTTPS' => 'off']] as $server) {
            $this->assertSame(404, $this->gate('/owner/login', 'POST', $server)->getStatusCode());
        }
    }

    public function test_missing_or_mismatched_environment_or_cookie_identity_refuses(): void
    {
        $this->probe(); // a passing database probe, so only the configuration identity can refuse
        foreach (['marketing_release.production_owner_enabled' => false, 'marketing_release.production_owner_email' => '', 'app.env' => 'staging', 'app.debug' => true, 'app.deployment_environment' => 'staging_next', 'database.connections.mysql.port' => 3309, 'database.connections.mysql.url' => 'mysql://foreign', 'session.secure' => false, 'session.http_only' => false, 'session.driver' => 'array', 'staff_mfa.required' => false] as $key => $value) {
            $original = config($key);
            config([$key => $value]);
            $this->assertSame(404, $this->gate('/owner/login')->getStatusCode(), $key);
            config([$key => $original]);
        }
    }

    public function test_wrong_live_database_identity_and_probe_failure_refuse(): void
    {
        $this->probe((object) ['server_uuid' => 'foreign', 'database_name' => 'wpcg_prod_main', 'server_port' => 3308]);
        $this->assertSame(404, $this->gate('/owner')->getStatusCode());
    }

    public function test_public_marketing_and_liveness_remain_public_when_owner_profile_is_closed(): void
    {
        config(['marketing_release.production_owner_enabled' => false]);
        $this->assertSame(204, $this->gate('/en/', server: ['REMOTE_ADDR' => '203.0.113.99'])->getStatusCode());
        $this->assertSame(200, $this->gate('/up')->getStatusCode());
        $this->assertSame(404, $this->gate('/owner/login')->getStatusCode());
    }
}
