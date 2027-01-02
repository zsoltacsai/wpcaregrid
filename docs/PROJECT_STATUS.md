## Update — 2027-01-02, late night (public termination form, not released)

- Built: `/termination`, a contract can be cancelled without signing in (§ 312k BGB; [PUBLIC_PURCHASE.md](PUBLIC_PURCHASE.md), private buyers). One migration: five columns on `withdrawal_statements`. No switch: it opens with the customer portal, so it is live with the release.
- To go with the release or right after it: one row in the privacy notice (the reason and the requested day of a termination) and one sentence in section 10 of the terms (the form as a third way to cancel). Both need the Owner's approval and go to the lawyer with the open sheet.
- The first merge with reuse (#695) took 27 runner seconds instead of 7,855, and helper 2.1.44 accepts that run.

## Update — 2027-01-02, night (the foreign sale is open; less runner time)

- **Live release is `6d675f89`** (#694), released 2027-01-02 14:16 UTC with helper 2.1.44, PASS at the first try (receipt `deploy-957573463c9499c6e792-d5d84f6e3eec`, artifact `374d548a…`, no migration, vendor G9 reused). Previous live release `bf5d9a53`.
- **The foreign sale is open** (Owner GO): version 2 of the terms, the privacy notice and the data processing agreement is published in both languages, then `PRODUCTION_FOREIGN_SALES_ENABLED` was switched on. Anyone from the EU and companies from Switzerland can order in EUR, USD or GBP; the checkout offers 28 countries. To close it again: switch that one variable off; version 2 also covers the Hungarian sale.
- Before the first foreign-currency invoice: the notification about the exchange rate used has to be settled with the accountant.
- **Owner decision: less runner time** ([CI_RUNNER_TIME.md](CI_RUNNER_TIME.md)). One open pull request at a time, security and Dependabot updates first, and a merge no longer repeats the tests its pull request passed on the same tree. A pull request that leaves the Connector untouched runs 6 Connector lanes instead of 44. Every missing proof means the full run.
- 22 old pull requests (#218 to #673) were closed for this; their branches are kept and they can be reopened.
- Still open for the foreign sale, and by Owner decision no obstacle to it: the lawyer's and the accountant's signature on the prepared sheets, and the data processing agreement of one processor.
- Known limit: a payment without an invoice-data row is not counted towards the EU limit until the row is repaired.

## Update — 2027-01-02, evening (the Hungarian sale is open)

- **Anyone with a Hungarian billing address can buy since 2027-01-02 13:28 UTC** (Owner GO). Switched on: `PRODUCTION_PUBLIC_CHECKOUT_ENABLED`, `BACKUP_SCHEDULER_ALL_WEBSITES`, `MAIL_OWNER_PAYMENT_NOTICES_ENABLED`. `PublicPurchase::problems()` is empty. To pause: [PUBLIC_PURCHASE.md](PUBLIC_PURCHASE.md), last line; leave the portal on.
- **Live release is `bf5d9a53`** (#693), released 2027-01-02 13:28 UTC with helper 2.1.44, PASS at the first try (receipt `deploy-d48124657063ee7a8c2f-159f59ead5cd`, artifact `02cf7f35…`, no migration, vendor G9 reused). Previous live release `ce045b75`. The coupon fix works: the pilot subscription shows 899 HUF, reconciliation without failure.
- Each new customer's website must be added to `PRODUCTION_OPERATOR_WEBSITE_IDS` before an operator can work on it.
- **Foreign sale: prepared, still closed.** Owner decisions of today: private buyers from the other EU member states may order too; version 2 of the legal texts is approved by the Owner. The Owner confirmed that the seller's EU VAT number is valid in VIES and that the foreign VAT codes in Vendolum are on. Open: this pull request's release, then publishing version 2 and `PRODUCTION_FOREIGN_SALES_ENABLED` in one step.
- Next after that: a cancellation button that German consumers can reach without signing in (from the legal research; until it exists they can terminate at any time without notice).

## Update — 2027-01-02, later (first release by helper 2.1.44, first real purchase and refund)

- **Live release is `ce045b75`** (#689 to #692), released 2027-01-02 09:33 UTC, the first by helper 2.1.44, PASS at the first try (receipt `deploy-fc43a047296ec81af320-4ddfc036a3a3`, artifact `8c7ab761…`, no migration, no switch change, vendor G9 reused). Previous live release `06e25258`. Helper 2.1.43 can no longer be used. The hold on kernel -48 can be removed with the next root session.
- **First real purchase and refund passed end to end** (Owner, invited login, sale still closed): WordPress Basic monthly with a 90% coupon, 899 HUF, paid 12:45 UTC. The signed live webhook completed the order, created the subscription and its backup entitlement, recorded the paid invoice, both legal acceptances and the coupon use, and sent the three e-mails. The pilot website moved from test subscription 14 (ended just before) to the new one with its backups. The full refund arrived as a marker, and `stripe:markers:link` tied it to the invoice. No failed event.
- The coupon is `forever`, for one use and this plan only, so the pilot website's subscription stays and renews at 899 HUF. A refund does not end a subscription.
- **Found and fixed with it:** the recurring amount of a coupon subscription stayed empty, because the reconciliation did not ask Stripe for the discount itself. What Stripe charges was never affected. Not released yet; check after the release that the pilot subscription shows 899 HUF.
- The pilot customer's login still carried an old `owner` role. It opened nothing (the owner area refuses a login with a customer), but it blocked the password reset. Removed with Owner approval; one owner login is left.
- Billing invoice 4 (test mode, 8,990 HUF) is still there and must not be invoiced.

## Update — 2027-01-02 (weekly maintenance, test-mode Stripe IDs removed, kernel -56 and helper 2.1.44 in production)

- **No release in this step** (live was `06e25258`; see the later update above). #689 (PHPUnit 13.5.7, Vite 8.4.6, Fontsource 6 with rebuilt assets) is merged and goes out with the next release; the runtime packages are unchanged, so vendor generation G9 can be reused.
- **Maintenance:** no package to install, two old releases removed (`0efac36b`, `80f3059d`), pages, workers and certificate (to 2027-03-30) fine. The Ubuntu MySQL packages stay left out on purpose.
- **Kernel -56 was installed by `unattended-upgrades` on 2027-01-01** and -44 was removed; admitted and in use since 2027-01-02 (next two points, [design](PRODUCTION_HELPER_2_1_44_DESIGN.md)).
- **Production measurement on `7.0.0-56` passed** 2027-01-02 08:22 UTC at the first try, with tool 1.0.1 (#690) and one root card for both reboots. The Owner approved evidence `15ca0205…` until 2027-07-02.
- **Production runs kernel `7.0.0-56` with helper 2.1.44 and admission 1.0.4** since 2027-01-02 08:48 UTC (#691, Owner GO; [install document](PRODUCTION_HELPER_INSTALL_2_1_44.md)). Preflight passed at the first try, one reboot, no release, no application change. Admission valid to 2027-07-02. Releases now go **only through 2.1.44**; 2.1.43 refuses on -56. Kernel -48 stays installed and on hold until the first 2.1.44 release, then `apt-mark unhold` it. A newer kernel again needs its own measurement before the host boots it. Owner decision: a new kernel about once a quarter, earlier only for a vulnerability that matters here.
- **Stripe reconciliation is green again** (Owner approved). Since 2026-12-12 it had failed every 15 minutes, because subscription 14 (pilot website) still held a Stripe test-mode ID that the live account does not know; this also kept the billing monitor on "attention". The test-mode IDs of subscription 14 and customer 1 are now empty; the service, the website and its backups are unchanged (root-only copy of the old values: `/root/wpcg-sub14-20270102T071419Z.json`). Still open before the first real purchase: end subscription 14 locally, and billing invoice 4, which must not be invoiced.

## Update — 2026-12-30 (Laravel 13.50.0 live, certificate renewal fixed)

- **Live release is `06e25258`** (#684), released 2026-12-30 10:39 UTC with helper 2.1.43 (receipt `deploy-c333ebd11f22b817b715-8a4c5ca6cbeb`, artifact `bbf71426…`, no migration, journal COMPLETE). New vendor generation G9 (`b5039cda…`, 97 packages). Previous live release `f89d9400`. No switch or environment change; the sale stays closed.
- In production: `laravel/framework` 13.50.0, and four packages with advisories from 2026-12-26 to 2026-12-28: `egulias/email-validator` 4.0.7 (two high), `league/commonmark` 2.12.2, `nesbot/carbon` 3.17.0, `nette/utils` 4.1.7.
- **TLS certificate renewal fixed** (Owner GO, 2026-12-30 10:46 UTC). Every automatic renewal since 2026-12-27 had failed with "connection refused": the webroot method needs port 80, and the production nginx has no port 80 listener. Certbot now uses its `standalone` method. New certificate valid until 2027-03-30, the next automatic renewal is due around 2027-02-28.
- **Plain HTTP and www redirect to `https://wpcaregrid.com`** (Owner GO, 2026-12-30 10:56 UTC). nginx listens on port 80 again: every page answers 301, only `/.well-known/acme-challenge/` goes to certbot on 127.0.0.1:8089 (`http01_port` and `http01_address` in the renewal settings). Keep the two together. The change is in the existing site file, AppArmor is unchanged, and a renewal rehearsal with the saved settings passed.

## Update — 2026-12-26 (dependency updates live, weekly maintenance, reboot)

- **Live release is `f89d9400`** (#682, which includes Dependabot #678 to #681), released 2026-12-25 23:16 UTC with helper 2.1.43 (receipt `deploy-83c814a66e8febd177c9-f15bb43b7948`, artifact `bc518e96…`, no migration, journal COMPLETE). New vendor generation G8 (`5a62f33c…`, 97 packages). Previous live release `ae515f9a`. No switch or environment change; the sale stays closed.
- In production: `spomky-labs/pki-framework` 1.6.5 (GHSA-p4fv-3wh4-fgcj), `stripe/stripe-php` 24.0.0 (the application still sends its own pinned API version; one read-only call to live Stripe worked after the release), `symfony/console` and `symfony/string` 8.2.2.
- A Vite update changes the names of the built files: rebuild and commit `public/build` in the same pull request, or the Quality check stops with `file_set_mismatch`.
- **Follow-up (low, from the security review):** `AppServiceProvider` recognises only the literal `config:cache` and `optimize`. Symfony 8.2 also accepts `config cache`, which would write decrypted service credentials into the cached config. Always type `config:cache`; the check should match the resolved command.
- **Maintenance 2026-12-25:** glibc and libexpat1 security updates, reboot at 09:32 UTC (site back in 16 seconds, kernel 7.0.0-48), five old releases removed. Kernel -56 is offered and must not be installed before a new measurement.
- The automatic deletion of expired platform database copies works: 29 deleted, none of their files left, 16 verified copies kept.

## Update — 2026-12-23, late (invoice data and revenue watch live, pilot coupon)

- **Live release is `ae515f9a`** (#672, #674, #675, #676), released 2026-12-23 16:58 UTC with helper 2.1.43 (receipt `deploy-6c9b2706714e0ca69a1d-784937e4dfda`, artifact `6f7f6dae…`, `database_changed=True`, two migrations, journal COMPLETE, vendor G7 kept). Web requests were paused for 66 seconds. Previous live release `10593757`.
- `invoice_data_manage` is on in `PRODUCTION_OWNER_MUTATIONS` (Owner approval). The sale and the foreign sale stay closed.
- **Pilot coupon** created in the live Stripe account (Owner decision): 10%, `forever`, 5 uses, one per customer, every plan. The code is not written down here.
- **Do not invoice billing invoice 4** (8,990 HUF, 2026-12-05): a Stripe test-mode payment from before live mode, kept with test subscription 14. The invoice data page and the revenue watch count it until that test data is dealt with, before the first real purchase.
- Owner decisions: foreign-currency invoicing starts with EUR, USD and GBP follow. Pilot invoices are issued by hand. An automatic connection needs a decision first, because this repository is public.
- Two verified owner logins exist; both belong to the Owner.

## Update — 2026-12-23, night (orders from abroad, built closed)

- Owner decision: the Hungarian and the foreign sale open together; development does not wait for the accountant's and the lawyer's answers.
- Built (branch `claude/foreign-checkout`, one migration, nothing switched on): who may order from which country, the business declaration, the EU VAT number confirmed by VIES before payment, the Swiss UID, the evidence and its retention. See "Foreign buyers" in [PUBLIC_PURCHASE.md](PUBLIC_PURCHASE.md).
- Built (branch `claude/foreign-invoicing`, one migration): invoice data for every payment, with a new VIES check each time, decisions by the Owner, special EU territories, the recorded invoice, the monthly EU list for the A60 report and its reminder. See [INVOICE_DATA.md](INVOICE_DATA.md). On production the forms need the new name `invoice_data_manage` in `PRODUCTION_OWNER_MUTATIONS` (separate Owner approval).
- Built (branch `claude/revenue-indicators`): income against the VAT-exemption limit and the common EU limit for private buyers, attention from 80%. See [REVENUE_WATCH.md](REVENUE_WATCH.md).
- **Owner decision 2026-12-23:** no Számlázz.hu connection. Invoices are live from today in Vendolum, our own invoicing system, by hand. The Számlázz.hu adapter stays switched off. The published privacy notice still names KBOSS.hu Kft. (Számlázz.hu) as the invoicing processor: it needs a new version (lawyer, Owner approval).
- Next week: 3 to 5 paying pilot customers with a discount that lasts for ever (an ordinary `forever` coupon with a limited number of uses).
- Next: version 2 of the terms after the lawyer's answer.

## Update — 2026-12-23, evening (legal texts published, deletions on, customer portal open)

- **Live release is `10593757`** (#668, #669, #670), released 2026-12-23 14:00 UTC with helper 2.1.43 (receipt `deploy-805795f07a87818b18dc-d160b37a3812`, artifact `9b3f282d…`, no migration, vendor G7 kept). The public contact address is contact@vendolum.com on every public page.
- **Published, Hungarian and English, version 1, effective 2026-12-23:** terms, data processing agreement (both accepted at checkout), privacy notice, cookie notice. The lawyer accepted the changed accountant line, the Owner approved publishing and confirmed the processing agreements with Hetzner and RackForest. The filled texts are not in this public repository: `docs/legal-drafts/` keeps the placeholders. A published version cannot be edited; a change needs a new version in both languages.
- **Switched on** (Owner GO, after a dry run): `BACKUP_SERVICE_END_DELETION_ENABLED`, `PRIVACY_SHORT_RETENTION_ENABLED`, `PRIVACY_ACCOUNT_CLOSING_ENABLED`, `PLATFORM_DB_BACKUP_EXPIRY_DELETION_ENABLED` and `PRODUCTION_CUSTOMER_PORTAL_OPEN` (the terms name the withdrawal form, which needs the portal). Due at that moment: 47 expired sessions, 26 platform database copies, no customer backup, no account. **Check after 2026-12-24 04:20 UTC** that the copies went and the delete permission of the storage key works.
- Old lines were cut from the log files rotated on 2026-12-22, so no visitor log gets older than 30 days.
- **The sale stays closed** (`PRODUCTION_PUBLIC_CHECKOUT_ENABLED` off). `PublicPurchase::problems()` names two more: scheduled backups for every website and the Owner payment notice.
- **Card-change page live** (14:13 UTC, environment only): a Stripe portal configuration in the new account that allows changing the payment method and nothing else, set in `STRIPE_PAYMENT_METHOD_PORTAL_CONFIGURATION`. The application's own gateway opened a session with an empty check customer, which was removed again.
- **Homepage texts for the open sale** are built (`home.purchase_open`, both languages, wording approved by the Owner). They appear only while the sale is open; until then the page is unchanged. Not released yet.
- **Owner decision:** the sale will not open for Hungary only. Needed first: decisions on foreign businesses and buyers outside the EU (sheets for the accountant and the lawyer are being prepared), version 2 of the terms (version 1 accepts only Hungarian billing addresses and names forints), and watching the EU threshold.
- Next: release, first real purchase and refund, then the GO for the sale.

## Update — 2026-12-23, later (WP CareGrid has its own Stripe account)

- Until today the live keys belonged to a Stripe account shared with the Owner's other business: this site would have received that business's invoices, refunds and disputes. The Owner opened a **separate live account** and approved the switch.
- Done 2026-12-23 12:58 UTC on production: new secret and publishable key, a new webhook endpoint with the twelve events and its signing secret, 2 Products and 48 Prices with unchanged amounts. All 48 answer `ok` in `pricing:verify-stripe`; an unsigned webhook gets 400. A signed live event has not arrived yet: the first real purchase proves it.
- In the shared account only two things changed: the endpoint for this site is disabled and our two Products are archived. It never had a WP CareGrid subscription or payment.
- The stored values from before are on the host in `/root/stripe-switch-20261223T125811Z` (credentials encrypted with `APP_KEY`).
- **Stripe test data removed** (Owner approved, 2026-12-23 13:12 UTC): 17 test subscriptions with their backup entitlements, 33 test invoices with 17 internal invoice intents (a one-time exception to their append-only rule; none had reached an invoice provider), one test order, two sent e-mail records and 106 test-mode events; customer 2 no longer has a test-mode Stripe ID. Backup of the rows, with personal data: `/root/stripe-testdata-20261223T131231Z`, to be deleted after the first real purchase with the Owner's approval.
- **Before the first real purchase:** subscription 14 (pilot website, customer 1) is still a test-mode one and keeps that website's service running. End it locally and clear customer 1's test-mode Stripe ID right before the Owner buys for the same website, signed in as that customer, so that `ReattachWebsite` moves the website with its backups. Its period ends 2027-01-05. The card-change page must be configured in the new account.
- #668 and #669 (public contact address) went live later that day, see above.

## Update — 2026-12-23 (production: purchase parts live but closed, Laravel 13.49.0, vendor G7)

- **Live release is `cffa6613`** (PRs #654 to #667), released 2026-12-23 11:49 UTC with helper 2.1.43 (receipt `deploy-88bb9b07d26688697250-540cb6882ec2`, artifact `d80018f2…`, `database_changed=True`, two migrations, journal COMPLETE). Previous live release `0efac36b`.
- **Nothing new is switched on.** All nine new switches were read as false on the host: sale, portal, foreign sale, backups for every website, Owner payment notice and the four deletion/closing tasks. No environment change. `/withdrawal` answers 404. The three safety switches stay false.
- **Vendor generation G7** `b4a28311…` (tree `f6138c32…`, laravel/framework 13.49.0), installed before the release; G6 kept.
- **Release procedure with migrations:** the helper closes its maintenance gate only after the rehearsal, so a visitor's database write between the backup and the first migration can stop the release (`phase_b_restore_target_data_mismatch`, `target_changed_since_migration_rehearsal`). This release refused web requests from outside for 65 seconds with a separate, self-expiring nft table (loopback and SSH untouched). Do the same for every release with migrations.
- Active since this release without a switch: `stripe:markers:link` (every 15 minutes, to be confirmed with the first real purchase and refund), `withdrawals:send-pending` (nothing to do while the form is closed), Owner Admin → Withdrawals, password reset for invited customers.
- Next: Owner's data for the legal texts, counsel's look at the changed accountant line, publishing the texts, first real purchase and refund, then a separate GO for each switch.

## Update — 2026-12-22, later (public purchase built closed; released 2026-12-23, see above)

- PR #654 and its follow-up build self-service purchase for everyone, **off by default** (`docs/PUBLIC_PURCHASE.md`): sale, portal and foreign-sale switches, customer password reset and cancel, Owner payment notice, consumer withdrawal form, express early-start request. One migration (`withdrawal_statements`, `checkout_intents.early_start_requested_at`).
- Next step of the closed purchase: acceptance of the data processing agreement with the terms, a contract confirmation e-mail with the full accepted texts, headings and tables on the legal pages, EU reporting deadlines for the Connector (`docs/INCIDENT_RESPONSE.md` 8.1). One migration (`checkout_intents.dpa_document_*`).
- Short retention times of the privacy notice (`privacy:expire-short-lived`, **off by default**, `PRIVACY_SHORT_RETENTION_ENABLED`; `docs/DATA_RETENTION.md`). Log rotation is live on the production server since 2026-12-22 (30 days for visitor and application logs; the first rotated files hold older lines until January; same document). Expired platform database backups are deleted by `platform:database-backup-expire` (**off by default**, `PLATFORM_DB_BACKUP_EXPIRY_DELETION_ENABLED`; check the bucket first). Accounts are closed and anonymised 90 days after the contract by `privacy:close-ended-accounts` (**off by default**, `PRIVACY_ACCOUNT_CLOSING_ENABLED`; the sale cannot open without it; no migration).
- Owner decisions 2026-12-22: Claude drafts the legal texts and a lawyer reviews them (`docs/legal-drafts/`; the lawyer's decision sheet of 2026-12-22, handed over by the Owner, approves all 14 points and the texts of PR #657 without changes; the two later additions to the privacy notice, points 15 and 16, were approved without changes on the same day; the folder also has a decision sheet for the accountant and the list of promises the software does not keep yet); invoices by hand in Számlázz.hu at first; everyone may buy, abroad only after the accountant's written answer; opening needs a separate GO. The accountant's sheet came back on 2026-12-22 with all 10 points answered (`docs/legal-drafts/konyvelo-dontesi-lap.hu.md`): the Owner tells the accountant at 80% of the VAT-exemption limit; abroad may open with per-country watching and OSS registration at the threshold, with foreign businesses and non-EU buyers still unanswered.
- `laravel/framework` 13.49.0 (lock only, from 13.47.0; no known advisory at either version). Released 2026-12-23 with vendor generation G7.
- The accountant and the lawyer are never named on the site (Owner, 2026-12-23): the privacy notice names the accounting provider by category; the lawyer has to see that line before publishing.
- Refunds and disputes get their invoice and customer from Stripe afterwards (`stripe:markers:link`, every 15 minutes, no migration, `docs/BILLING_RECONCILIATION_MARKERS.md`); before this, live disputes stayed unlinked. To be confirmed with the first real purchase and refund.
- Correction: **Stripe has been in live mode since 2026-12-12**, for invited e-mails only. The first real purchase and refund by the Owner is still open.
- Backup deletion after a subscription ends is built, **off by default** (`BACKUP_SERVICE_END_DELETION_ENABLED`, docs/BACKUP_ENGINE.md); no migration. The sale cannot open without it.
- Owner decision 2026-12-22: the monthly report, priority support and malware removal of the Secure plan are delivered **by hand**; they stay on the price list.
- A returning customer who buys again for the same address gets the same website back, with its backups and history (`ReattachWebsite`).
- Before the sale opens, also built: a lookalike e-mail address (accents count as equal in the production database) can no longer put a purchase on someone else's account; Owner Admin → Withdrawals lists every statement; waiting withdrawal mails have their own allowance.
- Next: counsel's review, first real purchase, release, then the GO for the switches.

## Update — 2026-12-22 (production: kernel -48, helper 2.1.43, new homepage live, search indexing on)

- **Live release is `0efac36b`** (PR #649, with #650, #651 and #652 below it), released 2026-12-22 08:23 UTC with helper **2.1.43**, its first release (receipt `deploy-5f8a917a6f419075cae5-8098baa8fa2d`, artifact `946744dc…`, `database_changed=False`, journal COMPLETE). Previous live release `80f3059d`. There is no way back to helper 2.1.42 any more.
- **Host:** kernel 7.0.0-48 since 07:55 UTC, also the saved GRUB default. Admission 1.0.3 is valid to 2027-06-21; the 2027-01-31 deadline no longer applies. A kernel newer than -48 blocks releases until a new measurement and admission.
- **Vendor generation G6** `4b4cd475…` (tree `f2db1ea5…`, league/commonmark 2.11.1), installed before the release; G5 kept.
- **Search indexing is on** (`SEO_INDEXING_ENABLED=true`, `SEO_INDEXING_PRODUCTION_HOST=wpcaregrid.com`): home and pricing in both languages say `index, follow`, sitemap and robots.txt answer 200, `/login` stays `noindex`. Analytics stays off.
- **nginx (production vhost, by hand):** `gzip_types` for CSS, JS, SVG, XML and plain text, `Cache-Control: immutable` for `/build/assets/`, and `/robots.txt` now reaches Laravel (it answered 404 before).
- **Profile page bug (#652):** the address fields were missing since 2026-10-14. Read-only check on production: 2 customers, none without a billing address.
- **Release procedure:** run the helper with `umask 022`. With `umask 077` it extracts the artifact as 0600 and its own 0644 check ends in HOLD `file_mode_invalid` before any change. The helper also runs only in a real root login session, never from a boot unit.
- **Open (Owner):** `/terms`, `/privacy` and `/cookie-policy` answer 404 because no legal texts are published, while the footer links to them and indexing is on.
- The safety switches `SECURITY_REMEDIATION_ENABLED`, `BACKUP_RESTORE_ENABLED` and `ADMIN_ACCESS_OPERATOR_FULL_ADMIN` remain false.

## Update — 2026-12-22, earlier (public homepage redesign; released later that day, see above)

- Branch `claude/homepage-live-redesign` (from `a34d166b`): the approved mock `design/previews/homepage-2026-12/` is now real Blade components. No migration, no new environment variable. **Not deployed**; it goes live only after the switch to helper 2.1.43 (no 2.1.42 release before it). `public/build` is rebuilt and committed.
- Homepage-only design exception (gradients, photos, role colours, Inter, day/night, motion) is written into `CLAUDE.md` §3, `DESIGN.md` §10 and `design/brand/BRAND.md`. Other pages keep the old rules.
- Homepage plan buttons always lead to `#contact`; `/pricing` and checkout behave as before.
- CSS is split into `console.css`, `marketing.css` and `home.css`; public pages load `marketing.js`.
- PR #649 is open. Main-thread work reduced without a visible change (staged Alpine start on the homepage, one hero background). Local performance medians over 7 runs: mobile 100, desktop 99.
- Portal, Operator Console and Owner Admin compared with the PR base in the browser (54 pages, two widths): no difference caused by the change. Existing bug, not part of this PR: `/account/profile` logs three Alpine expression errors.
- Review findings fixed (AppSec PASS, QA changes): night contrast of the annual badge and skip link, hero title breaks after a hyphen and never clips, mobile menu links land below the header, `<noscript>` view, tablet and 320 px overflows. The default look is pixel-identical to the reviewed commit on `/hu/` (1440 and 390 px, day and night).
- Analytics: the homepage billing switch now sends one `billing_cycle_selected` without `product_type` (it covers both product lines); the pricing page still names its line.
- PageSpeed 100 is **not proven**: it needs a deployed URL, and SEO is capped while the site is `noindex`. Owner decision 2026-12-22: turn `SEO_INDEXING_ENABLED` on together with the release of this homepage. The WooCommerce intro text stays as it is (Owner decision). Numbers and blockers: `docs/HOMEPAGE_REDESIGN_2026_12.md`.
- Tests: all homepage, language, SEO, pricing and checkout tests pass. On the development laptop 72 tests (Wordfence index permissions, one mail theme test) fail identically on the untouched base commit; CI is authoritative for them.
- Approved by the Owner on 2026-12-22: the new English strings (`home.theme`, `home.photos`, `home.woocommerce.planned`, `pricing.annual_note`, `dashboard.activity.details.pages_checked`).

## Update — 2026-12-21, late (production: Owner app sign-in fix; confinement renewal prepared)

- **Live release is `80f3059d`** (PR #647), released 2026-12-21 22:31 UTC with helper 2.1.42 (receipt `deploy-a502dfe0ee16bfcee842-4edb7f417194`, `database_changed=False`, journal COMPLETE), workers and scheduler back on. Previous live release `a8b79ad3`; vendor generation unchanged (G5).
- **PR #647:** after sign-in the Owner mobile app sometimes showed the source of `sw.js`, because the browser's signed-out background fetch was stored as the page to open. `MarkOwnerPwaBackgroundFetch` keeps the service worker, manifest and icons out of the session's intended and previous page; signed out, script and manifest answer 401. Confirmed on production by HTTP only, not yet on an iPhone.
- **Deadline 2027-01-31 23:59:59 UTC:** confinement admission 1.0.2 expires and helper 2.1.42 releases nothing after it, on any kernel. Plan and results: `docs/PRODUCTION_HELPER_2_1_43_DESIGN.md`. The read-only gap check on the host is done (four differences, all in the preparation) and the unchanged collector passed on kernel `7.0.0-48` in a disposable VM. Owner decision: the next admission is valid for 6 months.
- **Production measurement on `7.0.0-48` passed** 2026-12-21 23:51 UTC with `deploy/php-fpm-confinement/measurement/1.0.0/` (PR #648); the host is back on -44 with all services running.
- **Helper 2.1.43 and admission 1.0.3** are source only (`docs/PRODUCTION_HELPER_INSTALL_2_1_43.md`), not installed. They pin the live release `80f3059d` as the only 2.1.42-built predecessor: **another release with 2.1.42 before the switch means measuring and reviewing those pins again.** Next: disabled install, boot -48, enable, GRUB default (each with its own Owner GO), target before 2027-01-24.

## Update — 2026-12-21 (production: WordPress 7.2 tested, phpseclib/jmespath advisories, vendor G5, first plugin update)

- **Live release is `a8b79ad3`** (PR #643, merge of #644 below it), released 2026-12-21 12:43 UTC with helper 2.1.42 (receipt `deploy-dd88d8a07a5d67f44ec7-d913c7d0c0d2`, `database_changed=False`, journal COMPLETE). Previous live release `e30e3002`.
- **PR #643:** `compatibility.tested_wordpress_branches` is `6.8`, `7.1`, `7.2`. The pilot site runs WordPress 7.2, so `UPDATE_READY` stayed UNKNOWN (`RUNTIME_VERSION_UNTESTED`) and the operator console refused updates (`COMPATIBILITY_UPDATE_READY_UNKNOWN`). The 7.2 CI lanes (PHP 8.4, SQLite/MySQL/MariaDB, #641) had passed; 7.3 stays untested.
- **PR #644:** `composer audit` reported 15 new advisories on 2026-12-21 (phpseclib <= 3.0.59 incl. one critical, jmespath.php < 2.9.4), which failed the Quality check of every PR. The lock moves phpseclib 3.0.60, jmespath.php 2.9.4, constant_time_encoding v3.1.5 and polyfill-mbstring v1.44.1; nothing else. Vendor generation **G5** `12ec09c1…` (97 packages, tree `3929255c…`) installed with the B4 installer before the release.
- **Release process notes:** new advisories can appear any day and block the base branch until the lock is bumped. The release helper verifies the one PR merged at the release head, and its V3 review records need `head_sha` equal to that PR's final head, so a review done before a base-branch merge into the PR must be repeated on the final head.
- **First controlled plugin update on the pilot site done** (Classic Widgets 0.2 to 0.3, started from the operator console, installed, 0.3 reported); the console first requested a fresh compatibility check (`COMPATIBILITY_CHECK_PENDING`) because the evidence was stale.
- **Docs:** root `DESIGN.md` added (summary of the existing design system, linked from `CLAUDE.md`); no UI or code change.

## Update — 2026-12-20 (production: Laravel 13.47.0, security advisories fixed, vendor G3 and G4)

- **Live release is `e30e3002`** (PR #640), released 2026-12-20 06:29 UTC with helper 2.1.42 (receipt `deploy-7dc4101e3979dac62b41-8ea419eacff2`, `database_changed=False`, journal COMPLETE). Previous live releases in this window: `d2593966` (PR #636, Laravel 13.47.0, 2026-12-16 10:11 UTC) and `cb727e63` (PR #634 opened the ProductionPilot allowlist for the Connector release and download routes; PR #635).
- **PR #640 fixes 27 `composer audit` advisories** (several high) that were also live: Symfony `error-handler`, `http-foundation`, `http-kernel`, `mailer`, `mime`, `routing` to 8.1.15 (Symfony stays on 8.1), `guzzlehttp/guzzle` 8.8.1, `guzzlehttp/psr7` 3.7.0. Symfony 8.1.15 throws on an empty or non-alphabetic `_method` override instead of ignoring it, so `MarketingOnlyReleaseGate` now answers 404 for such a request in every enforced profile (fail-closed; it opens no route). AppSec and integration QA reviews PASS on `ac6baa5b`, all CI checks green.
- **Vendor generations** (installed with the B4 installer, documented in `PRODUCTION_VENDOR_GENERATIONS_RUNBOOK.md`): G3 `5ab97c37…` for Laravel 13.47.0, G4 `1a3e1c42…` (97 packages, tree `5ea39fc3…`) for #640. The G4 comparison against G3 shows only the eight updated packages and the four generated Composer files; no file was removed.
- **Release gotcha:** after `wpcaregrid-production-jobs close` the scheduler service can end in `failed`, which makes the preflight HOLD with `confinement_production_jobs_not_fenced`. Run `systemctl reset-failed wpcaregrid-production-scheduler.service` after the close and before the preflight.
- **Connector 0.4.16** self-updated on the pilot site (0.4.12 to 0.4.16, 2026-12-14/15) once PR #634 allowed the signed download; `CONNECTOR_UPDATE_ENABLED=true`, rollout `all`. The first controlled plugin update from the operator console (Classic Widgets 0.2 to 0.3) still waits for the plugin to be uploaded to the pilot site.
- **Dev-only dependency PRs:** #638 (Pint 1.32.4), #639 (Playwright 1.66, vite 8.4.4) and #641 (WordPress 7.2.0 test core, constraint `~6.8.0 || ~7.1.0 || ~7.2.0`, 7.2 added on the PHP 8.4 SQLite/MySQL/MariaDB lanes) change no production vendor and need no release of their own, but the next release needs V3 review records for them because the primary head moved.
- **Host maintenance:** release retention applied 2026-12-18 (3 releases and 6 tarballs removed, 5 releases kept, about 530 MB freed). Perl and curl security updates applied; `supervisor` and `php8.5-fpm` restarted 2026-12-20 with the workers checked afterwards. The host stays on kernel 7.0.0-44 (GRUB pin; helper 2.1.42 requires it) until helper 2.1.43 exists. The safety switches `SECURITY_REMEDIATION_ENABLED`, `BACKUP_RESTORE_ENABLED` and `ADMIN_ACCESS_OPERATOR_FULL_ADMIN` remain false; the operator `update_run` surface is open.

## Update — 2026-12-13 (#592 Linux rehearsal, MariaDB rerun)

- Connector version is now **0.4.16** (release-level AppSec review: the functional check pins its validated addresses on the cURL transport and refuses the request without it; verification rows are append-only through the model, and deleting a website or job removes them by foreign-key cascade, which is the one accepted exception). Earlier: 0.4.15 (the rehearsal fixes changed distributable source; 0.4.14 was never signed or published). Evidence runs below were made on 0.4.14 sources; the two fixes are covered by integration tests.

- The disposable WordPress site uses stock `wpdb` on MariaDB 11.4, Laravel uses SQLite, and local backups use the isolated local storage driver. A synthetic operator with exactly `updates.run`, `updates.view`, `backups.view`, and `websites.view` completed the real password + TOTP + CSRF HTTP update route.
- Cases 1–3 passed end to end: plugin 1.0.0→1.0.1 returned `PLUGIN_UPDATED` with a health check and automatic `FUNCTIONAL_CHECK`; theme 3.0.0→3.0.1 returned `THEME_UPDATED`; and the synthetic local core package updated 7.1.5→7.1.6 with `CORE_UPDATED` and healthy checks. Each update waited for a verified FULL backup. Cases 4–7 also passed the real route/Connector lifecycle: `TARGET_VERSION_UNAVAILABLE` with no install, `UPDATE_OFFER_CHANGED` with no job/backup, `BACKUP_REQUIRED_FAILED` after local storage was made unreachable, and a load-time PHP fatal recorded as `UPDATED_HEALTH_CRITICAL` rather than completed. The Connector remained live, so a FULL safety backup was taken and verified. Restore stayed disabled.
- Case 8 passed: the PHP poll process was killed while the durable stage was `upgrading`; after the 900-second poll lease expired, a normal poll recorded `JOB_INTERRUPTED`, and the plugin stayed at 1.1.0 without replay. Case 9 passed: the detector fixture reported an expired license and the operator saw the expiry text; its unknown-license rerun produced no expiry claim. Case 10 passed in focused tests. Case 11's loopback-blocked subcase passed; page-pass and HTTP-500 remain NOT RUN because the public-address guard blocks this loopback fixture.
- Case 7 exposed a Connector health-reporting bug: PHP's built-in server returned HTTP 200 alongside a fatal page, and the Connector checked only the status code. The minimal fix and regression test are in separate commit `8a992920`; the corrected real rehearsal returned `UPDATED_HEALTH_CRITICAL`. WordPress focused tests passed (20 tests / 105 assertions across `HomepageCheckTest` and `UpdatesTest`); focused Laravel regressions passed (72 tests / 1,190 assertions). PHPUnit ran without sourcing the E2E environment.
- Evidence: [MariaDB provisioning record](evidence/remote-updates/linux-2026-12-13.txt) and [pass-3 update record](evidence/remote-updates/linux-2026-12-13-pass3.txt). Safety switches remain false. No staging, production, Stripe, WordPress.org update provider, customer site or external backup storage was contacted.

## Update — 2026-12-13 (#592 Linux rehearsal harness and local pairing)

> **Superseded.** This entry describes the first (SQLite) pass. The MariaDB pass-3 rehearsal above replaced it: cases 1–10 passed (case 10 via focused tests), case 11 only the blocked-loopback subcase. The statements below that cases 1–8 were not started, and the closing instruction not to treat an update case as rehearsed, are historical.

- Added `scripts/e2e/linux/` to provision Laravel + SQLite and the vendored WordPress 7.1.5 + SQLite + Connector 0.4.14 fixture under ignored `storage/e2e/`. Both PHP servers bind to 127.0.0.1; local mail is sunk, backup storage is configured to the local driver, and WordPress external HTTP is blocked.
- Added a Linux E2E router limited to the exact `APP_ENV=e2e` + testing deployment/enforcement settings and loopback clients. The release gate still requires its in-process source marker, so environment variables alone do not open it. Feature tests cover the e2e config with and without that marker.
- Provisioning, public HTTP smoke, actual Connector pairing, credential encryption/redaction, heartbeat, local marker-tagged plugin/theme ZIP offers, and authenticated inventory ingest passed. The real snapshot reports `database.engine=unknown` under the SQLite drop-in and blocks database backup scope (`DB_ENGINE_UNSUPPORTED`). Since update policy requires a verified FULL pre-update backup, update cases 1–8 were not started. The case 11 blocked-loopback subcase did run end to end and correctly returned `unknown` without `functional_http`.
- The case 11 reproduction exposed a same-home-host loopback bypass in the Connector functional checker. A separate minimal fix rejects any private/non-public DNS answer before HTTP, with an integration regression test; evidence records the before/after behavior. Page-pass and HTTP-500 E2E subcases, cases 9, and the E2E route matrix in case 10 were not run.
- Focused Laravel tests: 72 tests / 1,190 assertions; WordPress functional checker integration tests: 8 tests / 87 assertions. These are supplemental and are not E2E claims.
- Evidence: [Linux rehearsal record](evidence/remote-updates/linux-2026-12-13.txt) and [loopback regression](evidence/remote-updates/functional-check-loopback-2026-12-13.txt). A MySQL-capable disposable WordPress fixture or another approved database backup rehearsal path is required before update cases 1–8 can run honestly. Do not treat an update case as rehearsed or open the production `update_run` surface.

## Update — 2026-12-13 (#592 PR-8: automatic HTTP functional check, `FUNCTIONAL_CHECK`, Connector 0.4.14)

- New fixed read-only job `FUNCTIONAL_CHECK` (capability `functional_check`). The server names check kinds from a closed list (`front_page`, `login_page`, `rest_root`, and with active WooCommerce `woo_shop`, `woo_product`, `woo_cart`, `woo_checkout`), never a URL. The Connector (`Health/FunctionalChecker`) requests the site's own pages: own host only, GET only, no redirect followed, 10 s per request / 60 s total, no cookie or form data; it reports an outcome (`pass`/`fail`/`attention`/`unknown`/`not_applicable`), the HTTP status and a fixed code, never page content.
- After an update that installed something (`success`/`partial`), `FunctionalCheckOutcome` queues one check per update (D3), only when the Connector advertises the capability (older Connectors: no check, no claim); switch `CONNECTOR_FUNCTIONAL_CHECK_AUTO` (default on). The overall outcome is computed on the server from the per-check outcomes: `functional_http` is claimed only when every applicable check passed; fail, attention, unknown, a missing or invalid result, or a failed check job never read as passed. The audit row `update.functional_check` and the customer activity (en/hu) say it is a page-load check: no login, purchase or e-mail was tested.
- Connector version **0.4.14** (CI rejects same-version source changes; 0.4.13 was never published, so 0.4.14 also carries the PR-4 stage-marker changes). Signed package, Owner-key signing and rollout (`CONNECTOR_UPDATE_ROLLOUT`) remain a separate step with Owner GO. No migration (results live in the job result and the audit log).
- Tests: `Operator/FunctionalCheckTest` (11, server) and `wordpress/tests/Integration/FunctionalCheckTest` (7, run in the CI `wordpress` job; not runnable locally), job-type census updated in both suites. Production surfaces unchanged (the check is queued by the system, not by an operator route).
- Known limit: a loopback request can pass from a cache while PHP is broken; the customer text says only that the pages answered.

## Update — 2026-12-13 (#592 PR-7: expired license shown when a plugin update finds nothing, D5)

- A plugin update that ends `skipped` / `NO_UPDATE_AVAILABLE` now says "the plugin reports its license as expired (source: …); renewing it is the customer's responsibility" **only** when the stored inventory proves `expired` for that plugin (`ExpiredLicenseNote`, read-only). `unknown` / `not_available` never claim expiry; the source is shown only if it is a plain label. Nothing renews or changes a license.
- The `update.not_run` audit row carries `license=expired` (+ `license_source`) in that case. The customer's activity (Account > Backups) also lists `license.expired` events (portal and activity only, no e-mail, D5) with en/hu text; the operator update history shows the same note, taken from the event recorded when the update finished (a later inventory never rewrites it).
- Tests: `ExpiredLicenseUpdateTest` (3), `AccountBackupsTest` +1 (own website only, never another customer's plugin). No migration, no config, surface unchanged.

## Update — 2026-12-13 (#592 PR-6: manual functional check record)

- New table `update_verifications` (migration `2026_12_13_000000`, reversible; append-only; `kind=functional_manual`, `result` passed/failed, `checks` JSON, internal `note`). Service `RecordUpdateVerification`; route `POST operator/websites/{website}/updates/{job}/verification` (`updates.run`, `operator-update` throttle), classified `update_run` (route census now 42).
- Only for an installed update (`success`/`partial`) of that website; fixed check list; at least one check; the update result is never changed. Audit event `update.manual_check` (result and item names only); customer activity shows "Checked by hand by an operator" (en/hu), never the note.
- Tests: `UpdateVerificationTest` (7), production path test in `ProductionOperatorUpdateRunTest`. Deployment: needs `php artisan migrate` with the next release; the surface stays closed.

## Update — 2026-12-13 (#592 PR-5: `update_run` production surface, closed)

- New action surface `update_run` in `ProductionOperatorConsole` (exact paths `POST operator/websites/{uuid}/updates` and `.../updates/{uuid}/close-unknown`, only websites in `PRODUCTION_OPERATOR_WEBSITE_IDS`, controller re-check). **Closed by default**; this PR changes no production env. Needs `updates.run` (no new permission).
- Production-only gate: `UpdateController::store` refuses with `PRE_UPDATE_BACKUP_NOT_REQUIRED` when the website's `BackupPolicy` does not require a pre-update backup (PROBONO, `BACKUP_PRE_UPDATE_REQUIRED=false`); nothing is queued. Update and close buttons show only while the surface is open for the website (and, for updates, the policy requires the backup).
- Route census: both update routes are now `update_run` (count stays 41). Tests: `ProductionOperatorUpdateRunTest` (10) plus the surface/order assertions in `ProductionOperatorConsoleTest`.
- Opening the surface is a separate Owner GO after the E2E rehearsal (PR-6/7/8 and Connector 0.4.13 rollout first).

## Update — 2026-12-13 (#592 PR-4: Connector 0.4.13, update stage marker)

- Connector source 0.4.13 (`release.json`, plugin header, CLAUDE.md, docs/CONNECTOR.md): the three update handlers call `set_time_limit(0)`/`ignore_user_abort(true)`, refresh the poll lease right before the upgrader, and write a durable stage marker through the new `Updates/UpdateStage` (`before_upgrade` → `upgrading` + previous version → `verifying`; cleared when the job finishes). A `JOB_INTERRUPTED` update result carries `stage`, `previous_version`, `target_version`, `version_on_disk`, `maintenance_file_present` (read-only: no re-run, no `.maintenance` removal). No payload/job-type change; operator page shows the stage and the maintenance-file note for an open unknown outcome.
- Tests: `UpdatesTest` +5 (marker during upgrade and cleared after, interrupted details with no re-run, unknown stage without own marker, maintenance file kept, plain version strings) run in the CI `wordpress` job (no local WordPress environment); `UnknownUpdateOutcomeTest` +1.
- NOT released: the signed 0.4.13 package, the Owner-key signing and the rollout (`CONNECTOR_UPDATE_ROLLOUT`) are a separate step with Owner GO. The server derives its advertised version from `release.json`, so check the package/signing gate before the next platform release.

## Update — 2026-12-13 (#592 PR-3: unknown update outcome)

- An update job that ends `JOB_INTERRUPTED` or expires as `NOT_REPORTED` is now recorded as `update.outcome_unknown` (not `update.failed`), is never re-run, and queues exactly one read-only `GET_INVENTORY` + `SITE_HEALTH` pair through `JobQueue::refreshCompatibility` (deduplicated; a site that cannot take read-only jobs just keeps the open state). New class `App\Connector\UnknownUpdateOutcome`; the open state is derived from the audit events `update.outcome_unknown` / `update.outcome_closed` by job UUID, so no migration.
- A new update for the same target is refused with `UPDATE_OUTCOME_UNRESOLVED` until an operator with `updates.run` closes the unknown outcome on that website (`POST operator/websites/{website}/updates/{job}/close-unknown`). The operator page shows "on the site now: X (update was pinned to Y)" from the stored inventory and never declares the update installed or failed (D4/D8). Customer activity text (en/hu) and operator text (en) added.
- Tests: `UnknownUpdateOutcomeTest` (6): interrupted, expired, no duplicate pair, refusal then close, permission and cross-website close, reported failure stays failed. Production update surface stays closed.

## Update — 2026-12-12 (#592 PR-9: public text matches what runs, D6)

- Owner GO 2026-12-12 for the D6 text clean-up. Public copy (en/hu) no longer promises a functional check or an owner notification that does not run: "Functional checks/test" became "Manual check of key pages after important updates" (Business/Secure; wording is the D6 text from the plan), the demo step result "Passed" is "Checked", the WooCommerce "Checkout flow check" and "Payment and order email checks" carry "(planned)", and the license section says WP CareGrid "records it and shows it in your dashboard" (the e-mail/portal notice is PR-7).
- Files: `lang/{en,hu}/home.php`, `lang/{en,hu}/pricing.php`, `lang/{en,hu}/dashboard.php` (demo labels). No config, price or plan change. Owner-published CMS content in the database is not changed by this PR: check Owner > Content for the old wording after release.
- Tests: `HomepageTest` updated, plus a guard that no public page says "functional test/checks" or "notifies the website owner" and that the two WooCommerce items stay "(planned)".
## Update — 2026-12-12 (#592 PR-2: honest update outcomes)

- `JobLifecycle::finished()` no longer calls a skipped update "completed" or an installed-with-critical-health update "failed": new audit events `update.not_run` and `update.installed_attention` (old rows unchanged). Each update event now also carries `from_version`, `to_version` (validated, bounded) and `checks` (`health_check` only when the connector reported a health result, else `none`).
- Customer activity (en/hu) shows the version change and "Health check ran; no functional check ran." / "No health result was reported; no functional check ran." Operator console labels (en) added. No migration, no config, no public text or pricing change; the production update surface stays closed.
- Tests: `OperatorActionsTest` +6 (skipped, partial, success with and without health, malformed versions, text guard).

## Update — 2026-12-12 (Owner password for Stripe credential saves)

- Saving or clearing `stripe_publishable`, `stripe_secret` or `stripe_webhook` in Owner → Integrations now asks for the current Owner password, like the AI provider keys (AppSec P3-5, Owner decision). The check is one shared `passwordRefusal()` in `IntegrationCredentialController`; a missing or wrong password writes nothing and shows `current_password` error. Other credentials (S3, Wordfence, SMTP, Számlázz.hu) are unchanged. On production the DELETE route stays closed by the surface gate; only POST (save) is reachable.
- Tests: `IntegrationCredentialTest` (+2: password required for save and clear, other credentials not asked) and the existing Stripe saves in `ProductionOwnerAdminSurfacesTest` send the password. Needs a release to take effect on production.
- Cleanup done the same day: the Wordfence 200 proof is still outstanding (the daily run answers 304 until Wordfence changes the feed); local scratch (`wpcg-vendor-602`, `/tmp/wpcg-pr615-prod.*`) removed, the pinned Composer 2.8.4 phar moved to `~/.local/share/wpcg-tools/composer284/`.

## Update — 2026-12-12 (B5 operator procedure, off-host)

- [Vendor generations runbook](PRODUCTION_VENDOR_GENERATIONS_RUNBOOK.md) covers the G1 build, N0–N5 approvals, disabled installation, Phase B recovery and the second v2 release. It supersedes the shared-vendor swap for this transition.
- #610 merged at `ca72aa45` with 47 successful checks at `e62abb80`. B2–B3 source at `10a91d63` received independent AppSec and integration QA source approval. No host step was performed. N0 still has to measure the active artifact and the final pinned helper needs fresh review before installation.
- Both archived trees passed the generation checker using the build metadata alongside the extracted vendor directory. The five #601 package distributions matched their local reference exports. The #604 lock hold remains until N4.

## Update — 2026-12-11 (B2/B3 production helper 2.1.42, source only)

- [Helper 2.1.42](PRODUCTION_HELPER_INSTALL_2_1_42.md) uses exact per-release vendor generations for ordinary candidates, including resumed candidates. Existing v1 releases keep the receipt-bound 2.1.41 rules. Both B1 jobs passed on `e62abb80`. No host changes, release, Composer lock change or audit exception change.
- **N0 remains open.** The current v1 release is `4f70acf9`. Its release artifact SHA-256 is missing. The helper rejects all 2.1.41 predecessors until measurement, repinning, tests and review. Preserve the v1 release, PASS and shared vendor through N5.
- **N4 correction to design R.1.** Restoring the #601 lock triggers Phase B rehearsal even without DDL. Plan for the existing maintenance gate and journal. Post-switch failure or interruption without a durable receipt requires fenced recovery. The automatic pointer rollback described in R.1 applies only to Phase A.
- The new suite uses both historical locks, private filesystem metadata and synthetic host identities. It covers discovery, preflight, activation, rollback and receipt recovery with mocked services. The installer remains disabled first. The separate Owner approvals remain outstanding.

## Update — 2026-12-11 (B1 generation integration gates)

- B1a uses a fresh GitHub-hosted Ubuntu 26.04 runner. The fixtures under `scripts/tests/vendor-generations` come from trees `399c1f48` (AppArmor 1.0.31) and `9ea566b6` (FPM 1.0.30). Their inventories and bytes must match the 2.1.41 confinement pin. The separate runtime profile comes from the checkout. This exercises AppArmor without the production seccomp chain. Never run the privileged harness on a workstation or a production host.
- Both lanes use the checkout's application code with historical Composer inputs from `4f70acf9` (G0, held lock) and `6d915e75` (G1, #601). The fixture release names identify the input commits. Both use v2 bridges. The live predecessor still uses v1. The non-hidden fallback in B1a is a separate path experiment.
- B1b keeps the sealed FPM network and policy checks. Both lanes require G0 → G1 → G0, worker replacement after USR2, Laravel 13.44.1 → 13.46.0 → 13.44.1 and five reflected paths in OPcache with no foreign vendor. B1a also requires kernel denial records for a DAC-readable copy and a DAC-writable sentinel. The FPM copy is inside the pool's open_basedir to isolate AppArmor.
- B3 requires both jobs green. No production acceptance or helper change follows from adding these checks.

## Update — 2026-12-11 (vendor generations B4, off-host only)

- Added the standalone generation installer and isolated root tests. The installer uses the pinned B0 checker, holds the existing deploy lock, verifies a private staged tree before publishing, and only verifies an existing generation. The GC report lists references and never deletes anything.
- Isolated filesystem rehearsal with the held lock (G0) and #601 (G1) passed install, verify and reference reporting for both 97-package builds. No host changes or production acceptance. B1 AppArmor/FPM proof and B2–B3 helper support remain pending. The #604 lock and audit exceptions remain until N4. Since #602 is live, N5 will use a later approved primary head for the second v2 deployment.

## Update — 2026-12-12 (N6 done: `6d80fe56` LIVE via helper 2.1.42, vendor generation G2)

- **Live:** release `6d80fe5695774c25b3e120e68133160817443c8a` (previous `e2d8eeb0`): #615 (phpunit 13.4.8 → 13.5.2 and `nikic/php-parser` 5.9.0 → 5.10.0 in the production packages). Receipt `deploy-37570043ce93b6dc595c-3b54a36508ae.json` (sha256 `b465f13da554e31e4ad07f9251c80f52f2ba751df0ee6764d6ea5fe21f26ed21`), `release_accepted`, artifact `c3d6b36d89a3844e37aca7a1a49e311a33279263e00409f2faa020b7e5bf01ae`, 49 s. `database_changed=false`, Phase B journal COMPLETE, preflight PASS, `/up` `/login` `/hu` `/en` 200, workers running, 0 production.ERROR.
- **Vendor generation G2:** packages key `fa0ba192d7255ad6f79893fc121769d46c7d3a0a8f9c330303526fe48edbcf85`, tree `48c70b3c9f387b968f1f2f0f4b6dfb089097a24573d6e40fb34f52df0f34069d`, lock `682cb2b43d76683af6c8071509f366dd3272dda94562bbe780b7ca49b922c95b`, 97 packages, tar `0e834a462d38f334873a0c01a64d023db42960109531557b4c83921f7d25da18`. Built off-host with the pinned toolchain (PHP 8.5.13, Composer 2.8.4, `--repeat` identical, `composer audit` clean, checker packages-digest/provenance/tree/generation PASS) and installed beforehand with the B4 installer (install and `--verify-only` PASS, checker 13/13) without touching the live release. G1 (`3be08966…`) stays installed.
- **Reviews:** AppSec and integration QA PASS (GPT-6 Luna) on PR head `0b6a232b`; V3 records on #174. The first local QA run failed for environmental reasons only (MySQL-only concurrency test under SQLite, bare `php -S` 404 identical with G1); CI on the PR head was green, including the MySQL server tests.
- **Routine for a lock change (N5/N6 pattern):** build G(n) off-host from the PR lock, review, install with B4 (no release impact), merge the PR, wait for CI on the release head, package and collect evidence, then one root run: install evidence, close the fence, drop the `wpcg_prod_trigger@localhost` placeholder on the 3309 restore instance, preflight, `release`; afterwards recreate the placeholder, postcheck (assert the new generation key, tree and lock), open the fence. The Dependabot PR branch must be updated with the primary before merging and the V3 records bound to the final PR head.
- **Open:** sandbox re-test of the checkout success page after payment, live Stripe switch steps 5–8 (separate Owner GO), key escrow archives and old `/root` env backups (shred only on explicit Owner GO).

## Update — 2026-12-12 (N5 done: `e2d8eeb0` LIVE via helper 2.1.42, checkout success page fix)

- **Live:** release `e2d8eeb0c96f138d057ceeff26a5e49bfa4fa325` (previous `d8b0ad3a`), the second v2 release (routine, no lock change, vendor generation G1 unchanged). Receipt `deploy-6d6e4e14e5855652b36f-dc9f4433c6ee.json` (sha256 `c86fe1c9f324cc123f800b9fb5de6b08852b54b817e960a798ddbeb015aa31f5`), `release_accepted`, artifact `77c9420537879bc2465243746c2febfa1c15fff4a20267062c0b8c5030331bd8`, 47 s. `database_changed=false`, Phase B journal COMPLETE, preflight PASS, `/up` `/login` `/hu` `/en` 200, workers running, 0 production.ERROR.
- **Content:** #617: after the verified webhook provisions the customer, the checkout success page kept showing "payment is being confirmed" to the logged-out buyer, because the intent now carried a `customer_id` and the page dropped it for a browser without a customer. Only a different logged-in customer is refused now; the session proof of the starting browser is unchanged. Two tests added. AppSec and integration QA PASS (GPT-6 Luna) on PR head `bdc8f666`, V3 records on #174.
- **Window order that worked (use for N6):** package as deploy, wait for CI on the release head (the evidence collector refuses with `ci_evidence_failed` while CI runs), collect evidence, then in one root run: install evidence, close the fence (reset-failed the scheduler service), drop the `wpcg_prod_trigger@localhost` placeholder on the 3309 restore instance, preflight, `release`. After PASS: recreate the placeholder (locked), postcheck, open the fence. No HOLD, no 503 outside the release itself.
- **Open:** #615 (phpunit 13.5.2) also moves `nikic/php-parser` 5.9.0 → 5.10.0 in production `packages`, so the vendor generation key changes (`3be08966…` → `fa0ba192…`) and needs its own generation and release; its lock also lowers `plugin-api-version` 2.11.0 → 2.9.0 (check). Sandbox re-test of the success page after payment. Live Stripe switch steps 5–8 (separate Owner GO).

## Update — 2026-12-12 (N4 done: `d8b0ad3a` LIVE via helper 2.1.42, #601 packages in production)

- **Live:** release `d8b0ad3a984ff4c6422db8b9a87509fbf97e67da` (previous `4f70acf9`), the first v2 release, through helper 2.1.42. Receipt `deploy-069fd93c392559305086-741acf8e6be3.json` (sha256 `d5991b8c9d03de939aa8ed32a514723cfe86af551542d8cc3244ab8a2e733bef`), outcome PASS `release_accepted`, artifact `7f8ef933cb5c40bd40f6307227c08e5dc70a21b84841efd7fa5d0b7105c5c01e`. Vendor generation G1 (`3be08966…`, tree `ea9a0946…`, lock `cd8bc535…`). `database_changed=false`; the Phase B backup, isolated restore and migration rehearsal ran, the journal is COMPLETE and bound to this PASS. The runbook N4 receipt and journal assertions all matched, `preflight` PASS for `d8b0ad3a`.
- **Packages now live:** laravel/framework 13.46.0, nesbot/carbon 3.15.2, guzzlehttp/guzzle 8.6.5, guzzlehttp/psr7 3.6.1, phpseclib/phpseclib 3.0.59. The Owner-accepted advisory exposure of the #604 lock-hold ended with this release. Merge freeze lifted. `shared/vendor` (G0) and the `4f70acf9` release are retained unchanged (no automatic GC); there is no path back to `0ee4f182`.
- **Review evidence:** #614 (restore the #601 lock) head `c41590ad`, base `03c30495`: AppSec and integration QA PASS (GPT-6 Luna), V3 records and artifacts on #174; CI green on the PR head and on the merge push.
- **What happened in the window (for N5):** (1) the scheduler service stayed `failed` after the first `jobs close`: `systemctl reset-failed` and close again. (2) Phase B needs the placeholder account `wpcg_prod_trigger@localhost` absent on the isolated restore instance (port 3309). The first `release` attempt reached Phase B and held with `phase2b_restore_definer_preexisting`; the pointer did not move, but the maintenance gate and a PREPARED journal remained, so `/login`, `/hu` and `/en` returned 503 for about four minutes (`/up` stayed 200). The controller preflight cannot pass while that gate is down, so the interrupted release was resumed with the helper's own `authorize` and `deploy` (33 s, PASS) without touching any journal, ledger or receipt. Next time drop the placeholder **before** the first `release`. (3) After PASS the placeholder was recreated (locked) and `jobs open` followed. (4) Evidence was collected twice (30-minute lifetime) with `collect42.py`.
- **Production settings after N4:** `BACKUP_RESTORE_ENABLED`, `ADMIN_ACCESS_OPERATOR_FULL_ADMIN` and `SECURITY_REMEDIATION_ENABLED` false; `STRIPE_MODE=test`, `STRIPE_ALLOW_LIVE_MODE=false`. The Healthchecks.io heartbeat raised its down alert while the fence was closed, which confirms the monitoring path.
- **Open:** N5 (second v2 release, routine), Dependabot #608 (composer, needs its own release), Stripe test purchase follow-up (post-payment confirmation page still shows pending), live switch steps 5–8 (separate Owner GO).

## Update — 2026-12-12 (vendor-generations N0–N3 done; N4 source PR: #601 lock restored)

- **Host steps done (Owner GO each, read-only evidence or reviewed installers, no release):** N0 measurement (live `4f70acf9`, artifact `6cac34f396e42ae9a1d9168a8cc2bc2739b06a41af4442777f48c5b3b80f691c` pinned by #613); N1: G1 (`3be08966…`, tree `ea9a0946…`, 97 packages) installed under `releases/.vendor-generations/` by the B4 installer, install, `--verify-only` and the checker all PASS; N2: helper 2.1.42 installed disabled (`INSTALL=PASS`, verify `NO_OP`, admission EXACT, BPF unchanged, Phase B policy restored byte-identical); N3: `production-v2.1.42.json` enabled (`64ce0014…`, only the five source pins differ from the 2.1.41 policy), jobs fence closed, controller preflight PASS for `4f70acf9`, fence reopened. The live release, its PASS and the shared vendor are untouched; 2.1.41 stays enabled.
- **This PR (N4 source):** restores the exact #601 lock (`cd8bc535…`; laravel/framework 13.46.0, nesbot/carbon 3.15.2, guzzlehttp/guzzle 8.6.5, guzzlehttp/psr7 3.6.1, phpseclib/phpseclib 3.0.59), removes all 17 temporary `config.audit.ignore` entries and the `validate_no_audit_relaxation` exception (`composer.json`, `composer.lock` and the policy test are byte-identical to `6d915e75`). The guard rejects `config.audit` and `config.policy` again, so the Owner-accepted advisory exposure ends when N4 is released. Docs: stale runbook HOLD header, helper install status and the lock-hold TODOs are updated.
- **Not released yet.** Merging this PR changes only the primary head. Production runs the old packages until N4: Phase B (lock change, backup and isolated restore rehearsal), fresh signed offline evidence for the final head, V3 review records on issue #174, then the helper release and its PASS receipt. N4 is the one-way door. Merge freeze on the primary stays in force until N4 PASS.

## Update — 2026-12-11 (production release of primary `4f70acf9`: #593 + #602 + #604 LIVE)

- **Live:** release `4f70acf9c017d75468756d5c53302a6511069a88` (previous `0ee4f182`) through helper 2.1.41, Phase A (`database_changed=False`, no migration), no vendor swap. Receipt `deploy-1ddacc55dff7d27ad701-422c03a3032f.json` (sha256 `f017faf468056fc6f83f526fa753f0aafed786eabbe46e2684376e27f80d90a6`), outcome PASS. V3 review records for #602 and #604 are on issue #174.
- **As usual:** the first deploy attempt gave the known `file_mode_invalid` HOLD; the identical retry passed.
- **Shared vendor untouched:** 97 packages, tree `94a04109…`, live lock package digest `4f8d6970…` (the lock-hold of #604). Production still runs laravel/framework 13.44.1, nesbot/carbon 3.15.1, guzzlehttp/guzzle 8.6.0, guzzlehttp/psr7 3.6.0, phpseclib/phpseclib 3.0.58. The 17 advisories ignored by the temporary `config.audit.ignore` stay Owner-accepted until vendor-generations N4, which restores the #601 lock and removes the ignore and the guard exception.
- **Post-checks:** jobs fence open, both queue workers and the scheduler running, `/up` and `/login` 200, `/owner` and `/operator` redirect to login, 0 `production.ERROR` in the worker log. `BACKUP_RESTORE_ENABLED` and `ADMIN_ACCESS_OPERATOR_FULL_ADMIN` false; `SECURITY_REMEDIATION_ENABLED` unchanged (the release does not touch `.env`).
- **#602 (Owner Stripe credential form) is released.** The Owner entered the TEST keys in Owner → Integrations. Read-only production check afterwards: `STRIPE_MODE=test`, `STRIPE_ALLOW_LIVE_MODE=false`, both Product IDs and all 48 Price IDs configured, `pricing:verify-stripe` 48/48 `ok`, `system:check` Stripe OK and Mail OK. Not yet done: the test purchase and the webhook endpoint check in the Stripe sandbox. Live switch (steps 5–8 of [STRIPE_LIVE_SWITCH.md](STRIPE_LIVE_SWITCH.md)) needs its own Owner GO.
- **Open:** vendor-generations N0–N5 (restores the #601 lock), #592 remote updates, escrow archives and shred only on Owner go, Owner decision on an optional `current_password` for Stripe saves.

## Update — 2026-12-11 (Owner decision: lock-hold release under helper 2.1.41)

- **Decision:** release the current primary (#593 + #602 + docs, all merged) now under helper 2.1.41 by holding `composer.lock` at the exact `0ee4f182` lock. The 2.1.41 package-map rule requires a candidate to match the live shared vendor (97 packages, tree `94a04109…`); changing five locked packages is non-additive and also makes the live release fail the released rule if the vendor is swapped first.
- **Measured evidence:** the off-host build report for the #601 lock produced vendor tree `ea9a0946…` and archive `baa15493…`; `provenance old.lock new-vendor --released` fails on exactly `laravel/framework`, `nesbot/carbon`, `guzzlehttp/guzzle`, `guzzlehttp/psr7` and `phpseclib/phpseclib`. The held lock's package digest is `4f8d69703946450a8165c523226fa1227b5baecc571a1cc754c0d029420b48e6`, the live vendor family. Production already runs 13.44.1 / 3.15.1 / 8.6.0 / 3.6.0 / 3.0.58, so this release changes no package version and no production vendor contents; the existing advisory exposure of those versions (17 advisories, including one high-severity phpseclib ChaCha20-Poly1305 advisory; phpseclib SFTP is used by backup storage) is NOT removed but temporarily accepted by the Owner (2026-12-11), with removal at the vendor-generations N4 step as the deadline and the #601 upgrade as the remediation. Reachability of the individual advisories in this application was reviewed but not proven absent.
- **Audit exception (PR #604):** root `composer.json` temporarily ignores exactly the advisory IDs reported for the held versions; the CI policy test pins the full ID set and all five held versions. Composer 2.8.4 string reasons cite this PR and the docs. No wildcard, object `apply` form, or `config.policy` is allowed. The Composer audit CI steps remain unchanged.
- **Deferred:** the #601 five-package bump moves to vendor-generations N4. At N4, restore the #601 lock (`git show 6d915e75:composer.lock` equivalent), remove all temporary ignore entries, and remove this exception from `validate_no_audit_relaxation` so CI again rejects every `config.audit` block. The Owner's advisory review and related advisory documentation remain open.
- **Verification target for this PR:** `lock-diff` against `0ee4f182` has zero package-map changes; `packages-digest` is `4f8d6970…`. This does not deploy or alter application code.

## Update — 2026-12-10 (#595 option B revised after #601: first v2 deploy carries the new lock)

- **Docs only** ([PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md](PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md) new chapter R, [PRODUCTION_VENDOR_GENERATIONS_PLAN.md](PRODUCTION_VENDOR_GENERATIONS_PLAN.md) new chapter R; superseded parts marked, not rewritten). No code, helper, lock, `composer.json`, CI or server change.
- **Measured from the repo:** live `0ee4f182` = v1 bridge on `shared/vendor` (tree `94a04109…`), lock `15095251…`, generation key **G0** `4f8d6970…`. Primary head `6d915e75` (#593 + #601) lock `cd8bc535…`, key **G1** `3be0896624a5c6c678678c1e384abbed70bb6778493ef7a77a45f7a332005c47`. Exactly 5 packages change; no add/remove; `content-hash` and `plugin-api-version` 2.11.0 unchanged. No `database/`, `config/` or `bootstrap/` change since `0ee4f182`, so the first v2 deploy is expected to be Phase A.
- **First v2 deploy (N4) under helper 2.1.42:** live L (v1) keeps the 2.1.41 rule, byte-identical, against the unchanged `shared/vendor`. The candidate H gets a v2 bridge on **G1** (exact rule, full tree). **Only G1 must be pre-installed.** G0 is not needed for N4, its automatic rollback to `0ee4f182` or the interrupted-activation recovery. A lock revert to G0 is blocked by the CI audit step anyway. Recommendation: do not install G0; keep archive `6b89890e…` off-host.
- **One-way door:** the commit point is N4's pointer switch. From then on only 2.1.42 can finish or roll back. The door closes with N4's PASS receipt; after that there is no path back to `0ee4f182`. Until the second v2 deploy (N5), keep `shared/vendor`, `releases/0ee4f182…` and its receipt untouched.
- **Side effects of #601:** nothing can be released with 2.1.41, so there is no hotfix path until N4. For the same reason the live release cannot move, so the `_PRED_2141_*` measurement cannot drift. Re-enabling 2.1.41 after N3 restores only preflight/fence, not releases.
- **Revised sequence:** host steps N0 (read-only measurement) → N1 (installer + G1) → N2 (2.1.42 disabled-first) → N3 (enable, preflight) → **N4 (one-way GO)** → N5. Every host step needs an Owner GO and the root password card. PRs: B1 ∥ B4 → B2+B3 → B5. B1 and B3 now use the real G0/G1 locks instead of a synthetic or carbon-only one. **B6 is dropped.** Estimate: about 2–3 weeks to N4.
- **New ordering rule:** merge freeze on the primary from the G1 GO until N4 PASS, because the helper only releases the current head.
- **#593** ships in N4. **#602** (no migration, lock or env change): recommended after N4, as N5, which is also the first v2→v2 deploy.
- **`TRUSTED_PROXIES` (plan text, now closed, see below):** the effective value is the **cached config** of the live release (every release runs `config:cache`), not only `.env`. Read both, that key only, as root (commands in B design R.4). If it is `*`: the interim fix is the existing manual `.env` + `config:cache` procedure ([PRODUCTION_RUNTIME_JOBS.md](PRODUCTION_RUNTIME_JOBS.md)), with Owner GO, without waiting for N4.
- **Off-host G1 build:** `build_production_vendor.py --repeat` with the 2026-12-09 toolchain (PHP 8.5.13 `a4c38289…`, Composer 2.8.4). Do not use `--old-archive` (it is pinned to `b098ed4b…`); compare with G0 through the checker's `compare`. Composer 2.8.4 on this lock is expected to work, because the live lock is also `plugin-api-version` 2.11.0 with `published-time` fields, but this is **not verified yet**.
- **Owner decisions 2026-12-10 (B design R.5, replacing the open questions):**
  1. G0 is **not** installed; N1 installs G1 only.
  2. #593 ships in N4; #602 is a separate N5, the first v2→v2 deploy.
  3. `TRUSTED_PROXIES` is **empty** in the production `shared/.env` (not `*`): no trusted proxy, nothing to do. The #601 Owner action is **closed**.
  4. Merge freeze on the primary from the G1 GO until N4 PASS: accepted.
  5. The ~2–3-week release pause (no hotfix path until N4): accepted.
- **`TRUSTED_PROXIES` residual:** the live release's cached config (`current/bootstrap/cache/config.php`, the `trusted_proxies` key) was not read. It could differ only if `.env` changed after the `0ee4f182` build or after the last manual `config:cache`; low risk. N0 may read that one key; N4 rebuilds the cache from the empty value.

## Update — 2026-12-10 (Owner: the three Stripe credentials may be entered on production; not deployed)

- **Decision (Owner, 2026-12-10):** the Stripe keys go in with a code change. `ProductionOwnerMutations::INTEGRATION_CREDENTIAL_IDS` is now `wordfence_feed`, `stripe_publishable`, `stripe_secret`, `stripe_webhook` and nothing else. The gate itself is unchanged: fixed, exact, lowercase ids read from the form body (`POST /owner/integrations` only; array, empty, other case, padded, list, query-string-only and JSON ids stay the empty 404). No DELETE, no AI health check, no backup/SMTP/Cloudflare/invoicing id.
- **Deploy:** into production only **after the vendor generations are live, together with #593**, as one regular release. **No env change:** the allowlist is a constant in code, `PRODUCTION_OWNER_MUTATIONS` already lists `integrations_manage`. No migration.
- **Storage and audit (reviewed, unchanged code):** `Crypt::encryptString` into `integration_credentials.value`; the page shows only set / not set; the audit row is `integration_credential.updated` with actor, `integration_credential` / id and time (plus the request IP every Owner audit row carries), `data` is null; the `Log::info` line carries the id only. Tests assert the secret and its prefix/suffix appear in no response, page (`/owner/integrations`, `/owner/system`, `/owner`), session, audit row or log line, also for rejected input.
- **Live-mode guard assessment (no P1):** saving a key does not turn live money on. `STRIPE_ALLOW_LIVE_MODE`, `STRIPE_MODE` and `PRODUCTION_PILOT_STRIPE_LIVE_APPROVED` are environment-only and nothing in the Owner form can write them. A stored `sk_live_` key with the guard off is refused by every gateway (checkout, coupons/offers, subscription management, portal, reader), by the catalogue guard, and closes the pilot gate (`stripe_secret_not_test`); with only `STRIPE_ALLOW_LIVE_MODE=true` it closes with `stripe_live_mode_allowed`. A new test stores a live key through the real route and asserts those refusals. No code protection was added for this (see below).
- **Consequences the Owner should know (documented in PRODUCTION_OPERATOR_CONSOLE.md):**
  - A non-test or mixed key set closes the whole pilot gate while in test mode (customer portal, checkout, `/stripe/webhook`, Connector heartbeat and job polling): monitoring and scheduled backups of the pilot site stop until a correct key is entered. The form now refuses a value of the wrong shape or of the other Stripe mode (review round 1, below), so what remains is a well-formed key of the right mode that is stale or belongs to the wrong account, and a partial replacement (only the secret changed to live while the stored publishable key is still a test key closes the pilot with `stripe_publishable_not_live`: the form checks each field alone, so enter all three together).
  - A stored value always wins over `.env` and cannot be cleared on production (DELETE is closed): rollback is replacing the value; the `.env` rollback in STRIPE_LIVE_SWITCH.md applies only while no stored Stripe value exists.
  - `stripe_webhook`: a wrong secret makes every real event fail the signature (Stripe retries for a few days); the pilot gate only checks that it is set.
  - To go live, set `STRIPE_ALLOW_LIVE_MODE` and `STRIPE_MODE` first (live switch step 5), then enter the live keys (step 6), and set the live approval last (step 8).
- **Save-time check (built in review round 1):** see the review-round bullet below. It changes the live-switch order for typed keys: mode first, then keys, then the approval.
- **Tests:** `ProductionOwnerSurfaceGatesTest` (allowlist exact, each Stripe id opens, every other id, ~20 near-miss Stripe ids, DELETE/form DELETE/real PUT/id in path/AI health stay 404) and `ProductionOwnerAdminSurfacesTest` (enter + replace each Stripe id over the real route, encrypted, no leak, audit; rejected input not echoed/stored/audited; DELETE of the three stay closed; stored live key vs the guard).
- **Show/Hide toggle (follow-up commit):** every secret value field on Owner → Service Credentials (Stripe, Wordfence, SMTP, S3, Számlázz.hu and the AI providers) now has a keyboard-reachable Show/Hide button (`x-owner.secret-input`, Alpine only, `aria-pressed`/`aria-label`, hidden without JavaScript) so the Owner can check the `sk_`/`pk_`/`whsec_` prefix after pasting; the field is `type=password` and empty by default, the server still never renders a saved or rejected value (no `old()`), and the field is hidden and emptied again on submit, page hide and back/forward restore. No JavaScript source changed, so the committed Vite build is byte-identical (`verify-committed-vite-build.py` green).
- **Review round 1 (AppSec + QA, both PASS; fixed in follow-up commits):**
  - **Format and mode check (AppSec P2-1):** `IntegrationCredentialController::store` refuses, with a fixed English message that never quotes the value, a `stripe_secret` that is not `^sk_(test|live)_[A-Za-z0-9]+$` (round 2: a restricted `rk_` key is refused, because the pilot gate's live branch and the subscription gateways accept only `sk_`), a `stripe_publishable` that is not `^pk_(test|live)_[A-Za-z0-9]+$`, a `stripe_webhook` that is not `^whsec_[A-Za-z0-9]+$`, and a key whose mode differs from `services.stripe.mode` (STRIPE_MODE; the setting `ProductionPilot` and `CatalogueGuard` compare against; a server mode that is neither test nor live makes the form refuse every key with its own message; the webhook secret carries no mode and is accepted in any mode). The other ids keep their rule. **Consequence for the live switch:** live keys can be typed only after `STRIPE_ALLOW_LIVE_MODE=true` and `STRIPE_MODE=live`, and before `PRODUCTION_PILOT_STRIPE_LIVE_APPROVED=true`; going back to test means `STRIPE_MODE=test` first, then the test keys. STRIPE_LIVE_SWITCH.md and PRODUCTION_OPERATOR_CONSOLE.md say so.
  - **JSON body (AppSec P3-1):** the gate also requires a form content type (`getContentTypeFormat() === 'form'`, not JSON), because the real request path decodes a JSON body into the same field the gate reads; the gate test now builds the request with `Request::createFromBase(SymfonyRequest::create(...))` like the kernel does.
  - **Tests:** the success path asserts the secret (and its prefix) is in neither `session()->all()` nor the page the redirect leads to; a hardcoded list of ids that must stay closed (s3_*, platform_backup_s3_*, ses_*, smtp_password, postmark, resend, szamlazz_agent, cloudflare_api_token, ai_*) is independent of the allowlist constant (AppSec P3-2).
  - **Smaller:** `dontFlash(['token', 'value'])`; the toggle input gets `autocapitalize="off" autocorrect="off"` and the button a constant `aria-label` with `aria-pressed` carrying the state; STRIPE_LIVE_SWITCH.md Rollback now says a stored value beats `.env` and production cannot clear it (re-enter the test keys); OWNER_ADMIN, STRIPE_LIVE_SWITCH and PRODUCTION_OWNER_ACCESS_NEXT say the capability goes live with the release that carries #602 (after the vendor generations, with #593, no environment change); after a key replacement run `php artisan queue:restart` (workers keep the booted key up to their `--max-time`).
  - **Round 2 (delta reviews: AppSec PASS, QA CHANGES_REQUIRED on the Gitleaks failure):** the Gitleaks pins above; `stripe_secret` accepts only `sk_` (an `rk_` key is refused in both modes, with a hint on the page and in the message that a standard `sk_` key is needed); an array `id` (`id[]=…`) is a validation redirect, not a 500 (non-production profiles); the `dontFlash(['token','value'])` default is tested through a route that throws a `ValidationException`; an unknown server mode gets its own message; `WHSEC_` upper case is covered; the Rollback now includes the configuration cache rebuild after `STRIPE_MODE=test`.
  - **Open (not built):** re-asking for the Owner password when saving a Stripe credential, as the AI keys do (AppSec P3-5) is a separate decision; a data-provider test over all six Stripe gateways for the live-key refusal (AppSec P3-9) is optional.
- **CI note:** Quality was red until the lock bump (#601) was merged into the base (the dependency audit); with #601 merged and the branch updated it is green. The pinned `.gitleaksignore` entry covers the single historical fixture in `8efa69b5`; **Round 1 was not clean:** four fixtures in `144684bd` (the `stripe_secret` data-provider lines 409, 411, 413 and 419 of `ProductionOwnerAdminSurfacesTest.php`) were flagged as `generic-api-key` (keyword `secret` plus a high-entropy literal), so the Gitleaks step failed. History is not rewritten: those four exact fingerprints (commit, file, rule, line) are pinned in `.gitleaksignore` with a comment, nothing wider, and the fixtures were rebuilt from short low-entropy fragments (`str_repeat('a1', 10)`, split prefixes) so no later commit adds a finding; Gitleaks 8.30.0 over the full history reports 0 findings with the pins.
- **CLAUDE.md:** not changed (section 6 and 11 rules are unchanged).

## Update — 2026-12-10 (Lock bump: laravel/framework 13.46.0, nesbot/carbon 3.15.2, guzzlehttp/guzzle 8.6.5, phpseclib 3.0.59; no audit ignore)

- **Decision (Owner):** one lock-bump PR against the primary branch that clears `composer audit --locked` **without any ignore**. It supersedes the carbon-only branch `claude/carbon-3-15-2-only` (closed #597; its guard is reused) and Dependabot #596.
- **Lock change (5 packages, nothing else):** `composer update laravel/framework nesbot/carbon guzzlehttp/guzzle guzzlehttp/psr7 --no-scripts`, then `composer update phpseclib/phpseclib --no-scripts`: `laravel/framework` v13.44.1 → **v13.46.0**, `nesbot/carbon` 3.15.1 → **3.15.2**, `guzzlehttp/guzzle` 8.6.0 → **8.6.5**, `guzzlehttp/psr7` 3.6.0 → 3.6.1, `phpseclib/phpseclib` 3.0.58 → **3.0.59** (new advisories published while this PR was open, see below; Guzzle 8.6.2 is the newest that does not need psr7 3.6.1; ≥ 8.6.4 is required). Measured from the base lock with `--with-dependencies` (dry run): 27 updates, 1 install (`symfony/polyfill-deepclone`) and 1 removal (`symfony/polyfill-uuid`), i.e. 23 updated packages beyond the four updated here (the whole `symfony/*` 8.1 → 8.2, `league/*`, `laravel/prompts`, polyfills); that is deliberately not done. `composer.json` `require` is unchanged (`^13.44.1` already admits 13.46.0), `content-hash` is unchanged, `wordpress/composer.lock` is unchanged. Composer 2.11 refuses to resolve versions that carry an advisory, and two advisories (below) match every 13.x, so the update itself needed `--no-security-blocking` (a CLI flag; nothing is written to the config).
- **Owner decision (2026-12-10) and what it supersedes:** the Owner chose one lock-bump PR (laravel/framework, carbon, guzzle, psr7, phpseclib; no audit ignore) that merges onto the primary **before** helper 2.1.42 is live. This **overrides** the accepted #595 option-B rules ([PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md](PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md)): the "critical ordering rule" (the lock must not reach the primary before 2.1.42 is enabled and G1 is installed), **D5** (the first v2 deploy, M4, is app-only with the same lock), **D6** (lock change is carbon only) and **step B6** (carbon-only PR). Consequence: with helper 2.1.41 every primary head carries this lock and cannot be released (`composer_vendor_lock_mismatch`); the first v2 deploy (M4) therefore already carries the updated lock (G1 is a 5-package lock, not carbon-only), and **#593 goes out together with it**. The M4/M5/M6 and G0/G1 steps of the B design must be revised accordingly; that is the task of the next B PRs (B1–B6). The two design documents carry a "superseded by #601" note; their content is unchanged.
- **No audit ignore:** both #594 `config.audit.ignore` entries (carbon) and the whole `config.audit` block are gone from the root `composer.json`; `content-hash` unchanged, `composer validate` OK. `scripts/tests/ci-supply-chain-policy-test.py` replaces the temporary-ignore registry (`validate_audit_ignores`) with the closed guard `validate_no_audit_relaxation` (any `config.audit` block or `config.policy` in either manifest, or a changed CI audit step, fails CI; self-tests with synthetic IDs for each case), taken from the closed #597 branch.
- **Advisories fixed by the bump (10 laravel/framework + 2 carbon + 2 guzzle + 3 phpseclib):** guzzle `PKSA-3vmw-783p-b41f`, `PKSA-qbjw-g7cw-56zd`; carbon `PKSA-f7y1-63y2-26n7`, `PKSA-4m8w-st5d-6d84`; laravel (fixed in 13.45.0) `PKSA-9k58-88tz-n56v`, `PKSA-72qz-99bg-gc1h`, `PKSA-8xww-thk8-8pd2` (distinct validation), `PKSA-d6ry-5qks-bts3` (IP spoofing via wildcard TrustProxies); laravel (fixed in 13.46.0) `PKSA-h3t8-9js4-fnmt` (enforceSameOrigin), `PKSA-xdzw-wz88-g4fr`, `PKSA-wc5q-4dzj-9kcd`, `PKSA-3hwq-8887-7jyg` (X-Forwarded-Prefix), `PKSA-5dj2-fd25-jhbd` (validation message placeholders), `PKSA-t3j2-z489-s8s7` (whereRelation/wherePivot two-argument form).
- **phpseclib (added while the PR was open):** three advisories on `phpseclib/phpseclib` ≤ 3.0.58 appeared on 2026-12-10 and failed the first CI audit: `PKSA-kwny-fnyz-754p` (`X509::validateURL()` regex metacharacters), `PKSA-6mz8-zz6m-8jbg` (`SSH2::ping()` reconnect without host-key check), `PKSA-pk8b-hbrx-nn4d` (high; ChaCha20-Poly1305 tag check skipped on the libsodium engine). 3.0.59 fixes them (transitive via `league/flysystem-sftp-v3`). The app uses phpseclib only in `SftpStorage` (`SFTP`, `PublicKeyLoader`, host-key fingerprint checked before any credential is sent); it does not use X509, `ping()` or ChaCha20. Production backup storage is S3 (Hetzner), not SFTP.
- **Two Packagist advisories had malformed ranges, since corrected (no ignore needed):** `PKSA-4hy6-m98j-dz9f` (CVE-2026-114508) and `PKSA-8qx3-n5y5-vvnd` (CVE-2025-27515) carried affected ranges with `|` (OR) where GitHub has `,` (AND) (`>=12.45.0|<13.27.0`, `<11.44.1|>=12|<12.1.1`), so Composer matched every 12.x/13.x version. GHSA-5wcm-3v2w-8362 is `>= 13.0.0, < 13.27.0` and GHSA-78fx-h6xr-vch4 is `>= 12.0.0, < 12.1.1`; the lock (13.46.0) was never affected. While the data was wrong, the first CI runs of this PR failed on them; a short-lived two-ID `config.audit.ignore` was added and then removed again. Packagist corrected both ranges on 2026-12-10 (15:51Z, per the AppSec review of #601), and `composer audit --locked` is now clean in the root and in `wordpress/` **with no ignore**.
- **Gitleaks (CI Quality, full history, all fetched refs):** the open PR #602 branch `claude/owner-stripe-credentials` contains commit `8efa69b5` whose test `tests/Feature/Owner/ProductionOwnerAdminSurfacesTest.php:304` has a synthetic `sk_test_51LeakCheck…` literal (rule `stripe-access-token`; the test feeds it through the Owner form and asserts it is never stored in clear text, logged or shown). It is not a real key, but the scan reports it for every PR while that branch exists. By Owner decision it is pinned in `.gitleaksignore` (the repo's mechanism, as for #344/#355) as the exact fingerprint `8efa69b5…:tests/Feature/Owner/ProductionOwnerAdminSurfacesTest.php:stripe-access-token:304`; no path or regex allowlist, #602 is untouched. Checked with Gitleaks 8.30.0 locally on the full history (4972 commits): exactly this one finding before, none after; a different `sk_test_` literal at the same path and line in another commit is still reported.
- **Guard (`validate_no_audit_relaxation`, CI Quality):** any `config.audit` block (ignore in map or list form, package-wide, `ignore-severity`, `abandoned`, an empty block) or `config.policy` in either manifest, or a changed or non-failing CI audit step, fails CI. The self-tests use synthetic advisory IDs. If an audit relaxation is ever reviewed again: string form only (Composer 2.8.4 rejects the object form `apply`), never `config.policy` (it changes the lock `content-hash` in Composer 2.11).
- **Behaviour changes for this application (13.45.0 / 13.46.0 release notes, advisory texts, vendor source):**
  - *TrustProxies wildcard (IP spoofing, fixed 13.45.0):* the app calls `TrustProxies::at('*')` only if `TRUSTED_PROXIES=*`. With `*`, the 13.19.1–13.44.x behaviour let a client-supplied left-most `X-Forwarded-For` entry become `request()->ip()`; 13.45.0 trusts only the calling proxy again. `request()->ip()` feeds the sign-in, MFA, VIES and checkout rate limiters and the audit log. With an empty or explicit-list `TRUSTED_PROXIES` nothing changes. The production value is env-only and was not read here (no server access); the Owner checks it separately.
  - *`X-Forwarded-Prefix`:* trusted proxies' invalid prefixes are now ignored. The app has no prefix deployment; `MarketingOnlyReleaseGate` already answers 404 to any request that carries the header (test exists). No change.
  - *`RedirectResponse::enforceSameOrigin()`:* new/changed method, not called anywhere in `app/`; `back()` redirects are unchanged.
  - *`distinct` rule:* used once (`OwnerSettings`, `pricing.enabled_currencies.*`, owner-only, values constrained by `Rule::in`). Empty/invalid-UTF-8 keys no longer bypass it; no behavioural difference for valid input.
  - *Two-argument `whereRelation`/`wherePivot` (and the null-operator `where()` fix):* no call of `whereRelation`, `orWhereRelation`, `wherePivot`, `whereMorphRelation` in `app/` or `database/`. No change.
  - *Vite:* `@vite` is used in layouts with a CSP nonce (`Vite::useCspNonce()` in `SecurityHeaders`). `Foundation/Vite.php` is identical in 13.44.1 and 13.46.0; the "unescaped Vite attributes" advisory (`PKSA-xdzw-wz88-g4fr`) is fixed through the `X-Forwarded-Prefix` validation above, not in the Vite class. The committed `public/build` is byte-identical to a fresh Node 22 build (`verify-committed-vite-build.py`: PASS, 25 files).
  - *Also in 13.45/13.46:* the `dimensions` rule no longer accepts SVG unless allowed (the app has no `dimensions` rule), message placeholders are replaced in one pass, `Request::isJson()` is case-insensitive, `LazyCollection::sole()`/`select()` fixes, `Translator::choice()` honours `determineLocalesUsing()`. None is used in a way that changes the app's behaviour.
  - *Carbon 3.15.2:* `isoFormat()`/`translatedFormat()` and `CarbonInterval::fromString()` are no longer quadratic (exposure analysis of #594: it was never reachable with untrusted input). *Guzzle 8.6.5:* response header parsing and proxy-credential handling for tunnelled origins; the app's outbound HTTPS clients (Stripe, S3, VIES, vulnerability feeds) use the normal handler.
- **ATTENTION — production releases are paused from this merge on:**
  - This is a non-additive lock change (five locked packages changed). The live shared vendor (tree `94a04109…`) still has the old versions, so release helper 2.1.41 rejects every primary head that contains this change with `composer_vendor_lock_mismatch` ([PRODUCTION_VENDOR_REFRESH.md](PRODUCTION_VENDOR_REFRESH.md) §3). Swapping in a new vendor first would fail the live release on the "released" rule.
  - **No production release is possible until [#595](https://github.com/zsoltacsai/wpcaregrid/issues/595) (per-release vendor generations, option B) is live.** The release of **#593** (remote updates `target_version` pin) goes out together with this lock, after that. Production keeps running laravel/framework 13.44.1, carbon 3.15.1, guzzle 8.6.0 and phpseclib 3.0.58 until then; the #594 exposure analysis below still holds for carbon.
- **Owner actions (open, tracked here):**
  - **DONE 2026-12-10:** the Owner read `TRUSTED_PROXIES=` as **empty** in the production `shared/.env`, so nothing is exposed and nothing is to do (see the #595 revision entry above). Original task: **Check the production `TRUSTED_PROXIES` value** (env only, not read by Claude). If it is `*`, `request()->ip()` can be spoofed through a client-supplied `X-Forwarded-For` on the live 13.44.1 (sign-in, MFA, VIES and checkout rate limiters, audit-log IP) until this lock is released, which is paused until #595 (estimated 2–3 weeks, [PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md](PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md) 8.1); then an explicit value (the proxy address or empty) is the interim fix, with Owner GO. Record the result here. With empty or an explicit list nothing is exposed.
  - Production keeps guzzle 8.6.0 (response-header parsing, proxy credentials for tunnelled origins) and phpseclib 3.0.58 (backups use S3, SFTP is not used in production) for the same period.
  - Optional before merging: decide whether to release #593 (the current primary head `4f95e77f`) with helper 2.1.41 first; after this merge that is no longer possible.
- **Tests:** full PHPUnit on SQLite, Pint, `ci-supply-chain-policy-test.py`, `composer validate`, Vite build check: see the PR description for the run results.
- No server was touched. No migration. No env change.

## Update — 2026-12-10 (#592 PR-1, PR #593: updates pinned to the version the operator saw; not deployed)

- **Decisions:** the user accepted D1–D8 of [REMOTE_UPDATES_PLAN.md](REMOTE_UPDATES_PLAN.md#52-döntések-elfogadva-2026-12-10) on 2026-12-10 as recommended (D6: public text and plan promises are settled separately, with Owner approval, before PR-4; until then no PR touches public text or pricing). The plan commit and the decision record are separate commits on this branch.
- **What (server only, source + tests + docs):** `RequestUpdate` takes the version to install from the stored inventory (plugin/theme `new_version`, core `latest_version`) and puts it in the job as `target_version`; the Connector (unchanged, it already honours the field) skips the update with `TARGET_VERSION_UNAVAILABLE` when WordPress offers anything else. The Operator Console form sends back the version it showed (`offered_version`); the server only compares it (never uses it as the target): a different, missing or empty value → `UPDATE_OFFER_CHANGED`; an inventory naming no usable version → `TARGET_VERSION_UNKNOWN`. Both refusals queue nothing (no update, no backup, no check). `JobType::validatePayload()` now **requires** `target_version` on `UPDATE_PLUGIN`/`UPDATE_THEME`/`UPDATE_CORE`, so no path can queue an unpinned update. The pre-update backup's `update_target` and the `update.requested` audit row carry `target_version` (no secret; the version is not secret). Core minor/major policy unchanged. The update history shows `target → version` and a hint for `TARGET_VERSION_UNAVAILABLE`.
- **CLI:** `connector:queue-job` update types now go through `RequestUpdate` (same checks, same pre-update backup) and need `--offered-version`; the payload may name only the plugin/theme, and `target_version`, `backup_uuid` and the core `policy` are refused (the old CLI path accepted them raw). Docs: [OPERATOR_CONSOLE.md](OPERATOR_CONSOLE.md), [CONNECTOR.md](CONNECTOR.md), README.
- **Review follow-ups (after merging base `9503ade6`, #594; `composer.json`/`composer.lock` and the supply-chain policy test are the base's, the #594 Carbon audit ignore included):** the inventory offer is pinned only when it is a valid version, not `"0"` (the Connector's `$target &&` would read it as "no pin"), and newer (`version_compare`, as WordPress) than the installed version the same inventory reports; same-version, downgrade, `"0"`/empty, trailing-newline offers and an unknown installed version → `TARGET_VERSION_UNKNOWN`, nothing queued. `JobType::VERSION_PATTERN` has the `D` modifier, and the update payload validation refuses a `"0"` target. `connector:queue-job --offered-version` on a job type that is not an update is an error (nothing queued) instead of being ignored. Docs: the plan wrongly said the Connector's WordPress integration tests do not run in CI; the `ci.yml` `wordpress` job runs the whole `wordpress/tests/Integration` suite (`UpdatesTest`, `JobsTest`, …) on every PR (PHP 8.2–8.5 × WP 6.8/7.1 × MySQL/MariaDB, plus SQLite). [CONNECTOR.md](CONNECTOR.md): `target_version` is required and always set by the server. **Known limitation (Connector, unchanged):** the Connector compares the offer with `version_compare(…, '!=')` (lax: `5.4-1` equals `5.4.1`) and its version pattern has no `D`; a strict comparison is a later Connector release (plan §2.1).
- **Not changed:** no migration, no Connector change or release, no env change, no production surface (the production `update_run` surface still does not exist; updates stay unreachable on production).
- **Tests:** new `tests/Feature/Connector/RequestUpdateTargetVersionTest.php` (12: plugin/theme/core pinned and delivered; shown version different/missing/empty/too long/array → refused, nothing queued; offer changed after page load; browser-supplied `target_version`/`backup_uuid` ignored; unusable inventory version → `TARGET_VERSION_UNKNOWN`; `"0"`/empty/trailing-newline/same/older offer or unknown installed version → `TARGET_VERSION_UNKNOWN`; core major policy unchanged; version only from the requested website's own inventory (other customer's site untouched); pinned version in the backup and a secret-free audit row; CLI same path; CLI `--offered-version` on a non-update job refused; history display). Updated: `OperatorActionsTest`, `JobsTest` (+7 malformed-payload cases: update without/with empty, `"0"` or trailing-newline target version), `PreUpdateAndRestoreTest` (released update keeps the pin), `CapabilityReadinessTest`, `ProbonoPlanTest`, `RecoveryModeTest`. Mutation self-check: removing the comparison, not setting the pin, using the browser value as the target, removing the unknown-version check, and making the payload field optional again each turn tests red; review round: removing the not-newer check, the `D` modifier, the `"0"` payload rule or the CLI refusal each turns tests red. Full SQLite suite locally after the review round: 2844 tests, 2740 passed, 33 skipped, 71 failing/erroring (45 failures + 26 errors), all in the four Wordfence/vulnerability-index test files (`VulnerabilityAndPostureTest`, `WordfenceV3IntegrationTest`, `SecurityVisibilityAndPermissionsTest`, `VulnerabilityAttributionDisplayTest`: `www-data` index permission setup on this workstation); the identical 71 test names fail on base `9503ade6`. CI is authoritative. Pint clean; supply-chain policy test PASS; Vite build check PASS with Node 22 in the first round (committed build unchanged; no template/CSS change in the review round).
- **Next:** two independent reviews + CI, merge, then release with the next regular release (no runtime effect while no update surface is open). Then PR-2 (honest outcome text/audit) per the plan; PR-9 (public text, Owner approval) before PR-4.

## Update — 2026-12-10 (B0: vendor generation format and off-host tooling, #595)

- **Scope (B0 of the option-B plan, PR #598):** off-host tooling and the normative format only. No helper change (2.1.41 unchanged), no runtime or confinement change, no `composer.lock`/`composer.json` change, no server access. Nothing on the host reads it; no production effect.
- **Format:** [PRODUCTION_VENDOR_GENERATION_FORMAT.md](PRODUCTION_VENDOR_GENERATION_FORMAT.md). It fixes:
  - the generation key `packages_sha256` (canonical JSON of the lock's `{name: [version, reference]}`, the helper's package-map rule);
  - the location `releases/.vendor-generations/<packages_sha256>/` (D1);
  - the canonical bytes of `generation.json` (exactly six keys);
  - the exact v2 bridge bytes, their symlink rule and the strict classification.
- **Primary lock `9503ade6`** (sha256 `15095251…`, 97 packages) → `packages_sha256` `4f8d69703946450a8165c523226fa1227b5baecc571a1cc754c0d029420b48e6`, the value in the design.
- **Tools:**
  - `production_vendor_refresh_check.py`: new read-only `packages-digest`, `generation DIR LOCK [--installed]` and `bridge-v2 DIGEST [--raw]` subcommands.
  - `build_production_vendor.py`: writes a canonical `generation.json` (O_EXCL, 0644) next to the archive, and adds `packages_sha256` (lock = built `installed.json`, else the build fails) and `generation_json_sha256` to the receipt. The receipt `schema` stays 1; the keys are only added.
- **Tests:** `scripts/tests/production-vendor-refresh-test.py`, already in CI Quality, extended from 15 to 42 tests (27 new).
  - It covers: the pinned digest formula; agreement with the real helper 2.1.41 exact rule (common fixture); the v2 bytes against the spec and the v1 layout; strict `generation.json` parsing; tampered, missing, extra, symlinked and special files; modes, owners and hardlinks; path escapes; `.incoming-*` names; non-determinism; the read-only guarantee; a build end to end with Composer stubbed.
  - Review follow-ups (v1 QA/AppSec): `generation --installed` checks the `vendor/` root group too, and the tests break the owner and the group separately (generation directory, `generation.json`, `vendor/` root); `--repeat` has a test that compares the second build's `packages_sha256`; the build reads the lock once (hash, copy and key from the same bytes) and fails with `build_lock_changed` if the copy changes.
  - Every critical check was mutated by hand, and each mutation makes the suite fail (the group conditions and the repeat comparison included).
- **Next:** B1 (CI AppArmor/FPM E2E of the generation path) and B4 (root installer) can follow under helper 2.1.41; B2/B3 (helper 2.1.42) need B0 + B1.

## Update — 2026-12-10 (Plan: per-release vendor generations, option B, #595)

- **Plan written, nothing implemented.** Two documents (Hungarian): [PRODUCTION_VENDOR_GENERATIONS_PLAN.md](PRODUCTION_VENDOR_GENERATIONS_PLAN.md) (how a non-additive `composer.lock` change can be released; options A/B/C) and [PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md](PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md) (implementable design for B). No code, config or lock change; no server access; nothing ran on the host.
- **Decision 2026-12-10:** option B (per-release vendor generations) chosen, option A (helper 2.1.42 with a fixed vendor transition and swap window) rejected. D1–D6 accepted as recommended: generations under `releases/.vendor-generations/<packages_sha256>/`; key = package-map digest; a separate pinned root script installs a generation (not the helper); in helper 2.1.42 a candidate always gets a v2 bridge, and a missing generation is HOLD; the first v2 deploy (M4, one-way) is an app-only change with the same lock; the lock change is carbon only (#596 not merged).
- **PR split:** B0 vendor-generation spec + off-host tooling (first, small); B1 CI AppArmor/FPM E2E; B2+B3 helper 2.1.42; B4 root installer `install_vendor_generation.py`; B5 runbook; B6 carbon-only lock + removal of the temporary audit ignore; B7 status. B0, B1, B4 can go out under helper 2.1.41.
- **Release ordering constraints:** the carbon lock must not reach the primary branch before helper 2.1.42 is enabled, the first v2 deploy (M4) is done and generation G1 is installed; otherwise the head is unreleasable and every other release is blocked. No release between the on-host `_PRED_2141_*` measurement and the 2.1.42 install. No other merge between the carbon merge and its deploy.
- **Root steps (all with Owner GO):** R0 read-only measurement (disk, `releases/` size, `_PRED_2141_*`, loaded profiles, CLI `open_basedir`, OPcache); R1 place the installer script and install G0; R2 install 2.1.42 disabled-first; R3 enable 2.1.42 (`jobs close` → `preflight` PASS → `jobs open`); R4 install G1 (carbon). R1–R4 write; R4 repeats per non-additive lock change.
- **Not verified yet:** whether the loaded AppArmor profiles and FPM `open_basedir` really allow reads under `releases/.vendor-generations/` (B1 E2E proves it), CLI `open_basedir`, whether the hosted runner can load AppArmor profiles, `_PRED_2141_*` values, G1 digests, free disk space, full tree-hash time.
- The temporary carbon audit ignore (review-by 2027-01-31) stays until B6.

## Update — 2026-12-10 (Carbon advisories: production lock held, temporary audit ignore, option A)

- **Advisories (published 2026-12-10, medium):**
  - `PKSA-f7y1-63y2-26n7` / CVE-2026-141398: `isoFormat()` and `translatedFormat()` take quadratic time in the format-string length.
  - `PKSA-4m8w-st5d-6d84` / CVE-2026-140253: `CarbonInterval::fromString()` takes quadratic time in the number of parts.
  - Both affect `nesbot/carbon <=3.15.1` and are fixed in 3.15.2. From that day, CI `composer audit --locked` failed the Quality job on every PR.
- **Decision (#594, option A, precedent `3e736b7b`):**
  - `composer.lock` stays at carbon **3.15.1**, identical to the primary branch. The production shared vendor does not change.
  - Reason: bumping carbon is a non-additive lock change, and release helper 2.1.41 cannot release it in either order ([PRODUCTION_VENDOR_REFRESH.md](PRODUCTION_VENDOR_REFRESH.md) §3). With the old vendor, the new head fails `composer_vendor_lock_mismatch`; with a new vendor, the live release fails the "released" rule.
- **Exposure analysis (read-only, #594):** no untrusted input reaches either function.
  - Every `translatedFormat()` format string is a constant (`'j M Y'`, `'j M Y, H:i'`).
  - `isoFormat()` and `createFromIsoFormat()` are not used.
  - The only string `CarbonInterval` path is `GfsRetentionEvaluator::unit()`, which builds one part (`"<int> days|weeks|months"`) from internal integers.
  - `$request->interval()` is not used, and `CarbonInterval::make()` is never called with request data.
- **Temporary audit ignore:** the root `composer.json` has `config.audit.ignore` for exactly these two IDs.
  - Each reason starts with `TEMPORARY, review-by 2027-01-31.` and cites this entry.
  - It uses the string form, because the pinned production build Composer 2.8.4 rejects the object form (`apply`).
  - It does not use `config.policy`, because Composer 2.11 hashes that key into the lock `content-hash`.
  - `wordpress/` has no ignore (no Carbon there).
- **Guard (`scripts/tests/ci-supply-chain-policy-test.py`, `validate_audit_ignores`, runs in CI Quality):** CI fails if any of these happens:
  - another ID, alias, package-wide or severity ignore, or any `config.policy` relaxation is added;
  - `wordpress/composer.json` relaxes its audit;
  - the CI audit step changes;
  - the date is after **2027-01-31**;
  - the lock no longer has carbon `<=3.15.1`.
- **Removal condition ([#595](https://github.com/zsoltacsai/wpcaregrid/issues/595)):** first, per-release vendor generations (option C) or a new, reviewed helper version. Then bump carbon to 3.15.2 through the vendor-refresh runbook (§4–§6), and remove the ignore together with its `TEMPORARY_AUDIT_IGNORES` entries.
- No server was touched. No migration.

## Update — 2026-12-09 (Security P3 follow-ups: decision scope in `FindingRecorder`, Wordfence link hardening)

- **`FindingRecorder` (the two known items from the group-decision entry below, now fixed):** (a) a `false_positive`/`ignored` decision covers the file hash **and** the severity and confidence it was made at: the same hash reported with a higher severity or confidence (a new rule, an integrity hit, a rating where there was none) reopens the finding ("Reopened: reported with a higher severity or confidence than decided."); while the decision stands, a lower report does not lower the stored severity/confidence (so lower-then-back is not an escalation). (b) A re-report without `evidence.sha256` keeps the last known hash (the rest of the evidence follows the report), so a later changed file still reopens. The changed-hash reopen is unchanged. Group decision (#589) stays compatible: `groupDigest()` still reads the stored hash (now never dropped by a hash-less report), and a group-decided finding reported above low/low reopens and is no longer group-eligible (single decision). Docs: [SECURITY_FINDINGS.md](SECURITY_FINDINGS.md#state-machine).
- **Wordfence attribution (`VulnerabilityAttribution`, customer panel, Operator evidence):** encoded dot segments in a link path are refused (`%2e`/`%2E`, half-encoded `.%2e`, double-encoded `%252e`, encoded `/` or `\` around dots; more than two encoding layers refused); at most 5 record links per component line on the customer panel (`RECORD_LINKS_PER_ITEM`), the rest is the text "+N more Wordfence records" / "+N további Wordfence-adatlap"; the Defiant/MITRE license links and Operator evidence links now carry the screen-reader "opens in a new tab" hint (customer: `en`/`hu`, in the viewer's language inside the English notice; Operator: English). Test for the escaped text fallback of a non-whitelisted license URL.
- **Tests:** `FindingLifecycleTest` (+2), `FindingGroupDecisionTest` (+1), `VulnerabilityAttributionDisplayTest` (+4 tests, +9 link cases). No migration, no config change, no production change.

## Update — 2026-12-09 (Production: releases and env changes after 17:00 CET)

Follows the entry "helper 2.1.41 enabled, shared vendor swapped, `c2c8e05e` LIVE, owner phase 2 opened" below (helper 2.1.41, shared vendor 87 → 97 packages, `c2c8e05e` LIVE 16:47, all owner surfaces/mutations and the VAPID key pair in the env at 16:58). All steps with Owner GO; every release through helper 2.1.41 with V3 review records on ledger #174.

- **`f4b1f6a2` LIVE 18:34 CET** (#587, `monitoring:run` bounded-evidence fix). No migrations. `monitoring:run` runs again.
- **#588 installed on the host 18:46 CET** (workers unit `WantedBy=supervisor.service`, `boot` requires both workers `RUNNING`). Acceptance: fence open + `systemctl restart supervisor` → both workers `RUNNING`; fence closed → both stay `STOPPED`, `open` starts them. The old staging Supervisor programs `wpcaregrid-default`/`wpcaregrid-backups` (the `FATAL` ones) were removed from Supervisor (config moved out of `conf.d`, `reread` + `remove`); staging itself untouched.
- **`c912f9e1` LIVE 21:30 CET** (#589, `security_triage` group decision). No migrations.
- **Env 21:42 CET:** `security_triage` added to `PRODUCTION_OPERATOR_SURFACES` (pilot website list unchanged); in the same change the old `SECURITY_VULNERABILITY_FEED_KEY` line was removed from the env (the feed key comes from the Owner Admin integration credential `wordfence_feed`; the removed value differed from it, so the Owner may revoke it at Wordfence if it was a real key).
- **Wordfence feed:** one controlled manual `security:vulnerabilities:sync` 19:54 CET under the scheduler's sandbox: HTTP 304 (unchanged since the 2026-12-06 generation), `platform.security-feed` healthy, the `feed_stale` incident resolved.
- **`8c4d20d9` LIVE 22:34 CET** (#590, Wordfence attribution display). No migrations. Read-only check of the stored index: every record link is on `www.wordfence.com/threat-intel/vulnerabilities/`, the Defiant license URL passes the link rules, the Scanner Feed carries no MITRE data. The pilot has no vulnerability findings, so the customer attribution block has not been seen on production yet.
- **Env 22:53 CET:** `SECURITY_VULNERABILITY_SCHEDULE_ENABLED=true`. Daily sync at 04:10 UTC; **first scheduled run 2026-12-10 05:10 CET, not yet observed** (check its result and the feed state).
- **Recurring release gotcha:** with 2.1.41 the first `deploy` of f4b1f6a2, c912f9e1 and 8c4d20d9 each stopped with HOLD `file_mode_invalid` before any change (no journal, no 503); the identical retry passed.
- **Still unchanged:** `SECURITY_REMEDIATION_ENABLED=false`, operator full admin off, live restore off; single finding decisions are never opened on production.
- **Next milestone: remote update enablement for production ([GitHub issue #592](https://github.com/zsoltacsai/wpcaregrid/issues/592)), not started.** Scope:
  - a production Operator update surface, closed by default, at first for the pilot website only;
  - functional verification after updates (WooCommerce: Product → Cart → Checkout → Payment → Order → Email); a functional check is never claimed when only a health check ran;
  - a plan for a failed update / rollback (restore is off; it needs a rehearsal first);
  - a time-limit guard for the update handler;
  - pinning `target_version`;
  - showing an expired license;
  - per-package limits on what may run automatically and what needs an operator.

  `SECURITY_REMEDIATION_ENABLED`, live restore and operator full admin stay `false`.

## Update — 2026-12-09 (Wordfence attribution display: runbook step 8 met)

- **Problem:** after the first production Wordfence sync, runbook step 8 ([WORDFENCE_INTELLIGENCE_V3.md](WORDFENCE_INTELLIGENCE_V3.md#attribution-display-runbook-step-8-met)) was not met: the customer security panel showed Wordfence-derived component/version/fixed-version text with no Wordfence link and no Defiant/MITRE notice; Operator evidence showed the record and license URLs only as text.
- **Fix (source, tests, docs; not deployed):** new `App\Security\Vulnerabilities\VulnerabilityAttribution` rebuilds links from validated parts (record: `https://www.wordfence.com/threat-intel/vulnerabilities/…`; Defiant license: `www.wordfence.com`; MITRE license: `www.cve.org`/`cve.mitre.org`; anything else is never a link: a failing record reference is not shown on the customer panel at all, a failing license URL is escaped text there, and Operator evidence shows every failing value as escaped text). Customer panel (`en`/`hu`): per-record "Wordfence record" link on each component line, and once per panel the distinct Defiant/MITRE notice + license text + license link in the source's English. Operator evidence: record and license URLs clickable for Wordfence-sourced vulnerability findings only. `rel="noopener noreferrer"`, new tab. No new feed fields shown to customers (no title, no CVE); the no-source text is unchanged. No migration, no config change, Vite build unchanged.
- **Tests:** `tests/Feature/Security/VulnerabilityAttributionDisplayTest.php` (24: en/hu display, notices once, tampered evidence never a link and escaped, connector-supplied `reference` stays text, tenant isolation, no-source state, 17-case link whitelist).
- **Base merged (no rebase):** base now `c912f9e1` (#589 merge, live in production). `operator/security/website.blade.php` merged without conflict: the #589 `security_triage` group-decision box and the #590 evidence links sit side by side; only `PROJECT_STATUS.md` conflicted (both entries kept). Docs follow-up in this PR: [WORDFENCE_INTELLIGENCE_V3.md](WORDFENCE_INTELLIGENCE_V3.md#attribution-display-runbook-step-8-met) now states exactly where a non-whitelisted URL appears (customer panel: record reference hidden, license URL escaped text; Operator: escaped text). No code change.
- **Next (Owner):** release, then check the pilot site's customer page and Operator evidence once; only then `SECURITY_VULNERABILITY_SCHEDULE_ENABLED=true`. The Owner/legal licensing gate in the runbook is unchanged.

## Update — 2026-12-09 (Operator Console: group decision of low/low file findings, `security_triage`, not enabled)

- **Why:** the pilot website's monitoring reason `security.findings_open` stays on because of 132 open low-severity/low-confidence `suspicious_file` findings (127 × `IMAGE_PHP_TAG_IN_IMAGE_DATA` JPEG noise, 5 × `UPLOADS_HTACCESS`), and no production path existed to decide them (single finding decisions are never opened on production).
- **What (source, tests, docs only; production env not changed):** `FindingDecisions::decideGroup()` marks every open finding of one website with one allowed code as `false_positive` or `ignored` in one step, with a required reason (10–500 characters, plain text) and the count and set digest the operator confirmed. Allowed: `IMAGE_PHP_TAG_IN_IMAGE_DATA`, `UPLOADS_HTACCESS`; per finding `suspicious_file`, `open`, low severity **and** low confidence, only allowed rules in `evidence.rules`, a file SHA-256. Never malware, vulnerability, integrity or medium-or-higher findings (single decisions stay). Same transition rule and posture refresh as single decisions (no second state machine); the browser never names a finding; a stale count or set digest refuses (`GROUP_CHANGED`); repeating is a no-op; a changed file hash reopens the finding through the existing `FindingRecorder` rule. Nothing is queued on the website. Audit: one `security.finding_group_status` row (operator, code, count, reason, digest of decided findings and hashes) plus one timeline entry per linked open incident. The findings list now shows who decided and when.
- **Route / permission:** `POST /operator/websites/{uuid}/security/triage`, `can:operator.security.manage` + service check, `throttle:operator-action`, CSRF. No new permission, nothing granted implicitly.
- **Production gate:** new action surface `security_triage` in `ProductionOperatorConsole` (exact path, POST only, only websites in `PRODUCTION_OPERATOR_WEBSITE_IDS`, controller re-check), **closed by default**. Route census: 40 operator routes. Single finding decisions remain `never`.
- **Tests:** `FindingGroupDecisionTest` (17), `ProductionOperatorSecurityTriageTest` (9), `ProductionOperatorConsoleTest` (census + new surface test), permission matrix row in `SecurityVisibilityAndPermissionsTest`. Locally the Wordfence vulnerability-index tests fail on the index permission setup on this workstation, identically on the base commit; CI is authoritative.
- **Follow-up in the same PR (head after b262970e):** (1) CI `Server tests (PHP 8.5, mysql)` failed in two `FindingGroupDecisionTest` tests: the tests compared the JSON `data` of the audit row and the incident timeline entry with `assertSame`, which is key-order sensitive, and MySQL 8.4 JSON columns return keys normalized (sorted), not in insertion order (SQLite keeps the text). Reproduced locally against MySQL 8.4; the tests now compare the stored object key-order independently (values and types still exact). No production code change was needed for this. The other red test in that run, `WebsiteProbeTest::test_http_probe_keeps_failure_candidate_attention_until_confirmation`, is not touched by this PR (it compares `now()->addMinutes(5)` without frozen time and can fall across a second boundary); it passes on the base runs. (2) Appsec review P3-1 fixed: the confirmation was bound only to the count, so a swapped set with the same count (one finding resolved, a new one reported) or a changed file hash was accepted. The page now sends `FindingDecisions::groupDigest()` (SHA-256 over `uuid:sha256` of the eligible set, id order) as a hidden field; the server recomputes it under the row lock and refuses with `GROUP_CHANGED` unless count and digest both match; the audit `findings_digest` is that same digest. The browser still names no finding and no other status. New tests: same-count set swap → refused, hash change → refused, forged/malformed/missing digest → refused, untouched set → decided, repeat → no-op. P3-3 (a finding linked to an open incident can be part of a group) is documented in SECURITY_FINDINGS.md, not changed.
- **Known, pre-existing, track separately (not changed here, also on the base; fixed later, see "Security P3 follow-ups" above):** `FindingRecorder` (a) a re-report with the **same** hash but a **higher** severity/confidence does not reopen a `false_positive`/`ignored` finding (only a changed hash does), so a decided finding can silently carry a raised severity; (b) a re-report **without** `evidence.sha256` overwrites the stored evidence and drops the stored hash, after which the hash-change reopen rule can no longer fire for that finding.
- **Owner to do (separate step, not part of this PR):** decide on enabling: add `security_triage` to `PRODUCTION_OPERATOR_SURFACES` (pilot website already listed), rebuild the config cache (all operator sessions end; sign in again), grant `security.manage` to the operator who triages. Rollback: remove the name and rebuild the cache. Then review and decide the two groups on the pilot site; high `UPLOADS_EXECUTABLE_FILE` findings (if still open) are not affected and keep their own handling.

## Update — 2026-12-09 (Production workers come back after a Supervisor restart)

- **Cause:** at 06:16–06:17 CET unattended-upgrades + needrestart restarted `supervisor.service` twice. The production workers are `autostart=false` (the helper requires it) and `wpcaregrid-production-workers.service` was only `WantedBy=multi-user.target`, so it ran at boot only; both workers were down ~9.5 hours until started by hand.
- **Fix (source, tests, docs only):** the unit is now also `WantedBy=supervisor.service` (every Supervisor start/restart pulls it in) with `TimeoutStartSec=90`; the fence marker `workers-disabled` still blocks it. `wpcaregrid-production-jobs boot` waits up to 30 s for supervisord, starts both workers and requires both `RUNNING`, otherwise exits 5 (unit `failed`). `close`/`open`, `jobs.lock` and marker semantics unchanged. No helper pin or hash covers these files. Tests: `production-runtime-jobs-test.py` (17, including a behaviour harness for `boot`); 14 mutations each fail it. Runbook: [PRODUCTION_RUNTIME_JOBS.md](PRODUCTION_RUNTIME_JOBS.md#workers).
- **Not installed on the host yet** (Owner GO given): install the two files as root, `systemctl daemon-reload`, `systemctl reenable wpcaregrid-production-workers.service`, record `systemctl cat supervisor.service` / `KillMode`, `TimeoutStopSec` (orphan backups worker risk on a restart during a long job), then the acceptance test (fence open: `systemctl restart supervisor` → both workers `RUNNING`; fence closed: both stay `STOPPED`). The needrestart override (excluding Supervisor) is a separate, optional step and not part of this change. `systemctl reload supervisor`, `supervisorctl reload`/`update` do not pull the unit in: the workers stay stopped until `wpcaregrid-production-jobs open`. Separate known item: default queue `retry_after` 90 < worker `--timeout=120` (not changed).

## Update — 2026-12-09 (Fix: `monitoring:run` "bounded scalar data" failure)

- **Cause:** `RunMonitoring::security()` put the `ScanStatus` enum object (`SecurityScan` casts `status`) into the `platform.security-scan` evidence as `scan_status`; `MonitoringEvidence` correctly refused it. Latent since M10; it fired from the first completed scan on production (pilot console scan, 2026-12-06). Every run aborted there, so `platform.security-scan`, `monitoring.pipeline`, the website probe dispatch and `monitoring.dispatch` have not run since; earlier checks were still recorded; heartbeat pings unaffected.
- **Fix (source + tests + docs, not deployed):** evidence now stores `->value`; the evidence rule is unchanged. Regression test `tests/Feature/Monitoring/MonitoringRunEvidenceTest.php` reproduces the production message without the fix. Details: [MONITORING_EVIDENCE.md](MONITORING_EVIDENCE.md).
- **After release:** website probes resume; expect `website.*` results and possibly incidents/Owner alerts to catch up. If no production worker processes the probes, `monitoring.pipeline` goes critical after two runs (real finding).

## Update — 2026-12-09 (Production: helper 2.1.41 enabled, shared vendor swapped, `c2c8e05e` LIVE, owner phase 2 opened)

- **Helper 2.1.41 on the host (2026-12-09 15:54–15:55 CET, Owner GO):** transfer chain from `c2c8e05e` (#585), root installer `90e25e2c…6299` verified, installed disabled-first, then enabled. Policy hashes: `production-v2.1.41.json` disabled copy `8e815c39…` (kept at `/root/production-v2.1.41.disabled.json`), enabled `a963770a…` (re-measured 16:13 CET: unchanged); 2.1.40 policy `dc28a2e0…` unchanged; Phase B policy `c5aff231…` restored byte-for-byte after the installer. `preflight` **PASS** on the then-live `4b4e9ba8`. 2.1.39/2.1.40 stay installed and enabled.
- **Shared vendor swap (2026-12-09 15:05 UTC = 16:05 CET, runbook [PRODUCTION_VENDOR_REFRESH.md](PRODUCTION_VENDOR_REFRESH.md) 6.2):** 87 → 97 packages (`e64901e3` lock). New tree `94a04109…`, archive `6b89890e…`, `installed.json` `013eed74…` (re-measured 16:13 CET). PHP-FPM down 0.162 s, jobs fence closed ~14 s, 2.1.41 `preflight` PASS on `4b4e9ba8` afterwards. Old vendor kept at `/var/lib/wpcaregrid-deploy/production/vendor-archive/a06437fb…`. Rollback to it (runbook 6.3) is **no longer possible** now that a 97-package release is live; application rollback only through 2.1.41.
- **Correction — `e64901e3` was never releasable:** an earlier version of this entry said the `e64901e3` release was blocked only on missing review evidence (`review_evidence_missing`). That was incomplete: the helper only releases the **current primary head** (`primary_sha_is_not_latest`), and #584/#585 had already merged on top of `e64901e3`. `e64901e3` was never packaged or deployed; its content shipped inside `c2c8e05e`.
- **Review evidence (release ledger #174):** `WPCG_RELEASE_REVIEW_V3` records with `WPCG_RELEASE_REVIEW_ARTIFACT_V3` reports added for PR #583 (appsec `claude-opus-appsec`, integration_qa `claude-opus-qa`; comments 7556262837..7556265664) and PR #585 (appsec `claude-opus-appsec-585`, integration_qa `claude-opus-qa-585`, both PASS; comments 7556546408..7556548976).
- **`c2c8e05e19ff596674bc7f308d66af487033fe73` LIVE 2026-12-09 16:47 CET** via helper 2.1.41 (Owner GO). Receipt `deploy-f34e1a37d291da364dab-b54ee19a1546.json` (sha `30ced8d8c877…`), previous `4b4e9ba8`, package artifact sha `8144f5a53b49…`. DB backup + restore probe OK; migrations `2026_12_09_000000` (billing reconciliation markers) and `2026_12_09_000001` (owner notification tables) ran. All 13 acceptance URLs returned the expected code. The first deploy attempt HOLD `confinement_production_jobs_not_fenced` (a scheduler oneshot was running); it went through with the documented fence-close retry.
- **Owner phase 2 (2026-12-09 16:58 CET, Owner GO):** in the production env, `PRODUCTION_OWNER_SURFACES` = 18 names (`dashboard,customers_read,websites_read,operators_read,pricing_read,coupons_read,offers_read,billing_read,content_read,seo_read,system_read,monitoring_read,platform_updates_read,privacy_read,legal_read,settings_read,integrations_read,notifications_read`) and `PRODUCTION_OWNER_MUTATIONS` = 14 names (`operators_manage,pricing_manage,coupons_manage,offers_manage,billing_manage,billing_markers_manage,content_manage,seo_manage,legal_manage,settings_manage,privacy_manage,integrations_manage,monitoring_manage,notifications_manage`). VAPID key pair generated for owner Web Push: public key `BOrXrnRunBEd0LTwmMQBN0xHtJAIoK8U471FJrZB1jtt3j3EV0mOrMgf2UtkXlFht7aCtWW9q76fNRwBu3u_DU4`, `VAPID_SUBJECT=https://wpcaregrid.com`. The private key has **no offline copy**: if it is lost, a new pair is generated and every device subscribes again. 2.1.41 `preflight` PASS afterwards. Rollback: copy `/root/p2owner.bak/env` and `config.php` back, then `wpcaregrid-production-jobs open`.
- **Deliberately still closed (404):** platform backups, DNS/Cloudflare, backup policies, Stripe-calling actions (e.g. `POST /owner/coupons`), every integration credential id except `wordfence_feed`, and the mail and backups settings sections.
- **Known open (not changed by this release):**
  - Pilot Connector heartbeat depends on WP-Cron (5–26 min gaps); last check-in 16:52 CET; website state `attention` (cause not investigated).
  - `monitoring:run` has failed every 5 minutes since 2026-12-06 (`Monitoring evidence must be bounded scalar data`), also after the release; needs its own fix.
  - Supervisor programs `wpcaregrid-default` and `wpcaregrid-backups` (old non-production programs) are `FATAL: Exited too quickly`.
  - supervisord restarted at 06:16 CET; the production workers have `autostart=false`, so they did not run for ~9.5 hours until started by hand (cause of the restart not investigated).
- **Next:** Stripe webhook `charge.*` events on the endpoint (`stripe:webhook-endpoint`, test mode); iPhone push test; Wordfence API key + one controlled sync; pending Owner decisions.

## Update — 2026-12-09 (Helper 2.1.41: measured 2.1.40 predecessor pinned)

- **Done (source, tests, docs only; nothing installed, no host touched by this change):** the live release, measured read-only as root on the production host, is pinned as one exact `_PRED_2140_*` identity in `_release_helper_identity` and `_receipt_helper_identity` of `scripts/deployment_backend_v2_1_41.py`, mirroring `_PRED_2139_*`: application `4b4e9ba88899c157184d63951cee6d7f70c6f992`, release artifact `d4469f75…1a90`, building helper 2.1.40 `e9e51808…8d5b` (equals `helper_artifact_sha256` in `production-deployment-helper-2.1.40.json`), sealed PASS receipt raw SHA-256 `cd436212…0269` (profile production, reason `release_accepted`, previous `64e1bdd5`, completed 2026-12-08T11:04:50Z), no `installation_mode`. No general fallback: any other 2.1.40-built release stays refused. Version stays 2.1.41.
- **Re-pinned:** backend `0ae332c4…5f51`, helper artifact `de468d12…c8b9`, controller `3d83a0d4…d9e7`, root installer `90e25e2c…6299` (manifest, installer, controller, install doc). Entrypoint, transaction module, environment contract and review policy unchanged; the pin procedure reproduced every previous 2.1.41 pin before the change.
- **Tests:** `production-helper-2-1-41-predecessor-test.py` (13; the former "2.1.40 not pinned" assertion is now "only the measured one is pinned"); new `Predecessor2140` class: exact acceptance, changed app/artifact/helper/version/receipt digest, bootstrap marker, another 2.1.40 release and crosses with the 2.1.39/2.1.38 identities refused. Four pin mutations each fail it. All 2.1.41 suites, `production-vendor-refresh-test.py` green locally.
- **Owner to do:** review this PR; before the install GO re-check that `current` is still `4b4e9ba8` (otherwise measure and re-pin again); then install 2.1.41 disabled-first per [PRODUCTION_HELPER_INSTALL_2_1_41.md](PRODUCTION_HELPER_INSTALL_2_1_41.md). This resolves the "Blocker before install" in the entry below.

## Update — 2026-12-09 (Production helper 2.1.41 + shared-vendor refresh tooling)

- **Problem:** `e64901e3` (#581, Web Push) has a 97-package `composer.lock`; the live shared vendor has 87. Helper 2.1.40 requires strict lock equality for the release being installed **and** for the live/previous/rollback release, so no ordering of vendor swap and deploy passes it.
- **Helper 2.1.41 (source, tests, docs only; not installed):** one narrow rule. The release being installed keeps exact equality and the full bridge. An already released release (preflight's live release with a PASS receipt, deploy's previous release, failure rollbacks, receipt reconciliation, interrupted-activation base) may sit on a superset vendor: every locked package with the same name, version and reference, extras only non-dev, and its older bridge may lack only top-level names that belong solely to the extras (`composer`, `bin`, `autoload.php` never). `dev=false`, ownership/modes, the App\ classmap ban, bridge bytes and targets are unchanged. Call sites are pinned by an AST census test; six mutations of the rule each fail the suite. Details and pins: [PRODUCTION_HELPER_INSTALL_2_1_41.md](PRODUCTION_HELPER_INSTALL_2_1_41.md).
- **Review fixes (PR #584, independent security review):** P1: every candidate, Phase A included, now gets the exact lock check right before `_atomic_symlink(final, …)` (a marketing-only release of the 87-package lock on the 97-package vendor is refused; an AST test pins the position). P2-1: `released=True` counts only with a durable, identity-checked PASS receipt for that exact release, everywhere (deploy previous, rollbacks, interrupted-activation base, preflight). P2-2: runbook 6.2/6.3 fence the jobs and stop PHP-FPM around the `exch` (a few seconds of 502 instead of mixed old/new Composer autoload halves), with OPcache STOP rules; the fence opens only on a preflight PASS; the staging dir must be empty. P3: the build pins the static PHP binary by SHA-256 and runs it with `-n`, accepts only the live archive `b098ed4b…` as `--old-archive`; behaviour tests for reserved names and the same-SHA re-check. Eleven rule mutations each fail behaviour or census tests. Re-pinned: helper artifact `9ebf7b44…`, installer `2c7e6fad…`. The three ruff F findings in the backend are inherited from 2.1.40 and left unchanged.
- **Blocker before install:** 2.1.41 carries no 2.1.40 predecessor yet; the live release (`4b4e9ba8`, built by 2.1.40) must be measured read-only on the host and pinned as `_PRED_2140_*` (re-pin + review) before the install GO. Until then 2.1.41 `preflight` refuses it (fail-closed).
- **Vendor tooling:** `scripts/build_production_vendor.py` (deterministic off-host build: PHP 8.5 + Composer 2.8.4 pinned by SHA-256, install `--no-dev --no-scripts --no-plugins --prefer-dist --no-autoloader`, then `dump-autoload --optimize`, GNU tar mtime 0) and `scripts/production_vendor_refresh_check.py` (read-only checker with the 2.1.41 rules). Measured locally: the `ed4159dd` lock reproduces the live tree `a06437fb…` **and** the live archive `b098ed4b…` byte for byte; the `e64901e3` lock gives tree `94a04109…`, archive `6b89890e…`, reproducible; 11,717 of 11,725 old files byte-identical, only generated Composer files changed, `ClassLoader.php` identical. Runbook: [PRODUCTION_VENDOR_REFRESH.md](PRODUCTION_VENDOR_REFRESH.md).
- **Tests:** `production-helper-2-1-41-*` (the ten 2.1.40 suites rebased + `vendor-transition`, 24 tests) and `production-vendor-refresh-test.py` (15), added to CI. Nothing run on a host.
- **Owner to do:** review 2.1.41; measure and pin the 2.1.40 predecessor; install disabled-first, enable, `preflight`; then the swap window and the `e64901e3` deploy (runbook section 6). Owner provisioning 1.0.7 stays bound to 2.1.40.

## Update — 2026-12-09 (Owner notifications: PWA surface, PR B)

- **Scope:** mobile Owner PWA on top of PR A (#581): Alerts list, notification settings (six switches, enable push, test push, devices, iOS guide), web app manifest + icons, push-only service worker (no fetch handler, no cache). Blade + Alpine, no React. Details: [OWNER_NOTIFICATIONS.md](OWNER_NOTIFICATIONS.md).
- **Release gate:** new `production_owner` read surface `notifications_read` and write name `notifications_manage`, **closed by default** (nothing opened). The four former NEEDS_DECISION routes and the CLOSED_READS settings entry moved into these names. Unsubscribe changed from `DELETE` to `POST .../remove` (registry has no DELETE/PATCH); settings use POST + `_method=PUT`.
- **Not added:** no acknowledge action (no such route exists), no offline mode, no recipient change. Only the VAPID public key reaches a page.
- **Tests:** `OwnerNotificationsPwaTest`, JS unit tests, Playwright spec with a faked push service; census tests updated. Committed `public/build` rebuilt (Node 22).
- **Owner to do:** name the surfaces/mutations in the server env when ready; set VAPID keys; real-iPhone trial with the Owner (iOS 16.4+, Home Screen install).

## Update — 2026-12-09 (Owner notifications: preferences + Web Push backend, PR A)

- **Scope:** per-Owner notification preferences (e-mail/push × critical/warning/info), Web Push (VAPID) subscriptions and dispatch inside the existing monitoring alert outbox. Details: [OWNER_NOTIFICATIONS.md](OWNER_NOTIFICATIONS.md). Backend only; the PWA surface is PR B and not started.
- **Behaviour:** defaults unchanged (e-mail on, push off until a device is registered). Critical can never end up with no channel (settings reject it; e-mail fallback at dispatch). Recipient set is unchanged: every verified `role=owner` user (this is why one alert reaches two addresses: monitoring does not exclude owner-role logins that have a customer, `PlatformUpdateNotifier` does). Not changed here; separate decision.
- **Dependency:** `minishlink/web-push` ^11 (+ `web-token/*`, `spomky-labs/*`, `php-http/*`); `composer audit` clean. New migration `2026_12_09_000001_create_owner_notification_tables`.
- **Config needed before push works:** `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` in the server env (`php artisan webpush:generate-vapid-keys`). Without them push stays off.
- **Release gate:** the new `/owner/notifications/*` routes belong to no `production_owner` surface and no `ProductionOwnerMutations` entry, so they are closed on production until PR B adds a surface key (closed by default). The 4 write routes are in `ProductionOwnerMutationsTest::NEEDS_DECISION` and `GET owner/notifications/settings` in `CLOSED_READS` of the surface-gate census.

# Owner Admin on production: named read surfaces and write names (2026-12-09)

- Owner decision: in the production Owner Admin every menu item is reachable for reading and writing. Implemented as **names** in the existing `PRODUCTION_OWNER_SURFACES` / `PRODUCTION_OWNER_MUTATIONS` variables; **this release opens nothing** (default surfaces stay `dashboard`, mutations stay empty; a bad list or unknown name still closes every owner mutation). Enabling is a separate `.env` step by the Owner.
- New read surfaces (GET/HEAD, exact paths or anchored id/UUID/ULID/key patterns): `pricing_read`, `coupons_read`, `offers_read`, `billing_read` (invoice intents + markers), `content_read`, `seo_read`, `system_read`, `monitoring_read`, `platform_updates_read`, `privacy_read`, `legal_read`, `settings_read`, `integrations_read`. New write names (POST, PUT only as the browser `_method=PUT` form): `pricing_manage`, `coupons_manage`, `offers_manage`, `billing_manage`, `billing_markers_manage`, `content_manage`, `seo_manage`, `legal_manage`, `settings_manage`, `privacy_manage`, `integrations_manage` (credential entry, **`wordfence_feed` only**: the gate reads the body `id` against a fixed allowlist), `monitoring_manage`. Route tables: [PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md) and [PRODUCTION_OWNER_ACCESS_NEXT.md](PRODUCTION_OWNER_ACCESS_NEXT.md). Route abilities, throttles, audit, confirmations and services are untouched; no `DELETE`/`PATCH` exists in the registry.
- **Left closed on purpose (needs a separate Owner decision, listed in the console doc):** anything that calls out or is irreversible: pricing publish and all Stripe verify/catalogue actions, coupon create/activate/deactivate/delete (Stripe), offer send (customer e-mail) and cancel (Stripe), invoice-intent reconcile and the synthetic/M11 provider tools, platform-update check (OSV), platform backups (the page itself queries S3 on GET), settings mail test, integration delete and AI health check, erasure-plan approval, all Cloudflare DNS; plus routes outside the menu (customers update, VIES recheck, PROBONO, backup policies, website operations).
- Sidebar: unchanged mechanism (`ProductionOwnerProfile::allowsNavigation` over the same allowlists), so a link shows exactly when its surface is named; platform backups and DNS never link on production.
- Tests: new `ProductionOwnerSurfaceGatesTest` (12: empty-404 by default for every route/method/override, exact diff per name over every owner route x method, everything-open union check, excluded routes stay 404, neighbours/UUID/override/header probes, strict list, identity and DB-identity checks, settings sections vs `OwnerSettings::GROUPS`, sidebar matrix) and `Owner\ProductionOwnerAdminSurfacesTest` (7, real session/MFA/pin behind the gate: pages render with `Http::fake` + `assertNothingSent`, sidebar HTML, integration key never in response, page, DB clear text, audit rows or log, settings write audited, DELETE/health stay closed, foreign owner refused). `ProductionOwnerMutationsTest` census now classifies every owner mutation route as named or needs-a-decision. Pint clean.
- Owner to do: decide which names to list in `PRODUCTION_OWNER_SURFACES` / `PRODUCTION_OWNER_MUTATIONS` and when; decide the left-closed list above (each needs its own review). Review fixes (PR #582): `integrations_manage` is limited to `wordfence_feed` (every other credential id, notably `s3_sse_c`, `stripe_webhook`, Stripe/S3/SES/SMTP/Számlázz/AI/Cloudflare, is a separate decision); `settings_manage` no longer includes the `mail` section. A non-test Stripe key closes the whole pilot (portal, checkout, webhook, Connector). Known limit: an already-offered offer's amount stays editable.

## Update — 2026-12-09 (Monitoring: "scanner not configured" vs "feed stale")

- **Fix:** `platform.security-feed` reported `security.feed_stale` ("Vulnerability feed is stale") even when `SECURITY_VULNERABILITY_SOURCE=none`. New reason `security.feed_not_configured` ("Vulnerability scanner not configured" / HU "Sérülékenységvizsgáló nincs beállítva") is used for the no-source case; a configured but unavailable source keeps `security.feed_stale` (text now "stale or unavailable"). State stays `Attention`, never healthy; same incident key, so no extra alerts and a later configuration changes the reason/resolves normally. Evidence adds `configured`, `source` and (configured sources only) the fixed `unavailableReason()` code, now part of the `VulnerabilitySource` interface. Tests: `tests/Feature/Monitoring/SecurityFeedMonitoringTest.php`. Docs: `docs/SECURITY_ENGINE.md`. No migration. Monitoring recipient resolution untouched (separate PR).

# Operator backup download: enablement preparation (2026-12-09)

- The operator download (#571) stays **off**; this milestone prepares the three prerequisites before anyone switches it on. **Nothing was changed on any server, no flag was turned on, no SSH.** Deciding and doing the production enablement is a separate step.
- (a) Large-object proof: `tests/Feature/Backups/OperatorBackupDownloadLargeObjectTest.php` (4 tests, runs in the normal suite; `OPERATOR_DOWNLOAD_LARGE_MB`, `OPERATOR_DOWNLOAD_REPORT=1`). Synthetic random (encrypted-looking) objects through the real route, controller and service with the shipped 4 MiB block size, into a hashing sink. Measured locally: peak memory **+12.1 MiB** for 16 MiB, 256 MiB and 320 MiB objects (flat), a 320 MiB object passes under `php -d memory_limit=96M`, SHA-256 and byte count intact. A client disconnect midway, a storage failure midway and the parallel slots are proven to write exactly one end audit row and release the per-operator lock and the global slot. **No application bug found, no application code changed.**
- Local CPU/throughput numbers (about 16 MiB/s, 60 s CPU per GiB) come from a development PHP build that hashes SHA-256 at about 40 MB/s: they are **not** a production estimate. The runbook gives the one-line measurement to run on the production binary.
- (b) Pool sizing: the parallel ceiling is the lock cap (`BACKUP_OPERATOR_DOWNLOAD_MAX_CONCURRENT`, default 2; one per operator), not the throttle (2/min, 10/h per operator, 20/h per website, which limits starts). Annotated nginx location (second regex location before the `/operator` one, repeating the source allowlist, unbuffered, timeouts, front-controller handling) and a dedicated-pool template (`pm.max_children = 4`, `request_terminate_timeout = 7200` = lock TTL, `max_execution_time = 0`) are in the runbook. **A second FPM socket is a confinement change** (AppArmor profiles `wpcaregrid-php-fpm-production` and `wpcaregrid-nginx` name the single socket path, and `scripts/deployment_environment_contract.py` fixes it): it needs its own confinement version, so the templates are not installed artifacts and option 1 (shared pool, the 60 s CPU limit applies) is the only option until that package exists.
- (c) Runbook: [OPERATOR_BACKUP_DOWNLOAD_ENABLEMENT.md](OPERATOR_BACKUP_DOWNLOAD_ENABLEMENT.md): the four switches (`BACKUP_OPERATOR_DOWNLOADS_ENABLED`, `backup_download` in `PRODUCTION_OPERATOR_SURFACES` + `PRODUCTION_OPERATOR_WEBSITE_IDS`, permission `backups.download` with the confirmation box, operator e-mail pin), ordered steps, verification, the audit rows to expect, rollback (config changes stop new downloads in seconds; only revoking `backups.download` or disabling the operator ends a running one, at its next block), checklist. States that this is an internal staff tool, invisible to customers, with no customer promise built on it. `PRODUCTION_ENV_TEMPLATE.md` lists the new safety switch; `BACKUP_ENGINE.md` links the runbook.
- Not covered (stated in the runbook): a real PHP-FPM + nginx pair, a real S3/SFTP provider with SSE-C and a worker killed by `request_terminate_timeout`. Staging rehearsal with a multi-hundred-MB real object is step 0.
- Owner to do: decide option 1 or 2 after measuring SHA-256 MB/s on the production binary; if option 2, commission the confinement package; run the staging rehearsal; then (separately) decide who gets `backups.download` and when `backup_download` is named.

# Stripe webhook endpoint sync command (2026-12-09)

- **What:** `php artisan stripe:webhook-endpoint` compares the Stripe webhook endpoint's `enabled_events` with the single list in code (`App\Checkout\StripeWebhookEvents`: the twelve subscribed events plus optional `invoice.finalized`; the handler's retry policy reads the same list, and a test checks it against the handler's dispatch). Read-only by default; `--apply` sets the events on the one endpoint matching `APP_URL` + `/stripe/webhook` (or `--url`). No match or several matches: stops, nothing is created or guessed. Never creates/deletes an endpoint, never touches or prints the signing secret or any key.
- **Safety:** key mode must equal `STRIPE_MODE` and the endpoint's `livemode`; live needs `STRIPE_ALLOW_LIVE_MODE=true` and `--confirm-live` (also for read), is refused on staging and non-HTTPS URLs, and a live apply always asks interactively (`--force` is test-mode only). Needs a Stripe key with Webhook Endpoints read (check) / write (`--apply`). The live apply is an Owner decision; not run anywhere.
- **Tests:** `tests/Feature/StripeWebhookEndpointCommandTest.php` with an in-memory gateway, plus `tests/Unit/StripeApiWebhookEndpointGatewayTest.php` for the real gateway against a scripted HTTP client (paging, update body only `enabled_events`, fixed error codes). No real Stripe call. Optional `STRIPE_WEBHOOK_ADMIN_KEY` (restricted `rk_…`) is used before the application's secret when set. Docs: STRIPE_TEST_MODE.md, STRIPE_LIVE_SWITCH.md. No migration, no config.

# Refund and dispute reconciliation markers (2026-12-09)

- Refunds and disputes were invisible to the application. `charge.refunded`, `charge.dispute.created` and `charge.dispute.closed` (the webhook endpoint now needs **twelve** events, was nine) record one `billing_reconciliation_markers` row per refunded charge / per dispute, through the existing signed inbox and `stripe_events` deduplication. Visibility only: no subscription, entitlement, invoice, e-mail or job is touched. Design, ordering rules and limits: [BILLING_RECONCILIATION_MARKERS.md](BILLING_RECONCILIATION_MARKERS.md).
- Code: `App\Billing\ReconciliationMarkers` (record + owner transition), `BillingReconciliationMarker`, `Owner\BillingMarkerController`, routes `owner.billing.markers.*` (ability `owner.billing.invoices.view`), dashboard metric, customer-page section, link from Invoice intents; audit events `billing_marker.recorded|updated|acknowledged|resolved`. Migration `2026_12_09_000000_create_billing_reconciliation_markers_table` (additive, `down` drops the table; run and rolled back once on SQLite).
- Links to customer/subscription/invoice only when the payment intent resolves to exactly one stored invoice and the Stripe customer agrees; otherwise unlinked, never guessed. Refund amounts are monotonic (larger wins), a closed dispute is not reopened by a late `created`, unknown dispute statuses are logged and stored as `unknown`.
- Production gate unchanged: marker list and actions stay closed on `production_owner` (the mutation registry still has only `operators_manage`); the dashboard count and the customer-page section are reads on open pages. The monitoring engine is website-based, so it was not extended.
- Tests: `BillingReconciliationMarkersTest` (19; replay, out-of-order, partial/full, dispute won/lost, closed-before-created, unknown status, unresolvable and conflicting identifiers, signature/livemode, owner acknowledge/resolve + audit, tenant isolation, customer cannot see, production gate closed); `ProductionOwnerMutationsTest` route census 89 -> 91. Docs: webhook event count nine -> twelve in STRIPE_TEST_MODE, STRIPE_LIVE_SWITCH, LAUNCH_OWNER_PREP, DEPLOYMENT, RELEASE_CHECKLIST, PRODUCTION_READINESS_REVIEW, CLAUDE.md section 13.
- Full local phpunit: 2611 tests, the only failures are `Security\WordfenceV3IntegrationTest`, `Security\VulnerabilityAndPostureTest`, `Security\SecurityVisibilityAndPermissionsTest` (vulnerability index permissions) and `Backups\ExhaustedBackupMailTest`; the Wordfence one fails identically on the base commit in this environment, none touch this change. CI on Linux is authoritative.
- Owner to do: add `charge.refunded`, `charge.dispute.created`, `charge.dispute.closed` to the Stripe webhook endpoint (test, staging and the live endpoint at the Stripe live switch); decide the process for acting on a marker and whether the list should be opened in production.

# Heartbeat pings for silent stops (2026-12-09)

- New outbound push monitoring: `php artisan monitoring:heartbeat {scheduler|queue|platform_backup|customer_backup}` does one HTTPS GET to a configured URL **only while the matching condition holds**, so a missing ping raises the external alert (Better Stack Heartbeats or any plain-GET monitor). Conditions reuse existing health (`SystemStatus` scheduler and queue checks, `monitoring:run` worker pulses, newest verified platform backup, `BackupSchedulerGate` + `backup-scheduler:last-run` + overdue websites by cadence); `customer_backup` is `not_applicable` (no ping) while the scheduler gate is closed. Code: `App\Monitoring\Heartbeat\*`, `SendHeartbeat`, four tasks in `routes/console.php` registered only when their URL is set, classified `external` in `StagingSchedulePolicy`.
- **Everything is off by default** (`HEARTBEAT_URL_SCHEDULER|QUEUE|PLATFORM_BACKUP|CUSTOMER_BACKUP`, `HEARTBEAT_TIMEOUT_SECONDS`, all empty/commented in `.env.example`). The URL is a secret: https only, no redirects, no proxy, 5 s timeout, never logged or printed (name and result code only); a failed ping never breaks the scheduler. No migration.
- **One named freshness value** `platform_backup.max_verified_age_hours` (`PLATFORM_DB_BACKUP_MAX_AGE_HOURS`) replaces three hard-coded 24 h checks (`recoveryHealth()`, `platform.backup` monitor, Owner platform-backups page) and drives the heartbeat. **Default moves 24 h → 26 h** (the documented warn threshold); set 192 for a weekly cadence under the 7-day RPO. `SystemStatus::scheduler()` and `queue()` became public (no behaviour change).
- Docs: [MONITORING_HEARTBEATS.md](MONITORING_HEARTBEATS.md) (meaning of each ping, Better Stack steps, absent-ping triage). Tests: `MonitoringHeartbeatTest` (29, `Http::fake`); `StagingSchedulerPolicyTest` classification updated (23 task names).
- **Review follow-up (PR #576, 2026-12-09):** `customer_backup` now treats every `BackupPolicy` refusal except PROBONO and inactive service (for example lost `backup.storage`), an unknown entitlement/cadence, and a gate website list that matches no website in scope as unhealthy (no ping). The queue heartbeat and the in-app `platform.worker` monitor judge a worker by the time it last **executed** a pulse (`RecordWorkerPulse::lastPulseAt`, row `source_at`); before, `RunMonitoring` read `observed_at`, which its own write renewed, so the pulse never went stale (small change in `RunMonitoring::workers()`, `RecordWorkerPulse`). Owner page notice shows the configured hours (EN/HU). Mutation gaps closed with tests.
- **Owner to do:** create the heartbeats at the monitor (period 1 min / 5 min, grace 5 / 15 min), put the URLs into the production `.env`, rebuild the config cache; create `customer_backup` only while `BACKUP_SCHEDULER_ENABLED` is on; decide `PLATFORM_DB_BACKUP_MAX_AGE_HOURS` for the real cadence. Nothing has been pinged from production or any real monitor yet (Http::fake only).

# Operator-assisted restore rehearsal (2026-12-08)

- Owner decision 2026-12-08: launch has **no customer-facing restore promise**; staff restore by hand from the operator support download. This milestone rehearses that manual path end to end on a **local fixture only** (loopback, throw-away MariaDB and SQLite, local backup storage; no production, staging, pilot, customer, Owner key). `BACKUP_RESTORE_ENABLED` and `SECURITY_REMEDIATION_ENABLED` stayed `false` throughout; no `RESTORE` job existed; `BACKUP_OPERATOR_DOWNLOADS_ENABLED=true` and the `backups.download` grant exist in the fixture only.
- New: [OPERATOR_ASSISTED_RESTORE.md](OPERATOR_ASSISTED_RESTORE.md) (internal English staff runbook: pre-conditions, verified steps R1-R13, post-restore checks with health check vs functional verification kept apart, what the customer is told, findings, measured numbers labelled as a small local fixture, limits) and evidence in `docs/evidence/operator-assisted-restore/` (paths redacted; no secrets). Harness extended, not replaced: `REHEARSAL_PROFILE=operator-restore` for `setup.sh`, `run-operator-restore.sh`, `all-operator-restore.sh`, `fingerprint.sh`, new helper modes in `wp.php`/`server.php`, `WP_WRAPPER` in `lib.sh`. No application code, config default, migration or Laravel test changed (Pint run on the touched harness PHP).
- Result of the final run from scratch: **76 checks, 0 failed**. 897 files / 43.8 MB / 12 tables, 487 rows; verified FULL backup through the console in 67 s (40.6 MB archive); Owner UI grant of `backups.download` (refused without the confirmation box); downloads checksum-verified, audit rows written, no credential/URL/path/checksum in them; manual restore onto a blank WordPress: file list hash, file count and database content checksum equal the backed-up state, home/REST/login 200, real sign-in, about 33 s for the manual steps including checks. These are small-fixture numbers, not a promise for real sites.
- Independent review fixes (PR #575): the runbook now switches `umask 077` (raw downloads only) back to `022` before R4, so the unpacked copy is `0644`/`0755` (the first draft's `umask 077` + `--no-same-permissions` + `cp -a` would have produced `0600`/`0700`); the harness runs with exactly that umask and asserts the modes; the `chown -R <web user>:` step is unconditional (as `root` the files stay root-owned); R1 requires the manifest's `website_uuid`/`backup_uuid` to equal the ticket and the downloaded manifest's own SHA-256 to equal the server's verified value; plus link-entry check, leftover-table check, table prefix from the manifest, password via environment.
- Findings (details in the runbook): console manual backup has a 60-minute cooldown (use `backup:admin run` for the safety backup); download limit 2/min per operator; the dump drops and recreates every site table and holds **no Connector options**, so a manual import leaves the Connector **unpaired** (re-pair needed, verified on the blank site and in place); copying never deletes (leftover files stay); dump statements up to 250 KB (`max_allowed_packet`); serialized values break under a text replace; archive owner is `0/0` and `root/wp-config.php` is redacted (never copy it); the objects contain password hashes and customer data.
- **Not built and not part of this:** the automated customer restore (host isolation provider, broker/HMR, post-restore health and failed-restore recovery, findings A and B in [RESTORE_HEALTH_RECOVERY_DESIGN.md](RESTORE_HEALTH_RECOVERY_DESIGN.md)). **Not rehearsed:** real host or customer site, S3/SFTP/SSE-C storage and large objects, a changed domain, WooCommerce/functional checks (only HTTP, content, one sign-in and the operator site check ran), mail/cron side effects. `SUPPORT_PROCESS.md` still says restore is not available as a customer feature; it was not changed.
- Open for the Owner: grant `backups.download` only to the staff who do restores; decide who may run `backup:admin` on the app server; run the same runbook once on a staging copy of a real site before relying on it.

# Launch preparation for the Owner (2026-12-08)

- `docs/LAUNCH_OWNER_PREP.md`: live Stripe account worksheet (what must be true, what Claude needs by card, order of technical steps, decisions that shape live money) and a legal fact sheet for counsel (product facts the terms must match, processing map for the privacy notice/DPA, questions for counsel and the accountant). No legal text was drafted; no value, key or setting changed.

# DR drill follow-ups (2026-12-08)

- Platform backup manifests now record the release SHA (explicit `APP_RELEASE_SHA`, else the 40-hex release directory name the deployment helper installs under); new `ReleaseIdentity` + unit test, no migration. Takes effect with the next release.
- `docs/PRODUCTION_ENV_TEMPLATE.md` lists the release-profile settings (names only, no values) and `PLATFORM_DISASTER_RECOVERY.md` notes the MySQL APT key fix for the full-VPS-loss runbook.

# Operator support download of backups (2026-12-08)

- Owner decision: launch has **no customer-facing restore promise**; staff give technical help on a restore instead. New explicit operator permission `backups.download` (never in `Permission::standard()`, not in `OperatorAccounts::SENSITIVE`) lets an operator download the stored objects (files archive, database dump, manifest) of a **verified** backup from the website page of the Operator Console. Internal only: no customer route, view, text, mail or `website_events` row; the customer download machinery and `BACKUP_CUSTOMER_DOWNLOADS_ENABLED` (off) are untouched.
- Code: `App\Backups\OperatorDownloads\OperatorBackupDownloads` + `Operator\BackupDownloadController`, route `POST /operator/websites/{website}/backups/{backup}/download/{files|database|manifest}` (scoped bindings, `throttle:operator-download`, CSRF). Streams straight into the operator's response (no grant row, no link, no migration), bounded blocks via `BackupStorage::readRange` (S3 SSE-C stays in the storage layer), running SHA-256 with the final block held back until it matches, authorization re-read before every block. No Range support. Every attempt is an owner audit row `operator.backup_download_granted|refused|completed|interrupted` (ids, object kind, fixed code, byte counts; no keys, URLs or credentials).
- Production: new action surface `backup_download` in `ProductionOperatorConsole` (closed unless named in `PRODUCTION_OPERATOR_SURFACES` and the website is in `PRODUCTION_OPERATOR_WEBSITE_IDS`); the production surface list is **unchanged** so nothing opens on the next release by itself. `BACKUP_OPERATOR_DOWNLOADS_ENABLED` defaults to **off**; concurrency cap (1 per operator, 2 in total, cache locks, 429 `DOWNLOAD_BUSY`); the permission needs the Owner confirmation box (`OperatorAccounts::CONFIRM_REQUIRED`, also on production); gate refusals and `PROCESS_ENDED` are audited too (review fixes). Restore and every other safety flag unchanged.
- Tests: `OperatorBackupDownloadTest` (29), `ProductionOperatorBackupDownloadTest` (6), owner confirmation tests, route census updated in `ProductionOperatorConsoleTest`. Details in [BACKUP_ENGINE.md](BACKUP_ENGINE.md#operator-support-download-internal-owner-decision-2026-12-08).
- Open for the Owner: grant `backups.download` to the right operators; name `backup_download` for production when wanted; proxy timeouts for multi-GB downloads; no download page in Owner Admin (operators only).

# APP_KEY custody (2026-12-08)

- `OWNER_KEY_CUSTODY.md` now lists the Laravel `APP_KEY` as key D with an escrow procedure, and `verify-backup-key.php app-key <file>` checks its format and prints a KCV without showing the key. The Owner still has to put the real key into both custody archives and record the KCV (the key does not pass through Claude).

# Platform DB full-VPS-loss drill (2026-12-08)

- First timed drill on a disposable Hetzner VPS: newest platform backup fetched, HMAC/SHA-256 verified, decrypted, imported in 7 s, app boots, recovery quarantine works; about 7 min 45 s T0 to `/up` (lower bound, see docs/PLATFORM_DR_DRILL_2026-12-08.md).
- Findings: production `APP_KEY` is not escrowed (Owner action); MySQL APT repo key expired; backup manifest `release_sha` empty; no template for the production release profile env. Production untouched.

# USD/GBP TEST invoices and reconciliation lookup (2026-12-08)

- USD (A-2026-6) and GBP (A-2026-7) invoices issued in the Számlázz.hu TEST account via bank `MNB`, no rate; PDFs checked (currency, AAM, 0 HUF VAT, MNB rate printed). The read-only reconciliation lookup returned `found` for both and `unresolved` for an unknown reference. Details in docs/SZAMLAZZ_HU_INTEGRATION.md. No code change, gates unchanged.
- Still open here: lookup after a real ambiguous submit, non-AAM codes (deferred to the Kft switch).

# TODO at the AAM → Kft switch (Owner decision 2026-12-08)

The open tax decisions are deliberately **deferred until the business moves to a Kft**; until then invoicing stays AAM and nothing below blocks it. When the switch is planned, decide and build, with the accountant:

- price basis after the switch (VAT extracted from today's prices vs added on top; the latter changes Stripe Prices or needs Stripe Tax: a commercial decision under CLAUDE.md section 5);
- rounding rule (half up, whole forint for HUF is the current assumption);
- tax code per buyer type (HU consumer/company, EU B2B/B2C, third country); today one billing configuration version has one `default_tax_code`;
- subscription periods that span the switch date;
- the switch itself per docs/TAX_RATE_SWITCH.md (end the AAM profile with a correction, add the Kft profile, new billing configuration version, new Számlázz.hu key/prefix, manual TEST check).

# Tax code switch (AAM to a VAT rate) (2026-12-08)

- Seller-profile switch: the registry overlap check now ignores versions a later correction superseded, so an open-ended AAM profile can be ended by a correction and a Kft profile can follow (tested). No migration.

- `TaxLineCalculator` builds the invoice line from the approved Számlázz.hu tax code (AAM etc. = no VAT; a rate = VAT extracted from the final price, whole forint for HUF); the provider validation refuses a tax amount that does not match the code; the approval no longer takes a Stripe-side tax amount. The registry is pinned to the documented Számlázz.hu code list. Version/seller selection by payment date already existed. See [TAX_RATE_SWITCH.md](TAX_RATE_SWITCH.md).
- Open for the Owner/accountant: price basis after the switch (VAT extracted vs added), rounding rule, code per buyer type, subscription periods spanning the switch. No migration, gates closed.

# Foreign-currency invoices via MNB (2026-12-08)

- Validation, the issuance gate and the local dry run accept a non-HUF invoice with bank `MNB` and no explicit rate (Számlázz.hu prints its MNB rate; confirmed on a TEST EUR invoice). The dry run sends bank MNB only under the Owner policy `preserve_source`; the default `block_foreign_without_fx` keeps non-HUF blocked. An explicit zero rate is invalid. Tests: `SzamlazzForeignCurrencyReferenceTest`, `InvoiceIntentTaxApprovalTest`. Gates unchanged and closed; no migration.
- Still open: USD/GBP TEST invoices, the accountant's non-HU answers (OSS/SME, place of supply), the reconciliation lookup test.

# Launch scope: all currencies; Számlázz.hu state check (2026-12-08)

- Owner decisions: launch in **all currencies** (HUF, EUR, USD, GBP); invoicing by **Számlázz.hu** with the AAM wording; provider stays replaceable (own product "Vendolum" later).
- The Számlázz.hu adapter already exists (`SzamlazzAgentProvider`, dry-run provider, issuance workflow, reconciliation, FX fields, synthetic TEST path), all gates closed. What blocks live invoices is not code: accountant decisions (docs/tax pack: AAM wording, place of supply, OSS/SME), an approved TaxDecision workflow, buyer tax-id XML mapping and a dedicated Számlázz.hu TEST account run.
- Számlázz.hu TEST run done: one synthetic AAM invoice issued in the TEST account (local run, production gates untouched), checked by the Owner (AAM, as requested); see SZAMLAZZ_HU_INTEGRATION.md. Not covered: foreign-currency invoices, reconciliation lookup.
- Non-HU live payments wait for those answers; the first live purchase is Hungarian (STRIPE_LIVE_SWITCH.md).

# Stripe live switch: code and procedure (2026-12-08)

- `ProductionPilot::stripeProblems()` now accepts a complete live Stripe set only with the new strict switch `PRODUCTION_PILOT_STRIPE_LIVE_APPROVED` (default off, inert outside an eligible `production_owner` profile). Mixed or incomplete sets close the pilot (404). Invited-e-mail restriction unchanged. Procedure and rollback: [STRIPE_LIVE_SWITCH.md](STRIPE_LIVE_SWITCH.md).
- Production stays in test mode; no key, no `.env` change, no migration. Reaches production only with the next release, with the switch off.
- Open: Owner GO, Stripe account activation, invoice path, HUF-only confirmation, release-helper check of the live set, refund/dispute process, customer handling on rollback.

# Remediation removed from rollout plan; restore findings A/B designed (2026-12-08)

- Owner decision: security remediation is **removed from the current rollout plan** (not "done"). `SECURITY_REMEDIATION_ENABLED` and `BACKUP_RESTORE_ENABLED` stay false.
- Findings A (post-restore health inside maintenance) and B (failed restore cannot recover) are decided as a design in [RESTORE_HEALTH_RECOVERY_DESIGN.md](RESTORE_HEALTH_RECOVERY_DESIGN.md): HTTP health runs after ingress reopens, recovery is owned by the broker/HMR and reuses the failed restore's authorization. No Connector code changed: the M15 ADR retires the Connector-run restore path, and the host provider does not exist yet.
- Docs only, no migration, no release needed.

# Security remediation rehearsal on a local fixture (2026-12-08)

AppSec P2 fixed: the fixture processes now start from an empty environment (`env -i` + allowlist), the fixture refuses non-local storage/cache/queue/mail/session, `selftest-env.sh` proves it, and the full matrix was re-run (75/75, row 6 still 9/13).

**Production remediation stays disabled.** `SECURITY_REMEDIATION_ENABLED=false` everywhere; it was `true` only in a
throw-away local fixture `.env`, and the exit step turned it back off. No production, staging, pilot, SSH or Owner key
was involved. Report: [REMEDIATION_REHEARSAL.md](REMEDIATION_REHEARSAL.md); harness:
`scripts/security/remediation-rehearsal/`; logs: `docs/evidence/remediation-rehearsal/`.

- **Passed on the fixture (health check only, no functional check):** quarantine + undo (hash equal), core file
  repair, plugin file repair, plugin deactivation (switch on only in the fixture), every refused case (not confirmed,
  missing `security.remediate`, unauthenticated, wrong tenant, switch off, double request, replay, `FILE_CHANGED`,
  stale backup, `BACKUP_REQUIRED_FAILED`, rate limit), quarantine outside the web root, 0 medium/high findings on a
  clean WordPress + 9 plugins, exit with `system:check`. Matrix 75/75, row 8 3/3, row 9 4/4.
- **Failed: restore of the pre-remediation backup (R3).** The Connector runs its post-restore health check while
  its own maintenance is active (home/REST 503 → `RESTORED_CHECKS_FAILED`), and a failed live restore cannot
  recover automatically: the recovery is refused after 300 s, or is queued but the Connector cannot poll while in
  maintenance. Fail-closed; `BACKUP_RESTORE_ENABLED=false` in production. Findings A and B need a design decision.
- **Fixed:** `RemediationService::refusal()` reported a stale compatibility check before a missing permission or a
  switch that is off (`8ebe681c`, with a test).
- **Owner decisions remaining:** production enablement (separate GO), the restore health-check/recovery design
  (A/B) before R3 can pass, R1 (consented staging target on real hosting), R4 on real sites, R5 vulnerability feed,
  R6 operator procedure, R8 customer terms.

# Mail theme moved out of a "vendor" path (2026-12-08)

The release helper refuses archive paths with a `vendor` element (`archive_forbidden_path`), and #557 had put the
mail theme under `resources/views/vendor/mail`, so `main` could not be released. The theme now lives in
`resources/views/markdown-mail` (`config('mail.markdown.paths')`); a unit test (`ReleaseArchivePathsTest`) fails if any
tracked application path uses `.git`, `node_modules`, `storage` or `vendor`. No behaviour change.

# Customer backups: new bucket, key custody, scheduler on for the pilot (2026-12-08)

Production operations and a docs note; no application change, no migration.

- **Key custody executed (Owner):** the Connector update key, the platform key `k1` and a **new SSE-C key** are
  escrowed in two independently encrypted archives (own passphrases, two sticks). The recovery test from the stick
  passed for all three (exit 0, KCVs match). Non-secret register values: SSE-C KCV `322007a61915`, `k1` KCV
  `191c197d63db`, Connector fingerprint `4eed4592…37bd2`.
- **New customer-backup bucket:** `wpcaregrid-customer-backups-01` (Hetzner nbg1, private, own access key pair),
  `BACKUP_S3_ENCRYPTION_MODE=sse-c` with the escrowed key, `BACKUP_S3_PATH_STYLE=false`. The earlier pilot backups
  (bucket `wpcaregrid-customer-backups`, fsn1, a key that was **never escrowed**) stay where they are; the old
  `.env` copy with that key is root-only under `/root/bkcust.bak/` on the host. Nothing reads the old bucket any more.
- **Real E2E against Hetzner, through `App\Backups\Storage\S3Storage`:** single PUT (64 KiB) and multipart
  (12 MiB, 5 MiB parts): put, verify (checksum / readback), range read, streamed hash, delete, wrong SSE-C key refused,
  no incomplete uploads left. 13/13 checks passed. This closes the SSE-C caveat in BACKUP_ENGINE.md for Hetzner.
- **Pilot site:** a manual backup of the pilot website is `verified` in the new bucket (72.7 MB: database, files,
  manifest); `backup:admin verify` re-read all three objects with SSE-C and the SHA-256 values match (2 s).
- **Backup scheduler ON for the pilot website only:** `BACKUP_SCHEDULER_ENABLED=true`,
  `BACKUP_SCHEDULER_WEBSITE_IDS=<pilot UUID>`. Gate, cadence and rollback: [BACKUP_SCHEDULER.md](BACKUP_SCHEDULER.md).
  `BACKUP_RESTORE_ENABLED`, `SECURITY_REMEDIATION_ENABLED` and `ADMIN_ACCESS_OPERATOR_FULL_ADMIN` stay false.
- **Merged today:** #555 (key-custody / scheduler exit code P3s), #556 (production readiness review), #557
  (transactional e-mail: inventory, shared theme, exhausted-backup notice, **off** by default). Production release
  `64e1bdd5` does not contain them yet; none changes behaviour while the switches stay off.
- **Not done / open:** an isolated restore rehearsal of a real pilot backup (database import and file tree on a
  disposable destination, timed against 8 h RTO / 7 d RPO); `backup:admin` runs only under the `runtime` AppArmor
  profile (`wpcaregrid-php-cli-production-runtime`), the `build` profile cannot reach the database; offline copies
  of `APP_KEY` are still the Owner's task; DMARC `p=none`; retention executor off; no failure e-mail until
  `MAIL_BACKUP_EXHAUSTED_NOTICES_ENABLED` is set. Ranked blockers for paying customers:
  [PRODUCTION_READINESS_REVIEW.md](PRODUCTION_READINESS_REVIEW.md).
- **Operations gotchas:** re-open SSH with the one-week ControlMaster command (passphrase via secret card); a
  production `.env` diagnostic must mask `*PASSWORD*` as well as `*KEY*`/`*SECRET*`.

# Incident response and support process (2026-12-08, docs only)

Closes the written part of readiness-review blocker 8. [INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md): severities, Owner as
sole decision-maker, first-15-minutes checklist, one table of existing emergency stops (`wpcaregrid-production-jobs`,
`CONNECTOR_UPDATE_ENABLED`, `BACKUP_SCHEDULER_ENABLED`, pilot gate, `PLATFORM_RECOVERY_MODE`, `operator:user --disable`),
scenarios (site down, failed release, leaked secret/key, compromised customer site, failed backup, Stripe webhook, bad
Connector release, lost key), evidence list, HU/EN customer templates, post-incident review template.
[SUPPORT_PROCESS.md](SUPPORT_PROCESS.md): channels, triage, what support never asks for, tenant-isolation rules. No SLA is
invented: the public FAQ says "We do not promise response or recovery times"; the only plan difference promised is
"Priority support according to plan scope". Not rehearsed. Open Owner decisions (support address and hours, deputy, data-
protection contact, breach procedure with counsel, external monitoring) are marked in both files. No code, migration,
configuration or production access.

# Production readiness review (2026-12-08, docs only)

[PRODUCTION_READINESS_REVIEW.md](PRODUCTION_READINESS_REVIEW.md): repository-only go/no-go checklist (security switches,
tenant isolation, secrets, backup/restore, monitoring, e-mail/DMARC, Stripe test to live, legal/privacy, Connector
signing, deployment/rollback, incident runbook, capacity), each item with status, evidence and next step (Owner or
Claude). **Verdict: controlled pilot GO as it runs; paying customers NO-GO.** Ranked blockers: live Stripe path, live
invoicing, legal texts and GDPR handling, key custody execution, customer backup path (E2E, retention, scheduler),
external monitoring, restore/RTO drill, incident and support process, capacity, Connector rollout scope. It also
lists the remediation rehearsal prerequisites as a plan only: `SECURITY_REMEDIATION_ENABLED` stays `false`.
No production access, no configuration change, no code, no migration.

# P3 cleanup: key custody, helper guards, backup scheduler exit code (2026-12-08)

No production access, no runtime behaviour change beyond these. `OWNER_KEY_CUSTODY.md`: 7.A rotation archives include
`platform-keyring-new.json` via `$withNewRing` (PowerShell) and a matching bash block (`NEW_RING=yes`); the missing-file STOP now
throws (non-zero) instead of printing; `icacls` calls are checked (`Restrict-Custody`, scratch folder); 6.L rotation wording
(files under test are required, `KEY_ID=k1` then `k2`); with `PROVIDER=no` the block prints "N FORMAT checks passed" so it is not
mistaken for a full test. `.gitignore` lists `connector-retired.key` (same unanchored style as the other custody names, which also
catches it in any folder; a root-anchored name would be weaker). `verify-backup-key.php`: `sse-c-raw` removes its output on any failed
write/flush/close, `platform-artifact` refuses relative, `..` and Git-work-tree artifact paths (tests in `key-custody-test.py`).
`backup:schedule` exits 1 when every attempted website errored (partial errors still 0); the row lock stays untested (SQLite no-op,
needs two MySQL connections; documented in `BACKUP_SCHEDULER.md`). Tests: key-custody 15 OK, `ScheduledBackupSchedulerTest` 61 OK, Pint clean.

# Key custody runbook: review follow-ups (2026-12-08)

Docs, `keygen.php` own-checkout check, test and `.gitignore` only; no application change.
PowerShell recovery test is one flow with an explicit cleanup step (6.D); the bash block
(now "Linux", macOS tool notes) has `set -euo pipefail`, scratch validation and a
placeholder guard; `chmod`/`icacls` steps sit where key files are created; rotation names the
new key/keyring files for escrow and lists the exact `ConnectorUpdateKeysTest` change a
rotation release needs; the key-custody test no longer pins the old fingerprint and no
longer writes into the working tree. Second review round: every rotation archive now
contains all current keys (listing checked with `7z l`), 6.L can test rotation archives, symlinked
`OFF` is resolved in the scratch check, dual-pin test instructions cover `ConnectorUpdaterTest`
and `CONNECTOR_UPDATES.md`. Third round: 6.L now requires the files under test and at least three passed checks (a
canary-only archive fails; covered by `key-custody-test.py`), refuses a scratch inside any Git work
tree and file names with `..`; `7z l/t/x` are documented without `-p` (7-Zip 26 treats bare `-p` as an
empty password) plus an empty-passphrase negative check; rotation archives require every expected
file and the runbook describes promoting `connector-new.key`. Not changed (still open, low): `sse-c-raw` cleanup on a
failed write, `platform-artifact` path guard, unanchored custody names in `.gitignore`.

# Owner key custody runbook (2026-12-07)

Docs and offline helper scripts only; no production access, no key material, no
runtime change. [OWNER_KEY_CUSTODY.md](OWNER_KEY_CUSTODY.md) covers the Connector update
key, the platform backup key `k1` and the customer SSE-C key: encrypted offline copies,
second recovery copy, recovery test, rotation, and what a loss means.
`scripts/key-custody/verify-connector-key.php` and `verify-backup-key.php` check keys by
exit code only and refuse relative paths and paths inside a Git work tree (also `keygen.php`); `scripts/tests/key-custody-test.py` runs in CI (Connector release gate step).
**Not yet executed by the Owner:** the "Off-host copies of the backup encryption keys" open
item stays open until the Owner's register shows a passed recovery test. Real Hetzner SSE-C
canary behaviour is untested (see the runbook's 6.C caveat).

# Connector 0.4.12 — local update rehearsal and fixes (2026-12-07)

Branch `claude/connector-update-rehearsal` from primary `930f9423`. The signed automatic
update was rehearsed end to end on an **isolated local fixture** (throw-away keys and
site; nothing on production, the pilot site or with the Owner key). Report:
[CONNECTOR_UPDATE_REHEARSAL.md](CONNECTOR_UPDATE_REHEARSAL.md); harness:
`scripts/connector/update-rehearsal/`; logs under `docs/evidence/connector-update-rehearsal/`.

- **Blocker found and fixed:** the 0.4.11 updater deferred every *background* (cron) update
  as `BUSY` because core enables maintenance mode before the download hook. Fixed in
  Connector **0.4.12** (only core's own fresh cron marker is ignored; regression test
  added). The 0.4.11 code installed on sites cannot be auto-updated: **install 0.4.12 by
  hand once** (admin "Update now" worked in the rehearsal). Deploying a server with
  `latest_version` 0.4.12 makes 0.4.11 sites outdated under the existing compatibility
  policy, so plan the pilot site's manual 0.4.12 install with the deployment.
- Package download now `Cache-Control: no-store, private` (was `public`).
- Matrix on the fixed build: 88 assertions, 0 failures (offer only with kill switch on,
  signed download route, signature/size/hash/archive checks, install through core's
  background updater, `INSTALLED` confirmation and heartbeat, tampered/truncated/extended
  ZIP, wrong key, missing signature, bad size, other host, `http://`, lease/job/backup
  deferral, FTP-style filesystem refusal, opt-out, kill switch off, core rollback).
  Not covered: production TLS/nginx logging, PHP 8.4/MySQL, real FTP, long-running install,
  UI pages. See the report.
- **Automatic updates remain OFF.** Next (Owner): merge, build and sign 0.4.12 offline with
  the real key, install it manually on the pilot site, then decide on
  `CONNECTOR_UPDATE_ENABLED=true` / `CONNECTOR_UPDATE_ROLLOUT=all`.
- No migrations. Tests/CI and head are in the PR.

# Scheduled customer backups, gated (2026-12-07)

- **What:** `backup:schedule` now runs every five minutes behind `BACKUP_SCHEDULER_ENABLED` (**default off**) and `App\Release\BackupSchedulerGate` (production_owner needs the pilot and `BACKUP_SCHEDULER_WEBSITE_IDS`). Per-plan cadence from the backup entitlement/pricing catalogue, one backup per window with bounded retries (`…#2`, `…#3`), no overlap with active backup/update/restore/security jobs, evidence refreshed first (the backup follows from the inventory ingest while the evidence is fresh), `backup.schedule_exhausted` activity row and logs on failure. PROBONO still has no backups. Contract, Owner checklist and off-host storage gaps: [BACKUP_SCHEDULER.md](BACKUP_SCHEDULER.md).
- **Not enabled anywhere.** `BACKUP_RESTORE_ENABLED` and `SECURITY_REMEDIATION_ENABLED` unchanged (false). No migration.
- **Open:** real Hetzner E2E for the customer-backup S3 path, SSE-C key escrow, bucket/credentials, retention executor, restore rehearsal, failure e-mail — see the checklist in BACKUP_SCHEDULER.md.

---

# Production at 930f9423 — Connector 0.4.11 live, pilot verified (2026-12-07)

Production runs `930f9423` (merge of #539 on the primary branch; later PRs below are included).

- **Connector 0.4.11** with the pinned Owner Ed25519 public key (fingerprint
  `4eed45923f829f169e9af867809391af319fc5cfd45a56a45bf5649a86437bd2`). The signed 0.4.11 ZIP, manifest and
  signature are installed in `shared/storage/app/private/connector` on the server and the plugin was installed
  **manually** on the pilot site, which now reports 0.4.11. 0.4.10 pins no key, so this manual install was required.
- **#547:** console menus by reachability, operator compatibility check button, scheduled compatibility refresh
  enabled with a 20 minute interval.
- **#548:** gitleaks allowlist for the public key fingerprint.
- **`CONNECTOR_UPDATE_ENABLED` is still off.** A fixture rehearsal of a signed update (0.4.11 -> later release on a
  non-production site) is required first.
- **Pilot test results:** security scan completed; the `ip-geo-api` findings disappeared after the plugin folder was
  removed from the site; backup reached `verified`.
- **Gotcha, operator allowlist:** re-running the console-open script reset `PRODUCTION_OPERATOR_EMAILS`. Always merge
  new entries into the existing value; never overwrite it, and check it after any run of that script.
- **Pending:** offline copies of the Owner signing key and the backup encryption key; scheduled customer backups (built and
  off by default: docs/BACKUP_SCHEDULER.md; enabling needs the gate and the Owner's decision); transactional email; security remediation rehearsal (`SECURITY_REMEDIATION_ENABLED` stays false);
  idea: helper-assisted release signing/upload automation (the private key must stay offline, so only packaging and
  upload could be automated).

# Connector 0.4.11 — #538/#536 review follow-up (2026-12-06)

Branch `claude/connector-update-p3-fixes` from primary `517dc648` (production runs
`517dc648`, Connector **0.4.10** published and installed). Fixes the non-blocking P3
findings; details in [CONNECTOR_UPDATES.md](CONNECTOR_UPDATES.md#0411-follow-up).
Plugin files changed, so the Connector is **0.4.11** (`release.json` + plugin header);
**pending release**, not built, signed or installed anywhere.

- **Owner public key pinned (2026-12-07):** `update-keys.json` now ships exactly one
  Owner Ed25519 public key, fingerprint (SHA-256 of the raw 32 bytes)
  `4eed45923f829f169e9af867809391af319fc5cfd45a56a45bf5649a86437bd2`. The private key
  stays offline with the Owner; no key file, signature or secret is in the repository.
  `ConnectorUpdateKeysTest` + WordPress `ConnectorUpdaterTest` pin the format and prove
  a package signed by any other key is refused.
- **Automatic updates remain OFF:** the kill switch defaults off and is parsed
  fail-closed, rollout defaults `disabled`, and no 0.4.11 package is signed yet.
- **Owner action next:** on the offline workstation, from a clean checkout of the merged
  release SHA, `php artisan connector:package` then
  `php artisan connector:sign /secure/offline/connector.key` (steps 4-8 in
  CONNECTOR_UPDATES.md). 0.4.11 is the first release carrying the pin and needs **one
  manual bootstrap install** on every site; only later signed releases can update
  automatically.
- **Deployment consequence:** once a server with `latest_version` 0.4.11 is deployed,
  the existing compatibility policy treats 0.4.10 sites as outdated and **blocks
  mutating jobs (backups, updates, restores, remediation)** until 0.4.11 is installed
  manually (policy unchanged on purpose). Plan the pilot site's manual 0.4.11
  install together with the deployment, or the pilot's backups pause.
- Other fixes: heartbeat ignores unknown `connector_update` members; missing
  ext-zip/sodium refuses package verification without a 500; per-item auto-update
  veto respected and `bool|null` accepted; crashed backup-run records stop deferring
  updates after the 900 s lease TTL (malformed state still blocks); only the
  Connector's own upgrade event releases its lease; stale `update-*` download
  directories are reclaimed; deferral reasons corrected; opt-out label translatable;
  update-status component placed below the page heading; wording regression test for
  RESTORE_ISOLATION_UNAVAILABLE; `.env.example`/DEPLOYMENT list the update settings
  and sodium.
- No migrations. Tests and final head are in the PR and completion report.

# Console menus, compatibility check button, scheduled compatibility refresh — 2026-12-07 (source only, default off)

Branch `claude/console-menus-compat-refresh`. Nothing new is reachable on production by deploying it; each part
needs its own configuration change and Owner GO.

- **Console menus** (`production_owner`): the owner and operator sidebars show exactly the sections the release gate
  opens under the current configuration (`ProductionOwnerProfile::allowsNavigation()`, the gate's own allowlists), so
  no link ends in a 404 and reachable owner sections (`customers_read`, `websites_read`, `operators_read`) are no
  longer hidden. Other profiles unchanged. No new owner surface or mutation.
- **Operator surface `compat_check`**: `POST /operator/websites/{uuid}/compatibility-check`, scoped to
  `PRODUCTION_OPERATOR_WEBSITE_IDS` like `security_scan`/`backup_run` (gate + controller), route permission
  `websites.view` (unchanged, no new permission), `throttle:operator-action`, CSRF, one `compatibility.check_requested`
  audit row per queued check. Same service as the customer portal (`RequestCompatibilityCheck`). The website page has
  a **Compatibility evidence** panel (state, age, backup/scan readiness via `OperationRefusalText`, the 5-minute backup
  hint) and hides the backup/scan buttons and the security link while their surface is closed for that website. Not in
  the surface list production runs today, so that list keeps it a 404 until `compat_check` is added.
- **Scheduled refresh** `compatibility:refresh` (every 5 min, `COMPATIBILITY_AUTO_REFRESH_ENABLED`, default off,
  `COMPATIBILITY_AUTO_REFRESH_INTERVAL_MINUTES` 5..120, default 20): `GET_INVENTORY` + `SITE_HEALTH` only, for
  connected, serviced (PROBONO included), non-synthetic sites, at most once per interval with jitter, never while one
  is pending, backoff after refreshes that did not complete, never in platform recovery mode, actor `system`, one audit
  row per queued refresh, `system:check` row **Compatibility refresh**, staging-next class `connector`. It keeps scan
  evidence (30 min) fresh; backups (5 min) still need the console button. Details:
  [CONNECTOR_COMPATIBILITY.md](CONNECTOR_COMPATIBILITY.md), "Scheduled refresh"; runbook step P3 in
  [PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md).
- Host settings for P3 (when decided): add `compat_check` to `PRODUCTION_OPERATOR_SURFACES`; optionally
  `COMPATIBILITY_AUTO_REFRESH_ENABLED=true`. Safety switches unchanged (all three `false`).
- Migrations: none. Tests, head and CI: in the PR.

# Staff MFA setup QR code — 2026-12-07 (source only)

The owner and operator two-factor setup page now shows a scannable QR code of the `otpauth://` provisioning URI
next to the manual key (kept as a fallback). Generated on the server by the self-contained `App\Support\QrCode`
encoder (byte mode, ECC M, inline SVG): no external service, script or image, CSP unchanged, `Cache-Control:
no-store` unchanged, shown only on the pending setup step. No Composer dependency, migration or configuration change;
no shared vendor refresh needed. Details: [STAFF_MFA.md](STAFF_MFA.md), "Setup QR code".

# Production console opening (2026-12-07)

Production, host steps plus this docs-only record. Runbook and curl matrix:
[PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md), "Production opening record and runbook"; helper
host record: [PRODUCTION_HELPER_INSTALL_2_1_40.md](PRODUCTION_HELPER_INSTALL_2_1_40.md).

- **Release:** `8b63f36a` live (PR #543 operator console gate, PR #544 `operators_manage`), unchanged by this step.
- **Helper 2.1.40** installed disabled-first from the `c0bb306c` transfer chain, then enabled; `preflight` PASS with the
  console closed and again open. 2.1.39 stays installed. No `release` through 2.1.40 yet.
- **nginx:** `/operator` allowlist as a regex location in the vhost (Owner's tailnet devices, the host's own public
  address for the hairpin acceptance probe, loopback); every other source 404. Not a `geo` file: the
  `wpcaregrid-nginx` AppArmor profile only allows exact files. Owner devices reach the host via a hosts entry
  (`wpcaregrid.com` → server tailnet address); Tailscale `shields-up` turned off on the VPS. Addresses stay on the host.
- **Operator console open for the pilot site only:** surfaces `websites_read,backups_read,security_read,security_scan,backup_run`;
  `PRODUCTION_OPERATOR_WEBSITE_IDS` = the pilot website only. Owner surfaces include `dashboard,operators_read`; owner
  mutation `operators_manage`. Curl matrix: on the host `/operator` 302 → `/operator/login`, `/operator/login` 200,
  restore/remediation/updates/settings 404; from a public address `/operator` 404.
- **Safety switches unchanged:** `SECURITY_REMEDIATION_ENABLED=false`, `ADMIN_ACCESS_OPERATOR_FULL_ADMIN=false`,
  `BACKUP_RESTORE_ENABLED=false`. Remediation, restore, full admin, updates, admin access and incident changes stay
  closed (404 whatever the configuration).

**Remaining:**

1. First operator invitation from Owner → Operators, activation at `/staff/activate`, MFA enrolment, sign-in.
2. On the pilot site: one `security_scan` and one `backup_run` from the console, checked in the audit and the results.
3. Observation period before any wider scope (more websites, more surfaces) — each its own Owner GO.

**Known limitations (review P3s, accepted for the pilot):**

- The `operator.sign_in_failed` audit limiter is not atomic, and the `stage: mfa` rows are not bounded by it.
- `php artisan system:check` can report the console "open" while the `production_owner` profile gate still answers 404
  for `/operator`; the curl matrix is the proof.
- Invitation tokens travel through the database queue, and `failed_jobs` if delivery fails, for up to 72 hours.
- TOCTOU in the helper acceptance: reading the env pins and sending the probe are not one atomic step.
- The `preflight` receipt shortcut does not exercise the `/operator` row for a release with a valid 2.1.39 receipt.
- Closing and reopening the console with an unchanged configuration does not end sessions younger than 60 minutes;
  real revocation is a `PRODUCTION_OPERATOR_SESSION_EPOCH` bump (everyone) or `operator:user <email> --disable` (one).

Migrations: none. Code changes: none.

# Production owner mutations: `operators_manage` — 2026-12-07 (source only, default off)

PR 3 of the console-opening plan (step O2), on top of PR #543. **Nothing is opened by deploying it.**
`App\Release\ProductionOwnerMutations` is hooked into `ProductionOwnerProfile::allowsRequest()` next to the pilot
and the operator console, so it inherits the identity, MFA, host, header, override and live-database checks. See
[PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md), "Owner mutations".

- Switch: `PRODUCTION_OWNER_MUTATIONS` (default empty = every owner change answers 404 on production). Strict list:
  lowercase names, single commas, no blanks/quotes/repeats; a malformed list or an unknown name closes every owner
  mutation. Only name: `operators_manage` = `POST /owner/operators`, `PUT /owner/operators/{id}/permissions` (only as
  a real POST with the body field `_method=PUT`, i.e. the Blade form; a real PUT, a query-string or header override
  stays 404) and `POST /owner/operators/{id}/{disable,enable,invitation}`. `{id}` is canonical digits. A route-matrix
  test proves that opening it changes exactly these five (method, path) pairs among every application route ×
  method × override, and that the class adds nothing while unset. Pair it with `operators_read` in
  `PRODUCTION_OWNER_SURFACES` (the invite redirects to the operator page).
- `OperatorAccounts` on production: sensitive permissions stay refused (invite, save, resend, enable and now
  `sendInvitation()` itself); on the `production_owner` profile an invitation goes only to an e-mail in
  `PRODUCTION_OPERATOR_EMAILS` (works while the console is still closed; refusal audited as
  `operator.invitation_refused` without the address). A sensitive permission stored before the rule is **not
  honoured** on production (`User::hasOperatorPermission()`, so every gate and service); saving the operator's
  permissions without it removes it.
- AppSec P3 follow-ups (#541/#543): failed operator password steps write at most one `operator.sign_in_failed` row per
  address per 10 minutes and 30 per hour (every failure still logged); `operator.invitation_accepted` row on
  activation; `operator.session_ended` row with a fixed reason (`lifetime_expired`, `configuration_changed`,
  `stamp_missing`, `not_pinned`, `not_active_operator`, `customer_account`, `mfa_proof_invalid`) whenever
  `EnsureOperator` ends a session; the synthetic fixture switches read with `StrictBool`.
- `system:check` has a new row **Owner changes (production)** (fixed codes, never the value).
- Rollback: empty `PRODUCTION_OWNER_MUTATIONS` + configuration cache rebuild. Migrations: none. Tests, head and CI: in
  the PR. Not yet decided/done: Owner GO for O2, helper 2.1.40, nginx tailnet allowlist.

# Production operator console gate — 2026-12-06 (source only, default off)

PR 2 of the console-opening plan, on top of PR #541. **Nothing is opened by deploying it.** `App\Release\ProductionOperatorConsole`
is hooked into `ProductionOwnerProfile::allowsRequest()` next to the pilot, so it inherits the identity, MFA, host, header,
override and live-database checks. It is inert unless `production_owner` is eligible. See
[PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md).

- Switches (default off/empty): `PRODUCTION_OPERATOR_CONSOLE_ENABLED` (strict; write the literal `true`, the only
  value helper 2.1.40 accepts), `PRODUCTION_OPERATOR_SURFACES` (`websites_read`, `backups_read`, `security_read`,
  `security_scan`, `backup_run`; `auth` is always part of an open console; unquoted, no blanks),
  `PRODUCTION_OPERATOR_EMAILS` (identity pin; never committed), `PRODUCTION_OPERATOR_WEBSITE_IDS` and
  `PRODUCTION_OPERATOR_SESSION_EPOCH` (default `0`).
- The console opens only while remediation, operator full admin and restore are exactly off, MFA is required, the
  e-mail list is non-empty and valid, and the surface list is canonical with known names. Any problem closes the whole
  console and shows fixed codes in Owner → System / `system:check` (row "Operator console (production)").
- Method-exact, path-exact allowlist per surface. Restore, remediation, quarantine undo, admin access, updates,
  pairing, disconnect, compatibility check, scan cancel and incident changes stay 404 whatever the configuration. A
  route census test fails on any unclassified new operator route.
- Identity pin in the password step, MFA, `EnsureOperator` and staff activation (refusals share one 300 ms floor).
  Owner behaviour is unchanged.
- Sessions: the gate answers 404 before the session starts, so **closing the console blocks access but signs nobody
  out**. Production operator sessions therefore have a hard 60-minute absolute lifetime and are bound to an HMAC of
  the console configuration plus `PRODUCTION_OPERATOR_SESSION_EPOCH`; any change or an epoch bump invalidates older
  sessions at their next request. Real revocation = epoch bump or `operator:user <email> --disable`.
- `security_scan` and `backup_run` act only on `PRODUCTION_OPERATOR_WEBSITE_IDS` (gate and controller; empty or
  malformed keeps both closed). Verify on production with `php artisan system:check` (Owner → System is a 404 there).
- Helper 2.1.40 contract (PR #542): the names `PRODUCTION_OPERATOR_CONSOLE_ENABLED`, `PRODUCTION_OPERATOR_SURFACES` and
  `websites_read` (opens `~^/operator$~D`) are pinned by a test; anonymous `/operator` answers one 302 to
  `https://wpcaregrid.com/operator/login` when the console is open with `websites_read`.
- Before P1: helper 2.1.40 installed, nginx tailnet-only allowlist for `/operator` plus the host's own public address
  (the helper's acceptance probe hairpins; host step, not code), and an
  operator provisioning path (PR 3 `operators_manage` or a `--link-only` op). **No production path creates an
  operator today.**
- Migrations: none. Tests, head and CI: in the PR.

# Connector update download hardening — 2026-12-06

PR #538 review follow-up, still the single unpublished Connector **0.4.10** with
rules **2026.12.1**; no other branch merged. Package downloads use a fixed,
exclusively created filename in a random 0700 private directory through the WP
streaming HTTP API, ignoring Content-Disposition/response filenames. The final
file is made read-only and its exact signed byte size is checked before hashing;
core unpacks that same path. HTTP size cap plus independent disk-size checks,
bounded ZIP entry/expanded-size/path/link/CRC inspection, and cleanup on errors,
exceptions and shutdown run before installation. ZipArchive is now required for
automatic updates. Offline signatures additionally bind decimal `size_bytes`;
server metadata, signing and verification share that format, and unsigned/oversized
artifacts are not offered. No real private key generated. Existing prepublication
exact-tree consolidation pin is updated only to this reviewed source. See
[CONNECTOR_UPDATES.md](CONNECTOR_UPDATES.md) for precise limits and the new signature
payload. Validation: server package/signing/release/API/staging suites **45 passed /
1341 assertions**; real WordPress scanner/updater suite **22 passed / 429 assertions**;
rebuilt final-ZIP bootstrap/updater suite **14 passed / 100 assertions**. Package
build, exact-tree version gate and positive/negative version-gate regressions, Pint
and diff checks pass. Local PHP 8.6.0 / WordPress 7.1.5 / SQLite; MySQL CI remains
required. No production access, additional merge, force-push or review request.
Final head is recorded in the PR and completion report.

# Console prerequisites: strict safety switches — 2026-12-06 (source only)

PR 1 of the console-opening plan. **No console is opened**: no gate, route allowlist, surface or
`ProductionOwnerProfile` change. Everything here only tightens, fail-closed.

- **Strict switch parsing.** `App\Support\StrictBool` reads `SECURITY_REMEDIATION_ENABLED`,
  `ADMIN_ACCESS_OPERATOR_FULL_ADMIN`, `BACKUP_RESTORE_ENABLED`, `SECURITY_REMEDIATION_ALLOW_DISABLE_PLUGIN` and
  `SYNTHETIC_FIXTURE_RESTORE_ENABLED`. Only `true`, `1`, `on` or `yes` enable a switch. `false`, `0`, `off`, `no`,
  `disabled`, empty, unset or any unknown value keep it off; the old `(bool)` cast read `off`/`no`/`disabled` as on.
  The decision paths compare with `=== true` / `!== true` (synthetic restore included); the system status display
  reads the same values with `StrictBool`.
- **`App\Release\ProductionSafetySwitches`** answers whether remediation, operator full admin and restore are all
  exactly `false` (`allDisabled()`, `problems()`). It is not wired into any gate yet; the later console PRs use it.
- **Staff commands on production.** `operator:user` refuses everything except `--disable` on production, and never
  prints a generated password there. `owner:user` keeps its pinned-owner `--link-only` rule on any production
  identity, not only under the `production_owner` profile. Production is detected by
  `App\Release\ProductionEnvironment`, fail-closed: only `CAREGRID_DEPLOYMENT_ENV` exactly `testing`, `local`,
  `staging` or `staging_next` is non-production (and never under the `production_owner` profile). Unset, empty,
  `production`, aliases such as `prod` or `live`, other case (`Production`) or whitespace all count as production.
  APP_ENV does not decide. **A local or staging `.env` without `CAREGRID_DEPLOYMENT_ENV` is now treated as production
  for these commands**: set it (`.env.example` uses `local`).
- **Sensitive operator permissions on production.** `App\Owner\OperatorAccounts` refuses
  `backups.restore`, `security.remediate` and `admin_access.full` (its `SENSITIVE` list, the plan's list) on any
  production identity, whatever the confirmation box says: invitation, permission change (the complete new set, so an
  operator granted one earlier cannot keep it through a save; removing it works), resending an invitation or
  re-enabling an operator who holds one. The refusal changes nothing and is audited
  (`operator.sensitive_permission_refused`). `operator:user` already refuses grants on production. Non-production
  behaviour (confirmation box) is unchanged.
- **Durable operator sign-in audit.** `admin_audit_events` (no migration; `actor_type` `operator`) now records
  `operator.signed_in`, `operator.signed_out`, `operator.sign_in_failed` (stage `password` without email or user id,
  stage `mfa` for the known operator), `operator.mfa_enrolled` and `operator.mfa_recovery_used`. They replace the
  former `Log::info` lines. Invitation acceptance is not a separate event yet.
- **New env switch `CLOUDFLARE_DNS_ENABLED`, default `false`** (strict). While it is off nothing calls Cloudflare:
  the Owner DNS status page shows a neutral notice, the zone and infrastructure pages and every DNS action answer
  404 to a signed-in Owner (route authentication and CSRF still apply first), `system:check` / Owner → System does not probe, and `CloudflareApiClient` refuses to send. **Production must
  leave it unset or `false`**; it only takes effect after the next config cache rebuild.
- **Quarantine undo honours the remediation switch.** `RestoreQuarantinedFile` / `SECURITY_RESTORE_QUARANTINE` is no
  longer exempt in `RemediationService` or in `JobQueue` (queue and hand-out). The operator page hides the undo
  button while remediation is off.
- **Tests:** `SafetySwitchParsingTest` (every literal per switch), `Release/ProductionSafetySwitchesTest`,
  `Operator/StaffCommandProductionGuardTest` (every deployment literal, aliases included),
  `Owner/OperatorSensitivePermissionsProductionTest`, `Owner/CloudflareDnsSwitchTest` (HTTP fake asserts nothing is
  sent), `Security/RemediationTest::test_undoing_a_quarantine_honours_the_remediation_switch`, operator audit rows in
  `StaffMfaTest`, strict display in `Owner/SystemStatusTest`, strict synthetic restore in
  `SyntheticFixtures/SyntheticFixtureProvisioningTest`. Existing Cloudflare tests now switch the integration on
  explicitly.
- **Merge note:** PR #539 conflicts with this PR in `docs/PROJECT_STATUS.md` only (the restore-unavailable wording
  paragraph that #540 already rewrote); it is resolved at merge time.

**Plan PR breakdown (plan §6, kept outside the repository):** 0 Owner decision record (docs) · **1 this PR**
(safety-switch and provisioning prerequisites, including the `OperatorAccounts` refusal and operator audit rows) · 2 `ProductionOperatorConsole` gate, identity pin,
`ProductionSafetySwitches` precondition, surface registry and route census test · 3 Owner mutation registry
`operators_manage` with the exact PUT override · 4 helper 2.1.40 (operator-aware acceptance) · 5 local
`production_owner` Playwright fixture · 6 operator console docs, nginx snippet and runbook. Every flag defaults to off.

**Owner decisions for the console opening (2026-12-06):**

- The operator console will be reachable only from the Owner's Tailscale addresses (nginx allowlist, 404 for every
  other source). The allowlist is supplied privately at deploy time and is not recorded in the repository. This
  narrows the earlier "no IP restriction" decision (`docs/PRODUCTION_OWNER_ACCESS_NEXT.md`) for `/operator` only.
  Staff must reach `wpcaregrid.com` over the tailnet for the allowlist to match; verify at deploy time.
- First scope: the Owner read pages (customers, websites, operators), then operator management.
- Operators: read pages, security scans and backup runs, on the pilot site only.
- Restore, operator full admin and remediation stay closed.
- Accounts: only the existing pinned owner account for now. One later operator login may be added; its email is
  supplied privately in the environment, not recorded here.
- `wpcaregrid.com` is not behind the Cloudflare proxy (nginx sees the client address directly; no real-IP setup).
- Helper **2.1.40** is required before any console opens: helper 2.1.39's acceptance table expects anonymous
  `GET /operator` to answer 404, so an open console would HOLD the next preflight or release.

# Combined Connector 0.4.10 — 2026-12-06

PR #538 merges primary `bc7c396d` (scanner PR #537) normally. **0.4.10 is
one unpublished release/package containing both the scanner corrections (bundled
rules 2026.12.1, bounded Apache/JPEG inspection and incomplete-filesystem coverage)
and the signed WordPress updater.** Both milestone histories below are preserved.
Previous connectors require one manual bootstrap; automatic offers remain disabled
until the Owner provisions public pins and an offline signature. Existing mutation
and compatibility gates remain. Release validation has an exact-base/exact-source-tree
consolidation record for this combined, unpublished package; later source changes
at the same version are still refused. Packaging must use the final merged source,
never a ZIP from either pre-merge branch.

Combined-source validation: server package/signing/release/API/staging suites
**44 passed / 1335 assertions**, including the MySQL JSON-order heartbeat regression;
real WordPress scanner/updater regressions **15 passed / 364 assertions**, including
the combined plugin self-scan; rebuilt ZIP bootstrap/updater tests **7 passed / 35
assertions**. The ZIP contains Connector 0.4.10, rules 2026.12.1, the signed updater
and both new scanner inspectors. Package build, exact-tree release gate, release-gate
positive/negative regressions, Pint and diff checks pass. Local runtime remains PHP
8.6.0 / WordPress 7.1.5 / SQLite; exact-head MySQL/runtime CI is pending. No production
access, release signing with real keys, deployment or merge into primary occurred.

# Signed Connector updates — 2026-12-06 (source only, 0.4.10)

MySQL audit follow-up: heartbeat compares update-status objects after sorting both
key sets, preserving strict value comparison. MySQL JSON member reordering no
longer creates duplicate `connector.update_reported` events. The regression
explicitly reverses stored members on SQLite too: before the fix it reproduced
three events instead of two; after the fix repeated status produces no event,
changed result does, and an invalid result is rejected without another event.
ConnectorReleaseTest: **9 passed / 55 assertions**; ConnectorApiTest: **11 passed /
97 assertions**. Pint and diff checks pass.
The real MySQL run remains CI's responsibility; no local MySQL pass is claimed.


CI follow-up to PR #538: the deployment rehearsal's historical 77/78 migration
counts are replaced by a baseline checked against every migration file in the
active release. Failure-injection assertions now compare the complete ordered
migration/batch ledger, and the crash boundary expects exactly one added migration.
The staging closed-route inventory explicitly includes both Connector release GET
routes; the existing connector group remains closed by default. Local validation:
StagingActiveProfileTest **18 passed / 1037 assertions**, helper consistency **8
passed**, Python compile and diff checks pass. The DB-transaction suite's 17 tests
require the disposable root container and were skipped locally; Docker socket
access is denied, so the real MySQL deployment rehearsal must run in CI. The base
branch remained `cb495a60`; no merge was necessary and Connector stays **0.4.10**.


- Branch: `t3/connector-auto-updates`, based on `origin/claude/ecstatic-wozniak-oemyuf` at `cb495a60`.
- Standard WordPress release channel, authenticated metadata, pairing-bound five-minute HTTPS signed ZIP capabilities; no remote execution job. Offline Ed25519 signing, public pins, fail-closed automatic offer/installation checks, direct-filesystem/job/backup/restore gates, admin opt-out and EN/HU customer/Operator result reporting.
- One migration: nullable `connectors.update_status` JSON. No production access/configuration performed. Existing outdated connector mutation restrictions remain.
- Defaults: kill switch OFF, rollout disabled, empty public pins. Owner must provision/escrow an offline key, commit its public pin and sign the exact built artifact before enabling updates; previous connectors need one manual bootstrap. See [CONNECTOR_UPDATES.md](CONNECTOR_UPDATES.md).
- Implementation head: `c6d48c32f5127c927df579c12c67c4c9fdc8b7f9`; PR [#538](https://github.com/zsoltacsai/wpcaregrid/pull/538). Local Connector server feature suite: **129 passed / 822 assertions**. WordPress focused admin/heartbeat/updater/manual-bootstrap suite: **28 passed / 180 assertions**; post-fix updater/credential-exposure/heartbeat regression: **19 passed / 268 assertions**; rebuilt final ZIP with bootstrap/updater tests: **7 passed / 35 assertions**. Packaging, release-integrity and Pint pass. Local runtime is PHP 8.6.0 / WordPress 7.1.5 / SQLite, outside the declared PHP CI matrix. The broad initial WordPress run includes a CI-lane contract failure and two subsequently corrected checks (heartbeat schema and init-hook restriction); its final result is recorded in the PR. Exact-head PHP/WP/database CI remains required; no compatibility branch is promoted here. No browser E2E or MySQL restore qualification was claimed.

## Connector inaccessible-directory coverage — 2026-12-06

- PR #537 AppSec follow-up: FileWalker explicitly checks lstat results for root and nested entries and emits resumable failure events for metadata, listing and resolution failures. Listable-but-unsearchable directories no longer silently lose entries. The handler reports FILESYSTEM_INSPECTION_INCOMPLETE (medium / low) using relative paths only and skipped accounting; it continues scanning later accessible files. Cursor replay does not recount processed failure events.
- Inspector metadata and open/read failures also report incomplete coverage and count skipped paths; .htaccess retains its specific code. Added non-root POSIX 0444/0000 regressions, a root-entry subprocess probe, multipart count/finding assertions, deterministic inspector failures and a later-handler continuation assertion. Permission tests fail loudly if the required permission semantics do not apply. Validation: real WordPress 7.1.5 / SQLite scanner 36 passed (593 assertions); final directory/metadata/multipart/memory subset 4 passed (80 assertions), including retained location indicators and the 128-MiB subprocess with its <32-MiB incremental peak bound; server scan/package subset 27 passed (349 assertions). Pint, diff, release validation and release-gate regression checks passed.
- Primary remains cb495a60; no merge needed. Connector/rules stay 0.4.10 / 2026.12.1. No migrations, production access, deployment or merge.

## Connector Apache continuations and unreadable coverage — 2026-12-06

- PR #537 AppSec follow-up: join Apache backslash LF/CRLF continuations before directive parsing, retaining only two pending bytes across chunks and the existing token/scope/8-MiB bounds. Handle continued AddHandler, AddType, SetHandler and file-selector directives; unfinished continuations at EOF explicitly report HTACCESS_INSPECTION_INCOMPLETE.
- Public FileInspector now propagates initial .htaccess open failures and later read failures into the same medium/low incomplete finding. Added deterministic failing-stream tests, a mode-0000 permission test (skipped only if the identity/filesystem can still read it), and a full-scan assertion that a later handler file is reached. Added continuation and CR/LF boundaries at 8 KiB and 512 KiB. Validation: real WordPress 7.1.5 / SQLite scanner 33 passed (538 assertions), including mode-0000 and deterministic open/read failures, continued scanning, and the 128-MiB subprocess with its <32-MiB incremental peak bound; server scan/package subset 27 passed (349 assertions). Pint, diff, release validation and release-gate regression checks passed. Failed hashes are omitted from evidence.
- Primary remains cb495a60; no merge needed. Connector/rules stay 0.4.10 / 2026.12.1. No migrations, production access, deployment or merge.

## Connector .htaccess memory bound — 2026-12-06

- PR #537 AppSec follow-up: replace whole-line token arrays with an 8-KiB stream tokenizer holding one bounded token and at most 128 file-selector scopes. The existing 8-MiB content inspection limit is unchanged. Oversized files increment skipped/too_large coverage and produce HTACCESS_INSPECTION_INCOMPLETE (medium / low); oversized tokens, excessive nesting and read failures also report incomplete coverage. No mutation-gate, severity-confirmation or release-version relaxation.
- Added an isolated 128-MiB subprocess test with generated exactly-8-MiB argument-heavy, comment-padded and huge-token inputs, excess nesting and an over-limit input. It asserts bounded incremental peak memory, in-limit handler detection, explicit coverage findings and oversized accounting. The exact Wordfence and JPEG regressions remain intact. Validation: WordPress 7.1.5 / SQLite scanner 30 passed (443 assertions); final byte-bound/memory/handler subset 4 passed (136 assertions), including the 128-MiB subprocess and less-than-32-MiB incremental peak bound; server scan/package subset 27 passed (349 assertions). Pint, diff, release validation and release-gate regression checks passed. The streaming parser also caps bytes read if a file grows after stat.
- Primary remains cb495a60; no merge needed. No migrations, production access, deployment or merge.

## Connector malware false-positive corrections — 2026-12-06

- Branch `t3/fix-htaccess-php-handler-detection`, based on primary `cb495a60`. Connector 0.4.10, rules 2026.12.1: HTACCESS_PHP_HANDLER requires a PHP handler/type argument, handles quoted extensions and tracks Files/FilesMatch scopes without a padding-distance cutoff. Exact standard Wordfence CGI protection remains excluded.
- AppSec corrections restore full high/medium image opener detection without printable/length/closing-tag restrictions. Only short tags structurally inside JPEG entropy receive a separate low/low IMAGE_PHP_TAG_IN_IMAGE_DATA finding; long PHP tags anywhere and short echo tags outside entropy remain high/medium. No scanner auto-confirms malware. Existing first-64-KiB image coverage remains documented.
- Committed a decodable JPEG entropy-noise fixture, retained raw-byte controls, and added the seven short-echo bypass regressions plus quoted mappings and padded/chunk-boundary scope tests. Server release/rules fixtures use the new versions; constant and server configuration derive from release.json.

Sites must install/update **Connector 0.4.10** to receive bundled rules **2026.12.1**; updating the server alone does not update site rules. Until the site reports 0.4.10 and compatibility evidence is refreshed, the existing compatibility policy **BLOCKs mutating operations** (updates, backups, restores and security remediation) for older Connectors. Monitoring/scanning continues with a warning using that site's old bundled rules. Keep this mutation gate unchanged. After the upgrade and evidence refresh, the operator/owner should run a new security scan and assess existing findings. Use the [manual WordPress ZIP replacement path](CONNECTOR.md#manual-zip-replacement) to update the site without resetting pairing.

- Validation before review corrections: WordPress scanner 25 passed (242 assertions), final regression/self-scan subset 4 passed (89 assertions), focused server subset 124 passed (1,037 assertions), release/Pint/diff gates passed. QA reported all 46 CI checks green on 5c5cffb2. The broader local server security suite encountered feed ACL publication failures because this Arch environment has no required www-data account; CI validates those fixtures. Review corrections validated on WordPress 7.1.5 / SQLite: 29 passed (419 assertions); server scan/package subset: 27 passed (349 assertions). Pillow and PHP GD fully decode the committed JPEG. Pint, diff checks, release validation and release-gate regression script pass. Primary remains cb495a60; no base merge was needed. No migrations, production access, deployment or merge. Browser E2E is not required for these scanner-only changes.

## Cron nudge integration with backup preflight and health refresh — 2026-12-06

- Merged primary `5e16fc06` (#532/#534) normally into `t3/cron-nudge-queued-jobs`; retained both sides of the compatibility-policy and project-status documentation conflicts. Preserved preflight/website-row serialization, health refresh and historical-item stale labels. Restored the account controller's JobType import, which main no longer needed but the stalled-work query still uses.
- The JobQueue wrapper still covers inventory and SITE_HEALTH jobs produced by refreshCompatibility. New integration cases exercise both missing jobs and already-pending inventory, assert no nudge before commit, exactly one pending nudge for the pair, reuse on repeated refresh, and one HTTP attempt within the per-site throttle window.
- EN/HU notice now scopes itself to some uncollected queued work, without implying the site has sent no recent reports. A new customer-page regression renders it alongside pending-check feedback, historical health items and explicit stale labels in both languages. Existing preflight text still requires an explicit retry and never promises a queued backup/update.
- Local PHP 8.6 / SQLite validation: full prior regression set plus all Account tests, ManualBackupPreflightTest, compatibility refresh, health report bounds/staleness and Operator actions: 410 passed, 10 external-service/MySQL concurrency skips (420 total), 3,223 assertions. Focused integration run: 44 passed / 337 assertions. The first expanded run hit an unrelated /tmp stream quota; a disk-backed TMPDIR rerun passed without test/runtime changes for that issue. Pint and diff checks passed. No Connector source/version change relative to main, migration, production access, deployment or PR merge.

## Cron nudge integration with Site Health main — 2026-12-05

- Merged authoritative primary `ba24b1c7` (#528, Connector Site Health items) into `t3/cron-nudge-queued-jobs` with a normal Git merge. The only conflict was overlapping project-status entries; both were retained. Customer page and EN/HU translations preserve the new Site Health explanation and the queued-work stall notice. Connector source/version matches main exactly; no additional Connector edit or version bump was made by this integration.
- Local PHP 8.6 / SQLite: the prior full backup + hardening + 116-test regression set, with the two merged Site Health feature tests added, passed: 291 passed, 10 skipped (301 total), 2,224 assertions. Pint and diff checks passed. The same external-service/MySQL concurrency limitations remain. No production access, deployment or PR merge.

## Server-side Connector cron nudge — 2026-12-05

- Branch `t3/cron-nudge-queued-jobs`, based on authoritative primary `c3d3650e`. Adds a unique after-commit database-queue wake for queued Connector work, per-site 60-second minimum attempt interval, existing public-origin/DNS pinning, HTTPS/443 only, no redirects/proxy/secrets, short timeout and bounded response. Dispatch/HTTP/log failures cannot fail job creation.
- Customer website page adds a tenant-scoped en/hu note after 10 minutes of never-delivered queued work, explaining visitor-triggered WordPress cron as a possible cause and suggesting a verified system cron / `DISABLE_WP_CRON` setup.
- Config: `CONNECTOR_CRON_NUDGE_ENABLED` (true), `CONNECTOR_CRON_NUDGE_MIN_INTERVAL` (60, minimum 60), `CONNECTOR_DELIVERY_NOTICE_MINUTES` (10). Requires the existing database queue consumer and shared atomic cache locks. No migrations, Connector changes/version bump, production access, deployment or merge. PR #528 is untouched.
- Local PHP 8.6 validation: 21 new feature tests / 71 assertions; Connector jobs/account + compatibility 75 tests / 311 assertions; public-origin/monitoring 20 tests / 41 assertions; all passed. Pint and diff checks passed. The wake uses an empty `doing_wp_cron` value: WordPress treats a nonempty timestamp as a pre-existing lock token, which would not wake cron. Live WordPress/worker/browser E2E is not run; nudges do not guarantee delivery. Details: [Connector polling policy](CONNECTOR_COMPATIBILITY.md#low-traffic-sites-and-cron-wake-nudges).

## Cron nudge CI queue-baseline correction — 2026-12-05

- Reproduced all three reported CI failures locally on SQLite: `BackupSecurityTest` foreign-website matrix, `GfsRetentionTest` shadow-only evaluation, and `ProductionHardeningTest` abandoned-transfer handover. Every failure was `Queue::assertNothingPushed()` counting `NudgeWebsiteCron` dispatched during authorized fixture pairing, before the operation under test; no clock, transfer or tenant behavior defect was reproduced.
- The three tests now explicitly assert that setup queued only the expected unique cron wakes, then begin a fresh queue recording before the tested actions. All original tenant/database, no-queue, retention and transfer-handover assertions remain. Runtime behavior is unchanged. The compatibility doc explicitly covers pairing's initial-job wakes.
- Targeted local PHP 8.6 / SQLite run: 3 passed / 44 assertions. Full backup + hardening suites and original 116-test regression set: 289 passed, 10 skipped (299 total), 2,206 assertions; skips cover unavailable local external storage/MySQL concurrency services. Pint and diff checks passed. Docker socket access is denied and `sudo -n docker` requires a password, so a local MySQL run was unavailable; CI MySQL must validate the pushed head. No production access, deployment or merge.

## Explicit historical Site Health stale labels (2026-12-06)

- Addressed QA review of #534 head `594f44b1`: customer and Operator item timestamps
  now share a view component. At or beyond the item's own configured freshness
  window, it adds EN/HU “Older result / may be out of date” text and asks for a
  compatibility check. The original status badge and measured date remain visible
  as historical information, without recalculating health. Missing measurement time
  remains explicitly unknown and is not assigned an invented stale/fresh age.
- `connector.health_freshness_seconds` defaults to 3600, matching the prior monitoring
  policy. RunWebsiteProbe uses the same setting for the WordPress source window;
  the existing future-skew guard remains independent. No second health calculator.
- Rendered regressions cover retained warning/pass/fail/unknown items measured two
  hours ago after a fresh healthy item-less report; fresh retained items without a
  stale label; missing times; and a configured 600-second boundary. Both customer
  and Operator templates are checked in EN/HU. Staff routes remain English by policy;
  Operator HU render tests bypass only locale selection, preserving auth/permissions.
- Primary remains `cb993755`, already merged; no additional merge was needed.
  Related Connector/compatibility/backup/preflight/Operator + all Feature Monitoring
  run: **197 passed, 1 MySQL concurrency skip (198 tests), 1,408 assertions**.
  Strengthened per-item EN/HU rendering rerun: **3 passed / 93 assertions**. Pint,
  whitespace and tracked secret-path checks pass. No migrations, Connector changes,
  reinstall, production access, deployment or new environment variables. Normal server
  config-cache refresh loads the shared default on deployment.

## Site Health MySQL test-fixture correction (2026-12-06)

- CI reported an error in the legacy-future-source test on #534 head `0fc57098`.
  The fixture bypassed ingestion and directly wrote year 2099 to health_checked_at,
  a MySQL TIMESTAMP column. The test now freezes time at 2026-12-06 and writes
  receipt + one day, then refreshes the database row before probing. This remains
  far beyond the five-minute skew while fitting MySQL's TIMESTAMP range.
- Audited all newly added/changed Connector health tests for dates beyond 2038 and
  JSON key-order assumptions. The only remaining 2099 value is intentionally inbound
  heartbeat data: its normalization to receipt time before persistence is the tested
  behavior. Direct persisted dates fit the range; finding comparisons are order-safe.
- Runtime code, schema, Connector and health/incident behavior are unchanged.
  Focused bounds/refresh/Site Health + all Feature Monitoring: **35 passed, 1 MySQL
  concurrency skip (36 tests), 192 assertions**. Pint and whitespace checks pass.
  MySQL itself is unavailable locally, so the new head's MySQL CI result is still
  required. No force-push or production access.

## Site Health report bounds after AppSec review (2026-12-06)

- Addressed review of #534 head `95abd6d5`: HealthIngest now accepts measured times
  only through receipt time + `connector.health_max_future_skew_seconds` (server
  config default 300 seconds). Beyond that bound, the report is accepted with server
  receipt time for aggregate and item timestamps. Older measurements remain old;
  missing item measurement times remain unknown. Small clock skew is accepted.
- RunWebsiteProbe independently ignores health source times beyond the same bound,
  recording unknown/unverified WordPress health with no trusted source timestamp.
  This covers legacy/bypassed ingestion and cannot recover an open incident. Corrected
  reports become stale after the existing one-hour window. No second health calculator.
- Inbound reports remain capped at 50 findings; the explicit persisted maximum is
  100 to retain a valid 50-item history plus a full 50-finding new report without
  losing actionable entries. Oversized legacy merges are capped too, keeping
  fail/warning entries ahead of pass/unknown entries, with stable order within each
  group. No normal valid merge needs trimming; all-alert overflow keeps the first
  100 in receipt/merge order. This does not recalculate aggregate health/severity.
- Receipt-order replacement remains intentional under the website lock: a delayed
  item-bearing report replaces the preceding set, with its actual older timestamp
  displayed and used for staleness. No measurement-order/replay protection is claimed.
- Regressions cover far-future heartbeat normalization and expiry, configured small
  skew/boundary, delayed old data, legacy future timestamps unable to recover an
  incident, the 50/100 bounds and actionable-entry priority in both merge directions.
- Validation: previous Connector/compatibility/backup/preflight/Operator suites plus
  new bounds cases and all Feature Monitoring: **193 passed, 1 MySQL concurrency skip
  (194 tests), 1,316 assertions**. Supplemental monitoring unit/Owner/posture run:
  **35 passed, 12 failed (47 tests), 518 assertions**; all 12 failures hit Wordfence
  index publication. Host check confirms `www-data` is absent, triggering the existing
  WordfenceIndexAccess publisher-identity refusal; no permission guard was weakened.
  Pint, diff whitespace and tracked secret-path checks pass. No migrations, Connector
  changes, reinstall, production access, deployment or new environment variables. The server
  default config requires the normal config-cache refresh on deployment. Real WordPress
  E2E and real MySQL concurrency were not run locally.

## Site Health refresh integration with backup preflight (2026-12-06)

- Merged primary `cb993755` (#532) into `t3/site-health-item-refresh` using a normal
  merge. Both customer and Operator compatibility buttons now use the shared
  RequestCompatibilityCheck entry point; that service delegates to the single
  website-locked inventory + health refresh in JobQueue. Actor truncation stays
  in the service. Automatic backup/update preflight therefore requests the same
  read-only pair and reuses each queued/delivered job independently, including
  health still executing and inventory already pending.
- #532's backup request serialization, active-backup protection, refusal text,
  stale-evidence checks and explicit retry requirement remain intact. No delayed
  backup/update intent is created. Health report preservation and per-item times
  from #534 are unchanged. Both compatibility-policy documentation sections kept.
- Validation: health/compatibility/manual-backup/refusal/Operator regression run
  passed **94 tests / 861 assertions**. Final delivered-preflight deduplication +
  Connector API/jobs/pairing/customer-access run passed **77 tests / 383 assertions**
  (six backup-preflight cases overlap). Pint, diff whitespace and tracked secret-path
  checks pass. No migrations, Connector edits/reinstall, production access, deployment
  or force-push. Browser/real WordPress E2E and real MySQL concurrency were not run.

## Server-side Site Health item refresh (2026-12-06)

- Branch `t3/site-health-item-refresh`, based on `ba24b1c7` from
  `origin/claude/ecstatic-wozniak-oemyuf`. Candidate only; no merge or deployment.
- Customer and Operator compatibility refresh now request GET_INVENTORY plus one
  SITE_HEALTH, including when inventory is already pending. A website row lock
  serializes requests with pairing/polling; queued/delivered jobs are reused.
  Running Connector work remains delivered until a terminal result. Existing
  subscription, Connector capability and recovery-mode rules remain in force;
  neither read-only job needs fresh mutating-operation compatibility evidence.
- Pairing already queues both automatically; no new scheduler or polling load.
- Shared HealthIngest preserves the previous `site_health.*` items when heartbeat,
  inventory-result or other reports omit them. A report containing items replaces
  the complete prior item set. Report status/other findings remain the latest
  report's values; retained items are historical details, not a recalculated status.
- Each item stores its report's `checked_at` in the existing findings JSON and the
  customer/Operator views label its measurement time separately from the aggregate
  report time. Missing report times and pre-change item rows show time unavailable;
  no legacy measurement time is invented. Aggregate health_checked_at now uses the
  supplied report checked_at (receipt time only when absent).
- EN/HU strings and Feature coverage include tenant denial, duplicate queued/running
  work, inactive subscription, absent compatibility evidence, SITE_HEALTH result →
  item-less heartbeat → GET_INVENTORY result, original item timestamps, replacement
  item sets and legacy unknown timestamps.
- Validation: Connector API/jobs/pairing/customer access/Site Health + compatibility
  subset passed **106 tests / 532 assertions**; strengthened result-ingestion and
  missing-evidence delivery tests then passed **5 tests / 37 assertions**. Pint and
  diff whitespace checks pass. No migrations,
  Connector plugin edits/version bump/reinstall, configuration or production access.
  Browser/real WordPress E2E and deployed delivery remain untested in this change.

## Connector 0.4.9 — individual Site Health items (2026-12-05)

- Branch `claude/connector-site-health-items`, base `b0275eac`; implementation
  through `cfbb5d9d`. PR #528 targets `claude/ecstatic-wozniak-oemyuf`; not merged.
- Fixed allowlisted direct core tests plus bounded page-cache check run only in
  SITE_HEALTH jobs. Core admin APIs are bootstrapped as in WordPress's scheduled
  check. Heartbeats reuse the saved report; restore's existing check stays light.
- Performance/other critical items are warning at most; only Security critical
  items receive fail/critical. Unclassified cached counts are informational/pass.
  Escaped customer/operator findings already support the IDs and bounded text;
  customer severity explanation is EN/HU. See `CONNECTOR_SITE_HEALTH.md` for the
  privacy policy and the in-process deadline caveat.
- Version/header/fixtures/docs bumped to 0.4.9; constant derives from release.json.
  No migrations, commercial rule changes, new remote surface or configuration.
- Passing validation: server unit suite **143 tests / 950 assertions**;
  connector/monitoring/platform suites **184 tests / 1,045 assertions** (one MySQL
  concurrency skip); real WordPress focused health/job suite **7 tests / 103
  assertions**. Full-repository Pint, changed-file Pint, PHP lint, Composer
  validation/audits, npm production build, release-version gate/regression script
  and tracked secret-path policy tests pass.
- Broad server run (`--stop-on-defect`) reached **1,707 tests / 28,969 assertions**,
  then stopped at existing SecurityVisibilityAndPermissionsTest: Wordfence index
  publisher identity is unsupported on this host. **23 service/privilege skips**.
  No production permission rules were weakened. Package tests require committed
  source and immutable local development ZIPs must be rebuilt after source edits.
- Broad WordPress run reached **53 tests / 390 assertions**, then stopped at
  CompatibilityMatrixTest: this host is PHP 8.6, outside declared PHP 8.2–8.5 CI
  lanes; two database-dependent tests skipped. Initial /tmp SQLite runs also hit
  disk I/O errors; focused reruns used disk-backed TMPDIR. No deployed/browser E2E.
- Next: supported CI matrix, independent PR review and normal release acceptance.

## Production pilot privacy page (2026-12-05)

- Branch `claude/pilot-privacy-page`, based on `origin/claude/ecstatic-wozniak-oemyuf` at
  `1437f01f`; implementation HEAD is the commit containing this entry.
- Newly allowed: exact GET/HEAD `/account/privacy`, anchored with `/D`, under all existing
  production identity/invitation/authentication checks. No privacy identifier route is opened.
- Pilot page is read-only: tenant-scoped history, legal documents and existing profile editor.
  Concrete en/hu notes replace export/rectification forms and timing promises; existing artifacts
  cannot produce download/renew controls or signed URLs in pilot HTML.
- Export request, rectification request, link renewal and signed download remain 404 in the pilot.
  Existing Owner read/auth configuration is unchanged; Owner privacy and Operator operations stay closed.
  Rectification can self-complete through the canonical profile flow outside the pilot; no staff
  requirement is invented for that flow.
- Export application E2E: HTTP password confirmation → queued `GeneratePrivacyExport` handler →
  encrypted private artifact → authenticated signed ZIP download; checks renewal, invalid/expired signatures,
  tenant denial and secret exclusions. Queue/storage are fakes, handler/ZIP/encryption/controllers are real.
- Validation: Pint PASS; production pilot + all Privacy + production owner profile + release gate +
  customer localization suites: **159 passed, 1 skipped (160 tests), 8,929 assertions**.
  MySQL concurrency test is skipped without its explicitly named local MySQL test database.
- No migrations, environment changes or production access. `SECURITY_REMEDIATION_ENABLED=false`
  and M12 destructive/synthetic flags remain off. Production export readiness is unverified.
- Before any future export opening verify RET-05/RET-06 database policies, stable application encryption/signing
  key, private shared local storage and confinement permissions, ZipArchive, default queue consumer/cache locks,
  canonical HTTPS URL/clocks and expiry scheduler. See [production pilot dependency analysis](PRODUCTION_PILOT.md#privacy-page-2026-12-05).
  No new configuration is needed for the page-only opening beyond existing M12 tables and pilot prerequisites.
- Pending: deploy this reviewed change; production worker/storage validation and a separate decision to open
  export operations remain future work. No merge or deployment performed.

## Update — 2026-12-05 (Manual backup/update preflight and duplicate-submit protection)

- Branch `t3/backup-preflight-ux`, based on primary `c3d3650e84c9f71831b737c689b59ec812a5c390` (includes #531). Customer Backup now requests with missing/stale/mismatched evidence queue a compatibility inventory check automatically; update requests use the same check service. The UI explicitly asks the user to retry after it completes. **No automatic backup/update chaining**: no persistent delayed intent or implicit execution after the check. Fresh UNKNOWN/BLOCK capability outcomes remain refused with specific English/Hungarian messages.
- The compatibility button and automatic refresh share a website row lock and coalesce queued/delivered inventory jobs. Manual backup eligibility/active-work checks and creation execute under the website lock; queued/delivered backup jobs block repeats even without a backup link, alongside unfinished backup records. Both customer and operator manual backup requests use this protection. Tenant authorization precedes customer refresh side effects.
- Server `CapabilityReadiness`, the 300-second request TTL and #531's bounded backup/update delivery grace remain enforced. No `JobQueue` or Connector plugin edits, migration, configuration, deployment or production access. This branch is independent of the concurrent cron-nudge change.
- Validation on local PHP 8.6: backup/compatibility/operator-action/operator-authorization regression run — 237 tests, 227 passed, 10 skipped, 2,240 assertions, zero failures. Final preflight/operator-action rerun after the missing-inventory update adjustment — 28 passed, 287 assertions, zero failures. `vendor/bin/pint --dirty` and `git diff --check` passed. Browser/real WordPress E2E and real MySQL concurrent-click execution were not run locally; exact-head CI remains required. Test fixtures use isolated SQLite and temporary local storage.

## MariaDB 11.4 certified as a tested Connector branch (2026-12-05)

- Branch `claude/mariadb-11-4-tested-branch`, based on `b0275eac4878a178d2c4aa1797afbae425a4208d`.
- Added `mariadb:11.4` (`mariadb114`) across the PHP 8.2-8.5 / WordPress 6.8 and 7.1 Connector matrix with
  engine/branch assertions; the image uses `mariadb-admin` for its health check. Existing protected check
  names and the MariaDB 10.11 fixtures are unchanged; the new `mariadb114` contexts are additive and not yet
  required by the `Authoritative primary release controls` ruleset.
- Evidence: all eight `mariadb114` lanes passed the full Connector suite (240 tests, service
  `11.4.14-MariaDB-ubu2404`) including BackupTest, RestoreTest, CompatibilityMatrixTest and
  RecoveryPackageReconstructionLabTest. No local Docker run (socket denied); CI is the evidence.
- `config/compatibility.php` now allows MariaDB `10.11` and `11.4`; 10.6, 11.8 and 12.x stay `UNKNOWN`.
  Reason: the pilot site kenderfono.hu runs MariaDB 11.4.12, so database backup was refused
  (`DB_VERSION_UNKNOWN`) until this branch was certified.
- No migrations or environment configuration changes. Takes effect on production with the next release; the
  customer must then re-run the compatibility check.

## Production runtime shell/ACL correction (2026-12-05, source only)

- Branch `claude/runtime-profile-shell-acl`, based on `60438fed`. Runtime-only AppArmor change permits exact
  sh/dash paths for Laravel scheduled command dispatch and `/usr/bin/setfacl` for Wordfence generation,
  manifest and HTTP-sidecar ACL publication; every new executable uses `rix` to inherit confinement.
- Bash and the existing denied tools/interpreters remain denied. Storage and `/tmp` remain the only writable
  application paths; deploy CLI and pinned confinement package are untouched. No migrations or env changes.
- Validation: runtime artifact tests **10 PASS** (including Bash syntax); Python syntax and `git diff --check`
  PASS. `apparmor_parser` is unavailable locally, so AppArmor syntax was not checked. Operator acceptance must
  prove a harmless due command actually executed and verify Wordfence 200/304 publication under confinement;
  journal `DONE` is insufficient. See `PRODUCTION_RUNTIME_JOBS.md`. No deployment or live E2E performed.

## Pilot release QA corrections (2026-12-05, source only)

- Branch: `claude/pilot-release-fixes`, based on `e63440bd` (implementation commit follows that base).
- Fixed the shipped profile form through an exact pilot-only POST → PUT exception on `/account/profile`;
  all other method overrides still fail closed. Invitation middleware remains on the routed update path.
  Audited the pilot customer forms: the profile is the only method-override form.
- Successful Wordfence 304 checks now extend freshness only for the validated active generation. Validators
  are generation-bound; unsuccessful attempts do not advance freshness. The new index-adjacent HTTP sidecar
  is bounded, validated and atomically published with the manifest's PHP-FPM read ACL.
- Validation: pilot/production-owner suites **22 tests / 210 assertions**; Wordfence integration and
  vulnerability/posture suites **60 tests / 662 assertions**; Pint passes on all six changed PHP files.
  This Arch host lacks `www-data`: security tests used a temporary, process-local NSS alias to UID 65534
  (`nobody`) via LD_PRELOAD, including child `setfacl`/`getfacl` processes. Real filesystem ACL operations ran;
  no system users or production permission code were changed. Native Debian/Ubuntu CI remains authoritative
  for the actual `www-data` account. The routed profile regression isolates controller dispatch with a mocked
  update action and no session/CSRF/database setup; no browser, live payment or deployed-host E2E was performed.
- Migrations: none. No environment changes or deployment performed. Existing fenced release/config-cache
  procedure applies. First upgraded feed sync is a full validated download because the previous sidecar has
  no generation binding; rate-limit cooldown remains in cache (see PRODUCTION_RUNTIME_JOBS.md).
- Next: independent PR review and production release acceptance before opening the controlled pilot.

## Helper 2.1.40 — operator-console-aware acceptance (2026-12-06, source only)

PR 4 of the console-opening plan. Source, tests and docs only. Nothing is installed or deployed, and production keeps helper
2.1.39 enabled.

Anonymous `/operator` expects one exact 302 to `https://wpcaregrid.com/operator/login` only when the shared `.env` pins each of
these exactly once and canonically:

- `MARKETING_RELEASE_PROFILE=production_owner`
- `PRODUCTION_OPERATOR_CONSOLE_ENABLED=true`
- `PRODUCTION_OPERATOR_SURFACES` containing `websites_read`

Otherwise the table is byte-identical to 2.1.39. The rows are unchanged, the pilot and owner overrides are unchanged and every
other route stays 404. Companion provisioning 1.0.7 binds this helper.

**Predecessor pinned (2026-12-07):** one exact 2.1.39-built release, measured read-only on the host, is pinned as
`_PRED_2139_*` (application `8b63f36a`, artifact `17d6436d…`, building helper 2.1.39 `5174ab78…`, sealed PASS receipt
`be8bb38b…`). Any other 2.1.39-built release stays refused; no general fallback. Re-pinned: backend `cef98a66…`, helper
artifact `e9e51808…`, controller `320afe2e…`, root installer `58924e48…`; companion loader 1.0.7 unchanged (`a56fbad6…`). The
pin procedure reproduces every 2.1.39 pin.

**Probe source measured:** the host resolves `wpcaregrid.com` to its own public address (hairpin), so nginx sees the host's
own public address as the acceptance probe source. The `/operator` `geo` allowlist must include it next to the Owner's
tailnet addresses (supplied privately, never committed).

**Before install:** review of the new head, CI green, signed release evidence, the active release still `8b63f36a`, the
`geo` allowlist in place, then a separate Owner GO (installed disabled first).

See [PRODUCTION_HELPER_INSTALL_2_1_40.md](PRODUCTION_HELPER_INSTALL_2_1_40.md).

## Helper 2.1.39 — source preparation (2026-12-05)

Adds canonical production pilot HTTP acceptance and the exact 2.1.38 predecessor identity; companion provisioning 1.0.6. Source/tests/docs only; no host installation or deployment. See PRODUCTION_HELPER_INSTALL_2_1_39.md.

# WP CareGrid — Project Status

## Update — 2026-12-08 (Email review P3 follow-ups)

- **Branch:** `claude/email-p3-followups` (review P3s of #555/#557; no behaviour change beyond these, `MAIL_BACKUP_EXHAUSTED_NOTICES_ENABLED` stays off).
- `.env.example` lists the switch (false); `phpunit.xml` forces it off; docs fixed (`monitoring:deliver-alerts`, LOCALIZATION email inventory); `backup_exhausted*` keys are in the en/hu parity list; "1 attempt" via `trans_choice`.
- `ExhaustedBackupNotifier`: per-recipient try/catch (log website UUID + exception class only); the 8-day cache key is set only after everything was queued (the activity row stays the once-per-window guard).
- `ScheduledBackupExhausted` is dropped silently at send time if the website moved to another customer since queueing.
- Key-custody rotation bash block stops with a clear error when 7-Zip is missing.
- **Tests:** `ExhaustedBackupMailTest` (+4). No migration.

## Update — 2026-12-08 (Transactional email polish)

- **Branch:** `claude/transactional-email-polish`, base `64e1bdd5`. Inventory of every mail, trigger, recipient and language plus the gaps: [TRANSACTIONAL_EMAIL.md](TRANSACTIONAL_EMAIL.md). Customer language from `users.locale` (en/hu) was already implemented for the customer mails; the stale "stay English" note is corrected.
- **Shared layout:** `config('mail.markdown')` theme `caregrid` (`resources/views/markdown-mail/html`, CLAUDE.md §3 palette, IBM Plex Sans first, no gradients/shadows/logo).
- **New:** `ScheduledBackupExhausted` (customer, own website only, saved language) and `ScheduledBackupExhaustedOwner` (English), queued by `ExhaustedBackupNotifier` right after the single `backup.schedule_exhausted` row is written (once per website and window, plus an 8-day cache guard). **Off by default:** `MAIL_BACKUP_EXHAUSTED_NOTICES_ENABLED` (StrictBool). No migration, no pricing change.
- **Tests:** `tests/Feature/Backups/ExhaustedBackupMailTest.php` (8). Backups/localization/email suites green except `StorageProviderTest` "local" (disk quota in this sandbox's temp dir, unrelated).
- **To enable on production:** set `MAIL_BACKUP_EXHAUSTED_NOTICES_ENABLED=true`, rebuild the config cache; needs working `MAIL_*`, the `default` worker, a verified Owner login, and the scheduler enabled.
- **Open gaps:** DMARC still `p=none`; no mail for single failed backup / license / security incident / failed update; two owner mails still plain views; no bounce handling.

## Transactional email is live (2026-12-05, production)

Resend over SMTP, domain verified, test mail delivered through the app. See `docs/TRANSACTIONAL_EMAIL.md`. Next on the roadmap: controlled pilot onboarding.

## Production scheduler, workers and platform backup are live (2026-12-05, production)

- New confined runtime profile `wpcaregrid-php-cli-production-runtime` (outside the pinned confinement package),
  real scheduler units and two Supervisor workers; `wpcaregrid-production-jobs close|open` closes/opens the
  helper's job fence. Helper 2.1.38 `preflight` PASS with the fence closed and these installed.
- Platform database backup to Hetzner Object Storage (`wpcaregrid-platform-db`, fsn1): encrypted, uploaded and
  verified by an isolated import; the scheduled slot path produced a verified backup too. Details and the
  release procedure: `docs/PRODUCTION_RUNTIME_JOBS.md`; artifacts: `deploy/production-runtime/`.
- Pending for the Owner: keep an off-host copy of the backup encryption key (`k1`).
- Still open: customer-site backup storage, transactional email, pilot onboarding, remediation rehearsal.

## First-launch readiness: owner access with MFA is live (2026-12-04, production)

- **Deployed:** production runs `e905ce681c5382a831e02edcba0bf023b5b49de6` (PR #509 merge; contains #504 helper source, #505 MFA,
  #506 surface registry). Helper was 2.1.35 at activation, now 2.1.38 (helper 2.1.36 is source only and not installed: this release is
  migration-bearing, 2.1.36 only adds the no-DDL path). Release receipt `deploy-fef9df19…` PASS; one additive migration
  (`staff_mfa_credentials`, `staff_mfa_generations`) applied through the normal Phase B transaction (backup, isolated
  rehearsal), no DBA hand-off needed (no trigger migration).
- **Reviews:** independent Codex gpt-6.1-sol AppSec + integration QA on PR #509 head `043c5455` (both PASS), recorded as
  `WPCG_RELEASE_REVIEW_V3` + artifact comments on issue #174 (base `afbac3a7`). Earlier rounds found and fixed: reset race with an
  in-flight second step, stale password proof installing a credential, rehash overwrite in the password step (now
  `StaffMfa::passwordStep()`, no rehash), recovery code flashed as old input. Two AppSec **Lows remain open**: the password step
  no longer has the 200 ms timing floor of `SessionGuard::once()` (use `validate()`), and first enrolment ignores the per-login lockout.
- **Owner profile:** `.env` now has `MARKETING_RELEASE_PROFILE=production_owner`, `PRODUCTION_OWNER_ACCESS_ENABLED=true`,
  `PRODUCTION_OWNER_EMAIL`, `PRODUCTION_OWNER_DB_UUID_SHA256`; surfaces default (dashboard only). Config cache rebuilt through the
  pinned helper's own bootstrap builder. Measured live: marketing 200, `/owner/login` 200, `/staff/activate` 200, `/owner` anonymous 302,
  `/owner/customers` and `/login` 404, origin-by-IP 404, 8443 loopback only, scheduler inactive, worker/scheduler fence markers present.
  Rollback set: `/root/wpcg-owner-activation-backup` (marketing-only env + config cache before the pins) and `…-backup2`
  (marketing-only with pins). Restore = copy back and re-run the bootstrap builder (or redeploy).
- **Owner invitation (consumed 2026-12-04, file shredded):** created with companion 1.0.2 `--link-only` and stored root-only at
  `/root/wpcaregrid-owner-invitations/e905ce681c5382a831e02edcba0bf023b5b49de6.invitation`. **Not activated yet**: the Owner opens
  that link, sets the password, enrols the authenticator (first enrolment is password-only by contract) and stores the recovery codes.
  No email was sent (mail is log-only).
- **Known conflict to resolve before the next release:** helper 2.1.35 `preflight` now returns `HOLD phase_b_receipt_acceptance_reverification_failed`
  while `production_owner` is active, because its fixed HTTP acceptance table expects marketing-only statuses. The site is healthy;
  the next deployment must either revert to `marketing_only` first or use a helper successor with a production_owner-aware acceptance table.
- **Host facts learned:** the VPS CPU (QEMU model, no AVX) cannot run rolldown (Vite 8): `package` failed with SIGILL. A temporary
  `/usr/local/bin/node` wrapper running node under `qemu-x86_64 -cpu max` (package `qemu-user` installed) produced a build identical
  to the committed `public/build`; the wrapper was removed afterwards, so every future `package` needs the same temporary wrapper
  (or a CPU model with AVX). The deploy source checkout `/var/lib/wpcaregrid-deploy/production/source` was created (deploy, 0700).
  Release evidence for the helper is a signed offline bundle (Owner key under `~/.local/state/wpcaregrid/offline-release-authority`,
  30 minute window, published to `/etc/wpcaregrid-deploy/release-evidence.json`); the collector used 2.1.35's own admission functions.
  Root console sessions on this host must be real logind sessions (`systemd-run --pty -p PAMName=login -p User=root …`), plain `su -` is refused.
- **Helper 2.1.38 (2026-12-04):** installed and enabled (2.1.35 enabled, 2.1.36 never installed, 2.1.37 installed disabled). Its
  `preflight` returns PASS under `production_owner`, resolving the 2.1.35 HOLD above (owner-aware `/owner` acceptance: 302 to
  `/owner/login` only while the canonical shared `.env` pins exactly `MARKETING_RELEASE_PROFILE=production_owner`, plus the exact 2.1.35
  release predecessor). Independent Codex reviews: four rounds on 2.1.37 (env grammar differential-tested against phpdotenv, 0 disagreements
  in 3108 inputs), PASS on the 2.1.38 delta. See `docs/PRODUCTION_HELPER_INSTALL_2_1_37.md` / `_2_1_38.md`.
- **Build host (AVX):** a root-owned `/usr/local/bin/node` wrapper (`deploy/build-host/`) runs node under qemu-user only on CPUs without AVX2.
  Measured as the deploy user: `npm ci` 22 s, `npm run build` 9 s, output identical to the committed `public/build`. The wrapper stays installed.
- **Release `61ee57f5` through helper 2.1.38 (2026-12-04): PASS** (first real `package` + `release` run of 2.1.38; code-only, no migration,
  no-DDL Phase B path). Contains PR #513 (timing floor in the staff password step, lockout on first enrolment: the two Low AppSec
  findings are closed), the 2.1.37/2.1.38 helper sources and docs. Artifact `53863b24…`, receipt `deploy-305ef3ab….json`
  (sha `6c94d09d…`), V3 reviews (Codex AppSec + integration QA) on PR #513 head `1b9606e7` recorded on #174, signed offline evidence
  (30 min window). `package` built the frontend through the no-AVX2 node wrapper without a temporary shim. After the release: `preflight`
  PASS with `production_owner` active, marketing 200, `/owner/login` 200, anonymous `/owner` 302, `/login`, `/operator`, `/api`,
  `/stripe/webhook` 404, origin by IP 404, PHP-FPM and nginx active. The Owner has activated the account and logged in with MFA.
- **Open:** PR #500 composite VM reconciliation; real backup storage, transactional email, pilot onboarding, remediation rehearsal
  (roadmap items 4-7). 2.1.36 stays source-only, 2.1.37 installed with a disabled policy, 2.1.35 enabled but superseded.
- Still closed by design: owner mutations, customer/operator/connector/billing routes, workers, scheduler, restore/remediation.

## Update — 2026-12-01 (helper 2.1.20 integration onto merged strict Gate 2 source)

- **Exact base/source/branch:** merged primary `a61790202c36ec0078ce36de674d2a58eba7b156` (PR #498, including `a52eb08e50229bb6531a8e46865a2308fdcf35b1` and `3fc5d007`); source-approved bootstrap `2d069bea4b49d55efa335c88aab5169d3e37528a`; integration branch `t3/bootstrap-2-1-20-integration`. Normal merge preserves both histories. Helper 2.1.19, package/runner/permission stage 1.0.29 are byte-identical to this primary. All 2.1.20 confinement, artifact, installer, controller, manifest and documentation pins now bind the approved primary bytes. No 1.0.30/1.0.31 composite work is included.
- **Implemented:** explicit disabled-by-default bootstrap package/release pipeline; canonical four-field full migration inventory and verified Git bytes; genuine absent admission after strict fixture-root/current cleanup; independent G1 empty baseline; shared/cache lifecycle; durable bootstrap and existing per-migration DB journals; isolated initial rehearsal; unchanged target DBA pause/root-receipt resume. Bootstrap uses root locks rather than the premature Laravel DB-cache mutex. Plan, package and candidate verification reject executable migrations (Git mode must be `100644`). DBA source anchoring is selected application SHA for bootstrap and previous application SHA for upgrades; structured recovery details permit nested values.
- **Recovery/publication:** actual post-mutation dump and verified isolated restore, locked transaction definer cleanup, canonical Host/SNI loopback TLS acceptance and public-origin 404 are required before publication. Captures without verified restoration do not count as recovery PASS. Defaults remain disabled, including Phase B and bootstrap authority. Strict live **five-profile Gate 2 PASS** and fixture cleanup remain required; source tests do not prove host acceptance.
- **Review accounting:** the parent recorded **one DeepSeek SOURCE PASS** for exact source `2d069bea4b49d55efa335c88aab5169d3e37528a`. This integration has **zero completed independent integration reviews**; its DeepSeek integration review is pending. Source approval is not exact-integration approval or runtime PASS.
- **Local validation:** 88 successor tests (including 10 direct review regressions), 56 helper 2.1.19 predecessor tests and 53 strict 1.0.29 package/verifier/runner/permission tests pass (197 total). Package, runner and permission checksum manifests, release consistency, CI supply-chain policy, secret-path policy and YAML/bash/Python syntax pass. The disposable real MySQL restore was **not run locally**: Docker socket access is denied and no local MySQL client/service is available. The required, unconditional CI restore step uses the disposable MySQL 8.4.11 service and fails if CI credentials are missing; it must actually pass on the pushed PR. The inherited unsupported service `command` key is replaced by a setup/readback step for binary logging, trust creators, row format and server identity. Actionlint 1.7.7 passes with only its outdated `ubuntu-26.04` runner-label diagnostic excluded. Exact-head CI is pending. AppArmor profile compilation remains a CI check because `apparmor_parser` is unavailable locally.
- **Boundary/next:** source only; no host, secrets, production database, install, acceptance, route change, push or PR. Parent will push/open the integration PR for real restore CI and independent integration review. See [helper 2.1.20](PRODUCTION_HELPER_INSTALL_2_1_20.md).

## Historical update — 2026-12-01 (Gate 2 stacked-label ptrace audit fix — candidate before PR #498 merge)

- **Base and branch:** base `a100bb2878d6f86e3071d1b19d6bda25dd2a691a` (merged PR #497); candidate branch `codex/gate2-probe-ptrace-pair-1-0-29`. Package 1.0.29 and helper 2.1.19 are side-by-side successors; 1.0.28 / 2.1.18 remain unchanged. Implementation `d46cf95e57fd2e7eabb219c975d20a1841f4ce77`; reviewed code correction `a52eb08e50229bb6531a8e46865a2308fdcf35b1`; PR branch `codex/gate2-probe-ptrace-pair-1-0-29-pr`.
- **Live 1.0.28 attempt:** the package, runner and permission stage were staged under their versioned root-owned paths. Only the Nginx profile was attempted. Gate 2 returned **HOLD** with no waiver: the kernel emitted complementary self-profile ptrace records with `read`/`readby` (and `trace`/`tracedby`) masks, and the 1.0.28 verifier left one record unexplained. The exact run is under `/root/wpcg-gate2-live-1.0.28-20261201/acceptance-1.0.28-post-20261201T054723Z-03979b`. The evidence records the printk rate/burst restoration. The failed-run fixture and evidence remain preserved; cleanup did not pass. Services remained active, route closure was unchanged, and no database or application migration was run.
- **Verifier fix:** 1.0.29 treats a self-profile ptrace denial as the expected two-record event only when both records share profile, peer, pid, boot and the call window with the existing ±5 ms audit tolerance, masks are exactly complementary (`read`/`readby` or `trace`/`tracedby`), and each denied mask equals its requested mask. A single record retains the prior behavior; duplicate, mismatched and extra records cannot satisfy the new paired case. Cross-profile ptrace matching and all AppArmor rules are unchanged. Owner Nginx waiver acceptance is disabled in this version; verifier, runner and bridge require five strict PASS results.
- **Pinned artifacts:** package tree `da5a5feea0a28be4e82fd60e3141ef882cdce1d3`, package sums `38cb8aaddedcd2252b9a7699acb277af3edde0e99fd90fc0bc9949d48dbed174`, raw binding hash `da756e0212ef8287d07d195498d702590260d74b2e1b9efa76f3e9d6fbed8cc3`; runner tree `b2804e610b185d33382dcc2e68a5249d7adf5a15`, runner sums `4d7796cbfd0c38d648ec8ab0186d7b905cdbc17421441af766b204f4e23d2e3a`; permission-stage tree `48ddd652c71565f8873d67cb59571d58371e9a91`, sums `933d023bbdd6339a64c6840fc749d261a9df6cf58acd690dc00f25aa88e374f2`; helper 2.1.19 artifact `6e6c45472f68ea3fd25db0b2e7d8e289fc4f27fe9409fdb646e25651308613f9`, binding `c0dccf756fbcfe9e46bc6381eb1bbaadac9c0438bff7f05e32dd871edbbe556b`.
- **Offline validation:** verifier pair/failure tests 14; package integrity 10; runner/bridge integrity 16; permission normalizer 13; helper full/coexistence/runtime/Phase 2B suites 9/4/5/38. Package, runner and permission-stage checksum manifests pass; helper pin and artifact consistency, CI supply-chain policy, secret-path policy and Python compilation pass. `apparmor_parser` is unavailable locally; profile compilation remains a CI check. Total: 109 candidate tests. The positive pair regression includes an old-matcher negative control at t1+3 ms.
- **Release status:** candidate source only, not yet installed or accepted on the host. A strict live five-profile Gate 2 PASS is still required. Production activation remains blocked; no product deployment, target database migration, route opening, or live backup/restore evidence is claimed.

## Historical update — 2026-12-01 (Gate 2 1.0.28 production FPM Python-exec denial — source only; before the later live attempt)

- **Base and source:** base `95c9817f02e4aa7dce922effdf8a967afedc3ce7` (primary after PR #495 merge); branch `codex/gate2-fpm-python-deny-1-0-28`; implementation `f7b4e677a6d1a13fe77cd7ed6e5050f457b03d82`. This is a side-by-side 1.0.28 / helper 2.1.18 successor; 1.0.27 / helper 2.1.17 remain unchanged.
- **Fix:** production FPM profile 1.0.28 explicitly denies execution of `/usr/bin/python3`. The 1.0.28 five-profile acceptance runner tries that execution under the original production FPM profile and requires both a nonzero result and a matching AppArmor `DENIED` record for that profile/path. Tests exercise matching and mismatched audit evidence. This addresses the live 1.0.27 finding that the original FPM profile permitted Python execution; it does not address the separate kernel audit-rate-limit evidence loss.
- **Pinned artifacts:** package tree `a4288ebd9ca4bd3c6a4583344a044253c1c99e18`, package `SHA256SUMS` `916da2b803004f481b1d25e3e16de70f7b21c9047233a25e4c0efde7537b66cc`, binding `8faa3b5adcd92d63c539d1cde1abbbdab11459c3e35cabeb35e9f74428e12639`; runner tree `27b72fc283a0b7412cb3f0ce9175ef8d97955c54`, runner sums `e0eebba6d6abd9d72d3cbf3f1237ab2abb109569bdd5b8ea21afb2c41561cfd7`; permission-normalizer tree `d6f0e28cc19fcfcd4241e3e06f6e2adde87667ff`, sums `dea30c782662de7e879976bac8aa951c081f6173dde0d8891730544b6bee72ff`. Helper 2.1.18 artifact digest `e76b69c72fd34edd8036877e64eba492abb5380cc54c78b9735a4e498aa2bfc5` binds package 1.0.28. Defaults remain `enabled=false`, Phase B `DISABLED`, and production activation blocked.
- **Validation:** package 1.0.28 package/verifier/runner/permission tests passed (10/8/15/13); helper 2.1.18 full/coexistence/runtime/Phase 2B suites passed (8/4/5/38). Previous 1.0.27 and 2.1.17 regression suites passed (9/8/13/13 and 8/4/5/38). Release artifact consistency, secret-path policy, CI supply-chain policy, Python compilation, package/runner/permission `SHA256SUMS`, and `git diff --check` passed. `apparmor_parser` is unavailable locally; profile compilation is wired to CI and is not claimed here.
- **Live status at the time of this entry:** no 1.0.28 host files or services had yet been changed, and no live 1.0.28 Gate 2 PASS was claimed. The later installation attempt and its HOLD are documented in the newer entry above. Production remains not activated.

## Update — 2026-12-01 (Gate 2 1.0.27 log fixture collision fix — source only)

- **Base and branches:** exact base `4fb91b01df2767f2bf240132bde26d1b9ec56cea` (`t3/confinement-gate2-1-0-26`); initial package branch `t3/confinement-gate2-1-0-27` at `bcf34b3a01be1050e860f4d104568bd0ca3388a7`; helper follow-up branch `codex/fix-phase2b-definer-preflight`. The preflight fix was first committed as `63143314ee17bc1120dd6bf76f78b147ee22970b`, then reviewed at `3c94e66963fe819b85fb6eaef0e5ea598c257ec6`; focused test/branch-attribution follow-ups are recorded in the later commit. Earlier versions remain immutable. No live host, actual `php-fpm.log`, install, profile load, acceptance run, activation, push, or PR was touched.
- **Fix:** package 1.0.27 moves the synthetic fixture file and exactly four required deny checks to `/var/log/wpcaregrid-production/wpcg-fixture-php-fpm-log`. IDs and deny semantics are preserved. AppArmor profiles, FPM config, and systemd units are byte-identical to 1.0.26; the matrix retains 22 fixture status objects.
- **Pins:** package tree `43c91e757441e32adbb12f6ef92b33ebb6c66a40`, package `SHA256SUMS` `a7e4d77a44c32dea3d590d00874b1fde18d8cc9ce717e01b6093dfa878212b21`, binding `d2f4fc679b9505daea3562a330350b865aac79bb1e2b5615f1d83cf6b776b465`; runner tree `060c96909e745fdfb91d82c0ec04b08916a81ff1`, runner sums `c4e369bc280516b57f983a4f31e7b82ad4f8b6db90407ed9d84c9fb514fd0fbc`. Helper 2.1.17 binds the new package.
- **Gate status:** offline tests do not establish live kernel/journal/socket behavior or Gate 2 PASS. Gate 2 PASS is not claimed; production activation remains blocked by the existing policy.
- **Phase 2B definer preflight:** helper 2.1.17 validates the configured definer before backup or target migration whenever the pinned trigger pair or the forward verifier migration is pending, including verifier-only releases after an earlier DBA handoff. Regressions cover missing definer refusal, valid distinct definer acceptance to the next gate, and an unrelated migration that does not require the Phase 2B definer.
- **Validation:** new 1.0.27 package/verifier/runner/permission suites passed (9+8+13+13); helper 2.1.17 full/coexistence/runtime/Phase 2B suites passed (8+4+5+38). 1.0.26 package/verifier/runner/permission and helper 2.1.16 full/coexistence/runtime/Phase 2B regression suites passed (8+8+13+13+8+4+5+35).

## Update — 2026-11-30 (Gate 2 1.0.26 five-profile acceptance — source only)

- **Base:** `a995bb7d60ebae33f38a7e8644a4614094682b71` (`t3/restore-pair-verifier-2-1-15-review-fixes`, the exact 1.0.25 + helper 2.1.15 candidate). Branch `t3/confinement-gate2-1-0-26`. Package 1.0.25, helper 2.1.15, package 1.0.24, helper 2.1.14 and every earlier artifact are byte-unchanged. No host/VPS/SSH/secret/DB/evidence/staging operation; no install, profile load, probe, acceptance, activation or live run; no push or PR.
- **Package 1.0.26:** `deploy/php-fpm-confinement/1.0.26/` carries the 1.0.25 runtime bytes (five profiles including `wpcaregrid-php-cli-production-phase2b`) and adds the 1.0.24 Gate 2 harness extended to five exact profiles: `nginx`, `production`, `production-build`, `production-deploy`, `production-phase2b`. The matrix has **22 fixture status objects** (16 files + 6 symlinks) including `storage/framework/views` and a canary view file. The Phase 2B matrix allows the exact restore socket and the approved Laravel cache/log/views writes, and denies the production socket and every other control plane.
- **Digit-safe derivation:** `derive-probe-profile.py` accepts digits in profile names, so the Phase 2B profile derives `...-phase2b-probe`; the existing non-digit profiles are unchanged.
- **Phase 2B verifier support:** a `production-phase2b-cli` transient process may hold exactly `/run/mysqld/wpcaregrid-production-restore.sock`; the production socket, `mysqld.sock`, the sibling canary and every other control descriptor still fail closed. `rollback-order.py` treats the Phase 2B label as secret-bearing (deploy, build, phase2b).
- **Runner/bridge:** `deploy/php-fpm-confinement/orchestrators/1.0.26-post-io-v1/` pins the five-profile order, keeps the 1.0.24 lower-assurance/owner-waiver semantics, installs the 1.0.26 sender harness, and requires the separate `permission-normalize/1.0.26` report. The bridge rejects four-profile PASS-shaped, reordered, duplicate and mislabelled reports.
- **Pins:** package tree `beacb5736738a8af33d1903ef913695f737456f7`, `SHA256SUMS` `b3d91bb034c29eed2130dcc86105ce3fb3d6df588466c5d9d455f2bafe2923d4`, binding `86dc1ab3d455bae03746e2bbf7aa2a85ade698844e1c6c1a3339e51f38e53d3d`, matrix `4d29e17d2670a9ce6f2a5e729dd274eae01f4478e7b5a1cf2a5920c4e789a29b`, verifier `d579618d3802e97baa60157fece37ab845b28d6046719a8c4f0de4c85973143d`; runner tree `badb8c919a674990d77400c7895f475ae42c442e`, `SHA256SUMS` `6facff106a0dbc12f0891cd8a3796f7854b0f884b9b2e61c02ab053e8228482a`; permission stage `SHA256SUMS` `f72ca64a39072f3959f842512ea42247e6420d025bcf56a5418cf67d421c540d`.
- **Helper 2.1.16:** `scripts/deployment_*_2_1_16.py`, `scripts/install_production_helper_2_1_16.py`, `scripts/production_deploy_controller_2_1_16.py`, `scripts/wpcaregrid-deploy-production-priv-2_1_16.py`, `deploy/release-manifests/production-deployment-helper-2.1.16.json` and `docs/PRODUCTION_HELPER_INSTALL_2_1_16.md` pin package 1.0.26 and keep the six required CI contexts, the Phase 2B route, `enabled=false`, Phase B `DISABLED` and activation blocked. Confinement binding `ca1dee638d1d0e370e2b5b05066be0d51c09d182ca71bebe9f28b020747179a4`; helper artifact `b3231b566feb83d8d60e1d6e6567bb931168130704800b138e5f4c34deb46197`.
- **Validation:** package 1.0.26 8 passed; verifier 1.0.26 8 passed; runner/bridge 1.0.26 13 passed; permission 1.0.26 13 passed; helper 2.1.16 full/coexistence/runtime/phase2b 8+4+5+35 passed. Predecessor regressions: 1.0.25 5, 1.0.24 verifier 23, 1.0.24 runner 33, 1.0.24 permission 13, helper 2.1.15 8+4+5+27 passed. 1.0.25 and 2.1.15 are unchanged against the base. Helper 2.1.16 carries forward the reviewed 2.1.15 socket-route fixes: isolated queries/import/fingerprints/cleanup use only the restore socket, socket and account identities are rechecked before schema and definer-account cleanup, trigger inventory runs as the generated definer, and every target migration verifies the production socket before DDL. Offline tests do not prove live kernel/journal/socket behavior or a live Gate 2 PASS.
- **Limit / next:** a fresh live exact-pinned five-profile Gate 2 run with a listening isolated restore instance, correlated audit capture and verified fixture cleanup is still required and is not authorized by this change. Activation stays disabled. Gate 2 implementation commit `8af05f5e4ee540f9fe5ae174b4036af837a53cd9`; Phase 2B route/test follow-ups `21d44e9f04a832fc46701d0a3a23dfadbd633a8d` and `b8155dfb7f2349e23e0455acd1ec6eb6a7f4a09a`.
- See [Gate 2 1.0.26](PHP_FPM_CONFINEMENT_GATE2_1_0_26.md) and [helper 2.1.16](PRODUCTION_HELPER_INSTALL_2_1_16.md).

## Update — 2026-11-30 (Production helper 2.1.15 + confinement package 1.0.25 — isolated Phase 2B rehearsal — source only)

- **Base:** `3daaabbceedf5769ccafbdee86c559b6b3c07e69` (`t3/isolated-restore-pair-verifier-2-1-15`, helper 2.1.15 / package 1.0.25 source successor; built on 2.1.14 tip `9bbc250f…`). Helper **2.1.15** and package **1.0.25** are side-by-side successors. Helper 2.1.14, package 1.0.24, helper 2.1.12, 2.1.11, 2.1.6, 2.1.4 and every predecessor file remain byte-identical. No host/VPS/SSH/evidence/secret/database/staging/production access; no install, profile load, probe, acceptance, migration or live operation; no push or PR.
- **Why:** 2.1.14 cannot complete its own Phase B rehearsal: package 1.0.24's deploy-CLI profile denies network and explicitly denies the restore socket, and the helper denies the migration argv, so the exact trigger pair and the following definer verifier are unreachable and `DBA_HANDOFF_REQUIRED` cannot be exercised. This change adds the missing isolated route without weakening the target.
- **New route (2.1.15):** a third transient class `production-phase2b-cli` and a new enforce-only AppArmor profile `wpcaregrid-php-cli-production-phase2b` that can run only the fixed `php8.5 -r` rehearsal runner, read only the release/vendor/.env, write only the approved shared cache/log surfaces, and connect only to `/run/mysqld/wpcaregrid-production-restore.sock`; the production socket, TCP/IPv4/IPv6, every other socket, state, credentials and backups are denied. The runner embeds the restore socket literally with no host/port or TCP fallback, clears Laravel `DB_URL`, and guards the generated isolated schema name. Target migrations use the existing deploy profile's production-socket runner, and the pinned pair is refused on the target before any argv (`phase2b_trigger_pair_target_refused`). The transaction coordinator's exact `DBA_HANDOFF_REQUIRED` pause, receipt consumption and target verifier are unchanged.
- **Isolated credential lifecycle:** the new optional `rehearsal_admin` credential is used only root-side over the exact socket after `@@server_uuid`, `@@socket` and `CURRENT_USER() == <admin>@localhost` are proven. The existing isolated credential is separately proven to authenticate as `<isolated-user>@localhost`, and the restore socket is root-verified (type, `mysql` owner, one listening inode, owning restore unit/MainPID/exe/fd) before any query. Per transaction the helper creates one account named exactly `DB_PHASE2B_TRIGGER_DEFINER` (schema `ALL`, isolated-only `SUPER`), verifies its generated credential, runs the unmodified pair as that account so MySQL's implicit trigger definer matches, runs the six-trigger definer verifier, then kills sessions, drops the account, proves absence and journals `CLEANED`. The password is generated with `secrets.token_hex(24)`, passed only to the transient CLI and never persisted. Stale journals are validated and cleaned first; cleanup failure is `phase2b_rehearsal_cleanup_unverified` and stays `FAILED`, never a pass. The PREPARED→CREATE crash window is fail-closed manual recovery: the helper never drops an account it cannot prove it created.
- **Tests:** `phase2b-isolated-rehearsal-2-1-15-test.py` (27 passed) covers target pair refusal, exact profile/argv/socket separation, `DB_URL` clearing, admin/isolated/definer credential identity, restore-socket type/owner/listener/unit verification, the PREPARED crash window, full permission and cleanup transitions (stale journal, pre-existing account, failed kill/drop/absence, no persisted password), journal binding, the six-trigger definer verifier, the unchanged target pause, and a mocked end-to-end `_prepare_phase_b_database` path through restore, pair, verifier, cleanup and all non-pair migrations. New `phase2b-mysql-trigger-definer-integration-2-1-15-test.py` runs against the disposable MySQL 8.4.11 CI service (log_bin ON, trust creators OFF) and proves the 1419-without-SUPER and implicit-definer-equals-current-user behavior. `production-only-confinement-1-0-25-test.py` (5 passed) pins package bytes/binding/tree/profile denials and predecessor immutability. New 2.1.15 manifest/full/coexistence/runtime suites are added; 2.1.14 and 1.0.24 suites remain runnable unchanged.
- **Preserved gates:** profile `enabled=false`; Phase B `DISABLED`; target grants/binlog unchanged; receipt attestations unchanged; no target `SUPER`; `5e0e784` remains proposed / NO-GO. Package 1.0.25 deliberately ships **no** Gate 2 matrix/runner/evidence, so no 1.0.25 acceptance is claimed.
- **Remaining owner/runtime prerequisites:** a live isolated MySQL 8.4 restore instance on the exact fixed socket with `log_bin=ON`/`ROW`/`trust_function_creators=OFF`; a root-owned policy with `restore_socket` and credentials with the dedicated `rehearsal_admin` (`CREATE USER`/`DROP USER`, `SUPER` with grant option, `PROCESS`, `SELECT` on `mysql.user`, required grant options, no target privileges) and an existing `isolated` credential that authenticates as `<isolated-user>@localhost`; the exact `DB_PHASE2B_TRIGGER_DEFINER`; package 1.0.25 installed/enforced with its exact tree/sums/binding; a live rehearsal and separate DBA window; a separately approved enabled policy and route-open GO. The live socket path/instance UUID were not checked; a different path fails closed. A full host/socket/AppArmor MySQL 8.4 rehearsal was not performed.

See [Production helper 2.1.15](PRODUCTION_HELPER_INSTALL_2_1_15.md) and [Confinement package 1.0.25](PHP_FPM_CONFINEMENT_PHASE2B_1_0_25.md).

## Update — 2026-11-30 (Production helper 2.1.14 — durable Phase 2B DBA handoff — source only)

- **Base:** `63aa676d6281f957c4f8ae592aa89c685a2893e5` (PR #493 merge tree). Helper version **2.1.14** is the next unused successor (2.1.13 already exists on the unmerged `t3/fix-phase-b-sql-safety` branch for a separate backup SQL guard, so it is skipped to avoid collision). Helper 2.1.12, package 1.0.24, the shared `deployment_transaction_v2.py`, and every predecessor file remain byte-identical. No host/VPS/SSH/evidence/secret/database/production/staging access; no install, activation, probe, acceptance, migration, or live operation.
- **Why:** on MySQL 8.4.x with `log_bin=ON`, `binlog_format=ROW` and `log_bin_trust_function_creators=OFF`, the ordinary migration account receives error 1419 creating the six append-only Phase 2B triggers. Existing qualification showed temporary `SUPER` worked while `SET_ANY_DEFINER` and `SET_USER_ID` did not. The application already supports `DB_PHASE2B_TRIGGER_DEFINER`; the locked `wpcg_prod_trigger@localhost` exists on the live host (its secret is never read or used here).
- **What 2.1.14 adds (side-by-side):** the 2.1.13 SQL backup guard with additional regression fixes, plus a versioned transaction/backend that journals a durable `DBA_HANDOFF_REQUIRED` pause exactly at the two pinned consecutive migrations. A root-owned, mode-`0400`, single-link receipt binds the release, migration hashes, target, trigger definitions and before/after fingerprints. `SUPER` revocation, elevated-session termination and minimized grants are DBA attestations in the receipt, not live checks by the helper. The self-hash is integrity only; authority is the protected root-only directory, exact filename, root ownership, mode and single-link check. A HOLD is never converted to PASS on a self-hash alone.
- **Never performed:** writing the Laravel ledger by hand, running the full migration set as the DBA, enabling trust creators, dropping/recreating production schemas, or weakening the `wpcg_prod_app` DML grants or binlog settings.
- **Pins (2.1.14 artifacts):** backend `9e155ebeecc9dc3be290cb639110b20817ebc367c01798d79d7ddb8bfcdf9354`, transaction `4565de41b5539b9d46e84b4c43b193fe34dd3125e4095078424ad073cd22b88e`, environment contract `116982af6d5a57b099b005d515389b68696498b75171b0953bd5b0c565f5e0e2`, entrypoint `bb53462955aea1717ce78cab67ad34a75feb8b8e9e06d4a7d3f450a2b992b084`, controller `0cfd366c4e0ac43a1f42ec24b4db751c2094f8e7e0d92843bf51d0b11dbda880`, root installer `9e28535d467b0e8ea7c26378e7f6724b91e929bde3ea60de817cbad0110ca9ab`, helper artifact digest `14d6aae489254b1ea737a96c3f316f2de310a3096d8f121aa15df7c5ab917dd7`. The 1.0.24 confinement binding is unchanged.
- **Tests:** new adversarial suite `phase2b-dba-production-controller-2-1-14-test.py` (20 passed) covers missing/malformed/stale/wrong-SHA/wrong-target/wrong-definer receipts, rejects a definer matching the target account at both backend and transaction boundaries, changed ledger/fingerprints, partial/extra trigger inventory, SUPER/session not revoked, duplicate/reordered trigger migration pair, restart/resume idempotence, and no-cursor-advance before a verified receipt. New backup-SQL guard suite (19 passed) includes multiple stored-object dump preambles and negative cases for SQL modes, global/session settings and multiline schema-qualified statements. Helper 2.1.14 and 2.1.12 offline suites pass. The Phase B rehearsal cannot currently complete the pinned trigger pair and forward definer verifier, so `DBA_HANDOFF_REQUIRED` is unreachable; production activation remains blocked on that path.
- **Preserved gates:** profile `enabled=false`; Phase B `DISABLED`; backup/restore/migration, recovery evidence, separately approved enabled policy, production jobs fence, route-closed DB/application checks and separate route-open GO all remain required. The `5e0e784` dossier remains **PROPOSED_NOT_APPROVED / NO-GO**; no release SHA is selected.
- **Limit / next:** a live Phase 2B DBA window is still required and is not authorized by this change. Source only; no push, PR, or issue comment.

See [Production helper 2.1.14](PRODUCTION_HELPER_INSTALL_2_1_14.md). The existing [Phase 2B DBA migration runbook](PHASE2B_DBA_MIGRATION_RUNBOOK.md) is staging-next-specific, not an operator procedure for production.

## Update — 2026-11-30 (Production recovery objectives and VPS readiness)

- **Owner-set recovery objectives and bootstrap decision:** RPO is **7 days**, RTO **8 hours**. The Owner reports restoreability was verified weeks ago, but no matching receipt was reviewed here. For this initial cycle only, the backup/restore-receipt prerequisite is **PASS BY OWNER ACCEPTANCE** when the target is a new, confirmed-empty dedicated production database; no pre-existing backup is expected. This is a policy acceptance, not evidence that recovery targets have been achieved. The intended DB must be provisioned under the documented G1 production instance contract in [PRODUCTION_G1_MYSQL_PROVISIONING.md](PRODUCTION_G1_MYSQL_PROVISIONING.md); do not create/use a schema on the general MySQL service/3306 or alter the unidentified `wpcaregrid` schema. Before customer data or public traffic, require at least one verified weekly backup no older than 7 days, an enabled recurring weekly schedule, and an isolated restore whose duration fits the 8-hour RTO budget.
- **Root read-only VPS preflight:** on `stg1.wpcaregrid.com`, `deploy` (UID 1000) used `su - root` (UID 0) once under the Owner's explicit authorization for this read-only task; no privileged helper was invoked, and this does not establish a standing deploy-to-root path or change sudoers/transfer-only policy. `/var/www/wpcaregrid-production/current` is absent; `releases/` contains only `wpcg-fixture` (root:root, 0755), with no Git SHA. `/var/www/wpcaregrid-production/current/.env` is absent and `deploy-production` has no account entry. The initial check reported `/var/lib/wpcaregrid-deploy/production/{state,database-backups,incoming,inbox}` absent; the later root-only inventory found `state` and `database-backups` present as empty root:root 0700 directories, while `incoming` and `inbox` remain absent. No receipts were found at those paths. `/var/lib/wpcaregrid-release/recovery` was also absent in the later root check; the legacy `/root/wpcg-g1-ops-cc46e2a.incoming-UNVERIFIED` bundle is corrupt and remains preserved, not repaired or used. `mysql.service` is active (MainPID 1170 in the recorded sample); the expected `mysql@wpcaregrid-production.service` and restore instance are loaded but inactive and disabled. `SHOW DATABASES` returned system schemas plus `wpcaregrid`; no tables or rows were queried. This is not the documented production DB contract (`wpcg_prod_main` on the 3308 production instance, isolated restore on 3309). No application, schema, DB data, or vendor `mysql.service` configuration was deliberately changed.
- **G1 runtime / GO-5.4b follow-up (2026-11-30):** the installed helper, production and restore preflights, and both loaded AppArmor profiles passed static checks. The pinned GO-5.3 read-only diagnostic classified both dedicated datadirs `PROVEN_COMPLETE`; it emitted no log contents and found one production-profile denial for `/sys/devices/system/node/` (read). One controlled `start --instance wpcaregrid-production` attempt returned `G1_MYSQL=STOP;CODE=postcheck_failed_instance_stopped_preserve_data`; the helper stopped the instance, preserved its datadir, and did not retry. No second start was attempted. The live production PHP-FPM processes report `unconfined//&wpcaregrid-php-fpm-production (enforce)`. The exact matcher accepts only direct or stacked enforce labels; the read-only GO-5 acceptance uses the same forms for production and restore. GO-5.4b updates only the helper and manifest from `9ff1b969…`/`25d84467…` to `08f82f00…`/`80e6b4da…`, preserving contract, profiles, datadirs and logs, requiring both dedicated units inactive, and sharing GO-5.4a’s transaction lock. Its fetcher/updater SHA-256 values are `e985efac…`/`ad563cd9…`; the reviewed runtime-acceptance script SHA-256 is `6f585292…`. The runbook now uses direct installed pin/owner/mode checks instead of the inapplicable `328h` state and pins the updated acceptance script. GO-5.4a’s operative payload commit is `92a8f55…`; the GO-0 toolkit remains separately pinned to `0951d9e…`. Offline results: contract 65 passed, ops toolkit 94 OK (64 Docker/MySQL skipped), GO-5.4a readiness 74 passed, GO-6.2 inventory 72 passed. The root-only transaction suite did not run locally: `sudo -n` required a password and the supplied local credential was rejected; exact-head root CI must run it. DeepSeek exact-head review passed at `3c77b7391e9a8f0e247a33b1d7b4beb1fcdeebe3` with no blockers; the remaining release-procedure clarity notes were incorporated in a documentation-only follow-up. Exact-head CI remains pending. Branch `codex/g1-go54b-label-runtime-fix`, base `92a8f55ee7c37276fa8914859ca9abbaec6f2370`, implementation commit `ca2536b2574eca6fb0260b819e074b383b003304`. The change is not published or installed. The earlier stopped start’s cause remains unproven. The production application still has no selected release SHA, `current` symlink, `.env`, or `deploy-production` account; no Laravel application was installed.
- **G1 runtime acceptance follow-up (2026-11-30):** the first read-only GO-5.5 run against the started G1 instances returned `STOP;CODE=x_protocol_port_listening`. Read-only socket ownership inspection identified `127.0.0.1:33060` as owned by the unchanged legacy `mysql.service` MainPID 1170; G1 production and restore remain on 3308/3309. No legacy service, port, or configuration was changed. The updated acceptance script accepts 33060 only when it is bound exactly to `127.0.0.1`, the supplied GO-1 PID still matches `mysql.service`, and that PID owns the socket inode; G1-owned, unowned, IPv6, and other-address X listeners remain STOP. Its SHA-256 is `20f352bdfbf2209f5c36f6b1f3ef18ac0465dc70262d243c95f5cb48d2d4cfb5`, and the ops `SHA256SUMS` manifest verifies. The ops suite ran 100 tests: 36 passed and 64 Docker/MySQL tests were skipped. Branch `codex/g1-legacy-loopback-x-runtime-acceptance`, base `adb796584e2c53b276c2f4463afbf048435d7bf6`, implementation commit `510cf3b056572746c9768310eb9436568f15b22b`. This follow-up is not yet reviewed, merged, or installed; the live acceptance has not been rerun with it, so GO-5.5 remains unverified.
- **Release decision:** the existing-backup/restore-receipt prerequisite for this initial empty-database bootstrap is **PASS BY OWNER ACCEPTANCE**, not HOLD. This status applies only when using a newly provisioned, confirmed-empty dedicated production DB. It does not assert achieved RPO/RTO or make the whole installation/release PASS. No application release SHA has been selected; the Gate 2 runner PR/head is not an application release. The acceptance does not override migration/worker-fence gates, and production service/config provisioning remains outstanding. The preflight did not inspect `.env` contents, table metadata, or database rows and does not establish whether the `wpcaregrid` schema is production data. The general MySQL port 3306 is Owner-reported, not independently checked in this read-only pass.

## Current Owner decision ledger — updated 2026-11-30

| Decision ID | Date / owner | Decision | Status / boundary |
|---|---|---|---|
| `DEC-2026-11-30-RECOVERY-001` | 2026-11-30 / Owner | Earlier maximum RPO 24 hours and maximum RTO 8 hours. | **SUPERSEDED** by `RECOVERY-002`; retained as history. |
| `DEC-2026-11-30-RECOVERY-002` | 2026-11-30 / Owner | Maximum RPO 7 days; maximum RTO 8 hours. Require verified weekly backups and successful isolated restore before customer data or public traffic; daily DB backups may remain post-launch. | **ACTIVE**; actual freshness/integrity and restore duration remain unverified. |
| `DEC-2026-11-30-BOOTSTRAP-001` | 2026-11-30 / Owner | Accept the recovery-receipt prerequisite as **PASS BY OWNER ACCEPTANCE** for this initial bootstrap only when targeting a new, confirmed-empty dedicated production DB; no prior backup is expected. | **ACTIVE, SCOPED ACCEPTANCE**; not proof that RPO/RTO are met. Must use the documented G1 production DB instance, never general MySQL/3306 or unidentified `wpcaregrid`. Does not waive exact-SHA selection, migration/DEFINER approval, QA, or runtime work-fence gates. |
| `DEC-2026-11-04-RESTORE-001` | 2026-11-04 / Owner; reopened 2026-11-30 | Isolated restore qualification is reopened for the minimum evidence required by `RECOVERY-002`. | **REOPENED FOR WEEKLY BACKUP/ISOLATED RESTORE EVIDENCE ONLY**; no WSL transfer or provider contact. |
| `DEC-2026-11-04-RELEASE-SIMPLIFICATION-001` | 2026-11-04 / Owner; updated 2026-11-30 | Marketing-only MVP; daily S3 backup, DB admin, restore tooling, and M15 remain deferred; preserve recoverability for DB-changing releases. | **PARTIALLY SUPERSEDED** by `RECOVERY-002` and `BOOTSTRAP-001`; daily DB backup may remain post-launch. |
| `DEC-2026-11-04-MARKETING-MVP-001` | 2026-11-04 / Owner | First release is HU/EN marketing-only; customer registration/payment are disabled. | **ACTIVE**; paid activation requires separate readiness and Owner GO. |
| `DEC-2026-11-04-LARAVEL-ONLY-RELEASE-001` | 2026-11-04 / Owner | Use the existing full Laravel application/controller, not a static site or alternate architecture. | **ACTIVE**; all exact-release and migration gates apply. |
| `DEC-2026-11-04-PHP-001` | 2026-11-04 / Owner | Laravel runtime minimum 8.4; no 8.5 cutover without a new decision. | **ACTIVE**. |
| `DEC-2026-11-04-PAYMENT-001` | 2026-11-04 / Owner | Sandbox until explicit GO for live payments. | **ACTIVE**. |

**Memory rule:** update this current-status and Owner decision-ledger section at milestone close; retain dated snapshots below as history. Keep credentials, keys, backup data and raw diagnostics out of Git.

## Update — 2026-11-30 (Gate 2 1.0.24 post runner + permission normalization — source only)

- **Base:** `2109a16ac72eb05a5b99cadfbfb7201a698ddc99` (`t3/gate2-1024-runner-normalization`). The 1.0.21–1.0.23 packages, runners, permission stages and docs are byte-unchanged; the 1.0.24 package is unchanged. No host/VPS/B16/SSH/root/evidence/secret/database/staging access; no install, activation, probe, acceptance, verifier-only or cleanup run; no push or PR.
- **Why:** a fresh exact-version Gate 2 evaluation is required. The preserved 1.0.23 evidence has two 1.0.24 lower-assurance shapes (missing `calibration:child-process_vm_readv` record with baseline `errno=0`; a single denial bound by the declared `public-staging-next` lexical symlink name). They are HOLD, never PASS, and the 1.0.2 activation fallback is not a Gate 2 PASS and must not substitute.
- **New runner:** `deploy/php-fpm-confinement/orchestrators/1.0.24-post-io-v1/`. It pins package 1.0.24 (tree, `SHA256SUMS`, binding, matrix, tools, `1.0.24` sender harness) and keeps every 1.0.23 preflight, probe, capture, self-repair, relaxed-audit and owner Nginx waiver rule.
- **Lower-assurance semantics:** the runner parses exactly one `LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE` plus one matching `AGGREGATE_CAUSE` (rc=1). It records `status: HOLD`, `failure_code` = the verifier's exact cause (`audit-coverage` | `lexical-symlink-binding` | `prior-package-version`), `verifier_rc: 1`, a nested `lower_assurance` object (sorted reasons, `missing`/`lexical`/`captured`, `ptrace`, `evidence_version`, `ack_required`, ack SHA-256), and a root-only `0600` `<profile>-lower-assurance.json`. It **never** supplies `--audit-coverage-ack`, never retries, never reclassifies, never enters the Nginx waiver path, continues to the next independent profile, and keeps `gate_result: HOLD`, `overall_pass: false`, cleanup ineligible. Any malformed candidate shape keeps the ordinary hard-failure path.
- **Report/bridge:** the report adds `audit_coverage {status, aggregate_causes, reasons, profiles}`. The bridge now rejects duplicate/reordered profile rows and any PASS receipt lacking true package, fixture, host, permission, probe, sibling-cleanup and original-exec checks. The bridge enforces the exact profile status/return code/cause/reason/count/ptrace consistency, the mandatory acknowledgment digest and top-level `audit_coverage` consistency; mislabelled reports (PASS, waiver, wrong cause, wrong counts, missing ack, inconsistent summary) are rejected. Strict PASS still needs four clean profiles with zero hard failures, zero unproven checks and verified fixture cleanup.
- **Permission stage:** `deploy/php-fpm-confinement/permission-normalize/1.0.24/` is the same bounded, idempotent, mode-bits-only repair re-pinned to the 1.0.24 package (`binding.json`, exact Git modes, content SHA-256) and the `1.0.24-post-io-v1` runner. It verifies both trees fully before the first `chmod`, rechecks the Git tree and `SHA256SUMS`, and writes a root-only `0600` report. No content/ownership/type/link changes.
- **Pins:** package tree `ba9968b3b545a4fe8893d675bb771b8400d3cf70`, `SHA256SUMS` `d55825ffbf16b5b5c17dc96536553bbbc1b22d58848687048c85fcc3ceb059ab`, binding `74329c87b894bce800caab8fab3cd3664fac1986d94ce13e82cb5d16d624ec37`, matrix `1338a107ac42abeec52bd051af80f0ab1de2c68e8fb0418a35cc4b61d1bd30ac`, verifier `eec30ff22f1745cff0675dd4108eff681d579cf459e75c0f3b57486d31e67710`. Runner tree `6e375d4b79c4d7f145d2460005ad721db4314af6`, `SHA256SUMS` `ba91f61079e7b2973062b022ce5c0590c3902c5d30f931fd3a57591a6ac289c5`, `acceptance-post.py` `af16318ac05067e646a668fe672ae724aa5b62fcd94fa9fb84eeb3d1798aa735`, `one_shot_bridge.py` `48cd2cdc3b816738648757bd59b52c7693038d8aa37f1b7a68835132099c9efc`; permission stage `SHA256SUMS` `ff8481800afc26072f75f7d9376f900f32c6aea82e3aabedef0a7b06f1773e14`.
- **Validation:** new runner/bridge integrity suite 33 passed (including verifier-output parsing regressions for UUID boot IDs and slash-bearing peer IDs); new permission-normalize suite 13 passed; 1.0.24 verifier suite 23 passed; 1.0.21–1.0.23 suites rerun green. CI test list includes both 1.0.24 suites; the compile loop already includes package 1.0.24. Offline tests do not prove live kernel emission, journal retention, the live host fingerprint, or a live 1.0.24 pass.
- **Limit / next:** a fresh live exact-pinned four-profile Gate 2 run is still required and is not authorized by this change. A lower-assurance result is never a Gate 2 PASS.

See [Gate 2 post runner and permission stage 1.0.24](PHP_FPM_CONFINEMENT_POST_IO_1_0_24.md).

## Update — 2026-11-30 (Helper 2.1.12 release-readiness: exact 1.0.24 enforce labels, CI job set, V3.1 policy — source only)

- **Base:** `ccf03db1c4505c60c998502c66fdf6857aac7c9a` (`t3/helper-2-1-12-package-1-0-24`), follow-up branch `t3/helper-2-1-12-appsec-f1`. Helper version remains **2.1.12** because it is still unpublished. Helper 2.1.11, confinement package 1.0.24, its tree `ba9968b3…3cf70`, `SHA256SUMS` `d55825ff…059ab` and binding `4c4d084f…e246` are byte-unchanged. No host/VPS/SSH/evidence/DB/production operation; no push, PR or issue comment.
- **AppSec F1 (non-blocking) fixed:** the environment contract accepted only the direct `<profile> (enforce)` label, while package 1.0.24 accepts exactly the direct label and the observed `unconfined//&<profile> (enforce)` stack. `deployment_environment_contract_2_1_12.py` now has one `_label_enforced()` rule used for service main labels, same-UID peers, transient CLI peers and per-service cgroup members. It accepts exactly those two forms. Other stacks (`other//&…`), doubled stacks (`…//&…//&…`), probe/profile suffixes, bare profiles, `unconfined`, complain and kill modes are refused; there is no wildcard or substring matching.
- **Release-readiness CI mismatch fixed:** `deployment_backend_v2_1_12.py` `REQUIRED_CI_JOBS` is now the exact six matrix-expanded check contexts currently produced by `.github/workflows/ci.yml` and by `scripts/release_admission_v3.py`: `Quality (lint, style, dependencies, build, secrets)`, the three `Connector tests in WordPress (PHP 8.4, …)` legacy contexts, `Server tests (PHP 8.5, mysql)` and `Server SQLite regression gate (PHP 8.5)`. The stale PHP 8.4 server and PHP 8.4 SQLite-gate requirements are removed; 2.1.11's immutable older set is untouched.
- **Policy clarification:** helper 2.1.12 still loads `scripts/release_review_policy_v3_1.py` unchanged. `docs/RELEASE_REVIEW_POLICY.md` is the normative review policy; V3.1 remains the active installed policy. `scripts/release_admission_v3.py` / `scripts/release_review_policy_v3_2.py` (V3.2, including its `infrastructure` role) are a separately reviewed candidate contract and are **not** adopted, imported, pinned or enabled by the production helper. A test import of V3.2 does not change the installed policy.
- **Tests:** 2.1.12 suites pass — helper 10, focused confinement 13, runtime 5, coexistence 5, supervisor fail-closed 4 (37 total). The focused suite now proves both accepted labels and every rejected alternative for services, peers and service members, and derives the required CI set from `release_admission_v3.py` plus the workflow matrix/legacy includes. Regressions: 2.1.11 helper 9, full 8, runtime 5, coexistence 5, supervisor 4; confinement 1.0.24 verifier 23; release-admission V3 65; CI supply-chain policy passes. Manifest/source-hash, installer-constant, pin-table, package-tree and `SHA256SUMS` checks are green.
- **Updated pins (2.1.12 artifacts):** backend `1158861f…3e47d`, environment contract `129c5475…2aea8`, controller `7cc5d76b…b99a3`, root installer `7ce80af8…9426d`, helper artifact digest `6194932d…5aa929`. The confinement binding digest is unchanged.
- **Preserved gates:** profile `enabled=false`; Phase B `DISABLED`; backup/restore/migration, recovery evidence, separately approved enabled policy, production jobs fence, route-closed DB/application checks and separate route-open GO all remain required. The `5e0e784` dossier remains **PROPOSED_NOT_APPROVED / NO-GO**; no release SHA is selected.
- **Remaining NO-GO:** 2.1.12 is not published; no exact-head CI/independent V3.1 review on this follow-up; Gate 2 remains **HOLD** pending a fresh exact-pinned four-profile run with zero hard failures and verified fixture cleanup; package 1.0.24 real staging/evidence and live acceptance are not done; no root-console install, enabled policy, recovery evidence or activation is authorized by this change.

## Update — 2026-11-30 (Gate 2 1.0.24 lexical symlink + lower-assurance audit coverage — source only)

- **Base:** `0b3a8e2` (`t3/gate2-staging-waiver`). The 1.0.18–1.0.23 packages, runners, permission stages, evidence and the existing Nginx waiver remain byte-unchanged; installer 1.0.0 is also unchanged. No host/VPS/B16/SSH/production/staging/route/evidence access and no probe, acceptance, verifier, cleanup or install ran against real evidence.
- **Observed redacted shapes:** `calibration:child-process_vm_readv` was in `missing_bindings` with baseline `errno=0` and confined denial; the single unexplained denial was the `public-staging-next` lexical symlink name (the matrix-declared source resolving to the exact staging-next release `public/index.php`). A trial staging deployment on the same host explains why that path was reachable.
- **1.0.24 verifier (side-by-side):** a file/symlink check may bind an AppArmor DENIED record whose `name` is the check's own declared lexical path only when that path traverses a matrix-declared symlink source and the declared resolution equals the check's exact pinned `audit_path`. The ordinary exact profile/PID/operation/boot/own-window/single-use matcher is unchanged; another declared route, an undeclared path, a wrong target, a wrong PID/operation/window, or a duplicate record is refused.
- **Calibration:** a missing `calibration:child-process_vm_readv` record is lower-assurance audit coverage only when the baseline read a mapped byte (`errno=0`) and the confined call was denied; the hard `FAIL calibration` line is not emitted for that exact case. Yama/ptrace attribution is explicitly `unproven`. A baseline failure, a confined non-denial, a missing result or any other hard failure keeps the hard rejection.
- **Outcome:** both shapes produce `LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE` and exit **1** (HOLD), never `PASS`, `EVIDENCE-CONSISTENT`, `PASS_RELAXED_AUDIT` or `OWNER_WAIVED_NGINX_AUDIT`; the relaxed and Nginx-waiver paths are suppressed. The exact `--audit-coverage-ack=<matrix>:<boot>:<phase>:<profile>:<evidence>:<sorted-ids>:<ptrace-state>:<evidence-version>` payload binds the matrix, boot, phase, profile, evidence digest and all missing/lexical/unproven ids. A matching acknowledgment is printed and still returns 1.
- **Activation fallback 1.0.1:** pins package 1.0.24 and the host fingerprint, consumes a genuine HOLD/`audit-coverage` report, re-evaluates with the pinned 1.0.24 verifier, requires the exact owner acknowledgment, and records its SHA-256 and ids. The 1.0.24 matrix declares exactly one predecessor (`prior_evidence: [{package_version: "1.0.23", matrix_sha256: "<1.0.23 matrix>"}]`) so the already-preserved 1.0.23 evidence can be re-evaluated without rewriting it; prior-version evidence is **always** lower-assurance and can never be a strict PASS or `EVIDENCE-CONSISTENT`; its baseline/confined/inventory documents must carry the declared 1.0.23 matrix digest exactly, not the 1.0.24 digest. The only success outcome remains `DEPLOY_ACTIVATED`; the receipt keeps `activation_only: true`, `not_gate2_pass: true`, `gate2.gate_result: HOLD`, `per_call_apparmor_attribution: not_claimed` and adds `ptrace_attribution: unproven` / the lexical-binding count.
- **Pins:** package tree `ba9968b3b545a4fe8893d675bb771b8400d3cf70`, `SHA256SUMS` `d55825ffbf16b5b5c17dc96536553bbbc1b22d58848687048c85fcc3ceb059ab`, binding `74329c87b894bce800caab8fab3cd3664fac1986d94ce13e82cb5d16d624ec37`, matrix `1338a107ac42abeec52bd051af80f0ab1de2c68e8fb0418a35cc4b61d1bd30ac`, verifier `eec30ff22f1745cff0675dd4108eff681d579cf459e75c0f3b57486d31e67710`.
- **Validation:** new 1.0.24 verifier suite 23 passed; new installer 1.0.1 suite 7 passed; 1.0.23 verifier suite 16 passed; 1.0.22 verifier suite 17 passed; installer 1.0.0 suite 75 passed. The 1.0.24 package/README checksums verify. Offline tests do not prove live kernel/journal retention, the live host fingerprint, or that a live 1.0.24 run passes. A fresh live 1.0.24 acceptance run still needs a versioned runner/permission stage; this change is source-only, and activation fallback 1.0.1 can consume the preserved 1.0.23 evidence as lower-assurance audit coverage (or a future 1.0.24 HOLD) without rewriting it.
- **Limit / next:** Gate 2 strict PASS is unchanged and still requires a clean exact-pinned four-profile run with zero hard failures, zero unproven checks and verified fixture cleanup. No push, PR, deploy or live run was performed.

See [Gate 2 lexical symlink 1.0.24](PHP_FPM_CONFINEMENT_LEXICAL_SYMLINK_1_0_24.md).

## Update — 2026-11-29 (Production activation fallback installer 1.0.0 — source only)

- **Base:** `30b7f1ae6f2de71792423afda9bd52ea8293d9f8` (`t3/production-activation-installer`). The 1.0.18–1.0.23 packages, runners, permission stages, evidence and the existing Nginx waiver remain byte-unchanged; no host/VPS/B16/SSH/evidence access and no probe, acceptance, cleanup or install ran.
- **Decision implemented:** the Owner-approved fallback is a separate, versioned **production-activation installer**, not a Gate 2 acceptance path and not another Gate version. Its only success outcome is `DEPLOY_ACTIVATED`; a failure is `REFUSED`. It never emits `PASS`, `EVIDENCE-CONSISTENT`, `PASS_RELAXED_AUDIT` or `PASS_WITH_OWNER_NGINX_WAIVER`.
- **Artifact:** `deploy/php-fpm-confinement/production-activation/1.0.0/` (`activate-production.py`, `PINS.json`, `README.md`, `SHA256SUMS`). It pins the exact 1.0.23 package tree/`SHA256SUMS`/`binding`/matrix/tools and the host fingerprint.
- **What it does:** operates in the documented Stage-4/5/6 pre-release window (`current -> releases/wpcg-fixture`, no real production files/secrets). It validates the preserved `audit-coverage` HOLD report/evidence with the pinned 1.0.23 verifier (no probe rerun), installs exact pinned bytes/modes, reloads all four pinned profiles from the exact bytes even when already enforce-loaded, enables the production FPM unit persistently, restarts production FPM and Nginx with return-code checks, proves same-UID mapping, removes the exact 21 fixtures, then rechecks services/attachment/enforce/inventory after cleanup before writing a root-only `activation-receipt.json` with `activation_only: true` and `not_gate2_pass: true`.
- **Application scope:** the installer does **not** install the WPG application and does not claim it is present/running. The pre-release activation window accepts only the fixture release; a real release, real production file or non-fixture config before fixture removal is a Stage-4 hard stop (`real-production-app-before-activation` / `production-surface` / `production-config-before-stage7`). The receipt records `application.installed: false`, `application.present: false`, `config.state: not-yet-provisioned` and points to the separately authorized application-release stage after Stage 7. If a post-activation `--verify-only` check finds a real release/env, it records `installed: false` and requires canonical `root:33 0640` env metadata without reading values.
- **Hard stops:** non-root/host/machine-id/pin mismatch; real app release or production file before fixture removal; non-canonical real env; non-HOLD or non-audit-coverage report; profile report/evidence classification mismatch; waiver/relaxed/PASS-shaped report; any non-audit-gap verifier failure (including unexpected denial or required-deny `errno=0`); capture loss/malformed/empty/foreign-boot/stale-boot evidence; non-enforce profile or unit mismatch; incomplete/unstable inventory or unmapped UID/GID 33 peer; unexpected production path; content/link/ownership/type drift; invalid route closure; fixture mismatch; cleanup leftovers or canary socket; `daemon-reload`/enable/restart return-code failure; production FPM not enabled; FPM/Nginx not active.
- **Repair/rollback:** the tool is one-shot for activation. Initial activation may install missing pinned files or repair mode-only drift and logs it. After fixtures are removed, a second activation run is refused (`already-activated`); `--verify-only` is accepted only after fixture removal and is a read-only recheck that never repairs. Content/owner/type drift always HOLDs. A partial file install rolls back that transaction; a partial profile load unloads only newly loaded profiles; a service-touched failure keeps the running service's files/profiles and records `rollback: deferred-services-touched` plus attempted/failed units.
- **Audit gap preserved:** the receipt records the audit-coverage gap as lower assurance and `per_call_apparmor_attribution: not_claimed`. It never claims per-call AppArmor attribution and never converts the gap into a pass.
- **Validation:** `scripts/tests/production-activation-installer-1-0-0-test.py` — 75 passed. CI runs it in the pinned orchestrator/diagnostics step. Offline tests do not prove live kernel enforcement, journal retention, a real app release or a successful live activation.
- **Docs:** [Production activation fallback](PRODUCTION_ACTIVATION_FALLBACK.md).
- **Next:** independent review and exact-head CI; a separately authorized live run only after the package/evidence/route prerequisites are staged.

## Update — 2026-11-29 (Gate 2 1.0.23 owner Nginx waiver — source only)

- **Base:** PR #485 merge `ed1b306` (tree identical to `a14fc06`). The 1.0.18–1.0.22 packages, runners, permission stages, evidence and diagnostic bundles remain immutable and byte-unchanged; every 1.0.21/1.0.22 suite still passes.
- **Review blocker (recorded, not silently worked around):** the 1.0.22 `RELAXED_AUDIT_CANDIDATE` requires **zero UNPROVEN checks**. On `stg1.wpcaregrid.com` the Nginx profile always has UNPROVEN checks — its declared optional staging/legacy routes are absent and root-owned `0600` canaries (`privkey1.pem`, `/etc/ssl/private/canary.pem`, production state dirs) are DAC-masked. Those are correctly reported UNPROVEN, never PASS, so the 1.0.22 relaxed candidate is structurally unreachable and a strict Nginx PASS cannot be produced without suppressing hard checks. The 1.0.22 run `acceptance-1.0.22-post-20261129T140708Z-90ef80` (verifier rc=1, `audit-coverage`, host preflight true) matches this exactly.
- **Owner decision:** after manually reviewing the installed Nginx profile and host routing (WPG-only public web root, production PHP 8.5 socket, explicit 404 origin routes, no unclassified directives/unresolved vars, Cloudflare unchanged, no load balancer/tunnel), the reviewed Nginx profile must count as PASS for this gate on this server.
- **What 1.0.23 adds (one contract):**
  1. **Evidence side (verifier).** `OWNER_NGINX_WAIVER_CANDIDATE` is printed only for exactly `wpcaregrid-nginx`, only when at least one check is UNPROVEN, only when **every** failure is the audit-gap line, and only when **every** UNPROVEN id is one of that profile's own declared `optional` matrix checks. Identity/phase/boot, baseline reachability, confined `errno=0`, inventory, calibration, SCM/fd, `peer-signal errno=0`, unexplained denial, malformed/empty/foreign-boot/loss-marker capture and any non-optional UNPROVEN id keep it false. The verifier prints `OWNER_NGINX_WAIVER_REQUIRED=--owner-nginx-waiver=<matrix>:<boot>:<phase>:<profile>:<evidence>:<sorted-waived-ids>` and returns **rc=6 `OWNER_WAIVED_NGINX_AUDIT`** only for that exact acknowledgment; never `EVIDENCE-CONSISTENT`, never rc=0, never `PASS_RELAXED_AUDIT`.
  2. **Host side (runner).** The acknowledgment is applied automatically only when hostname `stg1.wpcaregrid.com`, SHA-256(`/etc/machine-id`) `23d9cc18…cd310`, SHA-256(`/etc/apparmor.d/wpcaregrid-nginx`) `ca652813…d177f` and the loaded `wpcaregrid-nginx (enforce)` state all match. Any mismatch is fail-closed (ordinary HOLD/UNPROVEN, no cleanup).
  3. **Reporting.** Per profile `status: OWNER_NGINX_WAIVER`, `verifier_rc: 6`, `failure_code: none` plus a nested `owner_waiver` object; overall `gate_result = PASS_WITH_OWNER_NGINX_WAIVER`, `owner_nginx_waiver`, `waived_profiles`, `strict_pass_profiles`; evidence file `nginx-owner-waiver.json` (0600); bridge schema enforces the same shape. Cleanup is allowed only with the waived Nginx profile plus three strict PASS.
- **Unchanged:** every other profile keeps exact 1.0.22 strict/relaxed semantics (no waiver path), the 1.0.22 relaxed-audit ack path is unchanged, the AppArmor policy/probe/fixtures/matrix checks are untouched, and no policy file was edited.
- **Pins:** package tree `584aa19216c7506e0bf847449b4a5191c1b6bb6c`, `SHA256SUMS` `f0ff7589afc684838e8f6d6358937dfa45d60985d13ccf1e5ecb5a856fb48b5d`, binding `ee6686b01bca6162fc03b2f2ce42ed48f9025e1e17fee890a7ce92648b1da571`, matrix `20fd8e1bacbd665442ef28b563dc3b8fe7090b22e33002ffd72c0a1952cd9181`, verifier `77737da4b6ca4bd4052808613e5bf3adcd3740348415e442e82b836891ba917e`; runner tree `578fd7fe94c996d1bcf0c5df991d3ead6984924e`, runner `SHA256SUMS` `498fca1a64253f1a9bf0373f5594c09499da6a00abd16cff0e9e49534e78edc9`; permission stage `SHA256SUMS` `6d5499e3cd3a46d16941aee572a47bd870d1604c9fa96356a8c13fab92588deb`.
- **Validation:** 1.0.23 verifier 16 passed; 1.0.23 runner/bridge integrity 23 passed; permission-normalize 1.0.23 10 passed. 1.0.22 suites (17/18/10) and 1.0.21 suites rerun green. CI compile loop and test list include 1.0.23.
- **Limit / next:** offline tests do not prove live kernel/journal retention or that the host fingerprint is unchanged at run time (a mismatch fails closed). A waived run is lower assurance and must never be reported as a strict Gate 2 PASS. Source only: no host/evidence/probe/acceptance/cleanup/install run, no PR, no deploy.

See [Gate 2 owner Nginx waiver 1.0.23](PHP_FPM_CONFINEMENT_OWNER_NGINX_WAIVER_1_0_23.md).

## Update — 2026-11-29 (Gate 2 1.0.22 owner-relaxed audit, self-repair, collect-all — source only)

- **Base:** merged `867e478cf5f02980674a3ab41e7b9f0fa800d504` (PR #484). The 1.0.18–1.0.21 packages, runners, evidence and diagnostic bundles remain immutable. The 1.0.21 strict path is unchanged and its suites rerun green.
- **Decision (Owner):** relax the repeated nginx-only Gate 2 HOLD with a narrow, versioned, opt-in, lower-assurance outcome — not a blanket binding relaxation. Implement it with DeepSeek; do not stop for per-relaxation approval.
- **What 1.0.22 changes (side-by-side):**
  1. **Owner-relaxed audit.** When the *only* verifier failures are denied calls whose exact AppArmor DENIED record is absent from a complete, loss-free capture envelope, with zero UNPROVEN checks, the 1.0.22 verifier reports `RELAXED_AUDIT_CANDIDATE` (exit 4) instead of `REJECTED`. It becomes `PASS_RELAXED_AUDIT` (exit 5, never `EVIDENCE-CONSISTENT`) only with an exact owner acknowledgment `--relaxed-audit-ack=<matrix-sha>:<boot>:<phase>:<profile>:<evidence-sha>:<sorted-missing-ids>` bound to the exact run/evidence. Hard conditions (identity/boot/profile, baseline reachability, confined errno, inventory, calibration, SCM, `peer-signal errno=0`, unexplained denial, malformed/empty/foreign-boot/loss-marker capture) can never relax.
  2. **Bounded self-repair.** The runner normalizes the sender version directory to root:root 0755 even when the sender exists, installs exact pinned sender bytes when missing, and repairs mode-only file drift to 0644; wrong content/link/owner → HOLD. It records and rechecks each repair. Exact package/runner mode normalization is the separate `permission-normalize/1.0.22/` stage. Never retries probes/acceptance, never reclassifies audit evidence.
  3. **Collect-all diagnostics.** Preflight accumulates redacted `{code, blocking, detail}` findings across all prerequisites before gating, writes `preflight-findings.json`, and surfaces them in the report. Runtime continues past unproven/relaxed candidates only; hard HOLD stops. Cleanup remains strict-PASS-only.
- **Pins:** package tree `2b5b0f8cc24fe614b4c1e6546a00c2af4b8b68e3`, `SHA256SUMS` `939dce818eb11f0cbb50dcefe44cdc05236e396e28da68766660616b78acab76`, binding `186347060ac83e99f62d7ab64edf1aa70bca4fd5d3a22cb6a5b8f1c083e01b10`, matrix `d5ebad154cb94b774a1674d547a2a426b08477f7ebbb95708d2b0f4c7a453083`, verifier `47e5c21a0ab733513b8ae25293d17f07b664b42e13f4b4a915333d5a07ba62e9`; runner tree `baf66c8f01aa10d2765794ef27078bb8c4c275b3`; permission-stage `SHA256SUMS` `4e50923c55905ae236c4688db134b843231fa38c5b8092e24e9ad5cfda6e3402`.
- **Validation:** 1.0.22 verifier 17 passed; 1.0.22 runner integrity 18 passed; permission-normalize 1.0.22 10 passed. Existing 1.0.21 suites (25/11/13) rerun unchanged. CI compile loop and test list now include 1.0.22.
- **Residual risk / remaining Owner decision:** the relaxed path records that probe-level denial errno was observed while exact per-call AppArmor attribution could not be proven from the retained journal; the host's journal/audit retention remains the underlying operational gap. A relaxed result is lower assurance and is **not** a Gate 2 strict PASS. No host/evidence/probe/acceptance/cleanup/install was run.
- **Owner 8-hour window / fallback:** if no acceptable reviewed/tested Gate 2 result is ready within the window, the fallback is a separate, narrowly scoped production-activation installer (distinct from Gate 2 PASS, with hard stops for critical security/availability failures). See the concise fallback handoff at the end of this entry.

See [Gate 2 owner-relaxed audit 1.0.22](PHP_FPM_CONFINEMENT_AUDIT_RELAXED_1_0_22.md).

## Update — 2026-11-29 (Gate 2 1.0.21 audit coverage + post-install permission normalization — source only)

- **Base:** merged `claude/ecstatic-wozniak-oemyuf` at `8ff490dc480b12b227cd5ecb81ae739ea242445a` (PR #483). The 1.0.18, 1.0.19 and 1.0.20 packages, runners, evidence and diagnostic bundles remain immutable.
- **Observed diagnostic (redacted, not a verdict):** run `acceptance-1.0.20-post-20261129T074704Z-213480` had `acceptance_verdict=NOT_RUN`; the Nginx verifier was `REJECTED` with `fail_count=37` — 34 `AUDIT_BINDING_MISSING`, `CALIBRATION_FAILURE`, `SCM_AUDIT_BINDING_MISSING`, one `UNEXPECTED_DENIAL`. The capture envelope was valid, windows were separated, but only 7 `DENIED` records were retained. This is consistent with a capture/emission completeness gap; the root cause is not established.
- **What 1.0.21 changes:** side-by-side package 1.0.21 keeps every matcher, calibration, SCM, hard-denial, unproven/ACK, window and cleanup rule unchanged. It adds `loss_marker_count` and a hard failure for kernel/audit record-loss markers, plus one explicit `audit-coverage` aggregate cause when denied calls outnumber retained probe-profile records. Runner 1.0.21 captures `_TRANSPORT=kernel + _TRANSPORT=audit` in one pass and maps the aggregate cause to HOLD `audit-coverage`. A code-only change does not claim to make the 1.0.20 rc=1 run pass; the missing records cannot be fabricated.
- **Permission normalization:** new root-only stage `deploy/php-fpm-confinement/permission-normalize/1.0.21/`. It verifies the exact package/runner file and directory set, real types, root ownership, single links, content SHA-256 pins and a safe parent chain, then repairs only the Git-pinned mode bits, recomputes the Git tree and verifies every checksum. A preflight mismatch refuses before any chmod; an OS-level failure during chmod or post-repair validation may leave earlier exact mode corrections in place, but writes no success report and the runner holds. Its root-only `0600` report binds both current trees; runner 1.0.21 refuses preflight/probes without it.
- **Pins:** package tree `6a8847063001f32fb35580ac8a93fb494f8dd62a`, `SHA256SUMS` `30a04542f7047f14258a01046c5576d47551ae94f23b58326c511ea9cb0d306d`, binding `6ca9d370799fc995df9f23420e0cd477cd55394da0712304e1f88293079b9e57`, matrix `60b19c05c0e28d4ca419bf4a00b74fe38d6281b7efa02401ee82d58a96fdb06f`, verifier `09f794416be3bae548316c47a24d231b38554c69bd83045f69bdf798d356ad47`. Runner bundle tree `06fe951963d2d4756494c3c51262c4ecc5e0f497`; permission-stage `SHA256SUMS` `8798c9c968d9027677539ed591f019b51df0088705862bf9b0b682735722d01f`.
- **Validation:** 1.0.21 verifier 25 passed; 1.0.21 runner integrity 11 passed; permission-normalize 13 passed. The runner accepts only exact pinned directory repairs and handles four-digit pre-repair modes (including special bits); regression cases cover special-bit removal, duplicate repairs and wrong target modes. Existing 1.0.20/1.0.19/1.0.18 suites rerun unchanged. No acceptance, verifier-only or diagnostic run was performed.
- **Limit:** offline tests do not prove live kernel/journal retention or that a future 1.0.21 run passes. If `audit-coverage` fires, inspect the host journal/audit pipeline (`journalctl --disk-usage`, `auditctl -s`, `/sys/module/apparmor/parameters/audit`, whether auditd or journald consumes audit records, effective rate limits) on a separately authorized read-only basis. Gate 2 remains **HOLD** until a fresh exact-pinned four-profile run has zero hard failures, zero unproven checks and verified cleanup.
- **Host status:** source-only. No host, VPS, B16, SSH, root, production or evidence access; no probe, acceptance, verifier, cleanup, install or policy change.

See [Gate 2 audit coverage 1.0.21](PHP_FPM_CONFINEMENT_AUDIT_COVERAGE_1_0_21.md).

## Update — 2026-11-29 (Gate 2 1.0.20 live attempt — HOLD; diagnostic in progress)

- **Source:** merged PR #482 at `008de5668756f140eba66b7c5640cec0e6405ac5`; 1.0.20 package/runner staged side-by-side and pins verified on `stg1.wpcaregrid.com`.
- **Live attempt:** one authorized full-run invocation created `acceptance-1.0.20-post-20261129T074704Z-213480`. Nginx baseline/confined and inventory commands returned rc=0; the verifier returned rc=1 (`HOLD`, failure_code `verifier`). The runner stopped at Nginx, correctly skipped fixture cleanup, and reported `overall_pass=false`. No other profile ran. Gate 2 and production closure remain **HOLD**.
- **Next:** build, test, and independently review a one-run read-only diagnostic pinned to this exact evidence and the 1.0.20 verifier, then make only justified versioned fixes. No acceptance/verifier rerun or cleanup until that review and source/CI cycle is complete.
- **Host/evidence boundary:** no old run evidence was read. The new run's evidence has not yet been opened; the diagnostic package is source-only until CI/review and a separate root one-shot invocation.
- **Diagnostic implementation:** added `diagnostics/1.0.20-post-v1` with the run-specific evidence allowlist, six package file pins, exact capture-sidecar validation, redacted verifier-output summary and watchdog schema. Local validation: diagnostic 54 passed, watchdog 13 passed; exact-head CI and independent review pending. Existing local `storage/delivery/` artifacts were left untouched and excluded via `.git/info/exclude`; they are not part of the branch.

## Update — 2026-11-29 (Gate 2 audit-capture provenance, package 1.0.20 — source only)

- **Base:** 1.0.19 (`e7760c7`, follow-ups `b4601fd`, `da721b9`, `9e80b2b`, `d75b2e0`). The 1.0.18 and 1.0.19 packages, runners, evidence and diagnostic bundles are untouched and remain immutable.
- **Why:** source review shows the 1.0.19 runner captures kernel audit with `journalctl` and checks only its exit status; the capture has no bound provenance metadata. Missing expected records already fail their checks, but unexpected records that were never captured cannot be noticed.
- **Change:** side-by-side package 1.0.20 adds a root-only `0600` `<profile>-audit-meta.json` binding the audit file SHA-256, requested boot/window, `journalctl` return code, capture time and redacted counts. The verifier requires the exact sidecar schema, rejects inconsistent `complete`/`reason_codes`, and includes the exact sidecar bytes in the evidence digest used by any unproven acknowledgment. `complete: true` means observable sidecar checks passed; it does not prove every kernel/journal event was retained. Missing required events still fail per-check. EPS/windows, expected checks, targets, unproven/ACK rules and AppArmor policy are unchanged.
- **Validation:** 1.0.20 verifier suite 19 passed; runner continuation/capture suite 13 passed; runner integrity suite 6 passed; 1.0.19 verifier 26 tests total (25 passed, 1 environment-gated skip; unchanged package). Package and runner pins are regenerated after review fixes.
- **Limit:** this does not claim to explain the existing 1.0.19 HOLD. The redacted counters from that run are unavailable here; capture loss remains a hypothesis, not a diagnosis. `journalctl` cannot recover records never written or already rotated away.
- **Host status:** source-only. No SSH, host, VPS, B16, production or evidence access; no probe, acceptance, verifier, cleanup, install or policy change. Gate 2 remains **HOLD**.

See [Gate 2 audit-capture 1.0.20](PHP_FPM_CONFINEMENT_AUDIT_CAPTURE_1_0_20.md).

## Update — 2026-11-28 (Gate 2 audit-window isolation, package 1.0.19 — source only)

- **Base:** 1.0.18 merged in PR #479 (`5ec8c60`). The earlier 1.0.18 post run hard-rejected the Nginx profile; later profiles did not run. The bounded diagnostic and static source review identified a same-window calibration matcher priority hazard.
- **Change:** side-by-side 1.0.19 prefers the exact child-maps `open` record before the generic `ptrace` fallback and adds a 12 ms gap after every measured probe call, including the last (audit windows use ±5 ms). The verifier requirements are unchanged. AppArmor policy, service/runtime files, fixtures, 1.0.18 package and evidence are untouched.
- **Validation:** regression tests cover overlapping maps/ptrace records, preserving the ptrace record for the next check, and insertion of the call gap after result recording. Package and runner hashes are regenerated and targeted local suites pass. DeepSeek's first exact-head review found no blockers and identified a stale README tree hash; the corrected pins and explicit trailing-gap coverage passed the second review. Documentation/test-polish updates from that review are in this follow-up; new-head CI and re-review are pending.
- **Host status:** source-only. No new host/evidence read, probe, acceptance, verifier, cleanup or policy change. Gate 2 remains **HOLD**; 1.0.19 needs exact-head CI and independent review before any separately authorized live run.

See [Gate 2 audit-correlation 1.0.19](PHP_FPM_CONFINEMENT_AUDIT_CORRELATION_1_0_19.md).

## Update — 2026-11-28 (Gate 2 fast-track 1.0.18 — source only, review/CI pending)

- **Source commit:** `b6f7722c4589f712611b7b16052b245324bd7dda` on `codex/gate2-fast-verifier-finalization`, based on protected primary `cb3c4c380eca90093eeffaa09fac73a920543999`. Draft PR #478 is open; this status note is a docs-only follow-up to the code commit.
- **What:** side-by-side 1.0.18 keeps 1.0.17 unchanged, adds exact bare and `unconfined//&<profile>` cross-peer signal denials including `exists`, and binds the `kill(pid, 0)` verifier result only to AppArmor audit records with `signal=exists` and `requested_mask=send`. Signal-zero success remains a hard failure.
- **Faster collection without relaxing acceptance:** the 1.0.18 post runner continues to later profiles only when a verifier returns rc=3 (unproven), records overall HOLD, and skips fixture cleanup. Hard failures still stop immediately. Gate 2 PASS still requires all four verifier results at rc=0, zero unproven IDs, and successful fixture cleanup/empty-state verification.
- **Validation:** 1.0.18 verifier 24 passed / 1 environment-gated skip; 1.0.17 verifier 21 passed; new runner lifecycle 5 passed and integrity 7 passed; v5 diagnostic/watchdog 47/13 passed. Package and runner checksums pass. Initial exact-head CI exposed a test assertion that double-prefixed stacked labels; fixed in the follow-up. Exact CI and independent review on the updated head remain pending. AppArmor compilation passed on the initial head in CI; the updated head has not yet completed CI.
- **Host status:** source-only. No profile was installed or loaded, and no staging, probe, acceptance, verifier, cleanup, or production route/runtime action ran. Gate 2 remains HOLD. The next gate is exact-head CI and independent review, then separate Owner-authorized live bare/stacked signal regression before any full acceptance run.

## Update — 2026-11-17 (GO-20: production helper 2.1.5 binds confinement package 1.0.6, PHP 8.5 — source only, review pending)

- **Base:** protected primary `567b03eaf3f52274df9f7bbb940c0bc106cc602a` (merged confinement package 1.0.6, PR #421). Branch `go20/helper-2-1-5`. Source only: nothing installed, loaded, enabled or deployed; no host, service, database, sudoers or credential change.
- **Decision (Owner):** production runs PHP 8.5 (`wpcaregrid-production-php8.5-fpm.service`, `/etc/php/8.5/fpm-wpcaregrid-production/`, `/run/php/wpcaregrid-production-php8.5-fpm.sock`, `/usr/bin/php8.5`). Helper 2.1.4 is immutable and already installed on the host; it stays bound to package 1.0.5 (PHP 8.4).
- **What:** new immutable successor helper **2.1.5** (`scripts/wpcaregrid-deploy-production-priv-2_1_5.py`, `deployment_backend_v2_1_5.py`, `deployment_environment_contract_2_1_5.py`, `production_deploy_controller_2_1_5.py`, `install_production_helper_2_1_5.py`, manifest `deploy/release-manifests/production-deployment-helper-2.1.5.json`, `docs/PRODUCTION_HELPER_INSTALL_2_1_5.md`). Only PHP 8.5 changes: schema-3 pin of package 1.0.6 (`SHA256SUMS` `bf6e734e…0a5e18`, tree `6d239b64…6804df`, 17 files, 7 service + 2 transient roles, binding digest `c349684665ac8a563d9b948dd4a03bc63ecd3e06e396fcd34daf5894ca33df4d`), production unit/pool/socket names, policy `php_version` `8.5`, `/usr/sbin/php-fpm8.5`, the three exact argv under `/usr/bin/php8.5`, 2.1.5 paths and inbox. `deployment_transaction_v2.py` and `release_review_policy_v3_1.py` are reused unchanged by hash.
- **Installer:** installs alongside the installed 2.1.4: it never treats 2.1.3/2.1.4 paths as legacy conflicts, never touches them, creates its own disabled `production-v2.1.5.json`, refuses any pre-existing or partial 2.1.5 state (no overwrite, no repair) and verifies a complete one read-only (`NO_OP`). Legacy refusals (2.0.0, 2.1.0–2.1.2), Phase B/credential absence, no sudoers and the deploy staging-grant checks are unchanged.
- **Preserved:** root-console only, no sudoers, `deploy` untrusted transfer-only, atomic no-overwrite publication, verified receipts, Phase B disabled, unix-only DB socket `/run/mysqld/wpcaregrid-production.sock`, production jobs fence, same-UID peer gate (class = AppArmor label + systemd unit, never the shared `php-fpm8.5` executable), release admission (latest protected primary, CI, V3.1 records).
- **Docs:** `docs/PRODUCTION_MARKETING_RELEASE_RUNBOOK.md` now states the PHP 8.5 baseline (two lines). `docs/PHP_FPM_CONFINEMENT_GO20_PHP85.md` is frozen by its own test and still says "not bound by any helper"; this change binds 1.0.6 only in 2.1.5's source.
- **Validation:** `production-helper-2-1-3-test.py`, `-2-1-4-test.py`, `-2-1-4-full-test.py`, `root-console-parent-dirs-2-1-4-test.py`, `php-fpm-confinement-test.py` and the new `production-helper-2-1-5-test.py`, `-full-test.py` (135 inherited cases re-run with PHP 8.5 identities), `-coexistence-test.py` (real package pin, PHP 8.5 identities, alongside-2.1.4 install, frozen predecessors) all pass; CI runs the new tests. Kernel enforcement and real-host behaviour remain unproven by source tests.
- **Next / blockers:** independent QA/AppSec on this PR, Owner GO to install 2.1.5 beside 2.1.4, package 1.0.6 staged cutover and live acceptance, an approved schema-2 production policy; retiring 2.1.4 is a separate Owner decision.

## Update — 2026-11-17 (GO-20.1: restore v2/v3 source compatibility with Production G1 — source only, draft)

- **Base:** `567b03eaf3f52274df9f7bbb940c0bc106cc602a`. Source and synthetic tests only; no host, service, database, network or credential was touched. **Production database recovery remains HOLD / NO-GO.**
- **What:** restore v2/v3 could not work with the G1 instances (hard-coded source schema `wpcaregrid`; destination policy only accepted a disposable container; equal host/environment refused although both G1 instances share one VPS). Minimal, backward-compatible change: (a) explicit source-schema allowlist `{wpcaregrid, wpcg_prod_main}` threaded through the dump-header regexes, audit and manifest validators (default unchanged); (b) second destination isolation kind `g1_systemd_restore_instance` validated against the constants in `scripts/production_g1_mysql_contract.py` (unit, port 3309, datadir, socket), with the source pinned to production port 3308; (c) host/environment equality relaxed for that kind only, replaced by distinct server UUIDs, ports and datadirs and a distinct receipt separation shape. The container kind and its rules are unchanged. Details: [AUTHENTICATED_RESTORE_GO14.md](AUTHENTICATED_RESTORE_GO14.md) (GO-20.1 section).
- **AppSec hardening (independent AppSec passed with findings 1–4, fixed):** (1) the G1 destination and the `wpcg_prod_main` source identity queries now read `@@GLOBAL.port/datadir/socket` and refuse unless they equal the contract values; the observed values are recorded (capture `source.endpoint`, v2 `destination_endpoint`, receipt `separation.source_observed/destination_observed`) and verified; (2) the G1 kind requires equal `host_id`/`environment_id` (container kind still requires different); (3) the contract loader catches any exception and refuses `G1_CONTRACT_UNAVAILABLE`, pops the half-loaded module, checks field types; (4) dump-header schema token is case-exact for the allowlisted names.
- **Fail-closed gate kept:** `production_admission.state` stays hardcoded `HOLD`; the three real-host attestations (`mysqldump_endpoint_instance_identity`, `application_connection_identity`, `candidate_migration_bytes_execution`) remain explicit HOLD items and are not satisfied by this change.
- **Validation:** `scripts/tests/restore-v3-g1-compatibility-test.py` (new, CI-wired) — 18 passed; existing `isolated-staging-restore-test.py` 12, `isolated-staging-restore-v2-test.py` 26, `authenticated-restore-v3-test.py` 38 and `production-g1-mysql-contract-test.py` pass unchanged.
- **Known limits:** no real mysqldump/import/grant was exercised; the same-VPS separation is configuration-level evidence, not proof of OS-level isolation. Exact-head QA/AppSec and required CI remain gates.

## Update — 2026-11-17 (GO-20: confinement package 1.0.6, production on PHP 8.5 — source only, review pending)

- **Decision (Owner):** production runs PHP 8.5 in a dedicated FPM service `wpcaregrid-production-php8.5-fpm.service`; legacy staging stays PHP 8.4 (`php8.4-fpm.service`), staging-next stays PHP 8.5 (`php8.5-fpm.service`); PHP 8.4 is not removed; no new Linux user/group/FPM UID (`www-data` 33/33 under the confinement model).
- **What:** new immutable successor `deploy/php-fpm-confinement/1.0.6/` (1.0.0–1.0.5 untouched and pinned by git tree id): own FPM master config/pool under `/etc/php/8.5/fpm-wpcaregrid-production/`, socket `/run/php/wpcaregrid-production-php8.5-fpm.sock`, production profile (`/usr/sbin/php-fpm8.5`, bound only to the production unit; packaged `/etc/php/8.5/fpm/pool.d` and `php-fpm.conf` denied), production CLI profiles on `/usr/bin/php8.5`. Because production and staging-next now share `php-fpm8.5`, the verifier derives classes only from (label, unit) and pool/socket paths and refuses an ambiguous matrix. Details and frozen tree ids: [PHP_FPM_CONFINEMENT_GO20_PHP85.md](PHP_FPM_CONFINEMENT_GO20_PHP85.md).
- **Pins for the helper successor:** package git tree `6d239b64d5637971bf28ec7a2de6d7a5686804df`; `SHA256SUMS` SHA-256 `bf6e734ef0489c34006862c706a6d0fc59d62b8c18b00bbe04a276512c0a5e18`. Helper 2.1.4 and its contract are untouched and stay bound to 1.0.5; a separate helper 2.1.5 will bind 1.0.6. Not bound by any helper yet.
- **Validation:** `scripts/tests/php-fpm-confinement-test.py` covers 1.0.6 and pins 1.0.0–1.0.5 immutably; real `apparmor_parser` compile runs only in CI (compile-only step added: `apparmor_parser -Q -K -I <dir> <profile>`). Phase B stays disabled; MySQL socket contract unchanged. No host or service touched.

## Update — 2026-11-17 (GO-14 Workstream A: bind merged package 1.0.5 — source only, review pending)

- **Base:** protected primary `04a8e10711e0a24bf5b85a258764c99ec3f878bd` plus the merged GO-13 history. Source only: nothing installed, loaded, enabled or deployed; no host, service, database, sudoers or credential change.
- **What:** the merged Workstream B package `deploy/php-fpm-confinement/1.0.5/` is now bound by the 2.1.3 helper instead of the former unset pin. `CONFINEMENT_SCHEMA` is 3: `ConfinementPin(package_version, sha256sums_sha256, package_tree, file_sha256)` pins 1.0.5, its `SHA256SUMS` digest `b1ce309c…f469c`, its Git tree object `e8e59b76…c374b`, the exact seventeen installed files, the seven service roles and the two transient CLI roles (`production-deploy-cli`, `production-build-cli`). The canonical binding digest `0c189479…7cee0` is carried by the contract, manifest, controller and installer, and written into the installer receipt.
- **Split CLI profiles:** application PHP run by the helper is limited to three exact command lines. The read-only runtime probe runs under `wpcaregrid-php-cli-production-deploy` (MySQL Unix socket only); `artisan package:discover` and `artisan config:cache` run under `wpcaregrid-php-cli-production-build` (no network or socket). The Phase B migration runner is not listed under either class and now refuses as `deploy_cli_command_not_allowed`; Phase B stays disabled.
- **Unchanged invariants:** no-cron model, the seventh legacy scheduler role, the deploy transfer-only identity and its staging grant, Unix MySQL production socket, production jobs fence, root-console-only privilege, deploy transfer only and no production sudoers rule. Historical 2.1.2 and staging helpers are untouched.
- **Install recovery:** a non-pristine install still refuses and never repairs; the refusal now carries a read-only advisory `partial_installation_detected;RECOVERY=<code>` (`REMOVE_STALE_INBOX`, `REINSTALL_AFTER_MANUAL_CLEANUP`, `MANUAL_QUARANTINE`, `MANUAL_REVIEW`).
- **Validation:** `scripts/tests/production-helper-2-1-3-test.py` — 135 passed, 1 skipped; `scripts/tests/php-fpm-confinement-test.py` — 214 passed, 1 skipped (no local `apparmor_parser`); `py_compile`, CI supply-chain and deploy-privilege policies, release-review V3, artifact consistency and `git diff --check` pass. Independent exact-head QA/AppSec, required CI, live AppArmor/acceptance and an Owner install GO remain gates.

## Update — 2026-11-17 (GO-15 Workstream B: authenticated recovery receipts remain clone-only until runtime attestation)


- **Base:** `04a8e10711e0a24bf5b85a258764c99ec3f878bd`. Source and synthetic tests only; no host, database, staging or production privilege was touched. **Production database recovery remains HOLD / NO-GO; this is not live recovery readiness.**
- **What:** `scripts/authenticated-restore-v3.py` extends the v2 isolated restore (imported, not copied) with an HMAC-authenticated capture record (source application SHA or explicit pre-bootstrap state, source schema, server-UUID hash, authenticated backup account, capture interval, archive hash), a secret-safe config recovery reference, a restore wrapper that chains an authenticated receipt to the v2 receipt and proves source/destination UUID, environment, host and schema separation, and a migration-rehearsal receipt for a clone (candidate migration inventory, checkpoints, pinned Phase 2B pair, six triggers/definer, three separate account identities, baseline-unchanged proof, durable clone-keyed HOLD). The candidate Git store rejects remote/config fetch paths, re-hashes consumed commit/tree/blob objects, and rejects hardlinks. Offline PASS verification refuses while a clone HOLD exists. Capture defaults allow only matching backup-account credentials; release links must point directly to their immutable release. Contract and limits: [AUTHENTICATED_RESTORE_GO14.md](AUTHENTICATED_RESTORE_GO14.md). `isolated-staging-restore-v2.py` gained shared read-only observation helpers and constrained dump framing/SQL-mode validation.
- **Fail-closed production gate:** every v3 migration receipt now carries `production_admission.state=HOLD`; the verifier requires that exact value, and the CLI says `VALID_CLONE_REHEARSAL_ONLY`. It lists three required runtime records: mysqldump endpoint-to-instance identity plus real capture/restore; actual app-credential `CURRENT_USER()/DATABASE()/@@server_uuid`; and root-controlled execution of the exact candidate migration bytes with per-migration receipts. This v3 source has no ready override.
- **Validation:** `scripts/tests/authenticated-restore-v3-test.py` — 35 passed; v2 restore tests 24 passed; Phase2B DBA controller 13 passed; compile and diff checks pass. MySQL is faked in-process: no real mysqldump, import, grants or `SHOW GRANTS` output was exercised.
- **Known limits:** HMAC is symmetric, same trust domain. v2's disposable-container destination and `wpcaregrid` source-schema constraints are unchanged (the production G1 service is not supported); clean-bootstrap rehearsal, backup-account least-privilege grants, key custody, RPO/RTO and production pause/resume remain open. PR #417 must rebase on the merged helper SHA and receive new exact-head QA/AppSec, V3 and CI before merge.

## Update — 2026-11-17 (GO-13 post-merge CI and squash-history correction)

- **Primary:** PR #415 merged at `37eefe29e694be434dff2dc70d80cfb221c9903b`; its seven required PR-head checks and exact-head QA/AppSec passed, and the V3 records/report artifacts were verified in the actual #174 ledger.
- **Post-merge CI:** run `44025491945` on that exact merge SHA failed in Quality at the GO-13 confinement artifact test. Root cause: the test required the frozen package source commits to remain ancestors of HEAD, but the protected squash merge preserves the package tree bytes and removes those intermediate commits from primary history.
- **Correction in progress:** the frozen Git tree IDs remain the required immutable pins; available provenance commit objects are compared when present without requiring ancestry. The CI Git-checkout requirement remains. On the merge-SHA checkout, the focused package immutability suite passed 6/6 and the full confinement suite passed 214 tests with one local AppArmor-parser skip. A protected follow-up PR is required before post-merge CI can be green.

## Update — 2026-11-17 (GO-13 Workstream B: confinement package 1.0.5 — source, review pending)

- **Status:** 1.0.5 is a new immutable successor under `deploy/php-fpm-confinement/1.0.5/`; 1.0.4 and earlier package bytes remain unchanged. It is not yet independently reviewed, merged, installed or kernel-validated.
- **AppSec corrections:** production CLI permissions are split. `wpcaregrid-php-cli-production-deploy` is read-only and can connect only to the fixed production MySQL Unix socket for the runtime identity probe; `wpcaregrid-php-cli-production-build` runs only `package:discover` and `config:cache`, with cache/storage writes but no network or socket permissions. Network denial audit evidence now binds family, socket type and action; collector stability includes GIDs and supplementary groups; verifier CLI arity and runbook continuation syntax have regression coverage.
- **Validation:** `scripts/tests/php-fpm-confinement-test.py` — 214 passed, 1 skipped because local `apparmor_parser` is unavailable. `SHA256SUMS` has 28 entries; its SHA-256 is `a1832c21e60553d4c9876e6392427e008e6dfdcfe9583711068d3906e97eb6e5`. Parser compilation, required CI and independent exact-head QA/AppSec remain gates. No host or service was touched.

## Follow-up — 2026-11-17 (GO-13 Workstream B: rollback and acceptance ordering)

- **Corrections:** rollback now refuses if either the production deploy CLI or build CLI is running, checks both profiles before rollback mutates the host, between every peer restart, and immediately before removing profiles. The runbook separates profile acceptance, fixture removal, real credential provisioning plus exact MySQL server-UUID verification, and public route activation into distinct stages; the route stays closed during the database identity probe.
- **Validation:** `scripts/tests/php-fpm-confinement-test.py` — 214 passed, 1 skipped because local `apparmor_parser` is unavailable. `SHA256SUMS` has 28 entries and hashes to `b1ce309cd58c0b19f25091365e875f01b45853762bad4ca3458726c0662f469c`; all listed package files verify. Independent exact-head QA/AppSec and required CI remain pending. No host or service was touched.

## Historical update — 2026-11-17 (GO-13 Workstream B: 1.0.4 acceptance-tool correction — superseded)

- **Status:** immutable package 1.0.4 is preserved as historical source; 1.0.5 supersedes it. The 1.0.4 acceptance-tool details below describe that predecessor, not the current package.
- **Correction:** the sibling-socket check now requires a root-run, harmless listener to return the exact canary banner in the unconfined baseline, and an AppArmor-correlated denial in the confined run. `ECONNREFUSED`, missing or wrong listener is a failure. The probe explicitly exercises `SOCK_RAW` creation for unix and netlink; the deploy profile denies both.
- **Next gates:** finish package hashes and runbook/test consistency, real-parser CI, independent exact-head Integration QA and AppSec. No host changes are authorized by this source preparation.

## Update — 2026-11-16 (GO-13 Workstream B: PHP-FPM confinement for the shared `www-data` UID — source only, AppSec fixes)

- **Base:** `fa13359d8277cd3448bc43c471d3ec53e31cdc34`. Source only: nothing installed or loaded, no host, service, Nginx, helper or credential change; no PR, merge or push.
- **What:** versioned artifacts under `deploy/php-fpm-confinement/1.0.3/` (1.0.1 and 1.0.2 are frozen, pinned by Git tree object id; never installed): AppArmor allowlist profiles for the production pool, `php8.5-fpm.service`, nginx, the staging job tree and the production deploy CLI (`wpcaregrid-php-cli-production-deploy`, selected only by `aa-exec`; **no TCP**, one unix STREAM connect to exactly `/run/mysqld/wpcaregrid-production.sock`, Phase B disabled and not authorized), a deny-overlay for the shared `php8.4-fpm.service`, a dedicated production unit, drop-ins, production-only FPM config, `SHA256SUMS`, `binding.json` and a live acceptance kit. Runbook: [PHP_FPM_CONFINEMENT_GO13.md](PHP_FPM_CONFINEMENT_GO13.md). Test: `scripts/tests/php-fpm-confinement-test.py` (in CI; real `apparmor_parser`, git identity and history required there). The socket path is a source default taken from the production G1 contract and has not been checked on the host: a different host path fails closed.
- **AppSec fixes:** (1) staged order and rollback now follow Invariant I (all same-UID peers enforce-attached and live-accepted before production secrets or routing; rollback fences production first); (2) drop-ins are staged outside unit search paths and installed only in their own stage; (3) a guard separates probe-profile grants from tested denials (`exec-python` is tested on the original profile); (4) denial counts only with a DAC-equivalent canary fixture, an unconfined baseline, a correlated AppArmor DENIED audit record and a complete same-UID peer inventory; (5) fd 0 is actually read, `/proc/<peer>/{fd,root,cwd,exe}` are probed, ptrace/`process_vm_readv` are calibrated on a descendant, `SCM_RIGHTS` transfer and abstract sockets are exercised, incomplete inventory fails.
- **Identity contract:** the canonical `deployment_environment_contract_2_1_3.py` (production-only, schema 3) lives on workstream A's branch; this branch carries no copy and pins no contract module. It binds the package through `SHA256SUMS` and `binding.json`. The original `scripts/deployment_environment_contract.py` stays unchanged.
- **Not proven by source tests:** kernel enforcement, audit record formats, external abstractions, descriptor behavior at `execve`, mount-namespace behavior, FPM/helper compatibility. Live acceptance in the runbook is required before any claim.
- **Same-UID peer classes:** every process holding uid, gid or supplementary group 33, and every service master, must map to one permitted class: the three FPM profiles, `wpcaregrid-nginx`, or `wpcaregrid-php-cli-staging` (Supervisor tree, staging-next and legacy staging scheduler units). There is no cron/sh exception: www-data cron and at jobs are not permitted (the legacy scheduler moves to a unit). Production queue workers/scheduler are fenced (masked units, no autostarting program, markers). The acceptance gate is split into a pre-production phase (production absent, no real production file) and a post-start phase. Rollback fences every uid/gid-33-readable production path (config caches and logs included) before any peer is unconfined; the order is fault-tested. Host command/path assumptions still need complain-mode confirmation.
## Update — 2026-11-16 (GO-13 Workstream A: production helper 2.1.3, root-console + confinement-bound — source only)

- **Base:** protected primary `fa13359d8277cd3448bc43c471d3ec53e31cdc34`. Source only: nothing installed, no host/database/service access, no merge, no PR.
- **What:** immutable helper **2.1.3** (`wpcaregrid-deploy-production-priv-2_1_3.py`, `deployment_backend_v2_1_3.py`, `deployment_environment_contract_2_1_3.py`, `production_deploy_controller_2_1_3.py`, `install_production_helper_2_1_3.py`, manifest `production-deployment-helper-2.1.3.json`, runbook `docs/PRODUCTION_HELPER_INSTALL_2_1_3.md`, test `scripts/tests/production-helper-2-1-3-test.py` wired into CI). 2.1.2 and the shared transaction/environment/V3-policy modules are byte-identical.
- **Decisions:** no new users/groups/FPM UID; `deploy` is the untrusted transfer-only identity and keeps its staging-only NOPASSWD `/usr/local/sbin/wpcaregrid-deploy-priv` grant exactly (installer verifies sudoers bytes and deploy's rule listing unchanged); **no production sudoers rule**; production operations run directly from the Owner root console (sudo/pkexec/doas-originated calls refused). Production FPM keeps `www-data` 33/33 only with the exact confinement binding and a passing root-collected schema-3 observation: all seven service roles attached + enforced and every process with UID/GID 33 (independent of name) mapped to an exact class (FPM pools, nginx, staging job CLI, production deploy CLI) by unit, label, executable and descriptors; unreadable live or reused PIDs hold. Before every operation the production jobs fence must hold: scheduler timer/service masked + inactive, production Supervisor programs absent or exactly STOPPED with autostart=false, both root-owned 0600 Phase B fence markers with exact content. This schema-3 contract is the canonical shared module for the combined GO-13 integration. Owner decisions (2026-11-16): shim-free model (no www-data crontab, system cron line or at job; no unconfined class; seventh role `jobs-legacy-scheduler`); application PHP only as four exact `/usr/bin/php8.4` commands under the separate `wpcaregrid-php-cli-production-deploy` profile (B package 1.0.2), with a deploy-CLI peer class bound to the helper's root console session and inventory re-checks after each PHP command and after activation; Phase B stays disabled and its runner uses `/usr/bin/php8.4`. The runtime identity probe uses only the exact policy Unix socket `/run/mysqld/wpcaregrid-production.sock` (repository G1 source default, not host-verified; root verifies it is the production mysqld's single listener; no TCP fallback) because the deploy-CLI profile has no network. B's candidates 1.0.2 (TCP egress) and 1.0.3 (acceptance-tool gaps) are NOT bound or claimed reviewed; all pins stay unset and production operations held until B's final, independently exact-head-reviewed 1.0.4, whose package/file/role/socket mapping must be confirmed before binding and re-pinning in one change followed by the complete focused suite.
- **Blocker:** `CONFINEMENT_PIN` is unset until the Workstream B package is corrected and approved; until then every production operation refuses with `confinement_package_not_approved` and the policy stays disabled. Setting the pin and re-pinning the helper is the only remaining source change. The production FPM profile is not widened; B delivers the deploy-CLI profile in package 1.0.2.

## Update — 2026-11-15 (GO-8.1 P1: production helper 2.1.1, corrected-policy successor of 2.1.0 — source only)

- **Base:** PR #410 head `744b55225af5f7b063c9817ffd2aef25b6b9d6de`. Source only: nothing installed, no host/database/credential access, no merge, no push.
- **Why:** PR #410 changed `scripts/release_review_policy_v3.py` (exact Owner-ledger correction allowlist), so its SHA-256 moved from `1961bea6…c792` (pinned by helper 2.1.0) to `e5078523…07db`. Two Quality tests then failed: the 2.1.0 manifest/hash test compared the 2.1.0 pin to the mutable live policy, and the entrypoint pin test ended at `production_artifact_identity_mismatch` where it expected `production_helper_manifest_mismatch`.
- **What:** helper **2.1.1** is a separate artifact set (`deployment_backend_v2_1_1.py`, `wpcaregrid-deploy-production-priv-2_1_1.py`, `production_deploy_controller_2_1_1.py`, `install_production_helper_2_1_1.py`, `deploy/sudoers/wpcaregrid-production-v2.1.1`, `deploy/release-manifests/production-deployment-helper-2.1.1.json`, runbook [PRODUCTION_HELPER_INSTALL_2_1_1.md](PRODUCTION_HELPER_INSTALL_2_1_1.md), test `scripts/tests/production-helper-2-1-1-test.py`, wired into CI). Code is identical to 2.1.0 apart from the version and install identity (`.../production/2.1.1/`, `production-v2.1.1.json`, `wpcaregrid-production-v2.1.1`); it pins the corrected policy bytes. Its installer refuses while any 2.0.0 or 2.1.0 artifact is present.
- **2.1.0 is superseded, not edited:** every 2.1.0 artifact is byte-identical (frozen by digest and against the PR #410 head blobs in the 2.1.1 test). Its policy pin is now verified from the immutable snapshot `deploy/release-snapshots/release_review_policy_v3-helper-2.1.0.py.snapshot` (independently equal to blob `f2f971fb…` of commit `063419d`), never from the live source. `production-helper-2-1-0-test.py` changed only to read that snapshot and to split the combined pin test into distinct identity-mismatch and manifest-mismatch tests with a positive control. **2.1.0 must not be installed.**
- **Next / gates:** independent exact-head QA + AppSec PASS records, merge and merge-SHA CI, Owner approval to install 2.1.1, deploy-production identity/environment policy/recovery evidence. `.github/workflows/weekly-dependency-release.yml` and `docs/WEEKLY_DEPENDENCY_RELEASE.md` still name the 2.1.0 helper path and were deliberately not changed. Any further edit of `release_review_policy_v3.py` requires helper 2.1.2 (the 2.1.1 tests fail on drift by design).

## Update — 2026-11-15 (GO-8.1 P1: production helper 2.1.0, V3 release-review successor — source only, draft)

- **Base:** protected primary `7ba182229560927dd9cb20ce9db82aa302e47255` (PR #399 merge). Branch `t3/go-8-1-v3-helper-successor`; draft pull request only, not merged.
- **What:** new production helper **2.1.0** that keeps every 2.0.0 authorization check and replaces the legacy V2 admission (two non-author GitHub `APPROVED` reviews + `WPCG_RELEASE_REVIEW_V2` records) with `verify_agent_release_reviews` (V3): Owner-authored exact PR/head `integration_qa` + `appsec` PASS records, distinct agent labels, malformed Owner records fail closed, no stale-head reuse, no GitHub review object read. Ledger is read completely (count checked before/after). Also fixes a 2.0.0 defect: its GitHub path guard rejected the exact repository resource, so the repository-owner lookup could never succeed.
- **Immutability:** every helper 2.0.0 file (entrypoint, backend, controller, sudoers, installer, manifest, runbook) is byte-identical; the transaction and environment-contract modules are shared and unchanged. New files: `deployment_backend_v2_1_0.py`, `wpcaregrid-deploy-production-priv-2_1_0.py`, `production_deploy_controller_2_1_0.py`, `install_production_helper_2_1_0.py`, `deploy/sudoers/wpcaregrid-production-v2.1.0`, `deploy/release-manifests/production-deployment-helper-2.1.0.json`, runbook [PRODUCTION_HELPER_INSTALL_2_1_0.md](PRODUCTION_HELPER_INSTALL_2_1_0.md), test `scripts/tests/production-helper-2-1-0-test.py` (wired into CI).
- **Not done / gates:** nothing installed on any host; no staging/production access; no database change; no merge. Still required: independent exact-head QA and AppSec agent PASS for the PR, merge and merge-SHA CI, separate Owner approval to install (the installer refuses while any 2.0.0 artifact is present), deploy-production identity/controller checkout/environment policy/recovery evidence. **Production remains HOLD / NO-GO; not release-ready.**

## Update — 2026-11-15 (GO-8.1 source integration and recovery qualification)

- **Authoritative primary:** `56abfc26a44760b7272f6802a5a76760ea1adf9f`, the squash merge of PR #398. Its PR-head required checks passed before merge; exact merge-SHA CI was still running at the last verified poll and must be rechecked before claiming post-merge green.
- **Phase 2B definer gate:** PR #398 adds the forward-only verifier and effective-config preflight. A later independent QA review found that the new preflight also blocked rollback to pre-verifier releases. A corrective source change is in progress; it must pass exact-head QA/AppSec and CI before its behavior is relied on.
- **Synthetic MySQL evidence:** the qualification result remains `UNRESOLVED_SUPER_ONLY`. The app account fails with 1419 on MySQL 8.4.11 with binlogging ON and trust OFF; only the tested temporary-SUPER DBA path succeeded. This does not authorize a production privilege window.
- **Restore evidence:** existing CI restore checks do not exercise post-Phase-2B DEFINER dumps under the strict trust-OFF contract, and the standalone isolated restore auditor rejects DEFINER clauses. A separate disposable two-server synthetic restore rehearsal is being added; no release-bound production backup or restore receipt is recorded by it.
- **B16G314:** the host is not linked/approved in T3 and its access request remains pending. No host privilege changes or staging/production access were attempted. The local Docker socket is unavailable to the unprivileged session.
- **Readiness:** staging and production remain **HOLD / NO-GO**. The executable next step is to complete and independently review the corrective CI/recovery change, then obtain approved B16G314 access or finish the isolated CI restore rehearsal. A real release-bound backup/restore receipt, durable definer approval, and controller/DBA-window support remain required before any migration-bearing staging deploy.

Evidence and operational design: [Phase 2B DBA migration runbook](PHASE2B_DBA_MIGRATION_RUNBOOK.md); synthetic rehearsal details are emitted by the qualification workflow and are not production evidence.

## Update — 2026-11-10 (source integration: GO-5.3, recovery harness, Platform Update Intelligence)

- **Authoritative primary:** `0049ddc0782eab8204acb877dc777d55d64d550d` after the six merges below, `f17e79a3c7a841c96f7c1a57c34f18d7ee8e81dc` after the P1 follow-up (#358 `737434f3`, #359 `f17e79a3`); exact merge-SHA CI (workflow `CI`) passed 38/38 jobs and 7/7 required checks for #356, #351, #355, #352, #353, #354 and #358. The merge-SHA CI of #359 (run 42883046719) was still running when this was written; its result is recorded in the Integration ledger #174, not here. Evidence: Integration ledger #174.
- **Merged (in order, each with its exact merge-SHA CI):** #356 GO-5.3 initializer test-fixture race + Gitleaks pins (`f6f8a78a`), #351 transactional GO-5.3 helper upgrade tool (`cc46e2a7`), #355 historical-migration recovery harness (`b03d648f`), #352 Platform Update Intelligence backend (`8a660982`), #353 Owner page System → Platform Updates (`f0e24e8d`), #354 notifications (`0049ddc0`). #357 was closed as superseded by #356.
- **Platform Update Intelligence:** component inventory (Composer, npm, runtime/OS/connector read-only), OSV advisory check, daily scheduled check and digest, read-only Owner page, manual queued check, critical / non-critical notices with escalation, failed-scan alert, per-recipient de-duplication, structured failure log + Owner audit entries, feature flag `PLATFORM_UPDATES_ENABLED` (default off). It reports only; there is no automatic update mode. Not covered: Ubuntu/OS and PHP/MySQL advisories, connector-specific intelligence, available-newer-version detection, Docker and GitHub Actions advisories, per-owner notification preferences (Phase E and later).
- **P1 follow-up (Owner GO "P1 Fixes & Controlled Merge", merged):** #358 reads `PLATFORM_UPDATES_ENABLED` fail-closed (previously `no`/`off`/`disabled` switched the feature on); #359 puts every entry point behind one environment gate (`PlatformUpdateGate`, built on `StagingSchedulePolicy`), so a stack recognised only by host or profile, or without proof, can no longer reach the advisory source or send mail through the command, job, Owner button, scanner or notifier; this documentation PR corrects `STAGING_SCHEDULER.md` (21 tasks), `STAGING_ACTIVE.md` and this file. Open proposal for the Owner (not implemented): `STAGING_ACTIVE_EXTERNAL_SERVICES` opens every external fence at once, including website probes against all customer sites in the staging database; a Platform-Updates-only outbound opt-in would need a new config switch.
- **Not established:** staging acceptance and production readiness. Nothing was deployed, enabled or run on any host. The GO-5.3 helper is merged as source only; installing it, initializing or starting a G1 instance, and any staging deploy each need a separate Owner GO. Facts about the VPS in the ledger are historical, not current runtime evidence.
- **Known open items:** the intermittent `SyntheticWebsitePairingTest` failure (run 42793452488) has no established root cause; open PR #350 (staging-next queue monitoring scoped to active workers) is not merged and its last CI run was red before the fixture fix; the `phase_b_policy` for migration releases and a proven database restore are prerequisites for a staging deploy that carries migrations.

## Update — 2026-11-09 (Owner decision: `staging_active` profile for staging-next)

- **Decision:** staging-next is a full-function development, integration and demonstration environment; `marketing_only` was a temporary deployment state. The final staging profile is `staging_active`, valid only on the isolated staging-next stack. Production keeps `marketing_only` and cannot enable the new profile.
- **Source (this change):** `MarketingOnlyReleaseGate` gains the `staging_active` branch (full application behind exact environment identity, HTTPS origin, exact host and live-database identity); Stripe routes open only with test-mode keys; Connector API and external-service routes stay closed until the Owner opens them; `StagingMailGuard` blocks all mail to non-allowlisted recipients on staging-next; `system:check` reports `staging_isolation`. Details and the Owner-GO deployment/rollback plan: [STAGING_ACTIVE.md](STAGING_ACTIVE.md).
- **Not done:** no VPS change, no deployment, no worker/scheduler start, no external service. Installed staging SHA at the time of writing: `f5e9c562b4d896d944104f375008e04b1a7ebc21`. The Owner account exists and is kept; activation is pending the Owner (`owner:user` re-issues a link).
- **Independent of** the G1 MySQL hotfix; no G1 file or state was touched.

## Historical status snapshot — 2026-11-04 (Owner Laravel marketing-release decision)

This dated section records the state and decisions as of 2026-11-04. The current 2026-11-30 status and Owner decision ledger are recorded at the top of this document; historical host observations here are not current evidence unless explicitly revalidated.

### Active milestone and environment boundary

- **Active milestone:** P0 HU/EN marketing-only MVP. The first release exposes public marketing content only; paid services, customer registration, checkout, payment and SaaS activation are disabled. Staging synchronization and marketing acceptance are the immediate path. Production still needs a separate release decision.
- **Authoritative primary:** `06d35a28453445ed19bdc11e62592e187e17dbf8`; exact merge CI [41817511959](https://github.com/zsoltacsai/wpcaregrid/actions/runs/41817511959) passed 38/38. Marketing E2E [41748568634](https://github.com/zsoltacsai/wpcaregrid/actions/runs/41748568634) passed on application SHA `7355788882e026db7c4a6d37db2b957740b5f385`; the later primary changes were documentation-only.
- **Staging:** Read-only check through the approved `caregrid-staging` SSH alias at 2026-11-04 11:27 UTC returned SHA `761e0e5d37558da808ac961ca2d2a68b4ffab0db`, clean worktree, and PHP CLI `8.4.27`. Deploy-user access cannot run the root-only helper preflight (`privileged helper requires root`), so it is not revalidated here. The PHP 8.4 bootstrap was previously reported complete; that does not make the application release ready.
- **Source relationship:** the previously observed range from staging to application SHA `735578...` was broad and included runtime/deployment, billing/checkout, Connector, backups, migrations, localization and marketing. Do not cherry-pick marketing files from this dependency chain.
- **Database/recovery:** Owner reports the hosting provider performs weekly server backups; no provider-side backup date or restore record was available through the authorized repository/read-only SSH path. This remains an Owner-reported safeguard, not proof of an application/database restore. The controller creates and gzip-checks a DB dump but does not verify restoration. Its migrations can change database state; fresh backup and demonstrated recovery remain mandatory. Restore provisioning and transfer investigation are paused; no alternate transfer is authorized. `STAGING_DEPLOY=NO-GO`.
- **Runtime policy:** Laravel server Quality and CI run PHP 8.5. This CI setting does not authorize a staging or production runtime operation. Do not spend server compatibility work on PHP 8.3 or older, and do not reopen the closed PHP 8.2 investigation. The separate WordPress Connector PHP 8.2–8.5 matrix is unchanged.
- **Workers:** accepted phase classification is closed. No new worker-runtime defect is established. Marketing-only deployment must keep scheduler/workers fenced and preserve pending jobs; strict RUNNING contract applies after recovery restarts workers. No current worker/scheduler change is recorded here.
- **Payments and customer accounts:** not part of the marketing-only MVP. Registration, Stripe Checkout, webhook provisioning and service activation remain inaccessible. Sandbox/test validation for later paid-service readiness is separate; `STRIPE_ALLOW_LIVE_MODE=false`, and real payment needs explicit Owner authorization.

### MVP capability and commercial decision status

- Exact-source CI/E2E and source tests establish implementation evidence only. They do not establish production readiness.
- Current `config/pricing.php` uses IDs `wordpress.basic`, `wordpress.business`, `wordpress.secure`, `woocommerce.basic`, `woocommerce.business`, `woocommerce.secure`. The 39,900 HUF/month value is `woocommerce.secure`. “Standard”/“Premium” are not authoritative identifiers unless mapped by the locale source.
- `wordpress.basic` (8,990 HUF/month) is a possible later paid-service candidate, not part of the marketing MVP and not sale-approved: its source-defined promises include core/plugin/theme updates, remote backup, uptime monitoring, monthly security checks and activity log; its entitlement also says restore-eligible. Service/provider readiness, actual restore and staffed delivery are not evidenced. No current package is verified ready for sale. Do not invent a maintenance-only package or silently change advertised entitlements.
- Full M15 customer-facing Backup & Restore moves to the first post-production milestone, but corresponding customer capabilities must remain unavailable until accepted. The existing plan catalogue's backup/restore entitlements need to be reconciled to the exact initial scope before any offering is enabled.
- Hungarian customer email is recorded as NOT READY in the release checklist; staging delivery and onboarding must verify language-specific activation and payment messages or hold the affected offer.

### Staging and production decisions as of 2026-11-04

- **Staging:** no application synchronization/deployment, migration or Nginx reload has been performed for current primary `06d35a28453445ed19bdc11e62592e187e17dbf8`; staging remains `761e0e5d37558da808ac961ca2d2a68b4ffab0db`. The only authorized release path is the full Laravel application through the existing controller, which runs migrations even for `marketing_only`. Keep the fresh backup/recovery, migration rehearsal, PHP 8.4/Nginx, worker/scheduler fencing, controller and post-deploy browser gates.
- **Release architecture:** no static marketing site or alternate application architecture is authorized. The full Laravel release can change database state and remains subject to the recovery gate.
- **Restore route at snapshot time:** provisioning and staging-to-WSL transfer work were paused. The 2026-11-30 current decision ledger reopens only bounded weekly-backup/isolated-restore qualification; WSL transfer and provider contact remain unauthorized.
- **Production:** NO-GO until the marketing-only exact scope passes production-readiness gates and a separate Owner production decision is recorded. Do not enable customer registration, paid activation or live payment as part of the marketing MVP. No production operation occurred in this work.
- **Post-production infrastructure/M15:** daily S3-compatible DB backup, encryption/retention/failure monitoring, secure DB administration, restore tooling and periodic isolated restore verification, plus full customer-facing M15 Backup & Restore. Keep customer features unavailable until separately accepted; maintain backup/recovery/rollback controls for DB-changing releases.

### Decision dispositions recorded in the 2026-11-04 snapshot

| Decision ID | Date / owner | Decision and reason | Evidence / affected area | Status / reopening condition |
|---|---|---|---|---|
| `DEC-2026-11-04-MVP-001` | 2026-11-04 / Owner | Earlier P0 revenue-service-first interpretation; M15 deferral and minimum recovery gate remain in effect, but customer/payment activation is no longer the first MVP scope. | Superseded by the Owner's marketing-only MVP decision; existing release records. | **SUPERSEDED** by `DEC-2026-11-04-MARKETING-MVP-001`; retain as decision history. |
| `DEC-2026-11-04-MARKETING-MVP-001` | 2026-11-04 / Owner | First release is HU/EN marketing-only. Paid service activation follows service, financial and operational readiness; customer registration/payment are disabled for the first release. | Latest Owner directive; marketing-only gate, exact-primary CI/E2E evidence, release checklist and roadmap. | **ACTIVE**; reopen only on a new Owner decision after scope-specific service and release gates are evidenced. |
| `DEC-2026-11-04-RESTORE-001` | 2026-11-04 / Owner | Earlier preference for isolated restore target, with authorized WSL transfer as fallback. | Superseded by `DEC-2026-11-04-RELEASE-SIMPLIFICATION-001`. | **SUPERSEDED at this snapshot**; later reopening is in the current ledger above. |
| `DEC-2026-11-04-RELEASE-SIMPLIFICATION-001` | 2026-11-04 / Owner | Prioritize marketing-only MVP; pause restore provisioning/transfer and external correspondence; defer daily S3 backup, DB admin, restore tooling and customer-facing M15. Preserve pre-deployment backup, recoverability and safe rollback. | Current controller runs migrations unconditionally; weekly backups were Owner-reported only. | **ACTIVE at this snapshot**; current partial supersession is recorded in the ledger above. |
| `DEC-2026-11-04-LARAVEL-ONLY-RELEASE-001` | 2026-11-04 / Owner | Require the existing full Laravel deployment path; do not create a static marketing site, alternate system or new application architecture. Keep marketing-only feature fences and the database recovery gate. | Latest Owner directive; controller unconditionally runs migrations; restore proof absent. | **ACTIVE**; use the existing controller only after all release gates pass. |
| `DEC-2026-11-04-PHP-001` | 2026-11-04 / Owner | Laravel runtime minimum is 8.4; 8.5 is planned validation; no 8.5 cutover. Connector PHP matrix remains separate. | Owner policy; CI matrix and PHP runtime lifecycle docs. | **ACTIVE**; reopen only by explicit Owner policy update. |
| `DEC-2026-11-04-PAYMENT-001` | 2026-11-04 / Owner | Sandbox until explicit GO for live payments. | Stripe test-mode policy and Owner directive. | **ACTIVE**; live mode requires separate explicit Owner GO. |

### Next-action note recorded in the 2026-11-04 snapshot

The next-action summary for the 2026-11-04 snapshot is historical. Current deployment blockers and the bounded recovery authorization are recorded in the 2026-11-30 update at the top of this document.

**Canonical references:** milestones/backlog: [Master Roadmap](MASTER_ROADMAP_AND_INTEGRATION_PLAN.md); release gates: [Release Checklist](RELEASE_CHECKLIST.md); deployment/recovery: [Deployment](DEPLOYMENT.md); server PHP policy: [PHP Runtime Lifecycle Policy](PHP_RUNTIME_LIFECYCLE_POLICY.md); backup behavior: [Backup Engine](BACKUP_ENGINE.md) and the linked M15 isolation contracts; payment sandbox: [Stripe Test Mode](STRIPE_TEST_MODE.md); locale/currency behavior: [Localization](LOCALIZATION.md).

## Historical authoritative milestone status — 2026-10-24 18:58 UTC

**M14 CLOSED — VERIFIED** within the Owner-approved bounded engineering and security-audit criteria. This is not a malware-free assertion, full filesystem coverage, independent penetration-test certification, production launch approval, or permission to bypass M15 pilot-entry gates.

The M14 runtime release is PR #171, merge SHA `b152fcfc53543938c27d820d966ca99bd56e22d6`; exact merge-SHA [CI run 40108236754](https://github.com/zsoltacsai/wpcaregrid/actions/runs/40108236754) succeeded (30/30 jobs), including the Server MySQL process-concurrency gate. The Owner reports that the protected staging controller deployed this SHA under receipt `release-20261024T165817.155049Z-b152fcfc53543938c27d820d966ca99bd56e22d6.json`; reported checks included exact runtime SHA, clean checkout, `/up` HTTP 200, protected configuration HTTP 403, and healthy deployment-controller, scheduler, and queue checks. Codex did not independently inspect staging in this documentation pass.

The accepted Integrity operation remains scan `01a16dfa-afed-735f-a4fd-2eafcd0a8a3d` on `https://kiszov-szeged.hu` (Website `01a16409-3537-7061-993d-a18fccd5b945`): `COMPLETED`, 5,930 verified, 0 modified, 0 extra, 1 missing, 4 unavailable, 0 findings. Coverage is incomplete; this is not a Malware scan or malware-free claim. The historical notification delta is unknown. The updated Integrity counters were deployed, but authenticated Operator UI visual verification was not completed after the browser session expired; carry it into M15.

PRs #165 and #166 subsequently merged dependency updates at `092b18198f248385849c2fb59414d055ef811bd5` and current primary HEAD `761e0e5d37558da808ac961ca2d2a68b4ffab0db`. Their exact-SHA CI runs [40117322988](https://github.com/zsoltacsai/wpcaregrid/actions/runs/40117322988) and [40119815251](https://github.com/zsoltacsai/wpcaregrid/actions/runs/40119815251) succeeded, each 30/30. The Owner reports both dependency releases were deployed to staging; their separate receipt is not archived here.

**M15 remains separate:** carry forward offline Connector and stale-backup warnings, incomplete Integrity coverage, authenticated Operator UI visual verification, actual pilot-host compatibility, site consent/scope, monitoring, backup and recovery assurance. **M17 remains separate production readiness:** independent penetration testing, production security verification and DR, legal/accounting decisions, and production payment/release authorization. **M16 — PROPOSED / TO BE FORMALIZED BY MASTER ROADMAP.**

The historical snapshots below preserve what was known at their original timestamps. Older `BLOCKED`, `NOT READY`, `UNKNOWN`, and pending-#171 statements are superseded for current M14 status by the authoritative status above, not erased or retroactively rewritten.

## Historical snapshot — pre-#171 M14 audit state (2026-10-24; superseded by the authoritative status above)

Latest primary merge SHA `5ea05192581e5ca98945669be6aa2cfbcff7bd86` was
verified with [exact merge CI run 40101414072](https://github.com/zsoltacsai/wpcaregrid/actions/runs/40101414072):
30/30 jobs succeeded, including the Server MySQL process-concurrency gate.
The Owner-approved Integrity scan on `kiszov-szeged.hu` is complete with
Connector job 48 terminal success; exact identity, counters, M12 evidence,
side-effect limitations and the 11-row M14/M15/M17 disposition are recorded in
[`reports/m14/m14-final-audit-2026-10-24.md`](../reports/m14/m14-final-audit-2026-10-24.md).

The audit found that the Operator scan history omitted missing, extra and
unavailable Integrity coverage counts. A focused Blade/localization change and
rendering regressions (including absent-count behavior) are prepared on
isolated branch `codex/m14-final-audit`.
Because this changes runtime UI, M14 remains **BLOCKED pending exact-head CI,
protected merge and protected staging deployment/read-only smoke for that
change**. The prior successful scan is not being repeated. The historic
notification delta and exact paths behind one missing/four unavailable items
remain unknown and are recorded without a zero-side-effect or complete-coverage
claim.

> Kept up to date at the end of every milestone (see CLAUDE.md §27).
> A new session should read CLAUDE.md, this file and the relevant docs, then run `git status` and `git log --oneline -12`.

**Snapshot last updated:** 2026-10-24. Current status is in the section above.

## M14.7/M14.8 latest evidence — Owner-approved real-site Integrity acceptance (2026-10-24)

Primary branch `claude/ecstatic-wozniak-oemyuf` and protected staging were verified at merge SHA `8262bb60dccf5bd8681e4a97ac1d8cd56128d603`. Exact-SHA Actions run [40092077613](https://github.com/zsoltacsai/wpcaregrid/actions/runs/40092077613) passed 30/30 jobs, including the MySQL process/concurrency gate. The protected deployment receipt and runtime SHA matched this release. The Owner-approved read-only M12 readback [40095400109](https://github.com/zsoltacsai/wpcaregrid/actions/runs/40095400109) reported all six privacy gates `FALSE`, staging identity `stg1.wpcaregrid.com` / `https://staging.wpcaregrid.com`, and global `security.incidents.auto_open=TRUE` plus `security.incidents.auto_backup=TRUE`; neither global setting was changed.

The Owner approved the existing registered, subscribed `https://kiszov-szeged.hu` site as a real, production-like target for a bounded Integrity scan and formally replaced the requirement to provision another disposable external WordPress site solely for this operational scan criterion. The completed scan is `01a16dfa-afed-735f-a4fd-2eafcd0a8a3d`; Website `01a16409-3537-7061-993d-a18fccd5b945`; active Connector `01a16533-b4a5-7271-89f7-c032bae5b643`, version `0.4.7`; WordPress `7.1.3`; customer-hosted PHP `8.2.35`; Connector job 48 completed once with `SCAN_COMPLETED`. Coverage: 5,930 verified, 0 modified, 0 extra, 1 missing, 4 unavailable; 0 findings. The missing/unavailable items remain a coverage limitation; the result is not a Malware scan or a malware-free claim. Remediation was disabled. The Owner-reported scan window had no incident or backup; a complete notification-channel delta was not retained and remains unverified. No global incident/backup toggle was changed.

The exact scan and the revised acceptance route are recorded in [the real-site acceptance report](../reports/m14/owner-real-site-integrity-acceptance-2026-10-24.md), [the decision register](../reports/m14/owner-questionnaire.md), and [the M14 closure criteria](../reports/m14/m14-closure-criteria.md). The old `NO COMPLETED STAGING SCAN` claim is superseded for this operational Integrity-execution criterion only. The real site remains an ordinary subscribed Website; synthetic fixture policy and entitlements were not applied to it.

**Milestone status: M14 BLOCKED — NOT CLOSED.** The app-security and tenant-isolation audit documents still classify portions of their scope as `PARTIAL`; the complete supply-chain, compatibility, Connector/archive, operational side-effect, and backup-entitlement audit dispositions have not been reconciled in this closeout. The coverage exceptions need triage, notification deltas are incomplete, and the independent-review residual remains open. M14.8 is not ready until these mandatory audit and risk-disposition records are completed. The scan closes the operational Integrity execution evidence gap, not all M14.7/M14.8 requirements. No further live scan is warranted solely for acceptance-path identity.

## Historical M14.7 status snapshot — Owner-reported staging evidence (2026-10-19; superseded above)

Authoritative primary is `5e1e8f68951b2925e57dd406a9b3fcd1a7923799`; merged-primary run [39255687374](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39255687374) passed all seven required jobs, including the explicit Server MySQL process-concurrency gate. PR #131 integrated the M14.7 recovery candidate; PRs #129/#130 are superseded historical candidates and are not to be recreated or remerged.

The Owner reports that a Rackforest-console read-only session on 2026-10-19 observed staging `stg1.wpcaregrid.com`, checkout `/var/www/wpcaregrid`, non-root `deploy` (UID 1000), clean worktree, Laravel Git HEAD `be427a17320ca7aba9ec292d2c288813df5f7c07`, PHP CLI `8.4.26`, and `70,385,975,296` free bytes. The Owner also reports running the merged audit runner whose repository SHA-256 is `7ba37058f137f65294fb0082f83d1d9418ad9e15fd74e40da7cdb2b6f022a73e`. Codex did not access staging. The complete JSON, audit ID, and exact execution time are not archived; the disk figure has not been reconciled against the complete original JSON. Treat these as Owner-provided observations, not independently verified Codex results.

In a separately Owner-authorized read-only Laravel configuration inspection, the Owner reports that `runuser -u deploy -- timeout 20s php /var/www/wpcaregrid/artisan config:show privacy --no-interaction` displayed all six M12 gates as `false`. This is an effective-configuration readback for the reported staging state at that session, not repository-default evidence and not a promise about a later deployment/configuration. The date is known; the exact UTC time and complete captured output are not archived. The earlier `UNKNOWN` results below are preserved as historical and superseded only for this reported observation. M147-F02 remains open pending auditable evidence retention and fresh pre-scan verification.

Staging is 104 commits behind primary (`be427a…` is an ancestor of `5e1e8f…`). The intervening changes include feed download/import bounds and atomic index handling, incomplete-coverage posture logic, scanner evidence changes, and the audit/evidence/test harness. No Laravel migration changed in this interval, and no tracked Connector runtime source file changed (the WordPress manifest/lock and tests did change); the installed staging Connector fingerprint/pairing is still unknown. The current staging scanner therefore does not validate the merged-primary scanner behavior. No deployment or scan was performed.

M147-A/B/C/D remain closed within their recorded scopes; M147-E.1 remains planning-only/closed. E.2a has Owner-reported identity and M12 evidence but incomplete archival; E.2b remains **NO-GO / NOT AUTHORIZED** and no scanner ran. AS-16/M147-F01, M147-F02 through F06, M147-F08, and CI-REL-01 remain open at their stated scopes. M147-F07's previously bounded synthetic closure is reopened for a newly reproduced failed-publication path; a narrow fix and regression test are prepared below, pending exact-head CI/review. M147-C-02 and M146-F08 retain their bounded prior closures. M147-F remains not started. M14.7 remains incomplete, approximately 65% by delivery estimate; M14.8 is **NOT READY**.

Merged-primary local synthetic checks on 2026-10-19 also passed: scanner/posture feature suite after the narrow fix, 15 tests / 170 assertions; full Laravel Security feature directory, 103 tests / 1,783 assertions; staging audit runner suite, 8 tests / 55 assertions; M147-A Node safety suite, 11/11; and guarded selected browser E2E, 14/14 on a tree identical to primary. These do not cover live feed provenance/SSRF variants or operational side effects. The exact CI run's Connector MariaDB passed; CI-REL-01 remains OPEN because no new MariaDB root-cause/fault-injection evidence was established in this pass. Exact-head CI for the unmerged fix is pending.

## Historical M14.7 closure recovery — expanded local evidence snapshot (2026-10-19; superseded below)

This was the then-current candidate snapshot before PR #131 merged. It is retained without rewriting its earlier conclusions.

The current unmerged implementation/evidence candidate is PR [#130](https://github.com/zsoltacsai/wpcaregrid/pull/130), branch `codex/m147-closure-recovery`. Its last code-change commit is `544333f0629c50ac829315698b4a51887563d124`; documentation reconciliation is at `ecfae2b4d65c998f7220c8b2957ac374833e9793`. The protected primary remains `9e11c2035cd343b8cc1615fee4dbcf4a34c16cd9`; PRs #129 and #130 remain open and unmerged. Local isolated Playwright ran the complete selected security-relevant matrix on `5c350b759bed438eb8d967dd329a944a53b91a74`: **14/14 passed**. The separate Laravel Security feature suite passed **102 tests / 1,778 assertions / 0 skips**. The earlier full Laravel strict-MySQL suite passed **1,411 tests / 20,776 assertions / 0 skips**; the supported local Connector suites and prior platform-specific failures are reconciled in the [recovery evidence](../reports/m14-security/m14-7-closure-recovery-evidence.md). These results do not establish staging or live scanner behavior.

Exact-head CI [39233009685](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39233009685) on code-change commit `544333f0629c50ac829315698b4a51887563d124` passed **7/7**. After the documentation reconciliation commit `ecfae2b4d65c998f7220c8b2957ac374833e9793`, exact-head CI [39234984289](https://github.com/zsoltacai/wpcaregrid/actions/runs/39234984289) also passed **7/7**. The required Server MySQL process/concurrency gate passed in both runs, including all nine required files. Connector WordPress MySQL and MariaDB each passed 210 tests / 1,828 assertions / 3 documented skips. The earlier JsonException was a confirmed test-harness JSON signal publication race fixed by atomic temp-file/rename; the formerly failing lock-succession test passed on both engines. **CI-REL-01 remains OPEN pending Owner review/protected merge**, while the identified harness defect is fixed and exact-head validated. The full Stripe-hosted payment browser flows remain unrun because isolated Stripe TEST, public webhook and Mailpit infrastructure was not available; M147-F05 remains OPEN.

Historical run [39230906190](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39230906190) on `512412eba05ef0e521c3365c89e34ab934615c39` completed **6/7**: Connector WordPress MySQL failed in the lock-succession test with `JsonException` after the child observed an incomplete JSON signal; Connector MariaDB passed. Source review confirmed a test-harness publication race (non-atomic final-path write observed by an existence-based reader). The subsequent atomic temp-file/rename correction was validated by the current 7/7 exact-head run above; the 20-second deadline and lock assertions were not weakened. The Server MySQL suite and mandatory process/concurrency gate passed on run 39230906190 as well.

All six live M12 gate values remain **UNKNOWN**. No staging, SSH, Rackforest console, production, customer site, live feed, scanner, queue, external notification, backup/restore, remediation, deployment, Stripe or AI operation occurred. M147-E.2b remains **NO-GO / NOT AUTHORIZED**. AS-16/M147-F01, M147-F02 through F06, M147-F08 and CI-REL-01 retain their open dispositions; no finding is closed by this candidate. M14.7 is **incomplete**, approximately **65%** by delivery estimate, and M14.8 is **NOT READY**.

## M14.7 closure recovery — local engineering candidate (2026-10-19)

Authoritative primary was reverified at `9e11c2035cd343b8cc1615fee4dbcf4a34c16cd9`. PR #129 remains open and unmerged at `0c51d0966bc083c48bbba49ae3314e7968ec2b18`; its exact-head run [39170388169](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39170388169) passed 7/7, including the Server MySQL process/concurrency gate. That CI evidence applies to PR #129 only. The separate `codex/m147-closure-recovery` branch is an implementation/evidence candidate; it is not merged and has no exact-head CI result until its PR is created and checks complete.

This candidate adds a manually invoked, standalone, fail-closed staging identity audit with an M12 mode that returns `UNKNOWN` rather than reading live configuration; it improves the exact-commit-guarded local Connector browser harness; and it adds bounded, redacted diagnostics/worker cleanup to the Connector process-concurrency test. The isolated Connector browser suite passed 3/3 on commit `510aeac849c022786978f6d3c87384dc557afdcc`. This is not staging validation. CI-REL-01 remains open because no local MariaDB process/concurrency reproduction was possible and the timeout root cause remains unproven. See the [recovery evidence](../reports/m14-security/m14-7-closure-recovery-evidence.md).

All six live M12 gates remain **UNKNOWN** and were not read. M147-E.2b remains **NO-GO / NOT AUTHORIZED**; M147-F remains not started, and M14.8 remains not ready. No SSH, staging, production, customer-site, scanner, feed sync, queue, backup, restore, remediation, deployment, or live external service operation occurred. M147-A/B/C/D remain closed within their documented scopes; M147-E.1 remains planning-only. M14.7 remains incomplete (approximately 65% estimate, not a security score). No finding is closed by this candidate.

## Current milestone — M147-E.2a RO-00 blocked; no authenticated access

**Update (2026-10-18):** Owner authorized only RO-00–RO-04 within 18:00–18:30 Europe/Budapest. RO-00 was attempted during that window using unauthenticated SSH key scanning to the approved endpoint. The local OpenSSH client failed KEX negotiation (`sntrup761x25519-sha512@openssh.com` unsupported); its compatibility option was also unsupported. No server host key/fingerprint was obtained or compared, and no authentication or remote command occurred. Per the stop rule, RO-00 is BLOCKED and RO-01–RO-04 were NOT EXECUTED. This was an unauthenticated SSH protocol contact, not authenticated staging access. All six live M12 values and all staging application/runtime state remain UNKNOWN. M147-E.2b remains NO-GO / NOT AUTHORIZED. No scanner, feed, queue, backup, restore, remediation, quarantine, deployment, or configuration operation occurred. See the [E.2a evidence](../reports/m14-security/m14-7-e2a-staging-preflight-evidence.md).

## Current milestone — M147-E.2a preflight blocked before connection

**Current status (2026-10-18):** M147-A/B/C/D remain CLOSED within their documented scopes. M147-E.1 is CLOSED — PLANNING ONLY. An E.2a execution-record draft was supplied but is explicitly NOT APPROVED FOR EXECUTION; it lacks the trusted host identity pin, active time window, authorization reference/final approval, and exact reviewed command list. The mandatory stop rule was applied. **NO LIVE STAGING ACCESS PERFORMED.** All staging identity/runtime/configuration facts and all six live M12 gates remain UNKNOWN. Read-only preflight result: BLOCKED; M147-E.2b: NO-GO / NOT AUTHORIZED. No scan, feed request, queue action, incident, notification, backup, restore, remediation, quarantine, deployment or configuration change occurred. Details: [E.2a preflight evidence](../reports/m14-security/m14-7-e2a-staging-preflight-evidence.md). M147-F remains NOT STARTED; M14.8 remains NOT READY.

The previous E.1 status summary below records the state at that planning closure and is retained as historical evidence; this section is the latest status.

## Historical milestone — M14.7 M147-E.1 closed (planning only)

**Current status (2026-10-18):** M147-A/B/C/D are closed within their documented scopes. M147-E.1 is **CLOSED — PLANNING ONLY** by PR #127, merged at `f0bdbf5ad4c06160613fc5283a779707da28aea0`; exact merged-primary CI run [39131255646](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39131255646) passed all seven required jobs, including the Server MySQL process/concurrency gate. This closure does not validate staging. M147-E.2 is **NOT AUTHORIZED / NOT EXECUTED**, M147-F is NOT STARTED, and M14.8 is NOT READY. All six live M12 gates remain UNKNOWN and were not read or changed. Source review confirms scan completion can write scan/finding/audit/posture state and can open an incident and request a full backup for qualifying findings; M147-F04 remains open. See the [E.1 readiness plan](../reports/m14-security/m14-7-e1-readiness-plan.md), [runbook proposal](../reports/m14-security/m14-7-e1-staging-runbook.md), [risk matrix](../reports/m14-security/m14-7-e1-risk-matrix.md), [Owner checklist](../reports/m14-security/m14-7-e1-owner-approval-checklist.md), [E.1 closure report](../reports/m14-security/m14-7-e1-closure-report.md), and [M147-D closure report](../reports/m14-security/m14-7-d-closure-report.md).

M14.7 estimated implementation progress remains approximately **65%**; this is a delivery estimate, not a security score. The E.1 planning work does not count as operational scanner validation.

The following project snapshot predates the current M14 milestones and is retained as historical context; its staging, branch, and local-work status statements are not current release evidence.

## Historical local milestone — Cloudflare DNS Owner integration

Implementation is in progress on `claude/ecstatic-wozniak-oemyuf` at the unchanged base `dc1409e9d109118d8f5be560c0a346e4eb504bac`. Adds encrypted Owner Integration token mapping, exact-zone allowlisting, a read-only-capable Cloudflare API adapter, validated/idempotent record planning, explicit preview/apply, protected-record safeguards, audit events, Owner UI and mocked tests. **No staging deployment or Cloudflare API call has been made, and no DNS has been changed.** After adversarial review, validation used an isolated checkout and disposable MySQL schema: 784 tests / 12,441 assertions / 6 skipped; 44 focused Cloudflare/security tests / 145 assertions; Pint 554 files; PHP syntax 22 changed/new files. The frontend build, whitespace check and local secret-pattern scan also pass. Gitleaks is unavailable in the local/isolated environment. Keep `.claude/` untouched and uncommitted.

## Historical branch and HEAD snapshot

- Branch: `claude/ecstatic-wozniak-oemyuf` (also the main branch used for PRs)
- Latest commit: **Add owner coupons and custom offers** (local, not pushed; `git log --oneline -3` shows its hash)
- Before it (pushed, CI green): `321bda1` **Upgrade GitHub Actions runtimes**, `c5b60ab` status update, `8afa9d6` **Add bilingual frontend and customer portal**
- Before it (pushed, CI green): `f1f172d` **Fix login configuration**, `6e159e5` **Complete Hungarian public content**, `5231eeb` **Staging deployment preparation**, `7d6327c` status update, `836316f` MySQL test fix, `eeb1ada` **Complete Stripe product validation**, `0b54777` **Real Stripe Test Mode Validation**
- Earlier: `9171262` status update, `3f01f5d` CI configuration fix, `050afe0` **Production Hardening, CI & Release Readiness**
- Earlier: `2f7d0b4` Owner Admin & Content Management, `4076684` Security & Malware Engine, `ba2d1db` Internal Operator Console
- Everything up to `321bda1` is pushed to `origin` (github.com/zsoltacsai/wpcaregrid); the newest commit is local until a push is requested; never force.
- Separate small fix, committed on its own as **Fix login configuration** (after the Hungarian content commit): empty `MARKETING_*_URL` values (as shipped in the old `.env.example`) turned the header and footer Login link into a dead link; `config/marketing.php` now treats empty as unset. Contact, Terms, Privacy and Cookie pages are still not built, so those links point at their default paths and answer 404.

## Completed milestones

| Milestone | Commit | Docs |
| --- | --- | --- |
| Public homepage, pricing engine | earlier | README.md |
| Stripe Checkout MVP, customer accounts, subscription lifecycle | earlier | README.md |
| Customer onboarding, WordPress Connector | earlier | docs/CONNECTOR.md |
| Backup Engine | `7ed8ade` | docs/BACKUP_ENGINE.md |
| Secure WordPress Admin Access | `cac19b1`, `d4dcda0` | docs/ADMIN_ACCESS.md |
| Internal Operator Console | `ba2d1db` | docs/OPERATOR_CONSOLE.md |
| Unified Site Health + Security & Malware Engine | `4076684` | docs/SECURITY_ENGINE.md, MALWARE_SCANNING.md, SECURITY_FINDINGS.md, SECURITY_INCIDENTS.md |
| Owner Admin & Content Management | `2f7d0b4` | docs/OWNER_ADMIN.md, CONTENT_MANAGEMENT.md, PRICING_ADMIN.md |

## Owner commercial operations — COMPLETE: coupons, PROBONO, custom recovery offers

Done 2026-10-05. Descriptions: docs/COUPONS.md, docs/PROBONO.md, docs/RECOVERY_OFFERS.md.

- **Coupons** (Owner → Coupons, ability `owner.coupons.manage`): create, edit rules, activate / deactivate, delete if unused. One coupon engine: the existing `promotions` table and `Promotion::ineligibilityReason()`; checkout, redemption counting and the webhook are unchanged. The owner area creates the Stripe coupon and promotion code through `PromotionGateway` (`StripePromotionGateway`; fake in tests). Percentage: above 0, up to 100, two decimals, parsed from digits (0 is refused: Stripe cannot create it and it would change nothing). Code, percentage and duration are fixed after creation (a Stripe coupon is immutable); validity, limits (total and per customer), restrictions (product, plan, period), note and active are editable. Audit: created, updated, activated, deactivated, deleted, redeemed.
- **100% discount**: an ordinary coupon. Verified against real Stripe test mode: total exactly 0, never negative; `payment_method_collection = if_required` only for 100% **forever** (then the hosted page asks for no card); 100% once / for some months still collects a payment method because the subscription is charged afterwards. Stripe reports `no_payment_required`, which the webhook already treated as paid; provisioning happens once, replays change nothing, a `$0` invoice sends no payment email. Small isolated changes: `StripeCheckoutGateway`, `InvoiceEvents`.
- **PROBONO** (Owner → Customer → Internal plan, ability `owner.plans.assign`): `InternalPlan` enum, deliberately not a `PlanTier` (so it cannot reach the catalogue, pricing page, checkout or Stripe). A normal `subscriptions` row with `internal_plan`, no Stripe subscription, no public tier, no price (those columns became nullable), optional start and end dates (`internal-plans:sync` hourly). **Includes**: updates, health, licence checks. **Excludes**: backups of any kind (scheduled, manual, pre-update, retention, restore), scheduled security scans, customer WordPress admin access. Backups are refused in `BackupPolicy` (`BACKUPS_NOT_INCLUDED`, decided before any config) and again in `JobQueue::refusal` at queue and delivery time.
- **Recovery offers** (Owner → Recovery offers, ability `owner.offers.manage`): `recovery_offers` table; one customer, one website of that customer; stored price and currency (HUF only); states draft, offered, accepted, declined, expired, paid, cancelled, completed. One-time Stripe Checkout (`mode = payment`, inline line item, no Stripe Price), paid only by the signed webhook (`RecoveryOffers::markPaid`: session, amount and currency must match the stored offer), idempotent. Customer portal: Offers list and page (accept, decline, pay), English and Hungarian. First localized customer emails (`RecoveryOfferSent`, `RecoveryOfferPaid`, in the customer's saved language, once each).
- **Migrations** (three, rolled back and forward on SQLite, on a copy of the real development database with data, and on MySQL 8.4): `add_owner_management_to_promotions`, `add_internal_plans_to_subscriptions`, `create_recovery_offers_table`.
- **Tests**: `CouponManagementTest` (18), `ZeroChargeCheckoutTest` (5), `ProbonoPlanTest` (22), `RecoveryOffersTest` (30). Server suite 726 tests on SQLite and on MySQL 8.4 (719 pass, the same 7 local skips as before, no failures). Real Stripe test mode: API level (21 checks) and browser level (`tests/e2e/owner-commercial.spec.ts`, 8 Playwright tests: public PROBONO absence, owner coupons, a 10% purchase, a 100% forever purchase without a card, PROBONO assignment, a recovery offer paid in English and in Hungarian, 375px mobile layouts): all passed. Results in docs/STRIPE_TEST_MODE.md.
- **Found and fixed while building it**: the Eloquent guardable-column cache is per process, so a MySQL test database that predates a migration silently drops the new attributes (recreate the database; CI always starts empty); the owner coupon actions share the Stripe-bound rate limit, which locked the owner out after five typos (own limiter `owner-coupons`, 10/min); Stripe's zero-total hosted page has no Link checkbox, which the E2E helper waited for.
- **Not done / limits**: no invoice for coupon or offer sales (invoice provider milestone); offers are HUF only; the older customer emails are still English; usage limits are counted at confirmation (two simultaneous checkouts can both pass a limit of 1); no refund flow for offers.

## Bilingual frontend and customer portal — COMPLETE (English and Hungarian)

Done 2026-10-05. Full description: docs/LOCALIZATION.md.

- **Runtime language**: `config/localization.php` (`hu`, `en`; `APP_LOCALE` is only the default, read once so `App::setLocale()` cannot leak into the next request). `SetLocale` middleware: owner / operator / staff paths always English; else the cookie `caregrid_locale` (also carries a pre-login choice into the session), else the signed-in customer's saved preference, else the default; everything validated against the supported list. `POST /locale` (CSRF, throttled) accepts only a supported code; an invalid one is refused and changes nothing.
- **Selector**: Magyar / English in the public header (desktop and mobile menu) and the customer sidebar; a plain server-side form, works without JavaScript; with JavaScript, typed form values (never passwords) come back after a switch (login, activation, reset, checkout, profile, add website). `<html lang>` and `Content-Language` follow the language; unknown addresses (404) too. No `hreflang` (one address per page).
- **Currency**: `CurrencySuggestion`, `DisplayCurrency` + `PricingCatalog`. The fixed catalogue contains HUF/EUR/USD/GBP prices for every plan and interval, with annual prices at 10× monthly and no FX conversion. Browser locale only suggests the display currency; language and currency preferences remain independent. Checkout requires HUF for HU billing and EUR/USD/GBP otherwise, resolves amount and Stripe Price ID on the server, and ignores browser amounts, Price IDs, and market values. Existing subscriptions retain their actual Stripe Price, amount, and currency.
- **Preference**: `users.locale` (nullable, one small migration, rolled back and forward on SQLite and MySQL 8.4). Written only on the signed-in customer's own login; no id is ever read from a request; owner and operator logins store nothing.
- **Translated** (Hungarian, exact keys of the English files): `account`, `backups`, `admin_access`, `security`, `site_health`, `connector` (customer login and portal), plus Laravel's `validation`, `auth`, `passwords`, `pagination` and `lang/hu.json` (404, 403, 419, 429 and other default pages). Customer login, activation (including invalid and used links), reset, the portal (dashboard, websites, onboarding, connection, backups, restore, admin access, security, subscription, billing, profile) and its states.
- **Not translated, on purpose**: Owner Admin, Operator Console, staff invitations (English by design); **emails** (activation, welcome, payment, subscription): they use `emails.php`, and are sent by webhooks where no language exists. Translating them needs the language stored at checkout; a small separate milestone. The restore and WordPress-admin confirmation forms do not carry typed text across a switch (a conscious confirmation should not be restored).
- CI run #9 (`8afa9d6`, https://github.com/zsoltacsai/wpcaregrid/actions/runs/37238619476): all 5 jobs green; server SQLite and MySQL 8.4: 651 tests each, 0 skips (real S3 and SFTP); connector 169 tests each (5 and 1 skips as before); gitleaks clean, audits clean, build clean.
- Tests: `CustomerLocalizationTest` (35): languages, selector, refusal of unsupported codes, tampered cookie, foreign return address, form input, staff areas English, HU → HUF, EN currencies (a euro price fixture proves the selector appears only when prices exist and never in Hungarian), forged currency / amount / Price ID / market, subscription amounts unchanged, prices in both languages, login and auth messages, activation and reset, error pages, every portal page in both languages with no English sentence on the Hungarian page, saved preference and tenant isolation, the default does not leak between requests. Playwright (`tests/e2e/localization.spec.ts`, 8) against the local app: public pages, pricing, checkout, login, 404, mobile selector with the keyboard, customer area and a new browser keeping the saved language. Mutation-checked.
- Found and fixed while building it: `App::setLocale()` rewrites `config('app.locale')`, so a Hungarian request would have made the next request in a long-lived worker Hungarian too (the default now has its own key); a form-associated selector in the header would have taken over the Enter key of the page's form (the selector keeps its own form and carries the values with JavaScript instead).

## Hungarian public content — COMPLETE (built-in copy)

Done 2026-10-04. The English site was complete; Owner Admin showed every Hungarian section as *Missing* (23 of 23: 13 homepage, 2 site (navigation, footer), 6 plan wording, 2 SEO) because `lang/hu` did not exist, and public pages in Hungarian fell back to English section by section.

- Mechanism: the editor state comes from `ContentState::of()` (`Section::builtIn($locale)` = `lang/{locale}`), so the warning is real, not a display switch. It is gone because Hungarian built-in copy now exists, the same way the English content is stored (no database rows, nothing to seed or publish per environment; the owner's published text still wins).
- Added: `lang/hu/{home,pricing,checkout,dashboard,status,countries,account}.php`: 375 Hungarian texts, with exactly the keys of the English files (account: only the 7 keys the public order pages use). 7 FAQ items, 5 navigation items, 17 plan feature labels, homepage and pricing SEO titles and descriptions, footer and legal link labels. Beyond the 23 content sections, the homepage demo dashboard, the pricing table and the order pages are Hungarian too, so a Hungarian page shows no English.
- Not changed: `lang/en`, `config/pricing.php`, Stripe, pricing engine, subscription logic, content architecture, design, routes. Prices on Hungarian pages are the configured ones ("8 990 Ft / hó", "189 900 Ft / év"; annual = ten monthly payments, "két hónap ingyenes"; "végleges árak: áfát nem számítunk fel").
- Left in English on purpose: customer portal, owner and operator areas, emails (not public content; Laravel falls back key by key). `account.php` in Hungarian therefore holds only the public order-page keys. Brand and product names and the plan names Basic, Business, Secure stay as they are. The English WooCommerce plan descriptions still say "smaller WordPress sites" (an English copy quirk, translated faithfully, not altered).
- Found in the browser check (mobile 375, tablet 768, desktop 1280): the compact dashboard title was truncated in Hungarian ("Weboldalak áttekintése" → "Weboldalak"); the demo log lines are single-line by design in both languages.
- Tests (`HungarianContentTest`, 9): every section built-in in both languages and not *Missing*; Hungarian files have exactly the English keys; no Hungarian text identical to English (except named brand/identifier texts), none empty, no lost `:placeholder`; Hungarian pages render without fallback (`lang="en"` absent, no English left on `/`, `/pricing`, checkout); prices are the configured ones; English rendering unchanged; Hungarian drafts do not leak and published text wins; Owner Admin lists show no *Missing*; a deliberately missing language (`de`) is still reported. The fallback tests in `ContentManagementTest` now use that `de` fixture instead of Hungarian. Mutation-checked (an English text, a removed key, a lost placeholder each fail).

## Staging — PREPARED (documented and verified locally), NOT DEPLOYED

Target: `staging.wpcaregrid.com`, Ubuntu 24.04 x86_64, 2 vCPU, 4 GB RAM, 80 GB SSD. Nothing is deployed; no server access has been given. The procedure is docs/DEPLOYMENT.md "Staging" (server packages, `.env`, nginx, Stripe endpoint, checklist) plus "Rollback".

Audit (2026-10-04) against the code, not memory:

- **No application change is needed for staging.** A fresh copy of the repository installed with `composer install --no-dev` built, migrated, packaged the connector, built all four caches, rolled back and re-migrated, and ran `system:check`; with the staging values (`APP_ENV=production`, `APP_DEBUG=false`, https `APP_URL`) secure cookies, forced HTTPS, HSTS and connector HTTPS were on, Stripe live mode, remediation, operator full admin and live restore off, and `system:check` exited 1 until the scheduler, Stripe, storage and mail are configured (the intended gate).
- Versions: PHP 8.4 and MySQL 8.4 LTS are what CI tests, but Ubuntu 24.04 ships PHP 8.3, MySQL 8.0 (end of life) and Node.js 18 (Vite 8 needs ≥ 20.19 / 22.12): the server needs `ppa:ondrej/php`, the MySQL APT repository (8.4 LTS) and NodeSource 22.x.
- Extensions: from `composer check-platform-reqs --no-dev --lock` plus the application's own use (intl for `Number::fileSize`, zip for `connector:package`, pdo_mysql, pcntl for worker timeouts); `sodium` and `posix`, listed before, are not required.
- Staging runs `APP_ENV=production` (the production safeguards are tied to that value) and is told apart by `APP_URL` and `APP_NAME`; nginx adds `X-Robots-Tag: noindex` (the marketing pages say `index,follow`).
- Mail: SMTP or Amazon SES work with the installed packages; Laravel's postmark/resend API transports do not (their packages are not installed). The sender domain needs SPF, DKIM and DMARC.
- Backups: S3 settings `BACKUP_S3_*`; no application-level encryption key (TLS in transit, `BACKUP_S3_SSE=AES256` at rest); retention has no default (nothing deleted until `BACKUP_RETENTION_*` is set).
- Docs corrected: cron runs as `www-data`, artisan commands as `www-data` or with default ACLs on `storage/` and `bootstrap/cache/`, a database dump before every migration, a rollback procedure.

External prerequisites (owner actions, not code): the server and SSH access, the DNS record, a read-only GitHub deploy key (private repository), an SMTP provider with a verified sender domain, an S3-compatible bucket with a bucket-limited key, a staging Stripe webhook endpoint (and deleting the old local tunnel endpoint).

## Stripe test mode — VALIDATED (local, through an https tunnel; CI green)

Validated 2026-10-04 against a Stripe test sandbox, from the local installation exposed through a temporary Cloudflare tunnel (Stripe needs an https webhook URL), with Mailpit as the SMTP catcher. Procedure and configuration: docs/STRIPE_TEST_MODE.md. **This is test-mode validation only; the platform is not PRODUCTION_READY.**

- Stripe: products WordPress and WooCommerce, 48 recurring TEST prices (12 HUF retained + 36 EUR/USD/GBP), webhook endpoint with the 9 events, coupon + promotion code `PILOT10` (10 % once). Run `pricing:verify-stripe` for all 48 before enabling checkout.
- Tax: Stripe Tax off, no tax rates, no tax behaviour on the prices; every session `amount_tax` 0 = the listed final price (Hungarian rule).
- Real purchases through `/pricing` and Stripe Checkout (test card): WordPress Business monthly (several runs), WooCommerce Business annual, WordPress Basic monthly with `PILOT10` (Stripe charged 809100 = 8 091 Ft). Each: one intent → one customer (local UUID, Stripe customer linked) → one login → one active subscription with the right plan, interval and HUF amount; activation, payment and "subscription active" emails with https `APP_URL` links; activation sets the password, verifies the email, single-use link; login; dashboard (plan, Active, "Connect your first website"); subscription page; first website entered onboarding.
- Refused / safe: international billing country (before Stripe), unknown and not-applicable promotion codes (local rule; the Stripe code itself is unrestricted), declined card (nothing created, no email), abandoned checkout (intent cancelled, session expired), success and cancel URLs from another browser and a forged session ID (no change), unsigned and forged webhooks (400).
- Webhook: every processed event redelivered twice with a valid signature → 2xx, no new rows or emails. Browser back before the webhook (endpoint paused): "Your payment is being confirmed", no account, no email; delivering the missed events later, out of order, provisioned exactly once.
- Failed payment (`pm_card_chargeCustomerFail`, plan change billed at once): Stripe `past_due` → local `past_due` with the new plan, `invoice.payment_failed` recorded, "Your payment did not go through" email, dashboard shows the payment problem and pauses onboarding.
- Cancellation: at period end → still active, "Does not renew"; immediately → `canceled`, cancellation email, "This subscription has ended".
- Formatting: "18,990 Ft" (en), "8 990 Ft" (hu, narrow no-break space); never smallest units.
- No Stripe secret, webhook secret or card data in pages, logs, the database, queued jobs or emails.

Found and fixed:

- Promotion redemptions were never counted, so `max_redemptions` never applied: now counted once when a paid checkout completes (regression test).
- The test suite read `APP_URL`, Stripe keys and Price IDs from the developer's `.env` (a tunnel URL broke a test; a real key could have reached Stripe): `phpunit.xml` now pins them.
- `pricing:verify-stripe` did not check the product a Price belongs to: `STRIPE_PRODUCT_WORDPRESS` / `STRIPE_PRODUCT_WOOCOMMERCE` added and checked.

Added: Playwright (`tests/e2e/stripe-purchase.spec.ts`, opt-in, not in CI), docs/STRIPE_TEST_MODE.md, a test that a failure while processing a webhook leaves nothing behind (no email for a rolled-back login) and the redelivery succeeds once.

Not done here: a real mail provider (Mailpit is a local catcher), a permanent webhook endpoint (staging needs its own for its `APP_URL`), Stripe live mode, invoicing.

CI for these commits (2026-10-04):

- Run #4 (`eeb1ada`, https://github.com/zsoltacsai/wpcaregrid/actions/runs/37229524459) failed on MySQL only: a new test compared the price draft's JSON keys in insertion order, and MySQL returns JSON object keys in its own order. Every other job passed.
- Fix `836316f`: the assertion compares the key set (what it checks: no browser-supplied field enters the draft). Test-only; reproduced and verified on a local MySQL 8.4 first.
- Run #5 (`836316f`, https://github.com/zsoltacsai/wpcaregrid/actions/runs/37230005110): **all 5 jobs green**. Quality: Pint, composer audit (app and connector harness) and npm audit clean, build OK, gitleaks over 23 commits: no leaks. Server SQLite and MySQL 8.4: migrations, caches, 605 tests each with 0 skips (`--fail-on-skipped`, real S3 via moto and SFTP via OpenSSH), `system:check`, HTTP smoke test (55 checks). Connector in WordPress 7.1.2: 169 tests each; SQLite skips the 5 MySQL-only tests, MySQL the 1 SQLite-only test (unchanged).

Completed afterwards (**Complete Stripe product validation**): the owner area enforces the same Product rule. `StripePriceVerifier::verify()` (the Price check, then the Product configured for the price's product type) is the one check behind `pricing:verify-stripe`, publishing a price and "Check prices in Stripe". The product type comes from the price being edited and the expected Product from `STRIPE_PRODUCT_*`, never from the form; a Price of the other product, or a missing `STRIPE_PRODUCT_*`, blocks publishing. Inactive prices publish without a Stripe check, as before. Checked against Stripe test mode: all 12 prices ok; a WordPress Price checked as WooCommerce (and the reverse) is rejected with its real Product. `phpunit.xml` now forces the Stripe and `APP_URL` variables in both `$_ENV` and `$_SERVER`, so neither `.env` nor an exported shell variable reaches the tests (StripeTestIsolationTest).

## In progress: Production Hardening, CI & Release Readiness — IN_PROGRESS (CI validation complete)

The code, tests, CI workflow and documentation of this milestone are committed and pushed, and **CI validation is complete** (first green run below). The milestone stays **IN_PROGRESS** and the platform is **not PRODUCTION_READY** until the remaining items are done; their current state is tracked in docs/RELEASE_CHECKLIST.md.

Done in the commit:

- CI on Linux (`.github/workflows/ci.yml`): quality (lint, Pint, composer/npm audits, build, gitleaks), server suite on PHP 8.4 × SQLite/MySQL 8.4 with real S3 (moto) and SFTP (OpenSSH) services, connector suite in real WordPress × SQLite/MySQL; missing services fail instead of skipping.
- `php artisan system:check`, security headers / HTTPS / secure cookies / CSP (staged), backup transfer queue safety, rate limits on every signed-in write route, scheduler `onOneServer()`.
- Bugs found and fixed: customer disconnect failed on MySQL (reason column too short; now widened and transactional), security scans and incidents stored non-existent user IDs (failed on MySQL), connector file restore refused every file on Windows hosts (connector 0.4.1), backup transfers could be picked up by a second worker, empty `.env` values switched off secure defaults (`CONNECTOR_REQUIRE_HTTPS=`), customer website page overflowed on phones.
- Docs: DEPLOYMENT.md, RELEASE_CHECKLIST.md, PILOT.md (with the local end-to-end run).

CI validation (2026-10-04):

- Run #1 (`050afe0`, https://github.com/zsoltacsai/wpcaregrid/actions/runs/37200352447) failed on CI configuration only: pipx links `moto_server` into `PIPX_BIN_DIR` (`/opt/pipx_bin` on GitHub runners), not `~/.local/bin`, so both server jobs stopped before the tests; gitleaks reported the fixed pairing credential and admin-access token of the connector test harness. Both WordPress jobs passed.
- Fix `3f01f5d`: moto path resolved from pipx; exactly those two dummy values allowlisted in `.gitleaks.toml`. No application code, test or assertion changed; no check disabled.
- Run #2 (`3f01f5d`, https://github.com/zsoltacsai/wpcaregrid/actions/runs/37215778931): **all 5 jobs green**.
  - Quality: lint, Pint, composer audit (app and connector harness) and npm audit clean, build OK, gitleaks over the full history: no leaks.
  - Server SQLite and MySQL 8.4: migrate / rollback / migrate, production caches, 593 tests each with 0 skips (`--fail-on-skipped`, real S3 via moto and SFTP via OpenSSH), `system:check`, HTTP smoke test (55 checks).
  - Connector in WordPress 7.1.2: 169 tests each; SQLite skips 5 MySQL-only tests, MySQL skips 1 SQLite-only test; symlink and permission tests ran in strict mode.

Still needed before the milestone is complete:

1. ~~Stripe test-mode configuration and an end-to-end test purchase~~ — validated locally (above); repeat PILOT.md step 4 on staging with its own webhook endpoint.
2. Staging server per DEPLOYMENT.md "Staging" (prepared, not deployed): HTTPS domain, MySQL 8.4, workers, cron, a real mail provider, S3 backup storage.
3. Restore rehearsal on a staging copy, then decide on `BACKUP_RESTORE_ENABLED`.
4. First-customer safety gates in PILOT.md on the real installation.
5. GitHub branch protection with the CI checks required.

## Test baseline (2026-10-05)

Linux CI (authoritative): see "CI validation" above.

Windows development machine:

- Server suite on SQLite: 726 tests, all pass except 7 explicit skips (6 S3/SFTP tests without local services, 1 Windows-only permission assertion).
- Server suite on MySQL 8.4 (local, a fresh database): 726 tests, all pass with the same explicit skips.
- WordPress connector suite (169 tests) on SQLite and MySQL 8.4: all pass; skips are MySQL-only/SQLite-only tests and explicit Windows symlink/permission limitations (strict in CI).
- Local end-to-end run with a real WordPress and connector 0.4.1: PILOT.md.
- Stripe test-mode browser E2E (Playwright, real Stripe Checkout): 6 passed, plus the delayed-webhook test (runs only with the endpoint paused): STRIPE_TEST_MODE.md.
- Run with `vendor/bin/phpunit -c phpunit.xml` (`php artisan test` breaks when the path contains `=`). Linux CI is authoritative for filesystem behaviour.

## Next milestone

Finish this one (list above). Next: deploy staging per DEPLOYMENT.md "Staging" once the server, DNS, deploy key, mail provider and bucket exist, then run its checklist and PILOT.md there. After that, per CLAUDE.md §29: real backup storage, transactional email, controlled pilot onboarding.

## Blockers

- Staging cannot be deployed until these exist (owner actions): the server with SSH access, the `staging.wpcaregrid.com` DNS record, a read-only GitHub deploy key, an SMTP provider with SPF/DKIM on the sender domain, an S3-compatible bucket and key. Optionally a vulnerability feed licence. Stripe test mode is set up (sandbox keys only in the local `.env`).

## Pending manual configuration

- Production `.env` per DEPLOYMENT.md (`APP_ENV=production`, `APP_DEBUG=false`, https `APP_URL`, MySQL, mail, storage, Stripe); never commit it.
- `php artisan migrate --force`, `php artisan connector:package`, `php artisan owner:user …`.
- Supervisor for the two workers, cron for `schedule:run`, nginx with TLS.
- Stripe (staging): copy the test keys and the product/price IDs into the staging `.env`, create a webhook endpoint for the staging `APP_URL` (12 events, STRIPE_TEST_MODE.md) and set its secret, run `pricing:verify-stripe` (STRIPE_TEST_MODE.md). The temporary local tunnel endpoint is disabled in Stripe; delete it when no longer needed.
- Backup storage and staging disk; nightly backup of WP CareGrid's own database.
- Pilot sites: `WP_CAREGRID_QUARANTINE_DIR` outside the web root.
- GitHub: branch protection with the CI checks required.

## Important decisions

- Conservative defaults stay: `SECURITY_REMEDIATION_ENABLED=false`, `ADMIN_ACCESS_OPERATOR_FULL_ADMIN=false`, `BACKUP_RESTORE_ENABLED=false`; `system:check` shows any that is on.
- Unified Site Health is the only health calculation; unknown is never healthy.
- Customer, operator and owner areas use separate guards; one login never opens another area (AuthorizationMatrixTest covers every route).
- Backup transfers run on their own queue connection (`backups`) whose retry_after exceeds the transfer timeout.
- CSP is staged (off → report-only → enforce) so it cannot break the application unnoticed.
- Windows-only filesystem limitations skip with an explicit reason locally and fail in CI (strict mode); production code is never weakened for them.
- Prices: config/pricing.php is the baseline; owner-published prices override it for future checkouts only.
- Coupons, PROBONO and recovery offers are owner-only commercial tools. PROBONO is not a `PlanTier` and has no price; its backup capability is explicitly off. A recovery offer is a one-time payment from a stored price and is never a subscription or a security finding.
- Stripe: one Product per product type (WordPress, WooCommerce), one Price per plan × interval × market; one check (`StripePriceVerifier::verify()`: amount, currency, interval, active, Product) for the command, owner publishing and the owner's Stripe check. Promotion codes need a local rule row and a Stripe promotion code; local rules decide eligibility, Stripe applies the discount.
- Staging runs `APP_ENV=production` (the production safeguards are tied to that exact value); it is identified by `APP_URL`, `APP_NAME` and Stripe test mode, never by a weaker environment name.
- Tests never use the developer's Stripe keys (`phpunit.xml` pins them empty); the real-Stripe browser E2E is opt-in and outside CI.

## Számlázz.hu Milestone 6 — controlled synthetic TEST E2E (2026-10-08)

**Current status: multi-run authorization fix in local implementation; no provider POST performed.** The initial global one-shot unique slot made the run table unusable after run1 was rejected. The change preserves that immutable historical row, assigns each newly authorized run a fresh unique execution slot and external reference, records history in Owner UI, and keeps at most one unresolved run active behind a DB-locked control row. Each run still has its own fresh Owner account/seller attestations and separate single-submission confirmation; rejected/issued runs remain visible and permit a later independently authorized run. An ambiguous/submission-started run blocks new preparation pending read-only reconciliation. The additive control migration has not been applied; no staging deployment or new provider request has occurred.

Before calling the provider, complete CI, review the staged-only configuration and protected backup, deploy the exact green SHA, apply the additive migration, and have the Owner verify the account is still in TEST mode and that the stored key is associated with that TEST account immediately before confirming. Számlázz.hu documents test-account setup but no independent non-mutating API mode check; this status must not be presented as provider-verified. After the single test, retain the audit row and restore `SZAMLAZZ_SYNTHETIC_TEST_ENABLED=false`, `SZAMLAZZ_PROVIDER_ENABLED=false`, `SZAMLAZZ_DRY_RUN=true`, and `SZAMLAZZ_ISSUANCE_ENABLED=false`. Normal tax approval remains unresolved and production issuance stays blocked.

## M147-B status — 2026-10-18

M147-A is merged at `a84d03146ac3ba0ba8c47301f61be41052903905`; merged-primary CI run `39105703168` passed 7/7. M147-B PR #121 merged at `0699374432afeb26e036a87477c9a0cad5c5518b`; final-head CI `39109648655` and merged-primary CI `39110282933` both passed 7/7. The tracked secret-path checker was re-audited and a disposable Git subprocess regression was added. Five filesystem-safe hostile path cases passed locally on Windows; the full ten-name newline/control corpus passed on test/source head `a3080a7af802f0dd96f1f6b548233b555f989399` in run `39107517613`. The Owner-approved M146-F08 disposition is closed only for this checker output path; live GitHub command parsing remains untested. No staging/production, live scan/feed, secret, customer or M12 gate access occurred. AS-16 remains open. M147-C and later stages are not started. The six M147 stages and readiness conditions are in the [closure report](../reports/m14-security/m14-7-b-closure-report.md).

## M147-C candidate status — 2026-10-18 (historical checkpoint before closure)

M147-C had separate Owner Level 2 authorization for local synthetic security-engine validation. Work was on `codex/m147-c-security-engine-validation`, based on authoritative primary `d863da22d3439f2fa52a9988297e7b19a4c31f36`. Focused Laravel security suites passed 98 tests / 1,124 assertions; the disposable WordPress 7.1.3 + SQLite Connector security integration suite passed 22 tests / 159 assertions. Candidate `1dc8c93a96640a251d0744927ff963e01a6544f9` passed exact-head CI run `39116313678` 7/7, including the Server MySQL process/concurrency gate. At this M147-C candidate checkpoint, a subsequent evidence-status documentation update was awaiting its own exact-head run and Owner review; PRs #123/#124 later closed that stage, as recorded below. The candidate added bounded and redirect-disabled feed sync, strict feed parsing and atomic index replacement; preserved partial status for unknown component versions; and prevented incomplete scanner coverage from producing Healthy posture. Details, test limits and findings are in [M147-C execution evidence](../reports/m14-security/m14-7-c-execution-evidence.md). No live feed, external scan service, browser test, staging, production, customer site, real credential, remote backup, M12 gate read or Level 3 activity occurred. AS-16 remains open; the six live M12 values remain unverified. At this M147-C checkpoint, M147-D and later stages had not started.

## M147-C formal closure — 2026-10-18

PR #123 merged through the active primary ruleset at `5ec7ac4d2449d4eb95d98b108210607c40c847ce`. Exact PR-head CI run 39117328446 and merged-primary CI run 39118627595 passed 7/7; Server MySQL process/concurrency passed in both. The earlier M147-C status paragraph above records the candidate-time state and is historical; this section is the current status. See the [formal closure report](../reports/m14-security/m14-7-c-closure-report.md) for the full coverage matrix and residuals.

M147-C is closed for bounded local synthetic validation. At this M147-C closure checkpoint, M147-A/B/C were closed and M147-D/E/F had not started. M14.7 is approximately 50% complete by stage count, not by security assurance. M14.8 is not ready. No staging, production, customer, live-feed, real-secret, backup, restore, remediation, browser, or destructive operation occurred. The six live M12 gate values remain UNKNOWN and unchanged. AS-16 remains open.

## M147-D authorization checkpoint — 2026-10-18 (historical)

M147-D Level 2 local synthetic attack-path validation is in progress on a dedicated branch from verified primary `b392c5c3f4a934886b574e59ceb67d1dfe04c894`. The planning-first inventory is recorded in `reports/m14-security/m14-7-d-execution-evidence.md`. No M147-D outcome or finding closure is claimed yet. M147-A/B/C remain closed; M147-E/F and M14.8 have not started. No staging, production, customer-site, live feed/service, real backup/restore/remediation, or deployment action is authorized or reported. The six live M12 gate values remain UNKNOWN.

## M147-D local validation candidate checkpoint — 2026-10-18 (historical)

M147-D used a source-grounded inventory followed by existing synthetic Laravel feature suites (no duplicated test harness). The local focused runs completed 471 tests, 5,635 assertions, 12 skips and zero failures after the frontend manifest was built; nine local backup cases and three Stripe-focused cases were skipped, so those cases are not claimed. No new Critical/High defect was reproduced and no runtime code was changed. Cross-tenant website/backup, role checks, Connector site binding/job result idempotency, synthetic signed Stripe cases, CSRF/route policy, selected XSS escaping, selected incident/remediation flows, fake feed transport and Owner AI configuration tests passed within their explicit assertions. Browser E2E, full SSRF/DNS rebinding, exhaustive XSS surfaces, every incident/backup side-effect combination and live operational state remain untested or partial. M147-F04 remains open; AS-16 and other existing findings retain their prior dispositions. Exact-head CI and Owner review were pending at this candidate checkpoint. See [execution evidence](../reports/m14-security/m14-7-d-execution-evidence.md). No staging, production, customer-site, external service, real credential, real backup/restore/remediation, M12 gate or deployment action occurred.

## M147-D formal closure — 2026-10-18

PR #125 was merged through the active authoritative-primary ruleset at `bc0a4e536abfd573b5b34d5e2152dcf15ad80c80`. Exact PR-head CI run [39122868939](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39122868939) passed 7/7 on `28f92ee4238efad64345eba944531d652e194963`. Exact merged-primary CI run [39124920641](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39124920641) passed 7/7 on the merge SHA. The required Server MySQL process/concurrency step passed in both runs. The formal status is **M147-D CLOSED for bounded local synthetic validation only**; it does not mean the broader attack-path campaign or operational scanner validation is complete. See [M147-D closure report](../reports/m14-security/m14-7-d-closure-report.md) and [M147-D execution evidence](../reports/m14-security/m14-7-d-execution-evidence.md).

M147-A/B/C/D are closed within their documented scopes. M147-E and M147-F have not started. M14.7 is estimated at approximately 65% implementation progress, not a security-assurance score. M14.8 is not ready. AS-16 and the open findings listed in the closure report remain open. The six live M12 gate values remain UNKNOWN and were not read or changed during M147-D closure. No staging, production, customer-site, live-service, real-secret, payment, backup/restore, remediation, destructive, or deployment operation occurred.
Local-only follow-up: the Windows OpenSSH build lacks the KEX named in the failed RO-00 attempt; a Git-bundled OpenSSH candidate advertises it but requires package-provenance verification. No retry or network contact occurred. See [local SSH diagnostics](../reports/m14-security/m14-7-e2a-local-ssh-diagnostics.md).


## M147-E.2a RSA reconciliation — 2026-10-18 19:16 UTC

A helyi publikus kulcs friss ellenőrzése `SHA256:Cy8+tFoYq7gsUPjpPBCqnNOvdzksvB6VsLE4AwdunkU` értéket adott; ez pontosan egyezik az Owner legutóbbi, teljes értékű Rackforest-console megerősítésével. A lokális adatot a helyi `id_rsa.pub` nyilvános fájlból, a provenance-ellenőrzött Git for Windows `ssh-keygen.exe -lf … -E sha256` kapcsolóival számoltuk. Az Owner külön forrásként közölte, hogy a szerveren a root és deploy `authorized_keys` ugyanazt az ujjlenyomatot adta. **PUBLIC KEY FINGERPRINT MATCH: PASS**; ez nem Codex által végzett szerverellenőrzés.

A korábbi malformed `SHA256+tFo...` érték és az akkori UNKNOWN/mismatch eredmény történeti bejegyzés marad, nem írjuk át. Privátkulcs-elérhetőség, SSH-hitelesítés, `deploy` account-jogosultság, RO-01–RO-04 futás és minden M12 gate továbbra is UNKNOWN / NOT EXECUTED. M147-E.2b NO-GO / NOT AUTHORIZED. Nincs staging kapcsolat vagy remote parancs ebben az utólagos lokális ellenőrzésben.

## M14.7 full-closure assessment reconciliation — 2026-10-18

**Current disposition: PARTIAL / OWNER ACTION REQUIRED.** Earlier snapshots remain historical. Authoritative primary is 9e11c2035cd343b8cc1615fee4dbcf4a34c16cd9. PR #129 remains open and unmerged at reviewed head 3a525fdfe548b0b24915a0bb6424bba8a6d9264e; exact-head run [39158228230](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39158228230) passed 7/7. The Server MySQL Required MySQL process-concurrency gate step passed.

The local public id_rsa.pub fingerprint was freshly recalculated as SHA256:Cy8+tFoYq7gsUPjpPBCqnNOvdzksvB6VsLE4AwdunkU, exactly matching the complete value in the Owner's latest closure record. The Owner reports the same fingerprint from the Rackforest console for both root and deploy authorized_keys. This is public-key identity evidence only. A local private-key file exists by metadata, but its contents were not read; usability, SSH authentication and account authorization remain UNKNOWN.

The Owner independently confirmed ED25519 host fingerprint SHA256:7eMFqVIvoAipy7heD3YliZer0orFjSv4N/Ep5Ku7irQ from the Rackforest console and stated that it matches the previously observed keyscan result. The original RO-00 attempt failed against its then-supplied, mistranscribed expected value; later Owner confirmation reconciles the identity but does not rewrite that historical run as passing its original gate. No new network request occurred.

RO-01–RO-04 were not run; their authorization record remains draft because the SSH account, credential-use mechanism and a new execution window are not approved. RO-05–RO-09 were not run. The six live M12 values remain UNKNOWN. No live scanner/feed validation or operational side-effect check occurred. M147-A/B/C/D remain closed within their documented scopes; M147-E.1 remains planning-only closed; M147-E.2a is PARTIAL/BLOCKED; M147-E.2b is NOT AUTHORIZED; M147-F has not started; M14.8 is NOT READY. M14.7 estimated implementation progress remains approximately 65%, not a security-assurance score.


## M14.7 current evidence update — 2026-10-18

PR #129 remains open and unmerged. Its code head `049a08bdd2377d82e7f29bce7a319c0c3768dc4c` passed exact-head run [39160827416](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39160827416), 7/7. The explicit Server MySQL process/concurrency gate passed. Connector MariaDB completed 211 tests with 1,834 assertions, 3 skipped and no failures. The test-harness-only CI-REL-01 diagnostic patch reports worker exit/running state when synchronization output is missing; it neither changes runtime application code nor relaxes timeout/assertions. Earlier timeout and intermediate correction failures remain in the audit trail. Root cause remains unknown; CI-REL-01 stays OPEN.

M147-A/B/C/D remain closed within their documented scopes; M147-E.1 remains planning-only closed. M147-E.2a is PARTIAL/BLOCKED: RO-00 identity was later reconciled from Owner evidence, but RO-01–RO-04 were not run; RO-05–RO-09 were not authorized. All six live M12 gate values remain UNKNOWN. No operational scanner validation has occurred. M147-E.2b is NOT AUTHORIZED; M147-F is NOT STARTED; M14.8 is NOT READY. Overall implementation estimate remains about 65%, not a security-assurance measure. Full M14.7 closure is not claimed.

## M14.7 integrated local validation candidate — 2026-10-19

PRs #129 and #130 remain open and unmerged. Their current exact-head CI runs 39170388169 and 39237437478 passed 7/7 each, including the Server MySQL process/concurrency gate; these are not runs for the combined candidate. Local candidate `codex/m147-pr-integration-review` combines both PR heads from primary `9e11c2035cd343b8cc1615fee4dbcf4a34c16cd9`, resolves their overlapping evidence/test changes, and includes bounded audit-runner and browser-initialization corrections. The full local browser suite passed 14/14 on candidate ancestor `57ccb42a55c5cbe9220a40530685fa91a2a40173`; the combined Laravel run passed 1,413 tests / 20,548 assertions with 25 environment-dependent skips; audit-runner tests passed 8/55 assertions; npm tests passed 20/20. Stripe-dependent browser flows and unavailable local database/service cases were not executed. Exact CI on the final pushed candidate is required before review.

This is a local validation candidate, not milestone closure. PR #131 exact-head run 39243862900 passed 7/7 on `66060cbdd1acf0379fb63af416001a898832db72`, including the Server MySQL process/concurrency gate; the Quality job's Gitleaks scan also passed. This project-status documentation update requires a new exact-head CI run. No staging connection, RO command, M12 gate read, live feed, scanner, customer/production access, backup/restore, deployment, or M14.8 work occurred. All six live M12 gates remain UNKNOWN. AS-16/M147-F01, M147-F02/F03/F04/F05/F06/F08 and CI-REL-01 remain open at their recorded boundaries. See [the integration candidate review](../reports/m14-security/m14-7-integration-candidate-review.md) for test methods, overlap decisions, skips and residual risks. M14.7 remains PARTIAL; M14.8 is NOT READY.

## M14.7 staging evidence and feed publication review — 2026-10-19

PR #131 is merged on primary `5e1e8f68951b2925e57dd406a9b3fcd1a7923799`; merged-primary run [39255687374](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39255687374) passed 7/7, including the Server MySQL process-concurrency gate. Owner-provided staging observations are appended in the E.2a evidence reconciliation; all six M12 gates were reported FALSE for that one staging configuration/readback only. The original output, exact timestamp and audit identifier are not archived; this does not close M147-F02. The observed staging checkout `be427a17320ca7aba9ec292d2c288813df5f7c07` is 104 commits behind primary, so it cannot validate primary scanner changes. Codex made no staging connection or operational change.

PR #132 adds a focused fix for feed publication integrity. The prior two-rename sequence could leave a new raw cache beside the last-good index if the second rename failed; repository search shows scanner code reads only the index. The corrected candidate keeps the raw download temporary, removes a legacy regular-file cache before publishing, and performs one checked same-filesystem atomic rename for the authoritative index. Injected pre-rename failure preserves the last-good index; a follow-up successful sync recovers. A local two-process publisher test observed only complete JSON documents. WSL PHP 8.4.26/PHPUnit 12.5.36: focused feed/posture 17 tests / 858 assertions; full Security feature suite 105 / 2,503; Pint passed. This is local synthetic evidence, not live-feed or staging validation.

At this status update PR #132 is OPEN and unmerged. Its prior head's 7/7 run does not validate these new changes; current exact-head CI must be verified after push. M147-F07 remains OPEN for command-level ordering/freshness and live-feed/operational gaps. CI-REL-01 remains OPEN because one green CI run does not establish the root cause or reliability acceptance criterion. M147-F02 remains OPEN despite the Owner-reported single-session gate readback. M147-E.2b is NO-GO / NOT AUTHORIZED; no staging scanner, feed download, queue, incident, notification, backup, restore, configuration change or deployment occurred. M14.7 remains incomplete; M14.8 is NOT READY.


## GO-20.1 npm advisory exception — 2026-11-17

PR (draft, not merged): replaces the bare `npm audit --audit-level=high` Quality step (GitHub and GitLab fallback) with `scripts/npm_audit_gate.py`. Scope: only GHSA-fc5q-39xc-vjpf (picomatch ReDoS, source 1247710, `<=4.0.7`, no patched version; six high entries all propagating from it, all dev-only build tooling). Owner GO-20.1, **expires 2026-12-01**. The gate fails closed on malformed output, any other or critical advisory, a production path, expiry, or a published stable picomatch newer than 4.0.7. Policy: `config/security/npm-audit-exceptions.json`; details and removal procedure: `docs/SECURITY_EXCEPTIONS.md`. Test: `scripts/tests/npm-audit-gate-test.py` (65 tests, no network). AppSec review hardening (F1-F8): audit always runs with `--include=dev/optional/peer` and fails if 0 dev deps were scanned; policy `known_stable_versions` and real-fix detection auto-invalidate; effective severity cross-check; hard `MAX_EXPIRY`; offline flags refused in CI; GitLab fallback mirrors the GitHub step (report, sha256, gate status); log output neutralised. The raw audit report is printed in the CI log, not uploaded as an artifact, because `ci-supply-chain-policy-test.py` forbids `upload-artifact` in `ci.yml`. Second AppSec review (R1-R7) fixes: GitLab quality job no longer uses a bare `exit` (single shared shell would skip Gitleaks; single-shell simulation test added); lockfile scope check fails with "audit scope incomplete" when no advisory is reported although a vulnerable picomatch is locked (real npm 11 reports dev=95 even with dev omitted); `allow_abbrev=False` and CI refusal decided on parsed values incl. `--root`; `known_stable_versions` pinned in tests; severity follows string `via` chains; GitHub log wraps the raw report in `::stop-commands::` markers; real `fixAvailable` values documented (laravel-vite-plugin 0.2.4, vite 6.2.7). `fixAvailable` is now consulted only for the advisory-owning entry (npm 10 reports fdir `true`); verified with real npm 10.9.10 and 11.20.0. Test: 65 tests. Pending: Owner review/merge; renewal or removal before 2026-12-01. **CLOSED 2026-11-18:** GHSA-fc5q-39xc-vjpf was withdrawn upstream (GitHub advisory database, 2026-11-18: "withdrawn because it is a security issue"; CVE-2026-112366). `npm audit` then reported zero vulnerabilities for the unchanged lockfile, and the gate's scope canary failed closed ("audit scope incomplete") because it expected the lockfile's vulnerable picomatch to stay visible. Per the exception's documented removal procedure, the gate machinery (`config/security/npm-audit-exceptions.json`, `scripts/npm_audit_gate.py`, `scripts/tests/npm-audit-gate-test.py`) was removed and the plain `npm audit --audit-level=high` step was restored in `.github/workflows/ci.yml` and `.gitlab-ci.yml` (GO-20.35 round 5). No threshold was lowered; no dependency change was needed. Register: docs/SECURITY_EXCEPTIONS.md.


## Production pilot: first verified customer backups and release state (2026-12-06, production)

- **Live release:** `cb495a60d0d277de5f8e166225b1f6eb27914c1d` (PRs #527 MariaDB 11.4, #529 connector download, #530 privacy page GET, #531 delivery evidence grace, #528 Connector 0.4.9, #532 backup preflight UX, #534 Site Health refresh, #533 cron nudge). Connector 0.4.9 ZIP installed on production (built from `ba24b1c7`).
- **First verified customer backups:** pilot site backups 12, 13, 14 and 15 reached `verified` (database + files, 4 MiB chunks). Backup 11 failed `UPLOAD_REJECTED`.
- **Root cause of the first failure (production infrastructure, not in the repo):** nginx answered `413` to connector chunk PUTs because `client_max_body_size` defaulted to 1 MiB. Fixed on the production vhost `/etc/nginx/sites-available/wpcaregrid-production` by setting `client_max_body_size 9m;` at **server level** of the public server block (the first attempt inside `location = /index.php` had no effect because the size is evaluated on the original request before the internal redirect). The limit must stay above `backup.upload.max_chunk_size` (8 MiB). `docs/DEPLOYMENT.md` already documents a body-size limit for backup chunks; the production vhost had missed it. Any new production host must carry it at server level.
- **WP-Cron dependency:** the Connector polls through WP-Cron, which only runs on visits. Since #533 the server nudges the website's `/wp-cron.php` (empty `doing_wp_cron` value; a timestamp value does not wake WordPress) when a job is queued. Measured on the pilot: compatibility check completed in about 5 s instead of 5-9 min. Needs the database queue worker and atomic cache locks (both present: `QUEUE_CONNECTION=database`, `CACHE_STORE=database`). A real system cron remains the better setup for customer sites; onboarding guidance still to be written.
- **Release flow facts:** the first helper `deploy` after `stage` consistently returns HOLD `file_mode_invalid`; repeating the same deploy op is accepted. `collect39.py` needs free `/tmp` (tmpfs quota). The Connector ZIP is not part of releases: build from a clean checkout of the release SHA with `php artisan connector:package`, install as root (www-data, 0640, dir 0750), verify with `ConnectorPackageArtifact::verify()`; repeat after every Connector version bump.
- **Customer-facing limits still true:** restore stays unavailable (no reviewed host-isolation provider reported); the customer wording was simplified by #536 (see below). Owner and operator consoles remain closed in production until the end of the pilot tests (needs a separate security review and an owner decision). Privacy export/rectification routes stay closed until the production export prerequisites are verified.
- **Open items:** persist the nginx setting in deployment automation; onboarding note for a system cron / `DISABLE_WP_CRON`; initial security scan and one manual Wordfence sync after cooldown; legacy supervisor programs `wpcaregrid-backups` / `wpcaregrid-default` are FATAL (out of scope, the `wpcaregrid-production-*` ones run).
- **Update (later 2026-12-06):** live release is now `b7b918ef87cf3c2aaa6e6824450ebb0d60064b91` (#537 scanner rule fixes + #538 signed automatic Connector updates, Connector 0.4.10 ZIP installed on production). Pilot site needs one manual 0.4.10 reinstall; automatic updates stay off until the Owner provisions an offline Ed25519 key (docs/CONNECTOR_UPDATES.md). Reviews for #538 were done with DeepSeek V4.1 Flash while the Codex usage limit was active.


## Customer restore-unavailable wording (2026-12-06)

Customer-visible texts for this reason no longer expose the internal "reviewed host-isolation provider" / destructive-restore rationale and promise no downloads (downloads are a separate, currently disabled setting). Per key (en, hu):

- `backups.account.restore_isolation_unavailable` (backups page): restore is not available for this website yet, existing backups are kept, contact support to have the site restored.
- `backups.refusals.RESTORE_ISOLATION_UNAVAILABLE` (restore form and refused POST): restore is not available for this website yet, existing backups remain available. No support sentence.
- `compatibility.reasons.RESTORE_ISOLATION_UNAVAILABLE` (shared compatibility panel): only "restore is not available for this website yet". The panel is shared, so the operator console's panel row shows this neutral text too; the technical reason stays in the operator notice/refusal (`lang/*/operator.php`) and the raw code in the operator technical-details block.

Behaviour is unchanged: restore stays blocked until a reviewed isolation provider is reported and `BACKUP_RESTORE_ENABLED` is approved. `tests/Feature/Backups/RestoreIsolationWordingTest.php` pins this wording (added with Connector 0.4.11 follow-up).


## Production state after the pilot connector release (2026-12-06)

- **Live release:** `517dc648fe7b5d7397a775d14e586fbb5b2e8094` on `claude/ecstatic-wozniak-oemyuf`: #535 (pilot status docs), #536 (customer restore-unavailable wording), #537 (scanner rule fixes, rules 2026.12.1), #538 (signed Connector update channel, Connector 0.4.10), on top of #527-#534 (see the pilot section above).
- **Connector:** 0.4.10 is installed on the pilot site. Automatic Connector updates are implemented but **off**: they stay off until the Owner generates the Ed25519 keypair offline and supplies the public key (docs/CONNECTOR_UPDATES.md). 0.4.11 is pending in PR #539 (review follow-ups). Consequence of publishing 0.4.11 while automatic updates are off: a site still on 0.4.10 becomes an outdated connector: the compatibility check blocks backups, updates, restore and remediation for it (`CONNECTOR_UPDATE_RECOMMENDED`, `CapabilityEvaluator`) until 0.4.11 is installed manually; monitoring, security scans and admin access only warn. Plan the manual pilot-site install together with the 0.4.11 release.
- **First security scan on the pilot site:** 63 high `UPLOADS_EXECUTABLE_FILE` in `uploads/ip-geo-api` (leftovers of a removed IP Geo Block plugin; the owner deletes them), 127 low `IMAGE_PHP_TAG_IN_IMAGE_DATA` (statistical noise in image data), 5 low `UPLOADS_HTACCESS`. The Wordfence protective `.htaccess` false positive and the JPEG false positives seen before #537 are fixed. No finding has been confirmed as malware.
- **nginx upload limit (closed in the repository, this PR):** `php artisan system:nginx-upload-limit` reads an `nginx -T` dump and fails unless every HTTPS server block of the host has a server- or http-level `client_max_body_size` of at least `backup.upload.max_chunk_size` + 1 MiB (9m today) and no location lowers it. Recommended value for new hosts stays 16m (docs/DEPLOYMENT.md, now with the check in the staging checklist); production runs 9m, which passes, and was not changed. Run it on production and staging after each vhost change: `sudo nginx -T 2>/dev/null | php artisan system:nginx-upload-limit -`. Not yet run against the real production or staging nginx.
- **WP-Cron onboarding (closed in docs, this PR):** docs/CONNECTOR.md "Scheduling on the WordPress site (WP-Cron)": a real system cron requesting `wp-cron.php` every 5 minutes is recommended; sites with `DISABLE_WP_CRON=true` need one, otherwise heartbeat and scheduled polls never run and only best-effort server nudges wake the site. The existing en/hu `connector.delivery_delayed` note already gives the same order (system cron first, `DISABLE_WP_CRON` after). No new customer-facing strings.
- **Open items:**
  - Owner and operator consoles stay closed in production until the pilot tests finish.
  - Wordfence feed key rotation is an Owner action.
  - Scanner noise refinement for the low/low `IMAGE_PHP_TAG_IN_IMAGE_DATA` JPEG hits.
  - Laravel 13.45.0 shared-vendor refresh on the hosts.
  - Legacy supervisor programs `wpcaregrid-backups` / `wpcaregrid-default` are FATAL (the `wpcaregrid-production-*` programs run).
  - DMARC is still `p=none`.
  - Off-host copies of the backup encryption keys.
  - Privacy export/rectification routes stay closed until the production export prerequisites are verified.
  - Run `system:nginx-upload-limit` on production and staging and record the result.
  - Reviews: the Codex usage limit is active until 2026-12-11; DeepSeek V4.1 Flash does reviews meanwhile.
