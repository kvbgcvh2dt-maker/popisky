"""Úspora místa: referenční fotky se nahrazují malým výřezem tváře.

Pro rozpoznávání se z fotky použije jen tvář (otisk 128 čísel). Celé originály
v databázi zbytečně zabírají místo, proto se každá větší fotka zmenší na výřez
tváře s okrajem (nejdelší strana 400 px, JPEG ~20–40 kB)."""
import shutil
import time
from pathlib import Path

import cv2

from . import nastaveni as N

STRANA = 400            # výřez tváře
STRANA_BEZ_TVARE = 800  # když tvář nenajdu, aspoň zmenším
LIMIT_BAJTU = 150_000   # menší soubory už nezmenšujeme


def potrebuje_zmensit(p: Path) -> bool:
    try:
        if p.suffix.lower() == ".png":
            return True
        if p.stat().st_size > LIMIT_BAJTU:
            return True
        img = cv2.imread(str(p), cv2.IMREAD_REDUCED_GRAYSCALE_2)
        return img is not None and max(img.shape[:2]) * 2 > STRANA * 1.6
    except OSError:
        return False


def vyrez_tvare(img, tvar_box):
    x, y, w, h = tvar_box
    H, W = img.shape[:2]
    x0, x1 = int(max(0, x - 0.6 * w)), int(min(W, x + 1.6 * w))
    y0, y1 = int(max(0, y - 0.6 * h)), int(min(H, y + 1.7 * h))
    v = img[y0:y1, x0:x1]
    s = min(1.0, STRANA / max(v.shape[:2]))
    if s < 1:
        v = cv2.resize(v, (round(v.shape[1] * s), round(v.shape[0] * s)), interpolation=cv2.INTER_AREA)
    return v


def zmensi(p: Path, img=None, tvare=None, model=None) -> Path:
    """Nahradí soubor malým výřezem tváře. Vrátí novou cestu (vždy .jpg).
    Fotka s víc obličeji se nezmenšuje – nejdřív musí uživatel vybrat, který obličej patří k osobě
    (sprava.vyber_tvar); jinak by se mohl navždy ponechat špatný."""
    if img is None:
        img = cv2.imread(str(p), cv2.IMREAD_COLOR)
        if img is None:
            return p
    if tvare is None:
        if model is None:
            from .tvare import TvarovyModel
            model = TvarovyModel()
        tvare = model.najdi(img, max_strana=1600)
    if len(tvare) > 1:
        return p
    if tvare:
        nej = tvare[0]
        vystup = vyrez_tvare(img, nej["box"])
    else:
        s = min(1.0, STRANA_BEZ_TVARE / max(img.shape[:2]))
        vystup = cv2.resize(img, (round(img.shape[1] * s), round(img.shape[0] * s)),
                            interpolation=cv2.INTER_AREA) if s < 1 else img
    ok, buf = cv2.imencode(".jpg", vystup, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        return p
    cil = p.with_suffix(".jpg")
    if cil != p and cil.exists():
        i = 2
        while (p.parent / f"{p.stem}-{i}.jpg").exists():
            i += 1
        cil = p.parent / f"{p.stem}-{i}.jpg"
    tmp = cil.with_name("." + cil.name + ".tmp")
    tmp.write_bytes(buf.tobytes())
    tmp.replace(cil)
    if cil != p:
        p.unlink(missing_ok=True)
        try:                                   # převzatá od kolegy zůstane převzatá; titulní fotka jde s ní (audit 2 B)
            from .synchronizace import presun_cizi
            presun_cizi([(p, cil)])
        except Exception:
            pass
        try:
            from .sprava import _titulni_prejmenuj
            _titulni_prejmenuj(p, cil)
        except Exception:
            pass
    return cil


# ------------------------------------------------------------------ velikost a údržba
def velikost(cesta: Path) -> int:
    if not cesta.exists():
        return 0
    if cesta.is_file():
        return cesta.stat().st_size
    return sum(f.stat().st_size for f in cesta.rglob("*") if f.is_file())


def prehled_velikosti():
    return {
        "tvare": velikost(N.TVARE),
        "naucene": velikost(N.NAUCENE) - velikost(N.ZAZNAMY),
        "zaznamy": velikost(N.ZAZNAMY),
        "mezipamet": velikost(N.MEZIPAMET),
        "kos": velikost(N.DATABAZE / "kos"),
        "celkem": velikost(N.DATABAZE),
        "fotek": sum(1 for f in N.TVARE.rglob("*") if f.suffix.lower() in (".jpg", ".jpeg", ".png")) if N.TVARE.exists() else 0,
        "zaznamu": sum(1 for _f in N.ZAZNAMY.glob("*.json")) if N.ZAZNAMY.exists() else 0,
    }


def zmensi_vse(hlaseni=None):
    """Zmenší všechny velké referenční fotky. Vrací (počet, ušetřeno bajtů)."""
    from .tvare import TvarovyModel
    model = None
    pocet, pred = 0, velikost(N.TVARE)
    for p in sorted(N.TVARE.rglob("*")) if N.TVARE.exists() else []:
        if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png") and not p.name.startswith(".") \
                and potrebuje_zmensit(p):
            model = model or TvarovyModel()
            if hlaseni:
                hlaseni(p.parent.name + " – " + p.name)
            puvodne = p.stat().st_size
            novy = zmensi(p, model=model)
            if novy != p or novy.stat().st_size != puvodne:
                pocet += 1
    return pocet, max(0, pred - velikost(N.TVARE))


def smaz_stare_zaznamy(dnu):
    """Záznamy pro učení starší než N dní se smažou (fotky se po nich už neopravují)."""
    if not N.ZAZNAMY.exists() or dnu <= 0:
        return 0
    hranice = time.time() - dnu * 86400
    n = 0
    for p in N.ZAZNAMY.glob("*.json"):
        try:
            if p.stat().st_mtime < hranice:
                p.unlink()
                n += 1
        except OSError:
            pass
    return n


def vysypat_kos():
    kos = N.DATABAZE / "kos"
    v = velikost(kos)
    if kos.exists():
        shutil.rmtree(kos)
    return v


def rozmery(p):
    """(šířka, výška) obrázku z hlavičky (JPEG, PNG) bez dekódování; p = cesta nebo bajty. (0, 0) = nezjištěno."""
    import io
    try:
        with (io.BytesIO(p) if isinstance(p, (bytes, bytearray)) else open(p, "rb")) as f:
            zac = f.read(32)
            if zac[:8] == b"\x89PNG\r\n\x1a\n":
                return int.from_bytes(zac[16:20], "big"), int.from_bytes(zac[20:24], "big")
            if zac[:2] != b"\xff\xd8":
                return 0, 0
            f.seek(2)
            for _ in range(500):
                b = f.read(1)
                if b != b"\xff":
                    return 0, 0
                znacka = f.read(1)
                while znacka == b"\xff":           # výplňové bajty 0xFF mezi značkami
                    znacka = f.read(1)
                if not znacka:
                    return 0, 0
                znacka = znacka[0]
                if znacka == 0x01 or 0xD0 <= znacka <= 0xD8:   # samostatné značky bez délky
                    continue
                dl = f.read(2)
                if len(dl) < 2:
                    return 0, 0
                delka = int.from_bytes(dl, "big")
                if znacka in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    d = f.read(5)
                    return int.from_bytes(d[3:5], "big"), int.from_bytes(d[1:3], "big")
                if znacka == 0xDA or delka < 2:
                    return 0, 0                  # začátek obrazových dat bez SOF = nestandardní soubor
                f.seek(delka - 2, 1)
    except (OSError, ValueError):
        pass
    return 0, 0


def delsi_strana(p):
    """Delší strana obrázku z hlavičky (JPEG, PNG) bez dekódování; 0 = nezjištěno."""
    return max(rozmery(p))
