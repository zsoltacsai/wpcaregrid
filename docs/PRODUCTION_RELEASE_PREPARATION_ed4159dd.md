# Production release preparation — operator-designated candidate `ed4159dd`

**Status: PREPARATION ONLY. Production decision `NO_GO`.**

> **Helper 2.1.28 supersession note:** the current source successor is helper
> 2.1.28, which fixes the measured first-install Phase B maintenance/fence
> contradiction, adds the per-release Composer root-namespace bridge, and
> separates the production-socket empty-target observation from the isolated
> restore transport. Its rebound artifact is
> `/home/zsolt/.local/state/wpcaregrid/release-ed4159dd-2128/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar`
> (`8d9fe105…`, 3078 files, 76 migrations, identical `files_sha256`
> `f2c55ec7…` and inventory `a95a3eef…`); only the embedded manifest's helper
> pins changed. See [`PRODUCTION_HELPER_INSTALL_2_1_28.md`](PRODUCTION_HELPER_INSTALL_2_1_28.md).
>
> **Helper 2.1.27 supersession note:** the current source successor is helper
> 2.1.27, which binds the fresh post-upgrade admission 1.0.2 (kernel
> `7.0.0-44-generic`) and keeps every 2.1.26 fix and the V3.2 policy. Its
> rebound artifact is
> `/home/zsolt/.local/state/wpcaregrid/release-ed4159dd-2127/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar`
> (`275d3829…`); the 2.1.26-, 2.1.25- and 2.1.24-pinned archives remain
> retained at their distinct paths. See
> [`PRODUCTION_HELPER_INSTALL_2_1_27.md`](PRODUCTION_HELPER_INSTALL_2_1_27.md).
>
> **Helper 2.1.26 supersession note:** the current source successor is helper
> 2.1.26, which adopts `release_review_policy_v3_2.py` and keeps every 2.1.25
> fix (see [`PRODUCTION_HELPER_INSTALL_2_1_26.md`](PRODUCTION_HELPER_INSTALL_2_1_26.md)).
> Its rebound artifact is
> `/tmp/opencode/wpcg-release-ed4159dd-2126/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar`
> (`b2d7e524…`); the 2.1.25- and 2.1.24-pinned archives remain retained at
> their distinct paths. This historical dossier's 2.1.24 pin table and artifact
> digest are not rewritten.
>
> **Helper 2.1.25 supersession note:** the source successor for the measured
> first-install blockers is helper 2.1.25 (see
> [`PRODUCTION_HELPER_INSTALL_2_1_25.md`](PRODUCTION_HELPER_INSTALL_2_1_25.md)).
> Its rebound artifact is
> `/tmp/opencode/wpcg-release-ed4159dd-2125/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar`
> (`31ce6890…`); the 2.1.24-pinned archive remains retained at its distinct
> path. This historical dossier's 2.1.24 pin table and artifact digest are not
> rewritten.
This dossier is an operator-designated release-preparation candidate prepared under the
user's 2026-12-03 broad launch-authority instruction. It is **not** an Owner exact-SHA
approval, **not** a V3 review PASS, and **not** a deployment authorization. Independent
QA and AppSec review of the exact SHA are still required.

Machine-readable record:
[`PRODUCTION_RELEASE_CANDIDATE_ed4159dd.json`](PRODUCTION_RELEASE_CANDIDATE_ed4159dd.json).

- **Protected primary:** `claude/ecstatic-wozniak-oemyuf`
- **Candidate (merge commit):** `ed4159dde1106ba725d90eb6a4887c77ccbf7a2b`
- **Merge PR:** #501, reviewed head `c650d140017bbd496d77c2901f91a40207f5dbcb`,
  first-parent base `1a2bb355277fe20da4ea72c9765d6373920e35cd`
- **Primary observation:** `git ls-remote origin refs/heads/claude/ecstatic-wozniak-oemyuf`
  returned `ed4159dde110…` at 2026-12-03T10:38Z.
- **Exact-SHA CI:** [run 46738662401](https://github.com/zsoltacsai/wpcaregrid/actions/runs/46738662401),
  `push` on primary, `completed/success`, 38/38 workflow jobs and 39/39 check runs.
  The companion [Marketing browser E2E run 46738662097](https://github.com/zsoltacsai/wpcaregrid/actions/runs/46738662097)
  is also `completed/success`.

The candidate is the current verified protected primary. No concrete source blocker was
found that makes this SHA unsuitable for release preparation.

## Why `5e0e784` was not reused

The only prior documented application dossier is
[`PRODUCTION_RELEASE_PREPARATION_5e0e784.md`](PRODUCTION_RELEASE_PREPARATION_5e0e784.md).
Its production decision was `NO_GO`; Integration QA passed only the source-level route
isolation, and **AppSec was `BLOCKED`**:

> The marketing-only HTTP gate is sound in source, but no fresh exact-release runtime
> evidence proved that production queue workers and the scheduler were persistently
> fenced. The gate does not stop queued or scheduled customer, payment, Connector,
> backup or update work. (`docs/release-evidence/appsec-5e0e784.md`, finding 1.)

That is an operational evidence gate, not a claim that the source is unsafe. The
2026-12-03 host receipt now supplies the missing observation for this host:

- `wpcaregrid-production-scheduler.timer` and `.service` are **masked, inactive, dead**;
- `/var/lib/wpcaregrid-deploy/production/state/workers-disabled` and
  `scheduler-paused` are `root:root 0600`, one link, with the exact schema-1 text
  (SHA-256 `b0eda617…` and `ebc5ecbb…`);
- no `wpcaregrid-production-*` Supervisor program exists;
- the two fence markers and the helper 2.1.23 contract accept that state.

This dossier therefore records the prior blocker, the evidence that now addresses it,
and the remaining independent-review requirement. It does **not** convert the prior
`BLOCKED` verdict into a PASS.

## What changed between `5e0e784` and `ed4159dd`

The security-relevant source diff is small and was inspected directly:

| Path | Change | Assessment |
| --- | --- | --- |
| `app/Http/Middleware/MarketingOnlyReleaseGate.php` | The test-runtime exemption now also requires the source-level `WPCG_TEST_RUNTIME` marker. | Hardening; environment/config alone cannot disable the gate. |
| `config/database.php` | Adds `DB_PHASE2B_TRIGGER_DEFINER`. | New required configuration for the trigger-definer verification migration. |
| `database/migrations/2026_11_15_000001_verify_phase2b_trigger_definers.php` | New read-only verification of all six Phase 2B triggers. | The 76th migration; `5e0e784` had 75. |

`bootstrap/app.php`, `routes/web.php`, `routes/api.php`, `routes/console.php`,
`config/marketing_release.php` and `app/Release/StagingSchedulePolicy.php` are unchanged
between the two candidates.

Candidate source evidence:

- `bootstrap/app.php:37-40` appends `MarketingOnlyReleaseGate` globally after security
  headers, before route dispatch.
- `app/Http/Middleware/MarketingOnlyReleaseGate.php:46-60` defines the narrow public
  allowlist; `:115-123` requires both the source-level test marker and the exact
  testing environment for the only exemption.
- `config/marketing_release.php:3-38` defaults to `marketing_only`; staging profiles are
  admitted only under their exact staging predicates.
- `routes/web.php:55-103` defines checkout, Stripe webhook, authentication and customer
  routes downstream of the global gate.
- `routes/console.php:20-78` schedules the full production workload and attaches
  `StagingSchedulePolicy` to every event.
- `app/Release/StagingSchedulePolicy.php:9-16,103-107` deliberately leaves the
  production schedule unchanged; the production fence is the systemd/Supervisor
  boundary, which is exactly what the host receipt above observes.

## Bootstrap archive — exact bytes and reproducibility

The archive was built offline from the exact commit with `git archive` (no checkout, no
worktree, no ref mutation) and a disposable Node build tree. It reproduces
`production_deploy_controller_2_1_24.py bootstrap-package`.

| Item | Value |
| --- | --- |
| Archive | `/tmp/opencode/wpcg-release-ed4159dd/ed4159dde1106ba725d90eb6a4887c77ccbf7a2b.tar` |
| Artifact SHA-256 | `ea40de0429ad5af50b5ef22b03ded6a12fc447507dc9612fa28164608184bd91` |
| Size | 48,578,560 bytes |
| Source archive SHA-256 | `f29ddea6cac42e58f943e159a9e316fa522c79dce65a6793a3f7259552bbba03` |
| `release-manifest.json` (embedded) SHA-256 | `8d5862ebfa097b53272ba4a117a93bd70143b74491fe6c2675d8414cb1e5d65a` |
| `release-manifest.json` (pretty review copy) SHA-256 | `b863ebfe79185be5946fa3ac8db599c52e8f71a273285e9c76a9d8fed3bede39` |
| `files_sha256` | `f2c55ec7753a501c5f38e1628fc37476254d9890bbacf87a9acb49fbb10ff6f3` |
| Files | 3,078 |
| Migration inventory SHA-256 | `a95a3eeff687cd7168810027f2456c3e6a245fdaeb5b50c8e7ba8062dc78d762` |
| Migrations | 76 |
| Helper version | `2.1.24` |
| Helper artifact SHA-256 | `3f610b1dbce8da07f7b5f90402a199051f74e671d2ebbfec4caff146a8f0f5cf` |
| Installation mode | `BOOTSTRAP_EMPTY_V1` |
| Base application SHA | `ed4159dde1106ba725d90eb6a4887c77ccbf7a2b` (bootstrap pins base == application) |
| PHP minimum | 8.4 (target runtime is 8.5) |

Earlier build, superseded: artifact
`e00251c4f495a196e2f202fb28277d0d81ad8eef157bf1e6153362202e12f349` (embedded manifest
`19b056bc…`, pretty manifest `57f156d7…`) carried the helper 2.1.23 pins. The rebuild
changes only the two manifest fields `helper_version` and `helper_sha256`; the
`files.sha256` sidecar and the sorted 76-migration inventory are byte-identical, so
every application file and migration blob is unchanged. The archive remains a local
staging artifact, not an Owner-approved exact-SHA envelope.

Frontend build:

- Node `v22.23.5`, npm `10.9.9`.
- `npm ci --no-audit --no-fund` installed 103 packages.
- `npm run build` produced 25 files under `public/build/`, byte-identical to the
  committed `public/build` tree (verified file-by-file).
- `package-lock.json` SHA-256 `292850729b2c597f27f3002b1b35c353e72ced63470799a4b8b93d26d5ad3806`;
  the bytes are identical to the exact commit.
- Frontend `files_sha256` `e626d4f2c288ffe3f5a9eb87351e3facd717896dc1fa22bbb91f572b8f2c70b5`.

Contract verification: the archive was re-read through
`scripts/deployment_backend_v2_1_24._extract_archive` with `PROFILE=production`. The
manifest schema/identity, helper `2.1.24` pins, all 76 migration blobs, the file manifest,
the frontend manifest and the Vite asset references all passed. Re-running the packaging
twice produced the same artifact SHA-256. Every archive member is
`uid=0 gid=0 mode=0644 mtime=0`. No `.env`, `vendor/`, `storage/`, `.git` or
`node_modules` member is present.

Reproduction outline (review host, no production write):

```sh
git -C <repo> archive --format=tar ed4159dde1106ba725d90eb6a4887c77ccbf7a2b > source.tar
# extract into a disposable tree; run npm ci and npm run build with Node v22/npm 10;
# then apply the controller 2.1.23 BOOTSTRAP_EMPTY_V1 packaging and manifest rules.
```

The packaging helper used for this dossier is staged at
`/tmp/opencode/wpcg-release-ed4159dd/package.py`; the result record is
`/tmp/opencode/wpcg-release-ed4159dd/package-result.json`.

## Composer / vendor supply chain

`shared/vendor` is deliberately excluded from the release archive. It must be
provisioned root-owned on the host from the exact lock file; `composer install` must not
run from the deploy-owned checkout during bootstrap.

| Item | Value |
| --- | --- |
| `composer.lock` SHA-256 | `236d939ec1eca3a9db43c3cded8ab0775106bf50de99a5b3936f7c38e7e72678` |
| Content hash | `13e73a69e6a94fc89d0b1b87d429bf66` |
| Runtime packages | 87 |
| Dev packages | 34 |
| Platform | PHP `^8.4.1`, `ext-curl: *` |
| Repositories | none declared; all `dist`/`source` URLs are HTTPS |
| Stability | `stable` with `prefer-stable: true` |

Full package/version/reference inventory:
`/tmp/opencode/wpcg-release-ed4159dd/composer-inventory.json`
(SHA-256 `3af589298651c2e41d00ef847888923448adb77ee5bdcea0fe7e92b9311d9543`).

No secret value is present in the archive. The only secret-shaped test fixtures are
synthetic: a deliberately non-secret webhook value in
`tests/Feature/Owner/StripeCatalogueTest.php` and a synthetic `APP_KEY` in
`scripts/tests/staging-next-laravel-deploy-e2e-test.py`.

## Migration inventory and destructive impact

The full sorted inventory (name, path, Git blob SHA, content SHA-256) is committed at
[`PRODUCTION_RELEASE_MIGRATIONS_ed4159dd.json`](PRODUCTION_RELEASE_MIGRATIONS_ed4159dd.json)
(SHA-256 `4daca567c3ea60f4d99f3aa735eca7b251c4b86425d9e90b4843522f4efd96c8`) and staged
at `/tmp/opencode/wpcg-release-ed4159dd/migration-inventory.json`.

- **76 migrations**, sorted. The only new migration since `5e0e784` is
  `2026_11_15_000001_verify_phase2b_trigger_definers`.
- **No destructive `up()` operation** was found: no `DROP TABLE`, `TRUNCATE`, `DELETE`
  or column drop executes during `migrate`. Destructive calls exist only in `down()`,
  which is not the rollback plan.
- The target `wpcg_prod_main` has **0 InnoDB tables**. Bootstrapping creates schema
  objects only; there is no existing customer data to delete or truncate.
- This dossier is valid only for `BOOTSTRAP_EMPTY_V1`. Running these migrations against
  any non-empty database requires a fresh verified backup, isolated restore and full
  rehearsal first.

Trigger impact:

- `2026_11_02_000002_create_transition_v2_requests_table` creates the append-only
  request table and **three immutable INSERT/UPDATE/DELETE triggers**.
- `2026_11_02_000003_create_transition_history_events_table` creates the append-only
  history table and **three more immutable triggers**.
- `down()` refuses to remove these tables when rows exist; it is not a rollback path.
- `2026_11_15_000001_verify_phase2b_trigger_definers` then fails unless
  `DB_PHASE2B_TRIGGER_DEFINER` exactly equals the DEFINER of all six triggers. A blank
  value fails closed before any row check.
- The prior synthetic MySQL 8.4.11 qualification reported
  `least_privilege_path=UNRESOLVED_SUPER_ONLY`: with binary logging ON and
  `log_bin_trust_function_creators=OFF`, the application account without `SUPER` could
  not install the triggers. The exact production privilege/DEFINER route remains
  **UNKNOWN** and must be reviewed before migration execution. Do not grant global
  `SUPER` or enable `log_bin_trust_function_creators` as a workaround.

## Environment prerequisites

The root-owned `shared/.env` (`0640`) must be provisioned before the bootstrap policy
can pin `shared_env_sha256`. Required values include:

- Application: `APP_ENV=production`, `APP_DEBUG=false`,
  `APP_URL=https://wpcaregrid.com`, a generated `APP_KEY`,
  `MARKETING_RELEASE_PROFILE=marketing_only`,
  `MARKETING_RELEASE_ENFORCEMENT_MODE=enforced`,
  `CAREGRID_DEPLOYMENT_ENV=production`.
- Database: `DB_CONNECTION=mysql`, `DB_HOST=127.0.0.1`, `DB_PORT=3308`,
  `DB_DATABASE=wpcg_prod_main`, root-only `DB_USERNAME`/`DB_PASSWORD`, and an exact
  `DB_PHASE2B_TRIGGER_DEFINER` (`user@host`) matching the reviewed DBA path.
- Safety defaults: `STRIPE_ALLOW_LIVE_MODE=false`,
  `SECURITY_REMEDIATION_ENABLED=false`, `ADMIN_ACCESS_OPERATOR_FULL_ADMIN=false`,
  `BACKUP_RESTORE_ENABLED=false` until separately approved, and
  `PLATFORM_UPDATES_ENABLED=false` for the marketing-only phase.
- Session/queue/cache settings appropriate for HTTPS production, with workers and the
  scheduler still fenced at the systemd/Supervisor boundary.
- No live Stripe key, webhook secret, AWS/SFTP credential, mail credential or invoice
  provider credential in source, logs or evidence.

## Bootstrap policy prerequisites

The bootstrap policy must be root-owned and enabled, with exactly:

```text
schema, enabled, mode, application_sha, artifact_sha256,
migration_inventory_sha256, shared_env_sha256, shared_vendor_sha256,
nginx_dump_sha256, local_port
```

Available now:

| Field | Value |
| --- | --- |
| `mode` | `BOOTSTRAP_EMPTY_V1` |
| `application_sha` | `ed4159dde1106ba725d90eb6a4887c77ccbf7a2b` |
| `artifact_sha256` | `ea40de0429ad5af50b5ef22b03ded6a12fc447507dc9612fa28164608184bd91` |
| `migration_inventory_sha256` | `a95a3eeff687cd7168810027f2456c3e6a245fdaeb5b50c8e7ba8062dc78d762` |
| `local_port` | `8443` |

Still required before the policy write:

- `shared_env_sha256` — root-owned `shared/.env` not yet provisioned;
- `shared_vendor_sha256` — root-owned `shared/vendor` not yet provisioned;
- `nginx_dump_sha256` — candidate nginx dump not yet captured and approved;
- `enabled=true` and the separate Owner bootstrap approval.

The helper 2.1.24 pins are already exact: helper artifact
`3f610b1dbce8da07f7b5f90402a199051f74e671d2ebbfec4caff146a8f0f5cf`, admission 1.0.1
record `8ce3ba47…` / digest `3f56eede…`, confinement binding `a56c38bb…`, seccomp filter
`226723913d4478b42e35c55f7928517eceb8f02cbcdd248e5c4ff03f63d7c78d`. The 2.1.23
predecessor remains installed alongside and is not re-used for this candidate.

## Fixture removal and first install plan (not executed)

Current state from the host receipt: `current -> releases/wpcg-fixture`,
`wpcg_prod_main` has 0 InnoDB tables, restore DB absent, public/loopback/origin 404.

1. Re-observe `current`, `releases/wpcg-fixture`, the target table count and both fence
   markers; stop on any drift.
2. Remove the `current` symlink without touching its target.
3. Remove `releases/wpcg-fixture` after proving it is the recorded fixture directory and
   not a real release; preserve a sanitized inventory/hash record.
4. Verify `current` and `releases/wpcg-fixture` are both absent. The bootstrap gate must
   refuse a dangling link or a manufactured fixture.
5. Run `bootstrap-plan`, then `bootstrap-package`, then `bootstrap-release` under the
   deployment lock. Any `HOLD` is a stop, not a retry with a weaker policy.

No fixture, host, database, route, worker, scheduler or service mutation was performed
by this preparation.

## Release gates

| Gate | State |
| --- | --- |
| Candidate identity and ancestry | **PASS** — exact protected-primary merge |
| Exact-SHA CI | **PASS** — 38/38 jobs, 39/39 check runs |
| Bootstrap artifact build and contract verification | **PASS** — `BOOTSTRAP_EMPTY_V1` verified with the 2.1.24 backend; deterministic artifact `ea40de04…` |
| Independent V3 QA/AppSec review | **HOLD** — no ledger record; reviewers must inspect this exact SHA |
| AppSec runtime acceptance | **HOLD** — prior blocker evidence recovered, but exact-release runtime review is still required |
| Bootstrap policy | **HOLD** — shared env/vendor/nginx digests and Owner approval missing |
| Fixture removal | **HOLD** — not executed |
| Phase B credentials | **HOLD** — credentials file absent |
| Migration rehearsal (trigger/DEFINER) | **HOLD** — privilege route unresolved |
| Isolated restore rehearsal | **HOLD** — restore DB absent |
| Enabled schema-2 policy | **HOLD** — candidate not installed |
| Route open | **HOLD** — separate Owner decision |
| Functional checks | **HOLD** — requires deployed exact SHA and route open |
| Owner exact-SHA GO | **REQUIRED** |

## Remaining requirements before any production activation

1. Independent QA and AppSec review of `ed4159dde110…`, published in the V3 record and
   Owner artifact-envelope form. Do not reuse the `5e0e784` reports.
2. Owner exact-SHA GO naming this candidate, the host, the window, the migration/DEFINER
   procedure, the bootstrap waiver scope and the rollback/stop conditions.
3. Provision root-owned `shared/.env`, `shared/vendor` from the pinned `composer.lock`,
   and `shared/storage`; compute their exact SHA-256 values.
4. Capture and approve the candidate nginx dump; write and approve the enabled bootstrap
   policy with all exact digests.
5. Remove the fixture under the approved bootstrap path, then run the first install and
   verify the loopback `/up` acceptance while the public origin still returns 404.
6. Provision Phase B credentials, DB users and the isolated restore DB; rehearse the
   exact 76-migration sequence including the six triggers and the DEFINER verification.
7. Complete the isolated restore rehearsal; only a verified restore permits the next
   step.
8. Write and verify the enabled schema-2 2.1.24 policy.
9. Obtain the separate Owner route-open approval and run the functional checks.

No migration, host write, route open, worker start, scheduler change or enabled-policy
install was performed by this task.

## Staged review artifacts

All under `/tmp/opencode/wpcg-release-ed4159dd/`:

| File | Purpose | SHA-256 |
| --- | --- | --- |
| `ed4159dde110….tar` | Bootstrap release archive | `ea40de0429ad5af50b5ef22b03ded6a12fc447507dc9612fa28164608184bd91` |
| `release-manifest.json` | Pretty copy of the embedded manifest | `b863ebfe79185be5946fa3ac8db599c52e8f71a273285e9c76a9d8fed3bede39` |
| `migration-inventory.json` | Sorted 76-migration inventory | `4daca567c3ea60f4d99f3aa735eca7b251c4b86425d9e90b4843522f4efd96c8` |
| `files.sha256` | Per-file manifest for the archive | `c95a71d761d770571363ef1f8ada01cbd67d5a1ef72cbe3e301821d71aaac72c` |
| `composer-inventory.json` | Composer lock supply-chain inventory | `3af589298651c2e41d00ef847888923448adb77ee5bdcea0fe7e92b9311d9543` |
| `package-result.json` | Build result record | `f1124e33ec810f494fd72b39c0ddfec0416444fd2975e3d5de048db39bdf1d63` |
| `package.py` | Offline packaging reproduction | — |
| `source.tar` | `git archive` input | `f29ddea6cac42e58f943e159a9e316fa522c79dce65a6793a3f7259552bbba03` |

These are local staging paths, not a durable artifact store. The SHA-256 values above
are the durable identity; copy the archive to the approved private transfer location
before the bootstrap step.
