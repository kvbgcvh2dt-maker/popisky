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
