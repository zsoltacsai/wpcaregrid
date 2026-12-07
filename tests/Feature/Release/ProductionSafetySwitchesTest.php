<?php

namespace Tests\Feature\Release;

use App\Release\ProductionSafetySwitches;
use Tests\TestCase;

class ProductionSafetySwitchesTest extends TestCase
{
    private const KEYS = [
        'security_remediation' => 'security.remediation.enabled',
        'operator_full_admin' => 'admin_access.operator_full_admin',
        'backup_restore' => 'backup.restore.enabled',
    ];

    private function switches(): ProductionSafetySwitches
    {
        return app(ProductionSafetySwitches::class);
    }

    public function test_the_shipped_configuration_has_all_three_exactly_disabled(): void
    {
        $this->assertTrue($this->switches()->allDisabled());
        $this->assertSame([], $this->switches()->problems());
    }

    public function test_it_covers_exactly_remediation_operator_full_admin_and_restore(): void
    {
        $this->assertSame(self::KEYS, ProductionSafetySwitches::SWITCHES);
    }

    public function test_any_one_switch_on_is_reported_by_name(): void
    {
        foreach (self::KEYS as $name => $key) {
            config(array_fill_keys(array_values(self::KEYS), false));
            config([$key => true]);

            $this->assertFalse($this->switches()->allDisabled(), $name);
            $this->assertSame([$name], $this->switches()->problems());
        }
    }

    public function test_anything_that_is_not_exactly_false_counts_as_not_disabled(): void
    {
        foreach (['off', 'false', '0', 0, '', null, 'disabled', []] as $value) {
            config(array_fill_keys(array_values(self::KEYS), false));
            config(['backup.restore.enabled' => $value]);

            $this->assertFalse($this->switches()->allDisabled(), var_export($value, true));
            $this->assertSame(['backup_restore'], $this->switches()->problems());
        }
    }

    public function test_a_missing_key_counts_as_not_disabled(): void
    {
        config(['admin_access' => []]);

        $this->assertSame(['operator_full_admin'], $this->switches()->problems());
    }

    public function test_all_three_on_are_all_reported(): void
    {
        config(array_fill_keys(array_values(self::KEYS), true));

        $this->assertSame(array_keys(self::KEYS), $this->switches()->problems());
    }

    public function test_it_follows_the_strict_environment_parsing(): void
    {
        // "off" in the environment is read as false by the config files, so it is disabled here too.
        foreach (['SECURITY_REMEDIATION_ENABLED' => 'security', 'ADMIN_ACCESS_OPERATOR_FULL_ADMIN' => 'admin_access', 'BACKUP_RESTORE_ENABLED' => 'backup'] as $name => $file) {
            [$_ENV[$name], $_SERVER[$name]] = ['off', 'off'];
            putenv("{$name}=off");
            try {
                config([$file => require config_path("{$file}.php")]);
            } finally {
                unset($_ENV[$name], $_SERVER[$name]);
                putenv($name);
            }
        }

        $this->assertTrue($this->switches()->allDisabled());
    }
}
