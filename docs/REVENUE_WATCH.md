# Revenue watch

`/owner/billing/revenue-watch` compares the income of a calendar year with the two limits the accountant named. It is a signal for a person: it never changes a price, a tax or a sale, and sends nothing. Near the EU limit, or when it cannot be excluded because forint totals are still missing, the invoice of a private EU buyer waits for a decision ([INVOICE_DATA.md](INVOICE_DATA.md)). The system page asks for attention from 80%, which is when the Owner tells the accountant; last year is looked at too.
It says "unknown", never healthy, when the year has no limit, or when a payment older than 8 days has no forint total or no invoice data. The system page names the year and the limit.
A payment older than 30 days without invoice data gets it from `php artisan billing:invoice-data:check --days=800` (50 at a time; the Owner is mailed about each while the payment notices are on).
It uses the billing details and the VIES answer of today: compare each with the time of the payment before relying on it.

| Limit | Amount | What counts |
|---|---|---|
| Hungarian VAT exemption | 20, 22 and 24 million HUF in 2026, 2027 and 2028 | Hungarian buyers, and private buyers in other EU member states |
| EU private buyers | 3,100,000 HUF (10,000 EUR), all member states together | private buyers in other EU member states; a company counts as one unless it is invoiced with reverse charge |

EU companies with a valid number and buyers outside the EU count in neither. A payment whose country is not known counts in the exemption. Limits: `config/revenue_watch.php`; a year without one is shown as not configured.

- **Only income of WP CareGrid.** The exemption limit is for the whole business: other income of the seller must be added by the accountant.
- **Source:** the invoice data of each paid subscription invoice ([INVOICE_DATA.md](INVOICE_DATA.md)) and paid recovery offers. Payments from before the invoice data existed are not in it. The year follows the time of the payment in Hungary.
- **Foreign currency** is not converted. The forint total the Owner records with the invoice is used; until it is recorded, the payment is listed as missing from the total.
- **Refunds** reported by Stripe are taken off, in the year of the payment. A refund that could not be tied to a payment is named on the page and has to be taken off by hand. The recorded forint total must therefore be that of the whole payment. A refund that later fails at the bank stays taken off ([BILLING_RECONCILIATION_MARKERS.md](BILLING_RECONCILIATION_MARKERS.md)).
- Lost disputes are not taken off.
- For the EU limit the previous year counts too.

On the `production_owner` profile the page belongs to the surface `billing_read`.
