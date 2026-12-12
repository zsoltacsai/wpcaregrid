# Production shared-vendor refresh (runbook)

**Legacy, superseded for vendor generations.** Use the [B5 runbook](PRODUCTION_VENDOR_GENERATIONS_RUNBOOK.md)
for N0–N5. Do not perform the historical shared-vendor swap for the #601 lock.
The original procedure remains here for the 2026-12-09 evidence.

Status: **executed once on production, 2026-12-09** (swap 16:05 CET, 87 → 97 packages, new tree `94a04109…`; the
first 97-package release deployed afterwards was `c2c8e05e`, not `e64901e3`, because the helper only releases the
current primary head). Record: docs/PROJECT_STATUS.md. Every root step of a later refresh needs an explicit Owner GO
for the exact digests named in it.

Host facts: the production PHP-FPM unit is **`wpcaregrid-production-php8.5-fpm.service`**; the distro unit
`php8.5-fpm` is disabled on the host and must not be used. The only rollback section is 6.3 (there is no 6.5).

Tools in this repository:

- `scripts/build_production_vendor.py`: deterministic off-host build (refuses root, never contacts the host).
- `scripts/production_vendor_refresh_check.py`: read-only checker, stdlib only, mirrors the helper 2.1.41 rules.
- Helper 2.1.41: [PRODUCTION_HELPER_INSTALL_2_1_41.md](PRODUCTION_HELPER_INSTALL_2_1_41.md).
- Vendor generations (#595, not used on the host yet): format and the `packages-digest`, `generation`, `bridge-v2`
  subcommands in [PRODUCTION_VENDOR_GENERATION_FORMAT.md](PRODUCTION_VENDOR_GENERATION_FORMAT.md). The build also
  writes `generation.json` and `packages_sha256`; this runbook does not use them.

## 1. Why this is needed

Release `e64901e3` (#575-#583) adds `minishlink/web-push` and 9 dependencies (#581). Its `composer.lock` has 97
runtime packages; the live shared vendor has 87. The change is purely additive: no locked package was removed or
changed (`production_vendor_refresh_check.py lock-diff`). New top-level vendor names: `minishlink`, `php-http`,
`spomky-labs`, `web-token` (`symfony/polyfill-php83` lands under the existing `symfony/`).

The same blocker already held back the Laravel 13.45.0 lock in `3e736b7b` ("Hold composer.lock at the production
shared-vendor version until the shared vendor is refreshed"); it is an open item in docs/PROJECT_STATUS.md.

## 2. What the helper checks

Shared vendor: `/var/lib/wpcaregrid-deploy/production/shared/vendor` (root `0755`, `autoload.php` root `0644`).

| Check | 2.1.40 | 2.1.41 |
|---|---|---|
| `installed.json` root `0644`, `dev === false` | all releases | all releases (unchanged) |
| Package map `{name: (version, dist-or-source reference)}` vs the release's `composer.lock` | **equal**, for the candidate **and** the live/previous/rollback release | **equal** for every release being installed (checked again right before the pointer switch, Phase A included); for an already released release **with a durable PASS receipt**: every locked package present with the same version and reference, extras only non-dev. Without a receipt (an interrupted activation): equal |
| `autoload_classmap.php` without `App\`, `Database\Factories\`, `Database\Seeders\` | all | all (unchanged) |
| Bridge `releases/<sha>/vendor/`: exact symlink per top-level shared name + exact bridge `autoload.php` (2.1.33 format) | every name, every release | every name for the release being installed; for an already released release, names that belong only to packages outside its lock may be missing (`composer`, `bin`, `autoload.php` never) |
| Bootstrap-only full tree digest (`shared_vendor_sha256`) | first install only | unchanged |

There is no `composer.lock` SHA-256 pin and no vendor manifest for normal deploys: the binding is `installed.json`
against the lock. The release tree hash skips `vendor/`; the bridge is verified separately. The exact call-site table
is in the 2.1.41 install document.

Consequence: **2.1.40 cannot pass any ordering** of "swap the vendor" and "deploy `e64901e3`" (the live release fails
after the swap, the candidate fails before it). **2.1.41 passes**: the live `4b4e9ba8` (87-package lock) is accepted on
the 97-package vendor as a released release, and `e64901e3` is checked exactly (97 == 97) with a full bridge.

Do **not** work around this by editing a release's bridge, switching `current` by hand, or racing the swap against
the helper: all three defeat protections the helper exists to enforce.

## 3. Options

| Option | What | Risk | Unblocks |
|---|---|---|---|
| A. Hold the lock (precedent `3e736b7b`) | Release #575-#583 with `composer.json`/`composer.lock` held at the live 87-package state; Web Push inert in production | Low; needs its own PR | Everything except production Web Push |
| **B. Helper 2.1.41 + vendor refresh (this runbook)** | Install and enable 2.1.41, atomic swap of the shared vendor, then a normal deploy | Medium: security-critical helper change and shared code change under the live release | `e64901e3` as is, and every later additive dependency change (Laravel 13.45.0) |
| C. Per-release vendor generations | Helper selects `shared/vendors/<tree-digest>/` per release | High (bridge format change) | Long term |

Not in 2.1.41 (considered, left out to keep the change narrow): a root-owned `shared-vendor.json` tree-digest pin
checked by the helper, and a fixed helper operation that performs the swap. The tree digest is therefore checked by
the runbook steps below, not by the helper. Either can be a later, separately reviewed helper version.

A **non-additive** dependency change (a locked package removed or changed) is still blocked by 2.1.41: the live
release would no longer find its locked package. That needs option A or C.

**Laravel 13.46.0, Carbon 3.15.2, Guzzle 8.6.5 and phpseclib 3.0.59 on the primary branch (2026-12-10; the #594 audit ignore is removed, no audit ignore remains):**

- #594 first held the lock at `nesbot/carbon` 3.15.1 (option A) with a temporary root `config.audit.ignore`. By Owner
  decision the lock now moves five packages: `laravel/framework` v13.44.1 → v13.46.0, `nesbot/carbon` 3.15.1 →
  3.15.2, `guzzlehttp/guzzle` 8.6.0 → 8.6.5 and `guzzlehttp/psr7` 3.6.0 → 3.6.1 and `phpseclib/phpseclib` 3.0.58 → 3.0.59 (advisories published 2026-12-10; Guzzle 8.6.2 is the newest that
  does not also move psr7). Nothing else moves (run from the base lock, `composer update` with `--with-dependencies`
  would have made 27 updates, 1 install and 1 removal, among them the whole `symfony/*` 8.1 → 8.2). `content-hash` is unchanged.
- *(State as of 2026-12-10, before #604: since 2026-12-11 the root `composer.json` carries a temporary, Owner-accepted `config.audit.ignore` while the lock is held at `0ee4f182`; see PROJECT_STATUS.)* The root `composer.json` has no `config.audit` block, and `composer audit --locked` is clean in the root and in
  `wordpress/` **without any ignore**. (Two laravel/framework advisories, `PKSA-4hy6-m98j-dz9f` and
  `PKSA-8qx3-n5y5-vvnd`, briefly matched every 12.x/13.x version because their Packagist ranges used `|` (OR) where
  GitHub has `,` (AND); Packagist corrected them on 2026-12-10, so no ignore is needed.)
- `scripts/tests/ci-supply-chain-policy-test.py` (`validate_no_audit_relaxation`) fails CI on any `config.audit` block
  or `config.policy` in either manifest. If an audit relaxation is ever reviewed again: string form only (Composer
  2.8.4, §4, rejects the object form `apply`), never `config.policy` (Composer 2.11 hashes it into the lock).
- **Production consequence:** this is a non-additive lock change (five locked packages changed). The live shared
  vendor (tree `94a04109…`) still has the old versions, so helper 2.1.41 refuses a head carrying this lock with
  `composer_vendor_lock_mismatch`; swapping in a new vendor first would instead fail the live release on the
  "released" rule. The Owner's 2026-12-11 **lock-hold release** bypasses this blocker temporarily: release the merged
  primary with the exact `0ee4f182` lock and a guarded, exact-set temporary Composer audit ignore (PR #604). The production
  packages remain unchanged. The #601 lock and ignore removal are done in the N4 source PR (2026-12-12; the release itself is N4) under [#595](https://github.com/zsoltacsai/wpcaregrid/issues/595); see the current decision in [PROJECT_STATUS.md](PROJECT_STATUS.md).

## 4. Build (off-host, deterministic)

Reproduces the 2026-12-03 procedure that produced the live vendor:

- only `composer.json` + `composer.lock` in an empty build directory (no `app/`, so no `App\` class in the classmap);
- PHP 8.5.x as one static ELF binary pinned by `--php-sha256` and always run with `-n` (no ini files; a wrapper
  script is refused). Record the binary's SHA-256 in the build receipt and the GO; Composer **2.8.4** pinned by its
  official SHA-256
  `c4c4e2e1beab0ea04e0bd042a5dbba9feda1fbf5eda0d36203958edd343c0a8a` (same as the 2026-12-03 record);
- `composer install --no-dev --no-scripts --no-plugins --prefer-dist --no-autoloader`, then separately
  `composer dump-autoload --no-dev --optimize --no-scripts --no-plugins` (the one-shot install had a PSR-4 order
  variance); never `--classmap-authoritative` or `--apcu` (the bridge adds `App\` with `setPsr4`);
- dirs `0755`, files `0644`, no symlinks, hardlinks or special files;
- GNU tar `--sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner --format=gnu`; the helper-format tree digest.

```sh
S=$(mktemp -d)
git show 4b4e9ba8:composer.json > $S/old.json; git show 4b4e9ba8:composer.lock > $S/old.lock
git show e64901e3:composer.json > $S/new.json; git show e64901e3:composer.lock > $S/new.lock
git show ed4159dd:composer.json > $S/ed.json;  git show ed4159dd:composer.lock > $S/ed.lock
# (download composer.phar 2.8.4 from getcomposer.org into its own directory; the script checks its SHA-256)
python3 -I scripts/build_production_vendor.py --composer-json $S/ed.json --composer-lock $S/ed.lock \
    --php <static php 8.5> --php-sha256 <its sha256> --composer-phar <dir>/composer.phar --out $S/out-old
python3 -I scripts/build_production_vendor.py --composer-json $S/new.json --composer-lock $S/new.lock \
    --php <static php 8.5> --php-sha256 <its sha256> --composer-phar <dir>/composer.phar --out $S/out-new --repeat \
    --old-archive $S/out-old/wpcg-vendor-*.tar   # accepted only when it is the live archive b098ed4b…
```

**Measured locally on 2026-12-09** (PHP 8.5.13 static binary `a4c38289…`, run with `-n`; Composer 2.8.4; GNU tar
1.35; the same digests came out with and without `-n`):

| Lock | Tree digest | Archive SHA-256 | Packages / files / dirs |
|---|---|---|---|
| `ed4159dd` (= live) | `a06437fb8a9ad393f88d8b31c80a17a2280dcd60617186d7390e92324bdb9fbe` | `b098ed4b7accfc8aee20b42cca0eba4a84a09c62a54099238c8b1e6313787b00` | 87 / 11,725 / 2,864 |
| `e64901e3` (new) | `94a04109d683f529fafb5000357c5dd82dc99078f2595f3dea73c3834c52f399` | `6b89890e58d9127dd53d579e8bf5ae83393fd8baf8723f2de01814b8d98bfdf2` | 97 / 12,400 / 2,976 |

- The `ed4159dd` build reproduces **both** the live tree digest and the live archive of 2026-12-03 byte for byte, so
  the toolchain is equivalent to the one that built the live vendor.
- `4b4e9ba8`'s lock has the same package map as `ed4159dd` but a different `content-hash`, which changes the
  generated `vendor/composer/` files: its build gives another digest. The live tree comes from `ed4159dd`; compare with
  that.
- `--repeat` built the new tree twice (different path lengths): identical digest and archive.
- `compare` old → new: PASS. 11,717 of the 11,725 old files are byte-identical; only the generated Composer files
  changed (`autoload.php`, `autoload_classmap.php`, `autoload_files.php`, `autoload_psr4.php`, `autoload_real.php`,
  `autoload_static.php`, `installed.json`, `installed.php`); `ClassLoader.php` and `InstalledVersions.php` identical;
  675 files added under the new packages.
- `provenance new.lock new-vendor`: PASS. `provenance old.lock new-vendor`: FAIL (exact); with `--released`: PASS.
  `bridge` for a release with the old bridge against the new vendor: FAIL (exact); with `--released`: PASS, missing
  exactly `minishlink`, `php-http`, `spomky-labs`, `web-token`.
- The real helper 2.1.41 code against these real trees (local, synthetic owner): `4b4e9ba8` with a bridge made on the
  old vendor → swap → released PASS, exact FAIL `composer_vendor_lock_mismatch`; `e64901e3` exact PASS.

The window uses a fresh build. The numbers above must come out again; anything else is STOP. Dist zipballs from
GitHub have no `shasum` in the lock, so the content check of the ten new packages is `dist-vs-source` against an
independent `git archive <reference>` of each package's `source.url` (section 5).

## 5. Off-host verification (all must PASS)

```sh
C="python3 -I scripts/production_vendor_refresh_check.py"
$C lock-diff $S/old.lock $S/new.lock                  # removed=[] changed=[] added=10
$C provenance $S/new.lock <new vendor>               # exact, dev=false, no shadow, not authoritative
$C provenance $S/old.lock <new vendor> --released     # what 2.1.41 checks for the live release after the swap
$C tree <new vendor>                                 # no violations; tree_sha256 = NEWTREE
$C compare <old vendor> <new vendor>                 # build receipt old_vendor_compare
# for each of the ten new packages: git clone <source.url>; git -C repo archive <reference> | tar -x -C src/<pkg>
$C dist-vs-source <new vendor>/<pkg> src/<pkg>
php composer.phar audit --locked --no-dev            # in a directory with new.json/new.lock
```

Runtime smoke (off-host, PHP 8.5): `git archive 4b4e9ba8` and `git archive e64901e3` side by side, each with a bridge
exactly like the helper's (`_vendor_bridge_bytes`; symlinks for its own lock's top-level names for `4b4e9ba8`, all
names for `e64901e3`) pointing at the new vendor; then `class_exists` for `Illuminate\Foundation\Application`,
`Stripe\StripeClient`, `Aws\S3\S3Client`, `App\Providers\AppServiceProvider` (and `Minishlink\WebPush\WebPush` for
`e64901e3`), and `php artisan list` with a throwaway `.env`.

## 6. Runbook (option B)

Notation: `RR '<cmd>'` runs `<cmd>` as root on the production host through the Owner's PAM root runner
(`systemd-run --pty -p PAMName=login -p User=root`). Only the Owner session uses it; never print secrets.

Variables: `NEW=e64901e3ddf7d278bf59bfdbb1fed7e01df9ee1d`, `OLDTREE=a06437fb8a9ad393f88d8b31c80a17a2280dcd60617186d7390e92324bdb9fbe`,
`NEWTREE=94a04109d683f529fafb5000357c5dd82dc99078f2595f3dea73c3834c52f399`,
`ARCHIVE=6b89890e58d9127dd53d579e8bf5ae83393fd8baf8723f2de01814b8d98bfdf2`,
`NEWLOCK=15095251f8e696f51b54d4eb5033f240787bf27b0f2c12556de2f6ae64eabcdb` (`git show $NEW:composer.lock`),
`P=/var/lib/wpcaregrid-deploy/production`, `W=/root/wpcg-vendor-refresh-<date>`.

### 6.0 Preconditions

1. Helper 2.1.41 reviewed, the 2.1.40 predecessor pinned (install doc; pinned: `4b4e9ba8`, re-measure if the live
   release changed), installed disabled-first, enabled after its own
   GO, and `production_deploy_controller_2_1_41.py preflight` **PASS** on the live release with the 87-package vendor.
2. The off-host results of sections 4 and 5, with the Owner GO naming `ARCHIVE` and `NEWTREE`.

### 6.1 Read-only host facts

```sh
RR 'php8.5 -v | head -1; php8.5 -m | grep -Ei "^(curl|mbstring|openssl|json)$"; \
    php-fpm8.5 -i 2>/dev/null | grep -E "opcache.(enable|validate_timestamps|revalidate_freq) "; \
    exch --version 2>&1 | head -1; df -h '$P'; \
    stat -c "%U:%G %a %n" '$P'/shared '$P'/shared/vendor '$P'/shared/vendor/autoload.php; \
    ls '$P'/shared/vendor | wc -l; sha256sum '$P'/shared/vendor/composer/installed.json; \
    ls -la /root/wpcg-bootstrap-activation-20261203/staging/vendor-artifact/; \
    grep -l "shared/vendor/{,\*\*} r" /etc/apparmor.d/wpcaregrid-*'
```

Expected: PHP 8.5.x with curl, mbstring, openssl; `exch` (util-linux >= 2.40); free space > 3x 120 MiB; every loaded
production profile carries the `shared/vendor/{,**} r` rule.

OPcache and long-running PHP, **STOP rules** (any one = do not start the window):

```sh
RR 'php-fpm8.5 -i 2>/dev/null | grep -E "^opcache\.(file_cache|preload|validate_timestamps|revalidate_freq) "; \
    grep -rhE "^\s*(php_admin_value|php_value)\[opcache" /etc/php/8.5/fpm/pool.d/ ; \
    systemctl list-units --type=service --state=running | grep -Ei "php|artisan|wpcaregrid"; \
    wpcaregrid-production-jobs status'
```

- `opcache.file_cache` is non-empty (an on-disk cache survives the FPM restart below): STOP.
- `opcache.preload` names anything under `shared/vendor` or a release: STOP.
- Any long-running PHP service other than PHP-FPM and the processes `wpcaregrid-production-jobs` controls: STOP
  (it would keep the old autoloader in memory, or load the two halves of it).
- `validate_timestamps` / `revalidate_freq` are recorded only: the window below restarts PHP-FPM, so neither decides
  anything. Copy the reviewed checker to the host (root-owned,
`0644`, verify its SHA-256 against the merged commit) and confirm the live tree:

```sh
RR 'python3 -I /root/production_vendor_refresh_check.py tree '$P'/shared/vendor --require-root'
# tree_sha256 must equal $OLDTREE; anything else = STOP (unknown drift).
```

### 6.2 Owner window (root, on host)

```sh
# 1. transfer (as deploy, outside the helper's incoming dir) and stage root-only
#    (new.lock = `git show $NEW:composer.lock`, sha256 NEWLOCK; never run git or composer as root on the host)
scp wpcg-vendor-<lockprefix>.tar new.lock deploy@host:vendor-refresh/
RR 'install -d -m 0700 '$W' '$P'/vendor-staging '$P'/vendor-archive; \
    install -m 0600 ~deploy/vendor-refresh/wpcg-vendor-<lockprefix>.tar '$W'/vendor.tar; \
    install -m 0600 ~deploy/vendor-refresh/new.lock '$W'/new.lock; \
    printf "%s  %s\n" '$ARCHIVE' '$W'/vendor.tar '$NEWLOCK' '$W'/new.lock | sha256sum -c'

# 2. member check: only regular files and directories under vendor/, no absolute or .. paths
RR 'tar -tvf '$W'/vendor.tar | cut -c1 | sort | uniq -c; \
    tar -tf '$W'/vendor.tar | grep -Ev "^vendor(/|$)" | head; \
    tar -tf '$W'/vendor.tar | grep -E "(^/|(^|/)\.\.(/|$))" | head'
# expected: only "d" and "-" types; both greps print nothing.

# 3. extract to the EMPTY staging dir (same filesystem as shared/), verify; no traffic impact yet
RR 'test -d '$P'/vendor-staging && test -z "$(ls -A '$P'/vendor-staging)" || { echo "staging not empty: STOP"; exit 1; }; \
    tar -xf '$W'/vendor.tar -C '$P'/vendor-staging --numeric-owner --same-owner --no-overwrite-dir; \
    python3 -I /root/production_vendor_refresh_check.py tree '$P'/vendor-staging/vendor --require-root; \
    python3 -I /root/production_vendor_refresh_check.py provenance '$W'/new.lock '$P'/vendor-staging/vendor; \
    python3 -I /root/production_vendor_refresh_check.py provenance /var/www/wpcaregrid-production/current/composer.lock '$P'/vendor-staging/vendor --released; \
    stat -c "%d" '$P'/shared '$P'/vendor-staging'
# tree_sha256 == NEWTREE, both provenance PASS, same device number twice.

# 4. the swap window: jobs fenced, PHP-FPM stopped around the exchange, fresh OPcache after it
RR 'set -e; wpcaregrid-production-jobs close; \
    systemctl stop wpcaregrid-production-php8.5-fpm; \
    exch '$P'/vendor-staging/vendor '$P'/shared/vendor; \
    systemctl start wpcaregrid-production-php8.5-fpm; \
    mv '$P'/vendor-staging/vendor '$P'/vendor-archive/'$OLDTREE'; \
    python3 -I /root/production_vendor_refresh_check.py tree '$P'/shared/vendor --require-root'
# tree_sha256 == NEWTREE. The jobs fence stays CLOSED.

# 5. verify the live release through the helper; the fence opens only on PASS
RR 'python3 -I <installed controller path>/production_deploy_controller_2_1_41.py preflight \
    && wpcaregrid-production-jobs open'
# PASS: fence open; then /up, the home page and the production log tail.
# HOLD/FAIL: the fence stays closed. STOP, read the reason, decide 6.3 rollback. Open the fence by hand
# (`wpcaregrid-production-jobs open`) only after that decision, never to "test".

# 6. GO for the deploy: stage and deploy the current primary head (the helper refuses any other release,
#    `primary_sha_is_not_latest`) through the controller as for any Phase B release. On 2026-12-09 that was c2c8e05e.
```

**What requests see during step 4.** Composer's `autoload_real.php` and `autoload_static.php` carry a class name derived
from the lock's `content-hash`, so an old and a new half must never meet in one request. Therefore PHP-FPM is
stopped, not reloaded, across the `exch`:

- Before the stop: requests run entirely on the old tree.
- `systemctl stop wpcaregrid-production-php8.5-fpm` (SIGTERM, immediate): requests in flight at that moment are cut and nginx answers
  **502**; new requests get **502** until the start. Expected length: the stop, one `exch` (a rename) and the start,
  normally a few seconds. Pick a low-traffic time and tell the Owner in advance.
- After the start: a fresh FPM master with an empty OPcache, every request entirely on the new tree.
- Background jobs and the scheduler are fenced for the whole window (step 4 to the step 5 PASS), so no CLI PHP
  process straddles the exchange. `wpcaregrid-production-jobs close` waits for the running job (up to 150 s; a
  backup job up to 3700 s), so start the window when no backup is running.
- If `set -e` stops the chain after the stop but before the start, PHP-FPM is down: check `exch` happened or not
  (`tree` on `shared/vendor`), then `systemctl start wpcaregrid-production-php8.5-fpm` and continue with step 5 or 6.3.

### 6.3 Rollback

- **Before a 97-package release is deployed:** the same window in reverse, fence closed and FPM stopped around the exchange:

  ```sh
  RR 'set -e; wpcaregrid-production-jobs close; systemctl stop wpcaregrid-production-php8.5-fpm; \
      exch '$P'/vendor-archive/'$OLDTREE' '$P'/shared/vendor; systemctl start wpcaregrid-production-php8.5-fpm; \
      mv '$P'/vendor-archive/'$OLDTREE' '$P'/vendor-archive/'$NEWTREE'; \
      python3 -I /root/production_vendor_refresh_check.py tree '$P'/shared/vendor --require-root'
  RR 'python3 -I <installed controller path>/production_deploy_controller_2_1_41.py preflight \
      && wpcaregrid-production-jobs open'
  ```

  `tree` must equal `$OLDTREE`; open the fence only on PASS. 2.1.40 passes again only now.
- **After a 97-package release is active** (since 2026-12-09: `c2c8e05e`): never put the 87-package vendor back while it is live (its lock would
  mismatch and the Web Push classes would be missing). Roll the application back only through helper 2.1.41, which
  accepts the superset vendor for the older, already released release. Do not fall back to 2.1.40 while the vendor
  has 97 packages.
- Keep `vendor-archive/<OLDTREE>` until the next vendor refresh is complete.

### 6.4 Afterwards

- Record `NEWTREE`, `ARCHIVE`, the build receipt (toolchain) and the helper receipts in docs/PROJECT_STATUS.md.
- The bootstrap pin `shared_vendor_sha256` in `bootstrap-policy.json` is first-install only; leave it untouched.
- Staging-next has its own shared vendor and helper line; refresh it separately with the same artifact.
- The held Laravel 13.45.0 lock can follow the same way (additive check first).

## 7. AppArmor

The production profiles allow `…/production/shared/vendor/{,**} r` (repository copies up to 1.0.29:
`wpcaregrid-php-fpm-production:42`, `wpcaregrid-php-cli-production-deploy:39`, `-build:36`, `-phase2b:40`; runtime
profile `deploy/production-runtime/apparmor/wpcaregrid-php-cli-production-runtime:51`). New files under the same path
are covered: **no profile change**. The staging and archive directories are outside every profile on purpose. Confirm on
the host that the loaded 1.0.31 profiles carry the same rule (6.1).

## 8. Protections that must not be bypassed

- Exact lock equality for the release being installed.
- `installed.json dev=false`, no extra dev package, root ownership and modes.
- Root-namespace classmap shadow check; no authoritative or APCu classmap.
- Bridge verification of every release; no hand edits of a release's `vendor/`.
- No Composer, npm or package script as root on the host; the host only extracts a reviewed archive.
- No manual `current` symlink switch; deploy and rollback only through the helper and its lock.
- `php-http/discovery` stays disabled as a plugin (`composer.json` `allow-plugins`); the build uses `--no-plugins --no-scripts`.

## 9. Owner approvals required

1. Option choice (B; A only if Web Push may wait).
2. Helper 2.1.41: source review (AppSec + QA), review of the measured 2.1.40 predecessor pin (`4b4e9ba8`, done in
   source), install disabled-first, enable.
3. The exact `ARCHIVE` and `NEWTREE` after sections 4 and 5.
4. GO for the swap window (6.2), with the rollback in 6.3 ready.
5. GO for deploying the current primary head after the post-swap `preflight` PASS (2026-12-09: `c2c8e05e`, with the V3 review records of every merged PR it brings).
