# Production helper 2.1.43: kernel 7.0.0-48

**Status 2026-12-22: source only. Not installed, not enabled.** Successor of
[2.1.42](PRODUCTION_HELPER_INSTALL_2_1_42.md), which stays byte-identical and enabled until the switch. Background and
phases: [design](PRODUCTION_HELPER_2_1_43_DESIGN.md).

## What changed

- Admission [1.0.3](../deploy/php-fpm-confinement/production-admission/1.0.3/README.md) instead of 1.0.2: kernel
  `7.0.0-48-generic`, window to 2027-06-21, exact Owner approval.
- One more exact predecessor: the live release built by 2.1.42 (table below).
- Version strings and install paths.

Operations, policy keys, review policy V3.2, vendor generations, database gates and bootstrap are unchanged. The v2 vendor
bridge keeps the text `helper 2.1.42`: its bytes are a frozen format, and live releases are compared with it.

## Live predecessor

| Item | Value |
|---|---|
| Application | `80f3059de36c154af69ec90950b6a362700e5d55` |
| Artifact | `aa65e190216f8f22719ef2dd19cac64261573e5e33ca17f6ae8481c018d6ef41` |
| Receipt | `37414a9e618f6d38eb83cb60445173896548ea79347abb255be0d5f3a723cd4f` |

**If 2.1.42 releases anything before 2.1.43 is enabled, these pins are wrong and 2.1.43 refuses the live release.** Then
measure the new values, update the chain and review it again. Confirm all three values on the host before the install.

## Installation (separate Owner GO for each step)

1. On -44: install the 1.0.3 record as root:root 0644, and helper 2.1.43 with `enabled=false`, following the
   [disabled-first procedure](PRODUCTION_HELPER_INSTALL_2_1_41.md#install-procedure-disabled-first-separate-owner-go)
   with 2.1.42 as predecessor. The previous Phase B policy bytes are preserved.
2. Boot -48 once with `grub-reboot`. Enable 2.1.43, close the jobs fence, run the controller preflight, reopen on PASS.
3. Only then set the saved GRUB default to -48.

Until step 3 any reboot returns to -44, where 2.1.42 can release until 2027-01-31 23:59:59 UTC. After the first release
by 2.1.43 only 2.1.43 can reconcile the live release.

## Pins

| Item | SHA-256 |
|---|---|
| entrypoint | `4d7270b5a298392467dc3123a79bd95765e8b1498b8406564aadf27bb0ff5c47` |
| backend | `a40a0e9aa46351f09fd323d415b5ad0afc6625c1b4cd699f3077527211532db2` |
| transaction module | `7e28d76c71ccc998e4fa1cf74eba489b666a682137d6b2d52b1bba43f23b14c9` |
| environment contract | `93a3c5ecad217bc194b2f3889746482320206eb62035057a1d06ed43a119dde0` |
| release review policy | `59ec5f10f4bc22005f45dc81cb34d2572e5504aab04db2296506df90d16de2b9` |
| helper artifact | `f394f317b08868000dfbd40deeb78c6e163497ba2e16f1823eab67415f2760b0` |
| controller | `04b2fc9ee6b2f0250b972145d49c4f18f52d28a403eaec9762877c9a32420cdb` |
| root installer | `4707f2a9ef783a50da01522f78ff6ed6acfd6212314211812040ff012701e512` |
| admission module | `d9ca25640f601277a67ba5cf3a7be95c4082c0907bdf8a6e6272bf33f23f969c` |
| admission pins | `4e80d7b8af6d245ce51da00edcc45d81c104cdad75284afc1375dc736fc8f230` |
| admission record file | `b34d110db76a25fb0134d098d8148624b6119ef02af8a472ce31448d49b85da6` |
| admission record | `b69e7d40b67b33dd49d118529e723e6a47d87e2a5c689bac2f72ca159bd19a85` |
| authorization | `0e25852de556949de38f7bf218d15b9a5a6b18c8b70c087c6c1e549a52bf0e29` |

## Local checks

```sh
for suite in scripts/tests/production-helper-2-1-43-*-test.py scripts/tests/production-confinement-admission-1-0-3-test.py; do
    python3 -B "$suite" || exit 1
done
```
