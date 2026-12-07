<?php

namespace Tests\Unit;

use App\Support\QrCode;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;

/**
 * The self-contained QR encoder used for the staff MFA setup page. Reference matrices were produced
 * with libqrencode 4 (`qrencode -l M -8 -m 0 -t ASCII`); the decoder round trip uses zbarimg when the
 * machine has it.
 */
class QrCodeTest extends TestCase
{
    private const OTPAUTH = 'otpauth://totp/WP%20CareGrid%3Aowner%40example.com?secret=JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP&issuer=WP%20CareGrid&algorithm=SHA1&digits=6&period=30';

    /** Standard 15-bit format information for level M, masks 0–7 (MSB first). */
    private const FORMAT_M = [
        '101010000010010', '101000100100101', '101111001111100', '101101101001011',
        '100010111111001', '100000011001110', '100111110010111', '100101010100000',
    ];

    /** Maximum byte-mode payload at level M, versions 1–40 (ISO/IEC 18004 table 7). */
    private const BYTE_CAPACITY_M = [
        14, 26, 42, 62, 84, 106, 122, 152, 180, 213, 251, 287, 331, 362, 412, 450, 504, 560, 624, 666,
        711, 779, 857, 911, 997, 1059, 1125, 1190, 1264, 1370, 1452, 1538, 1628, 1722, 1809, 1911, 1989, 2099, 2213, 2331,
    ];

    public function test_version_1_matches_the_libqrencode_matrix_exactly(): void
    {
        $expected = implode("\n", [
            '111111100110001111111',
            '100000100110001000001',
            '101110100100101011101',
            '101110100011001011101',
            '101110100110101011101',
            '100000101001101000001',
            '111111101010101111111',
            '000000000001100000000',
            '100101101100010100000',
            '001011000010001000011',
            '000110111100110001101',
            '111011001001000001011',
            '011010110010101010000',
            '000000001101000110101',
            '111111100010010101110',
            '100000101011110110000',
            '101110100001001110001',
            '101110101101000101111',
            '101110100110100010101',
            '100000100110011000000',
            '111111101111100101010',
        ]);

        $qr = QrCode::encode('hello', 7);

        $this->assertSame(1, $qr->version());
        $this->assertSame(21, $qr->size());
        $this->assertSame($expected, $qr->toMatrixString());
    }

    /** @return array<string, array{string, int, int, string}> data, version, libqrencode mask, sha256 of its matrix */
    public static function referenceVectors(): array
    {
        return [
            'v2 url' => ['https://example.com/', 2, 1, 'e2ca213a2056b251ae59c19f5fcec564af7c64f3e0452ae78d5227dc460b55b1'],
            'v8 otpauth' => [self::OTPAUTH, 8, 3, 'c73ba67f44cafdd2ea12165fae99d52b2a7cb7c67e820765cb404ae61c50dc38'],
            'v11 digits' => [str_repeat('0123456789', 25), 11, 2, '0c013a1753fd815907d8c903fa6626c49a9722f42790a049035c42e1049e1eeb'],
            'v29 text' => [str_repeat('WP CareGrid ', 100), 29, 4, '7786ed85f59f6e63512f7fc07035078a1fbd76c8c1bf9abdb69a29a050aecee3'],
            'v40 full' => [str_repeat('abcdefghijklmnopqrstuvwxyz', 89).'abcdefghijklmnopq', 40, 2, '165f4405f00e996cdf28d8f04524bae91fc478af293d80cf3ce228cab4b2251c'],
        ];
    }

    #[DataProvider('referenceVectors')]
    public function test_larger_versions_match_libqrencode_module_for_module(string $data, int $version, int $mask, string $sha256): void
    {
        $qr = QrCode::encode($data, $mask);

        $this->assertSame($version, $qr->version());
        $this->assertSame($version * 4 + 17, $qr->size());
        $this->assertSame($sha256, hash('sha256', $qr->toMatrixString()));
    }

    public function test_the_automatic_mask_of_a_provisioning_uri_is_a_valid_symbol(): void
    {
        $qr = QrCode::encode(self::OTPAUTH);

        // libqrencode picks the same mask for this input.
        $this->assertSame(3, $qr->mask());
        $this->assertSame('c73ba67f44cafdd2ea12165fae99d52b2a7cb7c67e820765cb404ae61c50dc38', hash('sha256', $qr->toMatrixString()));
    }

    public function test_capacity_matches_the_standard_table_and_selects_the_smallest_version(): void
    {
        foreach (self::BYTE_CAPACITY_M as $index => $capacity) {
            $version = $index + 1;
            $this->assertSame($version, QrCode::versionFor($capacity), "capacity of version {$version}");
            $this->assertSame($version === 40 ? null : $version + 1, QrCode::versionFor($capacity + 1), "overflow of version {$version}");
        }
        $this->assertSame(1, QrCode::encode('')->version());
        foreach ([1, 9, 10, 26] as $version) {
            $this->assertSame($version, QrCode::encode(str_repeat('a', self::BYTE_CAPACITY_M[$version - 1]))->version());
            $this->assertSame($version + 1, QrCode::encode(str_repeat('a', self::BYTE_CAPACITY_M[$version - 1] + 1))->version());
        }
    }

    public function test_data_beyond_version_40_and_invalid_masks_are_refused(): void
    {
        try {
            QrCode::encode(str_repeat('a', 2332));
            $this->fail('Too long data was encoded.');
        } catch (\InvalidArgumentException) {
            $this->addToAssertionCount(1);
        }
        foreach ([-1, 8] as $mask) {
            try {
                QrCode::encode('x', $mask);
                $this->fail("Mask {$mask} was accepted.");
            } catch (\InvalidArgumentException) {
                $this->addToAssertionCount(1);
            }
        }
    }

    public function test_function_patterns_format_and_version_information_are_in_place(): void
    {
        foreach ([1, 2, 6, 7, 14, 21, 32, 40] as $version) {
            $qr = QrCode::encode(str_repeat('b', self::BYTE_CAPACITY_M[$version - 1]));
            $size = $qr->size();
            $this->assertSame($version, $qr->version());

            foreach ([[3, 3], [$size - 4, 3], [3, $size - 4]] as [$cx, $cy]) {
                for ($dy = -4; $dy <= 4; $dy++) {
                    for ($dx = -4; $dx <= 4; $dx++) {
                        $x = $cx + $dx;
                        $y = $cy + $dy;
                        if ($x < 0 || $y < 0 || $x >= $size || $y >= $size) {
                            continue;
                        }
                        $ring = max(abs($dx), abs($dy));
                        $this->assertSame($ring !== 2 && $ring !== 4, $qr->module($x, $y), "finder v{$version} ({$x},{$y})");
                    }
                }
            }
            for ($i = 8; $i < $size - 8; $i++) {
                $this->assertSame($i % 2 === 0, $qr->module($i, 6), "timing row v{$version}");
                $this->assertSame($i % 2 === 0, $qr->module(6, $i), "timing column v{$version}");
            }
            $this->assertTrue($qr->module(8, $size - 8), 'dark module');

            $first = 0;
            $second = 0;
            for ($i = 0; $i < 15; $i++) {
                [$x1, $y1] = match (true) {
                    $i <= 5 => [8, $i],
                    $i === 6 => [8, 7],
                    $i === 7 => [8, 8],
                    $i === 8 => [7, 8],
                    default => [14 - $i, 8],
                };
                [$x2, $y2] = $i < 8 ? [$size - 1 - $i, 8] : [8, $size - 15 + $i];
                $first |= ($qr->module($x1, $y1) ? 1 : 0) << $i;
                $second |= ($qr->module($x2, $y2) ? 1 : 0) << $i;
            }
            $this->assertSame($first, $second, 'both format copies agree');
            $this->assertSame(self::FORMAT_M[$qr->mask()], str_pad(decbin($first), 15, '0', STR_PAD_LEFT), "format bits v{$version}");

            if ($version >= 7) {
                $topRight = 0;
                $bottomLeft = 0;
                for ($i = 0; $i < 18; $i++) {
                    $a = $size - 11 + $i % 3;
                    $b = intdiv($i, 3);
                    $topRight |= ($qr->module($a, $b) ? 1 : 0) << $i;
                    $bottomLeft |= ($qr->module($b, $a) ? 1 : 0) << $i;
                }
                $this->assertSame($topRight, $bottomLeft);
                $this->assertSame($version, $topRight >> 12, "version information v{$version}");
            }
        }
        $this->assertSame([6, 30, 58, 86, 114, 142, 170], QrCode::alignmentPatternPositions(40));
        $this->assertSame([6, 34, 60, 86, 112, 138], QrCode::alignmentPatternPositions(32));
        $this->assertSame([], QrCode::alignmentPatternPositions(1));
    }

    public function test_known_version_information_words(): void
    {
        // ISO/IEC 18004 annex D: version 7 = 000111110010010100, version 40 = 101000110001101001.
        foreach ([7 => '000111110010010100', 40 => '101000110001101001'] as $version => $word) {
            $qr = QrCode::encode(str_repeat('c', self::BYTE_CAPACITY_M[$version - 1]));
            $bits = 0;
            for ($i = 0; $i < 18; $i++) {
                $bits |= ($qr->module($qr->size() - 11 + $i % 3, intdiv($i, 3)) ? 1 : 0) << $i;
            }
            $this->assertSame($word, str_pad(decbin($bits), 18, '0', STR_PAD_LEFT));
        }
    }

    public function test_the_svg_is_self_contained_and_draws_exactly_the_dark_modules(): void
    {
        $qr = QrCode::encode(self::OTPAUTH);
        $svg = $qr->toSvg(4, 200, 'Label with "quotes" & <tags>');

        $xml = simplexml_load_string($svg);
        $this->assertNotFalse($xml, 'well-formed XML');
        $this->assertSame('svg', $xml->getName());
        $extent = $qr->size() + 8;
        $this->assertSame("0 0 {$extent} {$extent}", (string) $xml['viewBox']);
        $this->assertSame('Label with "quotes" & <tags>', (string) $xml['aria-label']);
        $this->assertSame('img', (string) $xml['role']);

        $names = [];
        foreach ($xml->children() as $child) {
            $names[] = $child->getName();
        }
        $this->assertSame(['rect', 'path'], $names);

        // Nothing that could load or run anything: the only URL is the SVG namespace.
        $this->assertSame(1, substr_count($svg, 'http'));
        $this->assertStringContainsString('xmlns="http://www.w3.org/2000/svg"', $svg);
        foreach (['<script', 'href', '<image', '<foreignObject', 'url(', 'style', ' on', 'data:'] as $forbidden) {
            $this->assertStringNotContainsStringIgnoringCase($forbidden, $svg);
        }
        $this->assertStringNotContainsString('JBSWY3DP', $svg, 'the encoded data is not present as text');

        $this->assertSame($qr->toMatrixString(), self::matrixFromSvg($svg, $qr->size(), 4));
    }

    public function test_invalid_rendering_options_are_refused(): void
    {
        $qr = QrCode::encode('x');
        foreach ([[-1, 200, '#000000'], [4, 0, '#000000'], [4, 200, 'red'], [4, 200, '#000"/><script>']] as [$border, $pixels, $dark]) {
            try {
                $qr->toSvg($border, $pixels, 'QR', $dark);
                $this->fail('Invalid options accepted.');
            } catch (\InvalidArgumentException) {
                $this->addToAssertionCount(1);
            }
        }
    }

    public function test_a_reference_decoder_reads_the_svg_back(): void
    {
        $zbar = trim((string) shell_exec('command -v zbarimg 2>/dev/null'));
        $rsvg = trim((string) shell_exec('command -v rsvg-convert 2>/dev/null'));
        if ($zbar === '' || $rsvg === '') {
            $this->markTestSkipped('zbarimg and rsvg-convert are not installed (decoder round trip runs where they are).');
        }
        $dir = sys_get_temp_dir().'/qr-'.bin2hex(random_bytes(6));
        mkdir($dir);
        try {
            foreach ([self::OTPAUTH, 'hello', str_repeat('WP CareGrid ', 100)] as $i => $data) {
                $qr = QrCode::encode($data);
                file_put_contents("{$dir}/{$i}.svg", $qr->toSvg(4, 8 * ($qr->size() + 8)));
                $decoded = shell_exec(escapeshellarg($rsvg).' '.escapeshellarg("{$dir}/{$i}.svg").' -o '.escapeshellarg("{$dir}/{$i}.png")
                    .' && '.escapeshellarg($zbar).' -q --raw -Sbinary '.escapeshellarg("{$dir}/{$i}.png"));
                $this->assertSame($data, rtrim((string) $decoded, "\n"));
            }
        } finally {
            array_map('unlink', glob("{$dir}/*") ?: []);
            rmdir($dir);
        }
    }

    /** Rebuilds the module matrix from the path of an SVG produced by toSvg(). */
    public static function matrixFromSvg(string $svg, int $size, int $border): string
    {
        preg_match('~<path d="([^"]*)"~', $svg, $match);
        $rows = array_fill(0, $size, str_repeat('0', $size));
        preg_match_all('~M(\d+) (\d+)h1v1h-1z~', $match[1] ?? '', $cells, PREG_SET_ORDER);
        foreach ($cells as [, $x, $y]) {
            $rows[(int) $y - $border][(int) $x - $border] = '1';
        }
        // The path consists of nothing but those cells.
        $rebuilt = implode('', array_map(fn (array $cell) => $cell[0], $cells));
        if ($rebuilt !== ($match[1] ?? null)) {
            return 'unexpected path data';
        }

        return implode("\n", $rows);
    }
}
