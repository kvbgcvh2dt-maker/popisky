"""2.0.0: hlášení problému z aplikace – diagnostika přes soukromou sdílenou databázi ke správcům."""
import zipfile
import pytest
from conftest import N
from popisky import synchronizace as Y, hlaseni as HL, server
from test_19_synchronizace import gh, dva, _prepni, SKLAD  # noqa: F401


def test_bez_sdileni_jen_soubor():
    r = HL.odeslat("Nejdou čísla dresů")
    assert not r["odeslano"] and r["nazev"].endswith(".zip")
    with zipfile.ZipFile(r["soubor"]) as z:
        assert z.read("POPIS_PROBLEMU.txt").decode() == "Nejdou čísla dresů"
        vse = b"".join(z.read(n) for n in z.namelist())
    assert b"github_pat_" not in vse


def test_hlaseni_dojde_ke_spravci(dva):
    r = HL.odeslat("Kontrola se zasekla", s_fotkami=False)            # Lukáš hlásí
    assert r["odeslano"]
    s = dva.soubory()
    assert any(c.startswith("hlaseni/") and c.endswith(".zip") for c in s)
    assert any(c.startswith("hlaseni/") and c.endswith(".json") for c in s)
    _prepni("lukas", "petr")
    Y.synchronizovat(lambda *_: None)                                  # Petr (správce) si stáhne seznam
    h = HL.seznam()
    assert len(h) == 1 and h[0]["kdo"] == "Lukáš Kaboň" and h[0]["popis"] == "Kontrola se zasekla"
    assert server._k_vyrizeni() >= 1
    cil = HL.stahnout(h[0]["id"])
    with zipfile.ZipFile(cil) as z:
        assert "POPIS_PROBLEMU.txt" in z.namelist() and "system.json" in z.namelist()
    HL.vyrizeno(h[0]["id"])
    assert not HL.seznam() and not any(c.startswith("hlaseni/") for c in dva.soubory())
    Y.synchronizovat(lambda *_: None)
    assert not HL.seznam()


def test_poskozene_meta_se_ignoruje(dva):
    import json
    dva_soubory = {"hlaseni/x-../../a.json": json.dumps({"id": "../../a", "kdy": "2026"}).encode()}
    p = Y.over_pristup(N.nacti_nastaveni()["SDILENI_REPO"])
    Y.zapis_do_repa(p["repo"], p["vetev"], dva_soubory, "test")
    Y.synchronizovat(lambda *_: None)
    assert HL.seznam() == []
