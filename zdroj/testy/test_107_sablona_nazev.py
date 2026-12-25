"""2.8.8: použití šablony u uloženého popisku převezme název šablony (Uložit nepřepíše původní popisek)."""
from conftest import N, akce
from popisky import server
from test_zz_audit2_d_prejmenovani import _api


def test_sablona_prevezme_nazev():
    from playwright.sync_api import sync_playwright
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    akce("Reportáž", popisek="Reportáž, %DATUM%.")
    srv, port = server.spust_server(0)
    try:
        r = _api(port, "/api/sablona", {"nazev": "Divadlo Mír - zkouška", "data": {"popisek": "Zkouška hry, %DATUM%."}})
        assert not r.get("_kod"), r
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
            pg.evaluate("()=>{$('#selAkce').value='Reportáž'; ukaz('akce')}"); pg.wait_for_timeout(300)
            pg.evaluate("()=>{try{upravAkci('Reportáž')}catch(e){}}"); pg.wait_for_timeout(700)
            if pg.evaluate("$('#aNazev').value") != "Reportáž":
                pg.evaluate("()=>{$('#aNazev').value='Reportáž'}")
            pg.evaluate("()=>{sablonaPouzij('Divadlo Mír - zkouška')}"); pg.wait_for_timeout(500)
            if pg.evaluate("!!document.querySelector('#dlg .btns .btn.pri')"):
                pg.click("#dlg .btns .btn.pri"); pg.wait_for_timeout(500)
            assert pg.evaluate("$('#aNazev').value") == "Divadlo Mír - zkouška"
            # vlastní neuložený název zůstane
            pg.evaluate("()=>{$('#aNazev').value='Moje nová akce'}")
            pg.evaluate("()=>{sablonaPouzij('Divadlo Mír - zkouška')}"); pg.wait_for_timeout(500)
            if pg.evaluate("!!document.querySelector('#dlg .btns .btn.pri')"):
                pg.click("#dlg .btns .btn.pri"); pg.wait_for_timeout(500)
            assert pg.evaluate("$('#aNazev').value") == "Moje nová akce"
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
