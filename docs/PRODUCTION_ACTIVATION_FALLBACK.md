# Production activation fallback — installer 1.0.0

## Purpose and boundary

This is the Owner-approved fallback after Gate 2's repeated `audit-coverage` HOLD. It is a
separate, versioned installer — not a new Gate 2 package, not a verifier rewrite, and not a
relaxed acceptance path. It installs and brings up the already-pinned 1.0.23 confinement
stack so operational defects can be fixed on the running system while Gate 2 stays HOLD.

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

## Why a separate path

Gate 2 cannot reach a strict or relaxed PASS on this host because the Nginx profile carries
declared optional targets that are absent or DAC-masked, and the retained journal cannot
prove per-call attribution for every denied call. Suppressing those checks or re-labelling
UNPROVEN evidence would be dishonest. The fallback instead keeps the gap visible as lower
assurance and performs only the checks needed to bring the pinned stack up safely:

* exact pins and installed bytes/modes;
* AppArmor enforce state and unit attachment;
* complete same-UID peer mapping;
* preserved-evidence hard checks;
* route/fixture preconditions and verified cleanup.

It does not claim that the audit-coverage gap disappeared.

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
* `--verify-only` — optional; verify an already activated system without changing files,
  profiles, services or fixtures.

The report's `evidence_path` must point at the preserved post-run evidence directory. The
installer re-evaluates that evidence with the **pinned 1.0.23 verifier**; it does not run a
probe.

## Flow

1. Verify the installer bundle, the exact package pins and the host fingerprint
   (`stg1.wpcaregrid.com`, machine-id SHA-256
   `23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310`).
2. Require a valid `audit-coverage` HOLD report and evidence from the current boot.
3. Validate every preserved profile with the pinned verifier. Only failures the verifier
   itself classified as audit-gap lines are tolerated; all other failures stop the run.
   Every profile present in the preserved report is checked for unexpected denials and
   required-deny `errno=0`; a profile that never ran is not claimed as runtime-verified and
   is listed only in the receipt's `runtime_evidence_profiles`, never as Gate evidence.
4. Validate the route-closure attestation and the exact 21 acceptance fixtures.
5. Require an empty production surface and a complete, stable same-UID inventory mapping
   every UID/GID 33 process and service master to a permitted class.
6. Install only exact pinned bytes from `binding.json` into their active paths. Missing
   files are installed; exact bytes with a drifted mode are corrected; content, link,
   ownership or type drift is never overwritten and stops the run.
7. Load all four profiles in enforce mode, reload systemd, restart production FPM and
   Nginx, and re-prove active state and unit/profile attachment.
8. Re-run the same-UID inventory and require production and Nginx to map exactly.
9. Remove the acceptance fixtures with the pinned `fixtures.py`, verify an empty set, the
   absent sibling canary socket and unchanged parent directories.
10. Write a root-only `activation-receipt.json` and print `DEPLOY_ACTIVATED`.

## Hard stops

| area | examples |
|---|---|
| identity | not root, wrong hostname, wrong machine-id hash, wrong bundle/package pin |
| Gate 2 context | not `HOLD`, no audit-coverage profile, waiver/relaxed label, PASS-shaped report, missing evidence |
| evidence | hard verifier failure, unexpected denial, required-deny errno 0, capture loss, malformed/empty capture, foreign boot, stale boot |
| AppArmor | profile not enforce, load failure, unit/profile mismatch |
| identity map | incomplete/unstable inventory, unmapped UID/GID 33 process, wrong unit/label, non-empty production surface |
| install | content drift, symlink/hardlink, wrong owner/type/mode |
| route/fixtures | invalid closure, fixture set not exact, cleanup leftovers, canary socket present |
| services | production FPM or Nginx not active after restart |

A refusal before cleanup leaves the fixtures in place for diagnosis; a cleanup failure is
reported as REFUSED, never as activated.

## Repair, rollback and re-run

Repairs are bounded to exact pinned bytes and modes and are written to
`activation-repairs.json` in the run evidence. The installer is idempotent:

* a second run with the exact state and fixtures already removed is a no-op
  (`no_op: true`, no repairs, no service restart);
* a re-run with mode drift repairs only the mode;
* a missing pinned file is installed;
* changed content is never overwritten — publish a new versioned installer instead.

An install failure after file mutation rolls back the files it created and restores the
modes it changed. Services it started are stopped and profiles it loaded are unloaded. If a
service has already been restarted with the new files, the installer does not remove files
or unload profiles that the running service is using; the refusal records
`rollback: deferred-services-touched` for the operator and a later verified run can repair
safely. The receipt records the attempt.

## Exit codes

| code | outcome |
|---|---|
| 0 | `DEPLOY_ACTIVATED` |
| 1 | `REFUSED` (closed failure code) |
| 2 | unexpected internal failure, reported as `REFUSED`/`unhandled` |

## Validation boundary

Offline tests prove the activation-only receipt shape, forbidden-label absence, hard-stop
refusals, rollback/cleanup semantics, pin integrity, idempotent mode repair and that no
success receipt can be shaped like a Gate PASS. They do not prove kernel enforcement,
journal retention, the live host fingerprint or a successful live activation. Those remain
host-run facts and must be recorded by the operator.

## Operational prerequisites

* Root console on `stg1.wpcaregrid.com`, with the approved 1.0.23 package staged
  root:root and the preserved 1.0.23 post evidence/report available.
* An existing root:root `0700` evidence envelope containing the route-closure attestation.
* The acceptance fixtures still exactly present (or the system already in the exact
  activated post-cleanup state for a no-op/`--verify-only` run).
* No real production files under the production roots.
* The pinned profiles and units ready to load; no acceptance, probe or cleanup run is
  triggered by this installer.
