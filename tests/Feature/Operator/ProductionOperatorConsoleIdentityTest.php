<?php

namespace Tests\Feature\Operator;

use App\Auth\Totp;
use App\Connector\HealthStatus;
use App\Models\Backup;
use App\Models\Customer;
use App\Models\User;
use App\Operator\Permission;
use App\Owner\StatusCheck;
use App\Owner\SystemStatus;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\Password;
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
    private function signIn(User $user): void
    {
        $this->passwordStep($user);
        $page = $this->get(route('operator.mfa.setup'))->assertOk()->getContent();
        $this->assertSame(1, preg_match('~data-testid="mfa-secret">([A-Z2-7 ]+)<~', $page, $match));
        $secret = str_replace(' ', '', $match[1]);
        $this->post(route('operator.mfa.setup.store'), ['code' => Totp::code($secret, Totp::step(time()))])
            ->assertRedirect(route('operator.mfa.recovery'));
        $this->assertAuthenticatedAs($user, 'operator');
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

    public function test_closing_the_console_ends_existing_sessions(): void
    {
        foreach (['marketing_release.production_operator_console_enabled' => false, 'admin_access.operator_full_admin' => true,
            'marketing_release.production_operator_emails' => ''] as $key => $value) {
            $operator = $this->pinnedOperator(email: 'ops-'.str_replace('.', '-', $key).'@example.com');
            config(['marketing_release.production_operator_emails' => $operator->email]);
            $this->signIn($operator);
            $this->get(route('operator.dashboard'))->assertOk();

            config([$key => $value]);
            Auth::forgetGuards();
            $this->get(route('operator.dashboard'))->assertRedirect(route('operator.login'));
            $this->assertGuest('operator');
            config([$key => $key === 'marketing_release.production_operator_console_enabled' ? true : ($key === 'admin_access.operator_full_admin' ? false : self::PINNED)]);
        }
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
