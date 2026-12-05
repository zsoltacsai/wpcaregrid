<?php

namespace WPCareGrid\Connector\Health\Checks;

use WPCareGrid\Connector\Health\Finding;

/** Fixed core tests only; never invoke a callback supplied by a report or filter. */
final class SiteHealthItems
{
    public const BUDGET_SECONDS = 5;

    public const MAX_ITEMS = 25;

    // update_temp_backup_writable is deliberately excluded: core may open a remote (FTP/SSH)
    // filesystem connection and an output buffer for it, which this runner cannot bound or unwind.
    private const TESTS = [
        'wordpress_version', 'plugin_version', 'theme_version', 'php_version',
        'php_extensions', 'php_default_timezone', 'php_sessions', 'sql_server',
        'ssl_support', 'scheduled_events', 'http_requests', 'rest_availability',
        'debug_enabled', 'file_uploads', 'plugin_theme_auto_updates',
        'available_updates_disk_space',
        'autoloaded_options', 'insecure_registration', 'search_engine_visibility',
        'opcode_cache', 'persistent_object_cache',
    ];

    /** @return Finding[] */
    public function run(): array
    {
        $deadline = hrtime(true) + self::BUDGET_SECONDS * 1_000_000_000;
        $findings = [];
        // Bound each core HTTP call to the remaining budget; no redirects or large bodies.
        $bound_http = static function (array $args) use ($deadline): array {
            $remaining = ($deadline - hrtime(true)) / 1_000_000_000;
            if ($remaining <= 0) {
                throw new \RuntimeException('Site Health time budget exhausted.');
            }
            $args['timeout'] = min(1.0, $remaining);
            $args['redirection'] = 0;
            $args['limit_response_size'] = 1048576;

            return $args;
        };
        global $wpdb;
        $previous_suppress_errors = $wpdb->suppress_errors(true);
        add_filter('http_request_args', $bound_http, PHP_INT_MAX);
        try {
            // Match core's cron bootstrap: direct tests use admin-only APIs.
            require_once ABSPATH.'wp-admin/includes/admin.php';
            require_once ABSPATH.'wp-admin/includes/class-wp-site-health.php';
            $health = \WP_Site_Health::get_instance();
            $tests = $health->get_tests();
            $direct = $tests['direct'] ?? [];
            // Core registers page_cache as async, but exposes a direct PHP method.
            // Explicitly opt in only to this one async test, respecting skip_cron.
            if (isset($tests['async']['page_cache']) && empty($tests['async']['page_cache']['skip_cron'])) {
                $direct['page_cache'] ??= ['test' => 'page_cache'];
            }
            foreach (array_merge(['page_cache'], self::TESTS) as $key) {
                if (hrtime(true) >= $deadline || count($findings) >= self::MAX_ITEMS) {
                    break;
                }
                $test = $direct[$key] ?? null;
                $method_key = $key === 'debug_enabled' ? 'is_in_debug_mode' : $key;
                if (! is_array($test) || ! empty($test['skip_cron']) || ($test['test'] ?? null) !== $method_key
                    || ! method_exists($health, 'get_test_'.$method_key)) {
                    continue;
                }
                $ob_level = ob_get_level();
                set_error_handler(static function (): never {
                    throw new \RuntimeException('Site Health test could not complete.');
                }, E_WARNING | E_NOTICE | E_USER_WARNING | E_USER_NOTICE);
                try {
                    $result = $health->{'get_test_'.$method_key}();
                    if (hrtime(true) >= $deadline) {
                        $findings[] = self::unavailable($key);
                        break;
                    }
                    $findings[] = self::finding($key, $result);
                } catch (\Throwable) {
                    $findings[] = self::unavailable($key);
                } finally {
                    restore_error_handler();
                    // Unwind only buffers a core test opened and failed to close.
                    // Stop at the first buffer that cannot be removed instead of looping forever.
                    while (ob_get_level() > $ob_level) {
                        $status = ob_get_status();
                        // Never call ob_end_clean() on a non-removable buffer: it raises a notice
                        // that a site's own error handler could turn into an exception.
                        if (! is_array($status) || ! (((int) ($status['flags'] ?? 0)) & PHP_OUTPUT_HANDLER_REMOVABLE)) {
                            break;
                        }
                        $before = ob_get_level();
                        ob_end_clean();
                        if (ob_get_level() >= $before) {
                            break;
                        }
                    }
                }
            }
        } catch (\Throwable) {
            $findings[] = self::unavailable('unavailable');
        } finally {
            remove_filter('http_request_args', $bound_http, PHP_INT_MAX);
            $wpdb->suppress_errors($previous_suppress_errors);
        }

        return array_slice($findings, 0, self::MAX_ITEMS);
    }

    /** Only the category and status cross the boundary; never description/actions. */
    public static function finding(string $key, mixed $result): Finding
    {
        if (! in_array($key, array_merge(self::TESTS, ['page_cache']), true)
            || ! is_array($result) || ! is_string($result['label'] ?? null)
            || ! in_array($result['status'] ?? null, ['good', 'recommended', 'critical'], true)) {
            return self::unavailable('unavailable');
        }
        $category = match ($result['badge']['label'] ?? null) {
            __('Security') => 'Security',
            __('Performance') => 'Performance',
            default => 'Other',
        };
        $critical = $category === 'Security' && $result['status'] === 'critical';
        $status = $result['status'] === 'good' ? Finding::PASS : ($critical ? Finding::FAIL : Finding::WARNING);
        $label = html_entity_decode(wp_strip_all_tags($result['label']), ENT_QUOTES | ENT_HTML5, 'UTF-8');
        $label = mb_substr(sanitize_text_field($label), 0, 191);

        return new Finding('site_health.'.$key, $status, $label, $category.': '.$result['status'], $critical);
    }

    private static function unavailable(string $key): Finding
    {
        return new Finding('site_health.'.$key, Finding::UNKNOWN, 'WordPress Site Health', 'Other: unknown');
    }
}
