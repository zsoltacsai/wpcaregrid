<?php

namespace App\Http\Controllers\Auth;

use App\Auth\SessionRevoker;
use App\Http\Controllers\Controller;
use App\Models\User;
use App\Owner\AdminAudit;
use App\Release\ProductionOperatorConsole;
use App\Release\ProductionOwnerProfile;
use Illuminate\Contracts\View\View;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Password;
use Illuminate\Support\Facades\Validator;
use Illuminate\Support\Str;
use Illuminate\Support\Timebox;
use Illuminate\Support\ViewErrorBag;
use Illuminate\Validation\Rules\Password as PasswordRule;

/**
 * An invited operator or owner sets their own password (the
 * `staff_invitations` broker: hashed, single-use, expiring tokens in a
 * table of their own). Nobody is signed in here; they sign in on their own
 * login page afterwards. Customer logins and disabled operators are refused.
 */
class StaffActivationController extends Controller
{
    /**
     * Minimum duration of every refused activation, in microseconds. It is longer than the invitation broker's own
     * 200 ms timebox, so an address that is not eligible (not staff, not pinned, console closed) answers as late as an
     * eligible address with a wrong token: the timing does not reveal who is pinned in PRODUCTION_OPERATOR_EMAILS.
     */
    public const REFUSAL_FLOOR_MICROSECONDS = 300_000;

    public function showFragment(): View
    {
        abort_unless(config('marketing_release.profile') === 'production_owner', 404);

        return view('auth.staff-activate', ['token' => '', 'email' => null]);
    }

    public function show(Request $request, string $token): View
    {
        return view('auth.staff-activate', ['token' => $token, 'email' => is_string($request->query('email')) ? $request->query('email') : null]);
    }

    public function store(Request $request): RedirectResponse|Response
    {
        $rules = [
            'token' => ['required', 'string'],
            'email' => ['required', 'string', 'email', 'max:254'],
            'password' => ['required', 'confirmed', PasswordRule::min(12)],
        ];
        if (config('marketing_release.profile') === 'production_owner') {
            $validator = Validator::make($request->all(), $rules);
            if ($validator->fails()) {
                return response()->view('auth.staff-activate', [
                    'token' => is_string($request->input('token')) ? $request->input('token') : '',
                    'email' => is_string($request->input('email')) ? $request->input('email') : null,
                    'errors' => (new ViewErrorBag)->put('default', $validator->errors()),
                ], 422);
            }
        } else {
            $request->validate($rules);
        }

        $email = mb_strtolower(trim($request->input('email')));

        // Eligibility and the token check share one time floor; only a successful activation may return early.
        [$status, $user] = app(Timebox::class)->call(function (Timebox $timebox) use ($request, $email): array {
            [$status, $user] = $this->activate($request, $email);
            if ($status === Password::PASSWORD_RESET) {
                $timebox->returnEarly();
            }

            return [$status, $user];
        }, self::REFUSAL_FLOOR_MICROSECONDS);

        if ($status !== Password::PASSWORD_RESET) {
            Log::notice('Staff invitation refused.', ['ip' => $request->ip()]);

            return back()->withInput($request->only('email'))->withErrors(['email' => __('owner.invitation.invalid')]);
        }

        Log::info('Staff invitation accepted.', ['user' => $user->id, 'role' => $user->role]);
        if ($user->isOperator()) {
            // Durable: completes the invited -> accepted -> MFA enrolled chain. Identifiers only, never the token or e-mail.
            AdminAudit::record($user, 'operator.invitation_accepted', 'operator', (string) $user->id, ['operator' => $user->id]);
        }

        return redirect()->route($user->isOwner() ? 'owner.login' : 'operator.login')->with('status', __('owner.invitation.accepted'));
    }

    /** @return array{0: string, 1: ?User} the broker status and the login it concerns */
    private function activate(Request $request, string $email): array
    {
        $user = User::where('email', $email)->first();
        $eligible = $user !== null && ! $user->customer()->exists()
            && ($user->isOwner() || ($user->isOperator() && $user->operator_disabled_at === null));

        if (config('marketing_release.profile') === 'production_owner') {
            // The pinned owner, or an operator pinned in PRODUCTION_OPERATOR_EMAILS while the operator console is open.
            $eligible = $eligible && (app(ProductionOwnerProfile::class)->allowsUser($user)
                || app(ProductionOperatorConsole::class)->allowsInvitedOperator($user));
        }

        $status = $eligible ? Password::broker('staff_invitations')->reset(
            [...$request->only('password', 'password_confirmation', 'token'), 'email' => $email],
            function (User $user, string $password) {
                DB::transaction(function () use ($user, $password) {
                    $user->forceFill([
                        'password' => $password,
                        'remember_token' => Str::random(60),
                        'email_verified_at' => $user->email_verified_at ?? now(),
                    ])->save();

                    app(SessionRevoker::class)->revoke($user);
                });
            },
        ) : Password::INVALID_USER;

        return [$status, $user];
    }
}
