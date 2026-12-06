# Production helper 2.1.40 — operator-console-aware acceptance

Source-only successor of 2.1.39. **Not installed.** Production keeps helper 2.1.39 enabled. 2.1.40 is installed disabled
first, and only after its own Owner GO. Companion provisioning 1.0.7 binds this helper. Everything not listed below is the
2.1.39 code with only the version strings changed. That includes the owner and pilot acceptance, the canonical env grammar,
the exact 2.1.38 predecessor and the receipt handling.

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

**Not verified. Measure it before P1.**

The acceptance probe is Python `urllib` to `https://wpcaregrid.com/operator`. It runs on the production host as root under
`env -i`, so no proxy variables are set. It uses the system resolver and sends no forwarded headers. The source address that
nginx sees therefore depends on how the host resolves `wpcaregrid.com`:

| How the host resolves `wpcaregrid.com` | Source address nginx sees |
|---|---|
| `/etc/hosts` entry to loopback | loopback |
| Public A/AAAA record (hairpin) | the host's own public address |
| Cloudflare proxy | a Cloudflare edge address, or, with `real_ip`, the host's egress address |

The repository has no record of which case applies.

With the planned `geo` allowlist that returns 404 on `/operator` for every other source:

1. **The probe source is allowlisted (recommended).** The probe reaches the application gate, so 2.1.40 verifies the real
   console state: 302 when pinned open, 404 otherwise. Add the host's measured probe source to the `geo` block.
2. **The probe source is not allowlisted.** nginx answers 404 whatever the application does. 2.1.40 would HOLD once the console
   is pinned open, while 2.1.39 would keep passing without verifying the application gate.

   Do not use 2.1.40 in this topology. Either allowlist the probe source or stay on 2.1.39 and accept that its acceptance can
   no longer observe the operator gate.

**Measure, read-only, on the host before the console flag is set.** Use the same resolution path as the helper:

```bash
getent ahosts wpcaregrid.com     # the resolver result urllib also uses (getaddrinfo)
env -i /usr/bin/curl -sS --noproxy '*' -o /dev/null -w '%{http_code} %{redirect_url}\n' https://wpcaregrid.com/operator
```

Then match the access-log line for that request to read `$remote_addr`.

## Predecessor identity: a required step before installation

Every successor helper must accept the release that is active when it is installed. That release's embedded manifest names
the helper that built it. 2.1.38 → 2.1.39 added one exact identity per predecessor release:

- application SHA
- release artifact SHA-256
- the building helper's artifact SHA-256
- the sealed PASS receipt's raw SHA-256

There is no general fallback.

**2.1.40 deliberately carries no 2.1.39 predecessor yet.** The release active at installation time is not known in source.
Today it is `517dc648`, but the plan deploys PRs 1–3 through 2.1.39 first. Its artifact and receipt digests exist only on the
host.

Without that identity, 2.1.40 `preflight` refuses the active release (`release_manifest_identity_invalid` /
`release_receipt_identity_invalid`). That is fail-closed, and production is not changed.

Before the install GO:

1. On the host, read-only, measure the active release's application SHA, its `release-manifest.json` `artifact_sha256` and
   `helper_sha256`, and the raw SHA-256 of its sealed `deploy-*.json` PASS receipt. The helper must be 2.1.39 with artifact
   `5174ab784242ed527b4584bf48860437413693c78e6d517dc4e0ab479b0a627a`.
2. Add one exact `_PRED_2139_*` identity to `_release_helper_identity` and `_receipt_helper_identity`, mirroring
   `_PRED_2138_*`. Extend `production-helper-2-1-40-predecessor-test.py`.
3. Re-pin the controller, installer, manifest and companion. Run the suites and get review on the new head.

The version can stay 2.1.40 because it has never been installed.

## Install procedure (disabled first; separate Owner GO)

This follows the 2.1.37/2.1.38 host procedure, recorded in `PRODUCTION_HELPER_INSTALL_2_1_38.md`.

1. Preconditions:
   - The predecessor step above is merged and reviewed.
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
| backend | `07c9717d95b2fb46a74e124fb95b8fb9f47d20757bc90237ad96291d11692b50` |
| helper artifact | `15e5a6c569685430aeee24db0e5218d55c6327b85c59326197eba98c3cd2ca03` |
| controller | `cd7e76337bbd64d94f7b67c6bc9e4df7aefe338a397acd83e9e9078172dcb97e` |
| root installer | `3baec6b435cebe326d27ac3fa3755c4dbdce677e531ffcf829988761ba8abce2` |
| companion loader 1.0.7 | `a56fbad6c7c24ae897f388fba32c5f12da6a1753b39b273f9e8a28a5d048bc8f` |

The full set is in the manifest. These values change when the predecessor identity is added.

## Tests

- `scripts/tests/production-helper-2-1-40-operator-acceptance-test.py` (new) covers:
  - the default closed table, identical to 2.1.39
  - the pinned-open exact redirect
  - pilot combination, unchanged rows, other routes unchanged and owner profile required
  - duplicated, malformed and mixed-case flag and surface values
  - unreadable or test profiles, a duplicated row, and the application contract (skipped until PR 2)
- The nine 2.1.39 suites rebased to 2.1.40, including the owner and pilot acceptance and the predecessor suite. The predecessor
  suite now also asserts that a 2.1.39-built release is refused until pinned.
- `production-owner-provisioning-1-0-7-test.py`.
