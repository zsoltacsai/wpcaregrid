<?php

namespace Tests\Feature;

use App\Http\Middleware\MarketingOnlyReleaseGate;
use App\Release\ProductionOwnerMutations;
use App\Release\ProductionOwnerSurfaces;
use Illuminate\Contracts\Routing\ResponseFactory;
use Illuminate\Http\Request;
use Illuminate\Routing\Route;
use Illuminate\Support\Facades\DB;
use Mockery;
use Tests\TestCase;

/**
 * The owner mutation registry on the production_owner profile (App\Release\ProductionOwnerMutations), tested at the
 * enforcing global release gate like ProductionOperatorConsoleTest. The real routes behind it (owner session, MFA, pin,
 * CSRF, OperatorAccounts) are tested in Tests\Feature\Owner\ProductionOwnerOperatorsManageTest.
 */
class ProductionOwnerMutationsTest extends TestCase
{
    /**
     * Every owner route that is not a GET, and what PRODUCTION_OWNER_MUTATIONS may open it. A new owner mutation route
     * fails test_every_owner_mutation_route_is_classified until it is listed here; it stays a 404 on production until it
     * is also added to a name in ProductionOwnerMutations (which needs its own review and Owner decision).
     */
    public const OPENABLE = [
        'POST owner/operators' => 'operators_manage',
        'PUT owner/operators/{operatorUser}/permissions' => 'operators_manage',
        'POST owner/operators/{operatorUser}/disable' => 'operators_manage',
        'POST owner/operators/{operatorUser}/enable' => 'operators_manage',
        'POST owner/operators/{operatorUser}/invitation' => 'operators_manage',
        'PUT owner/pricing/prices/{price}' => 'pricing_manage',
        'POST owner/pricing/prices/{price}/discard' => 'pricing_manage',
        'PUT owner/coupons/{coupon}' => 'coupons_manage',
        'POST owner/offers' => 'offers_manage',
        'PUT owner/offers/{offer}' => 'offers_manage',
        'POST owner/offers/{offer}/complete' => 'offers_manage',
        'POST owner/billing/invoice-intents/{invoiceIntent}/tax-review' => 'billing_manage',
        'POST owner/billing/invoice-intents/{invoiceIntent}/tax-review/{taxReview}/approve' => 'billing_manage',
        'POST owner/billing/invoice-intents/{invoiceIntent}/local-dry-run' => 'billing_manage',
        'POST owner/billing/invoice-intents/{invoiceIntent}/refresh-tax-snapshot' => 'billing_manage',
        'POST owner/billing/markers/{marker}/acknowledge' => 'billing_markers_manage',
        'POST owner/billing/markers/{marker}/resolve' => 'billing_markers_manage',
        'POST owner/billing/invoice-data/{note}/decision' => 'invoice_data_manage',
        'POST owner/billing/invoice-data/{note}/recheck' => 'invoice_data_manage',
        'POST owner/billing/invoice-data/{note}/invoice' => 'invoice_data_manage',
        'PUT owner/content/{section}/{locale}' => 'content_manage',
        'POST owner/content/{section}/{locale}/unpublish' => 'content_manage',
        'POST owner/content/{section}/{locale}/discard' => 'content_manage',
        'PUT owner/seo/{section}/{locale}' => 'seo_manage',
        'POST owner/seo/{section}/{locale}/unpublish' => 'seo_manage',
        'POST owner/seo/{section}/{locale}/discard' => 'seo_manage',
        'POST owner/legal-documents' => 'legal_manage',
        'PUT owner/legal-documents/{legalDocument}' => 'legal_manage',
        'POST owner/legal-documents/{legalDocument}/approve' => 'legal_manage',
        'POST owner/legal-documents/{legalDocument}/publish' => 'legal_manage',
        'POST owner/legal-documents/{legalDocument}/retire' => 'legal_manage',
        'PUT owner/settings/{section}' => 'settings_manage',
        'POST owner/settings/billing-tax/seller-profiles' => 'settings_manage',
        'POST owner/privacy-requests/closure/preview' => 'privacy_manage',
        'POST owner/privacy-requests/closure' => 'privacy_manage',
        'POST owner/privacy-requests/{privacyRequest}/transition' => 'privacy_manage',
        'POST owner/privacy-requests/{privacyRequest}/restrict-account-access' => 'privacy_manage',
        'POST owner/privacy-requests/{privacyRequest}/restore-account-access' => 'privacy_manage',
        'POST owner/privacy-requests/{privacyRequest}/exports/retry' => 'privacy_manage',
        'POST owner/privacy-requests/{privacyRequest}/exports/revoke' => 'privacy_manage',
        'POST owner/privacy-requests/{privacyRequest}/execution-plans' => 'privacy_manage',
        'POST owner/privacy-requests/{privacyRequest}/execution-plans/{plan}/cancel' => 'privacy_manage',
        'POST owner/settings/privacy-retention/{policyKey}/draft' => 'privacy_manage',
        'POST owner/settings/privacy-retention/{policy}/preview' => 'privacy_manage',
        'POST owner/settings/privacy-retention/{policy}/activate-reporting' => 'privacy_manage',
        'POST owner/integrations' => 'integrations_manage',
        'POST owner/monitoring/maintenance' => 'monitoring_manage',
        'PUT owner/notifications/settings' => 'notifications_manage',
        'POST owner/notifications/push-subscriptions' => 'notifications_manage',
        'POST owner/notifications/push-subscriptions/{subscription}/remove' => 'notifications_manage',
        'POST owner/notifications/push-test' => 'notifications_manage',
    ];

    /**
     * Owner routes that are deliberately NOT behind any name: each needs its own Owner decision (an outbound call to a third
     * party, a customer e-mail, a permanent delete, an erasure approval, or an operation outside the Owner Admin menu). The
     * census test fails when a new owner mutation route appears that is in neither list.
     */
    public const NEEDS_DECISION = [
        'PUT owner/customers/{customer}', 'POST owner/customers/{customer}/vat-verification/recheck', 'POST owner/vat-verifications/{verification}/resolve',
        'POST owner/customers/{customer}/internal-plans', 'PUT owner/customers/{customer}/internal-plans/{subscription}', 'POST owner/customers/{customer}/internal-plans/{subscription}/end',
        'POST owner/backup-policies/{subscription}/preview', 'POST owner/backup-policies/previews/{preview}/confirm',
        'POST owner/websites/{website}/pairing-code', 'POST owner/websites/{website}/backups', 'POST owner/websites/{website}/security-scans',
        'POST owner/pricing/verify-stripe', 'POST owner/pricing/prices/{price}/publish',
        'POST owner/pricing/stripe-catalogue/preview', 'POST owner/pricing/stripe-catalogue/products/{productType}', 'POST owner/pricing/stripe-catalogue/prices/{priceKey}', 'POST owner/pricing/stripe-catalogue/{operation}/apply',
        'POST owner/coupons', 'POST owner/coupons/{coupon}/activate', 'POST owner/coupons/{coupon}/deactivate', 'DELETE owner/coupons/{coupon}',
        'POST owner/offers/{offer}/send', 'POST owner/offers/{offer}/cancel',
        'POST owner/system/platform-updates/check',
        'POST owner/privacy-requests/{privacyRequest}/execution-plans/{plan}/approve',
        'PUT owner/infrastructure/platform-backups/settings', 'POST owner/infrastructure/platform-backups/run', 'POST owner/infrastructure/platform-backups/test-connection',
        'POST owner/settings/mail/test',
        'DELETE owner/integrations/{id}', 'POST owner/integrations/ai/{provider}/health',
        'POST owner/billing/invoice-intents/{invoiceIntent}/reconcile',
        'POST owner/billing/m11-lifecycle-validation',
        'POST owner/billing/synthetic-szamlazz-test', 'POST owner/billing/synthetic-szamlazz-test/{run}/submit', 'POST owner/billing/synthetic-szamlazz-test/{run}/cancel', 'POST owner/billing/synthetic-szamlazz-test/{run}/reconcile',
        'POST owner/dns/cloudflare/infrastructure/plan', 'POST owner/dns/cloudflare/infrastructure/apply', 'POST owner/dns/cloudflare/records/plan', 'POST owner/dns/cloudflare/records/apply',
        'POST owner/dns/cloudflare/records/delete/plan', 'POST owner/dns/cloudflare/records/delete/apply',
    ];

    /** Owner mutation routes that are sign-in steps (always part of the profile, not a mutation surface). */
    public const AUTH = ['POST owner/login', 'POST owner/mfa', 'POST owner/mfa/setup', 'POST owner/logout'];

    private const METHODS = ['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'];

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
            'marketing_release.production_owner_surfaces' => ProductionOwnerSurfaces::DEFAULT,
            'marketing_release.production_owner_mutations' => 'operators_manage',
            'marketing_release.production_pilot_enabled' => false,
            'marketing_release.production_operator_console_requested' => false,
            'marketing_release.production_operator_console_enabled' => false,
            'app.env' => 'production', 'app.deployment_environment' => 'production',
            'app.url' => 'https://wpcaregrid.com', 'app.debug' => false,
            'database.default' => 'mysql', 'database.connections.mysql.host' => '127.0.0.1',
            'database.connections.mysql.port' => '3308', 'database.connections.mysql.database' => 'wpcg_prod_main',
            'database.connections.mysql.url' => null, 'database.connections.mysql.unix_socket' => '',
            'session.secure' => true, 'session.http_only' => true, 'session.same_site' => 'lax', 'session.driver' => 'database', 'staff_mfa.required' => true,
        ]);
        Request::enableHttpMethodParameterOverride();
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

    private static function request(string $path, string $method = 'GET', array $parameters = [], array $server = []): Request
    {
        // The credential form is only open for an allowed id: send one unless the case says otherwise.
        if ($method === 'POST' && $path === '/owner/integrations' && ! array_key_exists('id', $parameters) && ! array_key_exists('_noid', $parameters)) {
            $parameters['id'] = ProductionOwnerMutations::INTEGRATION_CREDENTIAL_IDS[0];
        }
        unset($parameters['_noid']);
        $scheme = ($server['HTTPS'] ?? 'on') === 'off' ? 'http' : 'https';

        return Request::create($scheme.'://'.($server['HTTP_HOST'] ?? 'wpcaregrid.com').$path, $method, $parameters, server: array_merge([
            'REMOTE_ADDR' => '203.0.113.10', 'HTTP_HOST' => 'wpcaregrid.com', 'HTTPS' => 'on',
        ], $server));
    }

    private function gate(string $path, string $method = 'GET', array $parameters = [], array $server = []): int
    {
        return (new MarketingOnlyReleaseGate(false))->handle(self::request($path, $method, $parameters, $server), fn () => response('', 204))->getStatusCode();
    }

    /** A concrete, valid-looking path for a route URI: each parameter gets a value of the shape its route accepts. */
    private static function concrete(string $uri): string
    {
        $n = 0;

        return '/'.ltrim(preg_replace_callback('~\{([^}?]+)\??\}~', static function (array $match) use (&$n, $uri): string {
            $n++;

            return match ($match[1]) {
                'operatorUser' => '12',
                'subscription' => '8',
                'file' => 'icon-192.png',
                'invoiceIntent', 'taxReview', 'plan', 'legalDocument', 'advisory' => (string) (6 + $n),
                'price' => 'wordpress.basic.monthly.hu',
                'coupon' => 'SPRING25',
                'section' => str_starts_with($uri, 'owner/settings') ? 'general' : 'home.hero',
                'locale' => 'en',
                'policyKey' => 'RET-07',
                'operation' => '01ARZ3NDEKTSV4RRFFQ69G5FAV',
                default => sprintf('123e4567-e89b-42d3-a456-%012d', $n),
            };
        }, $uri), '/');
    }

    /**
     * Every route of the application × every method, plus every POST with a _method override, as "label" => [path,
     * method, parameters].
     *
     * @return array<string, array{0: string, 1: string, 2: array<string, string>}>
     */
    private static function cases(): array
    {
        $cases = [];
        /** @var Route $route */
        foreach (app('router')->getRoutes() as $route) {
            $path = self::concrete($route->uri());
            foreach (self::METHODS as $method) {
                $cases["{$method} {$path}"] = [$path, $method, []];
            }
            foreach (['PUT', 'PATCH', 'DELETE'] as $override) {
                $cases["POST _method={$override} {$path}"] = [$path, 'POST', ['_method' => $override]];
            }
        }

        return $cases;
    }

    /** @return list<string> the case labels the gate lets through under the current configuration */
    private function openCases(): array
    {
        $open = [];
        foreach (self::cases() as $label => [$path, $method, $parameters]) {
            if ($this->gate($path, $method, $parameters) === 204) {
                $open[] = $label;
            }
        }
        sort($open);

        return $open;
    }

    public function test_every_owner_mutation_route_is_classified(): void
    {
        $actual = [];
        /** @var Route $route */
        foreach (app('router')->getRoutes() as $route) {
            if ($route->uri() !== 'owner' && ! str_starts_with($route->uri(), 'owner/')) {
                continue;
            }
            foreach (array_diff($route->methods(), ['GET', 'HEAD']) as $method) {
                $actual[] = $method.' '.$route->uri();
            }
        }
        foreach ([...array_keys(self::OPENABLE), ...self::AUTH] as $key) {
            $this->assertContains($key, $actual, "{$key} is still a route");
        }
        // Everything else is never opened by this registry: the registry opens exactly the OPENABLE routes.
        $opened = [];
        foreach (ProductionOwnerMutations::MUTATIONS as $name => $methods) {
            foreach ($actual as $key) {
                [$method, $uri] = explode(' ', $key, 2);
                foreach ($methods[$method] ?? [] as $pattern) {
                    if (preg_match($pattern, self::concrete($uri)) === 1) {
                        $opened[$key] = $name;
                    }
                }
            }
        }
        ksort($opened);
        $expected = self::OPENABLE;
        ksort($expected);
        $this->assertSame($expected, $opened);
        $this->assertSame(array_values(array_unique(array_values(self::OPENABLE))), array_keys(ProductionOwnerMutations::MUTATIONS), 'every name is classified, in order');
        // Every owner mutation route is either behind a name or on the explicit needs-a-decision list, nothing is unclassified.
        $classified = [...array_keys(self::OPENABLE), ...self::AUTH, ...self::NEEDS_DECISION];
        $this->assertSame([], array_values(array_diff($actual, $classified)), 'unclassified owner mutation routes');
        $this->assertSame([], array_values(array_intersect(array_keys(self::OPENABLE), self::NEEDS_DECISION)), 'never both');
        foreach (self::NEEDS_DECISION as $key) {
            $this->assertContains($key, $actual, "{$key} is still a route");
        }
        foreach (ProductionOwnerMutations::MUTATIONS as $methods) {
            $this->assertSame(['POST', 'PUT'], array_keys($methods), 'no GET, PATCH or DELETE entry');
            foreach ([...$methods['POST'], ...$methods['PUT']] as $pattern) {
                $this->assertMatchesRegularExpression('/^~\^\/owner\/.*\$~D$/', $pattern, 'anchored');
                $this->assertStringNotContainsString('.*', $pattern);
                $this->assertStringNotContainsString('[^/]', $pattern);
            }
        }
        $this->assertCount(count(self::OPENABLE) + count(self::AUTH) + count(self::NEEDS_DECISION), $actual, 'owner mutation routes (POST/PUT/DELETE); classify a new one above');
    }

    public function test_by_default_the_registry_adds_nothing_to_any_route(): void
    {
        $this->probe();
        foreach ([null, ''] as $value) {
            config(['marketing_release.production_owner_mutations' => $value]);
            $mutations = app(ProductionOwnerMutations::class);
            $this->assertSame([], $mutations->enabled());
            $this->assertFalse($mutations->requested());
            $this->assertSame([], $mutations->problems(), 'nothing named is not a problem');
            // Unset, the class answers false for every route, method and override: the profile decides exactly as before.
            foreach (self::cases() as $label => [$path, $method, $parameters]) {
                $request = self::request($path, $method, $parameters);
                $this->assertFalse($mutations->allowsRequest($request), $label);
                $this->assertFalse($mutations->allowsFormOverride($request), $label);
            }
            foreach (array_keys(self::OPENABLE) as $key) {
                [$method, $uri] = explode(' ', $key, 2);
                $parameters = $method === 'PUT' ? ['_method' => 'PUT'] : [];
                $this->assertSame(404, $this->gate(self::concrete($uri), 'POST', $parameters), $key);
            }
        }
    }

    public function test_operators_manage_opens_exactly_its_routes_and_nothing_else(): void
    {
        $this->probe();
        $expected = [
            'POST /owner/operators',
            'POST /owner/operators/12/disable',
            'POST /owner/operators/12/enable',
            'POST /owner/operators/12/invitation',
            'POST _method=PUT /owner/operators/12/permissions',
        ];
        foreach ([
            'default surfaces' => [],
            'every read surface, pilot and console open' => [
                'marketing_release.production_owner_surfaces' => array_keys(ProductionOwnerSurfaces::SURFACES),
                'marketing_release.production_pilot_enabled' => true, 'marketing_release.production_pilot_emails' => ['pilot@example.com'],
                'services.stripe.secret' => 'sk_test_abc', 'services.stripe.key' => 'pk_test_abc', 'services.stripe.allow_live_mode' => false,
                'services.stripe.mode' => 'test', 'services.stripe.webhook_secret' => 'whsec_abc',
                'marketing_release.production_operator_console_enabled' => true, 'marketing_release.production_operator_emails' => 'ops@example.com',
                'marketing_release.production_operator_surfaces' => 'websites_read,backups_read,security_read',
                'marketing_release.production_operator_session_epoch' => '0',
                'security.remediation.enabled' => false, 'admin_access.operator_full_admin' => false, 'backup.restore.enabled' => false,
            ],
        ] as $label => $config) {
            config($config);
            config(['marketing_release.production_owner_mutations' => null]);
            $closed = $this->openCases();
            config(['marketing_release.production_owner_mutations' => 'operators_manage']);
            $open = $this->openCases();

            $this->assertSame([], array_values(array_diff($closed, $open)), "{$label}: opening closes nothing");
            $this->assertSame($expected, array_values(array_diff($open, $closed)), "{$label}: exactly the operator management routes open");
        }
    }

    public function test_methods_and_paths_are_exact(): void
    {
        $this->probe();
        foreach (['/owner/operators', '/owner/operators/12/disable', '/owner/operators/12/enable', '/owner/operators/12/invitation'] as $path) {
            $this->assertSame(204, $this->gate($path, 'POST'), $path);
            foreach (['PUT', 'PATCH', 'DELETE', 'OPTIONS'] as $method) {
                $this->assertSame(404, $this->gate($path, $method), "{$method} {$path}");
            }
            foreach (['PUT', 'PATCH', 'DELETE'] as $override) {
                $this->assertSame(404, $this->gate($path, 'POST', ['_method' => $override]), "_method={$override} {$path}");
            }
        }
        $permissions = '/owner/operators/12/permissions';
        $this->assertSame(204, $this->gate($permissions, 'POST', ['_method' => 'PUT']));
        foreach (['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'] as $method) {
            $this->assertSame(404, $this->gate($permissions, $method), "{$method} {$permissions}");
        }
        foreach (['PATCH', 'DELETE', 'put', 'Put', 'POST', ''] as $override) {
            $this->assertSame(404, $this->gate($permissions, 'POST', ['_method' => $override]), "_method={$override}");
        }
        $this->assertSame(404, $this->gate($permissions.'?_method=PUT', 'POST'), 'query-string override');
        $this->assertSame(404, $this->gate($permissions.'?_method=PUT', 'POST', ['_method' => 'PUT']), 'body and query override');
        foreach (['HTTP_X_HTTP_METHOD_OVERRIDE', 'HTTP_X_METHOD_OVERRIDE'] as $header) {
            $this->assertSame(404, $this->gate($permissions, 'POST', ['_method' => 'PUT'], [$header => 'PUT']), $header);
        }

        foreach ([
            '/owner/operators/', '/owner/operators/0/disable', '/owner/operators/012/disable', '/owner/operators/-1/disable',
            '/owner/operators/1.5/disable', '/owner/operators/abc/disable', '/owner/operators/12/disable/', '/owner/operators/12/remove',
            '/owner/operators/12', '/owner/operators/12/permissions/x', '/owner/operators/12345678901234567890/disable', '/owner/operators/12//disable',
            '/owner/operators/12/./disable', '/owner/operators/%31%32/disable', '/OWNER/operators', '/owner/Operators/12/disable',
        ] as $path) {
            $this->assertSame(404, $this->gate($path, 'POST'), $path);
            $this->assertSame(404, $this->gate($path, 'POST', ['_method' => 'PUT']), "override {$path}");
        }
    }

    public function test_the_list_is_strict_and_any_problem_closes_every_mutation(): void
    {
        $this->probe();
        foreach (['operators_manage,', ' operators_manage', 'operators_manage ', 'Operators_manage', 'OPERATORS_MANAGE', 'operators_manage,operators_manage',
            'operators_manage,coupons', 'coupons', 'operators-manage', 'operators_manage;x', ',operators_manage', 'true', '1', 'all', '*'] as $raw) {
            config(['marketing_release.production_owner_mutations' => $raw]);
            $this->assertSame([], app(ProductionOwnerMutations::class)->enabled(), $raw);
            $this->assertSame(404, $this->gate('/owner/operators', 'POST'), $raw);
            $this->assertSame(404, $this->gate('/owner/operators/12/permissions', 'POST', ['_method' => 'PUT']), $raw);
        }
        foreach ([true, false, 1, ['operators_manage']] as $raw) {
            config(['marketing_release.production_owner_mutations' => $raw]);
            $this->assertSame(404, $this->gate('/owner/operators', 'POST'), var_export($raw, true));
        }

        $mutations = app(ProductionOwnerMutations::class);
        config(['marketing_release.production_owner_mutations' => 'operators_manage,coupons']);
        $this->assertSame(['owner_mutation_unknown'], $mutations->problems());
        config(['marketing_release.production_owner_mutations' => 'Operators_Manage']);
        $this->assertSame(['owner_mutations_malformed'], $mutations->problems());
        config(['marketing_release.production_owner_mutations' => 'operators_manage', 'marketing_release.production_owner_enabled' => false]);
        $this->assertSame(['production_owner_not_eligible'], $mutations->problems());
        config(['marketing_release.production_owner_enabled' => true, 'marketing_release.profile' => 'staging_active']);
        $this->assertSame(['production_owner_not_eligible'], $mutations->problems());
        $this->assertSame([], $mutations->enabled());
        config(['marketing_release.profile' => 'production_owner']);
        $this->assertSame([], $mutations->problems());
        $this->assertSame(['operators_manage'], $mutations->enabled());
    }

    public function test_the_gate_identity_checks_still_apply(): void
    {
        $this->probe();
        foreach ([['HTTP_HOST' => 'staging-next.wpcaregrid.com'], ['HTTP_X_FORWARDED_FOR' => '203.0.113.10'], ['HTTP_FORWARDED' => 'host=wpcaregrid.com'],
            ['HTTP_X_FORWARDED_HOST' => 'wpcaregrid.com'], ['HTTP_X_FORWARDED_PROTO' => 'https'], ['HTTPS' => 'off']] as $i => $server) {
            $this->assertSame(404, $this->gate('/owner/operators', 'POST', [], $server), 'case '.$i);
            $this->assertSame(404, $this->gate('/owner/operators/12/permissions', 'POST', ['_method' => 'PUT'], $server), 'case '.$i);
        }
        foreach (['marketing_release.production_owner_enabled' => false, 'marketing_release.production_owner_email' => '', 'app.debug' => true,
            'staff_mfa.required' => false, 'session.driver' => 'file', 'database.connections.mysql.port' => '3306'] as $key => $value) {
            $original = config($key);
            config([$key => $value]);
            $this->assertSame(404, $this->gate('/owner/operators', 'POST'), $key);
            config([$key => $original]);
        }
    }

    public function test_a_wrong_or_failing_live_database_closes_the_mutations(): void
    {
        $this->probe((object) ['server_uuid' => 'foreign', 'database_name' => 'wpcg_prod_main', 'server_port' => 3308]);
        $this->assertSame(404, $this->gate('/owner/operators', 'POST'));
        $this->assertSame(404, $this->gate('/owner/operators/12/permissions', 'POST', ['_method' => 'PUT']));
    }

    public function test_a_failing_database_probe_closes_the_mutations(): void
    {
        $this->probe(new \RuntimeException('no database'));
        $this->assertSame(404, $this->gate('/owner/operators', 'POST'));
    }

    public function test_the_pilot_profile_override_is_unchanged(): void
    {
        $this->probe();
        // Pilot off: its profile form override stays closed although the owner registry is open.
        $this->assertSame(404, $this->gate('/account/profile', 'POST', ['_method' => 'PUT']));
        config(['marketing_release.production_pilot_enabled' => true, 'marketing_release.production_pilot_emails' => ['pilot@example.com'],
            'services.stripe.secret' => 'sk_test_abc', 'services.stripe.key' => 'pk_test_abc', 'services.stripe.allow_live_mode' => false,
            'services.stripe.mode' => 'test', 'services.stripe.webhook_secret' => 'whsec_abc']);
        $this->assertSame(204, $this->gate('/account/profile', 'POST', ['_method' => 'PUT']));
        // The pilot override does not open the owner form, and the owner override does not open any account path.
        config(['marketing_release.production_owner_mutations' => null]);
        $this->assertSame(404, $this->gate('/owner/operators/12/permissions', 'POST', ['_method' => 'PUT']));
        $this->assertSame(404, $this->gate('/account/websites', 'POST', ['_method' => 'DELETE']));
    }

    public function test_the_real_config_default_keeps_every_owner_mutation_closed(): void
    {
        $config = $this->loadConfig([]);
        $this->assertNull($config['production_owner_mutations']);
        $this->assertSame([], ProductionOwnerMutations::parse($config['production_owner_mutations']));
        $shipped = $this->loadConfig(['PRODUCTION_OWNER_MUTATIONS' => '']);
        $this->assertSame('', $shipped['production_owner_mutations']);
        $this->assertSame('operators_manage', $this->loadConfig(['PRODUCTION_OWNER_MUTATIONS' => 'operators_manage'])['production_owner_mutations']);

        // .env.example ships the empty value.
        $this->assertMatchesRegularExpression('/^PRODUCTION_OWNER_MUTATIONS=$/m', (string) file_get_contents(base_path('.env.example')));
    }

    public function test_the_parser_is_strict(): void
    {
        $this->assertSame([], ProductionOwnerMutations::parse(null));
        $this->assertSame([], ProductionOwnerMutations::parse(''));
        $this->assertSame(['operators_manage'], ProductionOwnerMutations::parse('operators_manage'));
        $this->assertSame(['a', 'b'], ProductionOwnerMutations::parse('a,b'));
        foreach ([' operators_manage', 'operators_manage ', 'Operators_manage', 'a,,b', 'a,a', ',', 'a-b', true, false, 0, ['a']] as $malformed) {
            $this->assertNull(ProductionOwnerMutations::parse($malformed), var_export($malformed, true));
        }
    }

    /** @param array<string, string> $values */
    private function loadConfig(array $values): array
    {
        $names = array_unique([...array_keys($values), 'PRODUCTION_OWNER_MUTATIONS']);
        $previous = [];
        foreach ($names as $name) {
            $previous[$name] = [$_ENV[$name] ?? null, $_SERVER[$name] ?? null, getenv($name)];
            unset($_ENV[$name], $_SERVER[$name]);
            putenv($name);
            if (array_key_exists($name, $values)) {
                putenv($name.'='.$values[$name]);
                $_ENV[$name] = $_SERVER[$name] = $values[$name];
            }
        }
        try {
            return require config_path('marketing_release.php');
        } finally {
            foreach ($previous as $name => [$env, $server, $put]) {
                unset($_ENV[$name], $_SERVER[$name]);
                putenv($put === false ? $name : $name.'='.$put);
                if ($env !== null) {
                    $_ENV[$name] = $env;
                }
                if ($server !== null) {
                    $_SERVER[$name] = $server;
                }
            }
        }
    }
}
