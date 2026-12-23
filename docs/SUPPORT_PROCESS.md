# Support process

How support requests are received, triaged and answered, within what the public site actually promises. Closes the
"support" part of blocker 8 in [PRODUCTION_READINESS_REVIEW.md](PRODUCTION_READINESS_REVIEW.md). Incidents (platform-wide
or security) go to [INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md).

Repository-only: nothing was checked on a host. Items the repository cannot decide are marked **OWNER DECISION**.

## 1. What the public site promises about support (and what it does not)

Sources: `lang/en/pricing.php`, `lang/en/home.php`, `config/pricing.php`.

| Public statement | Where | Meaning for support |
|---|---|---|
| Secure plans list "Priority support according to plan scope" (`priority_response`) | pricing feature list (WordPress and WooCommerce Secure) | Secure requests are handled before Basic/Business. **No time is stated.** |
| "We do not promise response or recovery times." | FAQ `failure` | There is **no SLA**. Do not quote hours, "within 24 h" or similar to anyone |
| "we do not guarantee availability" | FAQ `downtime` | Same |
| Malware cleanup "for eligible, supported cases", Secure only | pricing/FAQ | Not an unlimited promise; scope decided per case |
| Third-party licenses and custom development are not included | FAQ `includes`, CLAUDE.md sections 6 and 7 | Say so; offer paid work separately |
| Working together "starts with getting in touch"; online ordering and self-service connecting are not available | FAQ `start` | During the pilot the customer is invited by the Owner |
| We never ask for WordPress, hosting or database passwords | FAQ `start` | Section 4 below |

So the only plan-based difference promised today is **order of handling for Secure**. Everything else below is internal
practice, not a customer promise.

## 2. Channels

| Channel | State today | Decision |
|---|---|---|
| E-mail reply to a system message | Customer e-mails say "Questions? Reply to this email." (`lang/en/emails.php`) and are sent from `MAIL_FROM_ADDRESS` (`hello@wpcaregrid.com` per the readiness review) | **OWNER DECISION:** confirm that mailbox exists and is read; otherwise that line promises a channel nobody watches |
| Public "Contact us" link | `config('marketing.links.contact')`, a `mailto:` link | `contact@vendolum.com` (Owner decision 2026-12-23), the same address as in the legal texts |
| Owner → Settings → "Support contact email" (`general.support_email`) | A stored setting, nullable. The repository shows no view or mail that reads it (only the settings page) | **OWNER DECISION:** set it and decide where it is shown |
| Customer portal ticket system | does not exist | not planned here; do not promise one |
| Phone, chat, status page | none | **OWNER DECISION** if ever wanted |

Until the Owner decides, the single channel is the one e-mail address the Owner names, answered by the Owner.

**OWNER DECISION: support hours.** Suggest stating "working days, Hungarian time" only if the Owner will really keep it;
do not publish hours that cannot be kept by one person (holidays, illness). The Owner decides whether any hours or targets
are ever published or changed in the FAQ.

## 3. Triage

Handle in this order. Within a level, Secure plans first, then by age. These are internal priorities, not promises.

| Priority | What | First step |
|---|---|---|
| P1 | Customer site down or broken after our change; suspected compromise; customer reports exposed credentials; possible cross-customer data | Open an incident ([INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md) section 3). Do not answer before you know if it is ours |
| P2 | Backups failing or no verified backup; update failed; Connector offline; payment or access problem after payment | Check the site detail in the operator console and the activity log; reply with facts |
| P3 | How-to, plan or scope question, license expired, license state unknown | Answer from the portal state and docs |
| P4 | Feature requests, custom work, SEO/Ads/content | Reply with scope; this is separate paid work, not maintenance |

Steps for every request:

1. **Identify the customer by the account**, not by what the message claims. Reply only to the account's own login
   address. A request from a different address is verified through the account's address before anything is done.
2. Find the website in the console; read its state (health five dimensions, backups, incidents, Connector status, license
   states). Do not infer `expired` from `unknown` or `not_available` (CLAUDE.md section 7).
3. Reply with what is verified. Wording from CLAUDE.md section 32: "Backup verified", "Update successful", "Functional check
   passed", "License expired", "Security scan unavailable", "Customer action required". Do not write "100% secure",
   "guaranteed protection", "malware-free", "fully automated recovery". Never say a functional check happened if only a
   health check ran.
4. If it needs a change to the customer's site, use only the existing, whitelisted operations through their services
   (backup, update, admin access); never improvise shell or SQL.
5. Record what was done on the site's activity log where the operation does so automatically; otherwise keep a note
   outside the application.
6. Close with the next step and who owns it.

## 4. What support must never ask for, store or accept

CLAUDE.md section 11, non-negotiable. In any channel, to customers and from customers:

- WordPress login or password, hosting or control-panel password, FTP/SFTP password, database password;
- Stripe secret or any card number;
- the customer's own license keys (never log or expose them);
- Connector credentials, pairing codes, access tokens, session cookies, storage credentials.

If a customer pastes one anyway: do not copy it anywhere, tell them it was not needed, ask them to change it, and do not
keep the message in a ticket or note. A **pairing code** is entered by the customer in their own WordPress; it is valid
30 minutes, single use, and a new one invalidates the old ones. If one was shared, generate a new one.

To work in a site the supported way is secure admin access through `AdminAccessService`: **maintenance access** (restricted
role) by default; **temporary full admin** only with explicit confirmation, short-lived, revocable and audited, never by
default. There is no customer impersonation and none may be built to answer a ticket.

## 5. Tenant isolation rules for support work

Customers must never reach another customer's website, subscription, backup, security findings, incidents, billing or
activity (CLAUDE.md section 11).

- Work on **one customer at a time**; open one customer's records, do the work, close it, then the next.
- Never mention, compare or hint at another customer, their domain, their incident or their plan. Not as an example, not as
  "someone else had this too".
- Never forward, quote or screenshot customer data into a channel with other customers (shared inbox, group chat, public
  repository, AI tool prompts, issue trackers). Use internal ids rather than names where a reference is needed.
- Public demos and docs use demo data only: never real customer or project domains.
- Do not copy backup downloads, logs or findings to a shared location. A backup contains the whole site, including its
  customers' personal data.
- A customer asking for "all the information about my account" or for data of a **different** person or site is a privacy
  request: see section 7, do not improvise an export.
- If you think you showed a customer something that belonged to another, **stop and treat it as an incident**
  (INCIDENT_RESPONSE section 8), do not wait for a complaint.
- Tests prove tenant isolation for the paths named in the readiness review section 2; a new support feature that reads
  tenant data needs a cross-tenant test.

## 6. Common requests

| Request | Answer / action |
|---|---|
| "Is my site backed up?" | Report the latest **verified** backup and its date. If none: say so. During the pilot, scheduled backups are controlled by `BACKUP_SCHEDULER_ENABLED` (default off); do not claim a cadence that is not running |
| "Restore my site" | Customer restore is not available in the pilot and live restore requires staging rehearsal and approval (`BACKUP_RESTORE_ENABLED=false`). Say that restore is not available yet and that existing backups are kept (matches `lang/en/backups.php`). Do not promise a time |
| "An update broke my site" | Check the update/health records; see if a verified pre-update backup exists; escalate as P1 if the site is broken. Do not promise recovery |
| "My payment failed / I paid and nothing happened" | Only the signed webhook activates service; a browser success page is not proof. Check the subscription state; if Stripe and the portal disagree, see INCIDENT_RESPONSE 5.6. Do not take card details |
| "A license expired" | Third-party licenses are the customer's responsibility; we record, show and notify, we do not renew |
| "Cancel" | Monthly: cancel at the end of the paid period, no long-term contract (FAQ `cancellation`). The terms govern |
| "Something is wrong with the Connector" | Check the Connector version and last heartbeat; re-pair with a new pairing code if needed; never ask for the WordPress password |
| "Can you build X / fix this bug" | Custom development, separate paid work (CLAUDE.md section 6); do not promise unlimited development in a maintenance plan |
| "Delete or export my data" | Privacy requests: export and rectification routes are closed in the pilot; the pilot page says so. Do not run an ad hoc database export. **OWNER DECISION:** manual handling procedure with counsel (readiness review section 8) |
| "I got a security alert about my site" | Tell what the finding is and what is not confirmed; a modified file is not malware; remediation is off in production (`SECURITY_REMEDIATION_ENABLED=false`), so cleanup is agreed with the customer, never automatic |

## 7. Escalation and records

- Anything P1, any suspected exposure, any payment dispute and any privacy request goes to the Owner (the only decision-maker).
- Keep customer requests and replies in the mailbox only; the incident record (INCIDENT_RESPONSE section 7) covers incidents.
- After a ticket shows a gap in docs, UI text or a public promise, note it for the next documentation or content change.
  A public claim that proves wrong is corrected through Owner → content (with Hungarian and English texts), not by a quiet
  reply.

## 8. Open Owner decisions

1. The support address and who reads it, and whether the "Reply to this email" line is true.
2. Support hours, if any are to be stated, and what happens when the Owner is away.
3. Whether any response-time target is ever published. Today the answer is: none, as the FAQ states.
4. What "priority" means beyond handling order, and whether it ever gets a stated time. Public wording must stay
   "Priority support according to plan scope".
5. Language: Hungarian and English replies; customer e-mails are English until the language is stored at checkout
   (`docs/LOCALIZATION.md`).
6. Handling of privacy requests the pilot portal cannot process.
7. A deputy for support when the Owner is unavailable (also an incident-response gap).
