"""2.7.8: „Proč ho program nepozná?“ – rozbor učení u člověka na skutečných záznamech."""
import cv2
from conftest import N, DATA, osoba, akce
from popisky import kontrola as K, diagnoza_uceni as DU
from popisky.zpracovani import Popisovac


def _popis(a, *fotky):
    out = []
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    for i, src in enumerate(fotky):
        f = N.VSTUP / f"f{i}.jpg"; cv2.imwrite(str(f), cv2.imread(str(src)))
        out.append(p.zpracuj(f, znovu=True)["id"])
    p.zavri()
    return out


def test_rozbor_neznameho_a_mimo_akci():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    (N.TVARE / "Divadlo" / "Joe Biden").mkdir(parents=True)          # bez fotky tváře
    a = akce("Divadlo", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Divadlo"])
    zid, = _popis(a, DATA / "two_people.jpg")
    z = K.nacti(zid)
    r0 = DU.rozbor("Joe Biden")
    assert r0["fotky_tvare"] == 0 and r0["rady"]                       # nemá fotku tváře
    # Obama je mimo skupiny akce (Politici na Divadle) – rozbor to musí říct
    r = DU.rozbor("Barack Obama")
    assert r["celkem"] >= 1, r
    # ruční přiřazení Bidena → naučí se (fotka tváře přibude), rozbor to započítá
    i = max((i for i, s in enumerate(z["subjekty"]) if s.get("tvar") and s.get("hlavni") and s.get("osoba") != "barack obama"),
            key=lambda i: z["subjekty"][i]["b"][2])
    K.uloz(zid, [{"i": i, "co": "osoba", "jmeno": "Joe Biden"}])
    r2 = DU.rozbor("Joe Biden")
    assert r2["prirazeni"] == 1 and r2["fotky_tvare"] == 1 and r2["z_kontroly"] == 1, r2
    # jediná jeho tvář pochází z téže fotky – nepočítá se „sám se sebou“
    assert r2["vysledky"].get("pozna", 0) == 0, r2
