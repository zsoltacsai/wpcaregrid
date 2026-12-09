# PHP-FPM confinement 1.0.28 — five-profile Gate 2 acceptance

Package **1.0.28** is a source-only successor to immutable package 1.0.27. It carries the
five-profile Gate 2 harness forward and adds an explicit `audit deny /usr/bin/python3 x,`
rule to the original production FPM profile. The 1.0.27 live acceptance exposed that the
original FPM profile could execute Python during the `original-profile-exec` check; this
successor closes that specific gap. The nginx and build profile headers, matrix, and binding
are versioned for 1.0.28; all other profile behavior is retained.

Nothing in this source change installs, loads, enables, probes or accepts anything on a host. Gate 2
1.0.28 acceptance evidence has **not** been produced. Package 1.0.25 and helper 2.1.15 remain
immutable predecessors, and 2.1.18 pins this package without claiming a live PASS.

## Five exact profiles

The runner and bridge pin exactly this probe order:

1. `wpcaregrid-nginx`
2. `wpcaregrid-php-fpm-production`
3. `wpcaregrid-php-cli-production-build`
4. `wpcaregrid-php-cli-production-deploy`
5. `wpcaregrid-php-cli-production-phase2b`

A strict Gate 2 PASS still needs five clean profiles, zero hard failures, zero unproven
checks and verified fixture cleanup. One result may be the existing host-pinned owner Nginx
waiver; the other four must be strict verifier PASS. A four-profile, reordered, duplicate or
mislabelled report is rejected by the bridge, and a four-profile PASS-shaped report is
impossible.

## What the acceptance harness adds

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
| Package | `deploy/php-fpm-confinement/1.0.28/` |
| Runner/bridge | `deploy/php-fpm-confinement/orchestrators/1.0.28-post-io-v1/` |
| Permission stage | `deploy/php-fpm-confinement/permission-normalize/1.0.28/` |
| Helper pin | production helper 2.1.18 |

The runner requires the `permission-normalize/1.0.28` report before preflight. The report
binds the exact 22-file package (8 directories plus the root) and the six-file runner bundle.

## Pins

| Value | Pinned |
| --- | --- |
| package tree | `a4288ebd9ca4bd3c6a4583344a044253c1c99e18` |
| package `SHA256SUMS` SHA-256 | `916da2b803004f481b1d25e3e16de70f7b21c9047233a25e4c0efde7537b66cc` |
| package `binding.json` SHA-256 | `8faa3b5adcd92d63c539d1cde1abbbdab11459c3e35cabeb35e9f74428e12639` |
| matrix SHA-256 | `7bfa645eb4fc66e1907bdb1b0ab4208c409de778132b5a6ecaf48dadfa029a76` |
| verifier SHA-256 | `d579618d3802e97baa60157fece37ab845b28d6046719a8c4f0de4c85973143d` |
| derive SHA-256 | `595e98aedbc41d853131821de6de42e3463c58d9c6db338eaddedb9d7cdfc396` |
| rollback SHA-256 | `2877a39817cc2c103c395b7793890b369ab69873e2e57cdf7f018654ccba57c8` |
| fixtures SHA-256 | `e5cc5ee6dc8c60549bb4b8acd63ab6a22487e3edf288b67d1e3bc640191e8ebd` |
| runner tree | `27b72fc283a0b7412cb3f0ce9175ef8d97955c54` |
| runner `SHA256SUMS` SHA-256 | `e0eebba6d6abd9d72d3cbf3f1237ab2abb109569bdd5b8ea21afb2c41561cfd7` |
| runner `acceptance-post.py` SHA-256 | `d8d97b665cea4993d99c298d8176100ff7ba8b0ccf1a3f063532b40e03cc8c05` |
| runner `one_shot_bridge.py` SHA-256 | `015442b0d671405449214b5f87b039685bc529a6c9fd8f6a94ab7b48a49e4076` |
| permission stage `SHA256SUMS` SHA-256 | `dea30c782662de7e879976bac8aa951c081f6173dde0d8891730544b6bee72ff` |
| helper 2.1.18 confinement binding SHA-256 | `b9362df3f7185b339c33ff765574d27393848582bc6f9f2284d45bcdb0d6cf8c` |

The runner's source-commit identity, not these digests, is the outer immutable pin. When
staging on a host, verify the exact full commit SHA from the approved merge record first.

## Limits

* This change is source-only and not a live acceptance. It does not prove live kernel
  enforcement, journal retention, the host fingerprint, the restore socket, or that a live
  1.0.28 run passes.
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
