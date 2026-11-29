# Production activation installer 1.0.0 (activation-only fallback)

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

## What it does

The default run is a bounded state machine:

1. Verifies its own bundle pin, the exact 1.0.23 package pins (tree, `SHA256SUMS`,
   `binding.json`, matrix, tools) and the host fingerprint.
2. Requires the preserved Gate 2 post report to be a genuine `HOLD` caused by
   `audit-coverage`, with a valid preflight and no waiver/relaxed label. A report that
   looks like a Gate PASS is refused.
3. Re-evaluates the preserved evidence with the **pinned 1.0.23 verifier** (no probe is
   run, no audit record is created). Failures the verifier itself classifies as
   audit-gap lines are recorded as lower assurance; every other failure (including an
   unexpected denial or a required-deny `errno=0`) is a hard stop. Capture loss,
   malformed/empty capture, foreign-boot records and a foreign/stale boot id are hard
   stops. Only profiles present in the preserved report are re-evaluated; a profile that
   never ran is not claimed as runtime-verified.
4. Validates the route-closure attestation and the exact 21 acceptance fixtures.
5. Collects a stable same-UID inventory and proves every UID/GID 33 process and service
   master maps to a permitted class. Real production files must be absent.
6. Installs only the exact pinned bytes from `binding.json` into their active paths.
   Missing files are installed; exact bytes with a drifted mode are corrected; different
   content, links, ownership or type is never overwritten and stops the run. Repairs are
   idempotent and written to the evidence directory.
7. Loads all four pinned profiles in **enforce** mode, reloads systemd, restarts the
   production FPM and Nginx units, and re-proves active state, unit/profile attachment
   and the same-UID peer identity.
8. Removes the acceptance fixtures with the pinned `fixtures.py`, verifies the set is
   empty, the sibling canary socket is absent and the parent directories are unchanged.
9. Writes a root-only `activation-receipt.json` and prints `DEPLOY_ACTIVATED`.

It does **not**:

* run or retry Gate 2 probes/acceptance;
* fabricate, reclassify or retry audit records;
* claim per-call AppArmor attribution for the audit-coverage gap;
* provision production secrets, a release or a database;
* open the public route;
* convert a profile result into a Gate PASS.

## Usage

Run as root from the approved, root-owned artifact directory after the package and the
Gate 2 evidence are staged:

```sh
set -euo pipefail
umask 077
DEST='/usr/local/libexec/wpcg-production-activation/1.0.0'
EVIDENCE='/root/<existing-root-only-0700-envelope>'
PORTAL='/root/<existing-root-only-0700-envelope>'   # also holds route-closure.json

test "$(stat -c '%u:%g:%a' "$DEST")" = '0:0:755'
test "$(stat -c '%u:%g:%a' "$DEST/activate-production.py")" = '0:0:755'
(cd "$DEST" && sha256sum -c --strict SHA256SUMS)

python3 -B "$DEST/activate-production.py" \
  --package-dir '/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.23' \
  --gate2-report "$EVIDENCE/gate2-post-report.json" \
  --evidence-envelope "$EVIDENCE" \
  --route-closure-evidence "$PORTAL/route-closure.json"
```

`--gate2-report` is the JSON object the pinned one-shot bridge printed after
`__WPCG_ONESHOT_REPORT__:`. It must describe the preserved 1.0.23 post run whose
`failure_code` is `audit-coverage`. `--route-closure-evidence` is the existing
Owner-attested closure record, located directly inside the evidence envelope.

### Re-run / repair

The same version can be re-run on the running system:

* exact bytes and modes already present are no-ops;
* mode drift is repaired and logged;
* missing pinned files are installed and logged;
* wrong content/link/owner/type is a hard stop (install a new versioned artifact instead
  of overwriting a changed file);
* after a successful activation the fixtures are gone, so a re-run verifies the active
  state and returns `DEPLOY_ACTIVATED` with `no_op: true` without touching services,
  profiles or fixtures.

`--verify-only` never changes files, profiles, services or fixtures. It verifies an
already activated system and writes a fresh `DEPLOY_ACTIVATED` receipt. It requires the
fixtures to be absent (post-cleanup state).

## Hard stops

Any of these produces `REFUSED` and no success receipt:

| area | examples |
|---|---|
| identity | not root, wrong hostname, wrong machine-id hash, wrong bundle/package pin |
| Gate 2 context | report is not `HOLD`, no `audit-coverage` profile, waiver/relaxed label, PASS-shaped report, missing evidence |
| evidence | hard verifier failure (not an audit-gap line), capture loss marker, malformed/empty capture, foreign boot, stale boot |
| AppArmor | profile not loaded in enforce, load failure, unit/profile mismatch |
| identity map | incomplete/unstable inventory, unmapped UID/GID 33 process, wrong unit/label, production surface not empty |
| install | content drift, symlink/hardlink, wrong owner/type/mode on a pinned file |
| route/fixtures | invalid closure attestation, fixture set not exact, cleanup left files, canary socket present |
| services | production FPM or Nginx not active after restart |

## Pins and immutability

`PINS.json` carries the exact 1.0.23 package pins and the host fingerprint. The package
and runner directories `1.0.18`–`1.0.23` are byte-unchanged by this artifact. A change to
the package, profile, unit or verifier requires a new installer version; this installer
never edits or reinterprets the pinned Gate 2 artifacts.

## Validation boundary

Offline tests prove: the activation-only receipt shape and forbidden-label absence; the
hard-stop refusals above; idempotent mode-only repair and transactional rollback; pin
integrity; and that a success receipt cannot be shaped like a Gate PASS. They do not
prove live kernel enforcement, journal retention, the current host fingerprint or a
successful live activation. Those remain separate host-run facts.
