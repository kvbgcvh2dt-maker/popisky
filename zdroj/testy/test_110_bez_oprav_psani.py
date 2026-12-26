"""macOS nesmí při psaní nabízet opravy ani velká písmena (bublina „Kalu“ u napsaného „kalu“)."""
import sys
import types
import pytest
from conftest import N
from popisky import server
from playwright.sync_api import sync_playwright

STAV = "p=>['autocorrect','autocapitalize','writingsuggestions','spellcheck'].map(a=>p.getAttribute(a))"


@pytest.mark.parametrize("jadro", ["chromium", "webkit"])
def test_vsechna_pole_i_vytvorena_za_behu(jadro):
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            try:
                b = getattr(pw, jadro).launch()
            except Exception:
                pytest.skip(f"{jadro} pro Playwright není nainstalovaný")
            pg = b.new_page()
            ch = []
            pg.on("pageerror", lambda e: ch.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/")
            pg.wait_for_timeout(800)
            # pole v okně vytvořeném za běhu: skutečné kliknutí, psaní zůstane beze změny
            pg.evaluate("()=>{zeptej('Jméno')}")
            pg.click("#dlgIn")
            pg.keyboard.type("kalu")
            assert pg.input_value("#dlgIn") == "kalu"
            assert pg.eval_on_selector("#dlgIn", STAV) == ["off", "off", "false", "false"]
            # každé textové pole stránky (skrytá se pro test zaostří událostí)
            chybi = pg.evaluate("""()=>[...document.querySelectorAll("input[type=text],textarea,[contenteditable='true']")].filter(p=>{
                p.dispatchEvent(new FocusEvent("focusin",{bubbles:true}));
                return p.getAttribute("autocorrect")!=="off"||p.getAttribute("autocapitalize")!=="off"||p.getAttribute("writingsuggestions")!=="false"}).map(p=>p.id)""")
            assert chybi == []
            # v textu popisku podtrhávání překlepů zůstává
            for pole in ("#aEditor", "#aHeadline", "#pTitle"):
                assert pg.eval_on_selector(pole, STAV)[3] == "true"
            assert not ch, ch
            b.close()
    finally:
        srv.shutdown()


def test_okno_na_macu_vypne_opravy_jen_pro_tento_beh(monkeypatch):
    import app

    class Nastaveni:
        domena = {"jine": 1}

        def volatileDomainForName_(self, n): return self.domena
        def removeVolatileDomainForName_(self, n): self.domena = {}
        def setVolatileDomain_forName_(self, h, n): self.domena = h

    d = Nastaveni()
    f = types.ModuleType("Foundation")
    f.NSArgumentDomain = "NSArgumentDomain"
    f.NSUserDefaults = types.SimpleNamespace(standardUserDefaults=lambda: d)
    monkeypatch.setitem(sys.modules, "Foundation", f)
    app.vypni_opravy_pri_psani()
    assert d.domena.pop("jine") == 1
    assert d.domena and set(d.domena.values()) == {False}
    assert "WebAutomaticSpellingCorrectionEnabled" in d.domena
