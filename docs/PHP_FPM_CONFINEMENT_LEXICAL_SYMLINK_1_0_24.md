# Gate 2 lexical symlink and lower-assurance audit coverage — package 1.0.24

## Scope and immutability

This is a source-only, side-by-side successor to package 1.0.23 and its runner
`1.0.23-post-io-v1`. The 1.0.18–1.0.23 packages, runners, permission stages, evidence and
diagnostic bundles remain immutable and are not reused. No host, VPS, B16, SSH, root,
production, staging, route or evidence access was used to prepare this change. No
acceptance, verifier, probe, permission stage or cleanup was run against real evidence.

The change is deliberately narrow: only the package version fields, the verifier and the
side-by-side copy are new. The AppArmor policy, units, FPM configuration, probe, fixtures
and matrix check set are unchanged. `binding.json` differs only in `package_version`.
`matrix.json` differs in `version` **and** in the added `prior_evidence` declaration
(`1.0.23` plus its exact matrix digest); no check, layout, fixture or role declaration
changed.

## Observed facts (redacted, from the preserved run)

Two shapes were reported from the already-preserved run:

1. `calibration:child-process_vm_readv` was in `missing_bindings`; its unconfined baseline
   succeeded with `errno=0` and its confined call was denied (`EACCES`/`EPERM`).
2. The single `unexplained-denial` was `actor=probe`, `operation=open`,
   `target_class=public-staging-next.lexical`, with the audit `name` field carrying the
   check's declared lexical path. That path is a matrix-declared symlink source and
   resolves to the exact staging-next release `public/index.php` target.

The run also had the usual production-only-host optional UNPROVEN checks. The trial
staging deployment installed on the same host is why the lexical path was reachable at all.

## 1. Declared lexical symlink audit name

AppArmor path mediation records the name the process actually opened. For a check whose
path traverses a matrix-declared symlink, that name can be the check's own lexical path
while the check's pinned target is the resolved path. The 1.0.24 verifier accepts such a
record **only** when all of the following hold:

* the record `name` is exactly the check's own declared lexical path (with only the
  existing finite trailing-slash variants);
* that lexical path traverses at least one source declared in
  `matrix.profiles.<profile>.layout.symlinks`;
* `resolve_matrix_path(<lexical path>, symlinks)` equals the check's exact pinned
  `audit_path` (the same target the probe was required to open);
* the ordinary matcher still binds the record by exact profile label, PID, operation,
  boot id, the call's own time window and single use.

A record that merely resolves to the right target through a *different* declared symlink
route is not accepted; it must be this check's own lexical path. A lexical name that is
undeclared, resolves elsewhere, has the wrong PID/operation/boot/window, is already used by
another check, or is duplicated is not accepted. The verifier never invents, widens or
reclassifies a record.

A lexical binding is reported as `NOTE ... audit=DENIED bound by the check's declared
lexical symlink name` and is lower assurance by itself: it never produces `PASS` or
`EVIDENCE-CONSISTENT` on its own.

### Pinned-layout / live-symlink assumption

The lexical classification trusts the **pinned matrix layout declaration**, not a live
`readlink`. The verifier has only retained evidence and the matrix; it cannot prove that
the live filesystem resolved the path exactly as declared during the preserved run. The
accepted name is therefore an explicit assumption that the live layout matched the pinned
`layout.symlinks` declaration at run time. The exact PID/operation/boot/window/single-use
and pinned-target checks still apply, so a wrong route, target or record remains a hard
failure.

## 2. Missing calibration record

The child `process_vm_readv` calibration is how a Yama/DAC-masked peer result is attributed
to AppArmor. When its exact `DENIED` record is missing, 1.0.23 additionally emitted a hard
`FAIL calibration` line, which made the run ineligible for the relaxed-audit path even
though the probe-level denial was observed.

1.0.24 treats that one case as **lower-assurance audit coverage**, and only when:

* the check id is exactly `calibration:child-process_vm_readv`;
* its unconfined baseline succeeded with `errno=0` (a mapped byte was really read);
* its confined call was denied (`EACCES`/`EPERM`);
* it is in `missing_bindings` (no exact DENIED record binds to it);
* no other hard failure exists (every failure is an audit-gap line).

It then prints
`NOTE calibration: child process_vm_readv calibration has no exact AppArmor DENIED record;
Yama/ptrace attribution is UNPROVEN (audit-coverage only)` and does not add the hard
`FAIL calibration` line. A baseline that did not succeed, a confined call that was not
denied, a missing result, or any other hard failure keeps the existing hard rejection.

## 3. Declared prior evidence

The preserved run's capture provenance names package 1.0.23. The 1.0.24 matrix therefore
declares exactly one predecessor in `prior_evidence: [{package_version: "1.0.23", matrix_sha256: "<1.0.23 matrix>"}]`. Evidence whose
`audit-meta.package_version` names that declared predecessor is re-evaluated, but **always**
as lower-assurance audit coverage: it can never be a strict PASS or `EVIDENCE-CONSISTENT`
under 1.0.24. The acknowledgment also binds the evidence package version. Any other
package version remains a hard capture failure. This is how activation fallback 1.0.1/1.0.2
can consume the already-preserved 1.0.23 evidence without rerunning probes or rewriting its
metadata; the evidence bytes and the 1.0.23 report remain immutable. Installer 1.0.2
additionally accepts a multi-profile preserved 1.0.23 report whose legacy `PASS` items
become lower-assurance `prior-package-version`, never a strict PASS. There is no 1.0.24
Gate 2 runner, so a preserved 1.0.24 report cannot exist.

## What is never relaxed

The following remain hard failures in 1.0.24 and can never become the lower-assurance
HOLD: profile/boot/phase/run identity, baseline reachability, confined `errno=0`,
inventory stability, peer identity, SCM/fd0, `peer-signal errno=0`, unexplained denials,
repeated audit serials, stale/foreign-boot records, malformed/empty/foreign-boot/loss-marker
capture, route closure, fixture pre-match and fixture cleanup. A non-optional UNPROVEN id,
a fabricated lexical path, a wrong PID/operation/window, and a second use of one record all
keep the result closed.

## Machine-readable outcome

The new path is a **HOLD**, never a Gate 2 PASS:

```text
LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE reasons=<...> missing=<n> lexical=<n> ptrace=unproven captured=<n>
AGGREGATE_CAUSE=audit-coverage missing=<n> captured=<n>        # when a record is missing
AGGREGATE_CAUSE=lexical-symlink-binding missing=0 captured=<n> # lexical-only lower assurance
AGGREGATE_CAUSE=prior-package-version missing=0 captured=<n>  # declared predecessor, clean otherwise
AUDIT_COVERAGE_ACK_REQUIRED=--audit-coverage-ack=<matrix-sha>:<boot>:<phase>:<profile>:<evidence-sha>:<sorted-ids>:<ptrace-unproven|ptrace-proven>:<evidence-package-version>
```

The sorted ids are the union of missing bindings, lexical bindings and UNPROVEN ids. The
acknowledgment cannot be computed before the run. With the exact payload the verifier
prints `OWNER_AUDIT_COVERAGE_ACKNOWLEDGMENT=<ids>` and
`OWNER_ACKNOWLEDGED_LOWER_ASSURANCE_AUDIT_COVERAGE ... NOT a Gate 2 PASS and NOT
EVIDENCE-CONSISTENT`, and still exits **1**. A mismatched or out-of-place acknowledgment
is a hard HOLD. The relaxed-audit and Nginx-waiver paths are suppressed for this shape.

The existing exit codes are otherwise unchanged: 0 strict PASS, 1 hard REJECTED or this
lower-assurance HOLD, 2 usage, 3 unproven-only, 4 relaxed-audit candidate, 5 relaxed-audit
PASS, 6 owner Nginx waiver.

## Activation-only fallback 1.0.1 / 1.0.2

`deploy/php-fpm-confinement/production-activation/1.0.1/` is the versioned successor to
installer 1.0.0. It pins package 1.0.24 and the host fingerprint, requires a genuine
`HOLD` report, and re-evaluates the preserved evidence with the pinned 1.0.24 verifier.
Installer `1.0.2` is the reviewed successor that narrows the report contract to the three
exact pinned-verifier causes (`audit-coverage`, `lexical-symlink-binding`,
`prior-package-version`) and safely re-evaluates multi-profile preserved 1.0.23 reports
whose legacy `PASS` items become lower-assurance `prior-package-version` — never a strict
`PASS`. When the verdict is `LOWER_ASSURANCE_AUDIT_COVERAGE`, the installer requires the
exact `--owner-audit-coverage-ack` payload (repeatable once per profile) and records its
SHA-256 and acknowledged ids in the receipt. A missing or mismatched payload refuses as
`audit-coverage-ack`.

There is no 1.0.24 Gate 2 runner; a "preserved 1.0.24 report" cannot exist. The supported
report is the preserved 1.0.23 post report (or an equivalent runner report that emits the
exact 1.0.24 aggregate tokens). See the installer 1.0.2 README for the narrowed contract.
The 1.0.24 matrix's predecessor pin is matrix-declared and informational: installer 1.0.2
validates that the bundle pin and the evidence digests agree with it, but does not read or
import the 1.0.23 package.

The only success outcome remains `DEPLOY_ACTIVATED`. The receipt keeps
`activation_only: true`, `not_gate2_pass: true`, `gate2.gate_result: HOLD`,
`per_call_apparmor_attribution: not_claimed` and adds `ptrace_attribution: unproven`, the
lexical-binding count and the supported causes when present. Installers 1.0.0/1.0.1 and
package 1.0.23 are untouched.

## Package pins

```text
package tree  ba9968b3b545a4fe8893d675bb771b8400d3cf70
SHA256SUMS    d55825ffbf16b5b5c17dc96536553bbbc1b22d58848687048c85fcc3ceb059ab
binding       74329c87b894bce800caab8fab3cd3664fac1986d94ce13e82cb5d16d624ec37
matrix        1338a107ac42abeec52bd051af80f0ab1de2c68e8fb0418a35cc4b61d1bd30ac
verifier      eec30ff22f1745cff0675dd4108eff681d579cf459e75c0f3b57486d31e67710
```

## Validation boundary

Offline suites prove the side-by-side copy, 1.0.23 immutability, the unchanged strict
synthetic PASS for all four profiles, the unchanged 1.0.23 relaxed path, the declared
lexical binding, the exact PID/operation/boot/window/single-use refusals, the calibration
lower-assurance condition, adversarial near misses, the evidence-bound acknowledgment, and
the installer's refusal/acceptance and non-PASS receipt shape. They do not prove that a
live kernel emits the lexical name, that the host journal retains the calibration record,
that the host fingerprint matches at run time, or that a live 1.0.24 run passes. Gate 2
strict PASS still requires a clean exact-pinned four-profile run with zero hard failures,
zero unproven checks and verified fixture cleanup. A lower-assurance HOLD is never reported
as Gate 2 PASS.
