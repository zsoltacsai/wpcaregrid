# Linux remote update rehearsal harness

This is the Linux provisioning harness for the local rehearsal in
[REMOTE_UPDATES_PLAN.md §6.2](REMOTE_UPDATES_PLAN.md#62-helyi--izolált-e2e-pr-4-és-pr-5-után-a-megnyitás-előtt).
It keeps application data under ignored `storage/e2e/`, binds HTTP servers to
`127.0.0.1`, and uses the WordPress core and SQLite drop-in already vendored by
`wordpress/`.

## Requirements and commands

Use PHP 8.4.1 or later with `curl`, `pdo_sqlite`, and `zip`, plus Composer. Docker,
MySQL and S3 are not required. `setup.sh` installs the locked Composer dependencies
when needed, creates a disposable Laravel SQLite database, migrates it, copies
WordPress 7.1.5 and Connector 0.4.14 into the disposable site, and runs the normal
WordPress installer. It creates an isolated mail sink and blocks WordPress HTTP
requests to hosts outside the two local services.

```bash
bash scripts/e2e/linux/setup.sh
bash scripts/e2e/linux/start.sh
php scripts/e2e/linux/wp-cli.php status
bash scripts/e2e/linux/stop.sh
```

Laravel is `http://localhost:8317` (listener on `127.0.0.1`) and WordPress is
`http://localhost:8318` (listener on `127.0.0.1`). The Laravel database, local
backup objects, WordPress SQLite database, logs, PID files, Composer cache and
generated keys/configuration remain under ignored `storage/e2e/`. No application
credentials are generated. Stripe and billing provider credentials are blank;
WordPress mail is sunk locally. Do not copy real site data into this fixture.

`stop.sh` stops only the server PIDs recorded by this harness. To remove the
disposable state after stopping the services, inspect and then remove
`storage/e2e/` manually.

## Rehearsal status and boundary

This checkout's global `MarketingOnlyReleaseGate` deliberately keeps Connector API
routes closed unless the request is from an explicitly marked local test runtime.
The committed test router requires `APP_ENV=testing`,
`CAREGRID_DEPLOYMENT_ENV=testing`, and a loopback client. The requested rehearsal
environment uses `APP_ENV=e2e`; with that setting `/up` and the public WordPress
page are available, while the Connector API correctly returns 404. The harness
does not bypass that gate or change application code to make the API available.

Therefore this Linux batch provisions and smoke-checks the two services but does
not perform the requested real pairing, remote update jobs, backup upload, or the
§6.2 scenario matrix. The required update offer fixture plugins/themes and the
real pairing flow need a sanctioned E2E runtime policy that supports the exact
`APP_ENV=e2e` identity, or an explicit decision to use the existing
`APP_ENV=testing` test-router contract. Until then all matrix cases remain **NOT
RUN as end-to-end scenarios**. Focused Laravel feature tests are recorded
separately and do not count as E2E results.

See [the secret-free evidence record](evidence/remote-updates/linux-2026-12-13.txt)
for the exact checks and focused test result. No staging, production, Stripe,
WordPress.org update provider, customer site or external backup storage was used.
