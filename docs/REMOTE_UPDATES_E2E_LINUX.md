# Linux remote update rehearsal harness

This is the Linux provisioning harness for the local rehearsal in
[REMOTE_UPDATES_PLAN.md §6.2](REMOTE_UPDATES_PLAN.md#62-helyi--izolált-e2e-pr-4-és-pr-5-után-a-megnyitás-előtt).
It keeps application data under ignored `storage/e2e/`, binds HTTP servers and
the MariaDB port to `127.0.0.1`, and uses stock WordPress `wpdb` with MariaDB.
Laravel remains on SQLite; its local backup driver writes only under the same
ignored E2E directory.

## Requirements and commands

Use PHP 8.4.1+ with `curl`, `pdo_sqlite`, `mysqli`, and `zip`, Composer, and rootless
Podman. Docker and external MySQL/S3 services are not used. `setup.sh` installs
locked Composer dependencies when needed, starts a disposable `mariadb:11.4`
container on a random loopback-only port, creates a random database password,
creates and migrates a Laravel SQLite database, copies WordPress 7.1.5 and
Connector 0.4.14 into the disposable site, and runs the normal WordPress installer.
The MariaDB credentials and port stay in ignored `storage/e2e/mariadb.env` (mode
0600). WordPress uses no SQLite drop-in. The setup also creates an isolated mail
sink and blocks WordPress HTTP requests to hosts outside the two local services.

```bash
export PATH="/path/to/php-8.5.13/bin:$PATH" # or another supported PHP branch
bash scripts/e2e/linux/setup.sh
bash scripts/e2e/linux/start.sh
php scripts/e2e/linux/wp-cli.php status
scripts/e2e/linux/pair.sh
php scripts/e2e/php/connector-e2e-wordpress.php create-fixtures
php scripts/e2e/linux/update-fixtures.php prepare
php scripts/e2e/linux/seed-operator.php
php scripts/e2e/linux/set-update-offer.php plugin 1.0.1
php scripts/e2e/linux/report-inventory.php
php scripts/e2e/linux/request-update.php plugin e2e-active/e2e-active.php 1.0.1
php scripts/e2e/php/connector-e2e-wordpress.php poll
php artisan queue:work database --queue=default --stop-when-empty --tries=1
php artisan queue:work backups --queue=backups --stop-when-empty --tries=1
php scripts/e2e/php/connector-e2e-wordpress.php poll
php scripts/e2e/php/connector-e2e-wordpress.php poll
php scripts/e2e/linux/update-fixtures.php cleanup
php scripts/e2e/php/connector-e2e-wordpress.php cleanup-fixtures
bash scripts/e2e/linux/stop.sh
```

Laravel is `http://localhost:8317` (listener on `127.0.0.1`) and WordPress is
`http://localhost:8318` (listener on `127.0.0.1`). The Laravel database, local
backup objects, MariaDB credential file, logs, PID files, Composer cache and
generated keys/configuration remain under ignored `storage/e2e/`. Pairing creates
synthetic local connector credentials only. Stripe and billing provider credentials
are blank; WordPress mail is sunk locally. Do not copy real site data into this fixture.

`stop.sh` stops only the server PIDs recorded by this harness and removes the
MariaDB container named in its private E2E state file. To remove the remaining
disposable state after stopping the services, inspect and then remove
`storage/e2e/` manually.

## Driving operator updates

For update rehearsal use PHP 8.5.x: the compatibility policy currently marks PHP 8.6
untested and correctly refuses update/backup mutations there. `seed-operator.php`
creates a synthetic, verified operator login with only `updates.run`, `updates.view`,
`backups.view`, and `websites.view`; staff TOTP is enrolled through `StaffMfa::enrol`.
The random password and TOTP secret are saved mode 0600 under ignored `storage/e2e/`.
`request-update.php` then performs the actual operator password login, staff TOTP step,
CSRF form request, and `POST /operator/websites/{website}/updates` over loopback HTTP.

The e2e environment uses `QUEUE_CONNECTION=database`. Run one short-lived default
worker and one backups worker with `--stop-when-empty`; the Connector poll executes
the backup and later update job. FULL backups upload through the Connector API into
the ignored local staging directory, then `TransferBackup` stores and verifies them
under the local backup root before Laravel releases the update. To change the plugin
or theme offer after the operator request, use `set-update-offer.php`; its ZIPs are
served only by the disposable WordPress listener. `license-fixture.php` exercises
expired and unknown license detector states. `prepare-interruption-fixture.php`
adds a marker-tagged delay hook for the process-interruption rehearsal. All helpers
refuse to overwrite or remove unmarked fixtures.

For core case 3, run `php scripts/e2e/linux/set-core-offer.php`, refresh inventory,
then submit `php scripts/e2e/linux/request-update.php core X.Y.Z` using the target
version printed by the helper. For case 8, run `prepare-interruption-fixture.php
prepare` before requesting the local plugin update, and `cleanup` after the lease
recovery result is recorded. `license-fixture.php expired|unknown` switches the
local detector fixture for case 9.

Focused PHPUnit commands must run without sourcing `storage/e2e/laravel.env`; the
normal `phpunit.xml` pins an in-memory SQLite testing database.

## Rehearsal status and boundary

The Linux harness uses its source-controlled router (`laravel-router.php`) as the
only way to mark the local PHP server `WPCG_TEST_RUNTIME`. It checks the CLI server,
`APP_ENV=e2e`, `CAREGRID_DEPLOYMENT_ENV=testing`, explicit testing enforcement mode,
and a loopback client before setting the marker. The gate accepts `e2e` only with
that marker and those testing identities; environment variables alone leave the
gate enforced. WordPress allows plain HTTP only to localhost and its API URL points
to the local Laravel listener. Pairing is performed by the Connector's production
pairing and heartbeat code across HTTP. A generated one-time code and state remain
in ignored `storage/e2e/` and are never printed.

The real pair, MFA-protected operator login, CSRF-protected update route, Connector
polling, pre-update FULL backup, upload, storage verification, and plugin/theme/core
updaters have all run against the disposable fixture. Case 3's local synthetic
core package is built by `set-core-offer.php` from the installed core and offered
only through the fixture site's `update_core` transient. Case 8 was interrupted
during the upgrader and verified as `JOB_INTERRUPTED` after the 900-second lock
lease expired, with no replay. The inventory reports
`database.engine=mariadb`. See the pass-3 record for per-case results and the PHP
fatal response fix found during case 7. The blocked-loopback subcase in case 11
passed end to end; page-pass and HTTP-500 remain NOT RUN because the same-host public-address guard
correctly rejects the loopback-only fixture.

The loopback test also reproduced a product bug before the fix: WordPress core
skipped its private-address rejection when a request host exactly matched
`WP_HOME`, allowing localhost pages to be reported as a successful functional
check. The Connector now resolves the configured home host and rejects private
or otherwise non-public answers before making the request. The regression test
and before/after record are in
[functional-check-loopback-2026-12-13.txt](evidence/remote-updates/functional-check-loopback-2026-12-13.txt).

See [the original provisioning record](evidence/remote-updates/linux-2026-12-13.txt)
and [the pass-3 update record](evidence/remote-updates/linux-2026-12-13-pass3.txt)
for the full update path and current case matrix. No staging, production, Stripe,
WordPress.org update provider, customer site or external backup storage was used.
