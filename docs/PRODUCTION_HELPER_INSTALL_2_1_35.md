# Helper 2.1.35: production owner runtime acceptance

Source preparation only; no installation or owner activation is claimed.

This versioned successor preserves installed 2.1.33. All admission 1.0.2,
confinement 1.0.31/1.0.30, seccomp, database and background fence requirements
remain unchanged. The installer is disabled-first; it does not enable HTTP access.

The runtime probe captures `ProductionOwnerProfile::identityValid()` before its
local connection transport override. That method requires explicit owner enable,
the configured owner email, HTTPS production identity, secure database sessions
and the exact production DB configuration. The runtime verifier accepts only
marketing_only or production_owner; the latter also requires identityValid === true
and the configured owner DB UUID digest to equal the actual observed DB UUID.
The existing runtime verifier separately binds the actual UUID to deployment policy.
Staging/application/debug/enforcement mismatches still refuse. No IP restriction.

One exact predecessor normal release is accepted for the handover:

- app `5ede15f49a5db70f3230561227ddfff5910548bd`
- artifact `287384b52db490157880faefe411567d99d722d5d6db7b02c33ead6afdde4a2f`
- helper 2.1.33 `dce7cd9fe88ad9ae4c757b42deda0e3d5107be64b2335189111e1bed54c17b3d`

This exception binds all three identities atomically; it is not a general older
helper fallback. The prior exact 2.1.30 bootstrap recovery exception is unchanged.

## Remaining root procedure

After CI and independent source review, stage the nine files named by the installer
plus admission 1.0.2 and the existing BPF, with exact manifest hashes. Preserve the
live helper33 and policies. The installer requires the Phase B policy disabled:
use a bounded root-only backup, controlled temporary disabled policy and restore
its exact bytes after install. Never move or print the credentials. Verify the
new helper disabled first and preserve the existing filter inode.

Construct enabled policy35 from the measured existing policy and the new compiled
pins; no DB identities, paths, secrets or admission pins may be invented. While HTTP
is marketing_only, deploy the reviewed application and prepare its owner invitation
through the separately reviewed companion. Add the configured private owner email
and production UUID digest; rebuild config only through the confined cache builder.

Activate production_owner only after the new policy and environment pins are
consistent. Require helper35 verify-install/preflight PASS, public marketing200,
owner/login200, anonymous owner dashboard redirect, customer/operator/mutation
routes404, origin404, loopback-only8443 and background fences unchanged. Transfer
the one-time invitation privately and never claim completed user activation before
its actual outcome. Keep passwords and activation links out of logs and receipts.

On failure restore the exact saved environment/cache/policy set and verify the
marketing-only acceptance again. Retain deployment journals and DB audit evidence.
The tests here are source/contract tests, not a host or browser receipt.

## Completed receipt reconciliation correction

Live helper33 preflight refused `phase_b_receipt_database_state_mismatch` after
public traffic. Read-only host inspection proved transaction COMPLETE, database
UUID/schema/76-migration ledger unchanged, but data changed; sessions and cache
contain runtime rows. A completed deployment receipt proves its historical state,
not perpetual row equality after normal application use.

Helper35 retains exact data equality while reconciling ACCEPTANCE_VERIFIED. For
COMPLETE it retains backup/receipt/journal proofs and exact UUID/schema/ledger and
migration inventory, and allows subsequent DML. It never rewrites the sealed proof.
Normal new migrations still take and verify their own fresh current baseline.
One exact old helper33 launch receipt is accepted by full raw SHA256
`dc15cfe7071e6abfa1382f6e26054b412a2119dfc21f8bb6ec158a63085d0393`,
app ed4159dd / artifact4eea9a71; no general predecessor receipt acceptance is added.

## Persistent vendor bridge compatibility

The installed 2.1.34 remains disabled after preflight refused
`release_vendor_bridge_content_invalid`. The only bridge difference was the
helper-version comment introduced by version substitution. 2.1.35 keeps the
reviewed 2.1.33 bridge format byte-exact (real installed SHA256
87b50deffeb02833c46b5d0c5ea23ff4d796c3186cd7e6477aba1f90827a6775).
No file in the existing application release is rewritten. Companion1.0.2 binds
loader35; both predecessors remain preserved.
