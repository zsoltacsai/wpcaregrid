# Data retention

What the privacy notice (`docs/legal-drafts/adatkezeles.hu.md`) promises and what keeps the promise. The times are the technical
defaults of `App\Privacy\RetentionPolicyDefaults`; change the notice and the code together.

| Data | Promise | Kept by |
|---|---|---|
| Contents of Stripe notifications | 30 days | `privacy:expire-short-lived` (`stripe_webhook_inbox`; the event ids stay in `stripe_events`) |
| System e-mails: content / sending data | 30 / 180 days | the same command (`billing_email_outbox`). The text itself is not stored here, only its variables. The mail provider keeps its own copy: check its retention setting. |
| Failed background tasks (may contain an e-mail address) | 30 days | the same command (`failed_jobs`) |
| Sessions | 2 hours after the last use | Laravel session lifetime |
| Server and sign-in logs | at most 30 days | log rotation on the server, see below |
| Security event log | 1 year | nothing yet: the first entry is due in November 2027 |
| Customer backups | 30 days after the contract | `backup:delete-after-service-end` ([BACKUP_ENGINE.md](BACKUP_ENGINE.md)) |
| Account | closed 90 days after the contract, anonymised within 14 days | **not built**, see below |
| Order, accepted texts, withdrawal statements, maintenance records | 5 years after the contract | kept; the first deletion is due in 2031 at the earliest |
| Invoices | 8 years | Számlázz.hu and the accountant |
| Platform database backups | at most 12 months | the platform backup schedule |

## `privacy:expire-short-lived`

Daily at 03:50, **off unless `PRIVACY_SHORT_RETENTION_ENABLED` is exactly on**, never in platform recovery mode. `--dry-run` counts and
deletes nothing. It removes finished records only: an event or e-mail that still waits for processing stays and shows up in monitoring.
The row of an order confirmation stays with the contract, because it proves that the confirmation was sent. The switch is separate from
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
