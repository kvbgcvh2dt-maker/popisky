"""Učení z opravených fotek – program se musí reálně zlepšit."""
import shutil
import pytest
from conftest import N, DATA, osoba, akce, do_vstupu, meta
from popisky.zpracovani import Popisovac, naucit
from popisky.databaze import nacti_naucene
from popisky.metadata import ExifTool
import test_3_dresy as D


def zpracuj(a, f):
    p = Popisovac(a, hlaseni=lambda *_: None)
    try:
        return p.zpracuj(f, znovu=True)
    finally:
        p.zavri()


def oprav_popisek(soubor, text):
    et = ExifTool(); et.zapis(soubor, popisek=text); et.zavri()


def test_oprava_nauci_noveho_cloveka():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    (N.TVARE / "Politici" / "Joe Biden").mkdir(parents=True)        # Biden je v databázi, ale bez fotek
    a = akce(popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "two_people.jpg")
    v = zpracuj(a, f)
    assert v["jmena"] == ["Barack Obama"] and v["kontrola"]           # Bidena nezná -> ke kontrole
    # fotograf v PM doplní Bidena (pořadí zleva: Obama, Biden)
    oprav_popisek(N.HOTOVO / "test" / f.name, "Na snímku zleva Barack Obama a Joe Biden.")
    st = naucit(hlaseni=lambda *_: None)
    assert st["potvrzeno"] == 1 and st["opraveno"] == 1
    g = nacti_naucene()
    assert len(g["joe biden"]["plus"]) == 1 and len(g["barack obama"]["plus"]) == 1
    # Bidena teď pozná na úplně jiné fotce
    f2, = do_vstupu(DATA / "biden.jpg")
    assert zpracuj(a, f2)["jmena"] == ["Joe Biden"]
    # další učení vezme jen novou fotku biden.jpg, opakované už nic nepřidá
    assert naucit(hlaseni=lambda *_: None)["fotek"] == 1
    assert naucit(hlaseni=lambda *_: None)["fotek"] == 0
    assert len(nacti_naucene()["joe biden"]["plus"]) == 2


def test_omyl_se_zapamatuje_jako_minus():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    (N.TVARE / "Politici" / "Joe Biden").mkdir(parents=True)
    a = akce(popisek="%JMENA%", format_jmena="{jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "obama2.jpg")
    assert zpracuj(a, f)["jmena"] == ["Barack Obama"]
    oprav_popisek(N.HOTOVO / "test" / f.name, "Joe Biden")            # fotograf tvrdí, že je to někdo jiný
    st = naucit(hlaseni=lambda *_: None)
    g = nacti_naucene()
    assert st["chyb"] == 1 and len(g["barack obama"]["minus"]) == 1 and len(g["joe biden"]["plus"]) == 1
    # stejná tvář už nesmí jistě projít jako Obama
    v = zpracuj(a, f)
    assert v["jmena"] != ["Barack Obama"]


def test_hrac_podle_cisla_se_nauci_tvar(monkeypatch):
    monkeypatch.setattr(D.dresy, "DOSTUPNE", True)
    monkeypatch.setattr(D.dresy, "Vision", D.FakeVision, raising=False)
    monkeypatch.setattr(D.dresy, "NSData", D.FakeNSData, raising=False)
    D.soupiska("HC Bílí", ("44", "Barack Obama"))                    # hráč jen na soupisce, žádné fotky
    D.soupiska("HC Modří", ("1", "Někdo"))
    a = akce(popisek="%JMENA%", format_jmena="{jmeno}", tymy=[("HC Bílí", "bílá"), ("HC Modří", "modrá")],
             prepsat_popisek=True)
    D.SCENAR.update(postavy=[(0.0, 0.0, 1.0, 1.0)], texty=[([("44", 0.9)], 0.3)])
    f, = do_vstupu(DATA / "obama2.jpg")
    v = zpracuj(a, f)
    assert v["jmena"] == ["Barack Obama"] and v["typy"] == ["cislo"]
    naucit(hlaseni=lambda *_: None)                                    # fotograf nic neopravil = potvrzeno
    D.SCENAR.update(texty=[])                                          # číslo teď není vidět
    f2, = do_vstupu(DATA / "obama.jpg")
    v2 = zpracuj(a, f2)
    assert v2["jmena"] == ["Barack Obama"] and v2["typy"] == ["tvar"]


def test_prejmenovani_zachova_naucene():
    from popisky import sprava as S
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce(popisek="%JMENA%", format_jmena="{jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "obama2.jpg")
    zpracuj(a, f); naucit(hlaseni=lambda *_: None)
    S.uloz_osobu("Barack Obama", {"jmeno": "Barack H. Obama", "skupina": "Politici", "klub": "", "cislo": "",
                                  "strana": "", "popis": ""})
    g = nacti_naucene()
    assert "barack obama" not in g and len(g["barack h. obama"]["plus"]) == 1
    f3, = do_vstupu(DATA / "obama_small.jpg")
    assert zpracuj(a, f3)["jmena"] == ["Barack H. Obama"]
