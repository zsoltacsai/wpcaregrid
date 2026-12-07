<?php

/*
 * Developer check for App\Support\QrCode against reference tools (not run in CI: the runners do not have them).
 *
 *   php scripts/tests/qr-code-reference-check.php
 *
 * Needs qrencode (libqrencode), zbarimg (zbar) and rsvg-convert (librsvg) on PATH. For every version 1–40 it encodes
 * random printable data at and just below the version's capacity and requires the matrix to equal libqrencode's
 * (`qrencode -l M -8`, with libqrencode's own mask); then it renders SVGs, rasterises them and requires zbarimg to
 * decode the original data. Prints QR_REFERENCE=PASS or QR_REFERENCE=FAIL;REASON=... and exits 0 or 1 (2 = tools
 * missing). Uses only synthetic data.
 */

declare(strict_types=1);

use App\Support\QrCode;

require dirname(__DIR__, 2).'/vendor/autoload.php';

foreach (['qrencode', 'zbarimg', 'rsvg-convert'] as $tool) {
    if (trim((string) shell_exec('command -v '.escapeshellarg($tool).' 2>/dev/null')) === '') {
        fwrite(STDOUT, "QR_REFERENCE=UNAVAILABLE;MISSING={$tool}\n");
        exit(2);
    }
}

function fail(string $reason): never
{
    fwrite(STDOUT, "QR_REFERENCE=FAIL;REASON={$reason}\n");
    exit(1);
}

function libqrencodeMatrix(string $data): string
{
    $ascii = (string) shell_exec('printf %s '.escapeshellarg($data).' | qrencode -l M -8 -m 0 -t ASCII -o -');
    $rows = array_values(array_filter(explode("\n", $ascii), fn (string $row) => $row !== ''));

    return implode("\n", array_map(
        fn (string $row) => implode('', array_map(fn (string $pair) => $pair === '##' ? '1' : '0', str_split($row, 2))),
        $rows,
    ));
}

function randomData(int $length): string
{
    $data = '';
    for ($i = 0; $i < $length; $i++) {
        $data .= chr(random_int(48, 122)); // printable, never a leading option dash
    }

    return $data;
}

$compared = 0;
for ($version = 1; $version <= 40; $version++) {
    $countBits = $version <= 9 ? 8 : 16;
    $capacity = intdiv(QrCode::numDataCodewords($version) * 8 - 4 - $countBits, 8);
    if (QrCode::versionFor($capacity) !== $version || ($version < 40 && QrCode::versionFor($capacity + 1) !== $version + 1)) {
        fail("capacity_v{$version}");
    }
    foreach ([$capacity, max(1, $capacity - 3)] as $length) {
        $data = randomData($length);
        $reference = libqrencodeMatrix($data);
        $matched = false;
        for ($mask = 0; $mask < 8 && ! $matched; $mask++) {
            $matched = QrCode::encode($data, $mask)->toMatrixString() === $reference;
        }
        if (! $matched) {
            fail("libqrencode_mismatch_v{$version}_len{$length}");
        }
        $compared++;
    }
}

$dir = sys_get_temp_dir().'/qr-reference-'.bin2hex(random_bytes(6));
mkdir($dir, 0700);
$decoded = 0;
try {
    foreach ([1, 2, 5, 7, 8, 10, 14, 20, 27, 33, 40] as $version) {
        $countBits = $version <= 9 ? 8 : 16;
        $data = randomData(intdiv(QrCode::numDataCodewords($version) * 8 - 4 - $countBits, 8));
        $qr = QrCode::encode($data);
        file_put_contents("{$dir}/{$version}.svg", $qr->toSvg(4, 8 * ($qr->size() + 8)));
        $out = shell_exec('rsvg-convert '.escapeshellarg("{$dir}/{$version}.svg").' -o '.escapeshellarg("{$dir}/{$version}.png")
            .' && zbarimg -q --raw -Sbinary '.escapeshellarg("{$dir}/{$version}.png"));
        if (rtrim((string) $out, "\n") !== $data) {
            fail("zbarimg_decode_v{$version}");
        }
        $decoded++;
    }
} finally {
    array_map('unlink', glob("{$dir}/*") ?: []);
    rmdir($dir);
}

fwrite(STDOUT, "QR_REFERENCE=PASS;LIBQRENCODE_MATCHES={$compared};ZBAR_DECODES={$decoded}\n");
exit(0);
