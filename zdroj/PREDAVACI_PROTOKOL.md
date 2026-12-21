# Popisky – předávací protokol (stav 21. 12. 2026, verze 2.5.4)

Pro Clauda nebo jiného vývojáře, který na projekt navazuje. **Nejdřív přečti tento soubor, pak `VYVOJ.md` (architektura, testy, vydání) a `program/novinky.json` (historie změn).**

## Jak navázat

1. Do konverzace přilož **„Popisky 2.5.4 - pro vyvojare.zip“** (nebo napiš „naklonuj kvbgcvh2dt-maker/popisky a přečti zdroj/PREDAVACI_PROTOKOL.md“).
2. Na vydání aktualizace přilož i **`Popisky-soukromy-klic.pem`** (Lukáš ho má zvlášť; nikdy do repozitáře, nikdy kolegům).
3. Rozbal, testy spusť podle `VYVOJ.md`. Ze zipu: `Popisky/` = program, `testy/` = testy, `testdata/` = testovací fotky (do `/home/claude/testdata`), `skripty/` = pomocné skripty.
   Testy počítají s cestami `/home/claude/Popisky`, `/home/claude/testy`, `/home/claude/testdata`.

## Kdo a k čemu

- **Lukáš Kaboň** (fotograf Deníku, Ostrava), info@lukaskabon.cz. Píše česky, chce odpovědi česky, stručně, s jasným výsledkem.
- Program používá on a pár kolegů fotografů; jsou Češi, někteří posílají anglicky (AP, EPA), jiní slovensky, jeden kolega je z Maďarska.
- GitHub: `kvbgcvh2dt-maker`. Veřejný repozitář `popisky` (aktualizace + `zdroj/`), soukromý `popisky-databaze` (sdílené tváře).
- Lukáš je hlavní správce databáze; zástupci správců se přidávají v aplikaci (podepsaný `spravci.json`).

## Zásady, které Lukáš chce (dodržovat)

- Program univerzální pro celý tým: žádná jména kolegů, redakce ani jejich zkratky ve vzorech, ukázkách a testech ve veřejném repozitáři. V ukázkách používat jeho iniciály **LK** (např. Caption Writer „LK“, Job ID „LK103“).
- Testovací data od kolegů anonymizovat (`testy/data_xmp`: „Jan Fotograf“, „Petr Fotograf“, falešná ID).
- Fotky program nikdy nemaže; v databázi žádné originální fotky (jen malé výřezy tváří).
- Sdílená databáze jen v soukromém repozitáři; aktualizace jen podepsané (Ed25519) a přes https.
- Jazyk programu a jazyk popisků jsou nezávislé; funkce osob po jazycích se nesmí míchat; chybějící funkce = nic do popisku + KONTROLA.
- Informace pro správce nepatří ostatním: v `novinky.json` je dávej do pole `spravci` (ne do `poznamky`), v návodu mezi `<!-- jen-spravci -->` a `<!-- /jen-spravci -->` – server je ostatním vůbec nepošle (1.8.1).
- Vydávat po malých verzích, vždy: novinky cs/en/sk/hu, návody NAVOD*.md (+ kopie do `program/navod/`), plné testy, podpis, ověření manifestu a sha256 na GitHubu.

## Průběh vývoje (zkráceně)

1.0–1.5: rozpoznávání tváří a čísel dresů, Kontrola, Učení, sdílení přes GitHub, správci a podepsané opravy, Upravit popisek, PM šablony.
1.6.x: vzhled (světlý/tmavý), Správa + Statistiky, univerzální vzory, oblíbené hodnoty, rozpracovaný popisek, vlastní značky, jednorázové okno Moje údaje, přehled osob ze sdílené databáze, výkon, čas synchronizace.
1.6.4: agenturní pole (AP/EPA): Pozice autora, Credit, Caption Writer, Title, Job ID, kategorie, kód země; styl data AP „Thursday, Dec. 10, 2026“; jedinečná ID fotky se ze šablon nepřebírají.
1.7.0: jazyk popisků zvlášť (Nastavení → Moje údaje), funkce a jména osob po jazycích v `osoba.txt`, odhad jazyka starých funkcí, slučování po jazycích, filtr „Chybí funkce“, hromadný přesun jazyka, jednorázový dotaz na jazyk.
1.7.1: ukázky polí s iniciálami LK. 1.7.2: tabulka osob s vlastním rolováním, pevnou hlavičkou, po 200 řádcích, rychlé zaškrtávání.
1.7.3: referenční fotka s víc obličeji – výběr obličeje (sprava.tvare_na_fotce, vyber_tvar, pridej_fotku(box=…)); ostatní obličeje se vyříznou a zakryjí; fotky s víc obličeji se nezmenšují (kompakt.zmensi).
1.7.4: po výběru obličeje nabídka ostatních obličejů z fotky – založení dalších osob nebo přidání fotky existujícím (jen UI, editOsoba → dalsiOsoby).
1.8.0: správa z mobilu – stránka `mobil_sprava/` (v repozitáři popisky jako docs/sprava/ na GitHub Pages), modul `mobil.py` (párovací klíč v Klíčence, QR kód, HMAC návrhů), automatické schválení návrhů z mobilu v `_sprava_faze`, nový typ opravy `upravit` (strana, skupina, funkce), info.json kolegů obsahuje i stranu/funkce/klub (INFO_FORMAT 2).
1.8.1: informace pro správce jen správcům. 1.8.2: oprava pádu Apple Vision na macOS 27.3, detekce tváří ve více měřítkách, Diagnostika pro podporu.
1.8.3: kódy z PM (funkce, přípona, trenéři), jména z popisku, příjmení na dresu, oprava starých soupisek.

## Otevřené nápady (nezačato, čeká na Lukášovo rozhodnutí)

- **Šíření přejmenování / smazání klubů a skupin jako celku** (strany a funkce osob už jdou opravit pro všechny typem `upravit`, i z mobilu) (přes podepsané opravy jako u osob). Dnes se šíří jen osoby; kluby/skupiny/strany se jen doplňují (nic se nepřepisuje). Nabídnuto 14. 12. 2026, bez odpovědi.
- **Vlastní aplikace pro iPhone** (jen pro Lukáše): vybrat fotky z Fotek/Souborů, upravit VŠECHNA IPTC/XMP pole (jako PM, stejná pole jako v Popiscích), uložit do fotky bez přepočtu obrazu, odeslat na FTP do práce (fronta, opakování). BEZ rozpoznávání tváří, BEZ šablon se značkami, BEZ ořezu/otočení. Fotky do telefonu stahuje jinou aplikací (NX MobileAir nechce kvůli kabelu). Swift/SwiftUI, ImageIO (CGImageDestinationCopyImageSource), FTP knihovna; Lukáš sestaví v Xcode na Macu, nejdřív bez placeného Apple Developer účtu (7denní podpis). Odhad: příprava 1–2 h, první verze 2–4 h, ladění 1–2 sezení. Před začátkem zjistit typ FTP (FTP/FTPS/SFTP) a údaje.

## Diagnostika a známé potíže (1.8.2)

- Když Lukáš hlásí chybu, požádej o **diagnostiku**: *Nastavení → Diagnostika pro podporu* (modul `diagnostika.py`, zip s `system.json`, `denik.log` s tracebacky, `posledni_beh.json`, volitelně `fotky/` + `rozbor.json` s výstupem detektoru pro každé měřítko).
- Deník chyb: `.aktualizace/denik.log` (rotace 2 MB). Zapisuje se každá chyba fotky, serveru i Apple Vision.
- Apple Vision (`dresy.py`) se mezi verzemi macOS mění – na macOS 27.3 hlásil „NSInvalidArgumentException – key does not exist“. Volání jsou obalená (`_jiste`, `_proved`), zkouší 3 způsoby předání obrázku a po 3 selháních se čtení čísel do konce běhu vypne; fotka se nikdy nesmí zastavit kvůli OCR.
- Detekce tváří (`tvare.py`): YuNet najde tváře jen asi do 300 px → hledá se ve více měřítkách (2000/960/480 px), kandidáti se kontrolují tvarem (body obličeje) a překrývající se nálezy se slučují (ucho vedle obličeje). Výstup pro rozbor: `TvarovyModel.diagnostika(img)`.

## Kódy z Photo Mechanicu a jména z popisku (1.8.3)

- `kody.py`: import Code Replacements rozebere text („brankář X Y z Domácích“ → jméno, funkce, přípona); kódy bez čísla (VT, VAP, „V“) patří k předponě s čísly. Uloženo v `soupisky/.kody.json` `{klub: {pripona, osoby:[{kod,cislo,jmeno,post,pm}]}}`; `Databaze.nacti` z toho nastaví `Osoba.kod`, `Osoba.pm` a vytvoří i lidi bez čísla. Kluby se porovnávají `klic_nazvu` (bez diakritiky/velikosti).
- `oprav_soupisky()` běží jednou při startu (značka `soupisky/.oprava-1.8.3`): čistí jména z importu ≤ 1.8.2 a slučuje duplicitní kluby (+ TYMY v akcích, zkratky, barvy).
- Formát jména `{pm}` (text z PM, jen když jazyk textu = jazyk popisku) a `{kod}`.
- `Popisovac.z_popisku`: jména/kódy v původním popisku (`najdi_v_textu`) přiřadí neznámým tvářím (stejný počet → zleva doprava; známou tvář jen při podobnosti ≥ MOZNA_SHODA); nepřiřazení lidé z akce zůstanou v popisku (`z_popisku` v záznamu).
- Dresy: `rozpoznej_dres` – OCR i u samotné tváře (oblast pod ní), příjmení ze zad (`_prijmeni_tymu`), tým vyloučením barvy; postava bez tváře bez čísla/jména není hlavní osoba. Surové texty OCR v záznamu (`t`).
- Diagnostika: `zaznamy.json` (bez otisků), fotky ke kontrole + označené v Kontrole (`/api/diag_fotka`, max 12, 2400 px), OCR texty postav v `rozbor.json`.

## Slučování (1.8.4)

- `sprava.sluc_kluby(zdroj, cil)`: soupisky (cíl vyhrává na stejném čísle, vytlačený hráč zůstane v `.kody.json` bez čísla), zkratky, kódy, TYMY v akcích, barvy. `prejmenuj_klub/skupinu` na existující název (porovnání `kody.klic_nazvu`) = sloučení; skupiny přes `_sluc_slozky` (dhash, `sluc_info`).
- `sprava.sjednot_nazvy()` při startu: kluby/skupiny/strany lišící se jen písmeny/diakritikou.
- `sprava.podobne_kluby()` → `prehled()["podobne_kluby"]` `[zdroj, cíl, společných]` (≥ 50 % hráčů); UI nabídne sloučení. Import kódů: `kody._klub_se_stejnymi_hraci`.
- API: `/api/sprava {op: "sluc", typ: klub|skupina|strana, zdroj, cil}`; UI `slucDialog()`.

## Kontrola a falešné tváře (1.8.5)

- `TvarovyModel._overeno`: nálezy se skóre < 0.86 se ověří druhým průchodem YuNetu ve výřezu (tvář ~40 %); neověřené (ucho, ruka, logo) `analyzuj` zahodí, pokud nejsou „jista“ shoda. Testovací fotky z diagnostiky: `testdata/hokej_zada.jpg`, `hokej_lavicka.jpg`, `hokej_fanousci.jpg` (jen lokálně, ne na GitHub).
- `rozpoznej_tvar(emb, prisneji)`: +0.06 pro tvář < 70 px, +0.05 pro dav (≥ 12 tváří); „možná“ pro lidi mimo akci až s NAVIC_MIMO_AKCI. Jedna osoba = nejvýš jedna tvář na fotce (nejlepší skóre).
- `_najdi_prijmeni`: Levenshtein ≤ 1 (≤ 2 od 9 písmen), jen jednoznačně.
- `kontrola.uloz`: `{"i": -1, "novy": {x,y,w,h}}` přidá ruční subjekt bez tváře; `hotovo_zbytek_ignorovat(vse=True)`.
- UI: Enter/Esc/→ v Kontrole, Esc zavírá dialogy (capture listener, `DLG_RES`), auto-další po vyřešení, klik do fotky = nový člověk.
- `sprava._sjednot_osoby_z_kodu()` při startu: „brankář X z Y“ → `slouc_osoby` do čistého jména ze soupisky.
- Diagnostika: `zaznamy.json` i pro fotky označené v Kontrole, `zname_osoby.json` (počty fotek / naučených / omylů).

- 1.8.6: výchozí složka s fotkami `server._vychozi_vstup()` = POSLEDNI_VSTUP (uloží se při výběru složky a spuštění) → ~/Desktop → vstup/.

## Soupiska ze zápisu (1.8.7)

- `zapis.py`: `extrahuj_slova` (macOS: PDFKit znaky / Apple Vision OCR se slovy; jinde pdftotext / tesseract – jen testy), `_radky` (šikmé řádky), `_kotvy` (Hráči domácí / tým (A) / Funkcionáři… / Střelci = konec), `_hraci`, `_trenri`, `_nazvy_tymu`, `pripona` (skloňování města), `kody_lidi` (hráči písmeno+číslo, trenéři T/TB/A+příjmení – nikdy číslice), `uloz` (soubor pro PM + import + popisek s formátem {pm}).
- Test data jen lokálně: `testdata/zapis_fotbal.pdf`, `zapis_hokej.jpg`.
- API `/api/zapis/rozbor`, `/api/zapis/uloz`; UI stránka `p-zapis`.
- Dále 1.8.7: `_jmena_do_vety` (velké písmeno na začátku věty), `/api/oblibeny_popisek` + OBLIBENE_POPISKY, náhledy navržené osoby v Kontrole (`/api/fotky`), `hotovo_zbytek_ignorovat` potvrdí i tváře typu cislo/popisek (učení), lidé bez čísla v klubu přes `.kody.json` (`sprava._do_klubu_bez_cisla`, číslo povinné jen bez funkce).

- 1.8.8: `.k-akce` (Fotka je v pořádku) nahoře v pravém sloupci Kontroly, `kZnacka(kod,cislo)` za jménem (detail `kod`, výsledky `kody`), `zrusFiltry()` v Databázi.

- 1.8.9: `#kPrepocet` = plovoucí štítek `.k-prepocet` (position:fixed vpravo dole), mimo tok stránky.

- 1.8.10: `kody.import_kodu` seskupuje podle (předpona, klub ze 3. sloupce); `najdi_v_textu` vyřadí kódy, které v klubech akce patří dvěma lidem; UI soupisky: Zrušit, `zpStejne()` varování, převzetí zkratky klubu (`/api/zapis/rozbor` vrací `zkratky`).

- 1.8.11: odhad postavy pod tváří oříznutý na snímek (velký detail tváře přerůstal ostatní -> hlavni=False); `_velke_tvare_hlavni` (pojmenovaná tvář ≥ 60 % největší = hlavní) při zpracování i v `kontrola.nacti`; rychlé přidání nového člověka v dialogu (Enter, `K_SK`).

- 1.8.12: `/api/zrusit_nacteni` (smaže záznamy `nanecisto` z posledního běhu, vyprázdní ULOHA), UI `zrusitNacteni()`; `potvrd(text, extra, ano, cls)`.

- 1.8.13: `/api/sdileni_stav` (lehký stav pro boční panel), `syncMini()` se plánuje sám (5 s, za běhu 1 s), třídy `.syncmini.bezi/.hotovo`; test syntaxe JS přes `node --check` (test_46).

- 1.8.14: `nove.py` (`databaze/.nove.json`, jen místní) – značka u lidí přidaných v Kontrole; `kontrola.skupina_akce`; `prehled()` osoby mají `novy`; značka zmizí při úpravě/hromadné úpravě/smazání/sloučení přes server nebo `op: nove_hotovo`; UI: řádky `.novy` nahoře, `#dbNove`, `#badgeDb`, filtr `novi`.
- 1.8.15: návody CZ/EN/SK/HU přepracované (sekce „Co program umí – přehled“ s tabulkou, rychlý začátek, kapitola 7 Kontrola s podnadpisy a tabulkou kláves, „### Soupiska ze zápisu o utkání“ v kap. 9). `mdNaHtml` umí markdown tabulky (`table.navtab`). Průvodce `SLIDY`: nové `s8` (HTML seznam `ul.umi`, vykresluje se bez `<p>`) a `s9` (sport, ikona `IK.dres`); aktualizované s1/s2/s4/s5/s6, c8, c13; prohlídka `KROKY` + c17 (zapis), c18 (`#akceHvezda`), c19 (`#syncMini`) – skryté prvky (`getClientRects` prázdné) se přeskočí ve směru pohybu.
- 1.8.15 sporty: `sporty.py` – typ skupiny (`tym`/`jednotlivci`/`jine`; standardní v `STANDARDNI`, vlastní v `soupisky/.typy.json`) a sport klubu (`soupisky/.sporty.json`, jinak odhad z hráčů `sport_klubu()` → (sport, odhad)). Nové standardní skupiny Tenis, Atletika, Para hokej, Volejbal, Plavání (`server._zaloz_skupiny`, jednorázově i pro starší instalace přes `SPORTY_PRIDANE`). `prehled()` – skupiny mají `typ`, `klubu`; kluby `sport`, `sport_odhad`. Ops `sport_klubu`, `typ_skupiny`; `vytvor_klub(nazev, sport)`, `vytvor_skupinu(nazev, typ)`. `uloz_osobu`: prázdná skupina ← sport klubu; u individuálního sportu klub bez čísla povolen. Přejmenování/sloučení/smazání klubů a skupin aktualizuje mapy. Sdílení: `sporty.json` v balíčku (jen doplnit). `kontrola.skupina_akce` bere nejdřív sport klubů. `zapis.uloz(..., sport)` – kluby bez sportu dostanou sport, akce `skupiny=[sport]`. UI: záložky „Kluby a týmy“ (sloupec Sport, filtr `#fSportKlub`, dialog nového klubu) a „Skupiny a sporty“ (sloupec Druh), `moznostiSkupin()`, `volbaKlubu()` (optgroup podle sportu), `#eKl` doplní `#eSk`, `#zpSport`. Vzory pro 5 sportů ve 4 jazycích. Test: test_48_sporty.py.
- 1.8.16 přestupy: `prestupy.py` – přestup smí kdokoli, záznam `prestupy/<čas>-<id>.json` v repu (nepodepsaný), stav `prestupy` + `prestupy_videne` v sdileni.json. `sprava.uloz_osobu` při změně klubu smaže hráče z kódů jiných klubů (kód PM se přepočte ze zkratky nového klubu) a volá `PR.zaznamenej`. Synchronizace: `_sprava_faze` stáhne nové záznamy (`PR.prijmi`) a `PR.proved_vse()`; znovu po sloučení dat kolegů (platí nejnovější přestup u hráče; idempotentní `presun()`; obsazené číslo → bez čísla; chybějící klub se založí i se sportem). Správa: karta `#kartaPrestupy` v Editaci, akce `prestupy_videno`, `vratit_prestup` (opačný přestup), nové přestupy v `_k_vyrizeni`. Test: test_49_prestupy.py.
- 1.8.17: Kontrola – segment `#kFiltr` (kon/ok/pub/vse, `KFILTR`, `kVeFiltru`), seznam se načítá celý (jen=0) a filtruje v UI; `kDalsi` jde v pořadí aktuálního filtru. Publikum: nastavení `PUBLIKUM_OD` (výchozí 20, 0 = vypnuto; `/api/nastaveni`, `#publikumOd`, `/api/stav.publikum_od`); `Popisovac.analyzuj` při ≥ PUBLIKUM_OD tvářích volá `_publikum()` (jen `PUBLIKUM_HLAVNICH`=4 největší ověřené tváře ≥4 % šířky, jen „jista“, žádné dresy/postavy/neznámí) a nastaví `posledni_publikum`; záznam i výsledek mají `publikum`; štítek `.b.pub`. Test: test_50_publikum.py.
- 2.0.0: `hlaseni.py` – hlášení problému: diagnostika (+POPIS_PROBLEMU.txt, max 40 MB, jinak bez fotek) do repa `hlaseni/<čas>-<id>.zip|.json`; `_sprava_faze` načte meta (`HL.prijmi`), stav `hlaseni`; `/api/hlaseni`; správa `hlaseni_stahnout` (→ Popisky/export/Hlášení) a `hlaseni_vyrizeno` (smaže z repa); počet v `_k_vyrizeni`. UI: karta Nahlásit problém v Nastavení (`#hlPopis`, `odeslatHlaseni`), odkaz pod copyrightem (`nahlasitProblem`), karta `#kartaHlaseni` v Editaci. Bez emoji v celém programu (UI, i18n, hlášení, návody, mobilní stránka) – nepoužívat. `.g2` je globální mřížka; styl i pro input number/password; přepnutí jazyka znovu vykreslí sync, stav a aktuální stránku; filtr `#soSkupina` = všechny skupiny (sdílené + místní) s počty; `datalist(id, hodnoty, popis)` s přeloženým label; `kDalsiPopisky`. Test: test_51_hlaseni.py; pomůcka testy/snimky_stranek.py (snímky stránek, není test).
- 2.0.1 (škálování 10–20 kolegů): `zapis_do_repa` po PATCH ověří strom (moje bloby jsou, smazané nejsou), jinak opakuje; vrací {cesta: sha}. `_nahraj` vrací sha mého info.json → `moje_info_sha` (v `_MOJE_KLICE`); když se v repu liší/chybí, nahraje se znovu. `_sprava_faze` znovu zařadí do fronty přestupy a opravy, které v repu chybí. `_maly_blob` – cache malých souborů podle sha (info.json, návrhy, statistiky) → synchronizace bez změn ≈ 6–10 požadavků bez ohledu na počet kolegů. Po změně `jen_nahrat` (bez stahování kolegů, neposouvá `posledni_pokus`), nejvýš jednou za `SDILENI_NAHRAT_MINUT` (5) – `lze_nahrat_zmenu`. Náhodný posun plánu `_POSUN` 0–90 s. Limit GitHubu → `_pauza(20)`, `v_pauze()`. Test: test_52_mnoho_kolegu.py.
- 2.0.2 (bezpečnost): `sporty` – názvy klubů/sportů z balíčků i ze souboru vždy přes `sprava._cisty` (`_bezpecny`), `uloz_osobu` čistí sport klubu; `prestupy.platny` – čas `KDY` (YYYY-MM-DDTHH:MM:SS), délky; `prijmi` čistí z/do/sport; `hlaseni.platne_meta` – čas `KDY`, `_cislo`, limit velikosti zipu, bezpečný název a kontrola, že soubor je ve `export/Hlášení`; popis problému a `posledni_beh.json` v diagnostice přes `TOKENY.sub`. Test: test_53_zabezpeceni_2.py.
- 2.0.3: historie hlášení – `hlaseni.vyrizeno(id, poznamka)` smaže zip+json a zapíše `hlaseni/historie/<čas>-<id>.json` (meta + vyrizeno, vyridil, poznamka); `prijmi` čte otevřená i historii (stav `hlaseni`, `hlaseni_historie`), `historie()`, stažené soubory v `hlaseni_stazene` (`stazeny_soubor`, akce `hlaseni_ukaz`). UI: záložky `#hlTaby` (Otevřená / Historie), hledání `#hlHledat`, dialog `hlaseniVyrizeno` s poznámkou.
- 2.0.4: odhadnutý sport klubu – v `selSport` zvláštní volba `__odhad__` (selected, disabled) „Hokej – odhad“, tlačítko `.sp-ok` ✓ a banner `#spPotvrditVse`; obecná tlačítka řádku klubu jen `button[data-a]`.
- 2.0.5: hlášení = tiket. `hlaseni/zpravy/<hid>/<čas>-<id>.json` (od autor|spravce, text, stav jen od správce), `HL.napsat/moje/moje_nove/precteno/je_moje`, stav = poslední stav ze zpráv (STAVY), přečtené podle id zpráv (`hlaseni_videne_id`), `vyreseno` = vyřízeno (zprávy do historie, soubory se smažou). API `/api/hlaseni_zprava` (autor jen u svého hlášení, stav jen správce), `/api/hlaseni/moje`, `/api/stav.hlaseni_moje_nove`; UI `#mojeHlaseniBox`, `hlaseniVlakno`, `#badgeHl`. Testy v test_51.
- 2.0.6 (audit logiky): `zpracuj` – „Popsat znovu“ na místě bere šablonu z minulého záznamu (jen když popisek ve fotce = popisek ze záznamu) a odebere minulá `slova`; záznam má `jmena_text`. `kontrola._prepis_fotku` – upravený popisek: jen výměna `jmena_text`, jinak popisek nechá; přidává `z_popisku`. Publikum jen bez dominantní tváře (`PUBLIKUM_DOMINANTNI` 2×medián); hlavní osoba u samotné tváře podle výšky tváře ×6 (ne oříznutý rámeček). `opravy.znovu_zalozene()` v sync před nahráním – zruší smazání osoby, která je znovu v DB; `popis` zrušení ukazuje co se vrací.
- 2.0.7 (audit UI): `.lang a` justify-content:center (dědil `nav a` flex); `:has(> select, > input) > .btn` min-height 37px; „Export pro PM“ ghost; `#soSkupina` bez dat má „Všechny skupiny“; `.lista-ulozit` (sticky Uložit/Zpět v Upravit popisek); Nastavení: Moje údaje, Aktualizace+Modely, Průvodce, Role+Místo, Nahlásit problém, Program, O aplikaci; `.statbox` auto-fit. test_22 kliká i na Soupisku a Editaci a hlásí tlačítka bez reakce. Pomůcka `testy/snimky_stranek.py` + `testy/audit_rozlozeni.js` (měření přetečení/výšek) – spuštění: VYSKA=2200 pytest -s snimky_stranek.py.
- 2.0.8: historie soupisek – `popisky/historie_soupisek.py` (`databaze/historie_soupisek/<id>.json` + `.jpg` náhled, jen lokálně, zálohuje se; max 500; náhled bez záznamu se po dni maže). `zapis.nahled_zapisu` (sips na macOS – i HEIC/PDF; jinak cv2/pdftoppm). Rozbor vrací `hid`+`nahled`, uložení zapíše/přepíše záznam. API GET `/api/zapis/historie`, `/historie/detail`, `/historie/nahled`, POST `/api/zapis/historie_smaz`. UI: přetažení souboru (`#zpDrop`), 3 kroky, `.zp-prace` (tabulky + sticky náhled), `zpHistorie/zpOtevri`, `ZP_ZMENA` (dotaz před zahozením).
- 2.0.9 (modely): nabídka modelů z manifestu (`A.nabidka`, `stav.nabidka`, `/api/aktualizace.nabidka`, POST `/api/model/stahnout` → `A.stahni_model`); samo se stahuje jen `doporuceny` nebo novější verze nainstalovaného. `M.over_model` – kontrolní výpočet `test_otisk` (512 čísel z ONNX Runtime na `M.testovaci_vyrez()`), součást `podporovany`. Prahy modelu mají i `SHLUK` (Učení). Model EdgeFace Base: `/home/claude/modely_vydani/edgeface-base` (ONNX z yakhyo/uniface-weights, zjednodušený onnxsim na pevný vstup 1×3×112×112; OpenCV 4.x ho načte, ale počítá špatně → min_opencv 5.0 + test_otisk). Prahy z CPLFW (4000 párů, stejné FAR jako SFace 0.50/0.38): jistá 0.40, možná 0.24, odstup 0.08, shluk 0.40. Vydán jako NEdoporučený (jen nabídka) – po ověření v praxi vydat znovu s `--doporuceny`. requirements: opencv <6.
- 2.0.10: Soupiska – `zpPocty` (počty v hlavičce týmu `[data-pocet]`, `#zpSouhrn`), pravý sloupec `#zpBok` (sticky: náhled CR + sport `.zp-sport`, pod ním `#zpOriginal`), plovoucí `#zpLista`, `#zpAkce` výchozí vypnuto.
- 2.0.11: `#btnModelyKontrola` → POST `/api/aktualizace/kontrola` (jen kontrola, bez instalace); `A.stahni_model` zapne model jen když je nový nebo právě aktivní. `.toolbar .seg` bez margin-bottom a výška 37 px (Kontrola).
- 2.0.12: WebKit nepřepočítá `:has()` podle atributu style → dvousloupcové rozložení soupisky přes třídu `.zp-prace.dva`. Pozor na `:has([style…])` v UI. Testy ve WebKitu: `python3 -m playwright install webkit`, test_55_webkit.py; `PROHLIZEC=webkit` u snimky_stranek.py a test_22.
- 2.0.13: Kontrola – `kPrehled()` (`#kZbyva`, `#kZbyvaBar`) po otevření i uložení fotky; počítá z `/api/kontrola/seznam?jen=0` pro vybraný popisek.
- 2.0.14 (DŮLEŽITÉ): `zpracuj` přeskočí i při `nanecisto` fotku se zapsaným záznamem (cesta==cil, na místě nebo existující kopie v hotovo), pokud není `znovu` – dřív Načíst přepsal záznam na nanecisto a zahodil opravy z Kontroly. UI `pridejVysledek` bez duplicit (`RES_KARTY`, klíč cesta). `S.sjednot_slozky_osob()` při startu (stejná osoba ve víc skupinách → jedna složka, duplicity podle SHA-1). Okno osoby: `/api/nauceno`, `/api/vyrez`, op `zapomen_vyrez` (smaže výřez + nejbližší otisk >0.9). `Databaze.nove_naucene` → `ULOHA.nauceno` → `#sNauc`. Testy test_56, test_57.
- 2.0.15: `kOdebrat` – hlavní (pri) volba „Odebrat z Kontroly“ (originály zůstávají); „Přesunout fotky pryč ze složky…“ jako ghost dng vlevo + druhé potvrzení s výchozím Zrušit. Nikdy nedávat destruktivní akci jako hlavní tlačítko.
- 2.1.0: `_jmena_do_vety` už nemění velikost písmen (přání uživatele: přesně jak napíše). Štítek KONTROLA v klíčových slovech zůstává (uživatel si to rozmyslel – je užitečný pro filtr v PM).
- 2.1.1: `.nauc>.hint` přes celou mřížku (prázdný stav naučených tváří).
- 2.2.0: `Popisovac.lze_preskocit` + mezipaměť `.mezipamet/otisky_souboru.json` (cesta → velikost, mtime_ns, otisk; popsaná nezměněná fotka se neotevírá), `s_predcitanim` (další fotka se dekóduje na pozadí, `zpracuj(img=…)`). UI: Upravit popisek `.ak-prace` (formulář + lepkavý `.ak-bok` s `#nahled`, `#akSouhrn`), `#akVice` sbalená vzácná pole + počet; Popsat fotky `#psVice` (hlídat, znovu, publikum) s `#psViceN`, `.ps-krok.ok` fajfka, `dalsiKroky` jen jedno `.pri`. Testy: test_22 česky v Chromiu i WebKitu (místo 4 jazyků), test_55 audit všech stránek ve WebKitu, test_58, test_59.
- 2.3.0: Upravit popisek přepracován (C2): lepkavá `.ak-lista` (název, `#akStav`, PM import, Uložit), `.ak-sablony` + `popisky/sablony.py` (akce/sablony/*.json, `.vychozi`; API /api/sablony, /api/sablona[/smaz|/vychozi]; novaAkce bere výchozí šablonu před muj_popisek), sekce `.ak-sek` (akSek), editor `#aEditor` (contenteditable se štítky; `#aPopisek` zůstává zdrojem pravdy, edHtml/edSer/aPopisekNastav, \u200b za štítky), ukázka `#akFoto`/`#akIptc`/`#akKontrola`, AK_NIKDO. Testy: test_60 (WebKit+Chromium, import .XMP přes tlačítko), data_pm/Denik_sport.XMP.
- 2.4.0: Jména – dlaždice `#aFormatVolby` (FMT_SKUPINY/FMT_NAZ, skrytý `#aFormat` zůstává), vlastní formát editorem `#aFormatEd` (fmtHtml/fmtSer, `#aFormatVlastni` zdroj), `fmtJmeno`/`spojJmena` = JS kopie formatuj_jmeno/spoj_jmena, ukázka 1/2/3 (AK_N, akLide z týmů), `fmtNeznama` v kontrole; `normalizuj_format` + formatVnitrni vytáhnou předložku ze značky (<z klub> → z {klub}). Databáze – galerie `.gk` (DB_POHLED v localStorage, `kresliGalerii`, `kresliDbSide`, `kresliDbPozor`, filtr bez_fotky), `prehled()` vrací `foto`; kluby `.kl[data-k]` karty s `.kl-menu`. Testy: test_61.
- 2.4.1: `TvarovyModel.je_sum` (podobnost se středem šumu; práh jen u změřených modelů: SUM_PRAH edgeface-base 0,20) – šum se nerozpoznává a nepovedené řádky galerie osoby se nepoužijí (`Popisovac.slabe_fotky`, hlášení v logu); slabý nález skóre < 0,80 = práh +0,12, neověřený nález +0,12 navíc. Kontrola: klíčová slova (`slova_fotky`, `uloz_slova`, záznam `slova_rucne`/`slova_bez`, POST /api/kontrola/slova, zpracuj je přenese), načtený záznam po opravě aktualizuje `slova`; žádný samovolný kDalsi po určení všech tváří. `dokonci_vetu`: tečka za jmény na konci, nikdy „..“. Test test_62.
- 2.5.0: titulní fotka osoby (`databaze/.titulni.json`, `sprava.nastav_titulni`, op `titulni_foto`, prehled vrací `foto`/`vyrez`); „naučeno“ = počet výřezů; `zapomen_vyrez` smaže výřez a `_prepocitej_naucene` přepočítá otisky z výřezů; `srovnej_naucene()` při startu; `naucit.pridej` bere jen otisky s výřezem a ne šum. Kontrola: „odebrat“ = „To není X“ zapíše minus i pro `navrh`; reference z Kontroly se nepřidá pro šum. UI: nové okno Upravit osobu (`.eo`), galerie bez `<input>` (AutoFill), kTvar se stavem a tlačítky To není X / Ignorovat, legenda. Test test_63.
- 2.5.1: editOsoba – výběr obličeje dvoukrokově (klik označí `.ano`/`.ne`, `#vtOk` „Ponechat vybraný obličej“ teprve volá `vyber_tvar`; během požadavku tlačítka zakázaná), `#vtSmaz` „Smazat celou fotku“; `smazFotkuHned` – ✕ u uložené fotky maže hned přes `smaz_fotku` (koš), ne až po Uložit. Test v test_32.
- 2.5.2: `kontrola.prehodnot(zid)` – při GET /api/kontrola/detail (ne během úlohy/přepočtu) porovná neurčené tváře záznamu (bez `rucne`/`ignorovat`, uložený otisk `e`) s aktuální galerií (`Popisovac._sestav_galerii`, vytažené z `__init__`); jistá shoda = jméno + přepis fotky, možná = nový návrh. Záznam nově ukládá `pp` (přísnost: malá tvář/dav/slabý nález; starší záznamy = SLABY_PRISNEJI). `prepocitej_akci` u fotek s ručním zásahem volá `prehodnot` místo vynechání; server `_prepocet` opakuje přepočet, když se během něj určil další člověk (`PREPOCET["znovu"]`). UI: „To není X“/„Ignorovat“ v těle okna (`.k-akce2`, `#kNeniOn`, `#kIgn`). Test test_64.
- 2.5.3 (audit učení): `naucit` – minus jen u `hlavni` (pozadí není omyl), `z_popisku` se nepřiřazují neznámým tvářím; `rozpoznej_tvar` – kandidát s bližším minus vypadne a bere se další (`platne`); `databaze._vyber_z_vice` – reference s víc obličeji bere obličej podobný jednoduchým fotkám osoby, jinak se nepoužije; Kontrola přidává referenci s `box` (zakryje sousedy). Test test_65.
- 2.5.4: kTvar – tlačítka „Není to X“ / „Osoba v pozadí“ s podřádkem (`k_neni_on_h`, `k_ignorovat_h`), `.k-akce2 .btn` s rámečkem; `k_st_ign` = „Osoba v pozadí – nebude v popisku“.

## Správa z mobilu – jak to funguje

- Stránka: `Popisky/mobil_sprava/index.html` (+ manifest, ikony). Nasazuje se kopií do veřejného repozitáře `popisky` → `docs/sprava/`; GitHub Pages musí Lukáš jednou zapnout (Settings → Pages → main / docs). Adresa v `mobil.ADRESA`.
- Propojení: Mac (správce) vytvoří párovací klíč (Klíčenka, `mobil-sprava`) a QR s odkazem `…/sprava/#p=<base64url JSON {r: repo, t: token, k: klíč, j: jméno}>`. Stránka to uloží do localStorage a z adresy smaže.
- Mobil čte `clenove/*/info.json`, `navrhy/`, `opravy/` přes GitHub API a zapisuje jen `navrhy/<id>.json` s polem `mobil: {obsah, hmac}` (HMAC-SHA256 přes text `obsah`). Mac správce v `_sprava_faze` návrh ověří (`mobil.over`), podepíše (`opravy.schval_navrh`) a smaže; vyřízená id v `mobil_vyrizene` (proti zopakování).
- Test proti falešnému GitHubu s Playwrightem: `testy/test_34_mobil_stranka.py`.

## Praktické poznámky k prostředí (pro Clauda)

- Nespouštět skripty importující `conftest` souběžně s testy (sdílí `/tmp/ptest`).
- Playwright: `page.evaluate("…")` čeká na Promise – funkce s dialogem volat jako `"()=>{fn()}"`; CSP nepovoluje eval (`wait_for_function` s řetězcem nejde, použít `wait_for_selector`).
- Push tagů přes proxy nefunguje – vydání jsou v `soubory/` a v historii commitů.
- Model OpenCV v sandboxu: cv2 5.x; u uživatele běží přes uv v `.prostredi`.
