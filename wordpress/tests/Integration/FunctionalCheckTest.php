<?php

namespace WPCareGrid\Connector\Tests\Integration;

use WPCareGrid\Connector\Health\FunctionalChecker;
use WPCareGrid\Connector\Jobs\Handlers\FunctionalCheckHandler;
use WPCareGrid\Connector\Jobs\InvalidPayload;
use WPCareGrid\Connector\Jobs\JobRegistry;
use WPCareGrid\Connector\Tests\Support\TestCase;

/**
 * FUNCTIONAL_CHECK: fixed, read-only HTTP checks of the site's own pages (docs/REMOTE_UPDATES_PLAN.md 3.1).
 * The pages are answered through pre_http_request; no real network is used.
 */
final class FunctionalCheckTest extends TestCase
{
    /** Pages are keyed by host and path: scheme and query string are not part of the key. */
    private const HOME = 'site.example/';

    /** @var array<int, string> */
    private array $urls = [];

    private $filter;

    protected function setUp(): void
    {
        parent::setUp();
        $this->pair();
    }

    protected function tearDown(): void
    {
        if ($this->filter) {
            remove_filter('pre_http_request', $this->filter, 99);
        }
        parent::tearDown();
    }

    /** @param array<string, array|\WP_Error> $pages URL prefix (without query) => response spec */
    private function serve_pages(array $pages): void
    {
        $this->urls = [];
        $this->filter = function ($pre, array $args, string $url) use ($pages) {
            if (! in_array(wp_parse_url($url, PHP_URL_HOST), ['site.example', 'evil.example'], true)) {
                return $pre;
            }
            $this->urls[] = $url;
            $this->assertSame(0, $args['redirection'], 'a redirect is never followed');
            $this->assertTrue($args['reject_unsafe_urls'], 'the safe request API refuses private and loopback destinations');
            $this->assertSame('GET', strtoupper($args['method'] ?? 'GET'));
            $path = $this->key($url);
            $spec = $pages[$path] ?? ['status' => 404, 'body' => 'not found'];
            if ($spec instanceof \WP_Error) {
                return $spec;
            }

            return [
                'headers' => $spec['headers'] ?? [],
                'body' => $spec['body'] ?? '',
                'response' => ['code' => $spec['status'], 'message' => ''],
                'cookies' => [],
                'filename' => null,
            ];
        };
        add_filter('pre_http_request', $this->filter, 99, 3);
    }

    private function key(string $url): string
    {
        return preg_replace('#^https?://#', '', (string) strtok($url, '?'));
    }

    private function html(string $inner = ''): string
    {
        return '<!doctype html><html><head><title>x</title></head><body class="home">'.$inner.'</body></html>';
    }

    private function healthy_pages(): array
    {
        return [
            self::HOME => ['status' => 200, 'body' => $this->html()],
            $this->key(wp_login_url()) => ['status' => 200, 'body' => $this->html('<input name="user_login">')],
            $this->key(rest_url()) => ['status' => 200, 'body' => '{"name":"Site","routes":{}}'],
        ];
    }

    private function checker(): FunctionalChecker
    {
        return new FunctionalChecker(static fn (string $host): array => strtolower($host) === 'localhost' ? ['127.0.0.1'] : ['93.184.216.34']);
    }

    public function test_healthy_pages_pass_and_woocommerce_checks_are_not_applicable_without_woocommerce(): void
    {
        $this->serve_pages($this->healthy_pages());

        $results = $this->checker()->run(FunctionalChecker::KINDS);

        $this->assertSame('pass', $results['front_page']['result']);
        $this->assertSame('pass', $results['login_page']['result']);
        $this->assertSame('pass', $results['rest_root']['result']);
        foreach (['woo_shop', 'woo_product', 'woo_cart', 'woo_checkout'] as $kind) {
            $this->assertSame('not_applicable', $results[$kind]['result'], $kind);
            $this->assertSame('WOOCOMMERCE_NOT_ACTIVE', $results[$kind]['code']);
        }
        foreach ($this->urls as $url) {
            $this->assertSame('site.example', wp_parse_url($url, PHP_URL_HOST), 'only the site\'s own host is requested');
        }
    }

    public function test_a_server_error_or_a_critical_error_page_fails_the_front_page(): void
    {
        $pages = $this->healthy_pages();
        $pages[self::HOME] = ['status' => 500, 'body' => 'boom'];
        $this->serve_pages($pages);
        $this->assertSame(['result' => 'fail', 'http_code' => 500, 'code' => 'SERVER_ERROR'], $this->checker()->run(['front_page'])['front_page']);

        remove_filter('pre_http_request', $this->filter, 99);
        $pages[self::HOME] = ['status' => 200, 'body' => $this->html('There has been a critical error on this website.')];
        $this->serve_pages($pages);
        $this->assertSame('FATAL_ERROR_PAGE', $this->checker()->run(['front_page'])['front_page']['code']);
    }

    public function test_a_blocked_loopback_is_unknown_never_a_pass(): void
    {
        $blocked = new \WP_Error('http_request_failed', 'blocked');
        $this->serve_pages([self::HOME => $blocked, $this->key(wp_login_url()) => $blocked, $this->key(rest_url()) => $blocked]);

        $results = $this->checker()->run(['front_page', 'login_page', 'rest_root']);

        foreach ($results as $result) {
            $this->assertSame('unknown', $result['result']);
            $this->assertSame('REQUEST_FAILED', $result['code']);
            $this->assertNull($result['http_code']);
        }
    }

    public function test_same_home_loopback_is_rejected_before_the_safe_http_request(): void
    {
        $homeFilter = static fn () => 'http://localhost:8318';
        add_filter('pre_option_home', $homeFilter);
        $requests = [];
        $requestFilter = static function ($pre, array $args, string $url) use (&$requests) {
            $requests[] = $url;

            return ['headers' => [], 'body' => '<html></html>', 'response' => ['code' => 200, 'message' => ''], 'cookies' => [], 'filename' => null];
        };
        add_filter('pre_http_request', $requestFilter, 99, 3);

        try {
            $result = $this->checker()->run(['front_page'])['front_page'];
        } finally {
            remove_filter('pre_http_request', $requestFilter, 99);
            remove_filter('pre_option_home', $homeFilter);
        }

        $this->assertSame(['result' => 'unknown', 'http_code' => null, 'code' => 'REQUEST_FAILED'], $result);
        $this->assertSame([], $requests, 'same-host localhost must be refused before HTTP');
    }

    public function test_the_validated_addresses_are_pinned_for_the_request_only(): void
    {
        $during = null;
        $filter = static function ($pre, array $args, string $url) use (&$during) {
            $during = has_action('http_api_curl') !== false;
            if ($during && function_exists('curl_init')) {
                $handle = curl_init();
                do_action_ref_array('http_api_curl', [&$handle, $args, $url]);
            }

            return ['headers' => [], 'body' => '<html></html>', 'response' => ['code' => 200, 'message' => ''], 'cookies' => [], 'filename' => null];
        };
        add_filter('pre_http_request', $filter, 99, 3);

        try {
            $this->checker()->run(['front_page']);
        } finally {
            remove_filter('pre_http_request', $filter, 99);
        }

        $this->assertTrue($during, 'the address pin is active while the request is made');
        $this->assertFalse(has_action('http_api_curl'), 'the pin is removed after the request');
    }

    public function test_without_the_curl_transport_the_request_is_refused_not_made_unpinned(): void
    {
        $requests = 0;
        $transports = static fn (array $t): array => ['streams'];
        $filter = static function ($pre) use (&$requests) {
            $requests++;

            return $pre;
        };
        add_filter('http_api_transports', $transports);
        add_filter('pre_http_request', $filter, 99, 3);

        try {
            $result = $this->checker()->run(['front_page'])['front_page'];
        } finally {
            remove_filter('pre_http_request', $filter, 99);
            remove_filter('http_api_transports', $transports);
        }

        $this->assertSame(['result' => 'unknown', 'http_code' => null, 'code' => 'REQUEST_FAILED'], $result);
        $this->assertSame(0, $requests, 'no request is made when the addresses cannot be pinned');
    }

    public function test_a_moved_login_page_and_a_restricted_rest_api_need_attention_not_failure(): void
    {
        $pages = $this->healthy_pages();
        $pages[$this->key(wp_login_url())] = ['status' => 302, 'body' => '', 'headers' => ['location' => 'https://site.example/secret-login/']];
        $pages[$this->key(rest_url())] = ['status' => 401, 'body' => '{"code":"rest_cannot_access"}'];
        $this->serve_pages($pages);

        $results = $this->checker()->run(['login_page', 'rest_root']);

        $this->assertSame('attention', $results['login_page']['result']);
        $this->assertSame('attention', $results['rest_root']['result']);
    }

    public function test_a_redirect_to_another_host_is_attention_and_is_never_followed(): void
    {
        $pages = $this->healthy_pages();
        $pages[self::HOME] = ['status' => 301, 'body' => '', 'headers' => ['location' => 'https://evil.example/']];
        $this->serve_pages($pages);

        $result = $this->checker()->run(['front_page'])['front_page'];

        $this->assertSame('attention', $result['result']);
        $this->assertSame('REDIRECT_OTHER_HOST', $result['code']);
        foreach ($this->urls as $url) {
            $this->assertStringNotContainsString('evil.example', $url);
        }
    }

    public function test_the_job_reports_only_outcomes_and_codes_never_a_response_body(): void
    {
        $this->serve_pages($this->healthy_pages());
        $job = $this->job('FUNCTIONAL_CHECK', ['checks' => ['front_page', 'rest_root'], 'update_job_uuid' => wp_generate_uuid4()]);
        $this->serve_jobs($job);

        $this->plugin()->runner()->poll();

        $result = $this->posted_result($job['uuid']);
        $this->assertSame('success', $result['status']);
        $this->assertSame('FUNCTIONAL_CHECKED', $result['result_code']);
        $this->assertSame(['front_page', 'rest_root'], array_keys($result['data']['functional']['checks']));
        $this->assertStringNotContainsString('Site', wp_json_encode($result['data']), 'no page content is sent');
    }

    public function test_the_payload_is_a_closed_list_with_no_url_or_selector(): void
    {
        $handler = new FunctionalCheckHandler(new FunctionalChecker);
        $this->assertSame('functional_check', $handler->capability());
        $this->assertContains('functional_check', JobRegistry::capabilities());

        foreach ([
            ['checks' => ['front_page'], 'url' => 'https://evil.example/'],
            ['checks' => ['https://evil.example/']],
            ['checks' => ['front_page', 'front_page']],
            ['checks' => []],
            ['checks' => 'front_page'],
            ['checks' => ['front_page'], 'update_job_uuid' => 'not-a-uuid'],
            [],
        ] as $payload) {
            try {
                $handler->validate($payload);
                $this->fail('accepted '.wp_json_encode($payload));
            } catch (InvalidPayload) {
                $this->addToAssertionCount(1);
            }
        }
        $this->assertSame(['checks' => ['front_page'], 'update_job_uuid' => null], $handler->validate(['checks' => ['front_page']]));
    }
}
