# Staff MFA (owner and operator sign-in)

Second step for the owner (`/owner`) and operator (`/operator`) guards. Customers are not affected.

## Behaviour

- The password step never signs anyone in while MFA is required. It records a pending state in the session
  (guard, user id, 10 minutes, 5 wrong attempts) and redirects to `/{area}/mfa` (enrolled) or `/{area}/mfa/setup`.
- First sign-in enrols a TOTP authenticator (RFC 6238, SHA-1, 6 digits, 30 s, ±1 step). The secret is stored only
  after the user proves they hold it, then 8 one-time recovery codes are shown once.
- Later sign-ins need a TOTP code or one unused recovery code. A time step is accepted once (`last_used_step`).
- Wrong codes are also counted per login across sessions and IPs (10 in 15 minutes and 20 per day,
  `config/staff_mfa.php`); while locked out even a correct code is refused and nothing more is counted, so a lockout
  never extends itself. A successful second step clears the counters. The second-step routes use their own limiter
  (`staff-mfa`, keyed by the pending login, never by a posted field).
- Recovery codes are 80-bit and are held encrypted in the session until the one-time page is shown. The secret and
  recovery pages are `Cache-Control: no-store`.
- `EnsureOwner` / `EnsureOperator` also require the session to carry the second-step proof for that login, so a
  guard session created any other way never opens the area.
- Storage: `staff_mfa_credentials` (one row per login). Secret and recovery-code hashes (HMAC-SHA256 with the app
  key) are encrypted at rest. Nothing is logged except guard, user id and IP on a refused step.
- Lost device and lost codes: server-side `php artisan staff:mfa-reset <email>` (audited only when a credential was
  removed). It also signs the login out everywhere, including a pending second step, and clears the lockout. The next
  sign-in enrols again.

## Configuration

`STAFF_MFA_REQUIRED` (default true). Only a literal false (`false`, `0`, `no`, `off`) switches it off; unset, empty or
unrecognised values keep it required (the real config file is tested).
The `production_owner` profile (`ProductionOwnerProfile::identityValid`) refuses to open unless it is required.
`phpunit.xml` turns it off for the existing suite (as `off`: PHPUnit turns a literal `false` into an empty string); `tests/Feature/StaffMfaTest.php` turns it on.

## Known limitations

- First enrolment is protected only by the password: whoever knows the password before the owner first signs in
  could enrol their own authenticator. Sign in once right after the invitation is accepted; the enrolment is audited
  (`owner.mfa_enrolled`) and `staff:mfa-reset` removes a foreign credential.
- No notification on enrolment or reset: production mail is unverified. When mail exists, notify the pinned owner on
  `owner.mfa_enrolled` and `owner.mfa_reset` (the audit rows are the only trace today).
- A password holder can lock the real login out for the lockout window (availability, not access).
- The setup page shows a QR code of the `otpauth://` link (see "Setup QR code" below); the key and the link stay
  visible for manual entry.
- No self-service regeneration of recovery codes; use the console reset.
- Owner Admin, Operator Console texts stay English.
- Deployment: the table needs a migration, so the release carrying it is a migration-bearing release
  (DBA hand-off in the production helper), not a no-DDL upgrade.

## Session proof binding (AppSec review of `afbac3a7`)

The session proof `staff_mfa.verified.<guard>` is not just a user id. It holds the id, the credential's random
`proof_token` (column on `staff_mfa_credentials`, read in the verifying transaction) and a keyed fingerprint of the
password hash that the password step saw. `EnsureOwner`/`EnsureOperator` re-read both on every request: removing or
re-creating the credential, or changing the password, ends the session even when a second-step request was already
in flight and wrote its session after the reset scan. Completion also re-reads the account and refuses when the
password changed since the password step. Validation failures on the code fields never flash the submitted code
(manual check, no `$request->validate()`).

The proof and the pending state also carry the login's **MFA generation** (`staff_mfa_generations`, created by the same
migration; survives credential deletion). `StaffMfa::reset()` rotates it under the login's `users` row lock; enrolment
re-checks password fingerprint and generation under the same lock before inserting a credential, so a request that was
already in flight when a reset or password change committed installs nothing and signs nobody in. The pending
fingerprint is taken from the user snapshot the password was verified against (`begin()` refuses if the stored hash
has changed since).

## Addendum: timing floor and enrolment lockout

The password step of both staff guards now uses `SessionGuard::validate()` (with `getLastAttempted()`), so it keeps the guard's timebox
(an unknown login and a wrong password cost the same minimum time) and still never rehashes the stored password. First enrolment honours
the per-login lockout like the challenge: while a login is locked out, a setup submission is refused (and not counted again), so the
password alone cannot be used to keep guessing enrolment codes.

## Setup QR code

The setup page (`/{area}/mfa/setup`, owner and operator alike) shows a QR code of the standard provisioning URI
`otpauth://totp/WP%20CareGrid:<login e-mail>?secret=…&issuer=WP%20CareGrid&algorithm=SHA1&digits=6&period=30`
(`Totp::uri()`, the same secret and parameters the verification path uses; issuer from `staff_mfa.issuer`).

- The QR code is generated on the server by `App\Support\QrCode` (self-contained encoder: byte mode, error correction
  M, versions 1–40) and inlined as SVG: one `<rect>` and one `<path>`, no script, link, image or remote request. The
  secret never goes to a QR service or CDN, and the Content-Security-Policy is unchanged.
- No Composer dependency was added (none of the installed packages can render QR codes), so a release needs no shared
  vendor refresh for it.
- It appears only on the pending setup step. After the credential is confirmed, `/mfa/setup` redirects to the
  challenge, and neither the challenge nor the recovery page carries it. The page stays `Cache-Control: no-store,
  private`; the secret and the URI are never logged.
- Tests: `tests/Unit/QrCodeTest.php` compares the matrices with libqrencode (versions 1, 2, 8, 11, 29, 40), checks
  the standard capacity table, format and version information and the SVG. Developer check with reference tools
  (qrencode, zbarimg, rsvg-convert; not in CI): `php scripts/tests/qr-code-reference-check.php` compares all 40
  versions with libqrencode and decodes the SVGs with zbarimg. `tests/Feature/StaffMfaTest.php` checks that the QR code decodes to the provisioning
  URI in both areas and appears nowhere else.
