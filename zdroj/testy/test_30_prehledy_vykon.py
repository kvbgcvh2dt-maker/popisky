"""1.6.2: jednorázové okno s údaji, přehled sdílené databáze (GitHub simulovaný), statistiky,
databáze (počet, původ, velikost, řazení, úprava osoby), výkon (náhledy, hlídání složky)."""
import json
import time

import pytest
from conftest import N, DATA, osoba, akce, do_vstupu
from popisky import server, synchronizace as S, sprava, sdileni, statistiky as ST


# ------------------------------------------------------------------ simulovaný GitHub
def _falesny_github(monkeypatch, obsah):
    """obsah: {cesta: dict} – co je ve sdíleném repozitáři."""
    bloby = {f"sha{i}": json.dumps(v).encode() for i, v in enumerate(obsah.values())}
    strom = {c: {"sha": f"sha{i}", "size": len(bloby[f"sha{i}"])} for i, c in enumerate(obsah)}
    strom["clenove/Eva/cast-001.bin"] = {"sha": "x", "size": 3_000_000}
    volani = {"blob": 0}
    monkeypatch.setattr(S, "nastaveni", lambda: {"repo": "tym/db", "jmeno": "Já", "minut": 15})
    monkeypatch.setattr(S, "ma_klic", lambda: True)
    monkeypatch.setattr(S, "over_pristup", lambda repo=None: {"repo": "tym/db", "vetev": "main"})
    monkeypatch.setattr(S, "_hlava", lambda repo, vetev: ("c1", "t1"))
    monkeypatch.setattr(S, "_strom", lambda repo, sha: strom)

    def blob(repo, sha):
        volani["blob"] += 1
        return bloby[sha]
    monkeypatch.setattr(S, "_blob", blob)
    S._PREHLED_CACHE.update(t=0.0, d=None)
    return volani


OBSAH = {
    "clenove/Eva/info.json": {"casti": [], "datum": "2026-12-13 20:00", "verze_programu": "1.6.2",
                              "pocty": {"osob": 3, "fotek": 12},
                              "osoby": [{"j": "Andrej Babiš", "s": "Politici", "f": 5}, {"j": "Petr Pavel", "s": "Politici", "f": 4},
                                        {"j": "Milan Baroš", "s": "Fotbal", "f": 3}, "nesmysl", {"j": "", "f": 1}, {"j": "X" * 500, "f": "zlo"}]},
    "clenove/Petr/info.json": {"casti": [], "datum": "2026-12-12 10:00", "verze_programu": "1.6.2",
                               "pocty": {"osob": 1, "fotek": 2}, "osoby": [{"j": "andrej babis", "s": "Politici", "f": 2}]},
    "clenove/Stary/info.json": {"casti": [], "datum": "2026-12-01 10:00", "verze_programu": "1.5.0", "pocty": {"osob": 7}},
    "statistiky/Eva.json": {"jmeno": "Eva", "verze": "1.6.2", "tydny": {ST._tyden(): {"fotek_popsano": 40}}},
}


def test_sdilene_osoby_a_statistiky_z_githubu(monkeypatch):
    volani = _falesny_github(monkeypatch, OBSAH)
    so = S.sdilene_osoby()
    jmena = [o["jmeno"] for o in so["osoby"]]
    assert so["celkem"] == 4 and "Andrej Babiš" in jmena and len(jmena[-1]) <= 80
    babis = next(o for o in so["osoby"] if o["jmeno"] == "Andrej Babiš")
    assert {k["clen"] for k in babis["kdo"]} == {"Eva", "Petr"} and babis["fotek"] == 7
    assert so["bez_seznamu"] == ["Stary"] and so["skupiny"]["Politici"] == 2
    t = S.statistiky_tymu()
    assert {c["jmeno"] for c in t["clenove"]} == {"Eva", "Petr", "Stary"} and t["velikost_db"] >= 3_000_000
    pred = volani["blob"]
    S.statistiky_tymu()                                   # z paměti – žádné další stahování
    assert volani["blob"] == pred
    # po restartu aplikace se hned ukáže poslední stav z disku (bez GitHubu)
    S._PREHLED_CACHE.update(t=0.0, d=None)
    monkeypatch.setattr(S, "_strom", lambda *a: (_ for _ in ()).throw(AssertionError("nesmí na síť")))
    assert S.sdilene_osoby(jen_mezipamet=True)["celkem"] == 4


def test_api_statistiky_rychle_a_jen_spravce(monkeypatch):
    _falesny_github(monkeypatch, OBSAH)
    S.prehled_repa()                                       # naplní mezipaměť na disku
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    monkeypatch.setattr(server, "_jsem_spravce", lambda: True)
    srv, port = server.spust_server(0)
    try:
        import urllib.request
        from conftest import hlavicky_aplikace
        get = lambda c: json.loads(urllib.request.urlopen(urllib.request.Request(
            f"http://127.0.0.1:{port}{c}", headers=hlavicky_aplikace(False))).read())
        r = get("/api/statistiky?rychle=1")
        assert r["sdilene"]["celkem"] == 4 and r["mistni"]["osob"] == 1 and r["tym"]["clenove"]
        assert get("/api/sdilene_osoby?rychle=1")["data"]["celkem"] == 4
        monkeypatch.setattr(server, "_jsem_spravce", lambda: False)
        import urllib.error
        with pytest.raises(urllib.error.HTTPError):
            get("/api/sdilene_osoby")
    finally:
        srv.shutdown()


def test_nahrani_obsahuje_seznam_osob(monkeypatch):
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", DATA / "obama2.jpg")
    zapsano = {}
    monkeypatch.setattr(S, "zapis_do_repa", lambda repo, vetev, soubory, zprava, smazat_s_predponou=None: zapsano.update(soubory))
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as d:
        z, pocty = sdileni.export_databaze(cil_slozka=d, nazev="db.zip")
        S._nahraj("tym/db", "main", "Já", [Path(z).read_bytes()], "otisk", pocty)
    info = json.loads(zapsano["clenove/Já/info.json"])
    assert sorted((o["j"], o["f"]) for o in info["osoby"]) == [("Barack Obama", 2), ("Joe Biden", 1)]
    assert "seznam" not in info["pocty"]


# ------------------------------------------------------------------ databáze: původ a velikost
def test_prehled_databaze_puvod_a_velikost():
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", DATA / "obama2.jpg")
    st = S.nacti_stav()
    st["cizi"] = ["tvare/Politici/Joe Biden/0.jpg", "tvare/Politici/Barack Obama/1.jpg"]
    S._uloz_stav(st)             # audit 2 B: „cizi“ už synchronizace neukládá ze své kopie stavu
    p = {o["jmeno"]: o for o in sprava.prehled()["osoby"]}
    assert p["Joe Biden"]["puvod"] == "sdilene" and p["Barack Obama"]["puvod"] == "obe"
    assert p["Joe Biden"]["velikost"] == (DATA / "biden.jpg").stat().st_size


# ------------------------------------------------------------------ výkon
def test_nahledy_z_mezipameti_a_hlidani_nevycita_hotove(monkeypatch):
    from popisky import zpracovani as Z
    do_vstupu(DATA / "obama.jpg", DATA / "biden.jpg")
    otevreno = []
    puvodni = Z.je_jpeg
    monkeypatch.setattr(Z, "je_jpeg", lambda p: otevreno.append(p.name) or puvodni(p))
    assert [f.name for f in Z.soubory_ve_slozce(N.VSTUP, vynechat={"obama.jpg"})] == ["biden.jpg"]
    assert otevreno == ["biden.jpg"]
    from popisky.uceni import _sirka_jpeg
    import cv2
    assert _sirka_jpeg(DATA / "obama.jpg") == cv2.imread(str(DATA / "obama.jpg")).shape[1]
    assert _sirka_jpeg(DATA / "neexistuje.jpg") == 0


def test_nahled_mezipamet():
    k = server._LRU(max_bajtu=100)
    k.put("a", b"x" * 60); k.put("b", b"y" * 60)
    assert k.get("a") is None and k.get("b") == b"y" * 60          # nejstarší vypadl, limit paměti drží


# ------------------------------------------------------------------ okno
def _stranka(port):
    from playwright.sync_api import sync_playwright
    return sync_playwright()


def test_okno_udaje_databaze_statistiky(monkeypatch):
    from playwright.sync_api import sync_playwright
    _falesny_github(monkeypatch, OBSAH)
    S.prehled_repa()
    monkeypatch.setattr(server, "_jsem_spravce", lambda: True)
    from popisky import spravci as SP
    monkeypatch.setattr(SP, "jsem_spravce", lambda: True)
    N.nastav_hodnotu("SPRAVCE_OZNAMENO", "ano")
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    N.nastav_hodnotu("MOJE_DOTAZ", "")                      # kolega aktualizoval ze starší verze
    osoba("Joe Biden", "Politici", DATA / "biden.jpg", popis="prezident", strana="Demokraté")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", DATA / "obama2.jpg", popis="prezident", strana="Demokraté")
    osoba("Milan Baroš", "Fotbal", DATA / "biden.jpg")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 950})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/")
            # jednorázové okno „Tvoje údaje“
            pg.wait_for_selector("#pmAutor", timeout=5000)
            pg.fill("#pmAutor", "Eva Fotografka"); pg.fill("#pmZdroj", "Redakce")
            pg.click("#dlg .btn.pri"); pg.wait_for_timeout(500)
            n = N.nacti_nastaveni()
            assert n["MOJE_AUTOR"] == "Eva Fotografka" and n["MOJE_ZDROJ"] == "Redakce" and n["MOJE_DOTAZ"] == "ano"
            pg.reload(); pg.wait_for_timeout(1200)
            assert not pg.is_visible("#pmAutor")                # podruhé už ne
            # databáze: počet, původ, velikost, řazení
            pg.click("nav a[data-p=db]"); pg.wait_for_timeout(600); pg.evaluate("dbPohled('tabulka')")   # 2.4.0: výchozí je galerie
            assert "3" in pg.inner_text("#dbPocet") and "kB" in pg.inner_text("#dbOsoby")
            pg.click('#dbOsoby th[data-raz="fotek"]'); pg.wait_for_timeout(200)
            prvni = pg.eval_on_selector_all("#dbOsoby tr[data-j]", "e=>e.map(x=>x.dataset.j)")
            assert prvni[0] == "Barack Obama"
            pg.evaluate("v=>{document.querySelector('#fPuvod').value=v;kresliOsoby()}", "sdilene"); pg.wait_for_timeout(200)
            assert pg.eval_on_selector_all("#dbOsoby tr[data-j]", "e=>e.length") == 0
            pg.evaluate("v=>{document.querySelector('#fPuvod').value=v;kresliOsoby()}", "*")
            # úprava jedné vybrané osoby = běžný editor s vyplněnými údaji
            pg.click('#dbOsoby tr[data-j="Joe Biden"] input'); pg.click("text=Upravit vybrané"); pg.wait_for_timeout(500)
            assert pg.input_value("#eJm") == "Joe Biden" and pg.input_value("#eSt") == "Demokraté" and pg.input_value("#ePo") == "prezident"
            pg.click("#dlg .btns button:has-text('Zrušit')"); pg.wait_for_timeout(300)
            # dvě vybrané – shodné hodnoty předvyplněné
            pg.click('#dbOsoby tr[data-j="Barack Obama"] input'); pg.click("text=Upravit vybrané"); pg.wait_for_timeout(400)
            assert pg.input_value("#hSk") == "Politici" and pg.input_value("#hSt") == "Demokraté" and pg.input_value("#hPo") == "prezident"
            pg.click("#dlg .btns button:has-text('Zrušit')"); pg.wait_for_timeout(300)
            # statistiky – hned obsah (žádná prázdná stránka) a osoby celkem
            pg.click('nav a[data-p="statistiky"]'); pg.wait_for_timeout(150)
            assert "4" in pg.inner_text("#stTed") and "3" in pg.inner_text("#stTed")
            pg.wait_for_timeout(800)
            assert "Eva" in pg.inner_text("#stUziv") and "Politici" in pg.inner_text("#stSkupiny")
            # editace databáze – osoby na GitHubu
            pg.click('nav a[data-p="editace"]'); pg.wait_for_timeout(900)
            pg.click('#edTaby a[data-e="osoby"]'); pg.wait_for_timeout(200)          # 2.7.0: osoby mají vlastní záložku
            t = pg.inner_text("#soSeznam")
            assert "Andrej Babiš" in t and "Milan Baroš" in t and "Stary" in t
            pg.fill("#soHledat", "babis"); pg.wait_for_timeout(200)
            assert pg.eval_on_selector_all("#soSeznam tr", "e=>e.length") == 2
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()


def test_klic_spravce_se_cte_jednou(monkeypatch):
    """Klíčenka se nečte při každém dotazu a jedno její selhání nezpůsobí „nejsem správce“."""
    from popisky import spravci as SP
    ulozeno, volani = {}, {"n": 0, "selhat": False}

    class Klicenka:                                          # napodobí macOS Klíčenku
        def get_password(self, sluzba, ucet):
            volani["n"] += 1
            if volani["selhat"]:
                raise RuntimeError("Klíčenka neodpovídá")
            return ulozeno.get((sluzba, ucet))

        def set_password(self, sluzba, ucet, v):
            ulozeno[(sluzba, ucet)] = v

        def delete_password(self, sluzba, ucet):
            ulozeno.pop((sluzba, ucet), None)
    monkeypatch.setattr(SP, "_klicenka", lambda: Klicenka())
    SP._MUJ_CACHE.update(k=None, t=0.0)
    assert SP.muj_klic(vytvorit=True) is not None
    volani["n"] = 0
    for _ in range(20):
        assert SP.muj_verejny()
    assert volani["n"] == 1
    SP._MUJ_CACHE["t"] = 0.0
    volani["selhat"] = True                                  # po čase znovu – ale Klíčenka zrovna selže
    assert SP.muj_klic() is not None
    SP._MUJ_CACHE.update(k=None, t=0.0)


def test_databaze_ukazuje_synchronizaci():
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page()
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(600)
            pg.click("nav a[data-p=db]"); pg.wait_for_timeout(600)
            assert pg.inner_text("#dbSync") == ""                     # bez sdílení nic
            pg.evaluate("SYNC={nastaveno:true,bezi:true}; kresliSyncDb()")
            assert "synchronizuji" in pg.inner_text("#dbSync") and pg.is_visible("#dbSync .tocka")
            pg.evaluate("SYNC={nastaveno:true,bezi:false,posledni:Date.now()/1000}; kresliSyncDb()")
            assert "synchronizováno" in pg.inner_text("#dbSync") and "V databázi je" in pg.inner_text("#dbPocet")
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()


def test_statistiky_po_aktualizaci_nahraji_hned():
    ST.nahrano()
    assert not ST.je_cas_nahrat()
    d = ST.nacti(); d["nahrano_verze"] = "1.0.0"; ST._uloz(d)     # předchozí verze
    assert ST.je_cas_nahrat()
    from popisky import aktualizace as A
    assert A.INTERVAL <= 6 * 3600
