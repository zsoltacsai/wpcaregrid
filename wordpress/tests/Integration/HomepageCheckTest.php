<?php

namespace WPCareGrid\Connector\Tests\Integration;

use WPCareGrid\Connector\Health\Checks\HomepageCheck;
use WPCareGrid\Connector\Health\Finding;
use WPCareGrid\Connector\Tests\Support\TestCase;

final class HomepageCheckTest extends TestCase
{
    public function test_a_php_fatal_body_is_critical_even_when_the_server_returns_http_200(): void
    {
        $filter = static function ($pre, array $args, string $url) {
            if ($url !== home_url('/')) {
                return $pre;
            }

            return [
                'headers' => [],
                'body' => '<br />'."\n".'<b>Fatal error</b>:  Uncaught RuntimeException: boom in <b>/var/www/fixture.php</b> on line <b>6</b><br />',
                'response' => ['code' => 200, 'message' => 'OK'],
                'cookies' => [],
                'filename' => null,
            ];
        };
        add_filter('pre_http_request', $filter, 99, 3);

        try {
            $finding = (new HomepageCheck)->run();
        } finally {
            remove_filter('pre_http_request', $filter, 99);
        }

        $this->assertSame(Finding::FAIL, $finding->status);
        $this->assertTrue($finding->critical);
        $this->assertSame('PHP runtime error', $finding->message);
    }

    public function test_a_page_that_only_quotes_a_fatal_error_is_not_marked_critical(): void
    {
        $filter = static function ($pre, array $args, string $url) {
            if ($url !== home_url('/')) {
                return $pre;
            }

            return [
                'headers' => [],
                'body' => '<!doctype html><html><body><p>The message looks like <b>Fatal error</b>: something broke.</p></body></html>',
                'response' => ['code' => 200, 'message' => 'OK'],
                'cookies' => [],
                'filename' => null,
            ];
        };
        add_filter('pre_http_request', $filter, 99, 3);

        try {
            $finding = (new HomepageCheck)->run();
        } finally {
            remove_filter('pre_http_request', $filter, 99);
        }

        $this->assertNotSame('PHP runtime error', $finding->message);
        $this->assertSame(Finding::PASS, $finding->status);
    }
}
