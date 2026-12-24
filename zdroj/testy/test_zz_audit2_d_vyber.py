"""Audit 2 (D): výběr v Databázi jako ve Finderu – po psaní do hledání a kliku do seznamu jde ⌘A / Esc / Delete
na seznam (ne do pole hledání); klik do prázdného místa výběr zruší. Skupiny: změna se propíše i do STAV
(Učení, Kontrola, Upravit popisek nabízejí aktuální skupiny)."""
from conftest import N, DATA, osoba
from popisky import server


def _start():
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    return server.spust_server(0)


def test_cmd_a_po_hledani_a_klik_do_prazdna():
    from playwright.sync_api import sync_playwright
    for j in ("Anna Prvni", "Bara Druha", "Cyril Treti"):
        osoba(j, "Politici", DATA / "obama.jpg")
    srv, port = _start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(900)
            pg.fill("#fHledat", "a"); pg.wait_for_timeout(300)
            bb = pg.locator("#dbOsoby").bounding_box()
            pg.mouse.click(bb["x"] + bb["width"] - 10, bb["y"] + bb["height"] - 5); pg.wait_for_timeout(200)
            assert pg.evaluate("document.activeElement.id") != "fHledat"
            pg.keyboard.press("Meta+a"); pg.wait_for_timeout(200)
            assert pg.evaluate("VYBER.size") == pg.evaluate("OS_SEZNAM.length") > 0
            assert pg.input_value("#fHledat") == "a"                       # hledání zůstalo
            pg.mouse.click(bb["x"] + bb["width"] - 10, bb["y"] + bb["height"] - 5); pg.wait_for_timeout(200)
            assert pg.evaluate("VYBER.size") == 0                            # klik do prázdna = zrušit výběr
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()


def test_prejmenovani_skupiny_obnovi_stav():
    from playwright.sync_api import sync_playwright
    osoba("Anna Prvni", "Politici", DATA / "obama.jpg")
    srv, port = _start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(800)
            pg.evaluate("()=>prepniTab('skupiny')"); pg.wait_for_timeout(300)
            pg.click('#dbSkupiny tr[data-s="Politici"] button[data-a="ren"]'); pg.wait_for_timeout(300)
            pg.fill("#dlgIn", "Poslanci"); pg.keyboard.press("Enter"); pg.wait_for_timeout(1200)
            sk = pg.evaluate("STAV.skupiny")
            assert "Poslanci" in sk and "Politici" not in sk, sk
            b.close()
    finally:
        srv.shutdown()
