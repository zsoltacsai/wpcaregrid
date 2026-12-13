<?php

namespace App\Connector;

/**
 * The closed list of FUNCTIONAL_CHECK kinds (docs/REMOTE_UPDATES_PLAN.md 3.1). The server names kinds only, never a
 * URL: the Connector resolves each page from the site's own WordPress settings.
 */
final class FunctionalCheckKinds
{
    public const ALL = ['front_page', 'login_page', 'rest_root', 'woo_shop', 'woo_product', 'woo_cart', 'woo_checkout'];

    public const BASE = ['front_page', 'login_page', 'rest_root'];

    public const WOOCOMMERCE = ['woo_shop', 'woo_product', 'woo_cart', 'woo_checkout'];

    /** Per-check outcomes a Connector may report. */
    public const RESULTS = ['pass', 'fail', 'attention', 'unknown', 'not_applicable'];

    /**
     * The overall outcome, computed here from the per-check outcomes (never taken from the Connector):
     * any fail → fail; any attention → attention; every applicable check pass → pass; otherwise unknown.
     * unknown is never pass (CLAUDE.md 18). With no applicable check there is no outcome: unknown.
     *
     * @param  array<string, string>  $checks
     */
    public static function overall(array $checks): string
    {
        $applicable = array_filter($checks, fn ($result) => $result !== 'not_applicable');
        if ($applicable === []) {
            return 'unknown';
        }
        $results = array_values($applicable);

        return match (true) {
            in_array('fail', $results, true) => 'fail',
            in_array('attention', $results, true) => 'attention',
            in_array('unknown', $results, true) => 'unknown',
            default => 'pass',
        };
    }
}
