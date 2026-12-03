# Production confinement activation — reviewed source package 1.0.0

Status: **source only. No host, route, database, worker, service or helper was
changed by this document or by the 1.0.0 admission artifact.**

This runbook is the exact sequence for consuming the reviewed production
composite result
`04be06a291fca8d32af284044bbfd0741677b65771c36aaebcbbc5172148cd40`
without mutating the original evidence and without rebinding it to a later
source head. It is written for the measured host `stg1.wpcaregrid.com`
(machine-id SHA-256
`23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310`,
`x86_64`, kernel `7.0.0-43-generic`).

## 0. What the chain is

```text
composite PRODUCTION PASS (source 2e4f4ab7, package 1.0.31, 179 rows)
        ↓  evidence-bound admission 1.0.0 (this package; exact digest + host + window + Owner authority)
helper 2.1.21 installed DISABLED (current pins; no older 2.1.12 authority)
        ↓
1.0.31 profile/service cutover (six profiles + four 1.0.30 service files)
        ↓
admission record installed (root:root 0644, exact digest)
        ↓
helper 2.1.22 (environment-contract gate replacement; versioned source, required)
        ↓
approved schema-2 policy (enabled: true, exact host values)
        ↓
application release controller (route / DB release / jobs fences)
```

The order is deliberate. The 1.0.31 cutover does not require the composite PASS
(chicken/egg), the helper 2.1.21 install does not require the PASS, and the
admission record does not require the cutover. Only the **enabled policy** and
the **application deployment** require the admission record.

## 1. Re-verify the proof before any host step

Run on a root-owned copy of the reviewed source tree, with the bundle retained
root-only:

```sh
set -euo pipefail
BUNDLE=/root/wpcg-composite-evidence-2e4f4ab7-20261203T065319Z
PKG=/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31
SERVICE_PKG=/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.30
ADM=/usr/local/libexec/wpcg-production-admission/1.0.0

# 1a. Bundle integrity (all 195 manifest members).
(cd "$BUNDLE" && sha256sum -c --strict MANIFEST.sha256)
test "$(sha256sum "$BUNDLE/MANIFEST.sha256" | cut -d' ' -f1)" = \
  b414a7704e68b413fd6e01d37ecfbceee764edcdd732f2590ce57e4829e96a37

# 1b. Package and service source pins.
(cd "$PKG" && sha256sum -c --strict SHA256SUMS)
(cd "$SERVICE_PKG" && sha256sum -c --strict SHA256SUMS)

# 1c. Admission package pins.
(cd "$ADM" && sha256sum -c --strict SHA256SUMS)

# 1d. Offline re-verification against the pinned 1.0.31 verifier.
python3 -I -B "$ADM/admission.py" verify \
  --evidence-dir "$BUNDLE" --package "$PKG" --service-package "$SERVICE_PKG"

# 1e. Deterministic rebuild must equal the committed record byte-for-byte.
python3 -I -B "$ADM/admission.py" build \
  --evidence-dir "$BUNDLE" --package "$PKG" --service-package "$SERVICE_PKG" \
  --out /root/wpcg-admission-rebuild.json
cmp /root/wpcg-admission-rebuild.json "$ADM/ADMISSION.json"
```

Expected labels:

```text
ADMISSION_VERIFY=PASS evidence=04be06a2… source=92b2e2a7… rows=179
ADMISSION_BUILD=PASS … sha256=3f8992e5… record=dd5d3d74…
```

Any other output is a stop. A modified bundle, package, service file, record,
authorization object, window or host is refused with a stable
`ADMISSION_REFUSED=<code>`.

## 2. Install helper 2.1.21 **disabled** (current pins)

The host currently has helper **2.1.12** installed and disabled. 2.1.12 is not
the authority for this chain. Install 2.1.21 as the pinned, disabled successor;
2.1.12 stays byte-identical on disk and is not used.

Stage the seven exact transfer sources from
`docs/PRODUCTION_HELPER_INSTALL_2_1_21.md` under
`/home/deploy/.private/wpcg-production-helper-2.1.21/`:

| Transfer file | SHA-256 |
| --- | --- |
| `wpcaregrid-deploy-production-priv-2_1_21.py` | `0b8fcf02cad6f26bc177e99493456e7ca532b5c02ca1bb4494c0259c5dab311e` |
| `deployment_backend_v2_1_21.py` | `c6a608889cd308e8e4c3282705a05fc85fffe85cf8aea0dbb3849a61ad793f96` |
| `deployment_transaction_v2_1_21.py` | `a54132703aa5a0651945e5dcc752d7d33bbcc87f50006ff47ed34c3f07238f68` |
| `deployment_environment_contract_2_1_21.py` | `e1ee6bc98bd3d9b5d3756e3e15631818200811e196d27539b93bf0e5a5ba9053` |
| `release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `production_deploy_controller_2_1_21.py` | `5fb98008038155a1eb97a457f136b41f5a223efd93d8939b4dbb72b36da3c06a` |
| `netlink-deny-x86_64.bpf` | `226723913d4478b42e35c55f7928517eceb8f02cbcdd248e5c4ff03f63d7c78d` |

Then, from a root-owned copy of the installer:

```sh
set -eu
src=/home/deploy/.private/wpcg-production-helper-installer-2.1.21/install_production_helper_2_1_21.py
expected=b3a83354f3d9dd8cb08e604a16635a3148a328ec3ead27be364b02fc5e81c70e
d=$(/usr/bin/mktemp -d /root/wpcg-production-installer.XXXXXX)
trap '/usr/bin/rm -f -- "$d/install.py"; /usr/bin/rmdir -- "$d"' EXIT
test "$(/usr/bin/stat -c '%U:%G:%a' "$d")" = root:root:700
/usr/bin/install -o root -g root -m 700 -- "$src" "$d/install.py"
test "$(/usr/bin/sha256sum "$d/install.py" | /usr/bin/cut -d' ' -f1)" = "$expected"
/usr/bin/env -i /usr/bin/python3 -I "$d/install.py"
```

Expected: `INSTALL=PASS`, `PRODUCTION_PROFILE=DISABLED`,
`PRODUCTION_SUDOERS=ABSENT`, `DEPLOY_STAGING_SUDO=UNCHANGED`. A second run with
`--verify` must be `INSTALL=NO_OP`. Do not proceed if 2.1.21 is already present
with different bytes or if any 2.1.4–2.1.20 path is treated as a conflict.

## 3. Install the exact 1.0.31 profiles and 1.0.30 service files

Use the reviewed reversible cutover package
`deploy/php-fpm-confinement/production-cutover/1.0.31/`. It installs the six
1.0.31 AppArmor files and the four exact 1.0.30 service files, reloads the five
profiles from the installed bytes, restarts the existing FPM and Nginx units,
and proves the kernel holds the policy compiled from those bytes.

```sh
set -euo pipefail
BUNDLE=/usr/local/libexec/wpcg-production-cutover/1.0.31
PKG=/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31
SERVICE_PKG=/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.30
(cd "$BUNDLE" && sha256sum -c --strict SHA256SUMS)

python3 -I -B "$BUNDLE/cutover.py" preflight \
  --package "$PKG" --service-package "$SERVICE_PKG"
# Prints PLAN_SHA256 and the exact token CUTOVER-1.0.31:<PLAN_SHA256>.
python3 -I -B "$BUNDLE/cutover.py" install \
  --package "$PKG" --service-package "$SERVICE_PKG" \
  --owner-authorization "CUTOVER-1.0.31:<PLAN_SHA256>"
python3 -I -B "$BUNDLE/cutover.py" verify \
  --package "$PKG" --service-package "$SERVICE_PKG"
```

Rollback, if needed:

```sh
python3 -I -B "$BUNDLE/cutover.py" rollback \
  --package "$PKG" --service-package "$SERVICE_PKG"
```

The cutover records the DB anchor as `DEFERRED_NOT_REQUIRED_FOR_CUTOVER`; it
never reads or writes the production DB policy and never enables the helper
profile.

## 4. Install the admission record and run the host-gated check

The record is the only object that authorizes the **enabled policy**. Install it
root:root `0644`, one regular link, no overwrite of different bytes:

```sh
set -euo pipefail
ADM=/usr/local/libexec/wpcg-production-admission/1.0.0
DEST=/etc/wpcaregrid-deploy/production-confinement-admission-1.0.0.json
test ! -e "$DEST"
test "$(sha256sum "$ADM/ADMISSION.json" | cut -d' ' -f1)" = \
  3f8992e5b581202540692495cd53852301a672a4d6edaaab556cff8056e92434
/usr/bin/install -o root -g root -m 0644 -- "$ADM/ADMISSION.json" "$DEST"

BUNDLE=/root/wpcg-composite-evidence-2e4f4ab7-20261203T065319Z
PKG=/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31
SERVICE_PKG=/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.30
python3 -I -B "$ADM/admission.py" check --record "$DEST" \
  --evidence-dir "$BUNDLE" --package "$PKG" --service-package "$SERVICE_PKG" --host-check
```

Expected: `ADMISSION_CHECK=PASS … host_checked=True`. `check --host-check`
requires the exact hostname, machine-id SHA-256, architecture, kernel, the
`2026-12-03T07:00:00Z … 2027-01-31T23:59:59Z` window, and the exact
`/etc/wpcaregrid-deploy/composite-db-policy.json` bytes, provenance and MySQL
identities. If any of those is wrong, stop; do not edit the record.

The record is **not** an application deployment authorization. It only says the
production confinement proof is admissible for a versioned helper consumer.

## 5. The one remaining source gate: helper 2.1.22

The installed helper **2.1.21 still refuses every enabled policy** with
`confinement_consumption_not_approved`, because
`deployment_environment_contract_2_1_21.py` compiles
`CONFINEMENT_CONSUMPTION_APPROVED = False`. This is not a host step to bypass.
The approved policy must **not** be written with `enabled: true` against 2.1.21.
A blind flag flip, an environment variable, an imported receipt or a policy
field is not an approval.

The required next versioned source change is helper **2.1.22**, with exactly one
semantic change: the environment contract replaces the constant gate with the
admission consumer. The backend, transaction, review policy and service source
stay byte-identical to 2.1.21 and are re-pinned.

Exact required change (prepare in a new versioned directory; do not edit
2.1.21):

1. Copy `scripts/deployment_environment_contract_2_1_21.py` to
   `scripts/deployment_environment_contract_2_1_22.py`, set
   `CONTRACT_VERSION = "2.1.22"`, and replace
   `CONFINEMENT_CONSUMPTION_APPROVED = False` with the exact pins:

   ```python
   CONFINEMENT_ADMISSION_PATH = "/etc/wpcaregrid-deploy/production-confinement-admission-1.0.0.json"
   CONFINEMENT_ADMISSION_FILE_SHA256 = "3f8992e5b581202540692495cd53852301a672a4d6edaaab556cff8056e92434"
   CONFINEMENT_ADMISSION_RECORD_SHA256 = "dd5d3d749c0319b6e1ac536c81755c6bd9033852bc7c735ebd518235ff03efe7"
   CONFINEMENT_ADMISSION_EVIDENCE_SHA256 = "04be06a291fca8d32af284044bbfd0741677b65771c36aaebcbbc5172148cd40"
   ```

2. In `_confinement_config`, replace the constant check with:

   ```python
   from pathlib import Path
   import confinement_admission
   _PINS = confinement_admission.load_pins(
       Path(__file__).with_name("confinement_admission_pins.json"))
   consumption = confinement_admission.pinned_admit_record(
       CONFINEMENT_ADMISSION_PATH,
       expected_file_sha256=CONFINEMENT_ADMISSION_FILE_SHA256,
       expected_record_sha256=CONFINEMENT_ADMISSION_RECORD_SHA256,
       expected_evidence_sha256=CONFINEMENT_ADMISSION_EVIDENCE_SHA256,
       package_dir="/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31",
       pins=_PINS,
   )
   if consumption.get("deployment_consumption_enabled") is not True:
       raise EnvironmentRefused("confinement_consumption_not_approved")
   ```

3. Install `deploy/php-fpm-confinement/production-admission/1.0.0/admission.py`
   as `/usr/local/libexec/wpcaregrid-deploy/production/2.1.22/confinement_admission.py`
   and `PINS.json` as the sibling `confinement_admission_pins.json` (root:root
   `0644`, exact `SHA256SUMS`). The helper wrapper passes those pins explicitly;
   it must not load a caller-supplied pins file, must not accept a weaker
   digest, and must refuse on any mismatch.

4. Version the entrypoint, backend, transaction, policy and controller as
   2.1.22 with the new pins; keep 2.1.21 byte-identical and installed. The 2.1.22
   installer must install the helper **disabled** and must not write the
   admission record or the enabled policy.

Once 2.1.22 is independently reviewed, installed disabled and verified, write
the approved schema-2 policy with `enabled: true` and the exact compiler binding
(`php_fpm_confinement`) that the helper validates. Keep
`phase_b_policy_sha256` and `bootstrap_policy_sha256` null unless a separate
Phase 2B/bootstrap approval exists. The helper's `_confinement_config` re-checks
every package, service, seccomp and file pin; a syntactically valid policy is not
enough.

Until that source change exists, the host state is:

```text
helper 2.1.21: installed, DISABLED
1.0.31 profiles/services: installed by the cutover, measured
admission record: installed, verified
schema-2 policy: DISABLED (no enabled policy is written)
deployment consumption: NOT ENABLED
```

## 6. Application launch prerequisites (after the enabled helper)

The confinement chain is not an application release. Before opening the real
route, all of the following must be separately satisfied and observed:

### 6.1 Database release

* The production database identity and socket are the exact pinned values:
  `/run/mysqld/wpcaregrid-production.sock`,
  `mysql@wpcaregrid-production.service`, UUID
  `ef801a91-dc7b-11f1-bfcc-606f0df39b2e`, cgroup
  `0::/system.slice/system-mysql.slice/mysql@wpcaregrid-production.service`.
* The restore instance is separate:
  `mysql@wpcaregrid-production-restore.service`, UUID
  `1a1648e9-deae-11f1-833e-6eaa0a31d7a4`.
* The application release is created by
  `production_deploy_controller_2_1_21.py package <application-SHA> <base-SHA>`
  as the transfer-only `deploy` account, then `preflight` / `release` from the
  root console. The controller re-verifies the exact protected-primary SHA, V3
  review admission, transferred bytes, schema-3 confinement observation,
  migrations, backup/restore evidence and rollback baseline.
* Do not open the route until the release `verify-install` and the post-release
  functional checks pass.

### 6.2 Jobs and workers fences

* No production CLI process may run under
  `wpcaregrid-php-cli-production-{build,deploy,phase2b}` during cutover,
  policy enablement or rollback.
* Queue workers stay stopped/disabled and the scheduler stays paused until the
  release controller's preflight and the exact `worker_fence_marker` /
  `scheduler_fence_marker` state are verified.
* `production_deploy_controller_2_1_21.py preflight` must observe the exact
  schema-3 environment, the MySQL socket/unit/cgroup, the seccomp bytes, the
  installed file set, the service masters and the jobs fences. A mismatch is a
  HOLD, not a retry.

### 6.3 Route

* The Nginx vhost must remain the classifier-selected production vhost with the
  reviewed PHP handler and selector contract; no alternate vhost, wildcard or
  raw config edit.
* HTTPS is mandatory. The route opens only after the application release, DB
  release, jobs fences, health checks and functional verification are complete.
* Public demo pages and the customer portal must not expose real customer or
  project domains; the route change is a separate, auditable release operation.

## 7. Rollback

Reverse order, with no broad signals and no foreign-file deletion:

1. Restore the **disabled** schema-2 policy (or remove the enabled policy) and
   verify the helper refuses consumption again.
2. Run `helper 2.1.22 --verify` (or the 2.1.21 `--verify` if 2.1.22 was never
   enabled) and confirm `INSTALL=NO_OP`, `PRODUCTION_PROFILE=DISABLED`.
3. Remove the admission record **only** when its exact digest still matches
   `3f8992e5…`; never remove a foreign/replaced record.
4. Run the 1.0.31 cutover `rollback` to restore the exact recorded previous
   profile/service bytes and reload/restart only the services that were active.
5. If 2.1.22 must be removed, restore 2.1.21 as the installed disabled helper;
   do not delete 2.1.12/2.1.20 history.
6. Re-check: no production CLI process, no route change, no DB change, no
   worker/scheduler unfenced, no leftover admission/helper inbox, exact host
   identity and window.

## 8. Explicit non-goals

* This package does not mutate the evidence, `result.json`, the 1.0.31 contract,
  the 1.0.31 package or the 1.0.30 service source.
* It does not claim a live acceptance. `live_acceptance` remains `NOT_RUN`.
* It does not enable helper 2.1.21, open a route, release the database, start
  workers, run migrations, install a helper or touch sudoers.
* It does not replace independent review. The 2.1.22 source change and the host
  sequence remain separate reviewed steps.
