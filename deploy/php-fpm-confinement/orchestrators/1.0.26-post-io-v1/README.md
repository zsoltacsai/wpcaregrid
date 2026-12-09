# Gate 2 post orchestrator for package 1.0.26 (I/O v1, lower-assurance audit coverage, permission normalization)

This is a side-by-side, commit-pinned runner for the immutable 1.0.26 acceptance
package. It preserves the 1.0.18 AppArmor policy and runtime files, the 1.0.19
probe-gap/matcher behaviour, the 1.0.20 capture-provenance sidecar, the 1.0.21
dual-transport coverage, permission normalization and explicit `audit-coverage`
aggregate cause, the 1.0.22 owner-relaxed audit outcome, and the 1.0.23 owner-approved
Nginx waiver. It does not reuse or modify any 1.0.18–1.0.23 artifact.

Package 1.0.26 is the five-profile successor of 1.0.25. It carries the 1.0.25 Phase 2B
transient profile and adds a versioned `acceptance/` Gate 2 harness (matrix,
collector, fixture, probe, verifier, rollback and fence tools) with five exact
profiles. It keeps every 1.0.24 check and verifier contract:

## Lower-assurance audit coverage (1.0.26)

Three shapes keep a result a **HOLD** and explicitly lower assurance. None of them is a
relaxation, a waiver or a PASS:

1. **Declared lexical symlink binding.** AppArmor records the path the confined probe
   actually opened. For a check whose path traverses a `matrix.json`-declared symlink, that
   name may be the check's own lexical path while its pinned target is the resolved path.
   The 1.0.26 verifier accepts the record only when the name is exactly the check's declared
   lexical path, the path traverses a declared symlink source, the declared resolution
   equals the check's exact pinned `audit_path`, and the ordinary profile/PID/operation/
   boot/own-window/single-use matcher still binds it.
2. **Missing child `process_vm_readv` calibration record.** Only when the check id is
   exactly `calibration:child-process_vm_readv`, the unconfined baseline read a mapped byte
   (`errno=0`), the confined call was denied, the record is in `missing_bindings`, and every
   other failure is an audit-gap line. Yama/ptrace attribution is then explicitly
   **UNPROVEN**; no hard `FAIL calibration` line is emitted for that exact case.
3. **Declared prior-package evidence.** The 1.0.26 matrix declares exactly one predecessor
   (`1.0.24`) in `prior_evidence`. Evidence whose capture provenance names that
   predecessor is re-evaluated **only** as lower-assurance audit coverage and can never be a
   strict PASS or `EVIDENCE-CONSISTENT` under 1.0.26.

The pinned verifier prints exactly one
`LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE reasons=… missing=… lexical=… ptrace=…
evidence_version=… captured=…`, one matching `AGGREGATE_CAUSE=…`, and the evidence-bound
`AUDIT_COVERAGE_ACK_REQUIRED=--audit-coverage-ack=<matrix>:<boot>:<phase>:<profile>:<evidence>:<sorted-ids>:<ptrace-state>:<evidence-version>`,
then exits **1**. A matching acknowledgment is printed and still exits 1. The relaxed-audit
and Nginx-waiver paths are suppressed for this shape.

### What this runner does with it

* It records the profile as `status: HOLD`, `failure_code` equal to the verifier's **exact**
  aggregate cause (`audit-coverage`, `lexical-symlink-binding` or `prior-package-version`),
  `verifier_rc: 1`, and a nested `lower_assurance` object
  (`status`, `aggregate_cause`, `reasons`, `missing`, `lexical`, `captured`, `ptrace`,
  `evidence_version`, `ack_required`, `ack_sha256`).
* It writes `<evidence>/<profile>-lower-assurance.json` (root-only `0600`) with the same
  record, and refuses to report the result if that write fails.
* It **never** supplies `--audit-coverage-ack`, never reclassifies the verdict, never retries
  the probe, and never interprets the result through the Nginx waiver path.
* It continues to the next independent profile (the profile completed cleanly and every hard
  check passed) so a fresh 1.0.26 evaluation still collects all five profiles, then keeps the
  run `gate_result: HOLD`, `overall_pass: false`, with cleanup ineligible.
* The report adds `audit_coverage` (`status` `none` | `hold`, `aggregate_causes`, `reasons`,
  `profiles`). A lower-assurance HOLD is therefore distinguishable from a generic hard HOLD,
  and `gate_result` never says `PASS` or `PASS_WITH_OWNER_NGINX_WAIVER`. A hard HOLD may
  still carry the verifier's aggregate cause token as its `failure_code`, but
  `audit_coverage.status` stays `none` in that case: only a real lower-assurance record sets
  `hold`.

The owner acknowledgment is an offline owner decision against the preserved evidence; it is
not performed by this runner and does not change the report. Activation is a separate,
explicitly authorized mechanism with its own versioned report schema: this runner performs
no activation, and neither the activation fallback nor its receipt is a Gate 2 PASS.

## Preserved 1.0.23 owner Nginx waiver

The waiver is deliberately narrow and machine-readable, and it is unchanged from 1.0.23
except that it is **never** available for a lower-assurance result:

1. **Verifier side (evidence).** `OWNER_NGINX_WAIVER_CANDIDATE unproven=<n> missing=<m>
   captured=<c>` only when the profile is exactly `wpcaregrid-nginx`, at least one check is
   UNPROVEN, every failure is the audit-gap line, every UNPROVEN id is one of that profile's
   own declared optional checks, and no lower-assurance reason applies. It then prints
   `OWNER_NGINX_WAIVER_REQUIRED=--owner-nginx-waiver=<matrix-sha>:<boot>:<phase>:<profile>:<evidence-sha>:<sorted-waived-ids>`.
2. **Runner side (host).** Before applying that acknowledgment the runner requires all four
   explicit pins to match exactly:

   | pin | expected value |
   |---|---|
   | hostname (`hostname -f`) | `stg1.wpcaregrid.com` |
   | SHA-256 of `/etc/machine-id` | `23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310` |
   | SHA-256 of `/etc/apparmor.d/wpcaregrid-nginx` | `ca652813bb30b9a43b29e326fb868c9aad547dec40aa38309a0a0905d1731777` |
   | loaded profile state | `wpcaregrid-nginx (enforce)` |

   A missing, unreadable or different observation is a mismatch: the profile keeps its
   ordinary status, cleanup stays blocked and the gate stays HOLD.
3. **Confirmation.** With the pins satisfied, the runner re-invokes the same pinned verifier
   on the same preserved evidence with that exact acknowledgment. It counts the result as
   `OWNER_NGINX_WAIVER` only when the verifier returns **rc=6** and prints
   `OWNER_NGINX_WAIVER_ACKNOWLEDGMENT=` plus the `OWNER_WAIVED_NGINX_AUDIT` line, and never
   when `EVIDENCE-CONSISTENT` appears.

The result is recorded per profile as `status: OWNER_NGINX_WAIVER`, `verifier_rc: 6`,
`failure_code: none` and a nested `owner_waiver` object. It is also written to
`<evidence>/nginx-owner-waiver.json` (root-only `0600`). The overall report adds
`gate_result` (`PASS` | `PASS_WITH_OWNER_NGINX_WAIVER` | `HOLD`), `owner_nginx_waiver`,
`waived_profiles`, `strict_pass_profiles` and `audit_coverage`. Cleanup is allowed only when
the waived result is the Nginx profile and the other four profiles are strict verifier
PASS.

`wpcaregrid-php-fpm-production`, `wpcaregrid-php-cli-production-build` and
`wpcaregrid-php-cli-production-deploy` have no waiver path at all.

## Preserved 1.0.22 / 1.0.21 contracts

1. **Owner-relaxed audit outcome** (unchanged): when the only verifier failures are denied
   calls whose exact AppArmor DENIED record is absent from a complete, loss-free capture
   envelope and there are no UNPROVEN checks, the verifier reports
   `RELAXED_AUDIT_CANDIDATE` (rc=4) and only an exact evidence-bound `--relaxed-audit-ack`
   produces `PASS_RELAXED_AUDIT` (rc=5, never `EVIDENCE-CONSISTENT`). This runner does not
   auto-confirm it.
2. **Bounded, idempotent self-repair** (unchanged): the sender version directory is
   normalized to root:root `0755` even when the sender already exists, then the exact pinned
   sender harness
   (`/usr/local/libexec/wpcaregrid-php-fpm-harness/1.0.26/fd-sender.py`) is installed from
   the package's byte-identical pinned bytes when missing, or corrected to `0644` when only
   its mode drifted. Wrong content, symlink, hard link or non-root ownership is never
   rewritten and stays HOLD `sender-pin`. Exact pinned mode normalization is the separate
   root-only permission-normalize stage (see below). The runner never retries probes,
   acceptance or audit capture and never changes content, ownership, group, type or link
   count.
3. **Collect-all diagnostics** (unchanged): preflight accumulates every independent, redacted
   prerequisite finding (`preflight-findings.json` and the report's `preflight_findings`)
   instead of stopping at the first failure, then gates on any blocking finding.
4. **Audit-coverage aggregate cause** (unchanged): a denied call without an exact DENIED
   record still yields `AGGREGATE_CAUSE=audit-coverage`; this runner maps a hard failure to
   that cause and a completed clean-but-lower-assurance profile to the explicit lower-assurance
   record above.

The 1.0.20 rationale is in the [1.0.20 audit-capture
note](../../../../docs/PHP_FPM_CONFINEMENT_AUDIT_CAPTURE_1_0_20.md), the 1.0.21
coverage/permission rationale in the [1.0.21 audit-coverage
note](../../../../docs/PHP_FPM_CONFINEMENT_AUDIT_COVERAGE_1_0_21.md), the 1.0.22 design
in the [1.0.22 relaxed-audit
note](../../../../docs/PHP_FPM_CONFINEMENT_AUDIT_RELAXED_1_0_22.md), the owner Nginx
waiver in the [1.0.23 owner waiver
note](../../../../docs/PHP_FPM_CONFINEMENT_OWNER_NGINX_WAIVER_1_0_23.md), and the 1.0.26
lower-assurance design in the [1.0.26 lexical symlink
note](../../../../docs/PHP_FPM_CONFINEMENT_LEXICAL_SYMLINK_1_0_24.md).

## Bundle integrity

The source commit is the outer immutable pin. Verify its exact full commit SHA from the
approved PR merge record, then verify the artifact tree and files:

```sh
git -C /home/deploy/wpcaregrid rev-parse "$ORCH_COMMIT:deploy/php-fpm-confinement/orchestrators/1.0.26-post-io-v1"
cd /usr/local/libexec/wpcg-gate2-orchestrators/1.0.26-post-io-v1
sha256sum -c --strict SHA256SUMS
python3 -B acceptance-post.py --help
```

The exact commit SHA, artifact tree, `SHA256SUMS` digest, and the separate
`one_shot_bridge.py` digest must be recorded in the preflight evidence. Never run a
mutable `/tmp` copy.

## Post-install permission normalization

Install the permission stage side-by-side, verify its own Git tree and `SHA256SUMS`
against the approved commit, then run it as root **after** the package and runner
bundle are installed and **before** the bridge/acceptance:

```sh
python3 -B /usr/local/libexec/wpcg-gate2-permissions/1.0.26/normalize-permissions.py \
  --package-dir '<staged root-owned 1.0.26 package>' \
  --runner-dir '/usr/local/libexec/wpcg-gate2-orchestrators/1.0.26-post-io-v1' \
  --report '<root-owned 0700 evidence envelope>/permission-normalize.json'
```

This is the primary, bounded, idempotent "normalize exact pinned modes" repair; it
repairs only mode bits, rechecks the Git tree and `SHA256SUMS`, and writes a root-only
`0600` report inside the root:root `0700` evidence envelope. The runner opens that file
relative to the verified envelope directory descriptor with `O_NOFOLLOW`, then reads the
opened descriptor. A report outside that envelope is refused. The runner requires that report
before preflight and rejects a missing/stale/claiming report with HOLD `permission-normalize`.

## Inputs

* `--package-dir`: the independently staged, root-owned 1.0.26 package.
* `--permission-report`: the root-owned `0600`, single-link `permission-normalize.json`
  written by the 1.0.26 permission stage after installing this package and runner. It
  must bind the current package tree and the runner's current Git tree and `SHA256SUMS`.
* `--evidence-envelope`: an existing root:root mode-0700 directory.
* `--route-closure-evidence`: the Owner-attested route-closure JSON (unchanged from
  1.0.21; see that README for the exact provenance and hashes).
* `--root-card-file`: one-use T3 file-delivery capability (unchanged).

## Run behavior

Preflight records all findings, then gates; any blocking finding is HOLD and no probe or
listener runs. The orchestrator consumes the five `post` profiles in the pinned order:

1. `wpcaregrid-nginx`
2. `wpcaregrid-php-fpm-production`
3. `wpcaregrid-php-cli-production-build`
4. `wpcaregrid-php-cli-production-deploy`
5. `wpcaregrid-php-cli-production-phase2b`

For each profile it captures a fresh inventory, runs the baseline/confined probe pair,
unloads the derived profile, captures the correlated kernel+audit window, applies the
original-profile exec denial where required, and calls the pinned verifier. An
unproven-only rc=3 profile, a relaxed-audit-candidate rc=4 profile, or a 1.0.26
lower-assurance HOLD continues to the next independent profile; any other hard failure
stops and preserves evidence. Cleanup runs only after five PASS results, where at most one
may be the exact pinned Nginx owner waiver. Gate 2 strict PASS still requires a clean fresh
run with no unproven checks and verified fixture cleanup; a waived run is reported as
`PASS_WITH_OWNER_NGINX_WAIVER`, never as plain `PASS`, and a lower-assurance run is always
`HOLD`.
