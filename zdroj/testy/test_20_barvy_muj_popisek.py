"""Barvy dresů (vlastní, učení z fotek) a vlastní výchozí popisek fotografa z .XMP."""
import json, shutil
import numpy as np, pytest
from conftest import N, DATA, DL, akce
from popisky import dresy, pm, sprava as S
from popisky.zpracovani import Popisovac
from popisky.metadata import ExifTool

UPL = "/mnt/user-data/uploads/c9c9f4ba-Popisek_defaul_pm.XMP"


def _pop(tymy):
    for k in ("FC Baník Ostrava", "SK Slavia Praha"):
        if not S._najdi_klub(k):
            S.vytvor_klub(k)
    a = akce("zapas", tymy=tymy)
    return Popisovac(a, hlaseni=lambda *_: None)


def test_hex_a_nove_nazvy_barev():
    assert dresy.barva_na_rgb("#00968c") == (0, 150, 140)
    assert dresy.barva_na_rgb("tyrkysová") == (0, 150, 150)
    assert dresy.nejblizsi_nazev((10, 145, 150)) == "tyrkysová"
    assert dresy.rgb_na_hex((0, 150, 140)) == "#00968C"


def test_kapatko_ignoruje_odlesky_a_cislo():
    img = np.zeros((200, 200, 3), np.uint8); img[:] = (40, 30, 200)      # BGR = červený dres
    img[95:105, 95:105] = (255, 255, 255)                                # bílé číslo / odlesk
    r, g, b = dresy.barva_v_bode(img, 100, 100, polomer=12)
    assert r > 170 and g < 60 and b < 70


def test_automaticka_barva_se_nauci_z_jistych_hracu():
    hl = []
    p = _pop([("FC Baník Ostrava", ""), ("SK Slavia Praha", "")])
    p.hlaseni = hl.append
    try:
        assert all(c is None for _k, c in p.barvy_tymu())
        for _ in range(3):
            p.uc_barvu("FC Baník Ostrava", (235, 235, 238))
            p.uc_barvu("SK Slavia Praha", (205, 25, 35))
        p.uc_barvu("SK Slavia Praha", (30, 200, 30))                     # rozhodčí/reklama – medián ho přebije
        b = dict(p.barvy_tymu())
        assert dresy.urci_tym((220, 222, 225), list(b.items())) == "FC Baník Ostrava"
        assert dresy.urci_tym((180, 30, 40), list(b.items())) == "SK Slavia Praha"
        assert any("poznal z fotek" in h for h in hl)
    finally:
        p.zavri()
    # naučené barvy platí i pro další dávku stejné akce
    p2 = _pop([("FC Baník Ostrava", ""), ("SK Slavia Praha", "")])
    try:
        assert all(c is not None for _k, c in p2.barvy_tymu())
    finally:
        p2.zavri()


def test_spatne_zadana_barva_se_opravi():
    hl = []
    p = _pop([("FC Baník Ostrava", "modrá"), ("SK Slavia Praha", "červená")])
    p.hlaseni = hl.append
    try:
        for _ in range(4):
            p.uc_barvu("FC Baník Ostrava", (240, 240, 240))
        assert dict(p.barvy_tymu())["FC Baník Ostrava"] == (20, 70, 180)   # 4 vzorky – ještě se nepřebíjí
        p.uc_barvu("FC Baník Ostrava", (238, 238, 240))
        assert dict(p.barvy_tymu())["FC Baník Ostrava"][0] > 200             # 5 vzorků – opraveno na bílou
        assert any("jinou barvu" in h for h in hl)
        p.uc_barvu("Neznámý klub", (1, 2, 3))                               # cizí klub se ignoruje
        assert "Neznámý klub" not in p.vzorky_barev
    finally:
        p.zavri()


def test_akce_ulozi_vlastni_hex_barvu():
    S.vytvor_klub("FC Baník Ostrava")
    a = akce("hex", tymy=[("FC Baník Ostrava", "#00968C")])
    assert a.tymy == [("FC Baník Ostrava", "#00968C")]


# ------------------------------------------------------------------ můj výchozí popisek
def test_vychozi_popisek_je_lukasuv():
    m = pm.muj_popisek()
    assert not m["vlastni"] and m["popisek"].startswith("Popis akce, %DATUM%, %MESTO%.")
    assert m["format_jmena"] == "{jmeno} ({strana})" and m["zleva"] == "(zleva)"


@pytest.mark.skipif(not __import__("os").path.exists(UPL), reason="chybí šablona")
def test_kolega_nahraje_svou_sablonu():
    N.nastav_hodnotu("MOJE_ZDROJ", "")
    N.nastav_hodnotu("MOJE_AUTOR", "Jiný Fotograf")
    et = ExifTool()
    try:
        r = pm.import_sablony(__import__("pathlib").Path(UPL), et)
    finally:
        et.zavri()
    assert "Kopřivnice" in r["popisek"] and "%DATUM%" in r["popisek"]   # do akce se místo nemění
    m, dopl = pm.nastav_muj_popisek(r)
    assert m["vlastni"] and m["popisek"] == "Popis akce, %DATUM%, %MESTO%. [[Na snímku %JMENA%.]]"
    assert "mesto" not in m["pole"] and m["pole"].get("zeme") == "Česká republika"
    assert dopl == {"MOJE_ZDROJ": "Deník", "MOJE_PRAVA": "Lukáš Kaboň"}   # autora nepřepsal
    assert N.nacti_nastaveni()["MOJE_AUTOR"] == "Jiný Fotograf"
    assert pm.smaz_muj_popisek()["vlastni"] is False


def test_jina_zvyklost_kolegy():
    r = {"popisek": "%MESTO%, %DATUM% – Utkání extraligy. [[Na snímku %JMENA%.]]", "format_jmena": "{jmeno} ({klub})",
         "zleva": "zleva", "pole": {"mesto": "Třinec", "zdroj": "ČTK", "autor": "Petr", "prava": "ČTK"}}
    m, dopl = pm.nastav_muj_popisek(r)
    assert m["popisek"] == r["popisek"] and m["format_jmena"] == "{jmeno} ({klub})" and m["zleva"] == "zleva"
    assert set(dopl) <= {"MOJE_ZDROJ", "MOJE_AUTOR", "MOJE_PRAVA"}
    assert json.loads(pm.MUJ_POPISEK.read_text())["pole"] == {}
    pm.smaz_muj_popisek()
