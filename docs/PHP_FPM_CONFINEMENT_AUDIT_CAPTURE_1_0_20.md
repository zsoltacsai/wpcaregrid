# Gate 2 audit-capture provenance — package 1.0.20

## Scope

This is a source-only, side-by-side successor to package 1.0.19. It does not
change AppArmor policy, service units, FPM configuration, fixtures, probe
timing, the ±5 ms audit window (`EPS_NS`), the expected-check set, the
unproven/ACK contract, or any binding rule. The 1.0.18 evidence and the 1.0.19
package, runner and diagnostic bundle remain immutable and are not reused.

## What the existing source supports

The 1.0.19 runner captures kernel audit after the probe pair with
`journalctl -k -o json --boot <boot> --since ... --until ...`. It treats a zero
exit status as success and passes the resulting file to the verifier. The
verifier can detect a missing *expected* record (the affected check fails) and
an unexplained *present* record, but the capture artifact itself carries no
proof of:

- which boot and journal window were requested;
- whether `journalctl` succeeded or only produced an empty/partial file;
- whether every line was a complete journal record from the probe boot;
- whether the capture contained any exact probe-profile denial at all;
- whether the audit bytes handed to the verifier are the bytes that were
  captured.

That is a provenance gap, not a weakened matcher: missing records cannot turn a
required denial into PASS, but a missing required record may appear as an
ordinary per-check failure and an uncaptured unexpected denial cannot be
detected.

Package 1.0.20 adds a hash-bound capture-provenance sidecar for information the
runner can observe. It does not prove that the journal retained every kernel
event and does not add a new source of truth for whether a check passed.

## Assumptions and limits of the analysis

This change is justified by the runner/verifier source above. It does **not**
claim to explain the existing 1.0.19 run. The redacted counters from that run
are not available here, so this work does not assert that the prior HOLD was
caused by an empty, partial, mixed-boot or otherwise unbound capture. It only
makes such an observable condition an explicit hard HOLD/FAIL on any future run
and makes the capture provenance independently auditable.

`journalctl` still reads the system journal after the fact. This change cannot
detect a record that the kernel or journald never wrote, or one that was rotated
away before capture and is absent from both the file and the counts. It only
rejects a capture that is observably empty, malformed, from another boot, or
missing the exact probe-profile records and requested-window coverage. Missing
required denial events also fail their individual check bindings. Missing
non-required events, including an unexpected denial that was never captured,
cannot be detected from the bytes that remain. Here, `complete: true` means the
sidecar's observable checks passed; it does not prove every event is present.

## Package changes

The package directory is `deploy/php-fpm-confinement/1.0.20/`. Relative to
1.0.19 only these files differ:

- `acceptance/matrix.json` — `version` only.
- `binding.json` — `package_version` only.
- `acceptance/verify-acceptance.py` — the capture contract below.
- `SHA256SUMS` — regenerated for the changed bytes.

All other package files are byte-identical to 1.0.19, including every AppArmor
profile, `probe.py`, the fixtures, the matrix checks and the runner-facing
tools. The package tree pin is
`3957452a8a32eb4b8316be69b13c73f8362bb396`; `SHA256SUMS` hashes to
`4e301ecd303fd110d1305a7c559553def95a9227fb43c4a97e1c34d00872b742`.

## Capture contract

After each probe pair the 1.0.20 runner writes
`<profile>-audit.jsonl` and a separate `<profile>-audit-meta.json` in the same
root-only evidence directory. Both must be root-owned regular single-link
files with mode `0600`; the audit file must be non-empty and bounded. The
sidecar is created with `O_CREAT|O_EXCL|O_NOFOLLOW`, written once, and
`fsync`ed.

The sidecar contains only:

```text
schema, package_version, profile, boot_id,
since_epoch, until_epoch, captured_ns, journalctl_returncode,
audit_sha256, summary{line_count, journal_record_count,
malformed_line_count, missing_field_count, foreign_boot_count,
denied_record_count, probe_profile_record_count},
complete, reason_codes
```

It never contains raw audit messages, names, peers, PIDs, serials, target
paths, stderr or exception text.

The verifier requires exactly these sidecar keys; extra fields are rejected.
It also rejects `complete: true` with non-empty `reason_codes`. The sidecar's
exact bytes are included in the verifier's evidence digest, so any unproven
acknowledgment request is bound to both the audit bytes and their provenance.

The runner computes the summary with the pinned verifier's own
`audit_capture_summary` and `audit_capture_problems` functions. For a non-empty,
decodable capture that fails content checks, it writes the sidecar before
raising `HOLD`, preserving redacted counters for review. Earlier file, decode
or `journalctl` failures may stop before a sidecar can be written. HOLD codes:

- `audit-capture` — `journalctl` returned nonzero;
- `audit-capture-file` — missing, non-regular, symlinked, wrongly owned/moded,
  multiply linked, empty or oversized capture;
- `audit-capture-encoding` — not valid UTF-8;
- `audit-capture-probe` — the confined probe output needed for the window
  could not be read;
- `audit-capture-meta` — the sidecar could not be written safely;
- `audit-capture-incomplete` — the capture exists but fails the contract.

The verifier takes the sidecar as a required ninth input. It hard-fails
`audit-capture` when the sidecar is missing or malformed, when its schema,
package version, profile, boot, return code, requested window, capture time,
digest or summary does not match the supplied audit bytes and the confined
probe lifetime, when the summary is not exactly reproducible from those bytes,
or when the sidecar is marked incomplete.

The sidecar is only an observable-provenance precondition, not a completeness
proof for the underlying journal. Every required denial still needs its own
unconsumed record with the exact profile label, permitted pid, appropriate
operation, exact target or peer, same boot, and a timestamp inside that call's
own `t0 - EPS_NS .. t1 + EPS_NS` window. Missing records are still failures, not
PASS and not silently "unproven".

## Validation boundary

Source tests prove the contract and its failure modes against synthetic journal
bytes: empty capture, non-JSON lines, missing journal fields, foreign boot,
wrong probe profile, digest mismatch, window mismatch, package-version mismatch,
summary mismatch, missing sidecar, incomplete sidecar, and a valid capture that
still passes every profile. They also prove that the 1.0.20 package differs from
1.0.19 only in the four files above and that the runner passes the sidecar to the
pinned verifier.

They do not prove what a live kernel or journald emits, that the prior 1.0.19
HOLD had any particular cause, or that any real capture contains every event. Gate 2
remains **HOLD** until a separately authorized, exact-pinned 1.0.20 run
completes all four profiles with zero hard failures, zero unproven checks,
confirmed fixture cleanup and empty-state verification. No diagnostic, ACK,
synthetic test or verifier-only invocation is Gate 2 PASS.
