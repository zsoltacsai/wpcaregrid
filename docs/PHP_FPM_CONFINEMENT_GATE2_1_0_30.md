# Gate 2 1.0.30 — bounded synthetic preparation

Source-only successor of exact base `d46cf95e57fd2e7eabb219c975d20a1841f4ce77`.
The 1.0.29 package, runner, normalizer and helper 2.1.19 are preserved byte for
byte. No host acceptance, installation, service change or secret access is
claimed. No helper successor is included: the artifact record at
`deploy/release-manifests/confinement-gate2-1.0.30.json` supplies integration pins.

The five profiles keep their enforcement bytes. The offline verifier is copied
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
are created, then receive final modes from leaves toward the root. Creating a
new directory or symlink under an existing writable/non-root parent refuses.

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

The new default is `/run/wpcg-fixtures-1.0.30-receipt.json`; the old
`/run/wpcg-fixtures-receipt.json` is untouched. Schema 2 binds canonical plan
SHA-256, root, kind, device, inode, uid, gid, mode, single-link file/symlink
metadata, file/symlink ctime/mtime/size, exact link target and creation provenance.
Receipts/proofs must be single-link, owner-only regular files under a trusted
root-owned directory chain. A flock serializes CLI invocations. Receipt updates
are atomic and fsynced, including the parent directory. A write-ahead pending
record precedes object creation and a durable identity precedes content/mode
changes. A completed preparation reruns without changes. An interrupted pending
transaction refuses without adopting an uncommitted inode or deleting evidence.
It does not promise automatic recovery across a crash at the create/journal gap.

The preserved old receipt names paths only: it **cannot prove historical inode
ownership**. This implementation cannot automatically reconcile the stated old
22-object host state. Running `create` there without a valid migrated receipt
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

Without that historical evidence, the safe operator path is to preserve the
old objects, current symlink, receipts and failed evidence and keep Gate 2 HOLD.
Have the owner reconcile the old fixture namespace in a separately authorized
maintenance procedure using independent custody/backup records. Alternatively
use a clean isolated acceptance host with the required genuine services. This
package offers no force/adopt flag, no content-based ownership inference and no
command to erase an ambiguous old namespace. A new attestation asserting current
metadata is not historical evidence. Pending interrupted receipts likewise need
independent reconciliation; deleting a pending field is not a recovery method.

## Listener lifecycle and cleanup

The runner checks both exact FPM paths absent and real php8.4/php8.5 units
inactive before file preparation and again before each profile. The listener
independently checks inactive services and a root:root, non-writable parent chain.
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
| Historical provenance for old 22 objects | Cannot be reconstructed from a path receipt. Preparation refuses until independent reconciliation. |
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
