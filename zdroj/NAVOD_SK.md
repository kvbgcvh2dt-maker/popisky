# Popisky – automatické popisy fotiek s rozpoznávaním osôb

© 2026 Lukáš Kaboň · **info@lukaskabon.cz** – chyby, nápady aj otázky píš sem (v aplikácii: *Nastavenia → O aplikácii → Napísať e-mail*, verzia programu sa do e-mailu doplní sama).

Ďalšie jazyky: `NAVOD.md` (čeština), `NAVOD_EN.md` (English), `NAVOD_HU.md` (magyar).

Program na Macu nájde na fotkách (JPEG) ľudí, spozná ich podľa **tváre** alebo **čísla dresu** a ich mená doplní do pripraveného popisu. Popis, mená (IPTC *Person Shown*), kľúčové slová a ďalšie údaje zapíše priamo do súboru, takže ich hneď uvidí Photo Mechanic.

**Čo zostáva u teba a čo sa zdieľa**

- Rozpoznávanie beží priamo v tvojom Macu. **Fotky ani ich popisy sa nikam neposielajú.**
- Ak zapneš **zdieľanie s kolegami**, do súkromného repozitára na GitHube sa posiela **databáza ľudí**: mená, skupina, strana a funkcia, malé výrezy tvárí, naučené tváre a súpisky klubov. Vďaka tomu kolegovia spoznajú rovnakých ľudí. Vybrané osoby môžeš zo zdieľania vylúčiť (kapitola 10).
- Program sa pripája k internetu ešte kvôli **aktualizáciám** (len sťahuje podpísané balíky z GitHubu).

---

## 1. Inštalácia (raz)

1. Rozbaľ ZIP, napríklad do priečinka Dokumenty. Priečinok `Popisky` potom nepresúvaj (ak áno, spusti inštaláciu znova).
2. Otvor aplikáciu **Terminál** (Spotlight → „Terminál“) a napíš `bash ` (s medzerou na konci).
3. Pretiahni do okna Terminálu súbor **Instalace.command** a stlač Enter.
4. Inštalácia trvá pár minút. Stiahne Python, knižnice a exiftool (overí jeho kontrolný súčet) a vytvorí aplikáciu **Popisky.app**. Na konci sa okno Terminálu samo zatvorí.

Potom Popisky.app spúšťaj dvojklikom (beží bez okna Terminálu) a môžeš si ju pretiahnuť do Docku. Potrebné: macOS 12 alebo novší, internet pri inštalácii. Rýchlejší je Mac s čipom M1 a novším.

Pri prvom spustení sa ukáže **sprievodca** a voliteľná **prehliadka** tlačidiel. Kedykoľvek ich spustíš cez **?** vľavo dole. Sprievodca sa ťa hneď spýta na tvoje údaje.

---

## 2. Okno a ovládanie

- **Okno** sa prvýkrát otvorí na zhruba 90 % obrazovky. Keď ho zväčšíš, zmenšíš alebo posunieš, program si to zapamätá.
- **Boxy** na všetkých stránkach môžeš **zbaliť** (▾ vpravo hore v boxe) alebo **pretiahnuť** inam (úchyt ⋮⋮). Rozloženie sa pamätá.
- **Jazyk** prepneš vľavo dole: **CZ / SK / EN / HU**.
- **Vzhľad** – svetlý ☀, podľa systému ◐ alebo tmavý ☾ – prepneš vľavo dole pod jazykom.
- Vľavo dole vidíš stav programu a **☁️ Synchronizované …** (keď máš zapnuté zdieľanie – kliknutím synchronizuješ hneď).
- *Nastavenia → Program*: **Reštartovať aplikáciu** a **Predvolené nastavenia** (vrátia prahy rozpoznávania, zobrazenie, veľkosť okna a rozloženie boxov; tvoje údaje, databáza, popisy a zdieľanie zostanú).

---

## 3. Priečinky

```
Popisky/
├── Popisky.app          ← aplikácia (vznikne inštaláciou)
├── akce/                ← uložené popisy (text, formát mien, tímy, údaje do fotky)
├── databaze/
│   ├── tvare/           ← referenčné fotky ľudí (Skupina/Meno/fotky.jpg)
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

**Kam sa zapisuje:** predvolene program zapisuje **priamo do tvojich JPEG-ov**, rovnako ako Photo Mechanic – nevznikajú kópie. Menia sa len metadáta, nie obraz. Keď prepínač *Zapisovať priamo do fotiek* vypneš, popísané kópie vzniknú v `hotovo/<názov popisu>/`.

---

## 4. Databáza: ľudia, kluby, skupiny a strany

Sekcia **Databáza** má záložky:

- **Osoby:** *+ Pridať osobu* (meno, skupina, klub a číslo dresu, strana, funkcia a 3–10 fotiek tváre). Kliknutím na riadok osobu upravíš – premenovanie, iná skupina aj **prestup do iného klubu**. Viac ľudí naraz upravíš alebo zmažeš cez zaškrtnutie. Keď zakladáš novú osobu a podobná už existuje (bez diakritiky, obrátene, s preklepom), program sa spýta **„Podobná osoba už je v databáze“**. Nad tabuľkou je **počet osôb** (moje / od kolegov) a filter **Moje / Od kolegov**. Kliknutím na stĺpec radíš; stĺpec **Veľkosť** ukazuje miesto na disku. *Upraviť vybrané* pri jednej osobe otvorí jej údaje, pri viacerých predvyplní spoločné hodnoty.
- **Fotka s viacerými ľuďmi:** keď program na pridanej fotke nájde viac tvárí, ukáže ich vedľa seba a ty klikneš na tú správnu. Ostatné tváre sa z kópie v databáze vyrežú a zakryjú. Pri uložených fotkách s viacerými tvárami je žltý štítok **2× tvár**. Po výbere program ponúkne aj **ostatné tváre z fotky** – napíš meno a založí sa ďalšia osoba.
- **Kluby:** vytvoriť, premenovať, zmazať, súpiska hráčov, import a export code replacements pre Photo Mechanic (kapitola 9).
- **Kódy z Photo Mechanicu** môžu obsahovať celý text (`V31  brankár Jan Novák`) – program si vezme čisté meno a funkciu; načítajú sa aj kódy bez čísla (tréneri). Formát mena **ako kód v Photo Mechanicu** (`<pm>`). Hľadanie podľa kódu (`V12`). Mená, ktoré už sú v popise fotky, sa použijú pre neznáme tváre. V Kontrole tlačidlo **🩺 Do diagnostiky** priloží fotku k diagnostike.
- **Zlúčiť:** kluby, skupiny aj strany majú tlačidlo *Zlúčiť*. Názvy líšiace sa len veľkosťou písmen/diakritikou sa zlúčia samy; kluby s väčšinou rovnakých hráčov program ponúkne zlúčiť.
- **Kontrola:** kliknutím kamkoľvek do fotky pridáš človeka bez tváre; *Enter* = fotka v poriadku a ďalšia, *Esc* = späť; *Ignorovať všetkých* pre publikum.
- **Súpiska zo zápisu** (bočný panel): nahraj fotku alebo PDF zápisu; program pripraví kódy pre Photo Mechanic a môže doplniť súpisky aj popis zápasu. Obľúbené popisy (☆), náhľady fotiek navrhnutej osoby, čísla za menami.
- **Skupiny:** štandardne Politici, Hokej, Futbal a Reportáž (ako vzory popisov); ďalšie si môžeš pridať.
- **Strany:** vzniknú samy, keď stranu napíšeš pri osobe; dajú sa premenovať u všetkých naraz.
- **Zdieľanie:** zdieľanie s kolegami, záloha, export a import (kapitola 10).

Mená sa ukladajú v tvare **Meno Priezvisko** („NOVÁK Jan“ sa prepíše na „Jan Novák“). Zmazané veci sa presúvajú do `databaze/kos`, odkiaľ sa dajú vrátiť. Dole je veľkosť databázy, *Zmenšiť databázu* a *Vysypať kôš*.

---

### Jazyk programu a jazyk popisov

Sú to dve rôzne nastavenia. **Jazyk programu** prepneš vľavo dole (CZ / SK / EN / HU), **jazyk popisov** je v *Nastavenia → Moje údaje*. Funkcie osôb sú v spoločnej databáze pre každý jazyk zvlášť. Do popisu sa vezme funkcia v jazyku popisu; keď chýba, nedá sa tam nič a fotka sa označí na kontrolu. Iný jazyk sa nikdy nepoužije. V úprave osoby je časť **Funkcia v ďalších jazykoch a podoba mena**.

---

## 5. Upraviť popis

V bočnom paneli **Upraviť popis** (alebo na stránke *Popísať fotky* tlačidlo *Upraviť* / *+ Nový popis*).

**Text popisu** napíš ako obvykle a vlož značky:

- `<JMENA>` – mená zľava doprava, napr. „(zľava) Jan Novák (ANO) a Eva Malá (ODS)“,
- `<DATUM>` – dátum vzniku fotky slovami („8. decembra 2026“), pri viacdňovej akcii pri každej fotke ten správny,
- `<MESTO>` – mesto z údajov do fotky.

Príklad: `Modernizácia areálu Tatra Trucks, <DATUM>, <MESTO>. [[Na snímke <JMENA>.]]` Text v `[[ ]]` sa vynechá, keď na fotke program nikoho nespozná.

**Headline (titulok):** pole hore nad textom popisu; môže obsahovať aj značky. Text popisu je pole **Description / Caption**.

**Štýl značiek** zvolíš vpravo hore v editore: `<JMENA>`, `%JMENA%`, `#JMENA#` alebo **Vlastné…** – vyberieš si znak pred a za (napr. `$JMENA$`). Program rozumie všetkým štýlom. (Zložené zátvorky `{ }` nepoužívaj – tie používa Photo Mechanic.)

**Mená:**

- **Formát mena:** len meno; Jan Novák (strana); Jan Novák (funkcia / klub); Jan Novák (klub); funkcia Jan Novák; Jan Novák (klub, č. 17); **Jan Novák z HC Vítkovice Ridera**; alebo **Vlastný** – napíšeš si sám, napr. `primátor <jmeno> (<strana>)`. Použiť sa dá `<jmeno>`, `<funkce>`, `<klub>`, `<strana>`, `<cislo>`. Prázdny údaj sa vynechá aj so spojkou pred ním.
- **„(zľava)“ a spojka „a“** – ako má začínať a spájať zoznam mien.
- **Koho program čaká:** skupiny (Politici, Hokej…) alebo všetci. Tváre sa však porovnávajú so **všetkými** ľuďmi v databáze: ľudí zo skupín popisu zapíše pri bežnej zhode, ostatných (napr. politika na futbale) len pri veľmi istej zhode, inak ich ponúkne v Kontrole.
- **Prepísať existujúci popis:** text z fotoaparátu alebo starý popis sa nahradí; popis z Photo Mechanicu so značkou `<JMENA>` sa len doplní.

**Čísla dresov (šport):** prepínač v karte Tímy a čísla dresov. Pri hokeji, futbale a ďalších športoch ho zapni a pridaj oba tímy; pri politike a reportáži ho nechaj vypnutý. Farba dresu rozhoduje, keď rovnaké číslo majú oba tímy: vyber ju zo zoznamu, klikni na **krúžok**, naber ju **💧 kvapkadlom**, alebo nechaj **Automaticky**.

**Údaje do fotky** (ako v Photo Mechanicu): mesto, kraj, krajina, zdroj, autor, copyright, naliehavosť, **kľúčové slová** a **Special Instructions** (pokyny pre redakciu). Prázdne polia zostanú vo fotke bez zmeny. Prázdny autor, copyright a zdroj sa doplnia z *Moje údaje*.

**Agentúrne polia** (AP, EPA…) sú v Údajoch do fotky stále: Pozícia autora, Credit, Autor popisu (Caption Writer), Title, Job ID, Kategória, Doplnkové kategórie a Kód krajiny. Jedinečné ID fotky sa zo šablón nepreberajú. Štýl dátumu **English AP** = „Thursday, Dec. 10, 2026“.

**Ďalšie polia:** ak v Photo Mechanicu používaš ďalšie kolónky (Headline, Sublocation, Job ID, Credit…), pridáš ich tlačidlom *+ Pridať pole*. Keď načítaš šablónu .XMP kolegu (*Načítať popis z PM*), jeho ďalšie polia sa doplnia samy. Zapisovať sa dajú len textové polia IPTC/XMP.

**Jazyk dátumu:** vpravo hore v editore. Predvolený je jazyk aplikácie.

**Vzory:** Politika, Hokej, Futbal a **Reportáž** (všetko ostatné – len meno alebo „Jan Novák z klubu“). Vzor si otvor, uprav a ulož pod novým názvom. Vzory sú v jazyku aplikácie – po prepnutí jazyka sa nezmenené vzory vymenia za vzory v novom jazyku.

**Obľúbené hodnoty:** pri poliach Mesto, Kraj, Krajina a Zdroj klikni na ☆ – hodnota sa ponúkne ako prvá. Po výbere známeho mesta sa doplní kraj a krajina. Nový popis prevezme kraj, krajinu a zdroj z obľúbených alebo z posledného popisu.

**Rozpracovaný popis:** editor si pamätá, čo píšeš – aj keď aplikáciu zatvoríš. *Zahodiť zmeny* vráti uložený stav.

**Môj predvolený popis** (*Nastavenia → Moje údaje*): nahraj svoju šablónu z Photo Mechanicu (.XMP) a každý nový popis sa predvyplní podľa tvojho zvyku.

---

## 6. Popísať fotky

1. Vyber **Popis** a **Fotky** – klikni na cestu k priečinku (alebo *Vybrať priečinok…*). Fotky doň daj napríklad exportom z Lightroomu.
2. **Krok 1 · Načítať a rozpoznať:** program načíta fotky z vybraného priečinka a ukáže, kto je na nich. **Do fotiek zatiaľ nič nezapíše** (karty majú štítok NEZAPÍSANÉ).
3. Prípadne oprav v **Kontrole** (kapitola 7).
4. **Krok 2 · Zapísať popisy do fotiek:** zapíše popis, mená a údaje – aj s tvojimi opravami. Krok 1 môžeš vynechať a kliknúť rovno sem.

Pod výsledkami je panel **čo ďalej**: *Skontrolovať*, *Zapísať popisy*, *🔎 Znovu rozpoznať* (keď si medzitým pridal ľudí), *↻ Obnoviť*.

**Sledovať priečinok:** keď je zapnuté a aplikácia beží, každá nová fotka, ktorú do priečinka uložíš (napr. priebežný export z Lightroomu počas dlhšej akcie), sa za pár sekúnd **sama rozpozná a popíše** – bez tvojho zásahu. Neisté fotky dostanú štítok KONTROLA.

**Popísať aj fotky, ktoré už program raz popísal:** normálne ich preskočí; zapni, keď chceš popisy vytvoriť znova (napr. po pridaní ľudí).

Ako program rozhoduje: istá tvár → meno sa zapíše; číslo dresu na súpiske s jasným tímom → zapíše sa; neistá tvár → nezapíše sa a fotka dostane **KONTROLA**; tvár a číslo si odporujú → vyhrá tvár a fotka dostane KONTROLA. Mená sa radia zľava doprava, ľudia v pozadí sa ignorujú. Dôvody sú aj v `hotovo/<popis>/_prehled.csv`.

---

## 7. Kontrola

Fotky, pri ktorých si program nebol istý (červená bodka pri **Kontrole**):

1. Klikni na fotku – uvidíš rámčeky okolo tvárí (zelený = spoznaný, oranžový = rozhodni, čiarkovaný = pozadie).
2. **Klikni na tvár** → „Kto je to?“: *Áno, je to …*, *Nájsť v databáze* (funguje aj bez diakritiky), *Nový človek*, *Ignorovať*, *Odobrať meno*.
3. Fotka sa **hneď opraví** (pri načítaných fotkách sa opraví náhľad a zapíše sa v kroku 2) a program si tvár zapamätá.
4. **Raz určíš, všade sa opraví:** program toho človeka hneď hľadá aj na ostatných fotkách na kontrolu. Ručne tlačidlom *🔎 Znovu rozpoznať fotky na kontrolu*.
5. **Nepotrebné fotky:** ✕ na karte → *Presunúť do „Ke smazání“* (zmažeš ich sám) alebo *Len odobrať zo zoznamu*. Program sám žiadnu fotku nemaže.

---

## 8. Učenie

Program sa učí sám z každého rozhodnutia v Kontrole. Stránka **Učenie** ti navyše sama ponúkne, čo ďalšie sa môže naučiť – stačí ju prejsť odhora:

1. **Kto je to? – opakujúce sa neznáme tváre.** Program zoskupí tváre, ktoré videl na viacerých fotkách, ale nepozná ich. Napíš meno a klikni *Uložiť* – meno sa doplní do všetkých tých fotiek a nabudúce ho program spozná sám. Nového človeka rovno založí. Ak nevieš, klikni *Neviem*.
2. **Opravené v Photo Mechanicu.** Ak si po popísaní zmenil mená v PM, klikni *Nájsť opravené fotky* a potom *Naučiť sa z týchto fotiek*.
3. **Ľudia s málo fotkami.** *Pridať fotky* otvorí osobu – pridaj 3–10 fotiek tváre.

Hore vidíš súhrn: koľko ľudí program pozná, koľko tvárí sa naučil, koľko omylov si pamätá a koľko fotiek čaká v Kontrole.

---

## 9. Photo Mechanic (import / export)

- **Šablóna (.XMP):** *Upraviť popis → Uložiť ako šablónu pre PM* vytvorí `export/<popis>.XMP` (načítaš ho v PM cez *Metadata Template → Load*). *Načítať popis z PM* prevezme popis, kľúčové slová a polia z tvojej šablóny alebo popísanej fotky.
- **Code Replacements:** *Databáza → Kluby → Import z PM / Export pre PM* (napr. `=v17=` → Jan Novák). **Znak kódu** (napr. `/v17/`) nastavíš tamtiež.

---

## 10. Zdieľanie s kolegami, záloha

*Databáza → Zdieľanie*

**Čo sa zdieľa:** databáza ľudí – mená, skupina, strana, funkcia, výrezy tvárí, naučené tváre, súpisky. **Nezdieľajú sa** fotky ani ich popisy.

**Automaticky cez súkromný GitHub** (karta Zdieľaná databáza s kolegami):

1. Repozitár je predvyplnený (`kvbgcvh2dt-maker/popisky-databaze`, súkromný).
2. **Moje meno v zdieľaní** – každý kolega iné.
3. **Prístupový kľúč** (`github_pat_…`) ti pošle správca. Ulož a *Overiť spojenie*.

Program sa potom synchronizuje sám: **pri spustení**, **každých 15 minút** stiahne novinky kolegov, **do minúty po tvojej zmene** ju nahrá a **pri zatvorení** nahrá posledné zmeny. Keď aplikácia nebeží, nesynchronizuje sa – pri ďalšom spustení sa dorovná. Hneď to spustíš kliknutím na **☁️** vľavo dole.

Nič sa neprepisuje, databázy sa dopĺňajú. Premenovanie, zlúčenie a mazanie pre všetkých robia **správcovia** (kapitola 11); ostatní posielajú návrhy.

**Pokročilé – osoby, ktoré nechcem zdieľať:** ľudia z tohto zoznamu sa kolegom neodošlú (ani ich premenovanie). Čo kolegovia dostali skôr, u nich zostane.

**Súborom:** *Exportovať databázu* vytvorí `.zip` – vyberieš skupiny a kluby, alebo jedným klikom **Všetko**; *Vybrať súbor databázy…* ukáže náhľad a *Zlúčiť*.

**Záloha:** *Zálohovať databázu* uloží všetko (tváre, súpisky, naučené, popisy, nastavenia) do `Popisky/Zálohy`; program navyše zálohuje sám raz denne (posledné 3). *Obnoviť zo zálohy…* vráti stav – súčasný sa predtým sám zazálohuje. Zálohu si občas skopíruj na externý disk.

*Ako vytvoriť prístupový kľúč (správca):* GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token (priamo: github.com/settings/personal-access-tokens/new). *Repository access:* len `popisky-databaze`; *Permissions → Contents:* **Read and write**.

---

## 11. Správa (správcovia)

Sekcia **Správa** v ľavom paneli (Editácia databázy, Štatistiky) je skrytá – ukáže sa len správcom.

- **Ako sa stať správcom:** *Nastavenia → Moja rola v zdieľanej databáze*. **Hlavný správca** sa raz overí kľúčom `Popisky-soukromy-klic.pem`. **Kolega** klikne *Požiadať o správcovstvo* (musí mať nastavené zdieľanie). Keď žiadosť ktorýkoľvek správca schváli, aplikácia kolegovi do minúty ponúkne **reštart** a sekcia Správa sa mu ukáže.
- Kolega **nepotrebuje žiadny ďalší kľúč** – stačí rovnaký prístupový kľúč ako ostatní. Podpisový kľúč správcu si aplikácia vytvorí sama.
- **Odobratie:** v *Editácii databázy → Správcovia* môže ktorýkoľvek správca zástupcu odobrať; hlavného správcu odobrať nejde. Jeho ďalšie opravy už nikto neprijme; skoršie sa dajú vrátiť v *Histórii opráv*.
- **Opravy správcu** sa **vykonajú u všetkých**, ostatní posielajú **návrhy**. **Možné duplicity**, **História opráv**.
- **Štatistiky:** hore aktuálny stav – osoby v zdieľanej databáze aj u teba, kolegovia (a kto má staršiu verziu), fotky na kontrolu, veľkosť na GitHube, posledná synchronizácia. Nižšie využitie za obdobie, graf, skupiny a tabuľka kolegov. Hneď sa ukáže posledný známy stav.
- **Osoby v zdieľanej databáze** (v Editácii databázy): všetci ľudia, ktorých kolegovia zdieľajú, kto a koľko fotiek.

Každá oprava je **digitálne podpísaná** kľúčom správcu.

---

<!-- jen-spravci -->
### Správa z mobilu (iPhone)

*Editácia databázy → Správa z mobilu → Prepojiť mobil* ukáže QR kód. Na iPhone ho naskenuj Fotoaparátom, otvor v Safari a daj *Zdieľať → Pridať na plochu*. Opravy z mobilu sa odošlú ako návrh – Popisky na Macu správcu ich pri synchronizácii samy podpíšu a rozošlú. Kľúč správcu do mobilu nikdy nejde.

<!-- /jen-spravci -->
---

### Keď niečo nefunguje – diagnostika

*Nastavenia → Diagnostika pre podporu → Vytvoriť diagnostiku* vytvorí súbor `Popisky-diagnostika-….zip` – pošli ho vývojárovi. Prístupové kľúče v ňom nie sú.

---

## 12. Aktualizácie a modely

*Nastavenia → Aktualizácie*

- Program sám sleduje nové verzie (každých pár hodín, aj počas behu) a pripraví ich; vymenia sa pri ďalšom spustení, alebo hneď tlačidlom *Reštartovať a dokončiť*.
- Každá aktualizácia je **digitálne podpísaná** a overená kontrolným súčtom, sťahuje sa len cez https.
- **Preskočené verzie nevadia** – každá aktualizácia obsahuje celý program. Po spustení uvidíš **čo je nové** vo všetkých preskočených verziách (história: *Nastavenia → Sprievodca → Čo je nové*).
- Keď nová verzia nenabehne, spúšťač sám vráti predchádzajúcu. Tvoje dáta sa aktualizáciou nikdy nemenia.
- *Modely rozpoznávania:* výmena modelu tvárí – program všetko sám prepočíta a k starému modelu sa dá vrátiť.
- **Nové modely:** keď vyjde lepší model rozpoznávania, pribalím ho k aktualizácii (podpísaný). Aplikácia ho u všetkých stiahne sama a dozvieš sa o ňom v okne *Čo je nové*.

---

## 13. Nastavenia

- **Moje údaje:** autor, copyright a zdroj (redakcia alebo agentúra) – doplnia sa do každej fotky, ak popis neurčí inak. **Môj predvolený popis** z .XMP.
- **Zápis do fotiek**, **jazyk**, **sprievodca**, **novinky**, **Reštartovať aplikáciu**, **Predvolené nastavenia**.
- **Miesto na disku:** čo koľko zaberá a *Uvoľniť miesto* (zmaže predchádzajúcu verziu programu, dokumentáciu nástrojov a staré logy – nikdy fotky, databázu ani zálohy). Väčšinu veľkosti tvorí Python s knižnicami (~150 MB) a modely (~40 MB).
- **Moja rola v zdieľanej databáze** (žiadosť o správcovstvo).
- Pokročilé v `nastaveni.txt`: citlivosť rozpoznávania (`JISTA_SHODA`, `MOZNA_SHODA`), ako dlho držať záznamy (`ZAZNAMY_DNU`) a ďalšie.

---

## 14. Ochrana dát a zabezpečenie

**Tvoje dáta:** odtlačky tvárí sú biometrické údaje. Sú v priečinku `databaze/` (prístupnom len tvojmu účtu na Macu) a – ak zapneš zdieľanie – v súkromnom repozitári kolegov. Človeka zmažeš v aplikácii; správca ho zmaže u všetkých.

**Program:**

- Okno komunikuje s programom len vnútri Macu (127.0.0.1) a webové stránky v prehliadači sa k nemu nedostanú: náhodný tajný kľúč pre každé spustenie, kontrola adresy a pôvodu požiadavky, prísna bezpečnostná politika stránky. Všetky rozhrania sú otestované škodlivými dátami.
- Aktualizácie aj opravy správcov sú digitálne podpísané; všetko zo siete len cez https s overeným certifikátom.
- Balíky (databáza, zálohy, aktualizácie) sa kontrolujú proti nebezpečným cestám, „zip bombám“ a obrovským súborom. Spracujú sa len skutočné JPEG-y (nie odkazy na iné súbory).
- Prístupový kľúč k zdieľaniu aj podpisový kľúč správcu sú v **Kľúčenke macOS**.
- Program nikdy sám nemaže fotky a neotvára programy ani skripty.

**Na čo dať pozor ty:** súkromný kľúč `Popisky-soukromy-klic.pem` a prístupový kľúč ku GitHubu nikdy nezverejňuj; kľúč posielaj len kolegom, ktorým veríš, a keď unikne, zmaž ho na GitHube a vytvor nový. Aplikácia nie je podpísaná u Apple (to vyžaduje platený účet Apple Developer), preto ju odblokuje inštalácia – inštalačku ber len od správcu.

---

## 15. Keď niečo nefunguje

- Napíš na **info@lukaskabon.cz** (v aplikácii *Nastavenia → O aplikácii → Napísať e-mail*).
- Prilož súbory `.aktualizace/aplikace.log` a `.aktualizace/spoustec.log` z priečinka Popisky (skryté súbory zobrazíš vo Finderi klávesmi ⌘⇧.).
- Často pomôže *Nastavenia → Program → Reštartovať aplikáciu*.
