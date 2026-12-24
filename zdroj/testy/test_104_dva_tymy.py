"""2.8.6: zápas = nejvýš dva týmy (UI i server)."""
from conftest import N
from popisky import server
from test_zz_audit2_d_prejmenovani import _api


def test_nejvys_dva_tymy():
    from playwright.sync_api import sync_playwright
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    for kl in ("Klub A", "Klub B", "Klub C"):
        (N.SOUPISKY / f"{kl}.csv").write_text("7;Jan Hrac\n", encoding="utf-8")
    srv, port = server.spust_server(0)
    try:
        r = _api(port, "/api/akce", {"nazev": "Zapas", "popisek": "x", "dresy": True,
                                     "tymy": [{"klub": "Klub A"}, {"klub": "Klub A"}, {"klub": "Klub B"}, {"klub": "Klub C"}]})
        assert not r.get("_kod"), r
        soubory = [f for f in N.AKCE.iterdir() if "Zapas" in f.name]
        assert soubory, list(N.AKCE.iterdir())
        a = N.nacti_akci(soubory[0])
        assert [t[0] for t in a.tymy] == ["Klub A", "Klub B"]
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page()
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.evaluate("ukaz('akce')"); pg.wait_for_timeout(300)
            pg.evaluate("()=>{$('#aTymy').innerHTML=''; pridejTym({klub:'Klub A'}); pridejTym({klub:'Klub B'}); pridejTym({klub:'Klub C'})}")
            assert pg.evaluate("$('#aTymy').children.length") == 2
            assert pg.evaluate("$('#aPridatTym').style.display") == "none"
            pg.evaluate("$('#aTymy .team .x').click()")
            assert pg.evaluate("$('#aPridatTym').style.display") == ""
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
