# Gate 2 audit coverage and post-install permission normalization — package 1.0.21

## Scope and immutability

This is a source-only, side-by-side successor to package 1.0.20 and runner
`1.0.20-post-io-v1`. The 1.0.18, 1.0.19 and 1.0.20 packages, runners, evidence
and diagnostic bundles remain immutable and are not reused. No host, VPS, B16,
SSH, root, production, staging or evidence access was used to prepare this
change, and no acceptance, verifier, probe, cleanup or diagnostic was rerun.

The 1.0.20 acceptance run
`acceptance-1.0.20-post-20261129T074704Z-213480` remains a HOLD. Its redacted
diagnostic is evidence about one run, not a Gate 2 verdict.

## Observed diagnostic (redacted, not a verdict)

The diagnostic reported `acceptance_verdict=NOT_RUN`; the Nginx verifier had
`REJECTED` with `fail_count=37`. Of those:

- 34 `AUDIT_BINDING_MISSING` across the abstract-connect check, the calibration
  child environ/maps/process_vm_readv/ptrace-seize checks, five fixture controls,
  the legacy app-config/storage checks, 11 peer checks, the production
  app-config/backups/code/config-cache/log/public-storage-link checks, the
  public-staging-next check, the staging app-config/code/env-via-link checks and
  the symlink-escape check;
- one `CALIBRATION_FAILURE`;
- one `SCM_AUDIT_BINDING_MISSING`;
- one `UNEXPECTED_DENIAL`.

The capture envelope was `ENVELOPE_VALID` with 0 provenance problems, the
window-integrity review was `SEPARATED` (55 window pairs, 0 overlap), and the
audit summary found only 7 `DENIED` records in total. All 7 were accepted bare
Nginx probe-profile labels, from the same boot, inside the run lifetime, with
sane journal timestamps, and correlated to the probe PID. One unconsumed `open`
event fell inside a probe window. Several file checks did bind
(`production-env`, `production-env-via-link`, storage read/write, public-legacy,
no-production-state-read); most did not.

This is consistent with a capture/emission completeness gap, but the available
redacted summary does not establish the root cause. It does establish that the
1.0.20 envelope's `complete` flag — which only means the observable
capture-contract checks passed — is not a proof that every event was retained.

## Smallest safe source correction

A code-only change cannot safely turn that rejected run into an acceptance PASS.
The evidence does not contain the missing records, and fabricating or inferring
them would violate the exact per-record binding contract. The smallest truthful
change is therefore to make the coverage gap explicit and to widen the capture
source without weakening any check:

1. **Capture both transports.** The 1.0.20 runner requested only the kernel
   printk view (`journalctl -k`). The verifier accepts any complete journal
   record with `MESSAGE`, `_BOOT_ID` and `__REALTIME_TIMESTAMP`; it does not
   require the kernel transport. The 1.0.21 runner requests
   `_TRANSPORT=kernel + _TRANSPORT=audit` in one journalctl pass. This is a
   strict superset of the previous input and cannot remove a record.
2. **Detect observed loss.** The verifier's redacted summary gains
   `loss_marker_count`. Kernel/audit loss statements (for example
   `audit: lost ...`, backlog/rate-limit statements, or `N messages
   suppressed/dropped`) on the kernel or audit transport are a hard
   `audit-capture` failure. An unrelated user-space log with the same words is
   ignored because only kernel/audit transports are counted.
3. **Report one aggregate cause.** When denied calls outnumber the exact
   probe-profile records that bind to them, the verifier still fails every
   individual check and additionally prints exactly one
   `AGGREGATE_CAUSE=audit-coverage missing=<n> captured=<m>` line and one
   `FAIL audit-coverage` line. The runner maps this to HOLD code
   `audit-coverage` while preserving the verifier output. This is an explicit
   operational cause, not a softer verdict.
4. **Do not widen the matcher.** `EPS_NS`, the expected-check set, exact
   profile/pid/operation/target/window binding, calibration, SCM, hard
   denial, unproven/ACK, cleanup and no-ACK acceptance semantics are unchanged.
   A missing record still fails; a run with the aggregate cause is still not a
   PASS.

## Operational evidence source needed

If a future run reports `audit-coverage` or a loss marker, the missing evidence
must be obtained from the host's journal/audit pipeline on a separately
authorized, read-only basis — not from this repository and not by rerunning
probes against preserved evidence. Inspect:

- the preserved `<profile>-audit.jsonl` and its sidecar counts;
- `journalctl --disk-usage`, journal retention and the requested boot/window;
- `auditctl -s` (`lost`, `backlog`, `enabled`, `pid`) where available, and
  `/sys/module/apparmor/parameters/audit`;
- whether `auditd`, journald, or both consume AppArmor audit records;
- effective journald/kernel rate limits and any suppression messages.

Until that review explains the gap and a fresh exact-pinned run passes, Gate 2
remains **HOLD**. Do not raise thresholds, synthesize records, use an
acknowledgment as a PASS, or treat a diagnostic as acceptance.

## Package 1.0.21 changes

The package directory is `deploy/php-fpm-confinement/1.0.21/`. Relative to
1.0.20 only these files differ:

- `acceptance/matrix.json` — `version` only.
- `binding.json` — `package_version` only.
- `acceptance/verify-acceptance.py` — the coverage contract above.
- `SHA256SUMS` — regenerated for the changed bytes.

All other package files are byte-identical to 1.0.20, including every AppArmor
profile, `probe.py`, the fixtures, the matrix checks and the runner-facing
tools. Package pins:

```text
tree     6a8847063001f32fb35580ac8a93fb494f8dd62a
SHA256SUMS 30a04542f7047f14258a01046c5576d47551ae94f23b58326c511ea9cb0d306d
binding  6ca9d370799fc995df9f23420e0cd477cd55394da0712304e1f88293079b9e57
matrix   60b19c05c0e28d4ca419bf4a00b74fe38d6281b7efa02401ee82d58a96fdb06f
verifier 09f794416be3bae548316c47a24d231b38554c69bd83045f69bdf798d356ad47
```

## Runner 1.0.21 changes

The runner directory is
`deploy/php-fpm-confinement/orchestrators/1.0.21-post-io-v1/`. Relative to
1.0.20:

- `acceptance-post.py` — 1.0.21 package pins, dual-transport capture, loss-marker
  sidecar summary, aggregate-cause mapping, required permission report.
- `one_shot_bridge.py` — required `--permission-report` input and the
  `permission_report_ok` report field.
- `PINNED_INPUTS.json` — 1.0.21 pins and permission-stage metadata.
- `README.md` — updated runbook.
- `SHA256SUMS` — regenerated.

The runner refuses to reach preflight, listeners, derived profiles or probes
without the post-install permission report described below.

## Post-install permission normalization

The stage is
`deploy/php-fpm-confinement/permission-normalize/1.0.21/`
(`normalize-permissions.py`, `pins.json`, `README.md`, `SHA256SUMS`; stage
`SHA256SUMS` digest
`8798c9c968d9027677539ed591f019b51df0088705862bf9b0b682735722d01f`).

It runs as root after the package and runner are installed and before
acceptance preflight. Before any `chmod` it verifies the exact file/directory
set, real regular-file/directory types, root ownership, single link counts,
pinned SHA-256 content for every file and the manifest, and a non-symlink,
root-owned, non-group/world-writable parent chain. A preflight mismatch refuses
before changing any mode bit. It then applies only the pinned Git mode bits
through no-follow descriptors with identity rechecks, rescans the tree,
recomputes the Git tree object, re-verifies every checksum, and writes a
root-only `0600` report binding both trees.

An operating-system failure during chmod or post-repair validation can leave
earlier exact mode corrections in place. Such a failure writes no success
report, so the runner holds before preflight; rerun the read-only check or stage
after resolving the underlying filesystem issue.

The report has an exact schema and can only list `{path, from, to}` mode
repairs for pinned files or directories. The `from` mode records all four
octal permission digits, including special bits; each `to` mode must be the
exact Git-pinned mode. It records `mode_scope: mode-bits-only`, `content_changed: false` and
`ownership_changed: false`. The runner validates the report's exact fields,
tree and `SHA256SUMS` bindings, mode targets and path set; a missing, stale,
wrong-owner/mode/link, unexpected-field or content-claiming report is HOLD
`permission-normalize`.

The stage never changes content, ownership, group, type or link count, never
follows a symlink, never accepts an extra file, and never repairs a wrong owner.
A failed `fchmod` or post-repair tree/checksum mismatch is a refusal; no
acceptance report is written and the run must not continue.

## Runbook order

1. Verify the approved commit tree for the 1.0.21 package, runner and permission
   stage; install each side-by-side at its root-owned documented path. Never run
   a checkout or a mutable `/tmp` copy.
2. Verify each `SHA256SUMS` with `sha256sum -c --strict` and record the exact
   commit, Git trees, manifest digests and `one_shot_bridge.py` digest.
3. Create the root-only `0700` evidence envelope.
4. Run the permission stage as root with `--package-dir`, `--runner-dir` and
   `--report '<envelope>/permission-normalize.json'`. `--check-only` verifies
   without writing a report or changing a mode. A refusal stops the run; do not
   "fix" the tree by hand or by adding permissions.
5. Invoke the pinned bridge on a real TTY with `--package-dir`,
   `--evidence-envelope`, `--route-closure-evidence` and the same
   `--permission-report`. The runner rejects a report that does not bind the
   current package tree and the current runner tree/`SHA256SUMS` before any
   preflight or probe.
6. Preserve the full evidence. Do not run cleanup after a HOLD or an unproven
   result. Gate 2 remains HOLD unless all four profiles pass with zero hard
   failures, zero unproven checks and a verified empty fixture state.

## Validation boundary

Offline suites prove the verifier's dual-transport acceptance, loss-marker
handling, aggregate-cause output, sidecar schema/version binding, exact
per-check binding, unproven/ACK behaviour and synthetic acceptance for all four
profiles. They prove the permission stage repairs wrong modes, refuses tampered
bytes, symlinks, hard links, unexpected files, wrong ownership and unrepairable
chmod, and that the runner requires the report before preflight. CI compiles the
1.0.21 AppArmor profiles without loading them and runs these suites.

They do **not** prove what a live kernel or journald retains, that `auditd` or
journald will expose the missing records, that the 1.0.20 HOLD had one specific
cause, or that a live 1.0.21 run will pass. Gate 2 remains **HOLD** until a
separately authorized, exact-pinned fresh 1.0.21 run completes all four profiles
with zero hard failures, zero unproven checks, confirmed fixture cleanup and
empty-state verification. No diagnostic, ACK, synthetic test or verifier-only
invocation is Gate 2 PASS.
