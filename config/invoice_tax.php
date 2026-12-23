<?php

/*
| What the Owner is told to write on the invoice of a payment (docs/INVOICE_DATA.md). A proposal for the person who issues the invoice by hand;
| nothing here issues, prices or taxes anything. Built on the accountant sheet of 2026-12-23; adjust after the accountant's answer.
*/
return [
    // The seller is exempt from Hungarian VAT (alanyi adómentes). Turn this off when that ends: Hungarian invoices then need a decision each.
    // Anything but a clear yes counts as not exempt.
    'seller_vat_exempt' => filter_var(env('INVOICE_SELLER_VAT_EXEMPT', true), FILTER_VALIDATE_BOOL),

    // A number VIES could not answer for this long goes to the Owner; until then it is asked again every hour.
    'vat_check_give_up_hours' => 24,

    // EU territories outside the EU VAT area, by postal code. A warning for a person, not a decision: the list cannot be complete.
    'special_territories' => [
        'DE' => '/^(27498|78266)$/',             // Helgoland, Büsingen
        'ES' => '/^(35|38|51|52)\d{3}$/',        // Canary Islands, Ceuta, Melilla
        'FI' => '/^22\d{3}$/',                   // Åland
        'FR' => '/^9[78]\d{3}$/',                // overseas departments and territories
        'GR' => '/^6308[67]$/',                  // Mount Athos
        'IT' => '/^(23041|22061)$/',             // Livigno, Campione d'Italia
    ],
];
