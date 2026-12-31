"""Problémové fotky se k hlášení přikládají samy – i po restartu programu, a opravdu dojdou ke správci."""
import json
import os
import time
import zipfile

import pytest
from conftest import N, DATA, akce
from popisky import diagnostika as DG, hlaseni as HL, server, synchronizace as Y
from test_19_synchronizace import gh, dva, _prepni  # noqa: F401


def _slozka(jmeno="zapas"):
    v = N.KOREN / jmeno
    v.mkdir(exist_ok=True)
    for f in v.iterdir():
        f.unlink()
    (v / "KAB_1.jpg").write_bytes((DATA / "two_people.jpg").read_bytes())       # neznámí lidé → ke kontrole
    return v


def _zpracuj(v):
    server.ULOHA.reset()
    server._popis_bez(akce("Zápas").nazev, v, znovu=True, hlidat=False, nanecisto=True)
    assert any(x.get("kontrola") for x in server.ULOHA.vysledky), server.ULOHA.vysledky


def _obsah(cesta):
    with zipfile.ZipFile(cesta) as z:
        return set(z.namelist()), {n: json.loads(z.read(n)) for n in z.namelist() if n.endswith(".json") and "/." not in n}


def test_po_restartu_se_fotky_prilozi():
    v = _slozka()
    _zpracuj(v)
    server.ULOHA.reset()                                    # restart / aktualizace: paměť je prázdná
    r = HL.odeslat("Nepozná hráče", list(server.ULOHA.vysledky), list(server.ULOHA.log), server.ULOHA.vstup)
    jmena, js = _obsah(r["soubor"])
    assert "fotky/KAB_1.jpg" in jmena and r["fotek"] == 1
    assert js["posledni_beh.json"]["slozka"] == str(v) and js["posledni_beh.json"]["log"] and "zaznamy.json" in js
    assert js["fotky/rozbor.json"]["KAB_1.jpg"]["duvod"].startswith("ke kontrole")


def test_bez_ulozeneho_behu_se_vezmou_zaznamy():
    """První hlášení po přechodu ze starší verze, která poslední zpracování na disk neukládala."""
    v = _slozka()
    _zpracuj(v)
    DG.POSLEDNI_BEH.unlink()
    server.ULOHA.reset()
    jmena, js = _obsah(DG.export())
    assert "fotky/KAB_1.jpg" in jmena and js["posledni_beh.json"]["slozka"] == str(v)


def test_presunuta_fotka_se_vypise():
    v = _slozka()
    _zpracuj(v)
    (v / "KAB_1.jpg").unlink()
    jmena, js = _obsah(DG.export(server.ULOHA.vysledky, [], v))
    assert not any(j.endswith(".jpg") for j in jmena)
    assert js["fotky/nenalezene.json"][0]["cesta"].endswith("KAB_1.jpg")


def test_stejne_nazvy_se_neprepisou(tmp_path):
    vys = []
    for d in ("a", "b"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "X.jpg").write_bytes((DATA / "biden.jpg").read_bytes())
        vys.append({"soubor": "X.jpg", "cesta": str(tmp_path / d / "X.jpg"), "osob": 0})
    jmena, js = _obsah(DG.export(vys, [], tmp_path))
    assert {"fotky/X.jpg", "fotky/X_2.jpg"} <= jmena and len(js["fotky/rozbor.json"]) == 2


def test_oznacena_fotka_prezije_chybu_i_ulozeni(dva, monkeypatch, tmp_path):
    f = tmp_path / "KAB_9.jpg"
    f.write_bytes((DATA / "biden.jpg").read_bytes())
    DG.oznac_fotku(f)
    DG.export()                                             # „Jen uložit soubor“
    puvodni = Y.zapis_do_repa
    monkeypatch.setattr(Y, "zapis_do_repa", lambda *a, **k: (_ for _ in ()).throw(OSError("síť")))
    with pytest.raises(OSError):
        HL.odeslat("x")
    monkeypatch.setattr(Y, "zapis_do_repa", puvodni)
    r = HL.odeslat("x")
    assert r["odeslano"] and r["fotek"] == 1 and not DG.OZNACENE.exists()
    DG.oznac_fotku(f)                                       # staré označení k novému hlášení nepatří
    stare = time.time() - 8 * 86400
    os.utime(DG.OZNACENE, (stare, stare))
    assert DG.pocet_fotek(DG.export()) == 0


def test_chyba_u_fotek_nezastavi_hlaseni(monkeypatch):
    monkeypatch.setattr(DG, "_problemove", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("disk")))
    r = HL.odeslat("Popis")
    assert r["fotek"] == 0
    with zipfile.ZipFile(r["soubor"]) as z:
        assert z.read("POPIS_PROBLEMU.txt").decode() == "Popis"


def test_z_okna_az_ke_spravci(dva):
    """Celá cesta: okno → server → sdílená databáze → správce si stáhne soubor s popisem i fotkou."""
    from playwright.sync_api import sync_playwright
    _zpracuj(_slozka())
    server.ULOHA.reset()
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.webkit.launch()
            s = b.new_page(viewport={"width": 1280, "height": 860})
            s.goto(f"http://127.0.0.1:{port}/")
            s.wait_for_selector("nav a[data-p='nastaveni']", state="visible")
            s.evaluate("nahlasitProblem()")
            assert s.locator("#kartaDiag input[type=checkbox]").count() == 0
            s.wait_for_selector("#diagFotky", state="visible")
            assert "kolegové se sdílením" in s.locator("#diagFotky").inner_text()
            s.fill("#hlPopis", "Nepozná brankáře")
            s.click("#btnHlaseni")
            s.locator("#diagStav", has_text="Přiložené fotky").wait_for(timeout=60000)
            assert "Přiložené fotky: 1." in s.locator("#diagStav").inner_text()
            if os.environ.get("SNIMEK"):
                s.locator("#kartaDiag").screenshot(path=os.environ["SNIMEK"])
            b.close()
    finally:
        srv.shutdown()
    _prepni("lukas", "petr")
    Y.synchronizovat(lambda *_: None)
    cil = HL.stahnout(HL.seznam()[0]["id"])
    with zipfile.ZipFile(cil) as z:
        assert z.testzip() is None and len(z.read("fotky/KAB_1.jpg")) > 10000
        assert z.read("POPIS_PROBLEMU.txt").decode() == "Nepozná brankáře"
