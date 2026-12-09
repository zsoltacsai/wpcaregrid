<?php

namespace App\Release;

use App\Models\User;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Route;
use Throwable;

/**
 * First production owner surface: fixed owner identity, local reads and auth only. The controlled pilot
 * (ProductionPilot), the operator console (ProductionOperatorConsole) and the owner mutations
 * (ProductionOwnerMutations) add their own exact allowlists here, so they inherit every identity, host, header,
 * override and live database check below. The only method overrides are the pilot profile form and the owner
 * operator permission form, each a real POST to one exact path while its allowlist is open.
 */
final class ProductionOwnerProfile
{
    /** Sign-in pages: always part of the profile, never a surface. */
    private const AUTH_READ_PATHS = ['/owner/login', '/owner/mfa', '/owner/mfa/setup', '/owner/mfa/recovery-codes', '/forgot-password', '/staff/activate', '/reset-password'];

    private const AUTH_POST_PATHS = ['/owner/login', '/owner/mfa', '/owner/mfa/setup', '/owner/logout', '/staff/activate', '/forgot-password', '/reset-password'];

    public function identityValid(): bool
    {
        return config('marketing_release.production_owner_enabled') === true
            && config('marketing_release.profile') === 'production_owner'
            && config('marketing_release.enforcement_mode') === 'enforced'
            && config('app.env') === 'production'
            && config('app.deployment_environment') === 'production'
            && config('app.url') === 'https://wpcaregrid.com'
            && config('app.debug') === false
            && config('staff_mfa.required') === true
            && config('session.secure') === true
            && config('session.http_only') === true
            && in_array(config('session.same_site'), ['lax', 'strict'], true)
            && config('session.driver') === 'database'
            && config('database.default') === 'mysql'
            && ! filled(config('database.connections.mysql.url'))
            && in_array(config('database.connections.mysql.unix_socket', ''), ['', '/run/mysqld/wpcaregrid-production.sock'], true)
            && config('database.connections.mysql.host') === '127.0.0.1'
            && in_array(config('database.connections.mysql.port'), ['3308', 3308], true)
            && config('database.connections.mysql.database') === 'wpcg_prod_main'
            && filter_var($this->ownerEmail(), FILTER_VALIDATE_EMAIL) !== false
            && is_string(config('marketing_release.production_owner_db_uuid_sha256'))
            && preg_match('/^[a-f0-9]{64}$/D', config('marketing_release.production_owner_db_uuid_sha256')) === 1;
    }

    public function ownerEmail(): string
    {
        $email = config('marketing_release.production_owner_email', '');

        return is_string($email) ? strtolower(trim($email)) : '';
    }

    public function allowsUser(?User $user): bool
    {
        return $user !== null && $user->isOwner() && ! $user->customer()->exists()
            && strtolower($user->email) === $this->ownerEmail();
    }

    public function allowsRequest(Request $request): bool
    {
        if (! $this->identityValid() || ! $request->isSecure()
            || strtolower((string) $request->headers->get('host')) !== 'wpcaregrid.com') {
            return false;
        }
        foreach (['forwarded', 'x-forwarded-host', 'x-forwarded-for', 'x-forwarded-proto'] as $header) {
            if ($request->headers->has($header)) {
                return false;
            }
        }
        if ($request->method() !== strtoupper($request->getRealMethod())
            && ! app(ProductionPilot::class)->allowsProfileFormOverride($request)
            && ! app(ProductionOwnerMutations::class)->allowsFormOverride($request)) {
            return false;
        }
        $path = $request->getPathInfo();
        $read = in_array($request->method(), ['GET', 'HEAD'], true)
            && (in_array($path, self::AUTH_READ_PATHS, true) || app(ProductionOwnerSurfaces::class)->allowsRead($path));
        $auth = $request->method() === 'POST' && in_array($path, self::AUTH_POST_PATHS, true);
        if (! $read && ! $auth && ! app(ProductionPilot::class)->allowsRequest($request)
            && ! app(ProductionOperatorConsole::class)->allowsRequest($request)
            && ! app(ProductionOwnerMutations::class)->allowsRequest($request)) {
            return false;
        }
        try {
            $row = DB::connection('mysql')->selectOne('SELECT @@server_uuid AS server_uuid, DATABASE() AS database_name, @@port AS server_port');

            return $row !== null && $row->database_name === 'wpcg_prod_main'
                && (int) $row->server_port === 3308
                && hash_equals((string) config('marketing_release.production_owner_db_uuid_sha256'), hash('sha256', $row->server_uuid));
        } catch (Throwable) {
            return false;
        }
    }

    /**
     * Would a plain GET of this path pass the profile's fixed path allowlists right now (the owner sign-in paths, the
     * owner read surfaces, the pilot and the operator console)? The same lists allowsRequest() uses; nothing is
     * duplicated. The identity, host, header, override and live database checks belong to a request and are not
     * repeated here: a page that renders a link has already passed them. Navigation only, never an authorization.
     */
    public function allowsReadPath(string $path): bool
    {
        if (in_array($path, self::AUTH_READ_PATHS, true) || app(ProductionOwnerSurfaces::class)->allowsRead($path)) {
            return true;
        }
        $request = Request::create($path, 'GET');

        return app(ProductionPilot::class)->allowsRequest($request)
            || app(ProductionOperatorConsole::class)->allowsRequest($request);
    }

    /**
     * Show a navigation link to this named route? True exactly when a GET of its path passes allowsReadPath(), so a
     * link on the production_owner profile is shown if and only if following it does not end in the gate's 404.
     * An unknown route name is never shown.
     *
     * @param  array<int|string, mixed>  $parameters
     */
    public function allowsNavigation(string $routeName, array $parameters = []): bool
    {
        if (! Route::has($routeName)) {
            return false;
        }
        $path = parse_url(route($routeName, $parameters, false), PHP_URL_PATH);

        return is_string($path) && $this->allowsReadPath('/'.ltrim($path, '/'));
    }
}
