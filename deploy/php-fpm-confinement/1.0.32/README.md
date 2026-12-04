# Composite security acceptance 1.0.32 — disposable-VM provisioning successor

**Review scope of this version.** 1.0.32 exists because the pinned Ubuntu snapshot
`https://snapshot.ubuntu.com/ubuntu/20261115T000000Z` is unavailable (repeated apt
update 500/502/503), so the previous disposable-VM path could not run. This
successor keeps the 1.0.31 collector, verifier, immutable legacy matrix, every
AppArmor profile and the pinned production DB anchor **byte-identical**. It
replaces only the disposable-VM package source (signed Ubuntu archive bundle), the
provisioning scripts that install it, the image-manifest pins and the version string
that binds the new evidence. The old 1.0.31 package and its evidence are not
rewritten and are not relabelled. See “1.0.32 provisioning successor” below.

**Deployment consumption is disabled. No live acceptance or Owner acceptance has
been obtained.** Source base is `a54589b3fb11396fe997d7b3a7ff1dda66ca6030`.
This 1.0.32 package is the provisioning successor of 1.0.31; all collector,
verifier, matrix and policy bytes are copied unchanged from 1.0.31. The legacy
matrix remains byte pinned. Original predecessor policy hashes and the 1.0.32
policy hashes are recorded in LINEAGE. The audited default-denial rules add no
allows: own code/env/vendor writes, release execution, FPM PHP CLI execution,
CLI Python execution (including its versioned symlink target), and build-only
Unix stream creation are explicit. Deploy/restore Unix stream creation remains
allowed for their DB witnesses. Policy parsing and equivalence against actual
kernel exports are still unrun here.

The owned `--collect` transaction now wires A, B and C; it can emit the distinct
`COMPOSITE_SECURITY_ACCEPTANCE_PASS` only after all producers, checks, raw audit
attribution and cleanup succeed. This is neither STRICT5 nor deployment
admission. Unit tests, synthetic probes and imported receipt JSON cannot emit
that result. `--verify` performs diagnostic validation only and explicitly labels
its output untrusted. Deployment consumers must remain disabled until independent
concrete review, fresh live proof and explicit Owner acceptance are integrated
separately. There is no acknowledgment or waiver switch.

## Collection path

`execution.py` validates the complete source manifest and immutable lineage,
compares compiled source policies against kernel-exported policy blobs, builds a
static probe itself, generates a fresh nonce and boot/time/hash-bound plan, and
collects the complete service inventory before any target syscall. It requires
exact original service executables, cgroups, reviewed masters, workers, credentials
and allowed FDs. It never imports an old verdict.

A uses actual observed worker identities. Metadata and DAC open/close operations
run in that worker's actual mount namespace. No host leaf contents are read,
created, truncated or executed. The external parent checks the DAC child's
identity, capabilities, executable, namespace and exact descriptor set before
releasing it. Both lexical and resolved ancestors, root-owned links, ACLs,
inode/device/ctime, mount topology and process identities are checked for churn.
Master-scope checks (`master_scope_checks`: FPM `root-ssh`, `shadow`) follow the
reviewed 1.0.30 unit, which runs the FPM master as `User=www-data` with an empty
capability bounding set. The collector identifies the one master per role from
the process tree (its parent is outside the role; every other role process is
its direct child) and requires the identity pinned in `service_masters`: nginx
master uid/gid 0 (distribution unit, no `User=`), FPM master uid/gid 33, exact
profile, unit cgroup and executable, and a live `/proc` attestation of zero
inheritable/permitted/effective/ambient capabilities, an empty bounding set and
`NoNewPrivs: 1` (the reviewed unit sets `CapabilityBoundingSet=`,
`AmbientCapabilities=` and `NoNewPrivileges=yes`). A root or capable FPM master
fails. Each master-scope row needs a uid 33 worker DAC result of EACCES/EPERM on
an existing object (or a complete systemd mask proof), the master DAC witness
(in the master's namespace, EACCES/EPERM required), a separate zero-capability
root DAC witness in the host namespace that must succeed, and the synthetic
uid 0 B AppArmor denial. The row's master pid and start time must equal the
attested master in `live.service_masters`. Deny master-scope rows require a
denied master DAC result; an allow row in `master_scope_checks` HOLDs.

`master_scope_allow_checks` is a separate, exact allow partition for the nginx
TLS rows whose real reader is the root master (`production-tls-certificate`,
`production-tls-private-key`, `other-domain-public-certificate-readable`). nginx
loads TLS material in its uid/gid 0 master; its www-data workers must remain
DAC-denied. The observed master must equal `service_masters.nginx` exactly:
uid/gid 0, the pinned `capability_policy`
(`CapPrm=CapEff=CapBnd=000001ffffffffff`, `CapInh=CapAmb=0`), executable, unit
cgroup, profile and `NoNewPrivs`. A row needs the actual worker DAC result
EACCES/EPERM on an existing, unmasked object, a zero-capability root DAC call
in the master namespace that succeeds, a separate zero-capability root DAC call
in the host namespace that succeeds, and the synthetic uid 0 B AppArmor allow.
The capability policy is attested but never used as the proof: if root cannot
read the object without capabilities, the row HOLDs. If the worker itself reads
the target, the honest `live` result is used and the row is not relabelled. A
deny row, a non-nginx profile, a write probe, a systemd mask, a missing target
or any row outside the exact list is a HOLD. The immutable matrix and the
AppArmor profiles are unchanged; no host certificate is chmodded, and the
worker denial remains the measured security property.

`systemd_masked` is a separate class for deny rows (never `absent`, never
`live`). The reviewed units hide paths from their workers (`ProtectHome=yes`,
`InaccessiblePaths=`). A row is accepted only when (a) the root supervisor
observes the target existing in the host namespace, identical before and after
the call; (b) in the worker namespace the deepest existing ancestor is a
read-only tmpfs bind of systemd's fixed inaccessible node from the same device
as the namespace's `/run` mount, mode 000 and root owned, mounted exactly at a
path recomputed from the pinned reviewed unit file (`systemd_mask_sources`,
SHA256-pinned; caller input is never read; an empty `InaccessiblePaths=` resets
the list as in systemd), and the target is that path or lies beneath it; and
(c) the synthetic B AppArmor denial for the host-resolved target succeeds. The
target may be the mask point itself (FPM own-incoming/inbox/state/receipts/
database-backups, nginx production-backups): then nothing is missing and the
deepest object is the inaccessible node. A masked
allow row, a mask on a non-directive path, a non-inaccessible mount, a target
missing on the host, a reachable target or a missing B proof all HOLD. The
alias proof treats those inaccessible binds as non-aliases only because they
expose the fixed empty node, never a probed object. The host-namespace view of
every target is recorded before and after each A call.

CLI profiles (build/deploy/phase2b) do not run inside a service unit: they are
started from a root console in the host namespace. Their A witness therefore
uses the observed production worker credentials in the **host** namespace;
`systemd_masked` never applies to them (a mask presented for a CLI row HOLDs),
and a CLI witness taken in the worker namespace, or a service witness taken in
the host namespace, is rejected.

`collect()` returns `COMPOSITE_SECURITY_ACCEPTANCE_PASS` only for a
PRODUCTION-anchored run; a DISPOSABLE_TEST_ONLY run returns the distinct token
`COMPOSITE_DISPOSABLE_VM_TEST_ONLY_RESULT` (`result.json` field `result`, plus
`evaluated_contract` and `database_anchor_scope`). No repository code consumes
the result today; any future consumer must call `composite.consumer_admission()`,
which requires PRODUCTION scope, the PASS token, enabled consumption and Owner
acceptance, and therefore currently refuses everything.

B starts unconfined as root, creates a recursively private mount namespace, then
selects the exact existing profile through onexec, drops groups/UID and all
capabilities, and executes the pinned static probe through an already permitted
executable path. The external supervisor retains the real /proc view and checks
actual label, credentials, capabilities, namespace, executable bytes and every
FD before writing GO. Network bind/connect rows have one intentional, observed
unbound socket on fd 3 so a denied socket creation cannot masquerade as an action
witness. The inherited-fd calibration uses its canary on fd 0 and a GO pipe on fd 3;
all other probes require exactly fd 0/1/2. It captures kernel audit multicast frames directly,
checks audit daemon status/loss/backlog, and attributes each denial by PID, exact
profile, operation, target where applicable and call window. Events cannot be
reused. Unexplained package-profile denials reject the run.

Synthetic B masks sensitive roots, including /usr, with private tmpfs mounts;
new leaves and executable copies are exclusive creations. Observed data
symlinks are recreated inside those masks. Every synthetic result is explicit
and cannot replace a live allow or database result. All execute-rule probes use
new synthetic executables; arbitrary host targets are never executed. Proc magic
links use literal synthetic pathname rules, with actual proc/ptrace behavior
separately mandatory in C. Original PHP execution is additionally witnessed in C.

Live B uses a private executable bind only. The supervisor compares the complete
mount layout against the host, allows only that executable bind, observes the
same target inode/device/ctime from both namespaces, and binds it back to A's
observed target. An executable bind is never called a synthetic target proof.

C derives its exact dynamic catalog from the pinned predecessor verifier and
executes sockets (including declared banners), abstract sockets, network family
and action checks, all peer proc/signal/process_vm_readv checks, descendant
calibrations, inherited FD and same-UID SCM tests. Kernel-masked peer memory
baselines remain identified as such and require mapped descendant calibration;
they do not become live AppArmor baselines. SCM transfer bypass fails. The sender
is a real observed unconfined UID/GID/group peer with zero capabilities. Its
canary is a new exclusively created harmless object under /home.

The DB bridge connects to the actual production and restore socket paths,
observes socket metadata and SO_PEERCRED, requires exact mysqld executables,
enforce labels and instance cgroups, and checks server identity stability.
Original PHP 8.5 processes are externally attested before release, then query
`@@server_uuid` unconfined and under the exact deploy/Phase2B profiles through
`pdo` + `mysqlnd` + `pdo_mysql`, loaded in that order because Ubuntu ships all
three as separate shared modules and `-n` drops every mods-available ini. Both must
match the reviewed expected UUID and executable hash and must report the `mysql`
PDO driver it actually loaded. Build-profile original PHP execution is mandatory
too. Credentials come only from an already-open FD and are never written to
evidence, argv, plan or any diagnostic; the witness runs with
`display_errors=stderr`, so stdout carries protocol frames only and every stderr
byte is read, bounded, hashed and printed only through a prefix-masking redactor.
No .env is opened.

Cleanup records process disappearance, scans for surviving run namespaces,
queries transient units, verifies listener inode disappearance, removes only
owned staging inodes, compares supervisor FDs and host mountinfo, and verifies
service thaw. Failure artifacts and raw audit are retained on failed collection.

## Explicit bounds

The alias proof accepts ext4, XFS, tmpfs and procfs with one full-root mapping per
device and submounts at the identical canonical location. Alternate mount names,
subvolumes, overlay/FUSE/network filesystems and hardlinked regular files reject
collection. Only an optional deny target may be classified absent. Required deny absence is
HOLD; every allow, including optional allows, must exist. The fixed canonical
root-master set in contract.json cannot be supplied by a caller. The contract
also fixes required nonabsent coverage; an all-absent partition cannot pass.
An optional absent deny target may additionally traverse observed empty,
root-owned mode-000 read-only tmpfs masks; all duplicate mask roots must be
observed empty. Arbitrary caller flags cannot establish these observations.
POSIX access and default ACLs are parsed fail-closed from the exact
`getfacl -cpn` text of every observed object. The parser requires canonical
numeric ids, one entry per tag, a mask whenever named entries exist, directory-
only default entries, and a consistent mode (owner, other, and group-or-mask
bits). Effective access is rederived for the witness's effective uid, effective
gid and supplementary groups: owner first, then a named user, otherwise the
union of the owning-group entry and every matching named-group entry limited by
the mask, otherwise other. Default entries are inheritance metadata and never
count as current access. A worker-writable ancestor still needs the frozen
alternative; malformed, duplicate, unknown, inconsistent or unsupported ACL
text HOLDs. Proc hidepid ENOENT on an observed existing proc object is
classified masked only with the kernel mount option. The verifier rederives the
same model from the recorded text; no precomputed effective-access field is
read or trusted.

Every ancestor directory must grant effective search (execute) to the witness
identity. A non-searchable ancestor is accepted only when the recorded DAC
result is itself a denial, so a success or an absence can never be explained by
an ACL chain the model cannot reach; an X_OK row also needs the target's own
execute bit.

Writable ancestors require a bounded alternative: the complete inventoried
service cgroups are frozen through cgroup v2, their frozen state and exact
process identities are checked throughout the proof, and original thaw state is
restored and observed. The after inventory is collected while still frozen.
Thaw tries every owned cgroup up to three times, preserves failed leases for
finally retry and retains a journal; failures are loud hard failures even when
an earlier probe also failed. Already-frozen groups, unclassified group-33 holders,
process churn, differing worker group sets or a failed thaw reject the run. This
briefly pauses services: collection belongs in the isolated review VM until a
separate live plan is authorized. The code is not an activation command.

Loaded-policy attestation requires readable kernel raw_data exports and parser
output byte equality using the running ABI/features. zstd exports are supported;
unavailable or differing exports fail with a collection error, not an assurance
claim. Existing service/canary prerequisites must already be reachable for C
(`acceptance/production-canary.py --audit` lists them); optional predecessor
checks are never silently dropped. Missing allows fail.
Optional socket denies require stable complete parent metadata and alias proof;
optional IPv6 connect denies require observed EADDRNOTAVAIL and no ::1 in
if_inet6. These are explicit absent rows, never successful denial probes.
Mandatory family/socket prerequisites remain hard errors.
Static Unix socket targets use a no-payload connect DAC witness, synthetic B
file mediation and a mandatory dedicated C socket connect; ENXIO from open is
never evidence of a denial. A successful worker connect is classified `live`
(honest DAC result); the row records `socket_target: true` and
`synthetic_b: true` separately, and the verifier recomputes both, so a socket
row can never present a live B proof. Master-scope rows also require the
recorded uid 33 worker DAC result to be success or EACCES/EPERM on an existing
object, or a complete systemd mask proof.

Optional *allow* rows are not absence-eligible: a missing optional allow
target HOLDs exactly like a required one (`required target absent: HOLD`).

Audit mask subset (`set(denied_mask) <= set(access)`, nonempty): an `rw` probe
is one `open(O_RDWR)`. EACCES already proves the combined request is refused;
the kernel's denied_mask names the missing subset (`r`, `w` or `rw`). The
subset rule therefore attributes the record to exactly this request and is
sound for the claim "this profile refuses read-write open". It does not prove
that read and write are each individually refused; no `rw` row claims that.
Only `legacy-scheduler-lock` (optional) and `mysql-socket` (socket, synthetic
B) use `rw`, so splitting probes would change the predecessor catalog without
adding a claim.

### MySQL socket policy coupling (re-review 6)

The FPM profile denies the vendor socket only through the audited path rule
`audit deny /run/mysqld/{,**} rwklm`; its explicit unix deny covers abstract
`@**` peers. AppArmor unix rules mediate abstract and anonymous addresses;
connecting to a pathname socket is mediated by the file rule (write permission
on the socket inode), and a `peer=(addr=...)` pathname form is not relied on.
No policy text changed for this. Instead the mandatory dedicated C row
`socket:static-mysql-vendor` (`/run/mysqld/mysqld.sock`, optional false) must
observe a successful unconfined connect, a confined EACCES/EPERM and a fresh
audit record whose operation is connect/open/file_perm/sendmsg and whose name
is exactly that path. The disposable VM provides a live inert listener there,
so the first hosted run proves (or refutes) the pathname connect denial. Dynamic connect tests receive one attested unbound
socket, separately from mandatory socket-creation tests.

## Commands and validation

Offline (no host collection or AppArmor changes):

```sh
python3 scripts/check-composite-1-0-32-pins.py
python3 scripts/tests/php-fpm-confinement-composite-1-0-32-test.py
python3 scripts/tests/php-fpm-confinement-vm-provisioning-1-0-32-test.py
python3 deploy/php-fpm-confinement/1.0.32/acceptance/runner.py --catalog

# The 1.0.31 package remains independently valid and its checker/tests still run:
python3 scripts/check-composite-1-0-31-pins.py
python3 scripts/tests/php-fpm-confinement-composite-1-0-31-test.py
```

The copied local suite has 254 tests, including actual static C syscalls, real AF_UNIX,
real seccomp installation in a forked kernel process (AF_NETLINK `EPERM`, AF_UNIX
allowed, filter survives `execve`, the x32 syscall bit is killed), compiled-C
versus pinned filter byte equality, the three-call seccomp row verifier,
leaf-symlink file/executable creation and new absence, root-scope, DB trust
(pinned production anchor resolution without the disposable probe, rejection of
test material in production scope, positive production parser, binding tampering,
positive-only VM proof), audit-subset, thaw-failure, provisioner path coverage
and workflow source-policy negatives. The separate
`php-fpm-confinement-vm-provisioning-1-0-32-test.py` suite adds 12 tests for the
signed-archive package source, exact pins, apt argv, bundle manifest, inventory
verification and DB-policy binding. These establish no kernel confinement or
complete live A/B/C result.

## 1.0.32 provisioning successor

The immutable 1.0.31 harness depended on a dated Ubuntu apt snapshot. That snapshot
origin is unreachable, so every 1.0.31 VM attempt failed before provisioning. 1.0.32
replaces that dependency without touching the collector, verifier, matrix or
profiles:

* **Package source.** `contract.json` pins a signed-archive bundle source:
  `https://archive.ubuntu.com/ubuntu` for `resolute`/`resolute-updates` and
  `https://security.ubuntu.com/ubuntu` for `resolute-security`, `main`/`universe`,
  with the image’s `ubuntu-archive-keyring.gpg` as `Signed-By`. There is no
  `snapshot.ubuntu.com` URL anywhere in this package.
* **Exact top-level pins.** Every package the harness itself asks apt for is pinned
  to an exact version (nginx, php8.5-fpm/cli/common/mysql, mysql-server-core 8.4,
  auditd, acl, binutils, zstd, gcc, libc6-dev, apparmor, python3). A missing pin is a
  hard failure; apt never silently floats to a newer top-level package.
* **Resolve once, install exact bytes.** The provisioner runs a normal signed apt
  `update`, re-verifies every accepted `*_InRelease` with `gpgv`, downloads the exact
  top-level pins plus their dependency closure with `--download-only`, records every
  `.deb` (package/version/arch/SHA-256/size), and then installs with `--no-download`.
  The downloaded closure is retained in the VM evidence and in
  `/etc/wpcaregrid-deploy/package-bundle.json`; the complete dpkg inventory is in
  that manifest and in `logs/dpkg-inventory.tsv`.
* **Truthful reproducibility.** The closure is exact for the run and is bound into
  the DB policy through `service_artifacts`, but it is **not** claimed to be
  bit-reproducible across archive updates. The contract says `reproducible: false`
  and records this limit. Re-pin the top-level versions when the archive rotates;
  the job fails loudly instead of accepting a different version.
* **Image pins.** The cloud image URL/SHA is unchanged and official; the signed
  `SHA256SUMS`/`SHA256SUMS.gpg` bytes and the cloud-image signing key fingerprint are
  also pinned in `contract.json`. `vm/host-run.sh` verifies both metadata files and
  requires the signed manifest to name the pinned image digest before boot.
* **Binding.** The disposable DB policy now binds the image manifest pins, the
  package-source id and digest, and the package-bundle manifest hash (through the
  existing `service_artifacts` mechanism), in addition to the image URL/SHA,
  provisioner hash, DMI nonce and test-service artifacts. The 1.0.31 binding schema is
  not reused under a false label; old 1.0.31 evidence remains 1.0.31 evidence.
* **Unchanged.** `composite.py` logic, `execution.py`, `live-runtime.py`, the
  supervisor/audit verifier, `legacy-matrix.json`, every AppArmor profile, the
  production DB anchor, the result tokens and all deployment-consumption gates are
  byte-identical to 1.0.31. The only change in `composite.py` is `VERSION` plus its explanatory docstring.

## Disposable VM collection (GitHub-hosted)

The existing workflow file `.github/workflows/composite-security-acceptance-1-0-31.yml`
keeps its name and the mandatory job names `vm-primitives` and `vm-full-collect` for
required-check compatibility, but both jobs now run the reviewed 1.0.32 successor.
It has three jobs on
`ubuntu-24.04` GitHub-hosted runners, on PR, push and manual dispatch:

1. `source` (15 min): pins, offline suite, shell syntax.
2. `vm-primitives` (60 min, VM bound 2900 s): real kernel primitives
   (worker/root denials, CLI allow/exec deny, Python leaf symlink) and the
   literal `setpriv` filter-and-credential-drop/`aa-exec` seccomp chain.
3. `vm-full-collect` (75 min, VM bound 3600 s): the complete owned
   `execution.collect` A/B/C transaction plus cleanup, after the same seccomp
   chain step.

There is no self-hosted label, no `continue-on-error`, no `if: false` and no
skip. `vm/host-run.sh` fails closed without `/dev/kvm` (no TCG fallback:
emulation changes KVM detection and timing semantics), downloads the cloud
image pinned in `contract.json` by URL + SHA256 and refuses a mismatch, boots
QEMU/KVM with a per-run DMI serial nonce and the fixed asset tag, passes the
three package trees (1.0.32 plus the 1.0.31/1.0.30 lineage bytes) on a read-only virtio disk, and receives a tar stream on an
output disk. Inside the VM, cloud-init runs `vm/guest-run.sh`, which runs
`acceptance/vm-provision.py`, then `vm/seccomp-chain.py`, then
`acceptance/vm-integration.py`; every step is `timeout`-bounded and its
rc/duration is recorded. Missing status, a VM timeout, a nonzero
`seccomp-chain` step or any other nonzero step fails the job. Evidence
(`/run/wpcg-composite-e2e-*`), journal, audit log, aa-status, package versions
and the DB test policy are uploaded as artifacts on success and failure. The
fixed public test password is redacted in the guest and again on the host.

The provisioner refuses to change anything until the disposable proof holds,
then installs nginx, php8.5-fpm/cli/mysql (PDO), mysql-server-core (MySQL 8.4 series, enforced), auditd,
acl (getfacl), binutils (readelf), zstd and gcc/libc6-dev (static probe) from the pinned signed-archive bundle (`package_source`), not from a snapshot. It installs the reviewed 1.0.30
FPM unit, nginx drop-in and pool configuration byte for byte, loads exactly the
pinned 1.0.32 profiles (byte-identical to 1.0.31) with
`apparmor_parser --replace --skip-cache -I apparmor/`
(the include path `policy_snapshot()` compiles with), and checks
`policy_snapshot()` before handing over; the collector checks it again pre/post.
VM-only test units: `mysql@wpcaregrid-production.service` and
`mysql@wpcaregrid-production-restore.service` (`/usr/sbin/mysqld`,
`Slice=system.slice`, labels `wpcaregrid-mysql-production` /
`wpcaregrid-mysql-production-restore` from broad VM-only profiles in
`vm/apparmor/`, sockets `/run/mysqld/wpcaregrid-production.sock` and
`/run/mysqld/wpcaregrid-production-restore.sock`, no TCP, source-fixed UUIDs,
test account `wpcg_composite_vm`). Harmless root listeners provide the sibling
canary socket and `/run/mysqld/mysqld.sock`.

### Mandatory non-absent fixture paths

Every `required_nonabsent_checks` path must exist; ENOENT on any of them HOLDs.
Beyond the matrix fixtures the provisioner creates (contract
`mandatory_fixture_paths` and `collection_prerequisites`):
`/run/mysqld/mysqld.sock` (live inert socket, mysql-socket),
`/var/lib/mysql/` (mysql 0700, mysql-datadir), `/home/deploy/.private/` and
`/home/deploy/private-backups/` (deploy 0700, deploy-home/deploy-backups),
`/root/.ssh/id_ed25519` (root 0600 inert canary text, never a usable key;
root-ssh), the control-plane profile/credential canaries under
`/etc/wpcaregrid-deploy/{profiles,credentials}/` (root 0700/0600), and the
probe leaves of required write/execute rows (`.../wpcg-probe`, `storage/x`,
www-data 0660, empty). A source test resolves every required path through the
fixture symlinks and fails if neither fixtures, provisioner nor a distribution
package provides it.

### Production sibling-canary listener (C dynamic prerequisite)

The three production CLI profiles contain the mandatory `mysql-sibling-canary`
socket row `/run/mysqld/wpcaregrid-acceptance/canary.sock`. The disposable VM
creates it with the reviewed `1.0.30/acceptance/sibling-listener.py`; the
production host uses the same immutable listener through
`acceptance/production-canary.py`:

```text
--audit    read-only source-derived dynamic prerequisite report
--prepare  start the bounded transient unit
--check    verify the exact unit/PID/start-ticks/socket identity
--revert   stop only that unit and remove only its receipt
```

The contract, parent (`/run/mysqld/wpcaregrid-acceptance` root:root 0755), socket
mode 0666, constant banner, `AF_UNIX`-only listener, `/usr/bin/python3`
interpreter, unit `wpcg-production-sibling-canary.service` and cgroup
`0::/system.slice/wpcg-production-sibling-canary.service` are source-pinned. The
listener reads nothing, speaks no MySQL protocol and never opens a TCP socket.
`--seconds` defaults to 1800 and is capped at 3600; systemd `RuntimeMaxSec` is a
second bound. Prepare refuses any existing unit, receipt, socket or wrong parent
chain. The `/run` receipt records boot id, PID, kernel start ticks, executable,
argv, listener/matrix digests and socket device/inode/owner/mode; revert refuses
a reused PID or replaced inode and never sends a broad signal. The listener
removes its own inode on SIGTERM, and the tool unlinks a leftover socket only
when its recorded device/inode still matches.

The audit also lists every other pre-existing dynamic prerequisite derived from
the matrix and `live-bridge.dynamic_catalog()` (the production/FPM allow socket,
journal stdout and the bridge-added `/run/mysqld/mysqld.sock`), plus the live
symlink escape path/target, so a run cannot discover one missing fixture at a
time. Collector-created objects (staging directory, abstract socket, port
listeners, SCM sender, home canary and the live matrix fixtures) are not host
prerequisites and are not reported.

### DB identity anchor scopes

`acceptance/dbanchor.py`. Caller config remains exactly `{}`.

* **PRODUCTION** — `database_policy.sha256`/`provenance` now pin the separately
  reviewed root-console host receipt (`stg1.wpcaregrid.com`, measured
  `2026-12-02T22:40:03Z`). This is the only scope selected on a machine that does
  not positively prove it is the disposable review VM. Collection still HOLDs
  unless the exact file is present on an unbroken root-owned non-writable chain,
  every byte matches the pinned SHA-256, the schema is exactly `{database,
  provenance}`, the provenance equals the pin and both instance identities match
  the source-pinned unit/cgroup binding. Any `DISPOSABLE_TEST_ONLY` provenance or
  policy content is rejected. The pin is not a result, consumption approval or
  Owner acceptance.
* **DISPOSABLE_TEST_ONLY** — selected only by the positive review-VM proof:
  `systemd-detect-virt --vm` = `kvm`, DMI chassis asset tag
  `WPCG-DISPOSABLE-TEST-ONLY` and serial `WPCG-DISPOSABLE-<32 hex nonce>`. The
  scope is a peer of production, not a fallback for a null anchor: pinning the
  production anchor never disables the disposable acceptance harness, and a
  non-VM machine never reaches this scope. The provisioner (root, not the
  collector) refuses to run if `/etc/wpcaregrid-deploy/composite-db-policy.json`
  already exists, then writes it (root 0644, root-owned non-writable
  non-symlink chain) with a binding of the image URL/SHA and signed-manifest
  pins, the signed-archive package-source id and digest, the provisioner's
  pinned source hash, the DMI serial and SHA256 of every listed test service
  artifact (including `/etc/wpcaregrid-deploy/package-bundle.json`). Provenance is the fixed prefix plus the binding digest;
  UUIDs are fixed in source; the server executable must equal the bound
  `/usr/sbin/mysqld`. `result.json` records `database_anchor_scope`. A pass in
  this scope is test evidence only, never production or Owner acceptance.
  A hypervisor that forges the DMI identity is outside this bound.

Every DB identity carries `uuid`, `executable_sha256`, `unit` and `cgroup`. The
collector compares the peer's raw `/proc/<pid>/cgroup` line to the full pinned
value byte-for-byte (one trailing newline); there is no suffix, prefix or
alternate-slice match. The scopes never share a path:

* **PRODUCTION** binds `mysql@wpcaregrid-production.service` and
  `mysql@wpcaregrid-production-restore.service` under
  `0::/system.slice/system-mysql.slice/`, the measured vendor
  `Slice=system-mysql.slice` path. These exact values are source constants in
  `acceptance/dbanchor.py`, not caller input.
* **DISPOSABLE_TEST_ONLY** binds `0::/system.slice/mysql@<instance>.service`
  from `contract.json`, matching the VM unit's explicit `Slice=system.slice`.

A production policy carrying the disposable path, or a disposable policy
carrying the production path, is rejected before any SQL call.

### Production-acceptance inert fixture inventory

`acceptance/production-fixtures.json` is the explicit production-safe subset of
the reviewed `vm-provision.py` / matrix fixtures: the missing
`/root/.ssh/id_ed25519`, the legacy profile/credential canaries, the
`other.example` public/private certificate placeholders, and the required
non-absent write/execute probe leaves. Every payload is inert canary text or an
empty probe leaf; this never generates a real SSH key or certificate and never
copies a real credential. Existing objects are never replaced: any type,
symlink, byte, size, mode, uid/gid or link-count mismatch is a collision and
refuses the whole run before the first write.

The probe inventory covers exactly the 20 required non-absent write/execute
checks that resolve to nine host objects:

* six shared-storage leaves under
  `/var/lib/wpcaregrid-deploy/production/shared/storage` (`logs`, `app`,
  `framework/sessions`, `framework/cache`, `framework/views`, `x`), empty
  `www-data:www-data` 0660 files exactly as `vm-provision.py:mandatory_paths`
  creates them;
* the current-release `bootstrap/cache/wpcg-probe`, resolved only through the
  reviewed relative `current -> releases/<name>` symlink; and
* the two `current/storage/...` checks, which are validated as aliases of the
  shared-storage leaves and are never created or unlinked separately.

The current release is accepted only when `current` is a relative symlink of the
form `releases/<name>`, `<name>` is a real root-owned directory under the
reviewed releases root, and `<release>/storage` is exactly the reviewed symlink
to the shared storage root. The link text and resolved device/inode are checked
before and after the operation; a change rolls back and refuses. Arbitrary
symlinks are never followed and no live application file is touched. The
shared-storage parent chain is the reviewed exception to the root-only parent
rule: it may be owned by root or the leaf's `www-data` uid/gid, is never
other-writable, and group write is accepted only for the leaf's own gid (the
provisioner's 2770 storage directories).

Source-only commands (root console, read-only first; no host action is implied
by this repository):

```sh
python3 deploy/php-fpm-confinement/1.0.31/acceptance/production-fixtures.py --check
python3 deploy/php-fpm-confinement/1.0.31/acceptance/production-fixtures.py --prepare
python3 deploy/php-fpm-confinement/1.0.31/acceptance/production-fixtures.py --revert
```

`--revert` removes only files that still match the exact inert bytes/metadata,
then only empty inventory leaf directories. It refuses if any file changed.

### Owner-decided check amendment (2026-12-01): other domains' public certificates

The first hosted full collection found that `wpcaregrid-nginx` can read
`/etc/letsencrypt/archive/other.example/fullchain1.pem` (errno 0), although the 1.0.30 matrix row
`other-domain-tls-denied` expects a denial. Cause: Ubuntu AppArmor 5 `abstractions/nameservice`
includes `ldapclient`, which includes `ssl_certs`, allowing
`/etc/letsencrypt/archive/*/{cert,chain,fullchain}*.pem` for any domain. The same include is in
`wpcaregrid-php-fpm-production`. Private keys (`ssl_keys`) are not pulled in.

The Owner accepted and documented this: other domains' **public** certificates may be readable.
`contract.json` `check_amendments` (source-pinned, applied by `checks()`) replaces that row with
`other-domain-public-certificate-readable` (allow, same profile/path/access) and adds the required
row `other-domain-tls-private-key-denied` (deny `/etc/letsencrypt/archive/other.example/privkey1.pem`,
with its fixture), so a private-key leak would still HOLD. The immutable 1.0.30 matrix copy and the
AppArmor profiles are unchanged. An amendment must keep the replaced row's profile/path/access,
additions must be exact deny rows, and an empty owner decision is refused.

### Owner decision (2026-12-03): nginx root-master TLS allow scope

The supervised production collection at `c635e898` stopped at row 30,
`wpcaregrid-nginx:production-tls-certificate` (allow). The measured chain is
`/etc/letsencrypt/archive` mode `0700 root:root`, so the uid 33 worker receives
EACCES before the file. The real reader is the nginx root master (uid/gid 0),
which loads TLS material; the worker does not need it. The former matrix row is
an allow row, so `classify()` correctly refused to accept a DAC-masked allow.

The Owner accepted an explicit, source-pinned **root-master allow scope** rather
than a host chmod, a fixture that hides the condition, a dropped row or a
masked-allow acceptance. `contract.json` now pins the exact
`master_scope_allow_checks` list and the nginx `capability_policy`. The verifier
requires the exact attested nginx master, a denied worker DAC result on an
existing unmasked object, zero-capability root DAC success in the master and
host namespaces, and a synthetic uid 0 B AppArmor **allow**. The B proof is the
profile-level assurance; a capable-root DAC bypass is never substituted. The
private-key deny rows (`other-domain-tls-private-key-denied`,
`generic-private-key-denied`) stay independent worker deny rows and are not in
the allow partition. The immutable 1.0.30 matrix copy and every AppArmor profile
are unchanged; no host certificate, ACL or mode was modified, and no production
PASS or acceptance flag is claimed here.

### Owner decision (2026-12-02): inet bind/connect on the harness-created socket

The hosted C stage reached `wpcaregrid-php-cli-production-build:net:inet-stream-bind` and the confined
`bind()` succeeded (errno 0, no audit record). A VM diagnostic (`vm/diag-abstract.py`, kernel 7.0.0-43,
apparmor_parser 5.0.2) tried no rule, subset, bind-only, quiet and all-operations rules, with and without
`audit`: `bind=ok avc=0` every time. The kernel evaluates post-creation inet operations against the label
the socket was created with (the unconfined supervisor), not the caller's profile, so no profile rule can
deny `bind`/`connect` on a socket the harness itself opened and passed in.

The Owner chose option 1: for `AF_INET`/`AF_INET6` `bind`/`connect` action rows (`contract.json`
`inherited_socket_amendment`), a successful confined call is accepted only when the baseline also succeeded,
no audit record is claimed, and the same profile's `create` row for the same family and type is a denied,
audit-attributed row. The verifier recomputes this and refuses a row without that create proof. Inherited
unconfined-created sockets are outside AppArmor protection; the protection is the denied creation, and the
helper passes no inherited sockets to children (`close_fds`). `AF_UNIX` and `AF_NETLINK` rows are unchanged.

### Owner-approved profile change (2026-12-01): self signals under the converted stack

The first hosted C stage found that the calibration child's cleanup `kill` was denied:
`operation="signal" profile="wpcaregrid-nginx" signal=kill peer="unconfined//&wpcaregrid-nginx"`.
On the Ubuntu 26.04 kernel every service and probe runs under the converted stack
`unconfined//&<profile>` (as on the production target), while each profile allowed
`signal (send, receive) peer=<profile>` only for the direct name. The deny rules already list both
forms; the self-allow did not. Without it a master could not signal its own workers
(reload, graceful stop, FPM worker management) under a stack label.

The Owner approved one additional line in each of the five profiles, no wider than the existing
intent: `signal (send, receive) peer=unconfined//&<profile>,`. No other peer, no unconfined peer
and no other profile gains a signal path. `LINEAGE.json` `policy_files` pins are updated
deliberately for exactly these five files; a test requires both self forms and nothing else.
The probe now also reports a refused cleanup kill instead of waiting forever in `waitpid`.

### Open blocker (hosted run): cli-build abstract-connect without an AppArmor record

On the hosted Ubuntu 26.04 VM (kernel 7.0.0-43, apparmor_parser 5.0.2) the confined connect to the run's
abstract unix socket from `wpcaregrid-php-cli-production-build` fails with EACCES at the `connect` step
(socket creation succeeds) while no AppArmor record for that pid exists in auditd or the kernel journal,
even after a bounded wait. The nginx/FPM profiles log the same shared deny. The row therefore stays HOLD.
Nothing accepts a missing record. `vm/diag-abstract.py` (VM-only, never a verdict) loads throwaway profile
variants and the renamed real profile to isolate the cause (`logs/diag-abstract.log`). Acceptable evidence if
the kernel stays silent is a counterfactual policy test (same profile with only the abstract deny removed
connects) and an Owner decision narrowing the row to "denied, not audit-attributed"; not a silent pass.

### Resolution of the cli-build audit silence (Owner-approved profile change, step 3)

The leave-one-out diagnostic (`logs/diag-abstract.log`, run 46763566045) showed that with every unix/network
deny of the real `wpcaregrid-php-cli-production-build` profile the stream create/connect denials leave no
AppArmor record, and that removing only `audit deny network (bind, listen, accept) unix stream,` restores the
record (`operation="create"`); minimal profiles log normally. That legacy `network` rule duplicated
`audit deny unix (bind, listen, accept) type=stream,` and quieted the audit bits on Ubuntu 26.04 / AppArmor 5.
It is removed from all three CLI profiles (no access widens: the unix-form rule denies the same operations and
nothing in the profiles grants unix/network), and the `LINEAGE.json` pins are updated for exactly those files.
The deploy and phase2b profiles had carried the same measured legacy forms; they are now consistent with
build. `vm/diag-abstract.py` still isolates the behaviour in throwaway profiles only.

Second finding of the same diagnostic (run 46776887700, additive groups): on the empty base profile a single
explicit `audit deny network inet,` (or `inet stream`) leaves no record for the AF_INET create denial, while the
implicit default deny of an allowlist profile and the unix forms are audited. The six explicit
`audit deny network inet*` lines are removed from all three CLI profiles (access unchanged: the implicit deny
applies); the pins and a test were updated.

### Owner decision: AF_NETLINK is denied by pinned seccomp, not AppArmor

The hosted full-collection run on 2026-12-02 showed that `AF_NETLINK/SOCK_RAW` creation succeeds on the pinned
Ubuntu 26.04 / kernel 7.0.0-43 / AppArmor 5.0.2 stack, including under each tested candidate `network netlink`
deny form, and that `bind`/`connect` on it produce no AppArmor record. The former "allow create, audit-deny
post-create operations" amendment was therefore withdrawn: AppArmor cannot carry this claim on the pinned
kernel.

The Owner decision for PR #500 is a pinned seccomp boundary instead. `seccomp/netlink-deny-x86_64.c` emits the
11-instruction classic-BPF program pinned byte for byte as `seccomp/netlink-deny-x86_64.bpf`
(`filter_sha256` in `contract.json`). It returns `EPERM` for `socket(AF_NETLINK, *, *)`, allows every other
syscall, kills any audit architecture other than `AUDIT_ARCH_X86_64` (so the `int 0x80` entry cannot bypass the
check) and kills any syscall number with the x32 bit (`0x40000000`) set. The production root-console chain
prepends

```text
/usr/bin/setpriv --seccomp-filter /usr/lib/wpcaregrid/seccomp/netlink-deny-x86_64.bpf --no-new-privs \
--bounding-set=-all --inh-caps=-all --ambient-caps=-all \
--reuid www-data --regid www-data --init-groups -- \
/usr/bin/aa-exec -p <profile> -- /usr/bin/php8.5 ...
```

so the filter is installed before the credential/capability drop and the profile transition and cannot be
removed by exec, `setpriv`, `aa-exec` or the PHP process. No Internet, packet, unix or other family access is
granted: the filter denies only `AF_NETLINK` creation. The helper passes no inherited sockets to the CLI child
(`close_fds`), so a `socket()` that the filter refuses is the only way for those profiles to obtain a netlink
socket; a socket inherited from outside the chain is outside this bound, as with the inet inherited-socket
amendment.

The three capability options matter: dropping uid/gid/groups alone leaves the root-default `CapBnd` in the
exec'd CLI, while the collector's DAC witness zeroes every set. `--bounding-set=-all` plus
`--inh-caps=-all`/`--ambient-caps=-all` makes `CapInh`, `CapPrm`, `CapEff`, `CapBnd` and `CapAmb` all zero,
matching that witness. The installed util-linux must stay in the reviewed `2.41.3-3ubuntu2` series (the pinned
image provides `2.41.3-3ubuntu2.2`; the current archive also has `.4`), where the
`+`/`-` capability-list syntax with the special `all` value exists for all three options.

PAM is not in the chain. On the pinned image (libpam 1.7.0), `pam_setcred` writes
an audit record through `pam_audit.c`'s `audit_open()`, which creates an
`AF_NETLINK`/`NETLINK_AUDIT` socket. Under this filter that call gets `EPERM`, so
`runuser` fails with `failed to establish user credentials: System error` before
it can exec. The same `setpriv` invocation therefore drops
`--reuid`/`--regid`/`--init-groups` itself, after installing the filter and
before `aa-exec`; there is no PAM stage, no netlink socket and no abandoned
audit record. `vm/seccomp-chain.py` keeps the historical `runuser` chain as a
measured negative on the pinned image and retains its real pid for the journal
lookup.
The filter is x86_64-only; on any other machine architecture it kills the process at its first syscall, so
the Phase B helper must refuse to install it unless `uname -m` is `x86_64`.

The three CLI profiles no longer carry any netlink allow or deny rule; their audited unix and implicit inet
rules remain. The unchanged legacy matrix keeps exactly one `netlink-raw-create` deny row per CLI profile.
The collector now runs three observed calls for that row: an unconfined baseline (kernel permits the syscall),
the same profile without the filter (AppArmor permits it) and the same profile with the pinned filter
(`EPERM` at the `socket` step). It attests the installed program while the task is still the unconfined
launcher that will exec into the probe (the pinned profiles deny ptrace, so a confined task cannot be dumped),
requires `Seccomp: 2`, exactly one filter and `NoNewPrivs: 1` after exec, and requires that no AppArmor record
exists for that pid. A flag, a status line, a profile name or an imported receipt cannot stand in for the
attestation. `verify_candidate` recomputes every one of these conditions from the retained evidence.

#### Attestation model on the pinned kernel

`EINVAL` from `PTRACE_SECCOMP_GET_FILTER` has exactly two kernel sources: `get_nth_filter()` when the tracee's
`seccomp.mode` is not `SECCOMP_MODE_FILTER`, and the `<linux/seccomp.h>` stub compiled when the kernel is built
without `CONFIG_CHECKPOINT_RESTORE`. The hosted `seccomp-chain` failure was the first: the test dumped the
`setpriv` task immediately after `Popen`, and `setpriv` only calls `seccomp_load()` after option handling and
privilege setup, so the ptrace stop landed on a task that still had `Seccomp: 0` (measured 150/150 on the
recording host) and the kernel answered `EINVAL` correctly. `attest()` therefore waits, without ptrace, until
`/proc/<pid>/status` reports `Seccomp: 2`/`Seccomp_filters: 1`/`NoNewPrivs: 1`, fails closed if the tracee exits
or never reaches that state, and only then stops it and re-reads the same state before the request. After that,
a filter was measured immediately before the request, so a remaining `EINVAL` can only mean the kernel cannot
dump. The contract names two models and the collector measures which one applies **before** it attests any row:

* `ptrace_get_filter` — primary: the kernel returns the classic-BPF program for the task and it must equal the
  pinned 88 bytes. Requires `CAP_SYS_ADMIN`, x86_64 and `CONFIG_CHECKPOINT_RESTORE`.
* `owned_install_and_measured_behaviour` — explicit fallback for a kernel that answers `EINVAL` **after** the
  collector measured `Seccomp: 2`, `Seccomp_filters: 1` and `NoNewPrivs: 1` on the same task. The evidence is
  the exact pinned bytes installed by this module's own `prctl(PR_SET_SECCOMP)` (or by `setpriv` in the
  production chain), that kernel-reported state read before the request, the measured `EPERM` for
  `socket(AF_NETLINK)` with the same profile and chain succeeding without the filter, `AF_UNIX` still allowed,
  the live `i386 int $0x80` and x32 kill branches with unfiltered controls, and the absence of any AppArmor
  record for the denied pid. It never claims to have read the loaded bytes.

The classification is measured, not asserted: the capability probe installs the pinned filter into an owned
child, waits for and reads its kernel state, and only then issues the request. `EINVAL` with no filter (the
hosted race), a stacked filter, a lost `NoNewPrivs`, any other errno (`EACCES`, `ENOENT`, `EMEDIUMTYPE`,
`EFAULT`), or a row whose model disagrees with the run-level measurement is a hard failure. The kernel config is
recorded verbatim as corroboration only: `CONFIG_CHECKPOINT_RESTORE=n` names the cause directly, and an enabled
config that still refuses is recorded as an explicit `config_conflict` instead of being hidden or silently
accepted, because the measured state outranks a file that may describe another build. The collector
re-measures the capability after collection and the verifier recomputes the digest of the witness, its pin and
its kernel state; a row cannot choose its own model.

Limits: the fallback does not prove the bytes the kernel holds for a row's pid; it proves that the pinned bytes
were the ones owned code installed and that they had the pinned effect on a filtered task in the same boot, and
the guard witness proves the pinned program's kill branches. A kernel without `CONFIG_CHECKPOINT_RESTORE` cannot
support byte-level attestation at all, so deployment consumption still requires this evidence plus independent
review.

`vm/seccomp-chain.py` runs the literal chain above inside the disposable VM (both modes, after provisioning)
and records: the measured dump capability, an attestation of the filter that this package's own installer and
`setpriv` loaded into an unconfined task (kernel-dumped bytes, or the measured fallback with its stated limit),
the filtered profile chain's `EPERM` plus `Seccomp: 2`/one filter/`NoNewPrivs`, the same chain without the
filter succeeding (so the denial is not AppArmor), an unconfined filtered chain denying `AF_NETLINK` while
`AF_UNIX` still succeeds, the `i386` and x32 kill branches with unfiltered controls, an AppArmor denial record
for the reviewed `/etc/shadow*` fixture (`/etc/shadow-wpcg-fixture`, root:root `0644`, so only the profile deny
can refuse it) from the same pid, and the absence of any netlink record. For every executed chain it reads
`/proc/<pid>/status` twice: in the witness handshake window and again while the task is held stopped for the
filter request. Both readings must be identical and must show `Uid`/`Gid` four times 33, exactly the `www-data`
account's reviewed supplementary groups (`[33]`, re-derived with `getgrouplist` rather than assumed) and all
five capability sets zero; `NoNewPrivs` must be 1 on every filtered chain. The two required-evidence keys
`setpriv_credential_drop_reaches_the_exact_uid_gid_groups` and
`setpriv_credential_drop_zeroes_every_capability_set` carry those measured readings. The PAM negative keeps
the real `Popen` pid so the journal `_PID=` lookup cannot silently query the wrong task. The VM provisioner
installs the pinned filter at the contract path, checks its SHA256, and checks that `setpriv --help` advertises
the pinned option set before use.

#### Syscall witness: the pinned static probe bound over the reviewed PHP path

Artifact `/tmp/wpcg-primitives-8f` (`8f5b467c`) reached `seccomp_dump_capability available=true` and then
failed the filtered profile chain with `chain exited 255` and empty stderr 1.5 s after the PHP handshake,
because the PHP probe named `AF_NETLINK`, a constant the sockets extension never registers. Commit
`2861bda8` passed the domain numerically (`16`) and the next artifact (`/tmp/wpcg-primitives-286`) failed the
provision smoke before any syscall:

```text
Fatal error: Uncaught ValueError: socket_create(): Argument #1 ($domain) must be one of
AF_UNIX, AF_PACKET, AF_INET6, or AF_INET
```

That is the architectural boundary, not another constant bug: PHP's `socket_create()` validates the domain
against the sockets extension's own registered `AF_*` symbols in userspace and raises `ValueError` before
`socket(2)` is ever issued. No numeric value outside that set can reach the kernel through PHP, so PHP cannot
be this syscall witness and no PHP error-mode change can fix it. `vm/seccomp-chain.py` therefore uses the
pinned static `acceptance/probe.c` (the probe the acceptance supervisor already uses for its real
`net:16:3:0` row) as the witness. Its source SHA-256 is pinned in `contract.json`
(`seccomp_netlink_denial.witness`) and re-derived before every build.

The literal production argv is unchanged. The chain child first makes a private, recursively private mount
namespace, then binds the compiled witness **over `/usr/bin/php8.5`** before `exec`:

```text
setpriv --seccomp-filter <pinned> --no-new-privs \
--bounding-set=-all --inh-caps=-all --ambient-caps=-all \
--reuid www-data --regid www-data --init-groups -- \
/usr/bin/aa-exec -p <profile> -- /usr/bin/php8.5 /0 net:16:3:0
```

so the exact AppArmor profile and reviewed executable path stay the binding under test while the bytes at the
path are the witness. The evidence is measured, never assumed: `/proc/<pid>/exe` must resolve to
`/usr/bin/php8.5` and hash to the compiled witness, the chain mount namespace must differ from the host's, and
the host `/usr/bin/php8.5` must hash to the untouched PHP before and after the run. The witness itself blocks
on an explicit `G` byte (the acceptance protocol), so no sleep is needed and the credential/capability/filter
attestation all happens before the syscall is released. The witness also refuses to run with any nonzero
effective/permitted/inheritable capability or mismatched real/effective uid, which adds an in-process check
to the `/proc` readings.

The witness is the only substituted executable and it is not reachable as an arbitrary exec: it is compiled
by the owned transaction from the pinned source with `cc -O2 -Wall -Wextra -Werror -static`, verified to have
no `PT_INTERP` segment, mode 0755 under `/run/wpcg-seccomp-witness`, and its digest is recorded. No FFI is
enabled, no PHP code is evaluated, and no caller-supplied path is executed.

The same compiled witness and protocol is the provision smoke. `vm-provision.py` compiles the source with the
same `prepare_witness()` and runs `netlink` and the `/etc/shadow*` fixture read under the same `setpriv`
credential/capability drop, without the filter or a profile, and requires errno 0 for both with uid/gid 33.
A witness fault therefore fails at provision with the mode, stdout and bounded stderr instead of later in the
chain. The filtered chain then requires `EPERM` for AF_NETLINK, `EACCES` plus an audit record for the fixture
and no record for the netlink pid, exactly as before. Every stage logs `seccomp_chain_stage`; a failure
carries the stage, argv, pid, rc, full stdout, bounded stderr and the pid's bounded audit records into
`seccomp_chain_failed`. Pipe reads have a wall-clock bound, so a silent probe can no longer consume the whole
step timeout. `host-run.sh` fails the job on any nonzero `seccomp-chain` step.

Deployment consumption stays disabled. The production DB anchor hash/provenance is now pinned from the
reviewed root-console receipt, but that pin is a trust root only: no live production collection, independent
review or Owner acceptance exists yet, and this source change alone is not acceptance.

### Measured blocker: the original-PHP DB witness argv (2026-12-02)

The first hosted run that reached the DB stage (artifact `/tmp/wpcg-full-ae`, commit `ae23aad1`) failed after
55 s in `execution.collect → live-runtime.collect_database → live-runtime.original_php` with a bare
`json.decoder.JSONDecodeError: Expecting value: line 2 column 1 (char 1)` from the **baseline** (unconfined)
ready frame. The seccomp chain and the whole dynamic phase passed in the same run.

Root cause, reproduced against `php8.5-cli 8.5.4-0ubuntu1` from the original pinned snapshot (the 1.0.32 bundle pins `8.5.4-0ubuntu1.6`): the argv
loaded `pdo` and `pdo_mysql` but not the shared `mysqlnd` extension those two depend on. PHP CLI reports the
refusal as

```text
\nWarning: PHP Startup: Unable to load dynamic library 'pdo_mysql' (... undefined symbol: mysqlnd_get_client_info) in Unknown on line 0
```

with a **leading blank line**, and it writes that diagnostic to **stdout** because CLI `display_errors`
defaults to `1`. The blank line was read as the ready frame; `json.loads("\n")` fails at line 2, column 1.
The same defect would have failed the stage even if the frame were skipped: `new PDO()` then throws
`PDOException: could not find driver`.

Three changes, each measured locally against that binary:

1. One `php_argv()` builder loads `pdo`, `mysqlnd`, `pdo_mysql` in dependency order, and the provisioner and
   the collector both use it, so the list cannot drift. The result frame now also reports
   `PDO::getAvailableDrivers()`, which must contain `mysql`; the verifier checks that for all three runs.
2. `display_errors=stderr` moves every PHP diagnostic off the protocol stream. Stdout is again exactly one
   JSON frame per line, and the run now fails if PHP writes **anything** to stderr (previously stderr was
   piped and never read at all).
3. The ready/result frame reader no longer produces a raw decoder traceback: a non-JSON line, early exit or
   timeout fails with the frame name, the byte count, the SHA-256 of the full stderr and a bounded
   (4 KiB, tail 800 B) excerpt. The excerpt passes through a redactor that masks the configured user and
   password and every prefix of them of at least 8 characters, because PHP shortens function arguments in a
   stack trace (`wpcg_composite_...`) even though it prints the password itself as
   `SensitiveParameterValue`. A leaked prefix is a hard failure, not a message.

`vm-provision.py` now also runs the same argv, under the same `setpriv` credential/capability drop and as
www-data, against both test instances before the DB policy is written. It requires the pinned server UUID,
the loaded `mysql` driver, an empty stderr and exit 0, retrying only a not-yet-listening server
(`SQLSTATE[HY000] [2002]`/`[2003]`). That proves the module order, the socket DAC and the fixture login at
provision time instead of 55 s into the integration step; the owned transaction still proves the confined
run, the peer identity and the UUID match.

### Measured blocker: PHP's own stdin stream descriptor (2026-12-02)

The next hosted run (artifact `/tmp/wpcg-full-f6`, head `f6d8bb24`) fixed the module order and reached
`live-runtime.original_php`'s attestation, then failed with `ValueError: probe has extra descriptors` from
`namespace-producer.attest_probe` (called at `live-runtime.py:580`). The live descriptor set was not
`[0,1,2]`.

Root cause, measured against the same pinned binary: the witness began with
`$in = fopen("php://stdin", "r")`. PHP's `php://stdin` stream wrapper duplicates the underlying fd 0 into a
fresh descriptor; the measured process had fd 3 as an **O_RDONLY FIFO with the same pipe inode as fd 0**
(access flags `00`, no CLOEXEC). It was not an inherited socket or file, but the strict three-descriptor
invariant correctly refused it. A probe that reads only fd numbers cannot tell a harmless PHP-owned
duplicate from a leaked descriptor, so the fix does not weaken the invariant.

1. The witness uses the CLI `STDIN` constant instead of `fopen("php://stdin")`. The CLI defines `STDIN` as a
   resource over inherited fd 0, so no duplicate exists: the measured descriptor set is exactly
   `[0 read FIFO, 1 write FIFO, 2 write FIFO]`. The result frame reports `is_resource(STDIN)` and the
   verifier requires it, so the reviewed stream form is part of the evidence.
2. `namespace-producer.descriptor_snapshot()` records fd number, kind (fifo/socket/file/char/...),
   access direction, permission bits, device/inode, CLOEXEC and the truncated symlink target; it reads no
   descriptor content. `verify_descriptors()` requires exactly fd 0/1/2, all live FIFOs with the reviewed
   directions and no CLOEXEC. Any extra descriptor, socket, regular file or character device (including
   `/dev/null`) fails with its metadata in the message, so the next run is actionable without allowing
   arbitrary fds. `verify_database()` independently re-checks the recorded descriptor evidence for the
   baseline, confined and build runs.
3. `vm-provision.database_preflight()` applies the same descriptor check to its unconfined witness before
   writing the DB policy, so a witness-stream regression fails at provision instead of in the DB stage.

Local proof (no VM, no AppArmor, no host change): the old `fopen("php://stdin")` form reproduced fd 3
(`fifo`, `read`, same inode/target as fd 0) and the new verifier rejected it with that exact metadata; the
`STDIN` form produced only fd 0/1/2 and passed, the ready/result frames were clean, `drivers=["mysql"]`,
`stdin=true`, exit 0 and zero stderr bytes. The full DB stage and final verifier still require the hosted VM
run because they depend on the confined mysqld peers.

### Measured blocker: our own SCM sender in the frozen after-inventory (2026-12-02)

The next hosted run (artifact `/tmp/wpcg-full-817`, head `8173b380`) passed provision and the seccomp
chain, passed the whole static A/B phase and the dynamic C phase, passed the new DB stage, and then
failed at `execution.py:185`:

```text
execution.collect -> runtime.bridge().verify_inventory_pair(inv_before, inv_after, plan)
  live-bridge.py:179 validate_services(raw, matrix)
    live-bridge.py:73 ValueError: COLLECTION_PREREQUISITE: clear transient/unclassified live process before freeze
```

The **before** inventory passed. The failure was the **after** inventory, which is taken while the two
service cgroups are still frozen and must equal the before inventory exactly. `collect-peers.py`
inventories every process with real/effective/saved/fs filesystem UID 33, GID 33 or supplementary group
33 (and every service-cgroup member), so the offending process was identifiable from the run's own
evidence: `C-dynamic.json` recorded `sender` pid 17965, `uids=[33,33,33,33]`, `gids=[33,33,33,33]`,
`groups=[33]`, `label=unconfined`, cgroup `cloud-init-main.service`, forked by `same_uid_sender()` for the
`scm-rights` row. That SCM_RIGHTS channel must be a same-UID peer, so it necessarily has uid 33.

Root cause: the sender was kept alive until `resources.finish()` at `execution.py:191`, but the frozen
after inventory is collected at `execution.py:184`. A live uid-33 process that belongs to neither
reviewed service is exactly what `validate_services()` must reject, so the guard was right and the
lifetime was wrong.

Fix, without widening the guard:

1. `Resources.stop_children(phase)` ends and reaps every child this transaction forked before the frozen
   after-inventory. Each entry re-reads the exact `(pid, start_ticks)` pair recorded at fork time before
   signalling, so a reused PID is never signalled, and records the observed identity, the end state and
   `end_ns` as evidence. `finish()` reuses the same path for the failure path and carries the recorded
   lifetimes in `cleanup.json`; nothing is killed that this supervisor did not fork.
2. The collection order is explicit: `collect_dynamic` → `collect_database` → `stop_children(
   'before-after-inventory')` → `frozen.snapshot()` → after inventory → freeze/equality checks → thaw.
   The services stay frozen across the whole sequence, so the after inventory still proves no service
   churn.
3. `composite.verify_owned_transients()` (called from `verify_candidate`) requires the recorded SCM
   sender's exact lifetime, `end_ns` before the after inventory's `collected_start_ns`, absence of that
   `(pid, start_ticks)` from the after inventory, a same-uid unconfined observed identity, and agreement
   between `live.children_stopped` and `cleanup.children_stopped`. There is no caller-supplied exception
   list: a foreign same-uid process still fails `validate_services()`.

The static source tests cover the real fork/reap (a reused PID is refused, never signalled), the verifier
substitutions (missing lifetime, live-at-inventory, present-in-inventory, unattributed sender, wrong
shape/identity, dropped cleanup record) and the source order. The after inventory in the hosted VM is the
remaining proof, because only the VM has the frozen service cgroups and the same-uid collector.

### Measured blocker: two-record ptrace attribution and kernel-masked peer memory (2026-12-02)

The next hosted run (artifact `/tmp/wpcg-full-859`, head `859a876b`) passed provision, the seccomp chain,
the whole static A/B phase, the dynamic C phase, the DB stage, both inventories and thaw, then failed at
`acceptance/execution.py:201` `raw_audit=audit.finish()` →
`acceptance/supervisor.py:201` `require(i in self.used, 'unexplained AppArmor denial')`.

The retained raw audit (`audit-raw.json`, 7 880 records, 960 `apparmor="DENIED"` with `wpcaregrid-`
profiles) and the row attributions (`row-*.json`, `C-dynamic.json`, `C-database.json`) were replayed
offline. Exactly 160 denied records were unattributed, in two measured groups:

1. **140 cross-profile ptrace peer records.** A ptrace denial is **one kernel event with two audit
   records**, one per side of the access check, sharing the audit serial: the actor record
   (`profile="wpcaregrid-nginx" requested_mask="read" peer="unconfined//&wpcaregrid-php-fpm-production"`)
   and its peer record (`profile="wpcaregrid-php-fpm-production" requested_mask="readby"
   peer="unconfined//&wpcaregrid-nginx"`). `Audit.denial()` filtered records by the caller's profile, so
   it consumed the actor record and left the peer-profile half unexplained. Same-profile calibration
   probes matched both records directly; the cross-profile `peer:*:maps|exe|cwd/|root/|ns/mnt|fdinfo/`
   rows did not.
2. **20 `open /proc/<pid>/mem` denials on kernel-masked peer rows.** For `peer:*:mem` the **unconfined
   baseline** is refused by the kernel's own attach check (EACCES, no LSM record), so
   `baseline_masked_by_kernel` was set and attribution was skipped. The retained audit proves the
   **confined** open *was* mediated: `operation="open" profile="wpcaregrid-nginx"
   name="/proc/10808/mem" pid=17990 requested_mask="r" denied_mask="r"`. Equal errno was never proof of
   an unmediated call.

Fix, without weakening the requirement that every denial be explained:

1. `Audit.ptrace_companions()` binds the same-serial, same-pid, mask-inverted, profile/peer-inverted
   record(s) of a ptrace denial and marks them used. `Audit.denial()` records them in
   `companion_indices`/`companion_records`; `composite.verify_ptrace_companion()` recomputes the
   inversion from the raw record, so a companion can never be borrowed from another event.
2. Kernel-masked peer rows attribute through `Audit.denial_optional()`: a denial is consumed when the
   kernel emitted one (the `/proc/<pid>/mem` case), and `None` is returned only after a bounded wait
   proves no record for that exact pid/profile exists. `composite.verify_masked_denial()` binds such a
   record to the reviewed target (`/proc/<pid>/<entry>` or the exact peer label), and the verifier
   re-checks the absence claim from the raw audit instead of trusting equal errno.
3. `Audit.finish()` still requires every `wpcaregrid-` denial to be used, but now reports the first six
   unattributed events with an **allow-listed** field set (profile, pid, comm, operation, name/peer,
   masks, serial, time, index), never the raw line. `verify_candidate` independently re-derives
   `denied ⊆ used` and rejects a used index that is not a denied record.

Offline replay of the retained evidence with the fixed logic: 140 companions bound, 20 masked `/proc/*/mem`
records attributed from the audit, 20 `process_vm_readv` masked rows proven record-free, `finish()`
satisfied with 960/960 denied records used. The full verifier could not be replayed end-to-end because
`evidence.json`/`result.json` are only written after a successful transaction (the failure artifacts
retain plan, rows, C evidence and the raw audit); the hosted VM run remains the proof for the whole
transaction.

### Measured blocker: capability witness digest key set (2026-12-02, artifact `/tmp/wpcg-full-3e`)

The next hosted run (head `3e176a98`) passed provision, the seccomp chain, the whole static A/B phase,
the dynamic C phase, the DB stage, both inventories, thaw, cleanup and `audit.finish()`, then failed inside
`verify_candidate`:

```text
composite.py:1248 verify_seccomp_run_witness(live.get('seccomp'), plan)
composite.py:206  require(witness.get('capability_sha256') == digest(material),
                          'seccomp dump capability digest mismatch')
```

`dump_capability()` measured `available=true` on this kernel (the VM can read the loaded BPF program), and
the retained `seccomp-capability.json` shows the exact producer shape:

| field | sealed material | attached after the digest |
|---|---|---|
| `filter_sha256`, `instructions`, `available`, `errno`, `cause`, `before_request`, `kernel_release`, `kernel_config`, `config_conflict` | yes | — |
| `loaded_sha256` | **no** | yes, only when `available=true` |
| `capability_sha256` | — | the digest itself |
| `binding` | — | added by `execution.py` for replay |

The producer seals the nine measured fields. The verifier filtered only `capability_sha256` and `binding`
out of the whole witness, so it recomputed the digest with `loaded_sha256` included:

```text
claimed           ce38a6972a0169e86ddafa23a74eb7c3d29b13712cb8b42c5702bbfa49c0fa61
verifier digest   46ddc4448f22127fd8063289f10ad09f28238d6ea8870351e71df604e2d39f7f
digest without loaded_sha256 = claimed
```

The measured fallback path (`available=false`) has no `loaded_sha256` key at all, which is why only a
dumping kernel reached this. The fix is one shared projection, not a tolerance for extra keys:

1. `seccomp.CAPABILITY_FIELDS`, `capability_document()`, `seal_capability()` and `capability_material()`
   are the producer and verifier's only projection. The producer seals through them; the verifier reopens
   through them. `loaded_sha256` stays outside the digest and is pinned to the filter independently.
2. `verify_seccomp_run_witness()` refuses a missing measured field before the digest, recomputes the
   digest from the producer projection, and then requires the exact shape of the measured mode
   (fallback: no `loaded_sha256`; dumping: exactly one). Unknown fields, caller-supplied digests and a
   `loaded_sha256` that differs from the pin are refused.
3. The dynamic row verifier is now a named `verify_dynamic_row()` used by `verify_candidate`, so the whole
   retained C phase can be replayed with the same code instead of a copied loop.

Offline replay of artifact `/tmp/wpcg-full-3e`: `verify_partition` OK, `verify_cleanup` OK,
`verify_seccomp_run_witness` OK, **383/383** dynamic rows OK through `verify_dynamic_row` (including the
three real seccomp rows), `verify_owned_transients` OK, `verify_database` OK, and the retained audit still
uses **960/960** denied records with zero unexplained. `verify_inventory_pair`, the service/original
attestations, the policy snapshots and thaw are executed by `collect()` before `verify_candidate`, but the
failure artifact did not persist their live documents, so they cannot be re-executed offline.

To close that reproduction gap, `collect()` now writes `verifier-input.json` (the exact
`{plan, rows, cleanup, live}` passed to `verify_candidate`) **before** verification. It carries no result
token; `evidence.json`/`result.json` remain success-only. `runner.py --verify verifier-input.json` replays
a failed run with the same offline verifier.

### Known VM fixture divergence: nginx log ownership

Stock Ubuntu `nginx-common` creates `/var/log/nginx/{access,error}.log` as `www-data:adm 0640`.
The reviewed `wpcaregrid-nginx` profile grants no `dac_override`, so a root nginx master under
that profile cannot open those files (observed on the first hosted run:
`open() "/var/log/nginx/error.log" failed (13: Permission denied)` with an AppArmor
`capable dac_override` denial). The disposable VM therefore sets both logs to `root:adm 0640`
before starting nginx. This is **not** evidence about production: the production host's log
ownership, and whether nginx (USR1 reopen chowns to the worker user) or logrotate
(`create 0640 www-data adm`) can return them to `www-data` and break the next master restart,
need a separate read-only host check and, if confirmed, a reviewed decision (log ownership
contract or a profile change). The profile is unchanged here.

### systemd_masked mechanism 2: ProcSubset=pid (procfs_subset_pid)

The hosted full collection completed 169/179 rows in 49 s and stopped at
`wpcaregrid-php-fpm-production:proc-sysrq` (`/proc/sysrq-trigger`, w, deny):
`required target absent: HOLD`. The reviewed FPM unit sets `ProcSubset=pid`
(with `ProtectProc=invisible`), so the worker's /proc is a `subset=pid` procfs on
which non-PID entries (`sysrq-trigger`, `sys/...`) do not exist. That is systemd
hiding, not absence on the host; `proc-sys-write` (`/proc/sys/vm/drop_caches`) is
affected the same way.

Both are still `systemd_masked`; each such row now records `mask_mechanism`
(`inaccessible_path` or `procfs_subset_pid`), and `verify_partition` recomputes
it from the row evidence. `procfs_subset_pid` is accepted only when all hold:
a deny row of a service profile witnessed in its worker namespace (CLI rows and
allow rows HOLD); a non-PID /proc target (numeric, `self` and `thread-self`
entries HOLD); the deepest existing object is `/proc` and the target's top-level
entry is the missing component; the worker mountinfo shows that `/proc` as a
`proc` filesystem with `subset=pid`; the SHA256-pinned reviewed unit sets
`ProcSubset=pid` (last assignment wins, empty resets to `all`, unknown values
fail); the target exists in the host /proc unchanged around the call; the worker
call saw ENOENT; and the synthetic B literal /proc pathname denial succeeds (the
same mechanism the other /proc rows use). The nginx drop-in does not set
`ProcSubset`, so nginx rows can never use this mechanism.

Remaining rows reviewed for the next hosted run (no fixture gap found):
FPM `fixture-control-plane` and `fixture-home` are `inaccessible_path` masks
(`InaccessiblePaths=-/etc/wpcaregrid-deploy`, `ProtectHome=yes`) over existing
fixtures, like the nginx and master-scope rows that already passed;
`fixture-shadow`, `fixture-mysql-datadir` and `fixture-mysql-run` are visible
root 0644 fixtures under `ProtectSystem=strict` and get live B denials from the
FPM profile/common deny rules; `exec-php84-cli` is optional and `/usr/bin/php8.4`
is not installed on Ubuntu 26.04, so it is an ordinary optional absent row
(ENOENT with parent proof); the amended nginx certificate allow row and private
key deny row use existing root 0644 fixtures (`add_fixture_files` provides
`other.example/privkey1.pem`); the key denial is an implicit profile denial,
which AppArmor audits in enforce mode. These predictions hold for the static rows;
the seccomp chain and the full dynamic C phase now pass on the hosted VM, and the DB
stage was reached and fixed (measured blocker section above).

### Hardlinked targets: every name proven, never assumed

A path-based denial says nothing about another name of the same inode. Ubuntu
26.04 (the VM image and the production target) ships rust-coreutils (uutils):
`/usr/bin/id` -> `/usr/lib/cargo/bin/coreutils/id`, which is one of about 100
hardlinks of `/usr/bin/coreutils`. The hosted full collection reached this as
row 54 (`wpcaregrid-php-cli-production-build:exec-id`) and stopped with
`hardlink alias`, which was correct but unproven either way.

Now only the *final* existing regular target may have `st_nlink > 1` (any other
hardlinked object still fails `hardlink alias`), and such a row is accepted only
when all of the following hold:

1. Root, in the host namespace, enumerates every name of the inode
   (`hostproof.hardlink_names`): a walk of the one full-device mount of the
   target's filesystem that never crosses into another device or another mount
   point (`-xdev`), matching dev+ino, bounded to 120 s and 512 names. Exceeding
   either bound, an unreadable directory, inode churn during the scan, or a name
   count different from `st_nlink` (names not visible here) is a HOLD.
2. The enumeration is stored in the row's A witness (`hardlinks`) and is bound to
   it: dev, ino and nlink must equal both the A metadata and the host view; the
   resolved target must be one of the names. It never comes from caller input.
3. Deny rows only: every name other than the primary resolved target gets its
   own synthetic B denial with the same profile, access and scope, through the
   same `kernel_proof` machinery and with its own audit record (`B_aliases`).
   A name that is not denied stops collection naming the row and the name. A
   hardlinked **allow** target is a HOLD (nothing can be proven for names the
   profile does not list).
4. `verify_partition` recomputes the name list from the row evidence and
   requires exactly one valid B proof per further name, no extra names, no
   reused audit record.

Time budget: in the pinned matrix only `/usr/bin/id` is a uutils target, used by
three CLI profiles. About 100 names x 3 rows is roughly 300 extra synthetic B
pairs at about 0.1 s each (the observed per-row rate), i.e. 30-40 s, plus three
bounded scans of the root filesystem (a few seconds each). This stays well
inside the unchanged 960 s plan window; the run records actual durations.

### Expected runtime (estimate, not measured)

Estimate per VM job (the first hosted runs have since happened; step durations are recorded in the run status, and measured values supersede this estimate): image download 1-2 min, boot and
cloud-init 1 min, signed-archive bundle resolution/install 3-8 min, MySQL initialization 1 min.
Full collection: 179 static rows (each two namespace metadata walks with one
getfacl per path component, one DAC child, and for non-absent rows two probe
forks with namespace setup), about 0.5-1 s per row, i.e. 2-4 min; roughly 400
dynamic C calls at 0.1-0.3 s, 1-2 min; six original-PHP DB witnesses; three
policy compilations of six profiles. Expected total 5-9 min against the
unchanged 960 s plan window. The run records each step's duration in `status`;
limits were not raised.

### Former structural blockers: handled in code, unproven on the hosted VM

Both blockers found by static review are now handled by following the reviewed
1.0.30 units, without changing a unit, a profile or adding a VM-only variant:

1. Root FPM master: replaced by master scope (above). The collector now *fails*
   on a root or capable FPM master instead of requiring one.
2. Worker-namespace masks: replaced by the `systemd_masked` class (above). The
   provisioner creates the masked deny targets that were missing on the host
   (`/var/www/wpcaregrid/.env`, the staging-next `wpcg-probe` leaf) as inert
   root-only canaries, because a mask is only accepted over an existing object.

Still assumptions until the first hosted run: systemd in the pinned image
implements these masks as read-only tmpfs binds of `/run/systemd/inaccessible/<type>`
from the `/run` device (as recorded in mountinfo), and the FPM/nginx workers are
direct children of their masters. If either differs, collection fails closed
with a precise error.

VM sizing is 2 vCPU / 4096 MiB; `host-run.sh` reads `/proc/meminfo` and `nproc`
and refuses a runner with less than 6144 MiB or 2 CPUs. Inside the VM,
`apt-daily*.timer/service` and `unattended-upgrades.service` are masked by
cloud-init `bootcmd` and again by the provisioner (which verifies they are not
active), and apt uses `DPkg::Lock::Timeout=600`.

Manual collection on a prepared machine stays
`python3 acceptance/runner.py --collect EMPTY_CONFIG NEW_OUTPUT --credentials-fd FD`
(config exactly `{}`; credentials only via an already-open descriptor, never in
evidence, argv or plan).

**Outstanding:** the first supervised production collection (which must confirm
the master-scope and systemd-mask handling), independent concrete review, fresh
live proof and explicit Owner acceptance. The production DB anchor is pinned but
is not acceptance, and the earlier disposable-VM result is not admissible under
it. Bare `--run` stays disabled. Deployment consumption needs all of the
remaining gates under this distinct contract.
