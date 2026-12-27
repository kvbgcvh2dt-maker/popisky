"""Učení – program sám nabízí, co se může naučit.

1. „Kdo je to?“ – neznámé tváře, které se opakují na více fotkách (seskupené podle podoby).
   Stačí jednou napsat jméno a program ho doplní na všechny ty fotky a naučí se ho.
2. „Opravené v Photo Mechanicu“ – fotky, u kterých jsi po popsání změnil jména v PM.
3. „Lidé s málo fotkami“ – ty program pozná hůř; stačí přidat pár fotek.
"""
import hashlib
import json
import time

import cv2
import numpy as np

from . import kontrola as K
from . import nastaveni as N
from .databaze import Databaze, nacti_naucene
from .i18n import _
from .nastaveni import ZAZNAMY, normalizuj

PRAH_SHLUKU = 0.5           # podobnost dvou tváří téhož člověka (SFace: stejná osoba obvykle > 0.4)
MAX_TVARI = 3000
MAX_ZAZNAMU = 5000
MIN_FOTEK_OSOBY = 3


_CACHE_ZAZNAMU = {}           # cesta → (mtime_ns, záznam) – při dalším otevření Učení se čte jen to, co se změnilo


def _zaznamy(limit=MAX_ZAZNAMU):
    if not ZAZNAMY.exists():
        return []
    polozky = []
    for p in ZAZNAMY.glob("*.json"):
        try:
            polozky.append((p.stat().st_mtime_ns, p))
        except OSError:
            pass
    polozky.sort(reverse=True)
    out, platne = [], set()
    for mt, p in polozky[:limit]:
        platne.add(p)
        c = _CACHE_ZAZNAMU.get(p)
        if c and c[0] == mt:
            z = c[1]
        else:
            try:
                z = json.loads(p.read_text(encoding="utf-8"))
                z["id"] = p.stem
            except Exception:
                continue
            _CACHE_ZAZNAMU[p] = (mt, z)
        out.append(dict(z))
    for p in list(_CACHE_ZAZNAMU):
        if p not in platne:
            del _CACHE_ZAZNAMU[p]
    return out


def _aktivni_model():
    from . import modely as M
    try:
        return M.aktivni_id("tvare")
    except Exception:
        return "sface-2021dec"


def nezname_shluky(limit=24):
    """Neznámé tváře seskupené podle podoby – jen ty, které jsou aspoň na 2 různých fotkách."""
    from .zpracovani import emb_dekod
    model = _aktivni_model()
    tvare = []
    for z in _zaznamy():
        if z.get("m", "sface-2021dec") != model or not K.cesta_fotky(z).is_file():
            continue
        for i, s in enumerate(z.get("subjekty", [])):
            if s.get("osoba") or s.get("ignorovat") or s.get("uceni_skryt") or not s.get("tvar", True) or "b" not in s:
                continue
            if not (s.get("hlavni") or s["b"][2] >= 0.035):
                continue                                   # malé tváře v pozadí (diváci) nezajímají
            e = emb_dekod(s.get("e", s.get("emb")))
            if e is None:
                continue
            e = np.asarray(e, np.float32)
            n = float(np.linalg.norm(e))
            if n <= 0:
                continue
            tvare.append((z["id"], i, e / n, s.get("navrh") or "", z.get("akce", "")))
            if len(tvare) >= MAX_TVARI:
                break
        if len(tvare) >= MAX_TVARI:
            break
    # hladové shlukování: každá tvář k nejpodobnějšímu shluku, jinak nový shluk
    from . import modely as M
    prah_shluku = M.prahy(M.aktivni("tvare")).get("SHLUK", PRAH_SHLUKU)
    stredy, shluky = [], []
    for t in tvare:
        if stredy:
            podob = np.stack(stredy) @ t[2]
            j = int(np.argmax(podob))
            if podob[j] >= prah_shluku:
                shluky[j].append(t)
                s = np.sum([x[2] for x in shluky[j]], axis=0)
                stredy[j] = s / (np.linalg.norm(s) or 1)
                continue
        stredy.append(t[2])
        shluky.append([t])
    db = Databaze()
    out = []
    for sh in shluky:
        fotky = {t[0] for t in sh}
        if len(fotky) < 2:
            continue
        navrhy = [t[3] for t in sh if t[3]]
        navrh = max(set(navrhy), key=navrhy.count) if navrhy else ""
        clenove = [[t[0], t[1]] for t in sh][:200]
        out.append({
            "id": hashlib.sha256(json.dumps(sorted(clenove)).encode()).hexdigest()[:12],
            "tvari": len(sh), "fotek": len(fotky), "clenove": clenove, "vzorky": clenove[:5],
            "navrh": db.osoby[navrh].jmeno if navrh in db.osoby else "",
            "akce": sorted({t[4] for t in sh if t[4]})[:3],
        })
    out.sort(key=lambda x: (-x["fotek"], -x["tvari"]))
    return out[:limit]


def opravene_v_pm(limit=50, max_cteni=300):
    """Fotky, ve kterých se po popsání změnila jména (opravené v Photo Mechanicu) a program se z nich ještě neučil."""
    from .metadata import ExifTool
    db = Databaze()
    mapa = {k: o.jmeno for k, o in db.osoby.items()}
    kandidati = []
    for z in _zaznamy():
        if z.get("nanecisto"):
            continue
        f = K.cesta_fotky(z)
        try:
            mt = f.stat().st_mtime
        except OSError:
            continue
        if mt <= float(z.get("cas", 0)) + 2 or z.get("pm_mtime") == mt:
            continue
        kandidati.append((z, f, mt))
        if len(kandidati) >= max_cteni:
            break
    if not kandidati:
        return []
    out = []
    from .kody import kluby_akce, najdi_v_textu
    from .nastaveni import cesta_akce, nacti_akci
    _ka = {}

    def kluby_zaznamu(z):
        nazev = z.get("akce") or ""
        if nazev not in _ka:
            try:
                p = cesta_akce(nazev)
                _ka[nazev] = kluby_akce(nacti_akci(p), db) if nazev and p.exists() else None
            except Exception:
                _ka[nazev] = None
        return _ka[nazev]
    et = ExifTool()
    try:
        for z, f, mt in kandidati:
            try:
                m = et.precti(f)
            except Exception:
                continue
            if (m["popisek"] or "").strip():
                # audit 7 L: stejné čtení jako učení – celé jméno s hranicí slova i kódy PM klubů akce
                finalni = najdi_v_textu(m["popisek"], db, kluby_zaznamu(z),
                                        {s.get("osoba") for s in z.get("subjekty", []) if s.get("osoba")})
            else:
                from .kody import klice_z_person_shown
                finalni = klice_z_person_shown(m["osoby"], db, z)
            program = z.get("nauceno")
            if program is None:
                from .zpracovani import serad_zleva
                program = [s["osoba"] for s in serad_zleva(z.get("subjekty", []))
                           if s.get("osoba") and s.get("hlavni")]
            if finalni == program or not (finalni or program):
                z2 = dict(z)
                z2["pm_mtime"] = mt
                try:
                    K._uloz(z2)
                except OSError:
                    pass
                continue
            out.append({"id": z["id"], "soubor": z.get("soubor", f.name), "akce": z.get("akce", ""),
                        "program": [mapa.get(k, k) for k in program], "ty": [mapa.get(k, k) for k in finalni]})
            if len(out) >= limit:
                break
    finally:
        et.zavri()
    return out


def malo_fotek(limit=2000):
    db = Databaze()
    try:
        gal = nacti_naucene()
    except Exception:
        gal = {}
    out = []
    for k, o in db.osoby.items():
        n = len(o.reference)
        nauceno = len((gal.get(k) or {}).get("plus", []))
        if n < MIN_FOTEK_OSOBY and n + nauceno < MIN_FOTEK_OSOBY + 2:
            out.append({"jmeno": o.jmeno, "skupina": o.skupina, "fotek": n, "nauceno": nauceno, "klub": o.klub,
                        "cislo": o.cislo, "strana": o.strana, "funkce": o.vlastni_popis or (o.popis if o.popis != o.klub else ""),
                        "kod": o.kod})
    out.sort(key=lambda x: (x["fotek"] + x["nauceno"], x["jmeno"].lower()))
    return out[:limit], len(out)


def souhrn():
    db = Databaze()
    try:
        gal = nacti_naucene()
    except Exception:
        gal = {}
    try:
        ke_kontrole = len(K.seznam(jen_kontrola=True))
    except Exception:
        ke_kontrole = 0
    return {"osob": len(db.osoby), "fotek": sum(len(o.reference) for o in db.osoby.values()),
            "nauceno": sum(len(v.get("plus", [])) for v in gal.values()),
            "omylu": sum(len(v.get("minus", [])) for v in gal.values()), "ke_kontrole": ke_kontrole}


def navrhy(s_pm=False):
    malo, malo_celkem = malo_fotek()
    return {"souhrn": souhrn(), "nezname": nezname_shluky(), "malo_fotek": malo, "malo_celkem": malo_celkem,
            "opravene": opravene_v_pm() if s_pm else None}


def _over_clenove(clenove):
    if not isinstance(clenove, list) or not clenove or len(clenove) > 60:
        raise K.ChybaKontroly(_("Neplatný požadavek."))
    out = []
    for c in clenove:
        if not (isinstance(c, list) and len(c) == 2):
            raise K.ChybaKontroly(_("Neplatný požadavek."))
        out.append(("".join(ch for ch in str(c[0]) if ch.isalnum())[:64], int(c[1])))
    return out


def pojmenuj(clenove, jmeno, nova=False, data=None):
    """Tváře ze shluku přiřadí osobě (u nové ji nejdřív založí). Fotky se rovnou přepíšou jako v Kontrole."""
    clenove = _over_clenove(clenove)
    jmeno = " ".join(str(jmeno or "").split())
    if not jmeno:
        raise K.ChybaKontroly(_("Napiš jméno."))
    hotovo = chyb = 0
    # jeden člověk je na fotce jen jednou: ze dvou tváří jedné fotky ve skupině dostane jméno jen první
    videne, jen_jednou = set(), []
    for zid, i in clenove:
        if zid not in videne:
            videne.add(zid)
            jen_jednou.append((zid, i))
    clenove = jen_jednou
    for n, (zid, i) in enumerate(clenove):
        co = "nova" if (nova and n == 0) else "osoba"
        try:
            K.uloz(zid, [{"i": i, "co": co, "jmeno": jmeno, "data": data or {}}])
            hotovo += 1
            if co == "nova":
                nova = False
        except K.ChybaKontroly as e:
            if co == "nova":
                raise
            chyb += 1
        except Exception:
            chyb += 1
    return {"hotovo": hotovo, "chyb": chyb}


def skryj(clenove):
    """„Nevím / nezajímá mě“ – tváře se v Učení už nenabídnou (fotky se nemění)."""
    for zid, i in _over_clenove(clenove):
        try:
            z = K.nacti(zid)
            if 0 <= i < len(z.get("subjekty", [])):
                z["subjekty"][i]["uceni_skryt"] = True
                K._uloz(z)
        except Exception:
            continue
    return {"ok": True}


def vyrez_jpeg(zid, i, strana=128):
    """Malý náhled jedné tváře ze záznamu (pro kartičku „Kdo je to?“)."""
    z = K.nacti(zid)
    subj = z.get("subjekty", [])
    if not 0 <= int(i) < len(subj) or "b" not in subj[int(i)]:
        raise K.ChybaKontroly(_("Neplatná tvář."))
    f = K.cesta_fotky(z)
    from .zpracovani import je_jpeg
    if not je_jpeg(f):
        raise K.ChybaKontroly(_("Fotka už na disku není."))
    x, y, w, h = subj[int(i)]["b"]
    klic = (str(f), f.stat().st_mtime_ns, x, y, w, h, strana)
    if klic in _CACHE_VYREZU:
        return _CACHE_VYREZU[klic]
    # dekódovat jen v takovém rozlišení, aby tvář měla aspoň ~strana px (u 45 Mpx fotky šetří čas i paměť)
    from .kompakt import rozmery
    sirka = rozmery(f)[0] or _sirka_jpeg(f)          # hlavička i za velkým EXIF (Z8 má náhledy v APP)
    redukce = cv2.IMREAD_REDUCED_COLOR_4
    if sirka:
        for faktor, r in ((8, cv2.IMREAD_REDUCED_COLOR_8), (4, cv2.IMREAD_REDUCED_COLOR_4), (2, cv2.IMREAD_REDUCED_COLOR_2)):
            if w * sirka / faktor >= strana * 0.8:
                redukce = r
                break
        else:
            redukce = cv2.IMREAD_COLOR
    img = cv2.imread(str(f), redukce)
    if img is None:
        raise K.ChybaKontroly(_("Fotka už na disku není."))
    H, W = img.shape[:2]
    cx, cy, r = (x + w / 2) * W, (y + h / 2) * H, max(w * W, h * H) * 0.85
    x0, y0, x1, y1 = int(max(0, cx - r)), int(max(0, cy - r)), int(min(W, cx + r)), int(min(H, cy + r))
    kus = img[y0:y1, x0:x1]
    if kus.size == 0:
        raise K.ChybaKontroly(_("Neplatná tvář."))
    kus = cv2.resize(kus, (strana, round(strana * kus.shape[0] / kus.shape[1])), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", kus, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise K.ChybaKontroly(_("Neplatná tvář."))
    if len(_CACHE_VYREZU) > 300:
        _CACHE_VYREZU.clear()
    _CACHE_VYREZU[klic] = buf.tobytes()
    return _CACHE_VYREZU[klic]


_CACHE_VYREZU = {}


def _sirka_jpeg(f):
    """Šířka JPEGu z hlavičky (bez dekódování obrázku); 0 = nepodařilo se."""
    try:
        with open(f, "rb") as h:
            data = h.read(256 * 1024)
    except OSError:
        return 0
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            return 0
        znacka = data[i + 1]
        if znacka in (0xD8, 0x01) or 0xD0 <= znacka <= 0xD7:
            i += 2
            continue
        delka = int.from_bytes(data[i + 2:i + 4], "big")
        if znacka in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            return int.from_bytes(data[i + 7:i + 9], "big")
        i += 2 + delka
    return 0


# ------------------------------------------------------------------ 2.9.3: panel „Jak se program učí“
TYDNU = 8
OKNO_USPESNOSTI = 4             # úspěšnost: poslední 4 týdny proti předchozím 4
MIN_TVARI_USPESNOST = 30        # z méně tváří by procento skákalo náhodou
HROMADNE = 120                  # tolik tváří uložených během jedné minuty = obnova zálohy, ne učení: datum neplatí
ZNA_DOBRE, ZNA = 5, 3           # kolik tváří (fotky + naučené) stačí


def prehled_uceni(naposledy=12):
    """Z čeho a jak rychle se program učí. Jen čte: fotky tváře (z Kontroly mají v názvu „kontrola-“), naučené
    výřezy (z oprav v Photo Mechanicu), samoučení, evidenci tváří od kolegů a týdenní statistiky."""
    import datetime as dt
    from collections import Counter
    from . import samouceni, statistiky
    from .databaze import VYREZY, slozka_vyrezu
    from .synchronizace import nacti_stav
    db = Databaze()
    try:
        cizi = set(nacti_stav().get("cizi", []))
    except Exception:
        cizi = set()
    koren = str(N.DATABAZE).rstrip("/") + "/"
    rel = lambda p: str(p)[len(koren):] if str(p).startswith(koren) else str(p)                       # noqa: E731
    try:
        slozky = {N.normalizuj(p.name) for p in VYREZY.iterdir()} if VYREZY.is_dir() else set()
    except OSError:
        slozky = set()
    pocty, zna, udalosti = Counter(), Counter(), []              # udalosti: (čas, zdroj, jméno, typ, id)
    samo = {}
    for x in samouceni.nacti():
        if x["k"] in db.osoby:
            samo[x["k"]] = samo.get(x["k"], 0) + 1
            pocty["samo"] += 1
            udalosti.append((float(x.get("cas") or 0), "samo", db.osoby[x["k"]].jmeno, "samo", x["vid"]))
    for k, o in db.osoby.items():
        tvari = samo.get(k, 0) + len(o.reference)
        soubory = [("foto", f) for f in o.reference]
        d = slozka_vyrezu(k)
        if N.normalizuj(d.name) in slozky:
            vyrezy = list((d / "plus").glob("*.jpg"))
            tvari += len(vyrezy)
            soubory += [("vyrez", f) for f in vyrezy]
        zna["dobre" if tvari >= ZNA_DOBRE else "zna" if tvari >= ZNA else "malo" if tvari else "nic"] += 1
        for typ, f in soubory:
            zdroj = "kolegove" if rel(f) in cizi else "pm" if typ == "vyrez" else \
                "kontrola" if f.name.startswith("kontrola-") else "fotky"
            pocty[zdroj] += 1
            if zdroj in ("pm", "kontrola"):
                try:
                    udalosti.append((f.stat().st_mtime, zdroj, o.jmeno, typ, f.name if typ == "foto" else f.stem))
                except OSError:
                    pass
    minuty = Counter(int(u[0] // 60) for u in udalosti if u[1] != "samo")
    udalosti = [u for u in udalosti if u[0] > 0 and (u[1] == "samo" or minuty[int(u[0] // 60)] <= HROMADNE)]
    dnes = dt.date.today()
    pondeli = [dnes - dt.timedelta(days=dnes.weekday() + 7 * i) for i in range(TYDNU - 1, -1, -1)]
    tydny = {p: {"od": p.isoformat(), "ty": 0, "samo": 0} for p in pondeli}
    tyden, lide, hranice = Counter(), set(), time.time() - 7 * 86400
    for cas, zdroj, jmeno, _typ, _id in udalosti:
        d = dt.date.fromtimestamp(cas)
        t = tydny.get(d - dt.timedelta(days=d.weekday()))
        if t:
            t["samo" if zdroj == "samo" else "ty"] += 1
        if cas >= hranice:
            tyden[zdroj] += 1
            lide.add(jmeno)
    statistiky.uloz_ted()
    st = statistiky.nacti().get("tydny", {})

    def uspesnost(dny):
        b = [st.get(statistiky._tyden(p), {}) for p in dny]
        a, n = (sum(int(x.get(k, 0) or 0) for x in b) for k in ("tvari_poznano", "tvari_nejiste"))
        return {"procent": round(100 * a / (a + n)) if a + n >= MIN_TVARI_USPESNOST else None, "tvari": a + n}
    predchozi = [pondeli[-1] - dt.timedelta(days=7 * i) for i in range(OKNO_USPESNOSTI, 2 * OKNO_USPESNOSTI)]
    posledni, videt = [], set()
    for cas, zdroj, jmeno, typ, ident in sorted(udalosti, reverse=True):
        if jmeno in videt:
            continue
        videt.add(jmeno)
        posledni.append({"cas": cas, "zdroj": zdroj, "jmeno": jmeno, "typ": typ, "id": ident})
        if len(posledni) >= naposledy:
            break
    return {"uspesnost": {"ted": uspesnost(pondeli[-OKNO_USPESNOSTI:]), "pred": uspesnost(predchozi)},
            "tydny": list(tydny.values()), "tyden": sum(tyden.values()), "tyden_lidi": len(lide),
            "zdroje": [{"zdroj": z, "celkem": pocty[z], "tyden": tyden[z] if z in ("kontrola", "samo", "pm") else None}
                       for z in ("kontrola", "samo", "pm", "fotky", "kolegove")],
            "zna": {k: zna[k] for k in ("dobre", "zna", "malo", "nic")}, "samo_zapnuto": samouceni.zapnuto(),
            "naposledy": posledni}
