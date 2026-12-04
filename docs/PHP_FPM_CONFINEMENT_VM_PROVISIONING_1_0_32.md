# PHP-FPM confinement 1.0.32 — disposable-VM provisioning successor

**Status:** source-only. No VM run, production collection, independent review or
Owner acceptance is claimed by this document. Deployment consumption remains
disabled (`deployment_consumption_enabled: false`, `owner_acceptance: null`).

## Why this successor exists

The 1.0.31 disposable-VM jobs install their packages from
`https://snapshot.ubuntu.com/ubuntu/20261115T000000Z`. That origin is currently
unavailable: every `apt-get update` attempt returns HTTP 500/502/503 from the
snapshot front end, before any package or kernel primitive can run. The hosted
`vm-primitives` and `vm-full-collect` jobs therefore could not produce fresh
evidence, and silently weakening or skipping them was not acceptable.

1.0.32 is a separately versioned **provisioning successor**, not a relabel of
the old proof. The old 1.0.31 package, its SHA-256 inventory, its release
manifest and any evidence produced under it are preserved byte for byte.

## What is unchanged

The following are byte-identical to 1.0.31 (enforced by
`scripts/check-composite-1-0-32-pins.py` and the 1.0.32 test suite):

- `acceptance/execution.py`, `live-runtime.py`, `live-bridge.py`,
  `namespace-producer.py`, `supervisor.py`, `hostproof.py`, `dbanchor.py`'s
  production scope, `composite.py`'s verification logic (only `VERSION`
  changes), `runner.py`, `production-canary.py`'s logic, and every other
  collector/verifier module;
- `acceptance/legacy-matrix.json`;
- every AppArmor profile and `apparmor/abstractions/*`;
- the seccomp filter source, pinned bytes, filter SHA-256, witness source and
  every seccomp-verification rule except the util-linux **provenance** fields;
- the pinned production DB anchor (`database_policy.sha256`/`provenance`), the
  result tokens, every master-scope/check amendment, the required-nonabsent
  list and all deployment-consumption gates.

`composite.py` changes only the version string and its explanatory docstring.
The DB policy binding for the disposable scope is extended to bind the new
provisioning inputs; the production scope is untouched.

## Package source

`contract.json` → `database_policy.disposable_test_anchor.package_source`:

| Field | Pin |
|---|---|
| id | `ubuntu-signed-archive-bundle-v1` |
| archive | `https://archive.ubuntu.com/ubuntu`, suites `resolute resolute-updates`, components `main universe` |
| security archive | `https://security.ubuntu.com/ubuntu`, suite `resolute-security`, components `main universe` |
| keyring | `/usr/share/keyrings/ubuntu-archive-keyring.gpg` |
| bundle manifest | `/etc/wpcaregrid-deploy/package-bundle.json` |
| util-linux series | `2.41.3-3ubuntu2` |
| reproducible | `false` |

Exact top-level versions:

```text
nginx=1.28.3-2ubuntu1.14
php8.5-fpm=8.5.4-0ubuntu1.6
php8.5-cli=8.5.4-0ubuntu1.6
php8.5-common=8.5.4-0ubuntu1.6
php8.5-mysql=8.5.4-0ubuntu1.6
mysql-server-core=8.4.13-0ubuntu0.26.04.2
auditd=1:4.1.2-1ubuntu0.1
acl=2.3.2-2
binutils=2.46-3ubuntu2.1
zstd=1.5.7+dfsg-3
gcc=4:15.2.0-5ubuntu1
libc6-dev=2.43-2ubuntu2.7
apparmor=5.0.2-0ubuntu1~26.04.1
python3=3.14.3-0ubuntu2
```

`util-linux` is deliberately **not** installed from apt: the pinned cloud
image already provides it. The provisioner requires the installed version to
stay in the reviewed `2.41.3-3ubuntu2` series, records the exact patch level,
and verifies every `setpriv` option before the chain runs. The production VPS
now has `2.41.3-3ubuntu2.4`; that is a separate host-admission matter and is
not accepted or relabelled by this VM work.

## How the bundle is produced and used

1. `vm-provision.py` writes the pinned signed source stanzas and runs a normal
   `apt-get update` (`Acquire::Check-Valid-Until=true`,
   `APT::Update::Error-Mode=any`). No snapshot, no unsigned/http origin.
2. Every accepted `*_InRelease` is re-verified with `gpgv` against the image
   keyring; the keyring hash and every InRelease hash are recorded.
3. `apt-get install --download-only` resolves the exact top-level pins plus
   their dependency closure into `/var/cache/apt/archives`.
4. Every `.deb` is recorded (package, version, arch, SHA-256, size). The
   complete `dpkg-query` inventory is recorded after installation.
5. `apt-get install --no-download` installs only those downloaded bytes. A
   missing member or a version mismatch is a hard failure.
6. `/etc/wpcaregrid-deploy/package-bundle.json` contains the source spec, the
   exact pins, the InRelease/keyring hashes, the downloaded closure and the
   complete installed inventory. The DB policy binds its SHA-256 through
   `service_artifacts`; `guest-run.sh` exports it, the `.deb` closure, the
   `dpkg` inventory and the image manifest files with the VM evidence.

## Cloud image pins

The image itself is unchanged and official:

```text
url    https://cloud-images.ubuntu.com/releases/resolute/release-20261108/ubuntu-26.04-server-cloudimg-amd64.img
sha256 7b90593f5532b49b7e3fe3d2743f0d1f0d822e5b07cebcd8e00c0df8069ecab9
```

The published signed manifest is also pinned:

```text
SHA256SUMS      e9510b641d24cdab234f02f2772fad872914c2ef1687d6f690bdffb6b421e882
SHA256SUMS.gpg  35e7f11c4869dea90ed2e3354c4950c682e0c3b50b0e246a31e427532785c562
key fingerprint D2EB44626FDDC30B513D5BB71A5D6C4C7DB87C81
```

`vm/host-run.sh` fetches both metadata files, verifies their exact pinned
SHA-256, requires the signed manifest to name the pinned image digest, and then
verifies the image bytes before boot. It does not perform a local GPG trust
decision; the key fingerprint and the signed-manifest hashes are pinned in
source and retained in evidence, and a reviewer can verify the detached
signature independently.

## What CI must still prove

The source job proves the pins, the byte-identical collector/matrix/policy
inventory, the provisioning arguments and the binding. The mandatory
`vm-primitives` and `vm-full-collect` jobs (same names, now wired to
`deploy/php-fpm-confinement/1.0.32/vm/host-run.sh`) must still prove, on the
exact pushed head:

- `/dev/kvm` is present and QEMU runs with `accel=kvm` (no TCG);
- the disposable proof (KVM + DMI asset tag + per-run serial nonce) holds;
- the literal `setpriv --seccomp-filter ... --no-new-privs
  --bounding-set=-all --inh-caps=-all --ambient-caps=-all --reuid www-data
  --regid www-data --init-groups -- aa-exec -p <profile> -- /usr/bin/php8.5`
  chain reaches the exact profile and the pinned filter denies AF_NETLINK with
  EPERM while the unfiltered control succeeds;
- the real worker/root denials, CLI allow/exec deny and Python leaf symlink
  primitives pass;
- the complete owned A/B/C `execution.collect` transaction, DB handoff, dynamic
  catalog and cleanup pass, returning only
  `COMPOSITE_DISPOSABLE_VM_TEST_ONLY_RESULT`.

A pass in this scope is disposable test evidence only. It is not a production
collection, not Owner acceptance, and it enables no deployment consumer.
Independent review of 1.0.32 and a fresh production-host collection under the
post-maintenance kernel 7.0.0-44 / util-linux 2.41.3-3ubuntu2.4 remain separate
gates.

## Reproducibility limits

The closure is exact **for each run** and its bytes are verified before
installation, but it is not claimed to be bit-reproducible across archive
updates. A superseded pin fails the job loudly; re-pin the top-level versions
in `contract.json`, regenerate the checksum inventory and manifest with
`scripts/check-composite-1-0-32-pins.py --write`, and re-run the full VM gates.
The contract says `reproducible: false` and records this limit in the bundle
manifest and the policy binding.

## Commands

```sh
python3 scripts/check-composite-1-0-32-pins.py
python3 scripts/tests/php-fpm-confinement-composite-1-0-32-test.py
python3 scripts/tests/php-fpm-confinement-vm-provisioning-1-0-32-test.py
# real gates are the existing mandatory jobs:
#   vm-primitives      -> 1.0.32/vm/host-run.sh primitives
#   vm-full-collect    -> 1.0.32/vm/host-run.sh full
```
