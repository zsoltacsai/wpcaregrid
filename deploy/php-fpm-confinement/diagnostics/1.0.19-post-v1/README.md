# One-run 1.0.19 post-HOLD diagnostic

This immutable, read-only bundle is pinned to the existing Nginx-only run
`acceptance-1.0.19-post-20261128T232243Z-63cdd6` in
`/root/wpcg-route-attestation-20261127.KbA7hY`. It reads only that run's
allowlisted evidence files. It does not execute a probe, the acceptance verifier,
fixture cleanup, or any host mutation. Every report hardcodes
`acceptance_verdict=NOT_RUN` and `fixture_cleanup=NOT_RUN`.

The helper pins six exact 1.0.19 package files by digest and Git mode, checks
the `SHA256SUMS` relationships and package version, and imports only the pinned
verifier definitions. It calls `parse_audit`, `expected_checks`,
`check_audit_hit`, and the verifier's small pure predicates; it never calls
`verify()` or `main()`. For the audit summary it follows the verifier's sorted
check order and only invokes the matcher in the branches where the verifier
would invoke it, including the exact-open-before-ptrace child-maps rule. This
is still a diagnostic correlation, not an independent verdict.

Evidence is opened through descriptor-anchored `O_NOFOLLOW` reads with strict
root ownership, mode, link-count, run-time, size, aggregate-size, and pre/post
identity checks. Unallowlisted files are stat-only and their names are hashed.
Reports contain normalized check IDs, fixed reason enums, counts, booleans,
pinned digests, and bounded evidence metadata such as PIDs, nanosecond
timestamps, file sizes, modes, ownership IDs, and modification times. They
never include raw audit records, raw stderr, exception messages, target paths,
peer labels, serials, or ACK payloads. The
report includes both inventory snapshots and whether cleanup/later-profile
artifacts were present, without opening those files.

The package path is
`/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.19` (root:root mode
0755, confirmed during the earlier staging/preflight). Install the three bundle
files side-by-side at
`/usr/local/lib/wpcaregrid/php-fpm-confinement/1.0.19-post-watchdog-1` only
after exact-head CI and independent review pass. The bundle directory must be
root-owned mode 0555; each regular file root-owned mode 0444 and single-link.
Run only the installed watchdog entrypoint with `python3 -B`; do not run a
checkout copy. The watchdog enforces a 90-second deadline, bounded output and
progress channels, process-group termination/reap, a sealed verified helper,
and an exact report schema.

This is a one-time inspection of preserved evidence, not a rerun. It cannot
establish Gate 2 PASS and cannot authorize acceptance, verifier, probe, or
cleanup retries. Keep Gate 2 on HOLD until the underlying failure is resolved
and a separately authorized complete four-profile acceptance run passes.
