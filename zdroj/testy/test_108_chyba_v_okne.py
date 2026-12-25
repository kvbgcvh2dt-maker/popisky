"""2.8.9: hláška při otevřeném okně je vidět přímo v okně (dřív byla pod oknem a Uložit „nic nedělal“);
přejmenování na jméno, které už v databázi je, rovnou nabídne sloučení."""
from conftest import N, osoba, DATA
from popisky.databaze import Databaze


def test_hlaska_v_okne_a_slouceni():
    from playwright.sync_api import sync_playwright
    from popisky import server
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    osoba("Jan Novak", "Politici", DATA / "biden.jpg")
    osoba("Petr Svoboda", "Politici", DATA / "obama.jpg")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.webkit.launch(); pg = b.new_page(viewport={"width": 1300, "height": 850})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
            pg.evaluate("()=>{ukaz('db'); otevriOsobu('Jan Novak')}"); pg.wait_for_timeout(900)
            pg.evaluate("toast('Zkušební chyba')"); pg.wait_for_timeout(200)
            assert pg.inner_text("#dlg .dlg-hlaska") == "Zkušební chyba"
            assert pg.evaluate("+getComputedStyle($('#toast')).zIndex") > pg.evaluate("+getComputedStyle($('#ovl')).zIndex||0")
            pg.fill("#eJm", "Petr  Svoboda")
            pg.locator("#dlg .btns .btn.pri").click(); pg.wait_for_timeout(800)
            assert "už v databázi je" in pg.inner_text("#dlg")
            pg.locator("#dlg .btns .btn.pri").click(); pg.wait_for_timeout(1500)
            db = Databaze()
            assert "jan novak" not in db.osoby and len(db.osoba("Petr Svoboda").reference) == 2
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
