"""Audit A3 – rozpory plus/minus z Kontroly a „Kdo je to?“."""
import cv2
import numpy as np
from conftest import N, DATA, osoba, akce
from popisky import kontrola as K, uceni as U
from popisky.zpracovani import Popisovac
from popisky.databaze import nacti_naucene


def _kop(src, jm, jas):
    img = cv2.imread(str(src)); cv2.imwrite(str(N.VSTUP / jm), cv2.convertScaleAbs(img, alpha=1, beta=jas)); return N.VSTUP / jm


def _pop(a, *f):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return [p.zpracuj(x, znovu=True) for x in f]
    finally:
        p.zavri()


def _akce():
    return akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])


def test_omylem_to_neni_on_a_pak_oprava_zrusi_minus():
    """Fotograf omylem klikne „To není Obama“ a hned to opraví na Obamu: „není on“ nesmí zůstat."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    v, = _pop(_akce(), _kop(DATA / "obama2.jpg", "k1.jpg", 4))
    i = next(s["i"] for s in K.detail(v["id"])["subjekty"] if s["osoba"] == "Barack Obama")
    K.uloz(v["id"], [{"i": i, "co": "odebrat"}])
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Barack Obama"}])
    assert not (nacti_naucene().get("barack obama") or {}).get("minus"), \
        "Obama má tutéž tvář jako fotku tváře i jako „tohle není on“"


def test_kdo_je_to_dve_tvare_jedne_fotky_nedostanou_stejne_jmeno():
    """Shluk může obsahovat dvě tváře ze stejné fotky – pojmenování nesmí dát jedno jméno dvěma lidem na fotce."""
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a, b = cv2.imread(str(DATA / "obama.jpg")), cv2.imread(str(DATA / "obama2.jpg"))
    h = min(a.shape[0], b.shape[0])
    spoj = np.hstack([cv2.resize(a, (int(a.shape[1] * h / a.shape[0]), h)), cv2.resize(b, (int(b.shape[1] * h / b.shape[0]), h))])
    cv2.imwrite(str(N.VSTUP / "dva.jpg"), spoj)
    v = _pop(akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}"),
             N.VSTUP / "dva.jpg", _kop(DATA / "obama.jpg", "o3.jpg", 6))
    sh = U.nezname_shluky()
    assert sh, "žádný shluk"
    c = sh[0]
    zid = v[0]["id"]
    if sum(1 for z_, _i in c["clenove"] if z_ == zid) < 2:
        import pytest; pytest.skip("shluk tentokrát neobsahuje obě tváře z jedné fotky")
    U.pojmenuj(c["clenove"], "Barack Obama", nova=True, data={"skupina": "Politici"})
    z = K.nacti(zid)
    assert sum(1 for s in z["subjekty"] if s.get("osoba") == "barack obama") <= 1, \
        "stejné jméno dostaly dvě tváře na jedné fotce"
