"""Průvodce prvním spuštěním, interaktivní prohlídka a stránka Nastavení (aktualizace, modely)."""
import json
import pytest
from playwright.sync_api import sync_playwright
from conftest import N, KOPIE
from popisky import server, aktualizace as A
import test_13_modely_aktualizace as T13


@pytest.fixture(scope="module")
def adresa():
    srv, port = server.spust_server()
    yield f"http://127.0.0.1:{port}/"
    srv.shutdown()


@pytest.fixture
def prohlizec(adresa):
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(bypass_csp=True, viewport={"width": 1280, "height": 820}, device_scale_factor=2)
        chyby = []
        pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.on("console", lambda m: chyby.append(m.text) if m.type == "error" else None)
        pg.adresa, pg.chyby = adresa, chyby
        yield pg
        b.close()
    assert not chyby, chyby


def uvnitr(pg, sel):
    r = pg.eval_on_selector(sel, "e=>{const r=e.getBoundingClientRect();return [r.left,r.top,r.right,r.bottom]}")
    return r[0] >= -1 and r[1] >= -1 and r[2] <= 1281 and r[3] <= 821


def test_pruvodce_a_prohlidka(prohlizec):
    pg = prohlizec
    pg.goto(pg.adresa); pg.wait_for_selector("#dlg.tour", timeout=5000)        # sám se ukáže napoprvé
    assert "Vítej v Popiscích" in pg.inner_text("#dlg")
    pg.screenshot(path="/tmp/Pr_1_uvod.png")
    pg.click("#tDal"); pg.wait_for_timeout(80)
    t = pg.inner_text("#dlg")                              # přehled všeho, co program umí
    assert "Co všechno umí" in t and "soupisky" in t and "Kontrola" in t and "tenis" in t
    assert pg.eval_on_selector_all("#dlg ul.umi li", "l=>l.length") == 8 and uvnitr(pg, "#dlg")
    pg.screenshot(path="/tmp/Pr_1b_umi.png")
    pg.click("#tDal"); pg.wait_for_timeout(80)
    assert "Tvoje údaje" in pg.inner_text("#dlg")
    pg.fill("#pmAutor", "Eva Fotografka")                 # vlastní údaje rovnou v průvodci
    for i in range(6):
        pg.click("#tDal"); pg.wait_for_timeout(80)
        if i == 2:
            assert "Sporty: týmy i jednotlivci" in pg.inner_text("#dlg"); pg.screenshot(path="/tmp/Pr_1c_sport.png")
    assert "Sdílení, správci a aktualizace" in pg.inner_text("#dlg")
    pg.click("#tZpet"); assert "Kontrola a Učení" in pg.inner_text("#dlg"); pg.click("#tDal")
    pg.click("#tProhl"); pg.wait_for_selector("#tip", state="visible")
    kroky = 0
    while True:
        pg.wait_for_timeout(250)
        assert pg.is_visible("#spot") and uvnitr(pg, "#tip"), f"krok {kroky + 1}"
        assert pg.eval_on_selector("#spot", "e=>e.getBoundingClientRect().width") > 10
        kroky += 1
        if kroky == 4: pg.screenshot(path="/tmp/Pr_2_prohlidka.png")
        if kroky == 6: pg.screenshot(path="/tmp/Pr_3_prohlidka_akce.png")
        tl = pg.inner_text("#pDal"); pred = pg.inner_text("#tip .t")
        pg.click("#pDal")
        if tl == "Hotovo":
            break
        pg.wait_for_function("p=>{const e=document.querySelector('#tip .t');return e&&e.textContent!==p}", arg=pred, timeout=3000)
    assert 17 <= kroky <= 18                                # #syncMini se ukáže jen se zapnutým sdílením
    assert N.nacti_nastaveni()["MOJE_AUTOR"] == "Eva Fotografka"
    pg.wait_for_timeout(300)
    assert not pg.is_visible("#spot") and N.nacti_nastaveni()["PRUVODCE_HOTOVO"] == "ano"
    pg.reload(); pg.wait_for_timeout(900)
    assert not pg.is_visible("#dlg.tour")                                         # podruhé už ne
    pg.click(".qbtn"); pg.wait_for_selector("#dlg.tour")                           # ručně kdykoli znovu
    pg.click("#tSkip"); pg.wait_for_timeout(200)
    assert not pg.is_visible("#ovl")


def test_pruvodce_ve_vsech_jazycich(prohlizec):
    pg = prohlizec
    for jazyk, slovo in (("en", "Welcome"), ("sk", "Vitaj"), ("hu", "Üdv")):
        N.nastav_hodnotu("JAZYK", jazyk); N.nastav_hodnotu("PRUVODCE_HOTOVO", "ne")
        pg.goto(pg.adresa); pg.wait_for_selector("#dlg.tour")
        assert slovo in pg.inner_text("#dlg")
        pg.click("#tSkip"); pg.wait_for_timeout(150)
    N.nastav_hodnotu("JAZYK", "cs")


def test_nastaveni_aktualizace_v_okne(prohlizec, vydavatel):
    pg = prohlizec
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    manifest = vydavatel(modely=[T13.model_slozka(vydavatel.tmp / "zdroj")])
    pg.goto(pg.adresa); pg.wait_for_timeout(600)
    pg.click("nav a[data-p=nastaveni]"); pg.wait_for_timeout(400)
    assert "Popisky " + (KOPIE / "program" / "verze.txt").read_text().strip() in pg.inner_text("#verzeInfo")
    assert "není nastavená" in pg.inner_text("#aktStav")
    assert "SFace" in pg.inner_text("#modelySeznam") and "používá se" in pg.inner_text("#modelySeznam")
    pg.fill("#aktUrl", "http://nezabezpecene.cz/manifest.json"); pg.press("#aktUrl", "Tab")
    pg.wait_for_function("document.querySelector('#toast').textContent.includes('https')")
    pg.chyby.clear()                                                               # záměrná chyba 400
    # okno přijme jen https://; místní testovací manifest proto nastavíme přímo v nastaveni.txt (jako vydavatel)
    N.nastav_hodnotu("AKTUALIZACE_URL", str(manifest))
    pg.click("nav a[data-p=popsat]"); pg.click("nav a[data-p=nastaveni]"); pg.wait_for_timeout(600)
    pg.chyby.clear()
    pg.click("#btnAkt")
    pg.wait_for_function("document.querySelector('#logAkt').textContent.includes('Nainstalován model')", timeout=30000)
    pg.wait_for_timeout(1200)
    assert "Test ArcFace" in pg.inner_text("#modelySeznam")
    pg.screenshot(path="/tmp/Pr_4_nastaveni.png", full_page=True)
    # přepnutí zpátky na vestavěný model přes tlačítko
    pg.click("#modelySeznam .btn"); pg.wait_for_timeout(1500)
    assert N.nacti_nastaveni()["MODEL_TVARI"] == "sface-2021dec"


vydavatel = T13.vydavatel


def test_o_aplikaci_a_kontakt(prohlizec):
    import json, urllib.request
    pg = prohlizec
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    pg.goto(pg.adresa); pg.wait_for_timeout(600)
    assert "© 2026 Lukáš Kaboň" in pg.inner_text("nav")
    pg.click("nav a[data-p=nastaveni]"); pg.wait_for_timeout(500)
    t = pg.inner_text("#kartaOApp")
    assert "info@lukaskabon.cz" in t and "© 2026 Lukáš Kaboň" in t and "Popisky " in t
    pg.screenshot(path="/tmp/O_aplikaci.png", full_page=True)
    from conftest import hlavicky_aplikace
    req = urllib.request.Request(pg.adresa + "api/kontakt", b"{}", hlavicky_aplikace())
    url = json.load(urllib.request.urlopen(req))["url"]
    verze = (KOPIE / "program" / "verze.txt").read_text().strip()
    assert url.startswith("mailto:info@lukaskabon.cz?subject=Popisky%20" + verze)


def test_navod_s_tabulkou(prohlizec):
    pg = prohlizec
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    pg.goto(pg.adresa); pg.wait_for_timeout(600)
    for jazyk, slovo in (("cs", "Co program umí"), ("en", "What the app can do"), ("sk", "Čo program vie"), ("hu", "Mit tud a program")):
        pg.evaluate(f"LANG='{jazyk}'"); pg.evaluate("ukazNavod(),0"); pg.wait_for_selector(".navod table.navtab")
        assert slovo in pg.text_content(".navod")
        assert pg.eval_on_selector_all(".navod table.navtab", "t=>t.length") >= 2       # přehled + klávesy v Kontrole
        assert pg.eval_on_selector(".navod table.navtab", "t=>t.querySelectorAll('tr').length") >= 12
        if jazyk == "cs": pg.screenshot(path="/tmp/Pr_4_navod.png")
        pg.click("#dlg .btn.pri"); pg.wait_for_selector(".navod", state="hidden")
