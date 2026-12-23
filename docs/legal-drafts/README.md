# Jogi szövegek: tervezetek jóváhagyásra

**Állapot: kitöltve közzétéve 2026-12-23-án, 1. változat, magyarul és angolul.** Az ügyvéd és az Owner jóváhagyta. Ezek a fájlok a kitöltetlen minták: az Owner adatai a nyilvános tárolóba nem kerülhetnek. Változtatni csak új változattal lehet, mindkét nyelven, ügyvédi átnézés és az Owner jóváhagyása után.

| Szöveg | Magyar | Angol | Oldal |
|---|---|---|---|
| Általános szerződési feltételek | [aszf.hu.md](aszf.hu.md) | [terms.en.md](terms.en.md) | `/terms` |
| Adatkezelési tájékoztató | [adatkezeles.hu.md](adatkezeles.hu.md) | [privacy.en.md](privacy.en.md) | `/privacy` |
| Süti tájékoztató | [sutik.hu.md](sutik.hu.md) | [cookies.en.md](cookies.en.md) | `/cookie-policy` |
| Adatfeldolgozási megállapodás | [adatfeldolgozas.hu.md](adatfeldolgozas.hu.md) | [dpa.en.md](dpa.en.md) | `/dpa` |

A magyar szöveg az irányadó, az angol a fordítása. A döntéseket két lap kéri: [az ügyvédnek](ugyved-dontesi-lap.hu.md) és [a könyvelőnek](konyvelo-dontesi-lap.hu.md).

## Külföldi értékesítés (2026-12-23, jóváhagyásra vár)

A közzétett 1. változat csak magyar számlázási címről szól. A nyitáshoz 2. változat kell, a kész szövege az ügyvédi lapon van.

- [Döntési lap a könyvelőnek](kulfold-konyvelo-dontesi-lap.hu.md)
- [Döntési lap az ügyvédnek](kulfold-ugyved-dontesi-lap.hu.md), benne az új mondatok magyarul és angolul
- [Szoftverteendők](kulfold-szoftver-teendok.md), kód még nem készült

## Amit az Ownernek kell megadnia

Csak a nagybetűs `[…]` helyek üresek: név, székhely (postai cím), nyilvántartási szám és nyilvántartó, adószám, telefonszám, ügyfélszolgálati e-mail, a hatálybalépés napja.
A telefonszám kötelező (45/2014. Korm. r. 11. § (1) c)).

## Amit az Ownernek kellett elintéznie

A Hetzner, a RackForest és a Stripe pont kész (Owner, 2026-12-23).

- **Hetzner:** az adatfeldolgozási szerződés nem jön létre magától, a Hetzner-fiókban kell megkötni.
- **RackForest:** megkérni vagy ellenőrizni az adatfeldolgozási szerződést.
- **Stripe:** beállítani, hogy a 30 napja sikertelen fizetésű előfizetést megszüntesse. Enélkül a mentések törlése sem indul el.
- **Nyilvántartás:** rövid adatkezelési nyilvántartás adatkezelőként és adatfeldolgozóként is (GDPR 30. cikk).

## Amit a szövegek ígérnek

A megőrzési idők, a fiókok lezárása és a mentések szerződés utáni törlése 2026-12-23 óta be van kapcsolva az éles rendszeren (`docs/DATA_RETENTION.md`). Kikapcsolni csak a szövegek módosításával együtt lehet. Az adatátadás e-mailes kérésre, kézzel történik.

Elkészült: visszaigazoló e-mail az elfogadott szövegekkel, az adatfeldolgozási megállapodás elfogadása, a kiemelt pontok a megrendelésnél, címsorok és táblázatok a jogi oldalakon (`docs/PUBLIC_PURCHASE.md`), sérülékenység-bejelentési eljárás (`docs/INCIDENT_RESPONSE.md` 8.1; az ENISA-felület elérését az Ownernek kell megkérnie).

## Egyéb megjegyzés

- **A könyvelő és az ügyvéd neve, címe és más adata nem kerülhet az oldalra** (Owner, 2026-12-23). A tájékoztató a könyvelőt címzettként, kategóriával említi (GDPR 13. cikk (1) e)), név nélkül. Ha egy érintett a saját adatairól kér tájékoztatást, a nevet neki meg kell adni (GDPR 15. cikk (1) c)). Ezt a sort az ügyvéd 2026-12-23-án rendben találta.
- A „Havi karbantartási jelentés”, az „Elsőbbségi támogatás” és a „Malware-eltávolítás” a Secure csomag része. Az Owner 2026-12-22-én úgy döntött, hogy ezeket kézzel teljesíti.
- A WooCommerce-csomagok két ellenőrzése „tervezett” megjelölésű. Az ÁSZF ezeket nem ígéri.
- Ha a sütik, a szolgáltatók, a mentések 30 napja vagy a műszaki követelmények változnak, a szövegeket is frissíteni kell. A süti lista 2026-12-22-i élő mérésből készült.
- A jogszabályok szövegét 2026-12-22-én olvastuk. Megnyitás előtt, ha hónapok teltek el, újra kell ellenőrizni.
