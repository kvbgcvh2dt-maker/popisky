"""2.3.0: nový panel Upravit popisek – editor se štítky, sbalitelné sekce, ukázka ve fotce, kontrola,
import šablony z Photo Mechanicu přes tlačítko a Moje šablony (uložit, použít, výchozí, smazat)."""
import os, pytest
from pathlib import Path
from playwright.sync_api import sync_playwright
from conftest import N, DATA, osoba, akce
from popisky import server

XMP = Path(__file__).parent / "data_pm" / "Denik_sport.XMP"


@pytest.fixture(params=["webkit", "chromium"])
def pg(request):
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano"); N.nastav_hodnotu("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    akce("Zápas", popisek="Utkání <DATUM>. [[Na snímku <JMENA>.]]", skupiny=["Politici"], klicova_slova=["sport"])
    srv, port = server.spust_server(0)
    with sync_playwright() as pw:
        try:
            b = getattr(pw, request.param).launch()
        except Exception:
            pytest.skip(request.param + " není nainstalovaný")
        p = b.new_page(viewport={"width": 1440, "height": 900}); ch = []
        p.on("pageerror", lambda e: ch.append(str(e)))
        p.goto(f"http://127.0.0.1:{port}/"); p.wait_for_timeout(900)
        p.chyby = ch
        yield p
        b.close()
    srv.shutdown()
    assert not ch, ch


def otevri(pg, nazev="Zápas"):
    pg.evaluate(f"document.querySelector('#selAkce').value={nazev!r}; upravAkci()"); pg.wait_for_timeout(900)


def test_editor_stitky_a_ulozeni(pg):
    otevri(pg)
    ed = pg.locator("#aEditor")
    assert ed.locator(".ak-tok.datum").count() == 1 and ed.locator(".ak-opt .ak-tok.jmena").count() == 1
    assert "<DATUM>" not in ed.inner_text()                        # značky jako štítky, ne <DATUM>
    # psaní a vkládání štítku na místo kurzoru
    ed.click(); pg.keyboard.press("Control+End"); pg.keyboard.press("End")
    pg.keyboard.type(" Ostrava, ")
    pg.click(".ak-chipadd:has(.ak-tok.mesto)")
    assert pg.input_value("#aPopisek") == "Utkání <DATUM>. [[Na snímku <JMENA>.]] Ostrava, <MESTO>"
    # označený text → volitelná část
    pg.evaluate("aPopisekNastav('Akce. Foto zleva.'); akSek('text',true,true)")
    pg.evaluate("edVyber('Foto zleva.')"); pg.click(".ak-chipadd:has-text('Volitelná část')")
    assert pg.input_value("#aPopisek") == "Akce. [[Foto zleva.]]"
    # vložení textu ze schránky jen jako čistý text, Enter = nový řádek
    pg.evaluate("aPopisekNastav('A'); akSek('text',true,true)"); ed.click(); pg.keyboard.press("Control+End"); pg.keyboard.press("End")
    pg.keyboard.press("Enter"); pg.keyboard.type("B")
    assert pg.input_value("#aPopisek") == "A\nB"
    # textový režim pro pokročilé
    pg.click("#akTextMod"); assert pg.is_visible("#aPopisek") and not pg.is_visible("#aEditor")
    pg.fill("#aPopisek", "Konec <DATUM>. [[Na snímku <JMENA>.]]"); pg.click("#akTextMod")
    assert pg.locator("#aEditor .ak-tok").count() == 2
    # uložit → znovu otevřít → stejné
    pg.evaluate("ulozAkci(true)"); pg.wait_for_timeout(600)
    assert N.nacti_akci(N.AKCE / "Zápas.txt").popisek == "Konec %DATUM%. [[Na snímku %JMENA%.]]"
    otevri(pg)
    assert pg.input_value("#aPopisek") == "Konec <DATUM>. [[Na snímku <JMENA>.]]"


def test_sekce_ukazka_a_kontrola(pg):
    otevri(pg)
    assert pg.evaluate("[...document.querySelectorAll('#p-akce .ak-sek.open')].map(x=>x.dataset.sek)") == ["text"]
    assert not pg.is_visible("#pAutor")
    assert "Hledá" in pg.inner_text("#akVeta_koho")
    assert "K doplnění: 2" in pg.inner_text("#akStav")          # autor a copyright chybí
    pg.click("#akKontrola a >> nth=0"); pg.wait_for_timeout(300)  # proklik z kontroly otevře Údaje do fotky
    assert pg.is_visible("#pAutor") and not pg.is_visible("#aEditor")
    pg.fill("#pAutor", "Lukáš Kaboň"); pg.fill("#pPrava", "Deník"); pg.wait_for_timeout(100)
    assert "Připraveno" in pg.inner_text("#akStav") and "Lukáš Kaboň" in pg.inner_text("#akIptc")
    pg.click("#nahled"); pg.wait_for_timeout(200)                 # proklik z ukázky na text
    assert pg.is_visible("#aEditor")
    assert "Na snímku" in pg.inner_text("#nahled") and pg.locator("#akFoto .ak-box").count() == 2
    pg.click("#akNikoho"); pg.wait_for_timeout(100)               # když nikoho nepozná: volitelná část zmizí
    assert "Na snímku" not in pg.inner_text("#nahled") and pg.locator("#akFoto .ak-box").count() == 0
    pg.click("#akSek_text>header"); pg.wait_for_timeout(100)      # klik na otevřenou sekci ji sbalí
    assert not pg.evaluate("document.querySelector('#akSek_text').classList.contains('open')")


def test_import_sablony_z_photo_mechanicu(pg):
    pg.evaluate("novaAkce()"); pg.wait_for_timeout(1000)
    pg.set_input_files("#fileXmp", str(XMP)); pg.wait_for_timeout(1500)
    pop = pg.input_value("#aPopisek")
    assert "Hokejová extraliga" in pop
    assert pg.input_value("#aSlova") == "sport, hokej, extraliga"
    assert pg.input_value("#aHeadline") == "Extraliga: Vítkovice – Třinec"
    assert pg.input_value("#pAutor") == "Lukáš Kaboň" and pg.input_value("#pPrava") == "Deník"
    assert pg.input_value("#pMesto") == "Ostrava" and pg.input_value("#pZeme") == "Česká republika"
    assert pg.input_value("#pTitle") == "Hokej Vitkovice Trinec"
    assert pg.input_value("#pKodZeme") == "CZE" and pg.input_value("#pJobId") == "LK103"
    assert pg.input_value("#aNazev") == "Denik_sport"
    assert pg.locator("#aEditor .ak-tok.mesto").count() == 1         # město z šablony → štítek Město
    assert "Ostrava" in pg.inner_text("#akIptc")
    assert "neobsahuje" in pg.inner_text("#akKontrola")             # šablona s hotovými jmény → upozorní
    pg.evaluate("aPopisekNastav($('#aPopisek').value.replace(/ Na snímku.*$/,'')); akSek('text',true,true)")
    pg.locator("#aEditor").click(); pg.keyboard.press("Control+End"); pg.keyboard.press("End")
    pg.click(".ak-chipadd:has-text('Volitelná část')")              # doplní „Na snímku <JMENA>.“
    assert pg.locator("#aEditor .ak-opt .ak-tok.jmena").count() == 1 and "Připraveno" in pg.inner_text("#akStav")
    assert "vyplněno" in pg.inner_text("#akVeta_pokrocile")
    pg.evaluate("ulozAkci(true)"); pg.wait_for_timeout(700)
    a = N.nacti_akci(N.AKCE / "Denik_sport.txt")
    assert a.autor == "Lukáš Kaboň" and a.klicova_slova == ["sport", "hokej", "extraliga"] and "%JMENA%" in a.popisek


def test_moje_sablony(pg):
    otevri(pg)
    assert "Ulož si svůj standardní popisek" in pg.inner_text("#akSabSeznam")
    pg.click("#akSekce_x" if False else "#akSek_udaje>header"); pg.fill("#pAutor", "Lukáš Kaboň"); pg.fill("#pPrava", "Deník")
    pg.click("text=+ Uložit jako šablonu"); pg.wait_for_timeout(200)
    pg.fill("#dlgSab", "Deník – sport"); assert pg.is_checked("#dlgSabVych")   # první šablona = výchozí
    pg.click("#dlg .btn.pri"); pg.wait_for_timeout(500)
    assert pg.locator("#akSabSeznam .ak-sab").count() == 1 and pg.locator("#akSabSeznam .ak-sab.vych").count() == 1
    # nový popisek začne z výchozí šablony – doplní se jen text a klíčová slova
    pg.evaluate("novaAkce()"); pg.wait_for_timeout(1000)
    assert pg.input_value("#aNazev") == "" and pg.input_value("#pAutor") == "Lukáš Kaboň"
    assert pg.input_value("#aPopisek") == "Utkání <DATUM>. [[Na snímku <JMENA>.]]"
    # použití šablony do jiného popisku (s potvrzením, protože už má text)
    otevri(pg, "Zápas"); pg.evaluate("aPopisekNastav('jiný text')"); pg.fill("#aSlova", "x")
    pg.click("#akSabSeznam .ak-sab"); pg.wait_for_timeout(200); pg.click("#dlg .btn.pri"); pg.wait_for_timeout(500)
    # 2.8.8 (přání uživatele): šablona v uloženém popisku převezme i název – Uložit pak původní „Zápas“ nepřepíše
    assert pg.input_value("#aNazev") == "Deník – sport" and pg.input_value("#aSlova") == "sport"
    # správa: zrušit výchozí a smazat (dvojklik na Smazat)
    pg.click("#akSabSprava"); pg.wait_for_timeout(200)
    pg.click("#dlgSabList .btn:has-text('Výchozí – zrušit')"); pg.wait_for_timeout(300)
    assert pg.locator("#akSabSeznam .ak-sab.vych").count() == 0
    pg.click("#dlgSabList .btn.dng"); pg.wait_for_timeout(100); assert pg.locator("#akSabSeznam .ak-sab").count() == 1
    pg.click("#dlgSabList .btn.dng"); pg.wait_for_timeout(400)
    assert pg.locator("#akSabSeznam .ak-sab").count() == 0
    assert not list((N.AKCE / "sablony").glob("*.json"))
