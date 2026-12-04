# Production helper 2.1.23 — admission 1.0.1 and shared-BPF coexistence

Helper **2.1.23** is the successor of 2.1.22 (which stays byte-identical,
installed alongside). It keeps the exact 1.0.31 security profiles, the four
1.0.30 service files, the pinned AF_NETLINK seccomp filter, the schema-2
production identity contract and the pinned admission-consumer model. Two
changes are new:

1. **Admission 1.0.1.** 2.1.23 binds
   `deploy/php-fpm-confinement/production-admission/1.0.1` and
   `/etc/wpcaregrid-deploy/production-confinement-admission-1.0.1.json`. 1.0.1
   hashes the **raw** `/etc/machine-id` bytes (trailing newline included) and
   declares `machine_id_hash_algorithm: sha256-raw-bytes`. It never accepts the
   stripped-digest alternate that made 1.0.0 unusable on the measured host. The
   1.0.0 package and its evidence stay unchanged and installed for audit.
2. **Exact shared-BPF coexistence.** A clean 2.1.23 install no longer treats the
   exact filter installed by 2.1.21 as a partial 2.1.23 target. An exact
   root:root `0644`, single-link filter with the pinned bytes is left in place
   with its inode untouched; the installer verifies it before and after. A
   foreign byte, mode, owner, symlink, hardlink or unknown inode is refused with
   `seccomp_filter_foreign` and is never moved, overwritten or deleted. Rollback
   never removes a filter this run did not create.

There is no boolean consumption flag. No environment variable, policy field,
receipt or caller-supplied pins mapping can replace the pinned consumer.

## Consumer pin chain

The entrypoint reads the installed `confinement_admission.py` and `PINS.json`
through its root-owned `O_NOFOLLOW` reader, verifies both SHA-256 values before
executing a byte, and binds the module once. The environment contract then:

1. forces the module's own `load_pins()`;
2. verifies the 1.0.31 source tree and 1.0.30 service tree with
   `verify_package()` **before** any record or host read;
3. calls `pinned_admit_record()` with the three compiled digests;
4. requires the exact consumption object.

The 1.0.1 host check hashes `/etc/machine-id` exactly as read. A pin computed
after `.strip()` is refused with `host_machine_id_mismatch`; a PINS file that
declares any other algorithm is refused with `pins_host_hash_algorithm_invalid`.
Hostname, architecture, kernel and the bounded activation window are still
checked independently.

## Version coexistence

| Path | State |
| --- | --- |
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.22/` | predecessor, byte-identical, untouched |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.22.json` | predecessor, disabled, untouched |
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.23/` | new helper, disabled |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.23.json` | new policy, disabled |
| `/var/lib/wpcaregrid-deploy/production-helper-inbox/2.1.23/` | transient only |
| `/etc/wpcaregrid-deploy/production-confinement-admission-1.0.1.json` | new record, never written by the installer |

## Install sequence (disabled first)

Stage the nine exact transfer sources under
`/home/deploy/.private/wpcg-production-helper-2.1.23/`, each `0600`:

```text
wpcaregrid-deploy-production-priv-2_1_23.py
deployment_backend_v2_1_23.py
deployment_transaction_v2_1_23.py
deployment_environment_contract_2_1_23.py
release_review_policy_v3_1.py
production_deploy_controller_2_1_23.py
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
src=/home/deploy/.private/wpcg-production-helper-installer-2.1.23/install_production_helper_2_1_23.py
expected=25d99deb9689b9aab7eca4a7f103d03971ddf34c455032e98755058474537d38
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
admission state and the same filter inode. Do not proceed if any 2.1.23 target
exists with different bytes.

## Shared BPF rules

The installer classifies `/usr/lib/wpcaregrid/seccomp/netlink-deny-x86_64.bpf`
before any mutation:

| Observed state | Action |
| --- | --- |
| absent | publish the pinned 88-byte filter `0644`, then read it back by inode/hash |
| exact regular file, root:root `0644`, one link, trusted parents, pinned SHA-256 | coexist; never publish, rename, move or replace |
| any other bytes, metadata, symlink, hardlink or location | refuse `seccomp_filter_foreign` |

A failed run rolls back only the files and directories that run created. A
pre-existing exact filter is never part of the rollback set. This removes the
2.1.22 workaround that temporarily relocated the shared filter.

## Enabling and rollback

Enabling still requires a separately approved enabled schema-2 policy at
`/etc/wpcaregrid-deploy/profiles/production-v2.1.23.json` with the exact
`admission_module_sha256`, `admission_pins_sha256`, `helper_artifact_sha256`
and `php_fpm_confinement` values from the 2.1.23 contract. The installer never
writes an enabled policy, a Phase B policy, database credentials or a route.

Rollback is the reverse of install:

1. restore the disabled 2.1.23 policy and verify the refusal;
2. run `install_production_helper_2_1_23.py --verify`; expect `NO_OP`;
3. remove the 1.0.1 record only when its SHA-256 is still exactly
   `8ce3ba47eb1e6912dca206ed1f08f6907ab906a20fdda39a772ed8b5c21bfb06`;
4. keep the 1.0.0 record and every predecessor helper untouched;
5. the pre-existing shared BPF is left exactly where it was.

## Tests

`scripts/tests/production-helper-2-1-23-*` cover:

- manifest, artifact digest, docs pin table and every exact source hash;
- 1.0.1 module/pins/record crosschecks across the manifest, installer,
  entrypoint, controller and environment contract;
- refusal of a 1.0.0 version/path pin and of any non-`sha256-raw-bytes`
  algorithm;
- exact-preexisting-BPF coexistence with an unchanged inode, foreign-byte,
  wrong-mode and symlink refusal, and rollback that removes only created inodes;
- byte-preservation of the 2.1.22 sources and the 1.0.0 admission package.

These are source tests. They are not host acceptance, AppArmor load, composite
acceptance or a production deployment.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_23.py` | `ee743f6a90145db927a16f325a536b66415f78e53ddc13e04b60c877c87061ad` |
| `scripts/deployment_backend_v2_1_23.py` | `30a49a1a8d01cd9d726cecdf1f441c0eb0f6df8f581bdbd73a30e33750a2eaf3` |
| `scripts/deployment_transaction_v2_1_23.py` | `b8141628af4fcd9c1ad696134943285c500fc852bc7da307efcf2b222f8b8b57` |
| `scripts/deployment_environment_contract_2_1_23.py` | `691b4873b223e4383151ab913e02038ac0feabe70752c551d9699141ffb12b07` |
| `scripts/release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `scripts/production_deploy_controller_2_1_23.py` | `0e94b8f61e927fa8e599f1c194f9ead1a8986e9d737145086b2742ec3e419f02` |
| `scripts/install_production_helper_2_1_23.py` | `25d99deb9689b9aab7eca4a7f103d03971ddf34c455032e98755058474537d38` |
| `deploy/php-fpm-confinement/production-admission/1.0.1/admission.py` | `7f7f9304e7a6c792b252b315e9d5212f99137ab18b58262a3743d70b1bb65895` |
| `deploy/php-fpm-confinement/production-admission/1.0.1/PINS.json` | `97e1eb660dabaa8e44d2efea9066440a0ea05e94186ae5a8b726bd6d180bfbe2` |
| `deploy/php-fpm-confinement/production-admission/1.0.1/ADMISSION.json` | `8ce3ba47eb1e6912dca206ed1f08f6907ab906a20fdda39a772ed8b5c21bfb06` |
| `helper artifact digest` | `f2899c054d168367e8dad1116eac2f804185e7a941bc46fa828b7c6d3a6c2d75` |

Confinement binding digest:
`a56c38bbc005230a92d7522cd9eb1a7d155b21e9f3f22a083e66749314f0c700`.
