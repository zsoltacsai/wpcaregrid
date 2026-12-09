# Production helper 2.1.18, confinement package 1.0.28, and the five-profile Gate 2 harness

Helper 2.1.18 is a side-by-side, immutable successor of production helper 2.1.15. It is
bound to the side-by-side production-only confinement package **1.0.28**. Helper 2.1.15,
package 1.0.25 and every predecessor remain byte-identical and are never edited, read as a
conflict, repaired or overwritten.

The functional changes over 2.1.15 are the **versioned Gate 2 acceptance harness** for package
1.0.28 and the reviewed Phase 2B socket-routing corrections: every isolated SQL query, restore
import, fingerprint and schema cleanup uses the exact restore Unix socket; the trigger inventory
uses the temporary definer credential; and root-side endpoint checks run before destructive
isolated operations. The shared `www-data` identity, production-only roles and fail-closed target
boundary remain unchanged:

* 1.0.28 carries the 1.0.25 runtime profiles byte-for-byte, including the isolated Phase 2B
  transient profile `wpcaregrid-php-cli-production-phase2b` and its exact restore-socket
  contract. It adds an `acceptance/` harness (matrix, collector, fixtures, probe, verifier,
  rollback and fence tools) with **five exact profiles** in the pinned order
  `wpcaregrid-nginx`, `wpcaregrid-php-fpm-production`,
  `wpcaregrid-php-cli-production-build`, `wpcaregrid-php-cli-production-deploy`,
  `wpcaregrid-php-cli-production-phase2b`.
* The harness declares **22 fixture status objects**, including the shared
  `storage/framework/views` directory and a canary view file, so the Phase 2B profile's
  views write grant is exercised. All 22 objects must be present before the probes and
  removed before real production secrets are provisioned.
* Probe-profile derivation is digit-safe: a profile name may contain digits
  (`...-production-phase2b`), and the derived `<profile>-probe` profile is still the exact
  same policy plus the python/stdlib/self-stat probe rules.
* The verifier permits the `production-phase2b-cli` transient class to hold exactly the
  fixed restore socket descriptor. The production instance socket, the distribution socket,
  every other `/run/mysqld` descriptor and every other control-plane descriptor still fail
  closed.
* The rollback order treats the Phase 2B label as secret-bearing: no peer is returned to
  unconfined while a Phase 2B CLI (which receives the transaction-scoped definer credential)
  is still running.
* The paired `1.0.28-post-io-v1` runner/bridge requires all five profiles and rejects a
  four-profile, reordered, duplicate or mislabelled report. A strict PASS still needs five
  clean profiles with zero hard failures, zero unproven checks and verified fixture cleanup.

The Phase 2B rehearsal semantics are preserved from 2.1.15: the exact two pinned trigger
migrations and the six-trigger definer verifier run only against the isolated restore schema,
the transaction-scoped definer account is created and dropped per transaction, its password
is never persisted, and the target still pauses at `DBA_HANDOFF_REQUIRED`. The pinned pair is
refused on the target before any migration argv. Before any target backup or migration, the
helper validates `DB_PHASE2B_TRIGGER_DEFINER` when either the pinned pair or the forward
definer-verifier migration is pending. This includes a verifier-only release whose trigger pair
was applied by an earlier authorized DBA handoff, so a missing/wrong definer holds before any
earlier target migration can run.

Before each target migration argv, the helper verifies the owning production MySQL socket.
Root-side target backup and fingerprint operations remain on their separately policy-bound
loopback TCP endpoint; this change does not describe them as Unix-socket operations. Before
the temporary definer account is killed/dropped, the helper rechecks the restore socket and
the administrator identity. Before the final isolated-schema cleanup, it rechecks the restore
socket and isolated credential identity.

**This is source only.** No VPS/SSH/DB/secret/evidence access, no live operation, no install,
no profile load, no Gate 2 run, no acceptance and no production activation were performed by
this change. Activation remains disabled.

## Remaining owner/runtime prerequisites (not satisfiable by this repository change)

The package and harness are complete in source but cannot be honestly declared live-ready
until the Owner provides and verifies all of the following on the real host:

1. A dedicated isolated MySQL 8.4 restore instance actually listening on the exact fixed
   socket `/run/mysqld/wpcaregrid-production-restore.sock` with `log_bin=ON`,
   `binlog_format=ROW` and `log_bin_trust_function_creators=OFF`. The helper root-verifies
   the socket type/owner/single listener and the owning
   `mysql@wpcaregrid-production-restore.service` MainPID before any admin query. The live
   path has not been checked; a different path fails closed.
2. A root-owned, digest-pinned Phase B policy that includes `"restore_socket"` with exactly
   that path, plus the root-owned credentials file containing the existing `target`,
   `isolated` and a new `rehearsal_admin` entry. The existing `isolated` credential must
   authenticate over that unix socket as exactly `<isolated-user>@localhost`. The rehearsal
   administrator must be a dedicated account `@localhost` with `CREATE USER`/`DROP USER`,
   `SUPER` (with grant option), `PROCESS` (to list and terminate sessions), `SELECT` on
   `mysql.user`, and the grant option needed for the documented schema-scoped `ALL` plus
   global `SUPER` on the isolated instance. It must not hold target privileges.
3. `DB_PHASE2B_TRIGGER_DEFINER` set to the approved, locked, non-system definer on the
   isolated instance (created and dropped by the helper) and on the target (created by the
   DBA). The helper refuses a definer equal to the target application account.
4. Package 1.0.28 installed and its five profiles loaded in enforce mode with the exact
   package tree, `SHA256SUMS` digest and binding digest. A fresh live five-profile Gate 2
   run, its correlated audit capture and verified fixture cleanup have **not** been
   produced; do not claim a Gate 2 PASS.
5. A live rehearsal window and a separate DBA handoff window. The DBA receipt attestations
   for the target remain exactly as in 2.1.15; they are not produced by this helper.
6. The profile stays disabled (`enabled=false`) and Phase B remains `DISABLED` by default.
   Enabling it requires a separately approved policy, recovery evidence, route-closed DB
   checks and a separate Owner route-open GO.

If any prerequisite above is missing or differs, the helper refuses rather than faking a
pass. The target `DBA_HANDOFF_REQUIRED` boundary is deliberately not bypassed.

## Preserved gates

Package 1.0.27, helper 2.1.17, package 1.0.26, helper 2.1.16, and every
predecessor file remain immutable. The default profile is disabled; Phase B is `DISABLED`;
production activation remains blocked on the approved policy, recovery evidence, route-closed
DB checks and a separate route-open GO. The `5e0e784` dossier remains proposed / NO-GO.

## Required CI checks

The helper requires the exact six check contexts currently produced by
`.github/workflows/ci.yml`:

- `Quality (lint, style, dependencies, build, secrets)`
- `Connector tests in WordPress (PHP 8.4, sqlite)`
- `Connector tests in WordPress (PHP 8.4, mysql)`
- `Connector tests in WordPress (PHP 8.4, mariadb)`
- `Server tests (PHP 8.5, mysql)`
- `Server SQLite regression gate (PHP 8.5)`

The `Server tests (PHP 8.5, mysql)` job also runs
`scripts/tests/phase2b-mysql-trigger-definer-integration-2-1-15-test.py` against the
disposable MySQL 8.4.11 recovery service with `log_bin=ON` and
`log_bin_trust_function_creators=OFF`. It is a mechanism proof, not a live
host/socket/AppArmor rehearsal.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_18.py` | `7a6d353d7e1d50d73438af89229a2ec16862f6243e62430efbd042a080a7cea4` |
| `scripts/deployment_backend_v2_1_18.py` | `6763aa39a399482210aaf83b57235933daeadbfb5300a1a39157862e6d3f3c98` |
| `scripts/deployment_transaction_v2_1_18.py` | `f91b7d9f76401dcb0a1436189129e51bca432b7672cdc7084d85bd8a75a0eb68` |
| `scripts/deployment_environment_contract_2_1_18.py` | `ceb26117a79907d71040839719952ede4fcb56ed17bce4878a835172242f9303` |
| `scripts/release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `scripts/production_deploy_controller_2_1_18.py` | `ab3cd1b382d2c9d23597002cf9907b866268af358628e131aa77dc326f10956a` |
| `scripts/install_production_helper_2_1_18.py` | `76fa774b73c85a0af5cbdd23d7029ff0fa9d4abcc4433d4df0ef3c1e80530c6c` |
| `helper artifact digest` | `e76b69c72fd34edd8036877e64eba492abb5380cc54c78b9735a4e498aa2bfc5` |

## Confinement package 1.0.28 pin

| Value | Pinned |
| --- | --- |
| package version | `1.0.28` |
| package tree | `a4288ebd9ca4bd3c6a4583344a044253c1c99e18` |
| `SHA256SUMS` SHA-256 | `916da2b803004f481b1d25e3e16de70f7b21c9047233a25e4c0efde7537b66cc` |
| installed files | 10 |
| service roles | `production`, `nginx` |
| transient roles | `production-deploy-cli`, `production-build-cli`, `production-phase2b-cli` |
| binding SHA-256 | `b9362df3f7185b339c33ff765574d27393848582bc6f9f2284d45bcdb0d6cf8c` |

See [Confinement package 1.0.28](PHP_FPM_CONFINEMENT_GATE2_1_0_28.md) for the five-profile
Gate 2 harness and its limits.
