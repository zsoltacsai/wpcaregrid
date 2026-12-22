<?php

namespace App\Http\Controllers\Auth;

use App\Auth\SessionRevoker;
use App\Http\Controllers\Controller;
use App\Models\User;
use App\Release\ProductionOwnerProfile;
use App\Release\ProductionPilot;
use Illuminate\Auth\Events\PasswordReset;
use Illuminate\Contracts\View\View;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Password;
use Illuminate\Support\Facades\Validator;
use Illuminate\Support\Str;
use Illuminate\Support\ViewErrorBag;
use Illuminate\Validation\Rules\Password as PasswordRule;

class PasswordResetController extends Controller
{
    public function request(): View
    {
        // On production the page serves the Owner and, while the pilot is open, customers: go back to where they came from.
        $owner = config('marketing_release.profile') === 'production_owner'
            && (! app(ProductionPilot::class)->enabled() || parse_url(url()->previous(), PHP_URL_PATH) === '/owner/login' || session('password_reset_area') === 'owner');

        if ($owner) {
            session()->flash('password_reset_area', 'owner');
        }

        return view('auth.forgot-password', ['loginRoute' => $owner ? 'owner.login' : 'login']);
    }

    /** Always the same answer, so the form cannot reveal which emails have accounts. */
    public function email(Request $request): RedirectResponse
    {
        $request->validate(['email' => ['required', 'string', 'email', 'max:254']]);

        Password::sendResetLink($this->credentials($request));

        if (session('password_reset_area') === 'owner') {
            session()->flash('password_reset_area', 'owner');
        }

        return back()->with('status', __('account.auth.link_sent'));
    }

    public function editFragment(): View
    {
        abort_unless(config('marketing_release.profile') === 'production_owner', 404);

        return view('auth.reset-password', ['token' => '', 'email' => null]);
    }

    public function edit(Request $request, string $token): View
    {
        return view('auth.reset-password', ['token' => $token, 'email' => $request->query('email')]);
    }

    public function update(Request $request): RedirectResponse|Response
    {
        $rules = [
            'token' => ['required', 'string'],
            'email' => ['required', 'string', 'email', 'max:254'],
            'password' => ['required', 'confirmed', PasswordRule::min(12)],
        ];
        if (config('marketing_release.profile') === 'production_owner') {
            $validator = Validator::make($request->all(), $rules);
            if ($validator->fails()) {
                return response()->view('auth.reset-password', [
                    'token' => is_string($request->input('token')) ? $request->input('token') : '',
                    'email' => is_string($request->input('email')) ? $request->input('email') : null,
                    'errors' => (new ViewErrorBag)->put('default', $validator->errors()),
                ], 422);
            }
        } else {
            $request->validate($rules);
        }

        $ownerLogin = false;
        $status = Password::reset(
            [...$request->only('password', 'password_confirmation', 'token'), ...$this->credentials($request)],
            function (User $user, string $password) use (&$ownerLogin) {
                $ownerLogin = $user->isOwner();
                DB::transaction(function () use ($user, $password) {
                    $user->forceFill([
                        'password' => $password,
                        'remember_token' => Str::random(60),
                        // Using the emailed link proves the address.
                        'email_verified_at' => $user->email_verified_at ?? now(),
                    ])->save();

                    app(SessionRevoker::class)->revoke($user);
                });

                event(new PasswordReset($user));
            },
        );

        if ($status !== Password::PASSWORD_RESET) {
            return back()->withInput($request->only('email'))->withErrors(['email' => __('account.auth.invalid_link')]);
        }

        foreach (array_keys(config('auth.guards', [])) as $guard) {
            Auth::guard($guard)->logout(false);
        }
        $request->session()->invalidate();
        $request->session()->regenerateToken();

        return redirect()->route(config('marketing_release.profile') === 'production_owner' && $ownerLogin ? 'owner.login' : 'login')->with('status', __('account.auth.reset_done'));
    }

    private function credentials(Request $request): array
    {
        $credentials = ['email' => mb_strtolower(trim($request->input('email')))];
        if (config('marketing_release.profile') === 'production_owner') {
            $credentials[] = app(ProductionPilot::class)->allowsPortalFor($credentials['email'])
                && $credentials['email'] !== app(ProductionOwnerProfile::class)->ownerEmail()
                // A customer who may use the portal: never a staff login, whatever else is attached to it.
                ? fn (Builder $query) => $query->whereNull('role')->whereHas('customer')
                : fn (Builder $query) => $query
                    ->where('role', User::ROLE_OWNER)->whereNotNull('email_verified_at')
                    ->where('email', app(ProductionOwnerProfile::class)->ownerEmail())
                    ->whereDoesntHave('customer');
        }

        return $credentials;
    }
}
