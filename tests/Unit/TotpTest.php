<?php

namespace Tests\Unit;

use App\Auth\Totp;
use PHPUnit\Framework\TestCase;

class TotpTest extends TestCase
{
    private const RFC_SECRET = 'GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ'; // "12345678901234567890"

    public function test_it_matches_the_rfc_6238_sha1_vectors(): void
    {
        // RFC 6238 appendix B, last six digits of the 8-digit values.
        foreach ([59 => '287082', 1111111109 => '081804', 1111111111 => '050471', 1234567890 => '005924', 2000000000 => '279037'] as $time => $code) {
            $this->assertSame($code, Totp::code(self::RFC_SECRET, Totp::step($time)), (string) $time);
        }
    }

    public function test_base32_round_trips_and_rejects_garbage(): void
    {
        $secret = Totp::generateSecret();
        $this->assertMatchesRegularExpression('/^[A-Z2-7]{32}$/D', $secret);
        $this->assertSame(Totp::base32Encode(Totp::base32Decode($secret)), $secret);
        $this->assertNull(Totp::base32Decode('not base32!'));
        $this->assertNull(Totp::base32Decode(''));
    }

    public function test_verify_accepts_the_neighbouring_steps_only_and_never_a_reused_step(): void
    {
        $now = 1_700_000_000;
        $step = Totp::step($now);

        $this->assertSame($step, Totp::verify(self::RFC_SECRET, Totp::code(self::RFC_SECRET, $step), $now));
        $this->assertSame($step - 1, Totp::verify(self::RFC_SECRET, Totp::code(self::RFC_SECRET, $step - 1), $now));
        $this->assertSame($step + 1, Totp::verify(self::RFC_SECRET, Totp::code(self::RFC_SECRET, $step + 1), $now));
        $this->assertNull(Totp::verify(self::RFC_SECRET, Totp::code(self::RFC_SECRET, $step + 2), $now));
        $this->assertNull(Totp::verify(self::RFC_SECRET, Totp::code(self::RFC_SECRET, $step - 2), $now));
        $this->assertNull(Totp::verify(self::RFC_SECRET, Totp::code(self::RFC_SECRET, $step), $now, $step), 'a used step is refused');
        $this->assertNull(Totp::verify(self::RFC_SECRET, Totp::code(self::RFC_SECRET, $step - 1), $now, $step), 'an older step is refused after a newer use');
    }

    public function test_verify_rejects_malformed_input(): void
    {
        foreach (['', '12345', '1234567', 'abcdef', '12 34 5x', '000000000000'] as $input) {
            $this->assertNull(Totp::verify(self::RFC_SECRET, $input, 1_700_000_000), $input);
        }
    }

    public function test_the_provisioning_uri_names_issuer_account_and_parameters(): void
    {
        $uri = Totp::uri('ABCDEFGH', 'owner@example.com', 'WP CareGrid');
        $this->assertStringStartsWith('otpauth://totp/WP%20CareGrid%3Aowner%40example.com?', $uri);
        $this->assertStringContainsString('secret=ABCDEFGH', $uri);
        $this->assertStringContainsString('digits=6&period=30', $uri);
    }
}
