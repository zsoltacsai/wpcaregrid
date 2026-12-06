<?php

namespace App\Release;

/**
 * Whether this installation must be treated as production for staff provisioning.
 *
 * Uses the identity the production_owner release profile is built on, not APP_ENV alone: the profile itself, or the
 * deployment identity CAREGRID_DEPLOYMENT_ENV=production. That identity defaults to production when unset
 * (config/app.php); an empty value counts as production too (fail-closed). Staging
 * stacks name themselves (staging, staging_next) and are not affected, even where they run with APP_ENV=production.
 */
final class ProductionEnvironment
{
    public static function detected(): bool
    {
        $deployment = config('app.deployment_environment');

        return config('marketing_release.profile') === 'production_owner'
            || config('marketing_release.production_owner_enabled') === true
            || ! is_string($deployment) || trim($deployment) === ''
            || strtolower(trim($deployment)) === 'production';
    }
}
