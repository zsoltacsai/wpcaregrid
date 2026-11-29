# One-run 1.0.20 post-HOLD diagnostic

This immutable, read-only bundle is pinned to the Nginx-only run
`acceptance-1.0.20-post-20261129T074704Z-213480` in
`/root/wpcg-route-attestation-20261127.KbA7hY`. It reads only that run's
allowlisted evidence files, including the `wpcaregrid-nginx-audit-meta.json`
capture-provenance sidecar. It does not execute a probe, acceptance verifier,
fixture cleanup, or any host mutation. Every report hardcodes
`acceptance_verdict=NOT_RUN` and `fixture_cleanup=NOT_RUN`.

The helper pins six exact 1.0.20 package files by digest and Git mode, verifies
their `SHA256SUMS` relationships and package version, and imports only the
pinned verifier definitions. It calls the pinned parser, check matcher and
capture-envelope validator, but never calls `verify()` or `main()`. Its
`verifier_diagnostic` summarizes the verifier's already-preserved stdout and
stderr; `audit_capture_diagnostic` independently rechecks only the redacted
capture envelope against the saved audit bytes and probe lifetime. Neither is
an acceptance verdict. `ENVELOPE_VALID` means only that this sidecar matches
the pinned capture contract; it does not show that the verifier reached that
check or that any profile passed.

Evidence is opened through descriptor-anchored `O_NOFOLLOW` reads with strict
root ownership, mode, link-count, run-time, size, aggregate-size and pre/post
identity checks. Unallowlisted files are stat-only and their names are hashed.
The report contains normalized check IDs, fixed reason enums, counts,
booleans, pinned digests and bounded file metadata. It never emits raw audit
records, verifier output, exception messages, target paths, peer labels,
serials or acknowledgment payloads.

The package path is
`/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.20` (root:root mode
0755). Install the three runtime bundle files side-by-side at
`/usr/local/lib/wpcaregrid/php-fpm-confinement/1.0.20-post-watchdog-1` only
after exact-head CI and independent review pass. The bundle directory must be
root-owned mode 0555; each regular file root-owned mode 0444 and single-link.
Run only the installed watchdog entrypoint with `python3 -B`; do not run a
checkout copy. The watchdog enforces a 90-second deadline, bounded output and
progress channels, process-group termination/reap, a sealed verified helper,
and an exact report schema.

This is a one-time inspection of preserved evidence, not a rerun. It cannot
establish Gate 2 PASS or authorize acceptance, verifier, probe or cleanup
retries. Gate 2 remains HOLD until a separately authorized complete four-profile
acceptance run passes with zero hard failures and zero unproven checks and the
runner verifies successful fixture cleanup and an empty fixture state.
