"""2.7.5 – karty klubů zarovnané + kdo klub vytvořil (správce), okno o nové verzi, skrytí lišty
„X lidí nemá fotku“, Označit vše v Databázi."""
import json
from conftest import N, DATA, osoba
from popisky import server, sprava as SPV, synchronizace as S


def _stranka(pw, port, spravce=True, route=None):
    b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1500, "height": 950})
    chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
    if route:
        pg.route("**/api/aktualizace", route)
    pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
    return b, pg, chyby


def _zaklad(monkeypatch, spravce=True):
    # SPRAVCE_OZNAMENO: jinak po 3 s vyskočí okno „Jsi správce“ a v pomalém běhu zakryje tlačítka (audit 7 W)
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip()),
                 ("SPRAVCE_OZNAMENO", "ano")]:
        N.nastav_hodnotu(k, v)
    monkeypatch.setattr(server, "_jsem_spravce", lambda: spravce)
    monkeypatch.setattr(S, "nastaveni", lambda: {"repo": "", "jmeno": "Lukáš", "minut": 15})


def test_autor_klubu(monkeypatch):
    _zaklad(monkeypatch)
    SPV.vytvor_klub("HC Moje", "Hokej")
    SPV.AUTOR_KONTEXT.jmeno = "Eva"            # jako při synchronizaci od kolegyně
    try:
        SPV.vytvor_klub("HC Od Evy", "Hokej")
    finally:
        SPV.AUTOR_KONTEXT.jmeno = None
    SPV.prejmenuj_klub("HC Od Evy", "HC Evin")
    au = SPV.autori_klubu()
    assert au["hc moje"]["autor"] == "Lukáš" and au["hc evin"]["autor"] == "Eva" and "hc od evy" not in au
    kl = {k["nazev"]: k for k in SPV.prehled()["kluby"]}
    assert kl["HC Moje"]["autor"] == "Lukáš" and kl["HC Evin"]["autor"] == "Eva"


def test_karty_klubu_zarovnane_a_autor_jen_pro_spravce(monkeypatch):
    from playwright.sync_api import sync_playwright
    _zaklad(monkeypatch)
    SPV.vytvor_klub("HC Velmi Dlouhý Název Klubu Testovací Ridera", "Hokej")
    SPV.vytvor_klub("HC Krátký", "Hokej")
    SPV.uloz_osobu(None, {"jmeno": "Jan Hráč", "skupina": "Hokej", "klub": "HC Krátký", "cislo": "7"})
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b, pg, chyby = _stranka(pw, port)
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(600)
            pg.evaluate("prepniTab('kluby')"); pg.wait_for_timeout(500)
            assert "Vytvořil: Lukáš" in pg.inner_text("#dbKluby")
            # tlačítka (Hráči, Export pro PM) jsou ve všech kartách ve stejné výšce
            topy = pg.eval_on_selector_all("#dbKluby .kl .kl-akce", "e=>e.map(x=>Math.round(x.getBoundingClientRect().top))")
            assert len(set(topy)) == 1, topy
            vysky = pg.eval_on_selector_all("#dbKluby .kl .kl-meta small", "e=>e.map(x=>x.getBoundingClientRect().height)")
            assert max(vysky) < 20                                          # údaje se nezalamují na dva řádky
            # klik na kartu klubu = soupiska jeho lidí (i když byl jiný filtr)
            pg.evaluate("$('#fHledat').value='nic takového'")
            pg.click('#dbKluby .kl[data-k="HC Krátký"] .kl-poz'); pg.wait_for_timeout(400)
            assert pg.input_value("#fKlub") == "HC Krátký" and "Jan Hráč" in pg.inner_text("#dbOsoby")
            # klik na výběr sportu kartu neotevře
            pg.evaluate("prepniTab('kluby')"); pg.wait_for_timeout(300)
            pg.click('#dbKluby .kl[data-k="HC Krátký"] select.sp'); pg.wait_for_timeout(200)
            assert pg.is_visible("#dbKluby")
            assert not chyby, chyby
            b.close()
        monkeypatch.setattr(server, "_jsem_spravce", lambda: False)
        with sync_playwright() as pw:
            b, pg, chyby = _stranka(pw, port)
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(600)
            pg.evaluate("prepniTab('kluby')"); pg.wait_for_timeout(500)
            assert "Vytvořil" not in pg.inner_text("#dbKluby")
            b.close()
    finally:
        srv.shutdown()


def test_lista_bez_fotky_jde_skryt_a_oznacit_vse(monkeypatch):
    from playwright.sync_api import sync_playwright
    _zaklad(monkeypatch)
    for i in range(3):
        SPV.uloz_osobu(None, {"jmeno": f"Hráč Bezfotky{i}", "skupina": "Hokej"})
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b, pg, chyby = _stranka(pw, port)
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(800)
            assert pg.is_visible("#dbPozor")
            pg.click("#dbPozor .db-pozor-x"); pg.wait_for_timeout(200)
            assert pg.is_hidden("#dbPozor")
            pg.evaluate("kresliOsoby()"); pg.wait_for_timeout(100)
            assert pg.is_hidden("#dbPozor")                                  # zůstane skrytá
            # Označit vše → všichni (podle filtru) vybraní, lišta pro hromadnou úpravu
            pg.click("#btnOznacVse"); pg.wait_for_timeout(200)
            assert pg.evaluate("VYBER.size") == 4 and pg.is_visible("#selbar")
            assert "Zrušit výběr" in pg.inner_text("#btnOznacVse")
            pg.click("#btnOznacVse"); pg.wait_for_timeout(200)
            assert pg.evaluate("VYBER.size") == 0
            # s filtrem jen Hokej
            pg.evaluate("$('#fSkupina').value='Hokej'; kresliOsoby()"); pg.click("#btnOznacVse"); pg.wait_for_timeout(200)
            assert pg.evaluate("VYBER.size") == 3
            b.close()
        SPV.uloz_osobu(None, {"jmeno": "Hráč Novy", "skupina": "Hokej"})   # přibyl další bez fotky → lišta je zpět
        with sync_playwright() as pw:
            b, pg, chyby = _stranka(pw, port)
            pg.evaluate("localStorage.setItem('dbPozorSkryto','3')")
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(800)
            assert pg.is_visible("#dbPozor")
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()


def _akt(auto, pripravena):
    nov = [{"verze": "9.9.9", "datum": "2027-01-01", "poznamky": {"cs": "• Super novinka"}}]
    return {"verze": "2.7.5", "url": "x", "auto": auto, "lze_restart": True, "pripravena": "9.9.9" if pripravena else None,
            "stav": {"posledni_kontrola": 1, "nove": {"aplikace": {"verze": "9.9.9", "novinky": nov}}}, "modely": [], "nabidka": []}


def test_okno_o_nove_verzi(monkeypatch):
    from playwright.sync_api import sync_playwright
    _zaklad(monkeypatch)
    srv, port = server.spust_server(0)
    try:
        for auto, prip, nadpis, tlacitko in [(True, True, "Stažena nová verze 9.9.9", "Restartovat teď"),
                                             (False, False, "Je k dispozici nová verze 9.9.9", "Stáhnout a nainstalovat")]:
            data = _akt(auto, prip)
            with sync_playwright() as pw:
                b, pg, chyby = _stranka(pw, port, route=lambda r, *_a, d=data: r.fulfill(status=200, content_type="application/json", body=json.dumps(d)))
                pg.evaluate("()=>{hlidejAktualizace()}"); pg.wait_for_timeout(600)
                assert pg.is_visible("#dlg") and nadpis in pg.inner_text("#dlg") and "Super novinka" in pg.inner_text("#dlg")
                assert tlacitko in pg.inner_text("#dlg .btns")
                pg.click("#dlg .btns .btn:not(.pri)"); pg.wait_for_timeout(200)
                pg.evaluate("()=>{hlidejAktualizace()}"); pg.wait_for_timeout(500)
                assert not pg.is_visible("#dlg")                                # stejná verze se znovu neohlásí
                assert not chyby, chyby
                b.close()
        # zapnutá automatika, verze se teprve stahuje → nic nevyskočí
        data = _akt(True, False)
        with sync_playwright() as pw:
            b, pg, chyby = _stranka(pw, port, route=lambda r, *_a: r.fulfill(status=200, content_type="application/json", body=json.dumps(data)))
            pg.evaluate("()=>{hlidejAktualizace()}"); pg.wait_for_timeout(500)
            assert not pg.is_visible("#dlg")
            b.close()
    finally:
        srv.shutdown()
