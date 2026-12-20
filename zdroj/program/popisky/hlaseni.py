"""Hlášení problému přímo z aplikace.

Kolega napíše, co se stalo, a klikne Odeslat. Program vytvoří diagnostiku (bez klíčů a tokenů)
a nahraje ji do soukromého sdíleného repozitáře do složky hlaseni/. Správci hlášení vidí v Editaci databáze,
stáhnou si ho jedním klikem (uloží se do Popisky/export/Hlášení a ukáže ve Finderu) a označí jako vyřízené
(tím se z repozitáře smaže). Bez nastaveného sdílení se diagnostika jen uloží a ukáže – pošle se e-mailem.
"""
import json
import re
import secrets
import time
from pathlib import Path

from . import nastaveni as N
from .i18n import _

SLOZKA = "hlaseni/"
MAX_ZIP = 40 * 1024 * 1024          # GitHub zvládne víc, ale ať se to rychle nahraje i stáhne
CIL = N.KOREN / "export" / "Hlášení"


def _txt(v, n):
    return " ".join(str(v or "").split())[:n]


KDY = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


def platne_meta(d):
    return bool(isinstance(d, dict) and isinstance(d.get("id"), str) and re.fullmatch(r"[0-9a-f]{8,32}", d["id"])
                and isinstance(d.get("kdy"), str) and KDY.fullmatch(d["kdy"]))


def _cislo(v):
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return 0


def cesta(meta, pripona):
    return f"{SLOZKA}{meta['kdy'].replace(':', '').replace('-', '')}-{meta['id']}.{pripona}"


def odeslat(popis, vysledky=None, log=None, slozka=None, s_fotkami=True):
    """Vrací {"odeslano": True, ...} nebo {"odeslano": False, "soubor": cesta} (bez sdílení – pošle se e-mailem)."""
    from . import diagnostika as DG
    from . import synchronizace as Y
    popis = DG.TOKENY.sub("***", str(popis or "").strip()[:4000])      # omylem vložený klíč se nepošle
    zip_cesta = DG.export(vysledky, log, slozka, s_fotkami=s_fotkami)
    if s_fotkami and zip_cesta.stat().st_size > MAX_ZIP:          # moc velké s fotkami → bez fotek
        zip_cesta.unlink(missing_ok=True)
        zip_cesta = DG.export(vysledky, log, slozka, s_fotkami=False)
    try:
        import zipfile
        with zipfile.ZipFile(zip_cesta, "a") as z:
            z.writestr("POPIS_PROBLEMU.txt", popis or "(bez popisu)")
    except Exception:
        pass
    if not Y.nastaveno():
        return {"odeslano": False, "soubor": str(zip_cesta), "nazev": zip_cesta.name}
    nas = Y.nastaveni()
    meta = {"id": secrets.token_hex(8), "kdo": nas["jmeno"] or "?", "kdy": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "verze": Y._verze(), "popis": popis, "velikost": zip_cesta.stat().st_size, "soubor": zip_cesta.name}
    p = Y.over_pristup(nas["repo"])
    Y.zapis_do_repa(p["repo"], p["vetev"], {
        cesta(meta, "zip"): zip_cesta.read_bytes(),
        cesta(meta, "json"): json.dumps(meta, ensure_ascii=False).encode("utf-8"),
    }, f"Popisky: hlášení problému – {meta['kdo']}")
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s.setdefault("hlaseni", {})[meta["id"]] = meta
        s.setdefault("moje_hlaseni", []).append(meta["id"])
        Y._uloz_stav(s)
    return {"odeslano": True, "id": meta["id"], "soubor": str(zip_cesta), "nazev": zip_cesta.name}


def prijmi(soubory, maly_json):
    """Ze stromu repozitáře (při synchronizaci) načte seznam hlášení – jen malé .json, ne samotné zipy."""
    from . import synchronizace as Y
    with Y.STAV_ZAMEK:
        znam = dict(Y.nacti_stav().get("hlaseni", {}))
    v_repu = {}
    for c, e in soubory.items():
        if c.startswith(SLOZKA) and c.endswith(".json"):
            hid = c.rsplit("-", 1)[-1][:-5]
            if hid in znam:
                v_repu[hid] = znam[hid]
                continue
            try:
                d = maly_json(e)
            except Exception:
                continue
            if platne_meta(d) and d["id"] == hid:
                v_repu[hid] = {k: (_txt(d.get(k), 4000 if k == "popis" else 120) if k != "velikost" else _cislo(d.get("velikost")))
                               for k in ("id", "kdo", "kdy", "verze", "popis", "velikost", "soubor")}
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s["hlaseni"] = v_repu                         # vyřízená (smazaná z repa) zmizí
        Y._uloz_stav(s)


def seznam():
    from . import synchronizace as Y
    try:
        h = Y.nacti_stav().get("hlaseni", {})
    except Exception:
        return []
    return sorted(h.values(), key=lambda m: m.get("kdy", ""), reverse=True)


def pocet():
    return len(seznam())


def stahnout(hid):
    """Stáhne zip hlášení z repozitáře do Popisky/export/Hlášení a vrátí cestu."""
    from . import synchronizace as Y
    meta = next((m for m in seznam() if m["id"] == hid), None)
    if not meta:
        raise ValueError(_("Hlášení nenalezeno."))
    p = Y.over_pristup(Y.nastaveni()["repo"])
    _c, strom = Y._hlava(p["repo"], p["vetev"])
    soubory = Y._strom(p["repo"], strom)
    if not platne_meta(meta):
        raise ValueError(_("Hlášení nenalezeno."))
    e = soubory.get(cesta(meta, "zip"))
    if not e or _cislo(e.get("size")) > 2 * MAX_ZIP:
        raise ValueError(_("Hlášení nenalezeno."))
    data = Y._blob(p["repo"], e["sha"])
    if len(data) > 2 * MAX_ZIP:
        raise ValueError(_("Hlášení nenalezeno."))
    CIL.mkdir(parents=True, exist_ok=True)
    kdo = re.sub(r"[^\w -]", "", str(meta.get("kdo", "kolega"))).strip()[:40] or "kolega"
    cil = CIL / f"{meta['kdy'][:10]} {kdo} {meta['id'][:6]}.zip"
    if cil.resolve().parent != CIL.resolve():
        raise ValueError(_("Hlášení nenalezeno."))
    cil.write_bytes(data)
    return cil


def vyrizeno(hid):
    """Smaže hlášení z repozitáře (u všech správců zmizí při příští synchronizaci)."""
    from . import synchronizace as Y
    meta = next((m for m in seznam() if m["id"] == hid), None)
    if not meta:
        raise ValueError(_("Hlášení nenalezeno."))
    p = Y.over_pristup(Y.nastaveni()["repo"])
    Y.zapis_do_repa(p["repo"], p["vetev"], {cesta(meta, "zip"): None, cesta(meta, "json"): None},
                    f"Popisky: hlášení vyřízeno – {meta.get('kdo', '')}")
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s.get("hlaseni", {}).pop(hid, None)
        Y._uloz_stav(s)
