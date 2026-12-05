# Production pilot surface

The production site runs the `production_owner` release profile: only the Owner area is open, the public marketing pages
are served, everything else is a 404. For the controlled pilot (one invited customer, Stripe **test mode**) the same
profile can open a fixed, method-exact set of paths. It is not a profile of its own, so every identity, host, header and
database check of `ProductionOwnerProfile` still runs first (`App\Release\ProductionPilot`).

## Switches (production `.env`)

| Variable | Meaning |
|---|---|
| `PRODUCTION_PILOT_ENABLED=true` | master switch; inert unless `production_owner` is eligible |
| `PRODUCTION_PILOT_ALLOWED_EMAILS=a@x.tld,b@y.tld` | invited billing e-mails; a checkout can only be started with one of them |
| `STRIPE_*` | sandbox keys (`sk_test_`/`rk_test_`, `pk_test_`), `STRIPE_MODE=test`, `STRIPE_ALLOW_LIVE_MODE=false`, webhook secret set |

Any unmet condition closes the whole pilot surface again (404). Going live with Stripe is a separate decision and
requires removing this gate's test-mode requirement in code, never a config flip.

## What opens

GET `/login`, `/checkout?product=…` (the bare `/checkout` stays 404), `/checkout/success`, `/checkout/cancel/{id}`,
`/account/activate/{token}`, and an explicit list of customer-area pages: `/account`, `/account/websites` (+ `new`,
`options`, `{id}`, `{id}/backups`), `/account/connector/download`, `/account/subscription`, `/account/subscriptions/{id}`,
`/account/billing`, `/account/profile`, `/account/legal-documents`. POST: `/login`, `/logout`, `/checkout`,
`/checkout/promotion-preview`, `/account/activate`, `/stripe/webhook`, `/account/websites` and
`/account/websites/{id}/{compatibility-check|pairing-code|disconnect|backups|admin-access}` (+ admin-access revoke),
`/account/legal-documents/{id}/accept`; PUT `/account/profile`; the Connector API with its exact methods.

Deliberately closed: recovery offers, VAT verification (it calls the live EU VIES service), privacy requests, website
purchase/assign, subscription changes and the payment-method portal, restore, full-admin access, backup download
grants. Routes keep their own guards, roles and CSRF. `/register`, the bare `/api`, `/operator`, `/staff/activate/…`
and every other path stay 404. Forwarded headers, a foreign host or plain HTTP still produce 404. Method overrides remain rejected globally,
with one exact pilot-only exception: the shipped profile form sends real POST with `_method=PUT` to exactly
`/account/profile`. This exception requires all pilot prerequisites; the route still checks authentication,
customer identity, invitation membership and CSRF before updating. POST → PATCH/DELETE, other paths (including
Connector uploads), and the same override with the pilot disabled remain 404. The other pilot-allowlisted
customer forms use real POST; no other PUT/PATCH/DELETE form override needs an exception.

## Invitation

`EnsureInvitedPilotCustomer` is on the checkout store/preview routes and on the whole customer area. The identity it
checks is the effective one: a signed-in customer's own login e-mail (a posted e-mail is ignored), otherwise the
posted e-mail. Removing an address from `PRODUCTION_PILOT_ALLOWED_EMAILS` stops that customer's portal and purchases.
It is a no-op whenever the pilot is off. The Stripe webhook is signature- and livemode-checked and creates customers
only from checkout sessions this application started.

## Release helper

Anonymous GET `/login` now answers 200 and `/account` 302 while the pilot is on. Helper 2.1.39 expects exactly that
(and 404 on every other denied route) only when the shared `.env` pins `MARKETING_RELEASE_PROFILE=production_owner`
and exactly one `PRODUCTION_PILOT_ENABLED=true`; otherwise the strict table applies.
