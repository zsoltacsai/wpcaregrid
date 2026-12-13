# Távoli frissítések éles bekapcsolása: terv (#592)

**Állapot: terv; a D1–D8 döntéseket a user 2026-12-10-én az ajánlások szerint elfogadta (§5.2).** Ez a dokumentum semmit nem kapcsol be, nem nyit meg
production surface-t, és nem engedélyez frissítést, backupot, restore-t vagy Connector-kiadást. Minden lépéshez
külön PR, két független review, zöld CI és (ahol élesbe megy) külön Owner GO kell.

- Milestone: [#592 — Remote update enablement for production](https://github.com/zsoltacsai/wpcaregrid/issues/592)
- Alap: `claude/ecstatic-wozniak-oemyuf` @ `0ee4f182` (éles primary)
- Kapcsolódó: CLAUDE.md §6, §8, §14–§19, §26, §28, §30; [CONNECTOR_UPDATES.md](CONNECTOR_UPDATES.md) (a Connector
  saját önfrissítése, **nem** ez a téma), [PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md),
  [OPERATOR_ASSISTED_RESTORE.md](OPERATOR_ASSISTED_RESTORE.md), [BACKUP_ENGINE.md](BACKUP_ENGINE.md),
  [PILOT.md](PILOT.md), [PROBONO.md](PROBONO.md)

---

## 0. Mi van ma a kódban (kiindulási tények)

A terv ezekre épít; mindegyik a jelenlegi forrásból olvasható ki.

| Terület | Mai viselkedés | Hol |
|---|---|---|
| Indítás | Csak operátor (`POST /operator/websites/{website}/updates`, `can:operator.updates.run`, `throttle:operator-update` 10/perc, 30/óra/website) vagy CLI `connector:queue-job`. Nincs ügyfél-út, ütemezett vagy tömeges frissítés. | `routes/operator.php:47`, `Operator/UpdateController` |
| Production surface | Nincs: a `ProductionOperatorConsole::SURFACES` nem tartalmazza az updates útvonalat → 404. | `app/Release/ProductionOperatorConsole.php` |
| Kérés ellenőrzése | `RequestUpdate`: csak az inventory szerint elérhető frissítés; refusal: `NOT_CONNECTED`, `SUBSCRIPTION_INACTIVE`, `CONNECTOR_OUTDATED`, `UPDATE_IN_PROGRESS`, kompatibilitás (`COMPATIBILITY_*`), `NO_UPDATE_AVAILABLE`, `MAJOR_CORE_UPDATE_NOT_ALLOWED`. | `app/Connector/RequestUpdate.php` |
| `target_version` | A payload validálja (`JobType::validatePayload`), a Connector betartja (`TARGET_VERSION_UNAVAILABLE` → skipped), **de a szerver soha nem küldi**: a Connector azt telepíti, amit a WordPress épp felajánl. | `JobType.php`, `Update*Handler.php` |
| Pre-update backup | `BACKUP_PRE_UPDATE_REQUIRED=true` (alapértelmezés, minden fizetős csomagra): FULL `pre_update` backup → update `waiting` → `verified` esetén `queued` + `backup_uuid`, különben `failed` / `BACKUP_REQUIRED_FAILED` + `update.blocked`. | `app/Backups/PreUpdateBackups.php`, `config/backup.php` |
| PROBONO | `preUpdateRequired=false`: a frissítés **backup nélkül** megy ki (dokumentált, PROBONO.md). | `BackupPolicy::for()` |
| Connector végrehajtás | `Plugin_Upgrader` / `Theme_Upgrader` / `Core_Upgrader`; újravalidál; siker csak ha a lemezen nagyobb verzió van (plugin: és újra aktív); utána `UpdateGuard::after()` = health + friss inventory; `critical` health → `partial` / `UPDATED_HEALTH_CRITICAL`. | `wordpress/.../Jobs/Handlers/Update*Handler.php`, `Updates/UpdateGuard.php` |
| Időkorlát | A Backup/Restore handler hívja a `set_time_limit(0)` + `ignore_user_abort(true)`-t, az Update handlerek **nem**. A poll lease TTL 900 s; a handler utáni `Lock::refreshOrFail()` `LeaseLost`-ot dobhat → az eredmény nem kerül az outboxba → a következő pollon `JOB_INTERRUPTED` (akkor is, ha a frissítés valójában lefutott). | `JobRunner.php`, `Core/Lock.php` |
| Health check | Kezdőoldal loopback (≥500 = critical fail, hálózati hiba = unknown), REST API, aktív téma, plugin-betöltés (paused), WP Site Health, PHP verzió, debug display. **Ez nem funkcionális ellenőrzés.** | `Health/HealthChecker.php`, `Health/Checks/*` |
| Major core | Tiltva (`CONNECTOR_ALLOW_MAJOR_CORE_UPDATES=false`), a Connector `minor` policyval is kiszűri. | `config/connector.php` |
| Audit | `update.requested/started/completed/failed/blocked`. **Hiba:** `Skipped` (pl. `NO_UPDATE_AVAILABLE`) → `update.completed` → az ügyfél „Update completed”-et lát, pedig semmi nem települt. `Partial` (`UPDATED_HEALTH_CRITICAL`) → `update.failed`, pedig a frissítés települt. | `JobLifecycle::finished()`, `lang/*/backups.php` |
| Licenc | `LicenseStatus` (valid/expired/unknown/not_available), új `expired` → `license.expired` audit. **Nincs** ügyfél-értesítés, és a `NO_UPDATE_AVAILABLE` nincs összekötve a lejárt licenccel. | `InventoryIngest::recordNewlyExpired()` |
| Restore | `BACKUP_RESTORE_ENABLED=false`, RestoreIsolationGate fail-closed; Owner-döntés 2026-12-08: **nincs ügyfél felé restore-ígéret**, helyette operátor-asszisztált kézi restore a verified backupból. | `OPERATOR_ASSISTED_RESTORE.md` |
| CI | Szerver tesztek MySQL 8.4 + SQLite, moto S3 + SFTP. A Connector WordPress integrációs tesztjei **minden PR-on futnak**: a `wordpress` job a teljes `wordpress/tests/Integration` csomagot futtatja (köztük `UpdatesTest.php`, `JobsTest.php`) valódi WordPress-szel, PHP 8.2–8.5 × WP 6.8/7.1 × MySQL 5.7/8.0/8.4 és MariaDB 10.11/11.4 mátrixban (plusz SQLite lane). (Javítva 2026-12-10: a korábbi „nem futnak CI-ben” állítás téves volt.) | `.github/workflows/ci.yml` (`wordpress` job) |

**Nyilvános ígéretek, amelyek ma nincsenek implementálva** (fontos a §2 és §5 miatt):

- `config/pricing.php`: WordPress Business/Secure → `functional_checks` („Functional checks after important updates”);
  WooCommerce Business/Secure → `checkout_flow_check` („Checkout flow check after updates”) és
  `payment_email_checks` („Payment and order email checks”).
- `lang/en/home.php` FAQ: „Business and Secure also include functional checks after important updates”.

A pilot (WordPress **Basic**) egyiket sem ígéri, de mielőtt Business/Secure vagy bármely WooCommerce csomag
valódi frissítést kap élesen, ezt a rést kezelni kell (lásd D6).

---

## 1. Cél és hatókör

### 1.1 Cél a pilot szintjén

Egy (1) éles pilot website-on (a `PRODUCTION_OPERATOR_WEBSITE_IDS`-ben már szereplő oldal, **WordPress Basic**
csomag) az operátor egyetlen, általa kiválasztott plugin-, téma- vagy minor core-frissítést indíthasson az éles
Operator Console-ból úgy, hogy:

1. a frissítés előtt **verified** FULL pre-update backup készül, nélküle a frissítés nem fut (`BACKUP_REQUIRED_FAILED`);
2. pontosan azt a verziót telepíti, amit az operátor látott (`target_version` rögzítve);
3. utána health check + friss inventory fut, és az eredmény **pontosan** azt mondja, ami lefutott
   (health check ≠ funkcionális ellenőrzés);
4. a megszakadt vagy ismeretlen kimenetű frissítés nem „sikeresként” és nem vakon újrafuttatva jelenik meg;
5. hiba esetén van leírt, gyakorolt operátori eljárás (operátor-asszisztált restore a pre-update backupból),
   live restore továbbra is kikapcsolva.

### 1.2 Nincs a #592 hatókörében

- Automatikus / ütemezett / tömeges frissítés (külön milestone, a pilot bizonyítékai után).
- Ügyfél által indított frissítés.
- Major core frissítés (`CONNECTOR_ALLOW_MAJOR_CORE_UPDATES` marad `false`).
- Live restore, automatikus rollback, remediation, operátori full admin (mind marad `false`).
- WooCommerce fizetés → rendelés → e-mail végigfuttatása (§3.3: külön tervezett, későbbi lépés).
- Hibás plugin javítása kóddal (ez fejlesztés, CLAUDE.md §6: külön fizetős munka).

### 1.3 Javasolt csomaghatárok (automatikus vs. operátori)

Összhangban a CLAUDE.md §6-tal és a `config/pricing.php` jelenlegi feature-listáival. **Javaslat, nem ígéret;**
a nyilvános szöveg csak azt mondhatja, ami ténylegesen fut (D6, D7).

| | Basic | Business | Secure |
|---|---|---|---|
| Plugin/téma/minor core frissítés | benne van (pricing: mindhárom) | benne van | benne van |
| Ki indítja a #592-ben | operátor | operátor | operátor |
| Ki indítja később (külön milestone) | ütemezett automatikus, csak „nem fontos” frissítések | ütemezett automatikus a „nem fontos”, operátor a „fontos” frissítésekre | mint Business, rövidebb reakcióidővel (priority_response) |
| Pre-update FULL backup | kötelező | kötelező | kötelező |
| Health check utána | igen | igen | igen |
| Funkcionális ellenőrzés | nem ígért; operátor manuális ellenőrzést rögzíthet | automatizált HTTP-ellenőrzés „fontos” frissítés után (§3.1), ennek kiépüléséig manuális, és csak a ténylegesen futott szint jelenik meg | mint Business |
| WooCommerce checkout/fizetés/e-mail | nem ígért | ígért (Woo Business) — **ma nem fut**, lásd D6 | ígért (Woo Secure) — **ma nem fut** |
| Major core | mindig operátor + külön döntés | ugyanaz | ugyanaz |
| Hibás frissítés után | operátor-asszisztált visszaállítás a pre-update backupból (technikai segítség, nem restore-garancia) | ugyanaz | ugyanaz, prioritással |
| Inkompatibilitás kódjavítása | külön fizetős fejlesztés | külön fizetős fejlesztés | külön fizetős fejlesztés |

„Fontos frissítés” javasolt definíciója (D7): WordPress core; WooCommerce és bármely WooCommerce-bővítmény;
oldalépítő / aktív téma / szülőtéma; bármely plugin, ahol a major verziószám változik (`x` az `x.y.z`-ben); és amit
az operátor kézzel annak jelöl.

---

## 2. A hét hiány PR-ra bontva (sorrend)

Minden PR kicsi, izolált, a `claude/ecstatic-wozniak-oemyuf`-ra megy, két független review (Codex gpt-6.1-sol) +
CI után merge, élesítés helperrel V3 review-rekordokkal. Egy PR nem kapcsol be semmit élesben; a bekapcsolás mindig
külön env-lépés Owner GO-val.

### Áttekintés

| # | PR | Hiány | Komponens | Migráció | Connector-kiadás | Élesben megváltozik? |
|---|---|---|---|---|---|---|
| **1** | **target_version rögzítés + „amit láttál” kötés** | 5 | szerver | nem | nem | nem (a surface zárt) |
| 2 | Őszinte kimenet-szövegek és audit | 2 (szöveg), 6 (részben) | szerver | nem | nem | csak szöveg/napló |
| 3 | Megszakadt / ismeretlen kimenetű frissítés kezelése (szerver) | 4 | szerver | nem | nem | nem |
| 4 | Update handler időkorlát-védelem + stage marker (Connector 0.4.13) | 4 | Connector | nem | **igen** | csak rollout után |
| 5 | `update_run` production surface (zárt) | 1 | szerver | nem | nem | nem (zárt) |
| 6 | Manuális funkcionális ellenőrzés rögzítése | 2 | szerver | **igen** | nem | nem (zárt) |
| 7 | Lejárt licenc megjelenítése a frissítésnél + ügyfélértesítés | 6 | szerver | nem (vagy kicsi) | nem | portál-szöveg |
| 8 | Automatizált HTTP funkcionális ellenőrzés (`FUNCTIONAL_CHECK` job) | 2 | szerver + Connector | **igen** | **igen** | csak rollout után |
| 9 | Csomaghatárok dokumentálása + nyilvános szöveg összhang | 7 | docs + lang | nem | nem | nyilvános szöveg (Owner GO) |

A D6 döntés (2026-12-10) szerint a PR-9 (nyilvános szöveg, külön Owner jóváhagyással) a **PR-4 előtt** kerül sorra.

Közben (PR 5 után, PR 6 előtt vagy vele) a **§6 E2E próba** és a **§4 hibás-frissítés gyakorlat** fut; a pilot
megnyitása (env: `update_run` a `PRODUCTION_OPERATOR_SURFACES`-be) csak ezek után.

### 2.1 Javasolt első PR: **PR-1 — `target_version` rögzítés**

> **Állapot (2026-12-10): implementálva** a `claude/remote-updates-pr1-target-version` ágon (PR a base ellen; review,
> CI és merge még hátra van, élesben semmi nem változott). Eltérések/kiegészítések a lenti tervhez képest:
> - Az űrlap mezője `offered_version`. Hiányzó vagy üres megjelenített verzió → `UPDATE_OFFER_CHANGED`; 191 karakternél
>   hosszabb vagy nem szöveges érték → validációs hiba. Az inventory célverziója akkor „ismert”, ha a Connector
>   payload-mintájának megfelel (`JobType::VERSION_PATTERN`); egyébként `TARGET_VERSION_UNKNOWN`.
> - `JobType::validatePayload()` minden update jobnál **kötelezővé** teszi a `target_version`-t, így semmilyen útvonal
>   (konzol, CLI, jövőbeli hívó) nem tud rögzítetlen frissítést sorba tenni.
> - A `connector:queue-job` CLI update típusoknál ugyanazon a `RequestUpdate` úton megy (ugyanazok az ellenőrzések és
>   a pre-update backup), `--offered-version` kötelező; a payload csak a plugint/témát nevezheti meg, a
>   `target_version`, `backup_uuid` és core `policy` mezőt elutasítja. Nincs kerülő út.
> - A `TARGET_VERSION_UNAVAILABLE` eredményhez az operátori frissítés-előzményben magyarázó szöveg + javasolt
>   compatibility check jelenik meg; az előzmény a rögzített verziót is mutatja (`cél → verzió`). A teljes
>   eredménykód-szövegezés továbbra is a PR-2 feladata.
> - Az inventory célverziója csak akkor rögzíthető, ha **újabb** a telepített verziónál (PHP `version_compare`, mint a
>   WordPress); `"0"`, üres, sorvégi `\n`-nel záródó (a `VERSION_PATTERN` `$` horgonya `D` módosítóval), azonos vagy
>   régebbi (downgrade) ajánlat, illetve ismeretlen telepített verzió → `TARGET_VERSION_UNKNOWN`, semmi nem kerül
>   sorba. A payload-validáció a `"0"` célverziót is elutasítja (a Connector `$target &&` feltétele hamisnak venné,
>   így a pin nem hatna).
> - A `connector:queue-job` CLI nem frissítő jobtípusnál az `--offered-version` opciót hibával utasítja el (semmi nem
>   kerül sorba), nem hagyja szó nélkül figyelmen kívül.
> - **Ismert korlát (Connector, nem változik ebben a PR-ban):** a Connector a célverziót `version_compare(…, '!=')`
>   alapján veti össze a WordPress ajánlatával, ami laza: eltérően írt, de `version_compare` szerint egyenlő
>   verziókat (pl. `5.4-1` és `5.4.1`, `1.0a` és `1.0alpha`) azonosnak vesz; a Connector saját verzió-mintája
>   (`InvalidPayload::version()`) `D` módosító nélküli. A szerver ezért mindig az inventory pontos szövegét küldi.
>   Szigorú (szöveg-egyezéses) összevetés: külön, későbbi Connector-kiadás.
> - Nincs migráció, nincs Connector-változás, nincs env-változás, nincs új production surface.

Miért ez: tisztán szerveroldali, nem igényel migrációt, Connector-kiadást vagy env-változást; élesben ma nem
elérhető úton (zárt surface) változtat, tehát **nulla éles kockázat**, ugyanakkor csökkenti a legnagyobb rejtett
kockázatot (más verzió települ, mint amit az operátor jóváhagyott), és a Connector már ma betartja a mezőt.

- **Mit:** `RequestUpdate` a tárolt inventoryból veszi a célverziót (plugin/téma: `new_version`, core:
  `latest_version`) és `target_version`-ként a payloadba teszi. Az űrlap rejtett mezőben visszaküldi a
  **megjelenített** verziót; a szerver ezt csak összehasonlítja (soha nem használja forrásként): eltérés →
  `UPDATE_OFFER_CHANGED` (ugyanaz a minta, mint a #589 group digest). Hiányzó célverzió az inventoryban →
  `TARGET_VERSION_UNKNOWN` (nem megy ki célverzió nélkül). `PreUpdateBackups::target()` és az
  `update.requested` audit tartalmazza a `target_version`-t. Az `inFlight()` változatlan (célpont-alapú).
  A Connector `TARGET_VERSION_UNAVAILABLE` (skipped) eredményére: Refusal-szöveg + az operátornak javasolt
  `compat_check` (read-only frissítés).
- **Fájlok:** `app/Connector/RequestUpdate.php`, `app/Http/Controllers/Operator/UpdateController.php`,
  `app/Backups/PreUpdateBackups.php`, `app/Connector/JobQueue.php` (csak audit data),
  `resources/views/operator/websites/show.blade.php` (rejtett mező), `app/Operator/Refusal.php` + `lang/en/operator.php`
  (új kódok; Operator Console angol).
- **Tesztek:** új `tests/Feature/Connector/RequestUpdateTargetVersionTest.php` (plugin/téma/core célverzió a
  payloadban; megjelenített ≠ inventory → `UPDATE_OFFER_CHANGED`, nincs job, nincs backup; hiányzó/hamis/túl hosszú
  megjelenített verzió → refusal; böngésző nem tud célverziót beadni); `PreUpdateAndRestoreTest` bővítés:
  a felszabadított jobban `backup_uuid` **és** `target_version` is ott van; `JobsTest`: a kiszállított payload
  tartalmazza. Tenant: másik ügyfél website-ja → 404 (scoped binding, meglévő minta).
- **Tenant/titok:** nincs új adat, a verziószám nem titok; a böngészőből érkező érték csak összehasonlításra.
- **Review/release:** 2 review + CI; élesítés mehet a következő rendes release-szel (a surface zárt).

### 2.2 PR-2 — Őszinte kimenet-szövegek és audit (szerver)

- **Mit:**
  - `JobLifecycle::finished()`: `Skipped` → új `update.not_run` esemény (nem `update.completed`);
    `Partial`/`UPDATED_HEALTH_CRITICAL` → új `update.installed_attention` (nem `update.failed`). `AuditLog::EVENTS`
    bővül; a régi sorok változatlanok.
  - Az eredményrekord és a megjelenítés kap egy explicit **ellenőrzési szint** mezőt a meglévő `result` JSON-ból
    számolva (nem új oszlop): `none` | `health_check` | (később) `functional_manual` | `functional_http`.
    Ügyfél- és operátorszöveg ebből: „Állapotellenőrzés lefutott; funkcionális ellenőrzés nem futott.”
  - Szöveg a result kódokra (`en`/`hu` az ügyfélportálon, `en` az operátornak): `PLUGIN_UPDATED`, `THEME_UPDATED`,
    `CORE_UPDATED`, `NO_UPDATE_AVAILABLE`, `TARGET_VERSION_UNAVAILABLE`, `UPDATED_HEALTH_CRITICAL`,
    `PLUGIN_REACTIVATION_FAILED`, `*_UPDATE_FAILED`, `BACKUP_REQUIRED_FAILED`, `JOB_INTERRUPTED`, `NOT_REPORTED`.
  - Előző → új verzió megjelenítése az ügyfél aktivitásában.
- **Fájlok:** `app/Connector/JobLifecycle.php`, `app/Websites/AuditLog.php`, `lang/{en,hu}/backups.php`,
  `lang/en/operator.php`, az aktivitást renderelő nézetek.
- **Tesztek:** minden result kód → pontos esemény és szöveg; regressziós teszt: `NO_UPDATE_AVAILABLE` soha nem
  „Update completed”; `UPDATED_HEALTH_CRITICAL` soha nem „functional check passed”; szövegteszt: a „functional”
  szó csak akkor jelenhet meg „passed”-ként, ha a szint `functional_*`. `HungarianTerminologyTest` szerinti
  szóhasználat. Tenant: ügyfél csak a saját website aktivitását látja (meglévő teszt kiterjesztése).
- **Migráció:** nem.

### 2.3 PR-3 — Megszakadt / ismeretlen kimenetű frissítés (szerver)

- **Mit:** update job `JOB_INTERRUPTED` vagy `Expired`/`NOT_REPORTED` eredménye → „kimenet ismeretlen” állapot
  (`update.outcome_unknown` esemény), **automatikus újrafuttatás nélkül**, és automatikusan sorba kerül a
  read-only `GET_INVENTORY` + `SITE_HEALTH` (`JobQueue::refreshCompatibility`, meglévő, deduplikált út). Az
  inventory beérkezése után a szerver összeveti az előző/cél verziót a mostanival és az operátornak megmutatja
  („a lemezen most X van”), de nem nyilvánítja sikeresnek — ezt az operátor dönti el (D8). Ugyanazon célpontra új
  frissítés csak az ismeretlen állapot operátori lezárása után (`UPDATE_OUTCOME_UNRESOLVED` refusal).
- **Fájlok:** `app/Connector/JobLifecycle.php`, `app/Connector/RequestUpdate.php` (új refusal), operátor nézet,
  `lang/en/operator.php`.
- **Tesztek:** megszakadt update → nincs új update job, pontosan egy read-only pár sorba kerül (ismételt eredmény
  esetén is egy); `max_job_attempts` lejárat ugyanígy; PROBONO/synthetic fixture útvonalak nem törnek; a
  lezárás csak `updates.run` joggal és csak a saját website-on.
- **Migráció:** a lezárás tárolására várhatóan nem kell (audit esemény + job `result` JSON elég); ha mégis, külön
  döntés a review-ban.

### 2.4 PR-4 — Update handler időkorlát-védelem és stage marker (Connector 0.4.13)

- **Mit:**
  - `UpdatePluginHandler`, `UpdateThemeHandler`, `UpdateCoreHandler`: `@set_time_limit(0)` és
    `ignore_user_abort(true)` a futás elején (ugyanaz a minta, mint `BackupHandler`/`RestoreHandler`). Megjegyzés: a
    `wp-cron.php` maga is hívja az `ignore_user_abort(true)`-t, de a nem-cron futások (admin „Check now”, controlled
    poll) nem.
  - `Lock::refreshOrFail()` közvetlenül az upgrader előtt (friss 900 s lease).
  - Tartós **stage marker** a `JobStore`-ban (a restore `failure_stage` mintájára): `before_upgrade` →
    `upgrading` (előző verzió) → `verifying`. Megszakításkor a `JOB_INTERRUPTED` details-ben: `stage`,
    `previous_version`, a lemezen most olvasható verzió, és hogy van-e `.maintenance` fájl a gyökérben (core
    frissítés félbeszakadása itt hagyhatja). Nem újrafuttat, nem töröl `.maintenance`-t automatikusan.
  - A szerveroldali `JobType`/payload nem változik; a Connector csak details-t ad hozzá.
- **Fájlok:** `wordpress/wp-caregrid-connector/includes/Jobs/Handlers/Update{Plugin,Theme,Core}Handler.php`,
  `Jobs/JobStore.php`, `Jobs/JobRunner.php` (details), `release.json` (0.4.13), CHANGELOG; szerver oldalon a
  details megjelenítése (PR-3 bővítése vagy ebben a PR-ban).
- **Tesztek:** `wordpress/tests/Integration/UpdatesTest.php` + `JobsTest.php`: stage marker írása/olvasása,
  megszakítás szimulálása a stage-ek között → `JOB_INTERRUPTED` a helyes details-szel, soha nem fut újra;
  `.maintenance` jelenlét jelentése. Csomag-konzisztencia CI lépés (verzió). A CI `wordpress` jobja minden PR-on
  lefuttatja őket (lásd §6.1).
- **Release:** Connector aláírás (Owner kulcs), csomag-ellenőrzés, majd rollout a meglévő auto-update csatornán
  (`CONNECTOR_UPDATE_ROLLOUT`); a pilot oldalon a 0.4.13 telepítését ellenőrizni, mielőtt a surface megnyílik.
  Magasabb review-igény (Connector, minden oldalt érint).

### 2.5 PR-5 — `update_run` production surface (zárt alapból)

- **Mit:** új action surface `update_run` a `ProductionOperatorConsole::SURFACES`-ben és `ACTION_SURFACES`-ben:
  `POST ~^/operator/websites/{UUID}/updates$~D`, csak a `PRODUCTION_OPERATOR_WEBSITE_IDS` website-jaira; a
  controller újraellenőrzi (meglévő minta). **Production-specifikus extra gate** (`featureProblems()` vagy
  controller): ha a surface nyitva van, de a website-ra a `BackupPolicy` nem követel pre-update backupot
  (pl. PROBONO, vagy `BACKUP_PRE_UPDATE_REQUIRED=false`), a production útvonal elutasít
  (`PRE_UPDATE_BACKUP_NOT_REQUIRED`) — élesben backup nélküli frissítés nem indulhat (D2).
  A frissítés-gomb csak akkor látszik, ha a surface az adott website-ra nyitva van (a többi gomb mintájára).
  Nincs új jogosultság; `updates.run` explicit kell, implicit nem adódik.
- **Fájlok:** `app/Release/ProductionOperatorConsole.php`, `app/Http/Controllers/Operator/UpdateController.php`,
  `resources/views/operator/websites/show.blade.php`, `docs/PRODUCTION_OPERATOR_CONSOLE.md`.
- **Tesztek:** `ProductionOperatorConsoleTest` route census (az updates útvonal `never` → `update_run`), alapból
  zárt minden metódusra; új `ProductionOperatorUpdateRunTest`: nem listázott website → 404, másik ügyfél
  website-ja → 404, `updates.run` nélkül → 403, CSRF, throttle, safety switch (`ProductionSafetySwitches`) bármelyik
  `true` → az egész console zárva, PROBONO website → refusal, nincs job és nincs backup; a helper-kontraktus nevek
  változatlanok (`websites_read`).
- **Release:** a helper 2.1.41 csak a `websites_read` nevet olvassa; új surface-név a #589 `security_triage`
  mintájára nem igényel helper-változást (ellenőrizni a review-ban).
- **Megnyitás (külön Owner GO, nem a PR része):** env `PRODUCTION_OPERATOR_SURFACES` += `update_run`, config cache,
  minden operátor-session lejár; az operátornak `updates.run` + `updates.view` megadása az Owner UI-ban.
  Visszavonás: név eltávolítása + cache.

### 2.6 PR-6 — Manuális funkcionális ellenőrzés rögzítése

- **Mit:** sikeres/partial frissítés után az operátor rögzítheti, mit ellenőrzött kézzel (fix lista: kezdőoldal,
  bejelentkezés, kapcsolati űrlap, WooCommerce: termékoldal, kosár, pénztár-oldal betöltése), eredménnyel
  (`passed`/`failed`) és rövid megjegyzéssel. Ez a szint `functional_manual`: a szöveg „Operátor által kézzel
  ellenőrizve: …” — soha nem „automatikus funkcionális teszt”. A security incident `FUNCTIONAL_CHECK_REQUIRED`
  mintáját követi.
- **Migráció:** igen — új tábla (pl. `update_verifications`: `website_job_id`, `kind`, `checks` JSON,
  `result`, `operator_id`, `created_at`), visszagörgethető.
- **Tesztek:** csak a saját website jobjára, csak `updates.run`-nal; befejezetlen/blocked jobra nem; nem
  szerkeszthető utólag (új sor); ügyfél látja a szintet, de nem látja a belső megjegyzést (ha belső).
- **Production:** a meglévő `update_run` surface alá kerül egy második exact path, vagy külön `update_verify`
  surface (review-ban dönteni; javaslat: ugyanaz a surface, mert ugyanaz a website-lista és jog).

### 2.7 PR-7 — Lejárt licenc a frissítésnél

- **Mit:** ha a frissítés `NO_UPDATE_AVAILABLE`-lel ér véget **és** a plugin licence a tárolt inventoryban
  bizonyítottan `expired`, a megjelenítés: „Nem érhető el frissítés; a bővítmény licence lejárt (forrás: …). A
  licenc megújítása az ügyfél feladata.” `unknown`/`not_available` esetén **nem** állít lejáratot: „A WordPress
  nem ajánlott frissítést.” Az operátor nézetben a frissíthető listán a lejárt licencű tételek jelölve.
  Ügyfélértesítés: az új `license.expired` esemény az ügyfélportálon kiemelt értesítés; e-mail csak D5 szerint.
  Soha nem újít licencet.
- **Fájlok:** `app/Connector/InventoryIngest.php` (csak olvasás), operátor és ügyfél website nézet, `lang/{en,hu}`.
- **Tesztek:** expired + NO_UPDATE → licencszöveg; unknown + NO_UPDATE → nincs lejárat-állítás; not_available
  ugyanígy; tenant izoláció az ügyfélportálon; a licenckulcs soha nem jelenik meg (a Connector nem küldi; teszt
  rögzíti).

### 2.8 PR-8 — Automatizált HTTP funkcionális ellenőrzés (`FUNCTIONAL_CHECK`)

Lásd §3.1. Szerver + Connector (0.4.14 vagy a 0.4.13-mal együtt, ha időben kész), új fix job típus és capability,
eredménytárolás (migráció), automatikus sorba állítás sikeres/partial frissítés után a D3 döntés szerint.
Tesztek: Laravel (sorba állítás, capability hiánya → nincs job, eredmény → szint `functional_http` csak `pass`
esetén), Connector integráció (WP fixture: pass, 500, loopback blokkolva → `unknown`, WooCommerce nincs telepítve →
Woo ellenőrzések `not_applicable`).

### 2.9 PR-9 — Csomaghatárok és nyilvános szöveg

- **Mit:** `docs/UPDATE_POLICY.md` (vagy a CLAUDE.md §6 kiegészítése, ha a döntés tartós): a §1.3 tábla a
  döntések szerint; a nyilvános szöveg (`lang/*/pricing.php`, `lang/*/home.php` FAQ) összhangba hozása azzal, ami
  ténylegesen fut (D6). Nem módosít árat.
- **Tesztek:** `HomepageTest`/`FaqSectionTest`/pricing szövegtesztek frissítése; nincs „100%”, „guaranteed” stb.

---

## 3. Funkcionális ellenőrzés tervezete

**Szabály (CLAUDE.md §8, §32):** soha nem állítjuk, hogy funkcionális ellenőrzés történt, ha csak health check futott.
A megjelenített szint mindig a ténylegesen lefutott legmagasabb szint, és az ügyfél azt látja, **mit** ellenőriztünk.

| Szint | Jelentés | Ma |
|---|---|---|
| `none` | semmi nem futott (pl. skipped, blocked) | van |
| `health_check` | `HealthChecker` (kezdőoldal loopback, REST, téma, plugin-betöltés, Site Health…) | van |
| `functional_manual` | operátor kézzel ellenőrizte a felsorolt pontokat | PR-6 |
| `functional_http` | a Connector fix listás HTTP-ellenőrzése lefutott és átment | PR-8 |
| `functional_transaction` | szintetikus rendelés végig (fizetés → rendelés → e-mail) | **nincs, nem tervezett a #592-ben** |

### 3.1 Ami ma valóban megvalósítható (PR-8): Connector-oldali HTTP ellenőrzés

Új, fix, read-only job: `FUNCTIONAL_CHECK` (capability `functional_check`). A szerver **csak ellenőrzés-fajtákat**
küld (zárt enum), **soha nem URL-t**; a Connector a saját WordPress-beállításaiból oldja fel az URL-t, mindig a
`home_url()` / `site_url()` alatt, átirányítás követése nélkül (a `HomepageCheck` mintájára), méretkorláttal,
időkorláttal (pl. 10 s/kérés, összesen ≤ 60 s).

| Ellenőrzés | URL forrása | „pass” feltétel |
|---|---|---|
| `front_page` | `home_url('/')` | 2xx/3xx a saját hostra, nincs PHP fatal jel (`There has been a critical error`), van `<html` és `</html>` |
| `login_page` | `wp_login_url()` | 200 és van `user_login` mező (vagy 3xx a saját hoston, ha egy biztonsági plugin áthelyezte: `attention`, nem fail) |
| `rest_root` | `rest_url()` | 200 és érvényes JSON (401/403 egy biztonsági plugin miatt: `attention`) |
| `woo_shop` | `wc_get_page_permalink('shop')` | 200, nincs fatal jel |
| `woo_product` | egy publikus, `publish` státuszú, látható termék permalinkje (`wc_get_products(limit=1, status=publish, visibility=visible)`) | 200, a termékoldal jelölője (`single-product` body class) |
| `woo_cart` | `wc_get_cart_url()` | 200, nincs fatal jel |
| `woo_checkout` | `wc_get_checkout_url()` üres kosárral | 200 vagy 3xx a kosárra (üres kosárnál ez a WooCommerce normál viselkedése) |

Kimenet ellenőrzésenként: `pass` | `fail` | `attention` | `unknown` (pl. a host blokkolja a loopbacket) |
`not_applicable` (nincs WooCommerce). Összesítés: bármely `fail` → `fail`; ha minden `unknown` → `unknown`;
`unknown` **soha** nem `pass` (CLAUDE.md §18).

**Megvalósítás (PR-8, szándékos eltérések a fenti táblától):** a kérés a WordPress biztonságos HTTP API-ján megy (`wp_safe_remote_get`: privát/loopback cél elutasítva → `unknown`); az eredmény ellenőrzésenként csak a kimenetet, a HTTP státuszt és egy fix kódot tárolja (nincs válaszméret, nincs marker-lista, nincs tartalom: adatminimalizálás); az összesítést a szerver számolja, és `functional_http` csak akkor lesz, ha minden alkalmazható ellenőrzés `pass`; nincs külön eredménytábla, az eredmény a job `result`-jában és egy `update.functional_check` audit-sorban él (nincs migráció); a shop/kosár/termék oldal csak 200-zal `pass`, a pénztár a kosárra irányító átirányítással is; a Connector verziója 0.4.14.

Nem csinál: kosárba tétel, űrlapküldés, bejelentkezés, rendelés, fizetés, e-mail. Nem tárol választörzset, csak
státuszkódot, méretet, a talált jelölők listáját és a hiba kódját. Nincs benne ügyféladat.

Ismert korlát (őszintén kiírandó): a loopback kérés a szerverről a saját oldalára megy; CDN/cache mögött a
gyorsítótárazott oldal „pass”-t adhat, akkor is, ha a PHP hibás (a kérésben cache-kerülő query paraméter csak a
`home_url` alatt, fix értékkel). Ezt a szöveg megnevezi („a kezdőoldal elérhető volt”), nem állít többet.

### 3.2 Ami ma nem valósítható meg, és nem állítható

- **Fizetés → rendelés → e-mail végig:** valódi rendelés éles boltban mellékhatásokkal jár (készlet, számla,
  könyvelés, bolttulajdonos e-mail, analitika, kuponszámláló), fizetési átjáró tesztmódja nem kapcsolható be
  élesen a vásárlók elől elzárva általánosan.
- **E-mail kézbesítés ellenőrzése:** nincs hozzáférésünk az oldal levelezéséhez; a `wp_mail` sikeres visszatérése
  nem kézbesítés.
- **Bejelentkezés tényleges kipróbálása:** jelszót nem kérünk és nem tárolunk (CLAUDE.md §11).

Amíg ezek nem futnak, a WooCommerce Business/Secure „checkout flow check” és „payment and order email checks”
ígéretet nem szabad teljesítettnek mutatni (D6).

### 3.3 Külön tervezendő: szintetikus tranzakció (későbbi milestone, nem a #592)

Vázlat, döntés nélkül: (a) **staging-másolaton** (az ügyfél jóváhagyásával készült izolált klón) teljes
rendelés tesztfizetéssel; vagy (b) élesen egy rejtett, nulla árú / tesztátjáróval csak egy dedikált tesztfelhasználó
számára elérhető termékkel, az ügyfél írásos hozzájárulásával, rendelés utáni automatikus törléssel és e-mail
elnyomással — ez új, fix Connector-job és külön biztonsági review. Amíg nincs döntés, ez **nem fut és nem
kommunikálható**.

---

## 4. Hibás frissítés / rollback terv

### 4.1 Mi történik ma

| Helyzet | Eredmény | Ki mit lát | Automatikus visszaállítás |
|---|---|---|---|
| Backup nem verified | `BACKUP_REQUIRED_FAILED`, a frissítés nem fut | `update.blocked` | nem kell |
| Upgrader hiba telepítés közben | `*_UPDATE_FAILED` | `update.failed` | **nincs a WP CareGridben.** A WordPress core újabb verziói a telepítés közbeni hibánál a saját ideiglenes mappájukból visszarakhatják a régi plugint/témát; erre nem építünk és nem állítjuk saját rollbacknak |
| Plugin frissült, nem aktiválható újra | `PLUGIN_REACTIVATION_FAILED` | `update.failed` | nincs; a plugin deaktiválva marad |
| Frissült, health critical | `UPDATED_HEALTH_CRITICAL` (partial) | ma `update.failed` (PR-2 javítja) | nincs |
| Megszakadt | `JOB_INTERRUPTED` a következő pollon | `update.failed` (PR-3 javítja) | nincs; nem fut újra |
| Fatal miatt a WordPress nem tölt be | a Connector sem pollol → az eredmény nem érkezik meg → `NOT_REPORTED` (max. 5 próbálkozás) + monitoring | `update.failed` késve | nincs; **távolról nem tudunk beavatkozni** |

Live restore: `BACKUP_RESTORE_ENABLED=false` és a RestoreIsolationGate fail-closed. **Marad így**, amíg nincs
staging-rehearsal és kifejezett Owner jóváhagyás. Owner-döntés (2026-12-08): ügyfél felé nincs restore-ígéret.

### 4.2 Javasolt eljárás (a #592-ben)

1. **Megelőzés:** minden éles frissítés előtt verified FULL pre-update backup (production gate kikényszeríti, PR-5).
   Egyszerre egy frissítés website-onként (meglévő `UPDATE_IN_PROGRESS` célpontonként; a pilotban az operátor
   egyszerre egyet indít). Időablak: az ügyféllel egyeztetett, alacsony forgalmú idő.
2. **Észlelés:** job eredmény + health + (PR-6/8) funkcionális szint + website monitoring.
3. **Döntés (operátor):**
   - Health `attention`, funkció rendben → rögzítés, ügyfél tájékoztatása, nincs visszaállítás.
   - Egy plugin okozza, az oldal működik → az ügyfél értesítése és egyeztetés. A `wp_caregrid_maintenance` szerep
     technikailag tudna plugint deaktiválni (`activate_plugins`), de ügyfél-hozzájárulás nélkül nem javasolt, és a
     #592 ezt nem automatizálja.
   - Az oldal nem működik vagy a funkció hibás → **operátor-asszisztált visszaállítás**
     ([OPERATOR_ASSISTED_RESTORE.md](OPERATOR_ASSISTED_RESTORE.md)): a pre-update backup letöltése (`backup_download`
     surface, `backups.download` jog), kézi visszaállítás. Előtte, ha a Connector még él: **biztonsági mentés a
     jelenlegi (hibás) állapotról** (`backup_run`), hogy semmi ne vesszen el (rendelések a frissítés óta!).
   - **WooCommerce figyelmeztetés:** a teljes adatbázis-visszaállítás a pre-update backup óta érkezett rendeléseket
     törli. Woo oldalon csak fájl-visszaállítás (az érintett plugin mappája) vagy az ügyféllel írásban egyeztetett
     DB-visszaállítás.
4. **Utána:** health check (`compat_check`), manuális funkcionális ellenőrzés (PR-6), audit, ügyfél-tájékoztatás a
   ténylegesen elvégzett lépésekről.
5. **Ha a Connector nem érhető el (fatal):** nem kérünk tárhely-/FTP-jelszót. Az ügyfél (vagy tárhelyszolgáltatója)
   a WordPress helyreállítási módjával / a plugin mappa átnevezésével állítja vissza; mi átadjuk a verified backup
   fájljait és a lépéseket. Ezt a csomagleírás nem nevezheti „automatikus helyreállításnak”.

### 4.3 Gyakorlat (rehearsal) — a surface megnyitása előtt

Helyi / izolált staging fixture-ön (soha nem a pilot oldalon):
1. Szándékosan hibás frissítés (fixture plugin, ami 1.1.0-ban fatal hibát dob) → `UPDATED_HEALTH_CRITICAL` vagy
   `NOT_REPORTED`.
2. Biztonsági mentés a hibás állapotról (ha a Connector él).
3. Operátor-asszisztált visszaállítás a pre-update backupból a runbook szerint.
4. Health + manuális funkcionális ellenőrzés, időmérés (RTO), bizonyíték a `docs/evidence/` alá.

Live restore (`BACKUP_RESTORE_ENABLED`) bekapcsolása **nem része** a #592-nek; ahhoz külön staging-rehearsal és
Owner döntés kell.

### 4.4 Operátori runbook vázlat (éles pilot frissítés)

1. Előfeltételek: `update_run` nyitva csak a pilot website-ra; operátor `updates.run` + `updates.view`; safety
   switchek `false`; Connector ≥ 0.4.13 a pilot oldalon; friss inventory/compat (`compat_check` szükség szerint);
   ügyfél tájékoztatva az időablakról; nincs futó backup/scan.
2. Egy célpont kiválasztása (javaslat az első alkalomra: kis kockázatú, wordpress.org-os, nem „fontos” plugin
   patch-verzió).
3. „Update” → a szöveg: „a kötelező backup verified állapota után fut”.
4. Pre-update backup `verified` → a frissítés kiszállítva → eredmény.
5. Eredmény olvasása: verzió (előző → cél → lemezen), health, ellenőrzési szint.
6. Kézi ellenőrzés (kezdőoldal, bejelentkezési oldal, űrlap) és rögzítése (PR-6 után).
7. Hiba esetén §4.2 3. pont; **nincs újrapróbálás** ugyanarra a célpontra az ok megértése előtt.
8. Bizonyíték rögzítése (job UUID, backup UUID, verziók, időpontok; titok nélkül) a PROJECT_STATUS-ba.

Stop-feltételek: ismeretlen kimenet, nem várt job a sorban, health `critical`, az oldal nem elérhető, a backup nem
verified, a Connector nem jelentkezik, titok a logban.

---

## 5. Kockázatok és nyitott döntések

### 5.1 Fő kockázatok

| Kockázat | Hatás | Kezelés |
|---|---|---|
| Más verzió települ, mint amit az operátor látott | nem jóváhagyott változás | PR-1 |
| Hosszú core-frissítés megszakad / lease lejár | félkész core, `.maintenance` fájl, ismeretlen állapot | PR-3, PR-4 |
| Fatal error a frissítés után | a Connector sem él; távoli beavatkozás nincs | pre-update backup, §4.2/5, monitoring |
| „Update completed” látszik, pedig semmi nem települt | félrevezető ügyfélkommunikáció | PR-2 |
| Funkcionális ellenőrzés állítása health check alapján | CLAUDE.md §8 sértés | PR-2 szintmező + tesztek |
| Woo DB-visszaállítás rendeléseket töröl | adatvesztés | §4.2 Woo figyelmeztetés |
| Nyilvános ígéret (Woo checkout/fizetés/e-mail check) nem fut | félrevezető marketing | D6 |
| PROBONO backup nélkül frissít | nincs visszaút | D2, PR-5 gate |
| Új Connector-logika (PR-4, PR-8) teszt nélkül | regresszió átcsúszhat | a tesztek a `wordpress/tests/Integration` csomagba kerülnek, amelyet a CI `wordpress` jobja minden PR-on futtat (§6.1) |

### 5.2 Döntések (elfogadva 2026-12-10)

Mind a nyolc döntést a user 2026-12-10-én az ajánlás szerint elfogadta. Az elfogadott értelmezés minden pont
végén **Döntés** alatt áll; ahol eltér az eredeti ajánlás szövegétől, a **Döntés** az irányadó.

1. **D1 — `target_version` és „amit láttál” kötés.** A szerver az inventoryból rögzítse a célverziót, és utasítsa el,
   ha az operátor más verziót látott (`UPDATE_OFFER_CHANGED`)? **Ajánlás: igen** (PR-1, első PR).
   **Döntés (elfogadva 2026-12-10):** igen — a szerver a tárolt inventoryból rögzíti a célverziót, és eltérésnél
   elutasít.
2. **D2 — Backup nélküli frissítés élesben (PROBONO / `BACKUP_PRE_UPDATE_REQUIRED=false`).** **Ajánlás:** a
   production `update_run` út utasítsa el, ha a website-ra nem kötelező a verified pre-update backup; PROBONO
   frissítés élesben később, külön döntéssel és explicit „backup nélkül” megerősítéssel.
   **Döntés (elfogadva 2026-12-10):** igen — az éles útvonal elutasít, ha a website-ra nincs kötelező pre-update
   backup (PR-5).
3. **D3 — Az automatizált funkcionális ellenőrzés formája.** Külön fix read-only job (`FUNCTIONAL_CHECK`, saját
   capability, újrafuttatható) vagy a frissítés eredményébe ágyazva? **Ajánlás: külön job**, a szerver
   automatikusan sorba állítja sikeres/partial frissítés után; így időkorlátos, külön is futtatható, és a
   frissítés nem lesz hosszabb.
   **Döntés (elfogadva 2026-12-10):** külön, csak olvasó `FUNCTIONAL_CHECK` job, egy későbbi PR-ban (PR-8).
4. **D4 — Megszakadt frissítés.** Automatikus read-only inventory+health frissítés és operátori lezárás, újrafuttatás
   nélkül? **Ajánlás: igen** (PR-3); a „siker” megállapítása mindig operátori döntés.
   **Döntés (elfogadva 2026-12-10):** igen — megszakadt frissítés után automatikus, csak olvasó inventory + health,
   újrafuttatás nélkül; az állapotot az operátor zárja le.
5. **D5 — Lejárt licenc ügyfélértesítése.** Csak ügyfélportál + aktivitás most, vagy e-mail is? **Ajánlás:** most
   portál + aktivitás; e-mail a tranzakciós e-mail milestone-nal és a tárolt nyelvvel együtt (ma az ügyfél e-mailek
   angolok, CLAUDE.md §22).
   **Döntés (elfogadva 2026-12-10):** most csak ügyfélportál + aktivitás; e-mail nincs.
6. **D6 — Nyilvános ígéretek, amelyek ma nem futnak** (WP Business/Secure „functional checks”, Woo
   Business/Secure „checkout flow check”, „payment and order email checks”). **Ajánlás:** amíg nincs PR-6/PR-8 és a
   §3.3, a szöveg „manuális ellenőrzés fontos frissítések után” legyen, a Woo fizetés/e-mail tétel pedig kerüljön
   ki vagy kapjon „tervezett” jelölést — Owner jóváhagyással (PR-9). Business/Secure/Woo ügyfélnél ne induljon éles
   frissítés, amíg ez nincs rendezve.
   **Döntés (elfogadva 2026-12-10):** a nyilvános szöveg és a csomagígéret rendezése **külön** lépés, külön Owner
   jóváhagyással, és a **PR-4 előtt** kell megtörténnie (a §2 sorrendben a PR-9 tehát a PR-4 elé kerül). Addig egyik
   PR sem nyúl nyilvános szöveghez vagy pricinghoz.
7. **D7 — Csomaghatárok és „fontos frissítés”.** A #592-ben minden csomagban csak operátor indít; az automatikus
   (ütemezett) frissítés külön milestone a pilot bizonyítékai után; a „fontos frissítés” definíciója a §1.3 szerint.
   **Ajánlás: elfogadni**, a tábla a PR-9-ben kerül dokumentálásra.
   **Döntés (elfogadva 2026-12-10):** a #592-ben minden csomagban csak operátor indíthat frissítést.
8. **D8 — Plugin-szintű visszaállítás.** Tervezzünk-e később fix `ROLLBACK_PLUGIN` jobot (csak wordpress.org-os
   plugin, pontos előző verzió, ellenőrzött csomag), vagy maradjon az operátor-asszisztált teljes/fájl
   visszaállítás? **Ajánlás:** a #592-ben nem; külön milestone-ként felvenni, a pilot tapasztalatai után dönteni.
   **Döntés (elfogadva 2026-12-10):** a #592-ben nincs `ROLLBACK` job.

---

## 6. E2E validáció

### 6.1 CI-ben (minden PR)

- Laravel feature tesztek MySQL 8.4 és SQLite lane-en: `JobsTest`, `PreUpdateAndRestoreTest`, új
  `RequestUpdateTargetVersionTest`, `ProductionOperatorConsoleTest` (route census), `ProductionOperatorUpdateRunTest`,
  szöveg- és tenant-tesztek. JSON összehasonlítás kulcssorrend-függetlenül (MySQL tanulság a #589-ből).
- Storage: a meglévő moto (S3) és SFTP szolgáltatás a pre-update backup útvonalra.
- Connector: a `wordpress` job minden PR-on lefuttatja a teljes `wordpress/tests/Integration` csomagot (köztük
  `UpdatesTest.php`, `JobsTest.php`) valódi WordPress-szel: PHP 8.2–8.5 × WP 6.8/7.1 × MySQL 5.7/8.0/8.4 és
  MariaDB 10.11/11.4 (plusz SQLite lane); emellett szintaxis- és csomag-konzisztencia. A PR-4 és PR-8
  Connector-logikájának tesztjei ebbe a csomagba kerülnek, külön CI lane nem kell.

### 6.2 Helyi / izolált E2E (PR-4 és PR-5 után, a megnyitás előtt)

Topológia: [CONNECTOR_E2E_LOCAL.md](CONNECTOR_E2E_LOCAL.md) — Laravel (`APP_ENV=e2e`, MySQL), mindkét queue
worker (`default`, `backups`) és scheduler, eldobható WordPress (MySQL) a 0.4.13 Connectorral, valódi S3-kompatibilis
tároló (helyi moto/MinIO, vagy a Hetzner teszt-bucket külön kulcsokkal; soha nem az éles ügyfél-bucket).

Mátrix (mindegyik bizonyítékkal a `docs/evidence/remote-updates/` alá):

| # | Eset | Elvárt |
|---|---|---|
| 1 | Plugin patch frissítés | pre-update FULL verified → `PLUGIN_UPDATED`, cél = lemez verzió, szint `health_check` |
| 2 | Téma frissítés | `THEME_UPDATED` |
| 3 | Minor core | `CORE_UPDATED`, nincs `.maintenance` maradvány |
| 4 | Inventory és felajánlás eltér (fixture új verziót hirdet a kérés után) | `TARGET_VERSION_UNAVAILABLE`, semmi nem települ |
| 5 | Operátor régi oldalról küld | `UPDATE_OFFER_CHANGED`, nincs job, nincs backup |
| 6 | Backup hiba (storage elérhetetlen) | `BACKUP_REQUIRED_FAILED`, frissítés nem fut |
| 7 | Fixture plugin fatal 1.1.0-ban | `UPDATED_HEALTH_CRITICAL` vagy `NOT_REPORTED`; nincs „completed”; §4.3 gyakorlat |
| 8 | PHP folyamat leállítása az upgrader alatt | `JOB_INTERRUPTED` stage-dzsel, egy read-only pár sorba, nincs újrafuttatás |
| 9 | Lejárt licencű plugin, nincs felajánlás | licencszöveg; `unknown` licenccel nincs lejárat-állítás |
| 10 | Production profil szimulálva, `update_run` zárt / nyitott / másik website / jog nélkül | 404 / működik / 404 / 403 |
| 11 | (PR-8 után) funkcionális HTTP: pass, 500, loopback tiltva | `functional_http` csak pass-nál; `unknown` nem pass |

### 6.3 Éles pilot (Owner GO után, egyetlen website)

1. Owner GO a release-re (helper 2.1.41, V3 review-rekordok) és külön GO az env-re (`update_run`).
2. Read-only előellenőrzés: Connector verzió a pilot oldalon (≥ 0.4.13), safety switchek, `BACKUP_PRE_UPDATE_REQUIRED`
   értéke az éles env-ben (`true`), a pilot website csomagja és tárolója (ügyfél-bucket), workerek `RUNNING`.
3. Egy kis kockázatú plugin patch frissítése a §4.4 runbook szerint, élő megfigyeléssel.
4. Bizonyíték: job + backup UUID, verziók, időtartamok, health, kézi ellenőrzés; titok nélkül.
5. Értékelés után külön döntés a következő lépésről (második frissítés, téma, minor core). Egy jóváhagyás nem
   jelent állandó engedélyt.

---

## 7. Mit kell tudnia a következő Claude-nak

- Ez a fájl terv. D1–D8 elfogadva (2026-12-10, §5.2). **PR-1 (`target_version` rögzítés) implementálva**, review/merge
  hátra van (§2.1); a többi PR nincs elkezdve. A D6 szerint a nyilvános szöveg rendezése (PR-9) a PR-4 előtt jön.
- A nyilvános Woo Business/Secure checkout/fizetés/e-mail ígéret ma nem fut (D6) — ne kommunikáld teljesítettként.
- `SECURITY_REMEDIATION_ENABLED`, `BACKUP_RESTORE_ENABLED`, `ADMIN_ACCESS_OPERATOR_FULL_ADMIN` marad `false`.
