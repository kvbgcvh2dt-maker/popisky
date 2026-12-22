"""2.0.0: hlášení problému z aplikace – diagnostika přes soukromou sdílenou databázi ke správcům."""
import json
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


def test_stavy_a_zpravy_mezi_autorem_a_spravcem(dva, monkeypatch):
    r = HL.odeslat("Nejdou čísla dresů", s_fotkami=False)            # Lukáš hlásí
    hid = r["id"]
    Y.synchronizovat(lambda *_: None)
    assert HL.moje()[0]["stav"] == "odeslano" and not HL.moje_nove()
    _prepni("lukas", "petr")                                          # Petr = správce
    # B6: zprávy „od správce“ musí být podepsané klíčem správce (jinak se ukážou jako od kolegy a nemění stav).
    # Petr tu proto skutečně má klíč, kterému aplikace věří (pro jednoduchost jako hlavní klíč).
    from popisky import spravci as SP
    pub = SP.muj_verejny(vytvorit=True)
    monkeypatch.setattr(SP, "hlavni_verejny", lambda: pub)
    Y.synchronizovat(lambda *_: None)
    HL.napsat(hid, "Díky, podívám se na to.", "spravce", "prijato")
    with pytest.raises(ValueError):
        HL.napsat(hid, "x", "autor", "vyreseno")                     # autor stav měnit nesmí
    _prepni("petr", "lukas")
    Y.synchronizovat(lambda *_: None)
    m = HL.moje()[0]
    assert m["stav"] == "prijato" and m["nove"] and HL.moje_nove() == 1
    assert m["zpravy"][0]["text"] == "Díky, podívám se na to." and m["zpravy"][0]["kdo"] == "Petr Novák"
    HL.precteno(hid)
    assert HL.moje_nove() == 0
    HL.napsat(hid, "Stává se to u každého zápasu.", "autor")
    _prepni("lukas", "petr")
    Y.synchronizovat(lambda *_: None)
    h = HL.seznam()[0]
    assert h["nove"] and h["stav"] == "prijato" and len(h["zpravy"]) == 2
    HL.napsat(hid, "", "spravce", "opravuje_se")
    HL.napsat(hid, "Opraveno ve verzi 2.0.5.", "spravce", "vyreseno")  # = vyřízeno, do historie i se zprávami
    assert not HL.seznam() and len(HL.historie()[0]["zpravy"]) == 3
    assert not any(c.startswith("hlaseni/zpravy/") for c in dva.soubory())
    _prepni("petr", "lukas")
    Y.synchronizovat(lambda *_: None)
    m = HL.moje()[0]
    assert m["stav"] == "vyreseno" and m["nove"] and m["zpravy"][-1]["text"] == "Opraveno ve verzi 2.0.5."
    with pytest.raises(ValueError):
        HL.napsat(hid, "Ještě něco", "autor")                         # uzavřené hlášení


def test_zprava_k_cizimu_hlaseni_neprojde():
    from popisky import server
    from test_21_zabezpeceni import pozadavek
    from conftest import hlavicky_aplikace
    srv, port = server.spust_server(0)
    try:
        telo = json.dumps({"id": "abcdef1234567890", "od": "autor", "text": "x"})
        assert pozadavek(port, "POST", "/api/hlaseni_zprava", telo, hlavicky_aplikace())[0] == 403
        telo = json.dumps({"id": "abcdef1234567890", "od": "spravce", "text": "x", "stav": "vyreseno"})
        assert pozadavek(port, "POST", "/api/hlaseni_zprava", telo, hlavicky_aplikace())[0] == 403
    finally:
        srv.shutdown()


def test_moje_hlaseni_a_vlakno_v_okne(monkeypatch):
    from playwright.sync_api import sync_playwright
    from popisky import server, hlaseni as H
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    moje = [{"id": "a1b2c3d4e5f60718", "kdy": "2026-12-20T10:00:00", "popis": "Nejdou dresy", "stav": "opravuje_se", "nove": True,
             "zpravy": [{"id": "1" * 16, "od": "spravce", "kdo": "Petr", "kdy": "2026-12-20T11:00:00", "text": "Opravuji, <i>díky</i>", "stav": "opravuje_se"}]}]
    monkeypatch.setattr(H, "moje", lambda: moje)
    monkeypatch.setattr(H, "moje_nove", lambda: 1)
    poslano = []
    monkeypatch.setattr(H, "je_moje", lambda hid: True)
    monkeypatch.setattr(H, "precteno", lambda hid: None)
    monkeypatch.setattr(H, "napsat", lambda hid, text, od, stav="": poslano.append((hid, text, od, stav)))
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(1000)
            assert pg.is_visible("#badgeHl")
            pg.evaluate("ukaz('nastaveni')"); pg.wait_for_timeout(1200)
            t = pg.inner_text("#mojeHlaseni")
            assert "Opravuje se" in t and "Nejdou dresy" in t
            pg.locator("#mojeHlaseniBox").screenshot(path="/tmp/Hl_moje.png")
            pg.click("#mojeHlaseni [data-i]"); pg.wait_for_timeout(400)
            d = pg.inner_text("#dlg")
            assert "Opravuji, <i>díky</i>" in d and "Napsat správci" in d and not pg.locator("#hlStavSel").count()
            pg.locator("#dlg").screenshot(path="/tmp/Hl_vlakno.png")
            pg.fill("#hlText", "Pořád to padá"); pg.click("#dlg button.pri"); pg.wait_for_timeout(500)
            assert poslano == [("a1b2c3d4e5f60718", "Pořád to padá", "autor", "")]
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
