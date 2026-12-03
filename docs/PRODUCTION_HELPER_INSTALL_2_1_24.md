# Production helper 2.1.24 — measured Phase 2B runtime defect successor

Helper **2.1.24** is the successor of 2.1.23 (which stays byte-identical,
installed alongside). It keeps the exact 1.0.31 security profiles, the four
1.0.30 service files, the pinned AF_NETLINK seccomp filter, the schema-2
production identity contract, the pinned 1.0.1 admission consumer and the
unchanged 2.1.23 install model. Three measured runtime defects are fixed:

1. **Phase B policy loader.** 2.1.23 evaluated
   `set(policy) in {keys, keys | {'restore_socket'}}`. The accepted-key test
   embedded a `set` in another `set`, so every load raised
   `TypeError: unhashable type: 'set'` before any host read. 2.1.24 compares
   `frozenset(policy)` against the two explicit accepted key sets. A valid
   policy loads; a differing key set is refused with
   `phase_b_policy_contract_invalid`; no policy can reach a database call
   through a Python type error.
2. **Transaction definer drop order.** The 2.1.23 helper dropped the
   transaction-scoped definer while the rehearsal schema still contained the
   six triggers that name it. MySQL 8.4.13 refused with
   `ERROR 4006 ... referenced as a definer account in a trigger`, so cleanup
   always failed. 2.1.24 removes the two disposable schemas first and only
   then releases the account. After the guarded pair, `SUPER` and every schema
   grant are immediately revoked and the account is locked; it keeps only
   `USAGE` until the end-of-run schema cleanup drops it. A failed schema drop
   leaves the account untouched and the durable journal unverified, so the
   next run retries from the pre-restore cleanup and never continues past an
   unresolved elevated account.
3. **Trigger-bearing isolated restore.** A dump taken from a target that
   already contains the six definer-bound triggers cannot be imported by the
   ordinary isolated credential: MySQL returns
   `ERROR 1419 ... You do not have the SUPER privilege and binary logging is
   enabled`. 2.1.24 routes that import through the already reviewed isolated
   rehearsal administrator, exactly as the bootstrap path does: a locked
   stand-in with the exact production definer `user@host` is created for the
   import only, the import uses the administrator over the exact isolated
   socket, and the stand-in is dropped after the disposable schemas are gone.
   The isolated credential never receives `SUPER`, the production target
   identity is never used for the import, and
   `log_bin_trust_function_creators` stays `OFF`.

There is no boolean consumption flag. No environment variable, policy field,
receipt or caller-supplied pins mapping can replace the pinned consumer.

## Consumer pin chain

Unchanged from 2.1.23. The entrypoint reads the installed
`confinement_admission.py` and `PINS.json` through its root-owned `O_NOFOLLOW`
reader, verifies both SHA-256 values before executing a byte, and binds the
module once. The environment contract then:

1. forces the module's own `load_pins()`;
2. verifies the 1.0.31 source tree and 1.0.30 service tree with
   `verify_package()` **before** any record or host read;
3. calls `pinned_admit_record()` with the three compiled digests;
4. requires the exact consumption object.

Admission **1.0.1** is unchanged: it hashes the raw `/etc/machine-id` bytes
(trailing newline included), declares
`machine_id_hash_algorithm: sha256-raw-bytes`, and never accepts the
stripped-digest alternate. The 1.0.0 package and its evidence stay unchanged
and installed for audit.

## Version coexistence

| Path | State |
| --- | --- |
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.23/` | predecessor, byte-identical, untouched |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.23.json` | predecessor, disabled, untouched |
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.24/` | new helper, disabled |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.24.json` | new policy, disabled |
| `/var/lib/wpcaregrid-deploy/production-helper-inbox/2.1.24/` | transient only |
| `/etc/wpcaregrid-deploy/production-confinement-admission-1.0.1.json` | unchanged record, never written by the installer |

## Install sequence (disabled first)

Stage the nine exact transfer sources under
`/home/deploy/.private/wpcg-production-helper-2.1.24/`, each `0600`:

```text
wpcaregrid-deploy-production-priv-2_1_24.py
deployment_backend_v2_1_24.py
deployment_transaction_v2_1_24.py
deployment_environment_contract_2_1_24.py
release_review_policy_v3_1.py
production_deploy_controller_2_1_24.py
netlink-deny-x86_64.bpf
confinement_admission.py
PINS.json
```

`confinement_admission.py` and `PINS.json` are the exact
`deploy/php-fpm-confinement/production-admission/1.0.1` files. Do not rename,
edit or regenerate them. The 1.0.31/1.0.30 package trees stay staged root-owned
at `/usr/local/libexec/wpcaregrid-php-fpm-confinement/{1.0.31,1.0.30}`.

The 1.0.1 admission record must already be installed and checked (see
[`docs/PRODUCTION_CONFINEMENT_ACTIVATION_1_0_1.md`](PRODUCTION_CONFINEMENT_ACTIVATION_1_0_1.md)).
This installer does not write it.

```sh
set -eu
src=/home/deploy/.private/wpcg-production-helper-installer-2.1.24/install_production_helper_2_1_24.py
expected=3a0d9134f52495e13580325b39f06ebc2405647328074b4752f6c20ca85c2dab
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

`seccomp_filter_state` in the JSON receipt is `ABSENT` when this run published
the filter and `EXACT` when an exact predecessor filter was found and left
untouched. A second run with `--verify` must be `INSTALL=NO_OP` with the same
admission state and the same filter inode. Do not proceed if any 2.1.24 target
exists with different bytes.

## Shared BPF rules

Unchanged from 2.1.23. The installer classifies
`/usr/lib/wpcaregrid/seccomp/netlink-deny-x86_64.bpf` before any mutation:

| Observed state | Action |
| --- | --- |
| absent | publish the pinned 88-byte filter `0644`, then read it back by inode/hash |
| exact regular file, root:root `0644`, one link, trusted parents, pinned SHA-256 | coexist; never publish, rename, move or replace |
| any other bytes, metadata, symlink, hardlink or location | refuse `seccomp_filter_foreign` |

A failed run rolls back only the files and directories that run created. A
pre-existing exact filter is never part of the rollback set.

## Phase 2B behaviour differences

- The policy loader is exercised by the shipped test with the actual loader
  function and root-owned policy/credential files, not only with mocks.
- The transaction definer is revoked and locked immediately after the pair and
  dropped only after both disposable schemas are gone. Failure to drop the
  schemas stops the release and leaves the journal for a retry; no elevated
  account is reported clean without observed absence.
- A trigger-bearing restore requires the `rehearsal_admin` credential in the
  root-owned credentials file and the exact
  `/run/mysqld/wpcaregrid-production-restore.sock` socket. Before the import,
  the administrator identity is verified as `username@localhost` on that
  socket and its own `SHOW GRANTS FOR CURRENT_USER()` must prove `SUPER` (or
  `ALL PRIVILEGES`) plus `SET_ANY_DEFINER`. The production target credential is
  never used and the isolated credential is never elevated.
- The DBA-handoff resume path is now covered end to end by
  `production-helper-2-1-24-dba-handoff-resume-test.py`. With the real durable
  transaction journal and the real root-receipt consumer, a resume after a
  successful handoff re-rehearses from the **pinned pre-handoff backup** (not a
  post-handoff backup), applies only the remaining migrations once, never runs
  the pair through the application loop, and is idempotent on replay. A missing,
  unprotected, foreign-transaction or inventory-mismatching receipt holds without
  any target mutation. This synthetic state model is not a substitute for the
  confined host rehearsal.

## Enabling and rollback

Enabling still requires a separately approved enabled schema-2 policy at
`/etc/wpcaregrid-deploy/profiles/production-v2.1.24.json` with the exact
`admission_module_sha256`, `admission_pins_sha256`, `helper_artifact_sha256`
and `php_fpm_confinement` values from the 2.1.24 contract. The installer never
writes an enabled policy, a Phase B policy, database credentials or a route.

Rollback is the reverse of install:

1. restore the disabled 2.1.24 policy and verify the refusal;
2. run `install_production_helper_2_1_24.py --verify`; expect `NO_OP`;
3. remove the 1.0.1 record only when its SHA-256 is still exactly
   `8ce3ba47eb1e6912dca206ed1f08f6907ab906a20fdda39a772ed8b5c21bfb06`;
4. keep the 1.0.0 record and every predecessor helper untouched;
5. the pre-existing shared BPF is left exactly where it was.

## Tests

`scripts/tests/production-helper-2-1-24-*` cover:

- manifest, artifact digest, docs pin table and every exact source hash;
- 1.0.1 module/pins/record crosschecks across the manifest, installer,
  entrypoint, controller and environment contract;
- refusal of a 1.0.0 version/path pin and of any non-`sha256-raw-bytes`
  algorithm;
- the actual policy loader with valid root-owned files, and with corrupt,
  reordered, duplicated and contract-invalid policies;
- the real MySQL 8.4.13/8.4.11 cleanup order: the old `DROP USER` order is
  proven to fail with 4006, the shipped order succeeds, a failed schema drop
  leaves the account in place, and the retry drops it;
- the real MySQL trigger-bearing restore: the isolated credential is proven to
  fail with 1419, the reviewed administrator with a locked stand-in succeeds,
  and any other credential or socket is refused;
- exact-preexisting-BPF coexistence with an unchanged inode, foreign-byte,
  wrong-mode and symlink refusal, and rollback that removes only created inodes;
- the backend DBA-handoff pause/resume state chain: pinned pre-handoff backup,
  real root receipt consumption, remaining migrations exactly once, no target
  pair from the application loop, and idempotent replay;
- byte-preservation of the 2.1.23 sources and both admission packages.

The MySQL tests run in CI against disposable MySQL 8.4 services. They are not
host acceptance, AppArmor load, composite acceptance or a production
deployment.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_24.py` | `a521905034b9e911f9beb4ba207a7fac4000c2edcdb4b7568e24fff629cdae7a` |
| `scripts/deployment_backend_v2_1_24.py` | `f44e16a41c729ee49e61f150dc7e51ef0f9d79c14c00524bcb226d1ee0e46ea6` |
| `scripts/deployment_transaction_v2_1_24.py` | `3525937648c6afeff6eab716177de09403b14515dc511c0d99c26c03a0ad55b4` |
| `scripts/deployment_environment_contract_2_1_24.py` | `d91f247152a23248af1715e1f77e792dd37d3f0f23592fdb10d185b1192185a8` |
| `scripts/release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `scripts/production_deploy_controller_2_1_24.py` | `a3b3b93639ec0c747b55c7dc010ad7f0456d43949f373eb00464f32beaacc66b` |
| `scripts/install_production_helper_2_1_24.py` | `3a0d9134f52495e13580325b39f06ebc2405647328074b4752f6c20ca85c2dab` |
| `deploy/php-fpm-confinement/production-admission/1.0.1/admission.py` | `7f7f9304e7a6c792b252b315e9d5212f99137ab18b58262a3743d70b1bb65895` |
| `deploy/php-fpm-confinement/production-admission/1.0.1/PINS.json` | `97e1eb660dabaa8e44d2efea9066440a0ea05e94186ae5a8b726bd6d180bfbe2` |
| `deploy/php-fpm-confinement/production-admission/1.0.1/ADMISSION.json` | `8ce3ba47eb1e6912dca206ed1f08f6907ab906a20fdda39a772ed8b5c21bfb06` |
| `helper artifact digest` | `3f610b1dbce8da07f7b5f90402a199051f74e671d2ebbfec4caff146a8f0f5cf` |

Confinement binding digest:
`a56c38bbc005230a92d7522cd9eb1a7d155b21e9f3f22a083e66749314f0c700`.
