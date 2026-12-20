"""1.8.6: výchozí složka s fotkami = naposledy použitá, jinak Plocha."""
from pathlib import Path
from conftest import N
from popisky import server


def test_vychozi_vstup(tmp_path, monkeypatch):
    domov = tmp_path / "home"; (domov / "Desktop").mkdir(parents=True)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: domov))
    N.nastav_hodnotu("POSLEDNI_VSTUP", "")
    assert server._vychozi_vstup() == domov / "Desktop"
    zapas = tmp_path / "Zápas"; zapas.mkdir()
    server._zapamatuj_vstup(zapas)
    assert server._vychozi_vstup() == zapas
    zapas.rmdir()                                       # smazaná složka -> zpět na Plochu
    assert server._vychozi_vstup() == domov / "Desktop"
