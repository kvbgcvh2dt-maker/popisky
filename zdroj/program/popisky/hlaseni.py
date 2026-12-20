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


HISTORIE = SLOZKA + "historie/"
POLE = ("id", "kdo", "kdy", "verze", "popis", "velikost", "soubor")
POLE_HIST = POLE + ("vyrizeno", "vyridil", "poznamka")


def _ocisti(d, pole):
    out = {}
    for k in pole:
        if k == "velikost":
            out[k] = _cislo(d.get(k))
        elif k in ("popis", "poznamka"):
            out[k] = _txt(d.get(k), 4000)
        else:
            out[k] = _txt(d.get(k), 120)
    return out


def prijmi(soubory, maly_json):
    """Ze stromu repozitáře (při synchronizaci) načte otevřená hlášení a historii vyřízených – jen malé .json."""
    from . import synchronizace as Y
    with Y.STAV_ZAMEK:
        st = Y.nacti_stav()
        znam = dict(st.get("hlaseni", {}))
        znam_h = dict(st.get("hlaseni_historie", {}))
    v_repu, hist = {}, {}
    for c, e in soubory.items():
        if not (c.startswith(SLOZKA) and c.endswith(".json")):
            continue
        je_hist = c.startswith(HISTORIE)
        if not je_hist and "/" in c[len(SLOZKA):]:
            continue
        hid = c.rsplit("-", 1)[-1][:-5]
        cil, zname = (hist, znam_h) if je_hist else (v_repu, znam)
        if hid in zname:
            cil[hid] = zname[hid]
            continue
        try:
            d = maly_json(e)
        except Exception:
            continue
        if platne_meta(d) and d["id"] == hid and (not je_hist or KDY.fullmatch(str(d.get("vyrizeno", "")))):
            cil[hid] = _ocisti(d, POLE_HIST if je_hist else POLE)
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s["hlaseni"] = {k: v for k, v in v_repu.items() if k not in hist}     # vyřízená zmizí z otevřených
        s["hlaseni_historie"] = hist
        Y._uloz_stav(s)


def seznam():
    from . import synchronizace as Y
    try:
        h = Y.nacti_stav().get("hlaseni", {})
    except Exception:
        return []
    return sorted(h.values(), key=lambda m: m.get("kdy", ""), reverse=True)


def historie():
    """Vyřízená hlášení (nejnovější vyřízení první); u každého i to, jestli mám diagnostiku staženou u sebe."""
    from . import synchronizace as Y
    try:
        st = Y.nacti_stav()
    except Exception:
        return []
    stazene = st.get("hlaseni_stazene", {})
    out = []
    for m in st.get("hlaseni_historie", {}).values():
        p = stazene.get(m.get("id"))
        out.append(dict(m, stazeno=bool(p and Path(p).is_file())))
    return sorted(out, key=lambda m: m.get("vyrizeno", ""), reverse=True)


def pocet():
    return len(seznam())


def _zapamatuj_stazene(hid, cesta_souboru):
    from . import synchronizace as Y
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s.setdefault("hlaseni_stazene", {})[hid] = str(cesta_souboru)
        Y._uloz_stav(s)


def stazeny_soubor(hid):
    """Cesta k diagnostice, kterou jsem si už stáhl (i u vyřízeného hlášení), jinak None."""
    from . import synchronizace as Y
    p = Y.nacti_stav().get("hlaseni_stazene", {}).get(hid)
    if p and Path(p).is_file() and Path(p).resolve().parent == CIL.resolve():
        return Path(p)
    return None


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
    _zapamatuj_stazene(hid, cil)
    return cil


def vyrizeno(hid, poznamka=""):
    """Hlášení se přesune do historie (kdo a kdy ho vyřídil + poznámka, jak se to vyřešilo).
    Samotná diagnostika (zip) se ze sdílené databáze smaže, ať nezabírá místo – kdo si ji stáhl, má ji dál u sebe."""
    from . import synchronizace as Y
    meta = next((m for m in seznam() if m["id"] == hid), None)
    if not meta or not platne_meta(meta):
        raise ValueError(_("Hlášení nenalezeno."))
    zaznam = dict(_ocisti(meta, POLE), vyrizeno=time.strftime("%Y-%m-%dT%H:%M:%S"),
                  vyridil=Y.nastaveni()["jmeno"] or "?", poznamka=_txt(poznamka, 4000))
    p = Y.over_pristup(Y.nastaveni()["repo"])
    Y.zapis_do_repa(p["repo"], p["vetev"], {
        cesta(meta, "zip"): None, cesta(meta, "json"): None,
        HISTORIE + cesta(meta, "json")[len(SLOZKA):]: json.dumps(zaznam, ensure_ascii=False).encode("utf-8"),
    }, f"Popisky: hlášení vyřízeno – {meta.get('kdo', '')}")
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s.get("hlaseni", {}).pop(hid, None)
        s.setdefault("hlaseni_historie", {})[hid] = zaznam
        Y._uloz_stav(s)
