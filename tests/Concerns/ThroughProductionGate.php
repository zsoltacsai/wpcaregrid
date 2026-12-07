<?php

namespace Tests\Concerns;

use App\Auth\Totp;
use App\Http\Middleware\MarketingOnlyReleaseGate;
use App\Models\User;
use Illuminate\Database\DatabaseManager;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\DB;
use Illuminate\Testing\TestResponse;
use Mockery;

/**
 * Requests through the real, enforcing production release gate (no WPCG_TEST_RUNTIME exemption), as in
 * Tests\Feature\Operator\ProductionOperatorConsoleSessionTest: the gate sees the production identity and a live-database
 * probe answering like production; only a request it lets through reaches the application (session, guards, MFA,
 * permissions), whose own database and configuration are never replaced.
 */
trait ThroughProductionGate
{
    /** @var array<int, list<string>> unused MFA recovery codes per staff login */
    private array $gateRecoveryCodes = [];

    /** The production_owner configuration of the application side; the gate-only identity is added per request. */
    protected function configureProductionOwner(array $overrides = []): void
    {
        config($overrides + [
            'marketing_release.profile' => 'production_owner',
            'marketing_release.production_owner_enabled' => true,
            'marketing_release.production_owner_email' => 'owner@example.com',
            'marketing_release.production_owner_db_uuid_sha256' => hash('sha256', 'production-uuid'),
            'marketing_release.production_owner_surfaces' => ['dashboard'],
            'marketing_release.production_owner_mutations' => null,
            'marketing_release.production_pilot_enabled' => false,
            'marketing_release.production_operator_console_requested' => false,
            'marketing_release.production_operator_console_enabled' => false,
            'marketing_release.production_operator_emails' => null,
            'marketing_release.production_operator_surfaces' => null,
            'marketing_release.production_operator_website_ids' => null,
            'marketing_release.production_operator_session_epoch' => '0',
            'security.remediation.enabled' => false, 'admin_access.operator_full_admin' => false, 'backup.restore.enabled' => false,
            'app.env' => 'production', 'app.deployment_environment' => 'production',
            'app.url' => 'https://wpcaregrid.com', 'app.debug' => false,
            'session.secure' => true, 'session.http_only' => true, 'session.same_site' => 'lax', 'session.driver' => 'database',
            'staff_mfa.required' => true,
        ]);
    }

    /** One request: the enforcing production gate first, then (only if it lets the request through) the application. */
    protected function throughGate(string $method, string $uri, array $data = []): TestResponse
    {
        $identity = [
            'database.default' => 'mysql',
            'database.connections.mysql.host' => '127.0.0.1',
            'database.connections.mysql.port' => '3308',
            'database.connections.mysql.database' => 'wpcg_prod_main',
            'database.connections.mysql.url' => null,
            'database.connections.mysql.unix_socket' => '',
            'marketing_release.enforcement_mode' => 'enforced',
        ];
        $gateRequest = Request::create('https://wpcaregrid.com'.$uri, $method, $data, server: [
            'REMOTE_ADDR' => '203.0.113.10', 'HTTP_HOST' => 'wpcaregrid.com', 'HTTPS' => 'on',
        ]);
        $application = [];
        foreach (array_keys($identity) as $key) {
            $application[$key] = config($key);
        }
        $database = DB::getFacadeRoot();
        $restore = function () use ($application, $database): void {
            config($application);
            DB::swap($database);
        };
        $connection = Mockery::mock();
        $connection->shouldReceive('selectOne')->with('SELECT @@server_uuid AS server_uuid, DATABASE() AS database_name, @@port AS server_port')
            ->andReturn((object) ['server_uuid' => 'production-uuid', 'database_name' => 'wpcg_prod_main', 'server_port' => 3308]);
        $probe = Mockery::mock(DatabaseManager::class);
        $probe->shouldReceive('connection')->with('mysql')->andReturn($connection);

        config($identity);
        DB::swap($probe);
        $inner = null;
        try {
            $response = (new MarketingOnlyReleaseGate(false))->handle($gateRequest, function () use ($method, $uri, $data, $restore, &$inner) {
                $restore();
                $inner = $this->call($method, $uri, $data);

                return $inner->baseResponse;
            });
        } finally {
            $restore();
            Auth::forgetGuards(); // the next request rehydrates the guard from the session, as a new HTTP request would
        }

        return $inner ?? TestResponse::fromBaseResponse($response);
    }

    /** The gate's own refusal: an empty 404 before the router. */
    protected function assertGateClosed(TestResponse $response, string $label = ''): void
    {
        $this->assertSame(404, $response->getStatusCode(), $label);
        $this->assertSame('', $response->getContent(), $label.': the gate answers an empty 404');
    }

    /** Password step plus MFA (enrolment the first time, a recovery code afterwards) for /owner or /operator. */
    protected function signInThroughGate(User $user, string $password, string $area): void
    {
        $this->throughGate('POST', "/{$area}/login", ['email' => $user->email, 'password' => $password])->assertRedirect();
        if (! isset($this->gateRecoveryCodes[$user->id])) {
            $page = $this->throughGate('GET', "/{$area}/mfa/setup")->assertOk()->getContent();
            $this->assertSame(1, preg_match('~data-testid="mfa-secret">([A-Z2-7 ]+)<~', $page, $match));
            $this->throughGate('POST', "/{$area}/mfa/setup", ['code' => Totp::code(str_replace(' ', '', $match[1]), Totp::step(time()))])
                ->assertRedirect(route($area.'.mfa.recovery'));
            preg_match_all('~<li>([0-9a-f]{5}(?:-[0-9a-f]{5}){3})</li>~', $this->throughGate('GET', "/{$area}/mfa/recovery-codes")->assertOk()->getContent(), $codes);
            $this->assertNotEmpty($codes[1]);
            $this->gateRecoveryCodes[$user->id] = $codes[1];
        } else {
            $this->throughGate('POST', "/{$area}/mfa", ['code' => array_shift($this->gateRecoveryCodes[$user->id])])->assertRedirect();
        }
    }

    /** @return list<string> the paths of the links in the navigation landmark with this label, in page order */
    protected function navigationPaths(string $html, string $label): array
    {
        $this->assertSame(1, preg_match('~<nav aria-label="'.preg_quote(e($label), '~').'"[^>]*>(.*?)</nav>~s', $html, $nav), 'navigation landmark '.$label);
        preg_match_all('~href="([^"]+)"~', $nav[1], $links);

        return array_map(fn (string $href): string => (string) parse_url(html_entity_decode($href), PHP_URL_PATH), $links[1]);
    }
}
