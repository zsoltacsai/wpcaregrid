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
                'body' => '<br /><b>Fatal error</b>: Uncaught RuntimeException in fixture.php:6',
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
}
