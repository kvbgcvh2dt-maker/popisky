"""2.8.1: Databáze – výběr jako ve Finderu (⌘/Shift-klik, laso, ⌘A, Esc, Delete) a sport klubu se propíše hráčům."""
import json, urllib.request
from conftest import N, DATA, osoba, hlavicky_aplikace
from popisky import server
from popisky.databaze import Databaze


def _start():
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    return server.spust_server(0)


def test_sport_klubu_propise_hracum():
    osoba("Jan Fotbalista", "Ostatni", DATA / "obama.jpg")
    (N.SOUPISKY / "FC Test.csv").write_text("9;Jan Fotbalista\n10;Petr Druhy\n", encoding="utf-8")
    srv, port = _start()
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/sprava", json.dumps({"op": "sport_klubu", "klub": "FC Test", "sport": "Fotbal"}).encode(), hlavicky_aplikace())
        r = json.loads(urllib.request.urlopen(req).read())
    finally:
        srv.shutdown()
    assert r.get("presunuto", 0) >= 1
    o = Databaze().osoba("Jan Fotbalista")
    assert o.skupina == "Fotbal" and o.klub == "FC Test" and o.reference      # i s fotkou


def test_vyber_mysi_a_klavesami():
    from playwright.sync_api import sync_playwright
    for j in ("Anna Prvni", "Bara Druha", "Cyril Treti", "David Ctvrty"):
        osoba(j, "Politici", DATA / "obama.jpg")
    for kl in ("HC Jedna", "HC Dva", "HC Tri"):
        (N.SOUPISKY / f"{kl}.csv").write_text("1;Hrac " + kl + "\n", encoding="utf-8")
    srv, port = _start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(700)
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(900)
            pg.evaluate("prepniTab('osoby')"); pg.wait_for_timeout(200)
            pocet = pg.evaluate("OS_SEZNAM.length")
            pg.locator("body").click(position={"x": 5, "y": 5})
            pg.keyboard.press("Meta+a"); pg.wait_for_timeout(200)
            assert pg.evaluate("VYBER.size") == pocet and pg.is_visible("#selbar")
            pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
            assert pg.evaluate("VYBER.size") == 0
            # ⌘-klik dvou řádků + Shift-klik rozsahu; běžný klik dál otevírá osobu
            rows = pg.locator("#dbOsoby tr[data-j], #dbOsoby .gk[data-j]")
            assert rows.count() >= 3
            if True:
                rows.nth(0).click(modifiers=["Meta"]); rows.nth(2).click(modifiers=["Shift"]); pg.wait_for_timeout(200)
                assert pg.evaluate("VYBER.size") == 3
                assert not pg.is_visible("#ovl.on")                    # nic se neotevřelo
                pg.keyboard.press("Delete"); pg.wait_for_timeout(300)
                assert pg.is_visible("#ovl.on")                        # potvrzení smazání
                pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
                pg.keyboard.press("Escape")
            # kluby: ⌘A, laso
            pg.evaluate("prepniTab('kluby')"); pg.wait_for_timeout(300)
            pg.keyboard.press("Meta+a"); pg.wait_for_timeout(200)
            assert pg.evaluate("KLVYBER.size") == 3 and pg.is_visible("#klSelbar")
            pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
            k = pg.locator("#dbKluby .kl[data-k]")
            a = k.nth(0).bounding_box(); c = k.nth(1).bounding_box()
            pg.mouse.move(a["x"] + 20, a["y"] + 60); pg.mouse.down()
            pg.mouse.move(c["x"] + 40, c["y"] + 80, steps=8); pg.mouse.up(); pg.wait_for_timeout(200)
            assert pg.evaluate("KLVYBER.size") == 2, pg.evaluate("[...KLVYBER]")
            assert not pg.is_visible("#ovl.on")                        # po lasu se neotevřela soupiska
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
