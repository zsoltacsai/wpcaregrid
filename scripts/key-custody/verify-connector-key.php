<?php

/**
 * Offline check of the Owner's Connector update signing key. Never prints key
 * material; only exit codes and public facts (fingerprint of the PUBLIC key).
 *
 *   php verify-connector-key.php <private-key-file> [--pins <update-keys.json>]
 *                                [--expect-fingerprint <sha256-hex>]
 *
 * Exit codes: 0 key valid, matches a pinned public key, sign+verify works;
 *             2 usage / sodium missing; 3 file unreadable or unsafe permissions;
 *             4 not a valid Ed25519 secret key; 5 not pinned / fingerprint
 *             mismatch / sign-verify failed.
 * The key file must be an ABSOLUTE path outside this repository / any Git work tree.
 *
 * The signed message is a random throwaway string; nothing is released.
 */
function fail(int $code, string $message): never
{
    foreach (['secret', 'seed', 'derivedPair'] as $name) {
        if (isset($GLOBALS[$name]) && is_string($GLOBALS[$name])) {
            sodium_memzero($GLOBALS[$name]);
        }
    }
    fwrite(STDERR, $message."\n");
    exit($code);
}

/** Key files and raw key outputs must be absolute paths OUTSIDE any Git work tree and this repository. */
function requireOutsideRepo(string $path, bool $output = false): string
{
    if (preg_match('#\A(/|[A-Za-z]:[\\\\/])#', $path) !== 1) {
        fail(3, 'Use an absolute path to a location outside the repository (relative paths are refused).');
    }
    $dir = $output ? dirname($path) : $path;
    $real = realpath($dir);
    if ($real === false) {
        fail(3, 'Path does not exist.');
    }
    $repoRoot = realpath(__DIR__.'/../..');
    $current = $real;
    while (true) {
        if (($repoRoot !== false && $current === $repoRoot) || file_exists($current.DIRECTORY_SEPARATOR.'.git')) {
            fail(3, 'Refusing a path inside a Git work tree / this repository; use an offline folder outside it.');
        }
        $parent = dirname($current);
        if ($parent === $current) {
            break;
        }
        $current = $parent;
    }

    return $path;
}

if (! extension_loaded('sodium')) {
    fail(2, 'PHP sodium extension is required.');
}
$args = array_slice($argv, 1);
$file = null;
$pins = __DIR__.'/../../wordpress/wp-caregrid-connector/update-keys.json';
$expect = null;
while ($args !== []) {
    $arg = array_shift($args);
    if ($arg === '--pins' && $args !== []) {
        $pins = array_shift($args);
    } elseif ($arg === '--expect-fingerprint' && $args !== []) {
        $expect = strtolower(array_shift($args));
    } elseif ($file === null && ! str_starts_with($arg, '--')) {
        $file = $arg;
    } else {
        fail(2, 'Usage: php verify-connector-key.php <private-key-file> [--pins update-keys.json] [--expect-fingerprint hex]');
    }
}
if ($file === null) {
    fail(2, 'Usage: php verify-connector-key.php <private-key-file> [--pins update-keys.json] [--expect-fingerprint hex]');
}
requireOutsideRepo($file);
if (! is_file($file) || is_link($file) || ! is_readable($file)) {
    fail(3, 'Key file is missing, a symlink or unreadable.');
}
if (DIRECTORY_SEPARATOR === '/' && ((fileperms($file) & 0077) !== 0)) {
    fail(3, 'Key file must not be accessible to group/others (chmod 600).');
}
$raw = file_get_contents($file);
if ($raw === false || strlen($raw) > 256) {
    fail(4, 'Not an Ed25519 secret key file.');
}
$secret = base64_decode(trim($raw), true);
unset($raw);
if ($secret === false || strlen($secret) !== SODIUM_CRYPTO_SIGN_SECRETKEYBYTES) {
    fail(4, 'Not an Ed25519 secret key file (expected base64 of 64 bytes).');
}
$seed = substr($secret, 0, SODIUM_CRYPTO_SIGN_SEEDBYTES);
$derivedPair = sodium_crypto_sign_seed_keypair($seed);
sodium_memzero($seed);
$public = sodium_crypto_sign_publickey($derivedPair);
if (! hash_equals(sodium_crypto_sign_publickey_from_secretkey($secret), $public)) {
    fail(4, 'Secret key is internally inconsistent (public half does not match seed).');
}
$fingerprint = hash('sha256', $public);

$decoded = is_file($pins) ? json_decode((string) file_get_contents($pins), true) : null;
$pinned = is_array($decoded['keys'] ?? null) ? $decoded['keys'] : [];
$match = null;
foreach ($pinned as $candidate) {
    $bytes = is_string($candidate) ? base64_decode($candidate, true) : false;
    if (is_string($bytes) && strlen($bytes) === SODIUM_CRYPTO_SIGN_PUBLICKEYBYTES && hash_equals($bytes, $public)) {
        $match = $bytes;
    }
}
if ($match === null) {
    fail(5, 'The public key derived from this file is NOT in the pinned key list (fingerprint '.$fingerprint.').');
}
if ($expect !== null && ! hash_equals($expect, $fingerprint)) {
    fail(5, 'Fingerprint does not match the expected value (this key has fingerprint '.$fingerprint.').');
}

// Throwaway message: sign with the file's key, verify with the PINNED public key.
$message = "wpcaregrid-key-custody-test\n".bin2hex(random_bytes(16));
$signature = sodium_crypto_sign_detached($message, $secret);
sodium_memzero($secret);
sodium_memzero($derivedPair);
if (! sodium_crypto_sign_verify_detached($signature, $message, $match)
    || sodium_crypto_sign_verify_detached($signature, $message.'x', $match)) {
    fail(5, 'Sign/verify round trip failed.');
}
echo "OK connector key verified: fingerprint {$fingerprint}; pinned; sign+verify passed\n";
exit(0);
