"""1.8.17: fotka publika (hodně lidí) – rychle, bez dresů a neznámých osob, nejde do Kontroly; Kontrola ukáže i OK fotky."""
import shutil
import cv2
import numpy as np
import pytest
from conftest import N, DATA, akce
from popisky import server, kontrola as K
from popisky.zpracovani import Popisovac


@pytest.fixture
def port():
    srv, p = server.spust_server(0)
    yield p
    srv.shutdown()


def _zpracuj(nazev, foto, **kw):
    a = akce("Hokej", popisek="Zápas. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    for k, v in kw.items():
        setattr(p, k, v)
    shutil.copy(DATA / foto, N.VSTUP / nazev)
    v = p.zpracuj(N.VSTUP / nazev, znovu=True, nanecisto=True)
    p.zavri()
    return v


def test_publikum_nejde_do_kontroly():
    v = _zpracuj("dav.jpg", "hokej_fanousci.jpg")
    assert v["publikum"] and not v["kontrola"] and v["jmena"] == []
    assert v["popisek"] == "Zápas."                                    # [[…]] bez jmen vypadne
    z = K.nacti(v["id"])
    assert z["publikum"] and not K.ke_kontrole(z)
    assert K.vysledek_ze_zaznamu(z)["publikum"]
    f = next(x for x in K.seznam() if x["id"] == v["id"])
    assert f["publikum"] and not f["kontrola"]


def test_publikum_vypnuto_a_hranice():
    N.nastav_hodnotu("PUBLIKUM_OD", "0")
    v = _zpracuj("dav.jpg", "hokej_fanousci.jpg")
    assert not v["publikum"]
    N.nastav_hodnotu("PUBLIKUM_OD", "500")
    assert not _zpracuj("dav2.jpg", "hokej_fanousci.jpg")["publikum"]
    N.nastav_hodnotu("PUBLIKUM_OD", "20")
    assert not _zpracuj("dva.jpg", "two_people.jpg")["publikum"]      # pár lidí = normální fotka


def test_publikum_vyrazna_znama_tvar_dostane_jmeno():
    from popisky.tvare import TvarovyModel
    img = cv2.imread(str(DATA / "hokej_fanousci.jpg"), cv2.IMREAD_REDUCED_COLOR_2)
    tv = sorted(TvarovyModel().najdi(img), key=lambda t: -t["box"][2])
    a = akce("Hokej", popisek="%JMENA%", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None)
    p.galerie = {"fanousek": np.stack([tv[0]["emb"]])}
    p.v_akci = {"fanousek"}
    s = p.analyzuj(img)
    assert p.posledni_publikum and all(x["osoba"] in (None, "fanousek") for x in s) and len(s) <= p.PUBLIKUM_HLAVNICH
    p.zavri()


def test_kontrola_filtr_vsech_fotek(port):
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    _zpracuj("dav.jpg", "hokej_fanousci.jpg")
    _zpracuj("dva.jpg", "two_people.jpg")
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
        chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
        pg.click("nav a[data-p='kontrola']"); pg.wait_for_timeout(600)
        t = pg.inner_text("#kFiltr")
        assert "Všechny (2)" in t and "Publikum (1)" in t
        pg.click("#kFiltr a[data-f='vse']"); pg.wait_for_timeout(400)
        assert pg.locator("#kFotky .it").count() == 2
        pg.click("#kFiltr a[data-f='pub']"); pg.wait_for_timeout(400)
        assert pg.locator("#kFotky .it").count() == 1 and "PUBLIKUM" in pg.inner_text("#kFotky")
        pg.screenshot(path="/tmp/Pub_kontrola.png")
        pg.click("#kFotky .it"); pg.wait_for_timeout(800)                 # i OK / publikum fotku jde otevřít a upravit
        assert pg.is_visible("#kDetail")
        pg.click("nav a[data-p='popsat']"); pg.wait_for_timeout(300)
        pg.click("#psVice>summary")                            # 2.2.0: v Dalších možnostech
        assert pg.input_value("#publikumOd") == "20"
        pg.fill("#publikumOd", "30"); pg.dispatch_event("#publikumOd", "change"); pg.wait_for_timeout(400)
        assert str(N.nacti_nastaveni()["PUBLIKUM_OD"]) == "30"
        assert not chyby, chyby
        b.close()


def test_hrac_pred_plnou_tribunou_neni_publikum():
    """Hráč / řečník v popředí a desítky malých tváří na tribuně: normální fotka (čísla dresů, Kontrola),
    ne publikum. Bez zdrojové fotky v testdata se test přeskočí."""
    if not (DATA / "hrac_pred_tribunou.jpg").exists():
        pytest.skip("chybí testovací fotka")
    v = _zpracuj("hrac.jpg", "hrac_pred_tribunou.jpg")
    assert not v["publikum"] and v["kontrola"]                          # neznámý hráč v popředí -> ke kontrole
    z = K.nacti(v["id"])
    assert sum(1 for s in z["subjekty"] if s.get("hlavni")) == 1         # fanoušci vzadu nejsou „hlavní“
