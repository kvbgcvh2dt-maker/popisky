"""Audit 7 L (end-to-end): „Kdo je to?“ – neznámá tvář na dvou fotkách z fotbalu se seskupí, po pojmenování
dostanou obě fotky jméno, uloží se fotky tváře a další fotku program pozná bez restartu. Vrácení („Není to on“
u ručního určení) fotku tváře zase odebere."""
import cv2
from conftest import N, DATA, osoba, akce
from popisky import kontrola as K, uceni as U
from popisky.databaze import Databaze
from popisky.zpracovani import Popisovac


def test_kdo_je_to_pojmenuj_a_hned_pozna():
    osoba("Joe Biden", "Fotbal", DATA / "biden.jpg")
    a = akce("Zápas", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Fotbal"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    ids = []
    for i, src in enumerate((DATA / "obama.jpg", DATA / "obama2.jpg")):
        f = N.VSTUP / f"f{i}.jpg"
        cv2.imwrite(str(f), cv2.imread(str(src)))
        ids.append(p.zpracuj(f, znovu=True)["id"])
    p.zavri()
    sh = U.nezname_shluky()
    assert len(sh) == 1 and sh[0]["fotek"] == 2, sh
    r = U.pojmenuj(sh[0]["clenove"], "Barack Obama", nova=True, data={})
    assert r == {"hotovo": 2, "chyb": 0}
    assert K.pockej_na_zapis(60)
    o = Databaze().osoba("Barack Obama")
    assert o and o.skupina == "Fotbal" and len([f for f in o.reference if f.name.startswith("kontrola-")]) == 2
    for zid in ids:
        assert "Barack Obama" in K.detail(zid)["osoby"]
    assert not U.nezname_shluky()
    # další fotka: pozná ho hned (nová galerie bez restartu)
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    f = N.VSTUP / "f9.jpg"
    cv2.imwrite(str(f), cv2.imread(str(DATA / "two_people.jpg")))
    v = p.zpracuj(f, znovu=True)
    p.zavri()
    assert "Barack Obama" in v["jmena"], v
    # vrácení: „Není to on“ u ručního určení odebere fotku tváře z Kontroly
    z = K.nacti(ids[1])
    i = next(i for i, s in enumerate(z["subjekty"]) if s.get("osoba") == "barack obama")
    K.uloz(ids[1], [{"i": i, "co": "odebrat"}])
    assert K.pockej_na_zapis(60)
    o = Databaze().osoba("Barack Obama")
    assert len([f for f in o.reference if f.name.startswith("kontrola-")]) == 1
