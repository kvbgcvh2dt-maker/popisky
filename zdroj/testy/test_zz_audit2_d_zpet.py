"""Audit 2 (D): gesto zpět (historie okna) nesmí vrátit zastaralý editor popisku ani nechat viset dialog."""
import json, urllib.request
from conftest import N, akce, hlavicky_aplikace
from popisky import server


def _start():
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    return server.spust_server(0)


def _api(port, path, d):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(d).encode(), hlavicky_aplikace())
    return json.loads(urllib.request.urlopen(req).read())


def test_zpet_do_editoru_po_prejmenovani_klubu():
    from playwright.sync_api import sync_playwright
    (N.SOUPISKY / "HC Stary.csv").write_text("9;Jan Hrac\n", encoding="utf-8")
    akce("Zapas", popisek="Zapas", tymy=[("HC Stary", "bila")], dresy=True)
    srv, port = _start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.select_option("#selAkce", "Zapas")
            pg.click('nav a[data-p="akce"]'); pg.wait_for_timeout(900)
            assert pg.evaluate("[...document.querySelectorAll('#aTymy .tk')].map(s=>s.value)") == ["HC Stary"]
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(700)
            _api(port, "/api/sprava", {"op": "prejmenuj_klub", "stary": "HC Stary", "novy": "HC Novy"})
            pg.go_back(); pg.wait_for_timeout(1200)
            assert pg.evaluate("aktStranka()") == "akce"
            assert pg.evaluate("[...document.querySelectorAll('#aTymy .tk')].map(s=>s.value)") == ["HC Novy"]
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()


def test_zpet_z_otevreneho_dialogu_ho_zrusi():
    """Dialog zavřený gestem zpět = Zrušit (čekající akce skončí, nezůstane viset)."""
    from playwright.sync_api import sync_playwright
    srv, port = _start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(500)
            pg.evaluate("()=>{window._VYS='ceka'; potvrd('Opravdu?').then(v=>{window._VYS=v})}"); pg.wait_for_timeout(200)
            assert pg.is_visible("#ovl.on")
            pg.go_back(); pg.wait_for_timeout(500)
            assert not pg.is_visible("#ovl.on")
            assert pg.evaluate("window._VYS") is None            # vyřešeno jako Zrušit (undefined), ne „čeká“
            b.close()
    finally:
        srv.shutdown()


def test_esc_v_pruvodci_nerozbije_dalsi_dialogy():
    """Esc v úvodním průvodci = Přeskočit: další dialogy nesmí zůstat ve vzhledu průvodce (třída .tour)."""
    from playwright.sync_api import sync_playwright
    srv, port = _start()
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "")
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(1200)
            assert "tour" in pg.evaluate("document.querySelector('#dlg').className")
            pg.keyboard.press("Escape"); pg.wait_for_timeout(400)
            assert not pg.is_visible("#ovl.on")
            pg.evaluate("()=>{potvrd('x')}"); pg.wait_for_timeout(200)
            assert "tour" not in pg.evaluate("document.querySelector('#dlg').className")
            b.close()
        assert str(N.nacti_nastaveni()["PRUVODCE_HOTOVO"]).lower() in ("ano", "a", "yes", "1", "true")
    finally:
        srv.shutdown()


def test_esc_nezavre_dialog_behem_ukladani():
    """Dialog, který právě ukládá (tlačítka zakázaná), nesmí Esc zavřít – výsledek by se ztratil z očí."""
    from playwright.sync_api import sync_playwright
    srv, port = _start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.evaluate("""()=>{dialog('<h2>x</h2>',[{t:'OK',cls:'pri',v:1,fn:()=>new Promise(r=>setTimeout(r,1500))}])}""")
            pg.wait_for_timeout(150); pg.click("#dlg .btn.pri"); pg.wait_for_timeout(100)
            pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
            assert pg.is_visible("#ovl.on")
            pg.wait_for_timeout(1700)
            assert not pg.is_visible("#ovl.on")
            b.close()
    finally:
        srv.shutdown()
