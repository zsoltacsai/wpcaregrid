# Gate 2 1.0.21 permission normalization stage

This is a side-by-side, root-only pre-acceptance stage. It runs after the exact
1.0.21 acceptance package and the 1.0.21 post runner bundle are installed and
before the runner's preflight, listeners, derived probe profiles or probes.

It repairs **permission bits only** for the exact Git-pinned package and runner
file/directory set. Both trees are fully checked before the first mode change,
so a content, ownership, type, path-set or parent-chain mismatch leaves both
trees untouched. It never changes content, ownership, group, type or link
count, and it never accepts an unexpected file. A later OS-level chmod or
post-repair failure can leave earlier pinned mode corrections in place, but
the stage writes no success report and the acceptance runner must HOLD.

## Install and use

Install this directory side-by-side, for example at
`/usr/local/libexec/wpcg-gate2-permissions/1.0.21/`, root:root `0755`. Verify its
Git tree and `SHA256SUMS` against the approved commit, then run:

```sh
python3 -B /usr/local/libexec/wpcg-gate2-permissions/1.0.21/normalize-permissions.py \
  --package-dir '<root-owned 1.0.21 package>' \
  --runner-dir '/usr/local/libexec/wpcg-gate2-orchestrators/1.0.21-post-io-v1' \
  --report '<root-owned 0700 envelope>/permission-normalize.json'
```

`--check-only` verifies the exact modes, content, trees and checksums without
writing a report or changing a mode. The stage refuses to start unless it is
root. The report is created exclusively as root:root mode `0600`, single link,
and is never overwritten.

## What is verified before any chmod

For both trees:

- exact file and directory set from `pins.json`, with no missing or extra entry;
- every file is a regular, non-symlink, single-link file; every directory is a
  real, non-symlink directory;
- root ownership (`0:0`);
- each file's SHA-256 equals its pin, and `SHA256SUMS` equals its pin;
- the checked root and every ancestor are real, root-owned directories that are
  not group/world-writable.

Only then are the pinned Git modes applied, through no-follow descriptors with
an identity (`st_dev`, `st_ino`) recheck. Afterwards the stage rescans the tree,
recomputes the Git tree object, re-verifies `SHA256SUMS` and every declared
checksum, and only then writes the report.

## Report

The report contains only:

```text
schema, status, mode_scope, content_changed, ownership_changed,
package{version, tree, sha256sums, files_verified, dirs_verified},
runner{version, tree, sha256sums, files_verified, dirs_verified},
repaired{package[{path, from, to}], runner[{path, from, to}]}
```

Repair paths may name pinned files or directories. The `from` value records
all four octal permission digits, including special bits; `to` must be the
exact Git-pinned mode.

`mode_scope` is `mode-bits-only`; `content_changed` and `ownership_changed` are
`false`. The 1.0.21 runner requires this report before preflight and verifies
that the package tree and the runner's current Git tree and `SHA256SUMS` match.
A missing, malformed, stale, wrong-owner/mode/link, extra-field or
content-claiming report is a hard HOLD.

## Safety limits

- Do not run this against a checkout; stage the exact package and runner first.
- Do not add `chown`, `chgrp`, symlink following, recursive wildcard chmod, or a
  content rewrite to make a run pass. A mismatch is a HOLD for review.
- This stage does not install or reload AppArmor policy, units, FPM configuration
  or production configuration, and it does not run acceptance, probes or
  cleanup.
- A partial mode change followed by a post-check refusal is reported as a
  refusal; no acceptance report is written and the run must not continue.
