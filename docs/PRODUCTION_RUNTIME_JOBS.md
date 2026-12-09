# Production scheduler, queue workers and platform database backup

Status: live on the production VPS since 2026-12-05 (CET night of 2026-12-04). Source of truth for the installed
files: `deploy/production-runtime/`. This is not part of the pinned confinement package (1.0.31/1.0.30) and not
part of a helper release: it is installed by root and observed by the helper only through the existing
`production_jobs_fence`.

## What runs

| Part | Where | Notes |
|---|---|---|
| Scheduler | `wpcaregrid-production-scheduler.timer` / `.service` (`/usr/lib/systemd/system`) | one `schedule:run` per minute as `www-data`, `AppArmorProfile=wpcaregrid-php-cli-production-runtime`, honours the `scheduler-paused` marker |
| Workers | Supervisor `wpcaregrid-production-default`, `wpcaregrid-production-backups` | `autostart=false`; started by `wpcaregrid-production-jobs open`, and by `wpcaregrid-production-workers.service` at boot **and after every `supervisor.service` start/restart**, unless `workers-disabled` exists (see [Workers](#workers)) |
| Profile | `/etc/apparmor.d/wpcaregrid-php-cli-production-runtime` | enforce. php8.5, mysqldump, mysql, sh/dash and setfacl (children inherit the profile), TCP/HTTPS, write only to `shared/storage` and `/tmp`; no bash, python, curl, other environments, deploy state or credentials |
| Fence tool | `/usr/local/sbin/wpcaregrid-production-jobs close\|open\|boot\|status` | root only; `boot` is for the workers unit |

The deploy, build and phase2b CLI profiles are unchanged: the deploy profile still has no TCP and no `mysqldump`.
The runtime profile has the same trust position as the production FPM profile (both read `.env` and have inet);
AppArmor cannot restrict a TCP destination, so it bounds the filesystem and the executables.

## Scheduler shell and Wordfence ACL execution

Laravel dispatches every `Schedule::command` through Symfony's `/bin/sh -c`, including the PHP command
and output redirection to `/dev/null`. The runtime profile therefore permits exactly `/bin/sh`, `/usr/bin/sh`,
`/bin/dash` and `/usr/bin/dash` with `rix` (read and inherit execution). On Debian/Ubuntu, `readlink -f /bin/sh`
must resolve to dash, normally `/usr/bin/dash` on usrmerged hosts. This development Arch host resolves it to
bash; bash remains explicitly denied, so it is not a substitute target for this check.

`WordfenceIndexAccess` uses a fixed Symfony Process argument array with `/usr/bin/setfacl` (also `rix`):
`-b -- <file>` then `-m u:www-data:r--,g::---,m::r--,o::--- -- <file>` for the staged manifest and
`<index-path>.http.json` sidecar; `-Rb -- <tree>`, `-Rk -- <tree>`, then
`-RP -m u:www-data:r-X,g::---,m::r-X,o::--- -- <tree>` for a staged generation. Ownership/type checks
reject unsafe entries. These paths live alongside the configured index, by default under
`storage/app/private/security/`. Existing storage writes, shared-library reads (including libacl), and the
nameservice abstraction for resolving `www-data` cover these operations; no extra write paths or capabilities
are granted.

All children retain the same profile: sh/dash and setfacl gain no additional network, file-write or executable
permissions. Bash, Perl, Python, curl, wget, nc/ncat/socat, env, id and other PHP binaries remain denied.
Residual risk: a permitted shell can compose the already permitted operations and use builtins; scheduled
command strings are fixed application code and must never contain untrusted command fragments. This is
not an argument allowlist enforced by AppArmor. The deploy CLI and pinned confinement package stay unchanged.

Operator acceptance after installing the revised standalone profile (with job fences controlled as above):

1. Check `readlink -f /bin/sh` resolves to dash; syntax-check with `apparmor_parser -Q -K` before the normal
   operator-managed profile reload. Restart workers so every child uses the revised profile.
2. Run an isolated, harmless **due scheduled command** under the runtime profile, as `www-data` in the current
   release, with the scheduler service's systemd restrictions. In a process-local Laravel test harness, replace
   the event list with only `Schedule::command('inspire')->everyMinute()->appendOutputTo(<unique storage file>)`
   and invoke `schedule:run`. Do not edit deployed routes or run the real job list for this probe. Confirm the
   unique output file contains the quote from that child command, then remove it. Direct `artisan inspire`,
   the in-process scheduler heartbeat, and a journal `DONE` line do not prove shell-based dispatch executed.
3. Under the same boundary, verify a controlled Wordfence 200 publication and subsequent conditional 304
   sidecar update, inspect the resulting read ACLs and freshness, and check for AppArmor denials. Respect the
   provider cooldown and normal sync guards; do not force repeated upstream requests. Record actual child
   execution/publication evidence before declaring runtime acceptance.

## Releases: close the fences first

The helper (2.1.38) requires `production_jobs_fence` closed for `preflight` and `release`: scheduler timer and service
**masked** and inactive, both production workers `STOPPED` and not autostarting, both markers present with their exact bytes.

```
wpcaregrid-production-jobs close      # waits for the running job, verifies, exits 4 if the fence is not closed
... helper preflight / release ...
wpcaregrid-production-jobs open       # refuses (exit 3) while deploy.lock is held or a Phase B maintenance marker exists;
                                      # on any failure it closes the fence again (exit 1)
```

Closing waits for the running worker job (`stopwaitsecs`: 150 s default queue, 3700 s backups queue). Mask is a
`/dev/null` symlink in `/etc/systemd/system`, the unit files stay in `/usr/lib/systemd/system`.
close, open and the boot start serialise on `jobs.lock`. `close` verifies the same conditions the helper does (both
units masked+inactive, workers STOPPED, autostart=false, exact marker bytes/owner/mode). Starting a worker by hand with
`supervisorctl` is an operator action outside this tool and is not fenced.
After a reboot, or a restart of `supervisor.service`, the timer and the workers come up on their own unless the markers exist.

`preflight` was run with the fence closed and these units/profile installed: PASS. A release also rebuilds
`bootstrap/cache/config.php` from the shared `.env`; a changed `.env` only takes effect after that or after the
manual rebuild below.

## Workers

Both workers are `autostart=false` (the helper requires that), so Supervisor itself never starts them. They are
started by `wpcaregrid-production-jobs open` and by `wpcaregrid-production-workers.service`
(`/usr/lib/systemd/system`, `Type=oneshot`, `RemainAfterExit=no`, `After=`/`Requires=supervisor.service`,
`ConditionPathExists=!…/state/workers-disabled`, `TimeoutStartSec=90`).

**Incident 2026-12-09:** at 06:16–06:17 CET unattended-upgrades + needrestart restarted `supervisor.service` twice.
The workers unit was only `WantedBy=multi-user.target`, i.e. it ran at boot and never again, so both workers stayed
down for ~9.5 hours until started by hand.

**Behaviour now:**

- `[Install] WantedBy=multi-user.target supervisor.service`: enabling the unit links it into
  `/etc/systemd/system/supervisor.service.wants/`, so every start **or restart** job of `supervisor.service`
  (needrestart, unattended-upgrades, an operator, boot) pulls it in again. Because it is `RemainAfterExit=no` it is
  inactive between runs and is started anew each time.
- Fence closed (`workers-disabled` present, e.g. during a release): the condition is not met, systemd skips the unit
  (not a failure) and the workers stay `STOPPED`. `boot` checks the marker once more under `jobs.lock`.
- Fence open: `wpcaregrid-production-jobs boot` waits up to 30 s for supervisord's socket to answer with a real
  program state (systemd can report Supervisor started before its socket answers), runs `supervisorctl start` for both workers,
  then requires both to be `RUNNING`. Otherwise it prints `BOOT FAILED: …` on stderr and exits 5, so the unit is
  `failed` and visible in `systemctl --failed` / the journal. Already running workers are accepted.
- `boot` still serialises on `jobs.lock`. `close` writes the `workers-disabled` marker right after it takes the lock,
  before it waits for running jobs. A Supervisor restart during a long `close` (e.g. while it waits for a backup job)
  therefore finds the marker: the unit is **skipped** by its condition, not `failed`. The unit can only end up
  `failed` by the 90 s start timeout if the restart coincides with a running `open` (or the first moments of `close`,
  between taking the lock and writing the marker): `boot` then waits behind the lock. In both cases the fence state
  wins; check with `wpcaregrid-production-jobs status`, and if the fence is open but the workers are down, run
  `wpcaregrid-production-jobs open`.
- Only systemd start/restart jobs of `supervisor.service` (including boot, `try-restart` and a `Restart=` auto-restart)
  pull the unit in. **`systemctl reload supervisor`, `supervisorctl reload` and `supervisorctl update`** are not
  `supervisor.service` start/restart jobs: they can stop/restart supervisord's programs, and because the workers are
  `autostart=false` they then **stay stopped**. After any of these, run `wpcaregrid-production-jobs open` (it refuses
  while a deploy lock or maintenance marker exists).
- Consequence: a worker stopped by hand with `supervisorctl stop` comes back at the next Supervisor restart. To keep
  the workers down durably, use `wpcaregrid-production-jobs close`.

**Install (root on the production host; not done yet):**

```
install -o root -g root -m 0644 deploy/production-runtime/systemd/wpcaregrid-production-workers.service \
    /usr/lib/systemd/system/wpcaregrid-production-workers.service
install -o root -g root -m 0755 deploy/production-runtime/bin/wpcaregrid-production-jobs \
    /usr/local/sbin/wpcaregrid-production-jobs
systemctl daemon-reload
systemctl reenable wpcaregrid-production-workers.service    # adds the supervisor.service.wants/ link
systemctl show -p WantedBy --value wpcaregrid-production-workers.service   # must list supervisor.service
ls -l /etc/systemd/system/supervisor.service.wants/
```

Keep copies of the two old files first (e.g. under `/root/`) and note their owner/mode (`stat -c '%U:%G %a'`) for the rollback; if they differ from the `install` lines above, use the measured values.

**Before the acceptance test: record how `supervisor.service` stops.** Run `systemctl cat supervisor.service` and
`systemctl show -p KillMode,TimeoutStopUSec supervisor` on the host and write the values here. With a distribution
default such as `KillMode=process` and the 90 s default stop timeout, a Supervisor restart during a long backup job
(`stopwaitsecs=3700`) kills only supervisord after the timeout; the old `queue:work backups` process can keep running
as an orphan, and `boot` then starts a new backups worker next to it. For the `backups` connection this is safe
(`retry_after` = `BACKUP_TRANSFER_TIMEOUT` + 600 = 4200 s > `--timeout=3660`, so the same job is not picked up twice;
two workers only run different jobs). Changing `KillMode`/`TimeoutStopSec` would be a separate change.

**Known separate item (not changed here):** the `database`/default connection has `retry_after` 90 s
(`DB_QUEUE_RETRY_AFTER`, default 90) but the default worker runs with `--timeout=120`. That is already a
misconfiguration, independent of this unit: a default job running longer than 90 s can be picked up again by any
second worker (including an orphan left by the case above). Fix it separately (`retry_after` above the worker timeout).

**Acceptance (root; restarts Supervisor, so the workers' running jobs are interrupted: pick a quiet window):**

1. Fence open (`wpcaregrid-production-jobs status`: both markers absent): `systemctl restart supervisor`, then within
   ~30 s `supervisorctl status` shows both `wpcaregrid-production-*` workers `RUNNING`;
   `systemctl status wpcaregrid-production-workers.service` shows a successful run (`workers RUNNING: …` in the journal).
2. Fence closed: `wpcaregrid-production-jobs close`, `systemctl restart supervisor`; both workers stay `STOPPED`, the
   unit shows the condition as not met. Then `wpcaregrid-production-jobs open`.

**Rollback:** copy the two saved files back to the same paths with the same owner/mode, `systemctl daemon-reload`,
`systemctl reenable wpcaregrid-production-workers.service` (removes the `supervisor.service.wants/` link), check
`systemctl show -p WantedBy --value wpcaregrid-production-workers.service` no longer lists `supervisor.service`.

The helper does not pin or hash these files (they are outside the pinned confinement package and the helper
release); it only observes the fence (`production_jobs_fence`).

## Platform database backup (Hetzner Object Storage)

- Bucket `wpcaregrid-platform-db`, endpoint `https://fsn1.your-objectstorage.com`, region `fsn1`, path-style. The
  access keys are project-wide at Hetzner (cannot be scoped to one bucket) and live only in the production `.env`
  (`root:www-data 0640`) and the Owner's secret store.
- Objects are libsodium-encrypted (`*.sql.gz.enc` plus a manifest) before upload; no plaintext SQL is stored.
  Keyring: `PLATFORM_DB_BACKUP_ENCRYPTION_KEYRING` (`k1`). **The key exists only on the VPS and in one copy the
  Owner must keep off the host (password manager). Without it the backups cannot be decrypted.**
- Verification imports the decrypted dump into the isolated restore MySQL instance (port 3309, `wpcg_m9_dr_*`
  schemas, account `wpcg_prod_iso`) and only then marks the backup `verified`. On that instance (a disposable
  sandbox) the following were set once, as `wpcg_p2b_admin`: `GRANT SET_ANY_DEFINER` to `wpcg_prod_iso` and a locked
  placeholder account `wpcg_prod_trigger@localhost`, because the dump contains the Phase 2B triggers with that definer.
- Cadence comes from Owner Admin (`backups.primary.*`); the scheduler evaluates it every ten minutes.
  `php artisan platform:database-backup` takes one on demand; `platform:database-backup-verify {uuid}` re-verifies.

Manual `.env` change: edit the shared `.env` (one-line grammar the helper validates, single-quoted JSON allowed),
then as root run `artisan config:cache` under `wpcaregrid-php-cli-production-build` as `www-data`, restore
`root:www-data 0640` on `config.php` and `root:root 0755` on `bootstrap/cache`. The next release does this itself.

## Customer-site backup storage (BACKUP_STORAGE)

Configured 2026-12-05: bucket `wpcaregrid-customer-backups` (Hetzner fsn1), prefix `backups`, path-style, same
project-wide keys as the platform bucket. Hetzner rejects SSE-S3 (`AES256`) with `InvalidArgument` but accepts SSE-C,
so `BACKUP_S3_ENCRYPTION_MODE=sse-c` with a 32-byte key (64 hex characters) in `BACKUP_S3_SSE_C_KEY`. **That key
must be escrowed off the host like the platform key: without it customer backups cannot be read or restored.**
No customer-site backup has run yet (no site is paired); `system:check` shows the storage as configured.

## Not covered

- The live restore path stays off (`BACKUP_RESTORE_ENABLED=false`, `SECURITY_REMEDIATION_ENABLED=false`).
- The two legacy Supervisor programs `wpcaregrid-default` and `wpcaregrid-backups` (FATAL) are outside this scope.

## Conditional Wordfence feed freshness

A successful 200 import binds its HTTP validators to the validated active generation. A successful conditional
304 advances freshness for that same generation without replacing the manifest or index files. Availability uses
the newer of the manifest creation time and the valid successful-check timestamp; failures and skipped attempts
do not advance it. Malformed, future-dated, symlinked, oversized or generation-mismatched metadata cannot extend
freshness. A stale but structurally valid active index can be revalidated and become available again.

The sidecar now lives at `<index-path>.http.json` (for example `feed.index.json.http.json`), is published atomically,
and receives the same minimal PHP-FPM read ACL as the manifest. Previous `<feed-path>.http.json` metadata lacks a
generation binding and is ignored: the first sync after upgrade downloads and validates a full feed, then stores
bound validators. The persistent rate-limit cooldown remains in cache; the old sidecar's interval is not migrated.
No API key or raw feed content is stored in this metadata. No schema or environment changes are required.
