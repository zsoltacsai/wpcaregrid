# Launch preparation for the Owner: live Stripe account and legal texts (2026-12-08)

Purpose: everything the Owner has to do or decide outside the repository before the first paying customer, in the order that blocks the least. Companion to
[STRIPE_LIVE_SWITCH.md](STRIPE_LIVE_SWITCH.md) (the technical switch, step by step) and [PRODUCTION_READINESS_REVIEW.md](PRODUCTION_READINESS_REVIEW.md) (blockers 1 and 3).
Nothing here enables anything; no value or key belongs in this file.

## Part A: Live Stripe account worksheet

Stripe's own screens change, so this lists *what* must be true, not where to click. Claude does the repository and host steps after each item.

### A1. Account activation (Owner, Stripe dashboard)

| # | Item | Done when | Notes |
|---|---|---|---|
| 1 | Business profile | Stripe shows the account as activated for live payments | Legal entity today: the sole trader under AAM. When the business moves to a Kft, **the Stripe account's legal entity, bank account and tax details change**: decide with the accountant whether to open the Stripe account for the Kft from the start to avoid migrating live subscriptions later (see [TAX_RATE_SWITCH.md](TAX_RATE_SWITCH.md), PROJECT_STATUS "Kft switch" TODO). |
| 2 | Bank account and payout schedule | A payout account in HUF is verified; payout currency behaviour for EUR/USD/GBP chosen | Decide whether foreign-currency balances are kept or converted at Stripe's rate; the invoice rate is separate (Számlázz.hu, MNB). |
| 3 | Public business details | Name, support e-mail, support phone/URL and statement descriptor are the real ones | The descriptor is what customers see on their card statement; keep it recognisably "WP CareGrid". |
| 4 | Customer receipts | Decide whether Stripe sends payment receipts in addition to our invoice | Our invoice (Számlázz.hu) is the legal document; a Stripe receipt is only a payment confirmation. |
| 5 | Radar and 3-D Secure | Defaults reviewed; decide whether to block/review payments by country | No automation depends on it. |
| 6 | Notification e-mail | A monitored mailbox receives Stripe account and dispute notices | Disputes and refunds are handled in the dashboard; the application records a marker for the Owner from `charge.refunded` and `charge.dispute.created/closed` (part of the twelve-event list) and takes no action itself. |
| 7 | Tax settings | **Stripe Tax stays off** | The charge is the final price; VAT/AAM is handled by the invoice provider. Turning Stripe Tax on would add tax on top and break the one-price-source rule. |
| 8 | Payment methods | Cards (and any wallet) the Owner wants; no method that is asynchronous or hard to reconcile unless the webhook coverage is understood | `checkout.session.async_payment_*` events are already handled. |
| 9 | Customer portal | Decide whether the Stripe-hosted portal is used at all | The product's own customer area does not link to it; leave off unless decided. |

### A2. What Claude needs from the Owner, and how

All by one-time card (`request_secret`), never chat or repository:

1. Live secret key `sk_live_...` (not a restricted key: the gate refuses `rk_live_`), publishable key `pk_live_...`.
2. Live webhook signing secret `whsec_...` after the endpoint exists (A3 item 2).
3. A statement that account activation (A1 items 1-3, 6) is finished.

### A3. Order of the technical steps

1. Rehearse on test keys on the exact release (Claude, STRIPE_TEST_MODE.md): purchase, decline, replay, cancellation.
2. Live webhook endpoint `https://wpcaregrid.com/stripe/webhook` with exactly the twelve events listed in STRIPE_TEST_MODE.md (Owner in Stripe; copy the signing secret to the card).
3. Live Products/Prices: 2 Products and 12 Prices per currency, 48 in total (Owner > Pricing > Stripe Catalogue, or by hand). The Catalogue apply needs `STRIPE_CATALOGUE_LIVE_APPLY_APPROVED=true` for the apply only.
4. Host `.env` changes, last two in this order: `STRIPE_ALLOW_LIVE_MODE=true` + `STRIPE_MODE=live`, then `PRODUCTION_PILOT_STRIPE_LIVE_APPROVED=true` (Claude through the release path; the pilot is closed with 404 in between by design).
5. `pricing:verify-stripe` must print `ok` for every price, `system:check` green.
6. **First live purchase = Hungarian, HUF, invited e-mail, low value, then refund it** and record the result. Non-HU live checkout waits for the accountant's written answers (decision pack in docs/tax).

### A4. Owner decisions that block or shape live money

| Decision | Why it matters | Default if undecided |
|---|---|---|
| Refund and dispute process | Dashboard-only today; the customer terms must say when refunds are given | No automatic refunds; manual in Stripe |
| Dunning grace (when service stops after failed payments) | Backups/updates continue or stop; must match the terms | Stripe's retry schedule decides subscription state; service follows `invoice.payment_failed` |
| Customer handling on a live rollback | Live subscriptions stay in Stripe if we close the gate | Open |
| When checkout opens beyond invited e-mails | Separate release profile, separate GO | Closed (invited only) |
| Stripe account legal entity (sole trader vs Kft) | See A1 item 1 | Sole trader under AAM |

## Part B: Legal texts, a fact sheet for counsel

The repository holds the **workflow** (draft, approval with a reference, publication with an effective date, per-customer acceptance, history, English and Hungarian), not reviewed legal text.
Document types in `LegalDocumentCatalog`: `terms_of_service` (/terms), `privacy_notice` (/privacy), `cookie_notice` (/cookie-policy), `dpa` (/dpa). Texts are entered in Owner Admin and need both locales (`en`, `hu`). Acceptance modes: disabled, notice only, required before checkout, required before account use. Nothing below is legal advice or draft legal text; it is the product facts the texts have to match and the questions counsel must answer.

### B1. Documents still outside the four types (decide with counsel)

- Imprint / company details (name, seat, registration or sole-trader number, tax number, contact, hosting provider information as required for Hungarian e-commerce).
- Consumer withdrawal information for B2C online contracts, or an explicit B2B-only statement. The service is aimed at businesses, but a sole trader or private person can still buy it: decide the customer-type rule (checkout asks for customer type and tax identifier handling is already built).
- Refund policy and complaint handling.

### B2. Product facts the terms must reflect (all from CLAUDE.md and the docs; nothing here may be softened or exaggerated)

| Topic | Fact | Source |
|---|---|---|
| What is sold | Recurring WordPress/WooCommerce maintenance: backups, updates, monitoring, security checks, support. Custom development is separate paid work. No unlimited development. | CLAUDE.md sections 5, 6 |
| Plans and prices | Three WordPress and three WooCommerce plans, monthly or annual (annual = 10 monthly payments). Fixed prices per currency (HUF, EUR, USD, GBP); billing country decides the market; the server resolves the price. | config/pricing.php |
| Backup frequency | WordPress: monthly (Basic), weekly (Business), daily (Secure). WooCommerce: weekly (Basic), daily (Business and Secure). Only a verified backup counts. | CLAUDE.md section 5, 16 |
| Restore | **No self-service or promised automatic restore at launch.** Staff give technical help on request; no recovery time or success is promised. | Owner decision 2026-12-08; docs/RESTORE_HEALTH_RECOVERY_DESIGN.md |
| Updates | Pre-update backup where the plan requires it; if it fails, the update does not run (`BACKUP_REQUIRED_FAILED`). A health check is not a functional check; say which checks run per plan. | CLAUDE.md sections 8, 16 |
| Third-party licences | Licences for third-party plugins and themes are the customer's responsibility; we record and notify but never renew silently. | CLAUDE.md section 7 |
| Security | Detection and reporting; remediation is controlled, needs a verified backup and authorisation, and is **disabled at launch**. No guarantee of a malware-free or unhackable site. | CLAUDE.md sections 19, 32 |
| Access | The customer never gives us WordPress, hosting, FTP or database passwords. Maintenance access is a restricted role; temporary full admin is explicit, short-lived and audited. Staff can act on a customer's site only through whitelisted job types. | CLAUDE.md sections 11, 17 |
| Changes during an incident | The terms must cover changes made to the site during an incident (readiness item R8). | PRODUCTION_READINESS_REVIEW |
| Availability | Single application server, no standby; the 4 h recovery target is an aim, not a promise. | PRODUCTION_READINESS_REVIEW section 9 |
| Invoicing | Invoices through Számlázz.hu under AAM wording (until a company switch); foreign-currency invoices show the MNB rate. | docs/SZAMLAZZ_HU_INTEGRATION.md |
| Payments | Stripe processes payments; Stripe is authoritative for subscription state; a browser success page is not proof of payment. | CLAUDE.md section 13 |

### B3. Privacy notice and DPA facts (processing map for counsel)

- **Roles:** for customer account and billing data we are the controller; for the content of a customer's website we process on their behalf (processor). The DPA exists for that second role; its audience flag must include everyone before /dpa is shown.
- **Data we hold:** login (e-mail, password hash, optional MFA for staff), customer and billing identity (name, address, tax identifier encrypted), subscription and invoice records, site inventory (WordPress/plugin/theme versions), health and security findings, activity log, **website backups (full files and database, which can contain end-customer personal data)**, optional temporary admin sessions.
- **Sub-processors in use or planned:** Stripe (payments), Számlázz.hu (invoicing), Hetzner (hosting, S3-compatible backup storage, Germany), the transactional e-mail provider, Better Stack (uptime monitoring, no customer data), the server host. Counsel must confirm the list and the transfer position for any non-EU provider.
- **Backup storage:** customer backups are encrypted at rest (server-side with a customer-independent key held by the Owner); platform database backups are encrypted with a separate key. Staff may download backup objects only through an internal, audited, permission-gated path to give support; customers are not shown that path.
- **Retention:** open Owner/counsel decision for cancelled accounts, backups, logs and audit data (readiness blocker 3); export, rectification and erasure routes exist in the product but are closed on production until retention rows and queue prerequisites are verified.
- **Cookies:** the public site and customer area cookies (session, language, consent if analytics exist: `marketing_analytics` config); counsel decides the notice from the actual cookie list (produce it from the running site, not from memory).

### B4. Questions to put to counsel and the accountant

1. Is the service B2B only? What happens if a consumer buys (withdrawal right on a digital service, information duties)?
2. Required imprint content and where it is displayed; minimum content for terms, privacy notice and DPA in Hungarian and English.
3. Liability cap and exclusions for a maintenance service that may change a customer's site; incident-time changes (R8).
4. Retention schedule for cancelled accounts, backups, invoices (statutory), logs and audit events.
5. Is the per-customer acceptance mode "required before checkout" or "required before account use", and how are existing invited pilot users handled?
6. Refund and dispute rules; dunning grace period.
7. Sole trader versus Kft: which entity contracts today and which after the switch; contract assignment wording so customers do not have to re-accept (see TAX_RATE_SWITCH.md).
8. The accountant's decision pack ([tax/WPCareGrid_Accountant_Decision_Pack_HU.md](tax/WPCareGrid_Accountant_Decision_Pack_HU.md)): AAM wording, place of supply, OSS/SME for non-HU customers. Launch is not blocked by the non-HU answers if the first live purchases are Hungarian.

### B5. What Claude does once texts exist

Load each text as a draft in Owner Admin (both locales), record the counsel reference as the approval reference, publish with an effective date, set the acceptance mode, confirm `/terms`, `/privacy`, `/cookie-policy`, `/dpa` resolve in `en` and `hu`, and update the customer-facing pages that currently describe restore or security (docs/PRODUCTION_READINESS_REVIEW.md item R8). Drafts for counsel, requested by the Owner on 2026-12-22, are in [legal-drafts/](legal-drafts/README.md); nothing is published without counsel's review and the Owner's approval.

## Order of work for the Owner

1. Stripe account activation (A1) and the entity question (A1 item 1): lead time is days.
2. Engage counsel with Part B (B1, B2, B3, B4): lead time is weeks; start now.
3. Accountant answers (decision pack) in parallel.
4. Then Claude runs the technical steps in A3 in one session; the first real purchase is Hungarian, low value, refunded.
