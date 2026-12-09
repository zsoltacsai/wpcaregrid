<?php

namespace App\Support;

/**
 * Minimal, self-contained QR code encoder (ISO/IEC 18004): byte mode, error correction level M,
 * versions 1–40, standard mask selection. Output is an inline SVG with no external references,
 * so the encoded data (e.g. a TOTP provisioning URI) never leaves the server.
 *
 * The algorithm follows the public reference design by Project Nayuki (MIT); the tables are the
 * standard ones for level M. Tests compare the output module-for-module with libqrencode.
 */
final class QrCode
{
    public const MIN_VERSION = 1;

    public const MAX_VERSION = 40;

    /** Format bits of error correction level M. */
    private const ECL_FORMAT_BITS = 0;

    /** Error-correction codewords per block, level M, indexed by version. */
    private const ECC_CODEWORDS_PER_BLOCK = [
        -1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26,
        26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28,
    ];

    /** Number of error-correction blocks, level M, indexed by version. */
    private const NUM_ERROR_CORRECTION_BLOCKS = [
        -1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16,
        17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49,
    ];

    private const PENALTY_N1 = 3;

    private const PENALTY_N2 = 3;

    private const PENALTY_N3 = 40;

    private const PENALTY_N4 = 10;

    private readonly int $size;

    /** @var list<list<bool>> [y][x], true = dark */
    private array $modules = [];

    /** @var list<list<bool>> [y][x], true = function pattern (not data) */
    private array $isFunction = [];

    private int $mask;

    /**
     * @param  list<int>  $dataCodewords
     */
    private function __construct(private readonly int $version, array $dataCodewords, ?int $mask)
    {
        $this->size = $version * 4 + 17;
        $row = array_fill(0, $this->size, false);
        $this->modules = array_fill(0, $this->size, $row);
        $this->isFunction = array_fill(0, $this->size, $row);

        $this->drawFunctionPatterns();
        $this->drawCodewords($this->addEccAndInterleave($dataCodewords));

        if ($mask === null) {
            $best = 0;
            $minPenalty = PHP_INT_MAX;
            for ($candidate = 0; $candidate < 8; $candidate++) {
                $this->applyMask($candidate);
                $this->drawFormatBits($candidate);
                $penalty = $this->penaltyScore();
                if ($penalty < $minPenalty) {
                    $best = $candidate;
                    $minPenalty = $penalty;
                }
                $this->applyMask($candidate); // XOR again: undo
            }
            $mask = $best;
        }
        $this->mask = $mask;
        $this->applyMask($mask);
        $this->drawFormatBits($mask);
        $this->isFunction = [];
    }

    /**
     * Encodes the bytes of $data in byte mode at level M, in the smallest version that fits.
     *
     * @param  int|null  $mask  0–7 to force a mask pattern (tests); null selects the lowest-penalty mask
     *
     * @throws \InvalidArgumentException when the data is too long or the mask is invalid
     */
    public static function encode(string $data, ?int $mask = null): self
    {
        if ($mask !== null && ($mask < 0 || $mask > 7)) {
            throw new \InvalidArgumentException('Invalid QR mask.');
        }
        $length = strlen($data);
        $version = self::versionFor($length) ?? throw new \InvalidArgumentException('Data too long for a QR code.');
        $capacityBits = self::numDataCodewords($version) * 8;
        $countBits = $version <= 9 ? 8 : 16;

        $bits = [];
        self::appendBits($bits, 0b0100, 4); // byte mode
        self::appendBits($bits, $length, $countBits);
        for ($i = 0; $i < $length; $i++) {
            self::appendBits($bits, ord($data[$i]), 8);
        }
        self::appendBits($bits, 0, min(4, $capacityBits - count($bits))); // terminator
        self::appendBits($bits, 0, (8 - count($bits) % 8) % 8);
        for ($pad = 0xEC; count($bits) < $capacityBits; $pad ^= 0xEC ^ 0x11) {
            self::appendBits($bits, $pad, 8);
        }

        $codewords = [];
        foreach (array_chunk($bits, 8) as $byte) {
            $value = 0;
            foreach ($byte as $bit) {
                $value = ($value << 1) | $bit;
            }
            $codewords[] = $value;
        }

        return new self($version, $codewords, $mask);
    }

    /** The smallest version that holds $length bytes in byte mode at level M, or null when none does. */
    public static function versionFor(int $length): ?int
    {
        for ($version = self::MIN_VERSION; $version <= self::MAX_VERSION; $version++) {
            $countBits = $version <= 9 ? 8 : 16;
            if ($length >= 0 && $length < (1 << $countBits) && 4 + $countBits + 8 * $length <= self::numDataCodewords($version) * 8) {
                return $version;
            }
        }

        return null;
    }

    public function version(): int
    {
        return $this->version;
    }

    public function size(): int
    {
        return $this->size;
    }

    public function mask(): int
    {
        return $this->mask;
    }

    /** True for a dark module; coordinates outside the symbol are light. */
    public function module(int $x, int $y): bool
    {
        return $x >= 0 && $x < $this->size && $y >= 0 && $y < $this->size && $this->modules[$y][$x];
    }

    /** One string per row, '1' = dark, '0' = light (no quiet zone). */
    public function toMatrixString(): string
    {
        $rows = [];
        foreach ($this->modules as $row) {
            $rows[] = implode('', array_map(fn (bool $dark) => $dark ? '1' : '0', $row));
        }

        return implode("\n", $rows);
    }

    /**
     * Inline SVG: one path, a light background including the quiet zone, no scripts, links or external
     * resources. $label becomes the accessible name (escaped).
     */
    public function toSvg(int $border = 4, int $pixels = 200, string $label = 'QR code', string $dark = '#17212B', string $light = '#FFFFFF'): string
    {
        if ($border < 0 || $pixels < 1 || preg_match('/^#[0-9A-Fa-f]{6}$/D', $dark) !== 1 || preg_match('/^#[0-9A-Fa-f]{6}$/D', $light) !== 1) {
            throw new \InvalidArgumentException('Invalid QR rendering options.');
        }
        $extent = $this->size + 2 * $border;
        $path = '';
        for ($y = 0; $y < $this->size; $y++) {
            for ($x = 0; $x < $this->size; $x++) {
                if ($this->modules[$y][$x]) {
                    $path .= 'M'.($x + $border).' '.($y + $border).'h1v1h-1z';
                }
            }
        }
        $label = htmlspecialchars($label, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');

        return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 '.$extent.' '.$extent.'"'
            .' width="'.$pixels.'" height="'.$pixels.'" role="img" aria-label="'.$label.'" shape-rendering="crispEdges">'
            .'<rect width="'.$extent.'" height="'.$extent.'" fill="'.$light.'"/>'
            .'<path d="'.$path.'" fill="'.$dark.'"/>'
            .'</svg>';
    }

    /** Data modules (all modules minus function patterns and format/version information). */
    public static function numRawDataModules(int $version): int
    {
        $result = (16 * $version + 128) * $version + 64;
        if ($version >= 2) {
            $numAlign = intdiv($version, 7) + 2;
            $result -= (25 * $numAlign - 10) * $numAlign - 55;
            if ($version >= 7) {
                $result -= 36;
            }
        }

        return $result;
    }

    /** Data codewords (excluding error correction) at level M. */
    public static function numDataCodewords(int $version): int
    {
        return intdiv(self::numRawDataModules($version), 8)
            - self::ECC_CODEWORDS_PER_BLOCK[$version] * self::NUM_ERROR_CORRECTION_BLOCKS[$version];
    }

    /** @return list<int> centre coordinates of the alignment patterns */
    public static function alignmentPatternPositions(int $version): array
    {
        if ($version === 1) {
            return [];
        }
        $numAlign = intdiv($version, 7) + 2;
        $step = intdiv($version * 8 + $numAlign * 3 + 5, $numAlign * 4 - 4) * 2;
        $result = [6];
        for ($pos = $version * 4 + 17 - 7; count($result) < $numAlign; $pos -= $step) {
            array_splice($result, 1, 0, [$pos]);
        }

        return $result;
    }

    /** @param  list<int>  $bits */
    private static function appendBits(array &$bits, int $value, int $length): void
    {
        for ($i = $length - 1; $i >= 0; $i--) {
            $bits[] = ($value >> $i) & 1;
        }
    }

    private function drawFunctionPatterns(): void
    {
        for ($i = 0; $i < $this->size; $i++) {
            $this->setFunctionModule(6, $i, $i % 2 === 0);
            $this->setFunctionModule($i, 6, $i % 2 === 0);
        }
        $this->drawFinderPattern(3, 3);
        $this->drawFinderPattern($this->size - 4, 3);
        $this->drawFinderPattern(3, $this->size - 4);

        $positions = self::alignmentPatternPositions($this->version);
        $count = count($positions);
        for ($i = 0; $i < $count; $i++) {
            for ($j = 0; $j < $count; $j++) {
                if (($i === 0 && $j === 0) || ($i === 0 && $j === $count - 1) || ($i === $count - 1 && $j === 0)) {
                    continue; // overlaps a finder pattern
                }
                $this->drawAlignmentPattern($positions[$i], $positions[$j]);
            }
        }

        $this->drawFormatBits(0); // reserves the area; overwritten after masking
        $this->drawVersion();
    }

    private function drawFormatBits(int $mask): void
    {
        $data = self::ECL_FORMAT_BITS << 3 | $mask;
        $rem = $data;
        for ($i = 0; $i < 10; $i++) {
            $rem = ($rem << 1) ^ (($rem >> 9) * 0x537);
        }
        $bits = ($data << 10 | $rem) ^ 0x5412;

        for ($i = 0; $i <= 5; $i++) {
            $this->setFunctionModule(8, $i, self::bit($bits, $i));
        }
        $this->setFunctionModule(8, 7, self::bit($bits, 6));
        $this->setFunctionModule(8, 8, self::bit($bits, 7));
        $this->setFunctionModule(7, 8, self::bit($bits, 8));
        for ($i = 9; $i < 15; $i++) {
            $this->setFunctionModule(14 - $i, 8, self::bit($bits, $i));
        }

        for ($i = 0; $i < 8; $i++) {
            $this->setFunctionModule($this->size - 1 - $i, 8, self::bit($bits, $i));
        }
        for ($i = 8; $i < 15; $i++) {
            $this->setFunctionModule(8, $this->size - 15 + $i, self::bit($bits, $i));
        }
        $this->setFunctionModule(8, $this->size - 8, true); // always dark
    }

    private function drawVersion(): void
    {
        if ($this->version < 7) {
            return;
        }
        $rem = $this->version;
        for ($i = 0; $i < 12; $i++) {
            $rem = ($rem << 1) ^ (($rem >> 11) * 0x1F25);
        }
        $bits = $this->version << 12 | $rem;
        for ($i = 0; $i < 18; $i++) {
            $dark = self::bit($bits, $i);
            $a = $this->size - 11 + $i % 3;
            $b = intdiv($i, 3);
            $this->setFunctionModule($a, $b, $dark);
            $this->setFunctionModule($b, $a, $dark);
        }
    }

    private function drawFinderPattern(int $x, int $y): void
    {
        for ($dy = -4; $dy <= 4; $dy++) {
            for ($dx = -4; $dx <= 4; $dx++) {
                $distance = max(abs($dx), abs($dy));
                $xx = $x + $dx;
                $yy = $y + $dy;
                if ($xx >= 0 && $xx < $this->size && $yy >= 0 && $yy < $this->size) {
                    $this->setFunctionModule($xx, $yy, $distance !== 2 && $distance !== 4);
                }
            }
        }
    }

    private function drawAlignmentPattern(int $x, int $y): void
    {
        for ($dy = -2; $dy <= 2; $dy++) {
            for ($dx = -2; $dx <= 2; $dx++) {
                $this->setFunctionModule($x + $dx, $y + $dy, max(abs($dx), abs($dy)) !== 1);
            }
        }
    }

    private function setFunctionModule(int $x, int $y, bool $dark): void
    {
        $this->modules[$y][$x] = $dark;
        $this->isFunction[$y][$x] = true;
    }

    /**
     * Splits the data into blocks, appends Reed–Solomon error correction to each and interleaves them.
     *
     * @param  list<int>  $data
     * @return list<int>
     */
    private function addEccAndInterleave(array $data): array
    {
        $numBlocks = self::NUM_ERROR_CORRECTION_BLOCKS[$this->version];
        $blockEccLen = self::ECC_CODEWORDS_PER_BLOCK[$this->version];
        $rawCodewords = intdiv(self::numRawDataModules($this->version), 8);
        $numShortBlocks = $numBlocks - $rawCodewords % $numBlocks;
        $shortBlockLen = intdiv($rawCodewords, $numBlocks);

        $divisor = self::reedSolomonDivisor($blockEccLen);
        $blocks = [];
        $offset = 0;
        for ($i = 0; $i < $numBlocks; $i++) {
            $length = $shortBlockLen - $blockEccLen + ($i < $numShortBlocks ? 0 : 1);
            $block = array_slice($data, $offset, $length);
            $offset += $length;
            $ecc = self::reedSolomonRemainder($block, $divisor);
            if ($i < $numShortBlocks) {
                $block[] = 0; // placeholder, skipped when interleaving
            }
            $blocks[] = array_merge($block, $ecc);
        }

        $result = [];
        $blockLength = count($blocks[0]);
        for ($i = 0; $i < $blockLength; $i++) {
            foreach ($blocks as $j => $block) {
                if ($i !== $shortBlockLen - $blockEccLen || $j >= $numShortBlocks) {
                    $result[] = $block[$i];
                }
            }
        }

        return $result;
    }

    /** @param  list<int>  $data */
    private function drawCodewords(array $data): void
    {
        $total = count($data) * 8;
        $i = 0;
        for ($right = $this->size - 1; $right >= 1; $right -= 2) {
            if ($right === 6) {
                $right = 5; // skip the vertical timing pattern
            }
            $upward = (($right + 1) & 2) === 0;
            for ($vert = 0; $vert < $this->size; $vert++) {
                $y = $upward ? $this->size - 1 - $vert : $vert;
                for ($j = 0; $j < 2; $j++) {
                    $x = $right - $j;
                    if (! $this->isFunction[$y][$x] && $i < $total) {
                        $this->modules[$y][$x] = self::bit($data[$i >> 3], 7 - ($i & 7));
                        $i++;
                    }
                    // Remainder bits stay light.
                }
            }
        }
    }

    private function applyMask(int $mask): void
    {
        for ($y = 0; $y < $this->size; $y++) {
            for ($x = 0; $x < $this->size; $x++) {
                if ($this->isFunction[$y][$x]) {
                    continue;
                }
                $invert = match ($mask) {
                    0 => ($x + $y) % 2 === 0,
                    1 => $y % 2 === 0,
                    2 => $x % 3 === 0,
                    3 => ($x + $y) % 3 === 0,
                    4 => (intdiv($x, 3) + intdiv($y, 2)) % 2 === 0,
                    5 => $x * $y % 2 + $x * $y % 3 === 0,
                    6 => ($x * $y % 2 + $x * $y % 3) % 2 === 0,
                    7 => (($x + $y) % 2 + $x * $y % 3) % 2 === 0,
                };
                if ($invert) {
                    $this->modules[$y][$x] = ! $this->modules[$y][$x];
                }
            }
        }
    }

    private function penaltyScore(): int
    {
        $result = 0;
        $size = $this->size;

        for ($pass = 0; $pass < 2; $pass++) { // 0 = rows, 1 = columns
            for ($a = 0; $a < $size; $a++) {
                $runColor = false;
                $run = 0;
                $history = [0, 0, 0, 0, 0, 0, 0];
                for ($b = 0; $b < $size; $b++) {
                    $color = $pass === 0 ? $this->modules[$a][$b] : $this->modules[$b][$a];
                    if ($color === $runColor) {
                        $run++;
                        if ($run === 5) {
                            $result += self::PENALTY_N1;
                        } elseif ($run > 5) {
                            $result++;
                        }
                    } else {
                        $this->finderPenaltyAddHistory($run, $history);
                        if (! $runColor) {
                            $result += $this->finderPenaltyCountPatterns($history) * self::PENALTY_N3;
                        }
                        $runColor = $color;
                        $run = 1;
                    }
                }
                $result += $this->finderPenaltyTerminateAndCount($runColor, $run, $history) * self::PENALTY_N3;
            }
        }

        for ($y = 0; $y < $size - 1; $y++) {
            for ($x = 0; $x < $size - 1; $x++) {
                $color = $this->modules[$y][$x];
                if ($color === $this->modules[$y][$x + 1] && $color === $this->modules[$y + 1][$x] && $color === $this->modules[$y + 1][$x + 1]) {
                    $result += self::PENALTY_N2;
                }
            }
        }

        $dark = 0;
        foreach ($this->modules as $row) {
            foreach ($row as $module) {
                $dark += $module ? 1 : 0;
            }
        }
        $total = $size * $size;
        $k = (int) ceil(abs($dark * 20 - $total * 10) / $total) - 1;
        $result += $k * self::PENALTY_N4;

        return $result;
    }

    /** @param  list<int>  $history */
    private function finderPenaltyCountPatterns(array $history): int
    {
        $n = $history[1];
        $core = $n > 0 && $history[2] === $n && $history[3] === $n * 3 && $history[4] === $n && $history[5] === $n;

        return ($core && $history[0] >= $n * 4 && $history[6] >= $n ? 1 : 0)
            + ($core && $history[6] >= $n * 4 && $history[0] >= $n ? 1 : 0);
    }

    /** @param  list<int>  $history */
    private function finderPenaltyTerminateAndCount(bool $runColor, int $run, array &$history): int
    {
        if ($runColor) {
            $this->finderPenaltyAddHistory($run, $history);
            $run = 0;
        }
        $run += $this->size; // light border after the last run
        $this->finderPenaltyAddHistory($run, $history);

        return $this->finderPenaltyCountPatterns($history);
    }

    /** @param  list<int>  $history */
    private function finderPenaltyAddHistory(int $run, array &$history): void
    {
        if ($history[0] === 0) {
            $run += $this->size; // light border before the first run
        }
        array_pop($history);
        array_unshift($history, $run);
    }

    /** @return list<int> */
    private static function reedSolomonDivisor(int $degree): array
    {
        $result = array_fill(0, $degree, 0);
        $result[$degree - 1] = 1;
        $root = 1;
        for ($i = 0; $i < $degree; $i++) {
            for ($j = 0; $j < $degree; $j++) {
                $result[$j] = self::gfMultiply($result[$j], $root);
                if ($j + 1 < $degree) {
                    $result[$j] ^= $result[$j + 1];
                }
            }
            $root = self::gfMultiply($root, 0x02);
        }

        return $result;
    }

    /**
     * @param  list<int>  $data
     * @param  list<int>  $divisor
     * @return list<int>
     */
    private static function reedSolomonRemainder(array $data, array $divisor): array
    {
        $result = array_fill(0, count($divisor), 0);
        foreach ($data as $byte) {
            $factor = $byte ^ array_shift($result);
            $result[] = 0;
            foreach ($divisor as $i => $coefficient) {
                $result[$i] ^= self::gfMultiply($coefficient, $factor);
            }
        }

        return $result;
    }

    /** Multiplication in GF(2^8) modulo x^8 + x^4 + x^3 + x^2 + 1. */
    private static function gfMultiply(int $x, int $y): int
    {
        $z = 0;
        for ($i = 7; $i >= 0; $i--) {
            $z = ($z << 1) ^ (($z >> 7) * 0x11D);
            $z ^= (($y >> $i) & 1) * $x;
        }

        return $z;
    }

    private static function bit(int $value, int $index): bool
    {
        return (($value >> $index) & 1) !== 0;
    }
}
