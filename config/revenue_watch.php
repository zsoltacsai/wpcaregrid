<?php

/*
| Limits the Owner is warned about, in forints (docs/REVENUE_WATCH.md, accountant sheets of 2026-12-22 and 2026-12-23). A signal: nothing
| reads these to change a price or a sale. Near the EU limit the invoice data of a private EU buyer asks a person (App\Invoicing\InvoiceTaxNotes). A year without a limit is shown as not configured; add it when the law names it.
*/
return [
    // Hungarian VAT exemption (alanyi adómentesség), per calendar year.
    'exemption_limits' => [2026 => 20_000_000, 2027 => 22_000_000, 2028 => 24_000_000],

    // Private buyers in the other EU member states, all together, per calendar year (10,000 EUR).
    'eu_private_limit' => 3_100_000,

    // Forints for one unit, set well above the real rates on purpose: how a private EU payment counts before its forint total is recorded, only to
    // decide whether a person must look at its invoice. Never an invoice rate. Raise them if a real rate comes near.
    'cautious_huf_rates' => ['EUR' => 450, 'USD' => 450, 'GBP' => 550],

    // From this share the system page asks for attention; the accountant is told.
    'attention_percent' => 80,

    // A payment this old without its forint total or invoice data makes the state unknown.
    'invoice_days' => 8,
];
