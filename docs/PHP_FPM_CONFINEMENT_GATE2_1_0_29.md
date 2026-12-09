# PHP-FPM confinement 1.0.29 — five-profile Gate 2 acceptance

Package **1.0.29** is a source-only successor to immutable package 1.0.28. Its focused verifier
fix recognizes the two exact, complementary AppArmor ptrace audit records that the kernel emits
for one self-profile denial under a stacked label. It does not relax the ptrace policy or any
cross-profile match. The production FPM Python-execution denial from 1.0.28 remains in place;
Nginx, FPM and build profile headers identify 1.0.29; deploy and Phase 2B CLI
headers retain their 1.0.25 provenance. Matrix and binding identify 1.0.29. Policy rules
remain unchanged from 1.0.28.

The 2026-12-01 live 1.0.28 attempt stopped at the Nginx profile with HOLD because the verifier
counted the complementary self-profile ptrace audit record as unexplained. Package 1.0.29 fixes
that attribution defect only. No 1.0.29 package has been installed or accepted, and no 1.0.29
Gate 2 evidence exists. The 1.0.28 attempt's owner waiver did not pass; its exact profile-source
pin does not transfer to 1.0.29. The next run therefore requires a strict five-profile result
with no owner waiver authorized or enabled for this candidate. Production remains inactive.

This revision fixes candidate `d46cf95e57fd2e7eabb219c975d20a1841f4ce77`, based on
`a100bb2878d6f86e3071d1b19d6bda25dd2a691a`. The final review/merge commit is
the outer source pin; the earlier candidate commit is not an installation approval.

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

* **Stacked-label ptrace audit pairing.** For a self-profile ptrace denial, the verifier consumes two records only when they have the exact same profile, peer, pid and boot, both within the call window expanded by 5 ms, their masks are exactly complementary (`read`/`readby` or `trace`/`tracedby`), and each denied mask equals its requested mask. A single record retains the old path. Duplicate, mismatched, extra or foreign records remain unexplained/missing evidence and cannot produce PASS. The ptrace deny rule is unchanged.

* **Production FPM Python execution is denied.** The original service profile retains the 1.0.28 explicit denial of executing `/usr/bin/python3`; Gate 2 continues to exercise this under the original FPM label, in addition to the derived probe profile. The denial is tested in the new package suite and must still compile/load and pass on the host.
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
| package tree | `da5a5feea0a28be4e82fd60e3141ef882cdce1d3` |
| package `SHA256SUMS` SHA-256 | `38cb8aaddedcd2252b9a7699acb277af3edde0e99fd90fc0bc9949d48dbed174` |
| package `binding.json` SHA-256 | `da756e0212ef8287d07d195498d702590260d74b2e1b9efa76f3e9d6fbed8cc3` |
| matrix SHA-256 | `623033ead26b53d87b0b6727100e1a22e40d7d03606480a72e32949a3b2537e5` |
| verifier SHA-256 | `651f084655c94989764fb475d803b7cde9e674baf82549b4025cd337cdececac` |
| derive SHA-256 | `595e98aedbc41d853131821de6de42e3463c58d9c6db338eaddedb9d7cdfc396` |
| rollback SHA-256 | `2877a39817cc2c103c395b7793890b369ab69873e2e57cdf7f018654ccba57c8` |
| fixtures SHA-256 | `e5cc5ee6dc8c60549bb4b8acd63ab6a22487e3edf288b67d1e3bc640191e8ebd` |
| runner tree | `b2804e610b185d33382dcc2e68a5249d7adf5a15` |
| runner `SHA256SUMS` SHA-256 | `4d7796cbfd0c38d648ec8ab0186d7b905cdbc17421441af766b204f4e23d2e3a` |
| runner `acceptance-post.py` SHA-256 | `749c34c2b7d668ef738401f44d2a5de2c2606a4a7eb95023ec8aa077286ef103` |
| runner `one_shot_bridge.py` SHA-256 | `c49db9945091e9e865402f82bc2bd3f0e2d23e4427abc3a57c53c3e7b782d34e` |
| permission stage `SHA256SUMS` SHA-256 | `933d023bbdd6339a64c6840fc749d261a9df6cf58acd690dc00f25aa88e374f2` |
| helper 2.1.19 confinement binding SHA-256 | `c0dccf756fbcfe9e46bc6381eb1bbaadac9c0438bff7f05e32dd871edbbe556b` |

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
