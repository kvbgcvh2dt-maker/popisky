"""„Ville Hämäläinen“ ze zápisu a „Ville Hamalainen“ opravený v databázi je jeden člověk: žádné upozornění, přestup ani
druhá osoba, jméno z databáze platí i v souboru pro Photo Mechanic. Totéž ø, ł, å, ö."""
import shutil

import pytest
from conftest import N, DATA, osoba
from popisky import cizi_pismena as CP, duplicity as D, opravy as O, prestupy as PR, sprava as S, zapis as ZA
from popisky.databaze import Databaze
from popisky.kody import import_kodu, klice_z_person_shown, nacti, srovnej
from popisky.sdileni import export_databaze, sloucit
from test_119_prestupy_ze_zapisu import _kluby, _navrh, _soupiska, _tym, _uloz

DVOJICE = [("Ville Hämäläinen", "Ville Hamalainen"), ("Simon Sørensen", "Simon Sorensen"), ("Michał Łach", "Michal Lach"),
           ("Erik Åberg", "Erik Aberg"), ("Jörg Müller", "Jorg Muller")]


def _precti(monkeypatch, *lide, klub="HC Olomouc"):
    monkeypatch.setattr(ZA, "rozeber", lambda _s: {"info": {}, "tymy": [{"tym": "A", "nazev": klub, "pozor": [], "lide": [
        {"cislo": c, "jmeno": j, "post": ""} for c, j in lide]}]})
    return ZA.navrh([])["tymy"][0]["lide"]


@pytest.mark.parametrize("zapis,db", DVOJICE)
def test_opravene_jmeno_ma_prednost(zapis, db, monkeypatch, tmp_path):
    _soupiska("HC Olomouc", f"8;{db};\n7;Karel Rychlý;\n", "U")
    osoba(db, "Hokej", DATA / "obama.jpg")
    o, = _precti(monkeypatch, ("8", zapis))
    assert o["jmeno"] == db and "pozor" not in o
    tym = _tym("HC Olomouc", "U", ("9", zapis), ("7", "Karel Rychlý"))          # i ručně napsané nebo z historie
    assert _navrh(tym) == []
    r = _uloz(tym, cil=tmp_path / "k.txt")
    assert "prestupy" not in r and "jmenovci" not in r
    assert (tmp_path / "k.txt").read_text(encoding="utf-8").splitlines() == ["U7\tKarel Rychlý", f"U9\t{db}"]
    assert sorted(j for _c, j, _p in S._cti_soupisku("HC Olomouc")) == sorted([db, "Karel Rychlý"])
    import_kodu(f"U10\t{zapis}\tHC Olomouc", "k.txt")                            # soubor kódů z Photo Mechanicu
    assert _kluby(db) == {"HC Olomouc": "10"} and not _kluby(zapis)
    assert D.najdi(set()) == [] and len(Databaze().osoby) == 2
    x, = _navrh(_tym("HC Hosté", "H", ("9", zapis)))                             # skutečný přestup se pozná dál
    assert x["jmeno"] == db and x["z"] == [{"klub": "HC Olomouc", "cislo": "10"}]
    assert klice_z_person_shown([zapis], Databaze()) == [db.lower()]


def test_novy_hrac_a_jazyk(monkeypatch, tmp_path):
    lide = [("1", "Ville Hämäläinen"), ("2", "Jörg Müller"), ("3", "Zoë Naïm"), ("4", "Lars Åberg"), ("5", "Jiří Dvořáček")]
    cesky = ["Ville Hamalainen", "Jorg Muller", "Zoe Naim", "Lars Åberg", "Jiří Dvořáček"]
    jmena = lambda: [o["jmeno"] for o in _precti(monkeypatch, *lide)]
    puvodni = N.jazyk_popisku
    for j in ("sk", "en", "hu"):
        monkeypatch.setattr(N, "jazyk_popisku", lambda j=j: j)
        assert jmena() == [x for _c, x in lide]
    monkeypatch.setattr(N, "jazyk_popisku", puvodni)
    assert jmena() == cesky
    _uloz(_tym("HC Olomouc", "U", *lide), cil=tmp_path / "k.txt")                 # soupiska z historie
    assert (tmp_path / "k.txt").read_text(encoding="utf-8").splitlines() == [f"U{i}\t{j}" for i, j in enumerate(cesky, 1)]
    assert [j for _c, j, _p in S._cti_soupisku("HC Olomouc")] == cesky


def test_kody_z_photo_mechanicu():
    import_kodu("H9\tbrankář Jörg Müller z Hostí\tHC Hosté", "k.txt")
    assert _kluby("Jorg Muller") == {"HC Hosté": "9"}
    assert nacti()["HC Hosté"]["osoby"][0]["pm"] == "brankář Jorg Muller z Hostí"


def test_jmeno_v_databazi_s_a_prehlaskou_zustane(monkeypatch):
    _soupiska("HC Olomouc", "8;Ville Hämäläinen;\n")
    assert _precti(monkeypatch, ("8", "Ville Hämäläinen"))[0]["jmeno"] == "Ville Hämäläinen"
    assert _precti(monkeypatch, ("8", "Ville Hamalainen"))[0]["jmeno"] == "Ville Hämäläinen"
    _soupiska("HC Olomouc", "8;Ville Hämäläinen;\n9;Ville Hamalainen;\n")             # dva lidé: nerozhoduje se
    assert [o["jmeno"] for o in _precti(monkeypatch, ("8", "Ville Hämäläinen"), ("9", "Ville Hamalainen"))] == ["Ville Hämäläinen", "Ville Hamalainen"]


def test_jmenovec_se_zavorkou(monkeypatch):
    _soupiska("HC Olomouc", "8;Ville Hamalainen (HC Olomouc);\n")
    assert _precti(monkeypatch, ("8", "Ville Hämäläinen"))[0]["jmeno"] == "Ville Hamalainen"
    _uloz(_tym("HC Olomouc", "U", ("9", "Ville Hämäläinen")))
    assert _kluby("Ville Hamalainen (HC Olomouc)") == {"HC Olomouc": "9"}


def test_ceska_diakritika_se_nesmaze():
    assert CP.klic("Jan Novák") != CP.klic("Jan Novak") and CP.klic("Ľuboš Kôň") == "ľuboš kôň"
    assert CP.do_cestiny("Ľuboš Kôň Szőke") == "Ľuboš Kôň Szőke"
    assert CP.klic("Ha\u0308ma\u0308la\u0308inen") == CP.klic("Hämäläinen") == "hamalainen"


def test_data_kolegy_nezalozi_druhou_osobu(tmp_path):
    osoba("Ville Hämäläinen", "Hokej", DATA / "obama.jpg")
    _soupiska("HC Olomouc", "8;Ville Hämäläinen;\n", "U")
    import_kodu("U8\tVille Hämäläinen\tHC Olomouc", "k.txt")
    balik, _p = export_databaze(cil_slozka=tmp_path)
    shutil.rmtree(N.TVARE); shutil.rmtree(N.SOUPISKY); N.vytvor_slozky()
    osoba("Ville Hamalainen", "Hokej", DATA / "obama2.jpg")
    _soupiska("HC Olomouc", "8;Ville Hamalainen;\n", "U")
    r = sloucit(balik, provest=True)
    srovnej()
    o, = Databaze().osoby.values()
    assert o.jmeno == "Ville Hamalainen" and len(o.reference) == 2 and r["nove_osoby"] == [] and r["novi_hraci"] == 0
    assert [x["jmeno"] for z in nacti().values() for x in z["osoby"]] in ([], ["Ville Hamalainen"])


def test_opravy_a_prestup_od_kolegy_ho_najdou():
    osoba("Ville Hamalainen", "Hokej", DATA / "obama.jpg")
    _soupiska("HC Olomouc", "8;Ville Hamalainen;\n"); _soupiska("HC Hosté", "7;Karel Rychlý;\n")
    O.proved({"typ": "upravit", "data": {"jmeno": "Ville Hämäläinen", "zmeny": {"strana": "Finsko"}}})
    assert Databaze().osoba("Ville Hamalainen").strana == "Finsko"
    O.proved({"typ": "dres", "kdy": "", "data": {"klub": "HC Olomouc", "hraci": [["Ville Hämäläinen", "18"]]}})
    assert _kluby("Ville Hamalainen") == {"HC Olomouc": "18"}
    d = {"id": "a" * 16, "jmeno": "Ville Hämäläinen", "z": "HC Olomouc", "do": "HC Hosté", "cislo": "9", "sport": "", "kdy": "2099-01-01T00:00:00"}
    assert PR.proved(d) and _kluby("Ville Hamalainen") == {"HC Hosté": "9"} and not PR.proved(d)
    O.proved({"typ": "smazat_osobu", "data": {"jmeno": "Ville Hämäläinen"}})        # smazaný duplikát kolegy ho nesmaže
    assert Databaze().osoba("Ville Hamalainen")


from test_26_spravci_opravy import svet  # noqa: F401,E402
from test_70_spravci_nastroje import DK, _hlavni, _prepni, _sync  # noqa: E402


def test_doktor_nehlasi_a_synchronizace_neprida(svet):  # noqa: F811
    _hlavni(svet); osoba("Ville Hämäläinen", "Hokej", DATA / "obama.jpg"); _sync()
    _prepni("lukas", "eva"); osoba("Ville Hamalainen", "Hokej", DATA / "obama2.jpg"); _sync()
    assert [j for j in (o.jmeno for o in Databaze().osoby.values()) if "Ville" in j] == ["Ville Hamalainen"]
    _prepni("eva", "lukas"); _sync()
    assert [j for j in (o.jmeno for o in Databaze().osoby.values()) if "Ville" in j] == ["Ville Hämäläinen"]
    assert not [x for x in DK.kontrola()["nalezy"] if x["napravit"] == "sloucit"]
