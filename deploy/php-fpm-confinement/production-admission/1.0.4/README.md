# Production confinement consumer admission 1.0.4 (source only)

Successor of [`../1.0.3`](../1.0.3/README.md), which stays byte-identical. It admits one production measurement on
kernel `7.0.0-56-generic` for helper 2.1.44. The 1.0.3 record, evidence, window and kernel are refused.

## Evidence

Measured on 2027-01-02, 08:19:10 to 08:22:44 UTC, by the reviewed tool `deploy/php-fpm-confinement/measurement/1.0.1`
with the unchanged 1.0.31 collector (source `a54589b3fb11396fe997d7b3a7ff1dda66ca6030`).

| Item | Value |
|---|---|
| Evidence canonical digest | `15ca02053792468311eac2cda5043b5a664a102f4648dc5ef6bc412437008d1a` |
| Run id | `a0ecf9f37c006061e163d8aae4afa63f05e5e3628d56ffa822ba7c001b7424ec` |
| Bundle manifest | `8b656a102fa305037420fd13c826063d20d59803e6ce7233a2025991b52beaa4` |
| Bundle archive | `fdd5b0890b3e575e2691616b4c280b86089c7c1842677e32d72bceb581adfe20` |
| Host | `stg1.wpcaregrid.com`, `x86_64`, boot `43fe0235-9dc6-446c-b214-6c110d6827a7` |
| Window | `2027-01-02T08:19:10Z` to `2027-07-02T23:59:59Z` |

Unchanged since 1.0.3: package 1.0.31, service source 1.0.30, loaded AppArmor profiles, AF_NETLINK filter, compiled probe,
database policy and identities, row classes and machine-id algorithm.

The bundle is not in the repository. It holds the rows, the tool summary (no failure, no restore problem, no lost audit
record) and the host identity recorded in the measured boot. `PINS.json` binds every part.

## Differences from 1.0.3

Only the evidence, kernel, run, window, Owner approval and the version of the measurement tool (1.0.1, whose `measure.py`
is byte-identical to 1.0.0). The checks are the same code.

## Commands

Offline, with the two packages taken from the measured source commit:

```sh
python3 -I -B admission.py verify --evidence-dir BUNDLE --package 1.0.31 --service-package 1.0.30
```

On the host, read-only, on kernel -56:

```sh
python3 -I -B admission.py check --record /etc/wpcaregrid-deploy/production-confinement-admission-1.0.4.json \
  --host-check --package /usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31
```

A refusal prints `ADMISSION_REFUSED=<stable-code>` and exits non-zero.
