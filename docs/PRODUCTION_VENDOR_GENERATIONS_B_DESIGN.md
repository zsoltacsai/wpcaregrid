# Release-enkénti vendor-generációk (B-opció, #595): részletes, implementálható terv

Státusz: **terv, a D1–D6 döntések elfogadva 2026-12-10** (8.2). Nincs implementáció, nem történt szerver-hozzáférés, semmi nem futott a hoston.
Alap: `claude/vendor-generations-plan` @ `5d50576d` (= `9503ade6` + a #595 terv). A sorszámok a
`scripts/deployment_backend_v2_1_41.py` fájlra vonatkoznak, ha más fájl nincs megnevezve. Ez a dokumentum a
[PRODUCTION_VENDOR_GENERATIONS_PLAN.md](PRODUCTION_VENDOR_GENERATIONS_PLAN.md) 3.B szakaszát váltja ki; az A-opció
ott leírt tartalma érvényes marad, de a user a B-t választotta.

> **ELAVULT / FRISSÍTVE a #601 által (Owner-döntés 2026-12-10).** A [#601](https://github.com/zsoltacsai/wpcaregrid/pull/601)
> (laravel/framework 13.46.0 + nesbot/carbon 3.15.2 + guzzlehttp/guzzle 8.6.5 + guzzlehttp/psr7 3.6.1 +
> phpseclib 3.0.59, audit-ignore nélkül) a **primaryre kerül a 2.1.42 élesítése előtt**. Ez felülírja az alábbi pontokat
> (a tartalmukat nem írtuk át, a következő B PR-ok feladata a felülvizsgálatuk): a **kritikus sorrendi szabályt** (7.,
> „a carbon-lock nem kerülhet a primaryre…"), a **D5-öt** (8.2: az első v2-deploy, M4, csak app-változás ugyanazzal a
> lockkal; a 2.1.41-gyel a primary head ezzel a lockkal nem release-elhető, ezért az M4 már a frissített lockot is
> hordozza), a **D6-ot** (csak carbon: a lock most 5 csomag), a **B6** lépést (a lock már a primaryn van, a carbon-only
> PR megszűnt) és az **M4–M6** migrációs táblát (a G1 nem „csak-carbon"; az M5/M6 külön lépése és az M4 „ugyanazzal a
> lockkal" feltétele újragondolandó). A #593 az M4-gyel együtt megy ki. Lásd a #601 bejegyzést a
> [PROJECT_STATUS.md](PROJECT_STATUS.md) tetején.

**Normatív bájtok és CLI:** a `generation.json` kanonikus bájtjai, a v2 bridge bájtjai, a generáció-kulcs képlete és a
`production_vendor_refresh_check.py` alparancsainak formája a
[PRODUCTION_VENDOR_GENERATION_FORMAT.md](PRODUCTION_VENDOR_GENERATION_FORMAT.md) fájlban van (B0, #595). Ha ez a
dokumentum és az a fájl bájtban vagy CLI-formában eltér, az nyer; az alábbi példák szemléltetők.

Jelölés: **[nem ellenőrzött]** = a repóból nem bizonyítható, mérni vagy tesztelni kell, mielőtt döntés épül rá.

## 0. Röviden

- **Fő megállapítás:** a generációkat **nem** a `shared/vendor-generations/` alá javaslom, hanem a release-gyökér alá:
  `/var/www/wpcaregrid-production/releases/.vendor-generations/<packages_sha256>/`. Ezt az utat **minden** érintett
  AppArmor-profil, az FPM `open_basedir` és a systemd-egységek is már most olvashatóként engedik (3. fejezet).
  - Így **nem kell** új confinement-csomag (1.0.32), új admission (1.0.3), új `CONFINEMENT_PIN`, és nem kell AppArmor-reload.
  - A `shared/vendor-generations/` változat ezek mindegyikét igényelné. A `CONFINEMENT_PIN` a 1.0.31-es profilok
    bájt-hash-ét rögzíti (`deployment_environment_contract_2_1_41.py:323–354`), az admission 1.0.2 pedig a
    csomagverziót köti (`:826`). Ez a lánc a múltban több tucat PR-be került.
- **A helper 2.1.42** minden **új** jelöltnek v2 bridge-et épít, amely a saját generációjára mutat. A generációt a lock
  csomagtérkép-digestje választja ki. A v2-release-ekre **mindig a pontos szabály** érvényes; „released” lazítás nem kell.
  - A 2.1.41-es (v1) bridge-dzsel élő release-ek a 2.1.41-es szabállyal ellenőrződnek a változatlan `shared/vendor` ellen.
  - Ez csak átmeneti kompatibilitás. Két v2-deploy után már nincs v1 élő vagy előző release.
- **A generációt nem a helper írja**, hanem egy külön, pinelt, review-zott root szkript (`install_vendor_generation.py`).
  Az Owner futtatja a GO-ban megnevezett digestekkel. A helper ezután csak ellenőriz, a vendorba továbbra sem ír.
- **Nincs swap-ablak és nincs FPM-leállítás.** A vendorváltás egy normál deploy: `current`-váltás, majd
  `systemctl reload`. Az új generáció külön realpath-on van, ezért nincs OPcache-ütközés. A hiba-rollback csak
  pointer-váltás.
- **Egyirányú ajtó:** az első v2-release élesítése után a 2.1.41-re nem lehet visszaállni (nem ismeri a v2 bridge-et).
  Ez külön Owner GO.
- **Becslés:** 7 PR (ebből 2 csak tooling/CI, a 2.1.41 alatt is mehet), 4 írási root-lépés, nagyjából 2–3 hét naptári
  idő a carbon élesítéséig, review-ciklusokkal. A 2027-01-31-es ignore-határidő belefér.

## 1. Célállapot és könyvtárszerkezet

### 1.1 Elrendezés

```text
/var/www/wpcaregrid-production/                       root 0755 (változatlan)
├── current -> releases/<sha>                         (csak a helper váltja, változatlan)
└── releases/                                         root 0755 (változatlan, release_root)
    ├── <40 hex sha>/                                 release (változatlan formátum)
    │   └── vendor/                                   root 0755, helper-készítette bridge
    │       ├── autoload.php                          v1 (2.1.33-as bájtok) VAGY v2 (lásd 1.3)
    │       └── <top-level név> -> <vendor-gyökér>/<név>   abszolút symlinkek
    └── .vendor-generations/                          root:root 0755, ÚJ
        ├── <packages_sha256>/                        root:root 0755, telepítés után nem módosul
        │   ├── generation.json                       root:root 0644
        │   └── vendor/                               root:root, dirs 0755, files 0644, nlink 1, nincs symlink
        └── .incoming-<random>/                       root 0700, csak a telepítés alatt; a helper nem nézi
```

A `shared/vendor` (`/var/lib/wpcaregrid-deploy/production/shared/vendor`, tree `94a04109…`) **bájtra változatlan
marad**, és soha többé nem swapoljuk. Csak a v1 bridge-dzsel kiadott release-ek használják. A 2.1.42 még megköveteli a
létezését (`_verify_shared_inputs`, 1339–1344). Eltávolítása egy későbbi helperverzió (2.1.43+) döntése, miután nincs
v1-es élő vagy előző release.

Miért a `releases/` alatt, és miért ponttal kezdődő név:

- A név nem 40 hex karakter, ezért a `_current_release` (1179: `APPLICATION_SHA_RE`) soha nem fogadja el
  release-ként. A helper a `releases/` könyvtárat nem listázza: csak a `_verify_directory_chain` láncot ellenőrzi
  (5843, 5995), a jelölt-staging pedig `mkdtemp(".stage-…")` (6129). Ugyanebben a könyvtárban ma is vannak ponttal
  kezdődő, nem-release bejegyzések.
- Az AppArmor `releases/{,**} r` szabálya ponttal kezdődő névre is illeszkedik. **Közvetett bizonyíték:** a build
  profil a `releases/*/bootstrap/cache/{,**} rwk` szabállyal írja a `.stage-<sha>-…/bootstrap/cache`-t
  (`_prepare_package_discovery_cache(profile, staging_dir)`, 6162). Ez a Phase B (migrációs) release-eknél élesben
  lefutott (`c2c8e05e`). **[nem ellenőrzött közvetlenül]**: a B1-es CI E2E betöltött profilokkal igazolja. Ha nem
  igazolódik, a tartalék név pont nélküli: `releases/vendor-generations/` (D1).

### 1.2 Generáció-kulcs és provenance

- **Kulcs:** `packages_sha256` = SHA-256 a kanonikus JSON-ra (`sort_keys`, `separators=(",", ":")`), ahol a térkép
  `{name: [version, reference]}`. A `reference` a dist-, annak hiányában a source-referencia; ez pontosan a helper
  1396–1410-es `package_map` szabálya. Lockból és `installed.json`-ból ugyanúgy számolható.
  - Az élő lock (`9503ade6`/`0ee4f182`, sha256 `15095251…`, 97 csomag) értéke lokálisan számolva
    `4f8d69703946450a8165c523226fa1227b5baecc571a1cc754c0d029420b48e6`. A végleges formátumot a B0 rögzíti.
- Ha csak a content-hash változik (az `ed4159dd` → `4b4e9ba8` típusú eset), a lock ugyanazt a generációt kapja. Ez
  megegyezik a mai szabállyal, amely a csomagtérképet és nem a lock bájtjait köti. Élesben is így futott: a
  `4b4e9ba8` lock az `ed4159dd`-ből épült vendoron.
- **Provenance-lánc** (mindegyik láncszem digest):
  `composer.lock` (sha256) → `packages_sha256` (számolt) → determinisztikus off-host build (build-receipt: PHP-binary
  sha256, Composer 2.8.4 sha256) → `archive_sha256` → `tree_sha256` (a hoston számolva, a `cmd_tree` / a
  `_bootstrap_json_hash` formátumában, a `<gen>/vendor` fölött).
  - A G0-ra ez már ismert: tree `94a04109…`, archive `6b89890e…` (PRODUCTION_VENDOR_REFRESH.md §4).

`generation.json` (strict JSON, pontos kulcskészlet, ≤ 4 KiB):

```json
{"schema": 1, "packages_sha256": "<64 hex>", "tree_sha256": "<64 hex>", "archive_sha256": "<64 hex>",
 "build_lock_sha256": "<64 hex>", "package_count": 97}
```

A fenti JSON csak szemléltető (szóközökkel). A normatív bájtok kanonikusak: `sort_keys`, `separators=(",", ":")`,
szóköz nélkül, záró `\n`, pontosan hat kulcs ([spec §3](PRODUCTION_VENDOR_GENERATION_FORMAT.md)); a szóközös forma
érvénytelen.

A helper a `generation.json`-ra **nem** bízza a csomagtérképet: a `packages_sha256`-ot az `installed.json`-ból
újraszámolja, a `tree_sha256`-ot pedig a fáról. A fájl csak az elvárt értékeket és a provenance-t rögzíti.

### 1.3 v2 bridge (pontos bájtok)

```php
<?php
// WP CareGrid per-release Composer root-namespace bridge (helper 2.1.42, vendor generation).
// Generation <packages_sha256>; generation bytes are never modified.
$loader = require '/var/www/wpcaregrid-production/releases/.vendor-generations/<packages_sha256>/vendor/autoload.php';
$base = dirname(__DIR__);
$loader->setPsr4('App\\', [$base . '/app']);
$loader->setPsr4('Database\\Factories\\', [$base . '/database/factories']);
$loader->setPsr4('Database\\Seeders\\', [$base . '/database/seeders']);
return $loader;
```

- A symlinkek: a generáció `vendor/` könyvtárának **minden** top-level neve egyszer, abszolút céllal
  (`…/<digest>/vendor/<név>`). Opcionális név nincs, mert a lock és a generáció pontosan egyezik.
- **Osztályozás:** a bridge `autoload.php` bájtjai vagy pontosan a fagyasztott v1 bájtok (`_vendor_bridge_bytes`, 975),
  vagy pontosan a v2 sablon. Az utóbbiból szigorú regexszel kiolvassuk a digestet, a bájtokat újragenerálva
  összevetjük, és a digestnek egyeznie kell a release lockjából számolt `packages_sha256`-tal. Minden más:
  `release_vendor_bridge_content_invalid`.
- A release-manifest és a `files_sha256` nem változik: a bridge-et a helper hozza létre, és a fa-hash ma is kihagyja a
  `vendor/`-t (1131–1138). A release→generáció kötés így determinisztikusan a release saját, hash-elt lockjából jön.

### 1.4 Átállás (egyszeri migráció) és rollbackje

| Lépés | Mi történik | Hatás a forgalomra | Rollback |
|---|---|---|---|
| M1 | G0 telepítése (`packages_sha256` `4f8d6970…`, tree `94a04109…`) a root szkripttel, az `6b89890e…` archívumból | nincs (új, nem hivatkozott könyvtár) | `rm -rf` a G0-ra, amíg egyetlen bridge sem hivatkozik rá |
| M2 | 2.1.42 telepítése disabled-first | nincs | a 2.1.42 fájljai maradnak, `enabled=false` |
| M3 | 2.1.42 engedélyezése, zárt fence mellett `preflight` PASS (az élő `0ee4f182` v1 → legacy szabály) | nincs | policy vissza `enabled=false`, és a 2.1.41 újra él (a vendor nem változott) |
| M4 | **Egyirányú ajtó:** az első 2.1.42-deploy (javasoltan csak app-változás, ugyanazzal a lockkal, pl. #593) → v2 bridge G0-ra | normál deploy-reload | a deploy hibájánál automatikus pointer-rollback a v1 `0ee4f182`-re. Utána a 2.1.41-re visszaállni **nem lehet** |
| M5 | G1 (csak-carbon lock) telepítése | nincs | `rm -rf` G1, amíg nincs rá hivatkozás |
| M6 | A carbon-PR merge-headjének deployja → v2 bridge G1-re | normál deploy-reload | automatikus pointer-rollback az M4-es release-re (G0). Függőség-visszaállítás: új head a régi lockkal → G0 újrahasznosul |

Owner GO-pontok a migrációban: M1 (a G0 digestjei és a szkript sha256-ja), M2, M3, **M4 (egyirányú)**, M5 (a G1
digestjei), M6.

## 2. A helper oldali változások (2.1.42)

### 2.1 Verzió és hatókör

Az új verzió a **2.1.42** (a 2.1.41 mintájára). Az entrypoint, a transaction module, a controller és az installer
csak verziószám-másolat. A tartalmi változás a backendben és egy konstans az environment contractban. A
`production-v2.1.42.json` policy **kulcskészlete változatlan**: az entrypoint `policy_keys` (273–278) a contract
`_PRODUCTION_KEYS`-éből jön (`deployment_environment_contract_2_1_41.py:516–526`). Ezért az új út **nem** policy-mező,
hanem lefordított konstans, és nincs sémaváltás.

### 2.2 Változások fájl:sor szerint

| Hely (2.1.41) | Ma | 2.1.42 |
|---|---|---|
| contract `:143` körül | — | `PRODUCTION_VENDOR_GENERATIONS_ROOT = "/var/www/wpcaregrid-production/releases/.vendor-generations"`; a `_production_config` (`:883`) ellenőrzi, hogy ez a `release_root` közvetlen gyereke. Más nem változik (a confinement-pin, az admission és a kulcsok sem) |
| backend 296–298 | `_VENDOR_BRIDGE_NAME`, `_VENDOR_REQUIRED_TOP_LEVEL` | + `_GENERATION_DIGEST_RE`, `_GENERATION_KEYS`, `_BRIDGE_V2_RE` |
| 320–345 `StagingProfile` | `shared_vendor_dir` | + `vendor_generations_dir: Path \| None` (production: a contract-konstans; a teszt-profilok szintetikus utat kapnak) |
| 440–466 `profile_for_environment` | | kitölti a `vendor_generations_dir`-t |
| 533–567 `_safe_profile` | útvonal-egyezés | + `vendor_generations_dir == contract-konstans`, abszolút, `parent == releases_dir` |
| 975 `_vendor_bridge_bytes` | v1, fagyasztva | **változatlan**; új `_vendor_bridge_bytes_v2(profile, digest)` |
| 990 `_create_vendor_bridge` | a `shared_vendor_dir`-ből | új `generation` paraméter; a jelölt mindig v2, kivéve a bootstrap-utat (lásd lent). A symlinkek a generáció `vendor/` listájából |
| 1024 `_verify_vendor_bridge` | v1, `optional_names` | osztályozás (1.3): v1 → a 2.1.41-es kód bájtra; v2 → pontos leltár a generáció ellen, `optional_names` mindig üres |
| 1100 `_verify_shared_root_classmap_absent` | `shared_vendor_dir` | paraméterezett vendor-gyökér (legacy vagy generáció) |
| 1329 `_verify_shared_inputs` | env, storage, shared vendor | változatlan, plusz: ha létezik, a `.vendor-generations` root:root 0755, nem symlink |
| 1358 `_verify_shared_vendor_for_lock` | exact / released | szétválik: **(a)** v1 release → a 2.1.41-es törzs **változatlanul** (exact vagy released+PASS receipt, superset); **(b)** v2 release → új `_verify_generation_for_lock`, mindig pontos. A belső `package_map` (1396–1410) közös modulszintű függvény lesz |
| új `_verify_vendor_generation(profile, digest, *, full_tree)` | — | a dir-lánc; a `generation.json` (strict, pontos kulcsok, `packages_sha256 == dir név`); `installed.json` `dev=false`, `dev-package-names == []`, újraszámolt digest = dir név; `autoload.php` megvan; classmap-shadow; ha `full_tree`, a teljes fa újraszámolva = `tree_sha256` (root:root, 0755/0644, nlink 1, nincs symlink vagy speciális fájl, korlátok: `MAX_ARCHIVE_FILES`, `MAX_UNPACKED_BYTES`) |
| 1434 `_attach_candidate_shared_links`, 1457 `_verify_candidate_shared_links` | exact a `shared/vendor` ellen | a lock → digest → `_verify_vendor_generation(full_tree=True)` → v2 bridge → pontos ellenőrzés. Ha nincs generáció: `vendor_generation_missing` (HOLD, a pointer nem vált) |
| 6199 (új jelölt, nem Phase B) | `_create_vendor_bridge(profile, staging_dir)` | ugyanaz a v2 út |
| 1161 `_current_release` | `released` kulcsszó | változatlan szignatúra; a vendor-ellenőrzés a bridge fajtája szerint ágazik el |
| 2341/2347 `_verify_release_directory`, 2252, 2411 | released | ugyanaz az elágazás (v1: released, v2: pontos) |
| 5861/5869 `preflight` | released / receipt nélkül exact | v2 élő release: pontos + `full_tree=True`; v1: mint ma |
| 6032/6035 `deploy_release` previous | released / same-SHA exact | v2: pontos; v1: mint ma |
| **6333** aktiválás előtt | exact | v2 pontos + `full_tree=True`, közvetlenül a 6339-es `_atomic_symlink(final, …)` előtt; ez marad az utolsó ellenőrzés |
| 6427/6476 hiba-rollbackek | released | elágazás; a v2 előző release pontos |
| 6770–6806, 6837 bootstrap | `shared_vendor_sha256`, exact | **változatlan** (v1). A bootstrap csak első telepítésnél fut, és a production-bootstrap COMPLETE. Az új kód a bootstrap-utat nem érinti |
| 691–694, 733, 2189 predecessor | `_PRED_2140_*` | + `_PRED_2141_*` (az élő, 2.1.41 által épített release mért azonosítója, ahogy a 2.1.41-nél) |
| receipt (6376 körül) | | + `vendor_generation: {"packages_sha256", "tree_sha256"}` a v2 deployoknál (csak információ; a `_successful_receipt` nem követel kulcskészletet, 2208–2229) |

### 2.3 A „released” és a rollback szabály generációnként

- **v2 release (bármely szerepben: jelölt, élő, előző, rollback-cél):** `packages_sha256(lock)` = bridge-digest =
  dir név = `packages_sha256(installed.json)` = `generation.json.packages_sha256`; tree = `tree_sha256`; teljes,
  pontos bridge-leltár. **Nincs `released` lazítás**, ezért nem kell hozzá PASS receipt.
- **v1 release:** pontosan a 2.1.41 szabálya a `shared/vendor` ellen (exact, vagy released+PASS esetén superset).
  Mivel a `shared/vendor` többé nem változik, a gyakorlatban mindig exact.
- **A jelölt soha nem kap v1-et** (2.1.42-ben a jelöltre nincs legacy-ág). Így a legacy-kód csak olvas, és két v2-deploy
  után halott kód. 2.1.43-ban törölhető.
- **Hiba-rollback:** pointer-váltás és FPM-reload. Az előző release vendor-bájtjai érintetlenek.
- **Függőség-visszaállítás:** új head a régi lockkal → a régi generáció (ha még megvan) azonnal használható; ha nincs,
  újratelepítés ugyanabból az archívumból.
- **Generáció-GC:** a 2.1.42 nem töröl. Manuálisan, root alatt törölhető az a generáció, amelyre egyetlen
  `releases/<sha>/vendor/autoload.php` sem hivatkozik, és amelyet futó PHP-folyamat sem tart nyitva (lásd 3.4). A
  B4-szkript `--gc-report` módja csak listáz.

### 2.4 A helper határai (nem változnak)

A helper nem ír generációba és nem ír a `shared/vendor`-ba. Composert és npm-et nem futtat rootként. A `current`-et csak
ő váltja. Release `vendor/`-ját nem írja át publikálás után. Az aktiválás előtti utolsó pontos ellenőrzés megmarad. Új
művelet nincs: az `OPERATIONS` (entrypoint `:51`) változatlan.

## 3. Runtime-confinement

### 3.1 Mi engedi már ma a generáció-utat

| Komponens (forrás) | Releváns szabály | `releases/.vendor-generations/**` |
|---|---|---|
| `wpcaregrid-php-fpm-production` (1.0.31, tree `399c1f48`, `apparmor/…:40`) | `/var/www/wpcaregrid-production/{,**} r` | olvasható, írni nem lehet |
| `wpcaregrid-php-cli-production-build` (`:35`) | `/var/www/wpcaregrid-production/releases/{,**} r` | olvasható |
| `wpcaregrid-php-cli-production-deploy` (`:38`) | ugyanaz | olvasható |
| `wpcaregrid-php-cli-production-phase2b` (`:39`) | ugyanaz | olvasható |
| `wpcaregrid-php-cli-production-runtime` (`deploy/production-runtime/apparmor/…:51`) | `/var/www/wpcaregrid-production/{,**} r` | olvasható |
| közös abstraction | `audit deny /var/lib/wpcaregrid-deploy/*/shared/** x` | nem érintett |
| minden PHP-profil | `audit deny /var/www/wpcaregrid-production/{,**} x` | futtatni nem lehet (jó) |
| FPM pool (1.0.30, `pool.d/wpcaregrid-production.conf`) | `open_basedir = /var/www/wpcaregrid-production/:…/shared/:…` | benne van |
| FPM unit (1.0.30) | `ProtectSystem=strict`, `InaccessiblePaths` csak staging/state/incoming/… | olvasható, nem írható |
| scheduler unit, supervisor (`deploy/production-runtime/`) | `ProtectSystem=strict`, `ReadWritePaths` csak storage | olvasható |

Az AppArmor a symlinkek **feloldott** útját ellenőrzi, ezért a bridge-symlinkek célja számít. Ez a tábla erre a célra
érvényes. A CLI-oldali `open_basedir` (`/etc/php/8.5/cli`) **[nem ellenőrzött]**, de a release-fát ma is olvassák,
ezért alacsony a kockázat; a B1 és az R0 méri.

**Következmény:** a B-ben nem változik egyetlen AppArmor-profil, systemd-unit, supervisor-konfiguráció, FPM-pool,
nginx drop-in, a `CONFINEMENT_PIN`, az admission (1.0.2, `PINS.json`) és a seccomp-szűrő sem. AppArmor-reload nincs.
A változó fájlok: a backend, a contract-konstans, és a 2.1.42 másolt fájljai.

### 3.2 Az elvetett változat: `shared/vendor-generations/`

Ehhez a következők kellenének:

- a négy pinelt profil (`fpm-production:42`, `cli-production-deploy:40`, `-build:37`, `-phase2b:41`) és a runtime
  profil (`:51`) bővítése egy `…/shared/vendor-generations/{,**} r` szabállyal, write-denyvel;
- új confinement-csomag (1.0.32), új `CONFINEMENT_PIN`, új admission-csomag (a 1.0.2 a `package_version`-t köti,
  `:826`), új bizonyíték-rekord és VM-elfogadás;
- root AppArmor-reload a hoston, ahol egy hibás profil leállíthatja az FPM-et.

Csak akkor érdemes, ha az 1.1-es CI E2E a `releases/` alatti utat cáfolja, és a pont nélküli tartalék név sem működik.
Becsült többlet: +2–4 hét.

### 3.3 FPM, queue és scheduler kapcsolódása

- **FPM:** a `current` a release-re mutat; a release `vendor/` symlinkjei a generációra. Az OPcache realpath szerint
  kulcsol, ezért a G0 és a G1 fájljai különböző kulcsok, és két generáció nem keveredhet egy kérésben. A deploy a mai
  `systemctl reload` (`ExecReload=kill -USR2`, 4997–4999) után az új release-t szolgálja ki. Az FPM-et nem állítjuk le,
  és nincs 502-ablak a vendorváltás miatt. A reload alatti viselkedés (`process_control_timeout`) a mai deployokkal
  azonos. **[nem ellenőrzött]**, hogy a reload a folyamatban lévő kéréseket megvárja-e; a B nem változtat rajta.
- **Queue workerek** (supervisor, `current/artisan queue:work`, `--max-time` 3600 s / 14400 s): a PHP a futó szkript
  útját feloldva rögzíti, ezért egy régi worker a régi release-en és a régi generáción fut tovább, amíg újra nem indul.
  - Ma egy vendor-swap épp ezt a futó workert keverné (ezért kell a fence). Generációkkal a régi worker konzisztens marad.
  - Feltétel: a régi generációt nem töröljük, amíg ilyen folyamat él (GC-szabály, 2.3).
  - A Phase B deploy ma is zárja a fence-et. A Phase A deploy után a worker a `--max-time` lejártával vált.
- **Scheduler** (oneshot timer): minden futás a `current`-ből indul, tehát az új release-t és generációt látja.

### 3.4 Olvasási jogosultságok

A generáció root:root, a könyvtárak 0755-ösek, a fájlok 0644-esek: a `www-data` olvassa, írni senki nem tudja (DAC). A
PHP-profilok közül egyik sem ad `w` jogot a `/var/www/wpcaregrid-production/**`-ra (MAC), az egységek pedig
`ProtectSystem=strict` alatt futnak. A `.incoming-*` 0700-as, ezért telepítés közben a PHP nem látja. A helper ezt
érvényesíti.

### 3.5 A környezeti szerződés változásai (pontosan)

- `scripts/deployment_environment_contract_2_1_42.py`: egy konstans és egy ellenőrzés (2.2). A `_ENVIRONMENT_FIELDS`,
  a `_PRODUCTION_KEYS`, a `CONFINEMENT_PIN`, a `SERVICE_SOURCE_*`, a seccomp és az admission-binding **nem** változik.
- A policy-fájl (`/etc/wpcaregrid-deploy/profiles/production-v2.1.42.json`) a 2.1.41-esből csak az öt
  forrás-pinben tér el, ahogy a korábbi verziókban.
- A runtime-csomag (`deploy/production-runtime/`, 1.0.0) nem változik.

## 4. Build- és kiadási lánc

### 4.1 Determinisztikus off-host build

Változatlanul a [PRODUCTION_VENDOR_REFRESH.md](PRODUCTION_VENDOR_REFRESH.md) §4 szerint:

- statikus PHP 8.5 ELF, `-n`, sha256-pinnel; Composer 2.8.4, sha256-pinnel;
- `install --no-dev --no-scripts --no-plugins --prefer-dist --no-autoloader`, utána
  `dump-autoload --no-dev --optimize`;
- módok 0755/0644, GNU tar `--sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner`;
- `--repeat`: két építés, azonos digest.

Új (B0): a `build_production_vendor.py` receiptje a `packages_sha256`-ot is kiírja, és a `generation.json`-t
előállítja a kimenet mellé.

### 4.2 Ellenőrzés (mind PASS kell)

```sh
C="python3 -I scripts/production_vendor_refresh_check.py"
$C lock-diff live.lock new.lock                 # informatív: a változás köre (carbon-only: changed=[nesbot/carbon])
$C packages-digest new.lock                     # ÚJ: = a generáció dir-neve
$C provenance new.lock <out>/vendor             # pontos, dev=false, nincs shadow, nem authoritative
$C tree <out>/vendor                            # tree_sha256 = NEWTREE, nincs szabálysértés
$C generation <out> new.lock                    # ÚJ: generation.json ↔ a fa és a lock önkonzisztens (build-elrendezés; a hoston: + --installed)
$C compare <G_prev>/vendor <out>/vendor         # csak a várt csomagok és a generált Composer-fájlok változnak
$C dist-vs-source <out>/vendor/<pkg> src/<pkg>  # minden változott/új csomagra: git archive <reference>
php composer.phar audit --locked --no-dev       # ignore nélkül tiszta (carbon esetén)
```

A `lock-diff` a B-ben **nem kapu**: nem-additív változás is megengedett, mert minden release a saját generációján fut.
A `FAIL` eredménye itt a változás leírása. A kapu a `provenance`, a `tree`, a `generation` és a `dist-vs-source`.

Runtime smoke off-host: az új head `git archive`-ja egy v2 bridge-dzsel (a B0 `bridge-v2` alparancsa pontosan a helper
bájtjait írja ki) az új generációra mutatva:

- `class_exists` a négy kulcsosztályra;
- `php artisan list` eldobható `.env`-vel;
- `Carbon::now()->translatedFormat('j M Y')`.

### 4.3 Feltöltés és telepítés (root szkript, B4)

1. `scp` deploy-ként (a helper `incoming`-ján kívül), majd `install -m 0600` a `/root/wpcg-vendor-gen-<datum>/` alá.
2. `sha256sum -c` (archívum, `generation.json`, lock).
3. A pinelt `install_vendor_generation.py` másolatának sha256-ját a merge-elt commithoz vetjük.
4. Futtatás:
   `python3 -I install_vendor_generation.py --archive … --archive-sha256 … --tree-sha256 … --packages-sha256 … --lock …`

A szkript lépései:

- a `state/deploy.lock` flock-ját tartja, hogy ne fusson deploy közben;
- tar-tagellenőrzés: csak `d` és `-` típus, csak `vendor/…`, nincs abszolút vagy `..` út, korlátok;
- kicsomagolás `.incoming-<rand>` (0700) alá;
- tree = `--tree-sha256`, provenance (lock-térkép = `installed.json`, `dev=false`, classmap-shadow) = `--packages-sha256`;
- `generation.json` írása, fsync, chmod **0644** (root:root; a spec szerint 0755 érvénytelen: `generation_json_mode`);
- `rename` a `<packages_sha256>` nevű, **nem létező** célra (előtte `lexists` ellenőrzés a lock alatt);
- a szülő fsync-je.

Ha a cél már létezik, csak ellenőriz (idempotens): eltérésnél FAIL, és nem nyúl hozzá. Ugyanez `--verify-only` és
`--gc-report` módban is fut.

### 4.4 Owner GO generációnként

A GO-ban szerepel:

- a `packages_sha256`, a `tree_sha256`, az `archive_sha256` és a `build_lock_sha256`;
- a PHP-binary sha256-ja;
- az installer-szkript sha256-ja.

A telepítés után a `--verify-only` kimenetét a PROJECT_STATUS rögzíti. **Swap-ablak nincs**, a deploy GO a szokásos
(V3 rekordok, CI a pontos headen).

## 5. Telepítések, root-lépések, kockázatok, visszaállítás

### 5.1 Root-lépések listája

| # | Lépés | Írás? | Leállás | Gyakoriság |
|---|---|---|---|---|
| R0 | Csak-olvasó mérés: `df` (`/var/www` és `/var/lib`), a `releases/` mérete és darabszáma, az élő release `_PRED_2141_*`-mérése (a 2.1.41 doksi eljárása), a betöltött profilok `releases/{,**} r` / `{,**} r` szabálya, a CLI `open_basedir`, OPcache-beállítások | nem | nincs | egyszer, plusz a pin előtt újra |
| R1 | Az installer-szkript elhelyezése (root 0644, sha256), **G0 telepítése** | igen (új könyvtár) | nincs | egyszer |
| R2 | 2.1.42 telepítése disabled-first (a 2.1.41 Phase B policy ideiglenes tiltása, majd bájtra visszaállítása) | igen | nincs | egyszer |
| R3 | 2.1.42 engedélyezése; `jobs close` → `preflight` PASS → `jobs open` | igen (policy) | jobs-fence pár percig | egyszer |
| — | Az első 2.1.42-deploy (controller, normál) — **egyirányú GO** | helper | normál reload | egyszer |
| R4 | G1 (carbon) telepítése | igen (új könyvtár) | nincs | nem-additív lockváltásonként |
| — | Carbon-head deploy (controller) | helper | normál reload | — |

Összesen 4 írási root-lépés (R1–R4), ebből generációnként egy ismétlődik.

### 5.2 Kockázatok

| Kockázat | Valószínűség / hatás | Csökkentés |
|---|---|---|
| Valamelyik profil mégsem olvassa a generáció-utat (a pont, a CLI `open_basedir`) | alacsony / a Phase B a buildnél (aktiválás előtt) HOLD-dal megáll; Phase A-nál az aktiválás utáni `_verify_runtime` bukik → automatikus pointer-rollback | B1 betöltött profilokkal (pozitív és negatív kontroll); R0-mérés; tartalék név |
| Hibás AppArmor-profil leállítja az FPM-et | **kiesik**: a B nem változtat profilt | — |
| FPM-leállás | nincs tervezett; csak a mai deploy-reload | — |
| Helper-visszaállás 2.1.42 → 2.1.41 | M4 előtt lehetséges; utána nem | M4 külön GO; az M4 egy csak-app release ugyanazzal a lockkal, így a hiba nem keveredik függőségváltással |
| `_PRED_2141_*` elcsúszik (release a mérés és a telepítés között) | közepes / fail-closed `release_*_identity_invalid` | a mérés közvetlenül a GO előtt; közben nincs release |
| Generáció hiányzik a deploykor (pl. heti Dependabot) | közepes / `vendor_generation_missing` HOLD, élesben nincs hatás | a runbook a generációt a merge előtt kéri; később a D3 automatizálása |
| Lemez: generációnként ~120 MiB, a G0 duplikálja a `shared/vendor`-t | alacsony | R0 `df`; GC-report |
| A régi worker a GC-zett generáción | alacsony / a worker lazy-load hibára fut | GC csak hivatkozatlan generációra, és csak a `--max-time` + workerek újraindítása után |
| Generáció-manipuláció (symlink, mód, tulaj, `.incoming`) | alacsony (csak root ír) | a helper teljes fa-ellenőrzése a jelöltnél és aktiválás előtt; tesztek |
| A teljes fa-hash ideje deployonként (~12 400 fájl) | alacsony / néhány másodperc **[nem mért]** | B3 lokális mérés valós fán |
| A bridge-osztályozás kétértelmű | alacsony | csak bájtra pontos v1 vagy újragenerált v2 fogadható el; mutációs teszt |
| Fej-elmozdulás a carbon-merge és a deploy között | ismert | változatlan szabály: közben nincs más merge |

### 5.3 Visszaállítás lépésenként

1. **R1 után (G0 telepítve, semmi más):** `rm -rf …/.vendor-generations/<G0>` root alatt, ha nincs hivatkozás
   (`grep -l` a release-bridge-ekben). A 2.1.41-re nincs hatás, mert nem nézi a könyvtárat.
2. **R2 után:** semmi teendő (`enabled=false`). Opcionálisan a 2.1.42 könyvtár eltávolítása, a 2.1.41 installer-cleanup
   mintájára.
3. **R3 után, az M4 előtt:** `production-v2.1.42.json` → `enabled=false`, a 2.1.41 policy marad (vagy bájtra
   visszaállítjuk); fence zárva → `production_deploy_controller_2_1_41.py preflight` PASS → fence nyitva. A vendor nem
   változott, ezért a 2.1.41 PASS-t ad.
4. **Az M4-deploy bukik:** a helper automatikusan visszaállítja a pointert a v1 `0ee4f182`-re (6427–6430 / 6476–6479),
   és a v1 szabállyal ellenőriz. Teendő: az ok elemzése; a 2.1.41-re visszaállás ekkor még lehetséges (3. pont).
5. **Az M4 után (v2 él):** csak előre. Hibánál új head deployja (a 2.1.42-vel), vagy az automatikus rollback az előző
   release-re. A 2.1.41-et ne engedélyezzük újra: a v2 bridge-re `release_vendor_bridge_content_invalid`-ot adna.
6. **A G1 (carbon) deployja bukik:** automatikus pointer-rollback az M4-es release-re (G0). A carbon visszavétele: új
   head a régi lockkal (G0 megvan), normál deploy.

## 6. Tesztelési terv

### 6.1 Egység- és öntesztek (B3)

Új `scripts/tests/production-helper-2-1-42-vendor-generations-test.py`, szintetikus, valódi fájl-metaadattal, valódi
bridge-dzsel és valódi PASS receiptekkel.

- v2 jelölt a saját generációján PASS; hiányzó generáció: `vendor_generation_missing`, és a pointer nem vált.
- Két release két generáción (a carbon-eset a repó valódi lockjaival: `9503ade6` → csak-carbon lock): mindkettő pontos
  PASS. Az élő release a régi, az új az új generáción.
- Hiba-rollback a v2 előző release-re: pointer-csak, PASS. Rollback a v1 `0ee4f182`-típusú release-re: a 2.1.41-es
  superset/exact szabály bájtra azonosan.
- A generáció-manipulációk mind FAIL:
  - a `generation.json` hiányzik, duplikált vagy ismeretlen kulcsot tartalmaz, túl nagy, rossz a tulajdonosa vagy a
    módja, symlink;
  - a dir név ≠ digest; `installed.json` `dev=true`; dev-csomag van benne;
  - tree-tamper (egy bájt, egy új fájl, mód, nlink 2, symlink, FIFO);
  - a `.vendor-generations` maga symlink, vagy rossz a tulajdonosa;
  - generáció a `.incoming-*` alatt; App\ classmap-shadow.
- A bridge-támadások mind FAIL:
  - v2 bájtok más digesttel;
  - v1 bájtok v2 symlinkekkel;
  - hiányzó vagy extra symlink, symlink egy másik generációba vagy a `shared/vendor`-ba;
  - relatív symlink-cél;
  - `composer` vagy `bin` hiányzik.
- AST-cenzus (a 2.1.41-es teszt mintájára):
  - a `_create_vendor_bridge` jelöltnél csak v2-t hoz létre;
  - a v1-ág csak a released/legacy úton érhető el;
  - a 6333-as megfelelő pontos ellenőrzés `full_tree=True`-val közvetlenül az egyetlen `_atomic_symlink(final, …)` előtt
    marad;
  - a bootstrap-út változatlan.
- Predecessor: `_PRED_2141_*` pontosan négy név; idegen 2.1.41-es release elutasítva.
- A 2.1.41 csomagjai 2.1.42-re rebase-elve:
  - installer, cleanup, CI evidence, DBA handoff, no-DDL;
  - owner/operator acceptance, owner runtime;
  - deploy-release, predecessor és vendor-transition. A vendor-transition a v1-ágra marad érvényes.
- B4: `scripts/tests/install-vendor-generation-test.py`. Tar-támadások: symlink-, hardlink-, FIFO-, abszolút- és
  `..`-tagok, a `vendor/`-on kívüli tag, túlméret. Továbbá: létező cél (idempotens PASS vagy FAIL eltérésnél), lock
  nélküli futás, rossz digestek, félbeszakadt `.incoming` (a helper figyelmen kívül hagyja).
- B0: `production-vendor-refresh-test.py`, a `packages-digest`, `generation` és `bridge-v2` alparancsok. Egyezés a helper
  `package_map`-jével (közös fixture).

### 6.2 Mutációk

Kézzel, minden commit előtt. Mindegyiknek viselkedés alapján kell bukatnia a csomagot, nem csak pin alapján.

- a jelölt v1-et kap;
- a v2 ág released/superset lazítással fut;
- a dir név és a digest kötése elhagyva;
- a tree-ellenőrzés elhagyva (`full_tree=False` aktiválás előtt);
- a `generation.json` kulcsellenőrzése elhagyva;
- a bridge digestjének a lockhoz kötése elhagyva;
- relatív symlink elfogadva;
- a `.incoming-*` elfogadva;
- a 6333-as ellenőrzés elhagyva;
- a v1-ág released+PASS feltétele elhagyva;
- az installer nem tartja a deploy-lockot;
- az installer létező célra `rename`-el.

### 6.3 Valódi E2E a CI-ben

**B1a: „Production-only confinement on Ubuntu 26.04 (isolated CI)” bővítése, vagy egy új, ugyanilyen runneren futó job.**
Ma csak fordít (`apparmor_parser -Q -K`, `ci.yml:47–53`), kernelbe nem tölt. Az új lépés:

1. A hat 1.0.31-es profil bájtjai tesztfixtúraként kerülnek a repóba, és a teszt a `CONFINEMENT_PIN` hash-eihez köti
   őket. Indok: a 1.0.31-es tree (`399c1f48`) **nincs a primary ágon** (csak a `t3/composite-1-0-31-disposable-vm-ci`
   ágon), a repóban a 1.0.29 az utolsó másolat. Ehhez jön a runtime profil.
2. `sudo apparmor_parser -r` (enforce) a betöltéshez. **[nem ellenőrzött]**: a hosted ubuntu-26.04 runner engedi-e a
   profil betöltését. Ha nem, az 1.0.31 disposable-VM harness (`vm/`) vagy egy saját VM a tartalék.
3. Fixtúra: `/var/www/wpcaregrid-production/releases/<sha>/` minimális Laravel-szerű fával és v2 bridge-dzsel, valamint
   `releases/.vendor-generations/<digest>/vendor` a repó saját lockjából Composerrel építve.
4. Pozitív próbák, `www-data`-ként (`setpriv`), a production seccomp-lánc nélkül:
   - `aa-exec -p wpcaregrid-php-cli-production-{runtime,build,deploy,phase2b} -- php8.5 -r 'require …/vendor/autoload.php; class_exists(…)'`;
   - a build profillal `package:discover` a jelölt-fán;
   - FPM: `systemd-run -p AppArmorProfile=wpcaregrid-php-fpm-production` a 1.0.30-as pool-lal és egy próba-kéréssel.
5. **Negatív kontroll** (hogy a profil tényleg érvényben van): ugyanaz a generáció egy nem engedélyezett úton
   (`/var/lib/wpcaregrid-deploy/production/vendor-generations/…`) → DENIED, a kernel-auditban látszik. Írási próba a
   generációba → DENIED.
6. Ugyanez pont nélküli névvel, a tartalék igazolására.

**B1b: „Isolated PHP 8.5 FPM compatibility” bővítése** (`scripts/tests/php-fpm/run-ci.sh`, `Dockerfile`, `entrypoint.py`,
`witness.py`). A konténer-kontextusban a `vendor/` nem másolódik közvetlenül. Helyette:

- két generáció (a repó lockja, és egy szintetikus második, egy csomag verzióváltásával) és két release, v2 bridge-dzsel;
- a docroot symlink-váltása + `kill -USR2` (reload) után a witness ellenőrzi:
  - minden osztály az új generáció realpath-járól töltődik (`ReflectionClass::getFileName`, `opcache_get_status()`
    scriptlistája);
  - egy kérésben nem fordul elő mindkét generáció útja.
- A meglévő negatív izolációs policy-tesztek változatlanok.

### 6.4 Valós fás lokális próba és staging

- **Valós fák, lokálisan** (mint a 2.1.41-nél): a valódi 2.1.42-kód szintetikus ownerrel a G0 (`94a04109…`) és a G1
  (friss carbon-build) fán:
  - v1 élő release → v2 jelölt G0-n → v2 jelölt G1-en;
  - hiba-rollback mindkét irányban;
  - a teljes fa-hash idejének mérése.
- **Staging:** a staging-next külön helper-vonalon fut (1.4.x), és más a profilkészlete. A 2.1.42 ott nem próbálható ki
  átírás nélkül. Javaslat: ne portoljuk most. A staging-próbát a B1 (valódi profilok, valódi kernel) és a valós fás
  lokális próba váltja ki. Ha az Owner mégis hosti próbát kér, egy eldobható VM a 1.0.31-es harness-szel a reális út
  **[nem ellenőrzött, mennyi munka]**.

## 7. PR-felosztás és sorrend

| PR | Ág (javaslat) | Fájlok | Tesztek | Review / kiadás | Függ | Helper |
|---|---|---|---|---|---|---|
| **B0** (első, kicsi) | `claude/vendor-generations-b0` | `scripts/production_vendor_refresh_check.py` (`packages-digest`, `generation`, `bridge-v2`); `scripts/build_production_vendor.py` (`packages_sha256`, `generation.json`); a normatív formátum-specifikáció a külön `docs/PRODUCTION_VENDOR_GENERATION_FORMAT.md` fájlban van (`generation.json`, v2 bájtok, CLI), nem ebben a dokumentumban | `production-vendor-refresh-test.py` bővítés; CI-lista | V3 QA + AppSec; app-release-be kerül, de runtime-hatása nincs | — | **2.1.41 alatt mehet** |
| B1 | `claude/vendor-generation-ci-e2e` | `.github/workflows/ci.yml`; `scripts/tests/vendor-generation-apparmor-e2e.{sh,py}`; a 1.0.31-es profil-fixtúrák + a hash-teszt; `scripts/tests/php-fpm/*` | maga az E2E | V3 QA + AppSec (CI-változás) | B0 (bridge-v2 bájtok) | **2.1.41 alatt mehet** |
| B2 | `claude/helper-2-1-42` (a) commit | a 2.1.41 nyolc fájljának verzió-másolata, `deploy/release-manifests/production-deployment-helper-2.1.42.json` | a rebase-elt csomagok | a B3-mal együtt review-zva | — | 2.1.42 |
| B3 | ugyanaz az ág, (b)–(d) commitok | backend (2.2), contract-konstans, `docs/PRODUCTION_HELPER_INSTALL_2_1_42.md`, pinek; (d) a `_PRED_2141_*` a hoston mérve, közvetlenül az install-GO előtt | 6.1, 6.2, valós fás próba | V3 AppSec + QA a 2.1.41 → 2.1.42 diffen; Owner GO: R2, R3 | B0, B1 zöld | 2.1.42 |
| B4 | `claude/vendor-generation-installer` | `scripts/install_vendor_generation.py` (stdlib, root, `--verify-only`, `--gc-report`), a sha256-ja a runbookban | `install-vendor-generation-test.py` | V3 AppSec (root-kód) + QA; Owner GO: R1 | B0 | **2.1.41 alatt mehet** (a G0 a 2.1.41-et nem zavarja) |
| B5 | `claude/vendor-generations-runbook` | új `docs/PRODUCTION_VENDOR_GENERATIONS_RUNBOOK.md`; a `PRODUCTION_VENDOR_REFRESH.md` „legacy, superseded” jelölése; PROJECT_STATUS | doc-lint | V3 QA | B3, B4 | — |
| B6 | `claude/carbon-3-15-2` | csak-carbon `composer.lock`; az ignore törlése a `composer.json`-ból és a `TEMPORARY_AUDIT_IGNORES`-ból (`scripts/tests/ci-supply-chain-policy-test.py:174`); kiváltja a #596-ot | CI | V3; **merge csak a 2.1.42 engedélyezése, az M4 és a G1-telepítés után** | B3 élesítve, R4 | 2.1.42 |
| B7 | státusz | PROJECT_STATUS (G0/G1 digestek, receiptek) | — | V3 | B6 kiadva | — |

**Első, kicsi, biztonságos PR: B0.** Csak off-host tooling és formátum-specifikáció. Nem fut a hoston, nem érinti a
helpert, a runtime-ot és a lockot. Rögzíti a `packages_sha256` és a v2 bridge pontos bájtjait, amelyekre minden további
PR épít.

**A mostani 2.1.41-gyel kiadható:** B0, B1, B4 (mind tooling, CI vagy dokumentum), a #593 (remote updates PR-1, csak
app), és a G0 telepítése (R1).

**Új helpert igényel:** minden v2 bridge (B3), és így a carbon (B6).

**Kritikus sorrendi szabály** (változatlan a korábbi tervből): a carbon-lock nem kerülhet a primaryre, amíg a 2.1.42
nincs engedélyezve **és** a G1 nincs telepítve. Különben a head kiadhatatlan, és minden más release blokkolódik.

A **#593 időzítése:** ha kész, adjuk ki a 2.1.41-gyel **a `_PRED_2141_*` mérése előtt**. Ha a 2.1.42 után jön, ő lehet
az M4 (az egyirányú, csak-app első v2-deploy). Mindkettő jó. A második egy release-szel kevesebb, de az M4-et a #593
review-ja köti.

## 8. Becsült idő és döntések

### 8.1 Becslés (munkanap, review-ciklusokkal)

| Tétel | Becslés |
|---|---|
| B0 | 1–2 |
| B1 (a runner-betöltés kérdése miatt bizonytalan) | 2–4 |
| B2 + B3 (logika ~300–400 sor, tesztek ~800 sor; a 2.1.41 ~150 + 500 volt) | 5–8 |
| B4 | 2–3 |
| B5 | 1 |
| Host-lépések (R0–R4, a deployok) | 2–3 nap, elosztva |

**Összesen kb. 2–3 hét naptári idő a carbon élesítéséig.** A korábbi terv a B-re 3–5 hetet becsült, mert AppArmor- és
confinement-változással számolt; ez itt kiesik.

### 8.2 Döntések (elfogadva 2026-12-10, az ajánlások szerint)

**Elfogadva 2026-12-10.** A user a B-opciót választotta, és a D1–D6 döntéseket az ajánlások szerint elfogadta:

- **D1:** a generációk helye `releases/.vendor-generations/<packages_sha256>/` (nem a `shared/vendor-generations/`).
- **D2:** a generáció-kulcs a csomagtérkép-digest (`packages_sha256`), nem a lock sha256-ja.
- **D3:** a generációt egy külön, pinelt root szkript (`install_vendor_generation.py`) telepíti, nem a helper.
- **D4:** a 2.1.42-ben a jelölt mindig v2 bridge-et kap; ha a generáció hiányzik, az eredmény HOLD (nincs v1-tartalék).
- **D5:** az első v2-deploy (M4) csak app-változás ugyanazzal a lockkal, külön, egyirányú Owner GO-val.
- **D6:** a lock-változás csak `nesbot/carbon` 3.15.1 → 3.15.2; a #596 nem mergelődik.

A tartalékként említett pont nélküli `releases/vendor-generations/` csak akkor jön szóba, ha a B1 E2E a pontos utat
nem igazolja; ez új döntés lesz. Az alábbi lista a döntés előtti, eredeti változatokat őrzi.


1. **D1 – A generációk helye:** a `releases/.vendor-generations/` (**ajánlott**: nincs AppArmor-, confinement- és
   admission-változás; a B1 igazolja), tartalékként a pont nélküli `releases/vendor-generations/`; vagy a
   `shared/vendor-generations/` (új confinement 1.0.32 + admission + reload, +2–4 hét).
2. **D2 – Generáció-kulcs:** a csomagtérkép-digest `packages_sha256` (**ajánlott**: a mai szabállyal azonos; ha csak a
   content-hash változik, újrahasznosul), vagy a lock sha256-ja (több generáció, szigorúbb kötés a generált
   Composer-fájlokra).
3. **D3 – Ki telepíti a generációt:** egy külön, pinelt root szkript, Owner futtatja generációnként (**ajánlott v1**: a
   helper nem kap írási jogot a vendorhoz); vagy egy új helper-művelet (`install-vendor-generation`, kevesebb kézi
   lépés, de szélesebb helper-hatókör; a heti Dependabot-automatizáláshoz később kellhet).
4. **D4 – Jelöltszabály a 2.1.42-ben:** mindig v2, és generáció nélkül HOLD (**ajánlott**: egy út, a legacy-kód csak
   olvas); vagy v1-tartalék, ha nincs generáció (két aktív út, nehezebb review).
5. **D5 – Az egyirányú ajtó (M4):** az első v2-deploy egy csak-app release ugyanazzal a lockkal (pl. #593), külön GO-val
   (**ajánlott**); vagy közvetlenül a carbon-head (egy deploy-jal kevesebb, de a v2-átállás és a függőségváltás egy
   lépésbe esik).
6. **D6 – Lock-tartalom:** csak carbon, a #596 bezárva (**ajánlott**, változatlan a korábbi tervből); vagy a Dependabot
   három csomagja. A B-ben ez technikailag mindegy, de a `symfony/clock` minor bump külön review-t kér.

## 9. Mit nem tartalmaz ez a terv

- Nincs kód, nincs PR, és nem történt host-mérés.
- Ismeretlen értékek:
  - a `_PRED_2141_*` értékei;
  - a G1 digestjei;
  - a host szabad lemezterülete és a `releases/` mérete;
  - a CLI `open_basedir`;
  - a hosted runner AppArmor-betöltési képessége;
  - a teljes fa-hash ideje.
- A staging-next helper-vonal nem része a tervnek. Ott a `shared/vendor` továbbra is a régi módon frissül.
