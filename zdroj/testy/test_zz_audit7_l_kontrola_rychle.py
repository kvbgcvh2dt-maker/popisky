"""Audit 7 L: určení tváře ze 3/4 v Kontrole porovná tvář s fotkami TOHO člověka. Dřív se kvůli tomu
počítaly otisky fotek tváří celé databáze – po přidání fotek podle názvů (stovky nových fotek) trvalo
první kliknutí v Kontrole desítky sekund."""
import cv2
from conftest import N, DATA, osoba
from popisky import kontrola as K
from popisky.databaze import Databaze, nacti_naucene
from popisky.tvare import TvarovyModel


def test_proc_neucit_nepocita_otisky_cele_databaze(monkeypatch):
    m = TvarovyModel()
    osoba("Barack Obama", "Fotbal", DATA / "obama.jpg", DATA / "obama_small.jpg", DATA / "obama2.jpg")
    Databaze().reference_embeddingy(m, lambda *_: None)
    for i in range(5):
        osoba(f"Hrac Novy{i}", "Fotbal", DATA / "biden.jpg")      # nové fotky, otisky ještě nespočítané
    volani = []
    puv = TvarovyModel.najdi
    monkeypatch.setattr(TvarovyModel, "najdi", lambda self, *a, **k: volani.append(1) or puv(self, *a, **k))
    t = m.najdi(cv2.resize(cv2.imread(str(DATA / "alex-lacamoire.png")), None, fx=2, fy=2))[0]
    volani.clear()
    t = dict(t, pohled=(0.3, 0.4))
    db = Databaze()
    volani.clear()
    assert K._proc_neucit(t, "barack obama", m, db, nacti_naucene()) == "neshoda"
    assert not volani, f"spočítalo se {len(volani)} cizích fotek tváře"
