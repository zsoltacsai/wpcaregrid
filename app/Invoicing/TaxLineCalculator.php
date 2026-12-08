<?php

namespace App\Invoicing;

use InvalidArgumentException;

/**
 * The invoice line (net, tax, gross) for a price that is the final, VAT-inclusive amount.
 *
 * A text code (AAM, TAM, ...) carries no VAT: tax is 0 and net equals gross. A numeric rate code extracts the VAT from the gross
 * amount: tax = gross x rate / (100 + rate), net = gross - tax. Rounding is half up, to the invoice currency's invoice precision
 * (HUF whole forint; other currencies their minor units), so gross is never changed. The rounding
 * rule is a bookkeeping assumption to be confirmed by the accountant (docs/TAX_RATE_SWITCH.md); it is not a tax decision.
 */
final class TaxLineCalculator
{
    /** @return array{net:int,tax:int,gross:int,tax_code:string} amounts in minor units */
    public static function forGross(int $gross, string $taxCode, string $currency): array
    {
        if ($gross < 0 || ! SzamlazzTaxCodeRegistry::supports($taxCode)) {
            throw new InvalidArgumentException('Unsupported tax line input.');
        }
        $rate = SzamlazzTaxCodeRegistry::rate($taxCode);
        if ($rate === null) {
            return ['net' => $gross, 'tax' => 0, 'gross' => $gross, 'tax_code' => $taxCode];
        }

        $currency = strtoupper($currency);
        $minorUnits = (int) config("pricing.currencies.{$currency}.minor_units", 2);
        // invoice precision: whole forint for HUF, the currency's minor units otherwise (not the storefront display precision)
        $decimals = $currency === 'HUF' ? 0 : $minorUnits;
        $step = 10 ** ($minorUnits - $decimals);
        // rate in tenths of a percent ("4.8" -> 48, "25.5" -> 255); every listed rate has at most one decimal
        $tenths = (int) round(((float) $rate) * 10);
        $denominator = 1000 + $tenths;
        // tax = round(gross * tenths / denominator) to a multiple of $step, half up, integers only
        $taxExact2 = 2 * $gross * $tenths;
        $unit = $denominator * $step;
        $tax = intdiv($taxExact2 + $unit, 2 * $unit) * $step;

        return ['net' => $gross - $tax, 'tax' => $tax, 'gross' => $gross, 'tax_code' => $taxCode];
    }

    /** True when the line's tax amount is what the code requires for its gross amount. */
    public static function matches(array $line, string $currency): bool
    {
        if (! isset($line['gross'], $line['tax_code']) || ! is_int($line['gross']) || ! is_string($line['tax_code'])
            || ! SzamlazzTaxCodeRegistry::supports($line['tax_code'])) {
            return false;
        }

        return self::forGross($line['gross'], $line['tax_code'], $currency) === [
            'net' => $line['net'] ?? null, 'tax' => $line['tax'] ?? null, 'gross' => $line['gross'], 'tax_code' => $line['tax_code'],
        ];
    }
}
