"""Registr výměnných modelů.

Typy modelů:
  detektor – hledání tváří ve fotce          (engine: opencv-yunet)
  tvare    – otisk tváře pro rozpoznání       (engine: opencv-sface, onnx-arcface)
  cisla    – čtení čísel dresů                (engine: apple-vision)

Vestavěné modely jsou popsané v program/modely/modely.json, stažené modely leží
v Popisky/modely/<id>/model.json (mimo složku programu, takže je aktualizace
programu nesmaže). Nový model stejného enginu = jen soubor + model.json, bez kódu.
"""
import json
from pathlib import Path

import cv2
import numpy as np

from . import nastaveni as N

VESTAVENE = N.PROGRAM / "modely"
STAZENE = N.KOREN / "modely"
TYPY = ("detektor", "tvare", "cisla")
KLIC_NASTAVENI = {"detektor": "MODEL_DETEKTOR", "tvare": "MODEL_TVARI", "cisla": "MODEL_CISLA"}
ENGINY = {"detektor": {"opencv-yunet"}, "tvare": {"opencv-sface", "onnx-arcface"}, "cisla": {"apple-vision"}}

# standardní body ArcFace (oči, nos, koutky úst) pro zarovnání tváře na 112×112
SABLONA_112 = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366],
                        [41.5493, 92.3655], [70.7299, 92.2041]], np.float32)


def _nacti_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def seznam():
    """Všechny nainstalované modely: id -> popis (s absolutní cestou 'slozka')."""
    out = {}
    reg = _nacti_json(VESTAVENE / "modely.json") or {}
    for m in reg.get("modely", []):
        m = dict(m, slozka=str(VESTAVENE), vestaveny=True)
        out[m["id"]] = m
    if STAZENE.exists():
        for d in sorted(STAZENE.iterdir()):
            m = _nacti_json(d / "model.json") if d.is_dir() else None
            if m and m.get("id") and m.get("typ") in TYPY:
                out[m["id"]] = dict(m, slozka=str(d), vestaveny=False)
    return out


def vychozi():
    reg = _nacti_json(VESTAVENE / "modely.json") or {}
    return reg.get("vychozi", {})


def aktivni_id(typ):
    n = N.nacti_nastaveni()
    zvoleny = str(n.get(KLIC_NASTAVENI[typ], "") or "")
    vse = seznam()
    if zvoleny in vse and vse[zvoleny]["typ"] == typ and podporovany(vse[zvoleny]):
        return zvoleny
    return vychozi().get(typ)


def aktivni(typ):
    return seznam().get(aktivni_id(typ))


def podporovany(m):
    """Umí tahle verze programu daný engine spustit – a dává tu model správné výsledky?"""
    if m.get("engine") not in ENGINY.get(m.get("typ"), set()):
        return False
    minimum = m.get("min_opencv")
    if minimum:
        ver = tuple(int(x) for x in cv2.__version__.split(".")[:2])
        if ver < tuple(int(x) for x in str(minimum).split(".")[:2]):
            return False
    if m.get("test_otisk") and m.get("slozka") and m.get("soubor"):
        return over_model(m)
    return True


_OVERENO = {}


def testovaci_vyrez():
    """Pevný „výřez“ 112×112 (stejný na každém počítači) pro kontrolní výpočet modelu."""
    return np.random.default_rng(7).integers(0, 256, (112, 112, 3), dtype=np.uint8)


def over_model(m):
    """Kontrolní výpočet: otisk testovacího výřezu musí sedět s referencí z model.json.
    Jiná verze OpenCV může model načíst, a přesto počítat špatně – takový model se nepoužije."""
    klic = (m.get("id"), soubor(m), cv2.__version__)
    if klic not in _OVERENO:
        try:
            e = Rozpoznavac(m).otisk(testovaci_vyrez())
            ref = np.asarray(m["test_otisk"], np.float32)
            ref = ref / (np.linalg.norm(ref) + 1e-9)
            _OVERENO[klic] = e.shape == ref.shape and float(e @ ref) >= 0.995
        except Exception:
            _OVERENO[klic] = False
    return _OVERENO[klic]


def soubor(m):
    return str(Path(m["slozka"]) / m["soubor"])


def prahy(m):
    # SHLUK = podobnost pro seskupení neznámých tváří v Učení (každý model má jiné měřítko podobnosti)
    p = {"JISTA_SHODA": 0.50, "MOZNA_SHODA": 0.38, "ODSTUP": 0.06, "SHLUK": 0.50}
    for k, v in (m or {}).get("prahy", {}).items():
        if k.upper() in p:
            p[k.upper()] = float(v)
    return p


# ------------------------------------------------------------------ zarovnání a enginy
ZAROVNANI = 2          # verze zarovnání (2.6.0: s antialiasingem) – součást klíče mezipaměti otisků referencí


def zarovnej(img, radek):
    """Výřez tváře 112×112 zarovnaný podle 5 bodů (jako OpenCV alignCrop), s antialiasingem: velká tvář
    (portrét ze 45 Mpx) se nejdřív zmenší INTER_AREA a až pak se zarovná. Samotný warpAffine by při zmenšení
    3–10× bral jen každý n-tý pixel – šum senzoru a doostření z fotoaparátu by otisk znatelně zkreslily
    (změřeno: podobnost téže fotky 0,75 -> 0,98 u SFace)."""
    lm = np.asarray(radek[4:14], np.float32).reshape(5, 2)
    A, _ = cv2.estimateAffinePartial2D(lm, SABLONA_112, method=cv2.LMEDS)
    if A is None:
        return None
    s = float(np.hypot(A[0, 0], A[0, 1]))                 # měřítko výřez / obrázek
    if s >= 0.67:
        return cv2.warpAffine(img, A, (112, 112))
    inv = cv2.invertAffineTransform(A)
    rohy = inv @ np.array([[0, 0, 1], [112, 0, 1], [0, 112, 1], [112, 112, 1]], np.float32).T
    H, W = img.shape[:2]
    x0, y0 = (int(max(0, np.floor(v) - 4)) for v in rohy.min(1))
    x1, y1 = int(min(W, np.ceil(rohy[0].max()) + 4)), int(min(H, np.ceil(rohy[1].max()) + 4))
    if x1 - x0 < 4 or y1 - y0 < 4:
        return cv2.warpAffine(img, A, (112, 112))
    k = s * 1.5                                            # ve warpu zbude jen mírné zmenšení 1,5×
    roi = cv2.resize(img[y0:y1, x0:x1], None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    A2 = A @ np.array([[1 / k, 0, x0], [0, 1 / k, y0], [0, 0, 1]], np.float64)
    return cv2.warpAffine(roi, A2, (112, 112))


class Detektor:
    def __init__(self, m):
        self.m = m
        self.det = cv2.FaceDetectorYN.create(soubor(m), "", (320, 320), float(m.get("skore", 0.7)),
                                             float(m.get("nms", 0.3)), 5000)

    def detect(self, img):
        self.det.setInputSize((img.shape[1], img.shape[0]))
        _, tvare = self.det.detect(img)
        return [] if tvare is None else list(tvare)


class Rozpoznavac:
    """Z výřezu 112×112 udělá normalizovaný otisk tváře."""

    def __init__(self, m):
        self.m = m
        self.id = m["id"]
        if m["engine"] == "opencv-sface":
            self.rec = cv2.FaceRecognizerSF.create(soubor(m), "")
            self.net = None
        else:  # onnx-arcface – libovolný model ONNX se vstupem zarovnané tváře
            self.net = cv2.dnn.readNetFromONNX(soubor(m))
            self.vstup = int(m.get("vstup", 112))
            self.mean = tuple(float(x) for x in m.get("mean", [0, 0, 0]))
            self.scale = float(m.get("scale", 1.0))
            self.rgb = bool(m.get("rgb", True))

    def otisk(self, vyrez):
        if self.net is None:
            e = self.rec.feature(vyrez)
        else:
            v = vyrez if vyrez.shape[0] == self.vstup else cv2.resize(vyrez, (self.vstup, self.vstup))
            self.net.setInput(cv2.dnn.blobFromImage(v, self.scale, (self.vstup, self.vstup), self.mean,
                                                    swapRB=self.rgb, crop=False))
            e = self.net.forward()
        e = np.asarray(e, np.float32).flatten()
        return e / (np.linalg.norm(e) + 1e-9)
