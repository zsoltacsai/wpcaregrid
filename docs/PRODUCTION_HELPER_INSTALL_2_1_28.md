# Production helper 2.1.28 — measured first-install contract fixes

Helper **2.1.28** is the successor of 2.1.27 (which stays byte-identical and
installed alongside). It keeps the exact 1.0.31 security profiles, the four
1.0.30 service files, the pinned AF_NETLINK seccomp filter, the schema-2
production identity contract, the V3.2 release-review policy, the fresh
post-upgrade 1.0.2 admission consumer and every 2.1.25/2.1.26/2.1.27 runtime
fix. It changes only what the measured first-install attempts proved was
internally contradictory or unsafe to boot:

1. **Bootstrap maintenance sentinel is separate from Laravel's gate.**
   `_load_phase_b_policy()` still requires the Phase B policy's
   `maintenance_file` to be
   `/var/lib/wpcaregrid-deploy/production/shared/storage/framework/down`
   (Laravel's own gate). `_bootstrap_state_fence_specs()` now proves the
   existing bootstrap sentinel at
   `/var/lib/wpcaregrid-deploy/production/state/maintenance`, with the same
   owner, mode, link-count, payload and foreign-journal checks. Neither path
   can satisfy the other's contract.
2. **Per-release Composer autoload bridge.**
   The shared vendor is generated with the shared directory as Composer's
   `$baseDir`, so its `App\` prefix points at `shared/app`, not at the release.
   Each 2.1.28 release therefore carries a release-local `vendor/` bridge: every
   shared vendor entry is an exact symlink, `vendor/autoload.php` requires the
   pinned shared loader and re-binds only `App\`, `Database\Factories\` and
   `Database\Seeders\` to the release. Shared vendor bytes and the
   `composer.lock`/`installed.json` provenance check are unchanged. A shared
   root-classmap shadow refuses (`shared_vendor_root_classmap_shadow`).
3. **Separate production-socket observation transport.**
   `bootstrap_empty_fingerprint()` observes the empty target over
   `/run/mysqld/wpcaregrid-production.sock` through its own transport and its
   own credential scope. The isolated restore transport still accepts only
   `/run/mysqld/wpcaregrid-production-restore.sock`; the restore pin is not
   relaxed.

No admission, review, confinement, seccomp, PHP-FPM, credential-preservation
or disabled-first rule is weakened. There is no boolean consumption flag and no
environment variable, policy field, receipt or caller-supplied pin that can
replace the pinned admission consumer.

## Admission 1.0.2 remains the reviewed consumer

2.1.28 keeps the exact 1.0.2 module and pins:

* `confinement_admission.py` `c74c20a7…`;
* `PINS.json` `447841db…`;
* admission record file `f44af3c2…` and record digest `9ad4b965…`;
* evidence canonical `232455c2…`;
* authorization `7442a7e4…`;
* kernel `7.0.0-44-generic` and the verified supplemental host identity.

1.0.1 and 1.0.0 remain installed and are **never** accepted by 2.1.28.

## Review ledger remains mandatory

2.1.28 keeps `release_review_policy_v3_2.py` (`59ec5f10…`) and the exact V3.2
rules. A real release still requires the two separately recorded AI-agent
verdicts and their report artifacts for the exact PR head. No ledger comment is
filtered, skipped, rewritten or deleted.

## Per-release autoload contract

The release bridge is created only after the archive is extracted and
verified. It is deterministic and contains:

```php
<?php
// WP CareGrid per-release Composer root-namespace bridge (helper 2.1.28).
// Shared dependency bytes and the shared vendor tree are never modified.
$loader = require '/var/lib/wpcaregrid-deploy/production/shared/vendor/autoload.php';
$base = dirname(__DIR__);
$loader->setPsr4('App\\', [$base . '/app']);
$loader->setPsr4('Database\\Factories\\', [$base . '/database/factories']);
$loader->setPsr4('Database\\Seeders\\', [$base . '/database/seeders']);
return $loader;
```

The bridge file is root-owned `0644`, single link, and its exact bytes are
re-verified on every release/rollback read. Every other `vendor/` entry is a
symlink to the same-named shared entry. The shared `autoload.php` and all shared
package bytes stay untouched.

## Phase B and bootstrap policy files

Canonical production Phase B policy (`production-phase-b-2.0.0.json`, mode
`0644`, root-owned, single link) must contain:

```text
maintenance_file   /var/lib/wpcaregrid-deploy/production/shared/storage/framework/down
```

The bootstrap policy (`/etc/wpcaregrid-deploy/profiles/bootstrap-policy.json`)
must be root-owned, single-link, mode **`0600`**. Mode `0644` is refused by the
loader before any GitHub call or mutation.

The bootstrap sentinel is the pre-existing
`/var/lib/wpcaregrid-deploy/production/state/maintenance` (root:`www-data`
`0640`, one link, reviewed closed-maintenance payload or the measured
`WPCG-FIXTURE-CANARY-v1` canary). Bootstrap never creates, rewrites or deletes
it.

## Install sequence (disabled first)

Stage the nine exact transfer sources under
`/home/deploy/.private/wpcg-production-helper-2.1.28/`, each `0600`:

```text
wpcaregrid-deploy-production-priv-2_1_28.py
deployment_backend_v2_1_28.py
deployment_transaction_v2_1_28.py
deployment_environment_contract_2_1_28.py
release_review_policy_v3_2.py
production_deploy_controller_2_1_28.py
netlink-deny-x86_64.bpf
confinement_admission.py
PINS.json
```

`confinement_admission.py` and `PINS.json` are the exact
`deploy/php-fpm-confinement/production-admission/1.0.2` files. Do not rename,
edit or regenerate them.

```sh
set -eu
src=/home/deploy/.private/wpcg-production-helper-installer-2.1.28/install_production_helper_2_1_28.py
expected=dfc55c446071819f99927f5d71d4c7c993860bef5480f583cf5908a70f26d1ad
d=$(/usr/bin/mktemp -d /root/wpcg-production-installer.XXXXXX)
trap '/usr/bin/rm -f -- "$d/install.py"; /usr/bin/rmdir -- "$d"' EXIT
test "$(/usr/bin/stat -c '%U:%G:%a' "$d")" = root:root:700
/usr/bin/install -o root -g root -m 700 -- "$src" "$d/install.py"
test "$(/usr/bin/sha256sum "$d/install.py" | /usr/bin/cut -d' ' -f1)" = "$expected"
/usr/bin/env -i /usr/bin/python3 -I "$d/install.py"
```

Expected:

```text
INSTALL=PASS
PRODUCTION_PROFILE=DISABLED
PRODUCTION_SUDOERS=ABSENT
DEPLOY_STAGING_SUDO=UNCHANGED
ADMISSION_RECORD=EXACT|ABSENT
ADMISSION_CONSUMPTION=PINNED_ADMISSION_CONSUMER
```

A second run with `--verify` must be `INSTALL=NO_OP` with the same admission
state and the same filter inode.

After `verify-install`, use `bootstrap-release` directly. `bootstrap-plan` is
read-only but fetches the 76 migration blobs unauthenticated and can exhaust the
GitHub API budget before the real deploy; the measured 2.1.27 `bootstrap-release`
admission already passed V3 within 30 API calls.

The controller and helper must run from a real root console inside
`/user.slice/user-0.slice/session-<N>.scope`; the measured run used
`systemd-run --scope --slice=user-0.slice --unit=session-<N>`. An SSH
multiplex `su` lands in a deploy `session-N.scope` and is refused with
`confinement_helper_not_root_console_session`. The root-console session regex is
part of the pinned confinement binding and is not weakened here.

## Version coexistence

| Path | State |
| --- | --- |
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.27/` | predecessor, byte-identical, untouched |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.27.json` | predecessor, disabled, untouched |
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.28/` | new helper, disabled |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.28.json` | new policy, disabled |
| `/var/lib/wpcaregrid-deploy/production-helper-inbox/2.1.28/` | transient only |
| `/etc/wpcaregrid-deploy/production-confinement-admission-1.0.2.json` | new record, never written by the installer |
| `/etc/wpcaregrid-deploy/production-confinement-admission-1.0.1.json` | unchanged record, never written by the installer |

## Rebuilt application artifact and command

The 2.1.28-pinned `ed4159dd` archive is reproducible from the exact commit and
the committed Vite assets:

| Item | Value |
| --- | --- |
| Path | `/home/zsolt/.local/state/wpcaregrid/release-ed4159dd-2128/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar` |
| SHA-256 | `8d9fe105150500b579092caadf0079dabec4661028bcf7cd931f539a5bc09cc7` |
| Bytes | 48,578,560 |
| Files | 3078 |
| Migrations | 76 |
| `files_sha256` | `f2c55ec7753a501c5f38e1628fc37476254d9890bbacf87a9acb49fbb10ff6f3` |
| Migration inventory | `a95a3eeff687cd7168810027f2456c3e6a245fdaeb5b50c8e7ba8062dc78d762` |
| Embedded manifest SHA-256 | `a91f95a5a009b8870eaf56a5468638a0c34dae5c687f7999917cfc396b6199b7` |

The 2.1.27 archive remains at
`/home/zsolt/.local/state/wpcaregrid/release-ed4159dd-2127/…tar`
(`275d3829…`) and was re-verified after the 2.1.28 rebuild. Transfer the 2.1.28
archive as the untrusted `deploy` account, then run from the root console scope:

```sh
/usr/local/libexec/wpcaregrid-deploy/production/2.1.28/production_deploy_controller.py \
  bootstrap-release ed4159dde1106ba725d90eb6a4887c77ccbf7a2b \
  8d9fe105150500b579092caadf0079dabec4661028bcf7cd931f539a5bc09cc7
```

Do not run `bootstrap-plan` live first (see above).

## Tests

The 2.1.28 suite covers, in addition to every inherited 2.1.27 gate:

* a real root-owned Phase B policy load and the real bootstrap fence builder
  together (`framework/down` plus `state/maintenance`), with negative
  framework-path, bytes, metadata, symlink and foreign-journal cases;
* a real Composer/php autoload bridge proof: the shared loader resolves
  `shared/app` before the bridge and the release `app` afterwards;
* real production/restore transport dispatch, including the disposable MySQL
  8.4 observation with a distinct metadata verifier;
* manifest, artifact digest, docs pin table, installer, coalescence and the
  unchanged V3.2/admission pins.

These tests are not host acceptance, AppArmor load, composite acceptance or a
production deployment.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_28.py` | `5846e57d6af01644e41c94b7e6f1aba474029401fbd90ef4d6498ace8bd9ff8b` |
| `scripts/deployment_backend_v2_1_28.py` | `4f7a2359b2df08be8b71bd5c4352399513fdfaab735491ba425472e9c066f417` |
| `scripts/deployment_transaction_v2_1_28.py` | `8dc217149ca08f1cbd1cbb0bb784b15eb40b2169dc9f2d31754545b306e76413` |
| `scripts/deployment_environment_contract_2_1_28.py` | `f12fdc20e9e1e67b870a5d61c837e6e5d3ac4d5d67cbbd428f8d61a3b480b56b` |
| `scripts/release_review_policy_v3_2.py` | `59ec5f10f4bc22005f45dc81cb34d2572e5504aab04db2296506df90d16de2b9` |
| `scripts/production_deploy_controller_2_1_28.py` | `0aac198c86bb77dbe78368fde630ee465aa6d0e12a380a17c7511ea202c3de62` |
| `scripts/install_production_helper_2_1_28.py` | `dfc55c446071819f99927f5d71d4c7c993860bef5480f583cf5908a70f26d1ad` |
| `deploy/php-fpm-confinement/production-admission/1.0.2/admission.py` | `c74c20a7ee5650b3bac4cfa695ed34a5966133a67b28d6ec2d2e5845c0aec936` |
| `deploy/php-fpm-confinement/production-admission/1.0.2/PINS.json` | `447841db022916e91f74d46bd4b7a3506be2eeb86a948b491197c60125153181` |
| `deploy/php-fpm-confinement/production-admission/1.0.2/ADMISSION.json` | `f44af3c244a7e83f16c37b143a11c90f355b50f51027ec72065a276a02fc8f58` |
| `helper artifact digest` | `8dc7a1e18de9797840593bcd1a932fb7418ca431073ffa423eda73f28b773ac4` |

Confinement binding digest:
`a56c38bbc005230a92d7522cd9eb1a7d155b21e9f3f22a083e66749314f0c700`.
