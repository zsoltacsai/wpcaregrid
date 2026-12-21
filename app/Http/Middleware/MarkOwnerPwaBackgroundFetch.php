<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

/**
 * The browser fetches the Owner web app's service worker, manifest and icons by itself, also when the owner is signed out.
 * They are not pages: without this, the session remembers them as the page to open after sign-in, or as the previous
 * page to return to after a failed form, and the owner lands on the script's source.
 *
 * Marked as a background request, the framework stores neither, and a signed-out script or manifest fetch gets a 401
 * instead of a redirect to the login page. Must run before the session and auth middleware (bootstrap/app.php).
 */
class MarkOwnerPwaBackgroundFetch
{
    private const PATHS = ['owner/notifications/sw.js', 'owner/notifications/manifest.webmanifest', 'owner/notifications/icons/*'];

    public function handle(Request $request, Closure $next): Response
    {
        if ($request->is(self::PATHS)) {
            $request->headers->set('X-Requested-With', 'XMLHttpRequest');
            $request->headers->set('Accept', 'application/json');
        }

        return $next($request);
    }
}
