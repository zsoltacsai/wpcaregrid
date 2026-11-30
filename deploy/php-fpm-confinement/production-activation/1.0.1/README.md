# Production activation installer 1.0.1 (activation-only fallback)

This is a separate, versioned installer for the Owner-approved fallback after a Gate 2
`audit-coverage` HOLD. It is **not** the Gate 2 acceptance runner and it never emits
`PASS`, `EVIDENCE-CONSISTENT`, `PASS_RELAXED_AUDIT` or
`PASS_WITH_OWNER_NGINX_WAIVER`. The only success outcome it can produce is:

```text
DEPLOY_ACTIVATED
```

The receipt records `activation_only: true` and `not_gate2_pass: true`. A failed run is
`REFUSED` with a closed code; a refusal is never reported as a relaxed or conditional
Gate pass.

## Why this exists

Gate 2 remains HOLD on the audit-coverage gap: denied calls were observed, but the host
journal did not retain a complete per-call record set. The 1.0.18–1.0.23 packages,
runners, evidence bundles and the existing Nginx waiver are immutable and are not
modified or reused as acceptance evidence here. This installer exists so the pinned
production stack can be installed, brought up and repaired on the running system while
that gap stays visible and explicitly lower assurance.

## Scope

This installer covers the documented **pre-release activation window**: GO-13 Stage 4
(fixture-only peer gate), Stage 5 (unrouted production FPM) and Stage 6 (fixture removal).
In that window the intended state is:

* `/var/www/wpcaregrid-production/current` → `releases/wpcg-fixture`;
* no real production release file and no protected production config/secret;
* the exact 21 acceptance fixtures present.

The installer installs only the pinned confinement profiles, units and runtime files. It
does **not** install the WPG application, provision protected configuration, open the
route, or claim the app is present/running. The receipt records
`application.installed: false`, `application.present: false`,
`config.state: not-yet-provisioned`, and points to the separately authorized application
release after Stage 7.

A real application release, a real production file, or non-fixture production config
before fixture removal is a Stage-4 hard stop. After activation, `--verify-only` may
observe a later authorized release/config; if config exists it must match the canonical
contract (`root:33` mode `0640`) and its contents are **never read**, printed or logged.
If the application release/config is absent, that is the expected pre-release state, not a
claim that the app is installed or running. The separate production controller/release
runbook remains responsible for the exact authorized application SHA, backups/restore
evidence and protected configuration; this installer does not bypass or fabricate them.

## What it does

The default run is a bounded state machine:

1. Verifies its own bundle pin, the exact 1.0.24 package pins (tree, `SHA256SUMS`,
   `binding.json`, matrix, tools) and the host fingerprint.
2. Requires the preserved Gate 2 post report to be a genuine `HOLD` caused by
   `audit-coverage`, with a valid preflight and no waiver/relaxed label. A report that
   looks like a Gate PASS is refused.
3. Re-evaluates the preserved evidence with the **pinned 1.0.24 verifier** (no probe is
   run, no audit record is created). Failures the verifier itself classifies as
   audit-gap lines are recorded as lower assurance; every other failure (including an
   unexpected denial or a required-deny `errno=0`) is a hard stop. Capture loss,
   malformed/empty capture, foreign-boot records and a foreign/stale boot id are hard
   stops. Only profiles present in the preserved report are re-evaluated; a profile that
   never ran is not claimed as runtime-verified.
   A 1.0.24 `LOWER_ASSURANCE_AUDIT_COVERAGE` verdict (a matrix-declared lexical symlink
   binding and/or a missing calibration record whose baseline succeeded and whose confined
   call was denied) requires the exact `--owner-audit-coverage-ack` printed by that pinned
   verifier. The acknowledgment is bound to the matrix, boot, phase, profile, evidence
   digest and sorted identifiers; a missing or mismatched acknowledgment refuses with
   `audit-coverage-ack`. A matching acknowledgment is recorded in the receipt as a HOLD
   annotation. It never becomes a Gate 2 PASS, `EVIDENCE-CONSISTENT`, a relaxed PASS or an
   Nginx waiver, and the receipt's `ptrace_attribution` remains `unproven` when the
   calibration record is absent.
4. Confirms the Stage-4 pre-release state: fixture release, no real production release
   file/config, valid route-closure attestation and the exact 21 acceptance fixtures.
   A real release/file/config before fixture removal is a hard stop.
5. Collects a stable same-UID inventory and proves every UID/GID 33 process and service
   master maps to a permitted class. In the pre-release window the production surface must
   be free of real paths; post-activation `--verify-only` may allow only the documented
   release/shared/state/log paths.
6. Installs only the exact pinned bytes from `binding.json` into their active paths.
   Missing files are installed; exact bytes with a drifted mode are corrected; different
   content, links, ownership or type is never overwritten and stops the run. These repairs
   happen only during initial activation and are written to the evidence directory. A
   failure mid-install rolls back the files and modes created by that transaction.
7. **Reloads every pinned profile** from the exact installed policy bytes even when the
   profile name is already enforce-loaded, then verifies all four are enforced. A partial
   load failure unloads only the profiles newly loaded by this run. It reloads systemd,
   enables the production FPM unit persistently, restarts production FPM and Nginx, and
   honors every `daemon-reload`/enable/restart return code.
8. Removes the acceptance fixtures with the pinned `fixtures.py`, verifies the set is
   empty, the sibling canary socket is absent and the parent directories are unchanged.
9. **After cleanup**, rechecks service health, the production FPM enabled/persistent
   state, exact unit/profile attachment, all four enforce states, the same-UID inventory
   and the installed file set before writing the receipt.
10. Writes a root-only `activation-receipt.json` and prints `DEPLOY_ACTIVATED`.

After activation the tool is one-shot. A second activation run is refused
(`already-activated`); `--verify-only` performs a read-only recheck. It never repairs pin
or mode drift after activation, and content/owner/type drift always HOLDs. Application
bug fixes and new releases use the documented production release controller after Stage 7.

It does **not**:

* install, copy or deploy the WPG application release;
* create, read or log production secrets or environment values;
* run or retry Gate 2 probes/acceptance;
* fabricate, reclassify or retry audit records;
* claim per-call AppArmor attribution for the audit-coverage gap;
* provision a database, release or environment;
* open the public route;
* convert a profile result into a Gate PASS.

## Usage

Run as root from the approved, root-owned artifact directory after the package and the
Gate 2 evidence are staged:

```sh
set -euo pipefail
umask 077
DEST='/usr/local/libexec/wpcg-production-activation/1.0.1'
EVIDENCE='/root/<existing-root-only-0700-envelope>'
PORTAL='/root/<existing-root-only-0700-envelope>'   # also holds route-closure.json

test "$(stat -c '%u:%g:%a' "$DEST")" = '0:0:755'
test "$(stat -c '%u:%g:%a' "$DEST/activate-production.py")" = '0:0:755'
(cd "$DEST" && sha256sum -c --strict SHA256SUMS)

python3 -B "$DEST/activate-production.py" \
  --package-dir '/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.24' \
  --gate2-report "$EVIDENCE/gate2-post-report.json" \
  --evidence-envelope "$EVIDENCE" \
  --route-closure-evidence "$PORTAL/route-closure.json" \
  --owner-audit-coverage-ack '<exact payload printed by the pinned 1.0.24 verifier>'
```

`--gate2-report` is the JSON object the pinned one-shot bridge printed after
`__WPCG_ONESHOT_REPORT__:`. It must describe the preserved 1.0.24 post run whose
`failure_code` is `audit-coverage`. `--route-closure-evidence` is the existing
Owner-attested closure record, located directly inside the evidence envelope.
`--owner-audit-coverage-ack` is required when the pinned verifier classifies the preserved
evidence as `LOWER_ASSURANCE_AUDIT_COVERAGE`; it is the exact
`--audit-coverage-ack=<matrix>:<boot>:<phase>:<profile>:<evidence>:<ids>:<ptrace-state>:<evidence-version>`
payload printed by that verifier. Repeat the flag once per acknowledged profile. A missing
or mismatched payload refuses as `audit-coverage-ack`; a matching payload is recorded as a
HOLD annotation and never as a Gate 2 result. The 1.0.24 matrix declares exactly one
predecessor (1.0.23); evidence whose capture provenance and matrix digest match that
predecessor is re-evaluated only as lower assurance, never as a strict PASS.
`--app-release-sha` is optional and applies only to a post-activation `--verify-only`
check of an already authorized release. `--production-env-file` defaults to the contract
path; when a real config exists post-activation it must be `root:33` mode `0640`, and its
values are never read or logged.

### Re-run / verification

The tool is **one-shot for activation**:

* a second activation run after fixtures are gone is refused as `already-activated`;
* `--verify-only` is accepted only after fixtures are gone; with fixtures present it
  refuses before installing files, loading profiles, restarting services or removing
  fixtures. It writes only the new verification/refusal evidence and receipt;
* it never repairs post-activation pin/mode drift; content, owner, link or type drift is a
  hard stop;
* application fixes and new releases use the documented production release controller
  after Stage 7, not this installer.

Initial activation may install missing pinned files or correct mode-only drift and records
those repairs; that is not a standing repair path.

## Hard stops

Any of these produces `REFUSED` and no success receipt:

| area | examples |
|---|---|
| identity | not root, wrong hostname, wrong machine-id hash, wrong bundle/package pin |
| Stage 4/6 | real application release or real production file before fixture removal; non-fixture production config; fixture set not exact |
| post-activation verify | non-canonical real env (must be `root:33` `0640`), incomplete authorized release, SHA mismatch, attempt to repair drift |
| Gate 2 context | report is not `HOLD`, profile report/evidence classification mismatch, no `audit-coverage` profile, waiver/relaxed label, PASS-shaped report, missing evidence |
| evidence | hard verifier failure (not an audit-gap line), capture loss marker, malformed/empty capture, foreign boot, stale boot |
| AppArmor | profile not loaded in enforce, reload/load failure, unit/profile mismatch |
| identity map | incomplete/unstable inventory, unmapped UID/GID 33 process, wrong unit/label, unexpected production path |
| install | content drift, symlink/hardlink, wrong owner/type/mode on a pinned file, partial-install failure |
| route/fixtures | invalid closure attestation, fixture set not exact, cleanup left files, canary socket present |
| services | `daemon-reload`/enable/restart return-code failure, production FPM not enabled, production FPM or Nginx not active after restart |

## Pins and immutability

`PINS.json` carries the exact 1.0.24 package pins and the host fingerprint. The package
and runner directories `1.0.18`–`1.0.23` are byte-unchanged by this artifact. A change to
the package, profile, unit or verifier requires a new installer version; this installer
never edits or reinterprets the pinned Gate 2 artifacts.

## Validation boundary

Offline tests prove: the activation-only receipt shape and forbidden-label absence; the
fixture-only pre-release window; Stage-4 refusal of a real app release/file before fixture
removal; absent env pre-release and canonical `root:33 0640` metadata for an existing env;
every pinned policy is reloaded even when already enforce; production FPM is enabled
persistently; post-cleanup health, attachment, enforce and inventory are rechecked; partial
file install and partial profile load roll back; daemon-reload/enable/restart return codes
and partial service mutations are recorded; post-activation rerun is refused and
`--verify-only` is read-only and refused before any managed mutation while fixtures remain;
each profile result must match the pinned verifier's classification; pin integrity; and that
a success receipt cannot be shaped like a Gate PASS. They do not prove live kernel
enforcement, journal retention, the current host fingerprint, a real application release,
or a successful live activation. Those remain separate host-run facts.
