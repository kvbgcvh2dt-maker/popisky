"""Audit 9 V: mezipaměť tváří fotky. Po opravě v Kontrole běží přepočet („Hledám na dalších fotkách…“) –
už nalezené tváře se znovu nehledají ani nepočítají jejich otisky, jen se porovnají s aktualizovanou galerií.
Výsledek musí být stejný jako bez mezipaměti a mezipaměť musí zneplatnit změna fotky i modelu."""
import json
import shutil
import time

import cv2
import numpy as np
import pytest
from conftest import N, DATA, osoba, akce
from popisky import kontrola as K
from popisky import zpracovani as Z
from popisky.tvare import TvarovyModel
from popisky.zpracovani import Popisovac, s_predcitanim


@pytest.fixture
def pocitadla(monkeypatch):
    """Kolikrát se hledaly tváře ve fotce (najdi bez otisků) a kolikrát se fotka dekódovala."""
    c = {"najdi": 0, "dekodovani": 0}
    puv_najdi, puv_nacti = TvarovyModel.najdi, Popisovac.nacti_obraz

    def najdi(self, img, *a, **kw):
        if kw.get("bez_otisku"):
            c["najdi"] += 1
        return puv_najdi(self, img, *a, **kw)

    def nacti(soubor):
        c["dekodovani"] += 1
        return puv_nacti(soubor)
    monkeypatch.setattr(TvarovyModel, "najdi", najdi)
    monkeypatch.setattr(Popisovac, "nacti_obraz", staticmethod(nacti))
    return c


def _bez_mezipameti(monkeypatch):
    Z._TVARE_PAMET.clear()
    shutil.rmtree(Z.tvare_dir(), ignore_errors=True)
    monkeypatch.setattr(Z, "nacti_tvare", lambda *a, **k: None)
    monkeypatch.setattr(Z, "uloz_tvare", lambda *a, **k: None)


def _fotky():
    out = []
    two = cv2.imread(str(DATA / "two_people.jpg"))
    for i, (img, nazev) in enumerate([
            (cv2.resize(two, None, fx=3.2, fy=3.2, interpolation=cv2.INTER_CUBIC), "dva.jpg"),   # ~3600 px
            (cv2.imread(str(DATA / "biden.jpg")), "biden.jpg"),
            (cv2.imread(str(DATA / "obama2.jpg")), "obama.jpg"),
            (cv2.resize(cv2.flip(two, 1), None, fx=3.0, fy=3.0, interpolation=cv2.INTER_CUBIC), "dva2.jpg")]):
        f = N.VSTUP / nazev
        cv2.imwrite(str(f), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
        out.append(f)
    return out


def _nacist(a, soubory, nanecisto=True):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return [p.zpracuj(f, nanecisto=nanecisto, img=img) for f, img in s_predcitanim(soubory, p)]
    finally:
        p.zavri()


def _stav():
    """Všechno podstatné ze záznamů (bez času zpracování)."""
    out = {}
    for zp in sorted(N.ZAZNAMY.glob("*.json")):
        z = json.loads(zp.read_text(encoding="utf-8"))
        z.pop("cas", None)
        out[zp.name] = z
    return out


def _zaloha_zaznamu():
    return {zp.name: zp.read_bytes() for zp in N.ZAZNAMY.glob("*.json")}


def _obnov_zaznamy(zal):
    for zp in N.ZAZNAMY.glob("*.json"):
        zp.unlink()
    for n, b in zal.items():
        (N.ZAZNAMY / n).write_bytes(b)


def _priprava():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="Jednání. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    soubory = _fotky()
    _nacist(a, soubory)
    return a, soubory


def test_prepocet_stejny_jako_bez_mezipameti(pocitadla, monkeypatch):
    a, soubory = _priprava()
    zal = _zaloha_zaznamu()
    pred = _stav()
    assert sum(1 for z in pred.values() if K.ke_kontrole(z)) >= 3
    # „Kdo je to?“: fotograf přidá Bidena – přepočet ho najde na fotce biden.jpg
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    pocitadla.update(najdi=0, dekodovani=0)
    K.prepocitej_akci("Senát")
    s_mezipameti = _stav()
    assert pocitadla["najdi"] == 0, "tváře se při přepočtu hledaly znovu"
    assert pocitadla["dekodovani"] == 0, "nezměněné fotky se při přepočtu dekódovaly"
    assert any("Joe Biden" in (z.get("popisek") or "") for z in s_mezipameti.values())
    # tentýž přepočet bez mezipaměti (jako verze 2.8.7)
    _obnov_zaznamy(zal)
    _bez_mezipameti(monkeypatch)
    pocitadla.update(najdi=0, dekodovani=0)
    K.prepocitej_akci("Senát")
    assert pocitadla["najdi"] >= 3
    bez = _stav()
    assert s_mezipameti == bez


def test_nacist_znovu_stejne_a_bez_hledani(pocitadla, monkeypatch):
    a, soubory = _priprava()
    prvni = _stav()
    pocitadla.update(najdi=0, dekodovani=0)
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = [p.zpracuj(f, znovu=True, nanecisto=True, img=img) for f, img in s_predcitanim(soubory, p, True)]
    finally:
        p.zavri()
    assert pocitadla["najdi"] == 0 and pocitadla["dekodovani"] == len(soubory)   # náhledy potřebují obraz
    assert all(x for x in v)
    druhy = _stav()
    assert prvni == druhy


def test_zmena_fotky_zneplatni(pocitadla):
    a, soubory = _priprava()
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        # jen metadata (popisek v Photo Mechanicu): fotka se přečte, ale tváře jsou stejné pixely -> z mezipaměti
        p.et.zapis(soubory[0], popisek="Upraveno v PM")
        pocitadla.update(najdi=0, dekodovani=0)
        p.zpracuj(soubory[0], znovu=True, nanecisto=True)
        assert pocitadla == {"najdi": 0, "dekodovani": 1}
        # jiná fotka pod stejným názvem: hledá se znovu a výsledek odpovídá nové fotce
        cv2.imwrite(str(soubory[1]), cv2.resize(cv2.imread(str(DATA / "obama2.jpg")), None, fx=0.9, fy=0.9))
        pocitadla.update(najdi=0, dekodovani=0)
        v = p.zpracuj(soubory[1], znovu=True, nanecisto=True)
        assert pocitadla == {"najdi": 1, "dekodovani": 1}
        assert v["jmena"] == ["Barack Obama"]
    finally:
        p.zavri()


def test_stejny_otisk_jine_pixely(pocitadla):
    """Otisk obrazu bere jen každý 16. pixel – změna mimo mřížku se pozná podle CRC všech pixelů."""
    a = akce("Senát", popisek="%JMENA%", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        img = cv2.imread(str(DATA / "two_people.jpg"))
        p.tvare_fotky(img)
        img2 = img.copy()
        img2[1, 1] = 255 - img2[1, 1]
        assert Z.otisk_obrazu(img2) == Z.otisk_obrazu(img)
        pocitadla["najdi"] = 0
        p.tvare_fotky(img)
        assert pocitadla["najdi"] == 0
        p.tvare_fotky(img2)
        assert pocitadla["najdi"] == 1
    finally:
        p.zavri()


def test_zmena_modelu_a_smazana_mezipamet(pocitadla, monkeypatch):
    a = akce("Senát", popisek="%JMENA%", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        img = cv2.imread(str(DATA / "two_people.jpg"))
        prvni = p.tvare_fotky(img)
        pocitadla["najdi"] = 0
        z_pameti = p.tvare_fotky(img)
        assert pocitadla["najdi"] == 0
        for a_, b_ in zip(prvni, z_pameti):          # z mezipaměti přesně totéž (rámečky, body, otisky)
            assert a_["box"] == b_["box"] and a_["skore"] == b_["skore"] and a_["overeno"] == b_["overeno"]
            assert np.array_equal(a_["_f"], b_["_f"]) and np.array_equal(a_["emb"], b_["emb"])
            assert a_["pohled"] == b_["pohled"]
        # jiné nastavení detektoru (nový model se stejným id, jiný práh) -> hledá se znovu
        skore, merit = p.model.detektor.m.get("skore"), TvarovyModel.MERITKA
        monkeypatch.setitem(p.model.detektor.m, "skore", 0.75)
        p.tvare_fotky(img)
        assert pocitadla["najdi"] == 1
        # jiné konstanty detekce (nová verze programu)
        monkeypatch.setattr(TvarovyModel, "MERITKA", (1800, 900, 450))
        p.tvare_fotky(img)
        assert pocitadla["najdi"] == 2
        monkeypatch.setitem(p.model.detektor.m, "skore", skore)
        monkeypatch.setattr(TvarovyModel, "MERITKA", merit)
        p.tvare_fotky(img)
        assert pocitadla["najdi"] == 2                    # původní nastavení: zase z mezipaměti
        # smazaná mezipaměť (úklid, jiný disk): nevěří se ani kopii v paměti
        shutil.rmtree(Z.tvare_dir())
        pocitadla["najdi"] = 0
        p.tvare_fotky(img)
        assert pocitadla["najdi"] == 1
        # jiný model tváří: jiný podpis
        jiny = dict(p.model.rozpoznavac.m, id="jiny-model")
        monkeypatch.setattr(p.model.rozpoznavac, "m", jiny)
        assert p.model.podpis() != TvarovyModel().podpis()
    finally:
        p.zavri()


def test_publikum_a_popsat(pocitadla):
    """Publikum (otisky jen u pár tváří) se bez fotky přepočítat nedá -> dekóduje se, výsledek stejný.
    Po zápisu do fotky (Popsat) zná program novou velikost a čas změny – přepočet ji znovu nedekóduje."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Hokej", popisek="Zápas. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    shutil.copy(DATA / "hokej_fanousci.jpg", N.VSTUP / "fanousci.jpg")
    two = cv2.imread(str(DATA / "two_people.jpg"))
    cv2.imwrite(str(N.VSTUP / "dva.jpg"), two)
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v1 = p.zpracuj(N.VSTUP / "fanousci.jpg", znovu=True)
        v2 = p.zpracuj(N.VSTUP / "dva.jpg", znovu=True)                  # Popsat = zápis do fotky
        pocitadla.update(najdi=0, dekodovani=0)
        w1 = p.zpracuj(N.VSTUP / "fanousci.jpg", znovu=True)
        w2 = p.zpracuj(N.VSTUP / "dva.jpg", znovu=True)
    finally:
        p.zavri()
    assert v1["publikum"] and w1["publikum"]
    assert pocitadla["najdi"] == 0 and pocitadla["dekodovani"] == 1, pocitadla   # jen publikum
    for x, y in ((v1, w1), (v2, w2)):
        assert (x["jmena"], x["kontrola"], x["popisek"], x["osob"]) == (y["jmena"], y["kontrola"], y["popisek"], y["osob"])


def test_uklid_mezipameti():
    a = akce("Senát", popisek="%JMENA%", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        img = cv2.imread(str(DATA / "two_people.jpg"))
        for i in range(5):
            p.tvare_fotky(cv2.convertScaleAbs(img, alpha=1.0, beta=3 * i))
    finally:
        p.zavri()
    assert len(list(Z.tvare_dir().glob("*.json"))) == 5
    assert Z.uklid_tvari(3) == 2
    assert len(list(Z.tvare_dir().glob("*.json"))) == 3


def test_prepocet_vykon(monkeypatch):
    """Přepočet 4 fotek (~3600 px) po „Kdo je to?“: s mezipamětí aspoň 3× rychleji."""
    _priprava()
    zal = _zaloha_zaznamu()
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    Popisovac(akce("Senát", popisek="Jednání. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"]),
              hlaseni=lambda *_: None).zavri()                    # otisk Bidenovy fotky tváře předem (obě měření stejně)
    t = time.perf_counter()
    K.prepocitej_akci("Senát")
    s = time.perf_counter() - t
    _obnov_zaznamy(zal)
    _bez_mezipameti(monkeypatch)
    t = time.perf_counter()
    K.prepocitej_akci("Senát")
    bez = time.perf_counter() - t
    print(f"přepočet: bez mezipaměti {bez:.2f} s, s mezipamětí {s:.2f} s ({bez / s:.1f}×)")
    assert bez / s >= 3, (bez, s)
