# Production operator console gate

`App\Release\ProductionOperatorConsole` decides which operator console paths the `production_owner` release profile
lets through to the router. **It is closed by default.** Deploying the code alone changes nothing: every `/operator`
path keeps answering an empty 404 until the Owner switches it on.

The gate does not authorize anyone. It only stops requests before the router. Behind it, everything still applies:
the operator guard, mandatory MFA, the identity pin, per-route permissions (`can:operator.*`), scoped route bindings,
CSRF and the services' own switches.

Related: [OPERATOR_CONSOLE.md](OPERATOR_CONSOLE.md) (the console itself), [STAFF_MFA.md](STAFF_MFA.md),
[PRODUCTION_PILOT.md](PRODUCTION_PILOT.md), [PRODUCTION_OWNER_ACCESS_NEXT.md](PRODUCTION_OWNER_ACCESS_NEXT.md),
`PRODUCTION_HELPER_INSTALL_2_1_40.md` (on the helper branch until PR #542 merges).

## Where it sits

```text
MarketingOnlyReleaseGate (global, before the router and the session)
  └─ production_owner: ProductionOwnerProfile::allowsRequest()
       identity + MFA required + HTTPS + Host wpcaregrid.com + no Forwarded/X-Forwarded-* + no method override
       └─ owner auth paths | owner read surfaces | ProductionPilot | ProductionOperatorConsole   ← this gate
            └─ live database probe (server UUID digest, wpcg_prod_main, port 3308)
```

The console inherits every identity, host, header, override and database check of the owner profile. It is inert on
any other profile: `production_operator_console_enabled` is only true when `production_owner` is eligible at
configuration load, exactly like the pilot.

## Switches

All three are read from the shared `.env` and take effect only after the configuration cache is rebuilt.

| Variable | Default | Meaning |
|---|---|---|
| `PRODUCTION_OPERATOR_CONSOLE_ENABLED` | `false` | Strict boolean (`App\Support\StrictBool`): only `true`, `1`, `on`, `yes` enable it. The release helper 2.1.40 only recognises the exact value `true`; use that. |
| `PRODUCTION_OPERATOR_SURFACES` | empty | Lowercase surface names joined by single commas, no blanks, no empty items, no repeats. Empty: sign-in pages only. |
| `PRODUCTION_OPERATOR_EMAILS` | empty | The operators allowed to use the console, comma separated. Never committed; kept only in the host's `.env`. |

The console opens only when **all** of these hold. Otherwise the **whole** console is closed (every operator path,
sign-in included, answers 404). It is never narrowed to a guessed subset.

| Condition | Problem code when it fails |
|---|---|
| `SECURITY_REMEDIATION_ENABLED` exactly off | `security_remediation_not_off` |
| `ADMIN_ACCESS_OPERATOR_FULL_ADMIN` exactly off | `operator_full_admin_not_off` |
| `BACKUP_RESTORE_ENABLED` exactly off | `backup_restore_not_off` |
| Staff MFA required (`STAFF_MFA_REQUIRED` not explicitly false) | `staff_mfa_not_required` |
| At least one pinned e-mail | `operator_emails_missing` |
| Every e-mail item valid (one empty or invalid item invalidates the list) | `operator_emails_invalid` |
| Surface list canonical | `operator_surfaces_malformed` |
| Every surface name known | `operator_surface_unknown` |

The three safety switches come from `App\Release\ProductionSafetySwitches` (compared with `=== false`). Owner →
System and `php artisan system:check` show a row **Operator console (production)**:

- not requested: OK, "Closed (default)";
- requested but closed: WARNING with the codes above (and `production_owner_not_eligible` when the profile is not
  eligible);
- open: OK, with the open surfaces and the **number** of pinned e-mails.

No e-mail or other value is ever shown.

## Surfaces

`auth` is always part of an open console; naming it is allowed and changes nothing. GET entries also answer HEAD.
Every pattern is anchored and path-exact (`{uuid}` is a UUID, which is the route key of every bound model). A test
(`test_every_operator_route_is_classified`) fails when an operator route is added without being classified here or
in the never-open list.

| Surface | Method | Path | Route permission |
|---|---|---|---|
| `auth` | GET | `/operator/login`, `/operator/mfa`, `/operator/mfa/setup` | guest |
| | GET | `/operator/mfa/recovery-codes` | signed-in operator |
| | POST | `/operator/login`, `/operator/mfa`, `/operator/mfa/setup`, `/operator/logout` | guest / signed in |
| `websites_read` | GET | `/operator` (dashboard) | `websites.view` |
| | GET | `/operator/websites`, `/operator/websites/{uuid}`, `/operator/websites/{uuid}/monitoring` | `websites.view` |
| | GET | `/operator/activity` | `audit.view` |
| `backups_read` | GET | `/operator/backups` | `backups.view` |
| `security_read` | GET | `/operator/security`, `/operator/websites/{uuid}/security`, `/operator/websites/{uuid}/security/incidents/{uuid}` | `security.view` |
| `security_scan` | POST | `/operator/websites/{uuid}/security/scans` (start a scan) | `security.scan` |
| `backup_run` | POST | `/operator/websites/{uuid}/backups` (request a backup) | `backups.run` |

Staff activation (`GET`/`POST /staff/activate`) is already part of the owner profile's sign-in paths and is shared.

**Never opened by this gate** (404 for every method, whatever the configuration): restore form and restore,
security remediation, quarantine undo, finding decisions, incident create/status/notes, incident backup, incident
admin access, admin access (maintenance, full admin form and request, revoke), updates, pairing code, disconnect,
compatibility check and scan cancel. Opening any of them needs a code change, a review and its own Owner decision.

## Identity pin

Only the pinned e-mails can use the console, in four places, mirroring the owner pin:

| Step | Where | Rule |
|---|---|---|
| Password step | `Operator\LoginController::store` | the credential query also requires `email IN (pinned)`; a closed console pins nobody |
| Second step (setup and challenge) | `StaffMfaController::eligible` | `ProductionOperatorConsole::allowsUser()` |
| Every console request | `EnsureOperator` | `allowsUser()`; otherwise the operator is signed out and sent to the login |
| Activation of an invitation | `StaffActivationController::store` | the pinned owner, or a pinned operator while the console is open (`allowsInvitedOperator()`); a refusal consumes no token |

`allowsUser()` requires an active operator (verified, not disabled), no customer account and a pinned e-mail (case
and surrounding blanks are ignored). **Removing an e-mail from the list ends that operator's session on the next
request** after the configuration cache is rebuilt. So do switching the console off and any precondition failing.

Unchanged from PR #541: `operator:user` refuses everything except `--disable` on production, and `OperatorAccounts`
refuses the sensitive permissions (`backups.restore`, `security.remediate`, `admin_access.full`) on production. Owner
password reset stays owner-only, so an operator who loses a password is re-invited.

## Release helper contract

Helper 2.1.40 (PR #542) expects anonymous `GET /operator` to answer one 302 with
`Location: https://wpcaregrid.com/operator/login`, but only when the shared `.env` pins exactly once and canonically
`MARKETING_RELEASE_PROFILE=production_owner`, `PRODUCTION_OPERATOR_CONSOLE_ENABLED=true` and a
`PRODUCTION_OPERATOR_SURFACES` list containing `websites_read`. The application keeps these names, and `websites_read`
opens `~^/operator$~D` for GET/HEAD. `ProductionOperatorConsoleTest::test_the_release_helper_contract_names_are_kept`
pins them and compares them with the helper's module constants once `scripts/deployment_backend_v2_1_40.py` is in the
tree.

The helper cannot see the pinned e-mails or the safety switches. If the env pins the console open but the application
keeps it closed, `/operator` answers 404 and the acceptance **HOLDs**. That is intended: it shows the misconfiguration
and never widens anything. Do not open the console in production while helper 2.1.39 is the enabled helper: its table
expects `/operator` → 404.

## Deployment requirement: nginx allows `/operator` only over the tailnet

This is a host configuration step, not application code. The application gate has no source-address rule. Before
step P1, the production vhost must answer 404 for `/operator` and `/operator/...` unless the request comes from the
Owner's Tailscale network:

- Operators reach the host over the tailnet with the **same** name and certificate: `wpcaregrid.com` resolves to the
  server's tailnet address on their devices (host entry or split DNS). The `Host` header stays `wpcaregrid.com` and
  no `Forwarded` / `X-Forwarded-*` header is added; the gate refuses those.
- nginx allows only the operators' and the Owner's tailnet node addresses (`/32` or `/128` entries in a `geo` map). It
  answers **404**, never 401 or 403. The addresses are kept on the host only, never in this repository.
- Exact `location = /operator` and `location ^~ /operator/` blocks only. They must not match `/owner/operators`,
  `/account*`, `/staff/activate`, `/stripe/webhook` or `/api/v1/connector/*`. A sketch is in the console-opening plan
  §4.1. Record the exact vhost diff in the operations log, because the vhost is outside the release helper.
- Before P1, measure the source address of the helper's acceptance probe. A probe that nginx answers with 404 HOLDs
  2.1.40 once the console is pinned open. See the helper install document, "nginx allowlist and the probe source".
- Verify with a curl matrix from a tailnet node and from a public address after every change: `nginx -t`, reload,
  then the matrix below.

## Runbook

Each step needs its own Owner GO, recorded in the decision ledger in `PROJECT_STATUS.md`.

**Before P1:**

1. This code is deployed and inert.
2. Helper 2.1.40 is installed and enabled.
3. The nginx tailnet allowlist is in place and verified.
4. Operators can be provisioned. **Today no production path creates an operator**: the Owner invite route is closed
   by the owner profile and `operator:user` refuses on production. That needs PR 3 (`operators_manage`) or an
   operator `--link-only` companion op first.

**P1 (read only):**

1. Close the jobs fence.
2. Back up `.env` and `bootstrap/cache/config.php`.
3. Set `PRODUCTION_OPERATOR_CONSOLE_ENABLED=true`, `PRODUCTION_OPERATOR_EMAILS=<1–2 people>` and
   `PRODUCTION_OPERATOR_SURFACES=websites_read,backups_read,security_read`.
4. Rebuild the configuration cache as `www-data` under the build profile.
5. Reopen the fence.
6. Check Owner → System: the operator console row is OK and lists the surfaces.
7. Run the curl matrix and helper `preflight`.

**P2 (actions, pilot site only):** add `security_scan`, observe, then add `backup_run`. Each is its own change and
cache rebuild.

**Curl matrix (P1):**

| Request | From the tailnet | From elsewhere |
|---|---|---|
| `GET /operator` | 302 → `/operator/login` | 404 |
| `GET /operator/login` | 200 | 404 |
| `GET /operator/websites/<uuid>/backups/<uuid>/restore` | 404 | 404 |
| `POST /operator/websites/<uuid>/security/findings/<uuid>/remediations` | 404 | 404 |
| `POST /operator/websites/<uuid>/security/scans` (P1, no session) | 404 | 404 |
| `GET /owner`, `GET /login`, `GET /` | unchanged | unchanged |

**Rollback:**

1. Set `PRODUCTION_OPERATOR_CONSOLE_ENABLED=false`, or remove a surface name or an e-mail.
2. Rebuild the configuration cache.
3. Verify the 404s with the curl matrix.

Signed-in operators are signed out on their next request. A code redeploy is needed only if the default-off path
itself is wrong. To remove one person at once without touching the list, `operator:user <email> --disable` still
works on production and ends their sessions.

## Known limitations

- The website and incident pages still show buttons for actions the operator's permissions allow but this gate keeps
  closed. Such a button answers 404 on production. The sensitive permissions cannot be granted on production, so
  restore, remediation and full admin buttons do not appear.
- Scan cancel is closed (only the scan start is a surface). A scan that has started runs to its time budget.
- Operator sign-in and MFA events are durable audit rows (PR #541). There is no notification to the Owner yet.
- First MFA enrolment is protected only by the password (see [STAFF_MFA.md](STAFF_MFA.md)).
