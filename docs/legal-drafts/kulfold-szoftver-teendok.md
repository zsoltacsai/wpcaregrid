# Külföldi értékesítés: szoftverteendők

**Állapot:** leírás, kód nem készült. A két döntési lapra épül ([könyvelő](kulfold-konyvelo-dontesi-lap.hu.md), [ügyvéd](kulfold-ugyved-dontesi-lap.hu.md)), és csak a jóváhagyásuk után építhető meg. Addig a `PRODUCTION_FOREIGN_SALES_ENABLED` kikapcsolva marad.

## Mi van ma

- Egyetlen kapcsoló engedi vagy tiltja az összes külföldi országot. Az országlista 44 elemű (`lang/*/countries.php`), országonkénti és vevőtípusonkénti szabály nincs.
- A vevő megadja, hogy magánszemély vagy cég. Az adószám nem kötelező szabad szöveg, titkosítva tároljuk, a megrendelésnél nem ellenőrizzük.
- A VIES-ellenőrzés kódja létezik (`app/Tax/Vat/`), de csak az Owner felületén, élesben zárva, és a megrendeléshez nincs kötve.
- Külföldi megrendelésnél az adókezelés `undetermined`. A számla kézzel készül.
- Bevételi határt semmi nem figyel.

## 1. lépés: a nyitás előtt kötelező

1. **Engedélyező országlista, vevőtípussal.** Szerveroldali beállítás: HU mindenkinek; a másik 26 EU-tagállam és CH csak cégnek; minden más zárva, XI (Észak-Írország) is. A megrendelési űrlap csak ezeket mutatja, a szerver a kérést is ellenőrzi. A külföldi magánszemély érthető üzenetet kap. A már meghívott vevőkre is érvényes.
2. **Vállalkozói nyilatkozat.** Külföldi cégnél külön jelölőnégyzet: a megrendelés gazdasági tevékenység céljára történik. Az elfogadás idejét megőrizzük.
3. **Azonosító kötelező.** EU-ból közösségi adószám, országhoz illő előtaggal (Görögországnál EL). Svájcból UID, formai ellenőrzéssel; a nyilvántartásban ember nézi meg a számla előtt.
4. **VIES a megrendeléskor.** A meglévő ellenőrző bekötése. Érvénytelen számnál nincs fizetés. **Ha a VIES nem elérhető, az nem „érvényes” és nem is „érvénytelen”:** a megrendelés nem megy tovább, a vevő később újra próbálhatja. Ha a tagállam nem ad vissza nevet vagy címet, ember dönt.
5. **VIES minden megújuláskor.** A terhelés után, a számla előtt új ellenőrzés. Ha a szám már nem érvényes, a számla megáll, és az Owner jelzést kap. A szolgáltatás ettől nem áll le.
6. **Bizonyíték tárolása.** Az ellenőrzés ideje, eredménye, a visszakapott név és cím (titkosítva), a lekérdezés azonosítója, a vevő által megadott ország. Megőrzés: 8 év, a számlával együtt. A jelenlegi `checkVat` hívás nem ad vissza lekérdezési azonosítót; meg kell nézni, hogy a VIES bővebb hívása használható-e.
7. **Adókezelés és számlaadatok az Ownernek.** Minden terheléshez rögzített érték: magyar alanyi adómentes / EU-s fordított adózás / területi hatályon kívül / kézi döntés. Mellette a számla szövege, a Számlázz.hu-kód és az összeg az eredeti pénznemben. A kézi számlázó ebből dolgozik.
8. **Különleges területek.** Kanári-szigetek, francia tengerentúli területek, Åland, Helgoland, Büsingen, Ceuta, Melilla, Livigno, Campione, Athosz: kézi döntés. Az irányítószám csak figyelmeztetésre jó. A pontos listát a megépítéskor kell összeállítani.
9. **Havi lista az A60-hoz.** Vevő közösségi adószáma, összeg az eredeti pénznemben és forintban, számla kelte. Export a könyvelőnek. A 20-i határidőre emlékeztető.
10. **Bevételfigyelés.** Országonként, vevőtípusonként és évenként, a számlákból, visszatérítéssel csökkentve. Két mutató: a magyar alanyi adómentes keret (2026: 20, 2027: 22, 2028: 24 millió Ft) és az EU-s magánszemélyek összesített 10 000 eurója (3 100 000 Ft). A mutató csak jelez, árat, adót vagy regisztrációt nem módosít.
11. **Szövegek.** ÁSZF, adatkezelési tájékoztató és adatfeldolgozási megállapodás 2. változata magyarul és angolul, a szokásos közzétételi úton. Velük együtt a megrendelési oldal pontjai (`lang/*/checkout.php`) és a kezdőlap érintett mondatai. Új változat csak új megrendelőhöz tartozik, a korábbi elfogadások maradnak.
12. **Két kapcsoló helyett egy, de pontosabb.** A jelenlegi kapcsoló maradjon a fő zár; a lista csak mellette érvényes. Alapállapot: zárva.

### Tesztek, amelyek ezt bizonyítják

- Zárt ország, külföldi magánszemély és kézzel átírt kérés elutasítása, a meghívott vevőnél is.
- VIES: érvényes, érvénytelen, nem elérhető, név nélküli válasz.
- Megújulás lejárt adószámmal: a számla áll, a szolgáltatás fut.
- Az 1. változatot elfogadó ügyfél elfogadása változatlan.
- Másik ügyfél ellenőrzési adata nem látható; adószám nem kerül naplóba.
- Végigvitt próbavásárlás a Stripe teszt módjában egy EU-s és egy svájci céggel.

## 2. lépés: csak új döntés után

| Kit nyitunk meg | Mi kell hozzá |
|---|---|
| EU-s magánszemély | a kártya kibocsátó országának lekérése a Stripe-tól és tárolása, ehhez új mondat az adatkezelési tájékoztatóban; eltérésnél kézi döntés; jelzés a 10 000 euró 60, 80 és 95%-ánál; OSS- vagy SME-adatok országonként, 10 éves megőrzéssel; országonkénti adókezelés; belépés nélküli német „felmondás” gomb; az érintett országok szövegei |
| Brit vállalkozás | döntés a képviselőről; brit cégazonosító vagy áfaszám ellenőrzése |
| Amerikai vállalkozás | SCC 4. modul elfogadása a megrendelésnél; államonkénti bevétel figyelése |

A 60, 80 és 95% a mi javaslatunk, nem jogszabály.

## Az alanyi adómentesség megszűnése (keretátlépés vagy Kft.)

Ez külön fejlesztés, és a váltás **előtt** kell elkészülnie:

- az EU-n belül nem maradhat lakóhely szerinti ár- vagy vevőkorlátozás ott, ahol az (EU) 2018/302 rendelet tiltja: egységes ár vagy szabadon választható árlista;
- áfás árak és számlák;
- az ÁSZF adómentességről szóló mondatainak új változata.

Az új árakról az Owner dönt. A szoftver árat nem számol és nem vált át.

## Nem szoftveres előfeltételek

Közösségi adószám, döntés és bejelentés az MNB-árfolyamról, a havi A60 és ’65 felelőse, próbaszámla mindhárom esetre, az ügyvéd és a könyvelő jóváhagyása, majd az Owner engedélye a nyitásra.
