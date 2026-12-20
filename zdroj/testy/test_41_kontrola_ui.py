"""1.8.5: Kontrola z klávesnice – Enter = v pořádku a další fotka, Esc = zpět; klik mimo tvář = přidat člověka."""
import shutil
import pytest
from conftest import N, DATA, osoba, akce
from popisky import server, kontrola as K
from popisky.zpracovani import Popisovac


@pytest.fixture
def port():
    srv, p = server.spust_server(0)
    yield p
    srv.shutdown()


def test_klavesy_a_pridani(port):
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    ids = []
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    for n in ("a.jpg", "b.jpg"):
        shutil.copy(DATA / "two_people.jpg", N.VSTUP / n)
        ids.append(p.zpracuj(N.VSTUP / n, znovu=True)["id"])
    p.zavri()
    assert all(K.detail(i)["kontrola"] for i in ids)
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 950})
        chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(1000)
        pg.click("nav a[data-p='kontrola']"); pg.wait_for_timeout(600)
        pg.evaluate(f"()=>{{kOtevri('{ids[0]}')}}"); pg.wait_for_timeout(900)
        assert pg.is_visible("#kDetail")
        # klik do prázdného místa fotky otevře „Kdo je to?“ pro nového člověka
        box = pg.locator("#kImg").bounding_box()
        pg.mouse.click(box["x"] + 8, box["y"] + box["height"] - 8); pg.wait_for_timeout(700)
        assert pg.is_visible("#kHledat")
        pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
        # Enter = fotka v pořádku a další
        pg.keyboard.press("Enter"); pg.wait_for_timeout(1500)
        assert not K.detail(ids[0])["kontrola"]
        assert pg.evaluate("()=>KDET.id") == ids[1]
        # Esc = zpět na seznam
        pg.keyboard.press("Escape"); pg.wait_for_timeout(600)
        assert not pg.is_visible("#kDetail") and pg.is_visible("#kSeznam")
        assert not chyby, chyby
        b.close()


def test_tlacitko_na_stejnem_miste_a_kod(port):
    """„Fotka je v pořádku“ je nahoře vpravo vždy na stejném místě (málo i hodně lidí); u hráče je kód z PM."""
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    (N.SOUPISKY / "HC Domácí.csv").write_text("cislo;jmeno\n44;Barack Obama\n", encoding="utf-8")
    from popisky.pm import uloz_zkratky
    uloz_zkratky({"HC Domácí": "V"})
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    ids = []
    for n, f in (("a.jpg", "two_people.jpg"), ("b.jpg", "hokej_fanousci.jpg")):
        shutil.copy(DATA / f, N.VSTUP / n)
        ids.append(p.zpracuj(N.VSTUP / n, znovu=True)["id"])
    p.zavri()
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
        pg.click("nav a[data-p='kontrola']"); pg.wait_for_timeout(500)
        polohy = []
        for i in ids:
            pg.evaluate(f"()=>{{kOtevri('{i}')}}"); pg.wait_for_timeout(900)
            polohy.append(pg.locator(".k-akce .btn.pri").bounding_box())
        assert abs(polohy[0]["y"] - polohy[1]["y"]) < 2 and abs(polohy[0]["x"] - polohy[1]["x"]) < 2
        pg.evaluate(f"()=>{{kOtevri('{ids[0]}')}}"); pg.wait_for_timeout(900)
        assert "Barack Obama (V44)" in pg.inner_text("#kTvare")
        b.close()
