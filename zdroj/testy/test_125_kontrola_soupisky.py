"""Soupiska ze zápisu: hráč bez přečteného čísla se nezahodí a rychlá kontrola upozorní na chybějící a nejisté řádky."""
import copy
import os
import re
import shutil
import time

import pytest
from conftest import N, DATA
from popisky import zapis as Z, server, zapis_mobil as ZM
from test_120_zapis_z_mobilu import _kolega, _prohlizec_github, gh, web   # noqa: F401
from test_26_spravci_opravy import svet   # noqa: F401

HRACI = [("49", "HRADIL Dominik", "GK"), ("31", "ŠVEC Patrik", "GK"), ("38", "ZBOJ Jakub", "D"), ("93", "HOLUB Radek", "D"),
         ("4", "LESÁK Josef Filip", "D"), ("8", "DUBEN Patrik", "D"), ("79", "PAVLÍK Tomáš", "D"), ("6", "DRAHOŠ Alex", "D"),
         ("26", "PORTÁŠ Vojtěch", "D"), ("24", "ADAMÍK Jindřich", "F")]


def _slova(osm="8", bez=(), zvetseni=1.0):
    """Tabulka hokejového zápisu; osm = co OCR přečetlo místo osmičky, bez = které buňky jejího řádku nepřečetlo,
    zvetseni = fotka zabírá jen výřez zápisu (sloupce jsou dál od sebe)."""
    out, m = [], zvetseni

    def dej(t, x, y):
        y = 0.18 + (y - 0.18) * m
        out.append(Z._slovo(t, x * m, y - 0.006 * m, (x + 0.005 * len(t)) * m, y + 0.006 * m, 0))
    for x, t in ((0.04, "Domácí"), (0.08, "tým"), (0.10, "(A)"), (0.15, "HC"), (0.17, "VZOROV")):
        dej(t, x, 0.18)
    for i, (c, j, post) in enumerate(HRACI):
        y, o, x = 0.23 + 0.021 * i, c == "8", 0.06
        if o:
            c = osm
        slepene = o and len(c) > 2
        if c:
            dej(c, 0.045, y)
        if not (o and "jmeno" in bez):
            for w in j.split()[1:] if slepene else j.split():
                dej(w, x + (0.05 if slepene else 0), y)
                x += 0.005 * len(w) + 0.004
        if not (o and "reg" in bez):
            dej(f"08165919{i:02d}", 0.19, y)
            dej(post, 0.25, y)
    return out


@pytest.mark.parametrize("zvetseni", [1.0, 2.0, 3.4])
@pytest.mark.parametrize("ocr,bez,typ", [("", (), "cislo"), ("B", (), "odhad"), ("", ("reg",), "cislo"), ("", ("jmeno",), "prazdny"),
                                         ("", ("jmeno", "reg"), "prazdny"), ("8", ("jmeno", "reg"), "jmeno")])
def test_nezalezi_na_vyrezu(zvetseni, ocr, bez, typ):
    """2.9.7 měřila sloupce zlomkem šířky fotky: u fotky zblízka byla registrace „moc daleko“ a hráč zmizel."""
    t = _tym(ocr, bez, zvetseni)
    assert t["radku"] == 10 == len(t["lide"]) and t["pozor"] == []
    p = [o for o in t["lide"] if o.get("pozor")]
    assert len(p) == 1 and p[0]["pozor"]["typ"] == typ and p[0]["por"] == 5       # na svém místě podle zápisu
    if typ == "prazdny":
        assert p[0]["pozor"] == {"typ": "prazdny", "po": "4", "pred": "79"} and not p[0]["zahrnout"] and not p[0]["jmeno"]


def _tym(*a, **k):
    return Z.navrh(_slova(*a, **k))["tymy"][0]


def _duben(t):
    return next((o for o in t["lide"] if "Duben" in o["jmeno"]), None)


@pytest.mark.parametrize("ocr,cislo,pozor", [("8", "8", None), ("8.", "8", None), ("8DUBEN", "8", None), ("B", "8", "odhad"),
                                             ("S", "", "cislo"), ("", "", "cislo"), ("4", "", "dvakrat")])
def test_hrac_bez_cisla_zustane(ocr, cislo, pozor):
    t = _tym(ocr)
    o = _duben(t)
    assert o["cislo"] == cislo and (o.get("pozor") or {}).get("typ") == pozor
    assert o["zahrnout"] == bool(cislo) and o["kod"] == t["predpona"] + cislo      # bez čísla nejde nic do PM
    cisla = [x["cislo"] for x in t["lide"]]                                       # brankáři, čísla vzestupně, bez čísla na konci
    assert cisla == ["31", "49", "4", "6"] + ["8"] * bool(cislo) + ["24", "26", "38", "79", "93"] + [""] * (not cislo)
    assert t["radku"] == 10 == len(t["lide"]) and t["pozor"] == []


@pytest.mark.parametrize("bez", [("jmeno",), ("jmeno", "reg")])
def test_cely_radek_chybi(bez):
    t = _tym("", bez=bez)
    assert _duben(t) is None and t["radku"] == 10 == len(t["lide"])              # prázdný řádek k doplnění
    assert [o["pozor"] for o in t["lide"] if not o["cislo"]] == [{"typ": "prazdny", "po": "4", "pred": "79"}]


def test_nahradnici_ani_prazdna_tabulka_nejsou_chyba():
    s = [w for w in _slova("", bez=("jmeno", "reg"))]
    s.append(Z._slovo("Náhradníci", 0.05, 0.329, 0.1, 0.341, 0))
    t = Z.navrh(s)["tymy"][0]
    assert t["pozor"] == [] and len(t["lide"]) == t["radku"] == 9
    assert Z.navrh([])["tymy"] == []


def _klub(radky):
    N.SOUPISKY.mkdir(parents=True, exist_ok=True)
    (N.SOUPISKY / "HC Vzorov.csv").write_text("cislo;jmeno\n" + "".join(f"{c};{j}\n" for c, j in radky), encoding="utf-8")


def _databaze(**zmeny):
    r = []
    for c, j, _p in HRACI:
        pr, *kr = j.split()
        jm = " ".join(kr) + " " + pr.capitalize()
        r.append(zmeny.get("c" + c, (c, jm)))
    _klub(r)


def test_databaze_doplni_a_porovna():
    _databaze()
    assert _duben(_tym(""))["cislo"] == "8" and _duben(_tym(""))["pozor"] == {"typ": "z_db", "n": "8"} and _duben(_tym(""))["zahrnout"]
    assert "pozor" not in _duben(_tym("B"))                                         # odhad potvrdila databáze
    assert not any(o.get("pozor") for o in _tym()["lide"])
    _databaze(c8=("18", "Patrik Duben"), c79=("79", "Tomáš Pavlis"))
    p = {o["jmeno"]: o["pozor"] for o in _tym()["lide"] if o.get("pozor")}
    assert p == {"Patrik Duben": {"typ": "db_cislo", "n": "18"}, "Tomáš Pavlík": {"typ": "db_jmeno", "j": "Tomáš Pavlis"}}
    _klub([(str(50 + i), " ".join(j.split()[1:]) + " " + j.split()[0].capitalize()) for i, (_c, j, _p) in enumerate(HRACI)])
    t = _tym()
    assert t["pozor"] == [{"typ": "cisla", "n": 10}] and not any(o.get("pozor") for o in t["lide"])   # nová sezona: jedna věta


@pytest.mark.parametrize("soubor", ["zapis_fotbal.pdf", "zapis_hokej.jpg"])
def test_skutecne_zapisy(soubor):
    """Bez falešných upozornění, a když se u kteréhokoli hráče ztratí číslo, hráč nezmizí. A je to rychlé."""
    if soubor.endswith("jpg") and not shutil.which("tesseract"):
        pytest.skip("bez OCR")
    slova = Z.extrahuj_slova(DATA / soubor)[0]
    t0 = time.perf_counter()
    puvodni = Z.navrh(copy.deepcopy(slova))["tymy"]
    assert time.perf_counter() - t0 < 1
    for t in puvodni:
        assert t["pozor"] == [] and not any(o.get("pozor") for o in t["lide"]), t["nazev"]
        assert t["radku"] == sum(bool(o["cislo"]) for o in t["lide"])
    zkouseno = 0
    for i, w in enumerate(slova):
        if not re.fullmatch(r"\d{1,2}", w["t"]):
            continue
        nove = Z.navrh(slova[:i] + slova[i + 1:])["tymy"]
        for a, b in zip(puvodni, nove):
            if sum(bool(o["cislo"]) for o in b["lide"]) < a["radku"]:                 # tohle bylo číslo hráče
                zkouseno += 1
                assert b["radku"] == a["radku"], (w["t"], b["pozor"])
                assert b["pozor"] or any(o.get("pozor") for o in b["lide"]), w["t"]
    assert zkouseno >= 36


def test_druhe_cteni_radku():
    """Nepřečtený řádek se vyřízne z fotky a přečte znovu; ostatní slova zůstanou a bez chyby se nečte nic."""
    import cv2
    from popisky import zapis_kontrola as ZK
    img, volano = cv2.imread(str(DATA / "zapis_hokej.jpg")), []
    if not shutil.which("tesseract"):
        pytest.skip("bez OCR")
    slova = Z._tesseract(DATA / "zapis_hokej.jpg")

    def cti(png):
        volano.append(1)
        f = N.MEZIPAMET / "vyrez.png"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(png)
        return Z._tesseract(f)
    assert ZK.docti(slova, lambda p: img, cti) is slova and not volano
    puvodni = {t["tym"]: {o["cislo"]: o["jmeno"] for o in t["lide"] if o["cislo"]} for t in Z.navrh(slova)["tymy"]}
    obnoveno = 0
    for c in ("30", "51", "12", "28"):
        i = next(i for i, w in enumerate(slova) if w["t"] == c)
        y = (slova[i]["y0"] + slova[i]["y1"]) / 2
        bez = [w for w in slova if not (w["x0"] < 0.42 and abs((w["y0"] + w["y1"]) / 2 - y) < 0.005)]
        assert sum(o.get("pozor", {}).get("typ") == "prazdny" for t in Z.navrh(bez)["tymy"] for o in t["lide"]) == 1
        volano.clear()
        nove = Z.navrh(ZK.docti(bez, lambda p: img, cti))["tymy"]
        assert len(volano) == 1 and all(t["radku"] == 21 for t in nove)
        for t in nove:
            mam = {o["cislo"]: o["jmeno"] for o in t["lide"] if o["cislo"]}
            assert all(mam[k] == v for k, v in puvodni[t["tym"]].items() if k != c)
            if c in puvodni[t["tym"]] and mam.get(c) == puvodni[t["tym"]][c]:
                obnoveno += 1
    assert obnoveno == 4


def test_cislice_podle_registraci():
    """Osamocená číslice bez OCR: vyškrtnu každé číslo zvlášť, dopsat se musí správné, nebo žádné jisté."""
    import cv2
    from popisky import zapis_kontrola as ZK
    if not shutil.which("tesseract"):
        pytest.skip("bez OCR")
    img, slova = cv2.imread(str(DATA / "zapis_hokej.jpg")), Z._tesseract(DATA / "zapis_hokej.jpg")
    radky = Z._radky(slova)
    hraci = Z._hraci(radky, Z._kotvy(radky), slova)
    assert len(hraci) == 42
    jistych = 0
    for h in hraci[::2]:
        bez = [w for w in slova if not (w["t"] == h["s"]["t"] and w["x0"] == h["s"]["x0"])]
        nove = ZK.docti(bez, lambda p: img, lambda png: [])                      # OCR ve druhém čtení nic nevrátí
        t = next(t for t in Z.navrh(nove)["tymy"] if t["tym"] == h["tym"])
        o = next(o for o in t["lide"] if o["por"] == [x["cislo"] for x in hraci if x["tym"] == h["tym"]].index(h["cislo"]))
        assert o["cislo"] == h["cislo"] or o["pozor"]["typ"] == "cislo", (h["cislo"], o)
        jistych += o["cislo"] == h["cislo"] and not o.get("pozor")
    assert jistych >= 18


def test_druhe_cteni_nic_nerozbije():
    slova = _slova("", bez=("jmeno", "reg"))
    vadny = lambda png: 1 / 0
    import numpy as np
    img = np.full((2000, 1400, 3), 255, np.uint8)
    assert Z._docti(slova, lambda p: img, vadny) is slova and Z._docti(slova, lambda p: None, vadny) == slova


def test_poradi_v_souboru_a_historii():
    from popisky import historie_soupisek as HS
    lide = [("T", "", "Karel Trenér", "trenér"), ("V10", "10", "Jan Deset", ""), ("V2", "2", "Petr Dva", ""),
            ("V31", "31", "Ivo Brána", "brankář"), ("V1", "1", "Ota Brána", "brankář")]
    tymy = [{"klub": "HC Vzorov", "predpona": "V", "pripona": "", "lide": [
        {"kod": k, "cislo": c, "jmeno": j, "post": p, "zahrnout": True} for k, c, j, p in lide]}]
    _k, pm, db, _n = Z.radky_souboru(tymy, jen_soubor={(0, 1)})
    assert [r.split("\t")[0] for r in pm] == ["V1", "V31", "V2", "V10", "T"]
    assert [r.split("\t")[0] for r in db] == ["V1", "V31", "V2", "T"]                 # nezaškrtnutý přestup (Deset) zůstal venku
    assert [o["kod"] for o in HS._ocisti_tymy(tymy)[0]["lide"]] == ["V1", "V31", "V2", "V10", "T"]
    tymy[0]["razeni"] = "zapis"                                                       # „Jako v zápisu“
    puvodni = [x[0] for x in lide]
    assert [r.split("\t")[0] for r in Z.radky_souboru(tymy)[1]] == puvodni
    h = HS._ocisti_tymy(tymy)[0]
    assert [o["kod"] for o in h["lide"]] == puvodni and h["razeni"] == "zapis"


def test_fotbal_brankari_nahore():
    A, B = Z.navrh(Z.extrahuj_slova(DATA / "zapis_fotbal.pdf")[0])["tymy"]
    for t, brankari in ((A, ["29", "31"]), (B, ["12", "23", "71"])):
        gk = [o["cislo"] for o in t["lide"] if o.get("brankar")]
        cisla = [int(o["cislo"]) for o in t["lide"] if o["cislo"]]
        assert gk == brankari
        n = len(gk)
        assert cisla[:n] == sorted(map(int, gk)) and cisla[n:] == sorted(cisla[n:])
        assert not any(o["post"] == "brankář" for o in t["lide"])                     # text pro PM se nemění


def test_v_okne():
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    r = Z.navrh(_slova(""))
    chybi = Z.navrh(_slova("", bez=("jmeno",)))
    srv, port = server.spust_server(0)
    snimky, chyby = os.environ.get("SNIMKY"), []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 950}, device_scale_factor=2)
            pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.click("nav a[data-p='zapis']")
            ukaz = """r=>{r.tymy.forEach(tm=>{tm.klub=tm.nazev; tm.lide.forEach(o=>o.suf=o.kod.slice(tm.predpona.length))}); ZP={kluby:[],...r}; zpKresli()}"""
            pg.evaluate(ukaz, r)
            text = lambda: pg.inner_text("#zpKontrola")
            assert "v zápisu 10 hráčů, na export 9" in text() and "Patrik Duben: číslo se nepřečetlo" in text()
            if snimky:
                pg.screenshot(path=f"{snimky}/kontrola-okno.png")
            pg.click("#zpKontrola [data-jdi]")
            assert pg.evaluate("document.activeElement.dataset.k+document.activeElement.dataset.oi") == "cislo9"
            pg.keyboard.type("8")
            assert "na export 10" in text() and "V6\tAlex Drahoš z Vzorova\nV8\tPatrik Duben" in pg.inner_text("#zpText")      # číslo hráče rovnou zapne
            pg.keyboard.press("Tab")
            assert "Počet hráčů sedí" in text() and "Duben" not in text() and pg.locator("#zpTymy tr.pozor").count() == 0
            pg.uncheck('#zpTymy input[data-oi="0"][data-k="zahrnout"]')
            assert "na export 9" in text() and "sedí" not in text()                                  # hlídá i pozdější odškrtnutí
            poradi = lambda: pg.eval_on_selector_all('#zpTymy input[data-k="cislo"]', "x=>x.map(i=>i.value)")
            assert poradi()[:4] == ["31", "49", "4", "6"]
            pg.click('[data-razeni="zapis"]')
            assert poradi() == [h[0] for h in HRACI] and pg.inner_text("#zpText").startswith("V49\t")   # 31 je odškrtnutá
            assert pg.evaluate("zpData()[0].razeni") == "zapis"
            if snimky:
                pg.screenshot(path=f"{snimky}/razeni-okno.png")
            pg.click('[data-razeni=""]'); assert poradi() == ["31", "49", "4", "6", "8", "24", "26", "38", "79", "93"]
            pg.evaluate(ukaz, chybi)
            assert "V zápisu mezi č. 4 a č. 79 se hráč nepřečetl" in text()
            pg.click("#zpKontrola [data-jdi]"); pg.keyboard.type("8")
            pg.fill('#zpTymy tr.pozor input[data-k="jmeno"]', "Patrik Duben"); pg.keyboard.press("Tab")
            assert "nepřečetl" not in text() and "Počet hráčů sedí" in text() and "V8\tPatrik Duben" in pg.inner_text("#zpText")
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()


def test_v_mobilu(gh, monkeypatch, web):   # noqa: F811
    from playwright.sync_api import sync_playwright
    odkaz, _d = _kolega(gh, monkeypatch)
    monkeypatch.setattr(Z, "extrahuj_slova", lambda c: (_slova(""), "test"))
    snimky, chyby = os.environ.get("SNIMKY"), []
    with sync_playwright() as p:
        b = p.webkit.launch()
        pg = b.new_context(**{**p.devices["iPhone 13"], "locale": "cs-CZ"}).new_page()
        pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.route("https://api.github.com/**", _prohlizec_github(gh))
        pg.goto(web + "zapis.html#" + odkaz.split("#")[1])
        pg.set_input_files("input[multiple]", DATA / "zapis_fotbal.pdf")
        pg.click("#odeslat"); pg.wait_for_selector("text=Čeká na Mac")
        assert ZM.stahni() == 1
        pg.click("[data-k]", timeout=15000)
        text = lambda: pg.inner_text("#kontrola")
        assert "v zápisu 10 hráčů, na export 9" in text() and "Patrik Duben: číslo se nepřečetlo" in text()
        if snimky:
            pg.screenshot(path=f"{snimky}/kontrola-mobil.png")
        pg.click("#kontrola .upoz")
        assert pg.evaluate("document.activeElement.className") == "c"
        pg.keyboard.type("8"); pg.keyboard.press("Tab")
        assert "Počet hráčů sedí" in text() and pg.locator(".hrac.pozor").count() == 0 and pg.locator(".hrac.vyp").count() == 0
        cisla = lambda: pg.eval_on_selector_all(".hrac .c", "x=>x.map(i=>i.value)")
        assert cisla()[:3] == ["31", "49", "4"]
        pg.click("#kRazeni"); assert cisla() == [h[0] for h in HRACI] and "Jako v zápisu" in pg.inner_text("#kRazeni")
        pg.click("#kRazeni"); assert cisla() == ["31", "49", "4", "6", "8", "24", "26", "38", "79", "93"]
        assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not chyby, chyby
        b.close()
