# Production helper 2.1.20 bootstrap admission foundation

Based on exact local `d46cf95e57fd2e7eabb219c975d20a1841f4ce77` (PR498).
Helper 2.1.19 and confinement 1.0.29 remain byte-identical. This successor keeps
all upgrade paths, exact-primary SHA/CI/two-role review checks, five-profile
confinement, credentials and background-job fences. Installation stays disabled;
Phase B stays DISABLED. No production operation or host access was performed.

## Implemented operation

`production_deploy_controller_2_1_20.py bootstrap-plan <exact-application-SHA>`
(or the identical root-console helper operation) explicitly selects a read-only
first-install inspection. It bypasses upgrade preflight without fabricating an
active application. It runs exact-primary CI/review admission, inventories every
migration from that entire Git tree (bounded at 512, exact Git blob identity),
requires genuine current-link absence and no previous transaction/release
receipts, and holds the normal deployment lock. No package is built by this
operation. Existing package/release commands retain upgrade semantics.

The independently hash-pinned credentials file may additionally contain a
`bootstrap_verifier` object with the existing username/password shape. This
account must differ from target and directly hold global SELECT, SHOW_ROUTINE,
TRIGGER and EVENT privileges, so MySQL metadata visibility cannot hide objects.
Roles, USAGE and inferred visibility do not qualify. Partial REVOKE grants are
refused because they could conceal objects in the target schema. The loader still accepts
all predecessor credential shapes. The helper does not provision this account.

Both identities must authenticate through the dedicated, ownership-verified
G1 production socket and prove MySQL 8.4, the policy-pinned UUID, database
`wpcg_prod_main` and server port 3308. Both must observe zero tables (including
views and any migrations ledger), triggers, events and routines. The socket is
verified before and after the queries. The empty baseline uses a separate
`BOOTSTRAP_EMPTY_V1` hash domain; it never queries a missing migrations table,
creates a ledger or invents upgrade data/schema fingerprints.

Successful planning writes a durable **HOLD** receipt with `admission=PASS`,
`mutation_authorized=false`, the inventory and baseline. The Owner acceptance
for no PREEXISTING backup on independently confirmed empty target is recorded
as PASS with a null artifact; recovery artifacts stay an empty list. This is
neither a deployment success nor recovery evidence. The operation returns exit
3 even when planning succeeds. Failed inspection returns a sanitized HOLD and
does not write a successful planning receipt. Plans are observations, never
execution authority; all proofs must be repeated by a future mutating operation.

## Deliberately incomplete / NO-GO

This is the smallest coherent source foundation, **not first-install deployment
support**. It refuses the current production `releases/wpcg-fixture` link, even
if the filename matches: no reviewed byte-level fixture identity was supplied.
Do not remove the fixture to get past this gate. A follow-up must implement:

1. Digest-pinned bootstrap policy including the exact approved fixture inventory
   (or absence), explicit mutating mode and restart/recovery transaction states.
2. Full-inventory archive schema and independent source-content verification;
   current full inventory contains Git blob identities, not per-file SHA-256.
3. Root-owned staging of a real release with separately provisioned shared env,
   exact-lock shared vendor verification, storage permissions and confined cache
   generation, without needing a previous app or mutating shared cache state.
4. Initial empty schema rehearsal on isolated restore 3309 with its exact fixed
   socket and temporary definer lifecycle, all migrations and durable receipts.
5. Target execution with a separately approved empty-baseline transaction and
   real recovery artifacts after any mutation. Preserve the exact trigger pair
   target refusal and durable `DBA_HANDOFF_REQUIRED` boundary; never auto-run
   either pinned trigger migration on production.
6. Reviewed pinned-local-host/SNI acceptance while the public route stays 404,
   then runtime and recovery gates before publishing a real current release;
   route-open remains a separate final Owner GO.

No isolated DB rehearsal, host acceptance, browser E2E, profile installation,
secret provisioning, migration execution or route change was performed. No app
migrations were added. The six required CI job names are unchanged from 2.1.19.
The new tests use synthetic credentials and mocked MySQL, and must not be cited
as a real MySQL or production rehearsal. CI runs both predecessor regressions
and the new successor runtime/Phase 2B/manifest/admission suites.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_20.py` | `bd954d43ee5cc583eb3b80100021604525062f722c63f0b066eb3a75f6b2e12e` |
| `scripts/deployment_backend_v2_1_20.py` | `d46f48ea406984b6122b2fed168f2fc65997a1721f4820a067c13dcfbb6b57ed` |
| `scripts/deployment_transaction_v2_1_20.py` | `7e62dc8567d0b058901e217157979a3df55321f2bb1cfd9c505ff68bb0cc2ce3` |
| `scripts/deployment_environment_contract_2_1_20.py` | `37ff0dc2b6baf4060e2109d9950503b803c5a01f3dcbb779da6418d14cf9feab` |
| `scripts/release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `scripts/production_deploy_controller_2_1_20.py` | `a2df2b6795b45c20368b487cdc00072af0d6ea8609d0594ed7160472e7d16f50` |
| `scripts/install_production_helper_2_1_20.py` | `699df855f37b464168b913d2e911cdf3762a83b5cc89bf769c0da3cb6b2cea90` |
| `helper artifact digest` | `cf1974cf197a479c6ac3a8e6500ad1bcfd2ba71eeef0830052b7749166cf3a39` |
