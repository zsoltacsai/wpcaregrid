# Production confinement consumer admission — 1.0.1 (source only)

1.0.1 is the immutable successor of
[`../1.0.0`](../1.0.0/README.md). It changes exactly one measured-host rule and
keeps the reviewed evidence, authorization, package/service/filter/DB pins and
activation window byte-for-byte identical.

## The defect 1.0.0 fixed here

The production measurement recorded

```text
sha256(raw bytes of /etc/machine-id) = 23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310
```

where the raw file is the 32 hexadecimal characters **plus the trailing
newline**. 1.0.0 called `read_text().strip()` and hashed only the 32
characters, so `check --host-check` always refused the measured host with
`host_machine_id_mismatch`.

1.0.1 declares the algorithm in the pin and in the record:

```json
"machine_id_hash_algorithm": "sha256-raw-bytes"
```

`admission.verify_machine_id()` hashes the file bytes exactly as read. It never
strips, trims, lowercases or re-encodes them first. There is **no alternate
accept**: a pin computed from the stripped id, or from any other normalisation,
is refused with `host_machine_id_mismatch`. The form check (`32 lowercase hex`
plus at most one trailing newline) is separate from the hash and does not
change the hashed bytes.

## What stays exact

| Dimension | Value |
| --- | --- |
| Evidence canonical digest | `04be06a291fca8d32af284044bbfd0741677b65771c36aaebcbbc5172148cd40` |
| Evidence bundle manifest | `b414a7704e68b413fd6e01d37ecfbceee764edcdd732f2590ce57e4829e96a37` |
| Confinement package | `1.0.31`, tree `399c1f480b6f1bf5320801b2cb30834bc0218406` |
| Service source | `1.0.30`, tree `9ea566b67376f75da68ff389cb258f7c5ff6fc24` |
| AF_NETLINK filter | `226723913d4478b42e35c55f7928517eceb8f02cbcdd248e5c4ff03f63d7c78d` |
| DB anchor | `/etc/wpcaregrid-deploy/composite-db-policy.json`, `a2e22746ea84ad44f3ad2d20efa623331691c6721fee92a4dae902f65c23728f` |
| Host | `stg1.wpcaregrid.com`, raw machine-id SHA-256 `23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310`, `x86_64`, kernel `7.0.0-43-generic` |
| Activation window | `2026-12-03T07:00:00Z` … `2027-01-31T23:59:59Z` |
| Authorization digest | `7442a7e4f9f99e76cb1b8b89cd68563ec75aa46f02ae0bbeca2aa3446b957933` |

The 1.0.0 package, its record and its evidence bundle are **not modified**. The
new record lives at
`/etc/wpcaregrid-deploy/production-confinement-admission-1.0.1.json` so the
installed 1.0.0 record can remain in place for audit and rollback.

## Commands

```sh
set -euo pipefail
HERE=/usr/local/libexec/wpcg-production-admission/1.0.1
(cd "$HERE" && sha256sum -c --strict SHA256SUMS)
python3 -I -B "$HERE/admission.py" check \
  --record /etc/wpcaregrid-deploy/production-confinement-admission-1.0.1.json \
  --host-check \
  --package /usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31 \
  --service-package /usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.30
```

A refusal prints `ADMISSION_REFUSED=<stable-code>` and exits non-zero.

## Consumer contract

Helper 2.1.23 pins this module and `PINS.json` by SHA-256, pins the three
record/evidence digests, and calls `pinned_admit_record()` exactly as 2.1.22
does for 1.0.0. The consumer API is unchanged; only the versioned bytes and the
machine-id algorithm are new.
