# Production activation fallback — installer 1.0.0

## Purpose and boundary

This is the Owner-approved fallback after Gate 2's repeated `audit-coverage` HOLD. It is a
separate, versioned installer — not a new Gate 2 package, not a verifier rewrite, and not a
relaxed acceptance path. It installs and brings up the already-pinned 1.0.23 **confinement**
stack so operational defects can be fixed on the running system while Gate 2 stays HOLD.

It does **not** install the WPG application. It requires an application release already
produced by the existing documented production release/controller procedure, plus the
protected production environment file, and verifies their presence and metadata without
reading the environment values. If they are missing or look like the fixture release, the
installer stops with an explicit `app-release-*` precondition. The production
controller/helper path requires its own exact-release authorization, production profile,
database/recovery gates and root-private control state; this confinement installer
deliberately does not bypass or reimplement it.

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
* `--app-release-sha` — optional 40-hex application release SHA. When supplied it must
  equal the `current` release directory name; a fixture/non-SHA release is always refused.
* `--production-env-file` — existing protected production environment file (default
  `/var/lib/wpcaregrid-deploy/production/shared/.env`). Only regular-file/no-symlink/
  `0600`-class metadata is checked; values are never read, printed or logged.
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
4. Verify the existing application release (`current` → 40-hex release under `releases/`,
   required `artisan`, `composer.json`, `public/index.php`, `vendor/autoload.php`) and the
   protected environment-file metadata without reading its contents.
5. Validate the route-closure attestation and the exact 21 acceptance fixtures.
6. Collect a complete, stable same-UID inventory mapping every UID/GID 33 process and
   service master to a permitted class. Real production paths are accepted only under the
   verified release and documented shared/state/log roots; anything else stops.
7. Install only exact pinned bytes from `binding.json` into their active paths. Missing
   files are installed; exact bytes with a drifted mode are corrected; content, link,
   ownership or type drift is never overwritten and stops the run. A mid-install failure
   rolls back that transaction.
8. Reload every pinned profile from the exact installed bytes even if the name is already
   enforce-loaded, then verify enforce state. A partial load failure unloads only newly
   loaded profiles. Reload systemd, enable production FPM persistently, restart production
   FPM and Nginx, and check every return code.
9. Re-run the same-UID inventory and require production and Nginx to map exactly.
10. Remove the acceptance fixtures with the pinned `fixtures.py`, verify an empty set, the
    absent sibling canary socket and unchanged parent directories.
11. After cleanup, recheck service health, production FPM enabled/persistent state, exact
    attachment, all four enforce states, the same-UID inventory and the installed file set.
12. Write a root-only `activation-receipt.json` and print `DEPLOY_ACTIVATED`.

## Hard stops

| area | examples |
|---|---|
| identity | not root, wrong hostname, wrong machine-id hash, wrong bundle/package pin |
| application | missing/fixture/incomplete release, missing/insecure env file, SHA mismatch |
| Gate 2 context | not `HOLD`, no audit-coverage profile, waiver/relaxed label, PASS-shaped report, missing evidence |
| evidence | hard verifier failure, unexpected denial, required-deny errno 0, capture loss, malformed/empty capture, foreign boot, stale boot |
| AppArmor | profile not enforce, reload/load failure, unit/profile mismatch |
| identity map | incomplete/unstable inventory, unmapped UID/GID 33 process, wrong unit/label, unexpected production path |
| install | content drift, symlink/hardlink, wrong owner/type/mode, partial-install failure |
| route/fixtures | invalid closure, fixture set not exact, cleanup leftovers, canary socket present |
| services | daemon-reload/enable/restart return-code failure, production FPM not enabled, FPM/Nginx not active after restart |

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
modes it changed. A partial profile load unloads only the profiles newly loaded by this run.
If a service has already been restarted with the new files, the installer does not remove
files or unload profiles that the running service may be using; the refusal records
`rollback: deferred-services-touched`, the attempted/failed units and a later verified run
can repair safely. The receipt records the attempt.

Every normal activation reloads all four profiles from the exact installed policy bytes,
enables the production FPM unit persistently, and rechecks services, attachment, enforce
state and inventory after fixture cleanup before writing `DEPLOY_ACTIVATED`.

## Exit codes

| code | outcome |
|---|---|
| 0 | `DEPLOY_ACTIVATED` |
| 1 | `REFUSED` (closed failure code) |
| 2 | unexpected internal failure, reported as `REFUSED`/`unhandled` |

## Validation boundary

Offline tests prove the activation-only receipt shape, forbidden-label absence, app
release/env precondition refusals, every pinned policy reload, persistent FPM enable,
post-cleanup runtime recheck, partial file/profile rollback, service return-code handling,
hard-stop refusals, rollback/cleanup semantics, pin integrity, idempotent mode repair and
that no success receipt can be shaped like a Gate PASS. They do not prove kernel
enforcement, journal retention, the live host fingerprint, a real application release or a
successful live activation. Those remain host-run facts and must be recorded by the
operator.

## Operational prerequisites

* Root console on `stg1.wpcaregrid.com`, with the approved 1.0.23 package staged
  root:root and the preserved 1.0.23 post evidence/report available.
* An existing root:root `0700` evidence envelope containing the route-closure attestation.
* An application release already installed by the documented production
  controller/release procedure: `current` → 40-hex release under `releases/`, with
  `artisan`, `composer.json`, `public/index.php`, `vendor/autoload.php`.
* A protected production environment file at the contract path (or `--production-env-file`),
  regular/non-symlink and not group/other-readable. The installer never reads its values.
* The acceptance fixtures still exactly present (or the system already in the exact
  activated post-cleanup state for a no-op/`--verify-only` run).
* No unexpected real production paths outside the verified release, shared config/storage,
  state and production log roots.
* The pinned profiles and units ready to load; no acceptance, probe or cleanup run is
  triggered by this installer.
