<?php

namespace WPCareGrid\Connector\Health;

use Closure;

/**
 * Fixed, read-only HTTP checks of the site's own pages after an update (FUNCTIONAL_CHECK).
 *
 * The server names check kinds only; every URL comes from this site's own WordPress settings and must stay on the
 * site's own host. Requests are GET only, never follow a redirect, are size- and time-limited, and send no cookie,
 * credential or form data, and go through WordPress's safe request API (no private or loopback destination). Nothing is added to a cart, submitted, logged in or ordered. The result holds only an
 * outcome, the HTTP status and short fixed codes: no response body is stored or sent.
 *
 * Outcomes: pass | fail | attention | unknown (e.g. loopback blocked) | not_applicable (WooCommerce not active).
 * unknown is never pass. A page served from a cache can pass although PHP is broken; the wording of the server says
 * "the pages answered", nothing more.
 */
final class FunctionalChecker
{
    public const KINDS = ['front_page', 'login_page', 'rest_root', 'woo_shop', 'woo_product', 'woo_cart', 'woo_checkout'];

    private const REQUEST_TIMEOUT = 10;

    private const TOTAL_BUDGET = 60;

    private const MAX_BYTES = 1048576;

    private float $deadline = 0.0;

    private ?Closure $hostResolver;

    /** A resolver can be injected by the isolated integration tests; production always uses the system resolver. */
    public function __construct(?callable $hostResolver = null)
    {
        $this->hostResolver = $hostResolver === null ? null : Closure::fromCallable($hostResolver);
    }

    /** Resolve the already host-matched home URL before WordPress's safe API, which exempts its exact home host. */
    private function resolveHostAddresses(string $host): array
    {
        if ($this->hostResolver !== null) {
            return ($this->hostResolver)($host);
        }
        $addresses = gethostbynamel($host) ?: [];
        foreach (@dns_get_record($host, DNS_AAAA) ?: [] as $record) {
            if (is_string($record['ipv6'] ?? null)) {
                $addresses[] = $record['ipv6'];
            }
        }

        return array_values(array_unique($addresses));
    }

    /**
     * @param  list<string>  $kinds
     * @return array<string, array{result: string, http_code: ?int, code: ?string}>
     */
    public function run(array $kinds): array
    {
        $this->deadline = microtime(true) + self::TOTAL_BUDGET;
        $results = [];
        foreach (self::KINDS as $kind) {
            if (! in_array($kind, $kinds, true)) {
                continue;
            }
            $results[$kind] = $this->deadline - microtime(true) <= 1
                ? $this->outcome('unknown', null, 'BUDGET_EXHAUSTED')
                : $this->{'check_'.$kind}();
        }

        return $results;
    }

    private function check_front_page(): array
    {
        $page = $this->fetch(home_url('/'), true);
        if (isset($page['outcome'])) {
            return $page['outcome'];
        }
        $code = $page['code'];
        if ($code >= 500) {
            return $this->outcome('fail', $code, 'SERVER_ERROR');
        }
        if ($this->is_redirect($code)) {
            return $this->own_host_redirect($page) ? $this->outcome('pass', $code, 'REDIRECT_OWN_HOST') : $this->outcome('attention', $code, 'REDIRECT_OTHER_HOST');
        }
        if ($code < 200 || $code >= 300) {
            return $this->outcome('fail', $code, 'UNEXPECTED_STATUS');
        }
        if ($this->has_fatal_marker($page['body'])) {
            return $this->outcome('fail', $code, 'FATAL_ERROR_PAGE');
        }
        if (stripos($page['body'], '<html') === false || (! $page['truncated'] && stripos($page['body'], '</html>') === false)) {
            return $this->outcome('fail', $code, 'NOT_A_COMPLETE_HTML_PAGE');
        }

        return $this->outcome('pass', $code, null);
    }

    private function check_login_page(): array
    {
        $page = $this->fetch(wp_login_url(), false);
        if (isset($page['outcome'])) {
            return $page['outcome'];
        }
        $code = $page['code'];
        if ($code >= 500) {
            return $this->outcome('fail', $code, 'SERVER_ERROR');
        }
        // A security plugin may move or hide the login page: that is a fact to look at, not a failure.
        if ($this->is_redirect($code) || in_array($code, [401, 403, 404], true)) {
            return $this->outcome('attention', $code, 'LOGIN_PAGE_MOVED_OR_RESTRICTED');
        }
        if ($code === 200 && stripos($page['body'], 'user_login') !== false && ! $this->has_fatal_marker($page['body'])) {
            return $this->outcome('pass', $code, null);
        }

        return $code === 200 ? $this->outcome('attention', $code, 'LOGIN_FORM_NOT_FOUND') : $this->outcome('fail', $code, 'UNEXPECTED_STATUS');
    }

    private function check_rest_root(): array
    {
        $page = $this->fetch(rest_url(), false);
        if (isset($page['outcome'])) {
            return $page['outcome'];
        }
        $code = $page['code'];
        if ($code >= 200 && $code < 300) {
            return is_array(json_decode($page['body'], true)) ? $this->outcome('pass', $code, null) : $this->outcome('fail', $code, 'INVALID_JSON');
        }
        if (in_array($code, [401, 403], true)) {
            return $this->outcome('attention', $code, 'REST_RESTRICTED');
        }

        return $this->outcome('fail', $code, $code >= 500 ? 'SERVER_ERROR' : 'UNEXPECTED_STATUS');
    }

    private function check_woo_shop(): array
    {
        if (! $this->woocommerce_active()) {
            return $this->outcome('not_applicable', null, 'WOOCOMMERCE_NOT_ACTIVE');
        }
        $url = (string) wc_get_page_permalink('shop');

        return $url === '' ? $this->outcome('attention', null, 'PAGE_NOT_CONFIGURED') : $this->plain_page($url, true);
    }

    private function check_woo_product(): array
    {
        if (! $this->woocommerce_active()) {
            return $this->outcome('not_applicable', null, 'WOOCOMMERCE_NOT_ACTIVE');
        }
        $ids = function_exists('wc_get_products') ? wc_get_products(['limit' => 1, 'status' => 'publish', 'visibility' => 'visible', 'return' => 'ids']) : [];
        if (! is_array($ids) || $ids === []) {
            return $this->outcome('not_applicable', null, 'NO_PUBLIC_PRODUCT');
        }
        $page = $this->fetch((string) get_permalink((int) $ids[0]), true);
        if (isset($page['outcome'])) {
            return $page['outcome'];
        }
        $code = $page['code'];
        if ($this->is_redirect($code)) {
            return $this->outcome('attention', $code, 'UNEXPECTED_REDIRECT');
        }
        if ($code === 200 && ! $this->has_fatal_marker($page['body'])) {
            return stripos($page['body'], 'single-product') !== false ? $this->outcome('pass', $code, null) : $this->outcome('attention', $code, 'PRODUCT_MARKER_NOT_FOUND');
        }

        return $this->outcome('fail', $code, $code >= 500 ? 'SERVER_ERROR' : ($code === 200 ? 'FATAL_ERROR_PAGE' : 'UNEXPECTED_STATUS'));
    }

    private function check_woo_cart(): array
    {
        return $this->woocommerce_active() ? $this->plain_page((string) wc_get_cart_url(), true) : $this->outcome('not_applicable', null, 'WOOCOMMERCE_NOT_ACTIVE');
    }

    private function check_woo_checkout(): array
    {
        if (! $this->woocommerce_active()) {
            return $this->outcome('not_applicable', null, 'WOOCOMMERCE_NOT_ACTIVE');
        }
        $page = $this->fetch((string) wc_get_checkout_url(), true);
        if (isset($page['outcome'])) {
            return $page['outcome'];
        }
        $code = $page['code'];
        // An empty cart normally sends the visitor to the cart page: that is WooCommerce working as designed.
        // A redirect anywhere else is something to look at, not a pass.
        if ($this->is_redirect($code)) {
            return $this->redirects_to_cart($page) ? $this->outcome('pass', $code, 'REDIRECT_TO_CART') : $this->outcome('attention', $code, 'UNEXPECTED_REDIRECT');
        }
        if ($code === 200 && ! $this->has_fatal_marker($page['body'])) {
            return $this->outcome('pass', $code, null);
        }

        return $this->outcome('fail', $code, $code >= 500 ? 'SERVER_ERROR' : ($code === 200 ? 'FATAL_ERROR_PAGE' : 'UNEXPECTED_STATUS'));
    }

    private function plain_page(string $url, bool $bust_cache): array
    {
        $page = $this->fetch($url, $bust_cache);
        if (isset($page['outcome'])) {
            return $page['outcome'];
        }
        $code = $page['code'];
        // Shop and cart pages answer 200 (docs/REMOTE_UPDATES_PLAN.md 3.1); any redirect is something to look at, not a pass.
        if ($this->is_redirect($code)) {
            return $this->outcome('attention', $code, 'UNEXPECTED_REDIRECT');
        }
        if ($code === 200 && ! $this->has_fatal_marker($page['body'])) {
            return $this->outcome('pass', $code, null);
        }

        return $this->outcome('fail', $code, $code >= 500 ? 'SERVER_ERROR' : ($code === 200 ? 'FATAL_ERROR_PAGE' : 'UNEXPECTED_STATUS'));
    }

    /**
     * One GET. Either ['code' => int, 'body' => string, 'location' => string, 'truncated' => bool], or
     * ['outcome' => ...] when the request cannot be made or is not allowed (unknown, never a pass).
     */
    private function fetch(string $url, bool $bust_cache): array
    {
        $home_host = strtolower((string) wp_parse_url(home_url('/'), PHP_URL_HOST));
        $host = strtolower((string) wp_parse_url($url, PHP_URL_HOST));
        if ($url === '' || $home_host === '' || $host !== $home_host) {
            return ['outcome' => $this->outcome('unknown', null, 'URL_NOT_ON_OWN_HOST')];
        }
        $addresses = $this->public_addresses($host);
        if ($addresses === []) {
            return ['outcome' => $this->outcome('unknown', null, 'REQUEST_FAILED')];
        }
        if ($bust_cache) {
            $url = add_query_arg('wpcg_check', '1', $url);
        }
        $timeout = (int) max(1, min(self::REQUEST_TIMEOUT, floor($this->deadline - microtime(true))));
        // WordPress deliberately exempts the exact home host from its private-address check. Resolve it explicitly first:
        // a manipulated home URL must not turn this check into a request to a loopback/private service.
        // The validated addresses are pinned for this one request (CURLOPT_RESOLVE), so the transport cannot resolve the
        // name again to a different, private answer (DNS rebinding between check and request).
        // Pinning only works on the cURL transport. Without it the request would resolve the name again, so refuse it.
        if (! $this->can_pin_addresses()) {
            return ['outcome' => $this->outcome('unknown', null, 'REQUEST_FAILED')];
        }
        $pinFailed = false;
        $pin = $this->pin_addresses($host, (string) $url, $addresses, $pinFailed);
        add_action('http_api_curl', $pin, 10, 1);
        try {
            $response = $this->safe_get($url, $timeout);
        } finally {
            remove_action('http_api_curl', $pin, 10);
        }
        if ($pinFailed || is_wp_error($response)) {
            // Many hosts block loopback requests; that is not a site failure, and not a pass either.
            return ['outcome' => $this->outcome('unknown', null, 'REQUEST_FAILED')];
        }
        $body = (string) wp_remote_retrieve_body($response);

        return [
            'code' => (int) wp_remote_retrieve_response_code($response),
            'body' => $body,
            'location' => (string) wp_remote_retrieve_header($response, 'location'),
            'truncated' => strlen($body) >= self::MAX_BYTES,
        ];
    }

    /** @param list<string> $addresses validated public addresses of $host */
    private function pin_addresses(string $host, string $url, array $addresses, bool &$failed): Closure
    {
        $scheme = strtolower((string) wp_parse_url($url, PHP_URL_SCHEME));
        $port = (int) (wp_parse_url($url, PHP_URL_PORT) ?: ($scheme === 'http' ? 80 : 443));
        $entry = $host.':'.$port.':'.implode(',', array_map(static fn (string $a): string => str_contains($a, ':') ? '['.$a.']' : $a, $addresses));

        return static function ($handle) use ($entry, &$failed): void {
            if (! defined('CURLOPT_RESOLVE') || ! ($handle instanceof \CurlHandle || is_resource($handle)) || ! curl_setopt($handle, CURLOPT_RESOLVE, [$entry])) {
                $failed = true;
            }
        };
    }

    /** True when WordPress will use the cURL transport, the only one that can pin the validated addresses. */
    private function can_pin_addresses(): bool
    {
        if (! function_exists('curl_init') || ! defined('CURLOPT_RESOLVE')) {
            return false;
        }
        if (! class_exists('WP_Http_Curl')) {
            require_once ABSPATH.WPINC.'/class-wp-http-curl.php';
        }

        return \WP_Http_Curl::test(['ssl' => true]) && ! has_filter('http_api_transports');
    }

    /** @return array|\WP_Error */
    private function safe_get(string $url, int $timeout)
    {
        return wp_safe_remote_get($url, [
            'timeout' => $timeout,
            'reject_unsafe_urls' => true,
            'redirection' => 0,
            'limit_response_size' => self::MAX_BYTES,
            'sslverify' => apply_filters('https_local_ssl_verify', false),
            'cookies' => [],
            'headers' => ['Cache-Control' => 'no-cache'],
        ]);
    }

    /**
     * WordPress's URL validator skips DNS classification when the request host matches the configured home host, so the
     * checker classifies the addresses itself and pins them for the request (see fetch()).
     *
     * @return list<string> the host's addresses when every one is public; an empty list otherwise
     */
    private function public_addresses(string $host): array
    {
        $host = rtrim($host, '.');
        if ($host === '' || $host === 'localhost' || str_ends_with($host, '.localhost')) {
            return [];
        }
        $addresses = filter_var($host, FILTER_VALIDATE_IP) !== false ? [$host] : $this->resolveHostAddresses($host);
        if ($addresses === []) {
            return [];
        }
        foreach ($addresses as $address) {
            if (! is_string($address)
                || filter_var($address, FILTER_VALIDATE_IP, FILTER_FLAG_NO_PRIV_RANGE | FILTER_FLAG_NO_RES_RANGE) === false) {
                return [];
            }
        }

        return array_values($addresses);
    }

    private function is_redirect(int $code): bool
    {
        return $code >= 300 && $code < 400;
    }

    /** The redirect stays on the site's own host (a relative Location counts). */
    private function own_host_redirect(array $page): bool
    {
        $host = wp_parse_url($page['location'], PHP_URL_HOST);

        return $host === null || $host === false || strtolower((string) $host) === strtolower((string) wp_parse_url(home_url('/'), PHP_URL_HOST));
    }

    /** The redirect goes to the cart page of this site (same host and path; a relative Location counts). */
    private function redirects_to_cart(array $page): bool
    {
        if (! $this->own_host_redirect($page)) {
            return false;
        }
        $target = untrailingslashit((string) wp_parse_url($page['location'], PHP_URL_PATH));
        $cart = untrailingslashit((string) wp_parse_url((string) wc_get_cart_url(), PHP_URL_PATH));

        return $cart !== '' && $target === $cart;
    }

    private function has_fatal_marker(string $body): bool
    {
        return stripos($body, 'There has been a critical error') !== false || stripos($body, 'Fatal error:') !== false;
    }

    private function woocommerce_active(): bool
    {
        return class_exists('WooCommerce') && function_exists('wc_get_page_permalink') && function_exists('wc_get_cart_url') && function_exists('wc_get_checkout_url');
    }

    /** @return array{result: string, http_code: ?int, code: ?string} */
    private function outcome(string $result, ?int $http_code, ?string $code): array
    {
        return ['result' => $result, 'http_code' => $http_code, 'code' => $code];
    }
}
