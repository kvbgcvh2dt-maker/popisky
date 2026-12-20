"""2.0.0: hlášení problému z aplikace – diagnostika přes soukromou sdílenou databázi ke správcům."""
import zipfile
import pytest
from conftest import N
from popisky import synchronizace as Y, hlaseni as HL, server
from test_19_synchronizace import gh, dva, _prepni, SKLAD  # noqa: F401


def test_bez_sdileni_jen_soubor():
    r = HL.odeslat("Nejdou čísla dresů")
    assert not r["odeslano"] and r["nazev"].endswith(".zip")
    with zipfile.ZipFile(r["soubor"]) as z:
        assert z.read("POPIS_PROBLEMU.txt").decode() == "Nejdou čísla dresů"
        vse = b"".join(z.read(n) for n in z.namelist())
    assert b"github_pat_" not in vse


def test_hlaseni_dojde_ke_spravci(dva):
    r = HL.odeslat("Kontrola se zasekla", s_fotkami=False)            # Lukáš hlásí
    assert r["odeslano"]
    s = dva.soubory()
    assert any(c.startswith("hlaseni/") and c.endswith(".zip") for c in s)
    assert any(c.startswith("hlaseni/") and c.endswith(".json") for c in s)
    _prepni("lukas", "petr")
    Y.synchronizovat(lambda *_: None)                                  # Petr (správce) si stáhne seznam
    h = HL.seznam()
    assert len(h) == 1 and h[0]["kdo"] == "Lukáš Kaboň" and h[0]["popis"] == "Kontrola se zasekla"
    assert server._k_vyrizeni() >= 1
    cil = HL.stahnout(h[0]["id"])
    with zipfile.ZipFile(cil) as z:
        assert "POPIS_PROBLEMU.txt" in z.namelist() and "system.json" in z.namelist()
    HL.vyrizeno(h[0]["id"], "Opraveno ve verzi 2.0.3")
    assert not HL.seznam()
    s = dva.soubory()
    assert not any(c.startswith("hlaseni/") and c.endswith(".zip") for c in s)            # diagnostika pryč
    assert sum(c.startswith("hlaseni/historie/") for c in s) == 1                          # záznam v historii
    hi = HL.historie()
    assert hi[0]["poznamka"] == "Opraveno ve verzi 2.0.3" and hi[0]["vyridil"] == "Petr Novák" and hi[0]["stazeno"]
    assert HL.stazeny_soubor(h[0]["id"]) == cil
    Y.synchronizovat(lambda *_: None)
    assert not HL.seznam() and len(HL.historie()) == 1
    # druhý správce (Lukáš) vidí historii taky
    _prepni("petr", "lukas")
    Y.synchronizovat(lambda *_: None)
    hi = HL.historie()
    assert len(hi) == 1 and hi[0]["popis"] == "Kontrola se zasekla" and not hi[0]["stazeno"] and not HL.seznam()


def test_poskozene_meta_se_ignoruje(dva):
    import json
    dva_soubory = {"hlaseni/x-../../a.json": json.dumps({"id": "../../a", "kdy": "2026"}).encode()}
    p = Y.over_pristup(N.nacti_nastaveni()["SDILENI_REPO"])
    Y.zapis_do_repa(p["repo"], p["vetev"], dva_soubory, "test")
    Y.synchronizovat(lambda *_: None)
    assert HL.seznam() == []


def test_karta_historie_v_okne():
    from playwright.sync_api import sync_playwright
    from popisky import server
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.evaluate("ukaz('editace')"); pg.wait_for_timeout(1200)
            pg.evaluate("""()=>{SPR={jsem_spravce:true,spravci:[],zadosti:[],navrhy:[],moje_navrhy:[],historie:[],prestupy:[],
              duplicity:[],hlaseni:[{id:'a1b2c3d4',kdo:'Eva',kdy:'2026-12-20T10:00:00',verze:'2.0.2',popis:'Nejdou dresy',velikost:1000}],
              hlaseni_historie:[{id:'b1b2c3d4',kdo:'Petr',kdy:'2026-12-19T09:00:00',verze:'2.0.1',popis:'Pád <b>x</b>',vyrizeno:'2026-12-19T12:00:00',
                 vyridil:'Lukáš',poznamka:'Opraveno ve 2.0.2',stazeno:true}]}; kresliSpravu()}""")
            pg.wait_for_timeout(300)
            assert "Otevřená (1)" in pg.inner_text("#hlTaby") and "Historie (1)" in pg.inner_text("#hlTaby")
            assert "Nejdou dresy" in pg.inner_text("#spHlaseni")
            pg.click("#hlTaby a[data-h='historie']"); pg.wait_for_timeout(200)
            t = pg.inner_text("#spHlaseni")
            assert "Opraveno ve 2.0.2" in t and "Vyřídil Lukáš" in t and "Pád <b>x</b>" in t       # text, ne HTML
            assert pg.is_visible("#hlHledat")
            pg.locator("#kartaHlaseni").screenshot(path="/tmp/Hl_historie.png")
            pg.fill("#hlHledat", "nic takového"); pg.wait_for_timeout(200)
            assert "Nic" in pg.inner_text("#spHlaseni") or pg.locator("#spHlaseni .sp-r").count() == 0
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
