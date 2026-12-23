<?php

namespace App\Release;

use Illuminate\Http\Request;

/**
 * Owner changes the production_owner profile may let through, each switched on by name in PRODUCTION_OWNER_MUTATIONS
 * (docs/PRODUCTION_OPERATOR_CONSOLE.md, "Owner mutations"). Closed by default: deploying this code changes nothing.
 *
 * It is not a profile of its own: ProductionOwnerProfile::allowsRequest() asks this class only after the identity, MFA,
 * host, header and method-override checks have passed, and still runs the live database probe afterwards. Each name
 * lists fixed, method-exact, anchored path patterns; nothing else opens. The list is read strictly: an absent or empty
 * value opens nothing, and anything that is not the canonical lowercase comma-separated list of known names (blanks,
 * empty items, repeats, upper case, an unknown name) closes every owner mutation, it never opens a guessed subset.
 *
 * The only PUT is the operator permission form. A browser form sends it as a real POST with the body field _method=PUT
 * (Blade's @method('PUT')); allowsFormOverride() accepts exactly that, for that path only, while the name is open. A
 * real PUT, a query-string _method or a method-override header stays a 404.
 *
 * The gate authorizes nobody. Behind it the owner guard, mandatory MFA, the owner pin, can:owner.*, CSRF, the route
 * throttles and App\Owner\OperatorAccounts (which refuses the sensitive permissions on production) all still apply.
 */
final class ProductionOwnerMutations
{
    /** The canonical PRODUCTION_OWNER_MUTATIONS grammar: lowercase names joined by single commas, nothing else. */
    private const LIST = '/^[a-z][a-z0-9_]*(?:,[a-z][a-z0-9_]*)*$/D';

    /** An owner-area id (operator, invoice intent, legal document, plan): digits only; no leading zero, no sign. */
    private const ID = '[1-9][0-9]{0,18}';

    private const UUID = '[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}';

    /** A catalogue price key such as wordpress.basic.monthly.hu. */
    private const PRICE_KEY = '[a-z0-9_]+(?:\.[a-z0-9_]+){3}';

    private const COUPON_CODE = '[A-Za-z0-9_-]{3,32}';

    /** A content section key such as home.hero or seo.home, and a two-letter locale. */
    private const SECTION = '[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)*';

    private const LOCALE = '[a-z]{2}';

    /**
     * The settings sections that may be written. Not backups (read-only in the controller) and not mail (it re-points
     * every outgoing message, reset and invitation links included, and keeps the stored SMTP password): a separate decision.
     */
    private const SETTINGS_SECTION = '(?:general|localization|pricing|billing_tax|system)';

    /**
     * Credential ids that POST /owner/integrations may carry while integrations_manage is open. Fixed, exact, lowercase.
     * The Stripe publishable key, secret key and webhook secret are in (Owner decision 2026-12-10); the live-mode guard
     * stays server settings (STRIPE_ALLOW_LIVE_MODE, STRIPE_MODE, PRODUCTION_PILOT_STRIPE_LIVE_APPROVED), never this list.
     * Every other id (backup storage and its SSE-C key, mail and SMTP, invoicing, AI keys, Cloudflare) is a separate
     * decision. Widening this list is a code change with its own review.
     */
    public const INTEGRATION_CREDENTIAL_IDS = ['wordfence_feed', 'stripe_publishable', 'stripe_secret', 'stripe_webhook'];

    /** The route that takes a credential id in the request body. */
    private const INTEGRATIONS_PATH = '/owner/integrations';

    /** A privacy retention policy key (RetentionPolicyDefaults), such as RET-07. */
    private const POLICY_KEY = 'RET-[0-9]{2}';

    /**
     * Name => method => exact path patterns. There is no wildcard and no GET: reads are ProductionOwnerSurfaces.
     *
     * @var array<string, array{POST: list<string>, PUT: list<string>}>
     */
    public const MUTATIONS = [
        'operators_manage' => [
            'POST' => [
                '~^/owner/operators$~D',
                '~^/owner/operators/'.self::ID.'/disable$~D',
                '~^/owner/operators/'.self::ID.'/enable$~D',
                '~^/owner/operators/'.self::ID.'/invitation$~D',
            ],
            'PUT' => [
                '~^/owner/operators/'.self::ID.'/permissions$~D',
            ],
        ],

        // The rest of the Owner Admin writes. Every name is closed until PRODUCTION_OWNER_MUTATIONS lists it, and each
        // lists only changes that stay inside this application: nothing here calls Stripe, Szamlazz, Cloudflare, S3,
        // a vulnerability feed or a mail transport, deletes a record for good, or approves a data erasure. Those routes
        // stay a 404 and are listed in docs/PRODUCTION_OPERATOR_CONSOLE.md as needing their own decision.
        // Pricing: save or discard a draft. Publishing verifies the price at Stripe, so it is not here.
        'pricing_manage' => [
            'POST' => ['~^/owner/pricing/prices/'.self::PRICE_KEY.'/discard$~D'],
            'PUT' => ['~^/owner/pricing/prices/'.self::PRICE_KEY.'$~D'],
        ],
        // Coupons: edit the mutable fields. Creating, switching and deleting one changes a Stripe coupon, so not here.
        'coupons_manage' => [
            'POST' => [],
            'PUT' => ['~^/owner/coupons/(?!create$)'.self::COUPON_CODE.'$~D'],
        ],
        // Offers: create, edit, mark completed. Sending (customer e-mail) and cancelling (expires a Stripe session) are not here.
        'offers_manage' => [
            'POST' => [
                '~^/owner/offers$~D',
                '~^/owner/offers/'.self::UUID.'/complete$~D',
            ],
            'PUT' => ['~^/owner/offers/'.self::UUID.'$~D'],
        ],
        // Invoice intents: the local tax review, dry run and snapshot refresh. Reconcile asks the invoice provider, so not here.
        'billing_manage' => [
            'POST' => [
                '~^/owner/billing/invoice-intents/'.self::ID.'/tax-review$~D',
                '~^/owner/billing/invoice-intents/'.self::ID.'/tax-review/'.self::ID.'/approve$~D',
                '~^/owner/billing/invoice-intents/'.self::ID.'/local-dry-run$~D',
                '~^/owner/billing/invoice-intents/'.self::ID.'/refresh-tax-snapshot$~D',
            ],
            'PUT' => [],
        ],
        // Refund and dispute markers: acknowledge and resolve (a human workflow only, docs/BILLING_RECONCILIATION_MARKERS.md).
        'billing_markers_manage' => [
            'POST' => [
                '~^/owner/billing/markers/'.self::UUID.'/acknowledge$~D',
                '~^/owner/billing/markers/'.self::UUID.'/resolve$~D',
            ],
            'PUT' => [],
        ],
        // Invoice data of a payment: the decision, the issued invoice's number and date, and a new check, which asks VIES (docs/INVOICE_DATA.md).
        'invoice_data_manage' => [
            'POST' => [
                '~^/owner/billing/invoice-data/'.self::UUID.'/(?:decision|recheck|invoice)$~D',
            ],
            'PUT' => [],
        ],
        'content_manage' => [
            'POST' => [
                '~^/owner/content/'.self::SECTION.'/'.self::LOCALE.'/unpublish$~D',
                '~^/owner/content/'.self::SECTION.'/'.self::LOCALE.'/discard$~D',
            ],
            'PUT' => ['~^/owner/content/'.self::SECTION.'/'.self::LOCALE.'$~D'],
        ],
        'seo_manage' => [
            'POST' => [
                '~^/owner/seo/'.self::SECTION.'/'.self::LOCALE.'/unpublish$~D',
                '~^/owner/seo/'.self::SECTION.'/'.self::LOCALE.'/discard$~D',
            ],
            'PUT' => ['~^/owner/seo/'.self::SECTION.'/'.self::LOCALE.'$~D'],
        ],
        'legal_manage' => [
            'POST' => [
                '~^/owner/legal-documents$~D',
                '~^/owner/legal-documents/'.self::ID.'/approve$~D',
                '~^/owner/legal-documents/'.self::ID.'/publish$~D',
                '~^/owner/legal-documents/'.self::ID.'/retire$~D',
            ],
            'PUT' => ['~^/owner/legal-documents/'.self::ID.'$~D'],
        ],
        // Settings sections (not backups, not mail) and the seller tax profile. The mail test (sends a message) is not here.
        'settings_manage' => [
            'POST' => ['~^/owner/settings/billing-tax/seller-profiles$~D'],
            'PUT' => ['~^/owner/settings/'.self::SETTINGS_SECTION.'$~D'],
        ],
        // Privacy cases, report-only execution previews and the retention reporting gate. Approving an erasure plan is not here.
        'privacy_manage' => [
            'POST' => [
                '~^/owner/privacy-requests/closure/preview$~D',
                '~^/owner/privacy-requests/closure$~D',
                '~^/owner/privacy-requests/'.self::UUID.'/transition$~D',
                '~^/owner/privacy-requests/'.self::UUID.'/restrict-account-access$~D',
                '~^/owner/privacy-requests/'.self::UUID.'/restore-account-access$~D',
                '~^/owner/privacy-requests/'.self::UUID.'/exports/retry$~D',
                '~^/owner/privacy-requests/'.self::UUID.'/exports/revoke$~D',
                '~^/owner/privacy-requests/'.self::UUID.'/execution-plans$~D',
                '~^/owner/privacy-requests/'.self::UUID.'/execution-plans/'.self::ID.'/cancel$~D',
                '~^/owner/settings/privacy-retention/'.self::POLICY_KEY.'/draft$~D',
                '~^/owner/settings/privacy-retention/'.self::UUID.'/preview$~D',
                '~^/owner/settings/privacy-retention/'.self::UUID.'/activate-reporting$~D',
            ],
            'PUT' => [],
        ],
        // Integration credentials: entering or replacing one of INTEGRATION_CREDENTIAL_IDS (wordfence_feed and the three Stripe ids; the
        // gate reads the body field id). The value is encrypted at rest and never shown, logged or audited. Every other credential,
        // removing a key (DELETE) and the AI provider health check are not here.
        'integrations_manage' => [
            'POST' => ['~^/owner/integrations$~D'],
            'PUT' => [],
        ],
        // Monitoring: a maintenance window (suppresses alerts for the stated period).
        'monitoring_manage' => [
            'POST' => ['~^/owner/monitoring/maintenance$~D'],
            'PUT' => [],
        ],
        // The signed-in Owner's own notification settings and push devices (docs/OWNER_NOTIFICATIONS.md). Sending the test push
        // calls the browser vendors' push service for the Owner's own devices only, with a fixed text.
        'notifications_manage' => [
            'POST' => [
                '~^/owner/notifications/push-subscriptions$~D',
                '~^/owner/notifications/push-subscriptions/'.self::ID.'/remove$~D',
                '~^/owner/notifications/push-test$~D',
            ],
            'PUT' => ['~^/owner/notifications/settings$~D'],
        ],
    ];

    /** Whether the environment asked for any owner mutation (also when the profile or the list refuses it). */
    public function requested(): bool
    {
        $raw = config('marketing_release.production_owner_mutations');

        return $raw !== null && $raw !== '';
    }

    /**
     * Why the requested owner mutations stay closed. Fixed codes, never values.
     *
     * @return list<string>
     */
    public function problems(): array
    {
        $problems = [];
        if (config('marketing_release.production_owner_enabled') !== true || config('marketing_release.profile') !== 'production_owner') {
            $problems[] = 'production_owner_not_eligible';
        }
        $names = self::parse(config('marketing_release.production_owner_mutations'));
        if ($names === null) {
            $problems[] = 'owner_mutations_malformed';
        } elseif (array_diff($names, array_keys(self::MUTATIONS)) !== []) {
            $problems[] = 'owner_mutation_unknown';
        }

        return $problems;
    }

    /** @return list<string> the owner mutations open right now; empty unless every condition holds */
    public function enabled(): array
    {
        if ($this->problems() !== []) {
            return [];
        }

        return self::parse(config('marketing_release.production_owner_mutations')) ?? [];
    }

    /**
     * The one accepted method override: a real POST whose body carries _method=PUT, to an open PUT path. No header
     * and no query-string override; the gate refuses the override headers before this runs anyway.
     */
    public function allowsFormOverride(Request $request): bool
    {
        return $request->getRealMethod() === 'POST'
            && $request->method() === 'PUT'
            && $request->request->get('_method') === 'PUT'
            && ! $request->query->has('_method')
            && ! $request->headers->has('x-http-method-override')
            && $this->matches('PUT', $request->getPathInfo());
    }

    /** The caller has already proven identity, host, headers and the method override; the database probe still follows. */
    public function allowsRequest(Request $request): bool
    {
        return match ($request->method()) {
            'POST' => $request->getRealMethod() === 'POST' && $this->matches('POST', $request->getPathInfo()) && $this->bodyAllowed($request),
            // A PUT only through the exact browser form override, never a real PUT.
            'PUT' => $this->allowsFormOverride($request),
            default => false,
        };
    }

    /**
     * Some paths carry what they act on in the body. For the credential form that is the form field `id`: it has to be one
     * string, exactly one of INTEGRATION_CREDENTIAL_IDS, in the form body (not the query string). The body has to be a real
     * form (urlencoded or multipart): Request::capture() replaces the request bag with the decoded JSON for a JSON body,
     * so the Content-Type is checked here instead of relying on an empty bag. Missing, empty, an array, other case or
     * padding: closed.
     */
    private function bodyAllowed(Request $request): bool
    {
        if ($request->getPathInfo() !== self::INTEGRATIONS_PATH) {
            return true;
        }
        $id = $request->request->all()['id'] ?? null;

        return $request->getContentTypeFormat() === 'form'
            && ! $request->isJson()
            && ! $request->query->has('id')
            && is_string($id)
            && in_array($id, self::INTEGRATION_CREDENTIAL_IDS, true);
    }

    private function matches(string $method, string $path): bool
    {
        foreach ($this->enabled() as $name) {
            foreach (self::MUTATIONS[$name][$method] as $pattern) {
                if (preg_match($pattern, $path) === 1) {
                    return true;
                }
            }
        }

        return false;
    }

    /**
     * PRODUCTION_OWNER_MUTATIONS, strictly. Absent or empty: nothing. Anything that is not the canonical lowercase,
     * comma-separated list without blanks, empty items or repeated names: null (malformed, closes every mutation).
     *
     * @return list<string>|null
     */
    public static function parse(mixed $raw): ?array
    {
        if ($raw === null || $raw === '') {
            return [];
        }
        if (! is_string($raw) || preg_match(self::LIST, $raw) !== 1) {
            return null;
        }
        $names = explode(',', $raw);

        return count($names) === count(array_unique($names)) ? $names : null;
    }
}
