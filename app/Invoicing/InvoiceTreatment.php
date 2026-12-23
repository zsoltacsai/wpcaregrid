<?php

namespace App\Invoicing;

/** How a hand-made invoice treats VAT. Texts and VAT codes (the ones NAV uses): accountant sheet of 2026-12-23 (docs/INVOICE_DATA.md). */
enum InvoiceTreatment: string
{
    case HungarianExempt = 'hu_exempt';
    case EuReverseCharge = 'eu_reverse_charge';
    case OutsideScope = 'outside_scope';

    /** The accountant said something else for this payment. */
    case Other = 'other';

    /** The words the invoice must carry, or null when the accountant gives them. */
    public function invoiceText(): ?string
    {
        return match ($this) {
            self::HungarianExempt => 'alanyi adómentes',
            self::EuReverseCharge => 'fordított adózás / reverse charge',
            self::OutsideScope => 'Áfa tv. területi hatályán kívül',
            self::Other => null,
        };
    }

    public function vatCode(): ?string
    {
        return match ($this) {
            self::HungarianExempt => 'AAM',
            self::EuReverseCharge => 'EUFAD37',
            self::OutsideScope => 'HO',
            self::Other => null,
        };
    }
}
