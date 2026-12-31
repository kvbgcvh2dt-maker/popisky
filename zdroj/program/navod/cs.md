# Popisky – automatické popisky fotek s rozpoznáním osob

© 2026 Lukáš Kaboň · **info@lukaskabon.cz** – chyby, nápady i dotazy piš sem (v aplikaci: *Nastavení → O aplikaci → Napsat e-mail*, verze programu se do e-mailu doplní sama).

Návod v dalších jazycích: `NAVOD_EN.md` (English), `NAVOD_SK.md` (slovensky), `NAVOD_HU.md` (magyar).

Program na Macu najde na fotkách (JPEG) lidi, pozná je podle **tváře** nebo **čísla dresu** a jejich jména doplní do připraveného popisku. Popisek, jména (IPTC *Person Shown*), klíčová slova a další údaje zapíše přímo do souboru, takže je hned uvidí Photo Mechanic.

**Co zůstává u tebe a co se sdílí**

- Rozpoznávání běží přímo v tvém Macu. **Fotky ani jejich popisky se nikam neposílají.**
- Pokud zapneš **sdílení s kolegy**, posílá se do soukromého repozitáře na GitHubu **databáze lidí**: jména, skupina, strana a funkce, malé výřezy tváří, naučené tváře a soupisky klubů. Díky tomu kolegové poznají stejné lidi. Vybrané osoby můžeš ze sdílení vyloučit (kapitola 10).
- Program se připojuje k internetu ještě kvůli **aktualizacím** (jen stahuje podepsané balíčky z GitHubu).

---

## Co program umí – přehled

| Co | Kde | Kapitola |
|---|---|---|
| Pozná lidi podle **tváře**, sportovce i podle **čísla a příjmení na dresu** | automaticky | 6 |
| Doplní do popisku **jména zleva doprava**, datum, město, funkci, stranu nebo klub | Upravit popisek | 5 |
| Zapíše popisek, jména (*Person Shown*), klíčová slova a pole agentur **přímo do JPEGu** – Photo Mechanic je hned vidí | Popsat fotky | 6 |
| **Hlídá složku** – fotky exportované během focení popíše sám | Popsat fotky | 6 |
| **Kontrola** nejistých fotek: klik na tvář, klik do fotky (člověk zády), klávesy Enter / Esc / → | Kontrola | 7 |
| **Nový člověk přímo z fotky** – napíšeš jméno, Enter; v Databázi je pak oranžově *NOVÝ*, dokud ho nedoplníš | Kontrola, Databáze | 7, 4 |
| **Učí se** z každé opravy, nabízí opakující se neznámé tváře a opravy z Photo Mechanicu | Učení | 8 |
| Databáze lidí, **sportů** (týmové i individuální), klubů a týmů, skupin a stran; **sloučení** duplicit | Databáze | 4 |
| **Code Replacements** z Photo Mechanicu – import, export, jména v popisku přesně jako v kódech | Databáze → Kluby a týmy | 9 |
| **Soupiska ze zápisu o utkání** – z fotky nebo PDF zápisu připraví kódy a soupisky | Soupiska ze zápisu | 9 |
| **Sdílení databáze** s kolegy přes soukromý GitHub, zálohy | Databáze → Sdílení | 10 |
| Správci: opravy pro všechny, statistiky, správa z iPhonu | Správa | 11 |
| **Nahlášení problému** správci jedním klikem (s diagnostikou), **automatické aktualizace** | Nastavení | 11, 12 |
| Čtyři jazyky programu (CZ / SK / EN / HU) a samostatně jazyk popisků | vlevo dole, Nastavení | 2, 4 |

**Nejrychlejší začátek:** projdi průvodce (otevře se sám, jinak **?** vlevo dole) → v *Upravit popisek* si vyber vzor a ulož popisek → v *Popsat fotky* vyber složku a klikni *Načíst a rozpoznat* → v *Kontrole* doplň, koho program nepoznal → *Zapsat popisky do fotek*.

---

## 1. Instalace (jednou)

1. Rozbal ZIP, například do složky Dokumenty. Složku `Popisky` pak už nepřesouvej, a pokud ano, spusť instalaci znovu.
2. Otevři aplikaci **Terminál** (Spotlight → „Terminál“) a napiš `bash ` (s mezerou na konci).
3. Přetáhni do okna Terminálu soubor **Instalace.command** a zmáčkni Enter.
4. Instalace trvá pár minut. Stáhne Python, knihovny a exiftool (ověří jeho kontrolní součet) a vytvoří aplikaci **Popisky.app**. Na konci se okno Terminálu samo zavře.

Pak Popisky.app spouštěj dvojklikem (běží bez okna Terminálu) a můžeš si ji přetáhnout do Docku. Potřebné: macOS 12 nebo novější, internet při instalaci. Rychlejší je Mac s čipem M1 a novějším.

Při prvním spuštění se ukáže **průvodce**: co program umí, tvoje údaje (jméno, copyright, zdroj), databáze, popisky, sport a soupisky, popisování, Kontrola a sdílení. Na konci můžeš spustit **prohlídku**, která ti ukáže tlačítka přímo v aplikaci (šipkami → / ← dál a zpět, Esc konec). Obojí spustíš kdykoli znovu přes **?** vlevo dole nebo *Nastavení → Průvodce*.

---

## 2. Okno a ovládání

- **Okno** se poprvé otevře na zhruba 90 % obrazovky. Když ho zvětšíš, zmenšíš nebo posuneš, program si to zapamatuje.
- **Boxy** na všech stránkách můžeš **sbalit** (▾ vpravo nahoře v boxu) nebo **přetáhnout** jinam (úchyt ⋮⋮). Rozložení se pamatuje.
- **Jazyk** přepneš vlevo dole: **CZ / SK / EN / HU**.
- **Vzhled** – světlý ☀, podle systému ◐ nebo tmavý ☾ – přepneš vlevo dole pod jazykem.
- Vlevo dole vidíš stav programu a stav sdílení (když je zapnuté): během synchronizace se točí **⟳ Synchronizuji…**, po dokončení naskočí zelené **✓ Synchronizováno právě teď** a pak **Synchronizováno před …**. Kliknutím synchronizuješ hned.
- **Tečky v bočním panelu:** u *Kontroly* = fotky čekají na kontrolu, u *Databáze* = noví lidé k doplnění, u *Nastavení* = připravená aktualizace.
- *Nastavení → Program*: **Restartovat aplikaci** a **Výchozí nastavení** (vrátí prahy rozpoznávání, zobrazení, velikost okna a rozložení boxů; tvoje údaje, databáze, popisky a sdílení zůstanou).

---

## 3. Složky

```
Popisky/
├── Popisky.app          ← aplikace (vznikne instalací)
├── akce/                ← uložené popisky (text, formát jmen, týmy, údaje do fotky)
├── databaze/
│   ├── tvare/           ← referenční fotky lidí  (Skupina/Jméno/fotky.jpg)
│   ├── soupisky/        ← soupisky týmů (Klub.csv: číslo;jméno)
│   └── naucene/         ← co se program naučil z tvých oprav (nemazat)
├── vstup/               ← výchozí složka s fotkami k popsání (můžeš vybrat jinou)
├── hotovo/              ← přehled každého popisování (_prehled.csv), případně kopie fotek
├── Zálohy/              ← zálohy databáze
├── Ke smazání/          ← fotky, které jsi v Kontrole označil ke smazání
├── export/              ← exporty pro Photo Mechanic a sdílení databáze souborem
├── program/             ← samotný program (při aktualizaci se vymění celý)
└── nastaveni.txt        ← pokročilé nastavení (citlivost)
```

Skryté složky `.prostredi` (Python), `.nastroje` (exiftool) a `.aktualizace` (stav programu) nemaž.

**Kam se zapisuje:** ve výchozím nastavení program zapisuje **přímo do tvých JPEGů**, stejně jako Photo Mechanic – nevznikají kopie. Mění se jen metadata, ne obraz. Když přepínač *Zapisovat přímo do fotek* vypneš, popsané kopie vzniknou v `hotovo/<název popisku>/`.

---

## 4. Databáze: lidé, sporty, kluby, skupiny a strany

**Lidé** jsou v **galerii tváří**: karta s fotkou, funkcí, klubem, číslem dresu a velikostí. Štítek ukazuje počet fotek, „naučeno“, nebo oranžové **bez fotky**. Vlevo je panel: rychlé filtry (*Všichni, Bez fotky, Od kolegů, Moji, Nově přidaní*), **skupiny a sporty** s počty lidí a **kolik databáze zabírá** (s odkazem *Zmenšit databázi*). Tlačítko **Označit vše** vybere všechny lidi podle aktuálních filtrů (třeba celý klub) a *Upravit vybrané* jim hromadně nastaví skupinu, sport nebo klub. Lištu „X lidí nemá fotku tváře“ zavřeš ✕ – vrátí se, až lidí bez fotky přibude. **Kliknutím na kartu klubu** (záložka Kluby a týmy) se otevře soupiska všech jeho lidí; správce na kartě vidí i to, kdo klub vytvořil. Nad kartami upozornění „N lidí nemá fotku tváře“ s tlačítkem *Zobrazit je*. Klik na kartu otevře osobu; zaškrtnutím v rohu karty vybereš víc lidí pro hromadnou úpravu. Přepínač **Mřížka / Tabulka** vrátí klasickou tabulku se všemi sloupci (program si volbu pamatuje).

**Kluby a týmy** jsou karty: barevný pruh, počet hráčů a velikost, miniatury tváří, lišta **Pozná podle tváře X z Y** (zelená / oranžová / červená – kde chybí fotky), sport, zkratka pro PM s výsledným kódem a tlačítka *Hráči* a *Export pro PM*. Když zkratku změníš (např. L → C, protože L má už jiný klub), kódy hráčů s číslem se změní hned (C17); v Photo Mechanicu pak nahraj nový *Export pro PM*. Přejmenovat, sloučit a smazat je pod **⋯**, aby se nedalo kliknout omylem.

**Jak to do sebe zapadá**

- Každý člověk patří do jedné **skupiny**. Skupina je buď **sport** (Hokej, Tenis…), nebo jiná skupina (Politici, Reportáž). Podle skupin popisek ví, koho na fotkách čekat.
- **Týmový sport** (hokej, fotbal, volejbal, para hokej) má **kluby a týmy** se soupiskou: čísla dresů, kódy pro Photo Mechanic. Hráč má klub a číslo.
- **Individuální sport** (tenis, atletika, plavání) nic dalšího nepotřebuje – stačí jméno a fotky. Klub (oddíl) vyplnit můžeš, číslo není potřeba.
- Každý klub patří k **jednomu sportu**. Když člověku vybereš klub, skupina (sport) se doplní sama.

| Sport | Druh | Klub | Číslo dresu |
|---|---|---|---|
| Hokej, Fotbal, Volejbal, Para hokej | týmový | ano, se soupiskou | ano |
| Tenis, Atletika, Plavání | individuální | nepovinný (oddíl) | není potřeba |
| Politici, Reportáž | ostatní | – | – |

Sekce **Databáze** má záložky:

- **Osoby:** *+ Přidat osobu* (jméno, skupina, klub a číslo dresu, strana, funkce a 3–10 fotek tváře). Kliknutím na řádek osobu upravíš – přejmenování, jiná skupina i **přestup do jiného klubu**. Víc lidí najednou upravíš nebo smažeš přes zaškrtnutí. Když zakládáš novou osobu a podobná už existuje (bez diakritiky, obráceně, s překlepem), program se zeptá **„Podobná osoba už je v databázi“**. Nad tabulkou je **počet osob** (moje / od kolegů) a filtr **Moje / Od kolegů**. Tabulka má vlastní rolování a hlavička se sloupci zůstává nahoře; u velké databáze se ukazuje po 200 řádcích (*Zobrazit další*), hledání a *Vybrat vše* ale pracují s celou databází. Kliknutím na název sloupce řadíš (třeba podle počtu fotek nebo velikosti); sloupec **Velikost** ukazuje, kolik osoba zabírá na disku. *Upravit vybrané* u jedné osoby otevře její údaje, u více osob předvyplní, co mají společné; po hromadné úpravě zrušíš výběr tlačítkem **Hotovo ✓**. Filtry vrátíš jedním klikem **✕ Zrušit filtry**. Hledat jde podle jména i podle kódu z Photo Mechanicu (`V12`).
  - **Z jakých fotek se učí:** v okně osoby jsou nahoře *Fotky tváře* (základní fotky, které přidáš ty nebo Kontrola) a pod nimi **Naučeno z popsaných fotek** – malé výřezy tváří, které si program uložil sám z hotových fotek (zelené) a omyly, které už neudělá (červené, *tohle není on*). Porovnává se vším najednou. Výřezy leží v databázi zvlášť (`databaze/naucene`), proto je jich víc než základních fotek. Když se naučil někoho jiného, najeď na výřez a ✕ ho zapomene – počet „naučeno“ i rozpoznávání se upraví hned.
  - **Fotka v přehledu:** v okně osoby najeď na fotku tváře nebo naučený výřez a klikni na **★** – ta se bude ukazovat na kartě v galerii (zvýrazněná oranžově). Když člověk nemá žádnou fotku tváře, karta ukáže naučenou tvář.
  - Stejný člověk ve dvou skupinách (po starších verzích nebo sdílení) se při startu sám sloučí do jedné složky – počet fotek v Databázi pak sedí s tím, co vidíš v okně osoby.
- **Noví lidé k doplnění:** člověk, kterého přidáš v Kontrole, je v seznamu **nahoře oranžově se značkou NOVÝ · doplň** (po najetí myší uvidíš, kdy, u kterého popisku a na které fotce vznikl). Nad tabulkou je řádek s počtem nových, *Zobrazit jen nové* a *Všechny jsou v pořádku*; ve filtru *Nově přidaní*. Klikni na řádek, doplň klub, číslo nebo funkci a ulož – značka zmizí. Když není co doplnit, stačí **✓** u jména. Značka je jen u tebe, kolegům se nesdílí.
- **Přestup hráče (2.8.4):** v okně hráče tlačítko *Přestup…* vedle pole Klub, pro víc hráčů najednou vyber hráče v seznamu a dej *Přestup…* v liště dole. Vyber nový klub; číslo je předvyplněné – když ho v novém klubu už někdo má, program to hned ukáže i s nejbližšími volnými čísly (prázdné číslo = bez čísla, např. trenér). Vedle uvidíš nový kód pro Photo Mechanic (=V49= → =H9=). Po *Provést přestup* je dole tlačítko *Vrátit* (vrátí i původní číslo). Hráč zmizí ze soupisky starého klubu, kód pro PM se změní, přestup se pošle kolegům; když má nový klub jiný sport, hráč se přesune i do skupiny toho sportu.
- **Kódy pro Photo Mechanic (2.8.4):** kód hráče se vždy skládá ze zkratky klubu a čísla v soupisce. Změna čísla (v okně, přestupem, z názvu fotky 34_Jméno_Příjmení.jpg, od kolegy), oprava jména i změna zkratky klubu se do Exportu pro PM a do souborů v *export/Code replacements* propíše hned – i u trenérů (VVT → VITT). Import CR z PM do klubu, který už existuje, hráče doplní a nic nesmaže (trenéři a lidé bez čísla zůstanou); jména bez diakritiky spáruje s těmi, která už v databázi jsou, a zkratku klubu nepřepíše.
- **Fotka s víc lidmi:** když na přidané fotce program najde víc obličejů, ukáže je vedle sebe. Klikni na ten, který k osobě patří (zezelená – *Ponechat*, ostatní zčervenají – *Odstraní se*), a potvrď **Ponechat vybraný obličej**. Když je fotka celá špatná, **Smazat celou fotku**. U uložené fotky otevřeš výběr žlutým štítkem *2× obličej*; ✕ i *Smazat celou fotku* mažou hned (do koše databáze). Ostatní obličeje se z kopie v databázi vyříznou a zakryjí (tvoje originální fotka se nemění). U fotek, které už v databázi jsou a mají víc obličejů, je žlutý štítek **2× obličej** – kliknutím vybereš správný. Takové fotky se do výběru nezmenšují. Po výběru program nabídne i **ostatní obličeje z fotky**: napiš u nich jméno a založí se další osoba (nebo se fotka přidá osobě, která už v databázi je). Bez jména se obličej nepoužije.
- **Kluby a týmy:** *+ Nový klub / tým* (název a sport), přejmenovat, smazat, soupiska hráčů, import a export code replacements pro Photo Mechanic (kapitola 9). Ve sloupci **Sport** vybereš, k jakému sportu klub patří; seznam jde filtrovat podle sportu. Když sport u klubu chybí, program ho odhadne podle hráčů a ukáže ho jako *Hokej – odhad*. Potvrdíš ho tlačítkem **✓** vedle, výběrem sportu, nebo všechny naráz tlačítkem *Potvrdit všechny odhady*.
- **Sloučit:** u klubu, skupiny i strany je tlačítko *Sloučit* – vybereš, s čím se má spojit, a který název zůstane. Nic se nesmaže: hráči se spojí do jedné soupisky (při stejném čísle platí klub, který zůstane), u skupin se spojí i fotky téhož člověka. Názvy lišící se jen velkými písmeny nebo diakritikou („HC Vitkovice ridera“ a „HC Vítkovice Ridera“) program spojí sám při spuštění. Když mají dva kluby většinu stejných hráčů, program je nabídne ke sloučení a import z Photo Mechanicu je spojí rovnou.
- **Skupiny a sporty:** standardně sporty Hokej, Fotbal, Volejbal, Para hokej (týmové), Tenis, Atletika, Plavání (individuální) a skupiny Politici a Reportáž. Další sport nebo skupinu přidáš tlačítkem *+ Nová skupina / sport* a ve sloupci **Druh** zvolíš *Týmový sport*, *Individuální sport* nebo *Ostatní*. Skupinu nebo sport, který nepotřebuješ, můžeš smazat (lidi přesuneš jinam).
- **Strany:** vzniknou samy, když stranu napíšeš u osoby; jdou přejmenovat u všech najednou.
- **Sdílení:** sdílení s kolegy, záloha, export a import (kapitola 10).

Jména se ukládají ve tvaru **Jméno Příjmení** (např. „NOVÁK Jan“ se přepíše na „Jan Novák“). Smazané věci se přesouvají do `databaze/kos`, odkud je jde vrátit. Dole je velikost databáze, *Zmenšit databázi* a *Vysypat koš*.

---

### Jazyk programu a jazyk popisků

Jsou to dvě různá nastavení. **Jazyk programu** (menu a tlačítka) přepneš vlevo dole: CZ / SK / EN / HU. **Jazyk popisků** je v *Nastavení → Moje údaje*. Program tak můžeš mít česky a popisky psát anglicky pro agenturu. Jednotlivý popisek může mít i vlastní jazyk (*Upravit popisek → Jazyk popisku*), třeba Deník česky a AP anglicky.

**Funkce osob jsou ve společné databázi pro každý jazyk zvlášť** („předseda vlády“ / „Czech Prime Minister“ / „predseda vlády“ / „miniszterelnök“). Do popisku se vezme funkce v jazyce popisku. Když v něm chybí, **nedá se tam nic** a fotka se označí ke kontrole („chybí funkce (EN)“). Jiný jazyk se nikdy nepoužije. Při synchronizaci s kolegy se doplňuje každý jazyk zvlášť, takže tvoje česká funkce se anglickou kolegy nepřepíše a naopak.

V úpravě osoby je pod funkcí rozbalovací část **Funkce v dalších jazycích a podoba jména**. Jméno pro jazyk vyplň jen tam, kde se píše jinak (třeba maďarsky „Babiš Andrej“). Filtr **Chybí funkce (EN)** ukáže, komu funkce v tvém jazyce chybí. Funkce ze starších verzí dostaly jazyk automaticky; když je některá ve špatném jazyce, označ osoby a v *Upravit vybrané* použij **Funkce je zadaná ve špatném jazyce – přesunout**.

---

## 5. Upravit popisek

V bočním panelu **Upravit popisek** (nebo na stránce *Popsat fotky* tlačítko *Upravit* / *+ Nový popisek*).

**Text popisku** napiš jako obvykle a vlož značky:

- `<JMENA>` – jména zleva doprava, např. „(zleva) Jan Novák (ANO) a Eva Malá (ODS)“,
- `<DATUM>` – datum pořízení fotky slovy („8. prosince 2026“), u vícedenní akce u každé fotky to správné,
- `<MESTO>` – město z údajů do fotky.

Příklad: `Modernizace areálu Tatra Trucks, <DATUM>, <MESTO>. [[Na snímku <JMENA>.]]` → „Modernizace areálu Tatra Trucks, 8. prosince 2026, Kopřivnice. Na snímku (zleva) Jan Novák (ANO).“ Text v `[[ ]]` se vynechá, když na fotce program nikoho nepozná.

**Headline (titulek):** pole nahoře nad textem popisku; může obsahovat i značky (např. „Návštěva prezidenta, <MESTO>“). Zapíše se do XMP i IPTC jako v Photo Mechanicu. Text popisku je pole **Description / Caption**.

**Styl značek** zvolíš nahoře vpravo v editoru: `<JMENA>`, `%JMENA%`, `#JMENA#` nebo **Vlastní…** – vybereš si znak před a za (např. `$JMENA$`, `«JMENA»`). Program rozumí všem stylům, takže fungují i starší popisky. (Složené závorky `{ }` nepoužívej – ty používá Photo Mechanic.)

**Jména:**

- **Formát jména** vybíráš z dlaždic s hotovou ukázkou, rozdělených podle druhu akce:
  - *Sport:* **Kód z Photo Mechanicu** (doporučeno – text přesně jako v Code Replacements, např. „brankář Jan Novák z Vítkovic“), **Jméno z klubu** („Jan Novák z HC Vítkovice Ridera“), Jméno (klub, č. číslo), Jméno (klub), Jméno (klub, no. číslo) – anglicky.
  - *Politika a veřejné akce:* **Funkce jméno (strana)** (doporučeno – „primátor Jan Novák (ANO)“), Jméno (strana), Funkce jméno, Jméno (funkce).
  - *Ostatní:* Jen jméno, **Vlastní** – poskládáš ze štítků *Jméno, Funkce, Klub, Číslo, Strana, Kód* a vlastního textu. Neznámou značku kontrola hned označí, aby se nezapsala do fotky.
  Prázdný údaj se vynechá i se spojkou před ním. Při zapnutí čísel dresů program sám nabídne „Jméno z klubu“.
- **Jak spojit víc jmen:** *Na začátek* („(zleva)“ – jen když je jmen víc) a *Před poslední jméno* („a“). Mezi ostatními je čárka: „(zleva) Jan Novák z HC Vítkovice Ridera, Petr Malý z HC Vítkovice Ridera a Tomáš Beneš z Rytíři Kladno“. Pod poli je pravidlo s ukázkou pro 1, 2 a 3 jména; ukázka vpravo bere tvoje týmy a přepíná se *1 / 2 / 3 / Nikoho*.
- **„(zleva)“ a spojka „a“** – jak má začínat a spojovat výčet jmen. Velikost písmen program nikdy nemění – „(zleva)“ zůstane malým, „(Zleva)“ velkým, i na začátku věty.
- **Koho program čeká:** skupiny (Politici, Hokej…) nebo všichni. Tváře se ale porovnávají se **všemi** lidmi v databázi: lidi ze skupin popisku zapíše při běžné shodě, ostatní (třeba politika na fotbale) jen při velmi jisté shodě, jinak je nabídne v Kontrole.
- **Přepsat stávající popisek:** text z foťáku nebo starý popisek se nahradí; popisek z Photo Mechanicu se značkou `<JMENA>` se jen doplní.

**Čísla dresů (sport):** přepínač v kartě Týmy a čísla dresů. U týmových sportů (hokej, fotbal, volejbal, para hokej) ho zapni a přidej oba týmy; u individuálních sportů, politiky, reportáže a ostatních akcí ho nech vypnutý. Barva dresu rozhoduje, když stejné číslo mají oba týmy: vyber ji ze seznamu, klikni na **kolečko** (libovolný odstín), naber ji **kapátkem** z fotky, nebo nech **Automaticky** – program se ji naučí sám z hráčů, které pozná jistě. Zápas má vždy nejvýš dva týmy – po výběru obou tlačítko *Přidat tým* zmizí (2.8.6).

**Tečka na konci:** když popisek končí jmény (*… Ostrava. Jména*), tečku za ně psát nemusíš – program ji doplní sám. Když ji napíšeš a na fotce nikoho nepozná, nezůstanou na konci dvě.

**Rozložení editoru:** nahoře je název popisku, stav (*Připraveno* / *K doplnění: N* – klikem se otevře, co chybí), **Načíst popisek z PM** a *Uložit popisek*; tahle lišta zůstává vidět i při posunu. Pod ní jsou **Moje šablony**. Formulář má pět sekcí – otevřená je vždy jedna, ostatní ukazují jednu větu se shrnutím a zelenou fajfku nebo oranžový vykřičník:
- **Popisek a klíčová slova** – to, co se mění při každém focení: Description/Caption, klíčová slova, Headline a Title. V textu jsou značky vidět jako barevné štítky (*Jména*, *Datum*, *Město*); vkládají se tlačítky pod textem na místo kurzoru. Část, která se vynechá, když program nikoho nepozná, je čárkovaně orámovaná – označ text a klikni na *Volitelná část*. Kdo chce psát značky ručně, přepne na *Upravit jako text*.
- **Jména** – formát jména, „(zleva)“, spojka, přepisování starého popisku.
- **Koho hledat** – skupiny a čísla dresů s týmy.
- **Údaje do fotky** – autor a práva, místo.
- **Pokročilé** – vzácná pole, značky, jazyk popisku, uložení šablony pro PM.

Vpravo je **Ukázka popisku**: obrázek s rozpoznanými tvářemi, hotový popisek, hlavní údaje do fotky a kontrola. Přepínač *Poznal 2 lidi / Nikoho* ukáže i popisek, když program nikoho nepozná. Klikem na cokoli v ukázce se otevře sekce, kde se to upravuje.

**Moje šablony:** svůj standardní popisek (autor, práva, místo, jména, koho hledat…) si ulož tlačítkem *+ Uložit jako šablonu* – příště ho použiješ jedním klikem na jeho název a doplníš jen popisek a klíčová slova. Šablonu označenou hvězdičkou (*Výchozí pro nové popisky*) program použije pro každý *+ Nový popisek*. *Spravovat* = změnit výchozí nebo smazat. Šablony jsou jen u tebe, s kolegy se nesdílejí.

**Přejmenovat nebo smazat popisek (2.9.2):** *Popsat fotky → Spravovat*. Fotek se to nedotkne, fotky čekající v Kontrole zůstanou u přejmenovaného popisku. Smazaný popisek najdeš dole pod *Smazané* a *Vrátit* ho obnoví. Když změníš název přímo v *Upravit popisek*, program se zeptá, jestli ho uložit jako nový, nebo původní přejmenovat.

**Kategorie popisků (2.9.3):** výběr v *Popsat fotky* i nahoře v *Upravit popisek* je rozdělený na *Oblíbené*, *Moje popisky* a *Vzory*; klepnutím na název kategorii rozbalíš nebo sbalíš. *Smazat* je u každého popisku, v kategorii Vzory jde *Smazat všechny vzory* najednou. Co smažeš, najdeš pod *Smazané* a *Vrátit* to obnoví. Když vzor upravíš a uložíš, program nabídne *Uložit jako můj*: popisek dostane vlastní název a vzor zůstane, jak byl. Vzor, který změníš přímo, se zařadí mezi Moje popisky.

**Údaje do fotky** (jako v Photo Mechanicu): město, kraj, země, zdroj, autor, copyright, naléhavost, **klíčová slova** a **Special Instructions** (pokyny pro redakci). Prázdná pole zůstanou ve fotce beze změny. Prázdný autor, copyright a zdroj se doplní z *Moje údaje*.

**Agenturní pole** (AP, EPA, Reuters…) jsou v Údajích do fotky stálá a seřazená jako v Photo Mechanicu: Pozice autora (Creator's Job Title), Credit, Autor popisku (Caption Writer), Title / Object Name, Job ID (Transmission Reference), Kategorie, Doplňkové kategorie (oddělené čárkou) a Kód země. Při načtení šablony agentury se vyplní sama; jedinečná ID konkrétní fotky (AP Item Id apod.) se nikdy nepřebírají. Styl data **English AP** píše „Thursday, Dec. 10, 2026“, **English** „10 December 2026“ (EPA).

**Další pole:** používáš-li v Photo Mechanicu další kolonky (Headline, Sublocation, Job ID, Credit…), přidáš je tlačítkem *+ Přidat pole*. Když načteš šablonu .XMP kolegy (*Načíst popisek z PM*), jeho další pole se doplní sama. Zapisovat jde jen textová pole IPTC/XMP.

**Jazyk data:** v části *Další pole a pokročilé* (*Jazyk popisku*) – „8. prosince 2026“, „8 December 2026“, „2026. december 8.“… Výchozí je jazyk aplikace.

**Vzory:** Politika, **Reportáž** (vše ostatní), Hokej, Fotbal, Volejbal, Para hokej (s čísly dresů), Tenis, Atletika a Plavání (jméno a v závorce klub, když ho člověk má). Vzor si otevři, uprav a ulož pod novým názvem. Vzory jsou v jazyce aplikace – po přepnutí jazyka se nezměněné vzory vymění za vzory v novém jazyce.

**Oblíbené hodnoty:** u polí Město, Kraj, Země a Zdroj klikni na ☆ – hodnota se uloží do oblíbených a program ji nabízí jako první (pod ní naposledy použité). Když vybereš město, které už znáš, doplní se kraj a země. Nový popisek převezme kraj, zemi a zdroj z oblíbených nebo z posledního popisku.

**Rozpracovaný popisek:** editor si průběžně pamatuje, co píšeš – i když aplikaci zavřeš. Při dalším otevření stejného popisku (nebo nového) se rozpracovaný text obnoví; *Zahodit změny* vrátí uložený stav.

**Můj výchozí popisek** (*Nastavení → Moje údaje*): nahraj svou šablonu z Photo Mechanicu (.XMP) a každý nový popisek se předvyplní podle tvé zvyklosti.

---

## 6. Popsat fotky

1. Vyber **Popisek** a **Fotky** – klikni na cestu ke složce (nebo *Vybrat složku…*). Fotky do ní dej třeba exportem z Lightroomu.
2. **Krok 1 · Načíst a rozpoznat:** program načte fotky z vybrané složky a ukáže, kdo je na nich. **Do fotek zatím nic nezapíše** (karty mají štítek NEZAPSÁNO).
3. Případně oprav v **Kontrole** (kapitola 7).
4. **Krok 2 · Zapsat popisky do fotek:** zapíše popisek, jména a údaje – i s tvými opravami. Krok 1 můžeš vynechat a kliknout rovnou sem.

Pod výsledky je panel **co dál**: *Zkontrolovat*, *Zapsat popisky*, *Znovu rozpoznat* (když jsi mezitím přidal lidi), *↻ Obnovit*.

**Další možnosti** (ve sbalené části karty Fotky): *Hlídat složku*, *Popsat i fotky, které už program jednou popsal* a *Publikum*. Když je některá z nich zapnutá, je to vidět i u sbaleného nadpisu („zapnuto: …“). Hotové kroky *Popisek* a *Fotky* mají zelenou fajfku; po načtení je v panelu *co dál* jen jedno hlavní tlačítko podle situace.

**Hlídat složku:** když je zapnuté a aplikace běží, každá nová fotka, kterou do složky uložíš (např. průběžný export z Lightroomu během delší akce), se do pár sekund **sama rozpozná a popíše** – bez tvého zásahu. Nejisté fotky dostanou štítek KONTROLA.

**Popsat i fotky, které už program jednou popsal:** normálně je přeskočí; zapni, když chceš popisky vytvořit znovu (např. po přidání lidí do databáze). Přeskakuje je i **Načíst a rozpoznat** – opravy, které jsi udělal v Kontrole, se tak nikdy neztratí. Když program při běhu narazí na nové fotky lidí v databázi (třeba z Kontroly), naučí se je a v řádku postupu ukáže, **kolik lidí se nově naučil poznávat** (po najetí myší i jejich jména).

**Opakované načtení je rychlé:** už popsané fotky, které se od té doby nezměnily, program pozná podle názvu, velikosti a času změny a vůbec je neotevírá. Další fotku si přitom vždy načítá z disku na pozadí, zatímco rozpoznává tu předchozí.

Jak program rozhoduje: jistá tvář → jméno se zapíše; číslo dresu na soupisce s jasným týmem → zapíše se; nejistá tvář → nezapíše se a fotka dostane **KONTROLA**; tvář a číslo si odporují → zapíše se jméno podle čísla a fotka dostane KONTROLA. Jména se řadí zleva doprava, lidé v pozadí se ignorují. Důvody jsou i v `hotovo/<popisek>/_prehled.csv`.

- **Oblíbené popisky:** hvězdička ☆ vedle výběru popisku – oblíbené jsou v nabídce nahoře.
- **Složka s fotkami** je po spuštění ta naposledy použitá, jinak Plocha; výběr složky se otevře tam.
- **Rozmazaní lidé v pozadí (2.9.1):** u zápasu se neostrá neznámá tvář vedle ostrého poznaného hráče (divák za sklem) nehlásí a nejde kvůli ní do Kontroly. V Kontrole na ni jde dál kliknout. U divadla, politiky a dalších akcí bez týmů se nic nemění.
- **Série snímků (2.9.1):** když program člověka na jednom snímku nepozná, ale na snímku pořízeném do 2 sekund ano, doplní jméno (*série snímků*), nebo ho jen navrhne. Z těchto jmen se neučí.
- **Tvář proti číslu (2.9.1):** když číslo dresu ukazuje na jednoho hráče a tvář na jiného, zapíše se jméno podle čísla, ale fotka jde do Kontroly.
- **Příprava před zápasem (2.9.1, nepovinné):** u popisku s týmy ukáže tlačítko *Příprava před zápasem* hráče ze soupisek, kteří mají méně než 4 fotky tváře. Kliknutím k nim fotky přidáš.
- **Publikum:** fotka, na které je aspoň tolik lidí, kolik nastavíš u *Publikum: od … lidí na fotce* (výchozí 20, 0 = vypnuto), se zpracuje rychle: nečtou se dresy (fanoušci v dresech nedostanou jména hráčů), neznámí lidé se nehlásí a fotka nejde do Kontroly. Jméno dostane jen výrazný člověk v popředí, kterého program pozná jistě. Na kartě má šedý štítek **PUBLIKUM**; najdeš ji v Kontrole pod *Publikum* a můžeš ji i tak upravit. Výjimka: když je v popředí výrazně větší tvář (hráč nebo řečník před plnou tribunou), je to normální fotka – čtou se čísla dresů a lidé vzadu se ignorují.
- **Zrušit načtení:** po kroku *Načíst a rozpoznat* je tlačítko *✕ Zrušit – nic nezapisovat*. Zahodí načtené výsledky (zmizí i z Kontroly) a do fotek se nic nezapíše. Lidé, které jsi mezitím v Kontrole určil, zůstanou v databázi.

---

## 7. Kontrola

**Od nejdůležitější fotky (2.9.1):** první jsou fotky, na kterých je neznámý člověk čekající i jinde. U nich je napsáno, na kolika dalších fotkách určení pomůže.

**Fotky podle názvů souborů (2.8.1):** v Databázi tlačítko *Přidat fotky podle názvů* (nebo v menu ⋯ u klubu). Vyber fotky pojmenované jménem (viktor_budinsky.jpg, i bez diakritiky nebo příjmení_jméno) – program je přiřadí lidem se stejným jménem, ukáže přehled ke kontrole a uloží je jako fotky tváře. Když je stejné jméno ve dvou klubech, přednost má klub, odkud importuješ. Stejné fotky podruhé nepřidá. Od 2.8.2 nepřidá ani fotku, kterou už člověk má v jiné podobě (zmenšenou, od kolegy, z doby před 2.8.1).

**Noví hráči z fotek (2.8.2):** lidé, kteří v databázi nejsou, se v přehledu ukážou s předvyplněným jménem a založí se rovnou do týmu nahoře (u klubu je to klub, odkud importuješ). Číslo na začátku názvu se uloží jako číslo dresu (23_matous_babka.jpg; obsazené číslo se vynechá). Jméno jde v přehledu opravit kliknutím; *zkontrolovat jméno* znamená, že název souboru neměl diakritiku. Nové hráče najdeš v Databázi nahoře se značkou *Nový*. Hned po uložení je v liště dole tlačítko *Vrátit*. Tip: pojmenuj fotky i s diakritikou (matouš_bábka.jpg) – jméno se převezme přesně.

**Čísla dresů a export fotek (2.8.3):** číslo na začátku názvu (34_Jméno_Příjmení.jpg) se vyplní i hráčům, kteří už v databázi jsou: když číslo nemají, doplní se samo; když mají jiné, změní se jen po zaškrtnutí *změnit na č. …*; číslo, které má v klubu někdo jiný, se nepřepíše. Číslo se pak objeví i v *Exportu pro PM*. V menu ⋯ u klubu je *Exportovat fotky tváří* – titulní fotka každého člověka klubu se uloží do složky *export/Fotky tváří/<klub>* jako 34_Jméno_Příjmení.jpg (bez čísla Jméno_Příjmení.jpg). Takovou složku jde zase naimportovat, nic se nezdvojí.

**Výběr v Databázi (2.8.1):** osoby, kluby i strany jde vybírat jako ve Finderu – tažením myší, ⌘-klikem (přidat/odebrat), Shift-klikem (rozsah), ⌘A (vše), Esc (zrušit výběr). Delete smaže vybrané (po potvrzení), Enter upraví vybrané. Když klubu nastavíš sport (např. Fotbal), hráči klubu dostanou tento sport i jako skupinu.

**Zkratky klubů ve více sportech (2.8.0):** písmeno pro PM musí být jedinečné jen v rámci sportu – hokejový i fotbalový klub můžou mít obě „O“. Program kódy v popisku hledá jen u týmů akce (nebo u klubů sportu akce), Kvalita databáze hlásí jen stejné písmeno v jednom sportu a „Exportovat všechny“ uloží soubor pro každý sport. V Photo Mechanicu měj zapnutý soubor sportu, který právě fotíš (nebo jen soubory dvou týmů zápasu). Soubory pro PM se samy udržují aktuální ve složce **export/Code replacements** (pro každý sport a ve složce Kluby pro každý klub) – změna zkratky, čísla nebo soupisky je přepíše, v PM je stačí jednou vybrat. Tlačítko *Ukázat soubory pro PM* je v Kluby a týmy. Nejjednodušší je mít v PM zapnutý jen soubor **_Aktuální zápas** – obsahuje jen týmy naposledy uložené akce. Když mají dva týmy akce stejné písmeno, Upravit popisek na to upozorní. **(2.8.5)** U každého týmu akce je pole **CR** s písmenem klubu – můžeš ho tam rovnou změnit; změna platí pro klub všude (ve všech akcích, v souborech pro PM i u kolegů), ne jen pro tento zápas. Písmeno smí mít jen písmena (nejvýš 6), prázdné pole zkratku zruší. Tlačítko **Přidělit jedinečná písmena…** (Databáze → Kluby a týmy, dole) navrhne pro všechny kluby po jednom písmenu, jedinečném v rámci sportu (I a O vynechá, pletou se s 1 a 0). Písmeno, které v okně přepíšeš (např. Baník = V), zůstane a ostatní se přepočítají; *Použít písmena* je uloží pro všechny.

**Popisek pro redakční portály (2.7.10):** program zapisuje popisek do IPTC Caption-Abstract, XMP Description i EXIF ImageDescription (některé portály čtou jen to poslední a jinak ukážou Title). Pole Title program nemění.

**Proč ho program nepozná? (2.7.9):** v Databázi v úpravě osoby. Program projde všechny fotky, kde je člověk určený, zkusí ho na nich poznat znovu a řekne proč ne a co s tím (doplnit fotku tváře, přidat do skupiny akce, zkontrolovat podobného člověka…).

**Rychlé ukládání (2.7.8):** popisek se do fotky zapisuje na pozadí, takže můžeš hned pokračovat další fotkou (i když jsou fotky na NASu). Před zavřením programu se všechno dopíše. Automatická synchronizace s kolegy počká, dokud v Kontrole pracuješ.

**Průběh prohledávání (2.7.8):** když program po tvé opravě ještě prohledává další fotky ke kontrole, ukáže nahoře oranžový pruh s průběhem. Počkej, než zmizí – seznam se mezitím mění a část fotek se vyřeší sama.

**Zpět přejetím (2.7.6):** gesto přejetí zpět / vpřed na Magic Mouse nebo trackpadu (případně ⌘[ a ⌘]) funguje jako v Safari – vrací mezi stránkami programu a z otevřené fotky v Kontrole zpět do seznamu.


Fotky, u kterých si program nebyl jistý (červená tečka u **Kontroly**). Nahoře přepínáš **Ke kontrole / V pořádku / Publikum / Všechny** (s počty) – zkontrolovat a opravit tak můžeš i fotky, které program popsal sám; *Další* pak jde po fotkách v pořadí. Klikni na fotku – uvidíš rámečky kolem lidí: **zelený** = poznaný, **oranžový** = rozhodni, **čárkovaný** = pozadí.

**Určit, kdo to je**

1. **Klikni na tvář** → okno „Kdo je to?“: *Ano, je to …*, hledání v databázi (funguje bez diakritiky i podle kódu `V12`), *Nový člověk*. Bez psaní jsou nahoře lidé z této akce a ty, které jsi nedávno určil – stačí kliknout. Nahoře vidíš, co program určil. Dvě různá tlačítka:
   - **Není to X** (program se spletl – příště už ty dva lidi nesplete): program se spletl. Jméno zmizí a program si zapamatuje, že tahle tvář není X (už se nespletou znovu). Pak klikni znovu a vyber správného člověka.
   - **Osoba v pozadí** (poznaný správně, jen nepatří do popisku): člověk je poznaný dobře, jen do popisku nepatří (pozadí). Nic se nezapomíná.
   Vpravo je seznam lidí zleva doprava; legenda pod fotkou vysvětluje barvy rámečků (zelená poznaný, oranžová rozhodni, šedá pozadí / ignorovaný).
2. **Navržený člověk** má pod tlačítkem náhledy svých fotek z databáze – hned vidíš, jestli sedí. U hráčů je za jménem kód z Photo Mechanicu, např. *Dominik Hrachovina (V49)* (bez kódu číslo dresu).
3. Fotka se **hned opraví** (u načtených fotek náhled; do souboru se zapíše v kroku 2) a program si tvář zapamatuje.
4. **Jednou určíš, všude se opraví:** program toho člověka hned hledá i na ostatních fotkách ke kontrole. Mezitím vpravo dole svítí plovoucí štítek *Hledám na dalších fotkách…* (okno se nehýbe). Ručně: *Znovu rozpoznat fotky ke kontrole*. Projde i fotky, na kterých už jsi něco určil nebo ignoroval (zbylé tváře), a každá fotka se při otevření porovná znovu se vším, co se program mezitím naučil – fotky tváří z Kontroly i naučené tváře.

**Nový člověk přímo z fotky**

- V okně „Kdo je to?“ napiš celé jméno. Když ho databáze nezná, první řádek je **Přidat nového člověka „…“** – Enter (nebo klik) ho uloží i s fotkou tváře.
- Dostane rovnou **skupinu podle popisku** (u hokejového zápasu *Hokej*, u popisku pro politiky *Politici*).
- V Databázi je pak nahoře **oranžově se značkou NOVÝ · doplň**, dokud mu nedoplníš klub, číslo nebo funkci (kapitola 4).
- Podrobnější formulář (skupina, klub, číslo hned) otevře *Nový člověk*.

**Další možnosti**

- **Člověk bez tváře** (zády, v zákrytu): klikni do fotky na místo, kde je – přidáš ho stejně jako tvář a jméno se zapíše do popisku na správné místo zleva doprava.
- **Publikum, fanoušci:** *Ignorovat všechny lidi na fotce* jedním klikem.
- **Ležící / padající hráč:** program hledá číslo dresu i vedle hlavy (i šikmé). Najde-li ho tam, navrhne hráče v Kontrole – číslo vedle hlavy může patřit i sousedovi, proto jen návrh. Když číslo souhlasí s tím, koho napovídá tvář, zapíše jméno rovnou.
- **Helma, tvář z boku, zakrytá tvář:** jméno klidně zapiš – do popisku se dostane. Program se ale z takové tváře **neučí** (jinak by si příště každou helmu z boku pletl s tímto hráčem). Pozná to sám podle natočení a velikosti tváře; v okně *Kdo je to?* je pak zaškrtnuto *Jen zapsat jméno – neučit se z této tváře* a zaškrtnout ho můžeš i sám. Tvář ze 3/4 se naučí jen tehdy, když se podobá fotkám, které už u hráče jsou.
- **Víc fotek publika najednou:** v seznamu Kontroly přejeď myší se stisknutým tlačítkem přes fotky (jako ve Finderu) nebo na ně klikej se stisknutým ⌘. Dole se objeví lišta *Vybráno* – tlačítko **Označit jako publikum** u nich ignoruje neznámé lidi a přesune je mezi *Publikum*; jistě poznaná jména zůstanou. Esc výběr zruší. Odebrání i označení se ze seznamu projeví hned; zápis do fotek (u fotek na NASu může chvíli trvat) běží na pozadí a vpravo dole je vidět jeho průběh. Chceš-li z Kontroly odebrat úplně všechno, přepni na *Všechny* a klikni na *Odebrat zobrazené z kontroly*.
- **Kolik zbývá:** nahoře vedle *Zpět na seznam* je „Ke kontrole zbývá 12 z 40 fotek“ s ukazatelem průběhu (v režimu V pořádku / Všechny pořadí fotky). Po každé opravě se číslo hned sníží.
- **Fotka je v pořádku** je vždy nahoře v pravém sloupci, na stejném místě, ať je na fotce jeden člověk nebo padesát.
- **Odebrat z Kontroly:** ✕ na kartě (nebo *Odebrat zobrazené z kontroly*) → hlavní tlačítko **Odebrat z Kontroly** fotky jen vyřadí ze seznamu – zůstanou ve své složce a nic se s nimi nestane. Jen pro fotky, které opravdu nechceš (rozmazané, prázdné), je vlevo nenápadná volba *Přesunout fotky pryč ze složky…* – přesune originály do *Popisky/Ke smazání* a vždy se ještě jednou zeptá. Program sám žádnou fotku nemaže.
- **Klíčová slova** (pravý sloupec, pod *Popisek ve fotce*): co bude / je ve fotce v Keywords. Křížkem slovo odebereš, do pole napíšeš nové (víc oddělíš čárkou) a Enter. U zapsané fotky se změna zapíše hned, u načtené s popiskem při *Popsat fotky*. Jména a kluby lidí program doplňuje sám – když někoho ignoruješ nebo opravíš, z klíčových slov zmizí.
- **Do diagnostiky** (vpravo nahoře) přiloží tuto fotku k diagnostice pro vývojáře.

**Rychle z klávesnice**

| Klávesa | Co udělá |
|---|---|
| Enter | Fotka je v pořádku a otevře se další (v okně „Kdo je to?“ vybere první řádek) |
| Esc | Zpět na seznam fotek (nebo zavře okno „Kdo je to?“) |
| → | Další fotka |
| ← | Předchozí fotka – i ta, kterou jsi už potvrdil; můžeš ji znovu opravit |

Když určíš posledního člověka na fotce, fotka **zůstane otevřená** – můžeš ještě opravit jiné jméno nebo klíčová slova. Na další fotku přejdeš až Enterem nebo *Fotka je v pořádku* (tlačítko krátce zabliká).

**Co se ukládá samo**

- Jakmile u tváře vybereš člověka (i hráče ze soupisky, který zatím nemá fotku), jeho tvář se uloží do databáze a program ho příště pozná.
- **Barvy jmen ve výsledcích:** zelená = podle tváře, ručně nebo z popisku; modrá = podle čísla dresu. Když fotku schválíš (*Fotka je v pořádku*), tváře poznané podle čísla nebo popisku se uloží k lidem do databáze a příště je program pozná i podle obličeje.

- **Stejné fotky podruhé:** když dáš popsat znovu fotky, které už prošly Kontrolou (kopie v jiné složce, přejmenované, s upraveným popiskem v PM, i znovu uložený export), platí všechna tvoje rozhodnutí – určení lidé, osoby v pozadí, „Není to X“, ručně přidaní lidé i klíčová slova. Oprava v Kontrole se zapíše do všech kopií téže fotky.

---

## 8. Učení

**Jak se program učí (2.9.3).** Karta nahoře v Učení ukazuje, kolik tváří pozná sám za poslední 4 týdny, kolik se jich naučil po týdnech, odkud tváře zná (tvoje rozhodnutí v Kontrole, sám z velmi jistých shod, opravy v Photo Mechanicu, přidané fotky, kolegové), jak dobře koho zná a koho se naučil naposledy. Klikni na tvář a otevře se osoba. Procento závisí i na tom, koho fotíš: u nových lidí bývá nižší.

Program se učí sám z každého rozhodnutí v Kontrole. Stránka **Učení** ti navíc sama nabídne, co dalšího se může naučit – stačí ji projít odshora:

1. **Kdo je to? – opakující se neznámé tváře.** Program seskupí tváře, které viděl na více fotkách, ale nezná je. Napiš jméno (nabízí lidi z databáze) a klikni *Uložit* – jméno se doplní do všech těch fotek a příště ho program pozná sám. Nového člověka rovnou založí (zeptá se na skupinu). Nevíš-li, klikni *Nevím* a skupina zmizí.
2. **Opravené v Photo Mechanicu.** Pokud jsi po popsání změnil jména v PM, klikni *Najít opravené fotky* – uvidíš, co program napsal a co jsi opravil. *Naučit se z těchto fotek* si opravy zapamatuje.
3. **Lidé s málo fotkami.** Ty program pozná hůř. U každého vidíš klub, číslo, stranu nebo funkci a kód; seznam je po stránkách. *Přidat fotky* otevře osobu – přidej 3–10 fotek obličeje.
4. **Koho si program plete (2.9.1).** Z tvých oprav jmen: kdo byl s kým zaměněn, kolikrát a která uložená tvář to nejspíš způsobila. Když na ní není ten správný člověk, otevři osobu a tvář smaž.
5. **Co se program naučil sám (2.9.1).** Po popsání fotek si program zapamatuje nové podoby lidí, které poznal bez pochyb (velká podobnost s rezervou, nebo se shodla tvář i číslo dresu). Zůstávají jen na tomto počítači, kolegům se neposílají. Když některá nesedí, klikni na ni a program ji zapomene; když jméno na fotce opravíš v Kontrole, zmizí sama. Vypnout jde přepínačem *Učit se samo z velmi jistých shod*.

Nahoře vidíš souhrn: kolik lidí program zná, kolik tváří se naučil, kolik omylů si pamatuje a kolik fotek čeká v Kontrole.

---

## 9. Photo Mechanic (import / export)

- **Šablona (.XMP):** *Upravit popisek → Uložit jako šablonu pro PM* vytvoří `export/<popisek>.XMP` (načteš ho v PM přes *Metadata Template → Load*). *Načíst popisek z PM* převezme popisek, klíčová slova a pole z tvé šablony nebo popsané fotky.
- **Code Replacements:** *Databáze → Kluby a týmy → Import z PM / Export pro PM* (např. `=v17=` → Jan Novák). **Znak kódu** (např. `/v17/`) nastavíš tamtéž.
  - Text kódu může být i celý, jak ho píšeš do popisků: `V31  brankář Jan Novák z Domácích`. Program si z něj vezme čisté jméno (Jan Novák), funkci (brankář) a celý text si zapamatuje. Kódy bez čísla (`VT  trenér …`, `V  hráč bez čísla`) se načtou taky. Klub se stejným názvem (i bez diakritiky) se spojí s tím, který už máš.
  - Chceš v popisku jména přesně jako z kódů? V popisku zvol formát jména **Kód z Photo Mechanicu** (značka `<pm>`). Značka `<kod>` vypíše samotný kód.
  - V Databázi i při výběru osoby v Kontrole můžeš hledat podle kódu – napiš `V12`.
- **Jména, která už jsou v popisku fotky:** když do popisku v Photo Mechanicu napíšeš jméno (třeba kódem), program ho použije – přiřadí ho neznámé tváři (u více lidí zleva doprava) a jméno v popisku nechá. Člověka, kterého zná podle tváře, nepřiřadí tváři, která mu není podobná.
- **Čísla a jména na dresech:** program čte číslo i u detailu, kde je vidět jen tvář, a pozná i příjmení na zádech dresu. Postavu bez tváře (divák za sklem, odraz) už nehlásí jako neznámou osobu.

### Soupiska ze zápisu o utkání

Položka **Soupiska ze zápisu** v bočním panelu. Hodí se, když na zápas přijede tým, který v databázi ještě nemáš.

1. **Nahraj fotku zápisu** z telefonu (JPEG, HEIC) **nebo PDF** (hokej, fotbal…). Program přečte oba týmy, čísla, jména i trenéry, datum, soutěž a místo.
2. Vyber **sport** (Hokej, Fotbal, Volejbal, Para hokej…) – kluby se k němu zařadí a popisek zápasu bude čekat jeho hráče. U každého týmu nastav **klub v databázi** (nabídne podobný, který už máš), **písmeno kódu** (když ho klub už má, použije se) a **text za jménem** (*z Kladna*, *z Baníku* – program ho vyskloňuje sám).
3. Mezi týmy přepínáš záložkami nad tabulkou. V tabulce můžeš cokoli přepsat, řádek vypnout nebo **⇄** prohodit jméno a příjmení – u jednoho hráče, nebo tlačítkem *⇄ Prohodit vše* v hlavičce tabulky u celého týmu najednou (dalším kliknutím zpět). Dole jsou tlačítka *Uložit soubor pro Photo Mechanic* (vybereš, kam soubor s kódy uložit – do databáze nic), *Uložit a nahrát do databáze* (k tomu přidá hráče a klub do databáze a ukáže souhrn, co přibylo). *Zpět* nahoře soupisku zavře. Kód (např. B12) smí mít jen jeden člověk – stejný kód u dvou lidí se v tabulce označí červeně a soupiska se neuloží, dokud ho neopravíš. U každého týmu vidíš, kolik hráčů s číslem a dalších lidí program přečetl – pro rychlou kontrolu se zápisem. Vpravo je původní zápis, pod tabulkou náhled kódů ve tvaru `K12⇥Jan Novák z Kladna` i se sportem. Tlačítka pro uložení plavou dole, nemusíš rolovat na konec. Popisek zápasu se vytvoří jen tehdy, když zaškrtneš *Vytvořit i popisek zápasu*. **Kontrola podle zápisu:** nad tabulkou vidíš, kolik hráčů je v zápisu a kolik jich jde na export. Hráč, jehož číslo se nepřečetlo, se přečte ještě jednou ze zvětšené fotky. Když to nepomůže, zůstane v tabulce oranžově a bez čísla: doplň ho a hráč se sám zapne. Program upozorní i na chybějící řádek, špatně čitelné číslo a na rozdíl proti soupisce klubu v databázi. Je to jen rada, uložit můžeš vždy. Hráči jsou seřazení podle čísel, brankáři jsou nahoře. Tlačítkem *Jako v zápisu* nad tabulkou necháš původní pořadí.
4. Ulož:
   - *Uložit soubor pro Photo Mechanic* otevře okno, ve kterém vybereš, kam uložit `.txt` pro Code Replacements (nabídne se Plocha). Do složky programu se soubor sám neukládá,
   - *Uložit a nahrát do databáze* doplní soupisky (soubor pro Photo Mechanic pak uložíš tlačítkem v souhrnu) a může rovnou **založit popisek zápasu**,
   - *Zrušit* všechno zahodí bez uložení.

Dva týmy v jednom zápase musí mít **různá písmena** kódu (jinak by se v Photo Mechanicu kódy přepisovaly) – program na to upozorní. Různé kluby z různých zápasů stejné písmeno mít můžou, v databázi se nesmíchají.

**Přestupy ze zápisu.** Když je hráč nebo trenér v zápisu za jiný klub, než ve kterém ho máš v databázi, ukáže se nad tabulkou přehled *Přestupy*: jméno, starý a nový klub i čísla dresů. Kdo je zaškrtnutý, přestoupí, až dáš *Uložit a nahrát do databáze*. Zůstane jen v novém klubu a změna se pošle i kolegům; hned potom jde všechno *Vrátit*. Koho odškrtneš, zůstane v databázi v původním klubu s původním číslem, v kódech pro Photo Mechanic k zápasu ale bude, a příště ho program předem nezaškrtne. Nezaškrtnutí jsou i ti, u kterých jde nejspíš o omyl: jmenovec, jiný sport, béčko nebo mládež téhož klubu, zápis starší než 60 dní, pozdější přestup nebo prohozené týmy. Reprezentace se za přestup nepočítá. Mezi kluby různých sportů se přestup nenabízí: když je Jan Novák v databázi jako fotbalista a v hokejovém zápisu je hokejista téhož jména, fotbalista zůstane beze změny a hokejista se uloží zvlášť jako „Jan Novák (HC Olomouc)“. V popisku i v Photo Mechanicu bude jen Jan Novák. Sport klubu nastavíš v *Databáze → Kluby*; když ho program nezná, přestup nabídne nezaškrtnutý.

**Zápis z mobilu.** Zápis stačí vyfotit telefonem. Program na tvém Macu ho přečte a soupiska čeká na stránce *Soupiska ze zápisu* v části **Z mobilu**.

1. **Propojení (jednou).** Na stránce *Soupiska ze zápisu* klikni nahoře na *Propojit mobil* a namiř telefon na QR kód. Stránku si v telefonu přidej na plochu. Správce s propojenou správou v mobilu nic nepropojuje, odesílání najde přímo tam (*Poslat zápis o utkání*).
2. **Odeslání.** *Vyfotit zápis* nebo *Vybrat fotku nebo PDF*, případně další strana, a *Odeslat do Macu*. Bez připojení zápis počká v telefonu a odešle se později.
3. **Kontrola.** Buď na Macu (*Otevřít* v části Z mobilu), nebo rovnou v telefonu v části *Ke kontrole*: opravíš jméno a číslo, odškrtneš, kdo tam nemá být, a *Schválit a nahrát do databáze*. Uložení udělá Mac stejně, jako bys klikl u něj.
4. **Historie soupisek** i s kódy pro Photo Mechanic je v telefonu také, kódy jdou zkopírovat.

Čtení i ukládání dělá Mac, takže na něm musí Popisky běžet. V telefonu vidíš jen svoje soupisky. Zápisy cestují zašifrované a telefon kolegy nemá přístup k databázi. Ztratíš-li telefon, klikni na Macu na *Odpojit*.

**Správce – zapnutí pro kolegy (jednou).** Na GitHubu založ nový **soukromý** a prázdný repozitář jen pro zápisy (třeba `popisky-zapisy`) a přístupový klíč, který smí číst a zapisovat obsah **jen tohoto** repozitáře. Obojí vlož v *Soupiska ze zápisu → Propojený mobil*. Program ověří, že klíč databázi neotevře, a kolegům se propojení nabídne po synchronizaci.

**Náhled a historie.** Při kontrole máš vedle tabulky náhled původního zápisu (kliknutím ho zvětšíš). Zápis můžeš na stránku i jen přetáhnout. Každá uložená soupiska se zapíše do **Historie soupisek** dole na stránce i s náhledem, soutěží, kolem a datem – *Otevřít* ji vrátí do tabulky, upravíš ji a uložíš znovu (záznam se přepíše). *Smazat* ji odebere jen z historie; kódy v Photo Mechanicu ani databáze se nezmění. Historie je jen u tebe a zálohuje se spolu s databází.

---

## 10. Sdílení s kolegy, záloha

*Databáze → Sdílení*

**Co se sdílí:** databáze lidí – jména, skupina, strana, funkce, výřezy tváří, naučené tváře, soupisky. **Nesdílí se** fotky ani jejich popisky.

**Automaticky přes soukromý GitHub** (karta Sdílená databáze s kolegy):

1. Repozitář je předvyplněný (`kvbgcvh2dt-maker/popisky-databaze`, soukromý).
2. **Moje jméno ve sdílení** – každý kolega jiné.
3. **Přístupový klíč** (`github_pat_…`) ti pošle správce. Ulož a *Ověřit spojení*.

Program se pak synchronizuje sám: **při spuštění**, **každých 15 minut** stáhne novinky kolegů, tvoje změny **nahraje chvíli po dokončení práce** (nejvýš jednou za 5 minut, aby se GitHub při 10–20 kolezích nepřetěžoval) a **při zavření** nahraje poslední změny. Když aplikace neběží, nesynchronizuje se – při dalším spuštění se dorovná. Hned to spustíš kliknutím na stav synchronizace vlevo dole.

**Pro celý tým:** sdílení je stavěné i pro 10–20 kolegů najednou. Každý zapisuje jen do své části sdílené databáze; když zapisují dva ve stejné chvíli, program to pozná a zápis zopakuje, a co by se přesto ztratilo, při příští synchronizaci sám pošle znovu. Data kolegů se stahují jen tehdy, když se změnila. Kdyby GitHub dočasně omezil počet požadavků, program chvíli počká a pokračuje sám.

Nic se nepřepisuje, databáze se doplňují. Přejmenování, sloučení a mazání pro všechny dělají **správci** (kapitola 11); ostatní posílají návrhy.

**Co se od správce rozešle všem (2.7.8):** osoby (přejmenování, sloučení, smazání, strana, skupina, funkce), fotky tváří (přidání i smazání), zapomenuté naučené tváře, **kluby** (přejmenování, sloučení, smazání i s hráči, zkratka pro PM, sport), **skupiny** (přejmenování, sloučení, smazání, typ), **strany** (přejmenování, smazání), **čísla dresů** (změna čísla v klubu, i ze Soupisky ze zápisu) a přestupy. Kolega, který byl dlouho offline, dostane po synchronizaci správný stav a staré názvy ani smazané věci nevrátí. Úvodní fotka osoby je jen tvoje nastavení.

**Pokročilé – osoby, které nechci sdílet:** lidi z tohoto seznamu se kolegům neodešlou (ani jejich přejmenování). Co kolegové dostali dřív, u nich zůstane.

**Souborem:** *Exportovat databázi* vytvoří `.zip` (poslat e-mailem, AirDropem…) – vybereš skupiny a kluby, nebo jedním klikem **Vše**; *Vybrat soubor databáze…* ukáže náhled a *Sloučit*.

**Záloha:** *Zálohovat databázi* uloží vše (tváře, soupisky, naučené, popisky, nastavení) do `Popisky/Zálohy`; program navíc zálohuje sám jednou denně (poslední 3). *Obnovit ze zálohy…* vrátí stav – současný se předtím sám zazálohuje. Zálohu si občas zkopíruj na externí disk.

*Jak vytvořit přístupový klíč (správce):* GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token (přímo: github.com/settings/personal-access-tokens/new). *Repository access:* jen `popisky-databaze`; *Permissions → Contents:* **Read and write**.

---

## 11. Správa (správci)

Sekce **Správa** v levém panelu (Editace databáze, Statistiky) je skrytá – ukáže se jen správcům.

- **Jak se stát správcem:** *Nastavení → Moje role ve sdílené databázi*. **Hlavní správce** se jednou ověří tlačítkem *Jsem hlavní správce – ověřit klíčem (.pem)* a souborem `Popisky-soukromy-klic.pem` (klíč se nikam neukládá ani neodesílá). **Kolega** klikne *Požádat o správcovství* (musí mít nastavené sdílení). Žádost se objeví správcům v *Editaci databáze*; jakmile ji kterýkoli správce schválí, aplikace kolegovi do minuty nabídne **restart** a sekce Správa se mu ukáže.
- Kolega **nepotřebuje žádný další klíč** – stačí stejný přístupový klíč ke sdílení jako ostatní. Podpisový klíč správce si aplikace vytvoří sama a uloží do Klíčenky.
- **Odebrání:** v *Editaci databáze → Správci* může kterýkoli správce zástupce odebrat (tlačítko *Odebrat*); hlavního správce odebrat nejde. Jeho další opravy pak už nikdo nepřijme; ty dřívější jde v *Historii oprav* vrátit. Pokud by šlo o zneužití sdílení, vytvoř na GitHubu nový přístupový klíč a pošli ho jen důvěryhodným kolegům.
- **Opravy správce** (přejmenování, sloučení dvou osob, smazání osoby nebo jedné tváře) se **provedou u všech**. Ostatní posílají **návrhy ke schválení**.
- **Možné duplicity:** stejný člověk zapsaný různě („Andrej Babis“ / „Babiš Andrej“); u lidí s fotkami program porovná i tváře.
- **Historie oprav:** kdo, co a kdy; správce může opravu vrátit.
- **Hlášení problémů:** co kolegové nahlásí z aplikace (*Nastavení → Nahlásit problém – diagnostika*), uvidíš tady i s popisem, verzí programu a velikostí diagnostiky; svítí tečka u *Editace databáze*. *Stáhnout* uloží diagnostiku do `Popisky/export/Hlášení`, *Vyřízeno* (s nepovinnou poznámkou, jak se to vyřešilo) ho přesune do záložky **Historie**. Historii vidí všichni správci, jde v ní hledat (jméno, popis, poznámka, verze) a u hlášení, která máš stažená, otevřeš diagnostiku i později.
- **Přestupy hráčů:** přestup může udělat kdokoli a projeví se u všech hned. Správci ho uvidí v *Editaci databáze → Přestupy hráčů* (kdo, kdy, odkud kam); nové přestupy od kolegů jsou zvýrazněné a svítí tečka u *Editace databáze*, dokud nedáš *Beru na vědomí*. Přestup omylem vrátíš tlačítkem *Vrátit* – hráč se u všech vrátí do původního klubu.
- **Statistiky** (2.7.0): přepínač *Tento týden / Tento měsíc / Celkem* platí pro celou stránku.
  - **Jak dobře program poznává:** kolik fotek popsal bez Kontroly, kolik tváří poznal sám, kolikrát se spletl (jméno, které jsi v Kontrole opravil nebo odebral) a odhad ušetřeného času (20 s za každé jméno, které doplnil sám). Graf za 12 týdnů ukazuje popsané fotky a podíl bez Kontroly. Se sdílením za celý tým, jinak jen tvoje čísla. Tváře a omyly se počítají od verze 2.7.0.
  - **Lidé** (z fotek popsaných na tvém počítači): *Nejčastěji na fotkách*, *Koho program plete* a *Komu chybí fotky* (nejvýš 2 fotky tváře) – tlačítko *Doplnit* otevře osobu v Databázi.
  - **Akce:** fotky podle popisku, kolik program zvládl sám, kolik je ke kontrole a kolik lidí.
  - **Tým:** kolegové s verzí (*aktuální / starší*), mini grafem za 12 týdnů, popsanými fotkami a úspěšností. Dál sdílená databáze podle skupin a tvoje využití. Počítají se jen čísla a jména osob z databáze – žádné fotky ani popisky.
- **Editace databáze** (2.7.0) má záložky: **Úkoly** (návrhy ke schválení, možné duplicity, hlášení problémů a *Kvalita databáze*; oranžové číslo = co čeká), **Osoby** (osoby ve sdílené databázi – kdo je sdílí, kolik fotek přidal, jestli je i u tebe), **Kolegové** (správci, správa z mobilu, stav kolegů, příkaz na dálku), **Historie** (historie oprav, přestupy hráčů) a **Nástroje**.
- **Zdraví databáze** (2.9.2, nahoře v Úkolech): kolik procent osob je bez závady a co opravit jako první. Nejdřív to, kvůli čemu program píše špatná jména (opakované záměny, podezřelé fotky, duplicity, stejná čísla), pak osoby bez fotky a nakonec pořádek v kódech a skupinách. *Opravit* tě vezme rovnou na místo. Fotky tváří se započítají, až je prověříš.
- **Kluby a soupisky** (2.9.2, záložka **Kluby**): u každého klubu vidíš, kdy se soupiska naposledy změnila, kolik hráčů je připravených (číslo a aspoň 4 fotky tváře) a po kliknutí komu co chybí. Nahoře jsou kluby, které jsou nejspíš v databázi dvakrát pod jiným názvem. Nic se neslučuje samo.
- **Skryté nálezy, hledání a osoby** (2.9.1): co označíš *Je to v pořádku*, najdeš v Úkolech pod *Skryté* a *Vrátit mezi nálezy* to zase ukáže. V **Historii oprav** jde hledat podle jména, kolegy i data (třeba 24. 12. 2026). V záložce **Osoby** klik na řádek otevře osobu k úpravě, pokud ji už máš ve své databázi.
- **Kvalita databáze:** podezřelá jména (CAPS, číslice, dvojitá mezera, jen jedno slovo…), osoby bez fotky tváře, bez skupiny, hráči týmového sportu bez klubu a dva hráči se stejným číslem ve stejném klubu (číslo dresu pak neurčí, kdo to je). *Upravit* otevře osobu v Databázi, *Je to v pořádku* nález skryje.
- **Podezřelé fotky tváří** (2.7.6, Úkoly): tlačítko *Prověřit fotky tváří* projde fotky tváří i naučené tváře všech lidí a ukáže ty, které by mohly přitahovat špatné popisky – *bez tváře* (zátylek, helma zezadu), *zátylek / logo*, *z boku / malá* a *nepodobá se ostatním* (fotka vypadá jako jiný člověk než ostatní fotky téže osoby). *Smazat fotku* ji přesune do koše a smazání se rozešle kolegům (u naučené tváře *Zapomenout*), *Je to v pořádku* nález skryje, *Upravit* otevře osobu. Nic se nemaže samo.

Každá oprava je **digitálně podepsaná** klíčem správce – kolega bez práv ji nemůže podvrhnout, i když má přístup ke GitHubu.
- **Záloha sdílené databáze** (2.7.3): GitHub si historii nepamatuje, proto Mac hlavního správce jednou denně po synchronizaci uloží celou sdílenou databázi do `Popisky/Zálohy/Sdílená databáze (GitHub)` (posledních 7 dní, stahují se jen změněné soubory). V *Editaci databáze → Nástroje* je přehled záloh, *Zálohovat teď* a v červeném bloku *Obnovit sdílenou databázi ze zálohy* – vrátí soubory, které zmizely nebo se změnily; novější soubory navíc nemaže.
- **Nástroje správce** (*Editace databáze → Nástroje*; stav kolegů a příkaz na dálku jsou v záložce *Kolegové*; akce, které mění data u všech, jsou dole v červeném bloku):
  - **Zkontrolovat (Doktor):** projde sdílenou databázi – podpis a verzi seznamu správců, přepsané / chybějící / neplatné opravy, souběžná přejmenování, kolegy se starou verzí nebo s odmítnutými opravami, stará jména a duplicity v balíčcích kolegů, smazané tváře, ztracené návrhy. U nálezu je tlačítko s nápravou (rozešle se jako podepsaná oprava).
  - **Stav kolegů:** verze programu, verze seznamu správců, přijaté a odmítnuté opravy, poslední synchronizace a chyba – u každého kolegy.
  - **Příkaz na dálku:** pro všechny nebo jednoho kolegu (platí 7 dní) – stáhnout znovu data kolegů, znovu provést opravy, přepočítat naučené tváře, sjednotit jména.
  - **Vyčistit naučené tváře osoby u všech** (když se program u někoho naučil cizí tvář), **Vrátit přestupy od kolegy** (podle kolegy a data).
  - **Přepodepsat seznam správců hlavním klíčem (.pem)** a **Nejnižší verze programu** (kolegové se starší verzí uvidí upozornění). Po aktualizaci na 2.6.0 doporučuji jednou přepodepsat a spustit *Zkontrolovat*.
- **Sloučení osob je nevratné** (v historii má popisek „nevratné“); smazání, přejmenování a úpravu jde vrátit.
- **Vrátit u všech (2.9.2)** obnoví původní hodnotu u tebe i u kolegů: údaje osoby, čísla dresů, smazanou tvář (dokud je v koši), zkratku a sport klubu, typ skupiny i přejmenování. Potvrzovací okno ukáže, co se vrátí. Novější úprava má přednost a zůstane. Vrátit nejde sloučení, smazání klubu, skupiny nebo strany a úpravy ze starších verzí, které původní hodnotu neuložily.
- U **žádosti o správcovství** je otisk klíče (12 znaků) – porovnej ho s kolegou (telefonem), než žádost schválíš.

---

<!-- jen-spravci -->
### Správa z mobilu (iPhone)

Přehled sdílené databáze a opravy můžeš dělat i z iPhonu, bez App Store.

1. *Editace databáze → Správa z mobilu → Propojit mobil* ukáže QR kód.
2. Na iPhonu na něj namiř Fotoaparát, otevři odkaz v Safari a dej *Sdílet → Přidat na plochu*.
3. Na mobilu máš **Přehled** (osoby, fotografové, skupiny), **Osoby** (hledání, detail), **Kontrolu** (různý zápis jména, podobná a prohozená jména, velká a malá písmena, různé strany a funkce u kolegů, chybějící funkce) a **Opravy**.

**Stejné nálezy jako na Macu (2.9.2).** Kontrola na mobilu přebírá *Možné duplicity* a *Kvalitu databáze* přímo z Popisků na tvém Macu, i to, co máš skryté jako *Je to v pořádku*. *Je to v pořádku*, *Vrátit mezi nálezy* a *Jsou to různí lidé* z mobilu se při synchronizaci provedou i na Macu. Nahoře je vidět, z kdy nálezy jsou; když Mac déle než 2 dny neběžel, mobil na to upozorní. Rozdíly mezi kolegy (různá skupina, strana nebo funkce) jsou zvlášť a do počtu se nepočítají. Osoby, které nesdílíš, se na mobil neposílají.

**Opravy bez počítače (2.9.2).** Přehled ukazuje *Zdraví databáze* a klepnutí tě vezme k tomu, co opravit. Kontrola má čtyři části: *Nálezy* (s filtry jako na Macu, jde doplnit klub hráče nebo změnit zkratku klubu), *Kluby* (komu chybí číslo nebo fotka, změna čísla, přejmenování, možní dvojníci), *Fotky tváří* (podezřelé fotky s náhledem; *Prověřit fotky tváří* spustí prověření na Macu, výsledek přijde s další synchronizací) a *Záměny* (koho si program plete). Když Mac něco provést nemůže, v Opravách je u pokynu *nešlo provést* a důvod. Přidávání fotek, obnova zálohy a klíče zůstávají jen na Macu.

**Malé fotky u osob (2.9.3).** V Osobách je u jména malá fotka tváře. Připraví ji tvůj Mac při synchronizaci, u velké databáze to může trvat několik synchronizací. Kdo fotku nemá, má místo ní iniciály. Osoby, které nesdílíš, se do mobilu nepošlou.

Opravy z mobilu (přejmenování, sloučení, smazání, úprava skupiny, strany a funkcí) se odešlou jako návrh. **Popisky na tvém Macu ho při synchronizaci samy podepíšou a rozešlou** – klíč správce do mobilu nikdy nejde. Opravy se tedy provedou, až na Macu poběží Popisky (synchronizují se každých 15 minut). Při ztrátě telefonu dej *Odpojit mobil*: dosavadní propojení přestane platit.

*Jednou na začátku* musí vlastník repozitáře `popisky` na GitHubu zapnout stránky: *Settings → Pages → Build and deployment → Deploy from a branch → main / docs → Save*.

<!-- /jen-spravci -->
---

### Když něco nefunguje – nahlášení problému

*Nastavení → Nahlásit problém – diagnostika* (nebo odkaz **Nahlásit problém** vlevo dole pod copyrightem): napiš krátce, co se stalo, a klikni **Odeslat správci**. Program přiloží diagnostiku – verzi programu a macOS, nastavení, popisky, soupisky, deník chyb s celým výpisem a poslední zpracování; přístupové klíče a tokeny v ní nikdy nejsou. Sám přiloží i problémové fotky z posledního zpracování (chyba, ke kontrole, bez nalezené tváře; nejvýš 12, zmenšené) a k nim rozbor, co program na fotce viděl – i když jsi mezitím program restartoval. Po odeslání napíše, kolik fotek přiložil. Hlášení i s fotkami uvidí také ostatní kolegové se sdílením. Konkrétní problémovou fotku označíš v Kontrole tlačítkem **Do diagnostiky** – přiloží se přednostně.

Hlášení se pošle přes soukromou sdílenou databázi – v aplikaci ho uvidí jen správci v *Editaci databáze → Hlášení problémů*, kde si ho stáhnou (uloží se do `Popisky/export/Hlášení` a ukáže ve Finderu) a po vyřešení označí *Vyřízeno* – můžou připsat, jak se to vyřešilo. Hlášení se tím přesune do **Historie** (kdo ho nahlásil, kdy, kdo a kdy ho vyřídil, poznámka); samotná diagnostika se ze sdílené databáze smaže, ať nezabírá místo, a kdo si ji stáhl, má ji dál u sebe (*Ukázat diagnostiku*). Když sdílení nastavené není, diagnostika se jen uloží a ukáže ve Finderu – pošli ji e-mailem. *Jen uložit soubor* vytvoří diagnostiku bez odeslání.

**Stav hlášení a zprávy.** Svoje hlášení najdeš v *Nastavení → Moje hlášení* i se stavem: **Odesláno → Přijato → Řeší se → Opravuje se → Vyřešeno**. Když správce stav změní nebo ti napíše, objeví se u *Nastavení* tečka a upozornění. *Otevřít* ukáže celou konverzaci a můžeš správci odpovědět nebo něco doplnit (třeba když problém trvá). Správce v *Editaci databáze → Hlášení problémů* klikne u hlášení na *Otevřít*, vybere stav a napíše odpověď; stav *Vyřešeno* hlášení uzavře a přesune do Historie i s celou konverzací. Zprávy jdou přes sdílenou databázi, takže dorazí po nejbližší synchronizaci (obvykle do pár minut).

---

## 12. Aktualizace a modely

Automatické aktualizace jsou zapnuté jako výchozí. Když se nová verze stáhne, vyskočí okno *Stažena nová verze* s novinkami – projeví se po restartu (můžeš restartovat hned, nebo až budeš chtít). S vypnutou automatikou okno ohlásí *Je k dispozici nová verze* a nabídne stažení.

*Nastavení → Aktualizace*

- Program sám hlídá nové verze (každých pár hodin, i když je zapnutý) a připraví je; vymění se při příštím spuštění, nebo hned tlačítkem *Restartovat a dokončit*.
- Každá aktualizace je **digitálně podepsaná** a ověřená kontrolním součtem, stahuje se jen přes https.
- **Přeskočené verze nevadí** – každá aktualizace obsahuje celý program. Po spuštění uvidíš **co je nového** ve všech přeskočených verzích (historie: *Nastavení → Průvodce → Co je nového*).
- Když nová verze nenaběhne, spouštěč sám vrátí předchozí. Tvoje data se aktualizací nikdy nemění.
- *Modely rozpoznávání:* nahoře je vidět, jestli jsou modely aktuální a kdy se to naposledy kontrolovalo; tlačítkem *Zkontrolovat nové modely* to ověříš hned (program to jinak dělá sám každých pár hodin). Novější verzi už staženého modelu nainstaluješ tlačítkem *Aktualizovat* – model, který zrovna nepoužíváš, se tím nezapne. Nové modely se nabízejí s tlačítkem *Stáhnout a použít* (s přesností, licencí a velikostí); samy se stáhnou jen ty, které vydavatel označí jako doporučené. Po přepnutí program naučené tváře sám přepočítá a ke starému modelu se jde kdykoli vrátit tlačítkem *Použít*. Každý stažený model si program nejdřív ověří kontrolním výpočtem – když by na daném počítači počítal špatně (např. starší OpenCV), nepoužije se.
  - **EdgeFace Base** (k dispozici od 2.0.9): přesnější rozpoznávání tváří, hlavně z profilu a z jiného úhlu – v testu CPLFW 95 % proti 88 % u SFace, asi o polovinu pomalejší. Potřebuje OpenCV 5 (mají ho instalace z prosince 2026; u starších se ukáže jako nepodporovaný). Od 2.7.1 je **doporučený**: kdo si model nikdy sám nevybral, tomu se po aktualizaci sám stáhne a začne používat (naučené tváře se přepočítají, první popisování pak chvíli trvá déle). Kdo v Nastavení klikl *Použít* u jiného modelu, zůstane u své volby.
- **Nové modely:** když vyjde lepší model rozpoznávání, přibalím ho k aktualizaci (podepsaný jako program). Nový model se nejdřív jen **nabídne** (Nastavení → Modely rozpoznávání), takže si ho správce může vyzkoušet na vlastních fotkách. Až se osvědčí, vydá se jako **doporučený** – pak ho aplikace u všech stáhne sama, přepočítá naučené tváře z uložených výřezů a o novince se dozvíš v okně *Co je nového*.

---

## 13. Nastavení

- **Moje údaje:** autor, copyright a zdroj (redakce nebo agentura) – doplní se do každé fotky, pokud popisek neurčí jinak. **Můj výchozí popisek** z .XMP.
- **Zápis do fotek**, **jazyk**, **průvodce**, **novinky**, **Restartovat aplikaci**, **Výchozí nastavení**.
- **Místo na disku:** co kolik zabírá a tlačítko *Uvolnit místo* (smaže předchozí verzi programu, dokumentaci nástrojů a staré logy – nikdy fotky, databázi ani zálohy). Program uklízí i sám po každé aktualizaci. Většinu velikosti tvoří Python s knihovnami (~150 MB) a modely rozpoznávání (~40 MB) – to je v pořádku.
- **Moje role ve sdílené databázi** (žádost o správcovství).
- Pokročilé v `nastaveni.txt`: citlivost rozpoznávání (`JISTA_SHODA`, `MOZNA_SHODA`), jak dlouho držet záznamy (`ZAZNAMY_DNU`) a další.

---

## 14. Ochrana dat a zabezpečení

**Tvoje data:** otisky tváří jsou biometrické údaje. Jsou ve složce `databaze/` (přístupná jen tvému účtu na Macu) a – pokud zapneš sdílení – v soukromém repozitáři kolegů. Člověka smažeš v aplikaci; správce ho smaže u všech.

**Program:**

- Okno komunikuje s programem jen uvnitř Macu (127.0.0.1) a webové stránky v prohlížeči se k němu nedostanou: náhodný tajný klíč pro každé spuštění, kontrola adresy a původu požadavku, přísná bezpečnostní politika stránky. Všechna rozhraní jsou otestovaná zlomyslnými daty.
- Aktualizace i opravy správců jsou digitálně podepsané; vše ze sítě jen přes https s ověřeným certifikátem.
- Balíčky (databáze, zálohy, aktualizace) se kontrolují proti nebezpečným cestám, „zip bombám“ a obřím souborům. Zpracují se jen skutečné JPEGy (ne odkazy na jiné soubory).
- Přístupový klíč ke sdílení i podpisový klíč správce jsou v **Klíčence macOS**.
- Program nikdy sám nemaže fotky a neotevírá programy ani skripty.

**Na co dát pozor ty:** soukromý klíč `Popisky-soukromy-klic.pem` a přístupový klíč ke GitHubu nikdy nezveřejňuj; klíč posílej jen kolegům, kterým věříš, a když unikne, smaž ho na GitHubu a vytvoř nový. Aplikace není podepsaná u Applu (to vyžaduje placený účet Apple Developer), proto ji odblokuje instalace – instalačku ber jen od správce.

---

## 15. Když něco nefunguje

- Nejrychlejší je *Nastavení → Nahlásit problém – diagnostika* – správce dostane popis i diagnostiku.
- Nebo napiš na **info@lukaskabon.cz** (v aplikaci *Nastavení → O aplikaci → Napsat e-mail*).
- Přilož soubory `.aktualizace/aplikace.log` a `.aktualizace/spoustec.log` ze složky Popisky (skryté soubory zobrazíš ve Finderu klávesami ⌘⇧.).
- Často pomůže *Nastavení → Program → Restartovat aplikaci*.

**Jmenovci (2.9.0).** Dva různí lidé se stejným jménem: připiš za jméno rozlišení do závorky, např. „Jakub Lev (Plzeň)“ a „Jakub Lev (České Budějovice)“. V Databázi a v Kontrole je uvidíš s poznámkou, ale do popisku, metadat i do Photo Mechanicu se zapíše jen „Jakub Lev“.
