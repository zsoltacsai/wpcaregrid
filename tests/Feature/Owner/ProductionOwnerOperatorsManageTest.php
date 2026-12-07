<?php

namespace Tests\Feature\Owner;

use App\Auth\Totp;
use App\Http\Middleware\MarketingOnlyReleaseGate;
use App\Mail\StaffInvitation;
use App\Models\AdminAuditEvent;
use App\Models\Customer;
use App\Models\User;
use App\Operator\Permission;
use Illuminate\Database\DatabaseManager;
use Illuminate\Foundation\Http\Middleware\PreventRequestForgery;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Mail;
use Illuminate\Testing\TestResponse;
use Mockery;
use Tests\TestCase;

/**
 * The operators_manage owner mutation surface on production, with the real release gate in front of every request
 * (docs/PRODUCTION_OPERATOR_CONSOLE.md, "Owner mutations").
 *
 * PHPUnit's runtime exempts the global gate (tests/TestCase.php defines WPCG_TEST_RUNTIME), so each request here is
 * first passed through an enforcing MarketingOnlyReleaseGate with the production_owner identity and a live-database
 * probe answering like production, exactly as in Tests\Feature\Operator\ProductionOperatorConsoleSessionTest. Only when
 * that gate lets the request through does it reach the application (session, owner guard, MFA, owner pin, can:owner.*,
 * throttles, CSRF when enforced, OperatorAccounts). The owner signs in with a real password and TOTP enrolment.
 */
class ProductionOwnerOperatorsManageTest extends TestCase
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
        Request::enableHttpMethodParameterOverride();
        config([
            'marketing_release.profile' => 'production_owner',
            'marketing_release.production_owner_enabled' => true,
            'marketing_release.production_owner_email' => self::OWNER,
            'marketing_release.production_owner_db_uuid_sha256' => hash('sha256', 'production-uuid'),
            'marketing_release.production_owner_surfaces' => ['dashboard', 'operators_read'],
            'marketing_release.production_owner_mutations' => 'operators_manage',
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

    private function operator(string $email = self::PINNED, array $permissions = [Permission::WebsitesView]): User
    {
        return User::factory()->operator($permissions)->create(['email' => $email]);
    }

    public function test_by_default_every_owner_operator_change_answers_404_and_changes_nothing(): void
    {
        $owner = $this->signInOwner();
        $operator = $this->operator();
        foreach ([null, ''] as $value) {
            config(['marketing_release.production_owner_mutations' => $value]);
            $this->assertClosed($this->request('POST', '/owner/operators', ['name' => 'New', 'email' => self::PINNED, 'permissions' => ['websites.view']]), 'invite');
            $this->assertClosed($this->request('POST', "/owner/operators/{$operator->id}/permissions", ['_method' => 'PUT', 'permissions' => ['backups.view']]), 'permissions');
            foreach (['disable', 'enable', 'invitation'] as $action) {
                $this->assertClosed($this->request('POST', "/owner/operators/{$operator->id}/{$action}"), $action);
            }
            // Reads are a separate switch (PRODUCTION_OWNER_SURFACES) and are unaffected.
            $this->request('GET', '/owner/operators')->assertOk();
        }
        $operator->refresh();
        $this->assertSame(['websites.view'], $operator->operator_permissions);
        $this->assertNull($operator->operator_disabled_at);
        $this->assertSame(1, User::where('role', User::ROLE_OPERATOR)->count());
        Mail::assertNothingQueued();
        $this->assertSame(0, AdminAuditEvent::where('event', 'like', 'operator.%')->count());
        $this->assertSame($owner->id, AdminAuditEvent::where('event', 'owner.signed_in')->sole()->actor_user_id);
    }

    public function test_a_pinned_operator_is_invited_while_the_console_is_closed(): void
    {
        $this->signInOwner();

        $response = $this->request('POST', '/owner/operators', ['name' => 'Ops', 'email' => ' OPS@example.com ', 'permissions' => ['websites.view', 'backups.view']]);

        $operator = User::where('email', self::PINNED)->sole();
        $response->assertRedirect(route('owner.operators.show', $operator));
        $this->assertSame(['backups.view', 'websites.view'], $operator->operator_permissions);
        $this->assertFalse($operator->hasVerifiedEmail());
        Mail::assertQueued(StaffInvitation::class, fn (StaffInvitation $mail) => $mail->hasTo(self::PINNED));
        $this->assertAuditData(['operator' => $operator->id, 'permissions' => ['backups.view', 'websites.view']], AdminAuditEvent::where('event', 'operator.invited')->sole()->data);
        $this->request('GET', "/owner/operators/{$operator->id}")->assertOk()->assertSee(self::PINNED);
    }

    public function test_an_unpinned_or_sensitive_invitation_is_refused_without_a_mail_or_a_login(): void
    {
        $this->signInOwner();

        $this->request('POST', '/owner/operators', ['name' => 'Stranger', 'email' => 'stranger@example.com', 'permissions' => ['websites.view']])
            ->assertSessionHasErrors('email');
        $refusal = AdminAuditEvent::where('event', 'operator.invitation_refused')->sole();
        $this->assertAuditData(['action' => 'invite', 'reason' => 'not_pinned'], $refusal->data);
        $this->assertStringNotContainsString('stranger', json_encode($refusal->getAttributes(), JSON_THROW_ON_ERROR));

        Cache::flush();
        $this->request('POST', '/owner/operators', ['name' => 'Ops', 'email' => self::PINNED, 'permissions' => ['websites.view', 'backups.restore'], 'confirm_sensitive' => '1'])
            ->assertSessionHasErrors('permissions');

        $this->assertSame(0, User::where('role', User::ROLE_OPERATOR)->count());
        Mail::assertNothingQueued();
        $this->assertSame(0, AdminAuditEvent::where('event', 'operator.invited')->count());
    }

    public function test_the_permission_form_override_is_the_only_put_and_reaches_the_real_route(): void
    {
        $this->signInOwner();
        $operator = $this->operator();
        $path = "/owner/operators/{$operator->id}/permissions";

        // Everything except the exact browser form: a 404 from the gate, nothing changes.
        $this->assertClosed($this->request('PUT', $path, ['permissions' => ['backups.view']]), 'real PUT');
        $this->assertClosed($this->request('POST', $path, ['permissions' => ['backups.view']], '?_method=PUT'), 'query-string override');
        $this->assertClosed($this->request('POST', $path, ['_method' => 'PUT', 'permissions' => ['backups.view']], '', ['HTTP_X_HTTP_METHOD_OVERRIDE' => 'PUT']), 'header override');
        foreach (['PATCH', 'DELETE', 'put'] as $override) {
            $this->assertClosed($this->request('POST', $path, ['_method' => $override, 'permissions' => ['backups.view']]), "_method={$override}");
        }
        $this->assertClosed($this->request('POST', $path, ['permissions' => ['backups.view']]), 'plain POST');
        $this->assertSame(['websites.view'], $operator->refresh()->operator_permissions);

        $this->request('POST', $path, ['_method' => 'PUT', 'permissions' => ['websites.view', 'backups.view']])->assertRedirect()->assertSessionHasNoErrors();
        $this->assertSame(['backups.view', 'websites.view'], $operator->refresh()->operator_permissions);
        $this->assertAuditData(['operator' => $operator->id, 'granted' => ['backups.view'], 'revoked' => []], AdminAuditEvent::where('event', 'operator.permissions_changed')->sole()->data);

        // Sensitive permissions stay refused on production through the opened form.
        Cache::flush();
        $this->request('POST', $path, ['_method' => 'PUT', 'permissions' => ['websites.view', 'admin_access.full'], 'confirm_sensitive' => '1'])->assertSessionHasErrors('permissions');
        $this->assertSame(['backups.view', 'websites.view'], $operator->refresh()->operator_permissions);

        // The same override on any other owner path stays closed.
        $customer = Customer::factory()->withUser()->create();
        $this->assertClosed($this->request('POST', "/owner/customers/{$customer->uuid}", ['_method' => 'PUT', 'first_name' => 'Mallory']), 'customer update');
        $this->assertClosed($this->request('POST', '/owner/operators', ['_method' => 'PUT']), 'override on the invite path');
    }

    public function test_disable_enable_and_resend_work_through_the_gate(): void
    {
        $this->signInOwner();
        $operator = $this->operator();
        $operator->forceFill(['email_verified_at' => null])->save();

        $this->request('POST', "/owner/operators/{$operator->id}/invitation")->assertRedirect()->assertSessionHasNoErrors();
        Mail::assertQueued(StaffInvitation::class, 1);

        $this->request('POST', "/owner/operators/{$operator->id}/disable")->assertRedirect();
        $this->assertNotNull($operator->refresh()->operator_disabled_at);
        $this->request('POST', "/owner/operators/{$operator->id}/enable")->assertRedirect();
        $this->assertNull($operator->refresh()->operator_disabled_at);

        $this->assertSame(['operator.invitation_resent', 'operator.disabled', 'operator.enabled'],
            AdminAuditEvent::where('event', 'like', 'operator.%')->orderBy('id')->pluck('event')->all());

        // Resending to an operator whose e-mail is no longer pinned is refused and audited (no address in the row).
        config(['marketing_release.production_operator_emails' => 'second@example.com']);
        Cache::flush();
        $this->request('POST', "/owner/operators/{$operator->id}/invitation")->assertSessionHasErrors('invitation');
        Mail::assertQueued(StaffInvitation::class, 1);
        $this->assertAuditData(['action' => 'resend', 'reason' => 'not_pinned'], AdminAuditEvent::where('event', 'operator.invitation_refused')->sole()->data);
    }

    public function test_only_operator_logins_can_be_targeted_and_ids_are_exact(): void
    {
        $owner = $this->signInOwner();
        $customer = Customer::factory()->withUser()->create();
        $operator = $this->operator();

        // The route binding takes operator logins only: the owner or a customer's login id is a 404 from the router.
        foreach ([$owner->id, $customer->user_id, 999999] as $id) {
            foreach (['disable', 'enable', 'invitation'] as $action) {
                $this->request('POST', "/owner/operators/{$id}/{$action}")->assertNotFound();
            }
            $this->request('POST', "/owner/operators/{$id}/permissions", ['_method' => 'PUT', 'permissions' => ['websites.view']])->assertNotFound();
        }
        $this->assertNull($owner->refresh()->operator_disabled_at);
        $this->assertNull($customer->user->refresh()->operator_disabled_at);
        $this->assertNull($customer->user->role);

        // Non-canonical ids never reach the router.
        foreach (['0', '0'.$operator->id, '-'.$operator->id, $operator->id.'.0', 'abc', $operator->id.'/x'] as $id) {
            $this->assertClosed($this->request('POST', "/owner/operators/{$id}/disable"), "id {$id}");
        }
        $this->assertNull($operator->refresh()->operator_disabled_at);
    }

    public function test_without_an_owner_session_nothing_changes(): void
    {
        $operator = $this->operator();
        $this->request('POST', '/owner/operators', ['name' => 'X', 'email' => self::PINNED])->assertRedirect(route('owner.login'));
        $this->request('POST', "/owner/operators/{$operator->id}/disable")->assertRedirect(route('owner.login'));
        $this->assertNull($operator->refresh()->operator_disabled_at);

        // An owner login that is not the pinned owner cannot sign in, so it never reaches these routes either.
        User::factory()->owner()->create(['email' => 'second-owner@example.com', 'password' => self::PASSWORD]);
        $this->request('POST', '/owner/login', ['email' => 'second-owner@example.com', 'password' => self::PASSWORD])->assertSessionHasErrors('email');
        $this->request('POST', "/owner/operators/{$operator->id}/disable")->assertRedirect(route('owner.login'));
        $this->assertNull($operator->refresh()->operator_disabled_at);
        $this->assertSame(1, User::where('role', User::ROLE_OPERATOR)->count());
    }

    public function test_the_gate_identity_checks_still_apply_to_the_opened_routes(): void
    {
        $this->signInOwner();
        $operator = $this->operator();
        foreach ([['HTTP_X_FORWARDED_FOR' => '203.0.113.10'], ['HTTP_FORWARDED' => 'for=203.0.113.10'], ['HTTP_X_FORWARDED_PROTO' => 'https']] as $i => $server) {
            $this->assertClosed($this->request('POST', "/owner/operators/{$operator->id}/disable", [], '', $server), 'case '.$i);
        }
        foreach (['marketing_release.production_owner_enabled' => false, 'marketing_release.profile' => 'marketing_only', 'staff_mfa.required' => false] as $key => $value) {
            $original = config($key);
            config([$key => $value]);
            $this->assertClosed($this->request('POST', "/owner/operators/{$operator->id}/disable"), $key);
            config([$key => $original]);
        }
        $this->assertNull($operator->refresh()->operator_disabled_at);
    }

    public function test_csrf_is_enforced_on_the_opened_routes(): void
    {
        // Laravel skips CSRF checks in unit tests; enforce them here as in production.
        $this->app->bind(PreventRequestForgery::class, fn ($app) => new class($app, $app['encrypter']) extends PreventRequestForgery
        {
            protected function runningUnitTests()
            {
                return false;
            }
        });
        $this->signInOwnerWithToken();
        $operator = $this->operator();

        $this->request('POST', "/owner/operators/{$operator->id}/disable")->assertStatus(419);
        $this->request('POST', "/owner/operators/{$operator->id}/permissions", ['_method' => 'PUT', 'permissions' => ['backups.view']])->assertStatus(419);
        $this->request('POST', '/owner/operators', ['name' => 'Ops', 'email' => 'second@example.com'])->assertStatus(419);
        $this->assertNull($operator->refresh()->operator_disabled_at);
        $this->assertSame(['websites.view'], $operator->operator_permissions);

        $this->request('POST', "/owner/operators/{$operator->id}/disable", ['_token' => session()->token()])->assertRedirect();
        $this->assertNotNull($operator->refresh()->operator_disabled_at);
    }

    /** signInOwner() with CSRF enforced: every sign-in form carries the session token. */
    private function signInOwnerWithToken(): void
    {
        User::factory()->owner()->create(['email' => self::OWNER, 'password' => self::PASSWORD]);
        $this->request('GET', '/owner/login')->assertOk();
        $this->request('POST', '/owner/login', ['_token' => session()->token(), 'email' => self::OWNER, 'password' => self::PASSWORD])->assertRedirect(route('owner.mfa.setup'));
        $page = $this->request('GET', '/owner/mfa/setup')->assertOk()->getContent();
        $this->assertSame(1, preg_match('~data-testid="mfa-secret">([A-Z2-7 ]+)<~', $page, $match));
        $this->request('POST', '/owner/mfa/setup', ['_token' => session()->token(), 'code' => Totp::code(str_replace(' ', '', $match[1]), Totp::step(time()))])
            ->assertRedirect(route('owner.mfa.recovery'));
        $this->request('GET', '/owner')->assertOk();
        Cache::flush();
    }
}
