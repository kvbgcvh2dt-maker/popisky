from conftest import N
from popisky import server
def test_p():
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    srv, port = server.spust_server(0)
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 800})
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
        pg.click("nav a[data-p='kontrola']"); pg.wait_for_timeout(400)
        y0 = pg.evaluate("()=>document.querySelector('#kSeznam').getBoundingClientRect().y")
        pg.evaluate("()=>{const e=$('#kPrepocet');e.style.display='';e.textContent='🔎 Hledám na dalších fotkách… 5/7'}")
        y1 = pg.evaluate("()=>document.querySelector('#kSeznam').getBoundingClientRect().y")
        assert y0 == y1
        pg.screenshot(path="/tmp/prep.png")
        b.close()
    srv.shutdown()
