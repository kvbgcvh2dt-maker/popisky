"""Audit 2 A: Soupiska ze zápisu – tým, který import spojí s existujícím klubem (stejní hráči, jiný název ze zápisu).
Akce ze zápisu musí mít tým = klub, do kterého hráči v databázi opravdu šli (jinak „Chybí soupiska pro tým“)
a sport se musí nastavit tomu klubu."""
from conftest import N
from popisky import zapis as ZA, pm, sporty as SPT
from popisky.kody import import_kodu


def test_akce_ze_zapisu_ma_klub_kam_sli_hraci():
    import_kodu("D10\tJan Prvni\tFC Domaci mesto\nD11\tPetr Druhy\tFC Domaci mesto\nD12\tKarel Treti\tFC Domaci mesto", "k.txt")
    assert (N.SOUPISKY / "FC Domaci mesto.csv").exists()
    tymy = [{"klub": "Domaci Mesto 1919", "predpona": "D", "pripona": "z Domácích", "lide": [
        {"kod": "D10", "jmeno": "Jan Prvni", "cislo": "10"}, {"kod": "D11", "jmeno": "Petr Druhy", "cislo": "11"},
        {"kod": "D12", "jmeno": "Karel Treti", "cislo": "12"}]}]
    r = ZA.uloz(tymy, nahrat=True, akce={"vytvorit": True, "nazev": "Zapas"}, sport="Fotbal")
    assert [x["klub"] for x in r["import"]] == ["FC Domaci mesto"]
    assert not (N.SOUPISKY / "Domaci Mesto 1919.csv").exists()
    a = N.nacti_akci(N.AKCE / "Zapas.txt")
    assert [k for k, _b in a.tymy] == ["FC Domaci mesto"], a.tymy
    assert SPT.sport_klubu("FC Domaci mesto")[0] == "Fotbal"
