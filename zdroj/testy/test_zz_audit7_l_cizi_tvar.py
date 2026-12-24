"""Audit 7 L: popisek v PM jmenuje člověka, který na fotce není (trenér, autor citace, „po zápase s X“),
a na fotce je jedna neznámá tvář. Učení ji přiřadilo podle pořadí a naučilo se cizí obličej jako X
(Kontrola to u jasně nepodobné tváře nedovolí – učení z PM ano)."""
import cv2
from conftest import N, DATA, osoba, akce
from popisky.databaze import vyrezy_osoby
from popisky.metadata import ExifTool
from popisky.zpracovani import Popisovac, naucit


def _vlevo(cil):
    img = cv2.imread(str(DATA / "two_people.jpg"))
    cv2.imwrite(str(cil), img[:, : img.shape[1] // 2])
    return cil


def _popis_s_popiskem(text, src_img):
    a = akce("Zápas", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Fotbal"])
    f = N.VSTUP / "a.jpg"
    cv2.imwrite(str(f), src_img)
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        p.zpracuj(f, znovu=True)
    finally:
        p.zavri()
    et = ExifTool()
    try:
        et.zapis(f, popisek=text)
    finally:
        et.zavri()
    return naucit(hlaseni=lambda *_: None)


def test_uceni_z_pm_nenauci_jasne_cizi_tvar():
    N.MEZIPAMET.mkdir(parents=True, exist_ok=True)
    osoba("Barack Obama", "Fotbal", DATA / "obama.jpg", DATA / "obama_small.jpg", _vlevo(N.MEZIPAMET / "v.jpg"))
    img = cv2.resize(cv2.imread(str(DATA / "alex-lacamoire.png")), None, fx=2, fy=2)
    _popis_s_popiskem("Na snímku Barack Obama.", img)
    assert not vyrezy_osoby("barack obama", "plus"), "učení z PM naučilo cizí tvář jako Obamu"


def test_uceni_z_pm_nauci_podobnou_tvar():
    """Kontrola opačného případu: tvář podobná (program si nebyl jistý) se z opravy v PM naučí."""
    N.MEZIPAMET.mkdir(parents=True, exist_ok=True)
    osoba("Barack Obama", "Fotbal", DATA / "obama.jpg", DATA / "obama_small.jpg", _vlevo(N.MEZIPAMET / "v.jpg"))
    N.nastav_hodnotu("JISTA_SHODA", "0.95")            # program ho nepozná sám (0,76 = jen návrh)
    N.nastav_hodnotu("MOZNA_SHODA", "0.9")
    _popis_s_popiskem("Na snímku Barack Obama.", cv2.imread(str(DATA / "obama2.jpg")))
    assert vyrezy_osoby("barack obama", "plus")
