"""Sporty: typ skupiny (sport s týmy / sport jednotlivců / ostatní) a sport každého klubu.

- databaze/soupisky/.sporty.json   {klub: skupina}      – ke kterému sportu klub patří (sdílí se s kolegy)
- databaze/soupisky/.typy.json     {skupina: typ}       – typ vlastní skupiny (standardní mají typ dán)
Skupina = složka v databaze/tvare (Hokej, Tenis, Politici…), takže sport je jen druh skupiny.
"""
import json
import re
from collections import Counter

from .nastaveni import SOUPISKY, normalizuj

TYM, JEDNOTLIVCI, JINE = "tym", "jednotlivci", "jine"
TYPY = (TYM, JEDNOTLIVCI, JINE)
# standardní skupiny a jejich typ (název složky je česky, v aplikaci se překládá)
STANDARDNI = {
    "Politici": JINE, "Reportáž": JINE,
    "Hokej": TYM, "Fotbal": TYM, "Volejbal": TYM, "Para hokej": TYM,
    "Tenis": JEDNOTLIVCI, "Atletika": JEDNOTLIVCI, "Plavání": JEDNOTLIVCI,
}
NOVE_SPORTY_1815 = ("Tenis", "Atletika", "Para hokej", "Volejbal", "Plavání")

SOUBOR_KLUBY = SOUPISKY / ".sporty.json"
SOUBOR_TYPY = SOUPISKY / ".typy.json"


def _bezpecny(n):
    from .sprava import _cisty
    return _cisty(n)


def _cti(p):
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in d.items() if isinstance(v, str)} if isinstance(d, dict) else {}
    except Exception:
        return {}


def _zapis(p, d):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(dict(sorted(d.items())), ensure_ascii=False, indent=1), encoding="utf-8")


def nacti_kluby():
    return _cti(SOUBOR_KLUBY)


def uloz_kluby(d):
    _zapis(SOUBOR_KLUBY, {k: v for k, v in d.items() if k and v})


def nacti_typy():
    return {k: v for k, v in _cti(SOUBOR_TYPY).items() if v in TYPY}


def uloz_typy(d):
    _zapis(SOUBOR_TYPY, {k: v for k, v in d.items() if k and v in TYPY})


def typ_skupiny(skupina, typy=None):
    """tym / jednotlivci / jine. Vlastní nastavení má přednost, pak standardní skupiny, jinak „jine“."""
    if not skupina:
        return JINE
    typy = nacti_typy() if typy is None else typy
    n = normalizuj(skupina)
    for k, v in typy.items():
        if normalizuj(k) == n:
            return v
    for k, v in STANDARDNI.items():
        if normalizuj(k) == n:
            return v
    return JINE


def je_sport(skupina, typy=None):
    return typ_skupiny(skupina, typy) in (TYM, JEDNOTLIVCI)


def nastav_typ(skupina, typ):
    if typ not in TYPY:
        raise ValueError(typ)
    d = nacti_typy()
    d = {k: v for k, v in d.items() if normalizuj(k) != normalizuj(skupina)}
    if STANDARDNI.get(skupina) != typ:
        d[skupina] = typ
    uloz_typy(d)


def sport_klubu(klub, db=None, mapa=None):
    """(sport, odhad): nastavený sport klubu, jinak nejčastější sportovní skupina jeho hráčů."""
    mapa = nacti_kluby() if mapa is None else mapa
    n = normalizuj(klub)
    for k, v in mapa.items():
        if normalizuj(k) == n:
            v = _bezpecny(v)
            return (v, False) if v else ("", False)
    if db is not None:
        typy = nacti_typy()
        c = Counter(o.skupina for o in db.osoby.values() if o.klub == klub and o.skupina and je_sport(o.skupina, typy))
        if c:
            return c.most_common(1)[0][0], True
    return "", False


# názvy sportů i ve vlastních skupinách („Hokej ženy“, „Házená“); složené dřív než obecné
_DRUHY = [(re.compile(v), d) for v, d in (
    (r"para ?hokej|sledge", "para hokej"), (r"pozemn\w* hokej", "pozemní hokej"), (r"hokejbal", "hokejbal"), (r"florbal|floorball", "florbal"),
    (r"hokej|hockey|jegkorong", "hokej"), (r"americk\w* f[ou]t", "americký fotbal"), (r"futsal", "futsal"), (r"fotbal|futbal|football|labdarug", "fotbal"),
    (r"volejbal|volleyball|roplabda", "volejbal"), (r"hazena|hadzana|handball|kezilabda", "házená"), (r"basket|kosarlabda", "basketbal"),
    (r"\btenis", "tenis"), (r"atletik", "atletika"), (r"plavan", "plavání"), (r"r[au]gby", "ragby"), (r"base?ball", "baseball"))]
_PRIBUZNE = ({"fotbal", "futsal"}, {"hokej", "hokejbal"})          # hráči mezi nimi opravdu přecházejí


def _druh(sport):
    from .kody import bez_diakritiky
    s = bez_diakritiky(sport).casefold()
    return next((d for v, d in _DRUHY if v.search(s)), "")


def sport_z_nazvu(klub):
    """„HC Olomouc“ -> Hokej, „1. FC Slovácko“ -> Fotbal; SK, TJ a podobné sport neprozradí. Jen odhad."""
    from .kody import bez_diakritiky
    slova = set(re.findall(r"[a-z0-9]+", bez_diakritiky(klub).casefold()))
    fotbal, hokej = slova & {"fc", "fk", "mfk", "sfc", "afc"}, slova & {"hc", "hk"}
    return "Fotbal" if fotbal and not hokej else "Hokej" if hokej and not fotbal else ""


def porovnej_sporty(a, b):
    """Dvojice (sport, jen odhad podle názvu klubu) -> „stejny“ | „jiny“ (určitě) | „asi_jiny“ | „“ (nejde poznat)."""
    (sa, oa), (sb, ob) = a, b
    if not sa or not sb:
        return ""
    if normalizuj(sa) == normalizuj(sb):
        return "stejny"
    da, db_ = _druh(sa), _druh(sb)
    if (oa or ob) and {da, db_} != {"hokej", "fotbal"}:       # „HC“ může být i házená
        return "stejny" if da and da == db_ else ""
    return "jiny" if da and db_ and da != db_ and {da, db_} not in _PRIBUZNE else "asi_jiny"


def nastav_sport_klubu(klub, sport):
    d = {k: v for k, v in nacti_kluby().items() if normalizuj(k) != normalizuj(klub)}
    if sport:
        d[klub] = sport
    uloz_kluby(d)


def prejmenuj_klub(stary, novy, sloucit=False):
    d = nacti_kluby()
    s = next((v for k, v in d.items() if normalizuj(k) == normalizuj(stary)), None)
    d = {k: v for k, v in d.items() if normalizuj(k) != normalizuj(stary)}
    if s and not (sloucit and any(normalizuj(k) == normalizuj(novy) for k in d)):
        d[novy] = s
    uloz_kluby(d)


def smaz_klub(klub):
    uloz_kluby({k: v for k, v in nacti_kluby().items() if normalizuj(k) != normalizuj(klub)})


def prejmenuj_skupinu(stara, nova):
    """Přejmenování / sloučení skupiny: kluby i typ jdou s ní."""
    d = nacti_kluby()
    if any(normalizuj(v) == normalizuj(stara) for v in d.values()):
        uloz_kluby({k: (nova if normalizuj(v) == normalizuj(stara) else v) for k, v in d.items()})
    t = nacti_typy()
    typ = typ_skupiny(stara, t)                      # i standardní typ (Hokej → týmy) jde s novým názvem
    cil_ma = any(normalizuj(k) == normalizuj(nova) for k in t) or any(normalizuj(k) == normalizuj(nova) for k in STANDARDNI)
    t = {k: v for k, v in t.items() if normalizuj(k) != normalizuj(stara)}
    if not cil_ma and typ != JINE:
        t[nova] = typ
    uloz_typy(t)


def smaz_skupinu(skupina):
    d = nacti_kluby()
    if any(normalizuj(v) == normalizuj(skupina) for v in d.values()):
        uloz_kluby({k: v for k, v in d.items() if normalizuj(v) != normalizuj(skupina)})
    uloz_typy({k: v for k, v in nacti_typy().items() if normalizuj(k) != normalizuj(skupina)})


def dopln(kluby=None, typy=None):
    """Doplní údaje od kolegů (sdílení) – co už mám, zůstává. Vrací počet doplněných."""
    n = 0
    if isinstance(kluby, dict):
        d = nacti_kluby()
        for k, v in kluby.items():
            k, v = (_bezpecny(k), _bezpecny(v)) if isinstance(k, str) and isinstance(v, str) else ("", "")
            if k and v and not any(normalizuj(x) == normalizuj(k) for x in d):
                d[k] = v
                n += 1
        if n:
            uloz_kluby(d)
    if isinstance(typy, dict):
        t, m = nacti_typy(), 0
        for k, v in typy.items():
            k = _bezpecny(k) if isinstance(k, str) else ""
            if k and v in TYPY and not any(normalizuj(x) == normalizuj(k) for x in t):
                t[k] = v
                m += 1
        if m:
            uloz_typy(t)
        n += m
    return n
