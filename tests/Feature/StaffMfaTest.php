<?php

namespace Tests\Feature;

use App\Auth\SessionRevoker;
use App\Auth\StaffMfa;
use App\Auth\Totp;
use App\Models\AdminAuditEvent;
use App\Models\Customer;
use App\Models\StaffMfaCredential;
use App\Models\User;
use App\Support\QrCode;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Log\Events\MessageLogged;
use Illuminate\Routing\Middleware\ThrottleRequests;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Event;
use Illuminate\Support\Facades\RateLimiter;
use Tests\Concerns\ActsAsOwner;
use Tests\Concerns\OperatesConsole;
use Tests\TestCase;
use Tests\Unit\QrCodeTest;

/** Mandatory second step for the owner and operator areas (docs/STAFF_MFA.md). */
class StaffMfaTest extends TestCase
{
    use ActsAsOwner, OperatesConsole, RefreshDatabase;

    private const PASSWORD = 'owner-password-123';

    protected function setUp(): void
    {
        parent::setUp();
        config(['staff_mfa.required' => true]);
    }

    private function passwordStep(User $user, string $area = 'owner'): void
    {
        $this->post(route("{$area}.login.store"), ['email' => $user->email, 'password' => self::PASSWORD]);
    }

    private function secretFromSetupPage(string $area = 'owner'): string
    {
        $page = $this->get(route("{$area}.mfa.setup"))->assertOk()->getContent();
        $this->assertSame(1, preg_match('~data-testid="mfa-secret">([A-Z2-7 ]+)<~', $page, $match));

        return str_replace(' ', '', $match[1]);
    }

    /** Enrols the user and returns [secret, recovery codes]; the browser session ends logged out again. */
    private function enrol(User $user, string $area = 'owner'): array
    {
        $this->passwordStep($user, $area);
        $secret = $this->secretFromSetupPage($area);
        $response = $this->post(route("{$area}.mfa.setup.store"), ['code' => Totp::code($secret, Totp::step(time()))]);
        $response->assertRedirect(route("{$area}.mfa.recovery"));
        $page = $this->get(route("{$area}.mfa.recovery"))->assertOk()->getContent();
        preg_match_all('~<li>([0-9a-f]{5}(?:-[0-9a-f]{5}){3})</li>~', $page, $codes);
        $this->post(route("{$area}.logout"));
        $this->assertGuest($area);

        return [$secret, $codes[1]];
    }

    public function test_the_password_step_signs_nobody_in_and_leads_to_the_enrolment_for_a_new_login(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);

        $this->passwordStep($owner);

        $this->assertGuest('owner');
        $this->get(route('owner.dashboard'))->assertRedirect(route('owner.login'));
        $this->get(route('owner.mfa.setup'))->assertOk()->assertSee('Set up your authenticator');
    }

    public function test_enrolment_needs_a_valid_code_stores_the_secret_encrypted_and_shows_recovery_codes_once(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->passwordStep($owner);
        $secret = $this->secretFromSetupPage();

        $this->post(route('owner.mfa.setup.store'), ['code' => '000000'])->assertSessionHasErrors('code');
        $this->assertGuest('owner');
        $this->assertSame(0, StaffMfaCredential::count());

        $this->post(route('owner.mfa.setup.store'), ['code' => Totp::code($secret, Totp::step(time()))])
            ->assertRedirect(route('owner.mfa.recovery'));
        $this->assertAuthenticatedAs($owner, 'owner');

        $page = $this->get(route('owner.mfa.recovery'))->assertOk()->assertSee('Save your recovery codes');
        preg_match_all('~<li>([0-9a-f]{5}(?:-[0-9a-f]{5}){3})</li>~', $page->getContent(), $codes);
        $this->assertCount(8, $codes[1]);
        $this->get(route('owner.mfa.recovery'))->assertRedirect(route('owner.dashboard'));

        $raw = DB::table('staff_mfa_credentials')->first();
        $this->assertStringNotContainsString($secret, $raw->secret);
        foreach ($codes[1] as $code) {
            $this->assertStringNotContainsString(str_replace('-', '', $code), $raw->recovery_codes);
        }
        $this->assertSame($secret, StaffMfaCredential::first()->secret);
        $this->assertTrue(AdminAuditEvent::where('event', 'owner.mfa_enrolled')->exists());
    }

    public function test_an_enrolled_login_must_pass_the_challenge_and_a_code_works_only_once(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        [$secret] = $this->enrol($owner);
        $next = Totp::code($secret, Totp::step(time()) + 1);

        $this->passwordStep($owner);
        $this->assertGuest('owner');
        $this->get(route('owner.mfa.challenge'))->assertOk()->assertSee('Second step');
        $this->post(route('owner.mfa.verify'), ['code' => '123456'])->assertSessionHasErrors('code');
        $this->assertGuest('owner');
        $this->post(route('owner.mfa.verify'), ['code' => $next])->assertRedirect(route('owner.dashboard'));
        $this->assertAuthenticatedAs($owner, 'owner');
        $this->get(route('owner.dashboard'))->assertOk();
        $this->post(route('owner.logout'));

        $this->passwordStep($owner);
        $this->post(route('owner.mfa.verify'), ['code' => $next])->assertSessionHasErrors('code');
        $this->assertGuest('owner');
    }

    public function test_a_recovery_code_works_once_and_only_for_its_login(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        [, $codes] = $this->enrol($owner);

        $this->passwordStep($owner);
        $this->post(route('owner.mfa.verify'), ['code' => strtoupper($codes[0])])->assertRedirect(route('owner.dashboard'));
        $this->assertAuthenticatedAs($owner, 'owner');
        $this->assertCount(7, StaffMfaCredential::first()->recovery_codes);
        $this->assertTrue(AdminAuditEvent::where('event', 'owner.mfa_recovery_used')->exists());
        $this->post(route('owner.logout'));

        $this->passwordStep($owner);
        $this->post(route('owner.mfa.verify'), ['code' => $codes[0]])->assertSessionHasErrors('code');
        $this->assertGuest('owner');
    }

    public function test_five_wrong_codes_end_the_pending_sign_in(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->enrol($owner);
        $this->passwordStep($owner);
        Cache::flush(); // the per-minute login throttle is separate from the attempt cap

        for ($i = 0; $i < 4; $i++) {
            $this->post(route('owner.mfa.verify'), ['code' => '000000'])->assertSessionHasErrors('code');
        }
        $this->post(route('owner.mfa.verify'), ['code' => '000000'])->assertRedirect(route('owner.login'));
        $this->get(route('owner.mfa.challenge'))->assertRedirect(route('owner.login'));
    }

    public function test_failures_are_counted_per_login_across_sessions_and_block_even_a_correct_code(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        [$secret] = $this->enrol($owner);
        $this->withoutMiddleware(ThrottleRequests::class); // isolate the per-login counter from the route throttle

        for ($session = 0; $session < 3; $session++) {
            $this->passwordStep($owner);
            for ($i = 0; $i < 4; $i++) {
                $this->post(route('owner.mfa.verify'), ['code' => '000000']);
            }
        }

        $this->passwordStep($owner);
        $this->post(route('owner.mfa.verify'), ['code' => Totp::code($secret, Totp::step(time()) + 1)]);
        $this->assertGuest('owner');
        $this->assertTrue(StaffMfa::lockedOut($owner));
    }

    public function test_a_reset_ends_pending_and_signed_in_sessions_and_clears_the_lockout(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->enrol($owner);
        $payload = fn (array $attributes) => base64_encode(json_encode($attributes));
        config(['session.driver' => 'database', 'session.table' => 'sessions']);
        DB::table('sessions')->insert([
            ['id' => 'pending-session', 'user_id' => null, 'ip_address' => '203.0.113.1', 'user_agent' => 'x', 'payload' => $payload(['staff_mfa' => ['pending' => ['guard' => 'owner', 'user_id' => $owner->id, 'expires' => time() + 300, 'attempts' => 0]]]), 'last_activity' => time()],
            ['id' => 'foreign-session', 'user_id' => null, 'ip_address' => '203.0.113.2', 'user_agent' => 'x', 'payload' => $payload(['staff_mfa' => ['pending' => ['guard' => 'owner', 'user_id' => $owner->id + 99]]]), 'last_activity' => time()],
        ]);
        for ($i = 0; $i < 10; $i++) {
            StaffMfa::hitFailure($owner);
        }
        $this->assertTrue(StaffMfa::lockedOut($owner));

        $this->artisan('staff:mfa-reset', ['email' => $owner->email])->assertSuccessful();

        $this->assertNull(DB::table('sessions')->where('id', 'pending-session')->first());
        $this->assertNotNull(DB::table('sessions')->where('id', 'foreign-session')->first());
        $this->assertFalse(StaffMfa::lockedOut($owner));
    }

    public function test_a_reset_also_ends_sessions_attributed_to_another_identity_and_encrypted_sessions(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $customer = Customer::factory()->withUser()->create()->user;
        config(['session.driver' => 'database', 'session.table' => 'sessions']);
        $pending = ['staff_mfa' => ['pending' => ['guard' => 'owner', 'user_id' => $owner->id, 'expires' => time() + 300, 'attempts' => 0]]];
        $signedIn = [Auth::guard('owner')->getName() => $owner->id];
        DB::table('sessions')->insert([
            ['id' => 'shared-browser', 'user_id' => $customer->id, 'ip_address' => '203.0.113.1', 'user_agent' => 'x', 'payload' => base64_encode(json_encode($pending)), 'last_activity' => time()],
            ['id' => 'other-identity-signed-in', 'user_id' => $customer->id, 'ip_address' => '203.0.113.2', 'user_agent' => 'x', 'payload' => base64_encode(json_encode($signedIn)), 'last_activity' => time()],
            ['id' => 'unrelated', 'user_id' => $customer->id, 'ip_address' => '203.0.113.3', 'user_agent' => 'x', 'payload' => base64_encode(json_encode(['x' => 1])), 'last_activity' => time()],
        ]);

        // SESSION_ENCRYPT: Laravel's EncryptedStore stores encrypt() of the payload string.
        config(['session.encrypt' => true]);
        $sealed = fn (array $attributes) => app('encrypter')->encrypt(json_encode($attributes));
        $this->assertSame(json_encode($pending), app('encrypter')->decrypt($sealed($pending)));
        DB::table('sessions')->insert([
            ['id' => 'encrypted-pending', 'user_id' => null, 'ip_address' => '203.0.113.4', 'user_agent' => 'x', 'payload' => base64_encode($sealed($pending)), 'last_activity' => time()],
            ['id' => 'encrypted-signed-in', 'user_id' => null, 'ip_address' => '203.0.113.5', 'user_agent' => 'x', 'payload' => base64_encode($sealed($signedIn)), 'last_activity' => time()],
        ]);
        // the first three rows are plain JSON: read them with encryption off
        config(['session.encrypt' => false]);
        (new SessionRevoker)->revoke($owner);
        $this->assertSame(['encrypted-pending', 'encrypted-signed-in', 'unrelated'], DB::table('sessions')->orderBy('id')->pluck('id')->all(), 'plain rows: both identity-crossing sessions are gone, the unrelated one stays');

        config(['session.encrypt' => true]);
        (new SessionRevoker)->revoke($owner);
        $this->assertSame(['unrelated'], DB::table('sessions')->pluck('id')->all(), 'encrypted rows are read with decrypt()');
    }

    public function test_a_lockout_does_not_extend_itself_and_escalates_after_repeated_windows(): void
    {
        $owner = $this->owner();
        for ($i = 0; $i < 10; $i++) {
            StaffMfa::hitFailure($owner);
        }
        $this->assertTrue(StaffMfa::lockedOut($owner));
        $this->assertSame(10, RateLimiter::attempts("staff-mfa:{$owner->id}"));
        StaffMfa::hitFailure($owner);
        $this->assertSame(10, RateLimiter::attempts("staff-mfa:{$owner->id}"), 'a locked login is not counted again');

        // After the short window passes the daily counter still locks the login out.
        RateLimiter::clear("staff-mfa:{$owner->id}");
        $this->assertFalse(StaffMfa::lockedOut($owner));
        for ($i = 0; $i < 10; $i++) {
            RateLimiter::hit("staff-mfa-day:{$owner->id}", 86400);
        }
        $this->assertTrue(StaffMfa::lockedOut($owner));
    }

    public function test_the_secret_and_recovery_pages_are_never_cached_and_codes_wait_encrypted_in_the_session(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->passwordStep($owner);
        $secret = $this->secretFromSetupPage();
        $this->get(route('owner.mfa.setup'))->assertHeader('Cache-Control', 'no-store, private');

        $this->post(route('owner.mfa.setup.store'), ['code' => Totp::code($secret, Totp::step(time()))]);
        $held = session('staff_mfa.recovery_codes');
        $this->assertIsString($held);
        $this->assertDoesNotMatchRegularExpression('/[0-9a-f]{5}-[0-9a-f]{5}/', $held);
        $this->get(route('owner.mfa.recovery'))->assertHeader('Cache-Control', 'no-store, private');
    }

    public function test_the_guard_of_a_pending_state_is_bound(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->enrol($owner);
        $this->withSession(['staff_mfa.pending' => ['guard' => 'operator', 'user_id' => $owner->id, 'expires' => time() + 300, 'attempts' => 0]])
            ->get(route('owner.mfa.challenge'))->assertRedirect(route('owner.login'));
    }

    public function test_the_real_config_file_requires_mfa_unless_explicitly_false(): void
    {
        $read = function (?string $value): bool {
            $previous = [$_ENV['STAFF_MFA_REQUIRED'] ?? null, $_SERVER['STAFF_MFA_REQUIRED'] ?? null, getenv('STAFF_MFA_REQUIRED')];
            unset($_ENV['STAFF_MFA_REQUIRED'], $_SERVER['STAFF_MFA_REQUIRED']);
            putenv($value === null ? 'STAFF_MFA_REQUIRED' : 'STAFF_MFA_REQUIRED='.$value);
            try {
                if ($value !== null) {
                    $_ENV['STAFF_MFA_REQUIRED'] = $_SERVER['STAFF_MFA_REQUIRED'] = $value;
                }

                return (require config_path('staff_mfa.php'))['required'];
            } finally {
                unset($_ENV['STAFF_MFA_REQUIRED'], $_SERVER['STAFF_MFA_REQUIRED']);
                putenv($previous[2] === false ? 'STAFF_MFA_REQUIRED' : 'STAFF_MFA_REQUIRED='.$previous[2]);
                if ($previous[0] !== null) {
                    $_ENV['STAFF_MFA_REQUIRED'] = $previous[0];
                }
                if ($previous[1] !== null) {
                    $_SERVER['STAFF_MFA_REQUIRED'] = $previous[1];
                }
            }
        };

        $this->assertTrue($read(null), 'unset');
        $this->assertTrue($read(''), 'empty');
        $this->assertTrue($read('maybe'), 'garbage');
        $this->assertTrue($read('true'));
        $this->assertFalse($read('false'));
    }

    public function test_an_expired_pending_state_is_refused(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->enrol($owner);
        $this->withSession(['staff_mfa.pending' => ['guard' => 'owner', 'user_id' => $owner->id, 'expires' => time() - 1, 'attempts' => 0]])
            ->get(route('owner.mfa.challenge'))->assertRedirect(route('owner.login'));
    }

    public function test_no_pending_state_means_no_second_step_pages(): void
    {
        $this->get(route('owner.mfa.challenge'))->assertRedirect(route('owner.login'));
        $this->get(route('owner.mfa.setup'))->assertRedirect(route('owner.login'));
        $this->post(route('owner.mfa.verify'), ['code' => '123456'])->assertRedirect(route('owner.login'));
        $this->post(route('owner.mfa.setup.store'), ['code' => '123456'])->assertRedirect(route('owner.login'));
        $this->assertGuest('owner');
    }

    public function test_a_pending_state_of_one_area_is_useless_in_the_other_and_for_non_staff(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->passwordStep($owner);
        $this->get(route('operator.mfa.setup'))->assertRedirect(route('operator.login'));

        $customer = Customer::factory()->withUser()->create()->user;
        $this->withSession(['staff_mfa.pending' => ['guard' => 'owner', 'user_id' => $customer->id, 'expires' => time() + 300, 'attempts' => 0]])
            ->get(route('owner.mfa.setup'))->assertRedirect(route('owner.login'));
        $this->assertGuest('owner');
    }

    public function test_a_session_that_never_passed_the_second_step_does_not_open_either_area(): void
    {
        $this->actingAs($this->owner(), 'owner');
        $this->get(route('owner.dashboard'))->assertRedirect(route('owner.login'));

        $this->actingAs($this->operator(), 'operator');
        $this->get(route('operator.dashboard'))->assertRedirect(route('operator.login'));
    }

    public function test_the_operator_console_has_the_same_second_step(): void
    {
        $operator = $this->operator();
        $operator->forceFill(['password' => self::PASSWORD])->save();
        [$secret] = $this->enrol($operator, 'operator');

        $this->passwordStep($operator, 'operator');
        $this->assertGuest('operator');
        $this->post(route('operator.mfa.verify'), ['code' => Totp::code($secret, Totp::step(time()) + 1)])
            ->assertRedirect(route('operator.dashboard'));
        $this->assertAuthenticatedAs($operator, 'operator');
        $this->get(route('operator.dashboard'))->assertOk();
    }

    public function test_operator_sign_in_events_are_durable_audit_rows_without_secrets(): void
    {
        $operator = $this->operator();
        $operator->forceFill(['password' => self::PASSWORD])->save();
        [$secret, $codes] = $this->enrol($operator, 'operator');
        $this->assertSame(1, AdminAuditEvent::where('event', 'operator.mfa_enrolled')->where('actor_user_id', $operator->id)->count());

        // Wrong password: a row without the attempted email, password or a user id.
        $this->post(route('operator.login.store'), ['email' => $operator->email, 'password' => 'wrong-password'])->assertSessionHasErrors('email');
        $failed = AdminAuditEvent::where('event', 'operator.sign_in_failed')->sole();
        $this->assertNull($failed->actor_user_id);
        $this->assertSame(['stage' => 'password'], $failed->data);
        $this->assertSame('unknown', $failed->subject_key);

        // Wrong second-step code: a row for that operator.
        $this->passwordStep($operator, 'operator');
        $this->post(route('operator.mfa.verify'), ['code' => '000000'])->assertSessionHasErrors('code');
        $this->assertSame(['stage' => 'mfa'], AdminAuditEvent::where('event', 'operator.sign_in_failed')->where('actor_user_id', $operator->id)->sole()->data);

        // Successful sign-in with a code, sign-out, then a recovery code.
        $this->post(route('operator.mfa.verify'), ['code' => Totp::code($secret, Totp::step(time()) + 1)])->assertRedirect(route('operator.dashboard'));
        $this->post(route('operator.logout'));
        $this->passwordStep($operator, 'operator');
        $this->post(route('operator.mfa.verify'), ['code' => $codes[0]])->assertRedirect(route('operator.dashboard'));

        $this->assertSame(1, AdminAuditEvent::where('event', 'operator.mfa_recovery_used')->where('actor_user_id', $operator->id)->count());
        $this->assertGreaterThanOrEqual(2, AdminAuditEvent::where('event', 'operator.signed_in')->where('actor_user_id', $operator->id)->count());
        $this->assertGreaterThanOrEqual(2, AdminAuditEvent::where('event', 'operator.signed_out')->where('actor_user_id', $operator->id)->count());

        $rows = AdminAuditEvent::where('event', 'like', 'operator.%')->get();
        $this->assertSame(['operator'], $rows->whereNotNull('actor_user_id')->pluck('actor_type')->unique()->values()->all());
        $dump = $rows->toJson();
        foreach ([self::PASSWORD, 'wrong-password', $secret, $codes[0], $operator->email] as $secretValue) {
            $this->assertStringNotContainsString($secretValue, $dump);
        }
    }

    public function test_operator_sign_in_without_the_second_step_is_audited_too(): void
    {
        config(['staff_mfa.required' => false]);
        $operator = $this->operator();
        $operator->forceFill(['password' => self::PASSWORD])->save();

        $this->passwordStep($operator, 'operator');

        $this->assertAuthenticatedAs($operator, 'operator');
        $this->assertSame('operator', AdminAuditEvent::where('event', 'operator.signed_in')->sole()->actor_type);
    }

    public function test_a_wrong_password_never_reaches_the_second_step(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->post(route('owner.login.store'), ['email' => $owner->email, 'password' => 'wrong'])->assertSessionHasErrors('email');
        $this->get(route('owner.mfa.setup'))->assertRedirect(route('owner.login'));
    }

    public function test_enrolment_is_possible_exactly_once_a_reset_is_a_console_act(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        [$secret] = $this->enrol($owner);

        $this->passwordStep($owner);
        $this->get(route('owner.mfa.setup'))->assertRedirect(route('owner.mfa.challenge'));
        $this->post(route('owner.mfa.setup.store'), ['code' => Totp::code($secret, Totp::step(time()) + 1)])
            ->assertRedirect(route('owner.mfa.challenge'));
        $this->assertGuest('owner');

        $this->artisan('staff:mfa-reset', ['email' => $owner->email])->assertSuccessful();
        $this->assertSame(0, StaffMfaCredential::count());
        $this->assertTrue(AdminAuditEvent::where('event', 'owner.mfa_reset')->exists());
        $this->artisan('staff:mfa-reset', ['email' => 'nobody@example.com'])->assertFailed();
    }

    public function test_the_requirement_fails_closed_for_anything_but_an_explicit_false(): void
    {
        foreach ([true, 'yes', 'maybe', null, 1] as $value) {
            config(['staff_mfa.required' => $value]);
            $this->assertTrue(StaffMfa::required(), var_export($value, true));
        }
        config(['staff_mfa.required' => false]);
        $this->assertFalse(StaffMfa::required());
    }

    public function test_with_the_requirement_off_the_password_step_still_signs_in_as_before(): void
    {
        config(['staff_mfa.required' => false]);
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->passwordStep($owner);
        $this->assertAuthenticatedAs($owner, 'owner');
    }

    private function signedInOwner(): User
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        [$secret] = $this->enrol($owner);
        $this->passwordStep($owner);
        $this->post(route('owner.mfa.verify'), ['code' => Totp::code($secret, Totp::step(time()) + 1)])
            ->assertRedirect(route('owner.dashboard'));
        $this->get(route('owner.dashboard'))->assertOk();

        return $owner;
    }

    public function test_a_session_does_not_survive_removal_of_the_factor_even_if_it_was_not_scanned(): void
    {
        // An already running second-step request finishes after the reset scan: its session row exists,
        // so the proof itself must stop working (docs/STAFF_MFA.md).
        $owner = $this->signedInOwner();
        StaffMfaCredential::query()->where('user_id', $owner->id)->delete();
        Auth::forgetGuards();

        $this->get(route('owner.dashboard'))->assertRedirect(route('owner.login'));
    }

    public function test_a_session_does_not_survive_a_password_change_even_if_it_was_not_scanned(): void
    {
        $owner = $this->signedInOwner();
        $owner->forceFill(['password' => 'a-different-password-456'])->save();
        Auth::forgetGuards();

        $this->get(route('owner.dashboard'))->assertRedirect(route('owner.login'));
    }

    public function test_a_re_enrolled_credential_does_not_revive_an_old_proof(): void
    {
        $owner = $this->signedInOwner();
        $proof = session()->get('staff_mfa.verified.owner');
        StaffMfa::reset($owner);
        $this->flushSession();
        Auth::forgetGuards();
        $this->passwordStep($owner);
        $secret = $this->secretFromSetupPage();
        $this->post(route('owner.mfa.setup.store'), ['code' => Totp::code($secret, Totp::step(time()))]);
        $this->post(route('owner.logout'));

        $this->withSession(['staff_mfa.verified.owner' => $proof])->get(route('owner.dashboard'))
            ->assertRedirect(route('owner.login'));
    }

    public function test_a_second_step_in_flight_when_the_password_changes_does_not_sign_in(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        [$secret] = $this->enrol($owner);
        $this->passwordStep($owner);
        $owner->forceFill(['password' => 'a-different-password-456'])->save();

        $this->post(route('owner.mfa.verify'), ['code' => Totp::code($secret, Totp::step(time()) + 1)])
            ->assertRedirect(route('owner.login'));
        $this->assertGuest('owner');
    }

    public function test_an_oversized_code_is_refused_without_keeping_it_in_the_session(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        [, $codes] = $this->enrol($owner);
        $this->passwordStep($owner);
        $padded = $codes[0].'-'.str_repeat('0', 30);

        $this->post(route('owner.mfa.verify'), ['code' => $padded])->assertSessionHasErrors('code');
        $this->assertNull(session()->get('_old_input'));
        $this->assertStringNotContainsString($codes[0], json_encode(session()->all()));
        $this->assertGuest('owner');
    }

    public function test_a_reset_ends_a_pending_enrolment_even_if_its_request_resumes_afterwards(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->passwordStep($owner);
        $secret = $this->secretFromSetupPage();

        StaffMfa::reset($owner); // runs while the setup request is "in flight"

        $this->post(route('owner.mfa.setup.store'), ['code' => Totp::code($secret, Totp::step(time()))])
            ->assertRedirect(route('owner.login'));
        $this->assertSame(0, StaffMfaCredential::count());
        $this->assertGuest('owner');
    }

    public function test_enrolment_in_flight_when_the_generation_changes_installs_nothing(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->passwordStep($owner);
        $pending = session('staff_mfa.pending');
        $secret = Totp::generateSecret();

        StaffMfa::reset($owner);

        $this->assertFalse(StaffMfa::enrol($owner, $secret, Totp::code($secret, Totp::step(time())), $pending['pw'], $pending['gen']));
        $this->assertSame(0, StaffMfaCredential::count());
    }

    public function test_enrolment_with_a_password_proof_from_before_a_password_change_installs_nothing(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->passwordStep($owner);
        $pending = session('staff_mfa.pending');
        $owner->forceFill(['password' => 'a-different-password-456'])->save();
        $secret = Totp::generateSecret();

        $this->assertFalse(StaffMfa::enrol($owner, $secret, Totp::code($secret, Totp::step(time())), $pending['pw'], $pending['gen']));
        $this->assertSame(0, StaffMfaCredential::count());
    }

    public function test_a_password_changed_between_the_check_and_the_pending_record_is_not_bound(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $stale = User::query()->find($owner->id); // the snapshot the password was checked against
        $owner->forceFill(['password' => 'a-different-password-456'])->save();

        $this->assertFalse(StaffMfa::begin($this->app['session.store'], 'owner', $stale));
        $this->assertNull($this->app['session.store']->get('staff_mfa.pending'));
    }

    public function test_a_second_step_in_flight_when_the_mfa_is_reset_does_not_sign_in(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        [$secret] = $this->enrol($owner);
        $this->passwordStep($owner);
        StaffMfa::reset($owner);
        $this->withSession(['staff_mfa.pending' => session('staff_mfa.pending')]);

        $this->post(route('owner.mfa.verify'), ['code' => Totp::code($secret, Totp::step(time()) + 1)])
            ->assertRedirect(route('owner.login'));
        $this->assertGuest('owner');
    }

    public function test_the_password_step_never_rehashes_the_stored_password(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $before = DB::table('users')->where('id', $owner->id)->value('password');
        config(['hashing.bcrypt.rounds' => 12]); // would require a rehash of a cheaper stored hash

        $this->passwordStep($owner);

        $this->assertSame($before, DB::table('users')->where('id', $owner->id)->value('password'));
        $this->get(route('owner.mfa.setup'))->assertOk();
    }

    public function test_the_password_step_keeps_the_guards_timing_floor_for_unknown_and_wrong_logins(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $floor = 0.15; // the guard's timebox is 200 ms; leave slack for the clock

        $started = microtime(true);
        $this->post(route('owner.login.store'), ['email' => 'nobody@example.invalid', 'password' => 'x'])->assertSessionHasErrors('email');
        $this->assertGreaterThanOrEqual($floor, microtime(true) - $started);

        $started = microtime(true);
        $this->post(route('owner.login.store'), ['email' => $owner->email, 'password' => 'wrong'])->assertSessionHasErrors('email');
        $this->assertGreaterThanOrEqual($floor, microtime(true) - $started);
    }

    public function test_first_enrolment_is_refused_while_the_login_is_locked_out_and_installs_nothing(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->withoutMiddleware(ThrottleRequests::class);
        for ($i = 0; $i < (int) config('staff_mfa.lockout_failures'); $i++) {
            StaffMfa::hitFailure($owner);
        }
        $this->assertTrue(StaffMfa::lockedOut($owner));

        $this->passwordStep($owner);
        $secret = $this->secretFromSetupPage();
        $this->post(route('owner.mfa.setup.store'), ['code' => Totp::code($secret, Totp::step(time()))])
            ->assertSessionHasErrors('code');

        $this->assertNull(StaffMfa::credentialFor($owner));
        $this->assertGuest('owner');
    }

    public function test_a_refused_setup_removes_only_its_own_credential(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $secret = Totp::generateSecret();
        $pending = ['pw' => StaffMfa::freshPasswordFingerprint($owner), 'gen' => 0];
        $a = StaffMfa::enrol($owner, $secret, Totp::code($secret, Totp::step(time())), $pending['pw'], 0);
        StaffMfa::reset($owner);
        $secretB = Totp::generateSecret();
        $b = StaffMfa::enrol($owner, $secretB, Totp::code($secretB, Totp::step(time())), $pending['pw'], 1);

        StaffMfa::discardCredential($owner, $a['epoch']);

        $this->assertSame($b['epoch'], StaffMfaCredential::first()->proof_token);
        $this->assertSame(1, StaffMfa::generation($owner->id));
    }

    /** The inline QR code on a setup page, or null when the page has none. */
    private function qrSvg(string $page): ?string
    {
        if (preg_match('~<figure[^>]*data-testid="mfa-qr"[^>]*>\s*(<svg\b.*?</svg>)~s', $page, $match) !== 1) {
            return null;
        }

        return $match[1];
    }

    public function test_the_setup_page_shows_a_server_rendered_qr_code_of_the_provisioning_uri_in_both_areas(): void
    {
        $owner = $this->owner(['password' => self::PASSWORD]);
        $operator = $this->operator();
        $operator->forceFill(['password' => self::PASSWORD])->save();

        foreach (['owner' => $owner, 'operator' => $operator] as $area => $user) {
            $this->passwordStep($user, $area);
            $response = $this->get(route("{$area}.mfa.setup"))->assertOk()->assertHeader('Cache-Control', 'no-store, private');
            $page = $response->getContent();
            $this->assertSame(1, preg_match('~data-testid="mfa-secret">([A-Z2-7 ]+)<~', $page, $match), $area);
            $secret = str_replace(' ', '', $match[1]);

            // The standard provisioning URI, with the same parameters the verification path uses.
            $uri = Totp::uri($secret, $user->email, 'WP CareGrid');
            $this->assertSame(
                'otpauth://totp/WP%20CareGrid%3A'.rawurlencode($user->email).'?secret='.$secret
                    .'&issuer=WP%20CareGrid&algorithm=SHA1&digits=6&period=30',
                $uri,
            );

            // The QR code encodes exactly that URI and is inline SVG: nothing is fetched to draw it.
            $svg = $this->qrSvg($page);
            $this->assertNotNull($svg, "{$area}: QR code present");
            $qr = QrCode::encode($uri);
            $this->assertSame($qr->toMatrixString(), QrCodeTest::matrixFromSvg($svg, $qr->size(), 4), $area);
            $this->assertStringNotContainsString($secret, $svg);
            foreach (['<script', '<img', '<iframe', '<object', '<embed', '<image', 'href'] as $forbidden) {
                $this->assertStringNotContainsStringIgnoringCase($forbidden, $svg, $area);
            }

            // The whole page loads nothing from anywhere else and runs no script.
            $this->assertStringNotContainsStringIgnoringCase('<script', $page, $area);
            $this->assertStringNotContainsStringIgnoringCase('<img', $page, $area);
            preg_match_all('~\b(?:src|href|action)="([^"]*)"~i', $page, $urls);
            foreach ($urls[1] as $url) {
                $this->assertTrue(str_starts_with($url, (string) config('app.url')) || str_starts_with($url, '/') || str_starts_with($url, '#'), "{$area}: {$url}");
            }

            // The manual key stays as a fallback, and the flow is unchanged: the app's code confirms enrolment.
            $this->post(route("{$area}.mfa.setup.store"), ['code' => Totp::code($secret, Totp::step(time()))])
                ->assertRedirect(route("{$area}.mfa.recovery"));
            $recovery = $this->get(route("{$area}.mfa.recovery"))->assertOk()->getContent();
            $this->assertNull($this->qrSvg($recovery), "{$area}: no QR next to the recovery codes");
            $this->assertStringNotContainsString($secret, $recovery);
            $this->post(route("{$area}.logout"));

            // Once the credential is confirmed the QR code is never shown again.
            $this->passwordStep($user, $area);
            $this->get(route("{$area}.mfa.setup"))->assertRedirect(route("{$area}.mfa.challenge"));
            $challenge = $this->get(route("{$area}.mfa.challenge"))->assertOk()->getContent();
            $this->assertNull($this->qrSvg($challenge), $area);
            $this->assertStringNotContainsString('data-testid="mfa-qr"', $challenge);
            $this->assertStringNotContainsString($secret, $challenge);
            $this->assertStringNotContainsString('otpauth://', $challenge);
            $this->post(route("{$area}.mfa.verify"), ['code' => Totp::code($secret, Totp::step(time()) + 1)])
                ->assertRedirect(route("{$area}.dashboard"));
            $this->post(route("{$area}.logout"));
        }
    }

    public function test_the_qr_code_is_shown_only_on_a_pending_setup_step(): void
    {
        $this->get(route('owner.mfa.setup'))->assertRedirect(route('owner.login'));
        $this->get(route('operator.mfa.setup'))->assertRedirect(route('operator.login'));

        // A pending owner step does not open the operator setup page, and vice versa.
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->passwordStep($owner);
        $this->get(route('operator.mfa.setup'))->assertRedirect(route('operator.login'));
        $this->assertNotNull($this->qrSvg($this->get(route('owner.mfa.setup'))->assertOk()->getContent()));
    }

    public function test_the_qr_code_keeps_the_existing_content_security_policy(): void
    {
        config(['http.csp.mode' => 'enforce']);
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->passwordStep($owner);

        $response = $this->get(route('owner.mfa.setup'))->assertOk();
        $policy = (string) $response->headers->get('Content-Security-Policy');
        $this->assertStringContainsString("default-src 'self'", $policy);
        $this->assertStringContainsString("img-src 'self' data:", $policy);
        $this->assertStringContainsString("object-src 'none'", $policy);
        $this->assertNotNull($this->qrSvg($response->getContent()));
    }

    public function test_neither_the_setup_secret_nor_the_provisioning_uri_is_logged_or_held_in_plain_text(): void
    {
        $logged = [];
        Event::listen(MessageLogged::class, function (MessageLogged $event) use (&$logged): void {
            $logged[] = $event->message.' '.json_encode($event->context);
        });
        $owner = $this->owner(['password' => self::PASSWORD]);
        $this->passwordStep($owner);
        $secret = $this->secretFromSetupPage();
        $this->assertStringNotContainsString($secret, (string) session('staff_mfa.setup_secret'));
        $this->post(route('owner.mfa.setup.store'), ['code' => '000000'])->assertSessionHasErrors('code');
        $this->get(route('owner.mfa.setup'))->assertOk();
        $this->post(route('owner.mfa.setup.store'), ['code' => Totp::code($secret, Totp::step(time()))])
            ->assertRedirect(route('owner.mfa.recovery'));

        $this->assertNotEmpty($logged, 'the refused step is logged');
        foreach ($logged as $line) {
            $this->assertStringNotContainsString($secret, $line);
            $this->assertStringNotContainsString('otpauth', $line);
        }
        $this->assertStringNotContainsString($secret, json_encode(AdminAuditEvent::all()->toArray()));
    }
}
