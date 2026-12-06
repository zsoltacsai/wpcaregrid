<?php

namespace WPCareGrid\Connector\Updates;

use WPCareGrid\Connector\Api\Client;
use WPCareGrid\Connector\Backups\TempDir;
use WPCareGrid\Connector\Core\Lock;
use WPCareGrid\Connector\Core\Plugin;
use WPCareGrid\Connector\Core\Scheduler;
use WPCareGrid\Connector\Core\Settings;
use WPCareGrid\Connector\Jobs\JobStore;

/** Standard WP updater only: no remote job or inbound execution endpoint. */
class ConnectorUpdater
{
    public const PLUGIN = 'wp-caregrid-connector/wp-caregrid-connector.php';

    private ?array $release = null;

    private bool $verified = false;

    private bool $locked = false;

    public function __construct(private readonly Client $api) {}

    public function register(): void
    {
        add_filter('update_plugins_wpcaregrid.com', [$this, 'check'], 10, 4);
        add_filter('auto_update_plugin', [$this, 'automatic'], 10, 2);
        add_filter('upgrader_pre_download', [$this, 'download'], 10, 4);
        add_filter('upgrader_pre_install', [$this, 'pre_install'], 10, 2);
        add_action('upgrader_process_complete', [$this, 'complete'], 10, 2);
        add_action('shutdown', [$this, 'release_lock']);
        add_action('init', [$this, 'reconcile']);
    }

    public function check($update, array $plugin_data, string $plugin_file, $locales)
    {
        if ($plugin_file !== self::PLUGIN) {
            return $update;
        }
        $release = $this->fetch();

        return $release ? ['slug' => 'wp-caregrid-connector', 'version' => $release['version'],
            'url' => 'https://wpcaregrid.com/connector', 'package' => $release['download_url'],
            'requires' => $release['requires_wp'], 'requires_php' => $release['requires_php'],
            'autoupdate' => true] : false;
    }

    private function fetch(): ?array
    {
        if (! Settings::is_connected()) {
            return null;
        }
        $response = $this->api->get('release');
        $release = $response->ok() ? ($response->data['release'] ?? null) : null;
        if (! is_array($release) || ($release['auto_update_eligible'] ?? null) !== true
            || ! is_string($release['version'] ?? null) || ! preg_match('/^\d+\.\d+\.\d+$/D', $release['version'])
            || ! version_compare($release['version'], WP_CAREGRID_VERSION, '>')
            || ! is_string($release['sha256'] ?? null) || ! preg_match('/^[a-f0-9]{64}$/D', $release['sha256'])
            || ! is_string($release['signature'] ?? null) || ! $this->trusted_signature($release)
            || ! is_string($release['download_url'] ?? null) || ! $this->allowed_download($release['download_url'])
            || ! is_string($release['requires_php'] ?? null) || ! is_string($release['requires_wp'] ?? null)
            || version_compare(PHP_VERSION, $release['requires_php'], '<')
            || version_compare(get_bloginfo('version'), $release['requires_wp'], '<')) {
            return null;
        }

        return $release;
    }

    protected function keys(): array
    {
        $data = json_decode((string) @file_get_contents(WP_CAREGRID_DIR.'/update-keys.json'), true);

        return is_array($data['keys'] ?? null) ? $data['keys'] : [];
    }

    private function trusted_signature(array $release): bool
    {
        if (! function_exists('sodium_crypto_sign_verify_detached')) {
            return false;
        }
        $signature = base64_decode($release['signature'], true);
        if (! is_string($signature) || strlen($signature) !== 64) {
            return false;
        }
        foreach ($this->keys() as $encoded) {
            $key = is_string($encoded) ? base64_decode($encoded, true) : false;
            if (is_string($key) && strlen($key) === 32
                && sodium_crypto_sign_verify_detached($signature, "wpcaregrid-connector\n{$release['version']}\n{$release['sha256']}", $key)) {
                return true;
            }
        }

        return false;
    }

    private function allowed_download(string $url): bool
    {
        $parts = wp_parse_url($url);
        $api = wp_parse_url(WP_CAREGRID_API_URL);

        return is_array($parts) && ($parts['scheme'] ?? '') === 'https'
            && ($parts['host'] ?? '') === ($api['host'] ?? null)
            && ($parts['port'] ?? 443) === ($api['port'] ?? 443)
            && ! isset($parts['user']) && ! isset($parts['pass']) && ! isset($parts['fragment'])
            && str_starts_with($parts['path'] ?? '', rtrim($api['path'] ?? '', '/').'/release/');
    }

    public function automatic(bool $update, object $item): bool
    {
        if (($item->plugin ?? '') !== self::PLUGIN) {
            return $update;
        }
        $reason = $this->blocked();
        if ($reason !== null) {
            $this->report($reason);

            return false;
        }

        return $this->fetch() !== null;
    }

    /** Local conservative checks; unknown active state blocks rather than guesses. */
    public function blocked(bool $coreMaintenance = false): ?string
    {
        if (Settings::get('automatic_updates') !== true) {
            return 'OPTED_OUT';
        }
        require_once ABSPATH.'wp-admin/includes/file.php';
        if (get_filesystem_method() !== 'direct') {
            return 'FILESYSTEM_NOT_DIRECT';
        }
        if (! function_exists('sodium_crypto_sign_verify_detached') || $this->keys() === []) {
            return 'UNAVAILABLE';
        }
        if ((! $coreMaintenance && file_exists(ABSPATH.'.maintenance')) || file_exists(TempDir::path().'/maintenance.json') || get_option('wp_caregrid_backup_runs', []) !== [] || (new JobStore)->protected_restore_uuids() !== []) {
            return 'BUSY';
        }
        foreach ((new JobStore)->all() as $job) {
            if (($job['state'] ?? null) !== JobStore::COMPLETED) {
                return 'BUSY';
            }
        }
        $lease = Lock::inspect();
        if (! $this->locked && ($lease !== null || get_option(Lock::optionName(), false) !== false)) {
            return 'BUSY';
        }

        return null;
    }

    public function download($reply, string $package, $upgrader, array $extra)
    {
        if (($extra['plugin'] ?? '') !== self::PLUGIN) {
            return $reply;
        }
        if ($reply !== false) {
            return $this->failure('INTEGRITY_FAILED');
        }
        $reason = $this->blocked();
        if ($reason !== null) {
            return $this->failure($reason);
        }
        // Refresh the five-minute URL, kill switch and rollout immediately before download.
        $this->release = $this->fetch();
        if ($this->release === null || ! Lock::acquire()) {
            return $this->failure('UNAVAILABLE');
        }
        $this->locked = true;
        $this->report('STARTED', $this->release['version']);
        Plugin::instance()->heartbeat()->send();
        require_once ABSPATH.'wp-admin/includes/file.php';
        // Core's download_url streams the file; redirects are disabled for the signed capability.
        $noRedirect = static function (array $args, string $url) {
            $args['redirection'] = 0;

            return $args;
        };
        add_filter('http_request_args', $noRedirect, 10, 2);
        try {
            $file = download_url($this->release['download_url'], 300);
        } finally {
            remove_filter('http_request_args', $noRedirect, 10);
        }
        if (is_wp_error($file)) {
            return $this->failure('FAILED');
        }
        if (! $this->verify_file($file, $this->release)) {
            wp_delete_file($file);

            return $this->failure('INTEGRITY_FAILED');
        }

        $this->verified = true;

        return $file;
    }

    public function verify_file(string $file, array $release): bool
    {
        return is_file($file) && is_string($release['sha256'] ?? null) && is_string($release['signature'] ?? null)
            && is_string($release['version'] ?? null) && version_compare($release['version'], WP_CAREGRID_VERSION, '>')
            && hash_equals($release['sha256'], (string) hash_file('sha256', $file)) && $this->trusted_signature($release);
    }

    public function pre_install($response, array $extra)
    {
        if (($extra['plugin'] ?? '') !== self::PLUGIN) {
            return $response;
        }
        if (! $this->locked || ! Lock::refresh() || $this->blocked(true) !== null
            || $this->release === null || ! $this->verified) {
            return $this->failure('INTEGRITY_FAILED');
        }

        return $response;
    }

    public function complete($upgrader, array $extra): void
    {
        if (! $this->locked) {
            return;
        }
        // This request still runs the old PHP code. The next init confirms the new version.
        if (is_wp_error($upgrader->result) || ! $upgrader->result) {
            $this->report('FAILED');
        }
        $this->release_lock();
        wp_schedule_single_event(time() + 30, Scheduler::HEARTBEAT);
    }

    public function reconcile(): void
    {
        $status = Settings::get('connector_update');
        if (is_array($status) && ($status['result'] ?? null) === 'STARTED') {
            if (($status['target_version'] ?? null) === WP_CAREGRID_VERSION) {
                $this->report('INSTALLED');
                wp_schedule_single_event(time() + 1, Scheduler::HEARTBEAT);
            } elseif (Lock::inspect() === null) {
                $this->report('FAILED');
            }
        }
    }

    public static function heartbeat_status(): array
    {
        $status = Settings::get('connector_update');
        if (! is_array($status) || empty($status['attempt_id'])) {
            $reason = (new self(Plugin::instance()->api()))->blocked();
            $status = ['result' => $reason, 'attempt_id' => null, 'target_version' => null];
        }

        return ['enabled' => Settings::get('automatic_updates') === true] + $status;
    }

    private function report(string $code, ?string $version = null): void
    {
        $previous = Settings::get('connector_update');
        Settings::update(['connector_update' => ['result' => $code,
            'attempt_id' => $code === 'STARTED' ? wp_generate_uuid4() : ($previous['attempt_id'] ?? null),
            'target_version' => $version ?? ($previous['target_version'] ?? null)]]);
    }

    private function failure(string $code): \WP_Error
    {
        $this->report($code);
        $this->release_lock();

        return new \WP_Error('caregrid_update_refused', 'WP CareGrid Connector update deferred ('.$code.').');
    }

    public function release_lock(): void
    {
        if ($this->locked) {
            $this->verified = false;
            Lock::release();
            $this->locked = false;
        }
    }
}
