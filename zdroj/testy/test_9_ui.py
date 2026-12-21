"""Okno aplikace v prohlížeči: všechny stránky ve 4 jazycích + hlavní postupy proklikané jako uživatel."""
import shutil, time
import pytest
from playwright.sync_api import sync_playwright
from conftest import N, DATA, osoba
from popisky import server, sprava as S
from popisky.sdileni import export_databaze


@pytest.fixture(scope="module")
def adresa():
    srv, port = server.spust_server()
    yield f"http://127.0.0.1:{port}/"
    srv.shutdown()


@pytest.fixture
def stranka(adresa, monkeypatch):
    monkeypatch.setattr(server, "_otevri", lambda *a: None)
    monkeypatch.setattr(server, "_ukaz_soubor", lambda *a: None)
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")      # průvodce testuje samostatný test
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(bypass_csp=True, viewport={"width": 1280, "height": 860})
        chyby = []
        pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.on("console", lambda m: chyby.append(m.text) if m.type == "error" else None)
        def _resp(r):
            if r.status >= 400:
                try:
                    telo = r.text()[:200]
                except Exception:
                    telo = "?"
                print("HTTP", r.status, r.url, telo)
        pg.on("response", _resp)
        pg.goto(adresa); pg.wait_for_timeout(600)
        pg.chyby = chyby
        yield pg
        b.close()
    assert not chyby, chyby


def ceka(pg, text, timeout=15000):
    pg.wait_for_function("t => document.querySelector('#toast').classList.contains('on') && document.querySelector('#toast').textContent.includes(t)", arg=text, timeout=timeout)
    return True


@pytest.mark.parametrize("jazyk,nadpis", [("cs", "Databáze"), ("en", "Database"), ("sk", "Databáza"), ("hu", "Adatbázis")])
def test_vsechny_stranky_ve_vsech_jazycich(stranka, jazyk, nadpis):
    pg = stranka
    S.uloz_osobu(None, {"jmeno": "Eva Malá", "skupina": "Politici", "strana": "X"})
    pg.click(f"#lang a[data-l={jazyk}]"); pg.wait_for_timeout(200)
    for p in ("popsat", "akce", "db", "uceni", "nastaveni"):
        pg.click(f"nav a[data-p={p}]"); pg.wait_for_timeout(350)
        if p == "db":
            assert pg.inner_text("#p-db h1") == nadpis
            for tab in ("osoby", "kluby", "skupiny", "strany", "sdileni"):
                pg.click(f"#dbTabs a[data-tab={tab}]"); pg.wait_for_timeout(150)
                assert pg.is_visible(f"#tab-{tab}")
    prazdne = pg.eval_on_selector_all("[data-t]", "els => els.filter(e => !e.innerHTML.trim()).map(e => e.dataset.t)")
    assert not prazdne, prazdne
    pg.reload(); pg.wait_for_timeout(600)
    assert pg.get_attribute(f"#lang a[data-l={jazyk}]", "class") == "on"      # jazyk si pamatuje
    pg.click("#lang a[data-l=cs]")


def test_akce_klub_a_osoba_pres_okno(stranka):
    pg = stranka
    pg.click("nav a[data-p=db]"); pg.click("#dbTabs a[data-tab=kluby]")
    pg.click("text=+ Nový klub / tým"); pg.fill("#nkNazev", "HC Vítkovice Ridera"); pg.click("#dlg .btn.pri")
    pg.wait_for_selector("#dbKluby .kl[data-k='HC Vítkovice Ridera']")
    # nová osoba s fotkou
    pg.click("#dbTabs a[data-tab=osoby]"); pg.click("text=+ Přidat osobu")
    pg.fill("#eJm", "Barack Obama"); pg.fill("#eSk", "Politici"); pg.fill("#eSt", "Demokraté")
    pg.select_option("#eKl", "HC Vítkovice Ridera"); pg.fill("#eCi", "44")
    pg.set_input_files("#eFile", [str(DATA / "obama.jpg")]); pg.wait_for_timeout(300)
    assert pg.locator("#eFotky .nova").count() == 1
    pg.click("#dlg .btn.pri"); assert ceka(pg, "Uloženo")
    try:
        pg.evaluate("dbPohled('tabulka')"); pg.wait_for_selector("#dbOsoby tr[data-j='Barack Obama']", timeout=10000)
    except Exception:
        print("DIAG tab:", pg.is_visible("#tab-osoby"), "ovl:", pg.get_attribute("#ovl", "class"),
              "filtry:", pg.eval_on_selector_all("#tab-osoby select", "e=>e.map(x=>x.value)"),
              "hledat:", pg.input_value("#fHledat"), "\nOSOBY:", pg.inner_text("#dbOsoby")[:300],
              "\nDB:", [o["jmeno"] for o in S.prehled()["osoby"]], "\nCHYBY:", pg.chyby)
        pg.screenshot(path="/tmp/diag.png")
        raise
    o = {x["jmeno"]: x for x in S.prehled()["osoby"]}["Barack Obama"]
    assert (o["skupina"], o["strana"], o["klub"], o["cislo"], o["fotek"]) == ("Politici", "Demokraté", "HC Vítkovice Ridera", "44", 1)
    # akce s týmem
    pg.click("nav a[data-p=akce]"); pg.wait_for_timeout(400)
    pg.evaluate("document.querySelectorAll('#p-akce .ak-sek').forEach(x=>x.classList.add('open'))")   # 2.3.0: sekce
    pg.fill("#aNazev", "Zápas"); pg.evaluate("t=>aPopisekNastav(t)", "Ostrava. ")
    pg.click(".ak-chipadd:has-text('Volitelná část')")
    pg.click("label:has(#aDresy)"); pg.wait_for_timeout(200)          # sport: zapnout čísla dresů → tým se předvyplní
    assert "Na snímku" in pg.inner_text("#nahled") and "Jan Novák" in pg.inner_text("#nahled")
    pg.click("text=Uložit popisek"); assert ceka(pg, "uložen")
    a = N.nacti_akci(N.AKCE / "Zápas.txt")
    assert a.popisek == "Ostrava. [[Na snímku %JMENA%.]]" and a.tymy == [("HC Vítkovice Ridera", "")]   # výchozí barva = Automaticky


def test_popsani_fotek_v_okne(stranka):
    pg = stranka
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    N.uloz_akci(N.Akce(nazev="Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", prepsat_popisek=True),
                N.AKCE / "Senát.txt")
    for f in ("obama2.jpg", "two_people.jpg"):
        shutil.copy(DATA / f, N.VSTUP / f)
    pg.reload(); pg.wait_for_timeout(600)
    pg.select_option("#selAkce", "Senát")
    pg.click("#btnStart")
    pg.wait_for_function("document.querySelectorAll('#res .it').length==2", timeout=60000)
    pg.wait_for_selector("#btnStart:visible", timeout=30000)
    text = pg.inner_text("#res")
    assert "Barack Obama" in text and "KONTROLA" in text and "OK" in text   # two_people: Biden neznámý
    assert pg.inner_text("#sHot") == "2"
    # náhledy se načetly
    assert pg.eval_on_selector_all("#res .img", "els => els.every(e => e.style.backgroundImage.includes('/api/nahled'))")


def test_hromadna_uprava_a_mazani_v_okne(stranka):
    pg = stranka
    for j in ("A Jedna", "B Dva", "C Tři"):
        S.uloz_osobu(None, {"jmeno": j, "skupina": "Politici"})
    pg.click("nav a[data-p=db]"); pg.wait_for_timeout(400); pg.evaluate("dbPohled('tabulka')")
    pg.click("#dbOsoby tr[data-j='A Jedna'] td.c"); pg.click("#dbOsoby tr[data-j='B Dva'] td.c")
    assert "2" in pg.inner_text("#selPocet")
    pg.click("text=Upravit vybrané"); pg.fill("#hSt", "Nová strana"); pg.click("#dlg .btn.pri")
    assert ceka(pg, "Upraveno: 2")
    pg.wait_for_timeout(400)
    strany = {x["jmeno"]: x["strana"] for x in S.prehled()["osoby"]}
    assert strany == {"A Jedna": "Nová strana", "B Dva": "Nová strana", "C Tři": ""}
    pg.click("#selbar .dng"); pg.click("#dlg .btn.red"); pg.wait_for_timeout(500)
    assert [x["jmeno"] for x in S.prehled()["osoby"]] == ["C Tři"]
    pg.fill("#fHledat", "zzz"); pg.wait_for_timeout(100)
    assert "Nic nenalezeno" in pg.inner_text("#dbOsoby")


def test_sdileni_v_okne(stranka):
    pg = stranka
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    cizi, _ = export_databaze(cil_slozka=N.KOREN.parent / "ui_sdileni")    # „kolegova“ databáze
    shutil.rmtree(N.TVARE / "Politici" / "Joe Biden")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    pg.click("nav a[data-p=db]"); pg.click("#dbTabs a[data-tab=sdileni]"); pg.wait_for_timeout(300)
    pg.click("text=Exportovat databázi"); assert ceka(pg, "Uloženo: export/")
    pg.set_input_files("#fileDb", str(cizi))
    pg.wait_for_selector("#ovl.on", timeout=15000)
    assert "Joe Biden" in pg.inner_text("#dlg")
    pg.click("text=Sloučit do mé databáze")
    assert ceka(pg, "přibylo 1 osob")
    assert {x["jmeno"] for x in S.prehled()["osoby"]} == {"Barack Obama", "Joe Biden"}
    pg.wait_for_timeout(2900)
    pg.set_input_files("#fileDb", str(cizi))                                 # podruhé: nic nového
    pg.wait_for_selector("#ovl.on", timeout=15000)
    assert "Nic nového" in pg.inner_text("#dlg")
    pg.click("#dlg .btn")
    bad = N.KOREN.parent / "ui_sdileni" / "zly.zip"; bad.write_bytes(b"nic")
    pg.wait_for_timeout(300)
    pg.set_input_files("#fileDb", str(bad))
    assert ceka(pg, "není databáze")
    pg.chyby[:] = [c for c in pg.chyby if "status of 400" not in c]   # tahle chyba 400 je záměrná


def test_usetreni_mista_v_okne(stranka):
    pg = stranka
    d = N.TVARE / "Politici" / "Barack Obama"; d.mkdir(parents=True)
    import cv2
    cv2.imwrite(str(d / "velka.jpg"), cv2.resize(cv2.imread(str(DATA / "obama.jpg")), (4000, 5000)))
    assert pg.is_checked("#naMiste")                                      # výchozí: zápis bez kopií
    pg.click("nav a[data-p=db]"); pg.wait_for_timeout(600)
    assert "Velikost databáze" in pg.inner_text("#dbVelikost")
    pg.click("text=Zmenšit databázi")
    assert ceka(pg, "Zmenšeno 1 fotek")
    assert (d / "velka.jpg").stat().st_size < 80_000
    # přepínač se uloží do nastavení
    pg.click("nav a[data-p=popsat]"); pg.click("label:has(#naMiste) span")
    pg.wait_for_timeout(300)
    assert N.nacti_nastaveni()["ZAPIS_DO_ORIGINALU"] == "ne"
