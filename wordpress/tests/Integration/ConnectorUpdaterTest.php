<?php

namespace WPCareGrid\Connector\Tests\Integration;

use WPCareGrid\Connector\Backups\TempDir;
use WPCareGrid\Connector\Core\Lock;
use WPCareGrid\Connector\Core\Scheduler;
use WPCareGrid\Connector\Core\Settings;
use WPCareGrid\Connector\Jobs\JobStore;
use WPCareGrid\Connector\Tests\Support\TestCase;
use WPCareGrid\Connector\Updates\ConnectorUpdater;
use WPCareGrid\Connector\Updates\PackageInspection;

final class ConnectorUpdaterTest extends TestCase
{
    private ConnectorUpdater $updater;

    private array $release;

    private string $file;

    private string $secret;

    protected function setUp(): void
    {
        parent::setUp();
        $pair = sodium_crypto_sign_keypair();
        $key = base64_encode(sodium_crypto_sign_publickey($pair));
        $this->secret = sodium_crypto_sign_secretkey($pair);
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
        $this->write_zip(['wp-caregrid-connector/wp-caregrid-connector.php' => '<?php // test release',
            'wp-caregrid-connector/release.json' => '{"version":"99.0.0"}']);
        $version = '99.0.0';
        $hash = hash_file('sha256', $this->file);
        $size = filesize($this->file);
        $this->release = ['size_bytes' => $size, 'version' => $version, 'sha256' => $hash,
            'signature' => base64_encode(sodium_crypto_sign_detached("wpcaregrid-connector\n{$version}\n{$hash}\n{$size}", sodium_crypto_sign_secretkey($pair))),
            'download_url' => 'https://app.caregrid.test/api/v1/connector/release/site/connector',
            'requires_wp' => '6.4', 'requires_php' => '8.1', 'auto_update_eligible' => true];
        Settings::update(['status' => Settings::CONNECTED, 'website_uuid' => self::WEBSITE]);
        $this->plugin()->credentials()->set(self::CREDENTIAL);
    }

    protected function tearDown(): void
    {
        $this->updater->release_lock();
        @unlink($this->file);
        Lock::release();
        parent::tearDown();
    }

    private function write_zip(array $files): void
    {
        $files += ['wp-caregrid-connector/wp-caregrid-connector.php' => '<?php // test release',
            'wp-caregrid-connector/release.json' => '{"version":"99.0.0"}'];
        $zip = new \ZipArchive;
        $this->assertTrue($zip->open($this->file, \ZipArchive::CREATE | \ZipArchive::OVERWRITE) === true);
        foreach ($files as $name => $contents) {
            $zip->addFromString($name, $contents);
        }
        $zip->close();
        clearstatcache(true, $this->file);
    }

    private function resign(): void
    {
        clearstatcache(true, $this->file);
        $this->release['sha256'] = hash_file('sha256', $this->file);
        $this->release['size_bytes'] = filesize($this->file);
        $this->sign_metadata();
    }

    private function sign_metadata(): void
    {
        $r = $this->release;
        $this->release['signature'] = base64_encode(sodium_crypto_sign_detached(
            "wpcaregrid-connector\n{$r['version']}\n{$r['sha256']}\n{$r['size_bytes']}", $this->secret));
    }

    private function serve(callable $download): void
    {
        $this->http->on('GET release', ['status' => 200, 'body' => ['release' => $this->release]]);
        $this->http->on('POST heartbeat', ['status' => 200, 'body' => ['ok' => true]]);
        $this->http->on('GET release/site/connector', $download);
    }

    private function download()
    {
        return $this->updater->download(false, $this->release['download_url'], null, ['plugin' => ConnectorUpdater::PLUGIN]);
    }

    public function test_hostile_content_disposition_cannot_replace_an_existing_temp_file(): void
    {
        $victim = wp_tempnam('existing-do-not-overwrite');
        file_put_contents($victim, 'preserved');
        $destination = null;
        $this->serve(function ($request) use ($victim, &$destination) {
            $destination = $request['args']['filename'];
            $this->assertTrue($request['args']['stream']);
            $this->assertSame($this->release['size_bytes'] + 1, $request['args']['limit_response_size']);
            $this->assertSame(0, $request['args']['redirection']);
            $this->assertSame(0700, fileperms(dirname($destination)) & 0777);
            copy($this->file, $destination);

            return ['status' => 200, 'raw' => '', 'headers' => [
                'content-disposition' => 'attachment; filename="'.basename($victim).'"',
                'content-length' => (string) $this->release['size_bytes'],
            ]];
        });
        try {
            $file = $this->download();
            $this->assertSame($destination, $file);
            $this->assertNotSame($victim, $file);
            $this->assertSame('preserved', file_get_contents($victim));
            $this->assertSame($this->release['sha256'], hash_file('sha256', $file));
            $this->assertSame(0400, fileperms($file) & 0777);
            $this->updater->release_lock();
            $this->assertFileDoesNotExist($file);
            $this->assertDirectoryDoesNotExist(dirname($file));
        } finally {
            @unlink($victim);
        }
    }

    public function test_oversized_body_is_refused_and_the_owned_download_is_removed(): void
    {
        $destination = null;
        $this->serve(function ($request) use (&$destination) {
            $destination = $request['args']['filename'];
            $this->assertLessThanOrEqual(PackageInspection::MAX_PACKAGE_BYTES + 1, $request['args']['limit_response_size']);
            // Deliberately ignore the transport cap to exercise the independent disk check.
            file_put_contents($destination, str_repeat('x', PackageInspection::MAX_PACKAGE_BYTES + 1));

            return ['status' => 200, 'raw' => ''];
        });
        $this->assertInstanceOf(\WP_Error::class, $this->download());
        $this->assertSame('INTEGRITY_FAILED', Settings::get('connector_update')['result']);
        $this->assertFileDoesNotExist($destination);
        $this->assertDirectoryDoesNotExist(dirname($destination));
        $this->assertNull(Lock::inspect());
    }

    public function test_signed_declared_size_must_match_the_final_file(): void
    {
        $this->release['size_bytes']++;
        $this->sign_metadata(); // Trusted declaration, but the actual file is shorter.
        $destination = null;
        $this->serve(function ($request) use (&$destination) {
            $destination = $request['args']['filename'];
            copy($this->file, $destination);

            return ['status' => 200, 'raw' => ''];
        });
        $this->assertInstanceOf(\WP_Error::class, $this->download());
        $this->assertFileDoesNotExist($destination);
        $this->assertDirectoryDoesNotExist(dirname($destination));
    }

    public function test_missing_over_cap_and_unsigned_size_metadata_are_not_offered(): void
    {
        foreach ([null, 0, PackageInspection::MAX_PACKAGE_BYTES + 1, $this->release['size_bytes'] + 1] as $size) {
            $release = $this->release;
            if ($size === null) {
                unset($release['size_bytes']);
            } else {
                $release['size_bytes'] = $size;
            }
            $this->http->on('GET release', ['status' => 200, 'body' => ['release' => $release]]);
            $this->assertFalse($this->updater->check(false, [], ConnectorUpdater::PLUGIN, []));
        }
        $this->assertSame([], $this->http->api_requests('GET release/site/connector'));
    }

    public function test_http_error_and_exception_remove_partial_downloads(): void
    {
        foreach (['error', 'exception'] as $failure) {
            $destination = null;
            $this->serve(function ($request) use (&$destination, $failure) {
                $destination = $request['args']['filename'];
                file_put_contents($destination, 'partial');
                if ($failure === 'exception') {
                    throw new \RuntimeException('simulated transport exception');
                }

                return new \WP_Error('transport_failed', 'simulated failure');
            });
            $this->assertInstanceOf(\WP_Error::class, $this->download());
            $this->assertFileDoesNotExist($destination);
            $this->assertDirectoryDoesNotExist(dirname($destination));
        }
    }

    public function test_signed_archives_refuse_zip_slip_entry_and_expanded_size_limits(): void
    {
        $original = file_get_contents($this->file);
        foreach (['../outside.php', 'wp-caregrid-connector/../../outside.php', 'wp-caregrid-connector/../escape.php',
            'wp-caregrid-connector/dir\\escape.php', '/wp-caregrid-connector/absolute.php'] as $unsafe) {
            $this->write_zip([$unsafe => 'test']);
            $this->resign();
            $this->assertFalse($this->updater->verify_file($this->file, $this->release));
        }
        $files = [];
        for ($i = 0; $i <= PackageInspection::MAX_ENTRIES; $i++) {
            $files['wp-caregrid-connector/'.$i] = '';
        }
        $this->write_zip($files);
        $this->resign();
        $this->assertFalse($this->updater->verify_file($this->file, $this->release));
        $this->write_zip(['wp-caregrid-connector/huge' => str_repeat('a', PackageInspection::MAX_ENTRY_BYTES + 1)]);
        $this->resign();
        $this->assertFalse($this->updater->verify_file($this->file, $this->release));
        $files = [];
        for ($i = 0; $i < 5; $i++) {
            $files['wp-caregrid-connector/'.$i] = str_repeat('a', PackageInspection::MAX_ENTRY_BYTES);
        }
        $this->write_zip($files);
        $this->resign();
        $this->assertFalse($this->updater->verify_file($this->file, $this->release));
        file_put_contents($this->file, $original);
    }

    public function test_signed_symlink_entries_are_refused(): void
    {
        $zip = new \ZipArchive;
        $zip->open($this->file);
        $zip->addFromString('wp-caregrid-connector/link', '../outside');
        $zip->setExternalAttributesName('wp-caregrid-connector/link', \ZipArchive::OPSYS_UNIX, 0120777 << 16);
        $zip->close();
        $this->resign();
        $this->assertFalse($this->updater->verify_file($this->file, $this->release));
    }

    public function test_pinned_signature_and_sha256_before_install(): void
    {
        $this->assertTrue($this->updater->verify_file($this->file, $this->release));
        $bad = $this->release;
        $bad['signature'] = base64_encode(str_repeat('x', 64));
        $this->assertFalse($this->updater->verify_file($this->file, $bad));
        file_put_contents($this->file, str_repeat('x', filesize($this->file)));
        $this->assertFalse($this->updater->verify_file($this->file, $this->release));
    }

    public function test_shipped_pin_is_the_single_owner_key_and_refuses_other_signatures(): void
    {
        // The plugin as shipped (no test key override) trusts only the Owner key.
        $shipped = new ConnectorUpdater($this->plugin()->api());
        $keys = (new \ReflectionMethod(ConnectorUpdater::class, 'keys'))->invoke($shipped);
        $this->assertCount(1, $keys);
        $key = base64_decode($keys[0], true);
        $this->assertIsString($key);
        $this->assertSame(32, strlen($key));
        $this->assertSame($keys[0], base64_encode($key));
        $this->assertSame('4eed45923f829f169e9af867809391af319fc5cfd45a56a45bf5649a86437bd2', hash('sha256', $key));

        // A package signed with the ephemeral test key is valid for the test-pinned
        // updater but refused, and never offered, by the shipped pin.
        $this->assertTrue($this->updater->verify_file($this->file, $this->release));
        $this->assertFalse($shipped->verify_file($this->file, $this->release));
        $this->http->on('GET release', ['status' => 200, 'body' => ['release' => $this->release]]);
        $this->assertFalse($shipped->check(false, [], ConnectorUpdater::PLUGIN, []));
        $this->assertSame([], $this->http->api_requests('GET release/site/connector'));
    }

    public function test_malformed_or_wrong_length_pins_never_verify(): void
    {
        $public = sodium_crypto_sign_publickey_from_secretkey($this->secret);
        $malformed = ['not base64 !!', base64_encode(substr($public, 0, 31)), base64_encode($public.'x'),
            base64_encode($this->secret), bin2hex($public), 123, null, ['nested' => base64_encode($public)]];
        $make = fn (array $keys) => new class($this->plugin()->api(), $keys) extends ConnectorUpdater
        {
            public function __construct($api, private array $pins)
            {
                parent::__construct($api);
            }

            protected function keys(): array
            {
                return $this->pins;
            }
        };
        $this->assertFalse($make($malformed)->verify_file($this->file, $this->release));
        $this->assertTrue($make([...$malformed, base64_encode($public)])->verify_file($this->file, $this->release));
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
        $release['size_bytes'] = filesize($path);
        $release['signature'] = base64_encode(sodium_crypto_sign_detached("wpcaregrid-connector\n99.0.0\n{$release['sha256']}\n{$release['size_bytes']}", sodium_crypto_sign_secretkey($pair)));
        $this->http->on('GET release', ['status' => 200, 'body' => ['release' => $release]]);
        $this->http->on('POST heartbeat', ['status' => 200, 'body' => ['ok' => true]]);
        $downloadedPath = null;
        $this->http->on('GET release/site/connector', static function ($request) use ($path, &$downloadedPath) {
            $downloadedPath = $request['args']['filename'];
            copy($path, $downloadedPath);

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
        $unpackedPath = null;
        $observeUnpack = static function ($result, $file) use (&$unpackedPath) {
            $unpackedPath = $file;

            return $result;
        };
        add_filter('pre_unzip_file', $observeUnpack, 10, 2);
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
            $this->assertSame($downloadedPath, $unpackedPath); // Core reads exactly the verified private path.
            $this->assertFileDoesNotExist($downloadedPath);
            $this->assertDirectoryDoesNotExist(dirname($downloadedPath));
        } finally {
            $updater->release_lock();
            remove_filter('pre_unzip_file', $observeUnpack, 10);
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

    /** A verified download that leaves the updater holding the poll lease, as just before core unpacks. */
    private function verified_download(): string
    {
        $this->serve(function ($request) {
            copy($this->file, $request['args']['filename']);

            return ['status' => 200, 'raw' => ''];
        });
        $path = $this->download();
        $this->assertIsString($path);
        $this->assertNotNull(Lock::inspect());

        return $path;
    }

    private function foreign_lease(): void
    {
        global $wpdb;
        $wpdb->replace($wpdb->options, ['option_name' => Lock::optionName(),
            'option_value' => sprintf('%010d:%s', time() + Lock::TTL, str_repeat('f', 64)), 'autoload' => 'no']);
        wp_cache_delete(Lock::optionName(), 'options');
        wp_cache_delete('notoptions', 'options');
    }

    private function delete_lease_row(): void
    {
        global $wpdb;
        $wpdb->delete($wpdb->options, ['option_name' => Lock::optionName()]);
        wp_cache_delete(Lock::optionName(), 'options');
        wp_cache_delete('notoptions', 'options');
    }

    public function test_automatic_filter_accepts_null_and_never_overrides_another_plugins_veto(): void
    {
        $this->http->on('GET release', ['status' => 200, 'body' => ['release' => $this->release]]);
        $item = (object) ['plugin' => ConnectorUpdater::PLUGIN];
        // WordPress documents bool|null; null must not raise a TypeError.
        $this->assertTrue($this->updater->automatic(null, $item));
        $this->assertTrue($this->updater->automatic(true, $item));
        $requests = count($this->http->api_requests('GET release'));
        // An earlier per-item veto (site policy or another plugin) wins.
        $this->assertFalse($this->updater->automatic(false, $item));
        $this->assertCount($requests, $this->http->api_requests('GET release'), 'A vetoed item is not even checked.');
        // Other items and unexpected values pass through unchanged.
        $this->assertNull($this->updater->automatic(null, (object) ['plugin' => 'other/other.php']));
        $this->assertSame('kept', $this->updater->automatic('kept', 'not-an-object'));
        $this->assertFalse($this->updater->automatic(false, (object) []));
    }

    public function test_a_crashed_backup_runs_record_stops_deferring_updates_after_the_lease_ttl(): void
    {
        $this->assertNull($this->updater->blocked());
        $at = static fn (int $time): array => ['payload' => [], 'created_at' => gmdate('c', $time), 'objects' => []];
        $uuid = wp_generate_uuid4();
        // A run that may still be active blocks.
        update_option('wp_caregrid_backup_runs', [$uuid => $at(time())]);
        $this->assertSame('BUSY', $this->updater->blocked());
        update_option('wp_caregrid_backup_runs', [$uuid => $at(time() - Lock::TTL + 60)]);
        $this->assertSame('BUSY', $this->updater->blocked());
        // Older than the poll-lease TTL, with no lease and no running job: the run died.
        update_option('wp_caregrid_backup_runs', [$uuid => $at(time() - Lock::TTL - 60)]);
        $this->assertNull($this->updater->blocked());
        $this->assertArrayHasKey($uuid, get_option('wp_caregrid_backup_runs'), 'The record itself is left for the backup engine.');
        // A stale record never unblocks while the job is still running or the lease is held.
        (new JobStore)->begin(wp_generate_uuid4(), 'BACKUP_FULL');
        $this->assertSame('BUSY', $this->updater->blocked());
        delete_option('wp_caregrid_jobs');
        $this->assertTrue(Lock::acquire());
        $this->assertSame('BUSY', $this->updater->blocked());
        Lock::release();
        $this->assertNull($this->updater->blocked());
        // Unknown or malformed safety state stays blocked.
        foreach (['corrupt', [$uuid => 'x'], [$uuid => []], [$uuid => ['created_at' => 'not a date']],
            [$uuid => ['created_at' => 1]], [$uuid => $at(time() + Lock::TTL)],
            [$uuid => $at(time() - Lock::TTL - 60), wp_generate_uuid4() => $at(time())]] as $runs) {
            update_option('wp_caregrid_backup_runs', $runs);
            $this->assertSame('BUSY', $this->updater->blocked(), var_export($runs, true));
        }
        delete_option('wp_caregrid_backup_runs');
        $this->assertNull($this->updater->blocked());
    }

    public function test_unrelated_upgrader_events_do_not_release_the_connector_update_lock(): void
    {
        $path = $this->verified_download();
        foreach ([['type' => 'theme', 'action' => 'update', 'themes' => ['twentytwentyfive']],
            ['type' => 'translation', 'action' => 'update', 'translations' => []],
            ['type' => 'plugin', 'action' => 'update', 'plugin' => 'other/other.php'],
            ['type' => 'plugin', 'action' => 'update', 'bulk' => true, 'plugins' => ['other/other.php']],
            ['type' => 'plugin', 'action' => 'install'], 'not-an-array'] as $extra) {
            $this->updater->complete((object) ['result' => false], $extra);
            $this->assertNotNull(Lock::inspect(), 'Lease kept for '.var_export($extra, true));
            $this->assertSame('STARTED', Settings::get('connector_update')['result']);
            $this->assertFileExists($path);
        }
        // A bulk upgrade that includes the Connector releases it. Its result is the
        // last plugin's, so it is not reported as FAILED; reconcile() settles it.
        $this->updater->complete((object) ['result' => false], ['type' => 'plugin', 'action' => 'update', 'bulk' => true,
            'plugins' => ['other/other.php', ConnectorUpdater::PLUGIN]]);
        $this->assertNull(Lock::inspect());
        $this->assertSame('STARTED', Settings::get('connector_update')['result']);
        $this->assertFileDoesNotExist($path);
        $this->assertDirectoryDoesNotExist(dirname($path));
        // The Connector's own single upgrade reports a failed result.
        $this->verified_download();
        $this->updater->complete((object) ['result' => new \WP_Error('failed', 'failed')], ['plugin' => ConnectorUpdater::PLUGIN]);
        $this->assertNull(Lock::inspect());
        $this->assertSame('FAILED', Settings::get('connector_update')['result']);
    }

    public function test_deferral_reports_the_actual_reason(): void
    {
        // Another poller takes the lease between the local checks and acquisition.
        $this->http->on('GET release', function () {
            $this->foreign_lease();

            return ['status' => 200, 'body' => ['release' => $this->release]];
        });
        $this->assertInstanceOf(\WP_Error::class, $this->download());
        $this->assertSame('BUSY', Settings::get('connector_update')['result']);
        $this->delete_lease_row();
        // No offer at download time.
        $this->http->on('GET release', ['status' => 200, 'body' => ['release' => null]]);
        $this->assertInstanceOf(\WP_Error::class, $this->download());
        $this->assertSame('UNAVAILABLE', Settings::get('connector_update')['result']);

        $extra = ['plugin' => ConnectorUpdater::PLUGIN];
        // Lease lost before install.
        $this->verified_download();
        $this->delete_lease_row();
        $this->foreign_lease();
        $this->assertInstanceOf(\WP_Error::class, $this->updater->pre_install(true, $extra));
        $this->assertSame('BUSY', Settings::get('connector_update')['result']);
        $this->delete_lease_row();
        // Site opted out while the download ran.
        $this->verified_download();
        Settings::update(['automatic_updates' => false]);
        $this->assertInstanceOf(\WP_Error::class, $this->updater->pre_install(true, $extra));
        $this->assertSame('OPTED_OUT', Settings::get('connector_update')['result']);
        $this->assertNull(Lock::inspect());
        Settings::update(['automatic_updates' => true]);
        // A site that became busy (maintenance) while the download ran.
        $this->verified_download();
        file_put_contents(TempDir::path().'/maintenance.json', '{}');
        try {
            $this->assertInstanceOf(\WP_Error::class, $this->updater->pre_install(true, $extra));
            $this->assertSame('BUSY', Settings::get('connector_update')['result']);
        } finally {
            unlink(TempDir::path().'/maintenance.json');
        }
        // A package this updater did not download and verify.
        $this->assertInstanceOf(\WP_Error::class, $this->updater->pre_install(true, $extra));
        $this->assertSame('INTEGRITY_FAILED', Settings::get('connector_update')['result']);
        // Nothing is installed by a successful verification alone.
        $this->verified_download();
        $this->assertTrue($this->updater->pre_install(true, $extra));
    }

    public function test_background_updater_own_maintenance_marker_does_not_block_the_download(): void
    {
        // WP_Automatic_Updater writes ABSPATH/.maintenance before it downloads anything.
        $marker = ABSPATH.'.maintenance';
        $cron = static fn () => true;
        add_filter('wp_doing_cron', $cron);
        try {
            file_put_contents($marker, '<?php $upgrading = '.time().'; ?>');
            $this->verified_download();
            $this->updater->release_lock();

            // Not in cron (a manual or foreign marker), a stale marker, a foreign
            // marker or the far-future restore gate still defer the update.
            $cases = [
                'not cron' => ['<?php $upgrading = '.time().'; ?>', false],
                'stale' => ['<?php $upgrading = '.(time() - 601).'; ?>', true],
                'restore gate' => ['<?php $upgrading = 2147483647; /* wp-caregrid:abc */', true],
                'foreign' => ['<?php $upgrading = '.time().'; echo 1; ?>', true],
            ];
            foreach ($cases as $name => [$content, $doingCron]) {
                file_put_contents($marker, $content);
                remove_filter('wp_doing_cron', $cron);
                if ($doingCron) {
                    add_filter('wp_doing_cron', $cron);
                }
                $this->http->on('GET release', ['status' => 200, 'body' => ['release' => $this->release]]);
                $this->assertInstanceOf(\WP_Error::class, $this->download(), $name);
                $this->assertSame('BUSY', Settings::get('connector_update')['result'], $name);
            }

            // The restore state checked separately still blocks next to a genuine core marker.
            remove_filter('wp_doing_cron', $cron);
            add_filter('wp_doing_cron', $cron);
            file_put_contents($marker, '<?php $upgrading = '.time().'; ?>');
            file_put_contents(TempDir::path().'/maintenance.json', '{}');
            try {
                $this->assertInstanceOf(\WP_Error::class, $this->download());
                $this->assertSame('BUSY', Settings::get('connector_update')['result']);
            } finally {
                unlink(TempDir::path().'/maintenance.json');
            }
        } finally {
            remove_filter('wp_doing_cron', $cron);
            @unlink($marker);
        }
    }

    public function test_abandoned_update_download_directories_are_reclaimed(): void
    {
        $base = TempDir::ensure();
        $make = static function (string $name, int $mtime) use ($base): string {
            $directory = $base.'/'.$name;
            mkdir($directory, 0700);
            file_put_contents($directory.'/package.zip', 'partial');
            chmod($directory.'/package.zip', 0400);
            touch($directory, $mtime);

            return $directory;
        };
        $old = time() - Lock::TTL - 60;
        $abandoned = $make('update-'.bin2hex(random_bytes(16)), $old);
        $recent = $make('update-'.bin2hex(random_bytes(16)), time());
        $unrelated = $make('update-not-ours', $old);
        $outside = sys_get_temp_dir().'/caregrid-outside-'.bin2hex(random_bytes(6));
        mkdir($outside);
        file_put_contents($outside.'/keep.txt', 'keep');
        touch($outside, $old);
        $this->cleanup_later($outside.'/keep.txt');
        $this->cleanup_later($outside);
        $link = $base.'/update-'.bin2hex(random_bytes(16));
        $this->symlink_or_skip($outside, $link);
        try {
            TempDir::cleanup_stale(new JobStore);
            $this->assertDirectoryDoesNotExist($abandoned);
            $this->assertDirectoryExists($recent, 'A live attempt is never touched.');
            $this->assertDirectoryExists($unrelated);
            $this->assertFalse(is_link($link));
            $this->assertFileExists($outside.'/keep.txt', 'A symlink is unlinked, never followed.');
            // The updater reclaims them too, under its own lease, before downloading.
            touch($recent, $old);
            $this->verified_download();
            $this->assertDirectoryDoesNotExist($recent);
        } finally {
            TempDir::remove($recent);
            TempDir::remove($unrelated);
        }
    }
}
