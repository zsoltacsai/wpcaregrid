<?php

namespace Tests\Feature\Operator;

use App\Auth\Totp;
use App\Http\Middleware\MarketingOnlyReleaseGate;
use App\Models\AdminAuditEvent;
use App\Models\User;
use App\Operator\Permission;
use App\Release\ProductionOperatorConsole;
use Illuminate\Database\DatabaseManager;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\DB;
use Illuminate\Testing\TestResponse;
use Mockery;
use Tests\TestCase;

/**
 * Operator sessions on production, with the real release gate in front of every request.
 *
 * PHPUnit's runtime exempts the global gate (tests/TestCase.php defines WPCG_TEST_RUNTIME), so each request here is
 * first passed through an enforcing MarketingOnlyReleaseGate with the production_owner identity and a live-database
 * probe answering like production. The production database identity and the probe exist only while the gate runs: the
 * application's own connection (SQLite locally, MySQL in CI) is never reconfigured, replaced or reconnected, so the
 * test means the same on both drivers. Only when that gate lets the request through does it reach the application stack
 * (session, guards, EnsureOperator). A request the gate refuses never touches the session, exactly as on production:
 * closing the console blocks access but signs nobody out. What makes an old session useless is the absolute lifetime
 * and the configuration epoch (docs/PRODUCTION_OPERATOR_CONSOLE.md, "Sessions").
 */
class ProductionOperatorConsoleSessionTest extends TestCase
{
    use RefreshDatabase;

    private const PASSWORD = 'operator-password-123';

    private const PINNED = 'ops@example.com';

    /** What the gate must see to recognise production; applied only for the gate's part of each request. */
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

    /** @var list<string> */
    private array $recoveryCodes = [];

    protected function setUp(): void
    {
        parent::setUp();
        config([
            'marketing_release.profile' => 'production_owner',
            'marketing_release.production_owner_enabled' => true,
            'marketing_release.production_owner_email' => 'owner@example.com',
            'marketing_release.production_owner_db_uuid_sha256' => hash('sha256', 'production-uuid'),
            'marketing_release.production_pilot_enabled' => false,
            'marketing_release.production_operator_console_requested' => true,
            'marketing_release.production_operator_console_enabled' => true,
            'marketing_release.production_operator_emails' => self::PINNED,
            'marketing_release.production_operator_surfaces' => 'websites_read',
            'marketing_release.production_operator_website_ids' => null,
            'marketing_release.production_operator_session_epoch' => '0',
            'security.remediation.enabled' => false, 'admin_access.operator_full_admin' => false, 'backup.restore.enabled' => false,
            'app.env' => 'production', 'app.deployment_environment' => 'production',
            'app.url' => 'https://wpcaregrid.com', 'app.debug' => false,
            'session.secure' => true, 'session.http_only' => true, 'session.same_site' => 'lax', 'session.driver' => 'database',
            'staff_mfa.required' => true,
        ]);
    }

    /** A database manager for the gate's part only: its single call, the live-database probe, answers like production. */
    private function productionProbe(): DatabaseManager
    {
        $connection = Mockery::mock();
        $connection->shouldReceive('selectOne')->with(self::PROBE_SQL)
            ->andReturn((object) ['server_uuid' => 'production-uuid', 'database_name' => 'wpcg_prod_main', 'server_port' => 3308]);
        $manager = Mockery::mock(DatabaseManager::class);
        $manager->shouldReceive('connection')->with('mysql')->andReturn($connection);

        return $manager;
    }

    /** One request: the enforcing production gate first, then (only if it lets the request through) the application. */
    private function request(string $method, string $uri, array $data = []): TestResponse
    {
        $gateRequest = Request::create('https://wpcaregrid.com'.$uri, $method, $data, server: [
            'REMOTE_ADDR' => '203.0.113.10', 'HTTP_HOST' => 'wpcaregrid.com', 'HTTPS' => 'on',
        ]);
        // The gate sees the production identity (MySQL on 3308, enforced) and a probe answering like production; the
        // application behind it gets its own database manager and configuration back (and the inner copy of the global
        // gate stays exempt because it already ran here).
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

    private function operator(): User
    {
        return User::factory()->operator([Permission::WebsitesView])->create(['email' => self::PINNED, 'password' => self::PASSWORD]);
    }

    /** Enrol on the first sign-in, then use recovery codes; every step goes through the gate. */
    private function signIn(User $user): void
    {
        $this->request('POST', '/operator/login', ['email' => $user->email, 'password' => self::PASSWORD])->assertRedirect();
        if ($this->recoveryCodes === []) {
            $page = $this->request('GET', '/operator/mfa/setup')->assertOk()->getContent();
            $this->assertSame(1, preg_match('~data-testid="mfa-secret">([A-Z2-7 ]+)<~', $page, $match));
            $this->request('POST', '/operator/mfa/setup', ['code' => Totp::code(str_replace(' ', '', $match[1]), Totp::step(time()))])
                ->assertRedirect(route('operator.mfa.recovery'));
            preg_match_all('~<li>([0-9a-f]{5}(?:-[0-9a-f]{5}){3})</li>~', $this->request('GET', '/operator/mfa/recovery-codes')->assertOk()->getContent(), $codes);
            $this->recoveryCodes = $codes[1];
            $this->assertNotEmpty($this->recoveryCodes);
        } else {
            $this->request('POST', '/operator/mfa', ['code' => array_shift($this->recoveryCodes)])->assertRedirect(route('operator.dashboard'));
        }
        $this->request('GET', '/operator')->assertOk();
    }

    private function assertSignedOut(TestResponse $response): void
    {
        $response->assertRedirect(route('operator.login'));
        $this->assertGuest('operator');
        $this->request('GET', '/operator')->assertRedirect(route('operator.login'));
    }

    public function test_closing_blocks_but_does_not_sign_out_and_an_unchanged_reopen_within_the_lifetime_keeps_the_session(): void
    {
        $this->signIn($this->operator());

        config(['marketing_release.production_operator_console_enabled' => false]);
        $closed = $this->request('GET', '/operator');
        $closed->assertNotFound();
        $this->assertSame('', $closed->getContent());
        $this->assertNull($closed->headers->get('Location'));
        $this->request('GET', '/operator/login')->assertNotFound();

        // The same configuration again, inside the lifetime: the session was never touched, so it still works.
        config(['marketing_release.production_operator_console_enabled' => true]);
        $this->request('GET', '/operator')->assertOk();
    }

    public function test_a_precondition_failure_blocks_and_the_lifetime_ends_the_old_session_after_reopening(): void
    {
        $this->signIn($this->operator());

        config(['security.remediation.enabled' => true]);
        $this->request('GET', '/operator')->assertNotFound();
        $this->travel(ProductionOperatorConsole::SESSION_MAX_MINUTES + 1)->minutes();
        config(['security.remediation.enabled' => false]);

        $this->assertSignedOut($this->request('GET', '/operator'));
    }

    public function test_the_absolute_lifetime_applies_whatever_the_activity(): void
    {
        $this->signIn($this->operator());
        foreach ([20, 20, 19] as $minutes) {
            $this->travel($minutes)->minutes();
            $this->request('GET', '/operator')->assertOk();
        }
        // 60 minutes after the sign-in, although the last request was a minute ago.
        $this->travel(1)->minutes();
        $this->assertSignedOut($this->request('GET', '/operator'));

        $this->signIn(User::where('email', self::PINNED)->sole());
    }

    public function test_an_epoch_bump_requires_a_new_sign_in_even_across_a_closed_period(): void
    {
        $operator = $this->operator();
        $this->signIn($operator);

        config(['marketing_release.production_operator_console_enabled' => false]);
        $this->request('GET', '/operator')->assertNotFound();
        config(['marketing_release.production_operator_session_epoch' => '1', 'marketing_release.production_operator_console_enabled' => true]);

        $this->assertSignedOut($this->request('GET', '/operator'));
        $this->signIn($operator); // a fresh sign-in works under the new epoch

        // A bump while the console stays open works the same way.
        config(['marketing_release.production_operator_session_epoch' => '2']);
        $this->assertSignedOut($this->request('GET', '/operator'));
    }

    public function test_any_console_configuration_change_ends_older_sessions(): void
    {
        $operator = $this->operator();
        foreach ([
            'marketing_release.production_operator_surfaces' => 'websites_read,backups_read',
            'marketing_release.production_operator_emails' => self::PINNED.',second@example.com',
            'marketing_release.production_operator_website_ids' => '123e4567-e89b-42d3-a456-0000000000aa',
        ] as $key => $value) {
            $this->signIn($operator);
            config([$key => $value]);
            $this->assertSignedOut($this->request('GET', '/operator'));
        }
    }

    public function test_removing_the_email_rejects_the_session_and_a_removal_while_closed_still_counts(): void
    {
        $operator = $this->operator();
        $this->signIn($operator);
        config(['marketing_release.production_operator_emails' => 'second@example.com']);
        $this->assertSignedOut($this->request('GET', '/operator'));
        $this->request('POST', '/operator/login', ['email' => $operator->email, 'password' => self::PASSWORD])->assertSessionHasErrors('email');

        // Removed while closed, reopened without it: refused at the next request.
        config(['marketing_release.production_operator_emails' => self::PINNED]);
        $this->signIn($operator);
        config(['marketing_release.production_operator_console_enabled' => false]);
        $this->request('GET', '/operator')->assertNotFound();
        config(['marketing_release.production_operator_emails' => 'second@example.com', 'marketing_release.production_operator_console_enabled' => true]);
        $this->assertSignedOut($this->request('GET', '/operator'));
    }

    public function test_every_forced_end_is_an_audit_row_with_its_reason_and_closing_writes_none(): void
    {
        $operator = $this->operator();
        $reasons = [];
        foreach ([
            'lifetime_expired' => fn () => $this->travel(ProductionOperatorConsole::SESSION_MAX_MINUTES + 1)->minutes(),
            'configuration_changed' => fn () => config(['marketing_release.production_operator_session_epoch' => (string) (count($reasons) + 1)]),
            'not_pinned' => fn () => config(['marketing_release.production_operator_emails' => 'second@example.com']),
            'stamp_missing' => fn () => session()->forget(ProductionOperatorConsole::SESSION_KEY),
        ] as $reason => $change) {
            config(['marketing_release.production_operator_emails' => self::PINNED]);
            $this->signIn($operator);
            $change();
            $this->assertSignedOut($this->request('GET', '/operator'));
            $reasons[] = $reason;
        }
        $rows = AdminAuditEvent::where('event', 'operator.session_ended')->orderBy('id')->get();
        $this->assertSame(array_map(fn (string $reason) => ['reason' => $reason], $reasons), $rows->pluck('data')->all());
        $this->assertSame([$operator->id], $rows->pluck('actor_user_id')->unique()->values()->all());

        // A closed console answers 404 before the session starts: nothing is ended, nothing is written.
        config(['marketing_release.production_operator_emails' => self::PINNED]);
        $this->signIn($operator);
        config(['marketing_release.production_operator_console_enabled' => false]);
        $this->request('GET', '/operator')->assertNotFound();
        $this->assertSame(count($reasons), AdminAuditEvent::where('event', 'operator.session_ended')->count());
    }

    public function test_a_session_without_the_sign_in_stamp_is_refused(): void
    {
        $this->signIn($this->operator());
        session()->forget(ProductionOperatorConsole::SESSION_KEY);
        $this->assertSignedOut($this->request('GET', '/operator'));

        // An invalid epoch value closes the whole console (404), it never accepts a stamp.
        $this->signIn(User::where('email', self::PINNED)->sole());
        config(['marketing_release.production_operator_session_epoch' => '01']);
        $this->request('GET', '/operator')->assertNotFound();
        $this->assertNull(app(ProductionOperatorConsole::class)->sessionEpoch());
    }

    public function test_the_session_never_stores_the_pinned_list(): void
    {
        $this->signIn($this->operator());
        $stamp = session(ProductionOperatorConsole::SESSION_KEY);
        $this->assertIsArray($stamp);
        $this->assertSame(['at', 'epoch'], array_keys($stamp));
        $this->assertMatchesRegularExpression('/^[0-9a-f]{64}$/D', $stamp['epoch']);
        $this->assertStringNotContainsString(self::PINNED, (string) json_encode(session()->all()));
    }
}
