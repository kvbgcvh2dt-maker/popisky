"""Správa databáze (osoby, kluby, skupiny, strany) a import/export pro Photo Mechanic."""
import pytest
from conftest import N, DATA, osoba, akce
from popisky import sprava as S, pm
from popisky.databaze import Databaze, cti_info


def lide():
    return {o["jmeno"]: o for o in S.prehled()["osoby"]}


def test_zalozeni_a_uprava_osoby():
    S.vytvor_klub("HC Vítkovice Ridera")
    S.uloz_osobu(None, {"jmeno": "  Jan   Novák ", "skupina": "Hokej", "klub": "hc vítkovice ridera", "cislo": "017"})
    o = lide()["Jan Novák"]
    assert (o["skupina"], o["klub"], o["cislo"]) == ("Hokej", "HC Vítkovice Ridera", "17")
    S.uloz_osobu("Jan Novák", {"jmeno": "Jan Novák", "skupina": "Hokej", "klub": "HC Vítkovice Ridera",
                               "cislo": "17", "strana": "", "popis": "kapitán"})
    assert lide()["Jan Novák"]["popis"] == "kapitán"


def test_duplicity_a_nebezpecna_jmena():
    S.uloz_osobu(None, {"jmeno": "Eva Malá", "skupina": "Politici"})
    with pytest.raises(S.Chyba):
        S.uloz_osobu(None, {"jmeno": "eva malá", "skupina": "Hokej"})      # stejné jméno jinou velikostí
    with pytest.raises(S.Chyba):
        S.uloz_osobu(None, {"jmeno": "   ", "skupina": "X"})
    jm = S.uloz_osobu(None, {"jmeno": "../../etc/passwd", "skupina": "../../.."})
    assert "/" not in jm
    for p in N.TVARE.rglob("*"):
        assert N.TVARE in p.resolve().parents                               # nic neuteklo mimo databázi


def test_prestup_a_cisla():
    S.vytvor_klub("A"); S.vytvor_klub("B")
    S.uloz_osobu(None, {"jmeno": "Hráč 1", "klub": "A", "cislo": "17"})
    S.uloz_osobu(None, {"jmeno": "Hráč 2", "klub": "B", "cislo": "17"})
    with pytest.raises(S.Chyba, match="17"):
        S.uloz_osobu("Hráč 1", {"jmeno": "Hráč 1", "klub": "B", "cislo": "17"})
    assert lide()["Hráč 1"]["klub"] == "A"                                  # při chybě se nic nezměnilo
    S.uloz_osobu("Hráč 1", {"jmeno": "Hráč 1", "klub": "B", "cislo": "71"})
    o = lide()["Hráč 1"]
    assert (o["klub"], o["cislo"]) == ("B", "71")
    assert all(j != "Hráč 1" for _, j, _ in S._cti_soupisku("A"))           # z původního klubu zmizel
    with pytest.raises(S.Chyba, match="číslo"):
        S.uloz_osobu(None, {"jmeno": "Bez čísla", "klub": "A", "cislo": ""})
    with pytest.raises(S.Chyba, match="neexistuje"):
        S.uloz_osobu(None, {"jmeno": "X", "klub": "Neexistuje", "cislo": "1"})


def test_hromadne_upravy():
    S.vytvor_klub("A"); S.vytvor_klub("B")
    for i in range(1, 6):
        S.uloz_osobu(None, {"jmeno": f"Hráč {i}", "skupina": "Hokej", "klub": "A", "cislo": str(i)})
    S.uloz_osobu(None, {"jmeno": "Obsazeno", "klub": "B", "cislo": "3"})
    r = S.hromadne([f"Hráč {i}" for i in range(1, 6)], {"klub": "B"})
    assert r["upraveno"] == 4 and len(r["chyby"]) == 1                       # č. 3 v B je obsazené
    r = S.hromadne(["Hráč 1", "Hráč 2"], {"strana": "Nezávislí", "popis": "náhradník", "skupina": "Rezervy"})
    o = lide()["Hráč 1"]
    assert (o["strana"], o["popis"], o["skupina"], o["klub"]) == ("Nezávislí", "náhradník", "Rezervy", "B")
    S.hromadne(["Hráč 1"], {"strana": ""})
    assert lide()["Hráč 1"]["strana"] == ""
    S.hromadne(["Hráč 2"], {"klub": ""})                                     # odebrat z klubu
    assert lide()["Hráč 2"]["klub"] == ""
    with pytest.raises(S.Chyba):
        S.hromadne(["Hráč 1"], {})


def test_mazani_do_kose_a_fotky():
    d = osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    jm = S.pridej_fotku("Barack Obama", "obama.jpg", (DATA / "obama2.jpg").read_bytes())
    assert jm == "obama.jpg" and len(S.fotky_osoby("Barack Obama")) == 2
    S.pridej_fotku("Barack Obama", "obama.jpg", b"x")                       # stejný název -> nepřepíše
    assert len(S.fotky_osoby("Barack Obama")) == 3
    with pytest.raises(S.Chyba):
        S.pridej_fotku("Barack Obama", "virus.exe", b"x")
    assert S.cesta_fotky("Barack Obama", "../../../nastaveni.txt") is None   # path traversal
    S.smaz_fotku("Barack Obama", "0.jpg")
    assert "0.jpg" not in S.fotky_osoby("Barack Obama")
    S.smaz_osoby(["Barack Obama"])
    assert not d.exists() and list((N.DATABAZE / "kos").rglob("obama.jpg"))  # fotky jsou v koši


def test_skupiny():
    S.uloz_osobu(None, {"jmeno": "A", "skupina": "Politici"})
    S.uloz_osobu(None, {"jmeno": "B", "skupina": "Zastupitelé"})
    akce("x", skupiny=["Politici"])
    S.prejmenuj_skupinu("Politici", "Politika")
    assert lide()["A"]["skupina"] == "Politika" and N.nacti_akci(N.AKCE / "x.txt").skupiny == ["Politika"]
    S.prejmenuj_skupinu("Zastupitelé", "Politika")                           # sloučení skupin
    assert lide()["B"]["skupina"] == "Politika"
    S.vytvor_skupinu("Archiv")
    S.smaz_skupinu("Politika", presunout_do="Archiv")
    assert lide()["A"]["skupina"] == "Archiv" and lide()["B"]["skupina"] == "Archiv"
    S.smaz_skupinu("Archiv")
    assert "A" not in lide()


def test_kluby():
    S.vytvor_klub("HC Vítkovice Ridera")
    with pytest.raises(S.Chyba):
        S.vytvor_klub("hc vítkovice ridera")
    S.uloz_osobu(None, {"jmeno": "Jan", "klub": "HC Vítkovice Ridera", "cislo": "1"})
    pm.uloz_zkratky({"HC Vítkovice Ridera": "v"})
    akce("zapas", tymy=[("HC Vítkovice Ridera", "bílá")])
    S.prejmenuj_klub("HC Vítkovice Ridera", "HC Vítkovice")
    assert lide()["Jan"]["klub"] == "HC Vítkovice"
    assert N.nacti_akci(N.AKCE / "zapas.txt").tymy == [("HC Vítkovice", "bílá")]
    assert pm.nacti_zkratky() == {"HC Vítkovice": "v"}
    S.smaz_klub("HC Vítkovice")
    assert "Jan" not in lide()                                              # hráč bez fotek a klubu zmizí
    S.vytvor_klub("B"); osoba("Petr", "Hokej", DATA / "obama.jpg"); S.uloz_osobu("Petr", {"klub": "B", "cislo": "5"}, cast=["klub", "cislo"])
    S.smaz_klub("B", i_hrace=True)
    assert "Petr" not in lide()


def test_strany():
    for j, s in [("A", "ANO"), ("B", "ANO"), ("C", "ODS")]:
        S.uloz_osobu(None, {"jmeno": j, "skupina": "Politici", "strana": s})
    assert {x["nazev"]: x["pocet"] for x in S.prehled()["strany"]} == {"ANO": 2, "ODS": 1}
    assert S.prejmenuj_stranu("ano", "ANO 2011") == 2
    assert lide()["A"]["strana"] == "ANO 2011"
    S.smaz_stranu("ODS")
    assert lide()["C"]["strana"] == "" and "C" in lide()


def test_stary_popis_txt_kompatibilita():
    d = osoba("Starý", "Politici")
    (d / "popis.txt").write_text("primátor\n", encoding="utf-8")
    assert Databaze().osoba("Starý").popis == "primátor"
    S.uloz_osobu("Starý", {"strana": "X"}, cast=["strana"])
    assert cti_info(d) == {"popisy": {"cs": "primátor"}, "jmena": {}, "strana": "X"} and not (d / "popis.txt").exists()


# ------------------------------------------------------------ Photo Mechanic
def test_xmp_sablona_tam_a_zpet():
    from popisky.metadata import ExifTool
    a = akce("PM & <test>", popisek='Ostrava – "zápas" & <derby>\n[[Na snímku %JMENA%.]]',
             klicova_slova=["hokej", "R&D", "Ostrava-Přívoz"])
    cil = pm.export_sablony(a)
    assert cil.suffix == ".XMP"
    import xml.dom.minidom; xml.dom.minidom.parse(str(cil))                  # platné XML
    et = ExifTool(); r = pm.import_sablony(cil, et); et.zavri()
    assert r["popisek"] == a.popisek and r["klicova_slova"] == a.klicova_slova


def test_code_replacements_import():
    text = ("﻿// komentář\r\n//==\t{fbas:0,3}\r\nv17\tJan Novák\tHC Vítkovice Ridera\r\n"
            "v9\tTomáš Dvořák\tHC Vítkovice Ridera\r\nt22\tPetr Svoboda\tHC Oceláři Třinec\r\n"
            "t22\tPetr Svoboda ml.\tHC Oceláři Třinec\r\nPOZN\tnic\r\n\r\nx\t\r\n")
    r = pm.import_kodu(text.lstrip("﻿"), "liga.txt")
    assert {x["klub"]: x["hracu"] for x in r} == {"HC Vítkovice Ridera": 2, "HC Oceláři Třinec": 1}
    assert pm.nacti_zkratky() == {"HC Vítkovice Ridera": "v", "HC Oceláři Třinec": "t"}
    o = lide()
    assert o["Jan Novák"]["cislo"] == "17" and o["Petr Svoboda ml."]["klub"] == "HC Oceláři Třinec"


def test_code_replacements_export_se_znakem():
    S.vytvor_klub("Baník")
    S.uloz_osobu(None, {"jmeno": "Jiří Kos", "klub": "Baník", "cislo": "10"})
    N.nastav_hodnotu("ZNAK_KODU", "/")
    t = pm.export_kodu([("Baník", "b")]).read_text(encoding="utf-8")
    assert "/b17/" in t.splitlines()[0] and "b10\tJiří Kos\tBaník" in t
    # export -> import vrátí totéž
    S.smaz_klub("Baník")
    pm.import_kodu(t, "x.txt")
    assert lide()["Jiří Kos"]["klub"] == "Baník"


@pytest.mark.parametrize("zapis,ocekavano", [
    ("NOVÁK Jan", "Jan Novák"), ("JAN NOVÁK", "Jan Novák"), ("Jan NOVÁK", "Jan Novák"), ("jan novák", "Jan Novák"),
    ("SVOBODA Petr ml.", "Petr Svoboda ml."), ("van DIJK Virgil", "Virgil van Dijk"),
    ("NOVÁKOVÁ-SVOBODOVÁ Eva", "Eva Nováková-Svobodová"), ("  Eva   Malá ", "Eva Malá"), ("Karel IV", "Karel IV"),
])
def test_jmena_ve_formatu_jmeno_prijmeni(zapis, ocekavano):
    assert S.uloz_osobu(None, {"jmeno": zapis, "skupina": "Politici"}) == ocekavano


def test_import_soupisky_sjednoti_jmena():
    pm.import_kodu("v17\tNOVÁK Jan\tHC V\nv9\tSVOBODA Petr\tHC V\n", "x.txt")
    assert {o["jmeno"] for o in S.prehled()["osoby"]} == {"Jan Novák", "Petr Svoboda"}
