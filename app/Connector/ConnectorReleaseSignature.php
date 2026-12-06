<?php

namespace App\Connector;

use RuntimeException;

final class ConnectorReleaseSignature
{
    public static function message(string $version, string $sha256): string
    {
        return "wpcaregrid-connector\n{$version}\n{$sha256}";
    }

    public function verify(string $path, string $version, string $sha256): string
    {
        $encoded = trim((string) @file_get_contents($path.'.signature'));
        $signature = base64_decode($encoded, true);
        if (function_exists('sodium_crypto_sign_verify_detached') && is_string($signature) && strlen($signature) === 64) {
            foreach ((array) config('connector.update.public_keys') as $encodedKey) {
                $key = is_string($encodedKey) ? base64_decode($encodedKey, true) : false;
                if (is_string($key) && strlen($key) === 32 && sodium_crypto_sign_verify_detached($signature, self::message($version, $sha256), $key)) {
                    return $encoded;
                }
            }
        }
        throw new RuntimeException('Connector release signature is missing or untrusted.');
    }
}
