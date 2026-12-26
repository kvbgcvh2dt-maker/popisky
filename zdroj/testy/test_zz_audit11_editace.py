"""Audit 11: Editace databáze – tečka v menu, Upravit, podezřelé fotky, Osoby, žádosti, Doktor, Nástroje."""
import time
import cv2
import numpy as np
import pytest
from playwright.sync_api import sync_playwright
from conftest import N, DATA, osoba
from popisky import server, doktor as DK, opravy as O, podezrele as PZ, sprava as S, spravci as SP, synchronizace as Y
from test_26_spravci_opravy import svet, _prepni, _sync, _lide  # noqa: F401


def _hlavni_spravce(g):
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Hlavní Správce"))
    _sync()


def test_smazana_podezrela_fotka_se_nevrati(monkeypatch):
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    sl = S._slozka_osoby("Joe Biden")
    cv2.imwrite(str(sl / "seda.jpg"), np.full((300, 300, 3), 128, np.uint8))
    nal = [{"klic": f"foto|joe biden|{f}", "typ": "foto", "jmeno": "Joe Biden", "soubor": f, "id": "", "duvody": ["bez_tvare"], "vaha": 3}
           for f in ("seda.jpg", "0.jpg")]
    nal.append({"klic": "nauceno|joe biden|x", "typ": "nauceno", "jmeno": "Joe Biden", "soubor": "x.jpg", "id": "0" * 16,
                "duvody": ["sum"], "vaha": 3})
    monkeypatch.setitem(PZ.STAV, "nalezy", nal)
    monkeypatch.setitem(PZ.STAV, "bezi", False)
    assert [x["soubor"] for x in PZ.prehled()["nalezy"]] == ["seda.jpg", "0.jpg"]     # neexistující naučená tvář pryč
    S.smaz_fotku("Joe Biden", "seda.jpg")
    assert [x["soubor"] for x in PZ.prehled()["nalezy"]] == ["0.jpg"]


def test_osoby_kolega_jen_jednou(monkeypatch):
    seznam = [{"j": "Karel Zkusebni", "s": "Politici", "f": 1}, {"j": "Karel Zkušební", "s": "Politici", "f": 2}]
    monkeypatch.setattr(Y, "prehled_repa", lambda *_a: {"obsah": {f"{Y.SLOZKA}/{k}/info.json": {"osoby": seznam} for k in ("Eva", "Petr")},
                                                       "cas": 0})
    o, = Y.sdilene_osoby()["osoby"]
    assert o["fotek"] == 6 and o["kdo"] == [{"clen": "Eva", "fotek": 3}, {"clen": "Petr", "fotek": 3}]


def test_vycistit_naucene_preklep(svet):
    _hlavni_spravce(svet)
    pred = len(Y.nacti_stav().get("opravy", {}))
    with pytest.raises(SP.ChybaSpravcu):
        DK.vycistit_naucene("Joe Bidenn")
    assert len(Y.nacti_stav().get("opravy", {})) == pred
    DK.vycistit_naucene("joe biden")
    assert len(Y.nacti_stav().get("opravy", {})) == pred + 1


def test_doktor_pri_shode_nabidne_jmeno_s_diakritikou(svet):
    osoba("Andrej Babiš", "Politici", DATA / "obama2.jpg")
    _hlavni_spravce(svet)
    n = next(x for x in DK.kontrola()["nalezy"] if x["napravit"] == "sloucit")
    assert n["data"] == {"z": "Andrej Babis", "do": "Andrej Babiš"}


@pytest.mark.parametrize("akce", ["zamitnout_zadost", "schvalit_spravce"])
def test_vyrizena_zadost_zmizi_hned(svet, monkeypatch, akce):
    monkeypatch.setattr(server, "_sync_brzy", lambda *_a: None)
    _hlavni_spravce(svet)
    _prepni("lukas", "petr"); _sync()
    O.do_fronty("zadosti/Petr.json", SP.zadost("Petr Novák")); _sync()
    _prepni("petr", "lukas"); _sync()
    z, = O.prehled()["zadosti"]
    r = server._sprava_sdileni({"akce": akce, "klic": z["klic"], "jmeno": z["jmeno"]})
    assert not r["zadosti"]
    _sync()
    assert not O.prehled()["zadosti"]
    assert any(s["jmeno"] == "Petr Novák" for s in SP.seznam()["spravci"]) == (akce == "schvalit_spravce")


def _cekej(pg, vyraz, s=8):
    k = time.time() + s
    while time.time() < k:
        if pg.evaluate(vyraz):
            return True
        pg.wait_for_timeout(80)
    return False


def test_okno_editace(svet, monkeypatch):
    monkeypatch.setattr(server, "_sync_brzy", lambda *_a: None)
    osoba("Andrej Babiš", "Politici", DATA / "obama2.jpg")
    S.uloz_osobu(None, {"jmeno": "Karel Bezfotky", "skupina": "Politici"})
    S.vytvor_skupinu("Hokej")
    for k in ("PRUVODCE_HOTOVO", "MOJE_DOTAZ", "JAZYK_POPISKU_DOTAZ", "SPRAVCE_OZNAMENO"):
        N.nastav_hodnotu(k, "ano")
    N.nastav_hodnotu("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())
    _hlavni_spravce(svet)
    # čeká jen hlášení (žádný návrh ani žádost)
    with Y.STAV_ZAMEK:
        st = Y.nacti_stav()
        st["hlaseni"] = {"h1": {"id": "h1", "kdo": "Petr", "popis": "Nejde to", "kdy": "2026-01-01T10:00:00", "velikost": 1}}
        Y._uloz_stav(st)
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 900}); chyby = []
            pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/")
            tecka = "document.querySelector('#badgeEdit').classList.contains('on')"
            assert _cekej(pg, tecka)
            pg.click('nav a[data-p="db"]'); assert _cekej(pg, "!!DB&&!DB_BEH")
            pg.evaluate("()=>{prepniTab('kluby'); document.querySelector('#fSkupina').value='Hokej'; document.querySelector('#fPuvod').value='sdilene'}")
            pg.click('nav a[data-p="editace"]')
            assert _cekej(pg, "!!SPR&&!!KV&&document.querySelectorAll('#kvSeznam .kv-r').length>0")
            assert pg.evaluate(tecka)
            # Upravit: zapomenutý filtr ani jiná karta osobu neschová
            pg.click('#kvSeznam .kv-r:has-text("Karel Bezfotky") .btn:not(.ghost)')
            assert _cekej(pg, "document.querySelector('#tab-osoby').style.display!=='none'&&document.querySelector('#dbOsoby').innerText.includes('Karel Bezfotky')")
            pg.click('nav a[data-p="editace"]')
            # Osoby: sloupec „U mě“ i bez otevřené Databáze
            pg.evaluate("()=>{DB=null; SO=null; nactiSdileneOsoby(true)}")
            pg.click('#edTaby a[data-e="osoby"]')
            assert _cekej(pg, "document.querySelector('#soSeznam').innerText.includes('✓')")
            # Stav kolegů: výsledek posledního příkazu
            pg.evaluate("()=>{KS=[{jmeno:'Eva',prikazy:{a:{typ:'resync',kdy:'2026-01-01',vysledek:'staré'},b:{typ:'prepocitat_naucene',kdy:'2026-01-02',vysledek:'přepočítáno osob: 7'}}}]; kresliKs()}")
            tx = pg.evaluate("document.querySelector('#ksTabulka').textContent")
            assert "přepočítáno osob: 7" in tx and "staré" not in tx
            # Nástroje: prázdná pole něco řeknou, Doktor se před sloučením u všech ptá a Zrušit nic neudělá
            pg.click('#edTaby a[data-e="nastroje"]')
            for pole in ("vnJmeno", "zpKdo"):
                pg.click(f".nt-blok:has(#{pole}) button")
                assert _cekej(pg, f"document.activeElement.id==='{pole}'")
            pg.click("#drBtn")
            assert _cekej(pg, "document.querySelectorAll('#drNalezy .btn').length>0")
            pg.click('#drNalezy .btn:has-text("Sloučit")')
            assert _cekej(pg, "document.querySelector('#ovl').classList.contains('on')")
            pg.click("#dlg .btns .btn.pri"); pg.wait_for_timeout(300)
            assert {"Andrej Babis", "Andrej Babiš"} <= set(_lide())
            pg.click('#drNalezy .btn:has-text("Sloučit")'); pg.wait_for_timeout(200)
            pg.click("#dlg .btns .btn.dng")
            assert _cekej(pg, "!document.querySelector('#drNalezy').innerText.includes('Babis')")
            assert "Andrej Babis" not in _lide() and "Andrej Babiš" in _lide()
            assert not chyby
            b.close()
    finally:
        srv.shutdown()


# ------------------------------------------------------------------ skryté nálezy, hledání v historii, otevření osoby
def test_kvalita_skryte_a_vraceni():
    from popisky import kvalita as KV
    S.uloz_osobu(None, {"jmeno": "Neymar", "skupina": "Politici"})
    k = "jmeno|Neymar"
    KV.v_poradku(k); KV.v_poradku("jmeno|Nikdo Takový")           # nález, který už neexistuje, se nepočítá
    r = KV.kontrola()
    assert r["skryto"] == 1 and [x["klic"] for x in r["skryte"]] == [k] and k not in {x["klic"] for x in r["nalezy"]}
    KV.vrat(k)
    r = KV.kontrola()
    assert r["skryto"] == 0 and not r["skryte"] and k in {x["klic"] for x in r["nalezy"]}


def test_podezrele_skryte_a_vraceni(monkeypatch):
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    cv2.imwrite(str(S._slozka_osoby("Joe Biden") / "seda.jpg"), np.full((300, 300, 3), 128, np.uint8))
    monkeypatch.setitem(PZ.STAV, "bezi", False)
    monkeypatch.setitem(PZ.STAV, "nalezy", PZ.proverit())
    k = "foto|joe biden|seda.jpg"
    PZ.oznac_v_poradku(k)
    r = PZ.prehled()
    assert [x["klic"] for x in r["skryte"]] == [k] and r["skryte"][0]["duvody"] and not r["nalezy"]
    PZ.vrat(k)                                                    # vrátí se hned, i s důvodem
    r = PZ.prehled()
    assert [x["klic"] for x in r["nalezy"]] == [k] and not r["skryte"]
    # po novém spuštění (bez prověření) jsou skryté vidět taky a jdou vrátit
    PZ.oznac_v_poradku(k); PZ._SKRYTE.clear(); monkeypatch.setitem(PZ.STAV, "nalezy", None)
    assert [x["jmeno"] for x in PZ.prehled()["skryte"]] == ["Joe Biden"]
    PZ.vrat(k)
    assert not PZ.prehled()["skryte"] and [x["klic"] for x in PZ.proverit()] == [k]
    # nové prověření naplní důvod i u skrytých; smazaná fotka ze skrytých zmizí
    PZ.oznac_v_poradku(k); assert not PZ.proverit() and PZ.prehled()["skryte"][0]["duvody"]
    S.smaz_fotku("Joe Biden", "seda.jpg")
    assert not PZ.prehled()["skryte"]


def test_okno_skryte_historie_osoby(svet, monkeypatch):
    monkeypatch.setattr(server, "_sync_brzy", lambda *_a: None)
    S.uloz_osobu(None, {"jmeno": "Neymar", "skupina": "Politici"})
    cv2.imwrite(str(S._slozka_osoby("Joe Biden") / "seda.jpg"), np.full((300, 300, 3), 128, np.uint8))
    for k in ("PRUVODCE_HOTOVO", "MOJE_DOTAZ", "JAZYK_POPISKU_DOTAZ", "SPRAVCE_OZNAMENO"):
        N.nastav_hodnotu(k, "ano")
    N.nastav_hodnotu("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())
    _hlavni_spravce(svet)
    O.zaznamenej("prejmenovat", {"z": "Xx Yy", "na": "Žofie Zkušební"})
    for i in range(320):                                          # hledá se i v tom, co se do seznamu nevejde
        O.zaznamenej("smazat_osobu", {"jmeno": f"Osoba Číslo{i}"})
    _sync()
    monkeypatch.setitem(PZ.STAV, "nalezy", None); monkeypatch.setitem(PZ.STAV, "cas", 0); PZ._SKRYTE.clear()
    PZ.oznac_v_poradku("foto|joe biden|seda.jpg")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.webkit.launch(); pg = b.new_page(viewport={"width": 1100, "height": 800}); chyby = []
            pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); assert _cekej(pg, "!!STAV.spravce")
            pg.click('nav a[data-p="editace"]')
            assert _cekej(pg, "!!SPR&&!!KV&&!!PZ&&!!SO")
            # Kvalita: skrýt → Skryté → Vrátit
            n = pg.evaluate("KV.nalezy.length")
            assert pg.locator('#kvFiltr a[data-f="skryte"]').count() == 0
            pg.locator("#kvSeznam .kv-r").first.locator(".btn.ghost").click()
            assert _cekej(pg, f"KV.nalezy.length==={n - 1}")
            assert pg.inner_text("#kvInfo") == ""                  # „Hledám…“ po načtení zmizí
            pg.click('#kvFiltr a[data-f="skryte"]')
            assert pg.locator("#kvSeznam .kv-r").count() == 1
            pg.click("#kvSeznam .kv-r .btn.ghost")
            assert _cekej(pg, f"KV.nalezy.length==={n}&&KV_F==='*'")
            # Podezřelé: skrytá fotka je vidět i bez prověření
            pg.click('#pzFiltr a[data-f="skryte"]')
            assert pg.locator("#pzSeznam .pz").count() == 1
            pg.click('#pzSeznam [data-a="zpet"]')
            assert _cekej(pg, "!PZ.skryte.length")
            assert "prověření" in pg.inner_text("#toast")
            # Historie: hledání bez háčků, podle data, nic nenalezeno
            pg.click('#edTaby a[data-e="historie"]')
            assert pg.locator("#spHist .sp-r").count() == 300 and "321" in pg.inner_text("#histInfo")
            pg.fill("#histHledat", "zofie zkusebni")
            assert pg.locator("#spHist .sp-r").count() == 1 and "Žofie Zkušební" in pg.inner_text("#spHist")
            d = time.localtime()
            pg.fill("#histHledat", f"žofie {d.tm_mday}. {d.tm_mon}. {d.tm_year}")
            assert pg.locator("#spHist .sp-r").count() == 1
            pg.fill("#histHledat", "nesmyslné slovo"); assert pg.locator("#spHist .sp-r").count() == 0
            pg.fill("#histHledat", ""); assert pg.locator("#spHist .sp-r").count() == 300
            # Osoby: klik otevře osobu; kterou nemám, jen hláška
            pg.click('#edTaby a[data-e="osoby"]')
            pg.click('#soSeznam tr[data-j="Joe Biden"]')
            assert _cekej(pg, "document.querySelector('#ovl').classList.contains('on')&&document.querySelector('#eJm').value==='Joe Biden'")
            pg.keyboard.press("Escape")
            pg.evaluate("()=>{soOtevri('Nikdo Neznámý')}")
            assert _cekej(pg, "document.querySelector('#toast').textContent.includes('Nikdo Neznámý')")
            assert not pg.evaluate("document.querySelector('#ovl').classList.contains('on')")
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
