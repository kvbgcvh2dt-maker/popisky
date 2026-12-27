"""Podezřelé fotky tváří (2.7.6) – pro správce v Editaci databáze.

Prověří fotky tváří v databázi (vlastní i od kolegů) a naučené tváře a najde ty, které mohou dělat
z člověka „magnet“ na špatné popisky:
  - bez_tvare  – na fotce program žádnou tvář nenajde (zátylek, helma zezadu, záda)
  - sum        – otisk vypadá jako zátylek / logo / rozmazaná plocha
  - profil     – tvář z boku (helma z profilu) nebo maličká
  - neshoda    – nepodobá se ostatním fotkám téhož člověka (jiný člověk, helma, maska)
Výsledek je jen seznam – nic se nemaže samo. Správce fotku smaže (jde do koše) nebo označí „v pořádku“.
"""
import json
import threading
import time

import cv2
import numpy as np

from . import nastaveni as N

CACHE = N.MEZIPAMET / "podezrele_cache.npz"
V_PORADKU = N.MEZIPAMET / "podezrele_v_poradku.json"
POSLEDNI = N.MEZIPAMET / "podezrele_posledni.json"      # výsledek posledního prověření (pro mobil i po restartu)
STAV = {"bezi": False, "hotovo": 0, "celkem": 0, "nalezy": None, "cas": 0, "chyba": ""}
_ZAMEK = threading.Lock()
_SKRYTE = {}             # {klíč: nález} – co je podezřelé na fotkách označených „v pořádku“ (od posledního prověření)


def _v_poradku():
    try:
        d = json.loads(V_PORADKU.read_text(encoding="utf-8"))
        return set(d) if isinstance(d, list) else set()
    except Exception:
        return set()


def _uloz_v_poradku(s):
    V_PORADKU.parent.mkdir(parents=True, exist_ok=True)
    N.zapis_atomicky(V_PORADKU, json.dumps(sorted(s)[-5000:], ensure_ascii=False))


def oznac_v_poradku(klic):
    klic = str(klic)[:300]
    _uloz_v_poradku(_v_poradku() | {klic})
    for x in STAV["nalezy"] or []:
        if x["klic"] == klic:
            _SKRYTE[klic] = x
    if STAV["nalezy"] is not None:
        STAV["nalezy"] = [x for x in STAV["nalezy"] if x["klic"] != klic]


def vrat(klic):
    """Skrytou fotku znovu ukazovat. Co je na ní podezřelé, se ví jen po prověření – jinak se ukáže až při dalším."""
    klic = str(klic)[:300]
    _uloz_v_poradku(_v_poradku() - {klic})
    x = _SKRYTE.pop(klic, None)
    if x and STAV["nalezy"] is not None:
        STAV["nalezy"] = _serad([y for y in STAV["nalezy"] if y["klic"] != klic] + [x])


def _serad(nalezy):
    return sorted(nalezy, key=lambda x: (-x["vaha"], x["jmeno"].casefold()))


def prehled():
    """Stav pro okno: nálezy bez fotek a naučených tváří, které mezitím někdo smazal, přesunul nebo přejmenoval,
    a skryté („Je to v pořádku“) – ty jsou vidět i bez nového prověření."""
    if STAV["bezi"]:
        return {**STAV, "skryte": []}
    ok = _v_poradku()
    if not STAV["nalezy"] and not ok:
        return {**STAV, "skryte": []}
    from .databaze import Databaze, vyrezy_osoby
    osoby = Databaze().osoby

    def je(klic):
        typ, k, f = (klic.split("|", 2) + ["", ""])[:3]
        o = osoby.get(k)
        if not o or not f:
            return None
        if typ == "nauceno":
            return o if f in {p.name for p in vyrezy_osoby(k, "plus")} else None
        return o if typ == "foto" and f in {p.name for p in o.reference} else None
    if STAV["nalezy"]:
        STAV["nalezy"] = [x for x in STAV["nalezy"] if je(x["klic"])]
    skryte = []
    for klic in ok:
        o = je(klic)
        if o:
            typ, _k, f = klic.split("|", 2)
            skryte.append({"klic": klic, "typ": typ, "jmeno": o.jmeno, "klub": o.klub or "", "soubor": f,
                           "id": f.rsplit(".", 1)[0] if typ == "nauceno" else "", "vaha": 0,
                           "duvody": (_SKRYTE.get(klic) or {}).get("duvody", [])})
    return {**STAV, "skryte": _serad(skryte)}


def _uloz_posledni():
    try:
        POSLEDNI.parent.mkdir(parents=True, exist_ok=True)
        N.zapis_atomicky(POSLEDNI, json.dumps({"cas": STAV["cas"], "nalezy": STAV["nalezy"]}, ensure_ascii=False))
    except Exception:
        pass                                           # jen pohodlí, prověření samo proběhlo


def posledni():
    """Nálezy posledního prověření i po novém spuštění programu: {"bezi", "cas", "nalezy" (None = neprověřeno)}.
    Bez fotek, které mezitím zmizely, a bez těch, které jsou „v pořádku“."""
    from .databaze import Databaze
    if STAV["bezi"]:
        return {"bezi": True, "cas": STAV["cas"], "nalezy": None}
    if STAV["nalezy"] is not None:
        nalezy, cas = prehled()["nalezy"], STAV["cas"]
    else:
        try:
            d = json.loads(POSLEDNI.read_text(encoding="utf-8"))
            nalezy, cas = d["nalezy"], float(d["cas"])
            ok = _v_poradku()
            osoby = Databaze().osoby
            nalezy = [x for x in nalezy if x["klic"][:300] not in ok and soubor_nalezu(x["klic"], osoby)]
        except Exception:
            return {"bezi": False, "cas": 0, "nalezy": None}
    return {"bezi": False, "cas": cas, "nalezy": nalezy}


def soubor_nalezu(klic, osoby):
    """Cesta k fotce nebo naučené tváři nálezu; None = už neexistuje. osoby = Databaze().osoby"""
    from .sprava import cesta_fotky, cesta_vyrezu
    typ, k, f = (str(klic).split("|", 2) + ["", ""])[:3]
    o = osoby.get(k)
    if not o or not f:
        return None
    return cesta_fotky(o.jmeno, f) if typ == "foto" else cesta_vyrezu(o.jmeno, "plus", f.rsplit(".", 1)[0]) if typ == "nauceno" else None


def smaz(klic):
    """Smaže podezřelou fotku stejně jako „Smazat fotku“ / „Zapomenout“ v okně: tady do koše, u kolegů opravou.
    Vrací jméno osoby, nebo None, když fotka mezitím zmizela."""
    from . import opravy as O
    from . import sprava as S
    from .databaze import Databaze
    from .sdileni import _dhash_souboru
    osoby = Databaze().osoby
    p = soubor_nalezu(klic, osoby)
    if not p:
        return None
    typ, k, _f = klic.split("|", 2)
    jmeno = osoby[k].jmeno
    h = _dhash_souboru(p)
    if typ == "foto":
        S.smaz_fotku(jmeno, p.name)
    else:
        S.zapomen_vyrez(jmeno, "plus", p.stem)
    if h is not None:
        O.zaznamenej("smazat_tvar", {"jmeno": jmeno, "dhash": format(h, "x"),
                                     "pred": {"typ": "foto" if typ == "foto" else "plus", "soubor": p.name}})
    if STAV["nalezy"] is not None:
        STAV["nalezy"] = [x for x in STAV["nalezy"] if x["klic"] != klic]
    return jmeno


def _nacti_cache():
    try:
        d = np.load(CACHE, allow_pickle=False)
        meta = json.loads(str(d["meta"]))
        return {k: dict(v, emb=(d["e"][v["i"]] if v.get("i", -1) >= 0 else None)) for k, v in meta.items()}
    except Exception:
        return {}


def _uloz_cache(c):
    meta, embs = {}, []
    for k, v in c.items():
        m = {kk: vv for kk, vv in v.items() if kk != "emb"}
        if v.get("emb") is not None:
            m["i"] = len(embs)
            embs.append(np.asarray(v["emb"], np.float16).ravel())
        else:
            m["i"] = -1
        meta[k] = m
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_name("podezrele_cache.tmp.npz")
    np.savez_compressed(tmp, meta=np.array(json.dumps(meta)), e=np.stack(embs) if embs else np.zeros((0, 1), np.float16))
    tmp.replace(CACHE)


def _rozbor_fotky(model, f):
    img = cv2.imread(str(f), cv2.IMREAD_COLOR)
    if img is None:
        return {"pocet": 0, "emb": None}
    tv = model.najdi(img, max_strana=1600)
    if not tv:
        return {"pocet": 0, "emb": None}
    t = max(tv, key=lambda x: x["box"][2] * x["box"][3])
    return {"pocet": len(tv), "emb": np.asarray(t["emb"], np.float32), "po": list(t.get("pohled") or (0, 1)),
            "w": float(t["box"][2])}


def proverit(hlaseni=lambda *_a: None):
    """Projde fotky tváří i naučené tváře. Vrací seznam nálezů (nejzávažnější první)."""
    from .databaze import Databaze, vyrezy_osoby
    from .tvare import TvarovyModel, proc_neucit
    db = Databaze()
    model = TvarovyModel()
    cache, nova = _nacti_cache(), {}
    prace = []
    for k, o in db.osoby.items():
        for f in o.reference:
            prace.append((k, o, "foto", f))
        for f in vyrezy_osoby(k, "plus"):
            prace.append((k, o, "nauceno", f))
    STAV.update(celkem=len(prace), hotovo=0)
    zaznamy = []
    for k, o, typ, f in prace:
        try:
            st = f.stat()
        except OSError:
            continue
        ck = f"{model.id}|{typ}|{f}|{st.st_mtime_ns}|{st.st_size}"
        z = cache.get(ck)
        if z is None:
            if typ == "foto":
                z = _rozbor_fotky(model, f)
            else:
                v = cv2.imread(str(f), cv2.IMREAD_COLOR)
                e = model.otisk_vyrezu(v) if v is not None else None
                z = {"pocet": 1 if e is not None else 0, "emb": None if e is None else np.asarray(e, np.float32)}
        nova[ck] = z
        zaznamy.append((k, o, typ, f, z))
        STAV["hotovo"] += 1
    _uloz_cache(nova)

    prah = float(model.prahy.get("MOZNA_SHODA", 0.38))
    po_osobach = {}
    for i, (k, o, typ, f, z) in enumerate(zaznamy):
        if z.get("emb") is not None:
            po_osobach.setdefault(k, []).append((i, np.asarray(z["emb"], np.float32)))
    ign = _v_poradku()
    nalezy = []
    for i, (k, o, typ, f, z) in enumerate(zaznamy):
        duvody = []
        emb = z.get("emb")
        if not z.get("pocet") or emb is None:
            duvody.append("bez_tvare")
        else:
            emb = np.asarray(emb, np.float32)
            if model.je_sum(emb):
                duvody.append("sum")
            if typ == "foto" and z.get("po") and proc_neucit(float(z["po"][0]), float(z["po"][1]), z.get("w")):
                duvody.append("profil")
            ostatni = [e for j, e in po_osobach.get(k, []) if j != i]
            if len(ostatni) >= 2:
                g = np.stack(ostatni)
                g = g / (np.linalg.norm(g, axis=1, keepdims=True) + 1e-9)
                p = float(np.median(g @ (emb / (np.linalg.norm(emb) + 1e-9))))
                if p < prah:
                    duvody.append("neshoda")
                z["podobnost"] = round(p, 3)
        if not duvody:
            continue
        klic = f"{typ}|{k}|{f.name}"
        vaha = 3 if "bez_tvare" in duvody or "sum" in duvody else 2 if "neshoda" in duvody else 1
        nalez = {"klic": klic, "typ": typ, "jmeno": o.jmeno, "skupina": o.skupina or "", "klub": o.klub or "",
                       "soubor": f.name, "id": f.stem if typ == "nauceno" else "", "duvody": duvody, "vaha": vaha,
                       "podobnost": z.get("podobnost"), "fotek": len(o.reference)}
        if klic[:300] in ign:
            _SKRYTE[klic[:300]] = nalez
        else:
            nalezy.append(nalez)
    return _serad(nalezy)


def spust():
    if not _ZAMEK.acquire(blocking=False):
        return False

    def beh():
        STAV.update(bezi=True, chyba="")
        try:
            STAV["nalezy"] = proverit()
            STAV["cas"] = time.time()
            _uloz_posledni()
        except Exception as e:  # noqa: BLE001
            STAV["chyba"] = str(e)
            from . import diagnostika as DG
            DG.zapis_vyjimku("podezřelé fotky tváří", e)
        finally:
            STAV["bezi"] = False
            _ZAMEK.release()
    threading.Thread(target=beh, daemon=True).start()
    return True
