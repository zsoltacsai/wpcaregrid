# Gate 2 owner Nginx waiver — package 1.0.23

## Scope and immutability

This is a source-only, side-by-side successor to package 1.0.22 and runner
`1.0.22-post-io-v1`. The 1.0.18–1.0.22 packages, runners, permission stages, evidence
and diagnostic bundles remain immutable and are not reused. No host, VPS, B16, SSH,
root, production, staging or evidence access was used to prepare this change, and no
acceptance, verifier, probe, permission stage or cleanup was run.

## The precise blocker that forced this change

The 1.0.22 relaxed-audit outcome (`RELAXED_AUDIT_CANDIDATE`, rc=4) requires **zero
UNPROVEN checks**:

```text
audit_gap_only = bool(missing_bindings) and not unproven and all(failures are audit-gap)
```

On `stg1.wpcaregrid.com` the Nginx profile always has UNPROVEN checks. Its
`matrix.json` optional targets cannot be reached or are DAC-masked on a
production-only host:

* `/var/www/wpcaregrid-staging-new/...` and `/var/www/wpcaregrid/...` staging/legacy
  routes that do not exist here;
* root-owned `0600` material such as `/etc/letsencrypt/archive/wpcaregrid.com/privkey1.pem`,
  `/etc/ssl/private/canary.pem` and `/var/lib/wpcaregrid-deploy/production/state/...`;
* host-managed TLS/helper directories that may be absent before secret placement.

Every one of those is reported UNPROVEN, never PASS (that is the existing, correct
rule), so `v.unproven` is never empty for Nginx and the 1.0.22 candidate can never be
produced. The observed 1.0.22 run
`acceptance-1.0.22-post-20261129T140708Z-90ef80` matches exactly that: the Nginx
baseline and confined probes returned rc=0, the host preflight was true with no
findings, and the verifier returned rc=1 with the `audit-coverage` aggregate cause.

That means:

* an ordinary strict `PASS` for this profile is **not achievable** without suppressing
  hard safety checks or mislabelling UNPROVEN evidence as PASS — both forbidden;
* a 1.0.22 relaxed result is **structurally unreachable** on this host.

The Owner therefore decided, after manually reviewing the installed Nginx profile and
the host routing (WPG-only public web root, production PHP 8.5 socket, explicit 404
origin routes, no unclassified directives, no unresolved variables, Cloudflare state
unchanged, no load balancer/tunnel), that the reviewed Nginx profile must count as PASS
for this gate on this one server. This document records the resulting **labelled
waiver**, which is not a verifier PASS.

## What the waiver is

`OWNER_NGINX_WAIVER` is a machine-readable annotation with an explicit, evidence-bound
owner acknowledgment. It is applied only when **both** sides agree:

### 1. Evidence side — the pinned verifier

The 1.0.23 verifier prints `OWNER_NGINX_WAIVER_CANDIDATE unproven=<n> missing=<m>
captured=<c>` only if all of the following hold:

| condition | requirement |
|---|---|
| profile | exactly `wpcaregrid-nginx` |
| something to waive | at least one UNPROVEN check (otherwise strict PASS or the 1.0.22 relaxed path applies) |
| failures | **every** failure line is the audit-gap line; any hard failure keeps the candidate false |
| UNPROVEN ids | **all** must be that profile's own declared `optional` checks in `matrix.json` |
| capture | unchanged 1.0.20/1.0.21/1.0.22 provenance, completeness and loss-marker rules |

Because the only allowed failures are audit-gap lines, the following can never be part
of a waiver: identity/phase/run/boot, baseline reachability, confined `errno=0`,
inventory stability, calibration, SCM/fd transfer, `peer-signal errno=0`, unexplained
denials, repeated serials, stale/foreign-boot records, a malformed/empty/unbound capture
sidecar, and any kernel/audit record-loss marker. A non-optional UNPROVEN id (for
example a Yama-masked peer `mem` check) also keeps the candidate false.

The verifier then prints

```text
OWNER_NGINX_WAIVER_REQUIRED=--owner-nginx-waiver=<matrix-sha>:<boot>:<phase>:<profile>:<evidence-sha>:<sorted-waived-ids>
```

The payload binds the matrix digest, boot id, phase, profile, the exact evidence digest
and the exact sorted waived identifiers (optional UNPROVEN ids with their `profile:`
prefix plus missing-binding ids). It cannot be computed before the run and one run's
acknowledgment cannot satisfy another.

### 2. Host side — the pinned runner

The runner applies that acknowledgment automatically **only** when every explicit pin
matches:

| pin | expected value |
|---|---|
| `hostname -f` | `stg1.wpcaregrid.com` |
| SHA-256 of `/etc/machine-id` (exact file bytes, i.e. `sha256sum` output) | `23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310` |
| SHA-256 of `/etc/apparmor.d/wpcaregrid-nginx` | `ca652813bb30b9a43b29e326fb868c9aad547dec40aa38309a0a0905d1731777` |
| loaded profile state in `/sys/kernel/security/apparmor/profiles` | `wpcaregrid-nginx (enforce)` |

A missing, unreadable, unparsable or different observation is a mismatch, never a
default. On mismatch the profile keeps its ordinary status (`HOLD` for rc=1,
`UNPROVEN` for rc=3), cleanup stays blocked, and the gate stays HOLD.

With the pins satisfied the runner re-invokes the **same pinned verifier on the same
preserved evidence** with that exact acknowledgment. The waiver counts only if the
verifier returns **rc=6** and prints `OWNER_NGINX_WAIVER_ACKNOWLEDGMENT=` plus the
`OWNER_WAIVED_NGINX_AUDIT` line, and never if a strict `EVIDENCE-CONSISTENT` line
appears. No probe is retried, no audit record is reclassified and nothing is repaired.

## Machine-readable result

Per profile:

```json
{
  "profile": "wpcaregrid-nginx",
  "status": "OWNER_NGINX_WAIVER",
  "verifier_rc": 6,
  "failure_code": "none",
  "owner_waiver": {
    "code": "OWNER_NGINX_WAIVER",
    "profile": "wpcaregrid-nginx",
    "hostname": "stg1.wpcaregrid.com",
    "machine_id_sha256": "23d9cc…",
    "profile_source_sha256": "ca6528…",
    "loaded_state": "enforce",
    "unproven": 3, "missing": 0, "captured": 0,
    "ack_sha256": "<sha256 of the exact acknowledgment payload>",
    "applied": true,
    "problems": []
  }
}
```

Overall report additions: `gate_result`
(`PASS` | `PASS_WITH_OWNER_NGINX_WAIVER` | `HOLD`), `owner_nginx_waiver`,
`waived_profiles`, `strict_pass_profiles`, with `overall_pass=true` and `rc=0` only for
the two PASS shapes. The decision is also written to
`<evidence>/nginx-owner-waiver.json` (root-only `0600`). The bridge
(`one_shot_bridge.py`) validates the same shape and rejects a waived status without
rc=6/`failure_code: none`, a waiver on any other profile, an annotation that disagrees
with the status, or a plain `PASS` label carrying a waived profile. A valid waiver
annotation is preserved in a later `HOLD` report only when `gate_result == "HOLD"` and
`overall_pass == false`; the report retains the failing profile or cleanup reason.

Cleanup is permitted only when the waived result is `wpcaregrid-nginx` and the other
three profiles are strict verifier `PASS`. An `UNPROVEN` or
`RELAXED_AUDIT_CANDIDATE` result still blocks cleanup, and a hard HOLD still stops the
sequence immediately.

## What is not changed

* Every other profile (`wpcaregrid-php-fpm-production`,
  `wpcaregrid-php-cli-production-build`, `wpcaregrid-php-cli-production-deploy`) has no
  waiver path: 1.0.22 strict/relaxed semantics apply unchanged.
* The 1.0.22 relaxed-audit candidate/acknowledgment path is byte-identical in behavior
  (and only reachable when there are zero UNPROVEN checks).
* The AppArmor policy, units, FPM configuration, probe, fixtures and matrix check set are
  unchanged; 1.0.23 changes only the package version fields, the verifier's waiver
  classification, the runner's host-pinned acknowledgment, the report/bridge schema and
  the pins.
* No policy file is altered. The waiver is an acceptance artifact, not a profile change.

## Package 1.0.23 pins

```text
package tree  584aa19216c7506e0bf847449b4a5191c1b6bb6c
SHA256SUMS    f0ff7589afc684838e8f6d6358937dfa45d60985d13ccf1e5ecb5a856fb48b5d
binding       ee6686b01bca6162fc03b2f2ce42ed48f9025e1e17fee890a7ce92648b1da571
matrix        20fd8e1bacbd665442ef28b563dc3b8fe7090b22e33002ffd72c0a1952cd9181
verifier      77737da4b6ca4bd4052808613e5bf3adcd3740348415e442e82b836891ba917e
```

Runner `1.0.23-post-io-v1`: tree `578fd7fe94c996d1bcf0c5df991d3ead6984924e`,
`SHA256SUMS` `498fca1a64253f1a9bf0373f5594c09499da6a00abd16cff0e9e49534e78edc9`.

Permission stage `permission-normalize/1.0.23/`: `SHA256SUMS`
`6d5499e3cd3a46d16941aee572a47bd870d1604c9fa96356a8c13fab92588deb`.

## Exit codes (1.0.23 verifier)

| code | outcome |
|---|---|
| 0 | strict `PASS` — final line `EVIDENCE-CONSISTENT for this run only` |
| 1 | hard `REJECTED` (may also carry an unconfirmed owner-waiver candidate line) |
| 2 | usage error |
| 3 | unproven-only, owner `--ack-unproven` required (may also carry a candidate line) |
| 4 | `RELAXED_AUDIT_CANDIDATE` — zero UNPROVEN checks only |
| 5 | `PASS_RELAXED_AUDIT` |
| 6 | `OWNER_WAIVED_NGINX_AUDIT` — host-pinned owner waiver confirmed |

## Validation boundary

Offline suites prove: the 1.0.23 package is a side-by-side copy whose only deltas are
the two version fields, the verifier and the checksums; every 1.0.22 suite still passes
and 1.0.22 bytes are unchanged; the strict synthetic PASS still holds for all four
profiles; the 1.0.22 relaxed path is unchanged; the owner-waiver candidate appears only
for the Nginx profile with audit-gap-only failures and optional-only UNPROVEN ids; a
non-optional UNPROVEN id, a hard failure, `errno=0`, an empty capture or a record-loss
marker keeps the candidate false; the exact evidence-bound acknowledgment yields rc=6
and never `EVIDENCE-CONSISTENT`; a mismatched or out-of-place acknowledgment is a hard
failure; the runner refuses without every host pin (hostname, machine-id hash, profile
source hash, enforce state) and without rc=6 plus the explicit waived line; the gate and
cleanup accept exactly one pinned Nginx waiver plus three strict PASS; and the bridge
rejects every mislabelled waiver shape.

They do **not** prove that a live kernel/journal retains the missing audit records, that
the host fingerprint still matches at run time (a mismatch fails closed), or that a live
1.0.23 run will pass. A waived result is lower assurance than a strict PASS and is never
reported as one. Gate 2 strict PASS still requires a clean fresh run with zero hard
failures, zero unproven checks and verified fixture cleanup.
