<?php

namespace Tests\Feature\Owner;

use App\Models\User;
use App\Notifications\CustomerPasswordReset;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Artisan;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\Mail;
use Illuminate\Support\Facades\Notification;
use Illuminate\Support\Facades\Password;
use Tests\TestCase;

/** Auth integration uses the normal isolated test identity; the real gate has separate fail-closed tests. */
class ProductionOwnerAuthenticationTest extends TestCase
{
    use RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();
        config(['marketing_release.profile' => 'production_owner', 'marketing_release.production_owner_email' => 'owner@example.com']);
        Mail::fake();
        Notification::fake();
    }

    private function user(string $email = 'owner@example.com', ?string $role = User::ROLE_OWNER): User
    {
        return User::factory()->create(['email' => $email, 'role' => $role, 'email_verified_at' => now(), 'password' => Hash::make('Owner-password-123')]);
    }

    public function test_cli_refuses_foreign_owner_mail_queue_and_role_removal_before_mutation(): void
    {
        foreach ([['email' => 'foreign@example.com', '--link-only' => true],
            ['email' => 'owner@example.com'],
            ['email' => 'owner@example.com', '--link-only' => true, '--remove' => true]] as $arguments) {
            $this->assertSame(1, Artisan::call('owner:user', $arguments));
            $this->assertDatabaseCount('users', 0);
            $this->assertDatabaseCount(config('auth.passwords.staff_invitations.table'), 0);
        }
        Mail::assertNothingQueued();
    }

    public function test_invalid_password_can_be_corrected_without_reopening_private_link(): void
    {
        $owner = $this->user();
        foreach (['/staff/activate' => 'staff_invitations', '/reset-password' => null] as $path => $broker) {
            $token = Password::broker($broker)->createToken($owner);
            $response = $this->post($path, ['email' => $owner->email, 'token' => $token,
                'password' => 'short', 'password_confirmation' => 'different']);
            $response->assertStatus(422)->assertSee('value="'.$token.'"', false);
            $this->assertFalse(session()->hasOldInput('token'));
            $this->assertTrue(Password::broker($broker)->tokenExists($owner, $token));
        }
    }

    public function test_private_cli_invitation_activates_once_without_queued_mail_and_owner_can_sign_in(): void
    {
        $this->assertSame(0, Artisan::call('owner:user', ['email' => 'owner@example.com', '--link-only' => true]));
        $output = Artisan::output();
        Mail::assertNothingQueued();
        $owner = User::where('email', 'owner@example.com')->sole();
        $this->assertFalse($owner->hasVerifiedEmail());
        $link = trim(collect(explode("\n", $output))->first(fn ($line) => str_contains($line, '/staff/activate#')));
        parse_str(parse_url($link, PHP_URL_FRAGMENT), $fragment);
        $token = $fragment['token'];
        $this->assertSame('/staff/activate', parse_url($link, PHP_URL_PATH));
        $this->assertNull(parse_url($link, PHP_URL_QUERY));
        $form = ['token' => $token, 'email' => $owner->email, 'password' => 'Owner-password-123', 'password_confirmation' => 'Owner-password-123'];
        $this->post('/staff/activate', $form)->assertRedirect(route('owner.login'));
        $this->post('/staff/activate', $form)->assertSessionHasErrors('email');
        $this->post('/owner/login', ['email' => $owner->email, 'password' => 'Owner-password-123'])->assertRedirect(route('owner.dashboard'));
        $this->assertAuthenticatedAs($owner, 'owner');
    }

    public function test_customer_operator_and_other_owner_cannot_sign_in_as_the_pinned_owner(): void
    {
        foreach ([null, User::ROLE_OPERATOR] as $role) {
            $user = $this->user(($role ?? 'customer').'@example.com', $role);
            config(['marketing_release.production_owner_email' => $user->email]);
            $this->post('/owner/login', ['email' => $user->email, 'password' => 'Owner-password-123'])->assertSessionHasErrors('email');
            $this->assertGuest('owner');
        }
        $other = $this->user('other-owner@example.com');
        config(['marketing_release.production_owner_email' => 'owner@example.com']);
        $this->post('/owner/login', ['email' => $other->email, 'password' => 'Owner-password-123'])->assertSessionHasErrors('email');
        $this->assertGuest('owner');
    }

    public function test_an_existing_session_for_an_unpinned_owner_is_revoked(): void
    {
        $other = $this->user('other-owner@example.com');
        $this->actingAs($other, 'owner')->get('/owner')->assertRedirect(route('owner.login'));
        $this->assertGuest('owner');
    }

    public function test_only_verified_pinned_owner_gets_a_reset_notification(): void
    {
        $owner = $this->user();
        $other = $this->user('other@example.com');
        $this->post('/forgot-password', ['email' => $owner->email])->assertSessionHas('status', __('account.auth.link_sent'));
        $this->post('/forgot-password', ['email' => $other->email])->assertSessionHas('status', __('account.auth.link_sent'));
        Notification::assertSentTo($owner, CustomerPasswordReset::class);
        Notification::assertNotSentTo($other, CustomerPasswordReset::class);
    }

    public function test_owner_password_reset_rotates_password_and_returns_to_owner_login(): void
    {
        $owner = $this->user();
        $token = Password::broker()->createToken($owner);
        $this->post('/reset-password', ['token' => $token, 'email' => $owner->email, 'password' => 'New-owner-password-123', 'password_confirmation' => 'New-owner-password-123'])->assertRedirect(route('owner.login'));
        $this->assertTrue(Hash::check('New-owner-password-123', $owner->refresh()->password));
    }

    public function test_customer_reset_token_cannot_be_consumed_by_the_owner_surface(): void
    {
        $customer = $this->user('customer@example.com', null);
        config(['marketing_release.production_owner_email' => $customer->email]);
        $before = $customer->password;
        $token = Password::broker()->createToken($customer);
        $this->post('/reset-password', ['token' => $token, 'email' => $customer->email, 'password' => 'New-customer-password-123', 'password_confirmation' => 'New-customer-password-123'])->assertSessionHasErrors('email');
        $this->assertSame($before, $customer->refresh()->password);
    }

    public function test_operator_invitation_cannot_activate_in_the_owner_profile(): void
    {
        $operator = $this->user('operator@example.com', User::ROLE_OPERATOR);
        $token = Password::broker('staff_invitations')->createToken($operator);
        config(['marketing_release.production_owner_email' => $operator->email]);
        $before = $operator->password;
        $this->post('/staff/activate', ['token' => $token, 'email' => $operator->email, 'password' => 'New-operator-password-123', 'password_confirmation' => 'New-operator-password-123'])->assertSessionHasErrors('email');
        $this->assertSame($before, $operator->refresh()->password);
    }

    public function test_dashboard_hides_unopened_navigation_and_logout_clears_owner_session(): void
    {
        $owner = $this->user();
        $this->actingAs($owner, 'owner')->get('/owner')->assertOk()->assertDontSee('href="'.route('owner.customers.index').'"', false);
        $this->post('/owner/logout')->assertRedirect(route('owner.login'));
        $this->assertGuest('owner');
    }
}
