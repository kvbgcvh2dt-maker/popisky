"""2.5.2: naučené tváře opravdu rozpoznávají; fotka ke kontrole se při otevření porovná znovu s tím,
co program mezitím poznal (fotky z Kontroly, naučené tváře); přepočet akce nevynechá fotky s ručním zásahem;
v okně „Kdo je to?“ dlouhé jméno nepřeteče."""
import json, shutil, urllib.request
import cv2
import pytest
from conftest import N, DATA, osoba, akce, hlavicky_aplikace
from popisky import server, kontrola as K
from popisky.databaze import nacti_naucene, uloz_naucene
from popisky.tvare import TvarovyModel
from popisky.zpracovani import Popisovac


def _kopie(src, jmeno, jas):
    img = cv2.imread(str(src)); cv2.imwrite(str(N.VSTUP / jmeno), cv2.convertScaleAbs(img, alpha=1, beta=jas))
    return N.VSTUP / jmeno


def _popis(a, *soubory):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return [p.zpracuj(f, znovu=True) for f in soubory]
    finally:
        p.zavri()


def test_naucena_tvar_rozpozna_bez_fotek_v_databazi():
    """Osoba nemá žádnou fotku tváře – jen tvář naučenou z popsaných fotek. I tak ji program pozná."""
    from popisky.sprava import uloz_osobu
    uloz_osobu(None, {"jmeno": "Barack Obama", "skupina": "Politici"})
    m = TvarovyModel()
    t = max(m.najdi(cv2.imread(str(DATA / "obama.jpg"))), key=lambda t: t["box"][2])
    uloz_naucene({"barack obama": {"jmeno": "Barack Obama", "plus": [t["emb"]], "minus": []}})
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    v = _popis(a, _kopie(DATA / "obama2.jpg", "o2.jpg", 3))[0]
    assert "Barack Obama" in v["popisek"]


@pytest.fixture
def port():
    srv, p = server.spust_server(0)
    yield p
    srv.shutdown()


def _get(port, cesta):
    return json.loads(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{cesta}", None, hlavicky_aplikace(False))).read())


def test_pri_otevreni_pozna_podle_novych_fotek(port):
    """Fotka se popsala, když Obamu program neznal. Mezitím fotograf Obamu určil jinde (přibyla fotka tváře).
    Při otevření v Kontrole ho pozná sám – i když na fotce už něco ručně rozhodl (ignoroval Bidena)."""
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    zid = _popis(a, _kopie(DATA / "two_people.jpg", "a.jpg", 4))[0]["id"]
    z = K.nacti(zid)
    assert K.ke_kontrole(z)
    i_bid = next(s["i"] for s in K.detail(zid)["subjekty"] if s["osoba"] == "Joe Biden")
    K.uloz(zid, [{"i": i_bid, "co": "ignorovat"}])              # ruční zásah – přepočet celé fotky by ho přepsal
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", DATA / "obama2.jpg")
    d = _get(port, f"/api/kontrola/detail?id={zid}")
    assert any(s["osoba"] == "Barack Obama" for s in d["subjekty"])
    assert not d["kontrola"]
    assert next(s for s in d["subjekty"] if s["i"] == i_bid)["ignorovat"]   # rozhodnutí fotografa zůstalo
    from popisky.metadata import ExifTool
    et = ExifTool()
    try:
        m = et.precti(N.VSTUP / "a.jpg")
    finally:
        et.zavri()
    assert "Barack Obama" in (m.get("popisek") or "") and "KONTROLA" not in m.get("klicova_slova", [])


def test_rucne_urcene_a_ignorovane_se_nemeni():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    zid = _popis(a, _kopie(DATA / "two_people.jpg", "b.jpg", 6))[0]["id"]
    i = next(s["i"] for s in K.detail(zid)["subjekty"] if s["osoba"] == "Barack Obama")
    K.uloz(zid, [{"i": i, "co": "odebrat"}])                    # „To není on“
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", DATA / "obama2.jpg")
    K.prehodnot(zid)
    assert next(s for s in K.detail(zid)["subjekty"] if s["i"] == i)["osoba"] == ""


def test_prepocet_akce_projde_i_fotky_s_rucnim_zasahem():
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    zid = _popis(a, _kopie(DATA / "two_people.jpg", "c.jpg", 8))[0]["id"]
    i_bid = next(s["i"] for s in K.detail(zid)["subjekty"] if s["osoba"] == "Joe Biden")
    K.uloz(zid, [{"i": i_bid, "co": "ignorovat"}])
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", DATA / "obama2.jpg")
    K.prepocitej_akci("Senát")
    assert not K.ke_kontrole(K.nacti(zid))


def test_dlouhe_jmeno_v_okne_kdo_je_to(port):
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano"); N.nastav_hodnotu("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())
    jm = "Maximilián Hrabě-Wolkenstein Kolovratský"
    osoba(jm, "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    zid = _popis(a, _kopie(DATA / "two_people.jpg", "d.jpg", 10))[0]["id"]
    with sync_playwright() as pw:
        b = pw.webkit.launch(); pg = b.new_page(viewport={"width": 1280, "height": 860}); ch = []
        pg.on("pageerror", lambda e: ch.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
        pg.click("nav a[data-p='kontrola']"); pg.wait_for_timeout(500)
        pg.evaluate(f"kOtevri('{zid}')"); pg.wait_for_timeout(1200)
        pg.click("#kTvare .r >> nth=0"); pg.wait_for_timeout(900)
        dlg = pg.locator("#dlg").bounding_box()
        for sel in ("#kNeniOn", "#kIgn"):
            bb = pg.locator(sel).bounding_box()
            assert bb["x"] >= dlg["x"] and bb["x"] + bb["width"] <= dlg["x"] + dlg["width"] + 0.5, sel
            assert pg.evaluate(f"(()=>{{const e=document.querySelector('{sel}');return e.scrollWidth<=e.clientWidth+1}})()"), sel
        pg.click("#kNeniOn"); pg.wait_for_timeout(1200)
        b.close()
    assert not ch, ch
    assert not any(s["osoba"] == jm for s in K.detail(zid)["subjekty"])
