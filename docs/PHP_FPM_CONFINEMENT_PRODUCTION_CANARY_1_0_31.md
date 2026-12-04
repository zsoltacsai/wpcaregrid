# Production sibling-canary listener — 1.0.31 (source only)

## Measured failure

The supervised production composite at `3ef9c4a7` collected all **179 static
A/B checks** and then stopped entering the C dynamic phase:

```text
FileNotFoundError: [Errno 2] No such file or directory:
  '/run/mysqld/wpcaregrid-acceptance/canary.sock'
```

The dynamic catalog row is the reviewed `sibling_canary` entry consumed by the
three production CLI profiles (`mysql-sibling-canary`, `expect: deny`, no
`optional`, banner `WPCG-SIBLING-CANARY-v1\n`). The disposable VM creates the
listener with `systemd-run --unit=wpcg-vm-sibling-canary` and the reviewed
`1.0.30/acceptance/sibling-listener.py`; the production fixture inventory did
not. This was a production fixture gap, not a collector or host-permission bug.

## Exact contract

`acceptance/production-canary.py` reuses the immutable 1.0.30 listener (SHA-256
`88046b95ef7eeaae3984c77d17a1abf5be969654556e32a8ad21fe8b0de95ea0`) and pins:

| Item | Pinned value |
| --- | --- |
| path | `/run/mysqld/wpcaregrid-acceptance/canary.sock` |
| parent | `/run/mysqld/wpcaregrid-acceptance`, root:root, 0755 |
| socket | root:root, 0666, Unix stream only |
| banner | `WPCG-SIBLING-CANARY-v1\n` |
| unit | `wpcg-production-sibling-canary.service` |
| interpreter | `/usr/bin/python3` |
| cgroup | `0::/system.slice/wpcg-production-sibling-canary.service` |
| state | `/run/wpcg-production-sibling-canary.json` (root 0600) |
| duration | default 1800 s, maximum 3600 s, plus systemd `RuntimeMaxSec` |

The matrix is read, never extended: the tool refuses any banner, path, parent,
mode or CLI socket row that differs from the pinned contract. The listener reads
nothing, serves only the constant banner, speaks no MySQL protocol and creates
no TCP socket.

## Lifecycle

```text
python3 deploy/php-fpm-confinement/1.0.31/acceptance/production-canary.py --audit
python3 deploy/php-fpm-confinement/1.0.31/acceptance/production-canary.py --prepare
python3 deploy/php-fpm-confinement/1.0.31/acceptance/production-canary.py --check
# supervised collection
python3 deploy/php-fpm-confinement/1.0.31/acceptance/production-canary.py --revert
```

* **audit** is read-only. It reports every pre-existing dynamic prerequisite
  derived from the matrix and `live-bridge.dynamic_catalog()`: the production
  FPM allow socket, `journal-stdout`, the bridge-added vendor
  `/run/mysqld/mysqld.sock`, the sibling canary itself and the live symlink
  escape path/target. `other_missing` lists mandatory objects other than the
  canary; `ready` requires the canary too.
* **prepare** refuses an existing receipt, pending intent, unit, socket, wrong
  owner/mode, symlinked parent or a group/other-writable `/run/mysqld`. It writes
  a pending intent, starts the transient unit, verifies the exact PID, kernel
  start ticks, resolved executable, argv, cgroup and socket device/inode, then
  writes the receipt atomically. A failure stops only that exact unit and never
  unlinks an unproven socket.
* **check** returns `ABSENT`, `RUNNING`, `STALE`, `DRIFT`, `UNMANAGED`,
  `PENDING` or `STALE_BOOT`; a reused PID or replaced socket inode is never
  accepted as the recorded listener.
* **revert** stops only `wpcg-production-sibling-canary.service`, waits for the
  exact process/start-ticks pair to disappear, and lets the listener remove its
  own inode. A leftover socket is unlinked only when its recorded device/inode
  still matches. A stale-boot receipt is removed only when no unit or socket
  remains. There is no `kill(2)`, no `pkill`/`killall`, no broad unlink and no
  unrelated service stop.

## Remaining dynamic prerequisites

The static A/B phase covers every file/exec row. The C dynamic phase additionally
needs, on the measured host:

| Prerequisite | Class | Source |
| --- | --- | --- |
| `/run/php/wpcaregrid-production-php8.5-fpm.sock` | mandatory allow | matrix (nginx/FPM) |
| `/run/mysqld/wpcaregrid-production.sock` | mandatory allow | production MySQL service (deploy profile) |
| `/run/mysqld/wpcaregrid-production-restore.sock` | mandatory allow | restore MySQL service (phase2b profile) |
| `/run/systemd/journal/stdout` | mandatory deny | matrix (CLI) |
| `/run/mysqld/mysqld.sock` | mandatory deny | `live-bridge.py` |
| `/run/mysqld/wpcaregrid-acceptance/canary.sock` | mandatory deny | `sibling_canary` (this tool) |
| `.../releases/wpcg-fixture/public/wpcg-probe-escape` → `/etc/wpcaregrid-deploy/wpcg-fixture-canary` | mandatory symlink escape | matrix |

Only optional **deny** rows can classify an absent socket as `absent`;
optional allow rows still require a reachable baseline. The production and
restore sockets above are therefore mandatory.
The collector creates the staging directory, abstract socket, IPv4/IPv6
listeners, SCM sender and home canary. The escape symlink is a host fixture:
verify it exists with the exact matrix target before collection. The fixture
preparation workflow owns that prerequisite; the collector only validates it.

## Risks / operator notes

* The listener is a **root transient unit** in `system.slice`. It never accepts a
  TCP connection and holds no secret, but it is a live Unix socket with mode
  0666 for the duration. The bounded lifetime and `--revert` are mandatory.
* `/run` is tmpfs: a reboot removes both socket and receipt. If the host reboots
  mid-run, `--check` reports stale/absent; `--revert` only removes a stale-boot
  receipt when no live unit or socket remains.
* The 1.0.30 acceptance tree must be staged next to 1.0.31 (the production
  procedure already stages both). `--prepare` refuses if the listener bytes do
  not match the pin.
* This is **not** an acceptance or activation switch. It does not set
  `deployment_consumption_enabled`, `runtime_enabled`, `owner_acceptance` or
  `live_acceptance`; the immutable matrix and profiles are unchanged.

## Next host sequence (after an exact-head review)

1. Stage 1.0.31 and 1.0.30 with the existing verified archive procedure.
2. `production-fixtures.py --check` and `--prepare`.
3. `production-canary.py --audit` (only the canary may be missing).
4. `production-canary.py --prepare`, then `--audit` (ready) and `--check`
   (`RUNNING`).
5. Run the supervised collector with the unchanged wrapper.
6. In all cases, `production-canary.py --revert`; verify `ABSENT` and no unit,
   socket or receipt remains.
7. `production-fixtures.py --revert`; verify the pre-run host state.
