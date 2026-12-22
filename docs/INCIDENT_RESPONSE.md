# Incident response

Single operational runbook for incidents on the WP CareGrid platform and on customer sites it manages. It closes the
"incident response is unwritten" part of blocker 8 in [PRODUCTION_READINESS_REVIEW.md](PRODUCTION_READINESS_REVIEW.md).
It does not replace the detailed documents it points to; it says **who decides, what to do first, and which existing
switch or command to use**.

Written from the repository only. No production host was accessed. Nothing here was rehearsed on production; the
scenarios are a plan, not evidence. Anything the repository cannot decide is marked **OWNER DECISION**.

Related: [PLATFORM_DISASTER_RECOVERY.md](PLATFORM_DISASTER_RECOVERY.md) (platform recovery runbooks 1-7),
[SECURITY_INCIDENTS.md](SECURITY_INCIDENTS.md) (customer-site incident workflow),
[OWNER_KEY_CUSTODY.md](OWNER_KEY_CUSTODY.md), [PRODUCTION_RUNTIME_JOBS.md](PRODUCTION_RUNTIME_JOBS.md),
[CONNECTOR_UPDATES.md](CONNECTOR_UPDATES.md), [BACKUP_SCHEDULER.md](BACKUP_SCHEDULER.md),
[PRODUCTION_PILOT.md](PRODUCTION_PILOT.md), [SUPPORT_PROCESS.md](SUPPORT_PROCESS.md).

## 1. Who decides

| Role | Who today | Does |
|---|---|---|
| Incident lead and sole decision-maker | **Owner** (one person) | Declares, sets severity, approves every restore, key rotation, customer notice, and re-opening of anything that was closed |
| Operator | none in production besides the Owner | Console access exists but is pinned by `PRODUCTION_OPERATOR_EMAILS`; no one else is authorised |
| Claude (repository work) | on request | Reads logs the Owner supplies, prepares fixes and drafts; **has no production access and decides nothing** |

Consequences of a single person:

- There is no second approver. Where a runbook says "security lead/Owner approves" it is the Owner, and the Owner
  should write the decision and time into the incident record (section 7) so it can be reviewed later.
- If the Owner is unreachable there is no one who may act. **OWNER DECISION:** name a deputy (person, scope, how they
  reach the key custody archives in [OWNER_KEY_CUSTODY.md](OWNER_KEY_CUSTODY.md)) or accept the outage risk explicitly.
- **OWNER DECISION:** who is the data-protection contact, and the channel on which the Owner is alerted (see section 6;
  there is no external uptime monitor yet, readiness review section 5).

## 2. Severity levels

Severity is about customer impact and data, not about how interesting the problem is. The Owner may raise it at any time.
The response times are internal working targets for the Owner, **not promises to customers**: the public FAQ states
"We do not promise response or recovery times" (`lang/en/home.php`, `failure`), and nothing here may be quoted to a
customer as an SLA.

| Level | Meaning | Examples | Internal target to start |
|---|---|---|---|
| **SEV1** | Platform down for everyone, or customer data/credentials exposed or suspected exposed, or a bad change reached customer sites | Site/login unreachable; leaked key or webhook secret; platform DB unrecoverable; Connector release breaking sites; cross-tenant data visible | Immediately; work through the first 15 minutes (section 3) |
| **SEV2** | One customer's site or one subsystem impaired, no data exposure | Backups failing for all sites; Stripe webhooks failing; one site confirmed compromised; storage outage | Same day |
| **SEV3** | Degraded, workaround exists | One failed backup, one failed job, one stuck Connector, mail delays | Next working day |
| **SEV4** | Question or minor defect | Support request, copy error | Support process |

Time targets are **OWNER DECISION** if they are ever to be published. Today nothing is published.

## 3. First 15 minutes (any SEV1/SEV2)

1. **Write down the time and what you saw.** Start the incident record (section 7). Do not rely on memory later.
2. **Do not change anything yet** except to stop damage. Do not "just retry". No restore, no `migrate:rollback`, no key
   regeneration (never generate a new `APP_KEY` expecting old ciphertext to decrypt, PLATFORM_DISASTER_RECOVERY scenario L).
3. **Classify:** platform down, deploy-related, secret/key, customer-site compromise, backup, Stripe, Connector release.
   Pick the scenario in section 5.
4. **Contain with the smallest switch that works** (section 4). Prefer reversible switches.
5. **Capture evidence before it rotates** (section 6): logs, `system:check`, failed jobs, activity rows.
6. **Check tenant exposure.** Ask: could one customer have seen or changed another customer's data? If yes it is SEV1 and
   a breach decision (section 8) is needed.
7. **Decide on customer communication** after you know scope. Do not announce what you have not confirmed. Do not say
   "secure", "guaranteed", "malware-free" or "fully recovered" (CLAUDE.md section 32).
8. **Record each decision** with time and reason.

Quick read-only checks, all existing:

```
php artisan system:check            # exit 1 on any ERROR; shows Safety switches that are on
php artisan system:check --json
php artisan queue:failed
```

and the Owner → System page (scheduler heartbeat, failed jobs). `GET /up` is the health endpoint. These read configuration
and the database only; they do not contact Stripe or storage.

## 4. Emergency stops (existing switches, nothing new)

| I want to stop | Use | Reversible? | Notes |
|---|---|---|---|
| All background jobs and the scheduler on production | `wpcaregrid-production-jobs close` (root; `status` reads it; `open` reverses) | yes | Closes scheduler timer/service and both Supervisor workers; waits for the running job (up to 150 s, backups queue 3700 s). `open` refuses while a deploy lock or maintenance marker exists. Starting a worker by hand with `supervisorctl` is outside this tool. With the fence open, a `supervisor.service` restart starts both workers again (`wpcaregrid-production-workers.service`); a plain `supervisorctl stop` does not keep them down |
| Scheduled customer backups | `BACKUP_SCHEDULER_ENABLED=false` (default) and refresh config cache | yes | Also closes on its own when the pilot closes. [BACKUP_SCHEDULER.md](BACKUP_SCHEDULER.md) |
| Connector auto-updates | `CONNECTOR_UPDATE_ENABLED=false` (or `CONNECTOR_UPDATE_ROLLOUT=disabled`) and refresh config cache | yes | Stops new offers/downloads. A download already verified inside a WordPress request may finish; the switch **cannot undo an installation** ([CONNECTOR_UPDATES.md](CONNECTOR_UPDATES.md)) |
| The customer portal and checkout during the pilot | `PRODUCTION_PILOT_ENABLED=false`, or remove one e-mail from `PRODUCTION_PILOT_ALLOWED_EMAILS` | yes | Any unmet pilot condition returns 404 for the whole pilot surface. Removing one e-mail stops that customer's portal and purchases, **unless `PRODUCTION_CUSTOMER_PORTAL_OPEN` is on**: then also switch that off, or stop the login. `PRODUCTION_PUBLIC_CHECKOUT_ENABLED=false` stops only new sales |
| The operator console | not opening it (it is gated); `php artisan operator:user <email> --disable` | disable is final until re-granted | On production `operator:user` refuses everything except `--disable` |
| Site-changing work while the platform database is in doubt | `PLATFORM_RECOVERY_MODE=true` | yes | Connector poll then delivers only inventory, health and license checks. Required before `platform:recovery-quarantine-queue --confirm-workers-stopped`. Reserved for DB recovery; see PLATFORM_DISASTER_RECOVERY |
| Remediation, restore, operator full admin | `SECURITY_REMEDIATION_ENABLED`, `BACKUP_RESTORE_ENABLED`, `ADMIN_ACCESS_OPERATOR_FULL_ADMIN` | must stay `false` | They are already off. **Verify with `system:check`; do not turn any of them on during an incident** |
| One customer's site connection | customer or operator disconnect; the credential is revoked and the Connector gets `401 CONNECTOR_REVOKED` | re-pair needed | [CONNECTOR.md](CONNECTOR.md) |
| A staff member's MFA lockout | `php artisan staff:mfa-reset <email>` | yes | Owner only |
| Scheduler and web during a deploy that went wrong | keep `/var/lib/wpcaregrid/deploy-maintenance` and `/var/lib/wpcaregrid/scheduler-paused` in place | yes | Do not remove either marker "to test" ([DEPLOYMENT.md](DEPLOYMENT.md) failed deployment) |

After any change to a `.env` value the config cache must be refreshed for it to take effect (a release does it; otherwise
the documented manual rebuild).

## 5. Scenarios

Every scenario: **detect, contain, fix, verify, tell.** "Tell" refers to the templates in section 9.

### 5.1 Site or login is down

- Detect: `GET /up` fails, `/login` fails, customer reports it. There is no external monitor yet: **OWNER DECISION**
  (readiness review section 5), so today detection may be a customer.
- Contain: if it started with a release, go to 5.2. Otherwise `php artisan system:check` on the host (application,
  database, queue, scheduler, safety must be `OK`), nginx/PHP-FPM/MySQL service status, disk space (backup staging needs
  `BACKUP_STAGING_MIN_FREE_MB`, 20 GiB by default).
- Fix: the cause decides. A host loss is PLATFORM_DISASTER_RECOVERY runbook 3; DB damage is runbook 2; both involve
  recovery mode and quarantine. Do not start workers right after any DB restore.
- Verify: `/up`, login, a Connector heartbeat, `system:check`, scheduler heartbeat younger than 5 minutes.
- Tell: customers on SEV1/SEV2 after scope is known. Stripe retries missed webhooks and Connectors retry on their own
  ([DEPLOYMENT.md](DEPLOYMENT.md) rollback section); say so only if it is true for the outage.

### 5.2 Failed deploy or release, rollback

Releases go through the gated helper (installed version 2.1.43): `package`, `preflight`, `release`. `preflight` and
`release` require the jobs fence closed (`wpcaregrid-production-jobs close`), then `open` afterwards.

- Detect: helper reports HOLD or a failed phase; smoke checks fail; errors after release. HOLD
  `file_mode_invalid` before any change means the helper ran with `umask 077`; run the same release again with `umask 022`.
- Contain: stop; do not rerun through an active gate and do not remove the nginx gate or the scheduler pause marker to
  make a check pass. Keep both until code, vendor, database and caches agree.
- Fix: inspect the exact phase and logs first. Code rollback = the previous reviewed SHA, per DEPLOYMENT "Rollback" and
  PLATFORM_DISASTER_RECOVERY runbook 1. If a migration ran, **stop** and read its `down()` first: rolling back migrations
  can destroy PROBONO rows, recovery offers, coupon fields and Owner-managed integration credentials (table in DEPLOYMENT
  "Rollback"). Restore database state only when required and only from the protected pre-deploy dump.
- Gap, stated plainly: a rehearsed **production** rollback runbook and a proven restore of that dump do not exist yet
  (readiness review blocker 7). Until they do, treat any database rollback as SEV1 and a decision for the Owner.
- Verify: `system:check`, both workers, scheduler, HTTP/security smoke checks; then `wpcaregrid-production-jobs open`.
- Tell: only if customers saw it.

### 5.3 Leaked or suspected-leaked secret or key

Applies to: `APP_KEY`, Stripe secret or webhook secret, storage credentials, `BACKUP_S3_SSE_C_KEY`, the platform backup
keyring, the Connector update private key, a staff password or MFA device, a pairing code, a Connector credential.

- Contain first, then rotate; never destroy old material before the replacement works ([OWNER_KEY_CUSTODY.md](OWNER_KEY_CUSTODY.md) rotation).
- **Connector update private key (A):** set `CONNECTOR_UPDATE_ENABLED=false`, treat any ZIP signed with it as untrusted,
  generate a new keypair offline, pin the new public key in a new reviewed Connector release, install it by hand once
  per site (custody section 8.A and 7.A).
- **Platform backup key (B) or SSE-C key (C) compromised:** rotation per custody section 7; **lost** is a different case (5.8).
- **Storage credential:** PLATFORM_DISASTER_RECOVERY runbook 5 (create least-privilege replacement, test read-only, switch,
  revoke old after success; do not destroy object history).
- **Stripe secret or webhook secret:** rotate in the Stripe dashboard, update `STRIPE_SECRET`/`STRIPE_WEBHOOK_SECRET` (and `STRIPE_WEBHOOK_ADMIN_KEY` if set) or
  Owner → Integrations (values entered there are encrypted with `APP_KEY`), refresh config, then read-only compare
  Stripe against local state (5.6). Stripe is the Owner's account console: Claude cannot do this.
- **`APP_KEY` exposed (not lost):** do **not** simply replace it. Encrypted values (integration credentials, tax
  identifiers, privacy exports) would become unreadable. This needs a plan before any change: **OWNER DECISION**, and
  possibly a re-encryption procedure that does not exist in the repository today.
- **Staff credential:** `operator:user <email> --disable`, `staff:mfa-reset`, review `admin_audit_events`.
- **A secret in git history or a log:** treat as leaked. CLAUDE.md section 11 lists what must never be logged.
- Evidence: where it was exposed, since when, who could read it, what it could do, what use was visible in provider logs.
- Verify: old secret refused, new one works, related `system:check` components `OK`.
- Tell: customers only if their data or credentials could have been reached; then see section 8.

### 5.4 Customer site found compromised by a scan

The detailed workflow is [SECURITY_INCIDENTS.md](SECURITY_INCIDENTS.md); this is the operator's view.

- Detect: a scan opens an incident automatically for a suspicious file with high confidence and high or critical severity
  (`SECURITY_INCIDENT_AUTO_OPEN`, on by default), and starts a verified FULL backup (`SECURITY_INCIDENT_AUTO_BACKUP`).
  A modified file is not malware; do not call it that (CLAUDE.md section 19). A scanner that is unavailable is not "clean".
- Contain: the incident status path is `open → investigating → containment → remediation → verification → resolved`.
  **`SECURITY_REMEDIATION_ENABLED` stays `false`**, so controlled remediation is not available in production. What the
  Owner can do: record the finding, tell the customer, ask them to act on their own site or agree separate work, use
  existing secure admin access only through `AdminAccessService` (maintenance level by default, temporary full admin
  only with explicit confirmation). Do not request any password.
- Evidence: finding ids, scan ids, the incident timeline, the verified backup uuid, Connector heartbeat times.
- Verify: resolution needs a rescan after the incident was opened, no high/confirmed finding still open, a health check
  after that point, and a recorded functional confirmation.
- Tell: the customer (template 9.2). Never fabricate or overstate a finding; state what was detected, when, and what is
  not known.

### 5.5 Failed or corrupt backup

- Only `verified` counts as success. `failed`, `corrupt`, `expired` are not backups. A failed pre-update backup yields
  `BACKUP_REQUIRED_FAILED` and the update does not proceed; do not bypass it.
- Detect: `backup.failed`, `backup.schedule_exhausted` appear as activity rows and logs only; there is no e-mail alert yet
  (readiness review section 5). Check with `php artisan backup:admin list <website-uuid>` and `backup:admin show <backup-uuid>`;
  `backup:reconcile-storage` compares metadata with storage and is **read-only** for customer objects.
- Contain: if the scheduler is the cause, `BACKUP_SCHEDULER_ENABLED=false`. Retrying a `TransferBackup` job is safe
  (`php artisan queue:retry <id>`). `backup:admin retry` and `verify` exist; use them per BACKUP_ENGINE.md. Do not delete
  or re-upload objects blindly.
- Corrupt after storage change or key problem: treat the affected backups as unavailable and take a new verified one.
- The scheduled customer-backup path is currently off in production and not proven against the real storage provider
  (readiness review verdict); do not tell customers a schedule is running unless the Owner has switched it on and seen a
  verified result.
- Tell: the customer if they have no verified backup younger than the plan's cadence. Say what exists, not what is hoped.

### 5.6 Stripe webhook failure

- Detect: Stripe e-mails the account owner on endpoint failures (**OWNER DECISION:** confirm that address is monitored);
  failed jobs; the `failed_webhooks` monitoring evidence; customers report a paid account not active.
- Facts that matter: a browser success page is not proof of payment; only the signed webhook activates service. Each event
  id is stored in the same transaction as its effects, so redelivery does not duplicate. A failed transaction rolls back and
  Stripe retries. An endpoint answering 500 "not configured" means `STRIPE_SECRET` is missing.
- Contain/fix: fix the cause (secret, deploy, database). Existing commands: `php artisan stripe:webhooks:drain` (the inbox
  drain), `stripe:subscriptions:reconcile`, `pricing:verify-stripe`, `billing:reconcile-checkout-discount <intent-uuid>`
  (read-only Stripe lookup for a missed promotion snapshot). Use the Stripe dashboard to resend events.
- Never infer paid state from a redirect, never synthesise provider events, never blind-retry an invoice-provider
  submission whose outcome is ambiguous (PLATFORM_DISASTER_RECOVERY, Stripe section).
- Pilot reminder: Stripe is in **test mode**; no real money moves.
- Tell: affected customers only; say what is verified.

### 5.7 Bad Connector release

- Detect: heartbeats stop or report errors after an update; sites report problems after a Connector update.
- Contain immediately: `CONNECTOR_UPDATE_ENABLED=false`, refresh config cache. This stops further offers; it does not
  reverse sites that already updated.
- Fix: a new fixed version, signed with the pinned key, rolled out again only after the local rehearsal
  (`scripts/connector/update-rehearsal/`). **Never downgrade through automatic metadata** ([CONNECTOR_UPDATES.md](CONNECTOR_UPDATES.md));
  keep the prior approved artifact for operator recovery and install it by hand per site if needed. Do not use
  `CONNECTOR_UPDATE_ROLLOUT=all` again until the cause is understood.
- Evidence: affected versions and counts, heartbeat times, the signed artifact hash, the release notes.
- Tell: the affected customers, per site.

### 5.8 Lost key

Follow OWNER_KEY_CUSTODY.md section 8 exactly: search every copy first (both sticks, envelopes, password manager,
old workstation), run the custody recovery test on whatever is found, and make no customer claim about recovery that
was not tested.

| Key | Effect if truly lost | First action |
|---|---|---|
| Connector update key | No new automatic updates can be signed; installed Connectors keep working | New keypair, new pinned release, manual install per site |
| Platform backup key `k1` | Existing platform DB backup artifacts cannot be decrypted; the running platform is unaffected | New key id and a fresh verified platform backup at once; DR objectives are unmet until it verifies |
| SSE-C key | Every customer backup object encrypted with it is **permanently unreadable** | Stop treating them as recovery points; new key; new full backups per site; tell affected customers honestly (template 9.4) |
| `APP_KEY` | Encrypted DB values are unreadable | Retrieve the escrowed original; do not generate a new one (scenario L) |

## 6. Evidence to collect

Collect read-only, store off the application host, never paste secrets into tickets or chat. Record hashes for files.

- Time line: first symptom, detection, each action with who and when.
- Worker down: password reset, activation and withdrawal mails wait in the queue; a reset link can expire there, so ask for a new one afterwards.
- `php artisan system:check --json` output; `queue:failed`; scheduler heartbeat age.
- Application and nginx logs for the window (`LOG_CHANNEL=daily`; no off-host log shipping exists yet: logs may rotate).
- Activity and audit rows: `admin_audit_events`, operator sign-in events, website activity, `backup.*`, security incident events.
- For a customer site: website uuid, incident/finding/scan ids, backup uuid and state, Connector version and last heartbeat.
- Stripe: event ids, dashboard delivery attempts (the dashboard, not the secret).
- For a deploy: release SHA, helper output (PASS/HOLD, phase), whether migrations ran.
- Preserve before changing: a copy of the database state if integrity is in doubt, and do not restore over it. Never restore
  into an untrusted host.
- Never include: passwords, bearer credentials, pairing codes, keys, license keys, storage credentials, session cookies.

## 7. Incident record

Keep one file per incident outside the application database (a private notes folder), named `YYYY-MM-DD-short-title`.
Fields: severity (and changes), detected by/at, declared at, scenario number, decisions with times and reasons,
actions, evidence locations, customers affected (by internal id, not by name in shared channels), notices sent,
resolved at.

## 8. Breach and personal data

The platform stores customer account, billing and site data. If personal data may have been accessed by someone who should
not have it (another customer, an attacker, a leaked backup), treat it as a possible personal-data breach.

- The legal duty and timelines (the GDPR 72 hour notification to the authority from becoming aware, and notifying data
  subjects in high-risk cases) must be confirmed with counsel. **OWNER DECISION:** the data-protection contact, the
  authority notification procedure and who may sign it. This document does not give legal advice and does not
  decide whether a particular event is notifiable.
- Write down the **time you became aware**; it starts the clock for any legal deadline.
- Decide scope with evidence: which tables or objects, which customers, since when, whether data was read or only
  exposed. Say "unknown" where it is unknown.
- Customer-facing text must not claim more than the evidence supports (template 9.3).

### 8.1 Vulnerability or serious incident in the Connector: EU reporting deadlines

Regulation (EU) 2024/2847 (Cyber Resilience Act), Article 14, applies since 2026-09-11. The Connector is very likely a "product with digital elements", also because
it belongs to a paid service. Counsel is asked to confirm; until then act as if it applies. The clock starts when we **become aware**, not when the fix is ready.

| What | Early warning | Notification | Final report |
|---|---|---|---|
| Vulnerability in the Connector that is **actively exploited** | 24 hours | 72 hours | 14 days after a fix or mitigation is available |
| **Severe incident** affecting the Connector's security (for example a leaked update signing key, a tampered package, malicious code reaching a customer's site) | 24 hours | 72 hours | one month after the 72-hour notification |

1. Write down the time we became aware (UTC) in the incident record.
2. The Owner reports through ENISA's single reporting platform, at the entry point of the Hungarian CSIRT coordinator. One report reaches both. Look up the current address on ENISA's
   website; it was not verified when this was written. **Create the access before it is needed.**
3. Early warning: product, that it is exploited or suspected malicious, the member states where customers are (today Hungary). Do not wait for details.
4. Notification: nature of the vulnerability and exploit, what we did, what customers can do, how sensitive the information is.
5. Inform the affected customers without delay, with the action they should take (update, or deactivate the Connector). See 5.7 and 9.2.
6. Fix, sign and release the Connector version, then send the final report: severity, impact, cause or attacker if known, the fix.

A vulnerability that nobody exploits has no reporting deadline: fix it and record it. A report by an outsider goes to the contact address in the terms; answer it and never threaten the reporter.
Personal data affected as well: section 8 applies separately, with its own 72 hours.

## 9. Customer communication templates

Rules for every message: say what happened and when, what is and is not known, what the customer should do (if anything),
and when the next update comes. Never ask for a WordPress, hosting, FTP or database password. Never claim "100% secure",
"guaranteed", "malware-free", "fully recovered" or a recovery time. Do not name another customer. The Owner reviews and
sends it; templates are drafts, not legal text. Replace every `<...>`. Hungarian versions are drafts and should be
checked by a native reviewer before first use.

### 9.1 Service disruption

**EN**

> Subject: WP CareGrid: service disruption on <date>
>
> Hello <name>,
>
> Since <time, timezone> some WP CareGrid functions have been unavailable: <what, for example the customer portal /
> backups / checks>. Your website itself <is not affected by this / may be affected: describe>.
>
> What we know: <confirmed facts only>. What we do not know yet: <open questions>.
> We are working on it and will write again by <time>, or earlier if something changes.
>
> You do not need to do anything. <or: What you can do: ...>
>
> WP CareGrid

**HU**

> Tárgy: WP CareGrid: szolgáltatáskiesés <dátum>
>
> Kedves <név>!
>
> <időpont, időzóna> óta a WP CareGrid egyes funkciói nem elérhetők: <mi, például az ügyfélportál / mentések / ellenőrzések>.
> A weboldalát ez <nem érinti / érintheti: részletezés>.
>
> Amit biztosan tudunk: <csak megerősített tények>. Amit még nem tudunk: <nyitott kérdések>.
> Dolgozunk rajta, és <időpontig> újra írunk, vagy korábban, ha változik a helyzet.
>
> Önnek most nincs teendője. <vagy: Amit tehet: ...>
>
> WP CareGrid

### 9.2 Security finding on the customer's site

**EN**

> Subject: Security finding on <site> (detected <date>)
>
> Hello <name>,
>
> Our scan on <date, time> detected <exact description, for example: a file that matches a rule for suspicious code at
> <path>>. This is a finding from a rule-based check. It is not by itself proof that the site is compromised, and we have
> not confirmed <what is unconfirmed>.
>
> What we have done: <for example: a verified backup was taken on <date>; the finding was recorded>.
> What happens next: <agreed steps, who does what, what is separate paid work>.
> What we need from you: <only actions on the customer's side>. We never ask for your WordPress, hosting or database
> password.
>
> WP CareGrid

**HU**

> Tárgy: Biztonsági találat a(z) <oldal> oldalon (észlelve: <dátum>)
>
> Kedves <név>!
>
> A(z) <dátum, idő> ellenőrzésünk <pontos leírás, például: egy gyanús kódra vonatkozó szabálynak megfelelő fájlt talált itt:
> <útvonal>>. Ez egy szabályalapú ellenőrzés találata, önmagában nem bizonyítja, hogy az oldal feltört, és <ami nem
> megerősített> nem erősítettük meg.
>
> Amit eddig tettünk: <például: <dátum> napon ellenőrzött mentés készült; a találatot rögzítettük>.
> A következő lépések: <egyeztetett lépések, ki mit csinál, mi számít külön fizetett munkának>.
> Amire szükségünk van Öntől: <kizárólag ügyféloldali teendők>. A WordPress-, tárhely- vagy adatbázis-jelszavát soha nem kérjük.
>
> WP CareGrid

### 9.3 Possible personal-data incident

Use only after the Owner has decided, with counsel, that notice is required or wise. Facts only.

**EN**

> Subject: Notice about a security incident affecting WP CareGrid
>
> Hello <name>,
>
> On <date> we became aware that <what happened, plainly>. The affected data may include <categories, exactly those
> supported by the evidence>. It does not include <only if verified, for example: passwords, which we do not store for
> your websites>. We have not found evidence that <only if true>; our investigation is not complete.
>
> What we did: <contained, rotated, preserved evidence>. What you should do: <specific steps, or "nothing at this time">.
> We will update you by <time>. Contact: <Owner decision: address>.
>
> WP CareGrid

**HU**

> Tárgy: Tájékoztatás a WP CareGrid-et érintő biztonsági eseményről
>
> Kedves <név>!
>
> <dátum> napon tudomást szereztünk arról, hogy <mi történt, egyszerűen>. Az érintett adatok között szerepelhet <kategóriák,
> pontosan amit a bizonyítékok alátámasztanak>. Nem érinti <csak ha ellenőrzött, például: a jelszavakat, amelyeket a
> weboldalaihoz nem tárolunk>. Nem találtunk arra utaló jelet, hogy <csak ha igaz>; a vizsgálat még nem zárult le.
>
> Amit tettünk: <elkülönítés, kulcscsere, bizonyítékok megőrzése>. Amit Ön tehet: <konkrét lépések, vagy „jelenleg nincs teendő”>.
> <időpontig> újabb tájékoztatást adunk. Kapcsolat: <tulajdonosi döntés: cím>.
>
> WP CareGrid

### 9.4 Backups not available

**EN**

> Subject: Backups for <site>: current status
>
> Hello <name>,
>
> Earlier backups of <site> taken before <date> are currently not available to us: <honest reason, for example: the key
> needed to read them could not be recovered / the storage could not be read>. We cannot restore from them.
>
> Backups taken since <date> are verified. Last verified backup: <date>. We are taking a new verified backup now and will
> confirm when it is complete.
>
> We are sorry. If you keep your own copy, please keep it.
>
> WP CareGrid

**HU**

> Tárgy: A(z) <oldal> mentései: aktuális állapot
>
> Kedves <név>!
>
> A(z) <oldal> <dátum> előtt készült korábbi mentései jelenleg nem érhetők el számunkra: <őszinte ok, például: az olvasásukhoz
> szükséges kulcsot nem sikerült visszaállítani / a tárhely nem olvasható>. Ezekből nem tudunk visszaállítani.
>
> A(z) <dátum> óta készült mentések ellenőrzöttek. Az utolsó ellenőrzött mentés: <dátum>. Most új, ellenőrzött mentést készítünk,
> és jelezzük, ha elkészült.
>
> Elnézést kérünk. Ha saját másolatot is tart, kérjük, őrizze meg.
>
> WP CareGrid

### 9.5 All clear

**EN**

> Subject: WP CareGrid: update on <date> disruption
>
> Hello <name>,
>
> The functions affected since <time> are available again as of <time>. Cause: <short, accurate>. What we changed:
> <short>. <If relevant: What was lost or could not be verified: ...>. We are reviewing the incident and will make
> changes where it shows a gap.
>
> WP CareGrid

**HU**

> Tárgy: WP CareGrid: frissítés a(z) <dátum> kiesésről
>
> Kedves <név>!
>
> A <időpont> óta érintett funkciók <időpont> óta újra elérhetők. Az ok: <rövid, pontos>. Amin változtattunk: <rövid>.
> <Ha releváns: Ami elveszett vagy nem volt ellenőrizhető: ...>. Az esetet felülvizsgáljuk, és ha hiányosságot mutat, módosítunk.
>
> WP CareGrid

## 10. Post-incident review template

Within a week of closing SEV1 or SEV2. Blameless: about the system and the process.

```
Incident:           <id/title>        Severity: <>   Duration: <detected - resolved>
Summary:            <3 sentences>
Impact:             <customers (count), data, money, trust; what was NOT affected, with evidence>
Timeline:           <time - event - decision/action, from the incident record>
Detection:          <how found; could it have been found earlier; was monitoring missing>
Root cause:         <what actually failed; facts, not guesses>
What went well:     <>
What went badly:    <>
Switches/commands used: <which of section 4, any that did not behave as documented>
Customer communication: <what was sent, when; anything unclear or too late/early>
Data/legal:         <was personal data involved; decisions and who was told; counsel contacted?>
Follow-ups:         <action | owner | due | tracked where>
Docs to update:     <this file, DEPLOYMENT, key custody, PROJECT_STATUS>
Claims to check:    <did any public statement or plan promise turn out to be wrong>
```

## 11. Known gaps (do not assume they are closed)

- No external uptime or disk monitor and no push/SMS channel to the Owner (readiness review section 5).
- No status page; customer notice is e-mail from the Owner.
- No e-mail alert on backup failure or `schedule_exhausted`.
- No rehearsed production rollback or restore drill (blocker 7). No deputy for the Owner.
- No procedure for an exposed (not lost) `APP_KEY`.
- Support/incident contact address and hours are **OWNER DECISION** (see [SUPPORT_PROCESS.md](SUPPORT_PROCESS.md)).
- Breach-notification legal procedure and the data-protection contact are **OWNER DECISION**.
- This runbook has not been exercised. After the first real use or a drill, correct it in the post-incident review.
