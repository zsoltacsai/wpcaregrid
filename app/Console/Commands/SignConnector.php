<?php

namespace App\Console\Commands;

use App\Connector\ConnectorPackageArtifact;
use App\Connector\ConnectorReleaseSignature;
use Illuminate\Console\Command;

final class SignConnector extends Command
{
    protected $signature = 'connector:sign {private-key : Offline base64 Ed25519 secret key file}';

    protected $description = 'Offline only: sign the built Connector ZIP with an Owner-held key';

    public function handle(ConnectorPackageArtifact $artifacts): int
    {
        if (in_array(config('app.env'), ['production', 'staging'], true) || in_array(config('app.deployment_environment'), ['production', 'staging'], true)) {
            $this->error('Signing is permitted only on an offline release workstation.');

            return self::FAILURE;
        }
        try {
            $package = $artifacts->verify(requireSignature: false);
            if ($package['size_bytes'] > ConnectorReleaseSignature::MAX_PACKAGE_BYTES) {
                throw new \RuntimeException('Connector package exceeds the automatic update size limit.');
            }
            $key = base64_decode(trim((string) file_get_contents($this->argument('private-key'))), true);
            if (! is_string($key) || strlen($key) !== SODIUM_CRYPTO_SIGN_SECRETKEYBYTES) {
                throw new \RuntimeException('Invalid signing key.');
            }
            $signature = base64_encode(sodium_crypto_sign_detached(ConnectorReleaseSignature::message($package['version'], $package['package_sha256'], $package['size_bytes']), $key));
            sodium_memzero($key);
            $path = $package['path'].'.signature';
            $temporary = $path.'.'.bin2hex(random_bytes(6)).'.tmp';
            if (file_put_contents($temporary, $signature."\n", LOCK_EX) === false || ! chmod($temporary, 0640) || ! rename($temporary, $path)) {
                throw new \RuntimeException('Could not publish signature.');
            }
            $artifacts->verify();
            $this->info('Connector signature verified with a pinned public key.');

            return self::SUCCESS;
        } catch (\Throwable) {
            $this->error('Signing failed. Check the package, offline key and pinned public key.');

            return self::FAILURE;
        }
    }
}
