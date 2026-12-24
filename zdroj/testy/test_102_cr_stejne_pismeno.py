"""2.8.5 (audit 2): dva týmy se stejným písmenem – v souboru pro PM je každý kód jen jednou."""
from conftest import N
from popisky import pm


def test_stejny_kod_jen_jednou(tmp_path):
    (N.SOUPISKY / "FC Banik Ostrava.csv").write_text("7;Jan Prvni\n", encoding="utf-8")
    (N.SOUPISKY / "HC Vitkovice.csv").write_text("7;Petr Druhy\n", encoding="utf-8")
    cil = pm.export_kodu([("FC Banik Ostrava", "v"), ("HC Vitkovice", "v")], slozka=tmp_path, nazev="zapas",
                         ulozit_zkratky=False)
    radky = [r for r in cil.read_text(encoding="utf-8").splitlines() if not r.startswith("//")]
    assert [r.split("\t")[0] for r in radky] == ["v7"]
    assert "Petr Druhy" in cil.read_text(encoding="utf-8")       # aspoň v poznámce, ať uživatel ví proč
