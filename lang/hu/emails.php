<?php

return [
    'greeting' => 'Kedves :name!',
    'signature' => 'WP CareGrid',
    'support' => 'Kérdése van? Válaszoljon erre az e-mailre.',
    'password_reset' => [
        'subject' => 'Jelszó-visszaállítási kérelem',
        'greeting' => 'Kedves Felhasználó!',
        'intro' => 'Jelszó-visszaállítási kérelmet kaptunk a fiókjához.',
        'action' => 'Jelszó visszaállítása',
        'expiry' => 'Ez a hivatkozás :count perc múlva lejár.',
        'ignore' => 'Ha nem Ön kérte a jelszó visszaállítását, nincs további teendője.',
    ],
    'activation' => [
        'subject' => 'Aktiválja WP CareGrid-fiókját',
        'intro' => 'Köszönjük a megrendelését. A fizetését megerősítettük.',
        'body' => 'Állítson be jelszót a fiókja aktiválásához. A fiókjában követheti az előfizetését, és csatlakoztathatja a weboldalát.',
        'action' => 'Jelszó beállítása',
        'expiry' => 'Ez a hivatkozás 7 napig érvényes. Ha lejárt, a belépési oldalon az e-mail-címével kérhet új jelszó-visszaállító hivatkozást.',
        'ignore' => 'Ha nem Ön adta le a megrendelést, hagyja figyelmen kívül ezt az e-mailt.',
    ],
    'welcome' => [
        'subject' => 'Üdvözöljük a WP CareGridben',
        'intro' => 'A fiókja aktív.',
        'body' => 'Következő lépésként adja hozzá a weboldalát, hogy elindíthassuk az első ellenőrzést.',
        'action' => 'Ugrás a fiókjához',
    ],
    'payment_confirmation' => [
        'subject' => 'A fizetést megkaptuk',
        'intro' => 'Megkaptuk a(z) :plan csomaghoz tartozó :amount összeget.',
        'body' => 'A számlát külön e-mailben küldjük.',
        'action' => 'Előfizetés megtekintése',
    ],
    'payment_failed' => [
        'subject' => 'A fizetés nem sikerült',
        'intro' => 'A(z) :plan csomaghoz tartozó :amount összeget nem tudtuk levonni.',
        'body' => 'A Stripe megpróbálja újra levonni az összeget. A szolgáltatás megszakadásának elkerüléséhez ellenőrizze, hogy érvényes-e a fizetési módja.',
        'action' => 'Előfizetés megtekintése',
    ],
    'backup_exhausted' => [
        'subject' => 'Az ütemezett mentés nem fejeződött be',
        'intro' => '{1} A(z) :host ütemezett mentése :attempts próbálkozás után sem fejeződött be.|[2,*] A(z) :host ütemezett mentése :attempts próbálkozás után sem fejeződött be.',
        'period' => 'Mentési időszak: :period (UTC).',
        'body' => 'Erre az időszakra nincs ellenőrzött mentés. A következő mentési időszakban új próbálkozás indul. A mentéseit és azok állapotát a fiókjában találja.',
        'action' => 'Mentések megtekintése',
    ],

    'backup_exhausted_owner' => [
        'subject' => 'Scheduled backup retries used up',
        'intro' => '{1} The scheduled backup of :host used up its :attempts attempt without a verified backup.|[2,*] The scheduled backup of :host used up its :attempts attempts without a verified backup.',
        'detail' => 'Website :uuid, period :period (UTC).',
        'action' => 'Open website',
    ],

    'eu_sales_list_due' => [
        'subject' => 'Uniós értékesítések listája az A60-hoz: :month',
        'intro' => 'A(z) :month havi fordított adózású számlák listáján :count számla van. Az A60 nyilatkozat és az áfabevallás határideje e hónap 20-a. Küldje el a listát a könyvelőnek.',
        'missing' => 'Uniós fizetés rögzített számla nélkül: :count. Ezek hiányozhatnak a listáról.',
        'action' => 'Lista megnyitása',
    ],
    'owner_payment_received' => [
        'subject' => 'Fizetés érkezett: számlát kell kiállítani',
        'intro' => 'A Stripe megerősítette a fizetést: :amount, csomag: :plan.',
        'invoice' => 'A számlákat egyelőre kézzel állítjuk ki. Állítsa ki a fizetés számláját a Vendolumban.',
        'detail' => 'Stripe-számla: :invoice.',
        'decision' => 'Még ne állítsa ki a számlát. Előbb döntés kell:',
        'checking' => 'Még ne állítsa ki a számlát. Az adószám ellenőrzése újra fut, az eredmény az oldalon látszik.',
        'text_other' => 'A számlára kerülő szöveg: ahogy a könyvelő mondta.',
        'text' => 'A számla szövege: :text. Áfakód: :code.',
        'action_invoice' => 'Számlaadatok megnyitása',
        'action' => 'Ügyfél megnyitása',
    ],

    'termination_receipt' => [
        'subject' => 'Megkaptuk a felmondását',
        'intro' => 'Visszaigazoljuk, hogy megkaptuk a szerződése felmondását.',
        'next' => 'Ha fent nem szerepel a megszűnés pontos napja, külön e-mailben megírjuk. A szerződés megszűnése utáni időre nem kell díjat fizetnie. Ha nem Ön küldte ezt a felmondást, válaszoljon erre az e-mailre.',
    ],

    'termination_received_owner' => [
        'matched' => 'A cím egy ügyfélé.',
        'not_matched' => 'A cím egyik ügyfélhez sem tartozik.',
        'subject' => 'Szerződésfelmondás érkezett: a következő terhelés előtt intézni kell',
        'intro' => 'Valaki a nyilvános űrlapon felmondott egy szerződést. A felmondás a beérkezés időpontjától számít. Állítsa be, hogy az előfizetés az alábbi napon megszűnjön, mielőtt a Stripe a következő időszakot megterheli.',
        'next' => 'A küldő kiléte nem igazolt: előbb vesse össze az adatokat a rendeléssel, és kétség esetén kérdezzen rá az ügyfél ismert címén. Ha nincs pontos nap, keresse meg a szerződést, és a napot az ügyfélnél nyilvántartott címre írja meg, az űrlapba beírt más címre soha. Automatikus lemondás vagy visszatérítés nem történt.',
    ],

    'withdrawal_receipt' => [
        'subject' => 'Megkaptuk az elállási nyilatkozatát',
        'intro' => 'Visszaigazoljuk, hogy megkaptuk a szerződéstől való elállásról szóló nyilatkozatát.',
        'next' => 'Átnézzük, és e-mailben válaszolunk. Ha nem Ön küldte ezt a nyilatkozatot, válaszoljon erre az e-mailre.',
    ],

    'withdrawal_received_owner' => [
        'subject' => 'Elállási nyilatkozat érkezett: 14 napon belül intézni kell',
        'intro' => 'Egy fogyasztó elállási nyilatkozatot küldött a weboldalon. Ellenőrizze a rendelést, mondja le az előfizetést, és a beérkezéstől számított 14 napon belül térítse vissza a visszajáró összeget.',
        'next' => 'A küldő kiléte nem igazolt: visszatérítés előtt vesse össze az adatokat a rendeléssel. Automatikus lemondás vagy visszatérítés nem történt.',
    ],

    'order_confirmation' => [
        'subject' => 'A megrendelés visszaigazolása',
        'intro' => 'Megkaptuk a megrendelését, a szerződés létrejött. Kérjük, őrizze meg ezt az e-mailt.',
        'order' => 'Megrendelés azonosítója', 'ordered_at' => 'Megrendelés ideje', 'concluded_at' => 'Szerződéskötés ideje', 'buyer' => 'Megrendelő',
        'plan' => 'Csomag', 'website' => 'Weboldal', 'price' => 'Díj', 'coupon' => 'Kupon',
        'coupon_once' => 'az első fizetési időszakra', 'coupon_forever' => 'minden fizetési időszakra', 'coupon_repeating' => ':count hónapig',
        'renewal' => 'Az előfizetés automatikusan megújul, amíg le nem mondja. A fiókjában bármikor lemondhatja.',
        'cancel_online' => 'Bejelentkezés nélkül is felmondhatja:',
        'early_start' => 'Az Ön kérése a korai kezdésre',
        'withdrawal' => 'Elállás és felmondás',
        'withdrawal_text' => 'Ha magánszemélyként rendelt, a szerződéskötéstől számított 14 napon belül indokolás nélkül elállhat a szerződéstől, illetve felmondhatja. A részletek a lenti szerződésben vannak.',
        'withdrawal_online' => 'Online itt teheti meg:',
        'withdrawal_reply' => 'Ehhez elég erre az e-mailre válaszolnia.',
        'documents' => 'Alább megtalálja az elfogadott dokumentumok teljes szövegét.',
    ],
    'subscription_activated' => [
        'subject' => 'Az előfizetése aktív',
        'intro' => 'A(z) :plan előfizetése aktív.',
        'body' => 'Kezdje meg a beállítást azzal, hogy hozzáadja weboldalát a fiókjában.',
        'action' => 'Weboldal hozzáadása',
    ],
    'subscription_canceled' => [
        'subject' => 'Az előfizetését lemondtuk',
        'intro' => 'A(z) :plan előfizetése megszűnt.',
        'body' => 'Az ehhez a csomaghoz tartozó weboldal karbantartása leállt. Ha nem ezt szerette volna, válaszoljon erre az e-mailre.',
        'action' => 'Előfizetés megtekintése',
    ],
    'lifecycle' => [
        'action' => 'Számlázás megtekintése',
        'cancellation_scheduled' => ['subject' => 'Az előfizetés lemondása ütemezve', 'body' => 'A(z) :plan előfizetése a kifizetett időszak végéig aktív marad, utána lezárul.'],
        'subscription_reactivated' => ['subject' => 'Az előfizetés újra aktiválva', 'body' => 'A(z) :plan előfizetés aktívan tartására vonatkozó kérését megerősítettük.'],
        'upgrade_completed' => ['subject' => 'A csomagváltás megerősítve', 'body' => 'A(z) :plan csomagváltást a sikeres fizetés után megerősítettük.'],
        'upgrade_payment_failed' => ['subject' => 'A csomagváltás nem lépett életbe', 'body' => 'A csomagváltás díját nem sikerült levonni, ezért a váltás nem lépett életbe. A jelenlegi :plan csomagja változatlanul aktív. A váltást a fiókjában újra kérheti.'],
        'downgrade_scheduled' => ['subject' => 'A csomagváltás ütemezve', 'body' => 'A(z) :plan (:interval) csomagváltás a következő megújuláskor lép életbe. Addig a jelenlegi hozzáférése marad érvényben.'],
        'payment_recovered' => ['subject' => 'A fizetési probléma megoldódott', 'body' => 'A(z) :plan előfizetés fizetését megerősítettük, a szolgáltatáshoz való hozzáférés aktív.'],
        'grace_started' => ['subject' => 'Teendő az előfizetés fizetésével kapcsolatban', 'body' => 'A(z) :plan díját nem tudtuk levonni. A türelmi időszak alatt a fiókja továbbra is elérhető.'],
        'grace_reminder' => ['subject' => 'Emlékeztető: teendő az előfizetés fizetésével kapcsolatban', 'body' => 'Kérjük, a türelmi időszak vége előtt frissítse a(z) :plan fizetési módját.'],
        'invoice_available' => ['subject' => 'A számlája elérhető', 'body' => 'A(z) :plan számlázási bizonylata elérhető a fiókjában.'],
        'billing_action_required' => ['subject' => 'Teendő szükséges a számlázással kapcsolatban', 'body' => 'Kérjük, tekintse át a(z) :plan számlázási adatait a fiókjában.'],
    ],
    'billing_intervals' => ['monthly' => 'havi', 'annual' => 'éves'],
];
