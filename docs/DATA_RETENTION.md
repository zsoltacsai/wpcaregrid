# Data retention

What the privacy notice (`docs/legal-drafts/adatkezeles.hu.md`) promises and what keeps the promise. The times are the technical
defaults of `App\Privacy\RetentionPolicyDefaults`, for unpaid orders a constant in `App\Privacy\ShortRetention`; change the notice and the code together.

| Data | Promise | Kept by |
|---|---|---|
| Contents of Stripe notifications | 30 days | `privacy:expire-short-lived` (`stripe_webhook_inbox`; the event ids stay in `stripe_events`). Exception: a notification that could not be processed stays until a person settles it. Monitoring counts `failed` ones and ones that wait for more than an hour. |
| System e-mails: content / sending data | 30 / 180 days | the same command (`billing_email_outbox`). The text itself is not stored here, only its variables. The mail provider keeps its own copy: check its retention setting. |
| Failed background tasks (may contain an e-mail address) | 30 days | the same command (`failed_jobs`) |
| Sessions (IP address, browser) | 2 hours after the last use | unusable after 2 hours; the row goes with the same command, or earlier by Laravel's own clean-up |
| Password, activation and staff invitation links (e-mail address) | not named in the notice | the same command, after the longest validity of links in the same table (7 days; staff 72 hours) |
| Server and sign-in logs | at most 30 days | log rotation on the server, see below |
| Security event log | 1 year | nothing yet: the first entry is due in November 2027 |
| Customer backups | 30 days after the contract | `backup:delete-after-service-end` ([BACKUP_ENGINE.md](BACKUP_ENGINE.md)) |
| Account | closed 90 days after the contract, anonymised within 14 days | `privacy:close-ended-accounts`, off by default, see below |
| Order, accepted texts, sending of the order confirmation, payments, maintenance records | 5 years after the contract | kept; the first deletion is due in 2031 at the earliest |
| Order that was never paid (name, e-mail, address, tax number in `checkout_intents`) | 90 days | the same command. An order with a payment, a subscription or a billing identity stays. The VAT number check (VIES answer) of such an order, and one that refused the order, goes at the same age; the check of a paid order is accounting data and stays (8 years); each payment has its own check, tied to the billing details and kept with its invoice data ([INVOICE_DATA.md](INVOICE_DATA.md)), so the invoice evidence does not depend on the order. No order goes while any Stripe notification is unsettled, because a paid order whose notification failed looks unpaid. Its coupon reservation goes with it, so a coupon used only by such orders can be deleted again. **Gap:** an order whose delayed payment failed keeps its Stripe subscription id and stays; delete it by hand. |
| Withdrawal and termination statements | 5 years | kept; the first deletion is due in 2031 |
| Complaints, data protection requests | 3 years | by hand (mailbox, `privacy_requests`); the first is due in 2029 |
| Contact messages | 1 year after the last message | by hand, in the mailbox |
| Invoices | 8 years | Vendolum (our own invoicing system) and the accountant |
| Platform database backups | at most 12 months | `platform:database-backup-expire` ([PLATFORM_DISASTER_RECOVERY.md](PLATFORM_DISASTER_RECOVERY.md)), off by default |

## `privacy:expire-short-lived`

Daily at 03:50, **off unless `PRIVACY_SHORT_RETENTION_ENABLED` is exactly on**, never in platform recovery mode. `--dry-run` counts and
deletes nothing. An event or e-mail that still waits for processing stays; an unpaid order goes whatever its status. Failed events are counted by
monitoring until they are settled. Failed mails and failed tasks are counted until this command removes them (180 and 30 days), so look
at them before that. Owner Admin → System shows records that are two days past their time.
The row of an order confirmation stays with the contract, because it proves that the confirmation was sent. The times are fixed in the
code: a policy activated under Privacy retention in Owner Admin does not change them. The switch is separate from
the `M12_*` switches, which guard customer profiles and evidence and stay off. The public sale does not open while it is off.

## Logs on the server

Set up on the production server on 2026-12-22 (`logrotate` 3.22, `logrotate.timer`, every night). The rules are on the server, not in a release:

| Log | Rule |
| --- | --- |
| `/var/log/nginx/*.log` | daily, 14 kept |
| Application log and worker logs (`shared/storage/logs/laravel.log`, `worker-*.log`), production PHP-FPM log | daily, 14 kept |
| `fail2ban.log`, `btmp`, `wtmp` | weekly, 3 kept |
| systemd journal | files close after 3 days and are deleted at 27 days (`journald.conf.d/wpcg-retention.conf`), 500 MB at most |
| auditd | rotates itself by size (5 files of 8 MB, about one day on 2026-12-22) |

- nginx uses `copytruncate` **on purpose**. The usual reopen signal hands the log file to `www-data`; the confined nginx master has no `dac_override`, so it could not open the file at the next reload or boot. Do not change this back.
- The first rotation on 2026-12-22 holds older lines too (nginx and application log). Those files are deleted by about 2027-01-06, `fail2ban`/`btmp`/`wtmp` by about 2027-01-20. The lines that would have become older than 30 days were cut on 2026-12-23, before the privacy notice was published.
- Not limited by time: the MySQL error logs and package manager logs. They are not visitor logs.
- The rules from before the change are in `/root/logrotate-before-20261222`.

## Accounts after the contract

`privacy:close-ended-accounts` runs daily at 04:02, **off unless `PRIVACY_ACCOUNT_CLOSING_ENABLED` is exactly on**, never in platform recovery
mode. It closes and anonymises in one step, 90 days after the last contract of the customer ended; the 14 days of the notice are left for
accounts that must wait. It cannot be undone. `--dry-run` lists what is due and what each account waits for.

- **Goes:** name, e-mail, company, address, tax number and language of the profile and the login, the password, sessions and links, the website addresses, the connector credentials. The site itself is never contacted.
- **Stays as evidence:** orders with their name, e-mail and website address, accepted texts, billing identities, payments, Stripe identifiers and maintenance records. A maintenance record (events, findings, job results) can still name the website. Owner Admin → Customers finds a closed account by the e-mail of its order and shows those orders; an account without an order cannot be found by e-mail.
- **Counts as a contract:** every subscription, internal plans included, and paid recovery offers (90 days from payment and completion). An unpaid, paused or past due subscription has not ended: Stripe must be set to cancel it.
- **Waits for:** `backups_stored` (their deletion comes first; a hold or a longer time set by the Owner keeps the account too), `privacy_request_open` (a copy or a correction), `offer_open` (a draft, open or paid recovery offer: complete or cancel it), `dispute_open` (also a dispute not linked to any customer; until Stripe closes it or the Owner marks it resolved), `mail_waiting`, `recent_order` (10 days, by customer or e-mail), `stripe_notification_unsettled` (any customer's), `staff_login`. For a customer without a Stripe customer id (internal plan only) a stranger can prolong `recent_order` by starting orders with that address; System shows it.
- **Not covered:** a customer who never had a subscription (for example only a recovery offer), and an account whose erasure is asked for earlier. Both by hand.
- Closed websites are not monitored any more, their open incidents are settled and an open closure request is completed. An open erasure request is finished by hand. A late payment of the old contract is still recorded and the Owner is told. The Owner cannot edit or reopen the account.
- The same person can buy again later and gets a new account; the old website and history do not come back.
- After a restore of the platform database the next run repeats the closing, because the due date comes from the subscriptions. **Before** switching it back on, compare Stripe with the local subscriptions: a purchase made after the backup is not known locally yet.
- Owner Admin → System shows accounts two days past their time, and ended subscriptions without an end date.

## Platform database backups

`platform:database-backup-expire` deletes them after their expiry date, 360 days at the latest. It is off by default. Exception: without a fresh verified copy nothing is deleted, and the three
newest verified copies always stay; that is longer than 12 months only if backups have not worked for a long time. Check the bucket before switching it on:
versioning, object lock or a lifecycle rule would break the promise or the backups (docs/PLATFORM_DISASTER_RECOVERY.md).
