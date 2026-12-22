"""2.7.1 – tým v popisku uložený pod starším zápisem názvu klubu se nezdvojí; doporučený model
se sám použije jen u toho, kdo si model sám nevybral."""
from conftest import N, akce
from popisky import server, sprava as SPV, aktualizace as A, modely as M


def test_tym_se_starym_zapisem_nazvu_je_klub_z_databaze():
    SPV.vytvor_klub("HC Testovací Ridera", "Hokej")
    SPV.vytvor_klub("Rytíři Testov", "Hokej")
    a = akce("Zapas", popisek="[[%JMENA%]]", tymy=[("HC Testovaci ridera", ""), ("rytiri testov", "")], dresy=True)
    d = server._akce_dict(a)
    assert [t["klub"] for t in d["tymy"]] == ["HC Testovací Ridera", "Rytíři Testov"]


def test_v_editoru_neni_klub_dvakrat():
    from playwright.sync_api import sync_playwright
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    SPV.vytvor_klub("HC Testovací Ridera", "Hokej")
    SPV.vytvor_klub("Rytíři Testov", "Hokej")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
            # i rozpracovaný popisek se starým zápisem (jde mimo server) se ukáže jako klub z databáze
            pg.evaluate("()=>{$('#aTymy').innerHTML=''; pridejTym({klub:'HC Testovaci  ridera'})}")
            opts = pg.eval_on_selector_all("#aTymy .team .tk option", "e=>e.map(o=>o.textContent)")
            assert opts.count("HC Testovací Ridera") == 1 and not any("ridera" in o for o in opts), opts
            assert pg.eval_on_selector("#aTymy .team .tk", "e=>e.value") == "HC Testovací Ridera"
            b.close()
    finally:
        srv.shutdown()


def test_doporuceny_model_jen_bez_vlastni_volby():
    pol = {"id": "novy-model", "typ": "tvare", "doporuceny": True}
    N.nastav_hodnotu(M.KLIC_NASTAVENI["tvare"], "")
    assert A.aktivovat_doporuceny(pol)                        # výchozí nastavení → přepne se
    assert not A.aktivovat_doporuceny(dict(pol, doporuceny=False))
    N.nastav_hodnotu(M.KLIC_NASTAVENI["tvare"], "sface-2021dec")
    assert not A.aktivovat_doporuceny(pol)                    # vlastní volba (klikl „Použít“) zůstane
