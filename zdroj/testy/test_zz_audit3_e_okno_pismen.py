"""Audit 3 E: okno Přidělit jedinečná písmena – zadané písmeno se neztratí ani při okamžitém Použít, týmy akce
ukážou nová písmena, nadpis každého sportu jen jednou, střety zadaných písmen vidět."""
from conftest import N
from popisky import pm, sporty, server

FOTBAL = ["FC Baník Ostrava", "AC Sparta Praha", "FK Teplice", "SK Slavia Praha"]
HOKEJ = ["HC Vítkovice Ridera", "HC Sparta Praha", "HC Oceláři Třinec"]


def _priprav():
    for k in FOTBAL + HOKEJ:
        (N.SOUPISKY / f"{k}.csv").write_text("7;Jan Hrac\n", encoding="utf-8")
    sporty.uloz_kluby({**{k: "Fotbal" for k in FOTBAL}, **{k: "Hokej" for k in HOKEJ}})
    pm.uloz_zkratky({"FC Baník Ostrava": "OVA", "HC Vítkovice Ridera": "V", "FK Teplice": "t"})
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)


def _radek(pg, klub):
    return f"[...document.querySelectorAll('#pisBox tr')].find(r=>r.textContent.includes({klub!r}))"


def test_okno_pismen_okamzite_pouzit_a_tymy_akce():
    from playwright.sync_api import sync_playwright
    _priprav()
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.on("console", lambda m: m.type == "error" and chyby.append(m.text))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.evaluate("ukaz('akce')"); pg.wait_for_timeout(300)
            pg.evaluate("pridejTym({klub:'FC Baník Ostrava'}); pridejTym({klub:'HC Vítkovice Ridera'})"); pg.wait_for_timeout(300)
            assert pg.evaluate("[...document.querySelectorAll('#aTymy .tz')].map(i=>i.value)") == ["OVA", "V"]
            pg.evaluate("()=>{nactiDb().then(()=>pismenaDlg())}"); pg.wait_for_timeout(1200)
            # nadpis sportu jen jednou (Fotbal, Hokej)
            nadpisy = pg.evaluate("[...document.querySelectorAll('#pisBox td[colspan]')].map(t=>t.textContent)")
            assert len(nadpisy) == len(set(nadpisy)) == 2, nadpisy
            # „t“ zůstává (žádná změna) a není zvýrazněné jako změna
            assert pg.evaluate(f"{_radek(pg, 'FK Teplice')}.querySelector('.pis-z').value") == "t"
            # napsat V u Baníku a hned kliknout Použít (change přijde při blur, návrh se ještě načítá)
            pg.locator(f"#pisBox tr:has-text('FC Baník Ostrava') .pis-z").fill("v")
            pg.click("#dlg .btns .btn.pri"); pg.wait_for_timeout(1500)
            z = pm.nacti_zkratky()
            assert z["FC Baník Ostrava"] == "V", z
            assert z["FK Teplice"] == "t"
            fot = [z[k].upper() for k in FOTBAL]; hok = [z[k].upper() for k in HOKEJ]
            assert len(set(fot)) == len(fot) and len(set(hok)) == len(hok)
            # týmy otevřené akce ukazují nová písmena (STAV i pole CR)
            assert pg.evaluate("STAV.zkratky['FC Baník Ostrava']") == "V"
            assert pg.evaluate("[...document.querySelectorAll('#aTymy .tz')].map(i=>i.value)") == ["V", z["HC Vítkovice Ridera"]]
            assert pg.evaluate("DB.kluby.find(k=>k.nazev==='FC Baník Ostrava').zkratka") == "V"
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()


def test_okno_pismen_stret_zadanych():
    from playwright.sync_api import sync_playwright
    _priprav()
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.evaluate("()=>{nactiDb().then(()=>pismenaDlg())}"); pg.wait_for_timeout(1200)
            for k in ("AC Sparta Praha", "SK Slavia Praha"):
                pg.locator(f"#pisBox tr:has-text('{k}') .pis-z").fill("X")
                pg.locator(f"#pisBox tr:has-text('{k}') .pis-z").dispatch_event("change"); pg.wait_for_timeout(700)
            assert pg.evaluate(f"{_radek(pg, 'SK Slavia Praha')}.querySelector('.pis-z').classList.contains('stret')")
            assert pg.evaluate("!!document.querySelector('#pisStret') && document.querySelector('#pisStret').style.display!=='none'")
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
