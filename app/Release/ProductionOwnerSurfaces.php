<?php

namespace App\Release;

/**
 * The owner surfaces the production_owner profile can open, each switched on by name in
 * PRODUCTION_OWNER_SURFACES (comma separated). Authentication paths are not a surface: they
 * are always part of the profile. Only GET/HEAD reads that need no outbound call are listed.
 * An unknown name opens nothing; an empty list opens only the sign-in paths.
 */
final class ProductionOwnerSurfaces
{
    public const DEFAULT = ['dashboard'];

    private const UUID = '[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}';

    /** A database id in a URL: digits, no leading zero, no sign. */
    private const ID = '[1-9][0-9]{0,18}';

    /** A catalogue price key such as wordpress.basic.monthly.hu (four dot-separated lowercase parts). */
    private const PRICE_KEY = '[a-z0-9_]+(?:\.[a-z0-9_]+){3}';

    /** A coupon code: letters, digits, - and _ (the same grammar the owner form enforces). */
    private const COUPON_CODE = '[A-Za-z0-9_-]{3,32}';

    /** A content section key such as home.hero or seo.home, and a two-letter locale. */
    private const SECTION = '[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)*';

    private const LOCALE = '[a-z]{2}';

    /** The owner settings sections (OwnerSettings::GROUPS; a test keeps the two in step). */
    private const SETTINGS_SECTION = '(?:general|localization|pricing|mail|backups|billing_tax|system)';

    /** @var array<string, array{paths: list<string>, patterns: list<string>}> */
    public const SURFACES = [
        'dashboard' => ['paths' => ['/owner'], 'patterns' => []],
        'customers_read' => ['paths' => ['/owner/customers', '/owner/withdrawals'], 'patterns' => ['~^/owner/customers/'.self::UUID.'$~D']],
        'websites_read' => ['paths' => ['/owner/websites'], 'patterns' => ['~^/owner/websites/'.self::UUID.'$~D']],
        'operators_read' => ['paths' => ['/owner/operators'], 'patterns' => ['~^/owner/operators/[0-9]+$~D']],

        // Sections added so the whole production Owner Admin can be read. Each is closed until it is named in
        // PRODUCTION_OWNER_SURFACES. Pages that call out to a third party on a plain GET are not here: the platform
        // backups page (S3 lookup) and the Cloudflare DNS pages. See docs/PRODUCTION_OPERATOR_CONSOLE.md.
        'pricing_read' => [
            'paths' => ['/owner/pricing', '/owner/pricing/stripe-catalogue'],
            'patterns' => [
                '~^/owner/pricing/prices/'.self::PRICE_KEY.'$~D',
                '~^/owner/pricing/stripe-catalogue/[0-9A-HJKMNP-TV-Za-hjkmnp-tv-z]{26}$~D',
            ],
        ],
        'coupons_read' => [
            'paths' => ['/owner/coupons', '/owner/coupons/create'],
            'patterns' => ['~^/owner/coupons/'.self::COUPON_CODE.'$~D'],
        ],
        'offers_read' => [
            'paths' => ['/owner/offers', '/owner/offers/create'],
            'patterns' => ['~^/owner/offers/'.self::UUID.'$~D'],
        ],
        'billing_read' => [
            'paths' => ['/owner/billing/invoice-intents', '/owner/billing/markers', '/owner/billing/invoice-data', '/owner/billing/eu-sales', '/owner/billing/revenue-watch'],
            'patterns' => ['~^/owner/billing/invoice-intents/'.self::ID.'$~D'],
        ],
        'content_read' => [
            'paths' => ['/owner/content'],
            'patterns' => [
                '~^/owner/content/'.self::SECTION.'/'.self::LOCALE.'$~D',
                '~^/owner/preview/'.self::LOCALE.'$~D',
            ],
        ],
        'seo_read' => [
            'paths' => ['/owner/seo'],
            'patterns' => ['~^/owner/seo/'.self::SECTION.'/'.self::LOCALE.'$~D'],
        ],
        'system_read' => ['paths' => ['/owner/system'], 'patterns' => []],
        'monitoring_read' => ['paths' => ['/owner/monitoring'], 'patterns' => []],
        // The Owner notifications web app: alerts list, settings page and JSON, manifest, service worker, brand icons.
        // Needs monitoring_read as well for the alert links to resolve.
        'notifications_read' => [
            'paths' => [
                '/owner/notifications/alerts', '/owner/notifications/preferences', '/owner/notifications/settings',
                '/owner/notifications/manifest.webmanifest', '/owner/notifications/sw.js',
            ],
            'patterns' => ['~^/owner/notifications/icons/icon-(?:180|192|512)\.png$~D'],
        ],
        'platform_updates_read' => [
            'paths' => ['/owner/system/platform-updates'],
            'patterns' => ['~^/owner/system/platform-updates/advisories/'.self::ID.'$~D'],
        ],
        'privacy_read' => [
            'paths' => ['/owner/privacy-requests', '/owner/privacy-requests/closure', '/owner/settings/privacy-retention'],
            'patterns' => [
                '~^/owner/privacy-requests/'.self::UUID.'$~D',
                '~^/owner/privacy-requests/'.self::UUID.'/execution-plans/'.self::ID.'$~D',
            ],
        ],
        'legal_read' => [
            'paths' => ['/owner/legal-documents'],
            'patterns' => ['~^/owner/legal-documents/'.self::ID.'/edit$~D'],
        ],
        'settings_read' => [
            'paths' => ['/owner/settings'],
            'patterns' => ['~^/owner/settings/'.self::SETTINGS_SECTION.'$~D'],
        ],
        'integrations_read' => ['paths' => ['/owner/integrations'], 'patterns' => []],
    ];

    /** @return list<string> the known surface names that are switched on */
    public function enabled(): array
    {
        $configured = config('marketing_release.production_owner_surfaces', self::DEFAULT);
        if (! is_array($configured)) {
            return [];
        }

        return array_values(array_filter(
            array_unique($configured),
            static fn ($name): bool => is_string($name) && array_key_exists($name, self::SURFACES),
        ));
    }

    public function allowsRead(string $path): bool
    {
        foreach ($this->enabled() as $name) {
            $surface = self::SURFACES[$name];
            if (in_array($path, $surface['paths'], true)) {
                return true;
            }
            foreach ($surface['patterns'] as $pattern) {
                if (preg_match($pattern, $path) === 1) {
                    return true;
                }
            }
        }

        return false;
    }

    /** @return list<string> */
    public static function parse(mixed $raw): array
    {
        if ($raw === null) {
            return self::DEFAULT; // the variable is absent
        }
        if (! is_string($raw)) {
            return []; // an explicit value that is not a list (for example false) opens nothing
        }

        return array_values(array_filter(array_map(
            static fn (string $name): string => strtolower(trim($name)),
            explode(',', $raw),
        ), static fn (string $name): bool => $name !== ''));
    }
}
