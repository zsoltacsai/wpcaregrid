# Production helper 2.1.44: kernel 7.0.0-56

**Status 2027-01-02: installed and enabled on kernel 7.0.0-56 since 08:48 UTC; first release `ce045b75` the same day, at the first try.** The steps below are the
record of the switch. Run every helper step in a real root login session (a boot unit is refused
with `confinement_helper_not_root_console_session`) and with `umask 022`. Successor of
[2.1.43](PRODUCTION_HELPER_INSTALL_2_1_43.md), which stays byte-identical. Background and phases:
[design](PRODUCTION_HELPER_2_1_44_DESIGN.md).

## What changed

- Admission [1.0.4](../deploy/php-fpm-confinement/production-admission/1.0.4/README.md) instead of 1.0.3: kernel
  `7.0.0-56-generic`, window to 2027-07-02, exact Owner approval.
- One more exact predecessor: the live release built by 2.1.43 (table below).
- Version strings and install paths.

Operations, policy keys, review policy V3.2, vendor generations, database gates and bootstrap are unchanged. The v2 vendor
bridge keeps the text `helper 2.1.42`: its bytes are a frozen format, and live releases are compared with it.

## Live predecessor

| Item | Value |
|---|---|
| Application | `06e2525810dbae271c2b4f3a8bb5dc26f68dd1fd` |
| Artifact | `bbf714268d81f253d1c3164023f5feb51b3dd0fa42f9a6281b5d37643b587c5e` |
| Receipt | `724f14ff116330e9b56c6865c0846a11c65168e4c1cf35464b44f2eb6ed65cce` |

**If 2.1.43 releases anything before the first 2.1.44 release, these pins are wrong and 2.1.44 refuses the live release**
(`release_manifest_identity_invalid`), also when 2.1.44 is already enabled. Then measure the new values, update the chain
and review it again. Confirm all three values on the host before the install.

## Installation (separate Owner GO for each step)

1. **Disabled install, on -48.** Install the 1.0.4 record as root:root 0644, and helper 2.1.44 with `enabled=false`,
   following the
   [disabled-first procedure](PRODUCTION_HELPER_INSTALL_2_1_41.md#install-procedure-disabled-first-separate-owner-go)
   (steps 2 to 5) with 2.1.43 as predecessor. The Phase B policy is disabled only for the installer run and then restored
   byte for byte; 2.1.43 cannot release in between.
2. **One boot into -56** with `grub-reboot`. Check first that the kernel, its initrd, modules and boot entry still exist. The saved default stays -48.
3. **Enable and preflight.** Build the enabled policy from the measured 2.1.43 policy and take exactly **seven** values
   from the disabled 2.1.44 policy: `entrypoint_sha256`, `backend_sha256`, `transaction_module_sha256`,
   `environment_contract_sha256`, `helper_artifact_sha256`, `admission_module_sha256` and `admission_pins_sha256`.
   With fewer, preflight stops with `production_artifact_identity_mismatch`. Every other key stays equal. Keep the
   disabled copy. Close the jobs fence, publish the policy, run `production_deploy_controller_2_1_44.py preflight`, open the fence only on PASS.
4. **Only then** set the saved GRUB default to -56.

### If preflight does not pass

The workers and the scheduler stay stopped while the fence is closed, so do not leave the host in this state.

1. Record the reason. The controller shows codes that contain a colon, such as
   `confinement_admission_refused:host_kernel_mismatch`, only as `helper_refused`; run the 2.1.44 entrypoint's `preflight`
   directly to see the real code.
2. Restore the disabled 2.1.44 policy. Do not change a policy or a pin to get past a refusal.
3. Reboot; the host returns to -48. Check that the fence is still closed.
4. Run the 2.1.43 preflight. It cannot pass on -56, so it has to run here.
5. Open the fence only on PASS, then confirm the workers and the scheduler.

## Way back and first release

- Until step 4 any reboot returns to -48. There 2.1.43 can release until 2027-06-21 23:59:59 UTC, but such a release makes
  the predecessor pins above stale.
- Between step 4 and the first 2.1.44 release a plain reboot stays on -56, where 2.1.43 refuses. To go back then: close the
  fence, restore the disabled 2.1.44 policy, set the saved default to -48, reboot, run the 2.1.43 preflight, and open the
  fence only on PASS.
- -48 stays installed and on hold until the first release by 2.1.44; then
  `apt-mark unhold linux-image-7.0.0-48-generic linux-modules-7.0.0-48-generic`.
- After the first release by 2.1.44 only 2.1.44 can reconcile the live release. The same holds once a first attempt has
  published its candidate: only 2.1.44 can resume it.
- If a release changes the non-dev packages in `composer.lock`, install its vendor generation first
  ([runbook](PRODUCTION_VENDOR_GENERATIONS_RUNBOOK.md)); otherwise the release stops with `vendor_generation_missing`
  before activation. Keep the old generation, the live release is still checked against it.

## Pins

| Item | SHA-256 |
|---|---|
| entrypoint | `3e2e5cb06fb1c8cca74fe397aa61362aca72ab26a298a49ff0f35b97cb5cdb34` |
| backend | `813dce100df2916d5ed08bba1c8108ff8022998cd59676ddf3385f844f776825` |
| transaction module | `a2db5277112c8cb35792a32379e90c1abd5e63b05bcddf73a1d29d1b830783bc` |
| environment contract | `42f9647a18f2c9c3c36f48dd880e4228d1deca06f1fd9fc00c43e429070899a0` |
| release review policy | `59ec5f10f4bc22005f45dc81cb34d2572e5504aab04db2296506df90d16de2b9` |
| helper artifact | `7f9e7729478bee9e1b0ef1955074b13990077ced4e65fba78739d8d4a1326158` |
| controller | `d4110ced447022d1c9bb9687642b688899809bb8ed95e59c3ac346c97dcd9f68` |
| root installer | `d7310f490603e663cc395582e8ae0e298c22e19b62f0616d8769295beac4e56e` |
| admission module | `2317ea68cfd6579e2d5a8250470f8d9ab32a0ab21212cb7014c8c446ec7aaa73` |
| admission pins | `af7e81b18e73571dc84332d1a42607350229e59b8f4f29a9d9bcab1c7e95abb5` |
| admission record file | `acccd30f4b08dab01c7b4649bad4e11abf2399b423142e9103c09b223d62c467` |
| admission record | `5492207ddd6df8daa0022a52efadd81b12c822a0730067feb6ee8be8fe003adc` |
| authorization | `3f65e48fe8dd52517e3742813fcefea3ade4f823554ce527cd59fb1e321d3f66` |

## Local checks

```sh
for suite in scripts/tests/production-helper-2-1-44-*-test.py scripts/tests/production-confinement-admission-1-0-4-test.py; do
    python3 -B "$suite" || exit 1
done
```
