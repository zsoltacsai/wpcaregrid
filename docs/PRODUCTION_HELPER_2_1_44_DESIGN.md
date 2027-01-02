# Production helper 2.1.44: admit kernel 7.0.0-56 (design)

Status 2027-01-02: **all five phases done; the host runs -56 with helper 2.1.44 since 08:48 UTC.** First release by 2.1.44: `ce045b75`, 2027-01-02. The Owner asked for this
milestone on 2027-01-02. Every host step still needs its own Owner GO and root card. Helper 2.1.43 and admission 1.0.3 do not change.

The procedure, its reasons and what must not be done are in the
[2.1.43 design](PRODUCTION_HELPER_2_1_43_DESIGN.md) (sections 2 to 5); this document lists only what differs.

## Why

Written before the switch; the host ran -48 then.

`unattended-upgrades` installed `linux-image-7.0.0-56-generic` (7.0.0-56.56) on 2027-01-01 and removed the old -44 kernel. The
host kept running -48, the saved GRUB default. Until a measurement on -56 was admitted, the host
did not get the kernel security fixes in -56, because helper 2.1.43 releases only on `7.0.0-48-generic`.

There was no deadline: admission 1.0.3 is valid to 2027-06-21 and releases kept working on -48.

## Phases

| Phase | What | Host impact | Gate |
|---|---|---|---|
| 1 | VM rehearsal on -56: `primitives`, `full` and `tool` (branch `claude/vm-rehearsal-kernel-56`) | none | all three pass |
| 2 | Measurement tool 1.0.1, reviewed | none | AppSec and QA PASS, green CI |
| 3 | Measurement on the host: one-shot boot into -56, run, reboot back to -48 | two reboots, and about 3.5 minutes of maintenance page (503) | `COMPOSITE_SECURITY_ACCEPTANCE_PASS`, scope `PRODUCTION`, nothing left behind |
| 4 | Admission 1.0.4 with the Owner's exact-digest approval, helper 2.1.44, both source only | none | offline verification, reviews, green CI |
| 5 | Install disabled, boot -56, enable, preflight, then saved GRUB default -56 | one reboot, workers stopped for a few minutes | preflight PASS |

Phase 5 must use the live release as exact predecessor. **After the phase 4 pins are written, no release by 2.1.43 until the
switch is done**, or the pins have to be made again.

### Result of phase 1 (2027-01-02)

On `7.0.0-56-generic #56-Ubuntu`, run 53264629896: `primitives` passed, `full` (complete A, B and C collection) passed. `tool` failed once in
its last part with `metadata/worker changed`, after all its restore checks had passed. Cause: a timer started
`update-notifier-download.service` five minutes after the boot, while the collector compared row 168 (`/proc/1/fd`). The link count
of `/proc` follows the number of processes, so any new process at that moment rejects the row. This does not depend on the kernel.
Repeated with the guest's timers stopped (run 53265927846): `tool` passed. Tool 1.0.1 does the same on the host.

### Result of phase 3 (2027-01-02, 08:19:10 to 08:22:44 UTC)

`COMPOSITE_SECURITY_ACCEPTANCE_PASS`, scope `PRODUCTION`, kernel `7.0.0-56-generic`, first try, run
`a0ecf9f37c006061e163d8aae4afa63f05e5e3628d56ffa822ba7c001b7424ec`, evidence digest
`15ca02053792468311eac2cda5043b5a664a102f4648dc5ef6bc412437008d1a`. No lost audit record, no restore problem. The host is back
on -48 since 08:23 UTC with the jobs running. The Owner approved this digest for -56 until 2027-07-02.

### Phase 4

Admission [1.0.4](../deploy/php-fpm-confinement/production-admission/1.0.4/README.md) and helper 2.1.44
([install document](PRODUCTION_HELPER_INSTALL_2_1_44.md)). Against 2.1.43 only version strings, install paths, the admission
constants and one exact predecessor pin (live release `06e25258`) change.

### Result of phase 5 (2027-01-02, 08:46 to 08:48 UTC)

Disabled install on -48, one boot into -56, preflight PASS at the first try, saved GRUB default -56. Jobs, timers and pages
run. 2.1.43 stays installed and refuses on -56. The -48 hold stays until the first 2.1.44 release.

## Measurement tool 1.0.1

`deploy/php-fpm-confinement/measurement/1.0.1/`. `measure.py` and `fixtures.py` are byte-identical to 1.0.0; the collector and its
packages stay 1.0.31 and 1.0.30. Only `host-steps.sh` differs:

- old kernel -48, new kernel -56, and its own name for the evidence copy;
- the platform backup is judged by the time of its data (`created_for_backup_at`), not by its last verification;
- it stops before closing the jobs fence while a customer or platform backup runs, instead of waiting for it;
- **every stop of `measure` opens the jobs fence again.** In 1.0.0 an early stop after the first reboot left the scheduler and
  the workers off without saying so. The fence stays closed only where opening it would be wrong, and the script says so;
- an unfinished measurement on the host stops every step before anything is opened or closed;
- a measurement that was killed is restored at once, and nothing starts again until its state file is gone;
- all system timers and cron stop for the measurement, not only the apt timers, their running jobs are waited for, and they start
  again after a stop (a reboot starts them too); `prepare` puts the -48 image and modules packages on hold, and both reboots
  require that the kernel needed afterwards is bootable.

`host-steps-test.sh` runs every path with stubbed commands and compares the end state (38 cases, in CI). It does not
  check the SQL; run both queries read-only on the host before phase 3.

Nothing that the collector binds is known to have changed on the host since 2026-12-21. Package updates since then are glibc,
libexpat1 and libtirpc; the nginx site file changed on 2026-12-22 (`gzip_types`, cache header for `/build/assets/`, `/robots.txt`)
and 2026-12-30 (port 80). The matrix does not read the site file. `measure.py check` verifies
the preconditions on the host before the first reboot.

## Way back

- The saved default stays -48 through phase 3, so any reboot or power cycle returns to -48.
- -44 is no longer installed. Until the phase 5 switch, -48 is the only kernel that can release.
- -48 must stay installed until the first release by 2.1.44; `prepare` sets `apt-mark hold` on it. Remove the hold after that
  release (`apt-mark unhold linux-image-7.0.0-48-generic linux-modules-7.0.0-48-generic`).

| Situation | What to do, as root |
|---|---|
| `measure` stopped; host on -56, site and jobs running | Repair and repeat `measure`, or reboot to get back to -48. No release is possible on -56 |
| Power loss after `prepare`; host on -48, jobs fence closed | `host-steps.sh finish` |
| Power loss during the measurement; site answers 503 | `measure.py restore`, then `host-steps.sh finish` on -48 |
| `finish` stopped; jobs fence closed | Repair the named cause, then `host-steps.sh finish` |

Right before phase 3, check that -56 is still the newest offered kernel. If not, rehearse and measure the newer one. Start
`measure` well away from minute 17 (hourly cron jobs; a job that cron has already started is not waited for).

## Owner decisions

1. Time of the first release by 2.1.44.
2. Length of the 1.0.4 window: 6 months, to 2027-07-02 (decided 2027-01-02).
3. Kernel policy (decided 2027-01-02): a new kernel about once a quarter, and earlier only for a vulnerability that matters
   on this host: the weekly maintenance reads the Ubuntu security notices for the kernel. Next one due around the end of March 2027.
