"""2.7.3 – číslo dresu u padajícího / ležícího hráče (šikmo): když rovně nic, čte se i natočený výřez.
Přečtené číslo, které nikdo na soupisce nemá, je vidět i u nejisté shody tváře."""
import numpy as np
from popisky import dresy


def test_natoceny_vyrez_najde_cislo(monkeypatch):
    volani = []

    def falesne(vyrez, min_jistota=0.45):
        volani.append(vyrez.shape)
        # rovně nic, natočené o 35° (větší plátno) „39“
        return {"cisla": [("39", 0.9)], "slova": [], "texty": ["39 (0.90)"]} if len(volani) == 3 \
            else {"cisla": [], "slova": [], "texty": []}
    monkeypatch.setattr(dresy, "DOSTUPNE", True)
    monkeypatch.setattr(dresy, "precti_dres", falesne)
    r = dresy.precti_dres_natocene(np.zeros((200, 100, 3), np.uint8))
    assert r["cisla"] == [("39", 0.9)] and len(volani) == 3
    assert volani[1][0] > 200 and volani[1][1] > 100                 # natočený výřez se neusekl
    # když rovně číslo je, natáčet se nemusí
    volani.clear()
    monkeypatch.setattr(dresy, "precti_dres", lambda v, j=0.45: volani.append(1) or {"cisla": [("7", .9)], "slova": [], "texty": []})
    assert dresy.precti_dres_natocene(np.zeros((50, 50, 3), np.uint8))["cisla"] and len(volani) == 1


def test_otoc_zachova_obsah():
    v = np.zeros((100, 40, 3), np.uint8); v[40:60, 10:30] = 255
    o = dresy.otoc(v, 90)
    assert o.shape[:2] == (40, 100) and o.sum() == v.sum()


def _p(tymy=(("HC Testovaci", "modrá"),)):
    from conftest import akce
    from popisky.zpracovani import Popisovac
    a = akce("Hokej", tymy=list(tymy), popisek="Zápas. %JMENA%", format_jmena="{jmeno}")
    return Popisovac(a)


def test_cislo_vedle_tvare_lezici_hrac(monkeypatch):
    """Ležící hráč: číslo není pod hlavou, ale vedle ní – program ho najde a navrhne hráče ke Kontrole."""
    import cv2
    from conftest import N, DATA
    (N.SOUPISKY / "HC Testovaci.csv").write_text("cislo;jmeno\n39;Jakub Testovaci\n", encoding="utf-8")
    p = _p()
    monkeypatch.setattr(dresy, "DOSTUPNE", True)
    monkeypatch.setattr(dresy, "_najdi_postavy", lambda i, m=1600: [])
    img = cv2.imread(str(DATA / "biden.jpg"))
    volani = []

    def ocr(v, j=0.45):
        volani.append(v.shape)
        # pod tváří (první 3 čtení: rovně + 2 natočení) nic, v okolí tváře „39“
        return {"cisla": [("39", 0.9)] if len(volani) > 3 else [], "slova": [], "texty": []}
    monkeypatch.setattr(dresy, "_precti_vse", ocr)
    s = [x for x in p.analyzuj(img) if x["tvar"] is not None]
    assert s[0]["navrh"] == "jakub testovaci" and "39" in s[0]["problem"] and not s[0]["osoba"]
    assert s[0]["cislo"] == "39"
    p.zavri()


def test_cislo_vedle_tvare_necte_kdyz_je_vedle_jina_tvar(monkeypatch):
    import cv2
    from conftest import N, DATA
    (N.SOUPISKY / "HC Testovaci.csv").write_text("cislo;jmeno\n39;Jakub Testovaci\n", encoding="utf-8")
    p = _p()
    monkeypatch.setattr(dresy, "DOSTUPNE", True)
    monkeypatch.setattr(dresy, "_najdi_postavy", lambda i, m=1600: [])
    img = cv2.imread(str(DATA / "two_people.jpg"))
    # dvě tváře blízko sebe: okolí jedné obsahuje druhou → číslo by mohlo patřit sousedovi
    sub = p._okoli_tvare((100, 100, 50, 50), [(230, 110, 50, 50)], 2000, 2000)
    assert sub is None and p._okoli_tvare((100, 100, 50, 50), [(900, 110, 50, 50)], 2000, 2000)
    p.zavri()


def test_lezici_postava_dostane_tvar_na_boku(monkeypatch):
    """Postava na šířku (hráč leží): tvář uprostřed výšky postavy k ní patří (u stojící jen v horní části)."""
    import cv2
    from conftest import DATA
    from popisky.tvare import TvarovyModel
    img = cv2.imread(str(DATA / "biden.jpg"))
    fx, fy, fw, fh = TvarovyModel().najdi(img)[0]["box"]
    cy = fy + fh / 2
    vys = fh * 1.6                                         # tvář na 60 % výšky široké postavy
    box = (max(0, fx - 2 * fw), cy - 0.6 * vys, 3.5 * fw, vys)
    from conftest import N
    (N.SOUPISKY / "HC Testovaci.csv").write_text("cislo;jmeno\n39;Jakub Testovaci\n", encoding="utf-8")
    p = _p()
    monkeypatch.setattr(dresy, "DOSTUPNE", True)
    monkeypatch.setattr(dresy, "_najdi_postavy", lambda i, m=1600: [box])
    monkeypatch.setattr(dresy, "_precti_vse", lambda v, j=0.45: {"cisla": [], "slova": [], "texty": []})
    s = p.analyzuj(img)
    assert any(x["postava"] and x["tvar"] is not None for x in s), [(x["postava"], x["tvar"] is not None) for x in s]
    p.zavri()
