# Linux remote update rehearsal harness

This is the Linux provisioning harness for the local rehearsal in
[REMOTE_UPDATES_PLAN.md §6.2](REMOTE_UPDATES_PLAN.md#62-helyi--izolált-e2e-pr-4-és-pr-5-után-a-megnyitás-előtt).
It keeps application data under ignored `storage/e2e/`, binds HTTP servers to
`127.0.0.1`, and uses the WordPress core and SQLite drop-in already vendored by
`wordpress/`.

## Requirements and commands

Use a Connector-tested PHP branch (8.5 is used in this record) with `curl`,
`pdo_sqlite`, and `zip`, plus Composer. Docker,
MySQL and S3 are not required. `setup.sh` installs the locked Composer dependencies
when needed, creates a disposable Laravel SQLite database, migrates it, copies
WordPress 7.1.5 and Connector 0.4.14 into the disposable site, and runs the normal
WordPress installer. It creates an isolated mail sink and blocks WordPress HTTP
requests to hosts outside the two local services.

```bash
export PATH="/path/to/php-8.5.13/bin:$PATH" # or another tested PHP branch
bash scripts/e2e/linux/setup.sh
bash scripts/e2e/linux/start.sh
php scripts/e2e/linux/wp-cli.php status
scripts/e2e/linux/pair.sh
php scripts/e2e/php/connector-e2e-wordpress.php create-fixtures
php scripts/e2e/linux/update-fixtures.php prepare
php scripts/e2e/linux/report-inventory.php
php scripts/e2e/linux/update-fixtures.php cleanup
php scripts/e2e/php/connector-e2e-wordpress.php cleanup-fixtures
bash scripts/e2e/linux/stop.sh
```

Laravel is `http://localhost:8317` (listener on `127.0.0.1`) and WordPress is
`http://localhost:8318` (listener on `127.0.0.1`). The Laravel database, local
backup objects, WordPress SQLite database, logs, PID files, Composer cache and
generated keys/configuration remain under ignored `storage/e2e/`. Pairing creates
synthetic local connector credentials only. Stripe and billing provider credentials
are blank; WordPress mail is sunk locally. Do not copy real site data into this fixture.

`stop.sh` stops only the server PIDs recorded by this harness. To remove the
disposable state after stopping the services, inspect and then remove
`storage/e2e/` manually.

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

The real pair and heartbeat succeed, and the marker-tagged synthetic plugin/theme
offers use ZIPs served from the disposable WordPress site. The plugin inventory is
reported through the real Connector API. The full update cases remain **NOT RUN**:
this SQLite-backed WordPress reports `database.engine=unknown`, so the server
blocks a database backup capability. A required verified FULL pre-update backup
cannot be honestly completed, so update cases 1–8 were not started. No backup
capability was forged and the policy was not weakened. Case 3 also requires
exercising WordPress core's upgrader; case 8 needs a live upgrade process. Case 9
was not run as an operator/UI scenario, and case 10 was covered only by focused
Laravel tests. For case 11, the blocked-loopback subcase passed end to end after a
product fix: the Connector returned `unknown` and Laravel stored `health_check`,
with no `functional_http`. The page-pass and HTTP-500 subcases were not run.
Focused Laravel and WordPress integration tests are recorded separately and do
not count as E2E.

The loopback test also reproduced a product bug before the fix: WordPress core
skipped its private-address rejection when a request host exactly matched
`WP_HOME`, allowing localhost pages to be reported as a successful functional
check. The Connector now resolves the configured home host and rejects private
or otherwise non-public answers before making the request. The regression test
and before/after record are in
[functional-check-loopback-2026-12-13.txt](evidence/remote-updates/functional-check-loopback-2026-12-13.txt).

See [the secret-free evidence record](evidence/remote-updates/linux-2026-12-13.txt)
for the exact checks and focused test result. No staging, production, Stripe,
WordPress.org update provider, customer site or external backup storage was used.
