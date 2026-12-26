"""Audit 12: samonaučená tvář neodejde kolegům, dokud ji fotograf nepotvrdí. Dva fotografové, falešný GitHub."""
import json

from conftest import N, DATA, akce, do_vstupu
from popisky import samouceni, synchronizace as Y
from popisky.databaze import vyrezy_osoby
from popisky.zpracovani import Popisovac, naucit
from test_19_synchronizace import dva, gh, _prepni, _nacti_jako, _uloz_jako  # noqa: F401  (fixture)


def test_samonaucene_ke_kolegum_az_po_potvrzeni(dva, monkeypatch):
    monkeypatch.setattr(Popisovac, "VELMI_JISTA_NAVIC", -0.05)
    monkeypatch.setattr(samouceni, "STEJNA", 1.01)
    monkeypatch.setattr(samouceni, "MIN_OSTROST", 0.0)
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    f, = do_vstupu(DATA / "obama_small.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)      # zmenší fotky v databázi – teprve pak srovnávat
    Y.synchronizovat(lambda *_: None)
    otisk = Y._otisk_zdroju(set())
    try:
        v = p.zpracuj(f, znovu=True)
        assert v["jmena"] == ["Barack Obama"] and samouceni.nauc(p, [v["id"]])[0] == 1
    finally:
        p.zavri()
    assert Y._otisk_zdroju(set()) == otisk                       # nic k odeslání
    assert not Y.synchronizovat(lambda *_: None)["nahrano"]
    z, _i = dva.stahni_zip("Lukáš Kaboň")
    assert not any("vyrezy" in n or "samo" in n for n in z.namelist())

    naucit(lambda *_: None)                                      # fotograf potvrdil v Učení
    assert samouceni.nacti() == [] and len(vyrezy_osoby("barack obama", "plus")) == 1
    assert Y.synchronizovat(lambda *_: None)["nahrano"]
    z, _i = dva.stahni_zip("Lukáš Kaboň")
    assert any(n.startswith("vyrezy/") for n in z.namelist())
    _prepni("lukas", "petr")
    Y.synchronizovat(lambda *_: None)
    assert len(vyrezy_osoby("barack obama", "plus")) == 1
