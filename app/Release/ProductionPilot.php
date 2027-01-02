<?php

namespace App\Release;

use Illuminate\Http\Request;

/**
 * The controlled pilot surface of the production_owner profile (docs/PRODUCTION_PILOT.md).
 *
 * It is not a profile of its own: the profile stays `production_owner`, so the identity, host, header and
 * database checks of ProductionOwnerProfile still run first. This class only adds a fixed, method-exact
 * allowlist of the customer, checkout, Stripe webhook and Connector paths, and only while
 *  - PRODUCTION_PILOT_ENABLED is true,
 *  - Stripe is provably in one consistent mode: test (sandbox keys, live mode off, mode "test") by default, or live only
 *    with the separate PRODUCTION_PILOT_STRIPE_LIVE_APPROVED switch (live keys, live mode allowed, mode "live"); the webhook secret
 *    must be present in both, and
 *  - at least one invited billing e-mail is configured.
 * A checkout may only be started with an invited e-mail, unless the public purchase is open (PublicPurchase, default off). Routes keep their own guards, roles and CSRF.
 * Every path that is not listed here, including /register, the public API root and the bare /checkout, stays a 404.
 * Anonymous GET /login and /account answer 200 and 302; the production release helper expects exactly that
 * (and a 404 everywhere else it probes) while PRODUCTION_PILOT_ENABLED=true.
 */
final class ProductionPilot
{
    private const UUID = '[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}';

    /** @var list<string> */
    private const GET = [
        '~^/login$~D',
        '~^/checkout$~D',
        '~^/checkout/success$~D',
        '~^/checkout/cancel/[A-Za-z0-9-]{1,64}$~D',
        '~^/account/activate/[A-Za-z0-9]{20,128}$~D',
        '~^/account$~D',
        '~^/account/privacy$~D',
        '~^/account/(?:websites|websites/new|websites/options|connector/download|subscription|billing|profile|legal-documents)$~D',
        '~^/account/websites/[A-Za-z0-9-]{1,64}(?:/backups)?$~D',
        '~^/account/websites/[A-Za-z0-9-]{1,64}/admin-access/full-admin$~D',
        '~^/account/subscriptions/[A-Za-z0-9-]{1,64}$~D',
        '~^/api/v1/connector/jobs$~D',
        // Signed Connector self-update (docs/CONNECTOR_UPDATES.md): the release offer and its signed package download.
        '~^/api/v1/connector/release$~D',
        '~^/api/v1/connector/release/'.self::UUID.'/'.self::UUID.'$~D',
        '~^/api/v1/connector/backups/[A-Za-z0-9-]{1,64}/objects/[A-Za-z0-9._-]{1,200}(?:/content)?$~D',
    ];

    /** @var list<string> */
    private const POST = [
        '~^/login$~D',
        '~^/logout$~D',
        '~^/checkout$~D',
        '~^/checkout/promotion-preview$~D',
        '~^/account/activate$~D',
        '~^/account/websites(?:/assign)?$~D',
        '~^/account/websites/[A-Za-z0-9-]{1,64}/(?:compatibility-check|pairing-code|disconnect|backups|admin-access|admin-access/full-admin)$~D',
        '~^/account/websites/[A-Za-z0-9-]{1,64}/admin-access/[A-Za-z0-9-]{1,64}/revoke$~D',
        '~^/account/legal-documents/[A-Za-z0-9-]{1,64}/accept$~D',
        '~^/stripe/webhook$~D',
        '~^/api/v1/connector/(?:pair|heartbeat|inventory|disconnect)$~D',
        '~^/api/v1/connector/jobs/[A-Za-z0-9-]{1,64}/result$~D',
        '~^/api/v1/connector/backups/[A-Za-z0-9-]{1,64}/(?:finalize|objects/[A-Za-z0-9._-]{1,200}/complete)$~D',
        '~^/api/v1/connector/admin-access/(?:claim|[A-Za-z0-9-]{1,64}/ended)$~D',
    ];

    /** Customer self-service that opens only with PRODUCTION_CUSTOMER_PORTAL_OPEN. @var list<string> */
    private const PORTAL_POST = [
        '~^/account/subscriptions/[A-Za-z0-9-]{1,64}/(?:cancel|reactivate)$~D',
        '~^/account/billing/payment-method$~D',
    ];

    /** @var list<string> */
    private const PUT = [
        '~^/account/profile$~D',
        '~^/api/v1/connector/backups/[A-Za-z0-9-]{1,64}/objects/[A-Za-z0-9._-]{1,200}$~D',
    ];

    /** @var list<string> */
    private const DELETE = [];

    public function enabled(): bool
    {
        return config('marketing_release.production_pilot_enabled') === true
            && $this->allowedEmails() !== []
            && $this->stripeProblems() === [];
    }

    /** @return list<string> */
    public function allowedEmails(): array
    {
        $emails = config('marketing_release.production_pilot_emails', []);

        return is_array($emails) ? array_values(array_filter($emails, 'is_string')) : [];
    }

    /**
     * Stripe live money is a separate, explicit approval (docs/STRIPE_LIVE_SWITCH.md): the pilot stays in test mode
     * unless PRODUCTION_PILOT_STRIPE_LIVE_APPROVED is strictly on. The approval alone opens nothing: the keys, the
     * mode and the live-mode permission must then agree on live and the webhook secret must be present (presence only), and a mixed set of keys closes the pilot.
     * Live accepts only a standard secret key (sk_live_): this gate is deliberately stricter than some gateways, so a restricted live key never reaches them.
     * The invited-e-mail restriction is unchanged, so live money can only be paid by an invited identity.
     */
    public function stripeLiveApproved(): bool
    {
        return config('marketing_release.production_pilot_stripe_live_approved') === true;
    }

    /** @return list<string> fixed reason codes, never values */
    public function stripeProblems(): array
    {
        $live = $this->stripeLiveApproved();
        $prefix = $live ? 'live' : 'test';
        $problems = [];
        $secret = config('services.stripe.secret');
        if (! is_string($secret) || preg_match($live ? '/^sk_live_/' : '/^(?:sk|rk)_test_/', $secret) !== 1) {
            $problems[] = $live ? 'stripe_secret_not_live' : 'stripe_secret_not_test';
        }
        $publishable = config('services.stripe.key');
        if (is_string($publishable) && $publishable !== '' && ! str_starts_with($publishable, 'pk_'.$prefix.'_')) {
            $problems[] = $live ? 'stripe_publishable_not_live' : 'stripe_publishable_not_test';
        }
        if (config('services.stripe.allow_live_mode') !== $live) {
            $problems[] = $live ? 'stripe_live_mode_not_allowed' : 'stripe_live_mode_allowed';
        }
        if (config('services.stripe.mode') !== $prefix) {
            $problems[] = $live ? 'stripe_mode_not_live' : 'stripe_mode_not_test';
        }
        $webhook = config('services.stripe.webhook_secret');
        if (! is_string($webhook) || $webhook === '') {
            $problems[] = 'stripe_webhook_secret_missing';
        }

        return $problems;
    }

    /** The sole browser form override; route middleware still checks the invited identity and CSRF. */
    public function allowsProfileFormOverride(Request $request): bool
    {
        return $this->enabled()
            && $request->getPathInfo() === '/account/profile'
            && $request->getRealMethod() === 'POST'
            && $request->method() === 'PUT';
    }

    /** The caller has already proven identity, host, headers and the database. */
    public function allowsRequest(Request $request): bool
    {
        if (! $this->enabled()) {
            return false;
        }
        $path = $request->getPathInfo();
        $patterns = match ($request->method()) {
            'GET', 'HEAD' => self::GET,
            'POST' => self::POST,
            'PUT', 'PATCH' => self::PUT,
            'DELETE' => self::DELETE,
            default => [],
        };
        $matched = false;
        foreach ($patterns as $pattern) {
            if (preg_match($pattern, $path) === 1) {
                $matched = true;
                break;
            }
        }
        if (! $matched) {
            return $this->allowsPublicCustomerAction($request->method(), $path);
        }

        // The bare /checkout stays a 404 (the release helper's acceptance probes it); the real page carries a selection.
        if (in_array($request->method(), ['GET', 'HEAD'], true) && $path === '/checkout' && ! $request->query->has('product')) {
            return false;
        }

        // Only an invited e-mail may start a checkout (a signed-in customer posts no e-mail field).
        if ($request->method() === 'POST' && $path === '/checkout' && $request->has('email')) {
            $email = $request->input('email');

            return $this->invited($email) || app(PublicPurchase::class)->open();
        }

        return true;
    }

    public function invited(mixed $email): bool
    {
        return is_string($email) && in_array(strtolower(trim($email)), $this->allowedEmails(), true);
    }

    /** May this login e-mail use the customer portal? Invited, or the portal is open to every customer. */
    public function allowsPortalFor(mixed $email): bool
    {
        return $this->enabled() && is_string($email) && ($this->invited($email) || app(PublicPurchase::class)->portalOpen());
    }

    /**
     * Would this gate let the named customer form through? Navigation only, never an authorization: it keeps a page from
     * showing a button that ends in the gate's 404. Every other profile shows its forms as before.
     *
     * @param  array<int|string, mixed>  $parameters
     */
    public function showsAction(string $routeName, mixed $parameters = []): bool
    {
        return config('marketing_release.profile') !== 'production_owner'
            || $this->allowsRequest(Request::create(route($routeName, $parameters, false), 'POST'));
    }

    private function allowsPublicCustomerAction(string $method, string $path): bool
    {
        // Tied to the portal, not to the sale: the withdrawal period and the contracts outlive a paused sale.
        if (in_array($path, ['/withdrawal', '/termination'], true) && in_array($method, ['GET', 'HEAD', 'POST'], true)) {
            return app(PublicPurchase::class)->portalOpen();
        }
        if ($method !== 'POST') {
            return false;
        }
        if ($path === '/account/websites/purchase') {
            return app(PublicPurchase::class)->open();
        }
        foreach (self::PORTAL_POST as $pattern) {
            if (preg_match($pattern, $path) === 1) {
                return app(PublicPurchase::class)->portalOpen();
            }
        }

        return false;
    }

    /** @return list<string> */
    public static function parseEmails(mixed $raw): array
    {
        if (! is_string($raw)) {
            return [];
        }

        return array_values(array_unique(array_filter(array_map(
            static fn (string $email): string => strtolower(trim($email)),
            explode(',', $raw),
        ), static fn (string $email): bool => filter_var($email, FILTER_VALIDATE_EMAIL) !== false)));
    }
}
