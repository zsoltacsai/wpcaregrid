<?php

namespace App\Http\Middleware;

use App\Auth\StaffMfa;
use App\Release\ProductionOwnerProfile;
use Closure;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Symfony\Component\HttpFoundation\Response;

/**
 * The owner area needs a verified login with the owner role and no customer
 * account. Runs after auth:owner. Each route also names its ability
 * (can:owner.*).
 */
class EnsureOwner
{
    public function handle(Request $request, Closure $next): Response
    {
        $user = Auth::guard('owner')->user();

        if (! $user?->isOwner() || ! $user->hasVerifiedEmail() || $user->customer()->exists()
            || (config('marketing_release.profile') === 'production_owner'
                && ! app(ProductionOwnerProfile::class)->allowsUser($user))) {
            Auth::guard('owner')->logout();
            $request->session()->regenerate(true);
            $request->session()->regenerateToken();

            return redirect()->route('owner.login')->withErrors(['email' => __('owner.auth.not_owner')]);
        }

        // Defence in depth: a session that did not pass the second step never opens the area.
        if (StaffMfa::required() && ! StaffMfa::sessionVerified($request->session(), 'owner', $user)) {
            Auth::guard('owner')->logout();
            $request->session()->regenerate(true);
            $request->session()->regenerateToken();

            return redirect()->route('owner.login');
        }

        $response = $next($request);

        // Business data: never cached by the browser or a proxy, never indexed.
        $response->headers->set('Cache-Control', 'no-store, private');
        $response->headers->set('X-Robots-Tag', 'noindex, nofollow');

        return $response;
    }
}
