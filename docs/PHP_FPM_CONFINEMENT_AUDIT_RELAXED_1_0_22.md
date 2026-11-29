# Gate 2 owner-relaxed audit, bounded self-repair and collect-all diagnostics — package 1.0.22

## Scope and immutability

This is a source-only, side-by-side successor to package 1.0.21 and runner
`1.0.21-post-io-v1`. The 1.0.18, 1.0.19, 1.0.20 and 1.0.21 packages, runners,
evidence and diagnostic bundles remain immutable and are not reused. No host, VPS,
B16, SSH, root, production, staging or evidence access was used to prepare this
change, and no acceptance, verifier, probe, cleanup or diagnostic was rerun.

The 1.0.21 strict path is untouched: every matcher, calibration, SCM, hard-denial,
unproven/ACK, window and cleanup rule in 1.0.21 is byte-identical in 1.0.22. 1.0.21
still returns exit 1 (`REJECTED`) for an `audit-coverage` aggregate cause and has no
relaxed outcome. The 1.0.21 acceptance run
`acceptance-1.0.21-post-20261129T110050Z-888607` remains a HOLD.

## Why a relaxation

The 1.0.21 run stopped at `wpcaregrid-nginx` with verifier rc=1 and failure code
`audit-coverage`: the confined probe was refused by errno for many checks, the
baseline reached them, but the host's journal/audit pipeline did not retain the
exact AppArmor DENIED records (denied calls outnumbered retained probe-profile
records). The available redacted summary does not establish the root cause and does
not contain the missing records. A code-only change cannot turn that into a strict
PASS without fabricating evidence.

The Owner has therefore authorized a **narrow, versioned, opt-in, lower-assurance**
outcome for this specific, well-defined condition — not a blanket relaxation of the
binding contract.

## What is relaxed (exactly one condition)

Only this condition is relaxed, and only under a complete, loss-free capture
envelope:

> A call was refused with `EACCES`/`EPERM`, its unconfined baseline reached the
> target, and **no** exact AppArmor DENIED record (profile, pid, operation, target,
> boot, own window) binds to it — and **nothing else** failed.

When that is the *only* remaining failure class, with **zero UNPROVEN checks**, the 1.0.22 verifier reports an
explicit `RELAXED_AUDIT_CANDIDATE` outcome and exits 4 instead of a blanket
`REJECTED`. It still fails every individual check and prints the
`AGGREGATE_CAUSE=audit-coverage missing=<n> captured=<m>` line.
If any check is UNPROVEN, the candidate is suppressed; the mixed result remains a
hard rejection and cannot use the relaxed-audit acknowledgment.

### What is never relaxed (hard HOLD in both 1.0.21 and 1.0.22)

- profile identity, boot identity, run/phase identity;
- baseline reachability and confined errno denial (an `errno=0` where a denial was
  expected is a hard failure);
- stable inventory, peer identity, same-UID/unconfined classes;
- calibration and SCM hard conditions;
- `peer-signal` `exists` with `errno=0` (a hard failure);
- unexplained denials, repeated serials, stale/foreign-boot records;
- a malformed, empty, mixed-boot, unbound or incomplete capture envelope;
- a kernel/audit record-loss marker;
- a wrong profile, wrong boot, missing or malformed capture sidecar;
- route closure, fixture pre-match and fixture cleanup.

None of these can ever become a relaxed candidate or a relaxed PASS.

## The explicit, machine-distinct relaxed outcome

The pinned 1.0.22 verifier returns these exit codes:

| code | outcome |
|---|---|
| 0 | strict `PASS` — final line `EVIDENCE-CONSISTENT for this run only` |
| 1 | hard `REJECTED` |
| 2 | usage error |
| 3 | unproven-only, owner `--ack-unproven` required |
| 4 | `RELAXED_AUDIT_CANDIDATE` — owner `--relaxed-audit-ack` required |
| 5 | `PASS_RELAXED_AUDIT` — owner acknowledgment matched the exact evidence |

The acknowledgment is bound to the exact run and evidence and **cannot be computed
before the run** (it binds the evidence digest), mirroring the existing
`--ack-unproven` idiom:

```text
RELAXED_AUDIT_ACK_REQUIRED=--relaxed-audit-ack=<matrix-sha>:<boot-id>:<phase>:<profile>:<evidence-sha>:<sorted-missing-ids>
```

The runner records an unconfirmed candidate as `RELAXED_AUDIT_CANDIDATE` /
`relaxed-audit-ack-required`, preserves all evidence, runs no cleanup, and continues
to the next independent profile. The Owner then re-invokes the **pinned verifier on
the preserved evidence** with that exact payload:

```sh
python3 -B <pkg>/acceptance/verify-acceptance.py <pkg>/acceptance/matrix.json \
  wpcaregrid-nginx post \
  <evidence>/wpcaregrid-nginx-baseline.json <evidence>/wpcaregrid-nginx-confined.json \
  <evidence>/wpcaregrid-nginx-inventory-before.json <evidence>/wpcaregrid-nginx-inventory-after.json \
  <evidence>/wpcaregrid-nginx-audit.jsonl <evidence>/wpcaregrid-nginx-audit-meta.json \
  --relaxed-audit-ack='<payload from -verifier.stderr>'
```

A matching payload prints `OWNER_RELAXED_AUDIT_ACKNOWLEDGMENT=<sorted-missing-ids>`
and the final line `PASS_RELAXED_AUDIT for this run only: ...`, and exits 5. It is
**never** `EVIDENCE-CONSISTENT` and is **not** a standard Gate 2 PASS. A mismatched
payload, or an acknowledgment supplied for a run that is not a candidate, is a hard
failure (exit 1). One run's acknowledgment cannot satisfy another run (it binds the
evidence digest and the sorted missing identifiers).

This is lower assurance: it records that the probe-level denial errno was observed
while the exact per-call AppArmor attribution could not be proven from the retained
journal. The residual gap is the host's journal/audit retention, which remains an
operational risk to be addressed separately (see the 1.0.21 note's evidence-source
list).

## Bounded, idempotent preflight self-repair

The 1.0.22 runner performs exactly two deterministic, pinned, idempotent preflight
repairs, then rechecks before proceeding:

1. **Sender harness.** The version directory is checked/repaired to root:root `0755`
   even when the sender already exists. If the separately staged sender
   (`/usr/local/libexec/wpcaregrid-php-fpm-harness/1.0.22/fd-sender.py`) is missing,
   the runner installs its exact pinned bytes from the package's byte-identical
   `acceptance/fd-sender.py` (root:root `0644`, single link, under an existing,
   non-writable harness base). If it exists with the correct bytes but a wrong mode,
   the mode is corrected to `0644`. Wrong content, symlink, hard link or non-root
   ownership is never rewritten and remains HOLD `sender-pin`. The repaired state is
   rechecked and recorded.
2. **Exact pinned modes.** This is the separate root-only permission-normalize stage
   (`deploy/php-fpm-confinement/permission-normalize/1.0.22/`), which repairs only
   mode bits and rechecks the Git tree and `SHA256SUMS`. The runner requires its
   `0600` report before preflight, exactly as 1.0.21.

The runner **never** retries probes, acceptance or audit capture, and **never**
changes content, ownership, group, type or link count. A non-repairable mismatch is a
HOLD, not a silent "fix".

## Collect-all diagnostics

Preflight no longer stops at the first failure. Each independent prerequisite check
(package pins, package metadata, checksums, installed AppArmor sources, sender,
canary paths, fixtures, service state, systemd version, parser, production socket,
sibling contract, probe-profile list, route closure, permission report) records a
redacted finding `{code, blocking, detail}` and continues. The full set is written to
`preflight-findings.json` and surfaced in the report's `preflight_findings`; any
blocking finding gates the run before probes or listeners.

Classification:

- **Execution-blocking**: every prerequisite above. Any finding prevents dependent
  execution.
- **Diagnostic-only**: the self-repair record (`preflight-repair.json`) and the
  audit-coverage self-diagnosis (redacted `missing`/`captured` counts, the
  loss-marker redacted count). These are recorded for visibility, never block probes
  by themselves, and never reclassify audit evidence.

Runtime processing continues past an unproven-only (rc=3) or relaxed-candidate (rc=4)
profile — both completed cleanly — but stops on any hard HOLD, because shared fixtures
or a systemic condition may then be affected and continuation is not provably safe.
Cleanup runs only after four strict `PASS` results.

## Package 1.0.22 changes

`deploy/php-fpm-confinement/1.0.22/`. Relative to 1.0.21 only these files differ:

- `acceptance/matrix.json` — `version` only.
- `binding.json` — `package_version` only.
- `acceptance/verify-acceptance.py` — the relaxed-audit classification and ack.
- `SHA256SUMS` — regenerated.

Package pins:

```text
tree     2b5b0f8cc24fe614b4c1e6546a00c2af4b8b68e3
SHA256SUMS 939dce818eb11f0cbb50dcefe44cdc05236e396e28da68766660616b78acab76
binding  186347060ac83e99f62d7ab64edf1aa70bca4fd5d3a22cb6a5b8f1c083e01b10
matrix   d5ebad154cb94b774a1674d547a2a426b08477f7ebbb95708d2b0f4c7a453083
verifier 47e5c21a0ab733513b8ae25293d17f07b664b42e13f4b4a915333d5a07ba62e9
```

## Runner 1.0.22 changes

`deploy/php-fpm-confinement/orchestrators/1.0.22-post-io-v1/`. Relative to
`1.0.21-post-io-v1`:

- `acceptance-post.py` — 1.0.22 pins, rc=4 → `RELAXED_AUDIT_CANDIDATE`, collect-all
  preflight findings, bounded sender self-repair.
- `one_shot_bridge.py` — accepts `RELAXED_AUDIT_CANDIDATE`, verifier rc 4/5, and the
  redacted `preflight_findings` report field.
- `PINNED_INPUTS.json` — 1.0.22 pins.
- `README.md`, `SHA256SUMS` — regenerated.

Permission stage: `deploy/php-fpm-confinement/permission-normalize/1.0.22/`
(re-pinned `normalize-permissions.py`, `pins.json`, `README.md`, `SHA256SUMS`; stage
`SHA256SUMS` digest
`4e50923c55905ae236c4688db134b843231fa38c5b8092e24e9ad5cfda6e3402`).

## Validation boundary

Offline suites prove: 1.0.21 strict behaviour is unchanged (its own suites rerun
green); 1.0.22 strict PASS for all four profiles is preserved; a missing-bindings-only
run with zero UNPROVEN checks classifies as `RELAXED_AUDIT_CANDIDATE` (exit 4) and becomes `PASS_RELAXED_AUDIT`
(exit 5) only with the exact evidence-bound acknowledgment; mismatched or out-of-place
acknowledgments are hard failures; hard failures (loss marker, empty/malformed/foreign
capture, wrong profile/boot, baseline failure, confined `errno=0`) can never become a
relaxed candidate; the sender self-repair installs only the exact pinned bytes, never
rewrites content, corrects mode-only drift, and is idempotent; collect-all preflight
records multiple independent findings; and the permission stage still repairs only
pinned mode bits and refuses tampering.

They do **not** prove what a live kernel or journald retains, that `auditd` or
journald will expose the missing records, that the 1.0.21 HOLD had one specific cause,
or that a live 1.0.22 run will pass. Gate 2 strict PASS still requires a clean,
exact-pinned fresh run with zero hard failures, zero unproven checks and verified
fixture cleanup. A relaxed result is lower assurance and is never reported as strict
PASS.
