"""Audit 3 F: fotbalová akce – kódy PM se stejným písmenem v hokeji a fotbale se nepletou (hledá se jen
v klubech akce / sportu akce), návrh písmen drží „V“ pro Baník."""
from conftest import N
from popisky import pm, sporty as SPT
from popisky.databaze import Databaze
from popisky.kody import kluby_akce, najdi_v_textu


def _kluby():
    (N.SOUPISKY / "FC Baník Ostrava.csv").write_text("12;Jan Fotbalista;\n", encoding="utf-8")
    (N.SOUPISKY / "HC Vítkovice Ridera.csv").write_text("12;Petr Hokejista;\n", encoding="utf-8")
    (N.SOUPISKY / "AC Sparta Praha.csv").write_text("12;Karel Sparťan;\n", encoding="utf-8")
    SPT.nastav_sport_klubu("FC Baník Ostrava", "Fotbal")
    SPT.nastav_sport_klubu("AC Sparta Praha", "Fotbal")
    SPT.nastav_sport_klubu("HC Vítkovice Ridera", "Hokej")
    pm.uloz_zkratky({"FC Baník Ostrava": "V", "HC Vítkovice Ridera": "V", "AC Sparta Praha": "S"})


def test_fotbal_bez_tymu_jen_kluby_sportu():
    _kluby()
    db = Databaze()
    a = N.Akce(nazev="Liga", skupiny=["Fotbal"])
    kl = kluby_akce(a, db)
    assert "FC Baník Ostrava" in kl and "HC Vítkovice Ridera" not in kl
    assert najdi_v_textu("Souboj: V12 a S12.", db, kl) == ["jan fotbalista", "karel sparťan"]
    h = N.Akce(nazev="Extraliga", skupiny=["Hokej"])
    assert najdi_v_textu("Gól: V12.", db, kluby_akce(h, db)) == ["petr hokejista"]


def test_fotbal_s_tymy_akce():
    _kluby()
    db = Databaze()
    a = N.Akce(nazev="Baník – Sparta", skupiny=["Fotbal"], tymy=[("FC Banik Ostrava", ""), ("AC Sparta Praha", "")])
    assert najdi_v_textu("V12 střílí", db, kluby_akce(a, db)) == ["jan fotbalista"]


def test_navrh_pismen_banik_v_hokej_smi_stejne():
    _kluby()
    pm.uloz_zkratky({})
    n = {r["klub"]: r["nove"] for r in pm.navrh_zkratek({"FC Baník Ostrava": "V"})}
    assert n["FC Baník Ostrava"] == "V"
    assert n["AC Sparta Praha"] != "V" and len(n["AC Sparta Praha"]) == 1
    assert all(len(z) == 1 for z in n.values())
