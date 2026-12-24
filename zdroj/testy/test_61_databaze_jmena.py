"""2.4.0: Databáze jako galerie tváří (panel skupin, rychlé filtry, upozornění bez fotky, velikosti),
kluby jako karty (menu ⋯, zkratka PM, sport) a nová sekce Jména (dlaždice, vlastní formát ze štítků, pravidlo pro víc jmen)."""
import pytest
from playwright.sync_api import sync_playwright
from conftest import N, DATA, osoba, akce
from popisky import server, sprava as S
from popisky.nastaveni import normalizuj_format
from popisky.zpracovani import formatuj_jmeno, spoj_jmena


@pytest.fixture(params=["webkit", "chromium"])
def pg(request):
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano"); N.nastav_hodnotu("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())
    server._zaloz_skupiny()
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    S.vytvor_klub("HC Domácí", "Hokej"); S.vytvor_klub("HC Hosté", "Hokej")
    for j, k, c in (("Jan Novák", "HC Domácí", "17"), ("Petr Svoboda", "HC Hosté", "9"), ("Tomáš Beneš", "HC Domácí", "30")):
        S.uloz_osobu(None, {"jmeno": j, "skupina": "Hokej", "klub": k, "cislo": c, "popis": "útočník"})
    akce("Zápas", popisek="Utkání. [[Na snímku <JMENA>.]]", format_jmena="{jmeno} <z klub>",
         tymy=[("HC Domácí", ""), ("HC Hosté", "")], skupiny=["Hokej"], autor="A", prava="B")
    srv, port = server.spust_server(0)
    with sync_playwright() as pw:
        try:
            b = getattr(pw, request.param).launch()
        except Exception:
            pytest.skip(request.param)
        p = b.new_page(viewport={"width": 1440, "height": 900}); ch = []
        p.on("pageerror", lambda e: ch.append(str(e)))
        p.goto(f"http://127.0.0.1:{port}/"); p.wait_for_timeout(900)
        p.evaluate("try{localStorage.removeItem('dbPohled')}catch(e){}")
        yield p
        b.close()
    srv.shutdown()
    assert not ch, ch


def test_galerie_lidi(pg):
    pg.evaluate("DB_POHLED='mrizka'"); pg.click("nav a[data-p=db]"); pg.wait_for_timeout(900)
    assert pg.locator("#dbOsoby .gk").count() == 4
    assert pg.locator(".gk[data-j='Barack Obama'] img").count() == 1               # fotka tváře v kartě
    assert "1 fotka" in pg.inner_text(".gk[data-j='Barack Obama']")
    assert "bez fotky" in pg.inner_text(".gk[data-j='Jan Novák']") and "#17" in pg.inner_text(".gk[data-j='Jan Novák']")
    assert "kB" in pg.inner_text(".gk[data-j='Barack Obama']")                     # velikost zůstává
    assert "Databáze zabírá" in pg.inner_text("#dbSide")
    assert "Lidé bez fotky tváře: 3" in pg.inner_text("#dbPozor")   # audit 7 W: bez chybného skloňování
    pg.click("#dbSide [data-sk='Hokej']"); pg.wait_for_timeout(200)              # skupina z panelu
    assert pg.locator("#dbOsoby .gk").count() == 3 and "ve skupině Hokej" in pg.inner_text("#dbPozor")
    pg.click("#dbPozor button"); pg.wait_for_timeout(200)                         # jen bez fotky
    assert pg.locator("#dbOsoby .gk").count() == 3 and not pg.is_visible("#dbPozor")
    pg.click("#dbSide [data-pu='*']"); pg.click("#dbSide [data-sk='*']"); pg.wait_for_timeout(200)
    # výběr více karet pro hromadnou úpravu
    pg.hover(".gk[data-j='Jan Novák']"); pg.click(".gk[data-j='Jan Novák'] .gk-chk")
    assert pg.is_visible("#selbar") and "1" in pg.inner_text("#selPocet")
    pg.click("#selbar .ghost"); pg.wait_for_timeout(100)
    # klik na kartu otevře osobu
    pg.click(".gk[data-j='Petr Svoboda'] .gk-i"); pg.wait_for_timeout(700)
    assert pg.input_value("#eJm") == "Petr Svoboda"
    pg.click("#dlg .btn:has-text('Zrušit')"); pg.wait_for_timeout(200)
    # přepnutí na tabulku si program pamatuje
    pg.click("#dbPohled [data-po='tabulka']"); pg.wait_for_timeout(200)
    assert pg.locator("#dbOsoby tr[data-j]").count() == 4
    assert pg.evaluate("localStorage.getItem('dbPohled')") == "tabulka"


def test_kluby_karty(pg):
    pg.click("nav a[data-p=db]"); pg.click("#dbTabs a[data-tab=kluby]"); pg.wait_for_timeout(700)
    k = "#dbKluby .kl[data-k='HC Domácí']"
    assert pg.locator("#dbKluby .kl").count() == 2
    assert "Hráčů v soupisce: 2" in pg.inner_text(k) and "Pozná podle tváře 0 z 2" in pg.inner_text(k)
    assert not pg.is_visible(k + " [data-a='del']")                              # Smazat je schované v ⋯
    pg.click(k + " .kl-vice"); assert pg.is_visible(k + " [data-a='del']")
    pg.click("#p-db h1"); assert not pg.is_visible(k + " [data-a='del']")
    pg.fill(k + " .zk", "x"); pg.dispatch_event(k + " .zk", "change"); pg.wait_for_timeout(400)
    assert "=x17=" in pg.inner_text(k)
    pg.click(k + " [data-a='hraci']"); pg.wait_for_timeout(300)                  # Hráči → lidé z klubu
    assert pg.is_visible("#tab-osoby") and pg.input_value("#fKlub") == "HC Domácí"


def test_jmena_dlazdice_a_pravidlo(pg):
    pg.evaluate("document.querySelector('#selAkce').value='Zápas'; upravAkci()"); pg.wait_for_timeout(900)
    pg.evaluate("akSek('jmena',true,true)"); pg.wait_for_timeout(200)
    # chybný vlastní formát „<jmeno> <z klub>“ program pochopí jako „Jméno z klubu“
    assert pg.evaluate("document.querySelector('.jm-v.on').dataset.v") == "{jmeno} z {klub}"
    assert "(zleva) Jan Novák z HC Domácí a Petr Svoboda z HC Hosté" in pg.inner_text("#nahled")
    pg.click("#akSegN a[data-n='3']"); pg.wait_for_timeout(100)
    assert "(zleva) Jan Novák z HC Domácí, Tomáš Beneš z HC Domácí a Petr Svoboda z HC Hosté" in pg.inner_text("#nahled")
    pg.click("#akSegN a[data-n='1']"); pg.wait_for_timeout(100)
    assert "Na snímku Jan Novák z HC Domácí." in pg.inner_text("#nahled")      # jedno jméno bez „(zleva)“
    assert "3×:" in pg.inner_text("#jmPravidlo")
    # skupiny dlaždic a politická ukázka
    assert pg.inner_text("#aFormatVolby").count("doporučeno") == 2
    assert "primátor Jan Novák (ANO)" in pg.inner_text(".jm-v[data-v='{popis} {jmeno} ({strana})']")
    pg.click(".jm-v[data-v='{pm}']"); assert pg.input_value("#aFormat") == "{pm}"
    # vlastní formát ze štítků
    pg.click(".jm-v[data-v='vlastni']"); pg.wait_for_timeout(200)
    pg.evaluate("document.querySelector('#aFormatVlastni').value=''; fmtRender()")
    pg.click("#aFormatEd"); pg.click("#aFormatDilky .ak-chipadd:has-text('Funkce')"); pg.keyboard.type(" ")
    pg.click("#aFormatDilky .ak-chipadd:has-text('Jméno')"); pg.keyboard.type(" (")
    pg.click("#aFormatDilky .ak-chipadd:has-text('Strana')"); pg.keyboard.type(")")
    assert pg.evaluate("aktualniFormat()") == "{popis} {jmeno} ({strana})"
    # neznámá značka → kontrola upozorní
    pg.evaluate("document.querySelector('#aFormatVlastni').value='<jmeno> <klubovna>'; fmtRender(); nahled()")
    assert "neznámou značku" in pg.inner_text("#akKontrola") and "K doplnění" in pg.inner_text("#akStav")
    pg.evaluate("document.querySelector('#aFormat').value='{jmeno} z {klub}'; formatZmenen(); nahled()")
    pg.evaluate("ulozAkci(true)"); pg.wait_for_timeout(600)
    assert N.nacti_akci(N.AKCE / "Zápas.txt").format_jmena == "{jmeno} z {klub}"


def test_format_z_klubu_v_programu():
    """Zápis do fotky: přesně podle zvyklosti, i se starým chybným formátem „<z klub>“."""
    class O:
        popis = "útočník"; strana = ""; cislo = "17"; kod = ""; pm = ""; jmena = {}
        def __init__(s, k): s.klub = k
    f = normalizuj_format("<jmeno> <z klub>")
    assert f == "{jmeno} z {klub}"
    t = spoj_jmena([formatuj_jmeno(f, O("HC Vítkovice Ridera"), "Patrik Brůna"), formatuj_jmeno(f, O("HC Vítkovice Ridera"), "Šimon Stránský"),
                    formatuj_jmeno(f, O("HC Vítkovice Ridera"), "David Cienciala")], "(zleva)", "a")
    assert t == "(zleva) Patrik Brůna z HC Vítkovice Ridera, Šimon Stránský z HC Vítkovice Ridera a David Cienciala z HC Vítkovice Ridera"
    assert spoj_jmena([formatuj_jmeno(f, O("Rytíři Kladno"), "Jan Novák")], "(zleva)", "a") == "Jan Novák z Rytíři Kladno"
