"""2.7.6 – podezřelé fotky tváří (zátylek, helma, profil, cizí člověk) pro správce; gesto „zpět“ (historie okna)."""
import cv2
import numpy as np
from conftest import N, DATA, osoba
from popisky import server, podezrele as PZ

TD = __import__("pathlib").Path("/home/claude/testdata")


def test_podezrele_fotky(tmp_path):
    # Biden: 3 fotky sebe + Obama (cizí člověk) + šedá plocha (bez tváře)
    seda = tmp_path / "seda.jpg"; cv2.imwrite(str(seda), np.full((300, 300, 3), 128, np.uint8))
    b = cv2.imread(str(DATA / "biden.jpg"))
    var = []
    for i, k in enumerate((1.0, 0.9, 1.1)):
        p = tmp_path / f"b{i}.jpg"; cv2.imwrite(str(p), cv2.resize(b, None, fx=k, fy=k)); var.append(p)
    osoba("Joe Biden", "Politici", *var, DATA / "obama.jpg", seda)
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    nal = PZ.proverit()
    d = {(x["jmeno"], x["soubor"]): x["duvody"] for x in nal}
    bid = {s: v for (j, s), v in d.items() if j == "Joe Biden"}
    assert any("bez_tvare" in v for v in bid.values()), bid                  # šedá plocha
    assert any("neshoda" in v for v in bid.values()), bid                    # Obama mezi Bidenem
    assert sum(1 for v in bid.values() if "neshoda" in v) == 1, bid          # Bidenovy vlastní fotky ne
    assert not any(j == "Barack Obama" for j, _s in d)
    # „v pořádku“ nález skryje; druhé prověření je rychlé (mezipaměť)
    k = next(x["klic"] for x in nal if "neshoda" in x["duvody"])
    PZ.oznac_v_poradku(k)
    assert not any(x["klic"] == k for x in PZ.proverit())


def test_gesto_zpet_historie_stranek(monkeypatch):
    from playwright.sync_api import sync_playwright
    for kk, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(kk, v)
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
            start = pg.evaluate("aktStranka()")
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(300)
            pg.click('nav a[data-p="nastaveni"]'); pg.wait_for_timeout(300)
            pg.go_back(); pg.wait_for_timeout(300)
            assert pg.evaluate("aktStranka()") == "db"
            pg.go_back(); pg.wait_for_timeout(300)
            assert pg.evaluate("aktStranka()") == start
            pg.go_forward(); pg.wait_for_timeout(300)
            assert pg.evaluate("aktStranka()") == "db"
            # ⌘[ = zpět
            pg.keyboard.press("Meta+BracketLeft"); pg.wait_for_timeout(300)
            assert pg.evaluate("aktStranka()") == start
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()


def test_gesto_zpet_z_detailu_fotky(monkeypatch):
    from playwright.sync_api import sync_playwright
    from conftest import akce
    from popisky.zpracovani import Popisovac
    for kk, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(kk, v)
    a = akce("Sal", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    pp = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    cv2.imwrite(str(N.VSTUP / "x.jpg"), cv2.imread(str(DATA / "two_people.jpg"))); pp.zpracuj(N.VSTUP / "x.jpg", znovu=True); pp.zavri()
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
            pg.click('nav a[data-p="kontrola"]'); pg.wait_for_selector("#kFotky .it")
            pg.click("#kFotky .it"); pg.wait_for_selector("#kDetail", state="visible")
            pg.go_back(); pg.wait_for_timeout(500)
            assert pg.is_hidden("#kDetail") and pg.evaluate("aktStranka()") == "kontrola"     # zpět = ze fotky do seznamu
            pg.go_forward(); pg.wait_for_timeout(600)
            assert pg.is_visible("#kDetail")
            pg.click("#kDetail button[onclick='kZpet()']"); pg.wait_for_timeout(400)            # tlačítko Zpět = krok zpět v historii
            assert pg.is_hidden("#kDetail")
            # přechod na další fotku v detailu nepřidá krok – zpět vede rovnou do seznamu
            ids = pg.evaluate("[...document.querySelectorAll('#kFotky .it')].map(e=>e.dataset.id).filter(Boolean)")
            pg.click("#kFotky .it"); pg.wait_for_selector("#kDetail", state="visible")
            if ids: pg.evaluate(f"()=>{{kOtevri('{ids[0]}')}}"); pg.wait_for_timeout(500)
            pg.go_back(); pg.wait_for_timeout(500)
            assert pg.is_hidden("#kDetail")
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
