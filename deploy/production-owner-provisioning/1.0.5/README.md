# Owner invitation companion 1.0.5 — preparation, not host acceptance

This versioned root-console companion adds one explicit confined command alongside
immutable installed helper 2.1.38. It does not patch the helper or expand its generic
command catalogue. Its own exact source must be independently reviewed before use.

It SHA-256-verifies a root-owned versioned loader adapter before loading it. The
adapter derives from helper 2.1.38, exposes only `load_owner_profile()`, requires the
root console itself, and verifies the unchanged installed entrypoint, its complete
module chain and enabled policy. It has no dispatch/main API and never changes argv. Existing
admission, root-console, preflight, runtime, successful deployment receipt, deployment
lock, current-release and confinement checks precede the owner operation.

The sole argument is the deployed application SHA. The PHP command is compiled into
this companion; the email comes only from the production_owner configuration. It
runs as www-data with the existing setpriv/seccomp/capability-drop/AppArmor deploy
profile. It refuses verified existing owners, foreign roles and customer identities.
The tested application command creates only a private invitation, without mail queueing.
No password, caller PHP, shell, email argument, remove flag or arbitrary command is accepted.

Output is reserved O_EXCL at `/root/wpcaregrid-owner-invitations/<SHA>.invitation`,
root 0600 under root 0700, before DB mutation. A failure retains that file; do not
remove it or repeat automatically. Inspect account/token state privately and use a
reviewed recovery procedure. No URL or child exception is printed. A PASS proves
invitation creation only, not owner activation, browser login, mail or MFA.

The adapter must be installed root-owned at
`/usr/local/libexec/wpcaregrid-deploy/production/owner-provisioning/1.0.5/loader.py`.
Its exact hash is compiled into the companion.

## Required before running

- Exact application merge SHA CI and both V3 reviews PASS; deploy it normally first.
- Independently review this companion and test the actual confined PHP operation.
- Keep HTTP marketing_only while preparing the invitation. Configure the private
  owner email and measured DB UUID pin and re-pin the environment/policy through
  the reviewed procedure. Only the fixed CLI process temporarily selects the owner
  profile in memory; no FPM/config file is changed. Public owner activation remains
  a separate pending operation. The companion still prepares invitations in marketing_only; helper34 separately verifies the explicitly enabled owner runtime.
- Keep workers/scheduler and high-risk feature flags fenced. No IP restriction.
- Stage a root-owned reviewed copy and run `env -i python3 -I provision.py <SHA>`
  from the required root console scope. Never run from deploy-owned source as root.
- Transfer the invitation privately; owner sets their own password using activation.
- Verify activation/replay/login/logout/reset and origin/marketing behavior.

No host operation has been run for this companion. In particular AppArmor acceptance
and actual DB effects remain pending; syntax/unit checks do not replace them.

This successor binds helper34 so a sealed launch receipt can be rechecked after
normal session/cache writes. The old companion1.0.0 remains byte-identical.

Helper35 also retains the existing vendor bridge byte format during handover.
