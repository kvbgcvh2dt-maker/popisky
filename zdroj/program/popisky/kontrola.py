"""Kontrola popsaných fotek: potvrzení, oprava, nová osoba, ignorování – a hned přepis metadat.

Každá popsaná fotka má záznam (databaze/naucene/zaznamy/<id>.json) s tvářemi, jejich
rámečky (poměrově 0–1), návrhy a šablonou popisku. Ruční rozhodnutí se:
  - zapíše do fotky (popisek, Persons shown, klíčová slova, zmizí KONTROLA),
  - uloží jako výřez tváře k dané osobě (program ji příště pozná sám),
  - u omylu zapamatuje „tohle není X“.
"""
import json
import threading
from pathlib import Path

import cv2
import numpy as np

from . import nastaveni as N
from .databaze import Databaze, nacti_naucene, uloz_naucene, uloz_vyrez
from .i18n import _
from .nastaveni import ZAZNAMY, normalizuj


class ChybaKontroly(Exception):
    pass


def _zleva(subj):
    from .zpracovani import serad_zleva
    return serad_zleva(subj)


def _zaznam_cesta(zid):
    zid = "".join(c for c in str(zid) if c.isalnum())
    return ZAZNAMY / f"{zid}.json"


def nacti(zid):
    p = _zaznam_cesta(zid)
    if not p.exists():
        raise ChybaKontroly(_("Záznam fotky nebyl nalezen."))
    z = json.loads(p.read_text(encoding="utf-8"))
    if z.get("ceka") in ("odebrat", "presunout"):
        raise ChybaKontroly(_("Záznam fotky nebyl nalezen."))
    z["id"] = p.stem
    from .zpracovani import _velke_tvare_hlavni
    _velke_tvare_hlavni(z.get("subjekty", []))      # záznamy ze starších verzí: velký pojmenovaný obličej = v popisku
    return z


def _uloz(z):
    N.zapis_atomicky(_zaznam_cesta(z["id"]), json.dumps({k: v for k, v in z.items() if k != "id"}, separators=(",", ":")))


def cesta_fotky(z):
    if z.get("cesta"):
        return Path(z["cesta"])
    return N.HOTOVO / z.get("akce", "") / z.get("soubor", "")


def ke_kontrole(z):
    # chybějící funkce = taky KONTROLA ve fotce (stejné pravidlo jako při zápisu), dokud fotku fotograf neschválí
    return any(s.get("problem") and s.get("hlavni") for s in z.get("subjekty", [])) \
        or bool(z.get("chybi_funkce") and not z.get("funkce_ok"))


# ------------------------------------------------------------------ seznam a detail
_CACHE_SEZNAMU = {}          # cesta záznamu -> (mtime_ns, size, záznam) – seznam Kontroly nečte tisíce JSONů pokaždé


def _zaznamy_s_cache():
    vidno = set()
    for p in ZAZNAMY.glob("*.json"):
        try:
            st = p.stat()
            c = _CACHE_SEZNAMU.get(str(p))
            if c and c[0] == st.st_mtime_ns and c[1] == st.st_size:
                z = c[2]
            else:
                z = json.loads(p.read_text(encoding="utf-8"))
                _CACHE_SEZNAMU[str(p)] = (st.st_mtime_ns, st.st_size, z)
        except Exception:
            continue
        vidno.add(str(p))
        yield p, z
    for k in [k for k in list(_CACHE_SEZNAMU) if k not in vidno]:
        _CACHE_SEZNAMU.pop(k, None)


_EXISTUJE = {}               # cesta fotky -> (čas ověření, existuje)


def _je_soubor(f):
    """Existuje fotka? Na NASu je každý dotaz po síti – seznam Kontroly (stovky fotek) se obnovuje často."""
    import time
    k = str(f)
    c = _EXISTUJE.get(k)
    ted = time.monotonic()
    if c and ted - c[0] < 20:
        return c[1]
    ano = f.is_file()
    _EXISTUJE[k] = (ted, ano)
    if len(_EXISTUJE) > 20000:
        _EXISTUJE.clear()
    return ano


_CACHE_TVARI = {}             # id záznamu -> (čas uložení, matice otisků neurčených tváří)
MAX_TVARI_PORADI = 3000


def serad_podle_prinosu(out):
    """Kontrola od nejdůležitějšího (2.9.1): první je fotka, jejíž určení nejspíš vyřeší nejvíc dalších (tíž lidé
    čekají i jinde – po určení je program najde sám). Fotky, které nic dalšího neřeší, zůstanou v dosavadním pořadí.
    K fotce přidá „resi“ = kolika dalším fotkám pomůže."""
    from . import modely as M
    from .zpracovani import emb_dekod
    cekaji = [x for x in out if x["kontrola"]]
    if len(cekaji) < 3:
        return out
    try:
        aktivni = M.aktivni("tvare")
        prah = float(M.prahy(aktivni).get("SHLUK", 0.5))
    except Exception:
        return out
    E, ceho, delka = [], [], None
    for f, x in enumerate(cekaji):
        z = (_CACHE_SEZNAMU.get(str(ZAZNAMY / f"{x['id']}.json")) or (0, 0, None))[2]      # právě je četl seznam()
        if z is None or z.get("m", "sface-2021dec") != aktivni["id"]:
            continue
        c = _CACHE_TVARI.get(x["id"])
        if c is None or c[0] is not z:
            tv = [emb_dekod(s["e"]) for s in z["subjekty"] if s.get("e") and s.get("hlavni") and s.get("problem")
                  and not s.get("osoba") and not s.get("ignorovat")]
            c = _CACHE_TVARI[x["id"]] = (z, tv)
        for e in c[1]:
            if delka is None:
                delka = len(e)
            if len(e) == delka:
                E.append(e)
                ceho.append((x["akce"], f))
        if len(E) > MAX_TVARI_PORADI:
            break
    if len(_CACHE_TVARI) > 5000:
        _CACHE_TVARI.clear()
    if len(E) < 2:
        return out
    E = np.stack(E)
    akce = {a: i for i, a in enumerate(dict.fromkeys(a for a, _f in ceho))}
    ak = np.array([akce[a] for a, _f in ceho])
    fo = np.array([f for _a, f in ceho])
    podobne = (E @ E.T >= prah) & (ak[:, None] == ak[None, :]) & (fo[:, None] != fo[None, :])
    # fotka -> čekající tváře jinde, které by se jejím určením vyřešily
    pomuze = {}
    for i in np.flatnonzero(podobne.any(1)):
        pomuze.setdefault(int(fo[i]), set()).update(np.flatnonzero(podobne[i]).tolist())
    zbyva = {f: set(t) for f, t in pomuze.items()}
    poradi, hotove = [], set()
    while zbyva:
        f = max(zbyva, key=lambda f: (len({int(fo[t]) for t in zbyva[f]}), -f))
        if not zbyva[f]:
            break
        poradi.append(f)
        cekaji[f]["resi"] = len({int(fo[t]) for t in zbyva[f]})
        hotove |= zbyva.pop(f) | set(np.flatnonzero(fo == f).tolist())
        for g in list(zbyva):
            zbyva[g] -= hotove
    prvni = set(poradi)
    return [cekaji[f] for f in poradi] + [x for f, x in enumerate(cekaji) if f not in prvni] + [x for x in out if not x["kontrola"]]


def seznam(akce=None, jen_kontrola=False, limit=3000):
    db = Databaze()
    out = []
    if not ZAZNAMY.exists():
        return out
    for p, z in list(_zaznamy_s_cache()):
        if akce and z.get("akce") != akce and akce not in (z.get("akce_vse") or []):
            continue
        if "subjekty" not in z or z.get("ceka") in ("odebrat", "presunout") or not _je_soubor(cesta_fotky(z)):
            continue
        k = ke_kontrole(z) and z.get("ceka") != "publikum"
        if jen_kontrola and not k:
            continue
        jm = [db.osoby[s["osoba"]].jmeno if s.get("osoba") in db.osoby else s.get("osoba")
              for s in _zleva(z["subjekty"]) if s.get("osoba") and s.get("hlavni")]
        out.append({"id": p.stem, "soubor": z.get("soubor"), "akce": z.get("akce"), "cas": z.get("cas", p.stat().st_mtime),
                    "kontrola": k, "duvody": [s["problem"] for s in z["subjekty"] if s.get("problem") and s.get("hlavni")],
                    "jmena": jm, "publikum": bool(z.get("publikum"))})
    out.sort(key=lambda x: (not x["kontrola"], -x["cas"], x["soubor"] or ""))
    return out[:limit]


def akce_se_zaznamy(hotovy=None):
    vys = {}
    for x in (hotovy if hotovy is not None else seznam(limit=100000)):
        a = vys.setdefault(x["akce"], {"akce": x["akce"], "fotek": 0, "ke_kontrole": 0})
        a["fotek"] += 1
        a["ke_kontrole"] += int(x["kontrola"])
    return sorted(vys.values(), key=lambda a: a["akce"] or "")


def _doplnit_ramecky(z):
    """Starší záznamy (bez rámečků): rámečky se dopočítají znovu z fotky."""
    if all("b" in s for s in z["subjekty"]):
        return z
    from .tvare import TvarovyModel
    from .zpracovani import emb_dekod
    img = cv2.imread(str(cesta_fotky(z)), cv2.IMREAD_REDUCED_COLOR_2)
    if img is None:
        return z
    H, W = img.shape[:2]
    tvare = TvarovyModel().najdi(img)
    for s in z["subjekty"]:
        e = emb_dekod(s.get("e", s.get("emb")))
        if e is None or not tvare or len(e) != len(tvare[0]["emb"]):
            continue                      # záznam z jiného modelu – otisky se nedají porovnat
        t = max(tvare, key=lambda t: float(t["emb"] @ e))
        x, y, w, h = t["box"]
        s.setdefault("b", [x / W, y / H, w / W, h / H])
        s.setdefault("tvar", True)
    return z


def skupina_akce(nazev, db=None):
    """Skupina, do které nejspíš patří nový člověk z této akce: u zápasu skupina lidí z obou klubů (Hokej),
    jinak jediná skupina vybraná v popisku (Politici)."""
    if not nazev:
        return ""
    try:
        a = N.nacti_akci(N.cesta_akce(nazev))
    except Exception:
        return ""
    db = db or Databaze()
    from collections import Counter
    kluby = {k for k, _ in a.tymy}
    from . import sporty as SP
    mapa = SP.nacti_kluby()
    c = Counter(SP.sport_klubu(k, mapa=mapa)[0] for k in kluby)       # nastavený sport klubů má přednost
    c.pop("", None)
    if c:
        return c.most_common(1)[0][0]
    c = Counter(o.skupina for o in db.osoby.values() if o.skupina and o.klub in kluby)
    if c:
        return c.most_common(1)[0][0]
    sk = [x for x in (a.skupiny or []) if x and x not in ("vše", "*")]
    return sk[0] if len(sk) == 1 else ""


def detail(zid):
    z = _doplnit_ramecky(nacti(zid))
    db = Databaze()

    def jmeno(k):
        return db.osoby[k].jmeno if k in db.osoby else (k or "")
    subj = []
    for i, s in enumerate(z["subjekty"]):
        if "b" not in s or s.get("skryto"):
            continue
        subj.append({"i": i, "b": s["b"], "hlavni": s.get("hlavni", False), "tvar": s.get("tvar", True),
                     "osoba": jmeno(s.get("osoba")) if s.get("osoba") else "",
                     "cislo": db.osoby[s["osoba"]].cislo if s.get("osoba") in db.osoby else "",
                     "kod": db.osoby[s["osoba"]].kod if s.get("osoba") in db.osoby else "",
                     "navrh": jmeno(s.get("navrh")) if s.get("navrh") else "",
                     "zdroj": s.get("zdroj", ""), "problem": s.get("problem", ""), "ignorovat": s.get("ignorovat", False),
                     **({"po": s["po"]} if s.get("po") else {}), **({"neuceno": s["neuceno"]} if s.get("neuceno") else {})})
    if ceka_zapis(cesta_fotky(z)):                 # zápis do fotky ještě běží na pozadí – platí text ze záznamu
        m = {"popisek": z.get("popisek") or "", "osoby": [jmeno(s["osoba"]) for s in _zleva(z["subjekty"])
                                                         if s.get("osoba") and s.get("hlavni")]}
        m_slova = None
    else:
        m = _meta(cesta_fotky(z))
        m_slova = m
    return {"id": z["id"], "soubor": z.get("soubor"), "akce": z.get("akce"), "cesta": str(cesta_fotky(z)),
            "skupina_akce": skupina_akce(z.get("akce"), db),
            "popisek": m["popisek"], "osoby": m["osoby"], "kontrola": ke_kontrole(z), "subjekty": subj,
            "slova": slova_fotky(z, m_slova), "nanecisto": bool(z.get("nanecisto")),
            "nedavne": nedavne(z.get("akce", ""), {s.get("osoba") for s in z.get("subjekty", []) if s.get("osoba")}, db),
            "priorita": priorita_hledani(z, db)}


def priorita_hledani(z, db):
    """Pro hledání v „Kdo je to?“: kdo do této akce patří – lidé z jejích fotek (a nedávno určení),
    skupiny a kluby akce. Divadlo → nejdřív herci, ne politici se stejnými písmeny ve funkci."""
    akce = z.get("akce", "")
    try:
        a = _akce_zaznamu(z)
        skupiny = [x for x in (a.skupiny or []) if normalizuj(x) not in ("vse", "vše", "*")]
        kluby = [k for k, _b in (a.tymy or [])]
    except Exception:
        skupiny, kluby = [], []
    sk = skupina_akce(akce, db)
    if sk and sk not in skupiny:
        skupiny.append(sk)
    return {"lide": nedavne(akce, (), db, pocet=200), "skupiny": skupiny, "kluby": kluby}


def _nedavne_soubor():
    return N.MEZIPAMET / "nedavne_jmena.json"


def _zapamatuj_nedavne(klic, akce):
    """Lidé, které fotograf v Kontrole naposledy určil – v okně „Kdo je to?“ jsou nahoře (v jedné akci se opakují)."""
    import time
    try:
        d = json.loads(_nedavne_soubor().read_text(encoding="utf-8"))
        d = d if isinstance(d, list) else []
    except (OSError, ValueError):
        d = []
    d = [x for x in d if isinstance(x, dict) and not (x.get("k") == klic and x.get("a") == akce)]
    d.insert(0, {"k": klic, "a": akce, "t": time.time()})
    try:
        N.zapis_atomicky(_nedavne_soubor(), json.dumps(d[:60], ensure_ascii=False))
    except OSError:
        pass


def nedavne(akce, vynechat=(), db=None, pocet=8):
    """Jména pro rychlý výběr: nedávno ručně určení v této akci, pak lidé z jiných fotek této akce,
    pak nedávno určení jinde. Bez lidí, kteří už na fotce jsou."""
    db = db or Databaze()
    try:
        d = json.loads(_nedavne_soubor().read_text(encoding="utf-8"))
        d = d if isinstance(d, list) else []
    except (OSError, ValueError):
        d = []
    poradi = [x.get("k") for x in d if isinstance(x, dict) and x.get("a") == akce]
    if akce and ZAZNAMY.exists():
        zaz = sorted(((_CACHE_SEZNAMU.get(str(p), (0,))[0], z) for p, z in list(_zaznamy_s_cache())
                      if z.get("akce") == akce), key=lambda x: -x[0])[:300]
        for _t, z in zaz:
            poradi += [s.get("osoba") for s in z.get("subjekty", []) if s.get("osoba") and s.get("hlavni")]
    poradi += [x.get("k") for x in d if isinstance(x, dict) and x.get("a") != akce]
    out = []
    for k in dict.fromkeys(poradi):
        if k and k not in vynechat and k in db.osoby:
            out.append(db.osoby[k].jmeno)
            if len(out) >= pocet:
                break
    return out


def _akce_zaznamu(z):
    p_akce = N.cesta_akce(z.get("akce", ""))
    return N.nacti_akci(p_akce) if p_akce.exists() else N.Akce(nazev=z.get("akce", ""), format_jmena="{jmeno}")


def _automaticka_slova(z):
    """Klíčová slova, která program dává sám: z popisku (akce) + jména a kluby lidí na fotce."""
    jen_auto = [x for x in (z.get("slova") or []) if x not in (z.get("slova_rucne") or [])]
    return list(dict.fromkeys(list(_akce_zaznamu(z).klicova_slova) + jen_auto))


def slova_fotky(z, meta=None):
    """Klíčová slova, jak budou / jsou ve fotce (bez štítku KONTROLA)."""
    kontrola = N.nacti_nastaveni()["KLICOVE_SLOVO_KONTROLA"]
    if not z.get("nanecisto") and meta is not None:
        return [x for x in meta.get("klicova_slova", []) if x != kontrola]
    bez = set(z.get("slova_bez") or [])
    return [x for x in dict.fromkeys(_automaticka_slova(z) + list(z.get("slova_rucne") or [])) if x not in bez and x != kontrola]


def uloz_slova(zid, slova):
    """Fotograf v Kontrole upravil klíčová slova fotky: navíc přidaná si záznam pamatuje (přežijí i opravu jmen),
    odebraná automatická taky. Zapsaná fotka se upraví hned, načtená až při „Popsat fotky“."""
    foto = cesta_fotky(nacti(zid))
    # nejdřív dopsat čekající zápis téže fotky (jinak by se slova přepsala). Server drží u POST /api/kontrola/*
    # zámek databáze – zapisovač ho po zápisu fotky potřebuje taky, takže se čeká bez něj (audit 3 F: dřív
    # okno i celá databáze zamrzly na celý limit čekání, 60 s)
    _bez_zamku_db(lambda: _pockej_na_fotku(foto))
    with N.ZAMEK_DB:
        return _uloz_slova(zid, slova)


def _bez_zamku_db(f):
    """Spustí f() s dočasně úplně uvolněným N.ZAMEK_DB (RLock – i vnořeně drženým), pak ho vrátí.
    Jen pro čekání na zapisovač na pozadí, dřív než se cokoli z databáze načte."""
    zamek = N.ZAMEK_DB
    stav = None
    try:
        if zamek._is_owned():
            stav = zamek._release_save()
    except AttributeError:
        stav = None
    try:
        return f()
    finally:
        if stav is not None:
            zamek._acquire_restore(stav)


def _uloz_slova(zid, slova):
    z = nacti(zid)
    kontrola = N.nacti_nastaveni()["KLICOVE_SLOVO_KONTROLA"]
    chci = [x for x in dict.fromkeys(str(x).strip()[:120] for x in (slova or [])) if x and x != kontrola][:300]
    foto = cesta_fotky(z)
    pred = slova_fotky(z, None if z.get("nanecisto") else _meta(foto))
    auto = _automaticka_slova(z)
    z["slova_rucne"] = [x for x in chci if x not in auto]
    z["slova_bez"] = [x for x in auto if x not in chci]
    if not z.get("nanecisto"):
        from .metadata import sdileny
        et = sdileny()
        try:
            et.zapis(foto, pridat_slova=chci, odebrat_slova=[x for x in pred if x not in chci])
            for f in [Path(c) for c in z.get("kopie") or [] if Path(c).is_file() and Path(c) != foto]:
                try:
                    et.zapis(f, pridat_slova=chci, odebrat_slova=[x for x in pred if x not in chci])
                except Exception:
                    pass
        finally:
            et.zavri()
    _uloz(z)
    return detail(zid)


def _meta(p):
    from .metadata import sdileny
    et = sdileny(cteni=True)
    try:
        return et.precti(p)
    finally:
        et.zavri()


# ------------------------------------------------------------------ uložení rozhodnutí
def uloz(zid, prirazeni):
    """Rozhodnutí fotografa – pod zámkem databáze (N.ZAMEK_DB): záznam fotky zároveň mění přepočet na pozadí,
    zapisovač metadat a otevření fotky (prehodnot); bez zámku by se jedno z rozhodnutí ztratilo."""
    with N.ZAMEK_DB:
        return _uloz_rozhodnuti(zid, prirazeni)


def _uloz_rozhodnuti(zid, prirazeni):
    """prirazeni: [{"i": index, "co": "osoba"|"nova"|"ignorovat"|"odebrat"|"potvrdit",
                    "jmeno": "...", "data": {skupina, klub, cislo, strana, popis}}]
       Vrací nový detail fotky."""
    from . import samouceni
    from . import sprava as S
    from .kompakt import vyrez_tvare

    z = _doplnit_ramecky(nacti(zid))
    foto = cesta_fotky(z)
    if not foto.is_file():
        raise ChybaKontroly(_("Fotka už na disku není."))
    img = cv2.imread(str(foto), cv2.IMREAD_COLOR)
    if img is None:
        raise ChybaKontroly(_("nelze načíst obrázek"))
    H, W = img.shape[:2]
    db = Databaze()
    gal = nacti_naucene()
    model = None

    def vyrez_px(s):
        x, y, w, h = s["b"]
        return (x * W, y * H, w * W, h * H)

    def zarovnany_vyrez(s):
        nonlocal model
        if not s.get("tvar"):
            return None
        from .tvare import TvarovyModel
        model = model or TvarovyModel()
        x, y, w, h = vyrez_px(s)
        pad = 0.6
        x0, y0 = int(max(0, x - pad * w)), int(max(0, y - pad * h))
        x1, y1 = int(min(W, x + w * (1 + pad))), int(min(H, y + h * (1 + pad)))
        kus = img[y0:y1, x0:x1]
        tv = model.najdi(kus, max_strana=1600, s_vyrezem=True)
        if not tv:
            return None
        # tvář, která sedí na rámeček ze záznamu – ne největší ve výřezu (větší soused na lavičce / v tlačenici
        # by jinak skončil jako „tohle není X“ nebo jako fotka tváře u jiného člověka)
        ex, ey = x - x0, y - y0

        def prekryv(t):
            tx, ty, tw, th = (float(v) for v in t["box"][:4])
            iw = max(0.0, min(tx + tw, ex + w) - max(tx, ex))
            ih = max(0.0, min(ty + th, ey + h) - max(ty, ey))
            prunik = iw * ih
            return prunik / max(1e-6, tw * th + w * h - prunik)
        nej = max(tv, key=prekryv)
        return nej if prekryv(nej) >= 0.2 else None

    omyly, rucne_urceno, zameny = [], [0], []
    for p in prirazeni:
        i = int(p.get("i", -1))
        novy = p.get("novy")
        if i == -1 and isinstance(novy, dict):
            # člověk bez nalezené tváře (zády, v zákrytu): fotograf klikl do fotky -> nový rámeček
            try:
                bx, by, bw, bh = (min(1.0, max(0.0, float(novy.get(k, 0)))) for k in ("x", "y", "w", "h"))
            except (TypeError, ValueError):
                raise ChybaKontroly(_("Neplatná tvář."))
            bw, bh = max(0.02, bw), max(0.02, bh)
            # „x“ ostatních subjektů je v pixelech zmenšeného obrázku z rozpoznání – stejné měřítko
            pomery = sorted(float(q["x"]) / (q["b"][0] + q["b"][2] / 2) for q in z["subjekty"]
                            if q.get("b") and q.get("x") and (q["b"][0] + q["b"][2] / 2) > 0.02)
            sirka = pomery[len(pomery) // 2] if pomery else W / 2
            z["subjekty"].append({"x": round((bx + bw / 2) * sirka, 1), "b": [round(bx, 4), round(by, 4), round(bw, 4), round(bh, 4)],
                                  "hlavni": True, "osoba": None, "navrh": None, "zdroj": "", "problem": "", "typ": "rucne",
                                  "tvar": False, "e": None, "pridano": True})
            i = len(z["subjekty"]) - 1
        if not 0 <= i < len(z["subjekty"]):
            raise ChybaKontroly(_("Neplatná tvář."))
        s = z["subjekty"][i]
        co = p.get("co")
        puvodni = s.get("osoba")
        zamena_pred = puvodni or s.get("navrh")               # koho tam viděl program (přehled záměn)
        s.pop("vj", None)
        if s.get("e"):                                        # rozhodl fotograf – samonaučená tvář z téhle fotky končí
            from .zpracovani import emb_dekod
            samouceni.zrus(z["id"], emb_dekod(s["e"]))
        auto = bool(puvodni) and not s.get("rucne")          # jméno napsal program sám
        if co == "ignorovat":
            s.update(osoba=None, hlavni=False, problem="", ignorovat=True, rucne=True)
            continue
        if co == "odebrat" and auto:
            omyly.append(puvodni)
        if co == "odebrat":
            # „To není on“: program se poučí – tuhle tvář už k tomu člověku nepřiřadí (jinak se z něj stane „magnet“)
            spatne = puvodni or s.get("navrh")
            if puvodni and s.get("rucne"):
                _zrus_referenci_kontroly(db, puvodni, z["id"], i)
                db = Databaze()
            if spatne:
                t = zarovnany_vyrez(s)
                if t is not None:
                    gz = gal.setdefault(spatne, {"jmeno": spatne, "plus": [], "minus": []})
                    gz["minus"].append(np.asarray(t["emb"], np.float32))
                    uloz_vyrez(spatne, "minus", t["vyrez"])
            if spatne and not s.get("rucne"):
                s["zam"] = spatne                 # kdo to doopravdy je, řekne fotograf možná hned potom
            s.update(osoba=None, navrh=None, problem=_("neznámá osoba") if s.get("hlavni") else "", rucne=True)
            continue
        if co == "potvrdit":
            if not (s.get("osoba") or s.get("navrh")):
                raise ChybaKontroly(_("Není co potvrdit."))
            jmeno = db.osoby[s.get("osoba") or s.get("navrh")].jmeno if (s.get("osoba") or s.get("navrh")) in db.osoby \
                else (s.get("osoba") or s.get("navrh"))
        elif co == "nova":
            d = dict(p.get("data") or {})
            d["jmeno"] = p.get("jmeno", "")
            if not (d.get("skupina") or "").strip():
                d["skupina"] = skupina_akce(z.get("akce"), db)          # hokej -> Hokej, politika -> Politici
            try:
                jmeno = S.uloz_osobu(None, d)
            except S.Chyba as e:
                raise ChybaKontroly(str(e))
            from . import nove
            nove.oznac(jmeno, z.get("akce", ""), z.get("soubor", ""))     # v Databázi nahoře „k doplnění“
            db = Databaze()
        elif co == "osoba":
            jmeno = (p.get("jmeno") or "").strip()
            if not db.osoba(jmeno):
                raise ChybaKontroly(_("Osobu {o} jsem v databázi nenašel.", o=jmeno))
            jmeno = db.osoba(jmeno).jmeno
        else:
            raise ChybaKontroly(_("Neplatná tvář."))
        klic = normalizuj(jmeno)
        _zapamatuj_nedavne(klic, z.get("akce", ""))
        if auto and puvodni != klic:
            omyly.append(puvodni)
        if not (auto and puvodni == klic):
            rucne_urceno[0] += 1
        if puvodni and puvodni != klic and s.get("rucne"):
            _zrus_referenci_kontroly(db, puvodni, z["id"], i)     # fotograf opravil své vlastní určení
            db = Databaze()
        # tvář se uloží k osobě jako malý výřez -> příště ji pozná sám
        t = zarovnany_vyrez(s)
        if t is not None and _zrus_omyl(klic, t):
            from .sprava import _prepocitej_naucene
            uloz_naucene(gal)
            _prepocitej_naucene(klic)
            gal = nacti_naucene()
        if t is not None and model is not None and model.je_sum(t["emb"]):
            t = None                     # zátylek / logo / rozmazaná hlava: jméno ano, ale jako fotka tváře se neuloží
        # profil, helma z boku, malá tvář nebo fotografova volba „Jen zapsat jméno“: jméno do popisku ano,
        # učit se z toho ne – jinak by se z hráče stal magnet na všechny helmy z boku
        neucit = "rucne" if p.get("jen_jmeno") else ""
        # 2.8.8: fotograf „Jen zapsat jméno“ výslovně odškrtl → učit se (okno to slibuje: „Když odškrtneš, naučí se
        # z ní“); automatické důvody (profil, malá, nepodobá se) tu neplatí – jen šum / zátylek dál ne
        vynutit = bool(p.get("ucit")) and not neucit
        if not neucit and not vynutit and s.get("po"):                 # pohled změřený už při popisování (celá fotka)
            from .tvare import proc_neucit
            try:
                neucit = proc_neucit(float(s["po"][0]), float(s["po"][1]))
            except (TypeError, ValueError, IndexError):
                neucit = ""
        if t is not None and not vynutit:
            neucit = neucit or _proc_neucit(t, klic, model, db, gal)
            if neucit:
                t = None
        if neucit:
            s["neuceno"] = neucit
            if p.get("jen_jmeno"):                         # dodatečně „neučit“: fotka tváře z této fotky u člověka pryč
                _zrus_referenci_kontroly(db, klic, z["id"], i)
                db = Databaze()
        else:
            s.pop("neuceno", None)
        if t is not None:
            x, y, w, h = vyrez_px(s)
            o = db.osoba(jmeno)
            uz_je = o and any(f.name.startswith(f"kontrola-{z['id'][:8]}-{i}.") for f in o.reference)
            if not uz_je and not (o and len(o.reference) >= 30):    # referencí stačí rozumný počet; stejnou znovu ne
                ok, buf = cv2.imencode(".jpg", vyrez_tvare(img, (x, y, w, h)), [cv2.IMWRITE_JPEG_QUALITY, 90])
                if ok:
                    # ve výřezu může být kus souseda (hokej, tlačenice): ostatní obličeje se zakryjí,
                    # aby fotka nebyla „2× obličej“ a nenaučil se sousedův
                    x0, y0 = max(0, x - 0.6 * w), max(0, y - 0.6 * h)
                    cw, ch = min(W, x + 1.6 * w) - x0, min(H, y + 1.7 * h) - y0
                    box = ((x - x0) / cw, (y - y0) / ch, w / cw, h / ch) if cw > 0 and ch > 0 else None
                    sk_os = o.skupina if o and o.skupina else (p.get("data") or {}).get("skupina")
                    try:
                        S.pridej_fotku(jmeno, f"kontrola-{z['id'][:8]}-{i}.jpg", buf.tobytes(), skupina=sk_os, box=box)
                    except S.Chyba:
                        S.pridej_fotku(jmeno, f"kontrola-{z['id'][:8]}-{i}.jpg", buf.tobytes(), skupina=sk_os)
            # omyl: zapamatovat „tohle není X“
            spatne = puvodni or (s.get("navrh") if co != "potvrdit" else None)
            if spatne and spatne != klic:
                gz = gal.setdefault(spatne, {"jmeno": spatne, "plus": [], "minus": []})
                gz["minus"].append(np.asarray(t["emb"], np.float32))
                uloz_vyrez(spatne, "minus", t["vyrez"])
        if (not s.get("rucne") or s.get("zam")) and s.get("e"):
            # záměna: program napsal / navrhl někoho jiného, nebo se tvář podobala někomu jinému než číslo dresu
            for spatny in dict.fromkeys(x for x in (None if s.get("rucne") else zamena_pred, s.get("zam")) if x and x != klic):
                zameny.append({"spatne": spatny, "spravne": klic, "zid": z["id"], "i": i, "e": s["e"], "m": z.get("m", "sface-2021dec")})
        s.pop("zam", None)
        s.update(osoba=klic, hlavni=True, problem="", ignorovat=False, zdroj=_("ručně"), rucne=True)
        # jeden člověk je na fotce jen jednou: jinou tvář, kterou mu program přiřadil sám, už určit znovu
        for j, s2 in enumerate(z["subjekty"]):
            if j != i and s2.get("osoba") == klic and not s2.get("rucne"):
                s2.update(osoba=None, navrh=None, zdroj="", typ="",
                          problem=_("neznámá osoba") if s2.get("hlavni") else "")
                if _tentyz_clovek(s, s2):
                    # celá postava téhož hráče (poznaná podle čísla dresu) není další neznámý člověk
                    s2.update(hlavni=False, problem="", skryto=True)
        db = Databaze()

    uloz_naucene(gal)
    from .statistiky import pricti
    pricti(rozhodnuti=len(prirazeni), tvari_rucne=rucne_urceno[0], omylu=len(omyly))
    from .statistiky import zapis_omyl
    for k in omyly:
        zapis_omyl(k)
    if zameny:
        from .zameny import zapis as zapis_zameny
        zapis_zameny(zameny)
    _prepis_fotku(z, foto)
    z["nauceno"] = [s["osoba"] for s in _zleva(z["subjekty"]) if s.get("osoba") and s.get("hlavni")]
    z["kontrola"] = [s["problem"] for s in z["subjekty"] if s.get("problem") and s.get("hlavni")] \
        + ([_("chybí funkce")] if z.get("chybi_funkce") and not z.get("funkce_ok") else [])
    _uloz(z)
    return detail(z["id"])


def _tentyz_clovek(s, s2):
    """s = koho fotograf určil, s2 = postava bez tváře se stejným jménem: má postava s2 hlavu tam, kde je s?"""
    from .zpracovani import hlava_postavy
    return not s2.get("tvar", True) and bool(s.get("b") and s2.get("b")) and hlava_postavy(s["b"], s2["b"])


def _zrus_referenci_kontroly(db, klic, zid, i):
    """Fotograf změnil své vlastní určení: fotka tváře, kterou Kontrola k omylem určenému člověku přidala, pryč
    (jinak by u něj zůstala cizí tvář)."""
    o = db.osoby.get(klic) if klic else None
    if not o:
        return
    from . import sprava as S
    for f in list(o.reference):
        if f.name.startswith(f"kontrola-{zid[:8]}-{i}.") or f.name.startswith(f"kontrola-{zid[:8]}-{i}-"):
            try:
                from .sdileni import _dhash_souboru
                from . import opravy as O
                h = _dhash_souboru(f) if O.mozna_u_kolegu(f) else None
                S.smaz_fotku(o.jmeno, f.name)
                if h is not None:          # audit 7 P: fotka tváře už mohla odejít kolegům – smazat i u nich
                    O.zaznamenej("smazat_tvar", {"jmeno": o.jmeno, "dhash": format(h, "x")})
            except Exception:
                pass


def _zrus_omyl(klic, t):
    """Fotograf přiřadil tvář člověku, u kterého dřív řekl „Není to on“ (omyl): ten zapamatovaný omyl už neplatí."""
    from .databaze import id_vyrezu, vyrezy_osoby
    from .sprava import zrus_omyl_vyrez
    if not klic or t is None:
        return False
    zmena = False
    vid = id_vyrezu(t["vyrez"])
    for f in vyrezy_osoby(klic, "minus"):
        if f.stem == vid:
            zrus_omyl_vyrez(klic, f); zmena = True
            continue
        img = cv2.imread(str(f))
        if img is not None:
            from .tvare import TvarovyModel
            try:
                e = TvarovyModel().otisk_vyrezu(img)
                if float(np.asarray(e, np.float32) @ np.asarray(t["emb"], np.float32)) > 0.9:
                    zrus_omyl_vyrez(klic, f); zmena = True
            except Exception:
                pass
    return zmena


def hotovo_zbytek_ignorovat(zid, vse=False):
    """„Fotka je v pořádku“: všechny nevyřešené tváře se ignorují a KONTROLA zmizí.
    vse=True: ignorovat úplně všechny (fanoušci, publikum) – i ty, které program pojmenoval."""
    with N.ZAMEK_DB:
        return _hotovo(zid, vse)


def _hotovo(zid, vse=False):
    z = nacti(zid)
    if z.get("chybi_funkce") and not z.get("funkce_ok"):
        z["funkce_ok"] = True              # fotograf fotku schválil i bez funkce – KONTROLA kvůli funkci zmizí
        _uloz(z)
    if vse:
        return uloz(zid, [{"i": i, "co": "ignorovat"} for i, s in enumerate(z["subjekty"])
                          if s.get("hlavni") or s.get("osoba")])
    pr = [{"i": i, "co": "ignorovat"} for i, s in enumerate(z["subjekty"])
          if s.get("hlavni") and not s.get("osoba")]
    # „X je na fotce dvakrát“: v popisku je X jednou – to fotograf schválil. Která tvář je jeho, nevíme:
    # jméno zůstane u jedné (ruční / podle tváře), ostatní se ignorují a z žádné se program neučí
    # (dřív se potvrzovaly obě: cizí tvář u X, a druhé potvrzení skončilo chybou „Není co potvrdit“)
    from collections import Counter
    vicekrat = {k for k, c in Counter(s["osoba"] for s in z["subjekty"]
                                      if s.get("osoba") and s.get("hlavni") and not s.get("ignorovat")).items() if c > 1}
    hotove = set()
    for k in vicekrat:
        idx = [i for i, s in enumerate(z["subjekty"]) if s.get("osoba") == k and s.get("hlavni") and not s.get("ignorovat")]
        nech = next((i for i in idx if z["subjekty"][i].get("rucne")), None)
        if nech is None:
            nech = next((i for i in idx if z["subjekty"][i].get("typ") == "tvar"), idx[0])
        pr = [{"i": i, "co": "ignorovat"} for i in idx if i != nech] + pr
        if not z["subjekty"][nech].get("rucne"):
            pr.append({"i": nech, "co": "potvrdit", "jen_jmeno": True})
        hotove.update(idx)
    for i, s in enumerate(z["subjekty"]):
        if i in hotove:
            continue
        if s.get("osoba") and s.get("problem"):
            pr.append({"i": i, "co": "potvrdit"})
        elif s.get("osoba") and s.get("hlavni") and s.get("tvar") and not s.get("rucne") \
                and s.get("typ") in ("cislo", "popisek"):
            # fotograf fotku schválil: tvář poznaná podle čísla dresu / popisku se uloží k člověku,
            # příště ho program pozná i podle tváře
            pr.append({"i": i, "co": "potvrdit"})
    r = uloz(zid, pr)
    r["potvrzeno"] = any(p["co"] == "potvrdit" for p in pr)
    return r


NESHODA_REZERVA = 0.08


def _proc_neucit(t, klic, model, db, gal):
    """Proč se z této tváře neučit: 'profil' / 'mala' / 'neshoda' (ze 3/4 a nepodobá se jeho fotkám), nebo ''."""
    from .tvare import pohled, proc_neucit, podobnost
    try:
        n, o = t.get("pohled") or pohled(t["_f"])
    except Exception:
        return ""
    duvod = proc_neucit(n, o, float(t["box"][2]))
    if duvod or n <= 0.2 or model is None:
        return duvod
    try:
        casti = []
        # jen fotky tváře tohoto člověka (audit 7 L: dřív se kvůli jednomu kliknutí počítala celá databáze)
        ref, _p = db.reference_embeddingy(model, lambda *_a: None, jen={klic})
        if klic in ref and len(ref[klic]):
            casti.append(np.asarray(ref[klic], np.float32))
        plus = (gal.get(klic) or {}).get("plus") or []
        if plus:
            casti.append(np.stack([np.asarray(x, np.float32) for x in plus]))
        if casti:
            g = np.concatenate(casti)
            # „nepodobá se jeho fotkám“ jen u tváře JASNĚ odlišné (helma, cizí tvář) a když už má pár fotek;
            # jinak fotografovo ruční určení platí – právě nový úhel / světlo je to, co se program potřebuje naučit
            # (2.7.8: dřív stačilo být pod „možná“ – u divadla se pak nenaučil skoro nic)
            if len(g) >= 3 and podobnost(np.asarray(t["emb"], np.float32), g) < \
                    float(model.prahy.get("MOZNA_SHODA", 0.38)) - NESHODA_REZERVA:
                return "neshoda"
    except Exception:
        return ""
    return ""


def oznac_publikum(ids):
    """Hromadně: vybrané fotky jsou publikum (sál, tribuna). Neznámí a nejistí lidé se ignorují,
    štítek KONTROLA zmizí a fotka se přesune mezi Publikum. Jistě poznaná jména zůstanou;
    nic se neučí (ani „to není on“). Vrací počet označených fotek."""
    n = 0
    for zid in ids:
        zid = str(zid)
        if not zid.isalnum() or not _zaznam_cesta(zid).exists():
            continue
        try:
            with N.ZAMEK_DB:
                z = nacti(zid)
                if z.get("chybi_funkce"):
                    z["funkce_ok"] = True
                    _uloz(z)
                uloz(zid, [{"i": i, "co": "ignorovat"} for i, s in enumerate(z.get("subjekty", []))
                           if not s.get("ignorovat") and (not s.get("osoba") or s.get("problem"))])
                z = nacti(zid)
                z["publikum"] = True
                z.pop("ceka", None)
                _uloz(z)
            n += 1
        except ChybaKontroly:
            continue
    return n


def prehodnot(zid):
    """Otevřená fotka se porovná znovu s aktuální databází: tváře, které program při popisování neznal
    nebo si nebyl jistý, mezitím mohly dostat fotky v Kontrole (i z jiných snímků stejné série) nebo naučené tváře.
    Ručně určené a ignorované tváře se nemění. Vrací True, když se něco změnilo (fotka se hned přepíše)."""
    from .tvare import TvarovyModel
    from .zpracovani import Popisovac, emb_dekod
    z = nacti(zid)
    kandidati = [s for s in z.get("subjekty", []) if s.get("e") and s.get("tvar", True) and not s.get("osoba")
                 and not s.get("rucne") and not s.get("ignorovat")]
    if not kandidati:
        return False
    foto = cesta_fotky(z)
    if not foto or not foto.is_file():
        return False
    with _ROZPOZNAVAC["zamek"]:
        r = _rozpoznavac(z, Popisovac, TvarovyModel)
    if z.get("m", "sface-2021dec") != r.model.id:
        return False                 # záznam z jiného modelu tváří – otisky se s dnešní galerií porovnat nedají
    with N.ZAMEK_DB:                 # záznam znovu až pod zámkem: fotograf mohl mezitím fotku vyřešit
        try:
            z = nacti(zid)
        except ChybaKontroly:
            return False
        kandidati = [s for s in z.get("subjekty", []) if s.get("e") and s.get("tvar", True) and not s.get("osoba")
                     and not s.get("rucne") and not s.get("ignorovat")]
        if not kandidati:
            return False
        return _prehodnot_s(z, foto, r, kandidati, emb_dekod, Popisovac)


# Rozpoznávač pro „otevřenou fotku“ se nesestavuje pokaždé znovu (načtení modelu a galerie stovek lidí
# zdržovalo otevření fotky): použije se znovu, dokud se nezmění databáze, naučené tváře, nastavení ani akce.
import threading as _thr
_ROZPOZNAVAC = {"zamek": _thr.Lock(), "klic": None, "r": None}


def _stopa_mtime(p):
    try:
        st = p.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _rozpoznavac(z, Popisovac, TvarovyModel):
    from . import samouceni
    from .databaze import galerie_soubor
    db = Databaze()
    akce = _akce_zaznamu(z)
    klic = (str(N.KOREN), str(galerie_soubor()), z.get("akce", ""), _stopa_mtime(N.cesta_akce(z.get("akce", ""))),
            tuple(sorted((k, o.skupina, o.klub, tuple(sorted(str(f) for f in o.reference)),
                          _stopa_mtime(o.reference[0].parent) if o.reference else None) for k, o in db.osoby.items())),
            _stopa_mtime(galerie_soubor()), _stopa_mtime(N.NASTAVENI_SOUBOR), _stopa_mtime(samouceni.SOUBOR),
            tuple(akce.skupiny), tuple(t for t, _b in akce.tymy))
    if _ROZPOZNAVAC["klic"] == klic and _ROZPOZNAVAC["r"] is not None:
        return _ROZPOZNAVAC["r"]
    r = Popisovac.__new__(Popisovac)               # jen rozpoznávání, bez ExifToolu a zápisu
    r.db = db
    from . import modely as M
    stary = _ROZPOZNAVAC["r"].model if _ROZPOZNAVAC["r"] is not None else None
    try:
        stejny = stary is not None and stary.id == M.aktivni("tvare")["id"]
    except Exception:
        stejny = False
    r.model = stary if stejny else TvarovyModel()      # po změně modelu tváří nový model (otisky jiného modelu nesedí)
    r.n = N.nacti_nastaveni()
    explicitni = N.nastaveni_explicitni()
    for k, v in r.model.prahy.items():
        if k not in explicitni:
            r.n[k] = v
    r.akce, r.tymy = akce, [(k, None) for k in dict.fromkeys(r.db.najdi_klub(t) for t, _b in akce.tymy) if k]
    r._sestav_galerii(akce, {k for k, _b in r.tymy}, hlaseni=lambda *_: None)
    _ROZPOZNAVAC.update(klic=klic, r=r)
    return r


def _prehodnot_s(z, foto, r, kandidati, emb_dekod, Popisovac):
    na_fotce = {s.get("osoba") for s in z["subjekty"] if s.get("osoba")}
    zmena = False
    for s in kandidati:
        try:
            emb = emb_dekod(s["e"])
        except Exception:
            continue
        if emb is None or r.model.je_sum(emb):
            continue
        # starší záznamy nemají uloženou „přísnost“ (malá tvář, dav, slabý nález) – počítá se jako se slabým nálezem
        k, uroven, _sk = r.rozpoznej_tvar(emb, float(s.get("pp", Popisovac.SLABY_PRISNEJI)))
        if uroven == "jista" and k not in na_fotce:
            # „hlavní“ zůstává, jak ho určila velikost tváře – poznaný člověk v pozadí do popisku nejde
            s.update(osoba=k, navrh=None, zdroj=_("tvář"), typ="tvar", problem="")
            na_fotce.add(k)
            zmena = True
        elif uroven == "mozna" and s.get("hlavni") and k != s.get("navrh") and k not in na_fotce:
            s.update(navrh=k, problem=_("nejistá shoda: možná {a}", a=r.db.osoby[k].jmeno if k in r.db.osoby else k))
            zmena = True
    if zmena:
        _prepis_fotku(z, foto)
        z["kontrola"] = [s["problem"] for s in z["subjekty"] if s.get("problem") and s.get("hlavni")] \
            + ([_("chybí funkce")] if z.get("chybi_funkce") and not z.get("funkce_ok") else [])
        _uloz(z)
    return zmena


def _prepis_fotku(z, foto):
    from .metadata import sdileny
    from .zpracovani import chybejici_funkce, formatuj_jmeno, spoj_jmena, vypln_popisek, vymen_jmena
    db = Databaze()
    n = N.nacti_nastaveni()
    kontrola = n["KLICOVE_SLOVO_KONTROLA"]
    p_akce = N.cesta_akce(z.get("akce", ""))
    akce = N.nacti_akci(p_akce) if p_akce.exists() else N.Akce(nazev=z.get("akce", ""), format_jmena="{jmeno}")
    klice = []
    for s in _zleva(z["subjekty"]):
        if s.get("osoba") and s.get("hlavni") and s["osoba"] not in klice:
            klice.append(s["osoba"])
    for k in z.get("z_popisku", []):        # jména z původního popisku fotky, bez přiřazené tváře
        if k in db.osoby and k not in klice:
            klice.append(k)
    jmena = [db.osoby[k].jmeno if k in db.osoby else k for k in klice]
    jf = N.jazyk_funkci(akce.jazyk)
    formatovana = [formatuj_jmeno(akce.format_jmena, db.osoby.get(k), j, jf) for k, j in zip(klice, jmena)]
    jmena_text = spoj_jmena(formatovana, akce.zleva, akce.spojka)
    popisek = vypln_popisek(z["sablona"], jmena_text, z.get("nahrady")) if z.get("sablona") else None
    kluby = list(dict.fromkeys(db.osoby[k].klub for k in klice if k in db.osoby and db.osoby[k].klub))
    bez = set(z.get("slova_bez") or [])
    nova_slova = [x for x in dict.fromkeys(jmena + kluby + list(z.get("slova_rucne") or [])) if x not in bez]
    stara = [s for s in z.get("slova", []) if s not in nova_slova] + [x for x in bez if x not in nova_slova]
    z["chybi_funkce"] = bool(chybejici_funkce(akce.format_jmena, [db.osoby.get(k) for k in klice], jf))
    zbyva = ke_kontrole(z)
    if z.get("nanecisto"):                 # jen načtená fotka – zapíše se až při „Popsat fotky“
        if popisek is not None:
            z["popisek"], z["jmena_text"] = popisek, jmena_text
        z["slova"] = nova_slova            # ignorovaná / opravená osoba už v klíčových slovech nezůstane
        return
    ukol = {"zid": z["id"], "foto": str(foto), "kopie": [str(c) for c in z.get("kopie") or []],
            "popisek": popisek, "popisek_pred": z.get("popisek") or "", "z_vymena": {k: z.get(k) for k in ("jmena_text", "popisek", "nahrady", "sablona")},
            "jmena_text": jmena_text, "jmena": jmena,
            "odebrat": stara + ([] if zbyva else [kontrola]), "pridat": nova_slova + ([kontrola] if zbyva else [])}
    z["slova"] = nova_slova
    if popisek is not None:
        z["popisek"], z["jmena_text"] = popisek, jmena_text
    if ZAPIS["na_pozadi"]:
        import time
        pred = z.get("zapis_ceka")
        if isinstance(pred, dict) and pred.get("foto") == ukol["foto"] and not ceka_zapis(foto):
            # minulý zápis do fotky se nedokončil (program zavřený / spadl dřív, než se dopsal):
            # ve fotce je pořád text z doby před ním
            ukol["popisek_pred"], ukol["z_vymena"] = pred.get("popisek_pred", ""), pred.get("z_vymena") or {}
        ukol["t"] = time.time_ns()
        # čekající zápis si pamatuje i záznam – po zavření programu / pádu se při dalším startu dopíše
        zarazeny = dict(ukol)
        _zarad_zapis(zarazeny)             # zápis do fotky (sekundy u 45Mpx na NASu) okno nezdrží
        # značka nese původní text fotky z PRVNÍHO čekajícího zápisu (_zarad_zapis ho převezme z fronty) –
        # po pádu programu se zápis dopíše proti textu, který ve fotce opravdu je (audit 3 F)
        ukol["popisek_pred"], ukol["z_vymena"] = zarazeny["popisek_pred"], zarazeny["z_vymena"]
        z["zapis_ceka"] = ukol
    else:
        _oprav_zaznam(z, ukol, _zapis_do_fotky(ukol))


def _oprav_zaznam(z, u, zapsano):
    """Popisek upravený v PM: do záznamu patří skutečně zapsaný text (vyměněná jména), nebo – když se jména
    v textu najít nedala a popisek zůstal – původní stav, ať se příště jména najdou."""
    if u["popisek"] is None or zapsano == u["popisek"]:
        return False
    if zapsano is None:
        z["popisek"], z["jmena_text"] = u["z_vymena"].get("popisek"), u["z_vymena"].get("jmena_text")
    else:
        z["popisek"] = zapsano
    return True


# ------------------------------------------------------------------ zápis do fotek na pozadí
# „Fotka je v pořádku“ / „Kdo je to?“: záznam se uloží hned, metadata se do fotky (a kopií) zapíšou na pozadí
# v pořadí, jak přišla. Pro jednu fotku platí jen poslední čekající zápis. Detail fotky mezitím bere text ze záznamu.
ZAPIS = {"na_pozadi": False, "fronta": {}, "bezi": None, "chyby": 0}
_ZAPIS_ZAMEK = threading.Condition()


def _zapis_do_fotky(u):
    from .metadata import sdileny
    from .zpracovani import vymen_jmena
    foto = Path(u["foto"])
    popisek = u["popisek"]
    et = sdileny()
    try:
        if popisek is not None:
            # fotograf popisek mezitím upravil (Photo Mechanic): nepřepsat jeho text šablonou,
            # jen vyměnit jména; když je v textu najít nejde, popisek nechat být
            ted = (et.precti(foto).get("popisek") or "").strip()
            # ted == nový text: zápis už jednou proběhl (opakovaný po pádu / restartu) – nic nevyměňovat,
            # jinak by se jména zdvojila („Jan Novák a Jan Novák“; audit 3 F)
            if ted != (u["popisek_pred"] or "").strip() and ted != popisek.strip():
                popisek = vymen_jmena(ted, u["z_vymena"], u["jmena_text"])
        et.zapis(foto, popisek=popisek, osoby=u["jmena"], odebrat_slova=u["odebrat"], pridat_slova=u["pridat"])
        for f in [Path(c) for c in u["kopie"] if Path(c).is_file() and Path(c) != foto]:
            try:                                                # i do dalších kopií téže fotky
                pk = u["popisek"]
                if pk is not None:
                    # kopie má vlastní popisek (upravený v PM jen v ní): vyměnit jen jména, text originálu ne
                    tk = (et.precti(f).get("popisek") or "").strip()
                    if tk != (u["popisek_pred"] or "").strip() and tk != pk.strip():
                        pk = vymen_jmena(tk, u["z_vymena"], u["jmena_text"])
                et.zapis(f, popisek=pk, osoby=u["jmena"], odebrat_slova=u["odebrat"], pridat_slova=u["pridat"])
            except Exception:
                pass                                            # kopie na odpojeném disku originál nezdrží
    finally:
        et.zavri()
    return popisek


def _zarad_zapis(u):
    with _ZAPIS_ZAMEK:
        pred = ZAPIS["fronta"].pop(u["foto"], None)
        if pred is not None:                                   # původní text fotky platí z prvního čekajícího zápisu
            u["popisek_pred"], u["z_vymena"] = pred["popisek_pred"], pred["z_vymena"]
        ZAPIS["fronta"][u["foto"]] = u
        if not (ZAPIS.get("vlakno") and ZAPIS["vlakno"].is_alive()):
            ZAPIS["vlakno"] = threading.Thread(target=_zapisovac, daemon=True, name="zapis-fotek")
            ZAPIS["vlakno"].start()
        _ZAPIS_ZAMEK.notify_all()


def _zapisovac():
    while True:
        with _ZAPIS_ZAMEK:
            if not ZAPIS["fronta"]:
                ZAPIS["bezi"] = None
                _ZAPIS_ZAMEK.notify_all()
                if not _ZAPIS_ZAMEK.wait(timeout=30) and not ZAPIS["fronta"]:
                    ZAPIS["vlakno"] = None
                    return
                continue
            klic = next(iter(ZAPIS["fronta"]))
            u = ZAPIS["fronta"].pop(klic)
            ZAPIS["bezi"] = u["foto"]
        try:
            zapsano = _zapis_do_fotky(u)
            with N.ZAMEK_DB:                 # souběžné „Kdo je to?“ téže fotky nesmí přijít o své rozhodnutí
                z = nacti(u["zid"])
                zmena = _oprav_zaznam(z, u, zapsano)
                if (z.get("zapis_ceka") or {}).get("t") == u.get("t"):
                    z.pop("zapis_ceka", None)        # dopsáno (novější čekající zápis si značku nechá)
                    zmena = True
                if zmena:
                    _uloz(z)
        except Exception as e:  # noqa: BLE001
            ZAPIS["chyby"] += 1
            try:
                from . import diagnostika as DG
                DG.zapis_vyjimku("zápis do fotky na pozadí", e)
            except Exception:
                pass
        with _ZAPIS_ZAMEK:
            ZAPIS["bezi"] = None
            _ZAPIS_ZAMEK.notify_all()


def obnov_zapisy():
    """Při startu: zápisy do fotek, které se při minulém běhu nestihly dopsat (zavření, pád), se zařadí znovu."""
    n = 0
    if not ZAZNAMY.exists():
        return n
    for p in ZAZNAMY.glob("*.json"):
        try:
            z = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        u = z.get("zapis_ceka")
        if not isinstance(u, dict) or not u.get("foto"):
            continue
        if not Path(u["foto"]).is_file():
            # fotka teď není dostupná – NAS / externí disk ještě nepřipojený (nebo smazaná): značka zůstane,
            # dopíše se při dalším startu. Smazat ji by zápis ztratilo navždy (záznam už nová jména má, fotka
            # ne – Kontrola by fotku vedla jako hotovou; audit 3 F). U smazané fotky značka nevadí.
            continue
        u = dict(u, zid=p.stem)
        _zarad_zapis(u)
        n += 1
    return n


def ceka_zapis(foto):
    with _ZAPIS_ZAMEK:
        return str(foto) in ZAPIS["fronta"] or ZAPIS["bezi"] == str(foto)


def pockej_na_zapis(timeout=120):
    """Před ukončením programu / exportem: dopsat všechno, co čeká."""
    import time
    konec = time.time() + timeout
    with _ZAPIS_ZAMEK:
        while (ZAPIS["fronta"] or ZAPIS["bezi"]) and time.time() < konec:
            _ZAPIS_ZAMEK.wait(timeout=0.5)
        return not (ZAPIS["fronta"] or ZAPIS["bezi"])


def _pockej_na_fotku(foto, timeout=60):
    import time
    konec = time.time() + timeout
    with _ZAPIS_ZAMEK:
        while (str(foto) in ZAPIS["fronta"] or ZAPIS["bezi"] == str(foto)) and time.time() < konec:
            _ZAPIS_ZAMEK.wait(timeout=0.5)


def stav_zapisu():
    with _ZAPIS_ZAMEK:
        return {"ceka": len(ZAPIS["fronta"]) + (1 if ZAPIS["bezi"] else 0), "chyby": ZAPIS["chyby"]}


# ------------------------------------------------------------------ aktuální stav fotky pro přehled „Popsat fotky“
def vysledek_ze_zaznamu(z, db=None):
    db = db if db is not None else Databaze()
    klice = []
    zdroje = []
    for s in _zleva(z.get("subjekty", [])):
        if s.get("osoba") and s.get("hlavni") and s["osoba"] not in klice:
            klice.append(s["osoba"])
            zdroje.append(s.get("zdroj", ""))
    out = {"jmena": [db.osoby[k].jmeno if k in db.osoby else k for k in klice], "zdroje": zdroje,
           "cisla": [db.osoby[k].cislo if k in db.osoby else "" for k in klice],
           "kody": [db.osoby[k].kod if k in db.osoby else "" for k in klice],
           "typy": ["cislo" if str(zd).startswith(_("číslo {c}", c="").strip()) else "tvar" for zd in zdroje],
           "kontrola": [s["problem"] for s in z.get("subjekty", []) if s.get("problem") and s.get("hlavni")],
           "publikum": bool(z.get("publikum"))}
    if z.get("popisek") is not None:
        out["popisek"] = z["popisek"]
    return out


def zmeny_vysledku(vysledky):
    """Aktuální stav položek přehledu podle záznamů – nic nemění: [(položka, nové hodnoty)].
    Audit 4 G: čte se mimo zámek přehledu (server.ULOHA.zamek), pod ním se jen přepíšou hodnoty."""
    db = None                       # audit 3 F: databáze jednou pro celý přehled (dřív pro každou fotku znovu –
    out = []                        # 1500 fotek × 1300 osob = minuta pod zámkem přehledu, okno i Kontrola stály)
    for v in vysledky:
        if not v.get("id"):
            continue
        try:
            if db is None:
                db = Databaze()
            out.append((v, vysledek_ze_zaznamu(nacti(v["id"]), db)))
        except Exception:
            continue
    return out


def obnov_vysledky(vysledky):
    """Přepíše položky přehledu podle aktuálních záznamů (po kontrole / přepočtu)."""
    for v, nove in zmeny_vysledku(vysledky):
        v.update(nove)
    return vysledky


# ------------------------------------------------------------------ po opravě: najdi ty samé lidi i na dalších fotkách
PREPOCET = {"bezi": False, "akce": "", "celkem": 0, "hotovo": 0, "opraveno": 0, "id": 0}
_PREPOCET_ZAMEK = threading.Lock()


def prepocitej_akci(akce_nazev, krome=None):
    """Znovu rozpozná fotky akce, které čekají na kontrolu a uživatel na nich ještě nic neopravoval.
    Díky právě naučeným tvářím se většina z nich vyřeší sama."""
    from .zpracovani import Popisovac
    if not _PREPOCET_ZAMEK.acquire(blocking=False):
        return False
    try:
        zaznamy = []
        for p in sorted(ZAZNAMY.glob("*.json")):
            try:
                z = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            if z.get("akce") != akce_nazev or p.stem == krome or not ke_kontrole(z) or z.get("ceka"):
                continue
            foto = cesta_fotky(z)
            if foto.is_file():
                # fotka, kde už fotograf něco určil/ignoroval: celá se znovu nerozpoznává (přepsalo by to jeho
                # rozhodnutí), ale zbylé neurčené tváře se porovnají s novými fotkami a naučenými tvářemi
                rucne = any(s.get("rucne") for s in z.get("subjekty", []))
                zaznamy.append((p.stem, foto, rucne))
        PREPOCET.update(bezi=True, akce=akce_nazev, celkem=len(zaznamy), hotovo=0, opraveno=0, id=PREPOCET["id"] + 1)
        if not zaznamy:
            return True
        p_akce = N.cesta_akce(akce_nazev)
        if not p_akce.exists():
            return True
        pop = Popisovac(N.nacti_akci(p_akce), hlaseni=lambda *_a: None, na_miste=True)
        try:
            for _zid, foto, rucne in zaznamy:
                try:
                    if rucne:
                        if prehodnot(_zid) and not ke_kontrole(nacti(_zid)):
                            PREPOCET["opraveno"] += 1
                        PREPOCET["hotovo"] += 1
                        continue
                    zp0 = _zaznam_cesta(_zid)
                    stopa0 = _stopa_mtime(zp0)
                    z0 = json.loads(zp0.read_text(encoding="utf-8"))
                    if any(x.get("rucne") for x in z0.get("subjekty", [])) or not ke_kontrole(z0):
                        # fotograf mezitím na fotce něco rozhodl (souběh s Kontrolou) – nepřepsat
                        if prehodnot(_zid) and not ke_kontrole(nacti(_zid)):
                            PREPOCET["opraveno"] += 1
                        PREPOCET["hotovo"] += 1
                        continue
                    drzim = [False]

                    def strazce(zp, zp0=zp0, stopa0=stopa0, drzim=drzim, foto=foto):
                        # rozpoznání trvá – zapsat smí, jen když fotograf záznam mezitím nezměnil (Kontrola,
                        # slova, zápis na pozadí); zámek drží až do konce zápisu fotky i záznamu.
                        # Čekající zápis z Kontroly (otevření fotky = prehodnot) by fotku přepsal starším stavem
                        # a souběžný exiftool na stejný soubor by se s ním pral (audit 3 F)
                        N.ZAMEK_DB.acquire()
                        drzim[0] = True
                        return zp == zp0 and _stopa_mtime(zp0) == stopa0 and not ceka_zapis(foto)
                    pop.pred_zapisem = strazce
                    try:
                        v = pop.zpracuj(foto, znovu=True, nanecisto=bool(z0.get("nanecisto")))
                    finally:
                        pop.pred_zapisem = None
                        if drzim[0]:
                            N.ZAMEK_DB.release()
                    if v and not v.get("kontrola"):
                        PREPOCET["opraveno"] += 1
                except Exception:
                    pass
                PREPOCET["hotovo"] += 1
        finally:
            pop.zavri()
        return True
    finally:
        PREPOCET["bezi"] = False
        _PREPOCET_ZAMEK.release()


# ------------------------------------------------------------------ odebrání z kontroly
KE_SMAZANI = N.KOREN / "Ke smazání"


def _odeber_jeden(p, z, presunout, et_box):
    """Jedna fotka: štítek KONTROLA pryč (jen když ho fotka má – zápis do 20MB fotky na NASu trvá),
    nebo přesun do „Ke smazání“. Pak se zapomene záznam."""
    import shutil
    foto = cesta_fotky(z)
    if foto.is_file():
        if presunout:
            KE_SMAZANI.mkdir(parents=True, exist_ok=True)
            cil = KE_SMAZANI / foto.name
            i = 2
            while cil.exists():
                cil = KE_SMAZANI / f"{foto.stem}-{i}{foto.suffix}"
                i += 1
            shutil.move(str(foto), str(cil))
        elif ke_kontrole(z):                 # fotka „V pořádku“ / Publikum štítek KONTROLA nemá – nic se nezapisuje
            from .metadata import ExifTool
            et_box[0] = et_box[0] or ExifTool()
            et_box[0].zapis(foto, odebrat_slova=[N.nacti_nastaveni()["KLICOVE_SLOVO_KONTROLA"]])
    p.unlink(missing_ok=True)


def odebrat(ids, presunout=False):
    """Odebere fotky ze seznamu ke kontrole a zapomene jejich záznam (hned, v tomto vlákně).
    presunout=True: fotky přesune do složky „Ke smazání“ (smaže je až uživatel sám);
    jinak z nich jen smaže štítek KONTROLA. Program sám fotky nikdy nemaže. Vrací počet odebraných."""
    et_box = [None]
    n = 0
    try:
        for zid in ids:
            zid = str(zid)
            if not zid.isalnum():
                continue
            p = _zaznam_cesta(zid)
            if not p.exists():
                continue
            try:
                _odeber_jeden(p, json.loads(p.read_text(encoding="utf-8")), presunout, et_box)
            except Exception:
                continue
            n += 1
    finally:
        if et_box[0]:
            et_box[0].zavri()
    return n


# ------------------------------------------------------------------ hromadné akce na pozadí
# Odebrání a „Označit jako publikum“ u desítek fotek: fotky ze seznamu zmizí / přesunou se HNED
# (záznam dostane „ceka“), zápis do souborů (na NASu i sekundy na fotku) běží na pozadí s průběhem.
# Když se program mezitím zavře, při dalším spuštění se rozdělaná práce dokončí.
HROMADNE = {"bezi": False, "co": "", "celkem": 0, "hotovo": 0, "id": 0}
_HROMADNE_ZAMEK = threading.Lock()
PO_HROMADNE = [None]          # server: obnoví výsledky v okně Popsat fotky


def _naplanuj(ids, co):
    n = 0
    for zid in ids:
        zid = str(zid)
        if not zid.isalnum():
            continue
        p = _zaznam_cesta(zid)
        if not p.exists():
            continue
        with N.ZAMEK_DB:
            try:
                z = nacti(zid)
            except Exception:
                continue
            z["ceka"] = co
            if co == "publikum":
                z["publikum"] = True
            _uloz(z)
        n += 1
    return n


def naplanuj_odebrat(ids, presunout=False):
    n = _naplanuj(ids, "presunout" if presunout else "odebrat")
    spust_hromadne()
    return n


def naplanuj_publikum(ids):
    n = _naplanuj(ids, "publikum")
    spust_hromadne()
    return n


def _cekajici():
    out = []
    for p, z in list(_zaznamy_s_cache()):
        if z.get("ceka") in ("odebrat", "presunout", "publikum"):
            out.append((p, z.get("ceka")))
    return out


def zpracuj_cekajici():
    """Dokončí naplánované hromadné akce (běží ve vlákně na pozadí; vlákna se střídají, nikdy dvě najednou)."""
    _HROMADNE_ZAMEK.acquire()
    et_box = [None]
    HROMADNE.update(celkem=0, hotovo=0, id=HROMADNE["id"] + 1)
    try:
        while True:
            prace = _cekajici()
            if not prace:
                break
            HROMADNE.update(bezi=True, co=prace[0][1], celkem=HROMADNE["hotovo"] + len(prace))
            for p, co in prace:
                HROMADNE["co"] = co
                try:
                    z = json.loads(p.read_text(encoding="utf-8"))
                    if z.get("ceka") != co:
                        pass
                    elif co in ("odebrat", "presunout"):
                        _odeber_jeden(p, z, co == "presunout", et_box)
                    else:
                        oznac_publikum([p.stem])
                        # fotka mezitím zmizela / nejde načíst: oznac_publikum chybu spolkne a „ceka“ by zůstalo –
                        # smyčka by se točila donekonečna (100 % CPU, další hromadné akce by se nespustily)
                        z = json.loads(p.read_text(encoding="utf-8"))
                        if z.get("ceka") == co:
                            z.pop("ceka", None)
                            z["id"] = p.stem
                            _uloz(z)
                except FileNotFoundError:
                    pass
                except Exception as e:
                    print("hromadne:", e)
                    try:                                  # vadná fotka nesmí smyčku točit pořád dokola
                        z = json.loads(p.read_text(encoding="utf-8"))
                        z.pop("ceka", None)
                        z["id"] = p.stem
                        _uloz(z)
                    except Exception:
                        pass
                HROMADNE["hotovo"] += 1
    finally:
        HROMADNE["bezi"] = False
        try:
            if PO_HROMADNE[0]:
                PO_HROMADNE[0]()
        except Exception:
            pass
        if et_box[0]:
            et_box[0].zavri()
        _HROMADNE_ZAMEK.release()


def spust_hromadne():
    # když už vlákno běží, nové počká na jeho konec a vyzvedne, co mezitím přibylo (nic se neztratí)
    threading.Thread(target=zpracuj_cekajici, daemon=True).start()


def pockej_na_hromadne(limit=120):
    import time
    konec = time.time() + limit
    time.sleep(0.05)
    while (_HROMADNE_ZAMEK.locked() or _cekajici()) and time.time() < konec:
        time.sleep(0.05)
