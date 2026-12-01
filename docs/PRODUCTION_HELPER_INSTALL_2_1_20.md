# Production helper 2.1.20 bounded first install

Integrates source-approved bootstrap commit
`2d069bea4b49d55efa335c88aab5169d3e37528a` onto merged primary
`a61790202c36ec0078ce36de674d2a58eba7b156` (PR #498).
Helper 2.1.19 and confinement 1.0.29 remain byte-identical to that primary;
2.1.20 pins its finalized strict five-profile Gate 2 package. No 1.0.30 or
1.0.31 composite work is included.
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

Current must be absent. Strict Gate 2 cleanup removes both `current` and
`releases/wpcg-fixture`, including the root directory. A dangling pointer,
leftover fixture root or manufactured empty skeleton is refused. The helper
never manufactures or deletes a fixture to satisfy admission. Provision real
shared secrets/vendor only after strict cleanup has completed.

Planning, packaging and candidate verification use one canonical sorted inventory
from Git mode `100644` files only, with exactly `name`, `path`, `git_blob_sha` and `sha256` for every migration.
The per-file SHA-256 comes from verified Git blob bytes; the digest uses compact,
sorted-key ASCII JSON. `migration_inventory_sha256` in the planning receipt,
bootstrap archive manifest and independent bootstrap policy must match.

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
archive, authority digest, independently observed empty baseline and genuine absence.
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
continues remaining migrations. For bootstrap the receipt `source_sha256` must
equal the selected `application_sha`: no prior application exists. The internal
transaction uses that selected SHA solely as a source anchor; all external
bootstrap results and release receipts report `previous_sha: null`. Upgrade
receipts retain their previous-application source contract. The DBA must run the two exact files in two
separate per-file invocations in the same order as rehearsal: migrations.batch
participates in the data fingerprint. A combined invocation or normalized batch
numbers cannot satisfy those checkpoints.

Only after all target migrations verify does the pipeline create a real
post-mutation dump, restore it into the transaction's isolated schema, compare
schema/ledger/data, persist backup hash and restore evidence and clean up those
schemas. Restoring foreign-definer triggers uses only the existing isolated
`rehearsal_admin`, with pre-provisioned SUPER and SET_ANY_DEFINER privileges.
The helper refuses a preexisting definer, journals intent, creates the exact
locked definer with only SELECT/TRIGGER on the two transaction schemas, imports
as the isolated admin, then drops the schemas and definer and verifies absence.
It neither grants to the app account nor changes binary logging. Interrupted
account-creation intent requires manual recovery; it never adopts or drops an
unproven account. Cleanup failures remain recorded and block publication. Failed or ambiguous target execution stays fenced, records a recovery
state and attempts a separately marked actual capture; an unverified capture
never claims a successful restore. Safe unchanged-target failures preserve the
existing explicit retry checkpoint. Partial DDL requires manual recovery.
A recorded recovery dump is reopened and hash-verified on resume, never
replaced. Capture intent is durable before dumping. A crash before its path/hash
checkpoint, or a leftover journal temporary file, requires manual recovery to
identify and retain incomplete/unrecorded evidence. Maintenance and journal
failures are recorded separately from the original failure cause; all recovery
marks are attempted even if another fails.
Process death after PUBLICATION_STARTED is fenced on restart and requires root
recovery. There is no invented old application or claimed automatic DB rollback.

## Local HTTP acceptance and evidence boundary

Root must separately provision and review a TLS vhost listening ONLY on
127.0.0.1:8443 with the production hostname, exact inactive candidate public root
and pinned production FPM socket. The entire `nginx -T` dump is hash-pinned.
The production hostname's 443 vhost must have an unconditional top-level
`return 404`; duplicate/mismatched loopback vhosts or additional listens refuse.
Listen addresses/ports and SSL flags are parsed independently of flag order.
For the exact production server name only TLS 443 public listeners are admitted;
port 80 and alternate ports refuse. This is scoped to the production server
name and does not audit unrelated hosts, wildcard routing, an upstream proxy or
external DNS routes.
This helper never changes Nginx or opens a public route.

Acceptance uses the canonical portless `https://HOST/path` URL and
`--connect-to HOST:443:127.0.0.1:8443`, preserving the portless HTTP Host,
TLS SNI and normal certificate verification, with no proxy or redirect and bounded
bodies/timeouts. The origin 443 probe uses the same canonical URL and loopback
peer. Curl failures return fixed sanitized codes, separate from status mismatch.
The receipt records `public_route: ORIGIN_LOOPBACK_443_CLOSED`: this is origin-only
evidence, not a claim about an external route. It proves origin 443 returns 404
and the candidate's 8443 route returns every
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
Local integration suites passed: 88 successor tests (including 14 first-install
tests and 10 review regressions), 56 predecessor regressions and 53 strict
1.0.29 tests. The real MySQL restore remains pending CI; it was not run locally. The six required CI job names remain unchanged; CI adds the first-install suite
and retains predecessor, runtime, manifest and Phase 2B regressions.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_20.py` | `64d64a2239b3bd79b14faf5a5141514f23f9d5d07fa50a534db336f9217c2b5f` |
| `scripts/deployment_backend_v2_1_20.py` | `7dba34523756180219c8001d4d07f6e2e880e737becfad19d8bde799f4b8dc31` |
| `scripts/deployment_transaction_v2_1_20.py` | `4234ad866a838fa9b4e0a9c27d8033af5ed65aff9b1fa01b6b0f86edde96ad53` |
| `scripts/deployment_environment_contract_2_1_20.py` | `6750152d3ea24ce7a02e77445d71894f4af3a5fe77ec44baca9c01ec90801ed9` |
| `scripts/release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `scripts/production_deploy_controller_2_1_20.py` | `8b8cb79880f186fb2b6ff7652bd9547b137c3c2eec19e60ca2d385f62374f43f` |
| `scripts/install_production_helper_2_1_20.py` | `a441db3f09a58915ef57a4a1f4f91fc1a7d58bba047266fee75ed3d384912fbe` |
| `helper artifact digest` | `178c5e25ca03bebb1a41af4e9ca01454f4608009672c48ea9aa516e879e48e10` |

The local review regressions exercise real curl against a disposable trusted TLS
server, actual Git inventory and candidate drift, policy bytes, shared-input
hashes, Composer provenance, Nginx listen variants and recovery failures. The
separate disposable MySQL 8.4 CI test exercises the actual validated dump import
and definer lifecycle with binary logging enabled and trust creators OFF.
Local execution skips that test when the explicit CI service is unavailable;
this is not live production, AppArmor or host acceptance proof.
