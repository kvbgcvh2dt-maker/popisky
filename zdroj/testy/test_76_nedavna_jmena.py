"""2.6.1 – v okně „Kdo je to?“ jsou nahoře lidé z této akce a nedávno určení (v akci se jména opakují)."""
import shutil, cv2
from conftest import N, DATA, osoba, akce
from popisky import server, kontrola as K
from popisky.zpracovani import Popisovac


def _kop(src, jm, jas):
    img = cv2.imread(str(src)); cv2.imwrite(str(N.VSTUP / jm), cv2.convertScaleAbs(img, alpha=1, beta=jas)); return N.VSTUP / jm


def test_nedavna_jmena_nahore():
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano"); N.nastav_hodnotu("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())
    for j in ("Adam Prvni", "Bedrich Druhy", "Cyril Treti", "Zdenek Posledni"):
        osoba(j, "Hokej")
    a = akce("Hokej", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Hokej"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    z1 = p.zpracuj(_kop(DATA / "hokej_lavicka.jpg", "a.jpg", 2), znovu=True)["id"]
    z2 = p.zpracuj(_kop(DATA / "two_people.jpg", "b.jpg", 6), znovu=True)["id"]     # jiná fotka téže akce
    p.zavri()
    nez = [s for s in K.detail(z1)["subjekty"] if not s["osoba"] and s["tvar"]]
    K.uloz(z1, [{"i": nez[0]["i"], "co": "osoba", "jmeno": "Zdenek Posledni"}])
    d2 = K.detail(z2)
    assert d2["nedavne"][0] == "Zdenek Posledni"
    assert "Zdenek Posledni" not in K.detail(z1)["nedavne"]          # kdo už na fotce je, se nenabízí
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = pw.webkit.launch(); pg = b.new_page(viewport={"width": 1280, "height": 860}); ch = []
            pg.on("pageerror", lambda e: ch.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.click("nav a[data-p='kontrola']"); pg.wait_for_timeout(500)
            pg.evaluate(f"kOtevri('{z2}')"); pg.wait_for_timeout(1200)
            pg.locator("#kTvare .r", has_text="nezn").first.click(); pg.wait_for_timeout(900)
            assert pg.locator("#kVysl .k-ned-h").count() == 2
            assert pg.inner_text("#kVysl [data-j] >> nth=0").startswith("Zdenek Posledni")
            pg.fill("#kHledat", "Adam"); pg.wait_for_timeout(300)
            assert pg.locator("#kVysl .k-ned-h").count() == 0
            pg.fill("#kHledat", ""); pg.wait_for_timeout(300)
            pg.click("#kVysl [data-j] >> nth=0"); pg.wait_for_timeout(1500)
            b.close()
        assert not ch, ch
        assert any(s["osoba"] == "Zdenek Posledni" for s in K.detail(z2)["subjekty"])
    finally:
        srv.shutdown()
