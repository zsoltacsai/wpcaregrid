<?php

namespace App\Release;

/**
 * The one answer to "are the dangerous switches exactly off?": security remediation, operator full admin and live
 * restore. A later console gate opens only while allDisabled() is true, so a wrong value closes the console instead of
 * arming a destructive path.
 *
 * Reads the loaded configuration, which config/security.php, config/admin_access.php and config/backup.php parse with
 * App\Support\StrictBool. Compared with === false: anything that is not exactly false (true, a string, null, a missing
 * key) counts as a problem.
 */
final class ProductionSafetySwitches
{
    /** Switch name => configuration key. Names are fixed codes, never values. */
    public const SWITCHES = [
        'security_remediation' => 'security.remediation.enabled',
        'operator_full_admin' => 'admin_access.operator_full_admin',
        'backup_restore' => 'backup.restore.enabled',
    ];

    public function allDisabled(): bool
    {
        return $this->problems() === [];
    }

    /** @return list<string> the switch names that are not exactly disabled */
    public function problems(): array
    {
        $problems = [];
        foreach (self::SWITCHES as $name => $key) {
            if (config($key) !== false) {
                $problems[] = $name;
            }
        }

        return $problems;
    }
}
