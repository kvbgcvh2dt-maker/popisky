"""1.6.1: univerzální program – oblíbené hodnoty, rozpracovaný popisek, vlastní značky, čísla dresů jako volba,
standardní skupiny, univerzální vzory (a výměna starých), export „Vše“, žádné osobní údaje v programu."""
import json
import re
import shutil
import urllib.error
import urllib.request

import pytest
from conftest import N, DATA, osoba, akce, do_vstupu, hlavicky_aplikace
from popisky import server, oblibene as O
from popisky.zpracovani import vypln_popisek


def _api(port, cesta, data=None):
    if data is None:
        return json.loads(urllib.request.urlopen(urllib.request.Request(
            f"http://127.0.0.1:{port}{cesta}", headers=hlavicky_aplikace(False))).read())
    return json.loads(urllib.request.urlopen(urllib.request.Request(
        f"http://127.0.0.1:{port}{cesta}", json.dumps(data).encode(), hlavicky_aplikace())).read())


@pytest.fixture
def port():
    srv, p = server.spust_server(0)
    yield p
    srv.shutdown()


def test_oblibene_a_naposledy_pouzite(port):
    O.SOUBOR.unlink(missing_ok=True)
    akce("Vzor – politika", mesto="Vzorov")                     # vzory se do posledních nepočítají
    akce("Starý", mesto="Opava", kraj="Moravskoslezský", zeme="Česká republika", zdroj="Redakce A")
    d = O.nacti()
    assert d["pole"]["mesto"]["posledni"] == ["Opava"] and d["mesta"]["Opava"]["kraj"] == "Moravskoslezský"
    # uložení popisku přes API zapíše hodnoty jako naposledy použité
    _api(port, "/api/akce", {"nazev": "Nový", "popisek": "X", "pole": {"mesto": "Ostrava", "kraj": "Moravskoslezský", "zeme": "Česká republika"}})
    d = _api(port, "/api/oblibene")
    assert d["pole"]["mesto"]["posledni"][:2] == ["Ostrava", "Opava"]
    d = _api(port, "/api/oblibene", {"pole": "zdroj", "hodnota": "  Redakce   B ", "oblibena": True})
    assert d["pole"]["zdroj"]["oblibene"] == ["Redakce B"]
    d = _api(port, "/api/oblibene", {"pole": "zdroj", "hodnota": "redakce b", "oblibena": False})
    assert d["pole"]["zdroj"]["oblibene"] == []
    for spatne in ({"pole": "FileName", "hodnota": "x"}, {"pole": "mesto", "hodnota": "   "}):
        with pytest.raises(urllib.error.HTTPError):
            _api(port, "/api/oblibene", spatne)
    # poškozený soubor program neshodí
    O.SOUBOR.write_text('{"pole": {"mesto": {"oblibene": "nesmysl", "posledni": [1, null, "Brno"]}}, "mesta": []}')
    d = O.nacti()
    assert d["pole"]["mesto"]["posledni"] == ["Brno"] and d["pole"]["mesto"]["oblibene"] == [] and d["mesta"] == {}


def test_rozpracovany_popisek(port):
    assert _api(port, "/api/koncept")["koncept"] is None
    _api(port, "/api/koncept", {"zaklad": "", "data": {"nazev": "Rozdělaný", "popisek": "Text %DATUM%"}})
    k = _api(port, "/api/koncept")["koncept"]
    assert k["zaklad"] == "" and k["data"]["popisek"] == "Text %DATUM%"
    with pytest.raises(urllib.error.HTTPError):
        _api(port, "/api/koncept", {"zaklad": "", "data": {"x": "a" * 300_000}})
    with pytest.raises(urllib.error.HTTPError):
        _api(port, "/api/koncept", {"zaklad": "", "data": "nesmysl"})
    _api(port, "/api/akce", {"nazev": "Rozdělaný", "popisek": "Text %DATUM%"})      # uložení koncept smaže
    assert _api(port, "/api/koncept")["koncept"] is None
    _api(port, "/api/koncept", {"zaklad": "A", "data": {"a": 1}})
    _api(port, "/api/koncept", {"smazat": True})
    assert _api(port, "/api/koncept")["koncept"] is None


def test_vlastni_znacky(port):
    _api(port, "/api/nastaveni", {"klic": "ZNACKY", "hodnota": "$$"})
    assert N.normalizuj_znacky("Akce, $DATUM$. [[Na snímku $JMENA$.]] <MESTO>") == "Akce, %DATUM%. [[Na snímku %JMENA%.]] %MESTO%"
    _api(port, "/api/nastaveni", {"klic": "ZNACKY", "hodnota": "«»"})
    assert vypln_popisek(N.normalizuj_znacky("«JMENA»"), "Jan Novák", {}) == "Jan Novák"
    for spatne in ("{}", "ab", "<<<", "", "\n\n", "[]"):
        with pytest.raises(urllib.error.HTTPError):
            _api(port, "/api/nastaveni", {"klic": "ZNACKY", "hodnota": spatne})


def test_cisla_dresu_jako_volba(port):
    _api(port, "/api/akce", {"nazev": "Politika", "popisek": "X", "dresy": False, "tymy": [{"klub": "HC A", "barva": ""}]})
    a = N.nacti_akci(N.AKCE / "Politika.txt")
    assert a.tymy == [] and not a.dresy
    _api(port, "/api/akce", {"nazev": "Hokej", "popisek": "X", "dresy": True, "tymy": []})
    a = N.nacti_akci(N.AKCE / "Hokej.txt")
    assert a.dresy and _api(port, "/api/akce?nazev=Hokej")["dresy"] is True


def test_standardni_skupiny_jednou():
    for s in ("Politici", "Hokej", "Fotbal", "Reportáž"):
        shutil.rmtree(N.TVARE / s, ignore_errors=True)
    N.odeber_hodnotu("SKUPINY_ZALOZENY")
    server._zaloz_skupiny()
    from popisky.databaze import Databaze
    assert {"Politici", "Hokej", "Fotbal", "Reportáž"} <= set(Databaze().skupiny())
    (N.TVARE / "Reportáž").rmdir()                     # smazaná skupina se nevrací
    server._zaloz_skupiny()
    assert not (N.TVARE / "Reportáž").exists()


def test_stare_vzory_se_vymeni_za_univerzalni():
    for f in N.AKCE.glob("*.txt"):
        f.unlink()
    for f in (N.PROGRAM / "vzory" / "_puvodni" / "cs").glob("*.txt"):
        shutil.copy(f, N.AKCE / f.name)
    upraveny = N.nacti_akci(N.AKCE / "Vzor – fotbal.txt")
    upraveny.popisek = "Můj fotbal %DATUM%"
    N.uloz_akci(upraveny, N.AKCE / "Vzor – fotbal.txt")
    server._dopln_vzory("cs")
    h = N.nacti_akci(N.AKCE / "Vzor – hokej.txt")
    assert "Ostrava" not in (N.AKCE / "Vzor – hokej.txt").read_text() and h.tymy == [] and h.dresy and h.mesto == ""
    assert N.nacti_akci(N.AKCE / "Vzor – fotbal.txt").popisek == "Můj fotbal %DATUM%"       # upravený zůstal
    assert not N.nacti_akci(N.AKCE / "Vzor – reportáž.txt").dresy


def test_program_neobsahuje_osobni_udaje():
    """Výchozí texty, vzory a příklady jsou univerzální – jméno autora jen v informacích o aplikaci."""
    html = (N.PROGRAM / "ui" / "index.html").read_text(encoding="utf-8")
    bez_autora = html.replace("© 2026 Lukáš Kaboň", "").replace("info@lukaskabon.cz", "")
    for zakazane in ("Lukáš", "Kaboň", "Deník", "MAFRA"):
        assert zakazane not in bez_autora, zakazane
    for f in list((N.PROGRAM / "vzory").glob("[a-z][a-z]/*.txt")) + list((N.PROGRAM / "popisky").glob("*.py")):
        t = f.read_text(encoding="utf-8")
        for zakazane in ("Lukáš", "Kaboň", "Deník", "Ostrava", "Vítkovice", "Baník"):
            assert zakazane not in t, (f.name, zakazane)


def test_okno_oblibene_koncept_export(port):
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    akce("Starý", mesto="Opava", kraj="Moravskoslezský", zeme="Česká republika")
    O.SOUBOR.unlink(missing_ok=True)
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 950})
        chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
        # nový popisek: kraj a země z posledně použitých, po výběru města se doplní
        pg.click("text=+ Nový popisek"); pg.wait_for_timeout(600)
        assert pg.input_value("#pKraj") == "Moravskoslezský" and pg.input_value("#pZeme") == "Česká republika"
        pg.fill("#pKraj", ""); pg.fill("#pMesto", "Opava"); pg.dispatch_event("#pMesto", "change")
        assert pg.input_value("#pKraj") == "Moravskoslezský"
        pg.click("#hv_mesto"); pg.wait_for_timeout(300)
        assert pg.inner_text("#hv_mesto") == "★" and O.nacti()["pole"]["mesto"]["oblibene"] == ["Opava"]
        # rozpracovaný popisek přežije zavření okna
        pg.fill("#aNazev", "Rozdělaná akce"); pg.fill("#aPopisek", "Ještě nedopsáno <DATUM>"); pg.wait_for_timeout(1200)
        pg.reload(); pg.wait_for_timeout(800)
        pg.click("text=+ Nový popisek"); pg.wait_for_timeout(700)
        assert pg.input_value("#aNazev") == "Rozdělaná akce" and "nedopsáno" in pg.input_value("#aPopisek")
        assert pg.is_visible("#konceptBar")
        pg.click("#konceptBar a"); pg.wait_for_timeout(700)
        assert pg.input_value("#aNazev") == "" and not pg.is_visible("#konceptBar")
        # sport: týmy jsou schované, dokud se nezapnou čísla dresů
        assert not pg.is_visible("#aTymy + button")
        pg.click("label:has(#aDresy)"); assert pg.is_visible("#aTymy + button")
        # export databáze: „Vše“ přepíná všechny skupiny
        pg.click("nav a[data-p=db]"); pg.click("#dbTabs a[data-tab=sdileni]"); pg.wait_for_timeout(400)
        pg.click("#expSkupiny .chip.vse")
        assert pg.eval_on_selector_all("#expSkupiny .chip.on[data-v]", "e=>e.length") == 0
        pg.click("#expSkupiny .chip.vse")
        vse = pg.eval_on_selector_all("#expSkupiny .chip[data-v]", "e=>e.map(x=>x.dataset.v)")
        assert {"Politici", "Reportáž"} <= set(vse) and pg.eval_on_selector_all("#expSkupiny .chip.on[data-v]", "e=>e.length") == len(vse)
        # vlastní značky v editoru
        pg.click("nav a[data-p=akce]"); pg.wait_for_timeout(600)
        pg.fill("#aPopisek", "Akce <DATUM>, <JMENA>")
        pg.select_option("#aZnacky", "*"); pg.wait_for_timeout(200)
        pg.fill("#dlgZ1", "$"); pg.fill("#dlgZ2", "$"); pg.click("#dlg .btn.pri"); pg.wait_for_timeout(500)
        assert pg.input_value("#aPopisek") == "Akce $DATUM$, $JMENA$" and N.nacti_nastaveni()["ZNACKY"] == "$$"
        assert not chyby, chyby
        b.close()


def test_soubezny_zapis_nastaveni_nic_neztrati():
    """Server zapisuje nastavení z více vláken – žádná hodnota se nesmí ztratit."""
    import threading
    chyby = []

    def pis(i):
        try:
            for j in range(15):
                N.nastav_hodnotu(f"TEST_{i}", f"hodnota {j}")
                N.nacti_nastaveni()
        except Exception as e:
            chyby.append(e)
    vlakna = [threading.Thread(target=pis, args=(i,)) for i in range(12)]
    [v.start() for v in vlakna]
    [v.join() for v in vlakna]
    obsah = N.NASTAVENI_SOUBOR.read_text(encoding="utf-8")
    assert not chyby and all(f"TEST_{i} = hodnota 14" in obsah for i in range(12)), obsah
    assert not list(N.NASTAVENI_SOUBOR.parent.glob("nastaveni.txt.*.tmp"))
    for i in range(12):
        N.odeber_hodnotu(f"TEST_{i}")
