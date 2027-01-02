# Invoice data

Invoices are issued by hand in Vendolum, our own invoicing system (Owner decision 2026-12-23: no Számlázz.hu connection). For every paid subscription invoice this tells the Owner what the invoice must say, or that a person has to decide first.
Nothing here issues an invoice, changes a price or a subscription, or files a report. Built on the accountant sheet of 2026-12-23; **adjust after the accountant's answer**.

## What happens at a payment

`invoice.paid` opens one row in `invoice_tax_notes` (`App\Invoicing\InvoiceTaxNotes`), in the same transaction. A queued job then works it out from the customer's current billing details:

| Buyer | Invoice text | VAT code |
|---|---|---|
| Hungary | alanyi adómentes | AAM |
| EU company, number confirmed by VIES at this payment | fordított adózás / reverse charge | EUFAD37 |
| Private buyer in another EU country, all such sales surely under 80% of the 10,000 EUR limit (this and last year, [REVENUE_WATCH.md](REVENUE_WATCH.md)) | alanyi adómentes | AAM |
| Swiss company | Áfa tv. területi hatályán kívül | HO |
| Anything else, or a doubt | a person decides | |

Vendolum has the same codes (NAV names them), the currency and the MNB rate of the day. Its foreign codes are on (Owner, 2027-01-02).

- **Near the EU limit:** payments without a recorded forint total, the one being assessed included, count at a deliberately high rate (`config/revenue_watch.php`); so record the forint total soon. At 80%, or when something is not known, each such payment waits for a decision.
- **A private EU buyer who gave a tax number, or was a company at the order,** is looked at by a person.
- **VIES is asked at every payment**, the first and each renewal. Not valid: the invoice waits, the Owner is told, the service continues. No answer: asked again every hour, after 24 hours the Owner decides or checks again.
- **A person has to look** when VIES returns no name or address or a different one (the name is compared without case, accents and punctuation; of the address only the postal code and the city),
  when the postal code may be in an EU territory outside the VAT area (`config/invoice_tax.php`), when the billing country changed since the order, and once for every Swiss company (the register at www.uid.admin.ch).
- **A decision is used again** for later payments while the billing details, the number, the name and the address in VIES are the same. A number that is not valid is never covered by an earlier decision.
  The last decision counts: "Change the treatment" is also there on payments that are ready or invoiced, and the next payment then waits for a decision when it would come out differently. "Check again" withdraws the decision of that payment and uses no earlier one; until it is decided, the next payment waits too, and then needs its own decision or "Check again". The system page counts payments that wait.
- Reverse charge cannot be chosen without a number VIES confirmed for that payment.
- **By hand, before each invoice to an EU company:** ask VIES again with our own EU VAT number as the requester and keep the consultation number. The stored check has no requester, so it has no consultation number.
- `INVOICE_SELLER_VAT_EXEMPT=false` (when the exemption ends) makes every Hungarian invoice wait for a decision. Anything but a clear yes counts as false.
- **Refunded before the invoice was issued:** the page shows the refund. Ask the accountant what to issue; choose "Something else" so that it is not expected on the EU list, and record what was issued. That is then the last decision, so the customer's next payment waits once.
- A check that ends with an error is repeated every hour and goes to the Owner after 24 hours. A paid invoice of the last 30 days without a row gets one from `billing:invoice-data:check`, also one made by hand in Stripe without a subscription (on the page only, no mail).

The Owner's payment notice (`MAIL_OWNER_PAYMENT_NOTICES_ENABLED`) goes out once this is known and carries the text and the code, never the buyer's data.

## Owner pages

- `/owner/billing/invoice-data`: the text, the code, the buyer's details, the VIES answer, the decision, and the number and date of the issued invoice (for foreign currency also its HUF total).
- `/owner/billing/eu-sales`: reverse-charge invoices of a month by invoice date, with a CSV for the accountant. It says how many EU payments have no recorded invoice and marks refunds and disputes; a correction in the A60 is the accountant's work.
- A reminder goes to the Owner once a month, from the 3rd, when the list is not empty (due by the 20th). Same switch as the payment notice.

On the `production_owner` profile the pages belong to the surface `billing_read`; the forms need `invoice_data_manage` in `PRODUCTION_OWNER_MUTATIONS`.

## Data

`invoice_tax_notes` and the VIES checks it names are accounting evidence: rows cannot be deleted, 8 years like the invoices. The checks (`vat_validations`) are encrypted and never change. Decisions and recorded invoices are in the Owner audit log, without the buyer's name or number.
