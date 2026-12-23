<?php

namespace Tests\Feature;

use App\Http\Middleware\MarketingOnlyReleaseGate;
use App\Owner\IntegrationCredentials;
use App\Owner\OwnerSettings;
use App\Release\ProductionOwnerMutations;
use App\Release\ProductionOwnerProfile;
use App\Release\ProductionOwnerSurfaces;
use Illuminate\Contracts\Routing\ResponseFactory;
use Illuminate\Http\Request;
use Illuminate\Routing\Route;
use Illuminate\Support\Facades\DB;
use Mockery;
use Symfony\Component\HttpFoundation\Request as SymfonyRequest;
use Tests\TestCase;

/**
 * The named Owner Admin read surfaces and write names on the production_owner profile, tested at the enforcing global
 * release gate (the same method as ProductionOwnerMutationsTest, whose classification lists this file reuses). The real
 * pages behind the gate are tested in Tests\Feature\Owner\ProductionOwnerAdminSurfacesTest.
 *
 * Nothing here is open by default: each name has to be listed in PRODUCTION_OWNER_SURFACES or PRODUCTION_OWNER_MUTATIONS.
 */
class ProductionOwnerSurfaceGatesTest extends TestCase
{
    /** Surface name => the owner GET route URIs it opens (and nothing else). */
    private const READS = [
        'pricing_read' => ['owner/pricing', 'owner/pricing/prices/{price}', 'owner/pricing/stripe-catalogue', 'owner/pricing/stripe-catalogue/{operation}'],
        'coupons_read' => ['owner/coupons', 'owner/coupons/create', 'owner/coupons/{coupon}'],
        'offers_read' => ['owner/offers', 'owner/offers/create', 'owner/offers/{offer}'],
        'billing_read' => ['owner/billing/invoice-intents', 'owner/billing/invoice-intents/{invoiceIntent}', 'owner/billing/markers', 'owner/billing/invoice-data', 'owner/billing/eu-sales', 'owner/billing/revenue-watch'],
        'content_read' => ['owner/content', 'owner/content/{section}/{locale}', 'owner/preview/{locale}'],
        'seo_read' => ['owner/seo', 'owner/seo/{section}/{locale}'],
        'system_read' => ['owner/system'],
        'monitoring_read' => ['owner/monitoring'],
        'notifications_read' => ['owner/notifications/alerts', 'owner/notifications/preferences', 'owner/notifications/settings', 'owner/notifications/manifest.webmanifest', 'owner/notifications/sw.js', 'owner/notifications/icons/{file}'],
        'platform_updates_read' => ['owner/system/platform-updates', 'owner/system/platform-updates/advisories/{advisory}'],
        'privacy_read' => ['owner/privacy-requests', 'owner/privacy-requests/closure', 'owner/privacy-requests/{privacyRequest}', 'owner/privacy-requests/{privacyRequest}/execution-plans/{plan}', 'owner/settings/privacy-retention'],
        'legal_read' => ['owner/legal-documents', 'owner/legal-documents/{legalDocument}/edit'],
        'settings_read' => ['owner/settings', 'owner/settings/{section?}'],
        'integrations_read' => ['owner/integrations'],
    ];

    /** The surfaces and GET routes that existed before this change. */
    private const OLD_READS = [
        'dashboard' => ['owner'],
        'customers_read' => ['owner/customers', 'owner/customers/{customer}', 'owner/withdrawals'],
        'websites_read' => ['owner/websites', 'owner/websites/{website}'],
        'operators_read' => ['owner/operators', 'owner/operators/{operatorUser}'],
    ];

    /** Owner GET routes behind no surface: sign-in steps, or a page that calls out, or outside the menu. */
    private const CLOSED_READS = [
        'owner/login', 'owner/mfa', 'owner/mfa/setup', 'owner/mfa/recovery-codes', // sign-in, always part of the profile
        'owner/infrastructure/platform-backups', // looks up the newest backup object in S3
        'owner/dns/cloudflare', 'owner/dns/cloudflare/zones/{zone}', 'owner/dns/cloudflare/infrastructure', // Cloudflare API
        'owner/billing/m11-lifecycle-validation', 'owner/billing/synthetic-szamlazz-test', 'owner/billing/synthetic-szamlazz-test/{run}/pdf',
        'owner/backup-policies', 'owner/backup-policies/previews/{preview}', 'owner/vat-verifications', 'owner/websites/{website}/connector-package',
    ];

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
            'marketing_release.production_owner_mutations' => null,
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
        $this->probe();
    }

    /** What the live database probe answers; a test may replace it (the mock reads it on every request). */
    private object $probeRow;

    private function probe(): void
    {
        $this->probeRow = (object) ['server_uuid' => 'production-uuid', 'database_name' => 'wpcg_prod_main', 'server_port' => 3308];
        $connection = Mockery::mock();
        $connection->shouldReceive('selectOne')->with('SELECT @@server_uuid AS server_uuid, DATABASE() AS database_name, @@port AS server_port')
            ->andReturnUsing(fn () => $this->probeRow);
        DB::shouldReceive('connection')->with('mysql')->andReturn($connection);
    }

    private function gate(string $path, string $method = 'GET', array $parameters = [], array $server = []): int
    {
        // The credential form is only open for an allowed id: send one unless the case says otherwise ('_noid').
        if ($method === 'POST' && $path === '/owner/integrations' && ! array_key_exists('id', $parameters) && ! array_key_exists('_noid', $parameters)) {
            $parameters['id'] = ProductionOwnerMutations::INTEGRATION_CREDENTIAL_IDS[0];
        }
        unset($parameters['_noid']);
        $scheme = ($server['HTTPS'] ?? 'on') === 'off' ? 'http' : 'https';
        $request = Request::create($scheme.'://'.($server['HTTP_HOST'] ?? 'wpcaregrid.com').$path, $method, $parameters, server: array_merge([
            'REMOTE_ADDR' => '203.0.113.10', 'HTTP_HOST' => 'wpcaregrid.com', 'HTTPS' => 'on',
        ], $server));

        return (new MarketingOnlyReleaseGate(false))->handle($request, fn () => response('', 204))->getStatusCode();
    }

    /** A concrete, valid-looking path for a route URI (see ProductionOwnerMutationsTest::concrete). */
    private static function concrete(string $uri): string
    {
        $n = 0;
        $path = preg_replace_callback('~\{([^}?]+)(\?)?\}~', static function (array $match) use (&$n, $uri): string {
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
        }, $uri);

        return '/'.ltrim((string) $path, '/');
    }

    /** @return list<string> every owner route URI, with an optional parameter also listed without it */
    private static function ownerUris(): array
    {
        $uris = [];
        /** @var Route $route */
        foreach (app('router')->getRoutes() as $route) {
            if ($route->uri() === 'owner' || str_starts_with($route->uri(), 'owner/')) {
                $uris[] = $route->uri();
                if (str_contains($route->uri(), '?}')) {
                    $uris[] = rtrim(preg_replace('~/\{[^}]+\?\}~', '', $route->uri()), '/');
                }
            }
        }

        return array_values(array_unique($uris));
    }

    /**
     * Every owner route × every method, plus every POST with a _method override: "label" => [path, method, parameters].
     *
     * @return array<string, array{0: string, 1: string, 2: array<string, string>}>
     */
    private static function cases(): array
    {
        $cases = [];
        foreach (self::ownerUris() as $uri) {
            $path = self::concrete($uri);
            foreach (self::METHODS as $method) {
                $cases["{$method} {$path}"] = [$path, $method, []];
            }
            foreach (['PUT', 'PATCH', 'DELETE'] as $override) {
                $cases["POST _method={$override} {$path}"] = [$path, 'POST', ['_method' => $override]];
            }
        }

        return $cases;
    }

    /** @return list<string> */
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

    /** @param list<string> $uris @return list<string> */
    private static function readLabels(array $uris): array
    {
        $labels = [];
        foreach ($uris as $uri) {
            foreach (['GET', 'HEAD'] as $method) {
                $labels[] = "{$method} ".self::concrete($uri);
            }
        }

        return $labels;
    }

    /** @return list<string> the labels one mutation name opens, from the shared classification */
    private static function writeLabels(string $name): array
    {
        $labels = [];
        foreach (ProductionOwnerMutationsTest::OPENABLE as $key => $owner) {
            if ($owner !== $name) {
                continue;
            }
            [$method, $uri] = explode(' ', $key, 2);
            $labels[] = $method === 'PUT' ? 'POST _method=PUT '.self::concrete($uri) : 'POST '.self::concrete($uri);
        }

        return $labels;
    }

    /** @return list<string> every mutation name this change adds */
    private static function newWriteNames(): array
    {
        return array_values(array_diff(array_keys(ProductionOwnerMutations::MUTATIONS), ['operators_manage']));
    }

    // (a) nothing is open unless named ---------------------------------------------------------------------------

    public function test_without_the_variables_every_new_read_and_write_is_the_same_empty_404(): void
    {
        $newReads = array_merge(...array_values(self::READS));
        foreach ([ProductionOwnerSurfaces::DEFAULT, ProductionOwnerSurfaces::parse(null), ProductionOwnerSurfaces::parse('')] as $surfaces) {
            config(['marketing_release.production_owner_surfaces' => $surfaces]);
            foreach ([null, ''] as $mutations) {
                config(['marketing_release.production_owner_mutations' => $mutations]);
                foreach (self::cases() as $label => [$path, $method, $parameters]) {
                    if ($path === '/owner' || str_starts_with($path, '/owner/login') || str_starts_with($path, '/owner/mfa') || $path === '/owner/logout') {
                        continue; // the dashboard (default surface) and the sign-in steps are part of the profile
                    }
                    $this->assertSame(404, $this->gate($path, $method, $parameters), json_encode($surfaces).' '.$label);
                }
            }
        }
        $this->assertNotEmpty($newReads);
        config(['marketing_release.production_owner_surfaces' => ProductionOwnerSurfaces::DEFAULT, 'marketing_release.production_owner_mutations' => null]);
        // The default is exactly the dashboard: the registry and the new surfaces add nothing to what is open today.
        $this->assertSame(['dashboard'], app(ProductionOwnerSurfaces::class)->enabled());
        $this->assertSame([], app(ProductionOwnerMutations::class)->enabled());
    }

    public function test_the_classification_covers_every_owner_get_route(): void
    {
        $actual = [];
        /** @var Route $route */
        foreach (app('router')->getRoutes() as $route) {
            if (($route->uri() === 'owner' || str_starts_with($route->uri(), 'owner/')) && in_array('GET', $route->methods(), true)) {
                $actual[] = $route->uri();
            }
        }
        // 'owner/settings' (no section) is the optional-parameter route of owner/settings/{section?}.
        $classified = array_diff([...array_merge(...array_values(self::READS)), ...array_merge(...array_values(self::OLD_READS)), ...self::CLOSED_READS], ['owner/settings']);
        sort($actual);
        $classified = array_values(array_unique($classified));
        sort($classified);
        $this->assertSame($actual, $classified, 'a new owner GET route must be classified here (and stays a 404 until a surface names it)');

        $this->assertSame(
            [...array_keys(self::OLD_READS), ...array_keys(self::READS)],
            array_keys(ProductionOwnerSurfaces::SURFACES),
        );
        // Pages that call out to a third party on a plain GET have no surface at all.
        foreach (['platform_backups_read', 'dns_read', 'platform_backups', 'dns'] as $name) {
            $this->assertArrayNotHasKey($name, ProductionOwnerSurfaces::SURFACES);
        }
    }

    // (b) a name opens exactly its routes ------------------------------------------------------------------------

    public function test_each_read_surface_opens_exactly_its_routes_for_get_and_head(): void
    {
        config(['marketing_release.production_owner_surfaces' => ['dashboard']]);
        $closed = $this->openCases();
        foreach (self::READS as $name => $uris) {
            config(['marketing_release.production_owner_surfaces' => ['dashboard', $name]]);
            $open = $this->openCases();
            $this->assertSame([], array_values(array_diff($closed, $open)), "{$name}: opening closes nothing");
            $expected = self::readLabels($uris);
            sort($expected);
            $this->assertSame($expected, array_values(array_diff($open, $closed)), "{$name}: exactly its pages, GET and HEAD only");
        }
    }

    public function test_each_write_name_opens_exactly_its_routes(): void
    {
        config(['marketing_release.production_owner_mutations' => null]);
        $closed = $this->openCases();
        $this->assertNotSame([], self::newWriteNames());
        foreach (self::newWriteNames() as $name) {
            config(['marketing_release.production_owner_mutations' => $name]);
            $open = $this->openCases();
            $this->assertSame([], array_values(array_diff($closed, $open)), "{$name}: opening closes nothing");
            $expected = self::writeLabels($name);
            $this->assertNotSame([], $expected, $name);
            sort($expected);
            $this->assertSame($expected, array_values(array_diff($open, $closed)), "{$name}: exactly its POST/PUT routes");
        }
        // Every name in the registry is classified, and every classified owner mutation is claimed by exactly one name.
        $this->assertSame([], array_values(array_diff(array_values(ProductionOwnerMutationsTest::OPENABLE), array_keys(ProductionOwnerMutations::MUTATIONS))));
    }

    public function test_everything_open_at_once_still_leaves_every_excluded_route_closed(): void
    {
        config([
            'marketing_release.production_owner_surfaces' => array_keys(ProductionOwnerSurfaces::SURFACES),
            'marketing_release.production_owner_mutations' => implode(',', array_keys(ProductionOwnerMutations::MUTATIONS)),
        ]);
        foreach (ProductionOwnerMutationsTest::NEEDS_DECISION as $key) {
            [$method, $uri] = explode(' ', $key, 2);
            $path = self::concrete($uri);
            $parameters = $method === 'PUT' ? ['_method' => 'PUT'] : [];
            $this->assertSame(404, $this->gate($path, $method === 'PUT' ? 'POST' : $method, $parameters), $key);
            $this->assertSame(404, $this->gate($path, $method), "{$key} (real method)");
        }
        foreach (self::CLOSED_READS as $uri) {
            if (str_starts_with($uri, 'owner/login') || str_starts_with($uri, 'owner/mfa')) {
                continue;
            }
            $this->assertSame(404, $this->gate(self::concrete($uri)), $uri);
        }
        // Whole-set check: what is open is exactly the union of the named routes (plus the sign-in steps).
        $expected = [];
        foreach (array_merge(self::OLD_READS, self::READS) as $uris) {
            array_push($expected, ...self::readLabels($uris));
        }
        foreach (array_keys(ProductionOwnerMutations::MUTATIONS) as $name) {
            array_push($expected, ...self::writeLabels($name));
        }
        $open = array_values(array_filter($this->openCases(), static fn (string $label): bool => ! preg_match('~ /owner/(login|mfa|mfa/setup|mfa/recovery-codes|logout)$~', $label)));
        $expected = array_values(array_unique($expected));
        sort($expected);
        $this->assertSame($expected, $open);
    }

    public function test_methods_overrides_and_malformed_paths_never_open_anything_extra(): void
    {
        config([
            'marketing_release.production_owner_surfaces' => array_keys(ProductionOwnerSurfaces::SURFACES),
            'marketing_release.production_owner_mutations' => implode(',', array_keys(ProductionOwnerMutations::MUTATIONS)),
        ]);
        $uuid = '123e4567-e89b-42d3-a456-000000000001';

        // Reads: only GET/HEAD; no write method, no override on a read path.
        foreach (['/owner/pricing', '/owner/coupons/SPRING25', '/owner/billing/markers', '/owner/integrations', '/owner/system', '/owner/monitoring', '/owner/legal-documents'] as $path) {
            $this->assertSame(204, $this->gate($path), $path);
            foreach (['PATCH', 'DELETE', 'OPTIONS'] as $method) {
                $this->assertSame(404, $this->gate($path, $method), "{$method} {$path}");
            }
            foreach (['PATCH', 'DELETE'] as $override) {
                $this->assertSame(404, $this->gate($path, 'POST', ['_method' => $override]), "_method={$override} {$path}");
            }
            $this->assertSame(404, $this->gate($path, 'GET', server: ['HTTP_X_HTTP_METHOD_OVERRIDE' => 'DELETE']), "header override {$path}");
        }
        // Writes: POST exactly; PUT only as the browser form override.
        foreach (['/owner/integrations', '/owner/monitoring/maintenance', '/owner/offers', '/owner/legal-documents', "/owner/billing/markers/{$uuid}/resolve"] as $path) {
            $this->assertSame(204, $this->gate($path, 'POST'), $path);
            foreach (['PUT', 'PATCH', 'DELETE'] as $method) {
                $this->assertSame(404, $this->gate($path, $method), "{$method} {$path}");
            }
            foreach (['PUT', 'PATCH', 'DELETE'] as $override) {
                $this->assertSame(404, $this->gate($path, 'POST', ['_method' => $override]), "_method={$override} {$path}");
            }
        }
        foreach (['/owner/pricing/prices/wordpress.basic.monthly.hu', '/owner/coupons/SPRING25', "/owner/offers/{$uuid}", '/owner/content/home.hero/en', '/owner/seo/seo.home/hu', '/owner/legal-documents/5', '/owner/settings/general'] as $path) {
            $this->assertSame(204, $this->gate($path, 'POST', ['_method' => 'PUT']), $path);
            $this->assertSame(404, $this->gate($path, 'PUT'), "real PUT {$path}");
            $this->assertSame(404, $this->gate($path, 'POST'), "plain POST {$path}");
            $this->assertSame(404, $this->gate($path.'?_method=PUT', 'POST'), "query override {$path}");
            $this->assertSame(404, $this->gate($path, 'POST', ['_method' => 'PUT'], ['HTTP_X_HTTP_METHOD_OVERRIDE' => 'PUT']), "header override {$path}");
            $this->assertSame(404, $this->gate($path, 'POST', ['_method' => 'DELETE']), "_method=DELETE {$path}");
            $this->assertSame(404, $this->gate($path, 'DELETE'), "DELETE {$path}");
        }

        // Neighbouring routes, siblings and malformed identifiers stay closed.
        foreach ([
            // pricing
            '/owner/pricing/', '/owner/pricing/prices/wordpress.basic.monthly', '/owner/pricing/prices/wordpress.basic.monthly.hu.extra', '/owner/pricing/prices/Wordpress.basic.monthly.hu',
            '/owner/pricing/prices/wordpress.basic.monthly.hu/publish', '/owner/pricing/verify-stripe', '/owner/pricing/stripe-catalogue/preview', '/owner/pricing/stripe-catalogue/short',
            '/owner/pricing/stripe-catalogue/01ARZ3NDEKTSV4RRFFQ69G5FAV/apply', '/owner/pricing/stripe-catalogue/01ARZ3NDEKTSV4RRFFQ69G5FAI', '/owner/pricing/stripe-catalogue/products/wordpress',
            // coupons and offers
            '/owner/coupons/ab', '/owner/coupons/SPRING25/activate', '/owner/coupons/SPRING25/deactivate', '/owner/coupons/SPRING 25', '/owner/coupons/'.str_repeat('A', 33),
            '/owner/offers/not-a-uuid', "/owner/offers/{$uuid}/send", "/owner/offers/{$uuid}/cancel", "/owner/offers/{$uuid}/edit",
            // billing
            '/owner/billing/invoice-intents/0', '/owner/billing/invoice-intents/012', '/owner/billing/invoice-intents/abc', '/owner/billing/invoice-intents/7/reconcile',
            '/owner/billing/invoice-intents/7/tax-review/abc/approve', '/owner/billing/markers/not-a-uuid/resolve', "/owner/billing/markers/{$uuid}", '/owner/billing/m11-lifecycle-validation',
            '/owner/billing/synthetic-szamlazz-test', '/owner/billing/synthetic-szamlazz-test/'.$uuid.'/submit',
            // content and seo
            '/owner/content/Home.hero/en', '/owner/content/home.hero/eng', '/owner/content/home.hero/EN', '/owner/content/home.hero', '/owner/content/home.hero/en/publish',
            '/owner/content/home..hero/en', '/owner/content/../seo/en', '/owner/seo/seo.home', '/owner/preview/english',
            // system and platform
            '/owner/system/', '/owner/system/platform-updates/check', '/owner/system/platform-updates/advisories/abc', '/owner/system/platform-updates/advisories/0',
            '/owner/infrastructure/platform-backups', '/owner/infrastructure/platform-backups/run', '/owner/infrastructure/platform-backups/settings', '/owner/infrastructure/platform-backups/test-connection',
            // privacy, legal, settings, integrations, dns
            '/owner/privacy-requests/not-a-uuid', "/owner/privacy-requests/{$uuid}/execution-plans/abc", "/owner/privacy-requests/{$uuid}/execution-plans/7/approve",
            '/owner/settings/unknown', '/owner/settings/backups/x', '/owner/settings/mail/test', '/owner/settings/privacy-retention/RET-1/draft', '/owner/settings/privacy-retention/ret-07/draft',
            '/owner/settings/privacy-retention/RET-07/delete', '/owner/legal-documents/abc/edit', '/owner/legal-documents/0/approve', '/owner/legal-documents/07/publish',
            '/owner/integrations/abc', '/owner/integrations/ai/openai/health', '/owner/integrations/', '/owner/dns/cloudflare', '/owner/dns/cloudflare/records/apply', '/owner/dns/cloudflare/zones/'.$uuid,
            '/OWNER/pricing', '/owner/Pricing', '/owner//pricing', '/owner/pricing/%2e%2e/coupons', '/owner/pricing/prices/wordpress%2Ebasic.monthly.hu',
        ] as $path) {
            foreach (['GET', 'HEAD', 'POST'] as $method) {
                // Only the exact opened paths answer; the list above holds none of them.
                $this->assertSame(404, $this->gate($path, $method), "{$method} {$path}");
            }
            $this->assertSame(404, $this->gate($path, 'POST', ['_method' => 'PUT']), "override {$path}");
            $this->assertSame(404, $this->gate($path, 'DELETE'), "DELETE {$path}");
        }
    }

    public function test_settings_sections_follow_the_owner_settings_groups(): void
    {
        config([
            'marketing_release.production_owner_surfaces' => ['dashboard', 'settings_read'],
            'marketing_release.production_owner_mutations' => 'settings_manage',
        ]);
        foreach (OwnerSettings::GROUPS as $group) {
            $this->assertSame(204, $this->gate("/owner/settings/{$group}"), "read {$group}");
            // Backups settings are read-only in the controller and in the gate.
            // backups is read-only in the controller; mail is a separate decision (it re-points every outgoing message).
            $this->assertSame(in_array($group, ['backups', 'mail'], true) ? 404 : 204, $this->gate("/owner/settings/{$group}", 'POST', ['_method' => 'PUT']), "write {$group}");
        }
        $this->assertSame(204, $this->gate('/owner/settings'));
        $this->assertSame(404, $this->gate('/owner/settings/unknown'));
        $this->assertSame(404, $this->gate('/owner/settings/unknown', 'POST', ['_method' => 'PUT']));
    }

    public function test_the_credential_form_opens_for_a_fixed_id_allowlist_only(): void
    {
        config(['marketing_release.production_owner_mutations' => 'integrations_manage']);
        $this->assertSame(['wordfence_feed', 'stripe_publishable', 'stripe_secret', 'stripe_webhook'], ProductionOwnerMutations::INTEGRATION_CREDENTIAL_IDS, 'widening this list needs its own review');
        foreach (ProductionOwnerMutations::INTEGRATION_CREDENTIAL_IDS as $id) {
            $this->assertSame(204, $this->gate('/owner/integrations', 'POST', ['id' => $id, 'value' => 'x']), $id);
            $this->assertSame(204, $this->gate('/owner/integrations', 'POST', ['id' => $id]), $id.' without a value (the controller validates it)');
        }

        // Every other credential id the page can store stays closed (S3 and SSE-C, mail, invoicing, AI, Cloudflare).
        $ids = array_keys(IntegrationCredentials::FIELDS);
        $this->assertContains('s3_sse_c', $ids);
        $this->assertContains('stripe_webhook', $ids);
        $this->assertEqualsCanonicalizing(ProductionOwnerMutations::INTEGRATION_CREDENTIAL_IDS, array_values(array_intersect($ids, ProductionOwnerMutations::INTEGRATION_CREDENTIAL_IDS)), 'every allowed id is a real credential field');
        foreach (array_diff($ids, ProductionOwnerMutations::INTEGRATION_CREDENTIAL_IDS) as $id) {
            $this->assertSame(404, $this->gate('/owner/integrations', 'POST', ['id' => $id, 'value' => 'x']), $id);
        }
        // An independent, hardcoded list of credential ids that must stay closed, so widening INTEGRATION_CREDENTIAL_IDS together
        // with the pinned list above is not enough to pass: these need their own decision.
        foreach (['s3_access', 's3_secret', 's3_sse_c', 'platform_backup_s3_access_key', 'platform_backup_s3_secret_key', 'ses_access', 'ses_secret', 'smtp_password', 'postmark', 'resend',
            'szamlazz_agent', 'cloudflare_api_token', 'ai_openai_api_key', 'ai_anthropic_api_key', 'ai_google_gemini_api_key'] as $id) {
            $this->assertNotContains($id, ProductionOwnerMutations::INTEGRATION_CREDENTIAL_IDS, $id);
            $this->assertSame(404, $this->gate('/owner/integrations', 'POST', ['id' => $id, 'value' => 'x']), 'closed '.$id);
        }
        // Stripe near-misses: other case, padding, separators, an id list and a prefix or suffix of an allowed id are not an id.
        foreach (['Stripe_Secret', 'STRIPE_SECRET', ' stripe_secret', 'stripe_secret ', "stripe_secret\n", "stripe_secret\0", 'stripe_secret,stripe_webhook', 'stripe_secret,s3_sse_c',
            'stripe_secret2', 'stripe_secret_', 'stripe', 'stripe_', 'stripe_key', 'stripe_publishable_key', 'stripe_webhook_secret', 'stripe-secret', 'stripe.secret', 'STRIPE_WEBHOOK', 'stripe_webhook ',
            "stripe_publishable\t", 'Stripe_Publishable', 'strıpe_secret'] as $id) {
            $this->assertSame(404, $this->gate('/owner/integrations', 'POST', ['id' => $id, 'value' => 'x']), 'near miss '.json_encode($id));
        }
        $this->assertSame(404, $this->gate('/owner/integrations', 'POST', ['id' => ['stripe_secret'], 'value' => 'x']), 'array id');
        $this->assertSame(404, $this->gate('/owner/integrations', 'POST', ['id' => ['stripe_secret', 's3_secret'], 'value' => 'x']), 'array with a closed id');
        $this->assertSame(404, $this->gate('/owner/integrations?id=stripe_secret', 'POST', ['_noid' => 1, 'value' => 'x']), 'Stripe id only in the query string');
        $this->assertSame(404, $this->gate('/owner/integrations?id=s3_secret', 'POST', ['id' => 'stripe_secret']), 'a second id in the query string');
        // No DELETE (clearing a key), no form DELETE, no real PUT, not the id in the path, and not the AI health check.
        foreach (['stripe_publishable', 'stripe_secret', 'stripe_webhook'] as $id) {
            $this->assertSame(404, $this->gate('/owner/integrations/'.$id, 'DELETE'), 'DELETE '.$id);
            $this->assertSame(404, $this->gate('/owner/integrations/'.$id, 'POST', ['_method' => 'DELETE']), 'form DELETE '.$id);
            $this->assertSame(404, $this->gate('/owner/integrations/'.$id, 'POST', ['value' => 'x']), 'id in the path '.$id);
            $this->assertSame(404, $this->gate('/owner/integrations', 'PUT', ['id' => $id, 'value' => 'x']), 'real PUT '.$id);
            $this->assertSame(404, $this->gate('/owner/integrations', 'POST', ['id' => $id, 'value' => 'x', '_method' => 'DELETE']), 'DELETE override on the form '.$id);
        }
        $this->assertSame(404, $this->gate('/owner/integrations/ai/openai/health', 'POST'), 'AI health check');
        // Fail closed: missing, empty, unknown, array, other case, padded, near-miss, JSON, query-string id.
        foreach ([
            ['_noid' => 1, 'value' => 'x'], ['id' => '', 'value' => 'x'], ['id' => 'unknown', 'value' => 'x'], ['id' => ['wordfence_feed'], 'value' => 'x'],
            ['id' => ['wordfence_feed', 's3_sse_c']], ['id' => ['s3_sse_c', 'wordfence_feed']], ['id' => 'Wordfence_feed'], ['id' => 'WORDFENCE_FEED'], ['id' => ' wordfence_feed'],
            ['id' => 'wordfence_feed '], ['id' => "wordfence_feed\n"], ['id' => 'wordfence_feed,s3_sse_c'], ['id' => 'wordfence_feed2'], ['id' => 'wordfence'], ['id' => 0], ['id' => true],
        ] as $i => $parameters) {
            $this->assertSame(404, $this->gate('/owner/integrations', 'POST', $parameters), 'case '.$i);
        }
        $this->assertSame(404, $this->gate('/owner/integrations?id=wordfence_feed', 'POST', ['_noid' => 1, 'value' => 'x']), 'id only in the query string');
        $this->assertSame(404, $this->gate('/owner/integrations?id=s3_sse_c', 'POST', ['id' => 'wordfence_feed']), 'a second id in the query string');
        // A JSON body: built the way the real kernel builds it (Request::createFromBase replaces the request bag with the
        // decoded JSON), so the bag does hold an allowed id and only the Content-Type check closes it.
        foreach (['application/json', 'application/json; charset=utf-8', 'application/vnd.api+json', 'text/plain', ''] as $contentType) {
            $server = ['REMOTE_ADDR' => '203.0.113.10', 'HTTP_HOST' => 'wpcaregrid.com', 'HTTPS' => 'on', 'CONTENT_TYPE' => $contentType];
            foreach (['wordfence_feed', 'stripe_secret'] as $id) {
                $json = Request::createFromBase(SymfonyRequest::create('https://wpcaregrid.com/owner/integrations', 'POST', server: $server, content: json_encode(['id' => $id, 'value' => 'x'])));
                if (str_contains($contentType, 'json')) {
                    $this->assertSame($id, $json->request->all()['id'] ?? null, 'the real request path puts the JSON id in the form bag');
                }
                $this->assertSame(404, (new MarketingOnlyReleaseGate(false))->handle($json, fn () => response('', 204))->getStatusCode(), 'JSON body '.$contentType.' '.$id);
            }
        }
        // The same request as a real form passes.
        $form = Request::createFromBase(SymfonyRequest::create('https://wpcaregrid.com/owner/integrations', 'POST', ['id' => 'stripe_secret', 'value' => 'x'], server: ['REMOTE_ADDR' => '203.0.113.10', 'HTTP_HOST' => 'wpcaregrid.com', 'HTTPS' => 'on']));
        $this->assertSame(204, (new MarketingOnlyReleaseGate(false))->handle($form, fn () => response('', 204))->getStatusCode(), 'urlencoded form');
        // The allowlist applies to the credential form only: the other open paths do not read an id.
        config(['marketing_release.production_owner_mutations' => 'monitoring_manage']);
        $this->assertSame(404, $this->gate('/owner/integrations', 'POST'), 'the name is not open');
    }

    // (c) a bad list closes everything --------------------------------------------------------------------------

    public function test_a_malformed_or_unknown_list_closes_every_owner_mutation_including_the_new_names(): void
    {
        $all = implode(',', array_keys(ProductionOwnerMutations::MUTATIONS));
        $paths = [];
        foreach (ProductionOwnerMutationsTest::OPENABLE as $key => $name) {
            [$method, $uri] = explode(' ', $key, 2);
            $paths[] = [self::concrete($uri), $method === 'PUT' ? ['_method' => 'PUT'] : []];
        }
        config(['marketing_release.production_owner_mutations' => $all]);
        foreach ($paths as [$path, $parameters]) {
            $this->assertSame(204, $this->gate($path, 'POST', $parameters), "{$path} opens with the complete valid list");
        }
        foreach ([
            $all.',', ','.$all, $all.',unknown', $all.',platform_updates_manage', $all.',platform_backups_manage', $all.',dns_manage', $all.',pricing_publish', $all.',coupons_create',
            $all.',pricing_manage', ' '.$all, $all.' ', strtoupper($all), str_replace(',', ', ', $all), str_replace(',', ';', $all), 'pricing_manage,Coupons_manage',
            'pricing_manage,pricing_manage', 'integrations_manage,', 'all', '*', 'true', '1',
        ] as $raw) {
            config(['marketing_release.production_owner_mutations' => $raw]);
            $this->assertSame([], app(ProductionOwnerMutations::class)->enabled(), $raw);
            foreach ($paths as [$path, $parameters]) {
                $this->assertSame(404, $this->gate($path, 'POST', $parameters), "{$raw} {$path}");
            }
        }
        foreach ([true, false, 1, ['pricing_manage']] as $raw) {
            config(['marketing_release.production_owner_mutations' => $raw]);
            $this->assertSame(404, $this->gate('/owner/integrations', 'POST'), var_export($raw, true));
        }
    }

    public function test_unknown_or_malformed_surface_lists_open_no_new_page(): void
    {
        foreach ([[], 'pricing_read', ['Pricing_read'], ['pricing'], ['platform_backups_read', 'dns_read', 'all', '*'], null, [1, false]] as $value) {
            config(['marketing_release.production_owner_surfaces' => $value]);
            foreach (array_merge(...array_values(self::READS)) as $uri) {
                $this->assertSame(404, $this->gate(self::concrete($uri)), var_export($value, true).' '.$uri);
            }
        }
        $this->assertSame(['pricing_read', 'settings_read'], ProductionOwnerSurfaces::parse(' Pricing_Read , settings_read,,'));
        config(['marketing_release.production_owner_surfaces' => ProductionOwnerSurfaces::parse('pricing_read,nonsense,dns_read')]);
        $this->assertSame(['pricing_read'], app(ProductionOwnerSurfaces::class)->enabled());
    }

    // (e) identity checks are untouched --------------------------------------------------------------------------

    public function test_the_gate_identity_checks_apply_to_every_new_name(): void
    {
        config([
            'marketing_release.production_owner_surfaces' => array_keys(ProductionOwnerSurfaces::SURFACES),
            'marketing_release.production_owner_mutations' => implode(',', array_keys(ProductionOwnerMutations::MUTATIONS)),
        ]);
        $read = '/owner/pricing';
        $write = '/owner/integrations';
        $this->assertSame(204, $this->gate($read));
        $this->assertSame(204, $this->gate($write, 'POST'));
        foreach ([['HTTP_HOST' => 'staging-next.wpcaregrid.com'], ['HTTP_X_FORWARDED_FOR' => '203.0.113.10'], ['HTTP_FORWARDED' => 'host=wpcaregrid.com'],
            ['HTTP_X_FORWARDED_HOST' => 'wpcaregrid.com'], ['HTTP_X_FORWARDED_PROTO' => 'https'], ['HTTPS' => 'off']] as $i => $server) {
            $this->assertSame(404, $this->gate($read, server: $server), "read case {$i}");
            $this->assertSame(404, $this->gate($write, 'POST', [], $server), "write case {$i}");
        }
        foreach (['marketing_release.production_owner_enabled' => false, 'marketing_release.production_owner_email' => '', 'app.debug' => true,
            'staff_mfa.required' => false, 'session.driver' => 'file', 'database.connections.mysql.port' => '3306', 'app.url' => 'https://staging-next.wpcaregrid.com'] as $key => $value) {
            $original = config($key);
            config([$key => $value]);
            $this->assertSame(404, $this->gate($read), $key);
            $this->assertSame(404, $this->gate($write, 'POST'), $key);
            config([$key => $original]);
        }
        $this->assertSame(204, $this->gate($read));
    }

    public function test_a_wrong_or_failing_database_identity_closes_every_new_name(): void
    {
        config([
            'marketing_release.production_owner_surfaces' => array_keys(ProductionOwnerSurfaces::SURFACES),
            'marketing_release.production_owner_mutations' => implode(',', array_keys(ProductionOwnerMutations::MUTATIONS)),
        ]);
        $this->probeRow = (object) ['server_uuid' => 'foreign', 'database_name' => 'wpcg_prod_main', 'server_port' => 3308];
        $this->assertSame(404, $this->gate('/owner/pricing'));
        $this->assertSame(404, $this->gate('/owner/integrations', 'POST'));
    }

    // (f) the sidebar --------------------------------------------------------------------------------------------

    public function test_navigation_shows_exactly_the_links_whose_surface_is_open(): void
    {
        $profile = app(ProductionOwnerProfile::class);
        $links = [
            'owner.dashboard' => 'dashboard', 'owner.customers.index' => 'customers_read', 'owner.withdrawals.index' => 'customers_read', 'owner.websites.index' => 'websites_read', 'owner.operators.index' => 'operators_read',
            'owner.pricing.index' => 'pricing_read', 'owner.coupons.index' => 'coupons_read', 'owner.offers.index' => 'offers_read', 'owner.billing.invoice-intents.index' => 'billing_read',
            'owner.billing.markers.index' => 'billing_read', 'owner.billing.invoice-data.index' => 'billing_read', 'owner.billing.eu-sales.index' => 'billing_read', 'owner.billing.revenue-watch' => 'billing_read', 'owner.content.index' => 'content_read', 'owner.seo.index' => 'seo_read', 'owner.system' => 'system_read',
            'owner.platform-updates.index' => 'platform_updates_read', 'owner.privacy-requests.index' => 'privacy_read', 'owner.privacy-retention.index' => 'privacy_read',
            'owner.legal-documents.index' => 'legal_read', 'owner.monitoring.index' => 'monitoring_read', 'owner.settings.index' => 'settings_read', 'owner.integrations.index' => 'integrations_read',
        ];
        // Never reachable on production, whatever is switched on: they call a third party on a plain GET.
        $neverLinked = ['owner.platform-backups.index', 'owner.dns.cloudflare.index', 'owner.billing.m11-lifecycle-validation.index', 'owner.billing.synthetic-szamlazz-test.index'];

        config(['marketing_release.production_owner_surfaces' => ['dashboard']]);
        foreach ($links as $route => $surface) {
            $this->assertSame($surface === 'dashboard', $profile->allowsNavigation($route), "{$route} with only the dashboard open");
        }
        foreach (array_unique(array_values($links)) as $open) {
            config(['marketing_release.production_owner_surfaces' => ['dashboard', $open]]);
            foreach ($links as $route => $surface) {
                $this->assertSame(in_array($surface, ['dashboard', $open], true), $profile->allowsNavigation($route), "{$route} with {$open} open");
            }
        }
        config(['marketing_release.production_owner_surfaces' => array_keys(ProductionOwnerSurfaces::SURFACES)]);
        foreach ($links as $route => $surface) {
            $this->assertTrue($profile->allowsNavigation($route), $route);
        }
        foreach ($neverLinked as $route) {
            $this->assertTrue(\Illuminate\Support\Facades\Route::has($route), $route);
            $this->assertFalse($profile->allowsNavigation($route), $route);
        }
        $this->assertFalse($profile->allowsNavigation('owner.no-such-route'));
    }
}
