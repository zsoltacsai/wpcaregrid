# Helper 2.1.33 — deterministic migration execution context

SOURCE UNDER VALIDATION. NOT INSTALLED. Target remains in RECOVERY_REQUIRED;
no journal reset or target recovery has been performed.

Measured cause: migration 2026_10_08_000006 inserts now() into its seed row.
The real isolated run produced 22:50:29, target 22:52:06; schema/ledger creation
completed but exact data comparison refused at cursor 29. Other migrations
also seed now() and one seeds Str::uuid(). The application source is unchanged.

A newly-created durable DB transaction now records a MIGRATION_EXECUTION_CONTEXT
with UTC epoch nanoseconds and its transaction ID. Every exact hash-pinned
migration process receives that same clock and a SHA-256 seed derived from
transaction ID + migration name + migration file SHA-256. Carbon/Date are
frozen to transaction creation time only in that process; Str UUID generation
uses UUIDv5 with the migration seed and a per-process counter. It does not
change the system clock or web/worker runtime. Seed timestamps therefore mean
transaction start, and generated seed identifiers are UUIDv5 rather than UUIDv4.
These are explicit migration-execution semantics, not normalization or ignoring
of any data field. Exact schema, ledger and data fingerprints remain enforced.

Missing/invalid context refuses before SQL. A resumed transaction reuses its
persisted context. A pre-context or RECOVERY_REQUIRED transaction is NOT adopted
or rewritten. Rehearsal and production must run from the same verified backup
under this same context before this source can be accepted for activation.

Recovery must first preserve and independently restore the partial target backup,
prove that all target objects derive only from this fenced first-install attempt,
and retain the original empty backup and all journals. Any target reset requires
an exact bounded recovery procedure; no DROP, ledger edit, down() migration or
recovery-state bypass has been implemented here.

# Offline release evidence — helper 2.1.33

STATUS: SOURCE UNDER VALIDATION, NOT INSTALLED.

The operator collects authenticated GitHub responses using `collect_release_evidence_bundle.py`. It runs the immutable 2.1.28 semantic CI/review/tree/migration checks before signing. An Ed25519 key held outside the repository and outside the VPS signs a canonical snapshot. The verification public key is compiled into the byte-pinned 2.1.33 backend. A locally generated signature is operator evidence attestation, never GitHub's signature and never a new Owner GO.

On the VPS the only transport is root-owned mode-0600 `/etc/wpcaregrid-deploy/release-evidence.json`. The complete response map is signed and bound to repository, exact application SHA and a maximum one-hour validity window (collector default 30 minutes, starting before collection). Root must publish it atomically. Missing responses, expiry, signature/key/subject mismatch refuse. There is NO online fallback. The original semantic checks still run on the verified responses. A verified-document cache is keyed by exact envelope SHA; expiry and subject are checked again on every access.

The private key must NEVER enter a commit, artifact, host transfer or log. Public-key rotation requires a reviewed, re-pinned helper successor. The signing machine and its authenticated GitHub fetch are now explicit trust boundaries; a compromised signing key could forge upstream snapshots. Source review must assess this boundary before activation. Offline evidence deliberately represents a bounded snapshot: a later upstream revocation is visible only in the next collected bundle.

Do not overwrite or delete the existing 2.1.28 bootstrap journal. It is an ADMITTED predecessor transaction. Host continuation needs a separate reviewed migration/recovery procedure proving the target is still empty and preserving all prior bytes; no state translation is implemented here. No host activation is claimed.

The following inherited installation details remain for comparison; regenerate the application archive and review the new manifest before use.

# Production helper 2.1.33 — measured first-install contract fixes

Helper **2.1.33** is the successor of 2.1.27 (which stays byte-identical and
installed alongside). It keeps the exact 1.0.31 security profiles, the four
1.0.30 service files, the pinned AF_NETLINK seccomp filter, the schema-2
production identity contract, the V3.2 release-review policy, the fresh
post-upgrade 1.0.2 admission consumer and every 2.1.25/2.1.26/2.1.27 runtime
fix. It changes only what the measured first-install attempts proved was
internally contradictory or unsafe to boot:

1. **Bootstrap maintenance sentinel is separate from Laravel's gate.**
   `_load_phase_b_policy()` still requires the Phase B policy's
   `maintenance_file` to be
   `/var/lib/wpcaregrid-deploy/production/shared/storage/framework/down`
   (Laravel's own gate). `_bootstrap_state_fence_specs()` now proves the
   existing bootstrap sentinel at
   `/var/lib/wpcaregrid-deploy/production/state/maintenance`, with the same
   owner, mode, link-count, payload and foreign-journal checks. Neither path
   can satisfy the other's contract.
2. **Per-release Composer autoload bridge.**
   The shared vendor is generated with the shared directory as Composer's
   `$baseDir`, so its `App\` prefix points at `shared/app`, not at the release.
   Each 2.1.33 release therefore carries a release-local `vendor/` bridge: every
   shared vendor entry is an exact symlink, `vendor/autoload.php` requires the
   pinned shared loader and re-binds only `App\`, `Database\Factories\` and
   `Database\Seeders\` to the release. Shared vendor bytes and the
   `composer.lock`/`installed.json` provenance check are unchanged. A shared
   root-classmap shadow refuses (`shared_vendor_root_classmap_shadow`).
3. **Separate production-socket observation transport.**
   `bootstrap_empty_fingerprint()` observes the empty target over
   `/run/mysqld/wpcaregrid-production.sock` through its own transport and its
   own credential scope. The isolated restore transport still accepts only
   `/run/mysqld/wpcaregrid-production-restore.sock`; the restore pin is not
   relaxed.

No admission, review, confinement, seccomp, PHP-FPM, credential-preservation
or disabled-first rule is weakened. There is no boolean consumption flag and no
environment variable, policy field, receipt or caller-supplied pin that can
replace the pinned admission consumer.

## Admission 1.0.2 remains the reviewed consumer

2.1.33 keeps the exact 1.0.2 module and pins:

* `confinement_admission.py` `c74c20a7…`;
* `PINS.json` `447841db…`;
* admission record file `f44af3c2…` and record digest `9ad4b965…`;
* evidence canonical `232455c2…`;
* authorization `7442a7e4…`;
* kernel `7.0.0-44-generic` and the verified supplemental host identity.

1.0.1 and 1.0.0 remain installed and are **never** accepted by 2.1.33.

## Review ledger remains mandatory

2.1.33 keeps `release_review_policy_v3_2.py` (`59ec5f10…`) and the exact V3.2
rules. A real release still requires the two separately recorded AI-agent
verdicts and their report artifacts for the exact PR head. No ledger comment is
filtered, skipped, rewritten or deleted.

## Per-release autoload contract

The release bridge is created only after the archive is extracted and
verified. It is deterministic and contains:

```php
<?php
// WP CareGrid per-release Composer root-namespace bridge (helper 2.1.33).
// Shared dependency bytes and the shared vendor tree are never modified.
$loader = require '/var/lib/wpcaregrid-deploy/production/shared/vendor/autoload.php';
$base = dirname(__DIR__);
$loader->setPsr4('App\\', [$base . '/app']);
$loader->setPsr4('Database\\Factories\\', [$base . '/database/factories']);
$loader->setPsr4('Database\\Seeders\\', [$base . '/database/seeders']);
return $loader;
```

The bridge file is root-owned `0644`, single link, and its exact bytes are
re-verified on every release/rollback read. Every other `vendor/` entry is a
symlink to the same-named shared entry. The shared `autoload.php` and all shared
package bytes stay untouched.

## Phase B and bootstrap policy files

Canonical production Phase B policy (`production-phase-b-2.0.0.json`, mode
`0644`, root-owned, single link) must contain:

```text
maintenance_file   /var/lib/wpcaregrid-deploy/production/shared/storage/framework/down
```

The bootstrap policy (`/etc/wpcaregrid-deploy/profiles/bootstrap-policy.json`)
must be root-owned, single-link, mode **`0600`**. Mode `0644` is refused by the
loader before any GitHub call or mutation.

The bootstrap sentinel is the pre-existing
`/var/lib/wpcaregrid-deploy/production/state/maintenance` (root:`www-data`
`0640`, one link, reviewed closed-maintenance payload or the measured
`WPCG-FIXTURE-CANARY-v1` canary). Bootstrap never creates, rewrites or deletes
it.

## Install sequence (disabled first)

Stage the nine exact transfer sources under
`/home/deploy/.private/wpcg-production-helper-2.1.33/`, each `0600`:

```text
wpcaregrid-deploy-production-priv-2_1_33.py
deployment_backend_v2_1_33.py
deployment_transaction_v2_1_33.py
deployment_environment_contract_2_1_33.py
release_review_policy_v3_2.py
production_deploy_controller_2_1_33.py
netlink-deny-x86_64.bpf
confinement_admission.py
PINS.json
```

`confinement_admission.py` and `PINS.json` are the exact
`deploy/php-fpm-confinement/production-admission/1.0.2` files. Do not rename,
edit or regenerate them.

```sh
set -eu
src=/home/deploy/.private/wpcg-production-helper-installer-2.1.33/install_production_helper_2_1_33.py
expected=8f46c26485a3e094467a7f283f638702c0731e3050e1c89f4e8590b979a332b9
d=$(/usr/bin/mktemp -d /root/wpcg-production-installer.XXXXXX)
trap '/usr/bin/rm -f -- "$d/install.py"; /usr/bin/rmdir -- "$d"' EXIT
test "$(/usr/bin/stat -c '%U:%G:%a' "$d")" = root:root:700
/usr/bin/install -o root -g root -m 700 -- "$src" "$d/install.py"
test "$(/usr/bin/sha256sum "$d/install.py" | /usr/bin/cut -d' ' -f1)" = "$expected"
/usr/bin/env -i /usr/bin/python3 -I "$d/install.py"
```

Expected:

```text
INSTALL=PASS
PRODUCTION_PROFILE=DISABLED
PRODUCTION_SUDOERS=ABSENT
DEPLOY_STAGING_SUDO=UNCHANGED
ADMISSION_RECORD=EXACT|ABSENT
ADMISSION_CONSUMPTION=PINNED_ADMISSION_CONSUMER
```

A second run with `--verify` must be `INSTALL=NO_OP` with the same admission
state and the same filter inode.

After `verify-install`, use `bootstrap-release` directly. `bootstrap-plan` is
read-only but fetches the 76 migration blobs unauthenticated and can exhaust the
GitHub API budget before the real deploy; the measured 2.1.27 `bootstrap-release`
admission already passed V3 within 30 API calls.

The controller and helper must run from a real root console inside
`/user.slice/user-0.slice/session-<N>.scope`; the measured run used
`systemd-run --scope --slice=user-0.slice --unit=session-<N>`. An SSH
multiplex `su` lands in a deploy `session-N.scope` and is refused with
`confinement_helper_not_root_console_session`. The root-console session regex is
part of the pinned confinement binding and is not weakened here.

## Version coexistence

| Path | State |
| --- | --- |
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.27/` | predecessor, byte-identical, untouched |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.27.json` | predecessor, disabled, untouched |
| `/usr/local/libexec/wpcaregrid-deploy/production/2.1.33/` | new helper, disabled |
| `/etc/wpcaregrid-deploy/profiles/production-v2.1.33.json` | new policy, disabled |
| `/var/lib/wpcaregrid-deploy/production-helper-inbox/2.1.33/` | transient only |
| `/etc/wpcaregrid-deploy/production-confinement-admission-1.0.2.json` | new record, never written by the installer |
| `/etc/wpcaregrid-deploy/production-confinement-admission-1.0.1.json` | unchanged record, never written by the installer |

## Rebuilt application artifact and command

The 2.1.33-pinned `ed4159dd` archive is reproducible from the exact commit and
the committed Vite assets:

| Item | Value |
| --- | --- |
| Path | `/home/zsolt/.local/state/wpcaregrid/release-ed4159dd-2128/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar` |
| SHA-256 | `4eea9a717b8030660286e873b52c24cfe58914b5cdd9f47785e09abb5603353b` |
| Bytes | 48,578,560 |
| Files | 3078 |
| Migrations | 76 |
| `files_sha256` | `f2c55ec7753a501c5f38e1628fc37476254d9890bbacf87a9acb49fbb10ff6f3` |
| Migration inventory | `a95a3eeff687cd7168810027f2456c3e6a245fdaeb5b50c8e7ba8062dc78d762` |
| Embedded manifest SHA-256 | `a91f95a5a009b8870eaf56a5468638a0c34dae5c687f7999917cfc396b6199b7` |

The 2.1.27 archive remains at
`/home/zsolt/.local/state/wpcaregrid/release-ed4159dd-2127/…tar`
(`275d3829…`) and was re-verified after the 2.1.33 rebuild. Transfer the 2.1.33
archive as the untrusted `deploy` account, then run from the root console scope:

```sh
/usr/local/libexec/wpcaregrid-deploy/production/2.1.33/production_deploy_controller.py \
  bootstrap-release ed4159dde1106ba725d90eb6a4887c77ccbf7a2b \
  4eea9a717b8030660286e873b52c24cfe58914b5cdd9f47785e09abb5603353b
```

Do not run `bootstrap-plan` live first (see above).

## Tests

The 2.1.33 suite covers, in addition to every inherited 2.1.27 gate:

* a real root-owned Phase B policy load and the real bootstrap fence builder
  together (`framework/down` plus `state/maintenance`), with negative
  framework-path, bytes, metadata, symlink and foreign-journal cases;
* a real Composer/php autoload bridge proof: the shared loader resolves
  `shared/app` before the bridge and the release `app` afterwards;
* real production/restore transport dispatch, including the disposable MySQL
  8.4 observation with a distinct metadata verifier;
* manifest, artifact digest, docs pin table, installer, coalescence and the
  unchanged V3.2/admission pins.

These tests are not host acceptance, AppArmor load, composite acceptance or a
production deployment.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_33.py` | `1805acd33be0cdaef08c1ab0205df70a6e3df26ccb0bbb78a9ec06e328763b82` |
| `scripts/deployment_backend_v2_1_33.py` | `d29344a0e9bb10a6a85482bd6101cc285b4b33072cf836a64a68418f60f96449` |
| `scripts/deployment_transaction_v2_1_33.py` | `92992af0e675a1f5d806323c69d46fbe1fb9c0048da77a998301fb8582018c14` |
| `scripts/deployment_environment_contract_2_1_33.py` | `04b9efea9f9840c0dbdb92a6560ac77decc7b7505da070c630cca91440d90c63` |
| `scripts/release_review_policy_v3_2.py` | `59ec5f10f4bc22005f45dc81cb34d2572e5504aab04db2296506df90d16de2b9` |
| `scripts/production_deploy_controller_2_1_33.py` | `9d88fa07af8a5128e86eee83effe123e22193e29b034eedd70bb0eba2af179e6` |
| `scripts/install_production_helper_2_1_33.py` | `8f46c26485a3e094467a7f283f638702c0731e3050e1c89f4e8590b979a332b9` |
| `deploy/php-fpm-confinement/production-admission/1.0.2/admission.py` | `c74c20a7ee5650b3bac4cfa695ed34a5966133a67b28d6ec2d2e5845c0aec936` |
| `deploy/php-fpm-confinement/production-admission/1.0.2/PINS.json` | `447841db022916e91f74d46bd4b7a3506be2eeb86a948b491197c60125153181` |
| `deploy/php-fpm-confinement/production-admission/1.0.2/ADMISSION.json` | `f44af3c244a7e83f16c37b143a11c90f355b50f51027ec72065a276a02fc8f58` |
| `helper artifact digest` | `dce7cd9fe88ad9ae4c757b42deda0e3d5107be64b2335189111e1bed54c17b3d` |

Confinement binding digest:
`a56c38bbc005230a92d7522cd9eb1a7d155b21e9f3f22a083e66749314f0c700`.

## Predecessor ADMITTED checkpoint (measured host)

The 2.1.28 checkpoint is not compatible with a changed policy/artifact identity.
Do not edit its JSON fields or pretend it belongs to 2.1.33. Before a new first
install, root must prove all of the following: the retained checkpoint has state
ADMITTED; there is no db-release transaction journal; target tables, triggers,
events and routines remain zero under the independent verifier; no candidate
release/current link other than the restored fixture exists; the bounded fixture
backup and all fences verify. Recompute the empty baseline with the reviewed
consumer and compare it to the retained checkpoint. Only with all checks passing
may root atomically archive the exact predecessor checkpoint under a root-only
receipt directory (record inode and byte hash). This preserves the predecessor
as evidence and lets the successor create its own honest first-install journal.
Any later checkpoint or nonempty target requires the recovery path instead.
This procedure has NOT been executed; no host acceptance is claimed here.

## Backup alias correction and paused predecessor artifact

The observed 2.1.30 dump refused the approved trigger's `f.fence_key`
reference despite `FROM deployment_transition_fences AS f` naming a local
table already created by the dump. 2.1.33 admits only explicit `AS` aliases
of such unqualified local tables. Table positions, routine calls, three-part
identifiers and system/managed schema names still refuse. String/comment
masking and all other SQL guards remain in force. Aliases clear at statement
terminators.

One exact predecessor artifact remains consumable: application
`ed4159dde1106ba725d90eb6a4887c77ccbf7a2b`, archive
`4eea9a717b8030660286e873b52c24cfe58914b5cdd9f47785e09abb5603353b`,
embedded helper 2.1.30 digest
`40d7118829e873cd017851486bbe91c4f0bff736559c3119e523a28322434e2f`.
Its archive hash, embedded manifest, files, migrations, frontend, CI/review
evidence and policy/journal identities are all checked. This is explicit
predecessor compatibility, not a relabelled 2.1.33 artifact. No transaction
context, checkpoint, backup identity or migration cursor is rewritten.

Production currently has 72 migrations: the first trigger migration matches
all three expected hashes, with three triggers under the approved definer.
The initial DBA executor failed in its post-command confinement observation;
the migration had already executed. The account was revoked and locked in
`finally`. Resume must prove the first checkpoint and run only the second
pair member. The original 2.1.30 paused journal remains authoritative.

No 2.1.33 host installation or runtime PASS is claimed by this document.

## Current recovery gate

Target has all76 migrations and6 triggers. The final dump exposed forward local-table references in an interleaved mysqldump. The two-pass SQL guard fixes that measured issue. Both actual journals remain RECOVERY_REQUIRED; no automatic resume or journal reset is authorized by this source change. A verified post-migration recovery procedure and real restore proof remain required before publication.

## Verified post-migration recovery operation

Normal bootstrap-release may recover only the exact ed4159dd/4eea9a71
predecessor bootstrap whose complete migration sequence entered
RECOVERY_REQUIRED solely for phase_b_backup_sql_unsafe. Both original journals
are retained in a root receipt. The actual target must still equal the last
durable migration checkpoint, with the exact complete ledger and no in-flight
migration. A new safety-checked dump is restored into BOTH owned isolated
schemas; all three fingerprints and the complete ledger must match. Schemas
and the locked definer stand-in are cleaned before either journal advances.
The original recovery reason remains in DB evidence, together with the actual
recovery receipt. Cursor, context, original backup and transaction identity are
never reset or rewritten to another identity. Any mismatch fails closed.
No recovery proof is accepted from a CLI argument or environment variable.
The fixed backend produces it through the real restore operations.
A crash between the two journal transitions can require further verified
operator recovery; it cannot silently admit a partial transaction.

## Receipt writer correction

Both recovery receipts now carry actual completed_at timestamps and exact application/artifact identity. Results are HISTORY_PRESERVED and RECOVERY_VERIFIED, never a deployment PASS. The real receipt writer is exercised by recovery ordering/failure tests. Installed2.1.32 stopped at receipt_timestamp_invalid before backup or journal advancement; both original journals remain RECOVERY_REQUIRED cursor76. No launch PASS or target mutation is claimed.
