"""Cesty, nastavení a čtení souborů akcí."""
import os
import functools
import re
from dataclasses import dataclass, field
from pathlib import Path

PROGRAM = Path(__file__).resolve().parent.parent          # .../Popisky/program
KOREN = PROGRAM.parent                                     # .../Popisky
DATABAZE = KOREN / "databaze"
TVARE = DATABAZE / "tvare"
SOUPISKY = DATABAZE / "soupisky"
NAUCENE = DATABAZE / "naucene"
ZAZNAMY = NAUCENE / "zaznamy"
MEZIPAMET = DATABAZE / ".mezipamet"
AKCE = KOREN / "akce"
AKCE_SMAZANE = AKCE / ".smazane"      # smazané popisky (2.9.2) – jdou vrátit a Kontrola z nich dočte tvar jmen
VSTUP = KOREN / "vstup"
HOTOVO = KOREN / "hotovo"
MODELY = PROGRAM / "modely"
NASTAVENI_SOUBOR = KOREN / "nastaveni.txt"

PRIPONY = {".jpg", ".jpeg"}


def vytvor_slozky():
    # audit 8 S: obnova zálohy přerušená pádem / vypnutím přesně při výměně složek – databáze je jen pod
    # dočasným názvem; prázdná nová složka by ji „schovala“ a další obnova by ji smazala
    for p in (DATABAZE, AKCE):
        stara = p.with_name(p.name + ".pred-obnovou")
        if not p.exists() and stara.is_dir():
            try:
                stara.rename(p)
            except OSError:
                pass
    for p in (TVARE, SOUPISKY, NAUCENE, ZAZNAMY, MEZIPAMET, AKCE, VSTUP, HOTOVO):
        p.mkdir(parents=True, exist_ok=True)
    # biometrická data a nastavení – jen pro vlastníka účtu (ostatní uživatelé Macu je nepřečtou)
    for p in (DATABAZE, KOREN / ".aktualizace", KOREN / "Zálohy", KOREN / "export"):
        try:
            if p.exists():
                os.chmod(p, 0o700)
        except OSError:
            pass


# ---------------------------------------------------------------- nastavení
VYCHOZI = {
    "JISTA_SHODA": 0.50,       # podobnost tváře, od které se jméno zapíše
    "MOZNA_SHODA": 0.38,       # od této hodnoty je to jen návrh -> KONTROLA
    "ODSTUP": 0.06,            # o kolik musí být nejlepší kandidát lepší než druhý
    "NAVIC_MIMO_AKCI": 0.06,   # o kolik jistější musí být shoda u člověka mimo skupiny/kluby akce
    "RELATIVNI_VELIKOST": 0.45,  # hlavní osoba = aspoň takový podíl velikosti největší osoby
    "MIN_TVAR": 0.012,         # minimální šířka tváře (podíl šířky snímku)
    "PUBLIKUM_OD": 20,         # od kolika tváří je fotka „publikum“ – nečte dresy, nehlásí neznámé, nejde do Kontroly (0 = vypnuto)
    "JISTOTA_CISLA": 0.45,     # minimální jistota přečtení čísla dresu
    "UCIT_SE_SAMO": "ano",      # po popsání se sám naučí tváře z velmi jistých shod (jen na tomto počítači)
    "KLICOVE_SLOVO_KONTROLA": "KONTROLA",
    "MAX_NAUCENYCH": 300,
    "ZNAK_KODU": "=",
    "POSLEDNI_VSTUP": "",
    "OBLIBENE_POPISKY": "",    # popisky s hvězdičkou (JSON seznam) – v nabídce první      # naposledy použitá složka s fotkami (výchozí při spuštění)
    "JAZYK": "cs",              # jazyk aplikace (menu, tlačítka): cs, en, sk, hu
    "JAZYK_POPISKU": "",        # jazyk popisků a funkcí osob: cs, sk, en, hu; prázdné = stejný jako jazyk aplikace
    "JAZYK_POPISKU_DOTAZ": "",  # aplikace se už zeptala, v jakém jazyce fotograf popisuje
    "ZMENSOVAT_FOTKY": "ano",   # referenční fotky v databázi nahrazovat malým výřezem tváře
    "ZAZNAMY_DNU": 90,          # jak dlouho si pamatovat popsané fotky pro učení
    "ZAPIS_DO_ORIGINALU": "ano",  # zapisovat metadata přímo do fotek (bez kopií v hotovo)
    "MODEL_DETEKTOR": "",       # prázdné = výchozí model
    "MODEL_TVARI": "",
    "MODEL_CISLA": "",
    "AKTUALIZACE_URL": "https://raw.githubusercontent.com/kvbgcvh2dt-maker/popisky/main/manifest.json",  # adresa manifestu aktualizací
    "AKTUALIZACE_AUTO": "ano",  # aktualizace instalovat samy
    "PRUVODCE_HOTOVO": "ne",
    "NOVINKY_VIDENE": "",
    "VZORY_PRIDANE": "",        # které vzorové popisky z aktualizací už byly přidané
    "OKNO_SIRKA": "", "OKNO_VYSKA": "", "OKNO_X": "", "OKNO_Y": "",   # zapamatovaná velikost a poloha okna
    "VZHLED": "auto",           # auto / svetly / tmavy
    "SPRAVCE_OZNAMENO": "",
    "SKUPINY_ZALOZENY": "",
    "SPORTY_PRIDANE": "",       # sporty z verze 1.8.15 (Tenis, Atletika, …) už byly založeny
    "MOJE_DOTAZ": "",           # aplikace se už zeptala na Moje údaje (průvodce nebo jednorázové okno po aktualizaci)     # standardní skupiny (Politici, Hokej, Fotbal, Reportáž) už byly založeny     # uživatel už viděl oznámení, že se stal správcem
    "ZNACKY": "<>",             # jak se v okně píšou značky: <JMENA>, %JMENA% nebo #JMENA# (program rozumí všem)       # verze, jejíž novinky už uživatel viděl
    "MOJE_AUTOR": "",           # moje údaje – doplní se do akcí, kde nejsou vyplněné
    "MOJE_PRAVA": "",
    "MOJE_ZDROJ": "",           # zdroj (redakce / agentura)
    "SDILENI_REPO": "kvbgcvh2dt-maker/popisky-databaze",  # soukromý repozitář se sdílenou databází tváří
    "SDILENI_JMENO": "",        # pod jakým jménem nahrávám svou databázi (každý kolega jiné)
    "SDILENI_AUTO": "ano",      # synchronizovat samo na pozadí
    "SDILENI_MINUT": 15,        # jak často stahovat změny kolegů (minuty); svoje změny se nahrají do minuty a při zavření
}


import threading as _threading
_ZAMEK_NASTAVENI = _threading.RLock()       # server obsluhuje požadavky ve více vláknech


def _cti_nastaveni_text():
    """Audit 8 S: nastaveni.txt upravený ručně (TextEdit uloží i ve Windows-1250 / s BOM) nesmí shodit start
    programu – dřív UnicodeDecodeError znemožnil každé okno. Další zápis soubor převede na UTF-8."""
    b = NASTAVENI_SOUBOR.read_bytes()
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        return b.decode("cp1250", errors="replace")


def uplynulo(ts):
    """Audit 8 S: kolik sekund uplynulo od času ts (time.time()). Čas v budoucnosti (hodiny počítače byly
    posunuté dopředu a pak se vrátily) nebo nesmysl = „dávno“ – jinak by se synchronizace, aktualizace
    a pauzy zastavily až do té doby (klidně na roky)."""
    import time as _t
    try:
        ts = float(ts or 0)
    except (TypeError, ValueError):
        return float("inf")
    ted = _t.time()
    if ts != ts or ts > ted + 300:
        return float("inf")
    return ted - ts


def cti_json(cesta, typ=dict):
    """Audit 8 S: JSON soubor programu. Prázdný / uříznutý / neplatný (nebo jiného typu) = výchozí prázdná
    hodnota, ale původní soubor se uloží vedle jako <název>.poskozeny – příští zápis by ho jinak přepsal
    a data by se nedala ani ručně zachránit."""
    import json as _json
    cesta = Path(cesta)
    try:
        b = cesta.read_bytes()
    except OSError:
        return typ()
    try:
        d = _json.loads(b.decode("utf-8-sig"))
        if isinstance(d, typ):
            return d
    except (UnicodeDecodeError, ValueError):
        pass
    if b.strip():
        vedle = cesta.with_name(cesta.name + ".poskozeny")
        try:
            if not vedle.exists():
                vedle.write_bytes(b)
                try:
                    from .diagnostika import zapis
                    zapis(f"Poškozený soubor {cesta.name} – uložen jako {vedle.name}")
                except Exception:
                    pass
        except OSError:
            pass
    return typ()


def _zapis_nastaveni(radky):
    """Atomický zápis: čtenář nikdy neuvidí napůl zapsaný soubor (jinak by se mohly ztratit hodnoty)."""
    tmp = NASTAVENI_SOUBOR.with_name(NASTAVENI_SOUBOR.name + f".{_threading.get_ident()}.tmp")
    tmp.write_text("\n".join(radky) + "\n", encoding="utf-8")
    tmp.replace(NASTAVENI_SOUBOR)


def nastav_hodnotu(klic, hodnota):
    """Změní (nebo přidá) jeden řádek v nastaveni.txt a zachová ostatní."""
    klic = klic.upper()
    with _ZAMEK_NASTAVENI:
        radky = _cti_nastaveni_text().splitlines() if NASTAVENI_SOUBOR.exists() else []
        novy = f"{klic} = {hodnota}"
        for i, r in enumerate(radky):
            if r.strip() and not r.strip().startswith("#") and "=" in r and r.split("=", 1)[0].strip().upper() == klic:
                radky[i] = novy
                break
        else:
            radky.append(novy)
        _zapis_nastaveni(radky)


def odeber_hodnotu(klic):
    """Odebere řádek z nastaveni.txt – platí pak výchozí hodnota (u prahů ta, kterou má model)."""
    klic = klic.upper()
    with _ZAMEK_NASTAVENI:
        if not NASTAVENI_SOUBOR.exists():
            return
        radky = [r for r in _cti_nastaveni_text().splitlines()
                 if not (r.strip() and not r.strip().startswith("#") and "=" in r and r.split("=", 1)[0].strip().upper() == klic)]
        _zapis_nastaveni(radky)


def nastaveni_explicitni():
    """Klíče, které uživatel v nastaveni.txt opravdu nastavil (ne zakomentoval)."""
    out = set()
    if NASTAVENI_SOUBOR.exists():
        for radek in _cti_nastaveni_text().splitlines():
            r = radek.strip()
            if r and not r.startswith("#") and "=" in r:
                out.add(r.split("=", 1)[0].strip().upper())
    return out


def nacti_nastaveni():
    n = dict(VYCHOZI)
    if NASTAVENI_SOUBOR.exists():
        for radek in _cti_nastaveni_text().splitlines():
            radek = radek.strip()
            if not radek or radek.startswith("#") or "=" not in radek:
                continue
            k, v = (s.strip() for s in radek.split("=", 1))
            k = k.upper()
            if k in n:
                try:
                    n[k] = type(n[k])(v.replace(",", ".")) if not isinstance(n[k], str) else v
                except ValueError:
                    pass
    return n


# ---------------------------------------------------------------- akce
@dataclass
class Akce:
    nazev: str
    soubor: Path | None = None
    popisek: str = ""
    format_jmena: str = "{jmeno} ({popis})"
    zleva: str = "(zleva)"
    spojka: str = "a"
    skupiny: list = field(default_factory=lambda: ["vše"])
    tymy: list = field(default_factory=list)          # [(klub, barva)]
    klicova_slova: list = field(default_factory=list)
    prepsat_popisek: bool = True     # popisek akce se zapíše vždy (kromě popisku se značkou %JMENA%)
    mesto: str = ""
    kraj: str = ""
    zeme: str = ""
    zdroj: str = ""
    autor: str = ""
    prava: str = ""
    nalehavost: str = ""
    instrukce: str = ""              # IPTC Special Instructions
    jazyk: str = ""                  # jazyk popisku (cs/sk/en/hu/ap = angličtina ve stylu AP), prázdné = jazyk popisků z nastavení
    dalsi: dict = field(default_factory=dict)   # další pole z PM šablony: {"XMP-photoshop:Headline": "…"}
    dresy: bool = False              # sportovní popisek – číst čísla dresů (týmy se doplní při focení)

    def pole(self):
        return {"mesto": self.mesto, "kraj": self.kraj, "zeme": self.zeme, "zdroj": self.zdroj,
                "autor": self.autor, "prava": self.prava, "nalehavost": self.nalehavost, "instrukce": self.instrukce}

    @property
    def cisla_dresu(self):
        return bool(self.tymy)


POLE_AKCE = {"MESTO": "mesto", "KRAJ": "kraj", "ZEME": "zeme", "ZDROJ": "zdroj", "AUTOR": "autor",
             "COPYRIGHT": "prava", "NALEHAVOST": "nalehavost", "INSTRUKCE": "instrukce"}
KLICE = {"CISLA_DRESU", "JAZYK", "DALSI_POLE", "MESTO", "KRAJ", "ZEME", "ZDROJ", "AUTOR", "COPYRIGHT", "NALEHAVOST", "INSTRUKCE", "VERZE_AKCE", "POPISEK", "FORMAT_JMENA", "ZLEVA", "SPOJKA", "SKUPINY", "TYMY", "KLICOVA_SLOVA", "PREPSAT_POPISEK"}
_KLIC_RE = re.compile(r"^([A-Z_]+):\s*(.*)$")


def _seznam(s):
    return [x.strip() for x in re.split(r"[,;]", s) if x.strip()]


def nacti_akci(cesta: Path) -> Akce:
    a = Akce(nazev=cesta.stem, soubor=cesta)
    sekce, obsah = None, {}
    for radek in cesta.read_text(encoding="utf-8-sig").splitlines():
        m = _KLIC_RE.match(radek.strip())
        if m and m.group(1) in KLICE:
            sekce = m.group(1)
            obsah[sekce] = [m.group(2)] if m.group(2) else []
            continue
        if radek.strip().startswith("#") or sekce is None:
            continue
        obsah[sekce].append(radek)

    def text(k):
        return "\n".join(obsah.get(k, [])).strip()

    a.popisek = text("POPISEK")
    if text("FORMAT_JMENA"):
        a.format_jmena = text("FORMAT_JMENA")
    if "ZLEVA" in obsah:
        a.zleva = text("ZLEVA")
    if text("SPOJKA"):
        a.spojka = text("SPOJKA")
    if text("SKUPINY"):
        a.skupiny = _seznam(text("SKUPINY"))
    a.klicova_slova = _seznam(text("KLICOVA_SLOVA"))
    for klic, atr in POLE_AKCE.items():
        setattr(a, atr, text(klic))
    a.dresy = text("CISLA_DRESU").lower() in ("ano", "a", "yes", "1", "true")
    if text("JAZYK").lower() in ("cs", "sk", "en", "hu", "ap"):
        a.jazyk = text("JAZYK").lower()
    from .metadata import platny_tag
    for r in obsah.get("DALSI_POLE", []):
        if " = " in r:
            tag, hod = r.split(" = ", 1)
            tag = tag.strip()
            if platny_tag(tag):
                a.dalsi[tag] = hod.strip()
    if text("VERZE_AKCE") and text("PREPSAT_POPISEK"):
        a.prepsat_popisek = text("PREPSAT_POPISEK").lower() in ("ano", "a", "yes", "1", "true")
    # akce ze starších verzí (bez VERZE_AKCE) měly „ne“ jen jako výchozí hodnotu -> platí nové „ano“
    for r in obsah.get("TYMY", []):
        r = r.strip()
        if not r:
            continue
        if "=" in r:
            k, b = (s.strip() for s in r.split("=", 1))
        else:
            k, b = r, ""
        a.tymy.append((k, b))
    return a


def uloz_akci(a: Akce, cesta: Path):
    radky = [
        f"# Akce: {a.nazev}",
        "VERZE_AKCE: 2",
        "# Do popisku napiš %JMENA% tam, kam mají přijít jména.",
        "# Text v [[ ]] se vynechá, když nikdo nebude rozpoznán.",
        "POPISEK:", a.popisek, "",
        f"FORMAT_JMENA: {a.format_jmena}",
        f"ZLEVA: {a.zleva}",
        f"SPOJKA: {a.spojka}",
        f"SKUPINY: {', '.join(a.skupiny)}",
        "TYMY:",
    ]
    radky += [f"{k} = {b}" for k, b in a.tymy]
    radky += ["", f"KLICOVA_SLOVA: {', '.join(a.klicova_slova)}",
              f"PREPSAT_POPISEK: {'ano' if a.prepsat_popisek else 'ne'}", "",
              "# Údaje do fotky (jako v Photo Mechanicu)"]
    radky += [f"{klic}: {getattr(a, atr)}" for klic, atr in POLE_AKCE.items()]
    radky += [f"JAZYK: {a.jazyk}", f"CISLA_DRESU: {'ano' if (a.dresy or a.tymy) else 'ne'}"]
    if a.dalsi:
        radky += ["# Další pole (z šablony Photo Mechanicu): TAG = hodnota", "DALSI_POLE:"]
        radky += [f"{k} = {' '.join(str(v).replace(chr(10), ' ').split())}" for k, v in a.dalsi.items() if str(v).strip()]
    radky += [""]
    zapis_atomicky(cesta, "\n".join(radky))


def cesta_akce(nazev) -> Path:
    """Soubor popisku pro fotky, které podle něj vznikly – i když ho fotograf mezitím smazal."""
    p = AKCE / f"{nazev}.txt"
    if nazev and not p.exists() and (AKCE_SMAZANE / p.name).is_file():
        return AKCE_SMAZANE / p.name
    return p


def seznam_akci():
    if not AKCE.exists():
        return []
    return sorted((p for p in AKCE.glob("*.txt") if not p.name.startswith(".")),
                  key=lambda p: p.name.lower())


_ZNACKA = re.compile(r"(?:<|%|#)\s*(JMENA|DATUM|MESTO)\s*(?:>|%|#)", re.I)


ZNACKY_PEVNE = ("<>", "%%", "##")
ZNAKY_VLASTNI = "$@*§^~|+=!&?«»"


def platne_znacky(z):
    """Styl značek: <> %% ## nebo vlastní dvojice znaků (např. $$, «», @@)."""
    z = str(z or "")
    return z in ZNACKY_PEVNE or (len(z) == 2 and all(c in ZNAKY_VLASTNI for c in z))


def _vzor_znacek():
    z = str(nacti_nastaveni().get("ZNACKY", "<>") or "<>")
    if z in ZNACKY_PEVNE or not platne_znacky(z):
        return _ZNACKA
    otv, zav = re.escape(z[0]), re.escape(z[1])
    return re.compile(rf"(?:<|%|#|{otv})\s*(JMENA|DATUM|MESTO)\s*(?:>|%|#|{zav})", re.I)


def normalizuj_znacky(text):
    """Značky v popisku lze psát <JMENA>, %JMENA%, #JMENA# i vlastním stylem – uvnitř programu se používá %JMENA%."""
    return _vzor_znacek().sub(lambda m: f"%{m.group(1).upper()}%", text or "")


_ZNACKA_JMENA = re.compile(r"(?:<|%|#|\{)\s*(jmeno|jméno|popis|funkce|klub|cislo|číslo|strana|pm|kod|kód)\s*(?:>|%|#|\})", re.I)
_ZNACKA_JMENA_MAPA = {"jméno": "jmeno", "funkce": "popis", "číslo": "cislo", "kód": "kod"}


_PREDLOZKA_ZNACKY = re.compile(r"(?:<|%|#|\{)\s*(z|ze|zo|od|from|of)\s+(klub|strana)\s*(?:>|%|#|\})", re.I)


def normalizuj_format(text):
    """Formát jména: <jmeno> z <klub>, %jmeno%, #jmeno# i {jmeno} → vnitřní {jmeno}.
    Předložka omylem uvnitř značky („<z klub>“) se vytáhne ven: „z {klub}“ – jinak by se zapsala doslova."""
    def zam(m):
        k = m.group(1).lower()
        return "{" + _ZNACKA_JMENA_MAPA.get(k, k) + "}"
    text = _PREDLOZKA_ZNACKY.sub(lambda m: m.group(1) + " {" + m.group(2).lower() + "}", text or "")
    return _ZNACKA_JMENA.sub(zam, text)


_ROZLISENI = re.compile(r"\s*\([^()]*\)\s*$")


def bez_rozliseni(jmeno: str) -> str:
    """2.9.0 – jmenovci: „Jakub Lev (Plzeň)“ → „Jakub Lev“. Poznámka v závorce na konci jména slouží jen
    k rozlišení dvou lidí se stejným jménem v databázi; do popisku, metadat ani do Photo Mechanicu nejde."""
    s = str(jmeno or "")
    t = _ROZLISENI.sub("", s).strip()
    return t if len(t.split()) >= 1 and t else s


@functools.lru_cache(maxsize=1 << 16)
def normalizuj(s: str) -> str:
    """Klíč jména (NFC, bez nadbytečných mezer, casefold). Audit 6 S: mezipaměť – správa databáze volá
    normalizuj statisíckrát na stejná jména (soupisky, kódy PM, složky osob); funkce je čistá."""
    import unicodedata
    # NFC: macOS posílá názvy souborů s rozloženou diakritikou (NFD) – „Vít“ z Finderu = „Vít“ z klávesnice (2.8.4)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip().casefold()


_MALE = {"ml.", "st.", "von", "van", "der", "de", "da", "di", "la", "le", "du"}
_RIMSKE = {"II", "III", "IV", "VI", "VII", "VIII"}


def _velke_pismeno(slovo):
    if slovo.lower() in _MALE:
        return slovo.lower()
    if slovo in _RIMSKE:
        return slovo
    return "-".join(c[:1].upper() + c[1:].lower() for c in slovo.split("-"))


def jmeno_prijmeni(text):
    """Sjednotí zápis na „Jméno Příjmení“:
    „NOVÁK Jan“ -> „Jan Novák“, „novák jan“ -> „Novák Jan“ (pořadí nelze poznat), „JAN NOVÁK“ -> „Jan Novák“."""
    import unicodedata
    casti = " ".join(unicodedata.normalize("NFC", str(text or "")).split()).split(" ")
    if casti == [""]:
        return ""
    velka = [sum(ch.isalpha() for ch in c) > 1 and c.isupper() and c not in _RIMSKE and not c.endswith(".")
             for c in casti]
    if all(velka) or all(c.islower() for c in casti if c.lower() not in _MALE):
        return " ".join(_velke_pismeno(c) for c in casti)
    if any(velka):
        # konvence soupisek: PŘÍJMENÍ velkými písmeny -> přesunout na konec
        pripony = {"ml.", "st.", "jr.", "sr."}
        prijmeni, jmena, konec = [], [], []
        for i, (c, v) in enumerate(zip(casti, velka)):
            if c.lower() in pripony:
                konec.append(c.lower())
            elif v or (c.lower() in _MALE and i + 1 < len(casti) and velka[i + 1]):
                prijmeni.append(_velke_pismeno(c))           # i předložka „van/von/de“ před příjmením
            else:
                jmena.append(c)
        return " ".join(jmena + prijmeni + konec)
    return " ".join(casti)


# ---------------------------------------------------------------- jazyk popisků
JAZYKY_POPISKU = ("cs", "sk", "en", "hu")


def jazyk_popisku():
    """V jakém jazyce fotograf popisuje (nezávisle na jazyce menu). Prázdné nastavení = jazyk aplikace."""
    n = nacti_nastaveni()
    j = str(n.get("JAZYK_POPISKU") or n.get("JAZYK") or "cs").strip().lower()
    return j if j in JAZYKY_POPISKU else "cs"


def jazyk_funkci(jazyk_akce=""):
    """Jazyk, ve kterém se berou funkce a jména osob pro danou akci (AP = angličtina)."""
    j = str(jazyk_akce or "").strip().lower()
    if j == "ap":
        return "en"
    return j if j in JAZYKY_POPISKU else jazyk_popisku()


import threading as _threading
ZAMEK_DB = _threading.RLock()     # 2.8.4: jeden zámek pro všechny zápisy databáze (server i synchronizace)
_HLOUBKA = _threading.local()
# audit 2 B: počítadlo zápisů databáze mimo vlákno synchronizace – synchronizace podle něj pozná, že fotograf během
# slučování dat kolegů něco změnil (pak jeho změnu nesmí vydávat za „už nahranou“)
ZMENY_DB = {"n": 0, "sync": None}


def zaznamenej_zmenu():
    if _threading.get_ident() != ZMENY_DB["sync"]:
        ZMENY_DB["n"] += 1


def pod_zamkem(f):
    """Zápis databáze: pod zámkem a po dokončení (nejvnějšího) zápisu se kódy PM srovnají se soupiskami
    (kody.srovnej) – číslo, kód a text pro PM pak nikdy nezůstanou staré, ať zápis přišel odkudkoli."""
    import functools

    @functools.wraps(f)
    def obal(*a, **k):
        with ZAMEK_DB:
            h = getattr(_HLOUBKA, "n", 0)
            _HLOUBKA.n = h + 1
            if h == 0:
                zaznamenej_zmenu()
            try:
                return f(*a, **k)
            finally:
                _HLOUBKA.n = h
                if h == 0:
                    try:
                        from .kody import srovnej
                        srovnej()
                    except Exception as e:          # srovnání nesmí shodit samotný zápis
                        try:
                            from .diagnostika import zapis_vyjimku
                            zapis_vyjimku("kody.srovnej", e)
                        except Exception:
                            pass
    return obal


def zapis_atomicky(cesta, text):
    """Zápis souboru tak, aby po pádu / výpadku proudu nezůstal useknutý: dočasný soubor + fsync + přejmenování."""
    import os
    import tempfile
    cesta = Path(cesta)
    if cesta.is_symlink():
        cesta = cesta.resolve()                 # odkaz zůstane odkazem, přepíše se cíl
    cesta.parent.mkdir(parents=True, exist_ok=True)
    try:
        prava = cesta.stat().st_mode & 0o7777   # stávající práva souboru zůstanou
    except OSError:
        maska = os.umask(0)
        os.umask(maska)
        prava = 0o666 & ~maska
    fd, tmp = tempfile.mkstemp(prefix="." + cesta.name + ".", suffix=".tmp", dir=str(cesta.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, prava)
        os.replace(tmp, cesta)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
