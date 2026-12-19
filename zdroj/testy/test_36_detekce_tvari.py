"""1.8.2: detekce tváří ve více měřítkách – obličej přes celý snímek (dlouhý objektiv) se najde,
překrývající se nálezy (ucho vedle obličeje) se sloučí, nesmyslné tvary se vyřadí."""
import cv2
import numpy as np
import pytest
from conftest import DATA
from popisky.tvare import TvarovyModel


@pytest.fixture(scope="module")
def model():
    return TvarovyModel()


@pytest.mark.parametrize("podil", [0.5, 0.7, 0.9])
def test_obricej_pres_cely_snimek(model, podil):
    img = cv2.imread(str(DATA / "biden.jpg"))
    x, y, w, h = [int(v) for v in model.najdi(img)[0]["box"]]
    vh = int(h / podil); vw = int(vh * 1.5); cx, cy = x + w // 2, y + h // 2
    kus = img[max(0, cy - vh // 2):cy + vh // 2, max(0, cx - vw // 2):cx + vw // 2]
    velky = cv2.resize(kus, (6048, 4032), interpolation=cv2.INTER_CUBIC)       # jako 24 Mpx z Nikonu
    assert len(model.najdi(velky)) == 1


def test_bezne_fotky_beze_zmeny(model):
    assert len(model.najdi(cv2.imread(str(DATA / "two_people.jpg")))) == 2
    assert len(model.najdi(cv2.imread(str(DATA / "obama_small.jpg")))) == 1


def _f(x, y, w, h, s, oci=0.35, nos=0.55, usta=0.75):
    return np.array([x, y, w, h, x + .3 * w, y + oci * h, x + .7 * w, y + oci * h, x + .5 * w, y + nos * h,
                     x + .35 * w, y + usta * h, x + .65 * w, y + usta * h, s], np.float32)


def test_slouceni_ucha_a_dvou_hracu_vedle_sebe():
    obl, ucho = _f(1000, 500, 360, 430, 0.93), _f(850, 420, 220, 320, 0.78)
    assert len(TvarovyModel._sluc([obl, ucho], 0.7)) == 1                  # ucho u obličeje zmizí
    a, b = _f(100, 100, 200, 240, 0.9), _f(320, 110, 190, 230, 0.88)
    assert len(TvarovyModel._sluc([a, b], 0.7)) == 2                       # dva hráči vedle sebe zůstanou


def test_nesmyslny_tvar_se_vyradi():
    assert TvarovyModel._rozumna(_f(0, 0, 200, 240, .9))
    assert not TvarovyModel._rozumna(_f(0, 0, 200, 240, .9, oci=0.6, nos=0.55, usta=0.62))   # oči na puse
    assert not TvarovyModel._rozumna(_f(0, 0, 600, 100, .9))                                   # placka


def test_diagnostika(model):
    d = model.diagnostika(cv2.imread(str(DATA / "two_people.jpg")))
    assert len(d["vybrane"]) == 2 and d["kandidati"] and all("tvar_ok" in k for k in d["kandidati"])
