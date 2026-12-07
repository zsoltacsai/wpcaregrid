<?php

/**
 * Offline checks for the backup encryption keys. Never prints key material.
 * Prints only a key check value (KCV: first 12 hex chars of a domain-separated
 * SHA-256 of the key) so two copies can be compared; it cannot reveal the key.
 *
 *   sse-c <hex-key-file>                       BACKUP_S3_SSE_C_KEY: 64 hex chars
 *   sse-c-raw <hex-key-file> <raw-out-file>    writes the 32 raw bytes (0600, new
 *                                              file) for `aws ... fileb://`
 *   keyring <keyring.json> <key-id>            platform keyring: JSON map
 *                                              id => base64 32-byte key
 *   platform-artifact <keyring.json> <key-id> <artifact-file> [--expect-sha256 hex]
 *                                              decrypts a platform DB backup
 *                                              artifact in memory-bounded chunks
 *                                              and prints only size + SHA-256 of
 *                                              the plaintext (no file written)
 *
 * Optional on sse-c / keyring: --expect-kcv <12 hex>.
 * Exit codes: 0 ok; 2 usage; 3 file problem/permissions; 4 invalid key format;
 *             5 KCV/hash mismatch or decryption/authentication failure.
 */
const MAGIC = "WPCG-PLATFORM-BACKUP\x01\n";
const CHUNK = 1048576;

function fail(int $code, string $message): never
{
    fwrite(STDERR, $message."\n");
    exit($code);
}

function usage(): never
{
    fail(2, 'Usage: php verify-backup-key.php sse-c|sse-c-raw|keyring|platform-artifact ... (see header of this file)');
}

function readSecretFile(string $file, int $max = 65536): string
{
    if (! is_file($file) || is_link($file) || ! is_readable($file)) {
        fail(3, 'Key file is missing, a symlink or unreadable.');
    }
    if (DIRECTORY_SEPARATOR === '/' && ((fileperms($file) & 0077) !== 0)) {
        fail(3, 'Key file must not be accessible to group/others (chmod 600).');
    }
    $content = file_get_contents($file);
    if ($content === false || strlen($content) > $max) {
        fail(4, 'Key file has an unexpected size.');
    }

    return $content;
}

function kcv(string $key): string
{
    return substr(hash('sha256', 'wpcg-key-custody-kcv-v1'."\0".$key), 0, 12);
}

function hexKey(string $file): string
{
    $hex = trim(readSecretFile($file, 256));
    if (preg_match('/\A[0-9a-fA-F]{64}\z/', $hex) !== 1) {
        fail(4, 'SSE-C key must be exactly 64 hexadecimal characters (32 bytes).');
    }

    return hex2bin($hex);
}

function ringKey(string $file, string $id): string
{
    $ring = json_decode(readSecretFile($file), true);
    if (! is_array($ring) || ! isset($ring[$id]) || ! is_string($ring[$id])) {
        fail(4, 'Keyring is not a JSON map containing that key ID.');
    }
    $key = base64_decode($ring[$id], true);
    if (! is_string($key) || strlen($key) !== SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_KEYBYTES) {
        fail(4, 'Key is not base64 of exactly 32 bytes.');
    }

    return $key;
}

function checkKcv(string $key, ?string $expect): void
{
    if ($expect !== null && ! hash_equals(strtolower($expect), kcv($key))) {
        fail(5, 'Key check value does not match the expected value.');
    }
}

function readExact($handle, int $length): string
{
    $data = '';
    while (strlen($data) < $length) {
        $part = fread($handle, $length - strlen($data));
        if ($part === false || $part === '') {
            fail(5, 'Artifact is truncated.');
        }
        $data .= $part;
    }

    return $data;
}

if (! extension_loaded('sodium')) {
    fail(2, 'PHP sodium extension is required.');
}
$args = array_slice($argv, 1);
$mode = array_shift($args) ?? '';
$expectKcv = null;
$expectSha = null;
$positional = [];
while ($args !== []) {
    $arg = array_shift($args);
    if ($arg === '--expect-kcv' && $args !== []) {
        $expectKcv = array_shift($args);
    } elseif ($arg === '--expect-sha256' && $args !== []) {
        $expectSha = strtolower(array_shift($args));
    } elseif (str_starts_with($arg, '--')) {
        usage();
    } else {
        $positional[] = $arg;
    }
}

switch ($mode) {
    case 'sse-c':
        count($positional) === 1 || usage();
        $key = hexKey($positional[0]);
        checkKcv($key, $expectKcv);
        echo 'OK SSE-C key format valid (32 bytes); KCV '.kcv($key)."\n";
        break;

    case 'sse-c-raw':
        count($positional) === 2 || usage();
        $key = hexKey($positional[0]);
        umask(0077);
        $out = @fopen($positional[1], 'x');
        $out !== false || fail(3, 'Output file must not already exist.');
        fwrite($out, $key);
        fclose($out);
        echo "OK wrote 32 raw bytes (delete the file after use)\n";
        break;

    case 'keyring':
        count($positional) === 2 || usage();
        $key = ringKey($positional[0], $positional[1]);
        checkKcv($key, $expectKcv);
        echo 'OK platform key "'.preg_replace('/[^A-Za-z0-9_.-]/', '?', $positional[1]).'" valid (32 bytes); KCV '.kcv($key)."\n";
        break;

    case 'platform-artifact':
        count($positional) === 3 || usage();
        $key = ringKey($positional[0], $positional[1]);
        is_file($positional[2]) && is_readable($positional[2]) || fail(3, 'Artifact is missing or unreadable.');
        $in = fopen($positional[2], 'rb');
        $in !== false || fail(3, 'Artifact is unreadable.');
        readExact($in, strlen(MAGIC)) === MAGIC || fail(5, 'Not a platform-backup artifact (bad magic).');
        $header = readExact($in, SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_HEADERBYTES);
        $state = sodium_crypto_secretstream_xchacha20poly1305_init_pull($header, $key);
        $hash = hash_init('sha256');
        $size = 0;
        $final = false;
        while (true) {
            $lengthBytes = fread($in, 4);
            if ($lengthBytes === '' || $lengthBytes === false) {
                break;
            }
            strlen($lengthBytes) === 4 || fail(5, 'Artifact is truncated.');
            $length = unpack('Nlength', $lengthBytes)['length'];
            if ($final || $length < SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_ABYTES
                || $length > CHUNK + SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_ABYTES) {
                fail(5, 'Invalid frame.');
            }
            $pulled = sodium_crypto_secretstream_xchacha20poly1305_pull($state, readExact($in, $length));
            if ($pulled === false) {
                fail(5, 'Decryption failed: wrong key or damaged artifact.');
            }
            hash_update($hash, $pulled[0]);
            $size += strlen($pulled[0]);
            $final = $pulled[1] === SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_FINAL;
        }
        fclose($in);
        $final || fail(5, 'Artifact is truncated (no final frame).');
        $digest = hash_final($hash);
        if ($expectSha !== null && ! hash_equals($expectSha, $digest)) {
            fail(5, 'Plaintext SHA-256 does not match the expected value.');
        }
        echo "OK decrypted and authenticated: {$size} bytes, plaintext sha256 {$digest}\n";
        break;

    default:
        usage();
}
if (isset($key)) {
    sodium_memzero($key);
}
exit(0);
