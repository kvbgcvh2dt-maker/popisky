"""2.9.3 – popisky v rozklikávacích kategoriích, mazání vzorů s vrácením, upravený vzor nezmizí."""
import json
from conftest import N, akce
from popisky import server
from test_zz_audit2_d_prejmenovani import _api

HOKEJ, TENIS = "Vzor – hokej", "Vzor – tenis"


def _vzory():
    N.nastav_hodnotu("JAZYK_POPISKU", "cs"); N.nastav_hodnotu("VZORY_PRIDANE", "")
    for f in (N.PROGRAM / "vzory" / "cs").glob("*.txt"):
        (N.AKCE / f.name).write_bytes(f.read_bytes())


def _nazvy():
    return {p.stem for p in N.seznam_akci()}


def test_upraveny_vzor_je_vlastni_a_hromadne_smazani_ho_nevezme():
    _vzory(); akce("Divadlo")
    a = N.nacti_akci(N.AKCE / f"{HOKEJ}.txt"); a.autor = "LK"            # stačí doplněný autor
    N.uloz_akci(a, N.AKCE / f"{HOKEJ}.txt")
    srv, port = server.spust_server(0)
    try:
        vz = _api(port, "/api/stav")["vzory"]
        assert HOKEJ not in vz and "Divadlo" not in vz and TENIS in vz and len(vz) == 8
        r = _api(port, "/api/akce/smazat_vzory", {"nazvy": vz + [HOKEJ, "Divadlo"]})
        assert sorted(r["hotovo"]) == sorted(vz) and _nazvy() == {HOKEJ, "Divadlo"}
        server._dopln_vzory("cs")                                         # po novém startu se smazané nevrátí
        assert _nazvy() == {HOKEJ, "Divadlo"}
        server._dopln_vzory("en")                                         # ani změna jazyka upravený nesmaže
        assert HOKEJ in _nazvy()
        akce(TENIS, popisek="můj")                                        # název je mezitím obsazený
        r = _api(port, "/api/akce/obnovit_vic", {"nazvy": vz})
        assert len(r["hotovo"]) == 7 and r["smazane"] == [TENIS]
        assert N.nacti_akci(N.AKCE / f"{TENIS}.txt").popisek == "můj"
    finally:
        srv.shutdown()


def test_vyber_v_popsat_i_v_editoru():
    from playwright.sync_api import sync_playwright
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip()),
                 ("OBLIBENE_POPISKY", json.dumps(["Reportáž"]))]:
        N.nastav_hodnotu(k, v)
    _vzory(); akce("Reportáž", popisek="A %JMENA%"); akce("Divadlo", popisek="B %JMENA%")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.webkit.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(1000)
            radky = lambda: pg.locator("#pvMenu .pv-n").all_inner_texts()
            kat = lambda k: pg.click(f"#pvMenu .pv-kat[data-k={k}]")
            assert pg.inner_text("#pvAkce") == "Reportáž"
            pg.click("#pvAkce"); pg.wait_for_timeout(300)
            assert radky() == ["Reportáž", "Divadlo"]                     # vzory jsou sbalené
            kat("vzory"); assert len(radky()) == 11
            kat("moje"); assert "Divadlo" not in radky(); kat("moje")
            # jeden vzor: první klepnutí se zeptá, druhé smaže, hláška nabídne vrácení
            smaz = pg.locator("#pvMenu .pv-r", has_text=TENIS).locator("button.btn")
            smaz.click(); assert TENIS in _nazvy() and smaz.inner_text() == "Opravdu smazat?"
            smaz.click(); pg.wait_for_timeout(700); assert TENIS not in _nazvy()
            pg.click("#toast button"); pg.wait_for_timeout(700); assert TENIS in _nazvy()
            # všechny vzory a zpět ze Smazaných
            vse = pg.locator("#pvMenu .pv-vse button"); vse.click(); assert TENIS in _nazvy()
            vse.click(); pg.wait_for_timeout(900); assert _nazvy() == {"Reportáž", "Divadlo"}
            kat("smazane"); pg.click("#pvMenu .pv-vse button"); pg.wait_for_timeout(900); assert len(_nazvy()) == 11
            pg.locator("#pvMenu .pv-n", has_text="Divadlo").click(); pg.wait_for_timeout(300)
            assert pg.input_value("#selAkce") == "Divadlo" == pg.inner_text("#pvAkce") and not pg.locator("#pvMenu").count()
            pg.click("#pvAkce"); pg.keyboard.press("Escape"); assert not pg.locator("#pvMenu").count()

            # Upravit popisek: jiný popisek s rozepsanou změnou se zeptá
            pg.evaluate("upravAkci()"); pg.wait_for_timeout(1800)
            assert pg.inner_text("#pvEditor") == "Divadlo"
            pg.fill("#aSlova", "opera"); pg.click("#pvEditor"); pg.locator("#pvMenu .pv-n", has_text="Reportáž").first.click()
            pg.click("#dlg .btns .pri"); pg.wait_for_timeout(1200)
            assert N.nacti_akci(N.AKCE / "Divadlo.txt").klicova_slova == ["opera"]
            assert pg.input_value("#aNazev") == "Reportáž" == pg.inner_text("#pvEditor") and pg.locator("#p-akce.on").count()
            # bez změny se neptá
            pg.wait_for_timeout(1600); pg.click("#pvEditor"); pg.wait_for_timeout(300)
            pg.locator("#pvMenu .pv-n", has_text=HOKEJ).first.click(); pg.wait_for_timeout(1800)
            assert pg.input_value("#aNazev") == HOKEJ
            # upravený vzor se uloží jako vlastní, vzor zůstane
            pred = (N.AKCE / f"{HOKEJ}.txt").read_bytes()
            pg.fill("#aSlova", "extraliga"); pg.click("#p-akce .ak-akce .btn.pri"); pg.wait_for_timeout(300)
            assert pg.input_value("#dlgIn") == "Hokej"
            pg.fill("#dlgIn", "Divadlo"); pg.click("#dlg .btns .pri"); assert pg.locator("#dlgIn").count()   # obsazený název
            pg.fill("#dlgIn", "Hokej"); pg.click("#dlg .btns .pri"); pg.wait_for_timeout(1000)
            assert (N.AKCE / f"{HOKEJ}.txt").read_bytes() == pred
            assert N.nacti_akci(N.AKCE / "Hokej.txt").klicova_slova == ["extraliga"] and pg.inner_text("#pvAkce") == "Hokej"
            # smazání popisku otevřeného v editoru: editor přejde na jiný
            pg.evaluate("upravAkci()"); pg.wait_for_timeout(900); pg.click("#pvEditor"); pg.wait_for_timeout(300)
            x = pg.locator("#pvMenu .pv-r.on button.btn"); x.click(); x.click(); pg.wait_for_timeout(1200)
            assert "Hokej" not in _nazvy() and pg.input_value("#aNazev") == "Reportáž" == pg.inner_text("#pvEditor")
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
