<?php

namespace WPCareGrid\Connector\Tests\Integration;

use WPCareGrid\Connector\Health\Checks\SiteHealthItems;
use WPCareGrid\Connector\Health\Checks\SiteHealthStatusCheck;
use WPCareGrid\Connector\Health\Finding;
use WPCareGrid\Connector\Health\HealthChecker;
use WPCareGrid\Connector\Tests\Support\TestCase;

final class SiteHealthItemsTest extends TestCase
{
    public function test_performance_critical_is_warning_and_security_critical_is_fail(): void
    {
        foreach (['Performance' => 'attention', 'Security' => 'critical', 'Other' => 'attention'] as $category => $overall) {
            $finding = SiteHealthItems::finding('page_cache', [
                'label' => '<b>Page cache is missing</b>', 'status' => 'critical',
                'badge' => ['label' => __($category)],
                'description' => '<p>DB_PASSWORD=secret https://private.example /var/www</p>',
                'actions' => '<script>alert(1)</script>',
            ]);
            $this->assertSame($overall, HealthChecker::summarise([$finding]));
            $this->assertSame('Page cache is missing', $finding->label);
            $this->assertSame($category.': critical', $finding->message);
            $this->assertSame('site_health.page_cache', $finding->id);
        }
        $good = SiteHealthItems::finding('page_cache', ['label' => str_repeat('á', 300), 'status' => 'good', 'badge' => ['label' => __('Performance')]]);
        $this->assertSame(Finding::PASS, $good->status);
        $this->assertSame(191, mb_strlen($good->label));
    }

    public function test_cached_counts_cannot_establish_severity(): void
    {
        set_transient('health-check-site-status-result', '{"critical":1,"recommended":7}');
        $this->assertSame(Finding::PASS, (new SiteHealthStatusCheck)->run()->status);
    }

    public function test_filtered_callables_are_never_invoked_and_skip_cron_is_respected(): void
    {
        $called = false;
        $filter = static function ($tests) use (&$called) {
            $tests['direct'] = [
                'php_version' => ['test' => static function () use (&$called) {
                    $called = true;
                }],
                'autoloaded_options' => ['test' => 'autoloaded_options', 'skip_cron' => true],
                'custom_test' => ['test' => static function () use (&$called) {
                    $called = true;
                }],
            ];
            $tests['async'] = [];

            return $tests;
        };
        add_filter('site_status_tests', $filter);
        try {
            $this->assertSame([], (new SiteHealthItems)->run());
            $this->assertFalse($called);
        } finally {
            remove_filter('site_status_tests', $filter);
        }
    }

    public function test_core_items_include_page_cache_and_heartbeat_does_not_run_tests(): void
    {
        $items = (new SiteHealthItems)->run();
        $this->assertLessThanOrEqual(25, count($items));
        $this->assertContains('site_health.page_cache', array_column($items, 'id'));
        foreach ($items as $item) {
            $this->assertMatchesRegularExpression('/^[a-z0-9_.-]{1,64}$/', $item->id);
            $this->assertMatchesRegularExpression('/^(Security|Performance|Other): (good|recommended|critical|unknown)$/', $item->message);
        }
        foreach ($this->http->requests as $request) {
            $this->assertLessThanOrEqual(1.0, $request['args']['timeout']);
            $this->assertSame(0, $request['args']['redirection']);
            $this->assertSame(1048576, $request['args']['limit_response_size']);
        }
        $http_count = count($this->http->requests);
        $this->plugin()->heartbeat()->payload();
        $this->assertCount($http_count, $this->http->requests);
    }

    public function test_deadline_stops_scheduling_and_restores_http_filter(): void
    {
        $tests = static fn () => ['direct' => [
            'autoloaded_options' => ['test' => 'autoloaded_options'],
            'insecure_registration' => ['test' => 'insecure_registration'],
        ]];
        $slow = static function () {
            usleep((SiteHealthItems::BUDGET_SECONDS * 1_000_000) + 10_000);

            return 800000;
        };
        add_filter('site_status_tests', $tests);
        add_filter('site_status_autoloaded_options_size_limit', $slow);
        try {
            $items = (new SiteHealthItems)->run();
            $this->assertCount(1, $items);
            $this->assertSame(Finding::UNKNOWN, $items[0]->status);
            $this->assertSame(['timeout' => 60], apply_filters('http_request_args', ['timeout' => 60]));
        } finally {
            remove_filter('site_status_tests', $tests);
            remove_filter('site_status_autoloaded_options_size_limit', $slow);
        }
    }

    public function test_test_exception_is_unknown_without_leaking_and_next_test_runs(): void
    {
        $tests = static fn () => ['direct' => [
            'wordpress_version' => ['test' => 'wordpress_version'],
            'php_default_timezone' => ['test' => 'php_default_timezone'],
        ]];
        $throw = static function () {
            throw new \RuntimeException('private-secret /var/www');
        };
        add_filter('site_status_tests', $tests);
        add_filter('pre_site_transient_update_core', $throw);
        try {
            $items = (new SiteHealthItems)->run();
            $this->assertCount(2, $items);
            $this->assertSame(Finding::UNKNOWN, $items[0]->status);
            $this->assertSame('Other: unknown', $items[0]->message);
            $this->assertSame('site_health.php_default_timezone', $items[1]->id);
        } finally {
            remove_filter('site_status_tests', $tests);
            remove_filter('pre_site_transient_update_core', $throw);
        }
    }

    public function test_output_buffers_opened_by_an_interrupted_test_are_unwound(): void
    {
        $tests = static fn () => ['direct' => [
            'wordpress_version' => ['test' => 'wordpress_version'],
        ]];
        $leak = static function () {
            ob_start();
            throw new \RuntimeException('interrupted');
        };
        add_filter('site_status_tests', $tests);
        add_filter('pre_site_transient_update_core', $leak);
        $level = ob_get_level();
        try {
            $items = (new SiteHealthItems)->run();
            $this->assertCount(1, $items);
            $this->assertSame(Finding::UNKNOWN, $items[0]->status);
            $this->assertSame($level, ob_get_level());
        } finally {
            while (ob_get_level() > $level) {
                ob_end_clean();
            }
            remove_filter('site_status_tests', $tests);
            remove_filter('pre_site_transient_update_core', $leak);
        }
    }
}
