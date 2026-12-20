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


def test_velka_pojmenovana_tvar_je_v_popisku():
    """Záznam ze 1.8.9: trenér poznaný podle tváře měl hlavni=False -> v Kontrole zeleně, ale do fotky se nezapsal."""
    import json
    from popisky.zpracovani import _velke_tvare_hlavni
    subj = [{"x": 1788, "hlavni": False, "osoba": "radim rulík", "typ": "tvar", "b": [0.45, 0.18, 0.19, 0.40], "tvar": True},
            {"x": 2416, "hlavni": False, "osoba": None, "b": [0.65, 0.44, 0.18, 0.39], "tvar": True, "ignorovat": True},
            {"x": 100, "hlavni": False, "osoba": "divák", "typ": "tvar", "b": [0.01, 0.1, 0.03, 0.05], "tvar": True}]
    _velke_tvare_hlavni(subj)
    assert subj[0]["hlavni"] and not subj[1]["hlavni"] and not subj[2]["hlavni"]     # malá tvář v pozadí zůstane mimo


def test_rychle_novy_clovek_enterem(port):
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    shutil.copy(DATA / "obama.jpg", N.VSTUP / "a.jpg")
    zid = p.zpracuj(N.VSTUP / "a.jpg", znovu=True)["id"]
    p.zavri()
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
        pg.click("nav a[data-p='kontrola']"); pg.wait_for_timeout(400)
        pg.evaluate(f"()=>{{kOtevri('{zid}')}}"); pg.wait_for_timeout(900)
        pg.locator("#kFoto .ram").first.click(); pg.wait_for_timeout(600)
        pg.fill("#kHledat", "Jindřich Abdul"); pg.wait_for_timeout(200)
        assert "Přidat nového člověka „Jindřich Abdul“" in pg.inner_text("#kVysl")
        pg.press("#kHledat", "Enter"); pg.wait_for_timeout(1500)
        b.close()
    from popisky.databaze import Databaze
    o = Databaze().osoba("Jindřich Abdul")
    assert o and o.reference                                 # jméno i fotka tváře jsou v databázi
    assert "Jindřich Abdul" in K.detail(zid)["popisek"]
