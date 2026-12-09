# PHP-FPM confinement 1.0.27 — five-profile Gate 2 acceptance

Package **1.0.27** is the source-only successor of the immutable 1.0.25 runtime package.
It keeps the 1.0.25 production FPM, Nginx, shared abstraction, build/deploy profiles and the
isolated Phase 2B `wpcaregrid-php-cli-production-phase2b` profile byte-for-byte, changes only
the package version in `binding.json`, and adds a versioned Gate 2 acceptance harness.

Nothing in this change installs, loads, enables, probes or accepts anything on a host. Gate 2
1.0.27 acceptance evidence has **not** been produced. Package 1.0.25 and helper 2.1.15 remain
immutable predecessors, and 2.1.17 pins this package without claiming a live PASS.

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
| Package | `deploy/php-fpm-confinement/1.0.27/` |
| Runner/bridge | `deploy/php-fpm-confinement/orchestrators/1.0.27-post-io-v1/` |
| Permission stage | `deploy/php-fpm-confinement/permission-normalize/1.0.27/` |
| Helper pin | production helper 2.1.17 |

The runner requires the `permission-normalize/1.0.27` report before preflight. The report
binds the exact 22-file package (8 directories plus the root) and the six-file runner bundle.

## Pins

| Value | Pinned |
| --- | --- |
| package tree | `43c91e757441e32adbb12f6ef92b33ebb6c66a40` |
| package `SHA256SUMS` SHA-256 | `a7e4d77a44c32dea3d590d00874b1fde18d8cc9ce717e01b6093dfa878212b21` |
| package `binding.json` SHA-256 | `d2f4fc679b9505daea3562a330350b865aac79bb1e2b5615f1d83cf6b776b465` |
| matrix SHA-256 | `b99b87b3ca83442c542d8b8d90a350139f55ca484024537ca11435cb3a6f264d` |
| verifier SHA-256 | `d579618d3802e97baa60157fece37ab845b28d6046719a8c4f0de4c85973143d` |
| derive SHA-256 | `595e98aedbc41d853131821de6de42e3463c58d9c6db338eaddedb9d7cdfc396` |
| rollback SHA-256 | `2877a39817cc2c103c395b7793890b369ab69873e2e57cdf7f018654ccba57c8` |
| fixtures SHA-256 | `e5cc5ee6dc8c60549bb4b8acd63ab6a22487e3edf288b67d1e3bc640191e8ebd` |
| runner tree | `060c96909e745fdfb91d82c0ec04b08916a81ff1` |
| runner `SHA256SUMS` SHA-256 | `c4e369bc280516b57f983a4f31e7b82ad4f8b6db90407ed9d84c9fb514fd0fbc` |
| runner `acceptance-post.py` SHA-256 | `67ee8141dd1032f651681e485025269e7b95a43181a8f71715ccd2e92296833d` |
| runner `one_shot_bridge.py` SHA-256 | `015442b0d671405449214b5f87b039685bc529a6c9fd8f6a94ab7b48a49e4076` |
| permission stage `SHA256SUMS` SHA-256 | `6512b32f6b889869010430c3ab2d8ae5d24d1da5dd195d21366730d7bad0d437` |
| helper 2.1.17 confinement binding SHA-256 | `0d5c8afae3b9941e58088915f90af294a6743f4bee970e1372deb4a2010ed71d` |

The runner's source-commit identity, not these digests, is the outer immutable pin. When
staging on a host, verify the exact full commit SHA from the approved merge record first.

## Limits

* This change is source-only and not a live acceptance. It does not prove live kernel
  enforcement, journal retention, the host fingerprint, the restore socket, or that a live
  1.0.27 run passes.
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
