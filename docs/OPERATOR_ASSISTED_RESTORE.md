# Operator-assisted restore (internal staff runbook)

**Internal. English. Not a customer document: nothing here is shown or promised to customers.**

Status: rehearsed end to end on a **local fixture** on 2026-12-08 (UTC). Live restore stays off
(`BACKUP_RESTORE_ENABLED=false`); this runbook does not use or need it.

## What this is, and what it is not

Owner decision 2026-12-08: launch has **no customer-facing restore promise**. When a customer needs a restore, staff give
technical help: an operator downloads the **verified** backup objects (files archive, database dump, manifest) through the
internal operator download ([BACKUP_ENGINE.md](BACKUP_ENGINE.md), "Operator support download") and restores them **by hand**
onto the customer's WordPress with ordinary tools (`tar`, `gunzip`, the `mariadb`/`mysql` client, `sha256sum`, `jq`, `curl`).
No WP-CLI is needed.

Not part of this, **not built**: the automated customer restore: the host isolation provider, the broker and Host
Management Relay (HMR), the recovery intent/receipt envelopes, and the post-restore health and failed-restore recovery
design (findings A and B in [REMEDIATION_REHEARSAL.md](REMEDIATION_REHEARSAL.md), decisions in
[RESTORE_HEALTH_RECOVERY_DESIGN.md](RESTORE_HEALTH_RECOVERY_DESIGN.md), host contract in
[reports/m15-restore-isolation-host-provider-adr.md](../reports/m15-restore-isolation-host-provider-adr.md)). This
manual path does not replace any of that and does not make the product's `RESTORE` job safe to switch on. Do not enable
`BACKUP_RESTORE_ENABLED` or any live restore path because this runbook worked.

## Pre-conditions (all must hold, or stop)

1. **Customer authorisation.** The customer, identified as for any support request ([SUPPORT_PROCESS.md](SUPPORT_PROCESS.md)
   sections 4 and 5), has asked for the site to be restored and agrees to which backup (date) and that everything
   newer than that backup is lost. Record the ticket/reference, who asked, and the backup UUID. Never act on a request
   about someone else's website (tenant isolation).
2. **A verified backup only.** The backup is `verified`, not expired, not deleted, and the website page of the Operator
   Console offers its objects. The console refuses anything else (`BACKUP_NOT_DOWNLOADABLE`, `OBJECT_NOT_DOWNLOADABLE`).
   Prefer the newest verified FULL backup that predates the damage; check what the damage date is first (a backup taken
   after an infection contains the infection).
3. **Safety backup of the damaged state first**, whenever the target is the customer's live site (see step 1). It is the
   only way back if the restore makes things worse. Restoring onto a *blank or staging copy* leaves the damaged site
   untouched and is the preferred first move; switch the domain over only after the checks below.
4. **The operator** is active, has MFA, and holds `backups.view` plus `backups.download`. The Owner grants
   `backups.download` per operator in Owner Admin (it needs the confirmation box; it is not in the standard set), and
   `BACKUP_OPERATOR_DOWNLOADS_ENABLED=true` must be set on the server. On production the console's `backup_download`
   surface and the website pin must also be open ([PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md)).
5. **A workstation you may keep customer data on.** The objects contain the customer's whole database: user e-mails,
   **password hashes**, comments, orders. Use an encrypted disk, `umask 077` for the downloaded objects (step 2), a directory of your own; never e-mail,
   chat or ticket-attach the files; delete the working directory when the restore is accepted.
6. **Target ready:** a WordPress of **the same version as the manifest** (`wordpress_version`), the **same table prefix**
   (`database.table_prefix`), a database with `utf8mb4` that is empty or holds only a fresh install's tables (on the customer's live database see R3 and R8: the dump replaces the site tables), its own `wp-config.php` (own database credentials, own
   fresh salts), a writable `wp-content`, and enough free disk for archive + unpacked copy + database.
7. `SECURITY_REMEDIATION_ENABLED` and `ADMIN_ACCESS_OPERATOR_FULL_ADMIN` stay `false`. If hosting access is needed
   (SFTP/SSH, database), it is the customer's or the host's access given for this purpose, never a password the customer
   types into our systems.

## Runbook (verified steps)

Steps R1 to R13 are the numbered steps of the rehearsal log ([run.txt](evidence/operator-assisted-restore/run.txt)); R14 in the log is the serialization demonstration (see R9), R15 the in-place run. Variables: `WEBSITE_UUID`,
`BACKUP_UUID` (the verified backup to restore), `TARGET` (document root of the target WordPress), `DB_NAME`, `DB_USER`
(`MYSQL_PWD` is read from the environment, never typed on the command line or logged).

### 1. Safety backup of the current (damaged) state

On the application server, as the deployment user: `php artisan backup:admin run $WEBSITE_UUID --type=full`, then
`php artisan backup:admin show <the new backup uuid>` until the backup is `verified`. This needs the Connector to be
alive on the damaged site. (The console's "back up now" button also works, but it is refused `TOO_SOON` for 60 minutes
after any other manual backup, `BACKUP_MANUAL_COOLDOWN_MINUTES`; `backup:admin` is reason `recovery` and has no such
cooldown.) The safety backup has an `expires_at` (shown by `backup:admin show`): tell the Owner not to let it lapse, and keep it until
the restore is accepted. If the site or the Connector is gone, there is nothing to snapshot through the product: take a copy of
`wp-content` and a database export through the hosting access and note that in the ticket.

### 2. Download the objects (Operator Console)

Operator Console, the website, backup list: **Download Files archive**, **Download Database dump**, **Download Manifest**
of the chosen verified backup. The server streams from storage straight to your browser, checks the SHA-256 of
everything it read against the verified checksum before it sends the last block (a changed object ends as a visibly
short download, never as a complete-looking wrong one), sends the checksum in `X-Backup-Object-SHA256`, and writes the
owner audit rows `operator.backup_download_granted` and `_completed` (or `_refused` / `_interrupted`). Notes from the
rehearsal:

- The limit is **2 downloads a minute per operator** (10 an hour): the third object is answered `429` until the minute is
  over. Download `files` and `database` first, then wait a minute for the manifest (or take the manifest first).
- One download at a time per operator; a download is one pass (no resume): start again after an interruption.
- Rename the saved files to `files.tar.gz`, `database.sql.gz`, `manifest.json`.

```bash
umask 077; WORK="$(mktemp -d "$HOME/restore-XXXXXX")"; cd "$WORK"     # then put the three files here (0600 in a 0700 directory)
```

`umask 077` is for the raw objects only (they hold the customer's whole database). It is switched back to `umask 022`
before R4, so that nothing that lands in the target (`.maintenance`, the unpacked files) ends up `0600`/`0700`; `$WORK`
itself stays private.

### R1. Verify the downloads against the manifest

```bash
jq -r '.checksums | to_entries[] | select(.key != "algorithm") | "\(.value)  \(.key)"' manifest.json | sha256sum -c -
```

Both lines must say `OK`. Anything else: stop and download again; if it repeats, tell the Owner (the object may have changed in storage).

The manifest cannot vouch for itself, and a manifest of another backup would make the checksums above pass too. So two more
checks are **mandatory**:

```bash
# 1. the objects are the ticket's website and backup (WEBSITE_UUID / BACKUP_UUID from the ticket; must print true)
jq -e --arg w "$WEBSITE_UUID" --arg b "$BACKUP_UUID" '.website_uuid == $w and .backup_uuid == $b' manifest.json
# 2. the downloaded manifest.json is the verified object: both lines must show the same SHA-256
sha256sum manifest.json                                                                       # on the workstation
php artisan backup:admin show "$BACKUP_UUID" | grep -o 'object manifest.*sha256:[0-9a-f]*'    # on the app server
```

(The `X-Backup-Object-SHA256` header of the manifest download carries the same value, if you kept it.) A mismatch in
either: stop, and tell the Owner.

### R2. Read what the target must match

```bash
jq '{wordpress_version, table_prefix: .database.table_prefix, engine: .database.engine, server_version: .database.server_version,
     charset: .database.charset, tables: .database.tables, rows: .database.rows,
     files_compression: .files.compression, database_compression: .database.compression,
     files: .files | {file_count, uncompressed_size, wp_config, policy, skipped}}' manifest.json
PREFIX="$(jq -r .database.table_prefix manifest.json)"
```

`files_compression` / `database_compression` say how the objects are packed (`gzip` here: `tar -xzf`, `gunzip`); if one is
`none`, use `tar -xf` / plain `mariadb < database.sql` instead.
The archive holds `wp-content/` and up to four allowed root files (`.htaccess`, `.user.ini`, `web.config`, `robots.txt`;
two existed on the fixture) plus the redacted `root/wp-config.php`, **not WordPress core**: install the same core version first.
`wp_config: redacted` means `root/wp-config.php` has its secrets replaced by `removed-by-wp-caregrid`.

### R3. Target pre-flight

Same WordPress version as `wordpress_version`; `$table_prefix` in the target's `wp-config.php` equals `table_prefix` (a
different prefix makes the import create tables the site never reads, and it would leave the old ones in place); the
target database holds **no prefixed table that the dump will not replace**: compare `SHOW TABLES LIKE '${PREFIX}%'` with the
dump's `DROP TABLE IF EXISTS` list (R8). A fresh WordPress install's tables are all replaced; a prefixed table the dump does
not drop stays and can confuse the site (on the customer's live database check this before the import); free disk. Check the target's `max_allowed_packet` against the longest
statement in the dump:

```bash
zcat database.sql.gz | awk '{ if (length($0) > m) m = length($0) } END {print m " bytes"}'    # one INSERT holds up to 500 rows
mariadb -u "$DB_USER" "$DB_NAME" -N -e 'SELECT @@max_allowed_packet'                            # must be larger than that
```

### R4. Maintenance on (while the target is changed)

```bash
umask 022        # back from the 077 of step 2: the web server must be able to read .maintenance and the files you copy
printf '<?php $upgrading = %s;\n' "$(date +%s)" > "$TARGET/.maintenance"
```

WordPress itself ignores a `.maintenance` file older than 10 minutes (core behaviour, not measured here): a slow step
silently reopens the site, so refresh the file or work on a copy that is not public.

### R5. Inspect the files archive before unpacking it

```bash
tar -tzf files.tar.gz | wc -l                                        # entries
tar -tzf files.tar.gz | grep -cE '^/|(^|/)\.\.(/|$)'                 # must be 0 (absolute or ".." paths)
tar -tzf files.tar.gz | cut -d/ -f1 | sort | uniq -c                 # wp-content/ and root/ only
tar -tvzf files.tar.gz | grep -c '^[lh]'                             # must be 0 (symbolic or hard link entries)
tar -tvzf files.tar.gz | head -4                                     # owner/group are stored as 0/0
```

### R6. Unpack into a staging directory, never straight over the target

```bash
umask 022                     # (already set before R4)
mkdir stage && tar -xzf files.tar.gz -C stage --no-same-owner --no-same-permissions
```

The archive stores owner `0/0` and fixed modes `0644` (files) / `0755` (directories). Ownership: an ordinary user's
files are always owned by that user. **Run as `root`, they are owned by `root` whichever owner option is used**
(`--no-same-owner` only stops tar from restoring the stored owner; the extracting user, `root`, owns the result), and PHP,
running as the web user, then cannot write them. That is why R10 always ends with `chown -R <web user>:`. Modes:
`--no-same-permissions` applies the umask to the stored modes, so under `umask 022` they come out `0644`/`0755`; under the
`umask 077` of step 2 they would come out `0600`/`0700`, and `cp -a` in R7 would carry that into the target. That is why
the umask is switched back before R4.
Look at `stage/root/wp-config.php` for **settings worth carrying over by hand** (custom `define()`s such as constants of
other plugins, `WP_HOME`, multisite) but **never copy that file over the target's `wp-config.php`**: its database user,
password and the eight keys/salts are gone, and copying it takes the site down.

### R7. Copy into the target

```bash
cp -a stage/wp-content/. "$TARGET/wp-content/"
for f in .htaccess .user.ini web.config robots.txt; do [ -f "stage/root/$f" ] && cp -a "stage/root/$f" "$TARGET/$f"; done
```

On a live (damaged) site this **overwrites** files from the backup but **never deletes** anything: files that were
added after the backup (or by an attacker) stay. Remove them deliberately (compare the file list with
`tar -tzf files.tar.gz`); the rehearsal shows the one leftover file this way. A restore that keeps an attacker's file is
not a restore.

### R8. Import the database

```bash
zcat database.sql.gz | head -3                                   # "-- WP CareGrid database backup", SET NAMES utf8mb4 ...
zcat database.sql.gz | grep -c '^DROP TABLE IF EXISTS'            # 12 here: each site table is dropped and recreated
read -rs MYSQL_PWD; export MYSQL_PWD                              # typed once, never on a command line (or use a 0600 --defaults-extra-file)
gunzip -c database.sql.gz | mariadb -u "$DB_USER" "$DB_NAME"
```

The dump `DROP`s and recreates **every table of the site** (only tables with the site prefix; no other database, no
`GRANT`, no `SET GLOBAL`). On the customer's live database that is the destructive moment: be sure of step 1. The dump is
self-contained (`SET NAMES` with the charset of the manifest's `database.charset`, `utf8mb4` here; the collations in the dump,
`utf8mb4_unicode_520_ci` on the fixture, are whatever the original tables had); it was made by the engine in the manifest
(`engine`, `server_version`). Importing it into a much older MySQL/MariaDB is possible but was not tried here.

**The Connector's own options are not in the dump** (credential, job and backup-index records; transients are left out
too). Only its cron hook names appear. So after an import, **the restored site is no longer paired** (verified, on the
blank site and on the damaged original): see step R13.

### R9. URLs

```bash
mariadb -u "$DB_USER" "$DB_NAME" -N -e "SELECT option_name, option_value FROM ${PREFIX}options WHERE option_name IN ('siteurl','home')"
```

If they equal the address the site is served from, nothing is needed. If the address differs (staging copy, new
domain), **do not edit the dump or the tables with `sed`/`UPDATE ... REPLACE()`**: serialized values (options, widget
settings, builders, post meta) carry string lengths, and a changed length makes the value unreadable; PHP then drops it
silently. The rehearsal shows it on a real option (`s:31:"https://localhost:8544/support/"`): after a text replace the value no
longer unserializes; unserialize, replace, serialize does. Use a serialization-aware tool (WP-CLI `search-replace`, which
is allowed on staff machines but is not part of this product), and do it on a copy. This path was **not** rehearsed beyond
that demonstration.

### R10. File permissions

```bash
find "$TARGET/wp-content" -type f ! -perm 0644 | wc -l ; find "$TARGET/wp-content" -type d ! -perm 0755 | wc -l      # both must be 0
chown -R "<web user>:" "$TARGET/wp-content"                                                                         # always
stat -c %U "$TARGET/wp-content/uploads"                                                                             # the web server's user
```

Both counts are 0 on a blank target after a correct unpack (the rehearsal asserts it, with the umask of step 2 and R6 as
prescribed above). If not (a `umask 077` leaked into the unpack, or the target held other modes), set them deliberately:
`find "$TARGET/wp-content" -type f -exec chmod 0644 {} +` and `... -type d -exec chmod 0755 {} +`.
The `chown` is **unconditional**: the copy is owned by whoever unpacked it (`root` when run as `root`), and the web server's
user (on most hosts `www-data`, or the hosting account's own user) must own it. Uploads that cannot be written are the
usual "everything looks restored but media upload fails".

### R11. Maintenance off, switch the site over

```bash
rm -f "$TARGET/.maintenance"
```

then point the document root / DNS at the restored copy (for a staging copy) or just leave it (in place).

### R12. Verify, then verify properly

Mechanical checks (these prove the **bytes** came back):

- **Files:** `file_count` in the manifest equals the `wp-content` files + the root files + the redacted `wp-config.php`;
  and every unpacked file is byte-identical in the target:
  `(cd stage && find wp-content -type f -print0 | xargs -0 sha256sum) | (cd "$TARGET" && sha256sum -c --quiet -)` (no output, exit 0).
- **Database:** the manifest's `rows` (487 here, across 12 tables) equals the total row count of the restored tables (`SELECT COUNT(*)` per table, not
  `table_rows`).
- **HTTP:** home page, `/wp-json/`, `/wp-login.php` answer `200`, a pretty-permalink post URL answers `200` with its title,
  an uploaded image is served byte-identical.

**An HTTP `200` is not a functional check.** Do not write "functional check passed" in the ticket or tell the customer
anything of the kind unless the list below has really been done by a person:

- sign in to `wp-admin` with a real account and open Posts, Media, Plugins, Settings;
- the plugins and theme are present and active as before (Plugins page, no "missing" notices);
- submit a form on the site (contact form) and see the message arrive (mail reaches a test inbox);
- the front page, a post, a page and the menu look like the customer's site; search works;
- for WooCommerce: product -> cart -> checkout -> payment (test mode or an agreed test order) -> order -> e-mail;
- scheduled posts / cron / Action Scheduler: look at pending actions before the site is public (see "Risks" below);
- certificate, redirects (`http`->`https`, `www`), `robots.txt`, sitemap;
- third-party licences: record, do not renew (`valid` / `expired` / `unknown` / `not_available`; never infer `expired`).

### R13. Re-pair the Connector, then the health check

The dump removed the pairing. Issue a new one-time pairing code from the console (`websites.manage`), enter it in the
Connector settings of the restored site, wait for the heartbeat, then run the operator site check (inventory +
`SITE_HEALTH`) and read **Unified Site Health**: connector healthy, backups healthy (a new verified backup of the
restored site is the next step), WordPress dimension as it was before. In the rehearsal the overall state stayed
`attention` (WordPress dimension, the same as before the incident) after the restore: **a health check is not a
functional verification**, and `unknown` is never `healthy`. Take a fresh verified FULL backup of the restored site
before the customer works on it.

### After

Keep the safety backup. Write the ticket: backup UUID restored, safety backup UUID, who, when, what was checked and what
was **not**. Delete the working directory. Tell the customer what is in the next section.

## What the customer is told

**Nothing about the internal download.** There is no customer route, text, mail or audit row for it, and the customer
download machinery (`BACKUP_CUSTOMER_DOWNLOADS_ENABLED`) stays off. The standing customer answer to "restore my site"
stays as in [SUPPORT_PROCESS.md](SUPPORT_PROCESS.md) (restore is not available as a customer feature at launch; existing
backups are kept; no time promised). When staff do help, the customer hears only the outcome, in concrete words:
"We restored your site from the backup of *date*. Anything added after that is not included. Please check *the pages they
care about* and tell us what you see." Do not say the site is malware-free, secure or fully recovered, do not promise
that this help will always be available, and do not say a functional check passed unless it did (CLAUDE.md sections 8
and 32). Never ask the customer for their WordPress, hosting or database password.

## Findings of the rehearsal: awkward, surprising, unsafe

| # | Finding | What staff do |
|---|---|---|
| 1 | The console's "back up now" is refused `TOO_SOON` for 60 minutes after another manual backup, which blocks a console safety backup right after a restore attempt. | Use `backup:admin run` (reason `recovery`, no cooldown) on the app server. |
| 2 | The download limit is 2 a minute per operator; the third object gets `429`. | Download files + database, wait a minute, then the manifest. |
| 3 | The archive is `wp-content/` + `root/`, owner `0/0`; core is not in it; `root/wp-config.php` is redacted. Unpacking straight into the web root, or as `root`, or copying `wp-config.php`, breaks the site. | Stage first, copy `wp-content` + the allowed root files only (R6, R7), then `chown -R <web user>:` (R10; as `root` the files stay root-owned). |
| 4 | The import **drops and recreates** every site table, and the dump holds **no Connector options**: a manual import (verified on the blank site and in place) leaves the Connector **unpaired**. | Safety backup first; re-pair afterwards (R13). |
| 5 | Copying files never deletes: files created after the backup stay (verified in place: exactly one leftover). | Remove them on purpose (R7). |
| 6 | Statements in the dump hold up to 500 rows each: the longest here was 250,095 bytes; hosts with a small `max_allowed_packet` fail on big rows. | Check it in R3; raise it for the import if the host allows. |
| 7 | Serialized values contain the site URL: a text replace of the dump or tables breaks them. | R9: serialization-aware tool, on a copy. |
| 8 | The objects are the customer's whole database including password hashes. | Encrypted workstation, own directory, delete afterwards, never forward. |
| 9 | WordPress writes lazily created rows on first requests (a block theme's global styles post and `theme_mods_*` option appeared after the first front-end request and first site check; a sign-in and dashboard visit created an auto-draft), so "database equals the backup" is only exact in a controlled fixture. | In a real restore compare with the manifest (`file_count`, `tables`, `rows`) and the checks in R12, not with a checksum. |
| 10 | Same-day scheduled work (WP-Cron events, Action Scheduler, queued mail) comes back with the database and may fire on the restored site (duplicate mails, re-run imports). Not measured here (the fixture suppresses mail and cron). | Restore to a copy with mail disabled first; look at pending actions before going public. |
| 11 | `.maintenance` older than 10 minutes is ignored by WordPress (core behaviour, not measured here). | Refresh it or work on a non-public copy. |

## Rehearsal: what ran, and its limits

Harness: [scripts/security/remediation-rehearsal/](../scripts/security/remediation-rehearsal/README.md)
(`REHEARSAL_PROFILE=operator-restore setup.sh`, then `run-operator-restore.sh`, or all of it with `all-operator-restore.sh`).
Logs: [evidence/operator-assisted-restore/](evidence/operator-assisted-restore/) (paths redacted to `$R`, `$REPO`,
`$HOME`; no passwords, TOTP secrets, tokens, pairing codes or real hostnames; the fixture uses `localhost` and
`*.example.invalid`). Result of the final run from scratch: **76 checks passed, 0 failed**.

| Step | What | Result |
|---|---|---|
| 1 | Demo WordPress 7.1.5 (MariaDB 11.4.9, PHP 8.5.13): 14 posts (1 draft), 5 pages, 20 attachments (18 PNGs with generated sizes, a PDF, a 24 MiB file), 6 users, categories/tags, menu, comments, Contact Form 7 form, serialized options and post meta containing the site URL, Hungarian text and emoji, a 200 KB post, pretty permalinks. Fingerprint: **897 files** (895 in `wp-content` + 2 root files; `wp-config.php` not hashed), 43,786,780 bytes, sorted file SHA-256 list hash, and a row-level SHA-256 over posts, postmeta, comments, terms, users, usermeta, options (transients, `wp_caregrid_*` options, `session_tokens` left out like the dump leaves them out): 12 tables, 487 rows. | stable on repeat |
| 2 | Verified FULL backup through the real console (support operator: password + TOTP; site check first). | `verified`; files archive 40,567,272 B, database dump 18,431 B; request to verified **67 s** (5 s to start, 54 s to produce and upload, 8 s to verify). Site and database unchanged by the backup. |
| 3 | Damage: 3 uploads deleted, plugin `akismet` removed, a plugin file tampered, a file added, 1 post + 1 page deleted, 1 post defaced, 1 user deleted, 3 options changed, 1 deleted. 848 files left (was 897). Console safety backup refused `TOO_SOON`; `backup:admin run` safety backup of the damaged state. | safety backup verified, request to verified **50 s** |
| 4 | `BACKUP_OPERATOR_DOWNLOADS_ENABLED=true` in the fixture `.env` only; Owner grants `backups.download` through the real Owner Admin route: refused without the confirmation box, granted with it. Downloads through the real route. | Refused before the grant (403) and with the switch off; `files` 3.3 s, `database` 0.3 s; size, SHA-256 of the saved file and the header all equal the verified values; third download in a minute `429`. Audit: 2 refused, 3 granted, 3 completed (byte counts = sizes), the permission change; **no credential, URL, path or checksum in them**; nothing in the customer-visible website events; no `RESTORE` job ever existed; `BACKUP_RESTORE_ENABLED` and remediation off at start and end. |
| 5 | Manual restore onto a blank WordPress (own docroot, own database, same URL; R1-R12). | File list hash and file count **equal** step 1; database content checksum **equal** step 1; home, REST, login page 200; post page with title, REST lists the 14 published posts, deleted content back, edited post back, plugin back, an image served byte-identical; restored account signs in, dashboard 200. Not connected until re-paired (R13); after re-pairing the site check reached the site and the database equals the original except the `cron` option. The runbook's umask, manifest identity (website/backup UUID and the manifest's own SHA-256), link-entry, leftover-table and 0644/0755 checks are asserted. |
| 5b | The same objects onto the damaged original (in place, R15). | Files and database back to the backed-up state; one leftover file (added after the backup) until removed by hand; Connector unpaired. |

Timing of the manual steps on this fixture (loopback, local disk, one machine): R1 2.6 s, R3 3.9 s, R5 5.7 s, R6 1.8 s,
R7 0.9 s, R8 1.9 s (import itself 1.8 s), R9 1.6 s, R11 2.1 s (incl. a 2 s listener start), checks R12 12.1 s;
**about 33 s for R1 to R12 including the checks, about 2 s for files + database in place**. These are numbers of a **small
local fixture**: 40 MB of files, an 18 KB dump, no network, no remote storage. They say nothing about a real customer
site (multi-GB uploads, a database of hundreds of MB, S3/SSE-C storage, hosting over SFTP, the operator's own
connection), which will take minutes to hours and was not measured.

**Not rehearsed:** a real host, staging copy or customer site; S3, SFTP or SSE-C storage and large objects (the same
streaming code, but see the proxy and `max_execution_time` notes in [BACKUP_ENGINE.md](BACKUP_ENGINE.md)); a changed
domain (only the serialization hazard is shown); a different table prefix; Apache/nginx rewrite rules (the fixture's
`php -S` router does not read `.htaccess`); WooCommerce or any checkout; mail and cron; a database import into MySQL
instead of MariaDB. The functional checks listed in R12 beyond HTTP/content were **not run**, so nothing here claims a
functional verification: the rehearsal checked HTTP status, content and bytes, one real sign-in and the operator site check.
