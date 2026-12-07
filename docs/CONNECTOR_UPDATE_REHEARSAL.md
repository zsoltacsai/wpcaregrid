# Signed Connector update — local rehearsal report (2026-12-07)

Purpose: run the signed automatic Connector update end to end on an **isolated local
fixture** (never production, staging or the pilot site) so the Owner can decide whether to
set `CONNECTOR_UPDATE_ENABLED=true` / `CONNECTOR_UPDATE_ROLLOUT=all`
(step 7 in [CONNECTOR_UPDATES.md](CONNECTOR_UPDATES.md)). Everything below was actually run;
what was not run is listed under [Not covered](#not-covered).

**Outcome.** The rehearsal found a blocker: **with Connector 0.4.11 the background updater
could never start** (every cron update was deferred as `BUSY`). It is fixed in Connector
**0.4.12** (this PR). On 0.4.12 the full matrix passes: **88 assertions, 0 failures**
(log: [evidence/connector-update-rehearsal/matrix-2026-12-07.txt](evidence/connector-update-rehearsal/matrix-2026-12-07.txt)).
One smaller server-side defect (package response marked `public`) was also fixed.

## Findings

| # | Finding | Severity | Status |
|---|---|---|---|
| 1 | WordPress's background updater (`WP_Automatic_Updater`) switches maintenance mode on (`ABSPATH/.maintenance`) **before** it calls `upgrader_pre_download`. `ConnectorUpdater::download()` treated any `.maintenance` file as busy, so a cron update always ended in `BUSY`. The unit tests did not catch it because they call the hooks directly. | Blocker for automatic updates | Fixed in 0.4.12 (`own_core_marker()`), regression test `test_background_updater_own_maintenance_marker_does_not_block_the_download`; the test fails without the fix |
| 2 | The signed package download was served with `Cache-Control: no-store, public` although the controller asked for `private, no-store` (Laravel's `download()` forces `public`). | Low (`no-store` still applied) | Fixed (`->setPrivate()`), `ConnectorReleaseTest` asserts `no-store, private` and fails without the fix; the final matrix run shows `no-store, private` |

How finding 1 was seen. Before the fix, the plugin's own debug trace inside `download()`
showed `maint=false` in `automatic()` and `maint=true` in `download()` for the same cron run;
the result was `BUSY` with no lease held, no job and no backup run. After the fix the same
run goes STARTED → installed → `INSTALLED`.

The fix is deliberately narrow: only a marker written in cron, whose content is exactly
`<?php $upgrading = <10-digit time>; ?>` and younger than core's ten-minute window is
ignored. A stale marker, a marker outside cron, any other content and the far-future
restore gate written by `Backups\Maintenance` still defer the update (unit-tested); the
restore marker file (`maintenance.json`) and restore job state are checked separately and
still block.

### Consequences for the release plan

- Connector **0.4.12** is a new release (`release.json`, plugin header, `CLAUDE.md` and
  `CONNECTOR.md` updated). Sites on 0.4.11 contain the bug in their *installed* code, so they
  **cannot be updated by the background updater**; they need one manual installation of
  0.4.12 (the admin "Update now" path, which does not use the maintenance-before-download
  order, worked in the rehearsal, see B2). Only updates *from* 0.4.12 onwards can be
  automatic.
- Deploying a server whose `latest_version` is 0.4.12 makes 0.4.11 sites "outdated" under the
  existing compatibility policy (mutating jobs blocked until the manual install, as
  described in PROJECT_STATUS for 0.4.10→0.4.11). That policy was not re-run in this
  rehearsal; plan the pilot site's 0.4.12 install together with the deployment.
- The Owner key is not involved in this PR: nothing is signed with it and `update-keys.json`
  is unchanged. 0.4.12 must be built and signed offline with the real key (steps 4–6) before
  any enablement.

## Fixture

Everything lives in one directory (`REHEARSAL_DIR`, name must contain `rehearsal`), outside
the repository, and is built by [scripts/connector/update-rehearsal/setup.sh](../scripts/connector/update-rehearsal/setup.sh)
in about 25 seconds:

| Part | What it is |
|---|---|
| Keys | Two **throw-away** Ed25519 keys made with `scripts/connector/keygen.php` inside the directory. The Owner key is not used, not read and not present. Nothing is committed. |
| Laravel | A detached `git worktree` of the committed source with a **local-only** commit that sets the version to N+1 (0.4.13) and pins only the throw-away public key. SQLite file in the directory; `connector:package` and `connector:sign` (with the throw-away key) build and sign the 0.4.13 ZIP. The branch is deleted by `teardown.sh`. |
| Laravel runtime | `php -S` behind the repository's own isolated test router (`tests/e2e/fixtures/marketing-test-router.php`, loopback only, `APP_ENV=CAREGRID_DEPLOYMENT_ENV=testing`), which is the only sanctioned way past the marketing release gate; `CONNECTOR_UPDATE_*` are read from the fixture `.env`. |
| TLS | The plugin only accepts an `https://` download URL from the API origin. A throw-away self-signed certificate is terminated by `socat` on `localhost:8443`; WordPress trusts it through a fixture-only mu-plugin (`sslcertificates`, plus the safe-HTTP loopback/port filters). |
| WordPress | WordPress 7.1.5 core from `wordpress/vendor`, SQLite drop-in, the **committed** Connector 0.4.12 with `update-keys.json` replaced by the throw-away public key (nothing else differs), `FS_METHOD=direct`. It is also served over TLS on `localhost:8444` so core's post-update loopback check has a real site. |
| Pairing | The real plugin pairing service over real HTTPS against Laravel (pairing code issued by the real `PairingCodes`); the credential is stored by the plugin as in production. |
| Tamper proxy | `proxy.php` sits between `socat` and Laravel and, only when told to, alters the response (flipped/truncated/extended ZIP bytes, re-signed metadata, stripped signature, wrong size, other host, `http://`). Server metadata is otherwise honest, so these rehearse the plugin's own checks. |

Notes on the harness: the listeners bind to `127.0.0.1` only; `setup.sh` unsets exported `DB_*`/`APP_*`
variables so a developer's own database settings can never redirect the fixture; WordPress core is hosted under
`$REPO/wordpress/vendor`, and `WP_Automatic_Updater::is_vcs_checkout()` disables background updates when
`$REPO/.git` is a real directory (a normal clone) — the rehearsal was run from a git worktree (`.git` is a file),
and in a normal clone scenarios B and C will report `connector_update: null` unless that check is neutralised.

Versions used: PHP 8.6.0 (CLI, sodium 1.0.22, zip), WordPress 7.1.5, SQLite (wp-sqlite-db),
OpenSSL 3.6.5, socat 1.8.1.3. Production runs a different PHP/MySQL stack; see
[Not covered](#not-covered).

### Commands

```bash
composer install && composer install --working-dir=wordpress   # once
export REHEARSAL_DIR=/some/place/connector-update-rehearsal     # must contain "rehearsal"
bash scripts/connector/update-rehearsal/setup.sh                # build + pair, kill switch OFF
bash scripts/connector/update-rehearsal/run-matrix.sh | tee matrix.log   # ~9 minutes
bash scripts/connector/update-rehearsal/teardown.sh             # stop listeners; delete the directory yourself
```

Single steps while exploring (`$REHEARSAL_DIR/s.sh` is the Laravel side, `w.sh` the WordPress side):

```bash
$REHEARSAL_DIR/w.sh check          # does WordPress's own update check list the connector?
$REHEARSAL_DIR/w.sh cron-update    # WP_Automatic_Updater exactly as wp-cron runs it (DOING_CRON)
$REHEARSAL_DIR/w.sh upgrade        # Plugin_Upgrader::upgrade(), the admin "Update now" path
$REHEARSAL_DIR/w.sh status         # next plugin load: version, connector_update result, lease, leftovers
$REHEARSAL_DIR/w.sh heartbeat; $REHEARSAL_DIR/s.sh inspect   # what the server recorded
```

The kill switch is `CONNECTOR_UPDATE_ENABLED` in `$REHEARSAL_DIR/server/.env` (the matrix
toggles it per scenario; each request re-reads `.env`, there is no config cache).

## Results

Run on the fresh fixture built from this PR's head (installed 0.4.12, offered 0.4.13):
**88 passed, 0 failed.** Section names refer to the log.

| Section | What was exercised | Result |
|---|---|---|
| A1 | Kill switch OFF: no offer, `auto_update_plugin` false, a capability URL issued while ON returns 403 after switching OFF. Values `off`, `no`, `disabled`, empty and `maybe` all keep it off. | pass |
| A2 | Rollout `disabled`, `percentage:10`, empty refuse; installed version below `CONNECTOR_UPDATE_MIN_VERSION` refuses; at/above offers. | pass |
| A3 | Offer carries version, SHA-256, signature, exact size, `autoupdate: true`; the download over the signed route returns 200, bytes equal the signed SHA-256 and size; altered signature, unsigned URL and a rewritten `version` give 403; a bad bearer on the metadata endpoint is refused; response is `Cache-Control: no-store, private`. | pass |
| B | **Background update through WP_Automatic_Updater (cron):** `STARTED` recorded with the target version, new files installed, plugin still active, core's maintenance marker removed, no core rollback, next plugin load confirms `INSTALLED` (running version 0.4.13), lease released, no download directory left; the next heartbeat shows version 0.4.13 and `INSTALLED` on the server; no further offer once current; kill switch OFF again offers nothing. | pass |
| B2 | Manual admin path (`Plugin_Upgrader::upgrade`): installs; core deactivates the plugin around a non-cron upgrade (core behaviour, reactivated by the admin flow, simulated with `activate`); next load confirms `INSTALLED`. | pass |
| C1–C3 | Honest metadata but ZIP bytes flipped / truncated / extended by the proxy: `INTEGRITY_FAILED`, still on 0.4.12, plugin active, no maintenance marker, lease released, no leftover download directory, server records the failure. | pass |
| C4–C8 | Signature from another key, signature removed, wrong declared size, download URL on another host, `http://` download URL: not offered by the plugin, a cron update installs nothing. | pass |
| C9 | Server side: `.signature` made with a key that is not pinned, `.signature` missing, ZIP altered after signing: no offer; restoring the file offers again. | pass |
| D1 | Site-side deferral: foreign poll lease (left untouched), job in progress, fresh backup-run record → `BUSY`, nothing installed; a backup-run record older than the 900-second lease TTL no longer defers (0.4.11 behaviour) and the update installs. | pass |
| D2 | Server-side deferral: a delivered job, or a backup in `queued`/`running`/`uploading`/`verifying`, withholds the offer; a finished (`verified`) backup does not. | pass |
| E | Non-direct filesystem (`FS_METHOD=ftpext`): `FILESYSTEM_NOT_DIRECT`, no automatic decision, cron update and manual updater both install nothing. No credentials are requested anywhere in this path. | pass |
| F | Opt-out preference off: `OPTED_OUT`, no automatic decision, nothing installed, server records `enabled=false`; switching it on again restores the decision. | pass |
| G | Kill switch switched OFF after the update list was cached: a manual upgrade on the cached offer is refused at download time (`UNAVAILABLE`), the background updater installs nothing, no lease/marker left. | pass |
| I | Core's post-update site check fails (the site's web server stopped): core restores 0.4.12 from its own backup, the next load reports `FAILED`, the plugin stays active, lease released, the server shows `FAILED`, the offer remains and a retry succeeds. | pass |
| H | An explicit `auto_update_plugin = false` from another plugin is respected. | pass |

Earlier, before the fix, on the unfixed 0.4.11 source: the cron path ended in `BUSY` (finding 1)
and the manual admin path installed and confirmed `INSTALLED`
([baseline log](evidence/connector-update-rehearsal/baseline-0.4.11-manual-path.txt)); that
run used an older version of the fixture and is kept as evidence of the pre-fix behaviour only.

Repository tests run for this PR: Laravel `tests/Feature/Connector` 145 passed (997
assertions); WordPress suite (SQLite, PHP 8.6) 283 tests, 2311 assertions, 40 MySQL-only
skips and **1 failure that is environmental**: `CompatibilityMatrixTest` requires the CI-set
`WP_CAREGRID_EXPECTED_*` variables. `ConnectorUpdaterTest` 21 passed after the fix
(including the new regression test). CI is authoritative for the PHP/WordPress/database matrix.

## Not covered

Not run in this rehearsal, so not claimed:

- The production TLS chain, nginx and its access-log configuration (the query string of
  `/api/v1/connector/release/` must stay out of access logs, see CONNECTOR_UPDATES.md), and
  the plain-HTTP refusal of the download route on a real origin (the fixture's router forces
  `HTTPS`; that refusal is covered only by the Laravel feature tests).
- PHP 8.4/8.5, MySQL/MariaDB, real hosting file permissions/ownership, multisite, Windows,
  and a WordPress that can reach wordpress.org (the fixture's WordPress.org update checks
  fail by design and are irrelevant to the Connector's own channel).
- A real FTP/SSH filesystem: the refusal was simulated with the `FS_METHOD` constant, which
  is the value `get_filesystem_method()` reports; no FTP server was involved.
- An installation that outlives the 900-second lease, or a real backup/job running during
  the install (deferral was exercised by the lease, job and backup-run records, not by a
  genuinely long-running job).
- A malicious package that passes signature checks but crashes at runtime (core's rollback
  was exercised only through a failed post-update loopback, scenario I).
- The customer and Operator pages that show the last update report (EN/HU); the server-side
  records they read were checked.
- Anything on the production server, the pilot site or with the Owner key.

## Decision notes for the Owner

- Do not enable the kill switch on the strength of 0.4.11: its installed code cannot be
  auto-updated. Sequence: merge → build and sign **0.4.12** offline with the real key →
  install 0.4.12 manually on the pilot site → only then set `CONNECTOR_UPDATE_ENABLED=true`
  and `CONNECTOR_UPDATE_ROLLOUT=all` (optionally `CONNECTOR_UPDATE_MIN_VERSION=0.4.12`). The
  first automatic update can then only happen with the *next* release (0.4.13 or later).
- The rehearsal proves the mechanics on a synthetic site. Run the first real automatic
  update on the pilot site at a time when no backup or job is expected, and keep the prior
  signed artifact for operator recovery (step 8).
- Stop switch: setting `CONNECTOR_UPDATE_ENABLED=false` stopped new offers and invalidated
  already issued download URLs in the rehearsal (A1, G).
