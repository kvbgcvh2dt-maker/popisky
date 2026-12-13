"""Hledání stejných lidí zapsaných různě: bez diakritiky, obráceně (Babiš Andrej), s překlepem.
Jména se porovnávají „naslepo“ a pokud mají oba lidé fotky, ověří se i podobnost tváří.
Nic se neslučuje samo – správce rozhodne (Jan Novák a Jana Nováková jsou dva lidé)."""
import unicodedata

import numpy as np

from .databaze import Databaze
from .nastaveni import normalizuj


def klic_jmena(jmeno):
    """„Babiš  Andrej“, „andrej babis“ → „andrej babis“ (bez diakritiky, slova seřazená)."""
    t = unicodedata.normalize("NFKD", str(jmeno or ""))
    t = "".join(c for c in t if not unicodedata.combining(c)).casefold()
    t = "".join(c if c.isalnum() else " " for c in t)
    return " ".join(sorted(t.split()))


def _vzdalenost(a, b, limit=3):
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    pred = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        ted = [i]
        for j, cb in enumerate(b, 1):
            ted.append(min(pred[j] + 1, ted[j - 1] + 1, pred[j - 1] + (ca != cb)))
        pred = ted
    return pred[-1]


def _podobne(a, b):
    """Duvod podobnosti nebo None."""
    ka, kb = klic_jmena(a), klic_jmena(b)
    if not ka or not kb:
        return None
    if ka == kb:
        return "stejne"
    if min(len(ka), len(kb)) >= 8 and _vzdalenost(ka, kb, 2) <= (1 if min(len(ka), len(kb)) < 12 else 2):
        return "preklep"
    return None


def vsechna_jmena(db=None):
    db = db or Databaze()
    out = {k: o.jmeno for k, o in db.osoby.items()}
    return out


def podobna_jmena(jmeno, db=None):
    """Pro „Nemyslíš…?“ při zakládání osoby."""
    k = normalizuj(jmeno)
    return [j for kk, j in vsechna_jmena(db).items() if kk != k and _podobne(jmeno, j)][:5]


def _tvare(db, klice):
    try:
        from .tvare import TvarovyModel
        ref, _p = db.reference_embeddingy(TvarovyModel())
    except Exception:
        return {}
    out = {}
    for k in klice:
        if k in ref and len(ref[k]):
            m = ref[k].mean(axis=0)
            out[k] = m / (np.linalg.norm(m) + 1e-9)
    return out


def najdi(ignorovat=None):
    from .synchronizace import nacti_stav
    db = Databaze()
    ignorovat = ignorovat if ignorovat is not None else set(map(tuple, nacti_stav().get("nejsou_duplicity", [])))
    jm = sorted(vsechna_jmena(db).items())
    pary = []
    for i in range(len(jm)):
        for j in range(i + 1, len(jm)):
            duvod = _podobne(jm[i][1], jm[j][1])
            if duvod and tuple(sorted((jm[i][0], jm[j][0]))) not in ignorovat:
                pary.append((jm[i], jm[j], duvod))
    if not pary:
        return []
    tv = _tvare(db, {k for p in pary for k, _j in p[:2]})
    out = []
    for (ka, a), (kb, b), duvod in pary:
        sim = float(tv[ka] @ tv[kb]) if ka in tv and kb in tv else None
        oa, ob = db.osoby.get(ka), db.osoby.get(kb)
        out.append({"a": a, "b": b, "duvod": duvod, "tvare": None if sim is None else round(sim, 2),
                    "fotek_a": len(oa.reference) if oa else 0, "fotek_b": len(ob.reference) if ob else 0})
    # nejdřív ty, kde se shodují i tváře
    out.sort(key=lambda x: -(x["tvare"] if x["tvare"] is not None else 0.3))
    return out[:100]


def nejsou_stejni(a, b):
    from .synchronizace import STAV_ZAMEK, _uloz_stav, nacti_stav
    with STAV_ZAMEK:
        s = nacti_stav()
        par = sorted((normalizuj(a), normalizuj(b)))
        seznam_ = [list(x) for x in s.get("nejsou_duplicity", []) if list(x) != par] + [par]
        s["nejsou_duplicity"] = seznam_[-1000:]
        _uloz_stav(s)
