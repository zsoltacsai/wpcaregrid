# Production helper 2.1.27 — fresh 1.0.2 post-upgrade admission

Helper **2.1.27** is the successor of 2.1.26 (which stays byte-identical,
installed alongside). It keeps the exact 1.0.31 security profiles, the four
1.0.30 service files, the pinned AF_NETLINK seccomp filter, the schema-2
production identity contract, the V3.2 release-review policy, the 2.1.25 CI
evidence-association and bootstrap-fence fixes, and every 2.1.25 Phase 2B
runtime fix.

2.1.27 changes only the pinned admission consumer:

* `confinement_admission.py` and `PINS.json` are the new 1.0.2 files
  (`c74c20a7…` / `447841db…`), installed as exact root:root `0644` siblings;
* the environment contract compiles the three exact digests (record file
  `f44af3c2…`, record digest `9ad4b965…`, evidence
  `232455c2…`), plus module/pins, and re-checks the fresh kernel, run id,
  source git/archive and verified supplemental host identity before execution;
* the installer, controller, manifest and docs pin the same bytes;
* 1.0.1 and 1.0.0 remain installed and are **never** accepted by 2.1.27.

There is no boolean consumption flag and no environment variable, policy
field, receipt or caller-supplied pin that can replace the pinned consumer.

## What changed in the admission, and why

The production host was upgraded to kernel `7.0.0-44-generic` after 18 package
upgrades. The 1.0.1 proof was measured on `7.0.0-43-generic`; re-using it would
be false. 1.0.2 binds a genuinely fresh post-upgrade composite measurement:

| Dimension | Value |
| --- | --- |
| Evidence canonical | `232455c28db44b8bc5b00b617f312f9834e9397ee8e1b15ed3bf3d29ece6d6df` |
| Run id | `50c77fd0b29e54b26e13e3880c46a83bfc75b0b2e4af433be59ec9823b9727b5` |
| Source git | `a54589b3fb11396fe997d7b3a7ff1dda66ca6030` |
| Source archive | `a644afd15fbff00ba1ebeef8b03224345f67f6a6c65ac85e6b566e5ab24ef9af` |
| Kernel | `7.0.0-44-generic` |
| Confinement package | 1.0.31, tree `399c1f48…`, unchanged |
| Service source | 1.0.30, tree `9ea566b6…`, unchanged |
| AF_NETLINK filter | `22672391…411f2528816` (unchanged) |
| DB anchor | `a2e22746…` (unchanged) |
| Host identity supplement | `1ec306649cbd7b3e0f61c283a69335453863bd38db9125e997fd4802308a3ccf` |
| Raw root transport | `ba77a087757614810519a494fdbe076218b8f86416662b71c1fdcab1c43fcf36` |

The independent reviewer noted that the immutable 193-member bundle does not
embed a fresh host identity. The bundle is **not** modified. 1.0.2 binds a
separate durable root-console receipt measured after the run: hostname
`stg1.wpcaregrid.com`, raw machine-id SHA-256
`23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310`, `x86_64`,
kernel `7.0.0-44-generic`, boot
`f72704ef-837d-4882-ba1e-3099e32988a2` (the same boot as the plan) and
`observed_at 2026-12-03T16:34:18.232695+00:00`. The live `--host-check` is
still required at consumption.

## Wrapper exit status — recorded, not hidden

The measurement wrapper truthfully exited **2**. This is not a PASS claim and
no exit 0 is fabricated:

* core collector `0` (`COMPOSITE_SECURITY_ACCEPTANCE_PASS`);
* canary revert `0`;
* inert-fixture revert `0`;
* the outer shell inherited `errexit` and exited `2` at the expected
  post-revert fixture-absence check (`rc 2`, fixtures absent).

Independent `final-health.json` proves all five required units active, zero
frozen cgroups, zero lost audit records, absent runtime fixtures, the same
pinned BPF filter and the existing root `0600` single-link credential
(metadata only, never read). 1.0.2 records that limitation and still enforces
the manifest inventory, canonical evidence, row verifier, cleanup, seccomp,
database anchor and host identity checks. No cleanup receipt is fabricated.

The independent evidence review was provided separately and is recorded as
passed by the Owner review channel. This does **not** constitute an Owner
exact-digest approval.

## Review ledger remains mandatory

2.1.27 keeps `release_review_policy_v3_2.py` (`59ec5f10…`) and the exact V3.2
rules. A real release still requires the two separately recorded AI-agent
verdicts and their report artifacts for the exact PR head. No ledger comment
is filtered, skipped, rewritten or deleted.

## Consumer pin chain

The entrypoint reads the installed `confinement_admission.py` and `PINS.json`
through its root-owned `O_NOFOLLOW` reader, verifies both SHA-256 values before
executing a byte, and binds the module once. The environment contract then
forces the module's own `load_pins()`, verifies the 1.0.31/1.0.30 package
trees, checks the fresh 1.0.2 kernel/source/supplement pins, calls
`pinned_admit_record()` with the three compiled digests, and requires the exact
consumption object. 1.0.1 and 1.0.0 refuse.

## Version coexistence

| Path | State |
| --- | --- |
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.26/` | predecessor, byte-identical, untouched |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.26.json` | predecessor, disabled, untouched |
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.27/` | new helper, disabled |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.27.json` | new policy, disabled |
| `/var/lib/wpcaregrid-deploy/production-helper-inbox/2.1.27/` | transient only |
| `/etc/wpcaregrid-deploy/production-confinement-admission-1.0.2.json` | new record, never written by the installer |
| `/etc/wpcaregrid-deploy/production-confinement-admission-1.0.1.json` | unchanged record, never written by the installer |

## Install sequence (disabled first)

Stage the nine exact transfer sources under
`/home/deploy/.private/wpcg-production-helper-2.1.27/`, each `0600`:

```text
wpcaregrid-deploy-production-priv-2_1_27.py
deployment_backend_v2_1_27.py
deployment_transaction_v2_1_27.py
deployment_environment_contract_2_1_27.py
release_review_policy_v3_2.py
production_deploy_controller_2_1_27.py
netlink-deny-x86_64.bpf
confinement_admission.py
PINS.json
```

`confinement_admission.py` and `PINS.json` are the exact
`deploy/php-fpm-confinement/production-admission/1.0.2` files. Do not rename,
edit or regenerate them.

```sh
set -eu
src=/home/deploy/.private/wpcg-production-helper-installer-2.1.27/install_production_helper_2_1_27.py
expected=c1a1e30c84757a8657026c9f823e8a3901ffce4e02fc89db09d901526dd4d557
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

## Existing Phase B credential coexistence

Unchanged from 2.1.26. An exact existing credential is preserved in place only
when the path, owner/mode/link count, size and trusted parent chain are exact,
any present Phase B policy is disabled and names the same path, and any pinned
`credentials_sha256` matches. The credential bytes are never copied, moved,
renamed, deleted or printed; only the disabled-policy digest check may read
them. An enabled policy, relocation or metadata mismatch refuses.

## Bootstrap state-directory markers

Unchanged from 2.1.26. `_bootstrap_absent_baseline` accepts exactly
`deploy.lock` plus the three trusted fences (`maintenance`,
`workers-disabled`, `scheduler-paused`) with exact metadata/bytes and refuses
symlinks, hardlinks, foreign entries and byte mismatches. 2.1.27 never creates
or deletes a fence.

## Rebound application artifact (ed4159dd, helper 2.1.27 pins)

The exact `ed4159dd` application tree was repackaged deterministically as
`BOOTSTRAP_EMPTY_V1` with the new helper pins. Only the embedded manifest
`helper_version`/`helper_sha256` changed relative to the 2.1.26-pinned build;
all 3,078 files and the sorted 76-migration inventory are byte-identical.

| Item | Value |
| --- | --- |
| Application SHA | `ed4159dde1106ba725d90eb6a4887c77ccbf7a2b` |
| New artifact path | `/home/zsolt/.local/state/wpcaregrid/release-ed4159dd-2127/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar` |
| New artifact SHA-256 | `275d3829eaacf72348fda791d9de1682983e4bcce26ed61df3c8d881401871b1` |
| Size | 48,578,560 bytes |
| `files_sha256` | `f2c55ec7753a501c5f38e1628fc37476254d9890bbacf87a9acb49fbb10ff6f3` |
| Migration inventory SHA-256 | `a95a3eeff687cd7168810027f2456c3e6a245fdaeb5b50c8e7ba8062dc78d762` |
| Migrations | 76 |
| Embedded manifest SHA-256 | `46f6e9828db1d02c8eeb999baa6d4e8e770c0e213c6f9d609dceb86fa04b2b4d` |
| 2.1.26-pinned archive (retained, distinct) | `/tmp/opencode/wpcg-release-ed4159dd-2126/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar` |
| 2.1.26 artifact SHA-256 | `b2d7e524ca90437cf035f5df78857429322c95ab2e2174969d5f39f31431a1dd` |
| 2.1.25-pinned archive (retained, distinct) | `/tmp/opencode/wpcg-release-ed4159dd-2125/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar` |
| 2.1.25 artifact SHA-256 | `31ce6890eec87cafde291377d9d5ee7a3afbf7461034b4f2d9f32899d63dcdfb` |
| 2.1.24-pinned archive (retained, distinct) | `/tmp/opencode/wpcg-release-ed4159dd/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar` |
| 2.1.24 artifact SHA-256 | `ea40de0429ad5af50b5ef22b03ded6a12fc447507dc9612fa28164608184bd91` |

The artifact remains a local staging artifact, not an Owner exact-SHA approval,
not a V3 PASS and not a deployment authorization.

## Host sequence (root console, disabled-first)

This document is source preparation only. The exact host sequence is:

1. Stage the nine transfer sources and the installer under
   `/home/deploy/.private/wpcg-production-helper-2.1.27/` with `0600`
   ownership; stage the installer separately under
   `/home/deploy/.private/wpcg-production-helper-installer-2.1.27/`.
2. Verify the installer SHA-256 is exactly
   `c1a1e30c84757a8657026c9f823e8a3901ffce4e02fc89db09d901526dd4d557`, copy
   it to a root-owned `0700` temporary directory and run it with
   `/usr/bin/env -i /usr/bin/python3 -I`. Expect `INSTALL=PASS`,
   `PRODUCTION_PROFILE=DISABLED` and `ADMISSION_RECORD=ABSENT|EXACT`; a shared
   pre-existing exact BPF is preserved inode-for-inode.
3. Install the admission record as a root:root `0644`, one-link regular file
   at `/etc/wpcaregrid-deploy/production-confinement-admission-1.0.2.json`
   with SHA-256 exactly
   `f44af3c244a7e83f16c37b143a11c90f355b50f51027ec72065a276a02fc8f58`.
   Do not write it from an untrusted path.
4. Verify it on the host:

   ```sh
   /usr/bin/python3 -I -B \
     /usr/local/libexec/wpcaregrid-deploy/production/2.1.27/confinement_admission.py \
     check \
     --record /etc/wpcaregrid-deploy/production-confinement-admission-1.0.2.json \
     --host-check \
     --package /usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31 \
     --service-package /usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.30
   ```

   Also pass `--host-identity` / `--host-identity-receipt` when verifying the
   supplemental build receipt offline. A refusal prints
   `ADMISSION_REFUSED=<code>` and is a hard stop.
5. Run `production_deploy_controller_2_1_27.py preflight` and then
   `verify-install` from the root console. The profile stays disabled.
6. Only a separate explicit Owner enabling decision may replace the disabled
   `production-v2.1.27.json` with an enabled schema-2 policy that carries the
   exact 2.1.27 `helper_artifact_sha256` and the 1.0.2 admission digests.
   Nothing in this source change opens a route, starts a worker, changes the
   scheduler, writes the database or enables remediation.

## Enabling and rollback

Enabling still requires a separately approved enabled schema-2 policy at
`/etc/wpcaregrid-deploy/profiles/production-v2.1.27.json` with the exact
`admission_module_sha256`, `admission_pins_sha256`, `helper_artifact_sha256`
and `php_fpm_confinement` values from the 2.1.27 contract. The installer never
writes an enabled policy, a Phase B policy, database credentials or a route.

Rollback is the reverse of install:

1. restore the disabled 2.1.27 policy and verify the refusal;
2. run `install_production_helper_2_1_27.py --verify`; expect `NO_OP`;
3. remove the 1.0.2 record only when its SHA-256 is still exactly
   `f44af3c244a7e83f16c37b143a11c90f355b50f51027ec72065a276a02fc8f58`;
4. keep the 1.0.1/1.0.0 records, 2.1.26 and every predecessor untouched;
5. leave every pre-existing shared BPF and Phase B credential in place.

## Tests

`scripts/tests/production-helper-2-1-27-*` cover:

* the fresh 1.0.2 real bundle: 193 manifest members, canonical evidence,
  offline 1.0.31 verifier, independent final-health and the truthful wrapper
  exit 2 recorded without weakening any check;
* deterministic record rebuild, tamper refusal, wrong-kernel refusal, old
  1.0.1/1.0.0 proof refusal and compiled-digest refusal before file access;
* the verified supplemental host identity and raw root transport;
* manifest, artifact digest, docs pin table and every exact source hash;
* 1.0.2 module/pins/record crosschecks across the manifest, installer,
  entrypoint, controller and environment contract;
* the unchanged V3.2 policy/ledger, 2.1.25 Phase 2B runtime fixes, CI evidence
  association, bootstrap fences, Phase B credential preservation and the real
  disposable MySQL 8.4 cleanup paths.

The MySQL tests run in CI against disposable MySQL 8.4 services. They are not
host acceptance, AppArmor load, composite acceptance or a production
deployment.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_27.py` | `92007409f7da0238a0f0b15b7712f3cc37a5b64b36e7fd85cbb863ef2de12261` |
| `scripts/deployment_backend_v2_1_27.py` | `8499cde48823518ac0f2677d607c93ffc71871a83126321eddddbf99824703c4` |
| `scripts/deployment_transaction_v2_1_27.py` | `2630f3771c2d2428ecdee2146fb8c139fd6a37fb9bc7816e42e6b7deb2facc1c` |
| `scripts/deployment_environment_contract_2_1_27.py` | `9a825a57b25367444485fafdcaeed7a43acc39c528328e108b7bb2a88868c99c` |
| `scripts/release_review_policy_v3_2.py` | `59ec5f10f4bc22005f45dc81cb34d2572e5504aab04db2296506df90d16de2b9` |
| `scripts/production_deploy_controller_2_1_27.py` | `60d30d543a67676d72992dc9b56c3e5246988a617a8861373638f26fbdf12d1c` |
| `scripts/install_production_helper_2_1_27.py` | `c1a1e30c84757a8657026c9f823e8a3901ffce4e02fc89db09d901526dd4d557` |
| `deploy/php-fpm-confinement/production-admission/1.0.2/admission.py` | `c74c20a7ee5650b3bac4cfa695ed34a5966133a67b28d6ec2d2e5845c0aec936` |
| `deploy/php-fpm-confinement/production-admission/1.0.2/PINS.json` | `447841db022916e91f74d46bd4b7a3506be2eeb86a948b491197c60125153181` |
| `deploy/php-fpm-confinement/production-admission/1.0.2/ADMISSION.json` | `f44af3c244a7e83f16c37b143a11c90f355b50f51027ec72065a276a02fc8f58` |
| `helper artifact digest` | `16c4c5bd8f19d67f9f5d59367de431ee7d9e93d87741f3544e212b148422c7a3` |

Confinement binding digest:
`a56c38bbc005230a92d7522cd9eb1a7d155b21e9f3f22a083e66749314f0c700`.
