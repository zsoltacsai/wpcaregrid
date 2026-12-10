# Stripe live switch (production pilot)

Status 2026-12-08: **code ready, live not enabled.** Production stays in Stripe test mode until the Owner gives an
explicit GO and completes the checklist below. Nothing here needs a live key to build or test.

## What the code does

`ProductionPilot::stripeProblems()` decides whether the pilot surface (customer area, checkout, Stripe webhook,
Connector) is open. It always requires **one consistent mode**:

| Mode | Switch | Secret key | Publishable key (if set) | `STRIPE_ALLOW_LIVE_MODE` | `STRIPE_MODE` |
|---|---|---|---|---|---|
| test (default) | none | `sk_test_` or `rk_test_` | `pk_test_` | `false` | `test` |
| live | `PRODUCTION_PILOT_STRIPE_LIVE_APPROVED=true` | `sk_live_` only | `pk_live_` | `true` | `live` |

- The live approval is read strictly (`StrictBool`: only `true/1/on/yes`), defaults off and is inert unless the
  `production_owner` profile is eligible.
- Live keys **without** the approval, the approval **with** test keys, a mixed key set, a wrong mode or an empty webhook
  secret each close the whole pilot surface (404). Reason codes are fixed (`stripe_secret_not_live`, `stripe_live_mode_not_allowed`, ...), never values.
- The invited-e-mail restriction is unchanged: with live money only an invited billing e-mail can start a checkout.
  Opening checkout to the public is a **different, later decision** (a new release profile), not this switch.
- A restricted live key (`rk_live_`) is refused on purpose: this gate accepts only `sk_live_` (stricter than some gateways).
- Lower layers already refuse a key/mode mismatch: webhook (`AcceptStripeWebhook`: signature, `livemode`, key mode),
  price verifier (stored prices of the other mode), catalogue guard (separate `STRIPE_CATALOGUE_LIVE_APPLY_APPROVED`).

## Currency scope

Owner decision 2026-12-08: **launch in all currencies** (HUF, EUR, USD, GBP), not HUF only. The fixed prices already exist in
`config/pricing.php` (no conversion, no exchange rates, no IP-based choice); Hungary stays HUF, every other billing country picks
EUR, USD or GBP. Consequences for this checklist:

- Step 3 creates 12 prices per currency (48 in total) and `pricing:verify-stripe` must print `ok` for all of them in live mode.
- The amounts are fixed per currency (EUR/USD/GBP prices are not HUF amounts converted), so no conversion decides what is charged. A foreign-currency *invoice* still carries an exchange rate and the publishing bank in the Számlázz.hu header (their Agent documentation); the invoice uses the bank MNB and Számlázz.hu applies its current MNB rate automatically (verified on the TEST account, EUR/AAM). Whether that treatment is acceptable per scenario remains an accountant question, not a price.
- Selling outside Hungary needs the accountant's answers on place of supply, OSS/SME, VAT treatment and the invoice exchange rate
  ([docs/tax/WPCareGrid_Accountant_Decision_Pack_HU.md](tax/WPCareGrid_Accountant_Decision_Pack_HU.md)). Non-HU `tax_treatment` is
  `undetermined` today, and foreign-currency invoices use the provider's MNB rate (no explicit rate); the per-invoice approved tax decision still applies
  ([SZAMLAZZ_HU_INTEGRATION.md](SZAMLAZZ_HU_INTEGRATION.md)). **Taking a real non-HU payment before those answers exist would create
  an invoice and tax problem, so the first live purchase (step 9) is Hungarian, in HUF.** Opening non-HU checkout in live mode needs the
  accountant's written answers first (Owner).

## Checklist (Owner unless marked)

Do not skip a step or change the order. Every config change is one line in the production `.env`, then a config-cache rebuild
and `system:check`.

1. **GO and prerequisites:** Stripe account activated (business details, bank account, payout), Radar, receipts and the notification e-mail monitored. Invoice path decided (blocker 2): a paid subscription needs a compliant invoice before any real customer pays.
2. **Rehearse on test keys first (Claude):** one purchase on the exact release, decline, replay, cancellation (STRIPE_TEST_MODE.md).
3. **Live Products and Prices:** two Products (WordPress, WooCommerce) and 12 HUF Prices matching `config/pricing.php` (amounts, monthly/annual). Via Owner > Pricing > Stripe Catalogue (needs `STRIPE_CATALOGUE_LIVE_APPLY_APPROVED=true` for the apply, then back to `false`) or by hand in the dashboard.
4. **Live webhook endpoint:** `https://wpcaregrid.com/stripe/webhook`, with the twelve events in STRIPE_TEST_MODE.md. Create the endpoint in the Dashboard (note its signing secret), then check it with `php artisan stripe:webhook-endpoint --confirm-live` and, if it differs, fix it with `--apply --confirm-live` (asks for confirmation; needs `STRIPE_ALLOW_LIVE_MODE=true`, so run it after step 7, or do the one-time edit in the Dashboard before). The key needs Webhook Endpoints read/write. The live apply is an Owner decision.
5. **Keys by card, never chat or repo** (or, from the release that carries PR #602 (after the vendor generations, together with #593; no environment change), typed by the Owner in Owner > Integrations: stored encrypted, takes precedence over `.env`, cannot be cleared on production. The form accepts only a standard `sk_` secret key (not a restricted `rk_` key) of the server's current `STRIPE_MODE`, so live keys can be typed only after `STRIPE_MODE=live` is set; `STRIPE_ALLOW_LIVE_MODE=true` is still needed for any live key to be used (both are the first part of step 7), and before `PRODUCTION_PILOT_STRIPE_LIVE_APPROVED=true`; replacing a key needs a queue worker restart, see step 7): Claude requests `sk_live_...`, `pk_live_...` and the live `whsec_...`. Old test values go to `/root/*.bak` (keep for rollback).
6. **Price IDs:** put the live Product/Price IDs into the `STRIPE_PRODUCT_*` / `STRIPE_PRICE_*` variables (all enabled currencies, each Price in its own currency).
7. **Last two changes, in this order:** `STRIPE_ALLOW_LIVE_MODE=true` and `STRIPE_MODE=live`, then `PRODUCTION_PILOT_STRIPE_LIVE_APPROVED=true`. Rebuild config, jobs reopened. The pilot is closed (404) in between, which is the intended safe state. If the live keys are typed in Owner > Integrations, do it between the two changes (mode first, then the keys, then the approval): the form refuses a live key while the server is in test mode. After any key replacement run `php artisan queue:restart` (long-running queue workers keep the key they booted with, up to their `--max-time` of 1 hour, 4 hours for backups; web requests and the scheduler use the new key at once).
8. **Verify (Claude):** `php artisan pricing:verify-stripe` prints `ok` for all HUF prices in live mode; `system:check`; the Owner System page shows Stripe `live`; `/login` answers as before; external `/operator` stays 404.
9. **One real low-value purchase by the Owner (invited e-mail)**, observed end to end: Stripe payment, signed webhook, account and activation mail, subscription row, invoice; then **refund it** in Stripe and check the resulting state. Record the result in PROJECT_STATUS.md.
10. **Only then** is a paying customer possible, and only after the separate decision that opens checkout beyond invited e-mails.

## Rollback

- Fast close: `PRODUCTION_PILOT_STRIPE_LIVE_APPROVED=false`, rebuild config. The whole pilot surface, **including `/stripe/webhook`**, returns 404. Stripe retries failed deliveries for a few days, so events during a short close are delivered after reopening; a long close means missed events, which are replayed from the Stripe dashboard (Resend).
- If the live catalogue was changed, `STRIPE_CATALOGUE_LIVE_APPLY_APPROVED` must be back to `false`.
- Back to test mode: also restore the saved test values (`STRIPE_*`, mode, `STRIPE_ALLOW_LIVE_MODE=false`). **A value stored in Owner > Integrations is stronger than `.env` and production cannot clear it:** restoring `.env` leaves the stored live key active and the pilot stays closed (`stripe_secret_not_test`) until the test keys are typed again in Owner > Integrations (secret, publishable and webhook secret; set `STRIPE_MODE=test` first and rebuild the configuration cache, otherwise the form still sees `live` and refuses the test keys), then run `php artisan queue:restart`. Do not rely on the `.env` rollback alone while any Owner-stored Stripe value exists.
- **Live subscriptions stay in Stripe.** Decide the customer handling (cancel and refund, or keep) before the first real customer exists. Owner decision, open.

## Open items before a live GO

- The webhook secret is only checked for presence: a test `whsec_` with live keys would pass the gate and live events would then be rejected by signature. `pricing:verify-stripe` and the real purchase in step 9 are the proof.
- Release helper: confirm the production release helper's environment checks accept the live set (it validated test-mode values until now). Check on a rehearsal release, not on the day.
- Refunds and disputes are decided and paid in the Stripe dashboard. The application only records a reconciliation marker for the Owner from `charge.refunded`, `charge.dispute.created` and `charge.dispute.closed` (three of the twelve events); it never refunds, cancels or issues a correction by itself ([BILLING_RECONCILIATION_MARKERS.md](BILLING_RECONCILIATION_MARKERS.md)). The Owner's process for acting on a marker is still an Owner decision.
- Dunning grace period (when service stops after failed payments) is an Owner decision.
