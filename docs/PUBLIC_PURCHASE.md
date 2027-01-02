# Public purchase on production

**Open for Hungarian billing addresses since 2027-01-02** (Owner GO), **and for buyers from abroad since 2027-01-02, shortly after 14:16 UTC** (EU anyone, Switzerland companies only).

Owner decision 2026-12-22: build the self-service purchase closed, open it later with a separate GO. Everything below is **off by default**.
While it is off only the invited e-mails (docs/PRODUCTION_PILOT.md) can buy, and every plan button leads to contact.

There is no separate registration. The signed Stripe webhook creates the account after payment and sends the activation link.

## Switches (production `.env`, strict: only true/1/on/yes)

| Variable | Opens |
|---|---|
| `PRODUCTION_CUSTOMER_PORTAL_OPEN` | the portal for every activated customer, password reset for customers, cancel / undo cancel, the card-change page and the consumer withdrawal form. (Invited customers can reset their password without it.) Leave it on when the sale is paused: paying customers must keep their portal. |
| `PRODUCTION_PUBLIC_CHECKOUT_ENABLED` | checkout for anyone, and the plan buttons on `/hu/`, `/en/` and `/pricing`, while every precondition below holds |
| `PRODUCTION_FOREIGN_SALES_ENABLED` | live purchases from a billing country other than Hungary. Also binds invited buyers. The EU limit for private buyers is watched ([REVENUE_WATCH.md](REVENUE_WATCH.md)). Opens together with version 2 of the legal texts. |
| `BACKUP_SCHEDULER_ALL_WEBSITES` | scheduled backups for every website instead of `BACKUP_SCHEDULER_WEBSITE_IDS` |
| `BACKUP_SERVICE_END_DELETION_ENABLED` | deletes the stored backups of an ended subscription after 30 days or longer |
| `PRIVACY_SHORT_RETENTION_ENABLED` | deletes finished technical data after the times of the privacy notice ([DATA_RETENTION.md](DATA_RETENTION.md)) |
| `PRIVACY_ACCOUNT_CLOSING_ENABLED` | closes and anonymises accounts 90 days after the last contract ([DATA_RETENTION.md](DATA_RETENTION.md)) |
| `PLATFORM_DB_BACKUP_EXPIRY_DELETION_ENABLED` | deletes copies of the platform database after their expiry date ([PLATFORM_DISASTER_RECOVERY.md](PLATFORM_DISASTER_RECOVERY.md)) |
| `MAIL_OWNER_PAYMENT_NOTICES_ENABLED` | an e-mail to the Owner after every paid subscription invoice, so the invoice can be issued by hand in Vendolum |

The pilot (`PRODUCTION_PILOT_ENABLED`, at least one invited e-mail, consistent Stripe keys) stays the outer gate of all of them.

## Preconditions (`App\Release\PublicPurchase::problems()`)

One missing item keeps the sale closed. Owner Admin → System shows the codes.

- `pilot_closed`, `stripe_not_live`, `customer_portal_closed`
- `backup_scheduler_*`: scheduled backups must run, and for every website (the plans promise them)
- `backup_deletion_after_service_end_off`: the terms promise the deletion of backups after the contract ends
- `short_data_retention_off`: the privacy notice names how long technical data is kept
- `account_closing_off`: the privacy notice promises that accounts are closed and anonymised after the contract
- `platform_backup_expiry_off`: the privacy notice promises at most 12 months for copies of the platform database
- `owner_payment_notice_off`
- `terms_missing_*`, `terms_acceptance_not_required_*`, `privacy_missing_*`, `cookies_missing_*`, `dpa_missing_*`, `dpa_acceptance_not_required_*`: published in both languages; the terms and the data processing agreement with "acceptance required before checkout" (the agreement also with audience "all")

If a legal text is withdrawn or a switch is turned off, the sale closes by itself at the next request; the portal does not.

## What stays closed

`/register`, the bare `/checkout`, plan changes, restore, privacy export, recovery offers, VAT check. The operator's manual scan and backup
still need the website in `PRODUCTION_OPERATOR_WEBSITE_IDS`: add each new customer's website there (one line, config cache rebuild).

## Before opening

All done for Hungary, opened 2027-01-02. 8 and 9 done for the foreign sale on the same day.

1. `BACKUP_SERVICE_END_DELETION_ENABLED` on, after a `backup:delete-after-service-end --dry-run` ([BACKUP_ENGINE.md](BACKUP_ENGINE.md), "Deletion after the service ends").
2. `PRIVACY_SHORT_RETENTION_ENABLED` on, after a `privacy:expire-short-lived --dry-run`, and `PRIVACY_ACCOUNT_CLOSING_ENABLED` on, after a `privacy:close-ended-accounts --dry-run` ([DATA_RETENTION.md](DATA_RETENTION.md)).
3. `PLATFORM_DB_BACKUP_EXPIRY_DELETION_ENABLED` on, after checking the bucket and a `platform:database-backup-expire --dry-run` ([PLATFORM_DISASTER_RECOVERY.md](PLATFORM_DISASTER_RECOVERY.md)).
4. Legal texts reviewed by a lawyer, approved and published by the Owner in both languages. Publish the terms before the data processing agreement: the checkout asks for whatever is published, also from invited buyers.
5. ~~The Owner's first real purchase and refund, followed end to end~~ (done 2027-01-02, docs/STRIPE_LIVE_SWITCH.md).
6. Stripe card-change page configured in live mode (`STRIPE_PAYMENT_METHOD_PORTAL_CONFIGURATION`); without it that button answers "unavailable".
7. Homepage texts that say the service starts with getting in touch: "How it works", three FAQ answers and the final CTA have a second wording
   (`home.purchase_open` in `lang/*/home.php`) that appears only while the sale is open and goes away when it closes. Texts published in Owner Admin → Content
   win over both, so check there that `home.how`, `home.faq` and `home.final_cta` are not published with the old wording.
   The same the other way: a section published while the sale is open keeps the open wording after the sale closes.
   The texts and the plan buttons share one decision (`PublicPurchase::openInCurrency()`): while foreign sales are off, visitors who see another currency than HUF get the contact wording and contact buttons.
8. Before the foreign sale opens: version 2 of the terms, privacy notice and data processing agreement is published (version 1 accepts only Hungarian billing addresses and names forints).
   The Owner decided on 2027-01-02 to open Hungary first.
   `invoice_data_manage` must be in `PRODUCTION_OWNER_MUTATIONS` (own Owner approval): without it no foreign invoice can be decided or recorded ([INVOICE_DATA.md](INVOICE_DATA.md)).
9. Release, then a separate Owner GO to set the switches and rebuild the config cache. Check `/checkout` with a non-invited e-mail, then System.

## Acceptance and order confirmation

- One tick accepts the terms and the data processing agreement. The exact version and SHA-256 of both are stored on the order (`checkout_intents`) and, after payment, in `legal_document_acceptances`.
  Above it the page lists what must be pointed out separately: automatic renewal, electronic invoice, transfer to a later company, and for companies the liability limit.
  These sentences (`checkout.legal.points`) repeat the terms in `docs/legal-drafts/`: change them together.
- Once the paid subscription is active, the customer gets **one e-mail with the whole contract**: order, fee, coupon, early-start request, withdrawal, and the full text of the accepted versions
  (`App\Mail\OrderConfirmation`, in the language of the order). It is sent only for orders with accepted terms, so invited purchases before publication are unchanged.
- If it does not go out, Owner Admin → System asks for attention. After fixing the cause: `php artisan billing:emails:drain --retry-order-confirmations`.
- Legal documents may contain h2–h4 headings and tables (`HtmlSanitizer::cleanDocument()`); other owner content may not.

## Foreign buyers

Built on the proposals of 2026-12-23 for the accountant and the lawyer; adjust after their answers. Open since 2027-01-02 (`PRODUCTION_FOREIGN_SALES_ENABLED`), to be used only together with version 2 of the terms, which version 1 (Hungarian addresses only) would contradict.

- **Who may order** is one list, `config/foreign_sales.php`, read by `App\Release\BuyerEligibility`: Hungary and the other 26 EU member states anyone; Switzerland companies only;
  every other country closed. Private EU buyers: Owner decision 2027-01-02, `foreign_sales.eu_private_buyers`; they give no declaration and no number. It always binds the production Owner profile, invited buyers included; elsewhere only with `FOREIGN_SALES_RULES_ENFORCED=true`.
- **A company from abroad** ticks that it orders for its business (`checkout_intents.business_purpose_declared_at`) and gives an identifier. `App\Checkout\ForeignBuyerCheck` decides
  before a coupon is reserved or anything is created at Stripe.
- **EU VAT number:** confirmed by VIES at the order. Not valid: refused. No answer, or too many questions: the order waits and the buyer is told to try later; an unchecked number never
  passes. The confirmation (`vat_validations`, encrypted, unchangeable) is linked to the order. A direct answer not older than 15 minutes is used again.
  VIES may return no name or address, or a name that differs from the company name: the order goes on, and a person must look at it before the invoice. The invoice data page shows it and holds the payment back until the Owner decides ([INVOICE_DATA.md](INVOICE_DATA.md)).
  `checkVat` is used, not `checkVatApprox`: a consultation number needs the VAT number of the one who asks. The seller has one now; until this is built, a person asks VIES by hand with it before an EU company's invoice.
- **Swiss companies:** the form and the check digit of the UID. The register (uid.admin.ch) is checked by a person before the first invoice.
- **What the buyer is told:** the pricing table says who may order from abroad; the order page tells a company from abroad that it pays the tax due in its country and that Hungarian courts decide.
- **Signed-in customers** are checked with the type, company name, number and country in their profile; the country of the order must be the same.

## Private buyers (45/2014. (II. 26.) Korm. rendelet)

- **Withdrawal form** `/withdrawal`, linked in the footer and on the subscription page, no sign-in. It opens with the portal and stays open when the
  sale is paused. It stores the statement (`withdrawal_statements`), e-mails a receipt with the content and time, and e-mails every verified Owner login.
  **It cancels and refunds nothing.** Owner steps within 14 days of receipt: compare it with the order, cancel the subscription in Stripe, refund the
  amount due, reply. Every statement is stored. At most 3 receipts a day go to one address, and 30 receipts and 30 Owner notices an hour in all; the rest wait for `withdrawals:send-pending`, which puts them together (one mail per address, one for the Owner), and System asks for attention while any wait. The waiting ones have their own allowance of the same size (so at most 60 receipts and 60 notices an hour in all), so a flood of new statements cannot hold them back. Variants with a `+` share one daily limit, so they cannot flood a mailbox; a plain address and a known customer keep their own. Owner Admin → Withdrawals lists every statement with its 14-day deadline, also when a mail is lost or late (surface `customers_read`); System shows how many arrived in the last 30 days.
  Statements are kept as legal evidence. The privacy export and the anonymiser do not cover `withdrawal_statements`: handle them by hand in a privacy request.
- **Termination form** `/termination` ("Cancel contracts here" / "Szerződés felmondása"), for § 312k BGB: German consumers must be able to end a
  contract online without signing in; without it they could terminate at any time without notice. Open to everybody, linked in every page's footer, on the
  subscription page and in the order confirmation. It opens and closes with the withdrawal form and uses the same table (`kind = termination`), mails
  and command, with its own mail allowance. The page shows the whole statement with its time once more, to be saved or printed.
  **It cancels nothing**, because the sender is not proven. Owner steps before the next charge: compare with the order, set the subscription to end
  on the day shown, and when no exact day is shown, write it to the address in the customer's record, never to another address typed in the form. The exact end of the paid period goes only into the mails, and only when
  the address belongs to a customer with exactly one running, paid subscription. A cancellation for good cause counts at once (or from the chosen day): check whether a
  refund is due (terms, section 10).
  **Going back to a release before this form:** keep the columns (never run the migration's `down()` once a termination exists, it deletes evidence), run
  `withdrawals:send-pending` and let the queue empty first, and handle the terminations already stored by hand: the older code shows and mails them as withdrawals.
- **Order button** says "Megrendelés fizetési kötelezettséggel" / "Order with obligation to pay".
- **Start within the 14 days:** while the sale is switched on, a private buyer must tick an express request; the time is stored on the order
  (`checkout_intents.early_start_requested_at`). Companies do not see it.

The foreign-sale rule uses the declared billing country (and, for a signed-in customer, the country on file). Stripe is not asked for the address:
tell the accountant that it rests on self-declaration.

A staff e-mail address cannot be used to buy: it gets the same answer as an existing customer.

To close: `PRODUCTION_PUBLIC_CHECKOUT_ENABLED=false` and rebuild the config cache. Then check the three homepage sections above in Owner Admin → Content. Open Stripe Checkout pages can still be paid until they expire.
