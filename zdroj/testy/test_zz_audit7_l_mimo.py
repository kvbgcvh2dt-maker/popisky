"""Audit 7 L: člověk mimo akci (hokejista na fotbale) nesmí „zastínit“ hráče akce, který se tváři podobá skoro stejně.
Přísnější práh pro lidi mimo akci platí i pro pořadí kandidátů – jinak program na fotbale navrhne hokejistu."""
import cv2
from conftest import N, DATA, osoba, akce
from popisky.zpracovani import Popisovac


def _vlevo(cil):
    img = cv2.imread(str(DATA / "two_people.jpg"))
    cv2.imwrite(str(cil), img[:, : img.shape[1] // 2])
    return cil


def test_hrac_akce_pred_podobnym_hokejistou():
    N.TVARE.mkdir(parents=True, exist_ok=True)
    f = _vlevo(N.MEZIPAMET / "vlevo.jpg")
    osoba("Jan Fotbalista", "Fotbal", f)            # podobnost s fotkou 0,73
    osoba("Petr Hokejista", "Hokej", DATA / "obama.jpg")   # podobnost 0,76 – ale je mimo akci
    a = akce("Fotbal", skupiny=["Fotbal"], popisek="%JMENA%", format_jmena="{jmeno}")
    p = Popisovac(a, hlaseni=lambda *_: None)
    img = cv2.imread(str(DATA / "obama2.jpg"))
    t = p.model.najdi(img)[0]
    k, uroven, sk = p.rozpoznej_tvar(t["emb"])
    p.zavri()
    assert k == "jan fotbalista" and uroven == "mozna", (k, uroven, sk)   # odstup 0,03 – jen návrh
