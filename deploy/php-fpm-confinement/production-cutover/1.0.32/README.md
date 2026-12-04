# Production cutover 1.0.32 (root console, reversible)

This is the missing install/activation path for the reviewed **1.0.31** security
profiles on the measured production host. It installs the six exact 1.0.31
AppArmor files, the four exact **1.0.30** service files (1.0.31 deliberately
ships no unit, FPM master/pool or Nginx drop-in), reloads the five profiles from
the installed bytes, restarts the two already-existing services and proves that
the kernel holds the policy compiled from those same installed bytes.

1.0.32 is a versioned successor of the preserved 1.0.31 cutover. It changes
only the helper-predecessor reconciler: the reviewed 2.1.21 identity stays the
primary pin, and one exact, versioned *compatible predecessor identity* is also
accepted when every installed file and every disabled-policy pin matches that
record. 1.0.31 itself is unchanged.

It is source-only. It never opens a route, never provisions or reads a secret,
never contacts the network, never writes the production DB policy, never enables
the helper profile and never installs an application release.

## Why this exists

The measured host has:

* six installed AppArmor files matching **1.0.28**;
* the four service files matching **1.0.30**;
* helper **2.1.12** installed and disabled;
* no helper **2.1.21** tree, policy, seccomp filter or inbox;
* no 1.0.31 profile install/activation path (the orchestrators stop at 1.0.30).

The 2.1.21 installer is self-contained and installs the helper disabled. The
profile cutover therefore has a strict order:

```text
helper 2.1.21 + pinned BPF installed disabled
        ↓
cutover preflight (read-only, measured)
        ↓
exact previous-state backup
        ↓
install 1.0.31 profiles + 1.0.30 service files
        ↓
reload and attest loaded source policy
        ↓
restart the existing FPM and Nginx units
        ↓
verify, write root-only receipt
```

The production-scope DB anchor and composite acceptance are **not** prerequisites
for this cutover. Requiring them first would be a chicken/egg gate. The anchor
hash/provenance is source-pinned and carried in `PINS.json`, but this cutover
never reads the policy file, derives a DB identity or changes a consumption
switch; it records the anchor as `DEFERRED_NOT_REQUIRED_FOR_CUTOVER`.

## Compatible 2.1.21 predecessor identity

The measured host already has 2.1.21 installed, but from source commit
`7c7c0849034da84745c9542b31165f6db6a4e1f3` rather than the later reviewed build.
Only two files differ:

| File | Installed predecessor | Reviewed primary |
| --- | --- | --- |
| `deployment_environment_contract_2_1_21.py` | `ecfb43ab9d45b9275a1fab77736ae3d262ba3ebf09c71c08256bbd4c510cc9fc` | `e1ee6bc98bd3d9b5d3756e3e15631818200811e196d27539b93bf0e5a5ba9053` |
| `production_deploy_controller.py` | `50d812c30bdbc991d07993f4b1c2a93e86a2cb6e7b50d374fa09db10b24d73db` | `5fb98008038155a1eb97a457f136b41f5a223efd93d8939b4dbb72b36da3c06a` |

`PINS.json` carries that build as
`helper.compatible_predecessor_identities[0]`, with all six installed file
hashes, both files' modes, the exact artifact digest
`1e8f0252c758dd22992d8303dc463459880029c5b1c0d3b42d011524359844bc`, the exact
disabled-policy pins and the source commit.

`helper_state()` first tries the reviewed identity, then each explicitly pinned
compatible identity. A candidate matches only if **every** file hash and every
policy pin matches that exact identity. A mixed state (for example the older
environment contract with the reviewed controller) matches neither and remains
refused. No file is deleted, moved, repaired or re-installed by this reconciler;
it is read-only.

The preferred path is still to install the reviewed 2.1.21 build. The
compatibility pin exists so a host that already carries the exact older build
does not have to delete a working, disabled helper merely to re-run `verify`.
See `docs/PRODUCTION_HELPER_INSTALL_2_1_21_COMPAT.md`.

## Requirements

* root console on `stg1.wpcaregrid.com` (machine-id SHA-256
  `23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310`,
  `x86_64`, AppArmor enabled, `apparmor_parser`, `zstd`);
* the root-owned staged 1.0.31 package and the immutable 1.0.30 package;
* helper 2.1.21 installed **disabled**, with the six helper files and the pinned
  `/usr/lib/wpcaregrid/seccomp/netlink-deny-x86_64.bpf` present;
* no production CLI process under `wpcaregrid-php-cli-production-{build,deploy,phase2b}`
  at preflight, install, verify or rollback time;
* existing root-owned `/etc/apparmor.d`, `/etc/php/8.5/fpm-wpcaregrid-production`,
  `/etc/systemd/system/nginx.service.d`, `/etc/systemd/system` and
  `/var/lib/wpcaregrid-deploy` parent chains.

The helper install is the first stage and is run from a root-owned copy of
`scripts/install_production_helper_2_1_21.py` with `python3 -I`; the cutover
refuses with `helper-policy-missing` if the disabled 2.1.21 policy is absent.
If it is not installed yet, run the exact pinned installer first (it installs
the six helper files, the disabled policy and the pinned BPF, and never writes
sudoers, enables the profile or restarts a service):

```sh
set -eu
src=/home/deploy/.private/wpcg-production-helper-installer-2.1.21/install_production_helper_2_1_21.py
expected=ec7d72dcd388bd89020d571cc6a03d9f936268400123fc100ec78ee4fada6c32
d=$(/usr/bin/mktemp -d /root/wpcg-production-installer.XXXXXX)
trap '/usr/bin/rm -f -- "$d/install.py"; /usr/bin/rmdir -- "$d"' EXIT
test "$(/usr/bin/stat -c '%U:%G:%a' "$d")" = root:root:700
/usr/bin/install -o root -g root -m 700 -- "$src" "$d/install.py"
test "$(/usr/bin/sha256sum "$d/install.py" | /usr/bin/cut -d' ' -f1)" = "$expected"
/usr/bin/env -i /usr/bin/python3 -I "$d/install.py"
```

Expected lines include `INSTALL=PASS`, `PRODUCTION_PROFILE=DISABLED`,
`PRODUCTION_SUDOERS=ABSENT` and `DEPLOY_STAGING_SUDO=UNCHANGED`. Re-run with
`--verify` only after a complete install; it expects `INSTALL=NO_OP`.

## Commands

Run from the root-owned bundle directory. The bundle is `/usr/local/libexec/
wpcg-production-cutover/1.0.31` (`root:root 0755`; `cutover.py` `0755`; the other
two files `0644`).

```sh
set -euo pipefail
BUNDLE=/usr/local/libexec/wpcg-production-cutover/1.0.31
PKG=/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31
SERVICE_PKG=/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.30
(cd "$BUNDLE" && sha256sum -c --strict SHA256SUMS)

# 1. Read-only measured plan. Prints PLAN_SHA256 and the exact authorization token.
python3 -I -B "$BUNDLE/cutover.py" preflight \
  --package "$PKG" --service-package "$SERVICE_PKG"

# 2. The token above is CUTOVER-1.0.32:<PLAN_SHA256>. Re-run preflight if anything
#    measured changed. Then:
python3 -I -B "$BUNDLE/cutover.py" install \
  --package "$PKG" --service-package "$SERVICE_PKG" \
  --owner-authorization "CUTOVER-1.0.32:<PLAN_SHA256>"

# 3. Read-only post-cutover recheck against the saved receipt.
python3 -I -B "$BUNDLE/cutover.py" verify \
  --package "$PKG" --service-package "$SERVICE_PKG"

# 4. Incident rollback to the exact recorded previous bytes/metadata. The
#    running-CLI guard runs first; profile/service restarts are bounded.
python3 -I -B "$BUNDLE/cutover.py" rollback \
  --package "$PKG" --service-package "$SERVICE_PKG"
```

`install` runs the full preflight again; a plan/token mismatch refuses before any
mutation. Every successful run writes a root-only
`/var/lib/wpcaregrid-deploy/production-cutover-1.0.32/runs/<run-id>/` with:

* `backup.json` and exact-mode `files/` copies of the previous managed files;
* `state.json` phase transitions;
* `receipt.json` (success only) or `rollback.json`.

`latest.json` names the current run. Nothing is deleted; a failed run remains
inspectable.

## What preflight measures

* euid/uid 0 and no delegated `SUDO_*`/`PKEXEC_UID`/`DOAS_USER` environment;
* exact hostname, machine-id hash, architecture and AppArmor/parser/zstd;
* bundle, 1.0.31 package and 1.0.30 service package `SHA256SUMS`, immutable Git
  tree and every file hash;
* helper 2.1.21 files, disabled policy (all environment/DB fields null), pinned
  BPF bytes, no `wpcaregrid-production*` sudoers entry and no leftover inbox;
* every managed target is exactly one of: absent, the pinned 1.0.31/1.0.30
  target, or the measured 1.0.28/1.0.30 previous state; exact root:root mode
  0644, no symlink, `nlink == 1`, non-writable root-owned parent chain;
* every loaded managed profile is enforce and its kernel `raw_data` compiles
  byte-for-byte from the **installed source** (`apparmor_parser --stdout` +
  zstd-normalized kernel blob); the two service profiles must be loaded;
* no exact production CLI label in `/proc/*/attr/current`;
* the existing FPM and Nginx units are active, exact unit/drop-in attachments,
  and their master labels are the expected profile or the exact
  `unconfined//&<profile>` stack form.

If a profile is absent it is not claimed as loaded. After install, all five
profiles must be loaded and attested. The tool does not require `aa-status`; it
reads the kernel export directly and fails closed when it is unavailable.

## Rollback

Rollback restores, for every managed target, either the exact bytes recorded
before the cutover or the recorded absence (only when the current bytes are the
cutover target bytes, never foreign content). It then reloads the restored
installed profiles (or unloads profiles that were not loaded before), restarts
only services that were active before, re-attests the restored loaded source and
writes `rollback.json`. A production CLI running at rollback time refuses first.
Application files, databases, routes, secrets and the helper policy are never
touched.

## What this does not prove

This is a source path plus a host-run procedure. It does not establish live
kernel enforcement on the current host, a production collection result,
composite acceptance, application health, route closure, backup/restore
readiness or Owner acceptance. The DB anchor is source-pinned but this cutover
does not read it. Those remain separate measured gates. The only success labels are
`CUTOVER_PREFLIGHT=READY`, `CUTOVER=VERIFIED` and
`CUTOVER_ROLLBACK=VERIFIED`; this is never a Gate 2 PASS.
