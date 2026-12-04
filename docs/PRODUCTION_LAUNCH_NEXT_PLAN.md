# Production launch — remaining app/bootstrap/Phase B/jobs source plan

Status: **source inspection only. No host mutation, no route open, no release,
no database, no service start.** Owner approval is still required for each
privileged step.

> **2026-12-03 helper 2.1.28 note:** helper 2.1.28 is the current source
> successor for the measured first-install contract blockers: the Phase B
> `maintenance_file` must be `shared/storage/framework/down` while the bootstrap
> sentinel is the separate `state/maintenance`; each release needs the
> per-release Composer root-namespace bridge; and the empty-target observation
> uses its own production-socket transport. See
> [`PRODUCTION_HELPER_INSTALL_2_1_28.md`](PRODUCTION_HELPER_INSTALL_2_1_28.md)
> and [`PRODUCTION_RELEASE_ARTIFACT_ed4159dd_2128.json`](PRODUCTION_RELEASE_ARTIFACT_ed4159dd_2128.json).
>
> **2026-12-03 helper 2.1.25 note:** helper 2.1.25 is the current source
> successor for the measured first-install blockers (empty GitHub
> `pull_requests[]` evidence and the three existing bootstrap fence markers).
> It still requires the missing V3 QA/AppSec ledger records for PR #501; it does
> not fabricate or bypass them. The rebound `ed4159dd` archive with 2.1.25 pins is
> recorded in [`PRODUCTION_HELPER_INSTALL_2_1_25.md`](PRODUCTION_HELPER_INSTALL_2_1_25.md)
> and [`PRODUCTION_RELEASE_ARTIFACT_ed4159dd_2125.json`](PRODUCTION_RELEASE_ARTIFACT_ed4159dd_2125.json).
>
> **2026-12-03 candidate note:** the operator-designated preparation candidate is
> `ed4159dde1106ba725d90eb6a4887c77ccbf7a2b` (current protected primary, PR #501).
> Its reproducible `BOOTSTRAP_EMPTY_V1` archive, exact migration inventory,
> environment prerequisites and remaining gates are in
> [`PRODUCTION_RELEASE_PREPARATION_ed4159dd.md`](PRODUCTION_RELEASE_PREPARATION_ed4159dd.md)
> and [`PRODUCTION_RELEASE_CANDIDATE_ed4159dd.json`](PRODUCTION_RELEASE_CANDIDATE_ed4159dd.json).
> The archive was re-packaged with the exact helper **2.1.24** pins
> (`ea40de0429ad5af50b5ef22b03ded6a12fc447507dc9612fa28164608184bd91`); only the
> embedded manifest `helper_version`/`helper_sha256` changed, so the application
> files and 76-migration inventory are byte-identical to the 2.1.23-pinned build.
> This does not constitute Owner exact-SHA approval or a V3 review PASS.

The 2026-12-03 host measurements in this repository's receipt are the input:
the app is still `releases/wpcg-fixture`, `wpcg_prod_main` has **0 tables**,
the restore DB is absent, public and loopback both return **404**, only the
`maintenance` marker exists, and helpers 2.1.22 is installed disabled.

## What the source already enforces

### Bootstrap (`deployment_backend_v2_1_23.py`)

- `bootstrap-plan <sha>` is read-only. It returns `HOLD` with
  `mutation_authorized: false`; a planning receipt never authorizes execution.
- `bootstrap-package <sha>` builds the exact protected-primary tree as
  `BOOTSTRAP_EMPTY_V1`, inventories every migration (`1..512`), and pins
  `base_application_sha == application_sha`.
- `bootstrap-release <sha> <artifact-sha256>` stages the archive and invokes
  `bootstrap-deploy` under the deployment lock.
- `_bootstrap_load_policy()` requires an enabled, byte-pinned
  `/etc/wpcaregrid-deploy/profiles/bootstrap-policy.json`, root-owned,
  single-link, mode **`0600`**, with exactly:
  `schema, enabled, mode, application_sha, artifact_sha256,
  migration_inventory_sha256, shared_env_sha256, shared_vendor_sha256,
  nginx_dump_sha256, local_port`. `local_port` must be `8443`.
- The target must be empty, `current` absent and `releases/wpcg-fixture`
  absent. A dangling link or manufactured fixture is refused.
- The local acceptance requires the canonical host/SNI to the loopback
  candidate and `https://<host>/up`; the public origin must still return 404.

### Phase B (`deployment_transaction_v2_1_23.py`)

The production policy path is
`/etc/wpcaregrid-deploy/profiles/production-phase-b-2.0.0.json`; credentials are
`/etc/wpcaregrid-deploy/credentials/production-database-2.0.0.json`. Both are
root-owned (`0644` Phase B policy, `0600` credentials). The separate
bootstrap policy is `0600`. The Phase B policy must be enabled,
schema 1, `profile=production`, and bind:

```text
target_database          wpcg_prod_main
target_uuid_sha256       measured production instance UUID SHA-256
isolated_uuid_sha256     measured restore instance UUID SHA-256 (different)
backup_directory         /var/lib/wpcaregrid-deploy/production/database-backups (root:root 0700)
credentials_file         /etc/wpcaregrid-deploy/credentials/production-database-2.0.0.json
credentials_sha256       SHA-256 of the credentials file
target_host/port         127.0.0.1:3308
restore_host/port        127.0.0.1:3309
maintenance_file         /var/lib/wpcaregrid-deploy/production/shared/storage/framework/down
worker_programs          ["wpcaregrid-production-default", "wpcaregrid-production-backups"]
scheduler_unit           wpcaregrid-production-scheduler.timer
worker_disabled_marker   /var/lib/wpcaregrid-deploy/production/state/workers-disabled
scheduler_paused_marker  /var/lib/wpcaregrid-deploy/production/state/scheduler-paused
restore_socket           /run/mysqld/wpcaregrid-production-restore.sock
```

The credentials file is schema 1 with `target`, `isolated` and (for the
rehearsal) `rehearsal_admin` entries of exactly `{username, password}`. Its
SHA-256 is recorded in the policy. The first-install observation additionally
requires the separate `bootstrap_verifier` entry (global `SELECT`,
`SHOW_ROUTINE`, `TRIGGER`, `EVENT`; never `SUPER` or `GRANT OPTION`).
Secrets never enter source or logs.

`maintenance_file` is Laravel's shared-storage gate. The bootstrap sentinel is
a distinct pre-existing `state/maintenance` entry (root:`www-data` `0640`,
one link, reviewed closed-maintenance payload or the measured canary); helper
2.1.28 verifies it separately and never derives it from the Phase B policy.

### Jobs fences (`deployment_environment_contract_2_1_23.py`)

The enabled production policy accepts exactly two distinct
`wpcaregrid-production-*` worker names and one
`wpcaregrid-production-*.timer`. Before any enabled policy is accepted, a
root-collected observation must prove:

- the scheduler `.timer` **and** its twin `.service` are `masked`, inactive;
- every production-scoped Supervisor program is `STOPPED` with
  `autostart=false`, or absent;
- both markers are root:root `0600`, one regular link, with exactly:
  ```text
  schema=1;profile=production;workers=disabled\n
  schema=1;profile=production;scheduler=paused\n
  ```

`routes/console.php` keeps every scheduled task behind
`StagingSchedulePolicy`; production keeps its existing schedule and the fence
is the systemd/Supervisor boundary, not a hidden app flag.

## Concrete next order

1. **Source first (no host mutation).** Merge a reviewed head that contains
   admission 1.0.1, helper **2.1.25** (the measured CI-evidence and
   bootstrap-fence successor of 2.1.24, see
   `docs/PRODUCTION_HELPER_INSTALL_2_1_25.md`) and cutover 1.0.32. The
   ed4159dd dossier still names the older helper pins and must be
   re-designated by the Owner for the exact 2.1.25 artifact before use. The V3
   QA/AppSec ledger records for PR #501 are still missing and must exist before
   any authorization. Build the release from that exact protected primary SHA;
   no local uncommitted tree.
2. **Install the 1.0.1 record and helper 2.1.25 disabled.** Follow
   `docs/PRODUCTION_CONFINEMENT_ACTIVATION_1_0_1.md`. Expected
   `ADMISSION_CHECK=PASS host_checked=True`, then `INSTALL=PASS`,
   `ADMISSION_RECORD=EXACT`, `PRODUCTION_PROFILE=DISABLED`. The shared BPF must
   stay at the same inode/hash. 2.1.23/2.1.24 stay installed, disabled and
   untouched.
3. **Cutover reconcile.** With cutover 1.0.32, `verify` must pass using either
   the reviewed 2.1.21 identity or the exact installed compatible identity.
   Keep the 1.0.31 bundle and its receipt untouched.
4. **Jobs fence.** Create exactly two Supervisor programs
   `wpcaregrid-production-default` and `wpcaregrid-production-backups` with
   `autostart=false`, keep them stopped, mask
   `wpcaregrid-production-scheduler.timer` and
   `wpcaregrid-production-scheduler.service`, and write the two exact markers
   above. Record `systemctl show` and `supervisorctl status` output in the
   observation. No production worker may be started in this step.
5. **Phase B policy and credentials.** Generate the credentials file root-only
   from the measured production/restore endpoints, compute its SHA-256, write
   the policy from the measured UUIDs and the exact worker/scheduler/marker
   values, then pin the policy SHA-256 in the enabled schema-2 helper policy.
   The installer itself still refuses to write either file.
6. **Bootstrap policy.** Provision the real application archive from the exact
   protected-primary SHA, compute its artifact SHA-256 and the canonical
   migration inventory digest, and write the separate root-only
   `bootstrap-policy.json` (`0600`) with `enabled=true`, the exact SHA values,
   provisioned `shared_env_sha256`, `shared_vendor_sha256`,
   `nginx_dump_sha256`, and `local_port=8443`. A placeholder or disabled policy
   cannot execute.
7. **Real shared inputs.** Populate root-owned `shared/.env` (`0640`) and
   `shared/vendor` (root:root, files `0644`, directories `0755`) and the
   PHP-owned `shared/storage` tree (`2770`). Run migrations only through the
   confined deploy/Phase B path; `wpcg_prod_main` is currently empty.
8. **First install.** Run `bootstrap-plan`, then `bootstrap-package`, then
   `bootstrap-release`. Any `HOLD` is a stop, not a retry with a weaker policy.
   The helper creates the recovery backup/restore evidence before publication
   and keeps the public route closed.
9. **Isolated restore rehearsal.** Create `wpcg_prod_restore_main` and rehearse
   restore from the actual post-mutation backup into it. Only a verified restore
   permits the next step.
10. **Enabled schema-2 policy.** Write the measured policy with the exact
    `php_fpm_confinement` object from the installed contract, the Phase B policy
    SHA-256 and the bootstrap policy SHA-256. `verify-install` must `PASS`.
11. **Functional checks.** Loopback `/up`, origin 404, login, a read-only
    dashboard path, and the absence of production job processes. Then and only
    then request the separate Owner route-open approval. Opening the vhost is a
    distinct change with its own receipt and rollback.

## Explicit non-goals for this change

- No host install, no service reload, no database creation or migration.
- No route-open, worker start, scheduler unmask or fence-marker write.
- No secret value, credential, token or customer domain in source.
- No weakened admission (no stripped machine-id alternate) and no deleted
  verifier check for the 2.1.21 predecessor.
