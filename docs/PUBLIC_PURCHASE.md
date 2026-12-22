# Public purchase on production

Owner decision 2026-12-22: build the self-service purchase closed, open it later with a separate GO. Everything below is **off by default**.
Until then only the invited e-mails (docs/PRODUCTION_PILOT.md) can buy, and every plan button leads to contact.

There is no separate registration. The signed Stripe webhook creates the account after payment and sends the activation link.

## Switches (production `.env`, strict: only true/1/on/yes)

| Variable | Opens |
|---|---|
| `PRODUCTION_CUSTOMER_PORTAL_OPEN` | the portal for every activated customer, password reset for customers, cancel / undo cancel, and the card-change page. Leave it on when the sale is paused: paying customers must keep their portal. |
| `PRODUCTION_PUBLIC_CHECKOUT_ENABLED` | checkout for anyone, and the plan buttons on `/hu/`, `/en/` and `/pricing`, while every precondition below holds |
| `PRODUCTION_FOREIGN_SALES_ENABLED` | live purchases from a billing country other than Hungary. Also binds invited buyers. Only after the accountant's written answer. |
| `BACKUP_SCHEDULER_ALL_WEBSITES` | scheduled backups for every website instead of `BACKUP_SCHEDULER_WEBSITE_IDS` |
| `MAIL_OWNER_PAYMENT_NOTICES_ENABLED` | an e-mail to the Owner after every paid subscription invoice, so the invoice can be issued by hand in Számlázz.hu |

The pilot (`PRODUCTION_PILOT_ENABLED`, at least one invited e-mail, consistent Stripe keys) stays the outer gate of all of them.

## Preconditions (`App\Release\PublicPurchase::problems()`)

One missing item keeps the sale closed. Owner Admin → System shows the codes.

- `pilot_closed`, `stripe_not_live`, `customer_portal_closed`
- `backup_scheduler_*`: scheduled backups must run, and for every website (the plans promise them)
- `owner_payment_notice_off`
- `terms_missing_*`, `terms_acceptance_not_required_*`, `privacy_missing_*`, `cookies_missing_*`: published in both languages; terms with "acceptance required before checkout"
- `withdrawal_form_missing`: the consumer's online withdrawal form (route `withdrawal.create`) does not exist yet

If a legal text is withdrawn or a switch is turned off, the sale closes by itself at the next request; the portal does not.

## What stays closed

`/register`, the bare `/checkout`, plan changes, restore, privacy export, recovery offers, VAT check. The operator's manual scan and backup
still need the website in `PRODUCTION_OPERATOR_WEBSITE_IDS`: add each new customer's website there (one line, config cache rebuild).

## Before opening

1. Consumer milestone (45/2014. (II. 26.) Korm. rendelet): online withdrawal form with confirmation e-mail (22. §), order button that states the
   payment obligation (15. § (2), otherwise the contract is void), express request to start the service within the 14 days.
2. Legal texts reviewed by a lawyer, approved and published by the Owner in both languages.
3. The Owner's first real purchase and refund, followed end to end (docs/STRIPE_LIVE_SWITCH.md).
4. Stripe card-change page configured in live mode (`STRIPE_PAYMENT_METHOD_PORTAL_CONFIGURATION`); without it that button answers "unavailable".
5. Homepage texts that say the service starts with getting in touch (FAQ, "How it works", final CTA) updated.
6. Release, then a separate Owner GO to set the switches and rebuild the config cache. Check `/checkout` with a non-invited e-mail, then System.

To close: `PRODUCTION_PUBLIC_CHECKOUT_ENABLED=false` and rebuild the config cache. Open Stripe Checkout pages can still be paid until they expire.
