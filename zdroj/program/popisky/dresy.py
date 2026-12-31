"""Postavy a čísla dresů pomocí Apple Vision (jen macOS) + barva dresu."""
import re
import sys
import threading

import cv2
import numpy as np
from .i18n import _

DOSTUPNE = False
CHYBA = ""
if sys.platform == "darwin":
    try:
        import Vision  # pyobjc-framework-Vision
        from Foundation import NSData
        DOSTUPNE = True
    except Exception as e:  # pragma: no cover
        CHYBA = _("Apple Vision není k dispozici: {e}", e=e)
else:
    CHYBA = _("Čtení čísel dresů funguje jen na macOS (Apple Vision).")


# Apple Vision se mezi verzemi macOS mění (např. „NSInvalidArgumentException – key does not exist“).
# Chyba čtení čísel NESMÍ shodit celou fotku: zapíše se do diagnostiky, zkusí se jiný způsob předání
# obrázku a po opakovaném selhání se čtení čísel do konce běhu vypne (tváře fungují dál).
STAV = {"selhani": 0, "vypnuto": False, "chyba": "", "zpusob": None}
MAX_SELHANI = 3


def reset_stavu():
    STAV.update(selhani=0, vypnuto=False, chyba="")
    PREDEM["vypnuto"] = False


# Čtení dresů předem na pozadí (zatímco se popisuje předchozí fotka). Nejvýš dvě čtení naráz; každé má vlastní
# požadavek i obrázek. Když čtení na pozadí selže, nic se nezkazí: chyba se nepočítá do STAV, nic se neuloží,
# fotku přečte hlavní vlákno samo a čtení předem se do konce běhu vypne.
PREDEM = {"vypnuto": False}
_NAJEDNOU = threading.BoundedSemaphore(2)
_VLAKNO = threading.local()


def na_pozadi(ano):
    _VLAKNO.pozadi, _VLAKNO.selhani = bool(ano), 0


def _zapocti_selhani(e):
    if getattr(_VLAKNO, "pozadi", False):
        _VLAKNO.selhani += 1
        PREDEM["vypnuto"] = True
        return
    STAV["selhani"] += 1
    STAV["chyba"] = f"{type(e).__name__}: {e}"


def pocet_selhani():
    """Selhání, která se týkají tohoto vlákna (podle nich se pozná, že se přečtené nemá ukládat)."""
    return _VLAKNO.selhani if getattr(_VLAKNO, "pozadi", False) else STAV["selhani"]


def _jpeg_data(img_bgr):
    ok, buf = cv2.imencode(".jpg", img_bgr, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return NSData.dataWithBytes_length_(buf.tobytes(), len(buf))


def _handler_data(img_bgr):
    return Vision.VNImageRequestHandler.alloc().initWithData_options_(_jpeg_data(img_bgr), {})


def _handler_bez_voleb(img_bgr):
    return Vision.VNImageRequestHandler.alloc().initWithData_options_(_jpeg_data(img_bgr), None)


def _handler_cgimage(img_bgr):
    import Quartz
    zdroj = Quartz.CGImageSourceCreateWithData(_jpeg_data(img_bgr), None)
    cg = Quartz.CGImageSourceCreateImageAtIndex(zdroj, 0, None)
    return Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None)


ZPUSOBY = (("data", _handler_data), ("data-bez-voleb", _handler_bez_voleb), ("cgimage", _handler_cgimage))


def _proved(nazev, img_bgr, req):
    """Spustí požadavek Vision; zkouší způsoby předání obrázku. Vrátí výsledky, nebo None při selhání."""
    if STAV["vypnuto"]:
        return None
    poradi = sorted(ZPUSOBY, key=lambda z: z[0] != STAV["zpusob"])
    posledni = None
    for jmeno, fn in poradi:
        try:
            with _NAJEDNOU:
                ok = fn(img_bgr).performRequests_error_([req], None)
            if isinstance(ok, tuple) and ok and ok[0] is False:
                raise RuntimeError(str(ok[1]))
            STAV["zpusob"] = jmeno
            return list(req.results() or [])
        except Exception as e:  # noqa: BLE001 – chyby z Objective-C přicházejí jako různé typy
            posledni = e
    _zapocti_selhani(posledni)
    try:
        from . import diagnostika as DG
        DG.zapis_vyjimku(f"Apple Vision – {nazev}", posledni)
    except Exception:
        pass
    if STAV["selhani"] >= MAX_SELHANI:
        STAV["vypnuto"] = True
    return None


def _na_pixely(bb, w, h):
    """Vision: normalizované souřadnice s počátkem vlevo dole -> (x, y, w, h) v pixelech."""
    x, y = bb.origin.x, bb.origin.y
    bw, bh = bb.size.width, bb.size.height
    return (x * w, (1.0 - y - bh) * h, bw * w, bh * h)


def _najdi_postavy(img, max_strana=1600):
    """Vrátí seznam boxů (x, y, w, h) postav v souřadnicích img."""
    if not DOSTUPNE:
        return []
    h, w = img.shape[:2]
    s = min(1.0, max_strana / max(h, w))
    male = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else img
    if STAV["vypnuto"]:
        return []
    try:
        req = Vision.VNDetectHumanRectanglesRequest.alloc().init()
    except Exception as e:  # noqa: BLE001
        _zapocti_selhani(e)
        return []
    try:
        req.setUpperBodyOnly_(False)
    except Exception:
        pass
    boxy = []
    for obs in (_proved("postavy", male, req) or []):
        x, y, bw, bh = _na_pixely(obs.boundingBox(), male.shape[1], male.shape[0])
        boxy.append((x / s, y / s, bw / s, bh / s))
    return boxy


_CISLO = re.compile(r"(?<!\d)(\d{1,2})(?!\d)")


def _precti_vse(vyrez, min_jistota=0.45):
    """OCR výřezu postavy. Vrátí {"cisla": [(cislo, skore)], "slova": [(SLOVO, jistota)], "texty": [surový text]}."""
    prazdne = {"cisla": [], "slova": [], "texty": []}
    if not DOSTUPNE or vyrez.size == 0:
        return prazdne
    h, w = vyrez.shape[:2]
    # malé výřezy zvětšíme, ať má OCR s čím pracovat
    if max(h, w) < 700:
        f = 700 / max(h, w)
        vyrez = cv2.resize(vyrez, (round(w * f), round(h * f)), interpolation=cv2.INTER_CUBIC)
    try:
        req = Vision.VNRecognizeTextRequest.alloc().init()
    except Exception as e:  # noqa: BLE001
        _zapocti_selhani(e)
        return prazdne
    for nastav in (lambda: req.setRecognitionLevel_(0),          # VNRequestTextRecognitionLevelAccurate
                   lambda: req.setUsesLanguageCorrection_(False),
                   lambda: req.setMinimumTextHeight_(0.02)):
        try:
            nastav()
        except Exception:
            pass
    kandidati, slova, texty = {}, {}, []
    for obs in (_proved("čísla dresů", vyrez, req) or []):
        vyska = obs.boundingBox().size.height
        for i, c in enumerate(obs.topCandidates_(3) or []):
            surovy = str(c.string()).strip()
            text = surovy.replace(" ", "").lstrip("#")
            conf = float(c.confidence())
            if i == 0:
                texty.append(f"{surovy} ({conf:.2f})")
            if conf < min_jistota:
                continue
            ciste = re.fullmatch(r"\d{1,2}", text) is not None
            for m in _CISLO.finditer(text):
                cislo = str(int(m.group(1)))
                skore = conf * (0.5 + vyska) * (1.0 if ciste else 0.6)
                kandidati[cislo] = max(kandidati.get(cislo, 0), skore)
            for slovo in re.findall(r"[^\W\d_]{3,}", surovy):
                slova[slovo.upper()] = max(slova.get(slovo.upper(), 0), conf)
    return {"cisla": sorted(kandidati.items(), key=lambda kv: -kv[1]),
            "slova": sorted(slova.items(), key=lambda kv: -kv[1]), "texty": texty}


def _precti_cisla(vyrez, min_jistota=0.45):
    return _precti_vse(vyrez, min_jistota)["cisla"]


def _jiste(nazev, fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception as e:  # noqa: BLE001
        _zapocti_selhani(e)
        if STAV["selhani"] >= MAX_SELHANI:
            STAV["vypnuto"] = True
        try:
            from . import diagnostika as DG
            DG.zapis_vyjimku(f"Apple Vision – {nazev}", e)
        except Exception:
            pass
        return []


def najdi_postavy(img, max_strana=1600):
    """Vrátí seznam boxů (x, y, w, h) postav v souřadnicích img. Při chybě Vision prázdný seznam."""
    return _jiste("postavy", _najdi_postavy, img, max_strana)


def precti_dres(vyrez, min_jistota=0.45):
    """Čísla i slova (příjmení na zádech) z výřezu postavy. Při chybě Vision prázdný výsledek."""
    r = _jiste("čísla dresů", _precti_vse, vyrez, min_jistota)
    return r if isinstance(r, dict) else {"cisla": [], "slova": [], "texty": []}


def otoc(vyrez, uhel):
    """Výřez otočený o úhel (stupně, + = proti směru hodinek) na větším plátně – nic se neusekne."""
    h, w = vyrez.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), uhel, 1.0)
    c, s_ = abs(m[0, 0]), abs(m[0, 1])
    nw, nh = int(h * s_ + w * c), int(h * c + w * s_)
    m[0, 2] += nw / 2 - w / 2
    m[1, 2] += nh / 2 - h / 2
    return cv2.warpAffine(vyrez, m, (nw, nh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


UHLY_NAVIC = (-35, 35)     # hráč v pádu / v předklonu: číslo na dresu je šikmo – zkusí se i natočené


def precti_dres_natocene(vyrez, min_jistota=0.45):
    """Jako precti_dres, ale když rovně nic nenajde, zkusí výřez natočit (ležící / padající hráč)."""
    r = precti_dres(vyrez, min_jistota)
    if r["cisla"] or r["slova"] or not DOSTUPNE:
        return r
    for u in UHLY_NAVIC:
        r2 = precti_dres(otoc(vyrez, u), min_jistota)
        r["texty"] = (r["texty"] + r2["texty"])[:15]
        if r2["cisla"] or r2["slova"]:
            r2["texty"] = r["texty"]
            return r2
    return r


def precti_cisla(vyrez, min_jistota=0.45):
    """OCR výřezu postavy. Vrátí [(cislo, skore)] seřazené od nejlepšího. Při chybě Vision prázdný seznam."""
    return _jiste("čísla dresů", _precti_cisla, vyrez, min_jistota)


# ------------------------------------------------------------------ barvy
BARVY = {
    "bílá": (240, 240, 240), "bila": (240, 240, 240),
    "černá": (25, 25, 25), "cerna": (25, 25, 25),
    "červená": (200, 25, 35), "cervena": (200, 25, 35),
    "vínová": (115, 20, 45), "vinova": (115, 20, 45),
    "modrá": (20, 70, 180), "modra": (20, 70, 180),
    "tmavě modrá": (15, 30, 80), "tmave modra": (15, 30, 80),
    "světle modrá": (100, 170, 230), "svetle modra": (100, 170, 230),
    "zelená": (20, 130, 60), "zelena": (20, 130, 60),
    "žlutá": (245, 210, 20), "zluta": (245, 210, 20),
    "oranžová": (240, 120, 20), "oranzova": (240, 120, 20),
    "šedá": (130, 130, 130), "seda": (130, 130, 130),
    "fialová": (110, 40, 150), "fialova": (110, 40, 150),
    "zlatá": (200, 160, 50), "zlata": (200, 160, 50),
    "hnědá": (100, 60, 30), "hneda": (100, 60, 30),
    "tyrkysová": (0, 150, 150), "tyrkysova": (0, 150, 150),
    "růžová": (230, 90, 150), "ruzova": (230, 90, 150),
    "béžová": (215, 195, 150), "bezova": (215, 195, 150),
    "limetková": (170, 220, 40), "limetkova": (170, 220, 40),
    "stříbrná": (190, 195, 200), "stribrna": (190, 195, 200),
    "tmavě zelená": (10, 70, 40), "tmave zelena": (10, 70, 40),
}


def barva_na_rgb(text):
    t = (text or "").strip().lower()
    if re.fullmatch(r"#?[0-9a-f]{6}", t):
        t = t.lstrip("#")
        return tuple(int(t[i:i + 2], 16) for i in (0, 2, 4))
    return BARVY.get(t)


def _lab(rgb):
    px = np.uint8([[list(rgb[::-1])]])           # BGR
    l, a, b = cv2.cvtColor(px, cv2.COLOR_BGR2LAB)[0, 0].astype(np.float32)
    return np.array([l * 100 / 255, a - 128, b - 128])


def barva_dresu(img, box):
    """Dominantní barva trupu (RGB) uvnitř boxu postavy."""
    x, y, w, h = box
    x0, x1 = int(x + w * 0.25), int(x + w * 0.75)
    y0, y1 = int(y + h * 0.22), int(y + h * 0.55)
    H, W = img.shape[:2]
    x0, x1, y0, y1 = max(0, x0), min(W, x1), max(0, y0), min(H, y1)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None
    trup = cv2.resize(img[y0:y1, x0:x1], (40, 40), interpolation=cv2.INTER_AREA)
    vzorky = trup.reshape(-1, 3).astype(np.float32)
    krit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    cv2.setRNGSeed(1)              # tentýž dres = vždy tatáž barva (jinak se o 1–2 odstíny lišila běh od běhu)
    _r, stitky, stredy = cv2.kmeans(vzorky, 3, None, krit, 2, cv2.KMEANS_PP_CENTERS)
    nejcastejsi = np.bincount(stitky.flatten()).argmax()
    b, g, r = stredy[nejcastejsi]
    return (int(r), int(g), int(b))


def vzdalenost(rgb1, rgb2):
    return float(np.linalg.norm(_lab(rgb1) - _lab(rgb2)))


def stredni_barva(vzorky):
    """Medián barev (odolný vůči rozhodčím, reklamám a stínům)."""
    if not vzorky:
        return None
    a = np.array(vzorky, dtype=np.float32)
    return tuple(int(round(v)) for v in np.median(a, axis=0))


def barva_v_bode(img, x, y, polomer=None):
    """Barva látky kolem bodu (kliknutí kapátkem): medián okolí bez odlesků a stínů."""
    H, W = img.shape[:2]
    r = polomer or max(4, int(min(H, W) * 0.012))
    x, y = int(x), int(y)
    vyrez = img[max(0, y - r):min(H, y + r + 1), max(0, x - r):min(W, x + r + 1)].reshape(-1, 3).astype(np.float32)
    if not len(vyrez):
        return None
    jas = vyrez.sum(axis=1)
    lo, hi = np.percentile(jas, 15), np.percentile(jas, 85)
    vyber = vyrez[(jas >= lo) & (jas <= hi)]
    if not len(vyber):
        vyber = vyrez
    b, g, rr = np.median(vyber, axis=0)
    return (int(rr), int(g), int(b))


def rgb_na_hex(rgb):
    return "#%02X%02X%02X" % tuple(int(v) for v in rgb)


def nejblizsi_nazev(rgb):
    """Nejbližší pojmenovaná barva (pro hlášení)."""
    jmena = {k: v for k, v in BARVY.items() if any(ch in k for ch in "áéěíóúůýčďňřšťž")}
    return min(jmena, key=lambda k: vzdalenost(rgb, jmena[k]))


def urci_tym(rgb, tymy_rgb):
    """tymy_rgb: [(klub, rgb)]. Vrátí klub, nebo None když to není jasné."""
    if rgb is None:
        return None
    platne = [(k, c) for k, c in tymy_rgb if c is not None]
    if not platne:
        return None
    lab = _lab(rgb)
    vzd = sorted((float(np.linalg.norm(lab - _lab(c))), k) for k, c in platne)
    if len(vzd) == 1:
        return vzd[0][1] if vzd[0][0] < 40 else None
    if vzd[0][0] < 0.7 * vzd[1][0]:
        return vzd[0][1]
    return None
