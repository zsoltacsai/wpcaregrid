<?php

namespace App\Release;

/**
 * Whether this installation must be treated as production for staff provisioning.
 *
 * Fail-closed: only the deployment identities this repository really uses for non-production stacks
 * (CAREGRID_DEPLOYMENT_ENV exactly testing, local, staging or staging_next) are non-production. Everything else is
 * production: production itself, unset (config/app.php defaults to production), empty, an alias such as "prod" or
 * "live", a different case ("Production", "Staging") or surrounding whitespace. The production_owner release profile
 * is production whatever the deployment identity says. APP_ENV is not consulted: it never makes a stack
 * non-production.
 */
final class ProductionEnvironment
{
    /** Exact, case-sensitive deployment identities that are not production. */
    public const NON_PRODUCTION_DEPLOYMENTS = ['testing', 'local', 'staging', 'staging_next'];

    public static function detected(): bool
    {
        if (config('marketing_release.profile') === 'production_owner'
            || config('marketing_release.production_owner_enabled') === true) {
            return true;
        }

        return ! in_array(config('app.deployment_environment'), self::NON_PRODUCTION_DEPLOYMENTS, true);
    }
}
