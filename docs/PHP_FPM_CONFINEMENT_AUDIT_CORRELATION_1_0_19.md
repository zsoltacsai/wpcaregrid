# Gate 2 audit correlation — package 1.0.19

## Scope

This side-by-side package is a source-level correction for the audit matcher
hazard found in the Nginx profile of the existing 1.0.18 run. The 1.0.18
package, its evidence and its diagnostic bundle remain immutable. No host
policy or runtime change is included here.

The 1.0.18 matcher checked the generic `ptrace peer=<probe-profile>` record
before checking the exact `/proc/<child>/maps` open record for
`calibration:child-maps`. `process_vm_readv` and `ptrace` can both generate the
generic peer tuple. The verifier consumes each record once, while each call's
matching window includes a 5 ms margin on both sides. Adjacent calls could
therefore overlap and the maps check could consume a record belonging to a
later calibration operation.

Package 1.0.19 makes two narrow changes:

1. `calibration:child-maps` prefers an exact open of `/proc/<child>/maps` and
   uses the generic ptrace peer match only as a fallback.
2. The probe sleeps 12 ms after each measured call. This leaves a nominal 2 ms
   separation between adjacent windows expanded by ±5 ms. The sleep is outside
   each result's measured `t0`/`t1` interval.

The regression suite proves record priority with two overlapping synthetic
records and checks that a later check can still consume the ptrace record. It
also asserts that `timed()` inserts the fixed gap after each result is recorded.
The AppArmor profiles, service configuration and fixture definitions are
unchanged from 1.0.18. Apart from the package/matrix version metadata and
checksum manifest, the remaining package files are byte-identical to 1.0.18.
The verifier's hard-denial, calibration, SCM,
unproven and cleanup requirements are not relaxed.

## Validation boundary

These source and CI tests do not prove how the live kernel emits every
`/proc`, SCM or AppArmor audit record. They do not establish that the prior 36
failure lines had 36 distinct causes, or that the matcher/timing correction
resolves all failures. The prior 1.0.18 evidence was a hard rejection in the
Nginx profile; later profiles did not run. Gate 2 remains **HOLD** until a
separately authorized, exact-pinned 1.0.19 run completes all four profiles,
reports zero unproven checks and hard failures, and confirms fixture cleanup
and empty-state verification.

Do not reuse the 1.0.18 evidence for acceptance. Do not treat a diagnostic,
single-profile preflight, ACK, synthetic test or verifier-only invocation as
Gate 2 PASS. The 1.0.18 policy remains installed and unchanged until a reviewed
rollout plan explicitly authorizes another policy action.
