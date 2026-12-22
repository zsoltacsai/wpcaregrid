# Data retention

What the privacy notice (`docs/legal-drafts/adatkezeles.hu.md`) promises and what keeps the promise. The times are the technical
defaults of `App\Privacy\RetentionPolicyDefaults`; change the notice and the code together.

| Data | Promise | Kept by |
|---|---|---|
| Contents of Stripe notifications | 30 days | `privacy:expire-short-lived` (`stripe_webhook_inbox`; the event ids stay in `stripe_events`). Exception: a notification that could not be processed stays until a person settles it. Only `failed` ones are counted by monitoring. |
| System e-mails: content / sending data | 30 / 180 days | the same command (`billing_email_outbox`). The text itself is not stored here, only its variables. The mail provider keeps its own copy: check its retention setting. |
| Failed background tasks (may contain an e-mail address) | 30 days | the same command (`failed_jobs`) |
| Sessions (IP address, browser) | 2 hours after the last use | unusable after 2 hours; the row goes with the same command, or earlier by Laravel's own clean-up |
| Password and activation links (e-mail address) | not named in the notice | the same command, after the longest validity (7 days) |
| Server and sign-in logs | at most 30 days | log rotation on the server, see below |
| Security event log | 1 year | nothing yet: the first entry is due in November 2027 |
| Customer backups | 30 days after the contract | `backup:delete-after-service-end` ([BACKUP_ENGINE.md](BACKUP_ENGINE.md)) |
| Account | closed 90 days after the contract, anonymised within 14 days | **not built**, see below |
| Order, accepted texts, sending of the order confirmation, payments, maintenance records | 5 years after the contract | kept; the first deletion is due in 2031 at the earliest |
| Order that was never paid (name, e-mail, address, tax number in `checkout_intents`) | **no time in the notice** | **not built**: needs a time in the notice and a deletion |
| Withdrawal statements | 5 years | kept; the first deletion is due in 2031 |
| Complaints, data protection requests | 3 years | by hand (mailbox, `privacy_requests`); the first is due in 2029 |
| Contact messages | 1 year after the last message | by hand, in the mailbox |
| Invoices | 8 years | Számlázz.hu and the accountant |
| Platform database backups | at most 12 months | **not built**: only an expiry date is stored, nothing deletes the files (docs/PLATFORM_DISASTER_RECOVERY.md); the Owner setting also allows more than 12 monthly copies |

## `privacy:expire-short-lived`

Daily at 03:50, **off unless `PRIVACY_SHORT_RETENTION_ENABLED` is exactly on**, never in platform recovery mode. `--dry-run` counts and
deletes nothing. It removes finished records only: an event or e-mail that still waits for processing stays. Failed events are counted by
monitoring until they are settled. Failed mails and failed tasks are counted until this command removes them (180 and 30 days), so look
at them before that. Owner Admin → System shows records that are two days past their time.
The row of an order confirmation stays with the contract, because it proves that the confirmation was sent. The times are fixed in the
code: a policy activated under Privacy retention in Owner Admin does not change them. The switch is separate from
the `M12_*` switches, which guard customer profiles and evidence and stay off. The public sale does not open while it is off.

## Logs on the server

Checked on 2026-12-22: the `logrotate` package is **not installed**, so `/var/log/nginx` has grown without rotation since November, and
the systemd journal has a size limit (500 MB) but no time limit. Before the privacy notice is published:

1. Install `logrotate`; move `/etc/logrotate.d/nginx.pre-wpcg-confinement` away (a second rule for the same files); dry run, then one run.
2. Keep the rotated files 30 days at most, the application log included.
3. Give the journal `MaxRetentionSec=30day`.

## Accounts after the contract

No tool closes and anonymises a real account yet (`PrivacyProfileAnonymizer` runs with synthetic data only). It must keep the order, the
accepted texts and the billing identity for their own time. It is needed 90 days after the first contract ends; until then a request for
erasure is handled by hand.

## Platform database backups and unpaid orders

Both are missing and both are needed before the privacy notice is published:

- Platform backups: delete the copies whose expiry date has passed, never the last verified one, and limit the setting to 12 monthly
  copies. Check first whether the bucket has a lifecycle rule or object lock.
- Unpaid orders: agree on a time (suggestion: 90 days after the checkout ended), add it to the notice in both languages, then delete them.
- Proof that an order confirmation was sent is kept with the contract, not for 180 days: say so in the notice.
