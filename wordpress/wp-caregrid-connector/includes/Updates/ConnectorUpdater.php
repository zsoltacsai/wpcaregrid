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

    private ?string $downloadPath = null;

    private ?string $downloadDirectory = null;

    public function __construct(private readonly Client $api) {}

    public function register(): void
    {
        add_filter('update_plugins_wpcaregrid.com', [$this, 'check'], 10, 4);
        add_filter('auto_update_plugin', [$this, 'automatic'], 10, 2);
        add_filter('upgrader_pre_download', [$this, 'download'], 10, 4);
        add_filter('upgrader_pre_install', [$this, 'pre_install'], 10, 2);
        add_action('upgrader_process_complete', [$this, 'complete'], 10, 2);
        add_action('shutdown', [$this, 'release_lock']);
        $this->reconcile();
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
            || ! PackageInspection::valid_size($release['size_bytes'] ?? null)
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
        if (! function_exists('sodium_crypto_sign_verify_detached') || ! PackageInspection::valid_size($release['size_bytes'] ?? null)) {
            return false;
        }
        $signature = base64_decode($release['signature'], true);
        if (! is_string($signature) || strlen($signature) !== 64) {
            return false;
        }
        foreach ($this->keys() as $encoded) {
            $key = is_string($encoded) ? base64_decode($encoded, true) : false;
            if (is_string($key) && strlen($key) === 32
                && sodium_crypto_sign_verify_detached($signature, "wpcaregrid-connector\n{$release['version']}\n{$release['sha256']}\n{$release['size_bytes']}", $key)) {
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

    /**
     * WordPress passes bool|null (null: "nothing hooked"), so neither argument
     * is typed. An explicit false from an earlier filter is a per-item veto
     * (site policy or another plugin) and is never overridden.
     */
    public function automatic($update, $item)
    {
        if (! is_object($item) || ($item->plugin ?? '') !== self::PLUGIN) {
            return $update;
        }
        if ($update === false) {
            return false;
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
        if (! function_exists('sodium_crypto_sign_verify_detached') || ! class_exists('ZipArchive') || $this->keys() === []) {
            return 'UNAVAILABLE';
        }
        if ((! $coreMaintenance && file_exists(ABSPATH.'.maintenance')) || file_exists(TempDir::path().'/maintenance.json') || $this->backup_run_active() || (new JobStore)->protected_restore_uuids() !== []) {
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

    /**
     * True only for the marker WordPress core's own background updater writes
     * (`<?php $upgrading = <time>; ?>`, created in cron before the download and
     * younger than core's ten-minute staleness window). Anything else (a manual
     * or foreign marker, or the far-future restore gate from Backups\Maintenance)
     * is not core's and keeps deferring the update; restore state is also checked
     * separately through the restore marker and job store.
     */
    private function own_core_marker(): bool
    {
        if (! wp_doing_cron()) {
            return false;
        }
        $file = ABSPATH.'.maintenance';
        if (! is_file($file) || is_link($file) || filesize($file) > 64) {
            return false;
        }
        $content = (string) @file_get_contents($file);
        if (! preg_match('/\A<\?php \$upgrading = (\d{10}); \?>\z/', $content, $m)) {
            return false;
        }
        $age = time() - (int) $m[1];

        return $age >= -60 && $age <= 600;
    }

    /**
     * A backup run's local record blocks updates while it may still be active.
     * Active work holds and refreshes the poll lease (Lock::TTL) and keeps its
     * job RUNNING, both checked separately in blocked(). A record older than
     * the lease TTL therefore belongs to a run that died without cleanup (hard
     * timeout, OOM, SIGKILL) and no longer defers updates forever. Unknown or
     * malformed state still blocks; the record itself is not changed here.
     */
    private function backup_run_active(): bool
    {
        $runs = get_option('wp_caregrid_backup_runs', []);
        if ($runs === []) {
            return false;
        }
        if (! is_array($runs)) {
            return true;
        }
        $staleBefore = time() - Lock::TTL;
        foreach ($runs as $run) {
            $createdAt = is_array($run) && is_string($run['created_at'] ?? null) ? strtotime($run['created_at']) : false;
            if (! is_int($createdAt) || $createdAt > $staleBefore) {
                return true;
            }
        }

        return false;
    }

    public function download($reply, string $package, $upgrader, array $extra)
    {
        if (($extra['plugin'] ?? '') !== self::PLUGIN) {
            return $reply;
        }
        if ($reply !== false) {
            return $this->failure('INTEGRITY_FAILED');
        }
        // WordPress's background updater switches maintenance mode on *before* it
        // downloads the package, so its own fresh marker must not block this download.
        $reason = $this->blocked($this->own_core_marker());
        if ($reason !== null) {
            return $this->failure($reason);
        }
        // Refresh the five-minute URL, kill switch and rollout immediately before download.
        $this->release = $this->fetch();
        if ($this->release === null) {
            return $this->failure('UNAVAILABLE');
        }
        if (! Lock::acquire()) {
            return $this->failure('BUSY');
        }
        $this->locked = true;
        $this->report('STARTED', $this->release['version']);
        Plugin::instance()->heartbeat()->send();
        require_once ABSPATH.'wp-admin/includes/file.php';
        try {
            // Under the poll lease no other update can be running: reclaim
            // directories left by a killed earlier attempt first.
            TempDir::cleanup_stale_updates();
            $directory = TempDir::ensure().'/update-'.bin2hex(random_bytes(16));
            if (! @mkdir($directory, 0700)) {
                return $this->failure('FAILED');
            }
            $this->downloadDirectory = $directory;
            $file = $directory.'/package.zip';
            $handle = @fopen($file, 'x+b');
            if (! is_resource($handle)) {
                return $this->failure('FAILED');
            }
            $this->downloadPath = $file;
            fclose($handle);
            if (! chmod($file, 0600)) {
                return $this->failure('FAILED');
            }
            // Fixed destination only: never download_url(), response filename or
            // Content-Disposition. The HTTP stream may write only this owned path.
            $response = wp_safe_remote_get($this->release['download_url'], [
                'timeout' => 300, 'redirection' => 0, 'sslverify' => true,
                'stream' => true, 'filename' => $file, 'decompress' => false,
                'limit_response_size' => $this->release['size_bytes'] + 1,
                'headers' => ['Accept' => 'application/zip', 'Accept-Encoding' => 'identity'],
            ]);
            if (is_wp_error($response) || wp_remote_retrieve_response_code($response) !== 200) {
                return $this->failure('FAILED');
            }
            $length = wp_remote_retrieve_header($response, 'content-length');
            if ($length !== '' && (! is_scalar($length) || ! ctype_digit((string) $length)
                || (int) $length !== $this->release['size_bytes'])) {
                return $this->failure('INTEGRITY_FAILED');
            }
            // Seal and inspect the final file in place, then hand that exact path
            // to core. Other local users cannot replace files in this 0700 directory.
            if (! chmod($file, 0400) || ! $this->verify_file($file, $this->release)) {
                return $this->failure('INTEGRITY_FAILED');
            }
        } catch (\Throwable) {
            return $this->failure('FAILED');
        }

        $this->verified = true;

        return $file;
    }

    public function verify_file(string $file, array $release): bool
    {
        clearstatcache(true, $file);
        if (! PackageInspection::valid_size($release['size_bytes'] ?? null) || ! is_file($file) || is_link($file)
            || filesize($file) !== $release['size_bytes']
            || ! is_string($release['sha256'] ?? null) || ! is_string($release['signature'] ?? null)
            || ! is_string($release['version'] ?? null) || ! version_compare($release['version'], WP_CAREGRID_VERSION, '>')) {
            return false;
        }

        return hash_equals($release['sha256'], (string) hash_file('sha256', $file))
            && $this->trusted_signature($release) && PackageInspection::archive($file);
    }

    public function pre_install($response, array $extra)
    {
        if (($extra['plugin'] ?? '') !== self::PLUGIN) {
            return $response;
        }
        // Without our own verified download this package was not checked.
        if (! $this->locked || $this->release === null || ! $this->verified) {
            return $this->failure('INTEGRITY_FAILED');
        }
        if (! Lock::refresh()) {
            return $this->failure('BUSY');
        }
        $reason = $this->blocked(true);
        if ($reason !== null) {
            return $this->failure($reason);
        }

        return $response;
    }

    public function complete($upgrader, $extra = []): void
    {
        if (! $this->locked || ! is_array($extra)) {
            return;
        }
        // Only the Connector's own upgrade releases its lease: a single upgrade
        // names it in 'plugin', a bulk upgrade lists it in 'plugins'. Other
        // upgrader events in the same request (themes, translations, other
        // plugins, custom upgraders) are ignored.
        $single = ($extra['plugin'] ?? null) === self::PLUGIN;
        if (! $single && ! in_array(self::PLUGIN, is_array($extra['plugins'] ?? null) ? $extra['plugins'] : [], true)) {
            return;
        }
        // This request still runs the old PHP code. The next plugin load confirms the new version.
        // A bulk upgrader's result is the last plugin's, so only a single upgrade's
        // failure is reported here; reconcile() settles the bulk case on the next load.
        if ($single && is_object($upgrader) && (is_wp_error($upgrader->result ?? null) || ! ($upgrader->result ?? false))) {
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
        // Core normally deletes the verified ZIP after unpacking. Also clean it
        // and its owned directory on HTTP/integrity errors, exceptions and shutdown.
        if ($this->downloadPath !== null) {
            @unlink($this->downloadPath);
            $this->downloadPath = null;
        }
        if ($this->downloadDirectory !== null) {
            @rmdir($this->downloadDirectory);
            $this->downloadDirectory = null;
        }
        if ($this->locked) {
            $this->verified = false;
            Lock::release();
            $this->locked = false;
        }
    }
}
