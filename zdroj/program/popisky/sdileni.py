"""Sdílení databáze mezi uživateli: export do jednoho .zip a SLUČOVACÍ import.

Pravidla sloučení (nic se nepřepisuje):
- osoba se páruje podle jména (bez ohledu na velikost písmen a mezery);
- nové fotky se přidají, duplicitní (i v jiném rozlišení) se přeskočí;
- funkce (pro každý jazyk zvlášť), jména pro jazyky a strana se doplní jen tam, kde u mě chybí; rozdíl se nahlásí;
- hráči na soupiskách se doplní; jiné číslo / jiný klub / obsazené číslo = rozdíl, zůstává moje verze;
- naučené otisky tváří se spojí (bez duplicit);
- zkratky pro PM a akce se doplní, existující se nemění.
"""
import base64
import json
import re
import time
import zipfile
from pathlib import Path, PurePosixPath

import cv2
import numpy as np

from . import nastaveni as N
from .databaze import (FOTO_PRIPONY, Databaze, cti_info, nacti_soupisku, prazdne_info, rozeber_info,
                       sluc_info, slozka_vyrezu, text_info, zapis_info)
from .i18n import _
from .nastaveni import normalizuj

FORMAT = "popisky-databaze"
VERZE = 1
def _model_id():
    from .modely import aktivni_id
    return aktivni_id("tvare")
MAX_STRANA = 1600                 # referenční fotky se pro sdílení zmenší (rozpoznávání víc nepotřebuje)
MAX_SOUBORU = 50_000
MAX_VELIKOST = 4 * 1024 ** 3      # 4 GB rozbaleno
MAX_POLOZKA = 64 * 1024 ** 2      # jeden soubor v balíčku (výřez tváře má desítky kB)


class ChybaSdileni(Exception):
    pass


def _cisty(n):
    from .sprava import _cisty as c
    return c(n)


# ------------------------------------------------------------------ otisky obrázků
def _dhash(img_gray):
    m = cv2.resize(img_gray, (17, 16), interpolation=cv2.INTER_AREA)
    bits = (m[:, 1:] > m[:, :-1]).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def _dhash_souboru(p: Path):
    img = cv2.imread(str(p), cv2.IMREAD_REDUCED_GRAYSCALE_4 if p.stat().st_size > 1_500_000 else cv2.IMREAD_GRAYSCALE)
    return None if img is None else _dhash(img)


MAX_ROZMER = 16000                # delší strana obrázku od kolegy (víc = „obrázková bomba“)
MAX_ROZMER_VYREZU = 512


def _rozmer_ok(b: bytes, nejvic=MAX_ROZMER):
    """Data od kolegy: jen JPEG/PNG s rozumnými rozměry z hlavičky – ověří se DŘÍV, než se obrázek dekóduje."""
    from .kompakt import delsi_strana
    d = delsi_strana(bytes(b[:256 * 1024]) if len(b) > 256 * 1024 else b)
    return 0 < d <= nejvic


def _dhash_bajtu(b: bytes, nejvic=MAX_ROZMER):
    if not _rozmer_ok(b, nejvic):
        return None
    img = cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_GRAYSCALE)
    return None if img is None else _dhash(img)


def _stejne(h1, h2):
    return h1 is not None and h2 is not None and bin(h1 ^ h2).count("1") <= 6


def _emb_na_text(e):
    return base64.b64encode(np.asarray(e, np.float32).tobytes()).decode()


def _text_na_emb(t):
    v = np.frombuffer(base64.b64decode(t), np.float32)
    if v.ndim != 1 or not 32 <= len(v) <= 4096 or not np.all(np.isfinite(v)):
        raise ValueError
    return v / (np.linalg.norm(v) + 1e-9)


# ------------------------------------------------------------------ EXPORT
def export_databaze(skupiny=None, kluby=None, s_akcemi=False, cil_slozka=None, vynechat=None, nazev=None,
                    bez_osob=None):
    """skupiny/kluby: seznam názvů, None = vše. Vrací cestu k .zip.
    vynechat: množina cest (soubory převzaté od kolegů – při synchronizaci se neposílají zpět)."""
    vynechat = {str(Path(v)) for v in (vynechat or ())}
    db = Databaze()
    vse_sk = skupiny is None
    vse_kl = kluby is None
    sk = {normalizuj(s) for s in (skupiny or [])}
    kl = {normalizuj(k) for k in (kluby or [])}
    from .pm import nacti_zkratky
    zkr = nacti_zkratky()

    kluby_ven = [k for k in db.soupisky if vse_kl or normalizuj(k) in kl]
    bez_osob = {normalizuj(x) for x in (bez_osob or ())}      # osoby, které si fotograf nepřeje sdílet
    osoby_ven = {k: o for k, o in db.osoby.items()
                 if k not in bez_osob and ((o.skupina and (vse_sk or normalizuj(o.skupina) in sk))
                                           or (o.klub and o.klub in kluby_ven))}

    slozka = Path(cil_slozka) if cil_slozka else (N.KOREN / "export")
    slozka.mkdir(parents=True, exist_ok=True)
    if not cil_slozka:
        slozka.chmod(0o700)
    cil = slozka / (nazev or f"Popisky databáze {time.strftime('%Y-%m-%d %H-%M')}.zip")
    pocty = {"osob": 0, "fotek": 0, "klubu": len(kluby_ven), "hracu": 0, "naucenych": 0, "akci": 0, "seznam": []}
    with zipfile.ZipFile(cil, "w", zipfile.ZIP_DEFLATED) as z:
        for k, o in sorted(osoby_ven.items()):
            if not o.slozka:
                continue
            zaklad = f"tvare/{o.skupina}/{o.jmeno}"
            z.writestr(f"{zaklad}/osoba.txt", text_info({"strana": o.strana, "popisy": o.popisy, "jmena": o.jmena}))
            pocty["osob"] += 1
            vlastnich = 0
            pouzite = set()                                # 0.jpg a 0.png → v balíčku obě jako .jpg (audit 2 B)
            for f in o.reference:
                if str(Path(f)) in vynechat:
                    continue
                img = cv2.imread(str(f), cv2.IMREAD_COLOR)
                if img is None:
                    continue
                h, w = img.shape[:2]
                s = min(1.0, MAX_STRANA / max(h, w))
                if s < 1:
                    img = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
                ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])
                if ok:
                    nazev_f = f"{Path(f).stem}.jpg"
                    if nazev_f.casefold() in pouzite:
                        nazev_f = f"{Path(f).stem}-{Path(f).suffix.lstrip('.').lower()}.jpg"
                        i = 2
                        while nazev_f.casefold() in pouzite:
                            nazev_f = f"{Path(f).stem}-{i}.jpg"; i += 1
                    pouzite.add(nazev_f.casefold())
                    z.writestr(f"{zaklad}/{nazev_f}", buf.tobytes())
                    pocty["fotek"] += 1
                    vlastnich += 1
            if len(pocty["seznam"]) < 5000:            # přehled pro správce (i z mobilu): jméno, skupina, fotky, údaje
                zaz = {"j": o.jmeno, "s": o.skupina, "f": vlastnich}
                if o.strana:
                    zaz["t"] = o.strana
                if o.popisy:
                    zaz["p"] = dict(o.popisy)
                # audit 10 M: podoby jména v jazycích (pro úpravu z mobilu); klíč je vždy – mobil pozná, že je zná
                zaz["n"] = {j: t for j, t in (o.jmena or {}).items() if isinstance(t, str) and t}
                if o.klub:
                    zaz["k"], zaz["c"] = o.klub, o.cislo
                pocty["seznam"].append(zaz)
        for k in kluby_ven:
            if bez_osob:                                   # nesdílení hráči se ze soupisky vynechají
                import csv as _csv
                import io as _io
                buf = _io.StringIO()
                w = _csv.writer(buf, delimiter=";")
                hraci = [h for h in db.soupisky[k] if normalizuj(h[1]) not in bez_osob]
                for c, j, post in hraci:
                    w.writerow([c, j, post] if post else [c, j])
                z.writestr(f"soupisky/{k}.csv", buf.getvalue())
                pocty["hracu"] += len(hraci)
            else:
                z.write(N.SOUPISKY / f"{k}.csv", f"soupisky/{k}.csv")
                pocty["hracu"] += len(db.soupisky[k])
        # Surové otisky (naucene.json) se už neposílají: nejsou vidět ani nejdou smazat, takže by jimi šlo
        # nenápadně „otrávit“ rozpoznávání u všech. Naučené tváře putují jen jako výřezy (vidět, smazat)
        # a otisky si z nich každý spočítá sám. Prázdný soubor zůstává kvůli starším verzím programu.
        z.writestr("naucene.json", "{}")
        for k, o in osoby_ven.items():                    # výřezy naučených tváří (pro jiné modely)
            for typ in ("plus", "minus"):
                d = slozka_vyrezu(k) / typ
                if d.exists():
                    for f in sorted(d.glob("*.jpg")):
                        if str(f) in vynechat:
                            continue
                        z.write(f, f"vyrezy/{o.jmeno}/{typ}/{f.name}")
                        pocty["vyrezu"] = pocty.get("vyrezu", 0) + 1
                        if typ == "plus":
                            pocty["naucenych"] += 1
        # moje „Není to on“, které jsem vzal zpět: u kolegů, kteří si je převzali, přestanou platit taky
        from .sprava import nacti_zrusene_omyly
        zrusene = {osoby_ven[k].jmeno: [h for h, muj in v.items() if muj]
                   for k, v in nacti_zrusene_omyly().items() if k in osoby_ven}
        pocty["zruseno"] = sum(len(v) for v in zrusene.values())
        z.writestr("zrusene_omyly.json", json.dumps({j: v for j, v in zrusene.items() if v}, ensure_ascii=False))
        z.writestr("zkratky.json", json.dumps({k: v for k, v in zkr.items() if k in kluby_ven}, ensure_ascii=False))
        from . import sporty as _sp                       # ke kterému sportu klub patří, typy vlastních skupin
        z.writestr("sporty.json", json.dumps({"kluby": {k: v for k, v in _sp.nacti_kluby().items() if k in kluby_ven},
                                              "typy": _sp.nacti_typy()}, ensure_ascii=False))
        from .kody import nacti as nacti_kody
        kd = {k: v for k, v in nacti_kody().items() if k in kluby_ven}
        if bez_osob:
            kd = {k: {**v, "osoby": [o for o in v.get("osoby", []) if normalizuj(o.get("jmeno", "")) not in bez_osob]}
                  for k, v in kd.items()}
        if kd:
            z.writestr("kody.json", json.dumps(kd, ensure_ascii=False))
        if s_akcemi:
            for p in N.seznam_akci():
                z.write(p, f"akce/{p.name}")
                pocty["akci"] += 1
        z.writestr("manifest.json", json.dumps({
            "format": FORMAT, "verze": VERZE, "model": _model_id(),
            "datum": time.strftime("%Y-%m-%d %H:%M"), "pocty": pocty}, ensure_ascii=False, indent=1))
    return cil, pocty


# ------------------------------------------------------------------ IMPORT (sloučení)
def _zrusene_omyly_z_balicku(z):
    """{jméno: [dhash]} – „Není to on“, které kolega vzal zpět (starší verze programu soubor neposílají)."""
    try:
        if z.getinfo("zrusene_omyly.json").file_size > 4_000_000:
            return {}
        d = json.loads(z.read("zrusene_omyly.json"))
    except (KeyError, ValueError):
        return {}
    out = {}
    for j, v in d.items() if isinstance(d, dict) else []:
        if isinstance(v, list):
            hashe = [int(h, 16) for h in v[:1000] if isinstance(h, str) and re.fullmatch(r"[0-9a-f]{1,64}", h)]
            if hashe:
                out[j] = hashe
    return out


def _otevri_balicek(cesta):
    try:
        z = zipfile.ZipFile(cesta)
    except zipfile.BadZipFile:
        raise ChybaSdileni(_("Soubor není databáze Popisky (.zip)."))
    jmena = z.namelist()
    if "manifest.json" not in jmena:
        raise ChybaSdileni(_("Soubor není databáze Popisky (.zip)."))
    try:
        m = json.loads(z.read("manifest.json"))
    except Exception:
        raise ChybaSdileni(_("Soubor není databáze Popisky (.zip)."))
    if m.get("format") != FORMAT:
        raise ChybaSdileni(_("Soubor není databáze Popisky (.zip)."))
    if int(m.get("verze", 0)) > VERZE:
        raise ChybaSdileni(_("Databáze je z novější verze programu – aktualizuj Popisky."))
    if len(jmena) > MAX_SOUBORU or sum(i.file_size for i in z.infolist()) > MAX_VELIKOST:
        raise ChybaSdileni(_("Balíček je příliš velký."))
    for i in z.infolist():                       # „zip bomba“: jeden soubor obří, nebo podezřele vysoký kompresní poměr
        if i.file_size > MAX_POLOZKA or (i.compress_size and i.file_size / i.compress_size > 200 and i.file_size > 1_000_000):
            raise ChybaSdileni(_("Balíček je příliš velký."))
    for n in jmena:
        p = PurePosixPath(n)
        if p.is_absolute() or ".." in p.parts or "\\" in n:
            raise ChybaSdileni(_("Balíček obsahuje nebezpečné cesty – import zrušen."))
    return z, m


def _bezpecna_fotka(data: bytes):
    """Referenční fotka od kolegy: dekóduje se a uloží znovu jako JPEG zmenšený na MAX_STRANA (obří nebo
    podivně zakódovaný obrázek tak nezahltí disk ani rozpoznávání). Neplatný obrázek → None."""
    if not _rozmer_ok(data):
        return None
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return None
    h, w = img.shape[:2]
    if max(h, w) <= MAX_STRANA and data[:3] == b"\xff\xd8\xff":
        return data
    s_ = min(1.0, MAX_STRANA / max(h, w))
    if s_ < 1:
        img = cv2.resize(img, (max(1, round(w * s_)), max(1, round(h * s_))), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return buf.tobytes() if ok else None


def sloucit(cesta, provest=False, hlaseni=None, prevod=None, zahodit_tvar=None, strana=None):
    """Spočítá (a s provest=True provede) sloučení balíčku do mé databáze.
    prevod(jmeno) -> nové jméno / None (smazaná osoba) a zahodit_tvar(jmeno, dhash) uplatní opravy správců,
    aby se přejmenované, sloučené nebo smazané věci od kolegů nevracely; strana(text) -> platný název strany
    ("" = smazaná)."""
    from .cizi_pismena import Databazova
    opravy_, moji_lide = prevod or (lambda j: j), Databazova(rozliseni=True)

    def prevod(j):                              # po opravách správců: „Hämäläinen“ od kolegy = můj „Hamalainen“ (platí moje jméno)
        j = opravy_(j)
        return j and (moji_lide.najdi(j) or j)
    strana = strana or (lambda t: t)
    _zt = zahodit_tvar or (lambda j, h, typ="foto": False)

    def zahodit_tvar(j, h, typ="foto"):
        try:
            return _zt(j, h, typ)
        except TypeError:                       # starší podoba filtru (jen fotky a naučené „plus“)
            return _zt(j, h) if typ in ("foto", "plus") else False
    from . import sprava as S
    from .pm import nacti_zkratky, uloz_zkratky
    z, manifest = _otevri_balicek(cesta)
    db = Databaze()
    r = {"nove_osoby": [], "nove_fotky": 0, "duplicitni_fotky": 0, "doplneno": [], "rozdily": [],
         "nove_kluby": [], "novi_hraci": 0, "naucene": 0, "zkratky": 0, "akce": [], "skupiny": [],
         "manifest": manifest}

    # ---------------- osoby a fotky
    lok_skupiny = {normalizuj(s): s for s in db.skupiny()}
    osoby_imp = {}   # klíč -> {jmeno, skupina, info, fotky:[(nazev, bytes-name)]}
    for n in z.namelist():
        p = PurePosixPath(n)
        if len(p.parts) == 4 and p.parts[0] == "tvare" and not n.endswith("/"):
            _t, skup, jm, soubor = p.parts
            jm = prevod(jm)
            if jm is None:
                continue
            k = normalizuj(jm)
            o = osoby_imp.setdefault(k, {"jmeno": _cisty(jm), "skupina": _cisty(skup), "info": None, "fotky": []})
            if soubor == "osoba.txt":
                # export ze starší verze nemá jazyk funkce – odhadne se (kolegové dosud popisovali česky)
                o["info"] = rozeber_info(z.read(n)[:64 * 1024].decode("utf-8", "replace"), vychozi="cs")
            elif PurePosixPath(soubor).suffix.lower() in FOTO_PRIPONY:
                o["fotky"].append(n)

    for k, o in sorted(osoby_imp.items()):
        if not o["jmeno"]:
            continue
        lok = db.osoby.get(k)
        info = o["info"] or prazdne_info()
        if info.get("strana"):
            info = dict(info, strana=strana(info["strana"]) or "")      # smazaná / přejmenovaná strana (audit 2 B)
        if lok and lok.slozka:
            slozka = lok.slozka
            lok_info = cti_info(slozka)
        else:
            skup = lok.skupina if (lok and lok.skupina) else (
                lok_skupiny.get(normalizuj(o["skupina"])) or (S._najdi_skupinu(o["skupina"]) if o["skupina"] else None)
                or o["skupina"] or S.VYCHOZI_SKUPINA)       # „Hokéj“ od kolegy = můj „Hokej“ (audit 2 B)
            if normalizuj(skup) not in lok_skupiny:
                lok_skupiny[normalizuj(skup)] = skup
                r["skupiny"].append(skup)
            slozka = N.TVARE / skup / (lok.jmeno if lok else o["jmeno"])
            lok_info = prazdne_info()
            if not lok:
                r["nove_osoby"].append(o["jmeno"])
        # údaje – jen doplnit
        nove_info, rozdily = sluc_info(lok_info, info)
        if lok:
            for j, v in nove_info["popisy"].items():
                if not lok_info["popisy"].get(j):
                    r["doplneno"].append(f"{o['jmeno']}: popis ({j}) = {v}")
            if nove_info["strana"] and not lok_info["strana"]:
                r["doplneno"].append(f"{o['jmeno']}: strana = {nove_info['strana']}")
        for pole, a, b in rozdily:
            r["rozdily"].append(_("{o}: {p} – u tebe „{a}“, v importu „{b}“ (ponecháno tvoje)",
                                  o=o["jmeno"], p=pole, a=a, b=b))
        # fotky – bez duplicit
        mistni = [_dhash_souboru(f) for f in (sorted(slozka.iterdir()) if slozka.exists() else [])
                  if f.suffix.lower() in FOTO_PRIPONY]
        pridat = []
        for n in o["fotky"]:
            data = z.read(n)
            h = _dhash_bajtu(data)
            if h is None or zahodit_tvar(o["jmeno"], h):
                continue
            if any(_stejne(h, m) for m in mistni):
                r["duplicitni_fotky"] += 1
                continue
            data = _bezpecna_fotka(data)                  # obří / podivný obrázek od kolegy → běžné JPEG ≤ 1600 px
            if data is None:
                continue
            mistni.append(h)
            pridat.append((PurePosixPath(n).name, data))
        r["nove_fotky"] += len(pridat)
        if provest and (pridat or nove_info != lok_info or not slozka.exists()):
            slozka.mkdir(parents=True, exist_ok=True)
            if nove_info != lok_info or not (slozka / "osoba.txt").exists():
                zapis_info(slozka, nove_info)
            for nazev, data in pridat:
                cil = slozka / (_cisty(Path(nazev).stem) + ".jpg")
                i = 2
                while cil.exists():
                    cil = slozka / f"{_cisty(Path(nazev).stem)}-{i}.jpg"
                    i += 1
                cil.write_bytes(data)

    # ---------------- soupisky
    for n in z.namelist():
        p = PurePosixPath(n)
        if len(p.parts) != 2 or p.parts[0] != "soupisky" or p.suffix.lower() != ".csv":
            continue
        klub_imp = _cisty(p.stem)
        tmp = N.MEZIPAMET / "import_soupiska.csv"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(z.read(n))
        hraci_imp = nacti_soupisku(tmp)
        tmp.unlink(missing_ok=True)
        klub = S._najdi_klub(klub_imp)
        if not klub:
            r["nove_kluby"].append(klub_imp)
            klub = klub_imp
            lok_hraci = []
        else:
            lok_hraci = S._cti_soupisku(klub)
        # kde už hráči jsou (ve kterémkoli klubu)
        kde = {}
        for kk in S._kluby():
            for c, j, _p in S._cti_soupisku(kk):
                kde[normalizuj(j)] = (kk, c)
        vysledek = list(lok_hraci)
        obsazena = {c: j for c, j, _p in lok_hraci}
        for c, j, post in hraci_imp:
            j = prevod(j)
            if j is None:
                continue
            kj = normalizuj(j)
            if kj in kde:
                kk, cc = kde[kj]
                if normalizuj(kk) != normalizuj(klub):
                    r["rozdily"].append(_("{o}: u tebe v klubu {a}, v importu v klubu {b} (ponecháno tvoje)",
                                          o=j, a=kk, b=klub))
                elif cc != c:
                    r["rozdily"].append(_("{o}: u tebe číslo {a}, v importu {b} (ponecháno tvoje)", o=j, a=cc, b=c))
                continue
            if c in obsazena:
                r["rozdily"].append(_("{k}: číslo {c} má u tebe {a}, v importu {b} – nepřidáno",
                                      k=klub, c=c, a=obsazena[c], b=j))
                continue
            vysledek.append((c, j, post))
            obsazena[c] = j
            kde[kj] = (klub, c)
            r["novi_hraci"] += 1
        if provest and (vysledek != lok_hraci or klub in r["nove_kluby"]):
            S._zapis_soupisku(klub, vysledek)

    # ---------------- naučené tváře
    # Přebírají se JEN výřezy (jsou vidět v Databázi a dají se smazat); otisky si program spočítá sám svým
    # modelem. Surové otisky z naucene.json (starší verze) se ignorují – šlo by jimi neviditelně „přeučit“
    # rozpoznávání (plus = cizí tvář pod jménem osoby, minus = vypnout rozpoznání osoby).
    nove_vyrezy = {}
    from .sprava import nacti_zapomenute, nacti_zrusene_omyly, _cizi_soubory, _rel
    from .databaze import vyrezy_osoby
    zrusene_moje = {k: [int(h, 16) for h in v] for k, v in nacti_zrusene_omyly().items()}
    prepocitat = set()
    if provest:
        cizi = None
        for jm_v, hashe in _zrusene_omyly_z_balicku(z).items():
            jm_v = prevod(jm_v)
            k = normalizuj(jm_v) if jm_v else None
            for f in vyrezy_osoby(k, "minus") if k else []:
                cizi = _cizi_soubory() if cizi is None else cizi
                # jen omyly převzaté od kolegů – co jsem řekl já, mi nikdo nezruší
                if _rel(f) in cizi and any(_stejne(_dhash_souboru(f), h) for h in hashe):
                    f.unlink(missing_ok=True)
                    prepocitat.add(k)
    zapomenute = {k: {int(h, 16) for h in v} for k, v in nacti_zapomenute().items()}
    try:
        limit = max(1, int(N.nacti_nastaveni()["MAX_NAUCENYCH"]))
    except Exception:
        limit = 300
    kandidati = {}
    for n in sorted(z.namelist()):
        p = PurePosixPath(n)
        if len(p.parts) == 4 and p.parts[0] == "vyrezy" and p.parts[2] in ("plus", "minus") and p.suffix == ".jpg":
            jm_v = prevod(p.parts[1])
            if jm_v is None:
                continue
            k = normalizuj(jm_v)
            cil = slozka_vyrezu(k) / p.parts[2] / _cisty(p.name)
            if cil.exists():
                continue
            hb = _dhash_bajtu(z.read(n), MAX_ROZMER_VYREZU)
            if hb is None:
                continue                         # není to obrázek
            if zahodit_tvar(jm_v, hb, p.parts[2]):
                continue
            if k in zapomenute and any(_stejne(hb, h) for h in zapomenute[k]):
                continue                         # tuhle tvář jsem zapomněl – nevracet
            if p.parts[2] == "minus" and any(_stejne(hb, h) for h in zrusene_moje.get(k, ())):
                continue                         # „Není to on“ jsem u téhle tváře zrušil – nevracet
            kandidati.setdefault((k, jm_v, p.parts[2]), []).append((cil, n))
    for (k, jm_v, typ), seznam_ in kandidati.items():
        # limit naučených: převzaté výřezy nad limit se nekopírují (vlastní naučené tváře se kvůli nim nemažou)
        volno = limit - len(vyrezy_osoby(k, typ))
        if volno > 0:
            nove_vyrezy[(k, jm_v, typ)] = seznam_[:volno]
    r["vyrezy"] = sum(len(v) for v in nove_vyrezy.values())
    r["naucene"] = sum(len(v) for (_k, _j, t), v in nove_vyrezy.items() if t == "plus")
    prepocitat |= {k for (k, _j, _t) in nove_vyrezy}
    if provest and prepocitat:
        for seznam_ in nove_vyrezy.values():
            for cil, n in seznam_:
                data_v = z.read(n)
                if not _rozmer_ok(data_v, MAX_ROZMER_VYREZU):
                    continue
                img = cv2.imdecode(np.frombuffer(data_v, np.uint8), cv2.IMREAD_COLOR)
                if img is None:
                    continue
                cil.parent.mkdir(parents=True, exist_ok=True)
                cil.write_bytes(z.read(n))
        from .sprava import _prepocitej_naucene
        from .tvare import TvarovyModel
        model = TvarovyModel()
        for k in sorted(prepocitat):
            _prepocitej_naucene(k, model)

    # ---------------- zkratky a akce
    if "zkratky.json" in z.namelist():
        try:
            imp = json.loads(z.read("zkratky.json"))
        except Exception:
            imp = {}
        zk = nacti_zkratky()
        for k, v in imp.items():
            klub = S._najdi_klub(k) or _cisty(k)
            from .pm import cista_zkratka
            if klub not in zk and isinstance(v, str) and cista_zkratka(v):
                zk[klub] = cista_zkratka(v)
                r["zkratky"] += 1
        if provest and r["zkratky"]:
            uloz_zkratky(zk)
    if "sporty.json" in z.namelist():         # sport klubů a typy skupin: jen doplnit
        try:
            imp = json.loads(z.read("sporty.json"))
        except Exception:
            imp = {}
        if provest and isinstance(imp, dict):
            from . import sporty as _sp
            kl = {(S._najdi_klub(k) or _cisty(k)): v for k, v in (imp.get("kluby") or {}).items() if isinstance(k, str)}
            _sp.dopln(kl, imp.get("typy"))
    if "kody.json" in z.namelist():           # kódy z Photo Mechanicu: jen doplnit, moje zůstávají
        try:
            imp = json.loads(z.read("kody.json"))
        except Exception:
            imp = {}
        from .kody import nacti as nacti_kody, uloz as uloz_kody
        kd, pridano = nacti_kody(), 0
        for k, v in (imp.items() if isinstance(imp, dict) else []):
            if not isinstance(v, dict):
                continue
            klub = S._najdi_klub(k) or _cisty(k)
            moje = kd.setdefault(klub, {"pripona": str(v.get("pripona", ""))[:40], "osoby": []})
            zname = {normalizuj(o.get("jmeno", "")) for o in moje.get("osoby", [])}
            for o in v.get("osoby", []) if isinstance(v.get("osoby"), list) else []:
                if not (isinstance(o, dict) and isinstance(o.get("jmeno"), str) and o["jmeno"].strip()):
                    continue
                jm = prevod(o["jmeno"])          # opravy správců (přejmenování, sloučení, smazání) platí i pro kódy PM
                if jm is None or normalizuj(jm) in zname:
                    continue
                zaz = {x: str(o.get(x, ""))[:200] for x in ("kod", "cislo", "jmeno", "post", "pm")}
                zaz["jmeno"] = str(jm)[:200]
                moje["osoby"].append(zaz)
                zname.add(normalizuj(jm))
                pridano += 1
            if not moje["osoby"] and klub not in S._kluby():
                kd.pop(klub, None)
        if provest and pridano:
            uloz_kody(kd)
    for n in z.namelist():
        p = PurePosixPath(n)
        if len(p.parts) == 2 and p.parts[0] == "akce" and p.suffix == ".txt":
            data = z.read(n)
            nazev = _cisty(p.stem)
            cil = N.AKCE / f"{nazev}.txt"
            if cil.exists():
                if cil.read_bytes() == data:
                    continue
                cil = N.AKCE / f"{nazev} (import).txt"
                if cil.exists():
                    continue
            r["akce"].append(cil.stem)
            if provest:
                N.AKCE.mkdir(parents=True, exist_ok=True)
                cil.write_bytes(data)
    z.close()
    return r


def _pod_zamkem(f):
    from .nastaveni import pod_zamkem
    return pod_zamkem(f)


sloucit = _pod_zamkem(sloucit)      # 2.8.4: sloučení dat kolegů pod stejným zámkem jako ostatní zápisy
