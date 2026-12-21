"""Audit A2 – načtené (nanečisto) fotky, klíčová slova, ignorovat vše, nová osoba se stejným jménem."""
import cv2
import pytest
from conftest import N, DATA, osoba, akce, meta
from popisky import kontrola as K, sprava as S
from popisky.zpracovani import Popisovac


def _kop(src, jm, jas):
    img = cv2.imread(str(src)); cv2.imwrite(str(N.VSTUP / jm), cv2.convertScaleAbs(img, alpha=1, beta=jas)); return N.VSTUP / jm


def _pop(a, *f, nanecisto=False, znovu=True):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return [p.zpracuj(x, znovu=znovu, nanecisto=nanecisto) for x in f]
    finally:
        p.zavri()


def _akce(**kw):
    kw.setdefault("popisek", "[[Na snímku %JMENA%.]]")
    return akce("Senát", format_jmena="{jmeno}", skupiny=["Politici"], **kw)


def _neznamy(zid):
    return next(s["i"] for s in K.detail(zid)["subjekty"] if s["hlavni"] and not s["osoba"])


def test_nanecisto_kontrola_pak_popsat():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = _akce(klicova_slova=["politika"])
    f = _kop(DATA / "two_people.jpg", "a.jpg", 3)
    v, = _pop(a, f, nanecisto=True, znovu=False)
    assert meta(f)["osoby"] == []
    d = K.uloz(v["id"], [{"i": _neznamy(v["id"]), "co": "nova", "jmeno": "Joe Biden", "data": {"skupina": "Politici"}}])
    assert meta(f)["osoby"] == [] and d["nanecisto"]                 # do fotky zatím nic
    K.uloz_slova(v["id"], [x for x in d["slova"] if x != "politika"] + ["extra"])
    i_ob = next(s["i"] for s in K.detail(v["id"])["subjekty"] if s["osoba"] == "Barack Obama")
    K.uloz(v["id"], [{"i": i_ob, "co": "ignorovat"}])
    assert K.detail(v["id"])["slova"] == ["Joe Biden", "extra"]
    _pop(a, f, znovu=False)                                          # „Popsat fotky“
    m = meta(f)
    assert m["osoby"] == ["Joe Biden"] and m["popisek"] == "Na snímku Joe Biden."
    assert sorted(m["klicova_slova"]) == ["Joe Biden", "extra"]


def test_nanecisto_bez_rucniho_zasahu_ale_s_upravou_slov_nacist_znovu():
    """Fotograf u načtené fotky upravil jen klíčová slova a pak klikl znovu na „Načíst fotky“."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = _akce(klicova_slova=["politika"])
    f = _kop(DATA / "two_people.jpg", "b.jpg", 5)
    v, = _pop(a, f, nanecisto=True, znovu=False)
    K.uloz_slova(v["id"], ["Barack Obama", "extra"])
    _pop(a, f, nanecisto=True, znovu=False)
    assert K.detail(v["id"])["slova"] == ["Barack Obama", "extra"]


def test_ignorovat_vse_a_klicova_slova():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    f = _kop(DATA / "two_people.jpg", "c.jpg", 3)
    v, = _pop(_akce(klicova_slova=["politika"]), f)
    K.hotovo_zbytek_ignorovat(v["id"], vse=True)
    m = meta(f)
    assert m["osoby"] == [] and m["klicova_slova"] == ["politika"]
    assert m["popisek"] == "" or "Obama" not in m["popisek"]


def test_nova_osoba_stejne_jmeno_nezalozi_dvojnika():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    S.uloz_osobu(None, {"jmeno": "Joe Biden", "skupina": "Politici"})
    v, = _pop(_akce(), _kop(DATA / "two_people.jpg", "d.jpg", 3))
    with pytest.raises(K.ChybaKontroly):
        K.uloz(v["id"], [{"i": _neznamy(v["id"]), "co": "nova", "jmeno": "joe  BIDEN", "data": {}}])
    assert len([o for o in S.prehled()["osoby"] if o["jmeno"].lower().replace(" ", "") == "joebiden"]) == 1


def test_potvrdit_dvakrat_nepridava_duplicitni_reference():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    S.uloz_osobu(None, {"jmeno": "Joe Biden", "skupina": "Politici"})
    v, = _pop(_akce(), _kop(DATA / "two_people.jpg", "e.jpg", 3))
    i = _neznamy(v["id"])
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Joe Biden"}])
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Joe Biden"}])      # dvojklik / znovu potvrzeno
    d = S._slozka_osoby("Joe Biden")
    assert len([p for p in d.iterdir() if p.name.startswith("kontrola-")]) == 1
