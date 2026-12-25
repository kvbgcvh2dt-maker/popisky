"""Audit 9 V: příprava fotek na pozadí ve více vláknech (čtení + hledání tváří + otisky, každé vlákno s vlastní
kopií modelu). Výsledky musí být stejné jako s jedním vláknem, každá fotka se dekóduje právě jednou
a Zastavit nic nezasekne."""
import json
import time

import cv2
from conftest import N, DATA, osoba, akce
from popisky import zpracovani as Z
from popisky.tvare import TvarovyModel
from popisky.zpracovani import Popisovac, s_predcitanim


def _fotky(n=6):
    zdroje = ["two_people.jpg", "obama2.jpg", "biden.jpg", "hokej_lavicka.jpg", "hrac_pred_tribunou.jpg", "obama.jpg"]
    out = []
    for i in range(n):
        img = cv2.imread(str(DATA / zdroje[i % len(zdroje)]))
        f = N.VSTUP / f"f{i}.jpg"
        cv2.imwrite(str(f), cv2.convertScaleAbs(img, alpha=1.0, beta=2 * (i // len(zdroje))))
        out.append(f)
    return out


def _beh(a, soubory, vlaken, cteno):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    puv = p.nacti_obraz
    p.nacti_obraz = lambda f: (cteno.append(f.name), puv(f))[1]
    try:
        return [p.zpracuj(f, nanecisto=True, img=img) for f, img in s_predcitanim(soubory, p, vlaken=vlaken)]
    finally:
        p.zavri()


def _stav():
    out = {}
    for zp in sorted(N.ZAZNAMY.glob("*.json")):
        z = json.loads(zp.read_text(encoding="utf-8"))
        z.pop("cas", None)
        out[zp.name] = z
    return out


def _vycisti():
    for zp in N.ZAZNAMY.glob("*.json"):
        zp.unlink()
    (N.MEZIPAMET / "otisky_souboru.json").unlink(missing_ok=True)
    import shutil
    shutil.rmtree(Z.tvare_dir(), ignore_errors=True)
    Z._TVARE_PAMET.clear()


def test_vice_vlaken_stejny_vysledek(monkeypatch):
    osoba("Barack Obama", "Politici", DATA / "obama.jpg"); osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="Jednání. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    soubory = _fotky()
    hledani = []
    puv = TvarovyModel.najdi
    monkeypatch.setattr(TvarovyModel, "najdi", lambda self, img, *x, **k: (hledani.append(id(self.detektor)) if k.get("bez_otisku") else None) or puv(self, img, *x, **k))
    vysledky = {}
    for vl in (1, 2, 3):
        _vycisti()
        cteno, hledani[:] = [], []
        t = time.perf_counter()
        v = _beh(a, soubory, vl, cteno)
        print(f"{vl} vlákna: {time.perf_counter() - t:.2f} s")
        assert sorted(cteno) == sorted(f.name for f in soubory), cteno      # každá fotka přečtená jednou
        assert len(hledani) == len(soubory)                                  # tváře hledané jednou na fotku
        if vl > 1:
            assert len(set(hledani)) > 1                                     # ve vláknech s vlastním detektorem
        vysledky[vl] = ([(x["soubor"], x["jmena"], x["kontrola"], x["popisek"], x["osob"]) for x in v], _stav())
    assert vysledky[1] == vysledky[2] == vysledky[3]
    assert any(x[1] == ["Barack Obama", "Joe Biden"] or x[1] for x in vysledky[1][0])


def test_vice_vlaken_jde_prerusit():
    a = akce("Senát", popisek="%JMENA%", format_jmena="{jmeno}", skupiny=["vše"])
    soubory = _fotky(8)
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        t = time.perf_counter()
        for f, img in s_predcitanim(soubory, p, vlaken=2):
            assert img is not None and (img == p.nacti_obraz(f)).all()
            break
        assert time.perf_counter() - t < 30
    finally:
        p.zavri()


def test_predpocet_jen_kde_se_bude_rozpoznavat(monkeypatch):
    """Popsat po Načíst (záznam už je) nehledá tváře na pozadí zbytečně – zpracuj je nepotřebuje."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    soubory = _fotky(4)
    _beh(a, soubory, 2, [])
    hledani = []
    puv = TvarovyModel.najdi
    monkeypatch.setattr(TvarovyModel, "najdi", lambda self, img, *x, **k: (hledani.append(1) if k.get("bez_otisku") else None) or puv(self, img, *x, **k))
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = [p.zpracuj(f, nanecisto=False, img=img) for f, img in s_predcitanim(soubory, p, vlaken=2)]
    finally:
        p.zavri()
    assert all(v) and not hledani


def test_malo_fotek_bez_kopie_modelu(monkeypatch):
    """1–3 fotky (hlídání složky): bez kopií modelu pro vlákna – jen čtení na pozadí jako dřív."""
    a = akce("Senát", popisek="%JMENA%", format_jmena="{jmeno}", skupiny=["vše"])
    soubory = _fotky(3)
    kopie = []
    puv = Z._model_pro_vlakno
    monkeypatch.setattr(Z, "_model_pro_vlakno", lambda m: kopie.append(1) or puv(m))
    v = _beh(a, soubory, 2, [])
    assert all(v) and not kopie


def test_pocet_vlaken(monkeypatch):
    import os
    monkeypatch.setattr(os, "cpu_count", lambda: 2)
    assert Z.pocet_vlaken_predcitani() == 1           # malý stroj: jako dřív (jen čtení na pozadí)
    monkeypatch.setattr(os, "cpu_count", lambda: 10)
    assert Z.pocet_vlaken_predcitani() == 2
    monkeypatch.setenv("POPISKY_PREDCITANI", "3")
    assert Z.pocet_vlaken_predcitani() == 3
