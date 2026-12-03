# Production helper 2.1.26 — V3.2 release-review policy successor

Helper **2.1.26** is the successor of 2.1.25 (which stays byte-identical,
installed alongside). It keeps the exact 1.0.31 security profiles, the four
1.0.30 service files, the pinned AF_NETLINK seccomp filter, the schema-2
production identity contract, the pinned 1.0.1 admission consumer, the 2.1.25
CI evidence-association and bootstrap-fence fixes, and the unchanged 2.1.25
Phase 2B runtime fixes.

2.1.26 changes only the release-review policy pin and the files that carry it:

* the nine-file transfer set now ships `release_review_policy_v3_2.py`
  (`59ec5f10…`) instead of V3.1;
* the entrypoint reads that exact installed file, verifies its SHA-256, and
  loads it under the fixed module name `_wpcg_release_review_policy_v3_2`;
* the backend imports only those already-verified bytes;
* the installer's `SOURCE_HASHES`/`targets()` include the V3.2 file by hash and
  install it as root:root `0644` beside the other helper files;
* the disabled policy, manifest, controller and docs pin the same V3.2 hash.

The V3.2 semantic diff is intentionally narrow. It admits `role=infrastructure`
in the `_RECORD` and `_CORRECTION` grammars so the historical Owner comment
`6978459031` (PR #426) is a well-formed non-qualifying record instead of a
`review_record_invalid` ledger failure. `ROLES` remains exactly
`("integration_qa", "appsec")`; an infrastructure record never satisfies either
required role, both required agents must still differ, the exact PR/head
binding and evidence digest are unchanged, and the backend still requires the
two exact-head report artifacts. No ledger comment is filtered, skipped,
rewritten or deleted.

## Review ledger remains mandatory

2.1.26 **does not** fabricate, bypass or relax the V3 review ledger. A real
release still requires the two separately recorded AI-agent verdicts and their
report artifacts for PR #501 / head
`c650d140017bbd496d77c2901f91a40207f5dbcb`.

The four Owner-authored PR #501 records are now present in the live #174
ledger: `integration_qa` comment `7380715456`,
`appsec` comment `7380714354`, and their two report-artifact comments. The
pre-existing `role=infrastructure` comment remains in the ledger unchanged.
An offline run of V3.2 over the full 1,573-comment snapshot returns `PASS` for
PR #501 / head `c650d140…` and binds both artifacts; V3.1 returns
`review_record_invalid` on the same snapshot. This is preparation evidence, not
an independent review of the source change: the next step is independent
QA/AppSec review of helper 2.1.26 / its exact head.

There is no boolean consumption flag and no environment variable, policy
field, receipt or caller-supplied pin that can replace the pinned consumer.

## Carried forward from 2.1.25

The GitHub CI evidence association and bootstrap state-directory coexistence
fixes are unchanged. Empty `pull_requests: []` is accepted only through the
immutable PR merge/head/base/repository, run branch/SHA/event and check-suite
binding. The bootstrap state directory admits exactly `deploy.lock` plus the
three trusted fences (`maintenance`, `workers-disabled`, `scheduler-paused`)
with their exact metadata and bytes, and never creates, rewrites or deletes a
fence.

## Consumer pin chain

Unchanged from 2.1.25. The entrypoint reads the installed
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
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.25/` | predecessor, byte-identical, untouched |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.25.json` | predecessor, disabled, untouched |
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.26/` | new helper, disabled |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.26.json` | new policy, disabled |
| `/var/lib/wpcaregrid-deploy/production-helper-inbox/2.1.26/` | transient only |
| `/etc/wpcaregrid-deploy/production-confinement-admission-1.0.1.json` | unchanged record, never written by the installer |

## Install sequence (disabled first)

Stage the nine exact transfer sources under
`/home/deploy/.private/wpcg-production-helper-2.1.26/`, each `0600`:

```text
wpcaregrid-deploy-production-priv-2_1_26.py
deployment_backend_v2_1_26.py
deployment_transaction_v2_1_26.py
deployment_environment_contract_2_1_26.py
release_review_policy_v3_2.py
production_deploy_controller_2_1_26.py
netlink-deny-x86_64.bpf
confinement_admission.py
PINS.json
```

`confinement_admission.py` and `PINS.json` are the exact
`deploy/php-fpm-confinement/production-admission/1.0.1` files. Do not rename,
edit or regenerate them.

```sh
set -eu
src=/home/deploy/.private/wpcg-production-helper-installer-2.1.26/install_production_helper_2_1_26.py
expected=b819ba0346163ff6181e9cc7d3c768d3fa969bdb08177b25148462304eb28e47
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

Fences are read-only evidence; 2.1.26 does not delete them to make bootstrap
pass.

## Rebound application artifact (ed4159dd, helper 2.1.26 pins)

The exact `ed4159dd` application tree was repackaged deterministically as
`BOOTSTRAP_EMPTY_V1` with the new helper pins. Only the embedded manifest
`helper_version`/`helper_sha256` changed relative to the 2.1.25-pinned build;
all 3,078 files and the sorted 76-migration inventory are byte-identical.

| Item | Value |
| --- | --- |
| Application SHA | `ed4159dde1106ba725d90eb6a4887c77ccbf7a2b` |
| New artifact path | `/tmp/opencode/wpcg-release-ed4159dd-2126/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar` |
| New artifact SHA-256 | `b2d7e524ca90437cf035f5df78857429322c95ab2e2174969d5f39f31431a1dd` |
| Size | 48,578,560 bytes |
| `files_sha256` | `f2c55ec7753a501c5f38e1628fc37476254d9890bbacf87a9acb49fbb10ff6f3` |
| Migration inventory SHA-256 | `a95a3eeff687cd7168810027f2456c3e6a245fdaeb5b50c8e7ba8062dc78d762` |
| Migrations | 76 |
| Embedded manifest SHA-256 | `31ce2d157a7d984dae7b2859a6aa7ef1781bc12aa496b6bbe23963443ecf0b34` |
| 2.1.25-pinned archive (retained, distinct) | `/tmp/opencode/wpcg-release-ed4159dd-2125/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar` |
| 2.1.25 artifact SHA-256 | `31ce6890eec87cafde291377d9d5ee7a3afbf7461034b4f2d9f32899d63dcdfb` |
| 2.1.24-pinned archive (retained, distinct) | `/tmp/opencode/wpcg-release-ed4159dd/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar` |
| 2.1.24 artifact SHA-256 | `ea40de0429ad5af50b5ef22b03ded6a12fc447507dc9612fa28164608184bd91` |

The artifact remains a local staging artifact, not an Owner exact-SHA approval,
not a V3 PASS and not a deployment authorization.

## Enabling and rollback

Enabling still requires a separately approved enabled schema-2 policy at
`/etc/wpcaregrid-deploy/profiles/production-v2.1.26.json` with the exact
`admission_module_sha256`, `admission_pins_sha256`, `helper_artifact_sha256`
and `php_fpm_confinement` values from the 2.1.26 contract. The installer never
writes an enabled policy, a Phase B policy, database credentials or a route.

Rollback is the reverse of install:

1. restore the disabled 2.1.26 policy and verify the refusal;
2. run `install_production_helper_2_1_26.py --verify`; expect `NO_OP`;
3. remove the 1.0.1 record only when its SHA-256 is still exactly
   `8ce3ba47eb1e6912dca206ed1f08f6907ab906a20fdda39a772ed8b5c21bfb06`;
4. keep the 1.0.0 record, 2.1.25 and every predecessor untouched;
5. leave every pre-existing shared BPF and Phase B credential in place.

## Tests

`scripts/tests/production-helper-2-1-26-*` cover:

- the V3.2 semantic diff (only `infrastructure` is added to the role grammar;
  `ROLES`, allowlists and guards are unchanged) and the 1,573-comment real
  ledger snapshot: V3.1 fails on the historical infrastructure record, V3.2
  passes PR #501 / head `c650d140…`, and both exact-head artifacts bind;
- manifest, artifact digest, docs pin table and every exact source hash;
- 1.0.1 module/pins/record crosschecks across the manifest, installer,
  entrypoint, controller and environment contract;
- the 2.1.25 Phase 2B runtime fixes, policy loader and trigger-bearing restore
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
  chain, unchanged from 2.1.25;
- the real disposable MySQL 8.4 cleanup-order, definer and trigger-restore
  paths.

The MySQL tests run in CI against disposable MySQL 8.4 services. They are not
host acceptance, AppArmor load, composite acceptance or a production
deployment.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_26.py` | `922871e37d7f9a1fce2adfb382fa7d34db294aa00fdb4e1ea606970e4e1295f2` |
| `scripts/deployment_backend_v2_1_26.py` | `3b0a6a1533e7a203c8a2454a629dd0c4647b9fe09000f39af237c743ab1896ea` |
| `scripts/deployment_transaction_v2_1_26.py` | `6af5679d1d471286696bfb4c92fccad45e4e7872c2d5fc12b94a8e91b5856705` |
| `scripts/deployment_environment_contract_2_1_26.py` | `a4a19131cc5336e1e0a23b7dd711eb1fefaba8b60344e6054c21645d5531e73e` |
| `scripts/release_review_policy_v3_2.py` | `59ec5f10f4bc22005f45dc81cb34d2572e5504aab04db2296506df90d16de2b9` |
| `scripts/production_deploy_controller_2_1_26.py` | `d4155616e26a36af2650b4198418633921de50ebcbf5b1937aaaad14007949a4` |
| `scripts/install_production_helper_2_1_26.py` | `b819ba0346163ff6181e9cc7d3c768d3fa969bdb08177b25148462304eb28e47` |
| `deploy/php-fpm-confinement/production-admission/1.0.1/admission.py` | `7f7f9304e7a6c792b252b315e9d5212f99137ab18b58262a3743d70b1bb65895` |
| `deploy/php-fpm-confinement/production-admission/1.0.1/PINS.json` | `97e1eb660dabaa8e44d2efea9066440a0ea05e94186ae5a8b726bd6d180bfbe2` |
| `deploy/php-fpm-confinement/production-admission/1.0.1/ADMISSION.json` | `8ce3ba47eb1e6912dca206ed1f08f6907ab906a20fdda39a772ed8b5c21bfb06` |
| `helper artifact digest` | `337538d616148f4e20100e38f715e034c8e04604c19658dafef9c3e80523b0c1` |

Confinement binding digest:
`a56c38bbc005230a92d7522cd9eb1a7d155b21e9f3f22a083e66749314f0c700`.
