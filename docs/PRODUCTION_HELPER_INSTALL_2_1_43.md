# Production helper 2.1.43: kernel 7.0.0-48

**Status 2026-12-22: installed and enabled on kernel 7.0.0-48 since 07:55 UTC; first release `0efac36b` at 08:23 UTC, so there is
no way back to 2.1.42.** The steps below are the record of the switch. Run every helper step in a real root login session
(a boot unit is refused with `confinement_helper_not_root_console_session`) and with `umask 022`. Successor of
[2.1.42](PRODUCTION_HELPER_INSTALL_2_1_42.md), which stays byte-identical. Background and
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

**If 2.1.42 releases anything before the first 2.1.43 release, these pins are wrong and 2.1.43 refuses the live release**
(`release_manifest_identity_invalid`), also when 2.1.43 is already enabled. Then measure the new values, update the chain
and review it again. Confirm all three values on the host before the install.

## Installation (separate Owner GO for each step)

1. **Disabled install, on -44.** Install the 1.0.3 record as root:root 0644, and helper 2.1.43 with `enabled=false`,
   following the
   [disabled-first procedure](PRODUCTION_HELPER_INSTALL_2_1_41.md#install-procedure-disabled-first-separate-owner-go)
   (steps 2 to 5) with 2.1.42 as predecessor. The Phase B policy is disabled only for the installer run and then restored
   byte for byte; 2.1.42 cannot release in between.
2. **One boot into -48** with `grub-reboot`. The saved default stays -44.
3. **Enable and preflight.** Build the enabled policy from the measured 2.1.42 policy and take exactly **seven** values
   from the disabled 2.1.43 policy: `entrypoint_sha256`, `backend_sha256`, `transaction_module_sha256`,
   `environment_contract_sha256`, `helper_artifact_sha256`, `admission_module_sha256` and `admission_pins_sha256`.
   The older procedures name only the first five, because 2.1.41 and 2.1.42 shared admission 1.0.2; with five, preflight
   stops with `production_artifact_identity_mismatch`. Every other key stays equal. Keep the disabled copy. Close the
   jobs fence, publish the policy, run `production_deploy_controller_2_1_43.py preflight`, open the fence only on PASS.
4. **Only then** set the saved GRUB default to -48.

### If preflight does not pass

The workers and the scheduler stay stopped while the fence is closed, so do not leave the host in this state.

1. Record the reason. The controller shows codes that contain a colon, such as
   `confinement_admission_refused:host_kernel_mismatch`, only as `helper_refused`; run the 2.1.43 entrypoint's `preflight`
   directly to see the real code.
2. Restore the disabled 2.1.43 policy. Do not change a policy or a pin to get past a refusal.
3. Reboot; the host returns to -44. Check that the fence is still closed.
4. Run the 2.1.42 preflight. It cannot pass on -48, so it has to run here.
5. Open the fence only on PASS, then confirm the workers and the scheduler.

## Way back and first release

- Until step 4 any reboot returns to -44. There 2.1.42 can release until 2027-01-31 23:59:59 UTC, but such a release makes
  the predecessor pins above stale.
- After the first release by 2.1.43 only 2.1.43 can reconcile the live release. The same holds once a first attempt has
  published its candidate: only 2.1.43 can resume it.
- If the first release changes `composer.lock`, install its vendor generation first
  ([runbook](PRODUCTION_VENDOR_GENERATIONS_RUNBOOK.md)); otherwise the release stops with `vendor_generation_missing`
  before activation. Keep the old generation, the live release is still checked against it.

## Pins

| Item | SHA-256 |
|---|---|
| entrypoint | `8647edd5902a4fa4e3e27d3d09768aba714cc92d2043c1b991ab4074ea646dc3` |
| backend | `a40a0e9aa46351f09fd323d415b5ad0afc6625c1b4cd699f3077527211532db2` |
| transaction module | `7e28d76c71ccc998e4fa1cf74eba489b666a682137d6b2d52b1bba43f23b14c9` |
| environment contract | `33f55267a3265d0a317a79d8ef114457de94057a87e7eea88f4d6a143ef02f48` |
| release review policy | `59ec5f10f4bc22005f45dc81cb34d2572e5504aab04db2296506df90d16de2b9` |
| helper artifact | `374a8348cee61f5bcd18ff97c5e42dffe094d76db7c1013bf868974e2584e08e` |
| controller | `6a5114ec01791b18b3b648f0c44d8666694277db7205b6faaac4430266a268ed` |
| root installer | `3f110bcbb66e256da84cce9c1222133dd45806f951edbfc8f4834448adca48de` |
| admission module | `d9ca25640f601277a67ba5cf3a7be95c4082c0907bdf8a6e6272bf33f23f969c` |
| admission pins | `d4d2205af8ba39afa016168fe0ab1959753bde01256177f75e2e982d36eceb71` |
| admission record file | `0301d78c5405c7c03803f06ee2566dc0458ee41cbce0516a9a5588dabe74297d` |
| admission record | `c112ee4815ff3c2037a0d1e3bfadefa979434faea6580240741719a6526bb1d6` |
| authorization | `a172cac214ec3b9c447631ee43af8f4bcbdf58d6803767404111c10447f7854a` |

## Local checks

```sh
for suite in scripts/tests/production-helper-2-1-43-*-test.py scripts/tests/production-confinement-admission-1-0-3-test.py; do
    python3 -B "$suite" || exit 1
done
```
