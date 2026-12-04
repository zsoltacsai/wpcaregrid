<?php

namespace App\Auth;

use App\Models\StaffMfaCredential;
use App\Models\User;
use Illuminate\Contracts\Session\Session;
use Illuminate\Support\Facades\Crypt;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\RateLimiter;

/**
 * Mandatory second factor for the owner and operator guards. The password step never
 * signs anyone in while MFA is required: it only records a short-lived pending state
 * in the session. The guard is logged in only after a valid TOTP or recovery code.
 */
final class StaffMfa
{
    public const GUARDS = ['owner', 'operator'];

    /** Wrong second-step codes per login across all sessions and IPs: a restarted session does not reset it. */
    public static function lockedOut(User $user): bool
    {
        return RateLimiter::tooManyAttempts("staff-mfa:{$user->id}", (int) config('staff_mfa.lockout_failures'))
            || RateLimiter::tooManyAttempts("staff-mfa-day:{$user->id}", (int) config('staff_mfa.daily_failures'));
    }

    /** Counts a wrong code. While locked out nothing is counted, so the lockout never extends itself. */
    public static function hitFailure(User $user): void
    {
        if (self::lockedOut($user)) {
            return;
        }
        RateLimiter::hit("staff-mfa:{$user->id}", 60 * (int) config('staff_mfa.lockout_minutes'));
        RateLimiter::hit("staff-mfa-day:{$user->id}", 86400);
    }

    public static function clearFailures(User $user): void
    {
        RateLimiter::clear("staff-mfa:{$user->id}");
        RateLimiter::clear("staff-mfa-day:{$user->id}");
    }

    public static function required(): bool
    {
        return config('staff_mfa.required') !== false;
    }

    public static function credentialFor(User $user): ?StaffMfaCredential
    {
        return StaffMfaCredential::query()->where('user_id', $user->id)->whereNotNull('confirmed_at')->first();
    }

    /** @return array{guard: string, user_id: int, expires: int, attempts: int}|null */
    public static function pending(Session $session, string $guard): ?array
    {
        $pending = $session->get('staff_mfa.pending');
        if (! is_array($pending) || ($pending['guard'] ?? null) !== $guard
            || ! is_int($pending['user_id'] ?? null) || ! is_int($pending['expires'] ?? null)
            || ! is_int($pending['attempts'] ?? null)) {
            return null;
        }
        if ($pending['expires'] < time() || $pending['attempts'] >= (int) config('staff_mfa.max_attempts')) {
            self::clearPending($session);

            return null;
        }

        return $pending;
    }

    public static function begin(Session $session, string $guard, User $user): void
    {
        $session->forget(['staff_mfa.setup_secret', 'staff_mfa.recovery_codes']);
        $session->put('staff_mfa.pending', [
            'guard' => $guard,
            'user_id' => $user->id,
            'expires' => time() + 60 * (int) config('staff_mfa.pending_minutes'),
            'attempts' => 0,
        ]);
    }

    public static function clearPending(Session $session): void
    {
        $session->forget(['staff_mfa.pending', 'staff_mfa.setup_secret']);
    }

    public static function recordFailure(Session $session, array $pending): void
    {
        $pending['attempts']++;
        $session->put('staff_mfa.pending', $pending);
    }

    /** Session proof that this guard session completed the second factor for this login. */
    public static function markVerified(Session $session, string $guard, User $user): void
    {
        $session->put("staff_mfa.verified.{$guard}", $user->id);
    }

    public static function sessionVerified(Session $session, string $guard, ?User $user): bool
    {
        return $user !== null && $session->get("staff_mfa.verified.{$guard}") === $user->id;
    }

    public static function newSetupSecret(Session $session): string
    {
        $encrypted = $session->get('staff_mfa.setup_secret');
        if (is_string($encrypted)) {
            try {
                return Crypt::decryptString($encrypted);
            } catch (\Throwable) {
                // fall through to a fresh secret
            }
        }
        $secret = Totp::generateSecret();
        $session->put('staff_mfa.setup_secret', Crypt::encryptString($secret));

        return $secret;
    }

    /** Verify the code against the user's credential; one use per time step. */
    public static function verifyTotp(User $user, string $input): bool
    {
        return DB::transaction(function () use ($user, $input): bool {
            $credential = StaffMfaCredential::query()->where('user_id', $user->id)
                ->whereNotNull('confirmed_at')->lockForUpdate()->first();
            if ($credential === null) {
                return false;
            }
            $step = Totp::verify($credential->secret, $input, time(), $credential->last_used_step);
            if ($step === null) {
                return false;
            }
            $credential->forceFill(['last_used_step' => $step])->save();

            return true;
        });
    }

    /** Consume one unused recovery code. */
    public static function consumeRecoveryCode(User $user, string $input): bool
    {
        $normalised = self::normaliseRecoveryCode($input);
        if ($normalised === null) {
            return false;
        }

        return DB::transaction(function () use ($user, $normalised): bool {
            $credential = StaffMfaCredential::query()->where('user_id', $user->id)
                ->whereNotNull('confirmed_at')->lockForUpdate()->first();
            if ($credential === null) {
                return false;
            }
            $hash = self::hashRecoveryCode($normalised);
            $remaining = [];
            $found = false;
            foreach ($credential->recovery_codes as $stored) {
                if (! $found && is_string($stored) && hash_equals($stored, $hash)) {
                    $found = true;

                    continue;
                }
                $remaining[] = $stored;
            }
            if ($found) {
                $credential->forceFill(['recovery_codes' => $remaining])->save();
            }

            return $found;
        });
    }

    /**
     * Confirm a first enrolment: the secret is stored only after the user proved they hold it.
     *
     * @return list<string>|null the recovery codes, shown once, or null if the code is wrong
     */
    public static function enrol(User $user, string $secret, string $input): ?array
    {
        $step = Totp::verify($secret, $input, time());
        if ($step === null) {
            return null;
        }

        return DB::transaction(function () use ($user, $secret, $step): ?array {
            if (StaffMfaCredential::query()->where('user_id', $user->id)->lockForUpdate()->exists()) {
                return null; // enrolment is possible exactly once; a reset is an explicit console act
            }
            $codes = [];
            for ($i = 0; $i < (int) config('staff_mfa.recovery_codes'); $i++) {
                $codes[] = self::formatRecoveryCode(bin2hex(random_bytes(10)));
            }
            StaffMfaCredential::create([
                'user_id' => $user->id,
                'secret' => $secret,
                'recovery_codes' => array_map(fn (string $code) => self::hashRecoveryCode(self::normaliseRecoveryCode($code)), $codes),
                'last_used_step' => $step,
                'confirmed_at' => now(),
            ]);

            return $codes;
        });
    }

    /** Remove the credential, sign the login out everywhere (including a pending second step) and clear its lockout. */
    public static function reset(User $user): bool
    {
        $removed = StaffMfaCredential::query()->where('user_id', $user->id)->delete() > 0;
        app(SessionRevoker::class)->revoke($user);
        self::clearFailures($user);

        return $removed;
    }

    public static function normaliseRecoveryCode(string $input): ?string
    {
        $code = strtolower(str_replace(['-', ' '], '', trim($input)));

        return preg_match('/^[0-9a-f]{20}$/D', $code) === 1 ? $code : null;
    }

    private static function formatRecoveryCode(string $hex): string
    {
        return implode('-', str_split($hex, 5));
    }

    private static function hashRecoveryCode(string $normalised): string
    {
        return hash_hmac('sha256', $normalised, (string) config('app.key'));
    }
}
