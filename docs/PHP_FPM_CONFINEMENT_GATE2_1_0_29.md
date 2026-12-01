# PHP-FPM confinement 1.0.29 — five-profile Gate 2 acceptance

Package **1.0.29** is a source-only successor to immutable package 1.0.28. Its focused verifier
fix recognizes the two exact, complementary AppArmor ptrace audit records that the kernel emits
for one self-profile denial under a stacked label. It does not relax the ptrace policy or any
cross-profile match. The production FPM Python-execution denial from 1.0.28 remains in place;
profile source headers, matrix and binding are versioned for 1.0.29, while policy rules are
retained.

The 2026-12-01 live 1.0.28 attempt stopped at the Nginx profile with HOLD because the verifier
counted the complementary self-profile ptrace audit record as unexplained. Package 1.0.29 fixes
that attribution defect only. No 1.0.29 package has been installed or accepted, and no 1.0.29
Gate 2 evidence exists. The 1.0.28 attempt's owner waiver did not pass; its exact profile-source
pin does not transfer to 1.0.29. The next run therefore requires a strict five-profile result
unless a separately reviewed, explicitly approved waiver is added. Production remains inactive.

## Five exact profiles

The runner and bridge pin exactly this probe order:

1. `wpcaregrid-nginx`
2. `wpcaregrid-php-fpm-production`
3. `wpcaregrid-php-cli-production-build`
4. `wpcaregrid-php-cli-production-deploy`
5. `wpcaregrid-php-cli-production-phase2b`

A strict Gate 2 PASS still needs five clean profiles, zero hard failures, zero unproven
checks and verified fixture cleanup. A four-profile, reordered, duplicate or mislabelled report
is rejected by the bridge, and a four-profile PASS-shaped report is impossible.

## What changed in the acceptance harness

* **Stacked-label ptrace audit pairing.** For a self-profile ptrace denial, the verifier consumes two records only when they have the exact same profile, peer, pid, boot and call window, their masks are exactly complementary (`read`/`readby` or `trace`/`tracedby`), and each denied mask equals its requested mask. A single record retains the old path. Duplicate, mismatched, extra or foreign records remain unexplained/missing evidence and cannot produce PASS. The ptrace deny rule is unchanged.

* **Production FPM Python execution is denied.** The original service profile now explicitly denies executing `/usr/bin/python3`; Gate 2 continues to exercise this under the original FPM label, in addition to the derived probe profile. The denial is tested in the new package suite and must still compile/load and pass on the host.
* **22 fixture status objects with views.** The fixture manifest now includes the shared
  `storage/framework/views` directory and a canary view file. The status set is exactly 22
  objects (16 files + 6 symlinks); every object must be present before the probes and removed
  before real production secrets are provisioned. The Phase 2B matrix checks the
  `storage/framework/views` write grant.
* **Digit-safe probe derivation.** The derived `<profile>-probe` profile now accepts digit
  characters in a profile name, so `wpcaregrid-php-cli-production-phase2b` derives
  `wpcaregrid-php-cli-production-phase2b-probe`. Every file, ptrace, signal, socket and
  capability rule is still copied unchanged; only the python/stdlib/self-stat probe rules are
  added.
* **Phase 2B inventory/descriptor support.** The verifier permits a `production-phase2b-cli`
  transient process to hold exactly `/run/mysqld/wpcaregrid-production-restore.sock`. The
  production instance socket, the distribution socket, the sibling canary, every other
  `/run/mysqld` path and every other control-plane descriptor still fail closed.
* **Secret-bearing rollback label.** The rollback state machine treats
  `wpcaregrid-php-cli-production-phase2b (enforce)` like the deploy/build CLI labels: no
  same-UID peer is returned to unconfined while a Phase 2B CLI (which receives the
  transaction-scoped definer credential) is still running.
* **Phase 2B matrix profile.** It allows the exact restore socket and the approved Laravel
  cache/log/views surfaces, and denies the production socket, every other socket, TCP/IPv4/
  IPv6, netlink, the deploy state, credentials and backups.

## Paired artifacts

| Artifact | Location |
| --- | --- |
| Package | `deploy/php-fpm-confinement/1.0.29/` |
| Runner/bridge | `deploy/php-fpm-confinement/orchestrators/1.0.29-post-io-v1/` |
| Permission stage | `deploy/php-fpm-confinement/permission-normalize/1.0.29/` |
| Helper pin | production helper 2.1.19 |

The runner requires the `permission-normalize/1.0.29` report before preflight. The report
binds the exact 22-file package (8 directories plus the root) and the six-file runner bundle.

## Pins

| Value | Pinned |
| --- | --- |
| package tree | `869f9f8aa8f5fbfd97176dc6708d74082b90c424` |
| package `SHA256SUMS` SHA-256 | `30c9987a84965614081b318902ea962fd4331c55aa3fbfa06cff75a1e34799b1` |
| package `binding.json` SHA-256 | `da756e0212ef8287d07d195498d702590260d74b2e1b9efa76f3e9d6fbed8cc3` |
| matrix SHA-256 | `623033ead26b53d87b0b6727100e1a22e40d7d03606480a72e32949a3b2537e5` |
| verifier SHA-256 | `edfb636c098e6b8a1018aa104cc481dcad4991eb88a0f62dade7fa4c4359fc7a` |
| derive SHA-256 | `595e98aedbc41d853131821de6de42e3463c58d9c6db338eaddedb9d7cdfc396` |
| rollback SHA-256 | `2877a39817cc2c103c395b7793890b369ab69873e2e57cdf7f018654ccba57c8` |
| fixtures SHA-256 | `e5cc5ee6dc8c60549bb4b8acd63ab6a22487e3edf288b67d1e3bc640191e8ebd` |
| runner tree | `533de74fe2451c33d2d74d4391454b75f9cf0136` |
| runner `SHA256SUMS` SHA-256 | `1cbd0f53e4282c02b4a4273ae67d5e1628a4b1d8de54673426d5d08bb18fc52c` |
| runner `acceptance-post.py` SHA-256 | `28afb0cb0b2dd7dc08b6cc29c7a3f2b07acdc5370a95f120bb0360115466958f` |
| runner `one_shot_bridge.py` SHA-256 | `015442b0d671405449214b5f87b039685bc529a6c9fd8f6a94ab7b48a49e4076` |
| permission stage `SHA256SUMS` SHA-256 | `2a40692d1678e6168b0849f11f35b5fc1841bb7d8564c76d478e61cb953f185e` |
| helper 2.1.19 confinement binding SHA-256 | `a304975c2dd640b18072811ff4ba0376a011dec6428cca752c7f993df0e0857e` |

The runner's source-commit identity, not these digests, is the outer immutable pin. When
staging on a host, verify the exact full commit SHA from the approved merge record first.

## Limits

* This change is source-only and not a live acceptance. It does not prove live kernel
  enforcement, journal retention, the host fingerprint, the restore socket, or that a live
  1.0.29 run passes.
* A live five-profile run needs the isolated restore instance actually listening on
  `/run/mysqld/wpcaregrid-production-restore.sock`; otherwise the Phase 2B `mysql-restore`
  allow check is UNPROVEN (a stale or refused socket is a hard failure, not a PASS).
* The host must have `nginx.service` and `wpcaregrid-production-php8.5-fpm.service` active and
  enforce-attached, `php8.5-fpm.service` inactive, and all five installed AppArmor sources
  byte-identical to the package.
* AppArmor cannot tell a query from DDL on the allowed restore socket. The helper's exact
  argv, exact schema guard, target pair refusal and unchanged `DBA_HANDOFF_REQUIRED` pause
  remain part of the enforcement.
* Activation remains disabled; `SECURITY_REMEDIATION_ENABLED=false`,
  `ADMIN_ACCESS_OPERATOR_FULL_ADMIN=false`, Phase B `DISABLED` and the production policy
  `enabled=false` are unchanged.
