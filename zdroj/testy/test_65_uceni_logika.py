"""Audit učení (2.5.3): pozadí není omyl, „To není X“ už X znovu nenavrhne, fotka tváře s víc obličeji
použije obličej té osoby (ne největší), naučená tvář se po smazání ze záznamu nepočítá."""
import cv2
from conftest import N, DATA, osoba, akce
from popisky import kontrola as K
from popisky.zpracovani import Popisovac, naucit
from popisky.databaze import nacti_naucene, Databaze
from popisky.tvare import TvarovyModel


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


def test_spravne_poznany_v_pozadi_neni_omyl():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg"); osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    v = _pop(_akce(), _kop(DATA / "two_people.jpg", "a.jpg", 3))[0]
    z = K.nacti(v["id"])
    for s in z["subjekty"]:
        if s.get("osoba") == "joe biden":
            s["hlavni"] = False                      # poznaný, ale v pozadí – do popisku se nepíše
    K._prepis_fotku(z, K.cesta_fotky(z)); K._uloz(z)
    naucit(hlaseni=lambda *_: None)
    g = nacti_naucene()
    assert not (g.get("joe biden") or {}).get("minus")
    assert len(g["barack obama"]["plus"]) == 1


def test_jmeno_smazane_v_pm_je_omyl():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg"); osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    v = _pop(_akce(), _kop(DATA / "two_people.jpg", "b.jpg", 5))[0]
    from popisky.metadata import ExifTool
    et = ExifTool()
    try:
        et.zapis(N.VSTUP / "b.jpg", popisek="Na snímku Barack Obama.", osoby=["Barack Obama"])
    finally:
        et.zavri()
    naucit(hlaseni=lambda *_: None)
    assert len(nacti_naucene()["joe biden"]["minus"]) == 1


def test_to_neni_on_uz_ho_znovu_nenavrhne():
    osoba("Barack Obama", "Politici", DATA / "biden.jpg")          # omylem Bidenova fotka u Obamy
    v1, = _pop(_akce(), _kop(DATA / "two_people.jpg", "c1.jpg", 3))
    i = next(s["i"] for s in K.detail(v1["id"])["subjekty"] if s["osoba"] == "Barack Obama")
    K.uloz(v1["id"], [{"i": i, "co": "odebrat"}])
    v2, = _pop(_akce(), _kop(DATA / "two_people.jpg", "c2.jpg", 7))  # další fotka série
    assert not any(s["osoba"] == "Barack Obama" or s["navrh"] == "Barack Obama" for s in K.detail(v2["id"])["subjekty"])


def test_fotka_tvare_s_vic_obliceji_pouzije_spravny_obliceji():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", DATA / "two_people.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg", DATA / "two_people.jpg")
    m = TvarovyModel(); ref, _ = Databaze().reference_embeddingy(m)
    tv = sorted(m.najdi(cv2.imread(str(DATA / "two_people.jpg"))), key=lambda t: t["box"][0])
    ob, bi = tv[0]["emb"], tv[1]["emb"]
    assert max(float(r @ bi) for r in ref["barack obama"]) < 0.5      # Bidenův obličej u Obamy není
    assert max(float(r @ ob) for r in ref["joe biden"]) < 0.5
    assert max(float(r @ ob) for r in ref["barack obama"]) > 0.95 and max(float(r @ bi) for r in ref["joe biden"]) > 0.95
