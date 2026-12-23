# Production operator console gate

`App\Release\ProductionOperatorConsole` decides which operator console paths the `production_owner` release profile
lets through to the router. **It is closed by default.** Deploying the code alone changes nothing: every `/operator`
path keeps answering an empty 404 until the Owner switches it on.

The gate does not authorize anyone. It only stops requests before the router. Behind it, everything still applies:
the operator guard, mandatory MFA, the identity pin, per-route permissions (`can:operator.*`), scoped route bindings,
CSRF and the services' own switches.

Related: [OPERATOR_CONSOLE.md](OPERATOR_CONSOLE.md) (the console itself), [STAFF_MFA.md](STAFF_MFA.md),
[PRODUCTION_PILOT.md](PRODUCTION_PILOT.md), [PRODUCTION_OWNER_ACCESS_NEXT.md](PRODUCTION_OWNER_ACCESS_NEXT.md),
[PRODUCTION_HELPER_INSTALL_2_1_40.md](PRODUCTION_HELPER_INSTALL_2_1_40.md).

## Where it sits

```text
MarketingOnlyReleaseGate (global, before the router and the session)
  └─ production_owner: ProductionOwnerProfile::allowsRequest()
       identity + MFA required + HTTPS + Host wpcaregrid.com + no Forwarded/X-Forwarded-*
       + no method override (except the pilot profile form and the owner operator permission form)
       └─ owner auth paths | owner read surfaces | ProductionPilot | ProductionOperatorConsole   ← this gate
          | ProductionOwnerMutations (owner changes, see "Owner mutations")
            └─ live database probe (server UUID digest, wpcg_prod_main, port 3308)
```

The console inherits every identity, host, header, override and database check of the owner profile. It is inert on
any other profile: `production_operator_console_enabled` is only true when `production_owner` is eligible at
configuration load, exactly like the pilot.

## Switches

All are read from the shared `.env` and take effect only after the configuration cache is rebuilt.

| Variable | Default | Meaning |
|---|---|---|
| `PRODUCTION_OPERATOR_CONSOLE_ENABLED` | `false` | Strict boolean (`App\Support\StrictBool`): only `true`, `1`, `on`, `yes` enable it. The release helper 2.1.40 only recognises the exact value `true`; use that. |
| `PRODUCTION_OPERATOR_SURFACES` | empty | Lowercase surface names joined by single commas, no blanks, no empty items, no repeats. Empty: sign-in pages only. |
| `PRODUCTION_OPERATOR_EMAILS` | empty | The operators allowed to use the console, comma separated. Never committed; kept only in the host's `.env`. |
| `PRODUCTION_OPERATOR_WEBSITE_IDS` | empty | Website UUIDs, comma separated: the only websites the action surfaces `security_scan`, `backup_run`, `compat_check`, `backup_download`, `security_triage` and `update_run` act on (the pilot site). Empty or malformed: those surfaces stay closed, the rest of the console is unaffected. |
| `PRODUCTION_OPERATOR_SESSION_EPOCH` | `0` | A non-negative integer (`0`, `1`, `2`, …; no sign, blank or leading zero). Increase it to invalidate every operator session (see Sessions). |

**`.env` syntax.** Write every value unquoted and without blanks, for example
`PRODUCTION_OPERATOR_SURFACES=websites_read,backups_read`, and the empty value as `PRODUCTION_OPERATOR_SURFACES=`.
An unquoted blank (`websites_read, backups_read`) is a Dotenv syntax error: the application cannot boot and every
request answers 500, not the 404 a malformed list gives. A quoted list reaches the application (a blank inside it
closes the console), but release helper 2.1.40 reads only unquoted canonical values and HOLDs. The console switch must
be the literal `true` for the same reason; the application also accepts `1`, `on` and `yes`, the helper does not (this
stays so; the mismatch can only HOLD a release, never widen anything).

The console opens only when **all** of these hold. Otherwise the **whole** console is closed (every operator path,
sign-in included, answers 404). It is never narrowed to a guessed subset.

| Condition | Problem code when it fails |
|---|---|
| `SECURITY_REMEDIATION_ENABLED` exactly off | `security_remediation_not_off` |
| `ADMIN_ACCESS_OPERATOR_FULL_ADMIN` exactly off | `operator_full_admin_not_off` |
| `BACKUP_RESTORE_ENABLED` exactly off | `backup_restore_not_off` |
| Staff MFA required (`STAFF_MFA_REQUIRED` not explicitly false) | `staff_mfa_not_required` |
| At least one pinned e-mail | `operator_emails_missing` |
| Every e-mail item valid (one empty or invalid item invalidates the list) | `operator_emails_invalid` |
| Surface list canonical | `operator_surfaces_malformed` |
| Every surface name known | `operator_surface_unknown` |
| Session epoch a canonical non-negative integer | `operator_session_epoch_invalid` |

The three safety switches come from `App\Release\ProductionSafetySwitches` (compared with `=== false`).
`php artisan system:check` (and `--json`) shows a row **Operator console (production)**. On production this command
is the way to read it: Owner → System (`/owner/system`) is not an owner surface of the `production_owner` profile and
answers 404 there.

- not requested: OK, "Closed (default)";
- requested but closed: WARNING with the codes above (and `production_owner_not_eligible` when the profile is not
  eligible);
- open: OK, with the open surfaces, the **number** of pinned e-mails and the **number** of listed websites;
- open, but an action surface (`security_scan`, `backup_run`, `compat_check`, `backup_download`, `security_triage`, `update_run`) named without a valid website list: WARNING with
  `operator_website_ids_missing` or `operator_website_ids_invalid` (those surfaces stay closed).

No e-mail or other value is ever shown.

## Surfaces

`auth` is always part of an open console; naming it is allowed and changes nothing. GET entries also answer HEAD.
Every pattern is anchored and path-exact (`{uuid}` is a UUID, which is the route key of every bound model). A test
(`test_every_operator_route_is_classified`) fails when an operator route is added without being classified here or
in the never-open list.

| Surface | Method | Path | Route permission |
|---|---|---|---|
| `auth` | GET | `/operator/login`, `/operator/mfa`, `/operator/mfa/setup` | guest |
| | GET | `/operator/mfa/recovery-codes` | signed-in operator |
| | POST | `/operator/login`, `/operator/mfa`, `/operator/mfa/setup`, `/operator/logout` | guest / signed in |
| `websites_read` | GET | `/operator` (dashboard) | `websites.view` |
| | GET | `/operator/websites`, `/operator/websites/{uuid}`, `/operator/websites/{uuid}/monitoring` | `websites.view` |
| | GET | `/operator/activity` | `audit.view` |
| `backups_read` | GET | `/operator/backups` | `backups.view` |
| `security_read` | GET | `/operator/security`, `/operator/websites/{uuid}/security`, `/operator/websites/{uuid}/security/incidents/{uuid}` | `security.view` |
| `security_scan` | POST | `/operator/websites/{uuid}/security/scans` (start a scan), `{uuid}` in `PRODUCTION_OPERATOR_WEBSITE_IDS` | `security.scan` |
| `backup_run` | POST | `/operator/websites/{uuid}/backups` (request a backup), `{uuid}` in `PRODUCTION_OPERATOR_WEBSITE_IDS` | `backups.run` |
| `backup_download` | POST | `/operator/websites/{uuid}/backups/{uuid}/download/{files\|database\|manifest}` (internal support download of one stored backup object), `{uuid}` of the website in `PRODUCTION_OPERATOR_WEBSITE_IDS` | `backups.download` |
| `compat_check` | POST | `/operator/websites/{uuid}/compatibility-check` (read-only compatibility check), `{uuid}` in `PRODUCTION_OPERATOR_WEBSITE_IDS` | `websites.view` |
| `security_triage` | POST | `/operator/websites/{uuid}/security/triage` (group decision of low/low file findings), `{uuid}` in `PRODUCTION_OPERATOR_WEBSITE_IDS` | `security.manage` |
| `update_run` | POST | `/operator/websites/{uuid}/updates` (one plugin, theme or core update), `/operator/websites/{uuid}/updates/{uuid}/close-unknown` (close an unknown update outcome), `/operator/websites/{uuid}/updates/{uuid}/verification` (record a manual check), `{uuid}` in `PRODUCTION_OPERATOR_WEBSITE_IDS` | `updates.run` |

**`backup_download`** (Owner decision 2026-12-08: no customer restore promise at launch, staff help instead) is the internal
support download of one stored backup object ([BACKUP_ENGINE.md](BACKUP_ENGINE.md#operator-support-download-internal-owner-decision-2026-12-08)).
It is closed by default and **not** part of the production surface list: it opens only when the name is added to
`PRODUCTION_OPERATOR_SURFACES` (its own change, review and cache rebuild) and only for the websites in
`PRODUCTION_OPERATOR_WEBSITE_IDS`. Besides the surface the operator needs the explicit `backups.download` permission,
granted per operator by the Owner (it is not in `OperatorAccounts::SENSITIVE`, so it can be granted on production, and
not in `Permission::standard()`). Production data leaves the server through this path: before naming the surface, confirm
the staff who hold it, the proxy settings (long unbuffered responses) and that the Owner audit entries (`operator.backup_download_*` in `admin_audit_events`) are reviewed.
It never enables restore. It also needs `BACKUP_OPERATOR_DOWNLOADS_ENABLED=true` (default off) and the pool sizing described in BACKUP_ENGINE.md; the console gate is asked again for every block, but it reads configuration that a running PHP process has already loaded: closing the surface or unpinning an e-mail stops new downloads only, while revoking `backups.download` or disabling the operator ends a running one at its next block. The website scope of the four action surfaces is checked twice: by the gate on the path (case-insensitive, like the
route binding; any other website is the same empty 404 as a closed path) and again in `Operator\BackupController::store`,
`Operator\SecurityFindingController::scan`, `Operator\WebsiteController::requestCompatibilityCheck` and
`Operator\BackupDownloadController::store` on the bound website (404, nothing queued or served). Read pages of other websites stay open; operators are cross-tenant staff by design.

**`compat_check`** (since the console-menus PR) is the compatibility check button of the website page. It calls the
customer portal's own service (`RequestCompatibilityCheck` → `JobQueue::refreshCompatibility`), which queues only the
read-only `GET_INVENTORY` and, when supported, `SITE_HEALTH`, never a second one while one is queued or with the
connector, and refuses (no job, the shared "check could not be queued" text) when the website has no active connector
or no active service. Each queued check writes one `compatibility.check_requested` website audit row with the operator
as actor. The route keeps `can:operator.websites.view`, `throttle:operator-action` and CSRF; it needs **no new
permission**: `websites.view` is the permission the route has always had outside production and the one every
operator who can open the website page holds. On production the surface name and the website list are what open it.
It is **not** part of the surface list production ran with before (`websites_read,backups_read,security_read,security_scan,backup_run`):
that list keeps the path a 404 until `compat_check` is added.

Why it exists: a backup needs compatibility evidence younger than 5 minutes (`COMPATIBILITY_OPERATION_TTL_SECONDS`),
a security scan younger than 30 minutes (`COMPATIBILITY_DYNAMIC_TTL_SECONDS`). The website page shows a
**Compatibility evidence** panel next to the backup and security sections: the evidence state and age, what the
capability layer would answer to a backup and to a scan right now (the shared `OperationRefusalText` wording), a hint
that backups need evidence younger than 5 minutes, and the button. The scheduled refresh (`compatibility:refresh`,
[CONNECTOR_COMPATIBILITY.md](CONNECTOR_COMPATIBILITY.md#scheduled-refresh-compatibilityrefresh)) keeps scan
evidence fresh; backups still need this button right before them.

**`security_triage`** (since the security-triage PR) is the group decision on the website's security page
([SECURITY_FINDINGS.md](SECURITY_FINDINGS.md#group-decision)). What it does: marks every open `suspicious_file` finding of
one website with one allowed code (`IMAGE_PHP_TAG_IN_IMAGE_DATA`, `UPLOADS_HTACCESS`), low severity **and** low
confidence, as `false_positive` or `ignored`, with a required reason (10–500 characters) and a confirmation; the server
picks the findings, the browser names only the code, the status, the reason, and the count and set digest it showed
(SHA-256 over the findings' `uuid:sha256`); under the row lock a different set or file hash, even with the same count,
refuses (`GROUP_CHANGED`) and changes nothing, so no finding that was not on the page is decided. What it does not
do: it decides no malware, vulnerability, integrity or medium-or-higher finding, no other code, never `confirmed`;
it queues no job, scan, remediation or quarantine and changes nothing on the website; it does not open single finding
decisions (`…/findings/{uuid}/status` stays a 404 on production). A finding reopens by itself when a later scan reports
a different file hash. Every decision writes one `security.finding_group_status` website audit row (operator, code,
count, reason, digest of the decided findings and their hashes).

- Needs the explicit operator permission `security.manage` (`can:operator.security.manage` on the route, checked again
  in `FindingDecisions`). It is not in `OperatorAccounts::SENSITIVE`; the Owner grants it per operator. No permission
  is granted implicitly by naming the surface.
- Website scope is checked twice, like the other action surfaces: by the gate on the path and again in
  `Operator\SecurityFindingController::triage` (404, nothing changed). The form is shown only while the surface is open
  for that website and the operator holds `security.manage`.
- **Closed by default.** It is not part of the surface list production runs with; this PR does not change the
  production env. Enabling it is a separate step: add `security_triage` to `PRODUCTION_OPERATOR_SURFACES` (the pilot
  website must already be in `PRODUCTION_OPERATOR_WEBSITE_IDS`), rebuild the configuration cache. The configuration
  change also invalidates every open operator session (epoch), so operators sign in again.
- **Rollback:** remove `security_triage` from `PRODUCTION_OPERATOR_SURFACES` and rebuild the configuration cache: the
  path is a 404 again and the form disappears. Decisions already taken stay (they are ordinary finding statuses); a
  finding is reopened by a changed file hash, and outside production by a single decision (`false_positive`/`ignored`
  → `open`). Single decisions are not available on production.

**`update_run`** (#592 PR-5, [REMOTE_UPDATES_PLAN.md](REMOTE_UPDATES_PLAN.md#25-pr-5--update_run-production-surface-zárt-alapból)) queues one
update through `RequestUpdate` (target version pinned by the server, pre-update backup first, interrupted outcomes
never re-run), lets an operator close an unknown update outcome (audit only) and record a manual functional check
(see below).

- Needs the explicit operator permission `updates.run` (route middleware, no implicit grant). Website scope is checked
  by the gate on the path and again in `Operator\UpdateController` (404, nothing queued).
- **Extra production gate (D2): no update without the pre-update backup.** If the website's `BackupPolicy` does not
  require a pre-update backup (PROBONO, or `BACKUP_PRE_UPDATE_REQUIRED=false`), the production console refuses with
  `PRE_UPDATE_BACKUP_NOT_REQUIRED`; nothing is queued, no backup is started. The update buttons are not shown then.
- The update buttons and the close form appear only while the surface is open for that website and the operator holds
  `updates.run`.
- **Manual functional check** (#592 PR-6): after an installed update (job `success` or `partial`) the operator may record
  what they checked by hand from a fixed list (home page, login, contact form, WooCommerce product page, cart, checkout
  page loads), each `passed` or `failed`, plus an internal note. Level `functional_manual`; table `update_verifications`
  (append-only: a later check is a new row). It changes nothing on the site and never alters the update result. The
  customer activity shows "Checked by hand by an operator" with the result, never the note, and never claims an automatic test.
- **Closed by default**, not in the surface list production runs with; this PR changes no production env. Opening it is
  a separate Owner decision after the end-to-end rehearsal: add `update_run` to `PRODUCTION_OPERATOR_SURFACES`, rebuild
  the configuration cache (every operator session ends), grant `updates.run` and `updates.view` in the Owner UI.
  The release helper reads only `websites_read` and the console switch, so no helper change is needed.
- **Rollback:** remove `update_run` from `PRODUCTION_OPERATOR_SURFACES` and rebuild the cache: both paths are a 404 again.
  An update already queued or delivered still finishes (or ends as an unknown outcome) on the website.

Staff activation (`GET`/`POST /staff/activate`) is already part of the owner profile's sign-in paths and is shared.

**Never opened by this gate** (404 for every method, whatever the configuration): restore form and restore,
security remediation, quarantine undo, single finding decisions (the group decision is `security_triage` above), incident create/status/notes, incident backup, incident
admin access, admin access (maintenance, full admin form and request, revoke), pairing code, disconnect and
scan cancel. Opening any of them needs a code change, a review and its own Owner decision.

## Console navigation on production

The owner and operator sidebars show exactly the sections whose page the release gate lets through under the current
configuration, and nothing else: a link is shown if and only if following it does not end in the gate's 404.
`ProductionOwnerProfile::allowsNavigation(routeName)` answers from the same fixed allowlists the gate uses (owner sign-in
paths, `ProductionOwnerSurfaces`, the pilot and `ProductionOperatorConsole`); no route list is duplicated. The
identity, host, header and database checks belong to each request and have already passed for the page that renders
the link. The logo links to the overview only while the overview is reachable. Changes nothing for the gate itself.

- Owner sidebar: Overview needs `dashboard`, Customers and Withdrawals `customers_read`, Websites `websites_read`, Operators
  `operators_read` (owner surfaces, `PRODUCTION_OWNER_SURFACES`). Every other owner section (pricing, coupons, offers,
  billing, content, SEO, system, platform updates, privacy, legal documents, monitoring, platform backups, settings,
  integrations, DNS) has no owner surface, so it is not shown on production.
- Operator sidebar: Overview, Websites and Activity need `websites_read`, Backups `backups_read`, Security
  `security_read`, each also needing its route permission as before. The website page shows the backup, scan and
  compatibility-check buttons only while `backup_run`, `security_scan`, `compat_check` are open **for that website**,
  and the security-details link only with `security_read`. The security page shows the group decision form only while
  `security_triage` is open for that website (and the operator holds `security.manage`).
- Every other profile (development, staging, testing) keeps every link, filtered by permissions only, as before.

The owner surface names (unchanged, documented in [PRODUCTION_OWNER_ACCESS_NEXT.md](PRODUCTION_OWNER_ACCESS_NEXT.md)):

| `PRODUCTION_OWNER_SURFACES` name | Opens (GET/HEAD) | Sidebar link |
|---|---|---|
| `dashboard` | `/owner` (default when the variable is absent) | Overview |
| `customers_read` | `/owner/customers`, `/owner/customers/{uuid}`, `/owner/withdrawals` | Customers, Withdrawals |
| `websites_read` | `/owner/websites`, `/owner/websites/{uuid}` | Websites |
| `operators_read` | `/owner/operators`, `/owner/operators/{id}` | Operators |

## Identity pin

Only the pinned e-mails can use the console, in four places, mirroring the owner pin:

| Step | Where | Rule |
|---|---|---|
| Password step | `Operator\LoginController::store` | the credential query also requires `email IN (pinned)`; a closed console pins nobody |
| Second step (setup and challenge) | `StaffMfaController::eligible` | `ProductionOperatorConsole::allowsUser()` |
| Every console request | `EnsureOperator` | `allowsUser()`; otherwise the operator is signed out and sent to the login |
| Activation of an invitation | `StaffActivationController::store` | the pinned owner, or a pinned operator while the console is open (`allowsInvitedOperator()`); a refusal consumes no token |

`allowsUser()` requires an active operator (verified, not disabled), no customer account and a pinned e-mail (case
and surrounding blanks are ignored). While the console is open, removing an e-mail ends that operator's session on
their next request after the configuration cache is rebuilt.

Activation does not reveal who is pinned: every refusal (unknown address, staff but not pinned, wrong token, closed
console) gives the same response after the same minimum time (`StaffActivationController::REFUSAL_FLOOR_MICROSECONDS`,
300 ms, longer than the invitation broker's own 200 ms timebox). Only a successful activation returns early, and it
is visibly different anyway. Residual risk, accepted: a slow database or bcrypt beyond the floor can still be
measured, and the route keeps its `login` throttle (5 per minute per e-mail and IP, 20 per minute per IP).

## Sessions

The release gate runs before the session starts. **Closing the console, or any precondition failing, blocks every
operator request (404) but signs nobody out**: no code that could end a session runs for a request the gate refuses.
Two bindings make such a session useless afterwards:

- **Absolute lifetime.** A production operator session ends `ProductionOperatorConsole::SESSION_MAX_MINUTES` (60)
  minutes after sign-in, whatever the activity. It is a code constant, not configuration.
- **Configuration epoch.** At sign-in the session is stamped with an HMAC (keyed with `APP_KEY`; the session never
  holds the list itself) of the console switch, the pinned e-mails, the surfaces, the website list and
  `PRODUCTION_OPERATOR_SESSION_EPOCH`. Any change to one of them, or an epoch bump, invalidates every older operator
  session at its next request.

`EnsureOperator` checks both on every console request and signs the operator out when either fails. A session without
a stamp is refused. Consequence: reopening the console with an **unchanged** configuration within 60 minutes of a
sign-in lets that session continue. Removing an e-mail while the console is closed and restoring it before reopening
also yields the same epoch. To make sure nobody continues, bump the epoch.

Unchanged from PR #541: `operator:user` refuses everything except `--disable` on production, and `OperatorAccounts`
refuses the sensitive permissions (`backups.restore`, `security.remediate`, `admin_access.full`) on production. Owner
password reset stays owner-only, so an operator who loses a password is re-invited.

Since PR 3 a sensitive permission stored **before** that rule (an old grant, a restored database) is not honoured on
production either: `User::hasOperatorPermission()` answers no for it, and every operator gate (`can:operator.*`) and
service (`AdminAccessService`, `RemediationService`, …) asks there. The stored value stays visible to the Owner on the
operator page; saving the permissions without it removes it for good (re-enabling or re-inviting such an operator is
refused until then).

## Owner mutations (`PRODUCTION_OWNER_MUTATIONS`)

`App\Release\ProductionOwnerMutations` decides which owner **changes** the `production_owner` profile lets through.
Owner reads stay `PRODUCTION_OWNER_SURFACES`. **Closed by default**: with the variable absent or empty every owner
POST/PUT/DELETE except sign-in answers the empty 404, exactly as before this code existed (a test proves the class
answers no for every route, method and override while unset).

| Variable | Default | Meaning |
|---|---|---|
| `PRODUCTION_OWNER_MUTATIONS` | empty | Lowercase names joined by single commas, no blanks, no quotes, no repeats. A malformed list or an unknown name closes **every** owner mutation (never a guessed subset). Inert unless the `production_owner` profile is eligible. |

| Name | Method | Path | Route ability / service |
|---|---|---|---|
| `operators_manage` | POST | `/owner/operators` (invite) | `owner.operators.manage`, `throttle:staff-invitation`, `OperatorAccounts::invite` |
| | PUT (form) | `/owner/operators/{id}/permissions` | `owner.operators.manage`, `throttle:owner-sensitive`, `OperatorAccounts::setPermissions` |
| | POST | `/owner/operators/{id}/disable`, `/owner/operators/{id}/enable` | `owner.operators.manage`, `throttle:owner-sensitive` |
| | POST | `/owner/operators/{id}/invitation` (send again) | `owner.operators.manage`, `throttle:staff-invitation` |

- `{id}` is the operator login's id in canonical digits (no leading zero, sign or dot). The route binding accepts only
  operator logins, so an owner or customer id is a 404 from the router.
- The **only** method override is the permission form: a real POST whose body carries `_method=PUT` (what Blade's
  `@method('PUT')` sends), on exactly that path, while `operators_manage` is open. A real PUT, a query-string
  `_method`, an override header, `PATCH`/`DELETE` or the override on any other path stays a 404. The pilot's
  `/account/profile` override is unchanged and independent.
- Pair it with `operators_read` in `PRODUCTION_OWNER_SURFACES`: after an invite the Owner is sent to the operator page,
  which is a read.
- Behind the gate everything still applies: owner guard, mandatory MFA, the owner pin, `can:owner.operators.manage`,
  CSRF, the route throttles and `OperatorAccounts`.
- On the `production_owner` profile `OperatorAccounts` sends an invitation (new or again) **only to an e-mail in
  `PRODUCTION_OPERATOR_EMAILS`**, the only addresses that could activate it. This works while the operator console is
  still closed (step O2 before P1); the activation link then waits for P1 within its 72-hour lifetime. A refusal is a
  form error and an `operator.invitation_refused` audit row without the address. The sensitive permissions are refused
  as before, now also inside `sendInvitation()` itself.
- `php artisan system:check` shows a row **Owner changes (production)**: closed (default), named but closed with fixed
  codes (`production_owner_not_eligible`, `owner_mutations_malformed`, `owner_mutation_unknown`), or open with the
  names. Never the raw value.
- Not tied to the safety switches on purpose: disabling an operator must keep working whatever else is wrong.

### Owner Admin write names (2026-12-09)

Owner decision: in production every Owner Admin menu item is reachable for reading **and** writing, each opened by
**name** in this one variable (and `PRODUCTION_OWNER_SURFACES` for the page reads). This code release opens nothing: a
name does nothing until the environment lists it, and the absent or empty variable behaves exactly as before. The route's
own ability, throttle, confirmation field, audit row and service-side validation are untouched; a name only lets the
request past the release gate. Methods are exact: POST, or PUT as the browser form override described above. There is
**no** `DELETE`/`PATCH` in the registry.

| Name | Method | Path (`{key}` = the shape the route accepts, nothing else) | Route ability |
|---|---|---|---|
| `pricing_manage` | PUT (form) | `/owner/pricing/prices/{price key}` (save a draft) | `owner.pricing.manage` |
| | POST | `/owner/pricing/prices/{price key}/discard` | `owner.pricing.manage` |
| `coupons_manage` | PUT (form) | `/owner/coupons/{code}` (the mutable fields only; `create` is not a code) | `owner.coupons.manage` |
| `offers_manage` | POST | `/owner/offers` (create), `/owner/offers/{uuid}/complete` | `owner.offers.manage` |
| | PUT (form) | `/owner/offers/{uuid}` | `owner.offers.manage` |
| `billing_manage` | POST | `/owner/billing/invoice-intents/{id}/tax-review`, `.../tax-review/{id}/approve`, `.../local-dry-run`, `.../refresh-tax-snapshot` | `owner.billing.invoices.view` |
| `billing_markers_manage` | POST | `/owner/billing/markers/{uuid}/acknowledge`, `/owner/billing/markers/{uuid}/resolve` | `owner.billing.invoices.view` |
| `invoice_data_manage` | POST | `/owner/billing/invoice-data/{uuid}/decision`, `/invoice`, and `/recheck` (asks VIES, a third party) | `owner.billing.invoices.view` |
| `content_manage` | PUT (form) | `/owner/content/{section}/{locale}` (save draft or publish) | `owner.content.manage` |
| | POST | `/owner/content/{section}/{locale}/unpublish`, `/discard` | `owner.content.manage` |
| `seo_manage` | PUT (form), POST | the same three under `/owner/seo/{section}/{locale}` | `owner.seo.manage` |
| `legal_manage` | POST | `/owner/legal-documents` (new version), `/owner/legal-documents/{id}/approve`, `/publish`, `/retire` | `owner.settings.manage` |
| | PUT (form) | `/owner/legal-documents/{id}` | `owner.settings.manage` |
| `settings_manage` | PUT (form) | `/owner/settings/{general\|localization\|pricing\|billing_tax\|system}` (not `backups`: read-only in the controller; not `mail`: separate decision, see below) | `owner.settings.manage` |
| | POST | `/owner/settings/billing-tax/seller-profiles` | `owner.settings.manage` |
| `privacy_manage` | POST | `/owner/privacy-requests/closure/preview`, `/owner/privacy-requests/closure` (record a case), `/owner/privacy-requests/{uuid}/transition`, `/restrict-account-access`, `/restore-account-access`, `/exports/retry`, `/exports/revoke`, `/execution-plans` (report-only preview), `/execution-plans/{id}/cancel` | `owner.privacy.requests.manage` |
| | POST | `/owner/settings/privacy-retention/RET-nn/draft`, `/owner/settings/privacy-retention/{uuid}/preview`, `/activate-reporting` (reporting gate only) | `owner.settings.manage` |
| `integrations_manage` | POST | `/owner/integrations` **only with body field `id` = exactly one of `wordfence_feed`, `stripe_publishable`, `stripe_secret`, `stripe_webhook`** (the gate reads the form field: exactly one string, exactly one of those ids; missing, empty, array, other case, padded or query-string-only `id` is the empty 404; so is any body that is not urlencoded or multipart form data, JSON included, checked on the Content-Type because the real request path decodes a JSON body into the same field) | `owner.integrations.manage` |
| `monitoring_manage` | POST | `/owner/monitoring/maintenance` (a maintenance window) | `owner.system.view` |
| `notifications_manage` | POST | `/owner/notifications/push-subscriptions`, `/owner/notifications/push-subscriptions/{id}/remove`, `/owner/notifications/push-test` | `owner.system.view` |
| | PUT (form `_method`) | `/owner/notifications/settings` | `owner.system.view` |

A credential entered through `integrations_manage` is encrypted at rest (`Crypt`), never rendered back, never logged and
never put in an audit row (tests cover a rejected, oversized, control-character, array and empty-id input as well). The id
allowlist is the constant `ProductionOwnerMutations::INTEGRATION_CREDENTIAL_IDS`; widening it is a code change and a review.

The three Stripe ids were decided on 2026-12-10 (Owner) and go live with the release that carries PR #602, after the vendor generations and together with #593
(code change, own review; no environment change: the allowlist is a constant, not a setting). **Entering a Stripe credential does not open live money.** `IntegrationCredentials::apply()`
overlays the stored value onto the config on each request, so it takes effect at once, but it goes through the same refusals
as one from the environment, and the three live-mode settings stay server-side and are never writable from the Owner form
(`STRIPE_ALLOW_LIVE_MODE`, `STRIPE_MODE`, `PRODUCTION_PILOT_STRIPE_LIVE_APPROVED`; docs/STRIPE_LIVE_SWITCH.md):

- A stored `sk_live_` / `rk_live_` secret while `STRIPE_ALLOW_LIVE_MODE=false`: every Stripe gateway (checkout, coupons and offers,
  subscription management, payment-method portal, subscription reader) refuses it, the catalogue guard answers `live_mode_not_enabled`,
  the webhook handler would answer 400 (key mode differs from `STRIPE_MODE`) and the pilot gate closes the surface first with `stripe_secret_not_test`. No payment
  can start. A stored live key therefore sits unused until the Owner (on the server) sets `STRIPE_ALLOW_LIVE_MODE=true`,
  `STRIPE_MODE=live` and `PRODUCTION_PILOT_STRIPE_LIVE_APPROVED=true`, in that order (live switch steps 5, 6 and 8). Test keys behave as before.
- **A non-test key, or a mixed set, makes the whole pilot gate fail closed** while the pilot is in test mode: customer portal, checkout,
  `/stripe/webhook` and the Connector heartbeat and job polling all answer 404 until the stored keys are test keys again, so monitoring
  and scheduled backups of the pilot site stop. Fix by entering the correct key (replacing). The form therefore refuses, with a fixed English message that never quotes the value, a
  value that is not shaped like its field (`stripe_secret` `^sk_(test|live)_[A-Za-z0-9]+$` (a standard secret key only: a restricted `rk_` key is refused, because the pilot gate's live branch and the subscription gateways accept only `sk_`), `stripe_publishable` `^pk_(test|live)_[A-Za-z0-9]+$`,
  `stripe_webhook` `^whsec_[A-Za-z0-9]+$`) and a key whose mode differs from the server's `STRIPE_MODE` (`services.stripe.mode`, the setting the
  pilot gate and the catalogue guard compare against; the webhook secret carries no mode, so it is accepted whatever the server mode is; for a key, a server mode that is neither `test` nor `live` makes the form refuse it with its own message). The other credentials keep their rule (a single-line string up to 8192 characters). The character set `[A-Za-z0-9]` is what Stripe's keys use today, not a documented Stripe guarantee: if Stripe ever issues another shape the form refuses it (it never opens anything) and the key goes in through the server environment or the key card until the pattern is updated.
- **There is no way to clear a stored value from production** (DELETE is not open): a stored value always wins over the environment,
  so the `.env` rollback in the live switch doc only applies while no Owner-stored Stripe value exists; otherwise replace the value.
- `stripe_webhook`: the Owner now chooses the secret the signed events are checked against. A wrong value makes every real event fail the
  signature (400; Stripe retries for a few days, a long mistake means missed events to replay from the Stripe dashboard); the pilot
  gate checks only that it is set. This is an Owner-level trust over payment events, the same trust the server environment holds.
- Enter the three values in the same step (secret, publishable, webhook) and in the mode the server is in; to go live, set `STRIPE_ALLOW_LIVE_MODE=true`
  and `STRIPE_MODE=live` first (the form itself checks only `STRIPE_MODE`; without `STRIPE_ALLOW_LIVE_MODE` every gateway still refuses a live key), then enter the live keys, then set `PRODUCTION_PILOT_STRIPE_LIVE_APPROVED=true` (live switch step 8). Going back to
  test: set `STRIPE_MODE=test`, rebuild the configuration cache, then enter the three test keys.
- After replacing a key, run `php artisan queue:restart`: web requests and the scheduler use it at once, long-running queue workers keep the key they booted with
  (up to their `--max-time`: 1 hour, 4 hours for backups). The webhook inbox job makes no Stripe API call, so the effect of a lag is small.

Why the other credentials stay closed:

- `s3_sse_c` is the single backup encryption key (no key id): replacing it makes every earlier backup unreadable.
- `s3_access`, `s3_secret`, `platform_backup_s3_*`, `ses_*` (also overlays queue and cache keys), `smtp_password`, `postmark`,
  `resend`, Számlázz.hu, the AI keys and `cloudflare_api_token` re-point or break mail, storage or provider access.

Other notes for naming these:

- `settings_manage` does not include the **mail** section: an SMTP host change keeps the stored SMTP password and sends every
  message (password reset and invitation links too) to the new host, and the service-side check is lexical only.
- `legal_manage publish`, `content_manage publish` and `pricing_manage` change what customers see or accept.
- `operators_read` (older) accepts leading zeros (`/owner/operators/007` binds the same operator); harmless, kept as is.

**Known limit:** `offers_manage` PUT can change the amount of an offer the customer has already seen (`Offered`). That is the
existing, local service behaviour; because `send` is not opened it only affects offers sent before this gate was opened. Treat
it as a decision for the Owner, not a silent default.

**Needs a separate decision (no name exists, every one is a 404 with any list):**

| Route(s) | Why it is not behind a name |
|---|---|
| `POST /owner/pricing/prices/{key}/publish` | verifies the price at Stripe before it goes live (outbound call) |
| `POST /owner/pricing/verify-stripe`, `/owner/pricing/stripe-catalogue/preview`, `.../{operation}/apply`, `.../products/{type}`, `.../prices/{key}` | Stripe reads and writes (catalogue creation, linking verifies at Stripe) |
| `POST /owner/coupons`, `/{code}/activate`, `/{code}/deactivate`, `DELETE /owner/coupons/{code}` | create, switch and remove the Stripe coupon and promotion code; delete is permanent |
| `POST /owner/offers/{uuid}/send` | e-mails the customer |
| `POST /owner/offers/{uuid}/cancel` | expires a Stripe Checkout Session |
| `POST /owner/billing/invoice-intents/{id}/reconcile` | asks the invoice provider (Számlázz.hu) |
| `POST /owner/billing/m11-lifecycle-validation`, `/owner/billing/synthetic-szamlazz-test` (+ `submit`, `cancel`, `reconcile`) | provider calls; test invoices |
| `POST /owner/system/platform-updates/check` | queries the OSV vulnerability feed |
| `PUT /owner/infrastructure/platform-backups/settings`, `POST .../run`, `.../test-connection` | S3 destination, backup run and connection probe (the page itself looks up S3 on every GET, so it has no read surface either) |
| `POST /owner/settings/mail/test` | sends an e-mail |
| `DELETE /owner/integrations/{id}`, `POST /owner/integrations/ai/{provider}/health` | deleting a stored credential; outbound AI provider call |
| `POST /owner/integrations` for every id except `wordfence_feed` and the three Stripe ids (`s3_*`, `s3_sse_c`, `platform_backup_s3_*`, `ses_*`, SMTP/Postmark/Resend, Számlázz.hu, AI keys, Cloudflare) | backup encryption key, mail and storage access (reasons above) |
| `PUT /owner/settings/mail` | re-points all outgoing mail and keeps the stored SMTP password |
| `POST /owner/privacy-requests/{uuid}/execution-plans/{id}/approve` | approves a data-erasure plan |
| `/owner/dns/cloudflare/**` (all reads and writes) | Cloudflare API on every request, DNS writes |
| `PUT /owner/customers/{uuid}`, `POST .../vat-verification/recheck`, `/owner/vat-verifications/{id}/resolve`, `.../internal-plans*`, `/owner/backup-policies/**`, `/owner/websites/{uuid}/pairing-code`, `/backups`, `/security-scans`, `/connector-package` | not part of the Owner menu list opened here; customer data, VIES (outbound), PROBONO, backup retention, website operations. Each needs its own decision. |

The whole classification is enforced by tests: `ProductionOwnerMutationsTest` lists every owner mutation route as
either behind a name or on the needs-a-decision list (a new route fails until classified), and
`ProductionOwnerSurfaceGatesTest` does the same for GET routes and proves that, with every name switched on, exactly
the named routes are open and every excluded route is still the empty 404.

## Audit rows

All in `admin_audit_events`, identifiers and fixed codes only (never an e-mail, token, password or secret):

| Event | When |
|---|---|
| `operator.invited`, `operator.permissions_changed`, `operator.disabled`, `operator.enabled`, `operator.invitation_resent` | Owner changes (actor: the Owner) |
| `operator.sensitive_permission_refused`, `operator.invitation_refused` | a production refusal, with the action and a reason code |
| `operator.invitation_accepted` | the operator set a password from the invitation |
| `operator.signed_in`, `operator.signed_out`, `operator.mfa_enrolled`, `operator.mfa_recovery_used` | operator sign-in events |
| `operator.sign_in_failed` | `stage: mfa` for a known operator; `stage: password` without any identity, **rate limited**: the first per source address per 10 minutes and at most 30 per hour in total (`Operator\LoginController::FAILURE_AUDIT_*`). Every failure is still in the application log with the address. |
| `operator.session_ended` | `EnsureOperator` ended a session, `reason`: `lifetime_expired`, `configuration_changed`, `stamp_missing`, `not_pinned`, `not_active_operator`, `customer_account` or `mfa_proof_invalid`. A closed console (404 before the session starts) ends nothing and writes nothing. |

## Release helper contract

Helper 2.1.40 (PR #542) expects anonymous `GET /operator` to answer one 302 with
`Location: https://wpcaregrid.com/operator/login`, but only when the shared `.env` pins exactly once and canonically
`MARKETING_RELEASE_PROFILE=production_owner`, `PRODUCTION_OPERATOR_CONSOLE_ENABLED=true` and a
`PRODUCTION_OPERATOR_SURFACES` list containing `websites_read`. The application keeps these names, and `websites_read`
opens `~^/operator$~D` for GET/HEAD. `ProductionOperatorConsoleTest::test_the_release_helper_contract_names_are_kept`
pins them and compares them with the helper's module constants once `scripts/deployment_backend_v2_1_40.py` is in the
tree.

The helper cannot see the pinned e-mails or the safety switches. If the env pins the console open but the application
keeps it closed, `/operator` answers 404 and the acceptance **HOLDs**. That is intended: it shows the misconfiguration
and never widens anything. Do not open the console in production while helper 2.1.39 is the enabled helper: its table
expects `/operator` → 404.

## Deployment requirement: nginx allowlist for `/operator`

This is a host configuration step, not application code. The application gate has no source-address rule. The
production vhost answers 404 for `/operator` and `/operator/...` unless the request comes from one of **three**
sources:

1. **The Owner's (and operators') tailnet devices**: their Tailscale node addresses.
2. **The host's own public address.** The release helper's acceptance probe runs on the host and resolves
   `wpcaregrid.com` to the host's public address (hairpin, measured; see the helper install document, "nginx
   allowlist and the probe source"). Without this entry nginx answers the probe 404 and helper 2.1.40 HOLDs once the
   console is pinned open.
3. **Loopback**, for checks run on the host against `127.0.0.1` / `::1`.

Every other source gets 404, never 401 or 403. The addresses are kept on the host only, never in this repository,
never in a PR, issue or log excerpt.

**Form used on production: a regex location in the vhost.** The production vhost carries one block of this shape
(addresses elided here on purpose):

```nginx
location ~* ^/operator(/|$) {
    if ($remote_addr !~ "^(<tailnet node>|<tailnet node>|<host public address>|127\.0\.0\.1|::1)$") {
        return 404;
    }
    # … the same PHP handling as the main location …
}
```

- The pattern matches `/operator` and `/operator/…` only. It does not match `/owner/operators`, `/account*`,
  `/staff/activate`, `/stripe/webhook` or `/api/v1/connector/*` (they do not start with `/operator`).
- **Why not an http-level `geo` map** (the shape first sketched in the console-opening plan §4.1): the AppArmor
  profile `wpcaregrid-nginx` is an allowlist of exact files. A new `geo` file in `conf.d` is not on it, so nginx is
  refused permission to read it: `nginx -t` / reload fails with "permission denied". The running configuration stays
  intact (nothing breaks, the change just does not apply), but widening the profile is a confinement-package change
  with its own review. Keeping the allowlist inside the already-permitted vhost avoids that.
- Record the exact vhost diff in the operations log, because the vhost is outside the release helper.
- After every change: `nginx -t`, reload, then the curl matrix below (from the host and from a public address).

The `Host` header stays `wpcaregrid.com` and no `Forwarded` / `X-Forwarded-*` header is added on any path; the gate
refuses those.

## Runbook

Each step needs its own Owner GO, recorded in the decision ledger in `PROJECT_STATUS.md`.

**Before P1:**

1. This code is deployed and inert.
2. Helper 2.1.40 is installed and enabled.
3. The nginx `/operator` allowlist (tailnet devices, host public address, loopback) is in place and verified.
4. Operators can be provisioned: step O2 below (`operators_manage`). `operator:user` still refuses on production.

**O2 (owner manages operators; the console may still be closed):**

1. Close the jobs fence; back up `.env` and `bootstrap/cache/config.php`.
2. Set `PRODUCTION_OPERATOR_EMAILS=<1–2 people>` (if not yet set), `PRODUCTION_OWNER_MUTATIONS=operators_manage` and
   make sure `PRODUCTION_OWNER_SURFACES` contains `operators_read` (unquoted, no blanks).
3. Rebuild the configuration cache as `www-data` under the build profile; reopen the fence.
4. `php artisan system:check --json`: the `owner_mutations` row is `OK` and lists `operators_manage`.
5. Curl matrix: anonymous `POST /owner/operators` answers 419 (no CSRF token: it reached the application, not the
   gate's empty 404); a real `PUT /owner/operators/1/permissions`, `POST /owner/operators/01/disable` and
   `POST /owner/pricing/verify-stripe` answer the empty 404.
6. The Owner invites each pinned operator from Owner → Operators with the permissions for P1 (no sensitive ones can
   be chosen on production). Check `operator.invited` in the audit and the mail delivery.

Rollback for O2: empty `PRODUCTION_OWNER_MUTATIONS` and rebuild the configuration cache; already invited operators
can still be disabled with `operator:user <email> --disable`.

**P1 (read only):**

1. Close the jobs fence.
2. Back up `.env` and `bootstrap/cache/config.php`.
3. Set `PRODUCTION_OPERATOR_CONSOLE_ENABLED=true`, `PRODUCTION_OPERATOR_EMAILS=<1–2 people>` and
   `PRODUCTION_OPERATOR_SURFACES=websites_read,backups_read,security_read` (unquoted, no blanks).
4. Rebuild the configuration cache as `www-data` under the build profile.
5. Reopen the fence.
6. Run `php artisan system:check --json` as the application user: the `operator_console` row is `OK` and lists the
   surfaces. (Owner → System is a 404 on this profile.)
7. Run the curl matrix and helper `preflight`.

**P2 (actions, pilot site only):** set `PRODUCTION_OPERATOR_WEBSITE_IDS=<pilot website UUID>`, then add
`security_scan`, observe, then add `backup_run`. Each is its own change and cache rebuild. The website list is
enforced: any other website answers 404 to both actions. Each change ends the signed-in operator sessions (new
epoch), so operators sign in again afterwards.

**P3 (fresh compatibility evidence, pilot site only):**

1. Add `compat_check` to `PRODUCTION_OPERATOR_SURFACES`, e.g.
   `websites_read,backups_read,security_read,security_scan,backup_run,compat_check` (the website list stays the pilot
   site). The operator needs no new permission (`websites.view`).
2. Optionally set `COMPATIBILITY_AUTO_REFRESH_ENABLED=true` (and `COMPATIBILITY_AUTO_REFRESH_INTERVAL_MINUTES=20`, the
   default) so scan evidence stays fresh without a click. The scheduler unit must be running (jobs fence open).
3. Rebuild the configuration cache as `www-data` under the build profile; reopen the fence. `system:check --json`:
   `operator_console` lists `compat_check`; `compatibility_refresh` is `OK` and says on/off as intended.
4. Curl matrix: anonymous `POST /operator/websites/<pilot uuid>/compatibility-check` answers 419 (CSRF; it reached the
   application), `POST /operator/websites/<other uuid>/compatibility-check` the empty 404.
5. In the console: open the pilot website, press **Run site compatibility check**, wait until the connector has
   reported (the panel shows **Current**), then **Backup now** within 5 minutes.

Rollback: remove `compat_check` (and/or set `COMPATIBILITY_AUTO_REFRESH_ENABLED=false`) and rebuild the configuration
cache.

**Curl matrix (P1):**

| Request | From an allowlisted source (tailnet, host) | From a public address |
|---|---|---|
| `GET /operator` | 302 → `/operator/login` | 404 |
| `GET /operator/login` | 200 | 404 |
| `GET /operator/websites/<uuid>/backups/<uuid>/restore` | 404 | 404 |
| `POST /operator/websites/<uuid>/security/findings/<uuid>/remediations` | 404 | 404 |
| `POST /operator/websites/<uuid>/security/scans` (P1, no session) | 404 | 404 |
| `POST /operator/websites/<other uuid>/backups` (P2, not in the website list) | 404 | 404 |
| `GET /owner`, `GET /login`, `GET /` | unchanged | unchanged |

**Rollback (stop access):**

1. Set `PRODUCTION_OPERATOR_CONSOLE_ENABLED=false` (or remove a surface name or an e-mail).
2. Rebuild the configuration cache. From then on every operator path answers 404.
3. Verify the 404s with the curl matrix.

This **stops access immediately but logs nobody out** (see Sessions): the session rows stay until they expire. They
cannot be used while the console is closed, and after reopening a session is accepted only if the configuration
(epoch) is unchanged and it is less than 60 minutes old.

**Revoke sessions (real revocation):**

- everyone: increase `PRODUCTION_OPERATOR_SESSION_EPOCH` by one and rebuild the configuration cache, in the same
  change as the rollback or later. Every older operator session is refused at its next request, also after a reopen.
- one person: `operator:user <email> --disable`. It works on production and deletes that operator's sessions at once
  (`SessionRevoker`); re-enabling later needs an Owner decision.

A code redeploy is needed only if the default-off path itself is wrong.

## Production opening record and runbook (2026-12-07)

What was done on production to open the console for the pilot site, in this order, and how to repeat or undo it.
Release `8b63f36a` (#543 gate, #544 `operators_manage`) was already live and inert.

### Opening order used

1. **Helper 2.1.40 installed disabled-first**, then its policy enabled, then `preflight` → `PASS` (with the jobs fence
   closed around it). Details: [PRODUCTION_HELPER_INSTALL_2_1_40.md](PRODUCTION_HELPER_INSTALL_2_1_40.md), "Host
   record (2026-12-07)".
2. **nginx allowlist** in the vhost (section above), `nginx -t`, reload.
3. **Env + configuration cache**: jobs fence closed, `.env` and `bootstrap/cache/config.php` backed up, the keys below
   set, the configuration cache rebuilt as `www-data` under the build profile, fence reopened.
   `php artisan system:check --json`: the `operator_console` and `owner_mutations` rows are `OK`.
4. **Curl matrix** (below). Helper `preflight` again → `PASS` (with the console open it now expects the 302).

### Env keys (canonical grammar)

Unquoted, lowercase where a name, single commas, no blanks, no empty items, no repeats, each key exactly once.

| Key | Production value (shape) |
|---|---|
| `PRODUCTION_OPERATOR_CONSOLE_ENABLED` | `true` (the literal; helper 2.1.40 accepts nothing else) |
| `PRODUCTION_OPERATOR_SURFACES` | `websites_read,backups_read,security_read,security_scan,backup_run` |
| `PRODUCTION_OPERATOR_EMAILS` | the pinned operator e-mail(s); host only, never committed |
| `PRODUCTION_OPERATOR_WEBSITE_IDS` | the pilot website UUID only |
| `PRODUCTION_OPERATOR_SESSION_EPOCH` | a canonical non-negative integer (`0`, `1`, …) |
| `PRODUCTION_OWNER_SURFACES` | contains `dashboard,operators_read` (plus the existing names) |
| `PRODUCTION_OWNER_MUTATIONS` | `operators_manage` |

`SECURITY_REMEDIATION_ENABLED`, `ADMIN_ACCESS_OPERATOR_FULL_ADMIN` and `BACKUP_RESTORE_ENABLED` stay exactly `false`;
otherwise the whole console stays closed.

### Curl matrix used

| Request | Inside the host, via loopback | From a public address |
|---|---|---|
| `GET /operator` | 302 → `https://wpcaregrid.com/operator/login` | 404 |
| `GET /operator/login` | 200 | 404 |
| restore (`GET …/backups/<uuid>/restore`, `POST …/restore`) | 404 | 404 |
| remediation (`POST …/security/findings/<uuid>/remediations`) | 404 | 404 |
| updates (`POST /operator/websites/<uuid>/updates`) | 404 | 404 |
| settings (`GET /operator/settings`, no such surface) and any unclassified operator path | 404 | 404 |
| `GET /owner`, `GET /login`, `GET /` | unchanged | unchanged |

On the host the requests keep the real name and certificate (`curl --resolve wpcaregrid.com:443:127.0.0.1 …`), so the
`Host` check of the owner profile still applies. Do not add forwarded headers.

**Why the curl matrix and not only `preflight`:** a `preflight` PASS on a release that already holds a valid 2.1.39
receipt can take the receipt shortcut and does not exercise the `/operator` row (review P3). The curl matrix is the
real proof of the console state; `release` re-runs the full table.

### Owner devices: same name, same certificate, over the tailnet

- On each Owner/operator device, a hosts entry maps `wpcaregrid.com` to the server's **tailnet** address. The browser
  then uses the real name and the real certificate, and the `Host` header stays `wpcaregrid.com`. Remove the entry to
  return to the public path. (Split DNS on the tailnet works the same way.)
- **Tailscale `shields-up` must be off on the VPS.** It was on, which blocks every incoming tailnet connection: the
  device then cannot reach nginx at all. Turning it off admits tailnet peers only; Tailscale ACLs still apply, and
  the public interface is unaffected.
- Public traffic still gets 404 for `/operator` (nginx), whatever the application state.

### First operator

1. The Owner signs in and opens Owner → Operators (owner surfaces `dashboard,operators_read`), then invites the
   operator (mutation `operators_manage`). The address must be in `PRODUCTION_OPERATOR_EMAILS`, otherwise the
   invitation is refused (`operator.invitation_refused`). Sensitive permissions cannot be chosen on production.
2. The operator opens the link and sets a password at `/staff/activate` (valid 72 hours; refusals are uniform).
3. First sign-in at `/operator/login` enforces MFA enrolment (`/operator/mfa/setup`) and shows the recovery codes once.
4. Sessions last at most **60 minutes** from sign-in (absolute, not idle), then the operator signs in again.

Check the audit rows `operator.invited`, `operator.invitation_accepted`, `operator.mfa_enrolled`, `operator.signed_in`.

### Closing the console

1. Close the jobs fence; set `PRODUCTION_OPERATOR_CONSOLE_ENABLED=false`.
2. Rebuild the configuration cache as `www-data` under the build profile; reopen the fence.
3. Verify `/operator` answers 404 from the helper's probe path (on the host, as in "nginx allowlist and the probe
   source": `env -i curl --noproxy '*' https://wpcaregrid.com/operator`). Helper 2.1.40 then expects 404 again, so
   `preflight`/`release` pass with the console closed.
4. **To end sessions** as well, increase `PRODUCTION_OPERATOR_SESSION_EPOCH` by one in the same change (or later),
   or `operator:user <email> --disable` for one person. Closing and later reopening with an unchanged configuration
   does **not** end a session younger than 60 minutes (see Sessions).

The nginx allowlist can stay in place while the console is closed; it only narrows.

## Known limitations

- The website page shows the backup, scan and compatibility-check buttons only while their surface is open for that
  website. Other pages (the security page, incident pages, the admin access and update forms on the website page)
  still show buttons for actions the operator's permissions allow but this gate keeps closed; such a button answers
  404 on production. The sensitive permissions cannot be granted on production, so restore, remediation and full
  admin buttons do not appear.
- Scan cancel is closed (only the scan start is a surface). A scan that has started runs to its time budget.
- Operator sign-in, MFA, invitation acceptance and forced session ends are durable audit rows (see "Audit rows").
  There is no notification to the Owner yet.
- Failed password steps are rate limited in the audit (not in the log): a burst from many addresses beyond 30 per
  hour is visible only in the application log.
- Invitation tokens travel through the database queue (and `failed_jobs` if delivery fails) for up to 72 hours.
- First MFA enrolment is protected only by the password (see [STAFF_MFA.md](STAFF_MFA.md)).
