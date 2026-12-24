"""Audit 7 L: mezipaměť otisků fotek tváří. Přejmenování osoby / skupiny nebo sloučení osob fotky jen přesune
(obsah, velikost i čas změny zůstanou) – otisky se nesmí počítat znovu (u velké skupiny minuty při dalším
popisování). Změněná nebo nová fotka se ale spočítat musí."""
import os
import time

import cv2
from conftest import N, DATA, osoba
from popisky import sprava as S
from popisky.databaze import Databaze
from popisky.tvare import TvarovyModel


def _spocitej(m):
    db = Databaze()
    ref, _p = db.reference_embeddingy(m, lambda *_: None)
    return db.nove_naucene["tvari"], ref


def test_prejmenovani_skupiny_a_osoby_nepocita_otisky_znovu():
    m = TvarovyModel()
    for i in range(4):
        osoba(f"Hrac Cislo{i}", "Fotbal", DATA / "obama_small.jpg", DATA / "obama.jpg")
    assert _spocitej(m)[0] == 8
    S.prejmenuj_skupinu("Fotbal", "Fotbal muži")
    n, ref = _spocitej(m)
    assert n == 0 and len(ref) == 4, n
    S.uloz_osobu("Hrac Cislo0", {"jmeno": "Hrac Prejmenovany", "skupina": "Fotbal muži"})
    n, ref = _spocitej(m)
    assert n == 0 and "hrac prejmenovany" in ref, n
    S.slouc_osoby("Hrac Cislo1", "Hrac Cislo2")
    n, ref = _spocitej(m)
    assert n == 0 and "hrac cislo1" not in ref and len(ref["hrac cislo2"]) >= 2, n
    # změněná fotka (jiný obsah) se spočítá znovu
    f = Databaze().osoba("Hrac Cislo3").reference[0]
    time.sleep(0.01)
    cv2.imwrite(str(f), cv2.imread(str(DATA / "biden.jpg")))
    assert _spocitej(m)[0] == 1
