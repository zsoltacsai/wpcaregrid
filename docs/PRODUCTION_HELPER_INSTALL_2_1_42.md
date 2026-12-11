# Production helper 2.1.42

**B2 source baseline only. Do not install or enable.** The versioned sources and
[manifest](../deploy/release-manifests/production-deployment-helper-2.1.42.json)
retain the 2.1.41 shared vendor rules. The policy key set, confinement and
admission pins, operations and bootstrap contract are unchanged. CI runs both
versions independently. The installer tests use temporary directories.

## Gates before installation

- B3 requires both B1 jobs to pass on the same final commit, including the
  enforced AppArmor run on the hidden generation path and the isolated PHP 8.5
  FPM run. The [format specification](PRODUCTION_VENDOR_GENERATION_FORMAT.md)
  defines the generation and bridge bytes.
- The [live release record](PROJECT_STATUS.md) supersedes the older example in
  [design R.1](PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md). Preserve the v1
  release `4f70acf9c017d75468756d5c53302a6511069a88`, its PASS receipt
  `deploy-1ddacc55dff7d27ad701-422c03a3032f.json` and the unchanged shared
  vendor through the second successful v2 release. The first v2 deployment
  needs only G1. The #604 lock hold remains in place until N4.
- N0 must confirm the live application SHA, its release artifact SHA-256, the
  building helper digest and the SHA-256 of the raw PASS receipt together.
  The release artifact digest is missing from the repository record. The
  [2.1.41 manifest](../deploy/release-manifests/production-deployment-helper-2.1.41.json)
  identifies the helper artifact alone. Keep 2.1.41 releases refused until the
  exact measured predecessor is pinned and tested. Recompute the backend,
  combined helper, controller and installer pins and review the final diff
  before the separate N2 disabled installation and N3 activation approvals.

## Local checks

Run from the repository root as an unprivileged user.

```sh
for suite in scripts/tests/production-helper-2-1-42-*-test.py; do
    python3 -B "$suite" || exit 1
done
```

The installer suite recomputes the combined identity with the entrypoint's
`artifact_digest` and compares it with the installer, controller and manifest.
The owner runtime suite checks the individual source hashes.
