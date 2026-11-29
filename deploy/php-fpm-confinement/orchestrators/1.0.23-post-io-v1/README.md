# Gate 2 post orchestrator for package 1.0.23 (I/O v5, owner Nginx waiver, self-repair, collect-all diagnostics)

This is a side-by-side, commit-pinned runner for the immutable 1.0.23 acceptance
package. It preserves the 1.0.18 AppArmor policy and runtime files, the 1.0.19
probe-gap/matcher behaviour, the 1.0.20 capture-provenance sidecar, the 1.0.21
dual-transport coverage, permission normalization and explicit `audit-coverage`
aggregate cause, and the 1.0.22 owner-relaxed audit outcome, bounded self-repair and
collect-all diagnostics. It does not reuse or modify any 1.0.18–1.0.22 artifact.

Package 1.0.23 keeps every 1.0.22 check and adds one contract:

## Owner Nginx waiver (`OWNER_NGINX_WAIVER`)

The 1.0.22 relaxed path requires a candidate with **zero UNPROVEN checks**. On this
production-only host the Nginx profile cannot satisfy that: its declared optional
targets (root-owned `0600` private-key/full-chain canaries, absent staging and legacy
routes, host-managed TLS/helper directories) are unreachable or DAC-masked, so those
checks are reported UNPROVEN — never PASS — and 1.0.22 therefore returns a hard
`audit-coverage` rejection (rc=1) or an unproven-only result (rc=3) even when every
hard check passed. The Owner reviewed the installed Nginx profile and host routing by
hand and decided that, on this single server only, the reviewed Nginx profile must
count as PASS for the gate.

The waiver is deliberately narrow and machine-readable:

1. **Verifier side (evidence).** The pinned 1.0.23 verifier prints
   `OWNER_NGINX_WAIVER_CANDIDATE unproven=<n> missing=<m> captured=<c>` only when all
   of these hold:
   * the profile is exactly `wpcaregrid-nginx`;
   * at least one check is UNPROVEN (otherwise the ordinary strict PASS or the 1.0.22
     relaxed-audit path applies);
   * **every** failure is the audit-gap line ("refused by errno but no AppArmor DENIED
     record binds to this call"), so no identity, boot, phase, inventory, calibration,
     SCM, fd0, `errno=0`, unexplained-denial, capture-provenance, record-loss or route
     failure is present;
   * **every** UNPROVEN id belongs to that profile's own declared optional checks in
     `matrix.json`. A non-optional UNPROVEN id keeps the candidate flag false.
   It then prints `OWNER_NGINX_WAIVER_REQUIRED=--owner-nginx-waiver=<matrix-sha>:<boot>:<phase>:<profile>:<evidence-sha>:<sorted-waived-ids>`.
   The payload binds the exact evidence digest and waived ids and cannot be computed
   before the run.
2. **Runner side (host).** Before applying that acknowledgment the runner requires all
   four explicit pins to match exactly:

   | pin | expected value |
   |---|---|
   | hostname (`hostname -f`) | `stg1.wpcaregrid.com` |
   | SHA-256 of `/etc/machine-id` | `23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310` |
   | SHA-256 of `/etc/apparmor.d/wpcaregrid-nginx` | `ca652813bb30b9a43b29e326fb868c9aad547dec40aa38309a0a0905d1731777` |
   | loaded profile state | `wpcaregrid-nginx (enforce)` |

   A missing, unreadable or different observation is a mismatch: the profile keeps its
   ordinary status (HOLD or UNPROVEN), cleanup stays blocked and the gate stays HOLD.
3. **Confirmation.** With the pins satisfied, the runner re-invokes the same pinned
   verifier on the same preserved evidence with that exact acknowledgment. It counts the
   result as `OWNER_NGINX_WAIVER` only when the verifier returns **rc=6** and prints
   `OWNER_NGINX_WAIVER_ACKNOWLEDGMENT=` plus the `OWNER_WAIVED_NGINX_AUDIT` line, and
   never when `EVIDENCE-CONSISTENT` appears. No probe is retried, no audit record is
   reclassified, and nothing is repaired.

The result is recorded per profile as `status: OWNER_NGINX_WAIVER`,
`verifier_rc: 6`, `failure_code: none` and a nested `owner_waiver` object
(`code`, `profile`, `hostname`, `machine_id_sha256`, `profile_source_sha256`,
`loaded_state`, `unproven`, `missing`, `captured`, `ack_sha256`, `applied`,
`problems`). It is also written to `<evidence>/nginx-owner-waiver.json` (root-only
`0600`). The overall report adds `gate_result`
(`PASS` | `PASS_WITH_OWNER_NGINX_WAIVER` | `HOLD`), `owner_nginx_waiver`,
`waived_profiles` and `strict_pass_profiles`, so a waived run can never be mistaken for
an unqualified strict pass. Cleanup is allowed only when the waived result is the Nginx
profile and the other three profiles are strict verifier PASS.

`wpcaregrid-php-fpm-production`, `wpcaregrid-php-cli-production-build` and
`wpcaregrid-php-cli-production-deploy` have no waiver path at all: for them the 1.0.22
strict/relaxed behaviour is unchanged.

## Preserved 1.0.22 contracts

1. **Owner-relaxed audit outcome** (unchanged): when the only verifier failures are
   denied calls whose exact AppArmor DENIED record is absent from a complete, loss-free
   capture envelope and there are no UNPROVEN checks, the verifier reports
   `RELAXED_AUDIT_CANDIDATE` (rc=4) and only an exact evidence-bound
   `--relaxed-audit-ack` produces `PASS_RELAXED_AUDIT` (rc=5, never
   `EVIDENCE-CONSISTENT`). This runner does not auto-confirm it; it records the
   candidate, preserves evidence, does not run cleanup and continues to the next
   independent profile.
2. **Bounded, idempotent self-repair** (unchanged): the sender version directory is
   normalized to root:root `0755` even when the sender already exists, then the exact
   pinned sender harness
   (`/usr/local/libexec/wpcaregrid-php-fpm-harness/1.0.23/fd-sender.py`) is installed
   from the package's byte-identical pinned bytes when missing, or corrected to `0644`
   when only its mode drifted. Wrong content, symlink, hard link or non-root ownership
   is never rewritten and stays HOLD `sender-pin`. Exact pinned mode normalization is
   the separate root-only permission-normalize stage (see below). The runner never
   retries probes, acceptance or audit capture and never changes content, ownership,
   group, type or link count.
3. **Collect-all diagnostics** (unchanged): preflight accumulates every independent,
   redacted prerequisite finding (`preflight-findings.json` and the report's
   `preflight_findings`) instead of stopping at the first failure, then gates on any
   blocking finding.

The 1.0.20 rationale is in the [1.0.20 audit-capture
note](../../../../docs/PHP_FPM_CONFINEMENT_AUDIT_CAPTURE_1_0_20.md), the 1.0.21
coverage/permission rationale in the [1.0.21 audit-coverage
note](../../../../docs/PHP_FPM_CONFINEMENT_AUDIT_COVERAGE_1_0_21.md), the 1.0.22 design
in the [1.0.22 relaxed-audit
note](../../../../docs/PHP_FPM_CONFINEMENT_AUDIT_RELAXED_1_0_22.md), and the owner Nginx
waiver in the [1.0.23 owner waiver
note](../../../../docs/PHP_FPM_CONFINEMENT_OWNER_NGINX_WAIVER_1_0_23.md).

## Bundle integrity

The source commit is the outer immutable pin. Verify its exact full commit SHA from the
approved PR merge record, then verify the artifact tree and files:

```sh
git -C /home/deploy/wpcaregrid rev-parse "$ORCH_COMMIT:deploy/php-fpm-confinement/orchestrators/1.0.23-post-io-v1"
cd /usr/local/libexec/wpcg-gate2-orchestrators/1.0.23-post-io-v1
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
python3 -B /usr/local/libexec/wpcg-gate2-permissions/1.0.23/normalize-permissions.py \
  --package-dir '<staged root-owned 1.0.23 package>' \
  --runner-dir '/usr/local/libexec/wpcg-gate2-orchestrators/1.0.23-post-io-v1' \
  --report '<root-owned 0700 evidence envelope>/permission-normalize.json'
```

This is the primary, bounded, idempotent "normalize exact pinned modes" repair; it
repairs only mode bits, rechecks the Git tree and `SHA256SUMS`, and writes a root-only
`0600` report. The runner requires that report before preflight and rejects a
missing/stale/claiming report with HOLD `permission-normalize`.

## Inputs

* `--package-dir`: the independently staged, root-owned 1.0.23 package.
* `--permission-report`: the root-owned `0600`, single-link `permission-normalize.json`
  written by the 1.0.23 permission stage after installing this package and runner. It
  must bind the current package tree and the runner's current Git tree and
  `SHA256SUMS`.
* `--evidence-envelope`: an existing root:root mode-0700 directory.
* `--route-closure-evidence`: the Owner-attested route-closure JSON (unchanged from
  1.0.21; see that README for the exact provenance and hashes).
* `--root-card-file`: one-use T3 file-delivery capability (unchanged).

## Run behavior

Preflight records all findings, then gates; any blocking finding is HOLD and no probe or
listener runs. The orchestrator consumes the four `post` profiles in matrix order:

1. `wpcaregrid-nginx`
2. `wpcaregrid-php-fpm-production`
3. `wpcaregrid-php-cli-production-build`
4. `wpcaregrid-php-cli-production-deploy`

For each profile it captures a fresh inventory, runs the baseline/confined probe pair,
unloads the derived profile, captures the correlated kernel+audit window, applies the
original-profile exec denial where required, and calls the pinned verifier. An
unproven-only rc=3 or a relaxed-audit-candidate rc=4 profile continues to the next
independent profile; any other hard failure stops and preserves evidence. Cleanup runs
only after four PASS results, where at most one may be the exact pinned Nginx owner
waiver. Gate 2 strict PASS still requires a clean fresh run with no unproven checks and
verified fixture cleanup; a waived run is reported as
`PASS_WITH_OWNER_NGINX_WAIVER`, never as plain `PASS`.
