# Production confinement consumer admission — 1.0.2 (source only)

1.0.2 is the immutable successor of
[`../1.0.1`](../1.0.1/README.md). 1.0.1 remains byte-identical and installed
alongside. 1.0.2 exists because the production host was upgraded: the previous
proof was measured on kernel `7.0.0-43-generic`, the new post-upgrade proof on
kernel `7.0.0-44-generic` after 18 package upgrades.

The 1.0.1 evidence and record are **not** re-pinned, relabelled or re-used. A
1.0.1 record, evidence bundle, run id or canonical digest is refused by 1.0.2.

## The fresh measurement

The new proof is a genuinely fresh production composite run, produced from the
exact reviewed companion source `a54589b3fb11396fe997d7b3a7ff1dda66ca6030`
(source archive
`a644afd15fbff00ba1ebeef8b03224345f67f6a6c65ac85e6b566e5ab24ef9af`). The
measured package (1.0.31), service source (1.0.30), AppArmor profiles,
AF_NETLINK filter, production database policy, database identities and the raw
machine-id algorithm are unchanged. The evidence bytes are new.

| Dimension | Value |
| --- | --- |
| Evidence canonical digest | `232455c28db44b8bc5b00b617f312f9834e9397ee8e1b15ed3bf3d29ece6d6df` |
| Run id | `50c77fd0b29e54b26e13e3880c46a83bfc75b0b2e4af433be59ec9823b9727b5` |
| Evidence bundle manifest | `fca5a19aca3623826ac85ca324455de2297643a6cd1728ee2450317606b7570d` |
| Bundle tar | `07b1154a9afe22a6a47633d3f9ebc752e8ed2299b929925690adcebdee693aeb` |
| Confinement package | `1.0.31`, tree `399c1f480b6f1bf5320801b2cb30834bc0218406` |
| Service source | `1.0.30`, tree `9ea566b67376f75da68ff389cb258f7c5ff6fc24` |
| AF_NETLINK filter | `226723913d4478b42e35c55f7928517eceb8f02cbcdd248e5c4ff03f63d7c78d` |
| DB anchor | `/etc/wpcaregrid-deploy/composite-db-policy.json`, `a2e22746ea84ad44f3ad2d20efa623331691c6721fee92a4dae902f65c23728f` |
| Host | `stg1.wpcaregrid.com`, raw machine-id SHA-256 `23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310`, `x86_64`, kernel `7.0.0-44-generic` |
| Activation window | `2026-12-03T16:17:18Z` … `2027-01-31T23:59:59Z` |
| Authorization digest | `7442a7e4f9f99e76cb1b8b89cd68563ec75aa46f02ae0bbeca2aa3446b957933` |
| Supplemental host receipt | `host-identity.json`, `1ec306649cbd7b3e0f61c283a69335453863bd38db9125e997fd4802308a3ccf` |
| Raw root transport | `host-identity-receipt.txt`, `ba77a087757614810519a494fdbe076218b8f86416662b71c1fdcab1c43fcf36` |

## Fresh host identity supplement

The independent reviewer correctly noted that the immutable 193-member bundle
does not embed a fresh host identity. The bundle is **not** modified. Instead,
1.0.2 binds a separate durable root-console receipt measured after the run:

* `hostname` `stg1.wpcaregrid.com`
* raw `/etc/machine-id` SHA-256
  `23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310`
  (`sha256-raw-bytes`, trailing newline included)
* `arch` `x86_64`, kernel `7.0.0-44-generic`
* `boot_id` `f72704ef-837d-4882-ba1e-3099e32988a2` — the same boot as the
  measurement plan
* `observed_at` `2026-12-03T16:34:18.232695+00:00`

`verify_supplemental_host_identity()` and
`verify_host_identity_receipt()` verify both files by their pinned SHA-256 and
exact values. This is a build-time supplement, not a substitute for the live
`--host-check` at consumption.

## Wrapper exit status — recorded, not hidden

The measurement wrapper truthfully exited **2**. This is not a PASS claim and
no exit 0 is fabricated:

* the core collector exited `0` (`COMPOSITE_SECURITY_ACCEPTANCE_PASS`);
* the canary revert exited `0`;
* the inert-fixture revert exited `0`;
* the outer shell inherited `errexit` and exited `2` at the expected
  post-revert fixture-absence check (`rc 2`, fixtures absent).

Independent `final-health.json` proves all five required units active, zero
frozen cgroups, zero lost audit records, absent runtime fixtures, the same
pinned BPF filter and the existing root `0600` single-link credential (metadata
only, never read). 1.0.2 records this limitation in the admission record and
requires those independent facts. It does **not** weaken the manifest
inventory, canonical evidence, row verifier, cleanup, seccomp, database-anchor
or host-identity checks. No cleanup receipt is fabricated.

The independent evidence review was performed separately and reported `PASS`
through the Owner review channel: the measurement is genuine and complete, and
the wrapper-rc2 limitation is bounded and truthful without gating weakening.
That external verdict is not a cryptographic artifact of this bundle and is not
an Owner exact-digest approval.

## What 1.0.2 verifies

`verify_evidence()` additionally reads and pins:

* `REPORT.json` — result, scope, source git/archive, kernel, wrapper exit `2`
  and the explicit "no exit 0 fabricated" note;
* `final-health.json` — all services active, `frozen: []`, fixture cleanup
  `ABSENT`, BPF digest, credential metadata class and `lost 0`;
* `outer-wrapper-summary.txt` — `FINALIZE rc=2`, health section, `lost 0`,
  no leftover processes and no run artifacts;
* the exact fixture cleanup object in `REPORT.json`.

## What stays exact

The 1.0.1 package, record and evidence bundle are **not modified**. The new
record lives at
`/etc/wpcaregrid-deploy/production-confinement-admission-1.0.2.json` so the
installed 1.0.1 record can remain in place for audit and rollback.

The machine-id algorithm is unchanged from 1.0.1:
`sha256-raw-bytes`, the SHA-256 of the raw `/etc/machine-id` bytes including the
trailing newline. There is still no stripped-id alternate accept.

## Commands

```sh
set -euo pipefail
HERE=/usr/local/libexec/wpcg-production-admission/1.0.2
(cd "$HERE" && sha256sum -c --strict SHA256SUMS)
python3 -I -B "$HERE/admission.py" check \
  --record /etc/wpcaregrid-deploy/production-confinement-admission-1.0.2.json \
  --host-check \
  --package /usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31 \
  --service-package /usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.30
```

A refusal prints `ADMISSION_REFUSED=<stable-code>` and exits non-zero.

## Consumer contract

Helper **2.1.27** pins this module and `PINS.json` by SHA-256, pins the three
record/evidence digests, and calls `pinned_admit_record()` exactly as 2.1.26
does for 1.0.1. The consumer API is unchanged; only the versioned bytes, the
fresh evidence and the recorded wrapper limitation are new. 1.0.1 remains
installed and is never accepted by 2.1.27.
