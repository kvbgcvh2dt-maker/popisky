"""Sestavení popisku a soubory akcí."""
from conftest import N, akce
from popisky.zpracovani import vypln_popisek, spoj_jmena, formatuj_jmeno
from popisky.databaze import Osoba


def test_spoj_jmena():
    assert spoj_jmena([], "zleva") == ""
    assert spoj_jmena(["A"], "zleva") == "A"                      # jedno jméno bez „zleva“
    assert spoj_jmena(["A", "B"], "zleva") == "zleva A a B"
    assert spoj_jmena(["A", "B", "C"], "zleva") == "zleva A, B a C"
    assert spoj_jmena(["A", "B"], "", "and") == "A and B"
    assert spoj_jmena(["A", "B"], "balról", "és") == "balról A és B"


def test_vypln_popisek():
    s = "Ostrava – zápas. [[Na snímku %JMENA%.]] Foto: L. K."
    assert vypln_popisek(s, "Jan Novák") == "Ostrava – zápas. Na snímku Jan Novák. Foto: L. K."
    assert vypln_popisek(s, "") == "Ostrava – zápas. Foto: L. K."   # sekce [[ ]] zmizí, žádné dvojmezery
    assert vypln_popisek("Na snímku %JMENA%.", "") == "Na snímku."
    assert vypln_popisek("A\n[[B %JMENA%]]\nC", "X") == "A\nB X\nC"  # víc řádků zůstane


def test_formatuj_jmeno():
    o = Osoba(jmeno="Jan Novák", popis="primátor", klub="HC X", cislo="17", strana="ANO")
    assert formatuj_jmeno("{jmeno} ({popis})", o, "Jan Novák") == "Jan Novák (primátor)"
    assert formatuj_jmeno("{popis} {jmeno} ({strana})", o, "Jan Novák") == "primátor Jan Novák (ANO)"
    prazdna = Osoba(jmeno="Eva")
    assert formatuj_jmeno("{jmeno} ({popis})", prazdna, "Eva") == "Eva"      # prázdné závorky zmizí
    assert formatuj_jmeno("{popis} {jmeno}", prazdna, "Eva") == "Eva"
    assert formatuj_jmeno("{jmeno} ({klub}, č. {cislo})", o, "Jan Novák") == "Jan Novák (HC X, č. 17)"


def test_akce_ulozit_nacist():
    a = akce("Vítkovice – Třinec 13. 12.", popisek="Řádek 1\nŘádek 2 [[Na snímku %JMENA%.]]",
             format_jmena="{jmeno} ({klub})", zleva="zľava", spojka="és", skupiny=["Hokej", "Politici"],
             tymy=[("HC Vítkovice Ridera", "bílá"), ("HC Oceláři Třinec", "#0F1E50")],
             klicova_slova=["hokej", "extraliga"], prepsat_popisek=True)
    assert a.popisek == "Řádek 1\nŘádek 2 [[Na snímku %JMENA%.]]"
    assert a.format_jmena == "{jmeno} ({klub})" and a.zleva == "zľava" and a.spojka == "és"
    assert a.skupiny == ["Hokej", "Politici"]
    assert a.tymy == [("HC Vítkovice Ridera", "bílá"), ("HC Oceláři Třinec", "#0F1E50")]
    assert a.klicova_slova == ["hokej", "extraliga"] and a.prepsat_popisek is True and a.cisla_dresu


def test_vzorove_akce_jdou_nacist():
    from conftest import ZDROJ
    for p in (ZDROJ / "akce").glob("*.txt"):
        a = N.nacti_akci(p)
        assert "%JMENA%" in a.popisek, p.name
        assert a.skupiny


def test_akce_s_bom_a_crlf():
    p = N.AKCE / "win.txt"
    p.write_bytes("﻿POPISEK:\r\nAhoj %JMENA%\r\nTYMY:\r\nKlub A = červená\r\n".encode("utf-8"))
    a = N.nacti_akci(p)
    assert a.popisek == "Ahoj %JMENA%" and a.tymy == [("Klub A", "červená")]
