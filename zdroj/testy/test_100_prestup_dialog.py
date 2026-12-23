"""2.8.4: jednodušší přestup – dialog „Přestup…“ (z okna osoby i z lišty vybraných): nový klub, číslo s kontrolou
obsazenosti a volnými čísly, náhled kódu pro PM, potom Vrátit (původní klub i číslo)."""
import json, time
from conftest import N, DATA, osoba
from popisky import server, pm
from popisky.databaze import Databaze


def _cekej_toast(pg, text, limit=30):
    konec = time.time() + limit
    while time.time() < konec:
        if text in pg.inner_text("#toast"):
            return pg.inner_text("#toast")
        pg.wait_for_timeout(200)
    return pg.inner_text("#toast")


def _soup(k):
    return (N.SOUPISKY / f"{k}.csv").read_text(encoding="utf-8")


def test_prestup_dialog():
    from playwright.sync_api import sync_playwright
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    (N.SOUPISKY / "HC Domácí.csv").write_text("49;Jan Novák\n12;Petr Starý\n3;Ota Třetí\n", encoding="utf-8")
    (N.SOUPISKY / "HC Hosté.csv").write_text("7;Karel Rychlý\n8;Adam Osm\n", encoding="utf-8")
    z = pm.nacti_zkratky(); z.update({"HC Domácí": "V", "HC Hosté": "H"}); pm.uloz_zkratky(z)
    osoba("Jan Novák", "Hokej", DATA / "obama.jpg")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(700)
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(900)
            # z okna osoby
            pg.evaluate("()=>{editOsoba('Jan Novák')}"); pg.wait_for_timeout(900)
            pg.click("#dlg .pr-tl"); pg.wait_for_timeout(500)
            assert "Přestup hráče" in pg.inner_text("#dlg")
            assert pg.input_value("#dlg .pr-c") == "49"
            pg.click("#dlg .btn.pri"); pg.wait_for_timeout(400)        # bez klubu → okno zůstane, hláška
            assert pg.locator("#dlg #prKl").is_visible() and "Vyber nový klub" in pg.inner_text("#toast")
            pg.select_option("#prKl", "HC Hosté"); pg.fill("#dlg .pr-c", "7"); pg.wait_for_timeout(200)
            st = pg.inner_text("#dlg .pr-s")
            assert "č. 7 má Karel Rychlý" in st and "volná: 6, 9, 5, 10" in st, st
            pg.fill("#dlg .pr-c", "9"); pg.wait_for_timeout(200)
            assert "=V49= → =H9=" in pg.inner_text("#dlg .pr-s"), pg.inner_text("#dlg .pr-s")
            pg.click("#dlg .btn.pri")
            assert "Přestup hotový: 1" in _cekej_toast(pg, "Přestup hotový")
            o = Databaze().osoba("Jan Novák")
            assert (o.klub, o.cislo, o.kod) == ("HC Hosté", "9", "H9")
            assert "Jan Novák" not in _soup("HC Domácí")
            # Vrátit = zpět do Domácích s č. 49
            pg.click("#toast button")
            assert "vrácený" in _cekej_toast(pg, "vrácený")
            o = Databaze().osoba("Jan Novák")
            assert (o.klub, o.cislo, o.kod) == ("HC Domácí", "49", "V49")
            # hromadně z lišty vybraných: dva hráči, jeden bez čísla (trenér / realizační tým)
            pg.evaluate("()=>{nactiDb()}"); pg.wait_for_timeout(600)
            pg.evaluate("()=>{prestupDlg(['Petr Starý','Ota Třetí'])}"); pg.wait_for_timeout(500)
            assert "Přestup hráčů (2)" in pg.inner_text("#dlg")
            pg.select_option("#prKl", "HC Hosté")
            vst = pg.locator("#dlg .pr-c")
            vst.nth(0).fill("8"); pg.wait_for_timeout(200)
            assert "č. 8 má Adam Osm" in pg.inner_text("#dlg tr[data-i='0'] .pr-s")
            vst.nth(0).fill("12"); vst.nth(1).fill(""); pg.wait_for_timeout(200)
            assert "bez čísla" in pg.inner_text("#dlg tr[data-i='1'] .pr-s")
            pg.click("#dlg .btn.pri")
            assert "Přestup hotový: 2" in _cekej_toast(pg, "Přestup hotový")
            db = Databaze()
            assert (db.osoba("Petr Starý").klub, db.osoba("Petr Starý").cislo) == ("HC Hosté", "12")
            assert (db.osoba("Ota Třetí").klub, db.osoba("Ota Třetí").cislo) == ("HC Hosté", "")
            assert "12;Petr Starý" in _soup("HC Hosté") and "Ota" not in _soup("HC Domácí")
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
