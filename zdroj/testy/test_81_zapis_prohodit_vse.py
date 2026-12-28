"""2.7.2 – Soupiska ze zápisu: „Prohodit vše“ prohodí jméno a příjmení u celého týmu najednou, druhé kliknutí vrátí zpět."""
from conftest import N
from popisky import server


def test_prohodit_vse_u_celeho_tymu():
    from playwright.sync_api import sync_playwright
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.click('nav a[data-p="zapis"]'); pg.wait_for_timeout(300)
            pg.evaluate("""()=>{ZP={kluby:[],info:{},tymy:[
              {tym:"A",nazev:"Tym A",klub:"Klub A",predpona:"B",pripona:"",lide:[
                {cislo:"23",jmeno:"Jedlička Martin",post:"brankář",suf:"23",zahrnout:true},
                {cislo:"4",jmeno:"Van Dijk Virgil",post:"",suf:"4",zahrnout:true},
                {cislo:"9",jmeno:"Neymar",post:"",suf:"9",zahrnout:false}]},
              {tym:"B",nazev:"Tym B",klub:"Klub B",predpona:"A",pripona:"",lide:[{cislo:"1",jmeno:"Novák Jan",post:"",suf:"1",zahrnout:true}]}]}; zpKresli()}""")
            jm = lambda ti: pg.evaluate(f"ZP.tymy[{ti}].lide.map(o=>o.jmeno)")
            pg.click('[data-swapvse="0"]'); pg.wait_for_timeout(150)
            assert jm(0) == ["Martin Jedlička", "Virgil Van Dijk", "Neymar"]       # i nevybraný řádek, jednoslovné beze změny
            assert jm(1) == ["Novák Jan"]                                           # druhý tým se nemění
            assert pg.input_value('input[data-ti="0"][data-oi="0"][data-k="jmeno"]') == "Martin Jedlička"
            assert "Martin Jedlička" in pg.inner_text("#zpText")
            pg.click('[data-swapvse="0"]'); pg.wait_for_timeout(150)
            assert jm(0) == ["Jedlička Martin", "Van Dijk Virgil", "Neymar"]       # zpět i u tříslovného jména
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()


def test_stejny_kod_u_dvou_lidi_nejde_ulozit():
    """2.7.3 – jeden kód (B12) smí mít jen jeden člověk – v PM by jeden přepsal druhého."""
    import pytest
    from popisky import zapis as ZA
    tymy = [{"klub": "Klub A", "predpona": "B", "pripona": "", "lide": [
        {"kod": "B12", "jmeno": "Jan Novák", "zahrnout": True}, {"kod": "B 12", "jmeno": "Petr Svoboda", "zahrnout": True},
        {"kod": "B13", "jmeno": "Karel Nový", "zahrnout": True}, {"kod": "B13", "jmeno": "Odškrtnutý Hráč", "zahrnout": False}]}]
    assert ZA.duplicitni_kody(tymy) == [("B12", ["Jan Novák", "Petr Svoboda"])]
    with pytest.raises(ValueError, match="B12"):
        ZA.uloz(tymy)
    tymy[0]["lide"][1]["kod"] = "B14"
    assert ZA.duplicitni_kody(tymy) == [] and ZA.uloz(tymy)["radku"] == 3
    # i napříč týmy (kódy v Photo Mechanicu platí pro všechny)
    assert ZA.duplicitni_kody(tymy + [{"klub": "Klub B", "lide": [{"kod": "b12", "jmeno": "Cizí Hráč"}]}])


def test_stejny_kod_v_tabulce_cervene_a_ulozeni_zastavi():
    from playwright.sync_api import sync_playwright
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.click('nav a[data-p="zapis"]'); pg.wait_for_timeout(300)
            pg.evaluate("""()=>{ZP={kluby:[],info:{},tymy:[{tym:"A",nazev:"A",klub:"Klub A",predpona:"B",pripona:"",lide:[
                {cislo:"12",jmeno:"Jan Novák",post:"",suf:"12",zahrnout:true},{cislo:"12",jmeno:"Petr Svoboda",post:"",suf:"12",zahrnout:true},
                {cislo:"7",jmeno:"Karel Nový",post:"",suf:"7",zahrnout:true}]}]}; zpKresli()}""")
            assert pg.eval_on_selector_all("#zpTymy input.dup", "e=>e.length") == 2
            assert "B12" in pg.inner_text("#zpVarovani")
            pg.evaluate("()=>{zpUloz(false)}"); pg.wait_for_timeout(400)
            assert pg.is_visible("#dlg") and "B12" in pg.inner_text("#dlg")
            assert not list((N.KOREN).rglob("*code replacements.txt"))                # nic se neuložilo
            pg.click("#dlg .btn.pri"); pg.wait_for_timeout(200)
            pg.fill('input[data-ti="0"][data-oi="1"][data-k="kod"]', "B13"); pg.wait_for_timeout(200)
            assert pg.eval_on_selector_all("#zpTymy input.dup", "e=>e.length") == 0
            b.close()
    finally:
        srv.shutdown()


def test_tlacitka_ulozit_pm_a_nahrat_a_hotovo(monkeypatch, tmp_path):
    """2.9.5 – „Uložit soubor pro PM“ uloží soubor na vybrané místo (do databáze nic), Finder ukáže až tlačítko v hlášce;
    „Uložit a nahrát do databáze“ nahraje hráče do databáze a ukáže souhrn (Finder neotvírá);
    „Hotovo“ zavře soupisku a vrátí se na začátek."""
    from playwright.sync_api import sync_playwright
    from popisky.databaze import Databaze
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    ukazano = []
    monkeypatch.setattr(server, "_ukaz_soubor", lambda c: ukazano.append(c.name))
    monkeypatch.setattr(server, "_plocha", lambda: tmp_path)
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.click('nav a[data-p="zapis"]'); pg.wait_for_timeout(300)
            pg.evaluate("""()=>{ZP={kluby:[],info:{},tymy:[{tym:"B",nazev:"HC Test",klub:"HC Testlit",predpona:"L",pripona:"z Testlitu",lide:[
                {cislo:"42",jmeno:"Matej Tomek",post:"brankář",suf:"42",zahrnout:true},{cislo:"30",jmeno:"Pavel Cajan",post:"",suf:"30",zahrnout:true}]}]};
                zpKresli(); $("#zpLista").style.display=""}""")
            # 1) jen soubor pro PM
            pg.evaluate("()=>{zpUloz(false)}"); pg.wait_for_timeout(800)
            ulozeno = list(tmp_path.glob("*code replacements.txt"))
            assert len(ulozeno) == 1 and "L42\tbrankář Matej Tomek z Testlitu" in ulozeno[0].read_text(encoding="utf-8")
            assert not list(N.KOREN.rglob("HC Testlit – code replacements.txt")) and not ukazano   # do složky programu nic
            pg.click("#toast button"); pg.wait_for_timeout(300)
            assert ukazano == [ulozeno[0].name]
            assert not Databaze().najdi_klub("HC Testlit")                       # do databáze nic
            # 2) nahrát do databáze: souhrn, Finder se neotevře
            pg.evaluate("()=>{zpUloz(true)}"); pg.wait_for_timeout(1200)
            assert len(ukazano) == 1
            assert pg.is_visible("#dlg") and "HC Testlit" in pg.inner_text("#dlg") and "2" in pg.inner_text("#dlg")
            db = Databaze()
            assert db.najdi_klub("HC Testlit") and {c for c, _j, _p in db.soupisky[db.najdi_klub("HC Testlit")]} == {"42", "30"}
            # sám se soubor neuložil; „Uložit soubor pro Photo Mechanic“ v souhrnu ho uloží (druhý nepřepíše první)
            assert len(list(tmp_path.iterdir())) == 1
            pg.click("#dlg .btn:not(.pri)"); pg.wait_for_timeout(700)
            assert len(list(tmp_path.iterdir())) == 2
            # 3) Hotovo zavře soupisku
            pg.evaluate("()=>{zpHotovo()}"); pg.wait_for_timeout(300)
            assert pg.evaluate("ZP") is None and pg.is_hidden("#zpLista")
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
