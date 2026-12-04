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
`/account/activate/{token}`, `/account/**`; POST `/login`, `/logout`, `/checkout`, `/checkout/promotion-preview`,
`/account/activate`, `/account/**`, `/stripe/webhook`; the Connector API with its exact methods (`/api/v1/connector/…`).
Routes keep their own guards, roles and CSRF. `/register`, the bare `/api`, `/operator`, `/staff/activate/…` and every
other path stay 404. Method spoofing, forwarded headers, a foreign host or plain HTTP still produce 404.

## Release helper

Anonymous GET `/login` now answers 200 and `/account` 302 while the pilot is on. Helper 2.1.39 expects exactly that
(and 404 on every other denied route) only when the shared `.env` pins `MARKETING_RELEASE_PROFILE=production_owner`
and exactly one `PRODUCTION_PILOT_ENABLED=true`; otherwise the strict table applies.
