# Production helper 2.1.14, confinement package 1.0.24, and the Phase 2B DBA handoff

Helper 2.1.14 is a side-by-side, immutable successor of production helper 2.1.12. It is bound to the merged production-only confinement package 1.0.24; the privileged model, profile-enabled default and Phase B/recovery gates are unchanged. It recognizes only production FPM and Nginx as required service roles; production build/deploy CLI processes remain short-lived transient classes. It does not require staging-next FPM, staging schedulers, supervisor, staging jobs, or demo vhosts. The generic `php8.5-fpm.service` is inventoried as a forbidden sentinel and any process there fails acceptance.

The functional changes over 2.1.12 are (1) the hardened Phase B backup-SQL guard, which accepts ordinary MySQL dumps including decimals, dotted data values, stored-object bodies and `NEW.`/`OLD.` references while refusing cross-schema references and dangerous session/global statements; and (2) the **durable Phase 2B DBA handoff**. When a release carries the exact two pinned Phase 2B trigger migrations, the deployment pauses at that boundary, keeps the route-worker-scheduler fences and maintenance gate closed, journals a `DBA_HANDOFF_REQUIRED` pause, and resumes the remaining migrations as the original application/migration account after consuming a root-owned, transaction-bound, mode-`0400`, single-link DBA receipt. The helper verifies the receipt, requires the configured definer to differ from the target application account (`phase2b_definer_matches_target_account` HOLD otherwise), and verifies the six trigger definitions; the DBA privilege-revocation and session-termination fields are operator attestations, not live queries performed by this helper.

Package 1.0.24 keeps the shared `www-data` UID/GID 33 model and Invariant I. No production group-readable secret or route may exist before every actual UID/GID/supplementary-GID 33 peer has passed enforce-profile binding and live acceptance. Unknown, unconfined, missing, unreadable, or unstable peers fail closed. Before acceptance, the stock `php8.5-fpm.service` must be absent or stopped/masked, and there must be no unknown process with UID/GID/supplementary-GID 33. Production jobs stay fenced. PHP 8.4 denials remain defense in depth; this repository change does not install, stop, or alter PHP 8.4 or other host services.

The helper's peer/service label contract mirrors package 1.0.24 exactly. For each expected profile it accepts only the direct `<profile> (enforce)` label and the single observed `unconfined//&<profile> (enforce)` stack, the same two forms accepted by `deploy/php-fpm-confinement/1.0.24/acceptance/probe.py` and `verify-acceptance.py`. Any other stack, a doubled stack, a profile/probe suffix, a bare profile, or a wildcard match is refused; `unconfined`, complain and kill modes remain refusals. The rule applies to bound service main labels, the same-UID peer inventory and the per-service cgroup member inventory.

The Nginx profile is part of the production security domain and is restricted to the production vhost, production public release tree, production FastCGI socket, and `wpcaregrid.com` TLS material. It denies staging/demo web roots, unrelated TLS domains, generic FPM sockets, and PHP 8.4 sockets.

The gate order is unchanged: install package/system components; bind profiles in enforce mode; run fixture-only, route-closed live peer acceptance before installing the helper that provisions root-private control directories; remove fixtures; install/verify the helper; obtain the Owner's explicit procedural acknowledgment of any profile-qualified UNPROVEN IDs with the exact matrix, boot, phase, profile, and evidence digest; only then place Owner-provided production configuration/secrets; pass separate route-closed DB/application checks; then open the route under a separate Owner GO and verify external HTTPS. No repository change or CI pass authorizes host execution, secret placement, route opening, or production activation.

## Phase 2B DBA handoff (2.1.14)

The MySQL 8.4.x target enables binary logging (`log_bin=ON`, `binlog_format=ROW`) with `log_bin_trust_function_creators=OFF`; the ordinary migration account therefore receives error 1419 when creating the six append-only Phase 2B triggers. The existing `docs/PHASE2B_DBA_MIGRATION_RUNBOOK.md` is staging-next-specific and is not a production procedure. Helper 2.1.14 implements the controller side of the production handoff without ever weakening target grants or binlog settings, and without running the full target migration set under the DBA account. **The helper's own Phase B rehearsal cannot currently complete the pinned trigger pair and forward definer verifier, so it fails before the `DBA_HANDOFF_REQUIRED` pause is reachable. Activation remains blocked until that rehearsal path has an exact, tested design.**

The two pinned migrations are, exactly:

| Migration | SHA-256 |
| --- | --- |
| `2026_11_02_000002_create_transition_v2_requests_table.php` | `f616d65af26cce1677582b48d3165b8e5811169f1a8735d221b8e5d82ae494da` |
| `2026_11_02_000003_create_transition_history_events_table.php` | `fec0ae70fcd373bce7f21ec5dc274c9f53d9961d5c0833b92ab437912741e5c1` |

When both are present in a release manifest and are consecutive, the transaction coordinator (`scripts/deployment_transaction_v2_1_14.py`) enforces the pair order, journals a durable pause immediately before the first migration, and refuses any ordinary application-loop call from crossing that boundary. The backend then reads a root-owned, mode-`0400`, single-link receipt at `.../state/phase2b-dba-receipt-<transaction-id>.json` and validates:

- the exact transaction/release/artifact/source/target identity and the two migration SHA-256 values;
- the before/after schema, ledger and data fingerprints plus the complete Laravel migration ledger at each of the two checkpoints;
- the approved `DB_PHASE2B_TRIGGER_DEFINER` from the protected shared Laravel environment, distinct from the target application account and from the validator's explicit reserved-account denylist. The Owner/DBA must approve the dedicated identity; the code cannot identify every host-specific system account;
- the `dba` attestation fields (`temporary_super_revoked`, `elevated_sessions_terminated`, `global_privileges_only_usage`, `account_locked`, `definer_durable`, `schema_grants_minimized`) and the exact six trigger definitions observed in `information_schema` agreeing with the receipt definer. The helper does not independently query MySQL grants, account lock state, or active sessions; these lifecycle claims remain DBA attestations and supporting command output must be retained through the approved evidence process.

The self-hash is integrity only; receipt authority is the protected root-only state directory, the exact transaction-bound filename, root ownership, mode `0400`, and single-link check. Missing, stale, malformed, altered, wrong-SHA, wrong-target, or wrong-definer evidence keeps the durable pause intact. The DBA must attest that the locked definer keeps only the three table `SELECT` grants and schema `TRIGGER` grant, that `SUPER` was revoked, and that elevated sessions were terminated; the helper does not query these facts itself. `REVOKE`/`ACCOUNT LOCK` alone do not terminate an already-open session. After consumption the remaining pinned migrations resume as the original application/migration account through the same controller transaction. Repeating a completed resume is idempotent and never advances the cursor again. The Laravel ledger is never written by hand, the full migration set is never run as the DBA, trust creators is never enabled, and production schemas are never dropped or recreated.

## Release review policy V3.1 remains the active installed policy

Helper 2.1.14 loads `scripts/release_review_policy_v3_1.py` unchanged and enforces the V3.1 two-role (`integration_qa`, `appsec`) exact-head review contract. `docs/RELEASE_REVIEW_POLICY.md` remains the normative release-review policy document.

`scripts/release_admission_v3.py` and its `scripts/release_review_policy_v3_2.py` companion are a separately reviewed candidate admission contract. They are **not** adopted, imported, pinned or enabled by helper 2.1.14 or by any installed production policy. Do not treat V3.2 or `release_admission_v3.py` as the installed policy until a separately reviewed, versioned helper binds them and the Owner approves that successor.

Package 1.0.12/helper 2.1.11, package 1.0.7/helper 2.1.6, helper 2.1.12 and all previously released files remain immutable and must not be edited. Helper 2.1.14 installs only its own targets (`/usr/local/libexec/wpcaregrid-deploy/production/2.1.14/`, `/etc/wpcaregrid-deploy/profiles/production-v2.1.14.json` and the 2.1.14 private inbox). The 2.1.11, 2.1.12 and 2.1.4 directories, policies and files are never read as a conflict, touched, repaired or overwritten. The profile stays disabled; enabling it requires a separately approved schema-2 policy whose PHP-FPM confinement binding exactly matches the compiled 1.0.24 pin, plus the separate recovery and Owner gates above.

## Required CI checks

The helper requires the exact six check contexts currently produced by `.github/workflows/ci.yml`:

- `Quality (lint, style, dependencies, build, secrets)`
- `Connector tests in WordPress (PHP 8.4, sqlite)`
- `Connector tests in WordPress (PHP 8.4, mysql)`
- `Connector tests in WordPress (PHP 8.4, mariadb)`
- `Server tests (PHP 8.5, mysql)`
- `Server SQLite regression gate (PHP 8.5)`

This document and the 2.1.14 manifest are a source release artifact, not a release-candidate selection. No production release SHA is selected here, and the `5e0e784` release dossier remains **proposed / NO-GO**; it is not promoted, retagged or superseded implicitly by this helper.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_14.py` | `bb53462955aea1717ce78cab67ad34a75feb8b8e9e06d4a7d3f450a2b992b084` |
| `scripts/deployment_backend_v2_1_14.py` | `9e155ebeecc9dc3be290cb639110b20817ebc367c01798d79d7ddb8bfcdf9354` |
| `scripts/deployment_transaction_v2_1_14.py` | `4565de41b5539b9d46e84b4c43b193fe34dd3125e4095078424ad073cd22b88e` |
| `scripts/deployment_environment_contract_2_1_14.py` | `116982af6d5a57b099b005d515389b68696498b75171b0953bd5b0c565f5e0e2` |
| `scripts/release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `scripts/production_deploy_controller_2_1_14.py` | `0cfd366c4e0ac43a1f42ec24b4db751c2094f8e7e0d92843bf51d0b11dbda880` |
| `scripts/install_production_helper_2_1_14.py` | `9e28535d467b0e8ea7c26378e7f6724b91e929bde3ea60de817cbad0110ca9ab` |
| `helper artifact digest` | `14d6aae489254b1ea737a96c3f316f2de310a3096d8f121aa15df7c5ab917dd7` |

## Confinement package 1.0.24 pin

| Value | Pinned |
| --- | --- |
| package version | `1.0.24` |
| package tree | `ba9968b3b545a4fe8893d675bb771b8400d3cf70` |
| `SHA256SUMS` SHA-256 | `d55825ffbf16b5b5c17dc96536553bbbc1b22d58848687048c85fcc3ceb059ab` |
| installed files | 9 |
| service roles | `production`, `nginx` |
| transient roles | `production-deploy-cli`, `production-build-cli` |
| binding SHA-256 | `4c4d084f1b62499eece673da22b48b7b04b4afff06e69898759e2a2dec35e246` |

## Release-candidate gates (reported, not selected)

- **This change:** helper 2.1.14 + package 1.0.24 binding + the Phase 2B DBA handoff, source only. It does not select or approve a release SHA.
- **`5e0e784` dossier:** remains `PROPOSED_NOT_APPROVED` / `NO_GO`. It is not promoted by this change.
- **Still required before any activation:** exact candidate selection and Owner GO; fresh exact-release CI and independent V3.1 reviews bound to that exact PR head; real package staging and Gate 2 evidence for 1.0.24; root-console install verification; separately approved enabled policy; recovery evidence; route-closed DB/application checks; and a separate route-open GO. No host, VPS, SSH, secret, install, reload, database, acceptance or production operation was performed for this change.
