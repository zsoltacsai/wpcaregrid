# One-run post-acceptance diagnostic

1.0.16-post-evidence.py is a diagnostic-only reader for the single
b726ce partial post run recorded in the script constants. It does not run
acceptance, the verifier, a probe, or cleanup. Its output always labels the
acceptance verdict NOT_RUN and fixture cleanup NOT_RUN.

The helper verifies the exact 1.0.16 package file hashes before executing the
pinned verifier module, and only calls the verifier's parse_audit,
expected_checks, and window_hit helpers for diagnostic correlation. It does
not call verify(). It reads the pinned inputs and exact run envelope
with dirfds, openat-style relative opens, O_RDONLY|O_NOFOLLOW, bounded sizes,
and owner/mode/link/identity checks on each directory and file component. It emits one
allowlisted, redacted JSON object on stdout. For standard Python tracebacks in the confined
probe stderr, it may add only an allowlisted exception class, frame count, safe basename
classification, function token, and line number; it never emits exception messages, source
lines, or full paths. It accepts standard chained tracebacks with the exact
blank separators emitted by Python and up to two indented source-context lines per frame; malformed intermediate lines and
unsupported multiline ExceptionGroup output remain UNKNOWN. Parse failures carry only an allowlisted
`parse_failure_stage` enum and a bounded `frame_count`, distinguishing missing headers, invalid
encoding, size/frame bounds, and invalid traceback suffixes without echoing input. The
`CHAIN_OR_TRAILING_MISMATCH` case is split into four parser-state substages:
`EXPECTED_SEPARATOR_AFTER_EXCEPTION`, `EXPECTED_CHAIN_MARKER`,
`EXPECTED_SEPARATOR_AFTER_CHAIN_MARKER`, and `EXPECTED_NEXT_TRACEBACK_HEADER`. These identify
only the exact grammar check that failed; they do not identify the underlying runtime cause.
They never include line text, exception messages, paths, partial frame counts, or offsets. It searches the
complete bounded stderr for exact traceback-header lines. No exact header anywhere yields
`NO_EXACT_TRACEBACK_HEADER`. A found header whose suffix does not fully match the strict grammar
yields `FIRST_HEADER_SUFFIX_INVALID` with no partial frame count. A complete valid traceback after a
prefix emits only the redacted summary with `parse_failure_stage=PREFIX_BEFORE_TRACEBACK`. An
exception-summary line matching a known or conventionally named Python exception class before a
later exact header yields `PREFIX_EXCEPTION_SUMMARY_BLOCKED_HEADER`; generic launcher prefixes such
as `ERROR:` remain ordinary discarded prefix text. Malformed suffixes, prefix text, and all raw lines
are never emitted. Detection includes class-only exception lines and does not skip malformed earlier
header candidates. Invalid suffixes may include only these substage enums: `NO_FRAME_AFTER_HEADER`,
`MALFORMED_FRAME_LINE`, `UNEXPECTED_LINE_AFTER_HEADER`, `MISSING_EXCEPTION_SUMMARY`,
`MALFORMED_EXCEPTION_SUMMARY`, `EXPECTED_SEPARATOR_AFTER_EXCEPTION`, `EXPECTED_CHAIN_MARKER`,
`EXPECTED_SEPARATOR_AFTER_CHAIN_MARKER`, `EXPECTED_NEXT_TRACEBACK_HEADER`, `SOURCE_CONTEXT_OVER_BOUND`,
`OVER_FRAME_BOUND`, and `UNSUPPORTED_EXCEPTION_FORMAT`.
It creates no files, directories,
caches, receipts, temporary data, or __pycache__; it uses no network or
subprocesses. Run only as python3 -B after versioned review and CI.

Install the versioned three-file bundle (`1.0.16-post-evidence-watchdog.py`,
`1.0.16-post-evidence.py`, and `bundle-manifest.json`) at
`/usr/local/lib/wpcaregrid/php-fpm-confinement/1.0.16-post-watchdog-2`. Keep
the prior `1.0.16-post` bundle unchanged; each watchdog bundle version uses a
distinct fixed directory and never replaces an earlier immutable install. The bundle
directory must be root-owned mode 0555; each regular file must be root-owned,
mode 0444, and have one hard link. Every parent directory is checked for root
ownership, no group/world write permission, and absence of symlinks. The
manifest pins both source SHA-256 values. Run only the installed entrypoint with
`python3 -B /usr/local/lib/wpcaregrid/php-fpm-confinement/1.0.16-post-watchdog-2/1.0.16-post-evidence-watchdog.py`.
The watchdog reads the bundle with dirfd/O_NOFOLLOW checks and verifies the
manifest before starting a child. It places the exact verified helper bytes in
a sealed anonymous memfd and executes that descriptor, so replacing the
neighboring helper path after validation cannot change the code that runs.
There is no fallback to a checkout or unverified path.

The watchdog starts exactly one helper child in a new process group, passes an inherited progress pipe, and
enforces a 90-second monotonic deadline. The progress pipe accepts only fixed
stage enums. Stdout, stderr, and progress are separately byte-bounded; stderr
is never forwarded. On timeout or malformed/oversized output, the parent sends
TERM then KILL to the private process group and makes bounded wait/reap
attempts. Its timeout JSON is separate from the helper's unchanged success
schema and contains only a valid last stage, a coarse elapsed bucket, and
whether the direct child was reaped. An unconfirmed reap is fail-closed and
must not be retried automatically.

This source must not be run on the host until it has passed versioned review
and exact-head CI and the Owner separately authorizes that diagnostic run. Its
output never replaces the pinned orchestrator or verifier result and cannot
establish acceptance.

## One-run 1.0.20 post-HOLD diagnostic

[`1.0.20-post-v1`](1.0.20-post-v1/README.md) is pinned to the single
Nginx profile run `acceptance-1.0.20-post-20261129T074704Z-213480` and exact
1.0.20 package. It checks the stored audit-capture sidecar and summarizes the
saved verifier output without rerunning acceptance, the verifier, probes or
cleanup. The report is diagnostic only. Exact-head CI and independent review
are required before immutable installation, followed by separate Owner
authorization for this one-time evidence read.

## One-run 1.0.18 post-HOLD audit diagnostic

`1.0.18-post-v1/` is pinned to the existing
`acceptance-1.0.18-post-20261128T204310Z-f4b8d2` run and exact 1.0.18 package.
It emits bounded, redacted audit-dimension summaries for the Nginx profile
only. It never runs acceptance, the verifier, a probe, or cleanup; acceptance
and cleanup remain `NOT_RUN`. Exact-head CI and independent review are required
before immutable installation, followed by separate Owner authorization for
this one read-only evidence read. See the versioned README.

## One-run 1.0.19 post-HOLD diagnostic

`1.0.19-post-v1/` is pinned to the existing Nginx-only run
`acceptance-1.0.19-post-20261128T232243Z-63cdd6` and the exact 1.0.19 package.
It reads only allowlisted evidence from that run and summarizes existing
verifier output and audit bindings without rerunning acceptance, the verifier,
a probe, or cleanup. The report is diagnostic-only; acceptance and cleanup
remain `NOT_RUN`, so it cannot establish Gate 2 PASS. Exact-head CI, independent
review, immutable installation, and separate Owner authorization are required
before the one-time read. See the versioned README for the full pin and
redaction contract.

## One-run v2 I/O diagnostic

`1.0.16-post-v2/` contains a separate diagnostic-only bundle for the existing
run `acceptance-1.0.16-post-20261128T065928Z-c90b29` in envelope
`/root/wpcg-route-attestation-20261128.t1cs092z`. It reads the pinned package
and only the allowlisted Nginx evidence files for that run. It reports probe
JSON identity and matrix-result fields through fixed allowlists, keeps the
probe's `*.stderr` and `*.stderr.systemd-run` summaries separate, and emits
only aggregate audit profile/PID/time-window correlations. Audit data that
cannot be correlated to a confined probe with matching schema, mode, profile,
label, matrix, boot identity, PID, and valid time window is explicitly UNKNOWN;
per-check audit rows are omitted. Diagnostic verifier-window correlation
checks both the probe PID and its reported child PID, and labels that scope
explicitly without changing verifier behavior. The
report always fixes acceptance, verifier, and fixture cleanup to NOT_RUN.

The follow-up traceback summary uses `next_line_category` for the rejected
nonblank line when the separator after an exception summary was expected. Its
line categories are `EXACT_CHAIN_MARKER`, `EXACT_TRACEBACK_HEADER`,
`VALID_EXCEPTION_SUMMARY`, `EXCEPTION_IGNORED_PREFIX`, `FRAME_LIKE_LINE`,
`INDENTED_LINE`, `GENERIC_ERROR_PREFIX`, and `OTHER_NONBLANK`. For invalid
UTF-8 or input beyond the fixed byte bound, the same field instead identifies
the input condition as `MALFORMED_UTF8` or `OVER_BOUND`; no next line is
classified in those cases. On this separator failure only, the parser also
returns the exception class if it is in its fixed class allowlist, otherwise
`OTHER_EXCEPTION`. This identifies the parsed exception summary, not its
message or cause. Every failure keeps `frame_count=0`; no rejected line, path,
message, source line, or arbitrary exception class is emitted.

The immutable three-file bundle is installed side by side at
`/usr/local/lib/wpcaregrid/php-fpm-confinement/1.0.16-post-watchdog-5`, using
`watchdog.py`, `helper.py`, and `bundle-manifest.json`. Do not replace the
existing watchdog-2, watchdog-3, or watchdog-4 installation. Verify the manifest, ownership, modes,
single-link regular files, and directory tree before any installation or use.
The watchdog binds and executes the helper bytes it verified, enforces its
hard deadline and output bounds, and rejects any report whose run id differs
from the exact run above.

This bundle is for one bounded read of already-existing evidence only. It must
not be run before exact-head CI and independent review pass. Do not use it to
retry acceptance, a probe, verifier, or cleanup, and do not alter or create
evidence. The result is diagnostic evidence only and cannot establish Gate 2
acceptance.

## One-run v2 last-frame diagnostic follow-up

The side-by-side `1.0.16-post-watchdog-6` bundle adds one field only for the
existing c90b29 run's `EXPECTED_SEPARATOR_AFTER_EXCEPTION` parse failure:
`last_valid_frame`, containing the basename classification, validated function
token, and line number of the last fully parsed frame preceding the failure.
This is a parser observation, not a causal throw-site claim. Failure reports
still have `frame_count=0`; no raw line, source text, full path, or exception
message is emitted. Other traceback parse paths are unchanged.

The install path is
`/usr/local/lib/wpcaregrid/php-fpm-confinement/1.0.16-post-watchdog-6`, using
the v2 `watchdog.py`, `helper.py`, and `bundle-manifest.json`. Install it
side-by-side only after exact-head review and CI. Preserve watchdog-2 through
watchdog-5 installations. The helper may read only the already-existing
c90b29 evidence once; it must not rerun acceptance, probes, verifier, or
cleanup. Its result remains diagnostic and cannot establish Gate 2 PASS.

## One-run v3 audit-window diagnostic

The side-by-side `1.0.16-post-v3` bundle is pinned to the existing run
`acceptance-1.0.16-post-20261128T113529Z-2267ca` in envelope
`/root/wpcg-gate2-post-io-v3-20261128.dPGRP6`. It adds only a redacted summary
of unconsumed audit rows for the pinned probe profile. Rows are grouped by
fixed process class (`PROBE`, `CHILD`, `OTHER_PID`), relation to the confined
probe window, and an allowlisted operation token (otherwise
`OTHER_OPERATION`). It never emits PID values, target names, peers, audit
serials, raw lines, or exception text. The grouping is diagnostic only and
does not alter audit input or verifier behavior; the acceptance verdict and
fixture cleanup remain `NOT_RUN`.

Install the three-file bundle at
`/usr/local/lib/wpcaregrid/php-fpm-confinement/1.0.16-post-watchdog-7` only
after exact-head CI and independent review. Keep watchdog-2 through watchdog-6
immutable. The helper reads only the exact v3 run and pinned 1.0.16 package,
uses the pinned verifier's parse/correlation helpers without calling
`verify()`, and is not a substitute for a complete acceptance run.

## One-run v4 verifier-output diagnostic

The side-by-side `1.0.16-post-v4` source is pinned to the existing partial run
`acceptance-1.0.16-post-20261128T130846Z-d424f9` in envelope
`/root/wpcg-gate2-post-20261128T130445Z-v4-7q3m`. In addition to the v3
read-only probe and audit summaries, it reads only that run's existing
`wpcaregrid-nginx-verifier.stdout` and `.stderr` files. It summarizes each
`FAIL` using a pinned check identifier (normalizing peer PIDs) and a fixed
reason enum, reports the unproven count and whether the verifier requested an
owner acknowledgment, and never emits acknowledgment IDs/payloads, evidence
digests, verifier detail text, or raw lines. If either file is absent,
malformed, or not bound to the exact run metadata, the result stays UNKNOWN or
INVALID; it does not infer acceptance from the verifier exit code.

The helper verifies the exact 1.0.16 package pins and uses only the pinned
verifier's parsing/check-list/audit-correlation helpers. It never calls
`verify()`, the verifier CLI, acceptance, a probe, or cleanup; the report fixes
`acceptance_verdict=NOT_RUN`, `verifier_executed=false`, and
`fixture_cleanup=NOT_RUN`. Existing verifier output may include hard FAILs
alongside an unproven acknowledgment request, so this diagnostic does not
create or supply an ACK and cannot change the original HOLD.

The verifier-output summary is `PARSED` only when it sees a recognized terminal
marker (`EVIDENCE-CONSISTENT`, a matching `REJECTED: N failure(s)` record, or
one of the exact acknowledgment-HOLD forms from the pinned verifier). The
verifier returns from the acknowledgment gate before it emits `REJECTED`, so
an ACK-HOLD may coexist with parsed hard FAIL records; the summary preserves
both without treating the HOLD as acceptance. Empty, partial, traceback-only,
PASS-lines-only, or otherwise unrecognized output remains
`UNRECOGNIZED_OUTPUT`/UNKNOWN; it is never summarized as zero failures.

Install the new three-file bundle immutably at
`/usr/local/lib/wpcaregrid/php-fpm-confinement/1.0.16-post-watchdog-9` only
after exact-head CI and independent review. Preserve all earlier watchdog
versions. The bundle manifest pins both helper and watchdog; directory and
file ownership, modes, links, hashes, and no-follow reads must pass before a
single bounded invocation. This helper is solely for the one existing v4
partial run and does not authorize host execution by itself. A separate Owner
GO is required for the one-time existing-evidence read.
