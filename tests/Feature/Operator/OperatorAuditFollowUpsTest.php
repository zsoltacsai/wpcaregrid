<?php

namespace Tests\Feature\Operator;

use App\Http\Controllers\Operator\LoginController;
use App\Models\AdminAuditEvent;
use App\Models\User;
use App\Operator\Permission;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Password;
use Tests\TestCase;

/**
 * AppSec follow-ups of PR #541 and #543 (docs/PRODUCTION_OPERATOR_CONSOLE.md, "Audit"): rate-limited audit rows for
 * failed unauthenticated operator sign-ins, a durable operator.invitation_accepted row, an operator.session_ended row
 * for every session EnsureOperator ends, and strict reading of the synthetic fixture switches. Production-profile
 * session ends are tested through the real gate in ProductionOperatorConsoleSessionTest.
 */
class OperatorAuditFollowUpsTest extends TestCase
{
    use RefreshDatabase;

    private const PASSWORD = 'operator-password-1';

    private function failedSignIn(string $email, string $address): void
    {
        $this->withServerVariables(['REMOTE_ADDR' => $address])
            ->post(route('operator.login.store'), ['email' => $email, 'password' => 'wrong-password'])
            ->assertSessionHasErrors('email');
    }

    private function failureRows(): int
    {
        return AdminAuditEvent::where('event', 'operator.sign_in_failed')->count();
    }

    public function test_failed_password_steps_write_one_row_per_address_per_window_but_every_failure_is_logged(): void
    {
        Log::spy();
        foreach (range(1, 5) as $i) {
            $this->failedSignIn("nobody{$i}@example.com", '198.51.100.7');
        }
        $this->assertSame(1, $this->failureRows(), 'one row for one address inside the window');
        Log::shouldHaveReceived('notice')->with('Operator sign-in refused.', ['ip' => '198.51.100.7'])->times(5);

        $this->failedSignIn('nobody6@example.com', '198.51.100.8');
        $this->assertSame(2, $this->failureRows(), 'another address gets its own row');

        $this->travel(LoginController::FAILURE_AUDIT_PER_ADDRESS_SECONDS + 60)->seconds();
        $this->failedSignIn('nobody7@example.com', '198.51.100.7');
        $this->assertSame(3, $this->failureRows(), 'the same address again after the window');

        $row = AdminAuditEvent::where('event', 'operator.sign_in_failed')->latest('id')->first();
        $this->assertNull($row->actor_user_id);
        $this->assertSame('unknown', $row->subject_key);
        $this->assertSame(['stage' => 'password'], $row->data);
        $this->assertStringNotContainsString('nobody', json_encode($row->getAttributes(), JSON_THROW_ON_ERROR));
    }

    public function test_many_addresses_cannot_flood_the_audit_table(): void
    {
        $limit = LoginController::FAILURE_AUDIT_PER_HOUR;
        foreach (range(1, $limit + 10) as $i) {
            $this->failedSignIn("nobody{$i}@example.com", "198.51.100.{$i}");
        }
        $this->assertSame($limit, $this->failureRows());

        $this->travel(61)->minutes();
        $this->failedSignIn('later@example.com', '198.51.100.250');
        $this->assertSame($limit + 1, $this->failureRows(), 'the hourly budget renews');
    }

    public function test_a_successful_sign_in_is_unaffected_by_the_failure_budget(): void
    {
        $operator = User::factory()->operator([Permission::WebsitesView])->create(['password' => self::PASSWORD]);
        foreach (range(1, 3) as $i) {
            $this->failedSignIn("nobody{$i}@example.com", '127.0.0.1');
        }
        $this->post(route('operator.login.store'), ['email' => $operator->email, 'password' => self::PASSWORD])->assertRedirect(route('operator.dashboard'));
        $this->assertSame(1, AdminAuditEvent::where('event', 'operator.signed_in')->count());
    }

    public function test_an_accepted_operator_invitation_is_a_durable_audit_row_without_secrets(): void
    {
        $operator = User::factory()->operator([Permission::WebsitesView])->create(['email' => 'invited@example.com']);
        $operator->forceFill(['email_verified_at' => null])->save();
        $token = Password::broker('staff_invitations')->createToken($operator);

        $this->post('/staff/activate', ['token' => $token, 'email' => $operator->email, 'password' => 'A-new-password-123', 'password_confirmation' => 'A-new-password-123'])
            ->assertRedirect(route('operator.login'));

        $row = AdminAuditEvent::where('event', 'operator.invitation_accepted')->sole();
        $this->assertSame($operator->id, $row->actor_user_id);
        $this->assertSame('operator', $row->actor_type);
        $this->assertSame((string) $operator->id, $row->subject_key);
        $this->assertSame(['operator' => $operator->id], $row->data);
        $serialised = json_encode($row->getAttributes(), JSON_THROW_ON_ERROR);
        foreach ([$token, 'invited@example.com', 'A-new-password-123'] as $secret) {
            $this->assertStringNotContainsString($secret, $serialised);
        }

        // A refused activation (the token is used up) writes no acceptance row.
        $this->post('/staff/activate', ['token' => $token, 'email' => $operator->email, 'password' => 'A-new-password-123', 'password_confirmation' => 'A-new-password-123'])
            ->assertSessionHasErrors('email');
        $this->assertSame(1, AdminAuditEvent::where('event', 'operator.invitation_accepted')->count());
    }

    public function test_an_owner_activation_writes_no_operator_row(): void
    {
        $owner = User::factory()->owner()->create(['email_verified_at' => null]);
        $token = Password::broker('staff_invitations')->createToken($owner);
        $this->post('/staff/activate', ['token' => $token, 'email' => $owner->email, 'password' => 'A-new-password-123', 'password_confirmation' => 'A-new-password-123'])
            ->assertRedirect(route('owner.login'));
        $this->assertSame(0, AdminAuditEvent::where('event', 'like', 'operator.%')->count());
    }

    public function test_a_session_ended_by_the_console_is_audited_with_its_reason(): void
    {
        $operator = User::factory()->operator([Permission::WebsitesView])->create(['password' => self::PASSWORD]);
        foreach ([
            'not_active_operator' => fn () => DB::table('users')->where('id', $operator->id)->update(['operator_disabled_at' => now()]),
        ] as $reason => $change) {
            $this->post(route('operator.login.store'), ['email' => $operator->email, 'password' => self::PASSWORD])->assertRedirect(route('operator.dashboard'));
            $this->get(route('operator.dashboard'))->assertOk();
            $change();
            Auth::forgetGuards();
            $this->get(route('operator.dashboard'))->assertRedirect(route('operator.login'));
            $this->assertGuest('operator');

            $row = AdminAuditEvent::where('event', 'operator.session_ended')->sole();
            $this->assertSame(['reason' => $reason], $row->data);
            $this->assertSame($operator->id, $row->actor_user_id);
            $this->assertSame((string) $operator->id, $row->subject_key);
        }

        // An explicit sign-out stays operator.signed_out and is not a forced end.
        DB::table('users')->where('id', $operator->id)->update(['operator_disabled_at' => null]);
        Cache::flush();
        $this->post(route('operator.login.store'), ['email' => $operator->email, 'password' => self::PASSWORD])->assertRedirect(route('operator.dashboard'));
        $this->post(route('operator.logout'))->assertRedirect(route('operator.login'));
        $this->assertSame(1, AdminAuditEvent::where('event', 'operator.session_ended')->count());
        $this->assertSame(1, AdminAuditEvent::where('event', 'operator.signed_out')->count());
    }

    public function test_the_synthetic_fixture_switches_are_read_strictly(): void
    {
        $keys = ['SYNTHETIC_FIXTURE_PROVISIONING_ENABLED' => 'provisioning_enabled', 'SYNTHETIC_FIXTURE_CONTROLLED_EXECUTION_ENABLED' => 'controlled_execution_enabled',
            'M8_SYNTHETIC_SECURITY_SCAN_ENABLED' => 'security_scan_enabled'];
        foreach (['off' => false, 'no' => false, 'disabled' => false, '' => false, 'false' => false, '0' => false, 'true' => true, '1' => true, 'on' => true, 'yes' => true] as $raw => $expected) {
            $config = $this->withEnv(array_fill_keys(array_keys($keys), $raw), fn () => require config_path('synthetic_fixtures.php'));
            foreach ($keys as $key) {
                $this->assertSame($expected, $config[$key], "{$key}={$raw}");
            }
        }
        $unset = $this->withEnv(array_fill_keys(array_keys($keys), null), fn () => require config_path('synthetic_fixtures.php'));
        foreach ($keys as $key) {
            $this->assertFalse($unset[$key], "{$key} unset");
        }
    }

    /** @param array<string, ?string> $values null unsets */
    private function withEnv(array $values, callable $callback): mixed
    {
        $previous = [];
        foreach ($values as $name => $value) {
            $previous[$name] = [$_ENV[$name] ?? null, $_SERVER[$name] ?? null, getenv($name)];
            unset($_ENV[$name], $_SERVER[$name]);
            putenv($name);
            if ($value !== null) {
                putenv($name.'='.$value);
                $_ENV[$name] = $_SERVER[$name] = $value;
            }
        }
        try {
            return $callback();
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
