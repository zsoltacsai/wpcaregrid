<?php

namespace WPCareGrid\Connector\Tests\Integration;

use WPCareGrid\Connector\Core\Lock;
use WPCareGrid\Connector\Core\Scheduler;
use WPCareGrid\Connector\Core\Settings;
use WPCareGrid\Connector\Jobs\JobStore;
use WPCareGrid\Connector\Tests\Support\TestCase;
use WPCareGrid\Connector\Updates\ConnectorUpdater;

final class ConnectorUpdaterTest extends TestCase
{
    private ConnectorUpdater $updater;

    private array $release;

    private string $file;

    protected function setUp(): void
    {
        parent::setUp();
        $pair = sodium_crypto_sign_keypair();
        $key = base64_encode(sodium_crypto_sign_publickey($pair));
        $this->updater = new class($this->plugin()->api(), $key) extends ConnectorUpdater
        {
            public function __construct($api, private string $key)
            {
                parent::__construct($api);
            }

            protected function keys(): array
            {
                return [$this->key];
            }
        };
        $this->file = wp_tempnam('connector-test');
        file_put_contents($this->file, 'signed-test-package');
        $version = '99.0.0';
        $hash = hash_file('sha256', $this->file);
        $this->release = ['version' => $version, 'sha256' => $hash,
            'signature' => base64_encode(sodium_crypto_sign_detached("wpcaregrid-connector\n{$version}\n{$hash}", sodium_crypto_sign_secretkey($pair))),
            'download_url' => 'https://app.caregrid.test/api/v1/connector/release/site/connector',
            'requires_wp' => '6.4', 'requires_php' => '8.1', 'auto_update_eligible' => true];
        Settings::update(['status' => Settings::CONNECTED, 'website_uuid' => self::WEBSITE]);
        $this->plugin()->credentials()->set(self::CREDENTIAL);
    }

    protected function tearDown(): void
    {
        @unlink($this->file);
        Lock::release();
        parent::tearDown();
    }

    public function test_pinned_signature_and_sha256_before_install(): void
    {
        $this->assertTrue($this->updater->verify_file($this->file, $this->release));
        $bad = $this->release;
        $bad['signature'] = base64_encode(str_repeat('x', 64));
        $this->assertFalse($this->updater->verify_file($this->file, $bad));
        file_put_contents($this->file, 'tampered');
        $this->assertFalse($this->updater->verify_file($this->file, $this->release));
    }

    public function test_opt_out_job_lease_backup_and_maintenance_skip(): void
    {
        Settings::update(['automatic_updates' => false]);
        $this->assertSame('OPTED_OUT', $this->updater->blocked());
        Settings::update(['automatic_updates' => true]);
        $this->assertTrue(Lock::acquire());
        $this->assertSame('BUSY', $this->updater->blocked());
        Lock::release();
        (new JobStore)->begin(wp_generate_uuid4(), 'BACKUP_FULL');
        $this->assertSame('BUSY', $this->updater->blocked());
        delete_option('wp_caregrid_jobs');
        update_option('wp_caregrid_backup_runs', ['uploading' => []]);
        $this->assertSame('BUSY', $this->updater->blocked());
        delete_option('wp_caregrid_backup_runs');
        file_put_contents(ABSPATH.'.maintenance', 'test');
        try {
            $this->assertSame('BUSY', $this->updater->blocked());
        } finally {
            unlink(ABSPATH.'.maintenance');
        }
    }

    public function test_non_direct_filesystem_refuses_automatic_update(): void
    {
        $filter = static fn () => 'ftpext';
        add_filter('filesystem_method', $filter);
        try {
            $this->assertSame('FILESYSTEM_NOT_DIRECT', $this->updater->blocked());
            $this->assertFalse($this->updater->automatic(true, (object) ['plugin' => ConnectorUpdater::PLUGIN]));
        } finally {
            remove_filter('filesystem_method', $filter);
        }
    }

    public function test_standard_channel_refuses_downgrade_and_unknown_rollout(): void
    {
        $this->http->on('GET release', ['status' => 200, 'body' => ['release' => $this->release]]);
        $this->assertSame('99.0.0', $this->updater->check(false, [], ConnectorUpdater::PLUGIN, [])['version']);
        $release = $this->release;
        $release['auto_update_eligible'] = 'future';
        $this->http->on('GET release', ['status' => 200, 'body' => ['release' => $release]]);
        $this->assertFalse($this->updater->check(false, [], ConnectorUpdater::PLUGIN, []));
        $release = $this->release;
        $release['version'] = '0.1.0';
        $this->assertFalse($this->updater->verify_file($this->file, $release));
        $this->http->on('GET release', ['status' => 200, 'body' => ['release' => $release]]);
        $this->assertFalse($this->updater->check(false, [], ConnectorUpdater::PLUGIN, []));
        $this->assertInstanceOf(\WP_Error::class, $this->updater->pre_install(true, ['plugin' => ConnectorUpdater::PLUGIN]));
    }

    public function test_signed_download_installs_through_wordpress_core_upgrader(): void
    {
        require_once ABSPATH.'wp-admin/includes/class-wp-upgrader.php';
        $directory = WP_PLUGIN_DIR.'/wp-caregrid-connector';
        $original = file_get_contents($directory.'/wp-caregrid-connector.php');
        $releaseJson = file_get_contents($directory.'/release.json');
        $zip = new \ZipArchive;
        $path = $this->file.'.zip';
        $zip->open($path, \ZipArchive::CREATE | \ZipArchive::OVERWRITE);
        $files = new \RecursiveIteratorIterator(new \RecursiveDirectoryIterator($directory, \FilesystemIterator::SKIP_DOTS));
        foreach ($files as $file) {
            $relative = substr($file->getPathname(), strlen($directory) + 1);
            $contents = file_get_contents($file->getPathname());
            if ($relative === 'wp-caregrid-connector.php' || $relative === 'release.json') {
                $contents = str_replace(WP_CAREGRID_VERSION, '99.0.0', $contents);
            }
            $zip->addFromString('wp-caregrid-connector/'.$relative, $contents);
        }
        $zip->close();
        $pair = sodium_crypto_sign_keypair();
        $key = base64_encode(sodium_crypto_sign_publickey($pair));
        $updater = new class($this->plugin()->api(), $key) extends ConnectorUpdater
        {
            public function __construct($api, private string $key)
            {
                parent::__construct($api);
            }

            protected function keys(): array
            {
                return [$this->key];
            }
        };
        $release = $this->release;
        $release['sha256'] = hash_file('sha256', $path);
        $release['signature'] = base64_encode(sodium_crypto_sign_detached("wpcaregrid-connector\n99.0.0\n{$release['sha256']}", sodium_crypto_sign_secretkey($pair)));
        $this->http->on('GET release', ['status' => 200, 'body' => ['release' => $release]]);
        $this->http->on('POST heartbeat', ['status' => 200, 'body' => ['ok' => true]]);
        $this->http->on('GET release/site/connector', static function ($request) use ($path) {
            copy($path, $request['args']['filename']);

            return ['status' => 200, 'raw' => ''];
        });
        // Temporarily replace only the boot-registered integrity hooks with a test-key verifier.
        global $wp_filter;
        $savedDownload = clone $wp_filter['upgrader_pre_download'];
        $savedInstall = clone $wp_filter['upgrader_pre_install'];
        remove_all_filters('upgrader_pre_download');
        remove_all_filters('upgrader_pre_install');
        add_filter('upgrader_pre_download', [$updater, 'download'], 10, 4);
        add_filter('upgrader_pre_install', [$updater, 'pre_install'], 10, 2);
        add_action('upgrader_process_complete', [$updater, 'complete'], 10, 2);
        remove_action('upgrader_process_complete', 'wp_version_check');
        try {
            $core = new \Plugin_Upgrader(new \Automatic_Upgrader_Skin);
            $result = $core->run(['package' => $release['download_url'], 'destination' => WP_PLUGIN_DIR,
                'clear_destination' => true, 'clear_working' => true, 'hook_extra' => ['plugin' => ConnectorUpdater::PLUGIN]]);
            $this->assertFalse(is_wp_error($result));
            $this->assertNotFalse($result);
            $this->assertStringContainsString('99.0.0', file_get_contents($directory.'/release.json'));
            $requests = $this->http->api_requests('GET release/site/connector');
            $this->assertArrayNotHasKey('Authorization', $requests[0]['headers']);
            $this->assertSame(0, $requests[0]['args']['redirection']);
        } finally {
            $updater->release_lock();
            $wp_filter['upgrader_pre_download'] = $savedDownload;
            $wp_filter['upgrader_pre_install'] = $savedInstall;
            remove_action('upgrader_process_complete', [$updater, 'complete'], 10);
            add_action('upgrader_process_complete', 'wp_version_check', 10, 0);
            file_put_contents($directory.'/wp-caregrid-connector.php', $original);
            file_put_contents($directory.'/release.json', $releaseJson);
            @unlink($path);
            wp_clean_plugins_cache(false);
        }
    }

    public function test_next_request_confirms_version_and_schedules_handshake(): void
    {
        Settings::update(['connector_update' => ['result' => 'STARTED', 'attempt_id' => wp_generate_uuid4(), 'target_version' => WP_CAREGRID_VERSION]]);
        $this->updater->reconcile();
        $this->assertSame('INSTALLED', Settings::get('connector_update')['result']);
        $this->assertNotFalse(wp_next_scheduled(Scheduler::HEARTBEAT));
    }
}
