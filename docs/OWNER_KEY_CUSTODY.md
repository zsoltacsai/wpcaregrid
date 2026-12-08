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
| D | **Laravel `APP_KEY`** (`base64:` + 32 bytes, `APP_KEY` in the server `.env`) | Encrypts database fields: staff MFA secrets and recovery codes, invoice intent snapshots, Stripe webhook payloads, tax identifiers, Owner-managed integration credentials | Server `.env` only (generated once by `key:generate`) + **must exist off-host** | The platform DB restores, but those fields are unreadable: staff re-enrol MFA, integration credentials are re-issued, stored webhook payloads and invoice snapshots are lost (see [PLATFORM_DR_DRILL_2026-12-08.md](PLATFORM_DR_DRILL_2026-12-08.md), added in PR #570) |

**`APP_KEY` was not escrowed until the 2026-12-08 drill found it.** Add it to the same two archives as key D. The person who may read the server value writes only the line into a new owner-only file on the server (`grep '^APP_KEY=' <app path>/.env > /root/appkey.txt`, mode 0600), copies it to the offline machine, runs `shred -u` on the server copy, runs `php verify-backup-key.php app-key <file>` (prints the format result and the KCV, never the key), puts the file into both archives and records the KCV in the register. Never rotate `APP_KEY` as a routine step: existing ciphertext does not follow a new key.
Out of scope here: S3 access keys, Stripe, mail and deployment credentials.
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
7. The custody procedure (sections 4-6) never rotates, replaces or deletes a production
   key. Section 7 describes the separate, Owner-approved rotation procedure.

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
  are equivalent on Linux/macOS (6.L assumes `7z`, or `7zz` on macOS).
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
| `verify-backup-key.php app-key <file> [--expect-kcv kcv]` | Validates a Laravel `APP_KEY` file (`APP_KEY=base64:...` or `base64:...`, 32 bytes), prints its KCV |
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

Restrict the custody folder and **every** key file (including the raw SSE-C file while it
exists) to your own account. The helpers enforce 0600 only on Linux/macOS and cannot check
Windows ACLs, so on Windows this is a manual step. Run it **after creating each file**
(section 4/5), not before. `/inheritance:r` removes only inherited entries, so `/reset`
first clears explicit entries a copy may have carried over:

```powershell
$me = "$($env:USERDOMAIN)\$($env:USERNAME)"
function Restrict-Custody($path, $grant) {                      # stops on the first icacls failure
    icacls "$path" /reset | Out-Null;                                   if ($LASTEXITCODE -ne 0) { throw "icacls /reset failed: $path" }
    icacls "$path" /inheritance:r /grant:r "${me}:$grant" | Out-Null;   if ($LASTEXITCODE -ne 0) { throw "icacls grant failed: $path" }
}
Restrict-Custody $off "(OI)(CI)(F)"                             # the folder, once
Restrict-Custody "$off\connector.key" "(R)"
# repeat Restrict-Custody for sse-c.key, platform-keyring.json, sse.raw and the archives
icacls "$off\connector.key"                                    # check: only your account is listed
```

On Linux/macOS the equivalent is `chmod 700 "$OFF"` and `chmod 600` on each file (see
the preparation note in section 4).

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

*Linux/macOS:* the helpers refuse key files readable by group/others (exit 3). Right where
a key file is created or copied into `$OFF` (this key, and the two below), run
`umask 077; chmod 700 "$OFF"; chmod 600 "$OFF"/connector.key` (and `sse-c.key`,
`platform-keyring.json` once they exist), and use `php "$REPO/scripts/key-custody/..."`
in place of the `$repo\...` paths. Windows: the `icacls` step in section 3.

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

Restrict both files now (Windows: `icacls` in section 3; Linux/macOS:
`chmod 600 "$OFF"/sse-c.key "$OFF"/platform-keyring.json`), then check the format and note
the KCV (each prints `OK ...; KCV <12 hex>`):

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

1. **Test:** `& $7z t "$off\key-custody-N-YYYYMMDD.7z"` (no `-p`: 7-Zip 26 prompts for the
   password; a bare `-p` on `t`/`l`/`x` means an *empty* password and fails; type its
   passphrase) must report `Everything is Ok`.
   **Negative check:** run `& $7z l "$off\key-custody-N-YYYYMMDD.7z"` and press Enter at the
   prompt: it must **fail** ("Wrong password"). If it lists the files, the archive has an
   empty passphrase: delete it and create it again, typing a real passphrase (7-Zip accepts
   an empty one when you press Enter at the `a` prompt).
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

Use **one PowerShell window for the whole of section 6**. First define the variables of
section 3 in it (`$repo`, `$off`, `$7z`, `$fp`; they are **not** remembered from earlier
windows). They must stay defined until 6.D. The scratch folder is removed in the explicit
last step, 6.D; do not skip it.

```powershell
$me = "$($env:USERDOMAIN)\$($env:USERNAME)"
$scratch = "$off\kc-test-$(Get-Random)"
New-Item -ItemType Directory $scratch | Out-Null
icacls "$scratch" /inheritance:r /grant:r "${me}:(OI)(CI)(F)"
if ($LASTEXITCODE -ne 0) { throw "icacls failed on the scratch folder: do not extract" }
& $7z x "-o$scratch" E:\key-custody-2-YYYYMMDD.7z     # E: = the stick under test; asks for the passphrase (no -p)
```

Then run 6.A, then (optionally) 6.B and 6.C, then **6.D (cleanup)**. If the window was
closed, define `$off` again and set `$scratch` from the folder that is left over
(`Get-ChildItem $off -Directory -Filter 'kc-test-*'` lists them; if there is exactly one:
`$scratch = (Get-ChildItem $off -Directory -Filter 'kc-test-*').FullName`), then run 6.D.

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
(try a second artifact before concluding the key is wrong). If the manifest's key ID
(`encryption.key_id`; the helper does not read the manifest, use
`php artisan platform:database-backup-verify` or the platform backups page to see it) is
not `k1`, use the matching ID from the keyring. **Scope:** this proves the artifact
decrypts; it does not check the artifact's manifest HMAC (the application's own
verification does that).

### 6.C SSE-C key: canary object (**optional provider test; writes one canary object once**)

SSE-C has no tag you can inspect, so prove equality with a **canary object** written once
with the live key and later read with the key restored from the copy. The canary holds no
customer data and lives under `_key-custody/`, **outside** the application's backup
prefix, so storage reconciliation never treats it as a customer backup.

*Once, when the copies are made* (original key in `$off`; this block has its own `try/finally`, which removes the raw key at once):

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

*Every recovery test* (key restored from the copy, in the scratch folder of section 6):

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

### 6.L The whole recovery test on Linux (bash, self-contained)

The PowerShell blocks above are for Windows. On **Linux** use this single block instead. It
sets every variable itself, stops at the first error, and refuses to run if the scratch folder
cannot be created or lies inside the repository. Archives made on Windows lose POSIX modes
on extraction, and the helpers refuse key files that group/others can read, so the `chmod 600`
line is **required**.

**Edit these lines first.** `OFF`, `REPO`, `FP`, `ARCHIVE` (the stick under test, as a path)
are always needed. The provider tests are off by default (`PROVIDER=no` leaves the key
"format-checked only", rule 1); set `PROVIDER=yes` and replace **all** of `KCV_B`, `KCV_C`,
`ENDPOINT`, `PLATFORM_BUCKET`, `ARTIFACT_KEY`, `CUSTOMER_BUCKET` (the block refuses to
continue while any still contains `<`). With `PROVIDER=no` the KCVs are **not** compared:
the format checks print them and you compare them with the register by eye.

*Testing a rotation archive (section 7):* the block REQUIRES the files named by
`CONNECTOR_FILE`, `KEYRING_FILE` and `sse-c.key`, and ignores the other files in the archive
(check those with `7z l`, see section 7). Set `CONNECTOR_FILE=connector-new.key` and `PINS=/abs/new-pins.json`
(with `FP` = the new fingerprint) for 7.A, and `KEYRING_FILE=platform-keyring-new.json`
with `KEY_ID=k1` and then again with `KEY_ID=k2` for 7.B (both IDs live in the new keyring).

*macOS:* the block works unchanged apart from tools: it uses `7zz` (`brew install sevenzip`)
when `7z` is absent and `shasum -a 256` when `sha256sum` is absent. `aws` and `php` must be
installed on either system. It has been executed on Linux only.

```bash
set -euo pipefail
OFF=/mnt/offline                       # absolute, outside the repository, not a synced folder
REPO=/path/to/wpcaregrid               # checkout: scripts only
FP=4eed45923f829f169e9af867809391af319fc5cfd45a56a45bf5649a86437bd2
ARCHIVE="/media/usb2/key-custody-2-YYYYMMDD.7z"   # the stick under test
PROVIDER=no                            # yes = also run the optional provider tests
CONNECTOR_FILE=connector.key           # rotation 7.A: connector-new.key (and set PINS)
PINS=                                  # rotation 7.A: absolute path of the temporary pin file
KEYRING_FILE=platform-keyring.json     # rotation 7.B: platform-keyring-new.json
KEY_ID=k1                              # rotation 7.B: k2
KCV_B='<kcv of platform key from register>'
KCV_C='<kcv of SSE-C key from register>'
ENDPOINT='<hetzner-endpoint>'
PLATFORM_BUCKET='<platform-backup-bucket>'
ARTIFACT_KEY='<artifact object key>'
CUSTOMER_BUCKET='<customer-backup-bucket>'

case "$OFF$REPO" in /*/*) ;; *) echo "OFF and REPO must be absolute paths" >&2; exit 1;; esac
[ -d "$OFF" ] && [ -f "$ARCHIVE" ] && [ -d "$REPO/scripts/key-custody" ] || { echo "OFF, ARCHIVE or REPO is wrong" >&2; exit 1; }
if [ "$PROVIDER" = yes ]; then
    case "$KCV_B$KCV_C$ENDPOINT$PLATFORM_BUCKET$ARTIFACT_KEY$CUSTOMER_BUCKET" in
        *'<'*) echo "replace every <placeholder> or set PROVIDER=no" >&2; exit 1;; esac
fi
SEVENZ="$(command -v 7z || command -v 7zz)" || { echo "7-Zip not found" >&2; exit 1; }
SHA256() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }

umask 077
SCRATCH="$(mktemp -d "$OFF/kc-test-XXXXXX")"
[ -n "$SCRATCH" ] && [ -d "$SCRATCH" ] || { echo "no scratch folder" >&2; exit 1; }
trap 'rm -rf "$SCRATCH"' EXIT          # also removes the raw SSE-C key below
REAL_SCRATCH="$(cd "$SCRATCH" && pwd -P)"; REAL_REPO="$(cd "$REPO" && pwd -P)"   # resolves symlinks
case "$REAL_SCRATCH" in "$REAL_REPO"|"$REAL_REPO"/*) echo "scratch is inside the repository" >&2; exit 1;; esac
if command -v git >/dev/null && [ "$(git -C "$SCRATCH" rev-parse --is-inside-work-tree 2>/dev/null)" = true ]; then
    echo "scratch is inside a Git work tree" >&2; exit 1       # any checkout or worktree, not only $REPO
fi
case "$CONNECTOR_FILE$KEYRING_FILE" in */*|*..*) echo "CONNECTOR_FILE/KEYRING_FILE are plain file names inside the archive" >&2; exit 1;; esac
"$SEVENZ" x -o"$SCRATCH" "$ARCHIVE"    # asks for the passphrase
for f in connector.key connector-new.key sse-c.key platform-keyring.json platform-keyring-new.json; do
    if [ -f "$SCRATCH/$f" ]; then chmod 600 "$SCRATCH/$f"; fi
done
ls "$SCRATCH"                          # the archive must hold every key you expect
for f in "$CONNECTOR_FILE" "$KEYRING_FILE" sse-c.key; do   # the files under test are REQUIRED
    [ -f "$SCRATCH/$f" ] || { echo "missing in archive: $f (an incomplete or wrong archive is a FAILED test)" >&2; exit 1; }
done
H="$REPO/scripts/key-custody"

PIN_ARGS=(); [ -z "$PINS" ] || PIN_ARGS=(--pins "$PINS")
CHECKS=0
php "$H/verify-connector-key.php" "$SCRATCH/$CONNECTOR_FILE" ${PIN_ARGS[@]+"${PIN_ARGS[@]}"} --expect-fingerprint "$FP"   # 6.A
CHECKS=$((CHECKS+1))
if [ "$PROVIDER" = yes ]; then
    php "$H/verify-backup-key.php" keyring "$SCRATCH/$KEYRING_FILE" "$KEY_ID" --expect-kcv "$KCV_B"   # 6.B
    CHECKS=$((CHECKS+1))
    aws s3api get-object --endpoint-url "https://$ENDPOINT" --bucket "$PLATFORM_BUCKET" \
        --key "$ARTIFACT_KEY" "$SCRATCH/artifact.enc" >/dev/null
    php "$H/verify-backup-key.php" platform-artifact "$SCRATCH/$KEYRING_FILE" "$KEY_ID" "$SCRATCH/artifact.enc"
    CHECKS=$((CHECKS+1))

    php "$H/verify-backup-key.php" sse-c "$SCRATCH/sse-c.key" --expect-kcv "$KCV_C"                    # 6.C
    CHECKS=$((CHECKS+1))
    php "$H/verify-backup-key.php" sse-c-raw "$SCRATCH/sse-c.key" "$SCRATCH/sse.raw"
    aws s3api get-object --endpoint-url "https://$ENDPOINT" --bucket "$CUSTOMER_BUCKET" \
        --key '_key-custody/canary.txt' --sse-customer-algorithm AES256 \
        --sse-customer-key fileb://"$SCRATCH/sse.raw" "$SCRATCH/canary.out" >/dev/null
    SHA256 "$SCRATCH/canary.out"       # must equal the register value
    CHECKS=$((CHECKS+1))
else
    # format-checked only; compare the printed KCVs with the register by eye
    php "$H/verify-backup-key.php" keyring "$SCRATCH/$KEYRING_FILE" "$KEY_ID"; CHECKS=$((CHECKS+1))
    php "$H/verify-backup-key.php" sse-c "$SCRATCH/sse-c.key"; CHECKS=$((CHECKS+1))
fi
[ "$CHECKS" -ge 3 ] || { echo "too few checks ran ($CHECKS): the test FAILED" >&2; exit 1; }
if [ "$PROVIDER" = yes ]; then
    echo "recovery test finished: $CHECKS checks passed; scratch folder is removed on exit"
else
    echo "recovery test finished: $CHECKS FORMAT checks passed (KCVs not compared, no provider test); compare the printed KCVs with the register; scratch folder is removed on exit"
fi
```

Linux equivalent of the Windows `icacls` step for every key file in `$OFF` (also the
originals and the archives): `chmod 600 "$OFF"/*.key "$OFF"/platform-keyring.json "$OFF"/key-custody-*.7z`
and keep `$OFF` itself `chmod 700`. To write the canary in 6.C on Linux use the same
`sse-c-raw` / `aws s3api put-object ... --body canary.txt` pair with
`--sse-customer-key fileb://"$OFF/sse.raw"` and `trap 'rm -f "$OFF/sse.raw"' EXIT`.

### 6.D Finish

**Windows: this is the cleanup step, run it even when a test failed:**

```powershell
Remove-Item -Recurse -Force $scratch
Test-Path $scratch        # must print False (this also removes sse.raw and canary.out)
```

On Linux the `trap` in 6.L already removed the scratch folder; confirm it and `sse.raw` are
gone. Record in the register: date, which archive was tested, who, result, KCVs/fingerprint
seen. A failed test is an incident: do not rely on that copy, make a new archive from the
original (section 5), and test again.

## 7. Rotation

Rotate on **compromise or suspected compromise**, on loss of trust in a copy-holder, or on
an Owner-approved schedule. Rotation never deletes the old material first.

* **A. Connector key.** Per [CONNECTOR_UPDATES.md](CONNECTOR_UPDATES.md): (1) generate the
  new key offline in `$off` (`php "$repo\scripts\connector\keygen.php" "$off\connector-new.key"`
  prints its public key; the script refuses relative paths and anything inside a checkout);
  (2) escrow it. **Every new rotation archive must contain ALL current keys**, not only the
  rotated one: the old and new Connector keys (both stay valid while the dual pin lasts),
  `sse-c.key` and the keyring. Otherwise destroying the superseded archives would drop the
  unchanged keys from escrow. Every expected file must exist: the block below stops if one is missing (a lost key must
  never silently disappear from an archive), then lists the result (keep the old archives
  until the new ones are tested and listed):
  ```powershell
  # 7.B: set $withNewRing = $true once platform-keyring-new.json exists, so the archives contain it
  $withNewRing = $false
  $names = 'connector.key','connector-new.key','sse-c.key','platform-keyring.json'
  if ($withNewRing) { $names += 'platform-keyring-new.json' }
  $set = $names | ForEach-Object { "$off\$_" }
  $missing = @($set | Where-Object { -not (Test-Path $_) })
  if ($missing.Count -eq 0) {
      & $7z a -t7z -m0=lzma2 -mx=1 -mhe=on -p "$off\key-custody-1-YYYYMMDD-rot.7z" $set   # type passphrase 1; never press Enter alone
      & $7z a -t7z -m0=lzma2 -mx=1 -mhe=on -p "$off\key-custody-2-YYYYMMDD-rot.7z" $set   # type passphrase 2
      & $7z l "$off\key-custody-1-YYYYMMDD-rot.7z"   # no -p: prompts; must list all of $names; repeat for archive 2
  } else { throw "STOP: missing key file(s): $missing" }   # non-zero outcome: nothing was archived
  # negative check, each archive: 7z l, press Enter at the prompt: must fail (empty passphrase otherwise)
  ```
  On Linux/macOS the same step (`NEW_RING=yes` for 7.B; `7z` asks for the passphrase, never pass it as an argument):
  ```bash
  set -euo pipefail
  OFF=/mnt/offline; NEW_RING=no; STAMP=YYYYMMDD
  names=(connector.key connector-new.key sse-c.key platform-keyring.json)
  [ "$NEW_RING" = yes ] && names+=(platform-keyring-new.json)
  for f in "${names[@]}"; do [ -f "$OFF/$f" ] || { echo "STOP: missing key file: $f" >&2; exit 1; }; done
  cd "$OFF"
  SEVENZ="$(command -v 7z || command -v 7zz)" || { echo "STOP: 7-Zip (7z or 7zz) not found" >&2; exit 1; }
  "$SEVENZ" a -t7z -m0=lzma2 -mx=1 -mhe=on -p "key-custody-1-$STAMP-rot.7z" "${names[@]}"   # passphrase 1
  "$SEVENZ" a -t7z -m0=lzma2 -mx=1 -mhe=on -p "key-custody-2-$STAMP-rot.7z" "${names[@]}"   # passphrase 2
  "$SEVENZ" l "key-custody-1-$STAMP-rot.7z"   # must list every name; repeat for archive 2
  ```
  with two new passphrases and the same placement rules as section 5, then **test the
  restored copy before pinning** against a temporary pin file and its own fingerprint
  (in section 6, test `connector-new.key` with the temporary pin file and the new fingerprint
  instead of `$fp`; on Linux use the `CONNECTOR_FILE`/`PINS`/`FP` lines of 6.L, which also
  format-check `sse-c.key` and the keyring from the same archive):
  ```powershell
  '{"keys":["<new public key base64>"]}' | Set-Content "$off\new-pins.json"
  php "$repo\scripts\key-custody\verify-connector-key.php" "$off\connector-new.key" --pins "$off\new-pins.json" --expect-fingerprint <new fingerprint>
  ```
  (the default pin file only holds the old key until the dual-pin release is built, and the
  old fingerprint `4eed...` in section 6 applies to the old key only); (3) the dual-pin
  Connector release is a code change with **required test updates**, otherwise CI fails:
  in `tests/Feature/Connector/ConnectorUpdateKeysTest.php`,
  `test_pin_file_ships_exactly_one_canonical_owner_public_key` asserts exactly one pin and
  the constant `OWNER_KEY_FINGERPRINT`. For the dual-pin release change it to
  `assertCount(2, ...)` and check that the set of pin fingerprints is exactly
  `{old, new}` (both listed, nothing else, so a wrong or extra key still fails); when the
  old pin is dropped (step 7) change it back to `assertCount(1, ...)` with the **new**
  fingerprint. Update the same fingerprint in `docs/CONNECTOR_UPDATES.md` (the test checks
  it), `wordpress/tests/Integration/ConnectorUpdaterTest.php`, the `.gitleaks.toml`
  allowlist and this runbook's `$fp`/`FP` lines. Also in
  `wordpress/tests/Integration/ConnectorUpdaterTest.php`,
  `test_shipped_pin_is_the_single_owner_key_and_refuses_other_signatures` has
  `assertCount(1, $keys)` and hashes `$keys[0]`: for the dual-pin release assert 2 pins
  whose fingerprints are exactly `{old, new}`, later 1 pin with the new fingerprint. In
  `docs/CONNECTOR_UPDATES.md` the "One Owner public key is pinned ... exactly one" wording and
  fingerprint table (lines around "Owner key custody and first enablement") must describe the
  dual pin during the transition. `scripts/tests/key-custody-test.py` accepts
  any number of well-formed pins and needs no change; (4) sign a release
  with the **old** key whose `update-keys.json` pins **both** public keys; (5) wait until
  the sites run it; (6) sign later releases with the new key; (7) drop the old pin in a
  later signed release (with the test change above). **Promotion:** only after that last
  release is out and verified, make the new key the standard one: keep the old key as
  `connector-retired.key` until the new standard archives are tested, rename
  `connector-new.key` to `connector.key`, put its fingerprint in `$fp`/`FP` and the register,
  then make fresh standard archives (section 5) and run section 6 against them. Until then
  all section 5/6 commands that name `connector.key` refer to the **old** key. Pin changes always need a new Connector release. After a
  *compromise* the old key is not trustworthy: set `CONNECTOR_UPDATE_ENABLED=false` first,
  then plan manual bootstrap installs of a release pinning only the new key. After the
  rotation, update the fingerprint in this runbook's commands and the register.
* **B. Platform key.** The keyring supports several IDs. (1) Generate `k2` offline **without printing it** and add it to a new keyring file
  (bash / Git Bash; set `OFF` to the absolute offline folder, `/mnt/offline` on Linux or
  `/d/offline` in Git Bash; outside the repository; the old ring stays untouched):
  ```bash
  OFF=/mnt/offline
  php -r '$r=json_decode(file_get_contents($argv[1]),true);is_array($r)&&isset($r["k1"])||exit(1);$r["k2"]=base64_encode(random_bytes(32));
  umask(0077);$h=fopen($argv[2],"x");fwrite($h,json_encode($r,JSON_UNESCAPED_SLASHES)."\n");' \
    "$OFF/platform-keyring.json" "$OFF/platform-keyring-new.json"
  ```
  (the new file holds `k1` **and** `k2`). The command refuses to overwrite: run it **once**;
  a second run stops with a PHP error and leaves the file untouched (delete the new file
  yourself only if it was never used or escrowed). Escrow it with the same "all current
  keys" `$set` archives as 7.A (they include `platform-keyring-new.json` next to the
  connector keys and `sse-c.key`; `7z l` must list every file), then test the **restored**
  new keyring *before* using it: run the check **twice**, once for key ID `k1` and once for
  `k2` (on Linux 6.L with `KEYRING_FILE=platform-keyring-new.json` and `KEY_ID=k1`, then
  `KEY_ID=k2`); (2) set `PLATFORM_DB_BACKUP_ENCRYPTION_CURRENT_KEY_ID=k2` and the new keyring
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
recovery test. Destroy superseded archives only after the new ones are tested **and**
`7z l` shows that they hold every key still in use (all rotation archives follow the
"all current keys" rule above). When the old Connector pin is finally dropped, make fresh
standard archives (section 5) of the then-current files.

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
5. [ ] SSE-C canary written and hash recorded (optional: if skipped, "format-checked only" noted) (6.C).
6. [ ] Recovery test 6.A from a copy passed; 6.B/6.C passed, **or** recorded as skipped
       ("format-checked only", rule 1) (6).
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
