# Production helper 2.1.12 and confinement package 1.0.24

Helper 2.1.12 is a side-by-side, immutable successor of production helper 2.1.11. It is bound to the merged production-only confinement package 1.0.24; the privileged model, profile-enabled default and Phase B/recovery gates are unchanged. A follow-up on the still-unpublished 2.1.12 adds the exact 1.0.24 enforce-label contract, corrects the required CI check set, and documents the active V3.1 review policy; version identity 2.1.12 and the 1.0.24 binding are unchanged. It recognizes only production FPM and Nginx as required service roles; production build/deploy CLI processes remain short-lived transient classes. It does not require staging-next FPM, staging schedulers, supervisor, staging jobs, or demo vhosts. The generic `php8.5-fpm.service` is inventoried as a forbidden sentinel and any process there fails acceptance.

Package 1.0.24 keeps the shared `www-data` UID/GID 33 model and Invariant I. No production group-readable secret or route may exist before every actual UID/GID/supplementary-GID 33 peer has passed enforce-profile binding and live acceptance. Unknown, unconfined, missing, unreadable, or unstable peers fail closed. Before acceptance, the stock `php8.5-fpm.service` must be absent or stopped/masked, and there must be no unknown process with UID/GID/supplementary-GID 33. Production jobs stay fenced. PHP 8.4 denials remain defense in depth; this repository change does not install, stop, or alter PHP 8.4 or other host services.

The helper's peer/service label contract mirrors package 1.0.24 exactly. For each expected profile it accepts only the direct `<profile> (enforce)` label and the single observed `unconfined//&<profile> (enforce)` stack, the same two forms accepted by `deploy/php-fpm-confinement/1.0.24/acceptance/probe.py` and `verify-acceptance.py`. Any other stack (`other//&<profile> (enforce)`), a doubled stack (`unconfined//&<profile>//&extra (enforce)`), a profile/probe suffix, a bare profile, or a wildcard match is refused; `unconfined`, complain and kill modes remain refusals. The rule applies to bound service main labels, the same-UID peer inventory and the per-service cgroup member inventory.

What 1.0.24 adds over the previously bound 1.0.12 is confined to Gate 2 audit coverage: a file/symlink check may bind an AppArmor `DENIED` record whose `name` is the check's own declared lexical path only when that path traverses a matrix-declared symlink source and the declared resolution equals the check's exact pinned `audit_path`, and a missing `calibration:child-process_vm_readv` record is lower-assurance audit coverage only when the baseline read a mapped byte and the confined call was denied. Those outcomes stay `LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE` and exit `1` (HOLD); they are never `PASS`, `EVIDENCE-CONSISTENT`, `PASS_RELAXED_AUDIT` or `OWNER_WAIVED_NGINX_AUDIT`. Helper 2.1.12 binds those package bytes exactly; it does not run Gate 2, change the acceptance semantics, or convert lower-assurance coverage into a pass.

The Nginx profile is part of the production security domain and is restricted to the production vhost, production public release tree, production FastCGI socket, and `wpcaregrid.com` TLS material. It denies staging/demo web roots, unrelated TLS domains, generic FPM sockets, and PHP 8.4 sockets.

The gate order is unchanged: install package/system components; bind profiles in enforce mode; run fixture-only, route-closed live peer acceptance before installing the helper that provisions root-private control directories; remove fixtures; install/verify the helper; obtain the Owner's explicit procedural acknowledgment of any profile-qualified UNPROVEN IDs with the exact matrix, boot, phase, profile, and evidence digest; only then place Owner-provided production configuration/secrets; pass separate route-closed DB/application checks; then open the route under a separate Owner GO and verify external HTTPS. The verifier exits HOLD when UNPROVEN IDs lack an exact acknowledgment. Its token binds the evidence for replay resistance; it is not a cryptographic signature. No repository change or CI pass authorizes host execution, secret placement, route opening, or production activation.

## Release review policy V3.1 remains the active installed policy

Helper 2.1.12 loads `scripts/release_review_policy_v3_1.py` unchanged and enforces the V3.1 two-role (`integration_qa`, `appsec`) exact-head review contract. `docs/RELEASE_REVIEW_POLICY.md` remains the normative release-review policy document.

`scripts/release_admission_v3.py` and its `scripts/release_review_policy_v3_2.py` companion are a separately reviewed candidate admission contract. They are **not** adopted, imported, pinned or enabled by helper 2.1.12 or by any installed production policy. Importing V3.2 in a test does not change the helper's policy; V3.2's additional `infrastructure` role and relaxed historical-review semantics are not active for production deployment. Do not treat V3.2 or `release_admission_v3.py` as the installed policy until a separately reviewed, versioned helper binds them and the Owner approves that successor.

Ubuntu 26.04 compatibility is checked in an isolated CI runner with AppArmor parser compilation, systemd unit validation, and acceptance tooling tests. Host-side testing is outside this change. Package 1.0.12/helper 2.1.11, package 1.0.7/helper 2.1.6 and all previously released files remain immutable and must not be edited. Do not use files or host staging copied from earlier PR heads.

Helper 2.1.12 installs only its own targets (`/usr/local/libexec/wpcaregrid-deploy/production/2.1.12/`, `/etc/wpcaregrid-deploy/profiles/production-v2.1.12.json` and the 2.1.12 private inbox). The 2.1.11 and 2.1.4 directories, policies and files are never read as a conflict, touched, repaired or overwritten. The profile stays disabled; enabling it requires a separately approved schema-2 policy whose PHP-FPM confinement binding exactly matches the compiled 1.0.24 pin, plus the separate recovery and Owner gates above.

## Required CI checks

The helper requires the exact six check contexts currently produced by `.github/workflows/ci.yml`:

- `Quality (lint, style, dependencies, build, secrets)`
- `Connector tests in WordPress (PHP 8.4, sqlite)`
- `Connector tests in WordPress (PHP 8.4, mysql)`
- `Connector tests in WordPress (PHP 8.4, mariadb)`
- `Server tests (PHP 8.5, mysql)`
- `Server SQLite regression gate (PHP 8.5)`

The stale `Server tests (PHP 8.4, mysql)` and `Server SQLite regression gate (PHP 8.4)` requirements are removed from 2.1.12; the matrix-expanded set matches `scripts/release_admission_v3.py` and the workflow. Helper 2.1.11 keeps its own immutable, older set.

This document and the 2.1.12 manifest are a source release artifact, not a release-candidate selection. No production release SHA is selected here, and the `5e0e784` release dossier remains **proposed / NO-GO**; it is not promoted, retagged or superseded implicitly by this helper.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_12.py` | `4ccba301dd33f9e6f57c19bf122bc8b27487a1b83182650c42c71d67de91244d` |
| `scripts/deployment_backend_v2_1_12.py` | `1158861fb83d6b5f184fcfa4d7df7ef10a5df6c22b8d9487522a4b230d93e47d` |
| `scripts/deployment_transaction_v2.py` | `ba4c9fd3ea821cb8a1aa5581a74da8c1477b5e30484fc2e09546a26fe60f2d00` |
| `scripts/deployment_environment_contract_2_1_12.py` | `129c5475e35702bfc3d76e29d30f2bb325e2aa93e5c09cff19cbf6c50f62aea8` |
| `scripts/release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `scripts/production_deploy_controller_2_1_12.py` | `7cc5d76b011ed2dccf6cc5030cc365049c1d1e98a3f145dff3b4e48a2d4b99a3` |
| `scripts/install_production_helper_2_1_12.py` | `7ce80af87ba7761ee11641c6d2e07ad23b529d0d6ef9987512ad75f92a69426d` |
| `helper artifact digest` | `6194932d1c5a06dc28e59bf0045ccd76b0d6fb75c3d5466ae06884b0715aa929` |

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

- **This change:** helper 2.1.12 + package 1.0.24 binding, source only. It does not select or approve a release SHA.
- **`5e0e784` dossier:** remains `PROPOSED_NOT_APPROVED` / `NO_GO`. It is not promoted by this change.
- **Still required before any activation:** exact candidate selection and Owner GO; fresh exact-release CI and independent V3.1 reviews bound to that exact PR head; real package staging and Gate 2 evidence for 1.0.24; root-console install verification; separately approved enabled policy; recovery evidence; route-closed DB/application checks; and a separate route-open GO. No host, VPS, SSH, secret, install, reload, database, acceptance or production operation was performed for this change.
