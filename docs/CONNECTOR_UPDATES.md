# Signed Connector updates (introduced in 0.4.10; current source 0.4.12)

Connector 0.4.10 (published) introduced the updater; 0.4.11 carries the review
follow-up fixes listed under [0.4.11 follow-up](#0411-follow-up). 0.4.10 is one package combining the standard WordPress plugin update
channel with the scanner corrections and bundled rules **2026.12.1** from PR #537.
Build/sign the final merged source; ZIPs built from either branch alone are stale. Sites
already running a previous version need **one manual bootstrap installation** of
0.4.10; old PHP code cannot acquire updater hooks retrospectively. Existing pairing
options and credentials survive replacement. Subsequent signed releases can use
WordPress automatic updates without reinstalling by hand. Outdated connectors
remain blocked from server mutating jobs under the existing policy; release checks
and heartbeat do not require mutating-job compatibility evidence.

## Channel and trust boundary

The existing Update URI is https://wpcaregrid.com/connector. The
`update_plugins_wpcaregrid.com` filter requests `/api/v1/connector/release` with the
existing client, bearer header and website header. Metadata checks are limited to
six/minute per authenticated connector. There is no update execution job, remote
PHP or new inbound WordPress endpoint. Release metadata contains only version,
minimum PHP/WP, exact ZIP `size_bytes`, SHA-256, detached signature, explicit auto-update eligibility and
download URL; no tenant inventory or private storage paths.

The updater streams through WordPress HTTP using a five-minute Laravel signed
**capability URL** containing
connector/website UUIDs, version and ZIP hash, never a bearer credential. Possession
of the URL authorizes only this package for this pairing until expiry. Treat it as
sensitive ephemeral access: exclude query strings from reverse-proxy/access logs
for `/api/v1/connector/release/` and never paste these URLs into support logs.
The endpoint rechecks HTTPS, signature/expiry, pairing status/website binding,
rollout and package integrity on each request. URLs stop working on revocation,
kill-switch disablement or artifact changes. The server streams the existing private ZIP,
not a public storage object. A URL issued to one pairing cannot be rewritten for
another; sharing an unexpired capability URL still permits that exact release to
be downloaded. Release content is tenant-neutral; the capability URLs necessarily
differ per pairing. There is no new unauthenticated metadata surface.

`ConnectorPackageArtifact::verify()` requires a trusted signature by default,
plus the existing full content/source/manifest checks. Packaging and existing
manual customer/Owner bootstrap downloads explicitly use structural verification
without requiring a signature. This preserves manual recovery/bootstrap when no
key has yet been provisioned; automatic endpoints never take that exception.

The plugin pins public keys in distributable `update-keys.json`. Neither server
configuration nor response metadata can change its trust roots. Before handing
the streamed ZIP to core, `upgrader_pre_download` checks the SHA-256 and Ed25519
detached signature over these UTF-8 bytes (LF separators, **no trailing LF**):

```
wpcaregrid-connector
<version>
<lowercase ZIP sha256>
<decimal ZIP size_bytes>
```

The pre-install hook requires that verified download and a still-owned poll lease.
The Connector creates an exclusive fixed `package.zip` in a random 0700 subdirectory
of its private temporary root, using the WordPress HTTP API with streaming to that
exact filename. It never uses `download_url`, never reads Content-Disposition to
choose a filename, and ignores any response-supplied filename. No response can
rename/move the destination over another temporary file. The signed declaration
must be an integer from 1 through **8 MiB**, and the request sets
`limit_response_size = size_bytes + 1` (one oversize-detection byte), no redirects,
TLS verification, identity transfer encoding and no automatic decompression. HTTP
errors/exceptions, invalid Content-Length, size/hash/signature/archive failures and
shutdown clean the owned file and directory. This is a fixed-destination download
through WordPress HTTP; WordPress core still owns extraction/install/rollback.

The final disk size must equal the signed declaration before any hash or archive
inspection. The final file is made read-only (0400), verified in place and that
identical private path is returned to the core upgrader: no renamed/copied alternate
file is substituted after hashing. Archive checks reject more than **1024 entries**,
more than **32 MiB** total expanded bytes or **8 MiB** per entry, unsafe/root-escaping
paths, duplicate/case-colliding names, links/special files, encrypted/unsupported
compression and invalid stream lengths/CRCs. Actual expanded content is read in
bounded 64-KiB chunks to validate declared sizes before core extraction. Private
directory ownership prevents other local users replacing this path; compromise of
the WordPress PHP identity/runtime is outside the pinned-key threat boundary.

Core deletes the same verified ZIP during unpacking, so pre-install uses the
request-local verification flag rather than rehashing a now-deleted file. Other earlier download
filters cannot bypass verification. Downloads use HTTPS, TLS verification, no
redirects, and only the configured API origin/release path. Sodium and ZipArchive are required;
there is no vendored sodium_compat fallback. Missing sodium/keys/signature refuses
automatic installation. This protects against modified storage/network packages
and unsigned releases even if metadata is changed. Compromise of the offline
signing key or customer WordPress administrator/runtime remains outside this
boundary. A compromised server can withhold updates; pinned keys do not provide
availability. WordPress core owns extraction, installation and filesystem handling.

## Safety and reports

Automatic updates default ON locally. Site administrators can disable them in
Settings → WP CareGrid → Automatic Connector updates (capability + nonce checked).
The preference survives disconnect/re-pair; existing paired sites receive the ON
default on their first 0.4.10 load. Core's global update policy can still prevent an
update, and an explicit per-item `auto_update_plugin` veto (`false`) from site policy
or another plugin is respected, never overridden (0.4.11). Only direct filesystem sites qualify; FTP/SSH credential methods are
reported as FILESYSTEM_NOT_DIRECT, without requesting/storing credentials.

The plugin refuses updates while poll/job, backup/upload or restore/recovery state
exists or maintenance markers remain. It acquires the same atomic poll lease used
by jobs across download/install, rechecks before install, and releases at completion
or shutdown. A malformed or unknown marker conservatively defers updates. A backup
run record (`wp_caregrid_backup_runs`) older than the 900-second poll-lease TTL
belongs to a run that died without cleanup (active runs hold and refresh the lease
and keep their job RUNNING, both checked separately), so from 0.4.11 it no longer
defers updates forever; the record itself is left for the backup engine. Only the
Connector's own `upgrader_process_complete` event (single `plugin` or bulk `plugins`
list) releases the update lease; other upgrades in the same request do not.
WordPress's own maintenance marker created after our verified download is allowed
at pre-install; restore markers and job states are still checked. Lease refresh
occurs before install (900-second existing TTL); exceptionally slow installations
that outlive the lease need operator investigation. No core rollback mechanism is
disabled: WordPress retains/restores its normal temporary plugin backup where
supported. This is not a permanent version archive or guaranteed recovery system.

Heartbeat carries current version, preference and bounded last result/attempt UUID/
target version. STARTED is sent before download. Failures are reported by the next
heartbeat. The next plugin load running the new code confirms INSTALLED and schedules a
heartbeat; this proves the version reported, not functional correctness. A crash
leaving STARTED is marked FAILED after the lease is gone unless the target version
is running. Server audit records changed attempt reports with codes/versions/UUIDs
only. The existing customer and Operator website pages show the last report;
opted-out outdated sites explicitly say automatic updates are off (EN/HU).

## Owner key custody and first enablement

**One Owner public key is pinned (from Connector 0.4.11).** `update-keys.json` ships
exactly one Ed25519 public key, generated offline by the Owner (step 1 below):

| | |
|---|---|
| Public key (base64) | `S/ciRszTFGrki0FMHf6rEbQ+rEh8Sg39XNwJgirhV0I=` |
| Fingerprint (SHA-256 of the 32 raw public key bytes, hex) | `4eed45923f829f169e9af867809391af319fc5cfd45a56a45bf5649a86437bd2` |

Check a key against the fingerprint with
`php -r 'echo hash("sha256", base64_decode($argv[1], true)), "\n";' -- '<base64 key>'`
(replace `<base64 key>` with the key from the table above; the output must equal the fingerprint).
The matching private key stays offline with the Owner; it is never in this
repository, CI, the SaaS servers or any chat/issue. Tests generate ephemeral
keypairs only in memory and assert that a package signed by any other key is
refused. Pinning the key activates nothing: `CONNECTOR_UPDATE_ENABLED` still
defaults off and `CONNECTOR_UPDATE_ROLLOUT` still defaults `disabled`. The 0.4.11
package has been signed (see docs/PROJECT_STATUS.md). An unsigned build is permitted for bootstrap, but no
automatic update is offered without a trusted signature. Do not enable the kill
switch until the remaining Owner steps (4-8) are complete. Steps 1-3 are done for
0.4.11.

1. On an offline Owner release workstation, outside this repository, generate a
   secret file with `php scripts/connector/keygen.php /secure/offline/connector.key`.
   The helper creates a new file exclusively with mode 0600 and prints only its
   base64 public key. Escrow the secret in the Owner's encrypted offline vault with
   a separate recovery copy and test recovery, following
   [OWNER_KEY_CUSTODY.md](OWNER_KEY_CUSTODY.md) (`scripts/key-custody/verify-connector-key.php`
   signs and verifies a throwaway message against the pinned key without printing it). Never send it to SaaS production,
   CI, issue trackers, chat or Git. Do not generate keys on production.
2. Put the **public** base64 key into `wordpress/wp-caregrid-connector/update-keys.json`:
   `{"keys":["<base64 Ed25519 public key>"]}`. Commit and review this public pin
   before building. Server config reads the same file. Pin changes require a new
   Connector release; 0.4.10 is published, so the pin ships in 0.4.11 (0.4.10 and
   earlier pin nothing, so they can never update automatically). For the first
   production bootstrap, publish the reviewed 0.4.11 release with the real public
   pin and install that version manually on every site.
3. Set the canonical version in `release.json` and the plugin header together;
   server config/constants derive it. Merge the current base branch normally and
   keep the release-integrity script green. Commit **all** distributable source.
   The one combined unpublished 0.4.10 release has a reviewed base/tree pin in
   `scripts/connector-release-consolidations.json`; any prepublication source change
   (including public pins) requires review and an updated exact-tree record. 0.4.10
   is now published, so every later source change bumps the version (0.4.11 for the
   review follow-up); never repin to replace a published same-version artifact.
4. On that exact clean offline checkout (dependencies prepared beforehand), run
   `php artisan connector:package` in a local/nonproduction environment. It builds
   `storage/app/private/connector/wp-caregrid-connector-<version>.zip` and
   `.zip.manifest.json`. Never rebuild/change those bytes after signing.
5. Still offline, run
   `php artisan connector:sign /secure/offline/connector.key`.
   It verifies the package, signs it, atomically writes `.zip.signature` (base64
   detached signature over version, SHA-256 and exact ZIP size), and verifies against the public pin. It refuses staging/
   production environments. The private key file path is a CLI argument only;
   do not include key bytes in environment variables or command arguments.
6. Transfer **only** ZIP, `.zip.manifest.json` and `.zip.signature` through the
   approved release process into `shared/storage/app/private/connector/` on
   production, matching the deployed source revision/tree. Keep directory 0750,
   files 0640 and existing web-reader ACL; never use public storage. Deploy the
   same public pin/source as the signed artifact. Existing source revision and
   content checks refuse stale or mismatched ZIPs. This document does not authorize
   production access or bypass deployment admission.
7. Refresh server config cache. Initially keep `CONNECTOR_UPDATE_ENABLED=false`.
   Rehearse on an isolated paired WordPress fixture with sodium/direct filesystem,
   including failure and version-confirmation paths. The local rehearsal was run on
   2026-12-07 and found a blocker fixed in 0.4.12 (see
   [CONNECTOR_UPDATE_REHEARSAL.md](CONNECTOR_UPDATE_REHEARSAL.md); repeat it with
   `scripts/connector/update-rehearsal/`). Then Owner may set
   `CONNECTOR_UPDATE_ENABLED=true` (read fail-closed: only true/1/yes/on enable it;
   off/no/disabled/empty/unknown keep it off), `CONNECTOR_UPDATE_ROLLOUT=all` and optionally
   `CONNECTOR_UPDATE_MIN_VERSION=0.4.10` (minimum **installed** version).
   Only `all` is an enabled rollout policy; `disabled`, missing or unknown policy
   values refuse. No percentage/cohort policy is inferred. Disable the kill switch
   and refresh config cache to stop new offers/downloads. Already verified downloads
   in a WordPress install request may finish; the switch cannot undo installation.
8. Confirm new-version heartbeat and inspect the site separately. Retain the prior
   approved artifact for operator recovery. Never downgrade via automatic metadata.

Rotation: first sign a release with the old key that pins both old and new public
keys, and wait for sites to install it. Sign a subsequent release with the new key.
Only remove the old pin in a later signed release after affected sites have moved.
Sites missing the dual-pin release may need manual recovery. A compromised-key
incident requires Owner-led review and possibly manual bootstrap; do not silently
trust a key sent by the server.

## Validation

Feature tests cover authenticated/tenant-neutral metadata, pairing binding,
expiry/revocation, HTTPS-only URL generation, kill switch/minimum/unknown rollout,
rate limit, unsigned/untrusted manifests and ZIP tampering, heartbeat/audit bounds.
WordPress integration tests exercise pinned signature/hash, filesystem refusal,
job/lease/backup/maintenance guards, opt-out, downgrade and next-request handshake.
Additional download regressions cover hostile Content-Disposition, transport and
disk size limits, signed-size mismatch, partial-file cleanup, archive entry/expanded
size limits, ZIP slip and symlink refusal, and core reading the exact verified path.
The real WordPress package-upgrade test remains the manual bootstrap/replacement
path; exact PHP/WP/database qualification remains the CI matrix's responsibility.
`ConnectorUpdaterTest` builds multi-MiB archive fixtures: run it with
`php -d memory_limit=512M` or more (CI uses 512M); PHP's default 128M fails.

## 0.4.11 follow-up

Review follow-up to #538/#536; no new endpoint or job type. 0.4.11 is also the
first release that pins the Owner's public key in `update-keys.json` (see "Owner
key custody" for the fingerprint). Automatic updates stay OFF until the Owner signs
the 0.4.11 package and enables the rollout (steps 4-8 above).

- Server: `CONNECTOR_UPDATE_ENABLED` is parsed fail-closed (see step 7). A missing
  `ext-zip` or `ext-sodium` makes package verification refuse with a clear
  `RuntimeException`, so release metadata is `null` and the download is 404 rather
  than a 500. The heartbeat drops unknown `connector_update` members (at most 16)
  instead of rejecting the whole heartbeat; the four known members stay strict.
- Plugin: the opt-out label uses the `wp-caregrid` text domain; the
  `auto_update_plugin` callback accepts `bool|null`, respects a `false` veto and
  passes other items through unchanged; stale `update-<random>` download
  directories (older than the lease TTL) are reclaimed by the temp cleanup and
  before each download; deferral reports name the real reason (lost/contended
  lease = `BUSY`, no offer = `UNAVAILABLE`, opt-out/maintenance at pre-install =
  that reason, unverified package = `INTEGRITY_FAILED`).
- Sites on 0.4.10 pin no key, so they can only move to 0.4.11 by manual
  installation. 0.4.11 carries the Owner's public pin and needs that one manual
  bootstrap installation on every site; later releases signed with the Owner key
  can update automatically.
- Tests: `tests/Feature/Connector/ConnectorUpdateKeysTest.php` asserts the pin file
  holds exactly one canonical 32-byte Ed25519 key with the recorded fingerprint (a key
  rotation temporarily changes this to exactly two pins; the exact test changes are in
  [OWNER_KEY_CUSTODY.md](OWNER_KEY_CUSTODY.md) section 7),
  that server config reads the same file, that malformed/wrong-length pins never
  verify, and that a package signed by a non-pinned key is refused by
  `ConnectorPackageArtifact::verify()`, the release metadata and `connector:sign`.
  The WordPress `ConnectorUpdaterTest` asserts the same for the shipped plugin's
  own `keys()`.

## 0.4.12 follow-up (found by the local rehearsal)

- WordPress's background updater turns maintenance mode on before it downloads the
  package, so 0.4.11 deferred every cron update as `BUSY`. From 0.4.12 the download
  ignores only core's own marker (written in cron, exactly `<?php $upgrading = <time>; ?>`,
  younger than ten minutes); any other, stale or restore-gate marker still defers. Restore
  state is still checked through the restore marker file and the job store.
- **Sites on 0.4.11 cannot be updated by the background updater** (the bug is in their
  installed code). Install 0.4.12 once by hand (the admin "Update now" path works);
  automatic updates are possible from 0.4.12 onwards.
- Server: the package download is `Cache-Control: no-store, private` (it was served as
  `no-store, public`).
- Rehearsal results, fixture description and the list of what was not covered:
  [CONNECTOR_UPDATE_REHEARSAL.md](CONNECTOR_UPDATE_REHEARSAL.md).
