from conftest import N
def test_ui_sloucit():
    from playwright.sync_api import sync_playwright
    from popisky import server
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    (N.SOUPISKY / "Vítkovice - hokej Extraliga muži (2).csv").write_text("cislo;jmeno\n11;Marek Kalus\n12;Samuel Kňažko\n", encoding="utf-8")
    (N.SOUPISKY / "HC Vítkovice Ridera.csv").write_text("cislo;jmeno\n11;Marek Kalus\n12;Samuel Kňažko\n27;Marek Hrivík\n", encoding="utf-8")
    srv, port = server.spust_server(0)
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
        chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(1200)
        pg.click("nav a[data-p='db']"); pg.wait_for_timeout(700)
        pg.evaluate("()=>{prepniTab('kluby')}")
        pg.wait_for_timeout(500)
        pg.screenshot(path="/tmp/kluby.png")
        pg.click("[data-pa]")
        pg.wait_for_timeout(400)
        pg.screenshot(path="/tmp/sluc.png")
        pg.locator("#ovl button.pri").last.click()
        pg.wait_for_timeout(1200)
        assert sorted(x.stem for x in N.SOUPISKY.glob("*.csv")) == ["HC Vítkovice Ridera"], chyby
        assert not chyby, chyby
        b.close()
    srv.shutdown()
