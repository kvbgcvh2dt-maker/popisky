"""Kontrola v okně: seznam, detail s rámečky, klik na tvář, nová osoba, uložení."""
import pytest
from playwright.sync_api import sync_playwright
from conftest import N, DATA, osoba, akce, do_vstupu, meta
from popisky import server
from popisky.zpracovani import Popisovac


@pytest.fixture(scope="module")
def adresa():
    srv, port = server.spust_server()
    yield f"http://127.0.0.1:{port}/"
    srv.shutdown()


def test_kontrola_v_okne(adresa):
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}")
    f, = do_vstupu(DATA / "two_people.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True); p.zpracuj(f); p.zavri()
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(bypass_csp=True, viewport={"width": 1280, "height": 820})
        chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.goto(adresa); pg.wait_for_timeout(800)
        assert pg.get_attribute("#badgeKon", "class").endswith("on")          # tečka u Kontroly
        pg.click("nav a[data-p=kontrola]"); pg.wait_for_selector("#kFotky .it")
        pg.wait_for_function("document.querySelector('#kFotky').innerText.includes('KONTROLA')", timeout=5000)   # seznam se může jednou překreslit
        pg.click("#kFotky .it"); pg.wait_for_selector("#kFoto .ram.p")
        assert pg.locator("#kFoto .ram").count() == 2 and "Barack Obama" in pg.inner_text("#kTvare")
        pg.click("#kFoto .ram.p"); pg.wait_for_selector("#kHledat")
        pg.click("text=Nový člověk"); pg.fill("#nJm", "Joe Biden"); pg.fill("#nSk", "Politici")
        pg.click("#kNovaUloz")
        pg.wait_for_function("document.querySelector('#kPopisek').textContent.includes('Joe Biden')", timeout=20000)
        assert pg.locator("#kFoto .ram.p").count() == 0
        assert pg.inner_text("#kPopisek") == "Na snímku (zleva) Barack Obama a Joe Biden."
        pg.click("#kDalsi"); pg.wait_for_selector("#kSeznam", state="visible")
        assert "Všechno je zkontrolované" in pg.inner_text("#kFotky")
        assert not chyby, chyby
        b.close()
    assert meta(f)["osoby"] == ["Barack Obama", "Joe Biden"]
