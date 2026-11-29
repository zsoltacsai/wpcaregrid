# Gate 2 post orchestrator for package 1.0.22 (I/O v5, owner-relaxed audit, self-repair, collect-all diagnostics)

This is a side-by-side, commit-pinned runner for the immutable 1.0.22 acceptance
package. It preserves the 1.0.18 AppArmor policy and runtime files, the 1.0.19
probe-gap/matcher behaviour, the 1.0.20 capture-provenance sidecar, and the 1.0.21
dual-transport coverage, permission normalization and explicit `audit-coverage`
aggregate cause. It does not reuse or modify any 1.0.18, 1.0.19, 1.0.20 or 1.0.21
artifact.

Package 1.0.22 keeps every 1.0.21 strict check. It adds three source-level contracts:

1. **Owner-relaxed audit outcome.** When the only verifier failures are denied calls
   whose exact AppArmor DENIED record is absent from a complete, loss-free capture
   envelope and there are no UNPROVEN checks, the pinned verifier reports one explicit
   `RELAXED_AUDIT_CANDIDATE`
   outcome and exits 4. This runner records the profile as
   `RELAXED_AUDIT_CANDIDATE` / `relaxed-audit-ack-required`, preserves evidence, does
   not run cleanup, and continues to the next independent profile. The Owner confirms
   each candidate offline by re-invoking the pinned verifier on the preserved evidence
   with the exact `--relaxed-audit-ack=<matrix-sha>:<boot>:<phase>:<profile>:<evidence-sha>:<sorted-missing-ids>`
   payload printed to the profile's `-verifier.stderr`. That produces the distinct
   `PASS_RELAXED_AUDIT` line (exit 5), never `EVIDENCE-CONSISTENT`. A relaxed result is
   lower assurance and is not a standard Gate 2 PASS.
2. **Bounded, idempotent self-repair.** Before preflight, the runner normalizes the
   sender version directory to root:root `0755` even if the sender already exists, then
   installs or verifies the exact pinned sender harness
   (`/usr/local/libexec/wpcaregrid-php-fpm-harness/1.0.22/fd-sender.py`): a missing sender is installed from the package's byte-identical pinned bytes, a
   correct-bytes/wrong-mode sender is corrected to `0644`, and the repaired state is
   rechecked. Wrong content, symlink, hard link or non-root ownership is never rewritten
   and stays HOLD `sender-pin`. Exact pinned mode normalization is the separate
   root-only permission-normalize stage (see below). The runner never retries probes,
   acceptance or audit capture, and never changes content, ownership, group, type or
   link count.
3. **Collect-all diagnostics.** Preflight accumulates every independent, redacted
   prerequisite finding (`preflight-findings.json` and the report's
   `preflight_findings`) instead of stopping at the first failure, then gates on any
   blocking finding. Diagnostic-only outputs (self-repair record, audit-coverage
   redacted counts) never block probes by themselves.

The 1.0.20 rationale is in the [1.0.20 audit-capture
note](../../../../docs/PHP_FPM_CONFINEMENT_AUDIT_CAPTURE_1_0_20.md). The 1.0.21
coverage/permission rationale is in the [1.0.21 audit-coverage
note](../../../../docs/PHP_FPM_CONFINEMENT_AUDIT_COVERAGE_1_0_21.md). The 1.0.22 relaxed
audit, self-repair and collect-all design is in the [1.0.22 relaxed-audit
note](../../../../docs/PHP_FPM_CONFINEMENT_AUDIT_RELAXED_1_0_22.md).

## Bundle integrity

The source commit is the outer immutable pin. Verify its exact full commit SHA from the
approved PR merge record, then verify the artifact tree and files:

```sh
git -C /home/deploy/wpcaregrid rev-parse "$ORCH_COMMIT:deploy/php-fpm-confinement/orchestrators/1.0.22-post-io-v1"
cd /usr/local/libexec/wpcg-gate2-orchestrators/1.0.22-post-io-v1
sha256sum -c --strict SHA256SUMS
python3 -B acceptance-post.py --help
```

The exact commit SHA, artifact tree, `SHA256SUMS` digest, and the separate
`one_shot_bridge.py` digest must be recorded in the preflight evidence. Never run a
mutable `/tmp` copy.

## Post-install permission normalization

Install the permission stage side-by-side, verify its own Git tree and `SHA256SUMS`
against the approved commit, then run it as root **after** the package and runner bundle
are installed and **before** the bridge/acceptance:

```sh
python3 -B /usr/local/libexec/wpcg-gate2-permissions/1.0.22/normalize-permissions.py \
  --package-dir '<staged root-owned 1.0.22 package>' \
  --runner-dir '/usr/local/libexec/wpcg-gate2-orchestrators/1.0.22-post-io-v1' \
  --report '<root-owned 0700 evidence envelope>/permission-normalize.json'
```

This is the primary, bounded, idempotent "normalize exact pinned modes" repair; it
repairs only mode bits, rechecks the Git tree and `SHA256SUMS`, and writes a root-only
`0600` report. The runner requires that report before preflight and rejects a
missing/stale/claiming report with HOLD `permission-normalize`.

## Inputs

* `--package-dir`: the independently staged, root-owned 1.0.22 package.
* `--permission-report`: the root-owned `0600`, single-link `permission-normalize.json`
  written by the 1.0.22 permission stage after installing this package and runner. It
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
only after four strict `PASS` results; an unproven or relaxed result never triggers
cleanup. Gate 2 strict PASS still requires a clean fresh run with no unproven checks and
verified fixture cleanup. A relaxed result is reported as `RELAXED_AUDIT_CANDIDATE`
(requiring the owner acknowledgment) and is never reported as `PASS`.
