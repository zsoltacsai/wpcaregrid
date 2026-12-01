# Composite security acceptance 1.0.31 — incomplete source proposal

**Disabled. No live proof, Owner acceptance, deployment integration, or PASS.**
This is a side-by-side source proposal based on `79427e84`. It does not modify
1.0.30, 1.0.29, their fixtures/evidence, or any helper predecessor. AppArmor
sources are byte-identical copies of 1.0.30; no policy widening is proposed.
`legacy-matrix.json` is an immutable lineage input, not a 1.0.31 runtime matrix.
The parent thread's separate receipt-path correction has not been incorporated.

`COMPOSITE_SECURITY_ACCEPTANCE_PASS` is a proposed new contract. It is not
STRICT5, a waiver, an optional-check pass, a lower-assurance pass, or a relabeling
of an old HOLD. Neither successful unit tests nor synthetic namespace results
establish live confinement. Deployment consumers must not accept this string
until the full contract, completed producers, independent concrete review, fresh
live evidence, and explicit Owner acceptance have been integrated separately.

## Required proof

A observes actual live worker UID/GID/groups and open/close errno, without reads,
creation, truncation, or host execution. It records lexical/resolved ancestors,
links, inode/device/ctime, ACL and mount identity before and after; rejects churn,
worker-writable ancestors, extended ACL ambiguity and aliases. The classifier
recomputes the partition; no caller can manually call a group-readable path
masked. DAC success means `live`, denial means `masked` requiring both A and B,
and proven absence is permitted only for deny checks. An absent/masked allow is a
hard failure. The reviewed plan must identify root-only checks; their root master
must succeed at the unconfined baseline and run the exact profile probe.

B must demonstrate genuine kernel rule coverage in a private, recursively private
mount namespace with permissive DAC, a successful unconfined baseline, exact
loaded enforce profile, correct syscall outcome, and per-call attributed denial
(or reviewed differential controls). A statically linked, pinned probe is bound
over an already allowed executable. Root/unconfined setup happens before
onexec transition, group/UID drop and complete capability drop. An external root
supervisor must attest the process's actual label, namespace, credentials,
executable bytes and exact FD set before releasing its syscall. No chroot or
pivot_root and no derived/widened probe policy. Sensitive roots are synthetic
masks; no host secret access. Every receipt must explicitly say `synthetic:true`;
this can never replace a live database allow or accessible live pathname test.

C remains mandatory: exact live service attachment including root masters,
stable complete inventory of every same-UID/GID/group process, exact allowed
FDs, live peer/SCM/network/calibration checks, original executable checks and real
DB socket identity plus server UUID and accessible-path checks. It is not a
boolean imported from another receipt. All predecessor checks, including old
`live:false` entries, must be accounted for. The static catalog contains every
predecessor file check; dynamic C coverage is a separate required inventory.

The source, tree, profile source, loaded kernel policy, static probe and plan
hashes, fresh nonce, boot, PID/start ticks, call times and raw audit capture must
bind all stages. Audit loss, reused events, wrong namespace/profile/credentials,
unexplained denials, churn, absence of mandatory evidence, or failed cleanup
reject the run. Cleanup must establish disappearance of every transient unit,
mount, socket and staging object and unchanged host mountinfo. New synthetic
leaves are O_EXCL only; no existing host fixture can be adopted or overwritten.

## Implemented and missing

The Python module provides a complete predecessor *file* catalog, conservative
metadata/DAC witness primitives, derived partition checks, binding/negative
validation, and a permanently failing final gate. `probe.c` is a real no-content
open/close executable; tests build and execute it against new temporary canaries.
`namespace-producer.py` contains mount, synthetic O_EXCL, exact-profile onexec,
capability drop, and external process-attestation primitives. These primitives
have not been exercised against a live kernel AppArmor setup. `live-bridge.py`
pins and reuses the predecessor inventory collector and strict inventory checks,
adds direct executable/cgroup/root-master/worker and FD-stability checks, and
exposes the dynamic peer/network catalog. It expressly skips the old
production-surface scanner that reads canary-sized leaf contents. This remains
a component, not a complete C producer or verdict.

**This is not the completed implementation requested by the design.** There is
no wired namespace supervisor/raw audit collector, complete mount alias proof,
loaded-policy/source attestation, root-master or exec witness, live C/DB bridge,
or cleanup verifier backed by observations. `contract.json` enumerates these
blocks. The DAC metadata producer deliberately sets `alias_scan_complete:false`;
collection fails until a genuine alias exclusion producer is supplied. The
namespace entry point refuses before mounting anything. The final verifier
always raises HOLD, even if a caller fabricates every receipt field correctly.
This prevents a collection of self-asserted JSON receipts from becoming a PASS.

## Offline checks

```
python3 scripts/tests/php-fpm-confinement-composite-1-0-31-test.py
python3 deploy/php-fpm-confinement/1.0.31/acceptance/runner.py --catalog
python3 deploy/php-fpm-confinement/1.0.31/acceptance/runner.py --run
```

The last command must fail before any host interaction. No host execution,
profile load, namespace setup, real DB access, or deployment is part of the CI
suite. No activation/Owner acknowledgment flag exists. Do not remove the HOLD
guards merely to make a positive test pass.
