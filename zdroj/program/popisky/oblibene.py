"""Oblíbené a naposledy použité hodnoty polí popisku (Město, Kraj, Země, Zdroj).

- Oblíbené si uživatel označí hvězdičkou – nabízejí se vždy jako první.
- Naposledy použité se ukládají samy při uložení popisku (posledních 12).
- U města si program pamatuje kraj a zemi, takže po výběru města je doplní sám.
- Nový popisek dostane kraj, zemi a zdroj z posledně uloženého popisku.
"""
import json
import threading

from . import nastaveni as N

SOUBOR = N.KOREN / "oblibene.json"
POLE = ("mesto", "kraj", "zeme", "zdroj")
MAX_POSLEDNI = 12
MAX_OBLIBENE = 30
_ZAMEK = threading.Lock()


def _cista(v):
    v = " ".join(str(v if v is not None else "").split())
    return "".join(c for c in v if c.isprintable())[:200]


def _prazdne():
    return {"pole": {k: {"oblibene": [], "posledni": []} for k in POLE}, "mesta": {}}


def _ze_starych_popisku():
    """První spuštění: naposledy použité hodnoty se poskládají z už uložených popisků (vzory vynechá)."""
    d = _prazdne()
    for p in sorted(N.seznam_akci(), key=lambda p: p.stat().st_mtime):          # nejnovější skončí první
        if p.name.startswith(("Vzor –", "Template –", "Minta –")):
            continue
        try:
            a = N.nacti_akci(p)
        except Exception:
            continue
        _pridej_posledni(d, a)
    return d


def _pridej_posledni(d, a):
    for k in POLE:
        v = _cista(getattr(a, k, ""))
        if not v:
            continue
        sez = [x for x in d["pole"][k]["posledni"] if x.casefold() != v.casefold()]
        d["pole"][k]["posledni"] = ([v] + sez)[:MAX_POSLEDNI]
    m = _cista(a.mesto)
    if m:
        d["mesta"][m] = {"kraj": _cista(a.kraj), "zeme": _cista(a.zeme)}
        if len(d["mesta"]) > 200:
            d["mesta"] = dict(list(d["mesta"].items())[-200:])


def nacti():
    try:
        d = json.loads(SOUBOR.read_text(encoding="utf-8"))
        if isinstance(d, dict) and isinstance(d.get("pole"), dict):
            out = _prazdne()
            for k in POLE:
                z = d["pole"].get(k) if isinstance(d["pole"].get(k), dict) else {}
                for typ, limit in (("oblibene", MAX_OBLIBENE), ("posledni", MAX_POSLEDNI)):
                    hodn = z.get(typ) if isinstance(z.get(typ), list) else []
                    out["pole"][k][typ] = [_cista(x) for x in hodn if isinstance(x, str) and _cista(x)][:limit]
            if isinstance(d.get("mesta"), dict):
                out["mesta"] = {_cista(m): {"kraj": _cista((v or {}).get("kraj")), "zeme": _cista((v or {}).get("zeme"))}
                                for m, v in list(d["mesta"].items())[-200:] if isinstance(v, dict) and _cista(m)}
            return out
    except (OSError, ValueError):
        pass
    return _ze_starych_popisku()


def _uloz(d):
    tmp = SOUBOR.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(SOUBOR)


def zaznamenej(akce):
    """Po uložení popisku: jeho hodnoty se stanou naposledy použitými."""
    with _ZAMEK:
        d = nacti()
        _pridej_posledni(d, akce)
        try:
            _uloz(d)
        except OSError:
            pass


def nastav_oblibenou(pole, hodnota, oblibena=True):
    if pole not in POLE:
        raise ValueError("pole")
    v = _cista(hodnota)
    if not v:
        raise ValueError("hodnota")
    with _ZAMEK:
        d = nacti()
        sez = [x for x in d["pole"][pole]["oblibene"] if x.casefold() != v.casefold()]
        if oblibena:
            sez = (sez + [v])[-MAX_OBLIBENE:]
        d["pole"][pole]["oblibene"] = sez
        _uloz(d)
        return d
