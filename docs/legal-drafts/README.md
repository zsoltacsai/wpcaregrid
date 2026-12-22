# Jogi szövegek: VÁZLATOK ügyvédi átnézésre

**Állapot: vázlat, nem hatályos, nem publikált.** Az Owner 2026-12-22-én kérte a vázlatokat. Ügyvédi átnézés és az Owner írásos jóváhagyása nélkül
egyik szöveg sem kerülhet az oldalra. A `[…]` jelölésű részeket nem tudjuk, ezeket nem találtuk ki: az Owner vagy az ügyvéd tölti ki.

| Szöveg | Magyar | Angol | Oldal |
|---|---|---|---|
| Általános szerződési feltételek | [aszf.hu.md](aszf.hu.md) | [terms.en.md](terms.en.md) | `/terms` |
| Adatkezelési tájékoztató | [adatkezeles.hu.md](adatkezeles.hu.md) | [privacy.en.md](privacy.en.md) | `/privacy` |
| Süti tájékoztató | [sutik.hu.md](sutik.hu.md) | [cookies.en.md](cookies.en.md) | `/cookie-policy` |
| Adatfeldolgozási megállapodás | [adatfeldolgozas.hu.md](adatfeldolgozas.hu.md) | [dpa.en.md](dpa.en.md) | `/dpa` |

A magyar szöveg az irányadó, az angol a fordítása.

## Amit az Ownernek kell megadnia

Név vagy cégnév, székhely, nyilvántartási szám, adószám, telefonszám, ügyfélszolgálati e-mail, a szerver szolgáltatójának neve és címe, a megőrzési idők.

## Kérdések az ügyvédnek

1. A magánszemélyek is vásárolhatnak. Megfelelő-e így a 14 napos elállás / felmondás leírása, a megkezdett szolgáltatás arányos díja
   (45/2014. (II. 26.) Korm. rendelet 13., 19., 20., 22., 23., 26., 29. §) és a 2. melléklet szerinti nyilatkozatminta?
2. A megrendelés két lépésből áll: a mi oldalunkon az adatok és az ÁSZF elfogadása, majd a Stripe oldalán a fizetés. A mi gombunk felirata
   „Megrendelés fizetési kötelezettséggel”. Elég-e ez a 15. § (2) szerint, ha a fizetés gombja a Stripe oldalán van?
3. Az online elállási űrlap (22. § (1a)–(1c)) elkészült: `/withdrawal`, bejelentkezés nélkül is használható. Megfelel-e a szövege, és a megrendelésnél a
   14 napon belüli kezdést kérő jelölőnégyzet szövege? Vissza kell-e igazolni ezt a kérést külön, tartós adathordozón?
4. Üzleti ügyfeleknél megtartható-e a felelősségi korlát (ÁSZF 11. pont), és mi legyen az összege? A Ptk. szerint mi nem zárható ki?
5. Külföldi fogyasztónál melyik jog és milyen kiegészítő tájékoztatás kell? A külföldi értékesítés addig zárva marad.
6. Megőrzési idők: lemondott fiók, mentések, naplók. A `[…]` helyekre javaslatot kérünk.
7. Az adattovábbítás alapja a nem uniós hátterű szolgáltatóknál (Stripe, Resend, Cloudflare, Better Stack, Healthchecks.io).
8. Egyéni vállalkozásról későbbi Kft.-re átadható-e a szerződés a 13. pont szerint új elfogadás nélkül?
9. Szükséges-e az adatfeldolgozási megállapodást minden vevővel elfogadtatni? Magánszemély vevőnél is?
10. Kell-e adatvédelmi hatásvizsgálat a teljes weboldal-mentések miatt?

## Eltérések, amelyeket a nyitás előtt rendezni kell

- A „Havi karbantartási jelentés”, az „Elsőbbségi támogatás” és a „Malware-eltávolítás” a Secure csomag része az árlistán. Az Owner 2026-12-22-én úgy döntött, hogy
  ezeket kézzel teljesíti. A malware-eltávolítás automatikus része ki van kapcsolva.
- **A mentések törlése a szerződés vége után elkészült, de még nincs bekapcsolva.** Az ÁSZF 10. pontja és az adatfeldolgozási megállapodás 2. pontja ezt ígéri; a nyilvános
  vásárlás csak bekapcsolt törléssel nyitható meg. A rendszer legalább 30 napig őrzi a mentéseket. Ha az ügyvéd rövidebb időt ír a `[30]` helyére, a kódot is módosítani kell.
- A WooCommerce-csomagok két ellenőrzése „tervezett” megjelölésű. Az ÁSZF ezeket nem ígéri.
- Ha a cookie-k vagy a szolgáltatók változnak, a szövegeket is frissíteni kell. A süti lista 2026-12-22-i élő mérésből készült.
