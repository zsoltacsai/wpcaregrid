# Production helper 2.1.38 — 2.1.37 plus the exact 2.1.35 release predecessor

2.1.37 (owner-profile acceptance, see `PRODUCTION_HELPER_INSTALL_2_1_37.md`) was installed disabled-first and enabled, and its
`preflight` returned `HOLD release_manifest_identity_invalid`: the active release `e905ce68` carries helper 2.1.35 in its manifest.
2.1.38 adds one exact predecessor identity, mirroring the existing 2.1.33 one: release `e905ce681c5382a831e02edcba0bf023b5b49de6`,
artifact `6039ef40c0e48c45298215a4d2fc233fe89f73ee5960b09e24c1d54370bad666`, helper 2.1.35 artifact
`622fcbabf9f39ecdd8729a462332c1129acc6c237f34b3241b54f2ef06a9ed37`, and its sealed PASS receipt by raw SHA-256
`ca8b2c1387ab353a01332a45347284f8a42bbe5a6c99266b2dc5418f6c4c8b0f`. All identities bind atomically; there is no general older-helper
fallback. Companion 1.0.5 binds this helper. Everything else is byte-for-byte 2.1.37.

## Host record (2026-12-04)

Installed with the 2.1.37 procedure: root-owned installer copy verified against the manifest hash, the (enabled) Phase B policy
temporarily disabled for the installer and restored byte-exact, then policy `production-v2.1.38.json` constructed from the measured
2.1.35 policy with only the five changed source pins. 2.1.37 stays installed with a **disabled** policy; 2.1.35 stays enabled and installed.
`production_deploy_controller.py preflight` (2.1.38) returned `PASS` with `production_owner` active.

Not done: a release through the new helper (`package`, `release`) has not run yet.
