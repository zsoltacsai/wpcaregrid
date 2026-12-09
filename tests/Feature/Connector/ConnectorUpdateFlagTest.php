<?php

namespace Tests\Feature\Connector;

use Tests\TestCase;

/**
 * CONNECTOR_UPDATE_ENABLED is the automatic-update kill switch: it is read fail-closed. A plain (bool) cast made every
 * non-empty string, "no", "off" and "disabled" included, switch the update channel on.
 */
final class ConnectorUpdateFlagTest extends TestCase
{
    /** config/connector.php as it is loaded with this environment value (null: the variable is not set at all). */
    private function enabledWith(?string $value): mixed
    {
        $name = 'CONNECTOR_UPDATE_ENABLED';
        if ($value !== null) {
            [$_ENV[$name], $_SERVER[$name]] = [$value, $value];
            putenv("{$name}={$value}");
        }

        try {
            return (require config_path('connector.php'))['update']['enabled'];
        } finally {
            unset($_ENV[$name], $_SERVER[$name]);
            putenv($name);
        }
    }

    public function test_every_off_unknown_or_misspelled_value_keeps_the_kill_switch_off(): void
    {
        foreach ([null, '', 'false', 'FALSE', 'False', '(false)', 'no', 'No', 'off', 'OFF', '0', 'disabled', 'disable', 'enabled-not', 'ture', 'tru', 'maybe', 'null', '(null)', 'none', '2', '-1', ' ', 'y e s', 'all'] as $value) {
            $this->assertFalse($this->enabledWith($value), 'value '.var_export($value, true));
        }
    }

    public function test_only_a_recognised_on_value_enables_updates_and_the_result_is_a_real_boolean(): void
    {
        foreach (['true', 'TRUE', 'True', '(true)', '1', 'yes', 'on', 'On'] as $value) {
            $this->assertTrue($this->enabledWith($value), 'value '.var_export($value, true));
        }
    }

    public function test_the_sibling_update_settings_stay_conservative_by_default(): void
    {
        $update = (require config_path('connector.php'))['update'];
        $this->assertFalse($update['enabled']);
        $this->assertSame('disabled', $update['rollout']);
        $this->assertNull($update['min_version']);
        $this->assertFalse(config('connector.update.enabled'));
    }
}
