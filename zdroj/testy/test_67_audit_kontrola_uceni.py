"""Audit A2 – učení z Kontroly: oprava vlastního omylu nesmí nechat cizí tvář / omyl u správného člověka."""
import cv2
import numpy as np
from conftest import N, DATA, osoba, akce
from popisky import kontrola as K, sprava as S
from popisky.zpracovani import Popisovac, naucit
from popisky.databaze import nacti_naucene, Databaze
from popisky.tvare import TvarovyModel


def _kop(src, jm, jas):
    img = cv2.imread(str(src)); cv2.imwrite(str(N.VSTUP / jm), cv2.convertScaleAbs(img, alpha=1, beta=jas)); return N.VSTUP / jm


def _pop(a, *f, nanecisto=False):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return [p.zpracuj(x, znovu=True, nanecisto=nanecisto) for x in f]
    finally:
        p.zavri()


def _akce(**kw):
    kw.setdefault("popisek", "[[Na snímku %JMENA%.]]")
    return akce("Senát", format_jmena="{jmeno}", skupiny=["Politici"], **kw)


def _kontrola_soubory(jmeno):
    d = S._slozka_osoby(jmeno)
    return sorted(p.name for p in d.iterdir() if p.name.startswith("kontrola-")) if d else []


def _neznamy(zid):
    return next(s["i"] for s in K.detail(zid)["subjekty"] if s["hlavni"] and not s["osoba"])


def test_zmena_urceni_neprenese_cizi_tvar():
    """Fotograf určí Bidena omylem jako Harrisovou, hned to opraví na Bidena. U Harrisové nesmí zůstat Bidenova tvář."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    S.uloz_osobu(None, {"jmeno": "Kamala Harris", "skupina": "Politici"})
    S.uloz_osobu(None, {"jmeno": "Joe Biden", "skupina": "Politici"})
    v, = _pop(_akce(), _kop(DATA / "two_people.jpg", "a.jpg", 3))
    i = _neznamy(v["id"])
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Kamala Harris"}])
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Joe Biden"}])
    assert _kontrola_soubory("Kamala Harris") == []            # teď: kontrola-xxxx-1.jpg (Bidenova tvář) zůstane


def test_neni_to_x_po_rucnim_urceni_odebere_referenci():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    S.uloz_osobu(None, {"jmeno": "Kamala Harris", "skupina": "Politici"})
    v, = _pop(_akce(), _kop(DATA / "two_people.jpg", "b.jpg", 5))
    i = _neznamy(v["id"])
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Kamala Harris"}])
    K.uloz(v["id"], [{"i": i, "co": "odebrat"}])                # „Není to Kamala Harris“
    assert _kontrola_soubory("Kamala Harris") == []
    # a hlavně: plus i minus u stejné osoby se stejnou tváří = rozporné učení
    assert not nacti_naucene().get("kamala harris", {}).get("minus") or _kontrola_soubory("Kamala Harris") == []


def test_omylem_neni_to_pak_zpet_neucini_omyl_u_spravneho():
    """Obama správně poznán -> fotograf omylem „Není to Obama“ -> hned ho určí zpět jako Obamu.
    Zapamatovaný omyl (minus) s Obamovou tváří u Obamy zůstat nesmí."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    v, = _pop(_akce(), _kop(DATA / "obama2.jpg", "c.jpg", 3))
    i = next(s["i"] for s in K.detail(v["id"])["subjekty"] if s["osoba"] == "Barack Obama")
    K.uloz(v["id"], [{"i": i, "co": "odebrat"}])
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Barack Obama"}])
    assert not nacti_naucene().get("barack obama", {}).get("minus")


def test_omylem_neni_to_pak_zpet_dalsi_fotka_pozna():
    """Praktický dopad předchozího: další snímek série – pozná Obamu jistě?"""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    v, = _pop(_akce(), _kop(DATA / "obama2.jpg", "c.jpg", 3))
    i = next(s["i"] for s in K.detail(v["id"])["subjekty"] if s["osoba"] == "Barack Obama")
    K.uloz(v["id"], [{"i": i, "co": "odebrat"}])
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Barack Obama"}])
    v2, = _pop(_akce(), _kop(DATA / "obama2.jpg", "c2.jpg", 9))
    assert v2["jmena"] == ["Barack Obama"] and not v2["kontrola"]


def test_naucit_bez_jmen_v_popisku_neni_omyl():
    """Fotka má vlastní popisek z Photo Mechanicu bez jmen (akce ho nepřepisuje) – jména jsou jen v Persons shown.
    Fotograf v Kontrole určí Bidena. Učení nesmí Obamovi ani Bidenovi zapsat omyl."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    S.uloz_osobu(None, {"jmeno": "Joe Biden", "skupina": "Politici"})
    f = _kop(DATA / "two_people.jpg", "d.jpg", 4)
    from popisky.metadata import ExifTool
    et = ExifTool()
    try:
        et.zapis(f, popisek="Jednání Senátu ve Washingtonu.")
    finally:
        et.zavri()
    v, = _pop(_akce(prepsat_popisek=False), f)
    K.uloz(v["id"], [{"i": _neznamy(v["id"]), "co": "osoba", "jmeno": "Joe Biden"}])
    naucit(hlaseni=lambda *_: None)
    g = nacti_naucene()
    assert not g.get("barack obama", {}).get("minus")
    assert not g.get("joe biden", {}).get("minus")


def test_naucit_bez_jmen_v_popisku_dalsi_snimek_serie():
    """Praktický dopad: po učení program Obamu na dalším snímku série nepozná."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    f = _kop(DATA / "two_people.jpg", "d.jpg", 4)
    from popisky.metadata import ExifTool
    et = ExifTool()
    try:
        et.zapis(f, popisek="Jednání Senátu ve Washingtonu.")
    finally:
        et.zavri()
    a = _akce(prepsat_popisek=False)
    v, = _pop(a, f)
    assert v["jmena"] == ["Barack Obama"]
    naucit(hlaseni=lambda *_: None)
    v2, = _pop(a, _kop(DATA / "two_people.jpg", "d2.jpg", 8))
    assert v2["jmena"] == ["Barack Obama"]


def test_naucit_jmeno_v_jinem_jazyce_neni_omyl():
    """Popisek akce v angličtině, osoba má anglickou podobu jména (Zelenskyj -> Zelensky). Učení nesmí zapsat omyl."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    S.uloz_osobu("Barack Obama", {"jmeno": "Barack Obama", "skupina": "Politici", "jmena": {"en": "Barack H. Obama"}})
    a = akce("Senát", popisek="[[Pictured %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"], jazyk="en")
    v, = _pop(a, _kop(DATA / "obama2.jpg", "e.jpg", 4))
    assert "Barack H. Obama" in v["popisek"]
    naucit(hlaseni=lambda *_: None)
    assert not nacti_naucene().get("barack obama", {}).get("minus")
