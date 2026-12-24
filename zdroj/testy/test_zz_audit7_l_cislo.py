"""Audit 7 L: tvář napovídá X a číslo dresu, které mají oba týmy, má i X – dohromady je to X (jako u čísla
vedle hlavy). Dřív zůstal jen návrh „možná X · číslo 12 mají oba týmy“."""
import cv2
from conftest import N, DATA, osoba, akce
from popisky import dresy
from popisky.zpracovani import Popisovac


def _priprav(monkeypatch, cislo_x="12"):
    (N.SOUPISKY / "FC Domaci.csv").write_text(f"{cislo_x};Jan Fotbalista\n", encoding="utf-8")
    (N.SOUPISKY / "FC Hoste.csv").write_text("12;Karel Host\n", encoding="utf-8")
    osoba("Jan Fotbalista", "Fotbal", DATA / "obama.jpg")
    N.nastav_hodnotu("JISTA_SHODA", "0.9")                 # podobnost 0,76 = jen „možná“
    monkeypatch.setattr(dresy, "DOSTUPNE", True)
    monkeypatch.setattr(dresy, "_najdi_postavy", lambda i, m=1600: [])
    monkeypatch.setattr(dresy, "_precti_vse", lambda v, j=0.45: {"cisla": [("12", 0.9)], "slova": [], "texty": ["12"]})
    a = akce("Derby", skupiny=["Fotbal"], tymy=[("FC Domaci", ""), ("FC Hoste", "")], popisek="%JMENA%", format_jmena="{jmeno}")
    return Popisovac(a, hlaseni=lambda *_: None)


def test_tvar_mozna_a_nejasne_cislo_sedi(monkeypatch):
    p = _priprav(monkeypatch)
    s = [x for x in p.analyzuj(cv2.imread(str(DATA / "obama2.jpg"))) if x["tvar"] is not None][0]
    p.zavri()
    assert s["osoba"] == "jan fotbalista" and not s["problem"], s


def test_tvar_mozna_a_cislo_jineho_zustane_navrh(monkeypatch):
    p = _priprav(monkeypatch, cislo_x="9")           # X má číslo 9 – „12“ mají oba týmy, X to není
    (N.SOUPISKY / "FC Domaci.csv").write_text("9;Jan Fotbalista\n12;Ota Domaci\n", encoding="utf-8")
    p.db = __import__("popisky.databaze", fromlist=["Databaze"]).Databaze()
    s = [x for x in p.analyzuj(cv2.imread(str(DATA / "obama2.jpg"))) if x["tvar"] is not None][0]
    p.zavri()
    assert not s["osoba"] and s["navrh"] == "jan fotbalista" and "12" in s["problem"], s
