# Production vendor generations: format specification (#595, B0)

Status: **normative format, tooling only.** Nothing on the production host reads or writes any of this yet. Helper
2.1.41 still uses only the shared vendor (`/var/lib/wpcaregrid-deploy/production/shared/vendor`) and the v1 bridge.
No helper, runtime, confinement, lock or server change comes with this document.

Design and decisions (D1–D6, accepted 2026-12-10), merged with PR #598:
[PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md](PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md) and
[PRODUCTION_VENDOR_GENERATIONS_PLAN.md](PRODUCTION_VENDOR_GENERATIONS_PLAN.md). This file fixes the
byte-level formats that the later PRs build on: B1 (CI AppArmor/FPM E2E), B3 (helper 2.1.42), B4 (root installer
`install_vendor_generation.py`). If this file and the design disagree on bytes, this file wins, and the design must
be corrected.

Tools (stdlib only, run with `python3 -I`):

- `scripts/production_vendor_refresh_check.py`: `packages-digest`, `generation`, `bridge-v2` (read-only; they never
  write a file and never run Composer or PHP).
- `scripts/build_production_vendor.py`: writes `generation.json` next to the archive and adds `packages_sha256` to
  `build-receipt.json`. It reads the lock once: the same bytes are hashed (`build_lock_sha256`), copied into the
  build directory and used for the key, and the build fails (`build_lock_changed`) if that copy changes during the
  build.

## 1. Generation key: `packages_sha256` (D2)

The key is the SHA-256 of the canonical JSON of the package map of a `composer.lock` `"packages"` list:

```text
map    = {name: [version, reference]}           # one entry per package in "packages"
         reference = dist.reference, or source.reference when dist has none
bytes  = json.dumps(map, sort_keys=True, separators=(",", ":"))   # ASCII, no spaces, no newline
key    = sha256(bytes), 64 lowercase hex
```

- The grammar is the helper's `package_map` rule (2.1.41 `_verify_shared_vendor_for_lock`): name
  `[a-z0-9_.-]+/[a-z0-9_.-]+`, version `[A-Za-z0-9.+~-]{1,128}`, reference `[A-Za-z0-9._/-]{1,256}`, no duplicate
  names, 1–512 packages. Anything else is refused, never normalized.
- `packages-dev`, `content-hash`, package order, other package fields and the JSON whitespace of the lock do not
  count. A lock that differs only in those maps to the same generation.
- The same computation over `vendor/composer/installed.json` `"packages"` must give the same key (the build checks
  this; so does `generation`).
- Equal keys ⇔ the helper's exact rule (`installed.json` package map == lock package map) passes. The tests check
  this against the real 2.1.41 helper code.
- **What the key does not bind.** It binds only the name, version and reference of each package. The other lock
  fields of a package (`autoload`, `autoload-dev`, `bin`, `type`, `extra`, `include-path`, `dist.url`,
  `dist.shasum`, …) are not part of it, exactly as in the helper's 2.1.41 rule. Composer generates
  `vendor/composer/autoload_*` from the lock's `autoload` fields, so two locks that differ only in such a field have
  **the same key but can build different trees**. Off-host, `generation` catches this through
  `lock_sha256_matches`. A consumer that binds by key alone (B3) therefore runs the tree that was installed under
  that key, not necessarily the one the new lock bytes would build. B3/B4 must not read the key as a statement about
  the lock bytes. They should record the lock's SHA-256 in the release receipt next to `build_lock_sha256`, and the
  installer should compare the `generation.json` bytes of an existing key and fail on any difference.
- Pinned example: `{"acme/a":["1.0.0","r1"],"acme/b":["2.0.0","r2"]}` →
  `0140eb23733d1f76d854fcf135caead32d4b439021584981d3e78fe4a80a4276`.
- The primary branch lock at `9503ade6` (sha256 `15095251…`, 97 packages) →
  `4f8d69703946450a8165c523226fa1227b5baecc571a1cc754c0d029420b48e6` (measured locally on 2026-12-10).

## 2. Location (D1)

```text
/var/www/wpcaregrid-production/releases/.vendor-generations/          root:root 0755
└── <packages_sha256>/                                               root:root 0755
    ├── generation.json                                              root:root 0644, nlink 1
    └── vendor/                                                      root:root, dirs 0755, files 0644,
                                                                     nlink 1, no symlinks or special files
```

- The location is conditional on B1. If the B1 E2E does not prove that the loaded AppArmor profiles and FPM
  `open_basedir` allow reads under `releases/.vendor-generations/`, the design's fallback name is
  `releases/vendor-generations/` (no dot). That changes `GENERATIONS_ROOT`, therefore the v2 bridge bytes (§4), the
  `BRIDGE_V2_RE` pattern and every golden test that pins them. §2 and §4 then change together; nothing else in this
  file is affected.
- The generation root is a direct child of the production `release_root`. Its name is not 40 hex, so the helper never
  takes it for a release.
- The generation directory holds exactly `generation.json` and `vendor`, and its name is the key. A staging name
  such as `.incoming-<random>` is never a generation.
- The `vendor/` tree is the build output, with the tree digest in the helper's `shared_vendor_sha256` form
  (`production_vendor_refresh_check.py tree`).

## 3. `generation.json`

Exactly these six keys:

| Key | Type | Value |
|---|---|---|
| `schema` | integer (not boolean) | `1` |
| `packages_sha256` | 64 lowercase hex | the key (section 1); equals the directory name |
| `tree_sha256` | 64 lowercase hex | tree digest of `vendor/` |
| `archive_sha256` | 64 lowercase hex | SHA-256 of the deterministic build archive the tree came from |
| `build_lock_sha256` | 64 lowercase hex | SHA-256 of the `composer.lock` bytes the build used |
| `package_count` | integer (not boolean), 1–512 | number of packages in the map |

Canonical bytes (the only accepted form; the reader compares raw bytes with this):

```text
json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
```

```json
{"archive_sha256":"<64 hex>","build_lock_sha256":"<64 hex>","package_count":97,"packages_sha256":"<64 hex>","schema":1,"tree_sha256":"<64 hex>"}
```

- At most 4096 bytes, UTF-8, no duplicate keys, no `NaN`/`Infinity`, no other whitespace, one trailing `\n`.
- The design document shows the same keys with spaces for readability; those bytes are not valid.
- Because the form is canonical, the build and the root installer (B4) write byte-identical files, and
  `sha256sum -c` works across the transfer.
- `generation.json` only records expected values and provenance. A reader never trusts it: it recomputes
  `packages_sha256` from `installed.json` and `tree_sha256` from the tree.

## 4. v2 bridge: `releases/<sha>/vendor/autoload.php`

For generation `D`, the exact bytes are (UTF-8, `\n` line ends, one trailing `\n`):

```php
<?php
// WP CareGrid per-release Composer root-namespace bridge (helper 2.1.42, vendor generation).
// Generation D; generation bytes are never modified.
$loader = require '/var/www/wpcaregrid-production/releases/.vendor-generations/D/vendor/autoload.php';
$base = dirname(__DIR__);
$loader->setPsr4('App\\', [$base . '/app']);
$loader->setPsr4('Database\\Factories\\', [$base . '/database/factories']);
$loader->setPsr4('Database\\Seeders\\', [$base . '/database/seeders']);
return $loader;
```

- `production_vendor_refresh_check.py bridge-v2 D --raw` prints exactly these bytes. Without `--raw` it prints JSON
  with the text and its SHA-256.
- Lines 1 and 5–9 are byte-identical to the helper 2.1.41 v1 bridge (`_vendor_bridge_bytes`); only the two comment
  lines and the loader path differ. Quoting uses the helper's `_php_single_quoted`.
- **Symlinks:** every top-level name of `…/.vendor-generations/D/vendor/` except `autoload.php`, each exactly once,
  as an absolute symlink to `…/.vendor-generations/D/vendor/<name>`. No optional names; nothing else.
- **Classification** (for B3): a bridge `autoload.php` is either exactly the frozen v1 bytes, or a v2 bridge. For v2,
  the strict pattern is the template above with `D` = `(?P<digest>[0-9a-f]{64})` at the first mention and a
  back-reference at the second, matched against the whole file. The bytes are then regenerated from the digest and
  compared. Anything else is invalid. The digest must also equal `packages_sha256` of the release's own
  `composer.lock`. Reference implementation: `bridge_v2_digest()` in the checker.

## 5. Off-host procedure (B0 tools)

```sh
C="python3 -I scripts/production_vendor_refresh_check.py"
python3 -I scripts/build_production_vendor.py ... --out $OUT --repeat   # adds generation.json + packages_sha256
$C packages-digest new.lock                       # = receipt packages_sha256 = the generation directory name
(umask 022 && tar -xf $OUT/wpcg-vendor-*.tar -C $OUT)   # vendor/ next to generation.json
$C generation $OUT new.lock                       # generation.json <-> tree <-> lock, build layout
$C bridge-v2 <packages_sha256> --raw > autoload.php    # runtime smoke bridge (exact helper 2.1.42 bytes)
```

- `generation DIR LOCK` passes only when all of these hold:
  - `generation.json` is canonical, a regular file, 0644 and single-link;
  - `build_lock_sha256` = SHA-256 of LOCK;
  - the lock key and the `installed.json` key both equal `packages_sha256`;
  - `package_count` matches;
  - `installed.json` has `dev=false` and `dev-package-names == []`;
  - the tree is clean, and its digest equals `tree_sha256`;
  - the exact provenance rule passes (no root-namespace classmap shadow, not authoritative).
- `--installed` (on-host layout) adds these checks:
  - root:root ownership (owner and group, each checked on its own) of the whole tree including the `vendor/`
    root, of the directory and of `generation.json`;
  - directory mode 0755;
  - exactly `generation.json` and `vendor` in the directory;
  - the directory name equals the key.
- `archive_sha256` is not recomputed by `generation`. Check it with `sha256sum` against the receipt.
- A lock with the same package map but other bytes (a `content-hash`-only change) fails only `lock_sha256_matches`.
  The generation is still the right one for that lock (D2). The helper (B3) will bind by key, not by lock bytes.

## 6. Not in B0

- The helper does not read generations (2.1.42, B2/B3).
- No installer exists yet (B4): nothing creates `.vendor-generations` on the host.
- No CI AppArmor/FPM proof yet that the path is readable under the loaded profiles (B1).
- No runbook change for production; [PRODUCTION_VENDOR_REFRESH.md](PRODUCTION_VENDOR_REFRESH.md) stays the procedure
  for the current shared vendor.
