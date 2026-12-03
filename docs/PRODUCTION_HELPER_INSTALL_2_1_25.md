# Production helper 2.1.25 — first-install evidence and fence successor

Helper **2.1.25** is the successor of 2.1.24 (which stays byte-identical,
installed alongside). It keeps the exact 1.0.31 security profiles, the four
1.0.30 service files, the pinned AF_NETLINK seccomp filter, the schema-2
production identity contract, the pinned 1.0.1 admission consumer and the
unchanged 2.1.24 Phase 2B runtime fixes. Two measured first-install blockers
from the 2.1.24 launch run are fixed:

1. **GitHub CI evidence association.** The public API returned
   `pull_requests: []` for PR-head run `46734782731` (`c650d140…`) and push run
   `46738662401` (`ed4159dd…`) even though merged PR #501 was known. 2.1.25
   fetches the merge commit → pull request relation from GitHub and requires
   exactly one merged PR whose `merge_commit_sha`, base ref/repository, base
   SHA, head SHA/ref/repository and merge-commit parents all match. For a
   PR-head run with an empty `pull_requests` list it accepts only the run whose
   head SHA, head branch, repository and check suite equal that authoritative
   PR head. It never accepts a caller-supplied PR number. Wrong SHA, wrong
   repository, non-merged PR, wrong base, wrong run branch, wrong suite or a
   non-success status fails closed.
2. **Bootstrap state-directory coexistence.** The measured state directory
   contains `deploy.lock` plus the three mandatory existing fences
   `maintenance`, `workers-disabled` and `scheduler-paused`; 2.1.24 accepted
   only `deploy.lock`. 2.1.25 admits exactly those four names. The worker and
   scheduler markers must be root:root `0600`, one regular link, with exactly
   `schema=1;profile=production;workers=disabled\n` and
   `schema=1;profile=production;scheduler=paused\n`. The maintenance marker
   must be root:www-data `0640`, one regular link, containing the reviewed
   closed-maintenance payload or the measured inert fixture canary. Foreign
   names, transaction journals, symlinks, hardlinks, wrong owners/modes and
   wrong bytes are refused. The helper never creates, rewrites or deletes a
   fence.

There is no boolean consumption flag and no environment variable, policy
field, receipt or caller-supplied pin that can replace the pinned consumer.

## Review ledger remains mandatory

2.1.25 **does not** fabricate, bypass or relax the V3 review ledger. A real
release still requires the two separately recorded AI-agent verdicts and their
report artifacts for PR #501 / head
`c650d140017bbd496d77c2901f91a40207f5dbcb`. Those records are **still
missing**; the helper must HOLD until they exist. The CI fix only removes the
false `ci_evidence_missing` association failure caused by the empty
`pull_requests` list.

## Consumer pin chain

Unchanged from 2.1.24. The entrypoint reads the installed
`confinement_admission.py` and `PINS.json` through its root-owned `O_NOFOLLOW`
reader, verifies both SHA-256 values before executing a byte, and binds the
module once. The environment contract then forces the module's own
`load_pins()`, verifies the 1.0.31/1.0.30 package trees, calls
`pinned_admit_record()` with the three compiled digests, and requires the exact
consumption object. Admission 1.0.1, its record, evidence and authorization
digests are unchanged.

## Version coexistence

| Path | State |
| --- | --- |
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.24/` | predecessor, byte-identical, untouched |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.24.json` | predecessor, disabled, untouched |
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.25/` | new helper, disabled |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.25.json` | new policy, disabled |
| `/var/lib/wpcaregrid-deploy/production-helper-inbox/2.1.25/` | transient only |
| `/etc/wpcaregrid-deploy/production-confinement-admission-1.0.1.json` | unchanged record, never written by the installer |

## Install sequence (disabled first)

Stage the nine exact transfer sources under
`/home/deploy/.private/wpcg-production-helper-2.1.25/`, each `0600`:

```text
wpcaregrid-deploy-production-priv-2_1_25.py
deployment_backend_v2_1_25.py
deployment_transaction_v2_1_25.py
deployment_environment_contract_2_1_25.py
release_review_policy_v3_1.py
production_deploy_controller_2_1_25.py
netlink-deny-x86_64.bpf
confinement_admission.py
PINS.json
```

`confinement_admission.py` and `PINS.json` are the exact
`deploy/php-fpm-confinement/production-admission/1.0.1` files. Do not rename,
edit or regenerate them.

```sh
set -eu
src=/home/deploy/.private/wpcg-production-helper-installer-2.1.25/install_production_helper_2_1_25.py
expected=fb11a1bd898a68479ebf577328a8725d134c1137af1ee09d9419b7be97a74eaa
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

A later reinstall may find the credential created during an earlier isolated
rehearsal. The installer no longer refuses merely because the Phase B
credential exists. It preserves an exact existing credential in place only
when all of the following hold:

- the path is exactly
  `/etc/wpcaregrid-deploy/credentials/production-database-2.0.0.json` or the
  synthetic test layout equivalent;
- it is a regular file, root:root `0600`, one link, at most 16 KiB, on a
  trusted non-writable parent chain;
- any Phase B policy present is **disabled**, is schema 1 for production and
  names that same credential path;
- if that disabled policy pins `credentials_sha256`, the file's bytes hash to
  that pin.

The credential file is never copied, moved, renamed, deleted or printed. Its
bytes are read only to verify a non-null disabled-policy digest; the receipt
contains only `ABSENT`, `DISABLED_PRESERVED` and `EXACT_PRESERVED` states, never
a secret or a digest. An enabled policy, a relocated credential path, a foreign
owner/mode/link count or a pinned-digest mismatch refuses.

## Bootstrap state-directory markers

`_bootstrap_absent_baseline` now requires the exact names and validates the
existing markers before any mutation. It rejects:

- any other entry (`transaction.json`, `bootstrap-install.json`,
  `db-release-*.json`, arbitrary files);
- a symlink or a hardlink at an allowed name;
- wrong owner, group or mode;
- worker/scheduler bytes that differ from the exact schema-1 text;
- a maintenance marker that is neither the canonical closed-maintenance JSON
  nor the measured `WPCG-FIXTURE-CANARY-v1\n` canary.

Fences are read-only evidence; 2.1.25 does not delete them to make bootstrap
pass.

## Rebound application artifact (ed4159dd, helper 2.1.25 pins)

The exact `ed4159dd` application tree was repackaged deterministically as
`BOOTSTRAP_EMPTY_V1` with the new helper pins. Only the embedded manifest
`helper_version`/`helper_sha256` changed relative to the 2.1.24-pinned build;
all 3,078 files and the sorted 76-migration inventory are byte-identical.

| Item | Value |
| --- | --- |
| Application SHA | `ed4159dde1106ba725d90eb6a4887c77ccbf7a2b` |
| New artifact path | `/tmp/opencode/wpcg-release-ed4159dd-2125/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar` |
| New artifact SHA-256 | `31ce6890eec87cafde291377d9d5ee7a3afbf7461034b4f2d9f32899d63dcdfb` |
| Size | 48,578,560 bytes |
| `files_sha256` | `f2c55ec7753a501c5f38e1628fc37476254d9890bbacf87a9acb49fbb10ff6f3` |
| Migration inventory SHA-256 | `a95a3eeff687cd7168810027f2456c3e6a245fdaeb5b50c8e7ba8062dc78d762` |
| Migrations | 76 |
| Embedded manifest SHA-256 | `e6e1b5467d12616c1ff747dab49aed247ee47e31af55a7e62cd237f144c880ca` |
| Prior 2.1.24-pinned archive (retained, distinct) | `/tmp/opencode/wpcg-release-ed4159dd/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar` |
| Prior artifact SHA-256 | `ea40de0429ad5af50b5ef22b03ded6a12fc447507dc9612fa28164608184bd91` |

The artifact remains a local staging artifact, not an Owner exact-SHA approval,
not a V3 PASS and not a deployment authorization.

## Enabling and rollback

Enabling still requires a separately approved enabled schema-2 policy at
`/etc/wpcaregrid-deploy/profiles/production-v2.1.25.json` with the exact
`admission_module_sha256`, `admission_pins_sha256`, `helper_artifact_sha256`
and `php_fpm_confinement` values from the 2.1.25 contract. The installer never
writes an enabled policy, a Phase B policy, database credentials or a route.

Rollback is the reverse of install:

1. restore the disabled 2.1.25 policy and verify the refusal;
2. run `install_production_helper_2_1_25.py --verify`; expect `NO_OP`;
3. remove the 1.0.1 record only when its SHA-256 is still exactly
   `8ce3ba47eb1e6912dca206ed1f08f6907ab906a20fdda39a772ed8b5c21bfb06`;
4. keep the 1.0.0 record, 2.1.24 and every predecessor untouched;
5. leave every pre-existing shared BPF and Phase B credential in place.

## Tests

`scripts/tests/production-helper-2-1-25-*` cover:

- manifest, artifact digest, docs pin table and every exact source hash;
- 1.0.1 module/pins/record crosschecks across the manifest, installer,
  entrypoint, controller and environment contract;
- the 2.1.24 Phase 2B runtime fixes, policy loader and trigger-bearing restore
  paths unchanged;
- empty `pull_requests[]` acceptance only through the immutable PR/merge/
  check-suite binding, plus wrong SHA/repository/base/branch/status/suite
  refusals;
- bootstrap state coexistence with the exact three fences, and refusal of
  missing/extra/symlink/hardlink/foreign-mode/wrong-byte cases without
  deleting a fence;
- installer Phase B credential preservation with metadata-only or
  disabled-policy-digest validation, enabled-policy and relocation refusal, and
  no secret readout;
- the real Phase B policy loader (root-only) and the DBA-handoff pause/resume
  chain, unchanged from 2.1.24;
- the real disposable MySQL 8.4 cleanup-order, definer and trigger-restore
  paths.

The MySQL tests run in CI against disposable MySQL 8.4 services. They are not
host acceptance, AppArmor load, composite acceptance or a production
deployment.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_25.py` | `4ed2122e8730fa0f95b37fd7175fcf553a54b68692e332f3a7a1ee95831c1e11` |
| `scripts/deployment_backend_v2_1_25.py` | `5bec2265d5b57291b72aa40f608e866ae9ea5743033002ea3b324b7a33157c8e` |
| `scripts/deployment_transaction_v2_1_25.py` | `6f1ae7e0764dc4a8ed9bafbe9eb47be55e090976e1669ee2b2510cfcf152daf9` |
| `scripts/deployment_environment_contract_2_1_25.py` | `ca9db2118bd4fdf01a60f25e978703b298d0876b06e8ce966680f54fa22f8750` |
| `scripts/release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `scripts/production_deploy_controller_2_1_25.py` | `13eb4051813f3bc1f70f0d0afe1c22bef5e2868d01a2857b9d625ca25ca83140` |
| `scripts/install_production_helper_2_1_25.py` | `fb11a1bd898a68479ebf577328a8725d134c1137af1ee09d9419b7be97a74eaa` |
| `deploy/php-fpm-confinement/production-admission/1.0.1/admission.py` | `7f7f9304e7a6c792b252b315e9d5212f99137ab18b58262a3743d70b1bb65895` |
| `deploy/php-fpm-confinement/production-admission/1.0.1/PINS.json` | `97e1eb660dabaa8e44d2efea9066440a0ea05e94186ae5a8b726bd6d180bfbe2` |
| `deploy/php-fpm-confinement/production-admission/1.0.1/ADMISSION.json` | `8ce3ba47eb1e6912dca206ed1f08f6907ab906a20fdda39a772ed8b5c21bfb06` |
| `helper artifact digest` | `21dad6c011023ca95dc4e6f365289fb940d51454a8480303eb5dddc8dc311296` |

Confinement binding digest:
`a56c38bbc005230a92d7522cd9eb1a7d155b21e9f3f22a083e66749314f0c700`.
