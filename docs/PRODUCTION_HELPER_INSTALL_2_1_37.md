# Production helper 2.1.37 — owner-profile acceptance and a runnable build host

Successor of 2.1.36 (not installed on the host; production still runs 2.1.35). Everything in
`docs/PRODUCTION_HELPER_INSTALL_2_1_36.md` (application updates without DDL, journal-aware preflight) applies unchanged.
Predecessors 2.1.35/2.1.36 and companion 1.0.3 are preserved; companion 1.0.4 binds this helper.

## Why

Measured after the owner activation of release `e905ce68`: helper 2.1.35 `preflight` returned
`HOLD phase_b_receipt_acceptance_reverification_failed`. Exactly one fixed acceptance probe differs by design: anonymous
`/owner` answers `302 → https://wpcaregrid.com/owner/login` under `production_owner`, while the marketing-only table expects 404.
Every other probe (`/login`, `/operator`, `/account`, `/register`, `/checkout`, `/api…`, `/stripe/webhook`,
`/staff/activate/synthetic-token`) is still 404 and remains in the table.

## Change

`_acceptance_table(profile)` returns the fixed table; only when the protected shared `.env` (root-owned, 0640) contains exactly one
`MARKETING_RELEASE_PROFILE=production_owner` does `/owner` expect **302 with `Location` exactly `/owner/login` (absolute or relative to the
pinned host)**. A 200, a 404, another redirect target, a duplicate/other/unreadable value or a test profile keeps the strict marketing-only table.
The env file must follow a canonical grammar (every non-comment line `NAME=value`, each value either unquoted or wholly wrapped in one quote pair (no escapes, inner quotes or control bytes), no BOM/`export`/indentation, exactly one profile line without quotes); anything else keeps the strict table. Exactly one `Location` header is required. Receipts record the table that was actually applied. The live profile and owner/database identity are still verified separately
(`_verify_marketing_environment`). Bootstrap acceptance (first installation) is unchanged.

## Build host

The VPS CPU lacks AVX/AVX2, so the controller's `npm run build` died with SIGILL. See `deploy/build-host/README.md`: a root-owned
`/usr/local/bin/node` wrapper runs the real node under `qemu-user` only on such CPUs. The controller still compares the generated
bytes with the committed `public/build` tree.

## Status

Source and synthetic tests only (`production-helper-2-1-37-owner-acceptance-test.py`, wrapper test, the 2.1.36 suites rebased to 2.1.37).
Not installed. A confined host run, independent review and installation are pending.
