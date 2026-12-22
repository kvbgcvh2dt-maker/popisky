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
