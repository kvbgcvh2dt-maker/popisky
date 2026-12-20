"""Testy ve WebKitu (stejný engine jako okno aplikace na Macu) – chyby, které Chromium nemá."""
import pytest
import os
from conftest import N, DATA
from popisky import server, zapis as ZA
from playwright.sync_api import sync_playwright
def test_soupiska_dva_sloupce_hned_po_nacteni(monkeypatch):
    """Pravý sloupec (náhled kódů + zápis) musí být vedle tabulek hned, ne až po přepnutí stránky."""
    N.nastav_hodnotu("PRUVODCE_HOTOVO","ano"); monkeypatch.setattr(ZA, "extrahuj_slova", lambda c: ([], "test"))
    monkeypatch.setattr(ZA, "navrh", lambda s: {"tymy":[{"tym":"A","nazev":"FC Baník Ostrava","predpona":"o","pripona":"z Ostravy","lide":[{"cislo":"16","jmeno":"Jan Laštůvka","post":"","kod":"o16","zahrnout":True}]}],"info":{}})
    srv,port=server.spust_server(0)
    with sync_playwright() as pw:
        try:
            b=pw.webkit.launch()
        except Exception:
            pytest.skip("WebKit pro Playwright není nainstalovaný")
        pg=b.new_page(viewport={"width":1800,"height":1000}); ch=[]; pg.on("pageerror",lambda e: ch.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
        pg.click("nav a[data-p='zapis']"); pg.wait_for_timeout(400)
        pg.set_input_files("#zpSoubor", str(DATA/"two_people.jpg")); pg.wait_for_timeout(1500)
        sl = lambda: pg.evaluate("getComputedStyle(document.querySelector('.zp-prace')).gridTemplateColumns")
        po_nacteni = sl()
        pg.click("nav a[data-p='nastaveni']"); pg.wait_for_timeout(500); pg.click("nav a[data-p='zapis']"); pg.wait_for_timeout(500)
        po_prepnuti = sl()
        assert len(po_nacteni.split()) == 2 and po_nacteni == po_prepnuti
        assert not ch, ch
        b.close()
    srv.shutdown()


def test_vsechny_stranky_bez_chyb_rozlozeni():
    """Každá stránka ve WebKitu: žádná chyba JS, nic nepřetéká, tlačítka v řádku stejně vysoká, nic nevyčnívá z karty."""
    from conftest import osoba, akce
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano"); N.nastav_hodnotu("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())
    osoba("Barack Obama", "Politici", DATA / "obama.jpg"); akce("Zápas", popisek="Utkání. [[Na snímku %JMENA%.]]")
    audit = open(os.path.join(os.path.dirname(__file__), "audit_rozlozeni.js"), encoding="utf-8").read()
    srv, port = server.spust_server(0)
    with sync_playwright() as pw:
        try:
            b = pw.webkit.launch()
        except Exception:
            pytest.skip("WebKit pro Playwright není nainstalovaný")
        nalezy, ch = {}, []
        for sirka in (1280, 1600):
            pg = b.new_page(viewport={"width": sirka, "height": 900}); pg.on("pageerror", lambda e: ch.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            for s in ["popsat", "kontrola", "akce", "db", "zapis", "uceni", "statistiky", "nastaveni"]:
                pg.evaluate(f"ukaz('{s}')"); pg.wait_for_timeout(350)
                r = pg.evaluate(audit)
                if r:
                    nalezy[f"{sirka}/{s}"] = r
            pg.close()
        b.close()
    srv.shutdown()
    assert not ch, ch
    assert not nalezy, nalezy
