# Production helper 2.1.21 — 1.0.31 security profiles and pinned seccomp

Helper **2.1.21** is the successor of 2.1.20 (which stays byte-identical and
installed alongside). It binds the exact security profiles of confinement
package **1.0.31**, the four required service files from **1.0.30**, and the
pinned AF_NETLINK seccomp filter. Deployment consumption, the production
profile and the bootstrap authority remain **disabled**.

No host, database, route, sudoers, service or secret was modified to produce
this revision. There is no production acceptance and no live collection result.
The trusted-host DB anchor is measured and pinned in source; the pin is a trust
root, not acceptance, and no release receipt is claimed.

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
  --no-new-privs --bounding-set=-all --inh-caps=-all --ambient-caps=-all \
  --reuid www-data --regid www-data --init-groups -- \
  /usr/bin/aa-exec -p <profile> -- <exact application argv>
```

One root `setpriv` call installs the filter, sets `no_new_privs`, drops to the
exact FPM identity (`--reuid`/`--regid`/`--init-groups`), clears every
capability set (`--bounding-set=-all`/`--inh-caps=-all`/`--ambient-caps=-all`)
and only then execs `aa-exec`. After exec the CLI has uid/gid 33 in all four
fields, exactly the reviewed `www-data` supplementary groups (`[33]`) and
`CapInh`/`CapPrm`/`CapEff`/`CapBnd`/`CapAmb` all zero; the bounding set is not
left as the root default. PAM/`runuser` is deliberately absent: on the pinned
image libpam 1.7.0 writes its `setcred` audit record through `pam_audit.c`
`audit_open()`, which creates an `AF_NETLINK`/`NETLINK_AUDIT` socket. The pinned
filter refuses that socket with `EPERM`, so `runuser` would exit with `failed to
establish user credentials: System error` before exec. Dropping credentials in
`setpriv` avoids a PAM stage inside the filtered process and leaves no abandoned
audit record.

The capability syntax is the pinned util-linux one: the VM's `20261115T000000Z`
apt snapshot ships `util-linux 2.41.3-3ubuntu2`, where `setpriv` accepts a
leading `+`/`-` capability list and the special value `all` for
`--bounding-set`, `--inh-caps` and `--ambient-caps` (present since 2.33). The
installer's preflight checks the packaged `--help` before any argv, and the VM
provisioner does the same before the literal chain runs.

The launcher fails closed **before any argv** when:

- the machine is not `x86_64`;
- the filter is absent, a symlink, not root:root 0644/nlink 1, wrong size or
  hash;
- `setpriv` or `aa-exec` is missing, not root-owned, writeable by group/other,
  or not executable;
- `setpriv --help` does not advertise all of `--seccomp-filter`,
  `--no-new-privs`, `--bounding-set`, `--inh-caps`, `--ambient-caps`,
  `--reuid`, `--regid` and `--init-groups`.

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

1. **Composite acceptance:** the supervised A/B/C collector must run on the
   measured production host and produce a reviewed production result. The
   earlier disposable-VM result is not admissible under the pinned production
   anchor, and `vm-provision.py` refuses to run. The package contract still
   records `deployment_consumption_enabled: false`, `owner_acceptance: null`
   and `live_acceptance: NOT_RUN`.
2. **Trusted-host DB anchor:** `contract.database_policy.sha256` and its
   provenance now pin the reviewed root-console receipt. Collection still HOLDs
   unless the exact file and bytes are present on an unbroken root-owned
   non-writable chain; the pin is not a collection result or approval. A
   disposable or imported receipt is never admissible.
3. **Approved policy:** the Owner must provision the schema-2 enabled policy and
   the Phase B/bootstrap pin digests. This helper only installs a disabled
   profile.
4. **Live host evidence:** the exact installed file set, services, transient
   classes, seccomp bytes and production jobs fence must be observed on the
   measured host. Unit and source tests establish no live acceptance.

`production_activation` remains
`BLOCKED_UNTIL_LIVE_COMPOSITE_ACCEPTANCE_AND_APPROVED_POLICY`.
`phase_b_default` remains `DISABLED`; the bootstrap authority remains disabled.

## Profile/service cutover path

The missing 1.0.31 install path is now
`deploy/php-fpm-confinement/production-cutover/1.0.31/`. It requires this helper and
the pinned BPF installed **disabled first**, then performs a measured, reversible
root-console cutover of the six 1.0.31 profiles plus the four exact 1.0.30 service
files. It never writes the production DB policy, opens a route, reads a secret or
enables helper consumption. The production DB anchor is source-pinned but this
cutover never reads it; it and live composite acceptance stay separate gates,
recorded as `DEFERRED_NOT_REQUIRED_FOR_CUTOVER`, never bypassed. See that
package's `README.md` for the exact `preflight` / `install` / `verify` /
`rollback` sequence.

## Tests

`scripts/tests/production-helper-2-1-21-*` and
`scripts/tests/phase2b-isolated-rehearsal-2-1-21-test.py` cover:

- manifest, helper artifact, docs pin table and exact source hashes;
- 1.0.31 package tree, `SHA256SUMS`, 1.0.30 service source and every file hash;
- seccomp filter bytes, size, arch, profiles and canonical chain;
- refusal of an enabled policy while live composite acceptance and Owner acceptance are pending;
- byte-immutability of 1.0.30 against its base and of the unchanged 1.0.31
  policy bytes, plus every 2.1.20 helper source against the selected base
  commit; the reviewed 1.0.31 changes are the PAM-avoiding credential drop in
  the three CLI profile comments, the acceptance harness review fixes (seccomp
  attestation, the original-PHP DB witness, the owned SCM sender lifetime and
  the audit attribution of two-record ptrace denials and kernel-masked peer
  memory), the VM seccomp chain (with the measured `runuser`/`pam_audit.c`
  negative), `vm-provision.py`, the contract and the package
  `SHA256SUMS`/tree;
- the synthetic installer publishing the seven sources and the BPF, then
  verifying read-only (`NO_OP`);
- seccomp fail-closed paths for foreign architecture, missing filter and
  missing tool;
- the unchanged Phase 2B isolated route, bootstrap admission and first-install
  pipeline.

Local result: **94 tests pass** across the 2.1.21 full/coexistence/runtime/
bootstrap/first-install/review-regression and Phase 2B suites (the real-MySQL
restore test skips without the explicit CI service; the coexistence Git-tree
check only passes once the new package tree is committed). These are source
tests.
They are **not** host acceptance, AppArmor load, composite acceptance or a
production deployment.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_21.py` | `0b8fcf02cad6f26bc177e99493456e7ca532b5c02ca1bb4494c0259c5dab311e` |
| `scripts/deployment_backend_v2_1_21.py` | `c6a608889cd308e8e4c3282705a05fc85fffe85cf8aea0dbb3849a61ad793f96` |
| `scripts/deployment_transaction_v2_1_21.py` | `a54132703aa5a0651945e5dcc752d7d33bbcc87f50006ff47ed34c3f07238f68` |
| `scripts/deployment_environment_contract_2_1_21.py` | `760eb1e15811f752c777475d33f101dbac0cccd1deefd56ef66671ba10ba184e` |
| `scripts/release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `scripts/production_deploy_controller_2_1_21.py` | `d67c87caac0d51cf1a67342d25feb029dfeb956c44270419b3b8549aca67f19b` |
| `scripts/install_production_helper_2_1_21.py` | `e8df21f8f947ce184fe8a18a39ffd118732c1a9c1823f2ca9c29fda65835bf76` |
| `helper artifact digest` | `31a9e9badd473a253d43f657bc61174fa9f89df8b14107ff45ad0145ac75ffe6` |

Confinement binding digest:
`867b29cdd89f5d8e14bb8f66ef0ccb7f1bc080a3a3d84e7fb722ccd29fb575ef`.
