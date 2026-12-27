"""Malé náhledy tváří pro seznam osob ve správě z mobilu.

Mac správce s propojeným mobilem ukládá do SOUKROMÉHO sdíleného repozitáře nalezy/tvare/<jméno>/<písmeno>.json:
{jméno osoby: malý JPEG tváře v base64}, podepsané párovacím klíčem jako nálezy. Rozdělené podle prvního písmene
jména, aby si telefon stáhl jen to, co je zrovna vidět, a aby se po změně jedné osoby nenahrávalo všechno.
Osoby, které si fotograf nepřeje sdílet, v nich nejsou. Fotky v databázi se jen čtou.
"""
import base64
import json
import shutil
import time
import unicodedata
from pathlib import Path

from . import nastaveni as N

SLOZKA = "nalezy/tvare/"
MEZIPAMET = N.KOREN / ".aktualizace" / "tvare_mobil"     # hotové náhledy, aby se nepočítaly znovu
VERZE = 1                                  # změna podoby náhledu = všechny se udělají znovu
STRANA = 96
KVALITA = 70
CAS = 20.0                                 # nejdéle tolik sekund výroby za jednu synchronizaci, zbytek při další


def pismeno(jmeno):
    """a–z podle prvního písmene bez diakritiky, jinak „_“. Stejně to počítá mobil (tvarSoubor)."""
    t = unicodedata.normalize("NFD", N.normalizuj(jmeno))
    c = next((x for x in t if not "\u0300" <= x <= "\u036f"), "")
    return c if "a" <= c <= "z" else "_"


def _seznam():
    """{písmeno: {jméno: (cesta k titulní fotce, je to naučený výřez, otisk souboru)}} bez nesdílených osob."""
    from . import sprava as S
    from .databaze import Databaze
    from .synchronizace import nesdilet
    tajne = {N.normalizuj(x) for x in nesdilet()}
    titulni, out = S.nacti_titulni(), {}
    for k, o in Databaze().osoby.items():
        if k in tajne or N.normalizuj(o.jmeno) in tajne:
            continue
        foto, vyrez = S.titulni_foto(k, o, titulni)
        p = Path(o.slozka) / foto if foto else S.cesta_vyrezu(o.jmeno, "plus", vyrez) if vyrez else None
        try:
            st = p.stat() if p else None
        except OSError:
            st = None
        if st:
            out.setdefault(pismeno(o.jmeno), {})[unicodedata.normalize("NFC", o.jmeno)] = (
                p, not foto, f"{VERZE}|{p.name}|{st.st_mtime_ns}|{st.st_size}")
    return out


def _detektor():
    """Vlastní detektor: ten z okna by se při souběžném použití popletl (pamatuje si rozměr fotky)."""
    from . import modely as MO
    return MO.Detektor(MO.aktivni("detektor"))


def nahled(p, je_vyrez, detektor=None):
    """Čtvercový náhled tváře (JPEG v base64), "" když fotka nejde přečíst.
    Tvář se najde na zmenšené fotce; bez jasné hlavní tváře zůstane střed fotky jako v Databázi na Macu."""
    import cv2
    from .kompakt import delsi_strana
    d = 0 if je_vyrez else delsi_strana(p) or 0
    if d > 16000:
        return ""
    redukce = next((r for f, r in ((8, cv2.IMREAD_REDUCED_COLOR_8), (4, cv2.IMREAD_REDUCED_COLOR_4),
                                   (2, cv2.IMREAD_REDUCED_COLOR_2)) if d / f >= 640), cv2.IMREAD_COLOR)
    img = cv2.imread(str(p), redukce)
    if img is None:
        return ""
    H, W = img.shape[:2]
    a = min(H, W)
    x, y = (W - a) / 2, (H - a) * .3
    if not je_vyrez:
        m = min(1.0, 480 / max(H, W))
        male = cv2.resize(img, (max(1, round(W * m)), max(1, round(H * m))), interpolation=cv2.INTER_AREA) if m < 1 else img
        tv = sorted(([float(q) / m for q in f[:4]] for f in (detektor or _detektor()).detect(male)), key=lambda t: -t[2] * t[3])
        if tv and (len(tv) == 1 or tv[0][2] * tv[0][3] > 2 * tv[1][2] * tv[1][3]):
            bx, by, bw, bh = tv[0]
            a = min(a, 1.7 * max(bw, bh))
            x = min(max(0, bx + bw / 2 - a / 2), W - a)
            y = min(max(0, by + bh * .47 - a / 2), H - a)
    a, x, y = max(1, int(a)), int(x), int(y)
    v = cv2.resize(img[y:y + a, x:x + a], (STRANA, STRANA), interpolation=cv2.INTER_AREA)
    ok, b = cv2.imencode(".jpg", v, [cv2.IMWRITE_JPEG_QUALITY, KVALITA])
    return base64.b64encode(b.tobytes()).decode() if ok else ""


def _nacti_hotove(c):
    try:
        d = json.loads((MEZIPAMET / f"{c}.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def zapis(repo, vetev, jmeno, soubory):
    """Po synchronizaci nahraje písmena, která se změnila nebo v repozitáři chybí. soubory = strom repozitáře.
    Bez propojeného mobilu (nebo když už nejsem správce) své náhledy z repozitáře i z Macu smaže."""
    from . import mobil as M
    from . import spravci as SP
    from . import synchronizace as Y
    pred = Y.nacti_stav().get("tvare_mobil")
    pred = pred if isinstance(pred, dict) else {}            # {cesta: {otisk, sha}}
    if not (SP.jsem_spravce() and M.propojeno()):
        if pred:
            Y.zapis_do_repa(repo, vetev, {c: None for c in pred}, f"Popisky: náhledy – {jmeno}")
            _uloz(None)
        shutil.rmtree(MEZIPAMET, ignore_errors=True)
        return False
    slozka, konec = f"{SLOZKA}{Y.cisty_clen(jmeno)}/", time.monotonic() + CAS
    seznam, data, stav, det = _seznam(), {}, {}, None
    for c, lide in sorted(seznam.items()):
        cesta = f"{slozka}{c}.json"
        otisk = M.podpis(json.dumps(sorted((j, x[2]) for j, x in lide.items()), ensure_ascii=False))
        stary = pred.get(cesta)
        if stary and stary.get("otisk") == otisk and stary.get("sha") == (soubory.get(cesta) or {}).get("sha"):
            stav[cesta] = stary
            continue
        hotove, nove, cely = _nacti_hotove(c), {}, True
        for j, (p, je_vyrez, o) in lide.items():
            if (hotove.get(j) or [""])[0] == o:
                nove[j] = hotove[j]
            elif time.monotonic() < konec:
                try:
                    det = det or _detektor()
                    nove[j] = [o, nahled(p, je_vyrez, det)]
                except Exception:                    # jedna vadná fotka nesmí zastavit ostatní
                    nove[j] = [o, ""]
            else:
                cely = False
        MEZIPAMET.mkdir(parents=True, exist_ok=True)
        N.zapis_atomicky(MEZIPAMET / f"{c}.json", json.dumps(nove, ensure_ascii=False))
        # nedodělané písmeno se nahraje, až bude celé – ale odebranou osobu (nesdílet, smazaná) nesmí v repu nechat
        if cely or stary:
            obsah = json.dumps({"kdy": time.strftime("%Y-%m-%dT%H:%M:%S"), "tvare": {j: x[1] for j, x in nove.items() if x[1]}},
                               ensure_ascii=False, separators=(",", ":"))
            data[cesta] = json.dumps({"obsah": obsah, "hmac": M.podpis(obsah)}, ensure_ascii=False).encode("utf-8")
            stav[cesta] = {"otisk": otisk if cely else "", "sha": ""}
    for cesta in pred:
        if cesta not in stav:
            data[cesta] = None
    if MEZIPAMET.is_dir():
        for f in MEZIPAMET.glob("*.json"):
            if f.stem not in seznam:
                f.unlink(missing_ok=True)
    if not data:
        return False
    bloby = Y.zapis_do_repa(repo, vetev, data, f"Popisky: náhledy – {jmeno}") or {}
    for cesta, sha in bloby.items():
        stav[cesta]["sha"] = sha
    _uloz(stav)
    return True


def _uloz(stav):
    from . import synchronizace as Y
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        if stav:
            s["tvare_mobil"] = stav
        else:
            s.pop("tvare_mobil", None)
        Y._uloz_stav(s)
