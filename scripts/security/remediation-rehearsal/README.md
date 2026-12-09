# Security-remediation rehearsal harness (local fixture only)

The report, results and limits are in [docs/REMEDIATION_REHEARSAL.md](../../../docs/REMEDIATION_REHEARSAL.md).
The same fixture also drives the **operator-assisted restore** rehearsal (see the last section and
[docs/OPERATOR_ASSISTED_RESTORE.md](../../../docs/OPERATOR_ASSISTED_RESTORE.md)).

This harness builds a **throw-away** WordPress + Laravel pair on loopback and drives the real operator console and
the real Connector through the remediation matrix. It never contacts production, staging, the pilot site, a customer
site or an Owner key. `SECURITY_REMEDIATION_ENABLED=true` is written only into the fixture's own `.env` (inside
`$REHEARSAL_DIR`); no committed default changes, and `exit-check.sh` turns it back off.

## Requirements (Linux)

- PHP on a branch listed in `config/compatibility.php` `tested_php_branches` (8.2-8.5), with mysqli, pdo_sqlite,
  sodium, zip, curl: `REHEARSAL_PHP=/path/to/php`. On an untested branch every mutating capability is UNKNOWN and the
  product correctly refuses everything, so `setup.sh` stops early.
- `composer install` done in the repo root and in `wordpress/`.
- An extracted MariaDB 11.4 binary tarball: `REHEARSAL_MARIADB=/path/to/mariadb-11.4.x-linux-systemd-x86_64`
  (default `~/.cache/wpcaregrid-rehearsal/mariadb`). On distributions without `libcrypt.so.1`, put a copy in
  `$REHEARSAL_MARIADB/compat-lib/`.
- `openssl`, `socat`, `jq`, `curl`, `unzip`, `git`.
- Outbound HTTPS to `api.wordpress.org`, `downloads.wordpress.org` and `*.svn.wordpress.org`: the product's repair
  source and integrity checksums come from WordPress.org.
- About 2 GB free under `$REHEARSAL_DIR` (backups are real). If `/tmp` is a small tmpfs, point `TMPDIR` and
  `REHEARSAL_DIR` at `/home`.

## Run

```bash
export TMPDIR=$HOME/.cache/rr-tmp REHEARSAL_DIR=$HOME/.cache/rr-tmp/remediation-rehearsal
export REHEARSAL_PHP=/path/to/php8.5
./all.sh            # two fixture instances, logs into docs/evidence/remediation-rehearsal/, about 45 minutes
```

`all.sh` runs everything in the order the report needs:

| Script | Row | What |
|---|---|---|
| `setup.sh` | - | build the fixture (refuses to overwrite; run `teardown.sh --purge` first) |
| `scan-sample.sh` | 8 | full scan of clean WordPress + benign plugins with remediation **off**; lists every medium/high finding |
| `run-restore.sh` | 6 | verified FULL backup, change, isolated restore of that backup through the console, post-restore checks |
| `run-matrix.sh` | 0, 7, 1-5, 2-4 | quarantine + undo, refused cases, core and plugin repair, deactivation, one finding at a time |
| `exit-check.sh` | 9 | switches back to `false`, `config:cache`, `system:check`, a request refused `REMEDIATION_DISABLED` |
| `teardown.sh` | - | stop listeners and MariaDB, remove the git worktree; `--purge` deletes `$REHEARSAL_DIR` |

Each script can also be run on its own against a fixture from `setup.sh`. `run-restore.sh` leaves its instance in the
restore's end state; build a new fixture before `run-matrix.sh`.

## Fixture design

- **Laravel:** a detached `git worktree` of the committed `HEAD` (vendor symlinked), SQLite, `QUEUE_CONNECTION=database`,
  local backup storage inside `$REHEARSAL_DIR`, `APP_ENV=testing`. `php -S` on 127.0.0.1:8427 behind `socat` TLS on
  `https://localhost:8543` (self-signed certificate created at setup).
- **WordPress:** the locked core from `wordpress/vendor/johnpbloch/wordpress-core` copied to `$REHEARSAL_DIR/site`,
  the Connector from `git archive HEAD`, and the plugins in `plugins.txt` (every file checked against WordPress.org
  checksums by `verify-plugin.php`). `php -S` on 8429 behind `socat` TLS on `https://localhost:8544`. Throw-away
  MariaDB on a unix socket only.
- **Quarantine:** `WP_CAREGRID_QUARANTINE_DIR=$REHEARSAL_DIR/quarantine`, a sibling of the web root.
- **Restore isolation:** `fixture-gate.php` is a fixture `RestoreIsolationGateProvider` (`rehearsal-fixture-gate`):
  while a gate is held, `wp-router.php` answers every public request with 503. It stands in for a host's real
  isolation provider; it is **not** a production provider.
- **Operators:** `remediator@operators.example.invalid` (all permissions + `security.remediate`) and
  `reviewer@operators.example.invalid` (no `security.remediate`), both with TOTP enrolled. Passwords and TOTP
  secrets are generated per run into `$REHEARSAL_DIR/operators.json` (0600) and are never printed.
- **Tenant B:** a second customer and website (`tenant-b.example.invalid`, never contacted) for the cross-tenant rows.
- `s.sh` (`server.php`) and `w.sh` (`wp.php`) are fixture-only inspection/driver commands. `server.php` refuses to
  run unless the database is the fixture SQLite in the testing environment.

## Fixture-only shortcuts (stated in the report)

- Outgoing mail is suppressed (`pre_wp_mail`), WP-Cron is off, the Connector is polled by the harness.
- `run-matrix.sh` clears the rate limiter (`artisan cache:clear`) at the start of each row: the console allows 3
  remediation requests per minute per operator and 10 per hour per website, and the matrix needs more. Row 5k shows
  the limit itself.
- `run-matrix.sh` back-dates backups to make the newest verified FULL backup stale (row 5i) and blanks
  `BACKUP_STORAGE` in the fixture `.env` to make the required backup impossible (row 5j).

## Operator-assisted restore rehearsal (profile `operator-restore`)

Proves the manual path "verified backup -> operator download -> restore by hand onto a blank WordPress" with live restore
(`BACKUP_RESTORE_ENABLED`) and remediation **off** in the fixture. Results and the staff runbook:
[docs/OPERATOR_ASSISTED_RESTORE.md](../../../docs/OPERATOR_ASSISTED_RESTORE.md).

```bash
export TMPDIR=$HOME/.cache/operator-restore-rehearsal-tmp REHEARSAL_DIR=$HOME/.cache/operator-restore-rehearsal
export REHEARSAL_PHP=/path/to/php8.5
./all-operator-restore.sh     # setup + run + teardown, logs into docs/evidence/operator-assisted-restore/, about 9 minutes
```

| Script | What |
|---|---|
| `REHEARSAL_PROFILE=operator-restore ./setup.sh` | the fixture with a small plugin set (`plugins-operator-restore.txt`), restore/remediation/operator downloads off, plus a `support` operator (no `backups.download`) and an `owner` login, both with TOTP in `operators.json` (0600) |
| `run-operator-restore.sh` | stages 1-6 (`STAGES="1 2"` runs only some): demo content and fingerprint, verified FULL backup through the console, damage + safety backup, Owner grant of `backups.download` + switch + operator download + audit/secret checks, manual restore onto a blank site (steps R1-R15), summary |
| `fingerprint.sh SITE LABEL OUT` | file count and sorted SHA-256 list hash of `wp-content` + root files in the shape of a files backup (`wp-config.php` not hashed) |
| `w.sh seed-content / mutate / dbsum [nocron] / install-blank` | fixture-only WordPress helpers (`wp.php`); `s.sh seed-support / operator / owner-audit / backup-uuid / pairing-code` on the Laravel side (`server.php`) |

Fixture-only shortcuts: the database checksum leaves out transients, `wp_caregrid_*` options and `session_tokens` (as the
dump does); the baseline is taken after a warm-up because WordPress writes lazily created rows on its first requests;
`BACKUP_OPERATOR_DOWNLOADS_ENABLED` is flipped in the fixture `.env` only; the safety backup uses `backup:admin run`
because the console's manual backup has a 60 minute cooldown; the restored site is served on the original's address by
swapping the fixture's `php -S` listener, standing in for a vhost/DNS switch.
