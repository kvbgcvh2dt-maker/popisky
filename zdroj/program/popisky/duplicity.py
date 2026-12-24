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


def _podobne(a, b, ka=None, kb=None):
    """Duvod podobnosti nebo None. ka, kb = už spočítané klic_jmena(a), klic_jmena(b)."""
    ka = klic_jmena(a) if ka is None else ka
    kb = klic_jmena(b) if kb is None else kb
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
    k, ka = normalizuj(jmeno), klic_jmena(jmeno)        # klíč hledaného jména jen jednou (audit 6 S)
    return [j for kk, j in vsechna_jmena(db).items() if kk != k and _podobne(jmeno, j, ka)][:5]


def _tvare(db, klice):
    try:
        from .tvare import TvarovyModel
        # audit 6 S: otisky jen lidí z nalezených dvojic (dřív celá databáze – u nových fotek desítky sekund
        # detekce tváří při každém otevření Správy); mezipaměť ostatních zůstane beze změny
        ref, _p = db.reference_embeddingy(TvarovyModel(), jen=klice)
    except Exception:
        return {}
    out = {}
    for k in klice:
        if k in ref and len(ref[k]):
            m = ref[k].mean(axis=0)
            out[k] = m / (np.linalg.norm(m) + 1e-9)
    return out


_MAX_PREKLEP = 2          # _podobne: „preklep“ = vzdálenost nejvýš 2 (stejne = 0)


def _vypustky(t, n=_MAX_PREKLEP):
    """Všechny řetězce vzniklé vypuštěním nejvýš n znaků z t."""
    out, vrstva = {t}, {t}
    for _ in range(n):
        vrstva = {x[:i] + x[i + 1:] for x in vrstva for i in range(len(x))}
        out |= vrstva
    return out


def _kandidati(klice):
    """Dvojice indexů (i < j), které můžou mít vzdálenost klíčů nejvýš 2 (audit 6 S).
    Dva řetězce s editační vzdáleností ≤ k mají vždy společný řetězec, který z obou vznikne vypuštěním
    nejvýš k znaků (záměna = vypuštění v obou, vložení = vypuštění v druhém). Je to tedy nadmnožina
    všech dvojic, které _podobne uzná – každá se pak ověří původní funkcí, výsledek je stejný jako při
    porovnání každého s každým (1300 lidí = 840 000 dvojic, desítky sekund), jen za zlomek času."""
    index = {}
    for i, k in enumerate(klice):
        if not k:
            continue
        # překlep _podobne uzná jen u klíčů s aspoň 8 znaky; kratší můžou být jen „stejne“ (stačí klíč sám)
        for v in (_vypustky(k) if len(k) >= 8 else (k,)):
            index.setdefault(v, []).append(i)
    pary = set()
    for idx in index.values():
        if len(idx) > 1:
            for a in range(len(idx)):
                for b in range(a + 1, len(idx)):
                    pary.add((idx[a], idx[b]) if idx[a] < idx[b] else (idx[b], idx[a]))
    return sorted(pary)


def najdi(ignorovat=None):
    from .synchronizace import nacti_stav
    db = Databaze()
    ignorovat = ignorovat if ignorovat is not None else set(map(tuple, nacti_stav().get("nejsou_duplicity", [])))
    jm = sorted(vsechna_jmena(db).items())
    pary = []
    # stejné pořadí dvojic jako dřív (i, j vzestupně) – na něm závisí pořadí při stejné podobnosti tváří
    klice = [klic_jmena(x[1]) for x in jm]
    for i, j in _kandidati(klice):
        duvod = _podobne(jm[i][1], jm[j][1], klice[i], klice[j])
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
