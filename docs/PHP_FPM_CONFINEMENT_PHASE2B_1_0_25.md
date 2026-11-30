# PHP-FPM confinement package 1.0.25 — isolated Phase 2B transient profile

Package 1.0.25 is a side-by-side successor of package 1.0.24 for production helper
2.1.15. It preserves every 1.0.24 file byte-for-byte (the same production FPM, Nginx,
shared abstraction, deploy/build CLI profiles, pool/unit/drop-in) and adds exactly one
new AppArmor profile:

`/etc/apparmor.d/wpcaregrid-php-cli-production-phase2b`

The package is a source artifact. The repository does not install, load, enable, probe or
accept it on any host. Gate 2 1.0.25 acceptance/evidence has not been produced and must not
be claimed. Package 1.0.24 and its evidence remain the last accepted production-only
package.

## What the new profile is for

Helper 2.1.15 must run the exact two pinned Phase 2B trigger migrations and the following
six-trigger definer verifier against the isolated restore schema. The existing deploy-CLI
profile deliberately denies the restore socket and has no general migration grant, and the
build profile has no network at all. 2.1.15 therefore adds a separate transient class,
`production-phase2b-cli`, selected per command as:

```text
runuser --user www-data --group www-data -- \
  aa-exec -p wpcaregrid-php-cli-production-phase2b -- \
  /usr/bin/php8.5 -r <fixed isolated rehearsal runner>
```

The class is short-lived, belongs to the root helper's own console session, has no systemd
unit, no drop-in and no exec-path attachment. It uses the same shared `www-data` 33/33
identity and is proven in the complete peer inventory like the deploy/build classes.

## Exact grants and denials

Allowed:

* execute `/usr/bin/php8.5` only;
* read the production release tree (the reviewed migration file and its vendor), the shared
  vendor and the shared `.env`;
* one unix STREAM connection to exactly
  `/run/mysqld/wpcaregrid-production-restore.sock`.

Denied explicitly:

* the production instance socket `/run/mysqld/wpcaregrid-production.sock`, the distribution
  socket `/run/mysqld/mysqld.sock`, socket lock/PID files and every other `/run/mysqld`
  path;
* every TCP/IPv4/IPv6, netlink, datagram, seqpacket and abstract-namespace socket;
* every application-tree write, `bootstrap/cache`, `storage`, the deploy state, incoming,
  inbox, receipts, database backups, `/etc/wpcaregrid-deploy`, the control plane and the
  journald/`/dev/log` sinks;
* shells, other PHP binaries and other executables;
* signals to the production FPM/Nginx/staging/other transient classes.

The helper's exact CLI contract binds the runner bytes (socket path embedded literally and
one exact schema-name guard) into the peer `cmdline_sha256`. The helper checks the peer label,
executable, `www-data` identity, helper-session cgroup, start time and command digest; any
other stack, profile suffix, complain/kill/unconfined mode, stale peer or foreign descriptor
fails closed.

## Credential boundary

The temporary isolated rehearsal account password is generated per transaction and passed
only to that short-lived transient CLI. It is never written to disk. The shared
`wpcaregrid-php-fpm-common` abstraction denies `ptrace`, `/proc/*/environ`, `/proc/*/mem` and
`/proc/*/fd`, so the long-lived PHP-FPM pool cannot read the transient process's environment.
The FPM profile has no restore-socket grant, and the package neither installs nor edits
`/etc/wpcaregrid-deploy` credentials. The pre-provisioned rehearsal administrator password
stays in the root-owned credentials file and is used only by the root-side lifecycle
queries; it is never passed to the transient CLI.

## Files

| Target | Source |
| --- | --- |
| `/etc/apparmor.d/abstractions/wpcaregrid-php-fpm-common` | `apparmor/abstractions/wpcaregrid-php-fpm-common` |
| `/etc/apparmor.d/wpcaregrid-nginx` | `apparmor/wpcaregrid-nginx` |
| `/etc/apparmor.d/wpcaregrid-php-cli-production-build` | `apparmor/wpcaregrid-php-cli-production-build` |
| `/etc/apparmor.d/wpcaregrid-php-cli-production-deploy` | `apparmor/wpcaregrid-php-cli-production-deploy` |
| `/etc/apparmor.d/wpcaregrid-php-cli-production-phase2b` | `apparmor/wpcaregrid-php-cli-production-phase2b` |
| `/etc/apparmor.d/wpcaregrid-php-fpm-production` | `apparmor/wpcaregrid-php-fpm-production` |
| `/etc/php/8.5/fpm-wpcaregrid-production/php-fpm.conf` | `php-fpm/production/php-fpm.conf` |
| `/etc/php/8.5/fpm-wpcaregrid-production/pool.d/wpcaregrid-production.conf` | `php-fpm/production/pool.d/wpcaregrid-production.conf` |
| `/etc/systemd/system/nginx.service.d/90-wpcaregrid-confinement.conf` | `systemd/nginx.service.d/90-wpcaregrid-confinement.conf` |
| `/etc/systemd/system/wpcaregrid-production-php8.5-fpm.service` | `systemd/wpcaregrid-production-php8.5-fpm.service` |

Ten installed files. Package tree, `SHA256SUMS` digest and canonical binding digest are
compiled into helper 2.1.15 and the release manifest.

## Limits

* This package does not provide a Gate 2 matrix, runner, verifier or acceptance evidence.
  Those must be authored and reviewed separately for 1.0.25 before any live acceptance.
* AppArmor cannot tell a query from DDL on an allowed socket. The helper policy (exact argv,
  exact database-name guard, isolated-only profile, target pair refusal and the unchanged
  `DBA_HANDOFF_REQUIRED` pause) is part of the enforcement; the profile alone is not a
  database privilege boundary.
* `SUPER` on the isolated instance is still required for the pinned pair under
  `log_bin=ON` + `log_bin_trust_function_creators=OFF`. It is transaction-scoped and
  revoked; the target is never weakened.
* The live host's restore socket path, instance UUID, MySQL version and behavior have not
  been checked. Anything different from the pinned contract fails closed.
* The default production policy remains disabled and activation remains blocked.
