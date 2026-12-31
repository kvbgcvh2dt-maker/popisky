# Popisky – automatikus képaláírások személyfelismeréssel

© 2026 Lukáš Kaboň · **info@lukaskabon.cz** – hibák, ötletek és kérdések ide (az alkalmazásban: *Beállítások → Névjegy → E-mail írása*; a programverzió automatikusan bekerül).

Más nyelveken: `NAVOD.md` (čeština), `NAVOD_EN.md` (English), `NAVOD_SK.md` (slovensky).

A program a Maceden megkeresi a fotókon (JPEG) az embereket, felismeri őket **arc** vagy **mezszám** alapján, és a nevüket beírja az előkészített képaláírásba. A képaláírást, a neveket (IPTC *Person Shown*), a kulcsszavakat és más adatokat közvetlenül a fájlba írja, így a Photo Mechanic azonnal látja őket.

**Mi marad nálad és mi megosztott**

- A felismerés a Maceden fut. **A fotók és feliratuk sehová nem kerülnek.**
- Ha bekapcsolod a **megosztást a kollégákkal**, a **személyek adatbázisa** egy privát GitHub-tárolóba kerül: nevek, csoport, párt és tisztség, kis arckivágások, tanult arcok és csapatkeretek. Így a kollégák ugyanazokat az embereket ismerik fel. Kiválasztott személyeket kizárhatsz a megosztásból (10. fejezet).
- A program még a **frissítések** miatt csatlakozik az internethez (csak aláírt csomagokat tölt le a GitHubról).

---

## Mit tud a program – áttekintés

| Mit | Hol | Fejezet |
|---|---|---|
| Felismeri az embereket **arc**, sportolóknál a **mez száma és a vezetéknév** alapján | automatikusan | 6 |
| A képaláírásba beírja a **neveket balról jobbra**, a dátumot, várost, tisztséget, pártot vagy klubot | Képaláírás szerkesztése | 5 |
| A feliratot, a neveket (*Person Shown*), kulcsszavakat és ügynökségi mezőket **közvetlenül a JPEG-be** írja – a Photo Mechanic azonnal látja | Fotók feliratozása | 6 |
| **Figyeli a mappát** – a fotózás közben exportált képeket magától feliratozza | Fotók feliratozása | 6 |
| A bizonytalan fotók **ellenőrzése**: kattintás az arcra, a fotóra (háttal álló), Enter / Esc / → billentyűk | Ellenőrzés | 7 |
| **Új személy közvetlenül a fotóról** – írd be a nevet, Enter; az Adatbázisban narancssárgán *ÚJ*, amíg ki nem egészíted | Ellenőrzés, Adatbázis | 7, 4 |
| **Tanul** minden javításból, felajánlja az ismétlődő ismeretlen arcokat és a Photo Mechanicben tett javításokat | Tanulás | 8 |
| Személyek, **sportágak** (csapat és egyéni), klubok és csapatok, csoportok és pártok adatbázisa; duplikátumok **összevonása** | Adatbázis | 4 |
| Photo Mechanic **Code Replacements** – import, export, nevek a feliratban pontosan a kódok szerint | Adatbázis → Klubok és csapatok | 9 |
| **Keret jegyzőkönyvből** – a jegyzőkönyv fotójából vagy PDF-jéből kódokat és kereteket készít | Keret jegyzőkönyvből | 9 |
| Az **adatbázis megosztása** a kollégákkal privát GitHubon, mentések | Adatbázis → Megosztás | 10 |
| Kezelők: javítások mindenkinek, statisztika, kezelés iPhone-ról | Kezelés | 11 |
| **Hiba bejelentése** a kezelőnek egy kattintással, **automatikus frissítések** | Beállítások | 11, 12 |
| Négy programnyelv (CZ / SK / EN / HU) és külön a feliratok nyelve | bal lent, Beállítások | 2, 4 |

**Leggyorsabb kezdés:** menj végig a bemutatón (magától megnyílik, egyébként **?** bal lent) → a *Képaláírás szerkesztése* oldalon válassz mintát és mentsd → a *Fotók feliratozása* oldalon válaszd ki a mappát és kattints a *Betöltés és felismerés* gombra → az *Ellenőrzésben* add meg, akit a program nem ismert fel → *Feliratok beírása*.

---

## 1. Telepítés (egyszer)

1. Csomagold ki a ZIP-et, pl. a Dokumentumok mappába. A `Popisky` mappát utána ne helyezd át (ha mégis, futtasd újra a telepítést).
2. Nyisd meg a **Terminál** alkalmazást (Spotlight → „Terminál“), és írd be: `bash ` (szóközzel a végén).
3. Húzd az **Instalace.command** fájlt a Terminál ablakába, és nyomj Entert.
4. A telepítés néhány percig tart. Letölti a Pythont, a könyvtárakat és az exiftoolt (ellenőrzi az ellenőrzőösszegét), és létrehozza a **Popisky.app** alkalmazást. A végén a Terminál ablak magától bezárul.

Ezután a Popisky.app-ot dupla kattintással indítsd (Terminál ablak nélkül fut), és áthúzhatod a Dockba. Követelmények: macOS 12 vagy újabb, internet a telepítéskor. M1 vagy újabb chipes Macen gyorsabb.

Első indításkor megjelenik a **bemutató**: mit tud a program, a saját adataid (név, copyright, forrás), adatbázis, képaláírások, sport és keretek, feliratozás, Ellenőrzés és megosztás. A végén elindíthatod a **körbevezetést**, amely közvetlenül az alkalmazásban mutatja meg a gombokat (→ / ← előre és vissza, Esc vége). Mindkettőt bármikor újraindíthatod a bal alsó **?** gombbal vagy a *Beállítások → Kalauz* részben.

---

## 2. Ablak és kezelés

- Az **ablak** először a képernyő kb. 90 %-án nyílik meg. Ha átméretezed vagy áthelyezed, a program megjegyzi.
- A **dobozok** minden oldalon **összecsukhatók** (▾ a doboz jobb felső sarkában) vagy **áthúzhatók** (fogantyú ⋮⋮). Az elrendezést a program megjegyzi.
- **Nyelv** bal lent: **CZ / SK / EN / HU**.
- **Megjelenés** – világos ☀, rendszer ◐ vagy sötét ☾ – bal lent a nyelv alatt.
- Bal lent látod a program állapotát és a megosztás állapotát (ha be van kapcsolva): szinkronizálás közben forog a **⟳ Szinkronizálás…**, utána zöld **✓ Épp most szinkronizálva** jelenik meg, majd **Szinkronizálva … ezelőtt**. Kattintással azonnal szinkronizálhatsz.
- **Pöttyök az oldalsávban:** az *Ellenőrzésnél* = ellenőrizendő fotók, az *Adatbázisnál* = kiegészítendő új személyek, a *Beállításoknál* = kész frissítés.
- *Beállítások → Program*: **Alkalmazás újraindítása** és **Alapbeállítások** (visszaállítja a felismerési küszöböket, a megjelenítést, az ablakméretet és a dobozok elrendezését; az adataid, az adatbázis, a képaláírások és a megosztás megmaradnak).

---

## 3. Mappák

```
Popisky/
├── Popisky.app          ← az alkalmazás (a telepítés hozza létre)
├── akce/                ← mentett képaláírások (szöveg, névformátum, csapatok, fotóadatok)
├── databaze/
│   ├── tvare/           ← személyek referenciafotói (Csoport/Név/fotók.jpg)
│   ├── soupisky/        ← csapatkeretek (Klub.csv: szám;név)
│   └── naucene/         ← amit a program a javításaidból tanult (ne töröld)
├── vstup/               ← alapértelmezett mappa a feliratozandó fotókkal (választhatsz mást)
├── hotovo/              ← minden futás áttekintése (_prehled.csv), vagy a fotók másolatai
├── Zálohy/              ← adatbázis-mentések
├── Ke smazání/          ← az Ellenőrzésben törlésre jelölt fotók
├── export/              ← exportok a Photo Mechanichez és adatbázisfájlok megosztáshoz
├── program/             ← maga a program (frissítéskor egészében cserélődik)
└── nastaveni.txt        ← haladó beállítások (érzékenység)
```

Ne töröld a rejtett `.prostredi` (Python), `.nastroje` (exiftool) és `.aktualizace` (programállapot) mappákat.

**Hová ír:** alapból a program **közvetlenül a JPEG-jeidbe** ír, mint a Photo Mechanic – nem készülnek másolatok. Csak a metaadatok változnak, a kép nem. Ha kikapcsolod a *Közvetlen írás a fotókba* kapcsolót, a feliratozott másolatok a `hotovo/<képaláírás neve>/` mappába kerülnek.

---

## 4. Adatbázis: személyek, sportágak, klubok, csoportok és pártok

A **személyek** **arcgalériában** jelennek meg (fotó, tisztség, klub, mezszám, méret; címke: fotók száma vagy **nincs fotó**). Bal oldalt gyorsszűrők, **csoportok és sportágak** számokkal és **az adatbázis mérete**. **Rács / Táblázat** kapcsoló. A **klubok** kártyák **Arc alapján felismer X / Y** sávval; átnevezés, összevonás, törlés a **⋯** alatt.

**Hogyan kapcsolódik össze**

- Mindenki egy **csoportba** tartozik. A csoport vagy **sportág** (Jégkorong, Tenisz…), vagy más csoport (Politikusok, Riport). A csoportokból tudja a felirat, kiket várjon a képeken.
- A **csapatsportnak** (jégkorong, labdarúgás, röplabda, parajégkorong) **klubjai és csapatai** vannak kerettel: mezszámok, Photo Mechanic kódok. A játékosnak klubja és száma van.
- Az **egyéni sportágnak** (tenisz, atlétika, úszás) nem kell más – elég a név és a fotók. Klubot megadhatsz, szám nem kell.
- Minden klub **egy sportághoz** tartozik. Ha egy személynek klubot választasz, a csoport (sportág) magától kitöltődik.

| Sportág | Típus | Klub | Mezszám |
|---|---|---|---|
| Jégkorong, Labdarúgás, Röplabda, Parajégkorong | csapat | igen, kerettel | igen |
| Tenisz, Atlétika, Úszás | egyéni | nem kötelező | nem kell |
| Politikusok, Riport | egyéb | – | – |

Az **Adatbázis** résznek fülei vannak:

- **Személyek:** *+ Személy hozzáadása* (név, csoport, klub és mezszám, párt, tisztség és 3–10 arcfotó). Egy sorra kattintva szerkesztheted – átnevezés, más csoport vagy **átigazolás másik klubba**. Több embert kijelölve egyszerre szerkeszthetsz vagy törölhetsz. Ha új személyt adsz hozzá, és már van hasonló (ékezet nélkül, fordított sorrendben, elírással), a program rákérdez: **„Hasonló személy már van az adatbázisban“**. A táblázat fölött a **személyek száma** (saját / kollégáktól) és **Saját / Kollégáktól** szűrő. Nagy adatbázisnál 200 soronként jelenik meg (*Továbbiak*), a keresés és a *Mind kijelölése* azonban a teljes adatbázison működik. Oszlopnévre kattintva rendezhetsz; a **Méret** oszlop a lemezhelyet mutatja. A *Kijelöltek szerkesztése* egy személynél megnyitja az adatait, többnél előre kitölti a közös értékeket; tömeges szerkesztés után a **Kész ✓** gombbal szünteted meg a kijelölést. A **✕ Szűrők törlése** egy kattintással visszaállítja a szűrőket. Kereshetsz név és Photo Mechanic kód (`V12`) szerint is.
  - **Mely fotókból tanul:** a személy ablakában az *Arcfotók* (alapfotók) alatt a **Tanult a feliratozott fotókból** rész látható – a program által mentett arckivágások (zöld) és a tévedések, amelyeket már nem követ el (piros). Ha mást tanult meg, az ✕ elfelejti.
  - Ugyanaz a személy két csoportban induláskor egy mappába egyesül.
- **Kiegészítendő új személyek:** akit az Ellenőrzésben adsz hozzá, az a lista **tetején narancssárgán, ÚJ · pótold jelöléssel** áll (rámutatva látod, mikor, melyik képaláírásnál és melyik fotón jött létre). A táblázat fölött egy sor mutatja az új személyek számát, *Csak az újak* és *Mind rendben* gombbal; a szűrőben *Új – kiegészítendő*. Kattints a sorra, add meg a klubot, számot vagy tisztséget és mentsd – a jelölés eltűnik. Ha nincs mit kiegészíteni, elég a név melletti **✓**. A jelölés csak nálad látszik, nem megosztott.
- **Átigazolás (2.8.4):** a játékos ablakában az *Átigazolás…* gomb a Klub mező mellett; több játékosnál jelöld ki őket a listában, és az alsó sávban *Átigazolás…*. Válaszd ki az új klubot; a mezszám előre kitöltve – ha az új klubban már valakié, azonnal látod a legközelebbi szabad számokkal együtt (üres = mezszám nélkül, pl. edző). Mellette az új Photo Mechanic-kód (=V49= → =H9=). Az *Átigazolás* után az alsó sávban *Visszavonás* (a régi mezszámot is visszaállítja). Az átigazolás a kollégákhoz is eljut; ha az új klub más sportág, a játékos annak a csoportjába kerül.
- **Photo Mechanic-kódok (2.8.4):** a játékos kódja mindig a klub rövidítése + a keretben szereplő mezszám. Új mezszám, javított név vagy új klubrövidítés azonnal megjelenik a PM-exportban és az *export/Code replacements* fájlokban – az edzőknél is. Meglévő klubba importált PM CR fájl kiegészíti a játékosokat és nem töröl semmit; az ékezet nélküli neveket párosítja az adatbázisban lévőkkel, a klub rövidítését megtartja. **(2.8.5)** Az esemény minden csapatánál van egy **CR** mező a klub betűjével – ott helyben módosíthatod; a klubra mindenhol érvényes (minden esemény, PM-fájlok, kollégák). Csak betűk (max. 6); az üres mező törli. Az **Egyedi betűk kiosztása…** gomb (Adatbázis → Klubok) minden klubnak egy, sportágon belül egyedi betűt javasol.
- **Több ember a képen:** ha a hozzáadott fotón több arc van, a program egymás mellett mutatja őket. Kattints a helyesre (zöld – *Megtart*, a többi piros), és erősítsd meg: **A kiválasztott arc megtartása**. Ha az egész fotó rossz: **Az egész fotó törlése**. Az ✕ és a törlés azonnal töröl (az adatbázis kukájába). A többi arcot az adatbázisbeli másolatból kivágja és letakarja (az eredeti fotód nem változik). A már mentett, több arcot tartalmazó fotókon sárga **2× arc** címke van – kattintással választhatsz. A választás után a program **a kép többi arcát** is felajánlja – írd be a nevet, és új személy jön létre (vagy a fotó a már meglévő személyhez kerül). Név nélkül az arc nem kerül felhasználásra.
- **Klubok és csapatok:** *+ Új klub / csapat* (név és sportág), átnevezés, törlés, játékoskeret, Photo Mechanic code replacements import és export (9. fejezet). A **Sportág** oszlopban választod ki, melyik sportághoz tartozik a klub; a lista sportág szerint szűrhető. Ha hiányzik, a program a játékosok alapján becsli (*– becslés*); **✓**-gel vagy az *Összes megerősítése* gombbal erősíted meg.
- **Összevonás:** a kluboknál, csoportoknál és pártoknál *Összevonás* gomb – kiválasztod, mivel egyesüljön, és melyik név maradjon. Semmi sem törlődik: a játékosok egy keretbe kerülnek (azonos számnál a megmaradó klub nyer), csoportoknál ugyanannak az embernek a fotói is egyesülnek. A csak kis/nagybetűben vagy ékezetben eltérő neveket („HC Vitkovice ridera“ és „HC Vítkovice Ridera“) a program indításkor magától összevonja. Ha két klubnak többségében ugyanazok a játékosai, a program felajánlja az összevonást, a Photo Mechanic import pedig egyből összevonja őket.
- **Csoportok és sportágak:** alapból a Jégkorong, Labdarúgás, Röplabda, Parajégkorong (csapat), Tenisz, Atlétika, Úszás (egyéni) sportágak, valamint a Politikusok és Riport csoportok. Újat a *+ Új csoport / sportág* gombbal adsz hozzá, a **Típus** oszlopban: *Csapatsport*, *Egyéni sportág* vagy *Egyéb*.
- **Pártok:** maguktól jönnek létre, amikor egy személynél pártot írsz; mindenkinél egyszerre átnevezhetők.
- **Megosztás:** megosztás a kollégákkal, mentés, export és import (10. fejezet).

A nevek **Keresztnév Vezetéknév** formában tárolódnak (pl. „NOVÁK Jan“ → „Jan Novák“). A törölt elemek a `databaze/kos` mappába kerülnek, ahonnan visszaállíthatók. Lent az adatbázis mérete, *Adatbázis kicsinyítése* és *Kuka ürítése*.

---

### Az alkalmazás nyelve és a feliratok nyelve

Ez két külön beállítás. Az **alkalmazás nyelvét** (menük és gombok) bal lent váltod: CZ / SK / EN / HU. A **feliratok nyelve** a *Beállítások → Saját adatok* részben van. Így a program lehet magyarul, a feliratokat pedig írhatod angolul egy ügynökségnek. Egy képaláírásnak saját nyelve is lehet (*Képaláírás szerkesztése → A képaláírás nyelve*).

**A tisztségek a közös adatbázisban nyelvenként külön tárolódnak** („miniszterelnök“ / „Czech Prime Minister“ / „předseda vlády“). A felirat a felirat nyelvén lévő tisztséget használja. Ha hiányzik, **semmi sem kerül be**, és a fotó ellenőrzésre jelölődik („hiányzó tisztség (EN)“). Más nyelvet a program sosem használ. A kollégákkal való szinkronizáláskor minden nyelv külön töltődik ki, így semmi sem íródik felül.

A személy szerkesztésekor a tisztség alatt nyitható ki a **Tisztség más nyelveken és a név alakja** rész. A név alakját csak ott töltsd ki, ahol eltér (pl. magyarul „Babiš Andrej“). A **Hiányzó tisztség (EN)** szűrő megmutatja, kinek nincs tisztsége a te nyelveden. Ha egy tisztség rossz nyelven van, jelöld ki a személyeket, és a *Kijelöltek szerkesztése* részben használd a **A tisztség rossz nyelven van – áthelyezés** lehetőséget.

**Fotók fájlnév alapján és új játékosok (2.8.2):** az Adatbázisban a *Fotók hozzáadása fájlnév alapján* (vagy a klub ⋯ menüje) a névvel elnevezett fotókat (viktor_budinsky.jpg, ékezetek nélkül vagy vezetéknév_keresztnév sorrendben is) a személyekhez rendeli, és arcfotóként menti. Akik nincsenek az adatbázisban, előre kitöltött névvel jelennek meg, és rögtön a fent kiválasztott csapatba kerülnek. A név elején álló szám mezszám lesz (23_matous_babka.jpg). A név kattintással javítható; a *név ellenőrzése* azt jelenti, hogy a fájlnévben nem voltak ékezetek. Ugyanazt a fotót a program kétszer nem adja hozzá – kicsinyítve vagy kollégától kapva sem. Mentés után az alsó sávban *Visszavonás* gomb van.

**Mezszámok és fotóexport (2.8.3):** a név elején álló szám (34_Név.jpg) a már meglévő játékosoknál is beállítja a mezszámot – ha nincs, automatikusan; ha más, csak a *… mezszámra* bejelölése után; a klub másik játékosának számát nem írja felül. A szám ezután a *PM-exportban* is megjelenik. A klub ⋯ menüjében *Arcfotók exportálása*: mindenki címfotója az *export/Fotky tváří/<klub>* mappába kerül 34_Név.jpg formában. A mappa duplikátumok nélkül újra importálható.

---

## 5. Képaláírás szerkesztése

Az oldalsávban **Képaláírás szerkesztése** (vagy a *Fotók feliratozása* oldalon a *Szerkesztés* / *+ Új képaláírás* gomb).

Írd meg a **képaláírás szövegét** a szokásos módon, és szúrd be a jelölőket:

- `<JMENA>` – nevek balról jobbra, pl. „(balról) Jan Novák (ANO) és Eva Malá (ODS)“,
- `<DATUM>` – a fotó készítésének dátuma szavakkal („2026. december 8.“), többnapos eseménynél minden fotónál a helyes,
- `<MESTO>` – a város a fotóadatokból.

A `[[ ]]` közötti szöveg kimarad, ha a program senkit sem ismer fel a fotón.

**Headline (cím):** a képaláírás szövege fölötti mező; jelölőket is tartalmazhat. XMP-be és IPTC-be is beíródik, mint a Photo Mechanicben. A képaláírás szövege a **Description / Caption** mező.

**Jelölőstílus** a szerkesztő jobb felső sarkában: `<JMENA>`, `%JMENA%`, `#JMENA#` vagy **Egyéni…** – megadod az előtte és utána álló karaktert. A program minden stílust ért, így a régebbi feliratok is működnek. (Kapcsos zárójelet `{ }` ne használj – azt a Photo Mechanic használja.)

**Nevek:**

- **Névformátum** – csempék élő példával, eseménytípus szerint: *Sport:* **Photo Mechanic kód** (ajánlott), **Név a klubból**, Név (klub, č. szám), Név (klub), Név (klub, no. szám). *Politika:* **Tisztség név (párt)** (ajánlott), Név (párt), Tisztség név, Név (tisztség). *Egyéb:* Csak név, **Egyéni** – címkékből és saját szövegből.
- **Több név összekapcsolása:** *Az elejére* („(balról)” – csak több névnél) és *Az utolsó név elé* („és”); a többi között vessző. Az előnézet a csapataidat használja, kapcsoló *1 / 2 / 3 / Senkit*.
- **„(balról)“ és az „és“ kötőszó** – hogyan kezdődjön és kapcsolódjon a nevek felsorolása. A program sosem változtat a kis- és nagybetűkön – ahogy beírod, úgy kerül be, a mondat elején is.
- **Kiket vár a program:** csoportok (Politikusok, Jégkorong…) vagy mindenki. Az arcokat azonban **mindenkivel** összeveti az adatbázisban: a felirat csoportjaiba tartozókat normál egyezésnél beírja, másokat (pl. politikust focimeccsen) csak nagyon biztos egyezésnél, különben az Ellenőrzésben ajánlja fel.
- **A meglévő felirat felülírása:** a fényképezőgép szövege vagy a régi felirat lecserélődik; a `<JMENA>` jelölőt tartalmazó Photo Mechanic felirat csak kiegészül.

**Mezszámok (sport):** kapcsoló a Csapatok és mezszámok kártyán. Csapatsportoknál (jégkorong, labdarúgás, röplabda, parajégkorong) kapcsold be, és add hozzá mindkét csapatot; egyéni sportágaknál, politikánál, riportnál és más eseményeknél hagyd kikapcsolva. A mez színe dönt, ha mindkét csapatban ugyanaz a szám van: válaszd a listából, kattints a **körre** (tetszőleges árnyalat), vedd fel a **pipettával** a fotóról, vagy hagyd **Automatikus** beállításon – a program magától megtanulja. Egy mérkőzésen legfeljebb két csapat van – ha mindkettő ki van választva, a *Csapat hozzáadása* gomb eltűnik (2.8.6).

**Pont a végén:** ha a felirat nevekkel végződik, a pontot nem kell beírnod – a program kiteszi. Ha beírod és senkit sem ismer fel, nem lesz két pont.

**A szerkesztő elrendezése:** felül a felirat neve, állapota (*Kész* / *Kitöltendő: N* – kattintásra megnyílik, mi hiányzik), **Képaláírás betöltése PM-ből** és *Mentés*; ez a sáv görgetéskor is látszik. Alatta a **Sablonjaim**. Az űrlapnak öt része van – egyszerre egy nyitott, a többi egysoros összefoglalót mutat:
- **Képaláírás és kulcsszavak** – ami minden fotózáskor változik: Description/Caption, kulcsszavak, Headline és Title. A jelölők színes címkék (*Nevek*, *Dátum*, *Város*), a gombokkal a kurzorhoz szúrhatók. A szaggatott keretes rész kimarad, ha senkit sem ismer fel – jelöld ki a szöveget, és kattints az *Opcionális rész* gombra. Kézi jelölők: *Szerkesztés szövegként*.
- **Nevek**, **Kit keressen**, **Fotóadatok**, **Haladó**.

Jobbra az **Előnézet**: kép, kész felirat, adatok és ellenőrzés; *2 felismerve / Senkit* kapcsoló. Az előnézetben bármire kattintva megnyílik a szerkesztés helye.

**Sablonjaim:** a szokásos feliratodat mentsd el a *+ Mentés sablonként* gombbal – legközelebb egy kattintással használhatod, és csak a feliratot és a kulcsszavakat töltöd ki. A csillagos sablon (*Alapértelmezett az új feliratokhoz*) minden új feliratnál érvényes. A sablonok csak nálad maradnak.

**Képaláírás átnevezése vagy törlése (2.9.2):** *Fotók feliratozása → Kezelés*. A fotókat nem érinti, az Ellenőrzésben várakozó fotók az átnevezett képaláírásnál maradnak. A törölt képaláírás alul, a *Törölt* alatt található, a *Visszavonás* visszaállítja. Ha a nevet közvetlenül a szerkesztőben változtatod meg, a program megkérdezi, hogy újként mentse, vagy az eredetit nevezze át.

**Képaláírás-kategóriák (2.9.3):** a *Fotók feliratozása* oldalon és a szerkesztő tetején a lista *Kedvencek*, *Képaláírásaim* és *Minták* kategóriára oszlik; a kategória nevére kattintva kinyithatod vagy becsukhatod. Minden képaláírásnál ott a *Törlés*, a mintáknál az *Összes minta törlése* is. A törölteket a *Törölt* alatt találod, a *Visszavonás* visszaállítja őket. Ha egy mintát módosítasz és mentesz, a program felajánlja a *Mentés sajátként* lehetőséget: a képaláírás saját nevet kap, a minta változatlan marad. A közvetlenül módosított minta a Képaláírásaim közé kerül.

**Fotóadatok** (mint a Photo Mechanicben): város, megye, ország, forrás, szerző, copyright, sürgősség, **kulcsszavak** és **Special Instructions**. Az üres mezők a fotóban változatlanok maradnak. Az üres szerző, copyright és forrás a *Saját adatok* részből töltődik ki.

**Ügynökségi mezők** (AP, EPA, Reuters…) a fotóadatokban állandóak, és a Photo Mechanic sorrendjében vannak: Creator's Job Title, Credit, Caption Writer, Title / Object Name, Job ID (Transmission Reference), Kategória, Kiegészítő kategóriák és Országkód. Ügynökségi sablon betöltésekor maguktól kitöltődnek; egy adott fotó egyedi azonosítói sosem kerülnek át. Az **English AP** dátumstílus „Thursday, Dec. 10, 2026“, az **English** „10 December 2026“ (EPA).

**További mezők:** ha a Photo Mechanicben további mezőket használsz (Headline, Sublocation, Job ID, Credit…), a *+ Mező hozzáadása* gombbal adhatod hozzá őket. Csak szöveges IPTC/XMP mezők írhatók.

**Dátum nyelve:** a *További mezők, haladó* részben (*Képaláírás nyelve*). Alapértelmezés az alkalmazás nyelve.

**Minták:** Politika, **Riport** (minden más), Jégkorong, Labdarúgás, Röplabda, Parajégkorong (mezszámokkal), Tenisz, Atlétika és Úszás (név és zárójelben a klub, ha van). Nyisd meg a mintát, módosítsd, és mentsd új néven. A minták az alkalmazás nyelvén vannak – nyelvváltáskor a nem módosított minták az új nyelvűre cserélődnek.

**Kedvenc értékek:** a Város, Megye, Ország és Forrás mezőknél kattints a ☆-ra – az érték elsőként jelenik meg. Ismert város kiválasztásakor a megye és az ország kitöltődik. Új képaláírás a kedvencekből vagy az utolsóból veszi át a megyét, országot, forrást.

**Félkész képaláírás:** a szerkesztő folyamatosan megjegyzi, amit írsz – akkor is, ha bezárod az alkalmazást. Az *Elvetés* visszaállítja a mentett állapotot.

**Alapértelmezett képaláírásom** (*Beállítások → Saját adatok*): töltsd fel a Photo Mechanic sablonodat (.XMP), és minden új képaláírás a te stílusodban töltődik ki.

---

## 6. Fotók feliratozása

1. Válaszd ki a **Képaláírást** és a **Fotókat** – kattints a mappa útvonalára (vagy *Mappa kiválasztása…*). A fotókat tedd bele pl. Lightroom-exporttal.
2. **1. lépés · Betöltés és felismerés:** a program betölti a kiválasztott mappa fotóit, és megmutatja, ki van rajtuk. **A fotókba még semmit sem ír** (a kártyákon NINCS BEÍRVA címke).
3. Szükség esetén javíts az **Ellenőrzésben** (7. fejezet).
4. **2. lépés · Feliratok beírása:** beírja a feliratot, a neveket és az adatokat – a javításaiddal együtt. Az 1. lépés kihagyható.

Az eredmények alatt a **mi a következő** panel: *Ellenőrzés*, *Feliratok beírása*, *Újrafelismerés* (ha közben új embereket adtál hozzá), *↻ Frissítés*.

**További beállítások** (a Fotók kártya összecsukott része): *Mappa figyelése*, *A már feliratozott fotókat is* és *Közönség*. Ha valamelyik be van kapcsolva, az összecsukott címnél is látszik („bekapcsolva: …”). A kész lépések (*Képaláírás*, *Fotók*) zöld pipát kapnak; betöltés után a *mi a következő* panelen egyetlen fő gomb van.

**Mappa figyelése:** ha be van kapcsolva és az alkalmazás fut, minden új fotó, amelyet a mappába mentesz (pl. folyamatos Lightroom-export egy hosszabb eseményen), néhány másodpercen belül **magától felismerésre és feliratozásra kerül**. A bizonytalan fotók KONTROLA címkét kapnak.

**A már feliratozott fotókat is:** alapból kihagyja őket; kapcsold be, ha újra akarod készíteni a feliratokat (pl. új személyek hozzáadása után). A **Betöltés és felismerés** is kihagyja őket – az Ellenőrzés javításai így sosem vesznek el. Ha a program új fotókat talál az adatbázis személyeiről, megtanulja őket, és a folyamatsorban megmutatja, **hány személyt tanult meg**.

**Az újbóli betöltés gyors:** a már feliratozott és azóta nem változott fotókat a program név, méret és módosítási idő alapján felismeri, és meg sem nyitja őket. A következő fotót mindig a háttérben olvassa be.

Hogyan dönt a program: biztos arc → a név beíródik; mezszám a keretben egyértelmű csapattal → beíródik; bizonytalan arc → nem íródik be, a fotó **KONTROLA** címkét kap; az arc és a szám ellentmond → a név a szám szerint íródik be, a fotó KONTROLA címkét kap. A nevek balról jobbra rendeződnek, a háttérben lévők figyelmen kívül maradnak. Az okok a `hotovo/<képaláírás>/_prehled.csv` fájlban is ott vannak.

- **Kedvenc képaláírások:** ☆ csillag a képaláírás választó mellett – a kedvencek a lista tetején vannak.
- **Fotómappa** indításkor az utoljára használt, egyébként az Asztal; a mappaválasztó ott nyílik meg.
- **Elmosódott emberek a háttérben (2.9.1):** meccsen az éles, felismert játékos melletti életlen ismeretlen arcot (néző az üveg mögött) a program nem jelzi, és a fotó emiatt nem kerül az Ellenőrzésbe. Ott továbbra is rá lehet kattintani. Színháznál, politikánál és más, csapat nélküli eseménynél semmi sem változik.
- **Képsorozat (2.9.1):** ha a program valakit az egyik képen nem ismer fel, de egy 2 másodpercen belül készült képen igen, beírja a nevet (*képsorozat*), vagy csak javasolja. Ezekből a nevekből nem tanul.
- **Arc és mezszám ellentmondása (2.9.1):** ha a mezszám az egyik, az arc egy másik játékosra utal, a név a szám szerint íródik be, de a fotó az Ellenőrzésbe kerül.
- **Felkészülés a meccsre (2.9.1, nem kötelező):** csapatos képaláírásnál a *Felkészülés a meccsre* gomb megmutatja a keretek azon játékosait, akiknek 4-nél kevesebb arcfotójuk van. Kattintással adhatsz hozzájuk fotókat.
- **Közönség:** az a fotó, amelyen legalább annyi ember van, amennyit a *Közönség: … embertől a képen* mezőben megadsz (alapból 20, 0 = ki), gyorsan feldolgozódik: nincs mezolvasás, ismeretlenek nem jelennek meg, nem kerül Ellenőrzésre. Szürke **KÖZÖNSÉG** címkét kap. Kivétel: ha az előtérben egy arc jóval nagyobb (játékos vagy szónok a teli lelátó előtt), az normál fotó – a mezszámokat olvassa, a háttérben lévőket figyelmen kívül hagyja.
- **Betöltés elvetése:** a *Betöltés és felismerés* után megjelenik a *✕ Mégse – semmit sem ír* gomb. Elveti a betöltött eredményeket (az Ellenőrzésből is eltűnnek), és a fotókba semmi sem íródik. Akiket közben az Ellenőrzésben megadtál, az adatbázisban maradnak.

---

- **Fotó az áttekintésben (2.5.0):** a személy ablakában vidd az egeret egy arcfotóra vagy tanult kivágásra és kattints a **★**-ra – ez jelenik meg a galéria kártyáján. Arcfotó nélküli személynél tanult arc látszik. Egy tanult kivágás törlése azonnal frissíti a „tanult” számot és a felismerést.

## 7. Ellenőrzés

**A leghasznosabb fotó elöl (2.9.1):** elöl vannak azok a fotók, amelyeken máshol is várakozó ismeretlen ember van. Rajtuk látszik, hány további fotón segít a megnevezése.

**Vissza húzással (2.7.6):** a vissza / előre gesztus Magic Mouse-on vagy trackpaden (illetve ⌘[ és ⌘]) úgy működik, mint a Safariban.


Azok a fotók, amelyeknél a program bizonytalan volt (piros pötty az **Ellenőrzésnél**). Fent váltasz: **Ellenőrizendő / Rendben / Közönség / Mind** – így a program által magától feliratozott fotókat is ellenőrizheted és javíthatod. Kattints egy fotóra – keretek jelennek meg az emberek körül: **zöld** = felismert, **narancs** = te döntesz, **szaggatott** = háttér.

**Ki ez?**

1. **Kattints egy arcra** → „Ki ez?“ ablak: *Igen, ő …*, keresés az adatbázisban (ékezet nélkül és `V12` kód szerint is működik), *Új személy*. Felül látod, mit azonosított a program. Két különböző gomb:
   - **Ez nem X** (a program tévedett – legközelebb nem keveri össze őket): a program tévedett. A név eltűnik, és a program megjegyzi, hogy ez az arc nem X. Utána kattints újra és válaszd ki a helyes személyt.
   - **Háttérben lévő személy** (helyesen azonosítva, csak nem kerül a feliratba): jól azonosította, csak nem kerül a feliratba (háttér).
   Jobbra a személyek balról jobbra; a fotó alatti jelmagyarázat elmagyarázza a keretek színeit.
2. A **javasolt személy** gombja alatt az adatbázisbeli fotóinak előnézete látszik – azonnal látod, hogy stimmel-e. Játékosoknál a név után a Photo Mechanic kód áll, pl. *Dominik Hrachovina (V49)* (kód nélkül a mezszám).
3. A fotó **azonnal javul** (betöltött fotóknál az előnézet; a fájlba a 2. lépésben íródik), és a program megjegyzi az arcot.
4. **Egyszer döntesz, mindenhol javul:** a program azonnal keresi az illetőt a többi ellenőrizendő fotón is. Közben jobbra lent egy lebegő címke látszik: *Többi fotó ellenőrzése…* (az ablak nem ugrál). Kézzel: *Ellenőrizendő fotók újrafelismerése*. Azokat a fotókat is átnézi, ahol már azonosítottál vagy kihagytál valakit, és minden fotót megnyitáskor újra összevet mindazzal, amit a program közben megtanult.

**Új személy közvetlenül a fotóról**

- A „Ki ez?“ ablakban írd be a teljes nevet. Ha az adatbázis nem ismeri, az első sor **Új személy: „…”** – az Enter (vagy kattintás) az arcfotóval együtt elmenti.
- Rögtön megkapja a **képaláírás szerinti csoportot** (jégkorongmeccsnél *Jégkorong*, politikai feliratnál *Politikusok*).
- Az Adatbázisban ezután a **tetején narancssárgán, ÚJ · pótold jelöléssel** áll, amíg meg nem adod a klubot, számot vagy tisztséget (4. fejezet).
- Az *Új személy* a részletes űrlapot nyitja meg (csoport, klub, szám rögtön).

**További lehetőségek**

- **Arc nélküli személy** (háttal, takarásban): kattints a fotón oda, ahol áll – ugyanúgy adod hozzá, mint egy arcot, és a neve balról jobbra a helyére kerül a feliratban.
- **Közönség, szurkolók:** *Mindenki figyelmen kívül hagyása* egy kattintással.
- **Fekvő / eső játékos:** a program a mezszámot a fej mellett is keresi, és javaslatot tesz az Ellenőrzésben.
- **Sisak, oldalnézet:** a név bekerül a feliratba, de a program nem tanul ebből az arcból. A *Ki ez?* ablakban ilyenkor be van jelölve a *Csak a nevet írja be*.
- **Sok közönségfotó egyszerre:** az Ellenőrzés listájában húzd át az egeret a fotókon (mint a Finderben), vagy ⌘-kattints rájuk. Alul megjelenik a *Kijelölve* sáv – a **Megjelölés közönségként** figyelmen kívül hagyja az ismeretleneket és a fotókat a *Közönség* fülre teszi; a biztosan felismert nevek maradnak. Az Esc törli a kijelölést. Az eltávolítás és a megjelölés azonnal látszik a listában; a fotókba írás a háttérben fut, a haladás jobbra lent látszik. Ha mindent el akarsz távolítani az Ellenőrzésből, válts a *Mind* fülre, és kattints *A látható fotók eltávolítása* gombra.
- **Mennyi van hátra:** a *Vissza a listához* mellett „12 / 40 fotó van hátra” és egy folyamatjelző látszik.
- **A fotó rendben van** mindig a jobb oszlop tetején, ugyanott van, akár egy, akár ötven ember van a képen.
- **Eltávolítás az Ellenőrzésből:** ✕ a kártyán → a fő gomb, az **Eltávolítás az Ellenőrzésből** csak a listáról veszi le a fotókat – a mappájukban maradnak. Csak a valóban felesleges fotókhoz van bal oldalt a *Fotók áthelyezése a mappából…* – az eredetiket a *Popisky/Ke smazání* mappába teszi, és mindig még egyszer rákérdez. A program sosem töröl fotót.
- A **Diagnosztikához** (jobbra fent) csatolja ezt a fotót a fejlesztőnek szánt diagnosztikához.

**Gyorsan billentyűzetről**

| Billentyű | Mit csinál |
|---|---|
| Enter | A fotó rendben van, és megnyílik a következő (a „Ki ez?“ ablakban az első sort választja) |
| Esc | Vissza a fotók listájára (vagy bezárja a „Ki ez?“ ablakot) |
| → | Következő fotó |
| ← | Előző fotó – az is, amelyet már jóváhagytál; újra javíthatod |

Ha a fotón az utolsó személyt is megadod, a fotó **nyitva marad** – még javíthatsz nevet vagy kulcsszavakat. Továbblépés: Enter vagy *A fotó rendben*.

**Mi mentődik automatikusan**

- Amint egy archoz személyt választasz (akár olyan keretbeli játékost, akinek még nincs fotója), az arca az adatbázisba kerül, és legközelebb a program felismeri.
- **Névszínek az eredményekben:** zöld = arc, kézi megadás vagy felirat alapján; kék = mezszám alapján. Amikor jóváhagyod a fotót (*A fotó rendben van*), a szám vagy felirat alapján felismert arcok az adatbázisba kerülnek, így legközelebb arc alapján is felismeri őket.

- **Ugyanazok a fotók újra:** az Ellenőrzésen már átment fotók másolatainál (más mappa, átnevezés, export) minden döntésed érvényes marad. Az Ellenőrzés javítása minden másolatba bekerül.

---

## 8. Tanulás

**Hogyan tanul a program (2.9.3).** A Tanulás tetején lévő kártya mutatja, hány arcot ismert fel magától az elmúlt 4 hétben, hetente hányat tanult, honnan ismeri az arcokat (a döntéseid az Ellenőrzésben, magától nagyon biztos egyezésekből, javítások a Photo Mechanicben, hozzáadott fotók, kollégák), mennyire ismeri az embereket, és kit tanult meg legutóbb. Kattints egy arcra, és megnyílik a személy. Az arány attól is függ, kit fotózol: új embereknél alacsonyabb.

A program az Ellenőrzés minden döntéséből tanul. A **Tanulás** oldal ezen felül maga ajánlja fel, mit tanulhat még – elég fentről végigmenni rajta:

1. **Ki ez? – ismétlődő ismeretlen arcok.** A program csoportosítja a több fotón látott, de ismeretlen arcokat. Írd be a nevet és kattints a *Mentés* gombra – a név bekerül az összes fotóba, és legközelebb felismeri. Új személyt azonnal létrehoz (rákérdez a csoportra). Ha nem tudod, kattints a *Nem tudom* gombra, és a csoport eltűnik.
2. **Photo Mechanicben javítva.** Ha feliratozás után a PM-ben módosítottad a neveket, kattints a *Javított fotók keresése* gombra – látod, mit írt a program és mit javítottál. A *Tanulás ezekből a fotókból* megjegyzi a javításokat.
3. **Kevés fotóval rendelkezők.** Őket a program nehezebben ismeri fel. Mindegyiknél látod a klubot, számot, pártot vagy tisztséget és a kódot; a lista lapozható. A *Fotók hozzáadása* megnyitja a személyt – adj hozzá 3–10 arcfotót.
4. **Kiket kever össze a program (2.9.1).** A névjavításaidból: kit kivel cserélt fel, hányszor, és melyik tárolt arc okozta valószínűleg. Ha nem a megfelelő ember van rajta, nyisd meg a személyt és töröld az arcot.
5. **Mit tanult meg magától a program (2.9.1).** Feliratozás után a program megjegyzi a kétségtelenül felismert emberek új arcait (nagy hasonlóság tartalékkal, vagy az arc és a mezszám is egyezik). Csak ezen a gépen maradnak, a kollégák nem kapják meg. Ha valamelyik téves, kattints rá, és a program elfelejti; ha a nevet az Ellenőrzésben javítod, magától eltűnik. Kikapcsolható a *Tanuljon magától a nagyon biztos egyezésekből* kapcsolóval.

Fent összesítés: hány embert ismer a program, hány arcot tanult, hány tévedésre emlékszik és hány fotó vár az Ellenőrzésben.

---

## 9. Photo Mechanic (import / export)

- **Sablon (.XMP):** *Képaláírás szerkesztése → Mentés PM-sablonként* létrehozza az `export/<képaláírás>.XMP` fájlt (a PM-ben: *Metadata Template → Load*). A *Képaláírás betöltése PM-ből* átveszi a feliratot, a kulcsszavakat és a mezőket a sablonodból vagy egy feliratozott fotóból.
- **Code Replacements:** *Adatbázis → Klubok és csapatok → Import PM-ből / Export PM-hez* (pl. `=v17=` → Jan Novák). A **kódkaraktert** (pl. `/v17/`) ugyanott állítod be.
  - A kód szövege teljes is lehet, ahogy a feliratokba írod: `V31  kapus Jan Novák`. A program kiveszi belőle a tiszta nevet (Jan Novák) és a tisztséget (kapus), a teljes szöveget pedig megjegyzi. A szám nélküli kódok (`VT  edző …`) is betöltődnek. Az azonos nevű klub (ékezet nélkül is) egyesül a már meglévővel.
  - Szeretnéd, hogy a feliratban a nevek pontosan a kódok szerint legyenek? Válaszd a **mint a Photo Mechanic kód** névformátumot (`<pm>` jelölő). A `<kod>` jelölő magát a kódot írja ki.
  - Az Adatbázisban és az Ellenőrzésben személyválasztáskor kód szerint is kereshetsz – írd be: `V12`.
- **A fotó feliratában már szereplő nevek:** ha a Photo Mechanicben nevet írsz a feliratba (pl. kóddal), a program felhasználja – ismeretlen archoz rendeli (több embernél balról jobbra), és a nevet a feliratban hagyja. Akit arcról ismer, azt nem rendeli hozzá olyan archoz, amely nem hasonlít rá.
- **Számok és nevek a mezeken:** a program a számot közeli felvételen is olvassa, ahol csak az arc látszik, és felismeri a mez hátán lévő vezetéknevet is. Arc nélküli alakot (néző üveg mögött, tükröződés) már nem jelez ismeretlen személyként.

### Keret jegyzőkönyvből

Az oldalsáv **Keret jegyzőkönyvből** pontja. Akkor hasznos, ha olyan csapat jön a meccsre, amely még nincs az adatbázisban.

1. **Töltsd fel a jegyzőkönyv fotóját** a telefonról (JPEG, HEIC) **vagy a PDF-et** (jégkorong, labdarúgás…). A program beolvassa mindkét csapatot, a számokat, neveket és edzőket, a dátumot, a versenyt és a helyszínt.
2. Válaszd ki a **sportágat** (Jégkorong, Labdarúgás, Röplabda…) – a klubok ehhez kerülnek, és a mérkőzés felirata ennek játékosait várja. Csapatonként állítsd be a **klubot az adatbázisban** (felajánlja a hasonló meglévőt), a **kódbetűt** (ha a klubnak már van, azt használja) és a **név utáni szöveget** (cseh feliratoknál a várost a program maga ragozza).
3. A csapatok között a táblázat feletti fülekkel válthatsz. A táblázatban bármit átírhatsz, sort kikapcsolhatsz, vagy **⇄** felcserélheted a kereszt- és vezetéknevet – egy játékosnál, vagy a fejléc *⇄ Mind felcserélése* gombjával az egész csapatnál. A *Mentés és feltöltés* összefoglalót mutat, a fenti *Vissza* bezárja a keretet. Az azonos kód (B12) két személynél pirosan jelölődik, és a keret nem menthető. Minden csapatnál látod, hány mezszámos játékost és egyéb személyt olvasott ki. Jobb oldalt az eredeti jegyzőkönyv, a táblázat alatt a kódok előnézete (`K12⇥Jan Novák z Kladna`) a sportággal. A mentés gombjai alul lebegnek. A meccs felirata csak akkor készül, ha bejelölöd. **Ellenőrzés a jegyzőkönyv alapján:** a táblázat felett látod, hány játékos van a jegyzőkönyvben és hány kerül exportálásra. Az a játékos, akinek a száma nem olvasható, a felnagyított fotóról még egyszer beolvasásra kerül. Ha ez sem segít, narancssárgán, szám nélkül marad a táblázatban: írd be, és a játékos magától bekapcsol. A program jelzi a hiányzó sort, a nehezen olvasható számot és az adatbázisbeli kerettől való eltérést is. Ez csak tanács, menteni mindig lehet. A játékosok szám szerint vannak rendezve, a kapusok felül. A táblázat feletti *Mint a jegyzőkönyvben* gomb megtartja az eredeti sorrendet.
4. Mentés:
   - *Fájl mentése a Photo Mechanichez* ablakot nyit, ahol kiválasztod, hová mentsd a Code Replacements `.txt` fájlt (az Íróasztalt ajánlja fel). A program mappájába magától nem kerül fájl,
   - *Mentés és hozzáadás az adatbázishoz* a kereteket is kiegészíti, és rögtön **létrehozhatja a mérkőzés feliratát**,
   - *Mégse* mindent elvet mentés nélkül.

Egy meccs két csapatának **különböző kódbetűje** kell legyen (különben a Photo Mechanicben a kódok felülírnák egymást) – a program figyelmeztet. Különböző meccsek különböző klubjainak lehet azonos betűje, az adatbázisban nem keverednek.

**Átigazolások a jegyzőkönyvből.** Ha egy játékos vagy edző a jegyzőkönyvben más klubnál szerepel, mint az adatbázisban, a táblázat fölött megjelenik az *Átigazolások* áttekintés: név, régi és új klub, mezszámok. A bejelöltek az adatbázisba mentéskor átigazolnak. Csak az új klubban maradnak, és a kollégák is megkapják a változást; közvetlenül utána minden visszavonható (*Visszavonás*). Akinél kiveszed a pipát, az adatbázisban az eredeti klubban marad az eredeti mezszámával, a meccs Photo Mechanic-kódjaiban viszont benne lesz, és legközelebb a program nem jelöli be előre. A valószínű tévedések sincsenek bejelölve: névrokon, más sportág, ugyanazon klub tartalék- vagy ifjúsági csapata, 60 napnál régebbi jegyzőkönyv, későbbi átigazolás vagy felcserélt csapatok. A válogatott nem számít átigazolásnak. Különböző sportágak klubjai között a program nem kínál átigazolást: ha Jan Novák labdarúgóként van az adatbázisban, és egy jégkorong-jegyzőkönyvben azonos nevű játékos szerepel, a labdarúgó változatlan marad, a jégkorongozó pedig külön mentődik „Jan Novák (HC Olomouc)” néven. A képaláírásban és a Photo Mechanicban csak Jan Novák lesz. Ha a klub sportága nem ismert, az átigazolás bejelölés nélkül jelenik meg.

**Jegyzőkönyv telefonról.** Elég lefotózni a jegyzőkönyvet a telefonnal. A Maceden futó program beolvassa, és a keret a *Keret jegyzőkönyvből* oldalon, a **Telefonról** részben vár.

1. **Összekapcsolás (egyszer).** A *Keret jegyzőkönyvből* oldalon kattints fent a *Telefon összekapcsolása* gombra, és irányítsd a telefont a QR-kódra. Az oldalt add hozzá a kezdőképernyőhöz. Annak az adminisztrátornak, akinek a telefonos adminisztrációja már össze van kapcsolva, nincs teendője, a küldést ott találja (*Poslat zápis o utkání*).
2. **Küldés.** *Jegyzőkönyv fotózása* vagy *Fotó vagy PDF kiválasztása*, szükség esetén újabb oldal, majd *Küldés a Macre*. Kapcsolat nélkül a jegyzőkönyv a telefonon vár, és később megy el.
3. **Ellenőrzés.** Vagy a Macen (*Megnyitás* a Telefonról részben), vagy közvetlenül a telefonon az *Ellenőrzésre vár* részben: javíthatod a nevet és a számot, kiveheted a pipát annál, akinek nem kell ott lennie, majd *Jóváhagyás és mentés az adatbázisba*. A mentést a Mac végzi, ugyanúgy, mintha ott kattintanál.
4. A **korábbi keretek** a Photo Mechanic kódjaival együtt a telefonon is megvannak, a kódok másolhatók.

A beolvasást és a mentést a Mac végzi, ezért a Popiskynak futnia kell rajta. A telefonon csak a saját kereteidet látod. A jegyzőkönyvek titkosítva utaznak, és a kolléga telefonja nem fér hozzá az adatbázishoz. Ha elveszíted a telefont, kattints a Macen a leválasztásra.

**Adminisztrátor – bekapcsolás a kollégáknak (egyszer).** A GitHubon hozz létre egy új, **privát**, üres tárolót csak a jegyzőkönyveknek (például `popisky-zapisy`), és egy hozzáférési kulcsot, amely **csak ennek** a tárolónak a tartalmát olvashatja és írhatja. Mindkettőt a *Keret jegyzőkönyvből → Összekapcsolt telefon* részben add meg. A program ellenőrzi, hogy a kulcs nem nyitja meg az adatbázist, és szinkronizálás után felajánlja a kollégáknak az összekapcsolást.

**Előnézet és előzmények.** Ellenőrzéskor a táblázat mellett látod az eredeti jegyzőkönyvet (kattintással nagyítható). A jegyzőkönyvet egyszerűen az oldalra is húzhatod. Minden mentett keret a lap alján lévő **Keretek előzményei** közé kerül előnézettel, bajnoksággal, fordulóval és dátummal – a *Megnyitás* visszateszi a táblázatba, szerkesztheted és újra mentheted. A *Törlés* csak az előzményekből veszi ki; a kódok és az adatbázis nem változnak. Az előzmények csak nálad vannak, és az adatbázissal együtt mentődnek.

---

## 10. Megosztás a kollégákkal, mentés

*Adatbázis → Megosztás*

**Mi megosztott:** a személyek adatbázisa – nevek, csoport, párt, tisztség, arckivágások, tanult arcok, keretek. **Nem megosztott:** a fotók és feliratuk.

**Automatikusan privát GitHubon** (Közös adatbázis kártya):

1. A tároló előre ki van töltve (`kvbgcvh2dt-maker/popisky-databaze`, privát).
2. **Nevem a megosztásban** – minden kollégának más.
3. **Hozzáférési token** (`github_pat_…`) – a kezelőtől kapod. Mentés, majd *Kapcsolat ellenőrzése*.

A program ezután magától szinkronizál: **indításkor**, **15 percenként** letölti a kollégák újdonságait, a változásaidat **röviddel a munka után feltölti** (legfeljebb 5 percenként), és **bezáráskor** feltölti az utolsó változásokat. Ha az alkalmazás nem fut, nincs szinkronizálás – a következő indításkor pótolja. Szinkronizálás közben bal lent forog a **⟳**; rákattintva azonnal szinkronizálhatsz.

**Az egész csapatnak:** a megosztás 10–20 kollégára is készült. Mindenki csak a saját részébe ír; az egyidejű írást a program felismeri és megismétli. Ha a GitHub átmenetileg korlátozza a kéréseket, a program vár egy kicsit.

Semmi sem íródik felül, az adatbázisok kiegészítik egymást. A mindenkire érvényes átnevezést, összevonást és törlést a **kezelők** végzik (11. fejezet); mások javaslatot küldenek.

**Haladó – nem megosztott személyek:** a listán szereplőket nem küldjük el a kollégáknak (az átnevezésüket sem). Amit a kollégák korábban megkaptak, náluk marad.

**Fájlként:** az *Adatbázis exportálása* `.zip`-et készít – válassz csoportokat és klubokat, vagy egy kattintással **Mind**; az *Adatbázisfájl kiválasztása…* előnézetet mutat, majd *Összevonás*.

**Mentés:** az *Adatbázis mentése* mindent (arcok, keretek, tanult adatok, képaláírások, beállítások) a `Popisky/Zálohy` mappába ment; a program naponta egyszer magától is ment (az utolsó 3 marad). A *Visszaállítás mentésből…* visszahozza az állapotot – a jelenlegit előtte elmenti. Időnként másold a mentést külső lemezre.

*Hozzáférési token létrehozása (kezelő):* GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token (közvetlenül: github.com/settings/personal-access-tokens/new). *Repository access:* csak `popisky-databaze`; *Permissions → Contents:* **Read and write**.

---

## 11. Kezelés (kezelők)

Az oldalsáv **Kezelés** része (Adatbázis szerkesztése, Statisztika) rejtett – csak a kezelők látják.

- **Hogyan lehetsz kezelő:** *Beállítások → Szerepem a közös adatbázisban*. A **fő kezelő** egyszer igazolja magát a `Popisky-soukromy-klic.pem` kulccsal (a kulcs sehová nem mentődik és nem küldődik el). A **kolléga** a *Kezelői jog kérése* gombra kattint (a megosztásnak beállítva kell lennie). Ha bármely kezelő jóváhagyja, a kolléga alkalmazása egy percen belül felajánlja az **újraindítást**, és megjelenik a Kezelés rész.
- A kollégának **nem kell külön kulcs** – ugyanaz a hozzáférési token elég. Az aláírókulcsot az alkalmazás maga hozza létre, és a Kulcskarikába menti.
- **Eltávolítás:** az *Adatbázis szerkesztése → Kezelők* részben bármely kezelő eltávolíthat helyettest; a fő kezelő nem távolítható el. További javításait senki sem fogadja el; a korábbiak a *Javítások története* részben visszavonhatók.
- A **kezelői javítások** (átnevezés, két személy összevonása, személy vagy egy arc törlése) **mindenkinél érvényesülnek**. Mások **javaslatot** küldenek jóváhagyásra.
- **Lehetséges duplikátumok:** ugyanaz a személy különbözően írva („Andrej Babis“ / „Babiš Andrej“); fotóval rendelkezőknél a program az arcokat is összeveti.
- **Javítások története:** ki, mit és mikor; a kezelő visszavonhatja a javítást.
- **Átigazolások:** bárki végezheti, mindenkinél azonnal érvényes. A kezelők az *Adatbázis szerkesztése → Átigazolások* részben látják; az újak kiemelve, amíg a *Tudomásul vettem* gombra nem kattintasz. Tévedést a *Visszavonás* gombbal javíthatsz.
- **Statisztika** (2.7.0): *Mennyire jól ismer fel a program* (fotók ellenőrzés nélkül, magától felismert arcok, tévedések, megtakarított idő, 12 hetes grafikon), *Személyek* (leggyakrabban, kit kever össze, kevés fotó – *Kiegészítés*), *Események* és *Csapat* (verzió, mini grafikon, sikeresség). Csak számok és nevek – fotók és feliratok nem.
- **Adatbázis szerkesztése** (2.7.0) fülei: *Teendők* (javaslatok, duplikátumok, bejelentések, *Adatbázis minősége*), *Személyek*, *Kollégák*, *Előzmények*, *Eszközök*. Az adatbázis minősége gyanús neveket, arcfotó vagy csoport nélküli személyeket, klub nélküli játékosokat és azonos mezszámokat keres.
- **Adatbázis állapota** (2.9.2, a *Teendők* tetején): a személyek hány százaléka hibátlan, és mit érdemes először javítani. A *Javítás* rögtön odavisz. Az arcfotók az ellenőrzésük után számítanak bele. **Klubok és keretek** (2.9.2, *Klubok* fül): mikor változott utoljára a keret, hány játékos kész (mezszám és legalább 4 arcfotó), kinek mi hiányzik, és mely klubok szerepelnek valószínűleg kétszer, más néven. Semmi sem olvad össze magától.
- **Rejtett találatok, keresés és személyek** (2.9.1): amit *Rendben van* jelöléssel látsz el, a Teendőkben a *Rejtett* alatt található, és a *Vissza a találatok közé* újra megmutatja. A **javítások előzményeiben** név, kolléga és dátum szerint lehet keresni. A **Személyek** fülön egy sorra kattintva megnyílik a személy, ha már benne van az adatbázisodban.
- **Miért nem ismeri fel? (2.7.9):** az Adatbázisban a személy szerkesztésénél – elemzés és tanácsok.
- **Mit küld szét az admin mindenkinek (2.7.8):** személyek, arcfotók, elfelejtett tanult arcok, klubok (átnevezés, összevonás, törlés, PM-betű, sportág), csoportok, pártok, mezszámok és átigazolások. A sokáig offline kolléga nem hoz vissza régi neveket vagy törölt elemeket.
- **PM-rövidítés** (2.7.7): a klub betűjének módosítása (pl. L → C) azonnal megváltoztatja a játékosok kódjait (C17); utána tölts be új *PM-exportot* a Photo Mechanicba.
- **Gyanús arcfotók** (2.7.6, Teendők): az *Arcfotók ellenőrzése* megmutatja az arc nélküli (tarkó, sisak), oldalnézeti és a személy többi fotójától eltérő képeket. A *Fotó törlése* a kukába teszi (a kollégákhoz is eljut), a *Rendben van* elrejti. Semmi sem törlődik magától.
- **Személyek a közös adatbázisban** (Adatbázis szerkesztése): mindenki, akit a kollégák megosztanak, ki osztja meg és hány fotóval, és megvan-e nálad is; kereséssel és csoportszűrővel.

Minden javítás **digitálisan aláírt** a kezelő kulcsával – jogosultság nélküli kolléga nem hamisíthatja, még GitHub-hozzáféréssel sem.
- **Kezelői eszközök** (*Adatbázis szerkesztése → Kezelői eszközök*, 2.6.0): a közös adatbázis **ellenőrzése (Doktor)** egy kattintásos javítással, **kollégák állapota**, **távoli parancsok**, egy személy **tanult arcainak törlése mindenkinél**, **átigazolások visszavonása** kollégánként, a **kezelőlista újraaláírása a fő kulccsal (.pem)** és **minimális programverzió**. Frissítés után egyszer írd alá újra és futtasd az *Ellenőrzés*-t.
- **A személyek összevonása nem vonható vissza.** Kezelői kérelemnél hasonlítsd össze a kulcs ujjlenyomatát a kollégával.
- **Visszavonás mindenkinél (2.9.2)** visszaállítja az eredeti értéket nálad és a kollégáknál is: a személy adatait, a mezszámokat, a törölt arcot (amíg a kukában van), a klub rövidítését és sportágát, a csoport típusát és az átnevezést. A megerősítő ablak megmutatja, mi áll vissza. Az újabb módosítás elsőbbséget élvez és megmarad. Nem vonható vissza az egyesítés, a klub, csoport vagy párt törlése, sem a régebbi verziók módosításai, amelyek nem mentették az eredeti értéket.

---

<!-- jen-spravci -->
### Kezelés telefonról (iPhone)

A közös adatbázis áttekintését és a javításokat iPhone-ról is végezheted, App Store nélkül.

1. *Adatbázis szerkesztése → Kezelés telefonról → Telefon összekapcsolása* QR-kódot mutat.
2. iPhone-on irányítsd rá a Kamerát, nyisd meg a linket Safariban, majd *Megosztás → Főképernyőhöz adás*.
3. A telefonon van **Áttekintés**, **Személyek**, **Ellenőrzés** (eltérő írásmód, hasonló és felcserélt nevek, eltérő pártok és tisztségek a kollégáknál, hiányzó tisztségek) és **Javítások**.

**Ugyanazok a találatok, mint a Macen (2.9.2).** A telefon Ellenőrzés lapja a *Lehetséges ismétlődéseket* és az *Adatbázis minőségét* közvetlenül a Maceden futó Popiskyból veszi át, azt is, amit *Rendben van* jelöléssel elrejtettél. A telefonon megadott *Rendben van*, *Vissza a találatok közé* és *Különböző emberek* a következő szinkronizáláskor a Macen is érvényes lesz. Felül látszik, mikoriak a találatok; ha a Mac több mint 2 napja nem futott, a telefon figyelmeztet. A kollégák közti eltérések külön vannak, és nem számítanak bele a számba. A nem megosztott személyek nem kerülnek a telefonra.

**Javítás számítógép nélkül (2.9.2).** Az áttekintés mutatja az *Adatbázis állapotát*, egy koppintás a javítandóhoz visz. Az ellenőrzésnek négy része van: *találatok* (ugyanazokkal a szűrőkkel, mint a Macen; megadható a játékos klubja vagy módosítható a klub rövidítése), *klubok* (kinek hiányzik mezszám vagy fotó, mezszám módosítása, átnevezés, lehetséges kettőzések), *arcfotók* (gyanús fotók előnézettel; az ellenőrzés a Macen fut, az eredmény a következő szinkronizálással érkezik) és *tévesztések* (kit kever össze a program). Ha a Mac valamit nem tud végrehajtani, a javításnál látszik az oka. Fotók hozzáadása, mentés visszaállítása és a kulcsok csak a Macen maradnak.

**Kis fotók a személyeknél (2.9.3).** A Személyek listában a név mellett kis arckép látható. A Maced készíti el szinkronizáláskor; nagy adatbázisnál ez több szinkronizálás is lehet. Akinek nincs fotója, annál a monogram jelenik meg. A nem megosztott személyek nem kerülnek a mobilra.

A telefonos javítások javaslatként mennek el. **A Macedon futó Popisky a szinkronizáláskor maga írja alá és küldi ki őket** – a kezelői kulcs sosem kerül a telefonra. Ha elveszíted a telefont, használd a *Telefon leválasztása* gombot.

*Egyszer az elején* a `popisky` tároló tulajdonosának be kell kapcsolnia a Pages-t a GitHubon: *Settings → Pages → Build and deployment → Deploy from a branch → main / docs → Save*.

<!-- /jen-spravci -->
---

### Ha valami nem működik – hiba bejelentése

*Beállítások → Hiba bejelentése – diagnosztika* (vagy a bal alsó **Hiba bejelentése** link): írd le röviden, mi történt, és kattints a **Küldés a kezelőnek** gombra. A program diagnosztikát csatol (hozzáférési kulcsok és tokenek nélkül), és automatikusan az utolsó feldolgozás problémás fotóit is (legfeljebb 12, kicsinyítve), újraindítás után is. Küldés után kiírja, hány fotót csatolt. A bejelentést a fotókkal együtt a megosztást használó kollégák is látják. A bejelentés a privát közös adatbázison át megy – az alkalmazásban csak a kezelők látják az *Adatbázis szerkesztése → Hibabejelentések* részben, ahol letöltik és *Kész*-nek jelölik (megjegyzéssel) – a bejelentés az **Előzményekbe** kerül, ahol kereshető. Megosztás nélkül a fájl a Finderben mentődik – küldd el e-mailben.

**Állapot és üzenetek.** A bejelentéseid a *Beállítások → Bejelentéseim* részben vannak, állapottal: **Elküldve → Fogadva → Folyamatban → Javítás alatt → Megoldva**. Ha a kezelő állapotot vált vagy ír neked, a *Beállítások* mellett pont és értesítés jelenik meg. A *Megnyitás* a teljes beszélgetést mutatja, és válaszolhatsz vagy kiegészítheted. A kezelő az *Adatbázis szerkesztése → Hibabejelentések* részben a *Megnyitás* gombbal állapotot választ és válaszol; a *Megoldva* lezárja a bejelentést és a beszélgetéssel együtt az Előzményekbe teszi. Az üzenetek a közös adatbázison át mennek, a következő szinkronizáláskor érkeznek (általában pár percen belül).

---

## 12. Frissítések és modellek

Az automatikus frissítés alapból be van kapcsolva; letöltés után ablak mutatja az újdonságokat (újraindítás után lép életbe). Adatbázis: *Összes kijelölése*, a fotó nélküli sáv ✕-szel bezárható, a klubkártyára kattintva megnyílik a keret.

*Beállítások → Frissítések*

- A program figyeli az új verziókat (néhány óránként, futás közben is) és előkészíti őket; a következő indításkor lépnek életbe, vagy azonnal az *Újraindítás és befejezés* gombbal.
- Minden frissítés **digitálisan aláírt** és ellenőrzőösszeggel ellenőrzött, csak https-en töltődik le.
- **A kihagyott verziók nem gond** – minden frissítés a teljes programot tartalmazza. Indítás után látod az összes kihagyott verzió **újdonságait** (előzmények: *Beállítások → Kalauz → Újdonságok*).
- Ha az új verzió nem indul el, az indító visszaállítja az előzőt. Az adataidat a frissítés soha nem módosítja.
- *Felismerő modellek:* az arcmodell cseréje – a program mindent újraszámol, és vissza lehet váltani.
- **Új modellek:** ha jobb felismerő modell jelenik meg, a frissítéssel együtt érkezik (aláírva). Az új modellt először csak **felkínálja** (Beállítások → Felismerő modellek), hogy a kezelő kipróbálhassa. Ha beválik, **ajánlottként** jelenik meg – akkor mindenkinél magától letöltődik.
- *Felismerő modellek:* felül látszik, hogy a modellek naprakészek-e és mikor volt az utolsó ellenőrzés; az *Új modellek keresése* gombbal azonnal ellenőrizheted. Egy letöltött modell újabb verzióját a *Frissítés* gomb telepíti. Minden letöltött modellt a program ellenőrző számítással vizsgál meg; ha hibásan számolna (pl. régebbi OpenCV), nem használja.
  - **EdgeFace Base** (2.0.9-től): pontosabb arcfelismerés profilból és más szögből – 95% a CPLFW teszten (SFace 88%). OpenCV 5 kell. 2.7.1-től ajánlott – aki sosem választott modellt, annak frissítés után automatikusan letöltődik és bekapcsol.

---

## 13. Beállítások

- **Saját adatok:** szerző, copyright és forrás (szerkesztőség vagy ügynökség) – minden fotóba bekerülnek, hacsak a képaláírás mást nem ad meg. **Alapértelmezett képaláírásom** .XMP-ből.
- **Írás a fotókba**, **nyelv**, **bemutató**, **újdonságok**, **Alkalmazás újraindítása**, **Alapbeállítások**.
- **Lemezterület:** mi mennyi helyet foglal, és *Hely felszabadítása* (törli a program előző verzióját, az eszközök dokumentációját és a régi naplókat – fotókat, adatbázist és mentéseket soha).
- **Szerepem a közös adatbázisban** (kezelői jog kérése).
- Haladó beállítások a `nastaveni.txt` fájlban: felismerési érzékenység (`JISTA_SHODA`, `MOZNA_SHODA`), meddig őrizze a rekordokat (`ZAZNAMY_DNU`) stb.

---

## 14. Adatvédelem és biztonság

**Az adataid:** az arclenyomatok biometrikus adatok. A `databaze/` mappában vannak (csak a Mac-fiókod fér hozzá), és – ha bekapcsolod a megosztást – a kollégák privát tárolójában. Személyt az alkalmazásban törölsz; a kezelő mindenkinél törli.

**A program:**

- Az ablak csak a Macen belül (127.0.0.1) kommunikál a programmal, böngészőből weboldalak nem érik el: minden indításkor véletlen titkos kulcs, a cím és a kérés eredetének ellenőrzése, szigorú biztonsági házirend.
- A frissítések és a kezelői javítások digitálisan aláírtak; minden a hálózatról csak https-en, ellenőrzött tanúsítvánnyal.
- A csomagokat (adatbázis, mentések, frissítések) a program veszélyes útvonalak, „zip-bombák“ és óriásfájlok ellen ellenőrzi. Csak valódi JPEG-eket dolgoz fel.
- A megosztási token és a kezelői aláírókulcs a **macOS Kulcskarikában** van.
- A program sosem töröl magától fotót, és nem nyit meg programokat vagy szkripteket.

**Amire neked kell figyelned:** a `Popisky-soukromy-klic.pem` privát kulcsot és a GitHub tokent soha ne tedd közzé; a tokent csak megbízható kollégáknak küldd, és ha kiszivárog, töröld a GitHubon és hozz létre újat. Az alkalmazás nincs aláírva az Apple-nél (ehhez fizetős Apple Developer fiók kell), ezért a telepítés oldja fel – a telepítőt csak a kezelőtől fogadd el.

---

## 15. Ha valami nem működik

- A leggyorsabb a *Beállítások → Hiba bejelentése – diagnosztika*.
- Vagy írj az **info@lukaskabon.cz** címre (az alkalmazásban *Beállítások → Névjegy → E-mail írása*).
- Csatold a Popisky mappából a `.aktualizace/aplikace.log` és `.aktualizace/spoustec.log` fájlokat (a rejtett fájlokat a Finderben ⌘⇧. mutatja).
- Gyakran segít a *Beállítások → Program → Alkalmazás újraindítása*.
