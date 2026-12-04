# Production confinement consumer admission — 1.0.0 (source only)

This is a versioned, read-only **consumer admission** artifact for the reviewed
production composite result. It answers one question:

> Is this exact measured production proof, on this exact measured host, under
> the recorded Owner activation authority, sufficient for a versioned helper
> consumer to accept an enabled production confinement policy?

It is not the collector, not a helper, not an installer, not a route/DB/jobs
change, and not an authorization to run anything on the host.

## What it binds (all exact, all fail-closed)

| Dimension | Bound value |
| --- | --- |
| Evidence canonical digest | `04be06a291fca8d32af284044bbfd0741677b65771c36aaebcbbc5172148cd40` |
| Evidence bundle manifest | `b414a7704e68b413fd6e01d37ecfbceee764edcdd732f2590ce57e4829e96a37` |
| Evidence run | `7132f509d77c5db153747ea96d9091c7505a86c5610086b1d9bddc4d6a8d33ad` |
| Measurement source | `2e4f4ab772d06e5d3b2c6a02d8166a21a441a2ae` (measurement subject, **not** a claim about this artifact) |
| Confinement package | `1.0.31`, tree `399c1f480b6f1bf5320801b2cb30834bc0218406`, `SHA256SUMS` `1d4839bf860e5786f9a9a3dc5f4a54868547837695d5e8f1c83a5183ccc3bff3` |
| Source inventory | `92b2e2a780796c4eb1a01f7a6857155f6abc5d73392bc58c13dd18fbbde976fa` (42 files) |
| AppArmor profile subset | `5c1917707527ff78c5716b2d2a47e3891d9af16a118ea43e00f8cc2494c16ac3` |
| Service source | `1.0.30`, tree `9ea566b67376f75da68ff389cb258f7c5ff6fc24`, four exact service files |
| AF_NETLINK filter | `226723913d4478b42e35c55f7928517eceb8f02cbcdd248e5c4ff03f63d7c78d`, 88 bytes, 11 instructions |
| DB anchor | `/etc/wpcaregrid-deploy/composite-db-policy.json`, `a2e22746ea84ad44f3ad2d20efa623331691c6721fee92a4dae902f65c23728f`, `PRODUCTION` scope, exact provenance |
| Host | `stg1.wpcaregrid.com`, machine-id SHA-256 `23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310`, `x86_64`, kernel `7.0.0-43-generic` |
| Activation window | `2026-12-03T07:00:00Z` … `2027-01-31T23:59:59Z` |
| Admission record file | `3f8992e5b581202540692495cd53852301a672a4d6edaaab556cff8056e92434` |
| Admission record digest | `dd5d3d749c0319b6e1ac536c81755c6bd9033852bc7c735ebd518235ff03efe7` |

The record is deterministic: rebuilding it from the same evidence, pins and
authorization produces byte-identical output. There is no timestamp generated
at build time.

## Owner authorization — what is and is not recorded

`PINS.json` records the forwarded Owner instruction as:

```text
"User explicitly authorizes production start (latest 'Folytasd...minden áron...production elinduljon'),
prior all allowed no questions, continue autonomously."
```

with `kind: general_activation_authority`, `owner_acceptance: true` and
`exact_digest_approval: false`. It is marked `quote_is_verbatim: false` because
the implementation instruction summarises the Owner's Hungarian message; it is
not a verbatim ledger record. **No human exact-digest approval is claimed or
fabricated.** The exact evidence digest is bound technically by this artifact,
not asserted as a separate human statement.

`docs/RELEASE_REVIEW_POLICY.md` requires an Owner-only decision for production
deployment and privileged helper installation, and states that an agent PASS
never authorises those. That Owner decision is recorded here as general
activation authority. The policy does not require a separate human
exact-evidence-digest signature; the final approval package is the exact
`ADMISSION.json` + the approved policy template in
`docs/PRODUCTION_CONFINEMENT_ACTIVATION_1_0_0.md`.

## Why this is a versioned successor, not an edit to 1.0.31

`composite.consumer_admission()` in package 1.0.31 requires both
`contract.deployment_consumption_enabled is True` and a non-null
`result.owner_acceptance`. The measured production `result.json` predates any
Owner acceptance and must stay `deployment_consumption_enabled: false`,
`owner_acceptance: null`, `live_acceptance: NOT_RUN`. Setting either field in a
copy of the result, or editing the 1.0.31 contract, would mutate the proof and
invalidate its canonical digest. This artifact therefore reuses the reviewed
`verify_candidate()` and `dbanchor.production()` implementations unchanged and
adds a separate, exact-pinned Owner-authorization record. That is the minimal
versioned successor, not a relabelled old result.

## What it does not do

* It does not modify `deploy/php-fpm-confinement/1.0.31`, its contract, its
  evidence, `result.json` or any measured row. The original evidence keeps
  `deployment_consumption_enabled: false`, `owner_acceptance: null` and
  `live_acceptance: NOT_RUN`.
* It does not rebind the old proof to this artifact or to a later source head.
  The measurement source is recorded only as the subject that produced the
  measured package bytes. This artifact's own bytes are pinned separately.
* It does not change helper 2.1.21, the helper's `CONFINEMENT_CONSUMPTION`
  constant, the installed policy, the DB, the route, the workers, the services
  or the host.
* It does not claim a live acceptance. `live_acceptance` remains `NOT_RUN` in
  the evidence; the admission record is a consumption decision, not a
  re-run of the collector.

## Commands

Run from a root-owned copy of this directory. `python3 -I` is recommended for
configuration isolation; the module itself adds only the pinned package's
`acceptance/` directory to `sys.path` after verifying every package byte.

```sh
set -euo pipefail
BUNDLE=/tmp/opencode/wpcg-evidence-2e4f4ab7
PKG=/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31
SERVICE_PKG=/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.30
HERE=/usr/local/libexec/wpcg-production-admission/1.0.0

(cd "$HERE" && sha256sum -c --strict SHA256SUMS)

# 1. Offline re-verification of evidence + package + service source.
python3 -I -B "$HERE/admission.py" verify \
  --evidence-dir "$BUNDLE" --package "$PKG" --service-package "$SERVICE_PKG"

# 2. Deterministic rebuild (must equal the committed ADMISSION.json).
python3 -I -B "$HERE/admission.py" build \
  --evidence-dir "$BUNDLE" --package "$PKG" --service-package "$SERVICE_PKG" \
  --out /root/wpcg-admission-rebuild.json
cmp /root/wpcg-admission-rebuild.json "$HERE/ADMISSION.json"

# 3. Host-gated check of the installed record (root, exact host and window).
python3 -I -B "$HERE/admission.py" check \
  --record /etc/wpcaregrid-deploy/production-confinement-admission-1.0.0.json \
  --evidence-dir "$BUNDLE" --package "$PKG" --service-package "$SERVICE_PKG" --host-check

# 4. Consumer API (what a versioned helper calls).
python3 -I -B -c 'import sys; sys.path.insert(0, "'"$HERE"'"); import admission; print(admission.admit_record())'
```

A refusal prints `ADMISSION_REFUSED=<stable-code>` and exits non-zero.

## Consumer contract

A versioned helper must call the pinned consumer:

```python
from pathlib import Path
import confinement_admission as admission

PINS = admission.load_pins(Path(__file__).with_name("confinement_admission_pins.json"))
consumption = admission.pinned_admit_record(
    "/etc/wpcaregrid-deploy/production-confinement-admission-1.0.0.json",
    expected_file_sha256="3f8992e5b581202540692495cd53852301a672a4d6edaaab556cff8056e92434",
    expected_record_sha256="dd5d3d749c0319b6e1ac536c81755c6bd9033852bc7c735ebd518235ff03efe7",
    expected_evidence_sha256="04be06a291fca8d32af284044bbfd0741677b65771c36aaebcbbc5172148cd40",
    package_dir="/usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31",
    pins=PINS,
)
```

`pinned_admit_record` requires the record file to be root:root `0644`, one
regular link, on a root-owned non-writable, non-symlinked parent chain; it
re-hashes the file, re-checks the exact record digest and every pin, re-checks
the activation window, re-checks the host machine-id/arch/kernel/hostname and
re-reads the DB policy anchor through the pinned 1.0.31
`dbanchor.production()` implementation. It returns only
`record["consumption"]`. It never returns `True` from a constant, environment
variable or policy field, and a caller cannot weaken the three compiled digests.

**Helper 2.1.21 still refuses every enabled policy** with
`confinement_consumption_not_approved` because its
`CONFINEMENT_CONSUMPTION_APPROVED` is compiled `False`. That is intentional:
the next versioned helper (2.1.22) must replace that constant gate with
`admission.admit_record()` and pin this record's exact digest. The exact
successor change and the rest of the root sequence are in
[`docs/PRODUCTION_CONFINEMENT_ACTIVATION_1_0_0.md`](../../../docs/PRODUCTION_CONFINEMENT_ACTIVATION_1_0_0.md).
