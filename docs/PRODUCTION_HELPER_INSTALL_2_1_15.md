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
  can read only the release tree/shared vendor/shared `.env`, can write only the approved
  shared cache/log surfaces, and can connect only to the isolated restore instance socket
  `/run/mysqld/wpcaregrid-production-restore.sock`. It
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
  credential plus one transaction-scoped account. That account's name is exactly the
  approved `DB_PHASE2B_TRIGGER_DEFINER` value; the helper creates it on the dedicated
  isolated instance with schema-scoped `ALL PRIVILEGES` and a global `SUPER` grant (MySQL
  8.4 with `log_bin=ON` and `log_bin_trust_function_creators=OFF` still needs
  `SUPER`/`SET_USER_ID` for trigger creation), runs the unmodified pinned pair as that exact
  account, runs the six-trigger definer verifier, then kills every session of the account,
  drops it, proves absence and journals `CLEANED`. Because the pair runs as the configured
  definer, the implicit MySQL trigger DEFINER matches `DB_PHASE2B_TRIGGER_DEFINER` rather
  than an unrelated executor account. `SUPER` is never granted on the target and disappears
  with the dropped isolated account.
* Before creating anything, the helper proves the existing isolated credential authenticates
  over the exact socket as exactly `<isolated-user>@localhost` (not TCP, `127.0.0.1` or a
  wildcard identity). After creating the account, and before the first pair migration, it
  proves the generated rehearsal credential authenticates as exactly
  `DB_PHASE2B_TRIGGER_DEFINER`. The fixed runner clears Laravel `DB_URL` so a stale URL
  cannot override the explicit unix socket.
* The helper root-verifies the restore socket before any admin query: exact path, socket
  type, `mysql` ownership, trusted parents, exactly one listening inode in `/proc/net/unix`,
  and the active `mysql@wpcaregrid-production-restore.service` MainPID,
  `/usr/sbin/mysqld` executable and owning socket fd.
* The account password is generated per transaction with `secrets.token_hex(24)` and is
  only passed to the short-lived transient CLI. **It is never persisted.** The durable
  rehearsal journal contains account names, schema, definer and state, never a password.
  Every FPM process includes the shared abstraction that denies `/proc/*/environ` and
  `ptrace`, so PHP-FPM cannot read the transient CLI's credentials; the FPM profile has no
  restore-socket grant.
* Process death is handled fail-closed. A stale journal is validated against the exact
  transaction, rehearsal schema and definer, then the exact account the dead run recorded as
  created is cleaned and only then recreated. Malformed, misowned, linked, writable,
  wrong-transaction, wrong-schema or wrong-definer journals are refused. If cleanup cannot
  be proven (session kill, drop or absence check), the release stops with
  `phase2b_rehearsal_cleanup_unverified` and the journal remains `FAILED`; it is never
  converted to a pass.
* **PREPARED/create crash window:** the journal is written `PREPARED` with
  `definer_created=false` before `CREATE USER`, then `ACCOUNT_CREATED` with
  `definer_created=true` after it. If the process dies between those two writes, a later run
  cannot prove whether the account exists because of this helper or a foreign actor. It
  therefore refuses with `phase2b_rehearsal_cleanup_unverified` / `FAILED`, never drops an
  account it cannot prove it created, and requires **manual recovery**. This window is
  documented as fail-closed, not auto-recovered.
* Host identity is exact. The admin credential is used over the fixed unix socket and the
  helper requires `@@server_uuid` to match the pinned isolated UUID, `@@socket` to equal the
  fixed restore path, and `CURRENT_USER()` to equal exactly `<admin>@localhost`. A TCP-style
  or `@127.0.0.1` identity is refused. The existing isolated credential must likewise be
  socket-authenticated, and the rehearsal account must authenticate as exactly the
  configured definer.

**This is source only.** No VPS/SSH/DB/secret/evidence access, no live operation, no install,
no profile load, no Gate 2 run, no acceptance and no production activation were performed.

## Remaining owner/runtime prerequisites (not satisfiable by this repository change)

The route is complete in source but cannot be honestly declared live-ready until the Owner
provides and verifies all of the following on the real host:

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
   `mysql.user` (the helper's existence check reads it), and the grant option needed to
   grant the documented schema-scoped `ALL` plus global `SUPER` on the isolated instance. It
   must not hold target privileges. This is a real privileged credential and needs the same
   protection and review as the other DBA credentials.
3. `DB_PHASE2B_TRIGGER_DEFINER` set to the approved, locked, non-system definer on the
   isolated instance (created and dropped by the helper) and on the target (created by the
   DBA). The helper refuses a definer equal to the target application account, creates the
   isolated account with exactly that identity, and verifies the generated credential
   authenticates as it before the pair. The runner is socket-only, so a definer identity that
   cannot authenticate over the unix socket fails closed.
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

The `Server tests (PHP 8.5, mysql)` job also runs
`scripts/tests/phase2b-mysql-trigger-definer-integration-2-1-15-test.py` against the
disposable MySQL 8.4.11 recovery service with `log_bin=ON` and
`log_bin_trust_function_creators=OFF`. It proves error 1419 without `SUPER` and that an
implicit trigger DEFINER equals the executing account. It is a mechanism proof, not a
live host/socket/AppArmor rehearsal.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_15.py` | `c73b1829678187ac5c91406354c83a1c794089a08fc89ab7f15711d69f92de46` |
| `scripts/deployment_backend_v2_1_15.py` | `b08a3d1bbabf2c7b33e3bf56f285074234186679236d2b3b0ff18f4ed3c3512b` |
| `scripts/deployment_transaction_v2_1_15.py` | `f2c5468d0ebfcbbefdf13c6a17362aeb6533cd926b49e312d1b70ec76733bfb9` |
| `scripts/deployment_environment_contract_2_1_15.py` | `627198d7f030df060362cd09752735bf1456e2174bcc5a75dd64cf2d2e062198` |
| `scripts/release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `scripts/production_deploy_controller_2_1_15.py` | `54bff65c6151b0c579d2c81b7e40b4410ce4192ff507dac152deb2ce29c33444` |
| `scripts/install_production_helper_2_1_15.py` | `93d6e15907cc39bd01985507a0bd44b83ef5c588d969e5773978b1ed3e7d9b47` |
| `helper artifact digest` | `0014a977395701b8afa1bfdc9c4145414fd9a27407d13bd1be9786dcfe1110b5` |

## Confinement package 1.0.25 pin

| Value | Pinned |
| --- | --- |
| package version | `1.0.25` |
| package tree | `20c48131464b2b283ae734a8c6d17317b21190de` |
| `SHA256SUMS` SHA-256 | `5d1500b05bf4d7cc69de68fcdf7f5cbb5d308f0c3265213219ca4f0b137d7e02` |
| installed files | 10 |
| service roles | `production`, `nginx` |
| transient roles | `production-deploy-cli`, `production-build-cli`, `production-phase2b-cli` |
| binding SHA-256 | `9fecee332c58b3157ab4170f62c6824a4f0133522abe17378a90e1a6f16770c1` |

See [Confinement package 1.0.25](PHP_FPM_CONFINEMENT_PHASE2B_1_0_25.md) for the profile
and its limits.
