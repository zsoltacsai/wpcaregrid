<?php

use App\Release\ProductionOwnerSurfaces;
use App\Release\ProductionPilot;
use App\Support\StrictBool;

$configuredProfile = env('MARKETING_RELEASE_PROFILE', 'marketing_only');
$configuredTestAppEnvironment = env('APP_ENV', 'production');
$configuredTestDeploymentEnvironment = env('CAREGRID_DEPLOYMENT_ENV', 'production');
$configuredEnforcementMode = env('MARKETING_RELEASE_ENFORCEMENT_MODE', 'enforced');
$configuredAppUrl = env('APP_URL', 'https://wpcaregrid.com');
$configuredAppDebug = env('APP_DEBUG', false);
$stagingAdminQaEnabled = filter_var(env('STAGING_ADMIN_QA_ENABLED', false), FILTER_VALIDATE_BOOL)
    && filter_var(env('STAGING_ADMIN_QA_SYNTHETIC_DATA', false), FILTER_VALIDATE_BOOL)
    && $configuredTestAppEnvironment === 'staging'
    && $configuredTestDeploymentEnvironment === 'staging_next'
    && $configuredAppUrl === 'https://staging-next.wpcaregrid.com'
    && ! filter_var($configuredAppDebug, FILTER_VALIDATE_BOOL);
// staging_active lifts the marketing-only release restriction for the one isolated
// staging-next environment. Every condition must hold at configuration load; the gate
// re-checks them (plus the live database identity) on every request. Anything else
// silently falls back to marketing_only, so a production .env can never enable it.
$stagingActiveEligible = $configuredProfile === 'staging_active'
    && $configuredTestAppEnvironment === 'staging'
    && $configuredTestDeploymentEnvironment === 'staging_next'
    && $configuredAppUrl === 'https://staging-next.wpcaregrid.com'
    && ! filter_var($configuredAppDebug, FILTER_VALIDATE_BOOL)
    && $configuredEnforcementMode === 'enforced'
    && env('DB_CONNECTION', 'sqlite') === 'mysql'
    && env('DB_DATABASE') === 'wpcg_staging_next'
    && ! filter_var(env('STRIPE_ALLOW_LIVE_MODE', false), FILTER_VALIDATE_BOOL);
$stagingMailAllowlist = array_values(array_filter(array_map(
    static fn (string $entry): string => strtolower(trim($entry)),
    explode(',', (string) env('STAGING_MAIL_ALLOWLIST', '')),
), static fn (string $entry): bool => $entry !== ''));
$productionOwnerEligible = $configuredProfile === 'production_owner'
    && filter_var(env('PRODUCTION_OWNER_ACCESS_ENABLED', false), FILTER_VALIDATE_BOOL)
    && $configuredTestAppEnvironment === 'production'
    && $configuredTestDeploymentEnvironment === 'production'
    && $configuredAppUrl === 'https://wpcaregrid.com'
    && ! filter_var($configuredAppDebug, FILTER_VALIDATE_BOOL)
    && $configuredEnforcementMode === 'enforced'
    && env('DB_CONNECTION', 'sqlite') === 'mysql'
    && env('DB_HOST') === '127.0.0.1'
    && (string) env('DB_PORT') === '3308'
    && env('DB_DATABASE') === 'wpcg_prod_main';
$profileAllowed = ['marketing_only', 'invitation_beta'];
if ($productionOwnerEligible) {
    $profileAllowed[] = 'production_owner';
}
if ($stagingAdminQaEnabled) {
    $profileAllowed[] = 'staging_admin_qa';
}
if ($stagingActiveEligible) {
    $profileAllowed[] = 'staging_active';
}

return [
    /*
    |--------------------------------------------------------------------------
    | Marketing release profile
    |--------------------------------------------------------------------------
    |
    | This selects the release surface, not a user's permission. In particular,
    | invitation_beta does not grant checkout, billing, or customer access.
    |
    */
    'profile' => is_string($configuredProfile)
        && in_array($configuredProfile, $profileAllowed, true)
            ? $configuredProfile
            : 'marketing_only',
    // The QA surface requires an explicit non-production deployment identity,
    // a synthetic-only dataset declaration and debug=false at config load.
    'staging_admin_qa_enabled' => $stagingAdminQaEnabled,
    'production_owner_enabled' => $productionOwnerEligible,
    'production_owner_email' => env('PRODUCTION_OWNER_EMAIL', ''),
    // Owner read surfaces opened on production, by name (App\Release\ProductionOwnerSurfaces). Unknown names open nothing.
    'production_owner_surfaces' => ProductionOwnerSurfaces::parse(env('PRODUCTION_OWNER_SURFACES')),
    'production_owner_db_uuid_sha256' => env('PRODUCTION_OWNER_DB_UUID_SHA256'),
    // Owner changes opened on production, by name (App\Release\ProductionOwnerMutations, default none). Kept raw here and parsed
    // fail-closed by the class: a malformed list or an unknown name closes every owner mutation; inert unless production_owner is
    // eligible (the class re-checks the profile, and it is only consulted by ProductionOwnerProfile).
    'production_owner_mutations' => env('PRODUCTION_OWNER_MUTATIONS'),
    // Controlled pilot (App\Release\ProductionPilot): customer, checkout, Stripe webhook and Connector paths for invited e-mails only,
    // and only while Stripe is in test mode. Inert unless production_owner is eligible.
    'production_pilot_enabled' => $productionOwnerEligible && filter_var(env('PRODUCTION_PILOT_ENABLED', false), FILTER_VALIDATE_BOOL),
    // Stripe live money for the pilot is a separate approval (docs/STRIPE_LIVE_SWITCH.md); strict, default off, only true on an eligible production_owner profile (the pilot gate still has to open).
    'production_pilot_stripe_live_approved' => $productionOwnerEligible && StrictBool::env('PRODUCTION_PILOT_STRIPE_LIVE_APPROVED'),
    // Public purchase (App\Release\PublicPurchase, docs/PUBLIC_PURCHASE.md): three separate strict switches, all default off.
    'production_public_checkout_enabled' => $productionOwnerEligible && StrictBool::env('PRODUCTION_PUBLIC_CHECKOUT_ENABLED'),
    'production_customer_portal_open' => $productionOwnerEligible && StrictBool::env('PRODUCTION_CUSTOMER_PORTAL_OPEN'),
    'production_foreign_sales_enabled' => $productionOwnerEligible && StrictBool::env('PRODUCTION_FOREIGN_SALES_ENABLED'),
    'production_pilot_emails' => ProductionPilot::parseEmails(env('PRODUCTION_PILOT_ALLOWED_EMAILS')),
    // Operator console (App\Release\ProductionOperatorConsole, docs/PRODUCTION_OPERATOR_CONSOLE.md). Inert unless production_owner
    // is eligible; default off. PRODUCTION_OPERATOR_CONSOLE_ENABLED is read strictly (only true/1/on/yes). The surface list and the
    // pinned e-mails are kept raw here and parsed fail-closed by the class: a malformed list or an unknown name closes the console.
    // The release helper (2.1.40) reads PRODUCTION_OPERATOR_CONSOLE_ENABLED and PRODUCTION_OPERATOR_SURFACES by these names.
    'production_operator_console_requested' => StrictBool::env('PRODUCTION_OPERATOR_CONSOLE_ENABLED'),
    'production_operator_console_enabled' => $productionOwnerEligible && StrictBool::env('PRODUCTION_OPERATOR_CONSOLE_ENABLED'),
    'production_operator_surfaces' => env('PRODUCTION_OPERATOR_SURFACES'),
    'production_operator_emails' => env('PRODUCTION_OPERATOR_EMAILS'),
    // The only websites security_scan and backup_run may act on (UUIDs); empty or malformed keeps both closed.
    'production_operator_website_ids' => env('PRODUCTION_OPERATOR_WEBSITE_IDS'),
    // Bumping it (strict non-negative integer) invalidates every production operator session at its next use.
    'production_operator_session_epoch' => env('PRODUCTION_OPERATOR_SESSION_EPOCH', '0'),

    // staging_active: true only when the whole staging-next identity above is proven.
    'staging_active_enabled' => $stagingActiveEligible,
    // What the environment asked for (also when it was refused); used by system:check and the mail guard.
    'requested_profile' => is_string($configuredProfile) ? $configuredProfile : null,
    // Features that contact something outside this staging stack stay closed until the Owner opens them.
    'staging_active_features' => [
        'connector_api' => filter_var(env('STAGING_ACTIVE_CONNECTOR_API', false), FILTER_VALIDATE_BOOL),
        'external_services' => filter_var(env('STAGING_ACTIVE_EXTERNAL_SERVICES', false), FILTER_VALIDATE_BOOL),
    ],
    // Optional SHA-256 of the MySQL server_uuid; when set, the live database must match it.
    'staging_active_db_uuid_sha256' => env('STAGING_ACTIVE_DB_UUID_SHA256'),
    // Mail on staging-next goes only to these addresses or @domains (a log/array mailer is a sink and needs none).
    'staging_mail_allowlist' => $stagingMailAllowlist,
    // Snapshot server-side test identity at configuration load; request/runtime changes cannot alter it.
    'test_app_environment' => $configuredTestAppEnvironment,
    'test_deployment_environment' => $configuredTestDeploymentEnvironment,

    'enforcement_mode' => is_string($configuredEnforcementMode)
        && in_array($configuredEnforcementMode, ['enforced', 'testing'], true)
            ? $configuredEnforcementMode
            : 'enforced',
];
