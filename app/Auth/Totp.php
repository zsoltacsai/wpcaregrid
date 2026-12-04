<?php

namespace App\Auth;

/**
 * RFC 6238 time-based one-time passwords (HMAC-SHA1, 6 digits, 30 s), RFC 4648 base32.
 * Secrets are never logged or returned by anything except enrolment.
 */
final class Totp
{
    public const PERIOD = 30;

    public const DIGITS = 6;

    private const ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';

    public static function generateSecret(): string
    {
        return self::base32Encode(random_bytes(20));
    }

    public static function base32Encode(string $bytes): string
    {
        $bits = '';
        foreach (str_split($bytes) as $char) {
            $bits .= str_pad(decbin(ord($char)), 8, '0', STR_PAD_LEFT);
        }
        $out = '';
        foreach (str_split($bits, 5) as $chunk) {
            $out .= self::ALPHABET[bindec(str_pad($chunk, 5, '0'))];
        }

        return $out;
    }

    public static function base32Decode(string $secret): ?string
    {
        $secret = strtoupper(str_replace([' ', '-'], '', $secret));
        if ($secret === '' || preg_match('/^[A-Z2-7]+$/D', $secret) !== 1) {
            return null;
        }
        $bits = '';
        foreach (str_split($secret) as $char) {
            $bits .= str_pad(decbin(strpos(self::ALPHABET, $char)), 5, '0', STR_PAD_LEFT);
        }
        $out = '';
        foreach (str_split($bits, 8) as $byte) {
            if (strlen($byte) === 8) {
                $out .= chr(bindec($byte));
            }
        }

        return $out;
    }

    public static function step(int $timestamp): int
    {
        return intdiv($timestamp, self::PERIOD);
    }

    public static function code(string $secret, int $step): string
    {
        $key = self::base32Decode($secret);
        if ($key === null || $step < 0) {
            throw new \InvalidArgumentException('Invalid TOTP input.');
        }
        $hash = hash_hmac('sha1', pack('J', $step), $key, true);
        $offset = ord($hash[19]) & 0x0F;
        $value = ((ord($hash[$offset]) & 0x7F) << 24)
            | (ord($hash[$offset + 1]) << 16)
            | (ord($hash[$offset + 2]) << 8)
            | ord($hash[$offset + 3]);

        return str_pad((string) ($value % (10 ** self::DIGITS)), self::DIGITS, '0', STR_PAD_LEFT);
    }

    /**
     * The matching time step within ±$window steps, or null. A step at or before
     * $lastUsedStep is refused so a code can be used only once.
     */
    public static function verify(string $secret, string $input, int $timestamp, ?int $lastUsedStep = null, int $window = 1): ?int
    {
        $input = str_replace(' ', '', $input);
        if (preg_match('/^[0-9]{'.self::DIGITS.'}$/D', $input) !== 1) {
            return null;
        }
        $current = self::step($timestamp);
        $matched = null;
        for ($offset = -$window; $offset <= $window; $offset++) {
            $step = $current + $offset;
            if ($step < 0) {
                continue;
            }
            // Every candidate is computed; hash_equals compares in constant time. Only the step index can differ.
            $equal = hash_equals(self::code($secret, $step), $input);
            if ($equal && $matched === null && ($lastUsedStep === null || $step > $lastUsedStep)) {
                $matched = $step;
            }
        }

        return $matched;
    }

    public static function uri(string $secret, string $account, string $issuer = 'WP CareGrid'): string
    {
        return 'otpauth://totp/'.rawurlencode($issuer.':'.$account)
            .'?secret='.$secret.'&issuer='.rawurlencode($issuer)
            .'&algorithm=SHA1&digits='.self::DIGITS.'&period='.self::PERIOD;
    }
}
