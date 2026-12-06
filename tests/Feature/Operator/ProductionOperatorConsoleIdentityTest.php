<?php

namespace Tests\Feature\Operator;

use App\Auth\Totp;
use App\Connector\HealthStatus;
use App\Http\Controllers\Auth\StaffActivationController;
use App\Models\Backup;
use App\Models\Customer;
use App\Models\User;
use App\Operator\Permission;
use App\Owner\StatusCheck;
use App\Owner\SystemStatus;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\Password;
use Illuminate\Support\Timebox;
use Tests\Concerns\ActsAsOwner;
use Tests\Concerns\OperatesConsole;
use Tests\TestCase;

/**
 * The operator console's identity pin, MFA and per-route permissions on the production_owner profile
 * (docs/PRODUCTION_OPERATOR_CONSOLE.md), with the real routes and database. The release gate itself is tested in
 * Tests\Feature\ProductionOperatorConsoleTest; here it runs with the isolated test identity (exempt), so these tests
 * show what still holds behind an open gate.
 */
class ProductionOperatorConsoleIdentityTest extends TestCase
{
    use ActsAsOwner, OperatesConsole, RefreshDatabase;

    private const PASSWORD = 'operator-password-123';

    private const PINNED = 'ops@example.com';

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups(['manual' => true]);
        config([
            'marketing_release.profile' => 'production_owner',
            'marketing_release.production_owner_email' => 'owner@example.com',
            'marketing_release.production_operator_console_requested' => true,
            'marketing_release.production_operator_console_enabled' => true,
            'marketing_release.production_operator_emails' => self::PINNED,
            'marketing_release.production_operator_surfaces' => 'websites_read,backups_read,security_read,security_scan,backup_run',
            'security.remediation.enabled' => false, 'admin_access.operator_full_admin' => false, 'backup.restore.enabled' => false,
            'staff_mfa.required' => true,
            'marketing_release.production_operator_website_ids' => '123e4567-e89b-42d3-a456-0000000000aa',
            'marketing_release.production_operator_session_epoch' => '0',
        ]);
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    /** @param list<Permission>|null $permissions */
    private function pinnedOperator(?array $permissions = null, string $email = self::PINNED): User
    {
        return User::factory()->operator($permissions ?? [Permission::WebsitesView, Permission::BackupsView, Permission::SecurityView])
            ->create(['email' => $email, 'password' => self::PASSWORD]);
    }

    private function passwordStep(User $user): void
    {
        $this->post(route('operator.login.store'), ['email' => $user->email, 'password' => self::PASSWORD]);
    }

    /** Password step, authenticator enrolment and the first code: the operator ends signed in with the MFA proof. */
    /** @var array<int, list<string>> unused recovery codes per enrolled operator (later sign-ins use them) */
    private array $recoveryCodes = [];

    private function signIn(User $user): void
    {
        if (isset($this->recoveryCodes[$user->id])) {
            // Enrolled already: sign out whatever session is there, then password step and a recovery code.
            $this->post(route('operator.logout'));
            Auth::forgetGuards();
            $this->passwordStep($user);
            $this->post(route('operator.mfa.verify'), ['code' => array_shift($this->recoveryCodes[$user->id])])
                ->assertRedirect(route('operator.dashboard'));
            $this->assertAuthenticatedAs($user, 'operator');

            return;
        }
        $this->passwordStep($user);
        $page = $this->get(route('operator.mfa.setup'))->assertOk()->getContent();
        $this->assertSame(1, preg_match('~data-testid="mfa-secret">([A-Z2-7 ]+)<~', $page, $match));
        $secret = str_replace(' ', '', $match[1]);
        $this->post(route('operator.mfa.setup.store'), ['code' => Totp::code($secret, Totp::step(time()))])
            ->assertRedirect(route('operator.mfa.recovery'));
        $this->assertAuthenticatedAs($user, 'operator');
        $codes = $this->get(route('operator.mfa.recovery'))->assertOk()->getContent();
        preg_match_all('~<li>([0-9a-f]{5}(?:-[0-9a-f]{5}){3})</li>~', $codes, $found);
        $this->assertNotEmpty($found[1]);
        $this->recoveryCodes[$user->id] = $found[1];
    }

    public function test_a_pinned_operator_signs_in_with_mfa_and_reads_the_console(): void
    {
        $website = $this->consoleSite()['website'];
        $operator = $this->pinnedOperator();
        $this->signIn($operator);

        $this->get(route('operator.dashboard'))->assertOk();
        $this->get(route('operator.websites.index'))->assertOk();
        $this->get(route('operator.websites.show', $website))->assertOk();
        $this->get(route('operator.backups.index'))->assertOk();
        $this->get(route('operator.security.index'))->assertOk();
    }

    public function test_the_pin_ignores_case_and_surrounding_blanks_of_the_configured_list(): void
    {
        config(['marketing_release.production_operator_emails' => ' someone@example.com , OPS@Example.com ']);
        $this->signIn($this->pinnedOperator());
    }

    public function test_an_operator_who_is_not_pinned_is_refused_at_the_password_step(): void
    {
        $other = $this->pinnedOperator(email: 'other@example.com');

        $this->post(route('operator.login.store'), ['email' => $other->email, 'password' => self::PASSWORD])
            ->assertSessionHasErrors(['email' => __('operator.auth.failed')]);

        $this->assertGuest('operator');
        $this->get(route('operator.mfa.setup'))->assertRedirect(route('operator.login'));
    }

    public function test_a_closed_console_signs_nobody_in(): void
    {
        $operator = $this->pinnedOperator();
        foreach (['marketing_release.production_operator_console_enabled' => false, 'security.remediation.enabled' => true,
            'backup.restore.enabled' => 'off', 'marketing_release.production_operator_surfaces' => 'websites_read,restore'] as $key => $value) {
            $original = config($key);
            config([$key => $value]);
            $this->post(route('operator.login.store'), ['email' => $operator->email, 'password' => self::PASSWORD])
                ->assertSessionHasErrors('email');
            $this->assertGuest('operator');
            $this->get(route('operator.mfa.setup'))->assertRedirect(route('operator.login'));
            config([$key => $original]);
        }
    }

    public function test_an_email_removed_between_the_password_and_the_second_step_is_refused(): void
    {
        $operator = $this->pinnedOperator();
        $this->passwordStep($operator);
        $this->get(route('operator.mfa.setup'))->assertOk();

        config(['marketing_release.production_operator_emails' => 'someone-else@example.com']);

        $this->get(route('operator.mfa.setup'))->assertRedirect(route('operator.login'));
        $this->post(route('operator.mfa.setup.store'), ['code' => '123456'])->assertRedirect(route('operator.login'));
        $this->assertGuest('operator');
    }

    public function test_removing_the_email_logs_the_operator_out_on_the_next_request(): void
    {
        $operator = $this->pinnedOperator();
        $this->signIn($operator);
        $this->get(route('operator.dashboard'))->assertOk();

        config(['marketing_release.production_operator_emails' => 'someone-else@example.com']);
        Auth::forgetGuards();

        $this->get(route('operator.dashboard'))->assertRedirect(route('operator.login'));
        $this->assertGuest('operator');

        // Back on the list, the old session is gone for good: a fresh sign-in is needed.
        config(['marketing_release.production_operator_emails' => self::PINNED]);
        Auth::forgetGuards();
        $this->get(route('operator.dashboard'))->assertRedirect(route('operator.login'));
    }

    public function test_a_session_without_the_second_step_never_opens_the_console(): void
    {
        $operator = $this->pinnedOperator();
        $this->actingAs($operator, 'operator')->get(route('operator.dashboard'))->assertRedirect(route('operator.login'));
        $this->assertGuest('operator');
    }

    public function test_per_route_permissions_still_apply_behind_the_open_console(): void
    {
        $website = $this->consoleSite()['website'];
        $operator = $this->pinnedOperator([Permission::WebsitesView]);
        $this->signIn($operator);

        $this->get(route('operator.websites.index'))->assertOk();
        $this->get(route('operator.backups.index'))->assertForbidden();
        $this->get(route('operator.security.index'))->assertForbidden();
        $this->get(route('operator.activity.index'))->assertForbidden();
        $this->post(route('operator.websites.backups.store', $website))->assertForbidden();
        $this->post(route('operator.websites.security.scans.store', $website))->assertForbidden();
        $this->assertSame(0, Backup::count());

        // An unknown website is a 404 from the route binding, whatever the permissions.
        $this->get(route('operator.websites.show', '123e4567-e89b-42d3-a456-000000000001'))->assertNotFound();
    }

    public function test_the_action_controllers_refuse_websites_that_are_not_listed(): void
    {
        $website = $this->consoleSite()['website'];
        $operator = $this->pinnedOperator([Permission::WebsitesView, Permission::BackupsView, Permission::BackupsRun, Permission::SecurityView, Permission::SecurityScan]);
        $this->signIn($operator);

        // The release gate is the first barrier; behind it the controllers check the list again (404, nothing queued).
        $this->post(route('operator.websites.backups.store', $website))->assertNotFound();
        $this->post(route('operator.websites.security.scans.store', $website), ['type' => 'integrity'])->assertNotFound();
        $this->assertSame(0, Backup::count());

        // A closed action surface is refused the same way, even for a listed website. Changing the list is a new
        // console configuration, so each change needs a fresh sign-in.
        config(['marketing_release.production_operator_website_ids' => strtoupper($website->uuid), 'marketing_release.production_operator_surfaces' => 'websites_read,security_scan']);
        $this->signIn($operator);
        $this->post(route('operator.websites.backups.store', $website))->assertNotFound();
        $this->assertSame(0, Backup::count());

        config(['marketing_release.production_operator_surfaces' => 'websites_read,backup_run']);
        $this->signIn($operator);
        $this->post(route('operator.websites.backups.store', $website))->assertRedirect();
        $this->assertSame(1, Backup::count());
    }

    public function test_staff_and_customer_areas_stay_separate(): void
    {
        $website = $this->consoleSite()['website'];
        $operator = $this->pinnedOperator();
        $this->signIn($operator);

        // The operator session opens neither the customer area nor the owner area.
        $this->get(route('account.websites.show', $website))->assertRedirect(route('login'));
        $this->get(route('owner.dashboard'))->assertRedirect(route('owner.login'));
        $this->post(route('operator.logout'));

        // A customer or the pinned owner, signed in on their own guards, does not open the operator console.
        $customer = Customer::factory()->withUser()->create()->user;
        $this->actingAs($customer)->get(route('operator.dashboard'))->assertRedirect(route('operator.login'));
        $owner = $this->owner(['email' => 'owner@example.com']);
        $this->actingAs($owner, 'owner')->get(route('operator.dashboard'))->assertRedirect(route('operator.login'));
        // Even on the operator guard, a non-operator login is signed out.
        $this->actingAs($owner, 'operator')->get(route('operator.dashboard'))->assertRedirect(route('operator.login'));
        $this->assertGuest('operator');
    }

    public function test_a_pinned_invited_operator_can_activate_and_others_cannot(): void
    {
        $invited = User::factory()->operator([Permission::WebsitesView])->unverified()->create(['email' => self::PINNED]);
        $stranger = User::factory()->operator([Permission::WebsitesView])->unverified()->create(['email' => 'stranger@example.com']);
        $form = fn (User $user, string $token): array => ['token' => $token, 'email' => $user->email, 'password' => 'New-operator-password-123', 'password_confirmation' => 'New-operator-password-123'];

        $token = Password::broker('staff_invitations')->createToken($stranger);
        $this->post('/staff/activate', $form($stranger, $token))->assertSessionHasErrors('email');
        $this->assertFalse($stranger->refresh()->hasVerifiedEmail());
        $this->assertTrue(Password::broker('staff_invitations')->tokenExists($stranger, $token), 'a refused activation consumes nothing');

        config(['marketing_release.production_operator_console_enabled' => false]);
        $token = Password::broker('staff_invitations')->createToken($invited);
        $this->post('/staff/activate', $form($invited, $token))->assertSessionHasErrors('email');
        $this->assertFalse($invited->refresh()->hasVerifiedEmail());

        config(['marketing_release.production_operator_console_enabled' => true]);
        $this->post('/staff/activate', $form($invited, $token))->assertRedirect(route('operator.login'));
        $this->assertTrue($invited->refresh()->hasVerifiedEmail());
    }

    /**
     * POST /staff/activate must not reveal who is pinned: every refusal (unknown address, staff but not pinned, pinned
     * with a wrong token, console closed) answers the same way and waits for the same floor, longer than the broker's
     * own 200 ms timebox. Only a successful activation may return early.
     */
    public function test_activation_refusals_have_one_shape_and_one_time_floor(): void
    {
        $calls = [];
        $this->app->bind(Timebox::class, function () use (&$calls) {
            return new class($calls) extends Timebox
            {
                public function __construct(private array &$calls) {}

                public function call(callable $callback, int $microseconds)
                {
                    $result = $callback($this);
                    $this->calls[] = ['us' => $microseconds, 'early' => $this->earlyReturn];

                    return $result;
                }
            };
        });
        User::factory()->operator([Permission::WebsitesView])->unverified()->create(['email' => self::PINNED]);
        User::factory()->operator([Permission::WebsitesView])->unverified()->create(['email' => 'stranger@example.com']);
        $attempt = fn (string $email, string $token = 'not-a-real-token') => $this->from('/staff/activate')->post('/staff/activate', [
            'token' => $token, 'email' => $email, 'password' => 'New-operator-password-123', 'password_confirmation' => 'New-operator-password-123',
        ]);

        $shapes = [];
        foreach (['nobody@example.com', 'stranger@example.com', self::PINNED, 'closed'] as $case) {
            if ($case === 'closed') {
                config(['marketing_release.production_operator_console_enabled' => false]);
            }
            $calls = [];
            $response = $attempt($case === 'closed' ? self::PINNED : $case);
            $response->assertRedirect('/staff/activate')->assertSessionHasErrors(['email' => __('owner.invitation.invalid')]);
            $this->assertSame(['email'], array_keys(session('errors')->getBag('default')->toArray()), $case);
            $shapes[] = [$response->getStatusCode(), $response->headers->get('Location'), $response->getContent()];
            $this->assertSame([['us' => StaffActivationController::REFUSAL_FLOOR_MICROSECONDS, 'early' => false]], $calls, $case);
        }
        $this->assertCount(1, array_unique(array_map('serialize', $shapes)), 'every refusal looks the same');
        $this->assertGreaterThan(200_000, StaffActivationController::REFUSAL_FLOOR_MICROSECONDS, 'longer than the broker timebox');

        config(['marketing_release.production_operator_console_enabled' => true]);
        $calls = [];
        $invited = User::where('email', self::PINNED)->sole();
        $attempt(self::PINNED, Password::broker('staff_invitations')->createToken($invited))->assertRedirect(route('operator.login'));
        $this->assertSame([['us' => StaffActivationController::REFUSAL_FLOOR_MICROSECONDS, 'early' => true]], $calls);
    }

    public function test_the_owner_sign_in_is_unchanged_by_the_console(): void
    {
        config(['staff_mfa.required' => false]);
        $owner = $this->owner(['email' => 'owner@example.com', 'password' => self::PASSWORD]);
        $this->post(route('owner.login.store'), ['email' => $owner->email, 'password' => self::PASSWORD])->assertRedirect(route('owner.dashboard'));
        $this->assertAuthenticatedAs($owner, 'owner');
        // The owner cannot use the operator login, pinned or not.
        config(['marketing_release.production_operator_emails' => 'owner@example.com']);
        $this->post(route('operator.login.store'), ['email' => $owner->email, 'password' => self::PASSWORD])->assertSessionHasErrors('email');
        $this->assertGuest('operator');
    }

    private function statusCheck(): StatusCheck
    {
        return collect(app(SystemStatus::class)->checks())->firstWhere('key', 'operator_console');
    }

    public function test_the_system_page_shows_the_console_state_without_values(): void
    {
        config(['marketing_release.production_owner_enabled' => true]);
        $open = $this->statusCheck();
        $this->assertSame(HealthStatus::Healthy, $open->status);
        $this->assertStringContainsString('auth, websites_read, backups_read, security_read, security_scan, backup_run', $open->summary);
        $this->assertContains('1', $open->details);

        config(['marketing_release.production_operator_website_ids' => '']);
        $scope = $this->statusCheck();
        $this->assertSame(HealthStatus::Attention, $scope->status);
        $this->assertStringContainsString('operator_website_ids_missing', $scope->summary);
        config(['marketing_release.production_operator_website_ids' => '123e4567-e89b-42d3-a456-0000000000aa']);

        config(['security.remediation.enabled' => true, 'marketing_release.production_operator_surfaces' => 'websites_read,restore']);
        $closed = $this->statusCheck();
        $this->assertSame(HealthStatus::Attention, $closed->status);
        $this->assertStringContainsString('security_remediation_not_off, operator_surface_unknown', $closed->summary);

        config(['marketing_release.profile' => 'marketing_only']);
        $this->assertStringContainsString('production_owner_not_eligible', $this->statusCheck()->summary);

        foreach ([$open, $closed, $this->statusCheck()] as $check) {
            $this->assertStringNotContainsString(self::PINNED, $check->summary.implode(' ', $check->details).implode(' ', array_keys($check->details)));
        }

        config(['marketing_release.production_operator_console_requested' => false]);
        $off = $this->statusCheck();
        $this->assertSame(HealthStatus::Healthy, $off->status);
        $this->assertSame(__('owner.system.summaries.operator_console_off'), $off->summary);

        // The page itself (rendered outside the production identity: no MFA proof in this test session).
        config(['staff_mfa.required' => false, 'marketing_release.profile' => 'marketing_only', 'marketing_release.production_operator_console_requested' => true]);
        $this->asOwner();
        $this->get(route('owner.system'))->assertOk()->assertSee(__('owner.system.checks.operator_console'))->assertDontSee(self::PINNED);
    }
}
