"""Čísla dresů, barvy týmů a kombinace s tváří.
Apple Vision tady (Linux) není, proto ho nahrazuje věrná napodobenina se stejným API jako pyobjc."""
import shutil
import types
import cv2, numpy as np, pytest
from conftest import N, DATA, osoba, akce, do_vstupu, meta
from popisky import dresy
from popisky.zpracovani import Popisovac


# ------------------------------------------------------------ napodobenina Apple Vision (pyobjc API)
class _R:
    def __init__(self, x, y, w, h):
        self.origin = types.SimpleNamespace(x=x, y=y); self.size = types.SimpleNamespace(width=w, height=h)

class _Kand:
    def __init__(self, s, c): self._s, self._c = s, c
    def string(self): return self._s
    def confidence(self): return self._c

class _Obs:
    def __init__(self, bb, kand=()): self._bb, self._k = bb, kand
    def boundingBox(self): return self._bb
    def topCandidates_(self, n): return [_Kand(s, c) for s, c in self._k[:n]]

SCENAR = {"postavy": [], "texty": []}

class _Req:
    @classmethod
    def alloc(cls): return cls()
    def init(self): self._res = []; return self
    def results(self): return self._res
    def setUpperBodyOnly_(self, v): pass
    def setRecognitionLevel_(self, v): self.level = v
    def setUsesLanguageCorrection_(self, v): self.lc = v
    def setMinimumTextHeight_(self, v): pass

class _Human(_Req): pass
class _Text(_Req): pass

class _Handler:
    @classmethod
    def alloc(cls): return cls()
    def initWithData_options_(self, data, opts): assert opts == {}; return self
    def performRequests_error_(self, reqs, err):
        for r in reqs:
            if isinstance(r, _Human):
                r._res = [_Obs(_R(*b)) for b in SCENAR["postavy"]]
            else:
                r._res = [_Obs(_R(0.3, 0.5, 0.4, h), k) for k, h in SCENAR["texty"]]
        return (True, None)

FakeVision = types.SimpleNamespace(VNImageRequestHandler=_Handler, VNDetectHumanRectanglesRequest=_Human,
                                   VNRecognizeTextRequest=_Text)
FakeNSData = types.SimpleNamespace(dataWithBytes_length_=lambda b, n: b)


@pytest.fixture
def vision(monkeypatch):
    monkeypatch.setattr(dresy, "DOSTUPNE", True)
    monkeypatch.setattr(dresy, "Vision", FakeVision, raising=False)
    monkeypatch.setattr(dresy, "NSData", FakeNSData, raising=False)
    SCENAR.update(postavy=[], texty=[])
    return SCENAR


# ------------------------------------------------------------ OCR a souřadnice
def test_souradnice_vision_na_pixely(vision):
    # Vision má počátek vlevo dole – postava v horní polovině snímku
    vision["postavy"] = [(0.25, 0.5, 0.5, 0.5)]
    img = np.zeros((1000, 2000, 3), np.uint8)
    (x, y, w, h), = dresy.najdi_postavy(img)
    assert (round(x), round(y), round(w), round(h)) == (500, 0, 1000, 500)


@pytest.mark.parametrize("texty,ocekavano", [
    ([([("17", 0.9)], 0.3)], "17"),                         # čisté číslo
    ([([("#9", 0.8)], 0.3)], "9"),
    ([([("NOVÁK 17", 0.9)], 0.1), ([("23", 0.9)], 0.35)], "23"),  # velké číslo na zádech vyhraje
    ([([("07", 0.9)], 0.3)], "7"),                          # nula na začátku
    ([([("17", 0.2)], 0.3)], None),                         # nízká jistota -> nic
    ([([("2024", 0.9)], 0.3)], None),                       # čtyřciferné číslo není dres
    ([([("Tipsport", 0.95)], 0.2)], None),
])
def test_cteni_cisel(vision, texty, ocekavano):
    vision["texty"] = texty
    r = dresy.precti_cisla(np.zeros((300, 200, 3), np.uint8), 0.45)
    assert (r[0][0] if r else None) == ocekavano


# ------------------------------------------------------------ barvy dresů
def dres(barva_bgr, pozadi=(235, 235, 235)):
    img = np.full((600, 400, 3), pozadi, np.uint8)
    cv2.rectangle(img, (110, 120), (290, 360), barva_bgr, -1)   # trup
    cv2.putText(img, "17", (150, 300), cv2.FONT_HERSHEY_SIMPLEX, 3, (255, 255, 255), 8)
    return img

@pytest.mark.parametrize("bgr,cekam", [((240, 240, 240), "Bílí"), ((80, 30, 15), "Modří"), ((35, 25, 200), "Červení")])
def test_barva_dresu_a_tym(bgr, cekam):
    tymy = [("Bílí", dresy.barva_na_rgb("bílá")), ("Modří", dresy.barva_na_rgb("tmavě modrá")),
            ("Červení", dresy.barva_na_rgb("červená"))]
    rgb = dresy.barva_dresu(dres(bgr), (100, 50, 200, 500))
    assert dresy.urci_tym(rgb, tymy) == cekam


def test_barvy_hex_a_nazvy():
    assert dresy.barva_na_rgb("#1446B4") == (20, 70, 180)
    assert dresy.barva_na_rgb("Tmavě modrá") == dresy.barva_na_rgb("tmave modra")
    assert dresy.barva_na_rgb("duhová") is None


# ------------------------------------------------------------ celý průchod snímkem
def soupiska(klub, *radky):
    (N.SOUPISKY / f"{klub}.csv").write_text("cislo;jmeno\n" + "".join(f"{c};{j}\n" for c, j in radky), encoding="utf-8")


@pytest.fixture
def zapas(vision):
    soupiska("HC Bílí", ("17", "Jan Novák"), ("9", "Tomáš Dvořák"))
    soupiska("HC Modří", ("17", "Petr Svoboda"), ("22", "Karel Malý"))
    return akce(popisek="Zápas. [[Na snímku %JMENA%.]]", format_jmena="{jmeno} ({klub}, č. {cislo})",
                skupiny=["Hokej"], tymy=[("HC Bílí", "bílá"), ("HC Modří", "tmavě modrá")], prepsat_popisek=True)


def fotka_hrace(bgr, nazev):
    img = np.full((1200, 1800, 3), (200, 200, 200), np.uint8)
    cv2.rectangle(img, (700, 300), (1100, 900), bgr, -1)
    p = N.VSTUP / nazev; cv2.imwrite(str(p), img); return p


def zpracuj(a, f):
    p = Popisovac(a, hlaseni=lambda *_: None)
    try:
        return p.zpracuj(f, znovu=True)
    finally:
        p.zavri()


def test_cislo_jen_v_jednom_tymu(zapas, vision):
    vision["postavy"] = [(0.3, 0.2, 0.3, 0.6)]
    vision["texty"] = [([("22", 0.9)], 0.3)]
    v = zpracuj(zapas, fotka_hrace((240, 240, 240), "a.jpg"))   # barva je jedno, 22 má jen jeden tým
    assert v["jmena"] == ["Karel Malý"] and v["typy"] == ["cislo"] and not v["kontrola"]
    assert v["popisek"] == "Zápas. Na snímku Karel Malý (HC Modří, č. 22)."


def test_stejne_cislo_rozhodne_barva(zapas, vision):
    vision["postavy"] = [(0.38, 0.25, 0.23, 0.5)]
    vision["texty"] = [([("17", 0.9)], 0.3)]
    assert zpracuj(zapas, fotka_hrace((240, 240, 240), "b.jpg"))["jmena"] == ["Jan Novák"]
    assert zpracuj(zapas, fotka_hrace((80, 30, 15), "c.jpg"))["jmena"] == ["Petr Svoboda"]
    v = zpracuj(zapas, fotka_hrace((20, 180, 20), "d.jpg"))     # zelený dres – nejasné
    assert v["jmena"] == [] and "oba týmy" in v["kontrola"][0]
    assert "KONTROLA" in meta(N.HOTOVO / "test" / "d.jpg")["klicova_slova"]


def test_cislo_neni_na_soupisce(zapas, vision):
    vision["postavy"] = [(0.3, 0.2, 0.3, 0.6)]
    vision["texty"] = [([("88", 0.9)], 0.3)]
    v = zpracuj(zapas, fotka_hrace((240, 240, 240), "e.jpg"))
    assert v["jmena"] == [] and "88" in v["kontrola"][0]


def test_tvar_ma_prednost_a_rozpor_jde_ke_kontrole(zapas, vision):
    # Obama je „hráč“ Jan Novák (tvář), ale na dresu čteme 22 = Karel Malý
    osoba("Jan Novák", "Hokej", DATA / "obama.jpg")
    f, = do_vstupu(DATA / "obama2.jpg")
    img = cv2.imread(str(f)); H, W = img.shape[:2]
    vision["postavy"] = [(0.0, 0.0, 1.0, 1.0)]          # celá fotka je jedna postava
    vision["texty"] = [([("22", 0.9)], 0.3)]
    v = zpracuj(zapas, f)
    assert v["jmena"] == ["Jan Novák"] and v["typy"] == ["tvar"]
    assert "Karel Malý" in v["kontrola"][0]
    vision["texty"] = [([("17", 0.9)], 0.3)]             # číslo souhlasí -> bez kontroly
    shutil.rmtree(N.MEZIPAMET / "dresy_fotek")           # jiné číslo na téže fotce: zapomenout, co se z ní přečetlo
    v = zpracuj(zapas, f)
    assert v["jmena"] == ["Jan Novák"] and not v["kontrola"]


def test_bez_vision_jen_tvare(zapas, monkeypatch):
    monkeypatch.setattr(dresy, "DOSTUPNE", False)
    zpravy = []
    p = Popisovac(zapas, hlaseni=zpravy.append); p.zavri()
    assert any("Rozpoznávám jen tváře" in z for z in zpravy)


def test_chybejici_soupiska_hlasi(vision):
    zpravy = []
    a = akce(popisek="%JMENA%", tymy=[("Neexistující FC", "bílá"), ("X", "duhová")])
    soupiska("X", ("1", "A"))
    Popisovac(a, hlaseni=zpravy.append).zavri()
    assert any("Neexistující FC" in z for z in zpravy) and any("duhová" in z for z in zpravy)
