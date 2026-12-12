# Nem-additív `composer.lock`-változás kiadása production-ben (#595): terv

Státusz: **döntés megszületett 2026-12-10: a B-opció (release-enkénti vendor-generációk) választva, az A-opció
(helper 2.1.42 rögzített vendor-átmenettel és swap-ablakkal) elvetve. A #601 után felülvizsgálva: lásd az R. fejezetet
közvetlenül alább.** A B részletes terve és az elfogadott D1–D6
döntések: [PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md](PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md). Az alábbi elemzés
(benne a 4. fejezet „A most, B később” javaslata és az 5. fejezet nyitott döntései) a döntés előtti állapotot rögzíti.
Csak terv és elemzés. Nincs implementáció, nem történt szerver-hozzáférés, és nem futott
semmi a hoston. Alap: `origin/claude/ecstatic-wozniak-oemyuf` @ `9503ade6` (#594 merge). A sorszámok a
`scripts/deployment_backend_v2_1_41.py` fájlra vonatkoznak, ha más fájl nincs megnevezve.

Kapcsolódó: [#595](https://github.com/zsoltacsai/wpcaregrid/issues/595), #594 (carbon ignore), #596 (Dependabot carbon),
#593 (remote updates PR-1), [PRODUCTION_VENDOR_REFRESH.md](PRODUCTION_VENDOR_REFRESH.md),
[PRODUCTION_HELPER_INSTALL_2_1_41.md](PRODUCTION_HELPER_INSTALL_2_1_41.md).

## R. Felülvizsgálat a #601 után (2026-12-10): mi érvényes most

> **KÉSZ az N4 forrás-PR-ban (2026-12-12), eredeti TODO (lock-hold release, Owner-döntés 2026-12-11):** az N4 lépés állítsa vissza a #601 lockot (a
> `git show 6d915e75:composer.lock`-kal egyenértékű állapotot), és ugyanebben a változásban távolítsa el a root
> `config.audit.ignore` bejegyzéseit, valamint a `validate_no_audit_relaxation` ideiglenes lock-hold kivételét.
> Ekkor a teszt térjen vissza ahhoz a szabályhoz, hogy bármely `config.audit` vagy `config.policy` tiltott.

> Az alábbi 0–6. fejezet **superseded**: a döntés előtti elemzés, csak a háttér miatt marad meg. Az érvényes
> végrehajtási terv a [B-terv R. fejezete](PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md#r-felülvizsgált-végrehajtási-terv-a-601-után-2026-12-10).

- **Helyzet:** a #601 lockja (5 csomag, ignore nélkül; `cd8bc535…`, generáció-kulcs G1 = `3be08966…`) a 2.1.42 előtt
  került a primaryre (`6d915e75`). A helper 2.1.41-gyel ma **semmi nem release-elhető**. Az élő `0ee4f182` (v1
  bridge, `shared/vendor` `94a04109…`, G0 = `4f8d6970…`) marad, amíg az első v2-deploy (N4) le nem fut.
- **Az első v2-deploy (N4)** a primary headet (#593 + #601) adja ki a G1-en. Előre csak a G1-et kell telepíteni. A G0
  sem az N4-hez, sem a rollbackjéhez nem kell: a hiba-rollback a v1 `0ee4f182`-re a változatlan `shared/vendor`
  ellen ellenőriz. Az egyirányú ajtó az N4 pointer-váltásával nyílik (commit-pont), és a PASS receipttel zárul.
- **Ami megszűnt:** a csak-carbon lock (D6, B6), a „lock nem kerülhet a primaryre a 2.1.42 előtt" szabály, és a csak
  app-os, azonos lockú első v2-deploy (D5).
- **Ami maradt:** az A-opció elvetése; a D1–D4; a B0 formátum
  ([PRODUCTION_VENDOR_GENERATION_FORMAT.md](PRODUCTION_VENDOR_GENERATION_FORMAT.md)); a B1, B4, B2+B3 és B5 PR-ok,
  az R.3 szerinti módosításokkal.
- **Owner-döntések 2026-12-10** (B-terv R.5):
  - a G0-t nem telepítjük, csak a G1-et;
  - a #593 az N4-ben megy ki, a #602 külön N5-ként;
  - a `TRUSTED_PROXIES` a `shared/.env`-ben üres, nincs teendő;
  - merge-freeze a G1-GO-tól az N4 PASS-ig;
  - a kb. 2–3 hetes kiadási szünet elfogadva.

## 0. Röviden

- **A probléma:** a helper 2.1.41 két dolgot követel meg. A telepítendő release lockja **pontosan** egyezzen a shared
  vendorral. A már kiadott (élő, előző, rollback-cél) release minden lockolt csomagja **ugyanazzal a verzióval és
  referenciával** legyen meg a vendorban. Egy csomag verzióváltása így mindkét sorrendben elakad (2. fejezet).
- **Javasolt út (legkisebb kockázat most):** **A-opció, helper 2.1.42 „rögzített átmenettel”**. Egy root tulajdonú
  átmenet-fájl pontosan két vendor-csomagtérképet (régi és új) és a köztük változó csomagokat nevezi meg. A „released”
  szabály csak ezen belül enged eltérést, szimmetrikusan, és csak durable PASS receipttel rendelkező release-nél. A
  telepítendő release-re továbbra is a pontos szabály vonatkozik. A változás csak a backendet érinti, a 2.1.41 mintájára
  telepíthető, a swap-ablak pedig már bevált (2026-12-09: FPM 0,162 s állt).
- **Hosszabb távon:** a **B-opció (release-enkénti vendor-generációk)** külön mérföldkő, mielőtt a heti függőség-kiadás
  ([WEEKLY_DEPENDENCY_RELEASE.md](WEEKLY_DEPENDENCY_RELEASE.md)) élesbe megy. Az A minden nem-additív változáshoz külön
  swap-ablakot és Owner GO-t kér.
- **Új tény a #596-ról:** a Dependabot-lock **három** csomagot változtat, nem csak a carbont (1. fejezet). Javaslat: a
  #596-ot nem mergeljük; helyette saját PR jön csak-carbon lockkal és az ignore törlésével.

## 1. Kiinduló tények (repóból mérve)

> **ELAVULT / FRISSÍTVE a #601 által (Owner-döntés 2026-12-10).** Az alábbi kiinduló tények és a „csak-carbon lock"
> feltevés (a `validate_audit_ignores` / ideiglenes ignore, a #596 helyett saját csak-carbon PR) a döntés előtti
> állapotot rögzítik. A [#601](https://github.com/zsoltacsai/wpcaregrid/pull/601) egyetlen, 5 csomagos lock-bumpot
> (laravel/framework, nesbot/carbon, guzzlehttp/guzzle, guzzlehttp/psr7, phpseclib/phpseclib) tesz a primaryre ignore
> nélkül, **a 2.1.42 élesítése előtt**; a 2.1.41-gyel ez a head nem release-elhető. A B-terv sorrendi szabálya, D5, D6 és
> B6 felülírva: lásd a [B-terv](PRODUCTION_VENDOR_GENERATIONS_B_DESIGN.md) elejét. A tartalmat nem írtuk át.

| | Érték |
|---|---|
| Élő release | `0ee4f182` (#591), helper 2.1.41 építette és aktiválta (memória/PROJECT_STATUS) |
| Élő lock = primary head lock (`9503ade6`) | sha256 `15095251f8e6…`, 97 runtime csomag, `nesbot/carbon` 3.15.1, content-hash `f4d32edd…` |
| Élő shared vendor | tree `94a04109…` (2026-12-09-i swap), a régi `a06437fb…` a `vendor-archive/` alatt |
| #596 lock (`3d2a095e`, a `9503ade6`-ra épül) | sha256 `44d005fc…`, 97 csomag, content-hash **változatlan** (`f4d32edd…`) |

`production_vendor_refresh_check.py lock-diff live.lock pr596.lock` eredménye: `removed=[]`, `added=[]`,
`changed=[nesbot/carbon, symfony/clock, symfony/polyfill-mbstring]`, `result=FAIL`.

| Csomag | Régi | Új |
|---|---|---|
| `nesbot/carbon` | 3.15.1 (`ce0e5636…`) | 3.15.2 (`43b16076…`) |
| `symfony/clock` | v8.1.9 (`945ea3b6…`) | **v8.2.0** (`7e6b3456…`, minor) |
| `symfony/polyfill-mbstring` | v1.43.3 (`122889ed…`) | v1.44.1 (`405fab32…`) |

A carbon 3.15.2 a `symfony/clock: ^6.3.12 || ^7.0 || ^8.0` és a `symfony/polyfill-mbstring: ^1.0` feltételt kéri.
A régi verziók ezeket teljesítik, ezért egy `composer update nesbot/carbon` (`--with-dependencies` nélkül) várhatóan
csak a carbont változtatja. Ezt a lock-diffnek kell igazolnia, ahogy a #595 is írja.

A #596 a mostani formájában a CI-n is bukik. A `scripts/tests/ci-supply-chain-policy-test.py` (`TEMPORARY_AUDIT_IGNORES`,
174. sor; `validate_audit_ignores`, 190. sor) hibát jelez, ha a lockban már nincs `nesbot/carbon <= 3.15.1`, de az
ignore még megvan. Az ignore törlése és a lock-bump ezért **egy PR-ben** mehet.

## 2. Hol utasítja el a kód a lock-változást (1. kérdés)

### 2.1 A szabály

`_verify_shared_vendor_for_lock(profile, release_dir, *, require_bridge=True, released=False)` (1358):

| Sor | Ellenőrzés | Hatás a carbon-esetre |
|---|---|---|
| 1373–1375 | `released` csak `_release_has_durable_pass` (1347) mellett érvényes, különben pontos szabály | — |
| 1396–1410 | csomagtérkép `{name: (version, dist-ref vagy source-ref)}` a lockból és az `installed.json`-ból | a carbonnál a verzió **és** a referencia is eltér |
| 1413 | méretkorlát (≤ 512) | — |
| **1416** | **pontos ág:** `observed == locked`, különben `composer_vendor_lock_mismatch` | új head a régi vendoron → FAIL |
| **1418–1419** | **released ág:** minden lockolt csomag `observed.get(name) == identity`, különben `composer_vendor_lock_mismatch` | élő release az új vendoron → FAIL |
| 1420–1428 | extra csomag csak non-dev lehet; az opcionális bridge-nevek számítása | — (a carbon-bump nem ad hozzá és nem vesz el) |
| 1429 / 1431 | classmap-shadow (`_verify_shared_root_classmap_absent`, 1100), bridge (`_verify_vendor_bridge`, 1024) | csomag-**eltávolításnál** a bridge-leltár is bukna (1045–1046) |

### 2.2 Hívási helyek, amelyek a változást elutasítják

| Hívás (sor) | Mit ellenőriz | Szabály |
|---|---|---|
| `_current_release(…, released=…)` → 1197 | aktív release | a hívó dönti el |
| `preflight` (5835): 5861 `_current_release(released=True)`; 5869 receipt nélkül pontos | élő release | released / pontos |
| `deploy_release` (5969): 6032 previous `released=True`; 6035 same-SHA esetén pontos | előző élő release | released / pontos |
| 1450 `_attach_candidate_shared_links`, 1465 `_verify_candidate_shared_links` | jelölt (folytatott jelölt is) | **pontos** |
| **6333**, közvetlenül a `_atomic_symlink(final, …)` előtt | minden jelölt (Phase A is) | **pontos** |
| 6430, 6479 (hiba-rollbackek) → `_current_release(released=True)` | visszaállított előző release | released |
| 2252 `_reconcile_database_success_receipt`; 2347 `_verify_release_directory`; 2411 (megszakított aktiválás helyreállítása) | receipt-es aktív release / rollback-cél | released |
| 6837 `_bootstrap_verify_inventory` | bootstrap | pontos |

### 2.3 A két sorrend, lépésről lépésre

- **Régi vendor (carbon 3.15.1) + új head (3.15.2):** a `stage`/`deploy` jelöltje az 1450/1465/6333-as soron
  `composer_vendor_lock_mismatch`-csel áll meg (1416). A pointer nem vált.
- **Előbb vendor-swap (3.15.2), utána deploy:**
  - a swap utáni `preflight` az élő `0ee4f182`-n 5861 → 1197 → 1418–1419 hibával bukik;
  - ugyanez történne a `deploy` elején (6032) és minden hiba-rollbacknél (6430/6479).
  - A futbook 6.2/5. lépése ezért a fence-et zárva hagyná, és vissza kellene swapolni (6.3).

Rollback-művelet **nincs**: az `OPERATIONS` listában
(`scripts/wpcaregrid-deploy-production-priv-2_1_41.py:51`) csak `bootstrap-deploy`, `bootstrap-plan`, `authorize`,
`deploy`, `preflight`, `stage` és `verify-install` szerepel, és a helper csak az aktuális primary headet adja ki
(`primary_sha_is_not_latest`). A „rollback” így a `deploy` automatikus hiba-rollbackjét és a megszakított aktiválás
helyreállítását jelenti, mindkettő az **előző** release-re. Régebbi release-hez nincs útvonal.

A checker (`scripts/production_vendor_refresh_check.py`) ugyanezt tükrözi: `cmd_lock_diff` (176) minden `changed`
csomagra `FAIL`; `cmd_provenance` (193) a `--released` kapcsolóval is `different` ⇒ `FAIL` (211).

## 3. Lehetőségek (2. kérdés)

### A. Helper 2.1.42: rögzített, szimmetrikus vendor-átmenet a „released” szabályban

**Szabály** (a `_verify_shared_vendor_for_lock` released ágában, 1418 helyett):

- Átmenet-fájl nélkül minden ugyanúgy működik, mint a 2.1.41-ben.
- Ha a fájl **létezik**, szigorúan érvényesnek kell lennie, különben `vendor_transition_invalid` (fail-closed).
- A fájl csak akkor számít, ha a release `released=True` **és** durable PASS receipttel rendelkezik, vagyis ugyanott,
  ahol most a superset-szabály.
- Feltételek:
  1. `digest(locked)` és `digest(observed)` a fájl `{from_packages_sha256, to_packages_sha256}` párjából való.
     A digest a kanonikus JSON-ban kiírt, rendezett `{name: [version, reference]}` térkép SHA-256-ja.
  2. A két térkép névkészlete azonos: nincs eltávolítás és nincs hozzáadás. A v1 csak verzióváltást enged; a hozzáadást
     a meglévő superset-szabály kezeli, a kettő keverése nem cél.
  3. Az eltérő nevek halmaza **pontosan** a fájl `changed` listája, és minden tételnél a `{locked, observed}` azonosító
     pontosan a listás `{from, to}` pár. Ez szimmetrikus.
- A jelöltre (1450, 1465, 6333, 6035, 5869, 6837) a fájlt **soha** nem olvassuk: a pontos szabály marad.
- A bridge-formátum, a `dev=false`, a classmap-tiltás, a tulajdonos és a módok nem változnak. Mivel a névkészlet
  azonos, a top-level vendornevek is azonosak, a bridge-leltár tehát nem érintett.

**Átmenet-fájl:** például `/etc/wpcaregrid-deploy/profiles/production-vendor-transition.json`, root:root `0644`,
root tulajdonú, nem írható szülőlánc, nofollow olvasás, legfeljebb 64 KiB, duplikált vagy ismeretlen kulcs nélkül.

```json
{"schema": 1, "profile": "production",
 "from_packages_sha256": "<régi vendor csomagtérkép-digest>",
 "to_packages_sha256": "<új vendor csomagtérkép-digest>",
 "changed": [{"name": "nesbot/carbon",
              "from": {"version": "3.15.1", "reference": "ce0e5636…"},
              "to":   {"version": "3.15.2", "reference": "43b16076…"}}]}
```

A fájlt az Owner helyezi el a swap-ablakban, a digestjét pedig a GO rögzíti. A fájl a következő átmenetig maradhat,
mert két pontos térképhez van kötve. Dönthetünk úgy is, hogy a hash-e a fő policyba kerül
(`vendor_transition_sha256`). Ehhez az entrypoint `policy_keys` (273–279) és a policy-séma is változna, és minden
átmenet policy-szerkesztést kívánna. Ezt nem javaslom, mert a fájl ugyanabban a root-only könyvtárban van, mint a policy.

**Érintett fájlok:**

- `scripts/deployment_backend_v2_1_42.py`: az átmenet-olvasó, a szabály és a `_PRED_2141_*` pin.
- A 2.1.41 mintájára, csak verziókkal másolva: `scripts/deployment_transaction_v2_1_42.py`,
  `deployment_environment_contract_2_1_42.py`, `wpcaregrid-deploy-production-priv-2_1_42.py`,
  `production_deploy_controller_2_1_42.py` és `install_production_helper_2_1_42.py`.
- `deploy/release-manifests/production-deployment-helper-2.1.42.json`.
- Új `docs/PRODUCTION_HELPER_INSTALL_2_1_42.md`.
- `scripts/production_vendor_refresh_check.py`: új `transition OLD_LOCK NEW_LOCK` alparancs, amely előállítja és
  ellenőrzi a fájlt, plusz `provenance --released --transition FILE`.
- A [PRODUCTION_VENDOR_REFRESH.md](PRODUCTION_VENDOR_REFRESH.md) új „nem-additív átmenet” szakasza.

**Predecessor-pin (kötelező):** a 2.1.42 csak pontos pinnel fogadja el a 2.1.41 által épített élő release-t.

- Kell az application SHA, az artifact, a helper digest és a receipt nyers SHA-256-ja.
- A mérés ugyanaz a csak-olvasó root eljárás, mint a 2.1.41 dokumentációjában (`readlink current`, a manifest mezői,
  a `receipts/deploy-*` sha256-ja).
- A mérés és a telepítés között **nem lehet** 2.1.41-es release, különben újra kell mérni.

**Rollback-biztonság:**

| Helyzet | Mi történik |
|---|---|
| Swap után a `preflight` bukik | 6.3 fordított `exch`: az élő release pontosan egyezik a régi vendorral, és a 2.1.41 is újra PASS |
| Az új head deployja bukik | az automatikus rollback az előző release-re az új vendoron az átmeneti szabállyal PASS (released + PASS receipt) |
| Az új head él, és vissza kell állni a régi carbonra | a fordított `exch` megengedett (a szabály szimmetrikus, az új head kiadott release). Csak vészhelyzetre: így a sérülékeny 3.15.1 futna |
| Helper-visszaállás 2.1.42 → 2.1.41 | csak amikor a vendor pontosan az élő lock (swap előtt vagy az új head élesítése után), a kettő között nem |

**Leállás:** ugyanaz a swap-ablak, mint a 6.2-ben. A jobs fence zárva van, a PHP-FPM a `exch` körül áll (mért:
0,162 s, 502), utána friss OPcache. Kis forgalmú időpontot kell választani; backup ne fusson közben.

**Owner GO pontok:**

1. Az opció kiválasztása.
2. A 2.1.42 forrás-review (V3 AppSec + QA), a mért `_PRED_2141_*` pin review-ja.
3. Telepítés disabled-first.
4. Engedélyezés (`production-v2.1.42.json`) és `preflight` PASS.
5. **Új ARCHIVE2/NEWTREE2** (friss build a csak-carbon lockból) **és az átmenet-fájl SHA-256-ja**.
6. Swap-ablak.
7. A carbon-PR merge-headjének deployja (V3 rekordokkal).

**Telepítés (a 2.1.41 mintája):**

1. Előfeltételek: a PR mergelve és review-zva, a pin az éppen élő release-re mérve, a CI zöld a pontos headen, és van
   aláírt offline evidence.
2. A kilencfájlos transfer-lánc a `/home/deploy/.private/wpcg-production-helper-2.1.42` alá kerül (`0600`).
3. A root installer másolatát a manifest `root_installer_sha256` értékéhez ellenőrizzük.
4. A 2.1.41 Phase B policyt ideiglenesen tiltjuk, futtatjuk az `install_production_helper_2_1_42.py`-t, majd a policyt
   bájtra pontosan visszaállítjuk. Ismert eset: az `--verify` engedélyezett Phase B mellett
   `phase_b_policy_enabled_refused`-ot ad; ez normális.
5. Eredmény: `/usr/local/libexec/wpcaregrid-deploy/production/2.1.42/` és `production-v2.1.42.json`
   `enabled=false` állapotban; a 2.1.41 marad.
6. Engedélyezés: a mért 2.1.41 policyból csak a forrás-pinek változnak. A disabled másolat megmarad; zárt fence mellett
   `production_deploy_controller_2_1_42.py preflight` PASS, utána a fence nyílik.

Az owner provisioning 1.0.7 továbbra is a 2.1.40-hez kötött; nem változik.

**Átmenet-futbook (carbon):**

1. Off-host build a csak-carbon lockból, a §4 szerint, `--repeat`-tel.
2. A `compare` alapján csak a `nesbot/carbon` és a generált Composer-fájlok változhatnak.
3. A §5 ellenőrzések: `lock-diff`, ahol `changed=[nesbot/carbon]`, és az új `transition` PASS; `provenance new.lock`
   pontos; `provenance live.lock --released --transition` PASS; `tree` = NEWTREE2; `dist-vs-source` a carbonra
   (`git archive 43b16076…`); `composer audit --locked --no-dev`, ignore nélkül, tiszta.
4. Runtime smoke off-host:
   - `0ee4f182` és az új head is az új vendoron fusson;
   - `class_exists` és `artisan list`;
   - `Carbon::now()->translatedFormat('j M Y')`, mert ez a valós hívási minta.
5. Owner GO, majd az ablak: átmenet-fájl elhelyezése, vendor staging, `exch`, `preflight` 2.1.42 PASS (az élő release az
   átmeneti szabállyal), a fence nyitása.
6. A carbon-PR merge, a V3 rekordok, `collect`, majd a head deployja (pontos szabály).
7. Utána `preflight` PASS, és a PROJECT_STATUS rögzíti a NEWTREE2/ARCHIVE2 értékeket és az átmenet-digestet.

**Tesztek:**

- Új `scripts/tests/production-helper-2-1-42-vendor-transition-test.py`, szintetikus, valódi bridge-dzsel és valódi
  PASS receiptekkel:
  - az élő 3.15.1-es lock az új vendoron fájl nélkül FAIL, érvényes fájllal PASS;
  - fordított irányban (új release a régi vendoron) PASS;
  - jelölt a régi lockkal az új vendoron fájllal is FAIL;
  - rossz `from`/`to` digest, a listán kívüli eltérés, eltérő referencia, eltávolítás, hozzáadás+változás együtt:
    mind FAIL;
  - a fájl nem root tulajdonú, rossz a módja, symlink, írható a szülője, duplikált vagy ismeretlen kulcsot tartalmaz,
    túl nagy: refuse;
  - receipt nélküli aktív release, idegen receipt: a fájlt figyelmen kívül hagyja, pontos szabály;
  - visszajátszás a repó valódi lockjaival (`0ee4f182` → csak-carbon lock);
  - AST-cenzus: a fájlt csak a released ág olvassa, és a 6333-as pontos ellenőrzés a switch előtt marad.
- A 2.1.41 csomagjai 2.1.42-re rebase-elve: installer, cleanup, CI evidence, DBA handoff, no-DDL, owner/operator
  acceptance, owner runtime, deploy-release és predecessor (plusz a 2141-es pin).
- `production-vendor-refresh-test.py`: a `transition` alparancs.
- **Mutációk** (kézzel, commit előtt; mindegyiknek viselkedés alapján kell bukatnia a csomagot):
  - a fájl olvasása a pontos ágban;
  - a vendor- vagy a lock-digest kötés elhagyása;
  - a `changed` egyezés elhagyása;
  - eltávolítás engedése;
  - a metadata-ellenőrzés elhagyása;
  - a PASS-receipt feltétel elhagyása;
  - a 6333-as pontos ellenőrzés elhagyása.
- Valódi fákon, lokálisan (mint a 2.1.41-nél): a valódi 2.1.42-kód a `94a04109…` és a NEWTREE2 fán.

**PR-felosztás:**

1. `claude/helper-2-1-42`: a commitok sorban:
   - (a) mechanikus másolás a 2.1.41-ről (csak verziók);
   - (b) a szabály, a checker és a tesztek;
   - (c) a dokumentáció és a pinek;
   - (d) a `_PRED_2141_*`, a hoston mérve, a telepítési GO előtt.

   A review a 2.1.41 → 2.1.42 diffen fut. A logika becslés szerint ~150 sor, a tesztek ~500 sor.
2. A carbon-PR: csak-carbon lock, az ignore törlése a `composer.json`-ból és a `TEMPORARY_AUDIT_IGNORES`-ból, a
   PROJECT_STATUS frissítése. Ez kiváltja a #596-ot.
3. Státusz-PR a műveletek után.

### B. Release-enkénti vendor-generációk

**Terv:**

- Elrendezés: `/var/lib/wpcaregrid-deploy/production/shared/vendor-generations/<packages_sha256>/{generation.json,vendor/}`,
  root `0755/0644`, a telepítés után nem módosul. A `generation.json` tartalma: `schema`, `packages_sha256`,
  `tree_sha256`, `archive_sha256`.
- Kulcs: a csomagtérkép-digest, nem a lock bájtjai. Egy csak content-hash változás (`ed4159dd` → `4b4e9ba8` típus) így
  nem kér új generációt.
- `_create_vendor_bridge` (990): ha van generáció a jelölt kulcsára, **v2 bridge** készül, amelynek `require` és
  symlinkjei a generációra mutatnak; ha nincs, marad a mostani bridge a `shared/vendor`-ra, pontos szabállyal.
- Ellenőrzés: a bridge bájtjai mutatják a fajtát.
  - v2: pontos lock-egyezés a saját generációval; a dir-név egyezik az `installed.json` digestjével; a `tree_sha256`
    újraszámolva egyezik.
  - legacy: a 2.1.41 szabályai.
- Mivel minden release a saját generációját kapja, **nem kell „released” lazítás**.

**Érintett fájlok:**

- A backend (bridge v2 formátum: a 2.1.33 óta fagyasztott `_vendor_bridge_bytes`, 975; a 990–1081-es rész).
- **Környezeti szerződés:** új `shared_vendor_generations_root` mező. Az entrypoint policy-kulcsai a szerződésből jönnek
  (273), ezért ez a policy-sémát is érinti.
- **AppArmor:** a production profilok csak `…/shared/vendor/{,**} r`-t engednek
  (`deploy/php-fpm-confinement/*/apparmor/wpcaregrid-php-fpm-production`, `-php-cli-production-deploy`, `-build`,
  `-phase2b`, valamint `deploy/production-runtime/apparmor/wpcaregrid-php-cli-production-runtime:51/88`). Az új út
  külön confinement-csomag verziót és root AppArmor-reloadot igényel. Hibás profil esetén az FPM nem tud olvasni.
- Az `open_basedir` a `shared/` alatt már lefedi.
- A checker új `generation` alparancsa; új futbook.

**Rollback-biztonság:** a legjobb. Az élő release vendor-bájtjai sosem változnak, ezért egy hiba-rollback csak
pointer-váltás. Függőség visszaállításához új head kell, amely a régi lockra mutat; annak generációja vagy a legacy
vendor már ott van.

**Leállás:** a vendorváltáshoz **nincs**. A generáció telepítése (root kicsomagolás `.incoming-*` alá, ellenőrzés,
`rename`) nem érint futó kódot. A váltás a normál deploy `current`-váltása és `systemctl reload`-ja; a külön realpath
miatt nincs OPcache-ütközés.

**Owner GO pontok:**

1. Confinement-csomag telepítése (AppArmor).
2. A helper 2.1.42 telepítése és engedélyezése (környezeti szerződés, policy).
3. Generációnként az ARCHIVE/NEWTREE, majd a telepítés.
4. Deploy.

Nincs swap-ablak.

**Kockázat:** közepes–magas egyszeri változás.

- Bridge-formátum, szerződés és AppArmor egyszerre.
- Legacy-kompatibilitás kell az élő `0ee4f182`-re.
- Generáció-GC kézzel (a helper ma sem töröl régi release-t).
- ~120 MiB lemez generációnként.

**Tesztek:** a v2 bridge bájtjai; a legacy élő release; két release két generáción; generációs symlink- vagy
tulajdonos-támadás; tree-tamper; a figyelmen kívül hagyott `.incoming`; AST-cenzus; mutációk; valós fás lokális próba.

**PR-felosztás:**

- B1 confinement (AppArmor) plusz runtime profil;
- B2 környezeti szerződés és a 2.1.42 másolása;
- B3 generációs szabály, bridge v2, checker, tesztek;
- B4 futbook;
- utána a carbon-PR.

Becslés: 4–5 PR, legalább három külön root-telepítéssel.

### C. Egyéb

- **C1. Helper-saját „vendor + release” tranzakció** (a 2.1.41 dokumentációjában már felmerült): a helper egy
  műveletben cserélné a vendort és a pointert, és együtt görgetné vissza őket.
  - A helper új jogot kapna a shared vendor írására.
  - A két `rename` nem atomikus együtt, és az FPM-leállítás a helperbe kerülne.
  - **Legnagyobb kockázat; nem javaslom.**
- **C2. Marad a mostani tartás** (#594 ignore, 2027-01-31-ig).
  - Ma nulla kockázat, ismert kitettség nincs.
  - A határidő viszont fix, és minden további nem-additív bump ugyanígy elakad.
- **C3. „Beágyazott” generációk a `shared/vendor/.gen/` alatt**, AppArmor-változás nélkül.
  - Beszennyezi a legacy fát (a bridge-leltár és a tree-digest bukik).
  - Egyirányúvá teszi a 2.1.41-re való visszaállást.
  - Nem javaslom.

### Összehasonlítás

| | A (2.1.42 átmenet) | B (generációk) | C1 | C2 |
|---|---|---|---|---|
| Érintett komponens | backend + checker | backend, környezeti szerződés, AppArmor, checker | backend + jogosultság | — |
| Root-telepítés | 1 (helper) | ≥ 3 | 1 | 0 |
| Leállás vendorváltásonként | ~0,2 s 502 + zárt fence | nincs | ~0,2 s | — |
| Rollback | szimmetrikus, de az élő release egy ideig nem a saját lockján fut | a legtisztább | összetett | — |
| Ismételhetőség (heti Dependabot) | minden bumphoz ablak + GO + átmenet-fájl | csak generáció + deploy | ablak | nem |
| Kb. idő a carbon élesítéséig | 1–2 hét | 3–5 hét | ? | — |

## 4. Javaslat (3. kérdés)

**A most, B később.** A 2.1.42 szűk, rögzített átmenettel a legkisebb, legjobban review-zható változás, és ugyanazt a
telepítési és swap-mintát követi, amely 2026-12-09-én már kétszer bevált (2.1.41 engedélyezés, vendor-swap).

A B-t külön mérföldkőként a heti függőség-kiadás (recurring production) bekapcsolása előtt érdemes megcsinálni.

**Sorrend:**

1. **#593** (remote updates PR-1, csak app, nem változtat a lockon): a 2.1.41-gyel bármikor kiadható, amíg a
   carbon-PR nincs mergelve. Ha kész, **a 2.1.42 pin mérése előtt** adjuk ki, mert a pin az akkor élő release-re
   vonatkozik. Ha a 2.1.42 engedélyezése után adjuk ki, azt már a 2.1.42 építi, és nincs pin-gond.
2. A 2.1.42 PR (A), review, majd a pin mérése a hoston (csak olvasás). A kettő között nincs release.
3. Telepítés disabled-first, utána engedélyezés és `preflight` PASS.
4. A carbon-PR **ágon** elkészül:
   - csak-carbon lock, `lock-diff changed=[nesbot/carbon]`;
   - ignore törlése és `TEMPORARY_AUDIT_IGNORES` törlése;
   - a CI zöld; build, §5, átmenet-fájl.

   A lock bájtjai a merge után sem változnak, mert a `config.audit` nincs a content-hashben. A build ezért a
   PR-headről is érvényes.
5. Owner GO, swap-ablak, `preflight` PASS.
6. **Csak ezután** jön a carbon-PR merge, a V3 rekordok, majd a head deployja. A merge és a deploy között ne kerüljön
   más merge a primaryre, mert akkor a head elmozdul.
7. A **#596**-ot nem mergeljük: zárjuk, vagy a carbon-PR váltja ki. Ha mégis maradna a három csomag, az átmenet-fájl
   három tételt sorol fel, a `symfony/clock` minor bumpja pedig külön review-t kíván.

**Kritikus szabály:** amíg a swap nincs kész, a carbon-lockot tartalmazó commit nem kerülhet a primaryre. Ha odakerül,
a head kiadhatatlan, és minden más release (például a #593 is) blokkolódik.

## 5. Nyitott döntések a usernek

1. **Út:** A most és B később (javasolt), vagy rögtön B (lassabb, nincs swap-ablak), vagy C2 tartás 2027-01-31-ig.
2. **Lock-tartalom:** csak carbon (javasolt; a #596 bezárva), vagy a Dependabot három csomagja (`symfony/clock` minor
   is).
3. **#593 időzítése:** a 2.1.42 pin mérése előtt adjuk ki a 2.1.41-gyel (javasolt, ha a review kész), vagy a 2.1.42
   engedélyezése után.
4. **Az átmenet-fájl kötése:** root-only fájl fix úton, digest a GO-ban és a PROJECT_STATUS-ban (javasolt), vagy SHA-256
   a fő policyban (entrypoint- és sémaváltozás, minden átmenet policy-szerkesztés).
5. **A swap-ablak időpontja:** kis forgalmú sáv, backup nélkül; a ~0,2 s-os 502-t előre jelezni kell.

## 6. Kockázatok

- **Az élő release idegen bájtokon fut (A):** a swap és az új head élesítése között az élő release a carbon 3.15.2-n
  fut, amire nem futott CI.
  - Csökkentés: a carbon-PR csak lockot és CI-guardot változtasson. Így a runtime az élő kód plusz az új vendor, ami
    azonos lesz az új head runtime-jával, és a §5-ös runtime smoke mindkét kódot lefuttatja.
- **A pin elcsúszása:** ha a mérés és a telepítés között release történik, a 2.1.42 `preflight`
  `release_manifest_identity_invalid`/`release_receipt_identity_invalid` hibát ad. Fail-closed, de újramérés kell.
- **A head elmozdulása:** a carbon-merge és a deploy közötti bármilyen merge (státusz-PR is) `primary_sha_is_not_latest`
  hibát okoz. Új V3 rekordok kellenek, de a vendor kompatibilis marad.
- **Ismert ablak-hibák (memória):**
  - a `jobs close` futó scheduler-oneshot mellett bukik (`reset-failed`, majd újra);
  - az első deploy `file_mode_invalid` HOLD-ot ad, az azonos ismétlés PASS;
  - a `wpcg_prod_trigger` definert release előtt el kell dobni.
- **A szimmetrikus visszaállás (A):** vészhelyzetben visszaengedi a sérülékeny carbont. Csak Owner döntéssel.
- **Helper-visszaállás (A):** a swap és az új head élesítése között a 2.1.41 nem ad PASS-t az élő release-re. Ebben az
  időszakban csak a 2.1.42 használható; az ablakot ezért rövidre kell tervezni (swap után közvetlenül a deploy).
- **B-specifikus:** egy hibás AppArmor-profil leállíthatja az FPM-et; ehhez staging-próba és külön GO kell.
- **Határidő:** a CI-guard 2027-01-31 után bukik. Ha addig nincs kész, review-zott PR-rel kell hosszabbítani; a guardot
  nem töröljük.

## 7. Mit nem tartalmaz ez a terv

Nincs kód, és nincs helper-, policy- vagy vendor-változás. Nem történt host-mérés: a `_PRED_2141_*` értékei, a
NEWTREE2/ARCHIVE2 és az átmenet-digest még ismeretlen. Nincs PR. A staging-next külön helper-vonal; ott is ugyanazt a
megoldást kell követni, de ez nem része a tervnek.
