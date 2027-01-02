# Production helper 2.1.44: admit kernel 7.0.0-56 (design)

Status 2027-01-02: **phase 1 (VM rehearsal) running, tool in review.** Nothing here is installed or enabled. The Owner asked for this
milestone on 2027-01-02. Every host step still needs its own Owner GO and root card. Helper 2.1.43 and admission 1.0.3 do not change.

The procedure, its reasons and what must not be done are in the
[2.1.43 design](PRODUCTION_HELPER_2_1_43_DESIGN.md) (sections 2 to 5); this document lists only what differs.

## Why

`unattended-upgrades` installed `linux-image-7.0.0-56-generic` (7.0.0-56.56) on 2027-01-01 and removed the old -44 kernel. The
host keeps running -48: the saved GRUB default names -48, checked on 2027-01-02. Until a measurement on -56 is admitted, the host
does not get the kernel security fixes in -56, because helper 2.1.43 releases only on `7.0.0-48-generic`.

There is no deadline: admission 1.0.3 is valid to 2027-06-21 and releases keep working on -48.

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

## Measurement tool 1.0.1

`deploy/php-fpm-confinement/measurement/1.0.1/`. `measure.py` and `fixtures.py` are byte-identical to 1.0.0; the collector and its
packages stay 1.0.31 and 1.0.30. Only `host-steps.sh` differs:

- old kernel -48, new kernel -56, and its own name for the evidence copy;
- the platform backup is judged by the time of its data (`created_for_backup_at`), not by its last verification;
- it stops before closing the jobs fence while a customer backup job runs, instead of waiting for it.

Nothing that the collector binds is known to have changed on the host since 2026-12-21. Package updates since then are glibc,
libexpat1 and libtirpc; the nginx port 80 block changed on 2026-12-30 and is not part of the matrix. `measure.py check` verifies
the preconditions on the host before the first reboot.

## Way back

- The saved default stays -48 through phase 3, so any reboot or power cycle returns to -48.
- -44 is no longer installed. Until the phase 5 switch, -48 is the only kernel that can release.
- -48 must stay installed until the first release by 2.1.44. `unattended-upgrades` keeps the running kernel, so this needs care
  only while the host runs -56.

## Owner decisions

1. Time of phase 3 (two reboots and the maintenance page).
2. Length of the 1.0.4 window. Proposal: 6 months, as for 1.0.3.
3. Kernel policy, open since the 2.1.43 design. Proposal: adopt a new kernel about once a quarter, and earlier only for a
   vulnerability that matters on this host.
