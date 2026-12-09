<?php

namespace Tests\Feature\Connector;

use App\Connector\ConnectorPackageArtifact;
use App\Connector\ConnectorReleaseSignature;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\URL;
use RuntimeException;
use Tests\Concerns\PairsConnectors;
use Tests\TestCase;

/**
 * The distributable update-keys.json pins exactly one Owner Ed25519 public key.
 * Test signatures use ephemeral in-memory keypairs only; the Owner's private key
 * never exists in the repository or in CI.
 */
final class ConnectorUpdateKeysTest extends TestCase
{
    use PairsConnectors, RefreshDatabase;

    /** SHA-256 (hex) of the raw 32-byte Owner public key; also recorded in docs/CONNECTOR_UPDATES.md. */
    private const OWNER_KEY_FINGERPRINT = '4eed45923f829f169e9af867809391af319fc5cfd45a56a45bf5649a86437bd2';

    private const PIN_FILE = 'wordpress/wp-caregrid-connector/update-keys.json';

    private string $directory;

    protected function setUp(): void
    {
        parent::setUp();
        $this->directory = storage_path('framework/testing/release-keys-'.bin2hex(random_bytes(6)));
        config(['connector.package_path' => $this->directory]);
        $directory = $this->directory;
        $this->beforeApplicationDestroyed(static function () use ($directory): void {
            foreach (glob($directory.'/*') ?: [] as $file) {
                unlink($file);
            }
            @unlink($directory.'/.package-build.lock');
            @rmdir($directory);
        });
    }

    /** @return list<string> */
    private function shippedKeys(): array
    {
        $data = json_decode((string) file_get_contents(base_path(self::PIN_FILE)), true, 4, JSON_THROW_ON_ERROR);
        $this->assertIsArray($data);
        $this->assertSame(['keys'], array_keys($data));
        $this->assertIsList($data['keys']);

        return $data['keys'];
    }

    /** @return array{0:array, 1:string, 2:string} package, ephemeral public key (base64), ephemeral secret key */
    private function packageSignedWithThrowawayKey(): array
    {
        $pair = sodium_crypto_sign_keypair(); // Ephemeral test key only; never written to the repository.
        $secret = sodium_crypto_sign_secretkey($pair);
        $package = app(ConnectorPackageArtifact::class)->buildOrVerify();
        file_put_contents($package['path'].'.signature', base64_encode(sodium_crypto_sign_detached(
            ConnectorReleaseSignature::message($package['version'], $package['package_sha256'], $package['size_bytes']), $secret)));

        return [$package, base64_encode(sodium_crypto_sign_publickey($pair)), $secret];
    }

    public function test_pin_file_ships_exactly_one_canonical_owner_public_key(): void
    {
        $raw = (string) file_get_contents(base_path(self::PIN_FILE));
        $this->assertStringEndsWith("]}\n", $raw);
        $keys = $this->shippedKeys();
        $this->assertCount(1, $keys);
        foreach ($keys as $encoded) {
            $this->assertIsString($encoded);
            $this->assertMatchesRegularExpression('#^[A-Za-z0-9+/]{43}=$#D', $encoded);
            $key = base64_decode($encoded, true);
            $this->assertIsString($key);
            $this->assertSame(SODIUM_CRYPTO_SIGN_PUBLICKEYBYTES, strlen($key));
            $this->assertSame($encoded, base64_encode($key), 'The pin must be canonical base64.');
            // A valid Ed25519 point (throws for a non-curve value).
            $this->assertSame(32, strlen(sodium_crypto_sign_ed25519_pk_to_curve25519($key)));
            $this->assertSame(self::OWNER_KEY_FINGERPRINT, hash('sha256', $key));
        }
        $this->assertStringContainsString(self::OWNER_KEY_FINGERPRINT, (string) file_get_contents(base_path('docs/CONNECTOR_UPDATES.md')));
    }

    public function test_server_config_reads_the_same_pin_and_rollout_stays_off_by_default(): void
    {
        $this->assertSame($this->shippedKeys(), config('connector.update.public_keys'));
        $config = require base_path('config/connector.php');
        $this->assertSame($this->shippedKeys(), $config['update']['public_keys']);
        // Pinning a key activates nothing: the kill switch and rollout defaults stay off
        // (unset, or the explicit off values .env.example ships).
        $this->assertContains(env('CONNECTOR_UPDATE_ENABLED'), [null, false]);
        $this->assertContains(env('CONNECTOR_UPDATE_ROLLOUT'), [null, 'disabled']);
        $this->assertStringContainsString("\nCONNECTOR_UPDATE_ENABLED=false\n", (string) file_get_contents(base_path('.env.example')));
        $this->assertStringContainsString("\nCONNECTOR_UPDATE_ROLLOUT=disabled\n", (string) file_get_contents(base_path('.env.example')));
        $this->assertFalse($config['update']['enabled']);
        $this->assertSame('disabled', $config['update']['rollout']);
        $this->assertStringContainsString("env('CONNECTOR_UPDATE_ENABLED', false)", (string) file_get_contents(base_path('config/connector.php')));
        $this->assertStringContainsString("env('CONNECTOR_UPDATE_ROLLOUT', 'disabled')", (string) file_get_contents(base_path('config/connector.php')));
    }

    public function test_a_package_signed_with_another_key_is_refused_by_the_pinned_owner_key(): void
    {
        [$package, $throwawayPublic] = $this->packageSignedWithThrowawayKey();

        // Shipped configuration: only the Owner key is trusted.
        try {
            app(ConnectorPackageArtifact::class)->verify();
            $this->fail('A package signed with a non-pinned key must be refused.');
        } catch (RuntimeException $error) {
            $this->assertSame('Connector release signature is missing or untrusted.', $error->getMessage());
        }

        // The same bytes and signature verify once (and only while) that key is pinned,
        // alone or next to the Owner key (rotation dual pin).
        config(['connector.update.public_keys' => [$throwawayPublic]]);
        $this->assertNotEmpty(app(ConnectorPackageArtifact::class)->verify()['signature']);
        config(['connector.update.public_keys' => [...$this->shippedKeys(), $throwawayPublic]]);
        $this->assertNotEmpty(app(ConnectorPackageArtifact::class)->verify()['signature']);

        // Unsigned stays refused even with a trusted pin.
        unlink($package['path'].'.signature');
        $this->expectException(RuntimeException::class);
        app(ConnectorPackageArtifact::class)->verify();
    }

    public function test_release_metadata_offers_nothing_for_a_package_signed_with_another_key(): void
    {
        config(['connector.update.enabled' => true, 'connector.update.rollout' => 'all']);
        URL::forceScheme('https');
        [, $throwawayPublic] = $this->packageSignedWithThrowawayKey();
        $site = $this->pairedWebsite();
        $site['website']->activeConnector->update(['connector_version' => '0.4.9']);
        $metadata = fn () => $this->withHeaders($this->connectorHeaders($site))->getJson('https://localhost/api/v1/connector/release');

        $metadata()->assertOk()->assertJsonPath('release', null);
        config(['connector.update.public_keys' => [$throwawayPublic]]);
        $metadata()->assertOk()->assertJsonPath('release.version', config('connector.latest_version'));
    }

    public function test_offline_sign_command_with_a_non_pinned_key_fails_verification(): void
    {
        [$package, , $secret] = $this->packageSignedWithThrowawayKey();
        unlink($package['path'].'.signature');
        $keyPath = $this->directory.'/throwaway-key'; // Ephemeral test fixture, removed with the directory.
        file_put_contents($keyPath, base64_encode($secret));
        chmod($keyPath, 0600);

        $this->artisan('connector:sign', ['private-key' => $keyPath])->assertFailed();
        $this->expectException(RuntimeException::class);
        app(ConnectorPackageArtifact::class)->verify();
    }

    public function test_malformed_or_wrong_length_pins_never_verify(): void
    {
        [, $throwawayPublic, $secret] = $this->packageSignedWithThrowawayKey();
        $key = base64_decode($throwawayPublic, true);
        $malformed = [
            'not base64 !!',
            base64_encode(substr($key, 0, 31)),
            base64_encode($key.'x'),
            base64_encode($secret), // 64-byte secret key is not a public pin.
            bin2hex($key),
            rtrim($throwawayPublic, '=').'#',
            123,
            null,
            ['nested' => $throwawayPublic],
        ];
        config(['connector.update.public_keys' => $malformed]);
        try {
            app(ConnectorPackageArtifact::class)->verify();
            $this->fail('Malformed or wrong-length pins must not verify.');
        } catch (RuntimeException $error) {
            $this->assertSame('Connector release signature is missing or untrusted.', $error->getMessage());
        }
        // The well-formed key in the same position verifies (the fixture itself is sound).
        config(['connector.update.public_keys' => [...$malformed, $throwawayPublic]]);
        $this->assertNotEmpty(app(ConnectorPackageArtifact::class)->verify()['signature']);
    }
}
