"""Import / export ve formátech, které zná Photo Mechanic.

- Šablona metadat (Metadata Template / IPTC Stationery Pad): soubor .XMP
- Code Replacements: textový soubor UTF-8, sloupce oddělené tabulátorem
"""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from xml.sax.saxutils import escape

from . import nastaveni as N
from .databaze import nacti_soupisku
from .nastaveni import KOREN, SOUPISKY, normalizuj

EXPORT = KOREN / "export"


def _bezpecny_nazev(s):
    return "".join(c for c in s if c not in '/\\:*?"<>|').strip() or "export"


# ------------------------------------------------------------ šablona XMP
def export_sablony(akce):
    """Uloží popisek, klíčová slova a údaje akce jako .XMP šablonu pro Photo Mechanic."""
    EXPORT.mkdir(exist_ok=True)
    cil = EXPORT / f"{_bezpecny_nazev(akce.nazev)}.XMP"
    e = lambda t: escape(t or "", {'"': "&quot;"})
    attr = []
    for k, tag in (("mesto", "photoshop:City"), ("kraj", "photoshop:State"), ("zeme", "photoshop:Country"),
                   ("zdroj", "photoshop:Source"), ("nalehavost", "photoshop:Urgency"),
                   ("instrukce", "photoshop:Instructions")):
        if getattr(akce, k):
            attr.append(f'   {tag}="{e(getattr(akce, k))}"')
    if akce.prava:
        attr.append('   xmpRights:Marked="True"')
    # další pole (Headline, Sublocation…) – jen jednoduchá textová pole se známým jmenným prostorem
    from .metadata import cista_hodnota, platny_tag
    NS = {"photoshop": "photoshop", "iptcCore": "Iptc4xmpCore", "iptcExt": "Iptc4xmpExt", "xmpRights": "xmpRights",
          "plus": "plus", "dc": "dc"}
    dalsi_el = []
    for tag, v in (akce.dalsi or {}).items():
        if not platny_tag(tag) or not cista_hodnota(v):
            continue
        skup, jm = tag[4:].split(":", 1)
        pref = NS[skup]
        if skup == "dc" and jm in ("Title",):
            dalsi_el.append(f'<dc:title><rdf:Alt><rdf:li xml:lang="x-default">{escape(cista_hodnota(v))}</rdf:li></rdf:Alt></dc:title>')
        elif jm == "SupplementalCategories":
            dalsi_el.append("<photoshop:SupplementalCategories><rdf:Bag>" + "".join(
                f"<rdf:li>{escape(x.strip())}</rdf:li>" for x in cista_hodnota(v).split(",") if x.strip())
                + "</rdf:Bag></photoshop:SupplementalCategories>")
        elif skup != "dc":
            attr.append(f'   {pref}:{jm}="{e(cista_hodnota(v))}"')
    slova = "".join(f"<rdf:li>{escape(s)}</rdf:li>" for s in akce.klicova_slova)
    autor = f"<dc:creator><rdf:Seq><rdf:li>{escape(akce.autor)}</rdf:li></rdf:Seq></dc:creator>" if akce.autor else ""
    prava = f'<dc:rights><rdf:Alt><rdf:li xml:lang="x-default">{escape(akce.prava)}</rdf:li></rdf:Alt></dc:rights>' if akce.prava else ""
    xmp = f"""<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about=""
    xmlns:dc="http://purl.org/dc/elements/1.1/"
    xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/"
    xmlns:xmpRights="http://ns.adobe.com/xap/1.0/rights/"
    xmlns:Iptc4xmpCore="http://iptc.org/std/Iptc4xmpCore/1.0/xmlns/"
    xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/"
    xmlns:plus="http://ns.useplus.org/ldf/xmp/1.0/"
{chr(10).join(attr)}>
   <dc:description><rdf:Alt><rdf:li xml:lang="x-default">{escape(akce.popisek)}</rdf:li></rdf:Alt></dc:description>
   <dc:subject><rdf:Bag>{slova}</rdf:Bag></dc:subject>
   {autor}{prava}{"".join(dalsi_el)}
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
<?xpacket end="w"?>
"""
    cil.write_text(xmp, encoding="utf-8")
    return cil


_MESICE = ("ledna|února|března|dubna|května|června|července|srpna|září|října|listopadu|prosince"
           "|januára|februára|marca|apríla|mája|júna|júla|augusta|septembra|októbra|novembra|decembra")
_MESICE_EN = "January|February|March|April|May|June|July|August|September|October|November|December"
_MESICE_HU = "január|február|március|április|május|június|július|augusztus|szeptember|október|november|december"
# „Na snímku (zleva) Jméno Příjmení (strana).“ ve všech jazycích aplikace
_NA_SNIMKU = re.compile(
    r"(Na snímku:?|Na snímke:?|Pictured:?|In the photo:?|A képen:?)\s*(\((?:zleva|zprava|zľava|sprava|from left|left to right|balról|jobbról)\)|zleva|zľava)?\s*"
    r"(?:Jméno\s+Příjmení|Meno\s+Priezvisko|First\s+Last|Name\s+Surname|Vezetéknév\s+Keresztnév|Keresztnév\s+Vezetéknév)\s*(\(([^)]*)\))?\s*\.?", re.I)
# audit 8 Z: popsaná fotka – za „Na snímku (zleva)“ jsou skutečná jména (z PersonInImage), ne „Jméno Příjmení“
_NA_SNIMKU_JMENA = re.compile(
    r"(Na snímku:?|Na snímke:?|Pictured:?|In the photo:?|A képen:?)\s*(\((?:zleva|zprava|zľava|sprava|from left|left to right|balról|jobbról)\)|zleva|zľava)?\s*"
    r"(?P<jm>[^.]+?)\s*(?:\.(?=\s|$)|$)", re.I)
_SPOJKY = {"na snímku": "a", "na snímke": "a", "pictured": "and", "in the photo": "and", "a képen": "és"}


def _datum_foceni(datum):
    """„2026:12:09 10:50:59“ / „2026-12-09T…“ → (2026, 12, 9), jinak None."""
    m = re.match(r"\s*(\d{4})[:\-](\d{2})[:\-](\d{2})", str(datum or ""))
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def _mesic_cislo(slovo):
    slovo = slovo.lower()
    for seznam in (_MESICE.split("|"), _MESICE_EN.lower().split("|"), _MESICE_HU.split("|")):
        if slovo in seznam:
            return seznam.index(slovo) % 12 + 1
    return None


_MESICE_AP = r"Jan\.|Feb\.|Aug\.|Sept\.|Oct\.|Nov\.|Dec\.|March|April|May|June|July"
_AP_ZKRATKY = {"jan": "January", "feb": "February", "aug": "August", "sept": "September", "oct": "October",
               "nov": "November", "dec": "December"}


def _jazyk_data(text):
    """Podle zápisu data odhadne styl data (cs, sk, en, hu, ap)."""
    t = text.lower()
    if re.match(r"\d{4}\.", t):
        return "hu"
    if re.search(r"(jan|feb|aug|sept|oct|nov|dec)\.|^(monday|tuesday|wednesday|thursday|friday|saturday|sunday),", t) or re.search(r"[a-z]+ \d{1,2}, \d{4}", t):
        return "ap"
    if re.search(_MESICE_EN.lower(), t):
        return "en"
    if re.search(_MESICE_HU, t):
        return "hu"
    if re.search("januára|februára|marca|apríla|mája|júna|júla|augusta|septembra|októbra|novembra|decembra", t):
        return "sk"
    return "cs"


def _nahrad_data(popisek, datum, vrat_jazyk=False):
    """Datum v textu nahradí značkou %DATUM% – ale když je známé datum focení, jen to, které mu odpovídá.
    („V ZOO se 8. listopadu narodilo mládě…“ na fotce z 9. prosince zůstane, jak je.)"""
    df = _datum_foceni(datum)
    nalezeno, styly = [], []

    def nahrad(m):
        d = m.groupdict()
        if d["m"].lower().rstrip(".") in _AP_ZKRATKY:
            d = dict(d, m=_AP_ZKRATKY[d["m"].lower().rstrip(".")])
        try:
            text = (int(d["r"]), _mesic_cislo(d["m"]), int(d["d"]))
        except (TypeError, ValueError):
            return m.group(0)
        styly.append(_jazyk_data(m.group(0)))       # styl data se pozná i z data, které zůstane (třeba EPA)
        if df is None or text == df:
            nalezeno.append(styly[-1])
            return "%DATUM%"
        return m.group(0)
    vzory = (rf"\b(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\s+)?(?P<m>{_MESICE_AP})\s+(?P<d>\d{{1,2}}),\s+(?P<r>\d{{4}})",
             rf"\b(?P<d>\d{{1,2}})\.\s*(?P<m>{_MESICE})\s+(?P<r>\d{{4}})",
             rf"\b(?P<d>\d{{1,2}})\s+(?P<m>{_MESICE_EN})\s+(?P<r>\d{{4}})",
             rf"\b(?P<m>{_MESICE_EN})\s+(?P<d>\d{{1,2}}),?\s+(?P<r>\d{{4}})",
             rf"\b(?P<r>\d{{4}})\.\s*(?P<m>{_MESICE_HU})\s+(?P<d>\d{{1,2}})\.")
    for v in vzory:
        popisek = re.sub(v, nahrad, popisek, flags=re.I)
    return (popisek, (nalezeno or styly or [None])[0]) if vrat_jazyk else popisek


def _jmena_na_znacku(popisek, osoby):
    """„… Na snímku (zleva) Jan Novák (brankář) a Petr Svoboda.“ + osoby z fotky -> zástupný text, aby
    preved_popisek poznal místo jmen a formát. Bez osob, nebo když tam žádná z nich není, se nic nemění."""
    from .kody import bez_diakritiky
    klic = lambda t: " ".join(bez_diakritiky(t).casefold().split())
    jmena = [klic(o) for o in osoby or [] if str(o or "").strip()]
    if not jmena:
        return popisek
    for m in _NA_SNIMKU_JMENA.finditer(popisek):
        cast = klic(m.group("jm"))
        if not any(j and j in cast for j in jmena):
            continue
        zbytek = re.sub(r"\([^)]*\)", " ", cast)
        for j in sorted(jmena, key=len, reverse=True):
            zbytek = zbytek.replace(j, " ")
        if [w for w in re.split(r"[\s,;]+", zbytek) if w and w not in ("a", "and", "es", "&", "-", "–")]:
            continue                       # ve větě je i jiný text než jména („… při oslavě gólu“) – nechat, jak je
        zavorka = re.search(r"\(([^)]*)\)", m.group("jm"))
        zastupce = "Jméno Příjmení" + (f" ({_zavorka_druh(zavorka.group(1))})" if zavorka else "")
        return popisek[:m.start("jm")] + zastupce + popisek[m.end("jm"):]
    return popisek


def _zavorka_druh(text):
    """Co je v závorce za jménem na popsané fotce: klub z databáze -> klub, strana osoby -> strana, jinak funkce."""
    from .databaze import Databaze
    t = " ".join(str(text or "").split()).split(",")[0].strip()
    try:
        db = Databaze()
        if db.najdi_klub(t):
            return "klub"
        if t and any(normalizuj(o.strana or "") == normalizuj(t) for o in db.osoby.values()):
            return "strana"
    except Exception:
        pass
    return "popis"


def preved_popisek(popisek, datum=None, osoby=None):
    """Převede běžný „vzorový“ popisek z PM na šablonu programu.
    „… 8. prosince 2026 … Na snímku (zleva) Jméno Příjmení (strana).“
      -> „… %DATUM% … [[Na snímku %JMENA%.]]“ + formát jména {jmeno} ({strana})"""
    vysledek = {"popisek": popisek}
    m = _NA_SNIMKU.search(popisek)
    if not m and osoby:
        popisek = _jmena_na_znacku(popisek, osoby)
        m = _NA_SNIMKU.search(popisek)
    if m:
        co = (m.group(4) or "").strip().lower()
        fmt = {"strana": "{jmeno} ({strana})", "party": "{jmeno} ({strana})", "párt": "{jmeno} ({strana})",
               "klub": "{jmeno} ({klub})", "tým": "{jmeno} ({klub})", "tím": "{jmeno} ({klub})", "club": "{jmeno} ({klub})",
               "team": "{jmeno} ({klub})", "csapat": "{jmeno} ({klub})",
               "funkce": "{popis} {jmeno}", "funkcia": "{popis} {jmeno}", "role": "{popis} {jmeno}",
               "tisztség": "{popis} {jmeno}", "": "{jmeno}"}.get(co, "{jmeno} ({popis})")
        vysledek["format_jmena"] = fmt
        if m.group(2):
            vysledek["zleva"] = m.group(2)
        uvod = m.group(1).rstrip(":")
        vysledek["spojka"] = _SPOJKY.get(uvod.lower(), "a")
        dvojtecka = ":" if m.group(1).endswith(":") else ""
        popisek = popisek[:m.start()] + f"[[{uvod}{dvojtecka} %JMENA%.]]" + popisek[m.end():]
    popisek, jaz = _nahrad_data(popisek, datum, vrat_jazyk=True)
    if jaz:
        vysledek["jazyk"] = jaz
    vysledek["popisek"] = re.sub(r"\s{2,}", " ", popisek).strip()
    return vysledek


def import_sablony(soubor: Path, et):
    """Načte popisek, klíčová slova a údaje (město, zdroj, autor…) z .XMP šablony nebo z popsané fotky."""
    m = et.precti(soubor)
    r = {"popisek": m["popisek"], "klicova_slova": m["klicova_slova"], "pole": m.get("pole", {})}
    try:
        r["dalsi"] = et.precti_dalsi(soubor)
    except Exception:
        r["dalsi"] = {}
    r.update(preved_popisek(m["popisek"], m.get("datum"), m.get("osoby")))
    mesto = str(r["pole"].get("mesto", "") or "").strip()
    if mesto and "%MESTO%" not in r["popisek"]:
        r["popisek"] = re.sub(rf"(?<!\w){re.escape(mesto)}(?!\w)", "%MESTO%", r["popisek"], count=1)
    return r


# ------------------------------------------------------------ můj výchozí popisek
MUJ_POPISEK = N.KOREN / "muj_popisek.json"
ZASTUPCI = {"cs": "Popis akce", "sk": "Popis akcie", "en": "Event description", "hu": "Esemény leírása"}
ZASTUPCE = ZASTUPCI["cs"]
# výchozí zvyklost: „Popis akce, 8. prosince 2026, Město. Na snímku (zleva) Jméno Příjmení (strana).“
_VYCHOZI = {
    "cs": ("[[Na snímku %JMENA%.]]", "(zleva)", "a", "Česká republika"),
    "sk": ("[[Na snímke %JMENA%.]]", "(zľava)", "a", "Slovensko"),
    "en": ("[[Pictured: %JMENA%.]]", "(from left)", "and", ""),
    "hu": ("[[A képen: %JMENA%.]]", "(balról)", "és", "Magyarország"),
}


def _jazyk():
    """Výchozí texty nového popisku jsou v jazyce popisků (ne v jazyce menu)."""
    from .nastaveni import jazyk_popisku
    j = jazyk_popisku()
    return j if j in _VYCHOZI else "cs"


def vychozi_popisek(j=None):
    j = j or _jazyk()
    na, zleva, spojka, zeme = _VYCHOZI[j]
    pole = {"nalehavost": "5"}          # země, kraj a zdroj nabídne okno z oblíbených / naposledy použitých
    return {"popisek": f"{ZASTUPCI[j]}, %DATUM%, %MESTO%. {na}", "format_jmena": "{jmeno} ({strana})",
            "zleva": zleva, "spojka": spojka, "pole": pole, "dalsi": {}, "jazyk": j, "vlastni": False,
            "zastupce": ZASTUPCI[j]}


VYCHOZI_POPISEK = vychozi_popisek("cs")


def muj_popisek():
    try:
        d = json.loads(MUJ_POPISEK.read_text(encoding="utf-8"))
        if d.get("popisek"):
            return {**vychozi_popisek(), **d, "vlastni": True}
    except Exception:
        pass
    return vychozi_popisek()


def _misto_na_znacku(r):
    """Pro výchozí popisek: konkrétní místo u data nahradí %MESTO%."""
    if "%MESTO%" not in r["popisek"]:
        # „…, %DATUM%, Kopřivnice.“ / „Kopřivnice, %DATUM% – …“ – místo stojí hned u data
        V = r"[A-ZÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ][\wáčďéěíňóřšťúůýž-]*"
        MISTO = rf"({V}(?:\s{V}){{0,2}}(?:\s(?:na|nad|pod|u)\s{V})?)"
        m = (re.search(rf"%DATUM%,\s*{MISTO}(?=[.,](?:\s|$)|$)", r["popisek"])
             or re.search(rf"^{MISTO},\s*%DATUM%\s*[–-]", r["popisek"]))
        if m:
            r["popisek"] = r["popisek"][:m.start(1)] + "%MESTO%" + r["popisek"][m.end(1):]
    return r


def nastav_muj_popisek(r):
    """Z importované šablony fotografa udělá jeho výchozí popisek pro nové akce.
    Text před datem (konkrétní akce) nahradí zástupcem „Popis akce“, konkrétní klíčová slova vynechá.
    Zdroj/autor/copyright doplní do Mých údajů, pokud tam ještě nejsou. Vrací (popisek, doplněné údaje)."""
    r = _misto_na_znacku(dict(r))
    popisek = r.get("popisek", "")
    i = popisek.find("%DATUM%")
    if i > 0:
        pred = popisek[:i].rstrip()
        oddel = re.search(r"[,–-]\s*$", pred)
        if oddel and pred[:oddel.start()].strip() and "%" not in pred[:oddel.start()]:
            popisek = ZASTUPCI[_jazyk()] + popisek[oddel.start():i].rstrip() + " " + popisek[i:]
    pole = {k: v for k, v in (r.get("pole") or {}).items() if k not in ("zdroj", "autor", "prava", "mesto") and v}
    d = {"popisek": re.sub(r"\s{2,}", " ", popisek).strip(), "format_jmena": r.get("format_jmena") or "{jmeno} ({popis})",
         "zleva": r.get("zleva", vychozi_popisek()["zleva"]), "spojka": r.get("spojka", vychozi_popisek()["spojka"]),
         "pole": pole, "dalsi": r.get("dalsi") or {}, "zastupce": ZASTUPCI[_jazyk()]}
    N.zapis_atomicky(MUJ_POPISEK, json.dumps(d, ensure_ascii=False, indent=1))
    doplneno = {}
    n = N.nacti_nastaveni()
    for k_pole, k_nas in (("zdroj", "MOJE_ZDROJ"), ("autor", "MOJE_AUTOR"), ("prava", "MOJE_PRAVA")):
        v = " ".join(str((r.get("pole") or {}).get(k_pole, "") or "").split())
        if v and not str(n.get(k_nas, "") or "").strip():
            N.nastav_hodnotu(k_nas, v)
            doplneno[k_nas] = v
    return muj_popisek(), doplneno


def smaz_muj_popisek():
    MUJ_POPISEK.unlink(missing_ok=True)
    return muj_popisek()


# ------------------------------------------------------------ code replacements
def export_kodu(kluby_zkratky, nazev=None, slozka=None, ulozit_zkratky=True, _srovnano=False):
    """kluby_zkratky: [(klub, zkratka)]. Vrátí cestu k .txt souboru.
    _srovnano: kódy už srovnal volající pod stejným zámkem (obnov_cr) – nesrovnávat znovu."""
    EXPORT.mkdir(exist_ok=True)
    if not _srovnano:
        try:                                  # 2.8.4: kódy podle soupisek (číslo, jméno) – nikdy staré
            from .kody import srovnej
            srovnej()
        except Exception:
            pass
    from .nastaveni import nacti_nastaveni
    z = nacti_nastaveni()["ZNAK_KODU"] or "="
    prvni = kluby_zkratky[0][1] if kluby_zkratky else "v"
    radky = [f"// Popisky – code replacements pro Photo Mechanic. V popisku piš {z}{prvni}17{z} (jméno) nebo {z}{prvni}17#2{z} (klub)."]
    for klub, zkr in kluby_zkratky:
        p = SOUPISKY / f"{klub}.csv"
        if not p.exists():
            continue
        radky.append(f"// {klub}")
        from .kody import kody_klubu, _text_pm
        zaz = kody_klubu(klub)
        z_pm = [o for o in zaz.get("osoby", []) if o.get("kod")]
        hotove = {normalizuj(o["jmeno"]) for o in z_pm}
        # audit 8 Z: hráč přidaný v aplikaci dostane stejnou podobu textu jako hráči z PM („Jan Novák z Vítkovic“)
        prip = str(zaz.get("pripona") or "").strip()
        for cislo, jmeno, _post in nacti_soupisku(p):      # post v soupisce = pozice (útočník), do textu nepatří
            if normalizuj(jmeno) not in hotove:
                radky.append(f"{zkr}{cislo}\t{_text_pm({'jmeno': jmeno}, prip)}\t{klub}")
        for o in z_pm:                    # původní texty a kódy z Photo Mechanicu (i trenéři bez čísla)
            kod = o["kod"] if o.get("cislo") is None or not o.get("cislo") else f"{zkr}{o['cislo']}"
            radky.append(f"{kod}\t{o.get('pm') or _text_pm(o, prip)}\t{klub}")
    # audit 2: dva kluby se stejným písmenem (např. „_Aktuální zápas“ V × V) by daly stejný kód dvakrát a PM by
    # vybral náhodně – platí první výskyt, další se zapíše jen jako poznámka (uživatele varuje Upravit popisek a Kvalita)
    videne, ciste = set(), []
    for r_ in radky:
        if r_.startswith("//") or "\t" not in r_:
            ciste.append(r_); continue
        k_ = r_.split("\t", 1)[0].casefold()
        if k_ in videne:
            ciste.append("// stejný kód už má jiný klub (změň zkratku): " + r_.replace("\t", " – "))
        else:
            videne.add(k_); ciste.append(r_)
    radky = ciste
    if ulozit_zkratky:
        z = nacti_zkratky()
        z.update(dict(kluby_zkratky))
        uloz_zkratky(z)
    nazev = nazev or (kluby_zkratky[0][0] if len(kluby_zkratky) == 1 else "soupisky")
    cil = (slozka or EXPORT) / f"{_bezpecny_nazev(nazev)} – code replacements.txt"
    obsah = "\n".join(radky) + "\n"
    try:
        if cil.exists() and cil.read_text(encoding="utf-8") == obsah:
            return cil                      # beze změny – PM nemusí nic znovu načítat
    except OSError:
        pass
    tmp = cil.with_name(cil.name + ".tmp")
    tmp.write_text(obsah, encoding="utf-8")
    tmp.replace(cil)                        # PM nikdy nenačte rozepsaný soubor
    return cil


# ------------------------------------------------------------ soubory pro PM, které se samy aktualizují
CR_SLOZKA = EXPORT / "Code replacements"
AKTUALNI_ZAPAS = "_Aktuální zápas"
_CR = {"casovac": None}
_CR_ZAMEK = __import__("threading").Lock()
_CR_CASOVAC = __import__("threading").Lock()   # 2.8.4: jen pro časovač – nesmí čekat na databázi


def obnov_cr():
    """Ve složce export/Code replacements udržuje soubor pro každý sport a pro každý klub s aktuálními
    zkratkami a soupiskami. Změna zkratky (V → VV), čísla dresu nebo soupisky se do nich promítne sama –
    v Photo Mechanicu stačí soubory jednou vybrat. Vrátí seznam souborů."""
    from . import sporty as SPT
    from .databaze import Databaze
    from .nastaveni import ZAMEK_DB
    with ZAMEK_DB, _CR_ZAMEK:                 # 2.8.4: pořadí vždy databáze → CR (jinak by se mohly zablokovat)
        # audit 6 S: kódy se srovnají jednou (dokud se mění) – dřív ještě dvakrát u každého z ~35 souborů
        # (v export_kodu a po něm v pod_zamkem), ~0,7 s držení zámku databáze 3 s po každé změně ve správě.
        # Zápis souborů CR kódy ani soupisky nemění, další srovnání by nic nezměnila.
        try:
            from .kody import srovnej
            for _i in range(5):
                if not srovnej():
                    break
                if _i == 0 and not getattr(N._HLOUBKA, "n", 0):
                    N.zaznamenej_zmenu()      # kódy PM se opravdu změnily (srovnej zapisuje bez pod_zamkem)
        except Exception:
            pass
        _hl = getattr(N._HLOUBKA, "n", 0)
        N._HLOUBKA.n = _hl + 1                # export_kodu (pod_zamkem) pak srovnej nevolá
        try:
            return _obnov_cr_telo(SPT, Databaze, _hl)
        finally:
            N._HLOUBKA.n = _hl


def _obnov_cr_telo(SPT, Databaze, _hl):
    # audit 8 R: zápis souborů CR (export/, mimo databázi) NENÍ změna dat pro synchronizaci – synchronizace sama
    # plánuje obnov_cr hned po opravách a počítadlo ZMENY_DB by jí pak pokaždé zakázalo posunout nahraný otisk
    # (moje data by se nahrávala po každé synchronizaci s daty kolegů). Skutečná změna kódů se počítá v kody.uloz.
    def export_kodu(*a, **k):
        return globals()["export_kodu"](*a, _srovnano=True, **k)
    zk = nacti_zkratky()
    kluby = sorted(p.stem for p in SOUPISKY.glob("*.csv"))
    if not kluby:
        return []
    CR_SLOZKA.mkdir(parents=True, exist_ok=True)
    (CR_SLOZKA / "Kluby").mkdir(exist_ok=True)
    db = Databaze()
    mapa = SPT.nacti_kluby()
    po_sportech, chci = {}, set()
    for kl in kluby:
        z = (zk.get(kl) or "").strip()
        if not z:
            continue
        po_sportech.setdefault(SPT.sport_klubu(kl, db, mapa)[0] or "", []).append((kl, z))
        chci.add(CR_SLOZKA / "Kluby" / f"{_bezpecny_nazev(kl)} – code replacements.txt")
        export_kodu([(kl, z)], slozka=CR_SLOZKA / "Kluby", ulozit_zkratky=False)
    for sp, pary in po_sportech.items():
        nazev = sp or "Bez sportu"
        # 2.8.4: dva kluby jednoho sportu se stejnou zkratkou by v souboru sportu měly stejné kódy (O12 dvakrát →
        # PM napíše náhodně jednoho z hráčů). Do souboru sportu jde jen první; druhý je ve svém souboru klubu
        # a Kvalita databáze hlásí, že je potřeba zkratku změnit.
        videne, bez_stretu = set(), []
        for kl, z in sorted(pary):
            if z.upper() in videne:
                continue
            videne.add(z.upper())
            bez_stretu.append((kl, z))
        pary = bez_stretu
        chci.add(CR_SLOZKA / f"{_bezpecny_nazev(nazev)} – code replacements.txt")
        export_kodu(pary, nazev=nazev, slozka=CR_SLOZKA, ulozit_zkratky=False)
    # „Aktuální zápas“: jen dva (nebo víc) týmy naposledy uložené akce s týmy – v PM stačí mít zapnutý
    # jen tenhle jeden soubor a kódy ostatních klubů se nepletou
    akt = CR_SLOZKA / f"{AKTUALNI_ZAPAS} – code replacements.txt"
    try:
        akce = sorted((p for p in N.seznam_akci()), key=lambda p: p.stat().st_mtime, reverse=True)
        for p in akce:
            a = N.nacti_akci(p)
            # tým akce i pod starším zápisem názvu (bez diakritiky / jiná velikost písmen) = klub z databáze
            tymy_ = list(dict.fromkeys(db.najdi_klub(k) or k for k, _b in a.tymy))
            pary = [(k, (zk.get(k) or "").strip()) for k in tymy_ if (zk.get(k) or "").strip()]
            if pary:
                radky_n = export_kodu(pary, nazev=AKTUALNI_ZAPAS, slozka=CR_SLOZKA, ulozit_zkratky=False)
                chci.add(radky_n)
                break
    except Exception:
        pass
    for f in list(CR_SLOZKA.glob("* – code replacements.txt")) + list((CR_SLOZKA / "Kluby").glob("* – code replacements.txt")):
        if f not in chci:                 # smazaný / přejmenovaný klub nebo sport
            f.unlink(missing_ok=True)
    return sorted(chci)


def obnov_cr_pozdeji(za=2.0):
    """Po změně (zkratka, soupiska, klub, synchronizace) – víc změn rychle za sebou = jedno přepsání."""
    import threading
    with _CR_CASOVAC:
        if _CR["casovac"]:
            _CR["casovac"].cancel()

        def beh():
            try:
                obnov_cr()
            except Exception as e:  # noqa: BLE001
                try:
                    from . import diagnostika as DG
                    DG.zapis_vyjimku("soubory pro PM", e)
                except Exception:
                    pass
        _CR["casovac"] = threading.Timer(za, beh)
        _CR["casovac"].daemon = True
        _CR["casovac"].start()


_KOD = re.compile(r"^([^\d\s]*)(\d{1,3})$")


def import_kodu(text, nazev_souboru="kódy"):
    """Z code replacement souboru vytvoří soupisky a kódy (viz kody.py)."""
    from .kody import import_kodu as _imp
    return _imp(text, nazev_souboru)


def cista_zkratka(z):
    """Zkratka klubu pro PM (audit 2 A): jen písmena, nejvýš 6. Číslice by se s číslem dresu slily (V1 + 7 = V17
    = jiný hráč), mezera, tabulátor nebo znak kódu (=) by rozbily soubor pro PM."""
    return "".join(c for c in str(z or "") if c.isalpha())[:6]


_BEZ_PISMEN = set("IOQ")            # I a O se pletou s číslicemi 1 a 0 (=I1=, =O10=), Q se špatně čte
_SLOVA_NAVIC = {"fc", "fk", "sk", "ac", "hc", "bk", "hk", "mfk", "sfc", "1", "praha", "ridera", "a", "s"}


def _kandidati_pismen(klub):
    """Písmena v pořadí, jak dobře vystihují klub: počáteční písmena výrazných slov (Slavoj Praha → S, P),
    pak další písmena těchto slov, nakonec zbytek abecedy (bez I, O, Q)."""
    from .kody import bez_diakritiky
    slova = [w for w in re.split(r"[^0-9A-Za-z]+", bez_diakritiky(klub).upper()) if w and w.lower() not in _SLOVA_NAVIC
             and not w.isdigit()] or [bez_diakritiky(klub).upper()]
    poradi = [w[0] for w in slova] + [c for w in slova for c in w[1:]] + list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    vysl = []
    for c in poradi:
        if "A" <= c <= "Z" and c not in _BEZ_PISMEN and c not in vysl:
            vysl.append(c)
    return vysl


def _prirazeni(cena):
    """Maďarská metoda: řádek i → sloupec (řádků ≤ sloupců), nejmenší součet cen. O(n²m), pro 26 klubů okamžitě."""
    n, m = len(cena), len(cena[0])
    INF = float("inf")
    u, v, p, way = [0] * (n + 1), [0] * (m + 1), [0] * (m + 1), [0] * (m + 1)
    for i in range(1, n + 1):
        p[0], j0 = i, 0
        minv, used = [INF] * (m + 1), [False] * (m + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], INF, 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = cena[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta; v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = way[j0]; p[j0] = p[j1]; j0 = j1
    vysl = [0] * n
    for j in range(1, m + 1):
        if p[j]:
            vysl[p[j] - 1] = j - 1
    return vysl


def navrh_zkratek(pevne=None, db=None):
    """Návrh jedinečných zkratek pro PM (2.8.5): každý klub jedno písmeno, jedinečné v rámci sportu (hokejový
    a fotbalový klub můžou mít stejné). Klub bez sportu musí být jedinečný úplně. Pevné (zadané uživatelem)
    zůstanou; současné jednopísmenné zkratky, které se nepletou, taky (i s velikostí písmene – kódy v PM se nemění).
    Když písmena dojdou, přidá se druhé. Sport jako v souborech pro PM (nastavený, jinak odhad podle hráčů).
    Vrátí seznam {klub, sport, nyni, nove, stret} seřazený po sportech (bez sportu nakonec); stret = zkratka
    se plete s jiným klubem (jen když to tak zadal uživatel)."""
    from . import sporty as SPT
    if db is None:
        try:
            from .databaze import Databaze
            db = Databaze()                        # audit 3 E: odhad sportu stejně jako obnov_cr a Databáze
        except Exception:
            db = None
    pevne = {k: cista_zkratka(v).upper() for k, v in (pevne or {}).items() if cista_zkratka(v)}
    kluby = sorted(p.stem for p in SOUPISKY.glob("*.csv") if not p.name.startswith("."))
    mapa = SPT.nacti_kluby()
    nazev_sportu = {k: SPT.sport_klubu(k, db, mapa)[0] or "" for k in kluby}
    sport = {k: normalizuj(v) if v else "" for k, v in nazev_sportu.items()}   # „Fotbal“ = „fotbal“ (jako Kvalita)
    jmeno_sportu = {}
    for k in kluby:
        jmeno_sportu.setdefault(sport[k], nazev_sportu[k])
    nyni = nacti_zkratky()
    nove, pouzite = {}, defaultdict(set)          # sport → použitá písmena ("" = bez sportu)

    def volne(sp, z):
        z = z.upper()
        if sp:
            return z not in pouzite[sp] and z not in pouzite[""]
        return not any(z in u for u in pouzite.values())

    def dej(k, z):
        nove[k] = z; pouzite[sport[k]].add(z.upper())

    for k in kluby:                                # 1. co zadal uživatel
        if k in pevne:
            dej(k, pevne[k])
    for k in kluby:                                # 2. současné jedno písmeno, pokud se nic neplete
        z = str(nyni.get(k) or "").strip()
        if k not in nove and len(z) == 1 and z.isalpha() and z.upper() not in _BEZ_PISMEN and volne(sport[k], z):
            dej(k, z)
    zbyva = [k for k in kluby if k not in nove]
    zbyva.sort(key=lambda k: (sport[k] == "", k))  # kluby bez sportu nakonec (musí se vyhnout všem)
    kand = {k: _kandidati_pismen(k) for k in zbyva}
    abc = [c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if c not in _BEZ_PISMEN]
    for sp in sorted({sport[k] for k in zbyva}, key=lambda x: (x == "", x)):   # 3. po sportech optimální přiřazení
        ks = [k for k in zbyva if sport[k] == sp]
        volna = [c for c in abc if volne(sp, c)]
        jedno = ks[:len(volna)]                     # víc klubů než písmen → zbytek dostane dvě
        if jedno:
            cena = [[kand[k].index(c) if c in kand[k] else 100 for c in volna] for k in jedno]
            for i, j in enumerate(_prirazeni(cena)):
                dej(jedno[i], volna[j])
        for k in ks[len(jedno):]:                   # dvě písmena: nejdřív různá (Zlín Bez → ZB, ne ZZ)
            dvojice = [a + b for a in kand[k] for b in kand[k] if a != b] + [a + a for a in kand[k]]
            dej(k, next((x for x in dvojice if volne(sp, x)), kand[k][0] * 2))
    stret = set()
    for k in kluby:
        for k2 in kluby:
            if k != k2 and nove[k].upper() == nove[k2].upper() and (sport[k] == sport[k2] or "" in (sport[k], sport[k2])):
                stret.add(k)
    poradi = sorted(kluby, key=lambda k: (sport[k] == "", sport[k], k))
    return [{"klub": k, "sport": jmeno_sportu[sport[k]], "nyni": str(nyni.get(k) or ""), "nove": nove[k], "stret": k in stret}
            for k in poradi]


def nacti_zkratky():
    import json
    from .nastaveni import cti_json
    return cti_json(SOUPISKY / ".zkratky.json")     # audit 8 S: neplatný soubor nesmí shodit Databázi ani Kontrolu


def uloz_zkratky(z):
    import json
    from .nastaveni import zapis_atomicky
    zapis_atomicky(SOUPISKY / ".zkratky.json", json.dumps(z, ensure_ascii=False, indent=1))


def _pod_zamkem(f):
    from .nastaveni import pod_zamkem
    return pod_zamkem(f)


for _jm in ("uloz_zkratky", "export_kodu"):        # 2.8.4: zápis zkratek a CR pod zámkem databáze
    globals()[_jm] = _pod_zamkem(globals()[_jm])
