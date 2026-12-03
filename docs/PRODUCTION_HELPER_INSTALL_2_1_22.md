# Production helper 2.1.22 — pinned admission consumer

Helper **2.1.22** is the successor of 2.1.21 (which stays byte-identical and
installed alongside). It keeps the exact 1.0.31 security profiles, the four
1.0.30 service files, the pinned AF_NETLINK seccomp filter and the production
identity contract. Its one semantic successor change is the **consumption
gate**:

> 2.1.21 compiled a fixed false refusal and refused every enabled policy.
> 2.1.22 removes that constant. An enabled policy is refused unless the
> root-owned entrypoint binds the exact, byte-pinned `confinement_admission`
> module and `PINS.json`, and `pinned_admit_record` re-verifies the installed
> admission record, the reviewed evidence digest, the package/service/seccomp/
> database pins, the measured host identity, the activation window and the
> exact authorization digest.

There is **no boolean flag bypass**. No environment variable, policy field,
imported receipt or caller-supplied pins mapping can replace the consumer.

No host, database, route, service, worker or sudoers rule was modified to
produce this revision. The source package is not host acceptance. The
production profile is installed **disabled** and no enabled policy is written.

## What the consumer enforces

1. **Root-owned, byte-pinned module.** The entrypoint reads
   `/usr/local/libexec/wpcaregrid-deploy/production/2.1.22/confinement_admission.py`
   and its sibling `PINS.json` through the same root-owned `O_NOFOLLOW`
   reader used for the backend, verifies each SHA-256 before executing a
   single byte, and executes only those verified bytes under the fixed module
   name. It never imports a module from a caller path.
2. **Internal pins load.** The environment contract calls the module's own
   `load_pins()` from `Path(__file__).parent / "PINS.json"`. The parser is
   the reviewed 1.0.0 parser, so its structural checks run every time:
   schema, artifact identity, authorization digest, `run_id`, `row_count`
   (179), class partition (`92/36/24/22/5`), PRODUCTION database scope,
   `live_acceptance: NOT_RUN`, `evidence_owner_acceptance: null`, package,
   service, seccomp and database pins.
3. **Package before code execution.** The environment contract always calls
   `verify_package()` (1.0.31 source tree plus the 1.0.30 service source tree)
   before `pinned_admit_record()`. `host_check()` inside the consumer can load
   and execute the pinned `acceptance/composite.py`; the package bytes are
   therefore fully verified first.
4. **Exact record, host and window.** `pinned_admit_record` requires
   `/etc/wpcaregrid-deploy/production-confinement-admission-1.0.0.json` to be
   root:root `0644`, one regular link, on a root-owned non-writable,
   non-symlinked parent chain, with the exact file SHA-256 and record digest.
   It then checks the hostname, machine-id SHA-256, architecture, kernel,
   activation window and the production database anchor/identities through
   the pinned 1.0.31 implementation.
5. **No relabelling.** The consumption object must have
   `deployment_consumption_enabled: true`, `database_anchor_scope: PRODUCTION`,
   `package_version: 1.0.31`, the exact evidence digest and the exact recorded
   Owner authorization digest. Anything else is refused with a stable
   `confinement_admission_refused:<code>`.

The original evidence stays unchanged: `deployment_consumption_enabled: false`,
`owner_acceptance: null`, `live_acceptance: NOT_RUN`. The admission is a
separate versioned consumer artifact. Its Owner authorization is the recorded
**general activation authority** (`kind: general_activation_authority`,
`owner_acceptance: true`, `exact_digest_approval: false`). No human
exact-digest approval is claimed or fabricated.

## Defect exposed by enabling the gate

Enabling the consumer exposed an unreachable 2.1.21 defect: the environment
contract's `_SECCOMP_KEYS` set omitted `credential_identity` and `util_linux`,
although `seccomp_binding()` always emits them. In 2.1.21 the compiled false
gate fired before the seccomp comparison, so the mismatch was never reached.
2.1.22 fixes the key set and adds an acceptance-path test that proves the exact
canonical seccomp binding is admitted.

## Installer behaviour

The root installer keeps the 2.1.21 model unchanged: no new users/groups, no
production sudoers rule, direct root-console invocation only, deploy-owned
transfer bytes read through pinned descriptors into a root-owned private inbox,
no-overwrite atomic publication, exact rollback of this run's inodes, and a
read-only `NO_OP` verification for a complete installation.

2.1.22 additionally:

- requires the exact **nine** transfer sources: the six helper files, the
  pinned `.bpf`, `confinement_admission.py` and `PINS.json`;
- publishes the admission module and pins root:root `0644` in the helper
  directory and re-reads them by inode/hash;
- writes `admission_module_sha256` and `admission_pins_sha256` into the
  disabled policy, so the entrypoint can bind them by hash;
- **never writes the admission record**, an enabled policy, the Phase B policy
  or database credentials;
- if the admission record is already present, verifies its exact root:root
  `0644` single-link metadata, parent chain and SHA-256 before reporting
  `ADMISSION_RECORD=EXACT`; a tampered, foreign, symlinked or multi-link
  record fails with `admission_record_untrusted`. An absent record reports
  `ADMISSION_RECORD=ABSENT` and the disabled install still succeeds;
- refuses any pre-existing or partial 2.1.22 target and never treats 2.1.4
  through 2.1.21 paths as conflicts.

The profile is written disabled with `bootstrap_policy_sha256` and
`phase_b_policy_sha256` null.

## Version coexistence

| Path | State |
| --- | --- |
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.21/` | predecessor, byte-identical, untouched |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.21.json` | predecessor, disabled, untouched |
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.22/` | new helper, disabled |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.22.json` | new policy, disabled |
| `/var/lib/wpcaregrid-deploy/production-helper-inbox/2.1.22/` | transient only |

A failure to install 2.1.22 leaves 2.1.21 and every earlier helper in place.
Removing 2.1.22 means restoring 2.1.21 as the installed disabled helper; it does
not delete 2.1.12, 2.1.20 or any other history.

## Install sequence (disabled first)

Stage the nine exact transfer sources under
`/home/deploy/.private/wpcg-production-helper-2.1.22/`, each `0600`:

```sh
set -euo pipefail
D=/home/deploy/.private/wpcg-production-helper-2.1.22
# copy from the reviewed tree, then:
chmod 0600 "$D"/*
ls -1 "$D"
```

Expected names:

```text
wpcaregrid-deploy-production-priv-2_1_22.py
deployment_backend_v2_1_22.py
deployment_transaction_v2_1_22.py
deployment_environment_contract_2_1_22.py
release_review_policy_v3_1.py
production_deploy_controller_2_1_22.py
netlink-deny-x86_64.bpf
confinement_admission.py
PINS.json
```

`confinement_admission.py` is the exact
`deploy/php-fpm-confinement/production-admission/1.0.0/admission.py`;
`PINS.json` is the exact `.../1.0.0/PINS.json`. Do not rename, edit or
regenerate either file. The 1.0.31 and 1.0.30 package trees stay staged
root-owned at `/usr/local/libexec/wpcaregrid-php-fpm-confinement/{1.0.31,1.0.30}`;
copy them with `cp -a` / `rsync -aH` so the pinned modes and tree hashes are
preserved. `verify_package()` hashes both trees before the consumer can run.

The admission record must already be installed and checked (see
[`docs/PRODUCTION_CONFINEMENT_ACTIVATION_1_0_0.md`](PRODUCTION_CONFINEMENT_ACTIVATION_1_0_0.md)
step 4). This installer does not install it.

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
state. Do not proceed if any 2.1.22 target exists with different bytes.

## Enabling path (separately approved schema-2 policy)

The installer never enables the profile. After the record is `EXACT`, the
1.0.31 cutover is installed and verified, and 2.1.22 is installed disabled and
`NO_OP`, the Owner root console may write **one** enabled policy at
`/etc/wpcaregrid-deploy/profiles/production-v2.1.22.json` (root:root `0644`).
The exact schema is `deployment_environment_contract_2_1_22.py`; the following
template marks every value the root console must supply from measured host
state:

```json
{
  "schema": 2,
  "profile": "production",
  "enabled": true,
  "app_root": "/var/www/wpcaregrid-production",
  "application_link": "/var/www/wpcaregrid-production/current",
  "release_root": "/var/www/wpcaregrid-production/releases",
  "incoming_root": "/var/lib/wpcaregrid-deploy/production/incoming",
  "inbox_root": "/var/lib/wpcaregrid-deploy/production/inbox",
  "state_root": "/var/lib/wpcaregrid-deploy/production/state",
  "backup_root": "/var/lib/wpcaregrid-deploy/production/database-backups",
  "shared_env_file": "/var/lib/wpcaregrid-deploy/production/shared/.env",
  "shared_storage_root": "/var/lib/wpcaregrid-deploy/production/shared/storage",
  "shared_vendor_root": "/var/lib/wpcaregrid-deploy/production/shared/vendor",
  "database": "wpcg_prod_main",
  "database_host": "127.0.0.1",
  "database_port": 3308,
  "database_socket": "/run/mysqld/wpcaregrid-production.sock",
  "database_server_uuid_sha256": "<MEASURED production instance UUID SHA-256>",
  "isolated_database": "wpcg_prod_restore_main",
  "isolated_database_host": "127.0.0.1",
  "isolated_database_port": 3309,
  "isolated_database_uuid_sha256": "<MEASURED restore instance UUID SHA-256>",
  "host": "wpcaregrid.com",
  "mysql_version": "8.4",
  "deploy_user": "deploy",
  "deploy_uid": <MEASURED deploy UID>,
  "php_version": "8.5",
  "php_fpm_socket": "/run/php/wpcaregrid-production-php8.5-fpm.sock",
  "php_fpm_unit": "wpcaregrid-production-php8.5-fpm.service",
  "php_fpm_uid": 33,
  "php_fpm_gid": 33,
  "worker_programs": ["wpcaregrid-production-<worker>", "wpcaregrid-production-<backup-worker>"],
  "scheduler_unit": "wpcaregrid-production-scheduler.timer",
  "maintenance_marker": "/var/lib/wpcaregrid-deploy/production/state/maintenance",
  "worker_fence_marker": "/var/lib/wpcaregrid-deploy/production/state/workers-disabled",
  "scheduler_fence_marker": "/var/lib/wpcaregrid-deploy/production/state/scheduler-paused",
  "privileged_invocation": "root-console-direct",
  "entrypoint_sha256": "20807f4bea578f2656fea2a0dc8fc540fd69982a1ef0003301f86bc969b6cf6d",
  "backend_sha256": "cfe6a616359130c3ef877ae1ca0fc988fe6474687d48d85bc8fb1b7b62d34ed5",
  "transaction_module_sha256": "180635442211984e707f1bdcde4157dfe9b4b8fc7ec1f7aad76f0693d73c6ac4",
  "environment_contract_sha256": "b66b5368999b6833c5c8f536a0b94a8c0a93eaec5f5115eb665ebae4de7000ae",
  "release_review_policy_sha256": "5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f",
  "admission_module_sha256": "058e6a7c6ae81e8721e4a3d434d86c42e8603e45fd6cbed2d4d2068d814abb62",
  "admission_pins_sha256": "066715b1611772299fc2d46a01996529698a4213ae9f2366bea6db69f1e3182b",
  "helper_artifact_sha256": "73e7bcb9d260d78bab0aba113a9d5ba4a98d3463d71662b0287b6804dd357214",
  "phase_b_policy_sha256": "<SEPARATELY APPROVED Phase B policy SHA-256>",
  "bootstrap_policy_sha256": null,
  "operations": ["bootstrap-deploy", "bootstrap-plan", "authorize", "deploy", "preflight", "stage", "verify-install"],
  "php_fpm_confinement": "<exact schema-3 binding from contract.confinement_binding()>"
}
```

Notes:

* `php_fpm_confinement` must be the exact canonical schema-3 object emitted by
  the installed contract (`contract.confinement_binding()`), including the
  1.0.31 package, the 1.0.30 `service_source`, all ten file hashes, the two
  service roles, the three transient roles and the seccomp block. Copy it
  from the installed helper's own `confinement_binding()`; do not hand-write
  it. This read-only command prints the exact object:

  ```sh
  /usr/bin/python3 -I -B -c '
  import importlib.util, json
  path="/usr/local/libexec/wpcaregrid-deploy/production/2.1.22/deployment_environment_contract_2_1_22.py"
  spec=importlib.util.spec_from_file_location("wpcg_contract", path)
  module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
  print(json.dumps(module.confinement_binding(), sort_keys=True, separators=(",", ":")))'
  ```

  `confinement_binding()` is pure policy; it does not read the admission record
  or enable anything.

* Write the completed policy only with a root-owned no-overwrite install, then
  run the read-only `verify-install` above:

  ```sh
  /usr/bin/install -o root -g root -m 0644 -- /root/production-v2.1.22.json \
    /etc/wpcaregrid-deploy/profiles/production-v2.1.22.json
  ```
* `phase_b_policy_sha256` is required by the entrypoint. It is a separate
  approval; the installer refuses a Phase B policy file at install time, so
  this pin must come from an independently reviewed Phase B policy artifact.
  The bootstrap pin stays null until a separate bootstrap approval exists.
* The `php_fpm_uid`/`php_fpm_gid` are exactly 33/33. Any other identity is
  refused with `production_php_fpm_identity_must_be_shared_www_data`.
* The worker names and scheduler unit must match the measured Supervisor and
  systemd units; the fence markers must contain exactly
  `schema=1;profile=production;workers=disabled\n` and
  `schema=1;profile=production;scheduler=paused\n`.

Before the policy is accepted, the helper re-verifies every hash above, then
binds the admission consumer. An enabled policy with a missing, stale,
tampered, relocated or foreign record is refused. The first observable check
without side effects is:

```sh
ENTRY=/usr/local/libexec/wpcaregrid-deploy/production/2.1.22/wpcaregrid-deploy-production-priv
/usr/bin/env -i "$ENTRY" verify-install
```

Expected `PASS`, `helper_version: 2.1.22`. A refusal is a HOLD, never a retry
with a weaker record.

## Rollback

1. Restore the disabled schema-2 policy for 2.1.22 (or remove the enabled
   policy) and verify `verify-install` refuses the enabled policy.
2. Run the 2.1.22 installer `--verify`; expect `INSTALL=NO_OP`,
   `PRODUCTION_PROFILE=DISABLED`.
3. Remove the admission record **only** when its SHA-256 is still exactly
   `3f8992e5b581202540692495cd53852301a672a4d6edaaab556cff8056e92434`.
   Never remove a foreign or replaced record.
4. Restore 2.1.21 as the installed disabled helper if 2.1.22 must be removed.
   Do not delete 2.1.12/2.1.20 history.
5. Re-check: no production CLI process, no route change, no DB change, no
   worker/scheduler unfenced, no leftover admission/helper inbox.

## Tests

`scripts/tests/production-helper-2-1-22-*` cover:

- manifest, helper artifact, docs pin table and every exact source hash;
- the exact 1.0.0 admission module, pins and record hashes in the manifest,
  installer, entrypoint, controller and environment contract;
- no boolean consumption constant and a required binding before any enabled
  policy;
- internal `load_pins()` (not a caller mapping), package verification before
  the record/host check, and the exact consumption object;
- missing, stale, tampered, non-root, symlinked and multi-link record
  refusals, plus window/host/DB refusal code preservation;
- installer transfer of the exact module/pins, no record/policy write, and
  `ABSENT`/`EXACT`/untrusted record states;
- the 1.0.31 package/service/seccomp pins and the literal setpriv seccomp
  chain;
- the unchanged first-install pipeline, bootstrap admission, review
  regressions and Phase 2B isolated rehearsal;
- byte-immutability of 1.0.30, 1.0.31, the 1.0.0 admission package, the 2.1.21
  manifest and every 2.1.20/2.1.21 helper source.

These are source tests. They are **not** host acceptance, AppArmor load,
composite acceptance or a production deployment.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_22.py` | `20807f4bea578f2656fea2a0dc8fc540fd69982a1ef0003301f86bc969b6cf6d` |
| `scripts/deployment_backend_v2_1_22.py` | `cfe6a616359130c3ef877ae1ca0fc988fe6474687d48d85bc8fb1b7b62d34ed5` |
| `scripts/deployment_transaction_v2_1_22.py` | `180635442211984e707f1bdcde4157dfe9b4b8fc7ec1f7aad76f0693d73c6ac4` |
| `scripts/deployment_environment_contract_2_1_22.py` | `b66b5368999b6833c5c8f536a0b94a8c0a93eaec5f5115eb665ebae4de7000ae` |
| `scripts/release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `scripts/production_deploy_controller_2_1_22.py` | `75bc7d29e8c0d775f74165cf9dbf005896c02112adde8b7d1beed3f206077dd4` |
| `scripts/install_production_helper_2_1_22.py` | `955879a5b9f55cadeabaf2e96e4104a26ce6ca4eff7af61f36ccb67cc9357765` |
| `deploy/php-fpm-confinement/production-admission/1.0.0/admission.py` | `058e6a7c6ae81e8721e4a3d434d86c42e8603e45fd6cbed2d4d2068d814abb62` |
| `deploy/php-fpm-confinement/production-admission/1.0.0/PINS.json` | `066715b1611772299fc2d46a01996529698a4213ae9f2366bea6db69f1e3182b` |
| `deploy/php-fpm-confinement/production-admission/1.0.0/ADMISSION.json` | `3f8992e5b581202540692495cd53852301a672a4d6edaaab556cff8056e92434` |
| `helper artifact digest` | `73e7bcb9d260d78bab0aba113a9d5ba4a98d3463d71662b0287b6804dd357214` |

Confinement binding digest:
`a56c38bbc005230a92d7522cd9eb1a7d155b21e9f3f22a083e66749314f0c700`.
