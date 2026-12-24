"""2.8.5: Přidělit jedinečná písmena – každý klub jedno písmeno, jedinečné v rámci sportu."""
import json
from conftest import N
from popisky import pm, sporty

FOTBAL = ["1.FC Slovácko", "AC Sparta Praha", "Bohemians Praha 1905", "FC Baník Ostrava", "FC Hradec Králové",
          "FC Slovan Liberec", "FC Viktoria Plzeň", "FC Zbrojovka Brno", "FC Zlín", "FK Jablonec", "FK Mladá Boleslav",
          "FK Pardubice", "FK Teplice", "SK Artis Brno", "SK Sigma Olomouc", "SK Slavia Praha"]
HOKEJ = ["BK Mladá Boleslav", "Bílí Tygři Liberec", "HC Dynamo Pardubice", "HC Energie Karlovy Vary", "HC Kometa Brno",
         "HC Litvínov", "HC Oceláři Třinec", "HC Olomouc", "HC Sparta Praha", "HC Verva Litvínov", "HC Vítkovice Ridera",
         "HC Škoda Plzeň", "Motor České Budějovice", "Mountfield HK", "Rytíři Kladno"]


def _priprav():
    for k in FOTBAL + HOKEJ:
        (N.SOUPISKY / f"{k}.csv").write_text("7;Jan Hrac\n", encoding="utf-8")
    sporty.uloz_kluby({**{k: "Fotbal" for k in FOTBAL}, **{k: "Hokej" for k in HOKEJ}})
    pm.uloz_zkratky({"FC Baník Ostrava": "OVA", "FK Jablonec": "J", "FK Teplice": "T", "HC Oceláři Třinec": "T",
                     "HC Vítkovice Ridera": "VV", "BK Mladá Boleslav": "mmb", "SK Slavia Praha": "SK"})


def test_jedno_pismeno_jedinecne_ve_sportu():
    _priprav()
    navrh = pm.navrh_zkratek({"FC Baník Ostrava": "V"})
    nove = {r["klub"]: r["nove"] for r in navrh}
    print(json.dumps(nove, ensure_ascii=False, indent=0))
    assert nove["FC Baník Ostrava"] == "V"
    assert nove["FK Jablonec"] == "J" and nove["FK Teplice"] == "T" and nove["HC Oceláři Třinec"] == "T"
    for skup in (FOTBAL, HOKEJ):
        z = [nove[k] for k in skup]
        assert len(set(z)) == len(z) and all(len(x) == 1 and x not in "IOQ" for x in z)


def test_dojdou_pismena_pak_dve():
    for i in range(30):
        (N.SOUPISKY / f"Klub {i:02d}.csv").write_text("7;Jan Hrac\n", encoding="utf-8")
    sporty.uloz_kluby({f"Klub {i:02d}": "Fotbal" for i in range(30)})
    z = [r["nove"] for r in pm.navrh_zkratek()]
    assert len(set(z)) == 30 and sum(len(x) == 2 for x in z) == 30 - 23


def test_api_hromadne():
    from popisky import server
    from test_zz_audit2_d_prejmenovani import _api as _api2
    import urllib.request
    _priprav()
    srv, port = server.spust_server(0)
    try:
        api = lambda d: _api2(port, "/api/sprava", d)
        navrh = api({"op": "zkratky_navrh", "pevne": {"FC Baník Ostrava": "V"}})["navrh"]
        r = api({"op": "zkratky_hromadne", "zkratky": {x["klub"]: x["nove"] for x in navrh}})
        assert r["zmeneno"] > 20
        assert pm.nacti_zkratky()["FC Baník Ostrava"] == "V"
    finally:
        srv.shutdown()


def test_okno_pismen():
    from playwright.sync_api import sync_playwright
    from popisky import server
    _priprav()
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.evaluate("()=>{nactiDb().then(()=>pismenaDlg())}"); pg.wait_for_timeout(1000)
            i = pg.evaluate("[...document.querySelectorAll('#pisBox tr')].findIndex(r=>r.textContent.includes('FC Baník Ostrava'))")
            assert i >= 0
            pg.evaluate("""()=>{const r=[...document.querySelectorAll('#pisBox tr')].find(r=>r.textContent.includes('FC Baník Ostrava'));
                           const inp=r.querySelector('.pis-z'); inp.value='v'; inp.dispatchEvent(new Event('change'))}""")
            pg.wait_for_timeout(800)
            pg.click("#dlg .btns .btn.pri"); pg.wait_for_timeout(1200)
            z = pm.nacti_zkratky()
            assert z["FC Baník Ostrava"] == "V"
            fot = [z[k] for k in FOTBAL]; hok = [z[k] for k in HOKEJ]
            assert len(set(fot)) == len(fot) and len(set(hok)) == len(hok) and all(len(x) == 1 for x in fot + hok)
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
