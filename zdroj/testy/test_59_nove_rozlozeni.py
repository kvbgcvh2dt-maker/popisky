"""2.2.0: nové rozložení Upravit popisek (ukázka vpravo, Další pole sbalená) a Popsat fotky (Další možnosti, jedno hlavní tlačítko)."""
import pytest
from playwright.sync_api import sync_playwright
from conftest import N, DATA, osoba, akce
from popisky import server


@pytest.fixture
def stranka():
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano"); N.nastav_hodnotu("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    akce("Zápas", popisek="Utkání. [[Na snímku %JMENA%.]]", skupiny=["Politici"])
    srv, port = server.spust_server(0)
    with sync_playwright() as pw:
        try:
            b = pw.webkit.launch()
        except Exception:
            b = pw.chromium.launch()
        ch = []
        def otevri(sirka=1440):
            pg = b.new_page(viewport={"width": sirka, "height": 900}); pg.on("pageerror", lambda e: ch.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
            return pg
        yield otevri
        b.close()
    srv.shutdown()
    assert not ch, ch


def test_upravit_popisek_ukazka_vpravo_a_dalsi_pole(stranka):
    pg = stranka(1440)
    pg.evaluate("upravAkci()"); pg.wait_for_timeout(800)
    nah = pg.evaluate("(()=>{const a=document.querySelector('#nahled').getBoundingClientRect(), f=document.querySelector('#aPopisek').getBoundingClientRect(); return [a.left, f.right]})()")
    assert nah[0] > nah[1]                                   # ukázka je vpravo od formuláře
    assert "Na snímku" in pg.inner_text("#nahled") and "Koho hledat" in pg.inner_text("#akSouhrn")
    assert not pg.is_visible("#pJobId") and pg.is_visible("#pAutor")   # vzácná pole sbalená, běžná vidět
    pocet = lambda: int("0" + "".join(c for c in pg.inner_text("#akViceN") if c.isdigit()))
    n0 = pocet()
    pg.evaluate("document.querySelector('#akVice').open=true"); pg.fill("#pJobId", "X1"); pg.wait_for_timeout(100)
    assert pocet() == n0 + 1                                   # kolik je ve sbalené části vyplněno
    pg.evaluate("window.scrollTo(0,99999); document.querySelector('.page.on').scrollTop=99999"); pg.wait_for_timeout(200)
    assert pg.locator(".ak-tl .btn.pri").is_visible()          # Uložit je pořád po ruce (lepkavý sloupec)
    assert not pg.is_visible(".ak-lista")
    pg.close()
    uzky = stranka(1000)                                       # úzké okno: jeden sloupec + plovoucí lišta
    uzky.evaluate("upravAkci()"); uzky.wait_for_timeout(800)
    assert uzky.is_visible(".ak-lista") and not uzky.is_visible(".ak-tl")
    uzky.close()


def test_popsat_fotky_dalsi_moznosti_a_hotove_kroky(stranka):
    pg = stranka(1440)
    assert not pg.is_visible("label:has(#hlidat)") and pg.is_visible("label:has(#naMiste)")
    assert pg.evaluate("document.querySelector('#psK1').classList.contains('ok') && document.querySelector('#psK2').classList.contains('ok')")
    assert pg.inner_text("#psViceN") == ""
    pg.click("#psVice>summary"); pg.click("label:has(#hlidat) > span"); pg.wait_for_timeout(100)
    assert "Hlídat" in pg.inner_text("#psViceN")              # zapnutá skrytá volba je vidět i po sbalení
    pg.click("#psVice>summary"); pg.wait_for_timeout(100)
    assert pg.is_visible("#psViceN") and not pg.is_visible("label:has(#hlidat)")
    # po načtení je hlavní jen jedno tlačítko
    pg.evaluate("""(()=>{document.querySelector('#res').innerHTML='<div class="it"><span class="b w"></span><span class="b nac"></span></div>'; dalsiKroky()})()""")
    assert pg.evaluate("document.querySelectorAll('#dalsiKroky .btn.pri').length") == 1
    assert pg.evaluate("document.querySelector('#dkKontrola').classList.contains('pri')")
    pg.evaluate("""(()=>{document.querySelector('#res').innerHTML='<div class="it"><span class="b nac"></span></div>'; dalsiKroky()})()""")
    assert pg.evaluate("[...document.querySelectorAll('#dalsiKroky .btn.pri')].filter(b=>b.offsetParent).map(b=>b.id)") == ["dkPopsat"]
