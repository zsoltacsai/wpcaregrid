# Production deployed — ed4159dd

Actual public route opening: 2026-12-04T04:58:28.771985+00:00. Public landing:
https://wpcaregrid.com/en/ ; health: https://wpcaregrid.com/up .

The exact application `ed4159dde1106ba725d90eb6a4887c77ccbf7a2b` is active
on stg1.wpcaregrid.com through the production current symlink. Helper2.1.33
returned release_accepted/PASS; bootstrap and database journals are COMPLETE.
Tooling source941ccfe1 passed all42 CI checks, including the corrected
WordPress6.8 connector matrix. This record changes documentation only.

## Actual acceptance

- 107 tables,76 migrations,6 triggers; all six approved trigger definers exact.
- Two actual post-migration isolated restores matched schema, ledger and data;
  cleanup verified. The final normal bootstrap post-mutation restore also passed.
- Durable definer locked, SUPER absent, zero elevated sessions; app grants unchanged.
- Nginx/FPM and both MySQL units active; nginx and FPM AppArmor enforce.
- BPF bytes unchanged, same inode655656; admission1.0.2 host check PASS.
- External root301 points exactly to https://wpcaregrid.com/en/ ; landing200
  and /up200, TLS verification0; both referenced build assets200.
- IP-origin404, /login404, arbitrary PHP404;8443 remains loopback-only and
  the external connection fails as expected.

## First-launch scope

The deployed application remains `marketing_only` / `enforced`. Production
workers are STOPPED/autostart=false and scheduler timer/service masked/inactive.
Security remediation, operator full-admin, backup restore, live Stripe and
platform updates remain disabled. This is a genuine production deployment
and public marketing launch, not activation of customer/admin/background or
live-payment workflows. No customer data or account was created for acceptance.

## Provenance and recovery history

The original failed journals were preserved in the recovery receipts. The
verified recovery path matched the target to its last durable migration
checkpoint, restored both isolated copies, and cleaned the stand-in before
advancing state. It did not rerun target DDL, reset a cursor/context, or replace
the original pre-migration backup identity. The previous failure reason remains
in journal evidence alongside the new recovery proof.

The immutable application archive retains its helper2.1.30 embedded manifest;
helper2.1.33 admits only that explicitly compiled exact predecessor archive.
The generated per-release autoload bridge now has the exact2.1.33 version
comment; shared vendor and application file inventory are unchanged.

Public route opening used only the already-allowlisted nginx vhost path.
Both unconfined and confined nginx syntax checks passed before reload.
Early route attempts rolled back: root is a301 locale redirect, and reload
requires a bounded worker-readiness wait. Final attempt verified the exact
redirect target,200 landing/health and404 protected/origin paths. No AppArmor
policy, certificate permissions, route include, worker or scheduler was widened.

Deployment receipt SHA256:
`dc15cfe7071e6abfa1382f6e26054b412a2119dfc21f8bb6ec158a63085d0393`

Root receipts: `/root/wpcg-launch-2133/FINAL-ACCEPTANCE.json`,
`/root/wpcg-launch-2133/route-open-attempt3/receipt.json`.
Non-secret machine-readable evidence: [production-launch-ed4159dd.json](release-evidence/production-launch-ed4159dd.json).
No env values, credential hashes or signing private keys are included.
