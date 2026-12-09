<?php

namespace Tests\Feature\Backups;

use Tests\TestCase;

/**
 * RESTORE_ISOLATION_UNAVAILABLE: customers get a neutral sentence; the technical
 * reason (reviewed host-isolation provider) stays in the operator console.
 * The other tests assert translation keys, so they follow whatever the files
 * say; this one pins the wording itself.
 */
final class RestoreIsolationWordingTest extends TestCase
{
    /** Customer-visible renderers of this reason. */
    private const CUSTOMER_KEYS = [
        'backups' => ['refusals.RESTORE_ISOLATION_UNAVAILABLE', 'account.restore_isolation_unavailable'],
        'compatibility' => ['reasons.RESTORE_ISOLATION_UNAVAILABLE'],
    ];

    private const OPERATOR_KEYS = ['refusals.RESTORE_ISOLATION_UNAVAILABLE', 'backups.restore_isolation_unavailable'];

    /** Provider/host-isolation/destructive rationale, raw codes and download promises (EN and HU). */
    private const FORBIDDEN = [
        'isolation', 'izoláci', 'host', 'provider', 'szolgáltató', 'destructive', 'destrukt', 'reviewed',
        'RESTORE_ISOLATION', 'download', 'letölt',
    ];

    private function text(string $locale, string $file, string $key): string
    {
        $value = data_get(require lang_path("{$locale}/{$file}.php"), $key);
        $this->assertIsString($value, "{$locale}/{$file}.php {$key}");
        $this->assertNotSame('', trim($value));

        return $value;
    }

    public function test_customer_wording_has_no_provider_isolation_destructive_or_download_wording(): void
    {
        foreach (['en', 'hu'] as $locale) {
            foreach (self::CUSTOMER_KEYS as $file => $keys) {
                foreach ($keys as $key) {
                    $text = $this->text($locale, $file, $key);
                    foreach (self::FORBIDDEN as $word) {
                        $this->assertStringNotContainsStringIgnoringCase($word, $text, "{$locale}/{$file}.php {$key}");
                    }
                }
            }
        }
    }

    public function test_customer_wording_says_restore_is_not_available_yet(): void
    {
        $this->assertSame('Restore is not available for this website yet.', $this->text('en', 'compatibility', 'reasons.RESTORE_ISOLATION_UNAVAILABLE'));
        $this->assertSame('A visszaállítás ehhez a weboldalhoz még nem érhető el.', $this->text('hu', 'compatibility', 'reasons.RESTORE_ISOLATION_UNAVAILABLE'));
        foreach (self::CUSTOMER_KEYS['backups'] as $key) {
            $this->assertStringStartsWith('Restore is not available for this website yet.', $this->text('en', 'backups', $key));
            $this->assertStringStartsWith('A visszaállítás ennél a weboldalnál még nem érhető el.', $this->text('hu', 'backups', $key));
        }
    }

    public function test_operator_console_keeps_the_technical_reason(): void
    {
        foreach (self::OPERATOR_KEYS as $key) {
            $this->assertStringContainsString('reviewed host-isolation provider', $this->text('en', 'operator', $key));
            $this->assertStringContainsString('ellenőrzött host-izolációs szolgáltató', $this->text('hu', 'operator', $key));
        }
    }
}
