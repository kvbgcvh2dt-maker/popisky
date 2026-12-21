"""1.8.14: nový člověk z Kontroly dostane skupinu podle akce a v Databázi je nahoře jako NOVÝ k doplnění."""
import shutil
import pytest
from conftest import N, DATA, osoba, akce
from popisky import server, kontrola as K, sprava as S, nove
from popisky.zpracovani import Popisovac


@pytest.fixture
def port():
    srv, p = server.spust_server(0)
    yield p
    srv.shutdown()


def _hokej():
    (N.SOUPISKY / "HC Domácí.csv").write_text("cislo;jmeno\n11;Marek Kalus\n", encoding="utf-8")
    S.hromadne(["Marek Kalus"], {"skupina": "Hokej"})
    a = akce("Hokej Dom", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", tymy=[("HC Domácí", "")])
    shutil.copy(DATA / "obama.jpg", N.VSTUP / "a.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    zid = p.zpracuj(N.VSTUP / "a.jpg", znovu=True)["id"]
    p.zavri()
    return zid


def test_novy_clovek_skupina_a_znacka():
    zid = _hokej()
    assert K.detail(zid)["skupina_akce"] == "Hokej"
    K.uloz(zid, [{"i": 0, "co": "nova", "jmeno": "Jindřich Abdul", "data": {"skupina": ""}}])
    o = next(x for x in S.prehled()["osoby"] if x["jmeno"] == "Jindřich Abdul")
    assert o["skupina"] == "Hokej" and o["novy"]["akce"] == "Hokej Dom" and o["novy"]["fotka"] == "a.jpg"
    # úprava v Databázi značku zruší (přes server – stejně jako okno)
    S.uloz_osobu("Jindřich Abdul", {"jmeno": "Jindřich Abdul", "skupina": "Hokej"}, cast=["skupina"])
    nove.hotovo("Jindřich Abdul")
    assert not next(x for x in S.prehled()["osoby"] if x["jmeno"] == "Jindřich Abdul")["novy"]


def test_databaze_zvyrazni_nove(port):
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    zid = _hokej()
    K.uloz(zid, [{"i": 0, "co": "nova", "jmeno": "Jindřich Abdul", "data": {}}])
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(1000)
        assert "on" in pg.get_attribute("#badgeDb", "class")
        pg.click("nav a[data-p='db']"); pg.wait_for_timeout(800)
        pg.evaluate("dbPohled('tabulka')")
        prvni = pg.locator("#dbOsoby tbody tr").first
        assert "novy" in prvni.get_attribute("class") and "Jindřich Abdul" in prvni.inner_text()
        assert pg.is_visible("#dbNove")
        pg.click("[data-nok]"); pg.wait_for_timeout(800)
        assert not pg.is_visible("#dbNove") and "on" not in (pg.get_attribute("#badgeDb", "class") or "")
        b.close()
    assert not nove.nacti()
