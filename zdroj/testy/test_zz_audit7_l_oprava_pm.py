"""Audit 7 L: fotograf v Kontrole omylem určil tvář jako X (k X se uložila fotka tváře z Kontroly) a potom
v Photo Mechanicu jméno opravil na Y. Učení se naučilo Y, ale cizí fotka tváře zůstala u X – „magnet“,
který X dál přiřazoval tvářím podobným Y."""
import shutil

import cv2
from conftest import N, DATA, osoba, akce
from popisky import kontrola as K
from popisky.databaze import Databaze, vyrezy_osoby
from popisky.metadata import ExifTool
from popisky.zpracovani import Popisovac, naucit


def test_oprava_v_pm_odebere_fotku_tvare_z_kontroly():
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    img = cv2.imread(str(DATA / "alex-lacamoire.png"))
    f = N.VSTUP / "a.jpg"
    cv2.imwrite(str(f), cv2.resize(img, None, fx=2, fy=2))
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = p.zpracuj(f, znovu=True)
    finally:
        p.zavri()
    i = next(i for i, s in enumerate(K.nacti(v["id"])["subjekty"]) if s.get("tvar"))
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Joe Biden"}])          # omyl
    assert K.pockej_na_zapis(60)
    assert any(r.name.startswith("kontrola-") for r in Databaze().osoba("Joe Biden").reference)
    osoba("Alex Lacamoire", "Politici", DATA / "alex-lacamoire.png")
    et = ExifTool()
    try:
        et.zapis(f, popisek="Na snímku Alex Lacamoire.", osoby=["Alex Lacamoire"])
    finally:
        et.zavri()
    naucit(hlaseni=lambda *_: None)
    ref = [r.name for r in Databaze().osoba("Joe Biden").reference if r.name.startswith("kontrola-")]
    assert not ref, "cizí fotka tváře z Kontroly zůstala u Bidena: %r" % ref
    assert vyrezy_osoby("alex lacamoire", "plus"), "oprava v PM se nenaučila"
