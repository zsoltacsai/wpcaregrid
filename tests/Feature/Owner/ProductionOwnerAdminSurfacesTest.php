<?php

namespace Tests\Feature\Owner;

use App\Auth\Totp;
use App\Checkout\CheckoutGateway;
use App\Checkout\CheckoutUnavailable;
use App\Http\Middleware\MarketingOnlyReleaseGate;
use App\Models\AdminAuditEvent;
use App\Models\User;
use App\Owner\IntegrationCredentials;
use App\Release\ProductionOwnerMutations;
use App\Release\ProductionOwnerSurfaces;
use App\Release\ProductionPilot;
use Illuminate\Database\DatabaseManager;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Request;
use Illuminate\Log\Events\MessageLogged;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Crypt;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Event;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Mail;
use Illuminate\Testing\TestResponse;
use Mockery;
use PHPUnit\Framework\Attributes\DataProvider;
use Stripe\ApiRequestor;
use Stripe\HttpClient\ClientInterface;
use Tests\TestCase;

/**
 * The named Owner Admin read surfaces and write names on production, with the real release gate in front of every
 * request (docs/PRODUCTION_OPERATOR_CONSOLE.md, "Owner surfaces" and "Owner mutations"). Same method as
 * ProductionOwnerOperatorsManageTest: an enforcing MarketingOnlyReleaseGate with the production identity first, the
 * real application (session, owner guard, MFA, pin, abilities, throttles, audit) only when the gate lets a request through.
 * The exact path and method census is in Tests\Feature\ProductionOwnerSurfaceGatesTest.
 */
class ProductionOwnerAdminSurfacesTest extends TestCase
{
    use RefreshDatabase;

    private const OWNER = 'owner@example.com';

    private const PASSWORD = 'owner-password-1234';

    private const PINNED = 'ops@example.com';

    private const PRODUCTION_IDENTITY = [
        'database.default' => 'mysql',
        'database.connections.mysql.host' => '127.0.0.1',
        'database.connections.mysql.port' => '3308',
        'database.connections.mysql.database' => 'wpcg_prod_main',
        'database.connections.mysql.url' => null,
        'database.connections.mysql.unix_socket' => '',
        'marketing_release.enforcement_mode' => 'enforced',
    ];

    private const PROBE_SQL = 'SELECT @@server_uuid AS server_uuid, DATABASE() AS database_name, @@port AS server_port';

    protected function setUp(): void
    {
        parent::setUp();
        Mail::fake();
        Http::fake();
        // The Stripe SDK does not use Laravel's Http client: any request it tries to make fails the test.
        ApiRequestor::setHttpClient(new class implements ClientInterface
        {
            public function request($method, $absUrl, $headers, $params, $hasFile, $apiMode = 'v1', $maxNetworkRetries = null)
            {
                throw new \LogicException('Outbound Stripe request attempted: '.$method.' '.$absUrl);
            }
        });
        Request::enableHttpMethodParameterOverride();
        config([
            'marketing_release.profile' => 'production_owner',
            'marketing_release.production_owner_enabled' => true,
            'marketing_release.production_owner_email' => self::OWNER,
            'marketing_release.production_owner_db_uuid_sha256' => hash('sha256', 'production-uuid'),
            'marketing_release.production_owner_surfaces' => ProductionOwnerSurfaces::DEFAULT,
            'marketing_release.production_owner_mutations' => null,
            'marketing_release.production_pilot_enabled' => false,
            // O2 comes before P1: operators are invited while the console itself is still closed.
            'marketing_release.production_operator_console_requested' => false,
            'marketing_release.production_operator_console_enabled' => false,
            'marketing_release.production_operator_emails' => self::PINNED,
            'marketing_release.production_operator_surfaces' => null,
            'marketing_release.production_operator_session_epoch' => '0',
            'security.remediation.enabled' => false, 'admin_access.operator_full_admin' => false, 'backup.restore.enabled' => false,
            'app.env' => 'production', 'app.deployment_environment' => 'production',
            'app.url' => 'https://wpcaregrid.com', 'app.debug' => false,
            'session.secure' => true, 'session.http_only' => true, 'session.same_site' => 'lax', 'session.driver' => 'database',
            'staff_mfa.required' => true,
        ]);
    }

    protected function tearDown(): void
    {
        ApiRequestor::setHttpClient(null);
        parent::tearDown();
    }

    private function productionProbe(): DatabaseManager
    {
        $connection = Mockery::mock();
        $connection->shouldReceive('selectOne')->with(self::PROBE_SQL)
            ->andReturn((object) ['server_uuid' => 'production-uuid', 'database_name' => 'wpcg_prod_main', 'server_port' => 3308]);
        $manager = Mockery::mock(DatabaseManager::class);
        $manager->shouldReceive('connection')->with('mysql')->andReturn($connection);

        return $manager;
    }

    /**
     * One request: the enforcing production gate first, then (only if it lets the request through) the application.
     * $query is appended to the URI as given (to test a query-string method override); $server adds request headers.
     */
    private function request(string $method, string $uri, array $data = [], string $query = '', array $server = []): TestResponse
    {
        $gateRequest = Request::create('https://wpcaregrid.com'.$uri.$query, $method, $data, server: array_merge([
            'REMOTE_ADDR' => '203.0.113.10', 'HTTP_HOST' => 'wpcaregrid.com', 'HTTPS' => 'on',
        ], $server));
        $application = [];
        foreach (array_keys(self::PRODUCTION_IDENTITY) as $key) {
            $application[$key] = config($key);
        }
        $database = DB::getFacadeRoot();
        $restore = function () use ($application, $database): void {
            config($application);
            DB::swap($database);
        };
        config(self::PRODUCTION_IDENTITY);
        DB::swap($this->productionProbe());
        $inner = null;
        try {
            $response = (new MarketingOnlyReleaseGate(false))->handle($gateRequest, function () use ($method, $uri, $data, $query, $server, $restore, &$inner) {
                $restore();
                $inner = $this->call($method, $uri.$query, $data, [], [], $server);

                return $inner->baseResponse;
            });
        } finally {
            $restore();
            Auth::forgetGuards();
        }

        return $inner ?? TestResponse::fromBaseResponse($response);
    }

    private function assertClosed(TestResponse $response, string $label = ''): void
    {
        $this->assertSame(404, $response->getStatusCode(), $label);
        $this->assertSame('', $response->getContent(), $label.': the gate answers an empty 404');
    }

    /**
     * Audit data is a JSON column. MySQL's JSON type does not keep object key
     * order (it stores keys sorted by length, then bytes), SQLite keeps the
     * written order, so compare keys order-insensitively and values strictly.
     */
    private function assertAuditData(array $expected, mixed $actual): void
    {
        $this->assertIsArray($actual);
        ksort($expected);
        ksort($actual);
        $this->assertSame($expected, $actual);
    }

    /** The pinned owner signs in with the password and enrols TOTP, every step through the gate. */
    private function signInOwner(): User
    {
        $owner = User::factory()->owner()->create(['email' => self::OWNER, 'password' => self::PASSWORD]);
        $this->request('POST', '/owner/login', ['email' => self::OWNER, 'password' => self::PASSWORD])->assertRedirect(route('owner.mfa.setup'));
        $page = $this->request('GET', '/owner/mfa/setup')->assertOk()->getContent();
        $this->assertSame(1, preg_match('~data-testid="mfa-secret">([A-Z2-7 ]+)<~', $page, $match));
        $this->request('POST', '/owner/mfa/setup', ['code' => Totp::code(str_replace(' ', '', $match[1]), Totp::step(time()))])
            ->assertRedirect(route('owner.mfa.recovery'));
        $this->request('GET', '/owner')->assertOk();
        Cache::flush(); // the route throttles count the sign-in steps; each test starts its changes with a fresh budget

        return $owner;
    }

    private function openEverything(): void
    {
        config([
            'marketing_release.production_owner_surfaces' => array_keys(ProductionOwnerSurfaces::SURFACES),
            'marketing_release.production_owner_mutations' => implode(',', array_keys(ProductionOwnerMutations::MUTATIONS)),
        ]);
    }

    public function test_by_default_the_new_pages_and_changes_are_the_empty_404_and_nothing_is_written(): void
    {
        $this->signInOwner();
        foreach (['/owner/pricing', '/owner/coupons', '/owner/offers', '/owner/billing/invoice-intents', '/owner/billing/markers', '/owner/content', '/owner/seo', '/owner/system',
            '/owner/monitoring', '/owner/system/platform-updates', '/owner/privacy-requests', '/owner/legal-documents', '/owner/settings', '/owner/integrations'] as $page) {
            $this->assertClosed($this->request('GET', $page), $page);
        }
        $this->assertClosed($this->request('POST', '/owner/integrations', ['id' => 'wordfence_feed', 'value' => 'wf-key-not-saved']), 'integrations');
        $this->assertClosed($this->request('POST', '/owner/settings/general', ['_method' => 'PUT', 'settings' => ['general.business_name' => 'X']]), 'settings');
        $this->assertSame(0, DB::table('integration_credentials')->count());
        $this->assertSame(0, DB::table('owner_settings')->count());
        $this->request('GET', '/owner')->assertOk();
    }

    public function test_every_opened_page_renders_without_any_outbound_call(): void
    {
        $this->signInOwner();
        $this->openEverything();
        foreach (['/owner/pricing', '/owner/pricing/stripe-catalogue', '/owner/coupons', '/owner/coupons/create', '/owner/offers', '/owner/offers/create', '/owner/billing/invoice-intents',
            '/owner/billing/markers', '/owner/content', '/owner/seo', '/owner/system', '/owner/monitoring', '/owner/system/platform-updates', '/owner/privacy-requests',
            '/owner/privacy-requests/closure', '/owner/settings/privacy-retention', '/owner/legal-documents', '/owner/settings', '/owner/settings/general', '/owner/settings/mail',
            '/owner/settings/billing_tax', '/owner/integrations',
            // detail and section pages
            '/owner/pricing/prices/wordpress.basic.monthly.hu', '/owner/pricing/prices/woocommerce.secure.annual.hu', '/owner/content/home.hero/en', '/owner/content/home.hero/hu',
            '/owner/seo/seo.home/en', '/owner/seo/seo.pricing/hu', '/owner/settings/localization', '/owner/settings/pricing', '/owner/settings/backups', '/owner/settings/system'] as $page) {
            $this->request('GET', $page)->assertOk();
        }
        Http::assertNothingSent();
        Mail::assertNothingSent();
        Mail::assertNothingQueued();
    }

    public function test_the_sidebar_lists_exactly_the_open_sections(): void
    {
        $this->signInOwner();
        $sections = [
            'pricing_read' => '/owner/pricing', 'coupons_read' => '/owner/coupons', 'offers_read' => '/owner/offers', 'billing_read' => '/owner/billing/invoice-intents',
            'content_read' => '/owner/content', 'seo_read' => '/owner/seo', 'system_read' => '/owner/system', 'monitoring_read' => '/owner/monitoring',
            'platform_updates_read' => '/owner/system/platform-updates', 'privacy_read' => '/owner/privacy-requests', 'legal_read' => '/owner/legal-documents',
            'settings_read' => '/owner/settings', 'integrations_read' => '/owner/integrations',
        ];
        $href = static fn (string $path): string => 'href="'.url($path).'"';

        $page = $this->request('GET', '/owner')->assertOk()->getContent();
        foreach ($sections as $path) {
            $this->assertStringNotContainsString($href($path), $page, $path);
        }

        foreach ($sections as $surface => $path) {
            config(['marketing_release.production_owner_surfaces' => ['dashboard', $surface]]);
            $page = $this->request('GET', '/owner')->assertOk()->getContent();
            foreach ($sections as $other => $otherPath) {
                $expected = $other === $surface;
                $this->assertSame($expected, str_contains($page, $href($otherPath)), "{$surface} open, link {$otherPath}");
            }
        }

        $this->openEverything();
        $page = $this->request('GET', '/owner')->assertOk()->getContent();
        foreach ($sections as $path) {
            $this->assertStringContainsString($href($path), $page, $path);
        }
        // Pages that call a third party stay unlinked and unreachable.
        foreach (['/owner/infrastructure/platform-backups', '/owner/dns/cloudflare'] as $path) {
            $this->assertStringNotContainsString($href($path), $page, $path);
            $this->assertClosed($this->request('GET', $path), $path);
        }
    }

    public function test_an_integration_key_can_be_entered_and_never_appears_anywhere(): void
    {
        $owner = $this->signInOwner();
        $this->openEverything();
        $secret = 'wf-feed-KEY-0123456789-do-not-leak';
        $logged = [];
        Event::listen(MessageLogged::class, function (MessageLogged $event) use (&$logged): void {
            $logged[] = $event->message.' '.json_encode($event->context);
        });

        $response = $this->request('POST', '/owner/integrations', ['id' => 'wordfence_feed', 'value' => $secret]);

        $response->assertRedirect(route('owner.integrations.index'))->assertSessionHasNoErrors();
        $this->assertStringNotContainsString($secret, (string) $response->getContent());
        $stored = (string) DB::table('integration_credentials')->where('id', 'wordfence_feed')->value('value');
        $this->assertNotSame('', $stored);
        $this->assertStringNotContainsString($secret, $stored, 'stored encrypted, never in clear text');
        $this->assertSame($secret, Crypt::decryptString($stored));
        // The page shows that a key is set, never the key.
        $page = $this->request('GET', '/owner/integrations')->assertOk()->getContent();
        $this->assertStringNotContainsString($secret, $page);
        $this->assertStringNotContainsString(substr($secret, 0, 12), $page);
        // Audit rows name the credential id and the actor only.
        $audit = AdminAuditEvent::where('event', 'integration_credential.updated')->sole();
        $this->assertSame($owner->id, $audit->actor_user_id);
        foreach (AdminAuditEvent::all() as $row) {
            $this->assertStringNotContainsString($secret, json_encode($row->getAttributes(), JSON_THROW_ON_ERROR));
        }
        $this->assertSame([], array_values(array_filter($logged, fn (string $line): bool => str_contains($line, $secret))), 'never logged');
        // A rejected value is not echoed back either.
        Cache::flush();
        $bad = $this->request('POST', '/owner/integrations', ['id' => 'not_a_field', 'value' => $secret]);
        $this->assertStringNotContainsString($secret, (string) $bad->getContent());
        $this->assertStringNotContainsString($secret, json_encode(session()->all(), JSON_THROW_ON_ERROR));
        Http::assertNothingSent();
    }

    /** @return array<string, array{string, string}> */
    public static function stripeCredentials(): array
    {
        return [
            'publishable key' => ['stripe_publishable', 'pk_test_51LeakCheckPublishable0123456789abcdef'],
            'secret key' => ['stripe_secret', 'sk_test_51LeakCheckSecret0123456789abcdefghijkl'],
            'webhook secret' => ['stripe_webhook', 'whsec_LeakCheckWebhook0123456789abcdefghijklmnop'],
        ];
    }

    #[DataProvider('stripeCredentials')]
    public function test_a_stripe_credential_can_be_entered_and_replaced_and_never_appears_anywhere(string $id, string $secret): void
    {
        $owner = $this->signInOwner();
        $this->openEverything();
        $logged = [];
        Event::listen(MessageLogged::class, function (MessageLogged $event) use (&$logged): void {
            $logged[] = $event->message.' '.json_encode($event->context);
        });

        $this->request('POST', '/owner/integrations', ['id' => $id, 'value' => $secret, 'current_password' => self::PASSWORD])
            ->assertRedirect(route('owner.integrations.index'))->assertSessionHasNoErrors();
        $stored = (string) DB::table('integration_credentials')->where('id', $id)->value('value');
        $this->assertStringNotContainsString($secret, $stored, 'stored encrypted, never in clear text');
        $this->assertSame($secret, Crypt::decryptString($stored));
        $this->assertSame(1, DB::table('integration_credentials')->count(), 'exactly the one credential was written');

        // Replacing it keeps one row and a new ciphertext.
        Cache::flush();
        $replacement = $secret.'Replaced';
        $this->request('POST', '/owner/integrations', ['id' => $id, 'value' => $replacement, 'current_password' => self::PASSWORD])->assertRedirect(route('owner.integrations.index'));
        $this->assertSame(1, DB::table('integration_credentials')->where('id', $id)->count());
        $this->assertSame($replacement, Crypt::decryptString((string) DB::table('integration_credentials')->where('id', $id)->value('value')));

        // The pages show that a value is set, never the value or a part of it.
        Cache::flush();
        foreach (['/owner/integrations', '/owner/system', '/owner'] as $page) {
            $content = (string) $this->request('GET', $page)->getContent();
            foreach ([$secret, $replacement, substr($secret, 0, 14), substr($secret, -10)] as $needle) {
                $this->assertStringNotContainsString($needle, $content, $page);
            }
        }

        // Audit: the actor, the action and the credential id; no data, no value.
        $rows = AdminAuditEvent::where('event', 'integration_credential.updated')->get();
        $this->assertCount(2, $rows);
        foreach ($rows as $row) {
            $this->assertSame($owner->id, $row->actor_user_id);
            $this->assertSame('integration_credential', $row->subject_type);
            $this->assertSame($id, $row->subject_key);
            $this->assertNull($row->data, 'no payload at all');
        }
        foreach (AdminAuditEvent::all() as $row) {
            $json = json_encode($row->getAttributes(), JSON_THROW_ON_ERROR);
            $this->assertStringNotContainsString($secret, $json);
            $this->assertStringNotContainsString(substr($secret, 0, 14), $json);
        }
        $this->assertSame([], array_values(array_filter($logged, fn (string $line): bool => str_contains($line, $secret) || str_contains($line, substr($secret, 0, 14)))), 'never logged');
        Http::assertNothingSent();
    }

    public function test_a_rejected_stripe_value_is_not_echoed_stored_or_audited(): void
    {
        $this->signInOwner();
        $this->openEverything();
        $marker = 'sk_'.'test_LEAKMARKER77c1';
        foreach (['stripe_publishable', 'stripe_secret', 'stripe_webhook'] as $id) {
            foreach ([
                'control characters' => $marker."\x00\x07",
                'too large' => $marker.str_repeat('A', 9000),
                'array' => [$marker, 'x'],
                'empty' => '',
            ] as $label => $value) {
                Cache::flush();
                $response = $this->request('POST', '/owner/integrations', ['id' => $id, 'value' => $value, 'current_password' => self::PASSWORD]);
                $this->assertStringNotContainsString($marker, (string) $response->getContent(), "{$id} {$label}");
                $this->assertStringNotContainsString($marker, json_encode(session()->all(), JSON_THROW_ON_ERROR), "{$id} {$label}");
                $this->assertSame(0, DB::table('integration_credentials')->count(), "{$id} {$label}: nothing stored");
            }
        }
        $this->assertSame(0, AdminAuditEvent::where('event', 'like', 'integration_credential.%')->count());
    }

    /** A well-formed value for a Stripe credential id in the server's current (test) mode. */
    private static function validStripeValue(string $id): string
    {
        return match ($id) {
            'stripe_publishable' => 'pk'.'_test_'.'a1a1a1a1a1',
            'stripe_secret' => 'sk'.'_test_'.'a1a1a1a1a1',
            default => 'whsec'.'_'.'a1a1a1a1a1',
        };
    }

    /**
     * Fixtures are assembled from short, low-entropy fragments so no source line looks like a key to a secret scanner.
     *
     * @return array<string, array{string, string, string, bool}> id, value, server mode, accepted
     */
    public static function stripeFormats(): array
    {
        $body = str_repeat('a1', 10);
        $secret = fn (string $mode): string => 'sk'.'_'.$mode.'_'.$body;
        $publishable = fn (string $mode): string => 'pk'.'_'.$mode.'_'.$body;
        $webhook = 'whsec'.'_'.$body;
        $cases = [];
        foreach (['test', 'live'] as $mode) {
            $other = $mode === 'test' ? 'live' : 'test';
            $cases["secret {$mode} in {$mode}"] = ['stripe_secret', $secret($mode), $mode, true];
            $cases["publishable {$mode} in {$mode}"] = ['stripe_publishable', $publishable($mode), $mode, true];
            $cases["webhook in {$mode}"] = ['stripe_webhook', $webhook, $mode, true];
            $cases["secret {$other} key in {$mode} mode"] = ['stripe_secret', $secret($other), $mode, false];
            $cases["publishable {$other} key in {$mode} mode"] = ['stripe_publishable', $publishable($other), $mode, false];
            // A restricted key is refused for its shape in every mode: the pilot gate and the gateways expect a standard sk_ key.
            $cases["restricted {$mode} key in {$mode} mode"] = ['stripe_secret', 'rk'.'_'.$mode.'_'.$body, $mode, false];
        }
        $cases['unknown server mode'] = ['stripe_secret', $secret('test'), 'staging', false];
        foreach ([
            'publishable key in the secret field' => ['stripe_secret', $publishable('test')],
            'secret key in the publishable field' => ['stripe_publishable', $secret('test')],
            'webhook secret in the secret field' => ['stripe_secret', $webhook],
            'secret key in the webhook field' => ['stripe_webhook', $secret('test')],
            'no prefix' => ['stripe_secret', $body],
            'prefix only' => ['stripe_secret', 'sk'.'_test_'],
            'unknown mode' => ['stripe_secret', 'sk'.'_prod_'.$body],
            'underscore in the body' => ['stripe_secret', $secret('test').'_'.$body],
            'dash in the body' => ['stripe_webhook', $webhook.'-'.$body],
            'space inside' => ['stripe_secret', $secret('test').' '.$body],
            'upper-case prefix' => ['stripe_secret', strtoupper($secret('test'))],
            'upper-case webhook prefix' => ['stripe_webhook', strtoupper('whsec').'_'.$body],
            'non-ascii' => ['stripe_secret', $secret('test').'é'],
            'webhook with mode prefix' => ['stripe_webhook', 'whsec'.'_test_'.$body],
            'placeholder' => ['stripe_webhook', 'changeme'],
        ] as $label => [$id, $value]) {
            $cases[$label] = [$id, $value, 'test', false];
        }

        return $cases;
    }

    #[DataProvider('stripeFormats')]
    public function test_a_stripe_credential_is_checked_for_shape_and_for_the_servers_stripe_mode(string $id, string $value, string $mode, bool $accepted): void
    {
        $this->signInOwner();
        $this->openEverything();
        config(['services.stripe.mode' => $mode]);
        $logged = [];
        Event::listen(MessageLogged::class, function (MessageLogged $event) use (&$logged): void {
            $logged[] = $event->message.' '.json_encode($event->context);
        });

        $response = $this->request('POST', '/owner/integrations', ['id' => $id, 'value' => $value, 'current_password' => self::PASSWORD]);

        $prefix = strlen($value) >= 14 ? substr($value, 0, 14) : $value.'#'; // the fixed message names the bare prefixes, so only a longer part of the value counts as a leak
        if ($accepted) {
            $response->assertRedirect(route('owner.integrations.index'))->assertSessionHasNoErrors();
            $this->assertSame($value, Crypt::decryptString((string) DB::table('integration_credentials')->where('id', $id)->value('value')));
        } else {
            $response->assertRedirect()->assertSessionHasErrors('value');
            $this->assertSame(0, DB::table('integration_credentials')->count(), 'nothing stored');
            $this->assertSame(0, AdminAuditEvent::where('event', 'like', 'integration_credential.%')->count(), 'nothing audited');
            // The error is one fixed English sentence: the value (or a part of it) is neither in the message nor flashed back.
            $message = (string) session('errors')->first('value');
            $this->assertStringContainsString('Nothing was saved', $message);
            $this->assertNull(session('_old_input'), 'no old() input');
            $page = (string) $this->request('GET', '/owner/integrations')->assertOk()->getContent();
            // A bare prefix (such as "sk_test_") is also named by the fixed hint and message text, so it cannot be checked this way.
            if (strlen($value) > 8) {
                $this->assertStringNotContainsString($value, $message);
                $this->assertStringNotContainsString($prefix, $message);
                $this->assertStringNotContainsString($value, $page);
                $this->assertStringNotContainsString($prefix, $page);
            }
        }
        $this->assertStringNotContainsString($value, json_encode(session()->all(), JSON_THROW_ON_ERROR), 'not in the session');
        $this->assertSame([], array_values(array_filter($logged, fn (string $line): bool => str_contains($line, $value))), 'never logged');
        Http::assertNothingSent();
    }

    public function test_the_stripe_checks_leave_the_other_credential_rules_unchanged(): void
    {
        $this->signInOwner();
        $this->openEverything();
        // The Wordfence key keeps its old rule (any single-line string): no prefix, underscores and dashes are fine.
        $this->request('POST', '/owner/integrations', ['id' => 'wordfence_feed', 'value' => 'wf-feed_key-0123 456'])->assertRedirect()->assertSessionHasNoErrors();
        $this->assertSame(1, DB::table('integration_credentials')->where('id', 'wordfence_feed')->count());
    }

    public function test_a_stripe_value_in_the_wrong_mode_is_refused_with_the_mode_named_but_not_the_value(): void
    {
        $this->signInOwner();
        $this->openEverything();
        config(['services.stripe.mode' => 'test']);
        $this->request('POST', '/owner/integrations', ['id' => 'stripe_secret', 'value' => 'sk'.'_live_'.str_repeat('a1', 10), 'current_password' => self::PASSWORD])->assertSessionHasErrors('value');
        $message = (string) session('errors')->first('value');
        $this->assertStringContainsString('live mode', $message);
        $this->assertStringContainsString('set to test mode', $message);
        $this->assertStringNotContainsString('a1a1', $message);
        // A server mode that is neither test nor live accepts no key at all (fail closed).
        Cache::flush();
        config(['services.stripe.mode' => 'staging']);
        $this->request('POST', '/owner/integrations', ['id' => 'stripe_publishable', 'value' => 'pk'.'_test_'.str_repeat('a1', 10), 'current_password' => self::PASSWORD])->assertSessionHasErrors('value');
        $this->assertStringContainsString('not set to test or live', (string) session('errors')->first('value'), 'a clear message, not "live but set to live"');
        $this->assertSame(0, DB::table('integration_credentials')->count());
        // The webhook signing secret carries no mode, so it does not depend on the server mode.
        Cache::flush();
        $this->request('POST', '/owner/integrations', ['id' => 'stripe_webhook', 'value' => 'whsec'.'_'.str_repeat('a1', 10), 'current_password' => self::PASSWORD])->assertSessionHasNoErrors();
        $this->assertSame(1, DB::table('integration_credentials')->count());
    }

    public function test_after_a_successful_save_the_value_is_in_neither_the_session_nor_the_page_the_redirect_leads_to(): void
    {
        $this->signInOwner();
        $this->openEverything();
        $logged = [];
        Event::listen(MessageLogged::class, function (MessageLogged $event) use (&$logged): void {
            $logged[] = $event->message.' '.json_encode($event->context);
        });
        foreach (self::stripeCredentials() as [$id, $secret]) {
            Cache::flush();
            $response = $this->request('POST', '/owner/integrations', ['id' => $id, 'value' => $secret, 'current_password' => self::PASSWORD])->assertRedirect(route('owner.integrations.index'));
            $this->assertStringNotContainsString($secret, (string) $response->headers->get('Location'));
            $this->assertStringNotContainsString($secret, json_encode(session()->all(), JSON_THROW_ON_ERROR), "{$id}: session after the save");
            $this->assertStringNotContainsString(substr($secret, 0, 14), json_encode(session()->all(), JSON_THROW_ON_ERROR), "{$id}: session after the save");
            Cache::flush();
            $page = (string) $this->request('GET', (string) parse_url((string) $response->headers->get('Location'), PHP_URL_PATH))->assertOk()->getContent();
            $this->assertStringNotContainsString($secret, $page, "{$id}: page the redirect leads to");
            $this->assertStringNotContainsString(substr($secret, 0, 14), $page, "{$id}: page the redirect leads to");
            $this->assertStringNotContainsString($secret, json_encode(session()->all(), JSON_THROW_ON_ERROR), "{$id}: session after the follow-up");
        }
        $this->assertSame([], array_values(array_filter($logged, fn (string $line): bool => str_contains($line, 'LeakCheck'))));
    }

    public function test_a_stored_live_secret_does_not_override_the_server_side_live_mode_guard(): void
    {
        // The Owner can type a live key, but live money stays three server settings (STRIPE_ALLOW_LIVE_MODE, STRIPE_MODE,
        // PRODUCTION_PILOT_STRIPE_LIVE_APPROVED): the stored key goes through the same refusals as one from the environment.
        $this->signInOwner();
        $this->openEverything();
        $live = 'sk_'.'live_'.'51StoredLiveKey0123456789abcdefghij'; // split so secret scanners do not mistake the fixture for a key

        // The form accepts a live key only while the server is set to live (the live switch order: server settings first)...
        config(['services.stripe.mode' => 'test']);
        $this->assertSame(0, DB::table('integration_credentials')->count());
        $this->request('POST', '/owner/integrations', ['id' => 'stripe_secret', 'value' => $live, 'current_password' => self::PASSWORD])->assertSessionHasErrors('value');
        $this->assertSame(0, DB::table('integration_credentials')->count(), 'refused in test mode');
        Cache::flush();
        config(['services.stripe.mode' => 'live']);
        $this->request('POST', '/owner/integrations', ['id' => 'stripe_secret', 'value' => $live, 'current_password' => self::PASSWORD])->assertRedirect(route('owner.integrations.index'));
        // ...then the server settings are rolled back to test while the stored key stays: the guards must still refuse it.
        config(['services.stripe.allow_live_mode' => false, 'services.stripe.mode' => 'test', 'marketing_release.production_pilot_stripe_live_approved' => false]);
        app(IntegrationCredentials::class)->apply();
        $this->assertSame($live, config('services.stripe.secret'), 'the stored value wins over the environment, as for every credential');

        // 1. Checkout (and the other gateways) refuse a live key while live mode is not allowed.
        $this->assertFalse((bool) config('services.stripe.allow_live_mode'));
        try {
            app(CheckoutGateway::class)->expireSession('cs_test_never_sent');
            $this->fail('a live key must be refused while live mode is not allowed');
        } catch (CheckoutUnavailable $e) {
            $this->assertStringContainsString('live mode is not enabled', $e->getMessage());
            $this->assertStringNotContainsString($live, $e->getMessage());
        }
        // 2. The pilot surface (customer area, checkout, Stripe webhook) closes with fixed reason codes, never values.
        $problems = app(ProductionPilot::class)->stripeProblems();
        $this->assertContains('stripe_secret_not_test', $problems);
        $this->assertStringNotContainsString($live, json_encode($problems, JSON_THROW_ON_ERROR));
        // 3. A live key with only the live-mode permission (no approval, mode still test) stays closed as well.
        config(['services.stripe.allow_live_mode' => true]);
        $this->assertContains('stripe_live_mode_allowed', app(ProductionPilot::class)->stripeProblems());
        // 4. The Owner form cannot reach any of the three switches.
        $this->assertSame(0, DB::table('owner_settings')->count());
        Http::assertNothingSent();
    }

    public function test_every_other_credential_id_and_a_malformed_id_stay_closed_and_write_nothing(): void
    {
        $this->signInOwner();
        $this->openEverything();
        $ids = array_keys(IntegrationCredentials::FIELDS);
        $this->assertGreaterThan(5, count($ids));
        foreach (array_diff($ids, ProductionOwnerMutations::INTEGRATION_CREDENTIAL_IDS) as $id) {
            $this->assertClosed($this->request('POST', '/owner/integrations', ['id' => $id, 'value' => 'should-never-be-stored-'.$id, 'current_password' => self::PASSWORD]), $id);
        }
        foreach ([[], ['id' => ''], ['id' => ['s3_sse_c']], ['id' => ['wordfence_feed']], ['id' => ['stripe_secret']], ['id' => 'WORDFENCE_FEED'], ['id' => ' wordfence_feed'],
            ['id' => 'STRIPE_SECRET'], ['id' => 'Stripe_Webhook'], ['id' => ' stripe_publishable'], ['id' => 'stripe_secret '], ['id' => 'stripe_secret,stripe_webhook']] as $i => $body) {
            $this->assertClosed($this->request('POST', '/owner/integrations', $body + ['value' => 'x-never']), 'malformed '.$i);
        }
        $this->assertSame(0, DB::table('integration_credentials')->count(), 'nothing was written');
        $this->assertSame(0, AdminAuditEvent::where('event', 'like', 'integration_credential.%')->count());
        Http::assertNothingSent();
    }

    public function test_the_mail_settings_section_is_readable_but_not_writable(): void
    {
        $this->signInOwner();
        $this->openEverything();
        $this->request('GET', '/owner/settings/mail')->assertOk();
        $this->assertClosed($this->request('POST', '/owner/settings/mail', ['_method' => 'PUT', 'settings' => [
            'mail.mode' => 'external_smtp', 'mail.host' => 'smtp.example.org', 'mail.port' => '587', 'mail.scheme' => 'smtp', 'mail.from_address' => 'a@example.org', 'mail.from_name' => 'X',
        ]]), 'mail write');
        $this->assertSame(0, DB::table('owner_settings')->where('id', 'like', 'mail.%')->count());
    }

    public function test_rejected_credential_input_is_never_echoed_or_stored(): void
    {
        $this->signInOwner();
        $this->openEverything();
        $marker = 'LEAK-MARKER-9f3a7c';
        $logged = [];
        Event::listen(MessageLogged::class, function (MessageLogged $event) use (&$logged): void {
            $logged[] = $event->message.' '.json_encode($event->context);
        });
        foreach ([
            'control characters' => ['id' => 'wordfence_feed', 'value' => $marker."\x00\x07 tail"],
            'too large' => ['id' => 'wordfence_feed', 'value' => $marker.str_repeat('A', 9000)],
            'array value' => ['id' => 'wordfence_feed', 'value' => [$marker, 'x']],
            'empty value' => ['id' => 'wordfence_feed', 'value' => ''],
            'missing value' => ['id' => 'wordfence_feed', 'extra' => $marker],
        ] as $label => $body) {
            Cache::flush();
            $response = $this->request('POST', '/owner/integrations', $body);
            $this->assertStringNotContainsString($marker, (string) $response->getContent(), $label);
            $this->assertStringNotContainsString($marker, json_encode(session()->all(), JSON_THROW_ON_ERROR), $label);
            $this->assertStringNotContainsString($marker, (string) $this->request('GET', '/owner/integrations')->getContent(), "{$label}: follow-up page");
            $this->assertSame(0, DB::table('integration_credentials')->count(), "{$label}: nothing stored");
        }
        // An empty id: closed at the gate before the controller sees it.
        Cache::flush();
        $this->assertClosed($this->request('POST', '/owner/integrations', ['id' => '', 'value' => $marker]), 'empty id');
        foreach (AdminAuditEvent::all() as $row) {
            $this->assertStringNotContainsString($marker, json_encode($row->getAttributes(), JSON_THROW_ON_ERROR));
        }
        $this->assertSame([], array_values(array_filter($logged, fn (string $line): bool => str_contains($line, $marker))));
    }

    public function test_removing_a_key_and_the_provider_health_check_stay_closed(): void
    {
        $this->signInOwner();
        $this->openEverything();
        $this->request('POST', '/owner/integrations', ['id' => 'wordfence_feed', 'value' => 'wf-key-1234567890'])->assertRedirect();
        Cache::flush();
        $this->assertClosed($this->request('POST', '/owner/integrations/wordfence_feed', ['_method' => 'DELETE']), 'form DELETE');
        $this->assertClosed($this->request('DELETE', '/owner/integrations/wordfence_feed'), 'real DELETE');
        $this->assertClosed($this->request('POST', '/owner/integrations/ai/openai/health'), 'health check');
        $this->assertSame(1, DB::table('integration_credentials')->where('id', 'wordfence_feed')->count());
        // The Stripe credentials cannot be removed from here either.
        foreach (['stripe_publishable', 'stripe_secret', 'stripe_webhook'] as $id) {
            Cache::flush();
            $this->request('POST', '/owner/integrations', ['id' => $id, 'value' => self::validStripeValue($id), 'current_password' => self::PASSWORD])->assertRedirect();
            Cache::flush();
            $this->assertClosed($this->request('POST', '/owner/integrations/'.$id, ['_method' => 'DELETE']), 'form DELETE '.$id);
            $this->assertClosed($this->request('DELETE', '/owner/integrations/'.$id), 'real DELETE '.$id);
            $this->assertSame(1, DB::table('integration_credentials')->where('id', $id)->count(), $id.' still stored');
        }
        $this->assertSame(0, AdminAuditEvent::where('event', 'integration_credential.cleared')->count());
        Http::assertNothingSent();
    }

    public function test_a_settings_change_goes_through_the_real_route_and_is_audited(): void
    {
        $owner = $this->signInOwner();
        $this->openEverything();

        $this->request('POST', '/owner/settings/general', ['_method' => 'PUT', 'settings' => [
            'general.business_name' => 'WP CareGrid Test', 'general.support_email' => 'support@example.com', 'general.timezone' => 'Europe/Budapest', 'general.country' => 'HU',
        ]])->assertRedirect(route('owner.settings.index', ['section' => 'general']))->assertSessionHasNoErrors();

        $this->assertSame('"WP CareGrid Test"', DB::table('owner_settings')->where('id', 'general.business_name')->value('value'));
        $this->assertSame($owner->id, AdminAuditEvent::where('event', 'owner_setting.updated')->where('subject_key', 'general.business_name')->sole()->actor_user_id);
        // A real PUT, or the backups section, never reaches the controller.
        $this->assertClosed($this->request('PUT', '/owner/settings/general', ['settings' => ['general.business_name' => 'Real PUT']]), 'real PUT');
        $this->assertClosed($this->request('POST', '/owner/settings/backups', ['_method' => 'PUT', 'settings' => ['backups.primary.enabled' => '1']]), 'backups section');
        $this->assertSame('"WP CareGrid Test"', DB::table('owner_settings')->where('id', 'general.business_name')->value('value'));
        Http::assertNothingSent();
    }

    public function test_the_owner_identity_pin_still_applies_to_the_new_pages(): void
    {
        $this->signInOwner();
        $this->openEverything();
        $this->request('GET', '/owner/pricing')->assertOk();

        // A second owner login with another e-mail never gets past the sign-in, so no new page is reachable for it.
        auth('owner')->logout();
        User::factory()->owner()->create(['email' => 'other-owner@example.com', 'password' => self::PASSWORD]);
        $this->request('POST', '/owner/login', ['email' => 'other-owner@example.com', 'password' => self::PASSWORD])->assertSessionHasErrors('email');
        $this->assertGuest('owner');
        $this->request('GET', '/owner/pricing')->assertRedirect(route('owner.login'));
        $this->assertClosed($this->request('POST', '/owner/integrations', ['id' => 'wordfence_feed', 'value' => 'x'], '', ['HTTP_X_FORWARDED_FOR' => '203.0.113.9']), 'forwarded header');
    }
}
