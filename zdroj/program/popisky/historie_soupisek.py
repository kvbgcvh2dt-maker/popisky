"""Historie soupisek ze zápisu o utkání – jen u mě (nesdílí se), zálohuje se s databází.

databaze/historie_soupisek/<id>.json  – týmy, kódy, jména, nastavení uložení, údaje o zápasu
databaze/historie_soupisek/<id>.jpg   – náhled zápisu (fotka / první stránka PDF), aby šlo porovnat
Náhled vzniká hned při přečtení zápisu; záznam až při uložení. Náhled bez záznamu (zápis
nakonec neuložený) se po dni smaže.
"""
import json
import os
import re
import secrets
import time

from . import nastaveni as N

SLOZKA = N.DATABAZE / "historie_soupisek"
MAX = 500
_ID = re.compile(r"^[0-9a-f]{16}$")


def platne_id(hid):
    return isinstance(hid, str) and bool(_ID.match(hid))


def nove_id():
    return secrets.token_hex(8)


def _txt(v, n=120):
    return " ".join(str(v or "").split())[:n]


def uloz_nahled(hid, data):
    if not platne_id(hid) or not data:
        return
    SLOZKA.mkdir(parents=True, exist_ok=True)
    (SLOZKA / f"{hid}.jpg").write_bytes(data)


def nahled(hid):
    p = SLOZKA / f"{hid}.jpg"
    return p if platne_id(hid) and p.is_file() else None


def _ocisti_tymy(tymy):
    from .zapis import poradi
    out = []
    for t in (tymy or [])[:4]:
        if not isinstance(t, dict):
            continue
        lide = []
        for o in (t.get("lide") or [])[:120]:
            if isinstance(o, dict):
                lide.append({"kod": _txt(o.get("kod"), 12), "cislo": _txt(o.get("cislo"), 4), "jmeno": _txt(o.get("jmeno")),
                             "post": _txt(o.get("post"), 60), "zahrnout": bool(o.get("zahrnout", True))}
                            | ({"por": o["por"]} if isinstance(o.get("por"), int) else {}) | ({"brankar": True} if o.get("brankar") else {}))
        razeni = "zapis" if t.get("razeni") == "zapis" else ""
        if not razeni:
            lide.sort(key=poradi)
        out.append({"tym": _txt(t.get("tym"), 2), "nazev": _txt(t.get("nazev")), "klub": _txt(t.get("klub")),
                    "predpona": _txt(t.get("predpona"), 4), "pripona": _txt(t.get("pripona"), 80), "razeni": razeni, "lide": lide})
    return out


def uloz(hid, tymy, info=None, **kw):
    """Uloží / přepíše záznam (stejný zápis uložený znovu = jeden záznam). Vrací id."""
    if not platne_id(hid):
        hid = nove_id()
    SLOZKA.mkdir(parents=True, exist_ok=True)
    p = SLOZKA / f"{hid}.json"
    stary = {}
    if p.exists():
        try:
            stary = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            stary = {}
    ted = time.strftime("%Y-%m-%dT%H:%M:%S")
    tymy = _ocisti_tymy(tymy)
    info = {k: _txt((info or {}).get(k), 80) for k in ("datum", "soutez", "kolo", "misto")}
    z = {"id": hid, "vytvoreno": stary.get("vytvoreno") or ted, "upraveno": ted,
         "nazev": " - ".join(t["klub"] or t["nazev"] for t in tymy if t["klub"] or t["nazev"]),
         "info": info, "tymy": tymy,
         "lidi": sum(1 for t in tymy for o in t["lide"] if o["zahrnout"] and o["jmeno"]),
         "s_funkci": bool(kw.get("s_funkci", True)), "sport": _txt(kw.get("sport"), 80),
         "soubor": _txt(kw.get("soubor"), 200), "puvodni_soubor": _txt(kw.get("puvodni_soubor") or stary.get("puvodni_soubor"), 200),
         "zpusob": _txt(kw.get("zpusob") or stary.get("zpusob"), 60),
         "nahrano": bool(kw.get("nahrano")) or bool(stary.get("nahrano")),
         "akce": _txt(kw.get("akce"), 100) or stary.get("akce", "")}
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(z, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)
    _omez()
    return hid


def _omez():
    zaz = sorted(SLOZKA.glob("*.json"), key=lambda f: f.stat().st_mtime)
    for f in zaz[:max(0, len(zaz) - MAX)]:
        f.unlink(missing_ok=True)
        (SLOZKA / f"{f.stem}.jpg").unlink(missing_ok=True)


def _uklid_nahledy():
    hranice = time.time() - 86400
    for f in SLOZKA.glob("*.jpg"):
        if not (SLOZKA / f"{f.stem}.json").exists() and f.stat().st_mtime < hranice:
            f.unlink(missing_ok=True)


def seznam():
    if not SLOZKA.exists():
        return []
    _uklid_nahledy()
    out = []
    for f in SLOZKA.glob("*.json"):
        try:
            z = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not platne_id(z.get("id")):
            continue
        out.append({k: z.get(k) for k in ("id", "vytvoreno", "upraveno", "nazev", "info", "lidi", "sport", "soubor",
                                          "nahrano", "akce", "puvodni_soubor")}
                   | {"tymu": len(z.get("tymy") or []), "nahled": (SLOZKA / f"{f.stem}.jpg").exists()})
    out.sort(key=lambda z: z.get("upraveno") or "", reverse=True)
    return out


def nacti(hid):
    if not platne_id(hid):
        raise ValueError("Neplatný záznam.")
    p = SLOZKA / f"{hid}.json"
    if not p.exists():
        raise ValueError("Soupiska v historii nenalezena.")
    z = json.loads(p.read_text(encoding="utf-8"))
    z["nahled"] = (SLOZKA / f"{hid}.jpg").exists()
    return z


def smaz(hid):
    if not platne_id(hid):
        raise ValueError("Neplatný záznam.")
    (SLOZKA / f"{hid}.json").unlink(missing_ok=True)
    (SLOZKA / f"{hid}.jpg").unlink(missing_ok=True)
