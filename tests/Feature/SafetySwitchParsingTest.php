<?php

namespace Tests\Feature;

use App\Support\StrictBool;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\TestCase;

/**
 * The safety switches (remediation, operator full admin, live restore and their siblings) and the Cloudflare DNS
 * integration switch are read fail-closed through App\Support\StrictBool. A plain (bool) cast turned "off", "no" and
 * "disabled" into true.
 */
class SafetySwitchParsingTest extends TestCase
{
    /** Environment variable => [config file, key inside the file]. */
    private const SWITCHES = [
        'SECURITY_REMEDIATION_ENABLED' => ['security', ['remediation', 'enabled']],
        'ADMIN_ACCESS_OPERATOR_FULL_ADMIN' => ['admin_access', ['operator_full_admin']],
        'BACKUP_RESTORE_ENABLED' => ['backup', ['restore', 'enabled']],
        'SECURITY_REMEDIATION_ALLOW_DISABLE_PLUGIN' => ['security', ['remediation', 'allow_disable_plugin']],
        'SYNTHETIC_FIXTURE_RESTORE_ENABLED' => ['synthetic_fixtures', ['restore_enabled']],
        'CLOUDFLARE_DNS_ENABLED' => ['cloudflare', ['enabled']],
    ];

    private const ON = ['true', '1', 'on', 'yes'];

    private const OFF = ['false', '0', 'off', 'no', 'disabled', '', 'garbage'];

    /** @return iterable<string, array{string, string, bool}> */
    public static function literals(): iterable
    {
        foreach (array_keys(self::SWITCHES) as $switch) {
            foreach (self::ON as $value) {
                yield "{$switch}={$value}" => [$switch, $value, true];
            }
            foreach (self::OFF as $value) {
                yield "{$switch}={$value}" => [$switch, $value, false];
            }
        }
    }

    /** The configuration value as config/{file}.php computes it with this environment value (null: unset). */
    private function loaded(string $switch, ?string $value): mixed
    {
        [$file, $path] = self::SWITCHES[$switch];
        if ($value !== null) {
            [$_ENV[$switch], $_SERVER[$switch]] = [$value, $value];
            putenv("{$switch}={$value}");
        }

        try {
            $config = require config_path("{$file}.php");
            foreach ($path as $key) {
                $config = $config[$key];
            }

            return $config;
        } finally {
            unset($_ENV[$switch], $_SERVER[$switch]);
            putenv($switch);
        }
    }

    #[DataProvider('literals')]
    public function test_each_literal_is_read_strictly(string $switch, string $value, bool $expected): void
    {
        $this->assertSame($expected, $this->loaded($switch, $value), "{$switch}=".var_export($value, true));
    }

    public function test_every_switch_is_off_when_unset(): void
    {
        foreach (array_keys(self::SWITCHES) as $switch) {
            $this->assertFalse($this->loaded($switch, null), "{$switch} unset");
        }
    }

    public function test_case_variants_and_near_misses(): void
    {
        foreach (['TRUE', 'True', 'ON', 'Yes', '(true)'] as $value) {
            $this->assertTrue($this->loaded('SECURITY_REMEDIATION_ENABLED', $value), var_export($value, true));
        }
        foreach (['OFF', 'No', 'DISABLED', '(false)', 'null', '(empty)', 'ture', 'enabled', '2', '-1', ' ', 'y e s', 'none'] as $value) {
            $this->assertFalse($this->loaded('SECURITY_REMEDIATION_ENABLED', $value), var_export($value, true));
        }
    }

    public function test_the_parser_itself_only_accepts_explicit_on_values(): void
    {
        foreach ([true, 1, '1', 'true', 'on', 'yes', 'YES'] as $raw) {
            $this->assertTrue(StrictBool::parse($raw), var_export($raw, true));
        }
        foreach ([false, 0, 2, null, '', 'off', 'no', 'disabled', 'garbage', [], 1.0, new \stdClass] as $raw) {
            $this->assertFalse(StrictBool::parse($raw), var_export($raw, true));
        }
    }
}
