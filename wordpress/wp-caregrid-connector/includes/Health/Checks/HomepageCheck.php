<?php

namespace WPCareGrid\Connector\Health\Checks;

use WPCareGrid\Connector\Health\Check;
use WPCareGrid\Connector\Health\Finding;

/** The home page answers without a server error (loopback request). */
final class HomepageCheck implements Check
{
    public function run(): Finding
    {
        // Probe only the configured site URL. Do not follow a site-controlled
        // redirect to an unrelated/internal destination or buffer an arbitrary body.
        $response = wp_remote_get(home_url('/'), ['timeout' => 10, 'redirection' => 0, 'limit_response_size' => 1048576, 'sslverify' => apply_filters('https_local_ssl_verify', false)]);

        if (is_wp_error($response)) {
            // Many hosts block loopback requests; that is not a site failure.
            return new Finding('homepage', Finding::UNKNOWN, 'Home page', 'Loopback request not possible: '.$response->get_error_code(), true);
        }

        $code = (int) wp_remote_retrieve_response_code($response);
        // Some PHP SAPIs leave the status at 200 when a fatal happens after
        // WordPress starts the response. Treat PHP's rendered fatal page as a
        // critical failure even when the status line is misleading. PHP's own error markup also names the file and line
        // ("... in <b>file</b> on line <b>N</b>"); a page that only quotes "<b>Fatal error</b>:" in its text is not an error.
        $body = substr((string) wp_remote_retrieve_body($response), 0, 8192);
        if (preg_match('/<b>\s*(?:fatal|parse) error\s*<\/b>\s*:[^\n]{0,1000}?\bon line\s*<b>\s*\d+\s*<\/b>/i', $body) === 1) {
            return new Finding('homepage', Finding::FAIL, 'Home page', 'PHP runtime error', true);
        }

        return $code >= 500
            ? new Finding('homepage', Finding::FAIL, 'Home page', "HTTP {$code}", true)
            : new Finding('homepage', Finding::PASS, 'Home page', "HTTP {$code}", true);
    }
}
