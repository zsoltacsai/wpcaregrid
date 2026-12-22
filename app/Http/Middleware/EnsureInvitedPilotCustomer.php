<?php

namespace App\Http\Middleware;

use App\Release\ProductionPilot;
use App\Release\PublicPurchase;
use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

/**
 * While the production pilot is on, only invited e-mails may use the customer area or start a checkout.
 *
 * The identity is the effective one: a signed-in customer's own login e-mail (a posted e-mail is ignored for
 * them, so a decoy cannot pass), otherwise the e-mail posted to an anonymous checkout. Removing an address from
 * PRODUCTION_PILOT_ALLOWED_EMAILS therefore stops that customer's portal and purchases, unless the portal or the sale is
 * open to everyone (App\Release\PublicPurchase, both default off). Inert (a no-op) whenever
 * the pilot is not enabled, which includes every environment but production.
 */
final class EnsureInvitedPilotCustomer
{
    /** @param  string  $scope  'portal' for the customer area, 'purchase' for starting a checkout */
    public function handle(Request $request, Closure $next, string $scope = 'portal'): Response
    {
        if (config('marketing_release.production_pilot_enabled') !== true) {
            return $next($request);
        }

        $user = $request->user();
        $email = $user !== null ? $user->email : $request->input('email');

        if (! is_string($email)) {
            abort(404);
        }
        if (! app(ProductionPilot::class)->invited($email)) {
            $public = app(PublicPurchase::class);
            abort_unless($scope === 'portal' ? $public->portalOpen() : $public->open(), 404);
        }

        return $next($request);
    }
}
