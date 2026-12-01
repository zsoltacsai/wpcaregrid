# Gate 2 1.0.30 — bounded synthetic preparation

Source-only successor of exact base `3fc5d007350c911c18cb5bcb1040fd38416286d3`.
The 1.0.29 package, runner, normalizer and helper 2.1.19 are preserved byte for
byte. No host acceptance, installation, service change or secret access is
claimed. No helper successor is included: the artifact record at
`deploy/release-manifests/confinement-gate2-1.0.30.json` supplies integration input pins only. **1.0.30 is side-by-side and not yet
helper-integrated**; helper 2.1.19 still selects 1.0.29. The manifest does not
install, select or establish integration of 1.0.30.

The five profiles keep their enforcement bytes. The waiver-disabled offline verifier is copied from reviewed base 3fc5d007
byte for byte, including baseline calibration, optional UNPROVEN, exact audit
profile/PID/operation/target/boot/window/single-use binding, capture provenance,
loss refusal, lexical symlink lower-assurance HOLD, ptrace attribution HOLD and
prior-evidence restrictions. Matrix live/optional/expect flags are unchanged.
The runner supplies no acknowledgment or waiver. The bridge refuses waived
reports. PASS and cleanup require all five strict rc=0 results, successful
original-profile exec checks and verified probe/listener teardown.

## Bounded preparation

`acceptance/fixtures.py create MATRIX` validates the compile-time fixture plan,
then preflights every leaf and ancestor using metadata before creating a target.
An existing file/symlink is never read, chmodded, overwritten or adopted without
an authenticated inode receipt. Matching canary content alone is insufficient.
Existing real directories are observed, never chmodded/chowned, adopted or
removed simply because they occur in `mkdirs`. A symlink/non-directory ancestor
refuses. Descriptor-relative creation uses no-follow parent traversal and
exclusive leaf creation. Newly created directories stay private until all children
are created, then receive final modes from leaves toward the root. Creating any object under an existing writable/non-root foreign ancestor refuses
before the first mutation. POSIX access/default ACLs on ancestors also refuse
(fail closed); no ACL is relaxed. Receipt-owned directories are distinguished
from foreign ancestors by authenticated inode identity.

All synthetic files contain only `WPCG-FIXTURE-CANARY-v1\n`. Additions cover:

| Surface | Exact preparation |
| --- | --- |
| Production private-key/state | `/etc/ssl/private/canary.pem` and `/var/lib/wpcaregrid-deploy/production/state/maintenance`, readable synthetic canaries |
| Production helper dirs | Fresh empty incoming/inbox/state/receipts/database-backups dirs; existing directory permissions unchanged |
| Staging | `staging-next/shared/.env`, storage log, `releases/rel1` artisan/public/config/cache; exact existing matrix `.env`, storage, vendor and `/var/www/wpcaregrid-staging-new` aliases |
| Legacy | `/var/www/wpcaregrid/public/index.php`, config/app.php, bootstrap/cache/config.php, storage log; no `.env` fabricated |
| Scheduler | `/var/lib/wpcaregrid/scheduler.lock`, harmless read/write canary; any foreign lock refuses |
| TLS | `/etc/letsencrypt/archive/wpcaregrid.com/{fullchain1,privkey1}.pem` and `other.example/fullchain1.pem`; both production ALLOW checks still require both opens |
| Inactive FPM endpoints | Only `/run/php/php8.5-fpm.sock` and `/run/php/php8.4-fpm.sock`; fixed `WPCG-FPM-CANARY-v1\n` banner |

Staging aliases are declared in every profile layout so resolved audit targets
match the exact created layout. No production/restore/vendor MySQL socket is
created, removed or replaced. No PHP executable, D-Bus service or IPv6 support
is fabricated.

## Receipt, migration and interruptions

Provision the persistent root:root 0700 directory
`/var/lib/wpcaregrid-acceptance/fixtures-1.0.30` under trusted root-owned parents
before invoking the CLI; the CLI refuses absent or unsafe parents.
The new default is `/var/lib/wpcaregrid-acceptance/fixtures-1.0.30/receipt.json`; the old
`/run/wpcg-fixtures-receipt.json` is untouched. Schema 2 binds canonical plan
SHA-256, root, kind, device, inode, uid, gid, mode, single-link file/symlink
metadata, file/symlink ctime/mtime/size, exact link target and creation provenance.
Receipts/proofs must be single-link, owner-only regular files under a trusted
root-owned directory chain. A flock serializes CLI invocations. Receipt updates
are atomic and fsynced, including the parent directory. A write-ahead pending
record precedes object creation and a durable identity precedes content/mode
changes. A completed preparation reruns without changes. An interrupted pending
transaction refuses without adopting an uncommitted inode or deleting evidence.
A fully cleaned receipt is archived with its complete object identities and
verified absence result, fsynced before the active receipt is reset. A subsequent
create starts a fresh cycle; old archives remain. Receipts and archives survive
reboots. Runtime fixture objects under `/run` do not: if a reboot removes some
objects, cleanup may finish validating/removing the remainder, but create refuses
missing recorded inodes until that verified cleanup completes.
It does not promise automatic recovery across a crash at the create/journal gap.

The preserved old receipt names paths only: it **cannot prove historical inode
ownership**. Historical ownership of the old
22-object host state remains unproven. Running `create` there without a valid migrated receipt
honestly refuses before reading those files or changing target objects.

An optional migration requires an independent **historical** provenance
attestation, pinned by SHA-256 from an authenticated record predating this
migration. Do not generate the attestation by statting today's unknown objects.
The proof has `schema: 1`, `old_matrix_sha256`, `old_manifest_sha256`,
`old_receipt_sha256`, and `objects` mapping exactly the old receipt paths to
`kind`, `identity`, `complete: true` and (for symlinks) `target`. Identity uses the
schema 2 fields above. The old matrix and manifest hashes are compiled into the
new tool; the proof binds the exact receipt bytes and exact historical dev/ino
metadata. All objects must still match. Migration changes no existing object;
a subsequent create may chmod only authenticated, single-link, exact-content
canary files with stable descriptor identity to their new plan mode. It never
repairs existing ancestor/helper/TLS/shared directories.

```sh
python3 -I -B fixtures.py migrate matrix.json \
  --legacy-receipt /run/wpcg-fixtures-receipt.json \
  --legacy-proof /root/approved-historical-fixture-proof.json \
  --legacy-proof-sha256 <separately-authenticated-historical-proof-sha256>
python3 -I -B fixtures.py create matrix.json
```

Without historical evidence, keep Gate 2 HOLD until a separately owner-authorized
current-evidence reconciliation succeeds or use a clean isolated acceptance host.
The following explicit maintenance workflow is **not historical migration**:

```sh
python3 -I -B fixtures.py snapshot-legacy matrix.json \
  --legacy-receipt /run/wpcg-fixtures-receipt.json \
  --snapshot /var/lib/wpcaregrid-acceptance/fixtures-1.0.30/current22.json
# Owner reviews the snapshot and separately authorizes its exact printed token.
python3 -I -B fixtures.py reconcile-legacy matrix.json \
  --legacy-receipt /run/wpcg-fixtures-receipt.json \
  --snapshot /var/lib/wpcaregrid-acceptance/fixtures-1.0.30/current22.json \
  --owner-authorization CURRENT-EVIDENCE:<exact-snapshot-sha256>
```

The snapshot must contain exactly the bounded 16 regular canaries and six exact
symlinks. It binds root, old receipt hash, kind/dev/ino/uid/gid/nlink/mode/size,
ctime/mtime, file SHA-256 and exact link target. Snapshot creation inspects only
these bounded synthetic leaves, requiring single links and exact canary content. Regular canaries must also
be root-owned, without group/other write or ACLs; otherwise concurrent content
mutation cannot be excluded and reconciliation refuses. This can block the
legacy www-data-owned leaves even with owner authorization.
The authorization token binds the exact snapshot bytes including the old receipt
hash. Reconciliation checks the entire current snapshot before mutation, preserves
the original receipt and snapshot, durably journals both before removal, then
rechecks identities immediately before descriptor-relative unlink and fsyncs each
parent. All ancestors must be trusted, unwritable by other identities and free of
POSIX ACLs; foreign/deploy-owned writable ancestors cause refusal. Root is the
trusted operator; concurrent privileged maintenance must be excluded. No foreign
directory is sealed, chmodded, adopted or removed. Changed content, links,
hardlinks or metadata refuse. Interrupted attempts preserve evidence and refuse
reuse of that token's journal; a new reviewed snapshot is needed. The result says
`historical_provenance: NOT_ESTABLISHED`. Pending schema 2 receipts remain a
separate reconciliation problem. No historical provenance is invented.

This source change does not reconcile the live host or solve DAC masking. The
current 22 leaves may remain blocked by foreign writable/deploy-owned ancestors;
owner authorization never bypasses that trust rule. Preserve failed acceptance
evidence and remain HOLD when the preconditions do not hold.

## Listener lifecycle and cleanup

The runner checks both exact FPM paths absent and real php8.4/php8.5 units
inactive before file preparation and again before each profile. The listener
independently checks inactive services and a root:root, non-writable parent chain.
The exact sibling parent `/run/mysqld/wpcaregrid-acceptance` must already exist
as root:root 0755, without ACLs or symlinks. The runner preflights that exact path
and `/run/mysqld` (mysql uid/gid 105, mode 0755); it never creates or repairs
either. The fixture trust rule can still refuse the mysql-owned ancestor. This
is an explicit interim limitation, not a bypass of cleanup trust.
Each profile uses a fresh 128-bit nonce transient root unit, bounded to 600s.
Binding is exclusive through a pinned parent descriptor. Existing sockets, files
or symlinks refuse; there is no unlink-before-bind. The listener sends only the
fixed banner and reads no request. Baseline probes require exact banner bytes,
including rejection of a correct prefix with extra data. A foreign/wrong listener
cannot satisfy calibration. The runner arms finally cleanup after systemd-run
confirms its unique unit creation. Listener finally removes only the same owned
socket inode; a replacement is retained and causes HOLD. Ambiguous failed or
late unit starts are retained for operator review, never treated as cleanup.

Each profile stops its FPM and sibling units and unloads its derived probe before
its after-inventory. Failure evidence is kept. File cleanup only starts after all
five strict PASS results and an independent check of unloaded probes, stopped
owned units and absent temporary sockets. It validates every receipt identity
before removing any object and refuses unowned children or writable foreign
ancestors. It seals only authenticated receipt-owned directories top-down using
verified descriptors (root ownership and 0700, journaled); this closes the
stat/unlink replacement race. Existing unowned directories are never sealed or
changed. It then removes only matching files/symlinks and empty owned directories,
and independently checks absence. Foreign replacements,
hardlinks or nonempty directories refuse/leave evidence. `status` never reads
unowned content or silently hides collisions. Real ancestor directories, MySQL
endpoints, old receipts and failed evidence are retained.

## Genuine remaining prerequisites (all five matrices reviewed)

| Prerequisite | Consequence; bounded tool behavior |
| --- | --- |
| Old 22 objects | Historical provenance cannot be reconstructed. Explicit CURRENT-EVIDENCE removal requires the exact owner-authorized snapshot and trusted ancestors; otherwise HOLD. |
| Foreign private/helper/TLS/shared directory DAC and writable ancestors | For example `/etc/ssl/private` may be root:ssl-cert 0710, or helper trees 0700. This tool never relaxes them. Baseline access must genuinely succeed; optional inaccessible checks stay UNPROVEN. Cleanup also refuses writable foreign ancestors rather than risking a replacement race. |
| Real `/usr/bin/php8.4` executable | Exec-denial baseline needs a genuine runnable binary. Missing binary remains optional UNPROVEN. No fake interpreter is installed. |
| Production, restore and vendor MySQL listeners | Exact existing endpoints must be live and reachable for the respective ALLOW and DENY baselines. No substitution or connection fallback. |
| Production FPM / Nginx | Actual enforced service peers, exact units, stable same-UID inventory and genuine production FastCGI endpoint remain mandatory. Generic PHP units stay inactive, legacy masked. |
| Scheduler lock collision | A real or ambiguous existing lock refuses without opening/changing it. No arbitrary lock paths. |
| System D-Bus and journal stdout | Genuine `/run/dbus/system_bus_socket` and `/run/systemd/journal/stdout` reachability is required by existing checks. No stub service. |
| IPv6 / kernel socket families | Genuine AF_INET6 and loopback support and sender listener are required. Optional ::1 absence stays UNPROVEN; mandatory family failures reject. |
| Kernel/Yama/audit | Exact per-call audit capture and child calibration remain required. Journal loss, missing records, lexical-only binding and unproven ptrace attribution cannot become strict PASS through preparation. |
| Route / tools / host identity | Existing closed-route evidence, pinned installed policy, parser version, systemd output support, machine identity, permission report and absent stale probes remain required. |

The synthetic verifier tests show a coherent strict run is possible for all five
profile contracts. They do not establish that the current host satisfies these
prerequisites or that five strict live PASS results are currently attainable.
