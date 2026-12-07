<?php

namespace App\Http\Middleware;

use App\Auth\StaffMfa;
use App\Models\User;
use App\Owner\AdminAudit;
use App\Release\ProductionOperatorConsole;
use Closure;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Symfony\Component\HttpFoundation\Response;

/**
 * The operator console needs a verified, enabled login with the operator role and no
 * customer account: operator and customer identities are never mixed.
 * Runs after auth:operator. Permissions are checked per route (can:operator.*).
 * On the production_owner profile the login must also be pinned in PRODUCTION_OPERATOR_EMAILS while the
 * console is open (ProductionOperatorConsole::allowsUser), and the session must carry a sign-in stamp that is
 * younger than the absolute lifetime and from the current console configuration (sessionValid). A request that
 * reaches this middleware with a removed e-mail, an old configuration or an expired stamp ends the session.
 * While the console is closed the release gate answers 404 before the session starts, so nothing runs here: closing
 * blocks, it does not sign anyone out; the lifetime and the configuration epoch make the old session useless later.
 * Every session this middleware ends writes an operator.session_ended audit row with a fixed reason code, so the
 * Owner can see that a session was revoked or expired and why (an explicit sign-out is operator.signed_out).
 */
class EnsureOperator
{
    public function handle(Request $request, Closure $next): Response
    {
        $user = Auth::guard('operator')->user();

        $refused = match (true) {
            ! $user?->isActiveOperator() => 'not_active_operator',
            $user->customer()->exists() => 'customer_account',
            config('marketing_release.profile') === 'production_owner'
                && ! app(ProductionOperatorConsole::class)->allowsUser($user) => 'not_pinned',
            default => null,
        };
        if ($refused !== null) {
            $this->recordEnd($user, $refused);
            Auth::guard('operator')->logout();
            $request->session()->regenerate(true);
            $request->session()->regenerateToken();

            return redirect()->route('operator.login')->withErrors(['email' => __('operator.auth.not_operator')]);
        }

        // Defence in depth: a session that did not pass the second step never opens the area.
        if (StaffMfa::required() && ! StaffMfa::sessionVerified($request->session(), 'operator', $user)) {
            $this->recordEnd($user, 'mfa_proof_invalid');
            Auth::guard('operator')->logout();
            $request->session()->regenerate(true);
            $request->session()->regenerateToken();

            return redirect()->route('operator.login');
        }

        // Production: hard absolute lifetime and the console configuration the session was signed in under.
        $sessionProblem = config('marketing_release.profile') === 'production_owner'
            ? app(ProductionOperatorConsole::class)->sessionProblem($request->session())
            : null;
        if ($sessionProblem !== null) {
            $this->recordEnd($user, $sessionProblem);
            Auth::guard('operator')->logout();
            $request->session()->forget(ProductionOperatorConsole::SESSION_KEY);
            $request->session()->regenerate(true);
            $request->session()->regenerateToken();

            return redirect()->route('operator.login')->withErrors(['email' => __('operator.auth.session_expired')]);
        }

        $response = $next($request);

        // Operational data: never cached by the browser or a proxy, never indexed.
        $response->headers->set('Cache-Control', 'no-store, private');
        $response->headers->set('X-Robots-Tag', 'noindex, nofollow');

        return $response;
    }

    /** Durable row for a session ended here: the login's id and a fixed reason code, nothing else. */
    private function recordEnd(?User $user, string $reason): void
    {
        AdminAudit::record($user, 'operator.session_ended', 'operator', $user ? (string) $user->id : 'unknown', ['reason' => $reason]);
    }
}
