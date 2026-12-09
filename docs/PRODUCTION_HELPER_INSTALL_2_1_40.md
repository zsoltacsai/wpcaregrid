# Production helper 2.1.40 — operator-console-aware acceptance

Successor of 2.1.39. **Installed and enabled on production on 2026-12-07** (see "Host record" below); 2.1.39 stays
installed. 2.1.40 was installed disabled first, and enabled after its own Owner GO. Companion provisioning 1.0.7 binds this helper. Everything not listed below is the
2.1.39 code with only the version strings changed. That includes the owner and pilot acceptance, the canonical env grammar,
the exact 2.1.38 predecessor and the receipt handling. 2.1.40 adds one exact, host-measured 2.1.39 predecessor (see
"Predecessor identity" below).

## Host record (2026-12-07)

- **Installed disabled-first** with the nine-file transfer chain taken from the merge commit `c0bb306c` (PR #542), copied
  to the private transfer directory. The transfer files must be mode `0600` and owned by the transfer user; otherwise
  the installer refuses them with `source_file_metadata_invalid`. The root-owned installer copy was verified against
  `root_installer_sha256` in the manifest.
- The enabled 2.1.39 **Phase B policy** was temporarily disabled for the installer and then **restored byte-exact**.
- `production-v2.1.40.json` was built from the measured 2.1.39 policy with **only the source pins changed**:
  `backend`, `entrypoint`, `environment_contract`, `helper_artifact` and `transaction_module`. The disabled copy is kept
  for rollback. 2.1.39 stays installed; its policy is no longer the enabled one.
- `preflight` needs the production **jobs fence closed**: `wpcaregrid-production-jobs close`, then
  `production_deploy_controller_2_1_40.py preflight`, then `wpcaregrid-production-jobs open`.
- `preflight` returned **`PASS`** with the operator console closed (table identical to 2.1.39, `/operator` 404) and
  again after the console was opened (`/operator` 302 to `https://wpcaregrid.com/operator/login` expected and seen).
- nginx: the `/operator` allowlist is a regex `location` in the production vhost, not a `geo` map (the AppArmor profile
  `wpcaregrid-nginx` refuses a new `conf.d` file). It admits the Owner's tailnet devices, the host's own public address
  (the probe source measured below) and loopback. See [PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md).

**Limit of this proof (review P3).** For a release that already has a valid 2.1.39 receipt, the `preflight` PASS takes
the receipt shortcut and does **not** exercise the `/operator` row. The two PASS results above therefore do not by
themselves prove the console state; the curl matrix in the operator console document (`/operator` 302 from the host,
404 from a public address) is the real proof. The next `release` through 2.1.40 runs the full table.

Not done: a release (`package`, `release`) through 2.1.40 has not run yet.

## Why

Helper 2.1.39 has a fixed acceptance table. In it, anonymous `GET https://wpcaregrid.com/operator` must return 404. Once the
operator console is opened (plan step P1), the application answers that request with a guest redirect to `/operator/login`. The
next `preflight` or `release` through 2.1.39 would then HOLD. Note that 2.1.39 never probes `/operator/login`, so the table
row for the login page does not exist.

## Change (backend only)

`_acceptance_table` and `_bounded_acceptance` change the expected result for `/operator` only when the protected shared `.env`
(root-owned, 0640, the same canonical grammar as 2.1.37–2.1.39) pins **all three** of these, each exactly once:

| Pin | Required canonical form |
|---|---|
| Owner profile | `MARKETING_RELEASE_PROFILE=production_owner` (unchanged rule) |
| Console flag | `PRODUCTION_OPERATOR_CONSOLE_ENABLED=true`: lowercase, unquoted, no other value |
| Dashboard surface | `PRODUCTION_OPERATOR_SURFACES=<list>`: unquoted, lowercase names joined by single commas, no blanks or empty items, no repeated name, and the list contains `websites_read` |

When all three hold, anonymous `/operator` must answer **302 with exactly one `Location: https://wpcaregrid.com/operator/login`**.
The location must be absolute and on the pinned host. All of these fail acceptance:

- a 200, a 404, 301, 303, 401 or 403
- a relative `Location`, a foreign host, `http:`, a query string, the owner or customer login, or two `Location` headers

**Why the surface pin is required.** The plan's operator registry puts `/operator` (the dashboard) in the `websites_read`
surface, not in the always-open sign-in set. With the console flag on and no `websites_read`, the gate keeps `/operator` at 404.
The helper therefore expects 404 in that case too.

**Results that keep `/operator` at the strict 404:**

- a duplicated, absent, mixed-case (`True`), quoted (`"true"`) or alternative (`1`, `on`, `yes`, `(true)`) flag value
- a non-canonical surface list
- a missing owner profile
- a test profile
- an unreadable file

A line that the canonical grammar cannot read (`export`, indentation, unbalanced quotes, a space in an unquoted value, control
bytes) makes the whole file ambiguous, exactly as in 2.1.39. The whole strict marketing-only table then applies.

The pilot is independent. The application does not tie the console to `PRODUCTION_PILOT_ENABLED`, so the helper does not
either. The pilot's `/login` 200 and `/account` 302 overrides are unchanged and combine with the operator override.

**Unchanged:**

- The table rows: same URLs, same order, same count. Receipts and recovery comparisons index the same rows.
- Every other denied route still expects 404.
- `/owner` keeps its 302 check.
- `/operator/login`, `/operator/*`, `/owner/*` and every other path are not probed and gain nothing.
- Bootstrap acceptance (first installation) is unchanged.

When none of the operator pins is fully met, the default table is identical to 2.1.39's. A test compares both modules over a
corpus of env files.

### Contract with the application (PR 2, `App\Release\ProductionOperatorConsole`)

The helper owns these names as module constants: `OPERATOR_CONSOLE_ENV_KEY`, `OPERATOR_SURFACES_ENV_KEY` and
`OPERATOR_DASHBOARD_SURFACE`. PR 2 must use the same names:

- env var `PRODUCTION_OPERATOR_CONSOLE_ENABLED`
- env var `PRODUCTION_OPERATOR_SURFACES`
- surface name `websites_read`, which opens `~^/operator$~D` for GET/HEAD

While the class is absent, the helper's contract test is skipped. After PR 2 merges, that test checks these strings in
`config/marketing_release.php` and the class.

The helper cannot see the application-only preconditions:

- `PRODUCTION_OPERATOR_EMAILS` non-empty
- `featureProblems() === []` (remediation, operator full admin and restore must all be off)

If the env pins the console open but the application keeps it closed for one of these reasons, `/operator` answers 404. The
acceptance then **HOLDs**. That is intentional: it surfaces the misconfiguration and never widens anything.

## nginx allowlist and the probe source

**Measured on the host (read-only): hairpin.** The host resolves `wpcaregrid.com` to its own public address, so
nginx sees **the host's own public address** as the source of the acceptance probe. The address itself is not recorded in
the repository; it is the host's own public address, measured on the host.

The acceptance probe is Python `urllib` to `https://wpcaregrid.com/operator`. It runs on the production host as root under
`env -i`, so no proxy variables are set. It uses the system resolver and sends no forwarded headers. The source address that
nginx sees therefore depends on how the host resolves `wpcaregrid.com`:

| How the host resolves `wpcaregrid.com` | Source address nginx sees |
|---|---|
| `/etc/hosts` entry to loopback | loopback |
| **Public A/AAAA record (hairpin) — measured case** | **the host's own public address** |
| Cloudflare proxy | a Cloudflare edge address, or, with `real_ip`, the host's egress address |

**Requirement: the allowlist that guards `/operator` must include the host's own public address, measured on the host**,
next to the Owner's tailnet addresses. Both are supplied privately at deploy time and never committed. The extra entry admits
only requests that originate on the production host itself; every other public source still gets 404.

What happens with the allowlist that returns 404 on `/operator` for every other source:

1. **The probe source is allowlisted (required).** The probe reaches the application gate, so 2.1.40 verifies the real
   console state: 302 when pinned open, 404 otherwise.
2. **The probe source is not allowlisted.** nginx answers 404 whatever the application does. 2.1.40 would HOLD once the console
   is pinned open, while 2.1.39 would keep passing without verifying the application gate.

   Do not use 2.1.40 in this topology. Either allowlist the probe source or stay on 2.1.39 and accept that its acceptance can
   no longer observe the operator gate.

**Re-check on the host, read-only, after the allowlist is in place and before the console flag is set.** Use the same
resolution path as the helper:

```bash
getent ahosts wpcaregrid.com     # the resolver result urllib also uses (getaddrinfo)
env -i /usr/bin/curl -sS --noproxy '*' -o /dev/null -w '%{http_code} %{redirect_url}\n' https://wpcaregrid.com/operator
```

Then match the access-log line for that request to read `$remote_addr`. It must be the host's own public address, and the
request must reach the application (404 from the application while the console is closed, the 302 above once it is open). If
the resolution changes (an `/etc/hosts` entry, a proxy), measure again before relying on 2.1.40.

## Predecessor identity: a required step before installation

Every successor helper must accept the release that is active when it is installed. That release's embedded manifest names
the helper that built it. 2.1.38 → 2.1.39 added one exact identity per predecessor release:

- application SHA
- release artifact SHA-256
- the building helper's artifact SHA-256
- the sealed PASS receipt's raw SHA-256

There is no general fallback.

**Measured on the host (read-only) and pinned as `_PRED_2139_*`** in `_release_helper_identity` and
`_receipt_helper_identity`, mirroring `_PRED_2138_*`:

| Field | Value |
|---|---|
| application SHA | `8b63f36aa404113b756633a081d87cb2c91c44d1` |
| release `artifact_sha256` | `17d6436d85ce13e6f431f45afe32a62e88f1fbb76a05faba36bb3a9eef2dade4` |
| building helper | 2.1.39, contract `wpcaregrid-deployment-profile-v2.2`, `helper_sha256` `5174ab784242ed527b4584bf48860437413693c78e6d517dc4e0ab479b0a627a` |
| sealed PASS receipt (raw SHA-256) | `be8bb38bc9d4deb6786d77ca061e0e5f6ca7b9dc30328cdc42ea88cafdf517d6` |

The building helper digest equals `helper_artifact_sha256` in `production-deployment-helper-2.1.39.json`, which the pin
procedure below reproduces from source.

**Only this release.** Any other 2.1.39-built release (another application SHA, artifact, helper digest or receipt) is
refused by `preflight` (`release_manifest_identity_invalid` / `release_receipt_identity_invalid`). That is fail-closed, and
production is not changed. If production deploys another release through 2.1.39 before 2.1.40 is installed, measure that
release the same way, replace the `_PRED_2139_*` values (one release only), re-pin and review again.

`production-helper-2-1-40-predecessor-test.py` accepts exactly this identity and refuses a changed application SHA,
artifact SHA, helper SHA or receipt digest, and a different 2.1.39-built release.

The version stays 2.1.40 because it has never been installed.

## Install procedure (disabled first; separate Owner GO)

This follows the 2.1.37/2.1.38 host procedure, recorded in `PRODUCTION_HELPER_INSTALL_2_1_38.md`.

1. Preconditions:
   - The predecessor step above is merged and reviewed, and the active release is still the pinned
     `8b63f36aa404113b756633a081d87cb2c91c44d1`.
   - The `/operator` nginx allowlist includes the host's own public address (see the nginx section).
   - CI is green on the exact head.
   - Signed offline release evidence exists.
2. Copy the nine-file transfer chain from the manifest to `/home/deploy/.private/wpcg-production-helper-2.1.40`.
3. Verify the root-owned installer copy against `root_installer_sha256` in
   `deploy/release-manifests/production-deployment-helper-2.1.40.json`.
4. Temporarily disable the enabled 2.1.39 Phase B policy for the installer. Run `install_production_helper_2_1_40.py`, then
   restore the 2.1.39 policy byte-for-byte.
5. Result: `/usr/local/libexec/wpcaregrid-deploy/production/2.1.40/` and `production-v2.1.40.json` exist with
   `enabled=false`. 2.1.39 stays installed and **enabled**. All earlier helpers stay untouched.
6. Optional companion 1.0.7: install `deploy/production-owner-provisioning/1.0.7/`. Its `loader.py` is pinned by
   `ENTRY_SHA256` in `provision.py`.
7. Enabling 2.1.40 is a further Owner GO:
   - Build `production-v2.1.40.json` from the measured 2.1.39 policy, changing only the source pins.
   - Keep the disabled copy for rollback.
   - Run `production_deploy_controller_2_1_40.py preflight` and expect `PASS`.
   - With the console still closed, the table equals 2.1.39's.
8. The console flag (P1) is set only after 2.1.40 `preflight` passes and the nginx probe-source measurement above is done.

**Rollback:** leave or restore the 2.1.40 policy at `enabled=false` and keep using 2.1.39. If the console is already open,
first set `PRODUCTION_OPERATOR_CONSOLE_ENABLED=false`, rebuild the config cache and verify that `/operator` returns 404.
Then 2.1.39 passes again.

## Pins (source)

| Item | SHA-256 |
|---|---|
| backend | `cef98a665aacb7fc055e079f4f5bd95841afa2598c0b6e3ac4c99be9263bebda` |
| helper artifact | `e9e518087f5a6a81e250fbc252bc9a0239c36bf85a07c2c284a53bfde0ef8d5b` |
| controller | `320afe2e7df2db22b8f4bd4dd42f4b29564ed304aa3c70bf2fc796a9080b6ef9` |
| root installer | `58924e486b63607de0f413f3461b871bac6d2d675d11d48633ad1fadc7fd0212` |
| companion loader 1.0.7 | `a56fbad6c7c24ae897f388fba32c5f12da6a1753b39b273f9e8a28a5d048bc8f` (unchanged) |

The full set is in the manifest. Entrypoint, transaction module, environment contract and review policy are unchanged.

How the pins are derived (the same procedure reproduces every 2.1.39 pin in `production-deployment-helper-2.1.39.json`,
including its helper artifact `5174ab78…`):

1. `backend_sha256` and the other source digests: SHA-256 of the file bytes.
2. `helper_artifact_sha256`: the entrypoint's `artifact_digest()`, i.e. SHA-256 of the compact sorted JSON of `schema`,
   `helper_version`, `compatibility_contract` and the seven source digests (including the admission module and pins).
3. The controller pins the helper artifact, so `controller_sha256` follows; the installer pins backend, artifact and
   controller, so `root_installer_sha256` follows last.
4. The companion loader verifies the installed sources against the policy at run time and pins no backend digest, so its
   bytes and provisioning 1.0.7 `ENTRY_SHA256` do not change.

## Tests

- `scripts/tests/production-helper-2-1-40-operator-acceptance-test.py` (new) covers:
  - the default closed table, identical to 2.1.39
  - the pinned-open exact redirect
  - pilot combination, unchanged rows, other routes unchanged and owner profile required
  - duplicated, malformed and mixed-case flag and surface values
  - unreadable or test profiles, a duplicated row, and the application contract (skipped until PR 2)
- The nine 2.1.39 suites rebased to 2.1.40, including the owner and pilot acceptance and the predecessor suite. The predecessor
  suite accepts exactly the measured 2.1.39 release and refuses a changed application SHA, artifact SHA, helper SHA or
  receipt digest, and any other 2.1.39-built release.
- `production-owner-provisioning-1-0-7-test.py`.
