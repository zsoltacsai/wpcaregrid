# Production activation fallback — installer 1.0.0, 1.0.1 and 1.0.2

## Versioned successor 1.0.2

Installer `1.0.2` is the reviewed successor to `1.0.1`. It keeps the same 1.0.24 package
pins, host fingerprint, ack payload and activation-only receipt shape, and narrows the
report contract:

* the only supported aggregate causes are the exact pinned-verifier causes
  `audit-coverage`, `lexical-symlink-binding` and `prior-package-version`;
* the report must be a `HOLD` whose top-level cause matches at least one `HOLD` profile,
  and every `HOLD` profile cause must be one of those three; relaxed/waiver/unknown/PASS
  shapes are refused rather than reinterpreted;
* a multi-profile preserved 1.0.23 report may contain legacy `PASS`/`none` items. The
  installer accepts them only after the 1.0.24 verifier re-evaluates that predecessor
  evidence as lower-assurance `prior-package-version` (alone or with `audit-coverage` /
  `lexical-symlink-binding`). The legacy status is never copied into the receipt and never
  treated as a strict PASS;
* the declared 1.0.23 matrix digest in `PINS.json` is validated against the 1.0.24
  matrix's `prior_evidence` declaration and against the evidence documents. It is
  explicitly a matrix-declared, informational pin because the installer does not read or
  import the 1.0.23 package;
* there is no 1.0.24 Gate 2 runner, so a "preserved 1.0.24 report" cannot exist. Only the
  preserved 1.0.23 report (or an equivalent runner report with the exact 1.0.24 aggregate
  tokens) is supported;
* the lexical-symlink classification assumes the live layout matched the pinned matrix
  `layout.symlinks` declaration at run time; the verifier and installer do not call
  `readlink` on the live host.

The immutable 1.0.1 artifact README still contains the earlier phrase "preserved 1.0.24 post
run". That wording is superseded by this contract; 1.0.1 is intentionally not edited. Use
installer 1.0.2 for the corrected report contract.

The only success outcome remains `DEPLOY_ACTIVATED`; the receipt keeps
`activation_only: true`, `not_gate2_pass: true` and `gate2.gate_result: HOLD`. Details:
[Gate 2 lexical symlink 1.0.24](PHP_FPM_CONFINEMENT_LEXICAL_SYMLINK_1_0_24.md) and
`deploy/php-fpm-confinement/production-activation/1.0.2/README.md`.

## Versioned successor 1.0.1

Installer `1.0.1` is a source-only successor to `1.0.0`. It pins package **1.0.24**
instead of 1.0.23 and additionally consumes the 1.0.24
`LOWER_ASSURANCE_AUDIT_COVERAGE` HOLD. For that shape it requires the exact
`--owner-audit-coverage-ack=<matrix>:<boot>:<phase>:<profile>:<evidence>:<sorted-ids>:<ptrace-state>:<evidence-version>`
payload printed by the pinned 1.0.24 verifier and records its SHA-256 and acknowledged ids
in the receipt. A missing or mismatched payload refuses as `audit-coverage-ack`. The
receipt still says `activation_only: true`, `not_gate2_pass: true`,
`gate2.gate_result: HOLD`, and never a Gate 2 PASS; it additionally records
`ptrace_attribution: unproven` and the lexical-symlink binding count when applicable.
Installer 1.0.0 and package 1.0.23 remain immutable. Details:
[Gate 2 lexical symlink 1.0.24](PHP_FPM_CONFINEMENT_LEXICAL_SYMLINK_1_0_24.md).

The rest of this document describes installer 1.0.0 and remains accurate for its own
pinned artifacts.

## Purpose and boundary

This is the Owner-approved fallback after Gate 2's repeated `audit-coverage` HOLD. It is a
separate, versioned installer — not a new Gate 2 package, not a verifier rewrite, and not a
relaxed acceptance path. It covers the documented **pre-release activation window**:

* GO-13 Stage 4 — fixture-only peer gate, production absent, no real production file or
  secret;
* Stage 5 — start the unrouted production FPM unit in enforce mode;
* Stage 6 — remove the acceptance fixtures.

In that window the intended state is `current -> releases/wpcg-fixture`, exactly 21
fixtures present, and **no** real application release, protected configuration or
production secret. The installer verifies that state, installs the pinned confinement
files, reloads/enforces the pinned AppArmor policies, starts the services, removes the
fixtures and rechecks the final runtime. It does **not** install the WPG application or
claim it is present/running. The receipt says `application.installed: false`,
`application.present: false`, `config.state: not-yet-provisioned`, and points to the
separately authorized application release after Stage 7.

The only success outcome is:

```text
DEPLOY_ACTIVATED
```

The receipt is explicitly `activation_only: true` and `not_gate2_pass: true`. This path
never emits, records or implies `PASS`, `EVIDENCE-CONSISTENT`, `PASS_RELAXED_AUDIT` or
`PASS_WITH_OWNER_NGINX_WAIVER`. A failure is `REFUSED` with a closed code.

The 1.0.18–1.0.23 packages, runners, permission stages, evidence bundles and the existing
Nginx waiver are immutable. The installer does not edit them, rerun their probes, retry
acceptance or fabricate/reclassify audit records.

## Why the app is not installed here

The repository's documented production release path is the separately reviewed
controller/helper flow. It requires its own exact authorized application SHA, production
profile, backups/restore evidence, database/recovery gates and protected configuration.
This confinement installer deliberately does not bypass, reimplement or fabricate that
path. A real app release or production config before Stage 7 is a hard stop, not an
activation success.

## Artifact

```text
deploy/php-fpm-confinement/production-activation/1.0.0/
├── activate-production.py   (root-only entrypoint)
├── PINS.json                (package + host pins)
├── README.md
└── SHA256SUMS
```

The installer is versioned independently. A change to the package, profiles, units or
verifier needs a new installer version; this one never edits the pinned Gate 2 artifacts.

## Inputs

* `--package-dir` — the root-owned, staged 1.0.23 package (tree
  `584aa19216c7506e0bf847449b4a5191c1b6bb6c`, `SHA256SUMS`
  `f0ff7589afc684838e8f6d6358937dfa45d60985d13ccf1e5ecb5a856fb48b5d`).
* `--gate2-report` — the preserved JSON object printed by the pinned one-shot bridge after
  `__WPCG_ONESHOT_REPORT__:`. It must be a genuine `HOLD` whose failing profile is
  `audit-coverage`, with a clean preflight and no waiver/relaxed label.
* `--evidence-envelope` — an existing root:root `0700` directory for the new run evidence,
  repair log and receipt.
* `--route-closure-evidence` — the existing Owner-attested route-closure JSON directly in
  that envelope.
* `--app-release-sha` — optional, only for a post-activation `--verify-only` check of an
  already authorized release.
* `--production-env-file` — existing protected production environment file (default
  `/var/lib/wpcaregrid-deploy/production/shared/.env`). It is metadata-checked only; a real
  config must be `root:33` mode `0640` and its values are never read, printed or logged.
  Absence is expected before Stage 7.
* `--verify-only` — read-only post-activation verification; never repairs or mutates.

The report's `evidence_path` must point at the preserved post-run evidence directory. The
installer re-evaluates that evidence with the **pinned 1.0.23 verifier**; it does not run a
probe.

## Flow (initial pre-release activation)

1. Verify the installer bundle, exact package pins and host fingerprint
   (`stg1.wpcaregrid.com`, machine-id SHA-256
   `23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310`).
2. Require a valid `audit-coverage` HOLD report and evidence from the current boot.
3. Validate every preserved profile with the pinned verifier. Only failures the verifier
   itself classified as audit-gap lines are tolerated; all other failures stop the run.
   Every profile present in the preserved report is checked for unexpected denials and
   required-deny `errno=0`; a profile that never ran is not claimed as runtime-verified.
4. Require the Stage-4 pre-release state: fixture release, no real production file or
   protected config, valid route closure and the exact 21 fixtures.
5. Collect a complete, stable same-UID inventory mapping every UID/GID 33 process and
   service master to a permitted class. Real production paths are forbidden in this stage.
6. Install only exact pinned bytes from `binding.json` into their active paths. Missing
   files are installed; exact bytes with a drifted mode are corrected; content, link,
   ownership or type drift is never overwritten and stops the run. A mid-install failure
   rolls back that transaction.
7. Reload every pinned profile from the exact installed bytes even if the name is already
   enforce-loaded, then verify enforce state. A partial load failure unloads only newly
   loaded profiles. Reload systemd, enable production FPM persistently, restart production
   FPM and Nginx, and check every return code.
8. Re-run the same-UID inventory and require production and Nginx to map exactly.
9. Remove the acceptance fixtures with the pinned `fixtures.py`, verify an empty set, the
   absent sibling canary socket and unchanged parent directories.
10. After cleanup, recheck service health, production FPM enabled/persistent state, exact
    attachment, all four enforce states, the same-UID inventory and the installed file set.
11. Write a root-only `activation-receipt.json` and print `DEPLOY_ACTIVATED`.

## Post-activation behavior

The tool is **one-shot for activation**:

* a second activation run after fixtures are gone is refused as `already-activated`;
* `--verify-only` is accepted only after fixture removal; with fixtures present it refuses
  before managed files, profiles, services or fixtures are changed. It writes a separate
  verification/refusal evidence record;
* it never repairs post-activation pin/mode drift; content/owner/link/type drift HOLDs;
* application bug fixes and new releases use the documented production release controller
  after Stage 7.

A post-activation `--verify-only` may observe a later authorized release/config. A real
release must be a 40-hex directory with the required application files; a real env file
must be `root:33` mode `0640`. The receipt still records `installed: false` — this tool did
not install it.

## Hard stops

| area | examples |
|---|---|
| identity | not root, wrong hostname, wrong machine-id hash, wrong bundle/package pin |
| Stage 4/6 | real application release or real production file before fixture removal; non-fixture production config; fixture set not exact |
| post-activation verify | non-canonical real env, incomplete authorized release, SHA mismatch, attempt to repair drift |
| Gate 2 context | not `HOLD`, any profile report/evidence classification mismatch, no audit-coverage profile, waiver/relaxed label, PASS-shaped report, missing evidence |
| evidence | hard verifier failure, unexpected denial, required-deny errno 0, capture loss, malformed/empty capture, foreign boot, stale boot |
| AppArmor | profile not enforce, reload/load failure, unit/profile mismatch |
| identity map | incomplete/unstable inventory, unmapped UID/GID 33 process, wrong unit/label, unexpected production path |
| install | content drift, symlink/hardlink, wrong owner/type/mode, partial-install failure |
| route/fixtures | invalid closure, fixture set not exact, cleanup leftovers, canary socket present |
| services | daemon-reload/enable/restart return-code failure, production FPM not enabled, FPM/Nginx not active after restart |

A refusal before cleanup leaves the fixtures in place for diagnosis; a cleanup failure is
reported as REFUSED, never as activated.

## Repair and rollback

Initial activation may install missing pinned files or correct mode-only drift and records
those repairs in `activation-repairs.json`. After activation the tool does not repair.
Content/owner/type drift is never overwritten.

An install failure rolls back the files it created and restores the modes it changed. A
partial profile load unloads only the profiles newly loaded by this run. If a service has
already been restarted with the new files, the installer does not remove files or unload
profiles that the running service may be using; the refusal records
`rollback: deferred-services-touched`, the attempted/failed units and a later authorized
release/repair can recover safely.

## Exit codes

| code | outcome |
|---|---|
| 0 | `DEPLOY_ACTIVATED` |
| 1 | `REFUSED` (closed failure code) |
| 2 | unexpected internal failure, reported as `REFUSED`/`unhandled` |

## Validation boundary

Offline tests prove the activation-only receipt shape, forbidden-label absence, fixture-only
pre-release window, Stage-4 refusal of a real app/file, absent pre-release env and canonical
`root:33 0640` env metadata, every pinned policy reload, persistent FPM enable, post-cleanup
runtime recheck, partial file/profile rollback, service return-code handling, one-shot /
`--verify-only` semantics (including refusal while fixtures remain), evidence/report
classification consistency, pin integrity and that no success receipt can be shaped like a
Gate PASS. They do not prove kernel enforcement, journal retention, the live host
fingerprint, a real application release or a successful live activation. Those remain
host-run facts and must be recorded by the operator.

## Operational prerequisites

* Root console on `stg1.wpcaregrid.com`, with the approved 1.0.23 package staged
  root:root and the preserved 1.0.23 post evidence/report available.
* An existing root:root `0700` evidence envelope containing the route-closure attestation.
* The documented Stage-4 fixture state: `current -> releases/wpcg-fixture`, exact 21
  fixtures present, no real production release file/config/secret.
* The pinned profiles and units ready to load; production FPM currently disabled is
  expected and is enabled by this installer.
* After activation, application release/config provisioning is the separately authorized
  release stage; this installer does not perform or bypass it.
