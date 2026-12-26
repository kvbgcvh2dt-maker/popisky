"""Samoučení (2.9.1): po popsání fotek se program sám naučí tváře z velmi jistých shod.

Bere jen tvář, kterou poznal s velkou rezervou, nebo u které se nezávisle shodla tvář i číslo dresu („vj“
v záznamu fotky). Musí být ostrá, zepředu, dost velká a přinášet něco nového (jiný úhel, helma, světlo).
Naučené tváře leží zvlášť (databaze/naucene/samo) – používají se jen na tomhle počítači a do sdílené databáze
NEJDOU, dokud člověka nepotvrdí fotograf (Kontrola nebo Učení; pak je z nich běžná naučená tvář). Každá si
pamatuje fotku, ze které je: když fotograf na té fotce jméno opraví, sama zmizí."""
import base64
import json
import time

import cv2
import numpy as np

from . import nastaveni as N
from .nastaveni import normalizuj

SLOZKA = N.NAUCENE / "samo"
SOUBOR = SLOZKA / "seznam.json"
NA_OSOBU = 12               # nejvýš tolik samonaučených tváří u jednoho člověka
NA_OSOBU_BEH = 3            # … a tolik za jedno popsání složky
FOTEK_NA_BEH = 30           # kvůli rychlosti: z kolika fotek se výřezy tváří berou najednou
MAX_GALERIE = 40            # kdo už má hodně tváří, další nepotřebuje
STEJNA = 0.80               # podobnější už naučené = nic nového
MIN_OSTROST = 0.13


def zapnuto():
    return str(N.nacti_nastaveni().get("UCIT_SE_SAMO", "ano")).strip().lower() in ("ano", "a", "yes", "1", "true")


def nacti():
    """[{k, jmeno, vid, zid, i, m, e, cas}]"""
    try:
        d = json.loads(SOUBOR.read_text(encoding="utf-8"))
        return [x for x in d if isinstance(x, dict) and x.get("k") and x.get("vid")]
    except (OSError, ValueError, TypeError):
        return []


def _uloz(polozky):
    SLOZKA.mkdir(parents=True, exist_ok=True)
    N.zapis_atomicky(SOUBOR, json.dumps(polozky, ensure_ascii=False, separators=(",", ":")))


def cesta(vid):
    vid = str(vid)
    if len(vid) != 16 or any(c not in "0123456789abcdef" for c in vid):
        return None
    return SLOZKA / f"{vid}.jpg"


def _smaz_vyrezy(vidy, zbyle):
    """Výřez téže tváře může patřit i jiné položce – smaže se jen nepoužívaný."""
    drzi = {x["vid"] for x in zbyle}
    for v in set(vidy) - drzi:
        p = cesta(v)
        if p:
            p.unlink(missing_ok=True)


def otisky(model):
    """klíč osoby -> matice otisků pro daný model (po změně modelu se přepočítají z výřezů)."""
    if not zapnuto():
        return {}
    polozky = nacti()
    if not polozky:
        return {}
    out, zmena = {}, False
    for x in polozky:
        e = None
        if x.get("m") == model.id and x.get("e"):
            try:
                e = np.frombuffer(base64.b64decode(x["e"]), np.float16).astype(np.float32)
            except ValueError:
                e = None
        if e is None:
            p = cesta(x["vid"])
            v = cv2.imread(str(p)) if p and p.exists() else None
            if v is None:
                continue
            e = np.asarray(model.otisk_vyrezu(v), np.float32)
            x["m"], x["e"], zmena = model.id, base64.b64encode(e.astype(np.float16).tobytes()).decode(), True
        n = float(np.linalg.norm(e))
        if n > 0:
            out.setdefault(x["k"], []).append(e / n)
    if zmena:
        with N.ZAMEK_DB:
            aktualni = {(x["k"], x["vid"]) for x in nacti()}
            _uloz([x for x in polozky if (x["k"], x["vid"]) in aktualni])
    return {k: np.stack(v).astype(np.float32) for k, v in out.items()}


def _vyrez(foto, otisk, s, model):
    """Zarovnaný výřez tváře. Tváře fotky jsou z popisování v mezipaměti – nic se znovu nehledá, fotka se jen přečte."""
    from . import modely as M
    from .zpracovani import emb_dekod, nacti_tvare
    img = cv2.imread(str(foto), cv2.IMREAD_REDUCED_COLOR_2)
    if img is None:
        return None, 0.0
    r = nacti_tvare(otisk, None, model.podpis())
    tvare = [t for t in (r[0] if r else model.najdi(img)) if t.get("emb") is not None]
    e = emb_dekod(s["e"])
    nej = max(tvare, key=lambda t: float(t["emb"] @ e), default=None)
    if nej is None or float(nej["emb"] @ e) < 0.9:
        return None, 0.0
    return M.zarovnej(img, nej["_f"]), 2 * float(nej["box"][2])      # obraz je zmenšený na polovinu


def nauc(p, zaznamy_id):
    """Po popsání fotek (Popisovac p, id záznamů z tohoto běhu). Vrací (tváří, [jména])."""
    from .databaze import id_vyrezu, slozka_vyrezu
    from .tvare import proc_neucit
    from .zpracovani import emb_dekod
    if not zapnuto():
        return 0, []
    polozky = nacti()
    ma = {}
    for x in polozky:
        ma[x["k"]] = ma.get(x["k"], 0) + 1
    kandidati = {}                              # klíč -> [(ostrost, id záznamu, i, s, foto)]
    for zid in dict.fromkeys(zaznamy_id):
        try:
            z = json.loads((N.ZAZNAMY / f"{zid}.json").read_text(encoding="utf-8"))
        except Exception:
            continue
        if z.get("nanecisto") or z.get("m") != p.model.id or z.get("publikum") or not z.get("cesta"):
            continue
        for i, s in enumerate(z.get("subjekty", [])):
            k = s.get("osoba")
            if not s.get("vj") or not k or s.get("problem") or s.get("rucne") or s.get("ignorovat") or s.get("neuceno") \
                    or not s.get("hlavni") or not s.get("e") or s.get("typ") not in ("tvar", "cislo") or k not in p.db.osoby:
                continue
            if float(s.get("os") or 0) < MIN_OSTROST or proc_neucit(*(s.get("po") or (None, None))):
                continue
            if len(p.galerie.get(k, ())) >= MAX_GALERIE or ma.get(k, 0) >= NA_OSOBU:
                continue
            kandidati.setdefault(k, []).append((float(s["os"]), zid, i, s, z["cesta"]))
    nove, fotek = [], 0
    # po jednom od každého člověka, ať se dostane na všechny; kdo má málo tváří, má přednost
    poradi = sorted(kandidati, key=lambda k: len(p.galerie.get(k, ())))
    for k in poradi:
        kandidati[k].sort(key=lambda x: -x[0])
    pridano = {k: [] for k in poradi}
    while fotek < FOTEK_NA_BEH and any(kandidati.values()):
        for k in poradi:
            if len(pridano[k]) >= min(NA_OSOBU_BEH, NA_OSOBU - ma.get(k, 0)):
                kandidati[k] = []
            while kandidati[k]:
                _os, zid, i, s, foto = kandidati[k].pop(0)
                e = emb_dekod(s["e"])
                znam = [p.galerie[k]] if k in p.galerie else []
                if pridano[k]:
                    znam.append(np.stack(pridano[k]))
                if e is None or p.model.je_sum(e) or any(float(np.max(g @ e)) >= STEJNA for g in znam):
                    continue                     # nic nového – bez čtení fotky se zkusí další
                fotek += 1
                v, sirka = _vyrez(foto, zid, s, p.model)
                vid = id_vyrezu(v) if v is not None else ""
                if not vid or proc_neucit(sirka=sirka) or any((slozka_vyrezu(k) / t / f"{vid}.jpg").exists() for t in ("plus", "minus")):
                    break
                nove.append(({"k": k, "jmeno": p.jmeno(k), "vid": vid, "zid": zid, "i": i, "m": p.model.id,
                              "e": base64.b64encode(e.astype(np.float16).tobytes()).decode(), "cas": time.time()}, v))
                pridano[k].append(e)
                break
            if fotek >= FOTEK_NA_BEH:
                break
    if not nove:
        return 0, []
    with N.ZAMEK_DB:
        polozky = [x for x in nacti() if x["k"] in p.db.osoby]          # mezitím smazaní lidé pryč
        jsou = {(x["k"], x["vid"]) for x in polozky}
        SLOZKA.mkdir(parents=True, exist_ok=True)
        jmena = []
        for x, v in nove:
            if (x["k"], x["vid"]) in jsou or not _plati(x):
                continue
            ok, buf = cv2.imencode(".jpg", v, [cv2.IMWRITE_JPEG_QUALITY, 92])
            if ok:
                cesta(x["vid"]).write_bytes(buf.tobytes())
                polozky.append(x)
                jmena.append(x["jmeno"])
        _uloz(polozky)
    return len(jmena), list(dict.fromkeys(jmena))


def _plati(x):
    """Fotograf fotku mezitím v Kontrole neopravil."""
    try:
        s = json.loads((N.ZAZNAMY / f"{x['zid']}.json").read_text(encoding="utf-8"))["subjekty"][x["i"]]
        return s.get("osoba") == x["k"] and not s.get("rucne") and not s.get("ignorovat")
    except Exception:
        return False


def zrus(zid, e=None):
    """Fotograf o tváři s otiskem e (None: o celé fotce) rozhodl – co se z ní program naučil sám, už neplatí."""
    def sedi(x):
        if x.get("zid") != zid:
            return False
        if e is None:
            return True
        try:
            a = np.frombuffer(base64.b64decode(x["e"]), np.float16).astype(np.float32)
            return len(a) != len(e) or float(a @ e) > 0.9
        except (KeyError, ValueError):
            return True
    return _odeber(sedi)


def zapomen(vid, jmeno=None):
    k = normalizuj(jmeno) if jmeno else None
    return _odeber(lambda x: x["vid"] == vid and (k is None or x["k"] == k))


def smaz_osobu(klic):
    return _odeber(lambda x: x["k"] == klic)


def _odeber(podminka):
    if not SOUBOR.exists():
        return 0
    with N.ZAMEK_DB:
        vse = nacti()
        zbyle = [x for x in vse if not podminka(x)]
        if len(zbyle) != len(vse):
            _uloz(zbyle)
            _smaz_vyrezy([x["vid"] for x in vse], zbyle)
        return len(vse) - len(zbyle)


def prejmenuj(stary, novy, jmeno):
    if stary == novy or not SOUBOR.exists():
        return
    with N.ZAMEK_DB:
        vse = nacti()
        if any(x["k"] == stary for x in vse):
            for x in vse:
                if x["k"] == stary:
                    x["k"], x["jmeno"] = novy, jmeno
            _uloz(vse)


def prehled(limit=200):
    from .databaze import Databaze
    db = Databaze()
    lide = {}
    for x in sorted(nacti(), key=lambda x: -float(x.get("cas") or 0)):
        o = db.osoby.get(x["k"])
        if o:
            lide.setdefault(x["k"], {"jmeno": o.jmeno, "tvare": []})["tvare"].append(x["vid"])
    return {"zapnuto": zapnuto(), "tvari": sum(len(v["tvare"]) for v in lide.values()), "lidi": len(lide),
            "lide": list(lide.values())[:limit]}
