<?php

namespace WPCareGrid\Connector\Updates;

use WPCareGrid\Connector\Jobs\Handlers\UpdateCoreHandler;

/**
 * Durable "where was the update when the process died" marker for UPDATE_* jobs.
 *
 * One marker at a time (jobs run serially under the poll lock): before_upgrade →
 * upgrading (with the previous version) → verifying. If the process dies, the next
 * poll reports JOB_INTERRUPTED with these details so the server and operator can see
 * how far the update got. Nothing here re-runs an update or removes a file.
 */
final class UpdateStage
{
    private const OPTION = 'wp_caregrid_update_stage';

    public const STAGES = ['before_upgrade', 'upgrading', 'verifying'];

    public static function is_update_type(string $type): bool
    {
        return in_array($type, ['UPDATE_PLUGIN', 'UPDATE_THEME', 'UPDATE_CORE'], true);
    }

    public static function begin(string $job_uuid): void
    {
        update_option(self::OPTION, ['job' => $job_uuid, 'stage' => 'before_upgrade'], false);
    }

    /** @param array<string, string> $extra Only plain version strings. */
    public static function mark(string $stage, array $extra = []): void
    {
        $marker = get_option(self::OPTION, null);
        if (! is_array($marker) || ! in_array($stage, self::STAGES, true)) {
            return;
        }
        $marker['stage'] = $stage;
        if (isset($extra['previous_version'])) {
            $marker['previous_version'] = self::version($extra['previous_version']);
        }
        update_option(self::OPTION, $marker, false);
    }

    /** Clear the marker only when it belongs to this job (the interrupted result is stored by then). */
    public static function clear_for(string $job_uuid): void
    {
        $marker = get_option(self::OPTION, null);
        if (is_array($marker) && ($marker['job'] ?? null) === $job_uuid) {
            self::clear();
        }
    }

    public static function clear(): void
    {
        delete_option(self::OPTION);
    }

    /**
     * Details for a JOB_INTERRUPTED update result. Read-only: reports the stage, the previous
     * version, the version readable on disk now and whether a root .maintenance file exists.
     *
     * @return array<string, mixed>
     */
    public static function interrupted_details(string $job_uuid, string $type, array $payload): array
    {
        $marker = get_option(self::OPTION, null);
        $own = is_array($marker) && ($marker['job'] ?? null) === $job_uuid;

        $details = [
            'stage' => $own && in_array($marker['stage'] ?? null, self::STAGES, true) ? $marker['stage'] : 'unknown',
            'previous_version' => $own ? self::version($marker['previous_version'] ?? null) : null,
            'target_version' => self::version($payload['target_version'] ?? null),
            'version_on_disk' => self::version_on_disk($type, $payload),
            'maintenance_file_present' => @file_exists(ABSPATH.'.maintenance'),
        ];

        // The marker stays until the caller has stored the interrupted result (clear_for()).
        return $details;
    }

    private static function version_on_disk(string $type, array $payload): ?string
    {
        try {
            if ($type === 'UPDATE_PLUGIN' && is_string($payload['plugin'] ?? null)) {
                if (! function_exists('get_plugin_data')) {
                    require_once ABSPATH.'wp-admin/includes/plugin.php';
                }
                $file = WP_PLUGIN_DIR.'/'.$payload['plugin'];

                return is_file($file) ? self::version(get_plugin_data($file, false, false)['Version'] ?? null) : null;
            }
            if ($type === 'UPDATE_THEME' && is_string($payload['stylesheet'] ?? null)) {
                $theme = wp_get_theme($payload['stylesheet']);

                return $theme->exists() ? self::version($theme->get('Version')) : null;
            }
            if ($type === 'UPDATE_CORE') {
                return self::version(UpdateCoreHandler::version_on_disk());
            }
        } catch (\Throwable) {
            return null;
        }

        return null;
    }

    private static function version(mixed $value): ?string
    {
        return is_string($value) && preg_match('/^[0-9A-Za-z.+_-]{1,64}$/', $value) === 1 ? $value : null;
    }
}
