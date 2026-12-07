<?php

namespace App\Http\Middleware;

use App\Auth\StaffMfa;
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
 */
class EnsureOperator
{
    public function handle(Request $request, Closure $next): Response
    {
        $user = Auth::guard('operator')->user();

        if (! $user?->isActiveOperator() || $user->customer()->exists()
            || (config('marketing_release.profile') === 'production_owner'
                && ! app(ProductionOperatorConsole::class)->allowsUser($user))) {
            Auth::guard('operator')->logout();
            $request->session()->regenerate(true);
            $request->session()->regenerateToken();

            return redirect()->route('operator.login')->withErrors(['email' => __('operator.auth.not_operator')]);
        }

        // Defence in depth: a session that did not pass the second step never opens the area.
        if (StaffMfa::required() && ! StaffMfa::sessionVerified($request->session(), 'operator', $user)) {
            Auth::guard('operator')->logout();
            $request->session()->regenerate(true);
            $request->session()->regenerateToken();

            return redirect()->route('operator.login');
        }

        // Production: hard absolute lifetime and the console configuration the session was signed in under.
        if (config('marketing_release.profile') === 'production_owner'
            && ! app(ProductionOperatorConsole::class)->sessionValid($request->session())) {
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
}
