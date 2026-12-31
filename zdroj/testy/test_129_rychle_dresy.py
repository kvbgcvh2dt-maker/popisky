"""Zrychlení u zápasů: přečtené dresy (Apple Vision) si program pamatuje a čte je předem na pozadí.
Výsledek musí být do puntíku stejný jako bez toho; nepovedené čtení se nikdy nezapamatuje."""
import json
import shutil
import threading
import zlib

import cv2
import numpy as np
import pytest
from conftest import N, DATA, osoba, akce
from popisky import cteni as C, dresy, kontrola as K, zpracovani as Z
from popisky.zpracovani import Popisovac, s_predcitanim


@pytest.fixture
def vision(monkeypatch):
    """Vision, která čte vždy totéž ze stejných pixelů (jako ta skutečná). volani = [(co, hlavní vlákno?)]"""
    volani = []
    hlavni = threading.get_ident()

    def postavy(img, m=1600):
        volani.append(("postavy", threading.get_ident() == hlavni))
        H, W = img.shape[:2]
        return [(W * .05, H * .1, W * .4, H * .85), (W * .5, H * .1, W * .4, H * .85)]

    def ocr(v, j=0.45):
        volani.append(("ocr", threading.get_ident() == hlavni))
        c = zlib.crc32(np.ascontiguousarray(v).data)
        return {"cisla": [(str(c % 20 + 1), 0.8)] if c % 2 else [], "slova": [], "texty": [str(c % 1000)]}
    monkeypatch.setattr(dresy, "DOSTUPNE", True)
    monkeypatch.setattr(dresy, "_najdi_postavy", postavy)
    monkeypatch.setattr(dresy, "_precti_vse", ocr)
    dresy.reset_stavu()
    yield volani
    dresy.reset_stavu()


def _zapas():
    osoba("Barack Obama", "Hokej", DATA / "obama.jpg")
    N.SOUPISKY.mkdir(parents=True, exist_ok=True)
    for klub, od in (("HC Modří", 1), ("HC Bílí", 8)):
        (N.SOUPISKY / f"{klub}.csv").write_text("číslo;jméno\n" + "\n".join(
            f"{c};Hráč {klub[3:]}{chr(96 + c)}" for c in range(od, od + 13)), encoding="utf-8")
    return akce("Zápas", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Hokej"],
                tymy=[("HC Modří", "modrá"), ("HC Bílí", "bílá")], dresy=True)


def _fotky(n=6):
    zdroje = ["two_people.jpg", "obama2.jpg", "biden.jpg", "hokej_lavicka.jpg", "hokej_zada.jpg", "obama.jpg"]
    out = []
    for i in range(n):
        f = N.VSTUP / f"f{i}.jpg"
        shutil.copy(DATA / zdroje[i % len(zdroje)], f)
        out.append(f)
    return out


def _beh(a, soubory, vlaken=1, znovu=False):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        for f, img in s_predcitanim(soubory, p, znovu=znovu, vlaken=vlaken):
            assert p.zpracuj(f, znovu=znovu, nanecisto=True, img=img)
    finally:
        p.zavri()


def _stav():
    """Záznamy bez času a bez posledních bitů otisku tváře (ty se liší i mezi dvěma běhy téhož programu)."""
    out = {}
    for zp in sorted(N.ZAZNAMY.glob("*.json")):
        z = json.loads(zp.read_text(encoding="utf-8"))
        z.pop("cas")
        for s in z["subjekty"]:
            s.pop("e", None)
        out[zp.stem] = z
    return out


def _vycisti():
    shutil.rmtree(N.ZAZNAMY, ignore_errors=True)
    N.ZAZNAMY.mkdir(parents=True, exist_ok=True)
    for d in (Z.tvare_dir(), C.slozka()):
        shutil.rmtree(d, ignore_errors=True)
    for f in list(N.MEZIPAMET.glob("barvy-*.json")) + [N.MEZIPAMET / "otisky_souboru.json"]:
        f.unlink(missing_ok=True)


def test_prepocet_necte_dresy_znovu_a_dopadne_stejne(vision, monkeypatch):
    a = _zapas()
    soubory = _fotky()
    _beh(a, soubory)
    prvni = _stav()
    assert any(s.get("c") for z in prvni.values() for s in z["subjekty"])            # čísla se opravdu čtou
    assert any(z["kontrola"] for z in prvni.values())
    barvy = Z.soubor_barev("Zápas").read_bytes()         # barvy dresů se učí i při přepočtu – oba začnou stejně
    vision.clear()
    dekodovano = []
    puv = Popisovac.nacti_obraz
    monkeypatch.setattr(Popisovac, "nacti_obraz", staticmethod(lambda f: dekodovano.append(f) or puv(f)))
    assert K.prepocitej_akci("Zápas")
    s_pameti = _stav()
    assert not vision and not dekodovano                 # nic se nečetlo ani neotvíralo
    Z.soubor_barev("Zápas").write_bytes(barvy)
    shutil.rmtree(C.slozka())                            # bez mezipaměti = jako dřív: přečte se všechno znovu
    assert K.prepocitej_akci("Zápas")
    assert vision and dekodovano
    assert _stav() == s_pameti


def test_novy_clovek_se_po_oprave_najde_i_bez_cteni(vision):
    a = _zapas()
    _beh(a, _fotky(3))
    assert not any("Joe Biden" in str(z["popisek"]) for z in _stav().values())
    osoba("Joe Biden", "Hokej", DATA / "biden.jpg")
    vision.clear()
    K.prepocitej_akci("Zápas")
    assert any("Joe Biden" in str(z["popisek"]) for z in _stav().values())
    assert not vision


def test_cteni_predem_stejny_vysledek(vision):
    a = _zapas()
    soubory = _fotky()
    vysledky = {}
    for vl in (1, 2, 3):
        _vycisti()
        vision.clear()
        _beh(a, soubory, vlaken=vl)
        vysledky[vl] = (_stav(), json.loads(Z.soubor_barev("Zápas").read_text()) if Z.soubor_barev("Zápas").exists() else None,
                        sorted(c for c, _h in vision))
        if vl > 1:
            assert not [1 for _c, hlavni in vision if hlavni]           # hlavní vlákno už nemusí číst nic
    assert vysledky[1] == vysledky[2] == vysledky[3]                     # ani čtení není víc než dřív


def test_selhani_na_pozadi_nic_nepokazi(vision, monkeypatch):
    a = _zapas()
    soubory = _fotky()
    _beh(a, soubory)
    spravne = _stav()
    _vycisti()
    hlavni, dobre = threading.get_ident(), dresy._precti_vse

    def pada_na_pozadi(v, j=0.45):
        if threading.get_ident() != hlavni:
            raise RuntimeError("Vision")
        return dobre(v, j)
    monkeypatch.setattr(dresy, "_precti_vse", pada_na_pozadi)
    _beh(a, soubory, vlaken=2)
    assert _stav() == spravne
    assert dresy.PREDEM["vypnuto"] and dresy.STAV["selhani"] == 0 and not dresy.STAV["vypnuto"]


def test_nepovedene_cteni_se_nepamatuje(vision, monkeypatch):
    img = cv2.imread(str(DATA / "hokej_zada.jpg"))
    ct = C.Cteni("a" * 20, 1, img)
    dobre = dresy._precti_vse
    monkeypatch.setattr(dresy, "_precti_vse", lambda v, j=0.45: 1 / 0)
    assert ct.cti(["dres", 1], lambda: dresy.precti_dres(img))["texty"] == [] and not ct
    monkeypatch.setattr(dresy, "_precti_vse", dobre)
    assert ct.cti(["dres", 1], lambda: dresy.precti_dres(img))["texty"] and ct
    ct.uloz()
    assert C.Cteni("a" * 20, 1) and not C.Cteni("a" * 20, 2) and not C.Cteni("b" * 20, 1)      # jiné pixely = nic


def test_jina_verze_macos_cte_znovu(vision, monkeypatch):
    ct = C.Cteni("a" * 20, 1)
    ct.cti(["postavy"], lambda: [])
    ct.uloz()
    assert C.Cteni("a" * 20)
    monkeypatch.setattr(C, "_PODPIS", ["jiny"])
    assert not C.Cteni("a" * 20)


def test_zmenena_fotka_se_nepouzije(vision):
    img = cv2.imread(str(DATA / "hokej_zada.jpg"))
    ct = C.Cteni(Z.otisk_obrazu(img), None, lambda: cv2.flip(img, 1))
    with pytest.raises(ValueError):
        ct.obraz()
    assert (C.Cteni(Z.otisk_obrazu(img), None, lambda: img).obraz() == img).all()
