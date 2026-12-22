# Public purchase on production

Owner decision 2026-12-22: build the self-service purchase closed, open it later with a separate GO. Everything below is **off by default**.
Until then only the invited e-mails (docs/PRODUCTION_PILOT.md) can buy, and every plan button leads to contact.

There is no separate registration. The signed Stripe webhook creates the account after payment and sends the activation link.

## Switches (production `.env`, strict: only true/1/on/yes)

| Variable | Opens |
|---|---|
| `PRODUCTION_CUSTOMER_PORTAL_OPEN` | the portal for every activated customer, password reset for customers, cancel / undo cancel, the card-change page and the consumer withdrawal form. (Invited customers can reset their password without it.) Leave it on when the sale is paused: paying customers must keep their portal. |
| `PRODUCTION_PUBLIC_CHECKOUT_ENABLED` | checkout for anyone, and the plan buttons on `/hu/`, `/en/` and `/pricing`, while every precondition below holds |
| `PRODUCTION_FOREIGN_SALES_ENABLED` | live purchases from a billing country other than Hungary. Also binds invited buyers. Only after the accountant's written answer. |
| `BACKUP_SCHEDULER_ALL_WEBSITES` | scheduled backups for every website instead of `BACKUP_SCHEDULER_WEBSITE_IDS` |
| `BACKUP_SERVICE_END_DELETION_ENABLED` | deletes the stored backups of an ended subscription after 30 days or longer |
| `MAIL_OWNER_PAYMENT_NOTICES_ENABLED` | an e-mail to the Owner after every paid subscription invoice, so the invoice can be issued by hand in Számlázz.hu |

The pilot (`PRODUCTION_PILOT_ENABLED`, at least one invited e-mail, consistent Stripe keys) stays the outer gate of all of them.

## Preconditions (`App\Release\PublicPurchase::problems()`)

One missing item keeps the sale closed. Owner Admin → System shows the codes.

- `pilot_closed`, `stripe_not_live`, `customer_portal_closed`
- `backup_scheduler_*`: scheduled backups must run, and for every website (the plans promise them)
- `backup_deletion_after_service_end_off`: the terms promise the deletion of backups after the contract ends
- `owner_payment_notice_off`
- `terms_missing_*`, `terms_acceptance_not_required_*`, `privacy_missing_*`, `cookies_missing_*`: published in both languages; terms with "acceptance required before checkout"

If a legal text is withdrawn or a switch is turned off, the sale closes by itself at the next request; the portal does not.

## What stays closed

`/register`, the bare `/checkout`, plan changes, restore, privacy export, recovery offers, VAT check. The operator's manual scan and backup
still need the website in `PRODUCTION_OPERATOR_WEBSITE_IDS`: add each new customer's website there (one line, config cache rebuild).

## Before opening

1. `BACKUP_SERVICE_END_DELETION_ENABLED` on, after a `backup:delete-after-service-end --dry-run` ([BACKUP_ENGINE.md](BACKUP_ENGINE.md), "Deletion after the service ends").
2. Legal texts reviewed by a lawyer, approved and published by the Owner in both languages.
3. The Owner's first real purchase and refund, followed end to end (docs/STRIPE_LIVE_SWITCH.md).
4. Stripe card-change page configured in live mode (`STRIPE_PAYMENT_METHOD_PORTAL_CONFIGURATION`); without it that button answers "unavailable".
5. Homepage texts that say the service starts with getting in touch (FAQ, "How it works", final CTA) updated.
6. Release, then a separate Owner GO to set the switches and rebuild the config cache. Check `/checkout` with a non-invited e-mail, then System.

## Private buyers (45/2014. (II. 26.) Korm. rendelet)

- **Withdrawal form** `/withdrawal`, linked in the footer and on the subscription page, no sign-in. It opens with the portal and stays open when the
  sale is paused. It stores the statement (`withdrawal_statements`), e-mails a receipt with the content and time, and e-mails every verified Owner login.
  **It cancels and refunds nothing.** Owner steps within 14 days of receipt: compare it with the order, cancel the subscription in Stripe, refund the
  amount due, reply. Every statement is stored. At most 3 receipts a day go to one address, and 30 receipts and 30 Owner notices an hour in all; the rest wait for `withdrawals:send-pending`, which puts them together (one mail per address, one for the Owner), and System asks for attention while any wait. The waiting ones have their own allowance of the same size, so a flood of new statements cannot hold them back. Owner Admin → Withdrawals lists every statement with its 14-day deadline, also when a mail is lost or late (surface `customers_read`); System shows how many arrived in the last 30 days.
  Statements are kept as legal evidence. The privacy export and the anonymiser do not cover `withdrawal_statements`: handle them by hand in a privacy request.
- **Order button** says "Megrendelés fizetési kötelezettséggel" / "Order with obligation to pay".
- **Start within the 14 days:** while the sale is switched on, a private buyer must tick an express request; the time is stored on the order
  (`checkout_intents.early_start_requested_at`). Companies do not see it.

The foreign-sale rule uses the declared billing country (and, for a signed-in customer, the country on file). Stripe is not asked for the address:
tell the accountant that it rests on self-declaration.

A staff e-mail address cannot be used to buy: it gets the same answer as an existing customer.

To close: `PRODUCTION_PUBLIC_CHECKOUT_ENABLED=false` and rebuild the config cache. Open Stripe Checkout pages can still be paid until they expire.
