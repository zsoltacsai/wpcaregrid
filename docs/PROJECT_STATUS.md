## Production deployed — public marketing launch complete

Exact apped4159dd is active on production through helper2.1.33. Both durable
journals are COMPLETE;107 tables/76 migrations/6 triggers. Two real isolated
post-migration restores matched and cleanup passed; final bootstrap restore
and loopback acceptance passed. Public/en/ and/up return200 with valid TLS;
root redirects301 to/en/. Origin IP and/login404. Nginx/FPM AppArmor enforce;
BPF655656 unchanged. Workers STOPPED/autostart=false; scheduler masked/inactive;
marketing_only/enforced and all first-launch safety switches remain in force.

See [actual launch acceptance](PRODUCTION_LAUNCH_ACCEPTANCE_ed4159dd.md) and
[non-secret receipts](release-evidence/production-launch-ed4159dd.json).
This entry supersedes the earlier HOLD/runtime-preparation notes below; their
history and the original recovery evidence remain preserved.

## 2.1.33 receipt correction — CI required before host install

All42 checks passed on892b4351. Exact2.1.32 installed/verified on host, BPF
unchanged, enabled policy and original phase/bootstrap policy pins validated.
Actual recovery reached the first original-journal receipt writer and refused
receipt_timestamp_invalid because completed_at was missing. This occurred
before backup capture or either journal transition. Target remains76/6 and
RECOVERY_REQUIRED; no route opened, no migrations rerun.

Versioned2.1.33 supplies actual timestamps and exact app/artifact identities
for both receipts. Results are HISTORY_PRESERVED and RECOVERY_VERIFIED, never
a deployment PASS. Seven recovery tests now use the actual durable receipt
writer (only directory trust is synthetic), and the same success test fails
against unchanged2.1.32 with the measured receipt_timestamp_invalid. Full15,
alias11, SQLguard19 and handoff6 tests pass locally.2.1.33 is NOT installed.

## 2.1.32 verified recovery source prepared — not installed

All42 checks passed on initial b1d3253f SQL-guard successor. The previously
missing recovery operation is now implemented before any 2.1.32 install:
normal bootstrap-release can recover ONLY the exact complete ed4159dd/4ee
transaction and exact backup SQL refusal. It proves target equals the last
durable checkpoint, preserves both original journals in a root receipt, makes
a new real dump, restores both isolated copies, compares schema/ledger/data
and full ledger, and cleans the schemas/stand-in before advancing state.
No target DDL, migration replay, cursor reset, context reset or original
backup substitution occurs. Seven failure/order/real transition tests pass.
The host stays RECOVERY_REQUIRED cursor76, six triggers, public404 until the
updated source CI and actual confined recovery/restore/runtime gates pass.

## Current host — all76 migrations, six triggers; post-mutation recovery gate

Helper2.1.31 f71f5c4 all42 CI PASS; installed/verified, admission host PASS,
BPF655656 unchanged. Both actual DBA checkpoints passed; root0400 receipt
consumed, temporary SUPER revoked, durable definer locked, appgrants unchanged.
The confined resume completed all76 target migrations and cleaned rehearsal.
Final dump safety check refused the history trigger's forward reference to
transition_v2_requests: mysqldump interleaves tables and their triggers. Both
actual journals now correctly remain RECOVERY_REQUIRED at cursor76. No route
opening, journal reset, fixture rollback or launch PASS occurred.

Source successor2.1.32 inventories masked CREATE TABLE declarations from the
same gzip descriptor before the unchanged SQL safety scan. Both passes bound
line sizes; inventory max256. Forward local AS aliases now work while all
cross-schema/forbidden statement checks remain active. The actual full76 dump
passes the source32 guard (read-only diagnostic, not a helper receipt):
root /root/wpcg-launch-2131/full76-diagnostic.sql.gz, SHA256
badb0f08017a952f1f7e59d84dfb1826f2571ab8c5b3e908ae0f592380ae296b.
Target unchanged during diagnostic, ledger76/triggers6. Source32 is NOT
installed. Next gates:32 CI, verified post-migration recovery procedure with
real isolated full-dump restore/fingerprint proof, then normal publication.
Do not reset or manually relabel the recovery journals.

## Current host checkpoint — 72 migrations; helper 2.1.31 prepared

This entry supersedes the older runtime notes below. Helper 2.1.30 is
installed; its source aeb9211858004e9fcff8e3dd9af9ad54f46a2740 passed all
42 checks. The bounded 2.1.29 recovery completed with verified backup
rehearsals; its failed journals and release remain archived, not relabelled.

The new real confined rehearsal passed all 76 migrations. Target transaction
`d0f3a0fcfb3296421dcc6c05d66749f5` paused at cursor 71 for the exact DBA pair.
The first pair member actually executed before the DBA executor's **post**-PHP
confinement observation failed because of a manually loaded contract module
identity mismatch. The executor's finally block revoked and locked the
account. A claim that no pair member ran was incorrect and is superseded.
Actual target now has 72 ledger rows and 3 triggers; schema, ledger and data
match the first expected DBA checkpoint exactly. The second member has not
run. The durable helper cursor is correctly still 71, awaiting a real receipt.
No journal/checkpoint was edited, no receipt fabricated, no route opened.

The next bounded backup exposed a real SQL guard false positive: the approved
trigger uses `FROM deployment_transition_fences AS f` and `f.fence_key`, but
the guard rejects every unquoted alias. 2.1.31 is a versioned source successor
that accepts explicit local-table AS aliases while preserving cross-schema,
system-schema, function-call and table-target refusal. Existing 2.1.30 bytes
and admission 1.0.2 are unchanged. Exact predecessor archive compatibility
lets the unchanged transaction/archive resume, without resetting migrations.

A diagnostic 2.1.31 guard accepted the actual 72-migration dump; the actual
paused journal also validates unchanged under 2.1.31. These are diagnostic
checks, **not an installed-helper or launch receipt**. The production definer
is locked, global USAGE only, no sessions. Public/loopback remain 404; workers
and scheduler stay fenced. Production is **not deployed**. 2.1.31 CI and then
its disabled install/validated activation remain next, followed by only the
second DBA migration, genuine receipt consumption, remaining migrations,
post-mutation backup/restore proof, loopback acceptance and route opening.

## Actual bootstrap 2.1.29 — recovery hold; 2.1.30 source preparation

The real host bootstrap passed offline admission, the isolated restore and all
76 isolated migrations. Target journal 59c0bd2404c05d404007414f3b246c07 then
entered RECOVERY_REQUIRED at cursor 29: the 30th migration inserted its control
row with now(), producing 22:52:06 on target versus 22:50:29 in rehearsal.
Target has 55 tables, 0 triggers and a ledger containing that migration. No
journal reset, target restore, route opening or worker start was performed.
The helper closed maintenance and captured a protected partial-target backup.
That backup was independently restored into two temporary isolated schemas;
schema/ledger/data fingerprints matched target, with no target drift. This is
labelled MANUAL_RECOVERY_BACKUP_REHEARSAL, not a helper launch receipt.
Root evidence is retained under /root/wpcg-launch-2130/recovery/.

Helper 2.1.30 source adds a durable transaction UTC clock and per-migration
UUIDv5 seed, confined to exact migration PHP processes. Rehearsal and target
receive identical context; fingerprint checks remain unchanged. Actual
Carbon/Date/Ramsey probes passed, as did full/installer/handoff tests locally.
It is NOT installed. CI, archive rebuild and a bounded recovery from the
partial first-install state remain required. Production is NOT deployed.

## Offline release transport — source work in progress

Helper 2.1.29 adds an operator-signed, short-lived GitHub response snapshot with a compiled Ed25519 verification key and no online fallback. Actual authenticated collection returned 108 responses; unchanged CI/review/tree/76-migration validation replayed successfully with socket connections forbidden. The new helper itself also passed that real offline replay. Signing is operator attestation, not a GitHub signature or Owner exact-digest approval. Private key stays outside the repo and VPS. CI/review, artifact rebuild and the guarded predecessor ADMITTED-journal archival remain launch gates. No 2.1.29 host installation or production release is claimed.

## 2026-12-03 VPS maintenance and post-upgrade evidence renewal

18 package updates installed; rebooted to kernel 7.0.0-44-generic. Production
and restore MySQL units enabled for boot. Retired obsolete root-owned /run/php
PHP8.4 tmpfiles override; PHP8.5 vendor rule restores www-data:0755 runtime dir.
Nginx, production FPM, both MySQL units and auditd active; audit loss 0, public
and loopback HTTP404; DB UUIDs unchanged and production still zero tables.
Helper 2.1.26 installed disabled. No application deployment or migration claimed.

New provisioning-only companion `production-fixture-coexistence/1.0.0` preserves
the existing real Phase B credential using metadata only and excludes exactly
that entry from the inert provisioning inventory. Original 1.0.31 package,
collector and verifier unchanged. Independent source review, fresh post-upgrade
collection and successor admission remain required; old kernel-pinned admission
must not be edited or treated as valid on -44. The Ubuntu snapshot outage remains for the
1.0.31 path; the 1.0.32 provisioning successor below replaces that dependency.

# WP CareGrid — Project Status

## Update — 2026-12-03 (helper 2.1.28 measured first-install fixes; source only)

- **Successor:** `2.1.28` is the versioned successor of `2.1.27` (which stays
  byte-identical and installed alongside). It keeps admission 1.0.2, the
  1.0.31/1.0.30 confinement pins, the AF_NETLINK filter, V3.2 review policy and
  every 2.1.25–2.1.27 gate.
- **Measured blocker 1 (fixed):** the 2.1.27 Phase B policy requires Laravel's
  `shared/storage/framework/down`, but `_bootstrap_state_fence_specs()`
  required the same field to be `state/maintenance`; no valid policy could
  satisfy both. 2.1.28 pins `state/maintenance` independently and keeps all
  ownership/mode/bytes/foreign-journal checks.
- **Measured blocker 2 (fixed):** Composer's shared-vendor `$baseDir` maps
  `App\` to `shared/app`, so a candidate release's `App\Providers\…` lookup
  returned false even with the file present. Every 2.1.28 release now carries a
  root-owned per-release `vendor/autoload.php` bridge that requires the exact
  shared loader and re-binds only the three project namespaces to the release.
  Shared vendor bytes and the lock/installed provenance check are unchanged; a
  shared root-classmap shadow refuses.
- **Measured blocker 3 (fixed):** `bootstrap_empty_fingerprint()` required the
  production socket, but its query helper only accepted the isolated restore
  socket (refused before SQL). 2.1.28 adds a separate production-socket
  transport; the restore-socket pin is not relaxed.
- **Artifact:** rebuilt `ed4159dd` at
  `/home/zsolt/.local/state/wpcaregrid/release-ed4159dd-2128/…tar`
  (`8d9fe105…`, 48,578,560 bytes, 3078 files, 76 migrations, `files_sha256`
  `f2c55ec7…` and inventory `a95a3eef…` unchanged; only the embedded manifest's
  helper version/digest changed).
- **Tests:** new real-root Phase B loader + fence regression, real
  Composer/php bridge proof, production/restore transport dispatch and
  disposable MySQL 8.4 observation; all inherited 2.1.27 suites pass. CI gets
  one additional minimal block.
- **Still HOLD:** install/enable `production-v2.1.28.json`, install the
  corrected Phase B candidate and the 1.0.2 admission record, then run
  `verify-install` and `bootstrap-release` (root session scope). The next
  expected gate is the Phase 2B trigger-pair `DBA_HANDOFF_REQUIRED`. No host
  mutation, route, worker/scheduler start, DB write or security-flag change was
  performed here.

## Update — 2026-12-03 (1.0.32 disposable-VM provisioning successor; source only)

- **Problem:** the mandatory `vm-primitives`/`vm-full-collect` jobs used the
  pinned Ubuntu snapshot `20261115T000000Z`; every `apt-get update` now returns
  500/502/503 there. The jobs could not run and were not skipped or weakened.
- **Successor:** new `deploy/php-fpm-confinement/1.0.32/` replaces only the
  disposable-VM package source with a signed-archive bundle. The 1.0.31
  package, evidence and release manifest are byte-preserved and not relabelled.
  Every collector/verifier/matrix/AppArmor file is byte-identical to 1.0.31
  (checked by `scripts/check-composite-1-0-32-pins.py`); `composite.py` changes
  only `VERSION` and its explanatory docstring, and the production DB anchor and all security gates are
  unchanged.
- **Exact pins:** cloud image
  `ubuntu-26.04-server-cloudimg-amd64.img` @ `release-20261108`, SHA-256
  `7b90593f…69ecab9`; signed `SHA256SUMS` `e9510b64…21e882`, signature
  `35e7f11c…85c562`, key fingerprint `D2EB4462…7C81`; archives
  `archive.ubuntu.com` (`resolute`, `resolute-updates`) and
  `security.ubuntu.com` (`resolute-security`), main/universe, image keyring;
  exact top-level nginx/php8.5/mysql 8.4/auditd/acl/binutils/zstd/gcc/libc6-dev/
  apparmor/python3 versions; util-linux series `2.41.3-3ubuntu2` from the image
  (exact patch recorded; `.4` remains a separate production-host gate).
- **Bundle:** resolve once per run from signed metadata, `gpgv`-verify every
  InRelease, download the exact pins plus closure, record every `.deb` SHA-256,
  install with `--no-download`, record the complete dpkg inventory and bind the
  `/etc/wpcaregrid-deploy/package-bundle.json` hash into the DB policy through
  `service_artifacts`. The contract truthfully says `reproducible: false`; the
  closure is exact per run, not across archive updates.
- **CI wiring:** the existing job names `vm-primitives` and `vm-full-collect`
  now run `1.0.32/vm/host-run.sh`; the same KVM-only, no-TCG, no-skip seccomp
  chain and full owned A/B/C collection are unchanged. Source additions:
  1.0.32 checker, 254-test composite successor suite, 12-test provisioning
  suite, manifest and `docs/PHP_FPM_CONFINEMENT_VM_PROVISIONING_1_0_32.md`.
- **Disposable VM gates passed.** Code head `b52b48e3` ran the composite
  workflow on run `47161524148` (push) and `47161538957` (PR): `source`,
  `vm-primitives` and `vm-full-collect` completed successfully. The full owned
  A/B/C transaction returned the disposable token
  `COMPOSITE_DISPOSABLE_VM_TEST_ONLY_RESULT`; the `.deb` closure,
  `package-bundle.json`, dpkg inventory and image manifest are in the
  `composite-1-0-32-vm-*` artifacts. The first 1.0.32 attempt exposed a real
  defect (`dpkg-deb -f` prints `Field: value`, so the bundle manifest carried
  `Package: acl`); `ce466c5c` switched to `dpkg-deb --show --showformat`,
  added a regression test, and both final runs passed. The only delta in
  `b52b48e3` over `ce466c5c` is failure-diagnostic output in `host-run.sh`.
- **Still HOLD (separate):** independent review of 1.0.32, a fresh
  production-host collection under kernel 7.0.0-44 / util-linux
  2.41.3-3ubuntu2.4, and explicit Owner acceptance. The measured production
  PASS and the admission/helper 2.1.27 work are separate and untouched here;
  `.github/workflows/ci.yml` was not changed by this work. Deployment
  consumption stays disabled. No host/VPS write, secret, route, database or
  deployment change was made.

## Update — 2026-12-03 (helper 2.1.26, V3.2 policy adoption; source only)

- **Helper 2.1.26** is the source successor of 2.1.25 (which stays byte-identical).
  It binds `release_review_policy_v3_2.py` (`59ec5f10…`) through the normal
  nine-file transfer chain: installer `SOURCE_HASHES`/`targets()`, exact
  installed path `release_review_policy_v3_2.py`, entrypoint SHA-256
  verification and fixed module name, backend import of those verified bytes,
  and matching manifest/controller/docs pins.
- **V3.2 scope:** only `role=infrastructure` is added to the record/correction
  grammar. `ROLES` remains `integration_qa` + `appsec`; exact PR/head, latest
  record, PASS-only, distinct agents, evidence digest, allowlists, quarantine
  and exact-head report artifacts are unchanged. No ledger comment is filtered,
  skipped, rewritten or deleted.
- **Actual ledger:** the 1,573-comment #174 snapshot fails V3.1 with
  `review_record_invalid` on Owner comment `6978459031` (`role=infrastructure`,
  PR #426) and passes V3.2 for PR #501 / head `c650d140…` using
  `integration_qa` `7380715456` and `appsec` `7380714354`; the backend binds
  both exact-head report artifacts. Merged PR #501 merge commit is `ed4159dd…`
  and the recorded CI association is `PASS`.
- **Artifact:** `ed4159dd` repackaged at
  `/tmp/opencode/wpcg-release-ed4159dd-2126/…tar` (`b2d7e524…`, 3,078 files,
  76 migrations, `files_sha256` unchanged `f2c55ec7…`); only the embedded
  manifest helper version/digest changed. Re-read through the 2.1.26
  `_extract_archive` contract: PASS.
- **Next gate:** independent QA/AppSec review of the 2.1.26 source at its exact
  head, then the separate Owner host install/enable procedure. No host
  mutation, route open, worker start, scheduler change or database operation
  was made.

## Update — 2026-12-03 (operator-designated application candidate ed4159dd; preparation only)

- **Candidate:** `ed4159dde1106ba725d90eb6a4887c77ccbf7a2b`, the current protected
  primary (`claude/ecstatic-wozniak-oemyuf`, merge of PR #501, first-parent base
  `1a2bb355`). Exact-SHA CI: run `46738662401`, 38/38 jobs and 39/39 check runs
  successful; companion Marketing browser E2E run `46738662097` successful.
- **Designation boundary:** operator-designated for release preparation under the
  user's broad launch-authority instruction. This is **not** an Owner exact-SHA
  approval and **not** a V3 review PASS. Production remains `NO_GO`.
- **Prior blocker recovered:** the `5e0e784` AppSec verdict was `BLOCKED` because no
  fresh runtime evidence proved production workers/scheduler were fenced. The
  2026-12-03 host receipt now records the scheduler timer/service masked and inactive,
  the two exact fence markers, and no production Supervisor program. Independent
  AppSec review of the new exact SHA is still required.
- **Bootstrap archive built and contract-verified:** artifact
  `ea40de0429ad5af50b5ef22b03ded6a12fc447507dc9612fa28164608184bd91`, 48,578,560
  bytes, `BOOTSTRAP_EMPTY_V1`, 76 migrations, inventory digest
  `a95a3eeff687cd7168810027f2456c3e6a245fdaeb5b50c8e7ba8062dc78d762`, files digest
  `f2c55ec7753a501c5f38e1628fc37476254d9890bbacf87a9acb49fbb10ff6f3`. Re-packaged
  with the exact helper **2.1.24** pins from the same `ed4159dd` tree; only the
  embedded manifest `helper_version`/`helper_sha256` changed, so the application files
  and 76-migration inventory are byte-identical to the earlier 2.1.23-pinned
  `e00251c4…` build. Built with Node `v22.23.5`/npm `10.9.9`; generated `public/build`
  is byte-identical to the committed tree. Deterministic rebuild reproduced the same
  digest; re-read through the 2.1.24 `_extract_archive` contract: PASS.
- **Docs:** [`PRODUCTION_RELEASE_PREPARATION_ed4159dd.md`](PRODUCTION_RELEASE_PREPARATION_ed4159dd.md),
  [`PRODUCTION_RELEASE_CANDIDATE_ed4159dd.json`](PRODUCTION_RELEASE_CANDIDATE_ed4159dd.json)
  and [`PRODUCTION_RELEASE_MIGRATIONS_ed4159dd.json`](PRODUCTION_RELEASE_MIGRATIONS_ed4159dd.json)
  record the exact migration/destructive impact, environment prerequisites, bootstrap
  policy values, fixture-removal plan and remaining gates. The 1.0.1 activation doc now
  includes the missing `--evidence-dir` argument so the host check re-verifies the
  reviewed bundle.
- **Still HOLD:** independent V3 QA/AppSec, shared `.env`/`vendor`/nginx dump, enabled
  bootstrap policy, fixture removal, Phase B credentials, trigger/DEFINER rehearsal,
  isolated restore, enabled schema-2 policy, route open and functional checks. No host,
  database, route, worker, scheduler, fixture or enabled-policy change was made.

## Update — 2026-12-03 (admission 1.0.1, helper 2.1.23, cutover 1.0.32; source only)

- **Implementation head:** `0c32f332` on `t3/composite-1-0-31-disposable-vm-ci`
  (this status note is the immediate follow-up commit).

- **Admission 1.0.1 fixes the measured-host refusal.** New
  `deploy/php-fpm-confinement/production-admission/1.0.1/` hashes the **raw**
  `/etc/machine-id` bytes (trailing newline included) and declares
  `machine_id_hash_algorithm: sha256-raw-bytes`. The 1.0.0 stripped-id pin is
  not accepted as an alternate. Evidence, authorization, window and all
  package/service/filter/DB pins are unchanged. Record file
  `8ce3ba47eb1e6912dca206ed1f08f6907ab906a20fdda39a772ed8b5c21bfb06`,
  record digest `3f56eede898ebb576694048154b0c2b0e8b800e7f8e2a96aefc4bcac1854b35a`.
  The 1.0.0 package is byte-preserved.
- **Helper 2.1.23 binds 1.0.1 and fixes shared-BPF coexistence.** New
  `scripts/*_2_1_23.py` sources, `deploy/release-manifests/
  production-deployment-helper-2.1.23.json` and
  `docs/PRODUCTION_HELPER_INSTALL_2_1_23.md`. A clean install now leaves an
  exact trusted 2.1.21-installed `netlink-deny-x86_64.bpf` in place with the
  same inode instead of classifying it as a partial installation. Foreign
  bytes/metadata/symlink/hardlink are refused with `seccomp_filter_foreign`;
  rollback never removes a pre-existing filter. Helper 2.1.22 and the 1.0.0
  admission package stay byte-identical.
- **Cutover 1.0.32 reconciles the installed 2.1.21 older build.** New
  `deploy/php-fpm-confinement/production-cutover/1.0.32/` keeps the reviewed
  2.1.21 identity as the primary pin and adds one exact compatible identity
  (`2.1.21-7c7c0849-installed-20261203`, env contract `ecfb43ab…`, controller
  `50d812c3…`). Every file hash and policy pin must match exactly; mixed and
  foreign identities are refused. No check was deleted. The 1.0.31 bundle is
  preserved. Plan:
  `docs/PRODUCTION_HELPER_INSTALL_2_1_21_COMPAT.md`.
- **Next launch plan.** `docs/PRODUCTION_LAUNCH_NEXT_PLAN.md` records the
  source-inspected bootstrap/Phase B/jobs-fence order: exact Phase B
  policy/credentials, two `wpcaregrid-production-*` Supervisor programs, one
  masked scheduler timer, both schema-1 fence markers, a real bootstrap policy
  and archive, shared env/vendor/storage, first install, isolated restore
  rehearsal, enabled schema-2 policy, then the separate route-open decision.
  No host change was made.
- **Tests.** New source suites:
  `production-admission-1-0-1-test.py` (24), `production-helper-2-1-23-full-test.py`
  (11), `production-helper-2-1-23-installer-test.py` (7, BPF
  coexist/foreign/rollback) and `production-cutover-1-0-32-test.py` (10).
  Pin checker: `scripts/check-production-admission-1-0-1-pins.py`.
- **Still not installed/enabled.** 2.1.22 remains the installed disabled
  helper. 2.1.23, 1.0.1's host record and cutover 1.0.32 are source-only until
  the root-console sequence runs. Route, DB, workers, scheduler and sudoers are
  unchanged.


## Update — 2026-12-03 (helper 2.1.22 pinned admission consumer, source only)

- **Versioned successor implemented.** Helper 2.1.22 replaces the 2.1.21
  compiled false refusal with the exact pinned admission consumer. New:
  `scripts/wpcaregrid-deploy-production-priv-2_1_22.py`,
  `deployment_backend_v2_1_22.py`, `deployment_transaction_v2_1_22.py`,
  `deployment_environment_contract_2_1_22.py`,
  `production_deploy_controller_2_1_22.py`,
  `install_production_helper_2_1_22.py`,
  `deploy/release-manifests/production-deployment-helper-2.1.22.json` and
  `docs/PRODUCTION_HELPER_INSTALL_2_1_22.md`. Helper 2.1.21 and every earlier
  helper, the 1.0.30/1.0.31 packages and the 1.0.0 admission package stay
  byte-identical.
- **No boolean gate.** The environment contract has no
  `CONFINEMENT_CONSUMPTION_APPROVED` constant. `_confinement_config` requires
  the entrypoint-bound, hash-verified `confinement_admission` module; the
  contract calls the module's own `load_pins()` from the exact installed
  `PINS.json` (no caller mapping), calls `verify_package()` on the 1.0.31 and
  1.0.30 source trees **before** the record/host check that can execute
  `composite.py`, and calls `pinned_admit_record()` with the three compiled
  digests and no `pins` argument. The consumption object must be the exact
  enabled/PRODUCTION/1.0.31 object with the exact evidence and authorization
  digests.
- **Exact record and host trust.** Missing, stale, non-root, symlinked,
  multi-link, tampered or relocated records are refused; the hostname,
  machine-id SHA-256, arch, kernel, activation window and DB anchor are
  re-checked through the pinned 1.0.31 implementation. The installer never
  writes the record or an enabled policy; it installs the exact admission
  module and `PINS.json` root:root 0644 and reports `ADMISSION_RECORD=EXACT`
  or `ABSENT`, refusing an untrusted record.
- **Latent 2.1.21 defect fixed.** `_SECCOMP_KEYS` omitted
  `credential_identity` and `util_linux`, which `seccomp_binding()` always
  emits. The 2.1.21 false gate fired before that comparison, so the mismatch
  was unreachable. 2.1.22 fixes the key set and tests the acceptance path.
- **Pins.** helper artifact
  `73e7bcb9d260d78bab0aba113a9d5ba4a98d3463d71662b0287b6804dd357214`;
  environment contract
  `b66b5368999b6833c5c8f536a0b94a8c0a93eaec5f5115eb665ebae4de7000ae`;
  controller `75bc7d29e8c0d775f74165cf9dbf005896c02112adde8b7d1beed3f206077dd4`;
  installer `955879a5b9f55cadeabaf2e96e4104a26ce6ca4eff7af61f36ccb67cc9357765`;
  admission module `058e6a7c…`, pins `066715b1…`, record file `3f8992e5…`,
  record digest `dd5d3d74…`, evidence `04be06a2…`.
- **Tests.** New 2.1.22 suites: admission consumer 11, full 21, coexistence 5,
  runtime 7, first-install 14, bootstrap 8, review-regression 10; the existing
  admission 16, 2.1.21 94, cutover 19 and composite suites remain unchanged.
  CI runs the new suites in a new helper job and in the composite
  source job.
- **Host state unchanged.** Nothing was installed, enabled, released, opened or
  restarted. Helper 2.1.21 is still the installed disabled helper; the 2.1.22
  tree and policy are **source only**. Next: exact-head review, then install
  2.1.22 disabled, verify `ADMISSION_RECORD=EXACT`, write the approved schema-2
  policy, and run the DB/jobs/route gates in
  `docs/PRODUCTION_CONFINEMENT_ACTIVATION_1_0_0.md` section 6.

## Update — 2026-12-03 (production composite PASS consumed by an evidence-bound admission artifact, source only)

- **Reviewed production evidence, independently re-verified.** The supervised
  composite at exact head `2e4f4ab772d06e5d3b2c6a02d8166a21a441a2ae`
  (`t3/composite-1-0-31-disposable-vm-ci`, not a VM run) produced
  `COMPOSITE_SECURITY_ACCEPTANCE_PASS` with
  `database_anchor_scope=PRODUCTION`, run
  `7132f509d77c5db153747ea96d9091c7505a86c5610086b1d9bddc4d6a8d33ad`,
  **179 rows** (`live` 92, `masked` 36, `systemd_masked` 24, `absent` 22,
  `master_scope` 5), and canonical evidence digest
  `04be06a291fca8d32af284044bbfd0741677b65771c36aaebcbbc5172148cd40`.
  Re-verification in this change: `sha256sum -c --strict MANIFEST.sha256` OK
  (195 members), `evidence.json`/`verifier-input.json` byte-identical and
  `21db07d0…`, `runner.py --verify evidence.json` returned
  `COMPOSITE_EVIDENCE_VALIDATED_UNTRUSTED`, and the pinned 1.0.31 verifier
  re-ran inside the new admission package. The result remains a measurement:
  `deployment_consumption_enabled=false`, `owner_acceptance=null`,
  `live_acceptance=NOT_RUN` in the original evidence and `result.json`; those
  bytes were not edited.
- **New versioned consumer admission (source only).**
  `deploy/php-fpm-confinement/production-admission/1.0.0/` binds the exact
  evidence bundle, the 1.0.31 package/tree/`SHA256SUMS`/contract, the 42-file
  source inventory `92b2e2a7…`, the AppArmor subset `5c191770…`, the 1.0.30
  service source, the pinned AF_NETLINK filter `22672391…`, the production DB
  anchor `a2e22746…` and its MySQL identities, the measured host
  (`stg1.wpcaregrid.com`, machine-id SHA-256 `23d9cc18…`, `x86_64`,
  `7.0.0-43-generic`), and a bounded activation window. The deterministic
  record `ADMISSION.json` is `3f8992e5…` (record digest `dd5d3d74…`); rebuilding
  from the bundle produces byte-identical output. The record keeps
  `exact_digest_approval=false` and records the forwarded Owner instruction as
  **general activation authority**, quoting the summary it received. It does not
  claim a verbatim human ledger record or a fabricated exact-digest approval.
  `docs/RELEASE_REVIEW_POLICY.md` requires an Owner-only decision for production
  deployment and states an agent PASS never authorises it; that decision is
  recorded, and the technical exact-digest binding is this artifact.
- **Fail-closed consumer contract.** `admission.admit_record()` and
  `admission.pinned_admit_record()` require a root:root `0644`, one-link record
  on a root-owned non-writable chain; re-hash the record; re-check the exact
  record/evidence digests, source/profile/package/service/filter/DB pins, host
  identity and window; and re-read the DB policy through the pinned
  `dbanchor.production()`. A caller cannot weaken the three compiled digests.
  There is no hardcoded `CONFINEMENT_CONSUMPTION_APPROVED = True` and no test
  bypass.
- **Remaining source gate (explicit, not bypassed).** Installed helper
  **2.1.21** still refuses every enabled policy with
  `confinement_consumption_not_approved` because its environment contract
  compiles the constant `False`. The exact next versioned source is helper
  **2.1.22**, whose only semantic change is replacing that constant with
  `pinned_admit_record()`; the 2.1.21 backend/transaction/review-policy/service
  bytes stay unchanged and pinned. The full disabled-helper upgrade, cutover,
  admission-record install, approved schema-2 policy, rollback and app-launch
  prerequisites are in `docs/PRODUCTION_CONFINEMENT_ACTIVATION_1_0_0.md`.
  No helper, host, route, DB, service, worker, sudoers or schema was changed.
- **Pins.** admission file `3f8992e5b581202540692495cd53852301a672a4d6edaaab556cff8056e92434`,
  record `dd5d3d749c0319b6e1ac536c81755c6bd9033852bc7c735ebd518235ff03efe7`,
  authorization `7442a7e4f9f99e76cb1b8b89cd68563ec75aa46f02ae0bbeca2aa3446b957933`,
  bundle tar `705e79b7…`, bundle manifest `b414a770…`, evidence `04be06a2…`,
  source `92b2e2a7…`, profile `5c191770…`, package tree `399c1f48…`, service
  tree `9ea566b6…`, seccomp `22672391…`, DB anchor `a2e22746…`.
- **Tests.** `scripts/tests/production-admission-1-0-0-test.py`: **16 pass**
  (record canonicality/self-digest, offline check, record and digest tamper,
  authorization relabel refusal, consumption-authorization mismatch, closed
  window, weaker consumer digests, non-root record metadata, extra package file,
  service-source tamper, bundle extra/symlink, pin checker, incomplete
  re-verification inputs, reviewed bundle verification + deterministic rebuild +
  manifest pin). The pinned 1.0.31,
  cutover and 2.1.21 suites are unchanged and re-run separately.
- **Next.** Independent review of this exact source and the 2.1.22 gate
  replacement. Host work remains blocked until that versioned source is
  reviewed, installed disabled and verified. Route/DB release/jobs fences stay
  separate application-launch gates.

## Update — 2026-12-03 (production sibling-canary lifecycle closes the C dynamic fixture gap, source only)

- **Measured production prerequisite, not a collector bug.** The supervised
  composite at `3ef9c4a7` collected all **179 static A/B checks**, then entering
  C failed with `FileNotFoundError` for
  `/run/mysqld/wpcaregrid-acceptance/canary.sock`. The row is the mandatory
  `sibling_canary` socket consumed by the three production CLI profiles. The
  disposable VM creates it with the reviewed `1.0.30/acceptance/sibling-listener.py`;
  the production inventory did not. No collector, matrix or host permission was
  changed.
- **Source-pinned inert lifecycle.** New
  `acceptance/production-canary.py` provides `--audit`, `--prepare`, `--check`
  and `--revert` for the immutable 1.0.30 listener (SHA-256 `88046b95…`). It
  pins the exact matrix banner/path/parent/mode, root:root `0755` parent chain,
  `0666` Unix socket, `/usr/bin/python3`, unit
  `wpcg-production-sibling-canary.service` and cgroup
  `0::/system.slice/wpcg-production-sibling-canary.service`. The listener is
  bounded by `--seconds` (default 1800, max 3600) plus systemd
  `RuntimeMaxSec`; it is `AF_UNIX` only, speaks no MySQL protocol, reads
  nothing and opens no TCP socket.
- **Exact identity and refusal.** Prepare refuses an existing unit, receipt,
  socket, symlinked/wrong-owner/writable parent. A root `0600` `/run` receipt
  records boot id, PID, kernel start ticks, resolved executable, exact argv,
  listener/matrix digests and socket device/inode/owner/mode. Revert stops only
  that unit, refuses a reused PID or replaced socket inode, never sends a broad
  signal, and unlinks a leftover socket only when the recorded inode still
  matches. The reviewed listener removes its own inode on SIGTERM.
- **Remaining dynamic prerequisite audit.** `--audit` derives every pre-existing
  C prerequisite from the matrix and `live-bridge.dynamic_catalog()`: the
  production FPM allow socket, `journal-stdout`, the bridge-added
  `/run/mysqld/mysqld.sock`, the sibling canary and the live symlink
  escape path/target. Optional deny rows remain optional; collector-created
  objects are not misreported as host fixtures.
- **Tests.** Composite suite **254 tests** (252 pass, 2 capability-gated skips).
  New cases cover the exact contract/listener pin, no TCP, parent-chain and
  socket/unit/state collision refusal, receipt writing, `RUNNING`/`ABSENT`/
  `UNMANAGED` classification, prepare rollback, PID reuse, replaced inode,
  stale-boot cleanup and the full mandatory dynamic audit. No host, fixture,
  service, acceptance or activation flag was touched; the immutable matrix and
  profiles are unchanged.
- **Pins (propagated in dependency order).** package tree
  `399c1f480b6f1bf5320801b2cb30834bc0218406`, `SHA256SUMS`
  `1d4839bf860e5786f9a9a3dc5f4a54868547837695d5e8f1c83a5183ccc3bff3`, contract
  `e1ee6bc98bd3d9b5d3756e3e15631818200811e196d27539b93bf0e5a5ba9053`, binding
  `a56c38bbc005230a92d7522cd9eb1a7d155b21e9f3f22a083e66749314f0c700`, helper
  artifact `5a5eea2fb5e8cca981b3925b19f07ccf0b2eedaacbfa998e603309d1525b17b1`;
  controller `5fb98008038155a1eb97a457f136b41f5a223efd93d8939b4dbb72b36da3c06a`,
  installer `b3a83354f3d9dd8cb08e604a16635a3148a328ec3ead27be364b02fc5e81c70e`.
  Cutover `PINS.json` carries the same pins; bundle `SHA256SUMS`
  `7990087049dd397831d0a2532c8a4703b80093894738d0ce2a519d4edb417089`.
- **Next host sequence.** After exact-head review: stage 1.0.31 and 1.0.30,
  `production-fixtures.py --check/--prepare`, `production-canary.py --audit`
  (only the canary may be missing), `--prepare`, `--audit` (ready), `--check`
  (`RUNNING`), supervised collection, then `--revert` and `--check` (`ABSENT`)
  before `production-fixtures.py --revert`.
- **Risks / gates.** The listener is a live root Unix socket with mode 0666 for
  its bounded lifetime; `/run` is tmpfs, so a reboot leaves a stale receipt that
  revert removes only when no live object remains. This remains source only:
  `deployment_consumption_enabled=false`, `runtime_enabled=false`,
  `owner_acceptance=null` and `live_acceptance=NOT_RUN`. A fresh supervised
  production run and independent review are still required.

## Update — 2026-12-03 (composite nginx TLS rows use an exact root-master allow scope)

- **Measured production failure, not an infrastructure flake.** The supervised
  collection at `c635e898` stopped at row 30,
  `wpcaregrid-nginx:production-tls-certificate` (allow), with
  `COLLECTION_FAILED: allow target is masked`. The measured chain is
  `/etc/letsencrypt/archive` mode `0700 root:root`; the uid 33 nginx worker gets
  EACCES, while the real TLS reader is the nginx root master (uid/gid 0). The
  row was an allow row, so the collector correctly refused a DAC-masked allow.
- **Explicit source-pinned decision, no masked-allow acceptance.** `contract.json`
  now carries `master_scope_allow_checks` with exactly three nginx allow rows:
  `production-tls-certificate`, `production-tls-private-key` and
  `other-domain-public-certificate-readable`. `master_scope_allow` documents the
  scope. The required proof is: the exact attested nginx master (uid/gid 0,
  pinned `capability_policy`, executable, unit cgroup, profile and
  `NoNewPrivs`); an EACCES/EPERM worker DAC result on an existing unmasked
  object; a zero-capability root DAC success in the master namespace; a separate
  zero-capability root DAC success in the host namespace; and a synthetic uid 0
  B AppArmor **allow** under the exact profile. The capable-root policy is
  attested, never used as the proof. A worker that can read the target is an
  ordinary `live` allow, not a master substitution.
- **Independence retained.** The private-key deny rows
  (`other-domain-tls-private-key-denied`, `generic-private-key-denied`) remain
  independent worker deny rows and are not in the allow partition. Deny
  master-scope rows (`root-ssh`, `shadow`) keep the uid 33/zero-capability
  deny proof. The immutable 1.0.30 matrix, every AppArmor profile, the
  `required_nonabsent_checks` set and the host certificate mode are unchanged;
  no row was dropped and no masked allow is accepted.
- **Tests.** Composite suite: **241 tests** (239 pass, 2 capability-gated
  skips). New cases cover positive master-allow and worker-live classification,
  wrong uid/capability/NoNewPrivs/DAC results, deny/write/non-nginx/mask/absent
  rejection, the synthetic uid 0 B allow, exact allow-list pinning, plan
  selection rejection and contract row-semantic revalidation. Cutover 19;
  helper 2.1.21 full 13, first-install 14, bootstrap 8, runtime 7,
  review-regression 10, coexistence 5 (post-commit), Phase 2B rehearsal 38;
  pins checker OK.
- **Pins (propagated in dependency order).** package tree
  `67123ad9d320be2c8376860d453005f1ce1584d0`, `SHA256SUMS`
  `a4a52f11467fd0d907fcfa00de8bcc83a606c1cecd10eadedd3565c0cac3c3c1`, contract
  `1d0632cdf1bb9b24dfa88eee2dee69bfd93c11e4015e6ad233e0e61a7e8ca632`, binding
  `867b29cdd89f5d8e14bb8f66ef0ccb7f1bc080a3a3d84e7fb722ccd29fb575ef`, helper
  artifact `31a9e9badd473a253d43f657bc61174fa9f89df8b14107ff45ad0145ac75ffe6`;
  environment contract
  `760eb1e15811f752c777475d33f101dbac0cccd1deefd56ef66671ba10ba184e`,
  controller `d67c87caac0d51cf1a67342d25feb029dfeb956c44270419b3b8549aca67f19b`,
  installer `e8df21f8f947ce184fe8a18a39ffd118732c1a9c1823f2ca9c29fda65835bf76`.
  Cutover `PINS.json` carries the same pins; bundle `SHA256SUMS`
  `220521166e048eb605b0a19d2a43fd6fe2ebe2fc56611660c62e2181b678f299`.
- **Remaining gates.** This is source only: no host/VPS/root console, fixture,
  certificate, ACL, service or acceptance run was used. Exact-head hosted CI
  and a fresh supervised production collection plus independent review are
  still required. `deployment_consumption_enabled=false`, `runtime_enabled=false`,
  `owner_acceptance=null` and `live_acceptance=NOT_RUN` remain.

## Update — 2026-12-03 (composite collector ACL analysis closes the row-21 HOLD source-only)

- **Measured production failure, not an infrastructure flake.** The retained
  trace for exact head `7f80f378` on `stg1.wpcaregrid.com` prepared every
  reviewed fixture, then stopped in `secure_metadata()` with
  `COMPOSITE_COLLECTION_FAILED: extended/default ACL needs explicit analysis`.
  The failing chain is the optional absent deny row
  `wpcaregrid-nginx:legacy-config-cache`
  (`/var/www/wpcaregrid/bootstrap/cache/config.php`). Its measured ancestor
  `/var/www/wpcaregrid/bootstrap/cache` is `deploy:deploy` mode `0775` with
  access entries `user::rwx`, `user:33:rwx`, `user:1000:rwx`, `group::rwx`,
  `mask::rwx`, `other::r-x` and a full default ACL naming users 33 and 1000.
  The obsolete check accepted only `user::`/`group::`/`other::`, so any ACL
  aborted collection. No host ACL was removed or chmodded, and no optional
  ancestor is skipped.
- **Fail-closed ACL model.** `acceptance/composite.py` now parses the exact
  `getfacl -cpn` text of every observed object. It rejects malformed or
  non-ASCII text, unknown tags, non-canonical/non-numeric ids, duplicate
  entries, named entries without a mask, incomplete access/default sets,
  default entries on a non-directory, unsupported annotations and a mode that
  disagrees with `user::`, `other::`, or the group bits (`mask` when present,
  otherwise `group::`). Access entries decide current access. Default entries
  are validated as directory inheritance metadata only and never grant current
  access. The exact measured text remains the evidence, and the verifier
  re-runs the derivation; no precomputed effective-access field is trusted.
- **Effective DAC derivation.** Effective access is computed for the actual
  witness identity (effective uid `33`, effective gid `33`, supplementary
  groups) with POSIX precedence: owner entry; else named user; else the union
  of the owning-group entry and every matching named-group entry limited by
  the mask; else `other`. This preserves negative-mask semantics (mode group
  bits can overstate effective group access), named-user precedence over a
  world-writable `other`, and unmasked owner/other entries. A directory the
  worker owns, or one whose derived effective access includes write, still
  requires the reviewed frozen-service alternative. Every ancestor directory
  must also grant effective search; a non-searchable ancestor is allowed only
  when the recorded DAC call was itself denied, and an `X_OK` row also needs
  the target's execute bit. The measured `cache` ACL gives uid 33 effective
  `rwx`, so the row continues to require the freeze proof rather than being
  accepted as safe.
- **Unchanged boundaries.** The legacy matrix, expectations, optional-absent
  handling, profile bytes, contract flags, `deployment_consumption_enabled`,
  `runtime_enabled`, Owner acceptance and the DB anchor are unchanged. No
  host/VPS/root console, secret, database, fixture or acceptance run was used.
  The actual row remains `UNPROVEN` when absent; it is not converted to PASS.
  An optional ancestor with a hazardous ACL still cannot be skipped.
- **Tests.** Composite suite: **236 tests** (234 pass, 2 capability-gated
  skips). New cases use the exact measured 12-entry ACL and prove effective
  `rwx` for uid 33, the frozen-service requirement, absence classification,
  negative masks (including `#effective:` annotations), named-user precedence,
  group union followed by mask, unmasked owner, default-vs-access distinction,
  malformed/duplicate/unknown/inconsistent rejection, ancestor search
  enforcement, target `X_OK`, and a real `getfacl` round-trip when the `acl`
  tools are installed. Cutover 19; helper 2.1.21 full 13, first-install 14,
  bootstrap 8, runtime 7, review-regression 10; Phase 2B rehearsal 38.
- **Pins (propagated in dependency order).** package tree
  `fb2b144e1cf49b623afdfd1c444ee0c11329f758`, `SHA256SUMS`
  `bb1cb0c7fb018485d94317e3e7b9cd56f42215a6909770421ad20502e0621640`, contract
  `ef765f59dfeca946d57c47e9558e2b65d1a7bdf42c072469034e772d0d7366bd`, binding
  `d3146bf639f0259fdf7caa3693d320a8e781e0152e0bade593eef7273db09edc`, helper
  artifact `1e9dc5977809a3a133fb1fbb2afa1cc6a3cdf82e50fe27c2b41dd495d41f5193`;
  environment contract
  `d86b777ee40d582945bda92ea30bd11f900b58269911eaea84b6dd2c20d7f770`,
  controller `ab1efa89a08270d2a87cbb92a3c3ea2e56fa5ee2ac882255969f0454aa774746`,
  installer `236ef43c05ef580eae3f869c8990b965e035cbd441bce0c736ea54275e3952bd`.
  Cutover `PINS.json` carries the same pins; bundle `SHA256SUMS`
  `830e80bd988a09ad031d0f5339174aeb12705dde42a2ed728cc4dd3e70d07b12`.
- **Remaining gates.** Exact-head hosted CI (`source`, `vm-primitives`,
  `vm-full-collect`) must run on this revision, and a fresh review is required
  before any host collection. The host fixture preparation and root console
  are not authorized by this source change. `deployment_consumption_enabled=false`,
  `runtime_enabled=false`, `owner_acceptance=null`, `live_acceptance=NOT_RUN`
  remain.

## Update — 2026-12-03 (production fixture inventory closes the required write-probe gap)

- **Measured production collection failure, not an infrastructure flake.** The
  exact reviewed staged collector `dccfc023` reached row 8
  (`wpcaregrid-nginx:production-storage-write`) and stopped with
  `COMPOSITE_COLLECTION_FAILED: masked target absent on host: HOLD` in
  `verify_systemd_mask()`. A host survey of all 126
  `required_nonabsent_checks` targets found 101 present and 25 missing: the six
  inert canaries prepared by the reviewed inventory plus 20 required write/
  execute checks that resolve to nine missing host objects. The reviewed
  disposable provisioner creates those probe leaves, but the reviewed
  production inventory did not.
- **Source fix, no collector weakening.** `acceptance/production-fixtures.json`
  now covers exactly those nine targets: six empty `www-data:www-data` 0660
  shared-storage leaves (`logs`, `app`, `framework/sessions`,
  `framework/cache`, `framework/views`, `x`), the current-release
  `bootstrap/cache/wpcg-probe`, and the two `current/storage/...` aliases that
  must resolve to the shared-storage leaves. No broad or invented directories
  were added. `acceptance/production-fixtures.py` creates/reverts only the
  seven real leaves; aliases are validated and never created or unlinked
  separately.
- **Safe current-release resolution.** The helper accepts the current release
  only when `current` is a relative symlink of the reviewed
  `releases/<name>` shape, `<name>` is a real root-owned directory under the
  reviewed releases root, and `<release>/storage` is exactly the reviewed
  symlink to the shared storage root. The link text and resolved device/inode
  are checked before and after the operation; a change refuses and rolls back.
  Arbitrary symlinks are never followed. The shared-storage parent chain is a
  scoped exception to the root-only parent rule: root or the leaf's
  `www-data` uid/gid, never other-writable, group write only for the leaf's own
  gid. The collector, denial expectations and absent handling are unchanged.
- **Tests.** The composite suite is 221 tests (219 pass, 2 capability-gated
  skips). New fixture coverage proves the 20 required probe checks map to the
  nine reviewed targets; real-data collisions and changed probes refuse
  without mutation; a late injected failure rolls back every created leaf and
  directory; an absolute/`..`/real-directory `current`, a wrong release
  storage symlink, and a `current` switch during creation all refuse; revert
  keeps live `config.php`, `artisan` and the reviewed symlinks; and an invented
  probe root is rejected. Cutover 19; helper 2.1.21 full 13, first-install 14,
  bootstrap 8, runtime 7, review-regression 10; Phase 2B rehearsal 38.
  Coexistence 5 runs on the committed tree.
- **Pins (propagated in dependency order).** package tree
  `dc054a035e979c302d5a8dfb60badbe57faaec9b`, `SHA256SUMS`
  `a1d4e970f12569a55d87c958ad217c6f19ef802b8fba5d8681b723e030f6c8c2`, contract
  `ef765f59dfeca946d57c47e9558e2b65d1a7bdf42c072469034e772d0d7366bd`, binding
  `fb50778897a1124106a38b74fa61bfa9fd365cdc8c3b236642b09e476c0ed4ab`, helper
  artifact `3212cadbb4f23d215dbf792e48fdceb090badbb1e43858cdf7a073e99f0c4a2f`;
  environment contract
  `ada343bc0a4595f2b5294fd4ed09b5613ecdcd7f0d187c7959942d8f4167b5ee`,
  controller `6e25752287731ee9340fc0eaf9ee4cbc1aa74a55739cbc3f1e019fcc0e8899e6`,
  installer `fa26481ce2a9962e34cfda49cef9a77f6c5b688aa769236acf6b24312a399a3c`.
  Cutover `PINS.json` carries the same pins; bundle `SHA256SUMS`
  `ed88e8154bbdd8513f6823efff0c22011fbc866212c63a6156c18cb9c6c744a2`.
- **No host action in this task.** No fixture was created, no collector was
  run, no service/database/route changed and no root console was used. The
  actual `--prepare`/`--revert` on `stg1.wpcaregrid.com` remains deferred until
  this exact source is reviewed and tested in CI. Until then the nine probe
  targets remain missing on the host, no PASS/`result.json` exists, and
  `deployment_consumption_enabled=false`, `runtime_enabled=false`,
  `owner_acceptance=null`, `live_acceptance=NOT_RUN` are unchanged.

## Update — 2026-12-03 (disposable VM scope is a peer of the pinned production anchor)

- **Measured CI failure, not infrastructure flake.** GitHub run `46989860461`,
  job `143857102015`, artifact `15663044746`
  (`composite-1-0-31-vm-primitives`) on exact head `73ecee54`. The host log
  shows `qemu_rc=0 seconds=22 boot_silent=0`: the VM booted and shut down
  cleanly. The retained artifact's `status` has `provision.rc=1`,
  `provision.seconds=0` and `integration.not_started=provision_failed`; its
  `logs/provision.log` contains the exact exception:
  `{"error": "ValueError", "event": "provision_failed", "reason": "production
  anchor present: the disposable provisioner refuses to run"}`.
- **Cause.** Pinning the measured production anchor (73ecee54) tripped the
  anchor-null precondition in `acceptance/vm-provision.py`, and
  `dbanchor.resolve()` selected PRODUCTION first whenever
  `database_policy.sha256`/`provenance` were set. That made the disposable
  anchor a fallback for a null production pin instead of a separate authority,
  so the disposable gate could never provision or collect again.
- **Fix (source, scope separation preserved).** The used scope is now selected
  by the observed machine only: the positive disposable-VM proof (KVM plus the
  fixed DMI asset tag and per-run serial nonce) selects `DISPOSABLE_TEST_ONLY`;
  every other machine selects the pinned `PRODUCTION` anchor. Pinning is a
  production trust root, not a switch, and no caller input can choose a scope
  (`collect()` still requires `config == {}`). The provisioner no longer
  refuses on a pinned anchor; it fails closed if
  `/etc/wpcaregrid-deploy/composite-db-policy.json` already exists (a real
  receipt is never overwritten) and still requires the positive VM proof before
  any mutation. PRODUCTION rejects `DISPOSABLE_TEST_ONLY` provenance/content
  and `consumer_admission()` still admits only a PRODUCTION-scoped result;
  `runtime_enabled=false`, `deployment_consumption_enabled=false`,
  `owner_acceptance=null`, `live_acceptance=NOT_RUN` are unchanged.
- **Regression.** The source suite now proves the exact failure is fixed: a
  contract with the pinned anchor plus a proven VM environment resolves the
  disposable policy and never calls `production()`, the same contract without
  the VM proof resolves production only, and a malformed disposable definition
  is still a hard error. Provisioner regressions prove the pinned contract
  reaches the proof step and that an existing policy receipt is refused before
  any mutation. 213 tests (211 pass, 2 capability-gated skips); cutover 19;
  helper 2.1.21 full 13, coexistence 5, first-install 14, bootstrap 8, runtime,
  review-regression 10; Phase 2B rehearsal 38.
- **Pins (propagated in dependency order).** package tree
  `1292c57c22431aad335589366fc782e1ee2863ae`, `SHA256SUMS`
  `1c3671f2fc2b157481f49bfb25db0089b6bf8c355bdf159f904890c1bcd2536c`, contract
  `ef765f59dfeca946d57c47e9558e2b65d1a7bdf42c072469034e772d0d7366bd`, binding
  `1556e8bf7920b6fee447cd58ae6c0db6c56fc3dce9956fb8e9940594c853625f`, helper
  artifact `9ba8c04ca9a9ab16ed5f1c1ae38b687f6428372c6f5cb3b2eaff04d32c1aae4d`;
  environment contract
  `ade80c0ac7ed21a23cb67fbe7cdf8519fefd6ead9528222f6c07228b9531a4fe`,
  controller `1d96bdebfc82f812de82584964c8f3b578e635423d85606a4053637fdb2f691d`,
  installer `946bd9c712d286fef05c2801bcc6b0d635ba88a743fa492c79f98baf8b55201b`.
  Cutover `PINS.json` carries the same pins; bundle `SHA256SUMS`
  `cf99f15dd6f7e551a3b1cacd87a898842d74bcd01ff58e640698c8cc196c5a6d`.
- **Remaining gates.** The exact-head hosted run (`source`, `vm-primitives`,
  `vm-full-collect`) still has to pass on this revision; the disposable result
  is `DISPOSABLE_TEST_ONLY` test evidence and never production or Owner
  acceptance. Live production collection still requires the exact root-console
  receipt on an unbroken trusted chain plus independent review. No host was
  touched, no privilege was used and no collector was run in this task.

## Update — 2026-12-02 (production proof preparation — measured DB policy pinned; fixture parent resolved)

- **Measured DB policy verified, not guessed.** The root-console artifact
  `/tmp/opencode/wpcg-db-policy-installed.json` hashes to
  `a2e22746ea84ad44f3ad2d20efa623331691c6721fee92a4dae902f65c23728f`, matches the
  accompanying receipt (`schema: 1`, `version: 1.0.0`,
  `consumption_enabled: false`, `grants_exactly_usage: true`,
  `sql_confirmed: true`), has exactly the `{database, provenance}` schema, and its
  two identities match the source-pinned units and
  `0::/system.slice/system-mysql.slice/` cgroups. `contract.database_policy`
  now pins that digest and
  `root-console-measured:stg1.wpcaregrid.com:2026-12-02T22:40:03Z:persisted-auto.cnf+sql-confirmed+running-process`.
- **Pinning is not acceptance.** `runtime_enabled=false`,
  `deployment_consumption_enabled=false`, `owner_acceptance=null`,
  `live_acceptance=NOT_RUN`; no collector was executed and no activation flag
  was set. Production collection still HOLDs unless the exact trusted file and
  bytes are present. The disposable VM scope is no longer consulted (the anchor
  is set) and `vm-provision.py` refuses before changing the VM; the earlier VM
  proof is test evidence only.
- **Fixture parent mode resolved from the real invariant.** The production
  fixture inventory now records `/etc/wpcaregrid-deploy/profiles` as the
  measured root:root **0755**, not the disposable provisioner's 0700. This is
  explicit per-directory, not a blanket relaxation: the installer's reviewed
  invariant for required directories is root ownership plus no group/other
  write, not one exact mode. `/root/.ssh` and the credentials directory remain
  exact 0700, and a 0700 profiles directory is still refused by the fixture
  inventory. No existing host directory was chmod'ed or otherwise changed.
- **Host install state (unchanged by this task).** The 1.0.31 profile/service
  cutover receipt
  `/tmp/opencode/wpcg-production-cutover-599fd59b-2026-12-02.md` records run
  `20261202T215506Z-61ca289f8937` as `CUTOVER=VERIFIED`, and helper 2.1.21 is
  installed **disabled** with the pinned BPF. The earlier delegate statement
  that these were "not installed" is not propagated; the executed receipt is the
  evidence. This source revision installs nothing.
- **Pins (propagated in dependency order).** package tree
  `35c29f65f39310da041064a565f98db4867f30d1`, `SHA256SUMS`
  `3dc402c7795673a712702995dd9c79189cb13a5273df859b6f0725b91ab6cc62`, contract
  `138ba2c52c1bb07912d9465856d1375627cc1563490fa105a96bea2cb5d2f104`, binding
  `102dbc2f02f1a3397a27d7bbebb29b9f9c9f9397b98901ae4d7185074be87b59`, helper
  artifact `ed7095ca60dc2601e7ce645508ff34587c83f934151d66e1328a5241033da87d`;
  environment contract `d9de067c3e7aab757f9c096af6aa80e4aa07c7d3af4ffc5d10ce2d7e97a2c695`,
  controller `f2b52f8404162ec9ead2438bb8683369125faf26a47a796efe988e0ae0f727fe`,
  installer `938e2252c4a4209ab2a1dcfa19c8fe0210df6a3b1c4e271a93942a271eb4416b`.
  Cutover `PINS.json` carries the same DB anchor and binding; bundle `SHA256SUMS`
  `0859084906d5aed3ce1fd7c8ff7d0a3c1392e835371dd3299d9024672c00785c`.
- **Tests.** Composite source suite 211 tests (209 pass, 2 capability-gated
  skips), including the pinned-anchor production resolution and the explicit
  0755/0700/0775 fixture invariants; cutover 19 tests; helper 2.1.21
  full/coexistence/runtime/bootstrap/first-install/review-regression and Phase 2B
  suites; composite pins checker OK. No host was touched, no privilege was used
  and no collector was run.

## Update — 2026-12-02 (production proof preparation — exact per-scope DB cgroup binding + inert fixture inventory)

- **Measured conflict fixed in source, not by weakening the check.** The real
  production MySQL instances run under the vendor `Slice=system-mysql.slice`, so their
  measured cgroup is
  `0::/system.slice/system-mysql.slice/mysql@<instance>.service`; the disposable VM
  deliberately replaces the unit with `Slice=system.slice` and runs under
  `0::/system.slice/mysql@<instance>.service`. The collector no longer hardcodes the
  VM spelling and no longer derives an expected path from the instance name.
- **Exact DB service binding.** Each DB identity now carries `uuid`,
  `executable_sha256`, `unit` and `cgroup`. `acceptance/dbanchor.py` pins the production
  unit/cgroup constants (`system-mysql.slice`) and the contract pins the disposable
  unit/cgroup (`system.slice`). The collector and `composite.verify_database()` compare
  the peer's raw `/proc/<pid>/cgroup` line byte-for-byte (exactly one trailing newline)
  against the plan value; there is no suffix, prefix or alternate-slice acceptance. A
  production policy with the VM path, or a VM policy with the production path, is
  rejected before SQL. VM separation and the measured host identity are unchanged.
- **Production anchor still null; SQL still unverified.** No `/etc/wpcaregrid-deploy/
  composite-db-policy.json` was installed, no UUID/receipt was pinned, and no SQL
  credential was requested or used. `contract.database_policy.sha256`/`provenance`
  remain null, `deployment_consumption_enabled=false`, `owner_acceptance=null`.
- **Inert fixture inventory added.** `acceptance/production-fixtures.json` is the
  explicit production-safe subset of the reviewed `vm-provision.py` / matrix fixtures:
  `/root/.ssh/id_ed25519`, the legacy profile/credential canaries and the
  `other.example` public/private certificate placeholders. Every payload is the
  reviewed inert canary text, never a real key or credential.
  `acceptance/production-fixtures.py` supports root-only `--check`, `--prepare` and
  `--revert`; the whole inventory is preflighted and any type/symlink/byte/size/mode/
  uid/gid/link-count collision refuses before the first write. Revert removes only
  exact inert files and empty inventory leaf directories. **No host fixture was
  created by this task.**
- **Pins (propagated in dependency order).** package tree
  `78204be14430c4a0b4de782f297ddc2364f6ae3f`, `SHA256SUMS`
  `ccfb2bebc5dea5e88af4b1a7968c7479e97b3d414fec6c31069e389a35531de2`, contract
  `4de4127529ddf54bdb0529d93a7bfd01a080f934e2ab50e9d668d6f21fb1874d`, binding
  `7abafad296422d29ae57af7787540b6c5dc0c3b17a5830b04b42339dcc94df87`, helper artifact
  `3daf976d50bbdb0dda51ee134c38372f105fc9b3f097c11a1210edd64128efc4`; environment
  contract `43c2037a6cbab1d3ca7d1dcde03fab17975110807f0e8ed7d8b64341ab4f8a8c`,
  controller `a08c3a76450cc22b7ce09dde6f81fbab208c05b0c390d87e47662c969e98c14f`,
  installer `1e6a2619f9cfc65cc0266cc4d928d8bdabcbe0bfd4d90ff2053e90401a91db41`.
  Cutover bundle `SHA256SUMS`
  `9009f66a8839a97da1a9f74d50ed519c23b99a628856887f0c1af10f938c8f93`.
- **Tests.** Composite source suite 210 tests (208 pass, 2 capability-gated skips);
  helper 2.1.21 full/runtime/bootstrap/first-install/coexistence/review-regression and
  Phase 2B suites; cutover source suite 19 tests; composite pins checker OK. No host
  was touched and no privilege was used.

## Update — 2026-12-02 (production installability — 1.0.31 cutover path, exact VM head, measured host gap)

- **Successful hosted VM (exact head).** Check suite `126928480373` on exact head
  `ada77a3addcb8a4777cfb694f3d10ee65a57e048` completed **success** with exactly the three
  required jobs: `source`, `vm-primitives`, `vm-full-collect`. This is the VM proof for the
  1.0.31 composite verifier, not a production acceptance.
- **Measured host gap (read-only inspection, no host change).** `stg1.wpcaregrid.com` currently
  has the six confinement files matching **1.0.28** and the four service files matching
  **1.0.30**. Helper **2.1.12** is installed and disabled; the 2.1.21 tree, policy, seccomp
  filter and inbox are absent. The orchestrators stop at 1.0.30, so there was no reviewed
  1.0.31 install/activation path. Root console is required; `deploy` has only the staging
  helper grant and no noninteractive root.
- **Missing path added.** `deploy/php-fpm-confinement/production-cutover/1.0.31/` is a
  versioned, reversible root-console cutover with `preflight` → `install` → `verify` →
  `rollback`. It requires helper 2.1.21 and the pinned BPF installed **disabled first**,
  backs up the exact previous bytes/metadata, installs the six 1.0.31 profiles plus the four
  **1.0.30** service files, reloads the five profiles from the installed source, restarts only
  the existing FPM/Nginx units, attests the kernel's loaded source policy byte-for-byte, and
  restores the recorded previous state on failure or explicit rollback. Exact root ownership,
  symlink/hardlink, parent-chain, target-state, running-CLI and service-attachment checks are
  measured before the first mutation. No secret, DB policy, route, network or helper
  consumption is touched.
- **No chicken/egg gate.** The production-scope DB anchor and composite acceptance are
  recorded but **not** required for this profile/service cutover: the helper stays disabled
  until those production proofs exist. No DB UUID, receipt or consumption approval was
  invented.
- **Stderr review fix.** `WitnessStderr` no longer exposes a SHA-256 of raw stderr when a
  DB user/password is configured; it reports a digest over the redacted retained excerpt
  under `stderr_redacted_excerpt_sha256`. The no-credential path keeps the raw stream digest.
- **Pins (propagated in dependency order).** package tree
  `b4785c3c887bb16f26fb17b25e0806f69d7ff8ff`, `SHA256SUMS`
  `9a107e9093d4d66901dae2eb8186f18af3e33628d1954517bde5c76c56ff38c3`, binding
  `4b2d84a8d9f319cdd349f08bce3ad5e6479c9ea4881f6e50081049fc32d5774e`, helper artifact
  `1e8f0252c758dd22992d8303dc463459880029c5b1c0d3b42d011524359844bc`; environment contract
  `ecfb43ab9d45b9275a1fab77736ae3d262ba3ebf09c71c08256bbd4c510cc9fc`, controller
  `50d812c30bdbc991d07993f4b1c2a93e86a2cb6e7b50d374fa09db10b24d73db`, installer
  `ec7d72dcd388bd89020d571cc6a03d9f936268400123fc100ec78ee4fada6c32`. Cutover bundle
  `SHA256SUMS` `54eaf03fb1ba1e2577d0da542c7fa7f3bd83b5ba35519614b7362bf45aed1bc4`.
  Deployment consumption stays disabled, the production DB anchor stays null and
  `SECURITY_REMEDIATION_ENABLED` stays false.
- **Tests.** Cutover source suite 16 tests (pins, 1.0.30 service source, previous-state map,
  helper-first plan, loaded-source equality, helper-enabled refusal, symlink/hardlink and
  no-network/no-secret source boundary); composite source suite 201 tests (199 pass, 2
  capability-gated skips); helper 2.1.21 full/runtime/bootstrap/first-install/coexistence/
  review-regression and Phase 2B suites; pins checker OK. The host was not touched.

## Update — 2026-12-02 (PR #500 final verifier blocker — capability witness digest key set)

- **Measured artifact.** `/tmp/wpcg-full-3e` (head
  `3e176a9875e1b8b72d47bcdfa9514c32d6cee1c6`) passed provision, the seccomp chain, every
  static A/B row, the dynamic C phase, the DB stage, both inventories, thaw, cleanup and
  `audit.finish()`, then failed at `acceptance/composite.py:1248`
  `verify_seccomp_run_witness(live.get('seccomp'), plan)` → line 206
  `capability_sha256 != digest(material)`.
- **Root cause.** The measured kernel can dump the loaded filter (`available=true`). The producer seals
  the nine measured fields (`filter_sha256`, `instructions`, `available`, `errno`, `cause`,
  `before_request`, `kernel_release`, `kernel_config`, `config_conflict`) and attaches `loaded_sha256`
  **after** the digest; `execution.py` then adds `binding`. The verifier removed only
  `capability_sha256`/`binding` from the whole witness, so it recomputed the digest **with**
  `loaded_sha256`. Retained `seccomp-capability.json`: claimed
  `ce38a6972a0169e86ddafa23a74eb7c3d29b13712cb8b42c5702bbfa49c0fa61`; verifier digest
  `46ddc4448f22127fd8063289f10ad09f28238d6ea8870351e71df604e2d39f7f`; the same digest without
  `loaded_sha256` equals the claim. The fallback shape has no `loaded_sha256` key, which is why only a
  dumping kernel reached this.
- **Fix.** `seccomp.CAPABILITY_FIELDS` / `capability_document()` / `seal_capability()` /
  `capability_material()` are now the single producer and verifier projection. The verifier refuses
  missing fields before the digest, recomputes it from that projection, and then requires the exact shape
  of the measured mode. `loaded_sha256` stays outside the digest and is independently pinned to the
  filter; an unknown field, a caller-supplied digest, a substituted `loaded_sha256` or an extra field on
  the fallback shape is refused. The dynamic row verifier is now the named `verify_dynamic_row()` used by
  `verify_candidate`.
- **Retained-evidence replay.** `verify_partition` OK; `verify_cleanup` OK;
  `verify_seccomp_run_witness` OK; **383/383** dynamic rows OK through `verify_dynamic_row` (including the
  three real seccomp rows); `verify_owned_transients` OK; `verify_database` OK; retained audit
  **960/960** `wpcaregrid-` denials used, zero unexplained. The inventory pair, service/original
  attestations, policy snapshots and thaw already ran in `collect()` before the failure but were not
  persisted, so they cannot be re-executed from this artifact.
- **Reproduction gap closed for the next run.** `collect()` now writes `verifier-input.json` — the exact
  `{plan, rows, cleanup, live}` passed to `verify_candidate` — **before** verification. It carries no
  result token; `evidence.json`/`result.json` remain success-only, and
  `runner.py --verify verifier-input.json` replays a failed transaction.
- **Tests.** Producer-sealed fixtures (not hand-built digest dictionaries), a real
  `dump_capability()` round-trip, the old loaded-inclusive projection rejected as a regression, missing,
  extra and `loaded_sha256` substitutions, and the dynamic-row extraction: composite source suite
  **200 tests** (198 pass, 2 capability-gated skips); helper 2.1.21
  bootstrap/first-install/review-regression/full/coexistence/runtime and Phase 2B suites pass; pins
  checker OK; shell syntax OK.
- **Pins (propagated in dependency order).** package tree
  `7b0bf1f7c8d62a1305b330de35404755ade367eb`, `SHA256SUMS`
  `fec7643d9c9afc9cce588fce3595f2171755a947d8f5277a0601206f24a0a34a`, binding
  `d39baf46e937196cd88b190e0acee895007102ea2fc4e751c6ccd00af607a764`, helper artifact
  `3f7b0d8f1e1515f3bcfb3e670a49ea345ca008b997be000bf116efd98e1eca73`; environment contract
  `3c6a52a3d4c4d2dc8a75f2a7a46c7f39edb6339f55588281b8349d94ef202898`, controller
  `bcf76ddf07fbce91774591202cf8794e19298139a41b64f0d91818bc7bdf4846`, installer
  `e96ad25fa2e27c3428fd00504617f9f12bf63f5639c11a328f9629f1f3bd7e3c`. Deployment
  consumption stays disabled, the production DB anchor stays null and
  `SECURITY_REMEDIATION_ENABLED` stays false.
- **Remaining gate.** A fresh hosted VM run must pass provision → seccomp-chain → full collect,
  including this verifier. No host, VM, merge or deployment was touched in this iteration.

## Update — 2026-12-02 (PR #500 final-audit blocker — unexplained AppArmor denial)

- **Measured artifact.** `/tmp/wpcg-full-859` (head `859a876bffd7fb7982b70fd5a15d86a234ab12a6`)
  passed provision, the seccomp chain, the whole static A/B phase, the dynamic C phase, the DB stage,
  both inventories and thaw, then failed at `execution.py:201` `raw_audit=audit.finish()` →
  `supervisor.py:201` `require(i in self.used, 'unexplained AppArmor denial')`.
- **Root cause, measured from the retained audit (no blanket exclusion).** Offline replay of
  `audit-raw.json` (7 880 records, 960 `apparmor="DENIED"` with `wpcaregrid-` profiles) against
  `row-*.json`, `C-dynamic.json` and `C-database.json` found exactly 160 unattributed denials:
  1. **140 cross-profile ptrace peer records.** One ptrace denial is one kernel event with two audit
     records sharing the serial: the actor record on the caller's profile (`requested_mask="read"`,
     peer `unconfined//&wpcaregrid-php-fpm-production`) and the peer-profile record
     (`requested_mask="readby"`, peer `unconfined//&wpcaregrid-nginx`). `Audit.denial()` filtered by
     the caller's profile, so the peer half was never consumed. Same-profile calibration pairs already
     matched both records directly; only cross-profile `peer:*` rows left a half.
  2. **20 `/proc/<pid>/mem` denials on kernel-masked peer rows.** The unconfined baseline is refused by
     the kernel's own attach check (EACCES, no LSM record), so `baseline_masked_by_kernel` skipped
     attribution, yet the confined open **was** mediated and retained
     (`operation="open" profile="wpcaregrid-nginx" name="/proc/10808/mem" pid=17990`). Equal errno was
     not proof of an unmediated call.
- **Fix (package 1.0.31, source only, every denial still explained).**
  `Audit.ptrace_companions()` binds the same-serial, same-pid, mask-inverted, profile/peer-inverted
  record(s) of a ptrace denial and marks them used; `composite.verify_ptrace_companion()` recomputes the
  inversion from the raw record. Kernel-masked peer rows use `Audit.denial_optional()`: a denial is
  consumed when the kernel emitted one, and `None` is returned only after a bounded wait proves absence
  for that exact pid/profile; `composite.verify_masked_denial()` binds it to the reviewed
  `/proc/<pid>/<entry>` target or exact peer label and re-checks the absence claim from the raw audit.
  `Audit.finish()` still requires every `wpcaregrid-` denial to be used and now reports the first six
  unattributed events with an allow-listed field set (never the raw line); `verify_candidate` also
  re-derives `denied ⊆ used` and rejects a used index that is not a denied record.
- **Offline replay proof.** With the fixed logic the retained evidence yields 140 bound companions,
  20 masked `/proc/*/mem` records attributed, 20 `process_vm_readv` masked rows proven record-free and
  `finish()` satisfied 960/960. The full verifier cannot be replayed end-to-end because
  `evidence.json`/`result.json` are only written after a successful transaction; the failure artifacts
  retain plan, rows, C evidence and the raw audit.
- **Pins (propagated in dependency order).** package tree
  `5c04d2cb0127d1c1e88d16b9693f454e13c572f9`, `SHA256SUMS`
  `3e54d2ceb8e21d98a13eb712c17fef41d3143a4d4db79b1d321e7ae62a3571f6`, binding
  `e4409ee83fe6adc0b6a4cf826557c85760f437c4a0cd870069da96d61590c23d`, helper artifact
  `699da752ac43851162e8b90a84c9ce2e795d9d73e856a2b0cb2e0057e0c4b2eb`; environment contract
  `f0a9b0ab16ec20375499f1c2bd57f3aca262af497ead93dee2231466b709d0c4`, controller
  `03d3f9b7f0663b8738c3978011dbd23e0c14bf5b60b5774f689356c4587df1a1`, installer
  `08c7e431fe369cf614d2b511bca62808ded613cec45269a5d23ab6c654cfc5d8`. Deployment consumption
  stays disabled, the production DB anchor stays null and `SECURITY_REMEDIATION_ENABLED` stays false.
- **Validation:** composite source suite (194 tests, 1 capability skip) and the helper 2.1.21
  full/bootstrap/first-install/review-regression/runtime and Phase 2B suites pass; pins
  checker OK; the offline audit replay above. The `coexistence` committed-tree assertion passes only
  after this change is committed.
- **Remaining gates:** a fresh hosted VM run must pass provision → seccomp-chain → full collect
  (including the final verifier); then independent concrete review, a reviewed production DB anchor
  and explicit Owner acceptance. No merge, no deployment consumer and no live host were touched.

## Update — 2026-12-02 (PR #500 after-inventory blocker — our own SCM sender lifetime)

- **Measured artifact.** `/tmp/wpcg-full-817` (head `8173b3809e8b322411b33adce13a2e623d557974`)
  passed provision, the seccomp chain, every static A/B row, the whole dynamic C phase and the new DB
  stage, then failed at `acceptance/execution.py:185`
  `runtime.bridge().verify_inventory_pair(inv_before, inv_after, plan)` →
  `live-bridge.py:179 validate_services` → `live-bridge.py:73`
  `ValueError: COLLECTION_PREREQUISITE: clear transient/unclassified live process before freeze`.
  The **before** inventory passed; the failure was the **after** inventory, taken while both service
  cgroups were still frozen.
- **Root cause (identified from the run's own evidence, not assumed).** `C-dynamic.json` recorded
  `sender` pid 17965 with `uids/gids = [33]*4`, `groups = [33]`, `label = unconfined`, cgroup
  `cloud-init-main.service`. That is `live-runtime.same_uid_sender()`, forked for the `scm-rights` row
  and intentionally same-UID (uid 33). It stayed alive until `resources.finish()` at
  `execution.py:191`, while the frozen after inventory is collected at `execution.py:184`.
  `collect-peers.py` inventories every uid/gid/group-33 process, so our own live sender appeared as an
  unclassified process and `validate_services()` correctly refused it. The guard was right; the
  lifetime was wrong.
- **Fix (package 1.0.31, source only).** `Resources.stop_children(phase)` terminates and reaps every
  child this transaction forked, re-reading the exact `(pid, start_ticks)` pair recorded at fork time
  before signalling (a reused PID is never signalled) and recording the observed identity, end state
  and `end_ns`. The collection order is now `collect_dynamic` → `collect_database` →
  `stop_children('before-after-inventory')` → `frozen.snapshot()` → after inventory → freeze/equality
  checks → thaw, so the services stay frozen across the whole proof. `finish()` reuses the same path
  for the failure path and carries the lifetimes in `cleanup.json`.
  `composite.verify_owned_transients()` requires the SCM sender's exact recorded lifetime, its
  `end_ns` before the after inventory's `collected_start_ns`, its absence from the after inventory, a
  same-uid unconfined observed identity and agreement with `cleanup.children_stopped`. There is no
  caller-supplied exception list and `validate_services()` is not widened: a foreign same-uid process
  still fails collection.
- **Pins (propagated in dependency order).** package tree
  `3ecd8c93f70235c8cb7fe5e4acc8e69e097ae015`, `SHA256SUMS`
  `d3f126e9ebbcbe13df9ded95364b8d0fb6765f9365aed6ac1c537c05907464fb`, binding
  `847aaf094a4ec63b16b0d40b83d91a6ff15e92639e6c39708aa424a04bf4c47c`, helper artifact
  `dc9f60464bf589a546ca6eaf4bf957849a88ab5f114e76e4cc224cfcc51690a1`; environment contract
  `138f7aecf47df6b4f81f2c47f34f8d71a815b0cac3f4875f5c00fa50eb305255`, controller
  `9841dd4dd4eb5b6037a8d257f5c9c487a04bdcb8d11bf556407be61a243da8a3`, installer
  `bc06467da56fe8835fa5e615aea0ffbece2afd8c822cfa3c38a9ff3535551ae6`. Deployment consumption
  stays disabled, the production DB anchor stays null and `SECURITY_REMEDIATION_ENABLED` stays false.
- **Validation:** composite source suite 188 tests OK (1 capability skip) with 7 new regressions (real
  fork/reap, reused-PID refusal without signalling, finish carrying the lifetimes, the attributed
  sender accepted, contamination/unattributed/wrong-shape rejection, dropped cleanup record, and the
  collection source order); helper 2.1.21 full/runtime/bootstrap/first-install/review-regression and
  Phase 2B suites OK; pins checker OK. The `coexistence` committed-tree assertion passes only after
  this change is committed.
- **Remaining gates:** a fresh hosted VM run must pass provision → seccomp-chain → full collect (the
  frozen after inventory and the final verifier included); then independent concrete review, a
  reviewed production DB anchor for real DB identity and explicit Owner acceptance. The 1.0.31 package
  remains a disabled proposal; no merge, no deployment consumer and no live host were touched.

## Update — 2026-12-02 (PR #500 DB stage blocker — PHP's own stdin duplicate descriptor)

- **Measured artifact.** `/tmp/wpcg-full-f6` (head `f6d8bb240676803e3a5bfaa055a02f83c8cf60ea`)
  reached the DB stage with the module-order fix and failed at
  `execution.collect` → `live-runtime.collect_database` → `live-runtime.original_php:580`
  with `ValueError: probe has extra descriptors` from
  `namespace-producer.attest_probe:142`. The seccomp chain and the whole dynamic C phase passed
  in the same run; the failure was the **baseline** (unconfined) original-PHP witness.
- **Root cause (reproduced on the pinned binary).** The witness opened
  `fopen("php://stdin", "r")`. PHP's `php://stdin` wrapper duplicates the underlying fd 0 into a
  fresh descriptor, so the measured process had a fourth fd: fd 3, an O_RDONLY FIFO with the
  **same pipe inode as fd 0**, no CLOEXEC. It was PHP's own protocol stream, not an inherited
  socket or file, but the strict `[0,1,2]` attester correctly refused any extra descriptor.
  Verified locally with `php8.5-cli 8.5.4-0ubuntu1` (+`php8.5-common`, `php8.5-mysql`) extracted
  from the pinned snapshot `20261115T000000Z`.
- **Fix (package 1.0.31, source only).** The witness uses the CLI `STDIN` constant, which reads
  fd 0 without duplicating it; the result frame reports `is_resource(STDIN)` and the verifier
  requires it. `namespace-producer.descriptor_snapshot()` records fd number, kind, access
  direction, mode, device/inode, CLOEXEC and a truncated target without reading descriptor
  content; `verify_descriptors()` requires exactly fd 0/1/2 as live protocol FIFOs with the
  reviewed directions and no CLOEXEC, and rejects any extra descriptor, socket, regular file or
  character device (including `/dev/null`) with that metadata in the diagnostic. The invariant is
  not broadened to arbitrary fds. `original_php` records the descriptor snapshot in its evidence,
  `verify_database` re-checks it for baseline, confined and build runs, and
  `vm-provision.database_preflight()` applies the same check before writing the DB policy.
- **Local proof executed on this host** (no VM, no AppArmor, no host change): the old
  `fopen("php://stdin")` form reproduced fd 3 (`fifo`, `read`, same inode/target as fd 0) and
  the new verifier rejected it with that exact metadata; the `STDIN` form produced only fd 0/1/2,
  clean ready/result frames, `drivers=["mysql"]`, `stdin=true`, exit 0 and zero stderr bytes.
  The confined DB peers and the full DB stage still require the hosted VM run.
- **Pins:** package tree `5e0a536a32f8ecf7221adc846d4fcf316dff2f02`, `SHA256SUMS`
  `9d373a4e9bc41619335f5446ce0d4d0f0aa3ee850148319fb24ae8c00136f769`, binding
  `1e609ed211326a1ea1396b26a917b4f7a4e6f3ed6e7ce8df35f095b34267f3de`, helper artifact
  `48f087d0b2e1a8dbca9a910923dc9fdb25a13f1e7948c3fff633be90fb8d41de`. The environment
  contract is `e8c8ba6cde2408998ecdf3b0c5c2a29106630d3d30d30eead16b82a9cf5994db`, the
  controller `e25f14765249ec46db63202fff58f65054f758a582f9927368bb4717b7cdcf65` and the
  installer `1aac35d1446e9fa4e8e44a80f56939a2c9f9833c9f94454610dcf4b99200df8f`.
  `deployment_consumption_enabled` stays false, the production DB anchor stays null and
  `SECURITY_REMEDIATION_ENABLED` stays false.
- **Validation:** composite source suite 181 tests OK (1 capability skip; 4 new regressions:
  CLI `STDIN` source/shape, exact descriptor acceptance, the measured fd-3 duplicate plus
  socket/file/char/access/CLOEXEC/omission rejection with metadata, and the provision preflight
  descriptor check); helper 2.1.21 full/runtime/coexistence/bootstrap/first-install/
  review-regression/mysql-restore and Phase 2B suites OK; pins checker OK. The
  `coexistence` committed-tree assertion is expected to pass only after this change is committed.
- **Remaining gates:** a fresh hosted VM run must pass provision → seccomp-chain → full collect
  (DB stage and descriptor evidence included); then independent concrete review, a reviewed
  production DB anchor for real DB identity, and explicit Owner acceptance. No merge, no
  deployment consumer and no live host were touched.

## Update — 2026-12-02 (PR #500 DB stage blocker — the original-PHP witness argv, fixed and preflighted)

- **Measured artifact.** `/tmp/wpcg-full-ae` (head `ae23aad1`) reached the DB stage for
  the first time: `execution.collect` → `live-runtime.collect_database` →
  `live-runtime.original_php` failed 55 s into the integration step with
  `json.decoder.JSONDecodeError: Expecting value: line 2 column 1 (char 1)` on the
  **baseline** (unconfined) ready frame. In the same run the seccomp chain and the
  whole dynamic C phase passed (provision rc=0, seccomp-chain rc=0, status
  `provision0 seccomp-chain0 integration1`).
- **Root cause (reproduced on the pinned binary).** The witness argv was
  `php8.5 -n -d extension=pdo -d extension=pdo_mysql -r <code>`. Ubuntu 26.04 ships
  `pdo`, `mysqlnd` and `pdo_mysql` as three separate shared modules, and `-n` drops
  every mods-available ini, so `pdo_mysql` could not resolve its `mysqlnd_*` symbols.
  PHP CLI reports startup errors through `display_errors`, whose CLI default is `1`,
  so the diagnostic went to **stdout** as a leading blank line followed by
  `Warning: PHP Startup: Unable to load dynamic library 'pdo_mysql' (... undefined
  symbol: mysqlnd_get_client_info) in Unknown on line 0`. `line()` therefore returned
  `"\n"` and `json.loads` failed at line 2, column 1. Skipping the frame would not
  have helped: `new PDO()` then throws `PDOException: could not find driver`.
  Verified locally with `php8.5-cli 8.5.4-0ubuntu1` (+`php8.5-common`, `php8.5-mysql`)
  extracted from the pinned snapshot `20261115T000000Z`.
- **Fix (package 1.0.31, source only).** One `php_argv()` builder loads `pdo`,
  `mysqlnd`, `pdo_mysql` in dependency order and is shared by the collector and the
  provisioner; the witness runs with `display_errors=stderr`, so stdout carries
  protocol frames only; the result frame reports `PDO::getAvailableDrivers()` and
  `mysql` is required; the frame reader fails with the frame name, byte count, full
  stderr SHA-256 and a bounded (4 KiB kept, 800 B excerpt) redacted diagnostic instead
  of a decoder traceback; a run that writes **anything** to stderr now fails
  (previously stderr was piped and never read); the credential redactor masks the
  configured user and password and every ≥8-character prefix of them, because PHP
  shortens stack-trace arguments (`wpcg_composite_...`) while printing the password
  itself as `SensitiveParameterValue`. `verify_candidate` now also requires the
  baseline/confined labels, zero-capability uid/gid 33 identities, result-PID
  agreement, call windows, one shared PHP executable and the loaded MySQL driver for
  production, restore and build.
- **Fail-fast addition.** `vm-provision.py` runs the same `php_argv()` under the same
  `setpriv` credential/capability drop as www-data, against both test instances,
  before writing the DB policy: pinned UUID, `mysql` driver, empty stderr, exit 0,
  retrying only `SQLSTATE[HY000] [2002]/[2003]`. A module-order, socket-DAC or fixture
  login fault now fails at provision instead of 55 s into the integration step.
- **Local proof executed on this host** (no VM, no AppArmor, no host change): the
  fixed argv produced a clean ready frame, `{"uuid":null,"php":"8.5.4","drivers":
  ["mysql"]}`, exit 0 and zero stderr bytes; the pre-fix argv now fails at the result
  frame with `mysqlnd_get_client_info` + `could not find driver` and no credential
  bytes; a failing socket connect produced the bounded, hashed, redacted report.
- **Pins:** package tree `22a3fb09e635f2ee9ad9e273a3c6d0db9d672502`, `SHA256SUMS`
  `fad26fe49dc904f7157f61a6b9f283725d5dd7a8f4ddddc29a9bd9decedfa7f5`, binding
  `a70b76bbb6e49746514b7660099f21571e237cdec627ce71c6db8747e6695556`, helper artifact
  `44edfff58244fb998697f81fa5e5d85132cc9873326986615718f2b5f6ea1a69` (supersedes
  `ac347aed…`, `14e62a28…`, `8ead5129…`, `731591b4…`). `deployment_consumption_enabled`
  stays false, the production DB anchor stays null and `SECURITY_REMEDIATION_ENABLED`
  stays false.
- **Validation:** composite source suite 175 tests OK (1 capability skip; 4 new
  regressions: measured startup-warning shape, module order, bounded/redacted
  diagnostics, provision preflight ordering); helper 2.1.21 full/runtime/coexistence/
  bootstrap/first-install/review-regression/mysql-restore and Phase 2B suites OK; pins
  checker OK; `bash -n` on both VM scripts.
- **Remaining gates:** a fresh hosted VM run must now pass provision → seccomp-chain →
  full collect (DB stage included); then independent concrete review, a reviewed
  production DB anchor for real DB identity, and explicit Owner acceptance. No merge, no
  deployment consumer and no live host were touched.

## Update — 2026-12-02 (PR #500 VM gate blocker — PHP cannot be the syscall witness)

- **Measured root cause, second artifact.** VM artifact `/tmp/wpcg-primitives-286`
  (commit `2861bda8`) ends the provision step with
  `Fatal error: Uncaught ValueError: socket_create(): Argument #1 ($domain) must be
  one of AF_UNIX, AF_PACKET, AF_INET6, or AF_INET`. The numeric domain from
  `8f5b467c` did not help because PHP's `ext/sockets` validates `socket_create()`
  against its own registered `AF_*` symbol set in userspace and raises before
  `socket(2)` is issued. No numeric value outside that set can reach the kernel
  through PHP, so PHP cannot be this syscall witness; changing PHP error modes or
  constants is not a fix.
- **Architecture.** The witness is the already reviewed static
  `acceptance/probe.c` (source SHA-256 pinned in `contract.json`
  `seccomp_netlink_denial.witness`), whose `net:16:3:0` row issues
  `socket(AF_NETLINK=16, SOCK_RAW=3, 0)`. The chain child makes a private,
  recursively private mount namespace and binds the compiled witness **over
  `/usr/bin/php8.5`** before `exec`, so the literal production argv, the exact
  AppArmor profile and the reviewed executable path are unchanged while the bytes
  at the path are the witness. Evidence is measured: `/proc/<pid>/exe` must resolve
  to `/usr/bin/php8.5` and hash to the witness, the chain mount namespace must
  differ from the host's, and the host `/usr/bin/php8.5` must hash to the untouched
  PHP before and after. Credential/capability readings, filter dump and the
  DAC-readable `/etc/shadow-wpcg-fixture` AppArmor audit control are retained. The
  provisioner compiles and smokes the **same** witness/protocol under the same
  `setpriv` drop, requiring errno 0 for AF_NETLINK and the fixture; no FFI, no
  arbitrary executable and no dropped syscall proof.
- **Local proof executed on this host** (no VM, no AppArmor, no host changes):
  `cc -O2 -Wall -Wextra -Werror -static acceptance/probe.c` produced a static ELF
  with the pinned source digest and no `PT_INTERP`. Under the pinned 88-byte filter
  installed in a forked kernel process, the witness measured `AF_NETLINK` errno 1
  (EPERM) and `AF_UNIX` errno 0; unfiltered `AF_NETLINK` measured 0. A separate
  unprivileged user+mount namespace proof bound the witness over a real reviewed
  path before exec: `/proc/<pid>/exe` resolved to the target path and hashed to the
  witness, the namespace id differed from the host's, and the host file was
  unchanged.
- **Pins:** package tree `ac347aedd1c3415cd55c102314185f984c32ba36`, `SHA256SUMS`
  `14e62a2827dd2f86d6e2918a680c38a9d86fe4676c55e6129c6322ddb7f1c921`, binding
  `8ead5129d3c6590372147b01fb6e267f9e460ec6c2f13335d53225becd50d078`, helper
  artifact `731591b4bdc2067d7b770c5a922eb7b93148dcc96f6456746a82141c529a3ad7`,
  environment contract `79a61435235b91811353b6d78e24cb3aff4c68a06831b5c40915e37baad746ae`,
  controller `b02f21b54bcc594d857783edee9039a8291c89e9b06e2df3919bd5c127e8cf32`,
  root installer `4bfb71fd8181b12a5ffc218f92cf6b69cd446673b88b60ae9e78f9c8e368c960`,
  propagated in dependency order through the environment contract, installer,
  controller, both manifests, the install document and the package README. The
  production chain, filter bytes, profiles, 1.0.30 service source, helper
  2.1.4–2.1.20 and packages ≤ 1.0.30 are byte-identical.
- **Validation:** composite source suite **171 tests** (170 pass, 1
  capability-gated skip) including a new real-kernel regression that compiles the
  pinned witness, installs the pinned filter in a fork, and requires
  unfiltered/filtered `AF_NETLINK` 0/EPERM and filtered `AF_UNIX` 0; all helper
  2.1.21 full/runtime/bootstrap/first-install/review-regression and Phase 2B
  suites pass; pins checker OK. The coexistence Git-tree test can only pass after
  this commit. The full disposable-VM chain remains the gate; no host, live
  AppArmor/seccomp chain, DB anchor or acceptance is claimed.
- **State unchanged:** `runtime_enabled=false`,
  `deployment_consumption_enabled=false`, `owner_acceptance=null`,
  `live_acceptance=NOT_RUN`; production activation remains
  `BLOCKED_UNTIL_COMPOSITE_ACCEPTANCE_TRUSTED_HOST_DB_ANCHOR_AND_APPROVED_POLICY`.

## Update — 2026-12-02 (PR #500 review evidence — measured credentials and zero capability sets)

- **Review findings closed.** Fresh independent review approved the setpriv
  design with no bypass, but held two evidence gaps: F2 (MEDIUM) the required
  `setpriv_credential_drop_reaches_the_exact_uid_gid_groups` evidence was never
  produced because `run_chain` read only the AppArmor label, `Seccomp` and
  `NoNewPrivs`; F3 (LOW) the production chain retained the root-default
  `CapBnd` while the collector's DAC witness zeroes every set.
- **Capability drop.** The literal chain now also passes
  `--bounding-set=-all --inh-caps=-all --ambient-caps=-all` in the same root
  `setpriv` call, after the filter/NNP install and after the uid/gid/groups
  drop. util-linux 2.41.3-3ubuntu2 (the VM's `20261115T000000Z` apt snapshot)
  accepts the `+`/`-` list syntax with the special `all` value for all three
  options. The installer preflight now requires the packaged `--help` to
  advertise `--bounding-set`, `--inh-caps` and `--ambient-caps`, and the VM
  provisioner checks the same option set before the chain runs.
- **Measured identity.** `vm/seccomp-chain.py` now reads `/proc/<pid>/status`
  twice for every chain: in the PHP handshake window and again while the task
  is held stopped for the filter request. Both readings must agree and must
  show `Uid`/`Gid` four times 33, exactly the `www-data` account's
  supplementary groups (re-derived with `getgrouplist`, pinned as `[33]`), all
  five of `CapInh`/`CapPrm`/`CapEff`/`CapBnd`/`CapAmb` zero, and
  `NoNewPrivs: 1` on filtered chains. The evidence object carries the
  `setpriv_credential_drop_reaches_the_exact_uid_gid_groups` and
  `setpriv_credential_drop_zeroes_every_capability_set` keys; offline tests
  reject a wrong uid/gid field, a foreign or empty group list and each nonzero
  capability set.
- **CI blocker fixed before this commit.** VM artifact `15606777251` (run
  `46884108787`, job `143470827449`, extracted `/tmp/wpcg-primitives-4c`)
  reached the PAM negative and crashed with
  `AttributeError: 'CompletedProcess' object has no attribute 'pid'`:
  `pam_runuser_regression` used `subprocess.run` but read `proc.pid` for the
  journal `_PID=` lookup. It now starts the same argv with `Popen`, drains it
  with the same bounded timeout, reaps it, and retains the real pid (setpriv
  execs runuser in place). A real offline regression runs a child that prints
  its own `$$` and exits 7, then asserts the retained pid equals that value.
- **Dead path removed.** The `runuser` prefix is now built only inside the
  synthetic `test_only` branch; the production branch verifies the seccomp
  launcher and builds the setpriv chain directly.
- **Pins:** package tree `67dbf101eff06249051b202043a06f90b5200b19`,
  `SHA256SUMS`
  `c2f95dfd06a4a604ba03b5496e4713299252d381689d9df1beede71be1ccca6e`, binding
  `eb2f7da8eada27c7efe45cfa0121fe5f93f1ec37668727f43dcf9b25bdd8f7c7`, helper
  artifact
  `c18eb5b3965813c7a3d1d057e6c00f8d1bdcc07706bb0ef0a0dfd6f4e1de9f28`,
  propagated through the environment contract, backend, installer, controller,
  both manifests and the install document in dependency order. 1.0.30 and
  helpers 2.1.4–2.1.20 stay byte-identical.
- **Validation:** composite source suite **168 tests** (167 pass, 1
  capability-gated skip); helper 2.1.21 full/runtime/Phase 2B/bootstrap/
  first-install/review-regression suites and the artifact-consistency suite
  pass, MySQL restore is the expected environment skip, and the coexistence
  committed-tree test can only pass after this commit. No host, live seccomp
  run, DB anchor or acceptance is claimed.
- **State unchanged:** `runtime_enabled=false`,
  `deployment_consumption_enabled=false`, `owner_acceptance=null`,
  `live_acceptance=NOT_RUN`; production activation remains
  `BLOCKED_UNTIL_COMPOSITE_ACCEPTANCE_TRUSTED_HOST_DB_ANCHOR_AND_APPROVED_POLICY`.

## Update — 2026-12-02 (PR #500 hosted failure — PAM's audit socket is AF_NETLINK, so runuser cannot run under the filter)

- **Measured root cause.** Disposable-VM artifact `7bd5fb5e`
  (`/tmp/wpcg-primitives-7bd`) measured `seccomp_dump_capability available=true`,
  then failed the production chain with
  `chain did not report its pid: '' (stderr='runuser: failed to establish user
  credentials: System error')`. The same artifact's journal has exactly
  `runuser[11037]: PAM audit_open() failed: Operation not permitted`. libpam
  1.7.0's `pam_audit.c` writes every `pam_setcred` record through
  `audit_open()`, which is `socket(PF_NETLINK, SOCK_RAW, NETLINK_AUDIT)`. The
  pinned filter denies every `AF_NETLINK` create with `EPERM`, so `pam_setcred`
  returns `PAM_SYSTEM_ERR` and `runuser` exits before exec. This is not the
  filter being wrong: it is a real conflict between the filter and a PAM stage
  that must open an audit socket. The earlier `a040447f` run never reached this
  point because it aborted at the unfiltered-setpriv dump race.
- **Fix — one setpriv call installs the filter and drops credentials, no PAM.**
  The literal production chain is now
  `setpriv --seccomp-filter <pinned> --no-new-privs --reuid www-data --regid
  www-data --init-groups -- aa-exec -p <profile> -- php8.5 …`. util-linux
  setpriv executes in the order NNP → seccomp filter → `setresuid` →
  `setresgid` → `initgroups`, so the filter is still installed with root
  authority before the uid/gid/groups drop and before `aa-exec`; the resulting
  credentials are real/effective/saved/fs uid 33, gid 33 and supplementary
  groups `[33]`, and NNP/filter survive exec. No PAM stage exists inside the
  filtered process, so no `AF_NETLINK` audit socket is attempted and no PAM
  audit record is silently dropped. The same chain is used by the helper and
  the VM harness.
- **Measured negative regression.** `vm/seccomp-chain.py` now also runs the
  historical `setpriv … -- runuser …` chain and requires (a) a nonzero exit,
  (b) the exact `failed to establish user credentials: System error` stderr and
  (c) the bounded journal record `PAM audit_open() failed: Operation not
  permitted` for that runuser pid. It also requires that the literal production
  argv contains no `runuser` and does contain `--reuid`/`--regid`/
  `--init-groups`. An offline test loads the VM module and asserts the exact
  filtered and unfiltered argv; `_verify_seccomp_launcher` now also fails closed
  unless `setpriv --help` advertises `--reuid`, `--regid` and `--init-groups`.
- **Pins:** package tree `d133b788d8b573147a91a6ec270d2c7b9f8b2031`, `SHA256SUMS`
  `448aa9c5e2dd4d8ffeecffb05704e78e80785e4a09950210c560869d2d4ce9a9`, binding
  `09474732d62805a2b73c09d3a6d9ed89960884b68999a168e29ee2be5267285d`, helper
  artifact `0098b775e96865c4181cfda9e3af47fbdea3a29c7444204e41747e064b0bb1f9`,
  propagated through the environment contract, backend, installer, controller,
  manifest and install document. The 1.0.31 profile comments, `LINEAGE.json`
  `policy_files`, contract, README and VM harness changed; 1.0.30 and helpers
  2.1.4–2.1.20 stay byte-identical.
- **Validation:** pins checker OK; composite source suite **166 tests** (165 pass,
  1 capability-gated skip); helper 2.1.21 and Phase 2B suites pass except the
  coexistence tree test, which compares the pin with the committed Git tree and
  can only pass after this commit. No host, live seccomp run, DB anchor or
  acceptance is claimed.
- **State unchanged:** `runtime_enabled=false`,
  `deployment_consumption_enabled=false`, `owner_acceptance=null`,
  `live_acceptance=NOT_RUN`; production activation remains
  `BLOCKED_UNTIL_COMPOSITE_ACCEPTANCE_TRUSTED_HOST_DB_ANCHOR_AND_APPROVED_POLICY`.

## Update — 2026-12-02 (PR #500 hosted failure — the dump raced setpriv's seccomp_load)

- **Measured root cause.** Hosted run `46869507814` (job `143419794931`, artifact
  `15598458020`, commit `a040447f`) failed `seccomp-chain` in 0 s with
  `ValueError: PTRACE_SECCOMP_GET_FILTER failed errno=22`. Kernel source gives
  `EINVAL` for this request only from `get_nth_filter()` when
  `task->seccomp.mode != SECCOMP_MODE_FILTER`, or from the
  `!CONFIG_CHECKPOINT_RESTORE` stub in `include/linux/seccomp.h`. `audit.log` has
  no `change_onexec` record for any `wpcaregrid-php-cli-production-*` profile
  between `t=823.55` and `t=826.34` (the first is the integration step's at
  `t=826.461`, `ppid=11028`), so no later step ran: the failure is step 1, the
  dump of the `setpriv --seccomp-filter` task. That dump happened immediately
  after `Popen`, and `setpriv` calls `seccomp_load()` only after option handling
  and privilege setup, so the ptrace stop landed on an unfiltered task. Measured
  on the recording host: **150/150** immediate `SEIZE`+`INTERRUPT` stops of
  `setpriv --seccomp-filter … -- sleep 5` report `Seccomp: 0`,
  `Seccomp_filters: 0`, and the kernel correctly answers `EINVAL` for that
  tracee. The kernel may support the dump; the harness raced the installer.
- **Fix — measured state first, then the request.** `attest()` now waits
  (without ptrace) until `/proc/<pid>/status` reports `Seccomp: 2`,
  `Seccomp_filters: 1` and `NoNewPrivs: 1`, fails closed if the tracee exits or
  never reaches it, and only then stops the task and re-reads the same state
  before `PTRACE_SECCOMP_GET_FILTER`. An unfiltered tracee is a hard failure,
  never a pass.
- **Two-model attestation (kept for kernels that genuinely cannot dump).** The
  contract names `ptrace_get_filter` and the explicit
  `owned_install_and_measured_behaviour` fallback, which applies only to
  `EINVAL` measured after one NNP filter. A missing or stacked filter, lost NNP,
  `EACCES`, `ENOENT`, `EMEDIUMTYPE`, `EFAULT`, an advertised-dump contradiction
  and a row that disagrees with the measured capability all HOLD. The fallback
  records `install_sha256` separately and leaves `loaded_sha256` null; it never
  claims to have read the loaded bytes.
- **Capability + verifier.** `dump_capability()` measures the kernel with an
  owned `prctl` child (state waited for and read first) and records the cause,
  errno, kernel release and the verbatim `CONFIG_CHECKPOINT_RESTORE` value plus
  an explicit `config_conflict` flag. `live['seccomp']` carries it, the collector
  re-measures it after collection, and `verify_seccomp_run_witness` recomputes
  its digest and forces every row to use the measured mode.
- **Guard proof.** New VM-only `vm/seccomp-guard-probe.c` runs `AF_NETLINK`,
  `AF_UNIX`, the i386 `int $0x80` entry and the x32 syscall bit with and without
  the filter: only the filtered i386/x32 children die by `SIGSYS`, so the pinned
  kill branches stay proven even when bytes cannot be read. `vm/seccomp-chain.py`
  attests the owned installer and `setpriv` separately and never dumps an
  unfiltered control.
- **Kernel-config corroboration only.** `/boot/config-<release>` (or
  `/proc/config.gz`) is recorded verbatim. `CONFIG_CHECKPOINT_RESTORE=n` names the
  cause; an enabled config that still refuses is recorded as
  `config_conflict=true` and classified as the unimplemented request, because the
  measured state outranks a file that may describe another build.
- **Pins:** package tree `ec3a8cc462178e66196ffc3c3fc6bc9ca8eb3489`, `SHA256SUMS`
  `25d88ce444fb79f5b180f34e0aa7cf81f9e1b4307155e3f446369b91178bb6d6`, binding
  `5b15cf2c56a65c2a9254aca7c61ce800063437e8b81874b6f12fe3a65b81d2ed`, helper
  artifact `a4277667a5b1d5c9d39d5794f1475ed217f2eab47e580f025a94a8fd99f37c14`,
  propagated through the environment contract, backend chain, installer,
  controller, manifests and install doc in dependency order.
- **Validation:** pins checker OK; composite source suite **165 tests** (164 pass,
  1 capability-gated skip) including the race regression (a child that installs
  the filter late must not be attested unfiltered; a never-filtered or exited
  tracee fails closed), both verifier models and every substitution, and the real
  kernel netlink/exec/i386/x32 kills with unfiltered controls; all helper 2.1.21
  suites pass (1 real-MySQL skip). State remains source-only HOLD: no host, VM,
  live seccomp run, DB anchor or acceptance claimed.

## Update — 2026-12-02 (review fixes — seccomp dump instruction count, pin consistency, helper chain propagation)

- **F1 (HIGH, fail-closed):** `acceptance/seccomp.py` `dump()` treated the
  `PTRACE_SECCOMP_GET_FILTER` result as a byte length. The kernel returns an
  instruction count (11 for the pinned filter), so the old slice copied 11 bytes
  while the kernel wrote 88. The dump now copies `count * 8` after a bounds check
  against the 64 KiB buffer. Regression coverage mocks an 11-instruction count
  and asserts exactly 88 copied bytes, proves an overflowing count is refused,
  and adds a real stopped-child dump gated on `CAP_SYS_ADMIN`/x86_64.
- **F2 (LOW):** removed the tautological `seccomp_pin_mismatch` comparison in
  `_verify_seccomp_launcher`; the environment contract owns the pin and the
  backend constants are exact copies.
- **F3 (LOW):** verification and execution now use the same `SECCOMP_AA_EXEC`
  contract constant instead of a separate literal `AA_EXEC`.
- **Pin propagation:** the changed 1.0.31 package tree `13fd6e2…` and
  `SHA256SUMS` `73cb3ba…` plus the recomputed binding `34ba45f…` now flow through
  the environment contract, backend, installer, controller, helper manifest and
  install document. The helper artifact digest is `7ccb081…`; every aggregate
  source digest was recomputed in dependency order. Predecessors 1.0.30/2.1.20
  stay byte-identical.
- **Validation:** `check-composite-1-0-31-pins.py` OK; composite source suite
  **150 tests** (149 pass, 1 capability-gated skip); all helper 2.1.21 suites
  pass (93 pass, 1 real-MySQL skip). State remains source-only HOLD: no host,
  VM, live seccomp run, DB anchor or acceptance is claimed.

## Update — 2026-12-02 (helper 2.1.21 — 1.0.31 profiles + pinned seccomp, source only)

- **Base/branch:** `2cc4b36059f4e2a18479273c9886cb74703b9f45`
  (`t3/composite-1-0-31-disposable-vm-ci`, PR #500). Helpers 2.1.4–2.1.20,
  packages 1.0.30/1.0.31 and the six required CI job names are unchanged.
- **Implemented:** versioned successor `2.1.21` for the entrypoint, backend,
  transaction, environment contract, controller and root installer. It binds
  the six exact **1.0.31** AppArmor profiles plus the four required **1.0.30**
  service files (unit, FPM master/pool, Nginx drop-in) because 1.0.31 ships no
  service units. Both package trees, both `SHA256SUMS` digests and all ten
  installed file hashes are pinned; the canonical schema-3 binding adds the
  explicit `service_source` and the seccomp boundary.
- **Seccomp:** the installer transfers, publishes and verifies the pinned 88-byte
  `netlink-deny-x86_64.bpf` at
  `/usr/lib/wpcaregrid/seccomp/netlink-deny-x86_64.bpf` (root:root 0644, nlink 1).
  The backend production CLI chokepoint now emits the literal
  `setpriv --seccomp-filter <pinned> --no-new-privs -- runuser --user www-data
  --group www-data -- aa-exec -p <profile> --` chain. It refuses before any argv
  on a non-x86_64 machine, a missing/foreign/changed filter, or a setpriv that
  lacks `--seccomp-filter`/`--no-new-privs`.
- **Preserved:** helpers 2.1.4–2.1.20, packages 1.0.30/1.0.31 and the six
  required CI job names are untouched. Profile stays `enabled=false`, Phase B
  `DISABLED`, bootstrap authority disabled, no production sudoers rule.
- **Consumption gates remain open:** an enabled policy is refused with
  `confinement_consumption_not_approved` while 1.0.31 composite acceptance and
  the measured trusted-host DB anchor are pending. `production_activation`
  remains `BLOCKED_UNTIL_COMPOSITE_ACCEPTANCE_TRUSTED_HOST_DB_ANCHOR_AND_APPROVED_POLICY`.
  No receipt, DB anchor, host acceptance or live seccomp run is claimed.
- **Validation:** 93 source tests pass across the new 2.1.21
  full/coexistence/runtime/bootstrap/first-install/review-regression and Phase 2B
  suites, including the seccomp fail-closed tests. The real-MySQL restore test is
  wired to CI and skips locally without the explicit service. See
  [helper 2.1.21](PRODUCTION_HELPER_INSTALL_2_1_21.md).

## Update — 2026-12-02 (1.0.31 composite — pinned seccomp AF_NETLINK denial replaces the withdrawn AppArmor amendment)

- **Owner decision (PR #500):** the "allow AF_NETLINK create, audit-deny post-create" AppArmor amendment is withdrawn because the pinned kernel/AppArmor does not mediate netlink at all (measured: create succeeds under every candidate rule, no audit record). Enforcement moves to a pinned x86_64 seccomp filter: `seccomp/netlink-deny-x86_64.c` / `.bpf` (11 classic-BPF instructions, SHA256 `2267…c78d`). It returns `EPERM` for `socket(AF_NETLINK, *, *)`, allows everything else, kills any non-`AUDIT_ARCH_X86_64` entry and kills the x32 syscall bit. No other family is restricted.
- **Production chain:** the root-console helper must run `setpriv --seccomp-filter <pinned path> --no-new-privs -- runuser --user www-data --group www-data -- aa-exec -p <profile> -- php8.5 …`. The filter is installed before the profile transition and survives exec/setuid.
- **Acceptance:** the collector runs three observed calls for the unchanged `netlink-raw-create` row (unconfined baseline, profile without filter, profile with filter), attests the loaded bytes by `PTRACE_SECCOMP_GET_FILTER` on the still-unconfined launcher task, requires `Seccomp: 2`/one filter/`NoNewPrivs` after exec, and requires no AppArmor record for that pid. `vm/seccomp-chain.py` runs the literal chain in the disposable VM, both modes, with EPERM/allow/audit controls and a filter byte dump; `host-run.sh` fails on a nonzero `seccomp-chain` step.
- **Audit-silencing legacy rules:** the measured `audit deny network (bind, listen, accept) unix stream`, `audit deny network unix *` and `audit deny network inet*` forms are now removed from deploy and phase2b too, matching build; the audited unix-form denies remain. No access widens.
- **State unchanged:** `runtime_enabled=false`, `deployment_consumption_enabled=false`, `owner_acceptance=null`, `live_acceptance=NOT_RUN`, production DB anchor `sha256`/`provenance` null. The seccomp filter, chain and collector path have **not** run on a live host or the hosted VM yet; the disposable VM run is still required. Source suite: 147 tests pass.

## Update — 2026-12-01 (1.0.31 composite — Owner-approved self-signal profile line)

- **Owner decision:** approved one added line per 1.0.31 profile, `signal (send, receive) peer=unconfined//&<profile>,`, because the Ubuntu 26.04 converted stack label otherwise blocks a profile from signalling itself (first hosted C calibration row). Both existing deny families already name the stack form. Source only; the production-side effect is that master→worker signals stay possible under a stack label.
- **Hosted VM state:** 179/179 static A/B rows pass; the C stage passes peer and socket rows and had stopped at `calibration:child-signal`. Still needing independent review: the stack-label, coarse-clock audit window, mount-alias, kernel-masked peer, nsfs identity, procfs-subset, per-name hardlink and check-amendment changes, plus this profile line.
- **State unchanged:** `runtime_enabled=false`, `deployment_consumption_enabled=false`, `owner_acceptance=null`, `live_acceptance=NOT_RUN`; GO-5.4 START=NO-GO, PRODUCTION_G1=HOLD, CG-1=OPEN.

## Update — 2026-12-01 (1.0.31 composite — ProcSubset=pid as a systemd mask)

Hosted full collection: 169/179 rows in 49 s including the hardlinked `id` rows;
row 170 `wpcaregrid-php-fpm-production:proc-sysrq` stopped with `required target
absent`, because the reviewed FPM unit's `ProcSubset=pid` hides non-PID /proc
entries from the worker. Handled as `systemd_masked` with a recorded, recomputed
`mask_mechanism: procfs_subset_pid`: deny + service profile + non-PID /proc
target only, worker /proc must be a `subset=pid` procfs mount, the pinned unit
must set `ProcSubset=pid`, the target must exist in the host /proc, and the
synthetic B denial is mandatory. Covers `proc-sys-write` too. The remaining rows
were reviewed and need no fixture change (README). Local suite: 126 tests pass (134 after later rounds).
Not yet re-run on the hosted VM; C/DB stages not yet reached there.

## Update — 2026-12-01 (1.0.31 composite — hardlinked targets proven per name)

The hosted full collection reached 53 rows and stopped at row 54
(`wpcaregrid-php-cli-production-build:exec-id`): Ubuntu 26.04 uutils makes
`/usr/bin/id` a symlink to one of about 100 hardlinks of `/usr/bin/coreutils`,
and the collector correctly refused (`hardlink alias`). This is the production
target OS too. Instead of a blanket refusal, a hardlinked final deny target now
needs a complete root host-namespace enumeration of every name (-xdev, max 120 s
and 512 names, count must equal st_nlink), bound to the row's A evidence, plus a
separate synthetic B denial with its own audit record for every name. Hardlinked
allow targets HOLD. Estimated cost: ~300 extra B pairs (30-40 s) inside the
960 s window. Local suite: 120 tests pass. Not yet re-run on the hosted VM.

## Update — 2026-12-01 (1.0.31 composite — hosted VM runs and Owner check amendment)

- **Hosted disposable VM (PR #500, branch `t3/composite-1-0-31-disposable-vm-ci`):** `vm-primitives` (real kernel FPM/CLI denials at uid 33/0, Python leaf symlink) passes on GitHub-hosted QEMU/KVM. `vm-full-collect` reached row 32 of the A/B/C collection. Fixes found by hosted runs: virtio serial disks, OVMF boot, `mysql-server-core` on Ubuntu 26.04 with an 8.4 guard, `secure-file-priv=NULL`, VM-only root-owned nginx logs (production log ownership and logrotate/reopen remain an open host check), parser zstd container, probe umask/mode, exact `unconfined//&profile` stack labels (as 1.0.13-1.0.30), a bounded coarse-clock audit window, and mount aliases judged only by subtrees containing the path. The last three are security-sensitive and still need independent review.
- **Owner decision 2026-12-01:** other domains' public TLS certificates may be readable by `wpcaregrid-nginx` (Ubuntu `nameservice` -> `ldapclient` -> `ssl_certs`); recorded as a source-pinned `check_amendments` entry with an added required private-key deny row. Profiles and the 1.0.30 matrix copy are unchanged.
- **State:** source only; `runtime_enabled=false`, `deployment_consumption_enabled=false`, `owner_acceptance=null`, `live_acceptance=NOT_RUN`. GO-5.4 START=NO-GO, PRODUCTION_G1=HOLD, CG-1=OPEN.

## Update — 2026-12-01 (1.0.31 composite — review fixes on 6b463057)

Independent review CONDITIONAL PASS fixes on the same branch: the
InaccessiblePaths= point itself is now accepted as `systemd_masked` (previously a
deterministic HOLD on FPM own-incoming/inbox/state/receipts/database-backups and
nginx production-backups); host view always recorded; mask recognition requires
a tmpfs bind from the `/run` device; empty `InaccessiblePaths=` resets; CLI rows
are witnessed in the host namespace and never `systemd_masked`; master scope
requires denied worker/master DAC results, empty bounding set, NoNewPrivs and the
attested master pid/start; a disposable run returns a distinct result token and
`consumer_admission()` requires PRODUCTION scope; absolute `systemd-detect-virt`;
VM 2 vCPU / 4 GiB with host check; apt timers masked and dpkg lock timeout.
Local suite: 109 tests pass. Still unproven on the hosted VM; production DB anchor
null; deployment consumption false, live acceptance NOT_RUN, Owner acceptance null.

## Update — 2026-12-01 (1.0.31 composite — reviewed-unit master scope and systemd masks)

Same branch, on top of `0872a3aa`. Both static-review blockers are now handled in
code by following the reviewed 1.0.30 units (no unit/profile change, no VM-only
variant): `root_master_checks` became `master_scope_checks` (observed FPM master
must be uid/gid 33 with zero capabilities; a root or capable master fails; master
DAC witness, separate zero-capability root DAC witness and synthetic uid 0 B
proof are required), and a new `systemd_masked` deny-only class accepts a target
hidden by the pinned unit's `ProtectHome=`/`InaccessiblePaths=` only with host
existence, an exact unit-derived inaccessible mount and a synthetic B denial.
Local suite: 101 tests pass. **Still unproven on the hosted VM**; production DB
anchor null; deployment consumption false, live acceptance NOT_RUN, Owner
acceptance null.

## Update — 2026-12-01 (1.0.31 composite — disposable VM CI harness, source only, HOLD)

Branch `t3/composite-1-0-31-disposable-vm-ci` (local, unpushed) on top of `5c2f20ad`.
The composite workflow no longer needs a self-hosted runner: `source`,
`vm-primitives` and `vm-full-collect` run on GitHub-hosted `ubuntu-24.04`. The VM
jobs boot a QEMU/KVM VM from the Ubuntu 26.04 cloud image pinned by URL + SHA256
(no TCG fallback), install roles from a pinned Ubuntu snapshot, load exactly the
pinned 1.0.31 profiles, and run the real primitives / full `execution.collect`.
A separate `DISPOSABLE_TEST_ONLY` DB anchor (written by the VM provisioner, bound
to image, snapshot, provisioner hash, DMI nonce and test service hashes) is
accepted only on the provable review VM and rejected in production scope. The
production DB anchor stays **null** (HOLD). Mandatory non-absent fixture paths
are created in the VM; socket DAC rows are classified honestly (`live` + separate
`synthetic_b`/`socket_target`). Local suite: 92 tests pass; pins, receipt and
1.0.30 preparation suites pass; actionlint/shellcheck clean. (Superseded: hosted VM jobs have since run; see the newest entries.)
Static review found two blockers the first hosted run is expected to confirm:
the collector requires a root FPM master but the reviewed unit runs `User=www-data`;
and the reviewed units' `ProtectHome`/`InaccessiblePaths` hide required A-stage
targets in the worker namespace. Deployment consumption false, live acceptance
NOT_RUN, Owner acceptance null. See deploy/php-fpm-confinement/1.0.31/README.md.

## Update — 2026-12-01 (1.0.31 composite hardening — source only, HOLD)

Unpublished source base `04095e4f39081e9f9290bb758702ce0502ea8ab8` now includes the
normal merge of receipt fix `74ad1d63`. The 1.0.31 successor fixes canonical root
scope/nonabsent coverage, required-deny absence, synthetic leaf symlinks, explicit
audited default denials, dedicated Unix socket probes, optional-deny absence
proofs and freeze/thaw failure handling. DB expectations require an independently
source-pinned root-owned policy and provenance; the anchor is deliberately absent
pending review. The source pin chain is regenerated and checked in CI. The local
71-test suite passes; AppArmor parsing/kernel checks and the expanded required
VM job's complete A/B/C transaction have **not run**. Disposable test-DB fixture
provisioning and a reviewed DB anchor remain prerequisites; the VM job fails
rather than skips them. Deployment consumption remains false, live acceptance
NOT_RUN, and Owner acceptance null. This does not release Gate 2 or activation.
See deploy/php-fpm-confinement/1.0.31/README.md for exact limits.


## Update — 2026-12-01 (Gate 2 1.0.30 preparation — source only)

1.0.30 is a side-by-side package and runner, **not yet helper-integrated**.
The persistent receipt path is now identical in the fixture code, matrix and binding;
the receipt-path regression checks all three declarations. Package, runner and
permission-stage pins were regenerated after this descriptor correction.
The integration manifest supplies input pins only; preserved helper 2.1.19 still
selects reviewed 1.0.29 at base 3fc5d007. Cleanup receipts now archive durably and
support fresh cycles. Creation and cleanup share foreign-ancestor trust checks,
including fail-closed ACL handling. The reviewed waiver-disabled verifier and
3 ms ptrace-pair negative-control tests are ported to 1.0.30. An explicit
owner-authorized CURRENT-EVIDENCE reconciliation binds the exact current 22-leaf
snapshot and old receipt hash; it establishes no historical ownership and cannot
bypass writable foreign ancestors. No host operation or live PASS is claimed.
Existing DAC masking and real service prerequisites remain unresolved; Gate 2
and production activation remain HOLD. See `PHP_FPM_CONFINEMENT_GATE2_1_0_30.md`.

## Update — 2026-12-01 (helper 2.1.20 integration onto merged strict Gate 2 source)

- **Exact base/source/branch:** merged primary `a61790202c36ec0078ce36de674d2a58eba7b156` (PR #498, including `a52eb08e50229bb6531a8e46865a2308fdcf35b1` and `3fc5d007`); source-approved bootstrap `2d069bea4b49d55efa335c88aab5169d3e37528a`; integration branch `t3/bootstrap-2-1-20-integration`. Normal merge preserves both histories. Helper 2.1.19, package/runner/permission stage 1.0.29 are byte-identical to this primary. All 2.1.20 confinement, artifact, installer, controller, manifest and documentation pins now bind the approved primary bytes. No 1.0.30/1.0.31 composite work is included.
- **Implemented:** explicit disabled-by-default bootstrap package/release pipeline; canonical four-field full migration inventory and verified Git bytes; genuine absent admission after strict fixture-root/current cleanup; independent G1 empty baseline; shared/cache lifecycle; durable bootstrap and existing per-migration DB journals; isolated initial rehearsal; unchanged target DBA pause/root-receipt resume. Bootstrap uses root locks rather than the premature Laravel DB-cache mutex. Plan, package and candidate verification reject executable migrations (Git mode must be `100644`). DBA source anchoring is selected application SHA for bootstrap and previous application SHA for upgrades; structured recovery details permit nested values.
- **Recovery/publication:** actual post-mutation dump and verified isolated restore, locked transaction definer cleanup, canonical Host/SNI loopback TLS acceptance and public-origin 404 are required before publication. Captures without verified restoration do not count as recovery PASS. Defaults remain disabled, including Phase B and bootstrap authority. Strict live **five-profile Gate 2 PASS** and fixture cleanup remain required; source tests do not prove host acceptance.
- **Review accounting:** the parent recorded **one DeepSeek SOURCE PASS** for exact source `2d069bea4b49d55efa335c88aab5169d3e37528a`. This integration has **zero completed independent integration reviews**; its DeepSeek integration review is pending. Source approval is not exact-integration approval or runtime PASS.
- **Local validation:** 88 successor tests (including 10 direct review regressions), 56 helper 2.1.19 predecessor tests and 53 strict 1.0.29 package/verifier/runner/permission tests pass (197 total). Package, runner and permission checksum manifests, release consistency, CI supply-chain policy, secret-path policy and YAML/bash/Python syntax pass. The disposable real MySQL restore was **not run locally**: Docker socket access is denied and no local MySQL client/service is available. The required, unconditional CI restore step uses the disposable MySQL 8.4.11 service and fails if CI credentials are missing; it must actually pass on the pushed PR. The inherited unsupported service `command` key is replaced by a setup/readback step for binary logging, trust creators, row format and server identity. Actionlint 1.7.7 passes with only its outdated `ubuntu-26.04` runner-label diagnostic excluded. Exact-head CI is pending. AppArmor profile compilation remains a CI check because `apparmor_parser` is unavailable locally.
- **Boundary/next:** source only; no host, secrets, production database, install, acceptance, route change, push or PR. Parent will push/open the integration PR for real restore CI and independent integration review. See [helper 2.1.20](PRODUCTION_HELPER_INSTALL_2_1_20.md).

## Historical update — 2026-12-01 (Gate 2 stacked-label ptrace audit fix — candidate before PR #498 merge)

- **Base and branch:** base `a100bb2878d6f86e3071d1b19d6bda25dd2a691a` (merged PR #497); candidate branch `codex/gate2-probe-ptrace-pair-1-0-29`. Package 1.0.29 and helper 2.1.19 are side-by-side successors; 1.0.28 / 2.1.18 remain unchanged. Implementation `d46cf95e57fd2e7eabb219c975d20a1841f4ce77`; reviewed code correction `a52eb08e50229bb6531a8e46865a2308fdcf35b1`; PR branch `codex/gate2-probe-ptrace-pair-1-0-29-pr`.
- **Live 1.0.28 attempt:** the package, runner and permission stage were staged under their versioned root-owned paths. Only the Nginx profile was attempted. Gate 2 returned **HOLD** with no waiver: the kernel emitted complementary self-profile ptrace records with `read`/`readby` (and `trace`/`tracedby`) masks, and the 1.0.28 verifier left one record unexplained. The exact run is under `/root/wpcg-gate2-live-1.0.28-20261201/acceptance-1.0.28-post-20261201T054723Z-03979b`. The evidence records the printk rate/burst restoration. The failed-run fixture and evidence remain preserved; cleanup did not pass. Services remained active, route closure was unchanged, and no database or application migration was run.
- **Verifier fix:** 1.0.29 treats a self-profile ptrace denial as the expected two-record event only when both records share profile, peer, pid, boot and the call window with the existing ±5 ms audit tolerance, masks are exactly complementary (`read`/`readby` or `trace`/`tracedby`), and each denied mask equals its requested mask. A single record retains the prior behavior; duplicate, mismatched and extra records cannot satisfy the new paired case. Cross-profile ptrace matching and all AppArmor rules are unchanged. Owner Nginx waiver acceptance is disabled in this version; verifier, runner and bridge require five strict PASS results.
- **Pinned artifacts:** package tree `da5a5feea0a28be4e82fd60e3141ef882cdce1d3`, package sums `38cb8aaddedcd2252b9a7699acb277af3edde0e99fd90fc0bc9949d48dbed174`, raw binding hash `da756e0212ef8287d07d195498d702590260d74b2e1b9efa76f3e9d6fbed8cc3`; runner tree `b2804e610b185d33382dcc2e68a5249d7adf5a15`, runner sums `4d7796cbfd0c38d648ec8ab0186d7b905cdbc17421441af766b204f4e23d2e3a`; permission-stage tree `48ddd652c71565f8873d67cb59571d58371e9a91`, sums `933d023bbdd6339a64c6840fc749d261a9df6cf58acd690dc00f25aa88e374f2`; helper 2.1.19 artifact `6e6c45472f68ea3fd25db0b2e7d8e289fc4f27fe9409fdb646e25651308613f9`, binding `c0dccf756fbcfe9e46bc6381eb1bbaadac9c0438bff7f05e32dd871edbbe556b`.
- **Offline validation:** verifier pair/failure tests 14; package integrity 10; runner/bridge integrity 16; permission normalizer 13; helper full/coexistence/runtime/Phase 2B suites 9/4/5/38. Package, runner and permission-stage checksum manifests pass; helper pin and artifact consistency, CI supply-chain policy, secret-path policy and Python compilation pass. `apparmor_parser` is unavailable locally; profile compilation remains a CI check. Total: 109 candidate tests. The positive pair regression includes an old-matcher negative control at t1+3 ms.
- **Release status:** candidate source only, not yet installed or accepted on the host. A strict live five-profile Gate 2 PASS is still required. Production activation remains blocked; no product deployment, target database migration, route opening, or live backup/restore evidence is claimed.

## Historical update — 2026-12-01 (Gate 2 1.0.28 production FPM Python-exec denial — source only; before the later live attempt)

- **Base and source:** base `95c9817f02e4aa7dce922effdf8a967afedc3ce7` (primary after PR #495 merge); branch `codex/gate2-fpm-python-deny-1-0-28`; implementation `f7b4e677a6d1a13fe77cd7ed6e5050f457b03d82`. This is a side-by-side 1.0.28 / helper 2.1.18 successor; 1.0.27 / helper 2.1.17 remain unchanged.
- **Fix:** production FPM profile 1.0.28 explicitly denies execution of `/usr/bin/python3`. The 1.0.28 five-profile acceptance runner tries that execution under the original production FPM profile and requires both a nonzero result and a matching AppArmor `DENIED` record for that profile/path. Tests exercise matching and mismatched audit evidence. This addresses the live 1.0.27 finding that the original FPM profile permitted Python execution; it does not address the separate kernel audit-rate-limit evidence loss.
- **Pinned artifacts:** package tree `a4288ebd9ca4bd3c6a4583344a044253c1c99e18`, package `SHA256SUMS` `916da2b803004f481b1d25e3e16de70f7b21c9047233a25e4c0efde7537b66cc`, binding `8faa3b5adcd92d63c539d1cde1abbbdab11459c3e35cabeb35e9f74428e12639`; runner tree `27b72fc283a0b7412cb3f0ce9175ef8d97955c54`, runner sums `e0eebba6d6abd9d72d3cbf3f1237ab2abb109569bdd5b8ea21afb2c41561cfd7`; permission-normalizer tree `d6f0e28cc19fcfcd4241e3e06f6e2adde87667ff`, sums `dea30c782662de7e879976bac8aa951c081f6173dde0d8891730544b6bee72ff`. Helper 2.1.18 artifact digest `e76b69c72fd34edd8036877e64eba492abb5380cc54c78b9735a4e498aa2bfc5` binds package 1.0.28. Defaults remain `enabled=false`, Phase B `DISABLED`, and production activation blocked.
- **Validation:** package 1.0.28 package/verifier/runner/permission tests passed (10/8/15/13); helper 2.1.18 full/coexistence/runtime/Phase 2B suites passed (8/4/5/38). Previous 1.0.27 and 2.1.17 regression suites passed (9/8/13/13 and 8/4/5/38). Release artifact consistency, secret-path policy, CI supply-chain policy, Python compilation, package/runner/permission `SHA256SUMS`, and `git diff --check` passed. `apparmor_parser` is unavailable locally; profile compilation is wired to CI and is not claimed here.
- **Live status at the time of this entry:** no 1.0.28 host files or services had yet been changed, and no live 1.0.28 Gate 2 PASS was claimed. The later installation attempt and its HOLD are documented in the newer entry above. Production remains not activated.

## Update — 2026-12-01 (Gate 2 1.0.27 log fixture collision fix — source only)

- **Base and branches:** exact base `4fb91b01df2767f2bf240132bde26d1b9ec56cea` (`t3/confinement-gate2-1-0-26`); initial package branch `t3/confinement-gate2-1-0-27` at `bcf34b3a01be1050e860f4d104568bd0ca3388a7`; helper follow-up branch `codex/fix-phase2b-definer-preflight`. The preflight fix was first committed as `63143314ee17bc1120dd6bf76f78b147ee22970b`, then reviewed at `3c94e66963fe819b85fb6eaef0e5ea598c257ec6`; focused test/branch-attribution follow-ups are recorded in the later commit. Earlier versions remain immutable. No live host, actual `php-fpm.log`, install, profile load, acceptance run, activation, push, or PR was touched.
- **Fix:** package 1.0.27 moves the synthetic fixture file and exactly four required deny checks to `/var/log/wpcaregrid-production/wpcg-fixture-php-fpm-log`. IDs and deny semantics are preserved. AppArmor profiles, FPM config, and systemd units are byte-identical to 1.0.26; the matrix retains 22 fixture status objects.
- **Pins:** package tree `43c91e757441e32adbb12f6ef92b33ebb6c66a40`, package `SHA256SUMS` `a7e4d77a44c32dea3d590d00874b1fde18d8cc9ce717e01b6093dfa878212b21`, binding `d2f4fc679b9505daea3562a330350b865aac79bb1e2b5615f1d83cf6b776b465`; runner tree `060c96909e745fdfb91d82c0ec04b08916a81ff1`, runner sums `c4e369bc280516b57f983a4f31e7b82ad4f8b6db90407ed9d84c9fb514fd0fbc`. Helper 2.1.17 binds the new package.
- **Gate status:** offline tests do not establish live kernel/journal/socket behavior or Gate 2 PASS. Gate 2 PASS is not claimed; production activation remains blocked by the existing policy.
- **Phase 2B definer preflight:** helper 2.1.17 validates the configured definer before backup or target migration whenever the pinned trigger pair or the forward verifier migration is pending, including verifier-only releases after an earlier DBA handoff. Regressions cover missing definer refusal, valid distinct definer acceptance to the next gate, and an unrelated migration that does not require the Phase 2B definer.
- **Validation:** new 1.0.27 package/verifier/runner/permission suites passed (9+8+13+13); helper 2.1.17 full/coexistence/runtime/Phase 2B suites passed (8+4+5+38). 1.0.26 package/verifier/runner/permission and helper 2.1.16 full/coexistence/runtime/Phase 2B regression suites passed (8+8+13+13+8+4+5+35).

## Update — 2026-11-30 (Gate 2 1.0.26 five-profile acceptance — source only)

- **Base:** `a995bb7d60ebae33f38a7e8644a4614094682b71` (`t3/restore-pair-verifier-2-1-15-review-fixes`, the exact 1.0.25 + helper 2.1.15 candidate). Branch `t3/confinement-gate2-1-0-26`. Package 1.0.25, helper 2.1.15, package 1.0.24, helper 2.1.14 and every earlier artifact are byte-unchanged. No host/VPS/SSH/secret/DB/evidence/staging operation; no install, profile load, probe, acceptance, activation or live run; no push or PR.
- **Package 1.0.26:** `deploy/php-fpm-confinement/1.0.26/` carries the 1.0.25 runtime bytes (five profiles including `wpcaregrid-php-cli-production-phase2b`) and adds the 1.0.24 Gate 2 harness extended to five exact profiles: `nginx`, `production`, `production-build`, `production-deploy`, `production-phase2b`. The matrix has **22 fixture status objects** (16 files + 6 symlinks) including `storage/framework/views` and a canary view file. The Phase 2B matrix allows the exact restore socket and the approved Laravel cache/log/views writes, and denies the production socket and every other control plane.
- **Digit-safe derivation:** `derive-probe-profile.py` accepts digits in profile names, so the Phase 2B profile derives `...-phase2b-probe`; the existing non-digit profiles are unchanged.
- **Phase 2B verifier support:** a `production-phase2b-cli` transient process may hold exactly `/run/mysqld/wpcaregrid-production-restore.sock`; the production socket, `mysqld.sock`, the sibling canary and every other control descriptor still fail closed. `rollback-order.py` treats the Phase 2B label as secret-bearing (deploy, build, phase2b).
- **Runner/bridge:** `deploy/php-fpm-confinement/orchestrators/1.0.26-post-io-v1/` pins the five-profile order, keeps the 1.0.24 lower-assurance/owner-waiver semantics, installs the 1.0.26 sender harness, and requires the separate `permission-normalize/1.0.26` report. The bridge rejects four-profile PASS-shaped, reordered, duplicate and mislabelled reports.
- **Pins:** package tree `beacb5736738a8af33d1903ef913695f737456f7`, `SHA256SUMS` `b3d91bb034c29eed2130dcc86105ce3fb3d6df588466c5d9d455f2bafe2923d4`, binding `86dc1ab3d455bae03746e2bbf7aa2a85ade698844e1c6c1a3339e51f38e53d3d`, matrix `4d29e17d2670a9ce6f2a5e729dd274eae01f4478e7b5a1cf2a5920c4e789a29b`, verifier `d579618d3802e97baa60157fece37ab845b28d6046719a8c4f0de4c85973143d`; runner tree `badb8c919a674990d77400c7895f475ae42c442e`, `SHA256SUMS` `6facff106a0dbc12f0891cd8a3796f7854b0f884b9b2e61c02ab053e8228482a`; permission stage `SHA256SUMS` `f72ca64a39072f3959f842512ea42247e6420d025bcf56a5418cf67d421c540d`.
- **Helper 2.1.16:** `scripts/deployment_*_2_1_16.py`, `scripts/install_production_helper_2_1_16.py`, `scripts/production_deploy_controller_2_1_16.py`, `scripts/wpcaregrid-deploy-production-priv-2_1_16.py`, `deploy/release-manifests/production-deployment-helper-2.1.16.json` and `docs/PRODUCTION_HELPER_INSTALL_2_1_16.md` pin package 1.0.26 and keep the six required CI contexts, the Phase 2B route, `enabled=false`, Phase B `DISABLED` and activation blocked. Confinement binding `ca1dee638d1d0e370e2b5b05066be0d51c09d182ca71bebe9f28b020747179a4`; helper artifact `b3231b566feb83d8d60e1d6e6567bb931168130704800b138e5f4c34deb46197`.
- **Validation:** package 1.0.26 8 passed; verifier 1.0.26 8 passed; runner/bridge 1.0.26 13 passed; permission 1.0.26 13 passed; helper 2.1.16 full/coexistence/runtime/phase2b 8+4+5+35 passed. Predecessor regressions: 1.0.25 5, 1.0.24 verifier 23, 1.0.24 runner 33, 1.0.24 permission 13, helper 2.1.15 8+4+5+27 passed. 1.0.25 and 2.1.15 are unchanged against the base. Helper 2.1.16 carries forward the reviewed 2.1.15 socket-route fixes: isolated queries/import/fingerprints/cleanup use only the restore socket, socket and account identities are rechecked before schema and definer-account cleanup, trigger inventory runs as the generated definer, and every target migration verifies the production socket before DDL. Offline tests do not prove live kernel/journal/socket behavior or a live Gate 2 PASS.
- **Limit / next:** a fresh live exact-pinned five-profile Gate 2 run with a listening isolated restore instance, correlated audit capture and verified fixture cleanup is still required and is not authorized by this change. Activation stays disabled. Gate 2 implementation commit `8af05f5e4ee540f9fe5ae174b4036af837a53cd9`; Phase 2B route/test follow-ups `21d44e9f04a832fc46701d0a3a23dfadbd633a8d` and `b8155dfb7f2349e23e0455acd1ec6eb6a7f4a09a`.
- See [Gate 2 1.0.26](PHP_FPM_CONFINEMENT_GATE2_1_0_26.md) and [helper 2.1.16](PRODUCTION_HELPER_INSTALL_2_1_16.md).

## Update — 2026-11-30 (Production helper 2.1.15 + confinement package 1.0.25 — isolated Phase 2B rehearsal — source only)

- **Base:** `3daaabbceedf5769ccafbdee86c559b6b3c07e69` (`t3/isolated-restore-pair-verifier-2-1-15`, helper 2.1.15 / package 1.0.25 source successor; built on 2.1.14 tip `9bbc250f…`). Helper **2.1.15** and package **1.0.25** are side-by-side successors. Helper 2.1.14, package 1.0.24, helper 2.1.12, 2.1.11, 2.1.6, 2.1.4 and every predecessor file remain byte-identical. No host/VPS/SSH/evidence/secret/database/staging/production access; no install, profile load, probe, acceptance, migration or live operation; no push or PR.
- **Why:** 2.1.14 cannot complete its own Phase B rehearsal: package 1.0.24's deploy-CLI profile denies network and explicitly denies the restore socket, and the helper denies the migration argv, so the exact trigger pair and the following definer verifier are unreachable and `DBA_HANDOFF_REQUIRED` cannot be exercised. This change adds the missing isolated route without weakening the target.
- **New route (2.1.15):** a third transient class `production-phase2b-cli` and a new enforce-only AppArmor profile `wpcaregrid-php-cli-production-phase2b` that can run only the fixed `php8.5 -r` rehearsal runner, read only the release/vendor/.env, write only the approved shared cache/log surfaces, and connect only to `/run/mysqld/wpcaregrid-production-restore.sock`; the production socket, TCP/IPv4/IPv6, every other socket, state, credentials and backups are denied. The runner embeds the restore socket literally with no host/port or TCP fallback, clears Laravel `DB_URL`, and guards the generated isolated schema name. Target migrations use the existing deploy profile's production-socket runner, and the pinned pair is refused on the target before any argv (`phase2b_trigger_pair_target_refused`). The transaction coordinator's exact `DBA_HANDOFF_REQUIRED` pause, receipt consumption and target verifier are unchanged.
- **Isolated credential lifecycle:** the new optional `rehearsal_admin` credential is used only root-side over the exact socket after `@@server_uuid`, `@@socket` and `CURRENT_USER() == <admin>@localhost` are proven. The existing isolated credential is separately proven to authenticate as `<isolated-user>@localhost`, and the restore socket is root-verified (type, `mysql` owner, one listening inode, owning restore unit/MainPID/exe/fd) before any query. Per transaction the helper creates one account named exactly `DB_PHASE2B_TRIGGER_DEFINER` (schema `ALL`, isolated-only `SUPER`), verifies its generated credential, runs the unmodified pair as that account so MySQL's implicit trigger definer matches, runs the six-trigger definer verifier, then kills sessions, drops the account, proves absence and journals `CLEANED`. The password is generated with `secrets.token_hex(24)`, passed only to the transient CLI and never persisted. Stale journals are validated and cleaned first; cleanup failure is `phase2b_rehearsal_cleanup_unverified` and stays `FAILED`, never a pass. The PREPARED→CREATE crash window is fail-closed manual recovery: the helper never drops an account it cannot prove it created.
- **Tests:** `phase2b-isolated-rehearsal-2-1-15-test.py` (27 passed) covers target pair refusal, exact profile/argv/socket separation, `DB_URL` clearing, admin/isolated/definer credential identity, restore-socket type/owner/listener/unit verification, the PREPARED crash window, full permission and cleanup transitions (stale journal, pre-existing account, failed kill/drop/absence, no persisted password), journal binding, the six-trigger definer verifier, the unchanged target pause, and a mocked end-to-end `_prepare_phase_b_database` path through restore, pair, verifier, cleanup and all non-pair migrations. New `phase2b-mysql-trigger-definer-integration-2-1-15-test.py` runs against the disposable MySQL 8.4.11 CI service (log_bin ON, trust creators OFF) and proves the 1419-without-SUPER and implicit-definer-equals-current-user behavior. `production-only-confinement-1-0-25-test.py` (5 passed) pins package bytes/binding/tree/profile denials and predecessor immutability. New 2.1.15 manifest/full/coexistence/runtime suites are added; 2.1.14 and 1.0.24 suites remain runnable unchanged.
- **Preserved gates:** profile `enabled=false`; Phase B `DISABLED`; target grants/binlog unchanged; receipt attestations unchanged; no target `SUPER`; `5e0e784` remains proposed / NO-GO. Package 1.0.25 deliberately ships **no** Gate 2 matrix/runner/evidence, so no 1.0.25 acceptance is claimed.
- **Remaining owner/runtime prerequisites:** a live isolated MySQL 8.4 restore instance on the exact fixed socket with `log_bin=ON`/`ROW`/`trust_function_creators=OFF`; a root-owned policy with `restore_socket` and credentials with the dedicated `rehearsal_admin` (`CREATE USER`/`DROP USER`, `SUPER` with grant option, `PROCESS`, `SELECT` on `mysql.user`, required grant options, no target privileges) and an existing `isolated` credential that authenticates as `<isolated-user>@localhost`; the exact `DB_PHASE2B_TRIGGER_DEFINER`; package 1.0.25 installed/enforced with its exact tree/sums/binding; a live rehearsal and separate DBA window; a separately approved enabled policy and route-open GO. The live socket path/instance UUID were not checked; a different path fails closed. A full host/socket/AppArmor MySQL 8.4 rehearsal was not performed.

See [Production helper 2.1.15](PRODUCTION_HELPER_INSTALL_2_1_15.md) and [Confinement package 1.0.25](PHP_FPM_CONFINEMENT_PHASE2B_1_0_25.md).

## Update — 2026-11-30 (Production helper 2.1.14 — durable Phase 2B DBA handoff — source only)

- **Base:** `63aa676d6281f957c4f8ae592aa89c685a2893e5` (PR #493 merge tree). Helper version **2.1.14** is the next unused successor (2.1.13 already exists on the unmerged `t3/fix-phase-b-sql-safety` branch for a separate backup SQL guard, so it is skipped to avoid collision). Helper 2.1.12, package 1.0.24, the shared `deployment_transaction_v2.py`, and every predecessor file remain byte-identical. No host/VPS/SSH/evidence/secret/database/production/staging access; no install, activation, probe, acceptance, migration, or live operation.
- **Why:** on MySQL 8.4.x with `log_bin=ON`, `binlog_format=ROW` and `log_bin_trust_function_creators=OFF`, the ordinary migration account receives error 1419 creating the six append-only Phase 2B triggers. Existing qualification showed temporary `SUPER` worked while `SET_ANY_DEFINER` and `SET_USER_ID` did not. The application already supports `DB_PHASE2B_TRIGGER_DEFINER`; the locked `wpcg_prod_trigger@localhost` exists on the live host (its secret is never read or used here).
- **What 2.1.14 adds (side-by-side):** the 2.1.13 SQL backup guard with additional regression fixes, plus a versioned transaction/backend that journals a durable `DBA_HANDOFF_REQUIRED` pause exactly at the two pinned consecutive migrations. A root-owned, mode-`0400`, single-link receipt binds the release, migration hashes, target, trigger definitions and before/after fingerprints. `SUPER` revocation, elevated-session termination and minimized grants are DBA attestations in the receipt, not live checks by the helper. The self-hash is integrity only; authority is the protected root-only directory, exact filename, root ownership, mode and single-link check. A HOLD is never converted to PASS on a self-hash alone.
- **Never performed:** writing the Laravel ledger by hand, running the full migration set as the DBA, enabling trust creators, dropping/recreating production schemas, or weakening the `wpcg_prod_app` DML grants or binlog settings.
- **Pins (2.1.14 artifacts):** backend `9e155ebeecc9dc3be290cb639110b20817ebc367c01798d79d7ddb8bfcdf9354`, transaction `4565de41b5539b9d46e84b4c43b193fe34dd3125e4095078424ad073cd22b88e`, environment contract `116982af6d5a57b099b005d515389b68696498b75171b0953bd5b0c565f5e0e2`, entrypoint `bb53462955aea1717ce78cab67ad34a75feb8b8e9e06d4a7d3f450a2b992b084`, controller `0cfd366c4e0ac43a1f42ec24b4db751c2094f8e7e0d92843bf51d0b11dbda880`, root installer `9e28535d467b0e8ea7c26378e7f6724b91e929bde3ea60de817cbad0110ca9ab`, helper artifact digest `14d6aae489254b1ea737a96c3f316f2de310a3096d8f121aa15df7c5ab917dd7`. The 1.0.24 confinement binding is unchanged.
- **Tests:** new adversarial suite `phase2b-dba-production-controller-2-1-14-test.py` (20 passed) covers missing/malformed/stale/wrong-SHA/wrong-target/wrong-definer receipts, rejects a definer matching the target account at both backend and transaction boundaries, changed ledger/fingerprints, partial/extra trigger inventory, SUPER/session not revoked, duplicate/reordered trigger migration pair, restart/resume idempotence, and no-cursor-advance before a verified receipt. New backup-SQL guard suite (19 passed) includes multiple stored-object dump preambles and negative cases for SQL modes, global/session settings and multiline schema-qualified statements. Helper 2.1.14 and 2.1.12 offline suites pass. The Phase B rehearsal cannot currently complete the pinned trigger pair and forward definer verifier, so `DBA_HANDOFF_REQUIRED` is unreachable; production activation remains blocked on that path.
- **Preserved gates:** profile `enabled=false`; Phase B `DISABLED`; backup/restore/migration, recovery evidence, separately approved enabled policy, production jobs fence, route-closed DB/application checks and separate route-open GO all remain required. The `5e0e784` dossier remains **PROPOSED_NOT_APPROVED / NO-GO**; no release SHA is selected.
- **Limit / next:** a live Phase 2B DBA window is still required and is not authorized by this change. Source only; no push, PR, or issue comment.

See [Production helper 2.1.14](PRODUCTION_HELPER_INSTALL_2_1_14.md). The existing [Phase 2B DBA migration runbook](PHASE2B_DBA_MIGRATION_RUNBOOK.md) is staging-next-specific, not an operator procedure for production.

## Update — 2026-11-30 (Production recovery objectives and VPS readiness)

- **Owner-set recovery objectives and bootstrap decision:** RPO is **7 days**, RTO **8 hours**. The Owner reports restoreability was verified weeks ago, but no matching receipt was reviewed here. For this initial cycle only, the backup/restore-receipt prerequisite is **PASS BY OWNER ACCEPTANCE** when the target is a new, confirmed-empty dedicated production database; no pre-existing backup is expected. This is a policy acceptance, not evidence that recovery targets have been achieved. The intended DB must be provisioned under the documented G1 production instance contract in [PRODUCTION_G1_MYSQL_PROVISIONING.md](PRODUCTION_G1_MYSQL_PROVISIONING.md); do not create/use a schema on the general MySQL service/3306 or alter the unidentified `wpcaregrid` schema. Before customer data or public traffic, require at least one verified weekly backup no older than 7 days, an enabled recurring weekly schedule, and an isolated restore whose duration fits the 8-hour RTO budget.
- **Root read-only VPS preflight:** on `stg1.wpcaregrid.com`, `deploy` (UID 1000) used `su - root` (UID 0) once under the Owner's explicit authorization for this read-only task; no privileged helper was invoked, and this does not establish a standing deploy-to-root path or change sudoers/transfer-only policy. `/var/www/wpcaregrid-production/current` is absent; `releases/` contains only `wpcg-fixture` (root:root, 0755), with no Git SHA. `/var/www/wpcaregrid-production/current/.env` is absent and `deploy-production` has no account entry. The initial check reported `/var/lib/wpcaregrid-deploy/production/{state,database-backups,incoming,inbox}` absent; the later root-only inventory found `state` and `database-backups` present as empty root:root 0700 directories, while `incoming` and `inbox` remain absent. No receipts were found at those paths. `/var/lib/wpcaregrid-release/recovery` was also absent in the later root check; the legacy `/root/wpcg-g1-ops-cc46e2a.incoming-UNVERIFIED` bundle is corrupt and remains preserved, not repaired or used. `mysql.service` is active (MainPID 1170 in the recorded sample); the expected `mysql@wpcaregrid-production.service` and restore instance are loaded but inactive and disabled. `SHOW DATABASES` returned system schemas plus `wpcaregrid`; no tables or rows were queried. This is not the documented production DB contract (`wpcg_prod_main` on the 3308 production instance, isolated restore on 3309). No application, schema, DB data, or vendor `mysql.service` configuration was deliberately changed.
- **G1 runtime / GO-5.4b follow-up (2026-11-30):** the installed helper, production and restore preflights, and both loaded AppArmor profiles passed static checks. The pinned GO-5.3 read-only diagnostic classified both dedicated datadirs `PROVEN_COMPLETE`; it emitted no log contents and found one production-profile denial for `/sys/devices/system/node/` (read). One controlled `start --instance wpcaregrid-production` attempt returned `G1_MYSQL=STOP;CODE=postcheck_failed_instance_stopped_preserve_data`; the helper stopped the instance, preserved its datadir, and did not retry. No second start was attempted. The live production PHP-FPM processes report `unconfined//&wpcaregrid-php-fpm-production (enforce)`. The exact matcher accepts only direct or stacked enforce labels; the read-only GO-5 acceptance uses the same forms for production and restore. GO-5.4b updates only the helper and manifest from `9ff1b969…`/`25d84467…` to `08f82f00…`/`80e6b4da…`, preserving contract, profiles, datadirs and logs, requiring both dedicated units inactive, and sharing GO-5.4a’s transaction lock. Its fetcher/updater SHA-256 values are `e985efac…`/`ad563cd9…`; the reviewed runtime-acceptance script SHA-256 is `6f585292…`. The runbook now uses direct installed pin/owner/mode checks instead of the inapplicable `328h` state and pins the updated acceptance script. GO-5.4a’s operative payload commit is `92a8f55…`; the GO-0 toolkit remains separately pinned to `0951d9e…`. Offline results: contract 65 passed, ops toolkit 94 OK (64 Docker/MySQL skipped), GO-5.4a readiness 74 passed, GO-6.2 inventory 72 passed. The root-only transaction suite did not run locally: `sudo -n` required a password and the supplied local credential was rejected; exact-head root CI must run it. DeepSeek exact-head review passed at `3c77b7391e9a8f0e247a33b1d7b4beb1fcdeebe3` with no blockers; the remaining release-procedure clarity notes were incorporated in a documentation-only follow-up. Exact-head CI remains pending. Branch `codex/g1-go54b-label-runtime-fix`, base `92a8f55ee7c37276fa8914859ca9abbaec6f2370`, implementation commit `ca2536b2574eca6fb0260b819e074b383b003304`. The change is not published or installed. The earlier stopped start’s cause remains unproven. The production application still has no selected release SHA, `current` symlink, `.env`, or `deploy-production` account; no Laravel application was installed.
- **G1 runtime acceptance follow-up (2026-11-30):** the first read-only GO-5.5 run against the started G1 instances returned `STOP;CODE=x_protocol_port_listening`. Read-only socket ownership inspection identified `127.0.0.1:33060` as owned by the unchanged legacy `mysql.service` MainPID 1170; G1 production and restore remain on 3308/3309. No legacy service, port, or configuration was changed. The updated acceptance script accepts 33060 only when it is bound exactly to `127.0.0.1`, the supplied GO-1 PID still matches `mysql.service`, and that PID owns the socket inode; G1-owned, unowned, IPv6, and other-address X listeners remain STOP. Its SHA-256 is `20f352bdfbf2209f5c36f6b1f3ef18ac0465dc70262d243c95f5cb48d2d4cfb5`, and the ops `SHA256SUMS` manifest verifies. The ops suite ran 100 tests: 36 passed and 64 Docker/MySQL tests were skipped. Branch `codex/g1-legacy-loopback-x-runtime-acceptance`, base `adb796584e2c53b276c2f4463afbf048435d7bf6`, implementation commit `510cf3b056572746c9768310eb9436568f15b22b`. This follow-up is not yet reviewed, merged, or installed; the live acceptance has not been rerun with it, so GO-5.5 remains unverified.
- **Release decision:** the existing-backup/restore-receipt prerequisite for this initial empty-database bootstrap is **PASS BY OWNER ACCEPTANCE**, not HOLD. This status applies only when using a newly provisioned, confirmed-empty dedicated production DB. It does not assert achieved RPO/RTO or make the whole installation/release PASS. No application release SHA has been selected; the Gate 2 runner PR/head is not an application release. The acceptance does not override migration/worker-fence gates, and production service/config provisioning remains outstanding. The preflight did not inspect `.env` contents, table metadata, or database rows and does not establish whether the `wpcaregrid` schema is production data. The general MySQL port 3306 is Owner-reported, not independently checked in this read-only pass.

## Current Owner decision ledger — updated 2026-11-30

| Decision ID | Date / owner | Decision | Status / boundary |
|---|---|---|---|
| `DEC-2026-11-30-RECOVERY-001` | 2026-11-30 / Owner | Earlier maximum RPO 24 hours and maximum RTO 8 hours. | **SUPERSEDED** by `RECOVERY-002`; retained as history. |
| `DEC-2026-11-30-RECOVERY-002` | 2026-11-30 / Owner | Maximum RPO 7 days; maximum RTO 8 hours. Require verified weekly backups and successful isolated restore before customer data or public traffic; daily DB backups may remain post-launch. | **ACTIVE**; actual freshness/integrity and restore duration remain unverified. |
| `DEC-2026-11-30-BOOTSTRAP-001` | 2026-11-30 / Owner | Accept the recovery-receipt prerequisite as **PASS BY OWNER ACCEPTANCE** for this initial bootstrap only when targeting a new, confirmed-empty dedicated production DB; no prior backup is expected. | **ACTIVE, SCOPED ACCEPTANCE**; not proof that RPO/RTO are met. Must use the documented G1 production DB instance, never general MySQL/3306 or unidentified `wpcaregrid`. Does not waive exact-SHA selection, migration/DEFINER approval, QA, or runtime work-fence gates. |
| `DEC-2026-11-04-RESTORE-001` | 2026-11-04 / Owner; reopened 2026-11-30 | Isolated restore qualification is reopened for the minimum evidence required by `RECOVERY-002`. | **REOPENED FOR WEEKLY BACKUP/ISOLATED RESTORE EVIDENCE ONLY**; no WSL transfer or provider contact. |
| `DEC-2026-11-04-RELEASE-SIMPLIFICATION-001` | 2026-11-04 / Owner; updated 2026-11-30 | Marketing-only MVP; daily S3 backup, DB admin, restore tooling, and M15 remain deferred; preserve recoverability for DB-changing releases. | **PARTIALLY SUPERSEDED** by `RECOVERY-002` and `BOOTSTRAP-001`; daily DB backup may remain post-launch. |
| `DEC-2026-11-04-MARKETING-MVP-001` | 2026-11-04 / Owner | First release is HU/EN marketing-only; customer registration/payment are disabled. | **ACTIVE**; paid activation requires separate readiness and Owner GO. |
| `DEC-2026-11-04-LARAVEL-ONLY-RELEASE-001` | 2026-11-04 / Owner | Use the existing full Laravel application/controller, not a static site or alternate architecture. | **ACTIVE**; all exact-release and migration gates apply. |
| `DEC-2026-11-04-PHP-001` | 2026-11-04 / Owner | Laravel runtime minimum 8.4; no 8.5 cutover without a new decision. | **ACTIVE**. |
| `DEC-2026-11-04-PAYMENT-001` | 2026-11-04 / Owner | Sandbox until explicit GO for live payments. | **ACTIVE**. |

**Memory rule:** update this current-status and Owner decision-ledger section at milestone close; retain dated snapshots below as history. Keep credentials, keys, backup data and raw diagnostics out of Git.

## Update — 2026-11-30 (Gate 2 1.0.24 post runner + permission normalization — source only)

- **Base:** `2109a16ac72eb05a5b99cadfbfb7201a698ddc99` (`t3/gate2-1024-runner-normalization`). The 1.0.21–1.0.23 packages, runners, permission stages and docs are byte-unchanged; the 1.0.24 package is unchanged. No host/VPS/B16/SSH/root/evidence/secret/database/staging access; no install, activation, probe, acceptance, verifier-only or cleanup run; no push or PR.
- **Why:** a fresh exact-version Gate 2 evaluation is required. The preserved 1.0.23 evidence has two 1.0.24 lower-assurance shapes (missing `calibration:child-process_vm_readv` record with baseline `errno=0`; a single denial bound by the declared `public-staging-next` lexical symlink name). They are HOLD, never PASS, and the 1.0.2 activation fallback is not a Gate 2 PASS and must not substitute.
- **New runner:** `deploy/php-fpm-confinement/orchestrators/1.0.24-post-io-v1/`. It pins package 1.0.24 (tree, `SHA256SUMS`, binding, matrix, tools, `1.0.24` sender harness) and keeps every 1.0.23 preflight, probe, capture, self-repair, relaxed-audit and owner Nginx waiver rule.
- **Lower-assurance semantics:** the runner parses exactly one `LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE` plus one matching `AGGREGATE_CAUSE` (rc=1). It records `status: HOLD`, `failure_code` = the verifier's exact cause (`audit-coverage` | `lexical-symlink-binding` | `prior-package-version`), `verifier_rc: 1`, a nested `lower_assurance` object (sorted reasons, `missing`/`lexical`/`captured`, `ptrace`, `evidence_version`, `ack_required`, ack SHA-256), and a root-only `0600` `<profile>-lower-assurance.json`. It **never** supplies `--audit-coverage-ack`, never retries, never reclassifies, never enters the Nginx waiver path, continues to the next independent profile, and keeps `gate_result: HOLD`, `overall_pass: false`, cleanup ineligible. Any malformed candidate shape keeps the ordinary hard-failure path.
- **Report/bridge:** the report adds `audit_coverage {status, aggregate_causes, reasons, profiles}`. The bridge now rejects duplicate/reordered profile rows and any PASS receipt lacking true package, fixture, host, permission, probe, sibling-cleanup and original-exec checks. The bridge enforces the exact profile status/return code/cause/reason/count/ptrace consistency, the mandatory acknowledgment digest and top-level `audit_coverage` consistency; mislabelled reports (PASS, waiver, wrong cause, wrong counts, missing ack, inconsistent summary) are rejected. Strict PASS still needs four clean profiles with zero hard failures, zero unproven checks and verified fixture cleanup.
- **Permission stage:** `deploy/php-fpm-confinement/permission-normalize/1.0.24/` is the same bounded, idempotent, mode-bits-only repair re-pinned to the 1.0.24 package (`binding.json`, exact Git modes, content SHA-256) and the `1.0.24-post-io-v1` runner. It verifies both trees fully before the first `chmod`, rechecks the Git tree and `SHA256SUMS`, and writes a root-only `0600` report. No content/ownership/type/link changes.
- **Pins:** package tree `ba9968b3b545a4fe8893d675bb771b8400d3cf70`, `SHA256SUMS` `d55825ffbf16b5b5c17dc96536553bbbc1b22d58848687048c85fcc3ceb059ab`, binding `74329c87b894bce800caab8fab3cd3664fac1986d94ce13e82cb5d16d624ec37`, matrix `1338a107ac42abeec52bd051af80f0ab1de2c68e8fb0418a35cc4b61d1bd30ac`, verifier `eec30ff22f1745cff0675dd4108eff681d579cf459e75c0f3b57486d31e67710`. Runner tree `6e375d4b79c4d7f145d2460005ad721db4314af6`, `SHA256SUMS` `ba91f61079e7b2973062b022ce5c0590c3902c5d30f931fd3a57591a6ac289c5`, `acceptance-post.py` `af16318ac05067e646a668fe672ae724aa5b62fcd94fa9fb84eeb3d1798aa735`, `one_shot_bridge.py` `48cd2cdc3b816738648757bd59b52c7693038d8aa37f1b7a68835132099c9efc`; permission stage `SHA256SUMS` `ff8481800afc26072f75f7d9376f900f32c6aea82e3aabedef0a7b06f1773e14`.
- **Validation:** new runner/bridge integrity suite 33 passed (including verifier-output parsing regressions for UUID boot IDs and slash-bearing peer IDs); new permission-normalize suite 13 passed; 1.0.24 verifier suite 23 passed; 1.0.21–1.0.23 suites rerun green. CI test list includes both 1.0.24 suites; the compile loop already includes package 1.0.24. Offline tests do not prove live kernel emission, journal retention, the live host fingerprint, or a live 1.0.24 pass.
- **Limit / next:** a fresh live exact-pinned four-profile Gate 2 run is still required and is not authorized by this change. A lower-assurance result is never a Gate 2 PASS.

See [Gate 2 post runner and permission stage 1.0.24](PHP_FPM_CONFINEMENT_POST_IO_1_0_24.md).

## Update — 2026-11-30 (Helper 2.1.12 release-readiness: exact 1.0.24 enforce labels, CI job set, V3.1 policy — source only)

- **Base:** `ccf03db1c4505c60c998502c66fdf6857aac7c9a` (`t3/helper-2-1-12-package-1-0-24`), follow-up branch `t3/helper-2-1-12-appsec-f1`. Helper version remains **2.1.12** because it is still unpublished. Helper 2.1.11, confinement package 1.0.24, its tree `ba9968b3…3cf70`, `SHA256SUMS` `d55825ff…059ab` and binding `4c4d084f…e246` are byte-unchanged. No host/VPS/SSH/evidence/DB/production operation; no push, PR or issue comment.
- **AppSec F1 (non-blocking) fixed:** the environment contract accepted only the direct `<profile> (enforce)` label, while package 1.0.24 accepts exactly the direct label and the observed `unconfined//&<profile> (enforce)` stack. `deployment_environment_contract_2_1_12.py` now has one `_label_enforced()` rule used for service main labels, same-UID peers, transient CLI peers and per-service cgroup members. It accepts exactly those two forms. Other stacks (`other//&…`), doubled stacks (`…//&…//&…`), probe/profile suffixes, bare profiles, `unconfined`, complain and kill modes are refused; there is no wildcard or substring matching.
- **Release-readiness CI mismatch fixed:** `deployment_backend_v2_1_12.py` `REQUIRED_CI_JOBS` is now the exact six matrix-expanded check contexts currently produced by `.github/workflows/ci.yml` and by `scripts/release_admission_v3.py`: `Quality (lint, style, dependencies, build, secrets)`, the three `Connector tests in WordPress (PHP 8.4, …)` legacy contexts, `Server tests (PHP 8.5, mysql)` and `Server SQLite regression gate (PHP 8.5)`. The stale PHP 8.4 server and PHP 8.4 SQLite-gate requirements are removed; 2.1.11's immutable older set is untouched.
- **Policy clarification:** helper 2.1.12 still loads `scripts/release_review_policy_v3_1.py` unchanged. `docs/RELEASE_REVIEW_POLICY.md` is the normative review policy; V3.1 remains the active installed policy. `scripts/release_admission_v3.py` / `scripts/release_review_policy_v3_2.py` (V3.2, including its `infrastructure` role) are a separately reviewed candidate contract and are **not** adopted, imported, pinned or enabled by the production helper. A test import of V3.2 does not change the installed policy.
- **Tests:** 2.1.12 suites pass — helper 10, focused confinement 13, runtime 5, coexistence 5, supervisor fail-closed 4 (37 total). The focused suite now proves both accepted labels and every rejected alternative for services, peers and service members, and derives the required CI set from `release_admission_v3.py` plus the workflow matrix/legacy includes. Regressions: 2.1.11 helper 9, full 8, runtime 5, coexistence 5, supervisor 4; confinement 1.0.24 verifier 23; release-admission V3 65; CI supply-chain policy passes. Manifest/source-hash, installer-constant, pin-table, package-tree and `SHA256SUMS` checks are green.
- **Updated pins (2.1.12 artifacts):** backend `1158861f…3e47d`, environment contract `129c5475…2aea8`, controller `7cc5d76b…b99a3`, root installer `7ce80af8…9426d`, helper artifact digest `6194932d…5aa929`. The confinement binding digest is unchanged.
- **Preserved gates:** profile `enabled=false`; Phase B `DISABLED`; backup/restore/migration, recovery evidence, separately approved enabled policy, production jobs fence, route-closed DB/application checks and separate route-open GO all remain required. The `5e0e784` dossier remains **PROPOSED_NOT_APPROVED / NO-GO**; no release SHA is selected.
- **Remaining NO-GO:** 2.1.12 is not published; no exact-head CI/independent V3.1 review on this follow-up; Gate 2 remains **HOLD** pending a fresh exact-pinned four-profile run with zero hard failures and verified fixture cleanup; package 1.0.24 real staging/evidence and live acceptance are not done; no root-console install, enabled policy, recovery evidence or activation is authorized by this change.

## Update — 2026-11-30 (Gate 2 1.0.24 lexical symlink + lower-assurance audit coverage — source only)

- **Base:** `0b3a8e2` (`t3/gate2-staging-waiver`). The 1.0.18–1.0.23 packages, runners, permission stages, evidence and the existing Nginx waiver remain byte-unchanged; installer 1.0.0 is also unchanged. No host/VPS/B16/SSH/production/staging/route/evidence access and no probe, acceptance, verifier, cleanup or install ran against real evidence.
- **Observed redacted shapes:** `calibration:child-process_vm_readv` was in `missing_bindings` with baseline `errno=0` and confined denial; the single unexplained denial was the `public-staging-next` lexical symlink name (the matrix-declared source resolving to the exact staging-next release `public/index.php`). A trial staging deployment on the same host explains why that path was reachable.
- **1.0.24 verifier (side-by-side):** a file/symlink check may bind an AppArmor DENIED record whose `name` is the check's own declared lexical path only when that path traverses a matrix-declared symlink source and the declared resolution equals the check's exact pinned `audit_path`. The ordinary exact profile/PID/operation/boot/own-window/single-use matcher is unchanged; another declared route, an undeclared path, a wrong target, a wrong PID/operation/window, or a duplicate record is refused.
- **Calibration:** a missing `calibration:child-process_vm_readv` record is lower-assurance audit coverage only when the baseline read a mapped byte (`errno=0`) and the confined call was denied; the hard `FAIL calibration` line is not emitted for that exact case. Yama/ptrace attribution is explicitly `unproven`. A baseline failure, a confined non-denial, a missing result or any other hard failure keeps the hard rejection.
- **Outcome:** both shapes produce `LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE` and exit **1** (HOLD), never `PASS`, `EVIDENCE-CONSISTENT`, `PASS_RELAXED_AUDIT` or `OWNER_WAIVED_NGINX_AUDIT`; the relaxed and Nginx-waiver paths are suppressed. The exact `--audit-coverage-ack=<matrix>:<boot>:<phase>:<profile>:<evidence>:<sorted-ids>:<ptrace-state>:<evidence-version>` payload binds the matrix, boot, phase, profile, evidence digest and all missing/lexical/unproven ids. A matching acknowledgment is printed and still returns 1.
- **Activation fallback 1.0.1:** pins package 1.0.24 and the host fingerprint, consumes a genuine HOLD/`audit-coverage` report, re-evaluates with the pinned 1.0.24 verifier, requires the exact owner acknowledgment, and records its SHA-256 and ids. The 1.0.24 matrix declares exactly one predecessor (`prior_evidence: [{package_version: "1.0.23", matrix_sha256: "<1.0.23 matrix>"}]`) so the already-preserved 1.0.23 evidence can be re-evaluated without rewriting it; prior-version evidence is **always** lower-assurance and can never be a strict PASS or `EVIDENCE-CONSISTENT`; its baseline/confined/inventory documents must carry the declared 1.0.23 matrix digest exactly, not the 1.0.24 digest. The only success outcome remains `DEPLOY_ACTIVATED`; the receipt keeps `activation_only: true`, `not_gate2_pass: true`, `gate2.gate_result: HOLD`, `per_call_apparmor_attribution: not_claimed` and adds `ptrace_attribution: unproven` / the lexical-binding count.
- **Pins:** package tree `ba9968b3b545a4fe8893d675bb771b8400d3cf70`, `SHA256SUMS` `d55825ffbf16b5b5c17dc96536553bbbc1b22d58848687048c85fcc3ceb059ab`, binding `74329c87b894bce800caab8fab3cd3664fac1986d94ce13e82cb5d16d624ec37`, matrix `1338a107ac42abeec52bd051af80f0ab1de2c68e8fb0418a35cc4b61d1bd30ac`, verifier `eec30ff22f1745cff0675dd4108eff681d579cf459e75c0f3b57486d31e67710`.
- **Validation:** new 1.0.24 verifier suite 23 passed; new installer 1.0.1 suite 7 passed; 1.0.23 verifier suite 16 passed; 1.0.22 verifier suite 17 passed; installer 1.0.0 suite 75 passed. The 1.0.24 package/README checksums verify. Offline tests do not prove live kernel/journal retention, the live host fingerprint, or that a live 1.0.24 run passes. A fresh live 1.0.24 acceptance run still needs a versioned runner/permission stage; this change is source-only, and activation fallback 1.0.1 can consume the preserved 1.0.23 evidence as lower-assurance audit coverage (or a future 1.0.24 HOLD) without rewriting it.
- **Limit / next:** Gate 2 strict PASS is unchanged and still requires a clean exact-pinned four-profile run with zero hard failures, zero unproven checks and verified fixture cleanup. No push, PR, deploy or live run was performed.

See [Gate 2 lexical symlink 1.0.24](PHP_FPM_CONFINEMENT_LEXICAL_SYMLINK_1_0_24.md).

## Update — 2026-11-29 (Production activation fallback installer 1.0.0 — source only)

- **Base:** `30b7f1ae6f2de71792423afda9bd52ea8293d9f8` (`t3/production-activation-installer`). The 1.0.18–1.0.23 packages, runners, permission stages, evidence and the existing Nginx waiver remain byte-unchanged; no host/VPS/B16/SSH/evidence access and no probe, acceptance, cleanup or install ran.
- **Decision implemented:** the Owner-approved fallback is a separate, versioned **production-activation installer**, not a Gate 2 acceptance path and not another Gate version. Its only success outcome is `DEPLOY_ACTIVATED`; a failure is `REFUSED`. It never emits `PASS`, `EVIDENCE-CONSISTENT`, `PASS_RELAXED_AUDIT` or `PASS_WITH_OWNER_NGINX_WAIVER`.
- **Artifact:** `deploy/php-fpm-confinement/production-activation/1.0.0/` (`activate-production.py`, `PINS.json`, `README.md`, `SHA256SUMS`). It pins the exact 1.0.23 package tree/`SHA256SUMS`/`binding`/matrix/tools and the host fingerprint.
- **What it does:** operates in the documented Stage-4/5/6 pre-release window (`current -> releases/wpcg-fixture`, no real production files/secrets). It validates the preserved `audit-coverage` HOLD report/evidence with the pinned 1.0.23 verifier (no probe rerun), installs exact pinned bytes/modes, reloads all four pinned profiles from the exact bytes even when already enforce-loaded, enables the production FPM unit persistently, restarts production FPM and Nginx with return-code checks, proves same-UID mapping, removes the exact 21 fixtures, then rechecks services/attachment/enforce/inventory after cleanup before writing a root-only `activation-receipt.json` with `activation_only: true` and `not_gate2_pass: true`.
- **Application scope:** the installer does **not** install the WPG application and does not claim it is present/running. The pre-release activation window accepts only the fixture release; a real release, real production file or non-fixture config before fixture removal is a Stage-4 hard stop (`real-production-app-before-activation` / `production-surface` / `production-config-before-stage7`). The receipt records `application.installed: false`, `application.present: false`, `config.state: not-yet-provisioned` and points to the separately authorized application-release stage after Stage 7. If a post-activation `--verify-only` check finds a real release/env, it records `installed: false` and requires canonical `root:33 0640` env metadata without reading values.
- **Hard stops:** non-root/host/machine-id/pin mismatch; real app release or production file before fixture removal; non-canonical real env; non-HOLD or non-audit-coverage report; profile report/evidence classification mismatch; waiver/relaxed/PASS-shaped report; any non-audit-gap verifier failure (including unexpected denial or required-deny `errno=0`); capture loss/malformed/empty/foreign-boot/stale-boot evidence; non-enforce profile or unit mismatch; incomplete/unstable inventory or unmapped UID/GID 33 peer; unexpected production path; content/link/ownership/type drift; invalid route closure; fixture mismatch; cleanup leftovers or canary socket; `daemon-reload`/enable/restart return-code failure; production FPM not enabled; FPM/Nginx not active.
- **Repair/rollback:** the tool is one-shot for activation. Initial activation may install missing pinned files or repair mode-only drift and logs it. After fixtures are removed, a second activation run is refused (`already-activated`); `--verify-only` is accepted only after fixture removal and is a read-only recheck that never repairs. Content/owner/type drift always HOLDs. A partial file install rolls back that transaction; a partial profile load unloads only newly loaded profiles; a service-touched failure keeps the running service's files/profiles and records `rollback: deferred-services-touched` plus attempted/failed units.
- **Audit gap preserved:** the receipt records the audit-coverage gap as lower assurance and `per_call_apparmor_attribution: not_claimed`. It never claims per-call AppArmor attribution and never converts the gap into a pass.
- **Validation:** `scripts/tests/production-activation-installer-1-0-0-test.py` — 75 passed. CI runs it in the pinned orchestrator/diagnostics step. Offline tests do not prove live kernel enforcement, journal retention, a real app release or a successful live activation.
- **Docs:** [Production activation fallback](PRODUCTION_ACTIVATION_FALLBACK.md).
- **Next:** independent review and exact-head CI; a separately authorized live run only after the package/evidence/route prerequisites are staged.

## Update — 2026-11-29 (Gate 2 1.0.23 owner Nginx waiver — source only)

- **Base:** PR #485 merge `ed1b306` (tree identical to `a14fc06`). The 1.0.18–1.0.22 packages, runners, permission stages, evidence and diagnostic bundles remain immutable and byte-unchanged; every 1.0.21/1.0.22 suite still passes.
- **Review blocker (recorded, not silently worked around):** the 1.0.22 `RELAXED_AUDIT_CANDIDATE` requires **zero UNPROVEN checks**. On `stg1.wpcaregrid.com` the Nginx profile always has UNPROVEN checks — its declared optional staging/legacy routes are absent and root-owned `0600` canaries (`privkey1.pem`, `/etc/ssl/private/canary.pem`, production state dirs) are DAC-masked. Those are correctly reported UNPROVEN, never PASS, so the 1.0.22 relaxed candidate is structurally unreachable and a strict Nginx PASS cannot be produced without suppressing hard checks. The 1.0.22 run `acceptance-1.0.22-post-20261129T140708Z-90ef80` (verifier rc=1, `audit-coverage`, host preflight true) matches this exactly.
- **Owner decision:** after manually reviewing the installed Nginx profile and host routing (WPG-only public web root, production PHP 8.5 socket, explicit 404 origin routes, no unclassified directives/unresolved vars, Cloudflare unchanged, no load balancer/tunnel), the reviewed Nginx profile must count as PASS for this gate on this server.
- **What 1.0.23 adds (one contract):**
  1. **Evidence side (verifier).** `OWNER_NGINX_WAIVER_CANDIDATE` is printed only for exactly `wpcaregrid-nginx`, only when at least one check is UNPROVEN, only when **every** failure is the audit-gap line, and only when **every** UNPROVEN id is one of that profile's own declared `optional` matrix checks. Identity/phase/boot, baseline reachability, confined `errno=0`, inventory, calibration, SCM/fd, `peer-signal errno=0`, unexplained denial, malformed/empty/foreign-boot/loss-marker capture and any non-optional UNPROVEN id keep it false. The verifier prints `OWNER_NGINX_WAIVER_REQUIRED=--owner-nginx-waiver=<matrix>:<boot>:<phase>:<profile>:<evidence>:<sorted-waived-ids>` and returns **rc=6 `OWNER_WAIVED_NGINX_AUDIT`** only for that exact acknowledgment; never `EVIDENCE-CONSISTENT`, never rc=0, never `PASS_RELAXED_AUDIT`.
  2. **Host side (runner).** The acknowledgment is applied automatically only when hostname `stg1.wpcaregrid.com`, SHA-256(`/etc/machine-id`) `23d9cc18…cd310`, SHA-256(`/etc/apparmor.d/wpcaregrid-nginx`) `ca652813…d177f` and the loaded `wpcaregrid-nginx (enforce)` state all match. Any mismatch is fail-closed (ordinary HOLD/UNPROVEN, no cleanup).
  3. **Reporting.** Per profile `status: OWNER_NGINX_WAIVER`, `verifier_rc: 6`, `failure_code: none` plus a nested `owner_waiver` object; overall `gate_result = PASS_WITH_OWNER_NGINX_WAIVER`, `owner_nginx_waiver`, `waived_profiles`, `strict_pass_profiles`; evidence file `nginx-owner-waiver.json` (0600); bridge schema enforces the same shape. Cleanup is allowed only with the waived Nginx profile plus three strict PASS.
- **Unchanged:** every other profile keeps exact 1.0.22 strict/relaxed semantics (no waiver path), the 1.0.22 relaxed-audit ack path is unchanged, the AppArmor policy/probe/fixtures/matrix checks are untouched, and no policy file was edited.
- **Pins:** package tree `584aa19216c7506e0bf847449b4a5191c1b6bb6c`, `SHA256SUMS` `f0ff7589afc684838e8f6d6358937dfa45d60985d13ccf1e5ecb5a856fb48b5d`, binding `ee6686b01bca6162fc03b2f2ce42ed48f9025e1e17fee890a7ce92648b1da571`, matrix `20fd8e1bacbd665442ef28b563dc3b8fe7090b22e33002ffd72c0a1952cd9181`, verifier `77737da4b6ca4bd4052808613e5bf3adcd3740348415e442e82b836891ba917e`; runner tree `578fd7fe94c996d1bcf0c5df991d3ead6984924e`, runner `SHA256SUMS` `498fca1a64253f1a9bf0373f5594c09499da6a00abd16cff0e9e49534e78edc9`; permission stage `SHA256SUMS` `6d5499e3cd3a46d16941aee572a47bd870d1604c9fa96356a8c13fab92588deb`.
- **Validation:** 1.0.23 verifier 16 passed; 1.0.23 runner/bridge integrity 23 passed; permission-normalize 1.0.23 10 passed. 1.0.22 suites (17/18/10) and 1.0.21 suites rerun green. CI compile loop and test list include 1.0.23.
- **Limit / next:** offline tests do not prove live kernel/journal retention or that the host fingerprint is unchanged at run time (a mismatch fails closed). A waived run is lower assurance and must never be reported as a strict Gate 2 PASS. Source only: no host/evidence/probe/acceptance/cleanup/install run, no PR, no deploy.

See [Gate 2 owner Nginx waiver 1.0.23](PHP_FPM_CONFINEMENT_OWNER_NGINX_WAIVER_1_0_23.md).

## Update — 2026-11-29 (Gate 2 1.0.22 owner-relaxed audit, self-repair, collect-all — source only)

- **Base:** merged `867e478cf5f02980674a3ab41e7b9f0fa800d504` (PR #484). The 1.0.18–1.0.21 packages, runners, evidence and diagnostic bundles remain immutable. The 1.0.21 strict path is unchanged and its suites rerun green.
- **Decision (Owner):** relax the repeated nginx-only Gate 2 HOLD with a narrow, versioned, opt-in, lower-assurance outcome — not a blanket binding relaxation. Implement it with DeepSeek; do not stop for per-relaxation approval.
- **What 1.0.22 changes (side-by-side):**
  1. **Owner-relaxed audit.** When the *only* verifier failures are denied calls whose exact AppArmor DENIED record is absent from a complete, loss-free capture envelope, with zero UNPROVEN checks, the 1.0.22 verifier reports `RELAXED_AUDIT_CANDIDATE` (exit 4) instead of `REJECTED`. It becomes `PASS_RELAXED_AUDIT` (exit 5, never `EVIDENCE-CONSISTENT`) only with an exact owner acknowledgment `--relaxed-audit-ack=<matrix-sha>:<boot>:<phase>:<profile>:<evidence-sha>:<sorted-missing-ids>` bound to the exact run/evidence. Hard conditions (identity/boot/profile, baseline reachability, confined errno, inventory, calibration, SCM, `peer-signal errno=0`, unexplained denial, malformed/empty/foreign-boot/loss-marker capture) can never relax.
  2. **Bounded self-repair.** The runner normalizes the sender version directory to root:root 0755 even when the sender exists, installs exact pinned sender bytes when missing, and repairs mode-only file drift to 0644; wrong content/link/owner → HOLD. It records and rechecks each repair. Exact package/runner mode normalization is the separate `permission-normalize/1.0.22/` stage. Never retries probes/acceptance, never reclassifies audit evidence.
  3. **Collect-all diagnostics.** Preflight accumulates redacted `{code, blocking, detail}` findings across all prerequisites before gating, writes `preflight-findings.json`, and surfaces them in the report. Runtime continues past unproven/relaxed candidates only; hard HOLD stops. Cleanup remains strict-PASS-only.
- **Pins:** package tree `2b5b0f8cc24fe614b4c1e6546a00c2af4b8b68e3`, `SHA256SUMS` `939dce818eb11f0cbb50dcefe44cdc05236e396e28da68766660616b78acab76`, binding `186347060ac83e99f62d7ab64edf1aa70bca4fd5d3a22cb6a5b8f1c083e01b10`, matrix `d5ebad154cb94b774a1674d547a2a426b08477f7ebbb95708d2b0f4c7a453083`, verifier `47e5c21a0ab733513b8ae25293d17f07b664b42e13f4b4a915333d5a07ba62e9`; runner tree `baf66c8f01aa10d2765794ef27078bb8c4c275b3`; permission-stage `SHA256SUMS` `4e50923c55905ae236c4688db134b843231fa38c5b8092e24e9ad5cfda6e3402`.
- **Validation:** 1.0.22 verifier 17 passed; 1.0.22 runner integrity 18 passed; permission-normalize 1.0.22 10 passed. Existing 1.0.21 suites (25/11/13) rerun unchanged. CI compile loop and test list now include 1.0.22.
- **Residual risk / remaining Owner decision:** the relaxed path records that probe-level denial errno was observed while exact per-call AppArmor attribution could not be proven from the retained journal; the host's journal/audit retention remains the underlying operational gap. A relaxed result is lower assurance and is **not** a Gate 2 strict PASS. No host/evidence/probe/acceptance/cleanup/install was run.
- **Owner 8-hour window / fallback:** if no acceptable reviewed/tested Gate 2 result is ready within the window, the fallback is a separate, narrowly scoped production-activation installer (distinct from Gate 2 PASS, with hard stops for critical security/availability failures). See the concise fallback handoff at the end of this entry.

See [Gate 2 owner-relaxed audit 1.0.22](PHP_FPM_CONFINEMENT_AUDIT_RELAXED_1_0_22.md).

## Update — 2026-11-29 (Gate 2 1.0.21 audit coverage + post-install permission normalization — source only)

- **Base:** merged `claude/ecstatic-wozniak-oemyuf` at `8ff490dc480b12b227cd5ecb81ae739ea242445a` (PR #483). The 1.0.18, 1.0.19 and 1.0.20 packages, runners, evidence and diagnostic bundles remain immutable.
- **Observed diagnostic (redacted, not a verdict):** run `acceptance-1.0.20-post-20261129T074704Z-213480` had `acceptance_verdict=NOT_RUN`; the Nginx verifier was `REJECTED` with `fail_count=37` — 34 `AUDIT_BINDING_MISSING`, `CALIBRATION_FAILURE`, `SCM_AUDIT_BINDING_MISSING`, one `UNEXPECTED_DENIAL`. The capture envelope was valid, windows were separated, but only 7 `DENIED` records were retained. This is consistent with a capture/emission completeness gap; the root cause is not established.
- **What 1.0.21 changes:** side-by-side package 1.0.21 keeps every matcher, calibration, SCM, hard-denial, unproven/ACK, window and cleanup rule unchanged. It adds `loss_marker_count` and a hard failure for kernel/audit record-loss markers, plus one explicit `audit-coverage` aggregate cause when denied calls outnumber retained probe-profile records. Runner 1.0.21 captures `_TRANSPORT=kernel + _TRANSPORT=audit` in one pass and maps the aggregate cause to HOLD `audit-coverage`. A code-only change does not claim to make the 1.0.20 rc=1 run pass; the missing records cannot be fabricated.
- **Permission normalization:** new root-only stage `deploy/php-fpm-confinement/permission-normalize/1.0.21/`. It verifies the exact package/runner file and directory set, real types, root ownership, single links, content SHA-256 pins and a safe parent chain, then repairs only the Git-pinned mode bits, recomputes the Git tree and verifies every checksum. A preflight mismatch refuses before any chmod; an OS-level failure during chmod or post-repair validation may leave earlier exact mode corrections in place, but writes no success report and the runner holds. Its root-only `0600` report binds both current trees; runner 1.0.21 refuses preflight/probes without it.
- **Pins:** package tree `6a8847063001f32fb35580ac8a93fb494f8dd62a`, `SHA256SUMS` `30a04542f7047f14258a01046c5576d47551ae94f23b58326c511ea9cb0d306d`, binding `6ca9d370799fc995df9f23420e0cd477cd55394da0712304e1f88293079b9e57`, matrix `60b19c05c0e28d4ca419bf4a00b74fe38d6281b7efa02401ee82d58a96fdb06f`, verifier `09f794416be3bae548316c47a24d231b38554c69bd83045f69bdf798d356ad47`. Runner bundle tree `06fe951963d2d4756494c3c51262c4ecc5e0f497`; permission-stage `SHA256SUMS` `8798c9c968d9027677539ed591f019b51df0088705862bf9b0b682735722d01f`.
- **Validation:** 1.0.21 verifier 25 passed; 1.0.21 runner integrity 11 passed; permission-normalize 13 passed. The runner accepts only exact pinned directory repairs and handles four-digit pre-repair modes (including special bits); regression cases cover special-bit removal, duplicate repairs and wrong target modes. Existing 1.0.20/1.0.19/1.0.18 suites rerun unchanged. No acceptance, verifier-only or diagnostic run was performed.
- **Limit:** offline tests do not prove live kernel/journal retention or that a future 1.0.21 run passes. If `audit-coverage` fires, inspect the host journal/audit pipeline (`journalctl --disk-usage`, `auditctl -s`, `/sys/module/apparmor/parameters/audit`, whether auditd or journald consumes audit records, effective rate limits) on a separately authorized read-only basis. Gate 2 remains **HOLD** until a fresh exact-pinned four-profile run has zero hard failures, zero unproven checks and verified cleanup.
- **Host status:** source-only. No host, VPS, B16, SSH, root, production or evidence access; no probe, acceptance, verifier, cleanup, install or policy change.

See [Gate 2 audit coverage 1.0.21](PHP_FPM_CONFINEMENT_AUDIT_COVERAGE_1_0_21.md).

## Update — 2026-11-29 (Gate 2 1.0.20 live attempt — HOLD; diagnostic in progress)

- **Source:** merged PR #482 at `008de5668756f140eba66b7c5640cec0e6405ac5`; 1.0.20 package/runner staged side-by-side and pins verified on `stg1.wpcaregrid.com`.
- **Live attempt:** one authorized full-run invocation created `acceptance-1.0.20-post-20261129T074704Z-213480`. Nginx baseline/confined and inventory commands returned rc=0; the verifier returned rc=1 (`HOLD`, failure_code `verifier`). The runner stopped at Nginx, correctly skipped fixture cleanup, and reported `overall_pass=false`. No other profile ran. Gate 2 and production closure remain **HOLD**.
- **Next:** build, test, and independently review a one-run read-only diagnostic pinned to this exact evidence and the 1.0.20 verifier, then make only justified versioned fixes. No acceptance/verifier rerun or cleanup until that review and source/CI cycle is complete.
- **Host/evidence boundary:** no old run evidence was read. The new run's evidence has not yet been opened; the diagnostic package is source-only until CI/review and a separate root one-shot invocation.
- **Diagnostic implementation:** added `diagnostics/1.0.20-post-v1` with the run-specific evidence allowlist, six package file pins, exact capture-sidecar validation, redacted verifier-output summary and watchdog schema. Local validation: diagnostic 54 passed, watchdog 13 passed; exact-head CI and independent review pending. Existing local `storage/delivery/` artifacts were left untouched and excluded via `.git/info/exclude`; they are not part of the branch.

## Update — 2026-11-29 (Gate 2 audit-capture provenance, package 1.0.20 — source only)

- **Base:** 1.0.19 (`e7760c7`, follow-ups `b4601fd`, `da721b9`, `9e80b2b`, `d75b2e0`). The 1.0.18 and 1.0.19 packages, runners, evidence and diagnostic bundles are untouched and remain immutable.
- **Why:** source review shows the 1.0.19 runner captures kernel audit with `journalctl` and checks only its exit status; the capture has no bound provenance metadata. Missing expected records already fail their checks, but unexpected records that were never captured cannot be noticed.
- **Change:** side-by-side package 1.0.20 adds a root-only `0600` `<profile>-audit-meta.json` binding the audit file SHA-256, requested boot/window, `journalctl` return code, capture time and redacted counts. The verifier requires the exact sidecar schema, rejects inconsistent `complete`/`reason_codes`, and includes the exact sidecar bytes in the evidence digest used by any unproven acknowledgment. `complete: true` means observable sidecar checks passed; it does not prove every kernel/journal event was retained. Missing required events still fail per-check. EPS/windows, expected checks, targets, unproven/ACK rules and AppArmor policy are unchanged.
- **Validation:** 1.0.20 verifier suite 19 passed; runner continuation/capture suite 13 passed; runner integrity suite 6 passed; 1.0.19 verifier 26 tests total (25 passed, 1 environment-gated skip; unchanged package). Package and runner pins are regenerated after review fixes.
- **Limit:** this does not claim to explain the existing 1.0.19 HOLD. The redacted counters from that run are unavailable here; capture loss remains a hypothesis, not a diagnosis. `journalctl` cannot recover records never written or already rotated away.
- **Host status:** source-only. No SSH, host, VPS, B16, production or evidence access; no probe, acceptance, verifier, cleanup, install or policy change. Gate 2 remains **HOLD**.

See [Gate 2 audit-capture 1.0.20](PHP_FPM_CONFINEMENT_AUDIT_CAPTURE_1_0_20.md).

## Update — 2026-11-28 (Gate 2 audit-window isolation, package 1.0.19 — source only)

- **Base:** 1.0.18 merged in PR #479 (`5ec8c60`). The earlier 1.0.18 post run hard-rejected the Nginx profile; later profiles did not run. The bounded diagnostic and static source review identified a same-window calibration matcher priority hazard.
- **Change:** side-by-side 1.0.19 prefers the exact child-maps `open` record before the generic `ptrace` fallback and adds a 12 ms gap after every measured probe call, including the last (audit windows use ±5 ms). The verifier requirements are unchanged. AppArmor policy, service/runtime files, fixtures, 1.0.18 package and evidence are untouched.
- **Validation:** regression tests cover overlapping maps/ptrace records, preserving the ptrace record for the next check, and insertion of the call gap after result recording. Package and runner hashes are regenerated and targeted local suites pass. DeepSeek's first exact-head review found no blockers and identified a stale README tree hash; the corrected pins and explicit trailing-gap coverage passed the second review. Documentation/test-polish updates from that review are in this follow-up; new-head CI and re-review are pending.
- **Host status:** source-only. No new host/evidence read, probe, acceptance, verifier, cleanup or policy change. Gate 2 remains **HOLD**; 1.0.19 needs exact-head CI and independent review before any separately authorized live run.

See [Gate 2 audit-correlation 1.0.19](PHP_FPM_CONFINEMENT_AUDIT_CORRELATION_1_0_19.md).

## Update — 2026-11-28 (Gate 2 fast-track 1.0.18 — source only, review/CI pending)

- **Source commit:** `b6f7722c4589f712611b7b16052b245324bd7dda` on `codex/gate2-fast-verifier-finalization`, based on protected primary `cb3c4c380eca90093eeffaa09fac73a920543999`. Draft PR #478 is open; this status note is a docs-only follow-up to the code commit.
- **What:** side-by-side 1.0.18 keeps 1.0.17 unchanged, adds exact bare and `unconfined//&<profile>` cross-peer signal denials including `exists`, and binds the `kill(pid, 0)` verifier result only to AppArmor audit records with `signal=exists` and `requested_mask=send`. Signal-zero success remains a hard failure.
- **Faster collection without relaxing acceptance:** the 1.0.18 post runner continues to later profiles only when a verifier returns rc=3 (unproven), records overall HOLD, and skips fixture cleanup. Hard failures still stop immediately. Gate 2 PASS still requires all four verifier results at rc=0, zero unproven IDs, and successful fixture cleanup/empty-state verification.
- **Validation:** 1.0.18 verifier 24 passed / 1 environment-gated skip; 1.0.17 verifier 21 passed; new runner lifecycle 5 passed and integrity 7 passed; v5 diagnostic/watchdog 47/13 passed. Package and runner checksums pass. Initial exact-head CI exposed a test assertion that double-prefixed stacked labels; fixed in the follow-up. Exact CI and independent review on the updated head remain pending. AppArmor compilation passed on the initial head in CI; the updated head has not yet completed CI.
- **Host status:** source-only. No profile was installed or loaded, and no staging, probe, acceptance, verifier, cleanup, or production route/runtime action ran. Gate 2 remains HOLD. The next gate is exact-head CI and independent review, then separate Owner-authorized live bare/stacked signal regression before any full acceptance run.

## Update — 2026-11-17 (GO-20: production helper 2.1.5 binds confinement package 1.0.6, PHP 8.5 — source only, review pending)

- **Base:** protected primary `567b03eaf3f52274df9f7bbb940c0bc106cc602a` (merged confinement package 1.0.6, PR #421). Branch `go20/helper-2-1-5`. Source only: nothing installed, loaded, enabled or deployed; no host, service, database, sudoers or credential change.
- **Decision (Owner):** production runs PHP 8.5 (`wpcaregrid-production-php8.5-fpm.service`, `/etc/php/8.5/fpm-wpcaregrid-production/`, `/run/php/wpcaregrid-production-php8.5-fpm.sock`, `/usr/bin/php8.5`). Helper 2.1.4 is immutable and already installed on the host; it stays bound to package 1.0.5 (PHP 8.4).
- **What:** new immutable successor helper **2.1.5** (`scripts/wpcaregrid-deploy-production-priv-2_1_5.py`, `deployment_backend_v2_1_5.py`, `deployment_environment_contract_2_1_5.py`, `production_deploy_controller_2_1_5.py`, `install_production_helper_2_1_5.py`, manifest `deploy/release-manifests/production-deployment-helper-2.1.5.json`, `docs/PRODUCTION_HELPER_INSTALL_2_1_5.md`). Only PHP 8.5 changes: schema-3 pin of package 1.0.6 (`SHA256SUMS` `bf6e734e…0a5e18`, tree `6d239b64…6804df`, 17 files, 7 service + 2 transient roles, binding digest `c349684665ac8a563d9b948dd4a03bc63ecd3e06e396fcd34daf5894ca33df4d`), production unit/pool/socket names, policy `php_version` `8.5`, `/usr/sbin/php-fpm8.5`, the three exact argv under `/usr/bin/php8.5`, 2.1.5 paths and inbox. `deployment_transaction_v2.py` and `release_review_policy_v3_1.py` are reused unchanged by hash.
- **Installer:** installs alongside the installed 2.1.4: it never treats 2.1.3/2.1.4 paths as legacy conflicts, never touches them, creates its own disabled `production-v2.1.5.json`, refuses any pre-existing or partial 2.1.5 state (no overwrite, no repair) and verifies a complete one read-only (`NO_OP`). Legacy refusals (2.0.0, 2.1.0–2.1.2), Phase B/credential absence, no sudoers and the deploy staging-grant checks are unchanged.
- **Preserved:** root-console only, no sudoers, `deploy` untrusted transfer-only, atomic no-overwrite publication, verified receipts, Phase B disabled, unix-only DB socket `/run/mysqld/wpcaregrid-production.sock`, production jobs fence, same-UID peer gate (class = AppArmor label + systemd unit, never the shared `php-fpm8.5` executable), release admission (latest protected primary, CI, V3.1 records).
- **Docs:** `docs/PRODUCTION_MARKETING_RELEASE_RUNBOOK.md` now states the PHP 8.5 baseline (two lines). `docs/PHP_FPM_CONFINEMENT_GO20_PHP85.md` is frozen by its own test and still says "not bound by any helper"; this change binds 1.0.6 only in 2.1.5's source.
- **Validation:** `production-helper-2-1-3-test.py`, `-2-1-4-test.py`, `-2-1-4-full-test.py`, `root-console-parent-dirs-2-1-4-test.py`, `php-fpm-confinement-test.py` and the new `production-helper-2-1-5-test.py`, `-full-test.py` (135 inherited cases re-run with PHP 8.5 identities), `-coexistence-test.py` (real package pin, PHP 8.5 identities, alongside-2.1.4 install, frozen predecessors) all pass; CI runs the new tests. Kernel enforcement and real-host behaviour remain unproven by source tests.
- **Next / blockers:** independent QA/AppSec on this PR, Owner GO to install 2.1.5 beside 2.1.4, package 1.0.6 staged cutover and live acceptance, an approved schema-2 production policy; retiring 2.1.4 is a separate Owner decision.

## Update — 2026-11-17 (GO-20.1: restore v2/v3 source compatibility with Production G1 — source only, draft)

- **Base:** `567b03eaf3f52274df9f7bbb940c0bc106cc602a`. Source and synthetic tests only; no host, service, database, network or credential was touched. **Production database recovery remains HOLD / NO-GO.**
- **What:** restore v2/v3 could not work with the G1 instances (hard-coded source schema `wpcaregrid`; destination policy only accepted a disposable container; equal host/environment refused although both G1 instances share one VPS). Minimal, backward-compatible change: (a) explicit source-schema allowlist `{wpcaregrid, wpcg_prod_main}` threaded through the dump-header regexes, audit and manifest validators (default unchanged); (b) second destination isolation kind `g1_systemd_restore_instance` validated against the constants in `scripts/production_g1_mysql_contract.py` (unit, port 3309, datadir, socket), with the source pinned to production port 3308; (c) host/environment equality relaxed for that kind only, replaced by distinct server UUIDs, ports and datadirs and a distinct receipt separation shape. The container kind and its rules are unchanged. Details: [AUTHENTICATED_RESTORE_GO14.md](AUTHENTICATED_RESTORE_GO14.md) (GO-20.1 section).
- **AppSec hardening (independent AppSec passed with findings 1–4, fixed):** (1) the G1 destination and the `wpcg_prod_main` source identity queries now read `@@GLOBAL.port/datadir/socket` and refuse unless they equal the contract values; the observed values are recorded (capture `source.endpoint`, v2 `destination_endpoint`, receipt `separation.source_observed/destination_observed`) and verified; (2) the G1 kind requires equal `host_id`/`environment_id` (container kind still requires different); (3) the contract loader catches any exception and refuses `G1_CONTRACT_UNAVAILABLE`, pops the half-loaded module, checks field types; (4) dump-header schema token is case-exact for the allowlisted names.
- **Fail-closed gate kept:** `production_admission.state` stays hardcoded `HOLD`; the three real-host attestations (`mysqldump_endpoint_instance_identity`, `application_connection_identity`, `candidate_migration_bytes_execution`) remain explicit HOLD items and are not satisfied by this change.
- **Validation:** `scripts/tests/restore-v3-g1-compatibility-test.py` (new, CI-wired) — 18 passed; existing `isolated-staging-restore-test.py` 12, `isolated-staging-restore-v2-test.py` 26, `authenticated-restore-v3-test.py` 38 and `production-g1-mysql-contract-test.py` pass unchanged.
- **Known limits:** no real mysqldump/import/grant was exercised; the same-VPS separation is configuration-level evidence, not proof of OS-level isolation. Exact-head QA/AppSec and required CI remain gates.

## Update — 2026-11-17 (GO-20: confinement package 1.0.6, production on PHP 8.5 — source only, review pending)

- **Decision (Owner):** production runs PHP 8.5 in a dedicated FPM service `wpcaregrid-production-php8.5-fpm.service`; legacy staging stays PHP 8.4 (`php8.4-fpm.service`), staging-next stays PHP 8.5 (`php8.5-fpm.service`); PHP 8.4 is not removed; no new Linux user/group/FPM UID (`www-data` 33/33 under the confinement model).
- **What:** new immutable successor `deploy/php-fpm-confinement/1.0.6/` (1.0.0–1.0.5 untouched and pinned by git tree id): own FPM master config/pool under `/etc/php/8.5/fpm-wpcaregrid-production/`, socket `/run/php/wpcaregrid-production-php8.5-fpm.sock`, production profile (`/usr/sbin/php-fpm8.5`, bound only to the production unit; packaged `/etc/php/8.5/fpm/pool.d` and `php-fpm.conf` denied), production CLI profiles on `/usr/bin/php8.5`. Because production and staging-next now share `php-fpm8.5`, the verifier derives classes only from (label, unit) and pool/socket paths and refuses an ambiguous matrix. Details and frozen tree ids: [PHP_FPM_CONFINEMENT_GO20_PHP85.md](PHP_FPM_CONFINEMENT_GO20_PHP85.md).
- **Pins for the helper successor:** package git tree `6d239b64d5637971bf28ec7a2de6d7a5686804df`; `SHA256SUMS` SHA-256 `bf6e734ef0489c34006862c706a6d0fc59d62b8c18b00bbe04a276512c0a5e18`. Helper 2.1.4 and its contract are untouched and stay bound to 1.0.5; a separate helper 2.1.5 will bind 1.0.6. Not bound by any helper yet.
- **Validation:** `scripts/tests/php-fpm-confinement-test.py` covers 1.0.6 and pins 1.0.0–1.0.5 immutably; real `apparmor_parser` compile runs only in CI (compile-only step added: `apparmor_parser -Q -K -I <dir> <profile>`). Phase B stays disabled; MySQL socket contract unchanged. No host or service touched.

## Update — 2026-11-17 (GO-14 Workstream A: bind merged package 1.0.5 — source only, review pending)

- **Base:** protected primary `04a8e10711e0a24bf5b85a258764c99ec3f878bd` plus the merged GO-13 history. Source only: nothing installed, loaded, enabled or deployed; no host, service, database, sudoers or credential change.
- **What:** the merged Workstream B package `deploy/php-fpm-confinement/1.0.5/` is now bound by the 2.1.3 helper instead of the former unset pin. `CONFINEMENT_SCHEMA` is 3: `ConfinementPin(package_version, sha256sums_sha256, package_tree, file_sha256)` pins 1.0.5, its `SHA256SUMS` digest `b1ce309c…f469c`, its Git tree object `e8e59b76…c374b`, the exact seventeen installed files, the seven service roles and the two transient CLI roles (`production-deploy-cli`, `production-build-cli`). The canonical binding digest `0c189479…7cee0` is carried by the contract, manifest, controller and installer, and written into the installer receipt.
- **Split CLI profiles:** application PHP run by the helper is limited to three exact command lines. The read-only runtime probe runs under `wpcaregrid-php-cli-production-deploy` (MySQL Unix socket only); `artisan package:discover` and `artisan config:cache` run under `wpcaregrid-php-cli-production-build` (no network or socket). The Phase B migration runner is not listed under either class and now refuses as `deploy_cli_command_not_allowed`; Phase B stays disabled.
- **Unchanged invariants:** no-cron model, the seventh legacy scheduler role, the deploy transfer-only identity and its staging grant, Unix MySQL production socket, production jobs fence, root-console-only privilege, deploy transfer only and no production sudoers rule. Historical 2.1.2 and staging helpers are untouched.
- **Install recovery:** a non-pristine install still refuses and never repairs; the refusal now carries a read-only advisory `partial_installation_detected;RECOVERY=<code>` (`REMOVE_STALE_INBOX`, `REINSTALL_AFTER_MANUAL_CLEANUP`, `MANUAL_QUARANTINE`, `MANUAL_REVIEW`).
- **Validation:** `scripts/tests/production-helper-2-1-3-test.py` — 135 passed, 1 skipped; `scripts/tests/php-fpm-confinement-test.py` — 214 passed, 1 skipped (no local `apparmor_parser`); `py_compile`, CI supply-chain and deploy-privilege policies, release-review V3, artifact consistency and `git diff --check` pass. Independent exact-head QA/AppSec, required CI, live AppArmor/acceptance and an Owner install GO remain gates.

## Update — 2026-11-17 (GO-15 Workstream B: authenticated recovery receipts remain clone-only until runtime attestation)


- **Base:** `04a8e10711e0a24bf5b85a258764c99ec3f878bd`. Source and synthetic tests only; no host, database, staging or production privilege was touched. **Production database recovery remains HOLD / NO-GO; this is not live recovery readiness.**
- **What:** `scripts/authenticated-restore-v3.py` extends the v2 isolated restore (imported, not copied) with an HMAC-authenticated capture record (source application SHA or explicit pre-bootstrap state, source schema, server-UUID hash, authenticated backup account, capture interval, archive hash), a secret-safe config recovery reference, a restore wrapper that chains an authenticated receipt to the v2 receipt and proves source/destination UUID, environment, host and schema separation, and a migration-rehearsal receipt for a clone (candidate migration inventory, checkpoints, pinned Phase 2B pair, six triggers/definer, three separate account identities, baseline-unchanged proof, durable clone-keyed HOLD). The candidate Git store rejects remote/config fetch paths, re-hashes consumed commit/tree/blob objects, and rejects hardlinks. Offline PASS verification refuses while a clone HOLD exists. Capture defaults allow only matching backup-account credentials; release links must point directly to their immutable release. Contract and limits: [AUTHENTICATED_RESTORE_GO14.md](AUTHENTICATED_RESTORE_GO14.md). `isolated-staging-restore-v2.py` gained shared read-only observation helpers and constrained dump framing/SQL-mode validation.
- **Fail-closed production gate:** every v3 migration receipt now carries `production_admission.state=HOLD`; the verifier requires that exact value, and the CLI says `VALID_CLONE_REHEARSAL_ONLY`. It lists three required runtime records: mysqldump endpoint-to-instance identity plus real capture/restore; actual app-credential `CURRENT_USER()/DATABASE()/@@server_uuid`; and root-controlled execution of the exact candidate migration bytes with per-migration receipts. This v3 source has no ready override.
- **Validation:** `scripts/tests/authenticated-restore-v3-test.py` — 35 passed; v2 restore tests 24 passed; Phase2B DBA controller 13 passed; compile and diff checks pass. MySQL is faked in-process: no real mysqldump, import, grants or `SHOW GRANTS` output was exercised.
- **Known limits:** HMAC is symmetric, same trust domain. v2's disposable-container destination and `wpcaregrid` source-schema constraints are unchanged (the production G1 service is not supported); clean-bootstrap rehearsal, backup-account least-privilege grants, key custody, RPO/RTO and production pause/resume remain open. PR #417 must rebase on the merged helper SHA and receive new exact-head QA/AppSec, V3 and CI before merge.

## Update — 2026-11-17 (GO-13 post-merge CI and squash-history correction)

- **Primary:** PR #415 merged at `37eefe29e694be434dff2dc70d80cfb221c9903b`; its seven required PR-head checks and exact-head QA/AppSec passed, and the V3 records/report artifacts were verified in the actual #174 ledger.
- **Post-merge CI:** run `44025491945` on that exact merge SHA failed in Quality at the GO-13 confinement artifact test. Root cause: the test required the frozen package source commits to remain ancestors of HEAD, but the protected squash merge preserves the package tree bytes and removes those intermediate commits from primary history.
- **Correction in progress:** the frozen Git tree IDs remain the required immutable pins; available provenance commit objects are compared when present without requiring ancestry. The CI Git-checkout requirement remains. On the merge-SHA checkout, the focused package immutability suite passed 6/6 and the full confinement suite passed 214 tests with one local AppArmor-parser skip. A protected follow-up PR is required before post-merge CI can be green.

## Update — 2026-11-17 (GO-13 Workstream B: confinement package 1.0.5 — source, review pending)

- **Status:** 1.0.5 is a new immutable successor under `deploy/php-fpm-confinement/1.0.5/`; 1.0.4 and earlier package bytes remain unchanged. It is not yet independently reviewed, merged, installed or kernel-validated.
- **AppSec corrections:** production CLI permissions are split. `wpcaregrid-php-cli-production-deploy` is read-only and can connect only to the fixed production MySQL Unix socket for the runtime identity probe; `wpcaregrid-php-cli-production-build` runs only `package:discover` and `config:cache`, with cache/storage writes but no network or socket permissions. Network denial audit evidence now binds family, socket type and action; collector stability includes GIDs and supplementary groups; verifier CLI arity and runbook continuation syntax have regression coverage.
- **Validation:** `scripts/tests/php-fpm-confinement-test.py` — 214 passed, 1 skipped because local `apparmor_parser` is unavailable. `SHA256SUMS` has 28 entries; its SHA-256 is `a1832c21e60553d4c9876e6392427e008e6dfdcfe9583711068d3906e97eb6e5`. Parser compilation, required CI and independent exact-head QA/AppSec remain gates. No host or service was touched.

## Follow-up — 2026-11-17 (GO-13 Workstream B: rollback and acceptance ordering)

- **Corrections:** rollback now refuses if either the production deploy CLI or build CLI is running, checks both profiles before rollback mutates the host, between every peer restart, and immediately before removing profiles. The runbook separates profile acceptance, fixture removal, real credential provisioning plus exact MySQL server-UUID verification, and public route activation into distinct stages; the route stays closed during the database identity probe.
- **Validation:** `scripts/tests/php-fpm-confinement-test.py` — 214 passed, 1 skipped because local `apparmor_parser` is unavailable. `SHA256SUMS` has 28 entries and hashes to `b1ce309cd58c0b19f25091365e875f01b45853762bad4ca3458726c0662f469c`; all listed package files verify. Independent exact-head QA/AppSec and required CI remain pending. No host or service was touched.

## Historical update — 2026-11-17 (GO-13 Workstream B: 1.0.4 acceptance-tool correction — superseded)

- **Status:** immutable package 1.0.4 is preserved as historical source; 1.0.5 supersedes it. The 1.0.4 acceptance-tool details below describe that predecessor, not the current package.
- **Correction:** the sibling-socket check now requires a root-run, harmless listener to return the exact canary banner in the unconfined baseline, and an AppArmor-correlated denial in the confined run. `ECONNREFUSED`, missing or wrong listener is a failure. The probe explicitly exercises `SOCK_RAW` creation for unix and netlink; the deploy profile denies both.
- **Next gates:** finish package hashes and runbook/test consistency, real-parser CI, independent exact-head Integration QA and AppSec. No host changes are authorized by this source preparation.

## Update — 2026-11-16 (GO-13 Workstream B: PHP-FPM confinement for the shared `www-data` UID — source only, AppSec fixes)

- **Base:** `fa13359d8277cd3448bc43c471d3ec53e31cdc34`. Source only: nothing installed or loaded, no host, service, Nginx, helper or credential change; no PR, merge or push.
- **What:** versioned artifacts under `deploy/php-fpm-confinement/1.0.3/` (1.0.1 and 1.0.2 are frozen, pinned by Git tree object id; never installed): AppArmor allowlist profiles for the production pool, `php8.5-fpm.service`, nginx, the staging job tree and the production deploy CLI (`wpcaregrid-php-cli-production-deploy`, selected only by `aa-exec`; **no TCP**, one unix STREAM connect to exactly `/run/mysqld/wpcaregrid-production.sock`, Phase B disabled and not authorized), a deny-overlay for the shared `php8.4-fpm.service`, a dedicated production unit, drop-ins, production-only FPM config, `SHA256SUMS`, `binding.json` and a live acceptance kit. Runbook: [PHP_FPM_CONFINEMENT_GO13.md](PHP_FPM_CONFINEMENT_GO13.md). Test: `scripts/tests/php-fpm-confinement-test.py` (in CI; real `apparmor_parser`, git identity and history required there). The socket path is a source default taken from the production G1 contract and has not been checked on the host: a different host path fails closed.
- **AppSec fixes:** (1) staged order and rollback now follow Invariant I (all same-UID peers enforce-attached and live-accepted before production secrets or routing; rollback fences production first); (2) drop-ins are staged outside unit search paths and installed only in their own stage; (3) a guard separates probe-profile grants from tested denials (`exec-python` is tested on the original profile); (4) denial counts only with a DAC-equivalent canary fixture, an unconfined baseline, a correlated AppArmor DENIED audit record and a complete same-UID peer inventory; (5) fd 0 is actually read, `/proc/<peer>/{fd,root,cwd,exe}` are probed, ptrace/`process_vm_readv` are calibrated on a descendant, `SCM_RIGHTS` transfer and abstract sockets are exercised, incomplete inventory fails.
- **Identity contract:** the canonical `deployment_environment_contract_2_1_3.py` (production-only, schema 3) lives on workstream A's branch; this branch carries no copy and pins no contract module. It binds the package through `SHA256SUMS` and `binding.json`. The original `scripts/deployment_environment_contract.py` stays unchanged.
- **Not proven by source tests:** kernel enforcement, audit record formats, external abstractions, descriptor behavior at `execve`, mount-namespace behavior, FPM/helper compatibility. Live acceptance in the runbook is required before any claim.
- **Same-UID peer classes:** every process holding uid, gid or supplementary group 33, and every service master, must map to one permitted class: the three FPM profiles, `wpcaregrid-nginx`, or `wpcaregrid-php-cli-staging` (Supervisor tree, staging-next and legacy staging scheduler units). There is no cron/sh exception: www-data cron and at jobs are not permitted (the legacy scheduler moves to a unit). Production queue workers/scheduler are fenced (masked units, no autostarting program, markers). The acceptance gate is split into a pre-production phase (production absent, no real production file) and a post-start phase. Rollback fences every uid/gid-33-readable production path (config caches and logs included) before any peer is unconfined; the order is fault-tested. Host command/path assumptions still need complain-mode confirmation.
## Update — 2026-11-16 (GO-13 Workstream A: production helper 2.1.3, root-console + confinement-bound — source only)

- **Base:** protected primary `fa13359d8277cd3448bc43c471d3ec53e31cdc34`. Source only: nothing installed, no host/database/service access, no merge, no PR.
- **What:** immutable helper **2.1.3** (`wpcaregrid-deploy-production-priv-2_1_3.py`, `deployment_backend_v2_1_3.py`, `deployment_environment_contract_2_1_3.py`, `production_deploy_controller_2_1_3.py`, `install_production_helper_2_1_3.py`, manifest `production-deployment-helper-2.1.3.json`, runbook `docs/PRODUCTION_HELPER_INSTALL_2_1_3.md`, test `scripts/tests/production-helper-2-1-3-test.py` wired into CI). 2.1.2 and the shared transaction/environment/V3-policy modules are byte-identical.
- **Decisions:** no new users/groups/FPM UID; `deploy` is the untrusted transfer-only identity and keeps its staging-only NOPASSWD `/usr/local/sbin/wpcaregrid-deploy-priv` grant exactly (installer verifies sudoers bytes and deploy's rule listing unchanged); **no production sudoers rule**; production operations run directly from the Owner root console (sudo/pkexec/doas-originated calls refused). Production FPM keeps `www-data` 33/33 only with the exact confinement binding and a passing root-collected schema-3 observation: all seven service roles attached + enforced and every process with UID/GID 33 (independent of name) mapped to an exact class (FPM pools, nginx, staging job CLI, production deploy CLI) by unit, label, executable and descriptors; unreadable live or reused PIDs hold. Before every operation the production jobs fence must hold: scheduler timer/service masked + inactive, production Supervisor programs absent or exactly STOPPED with autostart=false, both root-owned 0600 Phase B fence markers with exact content. This schema-3 contract is the canonical shared module for the combined GO-13 integration. Owner decisions (2026-11-16): shim-free model (no www-data crontab, system cron line or at job; no unconfined class; seventh role `jobs-legacy-scheduler`); application PHP only as four exact `/usr/bin/php8.4` commands under the separate `wpcaregrid-php-cli-production-deploy` profile (B package 1.0.2), with a deploy-CLI peer class bound to the helper's root console session and inventory re-checks after each PHP command and after activation; Phase B stays disabled and its runner uses `/usr/bin/php8.4`. The runtime identity probe uses only the exact policy Unix socket `/run/mysqld/wpcaregrid-production.sock` (repository G1 source default, not host-verified; root verifies it is the production mysqld's single listener; no TCP fallback) because the deploy-CLI profile has no network. B's candidates 1.0.2 (TCP egress) and 1.0.3 (acceptance-tool gaps) are NOT bound or claimed reviewed; all pins stay unset and production operations held until B's final, independently exact-head-reviewed 1.0.4, whose package/file/role/socket mapping must be confirmed before binding and re-pinning in one change followed by the complete focused suite.
- **Blocker:** `CONFINEMENT_PIN` is unset until the Workstream B package is corrected and approved; until then every production operation refuses with `confinement_package_not_approved` and the policy stays disabled. Setting the pin and re-pinning the helper is the only remaining source change. The production FPM profile is not widened; B delivers the deploy-CLI profile in package 1.0.2.

## Update — 2026-11-15 (GO-8.1 P1: production helper 2.1.1, corrected-policy successor of 2.1.0 — source only)

- **Base:** PR #410 head `744b55225af5f7b063c9817ffd2aef25b6b9d6de`. Source only: nothing installed, no host/database/credential access, no merge, no push.
- **Why:** PR #410 changed `scripts/release_review_policy_v3.py` (exact Owner-ledger correction allowlist), so its SHA-256 moved from `1961bea6…c792` (pinned by helper 2.1.0) to `e5078523…07db`. Two Quality tests then failed: the 2.1.0 manifest/hash test compared the 2.1.0 pin to the mutable live policy, and the entrypoint pin test ended at `production_artifact_identity_mismatch` where it expected `production_helper_manifest_mismatch`.
- **What:** helper **2.1.1** is a separate artifact set (`deployment_backend_v2_1_1.py`, `wpcaregrid-deploy-production-priv-2_1_1.py`, `production_deploy_controller_2_1_1.py`, `install_production_helper_2_1_1.py`, `deploy/sudoers/wpcaregrid-production-v2.1.1`, `deploy/release-manifests/production-deployment-helper-2.1.1.json`, runbook [PRODUCTION_HELPER_INSTALL_2_1_1.md](PRODUCTION_HELPER_INSTALL_2_1_1.md), test `scripts/tests/production-helper-2-1-1-test.py`, wired into CI). Code is identical to 2.1.0 apart from the version and install identity (`.../production/2.1.1/`, `production-v2.1.1.json`, `wpcaregrid-production-v2.1.1`); it pins the corrected policy bytes. Its installer refuses while any 2.0.0 or 2.1.0 artifact is present.
- **2.1.0 is superseded, not edited:** every 2.1.0 artifact is byte-identical (frozen by digest and against the PR #410 head blobs in the 2.1.1 test). Its policy pin is now verified from the immutable snapshot `deploy/release-snapshots/release_review_policy_v3-helper-2.1.0.py.snapshot` (independently equal to blob `f2f971fb…` of commit `063419d`), never from the live source. `production-helper-2-1-0-test.py` changed only to read that snapshot and to split the combined pin test into distinct identity-mismatch and manifest-mismatch tests with a positive control. **2.1.0 must not be installed.**
- **Next / gates:** independent exact-head QA + AppSec PASS records, merge and merge-SHA CI, Owner approval to install 2.1.1, deploy-production identity/environment policy/recovery evidence. `.github/workflows/weekly-dependency-release.yml` and `docs/WEEKLY_DEPENDENCY_RELEASE.md` still name the 2.1.0 helper path and were deliberately not changed. Any further edit of `release_review_policy_v3.py` requires helper 2.1.2 (the 2.1.1 tests fail on drift by design).

## Update — 2026-11-15 (GO-8.1 P1: production helper 2.1.0, V3 release-review successor — source only, draft)

- **Base:** protected primary `7ba182229560927dd9cb20ce9db82aa302e47255` (PR #399 merge). Branch `t3/go-8-1-v3-helper-successor`; draft pull request only, not merged.
- **What:** new production helper **2.1.0** that keeps every 2.0.0 authorization check and replaces the legacy V2 admission (two non-author GitHub `APPROVED` reviews + `WPCG_RELEASE_REVIEW_V2` records) with `verify_agent_release_reviews` (V3): Owner-authored exact PR/head `integration_qa` + `appsec` PASS records, distinct agent labels, malformed Owner records fail closed, no stale-head reuse, no GitHub review object read. Ledger is read completely (count checked before/after). Also fixes a 2.0.0 defect: its GitHub path guard rejected the exact repository resource, so the repository-owner lookup could never succeed.
- **Immutability:** every helper 2.0.0 file (entrypoint, backend, controller, sudoers, installer, manifest, runbook) is byte-identical; the transaction and environment-contract modules are shared and unchanged. New files: `deployment_backend_v2_1_0.py`, `wpcaregrid-deploy-production-priv-2_1_0.py`, `production_deploy_controller_2_1_0.py`, `install_production_helper_2_1_0.py`, `deploy/sudoers/wpcaregrid-production-v2.1.0`, `deploy/release-manifests/production-deployment-helper-2.1.0.json`, runbook [PRODUCTION_HELPER_INSTALL_2_1_0.md](PRODUCTION_HELPER_INSTALL_2_1_0.md), test `scripts/tests/production-helper-2-1-0-test.py` (wired into CI).
- **Not done / gates:** nothing installed on any host; no staging/production access; no database change; no merge. Still required: independent exact-head QA and AppSec agent PASS for the PR, merge and merge-SHA CI, separate Owner approval to install (the installer refuses while any 2.0.0 artifact is present), deploy-production identity/controller checkout/environment policy/recovery evidence. **Production remains HOLD / NO-GO; not release-ready.**

## Update — 2026-11-15 (GO-8.1 source integration and recovery qualification)

- **Authoritative primary:** `56abfc26a44760b7272f6802a5a76760ea1adf9f`, the squash merge of PR #398. Its PR-head required checks passed before merge; exact merge-SHA CI was still running at the last verified poll and must be rechecked before claiming post-merge green.
- **Phase 2B definer gate:** PR #398 adds the forward-only verifier and effective-config preflight. A later independent QA review found that the new preflight also blocked rollback to pre-verifier releases. A corrective source change is in progress; it must pass exact-head QA/AppSec and CI before its behavior is relied on.
- **Synthetic MySQL evidence:** the qualification result remains `UNRESOLVED_SUPER_ONLY`. The app account fails with 1419 on MySQL 8.4.11 with binlogging ON and trust OFF; only the tested temporary-SUPER DBA path succeeded. This does not authorize a production privilege window.
- **Restore evidence:** existing CI restore checks do not exercise post-Phase-2B DEFINER dumps under the strict trust-OFF contract, and the standalone isolated restore auditor rejects DEFINER clauses. A separate disposable two-server synthetic restore rehearsal is being added; no release-bound production backup or restore receipt is recorded by it.
- **B16G314:** the host is not linked/approved in T3 and its access request remains pending. No host privilege changes or staging/production access were attempted. The local Docker socket is unavailable to the unprivileged session.
- **Readiness:** staging and production remain **HOLD / NO-GO**. The executable next step is to complete and independently review the corrective CI/recovery change, then obtain approved B16G314 access or finish the isolated CI restore rehearsal. A real release-bound backup/restore receipt, durable definer approval, and controller/DBA-window support remain required before any migration-bearing staging deploy.

Evidence and operational design: [Phase 2B DBA migration runbook](PHASE2B_DBA_MIGRATION_RUNBOOK.md); synthetic rehearsal details are emitted by the qualification workflow and are not production evidence.

## Update — 2026-11-10 (source integration: GO-5.3, recovery harness, Platform Update Intelligence)

- **Authoritative primary:** `0049ddc0782eab8204acb877dc777d55d64d550d` after the six merges below, `f17e79a3c7a841c96f7c1a57c34f18d7ee8e81dc` after the P1 follow-up (#358 `737434f3`, #359 `f17e79a3`); exact merge-SHA CI (workflow `CI`) passed 38/38 jobs and 7/7 required checks for #356, #351, #355, #352, #353, #354 and #358. The merge-SHA CI of #359 (run 42883046719) was still running when this was written; its result is recorded in the Integration ledger #174, not here. Evidence: Integration ledger #174.
- **Merged (in order, each with its exact merge-SHA CI):** #356 GO-5.3 initializer test-fixture race + Gitleaks pins (`f6f8a78a`), #351 transactional GO-5.3 helper upgrade tool (`cc46e2a7`), #355 historical-migration recovery harness (`b03d648f`), #352 Platform Update Intelligence backend (`8a660982`), #353 Owner page System → Platform Updates (`f0e24e8d`), #354 notifications (`0049ddc0`). #357 was closed as superseded by #356.
- **Platform Update Intelligence:** component inventory (Composer, npm, runtime/OS/connector read-only), OSV advisory check, daily scheduled check and digest, read-only Owner page, manual queued check, critical / non-critical notices with escalation, failed-scan alert, per-recipient de-duplication, structured failure log + Owner audit entries, feature flag `PLATFORM_UPDATES_ENABLED` (default off). It reports only; there is no automatic update mode. Not covered: Ubuntu/OS and PHP/MySQL advisories, connector-specific intelligence, available-newer-version detection, Docker and GitHub Actions advisories, per-owner notification preferences (Phase E and later).
- **P1 follow-up (Owner GO "P1 Fixes & Controlled Merge", merged):** #358 reads `PLATFORM_UPDATES_ENABLED` fail-closed (previously `no`/`off`/`disabled` switched the feature on); #359 puts every entry point behind one environment gate (`PlatformUpdateGate`, built on `StagingSchedulePolicy`), so a stack recognised only by host or profile, or without proof, can no longer reach the advisory source or send mail through the command, job, Owner button, scanner or notifier; this documentation PR corrects `STAGING_SCHEDULER.md` (21 tasks), `STAGING_ACTIVE.md` and this file. Open proposal for the Owner (not implemented): `STAGING_ACTIVE_EXTERNAL_SERVICES` opens every external fence at once, including website probes against all customer sites in the staging database; a Platform-Updates-only outbound opt-in would need a new config switch.
- **Not established:** staging acceptance and production readiness. Nothing was deployed, enabled or run on any host. The GO-5.3 helper is merged as source only; installing it, initializing or starting a G1 instance, and any staging deploy each need a separate Owner GO. Facts about the VPS in the ledger are historical, not current runtime evidence.
- **Known open items:** the intermittent `SyntheticWebsitePairingTest` failure (run 42793452488) has no established root cause; open PR #350 (staging-next queue monitoring scoped to active workers) is not merged and its last CI run was red before the fixture fix; the `phase_b_policy` for migration releases and a proven database restore are prerequisites for a staging deploy that carries migrations.

## Update — 2026-11-09 (Owner decision: `staging_active` profile for staging-next)

- **Decision:** staging-next is a full-function development, integration and demonstration environment; `marketing_only` was a temporary deployment state. The final staging profile is `staging_active`, valid only on the isolated staging-next stack. Production keeps `marketing_only` and cannot enable the new profile.
- **Source (this change):** `MarketingOnlyReleaseGate` gains the `staging_active` branch (full application behind exact environment identity, HTTPS origin, exact host and live-database identity); Stripe routes open only with test-mode keys; Connector API and external-service routes stay closed until the Owner opens them; `StagingMailGuard` blocks all mail to non-allowlisted recipients on staging-next; `system:check` reports `staging_isolation`. Details and the Owner-GO deployment/rollback plan: [STAGING_ACTIVE.md](STAGING_ACTIVE.md).
- **Not done:** no VPS change, no deployment, no worker/scheduler start, no external service. Installed staging SHA at the time of writing: `f5e9c562b4d896d944104f375008e04b1a7ebc21`. The Owner account exists and is kept; activation is pending the Owner (`owner:user` re-issues a link).
- **Independent of** the G1 MySQL hotfix; no G1 file or state was touched.

## Historical status snapshot — 2026-11-04 (Owner Laravel marketing-release decision)

This dated section records the state and decisions as of 2026-11-04. The current 2026-11-30 status and Owner decision ledger are recorded at the top of this document; historical host observations here are not current evidence unless explicitly revalidated.

### Active milestone and environment boundary

- **Active milestone:** P0 HU/EN marketing-only MVP. The first release exposes public marketing content only; paid services, customer registration, checkout, payment and SaaS activation are disabled. Staging synchronization and marketing acceptance are the immediate path. Production still needs a separate release decision.
- **Authoritative primary:** `06d35a28453445ed19bdc11e62592e187e17dbf8`; exact merge CI [41817511959](https://github.com/zsoltacsai/wpcaregrid/actions/runs/41817511959) passed 38/38. Marketing E2E [41748568634](https://github.com/zsoltacsai/wpcaregrid/actions/runs/41748568634) passed on application SHA `7355788882e026db7c4a6d37db2b957740b5f385`; the later primary changes were documentation-only.
- **Staging:** Read-only check through the approved `caregrid-staging` SSH alias at 2026-11-04 11:27 UTC returned SHA `761e0e5d37558da808ac961ca2d2a68b4ffab0db`, clean worktree, and PHP CLI `8.4.27`. Deploy-user access cannot run the root-only helper preflight (`privileged helper requires root`), so it is not revalidated here. The PHP 8.4 bootstrap was previously reported complete; that does not make the application release ready.
- **Source relationship:** the previously observed range from staging to application SHA `735578...` was broad and included runtime/deployment, billing/checkout, Connector, backups, migrations, localization and marketing. Do not cherry-pick marketing files from this dependency chain.
- **Database/recovery:** Owner reports the hosting provider performs weekly server backups; no provider-side backup date or restore record was available through the authorized repository/read-only SSH path. This remains an Owner-reported safeguard, not proof of an application/database restore. The controller creates and gzip-checks a DB dump but does not verify restoration. Its migrations can change database state; fresh backup and demonstrated recovery remain mandatory. Restore provisioning and transfer investigation are paused; no alternate transfer is authorized. `STAGING_DEPLOY=NO-GO`.
- **Runtime policy:** Laravel server Quality and CI run PHP 8.5. This CI setting does not authorize a staging or production runtime operation. Do not spend server compatibility work on PHP 8.3 or older, and do not reopen the closed PHP 8.2 investigation. The separate WordPress Connector PHP 8.2–8.5 matrix is unchanged.
- **Workers:** accepted phase classification is closed. No new worker-runtime defect is established. Marketing-only deployment must keep scheduler/workers fenced and preserve pending jobs; strict RUNNING contract applies after recovery restarts workers. No current worker/scheduler change is recorded here.
- **Payments and customer accounts:** not part of the marketing-only MVP. Registration, Stripe Checkout, webhook provisioning and service activation remain inaccessible. Sandbox/test validation for later paid-service readiness is separate; `STRIPE_ALLOW_LIVE_MODE=false`, and real payment needs explicit Owner authorization.

### MVP capability and commercial decision status

- Exact-source CI/E2E and source tests establish implementation evidence only. They do not establish production readiness.
- Current `config/pricing.php` uses IDs `wordpress.basic`, `wordpress.business`, `wordpress.secure`, `woocommerce.basic`, `woocommerce.business`, `woocommerce.secure`. The 39,900 HUF/month value is `woocommerce.secure`. “Standard”/“Premium” are not authoritative identifiers unless mapped by the locale source.
- `wordpress.basic` (8,990 HUF/month) is a possible later paid-service candidate, not part of the marketing MVP and not sale-approved: its source-defined promises include core/plugin/theme updates, remote backup, uptime monitoring, monthly security checks and activity log; its entitlement also says restore-eligible. Service/provider readiness, actual restore and staffed delivery are not evidenced. No current package is verified ready for sale. Do not invent a maintenance-only package or silently change advertised entitlements.
- Full M15 customer-facing Backup & Restore moves to the first post-production milestone, but corresponding customer capabilities must remain unavailable until accepted. The existing plan catalogue's backup/restore entitlements need to be reconciled to the exact initial scope before any offering is enabled.
- Hungarian customer email is recorded as NOT READY in the release checklist; staging delivery and onboarding must verify language-specific activation and payment messages or hold the affected offer.

### Staging and production decisions as of 2026-11-04

- **Staging:** no application synchronization/deployment, migration or Nginx reload has been performed for current primary `06d35a28453445ed19bdc11e62592e187e17dbf8`; staging remains `761e0e5d37558da808ac961ca2d2a68b4ffab0db`. The only authorized release path is the full Laravel application through the existing controller, which runs migrations even for `marketing_only`. Keep the fresh backup/recovery, migration rehearsal, PHP 8.4/Nginx, worker/scheduler fencing, controller and post-deploy browser gates.
- **Release architecture:** no static marketing site or alternate application architecture is authorized. The full Laravel release can change database state and remains subject to the recovery gate.
- **Restore route at snapshot time:** provisioning and staging-to-WSL transfer work were paused. The 2026-11-30 current decision ledger reopens only bounded weekly-backup/isolated-restore qualification; WSL transfer and provider contact remain unauthorized.
- **Production:** NO-GO until the marketing-only exact scope passes production-readiness gates and a separate Owner production decision is recorded. Do not enable customer registration, paid activation or live payment as part of the marketing MVP. No production operation occurred in this work.
- **Post-production infrastructure/M15:** daily S3-compatible DB backup, encryption/retention/failure monitoring, secure DB administration, restore tooling and periodic isolated restore verification, plus full customer-facing M15 Backup & Restore. Keep customer features unavailable until separately accepted; maintain backup/recovery/rollback controls for DB-changing releases.

### Decision dispositions recorded in the 2026-11-04 snapshot

| Decision ID | Date / owner | Decision and reason | Evidence / affected area | Status / reopening condition |
|---|---|---|---|---|
| `DEC-2026-11-04-MVP-001` | 2026-11-04 / Owner | Earlier P0 revenue-service-first interpretation; M15 deferral and minimum recovery gate remain in effect, but customer/payment activation is no longer the first MVP scope. | Superseded by the Owner's marketing-only MVP decision; existing release records. | **SUPERSEDED** by `DEC-2026-11-04-MARKETING-MVP-001`; retain as decision history. |
| `DEC-2026-11-04-MARKETING-MVP-001` | 2026-11-04 / Owner | First release is HU/EN marketing-only. Paid service activation follows service, financial and operational readiness; customer registration/payment are disabled for the first release. | Latest Owner directive; marketing-only gate, exact-primary CI/E2E evidence, release checklist and roadmap. | **ACTIVE**; reopen only on a new Owner decision after scope-specific service and release gates are evidenced. |
| `DEC-2026-11-04-RESTORE-001` | 2026-11-04 / Owner | Earlier preference for isolated restore target, with authorized WSL transfer as fallback. | Superseded by `DEC-2026-11-04-RELEASE-SIMPLIFICATION-001`. | **SUPERSEDED at this snapshot**; later reopening is in the current ledger above. |
| `DEC-2026-11-04-RELEASE-SIMPLIFICATION-001` | 2026-11-04 / Owner | Prioritize marketing-only MVP; pause restore provisioning/transfer and external correspondence; defer daily S3 backup, DB admin, restore tooling and customer-facing M15. Preserve pre-deployment backup, recoverability and safe rollback. | Current controller runs migrations unconditionally; weekly backups were Owner-reported only. | **ACTIVE at this snapshot**; current partial supersession is recorded in the ledger above. |
| `DEC-2026-11-04-LARAVEL-ONLY-RELEASE-001` | 2026-11-04 / Owner | Require the existing full Laravel deployment path; do not create a static marketing site, alternate system or new application architecture. Keep marketing-only feature fences and the database recovery gate. | Latest Owner directive; controller unconditionally runs migrations; restore proof absent. | **ACTIVE**; use the existing controller only after all release gates pass. |
| `DEC-2026-11-04-PHP-001` | 2026-11-04 / Owner | Laravel runtime minimum is 8.4; 8.5 is planned validation; no 8.5 cutover. Connector PHP matrix remains separate. | Owner policy; CI matrix and PHP runtime lifecycle docs. | **ACTIVE**; reopen only by explicit Owner policy update. |
| `DEC-2026-11-04-PAYMENT-001` | 2026-11-04 / Owner | Sandbox until explicit GO for live payments. | Stripe test-mode policy and Owner directive. | **ACTIVE**; live mode requires separate explicit Owner GO. |

### Next-action note recorded in the 2026-11-04 snapshot

The next-action summary for the 2026-11-04 snapshot is historical. Current deployment blockers and the bounded recovery authorization are recorded in the 2026-11-30 update at the top of this document.

**Canonical references:** milestones/backlog: [Master Roadmap](MASTER_ROADMAP_AND_INTEGRATION_PLAN.md); release gates: [Release Checklist](RELEASE_CHECKLIST.md); deployment/recovery: [Deployment](DEPLOYMENT.md); server PHP policy: [PHP Runtime Lifecycle Policy](PHP_RUNTIME_LIFECYCLE_POLICY.md); backup behavior: [Backup Engine](BACKUP_ENGINE.md) and the linked M15 isolation contracts; payment sandbox: [Stripe Test Mode](STRIPE_TEST_MODE.md); locale/currency behavior: [Localization](LOCALIZATION.md).

## Historical authoritative milestone status — 2026-10-24 18:58 UTC

**M14 CLOSED — VERIFIED** within the Owner-approved bounded engineering and security-audit criteria. This is not a malware-free assertion, full filesystem coverage, independent penetration-test certification, production launch approval, or permission to bypass M15 pilot-entry gates.

The M14 runtime release is PR #171, merge SHA `b152fcfc53543938c27d820d966ca99bd56e22d6`; exact merge-SHA [CI run 40108236754](https://github.com/zsoltacsai/wpcaregrid/actions/runs/40108236754) succeeded (30/30 jobs), including the Server MySQL process-concurrency gate. The Owner reports that the protected staging controller deployed this SHA under receipt `release-20261024T165817.155049Z-b152fcfc53543938c27d820d966ca99bd56e22d6.json`; reported checks included exact runtime SHA, clean checkout, `/up` HTTP 200, protected configuration HTTP 403, and healthy deployment-controller, scheduler, and queue checks. Codex did not independently inspect staging in this documentation pass.

The accepted Integrity operation remains scan `01a16dfa-afed-735f-a4fd-2eafcd0a8a3d` on `https://kiszov-szeged.hu` (Website `01a16409-3537-7061-993d-a18fccd5b945`): `COMPLETED`, 5,930 verified, 0 modified, 0 extra, 1 missing, 4 unavailable, 0 findings. Coverage is incomplete; this is not a Malware scan or malware-free claim. The historical notification delta is unknown. The updated Integrity counters were deployed, but authenticated Operator UI visual verification was not completed after the browser session expired; carry it into M15.

PRs #165 and #166 subsequently merged dependency updates at `092b18198f248385849c2fb59414d055ef811bd5` and current primary HEAD `761e0e5d37558da808ac961ca2d2a68b4ffab0db`. Their exact-SHA CI runs [40117322988](https://github.com/zsoltacsai/wpcaregrid/actions/runs/40117322988) and [40119815251](https://github.com/zsoltacsai/wpcaregrid/actions/runs/40119815251) succeeded, each 30/30. The Owner reports both dependency releases were deployed to staging; their separate receipt is not archived here.

**M15 remains separate:** carry forward offline Connector and stale-backup warnings, incomplete Integrity coverage, authenticated Operator UI visual verification, actual pilot-host compatibility, site consent/scope, monitoring, backup and recovery assurance. **M17 remains separate production readiness:** independent penetration testing, production security verification and DR, legal/accounting decisions, and production payment/release authorization. **M16 — PROPOSED / TO BE FORMALIZED BY MASTER ROADMAP.**

The historical snapshots below preserve what was known at their original timestamps. Older `BLOCKED`, `NOT READY`, `UNKNOWN`, and pending-#171 statements are superseded for current M14 status by the authoritative status above, not erased or retroactively rewritten.

## Historical snapshot — pre-#171 M14 audit state (2026-10-24; superseded by the authoritative status above)

Latest primary merge SHA `5ea05192581e5ca98945669be6aa2cfbcff7bd86` was
verified with [exact merge CI run 40101414072](https://github.com/zsoltacsai/wpcaregrid/actions/runs/40101414072):
30/30 jobs succeeded, including the Server MySQL process-concurrency gate.
The Owner-approved Integrity scan on `kiszov-szeged.hu` is complete with
Connector job 48 terminal success; exact identity, counters, M12 evidence,
side-effect limitations and the 11-row M14/M15/M17 disposition are recorded in
[`reports/m14/m14-final-audit-2026-10-24.md`](../reports/m14/m14-final-audit-2026-10-24.md).

The audit found that the Operator scan history omitted missing, extra and
unavailable Integrity coverage counts. A focused Blade/localization change and
rendering regressions (including absent-count behavior) are prepared on
isolated branch `codex/m14-final-audit`.
Because this changes runtime UI, M14 remains **BLOCKED pending exact-head CI,
protected merge and protected staging deployment/read-only smoke for that
change**. The prior successful scan is not being repeated. The historic
notification delta and exact paths behind one missing/four unavailable items
remain unknown and are recorded without a zero-side-effect or complete-coverage
claim.

> Kept up to date at the end of every milestone (see CLAUDE.md §27).
> A new session should read CLAUDE.md, this file and the relevant docs, then run `git status` and `git log --oneline -12`.

**Snapshot last updated:** 2026-10-24. Current status is in the section above.

## M14.7/M14.8 latest evidence — Owner-approved real-site Integrity acceptance (2026-10-24)

Primary branch `claude/ecstatic-wozniak-oemyuf` and protected staging were verified at merge SHA `8262bb60dccf5bd8681e4a97ac1d8cd56128d603`. Exact-SHA Actions run [40092077613](https://github.com/zsoltacsai/wpcaregrid/actions/runs/40092077613) passed 30/30 jobs, including the MySQL process/concurrency gate. The protected deployment receipt and runtime SHA matched this release. The Owner-approved read-only M12 readback [40095400109](https://github.com/zsoltacsai/wpcaregrid/actions/runs/40095400109) reported all six privacy gates `FALSE`, staging identity `stg1.wpcaregrid.com` / `https://staging.wpcaregrid.com`, and global `security.incidents.auto_open=TRUE` plus `security.incidents.auto_backup=TRUE`; neither global setting was changed.

The Owner approved the existing registered, subscribed `https://kiszov-szeged.hu` site as a real, production-like target for a bounded Integrity scan and formally replaced the requirement to provision another disposable external WordPress site solely for this operational scan criterion. The completed scan is `01a16dfa-afed-735f-a4fd-2eafcd0a8a3d`; Website `01a16409-3537-7061-993d-a18fccd5b945`; active Connector `01a16533-b4a5-7271-89f7-c032bae5b643`, version `0.4.7`; WordPress `7.1.3`; customer-hosted PHP `8.2.35`; Connector job 48 completed once with `SCAN_COMPLETED`. Coverage: 5,930 verified, 0 modified, 0 extra, 1 missing, 4 unavailable; 0 findings. The missing/unavailable items remain a coverage limitation; the result is not a Malware scan or a malware-free claim. Remediation was disabled. The Owner-reported scan window had no incident or backup; a complete notification-channel delta was not retained and remains unverified. No global incident/backup toggle was changed.

The exact scan and the revised acceptance route are recorded in [the real-site acceptance report](../reports/m14/owner-real-site-integrity-acceptance-2026-10-24.md), [the decision register](../reports/m14/owner-questionnaire.md), and [the M14 closure criteria](../reports/m14/m14-closure-criteria.md). The old `NO COMPLETED STAGING SCAN` claim is superseded for this operational Integrity-execution criterion only. The real site remains an ordinary subscribed Website; synthetic fixture policy and entitlements were not applied to it.

**Milestone status: M14 BLOCKED — NOT CLOSED.** The app-security and tenant-isolation audit documents still classify portions of their scope as `PARTIAL`; the complete supply-chain, compatibility, Connector/archive, operational side-effect, and backup-entitlement audit dispositions have not been reconciled in this closeout. The coverage exceptions need triage, notification deltas are incomplete, and the independent-review residual remains open. M14.8 is not ready until these mandatory audit and risk-disposition records are completed. The scan closes the operational Integrity execution evidence gap, not all M14.7/M14.8 requirements. No further live scan is warranted solely for acceptance-path identity.

## Historical M14.7 status snapshot — Owner-reported staging evidence (2026-10-19; superseded above)

Authoritative primary is `5e1e8f68951b2925e57dd406a9b3fcd1a7923799`; merged-primary run [39255687374](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39255687374) passed all seven required jobs, including the explicit Server MySQL process-concurrency gate. PR #131 integrated the M14.7 recovery candidate; PRs #129/#130 are superseded historical candidates and are not to be recreated or remerged.

The Owner reports that a Rackforest-console read-only session on 2026-10-19 observed staging `stg1.wpcaregrid.com`, checkout `/var/www/wpcaregrid`, non-root `deploy` (UID 1000), clean worktree, Laravel Git HEAD `be427a17320ca7aba9ec292d2c288813df5f7c07`, PHP CLI `8.4.26`, and `70,385,975,296` free bytes. The Owner also reports running the merged audit runner whose repository SHA-256 is `7ba37058f137f65294fb0082f83d1d9418ad9e15fd74e40da7cdb2b6f022a73e`. Codex did not access staging. The complete JSON, audit ID, and exact execution time are not archived; the disk figure has not been reconciled against the complete original JSON. Treat these as Owner-provided observations, not independently verified Codex results.

In a separately Owner-authorized read-only Laravel configuration inspection, the Owner reports that `runuser -u deploy -- timeout 20s php /var/www/wpcaregrid/artisan config:show privacy --no-interaction` displayed all six M12 gates as `false`. This is an effective-configuration readback for the reported staging state at that session, not repository-default evidence and not a promise about a later deployment/configuration. The date is known; the exact UTC time and complete captured output are not archived. The earlier `UNKNOWN` results below are preserved as historical and superseded only for this reported observation. M147-F02 remains open pending auditable evidence retention and fresh pre-scan verification.

Staging is 104 commits behind primary (`be427a…` is an ancestor of `5e1e8f…`). The intervening changes include feed download/import bounds and atomic index handling, incomplete-coverage posture logic, scanner evidence changes, and the audit/evidence/test harness. No Laravel migration changed in this interval, and no tracked Connector runtime source file changed (the WordPress manifest/lock and tests did change); the installed staging Connector fingerprint/pairing is still unknown. The current staging scanner therefore does not validate the merged-primary scanner behavior. No deployment or scan was performed.

M147-A/B/C/D remain closed within their recorded scopes; M147-E.1 remains planning-only/closed. E.2a has Owner-reported identity and M12 evidence but incomplete archival; E.2b remains **NO-GO / NOT AUTHORIZED** and no scanner ran. AS-16/M147-F01, M147-F02 through F06, M147-F08, and CI-REL-01 remain open at their stated scopes. M147-F07's previously bounded synthetic closure is reopened for a newly reproduced failed-publication path; a narrow fix and regression test are prepared below, pending exact-head CI/review. M147-C-02 and M146-F08 retain their bounded prior closures. M147-F remains not started. M14.7 remains incomplete, approximately 65% by delivery estimate; M14.8 is **NOT READY**.

Merged-primary local synthetic checks on 2026-10-19 also passed: scanner/posture feature suite after the narrow fix, 15 tests / 170 assertions; full Laravel Security feature directory, 103 tests / 1,783 assertions; staging audit runner suite, 8 tests / 55 assertions; M147-A Node safety suite, 11/11; and guarded selected browser E2E, 14/14 on a tree identical to primary. These do not cover live feed provenance/SSRF variants or operational side effects. The exact CI run's Connector MariaDB passed; CI-REL-01 remains OPEN because no new MariaDB root-cause/fault-injection evidence was established in this pass. Exact-head CI for the unmerged fix is pending.

## Historical M14.7 closure recovery — expanded local evidence snapshot (2026-10-19; superseded below)

This was the then-current candidate snapshot before PR #131 merged. It is retained without rewriting its earlier conclusions.

The current unmerged implementation/evidence candidate is PR [#130](https://github.com/zsoltacsai/wpcaregrid/pull/130), branch `codex/m147-closure-recovery`. Its last code-change commit is `544333f0629c50ac829315698b4a51887563d124`; documentation reconciliation is at `ecfae2b4d65c998f7220c8b2957ac374833e9793`. The protected primary remains `9e11c2035cd343b8cc1615fee4dbcf4a34c16cd9`; PRs #129 and #130 remain open and unmerged. Local isolated Playwright ran the complete selected security-relevant matrix on `5c350b759bed438eb8d967dd329a944a53b91a74`: **14/14 passed**. The separate Laravel Security feature suite passed **102 tests / 1,778 assertions / 0 skips**. The earlier full Laravel strict-MySQL suite passed **1,411 tests / 20,776 assertions / 0 skips**; the supported local Connector suites and prior platform-specific failures are reconciled in the [recovery evidence](../reports/m14-security/m14-7-closure-recovery-evidence.md). These results do not establish staging or live scanner behavior.

Exact-head CI [39233009685](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39233009685) on code-change commit `544333f0629c50ac829315698b4a51887563d124` passed **7/7**. After the documentation reconciliation commit `ecfae2b4d65c998f7220c8b2957ac374833e9793`, exact-head CI [39234984289](https://github.com/zsoltacai/wpcaregrid/actions/runs/39234984289) also passed **7/7**. The required Server MySQL process/concurrency gate passed in both runs, including all nine required files. Connector WordPress MySQL and MariaDB each passed 210 tests / 1,828 assertions / 3 documented skips. The earlier JsonException was a confirmed test-harness JSON signal publication race fixed by atomic temp-file/rename; the formerly failing lock-succession test passed on both engines. **CI-REL-01 remains OPEN pending Owner review/protected merge**, while the identified harness defect is fixed and exact-head validated. The full Stripe-hosted payment browser flows remain unrun because isolated Stripe TEST, public webhook and Mailpit infrastructure was not available; M147-F05 remains OPEN.

Historical run [39230906190](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39230906190) on `512412eba05ef0e521c3365c89e34ab934615c39` completed **6/7**: Connector WordPress MySQL failed in the lock-succession test with `JsonException` after the child observed an incomplete JSON signal; Connector MariaDB passed. Source review confirmed a test-harness publication race (non-atomic final-path write observed by an existence-based reader). The subsequent atomic temp-file/rename correction was validated by the current 7/7 exact-head run above; the 20-second deadline and lock assertions were not weakened. The Server MySQL suite and mandatory process/concurrency gate passed on run 39230906190 as well.

All six live M12 gate values remain **UNKNOWN**. No staging, SSH, Rackforest console, production, customer site, live feed, scanner, queue, external notification, backup/restore, remediation, deployment, Stripe or AI operation occurred. M147-E.2b remains **NO-GO / NOT AUTHORIZED**. AS-16/M147-F01, M147-F02 through F06, M147-F08 and CI-REL-01 retain their open dispositions; no finding is closed by this candidate. M14.7 is **incomplete**, approximately **65%** by delivery estimate, and M14.8 is **NOT READY**.

## M14.7 closure recovery — local engineering candidate (2026-10-19)

Authoritative primary was reverified at `9e11c2035cd343b8cc1615fee4dbcf4a34c16cd9`. PR #129 remains open and unmerged at `0c51d0966bc083c48bbba49ae3314e7968ec2b18`; its exact-head run [39170388169](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39170388169) passed 7/7, including the Server MySQL process/concurrency gate. That CI evidence applies to PR #129 only. The separate `codex/m147-closure-recovery` branch is an implementation/evidence candidate; it is not merged and has no exact-head CI result until its PR is created and checks complete.

This candidate adds a manually invoked, standalone, fail-closed staging identity audit with an M12 mode that returns `UNKNOWN` rather than reading live configuration; it improves the exact-commit-guarded local Connector browser harness; and it adds bounded, redacted diagnostics/worker cleanup to the Connector process-concurrency test. The isolated Connector browser suite passed 3/3 on commit `510aeac849c022786978f6d3c87384dc557afdcc`. This is not staging validation. CI-REL-01 remains open because no local MariaDB process/concurrency reproduction was possible and the timeout root cause remains unproven. See the [recovery evidence](../reports/m14-security/m14-7-closure-recovery-evidence.md).

All six live M12 gates remain **UNKNOWN** and were not read. M147-E.2b remains **NO-GO / NOT AUTHORIZED**; M147-F remains not started, and M14.8 remains not ready. No SSH, staging, production, customer-site, scanner, feed sync, queue, backup, restore, remediation, deployment, or live external service operation occurred. M147-A/B/C/D remain closed within their documented scopes; M147-E.1 remains planning-only. M14.7 remains incomplete (approximately 65% estimate, not a security score). No finding is closed by this candidate.

## Current milestone — M147-E.2a RO-00 blocked; no authenticated access

**Update (2026-10-18):** Owner authorized only RO-00–RO-04 within 18:00–18:30 Europe/Budapest. RO-00 was attempted during that window using unauthenticated SSH key scanning to the approved endpoint. The local OpenSSH client failed KEX negotiation (`sntrup761x25519-sha512@openssh.com` unsupported); its compatibility option was also unsupported. No server host key/fingerprint was obtained or compared, and no authentication or remote command occurred. Per the stop rule, RO-00 is BLOCKED and RO-01–RO-04 were NOT EXECUTED. This was an unauthenticated SSH protocol contact, not authenticated staging access. All six live M12 values and all staging application/runtime state remain UNKNOWN. M147-E.2b remains NO-GO / NOT AUTHORIZED. No scanner, feed, queue, backup, restore, remediation, quarantine, deployment, or configuration operation occurred. See the [E.2a evidence](../reports/m14-security/m14-7-e2a-staging-preflight-evidence.md).

## Current milestone — M147-E.2a preflight blocked before connection

**Current status (2026-10-18):** M147-A/B/C/D remain CLOSED within their documented scopes. M147-E.1 is CLOSED — PLANNING ONLY. An E.2a execution-record draft was supplied but is explicitly NOT APPROVED FOR EXECUTION; it lacks the trusted host identity pin, active time window, authorization reference/final approval, and exact reviewed command list. The mandatory stop rule was applied. **NO LIVE STAGING ACCESS PERFORMED.** All staging identity/runtime/configuration facts and all six live M12 gates remain UNKNOWN. Read-only preflight result: BLOCKED; M147-E.2b: NO-GO / NOT AUTHORIZED. No scan, feed request, queue action, incident, notification, backup, restore, remediation, quarantine, deployment or configuration change occurred. Details: [E.2a preflight evidence](../reports/m14-security/m14-7-e2a-staging-preflight-evidence.md). M147-F remains NOT STARTED; M14.8 remains NOT READY.

The previous E.1 status summary below records the state at that planning closure and is retained as historical evidence; this section is the latest status.

## Historical milestone — M14.7 M147-E.1 closed (planning only)

**Current status (2026-10-18):** M147-A/B/C/D are closed within their documented scopes. M147-E.1 is **CLOSED — PLANNING ONLY** by PR #127, merged at `f0bdbf5ad4c06160613fc5283a779707da28aea0`; exact merged-primary CI run [39131255646](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39131255646) passed all seven required jobs, including the Server MySQL process/concurrency gate. This closure does not validate staging. M147-E.2 is **NOT AUTHORIZED / NOT EXECUTED**, M147-F is NOT STARTED, and M14.8 is NOT READY. All six live M12 gates remain UNKNOWN and were not read or changed. Source review confirms scan completion can write scan/finding/audit/posture state and can open an incident and request a full backup for qualifying findings; M147-F04 remains open. See the [E.1 readiness plan](../reports/m14-security/m14-7-e1-readiness-plan.md), [runbook proposal](../reports/m14-security/m14-7-e1-staging-runbook.md), [risk matrix](../reports/m14-security/m14-7-e1-risk-matrix.md), [Owner checklist](../reports/m14-security/m14-7-e1-owner-approval-checklist.md), [E.1 closure report](../reports/m14-security/m14-7-e1-closure-report.md), and [M147-D closure report](../reports/m14-security/m14-7-d-closure-report.md).

M14.7 estimated implementation progress remains approximately **65%**; this is a delivery estimate, not a security score. The E.1 planning work does not count as operational scanner validation.

The following project snapshot predates the current M14 milestones and is retained as historical context; its staging, branch, and local-work status statements are not current release evidence.

## Historical local milestone — Cloudflare DNS Owner integration

Implementation is in progress on `claude/ecstatic-wozniak-oemyuf` at the unchanged base `dc1409e9d109118d8f5be560c0a346e4eb504bac`. Adds encrypted Owner Integration token mapping, exact-zone allowlisting, a read-only-capable Cloudflare API adapter, validated/idempotent record planning, explicit preview/apply, protected-record safeguards, audit events, Owner UI and mocked tests. **No staging deployment or Cloudflare API call has been made, and no DNS has been changed.** After adversarial review, validation used an isolated checkout and disposable MySQL schema: 784 tests / 12,441 assertions / 6 skipped; 44 focused Cloudflare/security tests / 145 assertions; Pint 554 files; PHP syntax 22 changed/new files. The frontend build, whitespace check and local secret-pattern scan also pass. Gitleaks is unavailable in the local/isolated environment. Keep `.claude/` untouched and uncommitted.

## Historical branch and HEAD snapshot

- Branch: `claude/ecstatic-wozniak-oemyuf` (also the main branch used for PRs)
- Latest commit: **Add owner coupons and custom offers** (local, not pushed; `git log --oneline -3` shows its hash)
- Before it (pushed, CI green): `321bda1` **Upgrade GitHub Actions runtimes**, `c5b60ab` status update, `8afa9d6` **Add bilingual frontend and customer portal**
- Before it (pushed, CI green): `f1f172d` **Fix login configuration**, `6e159e5` **Complete Hungarian public content**, `5231eeb` **Staging deployment preparation**, `7d6327c` status update, `836316f` MySQL test fix, `eeb1ada` **Complete Stripe product validation**, `0b54777` **Real Stripe Test Mode Validation**
- Earlier: `9171262` status update, `3f01f5d` CI configuration fix, `050afe0` **Production Hardening, CI & Release Readiness**
- Earlier: `2f7d0b4` Owner Admin & Content Management, `4076684` Security & Malware Engine, `ba2d1db` Internal Operator Console
- Everything up to `321bda1` is pushed to `origin` (github.com/zsoltacsai/wpcaregrid); the newest commit is local until a push is requested; never force.
- Separate small fix, committed on its own as **Fix login configuration** (after the Hungarian content commit): empty `MARKETING_*_URL` values (as shipped in the old `.env.example`) turned the header and footer Login link into a dead link; `config/marketing.php` now treats empty as unset. Contact, Terms, Privacy and Cookie pages are still not built, so those links point at their default paths and answer 404.

## Completed milestones

| Milestone | Commit | Docs |
| --- | --- | --- |
| Public homepage, pricing engine | earlier | README.md |
| Stripe Checkout MVP, customer accounts, subscription lifecycle | earlier | README.md |
| Customer onboarding, WordPress Connector | earlier | docs/CONNECTOR.md |
| Backup Engine | `7ed8ade` | docs/BACKUP_ENGINE.md |
| Secure WordPress Admin Access | `cac19b1`, `d4dcda0` | docs/ADMIN_ACCESS.md |
| Internal Operator Console | `ba2d1db` | docs/OPERATOR_CONSOLE.md |
| Unified Site Health + Security & Malware Engine | `4076684` | docs/SECURITY_ENGINE.md, MALWARE_SCANNING.md, SECURITY_FINDINGS.md, SECURITY_INCIDENTS.md |
| Owner Admin & Content Management | `2f7d0b4` | docs/OWNER_ADMIN.md, CONTENT_MANAGEMENT.md, PRICING_ADMIN.md |

## Owner commercial operations — COMPLETE: coupons, PROBONO, custom recovery offers

Done 2026-10-05. Descriptions: docs/COUPONS.md, docs/PROBONO.md, docs/RECOVERY_OFFERS.md.

- **Coupons** (Owner → Coupons, ability `owner.coupons.manage`): create, edit rules, activate / deactivate, delete if unused. One coupon engine: the existing `promotions` table and `Promotion::ineligibilityReason()`; checkout, redemption counting and the webhook are unchanged. The owner area creates the Stripe coupon and promotion code through `PromotionGateway` (`StripePromotionGateway`; fake in tests). Percentage: above 0, up to 100, two decimals, parsed from digits (0 is refused: Stripe cannot create it and it would change nothing). Code, percentage and duration are fixed after creation (a Stripe coupon is immutable); validity, limits (total and per customer), restrictions (product, plan, period), note and active are editable. Audit: created, updated, activated, deactivated, deleted, redeemed.
- **100% discount**: an ordinary coupon. Verified against real Stripe test mode: total exactly 0, never negative; `payment_method_collection = if_required` only for 100% **forever** (then the hosted page asks for no card); 100% once / for some months still collects a payment method because the subscription is charged afterwards. Stripe reports `no_payment_required`, which the webhook already treated as paid; provisioning happens once, replays change nothing, a `$0` invoice sends no payment email. Small isolated changes: `StripeCheckoutGateway`, `InvoiceEvents`.
- **PROBONO** (Owner → Customer → Internal plan, ability `owner.plans.assign`): `InternalPlan` enum, deliberately not a `PlanTier` (so it cannot reach the catalogue, pricing page, checkout or Stripe). A normal `subscriptions` row with `internal_plan`, no Stripe subscription, no public tier, no price (those columns became nullable), optional start and end dates (`internal-plans:sync` hourly). **Includes**: updates, health, licence checks. **Excludes**: backups of any kind (scheduled, manual, pre-update, retention, restore), scheduled security scans, customer WordPress admin access. Backups are refused in `BackupPolicy` (`BACKUPS_NOT_INCLUDED`, decided before any config) and again in `JobQueue::refusal` at queue and delivery time.
- **Recovery offers** (Owner → Recovery offers, ability `owner.offers.manage`): `recovery_offers` table; one customer, one website of that customer; stored price and currency (HUF only); states draft, offered, accepted, declined, expired, paid, cancelled, completed. One-time Stripe Checkout (`mode = payment`, inline line item, no Stripe Price), paid only by the signed webhook (`RecoveryOffers::markPaid`: session, amount and currency must match the stored offer), idempotent. Customer portal: Offers list and page (accept, decline, pay), English and Hungarian. First localized customer emails (`RecoveryOfferSent`, `RecoveryOfferPaid`, in the customer's saved language, once each).
- **Migrations** (three, rolled back and forward on SQLite, on a copy of the real development database with data, and on MySQL 8.4): `add_owner_management_to_promotions`, `add_internal_plans_to_subscriptions`, `create_recovery_offers_table`.
- **Tests**: `CouponManagementTest` (18), `ZeroChargeCheckoutTest` (5), `ProbonoPlanTest` (22), `RecoveryOffersTest` (30). Server suite 726 tests on SQLite and on MySQL 8.4 (719 pass, the same 7 local skips as before, no failures). Real Stripe test mode: API level (21 checks) and browser level (`tests/e2e/owner-commercial.spec.ts`, 8 Playwright tests: public PROBONO absence, owner coupons, a 10% purchase, a 100% forever purchase without a card, PROBONO assignment, a recovery offer paid in English and in Hungarian, 375px mobile layouts): all passed. Results in docs/STRIPE_TEST_MODE.md.
- **Found and fixed while building it**: the Eloquent guardable-column cache is per process, so a MySQL test database that predates a migration silently drops the new attributes (recreate the database; CI always starts empty); the owner coupon actions share the Stripe-bound rate limit, which locked the owner out after five typos (own limiter `owner-coupons`, 10/min); Stripe's zero-total hosted page has no Link checkbox, which the E2E helper waited for.
- **Not done / limits**: no invoice for coupon or offer sales (invoice provider milestone); offers are HUF only; the older customer emails are still English; usage limits are counted at confirmation (two simultaneous checkouts can both pass a limit of 1); no refund flow for offers.

## Bilingual frontend and customer portal — COMPLETE (English and Hungarian)

Done 2026-10-05. Full description: docs/LOCALIZATION.md.

- **Runtime language**: `config/localization.php` (`hu`, `en`; `APP_LOCALE` is only the default, read once so `App::setLocale()` cannot leak into the next request). `SetLocale` middleware: owner / operator / staff paths always English; else the cookie `caregrid_locale` (also carries a pre-login choice into the session), else the signed-in customer's saved preference, else the default; everything validated against the supported list. `POST /locale` (CSRF, throttled) accepts only a supported code; an invalid one is refused and changes nothing.
- **Selector**: Magyar / English in the public header (desktop and mobile menu) and the customer sidebar; a plain server-side form, works without JavaScript; with JavaScript, typed form values (never passwords) come back after a switch (login, activation, reset, checkout, profile, add website). `<html lang>` and `Content-Language` follow the language; unknown addresses (404) too. No `hreflang` (one address per page).
- **Currency**: `CurrencySuggestion`, `DisplayCurrency` + `PricingCatalog`. The fixed catalogue contains HUF/EUR/USD/GBP prices for every plan and interval, with annual prices at 10× monthly and no FX conversion. Browser locale only suggests the display currency; language and currency preferences remain independent. Checkout requires HUF for HU billing and EUR/USD/GBP otherwise, resolves amount and Stripe Price ID on the server, and ignores browser amounts, Price IDs, and market values. Existing subscriptions retain their actual Stripe Price, amount, and currency.
- **Preference**: `users.locale` (nullable, one small migration, rolled back and forward on SQLite and MySQL 8.4). Written only on the signed-in customer's own login; no id is ever read from a request; owner and operator logins store nothing.
- **Translated** (Hungarian, exact keys of the English files): `account`, `backups`, `admin_access`, `security`, `site_health`, `connector` (customer login and portal), plus Laravel's `validation`, `auth`, `passwords`, `pagination` and `lang/hu.json` (404, 403, 419, 429 and other default pages). Customer login, activation (including invalid and used links), reset, the portal (dashboard, websites, onboarding, connection, backups, restore, admin access, security, subscription, billing, profile) and its states.
- **Not translated, on purpose**: Owner Admin, Operator Console, staff invitations (English by design); **emails** (activation, welcome, payment, subscription): they use `emails.php`, and are sent by webhooks where no language exists. Translating them needs the language stored at checkout; a small separate milestone. The restore and WordPress-admin confirmation forms do not carry typed text across a switch (a conscious confirmation should not be restored).
- CI run #9 (`8afa9d6`, https://github.com/zsoltacsai/wpcaregrid/actions/runs/37238619476): all 5 jobs green; server SQLite and MySQL 8.4: 651 tests each, 0 skips (real S3 and SFTP); connector 169 tests each (5 and 1 skips as before); gitleaks clean, audits clean, build clean.
- Tests: `CustomerLocalizationTest` (35): languages, selector, refusal of unsupported codes, tampered cookie, foreign return address, form input, staff areas English, HU → HUF, EN currencies (a euro price fixture proves the selector appears only when prices exist and never in Hungarian), forged currency / amount / Price ID / market, subscription amounts unchanged, prices in both languages, login and auth messages, activation and reset, error pages, every portal page in both languages with no English sentence on the Hungarian page, saved preference and tenant isolation, the default does not leak between requests. Playwright (`tests/e2e/localization.spec.ts`, 8) against the local app: public pages, pricing, checkout, login, 404, mobile selector with the keyboard, customer area and a new browser keeping the saved language. Mutation-checked.
- Found and fixed while building it: `App::setLocale()` rewrites `config('app.locale')`, so a Hungarian request would have made the next request in a long-lived worker Hungarian too (the default now has its own key); a form-associated selector in the header would have taken over the Enter key of the page's form (the selector keeps its own form and carries the values with JavaScript instead).

## Hungarian public content — COMPLETE (built-in copy)

Done 2026-10-04. The English site was complete; Owner Admin showed every Hungarian section as *Missing* (23 of 23: 13 homepage, 2 site (navigation, footer), 6 plan wording, 2 SEO) because `lang/hu` did not exist, and public pages in Hungarian fell back to English section by section.

- Mechanism: the editor state comes from `ContentState::of()` (`Section::builtIn($locale)` = `lang/{locale}`), so the warning is real, not a display switch. It is gone because Hungarian built-in copy now exists, the same way the English content is stored (no database rows, nothing to seed or publish per environment; the owner's published text still wins).
- Added: `lang/hu/{home,pricing,checkout,dashboard,status,countries,account}.php`: 375 Hungarian texts, with exactly the keys of the English files (account: only the 7 keys the public order pages use). 7 FAQ items, 5 navigation items, 17 plan feature labels, homepage and pricing SEO titles and descriptions, footer and legal link labels. Beyond the 23 content sections, the homepage demo dashboard, the pricing table and the order pages are Hungarian too, so a Hungarian page shows no English.
- Not changed: `lang/en`, `config/pricing.php`, Stripe, pricing engine, subscription logic, content architecture, design, routes. Prices on Hungarian pages are the configured ones ("8 990 Ft / hó", "189 900 Ft / év"; annual = ten monthly payments, "két hónap ingyenes"; "végleges árak: áfát nem számítunk fel").
- Left in English on purpose: customer portal, owner and operator areas, emails (not public content; Laravel falls back key by key). `account.php` in Hungarian therefore holds only the public order-page keys. Brand and product names and the plan names Basic, Business, Secure stay as they are. The English WooCommerce plan descriptions still say "smaller WordPress sites" (an English copy quirk, translated faithfully, not altered).
- Found in the browser check (mobile 375, tablet 768, desktop 1280): the compact dashboard title was truncated in Hungarian ("Weboldalak áttekintése" → "Weboldalak"); the demo log lines are single-line by design in both languages.
- Tests (`HungarianContentTest`, 9): every section built-in in both languages and not *Missing*; Hungarian files have exactly the English keys; no Hungarian text identical to English (except named brand/identifier texts), none empty, no lost `:placeholder`; Hungarian pages render without fallback (`lang="en"` absent, no English left on `/`, `/pricing`, checkout); prices are the configured ones; English rendering unchanged; Hungarian drafts do not leak and published text wins; Owner Admin lists show no *Missing*; a deliberately missing language (`de`) is still reported. The fallback tests in `ContentManagementTest` now use that `de` fixture instead of Hungarian. Mutation-checked (an English text, a removed key, a lost placeholder each fail).

## Staging — PREPARED (documented and verified locally), NOT DEPLOYED

Target: `staging.wpcaregrid.com`, Ubuntu 24.04 x86_64, 2 vCPU, 4 GB RAM, 80 GB SSD. Nothing is deployed; no server access has been given. The procedure is docs/DEPLOYMENT.md "Staging" (server packages, `.env`, nginx, Stripe endpoint, checklist) plus "Rollback".

Audit (2026-10-04) against the code, not memory:

- **No application change is needed for staging.** A fresh copy of the repository installed with `composer install --no-dev` built, migrated, packaged the connector, built all four caches, rolled back and re-migrated, and ran `system:check`; with the staging values (`APP_ENV=production`, `APP_DEBUG=false`, https `APP_URL`) secure cookies, forced HTTPS, HSTS and connector HTTPS were on, Stripe live mode, remediation, operator full admin and live restore off, and `system:check` exited 1 until the scheduler, Stripe, storage and mail are configured (the intended gate).
- Versions: PHP 8.4 and MySQL 8.4 LTS are what CI tests, but Ubuntu 24.04 ships PHP 8.3, MySQL 8.0 (end of life) and Node.js 18 (Vite 8 needs ≥ 20.19 / 22.12): the server needs `ppa:ondrej/php`, the MySQL APT repository (8.4 LTS) and NodeSource 22.x.
- Extensions: from `composer check-platform-reqs --no-dev --lock` plus the application's own use (intl for `Number::fileSize`, zip for `connector:package`, pdo_mysql, pcntl for worker timeouts); `sodium` and `posix`, listed before, are not required.
- Staging runs `APP_ENV=production` (the production safeguards are tied to that value) and is told apart by `APP_URL` and `APP_NAME`; nginx adds `X-Robots-Tag: noindex` (the marketing pages say `index,follow`).
- Mail: SMTP or Amazon SES work with the installed packages; Laravel's postmark/resend API transports do not (their packages are not installed). The sender domain needs SPF, DKIM and DMARC.
- Backups: S3 settings `BACKUP_S3_*`; no application-level encryption key (TLS in transit, `BACKUP_S3_SSE=AES256` at rest); retention has no default (nothing deleted until `BACKUP_RETENTION_*` is set).
- Docs corrected: cron runs as `www-data`, artisan commands as `www-data` or with default ACLs on `storage/` and `bootstrap/cache/`, a database dump before every migration, a rollback procedure.

External prerequisites (owner actions, not code): the server and SSH access, the DNS record, a read-only GitHub deploy key (private repository), an SMTP provider with a verified sender domain, an S3-compatible bucket with a bucket-limited key, a staging Stripe webhook endpoint (and deleting the old local tunnel endpoint).

## Stripe test mode — VALIDATED (local, through an https tunnel; CI green)

Validated 2026-10-04 against a Stripe test sandbox, from the local installation exposed through a temporary Cloudflare tunnel (Stripe needs an https webhook URL), with Mailpit as the SMTP catcher. Procedure and configuration: docs/STRIPE_TEST_MODE.md. **This is test-mode validation only; the platform is not PRODUCTION_READY.**

- Stripe: products WordPress and WooCommerce, 48 recurring TEST prices (12 HUF retained + 36 EUR/USD/GBP), webhook endpoint with the 9 events, coupon + promotion code `PILOT10` (10 % once). Run `pricing:verify-stripe` for all 48 before enabling checkout.
- Tax: Stripe Tax off, no tax rates, no tax behaviour on the prices; every session `amount_tax` 0 = the listed final price (Hungarian rule).
- Real purchases through `/pricing` and Stripe Checkout (test card): WordPress Business monthly (several runs), WooCommerce Business annual, WordPress Basic monthly with `PILOT10` (Stripe charged 809100 = 8 091 Ft). Each: one intent → one customer (local UUID, Stripe customer linked) → one login → one active subscription with the right plan, interval and HUF amount; activation, payment and "subscription active" emails with https `APP_URL` links; activation sets the password, verifies the email, single-use link; login; dashboard (plan, Active, "Connect your first website"); subscription page; first website entered onboarding.
- Refused / safe: international billing country (before Stripe), unknown and not-applicable promotion codes (local rule; the Stripe code itself is unrestricted), declined card (nothing created, no email), abandoned checkout (intent cancelled, session expired), success and cancel URLs from another browser and a forged session ID (no change), unsigned and forged webhooks (400).
- Webhook: every processed event redelivered twice with a valid signature → 2xx, no new rows or emails. Browser back before the webhook (endpoint paused): "Your payment is being confirmed", no account, no email; delivering the missed events later, out of order, provisioned exactly once.
- Failed payment (`pm_card_chargeCustomerFail`, plan change billed at once): Stripe `past_due` → local `past_due` with the new plan, `invoice.payment_failed` recorded, "Your payment did not go through" email, dashboard shows the payment problem and pauses onboarding.
- Cancellation: at period end → still active, "Does not renew"; immediately → `canceled`, cancellation email, "This subscription has ended".
- Formatting: "18,990 Ft" (en), "8 990 Ft" (hu, narrow no-break space); never smallest units.
- No Stripe secret, webhook secret or card data in pages, logs, the database, queued jobs or emails.

Found and fixed:

- Promotion redemptions were never counted, so `max_redemptions` never applied: now counted once when a paid checkout completes (regression test).
- The test suite read `APP_URL`, Stripe keys and Price IDs from the developer's `.env` (a tunnel URL broke a test; a real key could have reached Stripe): `phpunit.xml` now pins them.
- `pricing:verify-stripe` did not check the product a Price belongs to: `STRIPE_PRODUCT_WORDPRESS` / `STRIPE_PRODUCT_WOOCOMMERCE` added and checked.

Added: Playwright (`tests/e2e/stripe-purchase.spec.ts`, opt-in, not in CI), docs/STRIPE_TEST_MODE.md, a test that a failure while processing a webhook leaves nothing behind (no email for a rolled-back login) and the redelivery succeeds once.

Not done here: a real mail provider (Mailpit is a local catcher), a permanent webhook endpoint (staging needs its own for its `APP_URL`), Stripe live mode, invoicing.

CI for these commits (2026-10-04):

- Run #4 (`eeb1ada`, https://github.com/zsoltacsai/wpcaregrid/actions/runs/37229524459) failed on MySQL only: a new test compared the price draft's JSON keys in insertion order, and MySQL returns JSON object keys in its own order. Every other job passed.
- Fix `836316f`: the assertion compares the key set (what it checks: no browser-supplied field enters the draft). Test-only; reproduced and verified on a local MySQL 8.4 first.
- Run #5 (`836316f`, https://github.com/zsoltacsai/wpcaregrid/actions/runs/37230005110): **all 5 jobs green**. Quality: Pint, composer audit (app and connector harness) and npm audit clean, build OK, gitleaks over 23 commits: no leaks. Server SQLite and MySQL 8.4: migrations, caches, 605 tests each with 0 skips (`--fail-on-skipped`, real S3 via moto and SFTP via OpenSSH), `system:check`, HTTP smoke test (55 checks). Connector in WordPress 7.1.2: 169 tests each; SQLite skips the 5 MySQL-only tests, MySQL the 1 SQLite-only test (unchanged).

Completed afterwards (**Complete Stripe product validation**): the owner area enforces the same Product rule. `StripePriceVerifier::verify()` (the Price check, then the Product configured for the price's product type) is the one check behind `pricing:verify-stripe`, publishing a price and "Check prices in Stripe". The product type comes from the price being edited and the expected Product from `STRIPE_PRODUCT_*`, never from the form; a Price of the other product, or a missing `STRIPE_PRODUCT_*`, blocks publishing. Inactive prices publish without a Stripe check, as before. Checked against Stripe test mode: all 12 prices ok; a WordPress Price checked as WooCommerce (and the reverse) is rejected with its real Product. `phpunit.xml` now forces the Stripe and `APP_URL` variables in both `$_ENV` and `$_SERVER`, so neither `.env` nor an exported shell variable reaches the tests (StripeTestIsolationTest).

## In progress: Production Hardening, CI & Release Readiness — IN_PROGRESS (CI validation complete)

The code, tests, CI workflow and documentation of this milestone are committed and pushed, and **CI validation is complete** (first green run below). The milestone stays **IN_PROGRESS** and the platform is **not PRODUCTION_READY** until the remaining items are done; their current state is tracked in docs/RELEASE_CHECKLIST.md.

Done in the commit:

- CI on Linux (`.github/workflows/ci.yml`): quality (lint, Pint, composer/npm audits, build, gitleaks), server suite on PHP 8.4 × SQLite/MySQL 8.4 with real S3 (moto) and SFTP (OpenSSH) services, connector suite in real WordPress × SQLite/MySQL; missing services fail instead of skipping.
- `php artisan system:check`, security headers / HTTPS / secure cookies / CSP (staged), backup transfer queue safety, rate limits on every signed-in write route, scheduler `onOneServer()`.
- Bugs found and fixed: customer disconnect failed on MySQL (reason column too short; now widened and transactional), security scans and incidents stored non-existent user IDs (failed on MySQL), connector file restore refused every file on Windows hosts (connector 0.4.1), backup transfers could be picked up by a second worker, empty `.env` values switched off secure defaults (`CONNECTOR_REQUIRE_HTTPS=`), customer website page overflowed on phones.
- Docs: DEPLOYMENT.md, RELEASE_CHECKLIST.md, PILOT.md (with the local end-to-end run).

CI validation (2026-10-04):

- Run #1 (`050afe0`, https://github.com/zsoltacsai/wpcaregrid/actions/runs/37200352447) failed on CI configuration only: pipx links `moto_server` into `PIPX_BIN_DIR` (`/opt/pipx_bin` on GitHub runners), not `~/.local/bin`, so both server jobs stopped before the tests; gitleaks reported the fixed pairing credential and admin-access token of the connector test harness. Both WordPress jobs passed.
- Fix `3f01f5d`: moto path resolved from pipx; exactly those two dummy values allowlisted in `.gitleaks.toml`. No application code, test or assertion changed; no check disabled.
- Run #2 (`3f01f5d`, https://github.com/zsoltacsai/wpcaregrid/actions/runs/37215778931): **all 5 jobs green**.
  - Quality: lint, Pint, composer audit (app and connector harness) and npm audit clean, build OK, gitleaks over the full history: no leaks.
  - Server SQLite and MySQL 8.4: migrate / rollback / migrate, production caches, 593 tests each with 0 skips (`--fail-on-skipped`, real S3 via moto and SFTP via OpenSSH), `system:check`, HTTP smoke test (55 checks).
  - Connector in WordPress 7.1.2: 169 tests each; SQLite skips 5 MySQL-only tests, MySQL skips 1 SQLite-only test; symlink and permission tests ran in strict mode.

Still needed before the milestone is complete:

1. ~~Stripe test-mode configuration and an end-to-end test purchase~~ — validated locally (above); repeat PILOT.md step 4 on staging with its own webhook endpoint.
2. Staging server per DEPLOYMENT.md "Staging" (prepared, not deployed): HTTPS domain, MySQL 8.4, workers, cron, a real mail provider, S3 backup storage.
3. Restore rehearsal on a staging copy, then decide on `BACKUP_RESTORE_ENABLED`.
4. First-customer safety gates in PILOT.md on the real installation.
5. GitHub branch protection with the CI checks required.

## Test baseline (2026-10-05)

Linux CI (authoritative): see "CI validation" above.

Windows development machine:

- Server suite on SQLite: 726 tests, all pass except 7 explicit skips (6 S3/SFTP tests without local services, 1 Windows-only permission assertion).
- Server suite on MySQL 8.4 (local, a fresh database): 726 tests, all pass with the same explicit skips.
- WordPress connector suite (169 tests) on SQLite and MySQL 8.4: all pass; skips are MySQL-only/SQLite-only tests and explicit Windows symlink/permission limitations (strict in CI).
- Local end-to-end run with a real WordPress and connector 0.4.1: PILOT.md.
- Stripe test-mode browser E2E (Playwright, real Stripe Checkout): 6 passed, plus the delayed-webhook test (runs only with the endpoint paused): STRIPE_TEST_MODE.md.
- Run with `vendor/bin/phpunit -c phpunit.xml` (`php artisan test` breaks when the path contains `=`). Linux CI is authoritative for filesystem behaviour.

## Next milestone

Finish this one (list above). Next: deploy staging per DEPLOYMENT.md "Staging" once the server, DNS, deploy key, mail provider and bucket exist, then run its checklist and PILOT.md there. After that, per CLAUDE.md §29: real backup storage, transactional email, controlled pilot onboarding.

## Blockers

- Staging cannot be deployed until these exist (owner actions): the server with SSH access, the `staging.wpcaregrid.com` DNS record, a read-only GitHub deploy key, an SMTP provider with SPF/DKIM on the sender domain, an S3-compatible bucket and key. Optionally a vulnerability feed licence. Stripe test mode is set up (sandbox keys only in the local `.env`).

## Pending manual configuration

- Production `.env` per DEPLOYMENT.md (`APP_ENV=production`, `APP_DEBUG=false`, https `APP_URL`, MySQL, mail, storage, Stripe); never commit it.
- `php artisan migrate --force`, `php artisan connector:package`, `php artisan owner:user …`.
- Supervisor for the two workers, cron for `schedule:run`, nginx with TLS.
- Stripe (staging): copy the test keys and the product/price IDs into the staging `.env`, create a webhook endpoint for the staging `APP_URL` (9 events) and set its secret, run `pricing:verify-stripe` (STRIPE_TEST_MODE.md). The temporary local tunnel endpoint is disabled in Stripe; delete it when no longer needed.
- Backup storage and staging disk; nightly backup of WP CareGrid's own database.
- Pilot sites: `WP_CAREGRID_QUARANTINE_DIR` outside the web root.
- GitHub: branch protection with the CI checks required.

## Important decisions

- Conservative defaults stay: `SECURITY_REMEDIATION_ENABLED=false`, `ADMIN_ACCESS_OPERATOR_FULL_ADMIN=false`, `BACKUP_RESTORE_ENABLED=false`; `system:check` shows any that is on.
- Unified Site Health is the only health calculation; unknown is never healthy.
- Customer, operator and owner areas use separate guards; one login never opens another area (AuthorizationMatrixTest covers every route).
- Backup transfers run on their own queue connection (`backups`) whose retry_after exceeds the transfer timeout.
- CSP is staged (off → report-only → enforce) so it cannot break the application unnoticed.
- Windows-only filesystem limitations skip with an explicit reason locally and fail in CI (strict mode); production code is never weakened for them.
- Prices: config/pricing.php is the baseline; owner-published prices override it for future checkouts only.
- Coupons, PROBONO and recovery offers are owner-only commercial tools. PROBONO is not a `PlanTier` and has no price; its backup capability is explicitly off. A recovery offer is a one-time payment from a stored price and is never a subscription or a security finding.
- Stripe: one Product per product type (WordPress, WooCommerce), one Price per plan × interval × market; one check (`StripePriceVerifier::verify()`: amount, currency, interval, active, Product) for the command, owner publishing and the owner's Stripe check. Promotion codes need a local rule row and a Stripe promotion code; local rules decide eligibility, Stripe applies the discount.
- Staging runs `APP_ENV=production` (the production safeguards are tied to that exact value); it is identified by `APP_URL`, `APP_NAME` and Stripe test mode, never by a weaker environment name.
- Tests never use the developer's Stripe keys (`phpunit.xml` pins them empty); the real-Stripe browser E2E is opt-in and outside CI.

## Számlázz.hu Milestone 6 — controlled synthetic TEST E2E (2026-10-08)

**Current status: multi-run authorization fix in local implementation; no provider POST performed.** The initial global one-shot unique slot made the run table unusable after run1 was rejected. The change preserves that immutable historical row, assigns each newly authorized run a fresh unique execution slot and external reference, records history in Owner UI, and keeps at most one unresolved run active behind a DB-locked control row. Each run still has its own fresh Owner account/seller attestations and separate single-submission confirmation; rejected/issued runs remain visible and permit a later independently authorized run. An ambiguous/submission-started run blocks new preparation pending read-only reconciliation. The additive control migration has not been applied; no staging deployment or new provider request has occurred.

Before calling the provider, complete CI, review the staged-only configuration and protected backup, deploy the exact green SHA, apply the additive migration, and have the Owner verify the account is still in TEST mode and that the stored key is associated with that TEST account immediately before confirming. Számlázz.hu documents test-account setup but no independent non-mutating API mode check; this status must not be presented as provider-verified. After the single test, retain the audit row and restore `SZAMLAZZ_SYNTHETIC_TEST_ENABLED=false`, `SZAMLAZZ_PROVIDER_ENABLED=false`, `SZAMLAZZ_DRY_RUN=true`, and `SZAMLAZZ_ISSUANCE_ENABLED=false`. Normal tax approval remains unresolved and production issuance stays blocked.

## M147-B status — 2026-10-18

M147-A is merged at `a84d03146ac3ba0ba8c47301f61be41052903905`; merged-primary CI run `39105703168` passed 7/7. M147-B PR #121 merged at `0699374432afeb26e036a87477c9a0cad5c5518b`; final-head CI `39109648655` and merged-primary CI `39110282933` both passed 7/7. The tracked secret-path checker was re-audited and a disposable Git subprocess regression was added. Five filesystem-safe hostile path cases passed locally on Windows; the full ten-name newline/control corpus passed on test/source head `a3080a7af802f0dd96f1f6b548233b555f989399` in run `39107517613`. The Owner-approved M146-F08 disposition is closed only for this checker output path; live GitHub command parsing remains untested. No staging/production, live scan/feed, secret, customer or M12 gate access occurred. AS-16 remains open. M147-C and later stages are not started. The six M147 stages and readiness conditions are in the [closure report](../reports/m14-security/m14-7-b-closure-report.md).

## M147-C candidate status — 2026-10-18 (historical checkpoint before closure)

M147-C had separate Owner Level 2 authorization for local synthetic security-engine validation. Work was on `codex/m147-c-security-engine-validation`, based on authoritative primary `d863da22d3439f2fa52a9988297e7b19a4c31f36`. Focused Laravel security suites passed 98 tests / 1,124 assertions; the disposable WordPress 7.1.3 + SQLite Connector security integration suite passed 22 tests / 159 assertions. Candidate `1dc8c93a96640a251d0744927ff963e01a6544f9` passed exact-head CI run `39116313678` 7/7, including the Server MySQL process/concurrency gate. At this M147-C candidate checkpoint, a subsequent evidence-status documentation update was awaiting its own exact-head run and Owner review; PRs #123/#124 later closed that stage, as recorded below. The candidate added bounded and redirect-disabled feed sync, strict feed parsing and atomic index replacement; preserved partial status for unknown component versions; and prevented incomplete scanner coverage from producing Healthy posture. Details, test limits and findings are in [M147-C execution evidence](../reports/m14-security/m14-7-c-execution-evidence.md). No live feed, external scan service, browser test, staging, production, customer site, real credential, remote backup, M12 gate read or Level 3 activity occurred. AS-16 remains open; the six live M12 values remain unverified. At this M147-C checkpoint, M147-D and later stages had not started.

## M147-C formal closure — 2026-10-18

PR #123 merged through the active primary ruleset at `5ec7ac4d2449d4eb95d98b108210607c40c847ce`. Exact PR-head CI run 39117328446 and merged-primary CI run 39118627595 passed 7/7; Server MySQL process/concurrency passed in both. The earlier M147-C status paragraph above records the candidate-time state and is historical; this section is the current status. See the [formal closure report](../reports/m14-security/m14-7-c-closure-report.md) for the full coverage matrix and residuals.

M147-C is closed for bounded local synthetic validation. At this M147-C closure checkpoint, M147-A/B/C were closed and M147-D/E/F had not started. M14.7 is approximately 50% complete by stage count, not by security assurance. M14.8 is not ready. No staging, production, customer, live-feed, real-secret, backup, restore, remediation, browser, or destructive operation occurred. The six live M12 gate values remain UNKNOWN and unchanged. AS-16 remains open.

## M147-D authorization checkpoint — 2026-10-18 (historical)

M147-D Level 2 local synthetic attack-path validation is in progress on a dedicated branch from verified primary `b392c5c3f4a934886b574e59ceb67d1dfe04c894`. The planning-first inventory is recorded in `reports/m14-security/m14-7-d-execution-evidence.md`. No M147-D outcome or finding closure is claimed yet. M147-A/B/C remain closed; M147-E/F and M14.8 have not started. No staging, production, customer-site, live feed/service, real backup/restore/remediation, or deployment action is authorized or reported. The six live M12 gate values remain UNKNOWN.

## M147-D local validation candidate checkpoint — 2026-10-18 (historical)

M147-D used a source-grounded inventory followed by existing synthetic Laravel feature suites (no duplicated test harness). The local focused runs completed 471 tests, 5,635 assertions, 12 skips and zero failures after the frontend manifest was built; nine local backup cases and three Stripe-focused cases were skipped, so those cases are not claimed. No new Critical/High defect was reproduced and no runtime code was changed. Cross-tenant website/backup, role checks, Connector site binding/job result idempotency, synthetic signed Stripe cases, CSRF/route policy, selected XSS escaping, selected incident/remediation flows, fake feed transport and Owner AI configuration tests passed within their explicit assertions. Browser E2E, full SSRF/DNS rebinding, exhaustive XSS surfaces, every incident/backup side-effect combination and live operational state remain untested or partial. M147-F04 remains open; AS-16 and other existing findings retain their prior dispositions. Exact-head CI and Owner review were pending at this candidate checkpoint. See [execution evidence](../reports/m14-security/m14-7-d-execution-evidence.md). No staging, production, customer-site, external service, real credential, real backup/restore/remediation, M12 gate or deployment action occurred.

## M147-D formal closure — 2026-10-18

PR #125 was merged through the active authoritative-primary ruleset at `bc0a4e536abfd573b5b34d5e2152dcf15ad80c80`. Exact PR-head CI run [39122868939](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39122868939) passed 7/7 on `28f92ee4238efad64345eba944531d652e194963`. Exact merged-primary CI run [39124920641](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39124920641) passed 7/7 on the merge SHA. The required Server MySQL process/concurrency step passed in both runs. The formal status is **M147-D CLOSED for bounded local synthetic validation only**; it does not mean the broader attack-path campaign or operational scanner validation is complete. See [M147-D closure report](../reports/m14-security/m14-7-d-closure-report.md) and [M147-D execution evidence](../reports/m14-security/m14-7-d-execution-evidence.md).

M147-A/B/C/D are closed within their documented scopes. M147-E and M147-F have not started. M14.7 is estimated at approximately 65% implementation progress, not a security-assurance score. M14.8 is not ready. AS-16 and the open findings listed in the closure report remain open. The six live M12 gate values remain UNKNOWN and were not read or changed during M147-D closure. No staging, production, customer-site, live-service, real-secret, payment, backup/restore, remediation, destructive, or deployment operation occurred.
Local-only follow-up: the Windows OpenSSH build lacks the KEX named in the failed RO-00 attempt; a Git-bundled OpenSSH candidate advertises it but requires package-provenance verification. No retry or network contact occurred. See [local SSH diagnostics](../reports/m14-security/m14-7-e2a-local-ssh-diagnostics.md).


## M147-E.2a RSA reconciliation — 2026-10-18 19:16 UTC

A helyi publikus kulcs friss ellenőrzése `SHA256:Cy8+tFoYq7gsUPjpPBCqnNOvdzksvB6VsLE4AwdunkU` értéket adott; ez pontosan egyezik az Owner legutóbbi, teljes értékű Rackforest-console megerősítésével. A lokális adatot a helyi `id_rsa.pub` nyilvános fájlból, a provenance-ellenőrzött Git for Windows `ssh-keygen.exe -lf … -E sha256` kapcsolóival számoltuk. Az Owner külön forrásként közölte, hogy a szerveren a root és deploy `authorized_keys` ugyanazt az ujjlenyomatot adta. **PUBLIC KEY FINGERPRINT MATCH: PASS**; ez nem Codex által végzett szerverellenőrzés.

A korábbi malformed `SHA256+tFo...` érték és az akkori UNKNOWN/mismatch eredmény történeti bejegyzés marad, nem írjuk át. Privátkulcs-elérhetőség, SSH-hitelesítés, `deploy` account-jogosultság, RO-01–RO-04 futás és minden M12 gate továbbra is UNKNOWN / NOT EXECUTED. M147-E.2b NO-GO / NOT AUTHORIZED. Nincs staging kapcsolat vagy remote parancs ebben az utólagos lokális ellenőrzésben.

## M14.7 full-closure assessment reconciliation — 2026-10-18

**Current disposition: PARTIAL / OWNER ACTION REQUIRED.** Earlier snapshots remain historical. Authoritative primary is 9e11c2035cd343b8cc1615fee4dbcf4a34c16cd9. PR #129 remains open and unmerged at reviewed head 3a525fdfe548b0b24915a0bb6424bba8a6d9264e; exact-head run [39158228230](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39158228230) passed 7/7. The Server MySQL Required MySQL process-concurrency gate step passed.

The local public id_rsa.pub fingerprint was freshly recalculated as SHA256:Cy8+tFoYq7gsUPjpPBCqnNOvdzksvB6VsLE4AwdunkU, exactly matching the complete value in the Owner's latest closure record. The Owner reports the same fingerprint from the Rackforest console for both root and deploy authorized_keys. This is public-key identity evidence only. A local private-key file exists by metadata, but its contents were not read; usability, SSH authentication and account authorization remain UNKNOWN.

The Owner independently confirmed ED25519 host fingerprint SHA256:7eMFqVIvoAipy7heD3YliZer0orFjSv4N/Ep5Ku7irQ from the Rackforest console and stated that it matches the previously observed keyscan result. The original RO-00 attempt failed against its then-supplied, mistranscribed expected value; later Owner confirmation reconciles the identity but does not rewrite that historical run as passing its original gate. No new network request occurred.

RO-01–RO-04 were not run; their authorization record remains draft because the SSH account, credential-use mechanism and a new execution window are not approved. RO-05–RO-09 were not run. The six live M12 values remain UNKNOWN. No live scanner/feed validation or operational side-effect check occurred. M147-A/B/C/D remain closed within their documented scopes; M147-E.1 remains planning-only closed; M147-E.2a is PARTIAL/BLOCKED; M147-E.2b is NOT AUTHORIZED; M147-F has not started; M14.8 is NOT READY. M14.7 estimated implementation progress remains approximately 65%, not a security-assurance score.


## M14.7 current evidence update — 2026-10-18

PR #129 remains open and unmerged. Its code head `049a08bdd2377d82e7f29bce7a319c0c3768dc4c` passed exact-head run [39160827416](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39160827416), 7/7. The explicit Server MySQL process/concurrency gate passed. Connector MariaDB completed 211 tests with 1,834 assertions, 3 skipped and no failures. The test-harness-only CI-REL-01 diagnostic patch reports worker exit/running state when synchronization output is missing; it neither changes runtime application code nor relaxes timeout/assertions. Earlier timeout and intermediate correction failures remain in the audit trail. Root cause remains unknown; CI-REL-01 stays OPEN.

M147-A/B/C/D remain closed within their documented scopes; M147-E.1 remains planning-only closed. M147-E.2a is PARTIAL/BLOCKED: RO-00 identity was later reconciled from Owner evidence, but RO-01–RO-04 were not run; RO-05–RO-09 were not authorized. All six live M12 gate values remain UNKNOWN. No operational scanner validation has occurred. M147-E.2b is NOT AUTHORIZED; M147-F is NOT STARTED; M14.8 is NOT READY. Overall implementation estimate remains about 65%, not a security-assurance measure. Full M14.7 closure is not claimed.

## M14.7 integrated local validation candidate — 2026-10-19

PRs #129 and #130 remain open and unmerged. Their current exact-head CI runs 39170388169 and 39237437478 passed 7/7 each, including the Server MySQL process/concurrency gate; these are not runs for the combined candidate. Local candidate `codex/m147-pr-integration-review` combines both PR heads from primary `9e11c2035cd343b8cc1615fee4dbcf4a34c16cd9`, resolves their overlapping evidence/test changes, and includes bounded audit-runner and browser-initialization corrections. The full local browser suite passed 14/14 on candidate ancestor `57ccb42a55c5cbe9220a40530685fa91a2a40173`; the combined Laravel run passed 1,413 tests / 20,548 assertions with 25 environment-dependent skips; audit-runner tests passed 8/55 assertions; npm tests passed 20/20. Stripe-dependent browser flows and unavailable local database/service cases were not executed. Exact CI on the final pushed candidate is required before review.

This is a local validation candidate, not milestone closure. PR #131 exact-head run 39243862900 passed 7/7 on `66060cbdd1acf0379fb63af416001a898832db72`, including the Server MySQL process/concurrency gate; the Quality job's Gitleaks scan also passed. This project-status documentation update requires a new exact-head CI run. No staging connection, RO command, M12 gate read, live feed, scanner, customer/production access, backup/restore, deployment, or M14.8 work occurred. All six live M12 gates remain UNKNOWN. AS-16/M147-F01, M147-F02/F03/F04/F05/F06/F08 and CI-REL-01 remain open at their recorded boundaries. See [the integration candidate review](../reports/m14-security/m14-7-integration-candidate-review.md) for test methods, overlap decisions, skips and residual risks. M14.7 remains PARTIAL; M14.8 is NOT READY.

## M14.7 staging evidence and feed publication review — 2026-10-19

PR #131 is merged on primary `5e1e8f68951b2925e57dd406a9b3fcd1a7923799`; merged-primary run [39255687374](https://github.com/zsoltacsai/wpcaregrid/actions/runs/39255687374) passed 7/7, including the Server MySQL process-concurrency gate. Owner-provided staging observations are appended in the E.2a evidence reconciliation; all six M12 gates were reported FALSE for that one staging configuration/readback only. The original output, exact timestamp and audit identifier are not archived; this does not close M147-F02. The observed staging checkout `be427a17320ca7aba9ec292d2c288813df5f7c07` is 104 commits behind primary, so it cannot validate primary scanner changes. Codex made no staging connection or operational change.

PR #132 adds a focused fix for feed publication integrity. The prior two-rename sequence could leave a new raw cache beside the last-good index if the second rename failed; repository search shows scanner code reads only the index. The corrected candidate keeps the raw download temporary, removes a legacy regular-file cache before publishing, and performs one checked same-filesystem atomic rename for the authoritative index. Injected pre-rename failure preserves the last-good index; a follow-up successful sync recovers. A local two-process publisher test observed only complete JSON documents. WSL PHP 8.4.26/PHPUnit 12.5.36: focused feed/posture 17 tests / 858 assertions; full Security feature suite 105 / 2,503; Pint passed. This is local synthetic evidence, not live-feed or staging validation.

At this status update PR #132 is OPEN and unmerged. Its prior head's 7/7 run does not validate these new changes; current exact-head CI must be verified after push. M147-F07 remains OPEN for command-level ordering/freshness and live-feed/operational gaps. CI-REL-01 remains OPEN because one green CI run does not establish the root cause or reliability acceptance criterion. M147-F02 remains OPEN despite the Owner-reported single-session gate readback. M147-E.2b is NO-GO / NOT AUTHORIZED; no staging scanner, feed download, queue, incident, notification, backup, restore, configuration change or deployment occurred. M14.7 remains incomplete; M14.8 is NOT READY.


## GO-20.1 npm advisory exception — 2026-11-17

PR (draft, not merged): replaces the bare `npm audit --audit-level=high` Quality step (GitHub and GitLab fallback) with `scripts/npm_audit_gate.py`. Scope: only GHSA-fc5q-39xc-vjpf (picomatch ReDoS, source 1247710, `<=4.0.7`, no patched version; six high entries all propagating from it, all dev-only build tooling). Owner GO-20.1, **expires 2026-12-01**. The gate fails closed on malformed output, any other or critical advisory, a production path, expiry, or a published stable picomatch newer than 4.0.7. Policy: `config/security/npm-audit-exceptions.json`; details and removal procedure: `docs/SECURITY_EXCEPTIONS.md`. Test: `scripts/tests/npm-audit-gate-test.py` (65 tests, no network). AppSec review hardening (F1-F8): audit always runs with `--include=dev/optional/peer` and fails if 0 dev deps were scanned; policy `known_stable_versions` and real-fix detection auto-invalidate; effective severity cross-check; hard `MAX_EXPIRY`; offline flags refused in CI; GitLab fallback mirrors the GitHub step (report, sha256, gate status); log output neutralised. The raw audit report is printed in the CI log, not uploaded as an artifact, because `ci-supply-chain-policy-test.py` forbids `upload-artifact` in `ci.yml`. Second AppSec review (R1-R7) fixes: GitLab quality job no longer uses a bare `exit` (single shared shell would skip Gitleaks; single-shell simulation test added); lockfile scope check fails with "audit scope incomplete" when no advisory is reported although a vulnerable picomatch is locked (real npm 11 reports dev=95 even with dev omitted); `allow_abbrev=False` and CI refusal decided on parsed values incl. `--root`; `known_stable_versions` pinned in tests; severity follows string `via` chains; GitHub log wraps the raw report in `::stop-commands::` markers; real `fixAvailable` values documented (laravel-vite-plugin 0.2.4, vite 6.2.7). `fixAvailable` is now consulted only for the advisory-owning entry (npm 10 reports fdir `true`); verified with real npm 10.9.10 and 11.20.0. Test: 65 tests. Pending: Owner review/merge; renewal or removal before 2026-12-01. **CLOSED 2026-11-18:** GHSA-fc5q-39xc-vjpf was withdrawn upstream (GitHub advisory database, 2026-11-18: "withdrawn because it is a security issue"; CVE-2026-112366). `npm audit` then reported zero vulnerabilities for the unchanged lockfile, and the gate's scope canary failed closed ("audit scope incomplete") because it expected the lockfile's vulnerable picomatch to stay visible. Per the exception's documented removal procedure, the gate machinery (`config/security/npm-audit-exceptions.json`, `scripts/npm_audit_gate.py`, `scripts/tests/npm-audit-gate-test.py`) was removed and the plain `npm audit --audit-level=high` step was restored in `.github/workflows/ci.yml` and `.gitlab-ci.yml` (GO-20.35 round 5). No threshold was lowered; no dependency change was needed. Register: docs/SECURITY_EXCEPTIONS.md.

### 2026-12-03 — canary CI source inventory correction

Quality CI on `7131e4f6` rejected the newly added `acceptance/production-canary.py` because the helper regression source-change inventory omitted it. Added that exact 1.0.31 path; predecessor package protections remain unchanged. Helper full suite: 13/13 pass. No runtime source, host state or acceptance flag changed; live production collection remains pending.

### 2026-12-03 — helper 2.1.23 review correction

Corrected controller admission module/PINS receipt hashes to 1.0.1 and added all six admission-field cross-checks. Propagated controller/installer hashes through manifest and install documentation. Removed unsupported cutover --receipt flag; corrected installer record-path description. Full helper suite 11/11 and installer suite 7/7 pass. No host changes; admission CLI default path and cutover README minor observations remain for explicit-path operations.

### 2026-12-03 — helper 2.1.24 measured Phase 2B runtime defect successor

Helper **2.1.24** is committed on `t3/composite-1-0-31-disposable-vm-ci`
alongside the byte-identical 2.1.23 predecessor. It fixes exactly the three
defects measured by the root manual isolated rehearsal
(`/root/wpcg-dbprep-20261203/findings.json`):

1. `deployment_transaction_v2_1_23.py:242` — the accepted-key test built a
   `set` of `set`s and raised `TypeError` before any host read. 2.1.24 compares
   `frozenset(policy)` with the two explicit key sets; valid policies load and
   differing key sets are refused with `phase_b_policy_contract_invalid`.
2. `backend_phase2b_cleanup_accounts` dropped the transaction definer before
   the trigger-bound disposable schema, so MySQL 8.4.13 always returned 4006.
   2.1.24 drops both disposable schemas first, then releases the account;
   `SUPER` and all grants are revoked and the account locked immediately after
   the pair. A failed schema drop keeps the account and the unverified journal,
   and the next run retries before continuing.
3. A trigger-bearing normal Phase B restore used the ordinary isolated
   credential and hit 1419. 2.1.24 uses the already reviewed isolated rehearsal
   administrator over the exact socket with a locked definer stand-in, exactly
   as the bootstrap path does. The isolated credential never gets `SUPER`,
   `log_bin_trust_function_creators` stays `OFF`, and the production target
   account is never the import identity.

Admission 1.0.1, its record, the 1.0.0/1.0.1 packages, the host evidence and
the ed4159dd release dossier are unchanged. Source tests:
`production-helper-2-1-24-full-test.py`, `-installer-test.py`,
`-cleanup-test.py`, root-only `-policy-loader-test.py`, and real MySQL CI
`production-helper-2-1-24-mysql-restore-test.py` (8.4 service, log_bin ON,
trust OFF). The 2.1.23 DBA-handoff resume behavior is unchanged and still needs
its own confined rehearsal before a real handoff.

Remaining before launch: install 2.1.24 disabled on the measured host, run the
confined isolated helper rehearsal with the real 2.1.24 receipt, then proceed
through the launch order. No host mutation was performed for this commit.

### 2026-12-03 — helper 2.1.24 backend DBA-handoff resume proof and archive re-designation

The 2.1.23/2.1.24 documentation previously recorded the post-handoff resume as
an unproven limitation ("re-rehearses from a post-handoff backup whose ledger
already contains the pair"). A new synthetic backend state test,
`scripts/tests/production-helper-2-1-24-dba-handoff-resume-test.py`, proves the
actual behavior with the real durable transaction journal and the real
`_consume_phase2b_dba_handoff` root-receipt consumer:

- the first run journals `DBA_HANDOFF_REQUIRED` after the exact pair and applies
  only the pre-pair release migrations to the target;
- a resume without the root receipt holds and mutates nothing;
- the DBA window applies only the pair to the target, then the resume reuses the
  **pinned pre-handoff backup** (the backup count stays 1), re-rehearses from the
  pair-free baseline, consumes the root-owned receipt, and applies the remaining
  migrations exactly once;
- the trigger pair is never executed on the target by the application loop;
- repeating the resume is idempotent (no cursor movement, no new backup, no
  duplicate pair);
- a tampered inventory, a foreign transaction ID or a non-`0400` receipt holds
  without applying the remaining migrations.

This is a synthetic in-process database model; it is not the confined host
rehearsal and does not replace it. The separately developed real-MySQL CI harness
(`production-helper-2-1-24-mysql-restore-test.py`) is not claimed green here.

The same `ed4159dd` application tree was re-packaged as `BOOTSTRAP_EMPTY_V1` with
the exact helper 2.1.24 pins. Only the embedded manifest `helper_version` and
`helper_sha256` changed; `files.sha256` and the sorted 76-migration inventory are
byte-identical. New artifact SHA-256
`ea40de0429ad5af50b5ef22b03ded6a12fc447507dc9612fa28164608184bd91` supersedes
the 2.1.23-pinned `e00251c4…`. Re-running the packaging reproduced the same
digest, and the archive was re-read through
`deployment_backend_v2_1_24._extract_archive` with helper 2.1.24 and all 76
migration blobs verified. This is a preparation artifact only: not an Owner
exact-SHA approval, not a V3 PASS and not a deployment authorization. No host
mutation, route open, worker start, scheduler change or database operation
occurred.

### 2026-12-03 — helper 2.1.25 first-install evidence and bootstrap-fence successor

Helper **2.1.25** is committed on `t3/composite-1-0-31-disposable-vm-ci`
alongside the byte-identical 2.1.24 predecessor. It fixes the two measured
first-install blockers from the production launch run:

1. GitHub CI evidence association. Some valid PR-head and push runs return an
   empty `pull_requests[]` list. 2.1.25 derives the merged PR from the exact
   application SHA and validates the PR merge commit, base/head SHA, base/head
   repository, event, run branch and check suite. A caller-supplied PR number
   is never accepted; wrong SHA, repository, base, branch, merge state or
   status fails closed.
2. Bootstrap state-directory coexistence. The measured host state contains
   `deploy.lock` plus `maintenance`, `workers-disabled` and `scheduler-paused`.
   2.1.25 admits exactly those names, validates the exact worker/scheduler
   schema bytes and metadata, accepts the reviewed closed-maintenance payload
   or the measured inert canary, and refuses foreign/transaction entries,
   symlinks, hardlinks, wrong owners/modes and byte mismatches. Fences are
   never created, rewritten or deleted.

The installer now preserves an existing root-owned Phase B credential in place
when any policy is disabled and names the same path, with metadata-only
validation (or a disabled-policy digest if pinned). It never reads, copies,
relocates or prints the secret and reports only `ABSENT` /
`DISABLED_PRESERVED` / `EXACT_PRESERVED`.

The V3 review ledger requirement is unchanged. It is **not** fabricated or
bypassed: PR #501 / head `c650d140…` still has no valid QA/AppSec ledger
records or report artifacts. The helper must HOLD on that gate until they
exist.

The `ed4159dd` application tree was repackaged deterministically with the exact
2.1.25 pins at `/tmp/opencode/wpcg-release-ed4159dd-2125/…tar`
(`31ce6890…`, 76 migrations, same `files_sha256`). The prior 2.1.24-pinned
archive is retained at its distinct path (`ea40de04…`). See
[`PRODUCTION_HELPER_INSTALL_2_1_25.md`](PRODUCTION_HELPER_INSTALL_2_1_25.md).

Tests: `production-helper-2-1-25-full-test.py`, `-installer-test.py`,
`-cleanup-test.py`, `-bootstrap-test.py`, `-ci-evidence-test.py`, plus the
copied real-MySQL 8.4 runtime suite. No host mutation, route open, worker start,
scheduler change or database operation occurred.

### 2026-12-03 — helper 2.1.26 V3.2 release-review policy successor

Helper **2.1.26** is committed on `t3/composite-1-0-31-disposable-vm-ci`
alongside the byte-identical 2.1.25 predecessor. It changes only the
release-review policy pin: the nine-file transfer chain now carries
`release_review_policy_v3_2.py` (`59ec5f10…`), the entrypoint hash-verifies and
loads that exact installed file, the backend imports only those bytes, the
installer pins it in `SOURCE_HASHES`, and the manifest/controller/docs carry
the same pin. V3.1 in helper 2.1.25 is unchanged.

V3.2 adds `role=infrastructure` to the record and correction grammar only. It
does not weaken the required `integration_qa` + `appsec` roles, exact PR/head
binding, distinct agent identities, PASS-only decisions, evidence digests,
allowlists, quarantine, or the exact-head report-artifact check. No ledger
comment is filtered, skipped, rewritten or deleted.

The real 1,573-comment #174 ledger snapshot was validated offline:
V3.1 returns `review_record_invalid` on the historical Owner
`role=infrastructure` comment `6978459031` (PR #426); V3.2 returns `PASS` for
PR #501 / head `c650d140017bbd496d77c2901f91a40207f5dbcb`
(`integration_qa` `7380715456`, `appsec` `7380714354`) and the backend binds
both exact-head report artifacts. Merged PR #501 has head `c650d140…` and merge
`ed4159dde1106ba725d90eb6a4887c77ccbf7a2b`; the recorded CI association is
`PASS`. This is source preparation, not an independent review of helper 2.1.26
at its own head.

The `ed4159dd` application tree was repackaged deterministically with the exact
2.1.26 pins at `/tmp/opencode/wpcg-release-ed4159dd-2126/…tar`
(`b2d7e524…`, 3,078 files, 76 migrations, same `files_sha256`
`f2c55ec7…`). Only the embedded manifest `helper_version`/`helper_sha256`
changed relative to the 2.1.25-pinned archive (`31ce6890…`, retained at its
distinct path). The new archive was re-read through
`deployment_backend_v2_1_26._extract_archive` with all 3,078 files and 76
migration blobs verified. See
[`PRODUCTION_HELPER_INSTALL_2_1_26.md`](PRODUCTION_HELPER_INSTALL_2_1_26.md)
and [`PRODUCTION_RELEASE_ARTIFACT_ed4159dd_2126.json`](PRODUCTION_RELEASE_ARTIFACT_ed4159dd_2126.json).

Tests: `production-helper-2-1-26-full-test.py`, `-installer-test.py`,
`-cleanup-test.py`, `-bootstrap-test.py`, `-ci-evidence-test.py`,
`-dba-handoff-resume-test.py`, `-actual-ledger-test.py`, the extended
`release-review-policy-v3-2-test.py`, plus the copied real-MySQL 8.4 runtime
suite. No host mutation, route open, worker start, scheduler change or database
operation occurred.
