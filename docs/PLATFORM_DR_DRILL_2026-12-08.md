# Platform database full-VPS-loss drill, 2026-12-08

First timed drill of runbook 3 (full VPS loss) of [PLATFORM_DISASTER_RECOVERY.md](PLATFORM_DISASTER_RECOVERY.md). Production was not touched: nothing was read from or written to the production host or its database.

## Setup

- Target: disposable Hetzner Cloud `cx23` (2 vCPU, 4 GB, Ubuntu 24.04, nbg1) in a dedicated drill project, deleted afterwards (server and SSH key; the project holds no servers).
- Source: newest platform backup in Hetzner `wpcaregrid-platform-db` (2026-12-08 12:00 UTC, 625 323 bytes, MySQL 8.4.13 dump), read with a bucket key.
- Application: the then-current `claude/ecstatic-wozniak-oemyuf` as a built artifact (`composer install --no-dev`, Vite build), nginx + PHP 8.4-fpm + MySQL 8.4.13.
- Secrets used: the platform backup keyring (k1, from the Owner's custody copy). **`APP_KEY` was not available**: it is not in independent escrow (Owner answer "NINCS"), so the target ran with a freshly generated key. This is the realistic "server lost, key lost" case.

## Timeline (UTC)

| Time | Step |
|---|---|
| 21:06:31 | Incident declared (T0); server created |
| ~21:07 | SSH reachable |
| 21:11 | PHP 8.4, nginx, MySQL 8.4.13 installed (after the repo-key fix below) |
| 21:12 | Built release artifact uploaded |
| 21:13 | Backup downloaded (0.41 s), manifest HMAC valid, SHA-256 matches manifest, decrypted |
| 21:13:19 | Import into an empty database: **7 s**, 109 tables |
| 21:13:57 | App boots on the restored database, `/up` = 200 |
| 21:14:15 | Recovery mode on, queue quarantine run, `/up` still 200 |

**Measured: about 7 min 45 s from T0 to "restored application answers `/up` with recovery mode on".** This is a lower bound, not an RTO: the operator already had the runbook, packages and artifact flow in mind, there was no DNS cutover, TLS, supervisor/scheduler setup, production `.env` reconstruction, Stripe/Connector re-checks or worker restart. The data was small (625 KB dump, 3 users, 1 customer, 1 website). Treat 8 h as still unproven for a production-sized database and the full checklist.

## Results

- Row counts after import equal the manifest `critical_counts` for every table checked (users 3, customers 1, websites 1, subscriptions 17, connectors 1, backups 9, backup_objects 22, website_jobs 133, stripe_events 35, admin_audit_events 40, billing_invoices 17, integration_credentials 0); migrations ledger complete, no pending migration.
- The recovery quarantine command works: on an empty queue it quarantined 0; with two synthetic queued jobs it quarantined 2, emptied `jobs`, and re-dispatched nothing.
- **Not tested here:** webhook-idempotency replay (no Stripe secret on the target, covered by existing tests only), real queued WebsiteJobs, scheduler/worker start, TLS/DNS, restore of customer backups.

## Findings

1. **`APP_KEY` is not escrowed (blocker for a real recovery).** With a fresh key the restored database loads, but encrypted columns are unreadable: 17 invoice intents (`commercial_snapshot`), 6 staff MFA credentials (owners/operators would have to re-enrol MFA) and 35 Stripe webhook inbox payloads. Integration credentials stored in the database would be unreadable too (none existed in this backup). Action (Owner): put the production `APP_KEY` into the independent escrow archive and record its KCV.
2. **The MySQL APT repository key shipped by `mysql-apt-config` was expired** (`EXPKEYSIG B7B3B788A8D3785C`); `apt-get update` refused the repo until the current key from `repo.mysql.com/RPM-GPG-KEY-mysql-2023` (valid to 2027-10-23) was installed into `/usr/share/keyrings/mysql-apt-config.gpg`. A real recovery would have lost time here: the runbook should say so.
3. **Backup manifest `release_sha` is empty** (`APP_RELEASE_SHA` is not set on the producer), so the restore cannot tell which release the dump belongs to; the drill used current main and the schema happened to match. Action (Claude, small follow-up): set it in the production env/helper and assert it at restore time.
4. A restored app needs the production release profile/env (`MARKETING_RELEASE_PROFILE`, `APP_URL`, owner/pilot settings) or it answers 404 on every public path; non-secret config must be reconstructable from a template, which the runbook mentions but no template for these switches exists yet.
5. Process note: while fixing the dotenv format a parse error echoed the platform backup key k1 into the local session log. k1 only protects platform database backups; the Owner decides whether to rotate it (new key id in the keyring, old id kept for the existing objects).

## Cleanup

Server and SSH key deleted (Hetzner shows 0 servers), local drill key, `.env` and S3 files shredded, card files shredded, bucket key and Hetzner token should be revoked by the Owner (they were created for this drill).
