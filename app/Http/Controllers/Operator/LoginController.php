<?php

namespace App\Http\Controllers\Operator;

use App\Auth\StaffMfa;
use App\Http\Controllers\Controller;
use App\Models\User;
use App\Owner\AdminAudit;
use App\Release\ProductionOperatorConsole;
use Illuminate\Contracts\View\View;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Validation\ValidationException;

/**
 * Operator sign-in, on its own guard. Only verified operator logins without
 * a customer account get in; everyone else sees the same failure message.
 * On the production_owner profile only the e-mails pinned in PRODUCTION_OPERATOR_EMAILS, and only while
 * the operator console is open (ProductionOperatorConsole), can pass the password step.
 */
class LoginController extends Controller
{
    /** A failed password step writes at most one audit row per source address in this many seconds. */
    public const FAILURE_AUDIT_PER_ADDRESS_SECONDS = 600;

    /** …and at most this many such rows per hour in total, whatever the number of addresses. */
    public const FAILURE_AUDIT_PER_HOUR = 30;

    public function show(): View
    {
        return view('operator.auth.login');
    }

    public function store(Request $request): RedirectResponse
    {
        $credentials = $request->validate([
            'email' => ['required', 'string', 'email', 'max:254'],
            'password' => ['required', 'string', 'max:255'],
        ]);

        $guard = Auth::guard('operator');
        // An empty list matches nobody (whereIn([]) is false), so a closed console signs nobody in.
        $pinned = config('marketing_release.profile') === 'production_owner'
            ? (app(ProductionOperatorConsole::class)->enabled() ? app(ProductionOperatorConsole::class)->allowedEmails() : [])
            : null;
        $attempt = [
            'email' => mb_strtolower(trim($credentials['email'])),
            'password' => $credentials['password'],
            fn (Builder $query) => $query->where('role', User::ROLE_OPERATOR)->whereNull('operator_disabled_at')->whereNotNull('email_verified_at')->whereDoesntHave('customer')
                ->when($pinned !== null, fn (Builder $query) => $query->whereIn('email', $pinned)),
        ];

        // With MFA required the password step signs nobody in: it only records a pending state.
        $passwordOk = StaffMfa::required() ? StaffMfa::passwordStep($guard, $attempt) : $guard->attempt($attempt);

        if (! $passwordOk) {
            Log::notice('Operator sign-in refused.', ['ip' => $request->ip()]);
            $this->recordFailure($request);

            throw ValidationException::withMessages(['email' => __('operator.auth.failed')]);
        }

        if (StaffMfa::required()) {
            $user = StaffMfa::checkedUser();
            $request->session()->regenerate();
            if (! StaffMfa::begin($request->session(), 'operator', $user)) {
                throw ValidationException::withMessages(['email' => __('operator.auth.failed')]);
            }

            return redirect()->route(StaffMfa::credentialFor($user) === null ? 'operator.mfa.setup' : 'operator.mfa.challenge');
        }

        // New session ID after login prevents session fixation.
        $request->session()->regenerate();
        app(ProductionOperatorConsole::class)->stampSession($request->session());
        AdminAudit::record($guard->user(), 'operator.signed_in', 'operator', (string) $guard->id());

        // Only follow an intended URL inside the console (the session is shared with the customer area).
        $intended = (string) $request->session()->pull('url.intended', '');
        $console = route('operator.dashboard');

        return redirect()->to(str_starts_with($intended, $console) ? $intended : $console);
    }

    /**
     * Durable row for a failed password step: no email, password or user id (the attempt may name anyone); the IP is
     * stored with the row. The step is unauthenticated, so the rows are rate limited (the first per address per
     * FAILURE_AUDIT_PER_ADDRESS_SECONDS, at most FAILURE_AUDIT_PER_HOUR in total): an attacker cannot flood the audit
     * table or push the Owner's events off the dashboard. Every failure is still in the application log.
     */
    private function recordFailure(Request $request): void
    {
        $address = 'operator-sign-in-failed-audit:'.hash('sha256', (string) $request->ip());
        if (RateLimiter::tooManyAttempts($address, 1)
            || RateLimiter::tooManyAttempts('operator-sign-in-failed-audit', self::FAILURE_AUDIT_PER_HOUR)) {
            return;
        }
        RateLimiter::hit($address, self::FAILURE_AUDIT_PER_ADDRESS_SECONDS);
        RateLimiter::hit('operator-sign-in-failed-audit', 3600);

        AdminAudit::record(null, 'operator.sign_in_failed', 'operator', 'unknown', ['stage' => 'password']);
    }

    public function destroy(Request $request): RedirectResponse
    {
        if ($operator = Auth::guard('operator')->user()) {
            AdminAudit::record($operator, 'operator.signed_out', 'operator', (string) $operator->id);
        }
        Auth::guard('operator')->logout();
        $request->session()->invalidate();
        $request->session()->regenerateToken();

        return redirect()->route('operator.login')->with('status', __('operator.auth.logged_out'));
    }
}
