# Production helper 2.1.20 bounded first install

Continues unpublished `5bf3ea1972ae56b9e73ea1fd88398158d0ee4a8a`, based on
`d46cf95e57fd2e7eabb219c975d20a1841f4ce77`. Helper 2.1.19 and confinement
1.0.29 remain byte-identical in this dependent checkout. The parent integration
must rebind to the finalized strict confinement successor before installation;
these dependency hashes are not a claim that the parent stack is finalized.
Defaults remain disabled, including Phase B and the new bootstrap authority.
No host, secrets, database, route, push or PR work was performed here.

## Operations and admission

`bootstrap-plan <exact-application-SHA>` remains the read-only, absent-current
G1 inspection. It writes HOLD/admission PASS with mutation_authorized false,
never a deployment PASS. Its independent metadata-visible verifier and app
identity must prove the same existing `wpcg_prod_main` schema, G1 socket, UUID,
MySQL 8.4 and port 3308, with zero tables/views/triggers/events/routines. Selecting
the database itself fails if the schema does not exist. Partial revokes refuse.
No query against an absent migrations table is issued.

The deploy identity runs `bootstrap-package <exact-application-SHA>`. The
controller checks exact latest protected primary, fetches that exact tree and
builds its assets using the existing canonical bounded packager. It inventories
ALL migration files (1..512), including historical files, with source SHA-256.
The archive is explicitly marked `installation_mode=BOOTSTRAP_EMPTY_V1`.
`base_application_sha` equals the selected source SHA in this mode: it is a
source anchor, not an assertion that any previous release existed. The helper
independently compares every source byte with its exact Git blob identity and
checks each migration SHA-256 and the policy-pinned full inventory digest.
Upgrade operations reject a bootstrap archive as an upgrade candidate.

The Owner root console runs `bootstrap-release <application-SHA> <artifact-SHA256>`.
It stages via the existing root-owned inbox then invokes `bootstrap-deploy`.
It skips upgrade preflight and repeats exact-primary CI, independent two-role
review, full confinement, jobs fences, G1 empty-target proofs and current
admission under the deployment lock. No planning receipt authorizes execution.

Current may be absent or point exactly to `releases/wpcg-fixture` (absolute
or relative spelling). Fixture admission is the exact post-strict-cleanup
skeleton: root:root 0755 release directory and exactly `public`, `bootstrap`,
`bootstrap/cache`, `config`, all root:root 0755 directories. No file, symlink,
secret link, application PHP, escape canary, unlisted entry, manifest or real
release qualifies. The strict Gate 2 lifecycle must remove canaries and their
links before real shared secrets/vendor provisioning. The helper does not
remove fixtures to bypass Gate 2, and does not trust a filename. The fixture
pointer remains unchanged until all target, recovery and local acceptance gates.

## Opt-in policy and shared lifecycle

The main versioned root helper policy adds `bootstrap_policy_sha256`, installed
as null. To authorize this mode, root separately provisions mode-0600
`/etc/wpcaregrid-deploy/profiles/bootstrap-policy.json`, hashes its exact bytes
and pins that digest in the enabled versioned policy. Its exact schema is:

```json
{
  "schema": 1,
  "enabled": false,
  "mode": "BOOTSTRAP_EMPTY_V1",
  "application_sha": "EXACT_REVIEWED_PRIMARY_SHA",
  "artifact_sha256": "EXACT_TRANSFERRED_ARCHIVE_SHA256",
  "migration_inventory_sha256": "REVIEWED_FULL_INVENTORY_SHA256",
  "shared_env_sha256": "ROOT_PROVISIONED_ENV_SHA256",
  "shared_vendor_sha256": "ROOT_PROVISIONED_VENDOR_INVENTORY_SHA256",
  "nginx_dump_sha256": "REVIEWED_EXACT_NGINX_T_DUMP_SHA256",
  "local_port": 8443
}
```

This example cannot execute: placeholders are invalid and enabled is false.
The full inventory digest is canonical sorted compact JSON over sorted records
`{name,path,git_blob_sha,sha256}`. Vendor inventory uses the same JSON hash over
relative-path mappings: files map to SHA-256 and directories use a trailing `/`
with value `directory`. Vendor files must be single-link root:root 0644 and
all directories root:root 0755; symlinks/special files refuse. Composer installed
production package versions/references must also exactly match composer.lock.
No Composer, npm, or deploy-owned PHP runs as root.

Shared env remains separately provisioned root-owned 0640 and byte-pinned.
Storage and framework/cache/data, sessions, views and logs must have the
existing PHP identity and 2770 ownership contract. The candidate receives only
the fixed env/storage/vendor links. Cache generation runs under the existing
confined build profile at the final INACTIVE candidate path, then returns
cache ownership to root and verifies entry set, modes and symlink absence.
Shared vendor/env are verified again on resume; caches are not borrowed from
a previous application. No hand-created cache or ledger tables are used.

## Transactions, rehearsal, DBA and recovery

The root-owned fsynced `state/bootstrap-install.json` binds mode, exact source,
archive, authority digest, independently observed empty baseline and fixture.
Its states are ADMITTED, TARGET_READY, RECOVERY_ARTIFACT_VERIFIED,
LOCAL_ACCEPTANCE_VERIFIED, PUBLICATION_STARTED, COMPLETE and RECOVERY_REQUIRED.
The reused versioned DB transaction carries the real empty-schema dump, restore
and rehearsal receipts, per-migration before/after fingerprints, cursor, exact
DBA boundary and ambiguous-mutation recovery state. Its `previous_sha` is the
same source anchor in bootstrap mode; the final deployment receipt explicitly
sets previous_sha null and records source_anchor_sha separately.

A PREEXISTING backup is not required for the independently confirmed empty
schema under the Owner bootstrap decision. No artifact is invented for that
prerequisite. The pipeline can and does create a NEW real empty-schema dump,
restore it on the pinned isolated instance and rehearse every initial migration.
The absent ledger has its own observed hash domain, not the hash of an empty
existing ledger; it never creates or queries the absent table during inspection.
Rehearsal-admin credential, dedicated restore socket and both restore credential
identities are checked before target backup or isolated restore. The exact
trigger pair uses the existing generated transaction definer and cleanup journal.

For bootstrap only, the fixed migration runner disables Laravel's `--isolated`
DB-cache mutex while holding both root deployment and DB transaction locks.
Otherwise an empty database can fail trying to read cache_locks before migrations
create it. This does not select file cache or hand-create cache tables. Each invocation stays bounded by the existing per-migration timeout; the bootstrap
controller has an eight-hour outer wait. All
migrations remain separate ordered invocations in rehearsal and on the target.

The helper NEVER executes either pinned trigger migration on production. It
persists DBA_HANDOFF_REQUIRED and returns HOLD before either target argv exists.
Resume consumes the existing root-owned 0400 transaction-bound DBA receipt,
verifies actual target trigger inventory/definer and schema/ledger/data, and
continues remaining migrations. The DBA must run the two exact files in two
separate per-file invocations in the same order as rehearsal: migrations.batch
participates in the data fingerprint. A combined invocation or normalized batch
numbers cannot satisfy those checkpoints.

Only after all target migrations verify does the pipeline create a real
post-mutation dump, restore it into the transaction's isolated schema, compare
schema/ledger/data, persist backup hash and restore evidence and clean up those
schemas. Failed or ambiguous target execution stays fenced, records a recovery
state and attempts a separately marked actual capture; an unverified capture
never claims a successful restore. Safe unchanged-target failures preserve the
existing explicit retry checkpoint. Partial DDL requires manual recovery.
Process death after PUBLICATION_STARTED is fenced on restart and requires root
recovery. There is no invented old application or claimed automatic DB rollback.

## Local HTTP acceptance and evidence boundary

Root must separately provision and review a TLS vhost listening ONLY on
127.0.0.1:8443 with the production hostname, exact inactive candidate public root
and pinned production FPM socket. The entire `nginx -T` dump is hash-pinned.
The production hostname's 443 vhost must have an unconditional top-level
`return 404`; duplicate/mismatched loopback vhosts or additional listens refuse.
This helper never changes Nginx or opens a public route.

Acceptance uses curl with `--resolve host:port:127.0.0.1`, preserving Host and TLS
SNI, normal certificate verification, no proxy, no redirect, bounded bodies and
timeouts. It proves 443 returns 404 and the candidate's 8443 route returns every
expected application status. Closure is checked before work and acceptance is
repeated around publication. Runtime, confinement, jobs fences, recovery restore
and local acceptance must pass BEFORE atomic current publication. A real release
manifest and success receipt are published only by the actual pipeline; no
baseline manifest, ledger or recovery evidence is fabricated. Public route-open
remains a separate final Owner GO, including monitoring and weekly recovery gates.

Local validation uses mocked MySQL/PHP/host/TLS observations. It exercises real
archive extraction, candidate publication and fsynced transaction journals,
including exact-pair pause/resume, safe retry and ambiguous failure. It is not a
live MySQL rehearsal, host acceptance, browser E2E or production deployment proof.
Local suites passed: 77 successor tests (including 14 first-install tests) and
55 predecessor regressions. The six required CI job names remain unchanged; CI adds the first-install suite
and retains predecessor, runtime, manifest and Phase 2B regressions.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_20.py` | `268c01da8b20797dbedbc85d8caf24a012a5f53cac6f7d3c1a36823f11d70cbb` |
| `scripts/deployment_backend_v2_1_20.py` | `2e203590894e2970546d2b16c7c9207b7216b73538c70f0f7e295b303868a0ac` |
| `scripts/deployment_transaction_v2_1_20.py` | `65f4291218f91a44beda0ae1cff978901dcf0edb9e2220c125fbc18f79a8ac89` |
| `scripts/deployment_environment_contract_2_1_20.py` | `37ff0dc2b6baf4060e2109d9950503b803c5a01f3dcbb779da6418d14cf9feab` |
| `scripts/release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `scripts/production_deploy_controller_2_1_20.py` | `1abb04fc1319d04b766d1a402379e77d2271769bb7c03fcfec69969349377a43` |
| `scripts/install_production_helper_2_1_20.py` | `17c8e4afcc2192369e239df6ea3efb79ce5ee956dd7aec349579788622f1df2c` |
| `helper artifact digest` | `06277af937180a9bde6c9d45507c1be3050ec88a64c76245ca772b67d483f3a2` |
