# Switching the invoice tax code (AAM now, a VAT rate after the move to a company)

Status 2026-12-08: **built, gates unchanged and closed.** Invoicing starts under AAM (alanyi adómentes). When the business moves to a Kft
during the year, the tax code, the seller and the tax numbers change from a date. The code/rate half works today (effective-dated billing configuration + tax line follows the code). **The seller-profile half has a known gap** (see "Known gap" below).

## What is built in

- **All Számlázz.hu tax codes are built in:** `SzamlazzTaxCodeRegistry` holds exactly the `afakulcs` values documented by Számlázz.hu
  (text codes `TAHK TAM AAM EUT EUKT F.AFA K.AFA HO EUE EUFADE EUFAD37 ATK NAM EAM KBAUK KBAET` and the numeric rates `0 ... 27` incl. `4.8`, `25.5`);
  a test pins the list. Owner settings, the tax proposal and the issuance gate all use this one registry.
- **Effective-dated, per invoice by payment date:** an invoice intent takes the billing configuration version and the seller tax profile that were
  effective on the invoice's `paid_at` date, so invoices paid before the switch keep AAM and invoices paid after it use the new rule. Nothing is rewritten retroactively.
- **The line follows the code (`TaxLineCalculator`):** a text code (AAM, TAM ...) means tax 0, net = gross. A rate code extracts the VAT from the final price:
  `tax = gross x rate / (100 + rate)`, half up, **tax rounded to whole forint for HUF (the net may carry fillér if the gross does, e.g. after a percentage coupon)**, minor units for EUR/USD/GBP; gross never changes. The provider validation refuses a line
  whose tax does not match its code (`tax_amount_does_not_match_tax_code`), so "27 with zero VAT" or "AAM with VAT" cannot be sent.
- A Stripe-side tax amount is not accepted on top (the charge is the final price; Stripe computes no tax), so there is only one VAT calculation.

## How to switch (Owner, with the accountant)

1. **Seller profile:** add the Kft as a new seller tax profile version effective from the switch date. This currently only works if the AAM profile already has an `effective_to` set (see Known gap). A "supersedes" succession cannot be used for this: it is a same-seller correction and copies the legal name/address of the superseded profile.
2. **Billing configuration:** publish a new version effective from the same date with that seller profile and `default_tax_code` = the agreed code (for example `27`). The AAM version keeps applying to earlier payments.
3. **Per invoice:** as today, each invoice intent is proposed with the code and approved by the accountant (authority and reference recorded); the approval must match the version's `default_tax_code`.
4. **Számlázz.hu account:** the Kft needs its own account/seller setup and an invoice block; switch the Agent key and `invoice_prefix` in Owner settings together with the date. The in-app synthetic TEST path only issues the mechanical `AAM` invoice, so the Kft/27 % setup has to be checked manually in the Számlázz.hu TEST account before the first real invoice.

## Known gap (not built)

Seller tax profiles are immutable and an open-ended AAM profile (no `effective_to`) makes a later Kft profile fail with "effective periods cannot overlap". There is no action to end a profile, and no Owner UI for a `domestic_vat` registration. Until a follow-up adds a reviewed "end profile" action, the AAM profile must be created with an `effective_to` once the switch date is known, or the switch needs a code change. This is a separate milestone and is not part of this PR.

## Decisions that stay with the Owner and the accountant (not made here)

- **Price basis.** The code assumes the Stripe price is the final, VAT-inclusive amount, so a move to 27 % keeps today's prices and the VAT is extracted from them (net becomes lower). Charging
  VAT *on top of* the current prices would change the Stripe Prices (or need Stripe Tax) and is a commercial decision under CLAUDE.md section 5; it is not implemented.
- **Rounding rule** (half up, whole forint for HUF) is a bookkeeping assumption to confirm.
- **Which code applies to which buyer** (HU consumer, HU company, EU B2B/B2C, third country) after the switch; one billing configuration version has one `default_tax_code`, and an approval must match it; a different code for another buyer type needs its own effective-dated version, so two buyer types cannot use different codes on the same day without a further decision. It is not automatic.
- Mid-period invoices (a subscription period that spans the switch date) and credit notes are not covered; cancel/credit-note issuance is not implemented.

Nothing here activates issuance: `provider_enabled=false`, `dry_run=true`, `issuance_enabled=false` are unchanged.
