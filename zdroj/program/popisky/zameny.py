"""Přehled záměn (2.9.1): koho si program s kým plete a která fotka tváře za to nejspíš může.

Zapisuje se při opravě jména v Kontrole nebo ve Photo Mechanicu (Učení). Jen na tomhle počítači."""
import base64
import json
import time

import cv2
import numpy as np

from . import nastaveni as N

SOUBOR = N.NAUCENE / "samo" / "zameny.json"
MAX = 1000
MIN_PODOBNOST = 0.30          # méně podobná fotka tváře záměnu nevysvětluje


def nacti():
    try:
        d = json.loads(SOUBOR.read_text(encoding="utf-8"))
        return [x for x in d if isinstance(x, dict) and x.get("spatne") and x.get("spravne")]
    except (OSError, ValueError, TypeError):
        return []


def _uloz(d):
    N.zapis_atomicky(SOUBOR, json.dumps(d[-MAX:], ensure_ascii=False, separators=(",", ":")))


def zapis(zameny):
    """[{spatne, spravne, zid, i, e, m}] – oprava jména nesmí kvůli přehledu nikdy selhat."""
    try:
        with N.ZAMEK_DB:
            d = nacti()
            for x in zameny:
                # druhá oprava téže tváře nahradí první
                d = [y for y in d if not (y.get("zid") == x["zid"] and y.get("i") == x["i"] and y["spatne"] == x["spatne"])]
                d.append(dict(x, cas=time.time()))
            _uloz(d)
    except Exception:
        pass


def skryj(spatne, spravne):
    a, b = N.normalizuj(spatne), N.normalizuj(spravne)
    with N.ZAMEK_DB:
        d = nacti()
        _uloz([x for x in d if (x["spatne"], x["spravne"]) != (a, b)])


_OTISKY = {}                  # (model, výřez) -> otisk; výřez se pod stejným názvem nemění


def _tvare_osoby(o, k, model, samo):
    """[(popis, otisk)] všech tváří, podle kterých program člověka poznává."""
    from .databaze import vyrezy_osoby
    from .diagnoza_uceni import _otisky_souboru
    from .samouceni import cesta
    out = [({"typ": "foto", "soubor": f}, e) for f, e in _otisky_souboru(o, model)]
    for typ, vid, p in [("vyrez", f.stem, f) for f in vyrezy_osoby(k, "plus")] + [("samo", v, cesta(v)) for v in samo.get(k, [])]:
        e = _OTISKY.get((model.id, vid))
        if e is None:
            img = cv2.imread(str(p)) if p else None
            if img is None:
                continue
            e = np.asarray(model.otisk_vyrezu(img), np.float32)
            e = _OTISKY[(model.id, vid)] = e / (np.linalg.norm(e) or 1.0)
        out.append(({"typ": typ, "id": vid}, e))
    return out


def prehled(limit=30, model=None):
    from . import samouceni
    from .databaze import Databaze
    d = nacti()
    if not d:
        return []
    db = Databaze()
    dvojice = {}
    for x in d:
        if x["spatne"] in db.osoby and x["spravne"] in db.osoby:
            dvojice.setdefault((x["spatne"], x["spravne"]), []).append(x)
    vyber = sorted(dvojice.items(), key=lambda kv: (-len(kv[1]), -max(y.get("cas", 0) for y in kv[1])))[:limit]
    if not vyber:
        return []
    if model is None:
        from .tvare import TvarovyModel
        model = TvarovyModel()
    samo = {}
    for x in samouceni.nacti():
        samo.setdefault(x["k"], []).append(x["vid"])
    out = []
    for (spatne, spravne), xs in vyber:
        tvare = _tvare_osoby(db.osoby[spatne], spatne, model, samo)
        hlasy = {}                                     # fotka tváře -> [podobnosti]: která byla záměnám nejblíž
        for x in xs:
            if x.get("m") != model.id or not x.get("e") or not tvare:
                continue
            e = np.frombuffer(base64.b64decode(x["e"]), np.float16).astype(np.float32)
            e = e / (np.linalg.norm(e) or 1.0)
            platne = [(float(t @ e), j) for j, (_p, t) in enumerate(tvare) if len(t) == len(e)]
            if platne:
                sk, j = max(platne)
                hlasy.setdefault(j, []).append(sk)
        pricina = None
        if hlasy:
            j = max(hlasy, key=lambda j: (len(hlasy[j]), max(hlasy[j])))
            if max(hlasy[j]) >= MIN_PODOBNOST:
                pricina = dict(tvare[j][0], podobnost=round(max(hlasy[j]), 2))
        posledni = max(xs, key=lambda y: y.get("cas", 0))
        out.append({"spatne": db.osoby[spatne].jmeno, "spravne": db.osoby[spravne].jmeno, "pocet": len(xs),
                    "posledni": posledni.get("cas", 0),
                    "tvar": [posledni["zid"], posledni["i"]] if (N.ZAZNAMY / f"{posledni['zid']}.json").exists() else None,
                    "pricina": pricina})
    return out


def prejmenuj(stary, novy):
    if stary == novy or not SOUBOR.exists():
        return
    with N.ZAMEK_DB:
        d = nacti()
        for x in d:
            for p in ("spatne", "spravne"):
                if x[p] == stary:
                    x[p] = novy
        _uloz([x for x in d if x["spatne"] != x["spravne"]])
