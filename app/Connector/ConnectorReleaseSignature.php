<?php

namespace App\Connector;

use RuntimeException;

final class ConnectorReleaseSignature
{
    public const MAX_PACKAGE_BYTES = 8 * 1024 * 1024;

    public static function message(string $version, string $sha256, int $sizeBytes): string
    {
        return "wpcaregrid-connector\n{$version}\n{$sha256}\n{$sizeBytes}";
    }

    public function verify(string $path, string $version, string $sha256): string
    {
        clearstatcache(true, $path);
        $size = @filesize($path);
        if (! is_int($size) || $size < 1 || $size > self::MAX_PACKAGE_BYTES) {
            throw new RuntimeException('Connector release size is unavailable or exceeds the automatic update limit.');
        }
        $encoded = trim((string) @file_get_contents($path.'.signature'));
        $signature = base64_decode($encoded, true);
        if (function_exists('sodium_crypto_sign_verify_detached') && is_string($signature) && strlen($signature) === 64) {
            foreach ((array) config('connector.update.public_keys') as $encodedKey) {
                $key = is_string($encodedKey) ? base64_decode($encodedKey, true) : false;
                if (is_string($key) && strlen($key) === 32 && sodium_crypto_sign_verify_detached($signature, self::message($version, $sha256, $size), $key)) {
                    return $encoded;
                }
            }
        }
        throw new RuntimeException('Connector release signature is missing or untrusted.');
    }
}
