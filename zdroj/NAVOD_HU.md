# Popisky – automatikus képaláírás személyfelismeréssel

© 2026 Lukáš Kaboň · **info@lukaskabon.cz** – hibák, ötletek és kérdések ide (az alkalmazásban: *Beállítások → Névjegy → E-mail írása*; a programverzió automatikusan bekerül).

Más nyelveken: `NAVOD.md` (čeština), `NAVOD_EN.md` (English), `NAVOD_SK.md` (slovensky).

A program a Macen megtalálja a fotókon (JPEG) szereplő embereket, felismeri őket **arcuk** vagy **mezszámuk** alapján, és nevüket beírja az előkészített képaláírásba. A képaláírást, a neveket (IPTC *Person Shown*), a kulcsszavakat és további adatokat közvetlenül a fájlba írja, így a Photo Mechanic azonnal látja őket.

**Mi marad nálad és mi megosztott**

- A felismerés a Maceden fut. **A fotók és feliratuk sehová sem kerülnek.**
- Ha bekapcsolod a **megosztást a kollégákkal**, egy privát GitHub-tárolóba kerül a **személyek adatbázisa**: nevek, csoport, párt és tisztség, kis arckivágások, tanult arcok és csapatkeretek. Így a kollégák ugyanazokat az embereket ismerik fel. Kiválasztott személyeket kizárhatsz a megosztásból (10. fejezet).
- A program a **frissítések** miatt is csatlakozik az internethez (csak aláírt csomagokat tölt le a GitHubról).

---

## 1. Telepítés (egyszer)

1. Csomagold ki a ZIP-et, pl. a Dokumentumok mappába. A `Popisky` mappát utána ne helyezd át (ha mégis, futtasd újra a telepítést).
2. Nyisd meg a **Terminál** alkalmazást (Spotlight → „Terminál“), és írd be: `bash ` (szóközzel a végén).
3. Húzd az **Instalace.command** fájlt a Terminál ablakába, és nyomj Entert.
4. A telepítés néhány percig tart. Letölti a Pythont, a könyvtárakat és az exiftoolt (ellenőrzi az ellenőrzőösszegét), és létrehozza a **Popisky.app** alkalmazást. A végén a Terminál ablaka magától bezárul.

Ezután a Popisky.app-ot dupla kattintással indítsd (Terminál ablak nélkül fut), és áthúzhatod a Dockba. Követelmények: macOS 12 vagy újabb, internet a telepítéskor. M1 vagy újabb chipes Macen gyorsabb.

Első indításkor megjelenik egy **bemutató** és egy választható **gombtúra**. Bármikor újraindíthatod a bal alsó **?** gombbal. A bemutató rögtön megkérdezi az adataidat.

---

## 2. Ablak és kezelés

- Az **ablak** először a képernyő kb. 90 %-án nyílik meg. Ha átméretezed vagy áthelyezed, a program megjegyzi.
- A **dobozok** minden oldalon **összecsukhatók** (▾ a doboz jobb felső sarkában) vagy **áthúzhatók** (fogantyú ⋮⋮). Az elrendezés megmarad.
- **Nyelv** a bal alsó sarokban: **CZ / SK / EN / HU**.
- **Megjelenés** – világos ☀, rendszer ◐ vagy sötét ☾ – bal lent a nyelv alatt.
- Bal lent látod a program állapotát és a **☁️ Szinkronizálva …** feliratot (ha be van kapcsolva a megosztás – kattintással azonnal szinkronizál).
- *Beállítások → Program*: **Alkalmazás újraindítása** és **Alapbeállítások** (visszaállítja a felismerési küszöböket, a megjelenítést, az ablakméretet és a dobozok elrendezését; az adataid, az adatbázis, a képaláírások és a megosztás megmaradnak).

---

## 3. Mappák

```
Popisky/
├── Popisky.app          ← az alkalmazás (a telepítés hozza létre)
├── akce/                ← mentett képaláírások (szöveg, névformátum, csapatok, fotóadatok)
├── databaze/
│   ├── tvare/           ← az emberek referenciafotói (Csoport/Név/fotók.jpg)
│   ├── soupisky/        ← csapatkeretek (Klub.csv: szám;név)
│   └── naucene/         ← amit a program a javításaidból tanult (ne töröld)
├── vstup/               ← alapértelmezett mappa a feliratozandó fotóknak (választhatsz mást)
├── hotovo/              ← minden futás áttekintése (_prehled.csv), ill. fotómásolatok
├── Zálohy/              ← adatbázis-mentések
├── Ke smazání/          ← az Ellenőrzésben törlésre jelölt fotók
├── export/              ← exportok a Photo Mechanichez és adatbázisfájlok megosztáshoz
├── program/             ← maga a program (frissítéskor egészében cserélődik)
└── nastaveni.txt        ← haladó beállítások (érzékenység)
```

A rejtett `.prostredi` (Python), `.nastroje` (exiftool) és `.aktualizace` (programállapot) mappákat ne töröld.

**Hová ír:** alapból a program **közvetlenül a JPEG-jeidbe** ír, akárcsak a Photo Mechanic – nem készülnek másolatok. Csak a metaadatok változnak, a kép nem. Ha kikapcsolod a *Közvetlenül a fotókba* kapcsolót, a feliratozott másolatok a `hotovo/<képaláírás neve>/` mappában jönnek létre.

---

## 4. Adatbázis: személyek, klubok, csoportok és pártok

Az **Adatbázis** rész fülei:

- **Személyek:** *+ Személy hozzáadása* (név, csoport, klub és mezszám, párt, tisztség és 3–10 arcfotó). Egy sorra kattintva szerkesztheted – átnevezés, más csoport vagy **átigazolás másik klubba**. Több embert kijelölve egyszerre szerkeszthetsz vagy törölhetsz. Ha új személyt adsz hozzá, és már van hasonló (ékezet nélkül, fordított sorrendben, elírással), a program rákérdez: **„Hasonló személy már van az adatbázisban“**. A táblázat fölött a **személyek száma** (saját / kollégáktól) és **Saját / Kollégáktól** szűrő. Oszlopnévre kattintva rendezhetsz; a **Méret** oszlop a lemezhelyet mutatja. A *Kijelöltek szerkesztése* egy személynél megnyitja az adatait, többnél előre kitölti a közös értékeket.
- **Több ember a képen:** ha a hozzáadott fotón több arc van, a program egymás mellett mutatja őket, és rákattintasz a helyesre. A többi arcot az adatbázisbeli másolatból kivágja és letakarja. A már mentett, több arcot tartalmazó fotókon sárga **2× arc** címke van. A választás után a program **a kép többi arcát** is felajánlja – írd be a nevet, és új személy jön létre.
- **Klubok:** létrehozás, átnevezés, törlés, játékoskeret, Photo Mechanic code replacements import és export (9. fejezet).
- A **Photo Mechanic kódok** a teljes szöveget is tartalmazhatják (`V31  kapus Jan Novák`) – a program a tiszta nevet és a tisztséget veszi át; a szám nélküli kódok (edzők) is betöltődnek. Névformátum **mint a Photo Mechanic kód** (`<pm>`). Keresés kód szerint (`V12`). A fotó feliratában már szereplő nevek az ismeretlen arcokhoz kerülnek. Az Ellenőrzésben a **🩺 Diagnosztikához** gomb csatolja a fotót.
- **Összevonás:** a kluboknál, csoportoknál és pártoknál *Összevonás* gomb. A csak kis/nagybetűben vagy ékezetben eltérő nevek automatikusan összevonódnak.
- **Ellenőrzés:** a fotóra kattintva arc nélküli személyt adhatsz hozzá; *Enter* = rendben és következő, *Esc* = vissza; *Mindenki figyelmen kívül* a közönséghez.
- **Keret jegyzőkönyvből** (oldalsáv): tölts fel fotót vagy PDF-et; a program elkészíti a Photo Mechanic kódokat, és felveheti a kereteket és a mérkőzés feliratát. Kedvenc feliratok (☆), javasolt személy fotói, számok a nevek után.
- **Csoportok:** alapból Politikusok, Jégkorong, Labdarúgás és Riport (mint a minták); továbbiak hozzáadhatók.
- **Pártok:** maguktól jönnek létre, ha egy személynél megadod; mindenkinél egyszerre átnevezhetők.
- **Megosztás:** megosztás a kollégákkal, mentés, export és import (10. fejezet).

A nevek **Keresztnév Vezetéknév** formában tárolódnak („NOVÁK Jan“ → „Jan Novák“). A törölt elemek a `databaze/kos` mappába kerülnek, onnan visszaállíthatók. Lent: adatbázisméret, *Adatbázis zsugorítása* és *Kuka ürítése*.

---

### Az alkalmazás nyelve és a feliratok nyelve

Ez két külön beállítás. Az **alkalmazás nyelvét** bal lent váltod (CZ / SK / EN / HU), a **feliratok nyelve** a *Beállítások → Saját adatok* alatt van. A tisztségek a közös adatbázisban nyelvenként külön vannak. A feliratba a felirat nyelvén megadott tisztség kerül; ha hiányzik, nem kerül be semmi, és a fotó ellenőrzésre kerül. Más nyelvet a program sosem használ. A személy szerkesztésénél: **Tisztség más nyelveken és a név alakja**.

---

## 5. Képaláírás szerkesztése

Az oldalsávban **Képaláírás szerkesztése** (vagy a *Fotók feliratozása* oldalon a *Szerkesztés* / *+ Új képaláírás* gomb).

**A képaláírás szövegét** írd meg a szokásos módon, és szúrd be a jelölőket:

- `<JMENA>` – nevek balról jobbra, pl. „(balról) Jan Novák (ANO) és Eva Malá (ODS)“,
- `<DATUM>` – a fotó készítésének dátuma szavakkal, többnapos eseménynél minden fotónál a helyes,
- `<MESTO>` – a város a fotóadatokból.

A `[[ ]]` közti szöveg kimarad, ha a program senkit sem ismer fel a fotón.

**Headline (cím):** mező a képaláírás szövege fölött; jelölőket is tartalmazhat. A szöveg a **Description / Caption** mező.

**Jelölőstílus** a szerkesztő jobb felső sarkában: `<JMENA>`, `%JMENA%`, `#JMENA#` vagy **Egyéni…** – karakter elé és mögé (pl. `$JMENA$`). A program minden stílust ért. (Kapcsos zárójelet `{ }` ne használj – azt a Photo Mechanic használja.)

**Nevek:**

- **Névformátum:** csak név; Jan Novák (párt); Jan Novák (tisztség / klub); Jan Novák (klub); tisztség Jan Novák; Jan Novák (klub, 17-es szám); **Jan Novák z HC Vítkovice Ridera** („klubból“); vagy **Egyéni** – saját formátum, pl. `polgármester <jmeno> (<strana>)`. Használható: `<jmeno>` (név), `<funkce>` (tisztség), `<klub>`, `<strana>` (párt), `<cislo>` (szám). Az üres adat az előtte álló kötőszóval együtt kimarad.
- **„(balról)“ és az „és“ kötőszó** – hogyan kezdődjön és kapcsolódjon a névsor.
- **Kire számít a program:** csoportok (Politikusok, Jégkorong…) vagy mindenki. Az arcokat azonban az adatbázis **minden** személyével összeveti: a képaláírás csoportjaiba tartozókat normál egyezésnél írja be, másokat (pl. politikust focimeccsen) csak nagyon biztos egyezésnél, különben az Ellenőrzésben felajánlja.
- **Meglévő felirat felülírása:** a fényképezőgép szövege vagy a régi felirat lecserélődik; a `<JMENA>`-t tartalmazó Photo Mechanic-felirat csak kiegészül.

**Mezszámok (sport):** kapcsoló a Csapatok és mezszámok kártyán. Jégkorongnál, labdarúgásnál és más sportoknál kapcsold be, és add hozzá mindkét csapatot; politikánál, riportnál hagyd kikapcsolva. A mez színe dönt, ha mindkét csapatnak ugyanaz a szám van: válaszd a listából, kattints a **körre**, vedd fel a **💧 pipettával**, vagy hagyd **Automatikus**-on.

**Fotóadatok** (mint a Photo Mechanicban): város, megye, ország, forrás, szerző, copyright, sürgősség, **kulcsszavak** és **Special Instructions** (utasítások a szerkesztőségnek). Az üres mezők nem változnak. Az üres szerzőt, copyrightot és forrást a *Saját adatok* tölti ki.

**Ügynökségi mezők** (AP, EPA…) állandók: szerző beosztása, Credit, Caption Writer, Title, Job ID, kategóriák és országkód. A fotó egyedi azonosítói nem kerülnek át. **English AP** dátumstílus = „Thursday, Dec. 10, 2026“.

**További mezők:** ha a Photo Mechanicben további mezőket használsz (Headline, Sublocation, Job ID, Credit…), add hozzá a *+ Mező hozzáadása* gombbal. Ha betöltöd egy kolléga .XMP sablonját, a további mezői maguktól megjelennek. Csak IPTC/XMP szöveges mezők írhatók.

**Dátum nyelve:** a szerkesztő jobb felső sarkában. Alapértelmezés: az alkalmazás nyelve.

**Minták:** Politika, Jégkorong, Labdarúgás és **Riport** (minden más – csak név vagy „Jan Novák klubból“). Nyisd meg a mintát, módosítsd, és mentsd új néven. A minták az alkalmazás nyelvén vannak – nyelvváltáskor a nem módosított minták az új nyelvűre cserélődnek.

**Kedvenc értékek:** a Város, Megye, Ország és Forrás mezőknél kattints a ☆-ra – az érték elsőként jelenik meg. Ismert város kiválasztásakor a megye és az ország kitöltődik. Új képaláírás a kedvencekből vagy az utolsóból veszi át a megyét, országot, forrást.

**Félkész képaláírás:** a szerkesztő megjegyzi, amit írsz – az alkalmazás bezárása után is. A *Módosítások elvetése* visszaállítja a mentett állapotot.

**Alapértelmezett képaláírásom** (*Beállítások → Saját adatok*): töltsd fel a Photo Mechanic sablonodat (.XMP), és minden új képaláírás a te stílusodban töltődik ki.

---

## 6. Fotók feliratozása

1. Válaszd ki a **Képaláírást** és a **Fotók** mappát – kattints a mappa útvonalára (vagy *Mappa kiválasztása…*). A fotókat pl. Lightroom-exporttal tedd bele.
2. **1. lépés · Betöltés és felismerés:** a program betölti a fotókat a kiválasztott mappából, és megmutatja, ki van rajtuk. **Még semmit sem ír be** (a kártyákon NINCS BEÍRVA jelzés).
3. Szükség esetén javíts az **Ellenőrzésben** (7. fejezet).
4. **2. lépés · Feliratok beírása:** beírja a képaláírást, neveket és adatokat – a javításaiddal együtt. Az 1. lépés kihagyható, rögtön ide is kattinthatsz.

Az eredmények alatt a **mi a következő** panel: *Ellenőrzés*, *Feliratok beírása*, *🔎 Újrafelismerés* (ha közben új embereket adtál hozzá), *↻ Frissítés*.

**Mappa figyelése:** ha be van kapcsolva és az alkalmazás fut, minden új fotó, amelyet a mappába mentesz (pl. folyamatos Lightroom-export egy hosszabb eseményen), néhány másodpercen belül **magától felismerésre és feliratozásra kerül** – beavatkozás nélkül. A bizonytalan fotók KONTROLA kulcsszót kapnak.

**A már feliratozott fotókat is:** alapból kihagyja őket; kapcsold be, ha újra akarod készíteni a feliratokat (pl. új személyek hozzáadása után).

Hogyan dönt a program: biztos arc → a név beíródik; mezszám a keretben egyértelmű csapattal → beíródik; bizonytalan arc → nem íródik be, a fotó **KONTROLA** jelölést kap; arc és szám ellentmond → az arc nyer, a fotó KONTROLA jelölést kap. A nevek balról jobbra sorakoznak, a háttérben állók kimaradnak. Az okok a `hotovo/<képaláírás>/_prehled.csv` fájlban is.

---

## 7. Ellenőrzés

Azok a fotók, amelyeknél a program bizonytalan volt (piros pont az **Ellenőrzés** mellett):

1. Kattints a fotóra – keretek az arcok körül (zöld = felismert, narancs = dönts, szaggatott = háttér).
2. **Kattints egy arcra** → „Ki ez?“: *Igen, ő …*, *Keresés az adatbázisban* (ékezet nélkül is működik), *Új személy*, *Kihagyás*, *Név eltávolítása*.
3. A fotó **azonnal javul** (betöltött fotóknál az előnézet javul, és a 2. lépésben íródik be), a program megjegyzi az arcot.
4. **Egyszer döntesz, mindenhol javul:** a program azonnal keresi az illetőt a többi ellenőrizendő fotón is. Kézzel: *🔎 Ellenőrizendő fotók újrafelismerése*.
5. **Felesleges fotók:** ✕ a kártyán → *Áthelyezés: „Ke smazání“* (magad törlöd) vagy *Csak eltávolítás a listából*. A program magától soha nem töröl fotót.

---

## 8. Tanulás

A program minden ellenőrzési döntésből magától tanul. A **Tanulás** oldal emellett felajánlja, mit tanulhat még – haladj fentről lefelé:

1. **Ki ez? – ismétlődő ismeretlen arcok.** A program csoportosítja a több fotón látott, de ismeretlen arcokat. Írd be a nevet és kattints a *Mentés* gombra – a név bekerül az összes fotóba, és legközelebb felismeri. Új személyt azonnal létrehoz. Ha nem tudod, kattints a *Nem tudom* gombra.
2. **Javítva a Photo Mechanicben.** Ha feliratozás után a PM-ben módosítottad a neveket: *Javított fotók keresése*, majd *Tanulás ezekből a fotókból*.
3. **Kevés fotóval rendelkezők.** A *Fotók hozzáadása* megnyitja a személyt – adj hozzá 3–10 arcfotót.

Fent összesítés: hány embert ismer, hány arcot tanult, hány tévedést jegyzett meg, hány fotó vár ellenőrzésre.

---

## 9. Photo Mechanic (import / export)

- **Sablon (.XMP):** *Képaláírás szerkesztése → Mentés PM-sablonként* létrehozza az `export/<képaláírás>.XMP` fájlt (a PM-ben: *Metadata Template → Load*). A *Képaláírás betöltése PM-ből* átveszi a feliratot, kulcsszavakat és mezőket a sablonodból vagy egy feliratozott fotóból.
- **Code Replacements:** *Adatbázis → Klubok → Import PM-ből / Export PM-hez* (pl. `=v17=` → Jan Novák). A **kódjel** (pl. `/v17/`) ugyanott állítható.

---

## 10. Megosztás a kollégákkal, mentés

*Adatbázis → Megosztás*

**Mi megosztott:** a személyek adatbázisa – nevek, csoport, párt, tisztség, arckivágások, tanult arcok, keretek. **Nem megosztott:** a fotók és feliratuk.

**Automatikusan privát GitHubon** (Közös adatbázis kártya):

1. A tároló előre ki van töltve (`kvbgcvh2dt-maker/popisky-databaze`, privát).
2. **Nevem a megosztásban** – minden kollégának más.
3. **Hozzáférési token** (`github_pat_…`) – a kezelőtől kapod. Mentés, majd *Kapcsolat ellenőrzése*.

A program ezután magától szinkronizál: **indításkor**, **15 percenként** letölti a kollégák újdonságait, **a változásod után egy percen belül** feltölti, és **bezáráskor** feltölti az utolsó változásokat. Ha az alkalmazás nem fut, nincs szinkronizálás – a következő indításkor pótolja. Azonnal a bal alsó **☁️** ikonra kattintva szinkronizálhatsz.

Semmi sem íródik felül, az adatbázisok kiegészítik egymást. A mindenkire érvényes átnevezést, összevonást és törlést a **kezelők** végzik (11. fejezet); mások javaslatot küldenek.

**Haladó – nem megosztott személyek:** a listán szereplőket nem küldjük el a kollégáknak (az átnevezésüket sem). Amit a kollégák korábban megkaptak, náluk marad.

**Fájlként:** az *Adatbázis exportálása* `.zip`-et készít – válassz csoportokat és klubokat, vagy egy kattintással **Mind**; az *Adatbázisfájl kiválasztása…* előnézetet mutat, majd *Összevonás*.

**Mentés:** az *Adatbázis mentése* mindent (arcok, keretek, tanult adatok, képaláírások, beállítások) a `Popisky/Zálohy` mappába ment; a program naponta egyszer magától is ment (az utolsó 3 marad). A *Visszaállítás mentésből…* visszahozza az állapotot – a jelenlegit előtte elmenti. Időnként másold a mentést külső lemezre.

*Hozzáférési token létrehozása (kezelő):* GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token (közvetlenül: github.com/settings/personal-access-tokens/new). *Repository access:* csak `popisky-databaze`; *Permissions → Contents:* **Read and write**.

---

## 11. Kezelés (kezelők)

Az oldalsáv **Kezelés** része (Adatbázis szerkesztése, Statisztika) rejtett – csak a kezelők látják.

- **Hogyan lehetsz kezelő:** *Beállítások → Szerepem a közös adatbázisban*. A **fő kezelő** egyszer igazolja magát a `Popisky-soukromy-klic.pem` kulccsal. A **kolléga** a *Kezelői jog kérése* gombra kattint (a megosztásnak beállítva kell lennie). Ha bármely kezelő jóváhagyja, a kolléga alkalmazása egy percen belül felajánlja az **újraindítást**, és megjelenik a Kezelés rész.
- A kollégának **nem kell külön kulcs** – ugyanaz a hozzáférési token elég. Az aláírókulcsot az alkalmazás maga hozza létre.
- **Eltávolítás:** az *Adatbázis szerkesztése → Kezelők* részben bármely kezelő eltávolíthat helyettest; a fő kezelő nem távolítható el. További javításait senki sem fogadja el; a korábbiak a *Javítások története* részben visszavonhatók.
- A **kezelői javítások mindenkinél érvényesülnek**, mások **javaslatot** küldenek. **Lehetséges duplikátumok**, **Javítások története**.
- **Statisztika:** fent az aktuális állapot – személyek a közös és a saját adatbázisban, kollégák (és ki használ régebbi verziót), ellenőrzésre váró fotók, méret a GitHubon, utolsó szinkronizálás. Lent használat időszakonként, grafikon, csoportok és kollégák táblázata. Az utolsó ismert állapot azonnal megjelenik.
- **Személyek a közös adatbázisban** (Adatbázis szerkesztése): mindenki, akit a kollégák megosztanak, ki és hány fotóval.

Minden javítás **digitálisan aláírt** a kezelő kulcsával.

---

<!-- jen-spravci -->
### Kezelés telefonról (iPhone)

*Adatbázis szerkesztése → Kezelés telefonról → Telefon összekapcsolása* QR-kódot mutat. iPhone-on olvasd be a Kamerával, nyisd meg Safariban, majd *Megosztás → Főképernyőhöz adás*. A telefonos javítások javaslatként mennek el – a kezelő Macje a szinkronizáláskor aláírja és kiküldi őket. Az adminisztrátori kulcs sosem kerül a telefonra.

<!-- /jen-spravci -->
---

### Ha valami nem működik – diagnosztika

*Beállítások → Diagnosztika a támogatáshoz → Diagnosztika létrehozása* egy `Popisky-diagnostika-….zip` fájlt készít – küldd el a fejlesztőnek. Hozzáférési kulcsokat nem tartalmaz.

---

## 12. Frissítések és modellek

*Beállítások → Frissítések*

- A program figyeli az új verziókat (néhány óránként, futás közben is) és előkészíti őket; a következő indításkor lépnek életbe, vagy azonnal az *Újraindítás és befejezés* gombbal.
- Minden frissítés **digitálisan aláírt** és ellenőrzőösszeggel ellenőrzött, csak https-en töltődik le.
- **A kihagyott verziók nem gond** – minden frissítés a teljes programot tartalmazza. Indítás után látod az összes kihagyott verzió **újdonságait** (előzmények: *Beállítások → Bemutató → Újdonságok*).
- Ha az új verzió nem indul el, az indító visszaállítja az előzőt. Az adataidat a frissítés soha nem módosítja.
- *Felismerő modellek:* az arcmodell cseréje – a program mindent újraszámol, és vissza lehet váltani.
- **Új modellek:** ha jobb felismerő modell jelenik meg, a frissítéssel együtt érkezik (aláírva). Az alkalmazás mindenkinél letölti, és az *Újdonságok* ablakban értesülsz róla.

---

## 13. Beállítások

- **Saját adatok:** szerző, copyright és forrás (szerkesztőség vagy ügynökség) – minden fotóba bekerül, hacsak a képaláírás mást nem ad meg. **Alapértelmezett képaláírásom** .XMP-ből.
- **Írás a fotókba**, **nyelv**, **bemutató**, **újdonságok**, **Alkalmazás újraindítása**, **Alapbeállítások**.
- **Lemezterület:** mi mennyit foglal és *Hely felszabadítása* (törli az előző programverziót, az eszközök dokumentációját és a régi naplókat – fotókat, adatbázist, mentéseket soha). A méret nagy részét a Python a könyvtárakkal (~150 MB) és a modellek (~40 MB) adják.
- **Szerepem a közös adatbázisban** (kezelői kérés).
- Haladó beállítások a `nastaveni.txt` fájlban: felismerési érzékenység (`JISTA_SHODA`, `MOZNA_SHODA`), a rekordok megőrzési ideje (`ZAZNAMY_DNU`) és mások.

---

## 14. Adatvédelem és biztonság

**Az adataid:** az arclenyomatok biometrikus adatok. A `databaze/` mappában vannak (csak a te macOS-fiókod férhet hozzá) és – ha bekapcsolod a megosztást – a kollégák privát tárolójában. Egy személyt az alkalmazásban törölhetsz; a kezelő mindenkinél törli.

**A program:**

- Az ablak csak a Macen belül (127.0.0.1) kommunikál a programmal, a böngészőben megnyitott weboldalak nem érik el: minden indításkor véletlen titkos kulcs, a cím és az eredet ellenőrzése, szigorú oldalbiztonsági szabályzat. Minden felület rosszindulatú adatokkal tesztelt.
- A frissítések és a kezelői javítások digitálisan aláírtak; a hálózatról minden csak https-en, ellenőrzött tanúsítvánnyal érkezik.
- A csomagokat (adatbázis, mentések, frissítések) veszélyes útvonalak, „zip-bombák“ és óriásfájlok ellen ellenőrzi. Csak valódi JPEG-eket dolgoz fel (más fájlra mutató hivatkozásokat nem).
- A megosztási token és a kezelő aláírókulcsa a **macOS Kulcskarikában** van.
- A program magától soha nem töröl fotót, és nem nyit meg programokat vagy szkripteket.

**Amire neked kell figyelned:** a `Popisky-soukromy-klic.pem` privát kulcsot és a GitHub-tokent soha ne tedd közzé; a tokent csak megbízható kollégáknak add, és ha kiszivárog, töröld a GitHubon és készíts újat. Az alkalmazás nincs aláírva az Apple-nél (ehhez fizetős Apple Developer fiók kell), ezért a telepítés oldja fel – a telepítőt csak a kezelőtől fogadd el.

---

## 15. Ha valami nem működik

- Írj az **info@lukaskabon.cz** címre (az alkalmazásban *Beállítások → Névjegy → E-mail írása*).
- Csatold a Popisky mappából a `.aktualizace/aplikace.log` és `.aktualizace/spoustec.log` fájlokat (rejtett fájlok a Finderben: ⌘⇧.).
- Gyakran segít a *Beállítások → Program → Alkalmazás újraindítása*.
