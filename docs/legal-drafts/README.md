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

1. **Megrendelés visszaigazolása e-mailben** a csomaggal, a díjjal, az elfogadott szerződés szövegével, az elállási tájékoztatóval és a korai kezdés kérésével (45/2014. 18. §; Ekertv. 6. § (2)). A mostani levelek rövidek, ezt nem tartalmazzák.
2. **Az adatfeldolgozási megállapodás elfogadása** a megrendelésnél, az ÁSZF-fel együtt rögzítve. Most csak az ÁSZF elfogadását tároljuk.
3. **A megrendelés szövege:** hozzájárulás az elektronikus számlához, automatikus megújulás, felelősségi korlát és átruházás kiemelése.
4. **A jogi oldalak megjelenítése:** a tisztító szűrő (`App\Content\HtmlSanitizer`) csak bekezdést, listát, kiemelést és linket enged át. A címsorok és a táblázatok elvesznének.
5. **Megőrzési idők:** az automatikus törlés a mentéseken kívül nincs bekapcsolva. Vagy elkészül, vagy havi kézi feladat lesz. A fiók névtelenítése előtt meg kell oldani, hogy a szerződéses bizonyíték 5 évig megmaradjon.
   Ellenőrizni kell az éles naplók valódi megőrzési idejét is (legfeljebb 30 nap).
6. **A mentések törlése a szerződés vége után** elkészült, de még nincs bekapcsolva. Az adatátadás e-mailes kérésre, kézzel történik.
7. **Sérülékenység-bejelentési eljárás** a Connectorhoz (24 óra, 72 óra, 14 nap; (EU) 2024/2847 rendelet 14. cikk). Ez a vásárlás megnyitásától függetlenül 2026. szeptember 11. óta esedékes lehet.

## Egyéb megjegyzés

- A „Havi karbantartási jelentés”, az „Elsőbbségi támogatás” és a „Malware-eltávolítás” a Secure csomag része. Az Owner 2026-12-22-én úgy döntött, hogy ezeket kézzel teljesíti.
- A WooCommerce-csomagok két ellenőrzése „tervezett” megjelölésű. Az ÁSZF ezeket nem ígéri.
- Ha a sütik, a szolgáltatók, a mentések 30 napja vagy a műszaki követelmények változnak, a szövegeket is frissíteni kell. A süti lista 2026-12-22-i élő mérésből készült.
- A jogszabályok szövegét 2026-12-22-én olvastuk. Megnyitás előtt, ha hónapok teltek el, újra kell ellenőrizni.
