# Production helper 2.1.43: admit kernel 7.0.0-48 (design)

Status 2026-12-22: **all phases done.** Helper 2.1.43 is installed and enabled on -48 ([record](PRODUCTION_HELPER_INSTALL_2_1_43.md)).
Successor: [2.1.44 design](PRODUCTION_HELPER_2_1_44_DESIGN.md). Every host step below needed its own Owner GO and root card. This document does not change helper 2.1.42 or admission 1.0.2.

## 1. Why

Helper 2.1.42 accepts exactly one confinement admission record, 1.0.2. Two of its bindings force a successor:

| Binding (admission 1.0.2) | Consequence |
|---|---|
| Host kernel `7.0.0-44-generic`, compared with the running kernel on every preflight | On `7.0.0-48` every release stops with `confinement_admission_refused:host_kernel_mismatch` (seen 2026-12-13) |
| Window `2026-12-03T16:17:18Z` to `2027-01-31T23:59:59Z` | After it, every release stops with `admission_window_closed`, **on -44 as well** |

The second one is the real deadline. The GRUB pin on -44 is a bridge for the kernel, not for the window: without a
new admission there are no production releases, security fixes included, from 2027-02-01. The running site is not
affected; the admission is checked by the helper, not by the services.

Until then the host stays on -44 and does not receive the fixes in -48.

What 1.0.2 does *not* check when the helper consumes it: the boot id (it binds the evidence only, so later reboots
are fine) and the PHP package version. The 2026-12-21 PHP update (`8.5.4-0ubuntu1.9`) does not change the admission.

## 2. What must not be done

- Change the kernel constant, or extend the window, on the old evidence. The pin binds the measured AppArmor and
  seccomp behaviour to the kernel it was measured on. `load_pins()` also rejects such a pins file, by design.
- Accept a list or a pattern of kernels in the helper.
- Reuse the 1.0.2 run id, evidence digest or authorization digest.
- Claim a PASS from the disposable VM. A VM run returns a different token and can never be a production admission.

## 3. The measurement, and why it cannot simply be repeated

Measurement source: commit `a54589b3fb11396fe997d7b3a7ff1dda66ca6030` (branch
`t3/composite-1-0-31-disposable-vm-ci`, not on the primary branch), package 1.0.31 with service source 1.0.30.
Entry point: `acceptance/runner.py --collect CONFIG NEW_OUTPUT --credentials-fd FD`, with an empty config.
The exact command transcript of 2026-12-03 was not kept, only the evidence bundle.

On 2026-12-03 `current` pointed to `releases/wpcg-fixture`: no real release, no queue workers, no customers. Today the
host serves the live site. From the collector source:

| Collector behaviour | Effect on today's host |
|---|---|
| Freezes the cgroups of `nginx.service` and `wpcaregrid-production-php8.5-fpm.service` for the A, B and C stages | **The public site does not answer during the run.** The 2026-12-03 run took about 3 minutes (16:17:18 to 16:20:21 UTC); the plan allows up to 16 minutes |
| Every process with uid or gid 33 must belong to nginx or the production FPM unit | Queue workers and the scheduler must be stopped first (jobs fence closed) |
| Process and descriptor inventory must be identical before and after | No deploy, restart, certbot or apt run in the window |
| Loaded AppArmor profiles must equal the compiled 1.0.31 sources, and an unexplained denial rejects the run | Must be proven on the current host before the window |
| Creates probe leaves in shared storage and in `current/bootstrap/cache`, then removes them | Touches the live release directory; removal must be proven before the fence opens |
| Requires the pinned database policy, server UUIDs and `mysqld` SHA-256 | A MySQL package change since 2026-12-03 would reject the run |
| Matrix names `releases/wpcg-fixture` and legacy staging paths | Some may be gone; a required row that became `absent` rejects the run |

The collector thaws the services in `finally`. A `SIGKILL` of the collector or a lost supervisor would skip that and
leave the site frozen, so the new wrapper needs an independent thaw (section 5).

## 4. Plan

Each phase stops at its gate. A failed gate means a design change, not a workaround.

### Phase 1: read-only gap check on -44 (1 card, no downtime)

Tool: `deploy/php-fpm-confinement/gap-check/1.0.0/` (`gap_check.py` and the row metadata of the 2026-12-03 run). The Owner
approved this phase on 2026-12-21; the root card is requested when the tool is reviewed.

Answers whether the unchanged 1.0.31 collector can pass on today's host. It writes nothing outside a root-owned
temporary directory, freezes nothing and stops nothing:

1. Installed 1.0.30 and 1.0.31 packages against their pinned `SHA256SUMS`.
2. The fixture check (through the coexistence companion, which never reads the credential) and the canary audit, both
   read-only.
3. Loaded AppArmor policy against the compiled package sources.
4. Presence and type of every path in the matrix, as metadata only, compared with the classes measured on 2026-12-03.
5. `mysqld` SHA-256, server units and server UUIDs (from `auto.cnf`) against the pinned database policy. No database login.
6. List of uid and gid 33 processes, to confirm the jobs fence is enough.
7. Tools the collector needs: `cc`, `readelf`, `apparmor_parser`, auditd state.
8. Whether the root runner (a transient systemd service) satisfies the collector, or a root console session is needed.

**Gate:** no unexplained difference. If the collector must change, it becomes package 1.0.32 with its own source
review, and the helper pins move with it. The confinement policy itself does not change in this milestone.

#### Result (2026-12-21 21:54 UTC, kernel -44, about 2 seconds, nothing changed)

Unchanged since 2026-12-03 and ready: both packages, the five loaded AppArmor profiles, both database instances, the
audit daemon (`lost 0`), the tools, the service identities and the root runner. The only other group 33 processes are the
two queue workers. The unchanged 1.0.31 collector can stay. Four things differ, all in the preparation:

| # | Difference | Why |
|---|---|---|
| 1 | `current` is an absolute link; the fixture tool accepts only `releases/<name>` | The release helper writes absolute links |
| 2 | `/run/mysqld/wpcg-fixture-canary` is gone (5 required rows) | `/run` is emptied by a reboot |
| 3 | `releases/wpcg-fixture/public/wpcg-probe-escape` is gone (required) | The fixture release no longer exists |
| 4 | `current/public/storage` does not exist (1 required row) | Real releases do not carry this link |

**Proposed solution:** during the measurement `current` points to a temporary fixture release `releases/wpcg-fixture`,
built exactly like the one of 2026-12-03, and afterwards back to the live release. This settles 1, 3 and 4 without a probe
file or a storage link in the live release. Number 2 is recreated after the boot into -48. Consequences for phase 3:

- The site must answer with a maintenance response, not with the fixture release, from the switch until the way back.
- The way back restores the exact previous link text. The independent guard must restore it too, not only thaw.
- A new, reviewed preparation tool does the switch; `production-fixtures.py` and the collector stay byte-identical.

### Phase 2: rehearsal in the disposable VM with kernel -48 (no production access)

Run the existing 1.0.31 VM harness with `7.0.0-48-generic` in the guest. This finds a kernel-dependent failure before
the site is taken down. The harness pins its cloud image and apt snapshot, so a -48 guest needs a reviewed change of
those pins or a separate rehearsal variant. **Gate:** the full A, B and C collection passes in the VM.

#### Result, kernel part (2026-12-21)

Passed on `7.0.0-48-generic #48-Ubuntu`: the unchanged 1.0.31 harness in a disposable VM, `primitives` and `full` (complete
A, B and C collection, 137 seconds), run 50912451171 on branch `claude/vm-rehearsal-kernel-48`, commit in that run. A
first boot installs the kernel from its own pinned snapshot (`20261215T000000Z`), the second boot is the original
harness; its image, snapshot and package pins are unchanged. Result token `COMPOSITE_DISPOSABLE_VM_TEST_ONLY_RESULT`: a
rehearsal, not admission evidence. The first run (50912006800) failed before the measurement, in the rehearsal's own
kernel install script.

#### Result, measurement tool (2026-12-21)

`deploy/php-fpm-confinement/measurement/1.0.0/measure.py` passed on the same kernel, on a guest that looks like the
production host (real-style release, absolute `current` link, no fixture release or probes); run 50919909280, commit
`f4e5b1c3` of the rehearsal branch, `kernel-rehearsal/tool-test.py`. Checked there, each time with an exact comparison of
the host tree before and after: refusal with an open jobs fence; tool and collector killed while both services are frozen
(the guard alone thaws, stops the orphan, cleans up and restores the link); the guard firing while the tool waits; one
full measurement. Two earlier runs found real defects, now fixed: the collector inherited an ignored SIGTERM and could
not stop its own child, and a killed collector left that child and two directories behind.

`host-steps.sh prepare|measure|finish` holds the production sequence of phase 3, one step per boot; `measure` installs
`finish` as a unit that runs once after the reboot, so the second reboot needs no root login. It is not covered by
the VM rehearsal. `fixtures.py` there is the unchanged companion of commit `a54589b3`.

First attempt on the host, 2026-12-21 23:20 UTC: `prepare` and the boot into -48 worked; `measure` stopped before the freeze
and put the live link back. Two host differences were missing in the guest: nginx passes the unresolved `current` path, so
PHP needs a reload after each switch (the release helper does the same), and `/run/mysqld/wpcaregrid-acceptance` does not
survive a boot. Both are fixed in the tool and present in the guest now. The host stayed on -48 with site and jobs running;
no release is possible until it is back on -44.

The guard does not survive a reboot. After a power loss during the measurement the site answers 503 until
`measure.py restore` is run as root; the state file for that is persistent.

### Phase 3: measurement on the production host (downtime, separate GO including reboots)

Low-traffic window, announced by the Owner. The saved GRUB default stays on -44 all the time; -48 is selected with a
one-shot `grub-reboot`, so any further reboot or power cycle returns to -44.

1. Preconditions: verified platform and customer backups, no running job, no release in progress, apt timers paused.
2. Close the jobs fence. One-shot boot into -48. Check services, site and `uname -r`.
3. Arm the independent thaw. Prepare fixtures and canary. Run the collector. Revert canary and fixtures.
4. Prove: zero frozen cgroups, no probe leaf left, services active, site 200, audit `lost 0`.
5. Record the host identity supplement (hostname, machine id hash, kernel, boot id) in the same boot.
6. Copy the evidence off the host. Reboot; the host returns to -44. Open the fence, check workers and scheduler.

Returning to -44 keeps helper 2.1.42 able to release while 2.1.43 is built and reviewed. Expected impact: two reboots
plus the freeze. The host already ran on -48 from 2026-12-12 to 2026-12-13 with the site and workers in service.

**Abort** and return to -44 when: a service fails on -48, the collector does not return the exact
`COMPOSITE_SECURITY_ACCEPTANCE_PASS` with production scope, or any revert check fails. A failed run is kept as
evidence of the failure and is never edited into a pass.

#### Result (2026-12-21, 23:48:13 to 23:51:41 UTC)

`COMPOSITE_SECURITY_ACCEPTANCE_PASS`, scope `PRODUCTION`, kernel `7.0.0-48-generic`, run
`751058c36e2965e70b6c010db40022261a0f8e2f0ed7ed470091d4c0a697e455`, evidence digest
`1a924e1ac861cd38c66315a3fed137a3279b68a97dfbcb0fbbf4b60f48ae4428`. No lost audit record, no restore problem, service
PIDs unchanged. The site was down for about 3.5 minutes plus the reboots. The host is back on -44, and the finish unit
ran and removed itself.

### Phase 4: admission 1.0.3 and helper 2.1.43 (source only)

- `deploy/php-fpm-confinement/production-admission/1.0.3/`: new `PINS.json`, `ADMISSION.json`, and `admission.py`
  with the new run id, kernel, evidence digests and a clean wrapper record (1.0.2 hardcodes the exit 2 wrapper).
- Owner authorization for 1.0.3 naming the exact evidence and record digests. 1.0.2 records a general authority and
  `exact_digest_approval: false`; 1.0.3 should record a real exact-digest approval.
- Helper 2.1.43 as a full versioned chain beside 2.1.42. Only version strings, install paths and the admission
  constants change, plus one exact predecessor pin for the live release built by 2.1.42 (missing in the first version of
  this plan: without it 2.1.43 refuses the live release). Vendor generations, review policy, database gates and operations stay as they are.
- Tests: 2.1.43 refuses the 1.0.2 record and kernel -44; 2.1.42 is byte-identical; full 2.1.42 suite ported.

**Gate:** offline evidence verification, AppSec and integration QA PASS on the exact head, green CI.

### Phase 5: install and switch (separate GOs)

1. Install admission 1.0.3 and helper 2.1.43 **disabled**, on -44. 2.1.42 stays enabled.
2. Boot -48 (GO for the reboot). Enable 2.1.43. Read-only preflight must PASS.
3. Only then set the saved GRUB default to -48.
4. First release with 2.1.43. Keep 2.1.42 and the -44 kernel until it has completed.

**Rollback** only before the first 2.1.43 release: disable 2.1.43 and boot -44, where 2.1.42 is still enabled. After
2027-01-31 that path no longer releases. Exact steps, also for a failed preflight:
[install document](PRODUCTION_HELPER_INSTALL_2_1_43.md).

## 5. New tooling (reviewed before phase 1 and phase 3)

| Tool | Purpose |
|---|---|
| Gap check | Phase 1, read-only, prints names, types, digests and counts; no file contents or credentials |
| Measurement wrapper | Fixed order: preconditions, thaw guard, prepare, collect, revert, checks, evidence manifest. Truthful exit code; repairs the 2026-12-03 `errexit` mistake that ended a good run with exit 2 |
| Thaw guard | Independent transient systemd timer that thaws exactly the two service cgroups after a fixed limit, even if the wrapper is killed. Disarmed only after the thaw is proven |

Database credentials reach the collector only through an open descriptor, never through arguments, files in the
bundle or logs.

## 6. Dates

| Date | What |
|---|---|
| 2027-01-15 | Proposed latest date for phase 3, so that a failed run can be repeated |
| 2027-01-24 | Proposed latest date for phase 5 |
| 2027-01-31 23:59:59 UTC | Admission 1.0.2 closes (fixed) |

If the plan slips, the fallback is a fresh measurement on -44 by the same procedure. It needs the same freeze and the
same new admission and helper versions, so it saves only the reboots.

## 7. Owner decisions

1. **Length of the 1.0.3 window: 6 months** (decided 2026-12-21). A kernel change needs a new measurement anyway, so a
   shorter window mostly adds forced work; an unlimited one would remove the regular re-check.
2. **Downtime window for phase 3**, and whether customers are told in advance.
3. **Kernel policy.** Every new kernel needs this whole procedure, while security fixes for the kernel keep coming.
   Proposal: decide after phase 3, when the real cost of one run is known, how often a kernel is adopted.

## 8. Open questions

- Does a collection pass with the temporary fixture release on a host that also holds real releases? The gap check found
  no obstacle, but only phase 2 and the run itself prove it.
- Is -48 still the current kernel when phase 3 starts? If a newer one is out, measure that one instead.
