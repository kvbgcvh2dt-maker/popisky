"""Série snímků (2.9.1): neurčená tvář se porovná s lidmi poznanými na snímcích pořízených do 2 sekund.

Na sousedním snímku má tentýž člověk skoro stejný výraz, úhel i světlo, takže se podobá víc než své fotce
v databázi. Jméno se zapíše jen při velké podobnosti s velkým náskokem před ostatními lidmi ze série, menší
podobnost dá jen návrh. Je to odhad: program se z něj nikdy neučí a sám se z něj dál neodvozuje."""
import json
import time

import numpy as np

from . import nastaveni as N
from .i18n import _

OKNO_S = 2.0


def _cas(z):
    try:
        return time.mktime(time.strptime(str(z.get("datum") or "")[:19].replace("-", ":", 2), "%Y:%m:%d %H:%M:%S"))
    except (ValueError, OverflowError):
        return None


def _zepredu(s):
    """Helmy z profilu se podobají navzájem (změřeno: dva různí hráči z boku 0,69) – do porovnání nepatří."""
    from .tvare import proc_neucit
    try:
        return not proc_neucit(*(s.get("po") or (None, None))[:2])
    except (TypeError, ValueError):
        return False


def _urcene(z):
    """Lidé, kteří můžou být vzorem: určení ručně nebo bez pochyb – ne odvození ze série."""
    from .zpracovani import emb_dekod
    out = []
    for s in z.get("subjekty", []):
        if not s.get("osoba") or not s.get("e") or s.get("ignorovat") or s.get("problem") or not _zepredu(s):
            continue
        if s.get("rucne") or s.get("typ") == "tvar" or s.get("vj"):
            out.append((s["osoba"], emb_dekod(s["e"])))
    return out


def _nejiste(z):
    return [s for s in z.get("subjekty", []) if s.get("hlavni") and s.get("e") and not s.get("osoba")
            and not s.get("rucne") and not s.get("ignorovat") and _zepredu(s)]


def dopln(p, akce_nazev, jen=None):
    """Projde fotky akce ke kontrole. p = rozpoznávač s galerií (kvůli „Není to on“ a prahům).
    jen: id záznamů, které se smí měnit (None = všechny). Vrací id změněných fotek."""
    from . import kontrola as K
    fotky = []
    for pth, z in list(K._zaznamy_s_cache()):
        if z.get("akce") == akce_nazev and z.get("m") == p.model.id and not z.get("publikum") and not z.get("ceka"):
            t = _cas(z)
            if t is not None:
                fotky.append((t, pth.stem, z))
    fotky.sort(key=lambda x: (x[0], x[1]))
    casy = [f[0] for f in fotky]
    import bisect
    zmenene = []
    urcene = {}
    for t, zid, z in fotky:
        if jen is not None and zid not in jen:
            continue
        odvozene = [s for s in z.get("subjekty", []) if s.get("typ") == "serie" and not s.get("rucne")]
        if not odvozene and not _nejiste(z):
            continue
        vzory = []
        for j in range(bisect.bisect_left(casy, t - OKNO_S), bisect.bisect_right(casy, t + OKNO_S)):
            zid2 = fotky[j][1]
            if zid2 == zid:
                continue
            if zid2 not in urcene:
                urcene[zid2] = _urcene(fotky[j][2])
            vzory += [(k, e, zid2) for k, e in urcene[zid2]]
        if not vzory and not odvozene:
            continue
        if _dopln_fotku(p, zid, vzory):
            zmenene.append(zid)
    return zmenene


def odvozene_od(zid):
    """Id fotek, na kterých je jméno odvozené ze série kolem fotky zid (po její opravě se musí ověřit znovu)."""
    from . import kontrola as K
    vse = [(pth.stem, z) for pth, z in list(K._zaznamy_s_cache())]
    z0 = next((z for i, z in vse if i == zid), None)
    t0 = _cas(z0) if z0 else None
    if t0 is None:
        return set()
    return {i for i, z in vse if i != zid and z.get("akce") == z0.get("akce")
            and any(s.get("typ") == "serie" and not s.get("rucne") for s in z.get("subjekty", []))
            and abs((_cas(z) or 0) - t0) <= OKNO_S}


def _dopln_fotku(p, zid, vzory):
    from . import kontrola as K
    from .zpracovani import emb_dekod
    with N.ZAMEK_DB:
        try:
            z = K.nacti(zid)                          # znovu pod zámkem: fotograf ji mohl mezitím vyřešit
        except (K.ChybaKontroly, OSError, ValueError):
            return False
        foto = K.cesta_fotky(z)
        if not foto.is_file():
            return False
        pred = json.dumps([[s.get("osoba"), s.get("navrh"), s.get("problem")] for s in z["subjekty"]])
        for s in z["subjekty"]:
            # vzor mezitím fotograf opravil (na sousedním snímku už ten člověk není) → odvozené jméno neplatí
            if s.get("typ") == "serie" and not s.get("rucne") and not any(k == s.get("osoba") for k, _e, _z in vzory):
                s.update(osoba=None, navrh=None, zdroj="", typ="", problem=_("neznámá osoba") if s.get("hlavni") else "")
        na_fotce = {s["osoba"] for s in z["subjekty"] if s.get("osoba")}
        moznosti = []
        for s in _nejiste(z):
            e = emb_dekod(s["e"])
            if p.model.je_sum(e):
                continue
            nej = {}
            for k, ev, _z2 in vzory:
                if len(ev) == len(e):
                    nej[k] = max(nej.get(k, -1.0), float(ev @ e))
            poradi = sorted(((sk, k) for k, sk in nej.items()), reverse=True)
            if not poradi:
                continue
            sk, k = poradi[0]
            druhy = poradi[1][0] if len(poradi) > 1 else 0.0
            if k in na_fotce or k not in p.db.osoby:
                continue
            if k in p.minus and float(np.max(p.minus[k] @ e)) > sk:
                continue                              # fotograf u podobné tváře řekl „Není to on“
            moznosti.append((sk, sk - druhy, k, s))
        for sk, naskok, k, s in sorted(moznosti, key=lambda x: -x[0]):
            if k in na_fotce:
                continue
            pp = float(s.get("pp") or 0.0)
            cislo = str(p.db.osoby[k].cislo or "")
            # jiný návrh z databáze nebo jiné přečtené číslo dresu mluví proti – rozhodne fotograf
            sporne = (s.get("navrh") and s["navrh"] != k) or (s.get("c") and s["c"] != cislo)
            if sk >= p.n["JISTA_SHODA"] + 0.10 + pp and naskok >= p.n["ODSTUP"] + 0.07 and not sporne:
                s.update(osoba=k, navrh=None, zdroj=_("série snímků"), typ="serie", problem="")
                na_fotce.add(k)
            elif sk >= p.n["JISTA_SHODA"] + pp and naskok >= p.n["ODSTUP"] and not s.get("navrh"):
                s.update(navrh=k, problem=_("nejistá shoda: možná {a}", a=p.jmeno(k)))
        if pred == json.dumps([[s.get("osoba"), s.get("navrh"), s.get("problem")] for s in z["subjekty"]]):
            return False
        K._prepis_fotku(z, foto)
        z["kontrola"] = [s["problem"] for s in z["subjekty"] if s.get("problem") and s.get("hlavni")] \
            + ([_("chybí funkce")] if z.get("chybi_funkce") and not z.get("funkce_ok") else [])
        K._uloz(z)
        return True
