"""Kontrola kvality databáze (2.7.0) – pro záložku Úkoly v Editaci databáze.

Hledá v databázi osob (vlastní i sdílené od kolegů) to, co zhoršuje popisky nebo rozpoznávání:
podezřelá jména (překlep, CAPS, číslice, nesmysl), osoby bez skupiny, osoby bez jediné fotky tváře,
hráče týmového sportu bez klubu a dva hráče se stejným číslem ve stejném klubu (čtení dresů je pak
nejednoznačné). Nález, který správce označí „Je to v pořádku“, se přesune mezi skryté (místně) a jde vrátit.
"""
import json
import re

from . import nastaveni as N

SOUBOR_IGNOR = N.MEZIPAMET / "kvalita_v_poradku.json"
_POVOLENE = re.compile(r"^[^\W\d_]+(?:[ \-'.’]+[^\W\d_]+)*\.?$", re.UNICODE)


def _ignor():
    try:
        d = json.loads(SOUBOR_IGNOR.read_text(encoding="utf-8"))
        return set(d) if isinstance(d, list) else set()
    except Exception:
        return set()


def v_poradku(klic):
    s = _ignor()
    s.add(str(klic)[:200])
    _uloz_ignor(s)


def vrat(klic):
    """Skrytý nález znovu ukazovat."""
    s = _ignor()
    s.discard(str(klic)[:200])
    _uloz_ignor(s)


def _uloz_ignor(s):
    SOUBOR_IGNOR.parent.mkdir(parents=True, exist_ok=True)
    N.zapis_atomicky(SOUBOR_IGNOR, json.dumps(sorted(s)[-3000:], ensure_ascii=False))


def _problem_jmena(j):
    """Krátký důvod, proč jméno vypadá podezřele, nebo ''."""
    import unicodedata
    # 2.8.9: názvy složek na Macu (APFS) bývají rozložené (NFD: „e“ + háček) – háček je pro regex „ne-písmeno“,
    # takže „David Štěpánek“ vypadal jako „neobvyklé znaky“ (u stovek lidí)
    j = unicodedata.normalize("NFC", j)
    j = N.bez_rozliseni(j)          # 2.9.0: „Jakub Lev (Plzeň)“ – rozlišení jmenovců v závorce je v pořádku
    if j != " ".join(j.split()):
        return "mezery"
    if len(j) > 45:
        return "dlouhe"
    if re.search(r"\d", j):
        return "cislice"
    if re.search(r"(.)\1{3,}", j, re.IGNORECASE):
        return "opakovani"
    pismena = [c for c in j if c.isalpha()]
    if len(pismena) >= 4 and j.upper() == j:
        return "velka"
    if pismena and j.lower() == j:
        return "mala"
    if not _POVOLENE.match(j):
        divne = "".join(dict.fromkeys(c for c in j if not (c.isalpha() or c in " -'.’")))
        return "znaky:" + divne[:6] if divne else "znaky"
    if " " not in j and "-" not in j:
        return "jedno_slovo"
    return ""


def kontrola(limit=400):
    """Seznam nálezů [{"klic", "typ", "jmeno", "detail", "vaha"}], seřazený od nejzávažnějších."""
    from .databaze import Databaze, nacti_naucene
    from . import sporty as SPT
    db = Databaze()
    try:
        nau = nacti_naucene()
    except Exception:
        nau = {}
    ign = _ignor()
    out, skryte = [], []

    def pridej(typ, jmeno, detail="", vaha=1, klic=None):
        k = klic or f"{typ}|{jmeno}"
        # klíč se ukládá zkrácený (v_poradku), proto se i porovnává zkrácený
        (skryte if k[:200] in ign else out).append({"klic": k, "typ": typ, "jmeno": jmeno, "detail": detail, "vaha": vaha})

    cisla, kody = {}, {}
    mapa_kl = SPT.nacti_kluby()
    sport_kl = {}

    def sport(o):                                  # kód pro PM musí být jedinečný jen v rámci sportu
        kl = (o.klub or "").strip()
        if kl not in sport_kl:
            sport_kl[kl] = N.normalizuj(SPT.sport_klubu(kl, db, mapa_kl)[0] or "") if kl else ""
        return sport_kl[kl] or N.normalizuj(o.skupina or "")
    for k, o in db.osoby.items():
        if str(o.kod or "").strip():
            kody.setdefault((sport(o), str(o.kod).strip().upper()), []).append(o)
        duvod = _problem_jmena(o.jmeno)
        if duvod:
            pridej("jmeno", o.jmeno, duvod, 2 if duvod != "jedno_slovo" else 0)
        if not (o.skupina or "").strip():
            pridej("bez_skupiny", o.jmeno, "", 1)
        if not o.reference and not ((nau.get(k) or {}).get("plus")):
            pridej("bez_fotky", o.jmeno, "", 2)
        try:
            tymovy = SPT.typ_skupiny(o.skupina) == SPT.TYM
        except Exception:
            tymovy = False
        if tymovy and not (o.klub or "").strip():
            pridej("bez_klubu", o.jmeno, o.skupina, 1)
        if tymovy and (o.klub or "").strip() and str(o.cislo or "").strip():
            cisla.setdefault((N.normalizuj(o.klub), str(o.cislo).strip()), []).append(o)
    for (_kl, c), lide in cisla.items():
        if len(lide) > 1:
            jm = sorted(x.jmeno for x in lide)
            pridej("stejne_cislo", " · ".join(jm), f"{lide[0].klub}|{c}", 2, klic=f"stejne_cislo|{lide[0].klub}|{c}|{'|'.join(jm)}")
    # dva kluby JEDNOHO sportu se stejným písmenem pro PM = jedna srozumitelná zpráva místo desítek „stejný kód“
    from .pm import nacti_zkratky
    pismena = {}
    for kl, zk in nacti_zkratky().items():
        if (zk or "").strip() and (N.SOUPISKY / f"{kl}.csv").exists():
            sp = N.normalizuj(SPT.sport_klubu(kl, db, mapa_kl)[0] or "")
            pismena.setdefault((sp, zk.strip().upper()), []).append(kl)
    stret = set()
    for (sp, zk), kls in pismena.items():
        if len(kls) > 1:
            kls = sorted(kls)
            stret |= {(sp, x) for x in kls}
            pridej("stejna_zkratka", " · ".join(kls), zk, 2, klic=f"stejna_zkratka|{sp}|{zk}|{'|'.join(kls)}")
    for (sp, kod), lide in kody.items():           # kód pro Photo Mechanic (B12) smí mít v jednom sportu jen jeden člověk
        if len(lide) > 1:
            if all((sp, (x.klub or "").strip()) in stret for x in lide) and len({x.klub for x in lide}) > 1:
                continue                           # vysvětluje to „stejná zkratka klubů“ výše
            jm = sorted(x.jmeno for x in lide)
            pridej("stejny_kod", " · ".join(jm), kod, 2, klic=f"stejny_kod|{kod}|{'|'.join(jm)}")
    for sez in (out, skryte):
        sez.sort(key=lambda x: (-x["vaha"], x["typ"], x["jmeno"].casefold()))
    return {"nalezy": out[:limit], "celkem": len(out), "skryto": len(skryte), "skryte": skryte[:limit]}
