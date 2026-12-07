# Owner key custody runbook

Step-by-step procedure for the Owner to keep the three irreplaceable secrets safe,
and to **prove** that the saved copies work. Written in plain English on purpose
(a short Hungarian glossary is at the end). Nothing here needs production access
except the two optional S3 read tests, which use the Owner's own provider
credentials. This document and its helper scripts contain no key material; never
paste a key, passphrase or KCV-less screenshot into chat, issues, CI or Git.

**Status of this runbook:** delivered as procedure + tooling. Whether the Owner has
executed it (and when) is recorded only in the Owner's own custody register
(section 9), not in the repository.

## 1. What is covered

| # | Key | Used for | Lives where today | If lost |
|---|---|---|---|---|
| A | **Connector update key** (Ed25519 private key; public pin fingerprint `4eed45923f829f169e9af867809391af319fc5cfd45a56a45bf5649a86437bd2`) | Signing Connector release ZIPs (`php artisan connector:sign`) | Offline with the Owner (Windows). Never on a server. | Cannot sign updates (section 8.A) |
| B | **Platform backup key** (keyring entry, key ID `k1`; `PLATFORM_DB_BACKUP_ENCRYPTION_KEYRING` / `..._CURRENT_KEY_ID`) | Encrypts and authenticates platform **database** backups | Server environment (secret store) + must exist off-host | Platform DB backups unreadable (8.B) |
| C | **Customer backup SSE-C key** (`BACKUP_S3_SSE_C_KEY`, 64 hex characters = 32 bytes) | Hetzner S3 server-side encryption of customer backup objects | Server environment + must exist off-host | Customer backups unreadable (8.C) |

Out of scope here (see [PLATFORM_DISASTER_RECOVERY.md](PLATFORM_DISASTER_RECOVERY.md)):
Laravel `APP_KEY`, S3 access keys, Stripe, mail and deployment credentials. Apply the
same pattern to them.

The provider does **not** store keys B and C. If every copy is lost, no one, including
the provider, WP CareGrid and this repository, can recover the data.

## 2. Rules

1. A key counts as escrowed only when **two independent encrypted copies exist in two
   physical places AND a recovery test passed** (sections 5-6). Until then it is "not escrowed".
2. Never keep the key and its passphrase in the same place. The passphrase is stored in
   the Owner's password manager **and** on paper in a sealed envelope kept with copy 2.
3. Never test with the only copy: always test with a *copy* restored to a scratch folder.
4. Helper scripts print only exit codes and public facts (public-key fingerprint, a key
   check value). They never print a key.
5. Do not generate new keys on production or on a networked shared machine.
6. Nothing in this runbook rotates, replaces or deletes a production key.

### Key check value (KCV)

For keys B and C the helper prints a **KCV**: 12 hex characters of a domain-separated
SHA-256 of the key. It cannot be reversed into the key, and it lets you confirm that a
restored copy is the same key as the original. Write the KCV in the custody register
(section 9) at the moment you make the copies. For key A the public-key fingerprint
plays the same role.

## 3. Tools you need

* The repository, a **clean checkout**, on the machine that does the work (offline for A).
* PHP 8.2+ with the `sodium` extension (`php -m | findstr sodium` on Windows). The same
  PHP that ran `scripts/connector/keygen.php`.
* An encryption tool for the copies. This runbook uses **7-Zip** (AES-256, file names
  encrypted) because it exists on Windows; `age -p` or `gpg --symmetric --cipher-algo AES256`
  are equivalent on Linux/macOS.
* Two USB sticks (or two offline media), labelled copy 1 and copy 2, stored in two
  different locations (for example home safe and a bank box or a trusted relative's safe).
* For test C/B (optional S3 reads): AWS CLI v2 and the provider credentials of the
  relevant bucket.

Helper scripts (all in `scripts/key-custody/`):

| Script | Purpose |
|---|---|
| `verify-connector-key.php <keyfile> [--expect-fingerprint hex] [--pins file]` | Checks format, matches the pinned public key, signs and verifies a throwaway message |
| `verify-backup-key.php sse-c <hexfile> [--expect-kcv kcv]` | Validates the SSE-C key format, prints its KCV |
| `verify-backup-key.php sse-c-raw <hexfile> <rawout>` | Writes the 32 raw bytes into a new 0600 file for `aws ... fileb://` |
| `verify-backup-key.php keyring <ringfile> <key-id> [--expect-kcv kcv]` | Validates a platform keyring entry, prints its KCV |
| `verify-backup-key.php platform-artifact <ringfile> <key-id> <artifact> [--expect-sha256 hex]` | Decrypts and authenticates a platform backup artifact in streaming mode, prints only size and plaintext SHA-256 |

Exit codes: `0` success, `2` wrong usage, `3` file missing/unsafe permissions,
`4` wrong key format, `5` mismatch or authentication failure. CI runs
`scripts/tests/key-custody-test.py`.

## 4. Getting the key file in place (once)

### A. Connector update key

The private key was created offline by the Owner with `scripts/connector/keygen.php`
and is a one-line base64 file (for example `connector.key`) on the Windows release
workstation. Work from that file. If the file does not exist any more, go to 8.A.

First check the original **before** copying it:

```powershell
php scripts\key-custody\verify-connector-key.php D:\offline\connector.key --expect-fingerprint 4eed45923f829f169e9af867809391af319fc5cfd45a56a45bf5649a86437bd2
```

Expect `OK connector key verified ...` and exit code 0 (`echo $LASTEXITCODE`). If it is not
0, stop: do not make copies of a key that does not match the pinned fingerprint.

Restrict the file to your own Windows account:

```powershell
icacls D:\offline\connector.key /inheritance:r /grant:r "$($env:USERNAME):(R)"
```

### B and C. Platform key `k1` and the SSE-C key

These two exist in the production secret store. **Do not read them from production for
this runbook.** The safe source is the place where they were originally generated or
last stored by the Owner (password manager entry, offline note). Put each into its own
file on the offline workstation:

* `sse-c.key`: one line of exactly 64 hex characters.
* `platform-keyring.json`: the JSON map, for example `{"k1":"<base64 of 32 bytes>"}`
  (same shape as `PLATFORM_DB_BACKUP_ENCRYPTION_KEYRING`). If several key IDs are in use,
  keep all of them in the same file: every historical key needed for retained artifacts
  must stay recoverable.

If the **only** copy of a key is the server environment, copying it out is a production
secret retrieval and must follow the Owner's approved break-glass process (the deployment
rules forbid ad-hoc production access). Until then record "not escrowed" in the register.

Check the format and note the KCV:

```bash
php scripts/key-custody/verify-backup-key.php sse-c sse-c.key
php scripts/key-custody/verify-backup-key.php keyring platform-keyring.json k1
```

Each prints `OK ...; KCV <12 hex>`. Write the KCVs into the register. If the server holds
a key whose KCV you can compare (via a break-glass check by the person authorised to read
it), the two KCVs must be identical.

## 5. Making the encrypted copies

Do this on the offline workstation. Use a long random passphrase (at least 6 random
words or 20 characters) generated by the password manager; one passphrase per archive.

```powershell
$7z = "C:\Program Files\7-Zip\7z.exe"
# Bundle: the key files plus the (non-secret) custody register. -mhe=on hides file names.
& $7z a -t7z -m0=lzma2 -mx=1 -mhe=on -p key-custody-YYYYMMDD.7z D:\offline\connector.key D:\offline\sse-c.key D:\offline\platform-keyring.json
```

`-p` without a value makes 7-Zip ask for the passphrase interactively, so it never lands
in shell history. Then:

1. **Test the archive structure:** `& $7z t key-custody-YYYYMMDD.7z -p` (enter passphrase) must report `Everything is Ok`.
2. **Record the archive hash** and put it in the register:
   `Get-FileHash key-custody-YYYYMMDD.7z -Algorithm SHA256`. (Linux: `sha256sum`.)
3. **Copy 1:** copy the archive to USB stick 1. **Copy 2:** copy the *same bytes* to USB
   stick 2 and compare `Get-FileHash` on both.
4. Passphrase: password manager entry + sealed paper envelope with copy 2. Label the
   sticks only "backup 1/2, date"; never write "keys" or the passphrase on them.
5. Remove the working files from the workstation **only after section 6 passed**, keeping
   the original `connector.key` where it lives for signing.
6. Storage hygiene: sticks are offline, not left plugged in, and are re-copied to fresh
   media every 3 years (USB flash loses data when unpowered for years).

## 6. Recovery test (do it right after the copies, then on the schedule in section 9)

The test proves, from the **copy only**, that the key restores and works. Use a scratch
folder that is deleted afterwards. Preferred: an offline machine or an encrypted/RAM
disk. Note that deleting a file on an SSD does not guarantee erasure, so do not test on a
shared or synced folder (OneDrive, Dropbox, Google Drive backup).

```powershell
$scratch = "$env:TEMP\kc-test-$(Get-Random)"
New-Item -ItemType Directory $scratch | Out-Null
& $7z x -o"$scratch" E:\key-custody-YYYYMMDD.7z -p    # E: = copy 2 (use copy 1 next time)
```

### 6.A Connector key: sign and verify a throwaway message against the pin

```powershell
php scripts\key-custody\verify-connector-key.php "$scratch\connector.key" --expect-fingerprint 4eed45923f829f169e9af867809391af319fc5cfd45a56a45bf5649a86437bd2
echo $LASTEXITCODE        # must be 0
```

What it proves: the restored file is a well-formed Ed25519 secret key; its public half is
the key pinned in `wordpress/wp-caregrid-connector/update-keys.json` (so it matches what
every installed Connector trusts); a fresh random message signed with it verifies against
the **pinned** public key and fails when altered. No release is signed or released.
Optionally also `cmp` the restored file with the working original (bytes identical).

### 6.B Platform key `k1`: format, KCV, and decrypt a real artifact

```bash
php scripts/key-custody/verify-backup-key.php keyring "$SCRATCH/platform-keyring.json" k1 --expect-kcv <kcv from register>
```

Then prove the key actually opens a platform backup. Download **one recent (smallest)
platform database backup artifact** with the Owner's own read credentials (placeholders
below; take the object key from Owner → Infrastructure → Platform Backups, or list the
bucket). The artifact is already client-side encrypted, so it is safe to hold briefly:

```bash
aws s3api get-object --endpoint-url https://<hetzner-endpoint> --bucket <platform-backup-bucket> \
    --key '<artifact object key>' "$SCRATCH/artifact.enc" >/dev/null
php scripts/key-custody/verify-backup-key.php platform-artifact "$SCRATCH/platform-keyring.json" k1 "$SCRATCH/artifact.enc"
```

Expected: `OK decrypted and authenticated: <n> bytes, plaintext sha256 ...`, exit 0. Each
frame is authenticated (AEAD): success is only possible with the exact original key,
and nothing is written to disk in plaintext; only the size and hash are printed. Exit
`5` means wrong key or damaged artifact. (Try a second artifact before concluding that
the key is wrong; a single artifact can be damaged.) If the artifact's key ID differs
from `k1`, use the matching ID from the keyring.

### 6.C SSE-C key: canary object (write once, read from the copy later)

SSE-C has no tag you can inspect, so prove equality with a **canary object** that is
written once with the live key and later read with the restored copy.

*Once, when the copies are made* (using the original key file):

```bash
printf 'wpcaregrid key custody canary %s\n' "$(date -u +%F)" > canary.txt
sha256sum canary.txt                         # record in register
php scripts/key-custody/verify-backup-key.php sse-c-raw sse-c.key sse.raw   # new 0600 file
aws s3api put-object --endpoint-url https://<hetzner-endpoint> --bucket <customer-backup-bucket> \
    --key '_key-custody/canary.txt' --body canary.txt \
    --sse-customer-algorithm AES256 --sse-customer-key fileb://sse.raw
rm -f sse.raw
```

Use the prefix `_key-custody/`, **outside** the application's backup prefix, so storage
reconciliation never treats it as a customer backup. It holds no customer data.

*Every recovery test* (using the key restored from the copy):

```bash
php scripts/key-custody/verify-backup-key.php sse-c "$SCRATCH/sse-c.key" --expect-kcv <kcv from register>
php scripts/key-custody/verify-backup-key.php sse-c-raw "$SCRATCH/sse-c.key" "$SCRATCH/sse.raw"
aws s3api get-object --endpoint-url https://<hetzner-endpoint> --bucket <customer-backup-bucket> \
    --key '_key-custody/canary.txt' --sse-customer-algorithm AES256 \
    --sse-customer-key fileb://"$SCRATCH/sse.raw" "$SCRATCH/canary.out" >/dev/null
sha256sum "$SCRATCH/canary.out"              # must equal the register value
```

The read must succeed and the hash must match. Optional negative check: the same `get-object`
without the SSE-C options (or with a random 32-byte file) must be refused by the provider.

Caveat: [BACKUP_ENGINE.md](BACKUP_ENGINE.md) records that SSE-C against Hetzner Object
Storage has not had a real-provider E2E yet. If the **put** of the canary is rejected by
the provider, stop and report that finding; it is a provider-compatibility question, not a
key failure, and the KCV comparison remains the interim proof of key identity.

### 6.D Finish

```powershell
Remove-Item -Recurse -Force $scratch
```

Record in the register: date, which copy was tested, who, result, KCVs/fingerprint seen.
A failed test is an incident: do not rely on that copy, make a new copy from the original
(section 5), and test again.

## 7. Rotation

Rotate on **compromise or suspected compromise**, on loss of a copy-holder's trust, or
on an Owner-approved schedule. Rotation never deletes the old material first.

* **A. Connector key.** Per [CONNECTOR_UPDATES.md](CONNECTOR_UPDATES.md): (1) generate the new
  key offline (`scripts/connector/keygen.php`), escrow and test it (sections 4-6); (2) sign a
  release with the **old** key whose `update-keys.json` pins **both** public keys; (3) wait
  until the sites run it; (4) sign later releases with the new key; (5) drop the old pin in a
  later signed release. Pin changes always need a new Connector release. After a
  *compromise* the old key is not trustworthy: set `CONNECTOR_UPDATE_ENABLED=false`
  first, then plan manual bootstrap installs of a release pinning only the new key.
* **B. Platform key.** The keyring supports several IDs: add `k2` to the keyring, set
  `PLATFORM_DB_BACKUP_ENCRYPTION_CURRENT_KEY_ID=k2`, **keep `k1` in the keyring and in
  escrow** until every artifact encrypted under `k1` has expired by retention, take and
  verify a fresh backup under `k2`, then update escrow (new archive, new KCVs, new test).
  Remove `k1` only after that retention window and an Owner decision.
* **C. SSE-C key.** The application reads one key (`BACKUP_S3_SSE_C_KEY`) for all objects.
  Objects encrypted under the old key cannot be read after the configuration changes, so
  **do not change this value** unless old backups are re-encrypted first (S3 CopyObject can
  re-encrypt SSE-C to a new key) or accepted as lost. Re-keying needs its own reviewed
  milestone (there is no key ID per object). Until then, rotation = keep the key, keep escrow tested.

After any rotation: new encrypted archive, new copy 1/2, new KCVs in the register, fresh
recovery test. Destroy superseded archives only after the new one is tested.

## 8. If a key is lost

Order of action for every case: stop making assumptions, look for any copy (both sticks,
password manager, old workstation, the original `.env`/secret store), run section 6 on
whatever is found. Do not publish customer-facing claims about recovery you have not tested.

**A. Connector update key lost (or stolen).**
* Installed Connectors keep working. Only **signing** is affected: no new automatic update
  can be signed, so updates cannot reach sites. Outdated connectors remain subject to the
  existing compatibility policy.
* The pinned public key is compiled into every installed plugin; a new key cannot be
  introduced through the update channel (server metadata cannot change trust roots).
* Recovery: generate a new keypair offline, pin its public key in a **new Connector
  release** (version bump, reviewed), sign it with the new key, and install it **manually
  once on every site** (as was done for 0.4.11). Later releases update automatically again.
* If the key may be stolen rather than lost, also set `CONNECTOR_UPDATE_ENABLED=false` and
  treat any ZIP signed with the old key as untrusted until the new release is installed.

**B. Platform backup key lost.**
* Existing platform DB backup artifacts and their manifests (HMAC bound to the key)
  cannot be decrypted or authenticated by anyone. The running platform is unaffected.
* Immediately create a new key ID and take a fresh verified platform backup (section 7.B),
  so the recovery point loses no more than the gap. Older artifacts are lost data; do not
  delete them until you are sure no copy of the key exists.
* Note any disaster-recovery objective in
  [PLATFORM_DISASTER_RECOVERY.md](PLATFORM_DISASTER_RECOVERY.md) is unmet until a new
  backup verifies.

**C. SSE-C key lost.**
* Every customer backup object encrypted with it is **permanently unreadable**: restore,
  verification, customer downloads and storage reconciliation of those objects fail. The
  provider cannot help.
* Stop using the lost key's objects as recovery points. Configure a new key and take new
  full backups of every site so protection resumes; tell affected customers honestly that
  earlier backups are unavailable (use the customer-communication rules in CLAUDE.md:
  concrete, no claims of recovery that do not exist).
* Do not paste or guess partial keys; a key that is "almost" right is useless.

## 9. Custody register (non-secret) and schedule

Keep a register on paper or in the password manager (never in Git). One row per key:

| Field | Example |
|---|---|
| Key | A Connector update key / B platform `k1` / C SSE-C |
| Identifier | A: fingerprint `4eed4592...`; B, C: KCV `xxxxxxxxxxxx` |
| Created | date, by whom |
| Archive | file name, SHA-256, date |
| Copy 1 / Copy 2 location | e.g. "home safe" / "bank box" |
| Passphrase location | password manager + envelope with copy 2 |
| Canary (C) | object key `_key-custody/canary.txt`, SHA-256 |
| Last recovery test | date, copy tested, result |
| Next test due | date |

Schedule: test right after creating the copies; then **every 6 months**, after any
workstation/OS replacement, after any rotation, before the first signed production
release, and after anyone with access to a copy leaves. Alternate copy 1 and copy 2.
Run `verify-connector-key.php` from the original key before each release signing
(a 5-second check that the right key is mounted).

## 10. Short checklist (Owner)

1. [ ] A: original key verifies against the pinned fingerprint (4).
2. [ ] B, C: key files placed, formats OK, KCVs written down (4).
3. [ ] Encrypted archive created, `7z t` OK, SHA-256 recorded (5).
4. [ ] Copy 1 and copy 2 on two media, in two places, identical hashes (5).
5. [ ] Passphrase in password manager and in a sealed envelope with copy 2 (5).
6. [ ] SSE-C canary written, hash recorded (6.C).
7. [ ] Recovery test A, B, C from a copy passed (6).
8. [ ] Scratch folder deleted, register updated, next test date set (6.D, 9).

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
