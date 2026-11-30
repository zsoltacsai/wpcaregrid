# Production helper 2.1.15, confinement package 1.0.25, and the isolated Phase 2B rehearsal

Helper 2.1.15 is a side-by-side, immutable successor of production helper 2.1.14. It is
bound to the new, side-by-side production-only confinement package **1.0.25**. Helper
2.1.14, package 1.0.24 and every predecessor remain byte-identical and are never edited,
read as a conflict, repaired or overwritten.

The only functional change over 2.1.14 is the **isolated Phase 2B rehearsal route**:

* 2.1.14 cannot complete its own Phase B rehearsal. The 1.0.24 deploy-CLI profile denies
  network and explicitly denies the restore socket, and the 2.1.14 helper refuses the
  migration argv, so the exact trigger pair and the following definer verifier are
  unreachable and the target `DBA_HANDOFF_REQUIRED` boundary cannot be exercised.
* 2.1.15 adds one exact transient AppArmor profile, `wpcaregrid-php-cli-production-phase2b`,
  and one exact CLI contract. That profile can run only `/usr/bin/php8.5 -r <fixed runner>`,
  can read only the release tree/shared vendor/shared `.env`, and can connect only to the
  isolated restore instance socket `/run/mysqld/wpcaregrid-production-restore.sock`. It
  explicitly denies the production instance socket, TCP/IPv4/IPv6, every other socket, the
  deploy state, credentials and backups. The runner embeds the isolated socket path
  literally and has no host/port and no TCP fallback.
* The target path is unchanged. The transaction coordinator still journals
  `DBA_HANDOFF_REQUIRED` at the exact two pinned consecutive migrations and refuses any
  ordinary application-loop call from crossing them. The target migration runner uses the
  existing deploy-CLI profile's production socket, and the helper refuses the pinned pair on
  the target (`phase2b_trigger_pair_target_refused`) before any argv is built. **No target
  privilege, grant or binlog setting is weakened, and the pair never runs on the target
  through this path.**
* The isolated rehearsal uses an explicit, pre-provisioned **rehearsal administrator**
  credential plus transaction-scoped temporary accounts. The helper creates a temporary
  account with schema-scoped `ALL PRIVILEGES` and a global `SUPER` grant **on the dedicated
  isolated instance only** (MySQL 8.4 with `log_bin=ON` and
  `log_bin_trust_function_creators=OFF` still needs `SUPER`/`SET_USER_ID` for trigger
  creation), creates the exact approved definer account with the least three-table `SELECT`
  plus schema `TRIGGER` grants, runs the exact pinned pair, runs the six-trigger definer
  verifier, then kills every session of both accounts, drops both accounts, proves absence
  and journals `CLEANED`. `SUPER` is never granted on the target and is revoked by dropping
  the isolated account.
* The temporary password is generated per transaction with `secrets.token_hex(24)` and is
  only passed to the short-lived transient CLI. **It is never persisted.** The durable
  rehearsal journal contains account names, schema, definer and state, never a password.
  Every FPM process includes the shared abstraction that denies `/proc/*/environ` and
  `ptrace`, so PHP-FPM cannot read the transient CLI's credentials; the FPM profile has no
  restore-socket grant.
* Process death is handled fail-closed. A stale journal is validated against the exact
  transaction, rehearsal schema and definer, then the exact accounts are cleaned and only
  then recreated. Malformed, misowned, linked, writable, wrong-transaction, wrong-schema or
  wrong-definer journals are refused. If cleanup cannot be proven (session kill, drop or
  absence check), the release stops with `phase2b_rehearsal_cleanup_unverified` and the
  journal remains `FAILED`; it is never converted to a pass.
* Host identity is exact. The admin credential is used over the fixed unix socket and the
  helper requires `@@server_uuid` to match the pinned isolated UUID, `@@socket` to equal the
  fixed restore path, and `CURRENT_USER()` to equal exactly `<admin>@localhost`. A TCP-style
  or `@127.0.0.1` identity is refused. The temporary account is `@localhost` and the runner
  is socket-only.

**This is source only.** No VPS/SSH/DB/secret/evidence access, no live operation, no install,
no profile load, no Gate 2 run, no acceptance and no production activation were performed.

## Remaining owner/runtime prerequisites (not satisfiable by this repository change)

The route is complete in source but cannot be honestly declared live-ready until the Owner
provides and verifies all of the following on the real host:

1. A dedicated isolated MySQL 8.4 restore instance actually listening on the exact fixed
   socket `/run/mysqld/wpcaregrid-production-restore.sock` with `log_bin=ON`,
   `binlog_format=ROW` and `log_bin_trust_function_creators=OFF`. The live path has not been
   checked; a different path fails closed.
2. A root-owned, digest-pinned Phase B policy that includes `"restore_socket"` with exactly
   that path, plus the root-owned credentials file containing the existing `target`,
   `isolated` and a new `rehearsal_admin` entry. The rehearsal administrator must be a
   dedicated account `@localhost` with exactly `CREATE USER`, `SUPER`, `PROCESS` and the
   grant option needed to grant the documented temporary privileges on the isolated
   instance. It must not hold target privileges. This is a real privileged credential and
   needs the same protection and review as the other DBA credentials.
3. `DB_PHASE2B_TRIGGER_DEFINER` set to the approved, locked, non-system definer on the
   isolated instance (created by the helper) and on the target (created by the DBA). The
   helper refuses a definer equal to the target application account.
4. Package 1.0.25 installed and its new profile loaded in enforce mode with the exact
   package tree, `SHA256SUMS` digest and binding digest. Gate 2 1.0.25 acceptance/evidence
   has **not** been produced; do not claim it.
5. A live rehearsal window and a separate DBA handoff window. The DBA receipt attestations
   for the target remain exactly as in 2.1.14; they are not produced or verified by this
   helper.
6. The profile stays disabled (`enabled=false`) and Phase B remains `DISABLED` by default.
   Enabling it requires a separately approved policy, recovery evidence, route-closed DB
   checks and a separate Owner route-open GO.

If any prerequisite above is missing or differs, the helper refuses rather than faking a
pass. The target `DBA_HANDOFF_REQUIRED` boundary is deliberately not bypassed.

## Preserved gates

Package 1.0.24, helper 2.1.14, helper 2.1.12, 2.1.11, 2.1.6, 2.1.4 and every predecessor
file remain immutable. The default profile is disabled; Phase B is `DISABLED`; production
activation remains blocked on the approved policy, recovery evidence, route-closed DB checks
and a separate route-open GO. The `5e0e784` dossier remains proposed / NO-GO.

## Required CI checks

The helper requires the exact six check contexts currently produced by
`.github/workflows/ci.yml`:

- `Quality (lint, style, dependencies, build, secrets)`
- `Connector tests in WordPress (PHP 8.4, sqlite)`
- `Connector tests in WordPress (PHP 8.4, mysql)`
- `Connector tests in WordPress (PHP 8.4, mariadb)`
- `Server tests (PHP 8.5, mysql)`
- `Server SQLite regression gate (PHP 8.5)`

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_15.py` | `c73b1829678187ac5c91406354c83a1c794089a08fc89ab7f15711d69f92de46` |
| `scripts/deployment_backend_v2_1_15.py` | `2af0d137e6c13d185b2ba0d46488dbec3d959e229467c2aaf816b35f4662720f` |
| `scripts/deployment_transaction_v2_1_15.py` | `f2c5468d0ebfcbbefdf13c6a17362aeb6533cd926b49e312d1b70ec76733bfb9` |
| `scripts/deployment_environment_contract_2_1_15.py` | `1e03b4b4eb2dadb61acf693aa30047b9849c7a8118f0667571ce2e022f0d7bed` |
| `scripts/release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `scripts/production_deploy_controller_2_1_15.py` | `bcc4dbb9ffadc03305de6645c1cfdb64582bbfdee213e12c1715393dc7f12f3d` |
| `scripts/install_production_helper_2_1_15.py` | `38d1d71f23079c5bd14ba710bb1174c1d17a444a74e8f986d77042fea0a94452` |
| `helper artifact digest` | `9f17ee40560be918fcabb115fe2d8035072e7577a0f9dbf25e54b5e933db0c08` |

## Confinement package 1.0.25 pin

| Value | Pinned |
| --- | --- |
| package version | `1.0.25` |
| package tree | `aef128b3238e29c1f5693e22f1e789d815e1758f` |
| `SHA256SUMS` SHA-256 | `f7fbd85c7f73f9ee40325a26683b44f33a2afa3440a7431c1c7bfd335ff83015` |
| installed files | 10 |
| service roles | `production`, `nginx` |
| transient roles | `production-deploy-cli`, `production-build-cli`, `production-phase2b-cli` |
| binding SHA-256 | `c385fc9923e8f5a750b540d8b5655a91752496083f85a318b74423184e9732cf` |

See [Confinement package 1.0.25](PHP_FPM_CONFINEMENT_PHASE2B_1_0_25.md) for the profile
and its limits.
