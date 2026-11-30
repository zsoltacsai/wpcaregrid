# Gate 2 post runner and permission stage for package 1.0.24

## Scope and immutability

This adds a side-by-side Gate 2 post runner `1.0.24-post-io-v1` and a side-by-side
root-only permission-normalization stage `1.0.24` for the already-immutable acceptance
package 1.0.24. Both are based on the 1.0.23 versions and are new directories; the
1.0.21, 1.0.22 and 1.0.23 packages, runners, permission stages and docs are byte-unchanged.

The change is source-only. No host, VPS, B16, SSH, root shell, evidence envelope, secret,
database, production or staging access was used. No installation, activation, probe,
acceptance, verifier-only or cleanup run was performed. No push or PR was made.

## Why a new runner

The preserved 1.0.23 evidence exercised two 1.0.24 lower-assurance shapes: a
missing `calibration:child-process_vm_readv` record (its check id appears in `missing_bindings`) with baseline
`errno=0` and a confined denial, and a single `unexplained-denial` whose audit `name` was
the matrix-declared `public-staging-next` lexical symlink resolving to the exact staging
release `public/index.php`. The 1.0.24 verifier accepts those only as
`LOWER_ASSURANCE_AUDIT_COVERAGE` (HOLD, exit 1), never as a strict PASS, relaxed PASS or
Nginx waiver. A fresh, exact-version Gate 2 evaluation therefore needs a runner that can
run the 1.0.24 verifier without mislabelling its result, and the 1.0.2 activation fallback
is not a Gate 2 PASS and must not substitute for one.

## Runner semantics

`deploy/php-fpm-confinement/orchestrators/1.0.24-post-io-v1/` pins package 1.0.24 by commit
tree, `SHA256SUMS`, `binding.json`, matrix, tools and the sender harness path
`/usr/local/libexec/wpcaregrid-php-fpm-harness/1.0.24/fd-sender.py`. It keeps every 1.0.23
preflight, probe, capture, self-repair, relaxed-audit and owner Nginx waiver rule.

### Lower-assurance audit coverage

When the pinned 1.0.24 verifier prints exactly one
`LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE` line plus a matching `AGGREGATE_CAUSE` line and
exits 1, the runner:

* records the profile as `status: HOLD` with `failure_code` equal to the verifier's exact
  aggregate cause (`audit-coverage`, `lexical-symlink-binding` or `prior-package-version`)
  and `verifier_rc: 1`;
* records a nested `lower_assurance` object with exactly `status` (`candidate`),
  `aggregate_cause`, sorted `reasons`
  (`ptrace-attribution-unproven`, `lexical-symlink-binding`, `prior-package-version`),
  `missing`, `lexical`, `captured`, `ptrace` (`unproven` | `consistent`),
  `evidence_version`, `ack_required: true` and the SHA-256 of the verifier's printed
  acknowledgment payload;
* writes `<evidence>/<profile>-lower-assurance.json` (root-only `0600`) and refuses to
  report the result if that write fails;
* never supplies `--audit-coverage-ack`, never retries the probe, never reclassifies the
  verdict and never enters the Nginx waiver path; and
* continues to the next independent profile (the profile completed cleanly and every hard
  check passed), then keeps the run `gate_result: HOLD`, `overall_pass: false` and cleanup
  ineligible.

The candidate shape is validated before it is labelled: a wrong return code, a missing or
duplicate candidate/aggregate line, an unknown or duplicate reason, an unknown cause, a
count/state/cause inconsistency, or a missing/duplicate/malformed acknowledgment payload is
**not** a lower-assurance record. Such output keeps the ordinary hard-failure path and is
never upgraded.

### Report additions

The `acceptance-post` report adds `audit_coverage`:

```json
{"status": "none" | "hold",
 "aggregate_causes": ["audit-coverage"],
 "reasons": ["ptrace-attribution-unproven"],
 "profiles": ["wpcaregrid-nginx"]}
```

`status: hold` is set only when at least one profile carries a real `lower_assurance`
record. `gate_result` remains `HOLD`; it never becomes `PASS`,
`PASS_WITH_OWNER_NGINX_WAIVER`, `PASS_RELAXED_AUDIT` or `OWNER_WAIVED_NGINX_AUDIT` for this
shape. The bridge enforces the exact profile status, return code, cause, sorted reason set,
counts, ptrace/lexical consistency, mandatory acknowledgment digest and the top-level
`audit_coverage` consistency; a mislabelled report is rejected rather than passed through.

The preserved Nginx waiver still requires verifier rc=6 with the explicit
`OWNER_WAIVED_NGINX_AUDIT` line and the four host pins; the verifier suppresses it for a
lower-assurance result and so does the runner. The report keeps `owner_nginx_waiver`,
`waived_profiles` and `strict_pass_profiles`.

### Strict Gate 2 is unchanged

A strict Gate 2 PASS still requires a clean fresh exact-pinned four-profile run with zero
hard failures, zero unproven checks and verified fixture cleanup. A lower-assurance result
is lower assurance: it is not a PASS, not a waiver and not cleanup-eligible.

## Permission normalization stage

`deploy/php-fpm-confinement/permission-normalize/1.0.24/` is the same bounded, idempotent,
mode-bits-only repair as 1.0.21/1.0.23, re-pinned to the 1.0.24 package and the
`1.0.24-post-io-v1` runner. It is pinned in `pins.json` to the 1.0.24 `binding.json`, exact
Git file modes, content SHA-256 values, package tree `ba9968b3…3cf70` and runner tree. It
verifies both trees completely before the first `chmod`, then rechecks the Git tree and
`SHA256SUMS` before writing a root-only `0600` report. It never changes content,
ownership, group, type or link count.

## Pins

```text
package tree      ba9968b3b545a4fe8893d675bb771b8400d3cf70
package SHA256SUMS d55825ffbf16b5b5c17dc96536553bbbc1b22d58848687048c85fcc3ceb059ab
binding           74329c87b894bce800caab8fab3cd3664fac1986d94ce13e82cb5d16d624ec37
matrix            1338a107ac42abeec52bd051af80f0ab1de2c68e8fb0418a35cc4b61d1bd30ac
verifier          eec30ff22f1745cff0675dd4108eff681d579cf459e75c0f3b57486d31e67710
runner tree       6e375d4b79c4d7f145d2460005ad721db4314af6
runner SHA256SUMS ba91f61079e7b2973062b022ce5c0590c3902c5d30f931fd3a57591a6ac289c5
acceptance-post.py af16318ac05067e646a668fe672ae724aa5b62fcd94fa9fb84eeb3d1798aa735
one_shot_bridge.py 48cd2cdc3b816738648757bd59b52c7693038d8aa37f1b7a68835132099c9efc
permission stage SHA256SUMS ff8481800afc26072f75f7d9376f900f32c6aea82e3aabedef0a7b06f1773e14
```

The runner bundle is commit-pinned; record the exact commit SHA, artifact tree,
`SHA256SUMS` digest and separate `one_shot_bridge.py` digest in preflight evidence. Never
run a mutable `/tmp` copy.

## Validation boundary

The offline suites prove the side-by-side copy, 1.0.21–1.0.23 byte immutability, exact
package/runner/stage pins, the lower-assurance parser and its adversarial near misses, the
HOLD/never-cleanup rule, collect-all continuation, the report and bridge schemas for both
the lower-assurance and preserved waiver shapes, and the permission stage's bounded repair
and refusals. They do not prove that a live kernel emits the lexical name, that the host
journal retains the calibration record, that the host fingerprint matches at run time, or
that a live 1.0.24 run passes. A live run remains an explicitly authorized operation
outside this change.


## Follow-up — verifier acknowledgment parsing regression

The 1.0.24 runner parser accepts the verifier’s canonical hyphenated kernel boot UUID (as well as normalized 32-hex form) and all verifier-emitted identifier characters, including `/` in peer IDs such as `peer:production:2101:cwd/`. A regression test runs the pinned verifier over synthetic evidence with lexical binding and a missing peer `cwd/` audit record, then parses its actual stdout/stderr through the runner. The Nginx waiver parser is covered for the same UUID and slash-bearing identifiers. The runner/bridge integrity suite now has 33 tests.
