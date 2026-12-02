# Production helper 2.1.21 — 1.0.31 security profiles and pinned seccomp

Helper **2.1.21** is the successor of 2.1.20 (which stays byte-identical and
installed alongside). It binds the exact security profiles of confinement
package **1.0.31**, the four required service files from **1.0.30**, and the
pinned AF_NETLINK seccomp filter. Deployment consumption, the production
profile and the bootstrap authority remain **disabled**.

No host, database, route, sudoers, service or secret was modified to produce
this revision. There is no production acceptance, no measured trusted-host DB
anchor and no release receipt.

## Why 1.0.31 plus 1.0.30

`deploy/php-fpm-confinement/1.0.31/` ships the six reviewed AppArmor profiles,
the pinned seccomp filter source/bytes and the disposable-VM acceptance harness.
It deliberately ships **no** service unit, FPM master/pool or Nginx drop-in.
Those four installed service files therefore remain bound byte-for-byte to the
immutable prior package **1.0.30**:

| Installed path | Source |
| --- | --- |
| `/etc/apparmor.d/abstractions/wpcaregrid-php-fpm-common` | 1.0.31 |
| `/etc/apparmor.d/wpcaregrid-nginx` | 1.0.31 |
| `/etc/apparmor.d/wpcaregrid-php-cli-production-build` | 1.0.31 |
| `/etc/apparmor.d/wpcaregrid-php-cli-production-deploy` | 1.0.31 |
| `/etc/apparmor.d/wpcaregrid-php-cli-production-phase2b` | 1.0.31 |
| `/etc/apparmor.d/wpcaregrid-php-fpm-production` | 1.0.31 |
| `/etc/php/8.5/fpm-wpcaregrid-production/php-fpm.conf` | 1.0.30 |
| `/etc/php/8.5/fpm-wpcaregrid-production/pool.d/wpcaregrid-production.conf` | 1.0.30 |
| `/etc/systemd/system/nginx.service.d/90-wpcaregrid-confinement.conf` | 1.0.30 |
| `/etc/systemd/system/wpcaregrid-production-php8.5-fpm.service` | 1.0.30 |

Both package tree ids and both `SHA256SUMS` digests are pinned in the
environment contract, the installer, the controller and the release manifest.
The canonical schema-3 binding records the explicit `service_source` and the
seccomp boundary, so a future change cannot silently substitute a different
service file, profile or filter.

## Pinned AF_NETLINK seccomp boundary

`deploy/php-fpm-confinement/1.0.31/seccomp/netlink-deny-x86_64.bpf` (88 bytes,
11 classic-BPF instructions) is installed by the root installer as:

`/usr/lib/wpcaregrid/seccomp/netlink-deny-x86_64.bpf`

The installed file must be a single-link regular file, root:root, mode 0644,
with exactly the pinned SHA-256. The production CLI chokepoint is the literal:

```text
/usr/bin/setpriv --seccomp-filter /usr/lib/wpcaregrid/seccomp/netlink-deny-x86_64.bpf \
  --no-new-privs -- \
  /usr/sbin/runuser --user www-data --group www-data -- \
  /usr/bin/aa-exec -p <profile> -- <exact application argv>
```

The launcher fails closed **before any argv** when:

- the machine is not `x86_64`;
- the filter is absent, a symlink, not root:root 0644/nlink 1, wrong size or
  hash;
- `setpriv`, `runuser` or `aa-exec` is missing, not root-owned, writeable by
  group/other, or not executable;
- `setpriv --help` does not advertise both `--seccomp-filter` and
  `--no-new-privs`.

The filter denies `socket(AF_NETLINK, *, *)` with `EPERM`, kills a foreign audit
architecture and kills the x32 syscall ABI. It grants no other access. AppArmor
keeps its audited file, unix and inet rules; 1.0.31 makes no netlink claim.

## Installer behaviour

The root installer keeps the 2.1.20 model: no new users/groups, no production
sudoers rule, direct root-console invocation only, transfer bytes read from the
deploy-owned directory through pinned descriptors and copied into a root-owned
inbox before atomic no-overwrite publication.

2.1.21 additionally:

- requires the exact seven transfer sources (six helper files plus the pinned
  `.bpf`), each with its own SHA-256 pin;
- creates `/usr/lib/wpcaregrid/` and `/usr/lib/wpcaregrid/seccomp/` root-owned
  mode 0755 if absent, and rolls them back with the exact inodes it created;
- publishes the filter root:root 0644 and re-reads it by inode/hash;
- verifies a complete installation read-only (`NO_OP`) including the filter and
  the seccomp directories;
- refuses any pre-existing or partial 2.1.21 target and never treats 2.1.4
  through 2.1.20 paths as conflicts.

The profile is written disabled with `bootstrap_policy_sha256` and
`phase_b_policy_sha256` null.

## Consumption gates (not satisfied here)

Binding a versioned helper never enables the package. An enabled production
policy is refused with `confinement_consumption_not_approved` while
`CONFINEMENT_CONSUMPTION_APPROVED` stays false. The remaining gates are
concrete and outside this source change:

1. **Composite acceptance:** 1.0.31's disposable VM harness and the supervised
   A/B/C collector must run and produce a reviewed production result. The
   package contract still records `deployment_consumption_enabled: false`,
   `owner_acceptance: null` and `live_acceptance: NOT_RUN`.
2. **Trusted-host DB anchor:** `contract.database_policy.sha256` and its
   provenance remain null. A separately reviewed host receipt must be pinned in
   a new source revision; a disposable or imported receipt is never admissible.
3. **Approved policy:** the Owner must provision the schema-2 enabled policy and
   the Phase B/bootstrap pin digests. This helper only installs a disabled
   profile.
4. **Live host evidence:** the exact installed file set, services, transient
   classes, seccomp bytes and production jobs fence must be observed on the
   measured host. Unit and source tests establish no live acceptance.

`production_activation` remains
`BLOCKED_UNTIL_COMPOSITE_ACCEPTANCE_TRUSTED_HOST_DB_ANCHOR_AND_APPROVED_POLICY`.
`phase_b_default` remains `DISABLED`; the bootstrap authority remains disabled.

## Tests

`scripts/tests/production-helper-2-1-21-*` and
`scripts/tests/phase2b-isolated-rehearsal-2-1-21-test.py` cover:

- manifest, helper artifact, docs pin table and exact source hashes;
- 1.0.31 package tree, `SHA256SUMS`, 1.0.30 service source and every file hash;
- seccomp filter bytes, size, arch, profiles and canonical chain;
- refusal of an enabled policy while composite acceptance/DB anchor are pending;
- byte-immutability of 1.0.30, the 1.0.31 profiles, seccomp filter, contract and
  VM harness (only `acceptance/seccomp.py` and its `SHA256SUMS` carry the
  instruction-count dump fix) and every 2.1.20 helper source against the selected
  base commit;
- the synthetic installer publishing the seven sources and the BPF, then
  verifying read-only (`NO_OP`);
- seccomp fail-closed paths for foreign architecture, missing filter and
  missing tool;
- the unchanged Phase 2B isolated route, bootstrap admission and first-install
  pipeline.

Local result: **93 tests pass** across the 2.1.21 full/coexistence/runtime/
bootstrap/first-install/review-regression and Phase 2B suites (the real-MySQL
restore test skips without the explicit CI service). These are source tests.
They are **not** host acceptance, AppArmor load, composite acceptance or a
production deployment.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_21.py` | `0b8fcf02cad6f26bc177e99493456e7ca532b5c02ca1bb4494c0259c5dab311e` |
| `scripts/deployment_backend_v2_1_21.py` | `c191e0e09ea1ab4661eddadbeb56c8962f654d94ae82bc60614eec731e735be9` |
| `scripts/deployment_transaction_v2_1_21.py` | `a54132703aa5a0651945e5dcc752d7d33bbcc87f50006ff47ed34c3f07238f68` |
| `scripts/deployment_environment_contract_2_1_21.py` | `d9fdcf9ccb00187bd9bcbbd9692715d99531882d8204f8bbfdcd33361f5632e4` |
| `scripts/release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `scripts/production_deploy_controller_2_1_21.py` | `31bd3ceee79d4ab672e7cb13e70178519231d6adf15865edc884fb4560793850` |
| `scripts/install_production_helper_2_1_21.py` | `28b3719a4f8e1c56745cfa340cfebafbd972dda902e7f47fc46bf3b04983df24` |
| `helper artifact digest` | `a4277667a5b1d5c9d39d5794f1475ed217f2eab47e580f025a94a8fd99f37c14` |

Confinement binding digest:
`5b15cf2c56a65c2a9254aca7c61ce800063437e8b81874b6f12fe3a65b81d2ed`.
