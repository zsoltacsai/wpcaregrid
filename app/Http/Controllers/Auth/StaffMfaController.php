<?php

namespace App\Http\Controllers\Auth;

use App\Auth\StaffMfa;
use App\Auth\Totp;
use App\Http\Controllers\Controller;
use App\Models\User;
use App\Owner\AdminAudit;
use App\Release\ProductionOperatorConsole;
use App\Release\ProductionOwnerProfile;
use App\Support\QrCode;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\Crypt;
use Illuminate\Support\Facades\Log;

/**
 * Second sign-in step for owners and operators (docs/STAFF_MFA.md). The guard comes from a
 * fixed route default, never from the request. Nothing here signs in anyone who has not
 * passed the password step in this same session.
 */
class StaffMfaController extends Controller
{
    /** Set by complete() when it refused to sign in. */
    private bool $refused = false;

    public function challenge(Request $request): Response|RedirectResponse
    {
        [$guard, $pending, $user] = $this->context($request);
        if ($user === null) {
            return $this->toLogin($guard);
        }
        if (StaffMfa::credentialFor($user) === null) {
            return redirect()->route("{$guard}.mfa.setup");
        }

        return $this->page('staff-mfa.challenge', $this->view($guard));
    }

    public function verify(Request $request): RedirectResponse
    {
        $input = $this->codeInput($request, 32);
        if ($input === null) {
            return back()->withErrors(['code' => __('staff_mfa.challenge_failed')]);
        }
        [$guard, $pending, $user] = $this->context($request);
        if ($user === null) {
            return $this->toLogin($guard);
        }
        if (StaffMfa::credentialFor($user) === null) {
            return redirect()->route("{$guard}.mfa.setup");
        }

        $totp = preg_match('/^[0-9 ]{6,7}$/D', $input) === 1;
        $epoch = StaffMfa::lockedOut($user)
            ? null
            : ($totp ? StaffMfa::verifyTotp($user, $input) : StaffMfa::consumeRecoveryCode($user, $input));
        if ($epoch === null) {
            return $this->failed($request, $guard, $pending, $user, 'staff_mfa.challenge_failed');
        }
        if (! $totp) {
            $this->audit($guard, $user, 'mfa_recovery_used');
        }

        return $this->complete($request, $guard, $pending, $user, $epoch);
    }

    public function setup(Request $request): Response|RedirectResponse
    {
        [$guard, $pending, $user] = $this->context($request);
        if ($user === null) {
            return $this->toLogin($guard);
        }
        if (StaffMfa::credentialFor($user) !== null) {
            return redirect()->route("{$guard}.mfa.challenge");
        }
        $secret = StaffMfa::newSetupSecret($request->session());
        $uri = Totp::uri($secret, $user->email, (string) config('staff_mfa.issuer'));

        return $this->page('staff-mfa.setup', $this->view($guard) + [
            'secret' => trim(chunk_split($secret, 4, ' ')),
            'uri' => $uri,
            // Rendered here and inlined: the provisioning URI (it carries the secret) never leaves the server.
            'qr' => QrCode::encode($uri)->toSvg(4, 200, __('staff_mfa.setup_qr_label')),
        ]);
    }

    public function storeSetup(Request $request): RedirectResponse
    {
        $input = $this->codeInput($request, 16);
        if ($input === null) {
            return back()->withErrors(['code' => __('staff_mfa.setup_failed')]);
        }
        [$guard, $pending, $user] = $this->context($request);
        if ($user === null) {
            return $this->toLogin($guard);
        }
        if (StaffMfa::credentialFor($user) !== null) {
            return redirect()->route("{$guard}.mfa.challenge");
        }

        if (StaffMfa::lockedOut($user)) {
            // First enrolment is password-only, so it honours the per-login lockout like the challenge does.
            return $this->failed($request, $guard, $pending, $user, 'staff_mfa.setup_failed');
        }

        $secret = StaffMfa::newSetupSecret($request->session());
        $enrolled = StaffMfa::enrol($user, $secret, $input, $pending['pw'], $pending['gen']);
        if ($enrolled === false) {
            StaffMfa::clearPending($request->session());

            return $this->toLogin($guard)->withErrors(['email' => __('staff_mfa.session_ended')]);
        }
        if ($enrolled === null) {
            return $this->failed($request, $guard, $pending, $user, 'staff_mfa.setup_failed');
        }
        $this->audit($guard, $user, 'mfa_enrolled');
        $request->session()->put('staff_mfa.recovery_codes', Crypt::encryptString(json_encode($enrolled['codes'], JSON_THROW_ON_ERROR)));

        $done = $this->complete($request, $guard, $pending, $user, $enrolled['epoch'], intended: false);
        if ($this->refused) {
            // The login changed between the credential write and completion: leave no authenticator behind.
            $request->session()->forget('staff_mfa.recovery_codes');
            StaffMfa::discardCredential($user, $enrolled['epoch']);

            return $done;
        }

        return redirect()->route("{$guard}.mfa.recovery");
    }

    public function recovery(Request $request): Response|RedirectResponse
    {
        $guard = $this->guard($request);
        $codes = null;
        $sealed = $request->session()->pull('staff_mfa.recovery_codes');
        if (is_string($sealed)) {
            try {
                $codes = json_decode(Crypt::decryptString($sealed), true);
            } catch (\Throwable) {
                $codes = null;
            }
        }
        if (! is_array($codes) || $codes === []) {
            return redirect()->route("{$guard}.dashboard");
        }

        return $this->page('staff-mfa.recovery', $this->view($guard) + ['codes' => $codes, 'home' => route("{$guard}.dashboard")]);
    }

    /**
     * The submitted code, or null when it is missing or oversized. Deliberately not `$request->validate()`:
     * a validation failure would flash the submitted input (an unused recovery code) into the session.
     */
    private function codeInput(Request $request, int $max): ?string
    {
        $code = $request->input('code');

        return is_string($code) && $code !== '' && strlen($code) <= $max ? $code : null;
    }

    /** @return array{0: string, 1: array|null, 2: User|null} */
    private function context(Request $request): array
    {
        $guard = $this->guard($request);
        $pending = StaffMfa::pending($request->session(), $guard);
        $user = $pending === null ? null : User::query()->find($pending['user_id']);
        if ($user !== null && (! $this->eligible($guard, $user)
                || ! hash_equals($pending['pw'], (string) StaffMfa::freshPasswordFingerprint($user))
                || StaffMfa::generation($user->id) !== $pending['gen'])) {
            StaffMfa::clearPending($request->session());
            $user = null;
        }

        return [$guard, $pending, $user];
    }

    private function guard(Request $request): string
    {
        $guard = $request->route()?->defaults['staff_guard'] ?? null;
        abort_unless(is_string($guard) && in_array($guard, StaffMfa::GUARDS, true), 404);

        return $guard;
    }

    /** The same identity rules as the password step and the area middleware. */
    private function eligible(string $guard, User $user): bool
    {
        if ($user->customer()->exists()) {
            return false;
        }
        if ($guard === 'owner') {
            return $user->isOwner() && $user->hasVerifiedEmail()
                && (config('marketing_release.profile') !== 'production_owner'
                    || app(ProductionOwnerProfile::class)->allowsUser($user));
        }

        return $user->isActiveOperator()
            && (config('marketing_release.profile') !== 'production_owner'
                || app(ProductionOperatorConsole::class)->allowsUser($user));
    }

    private function failed(Request $request, string $guard, ?array $pending, User $user, string $message): RedirectResponse
    {
        StaffMfa::hitFailure($user);
        StaffMfa::recordFailure($request->session(), $pending);
        Log::notice('Staff MFA step refused.', ['guard' => $guard, 'user' => $user->id, 'ip' => $request->ip()]);
        if ($guard === 'operator') {
            AdminAudit::record($user, 'operator.sign_in_failed', 'operator', (string) $user->id, ['stage' => 'mfa']);
        }
        if (StaffMfa::pending($request->session(), $guard) === null) {
            return $this->toLogin($guard)->withErrors(['email' => __('staff_mfa.too_many')]);
        }

        return back()->withErrors(['code' => __($message)]);
    }

    private function complete(Request $request, string $guard, array $pending, User $user, string $epoch, bool $intended = true): RedirectResponse
    {
        // The account may have changed while this request ran (password reset, MFA reset): complete only
        // for the identity and password the password step saw, and bind the session to the verified credential.
        $fresh = User::query()->find($user->id);
        $fingerprint = $fresh === null ? null : StaffMfa::freshPasswordFingerprint($fresh);
        $generation = $fresh === null ? null : StaffMfa::generation($fresh->id);
        if ($fresh === null || $fingerprint === null || ! hash_equals($pending['pw'], $fingerprint)
            || $generation !== $pending['gen'] || ! $this->eligible($guard, $fresh)) {
            $this->refused = true;
            StaffMfa::clearPending($request->session());

            return $this->toLogin($guard)->withErrors(['email' => __('staff_mfa.session_ended')]);
        }
        $user = $fresh;
        StaffMfa::clearFailures($user);
        Auth::guard($guard)->login($user);
        $request->session()->regenerate();
        StaffMfa::clearPending($request->session());
        StaffMfa::markVerified($request->session(), $guard, $user, $epoch, $fingerprint, $pending['gen']);
        if ($guard === 'operator') {
            // Production operator sessions: absolute lifetime and configuration epoch (checked by EnsureOperator).
            app(ProductionOperatorConsole::class)->stampSession($request->session());
        }
        $this->audit($guard, $user, 'signed_in');

        $home = route("{$guard}.dashboard");
        if (! $intended) {
            return redirect()->to($home);
        }
        $target = (string) $request->session()->pull('url.intended', '');

        return redirect()->to(str_starts_with($target, $home) ? $target : $home);
    }

    /** @param  'signed_in'|'mfa_enrolled'|'mfa_recovery_used'  $event */
    private function audit(string $guard, User $user, string $event): void
    {
        if ($guard === 'owner') {
            AdminAudit::record($user, "owner.{$event}", 'owner', (string) $user->id);

            return;
        }
        AdminAudit::record($user, "operator.{$event}", 'operator', (string) $user->id);
    }

    /** Pages that show a secret or one-time codes are never cached. */
    private function page(string $view, array $data): Response
    {
        return response()->view($view, $data)->withHeaders(['Cache-Control' => 'no-store, private']);
    }

    /** @return array<string, string> */
    private function view(string $guard): array
    {
        return [
            'guard' => $guard,
            'area' => $guard === 'owner' ? __('owner.area') : __('operator.console'),
            'loginRoute' => route("{$guard}.login"),
        ];
    }

    private function toLogin(string $guard): RedirectResponse
    {
        return redirect()->route("{$guard}.login");
    }
}
