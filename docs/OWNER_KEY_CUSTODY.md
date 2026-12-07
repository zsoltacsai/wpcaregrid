# Owner key custody runbook

Step-by-step procedure for the Owner to keep the three irreplaceable secrets safe,
and to **prove** that the saved copies work. Written in plain English on purpose
(a short Hungarian glossary is at the end). Sections 4-5 and the Connector key test
(6.A) use no provider access. Tests 6.B and 6.C use the Owner's **own** provider
credentials and touch the live storage (and fetching a key that exists only on the server is
production access under break-glass, section 4): 6.B only **reads** one platform artifact; 6.C
**writes one non-customer canary object** once and reads it back later. This document
and its helper scripts contain no key material; never paste a key, passphrase or KCV
screenshot into chat, issues, CI or Git.

**Status of this runbook:** delivered as procedure + tooling. Whether the Owner has
executed it (and when) is recorded only in the Owner's own custody register
(section 9), not in the repository.

## 1. What is covered

| # | Key | Used for | Lives where today | If lost |
|---|---|---|---|---|
| A | **Connector update key** (Ed25519 private key; public pin fingerprint `4eed45923f829f169e9af867809391af319fc5cfd45a56a45bf5649a86437bd2`) | Signing Connector release ZIPs (`php artisan connector:sign`) | Offline with the Owner (Windows). Never on a server. | Cannot sign new updates (8.A) |
| B | **Platform backup key** (keyring entry, key ID `k1`; `PLATFORM_DB_BACKUP_ENCRYPTION_KEYRING` / `..._CURRENT_KEY_ID`) | Encrypts and authenticates platform **database** backups | Server environment (secret store) + must exist off-host | Platform DB backups unreadable (8.B) |
| C | **Customer backup SSE-C key** (`BACKUP_S3_SSE_C_KEY`, 64 hex characters = 32 bytes) | Hetzner S3 server-side encryption of customer backup objects | Server environment (`.env`) **or** Owner → Integrations (database copy encrypted with `APP_KEY`, see [DEPLOYMENT.md](DEPLOYMENT.md)) + must exist off-host | Customer backups unreadable (8.C) |

If key C is held in Owner → Integrations, the database copy can only be read with the
matching `APP_KEY`; that is exactly why the plain key must also exist off-host, and why
`APP_KEY` needs its own escrow ([PLATFORM_DISASTER_RECOVERY.md](PLATFORM_DISASTER_RECOVERY.md)).
Out of scope here: `APP_KEY`, S3 access keys, Stripe, mail and deployment credentials.
Apply the same pattern to them.

The provider does **not** store keys B and C. If every copy is lost, no one, including
the provider, WP CareGrid and this repository, can recover the data.

## 2. Rules

1. A key counts as escrowed only when **two encrypted copies exist in two physical
   places AND a recovery test from a copy passed** (sections 5-6). Until then it is
   "not escrowed". If you skip the optional provider tests (6.B/6.C) the key is
   "format-checked only", never "escrowed".
2. **A passphrase is never kept at the location of the copy it opens** (section 5 shows
   the layout). Passphrases live in the password manager and on paper in the *other*
   location. The password manager holds passphrases only, not the key files.
3. **All key files, raw files, archives and scratch folders live in an absolute offline
   folder outside the repository** (this runbook uses `D:\offline` on Windows and
   `/mnt/offline` on Linux; pick your own). Never inside a Git checkout, and never in a
   synced folder (OneDrive, Dropbox, Google Drive). The helper scripts refuse
   relative paths and any path inside a Git work tree (exit 3), and `.gitignore` lists
   the usual file names as a second line of defence only.
4. Never test with the only copy: always test with a *copy* restored to a scratch folder.
5. Helper scripts print only exit codes and public facts (public-key fingerprint, a key
   check value). They never print a key.
6. Do not generate new keys on production or on a networked shared machine.
7. Nothing in this runbook rotates, replaces or deletes a production key.

### Key check value (KCV)

For keys B and C the helper prints a **KCV**: 12 hex characters of a domain-separated
SHA-256 of the key. It cannot be reversed into the key, and it lets you confirm that a
restored copy is the same key as the original. Write the KCV in the custody register
(section 9) at the moment you make the copies. For key A the public-key fingerprint
plays the same role.

## 3. Tools you need

* The repository, a **clean checkout**, on the machine that does the work (offline for A).
  The checkout only supplies the scripts; no key file ever goes into it.
* PHP 8.2+ with the `sodium` extension (`php -m | findstr sodium` on Windows). The same
  PHP that ran `scripts/connector/keygen.php`.
* An encryption tool for the copies. This runbook uses **7-Zip** (AES-256, file names
  encrypted) because it exists on Windows; `age -p` or `gpg --symmetric --cipher-algo AES256`
  are equivalent on Linux/macOS.
* Two USB sticks (or two offline media) for two **independently encrypted** archives,
  stored in two different locations, plus two sealed paper envelopes (section 5).
* For tests 6.B/6.C only: AWS CLI v2 and the provider credentials of the relevant bucket.

Helper scripts (in `scripts/key-custody/`; call them by absolute path or from the
checkout root, key files always by absolute path outside the checkout):

| Script | Purpose |
|---|---|
| `verify-connector-key.php <keyfile> [--expect-fingerprint hex] [--pins file]` | Checks format, matches the pinned (or `--pins`) public key, signs and verifies a throwaway message |
| `verify-backup-key.php sse-c <hexfile> [--expect-kcv kcv]` | Validates the SSE-C key format, prints its KCV |
| `verify-backup-key.php sse-c-raw <hexfile> <rawout>` | Writes the 32 raw bytes into a new owner-only file (0600 on Linux; restrict it with `icacls` on Windows) for `aws ... fileb://` (refuses paths inside a Git work tree) |
| `verify-backup-key.php keyring <ringfile> <key-id> [--expect-kcv kcv]` | Validates a platform keyring entry, prints its KCV |
| `verify-backup-key.php platform-artifact <ringfile> <key-id> <artifact> [--expect-sha256 hex]` | Decrypts and authenticates a platform backup artifact in streaming mode, prints only size and plaintext SHA-256 |

Exit codes: `0` success, `2` wrong usage, `3` file missing/unsafe permissions/relative or
repository path, `4` wrong key format (including a malformed keyring), `5` mismatch or authentication
failure. Usage errors (2) also cover a missing PHP `sodium` extension, and exit 3 also
covers an output file that already exists or an unreadable artifact. CI runs
`scripts/tests/key-custody-test.py`.

Windows variables used below (PowerShell). Adjust the two paths once:

```powershell
$repo = "C:\path\to\wpcaregrid"      # clean checkout, scripts only
$off  = "D:\offline"                  # offline folder OUTSIDE $repo
$7z   = "C:\Program Files\7-Zip\7z.exe"
$fp   = "4eed45923f829f169e9af867809391af319fc5cfd45a56a45bf5649a86437bd2"
```

Restrict **every** key file (including the raw SSE-C file while it exists) to your own
account. The helpers enforce 0600 only on Linux/macOS and cannot check Windows ACLs, so on
Windows this is a manual step (Linux/macOS equivalent in 6.L):

```powershell
icacls "$off\connector.key" /inheritance:r /grant:r "$($env:USERNAME):(R)"
# repeat for sse-c.key, platform-keyring.json, sse.raw and the archives
```

## 4. Getting the key files in place (once)

### A. Connector update key

The private key was created offline by the Owner with `scripts/connector/keygen.php`
and is a one-line base64 file (for example `$off\connector.key`). If it no longer
exists, go to 8.A. Check the original **before** copying it:

```powershell
php "$repo\scripts\key-custody\verify-connector-key.php" "$off\connector.key" --expect-fingerprint $fp
echo $LASTEXITCODE        # must be 0
```

Expect `OK connector key verified ...`. If it is not 0, stop: do not make copies of a key
that does not match the pinned fingerprint.

### B and C. Platform key `k1` and the SSE-C key

These two exist in the production secret store. **Do not read them from production for
this runbook** (that includes a key held in Owner → Integrations, where the stored value is
encrypted with `APP_KEY` and is not meant to be read back). The safe source is the place where they were originally generated or
last stored by the Owner (offline note, sealed record). Put each into its own file in
`$off`:

* `$off\sse-c.key`: one line of exactly 64 hex characters.
* `$off\platform-keyring.json`: the JSON map, for example `{"k1":"<base64 of 32 bytes>"}`
  (same shape as `PLATFORM_DB_BACKUP_ENCRYPTION_KEYRING`). If several key IDs are in use,
  keep all of them in the same file: every historical key needed for retained artifacts
  must stay recoverable.

If the **only** copy of a key is the server environment (or Owner → Integrations), copying
it out is a production secret retrieval and must follow the Owner's approved break-glass
process (the deployment rules forbid ad-hoc production access). Until then record "not
escrowed" in the register.

Check the format and note the KCV (each prints `OK ...; KCV <12 hex>`):

```powershell
php "$repo\scripts\key-custody\verify-backup-key.php" sse-c "$off\sse-c.key"
php "$repo\scripts\key-custody\verify-backup-key.php" keyring "$off\platform-keyring.json" k1
```

Write the KCVs into the register. If the person authorised to read the server value can
compute the KCV there too, the two KCVs must be identical.

## 5. Making the encrypted copies (two independent archives)

Do this on the offline workstation. Use **two different** long random passphrases
(6+ random words or 20+ characters), one per archive, generated by the password manager.
Two independently encrypted archives protect against media failure *and* against one
passphrase being compromised.

```powershell
# Archive 1 (passphrase P1) and archive 2 (passphrase P2): 7-Zip asks interactively,
# so passphrases never land in shell history or process arguments.
& $7z a -t7z -m0=lzma2 -mx=1 -mhe=on -p "$off\key-custody-1-YYYYMMDD.7z" "$off\connector.key" "$off\sse-c.key" "$off\platform-keyring.json"
& $7z a -t7z -m0=lzma2 -mx=1 -mhe=on -p "$off\key-custody-2-YYYYMMDD.7z" "$off\connector.key" "$off\sse-c.key" "$off\platform-keyring.json"
```

Then, for each archive:

1. **Test:** `& $7z t "$off\key-custody-N-YYYYMMDD.7z" -p` (enter its passphrase) must report `Everything is Ok`.
2. **Record the hash** in the register: `(Get-FileHash "$off\key-custody-N-YYYYMMDD.7z" -Algorithm SHA256).Hash`.
3. Copy archive 1 to USB stick 1 and archive 2 to USB stick 2; compare the hash on the stick.

**Where things go (so one stolen location opens nothing):**

| Location | Holds | Does **not** hold |
|---|---|---|
| Location X (e.g. home safe) | USB stick 1 (archive 1) + sealed envelope with **P2** | P1 |
| Location Y (e.g. bank box / trusted person) | USB stick 2 (archive 2) + sealed envelope with **P1** | P2 |
| Password manager (digital, not at X or Y) | P1 and P2 (passphrases only) | the archives and key files |

Someone who obtains location X has archive 1 and P2, which opens nothing; the same for Y.
You (with the password manager) or the two envelopes together recover either archive.
Label sticks and envelopes only "backup 1/2 + date"; never write "keys" or a passphrase
on a stick. If you have only one possible location, say so in the register: the
confidentiality benefit is then reduced and rule 1 is **not** met for that key.

Finish:

* Remove the working copies of `sse-c.key`, `platform-keyring.json` and the archives from
  the workstation **only after section 6 passed**; keep `connector.key` where it lives
  for signing. Use the encrypted/offline volume of the workstation, never a cloud folder.
* Sticks are offline, not left plugged in, and re-copied to fresh media every 3 years
  (flash memory loses data when unpowered for years).

## 6. Recovery test (right after the copies, then on the schedule in section 9)

The test proves, from the **copy only**, that the key restores and works. Use a scratch
folder **outside the repository** on an offline machine or an encrypted/RAM disk, and
never in a synced folder. Deleting a file on an SSD does not guarantee erasure; prefer
a RAM/encrypted volume. Alternate archive 1 and archive 2 between tests.

```powershell
$scratch = "$off\kc-test-$(Get-Random)"
New-Item -ItemType Directory $scratch | Out-Null
try {
    & $7z x "-o$scratch" E:\key-custody-2-YYYYMMDD.7z -p     # E: = the stick under test
    # ... run 6.A, 6.B, 6.C below inside this try block ...
} finally {
    Remove-Item -Recurse -Force $scratch -ErrorAction SilentlyContinue   # 6.D
}
```

### 6.A Connector key: sign and verify a throwaway message against the pin

```powershell
php "$repo\scripts\key-custody\verify-connector-key.php" "$scratch\connector.key" --expect-fingerprint $fp
echo $LASTEXITCODE        # must be 0
```

What it proves: the restored file is a well-formed Ed25519 secret key; its public half is
the key pinned in `wordpress/wp-caregrid-connector/update-keys.json` (what every installed
Connector trusts); a fresh random message signed with it verifies against the **pinned**
public key and fails when altered. No release is signed. Optionally compare the restored
file with the working original byte for byte (`fc.exe /b`).

### 6.B Platform key `k1`: format, KCV, and decrypt a real artifact

```powershell
php "$repo\scripts\key-custody\verify-backup-key.php" keyring "$scratch\platform-keyring.json" k1 --expect-kcv <kcv from register>
```

Then prove the key opens a real platform backup (**optional provider read**). Download
**one recent, small platform database backup artifact** with your own read credentials
(the Owner → Infrastructure → Platform Backups page shows the backup UUID and date but **not** the object key: list the bucket instead. Keys have the form `<platform prefix>/YYYY/MM/DD/<uuid>.<ext>.enc`, for example `aws s3 ls --recursive s3://<platform-backup-bucket>/` and pick one small recent `.enc` object). It is
already client-side encrypted, so holding it briefly in the scratch folder is fine:

```powershell
aws s3api get-object --endpoint-url https://<hetzner-endpoint> --bucket <platform-backup-bucket> --key '<artifact object key>' "$scratch\artifact.enc" | Out-Null
php "$repo\scripts\key-custody\verify-backup-key.php" platform-artifact "$scratch\platform-keyring.json" k1 "$scratch\artifact.enc"
```

Expected: `OK decrypted and authenticated: <n> bytes, plaintext sha256 ...`, exit 0. Every
frame is authenticated (AEAD), so success is only possible with the exact original key;
nothing is written to disk in plaintext. Exit `5` means wrong key or damaged artifact
(try a second artifact before concluding the key is wrong). If the artifact's key ID is
not `k1`, use the matching ID from the keyring. **Scope:** this proves the artifact
decrypts; it does not check the artifact's manifest HMAC (the application's own
verification does that).

### 6.C SSE-C key: canary object (**optional provider test; writes one canary object once**)

SSE-C has no tag you can inspect, so prove equality with a **canary object** written once
with the live key and later read with the key restored from the copy. The canary holds no
customer data and lives under `_key-custody/`, **outside** the application's backup
prefix, so storage reconciliation never treats it as a customer backup.

*Once, when the copies are made* (original key in `$off`):

```powershell
$raw = "$off\sse.raw"
"wpcaregrid key custody canary $(Get-Date -Format yyyy-MM-dd)" | Set-Content "$off\canary.txt"
(Get-FileHash "$off\canary.txt" -Algorithm SHA256).Hash        # record in the register
try {
    php "$repo\scripts\key-custody\verify-backup-key.php" sse-c-raw "$off\sse-c.key" $raw
    aws s3api put-object --endpoint-url https://<hetzner-endpoint> --bucket <customer-backup-bucket> --key '_key-custody/canary.txt' --body "$off\canary.txt" --sse-customer-algorithm AES256 --sse-customer-key ("fileb://" + ($raw -replace '\\','/'))
} finally {
    Remove-Item -Force $raw -ErrorAction SilentlyContinue
}
```

*Every recovery test* (key restored from the copy, inside the `try` of section 6):

```powershell
$rawT = "$scratch\sse.raw"
php "$repo\scripts\key-custody\verify-backup-key.php" sse-c "$scratch\sse-c.key" --expect-kcv <kcv from register>
php "$repo\scripts\key-custody\verify-backup-key.php" sse-c-raw "$scratch\sse-c.key" $rawT
aws s3api get-object --endpoint-url https://<hetzner-endpoint> --bucket <customer-backup-bucket> --key '_key-custody/canary.txt' --sse-customer-algorithm AES256 --sse-customer-key ("fileb://" + ($rawT -replace '\\','/')) "$scratch\canary.out" | Out-Null
(Get-FileHash "$scratch\canary.out" -Algorithm SHA256).Hash     # must equal the register value
```

The read must succeed and the hash must match. Optional negative check: the same
`get-object` with a random 32-byte key file must be refused by the provider.

Caveat: [BACKUP_ENGINE.md](BACKUP_ENGINE.md) records that SSE-C against Hetzner Object
Storage has not had a real-provider E2E yet. If the **put** of the canary is rejected by
the provider, stop and report that finding; it is a provider-compatibility question, not
a key failure, and the KCV comparison remains the interim proof of key identity.

### 6.L The whole recovery test on Linux/macOS (bash, self-contained)

The PowerShell blocks above are for Windows. On Linux/macOS use this single block
instead (it sets every variable itself; adjust the first three lines). Archives made on
Windows lose POSIX modes on extraction, and the helpers refuse key files that group/others
can read, so the `chmod 600` lines are **required**:

```bash
OFF=/mnt/offline                       # absolute, outside the repository, not a synced folder
REPO=/path/to/wpcaregrid               # checkout: scripts only
FP=4eed45923f829f169e9af867809391af319fc5cfd45a56a45bf5649a86437bd2
umask 077
SCRATCH="$(mktemp -d "$OFF/kc-test-XXXXXX")"
trap 'rm -rf "$SCRATCH"' EXIT          # also removes the raw SSE-C key below
7z x -o"$SCRATCH" "$OFF/key-custody-2-YYYYMMDD.7z"                   # asks for the passphrase
chmod 600 "$SCRATCH"/connector.key "$SCRATCH"/sse-c.key "$SCRATCH"/platform-keyring.json
H="$REPO/scripts/key-custody"

php "$H/verify-connector-key.php" "$SCRATCH/connector.key" --expect-fingerprint "$FP"            # 6.A
php "$H/verify-backup-key.php" keyring "$SCRATCH/platform-keyring.json" k1 --expect-kcv <kcv>     # 6.B
aws s3api get-object --endpoint-url https://<hetzner-endpoint> --bucket <platform-backup-bucket> \
    --key '<artifact object key>' "$SCRATCH/artifact.enc" >/dev/null
php "$H/verify-backup-key.php" platform-artifact "$SCRATCH/platform-keyring.json" k1 "$SCRATCH/artifact.enc"

php "$H/verify-backup-key.php" sse-c "$SCRATCH/sse-c.key" --expect-kcv <kcv>                      # 6.C
php "$H/verify-backup-key.php" sse-c-raw "$SCRATCH/sse-c.key" "$SCRATCH/sse.raw"
aws s3api get-object --endpoint-url https://<hetzner-endpoint> --bucket <customer-backup-bucket> \
    --key '_key-custody/canary.txt' --sse-customer-algorithm AES256 \
    --sse-customer-key fileb://"$SCRATCH/sse.raw" "$SCRATCH/canary.out" >/dev/null
sha256sum "$SCRATCH/canary.out"        # must equal the register value
```

Linux equivalent of the Windows `icacls` step for every key file in `$OFF` (also the
originals and the archives): `chmod 600 "$OFF"/*.key "$OFF"/platform-keyring.json "$OFF"/key-custody-*.7z`
and keep `$OFF` itself `chmod 700`. To write the canary in 6.C on Linux use the same
`sse-c-raw` / `aws s3api put-object ... --body canary.txt` pair with
`--sse-customer-key fileb://"$OFF/sse.raw"` and `trap 'rm -f "$OFF/sse.raw"' EXIT`.

### 6.D Finish

The scratch folder is removed by the `finally`/`trap` above; confirm it and `sse.raw` are
gone. Record in the register: date, which archive was tested, who, result, KCVs/fingerprint
seen. A failed test is an incident: do not rely on that copy, make a new archive from the
original (section 5), and test again.

## 7. Rotation

Rotate on **compromise or suspected compromise**, on loss of trust in a copy-holder, or on
an Owner-approved schedule. Rotation never deletes the old material first.

* **A. Connector key.** Per [CONNECTOR_UPDATES.md](CONNECTOR_UPDATES.md): (1) generate the
  new key offline in `$off` (`php scripts\connector\keygen.php $off\connector-new.key`
  prints its public key); (2) escrow it (sections 5-6) and **test it before pinning**
  against a temporary pin file and its own fingerprint:
  ```powershell
  '{"keys":["<new public key base64>"]}' | Set-Content "$off\new-pins.json"
  php "$repo\scripts\key-custody\verify-connector-key.php" "$off\connector-new.key" --pins "$off\new-pins.json" --expect-fingerprint <new fingerprint>
  ```
  (the default pin file only holds the old key until the dual-pin release is built, and the
  old fingerprint `4eed...` in section 6 applies to the old key only); (3) sign a release
  with the **old** key whose `update-keys.json` pins **both** public keys; (4) wait until
  the sites run it; (5) sign later releases with the new key; (6) drop the old pin in a
  later signed release. Pin changes always need a new Connector release. After a
  *compromise* the old key is not trustworthy: set `CONNECTOR_UPDATE_ENABLED=false` first,
  then plan manual bootstrap installs of a release pinning only the new key. After the
  rotation, update the fingerprint in this runbook's commands and the register.
* **B. Platform key.** The keyring supports several IDs. (1) Generate `k2` offline **without printing it** and add it to a new keyring file
  (bash / Git Bash; absolute paths outside the repository; the old ring stays untouched):
  ```bash
  php -r '$r=json_decode(file_get_contents($argv[1]),true);$r["k2"]=base64_encode(random_bytes(32));
  umask(0077);$h=fopen($argv[2],"x");fwrite($h,json_encode($r,JSON_UNESCAPED_SLASHES)."\n");' \
    /mnt/offline/platform-keyring.json /mnt/offline/platform-keyring-new.json
  ```
  then add it to the keyring; escrow and test the **new** keyring (sections 5-6) *before*
  using it; (2) set `PLATFORM_DB_BACKUP_ENCRYPTION_CURRENT_KEY_ID=k2` and the new keyring
  in the production secret store **through the approved release/config process and
  rebuild the config cache** (`php artisan config:cache`; `env()` values are only read
  from the cache after that, so without it new backups still use `k1`); (3) take a fresh
  platform backup and **confirm that its manifest `encryption.key_id` is `k2`** and that
  it verifies; only then (4) update escrow (new archives, KCVs, test). **Keep `k1`** in the
  keyring and in escrow until every artifact encrypted under `k1` has expired by retention;
  remove it only after that window and an Owner decision.
* **C. SSE-C key.** The application reads one key (`BACKUP_S3_SSE_C_KEY`) for all objects.
  The effective source is `BACKUP_S3_SSE_C_KEY` **or** the Owner → Integrations credential
  `s3_sse_c` (database copy encrypted with `APP_KEY`, so `APP_KEY` must be escrowed too).
  Objects encrypted under the old key cannot be read after the configuration changes, so
  **do not change this value** unless old backups are re-encrypted first (S3 CopyObject can
  re-encrypt SSE-C to a new key) or accepted as lost. Re-keying needs its own reviewed
  milestone (there is no key ID per object). Until then rotation = keep the key, keep
  escrow tested.

After any rotation: new archives, new copies, new KCVs/fingerprints in the register, fresh
recovery test. Destroy superseded archives only after the new ones are tested.

## 8. If a key is lost

For every case: look for any copy first (both sticks, passphrase envelopes, password
manager, old workstation, the original `.env`/secret store, Owner → Integrations plus
`APP_KEY`), and run section 6 on whatever is found. Do not make customer-facing claims
about recovery you have not tested.

**A. Connector update key lost (or stolen).**
* Installed Connectors keep working. Only **signing** is affected: no new automatic update
  can be signed, so new releases cannot reach sites automatically. A release that was
  already signed can still be served or installed manually. Outdated connectors remain
  subject to the existing compatibility policy.
* The pinned public key ships as a file inside every installed plugin
  (`update-keys.json`, not server-controlled); a new key cannot be introduced through the
  update channel (server metadata cannot change trust roots).
* Recovery: generate a new keypair offline, pin its public key in a **new Connector
  release** (version bump, reviewed), sign it with the new key, and install it **manually
  once on every site** (as was done for 0.4.11). Later releases update automatically again.
* If the key may be stolen rather than lost, also set `CONNECTOR_UPDATE_ENABLED=false` and
  treat any ZIP signed with the old key as untrusted until the new release is installed.

**B. Platform backup key lost.**
* Existing platform DB backup artifacts and their manifests (HMAC bound to the key)
  cannot be decrypted or authenticated by anyone. The running platform is unaffected.
* Immediately create a new key ID and take a fresh verified platform backup (7.B), so the
  recovery gap does not grow. Older artifacts are lost data; do not delete them until you
  are sure no copy of the key exists.
* Any disaster-recovery objective in
  [PLATFORM_DISASTER_RECOVERY.md](PLATFORM_DISASTER_RECOVERY.md) is unmet until a new
  backup verifies.

**C. SSE-C key lost.**
* Every customer backup object encrypted with it is **permanently unreadable**: restore,
  verification and customer downloads of those objects fail (listing and deletion may still
  work, reading does not). The
  provider cannot help.
* Stop treating those objects as recovery points. Configure a new key and take new full
  backups of every site so protection resumes; tell affected customers honestly that
  earlier backups are unavailable (concrete wording, no claims of recovery that do not
  exist, see CLAUDE.md communication rules).
* Do not paste or guess partial keys; a key that is "almost" right is useless.

## 9. Custody register (non-secret) and schedule

Keep a register on paper or in the password manager (never in Git). One row per key:

| Field | Example |
|---|---|
| Key | A Connector update key / B platform `k1` / C SSE-C |
| Identifier | A: fingerprint `4eed4592...`; B, C: KCV `xxxxxxxxxxxx` |
| Created | date, by whom |
| Archives | file names + SHA-256 of archive 1 and archive 2, date |
| Archive 1 / 2 location | e.g. X "home safe" / Y "bank box" |
| Passphrase locations | P1: password manager + envelope at Y; P2: password manager + envelope at X |
| Canary (C) | object key `_key-custody/canary.txt`, SHA-256 |
| Provider tests done | 6.B yes/no, 6.C yes/no (if no: "format-checked only") |
| Last recovery test | date, archive tested, result |
| Next test due | date |

Schedule: test right after creating the copies; then **every 6 months**, after any
workstation/OS replacement, after any rotation, **before each signed production release**,
and after anyone with access to a location or envelope leaves. Alternate archive 1 and 2.
Run `verify-connector-key.php` against the original key before each release signing
(a 5-second check that the right key is mounted).

## 10. Short checklist (Owner)

1. [ ] A: original key verifies against the pinned fingerprint (4).
2. [ ] B, C: key files placed in the offline folder, formats OK, KCVs written down (4).
3. [ ] Two independently encrypted archives, `7z t` OK, SHA-256 recorded (5).
4. [ ] Archive 1 + envelope P2 at location X; archive 2 + envelope P1 at location Y;
       P1 and P2 in the password manager (5).
5. [ ] SSE-C canary written and hash recorded, or "format-checked only" noted (6.C).
6. [ ] Recovery test A, B, C from a copy passed (6).
7. [ ] Scratch folder and `sse.raw` gone, no key file or archive in the repository
       checkout or a synced folder, register updated, next test date set (6.D, 9).

## Glossary (angol - magyar)

| English | Magyar |
|---|---|
| private key | privát kulcs |
| public key / pin | nyilvános kulcs / rögzített (pinelt) kulcs |
| fingerprint | ujjlenyomat |
| key check value (KCV) | kulcs-ellenőrző érték |
| encrypted copy | titkosított másolat |
| recovery test | visszaállítási teszt |
| passphrase | jelmondat |
| rotation | kulcscsere |
| loss / compromise | elvesztés / kompromittálódás |
| register | nyilvántartás |
