# Popisky – dokumentace pro vývoj (pro Clauda i jiného vývojáře)

Tenhle soubor je „paměť projektu“: co program dělá, jak je postavený, jak se testuje a vydává.
Když se k projektu vracíš po delší době, přečti ho celý – a pak `program/novinky.json` (historie změn).

## Kde co je

| Co | Kde |
|---|---|
| Zdrojový kód, testy, tento soubor | veřejný repozitář **github.com/kvbgcvh2dt-maker/popisky**, složka `zdroj/` |
| Vydané balíčky aktualizací | tentýž repozitář, `soubory/program-X.Y.Z.zip` + `manifest.json` v kořeni |
| Sdílená databáze tváří týmu | SOUKROMÝ repozitář **kvbgcvh2dt-maker/popisky-databaze** (přístup jen s tokenem) |
| Soukromý podpisový klíč | `Popisky-soukromy-klic.pem` – má JEN Lukáš. Nikdy do repozitáře, nikdy kolegům. Bez něj nejde vydat aktualizaci. |
| Veřejný klíč (ověření aktualizací a hlavního správce) | `program/aktualizace_klic.pub` |
| Kontakt | Lukáš Kaboň, info@lukaskabon.cz |

**Jak navázat v novém sezení s Claudem:** napiš „naklonuj kvbgcvh2dt-maker/popisky a přečti zdroj/VYVOJ.md“.
Na vydání aktualizace je potřeba nahrát `Popisky-soukromy-klic.pem` do konverzace (po vydání ho Claude nikam neukládá).

## Co program dělá

macOS aplikace pro fotoreportéry (Deník): rozpozná na JPEG fotkách lidi (tvář, číslo dresu) a zapíše popisek,
jména (IPTC Person Shown), klíčová slova a pole IPTC/XMP přímo do fotek – jako Photo Mechanic.
Tým sdílí databázi tváří přes soukromý GitHub repozitář; správci dělají podepsané opravy pro všechny.

## Architektura

- `program/app.py` – start: pywebview okno (nebo prohlížeč), lokální server, pamatuje velikost okna, úklid po startu.
- `program/spoustec.sh` – spouštěč: nasadí `program_nova` → `program`, při selhání startu vrátí `program_stara`; při změně `requirements.txt` doinstaluje knihovny (uv).
- `program/popisky/server.py` – ThreadingHTTPServer na 127.0.0.1, všechny `/api/...`. Bezpečnost: token v cookie (SameSite=Strict, HttpOnly) + hlavička X-Popisky-Token u POST, kontrola Host/Origin, CSP, limity těla, obecné mapování výjimek na 400/404.
- `program/ui/index.html` – celé UI v jednom souboru (HTML+CSS+JS). Překlady: objekt `L` (klíč: [cs, en, sk, hu]), funkce `t()` (HTML) a `t_raw()` (text). Test `test_8` hlídá, že žádný klíč nechybí.
- `popisky/i18n.py` – překlady hlášek serveru, klíčem je česká věta; `_()`.
- `popisky/nastaveni.py` – cesty, `nastaveni.txt` (jen klíče z VYCHOZI!), třída `Akce` (= „popisek“ v UI; soubor `akce/<název>.txt`), značky `%JMENA% %DATUM% %MESTO%` (UI ukazuje `<JMENA>` / `#JMENA#` podle nastavení ZNACKY).
- `popisky/zpracovani.py` – `Popisovac`: detekce (YuNet), otisky (SFace), čísla dresů (Apple Vision OCR), barvy týmů, zápis přes exiftool; záznamy pro Kontrolu/Učení v `databaze/naucene/zaznamy/*.json`.
- `popisky/metadata.py` – exiftool v režimu stay_open; `POLE` (známá pole), `DALSI_ZNAME` + `platny_tag()` (další pole jen XMP-photoshop/iptcCore/iptcExt/dc/xmpRights/plus).
- `popisky/kontrola.py` – Kontrola (ruční přiřazení tváří, přepis fotky, učení).
- `popisky/uceni.py` – stránka Učení: shluky neznámých tváří, fotky opravené v PM, lidé s málo fotkami.
- `popisky/databaze.py`, `sprava.py`, `kompakt.py` – databáze lidí (`databaze/tvare/Skupina/Jméno/*.jpg`), ukládání npz/JSON (žádný pickle).
- `popisky/synchronizace.py` – sdílení přes GitHub git data API (orphan commity, `clenove/<jméno>/cast-NNN.bin`), opravy, návrhy, žádosti, statistiky.
- `popisky/spravci.py`, `opravy.py` – správci (podepsaný `spravci.json`), podepsané opravy Ed25519.
- `popisky/statistiky.py` – počítadla využití (jen čísla), nahrávají se do `statistiky/<jméno>.json` nejvýš po 3 h.
- `popisky/aktualizace.py` – podepsaný manifest, stažení balíčku, modely; `sit.py` – https jen na povolené hosty.
- `popisky/zaloha.py`, `uklid.py`, `pm.py` (šablony PM, výchozí popisek v jazyce aplikace), `duplicity.py`.
- `popisky/oblibene.py` – oblíbené a naposledy použité hodnoty polí (`oblibene.json`); rozpracovaný popisek je v `.aktualizace/koncept.json` (`/api/koncept`).
- **Program je univerzální pro celý tým:** žádné osobní údaje, redakce, města ani týmy ve vzorech a příkladech (hlídá `test_29`). Autor je jen v *O aplikaci*.
- `program/vzory/<jazyk>/*.txt` – vzorové popisky; `server._dopln_vzory()` je vyměňuje podle jazyka (nezměněné). `vzory/_puvodni/` = starší vydané verze vzorů – nezměněné staré vzory se u uživatelů vymění za nové.
- `program/navod/<jazyk>.md` – návod v aplikaci (kopie NAVOD*.md z kořene – při změně zkopírovat!).
- `program/modely/` – YuNet + SFace (ONNX, OpenCV Zoo). Nové modely: položka `modely` v manifestu (zip s `model.json`), viz `aktualizace.instaluj_model`.

## Bezpečnostní zásady (nikdy neporušit)

- Data z internetu jen podepsaná (aktualizace, správci, opravy) nebo validovaná (sdílená databáze: limity zipu, jen JPEG, cesty).
- Žádný pickle, žádné spouštění stažených souborů, exiftool dostává jen absolutní cesty a vyčištěné hodnoty.
- Program nikdy sám nemaže fotky (jen přesun do „Ke smazání“ na žádost). `uklid.py` maže jen svoje zbytečnosti a nesleduje odkazy.
- Sdílená databáze jen do SOUKROMÉHO repozitáře; token a klíč správce v Klíčence (keyring).

## Výkon (měřeno 2026-12-14, 2 jádra)

Fotka 45 Mpx (Nikon Z8) ≈ 0,3 s, načtení modelů ≈ 0,9 s, špička paměti ≈ 480 MB. Měřicí skript: `testy/mereni_vykonu.py`.

2.8.8 (audit 9 V):
- **Mezipaměť tváří fotky** (`zpracovani.tvare_fotky`, `.mezipamet/tvare_fotek/*.json`, max. 20 000 souborů ≈ 6–9 kB):
  nalezené tváře (rámečky, body, ověření, otisky float32) pro dané pixely a modely. Přepočet po opravě
  v Kontrole i „Načíst znovu“ tváře nehledá ani nepočítá otisky – jen je znovu porovná s galerií
  (200 fotek: 190 s -> 4 s). Platnost: otisk obrazu + CRC všech pixelů + rozměr + `TvarovyModel.podpis()`
  (id, nastavení a soubor modelů, verze OpenCV, zarovnání, konstanty detekce, hash `tvare.py` a `modely.py`).
  Nezměněná fotka (velikost + čas změny v `otisky_souboru.json`) se při přepočtu ani nedekóduje
  (kromě akcí s čísly dresů – Vision potřebuje pixely – a publika). Výsledek rozpoznání se nikdy neukládá.
- **Porovnání s galerií** jedním násobením matice (`Popisovac._podobnosti`) – stejné hodnoty jako
  `tvare.podobnost` (±1e-7 zaokrouhlení BLAS), s 1300 lidmi ≈ 7× rychlejší.
- **Příprava fotek ve 2 vláknech** (`s_predcitanim`, od 4 jader a 4 fotek): čtení + tváře + otisky, každé vlákno
  s vlastní kopií modelu (objekty OpenCV se mezi vlákny sdílet nesmí). `POPISKY_PREDCITANI=<n>` = ruční volba.

## Testy

Testy jsou v `zdroj/testy/` (pytest + Playwright, Python 3.12+, OpenCV, exiftool v systému).
Testovací fotky v `/home/claude/testdata` (obama.jpg, obama2.jpg, obama_small.jpg, biden.jpg, two_people.jpg, alex-lacamoire.png) –
jsou to volně dostupné fotky veřejně známých osob; pokud chybí, stáhni si podobné portréty.

```
cd testy && python3 -m pytest -q -p no:cacheprovider --ignore=test_22_vsechna_tlacitka.py
python3 -m pytest -q -p no:cacheprovider test_22_vsechna_tlacitka.py   # proklikání všech tlačítek ve 4 jazycích
```
`conftest.py` kopíruje program do `/tmp/ptest` a mezi testy čistí data. Před vydáním musí projít VŠECHNO.

## Vydání nové verze

1. Zvýšit `program/verze.txt`, přidat záznam na začátek `program/novinky.json` (cs/en/sk/hu), `CFBundleShortVersionString` v `Instalace.command`.
2. Zkopírovat NAVOD*.md do `program/navod/`.
3. Testy (výše).
4. Podepsat a vydat:
   ```
   mkdir -p /tmp/vydani && cp <repo popisky>/manifest.json /tmp/vydani/
   python3 program/nastroje/vydat_aktualizaci.py vydat --klic Popisky-soukromy-klic.pem --vystup /tmp/vydani \
       --program <složka Popisky> --github kvbgcvh2dt-maker/popisky
   ```
5. Do repozitáře `popisky`: `soubory/program-X.Y.Z.zip`, `manifest.json`, aktualizovat `zdroj/`; commit, push.
6. Ověřit `https://raw.githubusercontent.com/kvbgcvh2dt-maker/popisky/main/manifest.json` (verze, podpis).
7. Nový instalační ZIP: složka Popisky bez `__pycache__`, `.aktualizace`, `.sdileni_klic`, `.spravce_klic`, `muj_popisek.json`, `nesdilet.json`, `Zálohy`, `.prostredi`, `.nastroje`.

Aplikace si aktualizaci najde sama (nejpozději za pár hodin), uživatel vidí „Co je nového“ za všechny přeskočené verze.

## Historie

Podrobně v `program/novinky.json`. Stručně: 1.0 rozpoznávání + Kontrola; 1.1 modely a aktualizace; 1.2 sdílení přes GitHub;
1.3 barvy týmů, vlastní výchozí popisek, zabezpečení; 1.4 správci, opravy, duplicity; 1.5 Upravit popisek, značky <>,
formáty jmen, boxy, návod ve 4 jazycích; 1.6 vzhled, Správa + Statistiky, nové Učení, vzory v jazyce aplikace, další pole z XMP, úklid místa;
1.6.1 univerzální texty a vzory, oblíbené hodnoty, rozpracovaný popisek, vlastní značky, přepínač čísel dresů, skupina Reportáž, nový průvodce;
1.6.2 jednorázové okno Moje údaje, přehled osob na GitHubu (info.json má seznam `osoby`), nové Statistiky (mezipaměť `prehled_repa.json`), databáze s původem/velikostí/řazením, výkon (LRU náhledů, hlídání složky, vlákna), klíč správce v mezipaměti.
1.6.3 čas synchronizace a ukazatel; 1.6.4 agenturní pole AP/EPA, styl data AP, jedinečná ID se nepřebírají;
1.7.0 jazyk programu ≠ jazyk popisků, funkce osob po jazycích; 1.7.1 ukázky polí s iniciálami LK; 1.7.2 tabulka osob s vlastním rolováním, pevnou hlavičkou a po 200 řádcích; 1.7.3 výběr obličeje na referenční fotce s víc lidmi; 1.7.4 ostatní obličeje z fotky jde přiřadit dalším osobám; 1.8.0 správa z mobilu (mobil_sprava/, mobil.py, oprava „upravit“).

## Jazyky popisků (od 1.7.0)

- `JAZYK` = jazyk menu (i18n), `JAZYK_POPISKU` = jazyk popisků (prázdné = jako `JAZYK`). `N.jazyk_popisku()`, `N.jazyk_funkci(akce.jazyk)` (ap → en).
- `osoba.txt`: `popis_cs: …`, `popis_en: …`, `jmeno_hu: …`, `strana: …` a navíc `popis:` = česká funkce pro starší verze programu.
  Řádek `popis:` bez jazykových řádků = starý formát → jazyk se odhadne (`databaze.odhad_jazyka`).
- Do popisku jde jen funkce v jazyce akce (`Osoba.funkce(j)`, záloha jen klub). Chybějící funkce → problém „chybí funkce (XX)“ a KONTROLA.
- Sloučení (import, synchronizace, sloučení osob): `databaze.sluc_info` – každý jazyk se doplňuje zvlášť, nic se nepřepisuje.
- Jednorázový dotaz na jazyk popisků (`JAZYK_POPISKU_DOTAZ`) převede staré funkce (`sprava.preved_stare_funkce`).
