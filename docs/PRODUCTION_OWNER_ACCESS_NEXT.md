# First production owner access

Preparation only. Production remains on the deployed `ed4159dd` marketing-only release until a reviewed successor is deployed.

## Readiness and scope

| Surface | Current evidence | First activation |
| --- | --- | --- |
| Marketing | Live production acceptance completed | Keep public |
| Owner authentication | Separate guard, verified owner role, one pinned email, session rotation, throttling and CSRF | Enable with production identity gate |
| Owner dashboard | Local stored metrics; navigation restricted | Read only |
| Owner business mutations | Existing routes require permissions | Remain closed (since PR 3 only operator management can be opened by name, `PRODUCTION_OWNER_MUTATIONS=operators_manage`; see PRODUCTION_OPERATOR_CONSOLE.md) |
| Operator and customer access | Existing independent guards and activation flows | Remain closed |
| Connector, billing, backup operations | Separate operational acceptance needed | Remain closed |
| Workers and scheduler | Production workers stopped, scheduler masked | Keep fenced |
| MFA | Implemented in source (docs/STAFF_MFA.md), not deployed | Mandatory TOTP; no IP restriction by Owner decision |
| Email delivery | Production delivery not verified | Initial invitation captured privately, no queued mail |

## Release configuration

Use `MARKETING_RELEASE_PROFILE=production_owner`, enforced mode and explicit
`PRODUCTION_OWNER_ACCESS_ENABLED=true`. Supply the designated owner email privately
through `PRODUCTION_OWNER_EMAIL`, and the measured production database UUID digest
through `PRODUCTION_OWNER_DB_UUID_SHA256`. Never commit the actual email, token or
credentials. There is no source-IP setting or allowlist.

The gate requires the exact HTTPS production host, production environment, database
identity and secure database-backed session cookies. Only the owner dashboard and
authentication endpoints open. Activation and reset links carry their one-time token
in a URL fragment; browser code removes the fragment before mounting analytics and
submits it in the POST body. Legacy token-path endpoints stay closed in this profile.

## Remaining deployment steps

1. Complete exact-source CI and independent release reviews; deploy the reviewed
   successor through the confined deployment path with restore and rollback proof.
2. Add a reviewed confined provisioning operation for `owner:user --link-only`.
   The installed helper command catalogue does not currently authorize that command;
   do not bypass it with arbitrary root PHP or direct SQL account creation.
3. Capture the invitation into a root-only file without logging its output. Provision
   only the privately designated email, without a customer association. The account
   starts unverified and the existing single-use activation sets its password.
4. Verify activation, token replay refusal, login/logout, session rotation, reset,
   wrong-role denial and dashboard access. Keep business mutations and background
   consumers fenced. Confirm marketing remains public and origin restrictions hold.
5. Publish the acceptance receipt only after actual runtime checks. A source test PASS
   does not establish a live owner account or email delivery.

Rollback must restore the reviewed marketing-only configuration and its policy pins;
retain deployment journals and account audit evidence. Never reset journals to retry.

## Owner surfaces (separately switchable)

`PRODUCTION_OWNER_SURFACES` (comma separated, `App\Release\ProductionOwnerSurfaces`) names the owner read surfaces the
`production_owner` profile opens. Sign-in, MFA, logout and password-reset paths are always part of the profile and
are not surfaces.

| Name | Opens (GET/HEAD only) |
| --- | --- |
| `dashboard` | `/owner` (default when the variable is absent) |
| `customers_read` | `/owner/customers`, `/owner/customers/{uuid}` |
| `websites_read` | `/owner/websites`, `/owner/websites/{uuid}` |
| `operators_read` | `/owner/operators`, `/owner/operators/{id}` |

Rules: an unknown or misspelled name opens nothing; an empty value opens only the sign-in paths; no surface opens a
POST/PUT/DELETE, a sibling path (`/permissions`, `/internal-plans`, `/connector-package`) or anything that calls out.
Opening one more surface is a configuration change and an explicit decision, not a code change. The operator console
is not a surface here: it has its own gate and identity pin ([PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md)). The release that adds this variable changes no default:
without it the profile behaves as before (dashboard only).
