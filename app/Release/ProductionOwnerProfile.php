<?php

namespace App\Release;

use App\Models\User;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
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
            && (in_array($path, ['/owner/login', '/owner/mfa', '/owner/mfa/setup', '/owner/mfa/recovery-codes', '/forgot-password', '/staff/activate', '/reset-password'], true)
                || app(ProductionOwnerSurfaces::class)->allowsRead($path));
        $auth = $request->method() === 'POST'
            && in_array($path, ['/owner/login', '/owner/mfa', '/owner/mfa/setup', '/owner/logout', '/staff/activate', '/forgot-password', '/reset-password'], true);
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
}
