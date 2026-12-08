# Restore: post-restore health and failed-restore recovery (design decision)

Date: 2026-12-08. Status: **design decided, not implemented.** Live restore and security remediation stay disabled
(`BACKUP_RESTORE_ENABLED=false`, `SECURITY_REMEDIATION_ENABLED=false`).

Source: findings A and B of [REMEDIATION_REHEARSAL.md](REMEDIATION_REHEARSAL.md); constraints from
[reports/m15-restore-isolation-host-provider-adr.md](../reports/m15-restore-isolation-host-provider-adr.md).

## Why this is a design and not a Connector patch

The ADR says the PHP Connector never performs live restore mutations in the supported provider path; a fenced site is
recovered by the host broker and the Host Management Relay (HMR), and "no receipt/ACK/recovery control path is
implemented" yet. Both findings come from the Connector running restore, health check and recovery itself inside its own
`.maintenance` window. Patching that path (a maintenance bypass for the health check or for the WP-Cron poll) would
extend a path the ADR deliberately retires, and would add a public bypass of the isolation gate. So the fix belongs in
the host provider contract, and no Connector code is changed here.

## Decision A: post-restore health check

1. While the site is isolated, only checks that need no public HTTP run, and they are non-mutating: files present,
   database reachable, WordPress version, active theme (the checks that passed in the rehearsal).
2. The HTTP checks (home page, REST API) run **after** the broker reopens ingress, as the first step of the release
   lease, and before the restore is reported healthy. Ingress opens last (ADR state `RELEASING -> OPEN`).
3. Until step 2 has run the restore result is `restored_pending_verification`, never `healthy`. A health check that did
   not run is never reported as passed (CLAUDE.md sections 8 and 18).
4. If step 2 fails, the site is closed again by the broker and recovery (decision B) starts. Functional verification
   (CLAUDE.md section 16) follows as before.
5. Rejected: a maintenance bypass token or a scoped health route inside the Connector's `.maintenance` window. It is
   public attack surface exactly where the isolation gate must be tightest. The ADR's "separately scoped authenticated
   control and health paths" belong to the broker, not to the plugin.

## Decision B: failed restore recovery

1. The recovery restore is owned by the broker/HMR, never by WP-Cron. A Connector poll cannot run while the Connector's
   own maintenance is active, so a recovery that depends on it is unreachable by construction.
2. The compensating recovery reuses the authorization of the failed restore (same website, customer, safety backup,
   scope) instead of a fresh 300 s compatibility snapshot, and is bound to the restore UUID; the signed recovery intent
   from the ADR carries it. No new operator approval is needed for the recovery of one's own failed restore, but it is
   audited and cannot widen scope.
3. If the broker or HMR is unavailable, the site stays closed (fail closed) and the audited manual fallback from the
   ADR applies. Nothing retries destructively.
4. The open question from the rehearsal (earlier run ended `RECOVERY_QUEUE_FAILED` after 324 s) must be isolated before
   the broker contract is frozen; the committed run is the one with `recovery_queued` after 666 s.

## What has to exist before this can be implemented

- The host provider: broker, HMR, signed receipt/ACK/recovery-intent envelopes, ingress close/open adapter (ADR section
  "Open items", contract PR).
- A staging target with written consent (rehearsal item R1).
- Tests named in the ADR: stopped-Connector receipt/ACK, replayed/forged intents, HMR/network faults, sibling-site health.

Nothing in production or on customer sites changes with this document.
