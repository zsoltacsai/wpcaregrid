# Production confinement consumer admission 1.0.3 (source only)

Successor of [`../1.0.2`](../1.0.2/README.md), which stays byte-identical. It admits one production measurement on
kernel `7.0.0-48-generic` for helper 2.1.43. The 1.0.2 record, evidence, window and kernel are refused.

## Evidence

Measured on 2026-12-21, 23:48:13 to 23:51:41 UTC, by the reviewed tool `deploy/php-fpm-confinement/measurement/1.0.0`
with the unchanged 1.0.31 collector (source `a54589b3fb11396fe997d7b3a7ff1dda66ca6030`).

| Item | Value |
|---|---|
| Evidence canonical digest | `1a924e1ac861cd38c66315a3fed137a3279b68a97dfbcb0fbbf4b60f48ae4428` |
| Run id | `751058c36e2965e70b6c010db40022261a0f8e2f0ed7ed470091d4c0a697e455` |
| Bundle manifest | `cd579c7b7e5416ef858c8159271e2de3e150ac85d3046feceac73e8b415d6dc1` |
| Bundle archive | `4ef63839688a22d3120cc0a04cdfc33b33ea99fb9a6140246b80131b7a9f1595` |
| Host | `stg1.wpcaregrid.com`, `x86_64`, boot `fe0cff89-1bf4-4002-b94c-77897d1ad3a1` |
| Window | `2026-12-21T23:48:13Z` to `2027-06-21T23:59:59Z` |

Unchanged since 1.0.2: package 1.0.31, service source 1.0.30, loaded AppArmor profiles, AF_NETLINK filter, database
policy and identities, row classes and machine-id algorithm. The probe binary digest differs: it is compiled on the host
for each run, from the same pinned source.

The bundle is not in the repository. It holds the rows, the tool summary (no failure, no restore problem, no lost audit
record) and the host identity recorded in the measured boot. `PINS.json` binds every part.

## Differences from 1.0.2

- **Approval.** `authorization` is an exact approval: it names the evidence digest, bundle, run, kernel, host and window,
  and `load_pins()` refuses pins that differ from it. It does not approve an installation, a reboot or a release.
- **No exit-2 record.** The special wrapper record of the 2026-12-03 run is replaced by checks of the tool summary.
- **Host identity** is part of the bundle; there is no separate receipt.

The consumer API (`pinned_admit_record()`) and the live host checks are unchanged.

## Commands

Offline, with the two packages taken from the measured source commit:

```sh
python3 -I -B admission.py verify --evidence-dir BUNDLE --package 1.0.31 --service-package 1.0.30
```

On the host, read-only, on kernel -48:

```sh
python3 -I -B admission.py check --record /etc/wpcaregrid-deploy/production-confinement-admission-1.0.3.json \
  --host-check --package /usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31
```

A refusal prints `ADMISSION_REFUSED=<stable-code>` and exits non-zero.
