# Production confinement activation — reviewed source package 1.0.0

Status: **source only. No host, route, database, worker, service or helper was
changed by this document, the 1.0.0 admission artifact or the helper 2.1.22
successor source.**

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
helper 2.1.22 (pinned admission consumer; versioned source, install disabled)
        ↓
approved schema-2 policy (enabled: true, exact host values; only admitted by the record)
        ↓
application release controller (DB release / jobs fences / route prerequisites)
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

## 5. The versioned consumer: helper 2.1.22 (source implemented, not installed)

Helper 2.1.22 is the source successor that replaces the 2.1.21 compiled false
refusal with the exact pinned admission consumer. It is implemented in this
tree and covered by source tests; **no host has installed or enabled it**.

Files:

```text
scripts/wpcaregrid-deploy-production-priv-2_1_22.py
scripts/deployment_backend_v2_1_22.py
scripts/deployment_transaction_v2_1_22.py
scripts/deployment_environment_contract_2_1_22.py
scripts/production_deploy_controller_2_1_22.py
scripts/install_production_helper_2_1_22.py
deploy/release-manifests/production-deployment-helper-2.1.22.json
docs/PRODUCTION_HELPER_INSTALL_2_1_22.md
```

2.1.21 and every earlier helper stay byte-identical and installed. The 1.0.31
profiles, the 1.0.30 service files, the seccomp filter, the review policy and
the backend/transaction logic are unchanged apart from version/module identity.

### 5.1 What replaces the constant gate

`deployment_environment_contract_2_1_22.py` has **no**
`CONFINEMENT_CONSUMPTION_APPROVED` constant. `_confinement_config` calls
`_admission_consumption()`, which:

1. calls the pinned module's own `load_pins()` from
   `/usr/local/libexec/wpcaregrid-deploy/production/2.1.22/PINS.json` (the
   reviewed structural parser; no caller-supplied pins mapping);
2. calls `verify_package()` on the 1.0.31 source tree and the 1.0.30 service
   source tree **before** any record or host check, because the consumer's
   `host_check()` can execute the pinned `acceptance/composite.py`;
3. calls `pinned_admit_record()` with the three compiled digests and no
   `pins` argument, so the module reloads and re-validates its own pins;
4. requires the returned consumption object to be the exact
   `deployment_consumption_enabled: true`, `PRODUCTION`,
   `package_version: 1.0.31` object with the exact evidence and authorization
   digests.

The entrypoint reads `confinement_admission.py` and `PINS.json` through the same
root-owned `O_NOFOLLOW` reader as the backend, verifies both SHA-256 values
against the installed policy manifest before executing a byte, and binds only
those bytes. It never imports a module from a caller path.

Enabling the consumer exposed an unreachable 2.1.21 defect: `_SECCOMP_KEYS`
omitted `credential_identity` and `util_linux`, so the exact canonical seccomp
binding could never match. 2.1.22 fixes the key set and tests the acceptance
path. This is a source fix, not a relaxation of any pin.

### 5.2 Exact pins compiled into the consumer

| Item | Value |
| --- | --- |
| Record path | `/etc/wpcaregrid-deploy/production-confinement-admission-1.0.0.json` |
| Record file SHA-256 | `3f8992e5b581202540692495cd53852301a672a4d6edaaab556cff8056e92434` |
| Record digest | `dd5d3d749c0319b6e1ac536c81755c6bd9033852bc7c735ebd518235ff03efe7` |
| Evidence digest | `04be06a291fca8d32af284044bbfd0741677b65771c36aaebcbbc5172148cd40` |
| Authorization digest | `7442a7e4f9f99e76cb1b8b89cd68563ec75aa46f02ae0bbeca2aa3446b957933` |
| Admission module SHA-256 | `058e6a7c6ae81e8721e4a3d434d86c42e8603e45fd6cbed2d4d2068d814abb62` |
| PINS.json SHA-256 | `066715b1611772299fc2d46a01996529698a4213ae9f2366bea6db69f1e3182b` |
| Package source digest | `92b2e2a780796c4eb1a01f7a6857155f6abc5d73392bc58c13dd18fbbde976fa` |
| Package tree | `399c1f480b6f1bf5320801b2cb30834bc0218406` |
| Service source tree | `9ea566b67376f75da68ff389cb258f7c5ff6fc24` |
| Seccomp filter | `226723913d4478b42e35c55f7928517eceb8f02cbcdd248e5c4ff03f63d7c78d` |
| DB policy | `a2e22746ea84ad44f3ad2d20efa623331691c6721fee92a4dae902f65c23728f` |
| Machine-id SHA-256 | `23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310` |
| Window | `2026-12-03T07:00:00Z` … `2027-01-31T23:59:59Z` |

The full helper/source pin table is in
[`docs/PRODUCTION_HELPER_INSTALL_2_1_22.md`](PRODUCTION_HELPER_INSTALL_2_1_22.md).

### 5.3 Install the consumer disabled

The admission record from step 4 must already be installed and exact. Stage the
nine transfer sources under
`/home/deploy/.private/wpcg-production-helper-2.1.22/` (six helper files, the
pinned `.bpf`, `confinement_admission.py` and `PINS.json`), then run the pinned
root installer exactly as documented in
[`docs/PRODUCTION_HELPER_INSTALL_2_1_22.md`](PRODUCTION_HELPER_INSTALL_2_1_22.md):

```sh
set -eu
src=/home/deploy/.private/wpcg-production-helper-installer-2.1.22/install_production_helper_2_1_22.py
expected=955879a5b9f55cadeabaf2e96e4104a26ce6ca4eff7af61f36ccb67cc9357765
d=$(/usr/bin/mktemp -d /root/wpcg-production-installer.XXXXXX)
trap '/usr/bin/rm -f -- "$d/install.py"; /usr/bin/rmdir -- "$d"' EXIT
test "$(/usr/bin/stat -c '%U:%G:%a' "$d")" = root:root:700
/usr/bin/install -o root -g root -m 700 -- "$src" "$d/install.py"
test "$(/usr/bin/sha256sum "$d/install.py" | /usr/bin/cut -d' ' -f1)" = "$expected"
/usr/bin/env -i /usr/bin/python3 -I "$d/install.py"
```

Expected: `INSTALL=PASS`, `PRODUCTION_PROFILE=DISABLED`,
`PRODUCTION_SUDOERS=ABSENT`, `DEPLOY_STAGING_SUDO=UNCHANGED`,
`ADMISSION_RECORD=EXACT`, `ADMISSION_CONSUMPTION=PINNED_ADMISSION_CONSUMER`.
A second run with `--verify` must be `INSTALL=NO_OP`.

The installer writes only the helper, the two admission sources and the
**disabled** policy. It never writes the admission record, an enabled policy,
the Phase B policy or database credentials. Its read-only record check refuses
a wrong hash, wrong owner/mode, symlink, extra hard link or untrusted parent
with `admission_record_untrusted`.

### 5.4 Approved schema-2 enabling path

Only after the record is `EXACT`, the 1.0.31 cutover is installed/verified and
2.1.22 is installed disabled and `NO_OP`, write exactly one enabled schema-2
policy at `/etc/wpcaregrid-deploy/profiles/production-v2.1.22.json`
(root:root `0644`). The exact template, the measured placeholders and the
canonical confinement binding are in
[`docs/PRODUCTION_HELPER_INSTALL_2_1_22.md`](PRODUCTION_HELPER_INSTALL_2_1_22.md).
Do not hand-write `php_fpm_confinement`; copy the installed contract's
`confinement_binding()` object. `phase_b_policy_sha256` is a separate approval
and the bootstrap pin stays null.

Then, read-only:

```sh
ENTRY=/usr/local/libexec/wpcaregrid-deploy/production/2.1.22/wpcaregrid-deploy-production-priv
/usr/bin/env -i "$ENTRY" verify-install
```

Expected `PASS` with `helper_version: 2.1.22`. A missing, stale, tampered,
relocated or foreign record is refused; never retry with a weaker record and
never flip a flag.

The pre-2.1.22 host state is unchanged until these steps are actually run:

```text
helper 2.1.21: installed, DISABLED
1.0.31 profiles/services: installed by the cutover, measured
admission record: installed, verified
helper 2.1.22: SOURCE ONLY in this tree (not installed)
schema-2 policy: DISABLED (no enabled policy is written)
deployment consumption: NOT ENABLED
```

### 5.5 Rollback the consumer

1. Restore the disabled 2.1.22 policy (or remove the enabled policy); verify
   `verify-install` refuses it.
2. Run the 2.1.22 installer `--verify`; expect `INSTALL=NO_OP`,
   `PRODUCTION_PROFILE=DISABLED`.
3. Remove the admission record **only** while its SHA-256 is still exactly
   `3f8992e5…`.
4. Restore 2.1.21 as the installed disabled helper. Do not delete 2.1.12 or
   2.1.20 history.
5. Re-check hosts, fences, route and DB as in section 7.

## 6. Application launch prerequisites (after the enabled helper)

The confinement chain is not an application release. The helper and the
admission record do not open a route, release the database or unfence workers.
The remaining runnable path after a **PASS** `verify-install` is below. Every
step is a root-console operation, every command is the installed 2.1.22 source,
and every mismatch is a HOLD, not a retry.

### 6.1 Database release and application release

The database and release controller are the existing 2.x services; 2.1.22 does
not change them. The exact runnable sequence is:

```sh
set -euo pipefail
CONTROLLER=/usr/local/libexec/wpcaregrid-deploy/production/2.1.22/production_deploy_controller.py
ENTRY=/usr/local/libexec/wpcaregrid-deploy/production/2.1.22/wpcaregrid-deploy-production-priv

# 1. verify the installed helper without mutating state
/usr/bin/env -i "$ENTRY" verify-install

# 2. the controller preflight observes the DB socket/unit/cgroup, seccomp,
#    installed files, service masters, jobs fences and the current release.
/usr/bin/python3 -I "$CONTROLLER" preflight
```

The production database identity and socket are exact pinned values:

* socket `/run/mysqld/wpcaregrid-production.sock`, unit
  `mysql@wpcaregrid-production.service`, UUID
  `ef801a91-dc7b-11f1-bfcc-606f0df39b2e`, cgroup
  `0::/system.slice/system-mysql.slice/mysql@wpcaregrid-production.service`;
* isolated restore instance `mysql@wpcaregrid-production-restore.service`, UUID
  `1a1648e9-deae-11f1-833e-6eaa0a31d7a4`, socket
  `/run/mysqld/wpcaregrid-production-restore.sock`.

The release is created as the transfer-only `deploy` account, then admitted and
deployed from the root console:

```sh
# as deploy, from the existing source checkout
/usr/bin/python3 -I "$CONTROLLER" package <APPLICATION-SHA> <BASE-SHA>
# as root, after the release archive exists in the transfer directory
/usr/bin/python3 -I "$CONTROLLER" preflight
/usr/bin/python3 -I "$CONTROLLER" release <APPLICATION-SHA> <ARTIFACT-SHA256>
```

The controller/helper re-verify the exact protected-primary SHA, V3 review
admission, transferred bytes, schema-3 confinement observation, migrations,
backup/restore evidence and the rollback baseline. A first install uses
`bootstrap-plan` / `bootstrap-package` / `bootstrap-release` only with the
separately approved bootstrap policy; this admission package does not authorize
it. The Phase B policy pin in the enabled policy must come from its own
approved artifact; the installer refuses a Phase B policy file at install time.

Do not open the route until the release `verify-install`, the post-release
preflight and the functional checks below pass.

### 6.2 Jobs and workers fences

* No production CLI process may run under
  `wpcaregrid-php-cli-production-{build,deploy,phase2b}` during cutover,
  policy enablement, release or rollback. Inspect with
  `aa-status` / `ps -eo pid,user,label,args` and refuse any such process.
* Queue workers stay stopped/disabled and the scheduler stays paused until the
  release controller's preflight and the exact marker state are verified. The
  markers are root:root `0644`, single-link and contain exactly:

  ```text
  /var/lib/wpcaregrid-deploy/production/state/workers-disabled
  schema=1;profile=production;workers=disabled

  /var/lib/wpcaregrid-deploy/production/state/scheduler-paused
  schema=1;profile=production;scheduler=paused
  ```

* `controller preflight` must observe the exact schema-3 environment, the MySQL
  socket/unit/cgroup, the seccomp bytes, the installed file set, the service
  masters and the jobs fences. A mismatch is a HOLD. The helper re-verifies
  the same fence on every operation (`verify_background_fences`), so a running
  worker or unpaused timer refuses the release before any mutation.

### 6.3 Route

* The Nginx vhost must remain the classifier-selected production vhost with the
  reviewed PHP handler and selector contract; no alternate vhost, wildcard or
  raw config edit. The bootstrap/release gates accept only the canonical host,
  SNI `wpcaregrid.com:443:127.0.0.1:8443`, the exact FPM socket and a public
  `return 404` while the candidate is served only on loopback.
* HTTPS is mandatory. The public route change is **not** a 2.1.22 command. It
  remains a separate, auditable owner-approved release step performed only
  after the application release, DB release, jobs fences, health checks and
  functional verification are complete. There is no route-open switch in the
  helper, the controller or the admission record.
* Public demo pages and the customer portal must not expose real customer or
  project domains.

### 6.4 Functional verification

After the release and before the public route is opened:

1. `curl --fail --resolve wpcaregrid.com:443:127.0.0.1 https://wpcaregrid.com/up`
   against the loopback candidate returns the application health response.
2. The customer login, portal dashboard, pricing page and checkout render
   without a server error; checkout uses the server-resolved price.
3. A synthetic WooCommerce product → cart → checkout → order path is exercised
   on staging data only if the site actually runs WooCommerce; never claim a
   functional check if only a health endpoint ran.
4. Backups show `verified`, not merely `uploaded`; the restore instance remains
   isolated.
5. The activity/audit log records the release, the DB step and the fence state.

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
* The helper 2.1.22 source is implemented and tested here, but it is not
  installed on any host. It does not enable helper 2.1.21, open a route,
  release the database, start workers, run migrations, install a helper or
  touch sudoers.
* It does not replace independent review. The 2.1.22 source change, the helper
  install and the host sequence remain separate reviewed steps.
