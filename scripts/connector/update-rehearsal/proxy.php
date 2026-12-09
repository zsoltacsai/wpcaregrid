<?php

/**
 * Fixture only: a loopback man-in-the-middle between the WordPress fixture and
 * Laravel, used to rehearse client-side refusals with HONEST server metadata.
 * It forwards every request to Laravel and, depending on the first line of
 * $REHEARSAL_DIR/proxy-mode, alters the response:
 *   pass            unchanged
 *   tamper-zip      flip one byte of the ZIP body (same length)
 *   truncate-zip    drop the last 1000 bytes of the ZIP body
 *   oversize-zip    append 10 bytes to the ZIP body
 *   wrong-key-sig   re-sign the release metadata with proxy-wrongkey.key
 *   strip-sig       remove the signature member from the release metadata
 *   bad-size        declare a different size_bytes in the release metadata
 *   redirect-host   point download_url at another host
 *   http-url        point download_url at http://
 */
$dir = getenv('REHEARSAL_DIR');
$mode = trim((string) @file_get_contents($dir.'/proxy-mode')) ?: 'pass';
$path = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
$upstream = 'http://127.0.0.1:8317'.$_SERVER['REQUEST_URI'];
$headers = [];
foreach (getallheaders() as $name => $value) {
    if (! in_array(strtolower($name), ['host', 'connection', 'content-length', 'accept-encoding'], true)) {
        $headers[] = "{$name}: {$value}";
    }
}
$context = stream_context_create(['http' => [
    'method' => $_SERVER['REQUEST_METHOD'], 'header' => implode("\r\n", $headers), 'ignore_errors' => true,
    'content' => file_get_contents('php://input'), 'follow_location' => 0,
]]);
$body = file_get_contents($upstream, false, $context);
$status = 502;
foreach ($http_response_header ?? [] as $line) {
    if (preg_match('#^HTTP/\S+ (\d{3})#', $line, $m)) {
        $status = (int) $m[1];
    } elseif (! preg_match('/^(transfer-encoding|connection|content-length):/i', $line)) {
        header($line, false);
    }
}
http_response_code($status);

if ($status === 200 && str_ends_with($path, '/connector/release')) {
    $data = json_decode((string) $body, true);
    $release = $data['release'] ?? null;
    if (is_array($release)) {
        if ($mode === 'wrong-key-sig') {
            $key = base64_decode(trim((string) file_get_contents($dir.'/proxy-wrongkey.key')), true);
            $release['signature'] = base64_encode(sodium_crypto_sign_detached(
                "wpcaregrid-connector\n{$release['version']}\n{$release['sha256']}\n{$release['size_bytes']}", $key));
        } elseif ($mode === 'strip-sig') {
            unset($release['signature']);
        } elseif ($mode === 'bad-size') {
            $release['size_bytes'] += 1;
        } elseif ($mode === 'redirect-host') {
            $release['download_url'] = preg_replace('#^https://[^/]+#', 'https://evil.invalid:8443', $release['download_url']);
        } elseif ($mode === 'http-url') {
            $release['download_url'] = preg_replace('#^https:#', 'http:', $release['download_url']);
        }
        $data['release'] = $release;
        $body = json_encode($data, JSON_UNESCAPED_SLASHES);
    }
} elseif ($status === 200 && preg_match('#/connector/release/[^/]+/[^/]+$#', $path)) {
    if ($mode === 'tamper-zip') {
        $body[intdiv(strlen($body), 2)] = chr(ord($body[intdiv(strlen($body), 2)]) ^ 0x01);
    } elseif ($mode === 'truncate-zip') {
        $body = substr($body, 0, -1000);
    } elseif ($mode === 'oversize-zip') {
        $body .= str_repeat('x', 10);
    }
}
header('Content-Length: '.strlen((string) $body));
echo $body;
