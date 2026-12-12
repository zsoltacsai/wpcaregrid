# Release-enkénti vendor-generációk (B-opció, #595): részletes, implementálható terv

**B3 pontosítás (2026-12-11, csak forrás és izolált tesztek).** Az R.1 és R.3 első kiadásra vonatkozó
példáit két ponton felülírja az [aktuális helperleírás](PRODUCTION_HELPER_INSTALL_2_1_42.md).
Az élő v1 előd a `4f70acf9`, a release-artifact SHA-256 még N0-mérésre vár. A `composer.lock` változása
kívül esik a Phase A engedélylistáján, így az N4 migráció nélkül is Phase B próbát igényel. A pointerváltás
utáni hiba vagy receipt nélküli megszakítás ekkor zárt fence melletti helyreállítást igényel. Az R.1-ben
leírt automatikus pointer-rollback csak a Phase A ágra érvényes. A #604 lock és auditkivétel N4-ig marad.
A B1 mindkét feladata sikeres volt az `e62abb80` commiton, a rejtett generációs út marad.

**B4 megvalósítás (2026-12-11, csak off-host próba).** Az [installer](../scripts/install_vendor_generation.py)
a [B0 ellenőrző](../scripts/production_vendor_refresh_check.py) pontosan rögzített bájtjait használja.
Az R.2 és 4.3 szerinti root staginghez **mindkét fájlt** egymás mellé kell másolni. Az installer SHA-256 értéke
`ce3b4c1252d7ff961e4aa630b24100a5799dc7c7cb5826bc48555a38e8381a06`, az ellenőrzőé
`adb5e66e456e661684723d19fd0ace95cbe1ded8d961955cf6fceca8a6b46f89`.
Python 3.11+ szükséges. Minden bemeneti útvonal abszolút, a teljes útvonal root:root tulajdonú és csoportnak vagy
másoknak nem írható. Az archívum mellett legyen a build kanonikus `generation.json` fájlja, vagy adjuk meg
a `--generation` kapcsolóval. A meglévő `deploy.lock` kötelező. A három digestet a jóváhagyott értékekből
kell megadni. A build lock SHA-256 értékét is ellenőrizzük a jóváhagyott értékkel a staging során.
A `--verify-only` és a `--gc-report` ugyanazokat a bemeneteket kéri, és nem ír. A jelentés az adott generációra
mutató v2 bridge-eket és a be nem sorolható release-eket listázza. Futó PHP-folyamatokat nem vizsgál, törlésre
nem jogosít. A 4f70acf9 kiadással a #602 már éles, így az N5 a második v2 kiadás lesz egy későbbi primary headből.

Státusz: **terv, a D1–D4 döntések érvényesek; a D5, a D6, a kritikus sorrendi szabály, a B6 és az M4–M6 a #601 miatt
felülvizsgálva (2026-12-10). Az érvényes végrehajtási terv az [R. fejezet](#r-felülvizsgált-végrehajtási-terv-a-601-után-2026-12-10);
ahol az R és a 0–9. fejezet eltér, az R nyer.** Nincs implementáció, nem történt szerver-hozzáférés, semmi nem futott a hoston.
Alap: `claude/vendor-generations-plan` @ `5d50576d` (= `9503ade6` + a #595 terv). A sorszámok a
`scripts/deployment_backend_v2_1_41.py` fájlra vonatkoznak, ha más fájl nincs megnevezve. Ez a dokumentum a
[PRODUCTION_VENDOR_GENERATIONS_PLAN.md](PRODUCTION_VENDOR_GENERATIONS_PLAN.md) 3.B szakaszát váltja ki; az A-opció
ott leírt tartalma érvényes marad, de a user a B-t választotta.

> **FELÜLVIZSGÁLVA a #601 után (Owner-döntés 2026-12-10).** A [#601](https://github.com/zsoltacsai/wpcaregrid/pull/601)
> (laravel/framework 13.46.0 + nesbot/carbon 3.15.2 + guzzlehttp/guzzle 8.6.5 + guzzlehttp/psr7 3.6.1 +
> phpseclib 3.0.59, audit-ignore nélkül) a 2.1.42 élesítése **előtt** került a primaryre (merge `6d915e75`). Emiatt
> **superseded** (a régi szöveg a helyén marad, de jelölve): a **kritikus sorrendi szabály** (7.), a **D5** és a **D6**
> (8.2), a **B6** és a **B7** sor (7.), az **1.4** migrációs tábla (M1–M6), az **5.1** root-lépéslista, az **5.3**
> 4–6. pontja és a **6.1**/**6.4** „csak-carbon" tesztesetei. A helyettük érvényes terv az **R. fejezet** (közvetlenül
> alább). A D1–D4, a 1–4. fejezet technikai tartalma (helyek, formátum, helper-változások, confinement, build-lánc)
> érvényes marad.

**Normatív bájtok és CLI:** a `generation.json` kanonikus bájtjai, a v2 bridge bájtjai, a generáció-kulcs képlete és a
`production_vendor_refresh_check.py` alparancsainak formája a
[PRODUCTION_VENDOR_GENERATION_FORMAT.md](PRODUCTION_VENDOR_GENERATION_FORMAT.md) fájlban van (B0, #595). Ha ez a
dokumentum és az a fájl bájtban vagy CLI-formában eltér, az nyer; az alábbi példák szemléltetők.

Jelölés: **[nem ellenőrzött]** = a repóból nem bizonyítható, mérni vagy tesztelni kell, mielőtt döntés épül rá.

## R. Felülvizsgált végrehajtási terv a #601 után (2026-12-10)

> **KÉSZ az N4 forrás-PR-ban (2026-12-12), eredeti TODO (lock-hold release, Owner-döntés 2026-12-11):** az N4-ben állítsuk vissza a #601 lockot
> (`git show 6d915e75:composer.lock`-kal egyenértékűen), távolítsuk el a root `config.audit.ignore` összes elemét,
> és szüntessük meg a `validate_no_audit_relaxation` lock-hold kivételét. A guard ismét utasítson el minden
> `config.audit` és `config.policy` használatot.

Csak terv. Nincs kód-, helper-, lock-, `composer.json`-, CI- vagy szerverváltozás. Alap: primary @ `6d915e75` (#601
merge). A sorszámok a 2.1.41-es backendre vonatkoznak; a 2.1.42-ben a megfelelő helyekre (2.2-es tábla).

### R.0 Kiinduló tények (a repóból mérve, 2026-12-10)

| | Élő release (L) | Jelölt (H) |
|---|---|---|
| SHA | `0ee4f182` (#591), helper 2.1.41, durable PASS receipttel | a primary head a GO pillanatában; ma `6d915e75` (#593 + #601) |
| Bridge | **v1** → `shared/vendor` (tree `94a04109…`, archívum `6b89890e…`) | **v2** → saját generáció (a 2.1.42 építi) |
| `composer.lock` sha256 | `15095251…` (= `9503ade6`) | `cd8bc535f5e4c6899ef0987d52dc5545ae9cf4e69d39184fc8a6ea5598cde376` |
| `packages_sha256` (generáció-kulcs) | **G0** = `4f8d69703946450a8165c523226fa1227b5baecc571a1cc754c0d029420b48e6` | **G1** = `3be0896624a5c6c678678c1e384abbed70bb6778493ef7a77a45f7a332005c47` |
| Csomagok | 97 | 97 |

- `lock-diff L H`: `removed=[]`, `added=[]`, `changed=[guzzlehttp/guzzle, guzzlehttp/psr7, laravel/framework,
  nesbot/carbon, phpseclib/phpseclib]`. A `content-hash` (`f4d32edd…`) és a `plugin-api-version` (`2.11.0`) azonos.
  A top-level vendornevek nem változnak.
- `git diff --name-only 0ee4f182 6d915e75`: 31 fájl, ebből **semmi** a `database/`, `config/` és `bootstrap/` alatt.
  Az H a repó szerint migráció nélküli (Phase A) release. A végleges besorolás a release-manifesté.
- **A 2.1.41-gyel semmi nem release-elhető:** minden mostani és jövőbeli head ezt a lockot hordozza. A jelölt pontos
  szabálya (1416) a változatlan `shared/vendor` ellen `composer_vendor_lock_mismatch`-et ad (1450/1465/6333), és a
  helper csak a primary headet adja ki (`primary_sha_is_not_latest`). Hotfix-út az N4-ig nincs.
- **Két mellékhatás:**
  - Az élő release biztosan `0ee4f182` marad, amíg a 2.1.42 nem él. A `_PRED_2141_*` mérése így nem csúszhat el (a
    régi „mérés és telepítés között nincs release" szabály magától teljesül).
  - *(2026-12-10-i állapot, #604 előtt: 2026-12-11 óta a primary a `0ee4f182` lockot tartja, ideiglenes, Owner által elfogadott `config.audit.ignore`-ral; az ignore-t az N4 távolítja el. Lásd PROJECT_STATUS.)*
  - A 2.1.42 engedélyezése után a „vissza a 2.1.41-re" út csak a `preflight`/fence működését adja vissza, release-t
    nem. Régi lockos head nem jöhet: egy lock-revert a primaryn újra behozná a 13.44.1 / carbon 3.15.1 / guzzle 8.6.0 /
    phpseclib 3.0.58 advisory-jait, és a CI audit-lépése (`validate_no_audit_relaxation`, ignore nélkül) bukna.

### R.1 Az új első v2-deploy (N4)

**Mit fogad el pontosan a 2.1.42** (élő L = v1, jelölt H = v2 a G1-en):

1. **Élő/előző release (L), legacy ág.** A bridge-osztályozás (1.3) v1-et lát, ezért a 2.1.41-es szabály fut,
   bájtra változatlanul, a `shared/vendor` ellen: released + durable PASS receipt (5861, 6032; a gyakorlatban pontos
   egyezés). Ehhez kell: a `shared/vendor` bájtra változatlan (tree `94a04109…`), a `releases/0ee4f182…` és a PASS
   receiptje érintetlen. **A G0 itt nem szerepel.**
2. **Jelölt (H), v2 ág, mindig pontos:**
   - `packages_sha256(lock(H))` = G1;
   - `_verify_vendor_generation(G1, full_tree=True)`: dir-lánc root:root 0755, nem symlink, nem `.incoming-*`;
     `generation.json` kanonikus, hat kulcs, `packages_sha256` = dir név; `installed.json` `dev=false`,
     `dev-package-names == []`, az újraszámolt digest = G1; a teljes fa újraszámolva = `tree_sha256`; nincs
     classmap-shadow; `autoload.php` megvan;
   - v2 bridge a FORMAT §4 bájtjaival a G1-re, a generáció minden top-level nevére egy abszolút symlink, pontos
     leltár; a bridge digestje = `packages_sha256(lock(H))`;
   - ha a G1 hiányzik: `vendor_generation_missing`, HOLD, a pointer nem vált.
3. **Build-lépések** (`package:discover`, `config:cache` a build-profillal, 6210 → 4921). Ez az első valódi olvasás a
   generáció-úton a hoston, a betöltött AppArmor-profilokkal. Hiba esetén a deploy az aktiválás előtt áll meg.
4. **Közvetlenül a pointer-váltás előtt** (6333 megfelelője): ismét pontos + `full_tree=True` a H-ra.
5. **Pointer-váltás** (`_atomic_symlink(final, …)`, 6339), FPM-reload, `_verify_runtime`, bounded acceptance, PASS
   receipt. A receipt új, csak információs kulcsai: `vendor_generation: {packages_sha256, tree_sha256}` és (a FORMAT §1
   javaslata szerint) a release `lock_sha256`-ja. A GO-ban elvárt: `lock_sha256` = a G1 `build_lock_sha256`-ja
   (`cd8bc535…`).

**Melyik generáció kell előre:** csak a **G1** (`3be08966…`). Az N4, az N4 hiba-rollbackje és a megszakított
aktiválás helyreállítása mind az L-re vezet, a v1-szabállyal, a `shared/vendor` ellen.

**Kell-e a G0?** Az N4-hez és a rollbackjéhez **nem**. A G0 csak akkor kellene, ha egy későbbi primary head újra a
régi csomagtérképet hordozná (lock-revert). Ezt ma a CI audit-lépése blokkolja (R.0). Javaslat: a G0-t **ne** telepítsük
a migrációban. Az archívum (`6b89890e…`) és a receipt maradjon meg off-host, így a G0 szükség esetén egy B4-futással
telepíthető. **Owner-döntés 2026-12-10: a G0-t nem telepítjük** (R.5/1).

**Az egyirányú ajtó pontos pillanata:**

| Szakasz | Állapot | Vissza a 2.1.41-re? |
|---|---|---|
| N4 előtt, és az N4 bármely, a 6339 előtti HOLD/FAIL-ja | L él, érintetlen | igen (csak preflight/fence, R.0) |
| **6339 `_atomic_symlink(final, …)`** = commit-pont | H él, receipt még nincs | **nem**: csak a 2.1.42 tudja lezárni vagy visszaállítani. A 2.1.41 a H-n `composer_vendor_lock_mismatch`-csel bukna (receipt nélkül a pontos ágon, 1416; receipttel a released ágon, 1418–1419) |
| **Az N4 PASS receiptje** = az ajtó bezárul | H él, L az „előző" | nem. Az L-re nincs út (nincs rollback-művelet, csak a primary head adható ki) |

**Rollback, ha az N4 elbukik:**

- **(a) Aktiválás előtt** (G1 hiányzik vagy hibás, bridge-, build- vagy AppArmor-hiba): az L érintetlen, nincs
  teendő. Elemzés után új N4-kísérlet (G1 újratelepítése vagy a 2.1.42 javítása), vagy a 2.1.42 tétlenül hagyása, vagy a
  2.1.41-policy visszaállítása (5.3/3).
- **(b) Aktiválás után, receipt előtt** (runtime/acceptance-hiba): a helper automatikusan visszaállítja a pointert az
  L-re (6426–6431 / 6475–6480), FPM-reload, `_current_release(released=True)` az L-en → legacy v1 ág → FAIL-receipt
  `previous_sha = 0ee4f182`-vel. Ezután az ajtó még nyitva van.
- **(c) A helper a 6339 és a receipt között megszakad:** a következő 2.1.42-hívás (`preflight`/`deploy`) a
  megszakított aktiválást rendezi (2347, 2408–2411): acceptance PASS → receipt (az ajtó bezárul), különben vissza az
  L-re. Ilyenkor a 2.1.41-et **tilos** engedélyezni.
- **(d) `rollback_verification_failed`:** ugyanaz az incidens-út, mint ma a 2.1.41-gyel: fence zárva, STOP, Owner.
  Új kézi pointer-út nincs ebben a tervben.
- **Mit kell megőrizni a második v2-deployig (N5):** a `shared/vendor` bájtjai (`94a04109…`), a `releases/0ee4f182…`
  könyvtár és a PASS receiptje, a `vendor-archive/` és az off-host archívumok. Az N5 után az L se nem élő, se nem
  előző. A `shared/vendor` és a legacy kód eltávolítása a 2.1.43+ döntése.
- **Az N4 PASS után észlelt hiba** (pl. regresszió a laravel 13.46-ban): csak előre. Új head a primaryn
  (app-javítás, vagy célzott lock-változás → új generáció G2: build + B4 + deploy). A `0ee4f182`-re nincs út.

### R.2 A G1 off-host buildje és a telepítés root-lépései

**Build (off-host, deploy- vagy fejlesztői gépen, nem rootként):**

- Bemenet: `git show <H>:composer.json` és `git show <H>:composer.lock` (sha256 `cd8bc535…`). Ha a GO előtt újabb
  lock-változás kerül a primaryre, az új G-t újra kell építeni. A #602 nem változtat a lockon, a G1-et nem érinti.
- Toolchain, változatlanul a 2026-12-09-i buildből: PHP 8.5.13 statikus ELF (`a4c38289…`, `-n`), Composer 2.8.4
  (`c4c4e2e1…`, a szkript pineli).
- **Composer 2.8.4 / PHP 8.5 kompatibilitás:**
  - Az új lockot Composer 2.11 írta (`plugin-api-version` 2.11.0, `published-time` mezők: 15 db). Ugyanez igaz az
    élő lockra is (2.11.0, 10 db `published-time`), és abból a 2.8.4 2026-12-09-én reprodukálható fát épített.
    Az `install` a lockból nem old fel, ezért a 2.11 security-blocking itt nem játszik.
  - A csomagok PHP-igénye (laravel `^8.3`, carbon `^8.1`, guzzle/psr7 `^7.4 || ^8.0`, phpseclib `>=5.6.1`, platform
    `^8.4.1`) a 8.5-tel teljesül.
  - **[nem ellenőrzött az új lockon]**: a `--repeat` build igazolja.
- Parancs:
  `python3 -I scripts/build_production_vendor.py --composer-json … --composer-lock … --php … --php-sha256 a4c38289…
  --composer-phar composer-2.8.4.phar --out $OUT --repeat`. **`--old-archive` nélkül:** az a 2026-12-03-i
  `b098ed4b…`-ra van pinelve, nem a G0-ra. A G0-val való összevetés a checker `compare`-jével megy (lent).
- **A receipt kulcsai, amelyek a GO-ba kerülnek** (`build-receipt.json`): `toolchain.php_sha256`, `toolchain.php_version`,
  `toolchain.composer_version`, `toolchain.composer_phar_sha256`, `inputs.composer_json_sha256`,
  `inputs.composer_lock_sha256` (= `cd8bc535…`), `archive`, `archive_sha256`, `packages_sha256` (= G1),
  `generation_json_sha256`, `tree_sha256`, `files`, `directories`, `bytes`, `package_count` (97), `repeat` (nem null,
  azonos digestek). Mellette a `generation.json` (hat kulcs, kanonikus bájtok).
- **Ellenőrzés (mind PASS, kivéve az informatívakat):**
  - `packages-digest new.lock` = G1;
  - `provenance new.lock $OUT/vendor`;
  - `tree $OUT/vendor`;
  - `generation $OUT new.lock`;
  - `compare <G0>/vendor $OUT/vendor` (a `6b89890e…` kicsomagolva): **informatív FAIL**; a `changed_package_files`
    és az új/hiányzó fájlok csak a `vendor/{laravel/framework, nesbot/carbon, guzzlehttp/guzzle, guzzlehttp/psr7,
    phpseclib/phpseclib}` alatt, plusz a generált Composer-fájlok. Bármi más: STOP;
  - `dist-vs-source` mind az öt csomagra (`git archive <reference>`);
  - `composer.phar audit --locked --no-dev` ignore nélkül tiszta;
  - runtime-smoke a `bridge-v2 <G1> --raw` bridge-dzsel: `class_exists` a kulcsosztályokra, `php artisan list`
    eldobható `.env`-vel, `Application::VERSION === '13.46.0'`, `Carbon::now()->translatedFormat('j M Y')`.

**Telepítés (root, B4-installer; N1):**

1. Deploy-ként `scp`: archívum, `generation.json`, `build-receipt.json`, `new.lock`, `install_vendor_generation.py`
   (a helper `incoming`-ján kívülre).
2. Root (jelszókártya): `install -m 0600` a `/root/wpcg-vendor-gen-<dátum>/` alá; `sha256sum -c`; az installer sha256-ja
   = a merge-elt commit fájljáé.
3. `python3 -I install_vendor_generation.py --archive … --archive-sha256 … --tree-sha256 … --packages-sha256
   3be08966… --lock new.lock` (az első futás hozza létre a `releases/.vendor-generations` root:root 0755 könyvtárat).
4. `--verify-only`, majd `production_vendor_refresh_check.py generation <G1-dir> new.lock --installed` (csak olvas).

A forgalomra nincs hatása. A 2.1.41 a könyvtárat nem nézi. Lemez: kb. 120 MiB és ~12 400 fájl (N0 `df`).

### R.3 Új lépéssor, a megmaradt B PR-ok és a GO-pontok

**Host-lépések (mind Owner GO, mind root jelszókártya):**

| # | Lépés | Ír? | Forgalom | Rollback | Kockázat |
|---|---|---|---|---|---|
| N0 | Csak olvasó mérés: `df`; a `releases/` mérete; a `shared/vendor` tree = `94a04109…`; a `0ee4f182` PASS receiptje; `_PRED_2141_*`; a betöltött profilok `releases/{,**} r` szabálya; CLI `open_basedir`; OPcache; `TRUSTED_PROXIES` (R.4) | nem | nincs | — | alacsony |
| N1 | Az installer elhelyezése, **G1** telepítése (a G0-t nem, Owner-döntés R.5/1) | igen (új könyvtár) | nincs | a G1 törlése root alatt, amíg nincs rá hivatkozó bridge | alacsony |
| N2 | 2.1.42 telepítése disabled-first | igen | nincs | `enabled=false`, a 2.1.41 marad | alacsony |
| N3 | 2.1.42 engedélyezése; `jobs close` → `preflight` PASS (L, legacy ág) → `jobs open` | igen (policy) | fence pár percig | 5.3/3 (csak preflight/fence-képesség, R.0) | közepes (első 2.1.42-futás élesben) |
| **N4** | **Az első v2-deploy: H a G1-en (Phase A), egyirányú GO** | helper | normál reload | R.1 (a)–(d) | **közepes–magas** (az ajtó, plusz 5 csomag, plusz #593) |
| N5 | A második v2-deploy: a **#602** (Owner-döntés R.5/2): az első v2 → v2 deploy, az L kikerül az „előző" helyről | helper | normál reload | automatikus pointer-rollback a H-ra (v2, pontos) | alacsony–közepes |

**A megmaradt PR-ok (méret és sorrend szerint):**

| PR | Tartalom (változás az eredeti 7. fejezethez képest) | Méret | Függ | Review / GO | Root? | Kockázat |
|---|---|---|---|---|---|---|
| **B1** CI AppArmor/FPM E2E | mint a 6.3, de a második generáció **valódi**: G0 a `0ee4f182` lockjából, G1 a head lockjából (szintetikus helyett). A witness az `Application::VERSION`-t is mutatja (13.44.1 ↔ 13.46.0), és ellenőrzi, hogy egy kérésben nem keveredik a két generáció | 2–4 nap | B0 (kész) | V3 QA + AppSec (CI) | nem | közepes: a hosted runner nem biztos, hogy betölti a profilokat; tartalék az 1.0.31-es VM-harness (+napok). **A D1 útvonalát ez igazolja: B3 előtt kell** |
| **B4** root installer | mint a 4.3 / 6.1. Az első futás a `.vendor-generations` könyvtárat is létrehozza. Létező kulcsnál a `generation.json` bájtjait veti össze (FORMAT §1) | 2–3 nap | B0 | V3 AppSec (root-kód) + QA | GO + kártya az N1-nél | alacsony–közepes (tar-kezelés rootként) |
| **B2+B3** helper 2.1.42 | mint a 2.2, ezekkel: **(i)** a tesztek az R.1 útjait fedik valódi lockokkal: v1 élő (`0ee4f182`-típus, G0-térkép a `shared/vendor`-ban) → v2 jelölt **másik** lockkal a G1-en; hiba-rollback a v1-re; megszakított aktiválás v1 bázissal; második v2-deploy (előző = v2). **(ii)** receipt: `vendor_generation` + `lock_sha256`. **(iii)** a `_PRED_2141_*` az N0-ban mérve; elcsúszni nem tud (R.0). **(iv)** valós fás lokális próba G0 (`94a04109…`) + G1 (friss build) fán | 5–8 nap | B0, B1 zöld; a valós fás próbához a G1 build | V3 AppSec + QA a 2.1.41 → 2.1.42 diffen | GO + kártya az N2-nél, N3-nál | magas (deploy-út); csökkenti az AST-cenzus, a mutációk és a pontos v2-szabály |
| **B5** runbook | `PRODUCTION_VENDOR_GENERATIONS_RUNBOOK.md`: N0–N5 parancsszinten, a G1 build és ellenőrzés (R.2), a GO-sablon digestjei; a `PRODUCTION_VENDOR_REFRESH.md` „legacy, superseded" jelölése | 1 nap | B3, B4 | V3 QA | nem | alacsony |
| ~~B6~~ | **megszűnt:** a lock (#601) már a primaryn van | — | — | — | — | — |
| B7 → **N4/N5 státusz** | PROJECT_STATUS: G1 digestek, receiptek, az N4 PASS | — | N4 | V3 | — | — |

**Kritikus út:** B1 ∥ B4 → B3 → B5 → N0 → N1 → N2 → N3 → N4. Kb. 2–3 hét naptári idő (8.1, a B6 nélkül). Ennyi
ideig nincs production release.

**Új sorrendi szabályok** (a régi „a lock nem kerülhet a primaryre" helyett):

1. **Merge-freeze a primaryn** a G1-GO-tól az N4 PASS-ig. A helper csak a mindenkori primary headet adja ki: minden
   merge új H-t jelent (új V3-rekordok és CI). Ha a merge lockot is változtat, új G is kell.
2. Az N4 előtt **nem** változhat a `shared/vendor`, és nem törölhető a `releases/0ee4f182…` és a receiptje.
3. A G1 telepítése (N1) az N4 GO előfeltétele. A helper hiányzó generációnál HOLD-ot ad (D4), de erre ne építsünk.

### R.4 A #593, a #602 és a `TRUSTED_PROXIES`

- **#593** (`target_version` pin) a `4f95e77f`-ben merge-elve, a #601 előtt. Külön kiadni már nem lehet: az **N4
  része**. Production-hatása nincs, amíg nincs update-felület.
- **#602** (Owner: a három Stripe-kulcs megadása; nyitott, nincs benne migráció, lock- vagy env-változás). Két út:
  - **(a)** merge az N4 előtt → egy közös első v2-deploy (#593 + #601 + #602). Egy deploy-jal kevesebb, de az
    egyirányú lépés app-felülete nő (Owner-mutáció).
  - **(b)** merge az N4 PASS után → az **N5** (**Owner-döntés 2026-12-10: ez**). Az N4 kisebb marad. Az N5 az első v2 → v2 deploy (az
    előző release v2), és kiveszi az L-t az „előző" helyről. Ugyanaz a G1 kell hozzá.
- **`TRUSTED_PROXIES`** (a #601 PROJECT_STATUS Owner-teendője): **lezárva 2026-12-10.**
  - Az Owner root alatt ellenőrizte: a production `shared/.env`-ben `TRUSTED_PROXIES=` üres (nem `*`). Üres értéknél
    az app nem hívja a `TrustProxies::at()`-et, így nincs megbízható proxy. Az `X-Forwarded-For` nem írja felül a
    `request()->ip()`-t, ezért az élő 13.44.1-en nincs kitettség. Nincs teendő.
  - **Nem néztük:** az élő release cache-elt configját
    (`current/bootstrap/cache/config.php`, `'trusted_proxies'` kulcs). Minden release `config:cache`-sel épül
    (6210 → 4921), ezért a hatályos érték a cache. Az eltérés csak akkor lehetséges, ha a `.env` a `0ee4f182` buildje
    vagy az utolsó kézi `config:cache` óta változott. Erről nincs adat, ezért alacsony a kockázat.
    Az N0 csak olvasó mérése ezt az egy kulcsot megnézheti
    (`grep -o "'trusted_proxies' => [^,]*" …/current/bootstrap/cache/config.php`; a fájlt soha nem `cat`-oljuk).
  - Az N4 az üres `.env`-értékből épít új config-cache-t.

### R.5 Owner decisions 2026-12-10 (a korábbi nyitott kérdések helyett)

1. **G0:** **nem** telepítjük. Az N1 csak a **G1**-et (`3be08966…`) telepíti. Az archívum (`6b89890e…`) és a receipt
   off-host megmarad, így a G0 szükség esetén egy B4-futással telepíthető.
2. **#593 / #602:** a #593 az **N4** része. A #602 külön **N5**, az első v2 → v2 deploy, az N4 PASS után merge-elve.
3. **`TRUSTED_PROXIES`:** a production `shared/.env`-ben `TRUSTED_PROXIES=` **üres** (nem `*`). Nincs megbízható
   proxy, nincs teendő (R.4).
4. **Merge-freeze** a primaryn a G1-GO-tól az N4 PASS-ig: **elfogadva**.
5. A kb. 2–3 hetes **kiadási szünet** (hotfix-út nélkül az N4-ig): **elfogadva**.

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

> **SUPERSEDED (#601, 2026-12-10):** ez a tábla (M1–M6) a #601 előtti állapotot írja le (G0-ra mutató, csak-app M4; csak-carbon G1). Az érvényes lépéssor az R.3 (N0–N5), az első v2-deploy és a rollbackje az R.1.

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

> **SUPERSEDED (#601, 2026-12-10):** érvényes lista: R.3 (N0–N5). Az R1 itt a G0-t, az R4 a csak-carbon G1-et telepíti; az új tervben az N1 a G1-et (`3be08966…`) telepíti, a G0-t nem (Owner-döntés, R.5).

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

> **SUPERSEDED (#601, 2026-12-10):** az 1–3. pont érvényes. A 4–6. pontot az R.1 „Rollback, ha az N4 elbukik” váltja ki: az első v2-deploy már az új lockot hordozza, és a carbon-head külön deployja megszűnt.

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

> **SUPERSEDED (#601, 2026-12-10):** a „G1 (friss carbon-build)” helyett a G1 a #601 lockjából épül (`3be08966…`); a próbautak: R.3, B2+B3 (iv). A 6.1-es „csak-carbon lock” teszteset helyett a `0ee4f182` és a `6d915e75` valódi lockja.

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

> **SUPERSEDED (#601, 2026-12-10):** a táblában a **B6** (csak-carbon lock) megszűnt, a **B7** az N4/N5 státusza lett; az alábbi **kritikus sorrendi szabályt** és a **#593 időzítését** az R.3 új sorrendi szabályai és az R.4 váltják ki (a #593 az N4 része). A „2.1.41 alatt kiadható” felsorolásból a #593 kiesik: a 2.1.41-gyel ma semmi nem release-elhető.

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

**Összesen kb. 2–3 hét naptári idő a carbon élesítéséig.** *(#601 után: a B6 nélkül ugyanennyi az N4-ig, R.3.)* A korábbi terv a B-re 3–5 hetet becsült, mert AppArmor- és
confinement-változással számolt; ez itt kiesik.

### 8.2 Döntések (elfogadva 2026-12-10, az ajánlások szerint)

> **SUPERSEDED (#601, 2026-12-10):** a **D5**-öt és a **D6**-ot az Owner #601-es döntése felülírta: az első v2-deploy (N4) a #601 lockjával (5 csomag) és a #593-mal megy, a lock-tartalom a #601-é. A D1–D4 érvényes. Az Owner 2026-12-10-i további döntései: R.5.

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
