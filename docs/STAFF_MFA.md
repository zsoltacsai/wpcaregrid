# Staff MFA (owner and operator sign-in)

Second step for the owner (`/owner`) and operator (`/operator`) guards. Customers are not affected.

## Behaviour

- The password step never signs anyone in while MFA is required. It records a pending state in the session
  (guard, user id, 10 minutes, 5 wrong attempts) and redirects to `/{area}/mfa` (enrolled) or `/{area}/mfa/setup`.
- First sign-in enrols a TOTP authenticator (RFC 6238, SHA-1, 6 digits, 30 s, ±1 step). The secret is stored only
  after the user proves they hold it, then 8 one-time recovery codes are shown once.
- Later sign-ins need a TOTP code or one unused recovery code. A time step is accepted once (`last_used_step`).
- Wrong codes are also counted per login across sessions and IPs (10 in 15 minutes, `config/staff_mfa.php`); while
  locked out even a correct code is refused. A successful second step clears the counter.
- `EnsureOwner` / `EnsureOperator` also require the session to carry the second-step proof for that login, so a
  guard session created any other way never opens the area.
- Storage: `staff_mfa_credentials` (one row per login). Secret and recovery-code hashes (HMAC-SHA256 with the app
  key) are encrypted at rest. Nothing is logged except guard, user id and IP on a refused step.
- Lost device and lost codes: server-side `php artisan staff:mfa-reset <email>` (audited). The next sign-in enrols again.

## Configuration

`STAFF_MFA_REQUIRED` (default true). Only an explicit false value switches it off; anything else keeps it required.
The `production_owner` profile (`ProductionOwnerProfile::identityValid`) refuses to open unless it is required.
`phpunit.xml` turns it off for the existing suite; `tests/Feature/StaffMfaTest.php` turns it on.

## Known limitations

- First enrolment is protected only by the password: whoever knows the password before the owner first signs in
  could enrol their own authenticator. Sign in once right after the invitation is accepted; the enrolment is audited
  (`owner.mfa_enrolled`) and `staff:mfa-reset` removes a foreign credential.
- No QR code (no dependency added): the key and the `otpauth://` link are shown for manual entry.
- No self-service regeneration of recovery codes; use the console reset.
- Owner Admin, Operator Console texts stay English.
- Deployment: the table needs a migration, so the release carrying it is a migration-bearing release
  (DBA hand-off in the production helper), not a no-DDL upgrade.
