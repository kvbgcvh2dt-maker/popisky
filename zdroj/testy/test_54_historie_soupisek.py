"""Historie soupisek ze zápisu: ukládání, přepis při novém uložení, otevření, mazání, náhled, bezpečnost."""
import json, shutil, base64
import pytest
from conftest import N, DATA
from popisky import server, historie_soupisek as HS, zapis as ZA
from playwright.sync_api import sync_playwright

def test_historie_v_okne(monkeypatch):
    N.nastav_hodnotu("PRUVODCE_HOTOVO","ano")
    monkeypatch.setattr(server, "_ukaz_soubor", lambda *a: None)
    # rozbor bez macOS: podstrčíme slova
    monkeypatch.setattr(ZA, "extrahuj_slova", lambda c: ([], "test"))
    monkeypatch.setattr(ZA, "navrh", lambda s: {"tymy":[{"tym":"A","nazev":"HC Domácí","predpona":"d","pripona":"z Domácích","lide":[{"cislo":"17","jmeno":"Jan Novák","post":"","kod":"d17","zahrnout":True},{"cislo":"","jmeno":"Petr Trenér","post":"trenér","kod":"dtr","zahrnout":True}]},
        {"tym":"B","nazev":"HC Hosté","predpona":"h","pripona":"z Hostů","lide":[{"cislo":"9","jmeno":"Karel Host","post":"","kod":"h9","zahrnout":True}]}],"info":{"soutez":"Extraliga","kolo":"12","datum":"20.12.2026"}})
    srv,port=server.spust_server(0)
    with sync_playwright() as pw:
        b=pw.chromium.launch(); pg=b.new_page(viewport={"width":1440,"height":1000})
        ch=[]; pg.on("pageerror",lambda e: ch.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(1000)
        pg.click("nav a[data-p='zapis']"); pg.wait_for_timeout(600)
        pg.set_input_files("#zpSoubor", str(DATA/"two_people.jpg")); pg.wait_for_timeout(1500)
        assert pg.is_visible("#zpOrigImg")
        assert not pg.is_checked("#zpAkce")                                   # popisek zápasu jen na vyžádání
        assert pg.inner_text('[data-pocet="0"]').startswith("1 hráčů s číslem + 1 další · vybráno 2 z 2")
        assert "3 kódů" in pg.inner_text("#zpSouhrn") and pg.is_visible("#zpLista")
        pg.click("#zpLista button.pri"); pg.wait_for_timeout(1200)
        assert pg.is_visible("#dlg")                                          # 2.7.4: souhrn nahrání do databáze
        pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
        assert len(HS.seznam())==1
        pg.fill('input[data-ti="0"][data-oi="0"][data-k="jmeno"]', "Jan Nováček")
        pg.click("#zpLista button[data-t=zp_ulozit]"); pg.wait_for_timeout(800)
        s=HS.seznam(); assert len(s)==1 and s[0]["nahrano"] and s[0]["lidi"]==3
        pg.click("#zpLista button.ghost"); pg.wait_for_timeout(500)
        pg.click("#zpHistorie [data-o]"); pg.wait_for_timeout(1200)
        assert pg.input_value('input[data-ti="0"][data-oi="0"][data-k="jmeno"]')=="Jan Nováček"
        assert not ch, ch
        b.close()
    srv.shutdown()


def test_historie_zaklad_a_bezpecnost():
    import os, time
    hid = HS.uloz("", [{"tym": "A", "klub": "HC Domácí", "predpona": "d", "pripona": "", "lide": [{"kod": "d1", "jmeno": "Jan Novák", "zahrnout": True},
                                                                                                {"kod": "d2", "jmeno": "Vypnutý", "zahrnout": False}]}],
                  {"soutez": "Extraliga"}, soubor="x.txt")
    assert HS.platne_id(hid) and HS.seznam()[0]["lidi"] == 1 and HS.seznam()[0]["info"]["soutez"] == "Extraliga"
    assert HS.uloz(hid, [{"klub": "HC Domácí", "lide": []}], {}, nahrano=False) == hid and len(HS.seznam()) == 1
    assert HS.nacti(hid)["nahrano"] is False
    for spatne in ("../../nastaveni", "abc", "0" * 15 + "/", ""):
        with pytest.raises(ValueError):
            HS.nacti(spatne)
        with pytest.raises(ValueError):
            HS.smaz(spatne)
        assert HS.nahled(spatne) is None
    HS.uloz_nahled("../../zlo", b"x")
    assert not list(N.DATABAZE.parent.glob("zlo*"))
    # osiřelý náhled (zápis nakonec neuložený) se po dni smaže, náhled k záznamu zůstane
    HS.uloz_nahled(hid, b"jpg"); HS.uloz_nahled("aaaaaaaaaaaaaaaa", b"jpg")
    stare = time.time() - 2 * 86400
    for f in HS.SLOZKA.glob("*.jpg"):
        os.utime(f, (stare, stare))
    HS.seznam()
    assert HS.nahled(hid) and not HS.nahled("aaaaaaaaaaaaaaaa")
    HS.smaz(hid)
    assert HS.seznam() == [] and not HS.nahled(hid)


def test_nahled_zapisu_z_fotky(tmp_path):
    shutil.copy(DATA / "two_people.jpg", tmp_path / "z.jpg")
    b = ZA.nahled_zapisu(tmp_path / "z.jpg", max_px=400)
    import cv2, numpy as np
    img = cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)
    assert max(img.shape[:2]) == 400
