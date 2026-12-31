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


# ---- divák nejblíž u fotoaparátu vyčnívá, ale je to pořád hlediště
HLEDISTE = [114, 72, 71, 69, 62, 61, 61, 55, 50, 45, 40, 38, 36] + [32] * 14
RECNIK = [250, 80, 75, 70, 65, 60, 55, 50] + [40] * 19


def test_je_hlediste():
    assert not Popisovac.je_publikum(HLEDISTE) and Popisovac.je_hlediste(HLEDISTE)
    for s in (RECNIK, [118, 43, 38, 37] + [34] * 26, [120, 110, 100, 43] + [35] * 20):    # hlavní osoby před davem
        assert not Popisovac.je_publikum(s) and not Popisovac.je_hlediste(s)
    assert not Popisovac.je_hlediste([])


def _analyza_salu(sirky, znam=None, tymy=None):
    """Analýza podvržených tváří: tvář č. i má otisk = i-tá osa; znam = {i: podobnost} osoby „Herec“."""
    a = akce("Divadlo", popisek="%JMENA%", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None)
    tv = []
    for i, w in enumerate(sirky):
        e = np.zeros(512, np.float32); e[i] = 1.0
        tv.append({"box": (float(i * 140), 100.0, float(w), float(w)), "skore": 0.95, "overeno": True, "emb": e,
                   "_e_hotovo": True, "ostrost": 100.0, "pohled": (0.0, 0.4), "_f": np.zeros(15, np.float32)})
    p.model.je_sum = lambda _e: False
    p.rozpoznej_tvar = lambda e, *_a: ("Herec", znam[int(np.argmax(e))], 0.6) if znam and int(np.argmax(e)) in znam \
        else (None, None, 0.0)
    p.velmi_jista = lambda *_a: False
    if tymy:
        p.tymy = tymy
    s = p.analyzuj(None, tv, rozmer=(2667, 4000))
    p.zavri()
    return p, s


def test_hlediste_s_vycnivajicim_divakem_je_publikum():
    p, s = _analyza_salu(HLEDISTE)
    assert p.posledni_publikum and s == []


@pytest.mark.parametrize("kdo,uroven", [(0, "jista"), (0, "mozna"), (20, "jista")])
def test_poznany_herec_se_z_hlediste_neztrati(kdo, uroven):
    p, s = _analyza_salu(HLEDISTE, {kdo: uroven})
    assert not p.posledni_publikum and any("Herec" in (x["osoba"], x["navrh"]) for x in s)


def test_recnik_pred_salem_zustane_ke_kontrole():
    p, s = _analyza_salu(RECNIK)
    assert not p.posledni_publikum and any(x["hlavni"] and x["problem"] for x in s)


def test_zapas_se_podle_hlediste_neridi():
    from popisky import dresy
    puv, dresy.DOSTUPNE = dresy.DOSTUPNE, False
    try:
        p, s = _analyza_salu(HLEDISTE, tymy=[("A", "a"), ("B", "b")])
    finally:
        dresy.DOSTUPNE = puv
    assert not p.posledni_publikum and s
