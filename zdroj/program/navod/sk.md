# Popisky – automatické popisy fotiek s rozpoznaním osôb

© 2026 Lukáš Kaboň · **info@lukaskabon.cz** – chyby, nápady aj otázky píš sem (v aplikácii: *Nastavenia → O aplikácii → Napísať e-mail*, verzia programu sa do e-mailu doplní sama).

Návod v ďalších jazykoch: `NAVOD.md` (čeština), `NAVOD_EN.md` (English), `NAVOD_HU.md` (magyar).

Program na Macu nájde na fotkách (JPEG) ľudí, spozná ich podľa **tváre** alebo **čísla dresu** a ich mená doplní do pripraveného popisu. Popis, mená (IPTC *Person Shown*), kľúčové slová a ďalšie údaje zapíše priamo do súboru, takže ich hneď uvidí Photo Mechanic.

**Čo zostáva u teba a čo sa zdieľa**

- Rozpoznávanie beží priamo v tvojom Macu. **Fotky ani ich popisy sa nikam neposielajú.**
- Ak zapneš **zdieľanie s kolegami**, do súkromného repozitára na GitHube sa posiela **databáza ľudí**: mená, skupina, strana a funkcia, malé výrezy tvárí, naučené tváre a súpisky klubov. Vďaka tomu kolegovia spoznajú rovnakých ľudí. Vybrané osoby môžeš zo zdieľania vylúčiť (kapitola 10).
- Program sa pripája na internet ešte kvôli **aktualizáciám** (len sťahuje podpísané balíčky z GitHubu).

---

## Čo program vie – prehľad

| Čo | Kde | Kapitola |
|---|---|---|
| Spozná ľudí podľa **tváre**, športovcov aj podľa **čísla a priezviska na drese** | automaticky | 6 |
| Doplní do popisu **mená zľava doprava**, dátum, mesto, funkciu, stranu alebo klub | Upraviť popis | 5 |
| Zapíše popis, mená (*Person Shown*), kľúčové slová a polia agentúr **priamo do JPEG-u** – Photo Mechanic ich hneď vidí | Popísať fotky | 6 |
| **Sleduje priečinok** – fotky exportované počas fotenia popíše sám | Popísať fotky | 6 |
| **Kontrola** neistých fotiek: klik na tvár, klik do fotky (človek chrbtom), klávesy Enter / Esc / → | Kontrola | 7 |
| **Nový človek priamo z fotky** – napíšeš meno, Enter; v Databáze je potom oranžovo *NOVÝ*, kým ho nedoplníš | Kontrola, Databáza | 7, 4 |
| **Učí sa** z každej opravy, ponúka opakujúce sa neznáme tváre a opravy z Photo Mechanicu | Učenie | 8 |
| Databáza ľudí, **športov** (tímové aj individuálne), klubov a tímov, skupín a strán; **zlúčenie** duplicít | Databáza | 4 |
| **Code Replacements** z Photo Mechanicu – import, export, mená v popise presne ako v kódoch | Databáza → Kluby a tímy | 9 |
| **Súpiska zo zápisu o zápase** – z fotky alebo PDF zápisu pripraví kódy a súpisky | Súpiska zo zápisu | 9 |
| **Zdieľanie databázy** s kolegami cez súkromný GitHub, zálohy | Databáza → Zdieľanie | 10 |
| Správcovia: opravy pre všetkých, štatistiky, správa z iPhonu | Správa | 11 |
| **Nahlásenie problému** správcovi jedným klikom, **automatické aktualizácie** | Nastavenia | 11, 12 |
| Štyri jazyky programu (CZ / SK / EN / HU) a samostatne jazyk popisov | vľavo dole, Nastavenia | 2, 4 |

**Najrýchlejší začiatok:** prejdi sprievodcu (otvorí sa sám, inak **?** vľavo dole) → v *Upraviť popis* si vyber vzor a ulož popis → v *Popísať fotky* vyber priečinok a klikni *Načítať a rozpoznať* → v *Kontrole* doplň, koho program nespoznal → *Zapísať popisy do fotiek*.

---

## 1. Inštalácia (raz)

1. Rozbaľ ZIP, napríklad do priečinka Dokumenty. Priečinok `Popisky` potom už nepresúvaj, a ak áno, spusti inštaláciu znova.
2. Otvor aplikáciu **Terminál** (Spotlight → „Terminál“) a napíš `bash ` (s medzerou na konci).
3. Pretiahni do okna Terminálu súbor **Instalace.command** a stlač Enter.
4. Inštalácia trvá pár minút. Stiahne Python, knižnice a exiftool (overí jeho kontrolný súčet) a vytvorí aplikáciu **Popisky.app**. Na konci sa okno Terminálu samo zavrie.

Potom Popisky.app spúšťaj dvojklikom (beží bez okna Terminálu) a môžeš si ju pretiahnuť do Docku. Potrebné: macOS 12 alebo novší, internet pri inštalácii. Rýchlejší je Mac s čipom M1 a novším.

Pri prvom spustení sa ukáže **sprievodca**: čo program vie, tvoje údaje (meno, copyright, zdroj), databáza, popisy, šport a súpisky, popisovanie, Kontrola a zdieľanie. Na konci môžeš spustiť **prehliadku**, ktorá ti ukáže tlačidlá priamo v aplikácii (šípkami → / ← ďalej a späť, Esc koniec). Oboje spustíš kedykoľvek znova cez **?** vľavo dole alebo *Nastavenia → Sprievodca*.

---

## 2. Okno a ovládanie

- **Okno** sa prvýkrát otvorí zhruba na 90 % obrazovky. Keď ho zväčšíš, zmenšíš alebo posunieš, program si to zapamätá.
- **Boxy** na všetkých stránkach môžeš **zbaliť** (▾ vpravo hore v boxe) alebo **pretiahnuť** inam (úchyt ⋮⋮). Rozloženie sa pamätá.
- **Jazyk** prepneš vľavo dole: **CZ / SK / EN / HU**.
- **Vzhľad** – svetlý ☀, podľa systému ◐ alebo tmavý ☾ – prepneš vľavo dole pod jazykom.
- Vľavo dole vidíš stav programu a stav zdieľania (keď je zapnuté): počas synchronizácie sa točí **⟳ Synchronizujem…**, po dokončení naskočí zelené **✓ Synchronizované práve teraz** a potom **Synchronizované pred …**. Kliknutím synchronizuješ hneď.
- **Bodky v bočnom paneli:** pri *Kontrole* = fotky čakajú na kontrolu, pri *Databáze* = noví ľudia na doplnenie, pri *Nastaveniach* = pripravená aktualizácia.
- *Nastavenia → Program*: **Reštartovať aplikáciu** a **Predvolené nastavenia** (vráti prahy rozpoznávania, zobrazenie, veľkosť okna a rozloženie boxov; tvoje údaje, databáza, popisy a zdieľanie zostanú).

---

## 3. Priečinky

```
Popisky/
├── Popisky.app          ← aplikácia (vznikne inštaláciou)
├── akce/                ← uložené popisy (text, formát mien, tímy, údaje do fotky)
├── databaze/
│   ├── tvare/           ← referenčné fotky ľudí  (Skupina/Meno/fotky.jpg)
│   ├── soupisky/        ← súpisky tímov (Klub.csv: číslo;meno)
│   └── naucene/         ← čo sa program naučil z tvojich opráv (nemazať)
├── vstup/               ← predvolený priečinok s fotkami na popísanie (môžeš vybrať iný)
├── hotovo/              ← prehľad každého popisovania (_prehled.csv), prípadne kópie fotiek
├── Zálohy/              ← zálohy databázy
├── Ke smazání/          ← fotky, ktoré si v Kontrole označil na zmazanie
├── export/              ← exporty pre Photo Mechanic a zdieľanie databázy súborom
├── program/             ← samotný program (pri aktualizácii sa vymení celý)
└── nastaveni.txt        ← pokročilé nastavenia (citlivosť)
```

Skryté priečinky `.prostredi` (Python), `.nastroje` (exiftool) a `.aktualizace` (stav programu) nemaž.

**Kam sa zapisuje:** v predvolenom nastavení program zapisuje **priamo do tvojich JPEG-ov**, rovnako ako Photo Mechanic – nevznikajú kópie. Menia sa len metadáta, nie obraz. Keď prepínač *Zapisovať priamo do fotiek* vypneš, popísané kópie vzniknú v `hotovo/<názov popisu>/`.

---

## 4. Databáza: ľudia, športy, kluby, skupiny a strany

**Ľudia** sú v **galérii tvárí** (fotka, funkcia, klub, číslo, veľkosť; štítok počet fotiek alebo **bez fotky**). Vľavo rýchle filtre, **skupiny a športy** s počtami a **veľkosť databázy**. Prepínač **Mriežka / Tabuľka**. **Kluby** sú karty s lištou **Spozná podľa tváre X z Y**; premenovať, zlúčiť a zmazať je pod **⋯**.

**Ako to do seba zapadá**

- Každý človek patrí do jednej **skupiny**. Skupina je buď **šport** (Hokej, Tenis…), alebo iná skupina (Politici, Reportáž). Podľa skupín popis vie, koho na fotkách čakať.
- **Tímový šport** (hokej, futbal, volejbal, para hokej) má **kluby a tímy** so súpiskou: čísla dresov, kódy pre Photo Mechanic. Hráč má klub a číslo.
- **Individuálny šport** (tenis, atletika, plávanie) nič ďalšie nepotrebuje – stačí meno a fotky. Klub vyplniť môžeš, číslo netreba.
- Každý klub patrí k **jednému športu**. Keď človeku vyberieš klub, skupina (šport) sa doplní sama.

| Šport | Druh | Klub | Číslo dresu |
|---|---|---|---|
| Hokej, Futbal, Volejbal, Para hokej | tímový | áno, so súpiskou | áno |
| Tenis, Atletika, Plávanie | individuálny | nepovinný | netreba |
| Politici, Reportáž | ostatné | – | – |

Sekcia **Databáza** má záložky:

- **Osoby:** *+ Pridať osobu* (meno, skupina, klub a číslo dresu, strana, funkcia a 3–10 fotiek tváre). Kliknutím na riadok osobu upravíš – premenovanie, iná skupina aj **prestup do iného klubu**. Viac ľudí naraz upravíš alebo zmažeš cez zaškrtnutie. Keď zakladáš novú osobu a podobná už existuje (bez diakritiky, obrátene, s preklepom), program sa spýta **„Podobná osoba už je v databáze“**. Nad tabuľkou je **počet osôb** (moje / od kolegov) a filter **Moje / Od kolegov**. Tabuľka má vlastné rolovanie a hlavička zostáva hore; pri veľkej databáze sa ukazuje po 200 riadkoch (*Zobraziť ďalšie*), hľadanie a *Vybrať všetko* však pracujú s celou databázou. Kliknutím na názov stĺpca radíš (napr. podľa počtu fotiek alebo veľkosti); stĺpec **Veľkosť** ukazuje, koľko osoba zaberá na disku. *Upraviť vybrané* pri jednej osobe otvorí jej údaje, pri viacerých predvyplní, čo majú spoločné; po hromadnej úprave zrušíš výber tlačidlom **Hotovo ✓**. Filtre vrátiš jedným klikom **✕ Zrušiť filtre**. Hľadať môžeš podľa mena aj podľa kódu z Photo Mechanicu (`V12`).
  - **Z akých fotiek sa učí:** v okne osoby sú *Fotky tváre* (základné) a pod nimi **Naučené z popísaných fotiek** – výrezy, ktoré si program uložil sám (zelené), a omyly, ktoré už neurobí (červené). Ak sa naučil niekoho iného, ✕ ho zabudne.
  - Ten istý človek v dvoch skupinách sa pri štarte sám zlúči do jednej zložky.
- **Noví ľudia na doplnenie:** človek, ktorého pridáš v Kontrole, je v zozname **hore oranžovo so značkou NOVÝ · doplň** (po prejdení myšou uvidíš, kedy, pri ktorom popise a na ktorej fotke vznikol). Nad tabuľkou je riadok s počtom nových, *Zobraziť len nových* a *Všetci sú v poriadku*; vo filtri *Novo pridaní*. Klikni na riadok, doplň klub, číslo alebo funkciu a ulož – značka zmizne. Keď nie je čo doplniť, stačí **✓** pri mene. Značka je len u teba, kolegom sa nezdieľa.
- **Prestup hráča (2.8.4):** v okne hráča tlačidlo *Prestup…* vedľa poľa Klub, pre viac hráčov ich vyber v zozname a daj *Prestup…* v lište dole. Vyber nový klub; číslo je predvyplnené – ak ho v novom klube už niekto má, program to hneď ukáže aj s najbližšími voľnými číslami (prázdne = bez čísla, napr. tréner). Vedľa uvidíš nový kód pre Photo Mechanic (=V49= → =H9=). Po *Vykonať prestup* je dole tlačidlo *Vrátiť* (vráti aj pôvodné číslo). Prestup sa pošle kolegom; ak má nový klub iný šport, hráč sa presunie aj do skupiny toho športu.
- **Kódy pre Photo Mechanic (2.8.4):** kód hráča je vždy skratka klubu + číslo v súpiske. Zmena čísla, oprava mena aj zmena skratky sa do Exportu pre PM a do súborov v *export/Code replacements* prepíše hneď – aj u trénerov. Import CR z PM do existujúceho klubu hráčov doplní a nič nezmaže; mená bez diakritiky spáruje s tými v databáze a skratku klubu neprepíše. **(2.8.5)** Pri každom tíme akcie je pole **CR** s písmenom klubu – môžeš ho tam hneď zmeniť; platí pre klub všade (všetky akcie, súbory pre PM, kolegovia). Len písmená (max. 6), prázdne pole skratku zruší. Tlačidlo **Prideliť jedinečné písmená…** (Databáza → Kluby a tímy) navrhne každému klubu jedno písmeno, jedinečné v rámci športu.
- **Fotka s viacerými ľuďmi:** keď program na pridanej fotke nájde viac tvárí, ukáže ich vedľa seba. Klikni na tú, ktorá k osobe patrí (zozelenie – *Ponechať*, ostatné sčervenajú), a potvrď **Ponechať vybranú tvár**. Keď je fotka celá zlá, **Zmazať celú fotku**. ✕ aj *Zmazať celú fotku* mažú hneď (do koša databázy). Ostatné tváre sa z kópie v databáze vyrežú a zakryjú (tvoja originálna fotka sa nemení). Fotky, ktoré už v databáze sú a majú viac tvárí, majú žltý štítok **2× tvár** – kliknutím vyberieš správnu. Po výbere program ponúkne aj **ostatné tváre z fotky**: napíš pri nich meno a založí sa ďalšia osoba (alebo sa fotka pridá osobe, ktorá už v databáze je). Bez mena sa tvár nepoužije.
- **Kluby a tímy:** *+ Nový klub / tím* (názov a šport), premenovať, zmazať, súpiska hráčov, import a export code replacements pre Photo Mechanic (kapitola 9). V stĺpci **Šport** vyberieš, k akému športu klub patrí; zoznam sa dá filtrovať podľa športu. Keď šport chýba, program ho odhadne podľa hráčov (*– odhad*); potvrdíš ho **✓** alebo tlačidlom *Potvrdiť všetky odhady*.
- **Zlúčiť:** pri klube, skupine aj strane je tlačidlo *Zlúčiť* – vyberieš, s čím sa má spojiť a ktorý názov zostane. Nič sa nezmaže: hráči sa spoja do jednej súpisky (pri rovnakom čísle platí klub, ktorý zostane), pri skupinách sa spoja aj fotky toho istého človeka. Názvy líšiace sa len veľkými písmenami alebo diakritikou („HC Vitkovice ridera“ a „HC Vítkovice Ridera“) program spojí sám pri spustení. Keď majú dva kluby väčšinu rovnakých hráčov, program ich ponúkne na zlúčenie a import z Photo Mechanicu ich spojí rovno.
- **Skupiny a športy:** štandardne športy Hokej, Futbal, Volejbal, Para hokej (tímové), Tenis, Atletika, Plávanie (individuálne) a skupiny Politici a Reportáž. Ďalší šport alebo skupinu pridáš tlačidlom *+ Nová skupina / šport* a v stĺpci **Druh** zvolíš *Tímový šport*, *Individuálny šport* alebo *Ostatné*.
- **Strany:** vzniknú samy, keď stranu napíšeš pri osobe; dajú sa premenovať pri všetkých naraz.
- **Zdieľanie:** zdieľanie s kolegami, záloha, export a import (kapitola 10).

Mená sa ukladajú v tvare **Meno Priezvisko** (napr. „NOVÁK Jan“ sa prepíše na „Jan Novák“). Zmazané veci sa presúvajú do `databaze/kos`, odkiaľ sa dajú vrátiť. Dole je veľkosť databázy, *Zmenšiť databázu* a *Vysypať kôš*.

---

### Jazyk programu a jazyk popisov

Sú to dve rôzne nastavenia. **Jazyk programu** (menu a tlačidlá) prepneš vľavo dole: CZ / SK / EN / HU. **Jazyk popisov** je v *Nastavenia → Moje údaje*. Program tak môžeš mať slovensky a popisy písať anglicky pre agentúru. Jednotlivý popis môže mať aj vlastný jazyk (*Upraviť popis → Jazyk popisu*).

**Funkcie osôb sú v spoločnej databáze pre každý jazyk zvlášť** („predseda vlády“ / „Czech Prime Minister“ / „předseda vlády“ / „miniszterelnök“). Do popisu sa vezme funkcia v jazyku popisu. Keď v ňom chýba, **nedá sa tam nič** a fotka sa označí na kontrolu („chýba funkcia (EN)“). Iný jazyk sa nikdy nepoužije. Pri synchronizácii s kolegami sa dopĺňa každý jazyk zvlášť, takže sa nič neprepíše.

V úprave osoby je pod funkciou rozbaľovacia časť **Funkcia v ďalších jazykoch a podoba mena**. Meno pre jazyk vyplň len tam, kde sa píše inak (napr. maďarsky „Babiš Andrej“). Filter **Chýba funkcia (EN)** ukáže, komu funkcia v tvojom jazyku chýba. Keď je funkcia v zlom jazyku, označ osoby a v *Upraviť vybrané* použi **Funkcia je zadaná v zlom jazyku – presunúť**.

**Fotky podľa názvov súborov a noví hráči (2.8.2):** v Databáze *Pridať fotky podľa názvov* (alebo menu ⋯ pri klube) priradí fotky pomenované menom (viktor_budinsky.jpg, aj bez diakritiky alebo priezvisko_meno) a uloží ich ako fotky tváre. Ľudia, ktorí v databáze nie sú, sa ukážu s predvyplneným menom a založia sa rovno do tímu vybraného hore. Číslo na začiatku názvu sa uloží ako číslo dresu (23_matous_babka.jpg). Meno sa dá opraviť kliknutím; *skontrolovať meno* znamená, že názov súboru nemal diakritiku. Rovnakú fotku program nepridá dvakrát – ani zmenšenú, ani od kolegu. Hneď po uložení ponúkne lišta dole *Vrátiť*.

**Čísla dresov a export fotiek (2.8.3):** číslo na začiatku názvu (34_Meno_Priezvisko.jpg) sa vyplní aj hráčom, ktorí už v databáze sú – ak číslo nemajú, doplní sa samo; iné číslo sa zmení len po zaškrtnutí *zmeniť na č. …*; číslo iného hráča klubu sa neprepíše. Číslo sa potom objaví aj v *Exporte pre PM*. V menu ⋯ pri klube je *Exportovať fotky tvárí* – titulná fotka každého človeka sa uloží do *export/Fotky tváří/<klub>* ako 34_Meno_Priezvisko.jpg. Priečinok sa dá znova importovať bez duplicít.

---

## 5. Upraviť popis

V bočnom paneli **Upraviť popis** (alebo na stránke *Popísať fotky* tlačidlo *Upraviť* / *+ Nový popis*).

**Text popisu** napíš ako obvykle a vlož značky:

- `<JMENA>` – mená zľava doprava, napr. „(zľava) Jan Novák (ANO) a Eva Malá (ODS)“,
- `<DATUM>` – dátum vyhotovenia fotky slovami („8. decembra 2026“), pri viacdňovej akcii pri každej fotke ten správny,
- `<MESTO>` – mesto z údajov do fotky.

Príklad: `Modernizácia areálu Tatra Trucks, <DATUM>, <MESTO>. [[Na snímke <JMENA>.]]` → „Modernizácia areálu Tatra Trucks, 8. decembra 2026, Kopřivnice. Na snímke (zľava) Jan Novák (ANO).“ Text v `[[ ]]` sa vynechá, keď program na fotke nikoho nespozná.

**Headline (titulok):** pole hore nad textom popisu; môže obsahovať aj značky. Zapíše sa do XMP aj IPTC ako v Photo Mechanicu. Text popisu je pole **Description / Caption**.

**Štýl značiek** zvolíš hore vpravo v editore: `<JMENA>`, `%JMENA%`, `#JMENA#` alebo **Vlastný…** – vyberieš si znak pred a za (napr. `$JMENA$`). Program rozumie všetkým štýlom, takže fungujú aj staršie popisy. (Zložené zátvorky `{ }` nepoužívaj – tie používa Photo Mechanic.)

**Mená:**

- **Formát mena** vyberieš z dlaždíc s ukážkou podľa druhu akcie: *Šport:* **Kód z Photo Mechanicu** (odporúčané), **Meno z klubu**, Meno (klub, č. číslo), Meno (klub), Meno (klub, no. číslo). *Politika:* **Funkcia meno (strana)** (odporúčané), Meno (strana), Funkcia meno, Meno (funkcia). *Ostatné:* Len meno, **Vlastný** – zo štítkov a vlastného textu.
- **Ako spojiť viac mien:** *Na začiatok* („(zľava)“ – len pri viacerých menách) a *Pred posledné meno* („a“); medzi ostatnými čiarka. Ukážka vpravo berie tvoje tímy a prepína *1 / 2 / 3 / Nikoho*.
- **„(zľava)“ a spojka „a“** – ako má začínať a spájať výpočet mien. Veľkosť písmen program nikdy nemení – „(zľava)“ zostane malým, „(Zľava)“ veľkým, aj na začiatku vety.
- **Koho program čaká:** skupiny (Politici, Hokej…) alebo všetci. Tváre sa ale porovnávajú so **všetkými** ľuďmi v databáze: ľudí zo skupín popisu zapíše pri bežnej zhode, ostatných (napr. politika na futbale) len pri veľmi istej zhode, inak ich ponúkne v Kontrole.
- **Prepísať existujúci popis:** text z fotoaparátu alebo starý popis sa nahradí; popis z Photo Mechanicu so značkou `<JMENA>` sa len doplní.

**Čísla dresov (šport):** prepínač v karte Tímy a čísla dresov. Pri tímových športoch (hokej, futbal, volejbal, para hokej) ho zapni a pridaj oba tímy; pri individuálnych športoch, politike, reportáži a ostatných akciách ho nechaj vypnutý. Farba dresu rozhoduje, keď rovnaké číslo majú oba tímy: vyber ju zo zoznamu, klikni na **koliesko** (ľubovoľný odtieň), naber ju **kvapkadlom** z fotky, alebo nechaj **Automaticky** – program sa ju naučí sám. Zápas má vždy najviac dva tímy – po výbere oboch tlačidlo *Pridať tím* zmizne (2.8.6).

**Bodka na konci:** keď popis končí menami, bodku za ne písať nemusíš – program ju doplní sám. Keď ju napíšeš a nikoho nespozná, nezostanú na konci dve.

**Rozloženie editora:** hore je názov popisu, stav (*Pripravené* / *Na doplnenie: N* – klikom sa otvorí, čo chýba), **Načítať popis z PM** a *Uložiť popis*; lišta zostáva viditeľná aj pri posune. Pod ňou sú **Moje šablóny**. Formulár má päť sekcií – otvorená je vždy jedna, ostatné ukazujú jednu vetu so zhrnutím:
- **Popis a kľúčové slová** – to, čo sa mení pri každom fotení: Description/Caption, kľúčové slová, Headline a Title. Značky sú farebné štítky (*Mená*, *Dátum*, *Mesto*), vkladajú sa tlačidlami na miesto kurzora. Časť, ktorá sa vynechá, keď program nikoho nespozná, je prerušovane orámovaná – označ text a klikni na *Voliteľná časť*. Ručné písanie značiek: *Upraviť ako text*.
- **Mená**, **Koho hľadať**, **Údaje do fotky**, **Pokročilé**.

Vpravo je **Ukážka popisu** s obrázkom, hotovým popisom, údajmi a kontrolou; prepínač *Spoznal 2 ľudí / Nikoho*. Klikom na čokoľvek v ukážke sa otvorí sekcia, kde sa to upravuje.

**Moje šablóny:** svoj štandardný popis si ulož tlačidlom *+ Uložiť ako šablónu* – nabudúce ho použiješ jedným klikom a doplníš len popis a kľúčové slová. Šablóna s hviezdičkou (*Predvolená pre nové popisy*) sa použije pre každý nový popis. Šablóny zostávajú len u teba.

**Premenovať alebo zmazať popis (2.9.2):** *Popísať fotky → Spravovať*. Fotiek sa to nedotkne, fotky čakajúce v Kontrole zostanú pri premenovanom popise. Zmazaný popis nájdeš dole pod *Zmazané* a *Vrátiť* ho obnoví. Keď zmeníš názov priamo v *Upraviť popis*, program sa opýta, či ho uložiť ako nový, alebo pôvodný premenovať.

**Kategórie popisov (2.9.3):** výber v *Popísať fotky* aj hore v *Upraviť popis* je rozdelený na *Obľúbené*, *Moje popisy* a *Vzory*; ťuknutím na názov kategóriu rozbalíš alebo zbalíš. *Zmazať* je pri každom popise, v kategórii Vzory ide *Zmazať všetky vzory* naraz. Čo zmažeš, nájdeš pod *Zmazané* a *Vrátiť* to obnoví. Keď vzor upravíš a uložíš, program ponúkne *Uložiť ako môj*: popis dostane vlastný názov a vzor zostane, ako bol. Vzor, ktorý zmeníš priamo, sa zaradí medzi Moje popisy.

**Údaje do fotky** (ako v Photo Mechanicu): mesto, kraj, krajina, zdroj, autor, copyright, naliehavosť, **kľúčové slová** a **Special Instructions**. Prázdne polia zostanú vo fotke bez zmeny. Prázdny autor, copyright a zdroj sa doplnia z *Moje údaje*.

**Agentúrne polia** (AP, EPA, Reuters…) sú v Údajoch do fotky stále a zoradené ako v Photo Mechanicu: Creator's Job Title, Credit, Caption Writer, Title / Object Name, Job ID (Transmission Reference), Kategória, Doplnkové kategórie a Kód krajiny. Pri načítaní šablóny agentúry sa vyplnia samy; jedinečné ID konkrétnej fotky sa nikdy nepreberajú. Štýl dátumu **English AP** píše „Thursday, Dec. 10, 2026“, **English** „10 December 2026“ (EPA).

**Ďalšie polia:** ak v Photo Mechanicu používaš ďalšie kolónky (Headline, Sublocation, Job ID, Credit…), pridáš ich tlačidlom *+ Pridať pole*. Keď načítaš šablónu .XMP kolegu (*Načítať popis z PM*), jeho ďalšie polia sa doplnia samy. Zapisovať sa dajú len textové polia IPTC/XMP.

**Jazyk dátumu:** v časti *Ďalšie polia a pokročilé* (*Jazyk popisu*). Predvolený je jazyk aplikácie.

**Vzory:** Politika, **Reportáž** (všetko ostatné), Hokej, Futbal, Volejbal, Para hokej (s číslami dresov), Tenis, Atletika a Plávanie (meno a v zátvorke klub, ak ho človek má). Vzor si otvor, uprav a ulož pod novým názvom. Vzory sú v jazyku aplikácie – po prepnutí jazyka sa nezmenené vzory vymenia za vzory v novom jazyku.

**Obľúbené hodnoty:** pri poliach Mesto, Kraj, Krajina a Zdroj klikni na ☆ – hodnota sa uloží do obľúbených a program ju ponúka ako prvú. Po výbere známeho mesta sa doplní kraj a krajina. Nový popis prevezme kraj, krajinu a zdroj z obľúbených alebo z posledného popisu.

**Rozpracovaný popis:** editor si priebežne pamätá, čo píšeš – aj keď aplikáciu zavrieš. *Zahodiť zmeny* vráti uložený stav.

**Môj predvolený popis** (*Nastavenia → Moje údaje*): nahraj svoju šablónu z Photo Mechanicu (.XMP) a každý nový popis sa predvyplní podľa tvojho zvyku.

---

## 6. Popísať fotky

1. Vyber **Popis** a **Fotky** – klikni na cestu k priečinku (alebo *Vybrať priečinok…*). Fotky doň daj napr. exportom z Lightroomu.
2. **Krok 1 · Načítať a rozpoznať:** program načíta fotky z vybraného priečinka a ukáže, kto je na nich. **Do fotiek zatiaľ nič nezapíše** (karty majú štítok NEZAPÍSANÉ).
3. Prípadne oprav v **Kontrole** (kapitola 7).
4. **Krok 2 · Zapísať popisy do fotiek:** zapíše popis, mená a údaje – aj s tvojimi opravami. Krok 1 môžeš vynechať a kliknúť rovno sem.

Pod výsledkami je panel **čo ďalej**: *Skontrolovať*, *Zapísať popisy*, *Znova rozpoznať* (keď si medzitým pridal ľudí), *↻ Obnoviť*.

**Ďalšie možnosti** (v zbalenej časti karty Fotky): *Sledovať priečinok*, *Popísať aj fotky, ktoré už program raz popísal* a *Publikum*. Keď je niektorá zapnutá, je to vidieť aj pri zbalenom nadpise („zapnuté: …“). Hotové kroky *Popis* a *Fotky* majú zelenú fajku; po načítaní je v paneli *čo ďalej* len jedno hlavné tlačidlo.

**Sledovať priečinok:** keď je zapnuté a aplikácia beží, každá nová fotka, ktorú do priečinka uložíš (napr. priebežný export z Lightroomu počas dlhšej akcie), sa do pár sekúnd **sama rozpozná a popíše**. Neisté fotky dostanú štítok KONTROLA.

**Popísať aj fotky, ktoré už program raz popísal:** normálne ich preskočí; zapni, keď chceš popisy vytvoriť znova (napr. po pridaní ľudí do databázy). Preskakuje ich aj **Načítať a rozpoznať** – opravy z Kontroly sa tak nikdy nestratia. Keď program narazí na nové fotky ľudí v databáze, naučí sa ich a v riadku postupu ukáže, **koľko ľudí sa nově naučil spoznávať**.

**Opakované načítanie je rýchle:** už popísané fotky, ktoré sa odvtedy nezmenili, program spozná podľa názvu, veľkosti a času zmeny a vôbec ich neotvára. Ďalšiu fotku si pritom vždy načíta z disku na pozadí.

Ako program rozhoduje: istá tvár → meno sa zapíše; číslo dresu na súpiske s jasným tímom → zapíše sa; neistá tvár → nezapíše sa a fotka dostane **KONTROLA**; tvár a číslo si odporujú → zapíše sa meno podľa čísla a fotka dostane KONTROLA. Mená sa radia zľava doprava, ľudia v pozadí sa ignorujú. Dôvody sú aj v `hotovo/<popis>/_prehled.csv`.

- **Obľúbené popisy:** hviezdička ☆ vedľa výberu popisu – obľúbené sú v ponuke hore.
- **Priečinok s fotkami** je po spustení ten naposledy použitý, inak Plocha; výber priečinka sa otvorí tam.
- **Rozmazaní ľudia v pozadí (2.9.1):** pri zápase sa neostrá neznáma tvár vedľa ostrého spoznaného hráča (divák za sklom) nehlási a fotka kvôli nej nejde do Kontroly. V Kontrole na ňu ide ďalej kliknúť. Pri divadle, politike a ďalších akciách bez tímov sa nič nemení.
- **Séria snímok (2.9.1):** keď program človeka na jednej snímke nespozná, ale na snímke odfotenej do 2 sekúnd áno, doplní meno (*séria snímok*), alebo ho len navrhne. Z týchto mien sa neučí.
- **Tvár proti číslu (2.9.1):** keď číslo dresu ukazuje na jedného hráča a tvár na iného, zapíše sa meno podľa čísla, ale fotka ide do Kontroly.
- **Príprava pred zápasom (2.9.1, nepovinné):** pri popise s tímami ukáže tlačidlo *Príprava pred zápasom* hráčov zo súpisiek, ktorí majú menej ako 4 fotky tváre. Kliknutím k nim fotky pridáš.
- **Publikum:** fotka, na ktorej je aspoň toľko ľudí, koľko nastavíš pri *Publikum: od … ľudí na fotke* (predvolene 20, 0 = vypnuté), sa spracuje rýchlo: nečítajú sa dresy, neznámi ľudia sa nehlásia a fotka nejde do Kontroly. Má sivý štítok **PUBLIKUM**. Výnimka: keď je v popredí výrazne väčšia tvár (hráč alebo rečník pred plnou tribúnou), je to normálna fotka – čítajú sa čísla dresov a ľudia vzadu sa ignorujú.
- **Zrušiť načítanie:** po kroku *Načítať a rozpoznať* je tlačidlo *✕ Zrušiť – nič nezapisovať*. Zahodí načítané výsledky (zmiznú aj z Kontroly) a do fotiek sa nič nezapíše. Ľudia, ktorých si medzitým v Kontrole určil, zostanú v databáze.

---

- **Fotka v prehľade (2.5.0):** v okne osoby nabehni na fotku tváre alebo naučený výrez a klikni na **★** – zobrazí sa na karte v galérii. Človek bez fotky tváre ukáže naučenú tvár. Zmazanie naučeného výrezu hneď upraví počet „naučené“ aj rozpoznávanie.

## 7. Kontrola

**Od najdôležitejšej fotky (2.9.1):** prvé sú fotky, na ktorých je neznámy človek čakajúci aj inde. Pri nich je napísané, na koľkých ďalších fotkách určenie pomôže.

**Späť potiahnutím (2.7.6):** gesto späť / vpred na Magic Mouse alebo trackpade (aj ⌘[ a ⌘]) funguje ako v Safari.


Fotky, pri ktorých si program nebol istý (červená bodka pri **Kontrole**). Hore prepínaš **Na kontrolu / V poriadku / Publikum / Všetky** – skontrolovať a opraviť tak môžeš aj fotky, ktoré program popísal sám. Klikni na fotku – uvidíš rámčeky okolo ľudí: **zelený** = spoznaný, **oranžový** = rozhodni, **čiarkovaný** = pozadie.

**Určiť, kto to je**

1. **Klikni na tvár** → okno „Kto je to?“: *Áno, je to …*, hľadanie v databáze (funguje bez diakritiky aj podľa kódu `V12`), *Nový človek*. Hore vidíš, čo program určil. Dve rôzne tlačidlá:
   - **Nie je to X** (program sa pomýlil – nabudúce ich nezamení): program sa pomýlil. Meno zmizne a program si zapamätá, že táto tvár nie je X. Potom klikni znova a vyber správneho človeka.
   - **Osoba v pozadí** (spoznaný správne, len nepatrí do popisu): človek je spoznaný dobre, len do popisu nepatrí (pozadie).
   Vpravo je zoznam ľudí zľava doprava; legenda pod fotkou vysvetľuje farby rámčekov.
2. **Navrhnutý človek** má pod tlačidlom náhľady svojich fotiek z databázy – hneď vidíš, či sedí. Pri hráčoch je za menom kód z Photo Mechanicu, napr. *Dominik Hrachovina (V49)* (bez kódu číslo dresu).
3. Fotka sa **hneď opraví** (pri načítaných fotkách náhľad; do súboru sa zapíše v kroku 2) a program si tvár zapamätá.
4. **Raz určíš, všade sa opraví:** program toho človeka hneď hľadá aj na ostatných fotkách na kontrolu. Medzitým vpravo dole svieti plávajúci štítok *Hľadám na ďalších fotkách…* (okno sa nehýbe). Ručne: *Znova rozpoznať fotky na kontrolu*. Prejde aj fotky, na ktorých si už niečo určil alebo ignoroval, a každá fotka sa pri otvorení porovná znova so všetkým, čo sa program medzitým naučil.

**Nový človek priamo z fotky**

- V okne „Kto je to?“ napíš celé meno. Keď ho databáza nepozná, prvý riadok je **Pridať nového človeka „…“** – Enter (alebo klik) ho uloží aj s fotkou tváre.
- Dostane rovno **skupinu podľa popisu** (pri hokejovom zápase *Hokej*, pri popise pre politikov *Politici*).
- V Databáze je potom hore **oranžovo so značkou NOVÝ · doplň**, kým mu nedoplníš klub, číslo alebo funkciu (kapitola 4).
- Podrobnejší formulár (skupina, klub, číslo hneď) otvorí *Nový človek*.

**Ďalšie možnosti**

- **Človek bez tváre** (chrbtom, v zákryte): klikni do fotky na miesto, kde je – pridáš ho rovnako ako tvár a meno sa zapíše do popisu na správne miesto zľava doprava.
- **Publikum, fanúšikovia:** *Ignorovať všetkých ľudí na fotke* jedným klikom.
- **Ležiaci / padajúci hráč:** program hľadá číslo dresu aj vedľa hlavy a navrhne hráča v Kontrole.
- **Helma, tvár z boku:** meno zapíš, do popisu sa dostane, ale program sa z takej tváre neučí (inak by si každú helmu z boku plietol). V okne *Kto je to?* je potom zaškrtnuté *Len zapísať meno*.
- **Viac fotiek publika naraz:** v zozname Kontroly prejdi myšou so stlačeným tlačidlom cez fotky (ako vo Finderi) alebo na ne klikaj so stlačeným ⌘. Dole sa objaví lišta *Vybraté* – tlačidlo **Označiť ako publikum** pri nich ignoruje neznámych ľudí a presunie ich medzi *Publikum*; isto spoznané mená zostanú. Esc výber zruší. Odobratie aj označenie sa v zozname prejaví hneď; zápis do fotiek beží na pozadí a vpravo dole je vidieť jeho priebeh. Ak chceš z Kontroly odobrať úplne všetko, prepni na *Všetky* a klikni na *Odobrať zobrazené z kontroly*.
- **Koľko zostáva:** hore vedľa *Späť na zoznam* je „Na kontrolu zostáva 12 z 40 fotiek“ s ukazovateľom priebehu.
- **Fotka je v poriadku** je vždy hore v pravom stĺpci, na rovnakom mieste, či je na fotke jeden človek alebo päťdesiat.
- **Odobrať z Kontroly:** ✕ na karte → hlavné tlačidlo **Odobrať z Kontroly** fotky len vyradí zo zoznamu – zostanú vo svojom priečinku. Len pre fotky, ktoré naozaj nechceš, je vľavo voľba *Presunúť fotky preč z priečinka…* – presunie originály do *Popisky/Ke smazání* a vždy sa ešte raz opýta. Program sám žiadnu fotku nemaže.
- **Do diagnostiky** (vpravo hore) priloží túto fotku k diagnostike pre vývojára.

**Rýchlo z klávesnice**

| Kláves | Čo urobí |
|---|---|
| Enter | Fotka je v poriadku a otvorí sa ďalšia (v okne „Kto je to?“ vyberie prvý riadok) |
| Esc | Späť na zoznam fotiek (alebo zavrie okno „Kto je to?“) |
| → | Ďalšia fotka |
| ← | Predchádzajúca fotka – aj tá, ktorú si už potvrdil; môžeš ju znova opraviť |

Keď určíš posledného človeka na fotke, fotka **zostane otvorená** – môžeš ešte opraviť iné meno alebo kľúčové slová. Ďalej prejdeš Enterom alebo *Fotka je v poriadku*.

**Čo sa ukladá samo**

- Hneď ako pri tvári vyberieš človeka (aj hráča zo súpisky, ktorý zatiaľ nemá fotku), jeho tvár sa uloží do databázy a program ho nabudúce spozná.
- **Farby mien vo výsledkoch:** zelená = podľa tváre, ručne alebo z popisu; modrá = podľa čísla dresu. Keď fotku schváliš (*Fotka je v poriadku*), tváre spoznané podľa čísla alebo popisu sa uložia k ľuďom do databázy a nabudúce ich program spozná aj podľa tváre.

- **Rovnaké fotky druhýkrát:** pri kópiách fotiek, ktoré už prešli Kontrolou (iná zložka, premenované, export), platia všetky tvoje rozhodnutia. Oprava v Kontrole sa zapíše do všetkých kópií.

---

## 8. Učenie

**Ako sa program učí (2.9.3).** Karta hore v Učení ukazuje, koľko tvárí spozná sám za posledné 4 týždne, koľko sa ich naučil po týždňoch, odkiaľ tváre pozná (tvoje rozhodnutia v Kontrole, sám z veľmi istých zhôd, opravy v Photo Mechanicu, pridané fotky, kolegovia), ako dobre koho pozná a koho sa naučil naposledy. Klikni na tvár a otvorí sa osoba. Percento závisí aj od toho, koho fotíš: pri nových ľuďoch býva nižšie.

Program sa učí sám z každého rozhodnutia v Kontrole. Stránka **Učenie** ti navyše sama ponúkne, čo ďalšie sa môže naučiť – stačí ju prejsť odhora:

1. **Kto je to? – opakujúce sa neznáme tváre.** Program zoskupí tváre, ktoré videl na viacerých fotkách, ale nepozná ich. Napíš meno a klikni *Uložiť* – meno sa doplní do všetkých tých fotiek a nabudúce ho program spozná sám. Nového človeka rovno založí (spýta sa na skupinu). Ak nevieš, klikni *Neviem* a skupina zmizne.
2. **Opravené v Photo Mechanicu.** Ak si po popísaní zmenil mená v PM, klikni *Nájsť opravené fotky* – uvidíš, čo program napísal a čo si opravil. *Naučiť sa z týchto fotiek* si opravy zapamätá.
3. **Ľudia s málo fotkami.** Tých program spozná horšie. Pri každom vidíš klub, číslo, stranu alebo funkciu a kód; zoznam je po stránkach. *Pridať fotky* otvorí osobu – pridaj 3–10 fotiek tváre.
4. **Koho si program pletie (2.9.1).** Z tvojich opráv mien: kto bol s kým zamenený, koľkokrát a ktorá uložená tvár to najskôr spôsobila. Ak na nej nie je správny človek, otvor osobu a tvár zmaž.
5. **Čo sa program naučil sám (2.9.1).** Po popísaní fotiek si program zapamätá nové podoby ľudí, ktorých spoznal bez pochýb (veľká podobnosť s rezervou, alebo sa zhodla tvár aj číslo dresu). Zostávajú len na tomto počítači, kolegom sa neposielajú. Ak niektorá nesedí, klikni na ňu a program ju zabudne; ak meno na fotke opravíš v Kontrole, zmizne sama. Vypnúť ide prepínačom *Učiť sa samo z veľmi istých zhôd*.

Hore vidíš súhrn: koľko ľudí program pozná, koľko tvárí sa naučil, koľko omylov si pamätá a koľko fotiek čaká v Kontrole.

---

## 9. Photo Mechanic (import / export)

- **Šablóna (.XMP):** *Upraviť popis → Uložiť ako šablónu pre PM* vytvorí `export/<popis>.XMP` (načítaš ho v PM cez *Metadata Template → Load*). *Načítať popis z PM* prevezme popis, kľúčové slová a polia z tvojej šablóny alebo popísanej fotky.
- **Code Replacements:** *Databáza → Kluby a tímy → Import z PM / Export pre PM* (napr. `=v17=` → Jan Novák). **Znak kódu** (napr. `/v17/`) nastavíš tamtiež.
  - Text kódu môže byť aj celý, ako ho píšeš do popisov: `V31  brankár Jan Novák z Domácich`. Program si z neho vezme čisté meno (Jan Novák), funkciu (brankár) a celý text si zapamätá. Kódy bez čísla (`VT  tréner …`, `V  hráč bez čísla`) sa načítajú tiež. Klub s rovnakým názvom (aj bez diakritiky) sa spojí s tým, ktorý už máš.
  - Chceš v popise mená presne ako z kódov? V popise zvoľ formát mena **ako kód v Photo Mechanicu** (značka `<pm>`). Značka `<kod>` vypíše samotný kód.
  - V Databáze aj pri výbere osoby v Kontrole môžeš hľadať podľa kódu – napíš `V12`.
- **Mená, ktoré už sú v popise fotky:** keď do popisu v Photo Mechanicu napíšeš meno (napr. kódom), program ho použije – priradí ho neznámej tvári (pri viacerých ľuďoch zľava doprava) a meno v popise nechá. Človeka, ktorého pozná podľa tváre, nepriradí tvári, ktorá mu nie je podobná.
- **Čísla a mená na dresoch:** program číta číslo aj pri detaile, kde je vidieť len tvár, a spozná aj priezvisko na chrbte dresu. Postavu bez tváre (divák za sklom, odraz) už nehlási ako neznámu osobu.

### Súpiska zo zápisu o zápase

Položka **Súpiska zo zápisu** v bočnom paneli. Hodí sa, keď na zápas príde tím, ktorý v databáze ešte nemáš.

1. **Nahraj fotku zápisu** z telefónu (JPEG, HEIC) **alebo PDF** (hokej, futbal…). Program prečíta oba tímy, čísla, mená aj trénerov, dátum, súťaž a miesto.
2. Vyber **šport** (Hokej, Futbal, Volejbal, Para hokej…) – kluby sa k nemu zaradia a popis zápasu bude čakať jeho hráčov. Pri každom tíme nastav **klub v databáze** (ponúkne podobný, ktorý už máš), **písmeno kódu** (keď ho klub už má, použije sa) a **text za menom** (*z Kladna* – po česky program mesto vyskloňuje sám).
3. Medzi tímami prepínaš záložkami nad tabuľkou. V tabuľke môžeš čokoľvek prepísať, riadok vypnúť alebo **⇄** prehodiť meno a priezvisko – pri jednom hráčovi alebo tlačidlom *⇄ Prehodiť všetko* pri celom tíme naraz. *Uložiť a nahrať do databázy* ukáže súhrn, *Späť* hore zavrie súpisku. Rovnaký kód (B12) pri dvoch ľuďoch sa označí červeno a súpiska sa neuloží. Pri každom tíme vidíš, koľko hráčov s číslom a ďalších ľudí program prečítal. Vpravo je pôvodný zápis, pod tabuľkou náhľad kódov v tvare `K12⇥Jan Novák z Kladna` aj so športom. Tlačidlá na uloženie plávajú dole. Popis zápasu sa vytvorí, len keď zaškrtneš *Vytvoriť aj popis zápasu*. **Kontrola podľa zápisu:** nad tabuľkou vidíš, koľko hráčov je v zápise a koľko ich ide na export. Hráč, ktorého číslo sa neprečítalo, sa prečíta ešte raz zo zväčšenej fotky. Keď to nepomôže, zostane v tabuľke oranžovo a bez čísla: doplň ho a hráč sa sám zapne. Program upozorní aj na chýbajúci riadok, zle čitateľné číslo a na rozdiel oproti súpiske klubu v databáze. Je to len rada, uložiť môžeš vždy. Hráči sú zoradení podľa čísel, brankári sú hore. Tlačidlom *Ako v zápise* nad tabuľkou necháš pôvodné poradie.
4. Ulož:
   - *Uložiť súbor pre Photo Mechanic* otvorí okno, v ktorom vyberieš, kam uložiť `.txt` pre Code Replacements (ponúkne sa Plocha). Do priečinka programu sa súbor sám neukladá,
   - *Uložiť a nahrať do databázy* zároveň doplní súpisky a môže rovno **založiť popis zápasu**,
   - *Zrušiť* všetko zahodí bez uloženia.

Dva tímy v jednom zápase musia mať **rôzne písmená** kódu (inak by sa v Photo Mechanicu kódy prepisovali) – program na to upozorní. Rôzne kluby z rôznych zápasov rovnaké písmeno mať môžu, v databáze sa nezmiešajú.

**Prestupy zo zápisu.** Keď je hráč alebo tréner v zápise za iný klub, než v ktorom ho máš v databáze, ukáže sa nad tabuľkou prehľad *Prestupy*: meno, starý a nový klub aj čísla dresov. Kto je zaškrtnutý, prestúpi, keď dáš uložiť a nahrať do databázy. Zostane len v novom klube a zmena sa pošle aj kolegom; hneď potom sa dá všetko *Vrátiť*. Koho odškrtneš, zostane v databáze v pôvodnom klube s pôvodným číslom, v kódoch pre Photo Mechanic k zápasu však bude, a nabudúce ho program vopred nezaškrtne. Nezaškrtnutí sú aj tí, pri ktorých ide asi o omyl: menovec, iný šport, béčko alebo mládež toho istého klubu, zápis starší než 60 dní, neskorší prestup alebo prehodené tímy. Reprezentácia sa za prestup nepočíta. Medzi klubmi rôznych športov sa prestup neponúka: keď je Jan Novák v databáze ako futbalista a v hokejovom zápise je hokejista toho istého mena, futbalista zostane bez zmeny a hokejista sa uloží zvlášť ako „Jan Novák (HC Olomouc)“. V popisku aj v Photo Mechanicu bude len Jan Novák. Keď program šport klubu nepozná, prestup ponúkne nezaškrtnutý.

**Zápis z mobilu.** Zápis stačí odfotiť telefónom. Program na tvojom Macu ho prečíta a súpiska čaká na stránke *Súpiska zo zápisu* v časti **Z mobilu**.

1. **Prepojenie (raz).** Na stránke *Súpiska zo zápisu* klikni hore na *Prepojiť mobil* a namier telefón na QR kód. Stránku si v telefóne pridaj na plochu. Správca s prepojenou správou v mobile nič neprepája, odosielanie nájde priamo tam (*Poslat zápis o utkání*).
2. **Odoslanie.** *Odfotiť zápis* alebo *Vybrať fotku alebo PDF*, prípadne ďalšia strana, a *Odoslať do Macu*. Bez pripojenia zápis počká v telefóne a odošle sa neskôr.
3. **Kontrola.** Buď na Macu (*Otvoriť* v časti Z mobilu), alebo rovno v telefóne v časti *Na kontrolu*: opravíš meno a číslo, odškrtneš, kto tam nemá byť, a *Schváliť a nahrať do databázy*. Uloženie urobí Mac rovnako, ako keby si klikol pri ňom.
4. **História súpisiek** aj s kódmi pre Photo Mechanic je v telefóne tiež, kódy sa dajú skopírovať.

Čítanie aj ukladanie robí Mac, takže na ňom musia Popisky bežať. V telefóne vidíš len svoje súpisky. Zápisy cestujú zašifrované a telefón kolegu nemá prístup k databáze. Ak telefón stratíš, klikni na Macu na *Odpojiť*.

**Správca – zapnutie pre kolegov (raz).** Na GitHube založ nový **súkromný** a prázdny repozitár len pre zápisy (napríklad `popisky-zapisy`) a prístupový kľúč, ktorý smie čítať a zapisovať obsah **len tohto** repozitára. Oboje vlož v *Súpiska zo zápisu → Prepojený mobil*. Program overí, že kľúč databázu neotvorí, a kolegom sa prepojenie ponúkne po synchronizácii.

**Náhľad a história.** Pri kontrole máš vedľa tabuľky náhľad pôvodného zápisu (kliknutím ho zväčšíš). Zápis môžeš na stránku aj len pretiahnuť. Každá uložená súpiska sa zapíše do **Histórie súpisiek** dole na stránke aj s náhľadom, súťažou, kolom a dátumom – *Otvoriť* ju vráti do tabuľky, upravíš ju a uložíš znova. *Zmazať* ju odstráni len z histórie; kódy ani databáza sa nezmenia. História je len u teba a zálohuje sa s databázou.

---

## 10. Zdieľanie s kolegami, záloha

*Databáza → Zdieľanie*

**Čo sa zdieľa:** databáza ľudí – mená, skupina, strana, funkcia, výrezy tvárí, naučené tváre, súpisky. **Nezdieľajú sa** fotky ani ich popisy.

**Automaticky cez súkromný GitHub** (karta Zdieľaná databáza s kolegami):

1. Repozitár je predvyplnený (`kvbgcvh2dt-maker/popisky-databaze`, súkromný).
2. **Moje meno v zdieľaní** – každý kolega iné.
3. **Prístupový kľúč** (`github_pat_…`) ti pošle správca. Ulož a *Overiť spojenie*.

Program sa potom synchronizuje sám: **pri spustení**, **každých 15 minút** stiahne novinky kolegov, tvoje zmeny **nahrá chvíľu po dokončení práce** (najviac raz za 5 minút) a **pri zatvorení** nahrá posledné zmeny. Keď aplikácia nebeží, nesynchronizuje sa – pri ďalšom spustení sa dorovná. Počas synchronizácie sa vľavo dole točí **⟳**; kliknutím ju spustíš hneď.

**Pre celý tím:** zdieľanie je stavané aj pre 10–20 kolegov naraz. Každý zapisuje len do svojej časti; súbežný zápis program spozná a zopakuje. Keď GitHub dočasne obmedzí počet požiadaviek, program chvíľu počká.

Nič sa neprepisuje, databázy sa dopĺňajú. Premenovanie, zlúčenie a mazanie pre všetkých robia **správcovia** (kapitola 11); ostatní posielajú návrhy.

**Pokročilé – osoby, ktoré nechcem zdieľať:** ľudia z tohto zoznamu sa kolegom neodošlú (ani ich premenovanie). Čo kolegovia dostali skôr, u nich zostane.

**Súborom:** *Exportovať databázu* vytvorí `.zip` (e-mail, AirDrop…) – vyberieš skupiny a kluby, alebo jedným klikom **Všetko**; *Vybrať súbor databázy…* ukáže náhľad a *Zlúčiť*.

**Záloha:** *Zálohovať databázu* uloží všetko (tváre, súpisky, naučené, popisy, nastavenia) do `Popisky/Zálohy`; program navyše zálohuje sám raz denne (posledné 3). *Obnoviť zo zálohy…* vráti stav – súčasný sa predtým sám zazálohuje. Zálohu si občas skopíruj na externý disk.

*Ako vytvoriť prístupový kľúč (správca):* GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token. *Repository access:* len `popisky-databaze`; *Permissions → Contents:* **Read and write**.

---

## 11. Správa (správcovia)

Sekcia **Správa** v ľavom paneli (Editácia databázy, Štatistiky) je skrytá – ukáže sa len správcom.

- **Ako sa stať správcom:** *Nastavenia → Moja rola v zdieľanej databáze*. **Hlavný správca** sa raz overí tlačidlom *Som hlavný správca – overiť kľúčom (.pem)* a súborom `Popisky-soukromy-klic.pem` (kľúč sa nikam neukladá ani neodosiela). **Kolega** klikne *Požiadať o správcovstvo* (musí mať nastavené zdieľanie). Žiadosť sa objaví správcom v *Editácii databázy*; keď ju ktorýkoľvek správca schváli, aplikácia kolegovi do minúty ponúkne **reštart** a sekcia Správa sa mu ukáže.
- Kolega **nepotrebuje žiadny ďalší kľúč** – stačí rovnaký prístupový kľúč ku zdieľaniu ako ostatní. Podpisový kľúč správcu si aplikácia vytvorí sama a uloží do Kľúčenky.
- **Odobratie:** v *Editácii databázy → Správcovia* môže ktorýkoľvek správca zástupcu odobrať; hlavného správcu odobrať nejde. Jeho ďalšie opravy potom už nikto neprijme; tie skoršie sa dajú v *Histórii opráv* vrátiť.
- **Opravy správcu** (premenovanie, zlúčenie dvoch osôb, zmazanie osoby alebo jednej tváre) sa **vykonajú u všetkých**. Ostatní posielajú **návrhy na schválenie**.
- **Možné duplicity:** ten istý človek zapísaný rôzne („Andrej Babis“ / „Babiš Andrej“); pri ľuďoch s fotkami program porovná aj tváre.
- **História opráv:** kto, čo a kedy; správca môže opravu vrátiť.
- **Prestupy hráčov:** prestup môže urobiť ktokoľvek a prejaví sa u všetkých. Správcovia ho vidia v *Editácii databázy → Prestupy hráčov*; nové sú zvýraznené, kým nedáš *Beriem na vedomie*. Omyl vrátiš tlačidlom *Vrátiť*.
- **Štatistiky** (2.7.0): *Ako dobre program spoznáva* (fotky bez Kontroly, tváre spoznané samo, omyly, ušetrený čas, graf za 12 týždňov), *Ľudia* (najčastejšie na fotkách, koho program pletie, komu chýbajú fotky – *Doplniť*), *Akcie* a *Tím* (verzia, mini graf, úspešnosť). Počítajú sa len čísla a mená osôb – žiadne fotky ani popisy.
- **Editácia databázy** (2.7.0) má záložky *Úlohy* (návrhy, duplicity, hlásenia, *Kvalita databázy*), *Osoby*, *Kolegovia*, *História* a *Nástroje*. Kvalita databázy nájde podozrivé mená, osoby bez fotky tváre alebo bez skupiny, hráčov bez klubu a rovnaké číslo dvoch hráčov v klube.
- **Zdravie databázy** (2.9.2, hore v *Úlohách*): koľko percent osôb je bez závady a čo opraviť ako prvé. *Opraviť* ťa vezme rovno na miesto. Fotky tvárí sa započítajú, až keď ich preveríš. **Kluby a súpisky** (2.9.2, záložka *Kluby*): kedy sa súpiska naposledy zmenila, koľko hráčov je pripravených (číslo a aspoň 4 fotky tváre), komu čo chýba a kluby, ktoré sú asi v databáze dvakrát pod iným názvom. Nič sa nezlučuje samo.
- **Skryté nálezy, hľadanie a osoby** (2.9.1): čo označíš *Je to v poriadku*, nájdeš v Úlohách pod *Skryté* a *Vrátiť medzi nálezy* to znova ukáže. V **Histórii opráv** sa dá hľadať podľa mena, kolegu aj dátumu. V záložke **Osoby** klik na riadok otvorí osobu na úpravu, ak ju už máš vo svojej databáze.
- **Prečo ho program nespozná? (2.7.9):** v Databáze v úprave osoby – rozbor a rady.
- **Čo sa od správcu rozošle všetkým (2.7.8):** osoby, fotky tvárí, zabudnuté naučené tváre, kluby (premenovanie, zlúčenie, zmazanie, skratka pre PM, šport), skupiny, strany, čísla dresov a prestupy. Kolega, ktorý bol dlho offline, nevráti staré názvy ani zmazané veci.
- **Skratka pre PM** (2.7.7): zmena skratky klubu (napr. L → C) zmení kódy hráčov hneď (C17); do Photo Mechanicu potom nahraj nový *Export pre PM*.
- **Podozrivé fotky tvárí** (2.7.6, Úlohy): *Preveriť fotky tvárí* ukáže fotky bez tváre (zátylok, helma), z boku a fotky nepodobné ostatným fotkám osoby. *Zmazať fotku* ju presunie do koša (zmazanie sa rozošle kolegom), *Je to v poriadku* nález skryje. Nič sa nemaže samo.
- **Osoby v zdieľanej databáze** (v Editácii databázy): všetci ľudia, ktorých kolegovia zdieľajú, kto ich zdieľa a či je osoba aj u teba; s hľadaním a filtrom skupín.

Každá oprava je **digitálne podpísaná** kľúčom správcu – kolega bez práv ju nemôže podvrhnúť, aj keď má prístup ku GitHubu.
- **Nástroje správcu** (*Editácia databázy → Nástroje správcu*, 2.6.0): **Skontrolovať (Doktor)** zdieľanú databázu s nápravou jedným tlačidlom, **stav kolegov**, **príkazy na diaľku**, **vyčistenie naučených tvárí osoby u všetkých**, **vrátenie prestupov od kolegu**, **prepodpísanie zoznamu správcov hlavným kľúčom (.pem)** a **najnižšia verzia programu**. Po aktualizácii raz prepodpíš a spusti *Skontrolovať*.
- **Zlúčenie osôb je nevratné.** Pri žiadosti o správcovstvo porovnaj otlačok kľúča s kolegom.
- **Vrátiť u všetkých (2.9.2)** obnoví pôvodnú hodnotu u teba aj u kolegov: údaje osoby, čísla dresov, zmazanú tvár (kým je v koši), skratku a šport klubu, typ skupiny aj premenovanie. Potvrdzovacie okno ukáže, čo sa vráti. Novšia úprava má prednosť a zostane. Vrátiť sa nedá zlúčenie, zmazanie klubu, skupiny alebo strany a úpravy zo starších verzií, ktoré pôvodnú hodnotu neuložili.

---

<!-- jen-spravci -->
### Správa z mobilu (iPhone)

Prehľad zdieľanej databázy a opravy môžeš robiť aj z iPhonu, bez App Store.

1. *Editácia databázy → Správa z mobilu → Prepojiť mobil* ukáže QR kód.
2. Na iPhone naň namier Fotoaparát, otvor odkaz v Safari a daj *Zdieľať → Pridať na plochu*.
3. Na mobile máš **Prehľad**, **Osoby**, **Kontrolu** (rôzny zápis mena, podobné a prehodené mená, rôzne strany a funkcie u kolegov, chýbajúce funkcie) a **Opravy**.

**Rovnaké nálezy ako na Macu (2.9.2).** Kontrola na mobile preberá *Možné duplicity* a *Kvalitu databázy* priamo z Popiskov na tvojom Macu, aj to, čo máš skryté ako *Je to v poriadku*. *Je to v poriadku*, *Vrátiť medzi nálezy* a *Sú to rôzni ľudia* z mobilu sa pri synchronizácii vykonajú aj na Macu. Hore je vidieť, z kedy nálezy sú; keď Mac dlhšie ako 2 dni nebežal, mobil na to upozorní. Rozdiely medzi kolegami sú zvlášť a do počtu sa nerátajú. Osoby, ktoré nezdieľaš, sa na mobil neposielajú.

**Opravy bez počítača (2.9.2).** Prehľad ukazuje *Zdravie databázy* a ťuknutie ťa vezme k tomu, čo opraviť. Kontrola má štyri časti: *nálezy* (s filtrami ako na Macu, dá sa doplniť klub hráča alebo zmeniť skratku klubu), *kluby* (komu chýba číslo alebo fotka, zmena čísla, premenovanie, možní dvojníci), *fotky tvárí* (podozrivé fotky s náhľadom; preverenie beží na Macu, výsledok príde s ďalšou synchronizáciou) a *zámeny* (koho si program pletie). Keď Mac niečo vykonať nemôže, pri oprave je dôvod. Pridávanie fotiek, obnova zálohy a kľúče zostávajú len na Macu.

**Malé fotky pri osobách (2.9.3).** V Osobách je pri mene malá fotka tváre. Pripraví ju tvoj Mac pri synchronizácii, pri veľkej databáze to môže trvať niekoľko synchronizácií. Kto fotku nemá, má namiesto nej iniciály. Osoby, ktoré nezdieľaš, sa do mobilu nepošlú.

Opravy z mobilu sa odošlú ako návrh. **Popisky na tvojom Macu ich pri synchronizácii samy podpíšu a rozošlú** – kľúč správcu do mobilu nikdy nejde. Pri strate telefónu daj *Odpojiť mobil*.

*Raz na začiatku* musí vlastník repozitára `popisky` na GitHube zapnúť stránky: *Settings → Pages → Build and deployment → Deploy from a branch → main / docs → Save*.

<!-- /jen-spravci -->
---

### Keď niečo nefunguje – nahlásenie problému

*Nastavenia → Nahlásiť problém – diagnostika* (alebo odkaz **Nahlásiť problém** vľavo dole): krátko napíš, čo sa stalo, a klikni **Odoslať správcovi**. Program priloží diagnostiku (bez prístupových kľúčov a tokenov) a sám aj problémové fotky z posledného spracovania (najviac 12, zmenšené), aj po reštarte. Po odoslaní napíše, koľko fotiek priložil. Hlásenie aj s fotkami uvidia aj ostatní kolegovia so zdieľaním. Hlásenie sa pošle cez súkromnú zdieľanú databázu – v aplikácii ho uvidia len správcovia v *Editácii databázy → Hlásenia problémov*, kde si ho stiahnu a označia *Vybavené* (s poznámkou, ako sa to vyriešilo) – hlásenie sa presunie do **Histórie**, v ktorej sa dá hľadať. Bez zdieľania sa diagnostika uloží do Findera – pošli ju e-mailom.

**Stav hlásenia a správy.** Svoje hlásenia nájdeš v *Nastavenia → Moje hlásenia* aj so stavom: **Odoslané → Prijaté → Rieši sa → Opravuje sa → Vyriešené**. Keď správca stav zmení alebo ti napíše, pri *Nastaveniach* sa objaví bodka a upozornenie. *Otvoriť* ukáže celú konverzáciu a môžeš správcovi odpovedať alebo niečo doplniť. Správca v *Editácii databázy → Hlásenia problémov* klikne pri hlásení na *Otvoriť*, vyberie stav a napíše odpoveď; stav *Vyriešené* hlásenie uzavrie a presunie do Histórie aj s konverzáciou. Správy idú cez zdieľanú databázu, takže prídu po najbližšej synchronizácii (zvyčajne do pár minút).

---

## 12. Aktualizácie a modely

Automatické aktualizácie sú predvolene zapnuté; po stiahnutí novej verzie vyskočí okno s novinkami (prejaví sa po reštarte). V Databáze: *Označiť všetko*, lištu bez fotky zavrieš ✕, klik na kartu klubu otvorí jeho súpisku.

*Nastavenia → Aktualizácie*

- Program sám sleduje nové verzie (každých pár hodín, aj keď je zapnutý) a pripraví ich; vymenia sa pri ďalšom spustení, alebo hneď tlačidlom *Reštartovať a dokončiť*.
- Každá aktualizácia je **digitálne podpísaná** a overená kontrolným súčtom, sťahuje sa len cez https.
- **Preskočené verzie nevadia** – každá aktualizácia obsahuje celý program. Po spustení uvidíš **čo je nové** vo všetkých preskočených verziách (história: *Nastavenia → Sprievodca → Čo je nové*).
- Keď nová verzia nenabehne, spúšťač sám vráti predchádzajúcu. Tvoje dáta sa aktualizáciou nikdy nemenia.
- *Modely rozpoznávania:* hore vidno, či sú modely aktuálne a kedy sa to naposledy kontrolovalo; tlačidlom *Skontrolovať nové modely* to overíš hneď. Novšiu verziu stiahnutého modelu nainštaluješ tlačidlom *Aktualizovať*. Nové modely sa ponúkajú s tlačidlom *Stiahnuť a použiť*; samy sa stiahnu len odporúčané. Po prepnutí sa naučené tváre prepočítajú a k starému modelu sa dá kedykoľvek vrátiť. Každý stiahnutý model program najprv overí kontrolným výpočtom.
  - **EdgeFace Base** (od 2.0.9): presnejšie rozpoznávanie tvárí z profilu a z iného uhla – 95 % oproti 88 % (SFace). Potrebuje OpenCV 5. Od 2.7.1 je doporučený – kto si model sám nevybral, tomu sa po aktualizácii sám stiahne a začne používať.
- **Nové modely:** keď vyjde lepší model rozpoznávania, príde s aktualizáciou (podpísaný ako program). Nový model sa najprv len **ponúkne** (Nastavenia → Modely rozpoznávania), aby ho správca vyskúšal na vlastných fotkách. Keď sa osvedčí, vydá sa ako **odporúčaný** – potom ho aplikácia u všetkých stiahne sama.

---

## 13. Nastavenia

- **Moje údaje:** autor, copyright a zdroj (redakcia alebo agentúra) – doplnia sa do každej fotky, ak popis neurčí inak. **Môj predvolený popis** z .XMP.
- **Zápis do fotiek**, **jazyk**, **sprievodca**, **novinky**, **Reštartovať aplikáciu**, **Predvolené nastavenia**.
- **Miesto na disku:** čo koľko zaberá a tlačidlo *Uvoľniť miesto* (zmaže predchádzajúcu verziu programu, dokumentáciu nástrojov a staré logy – nikdy fotky, databázu ani zálohy).
- **Moja rola v zdieľanej databáze** (žiadosť o správcovstvo).
- Pokročilé v `nastaveni.txt`: citlivosť rozpoznávania (`JISTA_SHODA`, `MOZNA_SHODA`), ako dlho držať záznamy (`ZAZNAMY_DNU`) a ďalšie.

---

## 14. Ochrana dát a zabezpečenie

**Tvoje dáta:** odtlačky tvárí sú biometrické údaje. Sú v priečinku `databaze/` (prístupný len tvojmu účtu na Macu) a – ak zapneš zdieľanie – v súkromnom repozitári kolegov. Človeka zmažeš v aplikácii; správca ho zmaže u všetkých.

**Program:**

- Okno komunikuje s programom len vnútri Macu (127.0.0.1) a webové stránky v prehliadači sa k nemu nedostanú: náhodný tajný kľúč pre každé spustenie, kontrola adresy a pôvodu požiadavky, prísna bezpečnostná politika stránky.
- Aktualizácie aj opravy správcov sú digitálne podpísané; všetko zo siete len cez https s overeným certifikátom.
- Balíčky (databáza, zálohy, aktualizácie) sa kontrolujú proti nebezpečným cestám, „zip bombám“ a obrím súborom. Spracujú sa len skutočné JPEG-y.
- Prístupový kľúč ku zdieľaniu aj podpisový kľúč správcu sú v **Kľúčenke macOS**.
- Program nikdy sám nemaže fotky a neotvára programy ani skripty.

**Na čo dať pozor ty:** súkromný kľúč `Popisky-soukromy-klic.pem` a prístupový kľúč ku GitHubu nikdy nezverejňuj; kľúč posielaj len kolegom, ktorým veríš, a keď unikne, zmaž ho na GitHube a vytvor nový. Aplikácia nie je podpísaná u Apple (to vyžaduje platený účet Apple Developer), preto ju odblokuje inštalácia – inštalačku ber len od správcu.

---

## 15. Keď niečo nefunguje

- Najrýchlejšie je *Nastavenia → Nahlásiť problém – diagnostika*.
- Alebo napíš na **info@lukaskabon.cz** (v aplikácii *Nastavenia → O aplikácii → Napísať e-mail*).
- Prilož súbory `.aktualizace/aplikace.log` a `.aktualizace/spoustec.log` z priečinka Popisky (skryté súbory zobrazíš vo Finderi klávesmi ⌘⇧.).
- Často pomôže *Nastavenia → Program → Reštartovať aplikáciu*.
