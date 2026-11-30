# Production helper 2.1.12 and confinement package 1.0.24

Helper 2.1.12 is a side-by-side, immutable successor of production helper 2.1.11. It is bound to the merged production-only confinement package 1.0.24 and changes only the version identity and the confinement package binding; the privileged model is unchanged. It recognizes only production FPM and Nginx as required service roles; production build/deploy CLI processes remain short-lived transient classes. It does not require staging-next FPM, staging schedulers, supervisor, staging jobs, or demo vhosts. The generic `php8.5-fpm.service` is inventoried as a forbidden sentinel and any process there fails acceptance.

Package 1.0.24 keeps the shared `www-data` UID/GID 33 model and Invariant I. No production group-readable secret or route may exist before every actual UID/GID/supplementary-GID 33 peer has passed enforce-profile binding and live acceptance. Unknown, unconfined, missing, unreadable, or unstable peers fail closed. Before acceptance, the stock `php8.5-fpm.service` must be absent or stopped/masked, and there must be no unknown process with UID/GID/supplementary-GID 33. Production jobs stay fenced. PHP 8.4 denials remain defense in depth; this repository change does not install, stop, or alter PHP 8.4 or other host services.

What 1.0.24 adds over the previously bound 1.0.12 is confined to Gate 2 audit coverage: a file/symlink check may bind an AppArmor `DENIED` record whose `name` is the check's own declared lexical path only when that path traverses a matrix-declared symlink source and the declared resolution equals the check's exact pinned `audit_path`, and a missing `calibration:child-process_vm_readv` record is lower-assurance audit coverage only when the baseline read a mapped byte and the confined call was denied. Those outcomes stay `LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE` and exit `1` (HOLD); they are never `PASS`, `EVIDENCE-CONSISTENT`, `PASS_RELAXED_AUDIT` or `OWNER_WAIVED_NGINX_AUDIT`. Helper 2.1.12 binds those package bytes exactly; it does not run Gate 2, change the acceptance semantics, or convert lower-assurance coverage into a pass.

The Nginx profile is part of the production security domain and is restricted to the production vhost, production public release tree, production FastCGI socket, and `wpcaregrid.com` TLS material. It denies staging/demo web roots, unrelated TLS domains, generic FPM sockets, and PHP 8.4 sockets.

The gate order is unchanged: install package/system components; bind profiles in enforce mode; run fixture-only, route-closed live peer acceptance before installing the helper that provisions root-private control directories; remove fixtures; install/verify the helper; obtain the Owner's explicit procedural acknowledgment of any profile-qualified UNPROVEN IDs with the exact matrix, boot, phase, profile, and evidence digest; only then place Owner-provided production configuration/secrets; pass separate route-closed DB/application checks; then open the route under a separate Owner GO and verify external HTTPS. The verifier exits HOLD when UNPROVEN IDs lack an exact acknowledgment. Its token binds the evidence for replay resistance; it is not a cryptographic signature. No repository change or CI pass authorizes host execution, secret placement, route opening, or production activation.

Ubuntu 26.04 compatibility is checked in an isolated CI runner with AppArmor parser compilation, systemd unit validation, and acceptance tooling tests. Host-side testing is outside this change. Package 1.0.12/helper 2.1.11, package 1.0.7/helper 2.1.6 and all previously released files remain immutable and must not be edited. Do not use files or host staging copied from earlier PR heads.

Helper 2.1.12 installs only its own targets (`/usr/local/libexec/wpcaregrid-deploy/production/2.1.12/`, `/etc/wpcaregrid-deploy/profiles/production-v2.1.12.json` and the 2.1.12 private inbox). The 2.1.11 and 2.1.4 directories, policies and files are never read as a conflict, touched, repaired or overwritten. The profile stays disabled; enabling it requires a separately approved schema-2 policy whose PHP-FPM confinement binding exactly matches the compiled 1.0.24 pin, plus the separate recovery and Owner gates above.

This document and the 2.1.12 manifest are a source release artifact, not a release-candidate selection. No production release SHA is selected here, and the `5e0e784` release dossier remains **proposed / NO-GO**; it is not promoted, retagged or superseded implicitly by this helper.

## Pinned artifacts

| Artifact | SHA-256 |
| --- | --- |
| `scripts/wpcaregrid-deploy-production-priv-2_1_12.py` | `4ccba301dd33f9e6f57c19bf122bc8b27487a1b83182650c42c71d67de91244d` |
| `scripts/deployment_backend_v2_1_12.py` | `3e0c639b2e8cc1be87e94946eae5ff7c09ae9f20e5ff9062361859700d1d9573` |
| `scripts/deployment_transaction_v2.py` | `ba4c9fd3ea821cb8a1aa5581a74da8c1477b5e30484fc2e09546a26fe60f2d00` |
| `scripts/deployment_environment_contract_2_1_12.py` | `cfcb7252fc72e83ed02da7e6a8022cd2864efeda2214cf9ac57af53756fee4d4` |
| `scripts/release_review_policy_v3_1.py` | `5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f` |
| `scripts/production_deploy_controller_2_1_12.py` | `8008d3a3511e5a8f1934ebc7a5fe7717a2171479c137e57e750c5280e9556f1c` |
| `scripts/install_production_helper_2_1_12.py` | `8d9607b853fafa04cef45d6569fc95591bb16c8ac449c6389a0ace2ce692dfea` |
| `helper artifact digest` | `1cb0ea705df873f61efdb76fbdd305ba1b199abba54d5cf215cb16e6f5ab7990` |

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
