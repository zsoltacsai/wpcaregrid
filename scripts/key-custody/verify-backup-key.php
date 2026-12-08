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
 *   app-key <file>                             Laravel APP_KEY: a file holding the line
 *                                              `APP_KEY=base64:...` or just `base64:...`
 *                                              (32 raw bytes after decoding)
 *   platform-artifact <keyring.json> <key-id> <artifact-file> [--expect-sha256 hex]
 *                                              decrypts a platform DB backup
 *                                              artifact in memory-bounded chunks
 *                                              and prints only size + SHA-256 of
 *                                              the plaintext (no file written)
 *
 * All key files, outputs and artifacts must be ABSOLUTE paths outside this repository / any
 * Git work tree (refused with exit 3 otherwise).
 *
 * Optional on sse-c / keyring: --expect-kcv <12 hex>.
 * Exit codes: 0 ok; 2 usage; 3 file problem/permissions; 4 invalid key format;
 *             5 KCV/hash mismatch or decryption/authentication failure.
 */
const MAGIC = "WPCG-PLATFORM-BACKUP\x01\n";
const CHUNK = 1048576;

function fail(int $code, string $message): never
{
    foreach (['key', 'hex'] as $name) {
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
    if (preg_match('#(?:\A|[\\/])\.\.(?:[\\/]|\z)#', $path) === 1) {
        fail(3, 'Paths with ".." segments are refused; give the resolved absolute path.');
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

function usage(): never
{
    fail(2, 'Usage: php verify-backup-key.php sse-c|sse-c-raw|keyring|app-key|platform-artifact ... (see header of this file)');
}

function readSecretFile(string $file, int $max = 65536): string
{
    requireOutsideRepo($file);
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

    case 'app-key':
        count($positional) === 1 || usage();
        $line = trim(readSecretFile($positional[0], 512));
        $line = preg_replace('/\AAPP_KEY=/', '', $line);
        if (! is_string($line) || ! str_starts_with($line, 'base64:')) {
            fail(4, 'APP_KEY file must contain "base64:<key>" (optionally as APP_KEY=base64:<key>).');
        }
        $key = base64_decode(substr($line, 7), true);
        if (! is_string($key) || strlen($key) !== 32) {
            fail(4, 'APP_KEY is not base64 of exactly 32 bytes (AES-256).');
        }
        checkKcv($key, $expectKcv);
        echo 'OK APP_KEY format valid (32 bytes); KCV '.kcv($key)."\n";
        break;

    case 'sse-c-raw':
        count($positional) === 2 || usage();
        $key = hexKey($positional[0]);
        requireOutsideRepo($positional[1], true);
        umask(0077);
        $out = @fopen($positional[1], 'x');
        $out !== false || fail(3, 'Output file must not already exist.');
        $written = @fwrite($out, $key);
        $flushed = $written === 32 && @fflush($out);
        $closed = @fclose($out);
        if ($written !== 32 || ! $flushed || ! $closed) {
            @unlink($positional[1]);   // never leave a partial raw key behind
            fail(3, 'Could not write the raw key file completely.');
        }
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
        requireOutsideRepo($positional[2]);   // absolute, no '..' segments, not inside a Git work tree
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
