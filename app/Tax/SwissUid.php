<?php

namespace App\Tax;

/** The Swiss company identifier: CHE and nine digits, the last one a modulo 11 check digit. The form only; the register is checked by a person. */
final class SwissUid
{
    private const WEIGHTS = [5, 4, 3, 2, 7, 6, 5, 4];

    /** @return string|null CHE-123.456.788, or null when it cannot be a UID */
    public static function normalize(?string $input): ?string
    {
        $value = strtoupper(trim((string) $input));
        if (! preg_match('/^CHE[-\s]?(\d{3})[.\s]?(\d{3})[.\s]?(\d{3})(?:\s?(?:MWST|TVA|IVA|VAT))?$/', $value, $match)) {
            return null;
        }
        $digits = $match[1].$match[2].$match[3];
        $sum = 0;
        foreach (self::WEIGHTS as $position => $weight) {
            $sum += $weight * (int) $digits[$position];
        }
        $check = (11 - $sum % 11) % 11;

        return $check === (int) $digits[8] ? "CHE-{$match[1]}.{$match[2]}.{$match[3]}" : null;
    }
}
