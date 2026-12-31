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
    try:
        zip_cesta = DG.export(vysledky, log, slozka, s_fotkami=s_fotkami)
    except Exception as e:  # noqa: BLE001 – kvůli fotkám nesmí hlášení propadnout
        if not s_fotkami:
            raise
        DG.zapis_vyjimku("diagnostika s fotkami", e)
        s_fotkami = False
        zip_cesta = DG.export(vysledky, log, slozka, s_fotkami=False)
    if s_fotkami and zip_cesta.stat().st_size > MAX_ZIP:          # moc velké s fotkami → bez fotek
        zip_cesta.unlink(missing_ok=True)
        zip_cesta = DG.export(vysledky, log, slozka, s_fotkami=False)
    try:
        import zipfile
        with zipfile.ZipFile(zip_cesta, "a") as z:
            z.writestr("POPIS_PROBLEMU.txt", popis or "(bez popisu)")
    except Exception:
        pass
    fotek = DG.pocet_fotek(zip_cesta)
    if not Y.nastaveno():
        DG.zapomen_oznacene()
        return {"odeslano": False, "soubor": str(zip_cesta), "nazev": zip_cesta.name, "fotek": fotek}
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
    DG.zapomen_oznacene()
    return {"odeslano": True, "id": meta["id"], "soubor": str(zip_cesta), "nazev": zip_cesta.name, "fotek": fotek}


HISTORIE = SLOZKA + "historie/"
ZPRAVY = SLOZKA + "zpravy/"
# stav hlášení – nastavuje správce; autor ho vidí ve své aplikaci (Nastavení → Moje hlášení)
STAVY = ("odeslano", "prijato", "resi_se", "opravuje_se", "vyreseno")


def _je_id(x):
    return isinstance(x, str) and re.fullmatch(r"[0-9a-f]{8,32}", x) is not None


def platna_zprava(d):
    return bool(isinstance(d, dict) and _je_id(d.get("id")) and _je_id(d.get("hlaseni"))
                and isinstance(d.get("kdy"), str) and KDY.fullmatch(d["kdy"])
                and d.get("od") in ("spravce", "autor") and (d.get("stav") in (None, "") + STAVY)
                and isinstance(d.get("text", ""), str))


def _ocisti_zpravu(d):
    z = {"id": d["id"], "hlaseni": d["hlaseni"], "kdy": d["kdy"], "od": d["od"], "kdo": _txt(d.get("kdo"), 120),
         "text": str(d.get("text") or "").strip()[:4000], "stav": d.get("stav") or ""}
    if isinstance(d.get("klic"), str) and isinstance(d.get("podpis"), str):
        z["klic"], z["podpis"] = d["klic"][:100], d["podpis"][:200]
    return z


def _od_spravce(z):
    """Zpráva „od správce“ platí jen s podpisem správce; jinak se ukáže jako od kolegy a nemění stav
    (pole „od“ je jinak jen text – kdokoli se přístupem k databázi by se mohl vydávat za správce)."""
    if z.get("od") != "spravce":
        return z
    try:
        from . import spravci as SP
        if z.get("podpis") and SP.podpis_plati(z) and SP.klic_plati(z.get("klic"), z.get("kdy", "")):
            return z
    except Exception:
        pass
    return dict(z, od="autor", stav="", kdo=_txt(z.get("kdo"), 100) + " (" + _("bez podpisu – starší verze programu") + ")")


def _over_podpis_zpravy(d):
    try:
        from . import spravci as SP
        return SP.podpis_plati(d) and SP.klic_plati(d.get("klic"), d.get("kdy", ""))
    except Exception:
        return False


def _over_zaznam(d):
    """Záznam o vyřízení hlášení: platí jako „od správce“ jen s podpisem správce."""
    try:
        from . import spravci as SP
        return bool(d.get("podpis")) and SP.podpis_plati(d) and SP.klic_plati(d.get("klic"), d.get("vyrizeno", ""))
    except Exception:
        return False


def stav_z_zprav(zpravy, vyreseno=False):
    if vyreseno:
        return "vyreseno"
    st = "odeslano"
    for z in sorted(zpravy, key=lambda z: z["kdy"]):
        if z.get("stav"):
            st = z["stav"]
    return st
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
        if c.startswith(ZPRAVY):
            continue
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
            if je_hist:
                cil[hid]["zpravy"] = [_od_spravce(_ocisti_zpravu(z)) for z in (d.get("zpravy") or [])[:200]
                                      if platna_zprava(z) and z.get("hlaseni") == hid]
                cil[hid]["overeno"] = _over_zaznam(d)
    zpravy = {}
    for c, e in soubory.items():
        if not (c.startswith(ZPRAVY) and c.endswith(".json")):
            continue
        try:
            d = maly_json(e)
        except Exception:
            continue
        if platna_zprava(d) and c.split("/")[2] == d["hlaseni"]:
            z = _ocisti_zpravu(d)
            if z.get("od") == "spravce" and not (d.get("podpis") and _over_podpis_zpravy(d)):
                z = _od_spravce(dict(z, podpis=""))
            zpravy.setdefault(d["hlaseni"], []).append(z)
    for v in zpravy.values():
        v.sort(key=lambda z: z["kdy"])
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s["hlaseni"] = {k: v for k, v in v_repu.items() if k not in hist}     # vyřízená zmizí z otevřených
        s["hlaseni_historie"] = hist
        s["hlaseni_zpravy"] = zpravy
        Y._uloz_stav(s)


def seznam():
    """Otevřená hlášení (pro správce) i se stavem, zprávami a tím, jestli autor napsal něco nového."""
    from . import synchronizace as Y
    try:
        st = Y.nacti_stav()
    except Exception:
        return []
    zp, videne = st.get("hlaseni_zpravy", {}), st.get("hlaseni_videne_id", {})
    out = []
    for m in st.get("hlaseni", {}).values():
        z = zp.get(m["id"], [])
        vid = set(videne.get(m["id"], []))
        out.append(dict(m, zpravy=z, stav=stav_z_zprav(z),
                        nove=any(x["od"] == "autor" and x["id"] not in vid for x in z)))
    return sorted(out, key=lambda m: m.get("kdy", ""), reverse=True)


def moje():
    """Hlášení, která jsem poslal já – stav, zprávy od správce a jestli je tam něco nového."""
    from . import synchronizace as Y
    try:
        st = Y.nacti_stav()
    except Exception:
        return []
    zp, videne = st.get("hlaseni_zpravy", {}), st.get("hlaseni_videne_id", {})
    otevrena, hist = st.get("hlaseni", {}), st.get("hlaseni_historie", {})
    out = []
    for hid in dict.fromkeys(st.get("moje_hlaseni", [])):
        m = hist.get(hid) or otevrena.get(hid)
        if not m:
            continue                                   # ještě nestaženo ze sdílené databáze
        z = list(m.get("zpravy") or []) if hid in hist else zp.get(hid, [])
        if hid in hist:
            z = z + [{"id": "0" * 16, "hlaseni": hid, "kdy": m.get("vyrizeno", ""),
                      "od": "spravce" if m.get("overeno", True) else "autor",
                      "kdo": m.get("vyridil", ""), "text": m.get("poznamka", ""), "stav": "vyreseno"}]
        out.append(dict({k: m.get(k) for k in ("id", "kdy", "popis", "verze", "vyrizeno", "vyridil")},
                        zpravy=z, stav=stav_z_zprav(z, hid in hist),
                        nove=any(x["od"] == "spravce" and x["id"] not in set(videne.get(hid, [])) for x in z)))
    return sorted(out, key=lambda m: m.get("kdy", ""), reverse=True)


def moje_nove():
    return sum(1 for m in moje() if m["nove"])


def je_moje(hid):
    from . import synchronizace as Y
    return hid in Y.nacti_stav().get("moje_hlaseni", [])


def _videt(s, hid, ids):
    v = s.setdefault("hlaseni_videne_id", {})
    v[hid] = sorted(set(v.get(hid, [])) | set(ids))[-500:]


def precteno(hid):
    """Všechny zprávy k hlášení (od správce i autora) jsou přečtené."""
    from . import synchronizace as Y
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        z = s.get("hlaseni_zpravy", {}).get(hid, [])
        h = s.get("hlaseni_historie", {}).get(hid) or {}
        _videt(s, hid, [x["id"] for x in z] + [x.get("id") for x in h.get("zpravy", []) if isinstance(x, dict)] + (["0" * 16] if h else []))
        Y._uloz_stav(s)


def napsat(hid, text, od, stav=""):
    """Zpráva k hlášení (správce i autor). Správce může zároveň změnit stav. Každá zpráva je samostatný soubor,
    takže se zápisy více lidí nepřepisují."""
    from . import synchronizace as Y
    text = str(text or "").strip()[:4000]
    if not _je_id(hid) or od not in ("spravce", "autor") or (stav and (stav not in STAVY or od != "spravce")):
        raise ValueError(_("Hlášení nenalezeno."))
    if stav == "vyreseno":
        return vyrizeno(hid, text)
    if not text and not stav:
        raise ValueError(_("Napiš zprávu."))
    st = Y.nacti_stav()
    if hid not in st.get("hlaseni", {}):
        raise ValueError(_("Hlášení nenalezeno."))
    d = {"id": secrets.token_hex(8), "hlaseni": hid, "kdy": time.strftime("%Y-%m-%dT%H:%M:%S"), "od": od,
         "kdo": Y.nastaveni()["jmeno"] or "?", "text": text, "stav": stav}
    if od == "spravce":
        from . import spravci as SP
        d = SP.podepis(d)                                         # zpráva správce je podepsaná
    p = Y.over_pristup(Y.nastaveni()["repo"])
    Y.zapis_do_repa(p["repo"], p["vetev"], {
        f"{ZPRAVY}{hid}/{d['kdy'].replace(':', '').replace('-', '')}-{d['id']}.json": json.dumps(d, ensure_ascii=False).encode("utf-8")},
        f"Popisky: zpráva k hlášení – {d['kdo']}")
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s.setdefault("hlaseni_zpravy", {}).setdefault(hid, []).append(_ocisti_zpravu(d))
        _videt(s, hid, [d["id"]])                                   # svoje zpráva je přečtená
        Y._uloz_stav(s)
    return d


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
    zpravy = [z for z in meta.get("zpravy", []) if isinstance(z, dict)]
    zaznam = dict(_ocisti(meta, POLE), vyrizeno=time.strftime("%Y-%m-%dT%H:%M:%S"),
                  vyridil=Y.nastaveni()["jmeno"] or "?", poznamka=str(poznamka or "").strip()[:4000], zpravy=zpravy)
    try:
        from . import spravci as SP
        if SP.jsem_spravce():
            zaznam = SP.podepis(zaznam)                           # vyřízení je podepsané správcem
    except Exception:
        pass
    p = Y.over_pristup(Y.nastaveni()["repo"])
    _c, strom = Y._hlava(p["repo"], p["vetev"])
    smazat_zpravy = {c: None for c in Y._strom(p["repo"], strom) if c.startswith(f"{ZPRAVY}{hid}/")}
    Y.zapis_do_repa(p["repo"], p["vetev"], {
        **smazat_zpravy,
        cesta(meta, "zip"): None, cesta(meta, "json"): None,
        HISTORIE + cesta(meta, "json")[len(SLOZKA):]: json.dumps(zaznam, ensure_ascii=False).encode("utf-8"),
    }, f"Popisky: hlášení vyřízeno – {meta.get('kdo', '')}")
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s.get("hlaseni", {}).pop(hid, None)
        s.get("hlaseni_zpravy", {}).pop(hid, None)
        s.setdefault("hlaseni_historie", {})[hid] = zaznam
        Y._uloz_stav(s)
