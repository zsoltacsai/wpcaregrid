# Composite security acceptance 1.0.31 — unreviewed source implementation

**Deployment consumption is disabled. No live acceptance or Owner acceptance has
been obtained.** Source base is unpublished `04095e4f39081e9f9290bb758702ce0502ea8ab8`.
The normal merge of `74ad1d63` incorporates its 1.0.30 receipt fix; this hardening
change edits only the 1.0.31 successor. Historical 1.0.30 edits are exactly that
merged receipt fix. The legacy matrix remains byte pinned. Original predecessor
policy hashes and revised 1.0.31 policy hashes are separately recorded in LINEAGE.
The new audited default-denial rules add no allows: own code/env/vendor writes,
release execution, FPM PHP CLI execution, CLI Python execution (including its
versioned symlink target), and build-only Unix stream creation are explicit.
Deploy/restore Unix stream creation remains allowed for their DB witnesses.
Policy parsing and equivalence against actual kernel exports are still unrun here.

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
exact original service executables, cgroups, root masters, workers, credentials
and allowed FDs. It never imports an old verdict.

A uses actual observed worker identities. Metadata and DAC open/close operations
run in that worker's actual mount namespace. No host leaf contents are read,
created, truncated or executed. The external parent checks the DAC child's
identity, capabilities, executable, namespace and exact descriptor set before
releasing it. Both lexical and resolved ancestors, root-owned links, ACLs,
inode/device/ctime, mount topology and process identities are checked for churn.
Root-scoped checks additionally require an actual exact-profile root master and
a successful separate zero-capability root DAC witness.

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
`@@server_uuid` unconfined and under the exact deploy/Phase2B profiles. Both must
match the reviewed expected UUID and executable hash. Build-profile original PHP
execution is mandatory too. Credentials come only from an already-open FD and
are never written to evidence, argv or plan. No .env is opened.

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
Extended/default ACLs reject collection. Proc hidepid ENOENT on an observed
existing proc object is classified masked only with the kernel mount option.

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
claim. Existing service/canary prerequisites must already be reachable for C;
optional predecessor checks are never silently dropped. Missing allows fail.
Optional socket denies require stable complete parent metadata and alias proof;
optional IPv6 connect denies require observed EADDRNOTAVAIL and no ::1 in
if_inet6. These are explicit absent rows, never successful denial probes.
Mandatory family/socket prerequisites remain hard errors.
Static Unix socket targets use a no-payload connect DAC witness, synthetic B
file mediation and a mandatory dedicated C socket connect; ENXIO from open is
never evidence of a denial. Dynamic connect tests receive one attested unbound
socket, separately from mandatory socket-creation tests.

## Commands and validation

Offline (no host collection or AppArmor changes):

```sh
python3 scripts/check-composite-1-0-31-pins.py
python3 scripts/tests/php-fpm-confinement-composite-1-0-31-test.py
python3 deploy/php-fpm-confinement/1.0.31/acceptance/runner.py --catalog
```

The local suite has 71 tests, including actual static C syscalls, real AF_UNIX,
leaf-symlink file/executable creation and new absence, root-scope, DB trust,
audit-subset and thaw-failure negatives. These establish no kernel confinement
or complete live A/B/C result. The pin checker covers contract, complete sums,
Git-compatible package tree and disabled release manifest status.

The workflow requires `isolated-apparmor-vm` after source checks on PR/push as
well as manual dispatch. This job calls the real execution.collect transaction;
it cannot skip a missing VM or prerequisite. Runner availability and branch
protection are external and have not been verified. A dedicated disposable VM
labeled `wpcg-composite-disposable-vm` and `apparmor` must already provide the
exact reviewed policies, auditd/auditctl, cgroup v2, static C toolchain, getfacl,
readelf, zstd, PHP 8.5/PDO, nginx/FPM roles, the required static canaries and
symlinks, and production/restore **test** MySQL instances at the fixed paths.
Its test account is `wpcg_composite_vm` with an empty password, confined to this
disposable image; no production credentials are used. Evidence is retained under
/run/wpcg-composite-e2e-* even on failure. The suite also exercises original exact
profile B calls and the actual versioned Python leaf symlink. It never loads a
profile or changes source policy. No VM execution has run in this source task.

**Outstanding collection prerequisite:** contract.database_policy.sha256 and
provenance are intentionally null. An independent review must pin the actual
root-owned policy hash and provenance in a new source revision before collection.
The policy is fixed at /etc/wpcaregrid-deploy/composite-db-policy.json, contains
`database` (production/restore UUID and executable_sha256) plus `provenance`, and
must match that source trust anchor. Every ancestor must be root owned, not
writable by group/other, and not a symlink. Caller config is exactly `{}` and
cannot supply DB identities or root classifications. The absent trust anchor
causes an explicit prerequisite error before output creation; it is not replaced
by self-asserted live values or a green test fixture. Thus full VM fixture
provisioning, an independently reviewed DB anchor, AppArmor compile/kernel
checks and fresh complete A/B/C execution remain unproven. The VM job will fail
until those prerequisites are supplied; it does not claim an end-to-end pass.

For a separately authorized VM collection after review:

```sh
python3 acceptance/runner.py --collect /root/empty-config.json /root/new-evidence \
  --credentials-fd 3
```

The credential FD contains production/restore objects with `user` and `password`.
Credentials are never written to evidence, argv or plan. The output must be new
under a root-owned, non-writable parent. Failure diagnostics are retained. Bare
`--run` stays disabled. Deployment consumption needs independent concrete review,
fresh live proof and explicit Owner acceptance under this distinct contract.
