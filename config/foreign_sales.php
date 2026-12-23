<?php

/*
| Who may order from which billing country (docs/PUBLIC_PURCHASE.md, "Foreign buyers"). Hungary: anyone. The countries below: companies only.
| Every country that is not listed is closed. PRODUCTION_FOREIGN_SALES_ENABLED stays the main lock: while it is off, nothing below is sold.
*/
return [
    // The production Owner profile always follows these rules; other profiles only when this is on.
    'enforced' => (bool) env('FOREIGN_SALES_RULES_ENFORCED', false),

    // Needs a VAT number that VIES confirms at the order.
    'eu_company_countries' => [
        'AT', 'BE', 'BG', 'CY', 'CZ', 'DE', 'DK', 'EE', 'ES', 'FI', 'FR', 'GR', 'HR',
        'IE', 'IT', 'LT', 'LU', 'LV', 'MT', 'NL', 'PL', 'PT', 'RO', 'SE', 'SI', 'SK',
    ],

    // Needs the official Swiss company identifier (UID).
    'swiss_company_countries' => ['CH'],

    // A confirmation of the same VAT number this recent is used again, so a repeated submit does not ask VIES twice.
    'vies_reuse_minutes' => 15,

    // VIES questions from the order form in one minute, all visitors together. Above it the buyer is asked to try again later.
    'vies_per_minute' => 60,
];
