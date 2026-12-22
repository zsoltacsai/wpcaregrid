# Jogi szövegek: tervezetek jóváhagyásra

**Állapot: tervezet, nem hatályos, nem publikált.** Az Owner 2026-12-22-én kérte. Ügyvédi átnézés és az Owner írásos jóváhagyása nélkül egyik szöveg sem kerülhet az oldalra.

| Szöveg | Magyar | Angol | Oldal |
|---|---|---|---|
| Általános szerződési feltételek | [aszf.hu.md](aszf.hu.md) | [terms.en.md](terms.en.md) | `/terms` |
| Adatkezelési tájékoztató | [adatkezeles.hu.md](adatkezeles.hu.md) | [privacy.en.md](privacy.en.md) | `/privacy` |
| Süti tájékoztató | [sutik.hu.md](sutik.hu.md) | [cookies.en.md](cookies.en.md) | `/cookie-policy` |
| Adatfeldolgozási megállapodás | [adatfeldolgozas.hu.md](adatfeldolgozas.hu.md) | [dpa.en.md](dpa.en.md) | `/dpa` |

A magyar szöveg az irányadó, az angol a fordítása. A döntéseket két lap kéri: [az ügyvédnek](ugyved-dontesi-lap.hu.md) és [a könyvelőnek](konyvelo-dontesi-lap.hu.md).

## Amit az Ownernek kell megadnia

Csak a nagybetűs `[…]` helyek üresek: név, székhely (postai cím), nyilvántartási szám és nyilvántartó, adószám, telefonszám, ügyfélszolgálati e-mail, a könyvelő neve és címe, a hatálybalépés napja.
A telefonszám kötelező (45/2014. Korm. r. 11. § (1) c)).

## Amit az Ownernek kell elintéznie

- **Hetzner:** az adatfeldolgozási szerződés nem jön létre magától, a Hetzner-fiókban kell megkötni.
- **RackForest:** megkérni vagy ellenőrizni az adatfeldolgozási szerződést.
- **Stripe:** beállítani, hogy a 30 napja sikertelen fizetésű előfizetést megszüntesse. Enélkül a mentések törlése sem indul el.
- **Nyilvántartás:** rövid adatkezelési nyilvántartás adatkezelőként és adatfeldolgozóként is (GDPR 30. cikk).

## Amit a szövegek ígérnek, de a szoftver még nem tud

A nyilvános vásárlás előtt rendezni kell. Addig a szövegek nem publikálhatók.

1. **Megőrzési idők** (`docs/DATA_RETENTION.md`): a technikai adatok (Stripe-értesítések, levelek adatai, hibás háttérfeladatok) törlése elkészült, de még nincs bekapcsolva. Hiányzik:
   - a rendszer saját adatbázis-mentéseinek törlése 12 hónap után (most csak a lejárat napját tároljuk),
   - a ki nem fizetett megrendelések törlése; ehhez a tájékoztatóba is be kell írni egy határidőt (javaslat: 90 nap),
   - a szerver naplóinak 30 napos törlése (a `logrotate` nincs telepítve),
   - a fiók lezárása és névtelenítése 90 nappal a szerződés vége után, úgy, hogy a szerződéses bizonyíték 5 évig megmaradjon.
2. **A mentések törlése a szerződés vége után** elkészült, de még nincs bekapcsolva. Az adatátadás e-mailes kérésre, kézzel történik.

Elkészült: visszaigazoló e-mail az elfogadott szövegekkel, az adatfeldolgozási megállapodás elfogadása, a kiemelt pontok a megrendelésnél, címsorok és táblázatok a jogi oldalakon (`docs/PUBLIC_PURCHASE.md`), sérülékenység-bejelentési eljárás (`docs/INCIDENT_RESPONSE.md` 8.1; az ENISA-felület elérését az Ownernek kell megkérnie).

## Egyéb megjegyzés

- A „Havi karbantartási jelentés”, az „Elsőbbségi támogatás” és a „Malware-eltávolítás” a Secure csomag része. Az Owner 2026-12-22-én úgy döntött, hogy ezeket kézzel teljesíti.
- A WooCommerce-csomagok két ellenőrzése „tervezett” megjelölésű. Az ÁSZF ezeket nem ígéri.
- Ha a sütik, a szolgáltatók, a mentések 30 napja vagy a műszaki követelmények változnak, a szövegeket is frissíteni kell. A süti lista 2026-12-22-i élő mérésből készült.
- A jogszabályok szövegét 2026-12-22-én olvastuk. Megnyitás előtt, ha hónapok teltek el, újra kell ellenőrizni.
