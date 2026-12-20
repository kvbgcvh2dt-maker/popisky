"""1.8.0: mobilní stránka správy (mobil_sprava/index.html) proti falešnému GitHubu – načtení přehledu,
nalezení chyb a odeslání opravy jako návrhu, který Mac správce sám podepíše a rozešle."""
import base64, functools, http.server, json, threading
from pathlib import Path
import pytest
from conftest import N, DATA, osoba, KOPIE
from popisky import synchronizace as Y, spravci as SP, opravy as O, sprava as S, mobil as M
from popisky.databaze import cti_info
from test_26_spravci_opravy import svet, _prepni, _sync, _lide   # noqa: F401
from test_33_mobilni_sprava import _spravce

STRANKA = KOPIE / "mobil_sprava"


def _github_pro_prohlizec(g):
    def obsluha(route):
        req = route.request
        url = req.url.split("api.github.com", 1)[1]
        data = json.loads(req.post_data) if req.post_data else None
        if req.method == "POST" and url.endswith("/git/trees"):
            for e in data["tree"]:
                if "content" in e:
                    e["sha"] = g._blob(e.pop("content").encode())
        raw = "raw" in (req.headers.get("accept") or "")
        try:
            vysledek = g(req.method, url, data, raw=raw)
        except Exception as e:  # noqa: BLE001
            return route.fulfill(status=getattr(e, "kod", 404) if hasattr(e, "kod") else 404, body="{}")
        if isinstance(vysledek, (bytes, bytearray)):
            return route.fulfill(status=200, body=bytes(vysledek), headers={"Access-Control-Allow-Origin": "*"})
        route.fulfill(status=200, body=json.dumps(vysledek), headers={"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"})
    return obsluha


@pytest.fixture
def web():
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(STRANKA))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://localhost:{srv.server_address[1]}/"
    srv.shutdown()


def test_mobil_najde_chybu_a_oprava_dojde_ke_vsem(svet, web):
    from playwright.sync_api import sync_playwright
    g = svet
    _spravce(g)
    S.uloz_osobu("Andrej Babis", {"strana": "ANO", "popisy": {"cs": "premiér"}}, cast=["strana", "popisy"])
    _sync()
    _prepni("lukas", "petr")
    _sync()
    S.uloz_osobu("Andrej Babis", {"jmeno": "Andrej Babiš", "strana": "Ano"}, cast=["jmeno", "strana"])
    osoba("Jan novák", "Politici", DATA / "biden.jpg")
    _sync()
    _prepni("petr", "lukas")
    odkaz = M.propojit()["odkaz"]
    hash_ = odkaz.split("#", 1)[1]
    chyby = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        pg.set_default_timeout(15000)
        pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.route("https://api.github.com/**", _github_pro_prohlizec(g))
        pg.goto(web + "#" + hash_)
        pg.wait_for_selector(".cislo b")
        assert "#p=" in pg.url                                      # adresa s propojením zůstane (pro Přidat na plochu)
        assert pg.evaluate("JSON.parse(localStorage.getItem('popisky_sprava_v1')).repo") == "kolegove/popisky-databaze"
        assert "osob" in pg.text_content("#stav")
        # znovu otevřená stránka (bez odkazu v adrese) si propojení pamatuje
        pg.goto(web); pg.wait_for_selector(".cislo b")
        assert "Přidat na plochu" in pg.text_content("#obsah")
        # nepropojená stránka: odkaz jde i vložit
        pg.evaluate("localStorage.clear()"); pg.goto(web + "?x"); pg.wait_for_selector("#vlozOdkaz")
        pg.fill("#vlozOdkaz", odkaz); pg.click("#vlozOk"); pg.wait_for_selector(".cislo b")
        pg.screenshot(path="/tmp/mob1.png")
        pg.click("nav button[data-v=kontrola]")
        pg.wait_for_selector("[data-i]")
        txt = pg.text_content("#obsah")
        assert "Andrej Babis / Andrej Babiš" in txt or "Andrej Babiš / Andrej Babis" in txt
        assert "Jan novák → Jan Novák" in txt
        pg.screenshot(path="/tmp/mob2.png", full_page=True)
        # sjednotit zápis jména na „Andrej Babiš“
        pg.locator("[data-i]", has_text="Různý zápis jména").first.click()
        pg.fill("#vJ", "Andrej Babiš")
        pg.wait_for_timeout(300); pg.screenshot(path="/tmp/mob3.png"); pg.emulate_media(color_scheme="dark"); pg.screenshot(path="/tmp/mob3d.png"); pg.emulate_media(color_scheme="light")
        pg.click("#vOk")
        pg.wait_for_selector("#toast.on")
        # velká písmena
        pg.locator("[data-i]", has_text="Jan novák → Jan Novák").first.click()
        pg.click("#pOk")
        pg.wait_for_function("document.querySelectorAll('#bHistorie:not([hidden])').length===1")
        pg.click("nav button[data-v=historie]")
        pg.wait_for_selector(".tag.w")
        pg.screenshot(path="/tmp/mob4.png")
        pg.click("nav button[data-v=osoby]"); pg.wait_for_selector("[data-o]")
        pg.fill("#hledat", "bab"); pg.wait_for_timeout(200)
        assert pg.locator("[data-o]").count() == 1
        pg.locator("[data-o]").first.click(); pg.wait_for_selector("#dUpr"); pg.wait_for_timeout(300)
        pg.screenshot(path="/tmp/mob5.png")
        pg.click("#dUpr"); pg.wait_for_selector("#uOk"); pg.wait_for_timeout(300)
        pg.screenshot(path="/tmp/mob6.png")
        b.close()
    assert not chyby, chyby
    navrhy = [k for k in g.soubory() if k.startswith("navrhy/")]
    assert len(navrhy) == 2
    # Mac správce: při synchronizaci návrhy z mobilu sám podepíše, provede a rozešle
    hlaseni = []
    Y.synchronizovat(hlaseni.append, vynutit=True)
    assert sum("Oprava z mobilu" in h for h in hlaseni) == 2
    assert "Andrej Babiš" in _lide() and "Andrej Babis" not in _lide()
    assert not any(k.startswith("navrhy/") for k in g.soubory())
    _prepni("lukas", "petr")
    _sync()
    assert "Jan Novák" in _lide() and "Jan novák" not in _lide()
