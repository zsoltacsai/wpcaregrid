<?php

namespace Tests\Feature\Connector;

use App\Connector\ConnectorPackageArtifact;
use App\Connector\ConnectorReleaseSignature;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\URL;
use Illuminate\Support\Str;
use Tests\Concerns\PairsConnectors;
use Tests\TestCase;

final class ConnectorReleaseTest extends TestCase
{
    use PairsConnectors, RefreshDatabase;

    private array $package;

    private string $secret;

    protected function setUp(): void
    {
        parent::setUp();
        $directory = storage_path('framework/testing/release-'.bin2hex(random_bytes(6)));
        $pair = sodium_crypto_sign_keypair(); // Ephemeral test key only; never written to disk.
        $this->secret = sodium_crypto_sign_secretkey($pair);
        config(['connector.package_path' => $directory, 'connector.update.enabled' => true,
            'connector.update.rollout' => 'all', 'connector.update.public_keys' => [base64_encode(sodium_crypto_sign_publickey($pair))]]);
        URL::forceScheme('https');
        $this->package = app(ConnectorPackageArtifact::class)->buildOrVerify();
        $this->sign();
        $this->beforeApplicationDestroyed(static function () use ($directory): void {
            foreach (glob($directory.'/*') ?: [] as $file) {
                unlink($file);
            }
            @unlink($directory.'/.package-build.lock');
            @rmdir($directory);
        });
    }

    private function sign(): void
    {
        file_put_contents($this->package['path'].'.signature', base64_encode(sodium_crypto_sign_detached(
            ConnectorReleaseSignature::message($this->package['version'], $this->package['package_sha256'], $this->package['size_bytes']), $this->secret)));
    }

    private function site(): array
    {
        $site = $this->pairedWebsite();
        $site['website']->activeConnector->update(['connector_version' => '0.4.9']);

        return $site;
    }

    private function metadata(array $site)
    {
        return $this->withHeaders($this->connectorHeaders($site))->getJson('https://localhost/api/v1/connector/release');
    }

    public function test_offline_sign_command_checks_public_pin_and_refuses_production(): void
    {
        $keyPath = dirname($this->package['path']).'/test-key';
        file_put_contents($keyPath, base64_encode($this->secret)); // Ephemeral test fixture only.
        chmod($keyPath, 0600);
        unlink($this->package['path'].'.signature');
        $this->artisan('connector:sign', ['private-key' => $keyPath])->assertSuccessful();
        $this->assertNotEmpty(app(ConnectorPackageArtifact::class)->verify()['signature']);
        config(['app.env' => 'production']);
        $this->artisan('connector:sign', ['private-key' => $keyPath])->assertFailed();
    }

    public function test_metadata_requires_auth_and_matching_tenant_and_is_tenant_neutral(): void
    {
        $this->getJson('https://localhost/api/v1/connector/release')->assertUnauthorized();
        $a = $this->site();
        $b = $this->site();
        $one = $this->metadata($a)->assertOk()->json('release');
        $two = $this->metadata($b)->assertOk()->json('release');
        $this->assertSame(filesize($this->package['path']), $one['size_bytes']);
        $this->assertSame($one['size_bytes'], $two['size_bytes']);
        $this->assertSame($one['sha256'], $two['sha256']);
        $this->assertSame($one['signature'], $two['signature']);
        $this->assertArrayNotHasKey('path', $one);
        $this->withHeaders(['Authorization' => 'Bearer '.$a['credential'], 'X-CareGrid-Website' => $b['website']->uuid])
            ->getJson('https://localhost/api/v1/connector/release')->assertForbidden();
    }

    public function test_release_signature_binds_the_exact_package_size(): void
    {
        $site = $this->site();
        $message = ConnectorReleaseSignature::message($this->package['version'], $this->package['package_sha256'], $this->package['size_bytes'] + 1);
        file_put_contents($this->package['path'].'.signature', base64_encode(sodium_crypto_sign_detached($message, $this->secret)));
        $this->metadata($site)->assertOk()->assertJsonPath('release', null);
    }

    public function test_signed_download_expires_and_cannot_change_binding_and_revocation_refuses(): void
    {
        $site = $this->site();
        $url = $this->metadata($site)->json('release.download_url');
        $this->get($url)->assertOk();
        $this->get(str_replace($site['website']->uuid, 'another-site', $url))->assertForbidden();
        $this->travel(6)->minutes();
        $this->get($url)->assertForbidden();
        $this->travelBack();
        $site['website']->activeConnector->update(['status' => 'revoked']);
        $this->get($url)->assertNotFound();
    }

    public function test_https_only_and_valid_signature_cannot_authorize_mismatched_pairing(): void
    {
        $site = $this->site();
        $other = $this->site();
        $url = URL::temporarySignedRoute('api.v1.connector.release.download', now()->addMinutes(5), [
            'connector' => $site['website']->activeConnector->uuid, 'website' => $other['website']->uuid,
            'version' => $this->package['version'], 'sha256' => $this->package['package_sha256'],
        ]);
        $this->get($url)->assertForbidden();
        URL::forceScheme('http');
        $this->withHeaders($this->connectorHeaders($site))->getJson('http://localhost/api/v1/connector/release')
            ->assertJsonPath('release', null);
        $this->get(str_replace('https:', 'http:', $url))->assertForbidden();
    }

    public function test_kill_switch_rollout_minimum_and_downgrade_refuse(): void
    {
        $site = $this->site();
        $url = $this->metadata($site)->json('release.download_url');
        config(['connector.update.enabled' => false]);
        $this->metadata($site)->assertJsonPath('release', null);
        $this->get($url)->assertForbidden();
        config(['connector.update.enabled' => true, 'connector.update.rollout' => 'future']);
        $this->metadata($site)->assertJsonPath('release', null);
        config(['connector.update.rollout' => 'all', 'connector.update.min_version' => '0.4.10']);
        $this->metadata($site)->assertJsonPath('release', null);
        config(['connector.update.min_version' => null]);
        $site['website']->activeConnector->update(['connector_version' => '99.0.0']);
        $this->metadata($site)->assertJsonPath('release', null);
    }

    public function test_unsigned_untrusted_manifest_and_zip_tampering_are_never_offered(): void
    {
        $site = $this->site();
        unlink($this->package['path'].'.signature');
        $this->metadata($site)->assertJsonPath('release', null);
        $this->sign();
        file_put_contents($this->package['path'].'.signature', base64_encode(str_repeat('x', 64)));
        $this->metadata($site)->assertJsonPath('release', null);
        $this->sign();
        $manifest = file_get_contents($this->package['path'].'.manifest.json');
        file_put_contents($this->package['path'].'.manifest.json', '{}');
        $this->metadata($site)->assertJsonPath('release', null);
        file_put_contents($this->package['path'].'.manifest.json', $manifest);
        $this->metadata($site)->assertJsonPath('release.version', '0.4.10');
        file_put_contents($this->package['path'], 'tampered');
        $this->metadata($site)->assertJsonPath('release', null);
    }

    public function test_server_delivery_lease_also_blocks_release_offer_and_download(): void
    {
        $site = $this->site();
        $url = $this->metadata($site)->json('release.download_url');
        $site['website']->jobs()->firstOrFail()->update(['status' => 'delivered']);
        $this->metadata($site)->assertJsonPath('release', null);
        $this->get($url)->assertForbidden();
    }

    public function test_metadata_is_rate_limited_per_connector(): void
    {
        $site = $this->site();
        for ($i = 0; $i < 6; $i++) {
            $this->metadata($site)->assertOk();
        }
        $this->metadata($site)->assertStatus(429);
    }

    public function test_heartbeat_persists_bounded_update_result_and_audits_once(): void
    {
        $site = $this->site();
        $payload = $this->heartbeatPayload(['connector_update' => ['enabled' => false, 'result' => 'INSTALLED',
            'attempt_id' => (string) Str::uuid(), 'target_version' => '0.4.10']]);
        $this->withHeaders($this->connectorHeaders($site))->postJson(route('api.v1.connector.heartbeat'), $payload)->assertOk();
        // JSON objects have no key order. Model a database round trip that changes
        // that order (as MySQL does), even when running this regression on SQLite.
        $connector = $site['website']->activeConnector->fresh();
        $connector->update(['update_status' => array_reverse($connector->update_status, true)]);
        $this->postJson(route('api.v1.connector.heartbeat'), $payload)->assertOk();
        $this->assertDatabaseCount('website_events', 2); // pairing + one update report
        $this->assertSame(false, $site['website']->activeConnector->fresh()->update_status['enabled']);
        $payload['connector_update']['result'] = 'FAILED';
        $this->postJson(route('api.v1.connector.heartbeat'), $payload)->assertOk();
        $this->assertDatabaseCount('website_events', 3); // a changed result is still audited
        $this->assertSame('FAILED', $site['website']->activeConnector->fresh()->update_status['result']);
        $payload['connector_update']['result'] = '/customer/private/path';
        $this->postJson(route('api.v1.connector.heartbeat'), $payload)->assertUnprocessable();
        $this->assertDatabaseCount('website_events', 3);
    }
}
