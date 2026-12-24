"""Audit 7 L: seznam „Opravené v Photo Mechanicu“ (Učení) četl jména z popisku jen jako celý text jména.
Popisek s kódem PM (=V12=) nebo s jménem, které je jen začátkem jiného („Jan Novák“ × „Jan Nováková“), se
pak hlásil jako oprava, i když jména sedí – stejné čtení jako samotné učení (najdi_v_textu, kluby akce)."""
import os
import time

import cv2
from conftest import N, DATA, osoba, akce
from popisky import pm, sporty as SPT, uceni as U
from popisky.metadata import ExifTool
from popisky.zpracovani import Popisovac


def _zapis(f, text):
    et = ExifTool()
    try:
        et.zapis(f, popisek=text)
    finally:
        et.zavri()
    t = time.time() + 10
    os.utime(f, (t, t))


def test_kod_pm_v_popisku_neni_oprava():
    (N.SOUPISKY / "FC Baník Ostrava.csv").write_text("12;Jan Fotbalista\n", encoding="utf-8")
    (N.SOUPISKY / "HC Vítkovice Ridera.csv").write_text("12;Petr Hokejista\n", encoding="utf-8")
    SPT.nastav_sport_klubu("FC Baník Ostrava", "Fotbal")
    SPT.nastav_sport_klubu("HC Vítkovice Ridera", "Hokej")
    pm.uloz_zkratky({"FC Baník Ostrava": "V", "HC Vítkovice Ridera": "V"})
    osoba("Jan Fotbalista", "Fotbal", DATA / "obama.jpg")
    a = akce("Liga", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Fotbal"])
    f = N.VSTUP / "g.jpg"
    cv2.imwrite(str(f), cv2.imread(str(DATA / "obama2.jpg")))
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        assert p.zpracuj(f, znovu=True)["jmena"] == ["Jan Fotbalista"]
    finally:
        p.zavri()
    _zapis(f, "Gól: =V12= slaví.")
    assert U.opravene_v_pm() == []
    _zapis(f, "Gól: =V13= slaví.")                       # kód nikoho – jméno opravdu zmizelo
    o = U.opravene_v_pm()
    assert len(o) == 1 and o[0]["ty"] == [], o
