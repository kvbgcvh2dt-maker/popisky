"""1.8.12: po „Načíst a rozpoznat“ jde vše zahodit – do fotek se nic nezapíše, z Kontroly zmizí."""
import json
import shutil
import urllib.request
import pytest
from conftest import N, DATA, osoba, akce, meta, hlavicky_aplikace
from popisky import server, kontrola as K


@pytest.fixture
def port():
    srv, p = server.spust_server(0)
    yield p
    srv.shutdown()


def test_zrusit_nacteni(port):
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    for n, f in (("a.jpg", "two_people.jpg"), ("b.jpg", "obama2.jpg")):
        shutil.copy(DATA / f, N.VSTUP / n)
    pred = meta(N.VSTUP / "a.jpg")["popisek"]
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 950})
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(1000)
        pg.evaluate("()=>{$('#selAkce').value='Senát'; VSTUP=%s}" % json.dumps(str(N.VSTUP)))
        pg.evaluate("()=>spustit(true)"); pg.wait_for_timeout(6000)
        assert pg.is_visible("#dkZrusit")
        assert len(list(N.ZAZNAMY.glob("*.json"))) == 2
        pg.click("#dkZrusit"); pg.wait_for_timeout(300)
        pg.locator("#ovl button.red").last.click(); pg.wait_for_timeout(800)
        assert pg.inner_text("#res").strip() == "" and not pg.is_visible("#dalsiKroky")
        b.close()
    assert not list(N.ZAZNAMY.glob("*.json"))
    assert meta(N.VSTUP / "a.jpg")["popisek"] == pred
